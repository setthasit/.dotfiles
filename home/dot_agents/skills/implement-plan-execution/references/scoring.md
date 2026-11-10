# Scoring a Task

The judges level findings with the `clean-code` skill's Review Scoring reference. This file turns their reports into one decision. Judges never see it.

## Calculate once

Preserve each judge's report. Deduplicate findings only for arithmetic. Reports describing the same root cause share one deduction at the highest supported level. Keep every finding ID and axis in the duplicate mapping.

Conflicting evidence or disputed levels go back to the relevant judge for a bounded clarification. Until resolved: `Score: N/A`, `Decision: BLOCKED`. Never downgrade a finding to change a decision. A blocker cannot be voted away. Never average judge or task scores.

With any blocker, unverified required coverage, failed axis gate, or a failed or unavailable VERIFY check attributed to the task, or a writer check the writer reports still failing: `Score: N/A`, `Decision: BLOCKED`. Otherwise compute the score under both close rules, then decide by the session's close rule in `references/cleanup.md`:

```text
score = max(0, 100 - 10 * material - 3 * minor - min(5, nits))
score close: score >= 95 -> PASS, score < 95 -> FIX
queue close: any material finding -> FIX, none -> PASS; the score decides nothing
```

A judge's `PASS` means its gates and coverage hold. It can still report material or minor findings. Only the close rule's line above decides task acceptance.

Record `Score:`, `Decision:`, deduction IDs, duplicate mappings, and evidence references in the ledger. At 100, state only that no scored findings remain in the reviewed scope. Never claim exhaustive correctness.

## Route the decision

- BLOCKED: resolve gate failures or missing evidence first. Never spend a fix round on unrelated nits while a blocker remains.
- FIX, score close: select substantive findings sufficient to reach 95. Start with higher impact, then prefer the smaller safe fix within scope. Send the selected findings verbatim to the writer. Keep every other finding recorded.
- FIX, queue close: select every blocker and material finding and nothing else. Send them verbatim to the writer. Minors and nits stay recorded.
- PASS: score close records each remaining finding as `Accepted as-is:` with its level and reason. Queue close appends one `Queued:` line per unresolved minor and nit, by `references/cleanup.md`. Then close out. Never send a remaining finding to a writer or chase 100.
- Fix rounds stop at the limit in `SKILL.md` step 4. A score never authorizes more rounds, broader scope, or weaker checks.

## After an edit

Recalculate from the unresolved findings on the latest reviewed diff. A re-review judges the prior findings and the edit. A new finding on lines the edit did not touch deducts only at blocker or material level. A lower one takes no deduction: queue close queues it, score close records it as `Accepted as-is:`. Remove a deduction only with evidence that the finding was resolved, or that its judge withdrew it. After a PASS with no edits, never reopen review to search for more findings. New evidence of a gate failure still blocks acceptance.

## Calibration cases

Assume complete coverage and green verification except where stated:

| Case | Score | Score close | Queue close |
|---|---|---|---|
| No findings | 100 | PASS | PASS |
| One minor and two distinct nits | 95 | PASS with recorded findings | PASS, three queued |
| Twenty distinct nits | 95 | PASS with recorded findings | PASS, twenty queued |
| Two minor root causes | 94 | FIX one minor, then recheck | PASS, both queued |
| One material concern | 90 | FIX | FIX |
| Two axes report the same minor root cause | 97 | PASS, count once | PASS, one queued |
| Missing ownership check, otherwise polished | N/A | BLOCKED | BLOCKED |
| Required scenario missing or required check unavailable | N/A | BLOCKED | BLOCKED |
| Pre-existing unrelated inefficiency, no new exposure | 100 | PASS, report separately | PASS, report separately |
