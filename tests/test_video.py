"""The video maker, with real ffmpeg on small made-up clips."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openro import cli, store, toolbox, video  # noqa: E402
from openro.video import words  # noqa: E402

FFMPEG = toolbox.find("ffmpeg")


class Words(unittest.TestCase):
    def test_breaks_into_short_lines(self):
        self.assertEqual(words.lines("I planted it on a hill", "Shot 1", False), ["I planted it on", "a hill"])

    def test_too_many_words_and_strange_letters_are_refused(self):
        with self.assertRaises(store.Stop):
            words.lines("this is a very long sentence that nobody will ever read in time", "Shot 1", False)
        with self.assertRaises(store.Stop):
            words.lines("so good \U0001F34B", "Shot 1", False)
        self.assertEqual(words.lines("レモン", "Shot 1", True), ["レモン"])

    def test_capitals_stay_on_the_screen(self):
        self.assertLess(words.size(["WWWWWWWWWWWWWWWW"]), words.size(["iiiiiiiiiiiiiiii"]))
        self.assertLessEqual(words.size(["a"]), words.BIGGEST)

    def test_each_word_shows_while_it_is_heard(self):
        shown = words.beats("Nobody, not even I, opens the door.", 2.4)
        self.assertEqual(shown[0][0], "Nobody,")
        self.assertEqual((shown[0][1], round(shown[-1][2], 3)), (0.0, 2.4))
        self.assertEqual(" ".join(word for word, _, _ in shown), "Nobody, not even I, opens the door.")
        self.assertTrue(all(a[2] == b[1] for a, b in zip(shown, shown[1:])))
        with tempfile.TemporaryDirectory() as temp:
            said = words.spoken("It was *not there.* Gone.", 2.4, Path(temp), "0")
        self.assertEqual([words.WARM in part for part in said.split(",drawtext")], [False, False, True, True, False])

    def test_words_never_become_part_of_the_command(self):
        with tempfile.TemporaryDirectory() as temp:
            said = words.draw(["a':x=0,b[c];%{n}"], Path(temp), "0")
            self.assertNotIn("b[c]", said)
            self.assertEqual((Path(temp) / "words-0-0.txt").read_text(encoding="utf-8"), "a':x=0,b[c];%{n}")


@unittest.skipUnless(FFMPEG, "ffmpeg is not on this computer")
class Making(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = Path(tempfile.mkdtemp())
        cls.old = {name: os.environ.get(name) for name in ("OPENRO_GAMES", "OPENRO_HOME")}
        os.environ["OPENRO_GAMES"] = str(cls.temp / "games")
        store.save_game("lemon", {"name": "Lemon", "slug": "lemon"})
        cls.media = store.game_dir("lemon") / "media"
        cls.media.mkdir(parents=True, exist_ok=True)
        make = [FFMPEG, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i"]
        subprocess.run([*make, "testsrc2=s=640x360:r=30:d=6", "-f", "lavfi", "-i", "sine=440:d=6", "-shortest",
                        str(cls.media / "wide clip.mp4")], check=True)
        subprocess.run([*make, "testsrc2=s=360x640:r=30:d=6", str(cls.media / "silent.mp4")], check=True)
        subprocess.run([*make, "color=black:s=360x640:r=30:d=6", str(cls.media / "black.mp4")], check=True)
        subprocess.run([*make, "testsrc=s=640x360", "-frames:v", "1", str(cls.media / "wide.png")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temp, ignore_errors=True)
        for name, value in cls.old.items():
            os.environ.pop(name, None) if value is None else os.environ.__setitem__(name, value)

    def plan(self, name, **plan):
        (self.media / name).write_text(json.dumps(plan), encoding="utf-8")
        said = io.StringIO()
        with redirect_stdout(said):
            code = cli.main(["video", name, "--game", "lemon"])
        return code, said.getvalue()

    def test_clips_with_and_without_sound_become_one_upright_video(self):
        code, said = self.plan("good.json", end="Lemon Island", picture="wide.png", shots=[
            {"clip": "wide clip.mp4", "at": 1, "seconds": 2, "say": "It's 100% real: 'yes'"},
            {"clip": "silent.mp4", "seconds": 2, "say": "Größer, żółty"},
            {"clip": "wide clip.mp4", "at": 3, "seconds": 2, "fit": "whole"}])
        self.assertEqual(code, 0, said)
        seen = video.ffmpeg("-i", str(self.media / "good.mp4"), "-")
        self.assertIn("1080x1920", seen)
        self.assertIn("Audio: aac", seen)
        self.assertAlmostEqual(video.about(self.media / "good.mp4")["seconds"], 8.5, delta=0.15)
        self.assertNotIn("look at:", said)
        self.assertTrue((self.media / "good-look.png").stat().st_size > 5000)

    def test_a_black_and_silent_video_is_pointed_out(self):
        code, said = self.plan("dark.json", shots=[{"clip": "black.mp4", "seconds": 5.5}])
        self.assertEqual(code, 0)
        for fault in ("black at second 0", "there is no sound", "first shot has no words"):
            self.assertIn(fault, said)

    def test_music_fills_a_silent_video(self):
        _, said = self.plan("song.json", sound="wide clip.mp4", shots=[{"clip": "silent.mp4", "seconds": 5.5, "say": "Hi"}])
        self.assertNotIn("there is no sound", said)

    def test_a_wrong_plan_is_explained_before_anything_is_made(self):
        (self.media / "plan.json").write_text("{}", encoding="utf-8")
        for shots in ([{"clip": "nothing.mp4"}], [{"clip": "silent.mp4", "at": 5, "seconds": 5}], [{"clip": "silent.mp4", "seconds": 1}],
                      [{"clip": "silent.mp4", "seconds": True}], [{"clip": "plan.json", "seconds": 5}], [], "silent.mp4", [{"clip": "silent.mp4", "seconds": 5}, 3]):
            code, _ = self.plan("bad.json", shots=shots)
            self.assertEqual(code, 1, shots)
        self.assertFalse((self.media / "bad.mp4").exists())

    def test_a_story_of_pictures_and_clips_is_read_aloud(self):
        line = self.media / "line.wav"  # stands in for the voice: 1.6 seconds that can be heard, with quiet around them
        subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=300:d=1.6:r=24000", "-af", "adelay=300,apad=pad_dur=0.4",
                        "-ac", "1", str(line)], check=True)
        said = []

        def speak(text, name, speed, out):
            said.append((text, name, speed))
            out.parent.mkdir(exist_ok=True)
            shutil.copyfile(line, out)
        plan = {"voice": "woman", "speed": 1.25, "end": "Lemon Hill", "picture": "wide.png", "shots": [
            {"clip": "photo.jpg", "say": "In this town, nobody opens the \u2018door\u2019."}, {"clip": "wide clip.mp4", "at": 1, "say": "*Nobody.*"},
            {"clip": "wide.png", "say": "Then it knocked, three times."}]}
        subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-y", "-i", str(self.media / "wide.png"), str(self.media / "photo.jpg")], check=True)
        with mock.patch.object(video.voice, "speak", speak):
            code, out = self.plan("story.json", **plan)
            self.assertEqual(code, 0, out)
            self.assertEqual(said, [("In this town, nobody opens the 'door'.", "woman", 1.25), ("Nobody.", "woman", 1.25),
                                    ("Then it knocked, three times.", "woman", 1.25), ("Lemon Hill", "woman", 1.25)])
            self.assertNotIn("look at:", out)
            seen = video.about(self.media / "story.mp4")
            self.assertAlmostEqual(seen["seconds"], 3 * (1.6 + 0.06 + 0.1) + 2.56, delta=0.25)
            self.assertNotIn("yuvj", video.ffmpeg("-i", str(self.media / "story.mp4"), "-"))
            # nothing lost on the picture to look at: all eight seconds have something on them
            bright = [row for row in self.cells(self.media / "story-look.png", 8) if row > 20]
            self.assertEqual(len(bright), 8)
            self.plan("story.json", **{**plan, "sound": "wide clip.mp4"})
            self.assertEqual(len(said), 4)  # nothing changed in the words, so nothing is read again

    def cells(self, sheet, count):
        """How bright each small picture is."""
        out = []
        for n in range(count):
            said = video.ffmpeg("-i", str(sheet), "-vf", f"crop=200:360:{8 + n % 6 * 222}:{8 + n // 6 * 390},signalstats,metadata=print", "-f", "null", "-")
            out.append(float(said.split("signalstats.YAVG=")[1].split()[0]))
        return out

    def test_a_shot_too_short_for_its_words_is_refused(self):
        def speak(text, name, speed, out):
            out.parent.mkdir(exist_ok=True)
            subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=300:d=3:r=24000", "-ac", "1", str(out)], check=True)
        said = io.StringIO()
        with mock.patch.object(video.voice, "speak", speak), redirect_stderr(said):
            code, _ = self.plan("tight.json", voice="man", shots=[{"clip": "wide.png", "seconds": 1, "say": "Far too many words"}] * 3)
        self.assertEqual(code, 1)
        self.assertIn("takes 3.", said.getvalue())
        with redirect_stderr(said):
            self.assertEqual(self.plan("who.json", voice="robot", shots=[{"clip": "wide.png", "seconds": 6}])[0], 1)
        self.assertIn("There are: woman, man", said.getvalue())

    def test_a_plan_cannot_overwrite_its_own_clip(self):
        shutil.copyfile(self.media / "silent.mp4", self.media / "twin.mp4")
        before = (self.media / "twin.mp4").read_bytes()
        code, _ = self.plan("twin.json", shots=[{"clip": "twin.mp4", "seconds": 5.5}])
        self.assertEqual(code, 1)
        self.assertEqual((self.media / "twin.mp4").read_bytes(), before)


if __name__ == "__main__":
    unittest.main()