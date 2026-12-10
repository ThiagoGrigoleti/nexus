import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from nexus.app import Nexus
from nexus.core.contracts import Agent, Approval, Operation, Registry, Task, Workflow
from nexus.core.runtime import Worker
from nexus.core.storage import BudgetExceeded, Conflict
from nexus.operations.example import Notes, NotesInput, organize


def notes(app, key="notes"):
    return app.store.enqueue("editorial_notes", "organize", {"notes": "- Mais simples\n- Segunda nota"}, key)


def test_scheduler_pause_cancel_and_idempotency(app):
    db = app.store
    first = notes(app)
    assert first == notes(app)
    with pytest.raises(Conflict):
        db.enqueue("editorial_notes", "organize", {"notes": "Outro conteúdo"}, "notes")
    later = db.enqueue("editorial_notes", "organize", {"notes": "Nota futura"}, "later", time.time() + 600)
    db.control(first, "pause")
    assert not Worker(app).tick()
    db.control(first, "resume")
    db.set_paused("editorial_notes", True)
    assert not Worker(app).tick()
    db.set_paused("editorial_notes", False)
    db.set_kill_switch(True)
    assert not Worker(app).tick()
    db.set_kill_switch(False)
    db.control(first, "cancel")
    assert db.detail(first)["state"] == "cancelled"
    assert db.detail(later)["state"] == "queued"
    assert not Worker(app).tick()


def test_recovers_a_claim_after_process_disappears(app, monkeypatch):
    run = notes(app)
    clock = time.time()
    execution, lease, _ = app.store.claim()
    assert execution.id == run
    assert app.store.claim() is None
    new_app = Nexus(data=app.store.root)
    monkeypatch.setattr("nexus.core.storage.time.time", lambda: clock + 35)
    assert not Worker(new_app).tick()
    monkeypatch.setattr("nexus.core.storage.time.time", lambda: clock + 38)
    with pytest.raises(InterruptedError):
        app.store.assert_active(run, lease)
    assert Worker(new_app).tick()
    detail = new_app.store.detail(run)
    assert detail["state"] == "completed"
    assert detail["artifacts"][0]["data"] == {"points": ["Mais simples", "Segunda nota"], "word_count": 4}
    assert any(event["detail"].get("reason") == "lease_expired" for event in detail["events"])
    assert new_app.store.recall("media_factory", "episodic") == []
    assert len(new_app.store.recall("editorial_notes", "episodic")) == 1


def test_restart_fences_stale_completion_and_bounds_attempts(app, monkeypatch):
    store = app.store
    run = notes(app)
    task = app.registry.workflow("editorial_notes", "organize").tasks[0]
    clock = [time.time() + 1]
    monkeypatch.setattr("nexus.core.storage.time.time", lambda: clock[0])
    for attempt in range(1, 4):
        execution, token, _ = store.claim()
        assert execution.attempt == attempt
        clock[0] += task.timeout + 1
        assert store.claim() is None
        assert not store.finish(execution, token, task, {"points": [], "word_count": 0}, {})
        clock[0] += 10
    assert store.detail(run)["state"] == "failed"
    assert not store.detail(run)["artifacts"]


def test_cancellation_of_claim_prevents_checkpoint(app):
    run = notes(app)
    execution, token, _ = app.store.claim()
    app.store.control(run, "cancel")
    task = app.registry.workflow("editorial_notes", "organize").tasks[0]
    assert not app.store.finish(execution, token, task, {"points": [], "word_count": 0}, {})
    assert app.store.detail(run)["state"] == "cancelled"


def test_atomic_budget_and_operation_budget(app):
    def reserve(_):
        try:
            return app.store.reserve("media_factory", "example", "example", 9_000_000)
        except BudgetExceeded:
            return None
    with ThreadPoolExecutor(max_workers=4) as pool:
        reservations = [key for key in pool.map(reserve, range(4)) if key]
    assert len(reservations) == 1
    assert app.store.overview()["budget"]["reserved_micro_usd"] == 9_000_000
    app.store.settle(reservations[0], 3_000_000, 20, 30)
    assert app.store.overview()["budget"]["spent_micro_usd"] == 3_000_000
    with pytest.raises(BudgetExceeded):
        app.store.reserve("editorial_notes", "example", "example", 1)


def test_rerun_versions_outputs(app):
    run = notes(app)
    worker = Worker(app)
    assert worker.tick()
    app.store.control(run, "rerun", "organize_notes")
    assert worker.tick()
    record = app.store.detail(run)
    assert record["generation"] == 2
    assert [item["version"] for item in record["artifacts"]] == [1, 2]


def test_absolute_path_and_artifact_boundary(app, tmp_path):
    with pytest.raises(ValueError):
        Nexus(data="relative/data")
    with pytest.raises(PermissionError):
        app.safe_path(tmp_path / "outside")
    with pytest.raises(PermissionError):
        app.safe_path("../outside")


def test_fenced_publication_and_reconciliation_without_network(tmp_path):
    registry = Registry(Operation("editorial_notes", (Agent("operator", "Test"),),
        (Workflow("organize", NotesInput, (Task("prepare", "operator", Notes, organize),
         Task("approval", "operator", Approval, None), Task("next", "operator", Notes, organize))),)))
    app = Nexus(data=tmp_path / "publication", registry=registry)
    db = app.store
    run = notes(app)
    execution, token, _ = db.claim()
    with pytest.raises(Conflict):
        db.publication(execution, token, "youtube", "checksum")
    assert db.finish(execution, token, registry.workflow("editorial_notes", "organize").tasks[0],
                     {"points": [], "word_count": 0}, {})
    assert Worker(app).tick()
    db.approve(run, "approved", "test", 1, 1, "youtube")
    execution, token, _ = db.claim()
    send = Mock(return_value={"video_id": "fixture"})
    assert db.publication(execution, token, "youtube", "checksum") is None
    receipt = send()
    with pytest.raises(Conflict):
        db.publication(execution, token, "youtube", "checksum")
    db.confirm_publication("editorial_notes", "youtube", "checksum", receipt)
    assert db.publication(execution, token, "youtube", "checksum") == receipt
    send.assert_called_once()

