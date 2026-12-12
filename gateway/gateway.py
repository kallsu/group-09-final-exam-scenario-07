"""Gateway bridge between device topics and the application topics."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import uuid
from datetime import datetime

import paho.mqtt.client as mqtt

from configurations.constants import (
    APPLICATION_IN,
    APPLICATION_OUT,
    PUBLIC_RUN_ID,
    SHOP_DEVICE_ID,
    SHOP_PRIVATE_TELEMETRY_TOPIC,
    SHOP_PRIVATE_COMMAND_TOPIC,
    SHOP_PRIVATE_STATE_TOPIC,
    S07_SENSOR_UNITS,
    TOPIC_ROOT,
    s07_telemetry_topic,
    s07_command_topic,
    s07_state_topic,
)
from configurations.device_registry import ACTUATOR_IDS, SENSOR_METRICS, parse_application_command, parse_actuator_status, sensor_matches
from mqtt_connection import MqttConnection
from registration_client import RegistrationClient

logger = logging.getLogger(__name__)


class Gateway:
    """Check device messages and relay them between devices and Application."""

    def __init__(self, id: str, registration=None) -> None:
        self.id = id
        self.registration = registration if registration is not None else RegistrationClient()
        self.statuses: dict[str, bool] = {}
        self.private_mqtt = MqttConnection(
            f"{id}-private", self._on_private_connect, self._on_private_message,
            host=os.getenv("PRIVATE_MQTT_HOST", "localhost"),
            port=int(os.getenv("PRIVATE_MQTT_PORT", "1883")),
        )
        self.public_mqtt = MqttConnection(
            f"{PUBLIC_RUN_ID}-{id}-public" if PUBLIC_RUN_ID else f"{id}-public", self._on_public_connect, self._on_public_message,
            host=os.getenv("PUBLIC_MQTT_HOST", "public-broker"),
            port=int(os.getenv("PUBLIC_MQTT_PORT", "1883")),
        )

    def start(self) -> None:
        self.registration.start()
        self.public_mqtt.start()
        self.private_mqtt.start()

    def stop(self) -> None:
        self.registration.stop()
        self.private_mqtt.stop()
        self.public_mqtt.stop()

    def _on_private_connect(self, client: mqtt.Client) -> None:
        # + is MQTT's wildcard for exactly one topic level (here, a device ID).
        # These subscriptions receive every configured metric route; the
        # registry check below still rejects unknown IDs or wrong metrics.
        for metric in SENSOR_METRICS:
            client.subscribe(f"{TOPIC_ROOT}/+/{metric}", qos=1)

        client.subscribe(f"{TOPIC_ROOT}/+/status", qos=1)
        client.subscribe(SHOP_PRIVATE_TELEMETRY_TOPIC, qos=1)
        client.subscribe(SHOP_PRIVATE_STATE_TOPIC, qos=1)

    def _on_public_connect(self, client: mqtt.Client) -> None:
        client.subscribe(APPLICATION_IN, qos=1)
        if PUBLIC_RUN_ID:
            try:
                client.subscribe(s07_command_topic(PUBLIC_RUN_ID), qos=1)
            except ValueError:
                logger.error("SHOP-01 command subscription skipped: unsafe run ID")

    def _send(self, data: dict) -> None:
        # All application-facing events share the /out topic as JSON text.
        # Paho's in-flight QoS 1 retry keeps this serialised envelope and ID.
        result = self.public_mqtt.client.publish(APPLICATION_OUT, json.dumps(data), qos=1)
        if data.get("type") == "telemetry":
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info("Queued telemetry publication event_id=%s device_id=%s", data["event_id"], data["device_id"])
            else:
                logger.error("Telemetry publication failed event_id=%s rc=%s", data["event_id"], result.rc)

    def _on_public_message(self, client: mqtt.Client, message: mqtt.MQTTMessage) -> None:
        # Public clients can request commands, but cannot supply sensor readings.
        try:
            command_topic = s07_command_topic(PUBLIC_RUN_ID) if PUBLIC_RUN_ID else None
        except ValueError:
            command_topic = None
        if command_topic and message.topic == command_topic:
            if not getattr(message, "retain", False):
                self._handle_shop_command(message.payload)
            return
        if message.topic == APPLICATION_IN and not getattr(message, "retain", False):
            self._handle_command(message.payload)

    def _on_private_message(self, client: mqtt.Client, message: mqtt.MQTTMessage) -> None:
        # A device route has four parts: my-house / gw / device ID / metric.
        parts = message.topic.split("/")
        if len(parts) != 4 or parts[:2] != ["my-house", "gw"]:
            return
        device_id, metric = parts[2:]

        if device_id == SHOP_DEVICE_ID and metric == "telemetry":
            if getattr(message, "retain", False):
                return
            self._handle_shop_telemetry(message.payload)
            return

        if device_id == SHOP_DEVICE_ID and metric == "state":
            if not getattr(message, "retain", False):
                self._handle_shop_state(message.payload)
            return

        if not self.registration.admits(device_id):
            return

        try:
            payload = json.loads(message.payload)

        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Invalid JSON on %s", message.topic)
            return

        if metric in SENSOR_METRICS:
            # Forward only readings that match a configured sensor and metric.
            if not self._valid_sensor_message(device_id, metric, payload):
                # Never log the payload: it may carry a feature token.
                logger.warning("Invalid sensor data on %s", message.topic)
                return

            event = {
                "type": "telemetry",
                "event_id": str(uuid.uuid4()),
                "device_id": device_id,
                "metric": metric,
                "value": payload["value"],
                "timestamp": payload["timestamp"]}

            if metric == "temperature":
                event["unit"] = payload["unit"]

            self._send(event)

        elif metric == "status" and device_id in ACTUATOR_IDS:
            if getattr(message, "retain", False):
                return
            try:
                status = parse_actuator_status(payload)
            except ValueError:
                return
            # Status is the actuator's reported value, not proof that a prior
            # command was delivered just because the Gateway published it.
            self.statuses[device_id] = status["value"]
            self._send({"type": "status", "device_id": device_id, **status})
            # retain=True asks the broker to store the latest snapshot so a
            # newly connected Application can receive it after subscribing.
            self.public_mqtt.client.publish(
                APPLICATION_OUT,
                json.dumps({"type": "status_snapshot", "values": self.statuses}),
                qos=1,
                retain=True,
            )

    def _handle_shop_telemetry(self, payload_bytes: bytes) -> None:
        """Validate and relay one SHOP-01 message without replacing its ID."""

        try:
            payload = json.loads(payload_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Invalid SHOP-01 telemetry JSON")
            return

        if not self._valid_shop_telemetry(payload):
            logger.warning("Invalid SHOP-01 telemetry envelope")
            return

        if not PUBLIC_RUN_ID:
            logger.error("SHOP-01 telemetry not forwarded: missing run ID event_id=%s", payload["event_id"])
            return

        event = {
            "event_id": payload["event_id"],
            "run_id": PUBLIC_RUN_ID,
            "device_id": SHOP_DEVICE_ID,
            "timestamp": payload["timestamp"],
            "sensor_field": payload["sensor_field"],
            "value": payload["value"],
            "unit": payload["unit"],
        }
        if "collection_allowed" in payload:
            event["collection_allowed"] = payload["collection_allowed"]

        try:
            topic = s07_telemetry_topic(PUBLIC_RUN_ID, SHOP_DEVICE_ID)
        except ValueError:
            logger.error("SHOP-01 telemetry not forwarded: unsafe run ID event_id=%s", payload["event_id"])
            return
        result = self.public_mqtt.client.publish(topic, json.dumps(event), qos=1)
        if result.rc == mqtt.MQTT_ERR_SUCCESS:
            logger.info("Relayed SHOP-01 telemetry event_id=%s sensor_field=%s",
                        event["event_id"], event["sensor_field"])
        else:
            logger.error("SHOP-01 telemetry publication failed event_id=%s rc=%s",
                         event["event_id"], result.rc)

    def _handle_shop_command(self, payload_bytes: bytes) -> None:
        """Validate the public S07 command envelope and relay it privately."""
        try:
            payload = json.loads(payload_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Invalid SHOP-01 command JSON")
            return
        expected = {"event_id", "run_id", "device_id", "timestamp", "command", "role"}
        if (type(payload) is not dict or set(payload) != expected
                or payload.get("run_id") != PUBLIC_RUN_ID
                or payload.get("device_id") != SHOP_DEVICE_ID
                or payload.get("role") != "operator"
                or type(payload.get("event_id")) is not str
                or re.fullmatch(r"[A-Za-z0-9-]{1,64}", payload["event_id"]) is None
                or not self._valid_s07_timestamp(payload.get("timestamp"))
                or type(payload.get("command")) is not str
                or payload["command"] not in {"close shutter", "show P-01", "turn indicator on", "show full"}):
            logger.warning("Invalid SHOP-01 command envelope")
            return
        result = self.private_mqtt.client.publish(
            SHOP_PRIVATE_COMMAND_TOPIC,
            json.dumps({"command_event_id": payload["event_id"], "command": payload["command"]}),
            qos=1,
        )
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            logger.error("SHOP-01 command relay failed event_id=%s rc=%s", payload["event_id"], result.rc)

    def _handle_shop_state(self, payload_bytes: bytes) -> None:
        """Relay a correlated device report without replacing either ID."""
        try:
            payload = json.loads(payload_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Invalid SHOP-01 state JSON")
            return
        expected = {"event_id", "device_id", "timestamp", "actuator", "reported_state",
                    "simulated_effect", "command_event_id"}
        if (type(payload) is not dict or set(payload) != expected
                or payload.get("device_id") != SHOP_DEVICE_ID
                or type(payload.get("event_id")) is not str
                or re.fullmatch(r"[A-Za-z0-9-]{1,64}", payload["event_id"]) is None
                or type(payload.get("command_event_id")) is not str
                or re.fullmatch(r"[A-Za-z0-9-]{1,64}", payload["command_event_id"]) is None
                or not self._valid_s07_timestamp(payload.get("timestamp"))
                or not all(type(payload.get(key)) is str and payload[key]
                           for key in ("actuator", "reported_state", "simulated_effect"))):
            logger.warning("Invalid SHOP-01 state envelope")
            return
        if not PUBLIC_RUN_ID:
            return
        event = {**payload, "run_id": PUBLIC_RUN_ID}
        try:
            topic = s07_state_topic(PUBLIC_RUN_ID)
        except ValueError:
            logger.error("SHOP-01 state not forwarded: unsafe run ID event_id=%s", event["event_id"])
            return
        result = self.public_mqtt.client.publish(topic, json.dumps(event), qos=1)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            logger.error("SHOP-01 state publication failed event_id=%s rc=%s", event["event_id"], result.rc)

    @staticmethod
    def _valid_shop_telemetry(payload: object) -> bool:
        """Enforce the S07 field types and keep token values out of logs."""

        if not isinstance(payload, dict):
            return False
        sensor_field = payload.get("sensor_field")
        if type(sensor_field) is not str or sensor_field not in S07_SENSOR_UNITS:
            return False

        expected = {"event_id", "device_id", "timestamp", "sensor_field", "value", "unit"}
        if sensor_field == "feature_token":
            expected.add("collection_allowed")
        if set(payload) != expected or payload.get("device_id") != SHOP_DEVICE_ID:
            return False
        if payload.get("unit") != S07_SENSOR_UNITS[sensor_field]:
            return False

        event_id = payload.get("event_id")
        if not isinstance(event_id, str) or re.fullmatch(r"[A-Za-z0-9-]{1,64}", event_id) is None:
            return False

        timestamp = payload.get("timestamp")
        if not isinstance(timestamp, str) or not timestamp.endswith(("Z", "+00:00")):
            return False
        try:
            parsed = datetime.fromisoformat(timestamp[:-1] + "+00:00" if timestamp.endswith("Z") else timestamp)
        except ValueError:
            return False
        if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
            return False

        value = payload.get("value")
        if sensor_field == "feature_token":
            return type(payload.get("collection_allowed")) is bool and payload["collection_allowed"] and type(value) is str and bool(value)
        if sensor_field == "product_code":
            return type(value) is str and bool(value.strip())
        if sensor_field == "shelf_weight":
            return type(value) is int or (type(value) is float and math.isfinite(value))
        return type(value) in (int, float) and (type(value) is int or math.isfinite(value))

    @staticmethod
    def _valid_s07_timestamp(value: object) -> bool:
        if type(value) is not str or not value.endswith(("Z", "+00:00")):
            return False
        try:
            parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        except ValueError:
            return False
        return parsed.utcoffset() is not None and parsed.utcoffset().total_seconds() == 0

    @staticmethod
    def _valid_sensor_message(device_id: str, metric: str, payload: object) -> bool:
        """Check the topic, sensor ID, required fields, and value range."""

        # @staticmethod means this check needs no Gateway instance (self).
        if not sensor_matches(device_id, metric):
            return False

        if not isinstance(payload, dict) or payload.get("sensor_id") != device_id:
            return False

        expected_keys = {"sensor_id", "value", "timestamp"}

        if metric == "temperature":
            expected_keys.add("unit")
            if payload.get("unit") != "C":
                return False

        # Exact keys and types reject extra fields and JSON booleans where an
        # integer timestamp or PM2.5 reading is expected.
        if set(payload) != expected_keys or type(payload["timestamp"]) is not int or payload["timestamp"] < 0:
            return False

        value = payload["value"]

        if metric in ("smoke", "leak"):
            return type(value) is bool

        if metric == "temperature":
            return type(value) in (int, float) and 18 <= value <= 50

        return type(value) is int and 0 <= value <= 100

    def _handle_command(self, payload: bytes) -> None:
        """Validate an app command and send it to the chosen actuator."""

        # A direct MQTT publisher can bypass the HTTP Application, so the
        # Gateway performs its own registry validation here.
        try:
            data = json.loads(payload)
            device_id, command_name, value = parse_application_command(data)

        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
            self._send({"type": "error", "message": str(exc)})
            return

        correlation = {"command_id": data["command_id"]} if "command_id" in data else {}
        if not self.registration.admits(device_id):
            self._send({"type": "error", "device_id": device_id,
                        "message": "Device registration is unavailable", **correlation})
            return

        topic = f"{TOPIC_ROOT}/{device_id}/command"

        # The actuator ID is in the topic, so only command and value are in
        # the payload sent to that actuator.
        result = self.private_mqtt.client.publish(
            topic, json.dumps({"command": command_name, "value": value, **correlation}), qos=1
        )

        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            self._send({"type": "error", "message": f"Could not publish command to {device_id}", **correlation})
            return

        # This event confirms publication by the Gateway, not actuator action.
        # A later status event reports the actuator's actual state.
        self._send({"type": "command_sent", "device_id": device_id,
                    "command": command_name, "value": value, **correlation})
        logger.info("Sent command %s %s=%s", device_id, command_name, value)
