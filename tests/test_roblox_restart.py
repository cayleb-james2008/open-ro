"""Moving people who are playing to the version that is live: only from older servers, and never at the cost of what was
published before it."""

import unittest

from test_roblox_case import Versions

from openro import roblox
from openro.roblox import api, state


class Restart(Versions):
    def asked(self) -> list[dict]:
        return [one["body"] for one in self.world.writes("restartServers")]

    def servers(self) -> list:
        return [(server["version"], server["closes in"]) for server in self.live["servers"]]

    def uploads(self) -> int:
        return len([one for one in self.world.writes("/assets/") if one["method"] == "PATCH"])

    def two_versions(self) -> None:
        for content in ("good", "broken"):
            self.build(content)
            self.do("publish")

    def test_undo_moves_everybody_at_once_and_only_from_older_servers(self):
        self.two_versions()
        self.world.play(self.live, 1, 2, 3)  # somebody who joins right after the undo is on version 3 already
        said = self.do("publish --undo")
        self.assertEqual(self.contents(), ["good", "broken", "good"])
        self.assertEqual(self.servers(), [(1, 0), (2, 0), (3, None)])
        self.assertEqual(self.asked(), [{"placeIds": [self.live["place"]], "bleedOffServers": False,
                                         "closeAllVersions": False}])
        self.assertIn("Everybody who was playing an older version is moved to this one now.", said)
        self.assertNotIn("--restart", said)

    def test_a_failed_restart_does_not_undo_the_undo(self):
        for what, words in ((403, "NOT DONE: this version is live, but the people who are playing were not moved"),
                            (500, "NOT CERTAIN: this version is live, but Roblox did not say whether it moved"),
                            ("lost", "NOT CERTAIN"), ("dead", "NOT CERTAIN"), ("wait 9999", "NOT DONE")):
            with self.subTest(what=what):
                self.live["versions"].clear()
                self.report("versions.jsonl").unlink(missing_ok=True)
                self.two_versions()
                self.world.play(self.live, 2)
                self.world.trouble(":restartServers", what)
                said = self.do("publish --undo")
                self.assertIn("PUBLISHED: Lemon Island is on Roblox as version 3.", said)
                self.assertIn(words, said)
                self.assertIn("Try again: ./ro publish --restart\nThat is safe: it publishes nothing", said)
                self.assertIn("press the play button", said)
                self.assertEqual((self.contents(), self.log()[-1]["copy_of"]), (["good", "broken", "good"], 1))
                sent = self.uploads()
                said = self.do("publish --restart")  # at once, because the version they are on is a broken one
                self.assertIn("is moved to this one now", said)
                self.assertEqual((self.servers(), self.uploads()), ([(2, 0)], sent))

    def test_with_a_publish_people_get_ten_minutes(self):
        self.do("publish")
        self.world.play(self.live, 1)
        self.build("second")
        said = self.do("publish --restart --note 'two boats'")
        self.assertEqual((self.contents(), self.servers()), (["first", "second"], [(1, 10)]))
        self.assertEqual(self.asked(), [{"placeIds": [self.live["place"]], "bleedOffServers": True,
                                         "bleedOffDurationMinutes": 10, "closeAllVersions": False}])
        self.assertIn("have 10 minutes, then Roblox moves them", said)
        self.assertNotIn("keep the old version", said)

    def test_without_it_a_publish_says_what_happens_to_them(self):
        self.assertNotIn("keep the old version", self.do("publish"), "nobody can be playing an older one yet")
        self.build("second")
        said = self.do("publish")
        self.assertIn("People who are playing right now keep the old version until their server is empty. To move them "
                      "within 10 minutes: ./ro publish --restart\n", said)
        self.assertEqual(self.asked(), [])

    def test_alone_it_publishes_nothing(self):
        self.do("publish")
        self.world.play(self.live, 1)
        self.build("second")
        self.do("publish")
        said = self.do("publish --restart")
        self.assertIn("nothing new is published", said)
        self.assertNotIn("PUBLISHED", said)
        self.assertEqual((len(self.contents()), self.servers()), (2, [(1, 10)]))
        self.world.trouble(":restartServers", 403)
        said = self.do("publish --restart", 1)
        self.assertIn("NOT DONE: the people who are playing were not moved to the newest version.", said)
        self.assertNotIn("is live", said)

    def test_after_a_failed_try_it_can_be_repeated_while_something_new_is_being_made(self):
        self.two_versions()
        self.world.play(self.live, 2)
        self.world.trouble(":restartServers", 500)
        self.do("publish --undo")
        self.build("half finished")
        self.assertIn("What was built since then is not published yet", self.do("publish --restart"))
        self.assertEqual((self.contents(), self.servers()), (["good", "broken", "good"], [(2, 0)]))
        said = self.do("publish --restart")  # now there is nothing left to repeat, so it does both
        self.assertIn("as version 4", said)
        self.assertEqual(self.contents()[-1], "half finished")

    def test_a_note_means_that_something_is_to_be_published(self):
        self.two_versions()
        self.world.trouble(":restartServers", 500)
        self.do("publish --undo")
        self.build("fixed")
        self.assertIn("as version 4", self.do("publish --restart --note 'fixed it'"))
        self.assertEqual(self.contents()[-1], "fixed")

    def test_the_daily_check_remembers_it_until_it_does_not_matter(self):
        def open_ones():
            return [one["how"] for one in roblox.todo("lemon-island", self.saved) if one["rank"] == 2]
        self.two_versions()
        self.world.trouble(":restartServers", 500)
        self.do("publish --undo")
        self.assertEqual(open_ones(), ["./ro publish --restart --game lemon-island"])
        self.assertIn("Move the people", str(roblox.todo("lemon-island", self.saved)))
        self.earlier("restart", 25 * 60)
        self.assertEqual(open_ones(), [])
        self.world.trouble(":restartServers", 500)
        self.do("publish --restart", 1)
        self.build("third")
        self.do("publish")  # what became of the servers before that is another question now
        self.assertEqual(open_ones(), [])

    def test_an_undo_that_arrived_after_all_still_moves_people(self):
        self.two_versions()
        self.world.play(self.live, 2)
        self.world.trouble("PATCH /assets", "lost")
        for after in (2, 0, 0, 0):  # and then Roblox cannot say either which versions there are
            self.world.trouble("/versions", 500, after)
        self.do("publish --undo", 1)
        self.assertEqual(self.servers(), [(2, None)])
        self.do("publish --undo")
        self.assertEqual((self.contents(), self.servers()), (["good", "broken", "good"], [(2, 0)]))

    def test_a_game_that_is_kept_on_roblox_can_be_restarted_but_not_replaced(self):
        self.world.add_version(self.live, b"published in Studio")
        self.world.add_version(self.live, b"published in Studio again")
        self.world.play(self.live, 1, 2)
        self.change(theirs=True, madeHere=False)
        self.do("publish --restart")
        self.assertEqual(self.servers(), [(1, 10), (2, None)])
        self.assertNotIn("placeIds", self.asked()[0], "every place of theirs that has a new version")
        for line in ("publish", f"publish --restart --file {self.file('x.rbxl', b'<roblox!')}", "publish --undo --restart"):
            self.assertIn("This game is kept on Roblox", self.do(line, 1))
        self.assertIn("./ro publish --restart", self.printed)
        self.assertEqual(len(self.live["versions"]), 2)

    def test_newer_servers_are_left_alone_whatever_is_asked(self):
        api.call("restart old servers", state.ids(self.saved), body={"closeAllVersions": True})
        self.assertEqual(self.asked(), [{"closeAllVersions": False}])


if __name__ == "__main__":
    unittest.main()