# Task Worktrees

"Your checkout" below is the coordinator's own: the main checkout, or its lane. The main root is the first record of `git worktree list`.

## When

Decided once per session at setup. **Task worktrees** when the dispatch is rolling, the host map names a worktree spawn, and the repo's `.agents/readiness.md` has an `Isolation:` line reading `task worktrees`. Otherwise **shared tree**, and nothing below applies.

In a shared tree the coordinator leaves out every block and line marked `(task worktrees only)` in the prompts. In task worktrees it leaves out every one marked `(shared tree only)`.

## Dispatch

Every writer, a fresh writer taking over a task, and the cleanup writer go out as a worktree spawn. The prompt names the base: `git rev-parse HEAD` in your checkout, read after any close-out of the same turn, so a task that shares a path with a closed one starts from a tip that holds its commit. A writer taking over also gets the task's last commit and the task's base. The task's base is its dispatch base, replaced by the new base a conflict round reports.

In this mode every `status --rolling` call also carries `--chains`, and a `chain:` line goes by `references/chains.md`.

## Writer

The section a writer in a task worktree reads. [base] and [relative plan dir] come from your prompt.

1. First run `git branch --show-current` and note the branch, then `git checkout --detach [base]`: a new worktree starts at `origin`'s default branch, not the base. Taking over a task → detach to the task's last commit, which your prompt names
2. Read plan files at the absolute paths your prompt names. Never write there
3. Write your full report under `<your worktree root>/[relative plan dir]/reports/` and a one-off script under `<your worktree root>/[relative plan dir]/scripts/`. Both are git-ignored
4. Stage only paths inside Files, by name: `git add -- <paths>`, then `git commit -m "[AI] <summary of at most 50 characters>"`. The message never names the plan
5. Each fix round and send-back is a new commit. A conflict round rebases only as its CONFLICT message says
6. Never amend, create a branch, merge, push, `git add -f`, or `git stash`: every worktree of the repo shares one stash, so a stash can take another writer's work
7. Before reporting, `git status --short` prints nothing
8. Your short report adds `Worktree: <path>, started on <the branch from step 1>` and `Commits: <base>..<tip>`, where base is the task's base: the base your prompt named, or the new base your last conflict round reported

Proof's before state, once the source has changed: commit, `git checkout [base] -- <source paths>`, run the test for its red line, `git checkout HEAD -- <those paths>`, then `git status --short` prints nothing. A source path new since the base cannot be rebuilt this way: use the `red not captured` line.

## On a writer report

Every writer report: the first, a fix round, a conflict round, the cleanup, and its send-back. An approach note's return, first or revised, by `references/approach-check.md`, carries no commit: it gets only step 1's path check, on the worktree root its note path starts with, then step 2. In order, before any judge:

1. The `Worktree:` path is `<main root>/.claude/worktrees/<one segment>`, `git worktree list` names it, and it holds no quote, newline, or other control character. The `Commits:` base is the task's base by **Dispatch**: after a conflict round, the [current tip] its CONFLICT prompt named. Base and tip are hex hashes. Otherwise hold that task and stop and ask: its stop checks did not run
2. `rsync -a --update '<worktree>/[relative plan dir]/reports/' '<plan dir>/reports/'`, and the same for `scripts/`. Judges, the ledger, and Diagnose read the report there. A non-zero exit holds the task and keeps its worktree
3. `git -C '<worktree>' status --short --branch` prints only `## HEAD (no branch)`. Otherwise message the writer once to commit or detach. Still not → hold the task and stop and ask
4. The review scope is `git diff --stat <base>..<tip>`, in place of the scope check in `SKILL.md` step 3

## Views

Judges run these from your checkout and never enter a worktree. The range holds only this task's commits.

| View | Commands |
|---|---|
| First review | `git diff <base>..<tip> -- <Files paths>` and `git diff --stat <base>..<tip>`: a path outside Files is a finding. A file at the task's state: `git show <tip>:<path>` |
| The edit only | `git diff <previous tip>..<tip> -- <Files paths>` |
| The whole task | `git diff <base>..<tip> -- <Files paths>` |

## Fix round

No snapshot: the previous tip is the judged state. FIX FORWARD goes to the same writer by message, and its fix is a new commit. Gone → a fresh worktree spawn of the same agent that detaches to the task's last commit, with the fresh-spawn blocks of `references/fix-round.md`. The old worktree is then removed by step 4 of **Integrate and close** when `git -C '<path>' status --short` prints nothing and its HEAD equals that commit. Otherwise it is kept and named in the part report.

## Integrate and close

In pass order, in your checkout:

