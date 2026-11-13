# Write-Time Prompt Templates

Prompts for the SCOUT, CODE, and VERIFY spawns. Which agent runs each: the **Role → agent** table in `SKILL.md`. Fill every bracket. An empty bracket means the plan block was not forwarded.

- The subagent inherits **nothing**. Anything it needs and cannot find from a pointer goes in the prompt
- Pass **pointers, not payloads**: the plan's `Read first` lines, symbol names, "follow the pattern in X". Paste code only when ≤10 lines and decisive
- Mode placeholders. In a shared tree, [report directory] is [plan dir]/reports and [scripts directory] is [plan dir]/scripts. In task worktrees, by `references/worktrees.md`, they are the reports and scripts paths its Writer section names, under `<your worktree root>/[relative plan dir]/`. [relative plan dir] is [plan dir] relative to the root of the checkout that holds it, and [base commit] is the base its **Dispatch** names
- Lines marked `(blind test only)` go only into the prompt of a leaf with a `Blind test of:` line, by `references/blind-tests.md`

## SCOUT - context brief (unfamiliar areas, missing pointers)

```
Read-only investigation. Do not modify anything.

Goal: I am about to implement [task description] in this repo.

Find and report:
1. Files and symbols involved: path:line for each
2. Key signatures/types I must match
3. The nearest existing example of this pattern: path:line
4. Test style used for this area: framework, file naming, mocking approach
5. Gotchas: shared state, generated code, migrations, anything that breaks if changed

Constraints:
- Pointers and one-line notes only. Do NOT paste file contents
- If something does not exist, say so explicitly. Do not infer it
- Max 25 lines
```

## CODE - writer prompt

