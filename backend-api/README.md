# Lesson 11 backend API

FastAPI serves the APIs on internal port `8000`; Compose publishes it at <http://localhost:18000/> by default. Nginx serves the dashboard at <http://localhost:18080/> and proxies `/api/` requests to FastAPI. API docs are `/api/doc`, OpenAPI JSON is `/api/openapi.json`. Compose sets `DATABASE_URL` and `PUBLIC_MQTT_HOST`/`PUBLIC_MQTT_PORT`. Startup applies registration.sql and the additive, seed-free auth.sql before readiness. Existing telemetry/registrations are preserved. Legacy personal-record tables, if present in an old volume, are neither queried nor exposed; this upgrade does not destructively drop them. Do not delete volumes to apply it.

## Existing registration, actuator and telemetry APIs

The registration table starts empty. `GET /api/v1/devices/catalogue` provides supported IDs and capabilities; it is an allow-list, not authentication. Register through the browser's **Device registration** form, which posts to `POST /api/v1/registrations`. Other service interfaces include `GET /api/v1/registrations`, `GET /api/v1/registrations/snapshot`, and `POST /api/v1/gateway/activation`. Do not use CLI or source edits to register devices.

`GET /api/v1/actuators` reports command and observed status. `POST /api/v1/actuators/{device_id}/commands` accepts `{"command":"set_power","value":true}` or `false` for a registered actuator. A `202` indicates publication accepted, not application; use observed status/freshness. Actuators report every five seconds; status is stale after fifteen seconds or disconnection, and commands time out after ten seconds without a matching report. Environment feedback retries every two seconds with a two-second timeout. There are no automatic control rules.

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

**Remaining integration:** planned PR 17 must provision the generated operator secret as a digest with the operator scope and attach this check to command routes. This PR does not claim existing command routes are secured. Token rotation/provisioning and the SHOP-01 read API are separate work. SHA-256 suits a randomly generated high-entropy bearer token, not a human password.
