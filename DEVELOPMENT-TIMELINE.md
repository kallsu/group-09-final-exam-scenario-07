# Development Timeline & Pull Request Order

**Project:** Group 09 · Scenario S07 "AWS Shop"
**Team:** Juji (W5/6, integrator), Timila (W2, co-integrator), BMK (W1), Earn (W3), Raymond (W4)
**Last updated:** 2026-12-13. 23 of 24 planned PRs are merged. Steps 23 to 26 are pushes to the shared `evidence` branch, not PRs.

> **Shared copy.** This file is in the repository. Delete any older copy you have, then run `git pull`. Only Juji edits it, so it never conflicts; tell Juji what to change.
>
> **For people:** pull first, then give this whole file to your AI agent at the start of every session, then use the start prompt in section 13.
> **For agents:** this file is binding. Read it fully before acting. Do not edit or commit it; report changes to Juji instead.

This is the only team plan: shipping order first, then roles, rules and evidence (sections 9 to 13). It replaces `TEAM-PLAN.md`. Decisions live in `DECISIONS.md`, and acceptance in `fixtures/scenario-cases.yml`. PR numbers below are planned sequence labels, not GitHub PR numbers; the GitHub number is added once a PR is opened. A handoff happens only when a PR is reviewed, tested and merged into `main`. The one exception is steps 23 to 26 (section 12).

**Status:** ✅ merged · 🟡 PR open · 🔵 can start now · ⬜ waiting on another PR

## 1. Before the next push

Settle these first. Each one blocks the PR named next to it.

| Question | Who answers | Blocks | Recommendation |
|---|---|---|---|
| How does the shutter close in C05? Injecting X05 bypasses the device, so nothing closes it | BMK, Raymond | 13, 16 | Send the operator close command first, then inject X05. X05 never closes the shutter by itself |
| When is `test.mosquitto.org` back? The observer still has to be run on it | Juji | 22 | Retry daily. If it is still down near the deadline, ask the lecturer before using another broker |
| How does the dashboard show shelf A (450 g) and shelf B (800 g) for the C30 stopwatch task? Our data has no shelf field | Juji, Raymond | 16 | Two SHOP-01 readings, told apart by event ID |

## 2. Shipping order

PRs in the same wave can be developed in parallel. Merge them one at a time in the listed order, unless the team agrees to reorder independent PRs. Start dependent work from the latest merged `main`; work against an agreed interface may start earlier.

