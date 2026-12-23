"""The start-page pictures when an answer gets lost or the notes are damaged: nothing is sent twice or mixed up."""

import json
import unittest

from test_roblox_startpage_case import StartPage


class Lost(StartPage):
    # ------------------------------------------------------------ answers that get lost

    def test_a_lost_picture_that_did_arrive_is_found(self):
        self.world.start_takes = 0
        self.world.trouble("thumbnails/uploads", "lost")
        self.assertIn("NOT DONE: Roblox's own start page still shows what it showed before. Roblox did not say whether "
                      "a.png arrived there. Wait two minutes.\nThen run the same command again. It looks first: no "
                      "picture is uploaded twice.\n", self.put("a", "b"))
        self.assertEqual(self.on_the_page(), [*"ab"])
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"ab"], 2))

    def test_a_lost_picture_that_never_came_is_sent_again_after_looking(self):
        self.world.add_start_picture(self.number, self.data("j"))  # somebody put it there by hand, long ago
        self.world.trouble("thumbnails/uploads", "dead")
        self.put("a", "b")
        self.assertIn("Wait two minutes", self.put("a", "b"))
        self.assertEqual(self.sent("uploads"), 1)
        self.later(3)
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"ab"], 3))

    def test_one_that_got_lost_is_never_mixed_up_with_the_others(self):
        for what, uploads in (("lost", 3), ("dead", 4)):  # it arrived and nobody said so, or it never came
            for spot in (1, 2):
                with self.subTest(what=what, spot=spot):
                    self.afresh()
                    before = self.sent("uploads")
                    self.world.trouble("thumbnails/uploads", what, after=spot)
                    self.assertIn(f"Roblox did not say whether {'abc'[spot]}.png arrived there. Wait two minutes.",
                                  self.put("a", "b", "c"))
                    self.later(3)
                    self.assertIn("3 pictures are active now", self.put("a", "b", "c"))
                    self.assertEqual((self.active(), self.sent("uploads") - before), ([*"abc"], uploads))

    def test_a_lost_one_is_looked_up_before_other_pictures_are_sent(self):
        self.world.trouble("thumbnails/uploads", "lost")
        self.put("a")
        self.later(3)
        self.put("b", "c")
        self.assertEqual(self.active(), [*"bc"])
        self.put("a")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"abc"], 3))

    def test_when_not_all_of_them_arrived_nobody_guesses_which(self):
        self.world.start_takes = 600
        self.put("a", "b")
        first, second = self.world.taking
        del self.world.taking[first]  # the first one never arrived, the second one did
        self.world.start_takes, self.world.start_forgets = 3, {second}
        self.later(24 * 60)
        self.assertIn("Not all of these arrived the last time, and Roblox does not say which: a.png, b.png. They are "
                      "sent again.", self.put("a", "b"))
        self.assertEqual((self.active(), self.sent("uploads")), ([*"ab"], 4))

    def test_nothing_new_is_sent_while_a_lost_one_can_be_mixed_up_with_others(self):
        self.world.start_takes = 600
        self.world.trouble("thumbnails/uploads", "lost", after=1)
        self.put("a", "b", "c")
        self.later(3)
        self.assertIn("Roblox is still taking in pictures from the last try. Wait ten minutes.", self.put("a", "b", "c"))
        self.assertEqual(self.sent("uploads"), 2)
        self.later(10)
        self.put("a", "b", "c")
        self.later(10)
        self.put("a", "b", "c")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"abc"], 3))

    def test_a_lost_answer_about_the_set(self):
        self.world.trouble("personalization/create", "lost")
        self.assertIn("NOT CERTAIN: Roblox did not say whether these are active", self.put("a", "b"))
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("create")), ([*"ab"], 1))

    def test_a_list_that_is_a_little_behind(self):
        self.put("a", "b")
        rows = self.world.start[self.number]["pictures"]
        kept = dict(rows)
        self.world.start[self.number]["sets"].clear()
        rows.clear()
        self.assertIn("NOT DONE", self.put("a", "b"))
        rows.update(kept)
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"ab"], 2))

    # ------------------------------------------------------------ what it remembers

    def test_pictures_of_another_game_are_not_taken_for_its_own(self):
        self.put("a", "b")
        other = self.world.add_game(name="Right One")
        self.change(universeId=other, placeId=self.world.games[other]["place"], madeHere=other)
        self.put("a", "b")
        self.assertEqual([self.world.active(number) for number in (self.number, other)],
                         [[self.data("a"), self.data("b")]] * 2)
        self.change(universeId=self.number, placeId=self.live["place"], madeHere=self.number)
        self.put("b", "a")
        self.assertEqual(self.sent("uploads"), 4, "what it knows about the first game is still there")

    def test_a_damaged_memory_is_no_reason_to_crash(self):
        self.put("a", "b")
        for broken in ("{", "[]", json.dumps({str(self.number): {"x": 5}}), json.dumps({str(self.number): []})):
            with self.subTest(broken=broken):
                self.report("roblox-pictures.json").write_text(broken)
                self.put("a", "b", more="--only")
                self.assertEqual((self.on_the_page(), len(self.active())), ([*"ab"], 2))

    def test_a_picture_that_is_gone_from_the_account_is_sent_again(self):
        self.put("a", "b", "c")
        self.live["previews"] = []
        self.world.assets.clear()
        self.assertIn("Roblox did not accept this", self.do(f"page picture thumbnail {self.shots('a', 'b', 'c')}", 1))
        self.put("a", "b", "c")
        self.assertEqual(self.on_the_page(), [*"abc"])

if __name__ == "__main__":
    unittest.main()
