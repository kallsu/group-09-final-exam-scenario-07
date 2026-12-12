from datetime import datetime, timedelta, timezone
from app.entities.telemetry_repository_port import TelemetryRepositoryPort


class TelemetryService:
    """Coordinate read-only dashboard and trace use cases."""

    def __init__(self, repository: TelemetryRepositoryPort):
        self.repository = repository

    def health(self):
        """Confirm the data store is reachable."""
        self.repository.health()
        return {
            "status": "ok",
            "database": "ok",
            "checked_at": datetime.now(timezone.utc),
        }

    def history(
        self, start, end, device_id, sensor_field,
        limit, offset, event_id=None
    ):
        """Return a filtered page of telemetry readings."""

        if event_id is None:
            end = end or datetime.now(timezone.utc)
            start = start or end - timedelta(minutes=5)

        if start is not None and end is not None and start >= end:
            raise ValueError("start must be earlier than end")

        filters = {
            "start": start,
            "end": end,
            "device_id": device_id,
            "sensor_field": sensor_field,
            "event_id": event_id,
        }

        rows, total = self.repository.history(
            filters, limit, offset
        )

        return {
            "items": rows,
            "total": total,
            "limit": limit,
            "offset": offset,
        }

    def latest(self, device_id, sensor_field, event_id=None):
        """Return current readings or a specific source event."""

        filters = {
            "device_id": device_id,
            "sensor_field": sensor_field,
            "event_id": event_id,
        }

        return {
            "items": self.repository.latest(filters),
            "checked_at": datetime.now(timezone.utc),
        }

    def traces(self, filters, page, page_size):
        """Return a trace page and its total page count."""

        if (
            filters.get("start")
            and filters.get("end")
            and filters["start"] >= filters["end"]
        ):
            raise ValueError("start must be earlier than end")

        rows, total = self.repository.traces(
            filters, page_size, (page - 1) * page_size
        )

        return {
            "items": rows,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        }