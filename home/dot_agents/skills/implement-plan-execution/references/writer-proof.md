# Writer Proof

## When

Decided once per session at setup, beside writer checks. **On** when the host map names a rolling dispatch. **Off** on every other host: the coordinator leaves out every block and line marked `(writer proof on only)` in the writer and judge prompts, and the rest of this file does not apply.

It covers every report of code: a writer's first report, a fix round, the cleanup, and its send-back. It does not cover an approach note.

## Self-check

The coordinator names the writer's judge's list in its prompt:

| The task's judge | The list |
|---|---|
| Task review | the SPEC list in `references/review-prompts.md` |
| Mechanical check | the Judge list of the MECHANICAL CHECK prompt in `references/mechanical-check.md` |

The writer reads that list in its file, never a copy, and applies each item to its whole diff as the judge would. An item that does not hold → fix it inside Files and check again. Still failing → report it with the reason. One verdict per item, on one line:

`Self-check: SPEC 1 holds, 2 holds, 3 does not hold: <reason>, ...`

The cleanup writer's `ID -> fixed | declined` lines are its self-check, because its judge's list is the closed list.

## Proof

| The change | Line |
|---|---|
| A test case the change adds, or extends with an assertion, for behaviour the task adds | `Proof: <test> red: <failing line> -> green: <passing line>`, one line per test |
| No test for new behaviour: a refactor, a rename, or a test that pins behaviour the code already has | `Proof: before and after: <tests or related-test command> pass both times: <passing line>` |
| No test loads the changed paths | `Proof: none - <reason>` |
| The source changed before the red run | `Proof: <test> red not captured - <reason>` |
| A blind test, by `references/blind-tests.md` | `Proof: <test> red as stated: <failing line>`, one line per test, with no green line |

- Red first: write the test and run it before changing the source it covers. Then change the source and run it again
- Before and after: run the related tests before the first edit and after the last
- A red line names the test and fails on the missing behaviour. A test that cannot compile or import before the change takes as its red line the compiler or import error naming the symbol the task adds
- A failure for any other reason is not red: a syntax error in the test, a wrong path, a missing fixture, or another task's half-written file. Fix a cause inside Files and run again, otherwise use the `red not captured` line
- A test green before the change → tighten its assertion until it fails, or use the `before and after` line when it pins behaviour the code already has
- Never stash, check out, or revert a file to rebuild the before state: tasks share one uncommitted tree, and that edit breaks or loses a sibling's work
- In a task worktree, after a commit, the Writer section of `references/worktrees.md` rebuilds the before state instead. `git stash` stays barred there too, because every worktree of a repo shares one stash

The full report gives each self-check item with its evidence, and each `Proof:` line with the command that produced it.

## Proof check

The coordinator runs it before a task's judges, its re-review, the CLOSED-LIST REVIEW, or the send-back's judge starts. The short report carries:

- One `Self-check:` line with a verdict for every item of the named list. For the cleanup, an `ID ->` line for every listed ID
- At least one `Proof:` line in a shape above. A `red:` line holds both its failing and its passing line. A `red as stated:` line holds its failing line only

A line missing or out of shape → message the writer once for it. Its answer goes on to the judge whatever it holds. Check only the shape, never whether a line is true.
