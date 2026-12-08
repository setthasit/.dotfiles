import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "home/dot_agents/skills/implementation-plan-creator/scripts/executable_plan_check.py"


def load_plan_check():
    if str(SCRIPT.parent) not in sys.path:
        sys.path.insert(0, str(SCRIPT.parent))
    spec =importlib.util.spec_from_file_location("plan_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PLAN_CHECK = load_plan_check()

REQUIREMENTS = """\
## Requirements — specify now

### R1: Export
#### S1: Happy path
#### S2: Empty list
"""

OUTLINE = "# Phase {n}: Later\n\nStatus: outline\n\n## Goal\n\nLater work.\n\n**Serves**: R1.S2\n"


def leaf(leaf_id, done=False, blocked_by="none", files=None, serves="R1.S1", extra=()):
    return {"id": leaf_id, "done": done, "blocked_by": blocked_by, "files": files or f"modify `src/{leaf_id}.py`", "serves": serves, "extra": extra}


def checkbox_lines(leaves):
    lines, parent = [], None
    for item in leaves:
        task_number = item["id"].split(".")[0]
        if task_number != parent:
            lines.append(f"- [ ] Task {task_number}: Group {task_number}")
            parent = task_number
        lines.append(f"  - [{'x' if item['done'] else ' '}] {item['id']}: Do {item['id']}")
    return lines


def detail_lines(item):
    return [
        f"#### {item['id']}: Do {item['id']}",
        f"Serves: {item['serves']}",
        f"Files: {item['files']}",
        f"Blocked by: {item['blocked_by']}",
        *item["extra"],
        "Read first: `src/x.py:1` (pattern)",
        "Change: do it",
        "Done when: `test_x` passes",
        "",
    ]


def phase_text(leaves, parts=None, number=1):
    """`parts` lists (ends_with, leaf count) per part heading. None writes no part headings."""
    lines = ["## Tasks", ""]
    if parts is None:
        lines += checkbox_lines(leaves)
    else:
        cursor = 0
        for index, (ends_with, count) in enumerate(parts, 1):
            lines.append(f"### Part {number}.{index}: Part {index}")
            if ends_with:
                lines.append(f"Ends with: {ends_with}")
            lines += checkbox_lines(leaves[cursor:cursor + count])
            cursor += count
    lines += ["", "## Implementation Details", ""]
    for item in leaves:
        lines += detail_lines(item)
    return "\n".join(lines) + "\n"


class PlanCheckTest(unittest.TestCase):
    def temp_dir(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def plan(self, files, plan_dir=None):
        plan_dir = plan_dir or self.temp_dir()
        files = {"requirements.md": REQUIREMENTS, **files}
        for name, text in files.items():
            if text is not None:
                (plan_dir / name).write_text(text, encoding="utf-8")
        return plan_dir

    def run_script(self, command, plan_dir, *extra):
        result = subprocess.run([sys.executable, str(SCRIPT), command, str(plan_dir), *extra], capture_output=True, text=True)
        return result.returncode, result.stdout + result.stderr

    def assert_lint_error(self, files, expected):
        code, output = self.run_script("lint", self.plan(files))
        self.assertEqual(code, 1, output)
        self.assertIn(expected, output)

    def status_output(self, files):
        code, output = self.run_script("status", self.plan(files))
        self.assertEqual(code, 0, output)
        return output


class LintTest(PlanCheckTest):
    def test_clean_plan_passes(self):
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1"), leaf("1.2", blocked_by="1.1 (uses its helper)")])}))
        self.assertEqual(code, 0, output)
        self.assertIn("clean", output)

    def test_missing_detail_line_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1")]).replace("Change: do it\n", "")}, "1.1 has no `Change:` line")

    def test_fenced_snippet_does_not_end_the_details(self):
        snippet = "Change: do it\n```python\n# a comment inside a snippet\n```\n"
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1")]).replace("Change: do it\n", snippet)}))
        self.assertEqual(code, 0, output)

    def test_tilde_fence_does_not_end_the_details(self):
        snippet = "Change: do it\n~~~\n# retry\n~~~\n"
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1")]).replace("Change: do it\n", snippet)}))
        self.assertEqual(code, 0, output)

    def test_unknown_blocker_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1", blocked_by="9.9")])}, "blocked by unknown task 9.9")

    def test_self_blocker_is_reported_once(self):
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1", blocked_by="1.1")])}))
        self.assertEqual(code, 1, output)
        self.assertIn("1.1 is blocked by itself", output)
        self.assertNotIn("cycle", output)

    def test_blocker_cycle_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1", blocked_by="1.2"), leaf("1.2", blocked_by="1.1")])}, "`Blocked by` cycle")

    def test_blocked_by_prose_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1", blocked_by="the schema task")])}, "neither `none` nor task IDs")

    def test_files_without_path_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1", files="this plan")])}, "names no `backticked` path")

    def test_files_with_line_number_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1", files="modify `src/a.py:10`")])}, "carries a line number")

    def test_files_path_outside_the_repo_fails(self):
        for path in ("~/x", "../x", "a/../../x", "../*.py", "~/notes/*.md"):
            with self.subTest(path=path):
                expected = f"1.1 `Files:` path {path} leaves the repo: write it repo-relative"
                self.assert_lint_error({"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`")])}, expected)

    def test_files_path_that_stays_in_the_repo_passes(self):
        for path in ("./src/a.py", "src/*.py", "app/[id]/*.tsx", ".", "src/a~.py"):
            with self.subTest(path=path):
                self.assertEqual(self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`")])})), (0, "clean\n"))

    def test_unknown_scenario_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1", serves="R2.S1")])}, "R2.S1, absent from requirements.md")

    def test_infra_with_reason_passes(self):
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1", serves="infra (shared helper)")])}))
        self.assertEqual(code, 0, output)

    def test_missing_requirements_only_warns(self):
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1")]), "requirements.md": None}))
        self.assertEqual(code, 0, output)
        self.assertIn("warn: missing: `Serves` IDs not checked", output)

    def test_malformed_checkbox_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1")]).replace("  - [ ] 1.1:", "  - [X] 1.1:")}, "checkbox the executor cannot parse")

    def test_duplicate_task_id_fails(self):
        text = phase_text([leaf("1.1")]).replace("  - [ ] 1.1: Do 1.1", "  - [ ] 1.1: Do 1.1\n  - [ ] 1.1: Again")
        code, output = self.run_script("lint", self.plan({"plan.md": text}))
        self.assertEqual(code, 1, output)
        self.assertIn("task ID 1.1 appears twice", output)
        self.assertNotIn("has no leaf tasks", output)

    def test_parent_without_leaves_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1")]).replace("## Implementation", "- [ ] Task 2: Empty\n\n## Implementation")}, "Task 2 has no leaf tasks under it")

    def test_details_without_checkbox_fails(self):
        text = phase_text([leaf("1.1")]) + "\n".join(detail_lines(leaf("1.2")))
        self.assert_lint_error({"plan.md": text}, "details for 1.2, which has no checkbox")

    def test_eleven_leaves_without_parts_fail(self):
        self.assert_lint_error({"plan.md": phase_text([leaf(f"1.{n}") for n in range(1, 12)])}, "11 leaf tasks need `### Part` headings")

    def test_part_of_eleven_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf(f"1.{n}") for n in range(1, 12)], parts=[("done", 11)])}, "part 1.1 holds 11 leaf tasks")

    def test_five_parts_pass(self):
        text = phase_text([leaf(f"{n}.1") for n in range(1, 6)], parts=[(name, 1) for name in "abcde"])
        code, output = self.run_script("lint", self.plan({"plan.md": text}))
        self.assertEqual(code, 0, output)
        self.assertIn("clean", output)

    def test_part_without_ends_with_fails(self):
        self.assert_lint_error({"plan.md": phase_text([leaf("1.1")], parts=[(None, 1)])}, "part 1.1 has no `Ends with:` line")

    def test_misnumbered_part_fails(self):
        text = phase_text([leaf("1.1")], parts=[("a", 1)]).replace("### Part 1.1:", "### Part 2.1:")
        self.assert_lint_error({"plan.md": text}, "part 2.1 should be numbered 1.1")

    def test_leaf_before_first_part_fails(self):
        text = phase_text([leaf("1.1"), leaf("2.1")], parts=[("a", 1), ("b", 1)]).replace("### Part 1.1: Part 1\nEnds with: a\n", "")
        self.assert_lint_error({"plan.md": text}, "1.1 sits before the first part heading")

    def test_blocker_in_later_part_fails(self):
        text = phase_text([leaf("1.1", blocked_by="2.1"), leaf("2.1")], parts=[("a", 1), ("b", 1)])
        self.assert_lint_error({"plan.md": text}, "1.1 is blocked by 2.1 in a later part")

    def test_outline_with_tasks_fails(self):
        self.assert_lint_error({"phase-1-x.md": OUTLINE.format(n=1) + phase_text([leaf("1.1")])}, "outline holds tasks")

    def test_outline_without_serves_fails(self):
        outline = OUTLINE.format(n=2).replace("**Serves**: R1.S2\n", "")
        self.assert_lint_error({"phase-1-x.md": phase_text([leaf("1.1")]), "phase-2-y.md": outline}, "outline has no **Serves** line")

    def test_second_detailed_phase_only_warns(self):
        code, output = self.run_script("lint", self.plan({"phase-1-x.md": phase_text([leaf("1.1")]), "phase-2-y.md": phase_text([leaf("1.1")], number=2)}))
        self.assertEqual(code, 0, output)
        self.assertIn("warn: detailed before phase 1 shipped", output)

    def test_phase_file_without_description_is_read(self):
        code, output = self.run_script("lint", self.plan({"phase-1.md": phase_text([leaf("1.1")])}))
        self.assertEqual(code, 0, output)

    def test_unparsable_phase_name_exits_2(self):
        code, output = self.run_script("lint", self.plan({"phase-one.md": phase_text([leaf("1.1")])}))
        self.assertEqual(code, 2, output)
        self.assertIn("phase-one.md is not named", output)

    def test_plan_and_phase_files_together_exit_2(self):
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text([leaf("1.1")]), "phase-1-x.md": phase_text([leaf("1.1")])}))
        self.assertEqual(code, 2, output)
        self.assertIn("one shape or the other", output)

    def test_duplicate_phase_number_exits_2(self):
        code, output = self.run_script("lint", self.plan({"phase-1-a.md": phase_text([leaf("1.1")]), "phase-1-b.md": phase_text([leaf("1.1")])}))
        self.assertEqual(code, 2, output)
        self.assertIn("two files claim one phase number", output)

    def test_empty_directory_exits_2(self):
        code, output = self.run_script("lint", self.plan({}))
        self.assertEqual(code, 2, output)
        self.assertIn("no plan.md or phase-*.md", output)