| Wave | PR | Owner | Reviewer | Feature to ship | Required merged PRs | Handoff / acceptance gate | Status |
|---|---|---|---|---|---|---|---|
| 0 | 01 | Juji | All | Phase 0 contract: decisions D-001 to D-018, roster, PR template | Planning agreement | Everyone builds against the same contract | ✅ GitHub #1 |
| 1 | 02 | Timila | Earn | C02: product code into separate raw and typed stores; duplicates stored once | 01 | P-01 stored once in raw and SQL | ✅ GitHub #5 |
| 1 | 03 | Timila | Earn | C21: invalid numbers rejected before storage (also the code for C25) | 02 | X21 and X25 rejected with a reason and no rows | ✅ GitHub #6 |
| 1 | 04 | Juji | BMK | Generated secrets and run ID; `s07` inject and reset CLI | 01 | Stack starts with no committed password; reset clears one run only | ✅ GitHub #8 |
| 2 | 05 | Earn | Raymond | C03 + C07: low-stock rule, applied after raw storage | 02, 03 | 450 g is `low_stock`, 500 g is `normal` | ✅ GitHub #11 |
| 2 | 06 | Juji | BMK | CLI adapter for fixtures X06, X07 and X08 (D-503) | 03, 04 | X06 and X07 reach SQL from the real fixture | ✅ GitHub #17 |
| 3 | 07 | BMK | Timila | SHOP-01 sensors, shop simulation and gateway telemetry on the S07 topics; event ID kept end to end (C23 device side) | 01, 02, 04 | A simulated SHOP-01 reading reaches raw and SQL through the gateway with the same event ID; Lesson 11 sensors removed | ✅ GitHub #23 |
| 3 | 08 | Timila | Earn | Remove the personal-records feature and demo tokens; keep the token-check core (D-011b) | 01 | No demo token in the repo; stack starts; remaining tests pass; `group.yml` no longer lists the removed frontend test | ✅ GitHub #21 |
| 3 | 09 | Timila | Earn | C01 + C05 ingestion side: drop the token when collection is not allowed; CLI support for X05 | 03, 06 | X01 and X05 recorded as suppressed; token absent from raw, SQL and logs | ✅ GitHub #22 |
| 3 | 10 | Earn | Raymond | C04 + C08 rule: full at 10 persons; X07 test uses the shared adapter | 05, 06 | X04 and X08 stored as `full`; 9 persons is `normal` | ✅ GitHub #20 |
| 3 | 11 | Raymond | Juji | Read API for the S07 data: field, value, unit, status, low stock, full, event ID | 02, 05 | API returns X02 and X20 exactly as stored in SQL; old temperature fields gone | ✅ GitHub #30 |
| 3 | 12 | Juji | BMK | Fix the 3 roster-related test failures; move Docker images to Python 3.14 (D-016) | 04 | Full test suite has 0 failures on 3.12; all images build | ✅ GitHub #19 |
| 4 | 13 | BMK | Timila | SHOP-01 shutter, product display, shelf indicator and entrance display; command in, state report out (C01, C22 device side) | 07 | Each command gives a separate state report quoting the command ID; no token collected after the shutter closes; documented shutter reset | ✅ GitHub #25 |
| 4 | 14 | Timila | Earn | C24 / F-02: one-shot SQL write failure for a chosen event ID | 05 | Failed ID is in raw but not SQL and stays missed; the fresh ID is in both; repeatable after reset | ✅ GitHub #18 |
| 4 | 15 | Earn | Raymond | C09: allowed tokens in their own table, erased after 24 h (D-013b); CLI support for X09; reset covers the table | 09 | 25 h token erased, exactly 24 h kept; token never in raw, SQL telemetry or logs | ✅ GitHub #28; `token_expired` filter moves to 16 |
| 4 | 16 | Raymond | Juji | Dashboard for a 390 px phone: latest readings, event ID, low stock, full, P-01 information (C06, C08, C20 view) | 08, 10, 11 | X20, X06 and X08 show the same ID, value, unit and status as SQL at 390 px | ✅ GitHub #33, completed by #34 |
| 4 | 17 | Timila (took over from Raymond) | Juji | Operator-only command API on the S07 command topic; matches state reports to commands (D-014, D-017, D-205) | 04, 08 | 401 without a token, 403 without the operator scope, 202 with it; command seen on the S07 topic | ✅ GitHub #31 |
| 4 | 18 | Juji | BMK | `s07 observe`: independent MQTT observer; run on `test.mosquitto.org` | 07 | Observer records topic, time, event ID and payload of a SHOP-01 reading over the public broker | ✅ GitHub #27; public-broker check still open |
| 4 | 19 | Juji | BMK | Move the CI runtime probes, `group.yml` and stack tests from Lesson 11 to SHOP-01 | 07, 11 | `python tools/project.py runtime` passes locally | ✅ GitHub #29 |
| 5 | 20 | Raymond | Juji | Dashboard controls and reported state for all four actuators (C01, C02, C03, C04, C22) | 13, 16, 17 | Operator sends each command from the phone view and sees the matching reported state; refused without a token | ✅ GitHub #35 |
| 5 | 21 | Raymond | Juji | C26 / F-04: safe response when SQL cannot be read | 11, 16 | API returns 503 with no internal details, dashboard shows a safe message, and the same event is readable after restart | ✅ GitHub #36 |
| 5 | 22 | Juji | Timila | README: clean start, inspection, commands, reset and F-01 to F-04 runbook; full C20 trace | 12, 14, 15, 18, 19, 20, 21 | Two clean starts in a row work from the README alone; C20 and F-01 to F-04 reproduced by someone other than the author | ✅ GitHub #32; public-broker test skipped while `test.mosquitto.org` is down |
| 6 | 23 (push) | BMK | In 27 | Evidence: own AI-use and reflection files; F-01 in `debugging.yml`; US-02 and US-05 drafts | 22 | Pushed to `evidence` from their own account; entries quote observed results and real event IDs | 🔵 can start now |
| 6 | 24 (push) | Timila | In 27 | Evidence: own AI-use and reflection files; F-02; US-06 draft | 22 | Pushed to `evidence` from their own account; entries quote observed results and real event IDs | 🟡 AI-use, reflection and F-02 pushed (`0ccfebf`); US-06 draft to come |
| 6 | 25 (push) | Earn | In 27 | Evidence: own AI-use and reflection files; F-03 (X25 live run); US-03 draft and C09 part of US-02 | 22 | Pushed to `evidence` from their own account; entries quote observed results and real event IDs | 🔵 can start now |
| 6 | 26 (push) | Raymond | In 27 | Evidence: own AI-use and reflection files; F-04; US-04 draft | 22 | Pushed to `evidence` from their own account; entries quote observed results and real event IDs | 🔵 can start now |
| 6 | 27 | Juji | BMK, Timila | The one evidence PR, `evidence` → `main`: all evidence from 23 to 26, own files, US-01 and US-07, `group-answer.yml`, C30 stopwatch and `cost-benefit.yml` | 16, 22; steps 23 to 26 pushed | Everyone has checked their own entries; `python tools/project.py check` passes; "Check project" is green for the first time; merged with a merge commit, not a squash | ⬜ |
| 7 | 28+ | Each affected owner | Review chain | Final defect fixes | 27 | All checks pass; "Build submission ZIP" is green on the last merge; one member uploads that ZIP to Canvas | ⬜ |

Notes on the order:

- **Critical path:** evidence (23 to 26) → 27. The `evidence` branch exists, so 23 to 26 can all start now.
- 23 of 24 planned PRs are merged and none are open. Only 27, the evidence PR, is left. GitHub #37, an extra fix outside the plan, is merged too.
- Steps 23 to 26 have no PRs and can run at the same time. Everyone pushes to the shared `evidence` branch (section 12), and 27 brings it into `main` as one PR. Draft the text while building the feature. Send story drafts to Juji, who assembles them in 27 (D-006).
- "Check project" stays red on the missing `evidence/group-answer.yml` until 27. Until then CI never reaches our tests, so run the local checks in section 6 for every PR.

