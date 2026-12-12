# Lesson 11 browser dashboard

Nginx serves the dashboard on port 80 inside Compose and publishes at <http://localhost:18080/> by default. It proxies `/api/` to the backend, directly available at <http://localhost:18000/>. Start from the student repository root with `docker compose up --build -d`. Host ports can be changed with `LESSON11_WEB_PORT` and `LESSON11_API_PORT`; MQTT defaults to loopback port `11883`.

## Existing dashboard controls

The existing **Device registration** section loads supported devices and saved registrations. It starts empty; select a supported sensor or actuator and submit the form. Registration persists in PostgreSQL. Do not use CLI or code to register devices.

In **Manual actuator control**, use the ON/OFF controls after Gateway activation. The interface distinguishes saved registration, activation and observed actuator state. A command acknowledgement does not confirm application; the actuator must report the result. State reports arrive every five seconds and become stale after fifteen seconds or disconnection. A command times out after ten seconds without matching status. Environment delivery shows pending, synced or unknown. Environment computes the simulated readings; no automatic control rules run.

The dashboard shows stored telemetry and the Traces view supports filtering and stage inspection. Existing telemetry and registration persistence, as well as actuator/Environment restart behavior, are described in the parent [starter README](../README.md).

## Planned PR 08 removal

The personal-record controls, actor selector, bundled demo credentials and personal-access script have been removed. Telemetry, registration, actuator controls and traces remain available for their owners to adapt to SHOP-01.

The frontend embeds no operator credential. Planned PRs 16 and 20 provide the phone dashboard and operator controls; planned PR 17 provides backend authorization. The remaining Lesson 11 controls are not evidence of completed S07 command authorization.

Run `node --test tests/test_frontend_smoke.mjs` from the repository root to verify that the remaining pages reference packaged assets and valid local navigation targets.
