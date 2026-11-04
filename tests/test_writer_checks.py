import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOKS = REPO / "home/dot_agents/hooks"
JQ = shutil.which("jq")

PASSING_CHECKS = "#!/usr/bin/env bash\ncat > \"$CHECKS_LOG\"\n"
FAILING_CHECKS = "#!/usr/bin/env bash\ncat > \"$CHECKS_LOG\"\necho 'FAIL test_cart_total'\nexit 1\n"
COUNTING_CHECKS = ("#!/usr/bin/env bash\ncat > /dev/null\necho run >> \"$CHECKS_LOG\"\n"
                   "echo '<testsuite tests=\"1\"/>' > \"$WRITER_CHECKS_OUT/pytest.xml\"\n")


@unittest.skipUnless(JQ, "jq is required")
class WriterChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / "home"
        (self.home / ".config/ai").mkdir(parents=True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git = ["git", "-C", str(self.repo)]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "-c", "user.name=t", "-c", "user.email=t@example.com",
                        "commit", "-q", "--allow-empty", "-m", "base"], check=True)
        self.root = subprocess.run([*git, "rev-parse", "--show-toplevel"], check=True,
                                   capture_output=True, text=True).stdout.strip()
        self.log = self.tmp / "checks.log"
        (self.repo / "cart.py").write_text("total = 1\n")
        self.hooks = self.tmp / "hooks"
        self.hooks.mkdir()
        for name in ("writer-checks.sh", "tree-key.sh"):
            shutil.copy(HOOKS / f"executable_{name}", self.hooks / name)

    def allow(self):
        (self.home / ".config/ai/writer-checks.allow").write_text(self.root + "\n")

    def add_checks(self, body):
        script = self.repo / ".agents/writer-checks.sh"
        script.parent.mkdir()
        script.write_text(body)
        script.chmod(0o755)

    def env(self):
        return {**os.environ, "HOME": str(self.home), "CHECKS_LOG": str(self.log)}

    def run_hook(self, stop_hook_active=False):
        payload = {"hook_event_name": "SubagentStop", "cwd": str(self.repo),
                   "stop_hook_active": stop_hook_active, "agent_type": "task"}
        return subprocess.run(["bash", str(self.hooks / "writer-checks.sh")], input=json.dumps(payload),
                              capture_output=True, text=True, env=self.env())

    def run_mode(self, mode):
        return subprocess.run(["bash", str(self.hooks / "writer-checks.sh"), mode], cwd=self.repo,
                              capture_output=True, text=True, env=self.env())

    def tree_key(self):
        return subprocess.run(["bash", str(self.hooks / "tree-key.sh")], cwd=self.repo, check=True,
                              capture_output=True, text=True).stdout.strip()

    def check_runs(self):
        return len(self.log.read_text().splitlines()) if self.log.exists() else 0

    def test_repo_not_on_allow_list_never_runs_its_script(self):
        self.add_checks(FAILING_CHECKS)
        result = self.run_hook()
        self.assertEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())

    def test_allowed_repo_without_a_checks_script_lets_the_writer_stop(self):
        self.allow()
        self.assertEqual(self.run_hook().returncode, 0)

    def test_passing_checks_get_the_changed_files_and_let_the_writer_stop(self):
        self.allow()
        self.add_checks(PASSING_CHECKS)
        result = self.run_hook()
        self.assertEqual(result.returncode, 0)
        self.assertIn("cart.py", self.log.read_text().splitlines())

    def test_failing_checks_block_the_stop_and_show_the_failure(self):
        self.allow()
        self.add_checks(FAILING_CHECKS)
        result = self.run_hook()
        self.assertEqual(result.returncode, 2)
        self.assertIn("FAIL test_cart_total", result.stderr)

    def test_second_stop_after_a_block_is_let_through(self):
        self.allow()
        self.add_checks(FAILING_CHECKS)
        result = self.run_hook(stop_hook_active=True)
        self.assertEqual(result.returncode, 0)
        self.assertFalse(self.log.exists())

    def test_allow_list_entry_for_a_parent_directory_does_not_match(self):
        (self.home / ".config/ai/writer-checks.allow").write_text(str(Path(self.root).parent) + "\n")
        self.add_checks(FAILING_CHECKS)
        self.assertEqual(self.run_hook().returncode, 0)

    def test_a_tree_already_checked_is_not_checked_again(self):
        self.allow()
        self.add_checks(COUNTING_CHECKS)
        self.assertEqual(self.run_hook().returncode, 0)
        self.assertEqual(self.run_hook().returncode, 0)
        self.assertEqual(self.check_runs(), 1)

    def test_an_edit_after_a_check_runs_the_checks_again(self):
        self.allow()
        self.add_checks(COUNTING_CHECKS)
        self.run_hook()
        (self.repo / "cart.py").write_text("total = 2\n")
        self.run_hook()
        self.assertEqual(self.check_runs(), 2)

    def test_a_saved_failure_still_blocks_the_stop(self):
        self.allow()
        self.add_checks(FAILING_CHECKS)
        self.run_hook()
        self.log.unlink()
        result = self.run_hook()
        self.assertEqual(result.returncode, 2)
        self.assertIn("FAIL test_cart_total", result.stderr)
        self.assertFalse(self.log.exists())

    def test_a_writer_run_is_reused_by_the_hook(self):
        self.allow()
        self.add_checks(COUNTING_CHECKS)
        result = self.run_mode("run")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Writer checks PASS", result.stdout)
        self.assertEqual(self.run_hook().returncode, 0)
        self.assertEqual(self.check_runs(), 1)

    def test_run_in_a_repo_off_the_allow_list_refuses(self):
        self.add_checks(COUNTING_CHECKS)
        result = self.run_mode("run")
        self.assertEqual(result.returncode, 3)
        self.assertEqual(self.check_runs(), 0)

    def test_show_prints_the_saved_result_with_its_junit_report(self):
        self.allow()
        self.add_checks(COUNTING_CHECKS)
        self.run_hook()
        result = self.run_mode("show")
        self.assertEqual(result.returncode, 0)
        self.assertIn(f"Writer checks PASS for tree {self.tree_key()}", result.stdout)
        self.assertRegex(result.stdout, r"JUnit: .*/agent-checks/[0-9a-f]+/pytest\.xml")
        self.assertEqual(self.check_runs(), 1)

    def test_show_without_a_result_for_this_tree_says_so(self):
        self.allow()
        self.add_checks(COUNTING_CHECKS)
        self.run_hook()
        (self.repo / "cart.py").write_text("total = 2\n")
        result = self.run_mode("show")
        self.assertEqual(result.returncode, 3)
        self.assertIn("No saved writer checks result", result.stdout)


class TreeKeyTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        (self.repo / "cart.py").write_text("total = 1\n")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t",
                               "-c", "user.email=t@example.com", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def tree_key(self):
        return subprocess.run(["bash", str(HOOKS / "executable_tree-key.sh")], cwd=self.repo,
                              check=True, capture_output=True, text=True).stdout.strip()

    def test_uncommitted_work_has_the_tree_hash_it_gets_once_committed(self):
        before = self.tree_key()
        self.git("add", "cart.py")
        self.git("commit", "-q", "-m", "cart")
        self.assertEqual(before, self.git("rev-parse", "HEAD^{tree}"))

    def test_the_real_index_is_left_unstaged(self):
        self.tree_key()
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_the_plan_directory_and_ignored_files_do_not_change_the_hash(self):
        (self.repo / ".gitignore").write_text("*.log\n")
        before = self.tree_key()
        (self.repo / ".plans").mkdir()
        (self.repo / ".plans/progress.md").write_text("## Verification\n")
        (self.repo / "run.log").write_text("noise\n")
        self.assertEqual(before, self.tree_key())

    def test_an_edit_changes_the_hash(self):
        before = self.tree_key()
        (self.repo / "cart.py").write_text("total = 2\n")
        self.assertNotEqual(before, self.tree_key())


if __name__ == "__main__":
    unittest.main()
