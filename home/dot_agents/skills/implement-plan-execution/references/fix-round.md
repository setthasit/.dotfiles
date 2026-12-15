# Fix Rounds

Reached when a decision is FIX or BLOCKED. A round runs in order: snapshot, FIX FORWARD, the proof check by `references/writer-proof.md` when writer proof is on, then the scoped re-review, in one parallel dispatch with a VERIFY when `SKILL.md` step 2 calls for one, with the run-rules exception in `references/part-check.md` for a Tester or Design review. A judge that re-reads the whole task after every edit finds new minors each round, and the task never converges. A re-review judges its prior findings and the edit, nothing else. In rolling dispatch, a round belongs to one task and never waits on another task's round.

## Snapshot before the edit

Before forwarding findings to the writer, stage the task's `Files` paths that exist: `git add -- <Files paths>`. The index now holds the judged state. Restage before every round, so each re-review sees only its own round's edit. (shared tree only)
No snapshot: the previous tip is the judged state. Every command this file takes from the Snapshot table comes from **Views** in `references/worktrees.md` instead, or from its **Reopened task** for a reopened task. [base] is the task's base by its **Dispatch**, the new base after a conflict round, and [tip] the writer's last reported tip, or `HEAD` in a command the writer runs (task worktrees only)

| View | Command |
|---|---|
| The edit only | `git diff -- <Files paths>`, plus `git status` for files the edit created |
| The whole task | `git diff HEAD -- <Files paths>`. A task already committed, in a part check round: `git diff <task hash>^ -- <Files paths>` |

## FIX FORWARD - writer resume prompt

Resume the writer that made the change by message. Gone → a fresh writer of the same agent, as the paragraph after the prompt says. [report directory] is `[plan dir]/reports` in a shared tree, and in task worktrees the reports directory the Writer section of `references/worktrees.md` names.

```
## Fix round [N] - Task [ID]

### Selected findings
[Paste selected findings verbatim under their Task review, Security review, Mechanical check, Tester, or Design review headings. Include all blockers. Preserve IDs and levels.]

### Acceptance
Read [resolved shared rubric path]. Mandatory criteria: [verbatim]. Current decision and deductions: [coordinator result]. Fix the selected findings, then stop. Do not pursue 100.

### Kept - leave unchanged
[Findings kept on purpose, each accepted as-is or queued for the cleanup, with its reason. Omit if none.]

### Diagnosis (after the third failed review only)
[The DIAGNOSE report verbatim, and the fix or check it recommends. Omit otherwise.]

### Rules
- Fix only what the findings name. No adjacent improvements
- A finding you disagree with: change nothing, state why with evidence. The judge resolves disputes. The writer cannot delete a deduction
- A finding needing a signature change, a new file, or logic moved between files: say so and stop. It is re-scoped as its own task, not a fix
- Run only the tests related to the files this round touched before reporting, as the CODE prompt's Rules say. Every long command runs under a time limit. Do not edit the plan, or mention the plan anywhere you write
- Leave changes unstaged. Do not commit (shared tree only)
- Commit this fix as a new commit, as the Writer section of the `implement-plan-execution` skill's `references/worktrees.md` says. Your short report adds `Worktree:` and `Commits:` by its step 8, `Commits:` starting at [base] (task worktrees only)

### Self-check and proof (writer proof on only)
Before this round's first edit, read the Self-check and Proof sections of the `implement-plan-execution` skill's `references/writer-proof.md`: Proof asks for runs before the source changes. Before you report, add the self-check on the task's whole diff after this edit, [whole-task command from the Snapshot table], and the `Proof:` lines that section names for this round's change, one per test it adds or extends. Your judge's list: [the SPEC list or the MECHANICAL CHECK Judge list, with its file, by `references/writer-proof.md`]

### Report
Write the full report to [report directory]/[phase]-[ID]-writer-fix-[N].md: each finding with what changed and the evidence, findings not addressed and why, each `Done when` line with the command and output that proves it, and each command run.

Then return at most 10 lines plus one line per finding:
- Report: [the file path]
- Finding ID -> changed or declined, with the evidence, one line each
- Done when: one line per line → holds / does not hold, the command, and the output line that proves it
- Tests run: the related-test command, pass/fail with counts
- Self-check: one line, by that file (writer proof on only)
- Proof: one line per shape that file names, outside the cap (writer proof on only)
```

