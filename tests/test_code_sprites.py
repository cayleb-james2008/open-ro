import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import asset_fanout as fan  # noqa: E402
import code_sprites as sprites  # noqa: E402
from PIL import Image  # noqa: E402

HERO = ROOT / "skills/openro-quality/code-sprites/characters/cursed_vessel.json"
FAKE_WORKER = '''#!/usr/bin/env python3
import json, shutil, sys
from pathlib import Path
if "verdict.json" in sys.argv[-1]:
    Path("verdict.json").write_text(json.dumps({"score": 7, "gaps": []}))
else:
    shutil.copy(%r, "character.json")
''' % str(HERO)


class CodeSpritesTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_the_hero_renders_clean_game_sheets(self):
        report = sprites.render(HERO, self.dir / "a")
        self.assertEqual(report["problems"], [])
        atlas = json.loads((self.dir / "a/atlas.json").read_text())
        self.assertEqual(list(atlas), ["idle", "attack", "hit", "death"])
        for name, clip in atlas.items():
            sheet = Image.open(self.dir / "a" / clip["sheet"])
            self.assertLessEqual(max(sheet.size), 1024)
            self.assertTrue(set(sheet.getchannel("A").getdata()) <= {0, 255}, name)
            bottoms = {sheet.crop((x, y, x + w, y + h)).getbbox()[3] - h
                       for x, y, w, h in (f["rect"] for f in clip["frames"])}
            if name in ("idle", "attack"):  # feet stay on one line; hit and death leave the ground
                self.assertEqual(len(bottoms), 1, (name, bottoms))
        sprites.render(HERO, self.dir / "b")
        self.assertEqual((self.dir / "a/attack.png").read_bytes(), (self.dir / "b/attack.png").read_bytes())

    def test_enemies_face_left(self):
        spec = json.loads(HERO.read_text())
        (self.dir / "c.json").write_text(json.dumps(dict(spec, facing="left")))
        sprites.render(HERO, self.dir / "right", ["idle"])
        sprites.render(self.dir / "c.json", self.dir / "left", ["idle"])
        def first(d):
            x, y, w, h = json.loads((self.dir / d / "atlas.json").read_text())["idle"]["frames"][0]["rect"]
            return Image.open(self.dir / d / "idle.png").crop((x, y, x + w, y + h))
        self.assertEqual(first("left").tobytes(), first("right").transpose(Image.FLIP_LEFT_RIGHT).tobytes())

    def test_bad_character_files_are_refused(self):
        for bad in ({"base": "../x"}, {"parts": [{"bone": "tail", "color": "skin", "ellipse": [1, 1, 1, 1]}]},
                    {"parts": [{"bone": "head", "color": "skin", "poly": [[0, 0], [1e9, 0], [0, 1]]}]},
                    {"colors": {"hair": ["red", "#000000", "#000000"]}}, [], {"parts": [None]},
                    {"parts": [{"bone": "head", "color": "skin", "tone": 3, "poly": [[0, 0], [4, 0], [0, 4]]}]},
                    {"parts": [{"bone": "head", "color": "skin", "line": [[0, 0]] * 200}] * 30}):
            (self.dir / "bad.json").write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                sprites.render(self.dir / "bad.json", self.dir / "nope" / str(len(str(bad))), ["idle"])

    def test_a_sprite_job_is_drawn_and_judged(self):
        worker = self.dir / "opencode"
        worker.write_text(FAKE_WORKER)
        worker.chmod(0o755)
        ref = self.dir / "ref.png"
        ref.write_bytes(b"png")
        os.environ["ASSET_FANOUT_OPENCODE"] = str(worker)
        self.addCleanup(os.environ.pop, "ASSET_FANOUT_OPENCODE")
        [result] = fan.run_batch({"jobs": [{"id": "hero", "type": "sprite", "ask": "x", "refs": [str(ref)]}]},
                                 self.dir / "out", rounds=1)
        self.assertEqual((result["score"], result["error"]), (7, ""), result)
        self.assertTrue((self.dir / "out/hero/puppet/atlas.json").is_file())
        self.assertTrue((self.dir / "out/hero/sprite.character.example.json").is_file())


if __name__ == "__main__":
    unittest.main()
