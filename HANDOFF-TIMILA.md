# Handoff to Timila: Group 09, S07

From Juji. You now manage the final steps. Deadline: midday, 13 Dec.
Everyone confirmed about 12 hours of work each.

## State (13 Dec, about 04:00)

Branch `evidence` (last commit f4c54ef). No open PRs. All code is merged.

| Who | Done | Missing |
|---|---|---|
| Juji | AI-use, reflection, cost-benefit, C30 result | US-01 and US-07 are in my local `drafts/` (see below) |
| Earn | F-03 live run, AI-use, reflection, integrity confirmation, US-03, US-02 (C09) | nothing |
| BMK | F-01, AI-use, reflection, US-02 (C01, C05), US-05 (C22) | nothing |
| Raymond | nothing | F-04 live run, AI-use, reflection, US-04 (C04, C08) |
| You | F-02, AI-use, reflection | remove the outdated notes from your AI-use file, post US-06 |

Stories are comments on GitHub issue 38.

## Your steps

1. Remove the outdated notes from `evidence/ai-use/6704864019.yml` (lines 2, 16, 53, 107, 140, 176, 213, 244, 317). Look for: "No commit or push yet", "await Timila review", "Timila must review this reconstructed record", "files remain uncommitted".
2. Post US-06 on issue 38: C21, a summary of F-01 to F-04.
3. Push Raymond. He must run F-04, fill in only F-04 in `evidence/debugging.yml`, add his AI-use file and reflection, and post US-04.
4. Fix the top comment in `evidence/debugging.yml`: F-01, F-02 and F-03 are filled in, only F-04 is open.
5. When all is in: assemble `evidence/group-answer.yml` from the drafts and the story comments. I will send you `group-answer-juji.yml` and `group-answer-shared.yml`.
6. Check: `uv run --python 3.12 --with pyyaml --with jsonschema python tools/project.py check`. The only failure now is the missing `evidence/group-answer.yml`.
7. Commit, push, open PR `evidence` to `main`. BMK and Timila review. Use a merge commit, never squash.
8. After the merge: check that CI is green, try test.mosquitto.org once more, make the ZIP for Canvas.

## Rules

- Never write or complete a teammate's evidence. Never invent results.
- Repo is public: no secrets, emails or tokens.
- No attribution lines in commits or PRs.
- Do not claim the public broker was verified unless it really works. It was down on 12 Dec.
- Do not use `git fetch`.
- Ask the owner before you change their file.