1. `git cherry-pick --no-commit <base>..<tip>`. A conflict → **Conflict**
2. Close-out items 1 and 2 in `SKILL.md`, with the touched paths from `git diff --name-only --no-renames <base> <tip>`, which names both sides of a rename, so the task lands as one path-scoped commit. Those names come from a writer's commits: single-quote each one in the command. A name holding a quote, a newline, or another control character stops and asks
3. `git status --short` shows nothing outside the plan directory but the worktrees under `.claude/worktrees/`: each line `git status --short --untracked-files=all -- .claude/` prints is `?? .claude/worktrees/<name>/` for a path `git worktree list` names. Any other change, under `.claude/` too, tracked or not → stop and ask
4. Only when `git -C '<path>' status --short` prints nothing and `git -C '<path>' rev-parse HEAD` equals the task's last reported tip, otherwise keep it with `kept - <reason>`: `git worktree unlock '<path>'` when `git worktree list --porcelain` shows it `locked`, since Claude Code locks a kept agent worktree. Then `git worktree remove '<path>'`, and `git branch -d '<the branch it started on>'` only when that branch is `worktree-<the path's last segment>`: any other branch is kept and named in the `done` entry. Never with `--force`
5. Close-out item 3. The `done` entry adds `Worktree: removed`, or `Worktree: kept - <the reason or the refusal>`. The part report names a kept one

## Conflict

`git cherry-pick --abort`, append `## Integration conflict - [phase]/[id] - [paths]`, and message the same writer the CONFLICT prompt, its [current tip] being `git rev-parse HEAD` in your checkout. Gone → a fresh spawn by **Fix round**, given the CONFLICT prompt too. Its report goes through **On a writer report** and, with writer proof on, the proof check in `references/writer-proof.md`. Then the task's Task review or Mechanical check judge gets the RESOLUTION prompt: by message while still addressable, else a fresh spawn with its full prompt first. Score with `references/scoring.md` and route as for a re-review: PASS → **Integrate and close** again.

A second conflict on one task holds it and stops and asks. Other tasks keep moving. A conflict round is not a failed review.

```
Integration conflict - Task [ID], at [conflicted paths]
In your worktree: `git rebase [current tip]`. Resolve each conflict inside your Files only, then `git add -- <path>` and `git rebase --continue`. Never `git rebase --skip`.
Rerun the related tests for every path you resolved. A fix they need is a new commit, by the Writer section of the `implement-plan-execution` skill's `references/worktrees.md`.
Before reporting, `git status --short` prints nothing.
Self-check and proof: as your CODE prompt's block says, for the resolution (writer proof on only)
Write the full report to [report directory]/[phase]-[ID]-writer-conflict.md.
Return at most 6 lines: Report, `Commits: <new base>..<new tip>`, the conflicted paths, tests run with pass/fail, Self-check and Proof (writer proof on only).
```

```
Resolution review - Task [ID]
Integrating this task conflicted at [conflicted paths], and its writer rebased it onto the current tip. Judge only the resolution: what the rebase did not change was already judged.
Run from this checkout, never inside a worktree: `git range-diff [old base]..[old tip] [new base]..[new tip]` and `git diff [new base]..[new tip] -- [conflicted paths]`.
Read [writer conflict report path]. Read its `Proof:` lines as claims to check (writer proof on only).
Judge: each conflicted path keeps this task's change and the tip's; a change the range-diff shows beyond the resolution is a finding; a path outside [Files line, verbatim] is a finding.
Output, at most 10 lines plus one per finding: VERDICT: PASS | FAIL, Findings in your prompt's shape, Unverified.
```

## Cleanup

The cleanup writer is a worktree spawn from the tip after the part's last close-out. Its edit and its send-back are commits. The closed-list review reads its range, and a path its `git diff --stat <base>..<tip>` lists outside its Files is a blocker it caused. Close lands the range as one path-scoped commit by **Integrate and close**.

## Reopened task

A task reopened by a part check or **Red suite** has no worktree: it was removed at close, so its writer counts as gone. A fresh worktree spawn of the same agent goes out from `git rev-parse HEAD` in your checkout. Its whole-task view is `git show <task hash>` plus its fix range, `git diff <base>..<tip> -- <Files paths>`. The fix lands by **Integrate and close**.

## Stop

Dispatch nothing new, let running spawns report, and close what passed. Then name in the report every task worktree still present, with its task, path, last commit, and whether `git -C '<path>' status --short` prints nothing. Never remove one that holds a commit or a change not on the phase branch, and never with `--force`.

## Resume

Before the first dispatch. A worktree that a writer report of a task in a `## Chain` ledger entry names belongs to a chain: **Resume** in `references/chains.md` decides it. First, a ticked task with no `done` entry whose landing commit `git log` shows gets close-out item 3 with that hash, then step 4 of **Integrate and close** when its worktree is still there. Then, for each worktree under `<main root>/.claude/worktrees/` that a writer report's `Worktree:` line in the ledger names:

| State | Action |
|---|---|
| Its task has a `done` entry | Remove it by step 4 of **Integrate and close** |
| Open, `git -C '<path>' status --short` prints nothing, and HEAD equals the last reported tip | A PASS decision on that tip with no `done` entry → **Integrate and close**. Otherwise a fresh writer takes over from that tip, and the old worktree is removed by step 4 |
| Changes in `status`, or HEAD past the last reported tip | Keep it, and name it in the setup summary and the part report. The task restarts from its last reported tip, or from HEAD when none |

A worktree no writer report names is left alone and named in the setup summary.
