"""`setup`: a server that only ever gets what it lacks, and never loses what a person made."""

import json
import re
import unittest

from test_discord_case import Case, store

OPEN = ("general", "show-off", "off-topic", "ideas", "bugs", "help")
READ = ("welcome", "rules", "news", "codes")


class Setup(Case):
    def build(self, line="setup", code=0, **server) -> str:
        self.g = self.link(**server)
        return self.do(line, code)

    def names(self) -> list:
        return [row["name"] for row in self.world.channels.values()]

    def test_who_may_do_what(self):
        self.build()
        for name in READ:
            channel = self.world.named(self.g, name)
            for right in ("SEND_MESSAGES", "SEND_MESSAGES_IN_THREADS", "CREATE_PUBLIC_THREADS"):
                self.assertFalse(self.world.can(channel, right), f"{right} in #{name}")
            self.assertTrue(self.world.can(channel, "VIEW_CHANNEL"))
            self.assertTrue(self.world.can(channel, "SEND_MESSAGES", bot=True))
        for name in OPEN:
            channel = self.world.named(self.g, name)
            self.assertTrue(self.world.can(channel, "SEND_MESSAGES"), name)
            self.assertFalse(self.world.can(channel, "MENTION_EVERYONE"), name)
        for name in ("staff", "alerts", "STAFF"):
            self.assertFalse(self.world.can(self.world.named(self.g, name), "VIEW_CHANNEL"), name)
        self.assertFalse(any(int(role["permissions"]) for role in self.world.guilds[self.g]["roles"][2:]))

    def test_a_preview_changes_nothing(self):
        said = self.build("setup --preview", community=True)
        self.assertIn("channel #rules (only the team writes there)", said)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.note(), {"guild": self.g})

    def test_a_new_server_is_tidied_but_a_used_one_keeps_its_order(self):
        self.build()
        self.assertEqual(self.world.named(self.g, "general")["parent_id"], self.world.named(self.g, "COMMUNITY")["id"])
        self.assertEqual(self.world.named(self.g, "START HERE")["position"], 0)
        used = self.world.add_server("Used")
        for name in ("clips", "memes"):
            self.world.add_channel(used, name)
        store.save_game("other", {"name": "Other", "discord": {"guild": used}})
        home = self.world.named(used, "general")["parent_id"]
        self.do("setup --game other")
        self.assertEqual(self.world.named(used, "general")["parent_id"], home)

    def test_no_channel_of_a_new_server_lets_members_ping_everyone(self):
        """A voice channel has a chat too, and Discord puts one in every new server."""
        self.g = self.link()
        voice = self.world.named(self.g, "General")
        voice["permission_overwrites"] = [{"id": self.g, "type": 0, "allow": "64", "deny": "0"}]
        self.assertIn("members can no longer ping everyone at once in the chat of General", self.do("setup"))
        self.assertEqual(voice["permission_overwrites"][0]["allow"], "64", "what a person set there is still there")
        for channel in self.world.channels.values():
            if channel["type"] != 4:
                self.assertFalse(self.world.can(channel, "MENTION_EVERYONE"), channel["name"])

    def test_what_is_there_is_used_and_never_renamed(self):
        g = self.link(starter=False)
        news = self.world.add_channel(g, "📢│news", settings=[{"id": g, "type": 0, "allow": "64", "deny": "0"}])
        forum = self.world.add_channel(g, "bugs", 15)
        self.do("setup")
        self.assertEqual((self.note()["channels"]["news"], self.note()["channels"]["bugs"]), (news, forum))
        self.assertNotIn("news", self.names())
        self.assertEqual(self.names().count("bugs"), 1)
        settings = {row["id"]: row for row in self.world.channels[news]["permission_overwrites"]}
        self.assertEqual(int(settings[g]["allow"]) & 64, 64, "what a person allowed is still allowed")
        self.assertFalse(self.world.can(self.world.channels[news], "SEND_MESSAGES"))

    def test_a_persons_own_setting_wins_and_that_is_said(self):
        g = self.link(starter=False)
        self.world.add_channel(g, "news", settings=[{"id": g, "type": 0, "allow": str(1 << 11), "deny": "0"}])
        self.assertIn("Everyone can still write in #news", self.do("setup"))
        self.assertTrue(self.world.can(self.world.named(g, "news"), "SEND_MESSAGES"))

    def test_an_open_channel_called_alerts_is_not_used_for_the_team(self):
        g = self.link(starter=False)
        theirs = self.world.add_channel(g, "alerts")
        self.do("setup")
        self.assertNotEqual(self.note()["channels"]["alerts"], theirs)
        self.assertTrue(self.world.can(self.world.channels[theirs], "VIEW_CHANNEL"), "still open for everyone")
        told = {step["metadata"]["channel_id"] for rule in self.world.rules[g] for step in rule["actions"]
                if step["type"] == 2}
        self.assertEqual(told, {self.note()["channels"]["alerts"]})

    def test_a_role_somebody_else_made_is_never_used_for_pings(self):
        """It can open a private channel, and the bot does not even see those."""
        g = self.link()
        theirs = self.world.add_role_by_hand(g, "events")
        self.assertIn("The server already has a role Events. Open-Ro did not make it", self.do("setup", 1))
        self.assertEqual(sorted(self.state()["roles"]), ["Codes", "Updates"])
        self.edit(lambda plan: plan["pings"][2].update(name="Event ping"))
        self.do("setup")
        self.assertNotIn(theirs, self.state()["roles"].values())

    def test_what_a_person_deletes_stays_away_until_setup_is_asked_for(self):
        self.build(community=True)
        gone = self.note()["channels"]["off-topic"]
        del self.world.channels[gone], self.world.messages[gone]
        self.world.said(self.g, "codes").clear()
        self.world.invites[self.g].clear()
        self.world.rules[self.g][:] = [rule for rule in self.world.rules[self.g] if rule["name"] != "Scam links"]
        self.world.onboarding[self.g]["enabled"] = False
        self.edit(lambda plan: plan["cards"][4].update(title="Codes!"))
        before = len(self.writes())
        said = self.do("start")
        for what in ("#off-topic", "The invite link", "The filter Scam links", "The question for new members",
                     'card "Codes!"'):
            self.assertRegex(said, f"{re.escape(what)}.* was removed by hand")
        self.assertNotIn("Everything on the list is there", said)
        self.assertEqual({row["route"].split()[0] for row in self.writes()[before:]}, {"PATCH"}, "nothing is made")
        self.do("setup")
        self.assertIn("off-topic", self.names())
        self.assertTrue(self.world.said(self.g, "codes") and self.world.invites[self.g])
        self.assertTrue(self.world.onboarding[self.g]["enabled"])
        self.assertEqual(len(self.world.onboarding[self.g]["prompts"]), 1)

    def test_a_channel_the_bot_cannot_see_is_not_made_twice(self):
        self.build()
        self.world.named(self.g, "staff")["permission_overwrites"] = [
            {"id": self.g, "type": 0, "allow": "0", "deny": str(1 << 10)}]
        self.assertIn("#staff: The bot cannot see that channel", self.do("setup", 1))
        self.assertEqual(self.names().count("staff"), 1)

    def test_new_words_change_the_card_where_it_is(self):
        self.build()
        first = self.world.said(self.g, "welcome")[0]["id"]
        self.edit(lambda plan: plan["cards"][0]["text"].append("We meet on Friday."))
        self.assertIn('new words for card "Welcome to Sky Hop"', self.do("setup"))
        self.assertEqual([row["id"] for row in self.world.said(self.g, "welcome")], [first])
        self.assertIn("We meet on Friday.", json.dumps(self.world.said(self.g, "welcome")))

    def test_a_run_that_was_cut_short_makes_nothing_twice(self):
        g = self.link()
        for route in ("roles$", "channels$", "invites$", "rules$", "messages$"):
            self.world.plan_trouble(f"POST .*{route}", (429, {}, {"retry_after": 999}))
            self.assertIn("in 17 minutes", self.do("setup", 1))
            self.world.plan_trouble(f"POST .*{route}", None)
            self.do("setup", 1)
        self.do("setup")
        self.assertEqual(len(self.names()), 12 + 4 + 3, "ours, and what Discord puts in a new server")
        self.assertEqual(len(self.world.rules[g]), 8)
        self.assertEqual(len(self.world.said(g, "rules")), 2)
        self.assertEqual(len(self.world.guilds[g]["roles"]), 2 + 3)

    def test_one_no_does_not_stop_the_rest_and_is_reported(self):
        self.world.plan_trouble("POST .*rules$", (403, {}, {"code": 50013, "message": "Missing Permissions"}))
        said = self.build(code=1)
        self.assertRegex(said, "NOT DONE:\n- filter Spam: The bot may not do that")
        self.assertEqual(len(self.world.rules[self.g]), 7)
        self.assertEqual(len(self.world.said(self.g, "help")), 1)

    def test_questions_a_person_made_for_new_members_stay_as_they_are(self):
        g = self.link(community=True)
        theirs = self.world.named(g, "general")["id"]
        asked = {"id": "5", "type": 0, "title": "What do you play on?", "single_select": True, "required": True,
                 "in_onboarding": True, "options": [
                     {"id": "6", "title": "Phone", "description": None, "role_ids": [], "channel_ids": [theirs],
                      "emoji": {"id": None, "name": "phone", "animated": False}}]}
        self.world.onboarding[g].update(prompts=[asked], enabled=True, default_channel_ids=[theirs], mode=1)
        self.do("setup")
        now = self.world.onboarding[g]
        self.assertEqual(now["prompts"][0], asked)
        self.assertEqual(len(now["prompts"][1]["options"]), 3)
        self.assertEqual((now["default_channel_ids"][0], now["mode"]), (theirs, 1))

    def test_settings_that_are_stricter_are_not_made_looser(self):
        g = self.link()
        self.world.guilds[g]["verification_level"] = 4
        self.do("setup")
        now = self.world.guilds[g]
        self.assertEqual((now["verification_level"], now["explicit_content_filter"]), (4, 2))

    def test_the_scam_filters_leave_normal_talk_alone(self):
        self.build()
        found = {}
        for rule in self.world.rules[self.g]:
            patterns = rule["trigger_metadata"].get("regex_patterns")
            if patterns:
                found[rule["name"]] = re.compile("|".join(f"(?:{one[one.index(')') + 1:]})" for one in patterns),
                                                 re.I | re.S)
                quiet = any(step["type"] == 3 for step in rule["actions"])
                self.assertEqual(quiet, rule["name"] == "Scam links", "a warning about scams never gets a time-out")
        tricks, links = found["Free Robux tricks"], found["Scam links"]
        for text in ("FREE ROBUX here: https://a.example/x", "https://b.example/win and get free nitro!"):
            self.assertRegex(text, tricks)
        for text in ("https://get-robux.example", "http://discord-nitro-gift.example/abc", "https://rob1ox.ru/games",
                     "login: https://roblox-verify.xyz"):
            self.assertRegex(text, links)
        self.assertNotRegex("Nobody gives away free Robux! Read https://www.roblox.com/support", links)
        for text in ("is there a free robux code?", "robux are expensive", "https://www.nitrotype.com/racer",
                     "https://www.roblox.com/games/1/Sky-Hop", "https://create.roblox.com/docs",
                     "my nitro boost! https://www.youtube.com/watch?v=1", "https://discord.com/guidelines"):
            self.assertNotRegex(text, tricks)
            self.assertNotRegex(text, links)


if __name__ == "__main__":
    unittest.main()
