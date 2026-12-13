"""Run Scenario 07 checks and build a submission in a disposable CI checkout."""
import argparse
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import re
import subprocess
import sys
import time
from urllib.parse import urlencode
from urllib.request import urlopen
import zipfile

import yaml

from validate import GENERATED, load, require, validate, validate_group, validate_record

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_TIMEOUT = 600
PROBE_FIXTURE_ID = "S07-X20"
SOURCE_SUFFIXES = {".css", ".conf", ".html", ".js", ".json", ".md", ".mjs", ".py",
                   ".sh", ".sql", ".toml", ".txt", ".yaml", ".yml"}
SOURCE_NAMES = {"Dockerfile", ".dockerignore", ".gitignore", ".gitattributes"}
PRIVATE = {"internals", "staff", "approval", "submission-resources", "evidence-private",
           "peer-review", "secrets", "private", "node_modules", "vendor", "dist", "build"}


def settings():
    schema = ROOT / "template"
    group = validate_record("group", ROOT / "group.yml", schema)
    validate_group(ROOT, group)
    return group


def command(args, timeout=180, env=None, output_limit=4000):
    try:
        result = subprocess.run(args, cwd=ROOT, text=True, errors="replace", stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=timeout, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return dict(command=args, status="blocked", exit_code=None, output=type(exc).__name__)
    return dict(command=args, status="pass" if result.returncode == 0 else "fail",
                exit_code=result.returncode, output=result.stdout[-output_limit:])


def insist(result):
    print("+", " ".join(result["command"]), flush=True)
    if result["status"] != "pass":
        raise RuntimeError(result["output"])


def run_tests(group, sha=None, env=None):
    commands = group["commands"]
    paths = group["paths"]
    compile_command = commands["compile"] + sorted(set(paths["sources"] + paths.get("tests", [])))
    runs = [command(compile_command, env=env)]
    for kind in ("python", "frontend"):
        if args := commands.get(f"{kind}_tests"):
            runs.append(command(args, env=env))
    return dict(commit_sha=sha, tests_available={k: f"{k}_tests" in commands for k in ("python", "frontend")},
                runs=runs)


def save(stem, record):
    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    (evidence / f"{stem}.yml").write_text(yaml.safe_dump(record, sort_keys=False), encoding="utf-8")


def http(url, expect_json=False):
    with urlopen(url, timeout=5) as response:
        data = response.read(1_000_000)
        require(response.status == 200 and data, f"Empty or unsuccessful response from {url}")
        return json.loads(data) if expect_json else f"HTTP {response.status}, {len(data)} bytes"


def service_rows(text):
    try:
        rows = json.loads(text)
    except json.JSONDecodeError:
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    return rows if isinstance(rows, list) else [rows]


def check_services(compose, group, runtime):
    result = command(compose + ["ps", "--all", "--format", "json"], output_limit=100_000)
    insist(result)
    rows = service_rows(result["output"])
    runtime["services"] = [dict(name=row["Service"], state=row.get("Health") or row["State"])
                           for row in rows]
    require(set(group["runtime"]["services"]) <= {row["Service"] for row in rows}, "Missing Compose services")
    # secrets-init is a one-shot service (D-501): finished without an error is its healthy state.
    require(all((row["State"] == "running" and row.get("Health") in ("", None, "healthy"))
                or (row["Service"] not in group["runtime"]["services"]
                    and row["State"] == "exited" and row.get("ExitCode") == 0)
                for row in rows), "Compose has unhealthy or stopped services")


def probe(runtime, target, fn):
    try:
        observed = fn()
    except (OSError, ValueError, RuntimeError) as exc:
        runtime["probes"].append(dict(target=target, observed=str(exc)[-1000:], status="fail"))
        raise
    runtime["probes"].append(dict(target=target, observed=observed, status="pass"))


def safe_id(value, what):
    """IDs are placed in MQTT topics and SQL text, so only letters, digits and dashes pass."""
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9-]{1,64}", value), f"Unsafe or missing {what}")
    return value


def sql(compose, group, query):
    result = command(compose + ["exec", "-T", group["runtime"]["database_service"], "psql", "-v", "ON_ERROR_STOP=1",
                                "-U", "telemetry", "-d", "telemetry", "-Atc", query])
    insist(result)
    return result["output"].strip()


