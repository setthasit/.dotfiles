"""Append a plan run's time marks and measure each phase's time from them."""

import errno
import os
import re
import stat
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

MARK_KINDS = ("writer", "other")
MARK_LABELS = ("setup", "part", "cleanup", "ship")
MARK_EVENT_CAP = 40
MAX_LOG_BYTES = 1_000_000
IDLE_FLOOR = timedelta(minutes=2)
IDLE_CEILING = timedelta(minutes=15)
LOG_MODE = 0o600
TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
MINUTE = timedelta(minutes=1)
START_EDGE, END_EDGE = 0, 1
NOT_REGULAR_ERRORS = {errno.ELOOP, errno.EISDIR, errno.ENXIO}

KIND = "|".join(MARK_KINDS)
LABEL = rf"\d+\.\d+|{'|'.join(MARK_LABELS)}"
EVENT_SHAPE = f"<start|end>:<{KIND}>:<phase>/<task ID or {', '.join(MARK_LABELS)}>"
EVENT = re.compile(rf"(start|end):({KIND}):(\d+)/({LABEL})", re.ASCII)
LOG_LINE = re.compile(rf"(\d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (start|end) ({KIND}) (\d+)/({LABEL})", re.ASCII)
LOG_NAME = re.compile(r"times-phase-(\d+)\.log", re.ASCII)


@dataclass(frozen=True)
class Mark:
    action: str
    kind: str
    phase: int
    label: str


@dataclass
class TimeNumbers:
    active_minutes: float = 0.0
    idle_gaps: int = 0
    idle_minutes: float = 0.0
    long_gaps: int = 0
    long_minutes: float = 0.0
    writers_at_once: Optional[float] = None
    skipped: int = 0


def log_path(plan_dir, phase):
    return Path(plan_dir) / f"times-phase-{phase}.log"


def parse_event(event):
    match = EVENT.fullmatch(event)
    if not match:
        raise ValueError(f"mark event {event!r} is not of the shape {EVENT_SHAPE}")
    return Mark(match[1], match[2], int(match[3]), match[4])


def checked_marks(events, phase_numbers):
    if not 1 <= len(events) <= MARK_EVENT_CAP:
        raise ValueError(f"mark takes 1 to {MARK_EVENT_CAP} events, got {len(events)}")
    marks = [parse_event(event) for event in events]
    phases = sorted({mark.phase for mark in marks})
    if len(phases) > 1:
        raise ValueError(f"mark events name phases {', '.join(map(str, phases))}; one call marks one phase")
    if phases[0] not in phase_numbers:
        raise ValueError(f"mark events name phase {phases[0]}, which the plan does not have")
    return marks


def open_regular_file(path, flags):
    try:
        descriptor = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, LOG_MODE)
    except OSError as error:
        if error.errno in NOT_REGULAR_ERRORS:
            raise ValueError(f"{path} is a symlink or not a regular file") from error
        raise
    if not stat.S_ISREG(os.fstat(descriptor).st_mode):
        os.close(descriptor)
        raise ValueError(f"{path} is a symlink or not a regular file")
    return descriptor


