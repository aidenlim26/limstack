"""Exercise the real helper against disposable local remotes."""

from pathlib import Path
import json
import subprocess
import tempfile
import unittest
import sys

SCRIPT = Path(__file__).resolve().parents[1] / "limstack/scripts/limstack.py"


def git(root, *args):
    return subprocess.check_output(
        ["git", *args], cwd=root, text=True, stderr=subprocess.PIPE
    ).strip()


def commit(root, file, data):
    (root / file).write_text(data)
    git(root, "add", ".")
    git(root, "commit", "-qm", "test input")
    return git(root, "rev-parse", "HEAD")


class WorkflowFixture(unittest.TestCase):
    start_args = ()

    def setUp(self):
        from unittest.mock import patch

        env = patch.dict("os.environ", LIMSTACK_MONITOR="off")
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "repo"
        self.repo.mkdir()
        self.remote = Path(temp.name) / "remote.git"
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "test@example.invalid")
        git(self.repo, "config", "user.name", "Tester")
        git(self.repo, "config", "commit.gpgsign", "false")
        git(self.repo, "init", "--bare", str(self.remote))
        git(self.repo, "remote", "add", "origin", str(self.remote))
        self.base = commit(self.repo, "readme", "base")
        start = self.cmd("start", "workspace", "--kind", "feature", *self.start_args)
        self.assertEqual(json.loads(start.splitlines()[0])["guide"], "feature")
        self.runroot = self.repo / ".git/limstack/demo"
        self.candidate = self.runroot / "candidate"
        added = self.cmd("add", "a", "a.py", "--kind", "docs")
        self.assertEqual(
            json.loads(added.splitlines()[0])["guide"], "technical-writing"
        )
        state = json.loads(self.cmd("status"))
        self.assertEqual(state["kind"], "feature")
        self.assertEqual(state["workers"]["a"]["kind"], "docs")
        self.a = self.runroot / "work-a"
        self.check = ["--check", "git diff --check HEAD^ HEAD"]

    def cmd(self, action, *args, blocked=False):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), action, "demo", *args],
            cwd=self.repo,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode != 0, blocked, result.stderr + result.stdout)
        return result.stdout.strip()


