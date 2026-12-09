---
name: implement-plan-express
description: Use when the user invokes implement-plan-express, or asks to take one small or medium feature from requirements to reviewed, committed code in a single run ("express", "plan and build it", "build it end to end", "gather requirements, plan, and build it in one go").
---

# Implement Plan Express

One session takes one feature from request to reviewed, committed code. This session is the lead: it interviews, plans, dispatches writers, and routes the final review. It never writes source code itself.

## Gate

| Size | Signal | Route |
|---|---|---|
| Too small | One file, no open decision, describable in one sentence | Do it directly, without this skill, and say so |
| Express | One feature, one branch, at most 10 leaf tasks, at most 8 open decisions, no data migration | Run this skill |
| Too big | Several features or PRs, over 10 leaf tasks, a migration or backfill on shared data, a contract another service consumes | Stop. Recommend the full pipeline: `implementation-plan-requirement`, `implementation-plan-creator`, then `implement-plan-execution` or `implement-plan-lead` |

Re-check size after planning or repair. Outside the Gate → report out of scope and recommend the full pipeline; never trim the request or start a smaller slice without the user's choice.

**Cut, and never added back mid-run:** per-task review, per-batch verification, approach checks, blind tests, writer proof, cleanup queues, scoring arithmetic, planner and coordinator subagents, plan approval, parts and handoffs, task worktrees.

