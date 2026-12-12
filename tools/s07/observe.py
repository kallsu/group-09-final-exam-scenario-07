"""Independent MQTT observer for one S07 run (D-504).

A separate client subscribes to the run's telemetry, command and state topics
and writes one JSON line per message to stdout. Progress goes to stderr, so
stdout can be saved as evidence. Feature-token values are always hidden.
"""
import json
import queue
import sys
import threading
import time
from datetime import datetime, timezone

from s07.cli import TOPIC, CliError, require_safe_id

CHANNELS = ("telemetry", "command", "state")
HIDDEN = "[token hidden]"


def hide_tokens(value):
    """Copy a payload with every token value replaced, at any depth.

    A token arrives as `feature_token`, or as the `value` of a reading whose
    `sensor_field` is `feature_token` (X05 and X01).
    """
    if isinstance(value, list):
        return [hide_tokens(item) for item in value]
    if not isinstance(value, dict):
        return value
    token_reading = value.get("sensor_field") == "feature_token"
    return {key: HIDDEN if key == "feature_token" or (token_reading and key == "value") else hide_tokens(item)
            for key, item in value.items()}


def record(message, observed_at):
    """Describe one message. Content that cannot be checked for tokens is not shown."""
    result = {"observed_at": observed_at.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
              "topic": message.topic, "event_id": None, "qos": message.qos,
              "retain": bool(message.retain), "payload": None}
    try:
        payload = json.loads(message.payload.decode("utf-8"))
    except (ValueError, RecursionError):
        return {**result, "error": f"not JSON UTF-8 ({len(message.payload)} bytes)"}
    if not isinstance(payload, dict):
        return {**result, "error": "not a JSON object"}
    return {**result, "event_id": payload.get("event_id"), "payload": hide_tokens(payload)}


def matches(item, event_id):
    """Keep one event, plus the state reports that quote it as their command."""
    return event_id is None or event_id in (item["event_id"], (item["payload"] or {}).get("command_event_id"))


def note(text):
    print(text, file=sys.stderr, flush=True)


def observe(run_id, host, port, seconds, count=None, event_id=None):
    """Print matching messages until the time or count is reached; return how many."""
    import paho.mqtt.client as mqtt

    require_safe_id(run_id, "run_id")
    topics = [(TOPIC.format(run_id=run_id, channel=channel, device_id="+"), 1) for channel in CHANNELS]
    inbox = queue.Queue()
    subscribed, dropped = threading.Event(), threading.Event()

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            inbox.put(CliError(f"broker refused the connection: {reason_code}"))
        else:
            client.subscribe(topics)  # also runs after a reconnect

    def on_subscribe(client, userdata, mid, reason_codes, properties):
        if any(code.is_failure for code in reason_codes):
            inbox.put(CliError("broker refused a subscription"))
        else:
            subscribed.set()
            note(f"observing run {run_id} on {host}:{port} for up to {seconds:g} s")

    def on_disconnect(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            return
        if subscribed.is_set():
            note("connection lost, reconnecting: messages may be missing")
        elif not dropped.is_set():
            dropped.set()
            note(f"{host}:{port} closed the connection, retrying")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"s07-{run_id}-observer")
    client.on_connect, client.on_subscribe, client.on_disconnect = on_connect, on_subscribe, on_disconnect
    client.on_message = lambda client, userdata, message: inbox.put(record(message, datetime.now(timezone.utc)))
    client.connect(host, port)
    deadline, total = time.monotonic() + seconds, 0
    try:
        client.loop_start()
        while count is None or total < count:
            try:
                item = inbox.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                break
            if isinstance(item, CliError):
                raise item
            if matches(item, event_id):
                print(json.dumps(item), flush=True)
                total += 1
            if time.monotonic() >= deadline:
                break
    except KeyboardInterrupt:
        pass
    finally:
        client.disconnect()
        client.loop_stop()
    if not subscribed.is_set():
        raise CliError(f"never connected to {host}:{port}, so nothing could be observed")
    return total
