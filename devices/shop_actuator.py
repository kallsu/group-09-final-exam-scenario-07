"""SHOP-01 command receiver with separate, correlated state reports."""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from uuid import uuid4

from configurations.constants import SHOP_DEVICE_ID, SHOP_PRIVATE_COMMAND_TOPIC, SHOP_PRIVATE_STATE_TOPIC
from mqtt_connection import MqttConnection

logger = logging.getLogger(__name__)
_COMMANDS = {"close shutter", "show P-01", "turn indicator on", "show full"}


class ShopActuator:
    """Apply the four simulated SHOP-01 commands and report their outcome."""

    def __init__(self) -> None:
        self.id = SHOP_DEVICE_ID
        self.mqtt = MqttConnection(
            f"{SHOP_DEVICE_ID}-actuators", self._on_connect, self._on_message,
            host=os.getenv("PRIVATE_MQTT_HOST", os.getenv("MQTT_HOST", "localhost")),
            port=int(os.getenv("PRIVATE_MQTT_PORT", os.getenv("MQTT_PORT", "1883"))),
        )

    def start(self) -> None:
        self.mqtt.start()

    def stop(self) -> None:
        self.mqtt.stop()

    @staticmethod
    def _on_connect(client) -> None:
        client.subscribe(SHOP_PRIVATE_COMMAND_TOPIC, qos=1)

    def _on_message(self, client, message) -> None:
        if message.topic != SHOP_PRIVATE_COMMAND_TOPIC or getattr(message, "retain", False):
            return
        try:
            command = json.loads(message.payload)
            if (type(command) is not dict or set(command) != {"command_event_id", "command"}
                    or type(command["command_event_id"]) is not str
                    or re.fullmatch(r"[A-Za-z0-9-]{1,64}", command["command_event_id"]) is None
                    or type(command["command"]) is not str or command["command"] not in _COMMANDS):
                return
            request = Request(
                os.getenv("ENVIRONMENT_URL", "http://environment:8081").rstrip("/") + "/shop/command",
                data=json.dumps({"command": command["command"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"}, method="POST",
            )
            with urlopen(request, timeout=3) as response:
                outcome = json.load(response)
            report = {
                "event_id": str(uuid4()), "device_id": SHOP_DEVICE_ID,
                "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                **outcome, "command_event_id": command["command_event_id"],
            }
            self.mqtt.client.publish(SHOP_PRIVATE_STATE_TOPIC, json.dumps(report), qos=1)
        except (ValueError, KeyError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("SHOP-01 command could not be applied: %s", type(exc).__name__)
