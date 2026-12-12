"""Run the SHOP-01 actuator simulator."""

import logging
import signal
from threading import Event

from configurations import logging_configuration  # noqa: F401
from devices.shop_actuator import ShopActuator


def create_actuators():
    return [ShopActuator()]


def main():
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    actuators = create_actuators()
    try:
        for actuator in actuators:
            actuator.start()
        logging.getLogger(__name__).info("Actuators started: SHOP-01")
        stop = Event()
        stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for actuator in actuators:
            actuator.stop()


if __name__ == "__main__":
    main()
