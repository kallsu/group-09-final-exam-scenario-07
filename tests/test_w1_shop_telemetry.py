"""W1 contracts for SHOP-01 telemetry and the private-to-public relay."""

import json
from datetime import datetime
from http.server import ThreadingHTTPServer
from io import BytesIO
from threading import Event, Thread
from types import SimpleNamespace
from urllib.request import urlopen
import unittest
from unittest.mock import Mock, patch

from configurations.constants import (
    SHOP_DEVICE_ID,
    SHOP_PRIVATE_TELEMETRY_TOPIC,
    s07_telemetry_topic,
)
from devices.shop_sensor import ShopSensor
from environment.environment import Environment
from environment.main import make_handler
from environment.shop import ShopEnvironment
from gateway.gateway import Gateway
from sensors.main import create_sensors


def mqtt_message(topic, payload, *, retain=False):
    return SimpleNamespace(topic=topic, payload=json.dumps(payload).encode("utf-8"), retain=retain)


class ShopEnvironmentTests(unittest.TestCase):
    def test_only_shop_sensors_start(self):
        sensors = create_sensors()
        self.assertEqual([sensor.sensor_field for sensor in sensors],
                         ["feature_token", "product_code", "shelf_weight", "customer_count"])

    def test_shop_fields_have_typed_synthetic_values(self):
        shop = ShopEnvironment()

        self.assertEqual(shop.get_telemetry("feature_token"), {
            "value": "synthetic-token-A", "unit": "token", "collection_allowed": True,
        })
        self.assertEqual(shop.get_telemetry("product_code"), {"value": "P-01", "unit": "code"})
        self.assertEqual(shop.get_telemetry("shelf_weight"), {"value": 450, "unit": "g"})
        self.assertEqual(shop.get_telemetry("customer_count"), {"value": 9, "unit": "persons"})

    def test_close_shutter_prevents_subsequent_token_collection(self):
        shop = ShopEnvironment()
        report = shop.apply_command("close shutter")
        self.assertEqual(report["reported_state"], "closed")
        suppressed = shop.get_telemetry("feature_token")
        self.assertFalse(suppressed["collection_allowed"])
        self.assertNotIn("value", suppressed)
        with self.assertRaises(ValueError):
            shop.apply_command("invalid")

    def test_shop_actuators_apply_each_expected_simulated_effect(self):
        shop = ShopEnvironment()
        expected = {
            "show P-01": ("product display", "showing P-01"),
            "turn indicator on": ("shelf indicator", "on"),
            "show full": ("entrance display", "full"),
        }
        for command, state in expected.items():
            outcome = shop.apply_command(command)
            self.assertEqual((outcome["actuator"], outcome["reported_state"]), state)
        self.assertFalse(shop.admit_customer())

    def test_http_route_serves_s07_reading_without_changing_legacy_health_route(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Environment(), ShopEnvironment()))
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/shop/telemetry/customer_count", timeout=2) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response), {"value": 9, "unit": "persons"})
            with urlopen(f"http://127.0.0.1:{server.server_port}/devices/t1/telemetry", timeout=2) as response:
                self.assertEqual(response.status, 200)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)


class ShopSensorTests(unittest.TestCase):
    def test_sensor_message_has_source_uuid_utc_timestamp_and_no_run_id(self):
        connection = SimpleNamespace(client=Mock(), connected=Event())
        with patch("devices.sensor.MqttConnection", return_value=connection):
            sensor = ShopSensor("feature_token")

        with patch("devices.shop_sensor.urlopen") as open_url:
            response = Mock()
            response.__enter__ = Mock(return_value=BytesIO(
                b'{"value":"synthetic-token-A","unit":"token","collection_allowed":true}'
            ))
            response.__exit__ = Mock(return_value=False)
            open_url.return_value = response
            message = sensor.get_message()

        self.assertEqual(sensor.topic, SHOP_PRIVATE_TELEMETRY_TOPIC)
        self.assertEqual(message["device_id"], SHOP_DEVICE_ID)
        self.assertEqual(message["sensor_field"], "feature_token")
        self.assertEqual(message["value"], "synthetic-token-A")
        self.assertEqual(message["unit"], "token")
        self.assertIs(message["collection_allowed"], True)
        self.assertNotIn("run_id", message)
        self.assertEqual(len(message["event_id"]), 36)
        self.assertEqual(datetime.fromisoformat(message["timestamp"].replace("Z", "+00:00")).utcoffset().total_seconds(), 0)
        self.assertEqual(sensor.interval_seconds, 30)
        open_url.assert_called_once()

    def test_closed_shutter_suppresses_token_before_mqtt_publish(self):
        connection = SimpleNamespace(client=Mock(), connected=Event())
        connection.connected.set()
        with patch("devices.sensor.MqttConnection", return_value=connection):
            sensor = ShopSensor("feature_token")
        with patch("devices.shop_sensor.urlopen") as open_url:
            response = Mock()
            response.__enter__ = Mock(return_value=BytesIO(
                b'{"unit":"token","collection_allowed":false}'
            ))
            response.__exit__ = Mock(return_value=False)
            open_url.return_value = response
            self.assertIsNone(sensor.publish_reading())
        connection.client.publish.assert_not_called()


