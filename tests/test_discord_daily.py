"""The daily pass: one question for a quiet chat, a cheer for a round number, and what needs the person."""

import json
import unittest
from datetime import timedelta

from test_discord_case import Case, store


class Daily(Case):
    def setUp(self):
        super().setUp()
        self.g = self.ready("setup")
        self.world.people = 12
        self.general = self.world.named(self.g, "general")["id"]

    def later(self, **time) -> None:
        self.world.ahead += timedelta(**time)

    def asked(self) -> int:
        return sum(row["author"]["id"] == self.world.me["id"] for row in self.world.messages[self.general])

    # ------------------------------------------------ keeping the chat alive
    def test_a_question_only_when_it_is_quiet(self):
        self.world.say(self.general, "hi all", hours_ago=2)
        self.assertIn("people talked", self.do("run"))
        self.assertEqual(self.asked(), 0)
        self.later(hours=23)
        self.assertIn("quiet for a day", self.do("run"))
        self.do("run")
        self.assertEqual(self.asked(), 1)

    def test_it_backs_off_when_nobody_answers_and_then_stops(self):
        days, start = [], self.world.ahead
        for day in range(20):
            before = self.asked()
            # No run starts at the same minute as the one before: a second early, hours early, hours late.
            shift = (timedelta(), timedelta(seconds=-1), timedelta(hours=-5), timedelta(hours=5))[day * 7 % 4]
            self.world.ahead = start + timedelta(days=day) + shift
            said = self.do("run")
            if self.asked() > before:
                days.append(day)
        self.assertEqual(days, [0, 3, 10])
        self.assertIn("so I stopped asking. TELL THE PERSON", said)
        self.world.say(self.general, "I am back!")
        self.later(hours=25)
        self.do("run")
        self.assertEqual(self.asked(), 4)

    def test_no_question_twice(self):
        for _ in range(9):
            self.do("run")
            self.world.say(self.general, "answer")
            self.later(hours=25)
        mine = [row["content"] for row in self.world.messages[self.general] if row["author"] == self.world.me]
        self.assertEqual((len(mine), len(set(mine))), (7, 7), "all questions for before the game is out, once each")
        self.assertIn("write ten new ones, under starters and before_launch in ", self.do("run"))

    def test_nobody_is_there_yet(self):
        self.world.people = 2
        self.assertIn("nobody is here yet", self.do("run"))
        self.assertEqual(self.asked(), 0)

    # ------------------------------------------------ cheering
    def test_cheers_once_for_the_highest_round_number(self):
        store.save_game("sky-hop", {**store.pick("sky-hop")[1], "universeId": 123})
        self.world.roblox = {"visits": 1200, "upVotes": 40}
        self.assertIn("1,200 visits, 40 likes.", self.do("run"))
        self.world.roblox = {"visits": 6100, "upVotes": 520}
        self.later(days=1)
        self.do("run")
        self.do("run")
        self.assertEqual([row["content"] for row in self.world.said(self.g, "news")], [
            "Sky Hop just reached 5,000 visits on Roblox. Thank you to everyone who plays!",
            "Sky Hop just reached 500 likes on Roblox. Thank you, that really helps!"])
        self.world.said(self.g, "news").clear()  # out of sight, but not forgotten
        self.later(days=2)
        self.do("run")
        self.assertEqual(self.world.said(self.g, "news"), [])

    def test_a_cheer_that_had_no_place_comes_later(self):
        store.save_game("sky-hop", {**store.pick("sky-hop")[1], "universeId": 123})
        self.do("run")
        news = self.world.named(self.g, "news")["id"]
        del self.world.channels[news]
        self.world.roblox = {"visits": 1200, "upVotes": 0}
        self.assertIn("1,000 visits is worth a cheer, but there is no #news", self.do("run"))
        self.do("setup")
        self.later(hours=1)
        self.assertIn("cheered for 1,000 visits in #news", self.do("run"))

    def test_when_an_answer_got_lost_nothing_is_said_twice(self):
        """It is not certain then if Discord has it. The next day looks before it writes."""
        store.save_game("sky-hop", {**store.pick("sky-hop")[1], "universeId": 123})
        self.world.plan_trouble("POST .*messages$", None)
        self.assertIn("not certain if that went through", self.do("run", 1))
        self.later(hours=25)
        self.assertIn("so I asked", self.do("run"))
        self.assertEqual(self.asked(), 1)
        self.world.roblox = {"visits": 1200, "upVotes": 0}
        self.world.plan_trouble("POST .*messages$", None)
        self.do("run", 1)
        self.later(hours=25)
        self.assertIn("cheered for 1,000 visits", self.do("run"))
        self.assertEqual(len(self.world.said(self.g, "news")), 1)

    def test_too_many_new_words_at_once_do_not_stop_the_rest(self):
        def more(plan):
            plan["cards"] += [{"id": f"extra{n}", "channel": "help", "title": f"T{n}", "text": "x"} for n in range(16)]
        self.edit(more)
        said = self.do("run", 1)
        self.assertIn("That is enough for now: at most 15 cards in 1 hour", said)
        self.assertIn("Chat: nobody has written here yet, so I asked", said)
        self.assertIn("ran", self.state())

    def test_numbers_that_cannot_be_read_are_not_guessed(self):
        store.save_game("sky-hop", {**store.pick("sky-hop")[1], "universeId": 123})
        for reply in ((500, {}, {}), None, (200, {}, {"data": []})):
            self.world.plan_trouble("roblox/games", reply)
            self.assertIn("could not be read", self.do("run"))
        self.assertEqual(store.read_json(self.home / "state.json")["numbers"], {})

    def test_the_link_to_play_appears_when_the_game_opens(self):
        def page(public):
            store.save_game("sky-hop", {**store.pick("sky-hop")[1], "universeId": 123, "placeId": 77,
                                        "page": {"public": public}})
            self.do("run")
            return json.dumps(self.world.said(self.g, "welcome"))
        self.assertNotIn("Play:", page(False))
        self.assertFalse(any("roblox/" in row["route"] for row in self.world.seen), "nothing to count yet")
        self.assertIn("**Play:** https://www.roblox.com/games/77", page(True))
        self.assertNotIn("Play:", page(False))

    def test_what_needs_the_person_is_listed(self):
        self.world.guilds[self.g]["features"].clear()
        said = self.do("run")
        self.assertIn("FOR THE PERSON: Turn on Community", said)
        self.assertIn("FOR THE PERSON: Ask if you may read", said)

    def test_one_step_that_fails_does_not_stop_the_others(self):
        self.do("run")
        store.write_json(self.home / "state.json", {"began": "empty"})  # nothing else is remembered or there any more
        self.world.messages.update({channel: [] for channel in self.world.messages})
        self.world.plan_trouble("POST .*messages$", (403, {}, {"code": 50013, "message": "Missing Permissions"}), 9)
        said = self.do("run", 1)
        self.assertIn("NOT DONE:\n- card Welcome to Sky Hop", said)
        self.assertIn("Chat: NOT DONE. That is enough for now: at most 1 starter", said)
        self.assertNotIn("FOR THE PERSON: Build", said, "that is a job for the agent")


if __name__ == "__main__":
    unittest.main()
