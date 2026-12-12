"""S07 operator CLI (D-018, D-502). Runs inside the backend container:

    docker compose exec backend python -m s07 run-id
    docker compose exec backend python -m s07 inject C20
    docker compose exec backend python -m s07 inject X23 --repeat 2
    docker compose exec backend python -m s07 observe --seconds 60
    docker compose exec backend python -m s07 reset
    docker compose exec backend python -m s07 token

`inject` sets `run_id` to the live run so ingestion accepts the message
(ingestion/subscriber.py rejects any other run). `event_id` and `device_id` are
preserved, as the spec requires (fixture "interfaces.simulator_injection");
`--fresh-event-id` gives a rerun a new ID, and `--value` sends the value next
to a limit under its own ID (D-506). Rule fixtures X06 through X09 are
converted to the standard telemetry envelope. X09 sets its timestamp from the
fixture's token age relative to the injection time (D-301).
`observe` is a separate MQTT client that records the run's messages (D-504).
`reset` deletes only the live run's rows.
"""
import argparse
import json
import os
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

def _default_fixtures():
    # Container: /app/s07/cli.py -> /app/fixtures. Repository: tools/s07/cli.py -> fixtures/.
    here = Path(__file__).resolve()
    for base in (here.parents[1], here.parents[2]):
        candidate = base / "fixtures" / "scenario-cases.yml"
        if candidate.exists():
            return candidate
    return here.parents[1] / "fixtures" / "scenario-cases.yml"


FIXTURES = Path(os.getenv("S07_FIXTURES") or _default_fixtures())
SECRETS_DIR = Path(os.getenv("S07_SECRETS_DIR", "/run/s07-secrets"))
SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")
TOPIC = "128-354/s07/{run_id}/{channel}/{device_id}"

# Fixture kinds that travel on the telemetry topic. Commands are refused on
# purpose: they must go through the backend's operator-scoped API (D-014).
TELEMETRY_KINDS = {"valid_telemetry", "invalid_telemetry", "recovery"}

# Run-scoped tables, children before parents (telemetry_events references
# raw_events). Table names are constants, never user input.
RESET_TABLES = ("telemetry_events", "raw_events", "ingestion_trace_events",
                "ingestion_write_faults", "feature_tokens")


# D-503: rule fixtures -> standard envelope, keyed by the field with the reading:
# (sensor_field, unit, rule input, check that the rule input matches our rule).
# The rule inputs are never published; the limits are D-012's.
RULE_FIXTURES = {
    "product_code": ("product_code", "code", "catalogue_codes",
                     lambda value, codes: isinstance(codes, list) and value in codes),
    "shelf_weight_g": ("shelf_weight", "g", "threshold_g", lambda value, limit: limit == 500),
    "customer_count": ("customer_count", "persons", "limit_persons", lambda value, limit: limit == 10),
}


class CliError(Exception):
    """A user-facing error: printed without a stack trace."""


def require_safe_id(value, what):
    if not isinstance(value, str) or not SAFE_ID.match(value):
        raise CliError(f"{what} must be 1-64 letters, digits or dashes")
    return value


def load_scenario(path=FIXTURES):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CliError(f"cannot read fixtures from {path}: {exc.__class__.__name__}") from None


def normalise_id(ref):
    """'c20', 'X20', 'S07-C20' -> 'S07-C20' / 'S07-X20'."""
    ref = ref.strip().upper()
    if not ref.startswith("S07-"):
        ref = "S07-" + ref
    return ref


def resolve_fixtures(ref, scenario):
    """Accept a case ID (C20) or a fixture ID (X20); return the fixture records."""
    ref = normalise_id(ref)
    fixtures = {f["id"]: f for f in scenario["fixtures"]}
    if ref in fixtures:
        return [fixtures[ref]]
    case = next((c for c in scenario["public_cases"] if c["id"] == ref), None)
    if case is None:
        raise CliError(f"unknown case or fixture: {ref}")
    return [fixtures[fid] for fid in case["fixture_ids"]]


def to_envelope(payload, *, now=None):
    """Return a copy of the payload, converting rule inputs to telemetry where necessary."""
    if "sensor_field" in payload:
        return dict(payload)
    if "feature_token" in payload and ("retention_h" in payload or "token_age_h" in payload):
        age = payload.get("token_age_h")
        if type(age) is not int or age < 0:
            raise CliError("token_age_h requires a non-negative whole number of hours")
        if payload.get("retention_h") != 24:
            raise CliError("retention_h is missing or does not match the 24-hour rule")
        reference = now if now is not None else datetime.now(timezone.utc)
        try:
            observed_at = reference - timedelta(hours=age)
        except OverflowError:
            raise CliError("token_age_h is outside the supported range") from None
        envelope = {k: v for k, v in payload.items() if k not in ("feature_token", "token_age_h", "retention_h")}
        return {**envelope, "sensor_field": "feature_token", "value": payload["feature_token"],
                "unit": "token", "collection_allowed": payload.get("collection_allowed", True),
                "timestamp": observed_at.isoformat().replace("+00:00", "Z")}
    for source, (sensor_field, unit, rule_input, matches) in RULE_FIXTURES.items():
        if source not in payload:
            continue
        value = payload[source]
        if not matches(value, payload.get(rule_input)):
            raise CliError(f"{rule_input} is missing or does not match the implemented rule")
        envelope = {k: v for k, v in payload.items() if k not in (source, rule_input)}
        return {**envelope, "sensor_field": sensor_field, "value": value, "unit": unit}
    return dict(payload)


