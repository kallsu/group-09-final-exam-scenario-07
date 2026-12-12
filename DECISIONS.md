# Decision log · Group 09 · S07

Every project-level decision, with its justification. Add an entry in the same PR that implements the decision. Never delete an entry: if a decision changes, add a new one and mark the old one `Superseded by D-NNN`.

## Entry format

```
## D-NNN: <short title>
- Status: Proposed | Accepted | Superseded by D-NNN
- Owner: <workstream / student>   Date: YYYY-MM-DD   PR: #<n>
- Context: what problem or ambiguity forced a choice (cite SCENARIO.md / RUBRIC.md / fixture IDs).
- Options considered: A) … B) … C) …
- Decision: the option chosen.
- Justification: why this option beats the others for THIS project and rubric.
- Trade-off accepted: what we give up.
- Verified by: test, command or fixture case that proves it works (or "n/a" for process decisions).
```

---

## D-001: Split work by the course's workstreams, merging W5 and W6
- Status: Accepted · Owner: team · Date: 2026-12-10
- Context: `fixtures/scenario-cases.yml` defines 6 workstreams (W1–W6); we are 5 people. The viva fails anyone who "cannot identify their own contribution".
- Options considered: A) course workstreams with W5+W6 merged; B) vertical slices by user story; C) custom split.
- Decision: A.
- Justification: matches the course's own structure, so ownership is easy to show. W1–W4 each carry exactly one failure case (F-01..F-04), which maps one-to-one to `debugging.yml` contributors. W5 and W6 share the same cases (C20, C30) and both are cross-cutting. Vertical slices would make all 5 edit the same ingestion, schema and dashboard files, causing conflicts and blurry ownership.
- Trade-off accepted: each person goes deep on one pipeline stage only. Breadth comes from D-003 and D-004.
- Verified by: n/a (process).

## D-002: Two integrators, owning W5/6 and W2
- Status: Accepted · Owner: team · Date: 2026-12-10
- Context: someone must own `main`, merges and cross-slice consistency.
- Options considered: A) shared via PR review only; B) one integrator; C) two integrators.
- Decision: C. The integrator owns W5/6 (README, clean start, CI probe, evidence assembly, cost); the co-integrator owns W2 (ingestion and raw store).
- Justification: W5/6 touches every slice, so it is natural for whoever assembles the final submission. W2 is where the shared data contract is enforced, so its owner guards the contract. Two people avoid a single bottleneck on a rushed timeline.
- Trade-off accepted: the integrators carry extra coordination load on top of a workstream.
- Verified by: n/a (process).

## D-003: PR reviews follow the data flow downstream
- Status: Accepted · Owner: team · Date: 2026-12-10
- Context: the viva asks every student about data flow across the whole system.
- Options considered: A) downstream chain (W1→W2→W3→W4→W5/6→W1); B) any free member; C) round-robin.
- Decision: A.
- Justification: each reviewer learns one interface from both sides (what they consume and what their neighbour produces), which is exactly the data-flow knowledge the viva tests. "Any free member" tends to concentrate reviews on 1–2 people.
- Trade-off accepted: a reviewer may be blocked on their own work. The integrators can step in as backup reviewers.
- Verified by: n/a (process).

## D-004: Detailed PRs with a "Design rationale" section and this decision log
- Status: Accepted · Owner: team · Date: 2026-12-10
- Context: the professor quizzes everyone on everything, and `STUDENT-GUIDE.md` asks us to "record design choices and trade-offs" but to "keep viva notes out of the repository and ZIP".
- Options considered: A) existing PR template only; B) template plus a rationale section plus this log; C) committed Q&A notes.
- Decision: B. Q&A rehearsal lists stay outside the repo.
- Justification: the existing template records *what* was done, not *why*, and the viva asks why. Rationale is explicitly requested; committed viva notes are explicitly forbidden, so C is ruled out.
- Trade-off accepted: writing PRs takes longer. The agents draft them; the humans review.
- Verified by: n/a (process).

## D-005: Phase 0 shared contract before parallel work
- Status: Accepted · Owner: integrators · Date: 2026-12-10
- Context: the fixtures contradict the starter code (event_id is not a UUID, ISO vs Unix timestamps, new metrics have no typed column, raw and SQL share one row, the topic namespace is not implemented).
- Options considered: A) integrators land a contract PR first; B) everyone starts and adapts later; C) whole-team design meeting.
- Decision: A, reviewed by all 5.
- Justification: without a single contract, W1 would publish formats that W2 rejects, and we would only find out at integration, when a rushed project has no time left to fix it. Review by all 5 keeps shared understanding without a long meeting.
- Trade-off accepted: coding waits until the contract PR merges; meanwhile everyone reads their area and drafts issues.
- Verified by: the contract PR's tests and fixture mapping.

## D-006: Owners draft their own evidence; the integrator assembles
- Status: Accepted · Owner: team · Date: 2026-12-10
- Context: `group-answer.yml`, `debugging.yml` and `cost-benefit.yml` are shared files; the peer review and viva reward verifiable personal contribution.
- Options considered: A) owners draft, integrator assembles; B) the integrator writes everything.
- Decision: A.
- Justification: `debugging.yml` records a `student_id` per failure case, so authorship should be real. Spreading authorship gives everyone evidence they wrote and understand, and avoids an integrator bottleneck at the evidence step.
- Trade-off accepted: shared YAML files may need merge coordination. The integrator merges them last.
- Verified by: `python tools/project.py check`.

## D-007: AI agents are allowed; each person logs their own material AI use
- Status: Accepted · Owner: team · Date: 2026-12-10
- Context: `AI-EVIDENCE.md` describes browser chatbots for preparation; the professor has separately permitted agents. The validator requires AI entries, and the viva excludes AI.
- Decision: use agents (any tool); each student keeps `evidence/ai-use/<id>.yml`, drafted by their agent and reviewed by the student; we keep the professor's written permission.
- Justification: the logs keep AI use attributable, as required. Agents must explain their output so each student can answer without AI in the viva.
- Trade-off accepted: logging overhead after each significant task.
- Verified by: the schema validation in `tools/project.py check`.

---

# Phase 0: shared contract (decided 2026-12-11)

Citations: `fixture:N` = `fixtures/scenario-cases.yml` line N. Other paths are repo-relative, with line numbers as of commit ac4eabe.

