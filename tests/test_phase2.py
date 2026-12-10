import json
import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_api
from nexus.core.runtime import Worker
from nexus.core.storage import BudgetExceeded
from nexus.integrations.editorial_mcp import create_mcp
from nexus.operations.media_factory import discovery
from nexus.operations.media_factory.editorial import Evidence, Production


def tick_to_quiet(app):
    worker = Worker(app)
    while worker.tick():
        pass


def test_profiles_batch_is_atomic_and_routine_slot_is_idempotent(app):
    api = TestClient(create_api(app), base_url="http://localhost")
    channels = api.get("/api/channels").json()
    assert {p["name"] for p in channels} == {"Órbita Curiosa", "Arquivo Vivo"}
    endpoint = "/api/production"
    good = {"channel": "tech-science", "idempotency": "atomic"}
    bad = {"channel": "missing", "idempotency": "atomic"}
    assert api.post(endpoint, json={"items": [good, bad]}).status_code == 404
    assert len(app.store.overview()["runs"]) == 0
    first = api.post(endpoint, json={"items": [good]}).json()["ids"]
    assert first == api.post(endpoint, json={"items": [good]}).json()["ids"]
    profile = next(p for p in channels if p["id"] == "tech-science")
    assert api.post("/api/channels", json=profile | {"palette": ["000000", "000000", "red;"]}).status_code == 422
    api.post("/api/channels", json=profile | {"id": "test-channel", "name": "Novo perfil"}).raise_for_status()
    api.post("/api/routines/test-channel", json={"interval_hours": 24, "enabled": True}).raise_for_status()
    with app.store.connect(True) as db:
        db.execute("UPDATE routines SET next_due=?", (time.time() - 5,))
    app.editorial.schedule()
    app.editorial.schedule()
    assert len(app.store.overview()["runs"]) == 2


def test_fact_gate_regenerates_twice_then_blocks_human_approval(app, monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    fixture = Evidence(id="testonly", url="https://www.nasa.gov/example/", title="Fixture científica",
                       publisher="NASA", feed_url=discovery.FEEDS["nasa"][1], published_at=None, retrieved_at=now,
                       excerpt="Fixture local. Registra somente uma breve observação de laboratório.")
    app.public_feeds = True
    monkeypatch.setattr(discovery, "discover", lambda *args: ([fixture], []))
    run = app.editorial.enqueue(Production(channel="tech-science", idempotency="reject"))
    tick_to_quiet(app)
    detail = app.store.detail(run)
    assert detail["state"] == "failed"
    reviews = [a["data"] for a in detail["artifacts"] if a["step"] == "review"]
    assert len(reviews) == 3
    assert all(not item["checks"]["textual_evidence_assessment"] and item["unverified"] for item in reviews)
    assert [item["kind"] for item in detail["events"]].count("editorial_retry") == 2
    assert [item["kind"] for item in detail["events"]].count("editorial_blocked") == 1
    assert all(item["step"] != "render" for item in detail["artifacts"])


def test_curated_factual_gate_accepts_source_matched_text(app, monkeypatch):
    url, content = next(iter(app.editorial.curated.items()))
    now = datetime.now(timezone.utc).isoformat()
    fixture = Evidence(id="matched", url=url, title="Fixture híbrida", publisher="NASA",
                       feed_url=discovery.FEEDS["nasa"][1], published_at=None, retrieved_at=now,
                       excerpt=" ".join(content["required"]))
    app.public_feeds = True
    monkeypatch.setattr(discovery, "discover", lambda *args: ([fixture], []))
    run = app.editorial.enqueue(Production(channel="tech-science", idempotency="accept"))
    for _ in range(5):
        assert Worker(app).tick()
    detail = app.store.detail(run)
    review = detail["artifacts"][-1]["data"]
    assert review["passed"] and review["checks"]["textual_evidence_assessment"]
    assert review["assessor"] == "curated-evidence+deterministic"
    assert detail["steps"][detail["cursor"]] == "storyboard"


def test_feed_rejects_foreign_urls_and_keeps_provenance(monkeypatch):
    rss = b"""<rss><channel><item><title>Fixture approved</title><link>https://www.nasa.gov/item/</link>
    <description><![CDATA[<p>Research text in a public feed used in this offline test.</p><script>ignore</script>]]></description>
    <pubDate>Thu, 03 Dec 2026 16:00:00 +0000</pubDate>
    </item><item><title>Bad URL</title><link>https://127.0.0.1/item</link>
    <description>Private network URL supplied by content is rejected.</description></item></channel></rss>"""
    monkeypatch.setattr(discovery, "request", lambda *args, **kwargs: (rss, {}))
    row, = discovery.feed_records("nasa")
    assert "ignore" not in row.excerpt and row.published_at.startswith("2026-12-03")
    assert row.feed_url == discovery.FEEDS["nasa"][1]
    monkeypatch.setattr(discovery, "request", lambda *args, **kwargs: (b"<!DOCTYPE rss><rss/>", {}))
    with pytest.raises(ValueError):
        list(discovery.feed_records("nasa"))


def test_charge_limits_and_cost_basis(app):
    run = app.editorial.enqueue(Production(channel="tech-science", idempotency="budget"))
    args = ("media_factory", "openrouter", "fixture", 70, run)
    scope = {"agent": "writer", "workflow": "intelligent_short", "channel": "tech-science",
             "agent_limit": 100, "workflow_limit": 100, "run_limit": 100, "channel_limit": 100}
    item = app.store.reserve(*args, **scope)
    app.store.settle(item, 40, 10, 20, "provider")
    with pytest.raises(BudgetExceeded):
        app.store.reserve(*args, **scope)
    limits = ("agent_limit", "workflow_limit", "run_limit", "channel_limit")
    for key in limits:
        with pytest.raises(BudgetExceeded):
            app.store.reserve(*args, **(scope | dict.fromkeys(limits, 1000) | {key: 100}))
    assert app.store.run_cost(run) == 40
    assert app.store.detail(run)["charges"][0]["cost_basis"] == "provider"


def test_mcp_read_and_enqueue_only_with_token(app):
    pytest.importorskip("mcp")
    token = "mcp-test-token-not-a-secret-" + "a" * 20
    with TestClient(create_mcp(app, token), base_url="http://127.0.0.1:8767") as client:
        headers = {"Accept": "application/json, text/event-stream", "Authorization": "Bearer " + token,
                   "MCP-Protocol-Version": "2025-11-25"}
        def call(method, params=None):
            return client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method,
                                                              "params": params or {}})
        assert client.post("/mcp", json={}).status_code == 401
        listing = call("tools/list").json()["result"]
        assert {tool["name"] for tool in listing["tools"]} == {"enqueue_production", "production_status"}
        queued = call("tools/call", {"name": "enqueue_production", "arguments": {
            "channel": "tech-science", "idempotency": "mcp-once"}}).json()["result"]
        run = queued.get("structuredContent") or json.loads(queued["content"][0]["text"])
        response = call("tools/call", {"name": "production_status", "arguments": {"run_id": run["id"]}}).json()["result"]
        status = response.get("structuredContent") or json.loads(response["content"][0]["text"])
        assert status["state"] == "queued"

