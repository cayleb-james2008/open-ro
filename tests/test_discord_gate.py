"""Safety rules 1 to 3: only what is on the list, no pings by accident, and the key stays here.

Each test looks at what really arrived at the stand-in Discord.
"""

import unittest
from datetime import timedelta
from unittest import mock

from test_discord_case import KEY, MEMBERS, AtTheGate, api, store


class Gate(AtTheGate):
    # ---------------------------------------------------------------- 1. only what is on the list
    def test_1_only_listed_requests(self):
        other = self.world.add_server("Somebody Else")
        g, c, theirs = self.g, self.c, self.world.named(other, "general")["id"]
        for method, path in (
                ("PUT", f"guilds/{g}/bans/1"), ("POST", f"guilds/{g}/bulk-ban"), ("DELETE", f"guilds/{g}/members/1"),
                ("PUT", f"guilds/{g}/members/1/roles/2"), ("POST", f"channels/{c}/webhooks"),
                ("DELETE", f"channels/{c}"), ("PUT", f"channels/{c}"), ("DELETE", f"guilds/{g}/roles/1"),
                ("PATCH", f"guilds/{g}/roles/1"),
                ("POST", f"channels/{c}/messages/bulk-delete"), ("DELETE", f"guilds/{g}"), ("PATCH", "users/@me"),
                ("DELETE", f"guilds/{g}/auto-moderation/rules/1"), ("PATCH", f"guilds/{g}/auto-moderation/rules/1"),
                ("POST", "users/@me/channels"), ("DELETE", f"users/@me/guilds/{g}"), ("PATCH", f"guilds/{other}"),
                ("POST", f"channels/{theirs}/messages"), ("POST", f"channels/{c}/messages?x=1"),
                ("POST", f"channels/{c}/../{theirs}/messages"), ("POST", f"/channels/{c}/messages"),
                ("post", f"channels/{c}/messages"), ("GET", f"channels/{c}/messages")):
            with self.subTest(method=method, path=path), self.assertRaises(store.Stop):
                self.gate.write(method, path, {"content": "x"}, ("post",), "x")
        for path in (f"guilds/{other}", f"channels/{theirs}/messages", f"guilds/{g}/members", f"guilds/{g}/bans",
                     f"guilds/{g}/audit-logs", "https://example.com/", f"guilds/{g}/webhooks"):
            with self.subTest(path=path), self.assertRaises(store.Stop):
                self.gate.get(path)
        self.assertEqual(self.world.seen, [])

    def test_1_a_channel_is_ours_only_when_discord_says_so(self):
        other = self.world.add_server("Somebody Else")
        theirs = self.world.named(other, "general")["id"]
        self.refuse(lambda: self.gate.get(f"channels/{theirs}"), "another server")
        self.refuse(lambda: self.gate.get(f"channels/{theirs}/messages"))
        thread = self.world.add_channel(self.g, "a thread", 11, self.c)
        self.refuse(lambda: self.gate.get(f"channels/{thread}/messages"))
        self.gate.get(f"channels/{thread}")
        self.assertEqual(self.gate.get(f"channels/{thread}/messages"), [])

    def test_1_nobody_is_given_power(self):
        g, c, person, role = self.g, self.c, "123456789012345678", self.opt_in()
        for method, path, body in (
                ("PATCH", f"guilds/{g}", {"name": "Mine now"}), ("PATCH", f"guilds/{g}", {"owner_id": person}),
                ("POST", f"guilds/{g}/roles", {"name": "Boss", "permissions": "8", "mentionable": False}),
                ("POST", f"guilds/{g}/roles", {"name": "Loud", "permissions": "0", "mentionable": True}),
                ("POST", f"guilds/{g}/roles", {"name": "Default"}),
                ("PUT", f"channels/{c}/permissions/{person}", {"allow": "1024", "deny": "0", "type": 1}),
                ("PUT", f"channels/{c}/permissions/{person}", {"allow": "1024", "deny": "0", "type": 0}),
                ("PUT", f"channels/{c}/permissions/{role}", {"allow": "1024", "deny": "0", "type": 0}),
                ("PUT", f"channels/{c}/permissions/{g}", {"allow": str(1 << 13), "deny": "0", "type": 0}),
                ("POST", f"guilds/{g}/channels", {"name": "x", "type": 0, "permission_overwrites": [
                    {"id": person, "type": 1, "allow": "1024", "deny": "0"}]}),
                ("POST", f"channels/{c}/invites", {"max_age": 0, "max_uses": 0, "temporary": False, "unique": True}),
                ("PATCH", f"channels/{c}", {"name": "mine"}), ("PATCH", f"channels/{c}", {"permission_overwrites": []}),
                ("PUT", f"channels/{c}/permissions/{g}", {"allow": str(1 << 17), "deny": "0", "type": 0}),
                ("PATCH", "applications/@me", {"flags": 1 << 18}), ("PATCH", "applications/@me", {"description": "x"})):
            with self.subTest(path=path, body=body), self.assertRaises(store.Stop):
                self.gate.write(method, path, body, ("setup",), "x")
        self.assertEqual(self.world.seen, [])

    def test_1_a_change_has_exactly_the_shape_open_ro_uses(self):
        theirs = self.world.named(self.world.add_server("Somebody Else"), "general")["id"]
        here, chat = f"guilds/{self.g}", f"channels/{self.c}/messages"
        for method, path, kind, body in (
                ("POST", f"{here}/channels", "setup", {"name": "x", "type": 2}),
                ("POST", f"{here}/channels", "setup", {"name": "x", "type": 0, "parent_id": theirs}),
                ("PATCH", f"{here}/channels", "setup", [{"id": theirs, "position": 0}]),
                ("PATCH", f"{here}/channels", "setup", [{"id": self.c, "parent_id": theirs}]),
                ("PUT", f"{here}/onboarding", "setup", {"prompts": [], "default_channel_ids": [theirs]}),
                ("POST", chat, "post", {"content": "x", "flags": 1 << 12}),
                ("POST", chat, "post", {"content": "x", "message_reference": {"message_id": "1", "type": 1}}),
                ("POST", chat, "post", {"content": "x", "message_reference": {"message_id": "../1"}}),
                ("DELETE", f"{chat}/1", "delete", {"delete_message_days": 7})):
            with self.subTest(path=path, body=body), self.assertRaises(store.Stop):
                self.gate.write(method, path, body, (kind,), "x", reason="spam")
        self.assertEqual(self.world.seen, [])

    def test_1_what_is_known_about_a_channel_is_what_discord_said_last(self):
        facts, row = self.gate.facts, self.world.channels[self.c]
        row["permission_overwrites"] = [{"id": self.g, "type": 0, "allow": "0", "deny": "2048"}]
        self.gate.get(f"channels/{self.c}")
        self.assertEqual(facts.settings[self.c, self.g], (0, 2048))
        row["permission_overwrites"] = []  # a person took it away again
        self.gate.get(f"channels/{self.c}")
        self.assertNotIn((self.c, self.g), facts.settings)
        facts.learn(f"guilds/{self.g}/threads/active", {"threads": [{"id": "5", "guild_id": "1"}]})
        self.assertNotIn("5", facts.channels, "that one is in another server")

    def test_1_a_filter_blocks_tells_the_team_or_times_out_for_a_day_at_most(self):
        path, fine = f"guilds/{self.g}/auto-moderation/rules", {"type": 1, "metadata": {}}
        base = {"name": "x", "event_type": 1, "trigger_type": 1, "enabled": True, "trigger_metadata": {}}
        for action in ({"type": 3, "metadata": {"duration_seconds": 86401}}, {"type": 4, "metadata": {}},
                       {"type": 2, "metadata": {"channel_id": "123456789012345678"}}):
            with self.subTest(action=action):
                self.refuse(lambda action=action: self.gate.write("POST", path, {**base, "actions": [fine, action]},
                                                                  ("setup",), "x"), "word filter")
        made = self.gate.write("POST", path, {**base, "actions": [fine]}, ("setup",), "x")
        for body in ({"enabled": False}, {"name": "y"}, {"exempt_roles": []}):
            self.refuse(lambda body=body: self.gate.write("PATCH", f"{path}/{made['id']}", body, ("setup",), "x"))
        self.assertEqual(len(self.world.seen), 1)

    def test_1_the_welcome_questions_hand_out_ping_roles_only(self):
        path, app = f"guilds/{self.g}/onboarding", self.world.add_role_by_hand(self.g, "Music Bot")
        self.world.guilds[self.g]["roles"][-1]["managed"] = True  # it belongs to an app, nobody can hand it out
        power, opens = self.opt_in("Boss", str(1 << 13)), self.opt_in("Event team")
        secret = self.world.add_channel(self.g, "planning", settings=[
            {"id": self.g, "type": 0, "allow": "0", "deny": "1024"},
            {"id": self.world.guilds[self.g]["roles"][1]["id"], "type": 0, "allow": "1024", "deny": "0"},
            {"id": opens, "type": 0, "allow": str(1 << 10 | 1 << 13), "deny": "0"}])
        self.world.onboarding[self.g]["prompts"] = [{"id": "1", "options": [{"role_ids": [power]}]}]
        for there in (path, f"guilds/{self.g}/channels"):
            self.gate.get(there)
        self.world.seen.clear()
        for role in (power, opens, app, self.g, "123456789012345678"):
            body = {"prompts": [{"options": [{"role_ids": [role]}]}], "default_channel_ids": [], "enabled": True}
            self.refuse(lambda body=body: self.gate.write("PUT", path, body, ("setup",), "x"), "ping roles")
        self.assertEqual(self.world.seen, [])
        self.assertIn(secret, self.gate.facts.channels)

    def test_1_a_timeout_is_one_member_for_a_week_at_most(self):
        path = f"guilds/{self.g}/members/123456789012345678"
        for body in ({"communication_disabled_until": (self.world.now() + timedelta(days=8)).isoformat()},
                     {"communication_disabled_until": (self.world.now() - timedelta(hours=1)).isoformat()},
                     {"roles": []}, {"nick": "x"}, {"communication_disabled_until": "soon"}):
            with self.subTest(body=body), self.assertRaises(store.Stop):
                self.gate.write("PATCH", path, body, ("timeout",), "x", reason="spam")
        path = f"channels/{self.c}/messages/1"
        self.refuse(lambda: self.gate.write("DELETE", path, None, ("delete",), "x"), "reason")
        self.assertEqual(self.world.seen, [])

    # ---------------------------------------------------------------- 2. pings
    def test_2_nobody_is_pinged_by_accident(self):
        self.post("Hello <@123456789012345678> and <@&987654321012345678>")
        self.assertEqual(self.world.seen[-1]["body"]["allowed_mentions"], {"parse": []})
        self.assertEqual(self.world.said(self.g, "general")[-1]["mention_roles"], [])

    def test_2_a_card_with_new_words_pings_nobody_either(self):
        card = {"flags": 1 << 15, "components": [{"type": 10, "content": "Hi <@123456789012345678>"}]}
        path = f"channels/{self.c}/messages"
        made = self.gate.write("POST", path, card, ("card",), "x")
        self.gate.write("PATCH", f"{path}/{made['id']}", card, ("card",), "x")
        self.assertEqual([row["body"]["allowed_mentions"] for row in self.world.seen], [{"parse": []}] * 2)

    def test_2_everyone_and_here_are_refused(self):
        for text in ("Hi @everyone", "hi @HERE!", "Hi @\u200beveryone", "Hi \uff20everyone", "@\ufe0feveryone",
                     "@everyonehello", "@here1", "@\u0301here"):
            with self.subTest(text=text):
                self.refuse(lambda text=text: self.post(text), "everyone")
        card = {"flags": 1 << 15, "components": [{"type": 17, "components": [{"type": 10, "content": "@everyone hi"}]}]}
        self.refuse(lambda: self.gate.write("POST", f"channels/{self.c}/messages", card, ("card",), "x"), "everyone")
        own = {"content": "hi", "allowed_mentions": {"parse": ["everyone"]}}
        self.refuse(lambda: self.gate.write("POST", f"channels/{self.c}/messages", own, ("post",), "x"))
        self.assertEqual(self.world.seen, [])

    def test_2_a_ping_is_one_opt_in_role_twice_a_day(self):
        role, stranger = self.opt_in(), self.world.guilds[self.g]["roles"][1]["id"]
        self.refuse(lambda: self.post(kinds=("post", "ping"), ping=stranger), "pick")
        self.refuse(lambda: self.post(kinds=("post",), ping=role))
        for _ in range(2):
            self.post(f"New level! <@&{role}>", kinds=("post", "ping"), ping=role)
            self.assertEqual(self.world.said(self.g, "general")[-1]["mention_roles"], [role])
            self.world.ahead += timedelta(hours=2)
        self.assertEqual(self.world.seen[-1]["body"]["allowed_mentions"], {"parse": [], "roles": [role]})
        self.refuse(lambda: self.post(kinds=("post", "ping"), ping=role), "2 pings")
        self.assertEqual(len(self.world.seen), 2)
        self.world.ahead += timedelta(hours=21)
        self.post(f"<@&{role}>", kinds=("post", "ping"), ping=role)

    def test_2_a_role_with_powers_is_never_pinged(self):
        role = self.opt_in(permissions=str(MEMBERS | 1 << 13))
        self.refuse(lambda: self.post(kinds=("post", "ping"), ping=role), "pick")

    def test_2_a_role_everyone_has_is_never_pinged(self):
        """A "Members" role gives no power either, but a ping to it would reach the whole server."""
        members = self.opt_in("Members")
        store.write_json(self.home / "state.json", {"roles": {}})
        self.refuse(lambda: self.post(kinds=("post", "ping"), ping=members), "pick")
        self.assertEqual(self.world.seen, [])

    # ---------------------------------------------------------------- 3. the key
    def test_3_a_saved_key_is_never_posted(self):
        store.save_key("roblox", "r" * 40)
        for text in (KEY, "r" * 40, f"{KEY[:20]}\n{KEY[20:]}", f"{KEY[:20]} {KEY[20:]}", f"{KEY[:9]}\u200b{KEY[9:]}"):
            self.refuse(lambda text=text: self.post(f"look: {text}!"), "key")
        self.refuse(lambda: self.gate.write("DELETE", f"channels/{self.c}/messages/1", None, ("delete",), "x",
                                            reason=f"it had {KEY}"), "key")
        self.assertEqual(self.world.seen, [])
        self.assertFalse((self.home / "actions.jsonl").exists())

    def test_3_the_key_is_cut_out_of_what_discord_says_back(self):
        self.world.plan_trouble("messages", (400, {}, {"code": 50035, "message": f"bad {KEY}"}))
        self.assertNotIn(KEY, self.refuse(self.post))
        self.world.plan_trouble("messages", (400, {}, {"code": 50035, "message": "o" * 150 + KEY}))
        self.assertNotIn(KEY[:20], self.refuse(self.post), "not a part of it either, when a long text is cut off")

    def test_3_a_damaged_key_is_never_sent_or_shown(self):
        (store.private_home() / "keys" / "discord").write_text(f"{KEY[:30]}\n{KEY[30:]}", encoding="utf-8")
        said = self.refuse(lambda: self.gate.get("users/@me"), "connect discord --again")
        self.assertNotIn(KEY[:20], said)
        self.assertEqual(self.world.seen, [])

    def test_3_no_redirect_is_followed(self):
        for status in (301, 302, 303, 307, 308):
            self.world.plan_trouble("users/@me", (status, {"Location": self.address + "elsewhere"}, {}))
            self.refuse(lambda: self.gate.get("users/@me"))
        self.assertEqual({row["route"] for row in self.world.seen}, {"GET users/@me"})

    def test_3_a_refused_key_is_remembered(self):
        self.world.plan_trouble("messages", (401, {}, {"code": 0, "message": "401: Unauthorized"}))
        self.refuse(self.post, "connect discord --again")
        self.world.seen.clear()
        self.refuse(lambda: api.Gate("sky-hop", self.g).get("users/@me"), "connect discord --again")
        self.refuse(self.post)
        self.assertEqual(self.world.seen, [], "nothing is sent with a key Discord refused")
        self.assertTrue(api.check_token(KEY).startswith("Connected as Game Helper"))
        api.Gate("sky-hop", self.g).get("users/@me")

    def test_3_a_refused_key_is_said_also_where_nothing_can_be_written(self):
        """The sandbox of an app can let a command read the folder with the keys, and not write there."""
        self.world.plan_trouble("users/@me", (401, {}, {"code": 0, "message": "401: Unauthorized"}))
        with mock.patch.object(store, "write_text", side_effect=PermissionError):
            self.refuse(lambda: self.gate.get("users/@me"), "connect discord --again")

    def test_3_check_token_explains_the_usual_mistakes(self):
        for value, word in (("123456789012345678", "Application ID"), ("ab" * 32, "Public Key"), ("hello", "Bot page"),
                            ("", "Bot page"), (KEY + "\r\nX: y", "Bot page")):
            with self.subTest(value=value):
                self.refuse(lambda value=value: api.check_token(value), word)
        self.assertEqual(self.world.seen, [])
        wrong = "w" * 24 + "." + "w" * 6 + "." + "w" * 30
        self.assertNotIn(wrong, self.refuse(lambda: api.check_token(wrong), "Reset Token"))


if __name__ == "__main__":
    unittest.main()
