import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import asset_fanout as fan  # noqa: E402

GOOD = 'import json\nprint(json.dumps([[0,0,0,2,2,2,"#ff0000","s"],[0,2,0,1,1,1,"#00ff00","n"]]))\n'
FAKE_WORKER = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
prompt = sys.argv[-1]
if "verdict.json" in prompt:
    Path("verdict.json").write_text(json.dumps({"score": 7, "gaps": ["flat"]}))
else:
    Path("build.py").write_text(%r)
''' % GOOD


class AssetFanoutTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_workers_get_no_way_to_run_programs(self):
        allowed = {r["action"] for r in fan.WORKER_CONFIG["permissions"] if r["effect"] == "allow"}
        self.assertEqual(allowed, {"read", "edit", "glob", "grep"})

    def test_bad_block_lists_are_refused(self):
        ok = [0, 0, 0, 1, 1, 1, "#aabbcc", "s"]
        self.assertEqual(fan.check_blocks([ok]), [ok])
        for bad in ([], {}, [ok[:7]], [ok] * 3000, [[0, 0, 0, 1e9, 1, 1, "#aabbcc", "s"]],
                    [[0, 0, 0, 1, 1, 1, "red", "s"]], [[float("nan"), 0, 0, 1, 1, 1, "#aabbcc", "s"]],
                    [[0, 0, 0, 1, 1, 1, "#aabbcc", "x"]]):
            with self.assertRaises(ValueError):
                fan.check_blocks(bad)

    @unittest.skipUnless(shutil.which("bwrap"), "bwrap not installed")
    def test_worker_code_cannot_read_home_or_reach_the_network(self):
        script = self.dir / "build.py"
        script.write_text(
            "import os, socket, json\n"
            f"seen = os.path.exists({str(Path.home() / '.config')!r})\n"
            "try:\n    socket.create_connection(('1.1.1.1', 443), 1); net = True\nexcept OSError:\n    net = False\n"
            "print(json.dumps([seen, net]))\n")
        self.assertEqual(json.loads(fan.run_sandboxed(script)), [False, False])

    @unittest.skipUnless(shutil.which("bwrap") and shutil.which("blender"), "needs bwrap and Blender")
    def test_a_batch_produces_blocks_a_render_and_a_verdict_per_asset(self):
        worker = self.dir / "opencode"
        worker.write_text(FAKE_WORKER)
        worker.chmod(0o755)
        ref = self.dir / "ref.png"
        ref.write_bytes(b"png")
        batch = {"jobs": [{"id": name, "type": "model", "ask": "a box", "refs": [str(ref)]} for name in ("a", "b")]}
        os.environ["ASSET_FANOUT_OPENCODE"] = str(worker)
        self.addCleanup(os.environ.pop, "ASSET_FANOUT_OPENCODE")
        results = fan.run_batch(batch, self.dir / "out", rounds=1)
        self.assertEqual([r["id"] for r in results], ["a", "b"])
        for r in results:
            self.assertEqual((r["score"], r["blocks"]), (7, 2), r)
            self.assertTrue(Path(r["render"]).stat().st_size > 1000)

    @unittest.skipUnless(shutil.which("bwrap"), "bwrap not installed")
    def test_picture_and_studio_jobs_hand_over_what_the_worker_wrote(self):
        worker = self.dir / "opencode"
        worker.write_text(FAKE_WORKER.replace('Path("build.py")', 'Path("effect.luau")') .replace(
            "else:", "elif 'prompt.txt' in Path('brief.md').read_text():\n    Path('prompt.txt').write_text('a coin')\nelse:"))
        painter = self.dir / "imagegen"
        painter.write_text("#!/bin/sh\nwhile [ \"$1\" != -o ]; do shift; done\nprintf png > \"$2\"\n")
        worker.chmod(0o755)
        painter.chmod(0o755)
        for name, value in (("ASSET_FANOUT_OPENCODE", worker), ("ASSET_FANOUT_IMAGEGEN", painter)):
            os.environ[name] = str(value)
            self.addCleanup(os.environ.pop, name)
        batch = {"jobs": [{"id": "coin", "type": "icon", "ask": "a coin", "refs": []},
                          {"id": "slash", "type": "vfx", "ask": "a slash", "refs": []}]}
        coin, slash = fan.run_batch(batch, self.dir / "out", rounds=1)
        self.assertEqual((coin["score"], coin["error"]), (7, ""), coin)
        self.assertTrue(coin["render"].endswith("render.png"))
        self.assertEqual((slash["score"], slash["files"], slash["error"]), (None, ["effect.luau"], ""), slash)

    def test_an_id_cannot_leave_the_output_folder(self):
        with self.assertRaises(ValueError):
            fan.run_batch({"jobs": [{"id": "../x", "type": "model", "ask": "a", "refs": []}]}, self.dir / "out")


if __name__ == "__main__":
    unittest.main()
