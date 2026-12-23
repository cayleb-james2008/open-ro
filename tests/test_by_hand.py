"""Somebody builds in Studio by hand. Whatever is made from the game's files afterwards, their work must not be lost."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from built import Built  # noqa: E402

from openro import by_hand, files, store, toolbox  # noqa: E402

CHANGES = {
    "a model": ('model("Castle", 90, world)', "Workspace.Castle"),
    "a color": ("world.Tree.Part.Color = roblox.Color3.new(1, 0, 0)", "Workspace.Tree"),
    "a material": ("world.Tree.Part.Material = roblox.Enum.Material.Neon", "Workspace.Tree"),
    "the words on a sign": ('world.Shop.Part.Board.Sign.Text = "LEMONS 50"', "Workspace.Shop"),
    "an attribute": ('world.Shop:SetAttribute("Price", 5)', "Workspace.Shop"),
    "a sound": ('make("Sound", "Birds", world, { SoundId = "rbxassetid://1" })', "Workspace.Birds"),
    "a menu": ('make("TextButton", "Buy", make("ScreenGui", "Menu", place:GetService("StarterGui")))', "StarterGui.Menu"),
    "a tool": ('make("Part", "Handle", make("Tool", "Sword", place:GetService("StarterPack")))', "StarterPack.Sword"),
    "a team": ('make("Team", "Red", place:GetService("Teams"))', "Teams.Red"),
    "a bloom that glows": ('make("BloomEffect", "Glow", light, { Intensity = 1 })', "Lighting.Glow"),
    "an empty folder": ('make("Folder", "Enemies", world)', "Workspace.Enemies"),
    "a part in the code": ('make("Part", "Coin", place:GetService("ReplicatedStorage").Shared)', "ReplicatedStorage.Shared.Coin"),
    "the time of day": ('light.TimeOfDay, light.ClockTime = "18:30:00", 18.5', "Lighting.ClockTime = 18.5"),
    "how things fall": ("world.Gravity = 50", "Workspace.Gravity = 50"),
    "how speech looks": ('place:GetService("TextChatService").BubbleChatConfiguration.TextSize = 30', "BubbleChatConfiguration.TextSize = 30"),
    "a script": ('make("Script", "Door", world, { Source = "print(1)" })', "Workspace.Door"),
    "a line of code": ('place:GetService("ServerScriptService").Server.Main.Source = "print(2)"', "ServerScriptService.Server.Main"),
    "a script that is off": ('place:GetService("ServerScriptService").Server.Main.Disabled = true', "Server.Main.Disabled = true"),
}


class ByHand(Built):
    def test_what_studio_does_by_itself_is_no_change(self):
        for _ in range(2):
            self.hands("")
            self.assertEqual((self.build(), self.copies()), ("", []))

    def test_every_change_a_person_can_see_is_told_and_a_copy_stays(self):
        for what, (code, name) in CHANGES.items():
            with self.subTest(what):
                before = len(self.copies())
                self.hands(code)
                saved = self.place.read_bytes()
                said = self.build()
                self.assertIn("Something was changed in Studio. A copy is in ", said)
                self.assertRegex(said, rf"\b{name}\b")
                self.assertEqual(len(self.copies()), before + 1)
                self.assertIn(str(self.copies()[0]), said)
                self.assertEqual(self.copies()[0].read_bytes(), saved)

    def test_only_what_is_different_is_named(self):
        self.hands('model("Castle", 90, world)\nworld.Tree.Part.Size *= 2\nworld.Rock:Destroy()')
        said = self.build()
        self.assertIn("not in the game now: Workspace.Castle, Workspace.Tree. To put it in for good: ./ro studio keep Workspace.Castle", said)
        self.assertIn("it is back: Workspace.Rock. ", said)
        self.assertNotIn("Shop", said)
        self.assertEqual(self.there(), ["Rock", "Shop", "Terrain", "Tree"])
        self.hands('model("My Castle", 90, world)')
        self.assertIn('./ro studio keep "Workspace.My Castle"', self.build())

    def test_code_from_studio_stays_as_text(self):
        self.hands('make("Script", "Door", model("House", 90, world), { Source = "print(\'open\')" })\n'
                   'make("LocalScript", "Door", world.House, { Source = "print(\'close\')" })')
        self.build()
        [folder] = by_hand.home(self.place).glob("*-code")
        self.assertEqual({path.name: path.read_text() for path in folder.iterdir()},
                         {"Workspace.House.Door.server.luau": "print('open')", "Workspace.House.Door.client.luau": "print('close')"})

    def test_a_copy_is_never_deleted(self):
        """A castle was lost for good after ten more builds. All of these are within a second or two."""
        self.hands('model("Castle", 90, world)')
        saved = self.place.read_bytes()
        self.build()
        [castle] = self.copies()
        for number in range(12):
            self.hands(f'model("Hut{number}", 90, world)')
            self.build()
        self.assertEqual(len(self.copies()), 13)
        self.assertEqual((self.copies()[-1], castle.read_bytes()), (castle, saved), "newest first")

    def test_the_same_work_is_copied_once(self):
        self.hands('model("Castle", 90, world)')
        real = os.replace

        def held(fresh, path):
            if Path(path) == self.place:
                raise PermissionError(13, "in use")
            real(fresh, path)
        with mock.patch.object(os, "replace", held), mock.patch.object(files, "PATIENCE", 0.1):
            for _ in range(2):
                self.assertIn("in use by another program", self.ro("build"))
        self.assertIn("Workspace.Castle", self.build())
        self.assertEqual(len(self.copies()), 1)
        self.assertEqual(list(self.place.parent.glob("new*")), [])

    def test_when_it_cannot_be_compared_there_still_is_a_copy(self):
        def need(name):
            if name == "lune":
                raise store.Stop("not here")
            return self.tools[name]
        self.hands('model("Castle", 90, world)')
        with mock.patch.object(toolbox, "need", need):
            self.assertRegex(self.build(), r"^Something was changed in Studio\. A copy is in .*rbxl\.$")
        self.assertEqual(len(self.copies()), 1)

    def test_a_build_that_was_cut_off(self):
        """At any moment: the castle is in the place or in a copy, and the next build works."""
        code = """
