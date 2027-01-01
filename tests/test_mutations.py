"""Mutate the real approval guards in disposable copies and run the model oracle."""

import ast
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class MutationTest(unittest.TestCase):
    def test_model_kills_inverted_approval_comparisons(self):
        root = Path(__file__).resolve().parents[1]
        policy = root / "limstack/scripts/assurance.py"
        tree = ast.parse(policy.read_text())
        approve = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "approve"
        )
        guards = [
            node
            for node in ast.walk(approve)
            if isinstance(node, ast.Compare) and isinstance(node.ops[0], ast.NotEq)
        ]
        self.assertGreaterEqual(
            len(guards), 3, "Update mutations for the approval policy"
        )
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "tests").mkdir()
            (work / "limstack/scripts").mkdir(parents=True)
            test = work / "tests/test_assurance.py"
            shutil.copyfile(root / "tests/test_assurance.py", test)
            for guard in [None, *guards]:
                with self.subTest(guard=ast.unparse(guard) if guard else "baseline"):
                    if guard:
                        guard.ops[0] = ast.Eq()
                    (work / "limstack/scripts/assurance.py").write_text(
                        ast.unparse(tree)
                    )
                    if guard:
                        guard.ops[0] = ast.NotEq()
                    result = subprocess.run(
                        [
                            sys.executable,
                            "-I",
                            "-B",
                            "-m",
                            "unittest",
                            "discover",
                            "-s",
                            "tests",
                            "-k",
                            "test_approval_model",
                        ],
                        cwd=work,
                        text=True,
                        capture_output=True,
                        timeout=15,
                    )
                    self.assertIn("Ran 1 test", result.stderr)
                    self.assertEqual(
                        result.returncode, int(guard is not None), result.stderr
                    )
                    if guard:
                        self.assertIn("FAILED (failures=1)", result.stderr)
