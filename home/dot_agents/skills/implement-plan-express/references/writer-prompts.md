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

Sent by message to the writer that made the change, or to a fresh writer under the preamble below. For group `review-<N>`, drop the last rule: making those changes is that writer's job.

```
## Fix round [N] - task [ID]

Findings on your change, verbatim from the review:
[each finding with its ID, level, location, and fix]

### Rules
- You disagree with a finding → change nothing for it and give your evidence. The judge rules on it
- A fix that needs a new file, or a signature other code calls → stop and say so. It goes to its own writer

### Report, at most 8 lines
[finding ID → fixed | declined, with evidence, one line each]
Tests: [command → pass/fail with counts]
```

**Fresh-writer preamble**, put above the FIX prompt when the original writer is gone, or for group `review-<N>`:

```
You take over [task [ID] in [plan.md path], with its scenarios in [requirements.md path] | the findings below, which no single task owns].
The feature's change is committed: `git log --oneline [Base]..HEAD`, and `git show <hash>` for the commits that touch your paths. You may edit: [paths]. Group `review-<N>` only: you may also create [new paths] and change the signatures the findings name, updating every caller inside your paths. Related tests: [command]. Run rules: [line].
```
