# Scenario S07 · AWS Shop

Draft for Academic Affairs. Follow the assessment instructions published by the Course Leader for the actual submission and controlled exam.

The source baseline is the IoT Lesson 11 practical at course repository commit `c12a023caf30fb917d59215850617c53470d53b1`. It supplies simulated devices, Gateway, ingestion, PostgreSQL, FastAPI and the web dashboard. The added files support Scenario S07 evidence and CI, and the optional broker overlay changes only the application-side MQTT connection and topic namespace. The [scenario](SCENARIO.md) identifies the prototype work.

## Operator-only SHOP-01 commands (planned PR 17)

Timila's backend command implementation builds on the preserved auth core and
BMK's gateway/device path. It registers only the generated operator token's
SHA-256 digest, requires the stored operator scope on command POSTs, publishes
on the scoped S07 command topic, and independently matches device state reports.
The [backend command contract](backend-api/README.md) documents request/response
JSON, token rotation/revocation, errors, timeouts, duplicates and non-destructive
reset. The frontend operator controls remain planned PR 20.

Run `python -m unittest discover -s tests -p test_actuator_api.py -v` and
`python -m unittest discover -s tests -p test_identity.py -v` on Python 3.12.
Use `IDENTITY_TEST_DATABASE_URL` only for an isolated PostgreSQL test database.
No bearer token belongs in committed files, MQTT payloads, URLs or logs.

## Personal-record removal (planned PR 08)

D-011b removes the personal-record routes, teaching fixtures, UI and preset demo
credentials. The extracted bearer-token and scope core is documented in
[the backend handoff](backend-api/README.md). Startup applies additive auth tables
without seeding credentials or deleting existing event data. Legacy personal
records in an existing volume are not exposed or used for authentication.
The planned PR 17 section above supplies generated-token provisioning and scope
enforcement; the original removal PR introduced only the independent core.

The frontend check is now `node --test tests/test_frontend_smoke.mjs`.
Authentication checks use `python -m unittest discover -s tests -p test_identity.py -v`;
set `IDENTITY_TEST_DATABASE_URL` only to a disposable database for the SQL check.

## Token suppression at ingestion (planned PR 09)

D-013/D-203 handle both X01 (`sensor_field=feature_token`, token in `value`)
and X05 (top-level `feature_token`, no ordinary sensor field). After validating
the envelope and matching MQTT scope, `collection_allowed=false` on token-only
input records `token_suppressed` / `suppressed` and returns before queueing.
No raw or telemetry row is created. The trace retains identifiers, not the token.
Ordinary supported readings have extra tokens/fields removed before queueing and
continue through raw and typed persistence. Input objects are not modified.

Apply the trace upgrade to an existing S07 database **before deploying PR 09**:

```powershell
Get-Content database/c05-token-suppression.sql -Raw | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U telemetry -d telemetry
```

New databases use `database/init.sql`. The upgrade is transactional, repeatable,
and preserves event data. It expects the standard S07 trace constraint names;
pause publishers and use a maintenance window for the constraint update.
Do not remove existing database volumes to apply it.

Using only synthetic fixtures, run against the current stack's scoped run:

```sh
docker compose exec backend python -m s07 reset --yes
docker compose exec backend python -m s07 inject X01
docker compose exec backend python -m s07 inject X05
```

The existing CLI keeps both token formats and changes only the run ID. It prints
event IDs/topics, not payloads. This intentionally exercises ingestion policy
even though a real device should suppress forbidden tokens before publishing.
In PostgreSQL, replace `<live-run>` with `s07 run-id` output:

```sql
SELECT event_id, stage, outcome, error_message, details
FROM ingestion_trace_events WHERE run_id='<live-run>'
AND event_id IN ('s07-event-01','s07-rule-05') ORDER BY occurred_at, trace_event_id;
SELECT event_id FROM raw_events WHERE run_id='<live-run>'
AND event_id IN ('s07-event-01','s07-rule-05');
SELECT event_id FROM telemetry_events WHERE run_id='<live-run>'
AND event_id IN ('s07-event-01','s07-rule-05');
```

Expect a suppression trace for each ID and no rows in the two data queries.
Inspect ingestion logs for absence of the synthetic token. `s07 reset --yes`
clears this run's traces; other runs must remain intact. A separate MQTT observer
can confirm publication; its synthetic test capture is distinct from service logs.

