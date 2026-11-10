import importlib.util
import os
import re
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "home/dot_agents/skills/implementation-plan-creator/scripts/phase_times.py"


def load_phase_times():
    spec = importlib.util.spec_from_file_location("phase_times", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PHASE_TIMES = load_phase_times()
START = datetime(2026, 1, 1, 9, 0, tzinfo=timezone.utc)


def at(minute):
    return (START + timedelta(minutes=minute)).strftime("%Y-%m-%dT%H:%M:%SZ")


def span(start_minute, end_minute, scope, kind="writer"):
    return [f"{at(start_minute)} start {kind} {scope}", f"{at(end_minute)} end {kind} {scope}"]


class RunTimesTest(unittest.TestCase):
    def temp_dir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def write_log(self, plan_dir, phase, lines):
        (plan_dir / f"times-phase-{phase}.log").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")

    def numbers_for(self, lines, phase=1):
        plan_dir = self.temp_dir()
        self.write_log(plan_dir, phase, lines)
        return PHASE_TIMES.time_numbers(plan_dir)[phase]

    def assert_refused(self, events, message, phase_numbers=(1, 2)):
        plan_dir = self.temp_dir()
        with self.assertRaisesRegex(ValueError, message):
            PHASE_TIMES.append_marks(plan_dir, events, phase_numbers, START)
        self.assertEqual(list(plan_dir.iterdir()), [])


class AppendMarksTest(RunTimesTest):
    def test_append_writes_ends_before_starts_at_the_given_time(self):
        plan_dir = self.temp_dir()
        now = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        lines = PHASE_TIMES.append_marks(plan_dir, ["start:writer:1/1.2", "end:writer:1/1.1", "start:other:1/cleanup"], [1], now)
        PHASE_TIMES.append_marks(plan_dir, ["end:other:1/cleanup"], [1], now + timedelta(minutes=1))

        self.assertEqual(lines, [
            "2026-01-02T03:04:05Z end writer 1/1.1",
            "2026-01-02T03:04:05Z start writer 1/1.2",
            "2026-01-02T03:04:05Z start other 1/cleanup",
        ])
        log = plan_dir / "times-phase-1.log"
        self.assertEqual(log.read_text(encoding="utf-8"), "".join(f"{line}\n" for line in lines) + "2026-01-02T03:05:05Z end other 1/cleanup\n")
        self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)

    def test_append_converts_an_aware_time_to_utc_and_refuses_a_naive_one(self):
        plan_dir = self.temp_dir()
        bangkok = timezone(timedelta(hours=7))
        lines = PHASE_TIMES.append_marks(plan_dir, ["start:other:1/setup"], [1], datetime(2026, 1, 1, 16, 0, tzinfo=bangkok))
        self.assertEqual(lines, ["2026-01-01T09:00:00Z start other 1/setup"])
        with self.assertRaisesRegex(ValueError, "aware time"):
            PHASE_TIMES.append_marks(plan_dir, ["end:other:1/setup"], [1], datetime(2026, 1, 1, 9, 5))

    def test_append_refuses_a_malformed_event(self):
        for event in ["start:writer", "begin:writer:1/1.1", "start:judge:1/1.1", "start:writer:1/../x", "start:writer:x/1.1", "start:writer:1/notes", ""]:
            with self.subTest(event=event):
                self.assert_refused(["start:writer:1/1.1", event], re.escape(f"{event!r} is not of the shape <start|end>:<writer|other>"))

    def test_append_refuses_an_unknown_phase(self):
        self.assert_refused(["start:writer:3/3.1"], "phase 3, which the plan does not have")

    def test_append_refuses_events_of_two_phases(self):
        self.assert_refused(["end:writer:1/1.1", "start:writer:2/2.1"], "phases 1, 2; one call marks one phase")

    def test_append_refuses_more_events_than_the_cap(self):
        cap = PHASE_TIMES.MARK_EVENT_CAP
        self.assert_refused([], "1 to 40 events, got 0")
        self.assert_refused(["start:other:1/part"] * (cap + 1), f"1 to 40 events, got {cap + 1}")
        lines = PHASE_TIMES.append_marks(self.temp_dir(), ["start:other:1/part"] * cap, [1], START)
        self.assertEqual(len(lines), cap)

    def test_append_refuses_a_symlinked_log(self):
        outside = self.temp_dir()
        target = outside / "kept.txt"
        target.write_text("kept\n", encoding="utf-8")
        missing = outside / "missing.txt"
        for link_target in [target, missing]:
            with self.subTest(target=link_target.name):
                plan_dir = self.temp_dir()
                (plan_dir / "times-phase-1.log").symlink_to(link_target)
                with self.assertRaisesRegex(ValueError, "symlink or not a regular file"):
                    PHASE_TIMES.append_marks(plan_dir, ["start:writer:1/1.1"], [1], START)
                self.assertTrue((plan_dir / "times-phase-1.log").is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), "kept\n")
        self.assertFalse(missing.exists())

    def test_append_refuses_a_log_that_is_not_a_regular_file(self):
        for make in [os.mkdir, os.mkfifo]:
            with self.subTest(kind=make.__name__):
                plan_dir = self.temp_dir()
                make(plan_dir / "times-phase-1.log")
                with self.assertRaisesRegex(ValueError, "symlink or not a regular file"):
                    PHASE_TIMES.append_marks(plan_dir, ["start:writer:1/1.1"], [1], START)


