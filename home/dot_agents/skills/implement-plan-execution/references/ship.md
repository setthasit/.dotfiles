# End of a Part, Ship of a Phase

## Part boundary

The current part's last task is committed and the phase has another part → hand off and end the session. The next session starts from the handoff, the plan, and the code. In rolling mode tasks close in pass order, so the boundary is the part's last close-out with nothing in flight, whichever task that is.

1. Check: `git status` is clean apart from the plan directory. In task worktrees the worktrees under `.claude/worktrees/` are allowed too, by step 3 of **Integrate and close** in `references/worktrees.md`, and no `Worktree:` path in this part's ledger entries is still in `git worktree list`: a kept one stops and asks. `git log -1` is the part's last task commit (in rolling mode, the last close-out's commit). Each claim in the part's `Ends with:` line maps to a closed task's `Done when`. A claim no closed task delivered → edit the line to what is true now, and name the change in the handoff
2. Cleanup, then part check: under queue close, the part's cleanup runs first, by `references/cleanup.md`. An empty queue means no cleanup. Then run the part check in `references/part-check.md`. Every task the ledger marks `Surface: part check pending` ends with a `surface - done` entry before the handoff. Score close: the part check alone
3. Verification: the last full-suite VERIFY came after the part's last edit, the cleanup's edit and part check fix rounds included. In rolling mode the part check's full-suite run starts after the last close-out with no writer running. No writer or fix round runs beside it. A fix landed after the part check's VERIFY → one more full-suite VERIFY. That last run passes every blind test case of the part with no expected list, by **Part gate** in `references/blind-tests.md`: a part whose last run listed expected files gets one more full-suite VERIFY without them. Red → **Red suite** in `references/part-check.md`, which reopens the task that caused it or stops and asks: the part cannot end green
4. Ledger: in task worktrees, step 1's `Worktree:` check runs again first. Append `## Handoff - part [N.k] done - branch [branch] - [hash] - next: part [N.k+1], task [N]/[first open ID]`. Then one line per `Deviation:` or `## Ruling` from this part that the next part's tasks depend on. Nothing else: the per-task entries already hold the rest
5. Report ≤8 lines: part done, tasks closed with scores, the part check verdicts, under queue close the cleanup's resolved, declined, and left-open counts, `Unverified:` lines, `## Found` items, and "Next part: start a fresh session and ask to continue the plan"
6. End the session. No ship review and no PR: the phase is not mergeable until its last part

## Ship

The last task in a phase's last part is committed (in rolling mode, the part's last close-out with nothing in flight), or setup found a phase whose ship was cut off → the phase is a PR, not a pause. Under queue close, before `## Ship started`, the last part's cleanup runs first, and the `ship [N]` cleanup runs only on the first return after the phase's first `## Decision - ship [N]`, once that decision's `Ship fixes` tasks have closed. Each runs by `references/cleanup.md`, only when a `Queued:` line for its key is kept. Before each run's first dispatch, append `## Ship started - phase [N] - [HEAD hash]` to the ledger. The branch is the one this phase's `## Phase started` names. An earlier run's ship review reached its PR description, and that run's hash differs from HEAD → this run is a rerun: see **Ship rerun**.

### 1. Dispatch the ship reviewer

One fresh `ship-reviewer` spawn judges the whole phase, every part of it. `[scope]` is `Ship review - [plan name], phase [N]`. `[base]` is `main`, or the earlier phase's branch when the user chose to stack. No VERIFY spawn runs at ship: Step 1 of the prompt runs the full suite.

The phase touched a surface a human operates → a Tester goes out in the same parallel dispatch, with the TESTER prompt from `references/part-check.md` and every operated scenario the phase serves, walked end to end on the branch. It is the last part's surface check: its Tasks block lists every task marked `Surface: part check pending`. A Tester PASS on a task → append that task's `surface - done` entry. A visual surface adds the DESIGN REVIEW prompt for the phase's screens as a set, where inconsistency between screens shows.

Every phase also gets one Craft pass in the same dispatch, with the CRAFT prompt below: a fresh `tester` when the phase touched a surface a human operates, otherwise a fresh `ship-reviewer`. It runs at ship only, never per task or per part.

The **Role → agent** table's condition holds → a Security review goes out in the same dispatch, with the SECURITY REVIEW prompt below. It is the phase's deep security pass, so no task gets one.

### CRAFT prompt