def append_marks(plan_dir: Path, events: Sequence[str], phase_numbers: Collection[int], now: datetime) -> list[str]:
    if now.utcoffset() is None:
        raise ValueError("mark needs an aware time")
    marks = checked_marks(events, phase_numbers)
    stamp = now.astimezone(timezone.utc).strftime(TIME_FORMAT)
    ordered = [mark for mark in marks if mark.action == "end"] + [mark for mark in marks if mark.action == "start"]
    lines = [f"{stamp} {mark.action} {mark.kind} {mark.phase}/{mark.label}" for mark in ordered]
    data = "".join(f"{line}\n" for line in lines).encode("utf-8")
    descriptor = open_regular_file(log_path(plan_dir, marks[0].phase), os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    try:
        written = os.write(descriptor, data)
    finally:
        os.close(descriptor)
    if written != len(data):
        raise OSError(f"wrote {written} of {len(data)} bytes to the times log of phase {marks[0].phase}")
    return lines


def read_log(path):
    descriptor = open_regular_file(path, os.O_RDONLY)
    with os.fdopen(descriptor, "rb") as log:
        data = log.read(MAX_LOG_BYTES + 1)
    if len(data) > MAX_LOG_BYTES:
        raise ValueError(f"{path} is over {MAX_LOG_BYTES} bytes")
    return data.decode("utf-8", errors="replace").splitlines()


def parse_log_line(line, phase):
    match = LOG_LINE.fullmatch(line)
    if not match or int(match[4]) != phase:
        return None
    try:
        time = datetime.strptime(match[1], TIME_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return time, Mark(match[2], match[3], phase, match[5])


def paired_spans(lines, phase):
    timed_marks = []
    skipped = 0
    for line in lines:
        parsed = parse_log_line(line, phase)
        if parsed:
            timed_marks.append(parsed)
        else:
            skipped += 1
    open_starts = defaultdict(list)
    spans = []
    for time, mark in sorted(timed_marks, key=lambda timed: timed[0]):
        key = (mark.kind, mark.label)
        if mark.action == "start":
            open_starts[key].append(time)
        elif open_starts[key]:
            spans.append((mark.kind, open_starts[key].pop(), time))
        else:
            skipped += 1
    skipped += sum(len(starts) for starts in open_starts.values())
    return spans, skipped


def union(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def total_minutes(durations):
    return sum(durations, timedelta()) / MINUTE


def busy_and_gaps(spans):
    busy, idle_gaps, long_gaps = [], [], []
    for start, end in union((start, end) for _, start, end in spans):
        if not busy:
            busy.append([start, end])
            continue
        gap = start - busy[-1][1]
        if gap < IDLE_FLOOR:
            busy[-1][1] = end
            continue
        busy.append([start, end])
        if gap <= IDLE_CEILING:
            idle_gaps.append(gap)
        else:
            long_gaps.append(gap)
    return busy, idle_gaps, long_gaps


def writers_at_once(spans):
    writer_spans = [(start, end) for kind, start, end in spans if kind == "writer"]
    writer_union = total_minutes(end - start for start, end in union(writer_spans))
    if writer_union == 0:
        return None
    return total_minutes(end - start for start, end in writer_spans) / writer_union


def shared_active_minutes(busy_by_phase):
    edges = sorted(
        (time, edge, phase)
        for phase, busy in busy_by_phase.items()
        for start, end in busy
        for time, edge in ((start, START_EDGE), (end, END_EDGE))
    )
    active = {phase: timedelta() for phase in busy_by_phase}
    busy_now = set()
    previous = None
    for time, edge, phase in edges:
        for busy_phase in busy_now:
            active[busy_phase] += (time - previous) / len(busy_now)
        if edge == START_EDGE:
            busy_now.add(phase)
        else:
            busy_now.discard(phase)
        previous = time
    return {phase: duration / MINUTE for phase, duration in active.items()}


def time_numbers(plan_dir: Path) -> dict[int, TimeNumbers]:
    numbers = {}
    busy_by_phase = {}
    for path in sorted(Path(plan_dir).glob("times-phase-*.log")):
        name = LOG_NAME.fullmatch(path.name)
        if not name:
            continue
        phase = int(name[1])
        spans, skipped = paired_spans(read_log(path), phase)
        busy, idle_gaps, long_gaps = busy_and_gaps(spans)
        busy_by_phase[phase] = busy
        numbers[phase] = TimeNumbers(
            idle_gaps=len(idle_gaps),
            idle_minutes=total_minutes(idle_gaps),
            long_gaps=len(long_gaps),
            long_minutes=total_minutes(long_gaps),
            writers_at_once=writers_at_once(spans),
            skipped=skipped,
        )
    for phase, minutes in shared_active_minutes(busy_by_phase).items():
        numbers[phase].active_minutes = minutes
    return numbers
