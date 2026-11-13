"""List tests whose covered lines repeat another test's, from a coverage.py JSON report with per-test contexts.

Usage: coverage_subsets.py COVERAGE_JSON [--tests COLLECTED]

COVERAGE_JSON comes from `coverage json --show-contexts` after a pytest-cov run with `--cov-context=test`.
COLLECTED is `pytest --collect-only -q` output. With it, tests that ran no measured line are listed too.
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

RUN_PHASE = "run"

Line = tuple[str, int]


def footprints(report: dict) -> dict[str, frozenset[Line]]:
    lines_by_test: dict[str, set[Line]] = defaultdict(set)
    for path, data in report.get("files", {}).items():
        for line, contexts in data.get("contexts", {}).items():
            for context in contexts:
                test, _, phase = context.rpartition("|")
                if test and phase == RUN_PHASE:
                    lines_by_test[test].add((path, int(line)))
    return {test: frozenset(lines) for test, lines in lines_by_test.items()}


def has_contexts(report: dict) -> bool:
    return any(data.get("contexts") for data in report.get("files", {}).values())


def group_identical(prints: dict[str, frozenset[Line]]) -> list[tuple[frozenset[Line], list[str]]]:
    tests_by_print: dict[frozenset[Line], list[str]] = defaultdict(list)
    for test, lines in prints.items():
        tests_by_print[lines].append(test)
    return sorted(((lines, sorted(tests)) for lines, tests in tests_by_print.items()), key=lambda group: group[1][0])


def smallest_superset(lines: frozenset[Line], groups: list[tuple[frozenset[Line], list[str]]],
                      groups_by_line: dict[Line, set[int]], own: int) -> int | None:
    holders = sorted((groups_by_line[line] for line in lines), key=len)
    candidates = set(holders[0]).intersection(*holders[1:]) - {own}
    if not candidates:
        return None
    return min(candidates, key=lambda index: (len(groups[index][0]), groups[index][1][0]))


def report_lines(prints: dict[str, frozenset[Line]], collected: list[str]) -> list[str]:
    groups = group_identical(prints)
    groups_by_line: dict[Line, set[int]] = defaultdict(set)
    for index, (lines, _) in enumerate(groups):
        for line in lines:
            groups_by_line[line].add(index)

    out = []
    for lines, tests in groups:
        if len(tests) > 1:
            out.append(f"same lines ({len(lines)}): {' | '.join(tests)}")
    for index, (lines, tests) in enumerate(groups):
        superset = smallest_superset(lines, groups, groups_by_line, index)
        if superset is not None:
            wider_lines, wider_tests = groups[superset]
            out.append(f"inside ({len(lines)} of {len(wider_lines)}): {' | '.join(tests)} <= {wider_tests[0]}")
    for test in collected:
        if test not in prints:
            out.append(f"no lines: {test}")
    return out


def collected_tests(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if "::" in line]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("coverage_json", type=Path)
    parser.add_argument("--tests", type=Path, help="pytest --collect-only -q output")
    args = parser.parse_args(argv)

    report = json.loads(args.coverage_json.read_text())
    if not has_contexts(report):
        print("no per-test contexts: run pytest with --cov-context=test and export with "
              "coverage json --show-contexts", file=sys.stderr)
        return 2
    collected = collected_tests(args.tests.read_text()) if args.tests else []
    prints = footprints(report)
    lines = report_lines(prints, collected)
    print("\n".join(lines) if lines else "no overlap")
    print(f"tests with lines: {len(prints)}, findings: {len(lines)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