def with_value(fixture, value):
    """A copy of a valid fixture with another reading, for the values next to a limit (D-506)."""
    payload = fixture["payload"]
    if value < 0:
        raise CliError("--value must be 0 or more")
    field = next((name for name in ("shelf_weight_g", "customer_count", "token_age_h") if name in payload), None)
    if field is None and payload.get("sensor_field") in ("shelf_weight", "customer_count"):
        field = "value"
    if field is None or fixture["kind"] != "valid_telemetry":
        raise CliError(f"{fixture['id']} has no shelf weight, customer count or token age to change")
    return {**fixture, "payload": {**payload, field: value, "event_id": f"{payload['event_id']}-{value}"}}


def build_message(fixture, run_id, fresh_event_id=False):
    """Return (topic, payload) for one telemetry fixture."""
    kind = fixture.get("kind")
    if kind == "command":
        raise CliError(f"{fixture['id']} is a command: send it through the operator API (D-014), not inject")
    if kind not in TELEMETRY_KINDS:
        raise CliError(f"{fixture['id']} ({kind}) is not an MQTT fixture")
    payload = to_envelope(fixture["payload"])
    payload["run_id"] = require_safe_id(run_id, "run_id")
    device_id = require_safe_id(payload.get("device_id"), "device_id")
    if fresh_event_id:
        base = require_safe_id(payload["event_id"], "event_id")[:55]
        payload["event_id"] = f"{base}-{secrets.token_hex(4)}"
    topic = TOPIC.format(run_id=run_id, channel="telemetry", device_id=device_id)
    return topic, payload


def live_run_id():
    run_id = os.getenv("PUBLIC_MQTT_RUN_ID")
    if not run_id:
        path = SECRETS_DIR / "run_id"
        try:
            run_id = path.read_text(encoding="utf-8").strip()
        except OSError:
            raise CliError("no run ID: set PUBLIC_MQTT_RUN_ID or start the stack (secrets-init)") from None
    return require_safe_id(run_id, "run_id")


def recovery_message(fixture, run_id):
    """Publish the recovery ID/time explicitly specified by a recovery fixture."""
    if fixture.get("kind") != "recovery":
        raise CliError("--recovery requires a recovery fixture")
    source = fixture["payload"]
    if not source.get("fresh_timestamp"):
        raise CliError("fixture has no fresh_timestamp")
    topic, payload = build_message(fixture, run_id)
    payload["event_id"] = require_safe_id(source.get("fresh_event_id"), "fresh_event_id")
    payload["timestamp"] = source["fresh_timestamp"]
    return topic, payload


def write_fault(action, run_id, connect):
    """Explicit local F-02 control for the fixture's fixed ID; no MQTT control."""
    require_safe_id(run_id, "run_id")
    event_id = "s07-failure-02"
    with connect() as conn:
        if action == "arm":
            if conn.execute("SELECT 1 FROM raw_events WHERE event_id=%s", (event_id,)).fetchone():
                raise CliError("failed event already accepted: reset this run before arming")
            row = conn.execute("""INSERT INTO ingestion_write_faults (run_id,event_id,state)
                VALUES (%s,%s,'armed') ON CONFLICT DO NOTHING RETURNING state""",
                (run_id, event_id)).fetchone()
            if not row:
                raise CliError("fault already configured: reset this run before rearming")
        elif action == "restore":
            row = conn.execute("""UPDATE ingestion_write_faults
                SET state='restored', restored_at=clock_timestamp()
                WHERE run_id=%s AND event_id=%s RETURNING state""", (run_id, event_id)).fetchone()
        elif action == "status":
            row = conn.execute("SELECT state FROM ingestion_write_faults WHERE run_id=%s AND event_id=%s",
                               (run_id, event_id)).fetchone()
        else:
            raise CliError("unknown fault action")
    return row[0] if row else "absent"


def publish(messages, run_id, host, port, repeat=1):
    import paho.mqtt.client as mqtt

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"s07-{run_id}-inject")
    client.connect(host, port)
    client.loop_start()
    try:
        for topic, payload in messages:
            body = json.dumps(payload, separators=(",", ":"))
            for _ in range(repeat):
                info = client.publish(topic, body, qos=1)
                info.wait_for_publish(timeout=10)
                if not info.is_published():
                    raise CliError(f"publish to {topic} was not acknowledged")
                print(f"published {payload['event_id']} -> {topic}")
    finally:
        client.loop_stop()
        client.disconnect()


