# Scenario S07 · AWS Shop

Group 09's prototype of a small shop, **SHOP-01**. Synthetic sensors report a camera token, product selections, shelf weight and customer count. Staff can close the camera shutter, show a product, switch on the shelf indicator and show "full" at the entrance. All data is synthetic: no images, faces or real people.

The source baseline is the IoT Lesson 11 practical at course repository commit `c12a023caf30fb917d59215850617c53470d53b1`. The [scenario](SCENARIO.md) lists the stories, and [DECISIONS.md](DECISIONS.md) explains our choices.

## Contents

1. [Clean start](#1-clean-start)
2. [How the data flows](#2-how-the-data-flows)
3. [Trace one reading (C20)](#3-trace-one-reading-c20)
4. [Inspect an event](#4-inspect-an-event)
5. [Run the cases](#5-run-the-cases)
6. [Send a command](#6-send-a-command)
7. [Reset the run](#7-reset-the-run)
8. [Failure runbook (F-01 to F-04)](#8-failure-runbook-f-01-to-f-04)
9. [Use the public broker](#9-use-the-public-broker)
10. [Tests](#10-tests)
11. [Limits, security and troubleshooting](#11-limits-security-and-troubleshooting)
12. [Project materials](#12-project-materials)

Commands are for PowerShell, run from the repository root. Every line that starts with `docker compose` also works unchanged in a POSIX shell.

## 1. Clean start

You need Docker with Compose v2. Python 3.12 and Node 22 are needed only for the tests.

```powershell
docker compose down --volumes
docker compose up --build --wait
docker compose ps
```

`down --volumes` **deletes this project's database and secrets**. Leave it out to keep your data.

Expected: nine services are running. `secrets-init` is not listed, because it stops after creating the database password, the operator token and the run ID in a private volume. Nothing secret is in the repository.

| Open | Address |
|---|---|
| Dashboard | http://127.0.0.1:18080/ |
| Health check | http://127.0.0.1:18080/api/v1/health |
| API documentation | http://127.0.0.1:18000/api/doc |

To use other ports, set `LESSON11_WEB_PORT`, `LESSON11_API_PORT` or `LESSON11_MQTT_PORT` before starting. To run a second, disposable copy, add `-p <name>` to every `docker compose` command and choose other ports.

## 2. How the data flows

```text
SHOP-01 sensors -> private MQTT -> gateway -> application broker -> ingestion -> raw_events -> rules -> telemetry_events -> API -> dashboard
dashboard / API -> application broker -> gateway -> SHOP-01 actuators -> state report -> back the same way
```

The application broker is the local `public-broker` service, or `test.mosquitto.org` (section 9). Messages are JSON at QoS 1 on these topics:

| Channel | Topic |
|---|---|
| Telemetry | `128-354/s07/{run_id}/telemetry/SHOP-01` |
| Command | `128-354/s07/{run_id}/command/SHOP-01` |
| State | `128-354/s07/{run_id}/state/SHOP-01` |

Client IDs follow `s07-{run_id}-{role}`. The run ID is generated at the first start; `docker compose exec backend python -m s07 run-id` prints it. Ingestion ignores other runs.

Rules: shelf weight **below 500 g** is `low_stock`, a customer count of **10 or more** is `full`, and an allowed token is erased once it is **older than 24 hours**.

## 3. Trace one reading (C20)

This follows fixture X20 (`s07-trace-01`, 450 g) with one event ID all the way through.

Terminal 1, the independent MQTT observer:

```powershell
docker compose exec -T backend python -m s07 observe --seconds 60 --event-id s07-trace-01
```

Terminal 2, once terminal 1 says `observing run ...`:

```powershell
docker compose exec backend python -m s07 inject X20
```

Then compare the same event ID in each place:

| Place | How | Expected |
|---|---|---|
| MQTT | terminal 1 | one message, value 450, unit `g` |
| Raw | section 4, query 1 | one row with the same payload |
| SQL | section 4, query 2 | one row: 450, `g`, `low_stock` |
| API | http://127.0.0.1:18080/api/v1/telemetry?event_id=s07-trace-01 | one item with the same value, unit, status and time |
| Dashboard | http://127.0.0.1:18080/, **Event lookup**, search for `s07-trace-01` | the same ID, 450 g and `LOW_STOCK`; the time is shown in your time zone |

To see the phone view, open the browser's developer tools (F12), switch on the device toolbar (Ctrl+Shift+M) and set the width to 390. The page must not scroll sideways.

The **Latest readings** cards show SHOP-01's own newest readings and refresh every 5 seconds. A fixture has an older date, so find it with **Event lookup**.

The observer never shows token values, so its output can be saved as evidence. `--count 1` stops it after the first match, and `--event-id` with a command ID also keeps the state reports that quote it. Run one observer at a time.

## 4. Inspect an event

These queries only read. Replace the event ID as needed.

```powershell
docker compose exec -T postgres psql -U telemetry -d telemetry -c "SELECT event_id, payload, observed_at, received_at FROM raw_events WHERE event_id = 's07-trace-01'"
docker compose exec -T postgres psql -U telemetry -d telemetry -c "SELECT event_id, sensor_field, numeric_value, string_value, unit, status, observed_at FROM telemetry_events WHERE event_id = 's07-trace-01'"
docker compose exec -T postgres psql -U telemetry -d telemetry -c "SELECT stage, outcome, error_message FROM ingestion_trace_events WHERE event_id = 's07-trace-01' ORDER BY occurred_at, trace_event_id"
```

1. **Raw:** the accepted message. Fields that are not part of the reading, such as the failure instructions in X24, are left out.
2. **SQL:** the typed value after the rules.
3. **Trace:** every step, including why a message was rejected or suppressed.

The API gives the same through `/api/v1/telemetry?event_id=...` and `/api/v1/traces?event_id=...`. Without an event ID, the telemetry history covers the last five minutes, so most fixtures (dated 2026-11-25) appear only when you ask for their ID.

## 5. Run the cases

`inject` sends a fixture from [scenario-cases.yml](fixtures/scenario-cases.yml) and prints its event ID:

```powershell
docker compose exec backend python -m s07 inject X07
docker compose exec backend python -m s07 inject X07 --value 500
```

`--value` sends the value next to a limit. It is added to the event ID, so the second line sends `s07-rule-07-500`.

| Case | Send | Event ID | Expected |
|---|---|---|---|
| C01 | `inject X01`, then command `close shutter` | `s07-event-01` | trace `token_suppressed`, no raw or SQL row; shutter `closed`, no further token |
| C02 | `inject X02`, then command `show P-01` | `s07-event-02` | `P-01`, `accepted`; display `showing P-01` |
| C03 | `inject X03`, then command `turn indicator on` | `s07-event-03` | 450 g, `low_stock`; indicator `on` |
| C04 | `inject X04`, then command `show full` | `s07-event-04` | 10 persons, `full`; entrance display `full` |
| C05 | command `close shutter`, then `inject X05` | `s07-rule-05` | trace `token_suppressed`, no raw or SQL row |
| C06 | `inject X06` | `s07-rule-06` | `P-01`, `accepted` |
| C07 | `inject X07` | `s07-rule-07` | 450 g, `low_stock` |
| C07 boundary | `inject X07 --value 500` | `s07-rule-07-500` | 500 g, `normal` |
| C08 | `inject X08` | `s07-rule-08` | 10 persons, `full` |
| C08 boundary | `inject X08 --value 9` | `s07-rule-08-9` | 9 persons, `normal` |
| C09 | `inject X09` | `s07-rule-09` | trace `token_expired`, stored nowhere |
| C09 boundary | `inject X09 --value 23` | `s07-rule-09-23` | stored in `feature_tokens` only |
| C21 | `inject X21` | `s07-bad-01` | trace `message_rejected` with a reason, no raw or SQL row |

C20 is in section 3, C22 in section 6, and C23 to C26 in section 8.

On the dashboard, **Event lookup** finds every event that has a SQL row, with the same value and status. For P-01 it also shows the product's name and description (C06). Events without a row (C01, C05, C09, C21) are on the **Traces** page: enter the event ID, or choose `suppressed` under Outcome.

For the commands in C01 to C05, use the buttons on the dashboard or the command line (section 6). The card then shows the reported state, such as `closed (fresh)`.

### Show a token being erased (C09)

X09 is already 25 hours old when it arrives, so it is never stored. To see a stored token being erased, store one that is 23 hours old and make it two hours older:

```powershell
docker compose exec backend python -m s07 inject X09 --value 23
docker compose exec -T postgres psql -U telemetry -d telemetry -c "SELECT event_id, observed_at FROM feature_tokens WHERE event_id = 's07-rule-09-23'"
docker compose exec -T postgres psql -U telemetry -d telemetry -c "UPDATE feature_tokens SET observed_at = observed_at - interval '2 hours' WHERE event_id = 's07-rule-09-23'"
```

The retention job runs every minute. Repeat the `SELECT` after a minute: the row is gone.

## 6. Send a command

Commands need the generated operator token. The backend checks it before it reads the command. This prints the token:

```powershell
docker compose exec backend python -m s07 token
```

### On the dashboard

1. Open http://127.0.0.1:18080/ and go to **Actuator controls**.
2. Paste the token into **Operator token**. The buttons stay disabled without it.
3. Press a button, such as **Close shutter**.
4. Check the card: **Reported state** changes to `closed (fresh)`, and **Source command ID** is the same as **Command event ID**.
5. Press **Clear token** when you are done. The page does not store the token.

### On the command line

```powershell
$token = docker compose exec -T backend python -m s07 token
$commands = "http://127.0.0.1:18080/api/v1/actuators/SHOP-01/commands"
Invoke-RestMethod -Method Post -Uri $commands -Headers @{ Authorization = "Bearer $token" } -ContentType "application/json" -Body '{"command":"close shutter","event_id":"s07-command-01"}'
```

In a POSIX shell:

```sh
token=$(docker compose exec -T backend python -m s07 token)
curl -X POST -H "Authorization: Bearer $token" -H "Content-Type: application/json" -d '{"command":"close shutter","event_id":"s07-command-01"}' http://127.0.0.1:18080/api/v1/actuators/SHOP-01/commands
```

| Command | Actuator | Reported state |
|---|---|---|
| `close shutter` | camera shutter | `closed` |
| `show P-01` | product display | `showing P-01` |
| `turn indicator on` | shelf indicator | `on` |
| `show full` | entrance display | `full` |

The answer is 202 with the `command_event_id`. That means the broker accepted the command, not that the device did it. The device sends a separate state report with its own event ID and the same `command_event_id` (C22). See it on the dashboard, at http://127.0.0.1:18080/api/v1/actuators, or with `s07 observe --event-id s07-command-01`.

Without the token the answer is 401, and without the operator role 403. Leave out `event_id` to get a generated one. A repeated ID does not send the command twice. The [backend guide](backend-api/README.md) has every status code and the token rotation steps.

Never put the token in a file, a URL or an MQTT message.

## 7. Reset the run

```powershell
docker compose stop sensors
docker compose exec backend python -m s07 reset --yes
docker compose restart environment backend
docker compose up --wait
```

`reset` deletes only the live run's rows: raw, SQL, traces, tokens and the F-02 fault. Other runs stay. Restarting `environment` opens the shutter and restores the starting values, and restarting `backend` clears the command history. The last line waits until everything is healthy and starts the sensors again.

`s07 reset --yes` alone is enough before you repeat a fixture that involves no command.

## 8. Failure runbook (F-01 to F-04)

Before each one, run `docker compose exec backend python -m s07 reset --yes`, then check with queries 1 and 2 of section 4 that the event ID has no rows. Start the observer (section 3) with that event ID if you need the MQTT record. Afterwards, reset and run it again: the result must be the same.

### F-01: the same message arrives twice (C23)

```powershell
docker compose exec backend python -m s07 inject X23 --repeat 2
```

Expected for `s07-failure-01`: two messages on MQTT, **one** raw row, **one** SQL row (450 g, `low_stock`), and a trace with `raw_duplicate`.

### F-02: one SQL write fails (C24)

```powershell
docker compose exec backend python -m s07 fault arm
docker compose exec backend python -m s07 inject X24
docker compose exec backend python -m s07 fault status
```

Expected for `s07-failure-02`: one raw row, **no** SQL row, a trace with `database_write_failed`, and fault status `consumed`.

Restore writes, then send a new event:

```powershell
docker compose exec backend python -m s07 fault restore
docker compose exec backend python -m s07 inject X24 --recovery
```

Expected: `s07-failure-02-fresh` has one raw and one SQL row. `s07-failure-02` still has no SQL row. It counts as **missed**, because nothing is replayed automatically (D-015).

### F-03: an invalid number arrives (C25)

```powershell
docker compose exec backend python -m s07 inject X25
```

Expected for `s07-failure-03`: no raw row, no SQL row, and a trace with `message_rejected` and the reason `shelf_weight requires a finite number`.

### F-04: the database cannot be read (C26)

```powershell
docker compose exec backend python -m s07 inject X26
docker compose stop postgres
```

Open http://127.0.0.1:18080/api/v1/telemetry?event_id=s07-failure-04. Expected: HTTP 503 with `Telemetry data is temporarily unavailable.` and no internal details. It can take up to 10 seconds.

On the dashboard, the cards say `Reading unavailable.`, and **Event lookup** for `s07-failure-04` says `Event lookup temporarily unavailable (HTTP 503)`.

```powershell
docker compose start postgres
docker compose up --wait
```

Open the same address again. Expected: the same event, 450 g, `low_stock`. The dashboard recovers by itself, and **Event lookup** finds the event again.

## 9. Use the public broker

This sends the same messages through `test.mosquitto.org:1883`. **Anyone can read that broker**, so use synthetic data only and a new random run ID every time. Stop the default stack first, because both use the same ports.

```powershell
docker compose stop
$env:IOT_RUN_ID = "s07-" + [guid]::NewGuid().ToString("N")
docker compose -p s07-external -f compose.yaml -f compose.external.yaml up --build --wait
docker compose -p s07-external -f compose.yaml -f compose.external.yaml exec -T backend python -m s07 observe --seconds 60
```

In a second terminal, set the same `IOT_RUN_ID` and use `docker compose -p s07-external -f compose.yaml -f compose.external.yaml` in front of the commands from sections 3 to 8. Remove the stack when you are done:

```powershell
docker compose -p s07-external -f compose.yaml -f compose.external.yaml down --volumes
Remove-Item Env:IOT_RUN_ID
```

The public broker is sometimes down. `observe` then ends with an error and exit code 2, instead of reporting that it saw nothing (exit code 1).

## 10. Tests

Install Python 3.12 and Node 22 first. Create a separate Python environment once:

```powershell
py -3.12 -m venv .venv
```

If that line fails, Python 3.12 is missing; do not go on with another version. Then:

```powershell
.venv\Scripts\Activate.ps1
python --version
python -m pip install -r requirements-ci.txt
python tools/project.py install
python -m unittest discover -s tests
node --test tests/test_frontend_smoke.mjs
```

`python --version` must say 3.12.

Tests that need a database are skipped unless you give them a disposable one:

```powershell
docker run --detach --rm --name s07-testdb --publish 127.0.0.1:25432:5432 --env POSTGRES_HOST_AUTH_METHOD=trust postgres:18.6
$env:C02_TEST_DATABASE_URL = "postgresql://postgres@127.0.0.1:25432/postgres"
$env:REGISTRATION_TEST_DATABASE_URL = $env:C02_TEST_DATABASE_URL
$env:IDENTITY_TEST_DATABASE_URL = $env:C02_TEST_DATABASE_URL
do { Start-Sleep 1 } until ((docker exec s07-testdb pg_isready -h 127.0.0.1 -U postgres) -match "accepting")
python -m unittest discover -s tests
docker stop s07-testdb
Remove-Item Env:C02_TEST_DATABASE_URL, Env:REGISTRATION_TEST_DATABASE_URL, Env:IDENTITY_TEST_DATABASE_URL
```

Never use the stack's own database here.

`python tools/project.py check` runs the pull request checks, evidence files included. After a merge, CI runs `python tools/project.py runtime`: it starts a disposable stack and traces X20 and one SHOP-01 reading to the dashboard API ([workflow guide](GITHUB-ACTIONS.md)).

## 11. Limits, security and troubleshooting

| Limit | Value |
|---|---|
| MQTT publish acknowledged | 2 s for a command, 10 s for `inject` |
| Command without a matching state report | `timed_out` after 10 s |
| Reported state | `stale` after 15 s or after a reconnect; it is then the last known state |
| Token retention | 24 hours, checked every minute and at start |
| Telemetry history without an event ID | last 5 minutes |

**Security**
- Tokens marked as not allowed are dropped at the device and again at ingestion (D-013). Allowed ones are kept only in `feature_tokens`, never in the raw table, SQL telemetry, traces or logs (D-013b).
- The brokers accept anonymous clients. The operator check protects our API, not a message sent straight to the broker (D-014).
- Ports are published on this computer only (`127.0.0.1`).

**If something fails**
- **Startup:** run `docker compose ps` and `docker compose logs gateway ingestion postgres backend`.
- **A port is in use:** set the port variables from section 1.
- **No readings:** check `docker compose logs sensors gateway`. An empty history is a 200 with no items; a failed read is a 503.
- **Database errors after an update:** `database/init.sql` runs only on a new volume. Either start clean (section 1), or keep the data and apply the upgrades:

```powershell
Get-Content database/c24-write-faults.sql -Raw | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U telemetry -d telemetry
Get-Content database/c05-token-suppression.sql -Raw | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U telemetry -d telemetry
Get-Content database/c09-token-retention.sql -Raw | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U telemetry -d telemetry
```

## 12. Project materials

- Source: [configuration](configurations/), [devices](devices/), [sensors](sensors/), [actuators](actuators/), [environment](environment/), [gateway](gateway/), [ingestion](ingestion/), [API](backend-api/), [dashboard](frontend-web/), [database](database/) and the [`s07` tool](tools/s07/)
- Course: [student guide](STUDENT-GUIDE.md), [scenario](SCENARIO.md), [synthetic cases](fixtures/scenario-cases.yml), [rubric](RUBRIC.md), [AI evidence guide](AI-EVIDENCE.md) and [YAML schemas](template/)
- CI: [workflow guide](GITHUB-ACTIONS.md), [pull request check](.github/workflows/check-project.yml), [submission build](.github/workflows/build-submission.yml), [validation](tools/validate.py) and [build and runtime command](tools/project.py)
- Settings: [group settings](group.yml) and dependencies for the [devices](requirements.txt), [API](backend-api/requirements.txt), [ingestion](ingestion/requirements.txt) and [CI](requirements-ci.txt)
