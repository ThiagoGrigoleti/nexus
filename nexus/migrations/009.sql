CREATE TABLE monid_calls (
    id INTEGER PRIMARY KEY,
    endpoint TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    requested_at INTEGER NOT NULL,
    status TEXT NOT NULL,
    retry_after INTEGER,
    run_id TEXT,
    cost_micro_usd INTEGER,
    result_count INTEGER,
    cached_items TEXT
);
CREATE INDEX monid_calls_time ON monid_calls(requested_at);
CREATE INDEX monid_calls_cache ON monid_calls(request_hash, requested_at);
