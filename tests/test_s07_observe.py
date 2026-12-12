"""Planned PR 18: the independent MQTT observer (D-504). No broker needed."""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from s07 import cli, observe  # noqa: E402

RUN = "s07-0123456789abcdef"
NOW = datetime(2026, 12, 12, 9, 30, tzinfo=timezone.utc)
TOKEN = "synthetic-token-A"


def message(payload, channel="telemetry", device="SHOP-01", retain=False):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    return SimpleNamespace(topic=f"128-354/s07/{RUN}/{channel}/{device}", payload=body, qos=1, retain=retain)


class RecordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenario = cli.load_scenario()

    def fixture(self, ref):
        return cli.resolve_fixtures(ref, self.scenario)[0]

    def test_records_event_id_topic_time_and_payload(self):
        _, payload = cli.build_message(self.fixture("X20"), RUN)
        record = observe.record(message(payload), NOW)
        self.assertEqual(record, {
            "observed_at": "2026-12-12T09:30:00.000Z",
            "topic": f"128-354/s07/{RUN}/telemetry/SHOP-01",
            "event_id": "s07-trace-01", "qos": 1, "retain": False, "payload": payload})

    def test_every_token_fixture_is_hidden(self):
        for ref in ("X01", "X05", "X09"):
            with self.subTest(ref=ref):
                fixture = self.fixture(ref)
                self.assertIn(TOKEN, json.dumps(fixture["payload"]), "fixture no longer carries a token")
                _, payload = cli.build_message(fixture, RUN)
                record = observe.record(message(payload), NOW)
                self.assertNotIn(TOKEN, json.dumps(record))
                self.assertIn(observe.HIDDEN, json.dumps(record))
                self.assertEqual(record["event_id"], fixture["event_id"])

    def test_nested_and_non_text_tokens_are_hidden(self):
        payload = {"event_id": "e-1", "items": [{"feature_token": [TOKEN]}],
                   "inner": {"sensor_field": "feature_token", "value": {"t": TOKEN}}}
        self.assertNotIn(TOKEN, json.dumps(observe.record(message(payload), NOW)))

    def test_ordinary_values_are_not_hidden(self):
        payload = {"event_id": "e-1", "sensor_field": "product_code", "value": "P-01", "unit": "code"}
        self.assertEqual(observe.record(message(payload), NOW)["payload"], payload)

    def test_unreadable_payload_is_counted_but_never_echoed(self):
        for body in (b'{"feature_token": "synthetic-token-A"', b"\xff\xfe" + TOKEN.encode()):
            with self.subTest(body=body):
                record = observe.record(message(body), NOW)
                self.assertNotIn(TOKEN, json.dumps(record))
                self.assertIsNone(record["event_id"])
                self.assertIsNone(record["payload"])
                self.assertEqual(record["error"], f"not JSON UTF-8 ({len(body)} bytes)")

    def test_non_object_json_is_never_echoed(self):
        record = observe.record(message(json.dumps(TOKEN).encode()), NOW)
        self.assertNotIn(TOKEN, json.dumps(record))
        self.assertEqual(record["error"], "not a JSON object")


class MatchTests(unittest.TestCase):
    def test_event_filter_keeps_the_command_and_its_state_report(self):
        command = observe.record(message({"event_id": "s07-command-01"}, "command"), NOW)
        state = observe.record(message({"event_id": "s-1", "command_event_id": "s07-command-01"}, "state"), NOW)
        other = observe.record(message({"event_id": "s-2"}, "state"), NOW)
        self.assertEqual([observe.matches(r, "s07-command-01") for r in (command, state, other)],
                         [True, True, False])
        self.assertTrue(observe.matches(other, None))