```
## Craft pass - [plan name], phase [N]

You judge whether this phase is finished to its quality bar. Whether it works is another judge's axis, and you cannot see that judge. Load the `product-craft` skill and run its Craft audit on this phase's scope. Never edit code.

### Branch
`[branch]` off `[base]`. Run `git diff --stat [base]...HEAD`.

### Surface
[how to start it and where this phase's work shows, from the part briefs] | none: a service, API, CLI, or library, driven by its own commands

### Quality bar (verbatim from requirements.md)
[`## Quality bar` section, or "none written: audit against the domain checklist and report every gap under Beyond the bar"]
Craft criteria for this phase: [every `Craft:` Acceptance line mapped to this phase, verbatim]

### Batch verification report
[last `## Verification` entry]
Context only. It can explain a surface that will not start.

### Output - at most 25 lines plus one line per finding
VERDICT: PASS | FAIL
Instrument: [tool or command used]
Matrix: [rows observed out of total, each unobserved row named]
Budgets: [each Craft criterion → measured value, or unmeasured and why]
Findings: [ID, level, criterion, step, observed against expected, evidence, standard source -> fix]
Beyond the bar: [one line per gap no criterion names, most noticed first: #[rank] [user | operator | code] - [gap] - [evidence] -> [fix]. #1 is the gap step 5 of the audit names. user: a user of the surface would perceive it. operator: someone running or debugging the system relies on it. code: code quality only]
Not verified: [checks that need a human, as steps the user can take]
```

A Craft finding against a `Craft:` criterion scores like any mandatory Acceptance criterion. Each `Beyond the bar` line becomes a `## Found - craft (#[rank] [tag]) - [gap] - [location] - beyond the bar` ledger entry, in the pass's order. A fix task needs the user, or a lead's craft budget in the `implement-plan-lead` skill.

### SECURITY REVIEW prompt

```
## Security review - [plan name], phase [N]

You judge the whole phase as an attacker would see it. Read code, never run a payload.

### Branch
`[branch]` off `[base]`. Run `git diff --stat [base]...HEAD`, then read the diff of every path on the security surface.

### Security scope (verbatim from requirements.md)
[`## Security scope` section, or "none written: every route counts"]
Security criteria for this phase: [every `Security:` Acceptance line mapped to this phase, and every Mandatory line that asks for a security review, verbatim]

### Routes noted during the phase
[every `## Security note` entry for this phase, from `grep '^## Security note'` on the ledger]
Claims to check. Each is live, closed by later code, or not a route.

### Judge
1. Trace each entry point this phase added or changed to its sink, through the callers that now exist
2. Each security criterion holds, with the evidence
3. Each noted route: `live`, `closed` with the code that closed it, or `not a route`. A `live` route inside the Security scope is also a finding
4. A route outside the Security scope goes under Release items. It carries no level and no deduction. A control the code already has is never out of scope

### Output - at most 25 lines plus one line per finding
VERDICT: PASS | FAIL
Noted routes: [each note → live | closed | not a route, with evidence]
Findings: [ID, level, criterion, file:line, trigger and consequence, evidence -> fix]
Release items: [route, the stage that needs it closed]
Unverified: [required coverage gaps or none]
```

Security findings become tasks like any ship finding, grouped into one task per root cause. Each `Release items` line becomes `## Found - security - release item - ...`.

### SHIP REVIEW prompt

```
## [scope]

### Branch
`[branch]` off `[base]`. Run `git diff --stat [base]...HEAD` and `git log --oneline [base]..HEAD`.

Read [resolved shared rubric path]. Mandatory Acceptance criteria: [verbatim, every criterion mapped to this phase]. Accepted task findings and prior evidence: [ledger entries: every `Accepted as-is:` line, or under queue close every cleanup's `Declined:` and `Left open:` lines]. Preserve accepted findings unless new evidence changes their impact. Review integration, not another search for polish.

### Step 1 - full verification
Run [test cmd with the part brief's slow-tests flag], [lint cmd], [build cmd]: the whole suite, not the last task's subset. Red → report failing names and stop. Record the case count and the wall-clock, from the runner's summary line or `time`.

### Step 2 - scenario trace
Scenarios to trace (verbatim from requirements.md):
[R/S blocks]

For each: name the test (file and test name) or the observed behaviour that proves it. A scenario with neither → list it under "Unserved".

### Step 3 - hygiene and burden
- `git diff [base]...HEAD` contains no plan file and no reference to one (plan filename, task ID, phase number, requirement ID)
- Any single non-test file whose diff exceeds ~600 lines → list it (review-burden signal, not a failure)
- Test cost against the suite baseline [the part brief's `Suite baseline:`, or the phase's first full-suite `Verification` entry in the ledger, or none]: the case count and wall-clock change, and each test file this branch adds or changes with a test among the ten slowest. Wall-clock up more than 10%, or a new test among the ten slowest → list it (burden signal, not a failure)

### Step 4 - PR description draft
Restate the work in repo terms: no plan filename, task ID, phase number, or requirement ID. Sections:
- What changed
- Why
- Review order: logic files only, most subtle first, each with a `file:line` and one sentence on what to look for. Then one line naming test and fixture paths as skim-only
- Verification: commands run and results, the suite's case count and wall-clock against the baseline, real-binary or live-API checks, screenshots for UI
- Not verified
- Accepted as-is: findings deliberately kept, each with its reason

### Output - at most 40 lines plus one line per finding
VERDICT: READY | NOT READY
Suite: [pass/fail, failing names, case count and wall-clock against the baseline]
Unserved scenarios: [list or none]
Findings: [ID, level, criterion, location, trigger and consequence, evidence -> fix]
Unverified: [required coverage gaps or none]
Burden: [files or none]
PR description:
[draft]
```

Score the integration findings of every judge with `references/scoring.md`. Never sum or average task scores into a phase score, and never charge a task finding again that was accepted, or declined or left open by a cleanup. READY needs complete coverage, green required verification, and a PASS decision. A red `Suite:` line goes through **Red suite** in `references/part-check.md` first, and only a failure it cannot attribute becomes a fix task. Any other new blocker or a FIX decision returns to the cycle as a new task. Report accepted task findings in the PR description, and under queue close each cleanup's declined and left-open findings.

Under queue close, the decision follows `references/scoring.md`. Append it with one `Queued:` line per minor and nit, by `references/cleanup.md`:

```
## Decision - ship [N]
Score: [score]. Decision: [PASS | FIX | BLOCKED]. Deductions: [IDs]
Queued: ship [N] - ship [N] [finding ID] [level] - [path:line] - [fix]
```

A blocker or material finding becomes a fix task in `Ship fixes`. The `ship [N]` cleanup runs at the **Ship** opening, before the next `## Ship started`, so it rides the rerun those fix tasks cause and adds none of its own. No `## Ship started` follows the phase's first `## Decision - ship [N]`, that decision added no `Ship fixes` task, and the ledger holds a `Queued: ship [N] - ` line → go back to the **Ship** opening now: the cleanup runs, then its rerun.

### Ship rerun

Fix tasks, the fix of a task reopened by **Red suite** in `references/part-check.md`, or the ship cleanup from a ship run are committed → the ship runs again on what changed. The rerun base is the hash of the latest `## Ship started` entry whose ship review reached its PR description and whose hash differs from HEAD. `git diff --stat [rerun base]..HEAD` is the rerun's scope.

| Judge | On a rerun |
|---|---|
| Ship reviewer | Runs, with `Rerun: judge only [rerun base]..HEAD` added to its prompt. Step 1 in full. Steps 2 and 3 cover the scenarios the fix tasks serve and that diff. Step 4 updates the draft |
| Tester | Walks the scenarios the fix tasks serve, plus each scenario whose steps cross a changed path |
| Design review | Only the screens that diff changes. None → skipped |
| Security review | Only when that diff touches a path on the security surface or a path its findings named, or the ledger gained a `## Security note`. It judges that diff and those notes |
| Craft pass | Skipped. A fix task that moved a `Craft:` line's measured value → the Tester re-measures that line |

### 2. Present

- The PR description draft
- `## Found` entries from the ledger, for the user to triage: fix now as a task, file as an issue, or drop
- `Unverified:` lines collected across the phase

NOT READY with new tasks → they put the phase back in the cycle, and the ship runs again after them. NOT READY with no new task (a surface the Tester could not reach, say) → stop and ask: fix it, or ship as is.

### 3. Ask before pushing

Push and PR creation always need explicit approval. Never "proceeding unless you object".

The user's answer settles the phase. Append `## Shipped - phase [N] - [pushed | push declined | shipped as is] - [HEAD hash]`. No answer yet → no entry, so the next session resumes the ship and runs its review again.
