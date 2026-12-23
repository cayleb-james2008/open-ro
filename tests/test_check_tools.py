"""The whole command: tidying, names that do not exist, broken code, hidden scripts, building, tests, and what it says."""

from __future__ import annotations

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_check_case import Case

from openro import check, cli, store, toolbox
from openro.check import calls, tools

HERE = {name: toolbox.find(name) for name in toolbox.pins()}  # before the private folder is another one
READY = all(HERE.get(name) for name in ("stylua", "selene", "lune", "rojo"))
RUN = """local process = require("@lune/process")
{body}
process.exit({code})
"""
MODEL = """<roblox version="4"><Item class="Model" referent="0"><Properties><string name="Name">Tree</string></Properties>
<Item class="{kind}" referent="1"><Properties><string name="Name">Spread</string></Properties></Item></Item></roblox>"""


def no_internet(name):
    raise store.Stop(f"Could not download {name}.")


class Command(Case):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        for change in (mock.patch.dict(os.environ, OPENRO_GAMES=f"{temp.name}/games", OPENRO_HOME=f"{temp.name}/private"),
                       mock.patch.object(toolbox, "find", HERE.get), mock.patch.object(toolbox, "install", no_internet),
                       mock.patch.object(tools, "CONFIGS", ("selene-small.toml",))):  # the other one asks the internet
            change.start()
            self.addCleanup(change.stop)

    def check(self, files: dict | None = None, about: dict | None = None, **parts) -> tuple:
        """(the exit code, what it said) for a game with these things in it."""
        store.save_game("hat-hill", {"name": "Hat Hill", **(about or {})})
        project = store.game_dir("hat-hill") / "project"
        if not project.is_dir():
            self.game({"stylua.toml": "", "tests/run.luau": RUN.format(body='print("All 1 test files passed.")', code=0), **(files or {})},
                      **parts).rename(project)
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = cli.main(["check", "hat-hill"])
        return code, said.getvalue()

    def folder(self, files: dict) -> Path:
        """Not cleaned up by itself, because it is moved into the games."""
        folder = Path(tempfile.mkdtemp(dir=self.home))
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8")
        return folder


