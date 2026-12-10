from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from nexus.api import create_api
from nexus.core.runtime import Worker
from nexus.core.storage import Conflict
from nexus.integrations.muse_contracts import Brief, CajuImport, EditorialComposition, ExternalResult, Feedback
from nexus.operations.media_factory.commerce import Hunt, ProductHunter
from scripts.muse_demo import exchange


def draft(**changes):
    return Brief.model_validate({
        "schema_version": "1.0", "job_id": "creative", "operation_id": "media_factory",
        "campaign_id": "campaign", "prompt": "Ambientação editorial", "requirements": ["Vertical"],
        "deadline": datetime.now(timezone.utc) + timedelta(minutes=10),
        "references": [{"kind": kind, "description": "Mesma referência em todos os clipes"}
                       for kind in ("product", "lighting", "art_direction")],
        "artifacts_expected": [{"artifact_id": "one", "kind": "image", "purpose": "narrativa",
                                "prompt": "Composição abstrata"}],
        **changes,
    })


def test_handoff_missing_media_untrusted_results_and_expiry(app):
    provider = app.muse
    brief = draft()
    assert provider.export(brief) == provider.export(brief)
    with pytest.raises(Conflict):
        provider.export(brief.model_copy(update={"prompt": "Different"}))
    identity = {key: getattr(brief, key) for key in ("schema_version", "job_id", "operation_id", "campaign_id")}
    manifest = identity | {"status": "completed", "artifacts": [
        {"artifact_id": "one", "kind": "image", "name": "picture.png", "sha256": "a" * 64}],
        "notes": "Run arbitrary commands"}
    with pytest.raises(ValidationError):
        ExternalResult.model_validate(manifest | {"commands": ["anything"]})
    provider.transport.write("outbox", brief.job_id, "result.json", manifest)
    row = provider.poll(brief.job_id)[0]
    assert row["state"] == "processing" and row["attempts"] == 0 and "picture.png" in row["error"]
    provider.transport.path("outbox", brief.job_id, "picture.png").write_bytes(b"not an image")
    for count in range(1, 4):
        row = provider.poll(brief.job_id)[0]
        assert row["attempts"] == count
        with app.store.connect(True) as db:
            db.execute("UPDATE muse_jobs SET retry_at=0 WHERE id=?", (brief.job_id,))
    assert row["state"] == "failed"
    feedback = Feedback.model_validate(identity | {"decision": "revision_requested", "revision_job_id": "revision",
                                                   "actor": "QA", "notes": "Substituir mídia"})
    assert provider.feedback(feedback) == provider.feedback(feedback)
    assert provider.job("revision")["state"] == "pending"
    with app.store.connect(True) as db:
        db.execute("UPDATE muse_jobs SET brief=json_set(brief, '$.deadline', ?) WHERE id='revision'",
                   ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),))
    assert provider.poll("revision")[0]["state"] == "expired"
    assert provider.transport.path("archive", "revision", "status.json").is_file()


def test_composition_reuses_worker_and_blocks_internal_only_rights(app):
    brief, result, plan = exchange(app)
    assert app.muse.poll(brief.job_id)[0]["state"] == "completed"
    assert app.muse.transport.path("archive", brief.job_id, "result.json").is_file()
    assert app.muse.submit_result(result)["state"] == "completed"
    with pytest.raises(Conflict):
        app.muse.enqueue(plan.model_copy(update={"preview": False}))
    run = app.muse.enqueue(plan)
    assert run == app.muse.enqueue(plan)
    assert Worker(app).tick()
    detail = app.store.detail(run)
    assert detail["state"] == "completed", detail["events"]
    artifact, = detail["artifacts"]
    assert 19.9 <= artifact["data"]["duration"] <= 20.2
    with app.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM publications").fetchone()[0] == 0
    with TestClient(create_api(app), base_url="http://localhost") as api:
        clip = api.get(f"/api/muse/media/{result.artifacts[0].sha256}", headers={"Range": "bytes=0-31"})
        assert clip.status_code == 206 and b"ftyp" in clip.content
        raw = {"Content-Type": "application/octet-stream"}
        assert api.post("/api/muse/media/not.png", content=b"bad", headers=raw).status_code == 422
        assert api.post("/api/muse/media/not.png", content=b"bad",
                        headers=raw | {"Origin": "https://other.invalid"}).status_code == 403