import os, pathlib, sys
from openro import build, by_hand, cli, toolbox
from openro.studio import session
toolbox.need, step = {tools!r}.__getitem__, [{step}]
def cut(real):
    def do(*words, **more):
        step[0] -= 1
        if not step[0]: os._exit(9)
        return real(*words, **more)
    return do
by_hand._compare = cut(by_hand._compare)
by_hand.shutil.copyfile, os.replace = cut(by_hand.shutil.copyfile), cut(os.replace)
sys.exit(cli.main(["build"]))
"""
        for step in range(1, 9):
            self.hands(f'model("Castle{step}", 90, world)')
            saved = self.place.read_bytes()
            run = self.other(code.format(tools=self.tools, step=step))
            run.communicate()
            with self.subTest(step=step):
                self.assertIn(saved, [path.read_bytes() for path in (self.place, *self.copies())])
                self.assertEqual(self.ro("build")[-1:], "\n")
                self.assertEqual(self.code, 0)
                self.assertIn(saved, [path.read_bytes() for path in self.copies()])
                self.assertEqual(self.there(), ["Rock", "Shop", "Terrain", "Tree"])
            if run.returncode != 9:
                break
        self.assertGreater(step, 5)

    def test_two_builds_at_once(self):
        self.hands('model("Castle", 90, world)')
        code = f"import sys\nfrom openro import cli, toolbox\ntoolbox.need = {self.tools!r}.__getitem__\nsys.exit(cli.main(['build']))"
        runs = [self.other(code) for _ in range(4)]
        said = [run.communicate()[0] for run in runs]
        self.assertEqual([run.returncode for run in runs], [0] * 4, said)
        self.assertEqual("".join(said).count("Workspace.Castle"), 2, "named once, and in the line of how to keep it")
        self.assertEqual((len(self.copies()), self.there()), (1, ["Rock", "Shop", "Terrain", "Tree"]))


if __name__ == "__main__":
    unittest.main()