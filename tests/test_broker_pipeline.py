"""Broker routing and ingestion contracts without running MQTT or PostgreSQL."""

import json
import os
from pathlib import Path
from queue import Queue
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import UUID, uuid4
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ingestion"))

from gateway.gateway import Gateway
from configurations.constants import SHOP_PRIVATE_TELEMETRY_TOPIC
from event_transformer import EventTransformer
from rules import apply_rules
from subscriber import Subscriber
from worker import Worker


def message(topic, payload):
    return SimpleNamespace(topic=topic, payload=json.dumps(payload).encode())


class MemoryStore:
    """Implement the storage boundary, including event-ID deduplication."""

    def __init__(self):
        self.events = {}
        self.raw_events = {}
        self.stages = []

    def record_stage(self, row):
        self.stages.append(row)

    def insert_raw(self, event):
        if event.event_id in self.raw_events:
            return False
        self.raw_events[event.event_id] = event
        return True

    def insert_typed(self, event):
        if event.event_id in self.events:
            return False
        self.events[event.event_id] = event
        return True


class BrokerPipelineTests(unittest.TestCase):
    def setUp(self):
        self.connections = []

        def connection(*args, **kwargs):
            mqtt = Mock()
            mqtt.client.publish.return_value = SimpleNamespace(rc=0)
            self.connections.append((args, kwargs, mqtt))
            return mqtt

        self.factory = patch("gateway.gateway.MqttConnection", side_effect=connection)
        self.factory.start()
        self.addCleanup(self.factory.stop)
        with patch.dict(os.environ, {}, clear=True):
            registration = Mock()
            registration.admits.side_effect = lambda device_id: device_id in {"t1", "sm1", "ac1"}
            self.gateway = Gateway("gw", registration=registration)
        self.private = self.gateway.private_mqtt.client
        self.public = self.gateway.public_mqtt.client
        self.reading = {"sensor_id": "t1", "value": 25, "unit": "C", "timestamp": 1793635200}

    def send_reading(self, payload=None, topic="my-house/gw/t1/temperature"):
        self.gateway._on_private_message(self.private, message(topic, self.reading if payload is None else payload))

    def envelope(self):
        return json.loads(self.public.publish.call_args.args[1])

    def test_distinct_connections_and_subscriptions(self):
        self.assertEqual([row[0][0] for row in self.connections], ["gw-private", "gw-public"])
        self.assertEqual([row[1]["host"] for row in self.connections], ["localhost", "public-broker"])
        self.gateway._on_private_connect(self.private)
        self.gateway._on_public_connect(self.public)
        private_topics = {call.args[0] for call in self.private.subscribe.call_args_list}
        self.assertEqual(private_topics, {f"my-house/gw/+/{metric}" for metric in ("temperature", "pm25", "smoke", "leak", "status")}
                         | {SHOP_PRIVATE_TELEMETRY_TOPIC, "my-house/gw/SHOP-01/state"})
        self.public.subscribe.assert_called_once_with("my-house/gw/in", qos=1)
        self.gateway.start()
        self.gateway.stop()
        for _, _, mqtt in self.connections:
            mqtt.start.assert_called_once()
            mqtt.stop.assert_called_once()

    def test_valid_reading_publishes_once_on_public_broker(self):
        self.send_reading()
        self.private.publish.assert_not_called()
        self.public.publish.assert_called_once()
        self.assertEqual(self.public.publish.call_args.args[0], "my-house/gw/out")
        self.assertEqual(self.public.publish.call_args.kwargs, {"qos": 1})
        envelope = self.envelope()
        UUID(envelope["event_id"])
        self.assertEqual({key: value for key, value in envelope.items() if key != "event_id"},
                         {"type": "telemetry", "device_id": "t1", "metric": "temperature",
                          "value": 25, "unit": "C", "timestamp": self.reading["timestamp"]})

    def test_new_message_has_new_id_but_republishing_envelope_keeps_id(self):
        self.send_reading()
        first = self.envelope()
        self.send_reading()
        self.assertNotEqual(first["event_id"], self.envelope()["event_id"])
        self.gateway._send(first)
        self.assertEqual(first, self.envelope())

    def test_invalid_sensor_messages_do_not_cross_broker_boundary(self):
        for payload in (None, [], {**self.reading, "value": True},
                        {**self.reading, "sensor_id": "t2"}, {**self.reading, "extra": 1}):
            with self.subTest(payload=payload):
                self.gateway._on_private_message(self.private, message("my-house/gw/t1/temperature", payload))
        self.send_reading(topic="my-house/gw/unknown/temperature")
        self.gateway._on_private_message(self.private, SimpleNamespace(topic="my-house/gw/t1/temperature", payload=b"invalid-json"))
        self.public.publish.assert_not_called()

    def test_commands_only_enter_via_public_client_and_publish_privately(self):
        command = message("my-house/gw/in", {"device_id": "ac1", "command": "set_power", "value": True})
        self.gateway._on_private_message(self.private, command)
        self.private.publish.assert_not_called()
        self.gateway._on_public_message(self.public, command)
        self.private.publish.assert_called_once_with("my-house/gw/ac1/command", json.dumps({"command": "set_power", "value": True}), qos=1)
        self.assertEqual(self.envelope()["type"], "command_sent")
        self.public.publish.reset_mock()
        self.gateway._on_public_message(self.public, message("my-house/gw/t1/temperature", self.reading))
        self.public.publish.assert_not_called()

    def test_invalid_command_is_reported_publicly_without_private_publication(self):
        self.gateway._on_public_message(self.public, message("my-house/gw/in", {"device_id": "unknown", "command": "set_power", "value": True}))
        self.private.publish.assert_not_called()
        self.assertEqual(self.envelope()["type"], "error")

    def test_status_and_retained_snapshot_publish_publicly(self):
        self.gateway._on_private_message(self.private, message("my-house/gw/ac1/status", False))
        self.private.publish.assert_not_called()
        calls = self.public.publish.call_args_list
        self.assertEqual(len(calls), 2)
        self.assertEqual(json.loads(calls[0].args[1]), {"type": "status", "device_id": "ac1", "value": False})
        self.assertEqual(json.loads(calls[1].args[1]), {"type": "status_snapshot", "values": {"ac1": False}})
        self.assertEqual(calls[1].kwargs, {"qos": 1, "retain": True})



