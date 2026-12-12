# Lesson 11 backend API

FastAPI serves the APIs on internal port `8000`; Compose publishes it at <http://localhost:18000/> by default. Nginx serves the dashboard at <http://localhost:18080/> and proxies `/api/` requests to FastAPI. API docs are `/api/doc`, OpenAPI JSON is `/api/openapi.json`. Compose sets `DATABASE_URL` and `PUBLIC_MQTT_HOST`/`PUBLIC_MQTT_PORT`. Startup applies registration.sql and the additive, seed-free auth.sql before readiness. Existing telemetry/registrations are preserved. Legacy personal-record tables, if present in an old volume, are neither queried nor exposed; this upgrade does not destructively drop them. Do not delete volumes to apply it.

## Existing registration, actuator and telemetry APIs

The registration table starts empty. `GET /api/v1/devices/catalogue` provides supported IDs and capabilities; it is an allow-list, not authentication. Register through the browser's **Device registration** form, which posts to `POST /api/v1/registrations`. Other service interfaces include `GET /api/v1/registrations`, `GET /api/v1/registrations/snapshot`, and `POST /api/v1/gateway/activation`. Do not use CLI or source edits to register devices.

`GET /api/v1/actuators` now returns the four SHOP-01 actuator projections; it does not require a Lesson 11 registration. Command requests use the operator-only endpoint documented below. Legacy registration routes remain available for the separate read-API/dashboard transition.

Telemetry remains read-only at `/api/v1/telemetry` and `/api/v1/telemetry/latest`; `/api/v1/traces` exposes ingestion traces and `/api/v1/health` reports health. Existing synthetic telemetry, traces, registration and control APIs remain public in this local demo and do not expose personal records. Existing ingestion database failures are traced and not retried/replayed.

## Authentication handoff (planned PR 08)

The personal-record routes, UI, preset credentials, fixture seeding and associated teaching policies have been removed under D-011b. Removed endpoints return 404. Authentication remains independent of that feature.

`request.app.state.identity` is a `BearerIdentity` backed by `IdentityRepository`. Raymond can enforce a scope in a route with:

```python
actor = request.app.state.identity.require(
    request.headers.getlist("authorization"), "operator")
```

This resolves each request afresh: missing/invalid/ambiguous credentials produce 401; a known actor without the required stored scope produces 403; database failure produces a safe 503. The method returns an immutable Actor containing actor_id and named scopes. Header roles or request bodies do not grant permissions. Raw credentials are hashed before repository lookup and never stored in these tables or logged by this core.

`database/auth.sql` creates `auth_actors(actor_id UUID, credential_digest TEXT UNIQUE)` and `auth_actor_scopes(actor_id UUID, scope TEXT)`. Only lower-case SHA-256 digests are accepted; an actor can have zero or more named scopes. The initializer inserts no actor or token. Old demo-actor rows cannot authenticate through these new tables. Scope revocation takes effect on the next request.

## Operator commands (planned PR 17, implemented by Timila / W2)

Default backend startup reads the generated 64-character hexadecimal secret at `/run/s07-secrets/operator_token` (override only with `OPERATOR_TOKEN_FILE`). The application stores its SHA-256 digest against a stable generated-operator actor, and grants operator scope only when that actor is first created. Repeated startup updates the digest for rotation without duplicating actors, changing unrelated actors, or restoring a revoked scope. A missing/malformed secret or database failure fails startup closed. No new credential is committed or embedded in the frontend.

The auth schema alone remains seed-free; provisioning is a separate startup step. If the file changes, restart the backend to register its new digest. The old token then stops resolving. A deliberate scope revocation remains effective after restart; administrators must explicitly restore the scope if desired. This is provisioning for a randomly generated bearer secret, not password storage.

### HTTP request and response

`POST /api/v1/actuators/SHOP-01/commands` requires `Authorization: Bearer <generated operator token>` and JSON:

```json
{"command":"close shutter","event_id":"s07-command-01"}
```

Supported commands: `close shutter`, `show P-01`, `turn indicator on`, `show full`. `event_id` is optional; if omitted the backend generates a UUID. Supplied IDs must be 1-64 letters, digits or dashes. The backend creates the UTC timestamp and uses the configured run ID. Do not send role, run_id, device_id, timestamp or bearer token in the JSON body. Caller-supplied privilege fields are rejected.

Example accepted response (202):

```json
{"command_event_id":"s07-command-01","state":"pending"}
```

Authentication happens before body parsing or command processing. Missing, unknown or ambiguous credentials return 401; a recognized actor without operator scope returns 403. Invalid authorized requests return 400, unknown devices 404, pending/conflicting/replayed IDs 409, and unavailable identity/MQTT dependencies a safe 503. A 202 means the broker acknowledged publication, or a matching device report already proved application. It does not by itself mean the actuator applied the command. A fast device confirmation can produce state `observed` in the 202 response.

### Transport and observed state

The backend publishes QoS 1, non-retained JSON on `128-354/s07/{run_id}/command/SHOP-01` with event_id, run_id, device_id, UTC timestamp, supported command and server-set role=operator. No bearer credential is sent to MQTT. The gateway and device path is supplied by BMK's merged PR #25.

The backend subscribes to `128-354/s07/{run_id}/state/SHOP-01` and waits for subscription acknowledgement before accepting publications, including after reconnect. It ignores retained/wrong-topic input and validates run/device, safe IDs, timestamp, known actuator/state pairs and a separate state event ID. `command_event_id` must match a pending command, and the actuator/state must match that command before it becomes `observed`. A mismatched report may be a valid independent observation, but it cannot confirm the pending command. The backend does not publish a state report itself.

`GET /api/v1/actuators` remains a public read of safe status metadata:

```json
{"actuators":[{"device_id":"SHOP-01","actuator":"camera shutter","observed":{"state":"unknown","report":null,"received_at":null},"command":null}]}
```

The real response contains all four actuator entries. After a report, observed.report contains its source envelope (including event_id and command_event_id); command contains command_event_id, command, requested_at and state. Commands time out after 10 seconds when inspected or receiving a report. Observations become stale after 15 seconds or a transport disconnect/reconnect. A new live report is required after reconnect. Since devices report on commands rather than heartbeats, a stale observation is the last known state, not evidence that the physical state reversed.

### Retries and reset

Recent command IDs and state IDs are bounded to 256 each in memory. Repeating the same command/event_id returns the existing result without publishing again after acknowledgement. A simultaneous duplicate while its first publication is awaiting acknowledgement returns 409. Reusing an ID for another command returns 409. Failed/timed-out IDs are not automatically retried: use a fresh event_id after restoring transport. These guarantees cover recent IDs in the current process, not durable deduplication across backend restarts.

For a repeatable synthetic run: stop sensors, run `s07 reset --yes` in the backend to clear scoped data, restart environment to restore the shutter/display/occupancy seed, restart backend to clear transient command state, wait for health, then start sensors. Keep database and secret volumes. Backend restart preserves auth actors and scope revocations. `s07 reset` alone intentionally does not reset physical simulation or backend memory.

Planned PR 20 owns dashboard controls using this JSON contract. Raymond's telemetry read API is supplied by merged PR #30; frontend controls and final public-broker/phone evidence remain separate. The anonymous broker limitation in D-014 is unchanged: backend HTTP authorization does not authenticate direct MQTT publishers or state reports. An authenticated broker is a future improvement.
