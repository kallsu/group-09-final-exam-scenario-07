import math
import re
from datetime import datetime, timezone
from decimal import Decimal

from telemetry_event import TelemetryEvent


SAFE_ID = re.compile(r"[A-Za-z0-9-]{1,64}", re.ASCII)
# Preserve fixture context, but never persist arbitrary extra fields/tokens.
TELEMETRY_FIELDS = frozenset({"event_id", "run_id", "device_id", "timestamp",
                            "sensor_type", "sensor_field", "value", "unit",
                            "command", "collection_allowed", "role"})


def safe_id(value):
    return isinstance(value, str) and SAFE_ID.fullmatch(value) is not None


class EventTransformer:
    """Validate telemetry and process product codes and shelf weights."""

    def timestamp(self, value):
        try:
            if type(value) is int and value >= 0:
                return datetime.fromtimestamp(value, timezone.utc)
            if isinstance(value, str) and "T" in value:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if parsed.tzinfo is not None and parsed.utcoffset().total_seconds() == 0:
                    return parsed.astimezone(timezone.utc)
        except (ValueError, OverflowError, OSError):
            pass
        raise ValueError("timestamp requires ISO-8601 UTC or a non-negative Unix integer")

    def validate(self, raw):
        """Validate before raw acceptance; errors never echo payload values."""
        if not isinstance(raw, dict):
            raise ValueError("Expected a telemetry object")
        for field in ("event_id", "run_id", "device_id"):
            if not safe_id(raw.get(field)):
                raise ValueError(f"{field} requires 1-64 letters, digits or dashes")
        self.timestamp(raw.get("timestamp"))
        field, value = raw.get("sensor_field"), raw.get("value")
        if field == "product_code":
            if not isinstance(value, str) or not value.strip():
                raise ValueError("product_code requires a non-empty string")
        elif field in ("shelf_weight", "customer_count"):
            # JSON Booleans are Python ints' subclasses: use exact types.
            # Integers are finite without conversion (large ints can overflow float()).
            if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
                raise ValueError(f"{field} requires a finite number")
        else:
            raise ValueError("sensor_field is not supported")
        if not isinstance(raw.get("unit"), str) or not raw["unit"].strip():
            raise ValueError("unit requires a non-empty string")
        if "collection_allowed" in raw and type(raw["collection_allowed"]) is not bool:
            raise ValueError("collection_allowed requires a Boolean")

    def transform(self, raw):
        self.validate(raw)
        field = raw["sensor_field"]
        if field == "customer_count":
            raise ValueError("Numeric processing awaits W3 rule integration")
        numeric_value = None
        string_value = None
        low_stock = None
        status = "accepted"
        if field == "shelf_weight":
            value = raw["value"]
            numeric_value = Decimal(value) if type(value) is int else Decimal(str(value))
            low_stock = numeric_value < 500
            status = "low_stock" if low_stock else "normal"
        else:
            string_value = raw["value"]
        sanitized = {key: value for key, value in raw.items() if key in TELEMETRY_FIELDS}
        return TelemetryEvent(event_id=raw["event_id"], run_id=raw["run_id"],
                              device_id=raw["device_id"], sensor_field=field,
                              observed_at=self.timestamp(raw["timestamp"]),
                              numeric_value=numeric_value, string_value=string_value,
                              unit=raw["unit"], status=status, raw_event=sanitized,
                              low_stock=low_stock)
