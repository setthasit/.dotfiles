# Express Plan Template

Copy into `.plans/<feature>/plan.md`. One phase, at most 10 leaves, no parts. Delete `## Decisions` when no real choice was made. A move lists both paths in `Files`: `delete` the old one, `create` the new one.

```markdown
# {Feature Name}

Requirements: `requirements.md` (same directory). Progress: `progress.md`.

## Decisions

| Decision | Chosen | Alternatives | Why |
|---|---|---|---|
| {only choices with a real alternative} | {…} | {…} | {…} |

## Tasks

- [ ] Task 1: {Group name}
  - [ ] 1.1: {Leaf name}
  - [ ] 1.2: {Leaf name}
- [ ] Task 2: {Group name}
  - [ ] 2.1: {Leaf name}

## Implementation Details

### Task 1: {Group name}

#### 1.1: {Leaf name}
Writer: task
Serves: R1.S1, R1.S2
Files: create `{path}`; test `{path}`
Blocked by: none
Read first: `{path:line}` ({pattern to follow}); `{path:line}` ({contract to honour})
Change: {concrete identifiers, signatures, expected outputs. A symbol other leaves call: its exact signature}. Must not break: {callers, public API, data shape, or none}
Done when: {observable check}; `{test name}` passes

#### 1.2: {Leaf name}
Writer: task-light
Serves: R1.S3
Files: modify `{path}`; test `{path}`
Blocked by: 1.1 (calls the symbol 1.1 creates)
Read first: {…}
Change: {…}
Done when: {…}

### Task 2: {Group name}

#### 2.1: {Leaf name}
Writer: uxui-designer
Serves: R2.S1
Files: {…}
Blocked by: none
Read first: {…}
Change: {…}. States: loading, empty, error, as the scenarios state
Done when: {…}
```
