"""MQTT topics for the smart-home demonstration."""

import os
import re
from types import MappingProxyType

# An MQTT topic is a route for published messages. Devices use routes under
# this common prefix; /in and /out connect the application to the Gateway.
TOPIC_ROOT = "my-house/gw"
PUBLIC_RUN_ID = os.getenv("PUBLIC_MQTT_RUN_ID")
PUBLIC_TOPIC_ROOT = f"iot-class/{PUBLIC_RUN_ID}/gw" if PUBLIC_RUN_ID else TOPIC_ROOT
APPLICATION_IN = f"{PUBLIC_TOPIC_ROOT}/in"
APPLICATION_OUT = f"{PUBLIC_TOPIC_ROOT}/out"

# S07 uses a scoped public topic while the devices remain on the private broker.
SHOP_DEVICE_ID = "SHOP-01"
SHOP_PRIVATE_TELEMETRY_TOPIC = f"{TOPIC_ROOT}/{SHOP_DEVICE_ID}/telemetry"
SHOP_PRIVATE_COMMAND_TOPIC = f"{TOPIC_ROOT}/{SHOP_DEVICE_ID}/command"
SHOP_PRIVATE_STATE_TOPIC = f"{TOPIC_ROOT}/{SHOP_DEVICE_ID}/state"
S07_PUBLIC_TOPIC_ROOT = "128-354/s07"
S07_SENSOR_UNITS = MappingProxyType({
    "feature_token": "token",
    "product_code": "code",
    "shelf_weight": "g",
    "customer_count": "persons",
})
S07_SENSOR_INTERVALS = MappingProxyType({
    "feature_token": 30,
    "product_code": 10,
    "shelf_weight": 10,
    "customer_count": 10,
})


def s07_telemetry_topic(run_id: str, device_id: str = SHOP_DEVICE_ID) -> str:
    """Build the public S07 telemetry topic from the runtime run ID."""

    if type(run_id) is not str or re.fullmatch(r"[A-Za-z0-9-]{1,64}", run_id) is None:
        raise ValueError("A safe S07 run ID is required")
    return f"{S07_PUBLIC_TOPIC_ROOT}/{run_id}/telemetry/{device_id}"


def s07_command_topic(run_id: str, device_id: str = SHOP_DEVICE_ID) -> str:
    if type(run_id) is not str or re.fullmatch(r"[A-Za-z0-9-]{1,64}", run_id) is None:
        raise ValueError("A safe S07 run ID is required")
    return f"{S07_PUBLIC_TOPIC_ROOT}/{run_id}/command/{device_id}"


def s07_state_topic(run_id: str, device_id: str = SHOP_DEVICE_ID) -> str:
    if type(run_id) is not str or re.fullmatch(r"[A-Za-z0-9-]{1,64}", run_id) is None:
        raise ValueError("A safe S07 run ID is required")
    return f"{S07_PUBLIC_TOPIC_ROOT}/{run_id}/state/{device_id}"
