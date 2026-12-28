"""A branch tip or an old event alone must never indicate a live thread."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
import uuid
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SCRIPTS = Path(__file__).resolve().parents[1] / "limstack/scripts"
sys.path.insert(0, str(SCRIPTS))
import monitor
from observe import Sessions, Trace


def event(kind, seconds=0, **kwargs):
    return {
        "timestamp": datetime.fromtimestamp(seconds, UTC).isoformat(),
        "payload": dict(type=kind, **kwargs),
    }


class Monitor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.repo = self.home / "project"
        self.path = self.repo / ".git/limstack/demo/state.json"
        self.path.parent.mkdir(parents=True)
        self.state = {
            "phase": "working",
            "workers": {"a": {"tip": "abc", "checks": ["tests"]}, "b": {}},
            "destination": "secret",
            "goal": "secret",
        }
        self.path.write_text(json.dumps(self.state))
        self.traces = Sessions(self.home)
        self.lead = self.trace("lead", None)
        self.binding = {"lead": self.lead.id, "since": 1, "owners": {}}

    def trace(self, key, parent):
        meta = {
            "id": str(uuid.uuid4()),
            "parent_thread_id": parent,
            "agent_path": "/root/" + key,
            "cwd": str(self.repo),
        }
        t = Trace(self.home / key, meta)
        self.traces.traces[t.id] = t
        return t

    def rows(self, now=10):
        return {
            r["key"]: r
            for r in self.traces.rows(self.repo, "demo", self.state, self.binding, now)
        }

    def test_invariant_recent_event_only(self):
        self.assertEqual(self.rows()["a"]["status"], "Unassigned")
        self.binding["owners"]["a"] = "pending"
        self.assertEqual(self.rows()["a"]["status"], "Unconfirmed")
        worker = self.trace("a", self.lead.id)
        worker.ingest(event("task_started", 2, turn_id="new"))
        self.assertEqual(self.rows()["a"]["status"], "Active")
        worker.ingest(event("function_call", 3, name="wait_agent"))
        self.assertEqual(self.rows()["a"]["status"], "Waiting")
        self.assertEqual(self.rows(94)["a"]["status"], "Unknown")
        worker.ingest(event("function_call_output", 95))
        worker.ingest(event("task_complete", 96, turn_id="old"))
        self.assertEqual(self.rows(96)["a"]["status"], "Active")
        worker.ingest(event("turn_aborted", 97, turn_id="new"))
        self.assertEqual(self.rows(98)["a"]["status"], "Interrupted")
        worker.ingest(event("task_started", 99))
        worker.ingest(event("task_complete", 102))
        self.assertEqual(self.rows(103)["a"]["status"], "Finished")
        self.assertEqual(self.rows(103)["a"]["tip"], "abc")

    def test_failed_check_is_independent_from_turn_and_branch(self):
        worker = self.trace("a", self.lead.id)
        worker.ingest(event("task_started", 1))
        worker.ingest(
            event(
                "function_call",
                2,
                name="exec_command",
                arguments="npm test",
                call_id="check",
            )
        )
        worker.ingest(
            event(
                "function_call_output",
                3,
                call_id="check",
                output="Process exited with code 1",
            )
        )
        worker.ingest(event("task_complete", 4))
        self.assertTrue(self.rows()["a"]["failedCheck"])
        self.assertEqual(self.rows()["a"]["status"], "Finished")
        self.assertEqual(self.rows()["a"]["tip"], "abc")
        self.assertNotIn("npm test", json.dumps(self.rows()))

    def test_finished_run_cannot_borrow_later_turn(self):
        self.lead.ingest(event("task_started", 200))
        rows = self.traces.rows(
            self.repo, "demo", self.state, self.binding, 201, until=100
        )
        self.assertEqual(rows[0]["status"], "Run closed")
        self.assertEqual(rows[0]["events"], [])

    def test_inflight_task_before_confirmation(self):
        self.lead.ingest(event("task_started", 2))
        self.lead.ingest(
            event(
                "function_call",
                3,
                name="spawn_agent",
                arguments='{"task_name":"verifier"}',
            )
        )
        self.assertEqual(self.rows()["verifier"]["status"], "Unconfirmed")
        self.binding["owners"]["verifier"] = "pending"
        self.assertEqual(len(self.rows()), 4)
        child = self.trace("verifier", self.lead.id)
        child.ingest(event("task_started", 4))
        self.assertEqual(self.rows()["verifier"]["thread"], child.id)
        self.assertEqual(len(self.rows()), 4)

    def test_independent_roles_and_other_leads(self):
        self.binding["owners"].update(a="lead", verifier="pending")
        self.lead.ingest(event("task_started", 1))
        other = self.trace("b", "unrelated")
        other.ingest(event("task_started", 4))
        verifier = self.trace("verifier", self.lead.id)
        verifier.ingest(event("task_started", 5))
        self.assertEqual(self.rows()["a"]["thread"], self.lead.id)
        self.assertEqual(self.rows()["verifier"]["thread"], verifier.id)
        self.assertEqual(self.rows()["b"]["thread"], "")
        self.assertEqual(len(self.rows()), 4)

    def test_partial_record_and_secret_redaction(self):
        self.lead.path.write_bytes(
            b"bad line\n" + json.dumps(event("task_started", 3)).encode()
        )
        self.lead.update()
        self.assertEqual(self.lead.state, "Unknown")
        with self.lead.path.open("a") as out:
            out.write(
                "\n"
                + json.dumps(
                    event(
                        "function_call",
                        4,
                        name="exec_command",
                        arguments="pytest secret",
                    )
                )
                + "\n"
            )
        self.lead.update()
        self.lead.update()
        self.assertEqual(len(self.lead.events), 2)
        self.assertNotIn("secret", json.dumps(self.lead.summary(5)))
        self.assertEqual(self.lead.events[-1][1], "Tests")

    def test_invocations_and_deduplication(self):
        with (
            patch.object(monitor, "STORE", self.home / "registry"),
            patch.object(monitor.Path, "cwd", return_value=self.repo),
            patch.object(
                monitor,
                "endpoint",
                return_value={"pid": 123, "address": "127.0.0.1:43000", "key": "local"},
            ),
            patch.dict(
                os.environ, LIMSTACK_MONITOR="auto", CODEX_THREAD_ID=self.lead.id
            ),
            patch.object(subprocess, "run") as opened,
        ):
            monitor.launch(invocation="one")
            monitor.launch(mode="route")
            monitor.launch("demo", "start")
            monitor.launch("demo", owner=("a", "lead"))
            monitor.launch(
                "demo", task=("b", "Make the instructions readable on phones.")
            )
            monitor.launch("demo", progress=("b", "Checking mobile layout"))
            report = monitor.snapshot(
                monitor.read(monitor.STORE / "registry.json"), self.traces
            )
            w = next(x for x in report["runs"][0]["workers"] if x["key"] == "b")
            self.assertEqual(
                w["assignment"], "Make the instructions readable on phones."
            )
            self.assertEqual(w["updates"][-1][1], "Checking mobile layout")
            self.assertEqual(opened.call_count, 1)
            monitor.launch(invocation="two")
            self.assertEqual(opened.call_count, 2)
            data = monitor.read(monitor.STORE / "registry.json")
            bound = next(iter(data["runs"].values()))
            self.assertEqual(bound["lead"], self.lead.id)
            self.assertEqual(bound["owners"], {"a": "lead"})
            with self.assertRaises(ValueError):
                monitor.launch("demo", owner=("a", "invalid"))

    def test_prompt_hook_starts_only_on_explicit_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, CODEX_HOME=tmp, LIMSTACK_MONITOR="headless")
            path = Path(tmp) / "limstack-monitor/endpoint.json"
            for prompt, expected in [
                ("How does the monitor work?", False),
                ("$limstack plan example", True),
            ]:
                obj = {
                    "hook_event_name": "UserPromptSubmit",
                    "cwd": str(self.repo),
                    "prompt": prompt,
                    "turn_id": "demo",
                }
                subprocess.run(
                    [sys.executable, "-I", str(SCRIPTS / "monitor.py"), "--prompt"],
                    env=env,
                    input=json.dumps(obj),
                    text=True,
                    check=True,
                )
                self.assertEqual(path.exists(), expected)
                if expected:
                    os.kill(json.loads(path.read_text())["pid"], signal.SIGTERM)

    def test_helper_starts_real_server_and_checks_authorisation(self):
        env = dict(os.environ, CODEX_HOME=str(self.home), LIMSTACK_MONITOR="headless")
        info = self.home / "limstack-monitor/endpoint.json"
        for action in [["route", "plan"], ["monitor", "demo"]]:
            subprocess.run(
                [sys.executable, str(SCRIPTS / "limstack.py"), *action],
                env=env,
                cwd=self.repo,
                check=True,
                capture_output=True,
            )
            config = json.loads(info.read_text())
            if action[0] == "route":
                pid = config["pid"]
                self.addCleanup(os.kill, pid, signal.SIGTERM)
            self.assertEqual(pid, config["pid"])
        url = "http://" + config["address"] + "/data"
        with self.assertRaises(HTTPError) as caught:
            urlopen(url, timeout=5)
        self.assertEqual(caught.exception.code, 403)
        req = Request(url, headers={"Authorization": "Bearer " + config["key"]})
        with urlopen(req, timeout=5) as response:
            content = response.read()
        self.assertNotIn(b"secret", content)
        self.assertEqual(json.loads(content)["runs"][0]["name"], "demo")
        req = Request(
            url,
            headers={
                "Host": "other.example",
                "Authorization": "Bearer " + config["key"],
            },
        )
        with self.assertRaises(HTTPError):
            urlopen(req, timeout=5)


if __name__ == "__main__":
    unittest.main()
