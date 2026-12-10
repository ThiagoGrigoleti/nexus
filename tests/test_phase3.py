import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_api
from nexus.core.storage import BudgetExceeded, Conflict
from nexus.operations.media_factory.creative_quality import evaluate, passes
from nexus.operations.media_factory.creative_spend import CreativeSpend, SpendApproval, SpendRequest
from nexus.operations.media_factory.editorial import Production
from nexus.operations.media_factory.intelligence import portuguese_proxy


def test_phase3_intake_and_asset_policy(app):
    api = TestClient(create_api(app), base_url="http://localhost")
    planning = api.get("/api/creative/tech-science").json()
    assert planning["style"]["version"] == "orbit-3"
    assert planning["estimate"]["preset"] == "economy"
    assert "higgsfield" not in planning["estimate"]["providers"]
    assert planning["estimate"]["audiovisual_micro_usd"] == 0
    data = {"channel": "tech-science", "idempotency": "preset-proof", "preset": "economy"}
    run, = api.post("/api/production", json={"items": [data]}).json()["ids"]
    assert api.get("/api/runs/" + run).json()["workflow"] == "creative_short"


def test_gate_blocks_bad_rights_or_english_even_with_good_metrics():
    metrics = {"file": {"width": 1080, "height": 1920, "duration": 39,
                        "codec": "h264", "audio_codec": "aac", "fps": "30/1"},
               "audio": {"near_ceiling_fraction": 0, "peak_dbfs": -1.4, "rms_dbfs": -17,
                         "active_blocks_fraction": 0.78},
               "visual": {"luma_contrast": [20, 22, 25], "inter_sample_luma_difference": [8, 12]}}
    assert passes(evaluate(metrics, grounded=True, media_rights=True, relevance=True, caption_timing=True))
    rejected = evaluate(metrics, grounded=True, media_rights=False, relevance=True, caption_timing=True)
    assert sum(rejected.values()) >= 8 and not passes(rejected)
    assert not portuguese_proxy("The aerospace company and the researchers worked through a simulation that yields success.")
    assert portuguese_proxy("A NASA testou materiais e usou os dados para planejar o primeiro teste do conjunto.")


def test_media_rights_and_verified_digest_precede_asset_read(app, tmp_path):
    router = app.creative.router
    candidate = router.candidates[0]
    assert not router._verified(candidate.model_copy(update={"reviewed": False}))
    with pytest.raises(ValueError, match="rights"):
        router.acquire(candidate.model_copy(update={"reviewed": False}))
    local = app.store.root / "operator-assets"
    local.mkdir()
    media = local / "fixture.mp4"
    source = b"0000ftypfixture"
    media.write_bytes(source)
    import hashlib
    candidate = candidate.model_copy(update={"provider": "local", "locator": media.name, "sha256": hashlib.sha256(source).hexdigest()})
    cached, digest = router.acquire(candidate)
    assert cached.read_bytes() == source
    assert router.acquire(candidate) == (cached, digest)
    escaped = candidate.model_copy(update={"locator": str(tmp_path)})
    with pytest.raises(ValueError, match="confined"):
        router.acquire(escaped)

def test_archival_renditions_fall_back_within_the_download_limit(app, monkeypatch):
    app.public_feeds = True
    router = app.creative.router
    candidate = router.candidates[0]
    attempts = []
    monkeypatch.setattr(router, "_nasa", lambda _: ["https://images-assets.nasa.gov/large.mp4",
                                                   "https://images-assets.nasa.gov/preview.mp4"])
    def fetch(url, **options):
        attempts.append(url)
        assert options["response_limit"] == 40_000_000
        if url.endswith("large.mp4"):
            raise OSError("Oversize response")
        return b"0000ftypfixture", {}
    monkeypatch.setattr("nexus.operations.media_factory.asset_router.request", fetch)
    cached, _ = router.acquire(candidate)
    assert cached.read_bytes() == b"0000ftypfixture"
    assert len(attempts) == 2


def test_higgsfield_requires_approval_budget_and_resumes_without_resubmit(app, tmp_path, monkeypatch):
    config = tmp_path / "higgs.json"
    config.write_text(json.dumps([{
        "id": "test", "path": "provider/demo/text-to-video", "resolution": "720p", "durations": [5],
        "ceiling_per_second_micro_usd": 2000, "scene_ceiling_micro_usd": 15000, "pricing_source": "documented-test-fixture",
        "rights_url": "https://example.invalid/terms", "rights_credit": "Fixture local"
    }]), encoding="utf-8")
    monkeypatch.setenv("NEXUS_HIGGSFIELD_CATALOG", str(config))
    monkeypatch.setenv("NEXUS_ENABLE_PAID_VIDEO", "0")
    spend = CreativeSpend(app)
    run = app.editorial.enqueue(Production(channel="tech-science", idempotency="quote", preset="balanced"))
    item = spend.quote(SpendRequest(run_id=run, scene=1, model="test", prompt="Ilustração abstrata sem pessoas.", seconds=5))
    provider = Mock(key="fake-fixture", download_hosts={"example.invalid"})
    with pytest.raises(Conflict):
        spend.execute(item["id"], provider)
    approval = SpendApproval(actor="Operador local", ceiling_micro_usd=item["ceiling_micro_usd"])
    with pytest.raises(BudgetExceeded):
        spend.approve(item["id"], approval)
    monkeypatch.setenv("NEXUS_AV_MONTHLY_USD", "0.011")
    monkeypatch.setenv("NEXUS_AV_VIDEO_USD", "0.010")
    spend = CreativeSpend(app)
    spend.approve(item["id"], approval)
    with pytest.raises(Conflict):
        spend.execute(item["id"], provider)
    monkeypatch.setenv("NEXUS_ENABLE_PAID_VIDEO", "1")
    provider.submit.return_value = "fake-job-id-test"
    with pytest.raises(TimeoutError):
        spend.execute(item["id"], provider, timeout=0)
    provider.status.return_value = {"status": "completed"}
    provider.download.return_value = b"0000ftypfixture"
    relative = spend.execute(item["id"], provider)
    assert app.safe_path(relative).read_bytes() == b"0000ftypfixture"
    assert spend.execute(item["id"], provider) == relative
    provider.submit.assert_called_once()
    assert len(list(spend.ready_media(run))) == 1

