-- Non-destructive trace upgrade for existing S07 databases. Apply before PR 09.
-- One transaction: readers never see only one of the two constraint changes.
BEGIN;
ALTER TABLE ingestion_trace_events DROP CONSTRAINT ingestion_trace_events_stage_check;
ALTER TABLE ingestion_trace_events ADD CONSTRAINT ingestion_trace_events_stage_check
    CHECK (stage IN (
        'mqtt_received','message_validated','message_rejected','token_suppressed',
        'queue_enqueued','queue_enqueue_failed','transform_started',
        'transform_succeeded','transform_failed','raw_inserted','raw_duplicate',
        'raw_write_failed','database_write_started','database_inserted',
        'database_duplicate','database_write_failed'));
ALTER TABLE ingestion_trace_events DROP CONSTRAINT ingestion_trace_events_outcome_check;
ALTER TABLE ingestion_trace_events ADD CONSTRAINT ingestion_trace_events_outcome_check
    CHECK (outcome IN ('started','succeeded','rejected','duplicate','failed','suppressed'));
COMMIT;
