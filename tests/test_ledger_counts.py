import importlib.util
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "home/dot_agents/skills/implementation-plan-creator/scripts/ledger_counts.py"


def load_ledger_counts():
    spec = importlib.util.spec_from_file_location("ledger_counts", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LEDGER_COUNTS = load_ledger_counts()


def counts(*ledgers):
    return LEDGER_COUNTS.ledger_counts(line for ledger in ledgers for line in ledger.splitlines())


def phase_counts(ledger, phase=1):
    return counts(ledger)[phase]


class ClosedAndReviewTest(unittest.TestCase):
    def test_closed_counts_each_task_once(self):
        ledger = """\
## 1/1.1 - done - abc1234
Score: 100/100. Decision: PASS. Deductions: none. Gates: passed
## 1/1.1 - surface - done - abc1234
## 1/1.2 - done - def5678
## 1/1.1 - done - fed4321
## 1/1.3 writer report
"""
        self.assertEqual(phase_counts(ledger).closed, 2)

    def test_first_review_reads_the_first_plain_decision(self):
        ledger = """\
## Decision - 1/1.1
Score: 100. Decision: PASS. Deductions: none
## 1/1.1 - done - aaa1111
## Decision - 1/1.2
Score: 94. Decision: FIX. Deductions: Standards S1 minor -3
## Decision - 1/1.2 fix round 1
Score: 100. Decision: PASS. Deductions: none
## 1/1.2 - done - bbb2222
## Decision - 1/1.3
Score: 90. Decision: FIX. Deductions: Spec F1 minor -3
## Decision - 1/1.3
Score: 100. Decision: PASS. Deductions: none
## 1/1.3 - done - ccc3333
## Decision - 1/1.1 part check
Score: 90. Decision: FIX. Deductions: Spec F2 minor -3
## 1/1.4 - done - ddd4444
## Decision - 1/1.5
Score: 100. Decision: PASS. Deductions: none
"""
        result = phase_counts(ledger)
        self.assertEqual(result.closed, 4)
        self.assertEqual(result.first_passed, 1)

    def test_fix_rounds_count_fix_round_decisions(self):
        ledger = """\
## Decision - 1/1.1
Score: 94. Decision: FIX. Deductions: Standards S1 minor -3
## 1/1.1 writer report fix round 1
## Decision - 1/1.1 fix round 1
Score: 94. Decision: FIX. Deductions: Standards S2 minor -3
## Decision - 1/1.1 fix round 2
Score: 100. Decision: PASS. Deductions: none
## Decision - 1/1.2 part check fix round 1
Score: 100. Decision: PASS. Deductions: none
## Decision - 1/1.2 plan amended
## 1/1.1 - done - abc1234
"""
        self.assertEqual(phase_counts(ledger).fix_rounds, 3)


class ShipFindingsTest(unittest.TestCase):
    def test_ship_findings_count_ids_with_a_level(self):
        cases = {
            "one finding per line": (
                "Findings: F1 Blocker (R1.S5 own commit) `src/app.py:26` - a shared index -> commit by path\n"
                "Findings: F2 Minor (rules agree) `src/app.py:51` - fires early -> name the trigger",
                2,
            ),
            "several on one line": (
                "Findings: B1, blocker, R6.S3, `src/app.py:23` with `src/lib.py:116`, stubs live elsewhere -> subtract them; "
                "M1, minor, `src/lib.py:16` vs the caps, lines not exempt -> say so",
                2,
            ),
            "hyphenated ID": ("Findings: SR-1 Blocker `src/app.py:9` - unchecked input -> validate it", 1),
            "none": ("Findings: none", 0),
            "none new with carried findings": ("Findings: none new; carried 1/2.1 S1 minor and S2 nit at their accepted levels", 0),
        }
        for name, (findings, expected) in cases.items():
            with self.subTest(name):
                ledger = f"## Ship review - phase 1\nVERDICT: NOT READY\n{findings}\nUnverified: none\n"
                result = phase_counts(ledger)
                self.assertEqual(result.ship_reviews, 1)
                self.assertEqual(result.ship_findings, expected)

    def test_a_long_findings_line_counts_in_bounded_time(self):
        long_findings = ("F1 minor " * 111_112)[:1_000_000]
        ledger = f"## Ship review - phase 1\nFindings: {long_findings}\n"
        started = time.monotonic()
        result = phase_counts(ledger)
        elapsed = time.monotonic() - started
        self.assertEqual(result.ship_findings, 1)
        self.assertLess(elapsed, 2.0)


class OpenFindingsAndCleanupsTest(unittest.TestCase):
    def test_left_open_counts_accepted_left_open_pending_and_no_cleanup_left(self):
        ledger = """\
## 1/1.1 - done - abc1234
Score: 97/100. Decision: PASS. Deductions: Spec F1 minor -3. Gates: passed
Accepted as-is: F1, minor, limited impact
Queued: part 1.1 - 1/1.1 S2 nit - src/app.py:4 - rename the flag
Queued: part 1.2 - 1/1.1 S3 minor - src/app.py:8 - name the limit
## Decision - phase 1 ship
Score: N/A. Decision: BLOCKED. Deductions: Ship B1 blocker
Accepted as-is: Ship M1, minor, costs a send-back; Tester F2, nit; Craft F1 and F2 carry no criterion
## Cleanup - part 1.1 - done - def5678
Resolved: 1/1.1 S2
Declined: 1/1.2 S1 - needs a new file
Left open: 1/1.2 N1, 1/1.2 N2
## Found - cleanup - 1/1.2 S4 minor - src/lib.py:3 - outside the source task's Files, not sent
## Found - cleanup - ship 1 R1 nit - src/lib.py:7 - no cleanup left
## Found - craft (#1 polish) - spacing uneven - src/view.py:2
"""
        self.assertEqual(phase_counts(ledger).left_open, 7)

    def test_cleanups_and_send_backs_count_per_key(self):
        ledger = """\
## Cleanup - part 1.1 - writer report
## Cleanup review - part 1.1
## Cleanup - part 1.1 - send-back
## Cleanup review - part 1.1 - send-back
## Cleanup - part 1.1 - done - abc1234
Left open: none
## Cleanup - ship 1 - done - none
Left open: none
"""
        result = phase_counts(ledger)
        self.assertEqual((result.cleanup_keys, result.most_cleanups, result.most_send_backs), (2, 1, 1))
        self.assertEqual(result.left_open, 0)

    def test_entries_count_toward_the_phase_they_name(self):
        main_ledger = """\
## 1/1.1 - done - abc1234
## Ship review - phase 2
Findings: F1 minor `src/app.py:3` - a stale name -> rename it
## 2/2.1 - done - def5678
Queued: ship 2 - ship 2 F1 minor - src/app.py:3 - rename it
## 1/1.2 - done - fed8765
"""
        lane_ledger = """\
## Decision - 2/2.2
Score: 100. Decision: PASS. Deductions: none
## 2/2.2 - done - aaa1111
"""
        result = counts(main_ledger, lane_ledger)
        self.assertEqual(sorted(result), [1, 2])
        self.assertEqual(result[1], LEDGER_COUNTS.LedgerCounts(2, 0, 0, 0, 0, 0, 0, 0, 0))
        self.assertEqual(result[2], LEDGER_COUNTS.LedgerCounts(2, 1, 0, 1, 1, 1, 0, 0, 0))

    def test_quoted_lines_are_never_read(self):
        ledger = """\
## 1/1.2 - done - abc1234
> ## 1/1.1 - done - abc1234
> Queued: part 1.1 - 1/1.2 S1 minor - src/app.py:1 - rename it
> Accepted as-is: F1, minor, limited impact
"""
        self.assertEqual(phase_counts(ledger), LEDGER_COUNTS.LedgerCounts(1, 0, 0, 0, 0, 0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
