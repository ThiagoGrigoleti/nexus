import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .contracts import Approval, Artifact, Budget, Execution

SCHEMA_VERSION = 10


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def uid():
    return uuid4().hex


def period():
    return datetime.now(timezone.utc).strftime("%Y-%m")


class Conflict(Exception):
    pass


class BudgetExceeded(Exception):
    pass


class Store:
    def __init__(self, root: Path, registry, monthly_micro_usd: int, concurrency: int):
        if not root.is_absolute() or root.drive.startswith("\\\\") or str(root).startswith("//"):
            raise ValueError("NEXUS requires an absolute local data directory")
        self.root = root.resolve()
        if self.root.drive.startswith("\\\\") or str(self.root).startswith("//"):
            raise ValueError("Network paths are disabled")
        if os.name == "nt":
            from ctypes import windll
            if windll.kernel32.GetDriveTypeW(self.root.anchor) not in (2, 3, 6):
                raise ValueError("NEXUS requires a local Windows drive")
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "nexus.sqlite3"
        if self.path.is_symlink() or self.path.resolve() != self.path:
            raise ValueError("Database must reside in the local data directory")
        self.registry = registry
        self.monthly_micro_usd = monthly_micro_usd
        self.concurrency = concurrency
        with self.connect() as db:
            databases = db.execute("PRAGMA database_list").fetchall()
            if len(databases) != 1 or Path(databases[0]["file"]).resolve() != self.path:
                raise RuntimeError("SQLite local connection could not be confirmed")
            db.execute("PRAGMA journal_mode=WAL")
        with self.connect(True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not 0 <= version <= SCHEMA_VERSION:
                raise RuntimeError("Unsupported database version")
            for next_version in range(version + 1, SCHEMA_VERSION + 1):
                migrations = Path(__file__).resolve().parents[1] / "migrations"
                script = (migrations / f"{next_version:03d}.sql").read_text(encoding="utf-8")
                statement = ""
                for line in script.splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        db.execute(statement)
                        statement = ""
                if statement.strip():
                    raise RuntimeError("Incomplete migration statement")
                db.execute(f"PRAGMA user_version={next_version}")
            db.executemany("INSERT OR IGNORE INTO operations(name) VALUES (?)",
                           [(name,) for name in registry.operations])

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(str(self.path), timeout=15, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        finally:
            db.close()

    @staticmethod
    def event(db, run_id, kind, **detail):
        db.execute("INSERT INTO events(run_id,kind,detail,created) VALUES (?,?,?,?)",
                   (run_id, kind, dump(detail), time.time()))

    def enqueue(self, operation, workflow, raw, key, due=None):
        with self.connect(True) as db:
            return self.insert_run(db, operation, workflow, raw, key, due)

    def insert_run(self, db, operation, workflow, raw, key, due=None):
        validated = self.registry.workflow(operation, workflow).input_schema.model_validate(raw)
        data, now = dump(validated.model_dump(mode="json")), time.time()
        run_id = uid()
        row = db.execute("SELECT id,input FROM runs WHERE operation=? AND workflow=? AND idempotency=?",
                         (operation, workflow, key)).fetchone()
        if row:
            if row["input"] != data:
                raise Conflict("Idempotency key is already bound to different input")
            return row["id"]
        db.execute("""INSERT INTO runs(id,operation,workflow,idempotency,input,state,due,created)
                      VALUES (?,?,?,?,?,'queued',?,?)""",
                   (run_id, operation, workflow, key, data, now if due is None else due, now))
        self.event(db, run_id, "queued")
        return run_id

    def _fail(self, db, row, reason, retryable=True):
        task = self.registry.workflow(row["operation"], row["workflow"]).tasks[row["cursor"]]
        if row["cancel_requested"]:
            state = "cancelled"
        elif retryable and row["attempt"] < task.attempts:
            state = "queued"
        else:
            state = "failed"
        db.execute("UPDATE runs SET state=?,lease=NULL,due=? WHERE id=?",
                   (state, time.time() + min(30, 2 ** min(5, row["attempt"])), row["id"]))
        self.event(db, row["id"], state, step=task.name, attempt=row["attempt"], reason=reason)

    def claim(self):
        now = time.time()
        with self.connect(True) as db:
            for row in db.execute("SELECT * FROM runs WHERE state='running' AND deadline<=?", (now,)).fetchall():
                self._fail(db, row, "lease_expired")
            if db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]:
                return None
            if db.execute("SELECT COUNT(*) FROM runs WHERE state='running'").fetchone()[0] >= self.concurrency:
                return None
            row = db.execute("""SELECT r.* FROM runs r JOIN operations o ON o.name=r.operation
                                WHERE r.state='queued' AND r.due<=? AND o.paused=0
                                ORDER BY r.due,r.created LIMIT 1""", (now,)).fetchone()
            if row is None:
                return None
            task = self.registry.workflow(row["operation"], row["workflow"]).tasks[row["cursor"]]
            token, deadline = uid(), now + task.timeout
            db.execute("UPDATE runs SET state='running',attempt=attempt+1,lease=?,deadline=? WHERE id=?",
                       (token, deadline, row["id"]))
            self.event(db, row["id"], "started", step=task.name, attempt=row["attempt"] + 1)
        values = dict(row) | {"state": "running", "attempt": row["attempt"] + 1, "deadline": deadline}
        return Execution.model_validate({name: values[name] for name in Execution.model_fields}), token, json.loads(row["input"])

    @staticmethod
    def owned(db, run_id, token):
        return db.execute("SELECT * FROM runs WHERE id=? AND state='running' AND lease=?",
                          (run_id, token)).fetchone()

    def assert_active(self, run_id, token):
        with self.connect() as db:
            row = self.owned(db, run_id, token)
            stopped = db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]
            if not row or row["cancel_requested"] or row["deadline"] <= time.time() or stopped:
                raise InterruptedError("Execution inactive")

    def fail(self, run_id, token, reason, retryable=True):
        with self.connect(True) as db:
            row = self.owned(db, run_id, token)
            if row:
                self._fail(db, row, reason, retryable)

    def finish(self, execution, token, task, data, files, retry_from=None):
        with self.connect(True) as db:
            row = self.owned(db, execution.id, token)
            if not row:
                return False
            if row["cancel_requested"] or row["deadline"] <= time.time():
                self._fail(db, row, "execution_inactive")
                return False
            if task.handler is None:
                db.execute("UPDATE runs SET state='approval',lease=NULL WHERE id=?", (execution.id,))
                self.event(db, execution.id, "approval_requested", step=task.name)
                return True
            if retry_from is not None:
                names = [item.name for item in self.registry.workflow(row["operation"], row["workflow"]).tasks]
                target = names.index(retry_from)
                if target >= row["cursor"]:
                    raise ValueError("Regeneration requires an earlier step")
                recent = db.execute("""SELECT COUNT(*) FROM events WHERE run_id=? AND kind='editorial_retry'
                                       AND json_extract(detail,'$.generation')=?""",
                                    (execution.id, row["generation"])).fetchone()[0]
                self._checkpoint(db, row, task.name, data, files,
                                 transition=(target, "queued") if recent < 2 else (row["cursor"], "failed"))
                self.event(db, execution.id, "editorial_retry" if recent < 2 else "editorial_blocked",
                           generation=row["generation"], step=retry_from, checks=data.get("checks", {}),
                           reasons=data.get("reasons", []))
            else:
                self._checkpoint(db, row, task.name, data, files)
            return True

    def _checkpoint(self, db, row, step, data, files, transition=None):
        version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM artifacts WHERE run_id=? AND step=?",
                             (row["id"], step)).fetchone()[0]
        db.execute("INSERT INTO artifacts VALUES (?,?,?,?,?,?,?,?,?)",
                   (uid(), row["id"], step, version, row["generation"], row["cursor"],
                    dump(data), dump(files), time.time()))
        tasks = self.registry.workflow(row["operation"], row["workflow"]).tasks
        cursor = row["cursor"] + 1
        state = "completed" if cursor == len(tasks) else "queued"
        if transition:
            cursor, state = transition
        db.execute("UPDATE runs SET state=?,cursor=?,attempt=0,lease=NULL,due=? WHERE id=?",
                   (state, cursor, time.time(), row["id"]))
        self.event(db, row["id"], "checkpoint", step=step, version=version, next_state=state)
        if state == "completed":
            db.execute("INSERT OR REPLACE INTO memory VALUES (?,'episodic',?,?,?)",
                       (row["operation"], row["id"], dump({"workflow": row["workflow"],
                         "last_step": step, "result": data}), time.time()))

    def approve(self, run_id, decision, actor, generation, cursor, destination="mock"):
        with self.connect(True) as db:
            row = self._run(db, run_id)
            if row["state"] != "approval" or (row["generation"], row["cursor"]) != (generation, cursor):
                raise Conflict("Approval is stale or the execution is not waiting for approval")
            db.execute("INSERT INTO approvals VALUES (?,?,?,?,?,?)",
                       (run_id, row["generation"], row["cursor"], decision, actor, time.time()))
            self.event(db, run_id, decision, actor=actor)
            if decision == "approved":
                task = self.registry.workflow(row["operation"], row["workflow"]).tasks[row["cursor"]]
                approval = Approval(run_id=run_id, generation=row["generation"], decision=decision,
                                    actor=actor, destination=destination)
                self._checkpoint(db, row, task.name, task.schema.model_validate(approval.model_dump()).model_dump(mode="json"), {})
            else:
                db.execute("UPDATE runs SET state='rejected' WHERE id=?", (run_id,))

    @staticmethod
    def _run(db, run_id):
        row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return row

    def control(self, run_id, action, step=None):
        with self.connect(True) as db:
            row = self._run(db, run_id)
            state = row["state"]
            if action == "cancel" and state in ("running", "queued", "paused", "approval"):
                db.execute("UPDATE runs SET cancel_requested=1,state=? WHERE id=?",
                           ("running" if state == "running" else "cancelled", run_id))
            elif action == "pause" and state == "queued":
                db.execute("UPDATE runs SET state='paused' WHERE id=?", (run_id,))
            elif action == "resume" and state == "paused":
                db.execute("UPDATE runs SET state='queued' WHERE id=?", (run_id,))
            elif action == "rerun" and state in ("failed", "completed", "rejected", "cancelled", "paused"):
                tasks = self.registry.workflow(row["operation"], row["workflow"]).tasks
                names = [task.name for task in tasks]
                if step not in names or names.index(step) > row["cursor"]:
                    raise Conflict("Step has not been reached")
                cursor = names.index(step)
                db.execute("""UPDATE runs SET cursor=?,generation=generation+1,state='queued',attempt=0,
                              cancel_requested=0,due=? WHERE id=?""", (cursor, time.time(), run_id))
            else:
                raise Conflict(f"Cannot {action} execution in state {state}")
            self.event(db, run_id, action, step=step)

    def set_paused(self, operation, paused):
        if operation not in self.registry.operations:
            raise KeyError(operation)
        with self.connect(True) as db:
            db.execute("UPDATE operations SET paused=? WHERE name=?", (paused, operation))

    def set_kill_switch(self, active):
        with self.connect(True) as db:
            db.execute("UPDATE settings SET value=? WHERE key='kill_switch'", (active,))

    @staticmethod
    def artifact_row(row):
        return Artifact(id=row["id"], run_id=row["run_id"], step=row["step"], version=row["version"],
                        data=json.loads(row["data"]), files=json.loads(row["files"]))

    def previous(self, execution, step):
        with self.connect() as db:
            row = db.execute("""SELECT * FROM artifacts WHERE run_id=? AND step=? AND cursor<?
                                ORDER BY version DESC LIMIT 1""",
                             (execution.id, step, execution.cursor)).fetchone()
            if row is None:
                raise KeyError(step)
            return self.artifact_row(row)

    def artifact(self, run_id, artifact_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM artifacts WHERE id=? AND run_id=?", (artifact_id, run_id)).fetchone()
            if row is None:
                raise KeyError(artifact_id)
            return self.artifact_row(row)

    def editorial_feedback(self, execution):
        with self.connect() as db:
            row = db.execute("""SELECT detail FROM events WHERE run_id=? AND kind='editorial_retry'
                                AND json_extract(detail,'$.generation')=? ORDER BY id DESC LIMIT 1""",
                             (execution.id, execution.generation)).fetchone()
            return json.loads(row["detail"]) if row else {}

    def remember(self, operation, kind, key, value):
        with self.connect(True) as db:
            db.execute("INSERT OR REPLACE INTO memory VALUES (?,?,?,?,?)",
                       (operation, kind, key, dump(value), time.time()))

    def recall(self, operation, kind):
        with self.connect() as db:
            return [{"key": row["key"], "value": json.loads(row["value"])}
                    for row in db.execute("SELECT key,value FROM memory WHERE operation=? AND kind=? ORDER BY updated DESC LIMIT 100",
                                          (operation, kind))]

    def _budget(self, db, operation=None, month=None):
        scope = " AND operation=?" if operation else ""
        month = month or period()
        params = (month, operation) if operation else (month,)
        row = db.execute("""SELECT COALESCE(SUM(CASE WHEN status='settled' THEN amount END),0) spent,
                                   COALESCE(SUM(CASE WHEN status='reserved' THEN amount END),0) reserved
                            FROM charges WHERE period=?""" + scope, params).fetchone()
        limit = self.registry.operations[operation].monthly_micro_usd if operation else self.monthly_micro_usd
        return Budget(limit_micro_usd=limit, spent_micro_usd=row["spent"], reserved_micro_usd=row["reserved"])

    def reserve(self, operation, provider, model, amount, run_id=None, *, agent=None, workflow=None,
                channel=None, agent_limit=None, workflow_limit=None, run_limit=None, channel_limit=None, daily_limit=None):
        if amount < 0:
            raise ValueError("Negative reservation")
        key = uid()
        with self.connect(True) as db:
            month = period()
            if daily_limit is not None:
                from datetime import timedelta
                clock = datetime.now(timezone(timedelta(hours=-3)))
                start = clock.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
                used = db.execute("SELECT COALESCE(SUM(amount),0) FROM charges WHERE workflow=? AND created>=?",
                                  (workflow, start)).fetchone()[0]
                if used + amount > daily_limit:
                    raise BudgetExceeded("Daily inference budget exhausted")
            if run_id and self._run(db, run_id)["operation"] != operation:
                raise Conflict("Budget attribution must use the execution's operation")
            for scope in (None, operation):
                budget = self._budget(db, scope, month)
                if budget.spent_micro_usd + budget.reserved_micro_usd + amount > budget.limit_micro_usd:
                    raise BudgetExceeded("Monthly inference budget exhausted")
            scopes = {"agent": (agent, agent_limit), "workflow": (workflow, workflow_limit),
                      "run_id": (run_id, run_limit), "channel": (channel, channel_limit)}
            for column, (value, limit) in scopes.items():
                if value is None or limit is None:
                    continue
                period_filter = "" if column == "run_id" else " AND period=?"
                params = (operation, value) if column == "run_id" else (operation, value, month)
                charged = db.execute(f"""SELECT COALESCE(SUM(amount),0) FROM charges
                                         WHERE operation=? AND {column}=?{period_filter}""", params).fetchone()[0]
                if charged + amount > limit:
                    raise BudgetExceeded("Scoped inference budget exhausted")
            db.execute("""INSERT INTO charges(id,operation,period,provider,model,amount,status,created,run_id,
                                               agent,workflow,channel,cost_basis)
                          VALUES (?,?,?,?,?,?,'reserved',?,?,?,?,?,'reserved')""",
                       (key, operation, month, provider, model, amount, time.time(), run_id, agent, workflow, channel))
        return key

    def run_cost(self, run_id):
        with self.connect() as db:
            return db.execute("SELECT COALESCE(SUM(amount),0) FROM charges WHERE run_id=?",
                              (run_id,)).fetchone()[0]

    def settle(self, key, amount, input_tokens=None, output_tokens=None, basis="configured"):
        with self.connect(True) as db:
            db.execute("""UPDATE charges SET status='settled',amount=COALESCE(?,amount),input_tokens=?,output_tokens=?,
                          cost_basis=? WHERE id=? AND status='reserved'""",
                       (amount, input_tokens, output_tokens, "conservative" if amount is None else basis, key))

    def cached(self, operation, key):
        with self.connect() as db:
            row = db.execute("SELECT value FROM model_cache WHERE operation=? AND key=?", (operation, key)).fetchone()
            return json.loads(row[0]) if row else None

    def cache(self, operation, key, value):
        with self.connect(True) as db:
            db.execute("INSERT OR REPLACE INTO model_cache VALUES (?,?,?)", (operation, key, dump(value)))

    def publication(self, execution, token, channel, digest):
        with self.connect(True) as db:
            row = self.owned(db, execution.id, token)
            if (not row or row["cancel_requested"] or row["deadline"] <= time.time()
                    or db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]):
                raise InterruptedError("Execution inactive")
            if not db.execute("SELECT 1 FROM approvals WHERE run_id=? AND decision='approved' AND cursor<?",
                              (execution.id, execution.cursor)).fetchone():
                raise Conflict("Publication requires approval")
            identity = (execution.operation, channel, digest)
            prior = db.execute("SELECT state,receipt FROM publications WHERE operation=? AND channel=? AND digest=?",
                               identity).fetchone()
            if prior:
                if prior["state"] == "confirmed":
                    return json.loads(prior["receipt"])
                if channel == "mock":
                    return None
                raise Conflict("Publication outcome requires manual reconciliation")
            db.execute("INSERT INTO publications VALUES (?,?,?,?,'pending',NULL)", (*identity, execution.id))
        return None

    def confirm_publication(self, operation, channel, digest, receipt):
        with self.connect(True) as db:
            db.execute("UPDATE publications SET state='confirmed',receipt=? WHERE operation=? AND channel=? AND digest=?",
                       (dump(receipt), operation, channel, digest))

    def overview(self):
        with self.connect() as db:
            states = {row["name"]: bool(row["paused"]) for row in db.execute("SELECT * FROM operations")}
            return {
                "operations": [{"name": op.name, "paused": states[op.name],
                                "agents": [{"name": a.name, "role": a.role} for a in op.agents],
                                "workflows": [w.name for w in op.workflows],
                                "budget": self._budget(db, op.name).model_dump()}
                               for op in self.registry.operations.values()],
                "budget": self._budget(db).model_dump(),
                "kill_switch": bool(db.execute("SELECT value FROM settings WHERE key='kill_switch'").fetchone()[0]),
                "counts": dict(map(tuple, db.execute("SELECT state,COUNT(*) FROM runs GROUP BY state"))),
                "runs": [dict(row) for row in db.execute("""SELECT id,operation,workflow,state,cursor,generation,attempt,created
                                                           FROM runs ORDER BY created DESC LIMIT 100""")],
                "usage": [dict(row) for row in db.execute("""SELECT operation,provider,model,status,COUNT(*) calls,SUM(amount) amount,
                                  SUM(input_tokens) input_tokens,SUM(output_tokens) output_tokens
                                  FROM charges WHERE period=? GROUP BY operation,provider,model,status""", (period(),))]
            }

    def detail(self, run_id):
        with self.connect() as db:
            row = self._run(db, run_id)
            public = {key: row[key] for key in ("id", "operation", "workflow", "state", "cursor", "generation", "attempt", "due")}
            tasks = self.registry.workflow(row["operation"], row["workflow"]).tasks
            records = db.execute("SELECT * FROM artifacts WHERE run_id=? ORDER BY created", (run_id,))
            artifacts = [self.artifact_row(item).model_dump() for item in records]
            for artifact in artifacts:
                artifact["files"] = list(artifact["files"])
            charges = [dict(entry) for entry in db.execute("""SELECT agent,provider,model,amount,cost_basis,
                                          input_tokens,output_tokens FROM charges WHERE run_id=? ORDER BY created""", (run_id,))]
            return public | {"input": json.loads(row["input"]), "steps": [t.name for t in tasks], "artifacts": artifacts,
                             "charges": charges,
                             "events": [{"kind": e["kind"], "detail": json.loads(e["detail"]), "created": e["created"]}
                                        for e in db.execute("SELECT * FROM events WHERE run_id=? ORDER BY id DESC LIMIT 150", (run_id,))]}

