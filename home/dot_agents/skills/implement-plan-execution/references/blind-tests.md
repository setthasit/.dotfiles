# Blind Tests

A blind test is written against its contracts before the code it tests exists. Its tests stay red on the branch until its tasks land, and its part cannot end until they pass.

## When

A leaf with a `Blind test of:` line is a blind test. The leaves that line names are its tasks, and its `Blocked by` leaves are its contracts. This file applies on every host. A plan with no such line runs as if this file did not exist.

Lines marked `(blind test only)` in the prompts go only into a blind test's own writer and judge prompts.

## Part brief

A part that holds a blind test gets this line in its part brief, written before the part's first dispatch. Each blind test gives one `[ID]: [test files]` pair, its test files taken from its plan `Files`:

```
Blind tests: [ID]: [test files]; [ID]: [test files]. A failing test case in these files is never a failing check of yours, a stop hook's included. Name it on an `Expected: blind test [ID] - <test file>: <test>` line under Verification and in your short report, never edit these files unless your Files list them, and finish. A lint, type, or build failure in them, and a failing test anywhere else, still count. An `Expected:` line naming a file outside these lists is a failing check of yours.
```

A batch VERIFY in the part lists those files under Expected failures. At every gate that blocks on a failing check, an `Expected:` line is not one, if the test file it names is in the `Blind tests:` list. The coordinator checks, before any judge starts, the test file each `Expected:` line names, in the writer's short report and its full report, against that list. A line naming any other file, or no file, is a failing check of that writer's task, as `references/scoring.md` treats a writer check still failing.

## Dispatch

The writer is `task`, never `sonic` or `task-light`. Its CODE prompt carries the `Blind test` block of `references/subagent-prompts.md`. The block's bar list is every path in the plan `Files` of its tasks, copied from the plan, minus its own `Files`, and minus each path of its contracts' `Files` that none of its tasks also holds. A path a contract and one of its tasks both hold, such as a stub file the task implements, stays barred. It never holds a path from anywhere else.

In task worktrees it is a worktree spawn from the base **Dispatch** in `references/worktrees.md` names. It commits its red tests by that file's Writer section, and **Integrate and close** lands them like any task's, since integration runs no suite.

## Proof and close

Writer proof on: one `Proof: <test> red as stated: <failing line>` per test, by `references/writer-proof.md`, and no green line: green belongs to **Part gate**. Writer proof off: the `Done when` evidence carries the same line. Each failing line shows the reason the `Done when` states, never an import, syntax, or fixture error: its contracts ship callable stubs that fail at call time.

The blind test closes on PASS with its tests red, by the usual close-out. Its `done` entry adds `Blind: red as stated - green due at the part gate`. A closed blind test is never redone for its red tests, on resume or later: only a red suite at **Part gate** reopens it.

## Review

The judge follows the TASK REVIEW lines marked `(blind test only)` in `references/task-review.md`. Each test fails for the reason its `Done when` states. A test that imports, calls, or asserts on a symbol defined only in its tasks' `Files` and named on no contract's `Contract:` line is a spec finding. A judge never sees a writer's reads, so it judges what writing without them leaves in the diff.

## Part gate

The part's last full-suite run passes every blind test case of the part, with no expected list. The first row that matches names that run:

| The part | Its gate run |
|---|---|
| The phase's last part | Step 1 of the ship review in `references/ship.md` |
| Its last full-suite run listed expected files | one more full-suite VERIFY, without them |
| Any other | the part check's VERIFY, by `references/part-check.md` |

A red blind test case there is a red suite. **Red suite** in `references/part-check.md` counts the blind test and each of its tasks as holding the failing test, so the ATTRIBUTE scout picks the cause. Where **Red suite** is off, a red blind test case skips the `Files` rule in step 3 of the part check: send the failing lines to one `scout` with the ATTRIBUTE prompt of **Red suite**, the candidates being the blind test and each of its tasks, and route by steps 3 and 4 of **Red suite**. The part cannot end until every blind test case of the part passes.
