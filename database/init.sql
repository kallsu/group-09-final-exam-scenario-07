-- S07 initializer for NEW databases; existing volumes need a migration.
-- No existing database or volume is dropped by this file.
CREATE TABLE ingestion_trace_events (
    trace_event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    trace_id UUID NOT NULL,
    event_id VARCHAR(64),
    run_id TEXT,
    stage TEXT NOT NULL CHECK (stage IN (
        'mqtt_received','message_validated','message_rejected','token_suppressed','token_expired',
        'queue_enqueued','queue_enqueue_failed','transform_started',
        'transform_succeeded','transform_failed','raw_inserted','raw_duplicate',
        'raw_write_failed','database_write_started','database_inserted',
        'database_duplicate','database_write_failed')),
    outcome TEXT NOT NULL CHECK (outcome IN ('started','succeeded','rejected','duplicate','failed','suppressed')),
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    device_id TEXT,
    worker_name TEXT,
    duration_ms BIGINT CHECK (duration_ms IS NULL OR duration_ms >= 0),
    error_type TEXT,
    error_message TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX ix_ingestion_trace_event_time ON ingestion_trace_events (event_id, occurred_at);
CREATE INDEX ix_ingestion_trace_id_time ON ingestion_trace_events (trace_id, occurred_at);
CREATE INDEX ix_ingestion_trace_run ON ingestion_trace_events (run_id);

CREATE TABLE raw_events (
    event_id VARCHAR(64) PRIMARY KEY CHECK (event_id ~ '^[A-Za-z0-9-]{1,64}$'),
    run_id TEXT NOT NULL CHECK (run_id ~ '^[A-Za-z0-9-]{1,64}$'),
    device_id TEXT NOT NULL CHECK (device_id ~ '^[A-Za-z0-9-]{1,64}$'),
    observed_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    payload JSONB NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE INDEX ix_raw_run ON raw_events (run_id);

-- Local, explicit F-02 control; payload metadata cannot arm a fault.
-- No raw FK: a fault must be armed before the event is accepted.
CREATE TABLE ingestion_write_faults (
    run_id TEXT NOT NULL CHECK (run_id ~ '^[A-Za-z0-9-]{1,64}$'),
    event_id VARCHAR(64) NOT NULL CHECK (event_id ~ '^[A-Za-z0-9-]{1,64}$'),
    state TEXT NOT NULL CHECK (state IN ('armed','consumed','restored')),
    armed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    consumed_at TIMESTAMPTZ,
    restored_at TIMESTAMPTZ,
    PRIMARY KEY (run_id, event_id)
);

CREATE TABLE telemetry_events (
    event_id VARCHAR(64) PRIMARY KEY REFERENCES raw_events(event_id),
    run_id TEXT NOT NULL,
    device_id TEXT NOT NULL,
    sensor_field TEXT NOT NULL CHECK (sensor_field IN ('product_code','shelf_weight','customer_count')),
    observed_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    numeric_value NUMERIC,
    string_value TEXT,
    unit TEXT NOT NULL,
    status TEXT NOT NULL,
    low_stock BOOLEAN,
    "full" BOOLEAN,
    CHECK (
        (sensor_field = 'product_code' AND string_value IS NOT NULL AND length(btrim(string_value)) > 0
         AND numeric_value IS NULL AND status = 'accepted' AND low_stock IS NULL AND "full" IS NULL)
        OR
        (sensor_field = 'shelf_weight' AND numeric_value IS NOT NULL AND string_value IS NULL
         AND numeric_value NOT IN ('NaN'::numeric,'Infinity'::numeric,'-Infinity'::numeric)
         AND low_stock IS NOT NULL AND low_stock = (numeric_value < 500) AND "full" IS NULL
         AND status = CASE WHEN low_stock THEN 'low_stock' ELSE 'normal' END)
        OR
        (sensor_field = 'customer_count' AND numeric_value IS NOT NULL AND string_value IS NULL
         AND numeric_value NOT IN ('NaN'::numeric,'Infinity'::numeric,'-Infinity'::numeric)
         AND "full" IS NOT NULL AND "full" = (numeric_value >= 10) AND low_stock IS NULL
         AND status = CASE WHEN "full" THEN 'full' ELSE 'normal' END)
    )
);
CREATE INDEX ix_telemetry_run ON telemetry_events (run_id);
CREATE INDEX ix_telemetry_device_field_time
    ON telemetry_events (run_id, device_id, sensor_field, observed_at DESC);

-- Allowed synthetic tokens are independent of the ordinary telemetry tables.
CREATE TABLE feature_tokens (
    event_id VARCHAR(64) PRIMARY KEY CHECK (event_id ~ '^[A-Za-z0-9-]{1,64}$'),
    run_id TEXT NOT NULL CHECK (run_id ~ '^[A-Za-z0-9-]{1,64}$'),
    device_id TEXT NOT NULL CHECK (device_id ~ '^[A-Za-z0-9-]{1,64}$'),
    token_value TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (observed_at <= received_at)
);
CREATE INDEX ix_feature_tokens_observed_at ON feature_tokens (observed_at);
CREATE INDEX ix_feature_tokens_run ON feature_tokens (run_id);

CREATE TABLE IF NOT EXISTS device_registrations (
    device_id TEXT PRIMARY KEY,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