@unittest.skipUnless(READY, "a tool is missing: ./ro start")
class WithTools(Command):
    def test_a_good_game(self):
        code, said = self.check({"src/shared/Sums.luau": "return {  twice = function( n ) return n*2 end }\n"})
        self.assertEqual(0, code, said)
        self.assertRegex(said, r"^Tidied \d files?\.\n")
        self.assertIn("a good sign, not a promise", said)
        self.assertEqual("Nothing found. Now look at it: ./ro play hat-hill", said.splitlines()[-1])
        code, said = self.check()
        self.assertEqual((0, False), (code, "Tidied" in said), said)

    def test_only_hints_is_a_pass(self):
        code, said = self.check(before="local forgotten = 5")
        self.assertEqual(0, code, said)
        self.assertIn('Note: src/server/Game/init.luau:3: "forgotten" is made here and never used.', said)
        self.assertEqual("Nothing has to be fixed. Now look at it: ./ro play hat-hill", said.splitlines()[-1])

    def test_a_name_that_does_not_exist(self):
        code, said = self.check(before="local function look() return coinz end look()")
        self.assertEqual(1, code)
        self.assertRegex(said, r'src/server/Game/init\.luau:\d+: "coinz" does not exist here')
        self.assertEqual("1 problem left. Fix it, then look again: ./ro check hat-hill", said.splitlines()[-1])

    def test_broken_code_stops_before_building(self):
        code, said = self.check({"src/shared/Broken.luau": "local t = {\n\t1, 2\nreturn t\n"})
        self.assertEqual(1, code)
        self.assertRegex(said, r"src/shared/Broken\.luau:\d: Roblox cannot read this code")
        self.assertIn("It was not built or tested", said)
        self.assertIn("1 problem left", said)

    def test_a_script_hidden_in_a_model(self):
        code, said = self.check({"assets/Tree.rbxmx": MODEL.format(kind="Script")})
        self.assertEqual(1, code)
        self.assertIn("assets/Tree.rbxmx: There is a script inside this model: Tree.Spread.", said)
        self.assertNotIn("Tree", self.again({"assets/Tree.rbxmx": MODEL.format(kind="Part")})[1])
        self.assertIn("Note: assets/Tree.rbxmx: This model could not be opened", self.again({"assets/Tree.rbxmx": "x"})[1])

    def again(self, files: dict) -> tuple:
        """The same game once more, with these files changed."""
        for name, text in files.items():
            store.write_text(store.game_dir("hat-hill") / "project" / name, text)
        return self.check()

    def test_a_test_that_fails(self):
        body = 'print("FAIL  eggs: 1 of 4 checks")\nprint("      an egg costs 100")'
        code, said = self.check({"tests/run.luau": RUN.format(body=body, code=1), "tests/eggs.spec.luau": "return {}\n"})
        self.assertEqual(1, code)
        self.assertIn("tests/eggs.spec.luau: 1 of 4 checks fail. The first: an egg costs 100. Fix:", said)
        code, said = self.again({"tests/run.luau": 'error("no world")\n'})
        self.assertEqual(1, code)
        self.assertRegex(said, "tests/run.luau: The tests stopped: .*no world")

    def test_only_one_test_file(self):
        run = 'local process = require("@lune/process")\nprint(if process.args[1] == "eggs" then "All 1 test files passed." else "FAIL  cats: 1 of 1 checks")\nprocess.exit(if process.args[1] == "eggs" then 0 else 1)\n'
        self.check({"tests/run.luau": run, "tests/eggs.spec.luau": "return {}\n"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            codes = [cli.main(["check", "hat-hill", "--test", name]) for name in ("eggs", "hats")]
        self.assertEqual(codes, [0, 1], out.getvalue())
        self.assertIn("The tests with eggs in their name pass", out.getvalue())
        self.assertIn("There is no test file with hats in its name", out.getvalue())

    def test_a_game_that_cannot_be_built(self):
        code, said = self.check({"default.project.json": '{ "name": "x", "tree": '})
        self.assertEqual(1, code)
        self.assertIn("default.project.json: The game cannot be built: ", said)

    def test_a_file_that_only_roblox_can_read(self):
        code, said = self.check({"src/shared/Deep.luau": f"return {'(' * 400}1{')' * 400}\n"})
        self.assertEqual(0, code, said)
        self.assertIn("Note: src/shared/Deep.luau:1: This file could not be followed", said)

    def test_a_game_without_tests(self):
        self.check()
        (store.game_dir("hat-hill") / "project" / "tests" / "run.luau").unlink()
        code, said = self.check()
        self.assertEqual(0, code, said)
        self.assertIn("Note: tests/run.luau: This game has no tests", said)

    def test_the_last_good_build_is_left_alone(self):
        self.check()
        place = store.game_dir("hat-hill") / "project" / "build" / "hat-hill.rbxl"
        place.write_text("the good one", encoding="utf-8")
        self.check()
        self.assertEqual("the good one", place.read_text(encoding="utf-8"))

    def test_a_game_that_is_kept_on_roblox(self):
        code, said = self.check(about={"theirs": True})
        self.assertEqual(1, code)
        self.assertIn("./ro studio scripts", said)
        copy = store.game_dir("hat-hill") / "scripts" / "ServerScriptService" / "Main.server.luau"
        store.write_text(copy, "game.ReplicatedStorage.Buy.OnServerEvent:Connect(function(player, data)\n"
                               "\tprofiles[player].coins += data.amount\nend)\n")
        code, said = self.check(about={"theirs": True})
        self.assertEqual(1, code)
        self.assertIn("ServerScriptService/Main.server.luau:2: The player's device decides", said)
        self.assertIn('"profiles" does not exist here', said)
        self.assertNotIn("built", said)


class Words(Command):
    def test_without_any_tool(self):
        with mock.patch.object(toolbox, "find", lambda name: None):
            code, said = self.check()
        self.assertEqual(1, code)  # it was not built and not tested, so nobody may say it works
        for line in ("the tools: Lune did not run, so the code was not tried", "Note: the tools: StyLua did not run",
                     "Note: the tools: Selene did not run", "The game cannot be built"):
            self.assertIn(line, said)
        self.assertIn("./ro start gets the tools ready", said)

    def test_broken_code_without_any_tool(self):
        with mock.patch.object(toolbox, "find", lambda name: None):
            code, said = self.check({"src/shared/Broken.luau": "local t = {"})
        self.assertEqual(1, code)
        self.assertIn("src/shared/Broken.luau:1: Roblox cannot read this code", said)

    def test_never_more_than_forty_lines_and_the_worst_first(self):
        rows = [{"file": "a.luau", "line": number, "say": f"Thing {number}.", "fix": "stop.", "must": number > 50, "rank": 5}
                for number in range(1, 101)]
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = check.show("hat-hill", check.in_order(rows), ["Tidied 3 files."])
        lines = said.getvalue().splitlines()
        self.assertEqual((1, 39), (code, len(lines)))  # and one more when nothing has to be fixed
        self.assertEqual("a.luau:51: Thing 51. Fix: stop.", lines[1])
        self.assertEqual("... and 64 more. The worst are above.", lines[-2])
        self.assertEqual("50 problems left. Fix them from the top, then look again: ./ro check hat-hill", lines[-1])

    def test_the_same_thing_twice_is_one_line(self):
        row = {"file": "a.luau", "say": "Old.", "fix": "new.", "must": False, "rank": 5}
        serious = {"file": "a.luau", "line": 9, "say": "Bad.", "fix": "good.", "must": True, "rank": 5}
        out = check.in_order([{**row, "line": 3}, {**row, "line": 7}, {**row, "line": 9}, serious])
        self.assertEqual(["Bad.", "Old. (Also in line 7.)"], [one["say"] for one in out])

    def test_too_long_to_follow_is_said(self):
        with mock.patch.object(calls, "LONG", 0):
            rows = check.problems(self.game())
        self.assertIn("This is too long to follow", rows[-1]["say"])
        long = [row for row in rows if "too long" in row["say"]]
        self.assertFalse(any(row["must"] for row in long))
        self.assertTrue(all(row["file"].startswith("src/server/") for row in long), long)  # cheating happens there


if __name__ == "__main__":
    unittest.main()
