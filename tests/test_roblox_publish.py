"""Putting a game on Roblox: one private game and never two, and every version accounted for."""

import hashlib
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from test_roblox_case import PLACE, Versions
from test_roblox_standin_game import FRIENDS, STRANGERS

from openro import roblox, store
from openro.roblox import page, state


class FirstTime(Versions):
    ON_ROBLOX = False

    def test_it_makes_one_private_game_with_its_name_and_publishes(self):
        said = self.do("publish --note 'the first one'")
        (number, live), = self.world.games.items()
        self.assertEqual((live["visibility"], live["displayName"]), ("PRIVATE", "Lemon Island"))
        self.assertEqual((self.saved["universeId"], self.saved["placeId"]), (number, live["place"]))
        self.assertEqual(self.there(), [PLACE + b"first"])
        self.assertIn(f"open https://www.roblox.com/games/{live['place']} and press the play button", said)
        self.assertIn("only the person, people with Edit or Playtest access, and up to 10 testers", said)
        self.assertEqual(self.world.writes("create")[0]["body"], {"templatePlaceId": 900, "isPublish": False})
        self.build("second")
        self.assertNotIn("LOOK", self.do("publish"))
        self.assertEqual(self.contents(), ["first", "second"])

    def test_the_numbers_are_kept_when_the_next_step_fails(self):
        self.world.trouble("PATCH /cloud", 500)
        said = self.do("publish")
        self.assertIn("NOT DONE YET: its name is not set", said)
        self.assertEqual((self.saved["universeId"], len(self.there())), (list(self.world.games)[0], 1))

    def test_its_numbers_are_saved_before_anything_else_is_tried(self):
        with mock.patch.object(page, "send", side_effect=KeyboardInterrupt):
            self.do("publish", 130)
        self.assertEqual(self.saved["universeId"], next(iter(self.world.games)))

    def test_stopped_right_after_the_numbers_were_saved(self):
        self.do("publish")
        state.start("lemon-island", "new-game")  # the run ended before it could take its note away
        self.build("second")
        self.do("publish")
        self.assertEqual((len(self.world.games), len(self.there())), (1, 2))
        self.assertNotIn("./ro publish", [one["how"] for one in roblox.todo("lemon-island", self.saved)])

    def test_a_name_roblox_would_not_like_is_caught_before_anything_is_made(self):
        self.change(description="Join us on discord.gg/lemon")
        self.assertIn("discord", self.do("publish", 1))
        self.assertEqual(self.world.asked, [])

    def test_a_name_with_a_dot_is_fine_and_can_still_be_changed(self):
        self.change(name="Lemon.io")
        self.assertIn("The first ./ro publish puts it on Roblox", self.do("page set --name 'Lemon.io 2'"))
        self.do("publish")
        self.assertEqual(next(iter(self.world.games.values()))["displayName"], "Lemon.io 2")

    def test_without_a_key_it_says_how_to_connect(self):
        store.forget_key("roblox")
        self.assertIn("./ro connect roblox", self.do("publish", 1))


class Linking(Versions):
    ON_ROBLOX = False

    def test_only_a_game_this_account_may_edit_can_be_linked(self):
        other = self.world.add_game(public=True, name="Not Yours", owner=1)
        self.assertIn("somebody else", self.do(f"publish --found {other}", 1))
        big = self.world.add_game(public=True, name="Big Studio Game", group=STRANGERS)
        self.assertIn("a role that may edit it", self.do(f"publish --found {big}", 1))
        self.assertNotIn("universeId", self.saved)
        ours = self.world.add_game(name="Club Game", group=FRIENDS)
        self.assertIn('linked to "Club Game"', self.do(f"publish --found {ours}"))
        self.assertEqual(self.saved["universeId"], ours)

    def test_what_is_no_number_makes_no_game(self):
        for wrong in ("", "nonsense", "https://www.roblox.com/games/123/Lemon", "12 34", "0"):
            with self.subTest(wrong=wrong):
                self.assertIn("Copy Universe ID", self.do(f"publish --found '{wrong}'", 1))
        self.assertEqual(self.world.asked, [])

    def test_a_wrong_number_can_be_corrected_until_something_was_put_there(self):
        first, second = (self.world.add_game(name=name) for name in ("Wrong One", "Right One"))
        self.world.games[first].update(icon="assets/1", description="x" * 200)
        self.do(f"publish --found {first}")
        self.do("page show")
        self.do(f"publish --found {second}")
        self.assertEqual((self.saved["universeId"], self.saved["page"]["words"]), (second, None))
        self.do("publish")
        self.assertIn("things were put there from here", self.do(f"publish --found {first}", 1))
        self.assertEqual(self.saved["universeId"], second)