class ShopGatewayTests(unittest.TestCase):
    def setUp(self):
        def make_connection(*args, **kwargs):
            connection = Mock()
            connection.client.publish.return_value = SimpleNamespace(rc=0)
            return connection

        self.factory = patch("gateway.gateway.MqttConnection", side_effect=make_connection)
        self.factory.start()
        self.addCleanup(self.factory.stop)
        self.registration = Mock()
        self.gateway = Gateway("gw", registration=self.registration)
        self.private = self.gateway.private_mqtt.client
        self.public = self.gateway.public_mqtt.client
        self.run_id = "s07-0123456789abcdef"
        self.event = {
            "event_id": "3f2b8c1e-6d4a-4b7e-9a51-2c8e0d7f1a44",
            "device_id": SHOP_DEVICE_ID,
            "timestamp": "2026-12-12T09:30:00Z",
            "sensor_field": "shelf_weight",
            "value": 450,
            "unit": "g",
        }

    def test_invalid_sensor_payload_never_logs_feature_token(self):
        self.registration.admits.return_value = True
        bad = {"event_id": "s07-rule-05", "feature_token": "synthetic-token-A", "value": "bad"}
        with self.assertLogs("gateway.gateway", level="WARNING") as logs:
            self.gateway._on_private_message(self.private, mqtt_message("my-house/gw/temp-1/temperature", bad))
        self.assertNotIn("synthetic-token-A", "\n".join(logs.output))
        self.public.publish.assert_not_called()

    def test_subscribes_to_shop_route_and_relays_same_event_id(self):
        self.gateway._on_private_connect(self.private)
        topics = {call.args[0] for call in self.private.subscribe.call_args_list}
        self.assertIn(SHOP_PRIVATE_TELEMETRY_TOPIC, topics)

        with patch("gateway.gateway.PUBLIC_RUN_ID", self.run_id):
            self.gateway._on_private_message(self.private, mqtt_message(SHOP_PRIVATE_TELEMETRY_TOPIC, self.event))

        self.registration.admits.assert_not_called()
        self.public.publish.assert_called_once()
        topic, body = self.public.publish.call_args.args
        self.assertEqual(topic, s07_telemetry_topic(self.run_id))
        self.assertEqual(self.public.publish.call_args.kwargs, {"qos": 1})
        self.assertEqual(json.loads(body), {
            **self.event,
            "run_id": self.run_id,
        })

    def test_custom_safe_run_ids_are_supported_and_unsafe_ones_fail_closed(self):
        for run_id in ("synthetic-run-01", "s07-" + "a" * 32):
            with self.subTest(run_id=run_id), patch("gateway.gateway.PUBLIC_RUN_ID", run_id):
                self.gateway._handle_shop_telemetry(json.dumps(self.event).encode())
                self.assertEqual(self.public.publish.call_args.args[0], s07_telemetry_topic(run_id))
                self.public.publish.reset_mock()
        with patch("gateway.gateway.PUBLIC_RUN_ID", "unsafe/run"):
            self.gateway._handle_shop_telemetry(json.dumps(self.event).encode())
        self.public.publish.assert_not_called()

    def test_finite_fractional_customer_count_matches_ingestion_contract(self):
        event = {**self.event, "sensor_field": "customer_count", "value": 9.5, "unit": "persons"}
        self.assertTrue(self.gateway._valid_shop_telemetry(event))
        self.assertTrue(self.gateway._valid_shop_telemetry({**event, "value": -0.5}))
        self.assertFalse(self.gateway._valid_shop_telemetry({**event, "value": float("inf")}))

    def test_invalid_token_metadata_does_not_log_token_value(self):
        token = {
            "event_id": "s07-token-suppressed-01",
            "device_id": SHOP_DEVICE_ID,
            "timestamp": "2026-12-12T09:30:00Z",
            "sensor_field": "feature_token",
            "value": "private-synthetic-token",
            "unit": "token",
            "collection_allowed": False,
        }
        with self.assertLogs("gateway.gateway", level="WARNING") as captured:
            self.gateway._on_private_message(self.private, mqtt_message(SHOP_PRIVATE_TELEMETRY_TOPIC, token))

        self.public.publish.assert_not_called()
        self.assertNotIn("private-synthetic-token", "\n".join(captured.output))


if __name__ == "__main__":
    unittest.main()
