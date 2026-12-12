import logging
import os
import psycopg
from psycopg.rows import dict_row


class TelemetryRepository:
    """Read telemetry and trace rows using parameterised PostgreSQL queries."""

    TELEMETRY_COLUMNS = """
        event_id,
        device_id,
        sensor_field,
        observed_at AS timestamp,
        received_at,
        numeric_value,
        string_value,
        unit,
        status,
        low_stock,
        "full"
    """

    def __init__(self):
        self.url = os.getenv(
            "DATABASE_URL",
            "postgresql://postgres:postgres@postgres:5432/postgres"
        )

        if not os.getenv("DATABASE_URL"):
            logging.warning(
                "DATABASE_URL is missing; using the local Compose default"
            )

    def _connection(self):
        return psycopg.connect(
            self.url,
            row_factory=dict_row,
            connect_timeout=5
        )

    def health(self):
        """Check database connectivity."""
        with self._connection() as conn:
            conn.execute("SELECT 1")

    def _where(self, filters, time_column):
        clauses, values = [], []

        allowed_columns = {
            "device_id",
            "sensor_field",
            "trace_id",
            "event_id",
            "stage",
            "outcome",
            "observed_at",
            "occurred_at",
        }

        for key, value in filters.items():
            if value is None:
                continue

            column = time_column if key in ("start", "end") else key

            if column not in allowed_columns:
                raise ValueError("Unsupported filter")

            operator = (
                ">=" if key == "start"
                else "<" if key == "end"
                else "="
            )

            clauses.append(f"{column} {operator} %s")
            values.append(value)

        where = " WHERE " + " AND ".join(clauses) if clauses else ""

        return where, values

    @staticmethod
    def _format_reading(row):
        """Convert stored numeric or text values into the API value field."""

        reading = dict(row)

        numeric_value = reading.pop("numeric_value")
        string_value = reading.pop("string_value")

        if reading["sensor_field"] == "product_code":
            reading["value"] = string_value
        elif numeric_value is not None:
            reading["value"] = float(numeric_value)
        else:
            reading["value"] = None

        return reading

    def history(self, filters, limit, offset):
        """Return a stable page and the matching count."""

        where, args = self._where(filters, "observed_at")

        with self._connection() as conn:
            conn.execute(
                "SET TRANSACTION ISOLATION LEVEL "
                "REPEATABLE READ READ ONLY"
            )

            total = conn.execute(
                "SELECT count(*) AS n FROM telemetry_events" + where,
                args
            ).fetchone()["n"]

            rows = conn.execute(
                "SELECT " + self.TELEMETRY_COLUMNS
                + " FROM telemetry_events"
                + where
                + " ORDER BY observed_at ASC, event_id ASC"
                + " LIMIT %s OFFSET %s",
                [*args, limit, offset]
            ).fetchall()

        return [self._format_reading(row) for row in rows], total

    def latest(self, filters):
        """Return the newest reading for each device and sensor field."""

        where, args = self._where(filters, "observed_at")

        with self._connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT ON (device_id, sensor_field) "
                + self.TELEMETRY_COLUMNS
                + " FROM telemetry_events"
                + where
                + " ORDER BY device_id, sensor_field, "
                + "observed_at DESC, event_id DESC",
                args
            ).fetchall()

        return [self._format_reading(row) for row in rows]

    def traces(self, filters, limit, offset):
        """Return newest trace stages and the matching count."""

        where, args = self._where(filters, "occurred_at")

        with self._connection() as conn:
            conn.execute(
                "SET TRANSACTION ISOLATION LEVEL "
                "REPEATABLE READ READ ONLY"
            )

            total = conn.execute(
                "SELECT count(*) AS n FROM ingestion_trace_events"
                + where,
                args
            ).fetchone()["n"]

            rows = conn.execute(
                "SELECT trace_event_id, trace_id, event_id, "
                "stage, outcome, occurred_at, device_id, "
                "worker_name, duration_ms, error_type, "
                "error_message, details "
                "FROM ingestion_trace_events"
                + where
                + " ORDER BY occurred_at DESC, trace_event_id DESC"
                + " LIMIT %s OFFSET %s",
                [*args, limit, offset]
            ).fetchall()

        return rows, total