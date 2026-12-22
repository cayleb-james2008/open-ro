"""The pictures on Roblox's own start page: one command puts them there too, no picture is sent twice, and a no from
that side never takes away what is on the game's own page."""

import json
import unittest

from test_roblox_case import Case, ago, png

from openro import store
from openro.roblox import startpage

WIDE = (1920, 1080)


class StartPage(Case):
    def shots(self, *names: str) -> str:
        return " ".join(self.file(f"{name}.png", self.data(name)) for name in names)

    def data(self, name: str) -> bytes:
        return png(*WIDE, name)

    def put(self, *names: str, more: str = "") -> str:
        return self.do(f"page picture thumbnail {self.shots(*names)} {more}")

    def active(self) -> list[str]:
        """What is active now, by the name of the file."""
        named = {self.data(name): name for name in "abcdefghij"}
        return [named.get(data, data) for data in self.world.active(self.number)]

    def sent(self, part: str = "") -> int:
        return len(self.world.writes(part))

    def on_the_page(self) -> list[str]:
        return [shot["altText"] for shot in self.live["previews"]]

    def later(self, minutes: float) -> None:
        """As if the last try had been that long ago."""
        self.world.now += minutes * 60
        path = self.report("roblox-pictures.json")
        kept = store.read_json(path)
        for row in kept[str(self.number)].values():
            if "sent" in row:
                row["sent"] = ago(minutes)
        store.write_json(path, kept)

    def afresh(self) -> None:
        self.world.start.clear()
        self.world.taking.clear()
        self.live["previews"] = []
        self.report("roblox-pictures.json").unlink(missing_ok=True)

    # ------------------------------------------------------------ one command does both

    def test_one_command_puts_them_on_both_pages(self):
        said = self.put("a", "b", "c")
        self.assertEqual((self.on_the_page(), self.active()), ([*"abc"], [*"abc"]))
        self.assertIn("There are 3 pictures on the page now", said)
        self.assertIn("On Roblox's own start page 3 pictures are active now.", said)
        self.assertNotIn("Give two to five", said)
        for one in self.world.writes("thumbnails/uploads"):
            self.assertEqual((list(one["form"]), one["names"], one["kinds"]),
                             (["files"], {"files": "file.png"}, {"files": "image/png"}))
        self.assertEqual((self.sent("personalization/create"), self.sent("personalization/update")), (1, 0))

    def test_running_it_twice_uploads_once(self):
        self.put("a", "b", "c")
        before = self.sent()
        self.assertIn("On Roblox's own start page 3 pictures are active now.", self.put("a", "b", "c"))
        self.assertEqual((self.sent(), self.on_the_page(), self.active()), (before, [*"abc"], [*"abc"]))
        self.do(f"page picture thumbnail {self.file('better name.png', self.data('a'))} {self.shots('b', 'c')}")
        self.assertEqual((self.sent("uploads"), self.on_the_page()), (3, ["better name", "b", "c"]))

    def test_the_same_picture_under_two_names_counts_once(self):
        self.do(f"page picture thumbnail {self.shots('a')} {self.file('same.png', self.data('a'))} {self.shots('b')}")
        self.assertEqual((self.active(), self.sent("uploads"), len(self.on_the_page())), ([*"ab"], 2, 2))

    def test_the_newest_five_are_active_and_the_same_set_goes_on(self):
        self.put("a", "b", "c", "d")
        said = self.put("e", "f")
        self.assertEqual(self.active(), [*"efabc"])
        self.assertIn("5 pictures are active now. People see one of them when Roblox shows the game there. 1 older one is "
                      "not active there any more.", said)
        self.assertEqual(len(self.on_the_page()), 6)
        self.assertEqual((self.sent("personalization/create"), self.sent("personalization/update")), (1, 1))
        self.put("g", "h", "i", "j", "a", "b", more="--make-room")
        self.assertEqual(self.active(), [*"ghija"])

    def test_no_more_are_sent_there_than_can_be_active(self):
        self.put(*"abcdefg")
        self.assertEqual((self.on_the_page(), self.active()), ([*"abcdefg"], [*"abcde"]))
        self.assertEqual(self.sent("uploads"), 5)

    def test_only_the_new_ones_when_the_older_ones_have_to_go(self):
        self.put("a", "b", "c")
        self.put("d", "e", more="--only")
        self.assertEqual((self.on_the_page(), self.active()), ([*"de"], [*"de"]))

    def test_what_somebody_made_active_before_stays_while_there_is_room(self):
        self.world.add_set(self.number, *(self.world.add_start_picture(self.number, self.data(name)) for name in "ghi"))
        self.put("a", "b")
        self.assertEqual(self.active(), [*"abghi"])
        self.assertEqual(self.sent("create"), 0, "their numbers would start again from nothing")

    def test_one_picture_is_not_enough_and_that_is_said(self):
        said = self.put("a")
        self.assertIn("On Roblox's own start page 1 picture is active now.\nFrom two on", said)
        self.assertIn("Give two to five", said)
        self.assertEqual(self.active(), ["a"])
        self.put("b")
        self.assertEqual(self.active(), ["b", "a"])

    # ------------------------------------------------------------ what Roblox says about them

    def test_a_picture_roblox_says_no_to(self):
        self.world.start_verdicts[self.data("b")] = "Rejected"
        for _ in range(2):  # the second time it knows
            said = self.put("a", "b", "c")
            self.assertIn("Roblox did not take b.png for its own start page. Make a different one", said)
            self.assertIn("2 pictures are active now", said)
            self.assertEqual((self.active(), self.on_the_page()), ([*"ac"], [*"abc"]))
        self.assertEqual(self.sent("uploads"), 3)

    def test_one_that_was_turned_down_later_makes_room(self):
        self.put("a", "b", "c", "d", "e")
        first = next(iter(self.world.start[self.number]["pictures"].values()))
        first["spam"] = True
        self.assertIn("start page:   4 active (1 not approved by Roblox)\n", self.do("page show"))
        self.put("f")
        self.assertEqual(self.active(), [*"fbcde"])

    def test_while_roblox_is_still_looking_at_them(self):
        for name in "ab":
            self.world.start_verdicts[self.data(name)] = "Reviewing"
        said = self.put("a", "b", "c")
        self.assertEqual(self.active(), [*"abc"])
        self.assertIn("still looking at 2 of them", said)
        self.assertIn("See later how that ended: ./ro page show", said)
        self.assertIn("start page:   3 active, Roblox is still looking at 2 of them", self.do("page show"))

    def test_when_it_does_not_take_pictures_it_is_still_looking_at(self):
        self.world.only_approved = True
        self.world.start_verdicts[self.data("a")] = "Reviewing"
        said = self.put("a", "b")
        self.assertIn('Roblox said: "A thumbnail is not approved."', said)
        self.assertIn("NOT DONE: Roblox's own start page still shows what it showed before.", said)
        self.assertIn("run the same command again", said)
        self.assertEqual((self.active(), self.on_the_page()), ([], [*"ab"]))
        for row in self.world.start[self.number]["pictures"].values():
            row["verdict"] = "Approved"
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"ab"], 2))

    def test_an_upload_that_takes_long(self):
        self.world.start_takes = 600
        said = self.put("a", "b")
        self.assertIn("Roblox is still taking in a.png, b.png. Run the same command again in ten minutes", said)
        self.assertLessEqual(sum(self.slept), 75)
        self.assertEqual(self.active(), [])
        self.later(10)
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"ab"], 2))

    def test_the_older_ones_stay_until_the_new_ones_are_in(self):
        self.put("a", "b")
        self.world.start_slow = {self.data("d")}
        self.assertIn("still taking in d.png.", self.put("c", "d", more="--only"))
        self.assertEqual(self.active(), [*"cab"])
        self.world.start_slow.clear()
        self.put("c", "d", more="--only")
        self.assertEqual(self.active(), [*"cd"])

    def test_coming_back_the_next_day_still_sends_nothing_twice(self):
        self.world.start_takes = 600
        for forgets in (False, True):  # Roblox may not remember for ever what became of an upload
            with self.subTest(forgets=forgets):
                self.afresh()
                self.put("a", "b")
                self.later(24 * 60)
                self.world.start_forgets = set(self.world.taking) if forgets else set()
                self.assertIn("2 pictures are active now", self.put("a", "b"))
                self.assertEqual((self.active(), len(self.world.taking)), ([*"ab"], 2))

    def test_an_upload_that_never_ends_is_sent_again_after_an_hour(self):
        self.world.start_slow = {self.data("a"), self.data("b")}
        self.put("a", "b")
        self.later(55)
        self.assertIn("still taking in a.png, b.png", self.put("a", "b"))
        self.assertEqual(self.sent("uploads"), 2)
        self.later(61)
        self.put("a", "b")
        self.world.start_slow.clear()
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"ab"], 4))

    def test_a_file_the_start_page_refuses_is_named(self):
        self.world.trouble("thumbnails/uploads", 400, after=1)
        said = self.put("a", "b", "c")
        self.assertIn("NOT DONE: Roblox's own start page still shows what it showed before. b.png was not uploaded there.",
                      said)
        self.put("a", "b", "c")
        self.assertEqual((self.active(), self.sent("uploads")), ([*"abc"], 4))

    def test_an_answer_that_does_not_say_what_became_of_it(self):
        self.world.trouble("thumbnails/uploads", "empty")
        self.assertIn("Roblox did not say whether a.png arrived there.", self.put("a", "b"))
        self.later(3)
        self.assertIn("2 pictures are active now", self.put("a", "b"))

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

    # ------------------------------------------------------------ too big, and an older key

    def test_a_file_that_is_too_big_for_the_start_page(self):
        heavy = self.file("heavy.png", self.data("a") + b"0" * 3_000_000)
        large = self.file("large.png", png(3840, 2160))
        said = self.do(f"page picture thumbnail {heavy} {self.shots('b')} {large} {self.shots('c')}")
        self.assertEqual((self.on_the_page(), self.active()), (["heavy", "b", "large", "c"], ["b", "c"]))
        self.assertIn("TOO BIG: heavy.png is 3.0 MB.", said)
        self.assertIn("TOO BIG: large.png is 3840 x 2160.", said)
        self.assertIn("Save it as a JPG of that size", said)
        self.assertEqual(self.sent("uploads"), 2)
        self.do(f"page picture thumbnail {heavy}")
        self.assertEqual(self.active(), ["b", "c"])

    def test_an_older_key_still_fills_the_page(self):
        rights = self.world.scopes.pop("universe.thumbnail")
        said = self.put("a", "b")
        self.assertEqual((self.on_the_page(), self.sent("uploads")), ([*"ab"], 0))
        self.assertIn("There are 2 pictures on the page now", said)
        (line,) = [line for line in said.splitlines() if "universe.thumbnail" in line]
        for words in ("NOT DONE", "https://create.roblox.com/dashboard/credentials", "Read and Write"):
            self.assertIn(words, line)
        shown = self.do("page show")
        self.assertIn("start page:   not known\n", shown)
        self.assertIn("add universe.thumbnail with Read and Write", shown)
        self.world.scopes["universe.thumbnail"] = {"read"}
        self.assertIn("add universe.thumbnail with Read and Write", self.put("a", "b"))
        self.world.scopes["universe.thumbnail"] = rights
        pictures = self.sent("/assets/v1/assets")
        self.put("a", "b")
        self.assertEqual((self.active(), self.sent("/assets/v1/assets")), ([*"ab"], pictures))

    # ------------------------------------------------------------ ./ro page show

    def test_page_show_counts_them(self):
        self.assertIn("start page:   MISSING", self.do("page show"))
        self.assertIn("No picture is active on Roblox's own start page", self.printed)
        self.put("a")
        shown = self.do("page show")
        self.assertIn("start page:   1 active\n", shown)
        self.assertIn("Only one picture is active on Roblox's own start page. From two on", shown)
        self.put("b", "c")
        shown = self.do("page show")
        self.assertIn("start page:   3 active\n", shown)
        self.assertNotIn("own start page", shown)

    def test_page_show_goes_on_without_that_part(self):
        self.world.trouble("/thumbnails", 500)
        self.world.trouble("/thumbnails", 404)
        shown = self.do("page show")
        self.assertIn("start page:   not known\n", shown)
        self.assertIn("in one server: up to 30 players", shown)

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

    def test_the_numbers_of_the_rule(self):
        self.assertEqual((startpage.FEWEST, startpage.MOST, startpage.WIDE, startpage.HIGH, startpage.HEAVY),
                         (2, 5, 1920, 1080, 3_000_000))


if __name__ == "__main__":
    unittest.main()