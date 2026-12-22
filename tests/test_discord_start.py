"""`start`: look at where things stand, and say one next step at a time."""

import json
import re
import unittest

from test_discord_case import HELPER, Case, cli, commands, discord, plan, store


class Start(Case):
    def test_not_connected_yet(self):
        store.forget_key("discord")
        said = self.do("start")
        self.assertIn("RUN: ./ro connect discord\n", said)
        self.assertTrue((self.home / "server.json").is_file(), "the list is there to work on in the meantime")
        self.assertEqual(self.world.seen, [])

    def test_a_key_that_stopped_working(self):
        self.link()
        self.world.plan_trouble("users/@me", (401, {}, {"code": 0, "message": "401: Unauthorized"}))
        self.do("start", 1)
        self.world.seen.clear()
        self.assertIn("connect discord --again", self.do("start"))
        self.assertIn("Connected: yes, but the key no longer works", self.do("status"))
        self.assertEqual(self.world.seen, [])

    def test_in_no_server_yet(self):
        said = self.do("start")
        self.assertIn(f"client_id={self.world.app['id']}&scope=bot&permissions={HELPER}", said)
        self.assertLess(said.index("Steps for discord-server"), said.index("Steps for discord-add"))
        self.assertEqual(self.writes(), [])

    def test_in_several_servers_it_asks_which(self):
        first = self.world.add_server("First\nServer \x1b[31m")
        g = self.world.add_server("Second")
        said = self.do("start")
        self.assertIn('- "First Server [31m"', said)
        self.assertEqual(self.writes(), [])
        self.assertIn('"Second"', self.do("start --server Third", 1))
        self.do("start --server second")
        self.assertEqual(self.note()["guild"], g)
        self.assertIn('This game already has a server: "Second"', self.do(f"start --server {first}", 1))
        store.save_game("other", {"name": "Other"})
        self.assertIn('LINKED: "First Server [31m" is now the server of Other.\n',
                      self.do(f"start --game other --server {first}"))

    def test_a_server_of_another_game_is_left_alone(self):
        g = self.world.add_server("Taken")
        store.save_game("other", {"name": "Other", "discord": {"guild": g}})
        said = self.do("start --game sky-hop")
        self.assertIn("it is not in a server for Sky Hop yet. Every game gets its own.", said)
        self.assertIn("belongs to Other", self.do("start --game sky-hop --server Taken", 1))
        self.assertEqual(self.writes(), [])

    def test_a_right_is_missing(self):
        g = self.world.add_server(rights=HELPER & ~(1 << 28 | 1 << 40))
        said = self.do("start")
        self.assertIn("It misses: Manage Roles; Timeout Members.", said)
        self.assertIn(f"guild_id={g}", said)
        self.assertEqual(self.writes(), [])

    def test_the_bot_was_taken_out(self):
        g = self.link()
        self.do("start")
        self.do("digest --reading no")
        del self.world.guilds[g]
        self.assertIn("not in this server any more", self.do("run", 1))
        said = self.do("start")
        self.assertIn("the bot is not in the old server any more", said)
        self.assertIn("Steps for discord-server", said)
        self.assertNotIn("guild_id", said, "the old server may be gone, so the link has to work for a new one")
        new = self.world.add_server("New Home")
        self.assertIn('- "New Home"', self.do("start"))
        self.do('start --server "New Home"')
        self.assertEqual(self.note()["guild"], new)
        self.assertIs(self.note()["read_chat"], False, "what the person said about reading still counts")
        self.assertEqual(len(self.world.said(new, "rules")), 2)

    def test_the_whole_way(self):
        g = self.world.add_server()
        self.assertIn("Steps for discord-community", self.do("start"))
        self.assertFalse(self.world.onboarding[g]["enabled"])
        before = len(self.writes())
        self.assertIn("Community is still off", self.do("start"))
        self.assertEqual(len(self.writes()), before)
        self.world.guilds[g]["features"].append("COMMUNITY")
        said = self.do("start")
        self.assertIn("DONE", said)
        self.assertIn("https://discord.gg/skyhop1", said)
        self.assertEqual(self.note()["invite"], "https://discord.gg/skyhop1")
        asked = self.world.onboarding[g]
        self.assertTrue(asked["enabled"])
        self.assertEqual([option["title"] for option in asked["prompts"][0]["options"]], ["Updates", "Codes", "Events"])
        self.assertIn("<id:customize>", json.dumps(self.world.said(g, "welcome")))
        before = len(self.writes())
        self.do("start")
        self.do("setup")
        self.assertEqual(len(self.writes()), before, "a second time changes nothing")

    def test_a_server_of_somebody_else_is_never_built_without_asking(self):
        """Anyone who has the link of a bot can add it to their own server."""
        self.world.add_server("Free Robux", owner="4242424242")
        said = self.do("start")
        self.assertIn('ASK THE PERSON if one of these servers is for Sky Hop', said)
        self.assertIn('- "Free Robux"', said)
        self.assertEqual(self.writes(), [])
        self.assertNotIn("discord", store.pick("sky-hop")[1])
        del self.world.app["owner"]
        self.assertIn("ASK THE PERSON", self.do("start"), "not knowing the owner is not a yes")
        self.do('start --server "Free Robux"')
        self.assertTrue(self.note()["invite"])

    def test_an_answer_that_got_lost_says_what_to_do(self):
        self.link()
        self.world.plan_trouble("POST .*roles$", None)
        self.assertIn("Run the same command again", self.do("start", 1))

    def test_the_age_is_asked_first(self):
        self.world.add_server()
        for old in ("", "13-17"):  # the second is from before there were four groups
            store.save_person({"age": old})
            said = self.do("start")
            self.assertIn("ASK THE PERSON: are you under 13, 13 to 15, 16 or 17, or 18 or older?", said)
            self.assertIn("./ro me --age under-13 (or 13-15, or 16-17, or 18+)", said)
            self.assertNotIn("connect discord", said)
        self.assertEqual(self.world.seen, [])
        for age in ("under-13", "13-15", "16-17", "18+"):
            cli.make_parser("me").parse_args(["me", "--age", age])

    def test_the_way_in_depends_on_the_age(self):
        """Roblox takes such a link from 16 years on. Somebody younger never even hears of that step."""
        self.world.add_server(community=True)
        for age, page in (("13-15", False), ("16-17", True), ("18+", True)):
            store.save_person({"age": age})
            said = self.do("start")
            with self.subTest(age=age):
                self.assertIn("This link lets friends in and never runs out: https://discord.gg/skyhop1\n", said)
                self.assertEqual("./ro page --game sky-hop set --discord https://discord.gg/skyhop1" in said, page)
                self.assertEqual("only to players who are 16 or older and did it too" in said, page)
                self.assertEqual("TELL THE PERSON: give it to your friends yourself.\n" in said, not page)
                everything = said + self.do("run") + json.dumps(discord.todo("sky-hop", store.pick("sky-hop")[1]))
                self.assertEqual("./ro page" in everything or "age-check" in everything, page)

    def test_a_parent_has_to_agree_first_and_that_is_said_once(self):
        words = "a parent has to agree to Discord's terms first: https://discord.com/terms"
        for age, told in (("13-15", True), ("16-17", True), ("18+", False)):
            store.save_person({"age": age})
            slug = "for-" + age.strip("+")
            store.save_game(slug, {"name": slug})
            store.forget_key("discord")
            first = self.do(f"start --game {slug}")
            with self.subTest(age=age):
                self.assertEqual(words in first, told)
                self.assertEqual("A parent should also be the first to join your server." in first, told)
                if told:
                    self.assertLess(first.index(words), first.index("NEXT STEP"), "before they agree to anything")
                self.assertNotIn("a parent", self.do(f"start --game {slug}").lower())

    def test_what_nobody_does_is_said_at_the_end(self):
        self.world.add_server(community=True)
        said = self.do("start")
        self.assertIn("TELL THE PERSON: only you can throw somebody out, I cannot. Between my daily rounds nobody "
                      "reads what people write, only the filters are awake.\n", said)
        self.assertIn("ASK THE PERSON, once: may I read the open channels of your server", said)
        self.do("digest --reading no")
        said = self.do("start")
        self.assertNotIn("may I read", said)
        self.assertIn("I cannot. Nobody reads what people write, only the filters are awake.\n", said)
        self.assertNotIn("daily rounds", said, "after a no it is not even read in those")

    def test_a_pause_is_said_and_ends_only_with_resume(self):
        self.link()
        self.do("pause --why 'I need a break'")
        self.assertIn("PAUSED: nothing was done. Only when the person asks to go on: ./ro discord resume",
                      self.do("start"))
        self.assertEqual(self.world.seen, [])

    def test_a_ping_role_that_was_thrown_away_stops_nothing(self):
        g = self.world.add_server()
        self.do("start")
        self.world.guilds[g]["roles"] = [row for row in self.world.guilds[g]["roles"] if row["name"] != "Events"]
        self.world.guilds[g]["features"].append("COMMUNITY")
        said = self.do("start")
        self.assertIn("The role Events was removed by hand", said)
        self.assertIn("DONE", said)
        self.assertEqual([option["title"] for option in self.world.onboarding[g]["prompts"][0]["options"]],
                         ["Updates", "Codes"])

    def test_discord_names_the_part_that_is_wrong(self):
        self.link(community=True)
        wrong = {"0": {"_errors": [{"code": "X", "message": "Must be shorter."}]}}
        self.world.plan_trouble("POST .*rules$", (400, {}, {"code": 50035, "message": "Invalid Form Body", "errors": {
            "trigger_metadata": {"keyword_filter": wrong}}}))
        self.assertIn("Discord said no (400, 50035): Invalid Form Body. trigger_metadata > keyword_filter > 0: Must be "
                      "shorter.", self.do("start", 1))
        self.edit(lambda plan: plan["filters"][3]["words"].append("x" * 61))
        self.assertIn("is longer than 60 letters", self.do("start", 1))

    def test_a_small_list_gets_ready_too(self):
        """Discord wants 7 open channels before it asks questions. Then it says how to go on without them."""
        self.link(community=True)
        self.do("setup --preview")  # that makes the list, and nothing else

        def small(plan):
            del plan["groups"][1]["channels"][1:]
            for part in ("before_launch", "questions"):
                plan["starters"][part] = [text for text in plan["starters"][part] if "{#" not in text]
        self.edit(small)
        self.assertIn("make the list of pings in there empty", self.do("start", 1))
        self.edit(lambda plan: plan.update(pings=[]))
        self.assertIn("DONE", self.do("start"))

    def test_too_young_for_discord(self):
        store.save_person({"age": "under-13"})
        self.world.add_server()
        self.assertIn("13 or older", self.do("start", 1))
        self.assertEqual(self.world.seen, [])

    def test_they_do_not_want_community(self):
        self.world.add_server()
        self.assertIn("They do not want it?", self.do("start"))
        plan_ = store.read_json(self.home / "server.json")
        store.write_json(self.home / "server.json", {**plan_, "pings": []})
        self.assertIn("DONE", self.do("start"))
        self.assertNotIn("Community", " ".join(job["do"] for job in discord.todo("sky-hop", store.pick("sky-hop")[1])))

    def test_the_click_lists_are_really_there(self):
        """The other tests use lists of their own, so a wrong name would not be noticed there."""
        there = store.read_json(store.ROOT / "openro" / "clicks.json")
        for name in ("discord", "discord-server", "discord-add", "discord-community"):
            self.assertTrue(name in there, f"openro/clicks.json has no steps called {name}")
            self.assertTrue(there[name]["do"], name)
        self.assertTrue(there["discord"]["box"])

    def test_the_list_says_start_because_people_have_to_say_yes_first(self):
        """In a server people already use, `setup` is the yes of the person. So the list never tells an agent to."""
        said = " ".join(json.loads(plan.TEMPLATE.read_text(encoding="utf-8"))["read_me"])
        self.assertIn("./ro discord start", said)
        self.assertNotIn("discord setup", said)

    def test_a_damaged_note_about_the_key_stops_nothing(self):
        self.link(community=True)
        for junk in (b"\xff\xfe\x00", b"", b"x" * 5000):
            (store.private_home() / "discord-refused").write_bytes(junk)
            self.assertIn("DONE", self.do("start"))

    def test_every_command_in_a_message_exists(self):
        """An agent types what it reads, so a wrong name in a text is a dead end."""
        texts = [*(store.ROOT / "openro" / "discord").glob("*.py"), plan.TEMPLATE,
                 store.ROOT / "playbook/4-launch/discord.md"]
        found = {hit for path in texts if path.is_file()
                 for hit in re.findall(r"\./ro ([a-z]+)(?: ([a-z]+))?", path.read_text(encoding="utf-8"))}
        self.assertGreater(len(found), 8)
        for command, verb in found:
            self.assertIn(command, cli.COMMANDS)
            if command == "discord" and verb:
                self.assertIn(verb, commands.VERBS)


if __name__ == "__main__":
    unittest.main()
