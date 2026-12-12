"""Scoped S07 public MQTT adapter; never logs credentials or raw messages."""
import json
import logging
import os
from threading import Event
import paho.mqtt.client as mqtt
from configurations.constants import s07_command_topic, s07_state_topic
from mqtt_connection import MqttConnection
from app.entities.actuator import safe_id


class ActuatorMqtt:
    def __init__(self, connection_factory=MqttConnection, run_id=None):
        self.run_id = run_id if run_id is not None else os.getenv("PUBLIC_MQTT_RUN_ID")
        self._status = lambda payload: None
        self._reconnect = lambda: None
        self._state_ready = Event()
        self._subscription_mid = None
        client_id = f"s07-{self.run_id}-backend" if safe_id(self.run_id) else "s07-unconfigured-backend"
        self.connection = connection_factory(client_id, self._on_connect, self._on_message,
            host=os.getenv("PUBLIC_MQTT_HOST", "public-broker"),
            port=int(os.getenv("PUBLIC_MQTT_PORT", "1883")))
        self.connection.client.on_subscribe = self._on_subscribe
        self._disconnect_callback = self.connection.client.on_disconnect
        self.connection.client.on_disconnect = self._on_disconnect

    @property
    def connected(self):
        return safe_id(self.run_id) and self.connection.connected.is_set() and self._state_ready.is_set()

    def start(self, on_status, on_reconnect):
        self._status, self._reconnect = on_status, on_reconnect
        self.connection.start()

    def stop(self):
        self.connection.stop()

    def _on_connect(self, client):
        self._state_ready.clear()
        self._subscription_mid = None
        if not safe_id(self.run_id):
            logging.error("Command transport unavailable: run ID is not configured")
            return
        self._reconnect()
        result, mid = client.subscribe(s07_state_topic(self.run_id), qos=1)
        if result == mqtt.MQTT_ERR_SUCCESS:
            self._subscription_mid = mid

    def _on_subscribe(self, client, userdata, mid, reason_codes, properties):
        if (mid == self._subscription_mid and reason_codes
                and not any(getattr(code, "is_failure", True) for code in reason_codes)):
            self._state_ready.set()

    def _on_disconnect(self, *args):
        self._state_ready.clear()
        self._subscription_mid = None
        if self._disconnect_callback is not None:
            self._disconnect_callback(*args)

    def _on_message(self, client, message):
        if (not safe_id(self.run_id) or message.topic != s07_state_topic(self.run_id)
                or getattr(message, "retain", False)):
            return
        try:
            payload = json.loads(message.payload)
            self._status(payload)
        except Exception:
            # Network callbacks must survive invalid input and dependency errors.
            logging.warning("Discarded invalid or unavailable SHOP-01 state report")

    def publish(self, payload, timeout=2):
        if (not self.connected or payload.get("run_id") != self.run_id
                or payload.get("device_id") != "SHOP-01"):
            return False
        try:
            result = self.connection.client.publish(s07_command_topic(self.run_id),
                                                    json.dumps(payload), qos=1, retain=False)
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                return False
            result.wait_for_publish(timeout=timeout)
            return result.is_published()
        except (RuntimeError, ValueError, OSError):
            return False
