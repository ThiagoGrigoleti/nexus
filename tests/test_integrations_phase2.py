import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from nexus.core.gateway import ChatProvider, Gateway, Target
from nexus.integrations.youtube import YouTubeAnalytics
from nexus.operations.media_factory.engines import FasterWhisperAligner
from nexus.operations.media_factory.local_assets import ComfyImages
from nexus.operations.media_factory.schemas import Scene, VideoSpec


def test_youtube_analytics_requires_all_seven_days(monkeypatch):
    report = YouTubeAnalytics()
    monkeypatch.setattr(report.oauth, "token", lambda: "fake-token")
    published = date(2025, 4, 2)
    rows = [[(published + timedelta(days=index)).isoformat(), index, 15 + index] for index in range(1, 8)]
    def query(url, *, headers):
        assert "dimensions=day" in url and "video%3D%3D" in url
        return {"columnHeaders": [{"name": key} for key in ("day", "views", "averageViewDuration")], "rows": rows}

    monkeypatch.setattr("nexus.integrations.youtube.request_json", query)
    assert report.first_seven_complete_days("abcdefghijk", published) == {"views": 28, "average_view_seconds": 20}
    rows.pop()
    with pytest.raises(ValueError, match="Complete Analytics report"):
        report.first_seven_complete_days("abcdefghijk", published)


def test_openrouter_cost_is_recorded_and_compatible_endpoint_is_configurable(app, tmp_path, monkeypatch):
    config = {"provider": "openrouter", "model": "fixture", "context_tokens": 12000, "max_output_tokens": 250,
              "input_micro_usd_per_million": 400000, "output_micro_usd_per_million": 1600000}
    file = tmp_path / "routes.json"
    file.write_text(json.dumps({"routes": {"cheap": [config]}}), encoding="utf-8")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    monkeypatch.setenv("NEXUS_MODEL_API_KEY", "fixture-compatible")
    monkeypatch.setenv("COMPATIBLE_BASE_URL", "https://example.invalid/v1")
    from nexus.core.contracts import Record

    class Answer(Record):
        text: str

    def response(url, payload, headers, timeout):
        if url.startswith("https://openrouter.ai/"):
            assert payload["provider"]["max_price"] == {"prompt": 0.4, "completion": 1.6, "request": 0}
        else:
            assert url == "https://example.invalid/v1/chat/completions"
            assert headers["Authorization"] == "Bearer fixture-compatible"
            assert "provider" not in payload
        return {"usage": {"prompt_tokens": 17, "completion_tokens": 21, "cost": 0.0001234},
                "choices": [{"message": {"content": '{"text":"valid"}'}}]}
    monkeypatch.setattr("nexus.core.gateway.request_json", response)
    gateway = Gateway(app.store, file, allow_remote=True)
    ctx = SimpleNamespace(agent=SimpleNamespace(name="writer"), operation=app.registry.operations["media_factory"],
                          execution=SimpleNamespace(id=None, workflow="intelligent_short"), check=lambda: None,
                          remaining=lambda: 8)
    assert gateway.complete(ctx, "cheap", "fixture", {}, Answer, {"text": "fallback"}).micro_usd == 124
    assert app.store.overview()["budget"]["spent_micro_usd"] == 124
    compatible = Target.model_validate(config | {"provider": "openai_compatible", "endpoint_env": "COMPATIBLE_BASE_URL"})
    assert ChatProvider(compatible).complete(compatible.model_dump(), [], Answer.model_json_schema(), [])["usage"]["prompt_tokens"] == 17


def test_comfy_loopback_adapter_records_license(tmp_path, monkeypatch):
    path = tmp_path / "graph.json"
    graph = {str(i): {"class_type": node, "inputs": {}} for i, node in enumerate(("CLIPTextEncode", "KSampler", "SaveImage"))}
    path.write_text(json.dumps({"graph": graph, "text_node": "0", "sampler_node": "1", "output_node": "2",
                                "provenance": "Fixture local de integração", "license": "Teste offline"}), encoding="utf-8")
    config = ComfyImages(str(path))
    def response(url, body=None, **options):
        assert url.startswith("http://127.0.0.1:")
        return {"prompt_id": "test-prompt"} if url.endswith("/prompt") else {
            "test-prompt": {"outputs": {"2": {"images": [{"filename": "fixture.png", "type": "output"}]}}}}
    monkeypatch.setattr("nexus.operations.media_factory.local_assets.request_json", response)
    monkeypatch.setattr("nexus.operations.media_factory.local_assets.request", lambda *a, **kw: (b"\x89PNG\r\n\x1a\n", {}))
    ctx = SimpleNamespace(check=lambda: None, remaining=lambda: 20, path=lambda name: tmp_path / name)
    scene = Scene(heading="Capa abstrata", voice="Voz de teste", color="153755")
    spec = VideoSpec(title="Teste", scenes=[scene, scene], visual_profile={"niche": "Ciência"})
    assets, files = config.prepare(ctx, spec)
    assert assets.license == "Teste offline" and len(assets.backgrounds) == len(files) == 2


def test_faster_whisper_alignment_offsets_existing_local_audio(tmp_path):
    (tmp_path / "model.bin").touch()
    aligner = FasterWhisperAligner(str(tmp_path))
    def transcript(args):
        payload = json.loads(Path(args[-1]).read_text(encoding="utf-8"))
        assert payload["model"] == str(tmp_path)
        assert len(payload["files"]) == 2
        return json.dumps([[{"text": "primeira", "start": 0.1, "end": 0.55}],
                           [{"text": "segunda", "start": 0.4, "end": 0.95}]]).encode()
    ctx = SimpleNamespace(path=lambda name: tmp_path / name, command=transcript)
    results = aligner.align(None, [1.1, 1.2], ctx, [tmp_path / "one.wav", tmp_path / "two.wav"])
    assert results[1].start == pytest.approx(1.85)

