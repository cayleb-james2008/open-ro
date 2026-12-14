import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import vfx_flipbook as vfx


class Flipbooks(unittest.TestCase):
    def test_every_effect_is_white_layered_animated_and_clear_of_the_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            vfx.build(Path(tmp))
            for name in vfx.EFFECTS:
                for layer in vfx.LAYERS:
                    im = np.array(Image.open(Path(tmp) / f"{name}_{layer}.png"))
                    self.assertEqual(im.shape, (1024, 1024, 4))
                    self.assertTrue((im[..., :3] == 255).all(), "layers are white so the game can colour them")
                    frames = [im[r * 256:(r + 1) * 256, c * 256:(c + 1) * 256, 3] for r in range(4) for c in range(4)]
                    for f in frames:
                        self.assertEqual(int(f[:4].max()) + int(f[-4:].max()) + int(f[:, :4].max()) + int(f[:, -4:].max()), 0)
                    self.assertGreater(sum(f.any() for f in frames), 10, f"{name}_{layer} is mostly empty")
                    self.assertFalse(np.array_equal(frames[2], frames[9]), f"{name}_{layer} does not move")


if __name__ == "__main__":
    unittest.main()
