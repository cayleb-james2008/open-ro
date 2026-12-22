"""One post, one clean-up step, pause and resume, and what the daily check is told."""

import unittest
from datetime import datetime, timedelta
from unittest import mock

from test_discord_case import KEY, Case, api, discord, ledger, store

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


class Talking(Case):
    def setUp(self):
        super().setUp()
        self.g = self.ready("setup")

    def last(self, name="news") -> dict:
        return self.world.said(self.g, name)[-1]

    def post(self, text="New island!", more="", code=0) -> str:
        return self.do(f"post --channel news --text-file {self.file('post.txt', text)} {more}", code)

    # ------------------------------------------------ post
    def test_a_post_with_a_picture_and_a_ping(self):
        said = self.post("New island!", f"--ping Updates --image {self.file('new.png', PNG)}")
        role = store.read_json(self.home / "state.json")["roles"]["Updates"]
        self.assertEqual(self.last()["content"], f"New island!\n<@&{role}>")
        self.assertEqual(self.last()["mention_roles"], [role])
        head, picture = self.writes()[-1]["file"]
        self.assertIn(b'filename="picture.png"\r\nContent-Type: image/png', head)
        self.assertEqual(picture, PNG)
        self.assertIn(f"POSTED in #news: https://discord.com/channels/{self.g}/", said)

    def test_the_same_post_never_goes_out_twice(self):
        self.post()
        self.assertIn("NOT POSTED", self.post(code=1))
        self.world.plan_trouble("POST .*messages$", None)
        self.assertIn("not certain", self.post("Lost on the way", code=1))
        self.assertIn("NOT POSTED", self.post("Lost on the way", code=1))
        said = [row["content"] for row in self.world.said(self.g, "news")]
        self.assertEqual(said, ["New island!", "Lost on the way"])

    def test_a_post_that_was_deleted_can_go_out_again(self):
        """The wrong picture, for example. Discord must really get the second one."""
        first = self.post().split()[-1]
        self.do(f"moderate delete --message {first} --reason 'Wrong picture'")
        second = self.post().split()[-1]
        self.assertNotEqual(first, second)
        self.assertEqual([row["id"] for row in self.world.said(self.g, "news")], [second.split("/")[-1]])

    def test_a_ping_nobody_can_pick_yet_is_no_success(self):
        self.assertNotIn("Nobody got the ping", self.post("With questions", "--ping Updates"))
        self.world.guilds[self.g]["features"].clear()
        state = self.state()
        store.write_json(self.home / "state.json", {**state, "pings": {}})
        self.assertIn("Nobody got the ping: members cannot pick it yet", self.post("Without", "--ping Updates"))

    def test_two_channels_with_the_same_name_are_never_mixed_up(self):
        for name in ("🎉", "📢", "events", "events"):
            self.world.add_channel(self.g, name)
        line = f"--text-file {self.file('a.txt', 'Party!')}"
        self.do(f"post --channel 🎉 {line}")
        self.assertEqual((len(self.world.said(self.g, "🎉")), len(self.world.said(self.g, "📢"))), (1, 0))
        said = self.do(f"post --channel events {line}", 1)
        self.assertIn("There are 2 channels called #events", said)
        second = [spot for spot, row in self.world.channels.items() if row["name"] == "events"][1]
        self.assertIn(second, said)
        self.do(f"post --channel {second} {line}")
        self.assertEqual(len(self.world.messages[second]), 1)

    def test_texts_that_are_refused(self):
        for text, word in (("Hey @everyone", "everyone"), ("", "empty"), ("x" * 2001, "2000"),
                           (b"\xe9\xff\x00", "UTF-8"), (f"my key is {KEY}", "key")):
            with self.subTest(text=text[:20]):
                self.assertIn(word, self.post(text, code=1).replace(KEY, ""))
        self.assertIn("no ping called Everyone", self.post("hi", "--ping Everyone", code=1))
        self.assertIn("There is: ", self.do(f"post --channel nowhere --text-file {self.file('a.txt', 'a')}", 1))
        self.assertIn("picture", self.post("hi", f"--image {self.file('x.png', 'not a picture')}", code=1))
        keys = store.private_home() / "keys" / "discord"
        for more in (["--text-file", str(keys)], ["--text-file", str(self.folder / "x.png"), "--image", str(keys)]):
            self.assertIn("holds the keys", self.do(["post", "--channel", "news", *more], 1))
        self.assertEqual(self.writes(), [])

    def test_text_saved_by_a_windows_program(self):
        for number, code in enumerate(("utf-8-sig", "utf-16")):
            self.post(f"Größer {number}\r\nund neu".encode(code))
            self.assertEqual(self.last()["content"], f"Größer {number}\nund neu")

    # ------------------------------------------------ moderate
    def test_delete_one_message_and_keep_a_copy(self):
        self.world.app["flags"] = 1 << 19
        channel = self.world.named(self.g, "general")["id"]
        kept, bad = self.world.say(channel, "hello"), self.world.say(channel, "a mean message", "Kim")
        self.do(f'moderate delete --message https://discord.com/channels/{self.g}/{channel}/{bad} --reason "Bullying"')
        self.assertEqual([row["id"] for row in self.world.messages[channel]], [kept])
        self.assertEqual(self.writes()[-1]["reason"], "Bullying")
        self.assertEqual(store.read_lines(self.home / "removed.jsonl")[0]["content"], "a mean message")
        self.assertIn("does not exist", self.do(f"moderate delete --message {bad} --channel general --reason x", 1))
        elsewhere = "moderate delete --message https://discord.com/channels/1/2/3 --reason x"
        self.assertIn("another server", self.do(elsewhere, 1))

    def test_a_delete_that_was_refused_is_not_in_the_list_as_done(self):
        self.world.app["flags"] = 1 << 19
        bad = self.world.say(self.world.named(self.g, "general")["id"], "a mean message", "Kim")
        line = f"moderate delete --message {bad} --channel general --reason"
        self.assertIn("there is a saved key", self.do(f"{line} 'He posted {KEY}'", 1))
        self.assertFalse((self.home / "removed.jsonl").exists())
        self.assertIn("150 characters or less", self.do(f"{line} {'x' * 151}", 1))
        rows = store.read_lines(self.home / "removed.jsonl")
        self.assertEqual(rows[-1], {"message": bad, "result": "not removed, or not certain"})
        self.assertEqual(self.writes(), [])

    def test_a_picture_is_in_the_copy_too(self):
        self.world.app["flags"] = 1 << 19
        bad = self.world.say(self.world.named(self.g, "show-off")["id"], "", "Kim", attachments=[
            {"id": "1", "filename": "bad.png", "url": "https://cdn.example/bad.png"}])
        self.do(f"moderate delete --message {bad} --channel show-off --reason 'Not for children'")
        self.assertEqual(store.read_lines(self.home / "removed.jsonl")[0]["attachments"][0]["filename"], "bad.png")

    def test_without_reading_nothing_is_deleted_before_the_person_knows(self):
        """Until reading is on, Discord shows the bot an empty message, so there is nothing to keep."""
        thread = self.world.add_channel(self.g, "thread", 11, self.world.named(self.g, "ideas")["id"])
        bad = self.world.say(thread, "a threat")
        line = f"moderate delete --message https://discord.com/channels/{self.g}/{thread}/{bad} --reason threat"
        self.assertIn("NOT DELETED YET", self.do(line, 1))
        self.assertEqual(len(self.world.messages[thread]), 1)
        self.assertFalse((self.home / "removed.jsonl").exists())
        said = self.do(line + " --no-copy")
        self.assertIn("No copy was kept", said)
        self.assertNotIn("A copy is in", said)
        self.assertEqual(self.world.messages[thread], [])

    def test_time_out_one_member(self):
        bad = self.world.say(self.world.named(self.g, "general")["id"], "spam spam", "Kim", author="555000555000555000")
        self.do(f"moderate timeout --message {bad} --channel general --minutes 30 --reason 'Flooding the chat, é'")
        self.assertIn("555000555000555000", self.world.timeouts)
        self.assertEqual(self.writes()[-1]["reason"], "Flooding%20the%20chat%2C%20%C3%A9")
        self.do("moderate timeout --member 555000555000555000 --minutes 0 --reason 'Said sorry'")
        self.assertIsNone(self.world.timeouts["555000555000555000"])
        owner = self.world.guilds[self.g]["owner_id"]
        self.assertIn("owner or an admin", self.do(f"moderate timeout --member {owner} --reason x", 1))
        self.assertIn("a week", self.do("moderate timeout --member 5 --minutes 10081 --reason x", 1))
        own = self.world.said(self.g, "rules")[0]["id"]
        self.assertIn("a bot", self.do(f"moderate timeout --message {own} --channel rules --reason x", 1))

    def test_a_time_out_after_a_delete(self):
        """The message is gone then, so the number of the person comes from the line that was printed."""
        bad = self.world.say(self.world.named(self.g, "general")["id"], "spam", "Kim", author="555000555000555000")
        said = self.do(f"moderate delete --message {bad} --channel general --reason spam --no-copy")
        line = next(row for row in said.splitlines() if "./ro discord moderate timeout" in row)
        self.do(line.split("./ro discord ")[1].replace("WHY", "Spam"))
        self.assertIn("555000555000555000", self.world.timeouts)

    def test_a_time_out_goes_by_the_clock_of_discord(self):
        """A computer with the wrong time would end it before it starts, or hours too late."""
        self.world.ahead = timedelta(hours=3)
        self.world.say(self.world.named(self.g, "general")["id"], "spam", "Kim", author="555000555000555000")
        for hours in (-1, 9):
            with mock.patch.object(ledger, "clock", lambda hours=hours: self.world.now() + timedelta(hours=hours)):
                self.do("moderate timeout --member 555000555000555000 --minutes 10 --reason spam")
            left = datetime.fromisoformat(self.world.timeouts["555000555000555000"]) - self.world.now()
            self.assertAlmostEqual(left.total_seconds(), 600, delta=5)

    # ------------------------------------------------ pause, resume, status
    def test_pause_stops_every_command(self):
        self.do("pause")
        self.assertIn("PAUSED", self.do("run"))
        self.assertIn("paused", self.post(code=1))
        self.assertIn("paused", self.do("moderate timeout --member 5 --reason x", 1))
        bad = self.world.say(self.world.named(self.g, "general")["id"], "x")
        self.assertIn("paused", self.do(f"moderate delete --message {bad} --channel general --reason x", 1))
        self.assertFalse((self.home / "removed.jsonl").exists())
        self.assertIn("Paused: yes", self.do("status"))
        self.assertEqual(self.writes(), [])
        self.assertIn("PAUSED", self.do("start"))
        self.assertIn("a key must never leave".lower(), self.do(f"pause --why 'He has {KEY}'", 1).lower())
        self.do("resume")
        self.post()

    def test_status_works_without_a_connection(self):
        self.post()
        store.forget_key("discord")
        self.world.seen.clear()
        said = self.do("status")
        self.assertIn("Connected: no", said)
        self.assertIn("post in #news: done", said)
        self.assertEqual(self.world.seen, [])

    # ------------------------------------------------ todo
    def jobs(self) -> list:
        return discord.todo("sky-hop", store.pick("sky-hop")[1])

    def test_todo_says_what_is_next(self):
        self.world.guilds[self.g]["features"].clear()
        self.do("setup")
        self.assertEqual([job["rank"] for job in self.jobs()], [20, 35, 50])
        self.world.guilds[self.g]["features"].append("COMMUNITY")
        self.do("run")
        self.assertEqual([job["rank"] for job in self.jobs()], [50])
        self.do("digest --reading no")
        self.assertEqual(self.jobs(), [])
        self.world.ahead += timedelta(hours=21)
        self.assertEqual([job["how"] for job in self.jobs()], ["./ro discord run --game sky-hop"])
        with mock.patch.object(api, "key_refused", return_value=True):
            self.assertEqual(self.jobs()[0]["rank"], 10)
        self.do("pause")
        self.assertEqual(self.jobs(), [])

    def test_todo_offers_a_server_once_people_can_play(self):
        new = {"name": "New"}
        self.assertEqual(discord.todo("new", new), [], "nobody can play it yet, so a server would be empty")
        new["page"] = {"public": True}
        self.assertEqual([(job["who"], job["rank"]) for job in discord.todo("new", new)], [("agent", 30)])
        store.forget_key("discord")
        self.assertEqual([(job["who"], job["rank"]) for job in discord.todo("new", new)], [("person", 40)])
        self.assertIn("./ro discord pause --game new", discord.todo("new", new)[0]["how"])
        self.assertEqual([job["rank"] for job in self.jobs()], [10], "this one has a server, but no key any more")
        store.save_person({"age": "under-13"})
        self.assertEqual(discord.todo("new", new) + self.jobs(), [])

    def test_todo_goes_on_where_a_first_try_stopped(self):
        store.save_game("sky-hop", dict(self.GAME))
        self.assertEqual([job["rank"] for job in self.jobs()], [30], "there is a key, but no server anywhere")
        self.link()
        (self.home / "state.json").unlink()
        self.assertEqual([job["why"] for job in self.jobs()], ["It is linked, but not finished."])

    def test_todo_never_raises_and_never_calls_discord(self):
        self.world.seen.clear()
        for broken in ("{broken", '["not", "a", "dict"]'):
            (self.home / "state.json").write_text(broken, encoding="utf-8")
            self.assertEqual([job["rank"] for job in self.jobs()], [15])
            self.assertEqual(set(self.jobs()[0]), {"who", "do", "why", "how", "rank"})
            self.assertIn("damaged", self.jobs()[0]["why"])
        self.assertEqual([job["rank"] for job in discord.todo("sky-hop", {"discord": ["odd"]})], [15])
        self.assertEqual(self.world.seen, [])


if __name__ == "__main__":
    unittest.main()
