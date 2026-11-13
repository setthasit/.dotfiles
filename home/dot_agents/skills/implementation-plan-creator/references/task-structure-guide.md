# Task Structure Guide

## Atomic Leaf Tasks

**Good:**
```markdown
- [ ] 1.1: Add status field to User model
- [ ] 1.2: Add validation for status transitions
```

**Bad:**
```markdown
- [ ] 1.1: Implement user status feature  ← too broad
- [ ] 1.2: Add fields and validation      ← two concerns
- [ ] 1.3: Write tests for 1.2             ← a test leaf for one leaf's change
```

## The Six Lines

Detail beyond the rule table in `SKILL.md`.

### Files

Exact paths, each marked `modify`, `create`, or `test`. The writer touches nothing outside this line, so a path left off is a task the writer must stop and report instead of finishing. This line is also the executor's parallelism test: two tasks sharing a path can never run together.

So keep shared paths out of `Files`. Updates to `README.md`, `AGENTS.md`, or a skill file go in one docs task at the end of the part, not in each task. A task that saves evidence (renders, screenshots, logs) saves it in its own folder, `<evidence dir>/<task id>/`.

### Blocked by

Leaf task IDs that must be `[x]` before this task starts, or `none`. The executor dispatches unblocked leaves with disjoint `Files` together, so an invented edge costs parallelism and a missing one costs a broken build.

An edge exists when this task calls, extends, or imports a symbol another task creates, or when both tasks edit the same file. Nothing else is an edge: not "feels tidier after", not same layer, not same scenario, not adjacent numbering.

A phase's first task is usually `none`. A blind test is blocked by its contracts only, never by the leaves it tests: `## Blind Tests`.

### Change

Prose with exact identifiers, parameters, and expected outputs.

**Good:** "return `ErrNotFound` when `repo.Get` returns `sql.ErrNoRows`; wrap other errors with `internalerror.Internal`"
**Bad:** "handle errors appropriately"

### Done when

One to three observations, each checkable by a reviewer who did not write the code:

| Activity (not done-criteria) | Observation (done-criteria) |
|---|---|
| Add validation | `POST /users` with empty email → 400 `invalid_email` |
| Write tests | `TestCreateUser_EmptyEmail` passes |
| Write acceptance tests | `pytest tests/test_export_acceptance.py` fails, each test on the stub's `NotImplementedError`, none on an import, syntax, or fixture error |
| Wire the endpoint | `curl localhost:8080/health` → `{"status":"ok"}` |
| Improve performance | `BenchmarkExport` under 200 ms for 10k rows |

The writer stops when every line holds. A resource limit names its workload and measurement, never a vague efficiency demand.

A task that reads untrusted input (a network message, a save or mod file, an upload, a request) lists its refusal cases, so the writer builds them up front instead of in a fix round:

| Activity (not done-criteria) | Observation (done-criteria) |
|---|---|
| Validate the snapshot | `test_snapshot_refuses_malformed`, `_oversized`, `_wrong_type`, and `_hostile_host` pass, each leaving the session in the menu with a reason |

### Risk

Optional seventh line, for an approach nobody has proven. Name the harm or limit, so a judge can try to reach it before code exists:

```markdown
Risk: a small hostile SVG may exhaust Chromium's memory while rendering, and no limit has been measured
```

Most tasks have none. A task that reads untrusted input through a parser the repo already trusts needs refusal cases in `Done when`, not a `Risk:` line.

## Snippets

Allowed only when prose is less precise than the shape itself, under ten lines:

```typescript
type UserStatus = 'active' | 'suspended' | 'deleted';
```

```
active    → suspended, deleted
suspended → active, deleted
deleted   → (terminal)
```

Not allowed: function bodies, test bodies, boilerplate, "similar to task N". The writer reads `Read first` and the real repo.

## Tests Live With the Change

A leaf writes the unit tests for its own change: its `Files` line lists the test path, and its `Done when` names the tests. A separate test leaf costs the executor a full writer and review cycle for code another writer already understood.

```markdown
- [ ] Task 2: Core Logic
  - [ ] 2.1: Define the status transition interface   ← contract
  - [ ] 2.2: Blind test of status changes through the API
  - [ ] 2.3: Implement status transitions             ← unit tests included
  - [ ] 2.4: Add validation rules                     ← unit tests included
```

- A test file already covers the code the leaf changes → `Files` names that file as `test`, so the leaf adds its cases there. A new test file only for code no test file covers
- Two leaves that add cases to one test file take a `Blocked by` edge, like any shared path
- A scenario a blind test proves gets no unit test repeating its assertion. The leaves' unit tests cover only the branches the blind test does not reach

A separate test leaf only for:

- an integration or end-to-end test spanning several leaves. It is a blind test of them: `## Blind Tests`
- test infrastructure: a harness, fixtures, or a fake that later leaves use. It is sequenced before them

## Contract Tasks

A contract task creates the types, interfaces, schema, or signatures that two or more leaves consume. It carries one optional line, its kind, then its symbols and the path that defines them:

```markdown
Contract: seam - `ExportSink` and `exportRows(filter)` in `src/export/port.ts`
```

- The kind is `published interface`, `storage shape`, `seam`, or `internal`. It decides the design: the first three get the four-way design of `SKILL.md` step 3, and `internal` is designed once
- Each consumer is blocked by the contract alone. Add an edge between two consumers only when both edit one file, or one calls a symbol only the other creates
- A blind test runs against the contract → the contract ships callable stubs that fail at call time, each in the file owned by the consumer that implements it, and its `Files` lists each of those files. The blind test then fails on behaviour, never on an import

## Blind Tests

A test spanning several leaves is a blind test of them, written without sight of their code. It names them in one optional line, such as `Blind test of: 2.3, 2.4`, and its `Blocked by` names its contracts only.

- Number it right after its contract, or first in its part when the contract sits in an earlier part, so the fill starts it before the leaves it names
- It sits in the same part as every leaf it names, and shares no `Files` path with them
- Its `Read first` names no path its tasks' `Files` hold, a contract stub file included: its writer reads the contract's symbols from the plan
- `Done when` is a run that fails for a stated reason, each test on a contract stub: the `Write acceptance tests` row above. Its tests must pass before the part ends

## Task Ordering

Contract tasks first, each blind test before the leaves it names (`## Blind Tests` says where), and a contract's consumers side by side. Inside a wave, number a callee before its caller, so the fill takes it first. That is plan order only, never a `Blocked by` edge: with the contract's types and stubs in place, a caller codes against the callee's interface, not its body.

## Edge Cases, Generated Code, Repo Docs

Explicit tasks, not afterthoughts:

```markdown
- [ ] Task 5: Edge Cases
  - [ ] 5.1: Handle network timeout
  - [ ] 5.2: Reject oversized upload

- [ ] Task 6: Generated Code
  - [ ] 6.1: Regenerate mocks

- [ ] Task 7: Repo Documentation
  - [ ] 7.1: ADR for cookie-based theme storage
  - [ ] 7.2: `CONTEXT.md` entry for "theme scope"
```

Generated-code tasks name the command in `Change` (`make gen.mock`, `npm run generate`, `dotnet ef migrations add`). Repo-doc tasks come from `repo doc candidate` marks in `requirements.md`, name their target file per the `domain-modeling` skill, and are written to stand alone.
