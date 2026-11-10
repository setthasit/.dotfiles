#!/usr/bin/env python3
"""Lint a plan directory, or report where its execution stands."""

import argparse
import fnmatch
import itertools
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import ledger_counts
import phase_times

PART_LEAF_CAP = 10
BATCH_CAP = 3
WRITER_CAP = 10
CHAIN_CAP = 3
GIT_TIMEOUT_SECONDS = 10
DETAIL_KEYS = ("Serves", "Files", "Blocked by", "Read first", "Change", "Done when")
OPTIONAL_DETAIL_KEYS = ("Contract", "Blind test of")
COSTLY_CONTRACT_KINDS = ("published interface", "storage shape", "seam")
CONTRACT_KINDS = (*COSTLY_CONTRACT_KINDS, "internal")
DECISIONS_HEADING = "### Decisions"
STATUS_FLAGS = ("--running", "--rolling", "--chains", "--cap")
REFUSED_FLAGS = {"shape": STATUS_FLAGS, "numbers": STATUS_FLAGS, "mark": ("--phase", *STATUS_FLAGS)}
NO_TIMES = "n/a: no times recorded"
NO_CLOSED_TASK = "n/a: no closed task"
NO_LEDGER_COUNTS = ledger_counts.LedgerCounts(0, 0, 0, 0, 0, 0, 0, 0, 0)

DASH = r"\s+[—–-]\s+"
PHASE_FILE = re.compile(r"^phase-(\d+)(-.*)?\.md$")
PARENT_LINE = re.compile(r"^- \[([ x])\] Task (\d+):")
LEAF_LINE = re.compile(r"^\s+- \[([ x])\] (\d+\.\d+):")
CHECKBOX_LIKE = re.compile(r"^\s*[-*]\s*\[[\sxX]*\](?!\()")
PART_HEADING = re.compile(r"^### Part (\d+\.\d+):[ \t]*(.*)")
DETAIL_HEADING = re.compile(r"^#### (\d+\.\d+):")
DETAIL_FIELD = re.compile(rf"^({'|'.join(DETAIL_KEYS + OPTIONAL_DETAIL_KEYS)}):\s*(.*)$")
TASK_ID = re.compile(r"\b\d+\.\d+\b")
BACKTICKED = re.compile(r"`([^`]+)`")
PARENTHETICAL = re.compile(r"\([^)]*\)")
DEPENDS_ON = re.compile(r"^\*\*Depends on\*\*:\s*(.*)$")
PHASE_LIST = re.compile(r"^\d+(\s*,\s*\d+)*$")
GLOB_CHARACTER = re.compile(r"[*?]")
SHELL_SYNTAX = re.compile(r"[$`'\"\\{]")
GLOB_SCAN_CAP = 10_000
LINE_SUFFIX = re.compile(r":\d+(-\d+)?$")
FENCES = ("```", "~~~")
SCENARIO_ID = re.compile(r"^R\d+\.S\d+$")
REQUIREMENT_HEADING = re.compile(r"^### (R\d+)\b")
SCENARIO_HEADING = re.compile(r"^#### (S\d+)\b")

PHASE_STARTED = re.compile(rf"^## Phase started{DASH}phase (\d+){DASH}branch (\S+)")
HANDOFF = re.compile(rf"^## Handoff{DASH}part (\d+\.\d+) done")
SHIP_STARTED = re.compile(rf"^## Ship started{DASH}phase (\d+)")
SHIPPED = re.compile(rf"^## Shipped{DASH}phase (\d+)")


@dataclass
class Leaf:
    id: str
    done: bool
    line: int
    part: Optional[str] = None
    fields: Optional[dict] = None
    detail_line: Optional[int] = None

    def blocked_by_text(self):
        return PARENTHETICAL.sub("", (self.fields or {}).get("Blocked by", "")).strip()

    def blockers(self):
        text = self.blocked_by_text()
        if text.lower() == "none":
            return []
        return TASK_ID.findall(text)

    def raw_paths(self):
        return BACKTICKED.findall((self.fields or {}).get("Files", ""))

    def paths(self):
        return {os.path.normpath(LINE_SUFFIX.sub("", path)) for path in self.raw_paths()}

    def is_contract(self):
        return "Contract" in (self.fields or {})

    def contract_kind(self):
        return re.split(DASH, self.fields["Contract"], maxsplit=1)[0].strip()

    def contract_interface(self):
        _, *interface = re.split(DASH, self.fields["Contract"], maxsplit=1)
        return "".join(interface).strip()

    def is_blind_test(self):
        return "Blind test of" in (self.fields or {})

    def blind_test_targets(self):
        text = PARENTHETICAL.sub("", self.fields["Blind test of"])
        return list(dict.fromkeys(TASK_ID.findall(text)))


@dataclass
class Part:
    id: str
    line: int
    name: str = ""
    ends_with: str = ""


@dataclass
class Phase:
    number: int
    path: Path
    outline: bool = False
    has_serves: bool = False
    depends_text: Optional[str] = None
    leaves: dict = field(default_factory=dict)
    parts: list = field(default_factory=list)
    details: dict = field(default_factory=dict)
    decision_ids: set = field(default_factory=set)
    bad_checkboxes: list = field(default_factory=list)
    duplicate_leaves: list = field(default_factory=list)
    empty_parents: list = field(default_factory=list)

    def dependencies(self):
        if self.depends_text is None or not PHASE_LIST.match(self.depends_text):
            return None
        return [int(number) for number in self.depends_text.split(",")]

    def all_paths(self):
        return set().union(*(leaf.paths() for leaf in self.leaves.values()))

    def is_complete(self):
        return bool(self.leaves) and all(leaf.done for leaf in self.leaves.values())

    def part_leaves(self, part_id):
        return [leaf for leaf in self.leaves.values() if leaf.part == part_id]


@dataclass
class Ledger:
    branches: dict = field(default_factory=dict)
    handoffs: set = field(default_factory=set)
    ship_started: set = field(default_factory=set)
    shipped: set = field(default_factory=set)


@dataclass
class Finding:
    path: Path
    line: int
    message: str
    is_error: bool = True

    def __str__(self):
        level = "error" if self.is_error else "warn"
        return f"{self.path.name}:{self.line}: {level}: {self.message}"


