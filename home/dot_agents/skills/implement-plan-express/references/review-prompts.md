# Review Prompts

Fill every bracket. `[Base]` is the `Base:` line in `progress.md`. Every judge sees the whole feature: the writers worked in parallel, so no task was ever judged alone. Never put your opinion of the code or the screen in a judge's prompt. Writers' words go in only as the deviations and fix replies these prompts name, as claims to check. Prompts with no output block use the role's own report format.

Judges remain independent and read-only. Return actual verdicts even when the lead accepts a nonblocking tradeoff under `references/autonomous-decisions.md`; acceptance never requires relabeling a verdict. Flag every required criterion lacking proof; only optional human sensory gaps may remain unverified at Done.

## VERIFY

```
From [repo root], run: [only the test, lint, and build commands recorded in the requirements step: the full suite, never a subset, with the slow-tests flag when recorded].
Attribute each failing test to the path of its test file.
Stay read-only: never install dependencies, start setup repairs, or edit the environment. An unavailable check reports its exact command, first error, and missing prerequisite for lead-routed recovery; do not waive or replace it.
Report at most 15 lines plus one per failing test and one per slow test: PASS or FAIL with `N passed, M failed in m:ss` first, the wall-clock from the runner's summary line or `time`, then each command → pass, fail, or unavailable with its first error line, then the ten slowest tests with their times when the run printed them.
```

## REVIEW

```
## Review - [feature]

You judge the whole feature on two axes, spec then standards. A separate verifier runs the suite.

Diff: `git diff --stat [Base]...HEAD`, then `git diff [Base]...HEAD`. Commits: `git log --oneline [Base]..HEAD`.
Requirements: [requirements.md path]. Read the Goal, Non-goals, every scenario, and the Acceptance lines.
Plan: [plan.md path], for each task's Files and Done when. Deviations the writers reported, as claims to check: [the `Deviation:` lines from progress.md, or none].

### Judge
1. Spec: each scenario → the test (file and name) that proves it, or Unserved. Each Mandatory line holds, with evidence. Nothing in the diff goes beyond the Goal or into a Non-goal
2. Seams: separate writers built these tasks in parallel without seeing each other. Look for duplicated helpers, a caller and callee that disagree on a contract, and naming or error handling that differs between tasks
3. Standards: the `clean-code` skill on the diff, and STANDARDS 5 of `~/.agents/skills/implement-plan-execution/references/review-prompts.md` on every test the diff adds, with the VERIFY report's slowest tests as evidence
4. Hygiene: no plan filename, task ID, phase number, or requirement ID anywhere in the diff. No debug leftovers. No file outside every task's Files without a reported deviation

### Output - at most 25 lines plus one per finding
VERDICT: PASS | FAIL
Scenarios: [scenario → test, one per line, or Unserved]
Findings: [ID, level, file:line, trigger and consequence -> fix]
Unverified: [or none]
Pre-existing: [or none]
```

## SECURITY

```
## Security review - [feature]

Diff: `git diff --stat [Base]...HEAD`, then the diff of every path on the security surface.
Security scope, verbatim from requirements.md: [the `## Security scope` section, or "none written: every caller counts"]
Security criteria: [every `Security:` Acceptance line, and every Mandatory line that asks for a security review, verbatim, or none]

Trace each entry point this change adds, alters, or exposes to its sink through current callers. Judge criteria with evidence. Reachable introduced or exposed vulnerabilities block regardless of Security scope; existing controls remain in scope. Only pre-existing, unexposed work outside required criteria can be a deferred release item.

Add one line to your report: `Release items: [route, the stage that needs it closed, or none]`.
```

## TESTER

```
## Tester - [feature]

Operate the change as a user would.

Surface: [web app at url | mobile app | TUI or CLI command]. Start it with: [command from the repo]. Where each change shows: [the writers' `Reach it:` lines].
Run rules: [the `Run rules:` line from progress.md, or none].
Scenarios: read [scenario IDs] in [requirements.md path], each block in full.
[When requirements.md has a `## Quality bar` or `Craft:` lines: load the `product-craft` skill, then check each matrix row and each Craft line on the running surface: [verbatim]. An unmeasured line names why.]

Judge: walk each scenario end to end, including the error path it states when it is reachable from the surface. Then check that the screens and commands this change touched still do what they did before, and report what a user would call broken even when no scenario names it.
```

## DESIGN

```
## Design review - [feature]

Surface: [web app at url | mobile app]. Start it with: [command]. Screens: [the writers' `Reach it:` lines for visual tasks].
Design source: [mockup, spec, or design note path from requirements.md, or none].
Existing patterns: [component library path, token or theme file, nearest existing screen].
Scenarios: read [scenario IDs] in [requirements.md path] for the states and copy they state.
Judge the screens as a set too: inconsistency between them is a finding.
```

## CRAFT

```
## Craft pass - [feature]

Load the `product-craft` skill and run its Craft audit on this diff: `git diff --stat [Base]...HEAD`. No surface a human operates: drive the service, API, CLI, or library with its own commands.
Quality bar, verbatim from requirements.md: [`## Quality bar` section, or none]
Craft criteria: [every `Craft:` Acceptance line, verbatim]
Run rules: [the `Run rules:` line from progress.md, or none].

Output - at most 20 lines plus one per finding:
VERDICT: PASS | FAIL
Budgets: [each Craft line → measured value and the command that measured it, or unmeasured and why]
Findings: [ID, level, criterion, location, observed against expected -> fix]
Beyond the bar: [gaps no criterion names, one line each, or none]
```

## RE-REVIEW

Sent by message to a judge that had a finding. A gone judge → a fresh spawn of the same agent with its first prompt, then this one with its previous report verbatim.

```
## Re-review, fix round [N]

Fixes for your findings are committed in [pre-fix hash]..HEAD: `git diff [pre-fix hash]..HEAD`.
Writer replies, as claims to check: [finding ID → fixed or declined, with evidence, verbatim].

Judge:
1. Each of your prior findings → resolved, or remains with evidence. A declined finding keeps its level unless the evidence refutes it
2. The fix diff at full strength: a new defect, a regression, a change beyond the findings
3. Do not search lines the fix did not touch. A blocker you now see there still counts. Mark it `unchanged`
Tester and Design: re-walk only the scenarios and screens the fix diff reaches.

Output - at most 15 lines plus one per finding:
VERDICT: PASS | FAIL
Prior findings: [ID → resolved | remains, with evidence]
Findings: [ID, level, file:line, edit | unchanged, trigger and consequence -> fix]
```
