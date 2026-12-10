CREATE TABLE muse_jobs (
    id TEXT PRIMARY KEY,
    brief TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending',
    result TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    retry_at REAL NOT NULL DEFAULT 0,
    error TEXT,
    review TEXT,
    run_id TEXT REFERENCES runs(id)
);
CREATE TABLE muse_imports (
    digest TEXT PRIMARY KEY,
    document TEXT NOT NULL,
    attachments TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE muse_assets (
    digest TEXT PRIMARY KEY,
    extension TEXT NOT NULL,
    kind TEXT NOT NULL,
    duration REAL
);