## 3. Dependency map

```mermaid
flowchart TD
    P[Team planning] --> R1[01 Juji: shared contract]
    R1 --> T2[02 Timila: raw and typed stores]
    T2 --> T3[03 Timila: reject invalid numbers]
    R1 --> J4[04 Juji: secrets and s07 CLI]
    T2 --> E5[05 Earn: low-stock rule]
    T3 --> E5
    T3 --> J6[06 Juji: fixture adapter]
    J4 --> J6
    R1 --> B7[07 BMK: SHOP-01 sensors and gateway]
    T2 --> B7
    J4 --> B7
    R1 --> T8[08 Timila: remove personal records]
    T3 --> T9[09 Timila: token suppression]
    J6 --> T9
    E5 --> E10[10 Earn: full at 10 rule]
    J6 --> E10
    T2 --> R11[11 Raymond: read API]
    E5 --> R11
    J4 --> J12[12 Juji: test fixes and images]
    B7 --> B13[13 BMK: actuators and state reports]
    E5 --> T14[14 Timila: F-02 write failure]
    T9 --> E15[15 Earn: token table and 24 h erasure]
    T8 --> R16[16 Raymond: phone dashboard]
    E10 --> R16
    R11 --> R16
    J4 --> R17[17 Timila: operator command API]
    T8 --> R17
    B7 --> J18[18 Juji: observer and public broker]
    B7 --> J19[19 Juji: CI probes]
    R11 --> J19
    B13 --> R20[20 Raymond: dashboard controls]
    R16 --> R20
    R17 --> R20
    R11 --> R21[21 Raymond: F-04 read outage]
    R16 --> R21
    J12 --> J22[22 Juji: README, runbook and C20]
    T14 --> J22
    E15 --> J22
    J18 --> J22
    J19 --> J22
    R20 --> J22
    R21 --> J22
    J22 --> B23[23 BMK: evidence and F-01]
    J22 --> T24[24 Timila: evidence and F-02]
    J22 --> E25[25 Earn: evidence and F-03]
    J22 --> R26[26 Raymond: evidence and F-04]
    R16 --> J27[27 Juji: the one evidence PR]
    B23 --> EV[Shared evidence branch: pushes, no PRs]
    T24 --> EV
    E25 --> EV
    R26 --> EV
    EV --> J27
    J27 --> F[28+: all owners fix, ZIP and submit]

    classDef merged fill:#d1fae5,stroke:#059669,color:#064e3b
    classDef ready fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    class P,R1,T2,T3,J4,E5,J6,T14,E10,J12,T8,T9,B7,B13,J18,R11,E15,R17,J19,R16,R20,R21,J22 merged
    class B23,T24,E25,R26 ready
```

Green is merged, blue has every required PR merged. Steps 23 to 26 are pushes, not PRs.

## 4. Individual push checklist

| Member | Merged | Still to ship, in order | Branches |
|---|---|---|---|
| BMK | 07, 13 | 23 (push) | `evidence` |
| Timila | 02, 03, 08, 09, 14, 17 | 24 (push) | `evidence` |
| Earn | 05, 10, 15 | 25 (push) | `evidence` |
| Raymond | 11, 16, 20, 21 | 26 (push) | `evidence` |
| Juji | 01, 04, 06, 12, 18, 19, 22 | 27 | `evidence` |

The number of PRs does not measure contribution: some PRs are much larger than others. Everyone also reviews PRs, completes the Canvas peer reviews, and reads every PR and `DECISIONS.md` before the viva.

## 5. Case coverage

Every public case must work end to end by PR 22, except C30, which is measured in 27.

| Case | What it proves | Code in PRs | Proven by |
|---|---|---|---|
| C01 | Shutter closes, no further token | 09, 13, 17, 20 | BMK |
| C02 | Display shows P-01 | 02, 13, 17, 20 | Timila |
| C03 | Shelf indicator on | 05, 13, 17, 20 | Earn |
| C04 | Entrance display full | 10, 13, 17, 20 | Raymond |
| C05 | Token suppressed | 09, 13, 20 | BMK |
| C06 | P-01 information shown | 06, 16 | Raymond |
| C07 | 500 g boundary | 05, 06, 10, 16, 20 | Earn |
| C08 | 10-person boundary | 06, 10, 16, 20 | Raymond |
| C09 | Token erased after 24 h | 15 | Earn |
| C20 | One reading traced to the phone | 05, 16, 18, 22 | Juji |
| C21 | Invalid value rejected | 03 | Timila |
| C22 | State report names the command | 13, 17, 20 | BMK |
| C23 / F-01 | Duplicate stored once | 02, 04, 07 | BMK |
| C24 / F-02 | Raw kept after SQL write failure | 14 | Timila |
| C25 / F-03 | Invalid value rejected with a reason | 03 | Earn |
| C26 / F-04 | Safe 503, then readable again | 21 | Raymond |
| C30 | Stopwatch: manual vs prototype | 16, 27 | Juji |

## 6. Git workflow for each handoff

