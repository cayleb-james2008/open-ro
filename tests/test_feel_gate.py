import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import feel_gate as gate  # noqa: E402

# Says "cannot tell" for the blue picture, and fails if a folder name gives the moment away.
FAKE_WORKER = '''#!/usr/bin/env python3
import json, random, sys
from pathlib import Path
prompt = sys.argv[-1]
if "probe.png" in prompt:
    Path("answer.json").write_text(json.dumps({"number": NUMBER}))
elif "verdict.json" in prompt:
    ok = "cannot tell" not in prompt.split("ANSWERS:")[1].split("Write verdict.json")[0]
    Path("verdict.json").write_text(json.dumps({"did": ok, "got": ok, "next": ok}))
else:
    from PIL import Image
    assert "silent" not in str(Path.cwd()), "the folder name leaks the moment"
    blue = Image.open("pair.png").getpixel((500, 400))[2] > 200
    said = "cannot tell" if blue else "opened a chest"
    Path("answer.json").write_text(json.dumps({"did": said, "got": said, "next": said}))
'''


class FeelGateTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        Image.new("RGB", (320, 180), "red").save(self.dir / "a.png")
        Image.new("RGB", (320, 180), "blue").save(self.dir / "b.png")
        self.moments = [{"id": i, "before": str(self.dir / p), "after": str(self.dir / p), "truth": "Opened a chest."}
                        for i, p in (("loud", "a.png"), ("silent", "b.png"))]

    def fake(self, number):
        worker = self.dir / "worker.py"
        worker.write_text(FAKE_WORKER.replace("NUMBER", number))
        worker.chmod(0o755)
        os.environ["ASSET_FANOUT_OPENCODE"] = str(worker)
        self.addCleanup(os.environ.pop, "ASSET_FANOUT_OPENCODE", None)

    def test_a_tap_the_stranger_cannot_read_fails(self):
        real = gate.random.randint
        gate.random.randint = lambda a, b: 4321
        self.addCleanup(setattr, gate.random, "randint", real)
        self.fake("4321")
        results = gate.run(self.moments, self.dir / "out")
        self.assertEqual([r["passed"] for r in results], [True, False])
        self.assertIn("| silent | FAIL", (self.dir / "out/REPORT.md").read_text())

    def test_a_model_that_cannot_see_is_refused(self):
        self.fake("1")
        with self.assertRaisesRegex(ValueError, "could not read"):
            gate.run(self.moments, self.dir / "out")

    def test_a_missing_picture_is_refused(self):
        self.moments[0]["after"] = str(self.dir / "gone.png")
        with self.assertRaisesRegex(ValueError, "no such picture"):
            gate.run(self.moments, self.dir / "out")


if __name__ == "__main__":
    unittest.main()
