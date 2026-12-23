"""Unit tests for viral story captions, tag stripping, Blender style presets, and CLI --style override."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import cli, store  # noqa: E402
from openro.video import blender_stage, plan as plans, voice, words  # noqa: E402


class StoryCaptions(unittest.TestCase):
    def test_strip_tags_preserves_normal_punctuation(self):
        self.assertEqual(voice.strip_tags("If your flame goes *OUT*, you turn to !ICE!"), "If your flame goes OUT, you turn to ICE")
        self.assertEqual(voice.strip_tags("How is he still *WALKING*?"), "How is he still WALKING?")
        self.assertEqual(voice.strip_tags("Wait! Who is ?THERE?"), "Wait! Who is THERE")
        self.assertEqual(voice.strip_tags("It was \u2018cold\u2019."), "It was 'cold'.")

    def test_parse_token_colors(self):
        self.assertEqual(words.parse_token("*out*,"), ("OUT,", "lime"))
        self.assertEqual(words.parse_token("!ice!"), ("ICE", "danger"))
        self.assertEqual(words.parse_token("?why?"), ("WHY", "gold"))
        self.assertEqual(words.parse_token("hello"), ("hello", "plain"))
        self.assertEqual(words.parse_token("How?"), ("How?", "plain"))

    def test_story_filter_uses_colors_and_stacked_y(self):
        with tempfile.TemporaryDirectory() as temp:
            filt = words.story("If it goes *OUT*, you turn to !ICE! ?NOW?", 3.0, Path(temp), "0")
        self.assertIn(words.LIME, filt)
        self.assertIn(words.DANGER, filt)
        self.assertIn(words.GOLD, filt)
        self.assertIn(f"y={words.STORY_Y}", filt)
        self.assertIn("borderw=10", filt)
        self.assertIn("shadowcolor=black@0.55", filt)

    def test_default_spoken_mode_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            filt = words.spoken("It was *not* there.", 2.0, Path(temp), "0")
        self.assertIn(words.WARM, filt)
        self.assertNotIn(words.LIME, filt)
        self.assertIn(f"y={words.LOW}", filt)


class StylePlans(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, True)
        change = mock.patch.dict(os.environ, {"OPENRO_GAMES": str(self.temp / "games")})
        change.start()
        self.addCleanup(change.stop)
        store.save_game("flame", {"name": "Flame", "slug": "flame"})
        self.media = store.game_dir("flame") / "media"
        self.media.mkdir(parents=True, exist_ok=True)

    def write_plan(self, name: str, **data) -> Path:
        p = self.media / name
        p.write_text(json.dumps(data), encoding="utf-8")
        return p

    def test_blender_style_auto_enables_story_captions(self):
        p = self.write_plan(
            "s.json",
            style="storybook-knit",
            cast={"kid": {"sweater": "blue", "flame": 1.0, "freckles": True}},
            shots=[{"seconds": 5.5, "say": "Hello", "scene": {"in": "street", "who": [{"is": "kid", "does": "stand"}]}}],
        )
        loaded = plans.read(p)
        self.assertEqual(loaded["style"], "storybook-knit")
        self.assertEqual(loaded["captions"], "story")

    def test_default_style_keeps_default_captions(self):
        p = self.write_plan(
            "d.json",
            cast={"kid": {"shirt": "blue"}},
            shots=[{"seconds": 5.5, "say": "Hello", "scene": {"in": "street", "who": [{"is": "kid"}]}}],
        )
        loaded = plans.read(p)
        self.assertEqual(loaded["style"], "studio")
        self.assertEqual(loaded["captions"], "default")

    def test_invalid_style_and_captions_rejected(self):
        bad_style = self.write_plan("bs.json", style="clay-vision", shots=[{"seconds": 5.5, "scene": {"in": "street"}}])
        with self.assertRaises(store.Stop):
            plans.read(bad_style)
        bad_cap = self.write_plan("bc.json", captions="neon", shots=[{"seconds": 5.5, "scene": {"in": "street"}}])
        with self.assertRaises(store.Stop):
            plans.read(bad_cap)

    def test_missing_blender_gives_clear_error(self):
        p = self.write_plan("b.json", style="vinyl-toy", shots=[{"seconds": 5.5, "scene": {"in": "street"}}])
        loaded = plans.read(p)
        with mock.patch.object(shutil, "which", return_value=None):
            with self.assertRaises(store.Stop) as ctx:
                blender_stage.film("flame", loaded, self.media / "scenes")
        self.assertIn("Blender is not installed", str(ctx.exception))

    def test_cache_hash_differs_across_styles(self):
        shot = {"frames": 45, "scene": {"in": "hill", "light": "night"}}
        p1 = {"style": "storybook-knit", "cast": {}, "shots": [dict(shot)]}
        p2 = {"style": "comic-block", "cast": {}, "shots": [dict(shot)]}
        out1 = blender_stage._acted(p1, self.media / "scenes")
        out2 = blender_stage._acted(p2, self.media / "scenes")
        self.assertNotEqual(out1[0][1]["file"], out2[0][1]["file"])

    def test_cli_style_override_routes_to_blender_stage(self):
        self.write_plan(
            "ov.json",
            cast={"kid": {"shirt": "blue"}},
            shots=[{"seconds": 5.5, "say": "Hi", "scene": {"in": "street", "who": [{"is": "kid"}]}}],
        )
        seen = {}

        def fake_look(slug, plan, folder, sheet):
            seen["style"] = plan["style"]
            seen["captions"] = plan["captions"]
            return []

        with mock.patch.object(blender_stage, "look", side_effect=fake_look), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = cli.main(["video", "ov.json", "--game", "flame", "--look", "--style", "comic-block"])
        self.assertEqual(code, 0)
        self.assertEqual(seen, {"style": "comic-block", "captions": "story"})


if __name__ == "__main__":
    unittest.main()