def first_table_cell(row):
    return row.split("|")[1]


def parse_phase(path, number):
    phase = Phase(number, path)
    part = None
    detail_id = None
    parent = None
    leaves_per_parent = {}
    in_fence = False
    in_decisions = False
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith(FENCES):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("#"):
            in_decisions = line.rstrip() == DECISIONS_HEADING
        if line.startswith("Status: outline"):
            phase.outline = True
        elif line.startswith("**Serves**"):
            phase.has_serves = True
        elif depends := DEPENDS_ON.match(line):
            phase.depends_text = PARENTHETICAL.sub("", depends[1]).strip()
        elif heading := PART_HEADING.match(line):
            part = Part(heading[1], line_no, heading[2].strip())
            phase.parts.append(part)
        elif part and not part.ends_with and line.startswith("Ends with:"):
            part.ends_with = line.removeprefix("Ends with:").strip()
        elif leaf := LEAF_LINE.match(line):
            if parent:
                leaves_per_parent[parent] += 1
            if leaf[2] in phase.leaves:
                phase.duplicate_leaves.append((leaf[2], line_no))
                continue
            phase.leaves[leaf[2]] = Leaf(leaf[2], leaf[1] == "x", line_no, part.id if part else None)
        elif match := PARENT_LINE.match(line):
            parent = (match[2], line_no)
            leaves_per_parent[parent] = 0
        elif CHECKBOX_LIKE.match(line):
            phase.bad_checkboxes.append(line_no)
        elif heading := DETAIL_HEADING.match(line):
            detail_id = heading[1]
            phase.details[detail_id] = (line_no, {})
        elif line.startswith("#"):
            detail_id = None
        elif in_decisions and line.startswith("|"):
            phase.decision_ids.update(TASK_ID.findall(first_table_cell(line)))
        elif detail_id and (detail := DETAIL_FIELD.match(line)):
            phase.details[detail_id][1][detail[1]] = detail[2].strip()
    phase.empty_parents = [parent for parent, count in leaves_per_parent.items() if count == 0]
    for leaf_id, (line_no, fields) in phase.details.items():
        if leaf_id in phase.leaves:
            phase.leaves[leaf_id].fields = fields
            phase.leaves[leaf_id].detail_line = line_no
    return phase


def load_phases(plan_dir):
    plan_file = plan_dir / "plan.md"
    phase_files = {}
    for path in sorted(plan_dir.glob("phase-*.md")):
        match = PHASE_FILE.match(path.name)
        if not match:
            raise ValueError(f"{path.name} is not named phase-<number>.md or phase-<number>-<description>.md")
        phase_files.setdefault(int(match[1]), []).append(path)
    duplicates = [paths for paths in phase_files.values() if len(paths) > 1]
    if duplicates:
        names = ", ".join(path.name for path in duplicates[0])
        raise ValueError(f"two files claim one phase number: {names}")
    if plan_file.exists() and phase_files:
        raise ValueError("plan.md and phase-*.md both exist; a plan is one shape or the other")
    if plan_file.exists():
        return [parse_phase(plan_file, 1)]
    if not phase_files:
        raise ValueError(f"no plan.md or phase-*.md in {plan_dir}")
    return [parse_phase(paths[0], number) for number, paths in sorted(phase_files.items())]


def ledger_lines(plan_dir):
    paths = [plan_dir / "progress.md", *sorted(plan_dir.glob("progress-phase-[0-9]*.md"))]
    return [line for path in paths if path.exists() for line in path.read_text(encoding="utf-8").splitlines()]


def read_ledger(plan_dir):
    ledger = Ledger()
    for line in ledger_lines(plan_dir):
        if match := PHASE_STARTED.match(line):
            ledger.branches[int(match[1])] = match[2]
        elif match := HANDOFF.match(line):
            ledger.handoffs.add(match[1])
        elif match := SHIP_STARTED.match(line):
            ledger.ship_started.add(int(match[1]))
        elif match := SHIPPED.match(line):
            ledger.shipped.add(int(match[1]))
    return ledger


def read_scenarios(plan_dir):
    path = plan_dir / "requirements.md"
    if not path.exists():
        return None
    scenarios, requirement = set(), None
    for line in path.read_text(encoding="utf-8").splitlines():
        if match := REQUIREMENT_HEADING.match(line):
            requirement = match[1]
        elif (match := SCENARIO_HEADING.match(line)) and requirement:
            scenarios.add(f"{requirement}.{match[1]}")
        elif line.startswith("## "):
            requirement = None
    return scenarios


def lint_outline(phase, findings):
    if phase.leaves or phase.details:
        findings.append(Finding(phase.path, 1, "outline holds tasks: detail the whole phase or remove them"))
    if not phase.has_serves:
        findings.append(Finding(phase.path, 1, "outline has no **Serves** line"))


def lint_leaf_fields(phase, leaf, scenarios, repo_root, findings):
    line = leaf.detail_line
    for key in DETAIL_KEYS:
        if not leaf.fields.get(key):
            findings.append(Finding(phase.path, line, f"{leaf.id} has no `{key}:` line"))
    blocked_by = leaf.blocked_by_text()
    if blocked_by and blocked_by.lower() != "none" and not leaf.blockers():
        findings.append(Finding(phase.path, line, f"{leaf.id} `Blocked by:` is neither `none` nor task IDs"))
    for blocker in leaf.blockers():
        if blocker == leaf.id:
            findings.append(Finding(phase.path, line, f"{leaf.id} is blocked by itself"))
        elif blocker not in phase.leaves:
            findings.append(Finding(phase.path, line, f"{leaf.id} is blocked by unknown task {blocker}"))
    if leaf.fields.get("Files") and not leaf.raw_paths():
        findings.append(Finding(phase.path, line, f"{leaf.id} `Files:` names no `backticked` path"))
    for path in leaf.raw_paths():
        if LINE_SUFFIX.search(path):
            findings.append(Finding(phase.path, line, f"{leaf.id} `Files:` path {path} carries a line number: line pointers go in `Read first:`"))
        if problem := repo_escape_problem(path, repo_root):
            findings.append(Finding(phase.path, line, f"{leaf.id} `Files:` path {path} {problem}"))
    serves = PARENTHETICAL.sub("", leaf.fields.get("Serves", ""))
    for scenario in (token.strip() for token in serves.split(",")):
        if not scenario or scenario == "infra":
            continue
        if not SCENARIO_ID.match(scenario):
            findings.append(Finding(phase.path, line, f"{leaf.id} serves {scenario!r}, not R<n>.S<n> or infra"))
        elif scenarios is not None and scenario not in scenarios:
            findings.append(Finding(phase.path, line, f"{leaf.id} serves {scenario}, absent from requirements.md"))


