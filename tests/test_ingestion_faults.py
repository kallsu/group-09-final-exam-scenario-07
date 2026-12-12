"""X24: real one-shot SQL error, committed raw, no replay, scoped recovery."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from queue import Queue
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "ingestion"))
from s07 import cli
from event_transformer import EventTransformer
from subscriber import Subscriber
from worker import Worker
import test_ingestion_database as dbtests


@unittest.skipUnless(os.getenv("C02_TEST_DATABASE_URL"), "Set C02_TEST_DATABASE_URL for isolated Postgres checks")
class PostgresFaultTests(unittest.TestCase):
    setUp = dbtests.PostgresProductTests.setUp
    cleanup = dbtests.PostgresProductTests.cleanup
    counts = dbtests.PostgresProductTests.counts

    def connect(self):
        return psycopg.connect(self.url, options=f"-c search_path={self.schema}")

    def payload(self):
        fixture = cli.resolve_fixtures("X24", cli.load_scenario())[0]
        return cli.build_message(fixture, self.event.run_id)[1]

    def deliver(self, raw):
        queue = Queue()
        with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": raw["run_id"]}):
            subscriber = Subscriber("host", 1883, queue, self.store, EventTransformer(), 1, 1)
        topic = f"128-354/s07/{raw['run_id']}/telemetry/{raw['device_id']}"
        subscriber.on_message(None, None, SimpleNamespace(topic=topic, payload=json.dumps(raw).encode()))
        Worker(queue, self.store, EventTransformer()).process(*queue.get_nowait())

    def test_x24_failed_restore_fresh_duplicate_and_scoped_reset(self):
        run = self.event.run_id
        raw = self.payload()
        self.assertEqual(self.counts(), (0, 0))
        self.assertEqual(cli.write_fault("status", run, self.connect), "absent")
        self.assertEqual(cli.write_fault("arm", run, self.connect), "armed")
        self.deliver(raw)
        self.assertEqual(self.counts(), (1, 0))
        self.assertEqual(cli.write_fault("status", run, self.connect), "consumed")
        with self.connect() as conn:
            stages = conn.execute("SELECT stage,error_message FROM ingestion_trace_events WHERE event_id=%s",
                                  (raw["event_id"],)).fetchall()
            persisted = conn.execute("SELECT payload FROM raw_events WHERE event_id=%s", (raw["event_id"],)).fetchone()[0]
        self.assertIn(("database_write_failed", "Database write failed (NotNullViolation)"), stages)
        self.assertNotIn("write_fault", persisted)
        self.assertEqual(persisted["value"], 450)
        self.assertEqual(cli.write_fault("restore", run, self.connect), "restored")
        self.deliver(raw)  # D-015: restoration does not replay the missed ID.
        self.assertEqual(self.counts(), (1, 0))
        fixture = cli.resolve_fixtures("X24", cli.load_scenario())[0]
        _, fresh = cli.recovery_message(fixture, run)
        self.deliver(fresh)
        self.assertEqual(self.counts(), (2, 1))
        with self.connect() as conn:
            row = conn.execute("SELECT event_id,numeric_value,status,low_stock FROM telemetry_events").fetchone()
            self.assertEqual(row, ("s07-failure-02-fresh", 450, "low_stock", True))
            conn.execute("INSERT INTO ingestion_write_faults (run_id,event_id,state) VALUES ('other-run','other-id','armed')")
        for _ in range(2):
            cli.reset(run, self.connect)
            self.assertEqual(self.counts(), (0, 0))
            self.assertEqual(cli.write_fault("status", run, self.connect), "absent")
        with self.connect() as conn:
            self.assertEqual(conn.execute("SELECT state FROM ingestion_write_faults WHERE run_id='other-run'").fetchone(), ("armed",))
        self.assertEqual(cli.write_fault("arm", run, self.connect), "armed")

    def test_payload_metadata_does_not_arm_fault(self):
        self.deliver(self.payload())
        self.assertEqual(self.counts(), (1, 1))
        self.assertEqual(cli.write_fault("status", self.event.run_id, self.connect), "absent")

    def test_fault_scope_does_not_affect_other_event_or_run(self):
        cli.write_fault("arm", self.event.run_id, self.connect)
        raw = self.payload()
        self.deliver({**raw, "run_id": "other-run"})
        self.deliver({**raw, "event_id": "other-event"})
        self.assertEqual(self.counts(), (2, 2))
        self.assertEqual(cli.write_fault("status", self.event.run_id, self.connect), "armed")

    def test_consumption_commits_once_even_when_typed_transaction_rolls_back(self):
        cli.write_fault("arm", self.event.run_id, self.connect)
        self.store.insert_raw(self.event)
        # Use the fixed fault ID with the product row to isolate INSERT failure.
        event = replace(self.event, event_id="s07-failure-02")
        self.store.insert_raw(event)
        def attempt(_):
            try:
                return self.store.insert_typed(event)
            except psycopg.errors.NotNullViolation:
                return "fault"
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(attempt, range(2)))
        self.assertCountEqual(results, ["fault", True])
        self.assertEqual(cli.write_fault("status", self.event.run_id, self.connect), "consumed")
        # Direct storage calls above test atomic consumption, not automatic replay:
        # Worker skips duplicates, as the end-to-end X24 test verifies.

    def test_rearming_requires_reset_and_restore_can_cancel_unconsumed_fault(self):
        run = self.event.run_id
        cli.write_fault("arm", run, self.connect)
        with self.assertRaises(cli.CliError):
            cli.write_fault("arm", run, self.connect)
        cli.write_fault("restore", run, self.connect)
        self.deliver(self.payload())
        self.assertEqual(self.counts(), (1, 1))
        with self.assertRaises(cli.CliError):
            cli.write_fault("arm", run, self.connect)

    def test_customer_count_sql_status_is_plain_full(self):
        event = replace(self.event, sensor_field="customer_count", string_value=None,
                        numeric_value=10, unit="persons", status="full", full=True)
        self.store.insert_raw(event)
        self.assertTrue(self.store.insert_typed(event))

    def test_additive_upgrade_preserves_rows_and_can_be_repeated(self):
        self.deliver(self.payload())
        with self.connect() as conn:
            conn.execute("DROP TABLE ingestion_write_faults")
            upgrade = (ROOT / "database/c24-write-faults.sql").read_text()
            conn.execute(upgrade)
            conn.execute(upgrade)
        self.assertEqual(self.counts(), (1, 1))
        self.assertEqual(cli.write_fault("status", self.event.run_id, self.connect), "absent")


if __name__ == "__main__":
    unittest.main()
