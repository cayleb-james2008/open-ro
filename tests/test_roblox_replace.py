"""What is on Roblox already is never replaced by accident, and there is always a way back."""

import unittest

from test_roblox_case import PLACE, Versions

from openro import store


class SomebodysGame(Versions):
    """A game that was on Roblox before Open-Ro came. Losing it by accident would be the worst thing that can happen."""

    ON_ROBLOX = False

    def setUp(self):
        super().setUp()
        self.number = self.world.add_game(public=True, name="My Old Castle")
        self.live = self.world.games[self.number]
        for n in range(1, 13):
            self.world.add_version(self.live, f"theirs {n}".encode(), published=n != 11, minutes_ago=9000 - n)

    def test_a_game_kept_in_roblox_is_never_published_from_here(self):
        self.change(theirs=True, universeId=self.number, placeId=self.live["place"])
        file = self.file("a.rbxl", PLACE)
        for line in ("publish", f"publish --file {file}", "publish --replace", f"publish --found {self.number}",
                     "publish --not-made --replace"):
            with self.subTest(line=line):
                said = self.do(line, 1)
                self.assertIn("./ro studio save", said)
                self.assertIn("click File, then Publish", said)
        self.assertIn("Version History", self.do("publish --undo", 1))
        self.assertEqual(self.world.asked, [], "it did not even talk to Roblox")

    def test_a_linked_game_is_only_replaced_after_a_yes(self):
        self.assertIn("stops and asks before it replaces", self.do(f"publish --found {self.number}"))
        said = self.do("publish", 1)
        self.assertIn("Roblox has version 12 of this game", said)
        self.assertIn("replace their whole game", said)
        self.assertIn("Only after they said yes to losing what is there now", said)
        self.assertIn("--replace", said)
        self.assertEqual((self.world.writes(), self.contents(), self.log()), ([], [], []))
        self.assertIn("as version 13", self.do("publish --replace"))
        self.assertEqual(self.contents(), ["first"])

    def test_a_game_that_was_only_saved_and_never_published_is_protected_too(self):
        self.live["versions"] = [{**self.live["versions"][0], "published": False}]
        self.assertIn("stops and asks before it replaces", self.do(f"publish --found {self.number}"))
        self.assertIn("Roblox has version 1 of this game", self.do("publish", 1))
        self.assertEqual(self.world.writes(), [])

    def test_the_person_can_keep_the_game_that_is_there(self):
        self.do(f"publish --found {self.number}")
        self.assertIn("./ro publish --keep", self.do("publish", 1))
        said = self.do("publish --keep")
        self.assertIn("stays on Roblox as it is", said)
        self.assertIn("playbook/5-grow/existing-game.md", said)
        self.assertTrue(self.saved["theirs"])
        self.assertIn("./ro studio save", self.do("publish --replace", 1))
        self.change(theirs=False, universeId=None, placeId=None)
        self.report("roblox-game.json").unlink()
        self.assertNotIn("Next", self.do(f"publish --found {self.number} --keep"))
        self.assertEqual((self.saved["theirs"], self.saved["universeId"], self.world.writes()), (True, self.number, []))

    def test_a_game_made_here_is_not_kept_in_roblox(self):
        self.do("publish")
        self.assertIn("made here", self.do("publish --keep", 1))
        self.assertNotIn("theirs", self.saved)

    def test_versions_of_another_game_do_not_count(self):
        self.do("publish")
        for n in range(3):
            self.build(f"more {n}")
            self.do("publish")
        self.change(universeId=self.number, placeId=self.live["place"], madeHere=False)  # by hand, in game.json
        self.live["versions"] = self.live["versions"][:4]  # version 4 is in the log, but of the other game
        self.assertIn("Roblox has version 4 of this game", self.do("publish", 1))
        self.assertIn("no version from before", self.do("publish --undo", 1))
        self.assertEqual(self.live["versions"][-1]["data"], b"theirs 4")

    def test_after_the_yes_it_asks_again_only_when_somebody_published_in_studio(self):
        self.do(f"publish --found {self.number}")
        self.do("publish --replace")
        self.build("second")
        self.do("publish")
        self.world.add_version(self.live, b"theirs, made in Studio")
        self.build("third")
        self.assertIn("Roblox has version 15", self.do("publish", 1))
        self.assertIn("Roblox has version 15", self.do("publish --undo", 1))
        self.assertEqual(self.contents(), ["first", "second"])

    def test_the_way_back_to_their_own_game(self):
        self.do(f"publish --found {self.number}")
        self.do("publish --replace")
        said = self.do("publish --undo", 1)
        self.assertIn("Click Restore next to the newest version before version 13", said)
        self.assertEqual(len(self.contents()), 1)

    def test_a_number_that_was_typed_in_is_protected_too(self):
        for made_here in (None, True, self.number + 2):
            self.change(universeId=self.number, placeId=self.live["place"], madeHere=made_here)
            with self.subTest(made_here=made_here):
                self.assertIn("replace their whole game", self.do("publish", 1))
                self.assertEqual(self.world.writes(), [])

    def test_pointing_at_an_old_game_after_a_lost_answer_does_not_make_it_ours(self):
        self.world.trouble("create", "dead")
        self.do("publish", 1)
        self.do(f"publish --found {self.number}")
        self.assertIn("replace their whole game", self.do("publish", 1))
        self.assertEqual(self.contents(), [])

    def test_an_empty_old_game_has_nothing_to_lose(self):
        self.live["versions"] = []
        self.assertIn("Next: ./ro publish", self.do(f"publish --found {self.number}"))
        self.do("publish")
        self.assertEqual(self.contents(), ["first"])


