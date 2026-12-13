"""Send the C30 readings with event IDs that do not give the answer away.

Run from the project folder while the stack is up:
    Get-Content c30/send_readings.py | docker compose exec -T backend python -
Synthetic data only. X07 (450 g) is the source, as in `s07 inject X07`.
"""
import copy
import os

from s07 import cli

WEIGHTS = {"a": 450, "b": 800, "c": 620, "d": 380}  # a and b: the task. c and d: the practice round.

run_id = cli.live_run_id()
fixture = cli.resolve_fixtures("X07", cli.load_scenario())[0]
messages = []
for shelf, grams in WEIGHTS.items():
    changed = copy.deepcopy(fixture)
    changed["payload"]["shelf_weight_g"] = grams
    topic, payload = cli.build_message(changed, run_id)
    payload["event_id"] = f"s07-shelf-{shelf}"
    messages.append((topic, payload))
cli.publish(messages, run_id, os.getenv("PUBLIC_MQTT_HOST", "public-broker"), int(os.getenv("PUBLIC_MQTT_PORT", "1883")))
print("Sent:", ", ".join(payload["event_id"] for _, payload in messages))