## D-008: Event envelope is fixture-compatible
- Status: Accepted · Owner: integrators · Date: 2026-12-11 · PR: (contract PR)
- Context: the course fixtures use `event_id` values like `"s07-event-01"`, ISO-8601 timestamps, `sensor_field` and string values (fixture:402-414), and require injection to "preserve event_id and device_id" (fixture:894). The baseline validator requires a UUID `event_id`, an integer Unix timestamp, `type: "telemetry"` and a metric in {temperature, pm25, smoke, leak} (ingestion/event_transformer.py:14-35). `STUDENT-GUIDE.md:21` says "Use a fresh UUID for each rerun".
- Options considered: A) fixture-compatible envelope; B) strict baseline envelope (UUID + Unix int), with the injection tool rewriting fixtures.
- Decision: A.
  - Fields follow the fixtures: `event_id`, `run_id`, `device_id`, `timestamp`, `sensor_field`, `value`, `unit`, plus optional context fields (`collection_allowed`, `role`, …).
  - `event_id` is a UUID, or a safe ID string (letters, digits and dashes, at most 64 characters).
  - `timestamp` is ISO-8601 UTC or a Unix integer, normalised to `timestamptz`.
  - `value` is typed per `sensor_field`: `shelf_weight` and `customer_count` are numeric; `product_code` and `feature_token` are strings.
  - `run_id` is stored on every row.
- Justification: staff inject the fixtures as written. With B, every course fixture would be rejected, or the injection would break "preserve event_id". Accepting UUIDs as well keeps the guide's "fresh UUID per rerun" possible.
- Trade-off accepted: the validator is more permissive than a single strict format, and the timestamp parsing has two paths to test.
- Verified by: X01–X31 inject without envelope rejection (except the intended rejections C21/C25); unit tests cover both timestamp forms.

## D-009: Separate raw table, written before the typed SQL row
- Status: Accepted · Owner: W2 · Date: 2026-12-11
- Context: F-02/C24 require "raw present, SQL absent" after an injected SQL write failure (fixture:330, :844). The baseline keeps the raw JSON and the typed values in one row (database/init.sql:44-72; README.md:51), so a failed write loses both.
- Options considered: A) a separate `raw_events` table in the same Postgres; B) raw JSON files on a volume; C) keep the single row.
- Decision: A. Ingestion validates, strips tokens (D-013), inserts into `raw_events`, then inserts the typed row in a separate statement. Invalid events are rejected before the raw insert (F-03).
- Justification: C makes F-02 impossible to pass. B needs its own read tool and its own reset logic, and is harder to inspect "read-only by event_id". A keeps one read-only SQL lookup per store and isolates the typed-write failure.
- Trade-off accepted: both stores share one database server, so they are separate tables rather than separate systems. A full database outage affects both (that case is F-04).
- Verified by: C24/X24 shows the failed ID with raw present and SQL absent; the fresh ID is present in both.

## D-010: Spec topic namespace on the public side; the gateway relays
- Status: Accepted · Owner: W1 · Date: 2026-12-11
- Context: the spec requires `128-354/s07/{run_id}/{telemetry|command|state}/{device_id}`, client IDs `s07-{run_id}-{role}`, QoS 1, JSON UTF-8 and a distinct observer (fixture:883-891). The baseline uses `iot-class/<run>/gw/in|out` (configurations/constants.py:9-11).
- Options considered: A) devices → private broker → the gateway relays onto the spec topics; B) devices publish straight to the spec topics.
- Decision: A, with a fresh unpredictable alphanumeric `run_id` per run. CI uses the local `public-broker` container; the assessed run uses `test.mosquitto.org` via `compose.external.yaml`.
- Justification: the gateway is a required component (tools/validate.py:14-15) and keeps a clear "edge" job: it validates and filters before anything reaches the public internet. Devices never need internet access. The random `run_id` separates our traffic from other groups' and is hard to guess.
- Trade-off accepted: one extra hop. The topic scheme now differs between the private side (`my-house/gw/...`) and the public side.
- Verified by: an independent observer client subscribed to the scoped topics records the event ID, topic, timestamp and payload.

## D-011: Replace the Lesson 11 devices with SHOP-01
- Status: Accepted · Owner: team · Date: 2026-12-11
- Context: the scenario is a shop (SCENARIO.md:3). The baseline devices (temperature, PM2.5, smoke, gas, AC, fan; configurations/device_registry.py:27-72) are not part of S07, yet about 8 test files and both CI probes depend on them (tools/project.py:108-157).
- Options considered: A) keep the baseline and add S07 alongside it; B) replace it with S07 only.
- Decision: B. SHOP-01 has 4 sensors (feature token, product selection, shelf weight, customer count) and 4 actuators (camera shutter, product display, shelf indicator, entrance display). Tests and CI probes are rewritten for S07.
- Justification: the team chose a submission focused on the scenario, with no unrelated code to maintain or defend in the viva.
- Trade-off accepted: more rewriting up front. The tests and probes must be green again before the submission merge, because a missing or non-repeatable test run is a Fail trigger (RUBRIC.md).
- Verified by: `python tools/project.py check` and the CI runtime probes, using an S07 probe fixture.

## D-011b: Remove the personal-records feature, keep the auth core
- Status: Accepted · Owner: W4 (with W2) · Date: 2026-12-11
- Context: the Lesson 11 "fictional personal records" demo (personal_access_* endpoints, dashboard section, tests, and the demo tokens in frontend-web/scripts/personal-access.js:4-12) is not part of S07. Its bearer-token and scope mechanism (backend-api/app/demo_identity.py, actor scopes) is what D-014 reuses.
- Options considered: A) remove the feature, keep the auth core; B) keep everything.
- Decision: A.
- Justification: less non-scenario code, fewer credentials in the repo, and the auth concept stays in place for the operator role.
- Trade-off accepted: the personal-access tests have to be removed or replaced by operator-auth tests.
- Verified by: operator-auth tests (401/403 without a valid operator token).

## D-011c: Keep the service structure, replace the device models
- Status: Accepted · Owner: team · Date: 2026-12-11
- Context: `tools/validate.py:14-15` requires the folders actuators, backend-api, configurations, database, devices, environment, frontend-web, gateway, ingestion and sensors.
- Options considered: A) same services with new device models; B) drop the environment simulation.
- Decision: A. `environment/` simulates the shop: shelf weight, customer count, product picks, and the effect of the shutter on token collection.
- Justification: keeps validate.py and compose valid, gives each workstream an existing folder, and gives actuator effects (shutter closed → no token) a place to happen.
- Trade-off accepted: the environment simulation must be re-modelled rather than deleted.
- Verified by: the stack starts with `docker compose up --build --wait`; C01/C22 show the shutter effect.