def stored_event(compose, group, event):
    """The event's typed SQL row with its raw payload, or None. event_id is the key of both tables."""
    row = sql(compose, group,
              "SELECT row_to_json(x) FROM (SELECT t.event_id, t.run_id, t.device_id, t.sensor_field, "
              "t.numeric_value AS value, t.unit, t.status, t.low_stock, t.\"full\", "
              "r.payload->>'event_id' AS raw_event_id, r.payload->'value' AS raw_value "
              "FROM telemetry_events t JOIN raw_events r USING (event_id) "
              f"WHERE t.event_id = '{safe_id(event, 'event ID')}') x;")
    return json.loads(row) if row else None


def check_stored_and_shown(group, stored, run_id):
    """Raw, typed SQL and the dashboard API must agree on one event."""
    event = stored["event_id"]
    require(stored["run_id"] == run_id and stored["raw_event_id"] == event and stored["raw_value"] == stored["value"],
            f"Raw and typed rows differ for {event}")
    route = group["urls"]["frontend"].rstrip("/") + "/api/v1/telemetry?" + urlencode(dict(event_id=event))
    items = http(route, expect_json=True)["items"]
    require(len(items) == 1, f"Dashboard API returned {len(items)} items for {event}")
    for key in ("event_id", "device_id", "sensor_field", "value", "unit", "status", "low_stock", "full"):
        require(key in items[0] and items[0][key] == stored[key], f"Dashboard API and SQL differ on {key} for {event}")


def live_run_id(compose):
    """The run ID is generated at first start (D-501), so ask the running stack for it."""
    result = command(compose + ["exec", "-T", "backend", "python", "-m", "s07", "run-id"])
    insist(result)
    return safe_id(result["output"].strip(), "run ID")


def mqtt_sql_probe(compose, group):
    """C20: publish fixture X20 and follow its event ID to raw, typed SQL and the dashboard API."""
    scenario = load(ROOT / group["runtime"]["probe_fixture"])
    fixture = next(item for item in scenario["fixtures"] if item["id"] == PROBE_FIXTURE_ID)
    run_id = live_run_id(compose)
    payload = fixture["payload"] | dict(run_id=run_id)
    event, device = safe_id(payload["event_id"], "event ID"), safe_id(payload["device_id"], "device ID")
    publish = compose + ["exec", "-T", group["runtime"]["broker_service"], "mosquitto_pub",
                         "-h", "localhost", "-q", "1", "-i", f"s07-{run_id}-probe",
                         "-t", group["mqtt"]["topic"].format(run_id=run_id, device_id=device),
                         "-m", json.dumps(payload)]
    for _ in range(12):
        insist(command(publish))
        if stored := stored_event(compose, group, event):
            break
        time.sleep(2)
    else:
        raise ValueError(f"Expected one persisted raw envelope and typed row for {event}")
    expected = fixture["expected"]
    require((stored["value"], stored["unit"], stored["status"])
            == (expected["processed_value"], expected["processed_unit"], expected["rule_status"]),
            f"Stored row for {event} differs from the fixture's expected result")
    check_stored_and_shown(group, stored, run_id)
    return (f"MQTT QoS 1 event {event}: one raw and typed SQL row, {stored['value']} {stored['unit']} "
            f"{stored['status']}, returned by dashboard API")


def gateway_probe(compose, group):
    """Follow one simulated SHOP-01 shelf reading from the gateway to SQL and the dashboard API."""
    run_id = live_run_id(compose)
    newest = ("SELECT t.event_id FROM telemetry_events t JOIN raw_events r USING (event_id) "
              f"WHERE t.run_id = '{run_id}' AND t.device_id = 'SHOP-01' AND t.sensor_field = 'shelf_weight' "
              "AND t.event_id NOT LIKE 's07-%' ORDER BY t.received_at DESC LIMIT 1;")
    for _ in range(20):
        if event := sql(compose, group, newest):
            break
        time.sleep(2)
    else:
        raise ValueError("No telemetry from simulated SHOP-01")
    logs = command(compose + ["logs", "--no-color", group["runtime"]["gateway_service"]], output_limit=1_000_000)
    insist(logs)
    require(f"event_id={event} " in logs["output"], f"The gateway did not relay {event}")
    check_stored_and_shown(group, stored_event(compose, group, event), run_id)
    return f"Simulated SHOP-01: gateway, broker, raw, SQL and dashboard API event {event}"


