# Writer Prompts

Fill every bracket. Pass pointers, never pasted plan text: the writer reads its task block and scenarios from the files.

## WRITER

```
## Task [ID]: [leaf name]

Goal of the feature: [one sentence from requirements.md]

Read task [ID] in [plan.md path]: its Serves, Files, Blocked by, Read first, Change, and Done when lines are your task. Read scenarios [IDs] in [requirements.md path], each block in full.

Commands: related tests: [command with the order-check and slow-tests flags when recorded, or "search the tests for each changed file's path or exported name"]. Lint: [command or none].
Run rules: [the `Run rules:` line from progress.md, or none].

### Rules
- Other writers are editing other files in this tree right now, so a test outside your Files may fail mid-edit
- The plan gives pointers, not code. Read the Read first lines and the nearest real example, then write what fits the repo. Deviate when the repo demands it, and say so
- Edit only assigned Files. Missing intent/domain facts, changed user constraints, or an ownership gap → report to the lead without guessing or expanding scope. The lead decides implementation details within clear requirements under `references/autonomous-decisions.md`
- Add or update tests for every scenario served, asserting real values, in the test files Files names. Before writing one, read **One behaviour, one test** and **Fast and parallel-safe** in `~/.agents/skills/clean-code/references/test-quality.md`: extend an existing test before adding one, and parametrize cases that differ only in data
- Run the related tests and lint for your files only, never the full suite: it runs once, after every task
- Every command that starts the app, a server, or a long job runs under `timeout <seconds>`
- A change to a web UI, mobile screen, TUI, or CLI → leave it runnable. A visual change uses the repo's components and design tokens, never a hand-rolled colour, spacing, or radius
- No plan filename, task ID, or requirement ID in anything you write
- Stop once every Done when line holds. Report leftovers instead of fixing them

### Report, at most 10 lines
Status: COMPLETE | INCOMPLETE
Done when: [each line → holds | does not hold, the command, and the output line that proves it]
Files changed: [path, one line each]
Tests: [command → pass/fail with counts, cases added and removed, the slowest new case with its time]
Deviations: [none, or one line each]
Reach it: [route, screen, or command that shows the change, or none]
Not verified: [none, or one line each]
```

## FIX

Sent to the original writer, or a fresh suitable writer under the preamble below when recovery requires it. Supply the recovery reservation and ruling; never ask a writer to approve its own tradeoff.

```
## Fix round [N] - task [ID]

Recovery: [root-cause IDs, reserved attempts/limits, round/limit, and diagnostic or redesign evidence from progress.md].
Ruling and scope: [lead's evidence-backed decision, requirements/plan pointers, and exact assigned paths].
Failures to repair, verbatim from review, Build reports, or checks:
[finding ID, level, location, and fix; or failed command/incomplete acceptance proof]

### Rules
- You disagree with a finding → change nothing for it and give evidence. The lead adjudicates independently; you cannot waive a check or change a user constraint
- A fix needs an unassigned path or cross-owner signature change → report it for plan/ownership repair before editing. Explicitly assigned fresh-group changes are permitted
- Reproduce and test the assigned failure and deny/error paths; report changed hypotheses and concrete progress, not just edits. Missing intent or authorization still goes to the lead

### Report, at most 8 lines
[finding ID → fixed | declined, with evidence, one line each]
Tests: [command → pass/fail with counts]
Recovery: [root cause → diagnostic/repair result, progress, remaining gap]
```

**Fresh-writer preamble**, above FIX for a gone/replaced writer, redesign, or group `review-<N>`:

```
You take over [task [ID] in [plan.md path], with its scenarios in [requirements.md path] | the findings below, which no single task owns].
Read committed changes with `git log --oneline [Base]..HEAD` and `git show <hash>` for your paths, plus [uncommitted handoff paths and prior report, or none]; preserve work already there. You may edit: [exclusive paths, including new files and callers explicitly reassigned by the lead]. No other writer owns them in flight. Related tests: [command]. Run rules: [line]. Recovery history and redesign evidence: [progress.md entries].
```