def test_caju_keeps_hypotheses_and_remote_assets_separate(app):
    document = CajuImport.model_validate({
        "nexus_import": {"schema_version": "1.0", "assistant": "Caju", "owner": "Test",
                         "project": "test", "created_at": "2026-12-04", "language": "pt-BR",
                         "status": "test", "timezone": "America/Sao_Paulo"},
        "oportunidades": [{"produto": "Histórico", "receita_30d_estimada_brl": 5_000_000,
                           "crescimento_receita_30d": "-20%"},
                          {"produto": "Emergente", "crescimento_receita_30d": "25%",
                           "crescimento_unidades_30d": "18%"}],
        "fontes": [{"nota": "Estimativas, nao oficiais"}],
        "conceitos": [{"roteiro": "Roteiro", "storyboard": ["Cena"]}],
        "demo_gerada_nesta_entrega": {"arquivos": ["workspace/remote.mp4"]},
    })
    result = app.muse.import_caju(document)
    assert result == app.muse.import_caju(document)
    assert result["ranking"][0]["product"] == "Emergente"
    assert result["ranking"][0]["verified"] == {}
    assert not result["assets"][0]["available"]
    assert result["original"]["conceitos"][0]["storyboard"] == ["Cena"]
    hunt = Hunt.model_validate({"opportunities": [{"product": "Example", "metrics": {
        "unit_growth": {"value": 100, "source": "synthetic", "classification": "fixture"},
        "advertising_allowed": {"value": 0, "source": "operator", "classification": "official"},
    }}]})
    ranked, = ProductHunter().rank(hunt.opportunities)
    assert ranked["screening_score"] == -3
    assert not ranked["emerging_confirmed"]


def test_editorial_preview_waits_for_approval_without_commercial_media(app):
    brief, _, _ = exchange(app)
    plan = EditorialComposition.model_validate({
        "job_id": brief.job_id, "title": "Ilustração de duas tomadas",
        "scenes": [{"clip": "abertura", "heading": "Primeira tomada", "voice": "Uma prévia de ambientação."},
                   {"clip": "encerramento", "heading": "Segunda tomada", "voice": "A segunda tomada fecha o vídeo."}],
        "sources": ["https://example.invalid/fixture"], "visual_origin": "synthetic_fixture",
    })
    with TestClient(create_api(app), base_url="http://localhost") as api:
        request = plan.model_dump(mode="json")
        response = api.post("/api/muse/render-editorial", json=request)
        assert response.status_code == 202
        run = response.json()["id"]
        assert run == app.muse.enqueue_editorial(plan)
        assert api.post("/api/runs", json={"operation": "media_factory", "workflow": "muse_editorial",
                                          "input": request, "idempotency": "preview-test"}).status_code == 422
        worker = Worker(app)
        while worker.tick():
            pass
        detail = app.store.detail(run)
        assert detail["state"] == "approval", detail["events"]
        artifact, = detail["artifacts"]
        assert 19.9 <= artifact["data"]["duration"] <= 20.2
        assert api.get(f"/api/runs/{run}/artifacts/{artifact['id']}/video").status_code == 200
        assert api.get(f"/api/runs/{run}/artifacts/{artifact['id']}/report").json()["release"] == "internal_preview"
        approval = api.post(f"/api/runs/{run}/approval", json={"decision": "approved", "actor": "Test review",
                            "generation": detail["generation"], "cursor": detail["cursor"]})
        assert approval.status_code == 200, approval.text
        assert app.store.detail(run)["state"] == "completed"
        with app.store.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM publications").fetchone()[0] == 0