def checkout_sha():
    root = command(["git", "rev-parse", "--show-toplevel"])
    insist(root)
    require(Path(root["output"].strip()).resolve() == ROOT, "Run in a standalone student repository")
    result = command(["git", "rev-parse", "HEAD"])
    insist(result)
    return result["output"].strip()


def run_runtime(group):
    sha = checkout_sha()
    require(sha == os.environ["GITHUB_SHA"], "Checkout SHA differs from GitHub merge SHA")
    require(re.fullmatch(r"[0-9a-f]{40}", sha), "Invalid checkout SHA")
    repo_url = os.environ["GITHUB_SERVER_URL"] + "/" + os.environ["GITHUB_REPOSITORY"]
    run_url = repo_url + "/actions/runs/" + os.environ["GITHUB_RUN_ID"]
    save("run", dict(group_id=group["group_id"], scenario_id=group["scenario_id"], repository_url=repo_url,
                     commit_sha=sha, workflow_run_url=run_url,
                     generated_at_utc=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")))
    # Use a separate Compose project per hosted workflow. Only this disposable project is reset.
    run_token = os.environ["GITHUB_RUN_ID"] + "-" + os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    require(re.fullmatch(r"[0-9]+-[0-9]+", run_token), "Invalid run identity")
    project = "s07-" + run_token
    compose = group["commands"]["compose"] + ["-f", group["paths"]["compose"], "-p", project]
    start = compose + ["up", "--build", "--wait", "--wait-timeout", "180"]
    runtime = dict(commit_sha=sha, broker_mode="local", services=[], probes=[],
                   compose_config=command(compose + ["config", "--quiet"]),
                   compose_up=dict(command=start, status="blocked", exit_code=None, output="Compose config gate"))
    try:
        insist(runtime["compose_config"])
        runtime["compose_up"] = command(start, timeout=COMPOSE_TIMEOUT)
        insist(runtime["compose_up"])
        check_services(compose, group, runtime)
        probe(runtime, "API readiness", lambda: http(group["urls"]["api"].rstrip("/") + "/api/v1/health"))
        probe(runtime, "Frontend", lambda: http(group["urls"]["frontend"]))
        probe(runtime, "MQTT to raw/SQL to dashboard API", lambda: mqtt_sql_probe(compose, group))
        probe(runtime, "Simulated device to gateway to dashboard API", lambda: gateway_probe(compose, group))
        env = dict(os.environ, STACK_TEST_RUNTIME="1", COMPOSE_PROJECT_NAME=project,
                   COMPOSE_FILE=str(ROOT / group["paths"]["compose"]),
                   STACK_FRONTEND_URL=group["urls"]["frontend"])
        report = run_tests(group, sha, env)
        save("tests", report)
        for result in report["runs"]:
            insist(result)
    finally:
        save("runtime", runtime)
        cleanup = command(compose + ["down", "--volumes", "--remove-orphans"])
        if sys.exc_info()[0] is None:
            insist(cleanup)
        elif cleanup["status"] != "pass":
            print("Compose cleanup issue:", cleanup["output"], file=sys.stderr)


def includable(name):
    parts = PurePosixPath(name).parts
    filename = parts[-1].lower()
    if parts[0] == "evidence":
        if len(parts) == 2:
            return filename in {"group-answer.yml", "cost-benefit.yml", "debugging.yml"}
        return (len(parts) == 3 and parts[1] in {"ai-use", "individual-reflections"}
                and re.fullmatch(r"[0-9]{4,20}\.yml", filename) is not None)
    return (
        not any(part.lower() in PRIVATE or (part.startswith(".") and part not in SOURCE_NAMES)
                or part == "__pycache__" for part in parts)
        # This committed source generates secrets at startup; it contains no secret values.
        and (name == "tools/s07/secrets-init.sh"
             or not filename.startswith((".env", "credential", "secrets", "peer-review", "viva")))
        and (parts[-1] in SOURCE_NAMES or PurePosixPath(filename).suffix in SOURCE_SUFFIXES)
    )


def frozen_files(sha, root=ROOT):
    """Read the exact blob bytes, independently of working-tree or export filters."""
    tree = subprocess.run(["git", "ls-tree", "-rz", sha], cwd=root,
                          stdout=subprocess.PIPE, check=True).stdout
    selected = []
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        name = raw_name.decode("utf-8")
        if includable(name):
            mode, kind, object_id = metadata.split()
            require(kind == b"blob" and mode in (b"100644", b"100755"),
                    f"Expected a regular file in the frozen revision: {name}")
            selected.append((name, object_id))
    requests = b"".join(object_id + b"\n" for _, object_id in selected)
    result = subprocess.run(["git", "cat-file", "--batch"], cwd=root, input=requests,
                            stdout=subprocess.PIPE, check=True)
    blobs = BytesIO(result.stdout)
    for name, object_id in selected:
        header = blobs.readline().split()
        require(len(header) == 3 and header[:2] == [object_id, b"blob"],
                f"Unable to read committed file: {name}")
        size = int(header[2])
        data = blobs.read(size)
        require(len(data) == size and blobs.read(1) == b"\n", f"Truncated Git blob: {name}")
        yield name, data


def package(group, destination):
    validate(ROOT, generated=True)
    run = load(ROOT / "evidence/run.yml")
    sha = checkout_sha()
    require(sha == run["commit_sha"], "Generated records are for a different checkout")
    status = command(["git", "diff", "HEAD", "--quiet", "--"])
    insist(status)
    runtime = load(ROOT / "evidence/runtime.yml")
    tests = load(ROOT / "evidence/tests.yml")
    require(runtime["compose_config"]["status"] == runtime["compose_up"]["status"] == "pass"
            and runtime["probes"] and all(p["status"] == "pass" for p in runtime["probes"])
            and all(r["status"] == "pass" for r in tests["runs"]), "Completed runtime and checks are required")
    package_name = "128-354-final-exam-" + group["group_id"]
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / (package_name + ".zip")
    generated = {f"evidence/{stem}.yml" for stem in GENERATED}
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as target:
        names = set()
        for name, data in frozen_files(sha):
            target.writestr(f"{package_name}/{name}", data)
            names.add(name)
        for name in sorted(generated):
            target.write(ROOT / name, f"{package_name}/{name}")
        required = {"README.md", "SCENARIO.md", "group.yml", *group["paths"]["dependencies"],
                    group["paths"]["compose"], group["runtime"]["probe_fixture"],
                    *(f"evidence/{stem}.yml" for stem in ("group-answer", "debugging", "cost-benefit"))}
        for member in group["members"]:
            for stem in ("ai-use", "individual-reflections"):
                required.add(f"evidence/{stem}/{member['student_id']}.yml")
        require(required <= names, f"Required files missing from frozen revision: {sorted(required - names)}")
    with zipfile.ZipFile(archive) as target:
        require(target.testzip() is None, "Corrupt ZIP member")
        with TemporaryDirectory() as staging:
            target.extractall(staging)
            validate(Path(staging) / package_name, generated=True)
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    report = (f"## Scenario 07 submission\n\n"
              f"- ZIP: `{archive.name}`\n- Commit: `{sha}`\n- ZIP SHA-256: `{digest}`\n"
              f"- [Workflow run]({run['workflow_run_url']})\n")
    print(report)
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as stream:
            stream.write(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["install", "check", "runtime", "package"])
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        if args.mode == "install":
            sources = settings()["paths"]["dependencies"]
            flags = [item for name in sources for item in ("-r", name)]
            result = subprocess.run([sys.executable, "-m", "pip", "install", *flags], cwd=ROOT)
            sys.exit(result.returncode)
        group = validate(ROOT)
        if args.mode == "check":
            for result in run_tests(group)["runs"]:
                insist(result)
        elif args.mode == "runtime":
            run_runtime(group)
        else:
            package(group, args.output)
    except (KeyError, OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
