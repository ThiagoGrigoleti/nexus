CREATE TABLE monid_inspections (
    scope TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    checked_at REAL NOT NULL,
    spec TEXT NOT NULL,
    PRIMARY KEY (scope, endpoint)
);
