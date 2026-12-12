from datetime import datetime
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Query
from app.models.utc_datetime import UtcDateTime


SensorField = Literal[
    "shelf_weight",
    "customer_count",
    "product_code",
]


class TelemetryRoutes:
    """Expose read-only telemetry use cases through HTTP routes."""

    def __init__(self, service):
        self.service = service
        self.router = APIRouter(prefix="/api/v1")

        self.router.add_api_route("/health", self.health, methods=["GET"])
        self.router.add_api_route("/telemetry", self.history, methods=["GET"])
        self.router.add_api_route("/telemetry/latest", self.latest, methods=["GET"])
        self.router.add_api_route("/traces", self.traces, methods=["GET"])

    def health(self):
        """Check the API and its database."""
        return self.service.health()

    def history(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        device_id: str | None = None,
        sensor_field: SensorField | None = None,
        event_id: str | None = Query(
            None, pattern=r"^[A-Za-z0-9-]{1,64}$"
        ),
        limit: int = Query(500, ge=1, le=1000),
        offset: int = Query(0, ge=0),
    ):
        """Read a time-ordered page of telemetry."""
        return self.service.history(
            UtcDateTime.parse(start),
            UtcDateTime.parse(end),
            device_id,
            sensor_field,
            limit,
            offset,
            event_id=event_id,
        )

    def latest(
        self,
        device_id: str | None = None,
        sensor_field: SensorField | None = None,
        event_id: str | None = Query(
            None, pattern=r"^[A-Za-z0-9-]{1,64}$"
        ),
    ):
        """Read the latest observation for each device and sensor field."""
        return self.service.latest(
            device_id,
            sensor_field,
            event_id=event_id,
        )

    def traces(
        self,
        page: int = Query(1, ge=1),
        page_size: int = Query(50, ge=1, le=100),
        trace_id: UUID | None = None,
        event_id: str | None = Query(
            None, pattern=r"^[A-Za-z0-9-]{1,64}$"
        ),
        device_id: str | None = None,
        stage: (
            Literal[
                "mqtt_received",
                "message_validated",
                "message_rejected",
                "queue_enqueued",
                "queue_enqueue_failed",
                "transform_started",
                "transform_succeeded",
                "transform_failed",
                "database_write_started",
                "database_inserted",
                "database_duplicate",
                "database_write_failed",
                "token_suppressed",
                "token_expired",
                "raw_inserted",
                "raw_duplicate",
                "raw_write_failed",
            ]
            | None
        ) = None,
        outcome: (
            Literal[
                "started",
                "succeeded",
                "rejected",
                "duplicate",
                "failed",
                "suppressed",
            ]
            | None
        ) = None,
        start: datetime | None = None,
        end: datetime | None = None,
    ):
        """Read filtered ingestion stages, newest first."""
        return self.service.traces(
            dict(
                trace_id=trace_id,
                event_id=event_id,
                device_id=device_id,
                stage=stage,
                outcome=outcome,
                start=UtcDateTime.parse(start),
                end=UtcDateTime.parse(end),
            ),
            page,
            page_size,
        )