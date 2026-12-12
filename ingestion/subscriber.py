import json
import logging
import os
from queue import Full
from uuid import UUID

import paho.mqtt.client as mqtt

from event_transformer import safe_id
from message_trace import MessageTrace


class Subscriber:
    """Accept telemetry from the configured S07 run and matching device."""

    def __init__(self, host, port, queue, store, transformer, index, subscribers):
        self.host, self.port, self.queue = host, port, queue
        self.store, self.transformer = store, transformer
        self.run_id = os.getenv("PUBLIC_MQTT_RUN_ID")
        if not safe_id(self.run_id):
            raise ValueError("PUBLIC_MQTT_RUN_ID requires 1-64 letters, digits or dashes")
        self.namespace = f"128-354/s07/{self.run_id}/telemetry"
        client_id = f"s07-{self.run_id}-ingestion-{index}"
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        topic = f"{self.namespace}/+"
        self.topic = f"$share/ingestion/{topic}" if subscribers > 1 else topic

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            logging.error("MQTT connection failed")
            return
        client.subscribe(self.topic, qos=1)
        logging.info("Subscribed to scoped S07 telemetry")

    def on_message(self, client, userdata, message):
        try:
            raw = json.loads(message.payload)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raw = None
        # Only safe identifiers enter logs/traces, even for rejected input.
        fields = raw if isinstance(raw, dict) else {}
        event_id, run_id, device_id = (
            fields.get(key) if safe_id(fields.get(key)) else None
            for key in ("event_id", "run_id", "device_id"))
        trace_id = None
        try:
            trace_id = UUID(str(fields.get("trace_id")))
        except (ValueError, TypeError):
            pass
        trace = MessageTrace(event_id, trace_id, device_id, run_id)
        trace.record(self.store, "mqtt_received", "succeeded")
        try:
            self.transformer.validate_envelope(raw)
            if run_id != self.run_id or message.topic != f"{self.namespace}/{device_id}":
                raise ValueError("Telemetry topic and payload scope must match")
            prepared = self.transformer.prepare(raw)
        except (ValueError, TypeError) as exc:
            trace.record(self.store, "message_rejected", "rejected", error=exc)
            return
        trace.record(self.store, "message_validated", "succeeded")
        if prepared is None:
            trace.record(self.store, "token_suppressed", "suppressed")
            return
        try:
            with trace.lock:
                trace.mark_enqueued()
                self.queue.put_nowait((prepared, trace))
                trace.record(self.store, "queue_enqueued", "succeeded")
        except Full:
            trace.record(self.store, "queue_enqueue_failed", "failed",
                         error=RuntimeError("Ingestion queue unavailable"))

    def run(self):
        self.client.connect_async(self.host, self.port, keepalive=60)
        self.client.loop_forever(retry_first_connection=True)
