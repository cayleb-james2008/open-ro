"""What happens later: the bot comes back, things are thrown away or renamed, the list changes, files get damaged."""

import json
import re
import unittest
from pathlib import Path
from unittest import mock

from test_discord_case import Case, store

VIEW, SEND = 1 << 10, 1 << 11


class Later(Case):
    def setUp(self):
        super().setUp()
        self.g = self.ready("start")

    def remove(self, name: str) -> str:
        """A person deletes a channel. Its invite link goes with it."""
        gone = self.world.named(self.g, name)["id"]
        del self.world.channels[gone], self.world.messages[gone]
        self.world.invites[self.g] = [row for row in self.world.invites[self.g] if row["channel"]["id"] != gone]
        return gone

    def filter(self, name: str) -> dict:
        return next(rule for rule in self.world.rules[self.g] if rule["name"] == name)

    def told(self) -> set:
        """Which channels the filters report to."""
        return {step["metadata"]["channel_id"] for rule in self.world.rules[self.g] for step in rule["actions"]
                if step["type"] == 2}

    def post(self, code=0) -> str:
        return self.do(f"post --channel news --text-file {self.file('a.txt', 'New island!')}", code)

    # ------------------------------------------------ the bot
    def show_hidden(self) -> None:
        for name in ("staff", "alerts"):
            self.world.show_the_bot(self.world.named(self.g, name)["id"])

    def test_a_bot_that_was_let_in_again_can_write_again(self):
        self.world.let_in_again(self.g)
        self.post(1)
        said = self.do("start", 1)
        self.assertIn("let the bot write in #news", said)
        self.assertIn("#alerts: The bot cannot see that channel. A person has to let it in", said)
        self.assertEqual(self.told(), {self.world.named(self.g, "alerts")["id"]}, "the filters still report there")
        self.post()
        self.show_hidden()
        self.assertIn("DONE", self.do("start"))
        before = len(self.writes())
        self.do("start")
        self.assertEqual(len(self.writes()), before)
        self.assertEqual([row["name"] for row in self.world.channels.values()].count("staff"), 1)

    def test_another_bot_makes_its_own_cards_and_the_old_ones_can_go(self):
        self.world.let_in_again(self.g, new_bot=True)
        said = self.do("start", 1)
        self.show_hidden()
        self.assertIn("DONE", self.do("start"))
        take_away = re.findall(r"take it away with \./ro (discord .*)", said)
        self.assertEqual(len(take_away), len(self.state()["cards"]))
        self.assertEqual(len(self.world.said(self.g, "rules")), 4)
        for line in take_away:
            self.do(line.split(" ", 1)[1])
        self.assertEqual([row["author"]["id"] for row in self.world.said(self.g, "rules")], [self.world.me["id"]] * 2)
        store.save_game("sky-hop", {**store.pick("sky-hop")[1], "placeId": 77, "page": {"public": True}})
        self.do("run")
        self.assertIn("**Play:**", json.dumps(self.world.said(self.g, "welcome")))
        self.post()

    # ------------------------------------------------ thrown away by hand
    def test_a_removed_channel_stops_nothing(self):
        for name in ("welcome", "ideas", "alerts"):
            self.remove(name)
        store.save_game("sky-hop", {**store.pick("sky-hop")[1], "placeId": 77, "page": {"public": True}})
        self.edit(lambda plan: plan["filters"].append({"name": "Trading", "stops": "words", "words": ["my account"]}))
        said = self.do("run")
        self.assertIn("Chat: ", said)
        for name in ("#welcome", "#ideas", "#alerts"):
            self.assertIn(f"{name} was removed by hand", said)
        self.assertEqual({len(rule["actions"]) - (rule["name"] in ("Too many pings", "Scam links"))
                          for rule in self.world.rules[self.g]}, {1}, "nobody is told in a channel that is gone")
        self.do("setup")
        self.assertIn("<#", json.dumps(self.world.said(self.g, "welcome")))
        self.assertEqual(self.told(), {self.world.named(self.g, "alerts")["id"]})

    def test_a_dead_link_is_never_given_out(self):
        self.world.invites[self.g].clear()
        said = self.do("start") + self.do("status")
        self.assertIn("The invite link (invite) was removed by hand", said)
        self.assertNotIn("discord.gg", said + json.dumps(self.note()))
        self.edit(lambda plan: plan.update(invite=False))
        self.assertNotIn("removed by hand", self.do("start"))
        self.edit(lambda plan: plan.update(invite=True))
        self.world.count += 5
        self.world.invites[self.g].append({"code": "theirs", "inviter": {"id": "42"}, "channel": {"id": "1"},
                                           "max_age": 0, "max_uses": 0})
        self.do("setup")
        self.assertEqual(self.note()["invite"], "https://discord.gg/skyhop2")
        self.assertEqual(self.filter("Links to other servers")["trigger_metadata"]["allow_list"],
                         ["*discord.gg/skyhop2*", "*discord.com/invite/skyhop2*"])

    def test_the_question_can_stay_away_for_good(self):
        self.world.onboarding[self.g].update(enabled=False)
        self.assertIn("The question for new members (ping_question) was removed by hand", self.do("start"))
        self.edit(lambda plan: plan.pop("ping_question"))
        self.assertNotIn("removed by hand", self.do("start"))
        self.assertFalse(self.world.onboarding[self.g]["enabled"])

    def test_one_answer_that_was_taken_out_stays_out(self):
        self.world.onboarding[self.g]["prompts"][0]["options"].pop()
        said = self.do("run")
        self.assertIn("The ping Events in the question for new members was removed by hand", said)
        self.assertNotIn("ping_question", said)
        self.assertEqual(len(self.world.onboarding[self.g]["prompts"][0]["options"]), 2)

    def test_a_ping_role_that_got_a_power_is_no_longer_handed_out(self):
        role = next(row for row in self.world.guilds[self.g]["roles"] if row["name"] == "Events")
        self.world.onboarding[self.g].update(prompts=[], enabled=False)
        self.edit(lambda plan: plan.update(ping_question="What do you want to hear about?"))
        role["permissions"] = str(1 << 33)
        said = self.do("setup", 1)
        self.assertIn("The role Events now gives people extra powers", said)
        self.assertEqual([one["title"] for one in self.world.onboarding[self.g]["prompts"][0]["options"]],
                         ["Updates", "Codes"])
        role["permissions"] = "0"
        self.world.named(self.g, "general")["permission_overwrites"].append(
            {"id": role["id"], "type": 0, "allow": str(1 << 13), "deny": "0"})
        self.assertIn("The role Events now gives people extra powers", self.do("run", 1))
        self.do(f"post --channel news --text-file {self.file('b.txt', 'hi')} --ping Events", 1)

    # ------------------------------------------------ the list changes
    def test_new_words_reach_a_filter_and_a_persons_own_words_stay(self):
        def name(plan, **more):
            next(rule for rule in plan["filters"] if rule["name"] == "Links to other servers").update(more)
        about = self.filter("Links to other servers")["trigger_metadata"]
        about["keyword_filter"].append("*their.own/*")
        about["keyword_filter"].remove("*dsc.gg/*")
        self.edit(lambda plan: name(plan, words=["*discord.gg/*", "*discord.com/invite/*", "*dsc.gg/*", "*new.gg/*"],
                                    allow=["*discord.gg/friends*"], timeout_minutes=5))
        self.assertIn("filter Links to other servers, as it is in the list now", self.do("start"))
        now = self.filter("Links to other servers")
        self.assertEqual(now["trigger_metadata"]["keyword_filter"],
                         ["*discord.gg/*", "*discord.com/invite/*", "*new.gg/*", "*their.own/*"])
        self.assertIn("*discord.gg/friends*", now["trigger_metadata"]["allow_list"])
        self.assertEqual(now["actions"][-1], {"type": 3, "metadata": {"duration_seconds": 300}})
        self.assertIn("Everything on the list is there", self.do("setup"))

    def test_a_new_text_about_a_channel_unless_a_person_wrote_their_own(self):
        self.world.named(self.g, "bugs")["topic"] = "Written by hand"

        def about(plan):
            for channel in plan["groups"][2]["channels"]:
                channel["about"] = f"New: {channel['name']}"
        self.edit(about)
        self.do("start")
        self.assertEqual([self.world.named(self.g, name)["topic"] for name in ("ideas", "bugs")],
                         ["New: ideas", "Written by hand"])

    def test_opening_a_channel_again_is_a_job_for_a_person_and_that_is_said(self):
        self.edit(lambda plan: plan["groups"][0]["channels"][3].update(who="everyone"))
        said = self.do("start")
        self.assertIn("Not everybody can write in #codes", said)
        self.assertNotIn("Everything on the list is there", said)

    def test_a_new_name_for_the_game_changes_everywhere(self):
        store.save_game("sky-hop", {**store.pick("sky-hop")[1], "name": "Cloud \"Jumpers\""})
        self.do("run")
        said = json.dumps(self.world.said(self.g, "welcome"))
        self.assertIn("Welcome to Cloud", said)
        self.assertNotIn("Sky Hop", said)
        self.assertIn('Cloud "Jumpers"', self.world.named(self.g, "news")["topic"])

    def test_a_card_that_moved_says_where_the_old_one_is(self):
        self.edit(lambda plan: plan["cards"][3].update(channel="welcome"))
        said = self.do("start")
        self.assertIn('The old card "safety" is still there', said)
        self.do(re.search(r"take it away with \./ro discord (.*)", said)[1])
        self.assertEqual(len(self.world.said(self.g, "rules")), 1)
        self.assertEqual(len(self.world.said(self.g, "welcome")), 3)

    def test_a_forum_has_no_place_for_a_card(self):
        self.world.named(self.g, "help")["type"] = 15
        self.assertIn('The card "How to get help" is not on the server: #help is a list of posts', self.do("start"))

    def test_a_channel_made_later_is_there_for_new_members_too(self):
        self.edit(lambda plan: plan["groups"][1]["channels"].append({"name": "trading", "about": "Swap things."}))
        self.do("run")
        start = self.world.onboarding[self.g]["default_channel_ids"]
        self.assertIn(self.world.named(self.g, "trading")["id"], start)
        start.remove(self.world.named(self.g, "trading")["id"])
        before = len(self.writes())
        self.do("setup")
        self.assertEqual(len(self.writes()), before, "a person took it out again")

    # ------------------------------------------------ files
    def test_another_server_starts_clean(self):
        other = self.world.add_server("Second")
        game = store.pick("sky-hop")[1]
        store.save_game("sky-hop", {**game, "discord": {**game["discord"], "guild": other}})
        self.do("setup")
        self.assertEqual({row["route"].split("/")[1] for row in self.writes() if "guilds/" in row["route"]}, {other})
        self.assertEqual(len(self.world.said(other, "rules")), 2)
        self.assertTrue(list(self.home.glob("state-until-*.json")))

    def test_a_lost_memory_finds_the_cards_again_under_a_long_chat(self):
        for number in range(150):
            self.world.say(self.world.named(self.g, "help")["id"], f"hello {number}", "Kim")
        (self.home / "state.json").unlink()
        self.assertIn("DONE", self.do("start"))
        self.assertEqual({row["route"].split()[0] for row in self.writes()} - {"PATCH"}, set(), "nothing is made twice")

    def test_a_list_that_an_editor_still_holds_is_read_a_moment_later(self):
        """Windows says no while another program has the file open."""
        real, held = Path.read_bytes, [3]

        def read(path):
            if path.name == "server.json" and held[0]:
                held[0] -= 1
                raise PermissionError(13, "Access is denied")
            return real(path)
        with mock.patch.object(Path, "read_bytes", read):
            self.assertIn("Everything on the list is there", self.do("setup"))
        self.assertEqual(held, [0])

    def test_a_part_that_is_null_counts_as_not_given(self):
        self.edit(lambda plan: plan["groups"][1].update(who=None))
        self.assertIn("Everything on the list is there", self.do("setup"))

    def test_a_lost_list_never_puts_the_example_on_a_server_that_was_built(self):
        (self.home / "server.json").unlink()
        for line in ("run", "start", "setup"):
            self.assertIn("server.json is gone, but the server was built from it", self.do(line, 1))
        self.assertEqual(self.writes(), [])

    def test_a_damaged_file_says_what_to_do(self):
        good = (self.home / "server.json").read_text(encoding="utf-8")
        for part, broken in (("roles", None), ("cards", []), ("start", None), ("settled", {"1": "read"})):
            state = self.state()
            store.write_json(self.home / "state.json", {**state, part: broken})
            for line in ("status", "start", "run"):
                self.assertIn("state.json is damaged. Delete that one file", self.do(line, 1))
            store.write_json(self.home / "state.json", state)
        for path in (("starters", "questions"), ("starters", "before_launch"), ("cheers", "visits"),
                     ("cheers", "likes"), ("starters",), ("cheers",), ("pings",), ("filters", 0, "name"),
                     ("filters", 2, "lists"), ("groups", 0, "name"), ("cards", 0, "text"), ("pings", 0, "name")):
            plan = json.loads(good)
            spot = plan
            for step in path[:-1]:
                spot = spot[step]
            del spot[path[-1]]
            store.write_json(self.home / "server.json", plan)
            with self.subTest(path=path):
                self.assertRegex(self.do("run", 1), r"Fix .*server\.json first:\n- a part is missing")
        for mark, code in ((b"", "utf-8-sig"), (b"", "utf-16")):
            (self.home / "server.json").write_bytes(mark + good.encode(code))
            self.do("start")
        (self.home / "server.json").write_text(good[:200], encoding="utf-8")
        self.assertRegex(self.do("start", 1), "it cannot be read: .* line")
        self.assertEqual(self.writes(), [])


if __name__ == "__main__":
    unittest.main()
