# Chains

A chain is up to three tasks, each blocked only by the one before, that name the same Files. One writer takes them in order in one task worktree, so each task starts on the commits of the one before.

## When

Task-worktree mode only, by **When** in `references/worktrees.md`. There every `status --rolling` call carries `--chains`, which prints a `chain: <head> <next> [<next>]` line after `batch:` for each batch task that heads a chain. A shared tree never passes `--chains`, and nothing below applies.

## Dispatch

The head goes out as its `batch:` leaf does, by **Dispatch** in `references/worktrees.md`: the CODE prompt for the head, with the CHAIN block below after its **Task worktree** block. The other chain tasks get no spawn of their own. Every chain ID goes in `--running` from that dispatch until it closes, so each counts as a task in flight. That dispatch appends `## Chain - [phase] - [IDs in chain order]` to the ledger.

Each report's `Commits:` line names only its new commits. Its base is the writer's last reported tip, or the dispatch base for the first report. Step 1 of **On a writer report** in `references/worktrees.md` checks it against that, in place of the task's base by **Dispatch**. A task's own commits are the ranges its reports name, and its base is the base of its first report.

## Each report

A writer report on a chain task goes through **On a writer report** in `references/worktrees.md`. Then that task's judges go out at once, on its range from its base to its tip. In the same turn the writer gets CHAIN NEXT for the next chain task, unless a fix round for an earlier chain task waits: that FIX FORWARD goes first, and CHAIN NEXT follows its report. A next task with a `Risk:` line runs `references/approach-check.md` first: CHAIN NEXT carries its APPROACH block, the returned note goes through that file's steps 2 to 4, and the writer starts code only after the check passes.

Never message the writer while it runs. A finding that arrives then waits for its next report.

## Fix round

FIX FORWARD goes to the chain's writer, by **Fix round** in `references/worktrees.md`, with [base] set to the writer's last reported tip. The fix is a new commit on its HEAD, so the edit-only view is that range. The task's whole-task view is `git show` of each of its own commits, never a range that holds another task's commit.

Writer gone → a fresh worktree spawn by **Fix round** in `references/worktrees.md`, detached to the chain's last reported tip, not the task's last commit. It takes the fix, then the chain tasks not yet started, with the CHAIN block. The old worktree goes by step 4 of **Integrate and close**, its HEAD checked against the tip the fresh spawn detached to.

## Close

Chain tasks close in chain order. A chain task lands when it and every earlier chain task have passed, and its range, from the chain's last landed commit (the dispatch base before any) to its own last commit, holds no commit of a chain task that has not passed. Tasks that share such a range land together, in chain order, by **Integrate and close** in `references/worktrees.md` on that range: one commit, which each task's `done` entry names. Its step 4 runs only when the chain's last task closes, against the chain's last reported tip, and only when the last landed range ends at that tip. Otherwise the worktree is kept and named.

## Conflict

By **Conflict** in `references/worktrees.md`, with these changes. The CONFLICT prompt waits for the writer's current report, and its rebase reads `git rebase --onto [current tip] <the chain's last landed commit>`, so landed commits are not replayed. That report's `Commits:` base is [current tip], which is the chain's last landed commit from then on. `git range-diff <the chain's last landed commit before the rebase>..<the writer's last reported tip> <new base>..<new tip>` maps each chain task's own commits to their new hashes, and Close, later bases, and every view use those. A new commit after every paired one, such as a test fix the CONFLICT prompt asks for, counts as the last reported chain task's. Any other commit the range-diff leaves unpaired, old or new, holds the chain and stops and asks. The Task review or Mechanical check judge of each chain task whose commits it shows changed gets RESOLUTION, after any verdict still pending. That prompt names only the task's own commits: its range-diff takes each old commit and its new one as `<old>^..<old> <new>^..<new>`, and `git show` of each of its new commits, a counted test fix included, replaces its `git diff` line, never a range that holds another task's commit. PASS for every task in the landing range → **Integrate and close** again.

## Stop

By **Stop** in `references/worktrees.md`. A chain task the writer never started stays open in the plan.

## Resume

A chain's worktrees are every worktree that a writer report of one of its tasks names, the tasks of a `## Chain` ledger entry. The first step of **Resume** in `references/worktrees.md` still records a missing `done` entry, but the step 4 of **Integrate and close** that it runs, and its rows, never apply to them. The chain's tasks land only by **Close** above, so a passed task waits for every earlier chain task. Each of its worktrees goes by step 4 only at the chain's last close, against the last tip reported from it, and until then is kept and named in the setup summary. A chain task that still needs its writer, for a fix or a first start, goes to a fresh worktree spawn of the same agent from the chain's last reported tip, as **Fix round** above sends one for a gone writer, with the CHAIN block for the tasks not yet started. The chain's last landed commit is the latest of: the last own commit of the last chain task with a `done` entry, a conflict report's base, or the dispatch base.

## CHAIN block

```
### Chain
You take tasks [IDs], in this order, one at a time, starting with Task [head ID] above. The next task, or a fix for one you finished, comes by message.
For each task: read its task block and scenarios before you start it, do it, commit it, report it, then stop.
Each task's commits touch only its own Files. Your `Commits:` line names only the commits since your last report: <your last reported tip, or [base commit] for your first report>..<tip>.
```

## CHAIN NEXT

```
Chain next - Task [ID]
Read task [ID] in [phase file path], and [scenario IDs] in [requirements.md path], each block in full. Your CODE prompt's other blocks hold for it.
Base: [base], your HEAD now.
Write the full report to [report directory]/[phase]-[ID]-writer.md in your CODE prompt's report shape, and return its lines.
```