## D-012: Rule boundaries follow the literal wording
- Status: Accepted · Owner: W3 (W4 for "full") · Date: 2026-12-11
- Context: "weight below 500 g" (fixture:29, :69); "count reaches 10" / "at least 10 persons" (fixture:39, :78); "token age exceeds one day" with `retention_h` 24 (fixture:87, :810). The scenario asks us to "test the adjacent boundary" (SCENARIO.md:40, 49, 80, 89, 111) without giving values.
- Options considered: A) literal wording; B) treat every rule as inclusive.
- Decision: A.
  - Low stock means `weight < 500` (500 g is not low).
  - Full means `count >= 10` (9 is not full).
  - Erase means `age > 24 h` (exactly 24 h is kept).
  - The adjacent tests are 500 g, 9 persons and 24 h.
- Justification: every boundary quotes the spec's own words, so nothing is invented and each rule can be defended by citing its line.
- Trade-off accepted: the three rules mix strict and inclusive comparisons. Their tests make this explicit.
- Verified by: X03/X07 (450 g → on) plus 500 g → off; X04/X08 (10 → full) plus 9 → not full; X09 (25 h → erased) plus 24 h → kept.

## D-013: The token is suppressed at the device AND at the ingestion boundary
- Status: Accepted · Owner: W1 (device), W2 (ingestion) · Date: 2026-12-11
- Context: with `collection_allowed` false, the token must be "absent from raw, SQL and public logs" (fixture:169; X05 fixture:713-733). Fixtures are injected through a CLI or HTTP (fixture:894), which bypasses the device. Today the raw envelope is stored whole (ingestion/database.py:30).
- Options considered: A) device and ingestion; B) device only; C) ingestion only.
- Decision: A. The device stops emitting tokens once the shutter is closed. Ingestion removes `feature_token` before any write or log whenever `collection_allowed` is false.
- Justification: B fails X05, because the injected payload reaches ingestion directly. C passes the tests, but the camera would keep "collecting" after the shutter closes, which contradicts C01 ("subsequent synthetic facial token is not collected", fixture:101). Two layers is defence in depth.
- Trade-off accepted: the suppression logic exists in two places, and both need tests.
- Verified by: X01/X05 show no token in raw, SQL, or ingestion/gateway logs; C01 shows no further token after close.

## D-013b: Allowed tokens live only in a dedicated table with 24 h expiry
- Status: Accepted · Owner: W3 · Date: 2026-12-11
- Context: C09 expects a 25-hour-old token to be "erased under 24-hour retention rule" (fixture:237; X09 fixture:800-820). The raw store, SQL and logs must stay token-free. SCENARIO.md:5 asks us to explain short retention, erasure and PDPA rights.
- Options considered: A) a separate token table plus a retention job; B) never store tokens; C) store tokens in raw/SQL and delete them later.
- Decision: A. Tokens are stored only in a token table with their age or expiry. A retention job deletes tokens older than 24 h. Raw and telemetry rows record only that a token was received, never the token itself.
- Justification: data minimisation and storage limitation, which PDPA expects. Erasure is a single, demonstrable DELETE. B leaves nothing to erase, so C09 cannot be shown happening. C would put tokens in the raw store, contradicting "token absent from raw".
- Trade-off accepted: one more table and a periodic job to maintain.
- Verified by: X09 (age 25 h → erased) and the 24 h boundary (kept); a raw/SQL search shows no token values.

## D-014: S07 commands require the "operator" scope
- Status: Accepted · Owner: W4 (backend), W2 review · Date: 2026-12-11
- Context: only `/api/v1/personal-records` is protected today (personal_access_routes.py:16, 25-26). The actuator command endpoint is open (actuator_routes.py:8-9). RUBRIC.md:27 says "role enforcement and privacy claims are observable", and STUDENT-GUIDE.md:7 says "enforce access at the backend". The scenario speaks of an "authorised operator" (SCENARIO.md:123-124).
- Options considered: A) reuse the bearer-token and scope mechanism with an `operator` scope; B) leave commands open; C) a new auth system (JWT and login).
- Decision: A. S07 command endpoints return 401 without a token and 403 without the operator scope.
- Justification: the smallest change that makes role enforcement observable, reusing tested code. B fails the rubric. C is too much work for a rushed timeline and introduces more credential handling.
- Trade-off accepted: the public MQTT broker is anonymous (public-mosquitto.conf:4; compose.external.yaml). Anyone who knows the topic could publish a command; the unpredictable `run_id` is the only network-level barrier. This is documented as a limitation, with a fix proposed (an authenticated broker or TLS).
- Verified by: API tests for 401, 403 and 202 on the operator path; C22 runs with an operator token.