def find_cycle(phase):
    visiting, finished = set(), set()

    def visit(leaf_id, trail):
        if leaf_id in finished or leaf_id not in phase.leaves:
            return None
        if leaf_id in visiting:
            return trail[trail.index(leaf_id):] + [leaf_id]
        visiting.add(leaf_id)
        for blocker in phase.leaves[leaf_id].blockers():
            if blocker == leaf_id:
                continue
            cycle = visit(blocker, trail + [leaf_id])
            if cycle:
                return cycle
        visiting.discard(leaf_id)
        finished.add(leaf_id)
        return None

    for leaf_id in phase.leaves:
        cycle = visit(leaf_id, [])
        if cycle:
            return cycle
    return None


def longest_chain(phase):
    """Needs an acyclic phase. On a tie the chain with the earliest head in plan order wins."""
    dependents = {leaf_id: [] for leaf_id in phase.leaves}
    for leaf in phase.leaves.values():
        for blocker in dict.fromkeys(leaf.blockers()):
            if blocker in dependents and blocker != leaf.id:
                dependents[blocker].append(leaf)
    chains = {}

    def chain_from(leaf):
        if leaf.id not in chains:
            tails = [chain_from(dependent) for dependent in dependents[leaf.id]]
            chains[leaf.id] = [leaf, *max(tails, key=len, default=[])]
        return chains[leaf.id]

    return max((chain_from(leaf) for leaf in phase.leaves.values()), key=len, default=[])


def serial_warning(phase):
    leaf_count = len(phase.leaves)
    if leaf_count < 2 or len(longest_chain(phase)) < leaf_count:
        return None
    return (
        f"longest chain holds all {leaf_count} tasks: each waits on the one before, so one writer runs at a time. "
        "Cut each `Blocked by` edge that is not real, or say why the chain is real when presenting"
    )


def lint_parts(phase, findings):
    if not phase.parts:
        if len(phase.leaves) > PART_LEAF_CAP:
            findings.append(Finding(phase.path, 1, f"{len(phase.leaves)} leaf tasks need `### Part` headings, at most {PART_LEAF_CAP} per part"))
        return
    for index, part in enumerate(phase.parts, 1):
        expected = f"{phase.number}.{index}"
        if part.id != expected:
            findings.append(Finding(phase.path, part.line, f"part {part.id} should be numbered {expected}"))
        if not part.ends_with:
            findings.append(Finding(phase.path, part.line, f"part {part.id} has no `Ends with:` line"))
        count = len(phase.part_leaves(part.id))
        if count > PART_LEAF_CAP:
            findings.append(Finding(phase.path, part.line, f"part {part.id} holds {count} leaf tasks, cap is {PART_LEAF_CAP}"))
    order = {part.id: index for index, part in enumerate(phase.parts)}
    for leaf in phase.leaves.values():
        if leaf.part is None:
            findings.append(Finding(phase.path, leaf.line, f"{leaf.id} sits before the first part heading"))
            continue
        for blocker in leaf.blockers():
            later = phase.leaves.get(blocker)
            if later and later.part in order and order[later.part] > order[leaf.part]:
                findings.append(Finding(phase.path, leaf.detail_line or leaf.line, f"{leaf.id} is blocked by {blocker} in a later part"))


def lint_contract(phase, leaf, findings):
    line = leaf.detail_line
    kind = leaf.contract_kind()
    if kind not in CONTRACT_KINDS:
        kinds = ", ".join(f"`{name}`" for name in CONTRACT_KINDS)
        findings.append(Finding(phase.path, line, f"{leaf.id} `Contract:` kind {kind!r} is not one of {kinds}: start the line with one of them, then ` - ` and the interface"))
    elif kind in COSTLY_CONTRACT_KINDS and leaf.id not in phase.decision_ids:
        findings.append(Finding(phase.path, line, (
            f"{leaf.id} is a {kind} contract that no `{DECISIONS_HEADING}` row names: run the design-it-twice procedure "
            f"of the `codebase-design` skill, then record its pick in a row whose first cell names {leaf.id}"
        )))
    if not leaf.contract_interface():
        findings.append(Finding(phase.path, line, (
            f"{leaf.id} `Contract:` line has no interface text: name the symbols the consumers code against "
            "and the path that defines them, as `Contract: <kind> - <its symbols and the path that defines them>`"
        )))
    consumers = [other for other in phase.leaves.values() if other.id != leaf.id and leaf.id in other.blockers()]
    if len(consumers) < 2:
        findings.append(Finding(phase.path, line, (
            f"{leaf.id} is a contract that {len(consumers)} task(s) wait on: a contract serves two or more consumers, "
            f"so block each consumer by {leaf.id} or drop its `Contract:` line"
        ), is_error=False))
    for first, second in itertools.combinations(consumers, 2):
        for waiter, waited_on in ((first, second), (second, first)):
            if waited_on.id in waiter.blockers():
                findings.append(Finding(phase.path, waiter.detail_line, (
                    f"{waiter.id} is blocked by {waited_on.id}, and both consume contract {leaf.id}: consumers of one contract "
                    f"run side by side unless they share a file, so cut the edge unless they do"
                ), is_error=False))


