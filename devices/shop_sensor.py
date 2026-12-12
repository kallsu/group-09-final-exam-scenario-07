"""One SHOP-01 telemetry field published to the private MQTT broker."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from urllib.parse import quote
from urllib.request import urlopen
from uuid import uuid4

import paho.mqtt.client as mqtt

from configurations.constants import (
    SHOP_DEVICE_ID,
    SHOP_PRIVATE_TELEMETRY_TOPIC,
    S07_SENSOR_INTERVALS,
    S07_SENSOR_UNITS,
)
from devices.sensor import Sensor


class ShopSensor(Sensor):
    """Publish one typed SHOP-01 field with a source UUID and UTC timestamp."""

    def __init__(self, sensor_field: str) -> None:
        if sensor_field not in S07_SENSOR_UNITS:
            raise ValueError("Unknown SHOP-01 sensor field")
        self.device_id = SHOP_DEVICE_ID
        self.sensor_field = sensor_field
        self.metric = sensor_field
        self.unit = S07_SENSOR_UNITS[sensor_field]
        self.interval_seconds = S07_SENSOR_INTERVALS[sensor_field]
        super().__init__(f"{SHOP_DEVICE_ID}-{sensor_field}")

    @property
    def topic(self) -> str:
        return SHOP_PRIVATE_TELEMETRY_TOPIC

    def get_data(self) -> dict:
        """Fetch this field from the internal shop simulation."""

        base = os.environ.get("ENVIRONMENT_URL", "http://localhost:8081").rstrip("/")
        url = f"{base}/shop/telemetry/{quote(self.sensor_field, safe='')}"
        with urlopen(url, timeout=3) as response:
            return json.load(response)

    def get_message(self) -> dict:
        reading = self.get_data()
        if self.sensor_field == "feature_token" and reading.get("collection_allowed") is False:
            return {"collection_allowed": False}
        message = {
            "event_id": str(uuid4()),
            "device_id": self.device_id,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "sensor_field": self.sensor_field,
            "value": reading["value"],
            "unit": reading["unit"],
        }
        if self.sensor_field == "feature_token":
            message["collection_allowed"] = reading["collection_allowed"]
        return message

    def publish_reading(self) -> dict | None:
        """Publish the message without logging or rewriting its source ID."""

        if not self.connection.connected.is_set():
            return None
        message = self.get_message()
        if self.sensor_field == "feature_token" and message.get("collection_allowed") is not True:
            return None
        result = self.mqtt_client.publish(self.topic, json.dumps(message), qos=1)
        return message if result.rc == mqtt.MQTT_ERR_SUCCESS else None
