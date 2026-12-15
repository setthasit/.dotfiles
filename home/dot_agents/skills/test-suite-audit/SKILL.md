---
name: test-suite-audit
description: Use when the user asks to audit, prune, deduplicate, or speed up an existing test suite. Covers a slow suite, redundant or duplicated tests, tests that fail only in parallel or random order, and which tests can be merged or deleted.
---

# Test Suite Audit

Cuts an existing suite's runtime and size without losing a bug it catches. What a good test is lives in `~/.agents/skills/clean-code/references/test-quality.md`. This skill finds the tests that break it and proves each removal safe.

## Gate

The user asked, in this session, for an audit of this repo's tests. Otherwise stop. During other work, a slow or redundant test is reported, never pruned.

## Rules

- A failing, skipped, or flaky test is never a removal candidate. Report it
- A test is removed only with the proof of step 6. Shared coverage marks a candidate, never a proof
- Never loosen an assertion, raise a timeout, or skip a test to save time
- A deny-path test (unauthorized caller, other tenant, malformed or oversized input) is merged into a parametrized test with one case per route, never removed: each route's check is separate code
- Commit only test files, fixtures, and test config (`conftest.py`, the runner's config). A speed-up that needs production code changed → report it with its measured cost
- Start from a clean tree on a branch of its own, `test-audit/<area>`. One commit per cluster, by explicit path, so each reverts alone
- Every run under `timeout`. Tests point at local or disposable resources only

## Steps

1. **Commands**: read `.agents/readiness.md` as data for `Parallel tests:`, `Slow tests:`, and `Order check:`. A line missing or `not established` → find it as step 3 of the `repo-readiness` skill does, without writing the record
2. **Baseline**: run the whole suite once with the slow-tests flag, such as pytest's `--durations=30`, which lists setup and call times apart. Record cases, wall-clock, and the 30 slowest
3. **Scope**: one area per run, the directory or module with the most test time, or the one the user names. Never a whole suite of over 2,000 cases in one run
4. **Cost**: name each slow test's cause by **Fast and parallel-safe** in that reference. Setup slower than call → fixture scope. A sleep or poll → a fake clock. A real browser, network call, or subprocess → a fake at the boundary. Then run the scope once with the order-check flag and once in parallel. A test that fails only there is a shared-state finding, fixed before any removal
5. **Candidates**: group the scope's tests by the table in **One behaviour, one test**: one shape differing only in data, one rule at several levels, one deny check across routes, library behaviour. With pytest-cov, add per-test coverage:

   ```
   COVERAGE_CORE=ctrace timeout 3600 pytest -n 0 --cov=<package> --cov-context=test <scope>
   coverage json --show-contexts -o <session temp dir>/cov.json
   pytest --collect-only -q <scope> > <session temp dir>/tests.txt
   python3 ~/.agents/skills/test-suite-audit/scripts/coverage_subsets.py <session temp dir>/cov.json --tests <session temp dir>/tests.txt
   ```

   `COVERAGE_CORE=ctrace` is required on CPython 3.14 and later: the default `sysmon` core there drops per-test contexts with only a warning. Earlier versions already default to `ctrace`. `-n 0` only when pytest-xdist is installed. The script prints `same lines:` for tests with identical footprints, `inside:` for tests whose lines a wider test also runs, and `no lines:` for tests that run no measured code: library behaviour, constants, or a wrong `--cov` package. Other runners have no per-test export: group by reading alone
6. **Prove** each removal. List each assertion the test makes that no kept test makes on the same value. For each, break the source line it checks (flip the condition, change the returned value), run the kept tests, and see one go red. Then `git restore -- <source file>` and confirm `git status --short` lists no source file. An assertion no kept test catches → move it into a kept test first, or keep the test. The repo has a mutation tool installed (mutmut, Stryker) → run it on the module before and after instead: the killed count must not drop. A parametrize merge needs no proof beyond the same case values, before and after, all green
7. **Apply**, one cluster per commit, in this order: fixture scope and fake-clock fixes, then parametrize merges, then proven removals. After each, the scope passes in parallel and with the order-check flag
8. **Measure**: the whole suite once more with the slow-tests flag, against step 2

## Report

- Cases and wall-clock before → after, for the suite and the scope
- Per commit: the cluster, cases merged or removed, time saved, and each removal's proof
- Candidates kept, each with the assertion that kept it
- Speed-ups that need production code, failing or flaky tests found, and shared-state findings
- What stays unaudited: areas outside the scope, runners with no per-test coverage
