"""Planned PR 17: operator-only HTTP, scoped MQTT and independent state reports."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from uuid import UUID, uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend-api"))
from fastapi.testclient import TestClient
from app.application import Application
from app.data.actuator_mqtt import ActuatorMqtt
from app.entities.actuator import ActuatorError, COMMANDS
from app.entities.identity import Actor, IdentityUnavailable
from app.services.actuator_service import ActuatorService

RUN = "s07-test-operator"


class Transport:
    def __init__(self):
        self.run_id = RUN
        self.connected = True
        self.published = []
        self.result = True
        self.on_publish = lambda payload: None
        self.starts = self.stops = 0

    def start(self, status, reconnect):
        self.starts += 1
        self.status, self.reconnect = status, reconnect

    def stop(self):
        self.stops += 1

    def publish(self, payload, timeout):
        self.published.append((payload, timeout))
        self.on_publish(payload)
        return self.result and self.connected


class ActuatorApiTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.transport = Transport()
        self.service = ActuatorService(self.transport, clock=lambda: self.now,
                                       utcnow=lambda: datetime(2026, 12, 12, tzinfo=timezone.utc))
        self.identity = Mock()
        self.identity.resolve_actor.return_value = Actor(uuid4(), {"operator"})
        self.client = TestClient(Application(repository=Mock(), actuator_service=self.service,
                                            identity_repository=self.identity).app)
        self.headers = {"Authorization": "Bearer " + secrets.token_hex(32)}

    def post(self, body=None, headers=None, device="SHOP-01", **kwargs):
        options = {"headers": self.headers if headers is None else headers}
        if body is not None:
            options["json"] = body
        options.update(kwargs)
        return self.client.post(f"/api/v1/actuators/{device}/commands", **options)

    def state(self, actuator="camera shutter"):
        return next(x for x in self.service.actuators()["actuators"] if x["actuator"] == actuator)

    def report(self, command_id, command="close shutter", **changes):
        actuator, state = COMMANDS[command]
        report = dict(event_id=str(uuid4()), run_id=RUN, device_id="SHOP-01",
                      timestamp="2026-12-12T00:00:00Z", actuator=actuator,
                      reported_state=state, simulated_effect="synthetic effect",
                      command_event_id=command_id)
        report.update(changes)
        return report

    def test_authorization_precedes_json_device_and_publish(self):
        for body in (b"not json", b'{"command":"close shutter"}'):
            self.assertEqual(self.post(headers={}, content=body, device="unknown").status_code, 401)
        self.identity.resolve_actor.return_value = None
        self.assertEqual(self.post({"command": "close shutter"}).status_code, 401)
        self.identity.resolve_actor.return_value = Actor(uuid4(), {"viewer"})
        self.assertEqual(self.post({"command": "close shutter"}).status_code, 403)
        duplicate = [("Authorization", "Bearer a"), ("Authorization", "Bearer b")]
        self.assertEqual(self.post({"command": "close shutter"}, headers=duplicate).status_code, 401)
        self.assertEqual(self.transport.published, [])

    def test_identity_failure_is_safe_503_and_never_publishes(self):
        self.identity.resolve_actor.side_effect = IdentityUnavailable()
        response = self.post({"command": "close shutter"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["message"], "Authentication is temporarily unavailable.")
        self.assertEqual(self.transport.published, [])

    def test_all_four_commands_generate_scoped_envelopes_without_credentials(self):
        for name in COMMANDS:
            response = self.post({"command": name})
            self.assertEqual(response.status_code, 202)
            event, timeout = self.transport.published[-1]
            UUID(event["event_id"])
            self.assertEqual(response.json()["command_event_id"], event["event_id"])
            self.assertEqual(event, dict(event_id=event["event_id"], run_id=RUN, device_id="SHOP-01",
                                        timestamp="2026-12-12T00:00:00Z", command=name, role="operator"))
            self.assertEqual(timeout, 2)
            self.assertNotIn(self.headers["Authorization"], json.dumps(event))
        self.assertEqual(len(self.transport.published), 4)

    def test_x22_fixture_preserves_safe_command_id_without_timestamp_or_role_input(self):
        root = Path(__file__).resolve().parents[1]
        fixture = next(x["payload"] for x in json.loads((root / "fixtures/scenario-cases.yml").read_text())["fixtures"]
                       if x["id"] == "S07-X22")
        response = self.post({k: fixture[k] for k in ("command", "event_id")})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"command_event_id": fixture["event_id"], "state": "pending"})

    def test_invalid_bodies_ids_and_client_privilege_fields_are_rejected(self):
        variants = [{}, [], {"command": "set_power"}, {"command": True},
                    {"command": "close shutter", "role": "operator"},
                    {"command": "close shutter", "run_id": RUN},
                    {"command": "close shutter", "event_id": None}]
        variants += [{"command": "close shutter", "event_id": x} for x in ("", "a/b", "x" * 65)]
        for body in variants:
            self.assertEqual(self.post(body).status_code, 400, body)
        self.assertEqual(self.post({"command": "close shutter"}, device="ac1").status_code, 404)
        self.assertEqual(self.post(content=b"invalid json").status_code, 400)
        self.assertEqual(self.post(content=b"x" * 8193).status_code, 400)
        self.assertEqual(self.transport.published, [])

    def test_pending_ack_requires_separate_matching_state_and_rejects_mismatch(self):
        event_id = self.post({"command": "close shutter"}).json()["command_event_id"]
        self.assertEqual(self.state()["command"]["state"], "pending")
        self.assertEqual(self.state()["observed"]["state"], "unknown")
        for report in [self.report("other-command"), self.report(event_id, "turn indicator on"),
                       self.report(event_id, run_id="other-run"),
                       self.report(event_id, timestamp="bad"),
                       self.report(event_id, event_id=event_id)]:
            self.service.receive(report)
            self.assertEqual(self.state()["command"]["state"], "pending")
        self.service.receive(self.report(event_id))
        state = self.client.get("/api/v1/actuators").json()["actuators"][0]
        self.assertEqual(state["command"]["state"], "observed")
        self.assertEqual(state["observed"]["report"]["command_event_id"], event_id)
        self.assertNotEqual(state["observed"]["report"]["event_id"], event_id)

    def test_early_state_can_prove_application_when_puback_is_lost(self):
        self.transport.on_publish = lambda event: self.service.receive(self.report(event["event_id"]))
        self.transport.result = False
        response = self.post({"command": "close shutter"})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["state"], "observed")

    def test_duplicate_http_is_idempotent_and_conflicting_id_is_409(self):
        body = {"command": "close shutter", "event_id": "s07-command-01"}
        self.assertEqual(self.post(body).json(), self.post(body).json())
        self.assertEqual(len(self.transport.published), 1)
        self.assertEqual(self.post({**body, "command": "show full"}).status_code, 409)
        self.assertEqual(self.post({"command": "close shutter"}).status_code, 409)
        self.service.receive(self.report(body["event_id"]))
        self.assertEqual(self.post(body).json()["state"], "observed")
        self.assertEqual(len(self.transport.published), 1)

    def test_concurrent_duplicate_posts_publish_once(self):
        entered, release = Event(), Event()
        def publishing(event):
            entered.set()
            self.assertTrue(release.wait(3))
        self.transport.on_publish = publishing
        body = {"command": "close shutter", "event_id": "same-request"}
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(self.service.command, "SHOP-01", body)
            self.assertTrue(entered.wait(3))
            with self.assertRaises(ActuatorError) as error:
                self.service.command("SHOP-01", body)
            self.assertEqual(error.exception.code, "publication_pending")
            self.assertEqual(len(self.transport.published), 1)
            release.set()
            pending.result()

    def test_failure_is_safe_visible_and_never_automatically_replayed(self):
        self.transport.result = False
        body = {"command": "close shutter", "event_id": "failed-request"}
        response = self.post(body)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "publication_failed")
        self.assertEqual(self.state()["command"]["state"], "publication_failed")
        self.transport.result = True
        self.assertEqual(self.post(body).status_code, 409)
        self.assertEqual(len(self.transport.published), 1)
        self.assertEqual(self.post({"command": "close shutter"}).status_code, 202)

    def test_timeout_duplicate_reports_disconnect_and_reconnect_do_not_forge_confirmation(self):
        event_id = self.service.command("SHOP-01", {"command": "close shutter"})["command_event_id"]
        self.now += 10
        report = self.report(event_id)
        self.service.receive(report)
        self.assertEqual(self.state()["command"]["state"], "timed_out")
        self.now += 15
        self.service.receive(report)
        self.assertEqual(self.state()["observed"]["state"], "stale")
        self.transport.connected = False
        self.service.receive(self.report(event_id))
        self.transport.connected = True
        self.service.reconnected()
        self.assertEqual(self.state()["observed"]["state"], "stale")
        self.service.receive(self.report(event_id))
        self.assertEqual(self.state()["observed"]["state"], "fresh")
        self.assertEqual(self.state()["command"]["state"], "timed_out")
        restarted = ActuatorService(self.transport)
        self.assertEqual(restarted.actuators()["actuators"][0]["observed"]["state"], "unknown")

    def test_state_and_command_histories_are_bounded(self):
        for _ in range(self.service.COMMAND_HISTORY_LIMIT + 5):
            command = self.service.command("SHOP-01", {"command": "close shutter"})
            self.service.receive(self.report(command["command_event_id"]))
        self.assertEqual(len(self.service._commands), self.service.COMMAND_HISTORY_LIMIT)
        self.assertEqual(len(self.service._reports), self.service.REPORT_HISTORY_LIMIT)

    def test_transport_exception_does_not_expose_credentials_or_diagnostics(self):
        def fail(event):
            raise RuntimeError("private internals " + self.headers["Authorization"])
        self.transport.on_publish = fail
        response = self.post({"command": "close shutter"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private internals", response.text)
        self.assertNotIn(self.headers["Authorization"], response.text)

    def test_lifespan_and_openapi_auth_contract(self):
        with self.client:
            self.assertEqual(self.transport.starts, 1)
        self.assertEqual(self.transport.stops, 1)
        spec = self.client.get("/api/openapi.json").json()
        path = spec["paths"]["/api/v1/actuators/{device_id}/commands"]["post"]
        self.assertEqual(path["security"], [{"OperatorBearer": []}])
        self.assertEqual(spec["components"]["securitySchemes"]["OperatorBearer"]["scheme"], "bearer")


class ActuatorMqttTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock()
        self.connection.connected = Event()
        self.connection.connected.set()
        self.connection.client.subscribe.return_value = (0, 7)
        self.adapter = ActuatorMqtt(Mock(return_value=self.connection), run_id=RUN)
        self.status, self.reconnect = Mock(), Mock()
        self.adapter.start(self.status, self.reconnect)
        self.adapter._on_connect(self.connection.client)
        self.adapter._on_subscribe(self.connection.client, None, 7, [SimpleNamespace(is_failure=False)], None)
        self.reconnect.reset_mock()

    def test_publish_waits_for_state_subscription_ack_and_reconnect_requires_new_ack(self):
        self.adapter._on_connect(self.connection.client)
        event = {"run_id": RUN, "device_id": "SHOP-01"}
        self.assertFalse(self.adapter.connected)
        self.assertFalse(self.adapter.publish(event))
        self.adapter._on_subscribe(None, None, 7, [SimpleNamespace(is_failure=True)], None)
        self.assertFalse(self.adapter.connected)
        self.adapter._on_subscribe(None, None, 7, [SimpleNamespace(is_failure=False)], None)
        self.assertTrue(self.adapter.connected)
        self.adapter._on_disconnect(None, None, None, None, None)
        self.assertFalse(self.adapter.connected)
        self.adapter._on_connect(self.connection.client)
        self.assertFalse(self.adapter.connected)

    def test_scoped_subscriptions_callbacks_and_retained_messages(self):
        for _ in range(2):
            self.adapter._on_connect(self.connection.client)
        self.assertEqual(self.reconnect.call_count, 2)
        self.connection.client.subscribe.assert_called_with(f"128-354/s07/{RUN}/state/SHOP-01", qos=1)
        for topic, retained in [(f"128-354/s07/{RUN}/state/SHOP-01", True),
                                ("my-house/gw/out", False)]:
            self.adapter._on_message(None, SimpleNamespace(topic=topic, retain=retained, payload=b"{}"))
        self.status.assert_not_called()
        self.adapter._on_message(None, SimpleNamespace(topic=f"128-354/s07/{RUN}/state/SHOP-01", retain=False, payload=b"{}"))
        self.status.assert_called_once_with({})
        self.status.side_effect = RuntimeError("private internals")
        with self.assertLogs(level="WARNING") as logs:
            self.adapter._on_message(None, SimpleNamespace(topic=f"128-354/s07/{RUN}/state/SHOP-01", retain=False, payload=b"{}"))
        self.assertNotIn("private internals", str(logs.output))
        self.adapter.stop()
        self.connection.stop.assert_called_once()

    def test_publish_scope_puback_timeout_and_disconnect(self):
        result = self.connection.client.publish.return_value
        result.rc = 0
        result.is_published.return_value = True
        event = {"run_id": RUN, "device_id": "SHOP-01"}
        self.assertTrue(self.adapter.publish(event))
        self.connection.client.publish.assert_called_once_with(
            f"128-354/s07/{RUN}/command/SHOP-01", json.dumps(event), qos=1, retain=False)
        result.wait_for_publish.assert_called_once_with(timeout=2)
        result.is_published.return_value = False
        self.assertFalse(self.adapter.publish(event))
        result.rc = 4
        self.assertFalse(self.adapter.publish(event))
        self.connection.connected.clear()
        self.assertFalse(self.adapter.publish(event))
        self.assertFalse(self.adapter.publish({**event, "run_id": "other-run"}))


if __name__ == "__main__":
    unittest.main()
