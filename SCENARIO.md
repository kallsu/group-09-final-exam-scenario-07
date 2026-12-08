# S07 - AWS Shop

Lesson 11 starter simulates connected-home temperature, PM2.5, smoke and gas devices with manual air-conditioner/fan commands and scoped fictional personal-record access. Extend its telemetry, validation, SQL, dashboard and reported-state pattern to synthetic shop feature tokens, product selections, shelf weight and occupancy, with shutter, product, stock and entrance effects; compare a non-identifying count/selection alternative.

Use synthetic camera feature tokens and product-selection events only; never collect real images, face templates, identity, credentials or paid recognition calls. Explain facial-data purpose, lawful access, short retention, erasure and PDPA rights; compare non-identifying count and selection events.

Use the seven US codes in issues and the [group answer](template/group-answer.schema.yml). Trace the cases, requirements and fixtures through the [synthetic case matrix](fixtures/scenario-cases.yml). Record run and event IDs, observed results, broker, raw, SQL, browser and log evidence. Use fresh event IDs except for deliberate duplicate delivery.

## US-01 - Read current conditions from a phone

As a shop operator, I want to see the latest readings on my phone so that I can decide where to act first.

Trace `S07-C20 - S07-R20 - S07-X20`.

```gherkin
Scenario: AC-01 S07-C20
  Given SHOP-01 shelf_weight is 450 g with scoped synthetic event ID.
  When Publish fixed event; inspect independent MQTT observation, raw row, SQL row and phone view.
  Then One raw and one SQL row for s07-trace-01: shelf_weight = 450 g, low_stock = true; phone browser at 390 px shows identical source event ID, value, unit and status.
```

## US-02 - Enforce collection and retention limits

As a shop operator, I want the shutter and token retention to follow the collection rules so that the shop uses only the data it needs.

Trace `S07-C01 - S07-R01 - S07-X01`.

```gherkin
Scenario: AC-02 S07-C01
  Given Synthetic SHOP-01 reading satisfies collection_allowed false.
  When Inject S07-X01 and issue close shutter through authorised network control.
  Then camera shutter reports closed; subsequent synthetic facial token is not collected.
```

Trace `S07-C05 - S07-R05 - S07-X05`.

```gherkin
Scenario: AC-03 S07-C05
  Given Fixed synthetic fields: {"collection_allowed": false, "feature_token": "synthetic-token-A", "role": "operator"}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then shutter closed; token absent from raw, SQL and public logs; SQL/browser agree on source event ID and status.
```

Trace `S07-C09 - S07-R09 - S07-X09`.

```gherkin
Scenario: AC-04 S07-C09
  Given Fixed synthetic fields: {"feature_token": "synthetic-token-A", "retention_h": 24, "token_age_h": 25}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then 25-hour-old token erased under 24-hour retention rule; SQL/browser agree on source event ID and status.
```

## US-03 - Show product information and low stock

As a shop operator, I want the display to respond to a product selection and the shelf to flag low stock so that I can help customers and restock promptly.

Trace `S07-C02 - S07-R02 - S07-X02`.

```gherkin
Scenario: AC-05 S07-C02
  Given Synthetic SHOP-01 reading satisfies product code P-01 selected.
  When Inject S07-X02 and issue show P-01 through authorised network control.
  Then product display reports showing P-01; display presents P-01 information.
```

Trace `S07-C03 - S07-R03 - S07-X03`.

```gherkin
Scenario: AC-06 S07-C03
  Given Synthetic SHOP-01 reading satisfies weight below 500 g.
  When Inject S07-X03 and issue turn indicator on through authorised network control.
  Then shelf indicator reports on; low-stock indicator is visible.
```

Trace `S07-C06 - S07-R06 - S07-X06`.

```gherkin
Scenario: AC-07 S07-C06
  Given Fixed synthetic fields: {"catalogue_codes": ["P-01"], "product_code": "P-01"}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then P-01 display shows product information; SQL/browser agree on source event ID and status.
```

Trace `S07-C07 - S07-R07 - S07-X07`.

```gherkin
Scenario: AC-08 S07-C07
  Given Fixed synthetic fields: {"shelf_weight_g": 450, "threshold_g": 500}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then shelf indicator on for 450 g; SQL/browser agree on source event ID and status.
```

## US-04 - Signal that the shop is full

As a shop operator, I want the entrance to show when the occupancy limit is reached so that we can pause admissions.

Trace `S07-C04 - S07-R04 - S07-X04`.

```gherkin
Scenario: AC-09 S07-C04
  Given Synthetic SHOP-01 reading satisfies count reaches 10 persons.
  When Inject S07-X04 and issue show full through authorised network control.
  Then entrance display reports full; entrance display blocks simulated admission.
```

Trace `S07-C08 - S07-R08 - S07-X08`.