**Security surface**: auth, authorization, crypto, secrets, tenant data, money, or validation of input that crosses a trust boundary (a request, an upload, a webhook, another service's message).

## Durable state

`.plans/<feature>/` holds `requirements.md`, `plan.md`, and `progress.md`. The `implementation-plan-creator` skill's **Plan Documents** section governs all three: git-ignored, never committed, never referenced from code, commits, or docs. `progress.md` is append-only:

```markdown
## Phase started - phase 1 - branch feat/csv-export
Base: a1b2c3d
Run rules: tests bind port 5432; the app needs the machine alone
## 1/1.2 - done - e4f5a6b
Deviation: reused `RetryPolicy` instead of a new helper
## Review round 1 - verify FAIL, review FAIL, security PASS, tester PASS - e4f5a6b
## 1/1.2 - fix 1 - c7d8e9f
## 1/review-1 - fix 1 - d0e1f2a
## Review round 2 - verify PASS, review PASS - d0e1f2a
## Done - d0e1f2a
```

**Resume** after an interruption or context reset: first read rulings, Change log, and persisted recovery counts under `references/autonomous-decisions.md`, then use checkboxes, `progress.md`, and `git log --oneline <Base>..HEAD`:

| State | Action |
|---|---|
| HEAD is an `[AI] wip checkpoint` | `git reset --soft HEAD^`, then the rows below |
| Uncommitted changes on a leaf with a `done` entry: a fix round was cut off | Message its fix writer for its report. Writer gone → a fresh writer finishes it under the FIX prompt's preamble. Then Fix step 3 |
| A leaf with uncommitted changes and no `done` entry | Message its writer for its report. Writer gone → a fresh spawn of the same agent finishes the leaf on top of those changes. The report goes through Build step 3 |
| Every leaf ticked, no `## Done` | Rerun Review as round N+1, N being the last `## Review round` in the ledger |

## 1. Requirements: clarify intent, then proceed

1. `git status --short` prints nothing, and `git check-ignore -q .plans/<feature>` exits 0. Either fails → ask. Per-task commits stage by path, and a stray user edit would ride along
2. Ground in the code. When you can name the files, read them. Otherwise send one `scout` for a brief of at most 25 lines: files and symbols, current behaviour, test style, gotchas. Never ask the user a fact the repo answers
3. Record the test, lint, and build commands, and a related-test command if the project defines one, from `.agents/readiness.md`, manifests, or CI config. Never invent one. The readiness file's `Parallel tests:` command, when established, is the test command. Record its `Slow tests:` and `Order check:` flags and its `Suite baseline:`. Record its `Ports and data:` and `Machine alone:` lines as run rules. A missing command is named in step 7
4. Work a user or operator touches → run **Set the bar** in the `product-craft` skill. On the security surface, establish Security scope from user intent and evidence; ask for missing intent
5. Ask structured frontier questions using the shape and order in `~/.agents/skills/implementation-plan-requirement/references/question-quality.md`. Ask missing user intent, domain facts, or authorization, never guess them. Once the outcome and constraints are clear, this workflow delegates implementation and product details within that outcome and quality bar to the lead. For those decisions, late gaps, disagreements, or failures, use `references/autonomous-decisions.md`. More than 8 open decisions, or an answer opening new ones after the second call → the Gate
6. Write `requirements.md` from `~/.agents/skills/implementation-plan-requirement/references/requirements-template.md`. Keep Goal, Non-goals, Requirements, Acceptance, Assumptions, Not yet specified, and Change log; add Quality bar, Security scope, and Decisions when applicable. Drop Glossary. Run **Pre-approval lint** in that `question-quality.md`: explicit user-named technologies remain constraints, and agent-decided details follow the decision reference, not guessed facts hidden in Assumptions. Fix gaps or ask
7. When clear, present the path and at most 8 lines: goal, scenarios, non-goals, decisions, commands, and missing checks. Continue to Plan in the same turn, without a ceremonial yes. Wait for requirements approval only when the user explicitly requested it

## 2. Plan: shown, never gated

1. Write `.plans/<feature>/plan.md` from `references/plan-template.md`. Checkbox lines and the six detail lines follow the **Task Format** section of the `implementation-plan-creator` skill. Leave out the `Risk:`, `Contract:`, and `Blind test of:` lines
2. Shape it for parallel writers:
   - A leaf owns its `Files`. Two leaves that edit one file merge into one leaf or take a `Blocked by` edge
   - A leaf that creates a symbol other leaves call goes first and states its signature in `Change`. Its consumers are blocked by it, and by no other consumer unless both edit one file
   - Each leaf tests its own scenarios, each at one level, by **One behaviour, one test** in `~/.agents/skills/clean-code/references/test-quality.md`. A test file already covers the code it changes → `Files` names that file, so the leaf adds its cases there. Two leaves that need one test file follow the first bullet
3. Give each leaf a `Writer:` line, from the first row that matches:

   | Writer | Leaf |
   |---|---|
   | `task` | On the security surface |
   | `uxui-designer` | Builds or changes a web UI or mobile screen |
   | `sonic` | Mechanical: rename, move, constant or config edit, generated-code refresh. No branching |
   | `task-light` | `Change` names the files and the approach, leaving no design choice |
   | `task` | Everything else |

4. Run `python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py lint <plan dir>` until it prints `clean`, then the same script with `shape`. A `longest chain holds all` line → re-check each edge and keep only real ones
5. Check by hand what lint cannot: every scenario ID in `requirements.md` sits in some leaf's `Serves`, and every `## Quality bar` row is named in some leaf's `Change`
6. Print at most 10 lines: each leaf with its writer, and the waves from `shape`. Go straight on to Build in the same turn

## 3. Build: parallel writers, no judges

1. On the default branch → `git checkout -b <feat|fix|refactor>/<feature>`. Append `## Phase started - phase 1 - branch <branch>`, `Base: <git rev-parse HEAD>`, and `Run rules:` from Requirements step 3. Initialize recovery limits/counts under the decision reference
2. Run `python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py status <plan dir> --rolling`, adding `--running <comma-separated IDs>` while any leaf is in flight. Spawn every leaf on its `batch:` line as a background spawn of its `Writer:` agent, with the WRITER prompt in `references/writer-prompts.md`, all in one message. Never spawn a leaf that is not on the line
3. Act on each report as it arrives, while the others run:

   | Report | Action |
   |---|---|
   | `COMPLETE`, every `Done when` line holds with a command and its output line, every changed file is in the leaf's `Files` | **Close it**: tick the leaf, and its parent once every leaf under it is ticked. `git add -A -- <every Files path the leaf created, changed, or deleted>`, then `git commit -m "[AI] <summary, max 50 chars>" -- <same paths>`. Append `## 1/<id> - done - <hash>`, plus a `Deviation:` line for each the report names. Then step 2 again |
   | A related test fails in a file another in-flight leaf owns | Not this leaf's failure. Close it. The final verification judges the whole tree |
   | `INCOMPLETE`, or a `Done when` line with no proof | Recovery in `references/autonomous-decisions.md`; do not close without proof |
   | The plan is wrong: a missing file, an approach the code rules out | Repair the plan under that reference, re-lint, then re-dispatch within ownership. Missing intent still requires clarification |

4. Every leaf ticked and nothing in flight → Review

## 4. Review: once, on the whole diff

One parallel dispatch, prompts in `references/review-prompts.md`. When the run rules say the app needs the machine alone, TESTER, DESIGN, and CRAFT go out after VERIFY reports, in this round and every re-review.

| Judge | Agent | When |
|---|---|---|
| VERIFY | `verifier` | Always, with only the commands Requirements step 3 recorded |
| REVIEW | `ship-reviewer`, effort `high` | Always |
| SECURITY | `security-reviewer` | The diff touches the security surface, or an Acceptance line is a `Security:` line or asks for a security review |
| TESTER | `tester` | The diff changes a surface a human operates: web UI, mobile app, TUI, CLI. It also judges every `Craft:` line |
| DESIGN | `uxui-design-review` | The diff changes a web UI or mobile screen |
| CRAFT | `ship-reviewer`, effort `high` | `requirements.md` has a `Craft:` line and no TESTER runs |

Wait for every judge. Append `## Review round <N> - <each judge's actual verdict> - <HEAD hash>`. Route findings under `references/autonomous-decisions.md`; duplicate root causes share one recovery record.

| Finding | Route |
|---|---|
| Failed check, unserved scenario, blocking defect | Fix round |
| Disagreement or potentially nonblocking tradeoff | Lead adjudication under the decision reference; preserve judge verdicts |
| Unavailable required check | Authorized environment recovery under the decision reference, then rerun |
| Optional human sensory gap | **Not verified**, first; a required gap blocks Done |
| Nit, preference, pre-existing, release item | Final report, only if nonblocking under the decision reference |

No unresolved required check or blocking finding → **Done**.

## 5. Fix rounds: progress-based recovery

1. Attribute findings to owners and stable root causes. Reserve round and attempt counts before dispatch, following `references/autonomous-decisions.md`
2. Send FIX from `references/writer-prompts.md` to each owner; replacement/redesign uses the recovery reference's suitable fresh writer and preamble. Unowned or cross-leaf findings, new files, or shared signatures → repair ownership first, then a suitable fresh writer as group `review-<N>`. Disjoint groups dispatch in parallel
3. Check each fix report against its assigned paths and acceptance evidence before closing it like a Build report. Commit only those paths; append `## 1/<id> - fix <N> - <hash>`, evidence, and recovery outcome
4. Re-evaluate Review applicability against the final diff. Re-review all affected required axes and prior findings; existing judges get RE-REVIEW from `references/review-prompts.md` with the last review hash, newly applicable judges get their initial prompts. Add fresh full VERIFY under the run rules; source-changing setup recovery also follows the decision reference's final VERIFY sequence. Append the round line and route by Review's table
5. Still blocked → diagnose, redesign, or retry under the recovery reference within persisted budgets. Exhaustion → **BLOCKED**, not a request for routine implementation approval

## Done

1. Every mandatory behavior holds and the last required verification passes on the final source state, covered by applicable independent reviews; stale pre-repair evidence cannot cover changed paths. No reachable introduced or exposed vulnerability, crash, or data loss remains. Accepted nonblocking findings follow the decision reference. `git status --short` prints nothing; append `## Done - <HEAD hash>`
2. Report: **Not verified** first, behavior and scenario proofs, `git log --oneline <Base>..HEAD`, last VERIFY counts and wall-clock against baseline, actual judge verdicts, rulings, recovery counts, deviations, accepted tradeoffs, pre-existing findings, and release items
3. Local completion is the default: no push/PR question or unsolicited draft. Only the user's explicit publishing authorization permits a non-default branch push or PR creation, within its exact scope; never infer merge, release, or deploy authorization

## Stop conditions

Wait for writers in flight; preserve their work and leave the tree clean or a `[AI] wip checkpoint` commit. Distinguish:

- **ASK** for unresolved user intent/domain facts, changed user constraints, or missing authorization, including late discoveries. Continue independent authorized work while waiting; never guess an answer
- **ASK** before destructive, external, paid, credential, or permission actions not already authorized; existing safety boundaries remain unchanged
- **BLOCKED** for exhausted recovery budgets, irrecoverable required checks, or an out-of-Gate feature. Report evidence, unfinished acceptance, counts, and preserved state; do not ask the user to approve another implementation attempt
