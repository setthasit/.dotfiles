# Rolling Dispatch

Reached when **Dispatch mode** in `SKILL.md` is rolling. Each task moves through writer, judge, and close-out on its own, with no batch. Steps 1 to 5 of the cycle still say what each step does. This file says when it runs.

## In flight

A task is in flight from its first dispatch, an approach check or its writer, until its close-out commit. A task under review or in a fix round is still in flight: its edits sit uncommitted in the shared tree, or in task-worktree mode as commits in its own worktree. In flight means dispatched by this session.

**Ceiling**: at most ten tasks in flight, so at most ten writers run. With ten in flight, start nothing until one closes.

## Each wake

A report arrives → act on it in that turn, then end the turn. Several reports in one wake → act on each. Never act on a task whose report is not in: no read of its diff, no message asking how it goes, no early judge. Use only the actions the coordinator's **Allowed** table names.

| Report | Action, in the same turn |
|---|---|
| Approach check | By `references/approach-check.md`. Passed → dispatch that task's writer |
| Writer, or its answer to a proof request | Its proof check and scope check by step 3. A line missing under step 3's checks → message that writer, and no judge yet. Proven → dispatch that task's judges by the **Role → agent** table at once, while the other writers run. No VERIFY spawn |
| Judge | Score with `references/scoring.md` and route by `references/drift.md` at once. PASS on the latest reviewed diff, with no check the writer reports still failing → close it out now. FIX or BLOCKED → that task's fix round by `references/fix-round.md` |
| Fix-round writer, or its answer to a proof request | With writer proof on, that task's proof check by `references/writer-proof.md` first. Then its re-review, by `references/fix-round.md`, with no VERIFY spawn |

The third failed review on one task goes to the Diagnose scout by step 4. It holds that task only.

## Close-out in pass order

A task closes in the turn its PASS is scored, by step 5 items 1 to 3 unchanged, even while an earlier task in plan order is still under review. In task-worktree mode its integration comes first, by **Integrate and close** in `references/worktrees.md`. Each closed task gets its own commit and its own `done` entry. The commit names its paths, `git commit -m "[AI] ..." -- <the task's touched paths>` by item 2: a task in a fix round has its snapshot staged in the shared index, and a plain `commit` would take it. Item 4's re-run of `status` is the `--rolling` fill below.

## Fill free slots

After every close-out, and at any wake with fewer than ten tasks in flight, run:

```
python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py status <plan dir> --rolling --running <every in-flight ID, comma-separated>
```

Every `status` call in rolling mode carries `--rolling`, the part's first dispatch included: without it the script caps the `batch:` line at three. Dispatch exactly its `batch:` line in one parallel dispatch, each leaf by step 1, a `Risk:` line through its approach check first. In task-worktree mode **Dispatch** in `references/worktrees.md` also applies. `batch: none` → dispatch nothing. Never pick a leaf yourself and never widen the line: the script holds the blocker, shared-path, and ceiling rules. A `status --rolling` call that leaves out an in-flight ID offers that task again.

## The full suite runs on a quiet tree

No VERIFY runs per task or per fix round: the writer checks hook covers each writer. The part check's full-suite run, by the Part boundary in `references/ship.md`, starts only after the part's cleanup closes, by `references/cleanup.md`, or after the part's last close-out when the queue is empty, with no writer running. The phase's last part goes to the ship the same way.

## Run times

Each turn that acts on a report, or spawns or messages a subagent, runs one `mark` call: in the message that sends its spawns and messages, or beside its first command when it sends none. The script writes the time, so never write one yourself.

```
python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py mark <plan dir> <event> ...
```

Events: `end:<kind>:<scope>` for each report the turn acts on, then `start:<kind>:<scope>` for each spawn or message it sends. Kind `writer` covers a Writer row of the **Role → agent** table, the cleanup writer, and a writer messaged for a fix round, a send-back, CHAIN NEXT, a conflict, or a missing line. Kind `other` covers every other agent. Scope, with [N] the phase: `[N]/[task ID]` for an agent working on one task, else `[N]/part` at a part check, `[N]/cleanup`, or `[N]/ship`.

The first time you read this file in a session, mark `start:other:[N]/setup`, and the first dispatch's call adds `end:other:[N]/setup`. Never mark a message to your lead, or an agent an earlier session spawned.

## Resume

The **Resume** rules in `SKILL.md` apply as written. A resumed session has nothing in flight, so its first `status --rolling` call carries no `--running`.
