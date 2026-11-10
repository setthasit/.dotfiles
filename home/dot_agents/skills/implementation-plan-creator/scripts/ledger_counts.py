"""Count a plan run's closed tasks, review outcomes, and open findings from its progress ledger."""

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

DASH = r"\s+[—–-]\s+"
QUOTE_MARK = ">"
HEADING_MARK = "## "
NONE_TEXT = "none"
NO_CLEANUP_LEFT_END = "no cleanup left"

TASK_DONE = re.compile(rf"^## (\d+)/(\d+\.\d+){DASH}done{DASH}")
TASK_DECISION = re.compile(rf"^## Decision{DASH}(\d+)/(\d+\.\d+)(.*)$")
FIX_ROUND_END = re.compile(r"\bfix round \d+$")
PASS_DECISION = re.compile(r"\bDecision: PASS\b")
SHIP_REVIEW = re.compile(rf"^## Ship review{DASH}phase (\d+)\b")
ACCEPTING_ENTRY = re.compile(rf"^## (?:(\d+)/|Decision{DASH}(\d+)/|Decision{DASH}phase (\d+) ship\b|Decision{DASH}ship (\d+)\b)")
CLEANUP_ENTRY = re.compile(rf"^## Cleanup{DASH}(part \d+\.\d+|ship \d+){DASH}(done|send-back)\b")
CLEANUP_DONE = "done"
QUEUED = re.compile(rf"^Queued: (part \d+\.\d+|ship \d+){DASH}")
NO_CLEANUP_LEFT_SOURCE = re.compile(rf"^## Found{DASH}cleanup{DASH}(?:(\d+)/|cleanup part (\d+)\.|ship (\d+)\b)")
FINDING_WITH_LEVEL = re.compile(r"\b([A-Z]{1,3}-?\d+),?\s+(?i:blocker|material|major|minor|nit)\b")
KEY_PHASE = re.compile(r"\d+")

FINDINGS_FIELD = "Findings:"
ACCEPTED_FIELD = "Accepted as-is:"
LEFT_OPEN_FIELD = "Left open:"


@dataclass(frozen=True)
class LedgerCounts:
    closed: int
    first_passed: int
    fix_rounds: int
    ship_reviews: int
    ship_findings: int
    left_open: int
    cleanup_keys: int
    most_cleanups: int
    most_send_backs: int


@dataclass
class _PhaseTally:
    closed: set = field(default_factory=set)
    fix_rounds: int = 0
    ship_reviews: int = 0
    ship_findings: int = 0
    left_open: int = 0
    cleanups: Counter = field(default_factory=Counter)
    send_backs: Counter = field(default_factory=Counter)


def ledger_counts(lines: Iterable[str]) -> dict[int, LedgerCounts]:
    reader = _LedgerReader()
    for heading, body in _entries(lines):
        reader.read_entry(heading, body)
    reader.read_pending_queue()
    return reader.counts()


def _entries(lines):
    heading, body = "", []
    for raw_line in lines:
        line = raw_line.rstrip()
        if line.startswith(QUOTE_MARK):
            continue
        if line.startswith(HEADING_MARK):
            yield heading, body
            heading, body = line, []
        else:
            body.append(line)
    yield heading, body


def _field_values(body, name):
    return [line[len(name):].strip() for line in body if line.startswith(name)]


def _distinct_findings(text):
    return set(FINDING_WITH_LEVEL.findall(text))


def _matched_phase(match):
    return int(next(group for group in match.groups() if group is not None))


def _key_phase(key):
    return int(KEY_PHASE.search(key)[0])


class _LedgerReader:
    def __init__(self):
        self.tallies = {}
        self.first_decision_passed = {}
        self.queued_keys = []
        self.done_keys = set()

    def tally(self, phase):
        return self.tallies.setdefault(phase, _PhaseTally())

    def read_entry(self, heading, body):
        self.queued_keys.extend(match[1] for line in body if (match := QUEUED.match(line)))
        if match := TASK_DONE.match(heading):
            self.tally(int(match[1])).closed.add(match[2])
        elif match := TASK_DECISION.match(heading):
            self.read_task_decision(int(match[1]), match[2], match[3].strip(), body)
        elif match := SHIP_REVIEW.match(heading):
            self.read_ship_review(int(match[1]), body)
        elif match := CLEANUP_ENTRY.match(heading):
            self.read_cleanup(match[1], match[2], body)
        elif match := NO_CLEANUP_LEFT_SOURCE.match(heading):
            if heading.endswith(NO_CLEANUP_LEFT_END):
                self.tally(_matched_phase(match)).left_open += 1
        if match := ACCEPTING_ENTRY.match(heading):
            self.read_accepted(_matched_phase(match), body)

    def read_task_decision(self, phase, task_id, suffix, body):
        if suffix == "":
            passed = any(PASS_DECISION.search(line) for line in body)
            self.first_decision_passed.setdefault((phase, task_id), passed)
        if FIX_ROUND_END.search(suffix):
            self.tally(phase).fix_rounds += 1

    def read_ship_review(self, phase, body):
        tally = self.tally(phase)
        tally.ship_reviews += 1
        for findings in _field_values(body, FINDINGS_FIELD):
            if not findings.lower().startswith(NONE_TEXT):
                tally.ship_findings += len(_distinct_findings(findings))

    def read_cleanup(self, key, outcome, body):
        tally = self.tally(_key_phase(key))
        if outcome != CLEANUP_DONE:
            tally.send_backs[key] += 1
            return
        tally.cleanups[key] += 1
        self.done_keys.add(key)
        for left_open in _field_values(body, LEFT_OPEN_FIELD):
            items = [item.strip() for item in left_open.split(",")]
            tally.left_open += sum(1 for item in items if item and item.lower() != NONE_TEXT)

    def read_accepted(self, phase, body):
        for accepted in _field_values(body, ACCEPTED_FIELD):
            findings = _distinct_findings(accepted)
            if findings:
                self.tally(phase).left_open += len(findings)

    def read_pending_queue(self):
        for key in self.queued_keys:
            if key not in self.done_keys:
                self.tally(_key_phase(key)).left_open += 1

    def counts(self):
        return {phase: self.phase_counts(phase, tally) for phase, tally in sorted(self.tallies.items())}

    def phase_counts(self, phase, tally):
        first_passed = sum(1 for task_id in tally.closed if self.first_decision_passed.get((phase, task_id)))
        return LedgerCounts(
            closed=len(tally.closed),
            first_passed=first_passed,
            fix_rounds=tally.fix_rounds,
            ship_reviews=tally.ship_reviews,
            ship_findings=tally.ship_findings,
            left_open=tally.left_open,
            cleanup_keys=len(tally.cleanups.keys() | tally.send_backs.keys()),
            most_cleanups=max(tally.cleanups.values(), default=0),
            most_send_backs=max(tally.send_backs.values(), default=0),
        )
