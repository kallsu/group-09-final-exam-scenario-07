"""C02 persistence boundaries; real Postgres tests opt in with C02_TEST_DATABASE_URL."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from queue import Queue
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg_pool import ConnectionPool

from tools.s07 import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ingestion"))
from database import Database
from event_transformer import EventTransformer
from message_trace import MessageTrace
from subscriber import Subscriber
from worker import Worker


def fixture_event():
    cases = json.loads((ROOT / "fixtures/scenario-cases.yml").read_text())
    raw = next(case["payload"] for case in cases["fixtures"] if case["id"] == "S07-X02")
    return EventTransformer().transform(raw)


def shelf_weight_cases():
    cases = json.loads((ROOT / "fixtures/scenario-cases.yml").read_text(encoding="utf-8"))
    payloads = {case["id"]: case["payload"] for case in cases["fixtures"]}
    yield "X03", payloads["S07-X03"], 450, "low_stock", True
    yield "X20", payloads["S07-X20"], 450, "low_stock", True

    payload = payloads["S07-X07"]
    yield "X07", cli.to_envelope(payload), 450, "low_stock", True
    boundary = {**payload, "event_id": f"{payload['event_id']}-boundary",
                "shelf_weight_g": payload["threshold_g"]}
    yield "X07 boundary", cli.to_envelope(boundary), 500, "normal", False


def process_event(store, raw):
    trace = MessageTrace(raw["event_id"], None, raw["device_id"], raw["run_id"])
    trace.mark_enqueued()
    Worker(None, store, EventTransformer()).process(raw, trace)
    return trace


class RecordingPool:
    def __init__(self, duplicate=False, existing=None, fail_typed=False):
        self.actions = []
        self.duplicate, self.existing, self.fail_typed = duplicate, existing, fail_typed

    def connection(self):
        pool = self
        class Connection:
            def __enter__(self):
                pool.actions.append(("begin",))
                return self

            def execute(self, statement, params):
                pool.actions.append(("execute", statement, params))
                if "INSERT INTO telemetry_events" in statement and pool.fail_typed:
                    raise RuntimeError("private database internals")
                return SimpleNamespace(rowcount=0 if pool.duplicate else 1,
                                       fetchone=lambda: pool.existing)

            def __exit__(self, kind, value, traceback):
                pool.actions.append(("rollback" if kind else "commit",))
        return Connection()


class DatabaseBoundaryTests(unittest.TestCase):
    def test_shelf_weight_rule_values_are_bound(self):
        for case, raw, value, status, low_stock in shelf_weight_cases():
            with self.subTest(case=case):
                pool = RecordingPool()
                store = Database(pool)
                with patch.object(store, "record_stage"):
                    trace = process_event(store, raw)
                self.assertEqual(trace.stages[-1]["stage"], "database_inserted")
                self.assertEqual([action[0] for action in pool.actions],
                                 ["begin", "execute", "commit"] * 3)
                raw_insert, consumption, typed_insert = [action for action in pool.actions if action[0] == "execute"]
                self.assertEqual(raw_insert[2][4].obj, raw)
                self.assertEqual(typed_insert[2][3], "shelf_weight")
                self.assertEqual(typed_insert[2][5:], (value, None, "g", status, low_stock, None))

    def test_raw_is_committed_before_typed_transaction_and_values_are_bound(self):
        pool, event = RecordingPool(), fixture_event()
        store = Database(pool)
        self.assertTrue(store.insert_raw(event))
        self.assertEqual(pool.actions[-1], ("commit",))
        self.assertTrue(store.insert_typed(event))
        self.assertEqual([action[0] for action in pool.actions],
                         ["begin", "execute", "commit"] * 3)
        raw, consumption, typed = [action for action in pool.actions if action[0] == "execute"]
        self.assertNotIn(event.event_id, raw[1])
        self.assertNotIn(event.string_value, typed[1])
        self.assertEqual(raw[2][:3], (event.event_id, event.run_id, event.device_id))
        self.assertEqual(raw[2][4].obj, event.raw_event)
        self.assertEqual(typed[2][5:9], (None, "P-01", "code", "accepted"))

    def test_typed_error_rolls_back_only_its_transaction(self):
        pool, event = RecordingPool(fail_typed=True), fixture_event()
        store = Database(pool)
        store.insert_raw(event)
        with self.assertRaises(RuntimeError):
            store.insert_typed(event)
        self.assertEqual([action[0] for action in pool.actions if action[0] in ("commit", "rollback")],
                         ["commit", "commit", "rollback"])

    def test_same_scope_raw_duplicate_is_reported(self):
        event = fixture_event()
        pool = RecordingPool(duplicate=True, existing=(event.run_id, event.device_id))
        self.assertFalse(Database(pool).insert_raw(event))

    def test_cross_run_event_id_collision_is_rejected(self):
        pool = RecordingPool(duplicate=True, existing=("another-run", "SHOP-01"))
        with self.assertRaisesRegex(ValueError, "different scope"):
            Database(pool).insert_raw(fixture_event())


@unittest.skipUnless(os.getenv("C02_TEST_DATABASE_URL"), "Set C02_TEST_DATABASE_URL for isolated Postgres checks")
class PostgresProductTests(unittest.TestCase):
    def setUp(self):
        self.url = os.environ["C02_TEST_DATABASE_URL"]
        self.schema = "c02_" + uuid4().hex
        self.pool = None
        self.addCleanup(self.cleanup)
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
            conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(self.schema)))
            conn.execute((ROOT / "database/init.sql").read_text())
        self.pool = ConnectionPool(self.url, min_size=1, max_size=4, open=True,
                                   kwargs={"options": f"-c search_path={self.schema}"})
        self.store, self.event = Database(self.pool), fixture_event()

    def cleanup(self):
        if self.pool is not None:
            self.pool.close()
        with psycopg.connect(self.url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema)))

    def counts(self):
        with self.pool.connection() as conn:
            return (conn.execute("SELECT count(*) FROM raw_events").fetchone()[0],
                    conn.execute("SELECT count(*) FROM telemetry_events").fetchone()[0])

    def test_x02_actual_raw_typed_values_and_duplicate(self):
        self.assertTrue(self.store.insert_raw(self.event))
        self.assertTrue(self.store.insert_typed(self.event))
        self.assertFalse(self.store.insert_raw(self.event))
        self.assertEqual(self.counts(), (1, 1))
        with self.pool.connection() as conn:
            raw = conn.execute("SELECT payload FROM raw_events WHERE event_id=%s", (self.event.event_id,)).fetchone()[0]
            typed = conn.execute('SELECT event_id,run_id,device_id,string_value,numeric_value,unit,status,low_stock,"full",observed_at FROM telemetry_events').fetchone()
        self.assertEqual(raw, self.event.raw_event)
        self.assertEqual(typed, (self.event.event_id, self.event.run_id, "SHOP-01", "P-01", None,
                                 "code", "accepted", None, None, datetime(2026, 11, 25, 12, tzinfo=timezone.utc)))

    def test_shelf_weight_rule_is_persisted(self):
        for case, raw, value, status, low_stock in shelf_weight_cases():
            with self.subTest(case=case):
                trace = process_event(self.store, raw)
                self.assertEqual(trace.stages[-1]["stage"], "database_inserted")
                with self.pool.connection() as conn:
                    row = conn.execute('''SELECT t.sensor_field, t.numeric_value, t.unit,
                                                t.status, t.low_stock, r.payload
                                         FROM telemetry_events t JOIN raw_events r USING (event_id)
                                         WHERE t.event_id = %s''', (raw["event_id"],)).fetchone()
                self.assertEqual(row, ("shelf_weight", value, "g", status, low_stock, raw))

    def test_customer_count_rule_is_persisted(self):
        scenario = cli.load_scenario()
        x04, = cli.resolve_fixtures("X04", scenario)
        x08, = cli.resolve_fixtures("X08", scenario)
        payload = x08["payload"]
        boundary = {**payload, "event_id": f"{payload['event_id']}-boundary",
                    "customer_count": payload["limit_persons"] - 1}
        cases = ((x04["payload"], 10, "full", True),
                 (cli.to_envelope(payload), 10, "full", True),
                 (cli.to_envelope(boundary), 9, "normal", False))
        for raw, count, status, full in cases:
            with self.subTest(event_id=raw["event_id"]):
                trace = process_event(self.store, raw)
                self.assertEqual(trace.stages[-1]["stage"], "database_inserted")
                with self.pool.connection() as conn:
                    row = conn.execute('''SELECT t.sensor_field, t.numeric_value, t.unit,
                                                t.status, t."full", t.low_stock, r.payload
                                         FROM telemetry_events t JOIN raw_events r USING (event_id)
                                         WHERE t.event_id = %s''', (raw["event_id"],)).fetchone()
                self.assertEqual(row, ("customer_count", count, "persons", status, full, None, raw))

    def test_real_typed_constraint_failure_keeps_committed_raw(self):
        self.store.insert_raw(self.event)
        with self.assertRaises(psycopg.errors.CheckViolation):
            self.store.insert_typed(replace(self.event, string_value=None))
        self.assertEqual(self.counts(), (1, 0))
        self.assertFalse(self.store.insert_raw(self.event))
        fresh = replace(self.event, event_id="s07-event-02-fresh")
        self.store.insert_raw(fresh)
        self.store.insert_typed(fresh)
        self.assertEqual(self.counts(), (2, 1))

    def test_concurrent_deliveries_claim_raw_once(self):
        def deliver(_):
            if self.store.insert_raw(self.event):
                self.store.insert_typed(self.event)
                return True
            return False
        with ThreadPoolExecutor(max_workers=4) as executor:
            inserted = list(executor.map(deliver, range(8)))
        self.assertEqual(sum(inserted), 1)
        self.assertEqual(self.counts(), (1, 1))

    def test_different_run_collision_preserves_original(self):
        self.store.insert_raw(self.event)
        with self.assertRaisesRegex(ValueError, "different scope"):
            self.store.insert_raw(replace(self.event, run_id="another-run"))
        self.assertEqual(self.counts(), (1, 0))

    def test_trace_accepts_string_source_id_and_run_id(self):
        trace = MessageTrace(self.event.event_id, None, self.event.device_id, self.event.run_id)
        trace.record(self.store, "raw_inserted", "succeeded")
        with self.pool.connection() as conn:
            row = conn.execute("SELECT event_id,run_id,stage FROM ingestion_trace_events").fetchone()
        self.assertEqual(row, (self.event.event_id, self.event.run_id, "raw_inserted"))

    def test_x21_and_x25_have_only_reason_bearing_rejection_traces(self):
        from queue import Queue
        from subscriber import Subscriber
        cases = json.loads((ROOT / "fixtures/scenario-cases.yml").read_text(encoding="utf-8"))
        payloads = [case["payload"] for case in cases["fixtures"]
                    if case["id"] in ("S07-X21", "S07-X25")]
        # An unrelated accepted run must survive the rejection checks.
        other = EventTransformer().transform({**self.event.raw_event,
                                             "event_id": "other-run-product", "run_id": "another-run"})
        self.store.insert_raw(other)
        self.store.insert_typed(other)
        for raw in payloads:
            with self.subTest(event_id=raw["event_id"]):
                queue = Queue()
                with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": raw["run_id"]}):
                    subscriber = Subscriber("host", 1883, queue, self.store, EventTransformer(), 1, 1)
                topic = f"128-354/s07/{raw['run_id']}/telemetry/{raw['device_id']}"
                for _ in range(2):
                    subscriber.on_message(None, None, SimpleNamespace(topic=topic, payload=json.dumps(raw).encode()))
                self.assertTrue(queue.empty())
                with self.pool.connection() as conn:
                    for table in ("raw_events", "telemetry_events"):
                        count = conn.execute(sql.SQL("SELECT count(*) FROM {} WHERE event_id=%s").format(sql.Identifier(table)),
                                             (raw["event_id"],)).fetchone()[0]
                        self.assertEqual(count, 0)
                    rejected = conn.execute("""SELECT event_id,run_id,device_id,outcome,error_message
                        FROM ingestion_trace_events WHERE event_id=%s AND stage='message_rejected'
                        ORDER BY trace_event_id""", (raw["event_id"],)).fetchall()
                self.assertEqual(rejected, [(raw["event_id"], raw["run_id"], raw["device_id"],
                                              "rejected", "shelf_weight requires a finite number")] * 2)
        self.assertEqual(self.counts(), (1, 1))

    def test_x01_x05_suppression_is_durable_token_free_and_scoped_resettable(self):
        scenario = cli.load_scenario()
        queue = Queue()
        with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": self.event.run_id}):
            subscriber = Subscriber("host", 1883, queue, self.store, EventTransformer(), 1, 1)
        # Keep a real row in another scope to prove reset isolation.
        other = EventTransformer().transform({**self.event.raw_event,
            "event_id": "other-product", "run_id": "another-run"})
        self.store.insert_raw(other)
        self.store.insert_typed(other)
        with self.assertLogs("ingestion", level="INFO") as logs:
            for ref in ("X01", "X05"):
                topic, raw = cli.build_message(cli.resolve_fixtures(ref, scenario)[0], self.event.run_id)
                subscriber.on_message(None, None, SimpleNamespace(topic=topic, payload=json.dumps(raw).encode()))
        self.assertTrue(queue.empty())
        self.assertEqual(self.counts(), (1, 1))
        with self.pool.connection() as conn:
            rows = conn.execute("SELECT event_id,stage,outcome FROM ingestion_trace_events WHERE stage='token_suppressed' ORDER BY event_id").fetchall()
            self.assertEqual(rows, [("s07-event-01", "token_suppressed", "suppressed"),
                                    ("s07-rule-05", "token_suppressed", "suppressed")])
            for table in ("raw_events", "telemetry_events", "ingestion_trace_events"):
                contents = conn.execute(sql.SQL("SELECT row_to_json(t)::text FROM {} t").format(sql.Identifier(table))).fetchall()
                self.assertNotIn("synthetic-token-A", str(contents))
        self.assertNotIn("synthetic-token-A", "\n".join(logs.output))
        def connect():
            return psycopg.connect(self.url, options=f"-c search_path={self.schema}")
        deleted = cli.reset(self.event.run_id, connect)
        self.assertEqual(deleted["ingestion_trace_events"], 6)
        self.assertEqual(self.counts(), (1, 1))

    def test_x09_erases_only_expired_tokens_and_keeps_token_values_out_of_telemetry(self):
        x09, = cli.resolve_fixtures("X09", cli.load_scenario())
        payload = x09["payload"]
        with self.pool.connection() as conn:
            now = conn.execute("SELECT statement_timestamp()").fetchone()[0]
        # Deliver while both tokens are active. Move the sweep clock forward to
        # give the two observations exact ages of 25 and 24 hours.
        sweep_time = now + timedelta(hours=23)
        older = cli.to_envelope(payload, now=sweep_time)
        boundary = cli.to_envelope({**payload, "event_id": "s07-c09-boundary", "token_age_h": 24}, now=sweep_time)
        control = {**boundary, "event_id": "s07-c09-control", "run_id": "another-run"}
        expired = cli.to_envelope({**payload, "event_id": "s07-c09-already-expired"}, now=now)
        future = {**boundary, "event_id": "s07-c09-future", "timestamp": (now + timedelta(hours=1)).isoformat()}
        queue, transformer = Queue(), EventTransformer()
        with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": payload["run_id"]}):
            subscriber = Subscriber("host", 1883, queue, self.store, transformer, 1, 1)
        worker = Worker(queue, self.store, transformer)
        topic = f"128-354/s07/{payload['run_id']}/telemetry/{payload['device_id']}"
        with self.assertLogs("ingestion", level="INFO") as logs:
            deliveries = ((older, "database_inserted"), (boundary, "database_inserted"),
                          ({**boundary, "timestamp": now.isoformat(), "value": "synthetic-later"}, "database_duplicate"),
                          (expired, "token_expired"), (future, "message_rejected"))
            for raw, expected_stage in deliveries:
                with self.subTest(event_id=raw["event_id"], expected_stage=expected_stage):
                    subscriber.on_message(None, None, SimpleNamespace(topic=topic, payload=json.dumps(raw).encode()))
                    prepared, trace = queue.get_nowait()
                    worker.process(prepared, trace)
                    self.assertEqual(trace.stages[-1]["stage"], expected_stage)
        self.assertEqual(self.store.insert_feature_token(transformer.prepare(control)), "inserted")
        with self.pool.connection() as conn:
            self.assertEqual(conn.execute("SELECT event_id FROM feature_tokens ORDER BY event_id").fetchall(),
                             [(boundary["event_id"],), (control["event_id"],), (older["event_id"],)])
        self.assertEqual(self.store.erase_expired_feature_tokens(as_of=sweep_time), 1)
        self.assertEqual(self.store.erase_expired_feature_tokens(as_of=sweep_time), 0)
        self.assertEqual(self.counts(), (0, 0))
        with self.pool.connection() as conn:
            rows = conn.execute("SELECT event_id,token_value,observed_at FROM feature_tokens ORDER BY event_id").fetchall()
            expected_observation = sweep_time - timedelta(hours=24)
            self.assertEqual(rows, [(raw["event_id"], payload["feature_token"], expected_observation)
                                    for raw in (boundary, control)])
            traces = conn.execute("SELECT row_to_json(t)::text FROM ingestion_trace_events t").fetchall()
        self.assertNotIn(payload["feature_token"], str(traces))
        self.assertNotIn(payload["feature_token"], "\n".join(logs.output))
        self.assertNotIn("synthetic-later", "\n".join(logs.output))
        deleted = cli.reset(payload["run_id"], lambda: psycopg.connect(self.url, options=f"-c search_path={self.schema}"))
        self.assertEqual(deleted["feature_tokens"], 1)
        with self.pool.connection() as conn:
            self.assertEqual(conn.execute("SELECT event_id FROM feature_tokens").fetchall(), [(control["event_id"],)])

    def test_token_retention_upgrade_is_repeatable_and_preserves_existing_telemetry(self):
        self.store.insert_raw(self.event)
        self.store.insert_typed(self.event)
        with psycopg.connect(self.url, autocommit=True, options=f"-c search_path={self.schema}") as conn:
            conn.execute("DROP TABLE feature_tokens")
            conn.execute((ROOT / "database/c05-token-suppression.sql").read_text())
            for _ in range(2):
                conn.execute((ROOT / "database/c09-token-retention.sql").read_text())
            self.assertEqual(conn.execute("SELECT count(*) FROM feature_tokens").fetchone(), (0,))
        trace = MessageTrace(self.event.event_id, None, self.event.device_id, self.event.run_id)
        trace.record(self.store, "token_expired", "suppressed")
        self.assertEqual(self.counts(), (1, 1))
        with self.pool.connection() as conn:
            self.assertEqual(conn.execute("SELECT stage,outcome FROM ingestion_trace_events").fetchall(),
                             [("token_expired", "suppressed")])

    def test_suppression_trace_upgrade_preserves_existing_data_and_is_repeatable(self):
        self.store.insert_raw(self.event)
        with self.pool.connection() as conn:
            # Restore the old constraints to exercise the real upgrade boundary.
            conn.execute("ALTER TABLE ingestion_trace_events DROP CONSTRAINT ingestion_trace_events_stage_check")
            conn.execute("ALTER TABLE ingestion_trace_events ADD CONSTRAINT ingestion_trace_events_stage_check CHECK (stage <> 'token_suppressed')")
            conn.execute("ALTER TABLE ingestion_trace_events DROP CONSTRAINT ingestion_trace_events_outcome_check")
            conn.execute("ALTER TABLE ingestion_trace_events ADD CONSTRAINT ingestion_trace_events_outcome_check CHECK (outcome <> 'suppressed')")
        with psycopg.connect(self.url, autocommit=True, options=f"-c search_path={self.schema}") as conn:
            for _ in range(2):
                conn.execute((ROOT / "database/c05-token-suppression.sql").read_text())
        trace = MessageTrace(self.event.event_id, None, self.event.device_id, self.event.run_id)
        trace.record(self.store, "token_suppressed", "suppressed")
        self.assertEqual(self.counts(), (1, 0))
        with self.pool.connection() as conn:
            self.assertEqual(conn.execute("SELECT stage,outcome FROM ingestion_trace_events").fetchall(),
                             [("token_suppressed", "suppressed")])


if __name__ == "__main__":
    unittest.main()
