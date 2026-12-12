-- Apply to existing S07 volumes after the C05 trace upgrade and before deploying C09.
BEGIN;
CREATE TABLE IF NOT EXISTS feature_tokens (
    event_id VARCHAR(64) PRIMARY KEY CHECK (event_id ~ '^[A-Za-z0-9-]{1,64}$'),
    run_id TEXT NOT NULL CHECK (run_id ~ '^[A-Za-z0-9-]{1,64}$'),
    device_id TEXT NOT NULL CHECK (device_id ~ '^[A-Za-z0-9-]{1,64}$'),
    token_value TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (observed_at <= received_at)
);
CREATE INDEX IF NOT EXISTS ix_feature_tokens_observed_at ON feature_tokens (observed_at);
CREATE INDEX IF NOT EXISTS ix_feature_tokens_run ON feature_tokens (run_id);

ALTER TABLE ingestion_trace_events DROP CONSTRAINT ingestion_trace_events_stage_check;
ALTER TABLE ingestion_trace_events ADD CONSTRAINT ingestion_trace_events_stage_check
    CHECK (stage IN (
        'mqtt_received','message_validated','message_rejected','token_suppressed','token_expired',
        'queue_enqueued','queue_enqueue_failed','transform_started',
        'transform_succeeded','transform_failed','raw_inserted','raw_duplicate',
        'raw_write_failed','database_write_started','database_inserted',
        'database_duplicate','database_write_failed'));
COMMIT;
