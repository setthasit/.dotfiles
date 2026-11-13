---
name: implementation-plan-creator
description: Use when the user asks to create an implementation plan, plan a feature or refactor, break down a feature, produce a development roadmap, or detail the next outline phase ("create a plan for", "help me plan", "plan the next phase"). Turns an approved `requirements.md` into phased checkbox tasks for implement-plan-execution, writes plan documents only, then stops for review.
---

# Implementation Plan Creator

Turn an approved `requirements.md` into a plan the `implement-plan-execution` skill can run in dependency order, closing out one task at a time: design decisions, tasks with pointers into the real code, declared blocking edges, and a definition of done on every task.

## Gate

`.plans/{feature-name}/requirements.md` must exist and be approved. Missing or unapproved → stop, read the `implementation-plan-requirement` skill, run it, and return here on a later request. Never write a plan from a raw request: an unwritten requirement becomes an unreviewable task.

## Boundary

- Planning documents only. Nothing is written outside `.plans/{feature-name}/`: no code, no config, no test, no repo doc. This holds even when the request says "plan and build", "plan and implement", or "then do it"
- A small or medium feature the user wants taken from request to committed code in one run → the `implement-plan-express` skill, not this one
- **The plan files are the deliverable.** The work is complete when the last file is written and presented. Unchecked `- [ ]` boxes are the product, not work left for this session
- Never delegate around it either. No `task`, `sonic`, writer, or any subagent that touches code. Delegation carries no authority the planner lacks
- An explicit yes approves the design. It is not a start signal. Approved → say so and stop. Execution is a separate user request, run under the `implement-plan-execution` skill, best in a fresh session

## Structure

A **phase** is one feature: one branch, one PR, one mergeable behaviour increment. A **part** is the slice of a phase one execution session finishes. Brownfield default: single phase, single part.

Split into phases when any holds:

- the work holds more than one feature. One requirement, or one tight scenario group, per phase. Split by scenario group, never by layer. A layer-only phase merges dead code
- stacks that ship independently (a backend contract before the client that consumes it)
- a standalone mergeable increment that later work depends on (a shared helper, a migration)

Order the phases: a shared prerequisite first, then the slice that makes the feature usable, then the slices that extend it.

| Shape | File | Template |
|---|---|---|
| Single phase | `.plans/{feature-name}/plan.md` | `references/template-single-phase.md` |
| Multi phase | `.plans/{feature-name}/phase-1-xxx.md`, `phase-2-yyy.md`, … | `references/template-multi-phase.md` |

Each phase stands alone: builds, tests green, no dead code, no half-wired API.

### Parts: one execution session each

A phase over ten leaf tasks is cut into parts, so one execution session can finish each:

- At most **ten leaf tasks per part**. A phase has no cap on parts. The executor may add a last part, `Ship fixes`, for ship-review findings. Never plan it
- Parts are `### Part {N}.{k}: {name}` sections inside the phase's one file. A single-phase `plan.md` is phase 1. Task IDs run on across parts: part 2 starts at the next task number
- A part may leave code that nothing calls yet. It never leaves the branch red: every part ends with build and tests green and every task committed. Only the whole phase must be mergeable
- Cut where no task is blocked by a task in a later part
- Aim for waves of up to ten writers. The executor runs together leaves with no edge between them and no shared path in `Files`: up to ten in rolling dispatch, three per batch otherwise. Order and cut the leaves so most of them can run beside another. `plan_check.py shape` shows how many leaves each wave can run together. A part where most leaves would run alone → say so when presenting, with the edges or shared files that force it
- Each part opens with an `Ends with:` line. It states what is true on the branch after the part: the symbols, contracts, and behaviour the next part builds on. The next session starts from that line and the code, not from this session's memory

### Outline phases: detail one phase at a time

A multi-phase plan details only the next phase to execute. Every later phase is written as an **outline**: goal, scenarios served, scope, prerequisites, expected parts, and the questions to settle when detailing it. No tasks and no `path:line` pointers: they go stale before the phase starts, and the earlier phases' rulings and deviations change what the later ones should be.

An outline phase is detailed by a later planning request, after the phases it depends on merge, the user chooses to stack on its branch, or a lead plans it ahead during that phase's last part. That request runs **Detail the next phase** below.

Every phase file carries `**Depends on**: none` or `**Depends on**: 2, 4`: the earlier phases this one cannot start without. Only real edges count: it reads a symbol, table, screen, or measured result that phase produces. Phase order alone is not an edge. No line means every earlier phase. A lead may run two phases together only when neither depends on the other, so an invented edge costs parallelism and a missing one costs a broken merge. `references/template-multi-phase.md` shows the line.

### Wide refactor: expand → migrate → contract

A mechanical change whose blast radius crosses the whole repo (renaming a shared column, retyping a shared value, moving a package) has no vertical slice to split by. Sequence it instead:

1. **Expand**: add the new shape beside the old. No call site switches yet
2. **Migrate**: move call sites in batches small enough that the suite stays green between them. Batches touching disjoint files carry no `Blocked by` edge between them, so the executor can run them together
3. **Contract**: delete the old shape and any shim that carried it

Each stage is its own phase, or its own task chain inside one phase, and every batch boundary leaves the build green and mergeable. A behaviour change hiding inside a rename is two changes and gets planned as two: the mechanical migration, then the behaviour, each with its own `Done when`.

## Plan Documents

Every file in the plan directory, `requirements.md` and `progress.md` included, is a working artifact for the agent and the user, never a repo deliverable.

- **Never** `git add`, stage, or commit a plan file, at any point, not even alongside the code it drives
- Check the plan directory is ignored before writing into it. Not ignored → tell the user and ask how to exclude it (`.gitignore` entry vs local `.git/info/exclude`). Never edit git config or `.git/` without approval
- Nothing outside the plan directory mentions it: no plan filename, task ID (`Task 2.3`), phase number, requirement ID, or "see the plan" in code, comments, tests, config, commit messages, PR descriptions, or any existing doc. Never write a task that asks for such a reference
- The executor keeps working files in the plan directory: `briefs/`, `reports/`, and `scripts/`. They follow the same rules
- Anything the repo must keep long-term is its own task, in its own file, written to stand alone: API docs, README, and every `repo doc candidate` from requirements. A term goes to a `CONTEXT.md` entry and a hard-to-reverse decision to an ADR, both per the `domain-modeling` skill

## Task Format

Checkboxes the executor parses: `- [ ] Task 1: {name}` for a parent, an indented `- [ ] 1.1: {name}` for each leaf beneath it, and `[x]` once done. Parent tasks group. A leaf task is one writer dispatch.

Every leaf task carries six lines under Implementation Details, plus `Risk:`, `Contract:`, or `Blind test of:` when its row below says so:

```markdown
#### 2.3: Reject empty email
Serves: R2.S1, R2.S3
Files: modify `svc/user/create.go`; test `svc/user/create_test.go`
Blocked by: 2.1 (creates the validator this task calls)
Read first: `svc/user/update.go:41-58` (validation pattern); `internalerror/codes.go:12` (error code style)
Change: validate email before the repo call; empty or malformed → `internalerror.Invalid("invalid_email")`
Done when: `POST /users` with empty email → 400 `invalid_email`; `TestCreateUser_EmptyEmail` passes
```

| Line | Rule |
|---|---|
| `Serves` | Scenario IDs from `requirements.md`. Infrastructure with no scenario → `infra`. Neither → the task does not belong |
| `Files` | Exact paths, each marked modify / create / test. The writer touches nothing else |
| `Blocked by` | Leaf task IDs that must be `[x]` before this one starts, or `none`. Only real edges: this task reads a symbol another creates, or edits a file another edits. Ordering preference is not an edge. A phase's first task is usually `none` |
| `Read first` | `path:line` pointers to the pattern to follow and the contracts to honour. The writer reads the repo, not the plan. Pointers are the plan's job |
| `Change` | Prose with concrete identifiers, signatures, expected outputs. "Align X with Y" without the target state is not a task |
| `Done when` | 1–3 observations a reviewer can check: a named test passes, a request returns a code, a command prints a value. Activities ("add validation") are not done-criteria. A task that reads untrusted input names its refusal cases here: malformed, oversized, wrong type, and a hostile sender, each proven by a named test |
| `Risk` | Optional. The harm or limit this approach may not survive, when nobody has proven it: hostile input to a third-party engine, an unmeasured resource limit, a library doing something new here. The executor has a judge attack a short design note before any code. Routine work has no `Risk:` line |
| `Contract` | Optional. On a leaf that creates an interface two or more leaves consume: `Contract: <kind> - <its symbols and the path that defines them>`, the kind being `published interface`, `storage shape`, `seam`, or `internal`. Each consumer is blocked by it, and by no other consumer unless both edit one file |
| `Blind test of` | Optional. On a test leaf that spans several leaves and is written without sight of their code: `Blind test of: 2.3, 2.4`. It is blocked by its contracts only, sits in the part of the leaves it names, and shares no `Files` path with them. Its `Done when` is a run that fails for a stated reason, and its tests must pass before the part ends |

**Acceptance mapping.** Map every Acceptance criterion in `requirements.md` to the tasks that enforce it and to its phase evidence, in the plan's Acceptance table. A task is judged only on the criteria mapped to it. The Acceptance gates in the `clean-code` skill's Review Scoring reference apply to every task without mapping. A `Craft:` criterion maps like any other. A `Security:` criterion maps to its phase and no task: the Security review at ship judges it. Each `## Quality bar` matrix row is built by a task whose `Change` names the row, and that task's `Done when` names the observation that proves it (an event logged, a cue fired, a state on screen).

