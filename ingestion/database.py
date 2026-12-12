import json
import logging

from psycopg.types.json import Jsonb


class Database:
    """Commit raw acceptance independently of typed persistence."""

    def __init__(self, pool):
        self.pool = pool
        self.logger = logging.getLogger("ingestion")

    def record_stage(self, row):
        level = (logging.WARNING if row["outcome"] in ("rejected", "duplicate")
                 else logging.ERROR if row["outcome"] == "failed" else logging.INFO)
        self.logger.log(level, json.dumps({k: str(v) if v is not None else None
                                         for k, v in row.items() if k != "details"}))
        try:
            with self.pool.connection() as conn:
                conn.execute("""INSERT INTO ingestion_trace_events
                    (trace_id,event_id,run_id,stage,outcome,occurred_at,device_id,worker_name,duration_ms,error_type,error_message,details)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (row["trace_id"], row["event_id"], row["run_id"], row["stage"], row["outcome"],
                     row["occurred_at"], row["device_id"], row["worker_name"], row["duration_ms"],
                     row["error_type"], row["error_message"], Jsonb(row["details"])))
        except Exception:
            self.logger.error("Trace persistence unavailable")

    def insert_raw(self, event):
        # Leaving this context commits BEFORE insert_typed is called.
        with self.pool.connection() as conn:
            result = conn.execute("""INSERT INTO raw_events
                (event_id,run_id,device_id,observed_at,payload)
                VALUES (%s,%s,%s,%s,%s) ON CONFLICT (event_id) DO NOTHING""",
                (event.event_id, event.run_id, event.device_id, event.observed_at, Jsonb(event.raw_event)))
            inserted = result.rowcount == 1
            if not inserted:
                existing = conn.execute("SELECT run_id,device_id FROM raw_events WHERE event_id=%s",
                                        (event.event_id,)).fetchone()
                if existing != (event.run_id, event.device_id):
                    raise ValueError("event_id belongs to a different scope")
        return inserted

    def insert_feature_token(self, token):
        """Store only active tokens. Redelivery cannot refresh an existing token's lifetime."""
        with self.pool.connection() as conn:
            result = conn.execute("""WITH age AS (
                    SELECT %s::timestamptz AS observed_at, statement_timestamp() AS received_at
                ), inserted AS (
                    INSERT INTO feature_tokens (event_id,run_id,device_id,observed_at,received_at,token_value)
                    SELECT %s,%s,%s,observed_at,received_at,%s FROM age
                    WHERE observed_at BETWEEN received_at - INTERVAL '24 hours' AND received_at
                    ON CONFLICT (event_id) DO NOTHING RETURNING event_id
                )
                SELECT CASE WHEN EXISTS (SELECT 1 FROM inserted) THEN 'inserted'
                            WHEN observed_at > received_at THEN 'future'
                            WHEN observed_at < received_at - INTERVAL '24 hours' THEN 'expired'
                            ELSE 'duplicate' END FROM age""",
                (token.observed_at, token.event_id, token.run_id, token.device_id, token.value)).fetchone()[0]
        return result

    def erase_expired_feature_tokens(self, as_of=None):
        """Erase observations strictly older than 24 hours against one database clock value."""
        with self.pool.connection() as conn:
            conn.execute("SET LOCAL statement_timeout = '5s'")
            return conn.execute("""DELETE FROM feature_tokens
                WHERE observed_at < COALESCE(%s::timestamptz, statement_timestamp()) - INTERVAL '24 hours'""",
                (as_of,)).rowcount

    def insert_typed(self, event):
        # Commit consumption separately: the deliberately failed INSERT must not
        # roll this back and accidentally re-arm the one-shot fault (D-202).
        with self.pool.connection() as conn:
            fault = conn.execute("""UPDATE ingestion_write_faults
                SET state='consumed', consumed_at=clock_timestamp()
                WHERE run_id=%s AND event_id=%s AND state='armed'
                RETURNING event_id""", (event.run_id, event.event_id)).fetchone()
        with self.pool.connection() as conn:
            result = conn.execute("""INSERT INTO telemetry_events
                (event_id,run_id,device_id,sensor_field,observed_at,numeric_value,string_value,unit,status,low_stock,"full")
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (event_id) DO NOTHING""",
                (event.event_id, event.run_id, event.device_id, event.sensor_field, event.observed_at,
                 event.numeric_value, event.string_value, event.unit,
                 None if fault else event.status, event.low_stock, event.full))
            inserted = result.rowcount == 1
        return inserted
