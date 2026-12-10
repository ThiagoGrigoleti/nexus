from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_api
from nexus.core.contracts import Agent
from nexus.core.gateway import Gateway
from nexus.core.storage import BudgetExceeded, Conflict
from nexus.operations.media_factory.autonomous import Draft
from nexus.operations.media_factory.autonomous_schedule import LOCAL, Schedule, Scheduler
from nexus.operations.media_factory.neural_voice import align_script
from nexus.operations.media_factory.schemas import Scene, VideoSpec


def test_daily_slots_deduplicate_and_honor_pause_after_restart(app):
    start = datetime(2026, 12, 4, 14, 0, tzinfo=LOCAL)
    app.scheduler.save("tech-science", Schedule(enabled=True, times=["09:00", "13:00", "17:00"]))
    app.store.set_kill_switch(True)
    app.scheduler.tick(start)
    assert len(app.store.overview()["runs"]) == 0
    app.store.set_kill_switch(False)
    app.scheduler.tick(start)
    Scheduler(app.store).tick(start)
    assert len(app.store.overview()["runs"]) == 2
    app.store.set_paused("media_factory", True)
    app.scheduler.tick(start.replace(hour=20))
    assert len(app.store.overview()["runs"]) == 2
    app.store.set_paused("media_factory", False)
    app.scheduler.tick(start.replace(hour=20))
    assert len(app.store.overview()["runs"]) == 3
    with pytest.raises(Conflict, match="three"):
        app.scheduler.enqueue("history-philosophy", "en-US", "fourth", start)


def test_daily_budget_and_private_launch_endpoint(app):
    client = TestClient(create_api(app), base_url="http://localhost")
    first = client.post("/api/autonomous/tech-science/enqueue", json={"key": "launch", "language": "en-US"})
    assert first.status_code == 202
    run = first.json()["id"]
    repeated = client.post("/api/autonomous/tech-science/enqueue", json={"key": "launch", "language": "en-US"})
    assert repeated.json()["id"] == run
    assert app.store.detail(run)["workflow"] == "autonomous_short"
    assert app.publisher_for("autonomous_short").channel == "mock"
    identifier = app.store.reserve("media_factory", "fixture", "model", 45, run, workflow="autonomous_short", daily_limit=90)
    with pytest.raises(BudgetExceeded, match="Daily"):
        app.store.reserve("media_factory", "fixture", "model", 46, run, workflow="autonomous_short", daily_limit=90)
    app.store.settle(identifier, 30, 1, 2, "provider")
    assert app.store.run_cost(run) == 30


def test_acoustic_alignment_keeps_script_and_repairs_transcription():
    scene = Scene(heading="Fato", voice="NASA rastreia a missão lunar.", color="102437")
    spec = VideoSpec(title="Teste", scenes=[scene, scene])
    recognized = [[{"text": w, "start": i*.35, "end": (i+1)*.35}
                   for i,w in enumerate(["Naza","rastreia","a","missão","lunar"])] for _ in range(2)]
    cues, fraction = align_script(spec, [3, 3], recognized)
    assert fraction == .8
    assert all("NASA" in item.text and "Naza" not in item.text for item in cues)
    assert cues[1].start >= 3.35


def test_vision_payload_is_bounded_and_approved_model_is_required(app, tmp_path, monkeypatch):
    import json
    config = tmp_path / "routes.json"
    config.write_text(json.dumps({"routes": {"cheap": [{"provider":"openrouter","model":"vision",
      "context_tokens":24000,"max_output_tokens":400,"input_micro_usd_per_million":100000,
      "output_micro_usd_per_million":100000,"vision":True,"image_micro_usd":1000}]}}))
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    def transport(url,payload,headers,timeout):
        assert payload["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
        assert payload["provider"]["max_price"]["image"] == 0.001
        return {"usage":{"prompt_tokens":6,"completion_tokens":4,"cost":0.000001},
                "choices":[{"message":{"content":'{"title":"Teste válido","hook":"Um exemplo de gancho que cabe no limite.","explanation":"Um exemplo de explicação estruturada que contém o comprimento mínimo necessário para exercício de transporte da avaliação do modelo.","ending":"Um exemplo de fechamento suficiente para verificar a estrutura mínima exigida no fixture."}'}}]}
    monkeypatch.setattr("nexus.core.gateway.request_json",transport)
    ctx=SimpleNamespace(agent=Agent("critic","fixture"),operation=app.registry.operations["media_factory"],
         execution=SimpleNamespace(id=None,workflow="autonomous_short"),check=Mock(),remaining=lambda:10)
    gateway=Gateway(app.store,config,allow_remote=True)
    with pytest.raises(ValueError, match="bounded JPEG"):
        gateway.complete(ctx,"cheap","fixture",{},Draft,None,image=b"not jpeg")
    result=gateway.complete(ctx,"cheap","fixture",{},Draft,None,image=b"\xff\xd8\xfffixture")
    assert result.provider == "openrouter" and result.micro_usd == 1

