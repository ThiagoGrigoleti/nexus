from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_api
from nexus.core.storage import Conflict, Store
from nexus.federation import Federation
from nexus.federation_contracts import (
    AgentCapability, AgentIdentity, AgentTask, ApprovalRequest, ArtifactManifest, Objective,
    SubtaskProposal, TaskResult,
)
from nexus.federation_registry import AgentAccessDenied, AgentRateLimited, RATE_LIMIT


OPERATOR_TOKEN = "local-test-operator-token-not-production"
OPERATOR = {"Authorization": f"Bearer {OPERATOR_TOKEN}"}


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def office(app):
    with app.store.connect() as connection:
        [database] = connection.execute("PRAGMA database_list").fetchall()
        assert Path(database["file"]).samefile(app.store.path)
    return Federation(app.store, Clock())


def agent(agent_id="editor", *, operation="media_factory", simulated=False, cost=0, capability="copywriting"):
    return AgentIdentity(id=agent_id, name=agent_id, mission="Draft evidence-based editorial copy",
                         provider="local-manual", capabilities=[AgentCapability(name=capability, operations=[operation])],
                         marginal_cost_micro_usd=cost, simulated=simulated)


def enroll(office, identity=None):
    identity = identity or agent()
    credential = office.register(identity)["credential"]
    office.agent_control(identity.id, "authorize")
    return credential


def objective(office, key="objective", operation="media_factory"):
    return office.objective(Objective(title="Create an editorial draft", summary="Use only approved source notes",
                                      operation=operation, idempotency=key))


def task(objective_id, key="copy", **kwargs):
    return AgentTask(objective_id=objective_id, title="Draft", idempotency=key, capability="copywriting",
                     instructions="Draft concise copy from the approved notes",
                     deliverables=["draft"], acceptance_criteria=["Cite evidence"], **kwargs)


def result(proposals=None, **artifact):
    return TaskResult(summary="Editorial draft", proposals=proposals or [],
                      artifacts=[ArtifactManifest(deliverable="draft", title="Draft", text="The source reports this.", **artifact)])


def review(action, attempt=1, **kwargs):
    return ApprovalRequest(action=action, attempt=attempt, actor="operador-local", **kwargs)


def finish(office, credential, task_id, output=None):
    handoff = office.claim(credential)
    assert handoff.task_id == task_id
    office.start(credential, task_id, handoff.lease.token)
    office.submit(credential, task_id, handoff.lease.token, output or result())
    return handoff


def test_federation_api_auth_and_review(app, monkeypatch):
    monkeypatch.setenv("NEXUS_FEDERATION_OPERATOR_TOKEN", OPERATOR_TOKEN)
    with TestClient(create_api(app), base_url="http://localhost", client=("127.0.0.1", 1234)) as api:
        base = "/api/federation"
        empty = api.get(base).json()
        assert empty["operator_configured"] is True
        assert empty["agents"] == empty["tasks"] == empty["objectives"] == []
        identity = agent().model_dump(mode="json")
        assert api.post(f"{base}/agents", json=identity).status_code == 403
        registration = api.post(f"{base}/agents", json=identity, headers=OPERATOR)
        assert registration.status_code == 201
        worker = {"Authorization": "Bearer " + registration.json()["credential"]}
        assert api.get(base, headers=worker).status_code == 403
        assert api.get(base).json()["agents"][0]["status"] == "awaiting_authorization"
        assert api.post(f"{base}/worker/heartbeat", json={}, headers=worker).status_code == 401
        assert api.post(f"{base}/agents/editor/control", json={"action": "authorize"}, headers=OPERATOR).is_success
        assert api.get(base).json()["agents"][0]["status"] == "unavailable"
        assert api.post(f"{base}/worker/heartbeat", json={}, headers=worker).json()["status"] == "active"
        spec = Objective(title="Draft", summary="Internal note", operation="media_factory", idempotency="object")
        created = api.post(f"{base}/objectives", headers=OPERATOR, json=spec.model_dump(mode="json")).json()["id"]
        job = api.post(f"{base}/tasks", headers=OPERATOR, json=task(created).model_dump(mode="json")).json()["id"]
        assert "instructions" not in api.get(base).json()["tasks"][0]
        claim = api.post(f"{base}/worker/claim", json={}, headers=worker)
        assert claim.headers["Cache-Control"] == "no-store"
        handoff = claim.json()
        assert handoff["task_id"] == job
        token = handoff["lease"]["token"]
        invalid = api.post(f"{base}/worker/tasks/{job}/start", json={"token": token + "x"}, headers=worker)
        assert invalid.status_code == 422
        assert token not in invalid.text
        oversized = api.post(f"{base}/worker/tasks/{job}/result", json={"data": "x" * 525_000}, headers=worker)
        assert oversized.status_code == 413
        assert api.post(f"{base}/worker/tasks/{job}/start", json={"token": token}, headers=worker).is_success
        assert api.post(f"{base}/worker/tasks/{job}/result", headers=worker,
                        json={"token": token, "result": result().model_dump(mode="json")}).is_success
        assert api.get(f"{base}/tasks/{job}", headers=worker).status_code == 403
        assert api.post(f"{base}/tasks/{job}/review", headers=worker, json=review("accept").model_dump()).status_code == 403
        assert api.post(f"{base}/tasks/{job}/review", headers=OPERATOR, json=review("begin").model_dump()).is_success
        assert api.post(f"{base}/tasks/{job}/review", headers=OPERATOR, json=review("accept", score=92).model_dump()).is_success
        detail = api.get(f"{base}/tasks/{job}", headers=OPERATOR)
        assert detail.json()["state"] == "ACCEPTED"
        assert token not in detail.text
        assert registration.json()["credential"] not in api.get(base, headers=OPERATOR).text


