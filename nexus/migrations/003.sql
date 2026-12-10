ALTER TABLE charges ADD COLUMN agent TEXT;
ALTER TABLE charges ADD COLUMN workflow TEXT;
ALTER TABLE charges ADD COLUMN channel TEXT;
ALTER TABLE charges ADD COLUMN cost_basis TEXT NOT NULL DEFAULT 'legacy';
CREATE INDEX charges_scopes ON charges(period,operation,agent,workflow,channel);
CREATE TABLE channels (
    id TEXT PRIMARY KEY,
    profile TEXT NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE routines (
    id TEXT PRIMARY KEY,
    channel TEXT NOT NULL REFERENCES channels(id),
    interval_seconds INTEGER NOT NULL,
    next_due REAL NOT NULL,
    enabled INTEGER NOT NULL
);
CREATE TABLE experiments (
    run_id TEXT PRIMARY KEY REFERENCES runs(id),
    channel TEXT NOT NULL REFERENCES channels(id),
    result TEXT NOT NULL,
    updated REAL NOT NULL
);