## D-014b: Secrets are generated at first start, never committed
- Status: Accepted · Owner: W5/6 (compose), W2/W4 (code) · Date: 2026-12-11
- Context: the baseline commits the DB password `telemetry` (compose.yaml:81, 97, 109), default DB URLs (backend-api/app/data/*_repository.py) and demo tokens (frontend-web/scripts/personal-access.js:4-12; database/personal_access.sql:30-34). RUBRIC.md:15: "Submitted credentials … trigger Fail". The team may modify these.
- Options considered: A) auto-generate at startup; B) a `.env` file made by a documented command; C) keep fixed values with a label.
- Decision: A. A small init step in compose writes a random DB password and operator token to a Docker volume on first start. Postgres reads its password via `POSTGRES_PASSWORD_FILE`, and the backend and ingestion read the password from the file. README documents one command to print the operator token. Postgres stays unpublished to the host (compose.yaml has no `ports` for it).
- Justification: there is no credential literal in git, and the examiner still starts everything with one command. B adds a manual step that CI and the examiner could miss, and then the stack doesn't start. C keeps literal passwords despite the Fail rule.
- Trade-off accepted: a little more compose and code complexity. The secrets persist until the volume is removed, and reset docs must say so.
- Verified by: `git grep` finds no password or token literal; a clean start works twice in a row; the operator token printed by the documented command authorises C22.

## D-015: No replay command; the F-02 failed event is recorded as missed
- Status: Accepted · Owner: W2 · Date: 2026-12-11
- Context: fixture:844 says "classify it as missed unless the documented explicit retry/replay is invoked … No automatic replay is assumed". X24 expects `missed_then_fresh_recovered` (fixture:603, :612).
- Options considered: A) no replay; B) an explicit replay CLI (raw → SQL).
- Decision: A.
- Justification: the fixture's expected outcome is "missed", so A is the specified behaviour. B adds W2 work and would change the evidence to "recovered".
- Trade-off accepted: data loss for the failed ID, documented as a limitation, with replay proposed as an improvement.
- Verified by: C24/X24 evidence shows the failed ID as missed and the fresh ID recovered.

## D-016: Docker images on Python 3.14; CI and local checks stay on 3.12
- Status: Accepted · Owner: W5/6 · Date: 2026-12-11
- Context: the root Dockerfile uses `python:3.14.7-slim-trixie`, while backend-api/Dockerfile:1 and ingestion/Dockerfile:1 use `python:3.12-slim`. CI uses 3.12 (.github/workflows/check-project.yml:20), and README.md:9 says the supplied checks use Python 3.12. `psycopg-binary==3.2.9` has no cp314 wheels; 3.2.10 is the first 3.2.x release with them (checked on PyPI, 2026-12-11).
- Options considered: A) images on 3.14, CI on 3.12; B) everything on 3.14, including the CI workflows.
- Decision: A. Every Dockerfile moves to 3.14, and backend-api/requirements.txt pins `psycopg[binary]>=3.2.10`. CI and local checks stay on 3.12, and all code must remain 3.12-compatible.
- Justification: one runtime version across the containers, while CI still matches the evaluator's 3.12 checks, so 3.13+-only syntax is caught before submission. Workflow edits earn zero points (RUBRIC.md).
- Trade-off accepted: two versions to explain: 3.14 at runtime, 3.12 for the checks.
- Verified by: all images build; CI passes on 3.12.

## D-017: Command and state correlation stays in memory (baseline mechanism)
- Status: Accepted · Owner: W1 (device state), W4 (backend/dashboard) · Date: 2026-12-11
- Context: X22 expects no raw or SQL row for a command (fixture:555-556). The state report must carry "source command event_id and simulated effect" (fixture:900). The backend already matches commands to states in memory by `command_id` (backend-api/app/services/actuator_service.py:19-21, 98-100).
- Options considered: A) reuse the in-memory matching; B) persist commands and states in SQL.
- Decision: A. The backend publishes the command with a command event ID, SHOP-01 replies on the state topic quoting it, and the backend matches the two. The dashboard and the observer both show the pair.
- Justification: the smallest change, already tested, and consistent with X22's "no raw/SQL row".
- Trade-off accepted: a backend restart forgets pending commands. This is documented as a limitation.
- Verified by: C22/X22 shows the state report referencing the command ID, as seen by the observer and the dashboard.

## D-018: One Python CLI for fixture injection and run-scoped reset
- Status: Accepted · Owner: W5/6 (with W2) · Date: 2026-12-11
- Context: the spec requires a documented "CLI command or local HTTP POST" that preserves `event_id` and `device_id` (fixture:894), and a "CLI or local endpoint to reset only scoped synthetic run" (fixture:901). Every workstream needs both.
- Options considered: A) a CLI run inside a container; B) local HTTP endpoints on the backend.
- Decision: A, for example `docker compose exec backend python -m s07 inject X20 --run-id <id>` and `... reset --run-id <id>`. Inject publishes the fixture unchanged (or with a fresh `event_id` when asked) to the spec telemetry topic, bypassing the gateway as the CI probe does. Reset deletes only that `run_id`'s rows from the raw, telemetry, token and trace tables. The exact module name and location are settled in the contract PR.
- Justification: no new powerful HTTP endpoints to secure, it is easy to script for evidence, and the reset is scoped by `run_id` (D-008) as the spec requires ("never global").
- Trade-off accepted: the dashboard cannot trigger injection or reset; the CLI is documented in the README.
- Verified by: inject → reset → inject of the same case gives the same result twice; other runs' rows are untouched.

## Left to workstream owners

Number ranges, so parallel PRs never collide: W1 D-100–199, W2 D-200–299, W3 D-300–399, W4 D-400–499, W5/6 D-500–599. D-001–099 are reserved for team and Phase 0 decisions.

- W2: how the F-02 single SQL write failure for a fixed event ID is injected.
- W4: how the F-04 SQL read outage is triggered, and the safe 503 response.
- W4: the 390 px dashboard layout.
- W5/6: the written comparison with the non-identifying count/selection alternative (group-answer, responsible data handling).

## D-200: W2 validates numeric telemetry before raw acceptance
- Status: Accepted
- Owner: W2 / Timila; co-owner W3 / Earn. Date: 2026-12-11. PR: pending; issue: #3.
- Context: X21 (s07-bad-01) and X25 (s07-failure-03) both contain shelf_weight with value "bad". Both require rejection with a reason and neither raw nor typed rows. C21's prose also mentions a missing numeric value.
- Agreement: Earn confirmed the schema and validation ownership in https://github.com/kallsu/group-09-final-exam-scenario-07/issues/3#issuecomment-7623055588.
- Options considered: A) one validator before raw acceptance; B) W3 validates after raw acceptance; C) separate W2/W3 validators.
- Decision: A. The shared ingestion validator accepts finite JSON numbers for shelf_weight/customer_count and rejects strings, Booleans, null, missing values and non-finite floats. JSON integers are checked without converting them to float. No numeric-string coercion or integer-only customer-count rule is introduced.
- Justification: B would leave a raw row for invalid data, contradicting X21/X25. C risks divergent rules. Python Booleans subclass int, so exact int/float checks are required. Numeric values are checked before queueing or either data insert.
- Ownership: Timila implements the validator and X21 coverage; Earn reviews it and owns X25/F-03 verification and evidence. Database constraints remain defense in depth.
- Trade-off accepted: invalid payload bodies are not stored; traces retain source event/run/device IDs and a safe field-specific reason. A valid number passing validation is not proof of working rule processing.
- Scope: C21 proves invalid numeric rejection. Valid numeric transformation/persistence still awaits W3's rule-function integration; transform explicitly fails instead of storing a number as a product-code string. W3 remains responsible for rule computation and the full F-03 demonstration.
- Verified by: NumericValidationTests in tests/test_broker_pipeline.py and test_x21_and_x25_have_only_reason_bearing_rejection_traces in tests/test_ingestion_database.py. Actual results are recorded in the C21 AI-use entry and review draft.

## D-201: C02 uses committed raw acceptance and a string-valued typed row
- Status: Accepted (W2/W3 schema agreement; implementation in this branch)
- Owner: W2 / Timila; W3 / Earn reviewed the interface. Date: 2026-12-11. PR: pending; issue: #2.
- Context: X02 carries product_code "P-01", a safe string event ID and UTC ISO timestamp. D-008/D-009 require fixture-compatible identities and separate raw/typed stores.
- Agreement: Earn confirmed column names/types, statuses, independent commits and no replay in https://github.com/kallsu/group-09-final-exam-scenario-07/issues/3#issuecomment-7623055588.
- Options considered: A) one raw/typed row; B) separate tables in one transaction; C) separate committed raw and typed transactions.
- Decision: C. A raw primary-key insert claims a source event ID. Only the delivery that inserts it attempts the typed write. Product codes use string_value and status accepted; numeric_value, low_stock and full are NULL. The SQL column "full" is quoted because FULL is reserved. Source event IDs are VARCHAR(64); delivery trace IDs remain UUIDs. Every accepted row carries run_id.
- Justification: A and B cannot preserve raw when the typed transaction rolls back. Database uniqueness also serializes concurrent duplicate claims. All writes bind payload values as SQL parameters.
- Implementation details: run/device IDs use the same 1-64 letter/digit/dash alphabet as safe source IDs so they fit MQTT path segments. Input spellings are preserved. Timestamps normalize to UTC. Raw product payloads retain fixture fields through an allowlist and exclude feature_token/arbitrary extra fields. The original input is not mutated.
- Trade-off accepted: a crash after raw commits can leave a missed typed row. Duplicate redelivery does not replay it (D-015). Event IDs are globally unique: cross-run/device collisions fail instead of being treated as that run's duplicate.
- Scope: C02 implements product_code only. The schema reserves numeric fields and enforces agreed rule consistency, but W3 owns rule computation. D-200 numeric validation is implemented with C21; token-only handling/retention and CLI/reset remain follow-ups. No allowed token is stored by this C02 path.
- Integration limitation: this is a new-database initializer, not a migration. Legacy gateway messages, API metric/boolean_value/raw_event queries and the CI runtime probe require their owners' updates. Compose must provide PUBLIC_MQTT_RUN_ID; the subscriber will not silently choose a public run.
- Verified by: tests/test_broker_pipeline.py ProductIngestionTests and tests/test_ingestion_database.py; actual results recorded in the AI-use entry/PR draft, not assumed here.

## D-202: Explicit run-scoped, one-shot SQL write failure for C24 / F-02
- Status: Implemented on W2 branch, pending review. Owner: W2 / Timila. Date: 2026-12-12.
- Context: X24 requires a failed typed write after raw acceptance, a missed failed ID after restore, and a successful fresh ID. D-009 separates raw and typed transactions; D-015 forbids automatic replay.
- Options: Stop PostgreSQL (also loses raw/trace writes), trust a payload flag (remote input could trigger faults), or explicitly arm one local database control row.
- Decision: `python -m s07 fault arm` inserts a control row for the live run and fixed ID `s07-failure-02`. Only local database access can arm it; fixture `write_fault` metadata has no effect. The typed writer atomically changes `armed` to `consumed` in its own committed transaction, then binds NULL to the required typed `status`, causing a real PostgreSQL NotNullViolation. The typed transaction rolls back; committed raw and the consumed marker survive. Worker records a sanitized database_write_failed trace.
- Recovery: `fault restore` cancels any unconsumed fault and records restoration; it never retries or edits event data. Redelivery of the failed ID is a raw duplicate and remains missed. `inject X24 --recovery` uses the fixture's exact fresh_event_id and fresh_timestamp. Reset deletes only the live run's fault, trace, raw and typed rows; rearming requires reset.
- Trade-offs: Every typed attempt adds a small committed UPDATE, even when no fault is armed. A crash after consumption but before INSERT leaves the fault consumed, consistent with at-most-once injection and no replay. Run reset is an idle-run operation, not concurrent with publishing. This is local prototype fault tooling, not an API or MQTT command.
- Schema: New databases use init.sql; existing S07 databases must apply the additive database/c24-write-faults.sql before deploying this writer. No volumes are removed. The initializer also corrects customer_count's status literal from an embedded-quote value to plain `full`; existing databases retain their old constraint until separately migrated with W3's customer-count work.
- Verification: Real PostgreSQL tests cover X24 failure/restore/fresh/duplicate/reset, other scopes, metadata isolation, concurrent one-shot consumption, additive upgrade, and the full status literal. Local MQTT verification uses a separate observer plus the actual subscriber, worker, CLI and PostgreSQL. Browser/API/actuator and external-broker verification are not claimed.

## D-203: Suppress forbidden token-only input before queueing or data persistence
- Status: Implemented on W2 branch, pending review. Owner: Timila / W2. Planned PR: 09. Date: 2026-12-12.
- Context: D-013 requires ingestion suppression even when injection bypasses the device. X01 places the token in value with sensor_field=feature_token; X05 uses a top-level feature_token and has no ordinary sensor_field/unit. Both require no raw or typed row. Previously both were only unsupported-input rejections.
- Options: Require the CLI to rewrite privacy fixtures; reject all tokens; or recognize both token shapes at the ingestion boundary and apply the existing collection permission there.
- Decision: Validate envelope IDs, timestamp, Boolean permission when present, and matching MQTT scope first. For token-only input with collection_allowed exactly false, record token_suppressed/suppressed using safe source identifiers, with no payload details or error text, then return before queueing. Ordinary supported readings are validated and copied through the existing allowlist before queueing, removing feature_token and arbitrary extras. Source objects are not mutated. X05 is recognized only when sensor_field is absent; unknown nonempty sensor fields still fail validation.
- Justification: The boundary must enforce the policy independently of the CLI/device. A rejected message alone does not demonstrate the explicit suppression outcome requested by X05. No token reaches worker state, raw rows, typed telemetry or ingestion traces/logs through these supported shapes.
- Trade-offs: No raw row is retained for token-only suppression, so repeated deliveries create separate safe suppression traces rather than claiming a data-row ID. Allowed or missing-permission token-only input remains fail-closed pending W3's dedicated token path (planned PR 15). Extra tokens on ordinary readings remain discarded, including when allowed, until that handoff is implemented. This PR neither authenticates nor executes X01's command field and does not prove the shutter effect.
- Schema: New databases extend the trace stage/outcome constraints in init.sql. Existing S07 databases apply database/c05-token-suppression.sql before deployment. The transactional upgrade preserves rows and is repeatable against the standard S07 constraints. Existing run-scoped reset already clears suppression traces; no new table or CLI production change is needed.
- Verification: Exact X01/X05 payloads from the shared CLI, malformed envelope/scope/permission checks, mixed product readings, token-free queue/log/trace/data inspection, real PostgreSQL suppression and upgrade/reset checks. W1 shutter/gateway behavior and W3 allowed-token retention remain separate work.

## D-204: Extract seed-free bearer identity while removing personal records
- Status: Implemented on W2 branch, pending review. Owner: Timila; handoff: Raymond. Planned PR: 08. Date: 2026-12-12.
- Context: D-011b removes the Lesson 11 personal-record feature and demo credentials but retains the authentication mechanism for D-014. The old actor scopes refer to people and homes, so retaining that repository would retain the removed feature.
- Options: Keep the old personal tables behind a wrapper; remove authentication entirely; or extract the bearer parser, digest lookup and named scope check into an independent core.
- Decision: Extract BearerIdentity, Actor and IdentityRepository. Startup creates auth_actors and auth_actor_scopes using additive, seed-free auth.sql. Identity resolves afresh on every request using only a bound SHA-256 credential digest; require(headers, scope) returns Actor or safe 401/403 errors. Database failure becomes a safe 503. No credential or actor is seeded. The application exposes app.state.identity for W4.
- Justification: Named operator scopes replace person/home permissions without carrying personal records forward. Old demo credentials cannot resolve against the new store. Existing volumes are preserved, while old personal tables are not consulted or served.
- Trade-offs: The new core requires explicit operator provisioning and route integration in planned PR 17; current command routes are not claimed protected. Old personal tables can remain inert in existing volumes; destructive data cleanup is not part of this additive change. SHA-256 is used for generated high-entropy bearer secrets, not user passwords.
- Verification: Malformed/duplicate headers do not query storage; credentials are hashed; known/unscoped/unknown actors yield the correct result; errors do not expose diagnostics; real PostgreSQL checks verify seed-free repeated initialization, legacy isolation and scope revocation. Removed routes return 404. The frontend check now covers packaged assets and navigation rather than deleted personal-record behavior.

## D-205: Operator-only S07 command API and independently correlated state
- Status: Implemented on W2 branch, pending review. Owner: Timila (takes over planned PR 17); reviewer: Juji. Date: 2026-12-12.
- Context: D-014 requires backend operator authorization; D-017 and issue #12 use command_event_id. D-204 retained the auth core, and merged PR #25 implements W1's four commands and state reports. The old backend still used public Lesson 11 set_power commands and registration leases.
- Decision: Authorize each command POST through the current stored operator scope before parsing the body. Accept one supported command plus optional safe event_id; generate UUID otherwise. The backend sets timestamp, run_id, device_id and role, and publishes QoS 1/non-retained to the scoped S07 command topic. Missing/invalid credentials -> 401; insufficient scope -> 403; acknowledged publication -> 202; safe 400/404/409/503 errors cover invalid/conflicting/unavailable requests.
- Provisioning: Default startup reads the generated operator_token file and transactionally inserts its digest and initial grant against a stable operator actor. Existing actors only update that digest on rotation; revoked grants are not silently restored and other actors are untouched. Missing/malformed file fails closed. No auth-schema change or credential seeding in SQL is required.
- Correlation: Subscribe only to this run/device's state topic and wait for subscription acknowledgement before publishing, including after reconnect. Validate the source envelope, ignore retained/repeated state IDs, and confirm only a matching command_event_id plus expected actuator/state. Broker acknowledgement is separate from independent observed state; an early matching report can prove application even if PUBACK is lost. The API exposes all four static SHOP-01 actuators without old registration.
- Choices: Reuse the extracted auth core rather than add a second auth mechanism. Keep transient command/status state in bounded memory rather than write commands into raw/telemetry tables (X22 expects no such rows). Bound histories to 256 command and 256 report IDs. At most one pending command per actuator. Repeated acknowledged commands return their result without republishing; conflicting, still-publishing or failed/timed-out IDs give 409. Fresh IDs are required to retry after a failure.
- Trade-offs: Deduplication and command history do not survive restart or eviction; no durable exactly-once command guarantee is claimed. Commands time out after 10 seconds; reports are stale after 15 seconds or reconnect until a new report. The anonymous public broker still cannot enforce HTTP operator identity against direct publishers (D-014). Frontend controls are planned PR 20; the read API is supplied by merged PR #30.
- Reset: Pause sensors, clear scoped data with s07 reset, restart environment for shutter/display/occupancy seed and backend for transient command state, wait for health, then resume sensors. Keep volumes; auth data and revocations survive backend restart.
- Verification: Authentication before parsing/publishing, 401/403/503 with no MQTT effect, all four commands and X22 safe ID, error paths, concurrent/duplicate IDs, early/mismatched/late reports, stale/reconnect status, bounded histories, and real PostgreSQL provisioning/rotation/revocation tests. Live clean-stack HTTP/MQTT/device/state verification and actual test results are recorded in the PR draft.

## D-300: The worker computes shelf status after raw persistence
- Status: Proposed for W3 review
- Owner: W3 / Earn. Date: 2026-12-12. Cases: C03 and C07.
- Context: D-012 sets the strict threshold below 500 g. X03 and X20 send standard shelf-weight events. X07 specifies a 450 g example and a 500 g threshold. The existing `telemetry_events` check requires the stored flag and status to agree with the numeric weight.
- Options considered: Compute during transformation, compute after committing raw, or derive the status when reading the stored weight.
- Decision: Reuse D-200 validation and prepare the decimal weight before writing raw. After `insert_raw` commits a new row, the worker calls the separate rule function and writes its result to the typed table. Store `low_stock=true` and `status=low_stock` below 500 g. Store `low_stock=false` and `status=normal` at or above 500 g. Duplicate deliveries skip the rule and typed write under D-015.
- Justification: This order follows the W2–W3 agreement in issue #3 and preserves the raw source reading if rule evaluation or the typed write fails. Every reader can use the same persisted result, and the SQL check catches disagreements between the weight and rule fields.
- Trade-off: The threshold appears in both ingestion and the SQL check. A future threshold change needs both locations and the boundary tests updated together.
- Verification: Worker tests check that raw persistence precedes the rule and that a duplicate skips it. PostgreSQL tests cover X03 and X20 plus standard telemetry messages built from X07's 450 g and 500 g inputs. C07 CLI injection depends on the agreed X07 adapter.

## D-301: Expire allowed synthetic tokens from their observation time
- Status: Proposed for W3 review · Owner: W3 / Earn · Date: 2026-12-12 · Planned PR: 15 · Issue: #26
- Context: D-012 and D-013b require erasure once the token is older than 24 hours. X09 expects the 25-hour token to be absent from ordinary raw and SQL telemetry. SHOP-01 publishes the observation timestamp alongside the synthetic token and collection permission.
- Options considered: Measure age from ingestion receipt or from the source observation. Use a deployment scheduler or run the job in the ingestion service.
- Decision: Use `observed_at`, checked against PostgreSQL's receipt clock. Only explicitly allowed, active tokens enter `feature_tokens`. Future observations are rejected, and already expired deliveries leave a token-free `token_expired` trace. Duplicate IDs do not update the stored row. For token-only messages, the trace is the receipt record and the ordinary telemetry tables receive no row. This preserves X09's expected absence from raw and ordinary telemetry.
- Erasure: The ingestion service sweeps on startup and once per minute. A sweep erases `observed_at < as_of - 24 hours`; exactly 24 hours is kept by that sweep. Receipt time would let late delivery start a new retention window. The job reuses the ingestion pool. Expired rows can remain until the next sweep or restart when the service is down.
- Fixture and reset: The CLI builds X09 as allowed token telemetry using `now - token_age_h`. The run reset includes `feature_tokens`. For an existing S07 volume, apply `database/c09-token-retention.sql` after `database/c05-token-suppression.sql` and before starting the updated ingestion and CLI. Fresh databases use `database/init.sql`.
- Verification: Tests use an isolated PostgreSQL schema and a fixed sweep time for the 25-hour and exactly 24-hour cases. They also cover late delivery, duplicates, token-free logs and telemetry, and reset isolation.

## D-501: Secrets and the run ID are generated by a one-shot compose service and injected by an entrypoint wrapper
- Status: Proposed · Owner: W5/6 / Juji · Date: 2026-12-12 · PR: T05 (pending)
- Context: D-014b requires no committed credential while the stack still starts with one command. `compose.yaml` committed the DB password `telemetry` (postgres env and both `DATABASE_URL`s). Since PR #5, ingestion refuses to start without `PUBLIC_MQTT_RUN_ID` (ingestion/subscriber.py:19-21), and `compose.yaml` did not set one, so the local stack could not ingest anything.
- Options considered: A) a `secrets-init` service writes the secrets to a named volume, and each service's entrypoint sources an `env.sh` from it; B) the same volume, but every service's code learns to read `*_FILE` variables; C) Docker Compose `secrets:` with files generated by a script before `compose up`.
- Decision: A. `secrets-init` (postgres image, `tools/s07/secrets-init.sh`) creates `db_password`, `operator_token` and `run_id` once per `s07_secrets` volume, plus `env.sh` exporting `DATABASE_URL` and `PUBLIC_MQTT_RUN_ID`. Postgres reads `POSTGRES_PASSWORD_FILE`. Backend, ingestion and gateway start through `sh -c '. /run/s07-secrets/env.sh && exec "$@"'` with their original command. An explicit `PUBLIC_MQTT_RUN_ID` (compose.external.yaml, from `IOT_RUN_ID`) wins over the generated one.
- Justification: A needs no change to W2/W4 service code, so no workstream is blocked by this PR, and `docker compose up --build --wait` stays the only start command. B spreads the same change over three codebases owned by others. C needs a manual step before `up`, which CI and the examiner could miss (rejected for the same reason as D-014b option B).
- Trade-off accepted: the secret files are world-readable inside the containers that mount the volume (postgres, backend, ingestion, gateway); the volume is never published to the host. Secrets live until `docker compose down --volumes`; deleting only `s07_secrets` while keeping `postgres_data` would break the DB login, so the reset docs say to remove both together. The run ID is per stack lifetime, not per command.
- Verified by: tests/test_s07_cli.py (no password literal in compose.yaml); a clean `docker compose up --build --wait` with ingestion running; `docker compose exec backend python -m s07 run-id` prints the generated ID.

## D-502: The s07 CLI runs in the backend container and refuses command fixtures
- Status: Proposed · Owner: W5/6 / Juji · Date: 2026-12-12 · PR: T05 (pending)
- Context: D-018 chose one Python CLI for injection and run-scoped reset and left the module name and location open. The spec asks to preserve `event_id` and `device_id` (fixture interfaces.simulator_injection) and to reset "only scoped synthetic run" (interfaces.reset). Ingestion only accepts payloads whose `run_id` matches its own run (ingestion/subscriber.py:56).
- Options considered for location: A) a package `tools/s07/` copied into the backend image as `s07`; B) inside the ingestion image; C) a host-side script.
- Decision: A: `docker compose exec backend python -m s07 inject|reset|run-id|token`. `inject` accepts a case or fixture ID (C20, X20), sets `run_id` to the live run, keeps every other payload field, publishes at QoS 1 with client ID `s07-{run_id}-inject`, and supports `--fresh-event-id` and `--repeat N` (C23 publishes twice). Fixtures of kind `command` are refused: commands go through the backend's operator-scoped API (D-014), so the CLI is not a way around authorisation. `reset` deletes the live run's rows from `telemetry_events`, `raw_events` and `ingestion_trace_events` in one transaction, children first, with the run ID as a bound parameter; W3 adds the token table (D-013b) to `RESET_TABLES`.
- Justification: the backend image already has psycopg, paho-mqtt, the DB URL and the broker address, so A adds two COPY lines and no dependencies. It sits under `tools/` because the course packaging tests only stage the fixed component folders plus `tools/` (tools/validate.py:14-15, tests/test_submission_contract.py:21-22); a new top-level folder breaks them. B ties a shared tool to W2's image. C needs Python packages and network access on the host, and the DB is deliberately not published (D-014b).
- Trade-off accepted: the fixture's own `run_id` (`synthetic-run-01`) is replaced, because ingestion would otherwise reject it; evidence records the live run ID instead. The CLI can only reset the run its container belongs to.
- Verified by: tests/test_s07_cli.py (topic format, preserved IDs, run swap, unsafe IDs rejected, reset scoped by parameter); live inject → raw/SQL → reset on a running stack, recorded in the PR.

## D-503: The s07 CLI converts rule fixtures to the standard telemetry envelope
- Status: Accepted · Owner: W5/6 / Juji; agreed with W2 / Timila and W3 / Earn · Date: 2026-12-12 · Proposal: https://github.com/kallsu/group-09-final-exam-scenario-07/pull/11#issuecomment-7646894949
- Context: X06, X07 and X08 state rule inputs (for example `shelf_weight_g` and `threshold_g`), not a sensor reading with `sensor_field`, `value` and `unit`. `inject` published them as they are, and ingestion rejected them with "sensor_field is not supported" (D-200), although the fixtures expect raw and SQL rows. `fixtures/` is read-only.
- Options considered: A) the CLI converts them before publishing; B) ingestion accepts both formats; C) only the tests convert them.
- Decision: A. This refines D-502, which published every field unchanged. X06 becomes `product_code` in `code`, X07 becomes `shelf_weight` in `g`, and X08 becomes `customer_count` in `persons`. `event_id`, `device_id` and `timestamp` are preserved. The rule inputs `catalogue_codes`, `threshold_g` and `limit_persons` are not published; the CLI refuses the fixture if one is missing or differs from the implemented rule (code in the list, 500 g and 10 persons, D-012). Payloads that already have `sensor_field` are not touched, so X21 and X25 still reach ingestion's validator. The token fixtures X05 and X09 are not converted; C05 and C09 own them.
- Justification: ingestion keeps one strict format. B adds fixture-only formats to production code. C never exercises the real fixture-to-ingestion path. Checking the rule input stops a fixture with another limit from being judged silently against ours.
- Trade-off accepted: `raw_events` stores the converted payload, not the fixture's own fields; `event_id` links it back to the fixture. The two limits are repeated in the CLI, so a change to D-012 must update them too.
- Scope: X08 converts and passes validation, but is stored only once W3's customer-count rule exists.
- Verified by: FixtureAdapterTests in tests/test_s07_cli.py; live `inject` results are recorded in the PR.

## D-504: The independent observer is an s07 CLI command that hides token values
- Status: Proposed · Owner: W5/6 / Juji · Date: 2026-12-12 · Planned PR: 18
- Context: the spec asks for "a separate MQTT client subscribed to scoped telemetry, command and state topics; record event ID, topic, timestamp and payload" (fixture mqtt.observer_step). C05 requires the token to be absent from public logs, but X01, X05 and X09 carry one, and allowed SHOP-01 tokens travel on the same topic. A saved observation is evidence, so it would publish the token.
- Options considered: A) an `observe` command in the s07 CLI; B) document `mosquitto_sub`; C) an always-running observer service.
- Decision: A. `python -m s07 observe` connects as `s07-{run_id}-observer`, subscribes at QoS 1 to the three scoped topics, and writes one JSON line per message to stdout and its progress to stderr. It replaces the value of `feature_token`, and the `value` of any reading whose `sensor_field` is `feature_token`, at any depth. A payload that is not a JSON object is counted but not shown. `--event-id` also keeps state reports whose `command_event_id` matches. If it never connects, it fails with an error instead of reporting an empty observation.
- Justification: B prints tokens and has no observation time or event-ID filter, and needs a tool on every laptop. C adds a service that is only needed while collecting evidence. A reuses the backend image, its run ID and its broker address, so the same command works locally and on test.mosquitto.org.
- Trade-off accepted: it runs inside the backend container, so it is independent as an MQTT client, not as a machine. It records only what arrives while it is connected. Hiding covers the two token shapes in our fixtures; a token placed in another field would still show.
- Verified by: tests/test_s07_observe.py; live runs on the local broker and test.mosquitto.org are recorded in the PR.

## D-505: The CI runtime probes follow SHOP-01 and fixture X20
- Status: Proposed · Owner: W5/6 / Juji · Date: 2026-12-12 · Planned PR: 19
- Context: after D-011 the runtime probes in tools/project.py still published a Lesson 11 temperature and registered device `t1`. The run ID is generated at first start (D-501), so the MQTT topic cannot be fixed in `group.yml`.
- Options considered: A) probe with course fixture X20 from `fixtures/scenario-cases.yml`; B) add our own S07 probe fixture; C) inject with `s07 inject`.
- Decision: A. The probe asks the running stack for its run ID, publishes X20 with `mosquitto_pub` from the broker container, then compares the raw row, the typed row and the dashboard API by event ID. A second probe takes one generated SHOP-01 shelf reading, requires the gateway log to name its event ID, and makes the same comparison. `mqtt.topic` in `group.yml` is a template with `{run_id}` and `{device_id}`.
- Justification: the expected value, unit and status come from the course file, not from us, and C20 is proven on every merge. `fixtures/` is read-only, which rules out B. C would test our CLI together with the pipeline, so a CLI fault could hide a pipeline fault.
- Trade-off accepted: the probes depend on the API contract in issue #24 (`event_id` filter, `sensor_field`, `status`, `low_stock`, `full`). A finished one-shot service such as `secrets-init` counts as healthy only if it exited with code 0 and is not listed in `group.yml`.
- Verified by: tests/test_project_probes.py and `python tools/project.py runtime`; results are recorded in the PR.

## D-506: `inject --value` sends the values next to a limit
- Status: Proposed · Owner: W5/6 / Juji · Date: 2026-12-12 · Planned PR: 22
- Context: C07, C08 and C09 ask us to test the neighbouring boundary (500 g, 9 persons, a token under 24 hours), and C30 needs a shelf at 800 g. The fixtures contain only 450 g, 10 persons and 25 hours, and `fixtures/` is read-only.
- Options considered: A) an `inject --value N` option; B) hand-written `mosquitto_pub` messages in the README; C) automated tests only.
- Decision: A. It replaces the shelf weight, customer count or token age of a valid fixture and adds the value to the event ID (`s07-rule-07-500`). Everything else in the message stays as in the fixture. Other fixtures are refused.
- Justification: B needs hand-quoted JSON and the run ID, which breaks easily between PowerShell and sh. C does not show the boundary on the running system, where the evaluators look.
- Trade-off accepted: whole numbers only. Exactly 24 hours cannot be shown live, because the message is always a moment older when it is checked; the database tests cover it with a fixed clock.
- Verified by: BoundaryValueTests in tests/test_s07_cli.py; the live runs are recorded in the PR.
