from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class TelemetryEvent:
    """A stored Scenario 07 sensor reading."""

    event_id: str
    device_id: str
    sensor_field: str
    observed_at: datetime
    numeric_value: Decimal | None
    string_value: str | None
    unit: str
    status: str
    low_stock: bool | None
    full: bool | None
    received_at: datetime | None = None