class ProductIngestionTests(unittest.TestCase):
    def setUp(self):
        cases = json.loads((Path(__file__).resolve().parents[1] / "fixtures/scenario-cases.yml").read_text())
        self.fixture = next(case["payload"] for case in cases["fixtures"] if case["id"] == "S07-X02")
        self.queue, self.store, self.transformer = Queue(), MemoryStore(), EventTransformer()
        with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": self.fixture["run_id"]}):
            self.subscriber = Subscriber("public-broker", 1883, self.queue, self.store, self.transformer, 1, 1)
        self.topic = f"128-354/s07/{self.fixture['run_id']}/telemetry/SHOP-01"
        self.worker = Worker(self.queue, self.store, self.transformer)

    def deliver(self, payload=None, topic=None):
        self.subscriber.on_message(None, None, message(topic or self.topic, self.fixture if payload is None else payload))
        while not self.queue.empty():
            raw, trace = self.queue.get_nowait()
            self.worker.process(raw, trace)
            self.queue.task_done()

    def test_x02_stores_exact_payload_and_typed_string_once(self):
        self.deliver()
        self.deliver()
        self.assertEqual(len(self.store.raw_events), 1)
        self.assertEqual(len(self.store.events), 1)
        event = self.store.events[self.fixture["event_id"]]
        self.assertEqual(event.raw_event, self.fixture)
        self.assertEqual((event.event_id, event.run_id, event.device_id),
                         (self.fixture["event_id"], self.fixture["run_id"], "SHOP-01"))
        self.assertEqual((event.string_value, event.unit, event.status), ("P-01", "code", "accepted"))
        self.assertIsNone(event.numeric_value)
        self.assertIsNone(event.low_stock)
        self.assertIsNone(event.full)
        self.assertEqual(event.observed_at, datetime(2026, 11, 25, 12, tzinfo=timezone.utc))
        stages = [row["stage"] for row in self.store.stages]
        self.assertLess(stages.index("raw_inserted"), stages.index("database_inserted"))
        self.assertEqual(stages.count("database_inserted"), 1)
        self.assertIn("raw_duplicate", stages)
        self.assertTrue(all(row["run_id"] == self.fixture["run_id"] for row in self.store.stages))

    def test_subscription_uses_scoped_topic_qos_and_distinct_client_id(self):
        client = Mock()
        self.subscriber.on_connect(client, None, None, SimpleNamespace(is_failure=False), None)
        client.subscribe.assert_called_once_with(self.topic.replace("SHOP-01", "+"), qos=1)
        with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": self.fixture["run_id"]}), patch("subscriber.mqtt.Client") as factory:
            subscriber = Subscriber("host", 1883, self.queue, self.store, self.transformer, 2, 2)
        self.assertEqual(factory.call_args.kwargs["client_id"], "s07-synthetic-run-01-ingestion-2")
        self.assertEqual(subscriber.topic, "$share/ingestion/128-354/s07/synthetic-run-01/telemetry/+")

    def test_safe_ids_and_both_timestamp_forms(self):
        for event_id in (str(uuid4()), "A", "A" * 64, "s07-event-02"):
            for timestamp in (1795608000, "2026-11-25T12:00:00Z", "2026-11-25T12:00:00+00:00"):
                with self.subTest(event_id=event_id, timestamp=timestamp):
                    event = self.transformer.transform({**self.fixture, "event_id": event_id, "timestamp": timestamp})
                    self.assertEqual(event.event_id, event_id)
                    self.assertEqual(event.observed_at, datetime(2026, 11, 25, 12, tzinfo=timezone.utc))

    def test_invalid_product_envelopes_never_reach_raw_or_typed_store(self):
        variants = [{**self.fixture, "event_id": value} for value in ("", "a" * 65, "a_b", 7)]
        variants += [{**self.fixture, "timestamp": value} for value in (True, -1, 1.5, "2026-11-25", "2026-11-25T12:00:00", "2026-11-25T12:00:00+07:00", "bad")]
        variants += [{**self.fixture, "value": value} for value in (None, True, 123, "", " ")]
        variants += [{key: value for key, value in self.fixture.items() if key != "run_id"},
                     {**self.fixture, "run_id": ""}, {**self.fixture, "sensor_field": "feature_token"},
                     {**self.fixture, "collection_allowed": "false"}]
        for raw in variants:
            with self.subTest(raw=raw):
                self.deliver(raw)
                self.assertEqual(self.store.stages[-1]["stage"], "message_rejected")
        self.assertFalse(self.store.raw_events)
        self.assertFalse(self.store.events)

    def test_scope_mismatch_and_invalid_json_are_rejected(self):
        self.deliver({**self.fixture, "run_id": "another-run"})
        self.deliver(topic=self.topic.replace("SHOP-01", "SHOP-02"))
        self.subscriber.on_message(None, None, SimpleNamespace(topic=self.topic, payload=b"not-json"))
        self.assertFalse(self.store.raw_events)
        self.assertFalse(self.store.events)
        self.assertEqual(sum(row["outcome"] == "rejected" for row in self.store.stages), 3)

    def test_extra_token_fields_are_stripped_before_storage(self):
        raw = {**self.fixture, "collection_allowed": False, "feature_token": "synthetic-secret", "extra": {"feature_token": "synthetic-secret"}}
        self.deliver(raw)
        event = self.store.events[raw["event_id"]]
        self.assertNotIn("synthetic-secret", json.dumps(event.raw_event))
        self.assertNotIn("synthetic-secret", json.dumps(self.store.stages, default=str))
        self.assertEqual(raw["feature_token"], "synthetic-secret")

    def test_failed_typed_write_leaves_raw_and_redelivery_does_not_retry(self):
        with patch.object(self.store, "insert_typed", side_effect=RuntimeError("synthetic-secret")) as typed:
            self.deliver()
            self.deliver()
        typed.assert_called_once()
        self.assertEqual(len(self.store.raw_events), 1)
        self.assertFalse(self.store.events)
        self.assertIn("database_write_failed", [row["stage"] for row in self.store.stages])
        self.assertNotIn("synthetic-secret", json.dumps(self.store.stages, default=str))


class TokenSuppressionTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "tools"))
        from s07 import cli
        self.cli = cli
        self.scenario = cli.load_scenario()
        self.run_id = "token-test-run"
        self.queue, self.store = Queue(), MemoryStore()
        self.transformer = EventTransformer()
        with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": self.run_id}):
            self.subscriber = Subscriber("host", 1883, self.queue, self.store, self.transformer, 1, 1)

    def fixture(self, ref):
        fixture = self.cli.resolve_fixtures(ref, self.scenario)[0]
        return self.cli.build_message(fixture, self.run_id)

    def test_exact_x01_and_x05_cli_payloads_are_suppressed_without_queue_or_data_writes(self):
        for ref in ("X01", "X05"):
            topic, raw = self.fixture(ref)
            original = json.dumps(raw, sort_keys=True)
            with self.subTest(ref=ref), patch.object(self.store, "insert_raw") as raw_insert, \
                 patch.object(self.store, "insert_typed") as typed_insert:
                self.subscriber.on_message(None, None, message(topic, raw))
                raw_insert.assert_not_called()
                typed_insert.assert_not_called()
            self.assertTrue(self.queue.empty())
            row = self.store.stages[-1]
            self.assertEqual((row["stage"], row["outcome"]), ("token_suppressed", "suppressed"))
            self.assertEqual((row["event_id"], row["run_id"], row["device_id"]),
                             (raw["event_id"], self.run_id, "SHOP-01"))
            self.assertIsNone(row["error_message"])
            self.assertNotIn("synthetic-token-A", json.dumps(self.store.stages, default=str))
            self.assertEqual(json.dumps(raw, sort_keys=True), original)

    def test_invalid_envelope_permission_and_scope_cannot_claim_suppression(self):
        topic, source = self.fixture("X05")
        variants = [{**source, "timestamp": "bad"}, {**source, "event_id": "not/safe"},
                    {**source, "run_id": "another-run"}, {**source, "collection_allowed": "false"},
                    {**source, "collection_allowed": 0},
                    {**source, "sensor_field": None}, {**source, "sensor_field": "unknown"},
                    {key: value for key, value in source.items() if key != "run_id"}]
        for raw in variants:
            self.subscriber.on_message(None, None, message(topic, raw))
            self.assertEqual(self.store.stages[-1]["stage"], "message_rejected")
        self.subscriber.on_message(None, None, message(topic.replace("SHOP-01", "SHOP-02"), source))
        self.assertEqual(self.store.stages[-1]["stage"], "message_rejected")
        self.assertNotIn("token_suppressed", [row["stage"] for row in self.store.stages])
        self.assertTrue(self.queue.empty())

    def test_missing_permission_rejects_token_input_without_storage(self):
        for ref in ("X01", "X05"):
            topic, source = self.fixture(ref)
            raw = {key: value for key, value in source.items() if key != "collection_allowed"}
            self.subscriber.on_message(None, None, message(topic, raw))
            self.assertEqual(self.store.stages[-1]["stage"], "message_rejected")
        self.assertTrue(self.queue.empty())
        self.assertNotIn("synthetic-token-A", json.dumps(self.store.stages, default=str))

    def test_allowed_shop_token_reaches_only_dedicated_store(self):
        topic, source = self.fixture("X02")
        value = "synthetic-token-A"
        raw = {**source, "sensor_field": "feature_token", "value": value,
               "unit": "token", "collection_allowed": True}
        self.subscriber.on_message(None, None, message(topic, raw))
        prepared, trace = self.queue.get_nowait()
        self.assertEqual(prepared.value, value)
        self.assertNotIn(value, repr(prepared))
        worker = Worker(self.queue, self.store, self.transformer)
        with patch.object(self.store, "insert_feature_token", create=True, return_value="inserted") as insert:
            worker.process(prepared, trace)
            insert.assert_called_once_with(prepared)
        self.assertEqual(self.store.stages[-1]["stage"], "database_inserted")
        with patch.object(self.store, "insert_feature_token", create=True, side_effect=RuntimeError(value)):
            worker.process(prepared, trace)
        self.assertEqual(self.store.stages[-1]["stage"], "database_write_failed")
        self.assertFalse(self.store.raw_events)
        self.assertFalse(self.store.events)
        self.assertNotIn(value, json.dumps(self.store.stages, default=str))

    def test_malformed_allowed_token_values_are_rejected(self):
        topic, source = self.fixture("X02")
        for value in (None, 4, "  ", "invalid\0value", "\ud800"):
            with self.subTest(value=value):
                raw = {**source, "sensor_field": "feature_token", "value": value,
                       "unit": "token", "collection_allowed": True}
                self.subscriber.on_message(None, None, message(topic, raw))
                self.assertEqual(self.store.stages[-1]["stage"], "message_rejected")
        self.assertTrue(self.queue.empty())

    def test_mixed_reading_is_sanitized_before_queue_and_still_stored(self):
        topic, source = self.fixture("X02")
        raw = {**source, "collection_allowed": False, "feature_token": "synthetic-token-A",
               "extra": {"feature_token": "synthetic-token-A"}}
        self.subscriber.on_message(None, None, message(topic, raw))
        prepared, trace = self.queue.get_nowait()
        self.assertNotIn("synthetic-token-A", json.dumps(prepared))
        self.assertNotIn("feature_token", prepared)
        self.assertIsNot(prepared, raw)
        self.assertEqual(raw["feature_token"], "synthetic-token-A")
        Worker(self.queue, self.store, self.transformer).process(prepared, trace)
        self.assertEqual(self.store.events[raw["event_id"]].string_value, "P-01")
        self.assertNotIn("synthetic-token-A", json.dumps(self.store.raw_events[raw["event_id"]].raw_event))


