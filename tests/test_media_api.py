from fastapi.testclient import TestClient

from nexus.api import create_api
from nexus.core.runtime import Worker
from nexus.core.storage import SCHEMA_VERSION
from nexus.operations.media_factory.schemas import VideoSpec


def drain(worker):
    while worker.tick():
        pass


def test_short_real_render_and_approval_with_http_api(app):
    worker = Worker(app)
    with TestClient(create_api(app), base_url="http://localhost") as api:
        assert api.get("/api/health").json()["sqlite_schema"] == SCHEMA_VERSION
        body = {"operation": "media_factory", "workflow": "short", "idempotency": "test-e2e",
                "input": {"topic": "Ciclo da água", "summary": "O Sol aquece a água. O vapor forma nuvens."}}
        response = api.post("/api/runs", json=body)
        assert response.status_code == 202
        run = response.json()["id"]
        drain(worker)
        detail = api.get(f"/api/runs/{run}").json()
        assert detail["state"] == "approval", detail["events"]
        assert not any(item["step"] == "publishing_queue" for item in detail["artifacts"])
        artifacts = {item["step"]: item for item in detail["artifacts"]}
        spec = artifacts["storyboard"]
        route = f"/api/runs/{run}/artifacts"
        content = api.get(f"{route}/{spec['id']}/video_spec").content
        assert VideoSpec.model_validate_json(content).height == 1280
        captions = api.get(f"{route}/{artifacts['subtitles']['id']}/srt")
        assert captions.is_success and b" --> " in captions.content
        clip = api.get(f"{route}/{artifacts['render']['id']}/video", headers={"Range": "bytes=0-31"})
        assert clip.status_code == 206
        assert b"ftyp" in clip.content
        approval = {"actor": "Operador de teste", "decision": "approved", "generation": 1, "cursor": detail["cursor"]}
        assert api.post(f"/api/runs/{run}/approval", json=approval | {"generation": 2}).status_code == 409
        assert api.post(f"/api/runs/{run}/approval", json=approval, headers={"Origin": "https://other.invalid"}).status_code == 403
        assert api.post(f"/api/runs/{run}/approval", json=approval).status_code == 200
        drain(worker)
        detail = api.get(f"/api/runs/{run}").json()
        assert detail["state"] == "completed", detail["events"]
        artifact = next(item for item in detail["artifacts"] if item["step"] == "publishing_queue")
        assert artifact["data"]["mode"] == "dry_run"
        assert artifact["data"]["cost_micro_usd"] == 0
        manifest = api.get(f"{route}/{artifact['id']}/export_manifest").json()
        assert manifest["targets"] == ["tiktok", "instagram"]
        assert api.get("/api/analytics").json()[0]["observation"]["source"] == "synthetic"
        with app.store.connect() as db:
            assert db.execute("SELECT channel FROM publications").fetchone()[0] == "mock"
        assert api.post(f"/api/runs/{run}/control", json={"action": "rerun", "step": "publishing_queue"}).is_success
        drain(worker)
        with app.store.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM publications").fetchone()[0] == 1


def test_dashboard_dist_is_served_with_api(app, tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "bundled.js").write_text("/* local bundle */", encoding="utf-8")
    (tmp_path / "index.html").write_text("<title>NEXUS</title>", encoding="utf-8")
    api = TestClient(create_api(app, dashboard=tmp_path), base_url="http://localhost")
    assert "<title>NEXUS</title>" in api.get("/").text
    assert api.get("/assets/bundled.js").is_success
    assert api.get("/api/overview").json()["budget"]["limit_micro_usd"] == 15_000_000

