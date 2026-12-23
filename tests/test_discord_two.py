"""Two games with a server each. Without a name, a command goes to the last one, so every printed line names one."""

import re
import unittest

from test_discord_case import Case, store


class Two(Case):
    def setUp(self):
        super().setUp()
        self.first = self.link(community=True, name="Sky Hop Club")
        self.do("start")
        self.do("digest --reading no")
        self.second = self.world.add_server("Lemon Club", community=True)
        store.save_game("lemon-land", {"name": "Lemon Land", "slug": "lemon-land", "discord": {"guild": self.second}})
        self.do("start --game lemon-land")
        self.world.people = 12
        path = store.game_dir("lemon-land") / "game.json"  # sky-hop is the one that was worked on last
        store.write_json(path, {**store.read_json(path), "touched": "2026-01-01T00:00:00+00:00"})
        self.world.seen.clear()

    def touched(self) -> set:
        """The servers something was changed in."""
        found = set()
        for row in self.writes():
            kind, number = row["route"].split(" ")[1].split("/")[:2]
            found.add(number if kind == "guilds" else self.world.channels[number]["guild_id"])
        return found

    def follow(self, said: str, *words: str) -> str:
        """Runs the first printed command that has all these words in it, letter for letter."""
        found = [hit for hit in re.findall(r"\./ro discord ([^\n.()]*--game [\w-]+)", said)
                 if all(word in hit for word in words)]
        self.assertTrue(found, said)
        return self.do(found[0])

    def test_a_printed_command_stays_with_its_game(self):
        gone = self.world.named(self.second, "show-off")["id"]
        del self.world.channels[gone]
        said = self.do("run --game lemon-land")
        self.follow(said, "setup")
        self.assertEqual(self.touched(), {self.second})
        self.assertTrue(self.world.named(self.second, "show-off"))
        self.follow(self.do("start --game lemon-land"), "digest --reading yes")
        self.assertTrue(store.pick("lemon-land")[1]["discord"]["read_chat"])
        self.assertFalse(store.pick("sky-hop")[1]["discord"]["read_chat"], "they said no for this one")

    def test_a_pause_is_for_one_game(self):
        self.assertIn("PAUSED: Lemon Land", self.do("pause --game lemon-land"))
        said = self.do("run --game lemon-land")
        self.do("run")
        self.assertEqual(self.touched(), {self.first})
        self.assertIn("GOING ON again: Lemon Land", self.follow(said, "resume"))

    def test_the_link_of_the_page_names_the_game(self):
        said = self.do("start --game lemon-land")
        self.assertIn("./ro page --game lemon-land set --discord https://discord.gg/", said)


if __name__ == "__main__":
    unittest.main()
