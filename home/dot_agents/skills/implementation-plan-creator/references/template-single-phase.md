# {Feature Name}

Requirements: `requirements.md` (same directory). Progress: `progress.md` (written by the executor).

## Design

### Decisions

| Decision | Chosen | Alternatives | Why |
|---|---|---|---|
| {…} | {…} | {…} | {…} |

### Risks

- {Risk} → {mitigation}

### Non-goals

See `requirements.md` → Non-goals. {Design-level exclusions only.}

### Open questions

{Empty, or only what can be answered during implementation without changing scope, approach, or tasks.}

## Acceptance

| Mandatory criterion | Enforced by task | Phase evidence |
|---|---|---|
| {verbatim requirements Acceptance criterion} | {task IDs, or `phase` for a `Security:` line} | {test or observed behaviour} |

Required verification: {repo commands}

## Tasks

{Ten leaf tasks or fewer: delete the part headings and `Ends with:` lines. More: a `### Part 1.{k}: {name}` heading with its `Ends with:` line above each group of at most ten, in as many parts as the work needs. The two parts below show that form only.}

### Part 1.1: {Part Name}
Ends with: {what is true on the branch after this part: symbols, contracts, behaviour the next part relies on}

- [ ] Task 1: {Task Name}
  - [ ] 1.1: {Subtask}
  - [ ] 1.2: {Subtask}

### Part 1.2: {Part Name}
Ends with: {…. The plan is mergeable}

- [ ] Task 2: {Task Name}
  - [ ] 2.1: {Blind test of 2.2 and 2.3}
  - [ ] 2.2: {Subtask}
  - [ ] 2.3: {Subtask}

## Implementation Details

### Task 1: {Task Name}

#### 1.1: {Subtask}
Serves: R1.S1
Files: modify `{path}`; test `{path}`
Blocked by: none
Contract: {published interface | storage shape | seam | internal} - {its symbols and the path that defines them}. {Only when two or more leaves consume what this leaf creates: delete the line otherwise}
Read first: `{path:line}` ({what to copy from it}); `{path:line}` ({contract to honour})
Change: {concrete identifiers, signatures, expected outputs}. {With a blind test against it: callable stubs that fail at call time, each in its consumer's file, listed in `Files`.} Tests for each scenario served, at its one level, added to the existing test file when one covers this code
Done when: {observable check}; `{test name}` passes

#### 1.2: {Subtask}
Serves: {…}
Files: {…}
Blocked by: 1.1
Read first: {…}
Change: {…}
Done when: {…}

### Task 2: {Task Name}

#### 2.1: {Blind test}
Serves: R1.S1, R1.S2
Files: create `{test path}`
Blocked by: 1.1
Blind test of: 2.2, 2.3
Read first: `{contract path:line outside its tasks' Files}` (the interface under test); `{existing integration test path:line}` (fixture and setup style)
Change: one test per scenario served, through the real entry point, asserting real values
Done when: `{test command}` fails, each test on a contract stub, none on an import, syntax, or fixture error; every scenario in Serves has a test

#### 2.2: {Subtask}
Serves: {…}
Files: {…}
Blocked by: 1.1
Read first: {…}
Change: {…}
Done when: {…}

#### 2.3: {Subtask}
Serves: {…}
Files: {…}
Blocked by: 1.1
Read first: {…}
Change: {…}
Done when: {…}

## Phase Verification

Run by the ship reviewer, not the coordinator:

- Full test, lint, build commands from the repo: `{cmd}`, `{cmd}`, `{cmd}`
- Every scenario in `requirements.md` traced to a test or an observed behaviour
- {Manual or UI check, if any: what to open, what to see}
