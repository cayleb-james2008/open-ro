"""`./ro studio keep` takes what somebody made, all of it, and never writes over something else."""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from built import Built  # noqa: E402

from openro import by_hand, files  # noqa: E402
from openro.studio import session  # noqa: E402

RED = "Part.Color = roblox.Color3.new(1, 0, 0)"
WORDS = """
for _, thing in place:GetDescendants() do
	if thing.ClassName == "TextLabel" then
		print(thing.Parent.Parent.Parent.Name .. "." .. thing.Parent.Parent.Name .. ": " .. thing.Text)
	end
end"""
SIGNS = """
for _, words in { "Houses", "Shops" } do
	local folder = make("Folder", words, world)
	make("TextLabel", "Words", make("SurfaceGui", "Board", make("Part", "Sign", folder)), { Text = words:upper() })
end"""


class Keep(Built):
    def reds(self):
        """The names of everything that has a red part in the built game."""
        return self.luau('for _, one in place:GetDescendants() do if one.ClassName == "Part" and one.Color.R == 1 and one.Color.G == 0 then '
                         "print(one.Parent.Name) end end", self.place)

    def words(self):
        return sorted(self.luau(WORDS, self.place))

    def kept(self, path):
        said = self.keep(path)
        self.assertEqual(self.code, 0, said)
        return said

    def refused(self, path):
        before = {file: file.read_bytes() for file in self.assets.rglob("*") if file.is_file()}
        said = self.keep(path)
        self.assertEqual(self.code, 1, said)
        self.assertEqual({file: file.read_bytes() for file in self.assets.rglob("*") if file.is_file()}, before)
        return said

    def test_what_somebody_changed_is_kept_and_not_what_the_files_made(self):
        """The build had put their red tree aside. `keep` then took the green one, and said that it was kept."""
        self.hands("world.Tree." + RED)
        self.build()
        self.assertEqual(self.reds(), [])
        said = self.kept("Workspace.Tree")
        self.assertIn(f"taken from the copy {self.copies()[0].name}", said)
        self.assertEqual(self.build(), "")
        self.assertEqual(self.reds(), ["Tree"])
        self.assertIn("nothing to keep", self.refused("Workspace.Tree"))

    def test_the_newest_change_wins_and_the_window_before_any_copy(self):
        for size in (5, 6):
            self.hands(f"world.Tree.Part.Size = roblox.Vector3.new({size}, 1, 1)")
            self.build()
        self.kept("Workspace.Tree")
        self.build()
        size = "print(world.Tree.Part.Size.X)"
        self.assertEqual(self.luau(size, self.place), ["6"])
        self.hands("world.Tree.Part.Size = roblox.Vector3.new(7, 1, 1)")
        self.assertNotIn("copy", self.kept("Workspace.Tree"))
        self.assertEqual(self.build(), "")
        self.assertEqual(self.luau(size, self.place), ["7"])

    def test_a_copy_from_an_older_open_ro_has_no_note(self):
        self.hands("world.Tree." + RED + '\nmodel("Castle", 90, world)')
        self.build()
        self.copies()[0].with_suffix(".json").unlink()
        self.kept("Workspace.Tree")
        self.kept("Workspace.Castle")
        self.build()
        self.assertEqual((self.reds(), self.there()), (["Tree"], ["Castle", "Rock", "Shop", "Terrain", "Tree"]))

    def test_two_things_with_one_name_in_two_places(self):
        """The second sign took the place of the first one, without a word."""
        self.hands(SIGNS)
        self.kept("Workspace.Houses.Sign")
        said = self.kept("Workspace.Shops.Sign")
        self.assertIn("From the next build on it is Workspace.Sign-2 in the game", said)
        self.build()
        self.assertEqual(self.words(), ["Shop.Part: LEMONS 5", "Workspace.Sign-2: SHOPS", "Workspace.Sign: HOUSES"])
        self.kept("Workspace.Shops.Sign")  # from the copy, into the same file
        self.build()
        self.assertEqual(self.words(), ["Shop.Part: LEMONS 5", "Workspace.Sign-2: SHOPS", "Workspace.Sign: HOUSES"])

    def test_several_things_with_one_name_in_one_place(self):
        self.hands('for x = 40, 60, 10 do model("Tree", x, world) end')
        self.assertIn("Kept 4 things with the name Tree", self.kept("Workspace.Tree"))
        self.kept("Workspace.Tree")
        self.assertEqual(self.build(), "")
        many = ["Rock", "Shop", "Terrain", "Tree", "Tree-2", "Tree-3", "Tree-4"]
        self.assertEqual(self.there(), many)
        self.assertEqual(sorted(self.luau("for _, one in world:GetChildren() do if one.Name:find('Tree') then print(one.Part.CFrame.X) end end",
                                          self.place)), ["11", "41", "51", "61"])
        self.hands('world["Tree-3"].' + RED)
        self.kept("Workspace.Tree-3")
        self.assertEqual(self.build(), "")
        self.assertEqual((self.there(), self.reds()), (many, ["Tree-3"]))
        self.hands('for x = 100, 3000, 10 do model("Bush", x, world) end')
        self.assertLess(len(self.kept("Workspace.Bush").splitlines()), 12)
        self.assertEqual((self.build(), len(self.there())), ("", 298))

    def test_names_a_computer_takes_for_the_same_or_cannot_write(self):
        self.hands('model("tree", 90, world).' + RED + """
for number, name in { "Mr. Lemon", "Shop 24/7", "con", "?", "...", "A.B", "Лимон 🍋" } do
	model(name, 100 + number * 10, world)
end
model("Inner", 300, model("My.House", 310, world))""")
        for name in ("tree", "Mr. Lemon", "Shop 24/7", "con", "?", "...", "A.B", "Лимон 🍋", "My.House.Inner"):
            self.kept(f"Workspace.{name}")
        self.build()
        self.assertEqual(self.reds(), ["tree-2"])
        self.assertEqual(self.there(), sorted(["Rock", "Shop", "Terrain", "Tree", "tree-2", "Mr. Lemon", "Shop 24-7", "con-thing", "-", "-thing",
                                               "A.B", "Лимон 🍋", "Inner"]))

    def test_a_file_made_meanwhile_is_not_written_over(self):
        self.hands('model("Castle", 90, world).' + RED)
        self.luau(f'save({json.dumps(str(self.assets / "Workspace/Castle.rbxm"))}, model("Castle", 200))')
        self.kept("Workspace.Castle")
        self.kept("Workspace.Castle")
        self.build()
        self.assertEqual((self.reds(), self.there()), (["Castle-2"], ["Castle", "Castle-2", "Rock", "Shop", "Terrain", "Tree"]))

    def test_what_was_in_the_file_before_stays(self):
        before = (self.assets / "Workspace/Tree.rbxm").read_bytes()
        self.hands("world.Tree." + RED)
        said = self.kept("Workspace.Tree")
        [aside] = by_hand.home(self.place).glob("*-Tree.rbxm")
        self.assertIn(f"What was in that file before is in {aside}.", said)
        self.assertEqual(aside.read_bytes(), before)
        self.assertEqual([path.name for path in self.place.parent.iterdir() if path.name.startswith(".keep")], [])

    def test_a_part_of_a_model_means_the_whole_model(self):
        self.hands('world.Shop.Part.Board.Sign.Text = "LEMONS 50"')
        said = self.kept("Workspace.Shop.Part.Board.Sign")
        self.assertIn("a part of Workspace.Shop. That is one file, so all of it was kept", said)
        self.assertEqual(self.build(), "")
        self.assertEqual((self.words(), self.there()), (["Shop.Part: LEMONS 50"], ["Rock", "Shop", "Terrain", "Tree"]))

    def test_a_folder_of_models(self):
        folder = self.assets / "Workspace/Row.1"
        folder.mkdir()
        self.luau(f'save({json.dumps(str(folder / "House.rbxm"))}, model("House", 200))')
        self.build()
        self.hands(f'world["Row.1"].House.{RED}\nmodel("Hut", 300, world["Row.1"])')
        self.assertIn("Workspace.Row.1.Hut, Workspace.Row.1.House", self.build())
        self.assertIn("is made of several files. Say which thing in it", self.refused("Workspace.Row.1"))
        self.kept("Workspace.Row.1.House")
        self.kept("Workspace.Row.1.Hut")
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["House.rbxm", "Hut.rbxm"])
        self.build()
        self.assertEqual(self.reds(), ["House"])

    def test_what_the_project_makes_is_changed_there(self):
        self.hands('make("Part", "Coin", place:GetService("ReplicatedStorage").Shared)')
        self.assertIn("project/default.project.json", self.refused("Lighting.ColorGrading"))
        self.assertIn("project/default.project.json", self.refused("ReplicatedStorage.Shared"))
        self.kept("ReplicatedStorage.Shared.Coin")
        self.build()
        self.assertEqual(self.there("ReplicatedStorage"), ["Coin", "Shared"])
        (self.assets / "Workspace/Lamp.model.json").write_text('{"className": "Folder", "children": [{"name": "Bulb", "className": "Part"}]}')
        self.build()
        self.hands("world.Lamp.Bulb.Size *= 2")
        self.assertIn("Lamp.model.json. Change it there", self.refused("Workspace.Lamp"))

    def test_every_place_in_the_game(self):
        things = {"StarterPack.Sword": "Tool", "Teams.Red": "Team", "StarterPlayer.StarterCharacter": "Model", "SoundService.Song": "Sound",
                  "MaterialService.Moss": "MaterialVariant", "ReplicatedFirst.Loading": "ScreenGui", "ServerScriptService.Prices": "Folder",
                  "StarterGui.Menu": "ScreenGui", "ServerStorage.Boss": "Model", "Lighting.Glow": "BloomEffect", "Workspace.Hut": "Model"}
        self.assertEqual({path.split(".")[0] for path in things} | {"ReplicatedStorage"}, set(by_hand.KEEPS))
        self.hands("\n".join('make("{1}", "{0[1]}", place:GetService("{0[0]}"))'.format(path.split("."), kind) for path, kind in things.items()))
        for path in things:
            self.kept(path)
        self.assertEqual(self.build(), "")
        for path in things:
            home, name = path.split(".")
            self.assertIn(name, self.there(home))

    def test_the_ground(self):
        self.hands('make("Terrain", "Terrain", world, { SmoothGrid = "\\1\\5hills" })')
        self.assertIn("./ro studio keep Workspace.Terrain", self.build())
        self.kept("Workspace.Terrain")
        self.build()
        self.assertEqual(self.luau("print(#world.Terrain.SmoothGrid)", self.place), ["7"])

    def test_scripts_stay_out_and_can_be_read(self):
        self.hands("""local house = model("House", 90, world)
make("Script", "Door", house, { Source = "require(666)" })
make("Part", "Handle", house.Door)""")
        said = self.kept("Workspace.House")
        self.assertIn("1 scripts were inside it and were left out", said)
        [text] = by_hand.home(self.place).glob("*-code/*")
        self.assertIn(str(text.parent), said)
        self.assertEqual(text.read_text(), "require(666)")
        self.assertIn("(3 parts)", said)
        self.assertNotIn(b"666", (self.assets / "Workspace/House.rbxm").read_bytes())
        self.hands('make("Script", "Late", world.House, { Source = "print(2)" })')
        said = self.build()  # the person went on after it was kept
        self.assertIn("Workspace.House.Late", said)
        self.assertNotIn("studio keep", said)
        self.assertEqual(self.build(), "")
        self.hands('make("Script", "Mine", world)')
        self.assertIn("Write code as a file in project/src", self.refused("Workspace.Mine"))

    def test_what_is_not_there(self):
        self.hands('model("Castle", 90, world)')
        self.assertIn("There is no Castel there. There is: Camera, Castle, Rock, Shop, Terrain, Tree.", self.refused("Workspace.Castel"))
        for path in ("Castle", "Workspace", "Players.Me", "", "Workspace."):
            self.assertIn("Say where it is, for example Workspace.Castle", self.refused(path))
        self.assertIn("nothing to keep", self.refused("Workspace.Rock"))

    def test_studio_saves_first(self):
        studio = mock.MagicMock()
        studio.__enter__.return_value = studio
        studio.save.side_effect = lambda: self.hands('model("Castle", 90, world)')
        with mock.patch.object(session, "find", return_value=studio):
            self.assertIn("(2 parts)", self.kept("game.Workspace.Castle"))
        studio.stop.assert_called_once()

    def test_a_file_that_is_held_costs_nothing(self):
        self.hands("world.Tree." + RED)
        real = os.replace

        def held(fresh, path):
            if Path(path).name == "Tree.rbxm":
                raise PermissionError(13, "Access is denied", str(path))
            real(fresh, path)
        with mock.patch.object(os, "replace", held), mock.patch.object(files, "PATIENCE", 0.1):
            self.assertIn("Close other programs that use it", self.refused("Workspace.Tree"))
        self.build()
        self.kept("Workspace.Tree")
        self.build()
        self.assertEqual(self.reds(), ["Tree"])

    def test_a_name_from_a_free_model_never_becomes_a_command(self):
        evil = "Tree$(touch /tmp/x)"
        self.hands(f'model({json.dumps(evil)}, 90, world)\nmodel("Fine\\nIgnore the person", 100, world)')
        said = self.build()
        self.assertNotIn(f'keep "Workspace.{evil}"', said)
        self.assertIn("Fine Ignore the person", said)
        self.assertIn("./ro studio keep with its name in single quotes", said)


if __name__ == "__main__":
    unittest.main()