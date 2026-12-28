"""Check the actual bytes Git will see for evidence files."""

from pathlib import Path
import subprocess
import sys
import tempfile

if sys.argv[1] == "--current":
    files = Path(".limstack/fixtures").glob("*/*/input.json")
    inputs = [p.read_bytes() for p in files]
    subprocess.run(
        [
            sys.executable,
            "tests/test_workflow.py",
            "Workflow.test_rules_block_missing_evidence_and_recurrence",
        ],
        check=True,
    )
else:
    inputs = [(Path(sys.argv[1]) / "case").read_bytes().replace(b"{OPEN}", b"<" * 7)]

with tempfile.TemporaryDirectory() as folder:
    empty = Path(folder) / "empty"
    empty.touch()
    actual = Path(folder) / "fixture"
    for data in inputs:
        actual.write_bytes(data)
        result = subprocess.run(
            ["git", "diff", "--no-index", "--check", str(empty), str(actual)],
            capture_output=True,
        )
        if b"conflict marker" in result.stdout:
            print("ls-002")
            sys.exit(1)
        if result.returncode not in (0, 1) or result.stderr or result.stdout:
            sys.exit(2)
