import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "home/dot_agents/skills/test-suite-audit/scripts/coverage_subsets.py"


def load_script():
    spec = importlib.util.spec_from_file_location("coverage_subsets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


COVERAGE_SUBSETS = load_script()

REPORT = {
    "files": {
        "calc.py": {
            "contexts": {
                "1": [""],
                "2": ["t.py::test_a|run", "t.py::test_b|run", "t.py::test_wide|run", "t.py::test_a|setup"],
                "3": ["t.py::test_a|run", "t.py::test_b|run", "t.py::test_wide|run"],
                "4": ["t.py::test_wide|run", "t.py::test_fixture_only|setup"],
                "5": ["t.py::test_own|run"],
            }
        }
    }
}


def run(report, collected=None):
    with tempfile.TemporaryDirectory() as tmp:
        report_path = Path(tmp) / "cov.json"
        report_path.write_text(json.dumps(report))
        argv = [str(report_path)]
        if collected is not None:
            tests_path = Path(tmp) / "tests.txt"
            tests_path.write_text(collected)
            argv += ["--tests", str(tests_path)]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = COVERAGE_SUBSETS.main(argv)
    return code, out.getvalue().splitlines(), err.getvalue()


class CoverageSubsetsTest(unittest.TestCase):
    def test_footprints_keep_only_the_run_phase(self):
        prints = COVERAGE_SUBSETS.footprints(REPORT)
        self.assertEqual(prints["t.py::test_a"], frozenset({("calc.py", 2), ("calc.py", 3)}))
        self.assertNotIn("t.py::test_fixture_only", prints)
        self.assertNotIn("", prints)

    def test_reports_identical_and_contained_tests(self):
        code, lines, _ = run(REPORT)
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "same lines (2): t.py::test_a | t.py::test_b",
            "inside (2 of 3): t.py::test_a | t.py::test_b <= t.py::test_wide",
            "tests with lines: 4, findings: 2",
        ])

    def test_lists_collected_tests_that_ran_no_measured_line(self):
        collected = "t.py::test_a\nt.py::test_fixture_only\n\n2 tests collected in 0.01s\n"
        _, lines, _ = run(REPORT, collected)
        self.assertIn("no lines: t.py::test_fixture_only", lines)
        self.assertNotIn("no lines: t.py::test_a", lines)

    def test_disjoint_tests_report_no_overlap(self):
        report = {"files": {"m.py": {"contexts": {"1": ["t.py::x|run"], "2": ["t.py::y|run"]}}}}
        _, lines, _ = run(report)
        self.assertEqual(lines[0], "no overlap")

    def test_report_without_contexts_is_refused(self):
        code, lines, err = run({"files": {"m.py": {"executed_lines": [1]}}})
        self.assertEqual(code, 2)
        self.assertEqual(lines, [])
        self.assertIn("--cov-context=test", err)


if __name__ == "__main__":
    unittest.main()