```gherkin
Scenario: AC-10 S07-C08
  Given Fixed synthetic fields: {"customer_count": 10, "limit_persons": 10}.
  When Inject the fixture and inspect raw, SQL, browser and reported state; reset and test the adjacent boundary described by the rule.
  Then entrance display full at 10 persons; SQL/browser agree on source event ID and status.
```

## US-05 - Confirm the result of a remote command

As a shop operator, I want a state report from the device so that I can verify the effect of an accepted command.

Trace `S07-C22 - S07-R22 - S07-X22`.

```gherkin
Scenario: AC-11 S07-C22
  Given Authorised operator and synthetic device.
  When Send the authorised close-shutter command for SHOP-01 and observe the separate correlated state report.
  Then Shutter reports closed, the next synthetic token is not collected, and the state report identifies the command.
```

## US-06 - Trace a reading and verify recovery

As a system operator, I want to find where a reading failed so that I can explain what happened and check that service has recovered.

Trace `S07-C21 - S07-R21 - S07-X21`.

```gherkin
Scenario: AC-12 S07-C21
  Given Required numeric value is missing.
  When Inject malformed JSON value through simulator.
  Then Rejected; no raw row and no SQL row for event ID.
```

### F-01 Duplicate delivery

Trace `S07-C23 - S07-R23 - S07-X23`.

```gherkin
Scenario: AC-13 S07-C23
  Given Clean synthetic run with known event-ID lookup.
  When Publish same event ID twice
  Then Exactly one raw and one SQL record; duplicate recorded without duplicate effect.
```

Inspect the correlated event IDs in broker, raw and SQL queries and service logs. Restore only this run, reset its scoped data, rerun and record the observed outcome.

### F-02 Failed SQL write

Trace `S07-C24 - S07-R24 - S07-X24`.

```gherkin
Scenario: AC-14 S07-C24
  Given Clean run; failed and fresh event IDs absent from raw and SQL.
  When Inject one SQL write failure for failed ID, restore writes, query failed ID, then publish fresh post-restore ID.
  Then Failed ID: raw present, SQL absent (missed unless explicit documented replay is run). Fresh ID: one raw and one SQL row. Evidence states whether failed ID was missed or recovered; no implicit retry claim.
```

Inspect the correlated event IDs in broker, raw and SQL queries and service logs. Restore only this run, reset its scoped data, rerun and record the observed outcome.

### F-03 Invalid telemetry

Trace `S07-C25 - S07-R25 - S07-X25`.

```gherkin
Scenario: AC-15 S07-C25
  Given Clean synthetic run with known event-ID lookup.
  When Publish invalid numeric field
  Then Rejected with reason; neither raw nor SQL row created.
```

Inspect the correlated event IDs in broker, raw and SQL queries and service logs. Restore only this run, reset its scoped data, rerun and record the observed outcome.

### F-04 SQL read outage

Trace `S07-C26 - S07-R26 - S07-X26`.

```gherkin
Scenario: AC-16 S07-C26
  Given Clean synthetic run with known event-ID lookup.
  When Stop SQL read or inject read failure
  Then API returns safe HTTP 503 without internal details; after restart, same event is readable.
```

Inspect the correlated event IDs in broker, raw and SQL queries and service logs. Restore only this run, reset its scoped data, rerun and record the observed outcome.

## US-07 - Measure the time saved on a routine check

As a team lead, I want to compare the manual task with the prototype so that I can judge whether the change saves staff time.

Trace `S07-C30 - S07-R30 - S07-X30 - S07-X31`.

```gherkin
Scenario: AC-17 S07-C30
  Given Fixed synthetic task: SHOP-01 shelf A weight 450 g and shelf B weight 800 g, threshold 500 g. Correct answer: Shelf A needs restocking; shelf B does not.
  When Present the identical task to the same role; time manual baseline and implemented prototype from task presentation to correct answer with the same stopwatch procedure.
  Then Record two observed elapsed times in s and their prototype-minus-baseline difference in s; answer is correct in both runs. Before execution, elapsed times and difference are null; annual net/payback remain null without sourced frequency/cost data.
```

## Six workstreams

- W1: Device and gateway - verify S07-C01, S07-C23.
- W2: Ingestion and raw storage - verify S07-C02, S07-C24.
- W3: Processing and SQL - verify S07-C03, S07-C25.
- W4: Dashboard and control - verify S07-C04, S07-C26.
- W5: Failure and recovery - verify S07-C20, S07-C30.
- W6: Reproducibility and cost - verify S07-C20, S07-C30.

Use QoS 1, JSON, a distinct observer and scoped reset. Use the namespace and client IDs in the case matrix. Record commands, read-only queries, state and effect, reset and timeouts in your README. Follow the [student guide](STUDENT-GUIDE.md) and [rubric](RUBRIC.md).