Fresh spawn instead of a resume → prepend these blocks of the CODE prompt in `references/subagent-prompts.md`: **Part brief**, **Task block**, **Scenarios served**, **Must not break**, **Do not touch**, and **Acceptance**. Then add: "The change under review is uncommitted in the working tree, on top of the task's commit when a part check round reopened it. Run [whole-task command from the Snapshot table] to see it." (shared tree only)
Fresh spawn instead of a resume → a worktree spawn, by **Fix round** in `references/worktrees.md`: prepend the same blocks, then the CODE prompt's **Task worktree** block with [base] as its base. Then add: "You take over this task. Its change is committed in [base]..[tip]: detach to [tip], not [base]. Run [whole-task command from the Snapshot table] to see it." A reopened task: [base] and [tip] are `git rev-parse HEAD` in your checkout, and the whole task adds `git show <task hash>`, by **Reopened task** (task worktrees only)

## Who re-reviews

Only the judges with a selected finding in this round. Every other judge's verdict stands: VERIFY, the part check, and the ship review catch what the edit breaks elsewhere. A Tester or Design review also re-walks when the edit reaches a surface it judged. A round whose edit touches code and has no Task review finding selected, such as a VERIFY failure or a Tester finding, also goes to the Task review judge. Score the result with `references/scoring.md` and route by its decision.

| Judge | Dispatch |
|---|---|
| Task review | Fresh `reviewer` spawn with effort `medium`: its full prompt from `references/task-review.md`, then the RE-REVIEW prompt with its previous report verbatim. It judges one round's edit, so it needs less depth than the first review |
| Other judge, still addressable | Message it by its agent name or ID with the RE-REVIEW prompt |
| Gone | Fresh spawn of the same agent: its full prompt from `references/task-review.md`, `references/part-check.md`, or `references/mechanical-check.md`, then the RE-REVIEW prompt with its previous report verbatim |

## RE-REVIEW prompt

```
## Re-review, fix round [N] - Task [ID]: [task name]

The writer edited this task after it was judged. Judge the prior findings and the edit. Lines the edit did not touch were already judged: do not search them for new findings.

Read [resolved shared rubric path]. Mandatory Acceptance criteria: [verbatim].

### Prior findings
[Resumed judge: "Your previous report." Fresh spawn: its previous report verbatim.]
Selected for this edit: [IDs]. Kept: [IDs, each accepted as-is or queued, with its reason]

### The writer's report
Read [writer fix report path]: each finding ID -> changed or declined, with evidence.
Read its `Proof:` lines as claims to check, by the `## Proof` section of the `implement-plan-execution` skill's `references/writer-proof.md`. Never read its `Self-check:` line or its self-check items (writer proof on only)

### The edit
[edit-only command from the Snapshot table] shows the edit only. [whole-task command from the Snapshot table] shows the whole task, for context. Files this task may touch: [Files line, verbatim from the plan]

### Judge
1. Each selected finding -> resolved, or remains with evidence. A declined finding keeps its level
2. The edit itself, at full strength on your axis: a new defect, a regression, behaviour beyond the selected findings, a file outside the Files line
3. `Done when` and mandatory criteria still hold: [verbatim]. Tester: re-walk every line on the surface. Design review: re-render every screen the edit touches
4. A defect you now see on a line the edit did not touch: report it, marked `unchanged`. The rubric decides whether it deducts

### Output - at most 15 lines plus one line per finding
VERDICT: PASS | FAIL
Evidence: [Tester and Design review: screenshot or transcript per line or screen re-checked]
Prior findings: [finding ID -> resolved with evidence | remains with reason]
Findings: [ID, level, criterion, location, edit | unchanged, trigger and consequence, evidence -> fix]
Security notes: [route around a control, file:line, one line each, or none]
Unverified: [required coverage gaps or none]
```

## DIAGNOSE - scout after the third failed review

```
Read-only investigation. Do not modify anything.

Task [ID] has failed review three times. Each round ended in FIX or BLOCKED. Run [whole-task command from the Snapshot table] for the current attempt.

Per round 1 to 3, coordinator decision with score, then every judge's findings:
[verbatim, under round and axis headings]
Writer reports, per fix round:
[each short report verbatim. Its full report file is named in it: read the file when the short report does not answer a question]

Compare each finding with the current diff and the writer's reported fix. Read related callers and tests when needed. Do not run tests, reproductions, or state-changing commands.

Classify the supported causes. More than one may apply:
1. Missing context: which pointer or constraint was absent
2. Wrong requirement: which scenario contradicts the code or repo
3. Stale plan: which Files / Read first / Change line no longer matches
4. Implementation defect: which code path remains wrong despite a clear requirement
5. Verification failure: which command, fixture, or environment prevents a reliable check
6. Conflicting feedback: which findings demand incompatible changes
7. Unknown: what evidence is missing

Max 15 lines. Cite path:line or a specific finding or command result for each cause. Separate facts from hypotheses. Recommend the smallest next fix or check and name its owner. Do not invent a requirement change to excuse an implementation defect.
```
