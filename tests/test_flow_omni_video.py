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


if __name__ == "__main__":
    unittest.main()
