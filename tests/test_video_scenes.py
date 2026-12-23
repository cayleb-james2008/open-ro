"""Acted shots: the pieces of a frame, a film that stops halfway, and plans that cannot be filmed. Studio is a stand-in here."""

import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from math import radians, tan
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import cli, store, toolbox, video  # noqa: E402
from openro.studio import link  # noqa: E402
from openro.video import frame, scenes  # noqa: E402

FFMPEG = toolbox.find("ffmpeg")


def png(wide: int, high: int, color) -> bytes:
    rows = b"".join(b"\0" + b"".join(bytes(color(x, y)) for x in range(wide)) for y in range(high))
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0))
            + part(b"IDAT", zlib.compress(rows, 1)) + part(b"IEND", b""))


def wall(x: float, y: float) -> tuple[int, int, int]:
    """The color of a wall one stud away: more red to the right, more green further up."""
    return (max(0, min(255, round(128 + x * 250))), max(0, min(255, round(128 + y * 170))), 90)


@unittest.skipUnless(FFMPEG, "ffmpeg is not on this computer")
class Pieces(unittest.TestCase):
    def test_the_pieces_join_to_what_one_camera_would_have_seen(self):
        for window in ((406, 330), (300, 260)):
            tiles = frame.best(window)
            self.assertGreater(tiles.count, 1)
            wide, high = window
            half = tan(radians(tiles.angle / 2))
            with tempfile.TemporaryDirectory() as temp:
                for n, up in enumerate(tiles.ups):
                    slope = tan(up)

                    def color(x, y):
                        across, above = ((x + 0.5) / wide * 2 - 1) * half * wide / high, (1 - (y + 0.5) / high * 2) * half
                        away = 1 - above * slope  # turning the camera back: how far this ray goes before it meets the wall
                        cos_up = 1 / (1 + slope * slope) ** 0.5
                        return wall(across / away / cos_up, (above + slope) / away)
                    (Path(temp) / f"00000-{n}.png").write_bytes(png(wide, high, color))
                out = Path(temp) / "whole.png"
                frame.join(tiles, Path(temp), 1, out)
                raw = Path(temp) / "small.rgb"
                video.ffmpeg("-v", "error", "-y", "-i", str(out), "-vf", "scale=9:16:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", str(raw))
                seen = raw.read_bytes()
            for row in range(16):
                for column in range(9):
                    want = wall(((column + 0.5) / 9 * 2 - 1) * frame.SIDE, (1 - (row + 0.5) / 16 * 2) * frame.TOP)
                    got = seen[(row * 9 + column) * 3:][:3]
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want)), 4, (window, row, column, tuple(got), want))


class StandIn:
    """Answers like the stage in Studio. `falls` is the picture at which Studio closes, `grows` the one at which its window changes."""

    def __init__(self, falls=None, grows=None, says=None):
        self.window, self.taken, self.sets, self.falls, self.grows, self.says = [406, 330], 0, [], falls, grows, says

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def luau(self, code, *_):
        if ".set(" in code:
            if self.says:
                raise store.Stop(f"Studio said no to execute_luau: C:\\x\\CommandExecution:1: {self.says}")
            self.sets.append(json.loads(code.partition("([")[2].partition("[")[2].rpartition("])")[0].rstrip("=").rpartition("]")[0]))
            return "ok"
        if "look()" in code:
            return json.dumps({"wrong": ["the face of sam is not in the picture"]})
        return json.dumps({"at": [0, 4, 0], "look": [0, 0, -1], "up": [0, 1, 0], "window": self.window})

    def picture(self, target, camera, look):
        self.taken += 1
        if self.taken == self.falls:
            raise link.Gone()
        if self.taken == self.grows:
            self.window = [500, 330]
        target = target.with_suffix(".png")
        shade = min(250, self.taken * 3)
        target.write_bytes(png(*self.window, lambda x, y: (shade, 80, 120)))
        return target