W3 handoff: `EventTransformer.prepare(raw)` returns sanitized ordinary telemetry
or `None` for forbidden token-only input; the subscriber checks topic scope first.
Allowed token-only input and token-only input with missing permission remain
rejected without storage until W3's planned PR 15 provides the dedicated path.
Extra tokens on ordinary readings are still discarded even when allowed.
W3 must keep both token encodings out of ordinary raw/telemetry/log data when
adding the dedicated store. Missing permission must not silently grant collection.
W4's trace API still uses legacy UUID/event-stage filters; its read-API work must
accept safe string event IDs plus `token_suppressed` / `suppressed` filters.
Use the SQL inspection above until that API handoff is implemented.
This PR does not execute X01's `close shutter` field: shutter control and state
verification belong to W1/W4. No C01 end-to-end completion is claimed here.

## C21 numeric rejection (W2)

D-200 assigns one shared validator to W2. X21 (s07-bad-01) and X25
(s07-failure-03) both send shelf_weight with the string value "bad".
They now reject with `shelf_weight requires a finite number` before queueing
or either data insert. Traces retain each fixture's own event/run/device IDs;
invalid values are not echoed in the reason.

Both shelf_weight and customer_count accept finite JSON integers/floats at the
validation boundary. Strings (including "450"), Booleans, null, missing values,
NaN and infinity are rejected. Valid numbers such as 450 and 450.5 pass validation
without coercion. No new minimum/maximum or integer-only count policy is imposed.
C21 does not implement numeric rule processing: numeric transformation reports
`Numeric processing awaits W3 rule integration`. Valid numeric readings do not
become product-code rows while that integration is pending.

Use the Python 3.12 check commands in the C02 section below. The shared broker
suite loads X21/X25 directly from the supplied fixture file, verifies their exact
rejection reason and proves no queue/insert attempt occurs. The database suite
reuses `C02_TEST_DATABASE_URL` for its isolated Postgres harness. It checks both
IDs have zero raw/typed rows and durable rejection traces, while an unrelated
run's accepted product row remains untouched. A fresh randomly named schema per
real test supplies repeatable reset without deleting any team's run data.

Read-only inspection (after delivery to a matching scoped topic):

```sql
SELECT event_id, run_id FROM raw_events
WHERE event_id IN ('s07-bad-01', 's07-failure-03');
SELECT event_id, run_id FROM telemetry_events
WHERE event_id IN ('s07-bad-01', 's07-failure-03');
SELECT event_id, run_id, device_id, stage, outcome, error_message
FROM ingestion_trace_events
WHERE event_id IN ('s07-bad-01', 's07-failure-03')
ORDER BY occurred_at, trace_event_id;
```

Expected: no rows in either data query; message_rejected traces with the numeric
reason. These automated checks are not independent MQTT observation or Earn's
completed F-03 runtime evidence. CLI/reset and the rest of the S07 stack still
require their agreed integrations.

## C02 product ingestion (W2 implementation branch)

This branch replaces the ingestion/schema boundary with S07 product-code support.
The legacy gateway, dashboard SQL queries and runtime probe below still need W1,
W4 and W5/6 updates. The full stack is not yet an S07 end-to-end demonstration.
Valid numeric processing, W3 rule-function integration, token-only handling,
retention, generated-secret wiring and the injection/reset CLI are follow-ups.

The subscriber requires `PUBLIC_MQTT_RUN_ID` and listens at QoS 1 on
`128-354/s07/<run_id>/telemetry/+`. Each payload must have matching run/device
IDs and topic. Client IDs are `s07-<run_id>-ingestion-<index>`.
Use the fixed `synthetic-run-01` only for local fixture checks; public runs need
fresh unpredictable run IDs. The current Compose file does not set this variable.

The unchanged X02 fixture is accepted without adding `type`/`metric` or rewriting
its ID. It produces raw payload plus a typed string value `P-01`, unit `code`,
status `accepted` and NULL numeric/rule outputs. PostgreSQL reserves `FULL`,
so SQL queries must quote the agreed column as `"full"`. Raw commits first. A duplicate
source ID records `raw_duplicate` and does not attempt typed persistence again.
If typed persistence fails, raw stays committed and that ID remains missed.
Trace rows include source event/run IDs, separate from the delivery trace UUID.

### Repeatable local checks (PowerShell)

Use a Python 3.12 environment with the repository requirements installed.
The commands below assume a repo-local Python 3.12 environment at `.venv/checks`.
Install all declared requirements there first; this needs package-index access.
The development fallback used an existing dependency-equipped Python 3.12 image
when local package installation was blocked by DNS.

```powershell
$env:Path = (Join-Path (Get-Location) '.venv/checks/Scripts') + ';' + $env:Path
python --version
python -m unittest discover -s tests -p test_broker_pipeline.py -v
python -m unittest discover -s tests -p test_ingestion_database.py -v
python -m unittest discover -s tests -p test_ingestion_shutdown.py -v
python tools/project.py check
```