def test_dependencies_idempotency_proposals_and_metrics(office):
    key = objective(office)
    assert objective(office) == key
    credential = enroll(office)
    spec = task(key)
    first = office.task(spec)
    assert office.task(spec) == first
    with pytest.raises(Conflict):
        office.task(spec.model_copy(update={"title": "Different"}))
    second = office.task(task(key, "dependent", dependencies=[first, first]))
    assert office.task(task(key, "dependent", dependencies=[first])) == second
    with pytest.raises(ValueError):
        office.task(task(objective(office, "different"), dependencies=[first]))
    assert office.task_detail(second)["state"] == "BLOCKED"
    proposal = SubtaskProposal(title="Rewrite for another audience", capability="copywriting",
                               instructions="Use qualified language", deliverables=["draft"], acceptance_criteria=["Cite"])
    handoff = finish(office, credential, first, result([proposal]))
    assert office.claim(credential) is None
    office.submit(credential, first, handoff.lease.token, result([proposal]))
    with pytest.raises(Conflict):
        office.approve_proposal(first, 1, 0)
    office.review(first, review("accept", score=90))
    office.review(first, review("accept", score=90))
    child = office.approve_proposal(first, 1, 0)
    assert office.approve_proposal(first, 1, 0) == child
    assert office.task_detail(child)["parent_id"] == first
    assert office.task_detail(second)["state"] == "QUEUED"
    handoff = office.claim(credential)
    assert handoff.upstream[0].summary == "Editorial draft"
    assert handoff.upstream[0].proposals == []
    assert office.overview()["metrics"]["by_agent"]["editor"]["quality_score"] == 90


def test_recovery_fences_review_retries_after_restart(office):
    key = objective(office)
    credential = enroll(office)
    work = office.task(task(key, timeout_seconds=10, max_attempts=2))
    old = office.claim(credential)
    office.start(credential, work, old.lease.token)
    reopened = Store(office.store.root, office.store.registry, office.store.monthly_micro_usd, office.store.concurrency)
    with reopened.connect() as connection:
        assert Path(connection.execute("PRAGMA database_list").fetchone()["file"]).samefile(office.store.path)
    restarted = Federation(reopened, office.clock)
    office.clock.now += 11
    with pytest.raises(Conflict):
        restarted.submit(credential, work, old.lease.token, result())
    assert restarted.task_detail(work)["state"] == "QUEUED"
    assert restarted.claim(credential) is None
    office.clock.now += 2
    new = finish(restarted, credential, work)
    assert new.lease.attempt == 2
    with pytest.raises(Conflict):
        restarted.review(work, review("accept", attempt=1))
    restarted.review(work, review("revise", attempt=2, note="Qualifique a alegação"))
    detail = restarted.task_detail(work)
    assert detail["state"] == "FAILED"
    assert detail["reason"] == "revision_limit"
    assert [item["outcome"] for item in detail["history"]] == ["RETRY", "FAILED"]


def test_claim_is_atomic_and_pool_is_permissioned(office):
    main = objective(office)
    work = office.task(task(main))
    credential = enroll(office)
    outsider = enroll(office, agent("other-operation", operation="editorial_notes"))
    simulation = enroll(office, agent("simulation", simulated=True))
    unknown = enroll(office, agent("unknown-price", cost=None))
    premium = enroll(office, agent("premium", cost=20))
    assert all(office.claim(token) is None for token in [outsider, simulation, unknown, premium])
    with ThreadPoolExecutor(max_workers=3) as pool:
        outcomes = list(pool.map(office.claim, [credential] * 3))
    [handoff] = [item for item in outcomes if item is not None]
    assert handoff.task_id == work
    with pytest.raises(Conflict):
        office.start(outsider, work, handoff.lease.token)
    with pytest.raises(Conflict):
        office.submit(credential, work, handoff.lease.token, result())
    office.start(credential, work, handoff.lease.token)
    with pytest.raises(ValueError, match="Unknown Muse asset"):
        office.submit(credential, work, handoff.lease.token, result(muse_asset="a" * 64))
    new = office.agent_control("editor", "rotate")["credential"]
    with pytest.raises(AgentAccessDenied):
        office.heartbeat(credential)
    with pytest.raises(AgentAccessDenied):
        office.heartbeat(new)
    assert office.task_detail(work)["reason"] == "agent_revoked"
    assert office.overview()["agents"][-1]["status"] == "active"


def test_rate_budget_pause_kill_and_cancel(office):
    key = objective(office)
    work = office.task(task(key))
    credential = enroll(office)
    office.objective_control(key, "pause")
    assert office.claim(credential) is None
    office.objective_control(key, "resume")
    office.store.set_kill_switch(True)
    assert office.claim(credential) is None
    office.store.set_kill_switch(False)
    handoff = office.claim(credential)
    assert handoff.task_id == work
    office.cancel(work)
    with pytest.raises(Conflict):
        office.start(credential, work, handoff.lease.token)
    for _ in range(RATE_LIMIT - 4):
        office.heartbeat(credential)
    with pytest.raises(AgentRateLimited):
        office.heartbeat(credential)
    office.clock.now += 61
    assert office.overview()["agents"][0]["status"] == "unavailable"
    assert office.heartbeat(credential)["status"] == "active"
