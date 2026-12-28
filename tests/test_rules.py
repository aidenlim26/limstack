"""Check the repository's rulebook with the same runner shipped to users."""

from pathlib import Path
import re
import sys
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "limstack/scripts"))
import limstack


class Repository(unittest.TestCase):
    def test_rulebook(self):
        limstack.audit(ROOT, {})
        self.assertGreaterEqual(len(limstack.registry(ROOT)), 2)

    def test_readme_links(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", readme):
            link = urlsplit(target)
            if link.scheme or not link.path:
                continue
            with self.subTest(target=target):
                self.assertTrue(
                    (ROOT / unquote(link.path)).exists(),
                    f"Update the broken README link to {target}",
                )


if __name__ == "__main__":
    unittest.main()