class TimeNumbersTest(RunTimesTest):
    def test_unreadable_and_unpaired_marks_are_skipped_and_counted(self):
        numbers = self.numbers_for([
            *span(0, 10, "1/1.1"),
            "not a mark",
            f"{at(3)} start writer 2/2.1",
            "2026-13-01T09:00:00Z start writer 1/1.2",
            f"{at(4)} start other 1/1.2",
            f"{at(6)} end writer 1/1.3",
            f"{at(8)} end other 1/1.1",
            f"{at(50)} end writer 1/1.4",
            f"{at(45)} start writer 1/1.4",
        ])
        self.assertEqual(numbers.skipped, 6)
        self.assertEqual(numbers.active_minutes, 15.0)
        self.assertEqual((numbers.long_gaps, numbers.long_minutes), (1, 35.0))

    def test_a_resumed_session_never_stretches_an_earlier_start(self):
        numbers = self.numbers_for([
            f"{at(0)} start writer 1/1.1",
            *span(30, 40, "1/1.1"),
        ])
        self.assertEqual(numbers.skipped, 1)
        self.assertEqual(numbers.active_minutes, 10.0)
        self.assertEqual(numbers.writers_at_once, 1.0)

    def test_reading_refuses_a_symlinked_or_oversized_log(self):
        outside = self.temp_dir()
        target = outside / "target.log"
        target.write_text("\n".join(span(0, 10, "1/1.1")) + "\n", encoding="utf-8")
        linked = self.temp_dir()
        (linked / "times-phase-1.log").symlink_to(target)
        oversized = self.temp_dir()
        (oversized / "times-phase-2.log").write_bytes(b"x" * (PHASE_TIMES.MAX_LOG_BYTES + 1))
        fifo = self.temp_dir()
        os.mkfifo(fifo / "times-phase-3.log")
        for plan_dir, message in [(linked, "times-phase-1.log is a symlink"), (oversized, "times-phase-2.log is over 1000000 bytes"), (fifo, "times-phase-3.log is a symlink or not a regular file")]:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                PHASE_TIMES.time_numbers(plan_dir)

    def test_gap_under_two_minutes_is_busy(self):
        numbers = self.numbers_for([*span(0, 10, "1/1.1"), *span(11, 20, "1/1.2", "other")])
        self.assertEqual(numbers.active_minutes, 20.0)
        self.assertEqual((numbers.idle_gaps, numbers.long_gaps, numbers.skipped), (0, 0, 0))

    def test_gap_of_two_to_fifteen_minutes_is_idle(self):
        numbers = self.numbers_for([*span(0, 10, "1/1.1"), *span(12, 20, "1/1.2"), *span(35, 40, "1/1.3")])
        self.assertEqual(numbers.active_minutes, 23.0)
        self.assertEqual((numbers.idle_gaps, numbers.idle_minutes), (2, 17.0))
        self.assertEqual((numbers.long_gaps, numbers.long_minutes), (0, 0.0))

    def test_gap_over_fifteen_minutes_is_long(self):
        numbers = self.numbers_for([*span(0, 10, "1/1.1"), *span(26, 30, "1/ship", "other")])
        self.assertEqual(numbers.active_minutes, 14.0)
        self.assertEqual((numbers.idle_gaps, numbers.idle_minutes), (0, 0.0))
        self.assertEqual((numbers.long_gaps, numbers.long_minutes), (1, 16.0))

    def test_writers_at_once_is_writer_time_over_writer_union(self):
        numbers = self.numbers_for([*span(0, 10, "1/1.1"), *span(0, 10, "1/1.2"), *span(5, 15, "1/1.3"), *span(0, 40, "1/setup", "other")])
        self.assertEqual(numbers.writers_at_once, 2.0)
        self.assertEqual(numbers.active_minutes, 40.0)
        self.assertIsNone(self.numbers_for(span(0, 10, "1/part", "other")).writers_at_once)

    def test_two_phases_split_their_shared_minutes(self):
        plan_dir = self.temp_dir()
        self.write_log(plan_dir, 1, span(0, 60, "1/1.1"))
        self.write_log(plan_dir, 2, span(40, 100, "2/2.1"))
        numbers = PHASE_TIMES.time_numbers(plan_dir)
        self.assertEqual((numbers[1].active_minutes, numbers[2].active_minutes), (50.0, 50.0))

    def test_a_zero_length_span_adds_no_busy_time(self):
        plan_dir = self.temp_dir()
        self.write_log(plan_dir, 1, [*span(0, 0, "1/1.1"), *span(10, 20, "1/1.2")])
        self.write_log(plan_dir, 2, span(30, 90, "2/2.1"))
        numbers = PHASE_TIMES.time_numbers(plan_dir)
        self.assertEqual(numbers[1].active_minutes, 10.0)
        self.assertEqual((numbers[1].idle_gaps, numbers[1].idle_minutes), (1, 10.0))
        self.assertEqual(numbers[2].active_minutes, 60.0)

    def test_phase_without_a_log_has_no_entry(self):
        plan_dir = self.temp_dir()
        self.write_log(plan_dir, 2, span(0, 10, "2/2.1"))
        (plan_dir / "times-phase-notes.log").write_text("ignored\n", encoding="utf-8")
        numbers = PHASE_TIMES.time_numbers(plan_dir)
        self.assertEqual(list(numbers), [2])
        self.assertEqual(PHASE_TIMES.time_numbers(self.temp_dir()), {})


if __name__ == "__main__":
    unittest.main()