class NumericValidationTests(unittest.TestCase):
    def setUp(self):
        cases = json.loads((Path(__file__).resolve().parents[1] / "fixtures/scenario-cases.yml").read_text(encoding="utf-8"))
        self.fixtures = [case["payload"] for case in cases["fixtures"]
                         if case["id"] in ("S07-X21", "S07-X25")]
        self.transformer = EventTransformer()

    def test_x21_and_x25_reject_with_reason_before_queue_or_store(self):
        for raw in self.fixtures:
            with self.subTest(event_id=raw["event_id"]):
                queue, store = Queue(), MemoryStore()
                with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": raw["run_id"]}):
                    subscriber = Subscriber("host", 1883, queue, store, self.transformer, 1, 1)
                topic = f"128-354/s07/{raw['run_id']}/telemetry/{raw['device_id']}"
                with patch.object(store, "insert_raw") as insert_raw, \
                     patch.object(store, "insert_typed") as insert_typed, \
                     patch.object(self.transformer, "transform") as transform:
                    for _ in range(2):
                        subscriber.on_message(None, None, message(topic, raw))
                    insert_raw.assert_not_called()
                    insert_typed.assert_not_called()
                    transform.assert_not_called()
                self.assertTrue(queue.empty())
                self.assertFalse(store.raw_events)
                self.assertFalse(store.events)
                rejected = [row for row in store.stages if row["stage"] == "message_rejected"]
                self.assertEqual(len(rejected), 2)
                self.assertNotEqual(rejected[0]["trace_id"], rejected[1]["trace_id"])
                for row in rejected:
                    self.assertEqual((row["event_id"], row["run_id"], row["device_id"]),
                                     (raw["event_id"], raw["run_id"], raw["device_id"]))
                    self.assertEqual((row["outcome"], row["error_type"], row["error_message"]),
                                     ("rejected", "ValueError", "shelf_weight requires a finite number"))

    def test_invalid_numeric_types_and_missing_values_have_safe_field_reason(self):
        for field in ("shelf_weight", "customer_count"):
            invalid = ("bad", "450", "", None, True, False, float("nan"),
                       float("inf"), -float("inf"), [], {})
            for value in invalid:
                with self.subTest(field=field, value=value):
                    with self.assertRaisesRegex(ValueError, f"^{field} requires a finite number$"):
                        self.transformer.validate({**self.fixtures[0], "sensor_field": field, "value": value})
            missing = {key: value for key, value in self.fixtures[0].items() if key != "value"}
            with self.assertRaisesRegex(ValueError, f"^{field} requires a finite number$"):
                self.transformer.validate({**missing, "sensor_field": field})
        # Invalid numeric payload contents never appear in the rejection reason.
        with self.assertRaises(ValueError) as caught:
            self.transformer.validate({**self.fixtures[0], "value": "synthetic-private-marker"})
        self.assertNotIn("synthetic-private-marker", str(caught.exception))

    def test_finite_json_numbers_pass_validation_without_coercion(self):
        for field in ("shelf_weight", "customer_count"):
            for value in (0, -1, 450, 450.5, 1e100, 10 ** 400):
                with self.subTest(field=field, value=value):
                    raw = {**self.fixtures[0], "sensor_field": field, "value": value}
                    self.transformer.validate(raw)
                    self.assertIs(raw["value"], value)

    def test_worker_applies_low_stock_after_raw_insert_and_skips_duplicates(self):
        source = self.fixtures[0]
        for value, status, low_stock in ((450, "low_stock", True), (500, "normal", False)):
            with self.subTest(value=value):
                raw = {**source, "value": value}
                event_id = raw["event_id"]
                queue, store = Queue(), MemoryStore()
                with patch.dict(os.environ, {"PUBLIC_MQTT_RUN_ID": raw["run_id"]}):
                    subscriber = Subscriber("host", 1883, queue, store, self.transformer, 1, 1)
                worker = Worker(queue, store, self.transformer)
                topic = f"128-354/s07/{raw['run_id']}/telemetry/{raw['device_id']}"

                def evaluate(event):
                    self.assertIs(store.raw_events[event_id], event)
                    self.assertIsNone(event.low_stock)
                    self.assertNotIn(event_id, store.events)
                    return apply_rules(event)

                with patch("worker.apply_rules", side_effect=evaluate) as rule:
                    for _ in range(2):
                        subscriber.on_message(None, None, message(topic, raw))
                        worker.process(*queue.get_nowait())
                    rule.assert_called_once()
                event = store.events[event_id]
                self.assertEqual((event.sensor_field, event.numeric_value, event.status, event.low_stock),
                                 ("shelf_weight", value, status, low_stock))
                self.assertIsNone(event.string_value)

    def test_customer_count_rule_applies_at_and_above_ten(self):
        for count, status, full in ((9, "normal", False), (10, "full", True), (11, "full", True)):
            with self.subTest(count=count):
                raw = {**self.fixtures[0], "sensor_field": "customer_count", "unit": "persons", "value": count}
                prepared = self.transformer.transform(raw)
                self.assertIsNone(prepared.full)
                self.assertEqual(prepared.numeric_value, count)
                event = apply_rules(prepared)
                self.assertEqual((event.status, event.full), (status, full))
                self.assertIsNone(event.low_stock)


if __name__ == "__main__":
    unittest.main()
