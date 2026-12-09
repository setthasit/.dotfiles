# Express Decisions and Recovery

Only Express delegates this authority. Loading `product-craft` or this reference from an interactive planning or lead-execution workflow does not change that workflow's approval rules.

## Decide or ask

| Gap | Action |
|---|---|
| Missing user intent, domain fact, or authorization; conflicting explicit constraints | Ask a focused question. This remains true after planning or during repairs |
| Fact the repo or an external source can establish | Bounded read-only grounding, using a `scout` when useful; unresolved facts are not assumptions |
| Implementation or product detail inside a clear outcome and established quality bar | Lead chooses from evidence; prefer the reversible option when otherwise equal |
| Change to an explicit scenario, limit, security scope, compatibility contract, or quality commitment | Ask; never silently rewrite, weaken, or trade it away |

Order decisions by: user outcome/constraints and safety gates first; a complete, accessible, reliable user journey and measured UX next; maintainability/reversibility next; then cost/complexity within the established bar.

Requirements gathering is not optional. No detail may be invented merely to make a scenario testable. An implementation choice can fill an unspecified detail; it cannot answer missing intent or claim an unverified fact.

For agent-decided details, append `## Ruling - <ID> - <decision>` to `progress.md` with alternatives, source evidence, reason, consequences, and affected tasks/checks. Append a dated entry with that ruling ID to `requirements.md`'s Change log; record the detail in Decisions or the relevant section without replacing user constraints. Supersede a ruling with a new entry, never edit history. User clarifications changing constraints wait for the answer and are attributed to it.

On resume read all rulings, user clarifications, Change log entries, and recovery records before deciding or dispatching. Missing counts or contradictory state → reconstruct from dispatches, reports, and commits; never reset to zero.

## Adjudicate without rewriting verdicts

1. Keep each original judge verdict and finding verbatim in the ledger. A writer may dispute with evidence, not self-dismiss.
2. Trace the disputed behavior against requirements, real callers, tests, and the quality bar. If evidence is insufficient or contested, get an independent read-only `scout`, `ship-reviewer`, or `security-reviewer` suited to the issue, without coaching its verdict.
3. Lead records a ruling: fix, evidence-refuted, or accepted nonblocking tradeoff. Include the finding IDs, evidence, consequences, and remaining risk. Report actual judge verdicts beside the ruling; never relabel FAIL as PASS or demand unanimous PASS.

Never accept a tradeoff that waives a required check, explicit acceptance, security/data-loss defect, or reachable introduced/exposed vulnerability or crash. A security scope cannot excuse a newly exposed reachable attack path. Level alone does not decide: a minor violating explicit acceptance blocks; a preference within the bar can be accepted with reasons. Pre-existing or deferred release work is nonblocking only when this change neither introduces nor exposes the harm and no required criterion demands it.

Required unverified behavior blocks Done. For unavailable checks, try the environment recovery below first. Optional genuine human sensory gaps may remain `Not verified`, with tool evidence and a concrete human check; never use that category to hide missing automated or mandatory proof.

## Recovery ledger and budgets

Use stable root-cause IDs across writer failures, review findings, plan defects, and environment failures. Several reports of the same cause share one ID; renaming, splitting reports, changing writers, or revising the plan does not renew its budget.

Defaults: **6 repair attempts per root cause, 12 fix rounds total for the feature**, unless the user explicitly set different budgets before the run. Persist the limits and counts in `progress.md`. Reaching a limit with a blocker still open yields BLOCKED, not another implementation approval request.

- A fix round is one repair dispatch batch, including Build failures and environment recovery, not just post-review code fixes.
- An attempt is one repair assignment for a root cause in that round. Multiple judges or duplicate reports do not add attempts; each root cause increments at most once per round.
- Reserve counters before dispatch. Record whether the attempt succeeded, failed, or is still in flight after collecting its report and affected checks. Missing proof is unsuccessful; progress claims alone do not close a cause.
- An interrupted assignment keeps its reservation. Resume or replace that assignment under the same attempt; do not reset or double-charge it. A new corrective strategy after a completed failed assignment is a new attempt.

Append for each reservation and outcome:

```markdown
## Recovery - round 3/12 - RC1 attempt 2/6 - reserved
Cause: <stable trigger and violated criterion; linked finding/task IDs>
Owner/files: <writer and exclusive paths, or disposable setup target>
Evidence: <failed check or report; prior hypothesis and result>
Next: <changed hypothesis, repair, or diagnostic assignment>
## Recovery - round 3/12 - RC1 attempt 2/6 - unsuccessful
Result: <command/output or missing proof; measurable progress or none>
Remaining: <root cause attempts and feature rounds left>
```

## Progress-based repair

| When | Required next step |
|---|---|
| First failure or incomplete writer report | Identify the cause and missing evidence; assign a targeted repair, normally to the original writer |
| Second unsuccessful repair attempt on a cause | Before another repair, reproduce/minimize the failure and diagnose falsifiable hypotheses with concrete evidence; use the `diagnosing-bugs` skill for runtime bugs |
| Fourth unsuccessful repair attempt on a cause | Before another repair, redesign the approach using independent read-only evidence, then assign a fresh suitable writer |
| A repair repeats without evidence of progress | Diagnose or redesign now rather than repeating the same instructions until the budget runs out |
| Cause resolved | Record the affected checks and outcome; related failures remain under their original IDs |
| No attempts or rounds left for needed repair | BLOCKED with evidence and unfinished acceptance; no Done or budget reset |

Read-only diagnosis, independent evidence gathering, and adjudication are not repair attempts or fix rounds. Any subsequent source/environment repair is counted, including a no-edit report lacking required proof. Persist unsuccessful-attempt counts separately so diagnosis or a writer replacement cannot postpone the second/fourth milestones. Bound investigations to concrete hypotheses; missing evidence after diagnosis/redesign is BLOCKED, not permission for an endless scout loop.

Plan repair is automatic within clear requirements: revise Files, dependencies, approach, and checks, re-lint, recheck scenario/quality coverage and the Express Gate, and log the ruling. Requirement details chosen by the agent follow the Change log rule; a changed user constraint requires asking. Never trim requested scope to fit.

The lead edits plan/state only, never source code. Respect exclusive ownership; wait for an in-flight owner before reassigning its paths. Fresh repair groups name all files, callers, and tests they may change. Cross-owner signature changes require an ownership/dependency repair before dispatch. Escalate `sonic` or `task-light` to `task` for substantive redesign; keep visual work with `uxui-designer` and security work with `task`.

## Unavailable required checks

The verifier stays read-only and reports the command, first failure, and missing prerequisite; it never repairs the environment. The lead grounds the cause, then assigns authorized local/disposable setup or code repair to a suitable writer with exclusive targets and the recovery ledger. Use repo-defined commands and safe test resources. Existing destructive/external, paid-resource, credential, permission, and hook/CI boundaries still apply; never bypass a control or use production/shared data for testing. A denial stops that action, not a search for a different route.

Setup recovery changing repository source, configuration, or committed tests follows normal Fix rounds, not VERIFY alone. Re-evaluate review applicability against the final diff; independently re-review every affected required axis, including newly applicable security/surface axes, then run fresh full VERIFY on that source state.

Transient environment-only setup recovery can rerun the original required commands through VERIFY. Never substitute a smaller check, waive one, or lower acceptance. Recoverable missing dependencies or local services are not an immediate stop. Missing authorization requires asking; exhausted or irrecoverable recovery yields BLOCKED. Clean up only resources created for the run and report retained state.