Database tests skip explicitly unless `C02_TEST_DATABASE_URL` is set. For an
isolated disposable Postgres (no persistent volume, random loopback-only port):

```powershell
docker run --detach --rm --name codex-s07-c02-check --publish 127.0.0.1::5432 --env POSTGRES_HOST_AUTH_METHOD=trust postgres:18.6
docker exec codex-s07-c02-check pg_isready -U postgres
$portLine = docker port codex-s07-c02-check 5432
$testPort = ($portLine -split ':')[-1]
$env:C02_TEST_DATABASE_URL = "postgresql://postgres@127.0.0.1:$testPort/postgres"
python -m unittest discover -s tests -p test_ingestion_database.py -v
docker stop codex-s07-c02-check
Remove-Item Env:C02_TEST_DATABASE_URL
```

Wait for `pg_isready` to report accepting connections before running tests.
Use a different container name if this one already exists. Each real database test
creates and removes only its own randomly named schema. The tests load X02 from
`fixtures/scenario-cases.yml`, inspect real raw/typed values, exercise concurrent
duplicate claims, and prove a typed constraint failure cannot undo raw acceptance.
This infrastructure check is not the documented C24 one-shot fault demonstration.

### Read-only inspection of an initialized S07 database

```sql
SELECT event_id, run_id, payload, observed_at, received_at
FROM raw_events WHERE event_id = 's07-event-02';
SELECT event_id, run_id, device_id, sensor_field, string_value,
       numeric_value, unit, status, low_stock, "full", observed_at
FROM telemetry_events WHERE event_id = 's07-event-02';
SELECT event_id, run_id, stage, outcome, error_message
FROM ingestion_trace_events WHERE event_id = 's07-event-02'
ORDER BY occurred_at, trace_event_id;
```

`database/init.sql` applies only to new databases. Existing Lesson 11 volumes are
not automatically migrated. Do not delete a team's database to apply this change.
The agreed run-scoped reset CLI is not implemented here. Repeated automated C02
checks reset by using fresh isolated stores/schemas, leaving other runs untouched.
A manual X02 publisher can load its payload from the fixture and use paho's
`publish.single` with the matching scoped topic, QoS 1 and the local broker.

## C24 / F-02: one-shot typed SQL write failure

This branch extends the shared `s07` CLI (D-202). Existing S07 databases need
the additive fault-control table **before running the new ingestion writer**.
In PowerShell, from the repository root:

```powershell
Get-Content database/c24-write-faults.sql -Raw | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U telemetry -d telemetry
```

This preserves event data. New databases get the table from `database/init.sql`.
Do not remove existing volumes to apply it. The separate correction to the
customer-count `full` status constraint is in the new-database initializer only;
W3's customer-count integration must handle an existing constraint separately.

Use a synthetic run with publishing paused during reset. Reset clears that run's
telemetry, raw rows, traces and fault controls. Other runs remain intact.

```sh
docker compose exec backend python -m s07 reset --yes
docker compose exec backend python -m s07 fault status
docker compose exec backend python -m s07 fault arm
docker compose exec backend python -m s07 inject X24
docker compose exec backend python -m s07 fault status
```

Initial status is `absent`; arm returns `armed`. After the write attempt it is
`consumed`. Inspect the fixed ID: one raw row, zero typed rows, and a sanitized
`database_write_failed` trace ending in `NotNullViolation`. The deliberately NULL
status causes a real SQL INSERT error, while raw was already committed. The
fixture's `write_fault` field cannot arm anything by itself.

```sh
docker compose exec backend python -m s07 fault restore
docker compose exec backend python -m s07 inject X24 --recovery
```

Restore returns `restored` and performs no replay. The failed ID stays **missed**.
Recovery publishes `s07-failure-02-fresh` at `2026-11-25T12:24:01Z`; it should have
one raw and one typed row, numeric value 450, `low_stock=true`, status `low_stock`.
Plain `inject X24` redelivers the failed ID and must not repair it. Rearming
requires another scoped reset; `fault restore` can also cancel an armed fault.
`--recovery` cannot be combined with the random `--fresh-event-id` option.

Replace `<live-run>` with `s07 run-id` output when running these read-only queries:

```sql
SELECT event_id, payload FROM raw_events
WHERE run_id = '<live-run>' AND event_id IN ('s07-failure-02','s07-failure-02-fresh');
SELECT event_id, numeric_value, status, low_stock FROM telemetry_events
WHERE run_id = '<live-run>' AND event_id IN ('s07-failure-02','s07-failure-02-fresh');
SELECT event_id, stage, error_message FROM ingestion_trace_events
WHERE run_id = '<live-run>' AND event_id IN ('s07-failure-02','s07-failure-02-fresh')
ORDER BY occurred_at, trace_event_id;
```

