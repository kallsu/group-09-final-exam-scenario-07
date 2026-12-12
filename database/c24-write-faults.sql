-- Additive upgrade for an existing S07 database; preserves all event rows.
-- Apply before deploying C24 ingestion. Safe to run more than once.
CREATE TABLE IF NOT EXISTS ingestion_write_faults (
    run_id TEXT NOT NULL CHECK (run_id ~ '^[A-Za-z0-9-]{1,64}$'),
    event_id VARCHAR(64) NOT NULL CHECK (event_id ~ '^[A-Za-z0-9-]{1,64}$'),
    state TEXT NOT NULL CHECK (state IN ('armed','consumed','restored')),
    armed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    consumed_at TIMESTAMPTZ,
    restored_at TIMESTAMPTZ,
    PRIMARY KEY (run_id, event_id)
);
