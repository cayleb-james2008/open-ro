import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "flow_omni_video.py"


def _load():
    spec = importlib.util.spec_from_file_location("flow_omni_video", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class FlowOmniVideoSelectorTests(unittest.TestCase):
    def test_tile_aria_selector_preserves_unicode_ellipsis(self):
        flow = _load()
        name = 'Roblox warrior dashing… "clip 1"'
        sel = flow.tile_aria_selector(name)
        self.assertIn("…", sel)
        self.assertNotIn("\\u2026", sel)
        self.assertEqual(
            sel,
            'flow-grid-tile-container[aria-label="Roblox warrior dashing… \\"clip 1\\""]',
        )

    def test_extract_previz_endpoints_from_mp4(self):
        import subprocess
        import tempfile

        flow = _load()
        with tempfile.TemporaryDirectory(prefix="flow-previz-") as td:
            root = Path(td)
            mp4 = root / "previz.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=0x114488:s=360x640:r=15:d=1.5", "-pix_fmt", "yuv420p", str(mp4)],
                check=True,
                capture_output=True,
            )
            st, en = flow._extract_previz_endpoints(mp4, root / "frames")
            self.assertTrue(st.is_file() and st.stat().st_size > 100)
            self.assertTrue(en.is_file() and en.stat().st_size > 100)


if __name__ == "__main__":
    unittest.main()
