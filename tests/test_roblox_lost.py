"""An answer that never came, or that does not say what happened. Then it looks first, and nothing is made or sent twice."""

import hashlib
import unittest
from unittest import mock

from test_roblox_case import PLACE, Versions

from openro import roblox, store
from openro.roblox import api, state, versions

LOST = ("lost", "done 499", "done 500", "done", "junk")  # it was done, and the answer does not say so


class NewGame(Versions):
    ON_ROBLOX = False

    def test_a_lost_answer_never_leads_to_a_second_game(self):
        for what in LOST:
            self.world.games.clear()
            self.world.asked.clear()
            with self.subTest(what=what):
                self.world.trouble("create", what)
                said = self.do("publish", 1)
                self.assertIn("--found", said)
                self.assertIn("https://create.roblox.com/dashboard/creations", said)
                self.do("publish", 1)
                self.assertEqual((len(self.world.games), len(self.world.writes())), (1, 1))
                number = list(self.world.games)[0]
                self.assertNotIn("there before", self.do(f"publish --found {number}"))
                self.do("publish")  # it is the one that was just made, so there is nothing to ask
                self.assertEqual((self.saved["universeId"], len(self.world.writes("create"))), (number, 1))
            self.change(universeId=None, placeId=None, madeHere=None)
            self.report("roblox-game.json").unlink()

    def test_a_crash_right_after_it_was_made_is_noticed_too(self):
        with mock.patch.object(store, "write_json", side_effect=self.disk_is_full("roblox-game.json")):
            self.assertIn("disk full", self.do("publish", 1))
        self.assertIn("--found", self.do("publish", 1))
        self.assertEqual(len(self.world.games), 1)

    def disk_is_full(self, name: str):
        write = store.write_json

        def full(path, data):
            if path.name == name:
                raise OSError("disk full")
            write(path, data)
        return full

    def test_it_goes_on_when_the_person_found_no_new_game(self):
        self.world.trouble("create", "dead")
        self.do("publish", 1)
        self.do("publish --not-made")
        self.assertEqual((len(self.world.games), len(self.there())), (1, 1))

    def test_after_a_clear_no_it_can_just_be_tried_again(self):
        self.world.trouble("create", 403)
        self.assertIn("universe:write", self.do("publish", 1))
        self.do("publish")
        self.assertEqual(len(self.world.games), 1)

    def test_a_game_the_person_made_later_is_not_taken_for_ours(self):
        self.world.trouble("create", "dead")
        self.do("publish", 1)
        self.earlier("new-game", 45)
        number = self.world.add_game(name="Made by hand", minutes_ago=5)
        self.world.add_version(self.world.games[number], b"theirs")
        self.assertIn("there before", self.do(f"publish --found {number}"))
        self.assertIn("replace their whole game", self.do("publish", 1))
        self.assertEqual(self.there(), [b"theirs"])


class Upload(Versions):
    def test_a_lost_answer_is_looked_up_and_not_sent_again(self):
        for n, what in enumerate(LOST, 1):
            self.build(f"number {n}")
            with self.subTest(what=what):
                self.world.trouble("PATCH /assets", what)
                self.assertIn(f"as version {n}", self.do("publish"))
                self.assertEqual((len(self.there()), len(self.log())), (n, n))

    def test_the_answer_can_also_get_lost_while_roblox_is_working(self):
        self.world.trouble("GET /assets/v1/operations", 403)
        self.assertIn("as version 1", self.do("publish"))
        self.assertEqual((len(self.there()), len(self.log())), (1, 1))

    def test_while_roblox_is_still_working_on_it_nothing_new_is_sent(self):
        self.world.never_ready = True
        with mock.patch.object(versions, "on_roblox", lambda *_, **__: []):  # not in the list yet
            self.assertIn("still working on the last upload", self.do("publish", 1))
            self.earlier("upload", 12)
            self.assertIn("still working on the last upload", self.do("publish", 1))
        self.assertEqual(len(self.world.writes("assets")), 1)
        self.assertEqual(roblox.todo("lemon-island", self.saved)[0]["do"], "Find out how this ended: upload")
        self.world.never_ready = False
        self.build("second")
        self.assertIn("did arrive: it is version 1", self.do("publish"))
        self.assertEqual([(row["version"], row["note"]) for row in self.log()], [(1, ""), (2, "")])
        self.assertEqual(self.contents(), ["first", "second"])

    def test_what_roblox_says_about_it_later_counts(self):
        self.world.upload_error = "The file is broken."
        self.world.trouble("GET /assets/v1/operations", 403)
        self.assertIn("did not arrive", self.do("publish", 1))
        self.world.upload_error = ""
        self.do("publish")
        self.assertEqual((self.contents(), len(self.log())), (["first"], 1))

    def test_saved_but_not_live_is_never_called_lost(self):
        self.world.saves_only = True
        self.world.trouble("GET /assets/v1/operations", 403)
        said = self.do("publish", 1)
        self.assertIn("saved it as version 1 but did not put it live", said)
        self.assertIn("What was sent is not live on Roblox.", said)
        self.assertNotIn("arrive", said)

    def test_an_upload_that_never_arrived_is_sent_again_only_after_looking(self):
        self.world.trouble("PATCH /assets", "dead")
        self.assertIn("Wait five minutes", self.do("publish", 1))
        self.assertIn("Wait five minutes", self.do("publish", 1))
        self.assertEqual(len(self.world.writes("assets")), 1)
        self.earlier("upload", 6)
        self.world.asked.clear()
        self.do("publish")
        self.assertEqual((self.contents(), len(self.log())), (["first"], 1))
        looked = [n for n, one in enumerate(self.world.asked) if one["path"].endswith("/versions")]
        self.assertLess(looked[0], self.world.asked.index(self.world.writes("assets")[0]))

    def test_a_clock_that_was_wrong_does_not_make_it_wait_for_hours(self):
        self.world.trouble("PATCH /assets", "dead")
        self.do("publish", 1)
        self.earlier("upload", -300)
        self.do("publish")
        self.assertEqual(self.contents(), ["first"])

    def test_one_that_did_arrive_is_written_down_before_the_next_one(self):
        self.world.trouble("PATCH /assets", "lost")
        self.world.trouble("/versions", "empty", after=1)  # Roblox needs a moment before it shows the new one
        self.do("publish --note one", 1)
        self.build("second")
        said = self.do("publish --note two")
        self.assertIn("did arrive: it is version 1", said)
        self.assertEqual([(row["version"], row["note"]) for row in self.log()], [(1, "one"), (2, "two")])
        self.assertEqual(self.log()[0]["sha256"], hashlib.sha256(PLACE + b"first").hexdigest())

    def test_a_version_from_studio_is_not_taken_for_the_lost_one(self):
        self.do("publish")
        self.build("second")
        self.world.trouble("PATCH /assets", "dead")
        self.do("publish", 1)
        self.earlier("upload", 40)
        self.world.add_version(self.live, b"theirs, from Studio", minutes_ago=5)
        self.build("third")
        self.assertIn("LOOK: version 2 was not published from here", self.do("publish"))
        self.assertEqual([row["version"] for row in self.log()], [1, 3])

    def test_in_somebodys_own_game_it_asks_when_it_is_not_sure(self):
        self.change(madeHere=False)
        self.do("publish")
        self.build("second")
        self.world.trouble("PATCH /assets", "dead")
        self.do("publish", 1)
        self.earlier("upload", 6)
        self.world.add_version(self.live, b"theirs, from Studio", minutes_ago=4)
        said = self.do("publish", 1)
        self.assertIn("It may be that one, or somebody published in Studio", said)
        self.assertIn("Roblox has version 2 of this game, and it was not published from here", said)
        self.assertEqual(len(self.there()), 2)


