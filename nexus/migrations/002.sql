ALTER TABLE charges ADD COLUMN run_id TEXT REFERENCES runs(id);
CREATE INDEX charges_by_run ON charges(run_id);