class GoingBack(Versions):
    def publish(self, *contents):
        for content in contents:
            self.build(content)
            self.do(f"publish --note {content}")

    def test_every_undo_goes_one_version_further_back(self):
        self.publish("one", "two", "three")
        self.assertIn("Going back to version 2: two", self.do("publish --undo"))
        self.assertEqual((self.contents()[-1], self.log()[-1]["copy_of"], self.log()[-1]["version"]), ("two", 2, 4))
        self.do("publish --undo")
        self.assertEqual(self.contents()[-1], "one")
        self.assertIn("no version from before", self.do("publish --undo", 1))
        self.publish("four")
        self.do("publish --undo")
        self.assertEqual(self.contents()[-1], "one", "it goes back to what players had, not to a version given up on")

    def test_when_something_broken_came_from_studio(self):
        self.publish("one", "two")
        self.world.add_version(self.live, b"broken, from Studio")
        self.assertIn("Going back to version 2: two", self.do("publish --undo"))
        self.assertEqual(self.contents()[-1], "two")

    def test_the_same_file_twice_is_one_step(self):
        self.publish("one", "two")
        self.do("publish --note again")
        self.do("publish --undo")
        self.assertEqual(self.contents()[-1], "one")

    def test_five_copies_are_kept(self):
        self.publish(*"abcdefg")
        folder = store.game_dir("lemon-island") / "project/build/versions"
        self.assertEqual(sorted(path.name for path in folder.iterdir()), [f"{n}.rbxl" for n in range(3, 8)])

    def test_without_a_true_copy_it_shows_the_clicks(self):
        self.publish("one", "two")
        copy = store.game_dir("lemon-island") / "project/build/versions/1.rbxl"
        copy.write_bytes(PLACE + b"something else")
        self.assertIn("Version History", self.do("publish --undo", 1))
        copy.unlink()
        self.assertIn("Click Restore next to version 1", self.do("publish --undo", 1))
        self.assertEqual(self.contents()[-1], "two")

    def test_a_damaged_log_is_no_reason_to_crash(self):
        self.publish("one")
        for row in ({"version": 5}, {"game": self.number, "version": 6}, {"game": self.number, "version": "x", "sha256": 1}):
            store.append_line(self.report("versions.jsonl"), row)
        self.publish("two")
        self.do("publish --undo")
        self.assertEqual(self.contents()[-1], "one")


if __name__ == "__main__":
    unittest.main()