Finish with `s07 reset --yes`; verify both IDs absent, and fault status `absent`.
Record independent MQTT observation separately from SQL inspection. Local broker
and PostgreSQL checks do not establish browser, actuator or external broker results.

## Observe the MQTT messages (planned PR 18)

`s07 observe` is a separate MQTT client (`s07-<run_id>-observer`, QoS 1). It
subscribes to this run's telemetry, command and state topics and prints one JSON
line per message: time observed, topic, event ID and payload. It never shows a
token value. Start it before you inject, because it only sees new messages.

```powershell
# Terminal 1
docker compose exec -T backend python -m s07 observe --seconds 60 > observed.jsonl
# Terminal 2, once terminal 1 says "observing run ..."
docker compose exec backend python -m s07 inject X20
```

- `--event-id s07-trace-01` keeps one event. For a command ID, it also keeps the
  state reports that quote it as `command_event_id`.
- `--count 1` stops after the first match. The exit code is 1 if nothing was
  seen, and 2 if it never connected.
- Run one observer per run: a second one takes over the first one's client ID.
- If the broker connection drops, it says so and reconnects. Messages sent in
  between are missing from the record.

To use the public broker `test.mosquitto.org`, start a disposable stack with a new
random run ID. Use synthetic data only: anyone can read that broker.

```powershell
$env:IOT_RUN_ID = "s07-" + [guid]::NewGuid().ToString("N")
docker compose -p s07-external -f compose.yaml -f compose.external.yaml up --build --wait
docker compose -p s07-external -f compose.yaml -f compose.external.yaml exec -T backend python -m s07 observe --seconds 60 > observed.jsonl
docker compose -p s07-external -f compose.yaml -f compose.external.yaml down --volumes
```

Stop the default stack first, because both use the same ports.

## Start the stack

Run from this repository root. Use Docker with Compose v2, Python 3.12 and Node 22 for the supplied checks. The [Compose file](compose.yaml) builds the [simulator](Dockerfile), [API](backend-api/Dockerfile), [ingestion](ingestion/Dockerfile) and [frontend](frontend-web/Dockerfile). It starts the Gateway, simulator, local broker, PostgreSQL and web/API services. Published MQTT, API and web endpoints bind to loopback by default. [Group settings](group.yml) record the defaults and the [workflow guide](GITHUB-ACTIONS.md) gives the test commands. Keep the settings and documented commands aligned when customising the interface.

```sh
docker compose up --build --wait
docker compose ps
docker compose exec postgres pg_isready -U telemetry -d telemetry
docker compose exec public-broker mosquitto_pub -h localhost -t healthcheck -m ok
```

