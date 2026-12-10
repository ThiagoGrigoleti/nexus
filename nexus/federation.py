import json
import time
from contextlib import contextmanager
from secrets import token_urlsafe

from .core.storage import Conflict, dump, uid
from .federation_contracts import (
    ROLES, AgentTask, Handoff, SubtaskProposal, TaskLease, TaskResult, UsageRecord,
)
from .federation_registry import AgentAccessDenied, AgentRegistry, eligible, rank, token_hash


class Federation:
    def __init__(self, store, clock=time.time):
        self.store = store
        self.clock = clock
        self.registry = AgentRegistry()

    @staticmethod
    def _data(model):
        return dump(model.model_dump(mode="json"))

    @staticmethod
    def _get(db, table, key):
        row = db.execute(f"SELECT * FROM federation_{table} WHERE id=?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return row

    @staticmethod
    def _event(db, kind, now, *, objective=None, task=None, agent=None, **detail):
        db.execute("""INSERT INTO federation_events(objective_id,task_id,agent_id,kind,detail,created)
                      VALUES (?,?,?,?,?,?)""", (objective, task, agent, kind, dump(detail), now))

    def register(self, identity):
        with self.store.connect(True) as db:
            now = self.clock()
            credential = self.registry.register(db, identity, now)
            self._event(db, "agent_registered", now, agent=identity.id)
        return {"id": identity.id, "credential": credential}

    def agent_control(self, agent_id, action):
        with self.store.connect(True) as db:
            now = self.clock()
            credential = self.registry.control(db, agent_id, action)
            self._event(db, f"agent_{action}", now, agent=agent_id)
            if action in ("rotate", "revoke"):
                for row in db.execute("""SELECT * FROM federation_tasks WHERE agent_id=?
                                         AND state IN ('CLAIMED','RUNNING')""", (agent_id,)).fetchall():
                    self._fail_attempt(db, row, "agent_revoked", True, now)
            self._refresh(db, now)
        result = {"id": agent_id}
        if credential:
            result["credential"] = credential
        return result

    def objective(self, spec):
        payload = self._data(spec)
        with self.store.connect(True) as db:
            row = db.execute("SELECT * FROM federation_objectives WHERE idempotency=?", (spec.idempotency,)).fetchone()
            if row:
                if row["spec"] != payload:
                    raise Conflict("Objective idempotency key belongs to different input")
                return row["id"]
            if not db.execute("SELECT 1 FROM operations WHERE name=?", (spec.operation,)).fetchone():
                raise ValueError("Unknown operation")
            if db.execute("SELECT COUNT(*) FROM federation_objectives WHERE state='active'").fetchone()[0] >= 100:
                raise Conflict("Active objective limit reached")
            key, now = uid(), self.clock()
            db.execute("""INSERT INTO federation_objectives(id,idempotency,spec,operation,state,created)
                          VALUES (?,?,?,?,'active',?)""", (key, spec.idempotency, payload, spec.operation, now))
            self._event(db, "objective_created", now, objective=key)
            return key

    def _create_task(self, db, spec, now, parent=None, attempt=None, proposal=None):
        objective = self._get(db, "objectives", spec.objective_id)
        payload = self._data(spec)
        row = db.execute("SELECT * FROM federation_tasks WHERE objective_id=? AND idempotency=?",
                         (spec.objective_id, spec.idempotency)).fetchone()
        if row:
            if row["spec"] != payload or row["parent_id"] != parent:
                raise Conflict("Task idempotency key belongs to different input")
            return row["id"]
        if objective["state"] == "cancelled":
            raise Conflict("Objective is cancelled")
        if spec.deadline is not None and spec.deadline <= now:
            raise ValueError("Task deadline has already elapsed")
        if db.execute("SELECT COUNT(*) FROM federation_tasks WHERE objective_id=?",
                      (spec.objective_id,)).fetchone()[0] >= 100:
            raise Conflict("Task limit for objective reached")
        for dependency in set(spec.dependencies):
            if self._get(db, "tasks", dependency)["objective_id"] != spec.objective_id:
                raise ValueError("Dependencies must belong to the same objective")
        key = uid()
        initial_state = "BLOCKED" if spec.dependencies else "QUEUED"
        db.execute("""INSERT INTO federation_tasks(id,objective_id,parent_id,parent_attempt,proposal_index,
                                                  idempotency,spec,state,due,created,updated)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                   (key, spec.objective_id, parent, attempt, proposal, spec.idempotency, payload,
                    initial_state, now, now, now))
        db.executemany("INSERT INTO federation_dependencies VALUES (?,?)",
                       [(key, dependency) for dependency in spec.dependencies])
        self._event(db, "task_created", now, objective=spec.objective_id, task=key, parent=parent)
        self._refresh(db, now)
        return key

    def task(self, spec):
        spec = spec.model_copy(update={"dependencies": sorted(set(spec.dependencies))})
        with self.store.connect(True) as db:
            return self._create_task(db, spec, self.clock())

    @staticmethod
    def _state(db, row, state, now, *, due=None, reason=None):
        db.execute("""UPDATE federation_tasks SET state=?,lease_hash=NULL,lease_until=NULL,
                      updated=?,due=?,reason=? WHERE id=?""",
                   (state, now, due if due is not None else now, reason, row["id"]))

    def _fail_attempt(self, db, row, reason, retryable, now):
        spec = AgentTask.model_validate_json(row["spec"])
        next_due = now + min(30, 2 ** row["attempts"])
        has_time = spec.deadline is None or next_due < spec.deadline
        retry = retryable and row["attempts"] < spec.max_attempts and has_time
        outcome = "RETRY" if retry else "FAILED"
        self._state(db, row, "QUEUED" if retry else "FAILED", now,
                    due=next_due if retry else None, reason=reason)
        db.execute("UPDATE federation_attempts SET outcome=?,finished=? WHERE task_id=? AND attempt=?",
                   (outcome, now, row["id"], row["attempts"]))
        self._event(db, "attempt_retry" if retry else "attempt_failed", now, task=row["id"],
                    objective=row["objective_id"], agent=row["agent_id"], attempt=row["attempts"], reason=reason)

    def _refresh(self, db, now):
        expired = db.execute("""SELECT * FROM federation_tasks WHERE state IN ('CLAIMED','RUNNING')
                                AND lease_until<=?""", (now,)).fetchall()
        for row in expired:
            self._fail_attempt(db, row, "lease_expired", True, now)
        overdue = db.execute("""SELECT * FROM federation_tasks WHERE state IN ('QUEUED','BLOCKED','REVISION_REQUIRED')
                                AND json_extract(spec,'$.deadline')<=?""", (now,)).fetchall()
        for row in overdue:
            self._state(db, row, "FAILED", now, reason="deadline_expired")
            self._event(db, "deadline_expired", now, objective=row["objective_id"], task=row["id"])
        blocked = db.execute("""SELECT t.* FROM federation_tasks AS t WHERE state='BLOCKED'
                               AND NOT EXISTS (SELECT 1 FROM federation_dependencies d
                               JOIN federation_tasks parent ON d.prerequisite_id=parent.id
                               WHERE d.task_id=t.id AND parent.state<>'ACCEPTED')""").fetchall()
        for row in blocked:
            self._state(db, row, "QUEUED", now)
            self._event(db, "dependencies_accepted", now, objective=row["objective_id"], task=row["id"])
        db.execute("""UPDATE federation_tasks SET reason='prerequisite_failed',updated=?
                      WHERE state='BLOCKED' AND reason IS NULL AND EXISTS
                      (SELECT 1 FROM federation_dependencies d JOIN federation_tasks p ON p.id=d.prerequisite_id
                       WHERE d.task_id=federation_tasks.id AND p.state IN ('FAILED','CANCELLED'))""", (now,))

    def _cancel(self, db, row, now):
        self._state(db, row, "CANCELLED", now, reason="operator_cancelled")
        db.execute("""UPDATE federation_attempts SET outcome='CANCELLED',finished=COALESCE(finished,?)
                      WHERE task_id=? AND attempt=? AND (outcome IS NULL OR outcome='SUBMITTED')""",
                   (now, row["id"], row["attempts"]))
        self._event(db, "task_cancelled", now, objective=row["objective_id"], task=row["id"], agent=row["agent_id"])

    def cancel(self, task_id):
        with self.store.connect(True) as db:
            row = self._get(db, "tasks", task_id)
            if row["state"] == "CANCELLED":
                return
            if row["state"] in ("ACCEPTED", "FAILED"):
                raise Conflict("Task is already terminal")
            now = self.clock()
            self._cancel(db, row, now)
            self._refresh(db, now)

    def objective_control(self, objective_id, action):
        with self.store.connect(True) as db:
            row = self._get(db, "objectives", objective_id)
            state = {"pause": "paused", "resume": "active", "cancel": "cancelled"}[action]
            if row["state"] == state:
                return
            if row["state"] == "cancelled":
                raise Conflict("Objective is cancelled")
            now = self.clock()
            db.execute("UPDATE federation_objectives SET state=? WHERE id=?", (state, objective_id))
            self._event(db, f"objective_{state}", now, objective=objective_id)
            if state == "cancelled":
                rows = db.execute("""SELECT * FROM federation_tasks WHERE objective_id=?
                                     AND state NOT IN ('ACCEPTED','FAILED','CANCELLED')""", (objective_id,)).fetchall()
                for task in rows:
                    self._cancel(db, task, now)

    @contextmanager
    def _worker(self, credential):
        failure = None
        with self.store.connect(True) as db:
            now = self.clock()
            identity = self.registry.authenticate(db, credential, now)
            self._refresh(db, now)
            db.execute("SAVEPOINT request")
            try:
                yield db, identity, now
            except (AgentAccessDenied, Conflict, KeyError, ValueError) as error:
                db.execute("ROLLBACK TO request")
                failure = error
            db.execute("RELEASE request")
        if failure is not None:
            raise failure

    def heartbeat(self, credential):
        with self._worker(credential) as (_, identity, _):
            return {"id": identity.id, "status": "simulated" if identity.simulated else "active"}

    @staticmethod
    def _stopped(db):
        return bool(db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0])

    def claim(self, credential):
        with self._worker(credential) as (db, identity, now):
            if self._stopped(db):
                return None
            workers = list(self.registry.available(db, now))
            if identity.id not in {worker.id for worker in workers}:
                return None
            metrics = self.registry.metrics(db)
            tasks = db.execute("""SELECT t.*,o.operation,o.spec AS objective_spec FROM federation_tasks t
                                  JOIN federation_objectives o ON o.id=t.objective_id
                                  JOIN operations p ON p.name=o.operation
                                  WHERE t.state IN ('QUEUED','REVISION_REQUIRED') AND t.due<=?
                                    AND o.state='active' AND p.paused=0
                                  ORDER BY COALESCE(json_extract(t.spec,'$.deadline'),1e20),t.due,t.created,t.id""",
                               (now,))
            for row in tasks:
                spec = AgentTask.model_validate_json(row["spec"])
                if not eligible(identity, spec, row["operation"]):
                    continue
                supported = [worker for worker in workers if eligible(worker, spec, row["operation"])]
                remaining = spec.timeout_seconds if spec.deadline is None else min(spec.timeout_seconds, spec.deadline - now)
                first = min(supported, key=lambda worker: rank(worker, metrics, remaining))
                if first.id == identity.id:
                    return self._new_handoff(db, row, spec, identity.id, now, remaining)
            return None

    def _new_handoff(self, db, row, spec, agent_id, now, remaining):
        token, attempt = token_urlsafe(32), row["attempts"] + 1
        digest, expires = token_hash(token), now + remaining
        db.execute("""UPDATE federation_tasks SET state='CLAIMED',attempts=?,agent_id=?,lease_hash=?,
                      lease_until=?,updated=?,reason=NULL WHERE id=?""",
                   (attempt, agent_id, digest, expires, now, row["id"]))
        db.execute("""INSERT INTO federation_attempts(task_id,attempt,agent_id,lease_hash,claimed)
                      VALUES (?,?,?,?,?)""", (row["id"], attempt, agent_id, digest, now))
        self._event(db, "task_claimed", now, objective=row["objective_id"], task=row["id"], agent=agent_id, attempt=attempt)
        upstream = []
        for predecessor in db.execute("""SELECT a.result FROM federation_dependencies d
                                         JOIN federation_tasks t ON t.id=d.prerequisite_id
                                         JOIN federation_attempts a ON a.task_id=t.id AND a.attempt=t.attempts
                                         WHERE d.task_id=? ORDER BY t.created,t.id""", (row["id"],)):
            result = TaskResult.model_validate_json(predecessor["result"])
            upstream.append(result.model_copy(update={"usage": UsageRecord(), "proposals": []}))
        revision = db.execute("""SELECT json_extract(detail,'$.note') FROM federation_events
                                 WHERE task_id=? AND kind='review_revise' ORDER BY id DESC LIMIT 1""",
                              (row["id"],)).fetchone()
        task = SubtaskProposal.model_validate(spec.model_dump(include=set(SubtaskProposal.model_fields)))
        return Handoff(task_id=row["id"], task=task, objective=json.loads(row["objective_spec"])["title"],
                       operation=row["operation"], upstream=upstream, revision_note=revision[0] if revision else None,
                       lease=TaskLease(token=token, attempt=attempt, expires_at=expires))

    def _owned(self, db, agent_id, task_id, token):
        row = db.execute("""SELECT * FROM federation_tasks WHERE id=? AND agent_id=? AND lease_hash=?
                            AND state IN ('CLAIMED','RUNNING')""", (task_id, agent_id, token_hash(token))).fetchone()
        if not row or self._stopped(db):
            raise Conflict("Lease is inactive")
        return row

    def start(self, credential, task_id, token):
        with self._worker(credential) as (db, identity, now):
            row = self._owned(db, identity.id, task_id, token)
            if row["state"] == "RUNNING":
                return
            db.execute("UPDATE federation_tasks SET state='RUNNING',updated=? WHERE id=?", (now, task_id))
            db.execute("UPDATE federation_attempts SET started=? WHERE task_id=? AND attempt=?",
                       (now, task_id, row["attempts"]))
            self._event(db, "task_started", now, objective=row["objective_id"], task=task_id,
                        agent=identity.id, attempt=row["attempts"])

    def submit(self, credential, task_id, token, result):
        payload = self._data(result)
        with self._worker(credential) as (db, identity, now):
            previous = db.execute("""SELECT result FROM federation_attempts WHERE task_id=? AND agent_id=?
                                     AND lease_hash=? AND result IS NOT NULL""",
                                  (task_id, identity.id, token_hash(token))).fetchone()
            if previous:
                if previous["result"] != payload:
                    raise Conflict("Lease is already bound to another result")
                return
            row = self._owned(db, identity.id, task_id, token)
            if row["state"] != "RUNNING":
                raise Conflict("Start the lease before submitting a result")
            spec = AgentTask.model_validate_json(row["spec"])
            delivered = [artifact.deliverable for artifact in result.artifacts]
            if sorted(delivered) != sorted(spec.deliverables):
                raise ValueError("Result must match the requested deliverables exactly")
            if result.proposals and row["parent_id"] is not None:
                raise ValueError("Only top-level tasks can propose subtasks")
            if any(artifact.muse_asset for artifact in result.artifacts):
                objective = self._get(db, "objectives", row["objective_id"])
                if objective["operation"] != "media_factory":
                    raise ValueError("Muse assets belong to the media_factory operation")
                for artifact in result.artifacts:
                    if artifact.muse_asset and not db.execute("SELECT 1 FROM muse_assets WHERE digest=?",
                                                              (artifact.muse_asset,)).fetchone():
                        raise ValueError("Unknown Muse asset")
            self._state(db, row, "SUBMITTED", now)
            db.execute("""UPDATE federation_attempts SET outcome='SUBMITTED',result=?,finished=?,cost_micro_usd=?
                          WHERE task_id=? AND attempt=?""",
                       (payload, now, result.usage.cost_micro_usd, task_id, row["attempts"]))
            self._event(db, "task_submitted", now, objective=row["objective_id"], task=task_id,
                        agent=identity.id, attempt=row["attempts"])

    def fail(self, credential, task_id, token, reason, retryable):
        with self._worker(credential) as (db, identity, now):
            row = self._owned(db, identity.id, task_id, token)
            self._fail_attempt(db, row, reason, retryable, now)
            self._refresh(db, now)

    def review(self, task_id, decision):
        with self.store.connect(True) as db:
            row = self._get(db, "tasks", task_id)
            previous = db.execute("""SELECT detail FROM federation_events WHERE task_id=? AND kind=?
                                     AND json_extract(detail,'$.attempt')=? ORDER BY id DESC LIMIT 1""",
                                  (task_id, f"review_{decision.action}", decision.attempt)).fetchone()
            payload = self._data(decision)
            if previous:
                if previous["detail"] != payload:
                    raise Conflict("Review decision already recorded")
                return
            if row["attempts"] != decision.attempt or row["state"] not in ("SUBMITTED", "REVIEWING"):
                raise Conflict("Review is stale or task is not awaiting review")
            spec = AgentTask.model_validate_json(row["spec"])
            now = self.clock()
            state = {"begin": "REVIEWING", "accept": "ACCEPTED", "reject": "FAILED",
                     "revise": "REVISION_REQUIRED"}[decision.action]
            reason = None
            if state == "REVISION_REQUIRED":
                if row["attempts"] >= spec.max_attempts:
                    state, reason = "FAILED", "revision_limit"
                elif spec.deadline is not None and spec.deadline <= now:
                    state, reason = "FAILED", "deadline_expired"
            if decision.action == "reject":
                reason = "review_rejected"
            self._state(db, row, state, now, reason=reason)
            if state != "REVIEWING":
                db.execute("UPDATE federation_attempts SET outcome=?,score=? WHERE task_id=? AND attempt=?",
                           (state, decision.score, task_id, decision.attempt))
            self._event(db, f"review_{decision.action}", now, objective=row["objective_id"],
                        task=task_id, agent=row["agent_id"], **decision.model_dump(mode="json"))
            self._refresh(db, now)

    def approve_proposal(self, task_id, attempt, index):
        with self.store.connect(True) as db:
            row = self._get(db, "tasks", task_id)
            if row["state"] != "ACCEPTED" or row["attempts"] != attempt or row["parent_id"]:
                raise Conflict("Proposals require an accepted top-level result")
            current = db.execute("SELECT result FROM federation_attempts WHERE task_id=? AND attempt=?",
                                 (task_id, attempt)).fetchone()
            result = TaskResult.model_validate_json(current["result"])
            if not 0 <= index < len(result.proposals):
                raise KeyError(index)
            parent = AgentTask.model_validate_json(row["spec"])
            subtask = AgentTask(**result.proposals[index].model_dump(), objective_id=row["objective_id"],
                                idempotency=f"proposal-{task_id}-{attempt}-{index}", dependencies=[task_id],
                                deadline=parent.deadline, simulated=parent.simulated,
                                timeout_seconds=parent.timeout_seconds, max_attempts=parent.max_attempts)
            return self._create_task(db, subtask, self.clock(), task_id, attempt, index)

    @staticmethod
    def _objective_view(row):
        return json.loads(row["spec"]) | {"id": row["id"], "state": row["state"], "created": row["created"]}

    @staticmethod
    def _task_view(row):
        fields = ("id", "state", "attempts", "agent_id", "due", "lease_until", "parent_id",
                  "reason", "created", "updated")
        return json.loads(row["spec"]) | {field: row[field] for field in fields}

    def task_detail(self, task_id):
        with self.store.connect(True) as db:
            self._refresh(db, self.clock())
            item = self._task_view(self._get(db, "tasks", task_id))
            history = db.execute("""SELECT attempt,agent_id,claimed,started,finished,outcome,result,score,cost_micro_usd
                                    FROM federation_attempts WHERE task_id=? ORDER BY attempt""", (task_id,))
            item["history"] = [dict(row) | {"result": json.loads(row["result"]) if row["result"] else None}
                               for row in history]
            rows = db.execute("SELECT * FROM federation_events WHERE task_id=? ORDER BY id", (task_id,))
            item["events"] = self._event_views(rows)
            return item

    @staticmethod
    def _event_views(rows):
        return [dict(row) | {"detail": json.loads(row["detail"])} for row in rows]

    def overview(self):
        with self.store.connect(True) as db:
            now = self.clock()
            self._refresh(db, now)
            metrics = self.registry.metrics(db)
            objectives = db.execute("SELECT * FROM federation_objectives ORDER BY created DESC,id LIMIT 100")
            tasks = db.execute("SELECT * FROM federation_tasks ORDER BY updated DESC,id LIMIT 100")
            events = db.execute("SELECT * FROM federation_events ORDER BY id DESC LIMIT 100")
            counts = db.execute("SELECT state,COUNT(*) FROM federation_tasks GROUP BY state")
            return {
                "roles": ROLES,
                "agents": self.registry.overview(db, now, metrics),
                "objectives": [self._objective_view(row) for row in objectives],
                "tasks": [self._task_view(row) for row in tasks],
                "events": self._event_views(events),
                "metrics": {"task_states": dict(counts), "by_agent": metrics},
            }