```
## Task [ID]: [task name]

### Part brief
Read [part brief path] first. It holds the Goal, the project rules, the rubric path, the test commands, and the run rules for every task in this part.

### Task block
Read task [ID] in [phase file path]. Its Serves, Files, Blocked by, Read first, Change, and Done when lines are your task.

### Scenarios served
Read [scenario IDs] in [requirements.md path], each block in full.

### Must not break
[Existing callers, public API, persisted data shape, contracts, migrations]

### Do not touch
[Paths outside Files]

### Acceptance
Read the rubric the part brief names. Mandatory Acceptance criteria: [verbatim]. Apply standards while writing. Review may accept low-impact findings. Do not perform speculative cleanup to seek a perfect score.

### Definition of done
The plan gives pointers and shapes, not code to paste. Read the files in Read first and the real conventions, then choose the implementation that fits the repo and meets Done when. Deviate when the repo demands it, and say so in the report.
Every line under Done when holds, verified by you. Stop there, even if you see more to do. Report it instead. Cannot reach Done when inside Files → stop and report. Do not widen the task.

### Self-check and proof (writer proof on only)
Before your first edit, read the Self-check and Proof sections of the `implement-plan-execution` skill's `references/writer-proof.md`: Proof asks for runs before the source changes. Before you report, add the lines they name. Your judge's list: [the SPEC list or the MECHANICAL CHECK Judge list, with its file, as `references/writer-proof.md` names it].

### Task worktree (task worktrees only)
You work in a worktree of your own. Before your first edit, read the Writer section of the `implement-plan-execution` skill's `references/worktrees.md`, and follow it. Base: [base commit]. Plan directory, relative to your worktree root: [relative plan dir].

### Blind test (blind test only)
You write the tests for tasks [IDs] before their code exists, against contract task [IDs] alone. Read their task blocks, their scenarios, the contracts' Files outside the bar list, and the symbols and signatures their `Contract:` and `Change:` lines state, from the plan.
Never open, search, diff, or `git show` these paths at any commit, or look in another writer's worktree: [bar list, by **Dispatch** in `references/blind-tests.md`].
Your tests fail until those tasks land: a run of your own test cases failing for the reason Done when states is your done line, reported as the part brief says. Fix every other failure.

### Rules
- Implement ONLY this task. No extra features, no drive-by refactors
- Add or update tests covering the scenarios served, asserting real values. Before writing one, read **One behaviour, one test** and **Fast and parallel-safe** in `~/.agents/skills/clean-code/references/test-quality.md`: extend an existing test before adding one, and parametrize cases that differ only in data
- Run only the tests related to your change before reporting: the test files in Files, plus the tests that load a file you changed. [related-test command from the part brief, or "Find them by searching the test folder for each changed file's path or exported name"], [with the part brief's order-check and slow-tests flags, when it names them]. Never run the full suite: VERIFY runs it. No related test found → say so in the report
- A stop hook may run the repo's writer checks when you finish and send a failure back. Fix a failure inside Files and finish again. A failure still there, or outside Files → name each failing check under Verification in your report
- Every command that starts the app, a server, a game, or any long job runs under a time limit, such as `timeout <seconds>`. A run that hits the limit is a failure to report, never a reason to run it again without one
- A driver, smoke, or soak script: look in the repo's tools and in [plan dir]/scripts/ first. A script later tasks or phases will run again belongs in the repo, and only when Files names it. A one-off goes in [scripts directory]/ and is named in your report
- UI, mobile, TUI, or CLI change → leave it runnable and name in your report the exact command, route, screen, or flag needed to reach it. At the end of the part a Tester operates it and a Design review judges how it looks. You certify neither yourself
- A visual change → use the repo's existing components and design tokens, never a hand-rolled colour, spacing, radius, or shadow, and handle the loading, empty, and error states the scenarios state
- Do NOT commit. Leave changes unstaged. Do NOT edit any file in the plan directory, apart from your report files and [plan dir]/scripts/ (shared tree only)
- Commit as the Writer section of `references/worktrees.md` says. Never edit a plan file. Write your report and one-off scripts only where it says (task worktrees only)
- Do NOT mention the plan anywhere you write: no plan filename, task ID, phase number, or requirement ID in code, comments, tests, config, or docs

### Previous review feedback (retry only)
[Selected findings verbatim under their axis headings, with IDs and levels. Address only these.]

### Accepted as-is (retry only)
[Unselected findings and recorded reasons. Preserve these as context. Do not fix them automatically.]

### Report
Write the full report to [report directory]/[phase]-[ID]-writer.md:
- Done when: each line → holds / does not hold, with the exact command run and the output line that proves it
- Files changed, one line each with the reason
- Tests added/updated (names only), the count of test cases added and removed, and the slowest new case with its time
- Self-check and Proof, with the evidence and commands that file asks for (writer proof on only)
- Verification: each command run, pass/fail, failing test names only (no full output)
- Deviations from the plan, and why
- Anything you could not verify

Then return at most 10 lines:
- Report: [the file path]
- Done when: one line per line → holds / does not hold, the command, and the output line that proves it
- Self-check: one line, by that file (writer proof on only)
- Proof: one line per shape that file names, outside the cap (writer proof on only)
- Tests run: the related-test command, pass/fail with counts, cases added and removed, and the slowest new case with its time
- Worktree and Commits: as the Writer section names them (task worktrees only)
- Deviations: none, or one line each
- Not verified: none, or one line each
```

## VERIFY - batch verifier

```
Verification only. Do not judge the diff. Do not edit, stage, or commit any file.

Tasks under check: [task IDs]. Their changes are [uncommitted in this worktree | committed in range <base>..<head>].
Files per task, one line each:
[task ID]: [Files paths]
Expected failures: [blind test files with their task IDs, by `references/blind-tests.md`, or none]

Run each command once, from [working directory]:
1. [test cmd: the full suite for a writer batch or a part check, with the part brief's slow-tests flag. The scope table in `SKILL.md` step 2 decides the commands for a fix round or a docs-only or script-only change]
2. [lint cmd]
3. [build cmd]

Rules:
- Never fix anything. Never re-run a command to get a pass
- A command that cannot run is unavailable. Report its exact error. Do not substitute another command
- A failing test in an Expected failures file → `expected: blind test [ID]`. Attribute any other failing test to the task whose Files hold its path. No such task → `unattributed`

Report back in at most 15 lines, plus one line per failing test and one per slow test:
- First line: `PASS` when every command passed, otherwise `FAIL`, then the test counts and wall-clock as `N passed, M failed in m:ss`, the time from the runner's summary line or `time`
- Per command: command, working directory, pass / fail / unavailable, and the first error line on a fail
- Per failing test: test name → task ID or `unattributed`
- Slowest: the ten slowest tests with their times, when the run printed them
```
