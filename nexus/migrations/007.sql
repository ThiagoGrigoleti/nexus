CREATE TABLE federation_agents (
    id TEXT PRIMARY KEY,
    identity TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK(status IN ('awaiting_authorization','authorized','revoked')),
    heartbeat REAL,
    requests_since REAL NOT NULL DEFAULT 0,
    request_count INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL
);

CREATE TABLE federation_objectives (
    id TEXT PRIMARY KEY,
    idempotency TEXT NOT NULL UNIQUE,
    spec TEXT NOT NULL,
    operation TEXT NOT NULL REFERENCES operations(name),
    state TEXT NOT NULL CHECK(state IN ('active','paused','cancelled')),
    created REAL NOT NULL
);

CREATE TABLE federation_tasks (
    id TEXT PRIMARY KEY,
    objective_id TEXT NOT NULL REFERENCES federation_objectives(id),
    parent_id TEXT REFERENCES federation_tasks(id),
    parent_attempt INTEGER,
    proposal_index INTEGER,
    idempotency TEXT NOT NULL,
    spec TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('QUEUED','CLAIMED','RUNNING','SUBMITTED','REVIEWING','ACCEPTED','REVISION_REQUIRED','FAILED','BLOCKED','CANCELLED')),
    attempts INTEGER NOT NULL DEFAULT 0,
    agent_id TEXT REFERENCES federation_agents(id),
    lease_hash TEXT,
    lease_until REAL,
    due REAL NOT NULL,
    reason TEXT,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    UNIQUE (objective_id,idempotency),
    UNIQUE (parent_id,parent_attempt,proposal_index)
);
CREATE INDEX federation_tasks_schedule ON federation_tasks(state,due,created);
CREATE INDEX federation_tasks_agent ON federation_tasks(agent_id,state,lease_until);

CREATE TABLE federation_dependencies (
    task_id TEXT NOT NULL REFERENCES federation_tasks(id),
    prerequisite_id TEXT NOT NULL REFERENCES federation_tasks(id),
    PRIMARY KEY (task_id,prerequisite_id)
);

CREATE TABLE federation_attempts (
    task_id TEXT NOT NULL REFERENCES federation_tasks(id),
    attempt INTEGER NOT NULL,
    agent_id TEXT NOT NULL REFERENCES federation_agents(id),
    lease_hash TEXT NOT NULL,
    claimed REAL NOT NULL,
    started REAL,
    finished REAL,
    outcome TEXT,
    result TEXT,
    score INTEGER,
    cost_micro_usd INTEGER,
    PRIMARY KEY (task_id,attempt)
);
CREATE INDEX federation_attempts_agent ON federation_attempts(agent_id,outcome);

CREATE TABLE federation_events (
    id INTEGER PRIMARY KEY,
    objective_id TEXT REFERENCES federation_objectives(id),
    task_id TEXT REFERENCES federation_tasks(id),
    agent_id TEXT REFERENCES federation_agents(id),
    kind TEXT NOT NULL,
    detail TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE INDEX federation_events_task ON federation_events(task_id,id);
