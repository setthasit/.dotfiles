# Test Quality

Bar: a test defends an observable contract and fails on a plausible bug. Below are the shapes that pass review and never go red.

## The tautological test

The expected value is computed with the expression under test, so a bug in that expression is copied into the assertion.

```ts
// Tautology: mirrors the reduce in cartTotal. Green for every implementation
const expected = items.reduce((s, i) => s + i.price * i.qty, 0);
expect(cartTotal(items)).toBe(expected);
```

```ts
// Real: literal worked out by hand. A wrong reduce turns it red
expect(cartTotal([{ price: 250, qty: 2 }, { price: 99, qty: 1 }])).toBe(599);
```

Same disease, other spellings: rebuilding the expected string from the same template, `expect(x).toBe(x)`, and snapshotting output of the path under test then re-blessing the snapshot when it changes.

## The implementation-coupled test

Asserts how the unit works, so a correct refactor goes red and a behaviour change can stay green.

```ts
// Coupled: an internal call, and state read around the interface
expect(repo.save).toHaveBeenCalledTimes(1);
expect((service as any).cache.size).toBe(1);
```

```ts
// Observable: what any caller can see through the same interface
await service.register("a@b.c");
expect(await service.find("a@b.c")).toMatchObject({ status: "active" });
```

Assert return values, thrown errors, and state readable through the public interface. A call count is worth asserting only when the count *is* the contract: idempotency, charge-exactly-once, cache prevents the second network call.

## Mocking

| Dependency | Rule |
|---|---|
| Third-party API, network, clock, randomness, filesystem outside a temp dir | Mock or inject a fake. This is the system boundary |
| Your own modules | Never. Needing to means the module was cut at the wrong place: the `codebase-design` skill |
| Anything with a real in-process stand-in | Use the real thing: in-memory store, embedded SQLite, `tmpdir`, local test server |

A real stand-in fails when your usage is wrong. A mock agrees with you.

### Mock shape

One object per collaborator endpoint, returning a canned response:

```ts
const gateway   = { charge: async () => ({ id: "ch_1", status: "succeeded" }) };
const declining = { charge: async () => ({ id: "ch_2", status: "failed" }) };
```

Not one generic mock branching on its arguments:

```ts
const gateway = { charge: async (r) => (r.amount > 1000 ? { status: "failed" } : { status: "succeeded" }) };
```

A mock with an `if` in it is a second implementation of the collaborator, and nobody tests it.

## Agree the seam before the first test

Name the public boundary the test drives (HTTP handler, exported function, CLI invocation) before writing it. Not obvious → ask the user, naming the boundary you would pick and why. A test written at the wrong seam is deleted and rewritten, never patched into place.

**Replace, don't layer.** A test moves up to a wider interface → delete the narrower tests it now subsumes. Two levels covering one behaviour means two rewrites for every change, and one of them will be skipped. An old test covers a case the wider tests miss → port the case up, then delete the old test. Never keep it "for coverage".

## One behaviour, one test

Before adding a test, search the test files for the function, route, or error it would exercise. A test of that behaviour exists → add a case to it. A new test function only for behaviour no test reaches.

| Shape | Do |
|---|---|
| Tests that share arrange, act, and assert, differing only in data | One parametrized test: `pytest.mark.parametrize`, `test.each`, a Go table |
| Inputs the code handles on one branch | One case per branch the code takes, plus each boundary. Never every enum value, status code, or locale one branch handles alike |
| One rule tested at unit, integration, and e2e level | Only the lowest level that goes red on a plausible bug. An integration test proves a route's wiring, not every rule behind it. An e2e test proves a user journey, not a validation rule |
| One deny check repeated across routes (unknown id → 404, other tenant → 403) | One parametrized test, one case per route, not one test per route file |
| Behaviour a library owns: a model field default, a schema validator, a constant, a getter | No test. Test only the decision your code makes with it |

Parametrizing cuts code, not runtime: every case still runs. Runtime falls only when a case is deleted or each case gets cheaper.

## Fast and parallel-safe

Every test must pass in parallel workers and in random order.

| Cost or hazard | Rule |
|---|---|
| Waiting: `sleep`, a fixed-delay poll, a real timeout | A fake clock (`time-machine`, `freezegun`, `jest.useFakeTimers`, an injected clock), or await the event itself. A poll loop only with a deadline |
| Setup per test: an app, a schema, a browser, a large fixture | The widest fixture scope that holds no state a test mutates: session or module for read-only setup, a per-test reset (transaction rollback, truncate, fresh temp dir) for mutable state |
| A real network call, browser, or subprocess | A fake at the boundary, by **Mocking**. The real thing in one integration test per adapter, under the repo's slow marker when it has one |
| Process state: a module global, a singleton cache, an env var | The runner's restore mechanism (`monkeypatch`, `t.Setenv`, `vi.stubEnv`), or a reset in teardown |
| A fixed port, file path, row id, or unique key | Port 0, the runner's temp dir (`tmp_path`, `t.TempDir()`), generated ids. A per-worker database when the repo has one (`worker_id` under pytest-xdist) |
| A test that reads what another test wrote | Each test builds its own state. A random-order run passes: `pytest -p randomly`, `go test -shuffle=on`, `jest --randomize` |
| Go `t.Parallel()` | Run under `-race`. Goroutines share memory. pytest-xdist workers are processes, so their hazards are the rows above |

A unit test runs in milliseconds. Setup slower than the call (pytest `--durations` lists the two phases apart) means the fixture scope is wrong.

## Fails-before-fix

A regression test never observed red proves nothing.

1. Write the test from the reported symptom.
2. Run it against the unfixed code. It MUST fail, and the failure must name the real symptom, not a setup error.
3. Fix. Re-run. Green.

It cannot be run red (needs the fix to compile, or a fixture hides the bug) → the test is at the wrong seam. Move it to a seam where it goes red. No seam reaches the bug → report the missing seam as a design finding and state what stays unverified. A test never seen red is never presented as the regression proof.
