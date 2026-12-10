CREATE TABLE creative_spend (
    id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(id),
    scene INTEGER NOT NULL,
    model TEXT NOT NULL,
    payload TEXT NOT NULL,
    ceiling INTEGER NOT NULL,
    period TEXT,
    created REAL NOT NULL,
    state TEXT NOT NULL,
    approver TEXT,
    request_id TEXT,
    artifact TEXT,
    sha256 TEXT,
    UNIQUE (run_id, scene)
);
CREATE INDEX creative_spend_period ON creative_spend(period, state);

