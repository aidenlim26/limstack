"""Exercise the repository's installation and process boundaries."""

from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import check_architecture


class Architecture(unittest.TestCase):
    def test_existing_scripts_pass(self):
        self.assertEqual(check_architecture.main(), 0)

    def test_supported_imports_and_process_calls(self):
        sources = {
            "limstack.py": (
                "from assurance import Assurance\n"
                "from routing import classify\n"
                "def launch_monitor():\n"
                "    from monitor import launch\n"
                "from subprocess import run as execute\n"
                "execute(['git', 'status'], shell=False)\n"
            ),
            "monitor.py": (
                "from observe import Sessions\n"
                "import subprocess as child\n"
                "child.Popen(['python', '--version'])\n"
            ),
            "assurance.py": (
                "from pathlib import Path\n"
                "import os\n"
                "os.replace('temporary', 'evidence')\n"
            ),
        }
        for path, source in sources.items():
            with self.subTest(path=path):
                self.assertEqual(check_architecture.check_source(path, source), [])

    def test_forbidden_imports(self):
        cases = (
            ("limstack.py", "import requests", "Disallowed import requests"),
            ("monitor.py", "from limstack import git", "Disallowed import limstack.git"),
            ("routing.py", "import monitor as ui", "Disallowed import monitor"),
            ("observe.py", "import routing", "Disallowed import routing"),
            ("assurance.py", "from routing import resolve", "Disallowed import routing.resolve"),
            ("assurance.py", "from .limstack import git", "Use absolute imports"),
            ("assurance.py", "from subprocess import run as execute", "Process module subprocess"),
            ("assurance.py", "import multiprocessing.pool", "Process module multiprocessing"),
            ("new_helper.py", "import subprocess", "Process module subprocess"),
            ("limstack.py", "from os import *", "Disallowed import os.*"),
        )
        for path, source, message in cases:
            with self.subTest(path=path, source=source):
                errors = check_architecture.check_source(path, source)
                self.assertEqual(len(errors), 1, errors)
                self.assertTrue(errors[0].startswith(f"{path}:1: "))
                self.assertIn(message, errors[0])

    def test_forbidden_process_calls(self):
        cases = (
            ("import os as platform", "platform.system('git status')", "os.system"),
            ("import asyncio.subprocess as child", "child.create_subprocess_shell(command)",
             "asyncio.subprocess.create_subprocess_shell"),
            ("from concurrent import futures as workers", "workers.ProcessPoolExecutor()",
             "concurrent.futures.ProcessPoolExecutor"),
            ("import subprocess as child", "child.run(command, shell=True)", "subprocess.run"),
            ("from subprocess import Popen as spawn", "spawn(command, shell=flag)", "subprocess.Popen"),
            ("import subprocess as child", "child.getoutput(command)", "subprocess.getoutput"),
        )
        for imports, call, name in cases:
            with self.subTest(call=call):
                errors = check_architecture.check_source("limstack.py", f"{imports}\n{call}\n")
                self.assertEqual(len(errors), 1, errors)
                self.assertTrue(errors[0].startswith("limstack.py:2: "))
                self.assertIn(name, errors[0])

    def test_failure_exits_nonzero_and_names_the_runtime_file(self):
        with TemporaryDirectory() as directory:
            scripts = Path(directory)
            (scripts / "assurance.py").write_text("import subprocess\n")
            stderr = StringIO()
            with patch.object(check_architecture, "SCRIPTS", scripts), redirect_stderr(stderr):
                self.assertEqual(check_architecture.main(), 1)
        self.assertIn("limstack/scripts/assurance.py:1: Process module subprocess", stderr.getvalue())
