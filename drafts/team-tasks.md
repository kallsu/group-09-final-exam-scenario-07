# Group 09: what is left for the evidence

Find your name and do the steps in order. Juji puts everything together when all parts are in.

| Who | Failure case | Stories to post | Files |
|---|---|---|---|
| **BMK** | F-01 | US-02 (C01, C05) and US-05 (C22) | AI-use and reflection |
| **Earn** | F-03, live run | US-03 (C02, C03, C06, C07) and the C09 part of US-02 | Confirm the reflection |
| **Raymond** | F-04 | US-04 (C04, C08) | AI-use and reflection |
| **Timila** | F-02 is done | US-06 (C21 and a summary of F-01 to F-04) | Clean up the AI-use file |

## Rules for everyone

- Only write what really happened. Say who ran it: you, or your AI tool with you checking the result.
- In `evidence/debugging.yml`, change **only your own case**.
- The repo is public: no operator token, passwords or email addresses.
- Post stories as comments, from your own account, on https://github.com/kallsu/group-09-final-exam-scenario-07/issues/38. The format is in the issue. Do not push story files to `evidence/`.

**Get the branch before you start:**

```powershell
git pull
git switch evidence
git pull
```

**Start the system and get your run ID:**

```powershell
docker compose up --build --wait
docker compose exec backend python -m s07 run-id
```

**Push your files when you are done:**

```powershell
git add evidence/<your-files>
git commit -m "evidence: <your name>, <what>"
git pull --no-rebase
git push
```

## BMK

1. Run **F-01** from README section 8 (send X23 twice). Reset and run it again.
2. Fill in only F-01 in `evidence/debugging.yml`:
   - `observed`: what you saw on MQTT, in raw, SQL and the trace, with your run ID and the time
   - `diagnosis`: why the second message is not stored again
   - `rerun_outcome`: the result after the reset
   - `evidence_refs`: the files that show it
3. Add your AI-use file and your reflection: `evidence/ai-use/<your-student-id>.yml` and `evidence/individual-reflections/<your-student-id>.yml`. The `ai_entry_ids` in the reflection must match the entry IDs in the AI-use file.
4. Push.
5. Post US-02 (C01, C05) and US-05 (C22) on the issue.
6. Tell Juji if about 12 hours of work is right for you, or send your number.

## Earn

Your first push has arrived, thank you.

1. Run **F-03** live from README section 8 (send X25). Reset and run it again.
2. Replace the "pending" parts of F-03 in `evidence/debugging.yml` with what you saw: the reject reason, no raw row, no SQL row, your run ID and the time.
3. Read your reflection. If everything is true, add `integrity_confirmation: true` at the end.
4. Push.
5. Post US-03 (C02, C03, C06, C07) and the C09 part of US-02 on the issue.
6. Tell Juji if about 12 hours of work is right for you, or send your number.

## Raymond

1. Run **F-04** from README section 8 (send X26, stop postgres, check, start it again). Reset and run it again.
2. Fill in only F-04 in `evidence/debugging.yml`:
   - `observed`: the 503 message in the API and on the dashboard, with your run ID and the time
   - `diagnosis`: why the API cannot answer, and why the message shows no details
   - `rerun_outcome`: the same event is readable again, and the result of your second run
   - `evidence_refs`: the files that show it
3. Add your AI-use file and your reflection: `evidence/ai-use/<your-student-id>.yml` and `evidence/individual-reflections/<your-student-id>.yml`. The `ai_entry_ids` in the reflection must match the entry IDs in the AI-use file.
4. Push.
5. Post US-04 (C04 and C08, also with 9 persons) on the issue.
6. Tell Juji if about 12 hours of work is right for you, or send your number.

## Timila

F-02 is complete, so there is nothing to do there.

1. Remove the outdated notes from your AI-use file: "No commit or push yet", "await Timila review", "Timila must review this reconstructed record" and "the local files remain uncommitted". They contradict your confirmation.
2. Push.
3. Post US-06 on the issue. Write C21 and F-02 now, and add F-01, F-03 and F-04 when the others have pushed theirs.

## Help

- Steps for every case: README sections 3 to 8
- Format of the files: `template/ai-use.example.yml`, `template/individual-reflections.example.yml` and `template/debugging.example.yml`
- Each text field can have at most 3000 characters. Student IDs stay in quotes.