Never run `git fetch`; use `git pull` (professor's rule). Commit or stash unrelated local changes first.

```powershell
git switch main
git pull
git switch -c w<N>/<topic>
```

Build only the assigned feature, then run the local checks on Python 3.12:

```powershell
python -m compileall -q actuators backend-api configurations database devices environment frontend-web gateway ingestion sensors tools mqtt_connection.py registration_client.py
python -m unittest discover -s tests
```

Stage only your own files and push:

```powershell
git status --short
git add <owned-files>
git diff --cached
git commit -m "<case>: describe the change"
git push -u origin HEAD
```

Open a PR to `main` with the template filled in. Include the planned PR number, the issue, the test output and anything not verified. Before merging, merge the latest `main` into your branch and rerun the checks. If `DECISIONS.md` conflicts, keep both sides' entries. If another person's code conflicts, sort it out with them. Never push to `main` directly, evidence included: a direct push runs no checks. The one exception is this file, which Juji pushes. Evidence goes to the `evidence` branch (section 12).

### File ownership rules

- **BMK:** `sensors/`, `actuators/`, `devices/`, `environment/`, `gateway/`, `configurations/` and their tests.
- **Timila:** `ingestion/` except the rules, `raw_events` and trace tables in `database/init.sql`, and their tests.
- **Earn:** `ingestion/rules.py`, `telemetry_events` and the token table in `database/init.sql`, the retention job, and their tests.
- **Raymond:** `backend-api/`, `frontend-web/` and their tests.
- **Juji:** `compose*.yaml`, `tools/s07/`, `tools/project.py`, `group.yml`, Dockerfile versions, `README.md`, and group evidence.
- **Agreed exceptions:** 08 (Timila edits the backend and frontend, Raymond is told first), 17 (Timila edits the command part of `backend-api/`), and 09 and 15 (small edits to `tools/s07/`, Juji is told first).
- **Read-only:** `SCENARIO.md`, `RUBRIC.md`, `STUDENT-GUIDE.md`, `AI-EVIDENCE.md`, `GITHUB-ACTIONS.md`, `fixtures/`, `template/`, `tools/validate.py` and `.github/workflows/`. A new probe fixture for 19 needs both integrators' approval.

### Handoff message template

```text
PR: <planned number / GitHub link>
Owner: <name>
Status: merged into main / blocked / ready for review
Delivered: <feature and interface>
Tests: <actual results>
Next owner(s): <names>
Dependencies or limitations: <none or details>
```

## 7. Final acceptance gate (all members)

- [ ] All 17 public cases in section 5 pass with observed results, including the adjacent boundaries (500 g, 9 persons, 24 h).
- [ ] `docker compose up --build --wait` works from a clean clone, twice in a row, using only the README.
- [ ] One SHOP-01 reading is traced on `test.mosquitto.org` by the observer, then in raw, SQL and the 390 px dashboard with the same event ID.
- [ ] F-01 to F-04 are reproduced and reset from the runbook.
- [ ] Commands are refused without the operator token, and every state report names its command.
- [ ] No password, token or real personal data in git, logs or API errors.
- [ ] The full test suite has 0 failures, and both GitHub workflows are green on the final merge.
- [ ] The group answer covers purpose, lawful access, 24 h retention, erasure, PDPA rights and the non-identifying alternative.
- [ ] Each member has one AI-use file and one reflection file, and can explain every decision without notes.
- [ ] The ZIP comes from the final merge commit, its checksum matches, and the Canvas upload is confirmed.

## 8. Planning assumptions

- This is a merge order, not a calendar. No deadline is recorded in the repo.
- Two assignments changed from the old plan and need the owners' OK: Timila takes the personal-records removal (D-011b already names W2 as helper), and Earn takes the "full" rule (Earn agreed to both rules in issue #3).
- C25 needs no separate code PR, because PR 03 already rejects X25 with a reason. Earn proves it live in 25.
- The old task IDs map as follows: T01 → 01; T02 → issue #12; T04 → 11; T05 → 04; T06 → 07, 13; T07 → 09, 13; T08 → 07; T09 → 02; T10 → 03; T11 → 14; T12 → 05; T13 → 15; T14 → 03, 25; T15 → 10, 16, 20; T16 → 16; T17 → 21; T18 → 22; T19 → 27; T20 → 19, 22; T21 to T23 → 23 to 27; T24, T25 → 28+. T03 is split over 02 and 15.

## 9. The project and how we are graded

We extend the Lesson 11 connected-home demo (sensors → MQTT → ingestion → PostgreSQL → FastAPI → dashboard) into **SHOP-01**: synthetic camera tokens, product selections, shelf weight and customer count, with a camera shutter, product display, shelf indicator and entrance display. Privacy is graded: synthetic data only, token suppression, 24 h retention with erasure, a PDPA explanation, and a comparison with a non-identifying alternative.

- **70 shared points:** execution (25), functional, data and reliability (25), quality, security, privacy and cost (20).
- **30 individual points:** viva (20, no notes and no AI) and peer review (10).
- **Automatic fail triggers include:** not being able to identify your own contribution, submitted credentials or unsafe personal data, non-repeatable tests, and a peer review average below 50.

So every member owns one clear slice **and** can explain every other slice and decision. The agent's job is to make its human understand the work, not only to produce code.

## 10. Roles

| Member | Workstream | Main cases | GitHub username | PRs reviewed by |
|---|---|---|---|---|
| BMK | W1: devices and gateway | C01, C05, C22, C23 (F-01) | WhoTFIsBMK | Timila |
| Timila (co-integrator) | W2: ingestion and raw store | C02, C21, C24 (F-02) | timila06 | Earn |
| Earn | W3: processing and SQL | C03, C07, C09, C25 (F-03) | Piyawee02 | Raymond |
| Raymond | W4: dashboard and control | C04, C06, C08, C26 (F-04) | dannyboymomo-dot | Juji |
| Juji (integrator) | W5/6: recovery, reproducibility, cost | C20, C30 | Jumbo-Juice | BMK |

Juji and Timila approve and merge every PR into `main`. Review within hours; if a reviewer is blocked, an integrator reviews instead.

## 11. Rules for every person and every agent

If this file conflicts with `SCENARIO.md`, `RUBRIC.md` or `STUDENT-GUIDE.md`, those win. Tell your human about the conflict; do not resolve it silently.

**Before changing anything:** read the files you will change, state the plan and the files, and wait for your human's go-ahead. Check the result against the fixture case afterwards. Build the smallest version that passes the case first. If an upstream interface is missing, code against the fixture and say so in the PR.

**Data and security**
- Synthetic data only. Never real images, faces, names, credentials or paid recognition calls.
- Never commit secrets. `test.mosquitto.org` is public: publish only synthetic data with a fresh, unpredictable run ID.
- No stack traces, internals or tokens in API responses or logs.

**Git**
- Follow section 6. One branch and one PR per issue, linked to the issue. Evidence steps 23 to 26 are the exception: they share the `evidence` branch.
- Never use `git add -A` or `git add .` without checking `git status` first.
- Commit from your own GitHub account with your linked email. For pair work, add `Co-authored-by:` with the teammate's GitHub identity.
- If a merge conflicts, stop and resolve it with your human. Never discard a teammate's changes.

**Every choice needs a "why"**, because the viva asks for it
- Project-level decisions (architecture, data formats, boundaries, security, anything another person depends on) go in `DECISIONS.md`, in the PR that implements them. Number ranges: W1 D-100 to 199, W2 D-200 to 299, W3 D-300 to 399, W4 D-400 to 499, W5/6 D-500 to 599. D-001 to 099 are for team decisions.
- Choices inside one PR go in its **Design rationale** section: the cases covered, the data flow, the options considered, why this one, the trade-off, and how it was verified.
- If a reasonable person could have chosen differently, it needs a reason. If you cannot explain a choice in your own words, it is not done.
- Keep viva question-and-answer notes out of the repo and the ZIP.

## 12. Evidence

| File | Written by | When |
|---|---|---|
| `evidence/ai-use/<student-id>.yml` | Each person | Steps 23 to 27, on `evidence` |
| `evidence/individual-reflections/<student-id>.yml` | Each person | Steps 23 to 27, on `evidence` |
| `evidence/debugging.yml` | BMK F-01, Timila F-02, Earn F-03, Raymond F-04 | Steps 23 to 26, on `evidence` |
| `evidence/group-answer.yml` | Story owners draft, Juji assembles | PR 27 |
| `evidence/cost-benefit.yml` | Juji; everyone reports their development hours | PR 27 |

**How the shared branch works**
1. Juji created `evidence` from `main` after 22 was merged.
2. Everyone pushes their own files, from their own GitHub account. 10% of the grade is peer review and contribution evidence, checked against dated GitHub work.
3. `debugging.yml` is the only shared file. Edit only your own failure case, and pull right before you push.
4. Only `evidence/` changes on this branch. A code fix still goes to `main` through its own PR, and Juji then merges `main` into `evidence`.
5. No check runs on pushes to this branch. CI checks everything once, in PR 27.
6. Juji opens 27 when all files are in. Merge it with a merge commit: a squash would fold everyone's commits into one.

```powershell
git pull
git switch evidence
git pull
git add evidence/<your-files>
git commit -m "evidence: <your name>, <what>"
git pull --no-rebase
git push
```

- Evidence is YAML only: no Markdown, TXT or screenshots in `evidence/`. Each text field is at most 3000 characters, and student IDs are quoted strings.
- AI-use files are written at the end, not in each PR. Keep private notes as you go of each material AI interaction: tool, purpose, prompt summary, adopted / adapted / rejected, and how you checked it.
- Give AI tools synthetic data only, never credentials or personal data.

## 13. Agent start prompt

Give your agent this whole file, then:

```text
I am <name>, owner of <W#> in the plan above. My task now: planned PR or step <number>.
0. Run `git pull` first (never `git fetch`) and show me `git status`.
1. Check that every PR mine depends on is merged. Read the files for this task and summarise what exists.
2. Check DECISIONS.md for decisions that limit this task. If one is missing, propose it with options and a recommendation; do not decide alone.
3. Propose a plan: files to change, approach, and how to verify it against the fixture case. Wait for my go-ahead.
4. Implement and verify, then draft the PR description with its Design rationale and any new DECISIONS.md entry.
5. Explain the change to me as if I will be examined on it without notes.
```

## 14. Update log

| Date | Change |
|---|---|
| 2026-12-12 | File created from `TEAM-PLAN.md`, fixtures and GitHub state. Replaces the deleted GitHub Project. |
| 2026-12-12 | No GitHub changes. Earn cleared to start W3 (T12 first). T03 status refined; C25/C21 overlap noted; `'"full"'` bug found in `init.sql`. |
| 2026-12-12 | PR #6 (C21) approved by Earn; T14 unblocked. T05 plan proposed; found ingestion cannot start on `main` (no `PUBLIC_MQTT_RUN_ID` in compose), fixed in T05. |
| 2026-12-12 | T05 built on `w5/t05-secrets-cli`: generated secrets + run ID in compose (D-501), `s07` CLI in `tools/s07` (D-502); verified on a live stack. Fixes ingestion start on `main` once merged. AI-use evidence moved to the end (team decision). |
| 2026-12-12 | PR #6 merged (T10 done). T05 pushed: PR #8 open, reviewer BMK; interface issue #7. Verified live after merging main: C21 rejected, C02 stored, X20 waits for W3. |
| 2026-12-12 | Fifth check. PR #8 (T05) merged. PR #11 (T12, Earn) open but conflicting with `main`. Timila's review: PR #11 runs the rule inside `transform()`, before raw insert. Issue #3 agreement (Earn's comment) puts it after raw insert and before the typed write. X07 (`shelf_weight_g`, `threshold_g`) is rejected by the CLI validator ("sensor_field is not supported"); needs an agreed adapter. Issues #12–#16 open for T02 and BMK's cases. |
| 2026-12-12 | Posted the fixture adapter proposal on PR #11 (comment 7646894949): the CLI converts X06, X07 and X08 to the standard format. Awaiting Timila and Earn. PR #11's only conflict is `DECISIONS.md`. |
| 2026-12-12 | Timila and Earn agreed to the adapter. PR #17 opened (D-503, reviewer BMK): X06 and X07 verified live, X07 with Earn's pushed rule. X08 still waits for the customer-count rule. Earn finished the PR #11 rework locally; not pushed yet. |
| 2026-12-12 | GitHub #11 and #17 merged; tests on `main`: 163 run, the 3 known roster failures. Plan rebuilt as a numbered PR sequence (01 to 28+) in the style of the SOA project timeline. New findings: the backend still reads Lesson 11 columns (11), CI probes still target Lesson 11 (19), and the roster failures would block CI in 27 (12). |
| 2026-12-12 | Timila's GitHub #18 (planned 14, C24) merged. It also fixed the `'"full"'` status in `init.sql`. Earn pushed `d7236fa` (X07 test uses the shared adapter) to `w3/c03-low-stock` after #11 was merged, so it is not on `main`; it ships in 10. |
| 2026-12-12 | Merged `TEAM-PLAN.md` into this file (sections 9 to 13) and retired it. |
| 2026-12-12 | Built 12 locally: 0 failures in the normal suite, all images on Python 3.14.7, live stack checked. One database-only personal-records test still fails on `main` too; 08 removes it. |
| 2026-12-12 | Opened GitHub #19 (planned 12), reviewer BMK. |
| 2026-12-12 | GitHub #19 (12) and #20 (10) merged. `main` at `c221f4c`: 173 run, 0 failures, 24 skipped. Live stack: X04 and X08 stored as `full`, 9 persons `normal`, X07 `low_stock`, X21 rejected. The telemetry API returns 503 until 11 is merged. |
| 2026-12-12 | GitHub #21 (08) merged. `main` at `9714e42`: 150 run, 0 failures, 20 skipped (fewer tests because the personal-records ones are gone). With a test database: 0 failures. Clean start has no demo tokens or personal-records tables. Command routes have no token check until 17. Telemetry API still 503 until 11. |
| 2026-12-12 | GitHub #22 (09) merged. `main` at `c817bf4`: 156 run, 0 failures, 22 skipped. Live: X01 and X05 traced as `suppressed`, no raw or typed row, no token in any service log. Checked BMK's US-02 and US-05 issues: no code yet. For 07 and 13: keep tokens out of `sensors/main.py` and `gateway/gateway.py` logs, send `collection_allowed` with every token, accept fixture-style command IDs. For 16: show the X05 event ID and `suppressed`. For 18: the observer must hide token values. |
| 2026-12-12 | BMK opened GitHub #23 (07), reviewer Timila. Tested at `4dd4923`: 155 run, 0 failures, 20 skipped; on a live stack, SHOP-01 shelf, count and product readings reach raw and SQL, the traced shelf reading kept its event ID, and no token is in the logs. Lesson 11 sensors are still there; remove them in 13. |
| 2026-12-12 | No new merges; `main` still `c817bf4`. Issue #12 fully answered: `command_event_id`, operator scope checked by the backend only, SHOP-01 admitted from the static list. Timila requested changes on #23; BMK fixed all three in `fcc9aa5`. Tested: 164 run, 0 failures, 22 skipped; C23 and a repeated device message each give one raw and one SQL row. Raymond opened #24 (API contract). |
| 2026-12-12 | Reviewed #24 (API contract): 5 changes asked before 11. Issue #12 closed (message format agreed). #23 (07) merged, `main` at `3047fef`, same content as the tested `fcc9aa5`. Issue #16 closed. |
| 2026-12-12 | Built 18 locally (`s07 observe`, D-504): 178 run, 0 failures, 22 skipped. Local live stack: 20 messages recorded, tokens hidden, same event IDs in raw and SQL, reconnects after a broker restart. The public-broker check is still open: `test.mosquitto.org` closed every connection at 09:27 UTC, even from a bare client, while another public broker worked. Retry before merging 18, and well before evidence day. |
| 2026-12-12 | BMK opened GitHub #25 (13), not reviewed or tested yet. Earn opened issue #26 for C09 (15). 13 of 28 planned PRs are merged. |
| 2026-12-12 | Opened GitHub #27 (planned 18), reviewer BMK. `test.mosquitto.org` still down at 09:30 UTC; run the public-broker check before merging. |
| 2026-12-12 | Public-broker check for 18 retried at 09:33 and 09:35 UTC, from the home network and a phone hotspot: `test.mosquitto.org` dropped every connection on both, so it is an outage on their side. Still open. |
| 2026-12-12 | GitHub #25 (13) merged with Timila's approval; `main` at `4631c1d`. Tested `main` plus #27 together: 185 run, 0 failures, 22 skipped. Live: close shutter gives a separate state report quoting `s07-command-01`, no token in the next 70 s, no raw or SQL row for the command, and `s07 observe` records the pair. For 17: the gateway needs `timestamp` in the command, which fixture X22 lacks. For 22: the shutter reset is stop sensors, `s07 reset --yes`, restart environment, start sensors. Issue #24 (API contract) revised, all 5 changes in. `test.mosquitto.org` still down at 11:29 UTC. |
| 2026-12-12 | GitHub #27 (18) merged at 11:33 UTC without a recorded review; `main` at `ee8d5c7`: 185 run, 0 failures, 22 skipped. 15 of 28 planned PRs are merged. The public-broker check stays open. |
| 2026-12-12 | 19 built locally on `w5/ci-shop-probes`: 192 run, 0 failures, 22 skipped. The real `runtime` step stops at the dashboard API with 503, because 11 is missing. With a stand-in for that one API answer, every other step passes. The real run has to be repeated after 11 merges. |
| 2026-12-12 | Raymond pushed `w4/read-api` (`1091716`) for 11. Tested with 19 on top of `main`: 204 run, 0 failures, 22 skipped; the real `python tools/project.py runtime` step passes. X02, X06, X08 and X20 from the API match SQL; X05 gives no reading and a `suppressed` trace; no token in any answer; database stopped gives 503. Raymond still has to open the PR. |
| 2026-12-12 | GitHub #29 (19) and GitHub #28 (Earn's 15) opened. #29 waits for 11. |
| 2026-12-12 | GitHub #30 (11) merged at 11:54 UTC from Juji's account without a recorded review; `main` at `8ba84ca`. `main` plus #29: 204 run, 0 failures, 22 skipped; the real runtime step passes. #28 tested together with #29 and #30: 211 run, 0 failures, 2 skipped with a test database; a 25 h token row is erased live, a 23 h row stays, reset keeps another run's row, and no token appears in raw, SQL, traces or logs. Gap: `GET /api/v1/traces?stage=token_expired` gives 400 until the stage is added to the API's list. |
| 2026-12-12 | Issue #24 (API contract) closed. Test results and the `token_expired` request posted on GitHub #28. For the C09 evidence, X09 arrives expired and is never stored, so the erasure has to be shown with a stored row that passes 24 hours. |
| 2026-12-12 | `test.mosquitto.org` accepted one connection at 12:02 UTC, then refused 8 of 8 at 12:03. Still not usable; public-broker check not run. GitHub #28 is out of draft, and Raymond will approve it once `token_expired` is added. |
| 2026-12-12 | Plan change: evidence steps 23 to 26 no longer have PRs. Everyone pushes to a shared `evidence` branch, and 27 is the single evidence PR. That makes 24 planned PRs instead of 28. Raymond approved GitHub #28 at 12:08 UTC on `6f08212`, before the `token_expired` line was added. |
| 2026-12-12 | This file is now in the repository, for everyone to pull. Timila took over 17 from Raymond and opened GitHub #31. |
| 2026-12-12 | GitHub #31 (17), #28 (15) and #29 (19) merged; `main` at `455c0f6`, the same code I tested before the merges: 212 run, 0 failures, 2 skipped with a test database. Live: close shutter by the operator API, no token in the next 70 s, X01, X05 and the command leave no rows. The documented reset (stop sensors, `s07 reset --yes`, restart environment and backend, start sensors) reopens the shutter, tokens flow again, and a second command closes it. Open: `token_expired` was not added in #28, so it moves to 16. |
| 2026-12-12 | Issues #13 (C01) and #14 (C22) closed after the live test. #26 closed with #28. Only #15 (C05) is open: the dashboard still has to show X05 as `suppressed` (16). |
| 2026-12-12 | 22 built locally, except the dashboard parts. The new README replaces the per-PR notes, and `s07 inject --value` sends the values next to a limit (D-506). I ran the README's own commands twice from a clean start: every case except C30, and F-01 to F-04 twice in each run, gave the documented result. 216 run, 0 failures, 2 skipped with a test database. The API side of F-04 already works (safe 503, then the same event is readable), so 21 mostly needs the dashboard message. Someone other than Juji still has to repeat the runbook, and the public-broker section is untested. |
| 2026-12-12 | Opened GitHub #32 (22) as a draft, reviewer Timila (instead of BMK). Timila can already repeat C20 and F-01 to F-04 from its README. |
| 2026-12-12 | GitHub #33 (16) merged at 13:25 UTC by accident, before the review was posted; `main` at `610d13e`. X20, X06 and X08 match SQL at 390 px. Opened GitHub #34, reviewer Raymond, for what was missing: P-01 product information, the `token_expired` and `suppressed` trace filters, and automatic refresh. With it: 213 run, 0 failures, 25 skipped, and checked live. The old actuator table shows wrong states until 20. |
| 2026-12-12 | Timila repeated C20 and F-01 to F-04 twice each from the README in GitHub #32, and all results matched. The literal clean build is still unconfirmed by someone other than Juji, because Docker Hub could not be reached from Timila's PC. For 21: with the database down, the API takes 3 to 8 seconds to answer 503. |
| 2026-12-12 | GitHub #34 approved by Raymond and merged at 13:53 UTC; `main` at `83bf4dd`. 16 is complete. The README (22) with `main` and the dashboard steps of 16 added, pushed to GitHub #32 as `5985558`: 217 run, 0 failures, 25 skipped, and its own commands passed again from a clean start. |
| 2026-12-12 | GitHub #35 (20) approved by Juji and merged at 14:21 UTC; `main` at `5e8dee6`, the same code as tested: 213 run, 0 failures, 25 skipped. Live at 390 px: all four commands give a matching reported state, 401 and 403 are refused, no answer gives `timed_out`, no token in logs, MQTT or browser storage, and the documented reset works. Press Ctrl+F5 once after pulling: browsers can keep the old script, and then no button works. 21 should fix that. |
| 2026-12-12 | GitHub #36 (21) approved by Juji and merged at 14:48 UTC; `main` at `b3c0af4`, the same code as tested: 213 run, 0 failures, 25 skipped. F-04 live at 390 px: safe 503, clear messages in the readings, event search and commands, and after the restart `s07-failure-04` is readable again. Old scripts no longer stay in the browser cache. All W1 to W4 code is merged; only 22 and the evidence are left. |
| 2026-12-12 | GitHub #32 (22) at `7dae6a1`: the README now has the dashboard controls and the outage message. Timila confirmed the dashboard steps and the full build, but the first build stopped with `iot-lesson-11-simulator:local already exists`. Cause: four services saved the same image name in parallel. Now each has its own name. Five clean builds in a row passed, all README checks passed, the CI runtime step passes locally, and the suite gives 217 run, 0 failures, 2 skipped with a test database. Open: the public-broker test and the final review. |
| 2026-12-12 | Juji opened GitHub #37 (extra, closes #15; reviewer Timila) at `b9453f5`: the gateway no longer logs the contents of invalid sensor messages, which could include a token. 214 run, 0 failures, 25 skipped. Live: X05 after `close shutter` is `suppressed`, leaves no raw, telemetry or token rows, and the token is in no service log. |
| 2026-12-12 | GitHub #37 (extra) approved and merged by Timila at 15:40 UTC; `main` at `9facfc3`, the same code as tested. Issue #15 is closed, so no issues are open. |
| 2026-12-12 | `test.mosquitto.org` is down; two other groups see the same. Juji decided to skip the public-broker test for now, so it no longer blocks 22. README section 9 and the public-broker check from 18 are still untested. Try once more before the final submission, because staff also compare external MQTT results (RUBRIC.md, step 2). |
| 2026-12-12 | GitHub #32 (22) approved by Timila and merged at 16:27 UTC; `main` at `f23ba49`. Timila's clean build worked on the first try, so the image-name fix is confirmed. On the merged `main`: 218 run, 0 failures, 2 skipped with a test database; frontend 14 passed; `python tools/project.py runtime` passes locally. All code is merged. The `evidence` branch is created from `main`, so 23 to 26 can start. |
| 2026-12-13 | C30 is measured: manual log 14.9 s, dashboard 18.5 s, so the dashboard was 3.6 s slower (one operator, one timed run each, both answers correct). `evidence/cost-benefit.yml` is pushed to `evidence`. Development hours are an estimate of 12 per person; BMK, Timila, Earn and Raymond still have to confirm theirs. Juji still has to do US-01, US-07, the AI-use file, the reflection and `group-answer.yml`. |
| 2026-12-13 | Timila pushed the AI-use record, the reflection and F-02 to `evidence` (`0ccfebf`). `debugging.yml` now exists: BMK, Earn and Raymond fill in only their own blank case (F-01, F-03, F-04), and pull right before pushing. US-06 and the drafts of US-02 to US-05 are still needed for `group-answer.yml`. US-01 and US-07 are drafted. |
