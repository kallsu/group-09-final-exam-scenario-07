import sys
import unittest
from pathlib import Path
from decimal import Decimal
from unittest.mock import Mock

import psycopg
from fastapi.testclient import TestClient

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend-api")
)

from app.application import Application
from app.data.telemetry_repository import TelemetryRepository


class TestTelemetryAPI(unittest.TestCase):

    def setUp(self):
        self.repository = Mock()
        self.repository.history.return_value = ([], 0)
        self.repository.latest.return_value = []
        self.repository.traces.return_value = ([], 0)
        self.client = TestClient(
            Application(repository=self.repository).app
        )

    def test_default_time_window(self):
        response = self.client.get("/api/v1/telemetry")

        self.assertEqual(response.status_code, 200)

        filters = self.repository.history.call_args.args[0]

        self.assertEqual(
            (filters["end"] - filters["start"]).total_seconds(),
            300
        )

    def test_event_id_bypasses_default_window(self):
        response = self.client.get(
            "/api/v1/telemetry",
            params={"event_id": "s07-rule-05"}
        )

        self.assertEqual(response.status_code, 200)

        filters = self.repository.history.call_args.args[0]

        self.assertEqual(filters["event_id"], "s07-rule-05")
        self.assertIsNone(filters["start"])
        self.assertIsNone(filters["end"])

    def test_latest_event_filter(self):
        response = self.client.get(
            "/api/v1/telemetry/latest",
            params={"event_id": "s07-rule-05"}
        )

        self.assertEqual(response.status_code, 200)

        filters = self.repository.latest.call_args.args[0]

        self.assertEqual(filters["event_id"], "s07-rule-05")

    def test_sensor_field_filter(self):
        response = self.client.get(
            "/api/v1/telemetry",
            params={"sensor_field": "customer_count"}
        )

        self.assertEqual(response.status_code, 200)

        filters = self.repository.history.call_args.args[0]

        self.assertEqual(
            filters["sensor_field"],
            "customer_count"
        )

    def test_suppressed_trace(self):
        response = self.client.get(
            "/api/v1/traces",
            params={
                "event_id": "s07-rule-05",
                "stage": "token_suppressed",
                "outcome": "suppressed"
            }
        )

        self.assertEqual(response.status_code, 200)

        filters = self.repository.traces.call_args.args[0]

        self.assertEqual(filters["event_id"], "s07-rule-05")
        self.assertEqual(filters["outcome"], "suppressed")
        self.assertEqual(filters["stage"], "token_suppressed")

    def test_expired_token_trace_stage(self):
        response = self.client.get("/api/v1/traces", params={"stage": "token_expired"})

        self.assertEqual(response.status_code, 200)

    def test_raw_trace_stages(self):
        for stage in [
            "raw_inserted",
            "raw_duplicate",
            "raw_write_failed"
        ]:
            with self.subTest(stage=stage):
                response = self.client.get(
                    "/api/v1/traces",
                    params={"stage": stage}
                )

                self.assertEqual(response.status_code, 200)

    def test_invalid_event_id(self):
        response = self.client.get(
            "/api/v1/telemetry",
            params={"event_id": "invalid/id"}
        )

        self.assertEqual(response.status_code, 400)

    def test_pagination(self):
        response = self.client.get(
            "/api/v1/telemetry",
            params={"limit": 10, "offset": 20}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["limit"], 10)
        self.assertEqual(response.json()["offset"], 20)
        self.assertIn("items", response.json())
        self.assertIn("total", response.json())

    def test_database_unavailable(self):
        self.repository.history.side_effect = (
            psycopg.OperationalError("private database details")
        )

        response = self.client.get("/api/v1/telemetry")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["error"]["code"],
            "service_unavailable"
        )
        self.assertNotIn(
            "private database details",
            response.text
        )

    def test_shelf_weight_value(self):
        reading = TelemetryRepository._format_reading({
            "sensor_field": "shelf_weight",
            "numeric_value": Decimal("450"),
            "string_value": None,
            "low_stock": True,
            "full": None
        })

        self.assertEqual(reading["value"], 450)
        self.assertTrue(reading["low_stock"])

    def test_customer_count_value(self):
        reading = TelemetryRepository._format_reading({
            "sensor_field": "customer_count",
            "numeric_value": Decimal("10"),
            "string_value": None,
            "low_stock": None,
            "full": True
        })

        self.assertEqual(reading["value"], 10)
        self.assertTrue(reading["full"])

    def test_product_code_value(self):
        reading = TelemetryRepository._format_reading({
            "sensor_field": "product_code",
            "numeric_value": None,
            "string_value": "PRODUCT-01",
            "low_stock": None,
            "full": None
        })

        self.assertEqual(reading["value"], "PRODUCT-01")


if __name__ == "__main__":
    unittest.main()