**Snippets** appear only when they encode a decision more precisely than prose (a type shape, a schema, a state table, an API contract), and they stay under ten lines. Never function bodies, test bodies, or boilerplate: the writer reads the real code and picks the shape that fits it, and plan code goes stale before it is read.

Details and examples: `references/task-structure-guide.md`.

### A parked task is re-grounded before dispatch

`Files` and `Read first` hold for the session that wrote them and the next one. A task parked for days, or handed to a queue, is dispatched only after its pointers are re-run against the current code, or after the task is rewritten behaviourally: what must become true, not which lines to touch. Line numbers move while the plan sits still.

## Workflow

1. **Read requirements**: goal, non-goals, every scenario, decisions, assumptions, and `## Not yet specified`. An unspecified area that would change what gets built goes back to the requirement skill, not into the plan
2. **Analyze the codebase**: locate the files, patterns, contracts, and test conventions each scenario touches. Unfamiliar area → a read-only `scout` brief. Record `path:line`, not contents
3. **Design**: decisions with alternatives and why, risks with mitigation, and non-goals by pointer to requirements. Architecture and approach, not line-by-line. A `published interface`, `storage shape`, or `seam` contract → run the design-it-twice procedure of the `codebase-design` skill as written, then record its pick in a Decisions row whose first cell names the contract's leaf ID, with the other three designs as alternatives and its deciding sentence as why. An `internal` contract is designed once
4. **Choose structure**: single or multi phase, one feature per phase. Multi phase → detail the first phase, outline the rest
5. **Define tasks**: one leaf task per implementable unit: contract tasks first, their consumers side by side, and a test spanning several leaves as a blind test of them (`references/task-structure-guide.md`). Each leaf writes the tests for its own change. Every scenario served by at least one task, and tested at one level: the lowest that goes red on its bug, by **One behaviour, one test** in `~/.agents/skills/clean-code/references/test-quality.md`. Over ten leaves → cut into parts. A live run, smoke, or soak check that later tasks or phases will repeat → a task that builds its driver script in the repo, sequenced before the tasks that run it. A one-off check's script goes in the plan directory's `scripts/`, named in the task's `Change`
6. **Write details**: the six lines per leaf task, pointers from step 2. `Blocked by` names only real edges, so independent leaves can be dispatched together
7. **Review completeness**: run `python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py lint .plans/{feature-name}` until it prints `clean`. It checks the checkbox format, the six lines, the `Contract:` and `Blind test of:` lines, `Blocked by` IDs and cycles, part caps and numbering, `Ends with:` lines, outline shape, and `Serves` IDs against `requirements.md`. Then run `python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py shape .plans/{feature-name}`: it prints each wave, the longest chain, and the widest wave of tasks with disjoint files. Then check by hand what it cannot: every scenario traced to a task or to an outline phase, every phase stands alone, every part ends green, nothing references the plan from outside
8. **Present and stop**: show the decisions table, the phase split with the reason for each boundary, the part split with each part's `Ends with:`, the `shape` output, a coverage matrix (one row per scenario and per `## Quality bar` row in `requirements.md` with the task IDs that serve it, or the outline phase that will, and for a scenario its one test level: unit, integration, or e2e. A row with neither is a gap, fixed before presenting), and every task whose `Done when` is not a test. A `longest chain holds all` warning is a serial plan: say so, with the edges that force it, so the user can judge whether they are real. Name the plan file paths so the user can open them. Ask for an explicit yes, then **end the turn**. Approved → say so and stop. Implementation starts only on a later request. Not approved → revise the disputed tasks and re-present

## Detail the next phase

Reached when the request names an outline phase or asks to plan the next phase.

1. **Gate**: `requirements.md` approved, and every phase in this phase's `**Depends on**` line shipped: all its boxes `[x]` and its PR merged, or the user chooses to stack this phase on its branch. No such line → every earlier phase. A lead's prompt with a `Plan ahead` block also passes: the phase before is in its last part, and the lead reconciles this plan after it ships. Any other needed phase still open → stop and name it
2. **Read what the earlier phases learned**: the outline, the scenarios its `Serves` names, and the `## Ruling`, `## Found`, `Deviation:`, and `Accepted as-is:` entries in `progress.md`. A ruling that moves the outline's scope → revise the scope and say so when presenting. A ruling that contradicts a requirement → the change protocol in the `implementation-plan-requirement` skill first
3. **Plan the phase**: Workflow steps 2–8 for this phase only. Rewrite the outline file in place as a full phase file, as `references/template-multi-phase.md` describes. Edit a later outline only when this phase's design moves its scope, prerequisites, or open questions
