import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

SCRIPT = Path(__file__).with_name("bar_check.py")


def clip(folder: Path, path: list[int], colour=(255, 60, 40)) -> Path:
    folder.mkdir()
    for i, x in enumerate(path):
        im = Image.new("RGB", (320, 180), (60, 200, 60))
        ImageDraw.Draw(im).rectangle([x, 60, x + 60, 120], fill=colour)
        im.save(folder / f"{i:03}.png")
    return folder


class BarCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ref = clip(self.tmp / "ref", [20 + 10 * i for i in range(20)])

    def run_check(self, ours):
        r = subprocess.run([sys.executable, str(SCRIPT), str(self.ref), str(ours), "-o", str(self.tmp / "s.png")],
                           capture_output=True, text=True)
        return r, json.loads(r.stdout)

    def test_same_motion_passes(self):
        r, report = self.run_check(clip(self.tmp / "same", [20 + 10 * i for i in range(20)]))
        self.assertEqual((r.returncode, report["gaps"]), (0, []))
        self.assertTrue((self.tmp / "s.png").is_file())

    def test_choppy_motion_is_reported(self):
        r, report = self.run_check(clip(self.tmp / "choppy", [20 + 40 * (i // 4) for i in range(20)]))
        self.assertEqual(r.returncode, 1)
        self.assertTrue(any("stutter" in g for g in report["gaps"]), report["gaps"])

    def test_dull_colours_are_reported(self):
        flat = Image.new("RGB", (320, 180), (90, 90, 90))
        flat.save(self.tmp / "grey.png")
        Image.open(self.ref / "000.png").save(self.tmp / "ref.png")
        self.ref = self.tmp / "ref.png"
        r, report = self.run_check(self.tmp / "grey.png")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(any("saturation" in g for g in report["gaps"]), report["gaps"])


if __name__ == "__main__":
    unittest.main()
