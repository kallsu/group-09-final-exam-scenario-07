"""S07 command/state validation; errors never echo input."""
import re
from datetime import datetime, timezone
from app.entities.registration import RegistrationError

SAFE_ID = re.compile(r"[A-Za-z0-9-]{1,64}", re.ASCII)
COMMANDS = {
    "close shutter": ("camera shutter", "closed"),
    "show P-01": ("product display", "showing P-01"),
    "turn indicator on": ("shelf indicator", "on"),
    "show full": ("entrance display", "full"),
}


class ActuatorError(RegistrationError):
    pass


def safe_id(value):
    return type(value) is str and SAFE_ID.fullmatch(value) is not None


def command_request(device_id, payload):
    if device_id != "SHOP-01":
        raise ActuatorError(404, "unknown_device", "Unknown supported device_id.")
    if (type(payload) is not dict or "command" not in payload
            or set(payload) - {"command", "event_id"}
            or type(payload["command"]) is not str or payload["command"] not in COMMANDS):
        raise ActuatorError(400, "invalid_request", "Expected a supported SHOP-01 command and optional event_id.")
    if "event_id" in payload and not safe_id(payload["event_id"]):
        raise ActuatorError(400, "invalid_request", "event_id requires 1-64 letters, digits or dashes.")
    return payload["command"], payload.get("event_id")


def public_status(payload, run_id):
    expected = {"event_id", "run_id", "device_id", "timestamp", "actuator",
                "reported_state", "simulated_effect", "command_event_id"}
    if (type(payload) is not dict or set(payload) != expected
            or payload["run_id"] != run_id or payload["device_id"] != "SHOP-01"
            or not safe_id(payload["event_id"]) or not safe_id(payload["command_event_id"])
            or payload["event_id"] == payload["command_event_id"]
            or (payload["actuator"], payload["reported_state"]) not in COMMANDS.values()
            or type(payload["simulated_effect"]) is not str
            or not 1 <= len(payload["simulated_effect"]) <= 3000):
        raise ValueError("Invalid SHOP-01 state report")
    value = payload["timestamp"]
    try:
        if type(value) is int and value >= 0:
            datetime.fromtimestamp(value, timezone.utc)
        elif type(value) is str and "T" in value:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
                raise ValueError()
        else:
            raise ValueError()
    except (ValueError, OverflowError, OSError):
        raise ValueError("Invalid SHOP-01 state timestamp") from None
    return dict(payload)
