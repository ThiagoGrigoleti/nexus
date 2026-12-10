CREATE TABLE IF NOT EXISTS operations (
    name TEXT PRIMARY KEY,
    paused INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);
INSERT OR IGNORE INTO settings VALUES ('kill_switch', 0);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    operation TEXT NOT NULL REFERENCES operations(name),
    workflow TEXT NOT NULL,
    idempotency TEXT NOT NULL,
    input TEXT NOT NULL,
    state TEXT NOT NULL,
    cursor INTEGER NOT NULL DEFAULT 0,
    attempt INTEGER NOT NULL DEFAULT 0,
    generation INTEGER NOT NULL DEFAULT 1,
    due REAL NOT NULL,
    lease TEXT,
    deadline REAL NOT NULL DEFAULT 0,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL,
    UNIQUE(operation, workflow, idempotency)
);
CREATE INDEX IF NOT EXISTS queue ON runs(state, due);
CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    step TEXT NOT NULL,
    version INTEGER NOT NULL,
    generation INTEGER NOT NULL,
    cursor INTEGER NOT NULL,
    data TEXT NOT NULL,
    files TEXT NOT NULL,
    created REAL NOT NULL,
    UNIQUE(run_id, step, version)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    kind TEXT NOT NULL,
    detail TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS events_by_run ON events(run_id, id);
CREATE TABLE IF NOT EXISTS approvals (
    run_id TEXT NOT NULL REFERENCES runs(id),
    generation INTEGER NOT NULL,
    cursor INTEGER NOT NULL,
    decision TEXT NOT NULL,
    actor TEXT NOT NULL,
    created REAL NOT NULL,
    PRIMARY KEY (run_id, generation, cursor)
);
CREATE TABLE IF NOT EXISTS memory (
    operation TEXT NOT NULL REFERENCES operations(name),
    kind TEXT NOT NULL CHECK(kind IN ('episodic','semantic','procedural')),
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated REAL NOT NULL,
    PRIMARY KEY (operation, kind, key)
);
CREATE TABLE IF NOT EXISTS charges (
    id TEXT PRIMARY KEY,
    operation TEXT NOT NULL REFERENCES operations(name),
    period TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    amount INTEGER NOT NULL,
    status TEXT NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS charges_by_period ON charges(period, operation);
CREATE TABLE IF NOT EXISTS model_cache (
    operation TEXT NOT NULL REFERENCES operations(name),
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (operation, key)
);
CREATE TABLE IF NOT EXISTS publications (
    operation TEXT NOT NULL REFERENCES operations(name),
    channel TEXT NOT NULL,
    digest TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES runs(id),
    state TEXT NOT NULL,
    receipt TEXT,
    PRIMARY KEY (operation, channel, digest)
);

