"""W1 command, actuator and correlated state-report contracts."""

import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from configurations.constants import SHOP_DEVICE_ID, SHOP_PRIVATE_COMMAND_TOPIC, SHOP_PRIVATE_STATE_TOPIC
from devices.shop_actuator import ShopActuator
from gateway.gateway import Gateway


RUN = "s07-0123456789abcdef"


def msg(topic, payload, retain=False):
    return SimpleNamespace(topic=topic, payload=json.dumps(payload).encode(), retain=retain)


class ShopCommandRouteTests(unittest.TestCase):
    def setUp(self):
        self.connections = []

        def make_connection(*args, **kwargs):
            connection = Mock()
            connection.client.publish.return_value = SimpleNamespace(rc=0)
            self.connections.append(connection)
            return connection

        self.factory = patch("gateway.gateway.MqttConnection", side_effect=make_connection)
        self.factory.start()
        self.addCleanup(self.factory.stop)
        self.gateway = Gateway("gw", registration=Mock())
        self.private = self.gateway.private_mqtt.client
        self.public = self.gateway.public_mqtt.client

    def test_command_is_routed_privately_and_state_is_relayed_unchanged(self):
        command = {"event_id": "s07-command-01", "run_id": RUN, "device_id": SHOP_DEVICE_ID,
                   "timestamp": "2026-12-12T09:31:00Z", "command": "close shutter", "role": "operator"}
        with patch("gateway.gateway.PUBLIC_RUN_ID", RUN):
            self.gateway._on_public_connect(self.public)
            self.gateway._on_public_message(self.public, msg(f"128-354/s07/{RUN}/command/SHOP-01", command))
            self.private.publish.assert_called_once_with(
                SHOP_PRIVATE_COMMAND_TOPIC,
                json.dumps({"command_event_id": "s07-command-01", "command": "close shutter"}), qos=1,
            )
            state = {"event_id": "s07-state-01", "device_id": SHOP_DEVICE_ID,
                     "timestamp": "2026-12-12T09:31:01Z", "actuator": "camera shutter",
                     "reported_state": "closed", "simulated_effect": "subsequent synthetic facial token is not collected",
                     "command_event_id": "s07-command-01"}
            self.gateway._on_private_message(self.private, msg(SHOP_PRIVATE_STATE_TOPIC, state))
        topic, payload = self.public.publish.call_args.args
        self.assertEqual(topic, f"128-354/s07/{RUN}/state/SHOP-01")
        self.assertEqual(json.loads(payload), {**state, "run_id": RUN})

    def test_rejects_wrong_run_and_retained_commands(self):
        command = {"event_id": "s07-command-01", "run_id": "s07-ffffffffffffffff", "device_id": SHOP_DEVICE_ID,
                   "timestamp": "2026-12-12T09:31:00Z", "command": "close shutter", "role": "operator"}
        with patch("gateway.gateway.PUBLIC_RUN_ID", RUN):
            self.gateway._on_public_message(self.public, msg(f"128-354/s07/{RUN}/command/SHOP-01", command))
            self.gateway._on_public_message(self.public, msg(f"128-354/s07/{RUN}/command/SHOP-01", command, retain=True))
        self.private.publish.assert_not_called()

    def test_rejects_invalid_timestamp_and_unsafe_run_without_callback_errors(self):
        bad_time = {"event_id": "s07-command-01", "run_id": RUN, "device_id": SHOP_DEVICE_ID,
                    "timestamp": "yesterday", "command": "close shutter", "role": "operator"}
        with patch("gateway.gateway.PUBLIC_RUN_ID", RUN):
            self.gateway._on_public_message(self.public, msg(f"128-354/s07/{RUN}/command/SHOP-01", bad_time))
            with patch("gateway.gateway.PUBLIC_RUN_ID", "unsafe/run"):
                self.gateway._on_public_connect(self.public)
                self.gateway._on_public_message(self.public, msg("128-354/s07/unsafe/run/command/SHOP-01", bad_time))
        self.private.publish.assert_not_called()


class ShopActuatorTests(unittest.TestCase):
    def test_applies_command_and_publishes_fresh_correlated_state(self):
        connection = Mock()
        actuator = ShopActuator()
        actuator.mqtt = SimpleNamespace(client=connection)
        outcome = {"actuator": "camera shutter", "reported_state": "closed",
                   "simulated_effect": "subsequent synthetic facial token is not collected"}
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        with patch("devices.shop_actuator.urlopen", return_value=response) as open_url, \
                patch("devices.shop_actuator.json.load", return_value=outcome):
            actuator._on_message(None, msg(SHOP_PRIVATE_COMMAND_TOPIC,
                                             {"command_event_id": "s07-command-01", "command": "close shutter"}))
        open_url.assert_called_once()
        connection.publish.assert_called_once()
        topic, payload = connection.publish.call_args.args
        self.assertEqual(topic, SHOP_PRIVATE_STATE_TOPIC)
        report = json.loads(payload)
        self.assertEqual(report["command_event_id"], "s07-command-01")
        self.assertEqual(report["device_id"], SHOP_DEVICE_ID)
        self.assertEqual(report["reported_state"], "closed")
        self.assertTrue(report["event_id"])


if __name__ == "__main__":
    unittest.main()
