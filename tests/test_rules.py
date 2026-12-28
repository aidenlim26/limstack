"""Check the repository's rulebook with the same runner shipped to users."""

from pathlib import Path
import re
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

    def test_instagram_asset(self):
        poster = "limstack-instagram.png"
        self.assertIn(poster, (ROOT / "README.md").read_text())
        self.assertIn(f'src="{poster}"', (ROOT / "index.html").read_text())
        data = (ROOT / poster).read_bytes()
        self.assertEqual(data[:8], bytes.fromhex("89504e470d0a1a0a"))
        self.assertEqual(int.from_bytes(data[16:20], "big"), 1080)
        self.assertEqual(int.from_bytes(data[20:24], "big"), 1350)

    def test_static_harness(self):
        board = ElementTree.parse(ROOT / "limstack.svg").getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertFalse(board.findall(".//s:script", ns))
        self.assertFalse(board.findall(".//s:image", ns))
        self.assertEqual(board.get("viewBox"), "0 0 1600 2000")
        title = board.findtext("s:title", namespaces=ns)
        self.assertIn("limstack", title)
        self.assertIn("agent harness", title.lower())

        # The same four lifelines must carry the run through review and repair.
        group = board.find("s:g[@id='lifelines']", ns)
        lanes = [
            line.get("d")
            for line in group.findall("s:path", ns)
            if line.get("stroke-dasharray") and "V" in line.get("d")
        ]
        self.assertEqual(len(lanes), 4)
        repair = board.find("s:g[@id='repair']", ns)
        self.assertIn("LINT_RULES.md", "".join(repair.itertext()))
        worker_node = board.find("s:g[@id='execution']/s:rect[@rx='4']", ns)
        worker_y = float(worker_node.get("y")) + float(worker_node.get("height")) / 2
        vertical = [
            float(y)
            for path in repair.findall("s:path", ns)
            for y in re.findall(r"V([0-9]+)", path.get("d", ""))
        ]
        self.assertIn(worker_y, vertical)
        self.assertIn(
            "local commit", "".join(board.find("s:g[@id='accept']", ns).itertext())
        )
        self.assertEqual(
            (ROOT / "limstack.png").read_bytes()[16:24],
            bytes.fromhex("00000c8000000fa0"),
        )
        self.assertNotIn("Limstack", "".join(board.itertext()))


if __name__ == "__main__":
    unittest.main()