Open [the API readiness endpoint](http://127.0.0.1:18000/api/v1/health) and [the dashboard](http://127.0.0.1:18080/).

If startup fails, check `docker compose ps` and `docker compose logs gateway ingestion postgres backend`. Check the port mappings and use the browser's API requests to distinguish an empty history from a failed read. Restart with `docker compose down` followed by the startup command. This retains SQL data. For a disposable test, start with `docker compose -p s07-replay up --build --wait` and finish with `docker compose -p s07-replay down --volumes`. This erases that test project's database.

## Legacy baseline: seed synthetic data

These instructions exercise the Lesson 11 baseline.

PostgreSQL init and backend startup apply the [migrations](database/). Use **Device registration** to register `t1` and `ac1`. Wait for Gateway activation and temperature history.

To test ingestion at the Gateway output boundary, publish [the baseline temperature fixture](fixtures/baseline-temperature.json) using a fresh event UUID and current Unix timestamp in a temporary copy. On Linux or macOS a local MQTT client can publish using the following command. On Windows use the same client options with PowerShell syntax.

```sh
mosquitto_pub -h 127.0.0.1 -p 11883 -q 1 -t my-house/gw/out -f reading.json
```

## Legacy baseline: inspect readings and actuator state

Use the dashboard ON/OFF controls to check the reported actuator state, freshness and Environment feedback. The [OpenAPI page](http://127.0.0.1:18000/api/doc) documents registration and actuator endpoints. Use `GET /api/v1/actuators` to inspect status and `POST /api/v1/actuators/ac1/commands` with `{"command":"set_power","value":true}` to send the baseline command.

```sh
docker compose exec postgres psql -U telemetry -d telemetry
```

In the SQL client, substitute the emitted UUID for the example UUID in both queries.

```sql
SELECT event_id, raw_event FROM telemetry_events
WHERE event_id = 'b57c2762-e14a-40c5-96b1-7dc765304841';
SELECT event_id, metric, numeric_value, unit, observed_at FROM telemetry_events
WHERE event_id = 'b57c2762-e14a-40c5-96b1-7dc765304841';
```

The baseline stores the raw JSON envelope and transformed fields on the same PostgreSQL row. Read history at `GET /api/v1/telemetry?device_id=synthetic-probe` and traces at `GET /api/v1/traces?event_id=<UUID>`. Refresh the dashboard and inspect the temperature history. The default history window is five minutes. To observe the end-to-end device path, register `t1` and use its Gateway-generated event ID from the history endpoint instead of injecting directly at the output.

## External MQTT baseline test

Use the provided [external overlay](compose.external.yaml) in a disposable project with simulated devices and synthetic readings. Use a fresh unpredictable alphanumeric run ID for each attempt. The Gateway, ingestion and control publisher use unique run-prefixed client IDs, broker `test.mosquitto.org:1883` and QoS 1. The application input and output are `iot-class/<run-id>/gw/in` and `iot-class/<run-id>/gw/out`. Keep credentials, protected data and physical equipment off the public broker. The public connection is a test transport.

Stop the default stack to free the ports. Run these POSIX shell commands, or set `$env:IOT_RUN_ID` to a random value in PowerShell and use the equivalent environment variable expansion.

```sh
export IOT_RUN_ID="$(python -c 'import uuid; print(uuid.uuid4().hex)')"
docker compose -p s07-external -f compose.yaml -f compose.external.yaml up --build --wait
mosquitto_sub -h test.mosquitto.org -p 1883 -i "observe-${IOT_RUN_ID}" -q 1 -t "iot-class/${IOT_RUN_ID}/gw/out" -v
```

With the independent subscriber running, register `t1` and wait for its telemetry envelope. Match an observed UUID to the raw JSON, typed SQL and dashboard API results using the queries above. In a second terminal, a direct ingestion probe can publish a fresh fixture with `mosquitto_pub -h test.mosquitto.org -p 1883 -i "inject-${IOT_RUN_ID}" -q 1 -t "iot-class/${IOT_RUN_ID}/gw/out" -f reading.json`. Identify which observations came from the Gateway and which came from the injector. Record broker, topic, UUID, raw/SQL/UI results and limitations in group-answer YAML. Stop the independent subscriber and run `docker compose -p s07-external -f compose.yaml -f compose.external.yaml down --volumes` at the end of this disposable test. The local CI run uses the local broker.

## AWS Shop transport

For the assessed prototype, adapt the application-side transport to `test.mosquitto.org:1883` with QoS 1 and UTF-8 JSON. Set a fresh synthetic run ID and use `128-354/s07/{run_id}/telemetry/{device_id}`, `128-354/s07/{run_id}/command/{device_id}` and `128-354/s07/{run_id}/state/{device_id}`. Assign each participant a distinct `s07-{run_id}-{role}` client ID. Use the observer role to subscribe independently to the scoped topics and record topic, timestamp, payload and event ID. The external baseline above continues to use its `iot-class/<run-id>/gw/out` topic.

Document the prototype injection, raw and processed lookups, 390 px browser view, authorised command, separate reported state referencing the command ID, and run-scoped reset. Use the [synthetic cases](fixtures/scenario-cases.yml) and preserve the observables when adapting the baseline.

## Project materials

- [Simulator configuration](configurations/) and source for [devices](devices/), [sensors](sensors/), [actuators](actuators/), [Environment](environment/), [Gateway](gateway/), [ingestion](ingestion/), [API](backend-api/) and [dashboard](frontend-web/)

- [Student guide](STUDENT-GUIDE.md), [scenario stories](SCENARIO.md), [synthetic cases](fixtures/scenario-cases.yml) and [rubric](RUBRIC.md)
- [AI evidence guide](AI-EVIDENCE.md) and [YAML schemas and examples](template/)
- [GitHub Actions guide](GITHUB-ACTIONS.md), [PR workflow](.github/workflows/check-project.yml) and [merge workflow](.github/workflows/build-submission.yml)
- [Device dependencies](requirements.txt), [API dependencies](backend-api/requirements.txt), [ingestion dependencies](ingestion/requirements.txt), [CI dependencies](requirements-ci.txt) and [baseline tests](tests/)
- [Student validation](tools/validate.py) and [build, runtime and ZIP command](tools/project.py). The merge generates `evidence/run.yml`, `evidence/runtime.yml` and `evidence/tests.yml`.