def lint_blind_test(phase, leaf, findings):
    line = leaf.detail_line
    targets = leaf.blind_test_targets()
    if len(targets) < 2:
        findings.append(Finding(phase.path, line, f"{leaf.id} `Blind test of:` names {len(targets)} task(s): a blind test spans two or more tasks, so name them or drop the line"))
    if not leaf.blockers():
        findings.append(Finding(phase.path, line, f"{leaf.id} is a blind test blocked by no contract: block it by the `Contract:` tasks it codes against"))
    for blocker_id in leaf.blockers():
        blocker = phase.leaves.get(blocker_id)
        if blocker and blocker_id != leaf.id and not blocker.is_contract():
            findings.append(Finding(phase.path, line, f"{leaf.id} is a blind test blocked by {blocker_id}, which has no `Contract:` line: block it by its contracts only"))
    for target_id in targets:
        target = phase.leaves.get(target_id)
        if target_id == leaf.id:
            findings.append(Finding(phase.path, line, f"{leaf.id} `Blind test of:` names itself: name only the tasks whose code it tests"))
        elif target is None:
            findings.append(Finding(phase.path, line, f"{leaf.id} `Blind test of:` names unknown task {target_id}: name tasks of this phase"))
        else:
            lint_blind_test_target(phase, leaf, target, findings)


def lint_blind_test_target(phase, leaf, target, findings):
    line = leaf.detail_line
    if target.part != leaf.part:
        findings.append(Finding(phase.path, line, (
            f"{leaf.id} is a blind test in part {leaf.part}, but {target.id}, a task it tests, is in part {target.part}: "
            "put a blind test in the part of the tasks it tests"
        )))
    for path in sorted(leaf.paths() & target.paths()):
        findings.append(Finding(phase.path, line, (
            f"{leaf.id} shares `Files` path {path} with {target.id}, a task it tests: "
            "a blind test writes only its own test files, so drop the path from one of them"
        )))


def lint_phase(phase, scenarios, repo_root, findings):
    if phase.outline:
        lint_outline(phase, findings)
        return
    for line in phase.bad_checkboxes:
        findings.append(Finding(phase.path, line, "checkbox the executor cannot parse: use `- [ ]` or `- [x]` and an `N.M:` task ID"))
    for leaf_id, line in phase.duplicate_leaves:
        findings.append(Finding(phase.path, line, f"task ID {leaf_id} appears twice"))
    for task, line in phase.empty_parents:
        findings.append(Finding(phase.path, line, f"Task {task} has no leaf tasks under it"))
    if not phase.leaves:
        findings.append(Finding(phase.path, 1, "no leaf tasks and no `Status: outline` line"))
    for leaf_id, (line, _) in phase.details.items():
        if leaf_id not in phase.leaves:
            findings.append(Finding(phase.path, line, f"details for {leaf_id}, which has no checkbox"))
    for leaf in phase.leaves.values():
        if leaf.fields is None:
            findings.append(Finding(phase.path, leaf.line, f"{leaf.id} has no `#### {leaf.id}:` details block"))
            continue
        lint_leaf_fields(phase, leaf, scenarios, repo_root, findings)
        if leaf.is_contract():
            lint_contract(phase, leaf, findings)
        if leaf.is_blind_test():
            lint_blind_test(phase, leaf, findings)
    cycle = find_cycle(phase)
    if cycle:
        findings.append(Finding(phase.path, 1, f"`Blocked by` cycle: {' -> '.join(cycle)}"))
    elif warning := serial_warning(phase):
        findings.append(Finding(phase.path, 1, warning, is_error=False))
    lint_parts(phase, findings)


def lint_depends_on(phase, numbers, findings):
    text = phase.depends_text
    if text is None or text.lower() == "none":
        return
    if phase.dependencies() is None:
        findings.append(Finding(phase.path, 1, f"`**Depends on**:` {text!r} is neither `none` nor phase numbers"))
        return
    for number in phase.dependencies():
        if number not in numbers:
            findings.append(Finding(phase.path, 1, f"depends on unknown phase {number}"))
        elif number >= phase.number:
            findings.append(Finding(phase.path, 1, f"depends on phase {number}, not an earlier phase"))


def lint_detailed_too_early(phases, ledger, findings):
    first_open = next((phase for phase in phases if phase.number not in ledger.shipped), None)
    if first_open is None:
        return
    for phase in phases:
        if phase.number > first_open.number and not phase.outline:
            findings.append(Finding(phase.path, 1, f"detailed before phase {first_open.number} shipped: later phases stay outlines", is_error=False))


def lint_phases(plan_dir, phases, ledger, repo_root):
    scenarios = read_scenarios(plan_dir)
    findings = []
    if scenarios is None:
        findings.append(Finding(plan_dir / "requirements.md", 0, "missing: `Serves` IDs not checked", is_error=False))
    numbers = {phase.number for phase in phases}
    for phase in phases:
        lint_phase(phase, scenarios, repo_root, findings)
        lint_depends_on(phase, numbers, findings)
    lint_detailed_too_early(phases, ledger, findings)
    return findings


def is_current(phase, ledger):
    if phase.outline:
        return True
    if not phase.is_complete():
        return True
    return phase.number not in ledger.shipped


def needed_phases(phase, phases):
    if phase.depends_text is not None and phase.depends_text.lower() == "none":
        return []
    return phase.dependencies() or [earlier.number for earlier in phases if earlier.number < phase.number]


def runnable_phases(phases, ledger):
    return [
        phase.number
        for phase in phases
        if phase.number not in ledger.shipped and all(number in ledger.shipped for number in needed_phases(phase, phases))
    ]


def is_at_ship(phase, ledger):
    if phase is None or phase.outline or not phase.is_complete():
        return False
    return phase.number in ledger.ship_started and phase.number not in ledger.shipped


def stackable_pairs(phases, ledger):
    by_number = {phase.number: phase for phase in phases}
    pairs = []
    for phase in phases:
        if phase.outline or phase.number in ledger.branches or phase.number in ledger.shipped:
            continue
        unshipped = sorted({number for number in needed_phases(phase, phases) if number not in ledger.shipped})
        if len(unshipped) == 1 and is_at_ship(by_number.get(unshipped[0]), ledger):
            pairs.append((phase.number, unshipped[0]))
    return pairs


def is_glob(path):
    return "*" in path or "?" in path


def matches_with_literal_brackets(name, pattern):
    return fnmatch.fnmatchcase(name, pattern.replace("[", "[[]"))


def glob_matches(path, pattern):
    return is_glob(pattern) and matches_with_literal_brackets(path, pattern)


def literal_directory(path):
    return os.path.dirname(GLOB_CHARACTER.split(path)[0]) or "."


