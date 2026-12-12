"""Planned PR 19: the CI runtime probes follow SHOP-01 (D-505). No Docker needed."""
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import project  # noqa: E402

RUN = "s07-0123456789abcdef"
COMPOSE = ["docker", "compose"]
X20 = dict(event_id="s07-trace-01", device_id="SHOP-01", sensor_field="shelf_weight", value=450, unit="g",
           status="low_stock", low_stock=True, full=None)
SENSOR = X20 | dict(event_id="3e21a31b-d180-4e2a-a720-7950054c2560")


def stored(event, **changes):
    return json.dumps(event | dict(run_id=RUN, raw_event_id=event["event_id"], raw_value=event["value"]) | changes)


class FakeStack:
    """Answers the probes' commands and dashboard API requests."""

    def __init__(self, rows=(), api=(), newest="", gateway_log="", run_id=RUN):
        self.rows = {json.loads(row)["event_id"]: row for row in rows}
        self.api, self.newest, self.gateway_log, self.run_id = list(api), newest, gateway_log, run_id
        self.published, self.urls = [], []

    def command(self, args, **_):
        if "run-id" in args:
            output = self.run_id + "\n"
        elif "mosquitto_pub" in args:
            self.published.append((args[args.index("-t") + 1], json.loads(args[args.index("-m") + 1])))
            output = ""
        elif "logs" in args:
            output = self.gateway_log
        elif "ORDER BY" in args[-1]:
            output = self.newest
        else:
            output = next((row for event, row in self.rows.items() if f"'{event}'" in args[-1]), "")
        return dict(command=args, status="pass", exit_code=0, output=output)

    def http(self, url, expect_json=False):
        self.urls.append(url)
        return {"items": self.api}


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.group = project.settings()

    def run_probe(self, name, stack):
        with mock.patch.object(project, "command", stack.command), mock.patch.object(project, "http", stack.http), \
                mock.patch.object(project.time, "sleep"), mock.patch("builtins.print"):
            return getattr(project, name)(COMPOSE, self.group)

    def test_fixture_is_published_unchanged_on_the_live_run_topic(self):
        stack = FakeStack([stored(X20)], [X20])
        self.assertIn("s07-trace-01", self.run_probe("mqtt_sql_probe", stack))
        topic, payload = stack.published[0]
        self.assertEqual(topic, f"128-354/s07/{RUN}/telemetry/SHOP-01")
        self.assertEqual(payload, dict(event_id="s07-trace-01", run_id=RUN, device_id="SHOP-01", value=450,
                                       unit="g", sensor_field="shelf_weight", timestamp="2026-11-25T12:01:00Z"))
        self.assertTrue(stack.urls[0].endswith("/api/v1/telemetry?event_id=s07-trace-01"))

    def test_fixture_never_stored_or_stored_wrong_fails(self):
        for rows in ([], [stored(X20, value=451)], [stored(X20, status="normal")], [stored(X20, raw_value=1)],
                     [stored(X20, run_id="another-run")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.run_probe("mqtt_sql_probe", FakeStack(rows, [X20]))

    def test_dashboard_api_must_match_sql(self):
        for api in ([], [X20, X20], [X20 | dict(value="450")], [X20 | dict(status="normal")],
                    [X20 | dict(low_stock=None)], [{"event_id": "s07-trace-01"}]):
            with self.subTest(api=api), self.assertRaises(ValueError):
                self.run_probe("mqtt_sql_probe", FakeStack([stored(X20)], api))

    def test_unsafe_run_id_never_reaches_a_topic(self):
        for run_id in ("", "a/b", "#"):
            stack = FakeStack([stored(X20)], [X20], run_id=run_id)
            with self.subTest(run_id=run_id), self.assertRaises(ValueError):
                self.run_probe("mqtt_sql_probe", stack)
            self.assertEqual(stack.published, [])

    def test_device_reading_must_have_passed_the_gateway(self):
        event = SENSOR["event_id"]
        good = FakeStack([stored(SENSOR)], [SENSOR], newest=event, gateway_log=f"Relayed event_id={event} x")
        self.assertIn(event, self.run_probe("gateway_probe", good))
        for broken in (dict(newest=""), dict(gateway_log="nothing relayed")):
            options = dict(newest=event, gateway_log=f"event_id={event} x") | broken
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                self.run_probe("gateway_probe", FakeStack([stored(SENSOR)], [SENSOR], **options))


class ServiceCheckTests(unittest.TestCase):
    def check(self, *changes):
        group = project.settings()
        rows = [dict(Service=name, State="running", Health="", ExitCode=0) for name in group["runtime"]["services"]]
        rows += [dict(Service="secrets-init", State="exited", Health="", ExitCode=0)]
        for name, change in changes:
            next(row for row in rows if row["Service"] == name).update(change)
        result = dict(command=[], status="pass", exit_code=0, output="\n".join(map(json.dumps, rows)))
        with mock.patch.object(project, "command", return_value=result), mock.patch("builtins.print"):
            project.check_services(COMPOSE, group, {})

    def test_finished_one_shot_service_is_fine(self):
        self.check()

    def test_failed_one_shot_or_stopped_service_is_not(self):
        for change in (("secrets-init", dict(ExitCode=1)), ("gateway", dict(State="exited")),
                       ("backend", dict(Health="unhealthy"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check(change)


if __name__ == "__main__":
    unittest.main()
