"""Talking to Roblox Studio, against a stand-in for Studio's own agent helper."""

import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openro import store  # noqa: E402
from openro import studio as studio_cli  # noqa: E402
from openro.studio import link, play, screens, session, where  # noqa: E402

HELPER = '''
import json, sys, time
plan, began = json.load(open(sys.argv[1], encoding="utf-8")), time.monotonic()
for line in iter(sys.stdin.readline, ""):
    asked = json.loads(line)
    if "id" not in asked:
        continue
    name = asked["params"].get("name")
    given = asked["params"].get("arguments", {})
    with open(sys.argv[1] + ".log", "a", encoding="utf-8") as log:
        log.write(json.dumps([name or asked["method"], given]) + "\\n")
    if name == "die":
        sys.exit("gone")
    if name == "hang":
        continue
    late = time.monotonic() - began < plan["late"]
    said = json.dumps({"studios": [] if late else plan["windows"]}) if name == "list_roblox_studios" else plan["answers"].get(name, "")
    content = [{"type": "image", "mimeType": "image/jpeg", "data": plan["picture"]}] if name == "screen_capture" else [{"type": "text", "text": said}]
    print(json.dumps({"jsonrpc": "2.0", "id": asked["id"], "result": {"content": content, "isError": name == "refuse"}}), flush=True)
'''