def find_repo_root(plan_dir):
    try:
        result = subprocess.run(
            ["git", "-C", str(plan_dir), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"git took over {GIT_TIMEOUT_SECONDS}s to find the repo of {plan_dir}") from error
    if result.returncode != 0:
        return None
    return Path(result.stdout.strip()).resolve()


def split_at_wildcard(path):
    segments = path.split("/")
    for index, segment in enumerate(segments):
        if is_glob(segment):
            return segments[:index], segments[index:]
    return segments, []


def climbs_above_start(segments, depth=0):
    for segment in segments:
        if segment == os.pardir:
            depth -= 1
            if depth < 0:
                return True
        elif segment not in ("", os.curdir, "**"):
            depth += 1
    return False


def is_written_outside_repo(path):
    return os.path.normpath(path).startswith(("~", "$HOME", "${HOME}")) or climbs_above_start(path.split("/"))


def has_dotdot_segment(path):
    return os.pardir in path.split("/")


def without_wildcard_steps(segments):
    kept = []
    for segment in segments:
        if segment == "**":
            continue
        if segment == os.pardir and kept and is_glob(kept[-1]):
            kept.pop()
        else:
            kept.append(segment)
    return kept


def resolved_path(path):
    """Return None when the path cannot be resolved, as through a symlink loop."""
    try:
        return Path(os.path.realpath(path, strict=True))
    except (FileNotFoundError, NotADirectoryError):
        return Path(os.path.realpath(path))
    except OSError:
        return None


def resolves_inside(path, repo_root):
    resolved = resolved_path(path)
    return resolved is not None and resolved.is_relative_to(repo_root)


class GlobTooBroad(Exception):
    pass


@dataclass
class RepoWalk:
    root: Path
    entries_left: int
    listings: dict = field(default_factory=dict)

    def names(self, directory):
        if directory in self.listings:
            return self.listings[directory]
        try:
            names = os.listdir(directory)
        except (FileNotFoundError, NotADirectoryError):
            names = []
        self.entries_left -= len(names)
        if self.entries_left < 0:
            raise GlobTooBroad
        self.listings[directory] = names
        return names

    def descendants(self, directory):
        seen, pending = {directory}, [directory]
        while pending:
            current = pending.pop()
            for name in self.names(current):
                child = current / name
                yield child
                resolved = resolved_path(child)
                if resolved is not None and resolved.is_relative_to(self.root) and resolved.is_dir() and resolved not in seen:
                    seen.add(resolved)
                    pending.append(resolved)

    def matches(self, directory, segment):
        if segment == "**":
            yield directory
            yield from self.descendants(directory)
        elif is_glob(segment):
            yield from (directory / name for name in self.names(directory) if matches_with_literal_brackets(name, segment))
        else:
            yield directory / segment

    def reaches_outside(self, path):
        segments = [segment for segment in path.split("/") if segment not in ("", os.curdir)]
        frontier = {self.root}
        for index, segment in enumerate(segments):
            is_last = index == len(segments) - 1
            reached = set()
            for directory in frontier:
                for candidate in self.matches(directory, segment):
                    resolved = resolved_path(candidate)
                    if resolved is None:
                        return True
                    if not resolved.is_relative_to(self.root):
                        if is_last or can_hold_a_match(resolved):
                            return True
                    elif resolved.is_dir():
                        reached.add(resolved)
            frontier = reached
        return False


def can_hold_a_match(resolved):
    return resolved.is_dir() or not resolved.exists()


def dotdot_escapes_through_symlink(path, repo_root):
    literal, wildcard_part = split_at_wildcard(path)
    resolved = resolved_path(repo_root.joinpath(*literal))
    if resolved is None or not resolved.is_relative_to(repo_root):
        return True
    if not resolves_inside(repo_root.joinpath(*without_wildcard_steps(path.split("/"))), repo_root):
        return True
    return climbs_above_start(wildcard_part, len(resolved.relative_to(repo_root).parts))


def escapes_through_symlink(path, repo_root):
    if has_dotdot_segment(path):
        return dotdot_escapes_through_symlink(path, repo_root)
    try:
        return RepoWalk(repo_root, GLOB_SCAN_CAP).reaches_outside(path)
    except OSError:
        return True


def repo_escape_problem(path, repo_root):
    path = LINE_SUFFIX.sub("", path)
    if os.path.isabs(path):
        return "is absolute: write it repo-relative"
    if is_written_outside_repo(path):
        return "leaves the repo: write it repo-relative"
    if shell_syntax := SHELL_SYNTAX.search(path):
        return f"holds shell syntax {shell_syntax[0]}: write a plain repo-relative path"
    try:
        if repo_root is not None and escapes_through_symlink(path, repo_root):
            return "resolves outside the repo through a symlink: write it repo-relative, not through the link"
    except GlobTooBroad:
        return f"makes lint scan over {GLOB_SCAN_CAP} entries: narrow the glob"
    if has_dotdot_segment(path):
        return "has a `..` segment: write it repo-relative without `..`"
    return None


def leaves_repo(leaf, repo_root):
    return any(repo_escape_problem(path, repo_root) for path in leaf.raw_paths())


def is_inside(path, directory):
    return directory == "." or path == directory or path.startswith(f"{directory}/")


def paths_collide(first, second):
    if first == second or glob_matches(first, second) or glob_matches(second, first):
        return True
    if is_glob(first) and is_glob(second):
        first_directory, second_directory = literal_directory(first), literal_directory(second)
        return is_inside(first_directory, second_directory) or is_inside(second_directory, first_directory)
    return is_inside(first, second) or is_inside(second, first)


def overlap_lines(plan_dir, first_number, second_number):
    by_number = {phase.number: phase for phase in load_phases(plan_dir)}
    lines = []
    for number in (first_number, second_number):
        phase = by_number.get(number)
        if phase is None:
            raise ValueError(f"no phase {number}")
        if phase.outline:
            raise ValueError(f"phase {number} is an outline: detail it first")
        lines.extend(f"unknown: {leaf.id} in phase {number} names no paths" for leaf in phase.leaves.values() if not leaf.paths())
    first_paths = by_number[first_number].all_paths()
    second_paths = by_number[second_number].all_paths()
    lines.extend(f"overlap: {first} and {second}" for first in sorted(first_paths) for second in sorted(second_paths) if paths_collide(first, second))
    return lines


def running_leaves(phase, running_ids):
    open_leaves = {leaf.id: leaf for leaf in phase.leaves.values() if not leaf.done} if phase else {}
    for leaf_id in running_ids:
        if leaf_id not in open_leaves:
            raise ValueError(f"--running names {leaf_id}, not an open task")
    return [open_leaves[leaf_id] for leaf_id in running_ids]


def ready_leaves(phase, part_id, running_ids, repo_root):
    leaves = phase.part_leaves(part_id) if part_id else list(phase.leaves.values())
    ready = []
    for leaf in leaves:
        if leaf.done or leaf.id in running_ids or leaves_repo(leaf, repo_root):
            continue
        blockers = [phase.leaves.get(blocker) for blocker in leaf.blockers()]
        if all(blocker and blocker.done for blocker in blockers):
            ready.append(leaf)
    return ready


def free_slots(running, writer_cap):
    runs_alone = any(not leaf.paths() for leaf in running)
    if runs_alone:
        return 0
    return writer_cap - len(running)


def pick_batch(phase, part_id, running, writer_cap, repo_root):
    ready = ready_leaves(phase, part_id, {leaf.id for leaf in running}, repo_root)
    slots = free_slots(running, writer_cap)
    batch = []
    claimed = set().union(*(leaf.paths() for leaf in running))
    for leaf in ready:
        if len(batch) >= slots:
            break
        paths = leaf.paths()
        overlap_unknown = not paths
        if overlap_unknown:
            if not running and not batch:
                batch.append(leaf)
            break
        if paths & claimed:
            continue
        batch.append(leaf)
        claimed |= paths
    return ready, batch


def next_chain_link(part_leaves, previous, taken, repo_root):
    for leaf in part_leaves:
        if leaf.done or leaf.id in taken or leaves_repo(leaf, repo_root):
            continue
        if set(leaf.blockers()) == {previous.id} and leaf.paths() == previous.paths():
            return leaf
    return None


def pick_chains(part_leaves, running, batch, slots_left, repo_root):
    taken = {leaf.id for leaf in running} | {leaf.id for leaf in batch}
    chains = []
    for head in batch:
        if not head.paths():
            continue
        chain = [head]
        while len(chain) < CHAIN_CAP and slots_left > 0:
            link = next_chain_link(part_leaves, chain[-1], taken, repo_root)
            if link is None:
                break
            chain.append(link)
            taken.add(link.id)
            slots_left -= 1
        if len(chain) > 1:
            chains.append(chain)
    return chains


def current_part(phase):
    for part in phase.parts:
        if any(not leaf.done for leaf in phase.part_leaves(part.id)):
            return part
    return None


def phase_summary(phase, ledger):
    if phase.outline:
        return f"phase {phase.number}  {phase.path.name}  outline"
    done = sum(leaf.done for leaf in phase.leaves.values())
    if phase.number in ledger.shipped:
        label = "shipped"
    elif phase.is_complete():
        label = "ship started" if phase.number in ledger.ship_started else "complete, not shipped"
    else:
        label = "open"
    parts = "  ".join(
        f"part {part.id} {sum(leaf.done for leaf in phase.part_leaves(part.id))}/{len(phase.part_leaves(part.id))}"
        for part in phase.parts
    )
    return f"phase {phase.number}  {phase.path.name}  {label}  {done}/{len(phase.leaves)}  {parts}".rstrip()


def decide_state(phase, ledger):
    if phase.outline:
        return "detail-outline"
    has_done = any(leaf.done for leaf in phase.leaves.values())
    if has_done and phase.number not in ledger.branches:
        return "ask-branch"
    if phase.is_complete():
        return "ship-resume" if phase.number in ledger.ship_started else "ask-shipped"
    return "run-part"


def attention_items(phase, ledger, lint_errors):
    items = []
    for part in phase.parts[:-1]:
        part_leaves = phase.part_leaves(part.id)
        if part_leaves and all(leaf.done for leaf in part_leaves) and part.id not in ledger.handoffs:
            items.append(f"part {part.id} has every task [x] and no `## Handoff`: run its part boundary before any next-part dispatch")
    if lint_errors:
        items.append(f"lint: {lint_errors} error(s): run `plan_check.py lint` and fix the plan first")
    return items


def nothing_ready_reason(part_leaves, running, repo_root):
    if running:
        return "none: open tasks are running or wait on blockers that are not done"
    if any(not leaf.done and leaves_repo(leaf, repo_root) for leaf in part_leaves):
        return "none: open tasks have a `Files` path outside the repo: see `plan_check.py lint`"
    return "none: open tasks wait on blockers that are not done"


def run_part_lines(phase, ledger, running, writer_cap, repo_root, show_chains=False):
    lines = []
    branch = ledger.branches.get(phase.number)
    lines.append(f"branch: {branch}" if branch else "branch: none yet: create it and append `## Phase started`")
    part = current_part(phase)
    part_leaves = phase.part_leaves(part.id) if part else list(phase.leaves.values())
    if part_leaves:
        is_last = part is None or part is phase.parts[-1]
        done = sum(leaf.done for leaf in part_leaves)
        label = part.id if part else "whole phase"
        lines.append(f"part: {label}  {done}/{len(part_leaves)}  ends after {part_leaves[-1].id}, then {'ship' if is_last else 'handoff'}")
    ready, batch = pick_batch(phase, part.id if part else None, running, writer_cap, repo_root)
    if not phase.leaves:
        lines.append("ready: none: the phase has no leaf tasks")
    else:
        lines.append("ready: " + (" ".join(leaf.id for leaf in ready) or nothing_ready_reason(part_leaves, running, repo_root)))
    lines.append("batch: " + (" ".join(leaf.id for leaf in batch) or "none"))
    if show_chains:
        slots_left = free_slots(running, writer_cap) - len(batch)
        for chain in pick_chains(part_leaves, running, batch, slots_left, repo_root):
            lines.append("chain: " + " ".join(leaf.id for leaf in chain))
    return lines


def status(plan_dir, only=None, running_ids=(), rolling=False, show_chains=False, rolling_cap=WRITER_CAP):
    phases = load_phases(plan_dir)
    ledger = read_ledger(plan_dir)
    repo_root = find_repo_root(plan_dir)
    lint_errors = sum(finding.is_error for finding in lint_phases(plan_dir, phases, ledger, repo_root))
    if only is not None and only not in {phase.number for phase in phases}:
        raise ValueError(f"no phase {only}")
    lines = [phase_summary(phase, ledger) for phase in phases]
    runnable = runnable_phases(phases, ledger)
    if len(runnable) > 1:
        lines.append("runnable: " + " ".join(str(number) for number in runnable))
    stackable = stackable_pairs(phases, ledger)
    if stackable:
        lines.append("stackable: " + ", ".join(f"{stacked} on {base}" for stacked, base in stackable))
    candidates = [phase for phase in phases if only is None or phase.number == only]
    phase = next((phase for phase in candidates if is_current(phase, ledger)), None)
    running = running_leaves(phase, running_ids)
    if phase is None:
        lines.append("state: done")
        return lines
    state = decide_state(phase, ledger)
    lines.append(f"current: phase {phase.number}  {phase.path.name}")
    lines.append(f"state: {state}")
    if state == "run-part":
        writer_cap = rolling_cap if rolling else BATCH_CAP
        lines.extend(run_part_lines(phase, ledger, running, writer_cap, repo_root, show_chains))
    elif state == "ship-resume":
        lines.append(f"branch: {ledger.branches.get(phase.number)}")
    items = attention_items(phase, ledger, lint_errors)
    if items:
        lines.append("attention:")
        lines.extend(f"  - {item}" for item in items)
    return lines


def leaves_collide(first, second):
    return not first.paths() or not second.paths() or bool(first.paths() & second.paths())


def disjoint_count(leaves):
    for size in range(len(leaves), 0, -1):
        for group in itertools.combinations(leaves, size):
            if not any(leaves_collide(first, second) for first, second in itertools.combinations(group, 2)):
                return size
    return 0


def part_waves(part_leaves):
    in_part = {leaf.id: leaf for leaf in part_leaves}
    wave_numbers = {}

    def wave_of(leaf):
        if leaf.id not in wave_numbers:
            blocker_waves = [wave_of(in_part[blocker]) for blocker in leaf.blockers() if blocker in in_part and blocker != leaf.id]
            wave_numbers[leaf.id] = 1 + max(blocker_waves, default=0)
        return wave_numbers[leaf.id]

    waves = {}
    for leaf in part_leaves:
        waves.setdefault(wave_of(leaf), []).append(leaf)
    return [waves[number] for number in sorted(waves)]


def phase_waves(phase):
    if not phase.parts:
        return [(None, wave) for wave in part_waves(list(phase.leaves.values()))]
    return [(part.id, wave) for part in phase.parts for wave in part_waves(phase.part_leaves(part.id))]


def widest_disjoint_wave(phase):
    """Needs an acyclic phase. Returns (disjoint count, wave number); the earliest wave wins a tie."""
    widest_count, widest_wave = 0, 0
    for wave_number, (_, wave) in enumerate(phase_waves(phase), 1):
        count = disjoint_count(wave)
        if count > widest_count:
            widest_count, widest_wave = count, wave_number
    return widest_count, widest_wave


def shape_lines(phase):
    lines = [f"phase {phase.number}  {phase.path.name}  {len(phase.leaves)} tasks"]
    for wave_number, (part_id, wave) in enumerate(phase_waves(phase), 1):
        prefix = f"part {part_id}  " if part_id else ""
        lines.append(f"{prefix}wave {wave_number}: {' '.join(leaf.id for leaf in wave)}  disjoint {disjoint_count(wave)}")
    widest_count, widest_wave = widest_disjoint_wave(phase)
    chain = longest_chain(phase)
    lines.append(f"longest chain: {' '.join(leaf.id for leaf in chain)}  {len(chain)} of {len(phase.leaves)} tasks")
    lines.append(f"widest disjoint wave: {widest_count}  wave {widest_wave}")
    if warning := serial_warning(phase):
        lines.append(f"warn: {warning}")
    return lines


def shape(plan_dir, only=None):
    phases = load_phases(plan_dir)
    findings = lint_phases(plan_dir, phases, read_ledger(plan_dir), find_repo_root(plan_dir))
    lint_errors = sum(finding.is_error for finding in findings)
    if lint_errors:
        raise ValueError(f"lint reports {lint_errors} error(s): run plan_check.py lint and fix the plan first")
    if only is None:
        chosen = [phase for phase in phases if not phase.outline]
    else:
        chosen = [phase for phase in phases if phase.number == only]
        if not chosen:
            raise ValueError(f"no phase {only}")
        if chosen[0].outline:
            raise ValueError(f"phase {only} is an outline: detail it first")
    return "\n\n".join("\n".join(shape_lines(phase)) for phase in chosen)


def mark(plan_dir, events):
    phase_numbers = {phase.number for phase in load_phases(plan_dir)}
    now = datetime.now(timezone.utc)
    lines = phase_times.append_marks(plan_dir, events, phase_numbers, now)
    return f"marked {len(lines)} at {now.strftime(phase_times.TIME_FORMAT)}"


def time_lines(times, closed):
    if times is None:
        return [f"active wall-clock per closed task: {NO_TIMES}", f"idle gaps: {NO_TIMES}"]
    per_task = f"{times.active_minutes / closed:.1f} min" if closed else NO_CLOSED_TASK
    return [
        f"active wall-clock per closed task: {per_task} ({times.active_minutes:.1f} min in all)",
        f"idle gaps: {times.idle_gaps} of 2 to 15 min ({times.idle_minutes:.1f} min), "
        f"{times.long_gaps} over 15 min ({times.long_minutes:.1f} min)",
    ]


def writers_line(phase, times):
    if times is None:
        writers = NO_TIMES
    elif times.writers_at_once is None:
        writers = "n/a: no writer marks"
    else:
        writers = f"{times.writers_at_once:.2f}"
    return f"writers at once: {writers}; widest disjoint wave {widest_wave_text(phase)}"


def widest_wave_text(phase):
    if find_cycle(phase):
        return "n/a: Blocked by cycle"
    if any(len(wave) > PART_LEAF_CAP for _, wave in phase_waves(phase)):
        return f"n/a: a wave over {PART_LEAF_CAP} leaves"
    widest_count, _ = widest_disjoint_wave(phase)
    return str(widest_count)


def count_lines(counts):
    closed = counts.closed
    if closed == 0:
        first_review, fix_rounds = NO_CLOSED_TASK, NO_CLOSED_TASK
    else:
        first_review = f"{counts.first_passed} of {closed} ({100 * counts.first_passed / closed:.0f}%)"
        fix_rounds = f"{counts.fix_rounds / closed:.2f}"
    ship = f"{counts.ship_findings} in {counts.ship_reviews} reviews" if counts.ship_reviews else "none recorded"
    if counts.cleanup_keys:
        cleanups = f"at most {counts.most_cleanups}, send-backs at most {counts.most_send_backs}"
    else:
        cleanups = "none recorded"
    return [
        f"first review passed: {first_review}",
        f"fix rounds per closed task: {fix_rounds} ({counts.fix_rounds} rounds)",
        f"ship review findings: {ship}",
        f"findings left open: {counts.left_open}",
        f"cleanups per part or ship: {cleanups}",
    ]


def run_number_lines(phase, counts, times):
    lines = [f"closed tasks: {counts.closed}", *time_lines(times, counts.closed), writers_line(phase, times), *count_lines(counts)]
    if times is not None and times.skipped:
        lines.append(f"marks skipped: {times.skipped}")
    return lines


def numbers(plan_dir, only=None):
    phases = load_phases(plan_dir)
    if only is not None:
        phases = [phase for phase in phases if phase.number == only]
        if not phases:
            raise ValueError(f"no phase {only}")
    ledger = read_ledger(plan_dir)
    counts = ledger_counts.ledger_counts(ledger_lines(plan_dir))
    times = phase_times.time_numbers(plan_dir)
    lines = []
    for phase in phases:
        lines.append(phase_summary(phase, ledger))
        if not phase.outline:
            phase_lines = run_number_lines(phase, counts.get(phase.number, NO_LEDGER_COUNTS), times.get(phase.number))
            lines.extend(f"  {line}" for line in phase_lines)
    return lines


def leaf_id_list(text):
    ids = (token.strip() for token in text.split(","))
    return list(dict.fromkeys(leaf_id for leaf_id in ids if leaf_id))


def phase_number_pair(arguments):
    try:
        phase_numbers = [int(argument) for argument in arguments]
    except ValueError:
        return None
    return phase_numbers if len(phase_numbers) == 2 else None


def given_flags(args):
    flags = {
        "--phase": args.phase is not None,
        "--running": args.running is not None,
        "--rolling": args.rolling,
        "--chains": args.chains,
        "--cap": args.cap is not None,
    }
    return {flag for flag, is_given in flags.items() if is_given}


def or_list(items):
    return f"{', '.join(items[:-1])}, or {items[-1]}"


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("lint", "status", "overlap", "shape", "mark", "numbers"), help=(
        "shape prints each detailed phase's waves, its longest chain, and its widest wave of tasks with disjoint files. "
        "The longest chain is the longest run of tasks each blocked by the one before, which is not the `chain:` line of `status --chains`. "
        "mark appends one line per event, with the current UTC time, to the phase's times-phase-<N>.log in the plan directory. "
        "numbers prints each phase's run numbers: closed tasks, active time, idle gaps, writers at once, reviews, and open findings"
    ))
    parser.add_argument("plan_dir", type=Path)
    parser.add_argument("arguments", nargs="*", help=(
        f"overlap: the two phase numbers; mark: one or more events, each {phase_times.EVENT_SHAPE}"
    ))
    parser.add_argument("--phase", type=int, help="status: report this phase instead of the first open one; shape and numbers: report this phase only")
    parser.add_argument("--running", type=leaf_id_list, help="status: comma-separated IDs of tasks in flight: writing, under review, or in a fix round, as in 2.1,2.3")
    parser.add_argument("--rolling", action="store_true", help=f"status: allow up to {WRITER_CAP} writers at once instead of a batch of {BATCH_CAP}")
    parser.add_argument("--chains", action="store_true", help=f"status, with --rolling: after the batch line, print a `chain:` line for each batch task that heads a chain of up to {CHAIN_CAP} same-file tasks; a chain's tasks go to one writer, and each counts as a task in flight in --running")
    parser.add_argument("--cap", type=int, metavar="N", help=f"status, with --rolling: at most N tasks in flight, 1 to {WRITER_CAP}, when two phases share the ten slots")
    args = parser.parse_args(argv[1:])
    if args.command == "overlap" and phase_number_pair(args.arguments) is None:
        parser.error("overlap takes two phase numbers, and only overlap takes them")
    if args.command not in ("overlap", "mark") and args.arguments:
        parser.error(f"{args.command} takes no phase numbers")
    refused_flags = REFUSED_FLAGS.get(args.command, ())
    if given_flags(args) & set(refused_flags):
        parser.error(f"{args.command} takes no {or_list(refused_flags)}")
    if args.chains and not args.rolling:
        parser.error("--chains needs --rolling")
    if args.cap is not None and not args.rolling:
        parser.error("--cap needs --rolling")
    if args.cap is not None and not 1 <= args.cap <= WRITER_CAP:
        parser.error(f"--cap takes 1 to {WRITER_CAP}")
    rolling_cap = WRITER_CAP if args.cap is None else args.cap
    try:
        if args.command == "lint":
            phases = load_phases(args.plan_dir)
            findings = lint_phases(args.plan_dir, phases, read_ledger(args.plan_dir), find_repo_root(args.plan_dir))
            for finding in findings:
                print(finding)
            errors = sum(finding.is_error for finding in findings)
            print("clean" if not errors else f"{errors} error(s)")
            return 1 if errors else 0
        if args.command == "overlap":
            lines = overlap_lines(args.plan_dir, *phase_number_pair(args.arguments))
            print("\n".join(lines) or "overlap: none")
            return 1 if lines else 0
        if args.command == "shape":
            print(shape(args.plan_dir, args.phase))
            return 0
        if args.command == "mark":
            print(mark(args.plan_dir, args.arguments))
            return 0
        if args.command == "numbers":
            print("\n".join(numbers(args.plan_dir, args.phase)))
            return 0
        print("\n".join(status(args.plan_dir, args.phase, args.running or [], args.rolling, args.chains, rolling_cap)))
        return 0
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
