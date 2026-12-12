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

    def get_telemetry(self, sensor_field: str) -> dict:
        """Return a safe synthetic reading and its D-008 unit."""

        if type(sensor_field) is not str or sensor_field not in S07_SENSOR_UNITS:
            raise ValueError("Unknown SHOP-01 sensor field")

        result = {"value": self._values[sensor_field], "unit": S07_SENSOR_UNITS[sensor_field]}
        if sensor_field == "feature_token":
            result["collection_allowed"] = True
        return result
