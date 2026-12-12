from dataclasses import replace

from telemetry_event import TelemetryEvent


def apply_rules(event: TelemetryEvent) -> TelemetryEvent:
    """Compute the shelf-weight result for a validated, persisted raw event."""
    if event.sensor_field != "shelf_weight":
        return event
    weight = event.numeric_value
    if weight is None:
        raise ValueError("shelf_weight requires a prepared numeric value")
    low_stock = weight < 500
    return replace(event, low_stock=low_stock, status="low_stock" if low_stock else "normal")