@unittest.skipUnless(FFMPEG, "ffmpeg is not on this computer")
class Filming(unittest.TestCase):
    CAST = {"sam": {"hair": "messy brown"}}

    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, True)
        change = mock.patch.dict(os.environ, {"OPENRO_GAMES": str(self.temp / "games")})
        change.start()
        self.addCleanup(change.stop)
        store.save_game("lemon", {"name": "Lemon", "slug": "lemon"})
        self.media = store.game_dir("lemon") / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        (self.media / "wide.png").write_bytes(png(64, 36, lambda x, y: (200, x * 3, y * 5)))
        quick = mock.patch.object(scenes, "LIGHT", (0, 0))
        quick.start()
        self.addCleanup(quick.stop)

    def shot(self, does="stand", seconds=0.5, **more):
        return {"seconds": seconds, "say": "Hi", "scene": {"in": "street", "who": [{"is": "sam", "does": does}], **more}}

    def run_it(self, studio, *shots, more=(), cast=CAST):
        plan = {"cast": cast, "shots": [*shots, {"clip": "wide.png", "seconds": 5, "say": "Lemon"}]}
        (self.media / "act.json").write_text(json.dumps(plan), encoding="utf-8")
        out, wrong = io.StringIO(), io.StringIO()
        with mock.patch.object(scenes, "opened", lambda slug: studio), redirect_stdout(out), redirect_stderr(wrong):
            code = cli.main(["video", "act.json", "--game", "lemon", *more])
        return code, out.getvalue() + wrong.getvalue()

    def test_a_film_goes_on_where_it_was_and_films_only_what_changed(self):
        each = frame.best((406, 330)).count
        studio = StandIn(falls=each * 6)
        code, said = self.run_it(studio, self.shot(), self.shot("wave"))
        self.assertEqual(code, 0, said)
        self.assertIn("Opening it again", said)
        # both shots, one picture to throw away for each time a shot is put up, and the frame that was lost
        self.assertLessEqual(studio.taken, each * (15 + 15 + 3 + 1))
        self.assertAlmostEqual(video.about(self.media / "act.mp4")["seconds"], 6, delta=0.15)
        self.assertEqual(sorted(p.suffix for p in (self.media / "scenes").iterdir()), [".mp4", ".mp4"])
        again = StandIn()
        self.assertEqual(self.run_it(again, self.shot(), self.shot("wave"))[0], 0)
        self.assertEqual(again.taken, 0)
        self.assertEqual(self.run_it(again, self.shot(), self.shot("cheer"))[0], 0)
        self.assertEqual([one["scene"]["who"][0]["does"] for one in again.sets], ["cheer"])

    def test_a_window_that_changes_its_size_does_not_spoil_the_shot(self):
        studio = StandIn(grows=11)
        code, said = self.run_it(studio, self.shot())
        self.assertEqual(code, 0, said)
        self.assertIn("1080x1920", video.ffmpeg("-i", str(self.media / "act.mp4"), "-"))

    def test_studio_that_closes_again_and_again_is_not_tried_forever(self):
        class Falls(StandIn):
            def picture(self, *_):
                raise link.Gone()
        code, said = self.run_it(Falls(), self.shot())
        self.assertEqual(code, 1)
        self.assertEqual(said.count("Opening it again"), 3)
        self.assertFalse((self.media / "act.mp4").exists())

    def test_what_the_stage_does_not_know_is_said_with_the_shot(self):
        code, said = self.run_it(StandIn(says='There is no face "grumpy". There is: angry, happy'), self.shot())
        self.assertEqual(code, 1)
        self.assertIn('Shot 1: There is no face "grumpy". There is: angry, happy', said)
        self.assertNotIn("CommandExecution", said)

    def test_a_look_before_filming(self):
        studio = StandIn()
        code, said = self.run_it(studio, self.shot(), self.shot("wave"), more=["--look"])
        self.assertEqual(code, 0, said)
        self.assertTrue((self.media / "act-scenes.png").is_file())
        self.assertIn("look at: Shot 1: the face of sam is not in the picture", said)
        self.assertFalse((self.media / "act.mp4").exists())

    def test_wrong_scenes_are_explained_before_studio_opens(self):
        def never(slug):
            raise AssertionError("Studio was opened")
        for shot, cast, words in (
            (self.shot(wether="snow"), self.CAST, 'nothing is called "wether"'),
            (self.shot(who=[{"is": "mia"}]), self.CAST, "'mia' is not in \"cast\""),
            (self.shot(who=[{"is": "sam", "to": [0, 2]}]), self.CAST, 'also needs "at"'),
            (self.shot(who=[{"is": "sam", "at": 3}]), self.CAST, "is two numbers"),
            (self.shot(who={"is": "sam"}), self.CAST, "has to be a list"),
            (self.shot(), {"sam": {"hairs": "red"}}, '"cast", sam: nothing is called "hairs"'),
            (self.shot(), {"sam": "red"}, "has to be written like"),
            (self.shot(camera={"shots": "full"}), self.CAST, '"camera": nothing is called "shots"'),
            ({**self.shot(), "hear": [{"file": "none.ogg"}]}, self.CAST, "there is no sound"),
            ({**self.shot(), "hear": [{"file": "wide.png", "loud": 9}]}, self.CAST, "from 0.05 to 3"),
        ):
            plan = {"cast": cast, "shots": [shot, {"clip": "wide.png", "seconds": 5}]}
            (self.media / "bad.json").write_text(json.dumps(plan), encoding="utf-8")
            wrong = io.StringIO()
            with mock.patch.object(scenes, "opened", never), redirect_stdout(io.StringIO()), redirect_stderr(wrong):
                self.assertEqual(cli.main(["video", "bad.json", "--game", "lemon"]), 1, shot)
            self.assertIn(words, wrong.getvalue())

    def test_a_video_from_somewhere_else_is_not_written_over(self):
        mine = self.media / "act.mp4"
        video.ffmpeg("-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=360x640:r=30:d=6", str(mine))
        before = mine.read_bytes()
        code, said = self.run_it(StandIn(), self.shot())
        self.assertEqual(code, 1)
        self.assertIn("would be lost", said)
        self.assertEqual(mine.read_bytes(), before)
        mine.unlink()
        self.assertEqual(self.run_it(StandIn(), self.shot())[0], 0)
        self.assertEqual(self.run_it(StandIn(), self.shot())[0], 0)  # its own video may be made again


if __name__ == "__main__":
    unittest.main()
