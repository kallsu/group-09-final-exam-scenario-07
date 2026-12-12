from dataclasses import replace

from telemetry_event import TelemetryEvent


def apply_rules(event: TelemetryEvent) -> TelemetryEvent:
    """Compute the rule result for a validated, persisted numeric event."""
    field = event.sensor_field
    if field not in ("shelf_weight", "customer_count"):
        return event
    value = event.numeric_value
    if value is None:
        raise ValueError(f"{field} requires a prepared numeric value")
    if field == "shelf_weight":
        low_stock = value < 500
        return replace(event, low_stock=low_stock, status="low_stock" if low_stock else "normal")
    full = value >= 10
    return replace(event, full=full, status="full" if full else "normal")
