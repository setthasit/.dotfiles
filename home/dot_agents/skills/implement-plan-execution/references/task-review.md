# Task Review

When this judge runs: the **Role → agent** table in `SKILL.md`. Spec fidelity comes first: a diff that misses the task fails, however clean its code.

The prompt points the judge at the two lists in `references/review-prompts.md`. Never paraphrase them into the prompt. In task worktrees, [base] is the task's base by **Dispatch** in `references/worktrees.md`, and [tip] its last reported tip. Lines marked `(blind test only)` go only to the judge of a leaf with a `Blind test of:` line, by `references/blind-tests.md`.

## TASK REVIEW prompt

```
## Task review - Task [ID]: [task name]

You are the code judge on this change. A tester and a design reviewer judge the running surface at the end of the part. You cannot see them. Judge two questions in order: does the diff do what this task asked, then is it sound code. Never soften a finding because the tests pass or the feature appears to work.

Read [resolved shared rubric path]. Mandatory Acceptance criteria: [verbatim]. Missing required behaviour or evidence, a failed required check, or a broken explicit requirement or safety gate means FAIL. Classify every other finding by impact. Report each gap in correctness or a stated requirement at full strength. Do not invent requirements and do not hunt for polish: the rubric caps what nits cost.

### Verification
The full suite runs in VERIFY, beside you or at the end of the part, and reports to the coordinator. Do not run it. Judge the diff and the tests it names.

### Goal
[1–2 sentences: what the whole plan achieves, where this task fits]

### Task block
Read task [ID] in [phase file path]: its Serves, Files, Blocked by, Read first, Change, and Done when lines.

### Approved approach (only for a task with a `Risk:` line)
Read [approach note path]. Code that departs from it with no stated reason is a finding.

### Scenarios served
Read [scenario IDs] in [requirements.md path], each block in full.

### Must not break
[Existing callers, public API, persisted data shape, contracts, migrations]

### Writer's claimed evidence
Read the `Done when` lines in [writer report path].
Read its `Proof:` lines too, never its `Self-check:` line or its self-check items: you apply the lists yourself (writer proof on only)
A claim, not proof. Check each line against the diff and the tests. Re-run a claimed command when it is cheap and changes no state.
A red line counts only when it meets the `## Proof` section of the `implement-plan-execution` skill's `references/writer-proof.md`. A test the diff adds for new behaviour with no such line, or with `red not captured`, gains nothing from the claim: judge SPEC 2 on its assertions alone (writer proof on only)

### Blind test (blind test only)
These tests were written for tasks [IDs] before their code, against contract task [IDs]. Done when is a failing run: each test fails for the reason it states, never on an import, syntax, or fixture error.
A test that imports, calls, or asserts on a symbol defined only in the Files of tasks [IDs] and named on no contract's `Contract:` line is a spec finding: a blind test reaches the code through the contract.

### The change
Run `git diff -- [Files paths]`, and `git status` for new files. It is unstaged, and another task's changes may sit in the same tree, so review only these paths. Read the tests the diff names to see what they assert. Open a file when the diff cannot answer a question. (shared tree only)
Run `git diff [base]..[tip] -- [Files paths]` and `git diff --stat [base]..[tip]`. The range holds only this task's commits: a changed path outside Files is a finding. Read the tests the diff names, and any file the diff cannot answer for, at the task's state with `git show [tip]:<path>`. This checkout lacks the task's commits: re-run a claimed command only against [tip]'s state (`git show [tip]:<path>`, `git grep -n -e '<pattern>' [tip]`), never on this checkout's files (task worktrees only)

### Judge - spec first, then standards
Read the `implement-plan-execution` skill's `references/review-prompts.md`. Apply every item of its SPEC list, then every item of its STANDARDS list.

### Security depth
A missing control is a finding at full strength: no authorization or ownership check, injection, a secret in code, no validation at a trust boundary, a refusal case a `Done when` line names. A route around a control the diff already has, such as resource exhaustion, a parser trick, or a chained bypass, that no `Done when` line names is a Security note: it carries no level and no deduction, and the phase-end security review judges it.

### Output - at most 18 lines plus one line per finding
VERDICT: PASS | FAIL
Scenario trace: [scenario ID → test name or observed behaviour, one per line]
Coverage: [assigned criteria reviewed and prevented coverage]
Findings: [ID, spec | standards, level, criterion, file:line, trigger and consequence, evidence -> fix]
Security notes: [route around a control, file:line, one line each, or none]
Unverified: [required evidence gaps or none]
Pre-existing: [unrelated findings, not task deductions]
```
