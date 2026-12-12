"""Deterministic SHOP-01 readings for the S07 simulator."""

from __future__ import annotations

from configurations.constants import S07_SENSOR_UNITS


class ShopEnvironment:
    """Serve synthetic shop readings without depending on Lesson 11 devices."""

    def __init__(self) -> None:
        self._values = {
            "feature_token": "synthetic-token-A",
            "product_code": "P-01",
            "shelf_weight": 450,
            "customer_count": 9,
        }
        self.shutter_closed = False
        self.states = {}

    def get_telemetry(self, sensor_field: str) -> dict:
        """Return a safe synthetic reading and its D-008 unit."""

        if type(sensor_field) is not str or sensor_field not in S07_SENSOR_UNITS:
            raise ValueError("Unknown SHOP-01 sensor field")

        result = {"value": self._values[sensor_field], "unit": S07_SENSOR_UNITS[sensor_field]}
        if sensor_field == "feature_token":
            result["collection_allowed"] = not self.shutter_closed
            if self.shutter_closed:
                result.pop("value")
        return result

    def apply_command(self, command: object) -> dict:
        """Apply one supported S07 command and return its visible outcome."""
        effects = {
            "close shutter": ("camera shutter", "closed", "subsequent synthetic facial token is not collected"),
            "show P-01": ("product display", "showing P-01", "display presents P-01 information"),
            "turn indicator on": ("shelf indicator", "on", "low-stock indicator is visible"),
            "show full": ("entrance display", "full", "entrance display blocks simulated admission"),
        }
        if type(command) is not str or command not in effects:
            raise ValueError("Unsupported SHOP-01 command")
        actuator, state, effect = effects[command]
        self.states[actuator] = state
        if command == "close shutter":
            self.shutter_closed = True
        return {"actuator": actuator, "reported_state": state, "simulated_effect": effect}

    def admit_customer(self) -> bool:
        """Advance occupancy unless the entrance display is reporting full."""
        if self.states.get("entrance display") == "full":
            return False
        self._values["customer_count"] += 1
        return True
