"""Check the repository's rulebook with the same runner shipped to users."""

from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "limstack/scripts"))
import limstack


class Repository(unittest.TestCase):
    def test_rulebook(self):
        limstack.audit(ROOT, {})
        self.assertGreaterEqual(len(limstack.registry(ROOT)), 2)

    def test_static_board(self):
        board = ElementTree.parse(ROOT / "limstack.svg").getroot()
        self.assertEqual(len(board.findall("{http://www.w3.org/2000/svg}g")), 8)
        self.assertFalse(board.findall(".//{http://www.w3.org/2000/svg}script"))
        self.assertEqual(
            (ROOT / "limstack.png").read_bytes()[16:24],
            bytes.fromhex("00000c8000000fa0"),
        )
        self.assertNotIn("Limstack", "".join(board.itertext()))


if __name__ == "__main__":
    unittest.main()