class FakeClient:
    """Delivers the given messages as soon as the subscription is confirmed."""

    def __init__(self, messages, connect_failure=False, subscribe_failure=False):
        self.messages, self.connect_failure, self.subscribe_failure = messages, connect_failure, subscribe_failure
        self.subscribed, self.stopped = None, False

    def connect(self, host, port):
        self.address = (host, port)

    def loop_start(self):
        self.on_connect(self, None, None, SimpleNamespace(is_failure=self.connect_failure), None)

    def subscribe(self, topics):
        self.subscribed = topics
        self.on_subscribe(self, None, 1, [SimpleNamespace(is_failure=self.subscribe_failure)] * len(topics), None)
        for item in self.messages:
            self.on_message(self, None, item)
        return 0, 1

    def loop_stop(self):
        self.stopped = True

    def disconnect(self):
        pass


class ObserveTests(unittest.TestCase):
    def run_observer(self, client, **options):
        out, err = io.StringIO(), io.StringIO()
        settings = dict(seconds=0.2, count=None, event_id=None) | options
        with mock.patch("paho.mqtt.client.Client", return_value=client) as factory, \
                redirect_stdout(out), redirect_stderr(err):
            try:
                total = observe.observe(RUN, "broker", 1883, **settings)
            finally:
                self.factory, self.err = factory, err.getvalue()
        return total, [json.loads(line) for line in out.getvalue().splitlines()]

    def test_own_client_id_and_scoped_qos1_subscriptions(self):
        client = FakeClient([])
        self.run_observer(client)
        self.assertEqual(self.factory.call_args.kwargs["client_id"], f"s07-{RUN}-observer")
        self.assertEqual(client.subscribed,
                         [(f"128-354/s07/{RUN}/{channel}/+", 1) for channel in ("telemetry", "command", "state")])
        self.assertTrue(client.stopped)

    def test_stdout_is_one_json_record_per_message(self):
        total, lines = self.run_observer(FakeClient([message({"event_id": "a"}), message({"event_id": "a"})]))
        self.assertEqual(total, 2)
        self.assertEqual([line["event_id"] for line in lines], ["a", "a"], "duplicates must stay visible")

    def test_count_stops_early_and_filter_applies_first(self):
        items = [message({"event_id": i}) for i in ("a", "b", "b", "b")]
        total, lines = self.run_observer(FakeClient(items), seconds=30, count=2, event_id="b")
        self.assertEqual((total, [line["event_id"] for line in lines]), (2, ["b", "b"]))

    def test_refused_connection_or_subscription_is_a_clean_error(self):
        for failure in ("connect_failure", "subscribe_failure"):
            client = FakeClient([], **{failure: True})
            with self.subTest(failure=failure), self.assertRaises(cli.CliError):
                self.run_observer(client, seconds=30)
            self.assertTrue(client.stopped)


    def test_never_connected_is_an_error_not_an_empty_observation(self):
        client = FakeClient([])

        def drop_repeatedly():
            for _ in range(3):
                client.on_disconnect(client, None, None, SimpleNamespace(is_failure=True), None)

        client.loop_start = drop_repeatedly
        with self.assertRaisesRegex(cli.CliError, "never connected"):
            self.run_observer(client)
        self.assertEqual(len(self.err.splitlines()), 1, "retries must not flood the terminal")


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *argv, total=1):
        err = io.StringIO()
        with mock.patch.dict("os.environ", {"PUBLIC_MQTT_RUN_ID": RUN}), \
                mock.patch.object(observe, "observe", return_value=total) as called, redirect_stderr(err):
            return cli.main(["observe", *argv]), called, err.getvalue()

    def test_exit_code_tells_whether_anything_was_seen(self):
        self.assertEqual(self.run_cli("--seconds", "5")[0], 0)
        code, _, err = self.run_cli("--seconds", "5", total=0)
        self.assertEqual(code, 1)
        self.assertIn("nothing observed", err)

    def test_bad_options_are_refused_before_connecting(self):
        for argv in (("--seconds", "0"), ("--count", "0"), ("--event-id", "a/b")):
            with self.subTest(argv=argv):
                code, called, _ = self.run_cli(*argv)
                self.assertEqual(code, 2)
                called.assert_not_called()


if __name__ == "__main__":
    unittest.main()
