CREATE TABLE trend_snapshots (
    platform TEXT NOT NULL,
    content_id TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    source TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (platform, content_id, observed_at, source, fingerprint)
);
