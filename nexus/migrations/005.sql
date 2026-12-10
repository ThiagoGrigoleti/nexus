CREATE TABLE autonomous_topics (
    evidence_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE REFERENCES runs(id),
    title TEXT NOT NULL
);
CREATE TABLE autonomous_schedule (
    channel TEXT PRIMARY KEY REFERENCES channels(id),
    config TEXT NOT NULL
);
CREATE TABLE autonomous_slots (
    channel TEXT NOT NULL,
    local_day TEXT NOT NULL,
    local_time TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES runs(id),
    PRIMARY KEY (channel, local_day, local_time)
);
CREATE INDEX autonomous_daily_charges ON charges(workflow,created);

