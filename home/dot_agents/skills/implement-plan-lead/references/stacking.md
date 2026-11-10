# Stacking

A **stack** starts phase M on the branch of phase N, the phase it depends on, while N's ship runs, instead of after N's merge. M runs as a lane by §4 of `references/parallel.md`, and N's ship stays in the main checkout. On a host whose map names no worktree spawn, nothing here applies: M waits for N's merge with no ruling.

## When

All hold, otherwise M waits for N's merge and runs by the Loop:

- N runs in the main checkout with task worktrees: its latest `## Isolation` entry reads `task worktrees`. In a shared tree N's writers stop in the main checkout, where M's lane under `.claude/worktrees/` would reach the stop hook's path list and stop N's tree checks
- No lane runs. A stack is two phases, so nothing else starts beside it
- M is at or below Y, its `Depends on` names N, and every other phase it needs has `## Shipped`

## Check ahead

After approving M's planned-ahead plan, while N runs its last part, with **When** and the serial-ruling and base-branch bullets of §1 in `references/parallel.md` holding: spawn a fresh `reviewer` with that file's PARALLEL CHECK prompt, its table cut to Runtime, Browser, Machine, External, and Setup, and this sentence after its first paragraph: "Phase [M] starts on phase [N]'s branch while [N]'s ship runs, so its code builds on [N]'s by design: judge only these factors. Phase [N]'s ship keeps the settings it runs with now, so put every run rule on phase [M]'s side."

| Result | Append to `progress.md` |
|---|---|
| Every factor `independent` | `## Ruling - phase [M] stacks on phase [N] - [one line of evidence per factor]` |
| Any other answer, or a failed **When** condition | `## Ruling - phase [M] waits for phase [N] to merge - [the failed condition or factor, such as "phase [N] runs on a shared tree"] - [evidence]`. M runs by the Loop after N ships |

The final report carries the waits ruling, so it says why a phase did not stack.

## Start

A `status` run prints `stackable: [M] on [N]`, the stack ruling exists, and `git worktree list` shows no lane of M (a kept lane of M resumes by §6 of `references/parallel.md`) →

1. Message M's planner the RECONCILE prompt from `references/prompts.md`, naming N's latest `## Ship started` hash, or spawn a fresh `planner` with it. Approve its reply by **Plan**
2. Run M as a lane by §4 of `references/parallel.md`, with the `Lane` block's stacked step filled, its base N's branch. N's ship goes on in the main checkout

Two phases share ten tasks in flight: the `Lane` block and the COORDINATOR prompt's ship lines carry `--cap 5`.

## Each later part

M's next part runs the `Lane` block's stacked step, which merges its base after setup and before the first dispatch:

| N's ledger | Base |
|---|---|
| No `## Shipped` | N's branch, so N's ship-fix commits reach M first |
| `## Shipped` | `main` |

Merge, never rebase: a rebase rewrites the hashes M's ledger holds and can need a force push. A conflict `QUESTION` → as §5 of `references/parallel.md`, message the coordinator to add a task that merges the base and resolves it, with no serial ruling: M builds on N by design. **Ship** step 8 does not reconcile M again.

## Ship

M's ship reviewer reads the base its stacked step names.

| M's `SHIP` report arrives | Action |
|---|---|
| N has no `## Shipped` | Hold it, with no **Ship** step and no message |
| N's **Ship** step 7 is done | Act on the held report by §5 of `references/parallel.md`: `main` now holds N, so the merge-base check sends `Merge base` with `main`, the rerun judges the merge, and the PR targets `main` |

M runs as a lane until it ships.

## Stop and resume

N's ship ends in **Stop the run** → §6 of `references/parallel.md` stops M at its next task boundary: no new dispatch, passed tasks close, and the coordinator reports with its `pwd`. The final report names M, its branch, its base N, `stopped: phase [N] did not ship`, and any held `SHIP`.

On resume the stack ruling is the record: each part of M gets the stacked step, its base chosen by N's `## Shipped`.