def reset_statements(run_id):
    """SQL for a run-scoped reset; the run ID is always a bound parameter."""
    require_safe_id(run_id, "run_id")
    return [(f"DELETE FROM {table} WHERE run_id = %s", (run_id,)) for table in RESET_TABLES]


def reset(run_id, connect):
    """Delete the run's rows in one transaction; returns {table: rows deleted}."""
    deleted = {}
    with connect() as conn:
        with conn.cursor() as cur:
            for (query, params), table in zip(reset_statements(run_id), RESET_TABLES):
                cur.execute(query, params)
                deleted[table] = cur.rowcount
    return deleted


def secret_env(name):
    """Read `export NAME="value"` from the secrets volume's env.sh.

    `docker compose exec` does not run the service entrypoint, so the variables
    that the wrapper exports for the service itself are missing in an exec shell.
    """
    try:
        lines = (SECRETS_DIR / "env.sh").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    prefix = f'export {name}="'
    for line in lines:
        if line.startswith(prefix) and line.endswith('"'):
            return line[len(prefix):-1]
    return None


def database_connect():
    import psycopg

    url = os.getenv("DATABASE_URL") or secret_env("DATABASE_URL")
    if not url:
        raise CliError("no DATABASE_URL: run inside the backend container of a started stack")
    return psycopg.connect(url)


def parser():
    p = argparse.ArgumentParser(prog="python -m s07", description="S07 fixture injection, MQTT observer and run-scoped reset")
    sub = p.add_subparsers(dest="command", required=True)
    inj = sub.add_parser("inject", help="publish a case's fixture(s) to the live run's telemetry topic")
    inj.add_argument("ref", help="case or fixture ID, e.g. C20 or X20")
    inj.add_argument("--fresh-event-id", action="store_true", help="append a random suffix to event_id")
    inj.add_argument("--recovery", action="store_true", help="use the fixture's fresh_event_id and fresh_timestamp")
    inj.add_argument("--value", type=int, help="send this weight, count or token age instead; added to the event ID")
    inj.add_argument("--repeat", type=int, default=1, help="publish each message N times (C23 uses 2)")
    obs = sub.add_parser("observe", help="record the live run's MQTT messages as JSON lines, token values hidden")
    obs.add_argument("--seconds", type=float, default=60, help="stop after this long (default 60)")
    obs.add_argument("--count", type=int, help="stop after N matching messages")
    obs.add_argument("--event-id", help="only this event, plus state reports that quote it")
    for command in (inj, obs):
        command.add_argument("--host", default=os.getenv("PUBLIC_MQTT_HOST", "public-broker"))
        command.add_argument("--port", type=int, default=int(os.getenv("PUBLIC_MQTT_PORT", "1883")))
    rst = sub.add_parser("reset", help="delete only the live run's rows")
    rst.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    fault = sub.add_parser("fault", help="local, run-scoped one-shot C24 SQL write fault")
    fault.add_argument("action", choices=("arm", "status", "restore"))
    sub.add_parser("run-id", help="print the live run ID")
    sub.add_parser("token", help="print the operator bearer token")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "run-id":
            print(live_run_id())
        elif args.command == "token":
            print((SECRETS_DIR / "operator_token").read_text(encoding="utf-8").strip())
        elif args.command == "inject":
            if args.repeat < 1:
                raise CliError("--repeat must be at least 1")
            run_id = live_run_id()
            fixtures = resolve_fixtures(args.ref, load_scenario())
            if args.value is not None:
                fixtures = [with_value(f, args.value) for f in fixtures]
            if args.recovery and args.fresh_event_id:
                raise CliError("use either --recovery or --fresh-event-id")
            messages = ([recovery_message(f, run_id) for f in fixtures] if args.recovery else
                        [build_message(f, run_id, args.fresh_event_id) for f in fixtures])
            publish(messages, run_id, args.host, args.port, args.repeat)
        elif args.command == "observe":
            from s07 import observe

            if not 0 < args.seconds <= 86400:
                raise CliError("--seconds must be above 0 and at most 86400")
            if args.count is not None and args.count < 1:
                raise CliError("--count must be at least 1")
            if args.event_id is not None:
                require_safe_id(args.event_id, "--event-id")
            if not observe.observe(live_run_id(), args.host, args.port, args.seconds, args.count, args.event_id):
                print("nothing observed", file=sys.stderr)
                return 1
        elif args.command == "fault":
            print(write_fault(args.action, live_run_id(), database_connect))
        elif args.command == "reset":
            run_id = live_run_id()
            if not args.yes and input(f"Delete all rows of run {run_id}? [y/N] ").strip().lower() != "y":
                print("cancelled")
                return 1
            for table, count in reset(run_id, database_connect).items():
                print(f"{table}: {count} row(s) deleted")
        return 0
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc.__class__.__name__}", file=sys.stderr)
        return 2