class Workflow(WorkflowFixture):
    def test_parallel_history_and_stale_evidence(self):
        self.cmd("add", "b", "a.py", blocked=True)
        self.cmd("add", "b", "A.PY", blocked=True)
        self.cmd("add", "b", "../escape", blocked=True)
        self.cmd("add", "b", ".limstack/checks", blocked=True)
        self.cmd("publish", "a", *self.check, blocked=True)
        self.cmd("add", "b", "b.py")
        commit(self.a, "a.py", "a")
        self.cmd("publish", "a", "--check", "git bogus-test", blocked=True)
        self.assertFalse(git(self.repo, "ls-remote", "origin"))
        self.cmd("publish", "a", *self.check)
        commit(self.runroot / "work-b", "b.py", "b")
        self.cmd("publish", "b", *self.check)
        self.cmd("add", "d", "d.py", "--needs", "a", "b")
        d = self.runroot / "work-d"
        self.assertEqual((d / "a.py").read_text(), "a")
        self.assertEqual((d / "b.py").read_text(), "b")
        commit(d, "d.py", "d")
        self.cmd("publish", "d", *self.check)
        self.cmd("combine")
        verified = self.cmd("verify", *self.check)
        self.assertIn('"guide": "blast-radius"', verified)
        first = verified.split()[-1]
        commit(self.a, "a.py", "revision two")
        self.cmd("finish", "--approved", first, blocked=True)
        self.cmd("publish", "a", *self.check)
        self.cmd("combine", blocked=True)
        self.cmd("refresh", "d")
        self.cmd("publish", "d", *self.check)
        self.cmd("combine")
        self.cmd("finish", "--approved", first, blocked=True)
        tip = self.cmd("verify", *self.check).split()[-1]
        self.cmd("finish", "--approved", first, blocked=True)
        final = self.cmd("finish", "--approved", tip).split()[-1]
        self.assertEqual(git(self.repo, "show", "-s", "--format=%P", final), self.base)
        self.assertEqual(
            git(self.repo, "rev-parse", final + "^{tree}"),
            git(self.repo, "rev-parse", tip + "^{tree}"),
        )
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.base)
        self.assertEqual(len(git(self.repo, "ls-remote", "origin").splitlines()), 3)
        self.cmd("finish", "--approved", tip, blocked=True)

    def test_rules_block_missing_evidence_and_recurrence(self):
        commit(self.a, "a.py", "ok")
        self.cmd("publish", "a", *self.check)
        self.cmd("combine")
        folder = self.candidate / ".limstack"
        correction = self.cmd("issue", "ls-001", "unresolved marker", "remove it")
        self.assertIn('"guide": "correct"', correction)
        commit(self.candidate, "extra", "evidence")
        self.cmd("verify", *self.check, blocked=True)
        checker = folder / "checks/ls-001.py"
        checker.parent.mkdir()
        for number in ("01", "02"):
            if number == "02":
                self.cmd("issue", "ls-001", "repeat", "remove again")
            entry = "ls-001." + number
            for case, content in [
                ("bad", "<<<<<<< A"),
                ("fixed", "ok"),
                ("valid", "a < b"),
            ]:
                (folder / "fixtures" / entry / case / "input.json").write_text(
                    json.dumps(content)
                )
            if number == "01":
                checker.write_text("pass")
                self.cmd("activate", entry, blocked=True)
                checker.write_text("raise RuntimeError('wrong failure')")
                self.cmd("activate", entry, blocked=True)
                snippet = (
                    (SCRIPT.parents[1] / "references/check.md")
                    .read_text()
                    .split("```python")[1]
                    .split("```")[0]
                )
                checker.write_text(snippet)
            self.cmd("activate", entry)
        commit(self.candidate, "extra", "ready")
        self.assertIn("ls-001.02 PASS", self.cmd("verify", *self.check))
        commit(self.candidate, "a.py", "<<<<<<< A")
        self.assertIn(
            "ls-001.02 BLOCKED", self.cmd("verify", *self.check, blocked=True)
        )
        checker.unlink()
        commit(self.candidate, "a.py", "fixed")
        self.cmd("verify", *self.check, blocked=True)
        (folder / "LINT_RULES.md").unlink()
        commit(self.candidate, "extra", "removed registry")
        self.cmd("verify", *self.check, blocked=True)

    def test_legacy_run_requires_fresh_candidate_evidence(self):
        commit(self.a, "a.py", "ok")
        self.cmd("publish", "a", *self.check)
        self.cmd("combine")
        tip = self.cmd("verify", *self.check).split()[-1]
        manifest = self.runroot / "state.json"
        state = json.loads(manifest.read_text())
        for key in ("fast", "gates", "evidence", "extra"):
            del state[key]
        for key in ("evidence", "extra"):
            del state["workers"]["a"][key]
        manifest.write_text(json.dumps(state))
        self.cmd("finish", "--approved", tip, blocked=True)
        self.cmd("verify", blocked=True)
        self.cmd("verify", *self.check)
        self.cmd("finish", "--approved", tip)

    def test_scope_and_remote(self):
        commit(self.a, "b.py", "wrong")
        self.cmd("publish", "a", *self.check, blocked=True)
        git(self.repo, "remote", "set-url", "origin", str(self.remote) + "-other")
        self.cmd("combine", blocked=True)
        self.assertEqual(git(self.remote, "for-each-ref"), "")


class PinnedWorkflow(WorkflowFixture):
    start_args = (
        "--fast",
        "static",
        "git diff --check HEAD^ HEAD",
        "--gate",
        "behavior",
        "git grep -q 'two words' -- a.py",
    )

    def test_failed_gate_cannot_be_omitted_or_approved(self):
        commit(self.a, "a.py", "wrong")
        self.cmd("publish", "a")
        self.cmd("combine")
        self.cmd("verify", "--check", "git status", blocked=True)
        state = json.loads(self.cmd("status"))
        self.assertEqual(state["phase"], "working")
        self.assertEqual(
            [(r["kind"], r["outcome"]) for r in state["evidence"]["results"]],
            [("static", "passed"), ("behavior", "failed")],
        )
        self.cmd("finish", "--approved", state["evidence"]["revision"], blocked=True)
        self.cmd("verify", blocked=True)
        commit(self.a, "a.py", "two words")
        self.cmd("publish", "a")
        self.cmd("combine")
        tip = self.cmd("verify").split()[-1]
        self.cmd("verify", "--check", "git bogus-test", blocked=True)
        self.cmd("finish", "--approved", tip, blocked=True)
        self.cmd("verify")
        self.cmd("finish", "--approved", tip)

    def test_failed_worker_recheck_revokes_readiness(self):
        commit(self.a, "a.py", "two words")
        self.cmd("publish", "a")
        self.cmd("publish", "a", "--check", "git bogus-test", blocked=True)
        self.cmd("combine", blocked=True)
        self.cmd("publish", "a")
        self.cmd("combine")

    def test_invalid_plan_never_creates_worktree(self):
        for kind, command in [("typo", "true"), ("static", "  "), ("build", "'")]:
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "start",
                    "invalid",
                    "goal",
                    "--gate",
                    kind,
                    command,
                ],
                cwd=self.repo,
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((self.runroot.parent / "invalid").exists())


if __name__ == "__main__":
    unittest.main()
