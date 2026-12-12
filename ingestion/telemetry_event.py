from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True, slots=True)
class TelemetryEvent:
    """A typed S07 reading and its sanitized raw payload."""

    event_id: str
    run_id: str
    device_id: str
    sensor_field: str
    observed_at: datetime
    numeric_value: Decimal | None
    string_value: str | None
    unit: str
    status: str
    raw_event: dict[str, Any]
    low_stock: bool | None = None
    full: bool | None = None


@dataclass(frozen=True, slots=True)
class FeatureToken:
    """An allowed synthetic token for the dedicated retention store."""

    event_id: str
    run_id: str
    device_id: str
    observed_at: datetime
    value: str = field(repr=False)