class StatusTest(PlanCheckTest):
    BRANCH = "## Phase started — phase 1 — branch feat/x\n"

    def test_batch_skips_blocked_and_overlapping_leaves(self):
        leaves = [
            leaf("1.1", files="modify `src/a.py`"),
            leaf("1.2", files="modify `./src/a.py`"),
            leaf("1.3", blocked_by="1.1"),
            leaf("1.4"),
            leaf("1.5"),
            leaf("1.6"),
        ]
        output = self.status_output({"plan.md": phase_text(leaves)})
        self.assertIn("phase 1  plan.md  open  0/6", output)
        self.assertIn("state: run-part", output)
        self.assertIn("part: whole phase  0/6  ends after 1.6, then ship", output)
        self.assertIn("ready: 1.1 1.2 1.4 1.5 1.6", output)
        self.assertIn("batch: 1.1 1.4 1.5\n", output)
        self.assertIn("branch: none yet", output)

    def test_batch_stops_at_three(self):
        output = self.status_output({"plan.md": phase_text(self.disjoint_leaves(4))})
        self.assertIn("ready: 1.1 1.2 1.3 1.4\n", output)
        self.assertIn("batch: 1.1 1.2 1.3\n", output)

    def test_rolling_batch_stops_at_the_writer_cap(self):
        code, output = self.run_script("status", self.plan({"plan.md": phase_text(self.disjoint_leaves(11))}), "--rolling")
        self.assertEqual(code, 0, output)
        self.assertIn("batch: 1.1 1.2 1.3 1.4 1.5 1.6 1.7 1.8 1.9 1.10\n", output)

    def test_batch_stays_inside_the_current_part(self):
        text = phase_text([leaf("1.1"), leaf("2.1")], parts=[("a", 1), ("b", 1)])
        output = self.status_output({"plan.md": text})
        self.assertIn("part: 1.1  0/1  ends after 1.1, then handoff", output)
        self.assertIn("batch: 1.1\n", output)

    def test_leaf_without_paths_runs_alone(self):
        text = phase_text([leaf("1.1"), leaf("1.2")]).replace("Files: modify `src/1.1.py`", "Files: none")
        self.assertIn("batch: 1.1\n", self.status_output({"plan.md": text}))

    def disjoint_leaves(self, count):
        return [leaf(f"1.{n}") for n in range(1, count + 1)]

    def rolling_status(self, text, running):
        code, output = self.run_script("status", self.plan({"plan.md": text}), "--rolling", "--running", running)
        self.assertEqual(code, 0, output)
        return output

    def test_running_leaves_take_slots_from_the_batch_of_three(self):
        plan_dir = self.plan({"plan.md": phase_text(self.disjoint_leaves(5))})
        for running, batch in (("1.1", "1.2 1.3"), ("1.1,1.2,1.3", "none")):
            with self.subTest(running=running):
                code, output = self.run_script("status", plan_dir, "--running", running)
                self.assertEqual(code, 0, output)
                self.assertIn(f"batch: {batch}\n", output)

    def test_rolling_releases_dependencies_while_independent_tasks_are_running(self):
        leaves = [
            leaf("1.1"),
            leaf("1.2"),
            leaf("1.3"),
            leaf("1.4", blocked_by="1.1"),
            leaf("1.5", blocked_by="1.4"),
        ]
        plan_dir = self.plan({"plan.md": phase_text(leaves), "progress.md": self.BRANCH})
        phase_file = plan_dir / "plan.md"
        code, output = self.run_script("status", plan_dir, "--rolling")
        self.assertEqual(code, 0, output)
        self.assertIn("batch: 1.1 1.2 1.3\n", output)

        leaves[0]["done"] = True
        phase_file.write_text(phase_text(leaves))
        code, output = self.run_script("status", plan_dir, "--rolling", "--running", "1.2,1.3")
        self.assertEqual(code, 0, output)
        self.assertIn("batch: 1.4\n", output)

        leaves[3]["done"] = True
        phase_file.write_text(phase_text(leaves))
        code, output = self.run_script("status", plan_dir, "--rolling", "--running", "1.2,1.3")
        self.assertEqual(code, 0, output)
        self.assertIn("batch: 1.5\n", output)

    def test_running_leaves_and_their_paths_are_skipped(self):
        leaves = [
            leaf("1.1", files="modify `src/a.py`"),
            leaf("1.2", files="modify `./src/a.py`"),
            leaf("1.3", blocked_by="1.1"),
            leaf("1.4"),
            leaf("1.5"),
        ]
        output = self.rolling_status(phase_text(leaves), "1.1")
        self.assertIn("ready: 1.2 1.4 1.5\n", output)
        self.assertIn("batch: 1.4 1.5\n", output)

    def test_batch_fills_only_free_slots(self):
        output = self.rolling_status(phase_text(self.disjoint_leaves(12)), "1.1,1.2,1.3,1.4,1.5,1.6,1.7")
        self.assertIn("ready: 1.8 1.9 1.10 1.11 1.12\n", output)
        self.assertIn("batch: 1.8 1.9 1.10\n", output)

    def test_ten_running_leaves_leave_no_slot(self):
        output = self.rolling_status(phase_text(self.disjoint_leaves(11)), ",".join(f"1.{n}" for n in range(1, 11)))
        self.assertIn("ready: 1.11\n", output)
        self.assertIn("batch: none\n", output)

    def test_repeated_running_id_takes_one_slot(self):
        output = self.rolling_status(phase_text(self.disjoint_leaves(11)), " 1.1, 1.1 ,")
        self.assertIn("batch: 1.2 1.3 1.4 1.5 1.6 1.7 1.8 1.9 1.10\n", output)

    def test_unknown_running_id_exits_2(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1", done=True), leaf("1.2")])})
        for running in ("9.9", "1.1"):
            with self.subTest(running=running):
                code, output = self.run_script("status", plan_dir, "--rolling", "--running", f"1.2,{running}")
                self.assertEqual(code, 2, output)
                self.assertIn(f"error: --running names {running}", output)

    def test_leaf_without_paths_waits_while_others_run(self):
        text = phase_text([leaf("1.1"), leaf("1.2"), leaf("1.3")]).replace("Files: modify `src/1.2.py`", "Files: none")
        output = self.rolling_status(text, "1.1")
        self.assertIn("ready: 1.2 1.3\n", output)
        self.assertIn("batch: none\n", output)

    def test_running_leaf_without_paths_runs_alone(self):
        text = phase_text([leaf("1.1"), leaf("1.2")]).replace("Files: modify `src/1.1.py`", "Files: none")
        output = self.rolling_status(text, "1.1")
        self.assertIn("ready: 1.2\n", output)
        self.assertIn("batch: none\n", output)

    def test_nothing_ready_while_tasks_run_says_so(self):
        output = self.rolling_status(phase_text([leaf("1.1"), leaf("1.2", blocked_by="1.1")]), "1.1")
        self.assertIn("ready: none: open tasks are running or wait on blockers that are not done\n", output)
        self.assertIn("batch: none\n", output)

    def chain_of(self, leaf_ids, files="modify `src/chain.py`"):
        blockers = ["none", *leaf_ids[:-1]]
        return [leaf(leaf_id, blocked_by=blocker, files=files) for leaf_id, blocker in zip(leaf_ids, blockers)]

    def chain_status(self, text, *extra):
        code, output = self.run_script("status", self.plan({"plan.md": text}), "--rolling", "--chains", *extra)
        self.assertEqual(code, 0, output)
        return output

    def test_chain_of_same_file_tasks_is_printed(self):
        output = self.chain_status(phase_text([leaf("1.1"), *self.chain_of(["2.1", "2.2", "2.3"])]))
        self.assertIn("ready: 1.1 2.1\n", output)
        self.assertTrue(output.endswith("batch: 1.1 2.1\nchain: 2.1 2.2 2.3\n"), output)

    def test_chain_stops_at_three(self):
        output = self.chain_status(phase_text(self.chain_of(["2.1", "2.2", "2.3", "2.4"])))
        self.assertTrue(output.endswith("batch: 2.1\nchain: 2.1 2.2 2.3\n"), output)

    def test_task_with_two_blockers_is_not_chained(self):
        leaves = [leaf("1.1"), *self.chain_of(["2.1", "2.2"])]
        leaves[2]["blocked_by"] = "2.1, 1.1"
        output = self.chain_status(phase_text(leaves))
        self.assertIn("batch: 1.1 2.1\n", output)
        self.assertNotIn("chain:", output)

    def test_task_with_other_files_is_not_chained(self):
        for files in ("modify `src/chain.py`, `src/other.py`", "modify `src/other.py`"):
            with self.subTest(files=files):
                leaves = self.chain_of(["2.1", "2.2"])
                leaves[1]["files"] = files
                output = self.chain_status(phase_text(leaves))
                self.assertIn("batch: 2.1\n", output)
                self.assertNotIn("chain:", output)

    def test_chain_leaves_take_free_slots(self):
        running = "2.1,2.2,2.3"
        cases = (
            (7, "batch: 1.1 2.4 2.5 2.6 2.7\nchain: 1.1 1.2 1.3\n"),
            (8, "batch: 1.1 2.4 2.5 2.6 2.7 2.8\nchain: 1.1 1.2\n"),
            (9, "batch: 1.1 2.4 2.5 2.6 2.7 2.8 2.9\n"),
        )
        for disjoint_count, expected in cases:
            with self.subTest(disjoint_count=disjoint_count):
                disjoint = [leaf(f"2.{n}") for n in range(1, disjoint_count + 1)]
                output = self.chain_status(phase_text([*self.chain_of(["1.1", "1.2", "1.3"]), *disjoint]), "--running", running)
                self.assertIn(expected, output)
                self.assertEqual(output.count("chain:"), expected.count("chain:"), output)

    def test_chains_needs_rolling(self):
        plan_dir = self.plan({"plan.md": phase_text(self.chain_of(["2.1", "2.2"]))})
        for extra in ((), ("--running", "2.1")):
            with self.subTest(extra=extra):
                code, output = self.run_script("status", plan_dir, "--chains", *extra)
                self.assertEqual(code, 2, output)
                self.assertIn("--chains needs --rolling", output)

    def test_cap_limits_the_rolling_batch(self):
        plan_dir = self.plan({"plan.md": phase_text(self.disjoint_leaves(6))})
        cases = (((), "1.1 1.2 1.3 1.4"), (("--running", "1.1,1.2"), "1.3 1.4"), (("--running", "1.1,1.2,1.3,1.4"), "none"))
        for extra, batch in cases:
            with self.subTest(extra=extra):
                code, output = self.run_script("status", plan_dir, "--rolling", "--cap", "4", *extra)
                self.assertEqual(code, 0, output)
                self.assertIn(f"batch: {batch}\n", output)

    def test_cap_needs_rolling_and_stays_within_ten(self):
        plan_dir = self.plan({"plan.md": phase_text(self.disjoint_leaves(2))})
        cases = (
            ("status", ("--cap", "3"), "--cap needs --rolling"),
            ("status", ("--rolling", "--cap", "0"), "--cap takes 1 to 10"),
            ("status", ("--rolling", "--cap", "11"), "--cap takes 1 to 10"),
            ("shape", ("--cap", "3"), "shape takes no --running, --rolling, --chains, or --cap"),
        )
        for command, extra, message in cases:
            with self.subTest(command=command, extra=extra):
                code, output = self.run_script(command, plan_dir, *extra)
                self.assertEqual(code, 2, output)
                self.assertIn(message, output)

    def test_status_without_chains_prints_no_chain_line(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1"), *self.chain_of(["2.1", "2.2", "2.3"])])})
        _, with_chains = self.run_script("status", plan_dir, "--rolling", "--chains")
        for extra in ((), ("--rolling",), ("--running", "1.1"), ("--rolling", "--running", "1.1")):
            with self.subTest(extra=extra):
                code, output = self.run_script("status", plan_dir, *extra)
                self.assertEqual(code, 0, output)
                self.assertNotIn("chain:", output)
        _, without_chains = self.run_script("status", plan_dir, "--rolling")
        self.assertEqual(with_chains, without_chains + "chain: 2.1 2.2 2.3\n")

    def test_running_chain_leaves_hold_their_paths(self):
        leaves = [*self.chain_of(["1.1", "1.2"]), leaf("1.3", files="modify `src/chain.py`"), leaf("1.4")]
        output = self.chain_status(phase_text(leaves), "--running", "1.1,1.2")
        self.assertIn("ready: 1.3 1.4\n", output)
        self.assertTrue(output.endswith("batch: 1.4\n"), output)

    def test_finished_part_moves_on_and_asks_for_part_review(self):
        text = phase_text([leaf("1.1", done=True), leaf("2.1")], parts=[("a", 1), ("b", 1)])
        output = self.status_output({"plan.md": text, "progress.md": self.BRANCH + "## 1/1.1 — done — abc1234\n"})
        self.assertIn("phase 1  plan.md  open  1/2  part 1.1 1/1  part 1.2 0/1", output)
        self.assertIn("part: 1.2  0/1  ends after 2.1, then ship", output)
        self.assertIn("branch: feat/x", output)
        self.assertIn("part 1.1 has every task [x] and no `## Handoff`: run its part boundary before any next-part dispatch", output)

    def test_recorded_handoff_clears_the_attention(self):
        text = phase_text([leaf("1.1", done=True), leaf("2.1")], parts=[("a", 1), ("b", 1)])
        ledger = self.BRANCH + "## Handoff — part 1.1 done — branch feat/x — abc1234 — next: part 1.2, task 1/2.1\n"
        output = self.status_output({"plan.md": text, "progress.md": ledger})
        self.assertIn("part: 1.2  0/1", output)
        self.assertNotIn("attention", output)

    def test_complete_phase_without_ship_entries_asks(self):
        output = self.status_output({"plan.md": phase_text([leaf("1.1", done=True)]), "progress.md": self.BRANCH})
        self.assertIn("phase 1  plan.md  complete, not shipped  1/1", output)
        self.assertIn("state: ask-shipped", output)

    def test_missing_branch_comes_before_the_ship_states(self):
        output = self.status_output({"plan.md": phase_text([leaf("1.1", done=True)]), "progress.md": "## Ship started — phase 1\n"})
        self.assertIn("state: ask-branch", output)

    def test_shipped_phase_hands_over_to_the_outline(self):
        ledger = self.BRANCH + "## Shipped — phase 1 — pushed — abc1234\n"
        output = self.status_output({"phase-1-x.md": phase_text([leaf("1.1", done=True)]), "phase-2-y.md": OUTLINE.format(n=2), "progress.md": ledger})
        self.assertIn("phase 1  phase-1-x.md  shipped  1/1", output)
        self.assertIn("phase 2  phase-2-y.md  outline", output)
        self.assertIn("current: phase 2", output)
        self.assertIn("state: detail-outline", output)

    def test_every_phase_shipped_is_done(self):
        ledger = self.BRANCH + "## Shipped — phase 1 — pushed — abc1234\n"
        self.assertIn("state: done", self.status_output({"plan.md": phase_text([leaf("1.1", done=True)]), "progress.md": ledger}))

    def test_done_tasks_without_phase_started_ask_for_branch(self):
        self.assertIn("state: ask-branch", self.status_output({"plan.md": phase_text([leaf("1.1", done=True), leaf("1.2")])}))

    def test_lint_errors_surface_as_attention(self):
        output = self.status_output({"plan.md": phase_text([leaf("1.1", blocked_by="9.9"), leaf("1.2")])})
        self.assertIn("lint: 1 error(s)", output)
        self.assertIn("ready: 1.2", output)


class RepoBoundaryTest(PlanCheckTest):
    def bare_repo(self):
        root = self.temp_dir()
        repo, outside = root / "repo", root / "outside"
        (repo / "src").mkdir(parents=True)
        outside.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / ".plans/feature").mkdir(parents=True)
        return repo, outside

    def repo_plan(self, files):
        repo, outside = self.bare_repo()
        (repo / "out").symlink_to(outside, target_is_directory=True)
        (repo / "inner").symlink_to(repo / "src", target_is_directory=True)
        (outside / "secret.py").write_text("", encoding="utf-8")
        (repo / "links").mkdir()
        (repo / "links/leak.py").symlink_to(outside / "secret.py")
        return self.plan(files, repo / ".plans/feature")

    def test_glob_ignores_a_file_link_out_it_cannot_match(self):
        repo, outside = self.bare_repo()
        (repo / "src/a.py").write_text("", encoding="utf-8")
        (repo / ".venv/bin").mkdir(parents=True)
        (outside / "python3").write_text("", encoding="utf-8")
        (repo / ".venv/bin/python3").symlink_to(outside / "python3")
        plan_dir = repo / ".plans/feature"
        for path in ("**/*.py", "**/*.md"):
            with self.subTest(path=path):
                self.plan({"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`")])}, plan_dir)
                self.assertEqual(self.run_script("lint", plan_dir), (0, "clean\n"))
        for path in ("**/python3", ".venv/bin/*"):
            with self.subTest(path=path):
                problem = "resolves outside the repo through a symlink: write it repo-relative, not through the link"
                self.assert_escape_is_never_ready(path, problem, plan_dir)

    @unittest.skipIf(os.geteuid() == 0, "root lists any directory")
    def test_glob_under_an_unreadable_directory_fails(self):
        repo, outside = self.bare_repo()
        locked = repo / "locked"
        locked.mkdir()
        (locked / "escape").symlink_to(outside, target_is_directory=True)
        locked.chmod(0o311)
        self.addCleanup(locked.chmod, 0o755)
        for path in ("locked/*", "locked/**/x.py"):
            with self.subTest(path=path):
                problem = "resolves outside the repo through a symlink: write it repo-relative, not through the link"
                self.assert_escape_is_never_ready(path, problem, repo / ".plans/feature")

    def test_files_path_through_a_symlink_out_fails(self):
        for path in ("out", "out/a.py", "out/*.py"):
            with self.subTest(path=path):
                code, output = self.run_script("lint", self.repo_plan({"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`")])}))
                self.assertEqual(code, 1, output)
                self.assertIn(f"1.1 `Files:` path {path} resolves outside the repo through a symlink", output)

    def route_repo_plan(self):
        plan_dir = self.repo_plan({})
        repo = plan_dir.parents[1]
        (repo / "app/(tabs)/[slug]").mkdir(parents=True)
        (repo / "app/[id].tsx").write_text("", encoding="utf-8")
        (repo / "app/(tabs)/[slug]/index.tsx").write_text("", encoding="utf-8")
        (repo / "app/[out]").symlink_to(repo.parent / "outside", target_is_directory=True)
        return plan_dir

    def assert_escape_is_never_ready(self, path, problem, plan_dir=None):
        files = {"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`"), leaf("1.2")])}
        plan_dir = self.plan(files, plan_dir) if plan_dir else self.repo_plan(files)
        code, output = self.run_script("lint", plan_dir)
        self.assertEqual(code, 1, output)
        self.assertIn(f"1.1 `Files:` path {path} {problem}", output)
        code, output = self.run_script("status", plan_dir)
        self.assertEqual(code, 0, output)
        self.assertIn("ready: 1.2\n", output)

    def test_files_glob_climbing_out_around_its_wildcard_fails(self):
        for path in ("*/../../x", "src/*/../../../x", "a/**/../../x", "**/../x", "src/?/../../../*.py"):
            with self.subTest(path=path):
                self.assert_escape_is_never_ready(path, "leaves the repo: write it repo-relative")

    def test_files_path_through_a_symlinked_dir_then_dotdot_fails(self):
        for path in ("out/../x", "out/../x/a.py", "out/../*.py", "out/./../x", "**/out/../x", "*/../out/../x", "src/**/../out/../x"):
            with self.subTest(path=path):
                self.assert_escape_is_never_ready(path, "resolves outside the repo through a symlink")

    def test_files_path_starting_with_home_variable_fails(self):
        for path in ("$HOME/x", "${HOME}/.zshrc", "$HOME/notes/*.md"):
            with self.subTest(path=path):
                self.assert_escape_is_never_ready(path, "leaves the repo: write it repo-relative")

    def test_files_path_through_a_symlink_inside_the_repo_passes(self):
        for path in ("inner/a.py", "src/*.py", "new/a.py", "src/**/*.py", "inner/**/*.py"):
            with self.subTest(path=path):
                plan_dir = self.repo_plan({"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`")])})
                self.assertEqual(self.run_script("lint", plan_dir), (0, "clean\n"))

    def test_files_path_with_shell_syntax_fails(self):
        cases = (
            ("$TMPDIR/x", "$"), ("$PWD/../x", "$"), ("${HOME:-/}/x", "$"), ('"$HOME"/x', '"'), ("'src'/x", "'"),
            ("src\\x", "\\"), ("{..,a}/x", "{"),
        )
        for path, character in cases:
            with self.subTest(path=path):
                self.assert_escape_is_never_ready(path, f"holds shell syntax {character}: write a plain repo-relative path")
        self.assert_escape_is_never_ready("[o]ut/../x", "has a `..` segment: write it repo-relative without `..`")
        self.assertEqual(PLAN_CHECK.repo_escape_problem("src/`id`.py", None), "holds shell syntax `: write a plain repo-relative path")

    def test_files_route_path_with_brackets_inside_the_repo_passes(self):
        plan_dir = self.route_repo_plan()
        for path in ("app/[id].tsx", "app/(tabs)/[slug]/index.tsx", "app/[id]/*.tsx", "app/(tabs)/[slug]/*.tsx", "app/[i*].tsx"):
            with self.subTest(path=path):
                self.plan({"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`")])}, plan_dir)
                self.assertEqual(self.run_script("lint", plan_dir), (0, "clean\n"))
        self.assert_escape_is_never_ready("[o]ut/../x", "has a `..` segment: write it repo-relative without `..`", plan_dir)

    def test_files_path_with_brackets_through_a_symlink_out_fails(self):
        for path in ("app/[out]/x.tsx", "app/[out]/*.tsx", "app/[o*]/x.tsx", "app/*/x.tsx"):
            with self.subTest(path=path):
                problem = "resolves outside the repo through a symlink: write it repo-relative, not through the link"
                self.assert_escape_is_never_ready(path, problem, self.route_repo_plan())

    def test_files_path_with_a_dotdot_segment_fails(self):
        for path in ("*/../x", "out*/../x", "a/../b", "src/../lib/a.py", "inner/../src/a.py", "src/*/../a.py", "src/**/../a.py"):
            with self.subTest(path=path):
                self.assert_escape_is_never_ready(path, "has a `..` segment: write it repo-relative without `..`")

    def test_files_glob_matching_a_file_symlink_out_fails(self):
        for path in ("links/*.py", "*/leak.py", "links/**", "**/leak.py"):
            with self.subTest(path=path):
                self.assert_escape_is_never_ready(path, "resolves outside the repo through a symlink: write it repo-relative, not through the link")

    def test_files_path_through_a_symlink_loop_fails(self):
        plan_dir = self.repo_plan({"plan.md": phase_text([leaf("1.1", files="modify `loop/x.py`"), leaf("1.2")])})
        repo = plan_dir.parents[1]
        (repo / "loop").symlink_to(repo / "pool")
        (repo / "pool").symlink_to(repo / "loop")
        code, output = self.run_script("lint", plan_dir)
        self.assertEqual(code, 1, output)
        self.assertIn("1.1 `Files:` path loop/x.py resolves outside the repo through a symlink", output)
        self.assertNotIn("Traceback", output)
        code, output = self.run_script("status", plan_dir)
        self.assertEqual(code, 0, output)
        self.assertIn("ready: 1.2\n", output)
        self.assertIn("attention:\n  - lint: 1 error(s)", output)
        self.assertNotIn("Traceback", output)

    def test_absolute_files_path_message_says_absolute(self):
        plan_dir = self.repo_plan({})
        for path in ("/etc/hosts", str(plan_dir.parents[1] / "src/a.py")):
            with self.subTest(path=path):
                self.plan({"plan.md": phase_text([leaf("1.1", files=f"modify `{path}`"), leaf("1.2")])}, plan_dir)
                code, output = self.run_script("lint", plan_dir)
                self.assertEqual(code, 1, output)
                self.assertIn(f"1.1 `Files:` path {path} is absolute: write it repo-relative", output)
                self.assertNotIn("leaves the repo", output)
                self.assertIn("ready: 1.2\n", self.run_script("status", plan_dir)[1])

    def test_glob_too_broad_to_check_fails(self):
        plan_dir = self.repo_plan({})
        with mock.patch.object(PLAN_CHECK, "GLOB_SCAN_CAP", 2):
            problem = PLAN_CHECK.repo_escape_problem("**/*.py", plan_dir.parents[1].resolve())
        self.assertEqual(problem, "makes lint scan over 2 entries: narrow the glob")

    def test_glob_charges_each_directory_once_against_the_cap(self):
        root = self.temp_dir().resolve()
        for directory in ("a", "b", "c"):
            (root / directory).mkdir()
            for name in ("x.py", "y.md"):
                (root / directory / name).write_text("", encoding="utf-8")
        entry_count = 9
        for cap, expected in ((entry_count, None), (entry_count - 1, f"makes lint scan over {entry_count - 1} entries: narrow the glob")):
            with self.subTest(cap=cap), mock.patch.object(PLAN_CHECK, "GLOB_SCAN_CAP", cap):
                self.assertEqual(PLAN_CHECK.repo_escape_problem("**/*.py", root), expected)

    def test_status_names_containment_when_no_leaf_is_ready(self):
        for leaves in ([leaf("1.1", files="modify `~/x`")], [leaf("1.1", files="modify `out/a.py`"), leaf("1.2", blocked_by="1.1")]):
            with self.subTest(leaves=[item["id"] for item in leaves]):
                code, output = self.run_script("status", self.repo_plan({"plan.md": phase_text(leaves)}))
                self.assertEqual(code, 0, output)
                self.assertIn("ready: none: open tasks have a `Files` path outside the repo: see `plan_check.py lint`\n", output)
                self.assertIn("batch: none\n", output)

    def test_leaf_with_a_path_outside_the_repo_is_never_batched(self):
        leaves = [leaf("1.1", files="modify `~/x`"), leaf("1.2", files="modify `out/a.py`"), leaf("1.3"), leaf("1.4", blocked_by="1.1")]
        plan_dir = self.repo_plan({"plan.md": phase_text(leaves)})
        cases = (
            ((), "1.3", "1.3"),
            (("--rolling",), "1.3", "1.3"),
            (("--rolling", "--running", "1.3"), "none: open tasks are running or wait on blockers that are not done", "none"),
        )
        for extra, ready, batch in cases:
            with self.subTest(extra=extra):
                code, output = self.run_script("status", plan_dir, *extra)
                self.assertEqual(code, 0, output)
                self.assertIn(f"ready: {ready}\n", output)
                self.assertIn(f"batch: {batch}\n", output)
                self.assertIn("attention:\n  - lint: 2 error(s)", output)

    def lint_with_failing_git(self, plan_dir, error):
        output = io.StringIO()
        with mock.patch.object(PLAN_CHECK.subprocess, "run", side_effect=error), redirect_stdout(output), redirect_stderr(output):
            code = PLAN_CHECK.main(["plan_check", "lint", str(plan_dir)])
        return code, output.getvalue()

    def test_git_timeout_exits_2(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1")])})
        code, output = self.lint_with_failing_git(plan_dir, subprocess.TimeoutExpired(["git"], 10))
        self.assertEqual(code, 2, output)
        self.assertIn(f"error: git took over 10s to find the repo of {plan_dir}", output)

    def test_missing_git_still_runs_the_lexical_checks(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1", files="modify `~/x`")])})
        code, output = self.lint_with_failing_git(plan_dir, FileNotFoundError("git"))
        self.assertEqual(code, 1, output)
        self.assertIn("1.1 `Files:` path ~/x leaves the repo: write it repo-relative", output)


class DependsOnTest(PlanCheckTest):
    SHIPPED_FIRST = "## Phase started — phase 1 — branch feat/x\n## Shipped — phase 1 — pushed — abc1234\n"

    def outline(self, number, depends_on=None):
        text = OUTLINE.format(n=number)
        return text if depends_on is None else text + f"\n**Depends on**: {depends_on}\n"

    def test_no_line_waits_for_every_earlier_phase(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": self.outline(2), "phase-3-c.md": self.outline(3), "progress.md": self.SHIPPED_FIRST}
        output = self.status_output(files)
        self.assertNotIn("runnable:", output)
        self.assertIn("current: phase 2", output)

    def test_phases_with_shipped_dependencies_are_runnable_together(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": self.outline(2, "1"), "phase-3-c.md": self.outline(3, "1 (the table)"), "progress.md": self.SHIPPED_FIRST}
        self.assertIn("runnable: 2 3\n", self.status_output(files))

    def test_unshipped_dependency_holds_a_phase_back(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": self.outline(2, "1"), "phase-3-c.md": self.outline(3, "1, 2"), "progress.md": self.SHIPPED_FIRST}
        self.assertNotIn("runnable:", self.status_output(files))

    def test_none_runs_beside_an_open_earlier_phase(self):
        files = {"phase-1-a.md": self.outline(1), "phase-2-b.md": self.outline(2, "none")}
        self.assertIn("runnable: 1 2\n", self.status_output(files))

    def test_ledger_of_a_parallel_phase_counts(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": self.outline(2, "1"), "progress-phase-1.md": self.SHIPPED_FIRST}
        self.assertIn("phase 1  phase-1-a.md  shipped  1/1", self.status_output(files))

    def test_other_progress_files_are_not_ledgers(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "progress-notes.md": self.SHIPPED_FIRST}
        self.assertIn("phase 1  phase-1-a.md  complete, not shipped  1/1", self.status_output(files))

    BRANCH_FIRST = "## Phase started — phase 1 — branch feat/x\n"
    AT_SHIP_FIRST = BRANCH_FIRST + "## Ship started — phase 1\n"

    def depends_on(self, number, leaves, depends_on):
        return phase_text(leaves, number=number).replace("## Tasks", f"**Depends on**: {depends_on}\n\n## Tasks")

    def test_phase_waiting_only_on_a_phase_at_ship_is_stackable(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": self.depends_on(2, [leaf("1.1")], "1"), "progress.md": self.AT_SHIP_FIRST}
        plan_dir = self.plan(files)
        for extra in ((), ("--phase", "1")):
            with self.subTest(extra=extra):
                code, output = self.run_script("status", plan_dir, *extra)
                self.assertEqual(code, 0, output)
                self.assertIn("phase 1  phase-1-a.md  ship started  1/1\n", output)
                self.assertIn("stackable: 2 on 1\ncurrent: phase 1  phase-1-a.md\nstate: ship-resume\n", output)
                self.assertNotIn("runnable:", output)

    def test_no_stackable_line_before_ship_started(self):
        cases = (("open", [leaf("1.1")]), ("complete", [leaf("1.1", done=True)]))
        for label, first_leaves in cases:
            with self.subTest(phase_1=label):
                files = {"phase-1-a.md": phase_text(first_leaves), "phase-2-b.md": self.depends_on(2, [leaf("1.1")], "1"), "progress.md": self.BRANCH_FIRST}
                self.assertNotIn("stackable:", self.status_output(files))

    def test_second_unshipped_dependency_blocks_stacking(self):
        files = {
            "phase-1-a.md": phase_text([leaf("1.1", done=True)]),
            "phase-2-b.md": self.depends_on(2, [leaf("1.1")], "1"),
            "phase-3-c.md": self.depends_on(3, [leaf("1.1")], "1, 2"),
            "progress.md": self.AT_SHIP_FIRST,
        }
        output = self.status_output(files)
        self.assertIn("stackable: 2 on 1\n", output)
        self.assertNotIn("3 on", output)

    def test_outline_or_started_phase_is_not_stackable(self):
        cases = (
            ("outline", self.outline(2, "1"), self.AT_SHIP_FIRST),
            ("started", self.depends_on(2, [leaf("1.1")], "1"), self.AT_SHIP_FIRST + "## Phase started — phase 2 — branch feat/y\n"),
        )
        for label, second, ledger in cases:
            with self.subTest(phase_2=label):
                files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": second, "progress.md": ledger}
                self.assertNotIn("stackable:", self.status_output(files))

    def test_shipped_dependency_ends_stacking(self):
        ledger = self.AT_SHIP_FIRST + "## Shipped — phase 1 — pushed — abc1234\n"
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": self.depends_on(2, [leaf("1.1")], "1"), "progress.md": ledger}
        output = self.status_output(files)
        self.assertNotIn("stackable:", output)
        self.assertIn("current: phase 2", output)

    def test_status_can_name_a_phase(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1")]), "phase-2-b.md": phase_text([leaf("1.1")], number=2).replace("## Tasks", "**Depends on**: none\n\n## Tasks")}
        code, output = self.run_script("status", self.plan(files), "--phase", "2")
        self.assertEqual(code, 0, output)
        self.assertIn("current: phase 2", output)

    def test_running_is_read_against_the_named_phase(self):
        second = phase_text([leaf("1.1"), leaf("1.2")], number=2).replace("## Tasks", "**Depends on**: none\n\n## Tasks")
        files = {"phase-1-a.md": phase_text([leaf("1.1")]), "phase-2-b.md": second}
        code, output = self.run_script("status", self.plan(files), "--phase", "2", "--running", "1.2")
        self.assertEqual(code, 0, output)
        self.assertIn("current: phase 2", output)
        self.assertIn("ready: 1.1\n", output)
        self.assertIn("batch: 1.1\n", output)

    def test_status_of_a_shipped_phase_is_done(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1", done=True)]), "phase-2-b.md": self.outline(2), "progress.md": self.SHIPPED_FIRST}
        code, output = self.run_script("status", self.plan(files), "--phase", "1")
        self.assertEqual(code, 0, output)
        self.assertIn("state: done", output)

    def test_status_of_an_unknown_phase_exits_2(self):
        code, output = self.run_script("status", self.plan({"plan.md": phase_text([leaf("1.1")])}), "--phase", "9")
        self.assertEqual(code, 2, output)
        self.assertIn("no phase 9", output)

    def test_prose_fails_lint(self):
        self.assert_lint_error({"phase-1-a.md": self.outline(1, "the schema phase")}, "neither `none` nor phase numbers")

    def test_unknown_phase_fails_lint(self):
        self.assert_lint_error({"phase-1-a.md": self.outline(1), "phase-2-b.md": self.outline(2, "7")}, "depends on unknown phase 7")

    def test_later_phase_fails_lint(self):
        self.assert_lint_error({"phase-1-a.md": self.outline(1, "2"), "phase-2-b.md": self.outline(2)}, "depends on phase 2, not an earlier phase")


class OverlapTest(PlanCheckTest):
    def phases(self, first_files, second_files):
        return self.plan({
            "phase-1-a.md": phase_text([leaf("1.1", files=first_files)]),
            "phase-2-b.md": phase_text([leaf("1.1", files=second_files)], number=2),
        })

    def test_disjoint_phases_pass(self):
        self.assertEqual(self.run_script("overlap", self.phases("modify `src/a.py`", "modify `src/b.py`"), "1", "2"), (0, "overlap: none\n"))

    def test_shared_path_fails(self):
        code, output = self.run_script("overlap", self.phases("modify `src/a.py`", "modify `./src/a.py`"), "1", "2")
        self.assertEqual(code, 1, output)
        self.assertIn("overlap: src/a.py and src/a.py", output)

    def test_glob_and_directory_collide(self):
        pairs = (
            ("modify `content/*.json`", "create `content/a.json`"),
            ("modify `src/feature`", "create `src/feature/a.py`"),
            ("modify `src/a*.py`", "modify `src/*b.py`"),
            ("modify `app/[id]/*.tsx`", "create `app/[id]/page.tsx`"),
            ("modify `.`", "create `src/a.py`"),
        )
        for first, second in pairs:
            with self.subTest(first=first):
                self.assertEqual(self.run_script("overlap", self.phases(first, second), "1", "2")[0], 1)

    def test_globs_in_different_directories_pass(self):
        self.assertEqual(self.run_script("overlap", self.phases("modify `src/*.py`", "modify `docs/*.md`"), "1", "2"), (0, "overlap: none\n"))

    def test_leaf_without_paths_is_unknown(self):
        code, output = self.run_script("overlap", self.phases("none", "modify `src/b.py`"), "1", "2")
        self.assertEqual(code, 1, output)
        self.assertIn("unknown: 1.1 in phase 1 names no paths", output)

    def test_outline_exits_2(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1")]), "phase-2-b.md": OUTLINE.format(n=2)}
        code, output = self.run_script("overlap", self.plan(files), "1", "2")
        self.assertEqual(code, 2, output)
        self.assertIn("phase 2 is an outline", output)

    def test_needs_two_phase_numbers(self):
        code, output = self.run_script("overlap", self.phases("modify `a`", "modify `b`"), "1")
        self.assertEqual(code, 2, output)

    def test_overlap_still_needs_two_phase_numbers(self):
        plan_dir = self.phases("modify `a`", "modify `b`")
        for arguments in (("1",), ("1", "x"), ("start:writer:1/1.1", "end:writer:1/1.1")):
            with self.subTest(arguments=arguments):
                code, output = self.run_script("overlap", plan_dir, *arguments)
                self.assertEqual(code, 2, output)
                self.assertIn("overlap takes two phase numbers, and only overlap takes them", output)

    def test_a_stray_argument_names_the_command_run(self):
        plan_dir = self.phases("modify `a`", "modify `b`")
        for command in ("lint", "status", "shape", "numbers"):
            with self.subTest(command=command):
                code, output = self.run_script(command, plan_dir, "1")
                self.assertEqual(code, 2, output)
                self.assertIn(f"error: {command} takes no phase numbers", output)
                self.assertNotIn("overlap takes", output)


class ShapeTest(PlanCheckTest):
    SERIAL_WARNING = (
        "longest chain holds all 3 tasks: each waits on the one before, so one writer runs at a time. "
        "Cut each `Blocked by` edge that is not real, or say why the chain is real when presenting"
    )

    def shape_output(self, files, *extra):
        code, output = self.run_script("shape", self.plan(files), *extra)
        self.assertEqual(code, 0, output)
        return output

    def serial_leaves(self):
        return [leaf("1.1"), leaf("1.2", blocked_by="1.1"), leaf("1.3", blocked_by="1.2 (uses its table)")]

    def test_shape_prints_waves_by_blocking_edges(self):
        leaves = [leaf("1.1"), leaf("1.2"), leaf("1.3", blocked_by="1.1"), leaf("1.4", blocked_by="1.2, 1.3")]
        expected = (
            "phase 1  plan.md  4 tasks\n"
            "wave 1: 1.1 1.2  disjoint 2\n"
            "wave 2: 1.3  disjoint 1\n"
            "wave 3: 1.4  disjoint 1\n"
            "longest chain: 1.1 1.3 1.4  3 of 4 tasks\n"
            "widest disjoint wave: 2  wave 1\n"
        )
        self.assertEqual(self.shape_output({"plan.md": phase_text(leaves)}), expected)

    def test_shape_starts_each_part_after_the_last_wave_of_the_one_before(self):
        leaves = [leaf("1.1"), leaf("1.2", blocked_by="1.1"), leaf("2.1"), leaf("2.2", blocked_by="1.2")]
        expected = (
            "phase 1  plan.md  4 tasks\n"
            "part 1.1  wave 1: 1.1  disjoint 1\n"
            "part 1.1  wave 2: 1.2  disjoint 1\n"
            "part 1.2  wave 3: 2.1 2.2  disjoint 2\n"
            "longest chain: 1.1 1.2 2.2  3 of 4 tasks\n"
            "widest disjoint wave: 2  wave 3\n"
        )
        self.assertEqual(self.shape_output({"plan.md": phase_text(leaves, parts=[("a", 2), ("b", 2)])}), expected)

    def test_shape_prints_the_longest_chain_across_parts(self):
        leaves = [
            leaf("1.1"), leaf("1.2"),
            leaf("2.1", blocked_by="1.2"), leaf("2.2", blocked_by="2.1"), leaf("2.3", blocked_by="1.1"), leaf("2.4", blocked_by="2.3"),
        ]
        output = self.shape_output({"plan.md": phase_text(leaves, parts=[("a", 2), ("b", 4)])})
        self.assertIn("\nlongest chain: 1.1 2.3 2.4  3 of 6 tasks\n", output)
        self.assertIn("part 1.2  wave 2: 2.1 2.3  disjoint 2\n", output)

    def test_widest_wave_finds_the_largest_disjoint_set(self):
        leaves = [leaf("1.1", files="modify `src/a.py`, `src/b.py`"), leaf("1.2", files="modify `src/a.py`"), leaf("1.3", files="modify `./src/b.py`")]
        output = self.shape_output({"plan.md": phase_text(leaves)})
        self.assertIn("wave 1: 1.1 1.2 1.3  disjoint 2\n", output)
        self.assertIn("widest disjoint wave: 2  wave 1\n", output)

    def test_leaf_without_paths_counts_alone(self):
        def wave_leaf(leaf_id, files):
            return PLAN_CHECK.Leaf(leaf_id, False, 1, fields={"Files": files})

        pathless = wave_leaf("1.1", "none")
        first, second = wave_leaf("1.2", "modify `src/a.py`"), wave_leaf("1.3", "modify `src/b.py`")
        self.assertEqual(PLAN_CHECK.disjoint_count([pathless]), 1)
        self.assertEqual(PLAN_CHECK.disjoint_count([pathless, first]), 1)
        self.assertEqual(PLAN_CHECK.disjoint_count([pathless, first, second]), 2)

    def test_serial_phase_warns_in_shape_and_lint(self):
        plan_dir = self.plan({"plan.md": phase_text(self.serial_leaves())})
        code, output = self.run_script("shape", plan_dir)
        self.assertEqual(code, 0, output)
        self.assertIn("longest chain: 1.1 1.2 1.3  3 of 3 tasks\n", output)
        self.assertTrue(output.endswith(f"widest disjoint wave: 1  wave 1\nwarn: {self.SERIAL_WARNING}\n"), output)
        self.assertEqual(self.run_script("lint", plan_dir), (0, f"plan.md:1: warn: {self.SERIAL_WARNING}\nclean\n"))

    def test_single_leaf_phase_does_not_warn(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1")])})
        self.assertEqual(self.run_script("shape", plan_dir), (0, "phase 1  plan.md  1 tasks\nwave 1: 1.1  disjoint 1\nlongest chain: 1.1  1 of 1 tasks\nwidest disjoint wave: 1  wave 1\n"))
        self.assertEqual(self.run_script("lint", plan_dir), (0, "clean\n"))

    def test_shape_refuses_a_plan_with_lint_errors(self):
        code, output = self.run_script("shape", self.plan({"plan.md": phase_text([leaf("1.1", blocked_by="9.9"), leaf("1.2")])}))
        self.assertEqual(code, 2, output)
        self.assertEqual(output, "error: lint reports 1 error(s): run plan_check.py lint and fix the plan first\n")

    def test_shape_of_an_outline_exits_2(self):
        plan_dir = self.plan({"phase-1-a.md": phase_text([leaf("1.1")]), "phase-2-b.md": OUTLINE.format(n=2)})
        for number, expected in (("2", "error: phase 2 is an outline: detail it first\n"), ("9", "error: no phase 9\n")):
            with self.subTest(number=number):
                self.assertEqual(self.run_script("shape", plan_dir, "--phase", number), (2, expected))
        code, output = self.run_script("shape", plan_dir)
        self.assertEqual(code, 0, output)
        self.assertTrue(output.startswith("phase 1  phase-1-a.md  1 tasks\n"), output)
        self.assertNotIn("phase 2", output)

    def test_shape_prints_every_detailed_phase_in_order(self):
        files = {"phase-1-a.md": phase_text([leaf("1.1")]), "phase-2-b.md": phase_text([leaf("1.1"), leaf("1.2")], number=2)}
        output = self.shape_output(files)
        self.assertTrue(output.startswith("phase 1  phase-1-a.md  1 tasks\n"), output)
        self.assertIn("widest disjoint wave: 1  wave 1\n\nphase 2  phase-2-b.md  2 tasks\nwave 1: 1.1 1.2  disjoint 2\n", output)
        self.assertTrue(self.shape_output(files, "--phase", "2").startswith("phase 2  phase-2-b.md"))

    def test_shape_takes_no_status_flags(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1")])})
        for extra in (("--running", "1.1"), ("--running", ""), ("--rolling",), ("--chains",), ("--rolling", "--chains")):
            with self.subTest(extra=extra):
                code, output = self.run_script("shape", plan_dir, *extra)
                self.assertEqual(code, 2, output)
                self.assertIn("shape takes no --running, --rolling, --chains, or --cap", output)


class MarkTest(PlanCheckTest):
    def two_phase_plan(self):
        return self.plan({"phase-1-a.md": phase_text([leaf("1.1")]), "phase-2-b.md": phase_text([leaf("1.1")], number=2)})

    def test_mark_appends_one_line_per_event_to_the_phase_log(self):
        plan_dir = self.two_phase_plan()
        code, output = self.run_script("mark", plan_dir, "start:writer:2/1.2", "start:other:2/part", "end:writer:2/1.1")
        self.assertEqual(code, 0, output)
        printed = re.fullmatch(r"marked 3 at (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)\n", output)
        self.assertIsNotNone(printed, output)
        stamp = printed[1]
        expected = f"{stamp} end writer 2/1.1\n{stamp} start writer 2/1.2\n{stamp} start other 2/part\n"
        self.assertEqual((plan_dir / "times-phase-2.log").read_text(encoding="utf-8"), expected)
        self.assertEqual([path.name for path in plan_dir.glob("times-phase-*.log")], ["times-phase-2.log"])

    def test_mark_refusals_exit_2_and_write_nothing(self):
        flag_error = "mark takes no --phase, --running, --rolling, --chains, or --cap"
        cases = {
            "no event": ((), "mark takes 1 to 40 events, got 0"),
            "a malformed event": (("start:writer",), "is not of the shape"),
            "phase 9": (("start:writer:9/1.1",), "which the plan does not have"),
            "a symlinked log": (("start:writer:1/1.1",), "is a symlink or not a regular file"),
            "--phase 1": (("start:writer:1/1.1", "--phase", "1"), flag_error),
            "--rolling": (("start:writer:1/1.1", "--rolling"), flag_error),
            "--cap 2": (("start:writer:1/1.1", "--cap", "2"), flag_error),
        }
        for name, (arguments, expected) in cases.items():
            with self.subTest(name):
                plan_dir = self.two_phase_plan()
                target = self.temp_dir() / "target.txt"
                target.write_text("unchanged\n", encoding="utf-8")
                if name == "a symlinked log":
                    (plan_dir / "times-phase-1.log").symlink_to(target)
                code, output = self.run_script("mark", plan_dir, *arguments)
                self.assertEqual(code, 2, output)
                self.assertIn(expected, output)
                self.assertEqual(target.read_text(encoding="utf-8"), "unchanged\n")
                written_logs = [path for path in plan_dir.glob("times-phase-*.log") if not path.is_symlink()]
                self.assertEqual(written_logs, [])


class NumbersTest(PlanCheckTest):
    OLD_LEDGER = """\
## Phase started — phase 1 — branch feat/x
## Decision — 1/1.1
Score: 100. Decision: PASS. Deductions: none
## 1/1.1 — done — abc1234
## Decision — 1/1.2
Score: 94. Decision: FIX. Deductions: Standards S1 minor -3
## Decision — 1/1.2 fix round 1
Score: 97. Decision: PASS. Deductions: Spec F1 minor -3
Accepted as-is: F1, minor, limited impact
## 1/1.2 — done — def5678
## Ship review — phase 1
VERDICT: NOT READY
Findings: B1, blocker, `src/a.py:3` - unchecked input -> validate it; M1, minor, `src/b.py:4` - stale name -> rename it
## Ship review — phase 1
VERDICT: READY
Findings: none
## Decision — phase 1 ship
Accepted as-is: M1, minor, costs a send-back
## Shipped — phase 1 — pushed — fed4321
## Phase started — phase 2 — branch feat/y
## 2/1.1 — done — aaa1111
"""

    def numbers_output(self, plan_dir, *extra):
        code, output = self.run_script("numbers", plan_dir, *extra)
        self.assertEqual(code, 0, output)
        return output

    def two_phase_files(self, second_leaves=None):
        return {
            "phase-1-a.md": phase_text([leaf("1.1", done=True), leaf("1.2", done=True)]),
            "phase-2-b.md": phase_text(second_leaves or [leaf("1.1", done=True)], number=2),
        }

    def test_numbers_prints_counts_and_no_times_for_an_old_ledger(self):
        files = {**self.two_phase_files(), "phase-3-c.md": OUTLINE.format(n=3), "progress.md": self.OLD_LEDGER}
        expected = (
            "phase 1  phase-1-a.md  shipped  2/2\n"
            "  closed tasks: 2\n"
            "  active wall-clock per closed task: n/a: no times recorded\n"
            "  idle gaps: n/a: no times recorded\n"
            "  writers at once: n/a: no times recorded; widest disjoint wave 2\n"
            "  first review passed: 1 of 2 (50%)\n"
            "  fix rounds per closed task: 0.50 (1 rounds)\n"
            "  ship review findings: 2 in 2 reviews\n"
            "  findings left open: 2\n"
            "  cleanups per part or ship: none recorded\n"
            "phase 2  phase-2-b.md  complete, not shipped  1/1\n"
            "  closed tasks: 1\n"
            "  active wall-clock per closed task: n/a: no times recorded\n"
            "  idle gaps: n/a: no times recorded\n"
            "  writers at once: n/a: no times recorded; widest disjoint wave 1\n"
            "  first review passed: 0 of 1 (0%)\n"
            "  fix rounds per closed task: 0.00 (0 rounds)\n"
            "  ship review findings: none recorded\n"
            "  findings left open: 0\n"
            "  cleanups per part or ship: none recorded\n"
            "phase 3  phase-3-c.md  outline\n"
        )
        self.assertEqual(self.numbers_output(self.plan(files)), expected)

    def test_numbers_prints_time_lines_from_marks(self):
        ledger = "## 1/1.1 - done - abc1234\n## 1/1.2 - done - def5678\n"
        plan_dir = self.plan({**self.two_phase_files([leaf("1.1")]), "progress.md": ledger})
        first_log = (
            "2026-01-01T10:00:00Z start other 1/setup\n"
            "2026-01-01T10:02:00Z end other 1/setup\n"
            "2026-01-01T10:02:00Z start writer 1/1.1\n"
            "2026-01-01T10:02:00Z start writer 1/1.2\n"
            "2026-01-01T10:12:00Z end writer 1/1.1\n"
            "2026-01-01T10:22:00Z end writer 1/1.2\n"
            "2026-01-01T10:25:00Z start other 1/ship\n"
            "2026-01-01T10:35:00Z end other 1/ship\n"
            "2026-01-01T10:55:00Z start other 1/cleanup\n"
            "2026-01-01T11:00:00Z end other 1/cleanup\n"
            "2026-01-01T11:00:00Z start writer 1/1.3\n"
            "not a mark\n"
        )
        (plan_dir / "times-phase-1.log").write_text(first_log, encoding="utf-8")
        (plan_dir / "times-phase-2.log").write_text(
            "2026-01-02T10:00:00Z start other 2/setup\n2026-01-02T10:05:00Z end other 2/setup\n", encoding="utf-8"
        )
        expected = (
            "  closed tasks: 2\n"
            "  active wall-clock per closed task: 18.5 min (37.0 min in all)\n"
            "  idle gaps: 1 of 2 to 15 min (3.0 min), 1 over 15 min (20.0 min)\n"
            "  writers at once: 1.50; widest disjoint wave 2\n"
            "  first review passed: 0 of 2 (0%)\n"
            "  fix rounds per closed task: 0.00 (0 rounds)\n"
            "  ship review findings: none recorded\n"
            "  findings left open: 0\n"
            "  cleanups per part or ship: none recorded\n"
            "  marks skipped: 2\n"
            "phase 2  phase-2-b.md  open  0/1\n"
            "  closed tasks: 0\n"
            "  active wall-clock per closed task: n/a: no closed task (5.0 min in all)\n"
            "  idle gaps: 0 of 2 to 15 min (0.0 min), 0 over 15 min (0.0 min)\n"
            "  writers at once: n/a: no writer marks; widest disjoint wave 1\n"
            "  first review passed: n/a: no closed task\n"
            "  fix rounds per closed task: n/a: no closed task (0 rounds)\n"
        )
        self.assertIn(expected, self.numbers_output(plan_dir))

    def test_numbers_reads_a_lane_ledger_and_cleanup_entries(self):
        lane_ledger = """\
## Phase started — phase 2 — branch feat/y
## 2/1.1 — done — aaa1111
Queued: part 2.1 - 2/1.1 S1 nit - src/a.py:2 - rename the flag
Queued: ship 2 - ship 2 M1 minor - src/b.py:5 - name the limit
## Cleanup — part 2.1 — send-back
## Cleanup review — part 2.1 — send-back
## Cleanup — part 2.1 — done — bbb2222
Resolved: 2/1.1 S1
Left open: none
"""
        plan_dir = self.plan({**self.two_phase_files(), "progress.md": "## 1/1.1 - done - abc1234\n", "progress-phase-2.md": lane_ledger})
        output = self.numbers_output(plan_dir)
        self.assertIn("phase 1  phase-1-a.md  complete, not shipped  2/2\n  closed tasks: 1\n", output)
        expected = (
            "phase 2  phase-2-b.md  complete, not shipped  1/1\n"
            "  closed tasks: 1\n"
            "  active wall-clock per closed task: n/a: no times recorded\n"
            "  idle gaps: n/a: no times recorded\n"
            "  writers at once: n/a: no times recorded; widest disjoint wave 1\n"
            "  first review passed: 0 of 1 (0%)\n"
            "  fix rounds per closed task: 0.00 (0 rounds)\n"
            "  ship review findings: none recorded\n"
            "  findings left open: 1\n"
            "  cleanups per part or ship: at most 1, send-backs at most 1\n"
        )
        self.assertTrue(output.endswith(expected), output)

    def test_numbers_phase_flag_prints_one_phase_and_refuses_an_unknown_one(self):
        plan_dir = self.plan({**self.two_phase_files(), "progress.md": self.OLD_LEDGER})
        output = self.numbers_output(plan_dir, "--phase", "2")
        self.assertTrue(output.startswith("phase 2  phase-2-b.md  complete, not shipped  1/1\n  closed tasks: 1\n"), output)
        self.assertNotIn("phase 1", output)
        self.assertEqual(self.run_script("numbers", plan_dir, "--phase", "9"), (2, "error: no phase 9\n"))

    def test_numbers_prints_no_wave_for_a_cycle(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1", blocked_by="1.2"), leaf("1.2", blocked_by="1.1")])})
        output = self.numbers_output(plan_dir)
        self.assertIn("  writers at once: n/a: no times recorded; widest disjoint wave n/a: Blocked by cycle\n", output)

    def test_numbers_prints_no_wave_for_a_wave_over_the_cap(self):
        shared_file_leaves = [leaf(f"1.{index}", files="modify `src/a.py`") for index in range(1, 26)]
        plan_dir = self.plan({"plan.md": phase_text(shared_file_leaves)})
        started = time.monotonic()
        output = self.numbers_output(plan_dir)
        elapsed = time.monotonic() - started
        self.assertIn("  writers at once: n/a: no times recorded; widest disjoint wave n/a: a wave over 10 leaves\n", output)
        self.assertLess(elapsed, 2.0)

    def test_numbers_takes_no_status_flags(self):
        plan_dir = self.plan({"plan.md": phase_text([leaf("1.1")])})
        for extra in (("--running", "1.1"), ("--rolling",), ("--chains",), ("--rolling", "--cap", "2")):
            with self.subTest(extra=extra):
                code, output = self.run_script("numbers", plan_dir, *extra)
                self.assertEqual(code, 2, output)
                self.assertIn("numbers takes no --running, --rolling, --chains, or --cap", output)


class ContractAndBlindTestLintTest(PlanCheckTest):
    INTERNAL_CONTRACT = "Contract: internal - `Port` and `send(rows)` in `src/1.1.py`"
    COSTLY_KINDS = ("published interface", "storage shape", "seam")
    DECISIONS_HEADER = "### Decisions\n\n| Decision | Chosen | Alternatives | Why |\n|---|---|---|---|\n"

    def contract_leaves(self, contract=INTERNAL_CONTRACT, second_consumer_blocked_by="1.1"):
        return [
            leaf("1.1", extra=[contract]),
            leaf("1.2", blocked_by="1.1 (codes against its port)"),
            leaf("1.3", blocked_by=second_consumer_blocked_by),
        ]

    def blind_test_plan(self, blocked_by="1.1", targets="1.2, 1.3", files="create `tests/test_flow.py`", parts=None):
        blind_test = leaf("1.4", blocked_by=blocked_by, files=files, extra=[f"Blind test of: {targets} (end to end)"])
        return {"plan.md": phase_text([*self.contract_leaves(), blind_test], parts=parts)}

    def test_contract_kind_outside_the_four_fails(self):
        text = phase_text(self.contract_leaves("Contract: service - `Port` in `src/1.1.py`"))
        expected = (
            "1.1 `Contract:` kind 'service' is not one of `published interface`, `storage shape`, `seam`, `internal`: "
            "start the line with one of them, then ` - ` and the interface"
        )
        self.assert_lint_error({"plan.md": text}, expected)

    def test_contract_without_interface_text_fails(self):
        expected = (
            "1.1 `Contract:` line has no interface text: name the symbols the consumers code against and the path that "
            "defines them, as `Contract: <kind> - <its symbols and the path that defines them>`"
        )
        for contract in ("Contract: seam", "Contract: seam -    "):
            with self.subTest(contract=contract):
                self.assert_lint_error({"plan.md": phase_text(self.contract_leaves(contract))}, expected)

    def test_costly_contract_without_a_decisions_row_fails(self):
        decisions = self.DECISIONS_HEADER + "| Retry rule for 1.2 | Mirror 1.1 | None | Simpler |\n\n### Risks\n\n| 1.1 | a table outside Decisions |\n\n"
        for kind in self.COSTLY_KINDS:
            with self.subTest(kind=kind):
                text = decisions + phase_text(self.contract_leaves(f"Contract: {kind} - `Port` in `src/1.1.py`"))
                expected = (
                    f"1.1 is a {kind} contract that no `### Decisions` row names: run the design-it-twice procedure "
                    "of the `codebase-design` skill, then record its pick in a row whose first cell names 1.1"
                )
                self.assert_lint_error({"plan.md": text}, expected)

    def test_costly_contract_named_in_decisions_passes(self):
        decisions = self.DECISIONS_HEADER + "| Port shape for 1.1 (settle 1) | A queue | A callback | Fewer moving parts |\n\n"
        for kind in self.COSTLY_KINDS:
            with self.subTest(kind=kind):
                text = decisions + phase_text(self.contract_leaves(f"Contract: {kind} - `Port` in `src/1.1.py`"))
                self.assertEqual(self.run_script("lint", self.plan({"plan.md": text})), (0, "clean\n"))

    def test_internal_contract_needs_no_decisions_row(self):
        for separator in ("-", "–", "—"):
            with self.subTest(separator=separator):
                text = phase_text(self.contract_leaves(f"Contract: internal {separator} `Port` in `src/1.1.py`"))
                self.assertEqual(self.run_script("lint", self.plan({"plan.md": text})), (0, "clean\n"))

    def test_contract_with_one_consumer_warns(self):
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text(self.contract_leaves(second_consumer_blocked_by="none"))}))
        self.assertEqual(code, 0, output)
        expected = (
            "warn: 1.1 is a contract that 1 task(s) wait on: a contract serves two or more consumers, "
            "so block each consumer by 1.1 or drop its `Contract:` line\nclean\n"
        )
        self.assertTrue(output.endswith(expected), output)

    def test_consumers_blocked_by_each_other_warn(self):
        leaves = [*self.contract_leaves(second_consumer_blocked_by="1.1, 1.2"), leaf("1.4")]
        code, output = self.run_script("lint", self.plan({"plan.md": phase_text(leaves)}))
        self.assertEqual(code, 0, output)
        expected = (
            "warn: 1.3 is blocked by 1.2, and both consume contract 1.1: consumers of one contract "
            "run side by side unless they share a file, so cut the edge unless they do\n"
        )
        self.assertEqual(output.count(expected), 1, output)
        self.assertTrue(output.endswith("clean\n"), output)

    def test_blind_test_against_its_contract_passes(self):
        self.assertEqual(self.run_script("lint", self.plan(self.blind_test_plan())), (0, "clean\n"))

    def test_blind_test_blocked_by_a_non_contract_fails(self):
        cases = (
            ("none", "1.4 is a blind test blocked by no contract: block it by the `Contract:` tasks it codes against"),
            ("1.1, 1.2", "1.4 is a blind test blocked by 1.2, which has no `Contract:` line: block it by its contracts only"),
        )
        for blocked_by, expected in cases:
            with self.subTest(blocked_by=blocked_by):
                self.assert_lint_error(self.blind_test_plan(blocked_by=blocked_by), expected)

    def test_blind_test_naming_fewer_than_two_tasks_fails(self):
        cases = (
            ("1.2", "1.4 `Blind test of:` names 1 task(s): a blind test spans two or more tasks, so name them or drop the line"),
            ("1.2, 9.9", "1.4 `Blind test of:` names unknown task 9.9: name tasks of this phase"),
            ("1.2, 1.4", "1.4 `Blind test of:` names itself: name only the tasks whose code it tests"),
        )
        for targets, expected in cases:
            with self.subTest(targets=targets):
                self.assert_lint_error(self.blind_test_plan(targets=targets), expected)

    def test_blind_test_in_another_part_than_its_tasks_fails(self):
        expected = "1.4 is a blind test in part 1.2, but 1.2, a task it tests, is in part 1.1: put a blind test in the part of the tasks it tests"
        self.assert_lint_error(self.blind_test_plan(parts=[("a", 3), ("b", 1)]), expected)

    def test_blind_test_sharing_a_path_with_its_tasks_fails(self):
        expected = (
            "1.4 shares `Files` path src/1.3.py with 1.3, a task it tests: "
            "a blind test writes only its own test files, so drop the path from one of them"
        )
        self.assert_lint_error(self.blind_test_plan(files="create `tests/test_flow.py`; modify `./src/1.3.py`"), expected)


class SeparatorTest(PlanCheckTest):
    OTHER_SEPARATORS = ("-", "–")
    EM_DASH_REQUIREMENTS = "# Export — Requirements\n\n## Non-goals — out of scope\n\n- Import\n\n" + REQUIREMENTS
    EM_DASH_LEDGER = (
        "## Phase started — phase 1 — branch feat/x\n"
        "## Handoff — part 1.1 done — branch feat/x — abc1234 — next: part 1.2, task 1/2.1\n"
        "## Ship started — phase 1\n"
    )

    def test_other_separators_give_the_em_dash_result(self):
        plan = phase_text([leaf("1.1", done=True), leaf("2.1", done=True, serves="R1.S2")], parts=[("a", 1), ("b", 1)])
        em_dash_files = {"plan.md": plan, "requirements.md": self.EM_DASH_REQUIREMENTS, "progress.md": self.EM_DASH_LEDGER}

        em_dash_status = self.run_script("status", self.plan(em_dash_files))
        em_dash_lint = self.run_script("lint", self.plan(em_dash_files))
        expected_status = (
            "phase 1  plan.md  ship started  2/2  part 1.1 1/1  part 1.2 1/1\n"
            "current: phase 1  plan.md\n"
            "state: ship-resume\n"
            "branch: feat/x\n"
        )
        self.assertEqual(em_dash_status, (0, expected_status))
        self.assertEqual(em_dash_lint, (0, "clean\n"))

        for separator in self.OTHER_SEPARATORS:
            with self.subTest(separator=separator):
                files = {name: text.replace("—", separator) for name, text in em_dash_files.items()}
                self.assertNotIn("—", "".join(files.values()))
                self.assertEqual(self.run_script("status", self.plan(files)), em_dash_status)
                self.assertEqual(self.run_script("lint", self.plan(files)), em_dash_lint)

    def test_other_separators_in_the_shipped_line_end_the_plan(self):
        plan = phase_text([leaf("1.1", done=True)])
        em_dash_ledger = "## Phase started — phase 1 — branch feat/x\n## Shipped — phase 1 — pushed — abc1234\n"
        for separator in ("—",) + self.OTHER_SEPARATORS:
            with self.subTest(separator=separator):
                ledger = em_dash_ledger.replace("—", separator)
                self.assertEqual(self.status_output({"plan.md": plan, "progress.md": ledger}), "phase 1  plan.md  shipped  1/1\nstate: done\n")


if __name__ == "__main__":
    unittest.main()
