"""Enforce file ownership after refreshing dependencies."""

import json
from pathlib import Path
import subprocess
import sys

if sys.argv[1] == "--current":
    subprocess.run(
        [
            sys.executable,
            "tests/test_workflow.py",
            "Workflow.test_parallel_history_and_stale_evidence",
        ],
        check=True,
    )
else:
    sys.path.insert(0, str(Path("limstack/scripts").resolve()))
    import limstack

    case = json.loads((Path(sys.argv[1]) / "changes.json").read_text())

    def replay(*args, cwd):
        if args[0] == "rev-list":
            return "merge"
        if args[0] == "show":
            return "worker dependency"
        if args[0] == "merge-tree":
            return "automatic"
        if args[0] == "diff":
            return "\0".join(case[args[-2]])
        raise RuntimeError(args)

    limstack.git = replay
    try:
        limstack.ownership(Path.cwd(), "base", ["owned"], ["dependency"])
    except ValueError as exc:
        if not str(exc).startswith("Unowned path "):
            raise
        print("ls-001")
        print(exc)
        sys.exit(1)