class EveryTime(Versions):
    def test_each_version_is_written_down(self):
        self.do("publish --note 'new  shop'")
        (row,) = self.log()
        self.assertEqual({**row, "at": ""}, {"at": "", "game": self.number, "version": 1, "note": "new shop",
                                             "sha256": hashlib.sha256(PLACE + b"first").hexdigest()})
        sent = self.world.writes("assets")[0]
        self.assertEqual(json.loads(sent["form"]["request"]),
                         {"assetId": self.live["place"], "assetType": "Place", "published": True})
        self.assertEqual(self.world.writes("create"), [])
        self.assertTrue(self.world.asked[-1]["path"].endswith(str(self.number)))

    def test_a_file_roblox_cannot_use_is_not_written_down(self):
        self.world.upload_error = "The file is broken."
        self.assertIn('"The file is broken."', self.do("publish", 1))
        self.assertEqual(self.log(), [])
        self.world.upload_error = ""
        self.do("publish")
        self.assertEqual(len(self.log()), 1)

    def test_saved_but_not_live_is_said_plainly(self):
        self.world.saves_only = True
        said = self.do("publish", 1)
        self.assertIn("did not put it live, so players still have the old one", said)
        self.assertIn("Studio says what Roblox still wants, like the age check.", said)
        self.assertEqual(self.log()[0]["live"], False)
        self.assertIn("./ro publish", [one["how"] for one in roblox.todo("lemon-island", self.saved)])
        self.world.saves_only = False
        self.assertNotIn("LOOK", self.do("publish"))  # it knows that the version before is from here
        self.assertIn("no version from before", self.do("publish --undo", 1))

    def test_a_game_that_changed_after_it_was_built_is_not_published(self):
        (store.game_dir("lemon-island") / "project/src/shared/New.luau").write_text("return 1")
        self.assertIn("./ro play lemon-island", self.do("publish", 1))
        self.assertEqual(self.there(), [])

    def test_the_file_that_was_checked_is_the_file_that_is_sent(self):
        def look(path):  # while it is being checked, another build takes its place
            self.build("half finished")
            return {"Workspace": {"count": 1, "first": "Workspace"}}
        with mock.patch("openro.roblox.placefile.kinds", look):
            self.do("publish")
        self.assertEqual(self.contents(), ["first"])

    def test_nothing_is_left_behind_when_it_is_not_sent(self):
        (store.game_dir("lemon-island") / "project/src/shared/New.luau").write_text("return 1")
        self.do("publish", 1)
        with mock.patch("openro.roblox.placefile.kinds", lambda path: {}):
            self.do(f"publish --file {self.file('model.rbxl', PLACE)}", 1)
        folder = store.game_dir("lemon-island") / "project/build"
        self.assertEqual([path.name for path in folder.rglob("*") if path.is_file()], ["lemon-island.rbxl"])

    def test_who_can_play_is_what_roblox_says(self):
        self.live["visibility"] = "PUBLIC"
        said = self.do("publish")
        self.assertIn("only for people of 16 and older who did Roblox's age check, and for trusted friends", said)
        self.assertNotIn("only the person", said)
        self.live["visibility"] = "VISIBILITY_UNSPECIFIED"
        self.build("second")
        self.assertIn("Roblox does not say", self.do("publish"))
        self.live.update(visibility="PRIVATE", group=f"groups/{FRIENDS}")
        self.live.pop("user")
        self.build("third")
        self.assertIn("only the members of the group whose role allows it", self.do("publish"))

    def test_it_is_published_also_when_nobody_can_say_who_can_play(self):
        self.world.trouble("GET /cloud/v2/universes", 403)
        said = self.do("publish")
        self.assertIn("PUBLISHED: Lemon Island is on Roblox as version 1.", said)
        self.assertIn("Who can play now could not be read. ", said)
        self.assertIn("TELL THE PERSON: it is ready to play.", said)

    def test_work_done_in_studio_is_pointed_out(self):
        self.do("publish")
        self.world.add_version(self.live, b"from Studio")
        self.build("second")
        said = self.do("publish")
        self.assertIn("LOOK: version 2 was not published from here", said)
        self.assertIn("as version 3", said)

    def test_the_newest_version_is_found_from_both_ends_of_the_list(self):
        for n in range(9):
            self.world.add_version(self.live, b"%d" % n)
        self.change(madeHere=False)
        for newest_first in (True, False):
            self.world.newest_first = newest_first
            with self.subTest(newest_first=newest_first):
                self.assertIn("Roblox has version 9 of this game", self.do("publish", 1))

    def test_another_file_can_be_published(self):
        name = self.file("mine.rbxlx", '<roblox version="4"></roblox>')
        self.do(f"publish --file {name}")
        self.assertEqual(self.world.writes("assets")[0]["kinds"]["fileContent"], "application/xml")
        self.assertIn("not a Roblox place", self.do(f"publish --file {self.file('notes.txt', 'hello')}", 1))
        self.assertIn("Build the game first", self.do("publish --file nothing.rbxl", 1))
        theirs = Path(os.path.expanduser("~somebody/game.rbxl"))  # Windows guesses a folder, the others leave it
        self.assertIn(f"There is no file at {theirs}", self.do("publish --file ~somebody/game.rbxl", 1))

    def test_a_copy_that_is_open_in_another_program_is_no_reason_to_crash(self):
        move = os.replace

        def stuck(old, new):
            if Path(new).parent.name == "versions":
                raise PermissionError
            move(old, new)
        with mock.patch("os.replace", stuck):
            self.do("publish")
        self.build("second")
        self.do("publish")
        self.assertEqual([row["version"] for row in self.log()], [1, 2])


if __name__ == "__main__":
    unittest.main()