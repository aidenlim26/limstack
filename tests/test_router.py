"""Exercise the public routing entry point without writing a repository."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "limstack/scripts/limstack.py"


class Routing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.library = self.home / ".codex/pstack/0.15.51"

    def route(self, *args, **settings):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "route", *args],
            env={
                **os.environ,
                "HOME": str(self.home),
                "LIMSTACK_PSTACK_ROOT": "",
                **settings,
            },
            cwd=self.home,
            text=True,
            capture_output=True,
            check=True,
        )
        return json.loads(result.stdout)

    def test_cli_is_headless(self):
        help_text = subprocess.check_output(
            [sys.executable, str(SCRIPT), "--help"], text=True, cwd=self.home
        )
        self.assertIn("status", help_text)
        self.assertNotIn("monitor", help_text)
        for role in ("lead", "verifier"):
            self.route("Review the changes", "--role", role, CODEX_HOME=str(self.home))
        self.assertEqual(list(self.home.iterdir()), [])

    def test_specialist_context(self):
        for goal, kind, worker in [
            ("Fix a crash when opening a file", "bug-fix", "tdd"),
            ("Reduce query latency", "performance", "benchmark-checklist"),
            (
                "Refactor the parser",
                "refactor",
                "principle-test-behavior-not-implementation",
            ),
            ("Add import support", "feature", "principle-prove-it-works"),
            ("Write the README", "docs", "technical-writing"),
            ("Investigate the event chain", "investigate", "how"),
        ]:
            with self.subTest(goal=goal):
                route = self.route(goal, "--role", "worker")
                self.assertEqual((route["kind"], route["guide"]), (kind, worker))
                self.assertEqual(route["source"], "limstack")
        self.assertEqual(
            self.route("fix latency", "--kind", "feature")["kind"], "feature"
        )
        self.assertEqual(self.route("add a bug tracker")["kind"], "feature")
        self.assertEqual(
            self.route("anything", "--role", "verifier")["guide"], "blast-radius"
        )
        self.assertEqual(
            self.route("anything", "--role", "correction")["guide"], "correct"
        )
        self.assertEqual(list(self.home.iterdir()), [])

    def test_only_selected_guide_and_local_fallback(self):
        playbook = self.library / "skills/poteto-mode/playbooks/bug-fix.md"
        playbook.parent.mkdir(parents=True)
        playbook.write_text("Reproduce the exact failure.")
        route = self.route("fix a crash", "--read")
        self.assertEqual(route["content"], playbook.read_text())
        self.assertEqual(self.route("fix a crash")["source"], "pstack")
        self.assertNotIn("content", self.route("fix a crash"))
        self.assertEqual(
            self.route("fix a crash", "--role", "worker")["source"], "limstack"
        )
        self.assertEqual(
            self.route("fix a crash", LIMSTACK_PSTACK_ROOT="relative")["source"],
            "limstack",
        )
        playbook.unlink()
        other = self.home / "unrelated"
        other.write_text("outside")
        playbook.symlink_to(other)
        self.assertEqual(self.route("fix a crash", "--read")["source"], "limstack")

    def test_configured_library(self):
        root = self.home / "trusted"
        file = root / "skills/architect/SKILL.md"
        file.parent.mkdir(parents=True)
        file.write_text("Map the boundary.")
        route = self.route("Design the API", "--read", LIMSTACK_PSTACK_ROOT=str(root))
        self.assertEqual(route["content"], file.read_text())
        self.assertEqual(route["guide"], "architect")