class Undo(Versions):
    def three(self) -> None:
        for name in ("one", "two", "three"):
            self.build(name)
            self.do("publish")

    def cut_off(self, request: str) -> None:
        """Somebody stops the undo right before this request."""
        send = api.call

        def call(name, *words, **more):
            if name == request:
                raise KeyboardInterrupt
            return send(name, *words, **more)
        with mock.patch.object(api, "call", call):
            self.do("publish --undo", 130)

    def test_an_undo_that_did_arrive_is_not_done_again(self):
        self.three()
        self.world.trouble("PATCH /assets", "lost")
        self.world.trouble("/versions", "empty", after=2)
        self.assertIn("Wait five minutes", self.do("publish --undo", 1))
        first = roblox.todo("lemon-island", self.saved)[0]
        self.assertEqual((first["how"], first["rank"]), ("./ro publish --undo --game lemon-island", 2))
        self.do(first["how"][5:])
        self.assertEqual(self.contents(), ["one", "two", "three", "two"])
        self.assertEqual(self.log()[-1]["copy_of"], 2)
        self.assertNotIn("./ro publish", [one["how"] for one in roblox.todo("lemon-island", self.saved)],
                         "the version that was taken away must not come back by itself")

    def test_a_run_that_is_cut_off_after_it_went_back_does_not_go_back_twice(self):
        for request in ("restart old servers", "read game"):
            with self.subTest(request=request):
                self.live["versions"].clear()
                self.report("versions.jsonl").unlink(missing_ok=True)
                self.three()
                self.world.play(self.live, 3)
                self.cut_off(request)
                self.assertIn("as version 4", self.do("publish --undo"))
                self.assertEqual(self.contents(), ["one", "two", "three", "two"])
                self.assertEqual(self.live["servers"], [{"version": 3, "closes in": 0}])
                self.do("publish --undo")  # it said how it ended, so this is a new wish
                self.assertEqual(self.contents()[4:], ["one"])

    def test_first_lost_and_then_cut_off(self):
        self.three()
        self.world.trouble("PATCH /assets", "lost")
        self.world.trouble("/versions", "empty", after=2)
        self.do("publish --undo", 1)
        self.cut_off("restart old servers")
        self.assertIn("as version 4", self.do("publish --undo"))
        self.assertEqual(self.contents(), ["one", "two", "three", "two"])

    def test_the_next_undo_is_not_taken_for_the_one_before(self):
        self.three()
        self.do("publish --undo")
        self.cut_off("publish")
        self.earlier("upload", 10)
        self.do("publish --undo")
        self.assertEqual(self.contents(), ["one", "two", "three", "two", "one"])

    def test_somebody_published_in_studio_after_it_was_cut_off(self):
        self.three()
        self.cut_off("read game")
        self.world.add_version(self.live, PLACE + b"from Studio")
        self.do("publish --undo")
        self.assertEqual(self.contents(), ["one", "two", "three", "two", "from Studio", "two"])

    def test_a_sure_no_leaves_nothing_behind(self):
        self.three()
        self.world.trouble("PATCH /assets", 403)
        self.do("publish --undo", 1)
        self.assertEqual(state.unfinished("lemon-island"), [])

    def test_a_note_nobody_can_read_is_no_reason_to_crash(self):
        path = self.report("unfinished/upload.json")
        path.parent.mkdir(parents=True)
        for damaged in ("", "null", "[]", '{"at": 5}', '{"at": "soon", "what": "upload", "sha256": "x", "game": %d}' % self.number):
            path.write_text(damaged)
            with self.subTest(damaged=damaged):
                self.assertTrue(roblox.todo("lemon-island", self.saved))
                self.do("publish")
                self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()