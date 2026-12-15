import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sprite_bleed_check.py"


def make_sheet(path: Path, cols=4, rows=3, cw=64, ch=64, bg=(0, 0, 0, 0)) -> tuple[Image.Image, Path]:
    im = Image.new("RGBA", (cols * cw, rows * ch), bg)
    draw = ImageDraw.Draw(im)
    for r in range(rows):
        for c in range(cols):
            x0, y0 = c * cw, r * ch
            draw.rectangle([x0 + 16, y0 + 16, x0 + cw - 17, y0 + ch - 17], fill=(220, 60, 80, 255))
    im.save(path)
    return im, path


class SpriteBleedCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test-bleed-"))

    def run_cli(self, *args: str):
        r = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)
        return r, json.loads(r.stdout)

    def test_clean_padded_sheet_passes(self):
        _, sheet = make_sheet(self.tmp / "clean.png")
        dbg = self.tmp / "dbg.png"
        r, rep = self.run_cli(str(sheet), "--cols", "4", "--rows", "3", "--debug-out", str(dbg))
        self.assertEqual(r.returncode, 0, rep)
        self.assertTrue(rep["passed"])
        self.assertTrue(dbg.is_file())

    def test_border_bleed_and_cross_seam_aura_fail_with_exact_cell_fields(self):
        im, sheet = make_sheet(self.tmp / "bleed.png")
        d = ImageDraw.Draw(im)
        # Aura bleeding from cell 6 (row 1, col 1) right edge into cell 7 (row 1, col 2) left edge
        d.rectangle([2 * 64 - 4, 64 + 20, 2 * 64 + 3, 64 + 40], fill=(255, 180, 40, 255))
        im.save(sheet)
        dbg = self.tmp / "bleed_dbg.png"
        r, rep = self.run_cli(str(sheet), "--cols", "4", "--rows", "3", "--debug-out", str(dbg))
        self.assertEqual(r.returncode, 1)
        self.assertFalse(rep["passed"])
        findings = rep["results"][0]["findings"]
        cell7_left = [f for f in findings if f["cell_index"] == 7 and f["edge"] == "L"]
        self.assertTrue(cell7_left, findings)
        self.assertGreater(cell7_left[0]["bleed_px"], 0)
        self.assertGreater(cell7_left[0]["connected_cross_seam_px"], 0)
        self.assertTrue(dbg.is_file())

    def test_detached_edge_hugging_fragment_in_cell_7_fails(self):
        im, sheet = make_sheet(self.tmp / "detached.png")
        d = ImageDraw.Draw(im)
        # Disconnected stray aura fragment hugging left edge of cell 7 (x=128..131, disconnected from main body at 144..)
        d.rectangle([2 * 64 + 1, 64 + 18, 2 * 64 + 4, 64 + 34], fill=(200, 80, 255, 255))
        im.save(sheet)
        r, rep = self.run_cli(str(sheet), "--cols", "4", "--rows", "3")
        self.assertEqual(r.returncode, 1)
        findings = rep["results"][0]["findings"]
        cell7 = [f for f in findings if f["cell_index"] == 7 and f["edge"] == "L"]
        self.assertTrue(cell7, findings)
        self.assertGreaterEqual(cell7[0]["detached_edge_components"], 1)

    def test_opaque_chroma_key_sheet_detects_bleed(self):
        im, sheet = make_sheet(self.tmp / "chroma.png", bg=(255, 0, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle([64 - 2, 20, 64 + 2, 40], fill=(40, 220, 255, 255))
        im.save(sheet)
        r, rep = self.run_cli(str(sheet), "--cols", "4", "--rows", "3", "--bg", "auto")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(rep["passed"])

    def test_flat_hard_cropped_aura_inside_margin_fails(self):
        """Wiping the outer 4px border flat leaves an abrupt straight cut line instead of tapered FX."""
        im, sheet = make_sheet(self.tmp / "hard_crop.png")
        d = ImageDraw.Draw(im)
        # Bright cyan/orange aura cut flat at x = 64 - 5 (dist=4 from right cell border, outside 3px seam!)
        d.rectangle([38, 18, 59, 44], fill=(60, 230, 255, 255))
        im.save(sheet)
        r, rep = self.run_cli(str(sheet), "--cols", "4", "--rows", "3")
        self.assertEqual(r.returncode, 1)
        findings = rep["results"][0]["findings"]
        cell1_r = [f for f in findings if f["cell_index"] == 1 and f["edge"] == "R"]
        self.assertTrue(cell1_r, findings)
        self.assertGreater(cell1_r[0]["hard_clip_px"], 0)

    def test_dark_outlined_body_feet_and_wing_at_4px_padding_pass(self):
        """Black-outlined character feet/wings resting 4-5px inside cell must not false-positive."""
        im = Image.new("RGBA", (2 * 64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for c in range(2):
            x0 = c * 64
            # Torso + two distinct black-outlined boots landing at y = 64 - 5 (dist=4)
            d.rectangle([x0 + 18, 12, x0 + 45, 50], fill=(18, 20, 26, 255))
            d.rectangle([x0 + 20, 14, x0 + 43, 48], fill=(210, 90, 60, 255))
            d.rectangle([x0 + 16, 48, x0 + 28, 59], fill=(16, 16, 20, 255))
            d.rectangle([x0 + 34, 48, x0 + 46, 59], fill=(16, 16, 20, 255))
            # Straight dark-outlined wing edge on the right at x = x0 + 59 (dist=4)
            d.rectangle([x0 + 46, 18, x0 + 59, 44], fill=(18, 18, 22, 255))
            # Small dark-blue 4px head crest tip at y = 5 (dist=5)
            d.rectangle([x0 + 29, 5, x0 + 32, 11], fill=(20, 52, 120, 255))
        sheet = self.tmp / "outlined_body.png"
        im.save(sheet)
        r, rep = self.run_cli(str(sheet), "--cols", "2", "--rows", "1")
        self.assertEqual(r.returncode, 0, rep)
        self.assertTrue(rep["passed"], rep)


if __name__ == "__main__":
    unittest.main()
