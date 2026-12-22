"""Safety rules 4 to 9: pause, written down first, limits, waiting, rights, and one run at a time."""

import contextlib
import os
import socket
import subprocess
import sys
import unittest
import urllib.error
from datetime import timedelta
from pathlib import Path
from unittest import mock

from test_discord_case import AtTheGate, api, guard, ledger, store


class Brakes(AtTheGate):
    # ---------------------------------------------------------------- 4. pause
    def test_4_a_pause_stops_every_change_but_not_looking(self):
        ledger.pause("sky-hop", "the person said stop")
        self.refuse(self.post, "paused")
        self.gate.get("users/@me")
        self.assertEqual(self.writes(), [])
        self.assertFalse((self.home / "actions.jsonl").exists(), "nothing was tried, so nothing is on the list")

    def test_4_a_pause_stops_a_retry(self):
        self.world.plan_trouble("messages", (429, {"Retry-After": "2"}, {"retry_after": 2.0, "global": False}))
        api.sleep = lambda seconds: ledger.pause("sky-hop", "in between")  # setUp puts the real one back
        self.refuse(self.post, "paused")
        self.assertEqual(len(self.writes()), 1)

    def test_4_an_unreadable_pause_counts_as_paused(self):
        paused = self.home / "paused"
        self.home.mkdir(parents=True)
        if os.name == "posix":  # a link to nowhere "does not exist" for a careless check
            paused.symlink_to("nowhere")
            self.refuse(self.post, "paused")
            paused.unlink()
        paused.mkdir()
        self.refuse(self.post, "paused")
        paused.rmdir()
        with mock.patch.object(ledger.os, "lstat", side_effect=PermissionError):
            self.refuse(self.post, "paused")
        self.assertEqual(self.world.seen, [])

    # ---------------------------------------------------------------- 5. written down first
    def test_5_every_change_is_written_down_before_it_is_sent(self):
        found = []
        self.world.hook = lambda row: found.append(len(store.read_lines(self.home / "actions.jsonl")))
        self.post()
        self.assertEqual(found, [1])
        row = store.read_lines(self.home / "actions.jsonl")[0]
        self.assertEqual((row["what"], row["kinds"]), ("a test post", ["post"]))

    def test_5_nothing_is_sent_when_it_cannot_be_written_down(self):
        (self.home / "actions.jsonl").mkdir(parents=True)
        self.refuse(self.post, "nothing was sent")
        self.assertEqual(self.world.seen, [])

    # ---------------------------------------------------------------- 6. limits
    def test_6_limits_count_every_try(self):
        for number in range(5):
            self.post(f"post {number}")
        self.refuse(self.post, "5 posts")
        self.world.ahead += timedelta(minutes=61)
        for number in range(5):
            self.post(f"later {number}")
        self.world.ahead += timedelta(minutes=61)
        self.refuse(self.post, "10 posts")
        self.assertEqual(len(self.world.seen), 10)
        self.world.ahead += timedelta(hours=23)
        self.post("a new day")

    def test_6_every_kind_of_change_has_a_limit(self):
        """One change is sent for real, the ones before it are only on the list."""
        person = self.world.say(self.c, "x", "Kim", author="555000555000555000")
        end = (self.world.now() + timedelta(hours=1)).isoformat()
        card = {"flags": 1 << 15, "components": [{"type": 10, "content": "x"}]}
        there = f"channels/{self.c}/messages"
        for kind, most, hours, method, path, body in (
                ("setup", 150, 1, "PATCH", f"channels/{self.c}", {"topic": "x"}),
                ("setup", 200, 23, "PATCH", f"channels/{self.c}", {"topic": "x"}),
                ("card", 15, 1, "POST", there, card), ("card", 30, 23, "POST", there, card),
                ("cheer", 2, 23, "POST", there, {"content": "x"}), ("starter", 1, 19, "POST", there, {"content": "x"}),
                ("delete", 20, 1, "DELETE", f"{there}/{person}", None),
                ("delete", 50, 23, "DELETE", f"{there}/1", None),
                ("timeout", 10, 1, "PATCH", f"guilds/{self.g}/members/555000555000555000",
                 {"communication_disabled_until": end}),
                ("timeout", 20, 23, "PATCH", f"guilds/{self.g}/members/555000555000555000",
                 {"communication_disabled_until": end})):
            (self.home / "actions.jsonl").unlink(missing_ok=True)
            at = (self.world.now() - timedelta(hours=hours) + timedelta(minutes=5)).isoformat()
            for _ in range(most - 1):
                store.append_line(self.home / "actions.jsonl", {"at": at, "kinds": [kind]})

            def send(method=method, path=path, body=body, kind=kind):
                reason = "spam" if kind in ("delete", "timeout") else ""
                self.gate.write(method, path, body, (kind,), "x", reason=reason)
            with self.subTest(kind=kind, most=most):
                if path.endswith("/1"):
                    self.refuse(send, "does not exist")  # a try counts too
                else:
                    send()
                self.refuse(send, "That is enough for now", f"at most {most} ")

    def test_6_a_clock_that_was_wrong_does_not_block_for_weeks(self):
        with mock.patch.object(ledger, "clock", lambda: self.world.now() + timedelta(days=30)):
            for number in range(5):
                self.post(f"post {number}")
        self.post("the clock is right again")

    def test_6_a_change_counts_under_its_own_kind(self):
        for kind in ("setup", "delete", "timeout"):
            self.refuse(lambda kind=kind: self.post(kinds=(kind,)), "no limit set for it")
        self.refuse(lambda: self.gate.write("PATCH", f"channels/{self.c}", {"topic": "x"}, ("post",), "x"), "no limit")
        self.assertEqual(self.world.seen, [])

    def test_6_a_line_without_a_time_still_counts(self):
        for _ in range(5):
            store.append_line(self.home / "actions.jsonl", {"at": "?", "kinds": ["post"]})
        self.refuse(self.post, "5 posts")

    def test_6_a_kind_without_a_limit_is_refused(self):
        self.refuse(lambda: self.post(kinds=("anything",)))
        self.refuse(lambda: self.post(kinds=()))
        self.assertEqual(self.world.seen, [])

    # ---------------------------------------------------------------- 7. waiting
    def test_7_waits_as_long_as_discord_says(self):
        self.world.plan_trouble("messages", (429, {}, {"retry_after": 1.5, "global": False}), times=3)
        self.post()
        self.assertEqual(self.waits, [1.5, 1.5, 1.5])
        self.assertEqual(len(store.read_lines(self.home / "actions.jsonl")), 2, "one change, one line, one result")

    def test_7_gives_up_after_four_tries_or_a_long_wait(self):
        self.world.plan_trouble("messages", (429, {}, {"retry_after": 1, "global": True}), times=9)
        self.refuse(self.post, "later")
        self.assertEqual((len(self.world.seen), len(self.waits)), (4, 3))
        self.world.trouble.clear()
        for answer in ((429, {"Retry-After": "31"}, {}), (429, {}, {"retry_after": float("nan")}), (429, {}, {})):
            self.world.plan_trouble("messages", answer)
            self.refuse(self.post, "later")
        self.assertEqual((len(self.world.seen), len(self.waits)), (7, 3))

    def test_7_a_change_that_got_lost_is_never_sent_twice(self):
        for reply in (None, (502, {}, {}), (200, {}, None)):  # the last one is an answer nobody can read
            self.world.seen.clear()
            self.world.plan_trouble("messages", reply)
            with self.assertRaises(api.Unsure):
                self.post()
            self.assertEqual(len(self.world.seen), 1)
        self.assertEqual(store.read_lines(self.home / "actions.jsonl")[1]["result"], "not sure")

    def test_7_without_internet_it_is_certain_that_nothing_was_sent(self):
        for reason in (ConnectionRefusedError(), socket.gaierror(-2, "Name or service not known")):
            with mock.patch.object(api, "fetch", side_effect=urllib.error.URLError(reason)):
                self.refuse(self.post, "could not be reached", "outside of it")
        rows = store.read_lines(self.home / "actions.jsonl")
        self.assertEqual([row["result"] for row in rows if "result" in row], ["not done", "not done"])

    def test_7_an_answer_without_a_readable_time_is_no_problem(self):
        self.world.plan_trouble("users/@me", (200, {"Date": "?"}, self.world.me))
        self.gate.get("users/@me")
        self.assertAlmostEqual((self.gate.facts.now - self.world.now()).total_seconds(), 0, delta=5)

    # ---------------------------------------------------------------- 8. rights
    def test_8_asks_for_no_more_than_it_needs(self):
        for name, bit in (("Kick", 1), ("Ban", 2), ("Administrator", 3), ("Webhooks", 29), ("Nicknames", 27)):
            self.assertFalse(guard.NEEDED & 1 << bit, name)
        self.assertIn(f"permissions={guard.NEEDED}", api.add_link("1", self.g))

    def test_8_settings_someone_made_are_never_taken_away(self):
        theirs = {"id": self.g, "type": 0, "allow": "64", "deny": "2048"}
        self.world.channels[self.c]["permission_overwrites"] = [theirs]
        self.gate.get(f"guilds/{self.g}/channels")
        path = f"channels/{self.c}/permissions/{self.g}"
        for body in ({"allow": "0", "deny": "2048", "type": 0}, {"allow": "64", "deny": "1024", "type": 0}):
            self.refuse(lambda body=body: self.gate.write("PUT", path, body, ("setup",), "x"), "someone made")
        self.gate.write("PUT", path, {"allow": "64", "deny": str(2048 | 1 << 17), "type": 0}, ("setup",), "x")

    def test_8_nothing_of_the_bot_leaks_to_members(self):
        """A setting for everyone never opens other apps or pings, and closed channels are closed for those too."""
        self.do("setup")
        news, general = self.world.named(self.g, "news"), self.world.named(self.g, "general")
        for right in ("SEND_MESSAGES", "USE_EXTERNAL_APPS", "MENTION_EVERYONE", "CREATE_PUBLIC_THREADS",
                      "SEND_MESSAGES_IN_THREADS"):
            self.assertFalse(self.world.can(news, right), right)
        self.assertTrue(self.world.can(general, "SEND_MESSAGES"))
        self.assertFalse(self.world.can(general, "MENTION_EVERYONE"))
        for channel in (row for row in self.world.channels.values() if row["guild_id"] == self.g):
            for row in channel["permission_overwrites"]:
                if row["id"] == self.g:
                    self.assertEqual(row["allow"], "0")

    # ---------------------------------------------------------------- 9. one run at a time
    def test_9_every_command_that_changes_something_waits_for_the_lock(self):
        self.do("setup")
        self.world.seen.clear()
        store.save_person({"age": "18+"})  # for somebody younger, start says something else first
        text = self.file("a.txt", "Hello")
        with mock.patch.object(ledger, "WAIT", 0.05), ledger.only_one("sky-hop"):
            for line in ("start", "setup", "setup --preview", "run", f"post --channel news --text-file {text}",
                         "moderate delete --message 1 --channel news --reason x", "digest", "digest --reading yes",
                         "moderate timeout --member 5 --reason x"):
                with self.subTest(line=line):
                    self.assertIn("busy", self.do(line, 1))
        self.assertEqual(self.world.seen, [])

    def test_9_a_lock_that_does_not_work_says_so(self):
        (self.home / "lock").mkdir(parents=True)
        self.assertIn("cannot be written to", self.do("run", 1))

    def test_9_what_another_part_writes_about_the_game_is_never_lost(self):
        """The Roblox part keeps the number of the game in game.json. So that is only written with its lock held."""
        real, seen = store.write_json, set()

        def write(path, data):
            if path.name == "game.json":
                with contextlib.suppress(store.Stop), store.only_one("game-sky-hop", wait=0):
                    seen.add("another part could write now")
                seen.add("written")
            real(path, data)
        store.save_game("sky-hop", dict(self.GAME))
        with mock.patch.object(store, "write_json", write):
            self.assertIn("LINKED", self.do("start"))
        self.assertEqual(seen, {"written"})

    def test_9_two_runs_cannot_overlap_and_a_crash_frees_the_lock(self):
        code = ("import time\nfrom openro.discord import ledger\nwith ledger.only_one('sky-hop'):\n"
                " print('in', flush=True)\n time.sleep(60)")
        other = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=dict(os.environ),
                                 cwd=Path(__file__).resolve().parents[1])
        try:
            self.assertEqual(other.stdout.readline().strip(), "in")
            with mock.patch.object(ledger, "WAIT", 0.2), self.assertRaises(store.Stop) as got:
                with ledger.only_one("sky-hop"):
                    self.fail("two runs at once")
            self.assertIn("busy", str(got.exception))
        finally:
            other.kill()
            other.communicate()
        with ledger.only_one("sky-hop"):
            pass


if __name__ == "__main__":
    unittest.main()
