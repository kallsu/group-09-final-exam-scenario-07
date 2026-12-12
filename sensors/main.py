"""Publish readings from the 22 sensor instances at their own intervals."""

from __future__ import annotations

import logging
import signal
import time
from urllib.error import URLError

from configurations import logging_configuration  # noqa: F401
from devices.shop_sensor import ShopSensor

logger = logging.getLogger(__name__)


def create_sensors():
    """Create only the S07 sensors; Lesson 11 devices are retired."""
    return [ShopSensor(field) for field in ("feature_token", "product_code", "shelf_weight", "customer_count")]


def main() -> None:
    """Connect the sensors and publish each one on its own schedule."""

    signal.signal(signal.SIGTERM, signal.default_int_handler)

    sensors = create_sensors()
    for sensor in sensors:
        sensor.start()
    # monotonic() is a steady timer for intervals, unlike wall-clock time,
    # which can jump if the computer's clock is adjusted.
    due = {sensor.id: time.monotonic() for sensor in sensors}
    logger.info("Sensors started: %s", ", ".join(sensor.id for sensor in sensors))
    try:
        while True:
            now = time.monotonic()
            for sensor in sensors:
                if now >= due[sensor.id]:
                    # publish_reading returns None while MQTT is disconnected.
                    try:
                        message = sensor.publish_reading()
                    except (OSError, URLError, ValueError, KeyError) as exc:
                        logger.warning("Reading %s from Environment failed: %s", sensor.id, exc)
                        message = None
                    if message is not None:
                        logger.info("Published sensor message on %s", sensor.topic)
                    due[sensor.id] = now + sensor.interval_seconds
            # A short pause avoids a busy loop while keeping timing responsive.
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        for sensor in sensors:
            sensor.stop()


if __name__ == "__main__":
    main()
