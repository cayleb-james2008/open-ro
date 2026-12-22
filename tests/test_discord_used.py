"""A server people already use: nothing changes before they saw the plan, and nobody loses or gets anything unasked."""

import json
import unittest

from test_discord_case import MEMBERS, Case, api, store

VIEW, SEND, FILES, PING_ALL = 1 << 10, 1 << 11, 1 << 15, 1 << 17


class Used(Case):
    def setUp(self):
        super().setUp()
        self.world.people = 40
        self.g = self.link(community=True)
        self.general = self.world.named(self.g, "general")

    def off(self, *rights, who=None) -> dict:
        return {"id": who or self.g, "type": 0, "allow": "0", "deny": str(sum(rights))}

    def on(self, *rights, who=None) -> dict:
        return {"id": who or self.g, "type": 0, "allow": str(sum(rights)), "deny": "0"}

    def names(self) -> list:
        return sorted(row["name"] for row in self.world.channels.values() if row["type"] != 4)

    # ------------------------------------------------ first the plan
    def test_the_plan_comes_first_and_yes_is_setup(self):
        self.world.add_channel(self.g, "codes")
        said = self.do("start")
        self.assertIn("WOULD CHANGE:", said)
        self.assertIn("close #codes: members can still read it, but from now on only the team writes there", said)
        self.assertIn("the bot can see #general, #codes. Is a channel missing there? Then", said)
        self.assertIn("THEY SAY YES: ./ro discord setup --game sky-hop", said)
        self.assertEqual(self.writes(), [])
        for line in ("run", "digest --reading yes"):
            self.assertIn("they have not seen the plan yet", self.do(line, 1))
        self.assertEqual(self.writes(), [])
        self.do("setup")
        self.assertFalse(self.world.can(self.world.named(self.g, "codes"), "SEND_MESSAGES"))
        self.assertIn("DONE", self.do("start"))
        self.do("run")

    def test_a_channel_the_bot_cannot_see_is_asked_about(self):
        rules = self.world.add_channel(self.g, "rules", settings=[self.off(VIEW)])
        self.world.guilds[self.g]["rules_channel_id"] = rules
        self.assertIn("Is a channel missing there? At least one is.", self.do("start"))
        self.world.channels[rules]["permission_overwrites"].append(
            self.on(VIEW, who=self.world.guilds[self.g]["roles"][1]["id"]))
        self.assertNotIn("At least one is.", self.do("start"))
        self.do("setup")
        self.assertEqual(self.names().count("rules"), 1)

    def test_few_people_and_a_hidden_channel_is_no_new_server(self):
        """It looks empty to the bot, because Discord leaves out what it may not see."""
        self.world.people = 2
        secret = self.world.add_channel(self.g, "mods", settings=[self.off(VIEW)])
        self.world.guilds[self.g]["public_updates_channel_id"] = secret
        said = self.do("start")
        self.assertIn("NEXT STEP: people already use this server, so nothing was changed yet.", said)
        self.assertEqual(self.writes(), [])

    def test_pings_in_channels_outside_the_list_are_asked_about_once(self):
        for number in range(7):
            self.world.add_channel(self.g, f"clips-{number}")
        ask = "Members can still ping everyone at once in the chat of General, #clips-0, #clips-1, #clips-2, " \
              "#clips-3 and 3 more"
        self.assertIn(ask, self.do("start"))
        self.assertIn(ask, self.do("setup"))
        self.assertTrue(self.world.can(self.world.named(self.g, "clips-0"), "MENTION_EVERYONE"), "that is up to them")
        self.assertNotIn("ping everyone at once", self.do("start"))

    def test_with_nothing_to_change_there_is_nothing_to_ask(self):
        self.do("start")
        self.do("setup")
        (self.home / "state.json").unlink()
        self.assertIn("DONE", self.do("start"))
        self.assertEqual(self.names().count("rules"), 1)
        self.assertEqual(len(self.world.said(self.g, "rules")), 2, "the cards are found again")

    # ------------------------------------------------ who can do what
    def test_a_role_that_can_still_write_is_named(self):
        member = self.world.add_role_by_hand(self.g, "Member")
        self.world.add_channel(self.g, "codes", settings=[self.on(SEND, who=member)])
        said = self.do("setup")
        self.assertIn("People with the role Member can still write in #codes", said)
        self.assertTrue(self.world.can(self.world.named(self.g, "codes"), "SEND_MESSAGES", role=member))
        self.assertNotIn("can still write in #news", said)

    def test_where_only_one_role_may_write_the_bot_can_too(self):
        verified = self.world.add_role_by_hand(self.g, "Verified")
        for name in ("help", "general"):
            channel = self.general if name == "general" else self.world.channels[self.world.add_channel(self.g, name)]
            channel["permission_overwrites"] = [self.off(SEND), self.on(SEND, who=verified)]
        said = self.do("setup", 1)
        self.assertIn("Not everybody can write in #general", said)
        self.assertIn("make the list of pings in there empty", said)
        self.assertEqual(len(self.world.said(self.g, "help")), 1)
        self.edit(lambda plan: plan.update(pings=[]))
        self.assertIn("nobody has written here yet, so I asked", self.do("run"))
        self.assertFalse(self.world.can(self.general, "SEND_MESSAGES"), "that stays as they wanted it")

    def test_the_bot_never_locks_itself_out(self):
        """What is closed for everyone is closed for the bot as well. So it gets its own right first."""
        news = self.world.add_channel(self.g, "news", settings=[self.off(FILES)])
        self.do("setup")
        sent = [row["route"].split("/")[-1] for row in self.writes() if f"{news}/permissions" in row["route"]]
        self.assertEqual(sent, [self.world.guilds[self.g]["roles"][1]["id"], self.g])
        picture = self.file("a.png", b"\x89PNG\r\n\x1a\n")
        self.do(f"post --channel news --text-file {self.file('a.txt', 'Look!')} --image {picture}")

    def test_when_a_role_opens_everything_a_private_channel_is_still_private(self):
        """Then @everyone sees nothing at all, and no channel says so."""
        self.world.guilds[self.g]["roles"][0]["permissions"] = str(MEMBERS & ~VIEW)
        member = self.world.add_role_by_hand(self.g, "Member", MEMBERS)
        self.world.add_channel(self.g, "staff", settings=[self.off(VIEW, who=member)])
        self.world.add_channel(self.g, "bugs", settings=[self.off(VIEW, who=member)])
        self.world.add_channel(self.g, "alerts")
        self.do("setup", None)
        self.assertEqual((self.names().count("staff"), self.names().count("alerts")), (1, 2), "members see #alerts")
        self.world.say(self.world.named(self.g, "bugs")["id"], "the secret boss is broken", "Kim", 2)
        self.do("digest --reading yes", None)
        said = self.do("digest")
        self.assertIn("NOT READ: only channels that everyone can see are read", said)
        self.assertFalse((store.game_dir("sky-hop") / "reports").exists())

    def test_what_a_person_changes_during_the_run_is_not_undone(self):
        news = self.world.add_channel(self.g, "news")

        def hide(row):
            if row["route"] == f"POST guilds/{self.g}/roles":
                self.world.channels[news]["permission_overwrites"] = [
                    self.off(VIEW), self.on(VIEW, who=self.world.guilds[self.g]["roles"][1]["id"])]
        self.world.hook = hide
        self.do("setup", None)
        self.assertFalse(self.world.can(self.world.channels[news], "VIEW_CHANNEL"))

    def test_a_setting_the_bot_may_not_touch_becomes_a_job_for_the_person(self):
        webhooks = 1 << 29
        self.world.add_channel(self.g, "rules", settings=[self.off(webhooks)])
        self.world.guilds[self.g]["roles"][0]["permissions"] = str(MEMBERS & ~webhooks)
        said = self.do("setup")
        self.assertIn("The bot may not change who can do what in #rules, so a person has to: the channel's", said)
        self.assertIn("DONE", self.do("start"), "said once, and not in the way of the rest")

    def test_private_channels_are_never_offered_to_new_members(self):
        secret = self.world.add_channel(self.g, "plans", settings=[
            self.off(VIEW), self.on(VIEW, who=self.world.guilds[self.g]["roles"][1]["id"])])
        self.do("setup")
        start = self.world.onboarding[self.g]["default_channel_ids"]
        self.assertNotIn(secret, start)
        self.assertNotIn(self.world.named(self.g, "staff")["id"], start)

    # ------------------------------------------------ links, questions and filters that are there
    def test_a_link_that_hands_out_a_role_is_never_shared(self):
        self.world.invites[self.g].append({
            "code": "modsonly", "type": 0, "channel": {"id": self.general["id"]}, "inviter": {"id": "42"}, "max_age": 0,
            "max_uses": 0, "temporary": False, "roles": [{"id": "7", "name": "Moderator"}]})
        self.do("setup")
        said = self.do("start")
        self.assertNotIn("modsonly", said + json.dumps(self.note()))
        self.assertIn("https://discord.gg/skyhop2", said)

    def test_the_link_lasts_and_leads_to_a_channel_people_can_see(self):
        welcome = self.world.add_channel(self.g, "welcome", settings=[
            self.off(VIEW), self.on(VIEW, who=self.world.guilds[self.g]["roles"][1]["id"])])
        self.world.invites[self.g].append({"code": "onehour", "type": 0, "channel": {"id": self.general["id"]},
                                           "inviter": self.world.me, "max_age": 3600, "max_uses": 0})
        self.do("setup", None)
        self.assertEqual(self.note()["invite"], "https://discord.gg/skyhop2")
        self.assertNotEqual(self.world.invites[self.g][-1]["channel"]["id"], welcome)

    def test_questions_somebody_switched_off_stay_off(self):
        power = self.world.add_role_by_hand(self.g, "Developer", 1 << 13)
        option = {"id": "6", "title": "Developer", "description": None, "role_ids": [power], "channel_ids": [],
                  "emoji": {"id": None, "name": None, "animated": False}}
        self.world.onboarding[self.g]["prompts"] = [{
            "id": "5", "type": 0, "title": "Who are you?", "single_select": True, "required": True,
            "in_onboarding": True, "options": [option]}]
        said = self.do("setup")
        self.assertIn("questions for new members that somebody switched off", said)
        self.assertFalse(self.world.onboarding[self.g]["enabled"])
        self.world.onboarding[self.g]["enabled"] = True
        self.do("start")
        titles = [prompt["title"] for prompt in self.world.onboarding[self.g]["prompts"]]
        self.assertEqual(titles, ["Who are you?", "What do you want to get a ping for?"])

    def test_new_members_still_start_with_every_open_channel(self):
        """Without questions they saw everything, so nothing may disappear for them."""
        for name in ("memes", "clips"):
            self.world.add_channel(self.g, name)
        self.do("setup")
        start = self.world.onboarding[self.g]["default_channel_ids"]
        for name in ("memes", "clips", "general", "news", "ideas"):
            self.assertIn(self.world.named(self.g, name)["id"], start)

    def test_when_they_chose_the_first_channels_only_ours_are_added(self):
        memes = self.world.add_channel(self.g, "memes")
        self.world.onboarding[self.g].update(enabled=True, default_channel_ids=[self.general["id"]])
        self.do("setup")
        start = self.world.onboarding[self.g]["default_channel_ids"]
        self.assertNotIn(memes, start)
        self.assertIn(self.world.named(self.g, "ideas")["id"], start)

    def test_six_word_filters_of_their_own_leave_no_room(self):
        for number in range(6):
            self.world.rules[self.g].append({
                "id": self.world.new_id(), "name": f"Own {number}", "trigger_type": 1, "creator_id": "42",
                "enabled": True, "trigger_metadata": {}, "actions": []})
        said = self.do("setup")
        self.assertIn("There is no room for the filter Scam links: the server has 6 word filters", said)
        self.assertIn("DONE", self.do("start"))
        self.assertEqual(len(self.world.rules[self.g]), 6 + 3)

    def test_a_filter_somebody_else_made_is_never_changed(self):
        theirs = {"id": self.world.new_id(), "name": "Their own", "trigger_type": 3, "creator_id": "42",
                  "enabled": False, "trigger_metadata": {}, "actions": [{"type": 1, "metadata": {}}]}
        self.world.rules[self.g].append(dict(theirs))
        self.assertIn("own filter against spam, so that one stays as it is, but it is switched off. Turn it on? A "
                      "person can do that: Server Settings, AutoMod.", self.do("setup"))
        self.edit(lambda plan: plan["filters"][0].update(say="No spam please."))
        self.assertIn("The filter Spam was made by somebody else", self.do("start"))
        self.assertEqual(self.world.rules[self.g][0], theirs)
        gate = api.Gate("sky-hop", self.g)
        for path in ("users/@me", f"guilds/{self.g}/auto-moderation/rules"):
            gate.get(path)
        with self.assertRaises(store.Stop):
            gate.write("PATCH", f"guilds/{self.g}/auto-moderation/rules/{theirs['id']}", {"actions": []}, ("setup",),
                       "x")


if __name__ == "__main__":
    unittest.main()
