"""Check the finite approval model and command round trips deterministically."""

from itertools import product
from pathlib import Path
import random
import shlex
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "limstack/scripts"))
from assurance import Gate, Receipt, select


class Assurance(unittest.TestCase):
    def test_approval_model(self):
        fast = Gate.parse("static", "lint")
        full = Gate.parse("behavior", "test")
        plans = [(), (fast,), (full,), (fast, full), (full, fast)]
        for verified, head, approval in product(("", "a", "b"), repeat=3):
            for passed, required in product(plans, repeat=2):
                expected = bool(
                    head
                    and len({verified, head, approval}) == 1
                    and required
                    and passed == required
                )
                try:
                    Receipt(verified, passed).approve(head, approval, required)
                except ValueError:
                    actual = False
                else:
                    actual = True
                self.assertEqual(
                    actual, expected, (verified, head, approval, passed, required)
                )

    def test_incomplete_evidence_fails_closed(self):
        row = {"kind": "model", "command": "check", "outcome": "passed"}
        for bad in [
            None,
            {},
            {"outcome": "passed"},
            dict(row, outcome="running"),
            dict(row, outcome="failed"),
        ]:
            with self.assertRaises(ValueError):
                Receipt.read({"revision": "a", "results": [row, bad]})

    def test_command_replay(self):
        rng = random.Random(712)
        for _ in range(400):
            argv = (
                "tool",
                "".join(rng.choices("ab 中'\\\"$;\n\t", k=rng.randrange(32))),
            )
            self.assertEqual(Gate.parse("eval", shlex.join(argv)).argv, argv)

    def test_stage_contract(self):
        fast = [["static", "lint"]]
        full = [["behavior", "test"]]
        self.assertEqual(
            [g.argv for g in select(fast, full, [], "worker")], [("lint",)]
        )
        self.assertEqual(
            [g.argv for g in select(fast, full, ["build"], "candidate")],
            [("lint",), ("test",), ("build",)],
        )
        with self.assertRaises(ValueError):
            select([], full, [], "worker")
