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

The plan re-checks the size: over 10 leaves → stop and offer to split, with the first slice run express.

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

**Resume** after an interruption or a context reset, from the checkboxes, `progress.md`, and `git log --oneline <Base>..HEAD`:

| State | Action |
|---|---|
| HEAD is an `[AI] wip checkpoint` | `git reset --soft HEAD^`, then the rows below |
| Uncommitted changes on a leaf with a `done` entry: a fix round was cut off | Message its fix writer for its report. Writer gone → a fresh writer finishes it under the FIX prompt's preamble. Then Fix step 3 |
| A leaf with uncommitted changes and no `done` entry | Message its writer for its report. Writer gone → a fresh spawn of the same agent finishes the leaf on top of those changes. The report goes through Build step 3 |
| Every leaf ticked, no `## Done` | Rerun Review as round N+1, N being the last `## Review round` in the ledger |

## 1. Requirements: the only stop

1. `git status --short` prints nothing, and `git check-ignore -q .plans/<feature>` exits 0. Either fails → ask. Per-task commits stage by path, and a stray user edit would ride along
2. Ground in the code. When you can name the files, read them. Otherwise send one `scout` for a brief of at most 25 lines: files and symbols, current behaviour, test style, gotchas. Never ask the user a fact the repo answers
3. Record the test, lint, and build commands, and a related-test command if the project defines one, from `.agents/readiness.md`, manifests, or CI config. Never invent one. The readiness file's `Parallel tests:` command, when established, is the test command. Record its `Slow tests:` and `Order check:` flags and its `Suite baseline:`. Record its `Ports and data:` and `Machine alone:` lines as run rules. A missing command is named in step 7
4. Work a user or operator touches → run the **Set the bar** steps of the `product-craft` skill. Work on the security surface → one Security scope question
5. Ask in structured question calls, frontier questions only. Shape and order: `~/.agents/skills/implementation-plan-requirement/references/question-quality.md`. Ask what changes scope, observable behaviour, data or contract shape, compatibility, security, money, or anything a user perceives. For internals, assume the boring option and record it under `## Assumptions`. Step 4's questions share these calls. More than 8 open decisions, or an answer that opens new ones after the second call → the feature is too big, by the Gate
6. Write `requirements.md` from `~/.agents/skills/implementation-plan-requirement/references/requirements-template.md`. Keep Goal, Non-goals, Requirements, Acceptance, Assumptions, Not yet specified, and an empty Change log. Add Quality bar and Security scope when step 4 fired, and Decisions when a real choice was made. Drop Glossary. Run the **Pre-approval lint** in that `question-quality.md`. Fix each flagged line, or make it a question
7. Present the file path and at most 8 lines: goal, scenario count, non-goals, assumptions, commands, and any missing one. Ask for an explicit yes. A no → revise and ask again. A yes → run to **Done** without stopping again, apart from **Stop conditions**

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

1. On the default branch → `git checkout -b <feat|fix|refactor>/<feature>`. Append `## Phase started - phase 1 - branch <branch>`, `Base: <git rev-parse HEAD>`, and `Run rules:` from Requirements step 3
2. Run `python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py status <plan dir> --rolling`, adding `--running <comma-separated IDs>` while any leaf is in flight. Spawn every leaf on its `batch:` line as a background spawn of its `Writer:` agent, with the WRITER prompt in `references/writer-prompts.md`, all in one message. Never spawn a leaf that is not on the line
3. Act on each report as it arrives, while the others run:

   | Report | Action |
   |---|---|
   | `COMPLETE`, every `Done when` line holds with a command and its output line, every changed file is in the leaf's `Files` | **Close it**: tick the leaf, and its parent once every leaf under it is ticked. `git add -A -- <every Files path the leaf created, changed, or deleted>`, then `git commit -m "[AI] <summary, max 50 chars>" -- <same paths>`. Append `## 1/<id> - done - <hash>`, plus a `Deviation:` line for each the report names. Then step 2 again |
   | A related test fails in a file another in-flight leaf owns | Not this leaf's failure. Close it. The final verification judges the whole tree |
   | `INCOMPLETE`, or a `Done when` line with no proof | Message the same writer once with the gap. Still short → `task-light` or `sonic` goes to a fresh `task`, `uxui-designer` to a fresh `uxui-designer`. Short again, or a `task` leaf → a plan defect, by the next row |
   | The plan is wrong: a missing file, an approach the code rules out | Edit the leaf and re-lint, then message the same writer the edited leaf. A new path an in-flight leaf owns → add a `Blocked by` edge and re-dispatch after that leaf closes. The fix changes `requirements.md` → stop |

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

Wait for every judge. Append `## Review round <N> - <each judge's verdict> - <HEAD hash>`. Route each finding. Two judges reporting one root cause make one finding.

| Finding | Route |
|---|---|
| Blocker, material, or minor. A failed check. An unserved scenario | Fix round |
| An unavailable required check | **Stop conditions**. A writer cannot fix the environment |
| Nit, preference, pre-existing, release item | Final report |
| Unverified, could not exercise, or an unmeasured `Craft:` line | Final report under **Not verified**, first |

No fix-round finding → **Done**.

## 5. Fix rounds: at most two

1. Attribute each finding by its location to the leaf whose `Files` hold it, and group them by leaf
2. Message each leaf's writer the FIX prompt in `references/writer-prompts.md`. A writer that is gone → a fresh spawn of the same agent with the fresh-writer preamble. A finding no leaf owns, one that spans several leaves' files, or one whose writer says it needs a new file or a signature other code calls → one fresh `task` with the preamble, as group `review-<N>`. Groups with disjoint files go out in one parallel dispatch
3. Close each fix report like a Build report: `git add -A -- <the paths the report names>` and commit those paths, then append `## 1/<id> - fix <N> - <hash>`
4. Re-review in one parallel dispatch. Message each judge that had a finding the RE-REVIEW prompt in `references/review-prompts.md`, with `[pre-fix hash]` from the last `## Review round` line, and add a fresh VERIFY. TESTER and DESIGN re-walk only when the fix touched their surface. Append the round line and route by the table in step 4
5. Blocker or material still open after the second fix round → **Stop conditions**. Only minors or nits still open → **Done**, with each one listed

## Done

1. `git status --short` prints nothing. Append `## Done - <HEAD hash>`
2. Report: **Not verified** first, then what the feature does now, scenarios with the tests that prove them, `git log --oneline <Base>..HEAD`, the last VERIFY counts and wall-clock against the suite baseline, each judge's verdict, deviations, open nits, pre-existing findings, and release items
3. Draft a PR body by Step 4 of the SHIP REVIEW prompt in `~/.agents/skills/implement-plan-execution/references/ship.md`, from the REVIEW report and the ledger, into the session scratch directory. Show it and ask whether to push the branch and open the PR. On a yes, `git push -u origin <branch>`, then `gh pr create --body-file <draft>`, and delete the draft

## Stop conditions

Wait for every writer in flight to report. Then stop and ask, with the tree clean or a `[AI] wip checkpoint` commit, when:

- an answer would change `requirements.md`
- an action is destructive or irreversible: a migration, a backfill, a deletion, a deploy
- a writer still fails a leaf after the escalation in Build step 3
- a blocker or material finding survives the second fix round
- a required check cannot run in this environment
