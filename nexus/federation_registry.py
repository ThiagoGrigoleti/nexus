import json
from hashlib import sha256
from secrets import token_urlsafe

from .core.storage import Conflict, dump
from .federation_contracts import AgentIdentity


HEARTBEAT_TTL = 60
RATE_LIMIT = 90


class AgentAccessDenied(Exception):
    pass


class AgentRateLimited(Exception):
    pass


def token_hash(token):
    return sha256(token.encode("utf-8")).hexdigest()


class AgentRegistry:
    def register(self, db, agent: AgentIdentity, now):
        existing = db.execute("SELECT 1 FROM federation_agents WHERE id=?", (agent.id,)).fetchone()
        if existing:
            raise Conflict("Agent identity already registered")
        for capability in agent.capabilities:
            for operation in capability.operations:
                if not db.execute("SELECT 1 FROM operations WHERE name=?", (operation,)).fetchone():
                    raise ValueError("Unknown operation")
        credential = token_urlsafe(32)
        db.execute("""INSERT INTO federation_agents(id,identity,token_hash,status,created)
                      VALUES (?,?,?,'awaiting_authorization',?)""",
                   (agent.id, dump(agent.model_dump(mode="json")), token_hash(credential), now))
        return credential

    def control(self, db, agent_id, action):
        row = db.execute("SELECT status FROM federation_agents WHERE id=?", (agent_id,)).fetchone()
        if row is None:
            raise KeyError(agent_id)
        if action == "authorize" and row["status"] != "awaiting_authorization":
            raise Conflict("Agent is not awaiting authorization")
        if action == "rotate":
            credential = token_urlsafe(32)
            db.execute("""UPDATE federation_agents SET token_hash=?,status='awaiting_authorization',
                          heartbeat=NULL,request_count=0,requests_since=0 WHERE id=?""",
                       (token_hash(credential), agent_id))
            return credential
        status = {"authorize": "authorized", "revoke": "revoked"}[action]
        db.execute("UPDATE federation_agents SET status=?,heartbeat=NULL WHERE id=?", (status, agent_id))
        return None

    def authenticate(self, db, credential, now):
        if len(credential) != 43:
            raise AgentAccessDenied()
        row = db.execute("SELECT * FROM federation_agents WHERE token_hash=? AND status='authorized'",
                         (token_hash(credential),)).fetchone()
        if row is None:
            raise AgentAccessDenied()
        new_window = now - row["requests_since"] >= 60
        if not new_window and row["request_count"] >= RATE_LIMIT:
            raise AgentRateLimited()
        db.execute("""UPDATE federation_agents SET heartbeat=?,requests_since=?,request_count=?
                      WHERE id=?""", (now, now if new_window else row["requests_since"],
                                      1 if new_window else row["request_count"] + 1, row["id"]))
        identity = AgentIdentity.model_validate_json(row["identity"])
        if "editorial_work" not in identity.permissions:
            raise AgentAccessDenied()
        return identity

    @staticmethod
    def metrics(db):
        rows = db.execute("""
            SELECT agent_id, COUNT(*) AS attempts,
                   SUM(CASE WHEN outcome='ACCEPTED' THEN 1 ELSE 0 END) AS accepted,
                   SUM(CASE WHEN outcome IN ('FAILED','RETRY','REVISION_REQUIRED') THEN 1 ELSE 0 END) AS failed,
                   SUM(CASE WHEN outcome IN ('ACCEPTED','FAILED','RETRY','REVISION_REQUIRED') THEN 1 ELSE 0 END) AS resolved,
                   AVG(score) AS quality_score, AVG(finished - COALESCE(started,claimed)) AS latency_seconds,
                   SUM(cost_micro_usd) AS reported_cost_micro_usd, COUNT(cost_micro_usd) AS cost_reports,
                   AVG(CASE WHEN outcome='ACCEPTED' THEN cost_micro_usd END) AS reported_cost_per_accepted_micro_usd
            FROM federation_attempts GROUP BY agent_id
        """)
        return {row["agent_id"]: dict(row) | {
            "success_rate": row["accepted"] / row["resolved"] if row["resolved"] else None
        } for row in rows}

    def overview(self, db, now, metrics):
        agents = []
        for row in db.execute("SELECT id,identity,status,heartbeat,created FROM federation_agents ORDER BY id"):
            identity = json.loads(row["identity"])
            status = row["status"]
            if status == "authorized":
                fresh = row["heartbeat"] is not None and now - row["heartbeat"] < HEARTBEAT_TTL
                status = ("simulated" if identity["simulated"] else "active") if fresh else "unavailable"
            agents.append(identity | {"status": status, "heartbeat": row["heartbeat"],
                                      "metrics": metrics.get(row["id"])})
        return agents

    def available(self, db, now):
        rows = db.execute("""SELECT a.identity,COUNT(t.id) AS in_flight FROM federation_agents a
                             LEFT JOIN federation_tasks t ON t.agent_id=a.id AND t.state IN ('CLAIMED','RUNNING')
                             WHERE a.status='authorized' AND a.heartbeat>? GROUP BY a.id""", (now - HEARTBEAT_TTL,))
        for row in rows:
            agent = AgentIdentity.model_validate_json(row["identity"])
            if row["in_flight"] < agent.concurrency:
                yield agent


def eligible(agent, task, operation):
    return (task.simulated == agent.simulated and "editorial_work" in agent.permissions
            and agent.observed_quota != 0
            and agent.marginal_cost_micro_usd == task.budget_micro_usd
            and any(grant.name == task.capability and operation in grant.operations for grant in agent.capabilities))


def rank(agent, metrics, remaining_seconds):
    history = metrics.get(agent.id, {})
    quality = history.get("quality_score")
    success_rate = history.get("success_rate")
    cost = agent.marginal_cost_micro_usd
    latency = history.get("latency_seconds")
    fits_deadline = latency is None or latency <= remaining_seconds
    return (not fits_deadline, -(quality if quality is not None else 50),
            -(success_rate if success_rate is not None else 0.5),
            cost is None, cost or 0, latency is None, latency or 0, agent.id)
