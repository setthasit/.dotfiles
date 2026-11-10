import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOK = REPO / "home/dot_agents/hooks/executable_writer-checks.sh"
JQ = shutil.which("jq")
TIMEOUT_SECONDS = 60

PASSING_CHECKS = "#!/usr/bin/env bash\ncat > \"$CHECKS_LOG\"\n"
FAILING_CHECKS = "#!/usr/bin/env bash\ncat > \"$CHECKS_LOG\"\necho 'FAIL test_cart_total'\nexit 1\n"


@unittest.skipUnless(JQ, "jq is required")
class WriterChecksTest(unittest.TestCase):
    def setUp(self):
        tmp_spelling = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp_spelling)
        self.tmp_spelling = tmp_spelling
        self.tmp = tmp_spelling.resolve()
        self.home = self.tmp / "home"
        (self.home / ".config/ai").mkdir(parents=True)
        self.allow_list = self.home / ".config/ai/writer-checks.allow"
        self.log = self.tmp / "checks.log"
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(HOME=str(self.home), CHECKS_LOG=str(self.log))
        self.repo = self.tmp / "repo"
        self.root = self.make_repo(self.repo)
        (self.repo / "cart.py").write_text("total = 1\n")

    def git(self, cwd, *args, check=True):
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        return subprocess.run(["git", *identity, "-C", str(cwd), *args], check=check,
                              capture_output=True, text=True, env=self.env,
                              timeout=TIMEOUT_SECONDS).stdout

    def make_repo(self, path):
        path.mkdir(parents=True)
        self.git(path, "init", "-q")
        self.git(path, "commit", "-q", "--allow-empty", "-m", "base")
        return self.git(path, "rev-parse", "--show-toplevel").rstrip("\n")

    def add_worktree(self, repo, path, branch):
        self.git(repo, "worktree", "add", "-q", str(path), "-b", branch)
        return path

    def lane(self, name, repo=None):
        repo = repo or self.repo
        return self.add_worktree(repo, repo / ".claude/worktrees" / name, name)

    def task_worktree(self, name):
        path = self.repo / ".claude/worktrees" / name
        self.git(self.repo, "worktree", "add", "-q", "--detach", str(path))
        return path

    def commit(self, checkout, *names):
        for name in names:
            path = checkout / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{name}\n")
        self.git(checkout, "add", "--", *names)
        self.git(checkout, "commit", "-q", "-m", "change")

    def commit_checks(self, body):
        self.add_checks(body)
        self.git(self.repo, "add", "--", ".agents/writer-checks.sh")
        self.git(self.repo, "commit", "-q", "-m", "checks")

    def checked_files(self, cwd):
        result = self.run_hook(cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.log.read_text().splitlines()

    def worktree_records(self, repo):
        listing = self.git(repo, "worktree", "list", "--porcelain", "-z")
        return [field.removeprefix("worktree ") for field in listing.split("\0")
                if field.startswith("worktree ")]

    def repair_into(self, checkout, repo, entry):
        (checkout / ".git").write_text(f"gitdir: {repo / '.git/worktrees' / entry}\n")
        self.git(checkout, "worktree", "repair", ".", check=False)

    def allow(self, *roots):
        self.allow_list.write_text("".join(f"{root}\n" for root in roots or [self.root]))

    def add_checks(self, body, checkout=None):
        script = (checkout or self.repo) / ".agents/writer-checks.sh"
        script.parent.mkdir(exist_ok=True)
        script.write_text(body)
        script.chmod(0o755)

    def run_hook(self, stop_hook_active=False, cwd=None):
        payload = {"hook_event_name": "SubagentStop", "cwd": str(cwd or self.repo),
                   "stop_hook_active": stop_hook_active, "agent_type": "task"}
        return subprocess.run(["bash", str(HOOK)], input=json.dumps(payload),
                              capture_output=True, text=True, env=self.env,
                              timeout=TIMEOUT_SECONDS)

    def status(self, directory=None, cwd=None):
        args = ["bash", str(HOOK), "--status"]
        if directory is not None:
            args.append(str(directory))
        return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, env=self.env, cwd=cwd, timeout=TIMEOUT_SECONDS)

    def assert_runs_nothing(self, cwd):
        result = self.run_hook(cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.log.exists())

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
        self.allow(Path(self.root).parent)
        self.add_checks(FAILING_CHECKS)
        self.assertEqual(self.run_hook().returncode, 0)

    def test_worktree_of_a_listed_repo_runs_its_checks(self):
        self.allow()
        lane = self.lane("agent-a1")
        (lane / "basket.py").write_text("items = []\n")
        self.add_checks(PASSING_CHECKS, lane)

        passed = self.run_hook(cwd=lane)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        changed = self.log.read_text().splitlines()
        self.assertIn("basket.py", changed)
        self.assertNotIn("cart.py", changed)

        self.add_checks(FAILING_CHECKS, lane)
        failed = self.run_hook(cwd=lane)
        self.assertEqual(failed.returncode, 2)
        self.assertIn("Writer checks failed (exit 1): .agents/writer-checks.sh", failed.stderr)
        self.assertIn("FAIL test_cart_total", failed.stderr)

    def test_task_worktree_checks_get_its_committed_files(self):
        self.allow()
        self.commit_checks(PASSING_CHECKS)
        task = self.task_worktree("t")
        self.commit(task, "a.txt", "docs/a b.txt")
        (task / "b.txt").write_text("b\n")

        self.assertEqual(self.checked_files(task), ["a.txt", "b.txt", "docs/a b.txt"])

    def test_lane_on_a_branch_keeps_its_uncommitted_files_only(self):
        self.allow()
        self.commit_checks(PASSING_CHECKS)
        lane = self.lane("agent-a1")
        self.commit(lane, "a.txt")
        (lane / "b.txt").write_text("b\n")

        self.assertEqual(self.checked_files(lane), ["b.txt"])

    def test_detached_main_checkout_keeps_its_uncommitted_files_only(self):
        self.allow()
        self.commit_checks(PASSING_CHECKS)
        self.git(self.repo, "checkout", "-q", "--detach")
        self.commit(self.repo, "a.txt")

        self.assertEqual(self.checked_files(self.repo), ["cart.py"])

    def test_clean_task_worktree_with_no_own_commits_lets_the_writer_stop(self):
        self.allow()
        self.commit_checks(FAILING_CHECKS)
        self.assert_runs_nothing(self.task_worktree("t"))

    def test_detached_worktree_of_an_unlisted_repo_runs_nothing(self):
        self.commit_checks(FAILING_CHECKS)
        task = self.task_worktree("t")
        self.commit(task, "a.txt")
        self.assert_runs_nothing(task)

    def test_listed_submodule_runs_its_checks(self):
        upstream = self.tmp / "upstream"
        self.make_repo(upstream)
        self.git(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q",
                 str(upstream), "sub")
        submodule = self.repo / "sub"
        self.assertTrue((submodule / ".git").is_file())
        sub_root = self.git(submodule, "rev-parse", "--show-toplevel").rstrip("\n")
        self.allow(sub_root)
        self.add_checks(FAILING_CHECKS, submodule)

        self.assertEqual(self.status(submodule).stdout, f"on: {sub_root}\n")
        result = self.run_hook(cwd=submodule)
        self.assertEqual(result.returncode, 2)
        self.assertIn("FAIL test_cart_total", result.stderr)

    def test_worktree_of_an_unlisted_repo_runs_nothing(self):
        lane = self.lane("agent-a1")
        self.add_checks(FAILING_CHECKS, lane)
        self.assert_runs_nothing(lane)

    def test_listed_worktree_of_an_unlisted_repo_runs_nothing(self):
        lane = self.lane("agent-a1")
        self.allow(lane)
        self.add_checks(FAILING_CHECKS, lane)
        self.assert_runs_nothing(lane)

    def test_planted_git_file_runs_nothing(self):
        self.allow()
        self.lane("agent-a1")
        targets = {"main-git-dir": self.repo / ".git",
                   "worktree-entry": self.repo / ".git/worktrees/agent-a1"}
        for name, gitdir in targets.items():
            with self.subTest(points_at=name):
                planted = self.repo / ".claude/worktrees" / f"planted-{name}"
                planted.mkdir()
                (planted / ".git").write_text(f"gitdir: {gitdir}\n")
                self.add_checks(FAILING_CHECKS, planted)
                self.assert_runs_nothing(planted)

    def test_worktree_outside_the_lane_directory_runs_nothing(self):
        self.allow()
        outside = self.add_worktree(self.repo, self.tmp / "outside", "outside")
        self.add_checks(FAILING_CHECKS, outside)
        self.assert_runs_nothing(outside)

    def test_repair_hijack_into_a_listed_admin_dir_runs_nothing(self):
        self.allow()
        self.lane("victim")
        unlisted = self.tmp / "unlisted"
        self.make_repo(unlisted)
        hijacker = self.add_worktree(unlisted, self.tmp / "unlisted-lane", "lane")
        self.add_checks(FAILING_CHECKS, hijacker)
        self.repair_into(hijacker, self.repo, "victim")
        self.assertIn(str(hijacker), self.worktree_records(self.repo))
        self.assert_runs_nothing(hijacker)

    def test_reoccupied_stale_entry_runs_nothing(self):
        self.allow()
        stale = self.add_worktree(self.repo, self.tmp / "stale", "stale")
        shutil.rmtree(stale)
        stale.mkdir()
        (stale / ".git").write_text(f"gitdir: {self.repo / '.git/worktrees/stale'}\n")
        self.add_checks(FAILING_CHECKS, stale)
        self.assertIn(str(stale), self.worktree_records(self.repo))
        self.assert_runs_nothing(stale)

    def test_nested_clone_repaired_into_the_listed_repo_runs_nothing(self):
        self.allow()
        self.lane("victim")
        nested = self.repo / "vendor/nested"
        self.make_repo(nested)
        nested_lane = self.lane("agent-n1", nested)
        self.add_checks(FAILING_CHECKS, nested_lane)
        self.repair_into(nested_lane, self.repo, "victim")
        self.assertIn(str(nested_lane), self.worktree_records(self.repo))
        self.assert_runs_nothing(nested_lane)

    def test_main_path_holding_glob_characters_does_not_match_a_sibling(self):
        globbed = self.tmp / "G*"
        self.allow(self.make_repo(globbed))
        sibling_lane = self.tmp / "Gevil/.claude/worktrees/agent-a1"
        self.add_worktree(globbed, sibling_lane, "agent-a1")
        self.add_checks(FAILING_CHECKS, sibling_lane)
        self.assert_runs_nothing(sibling_lane)

    def test_repo_root_holding_a_newline_runs_nothing(self):
        self.allow()
        spliced = self.tmp / "spliced\n" / Path(self.root).relative_to("/")
        self.assertEqual(self.make_repo(spliced), f"{self.tmp}/spliced\n{self.root}")
        self.add_checks(FAILING_CHECKS, spliced)
        self.assert_runs_nothing(spliced)

    def test_status_reports_the_gate_without_running_checks(self):
        self.allow()
        self.add_checks(FAILING_CHECKS)
        lane = self.lane("agent-a1")
        self.add_checks(FAILING_CHECKS, lane)
        outside = self.add_worktree(self.repo, self.tmp / "outside", "outside")
        self.add_checks(FAILING_CHECKS, outside)
        no_script = self.lane("agent-a2")
        not_executable = self.lane("agent-a3")
        self.add_checks(FAILING_CHECKS, not_executable)
        (not_executable / ".agents/writer-checks.sh").chmod(0o644)
        unlisted = self.tmp / "unlisted"
        unlisted_root = self.make_repo(unlisted)
        self.add_checks(FAILING_CHECKS, unlisted)
        plain = self.tmp / "plain"
        plain.mkdir()

        cases = {
            "main": (self.repo, f"on: {self.root}"),
            "main through the temp dir as first spelled": (
                self.tmp_spelling / "repo", f"on: {self.root}"),
            "lane": (lane, f"on: {self.root}"),
            "not a checkout": (plain, "off: not a git checkout"),
            "outside the lane directory": (
                outside,
                f"off: {outside} is not a worktree git lists under {self.root}/.claude/worktrees/"),
            "unlisted": (unlisted, f"off: {unlisted_root} is not on the allow list"),
            "no script": (no_script, f"off: no executable .agents/writer-checks.sh at {no_script}"),
            "script not executable": (
                not_executable,
                f"off: no executable .agents/writer-checks.sh at {not_executable}"),
        }
        for name, (directory, expected) in cases.items():
            with self.subTest(name):
                result = self.status(directory)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, expected + "\n")

        from_cwd = self.status(cwd=lane)
        self.assertEqual(from_cwd.stdout, f"on: {self.root}\n")
        self.assertFalse(self.log.exists())

    def test_no_hook_run_writes_the_allow_list(self):
        self.allow()
        before = (self.allow_list.read_bytes(), self.allow_list.stat().st_mtime_ns)
        lane = self.lane("agent-a1")
        self.add_checks(PASSING_CHECKS, lane)
        self.commit_checks(FAILING_CHECKS)
        task = self.task_worktree("t")
        self.commit(task, "a.txt")
        unlisted = self.tmp / "unlisted"
        self.make_repo(unlisted)

        self.run_hook()
        self.run_hook(stop_hook_active=True)
        self.run_hook(cwd=lane)
        self.run_hook(cwd=task)
        self.run_hook(cwd=unlisted)
        self.status(self.repo)
        self.status(lane)
        self.status(task)
        self.status(unlisted)
        self.status(self.tmp)

        after = (self.allow_list.read_bytes(), self.allow_list.stat().st_mtime_ns)
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