class Studio(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.plan = {"late": 0, "windows": [], "answers": {"execute_luau": "1", "get_studio_state": "Mode: Edit"},
                     "picture": base64.b64encode(b"a picture").decode()}
        store.write_text(self.home / "helper.py", HELPER)
        self.running = True
        for patch in (mock.patch.dict(os.environ, OPENRO_GAMES=str(self.home / "games"), OPENRO_HOME=str(self.home / "private")),
                      mock.patch.object(where, "helper_command", lambda: [sys.executable, str(self.home / "helper.py"), str(self.home / "plan")]),
                      mock.patch.object(where, "running", lambda: self.running),
                      mock.patch.object(where, "launch", self.launched), mock.patch.object(session, "OPENING", 6)):
            patch.start()
            self.addCleanup(patch.stop)
        self.opened = []

    def launched(self, place=None):
        self.opened.append(place)
        self.show(*self.plan["windows"], self.window(Path(place).name, "new"))

    @staticmethod
    def window(file, number="a", mode="Edit"):
        return {"id": number, "file": file, "name": file, "mode": mode}

    def show(self, *windows, late=0.0):
        self.plan.update(windows=list(windows), late=late)
        store.write_json(self.home / "plan", self.plan)

    def asked(self):
        return [json.loads(line) for line in (self.home / "plan.log").read_text(encoding="utf-8").splitlines()]

    def test_a_window_that_reports_late_is_still_found(self):
        self.show(self.window("island.rbxl"), late=1.5)
        with session.need("island.rbxl") as studio:
            self.assertEqual(studio.id, "a")
        self.assertTrue(store.person()["studioLinked"])

    def test_without_studio_nobody_waits(self):
        self.show()
        self.running, began = False, time.monotonic()
        self.assertIsNone(session.find("island.rbxl"))
        self.assertLess(time.monotonic() - began, 3)

    def test_the_right_window_is_used(self):
        self.show(self.window("other.rbxl"), self.window(None, "empty", "Unavailable"), self.window("island.rbxl", "mine"))
        with session.need("island.rbxl") as studio:
            self.assertEqual(studio.id, "mine")
        with self.assertRaises(store.Stop):
            session.need("missing.rbxl")

    def test_a_window_with_another_game_is_never_touched(self):
        self.show(self.window("their-own-work.rbxl"))
        with session.open_file(self.home / "island.rbxl") as studio:
            self.assertEqual(studio.id, "new")
        self.assertEqual([path.name for path in self.opened], ["island.rbxl"])
        self.assertNotIn("open_place", [name for name, _ in self.asked()])

    def test_a_picture_is_saved_and_a_no_is_passed_on_in_its_words(self):
        self.plan["answers"]["refuse"] = "The place is locked."
        self.show(self.window("island.rbxl"))
        with session.need("island.rbxl") as studio:
            saved = studio.picture(self.home / "shots" / "first")
            self.assertEqual((saved.name, saved.read_bytes()), ("first.jpg", b"a picture"))
            with self.assertRaisesRegex(store.Stop, "The place is locked."):
                studio.tool("refuse")

    def test_studio_closing_in_the_middle_is_said_in_plain_words(self):
        self.show(self.window("island.rbxl"))
        with session.need("island.rbxl") as studio, self.assertRaisesRegex(link.Gone, "Studio stopped answering"):
            studio.tool("die")

    def test_a_crash_is_noticed_long_before_the_time_is_up(self):
        self.show(self.window("island.rbxl"))
        with session.need("island.rbxl") as studio, mock.patch.object(link, "LOOK", 0.2):
            with self.assertRaisesRegex(store.Stop, "did not finish within 1 seconds"):
                studio.tool("hang", 1)
            self.running, began = False, time.monotonic()
            with self.assertRaises(link.Gone):
                studio.tool("hang", 60)
            with self.assertRaises(link.Gone):
                studio.tool("refuse")
            self.assertLess(time.monotonic() - began, 10)


class Fake:
    """A Studio that closes by itself at the chosen moments."""

    def __init__(self, crashes):
        self.crashes, self.link, self.dead = crashes, self, False

    def close(self):
        pass

    def step(self, name):
        if self.dead or (self.crashes and self.crashes[0] == name):
            self.crashes[:] = self.crashes if self.dead else self.crashes[1:]
            self.dead = True
            raise link.Gone()

    def play(self):
        self.step("play")
        self.was_playing = True

    def stop(self):
        self.step("stop" if getattr(self, "was_playing", False) else "before")

    def picture(self, target):
        self.step("picture")
        return target

    def data(self, code, place):  # the question about how much is made of plain parts
        return {}


class Crashes(unittest.TestCase):
    def look(self, *crashes):
        crashes, self.opened = list(crashes), 0

        def opened(slug, game):
            self.opened += 1
            return Fake(crashes)
        with mock.patch.object(play, "open_fresh", opened), mock.patch.object(play, "SETTLE", 0), \
                mock.patch.object(play, "weigh", lambda studio: {}), mock.patch.object(play, "troubles", lambda studio: []), \
                mock.patch.object(play.screens, "switch", lambda studio, view: {"name": view, "before": "default"}), \
                mock.patch.object(play.screens, "restore", lambda studio, before: None), \
                mock.patch.object(play.screens, "look_over", lambda studio: {"problems": []}), \
                contextlib.redirect_stdout(io.StringIO()):
            return [one["view"] for one in play.every_view("island", {}, ["phone", "computer"], Path("shots"))]

    def test_without_a_crash_studio_is_opened_once(self):
        self.assertEqual((self.look(), self.opened), (["phone", "computer"], 1))

    def test_a_crash_in_the_middle_repeats_only_that_view(self):
        self.assertEqual((self.look("picture"), self.opened), (["phone", "computer"], 2))

    def test_a_crash_after_the_pictures_loses_nothing(self):
        self.assertEqual((self.look("stop"), self.opened), (["phone", "computer"], 2))

    def test_a_studio_that_keeps_crashing_is_not_opened_forever(self):
        with self.assertRaises(link.Gone):
            self.look("play", "play", "play")
        self.assertEqual(self.opened, 2)


class Cli(unittest.TestCase):
    def test_tools_fails_fast_when_studio_is_closed(self):
        with mock.patch.object(where, "running", lambda: False), \
                mock.patch.object(link, "open_link", side_effect=AssertionError("should not launch helper")):
            with self.assertRaisesRegex(store.Stop, "Studio is not open"):
                studio_cli._tools()

    def test_open_accepts_positional_or_flag_game_name(self):
        import argparse
        for argv, expected in ((["open", "lemonade-grove"], "lemonade-grove"),
                               (["--game", "lemonade-grove", "open"], "lemonade-grove")):
            with self.subTest(argv=argv):
                parser = argparse.ArgumentParser()
                studio_cli.add_args(parser)
                args = parser.parse_args(argv)
                with mock.patch.object(store, "pick", return_value=(expected, {})) as pick, \
                        mock.patch.object(play, "open_fresh", return_value=Fake([])), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(studio_cli.run(args), 0)
                pick.assert_called_once_with(expected)

    def test_small_phone_view_size(self):
        self.assertEqual(screens.VIEWS["small-phone"], ("Phone", 667, 375))

    def test_clean_picture_hides_and_restores_hud_even_on_failure(self):
        class CleanStudio(session.Studio):
            def __init__(self, fail_capture):
                self.fail_capture, self.calls = fail_capture, []

            def playing(self):
                return True

            def luau(self, code, place=session.EDIT, seconds=120):
                self.calls.append((
                    "luau",
                    place,
                    "g.Enabled = false" in code and "BillboardGui" in code,
                    "g.Enabled = was" in code,
                ))
                return "ok"

            def tool(self, name, seconds=120, **arguments):
                self.calls.append(("tool", name))
                if self.fail_capture:
                    raise store.Stop("capture failed")
                return {"content": [{"type": "image", "mimeType": "image/jpeg", "data": base64.b64encode(b"img").decode()}]}

        with tempfile.TemporaryDirectory() as temp:
            ok = CleanStudio(False)
            saved = ok.picture(Path(temp) / "clean", clean=True)
            self.assertEqual(saved.read_bytes(), b"img")
            self.assertEqual([c[0] for c in ok.calls], ["luau", "tool", "luau"])
            self.assertTrue(ok.calls[0][2])
            self.assertTrue(ok.calls[2][3])

            bad = CleanStudio(True)
            with self.assertRaisesRegex(store.Stop, "capture failed"):
                bad.picture(Path(temp) / "clean2", clean=True)
            self.assertEqual([c[0] for c in bad.calls], ["luau", "tool", "luau"])
            self.assertTrue(bad.calls[0][2])
            self.assertTrue(bad.calls[2][3])


if __name__ == "__main__":
    unittest.main()