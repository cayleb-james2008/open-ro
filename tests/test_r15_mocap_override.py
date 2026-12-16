"""A captured clip in assets/r15_anims/mocap replaces the hand-made one and keeps the captured arms."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import r15_anim_forge as forge


@unittest.skipUnless(Path(forge.DEFAULT_JSON_DIR).is_dir(), "needs the forge's captured base clips on this machine")
class MocapOverride(unittest.TestCase):
    def test_mocap_replaces_clip(self):
        pose = {j: [0.0, 0.0, 0.0, 1.0] for j in forge.JOINTS}
        pose["RightUpperArm"] = [0.6, 0.0, 0.0, 0.8]
        with tempfile.TemporaryDirectory() as d:
            Path(d, "R15_AnimeSprint.json").write_text(json.dumps(
                {"fps": 30, "duration": 0.0667, "poses": [pose, pose], "heights": [0.5, 0.25]}))
            with mock.patch.object(forge, "MOCAP_DIR", d):
                bank = forge.emit_luau(forge.DEFAULT_JSON_DIR)
        clip = bank.split("R15AnimBank.R15_AnimeSprint = {")[1].split("\n}\n")[0]
        self.assertIn("duration = 0.0667", clip)
        self.assertIn("LowerTorso = pq(0, 0.5, 0, 0, 0, 0, 1)", clip)
        self.assertIn("RightUpperArm = q(0.6, 0, 0, 0.8)", clip)


if __name__ == "__main__":
    unittest.main()
