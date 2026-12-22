"""What the Roblox side asks for in the daily check: quick, true, and without a connection."""

import datetime as dt
import re
import unittest
from urllib.parse import parse_qs, urlsplit

from test_roblox_case import KEY, Case

from openro import clicks, roblox, store
from openro.roblox import routes


class Todo(Case):
    ON_ROBLOX = False

    def todo(self) -> dict:
        """{how: item}, and it never talks to Roblox."""
        before = len(self.world.asked)
        found = roblox.todo("lemon-island", self.saved)
        self.assertEqual(len(self.world.asked), before)
        for one in found:
            self.assertEqual(sorted(one), ["do", "how", "rank", "who", "why"])
            self.assertIn(one["who"], ("agent", "person"))
        return {one["how"]: one for one in found}

    def used(self, days_ago: int, **more) -> None:
        day = str(dt.date.today() - dt.timedelta(days=days_ago))
        store.write_json(store.private_home() / "roblox-key.json", {"used": day, **more})

    def test_from_nothing_to_a_game_with_players(self):
        store.forget_key("roblox")
        self.assertEqual(self.todo()["./ro connect roblox"]["who"], "person")
        store.save_key("roblox", KEY)
        self.assertEqual([*self.todo()], ["./ro publish"])
        self.do("publish")
        self.assertEqual([*self.todo()], ["./ro page show"])
        self.do("page show")
        self.assertEqual({*self.todo()}, {"./ro page picture icon FILE", "./ro page set --description-file FILE",
                                          "./ro page picture thumbnail FILE FILE FILE"})
        self.build("second")
        self.assertIn("./ro publish", self.todo())
        self.do("publish")
        self.assertNotIn("./ro publish", self.todo())
        live = next(iter(self.world.games.values()))
        live.update(description="x" * 100, icon="assets/1", previews=[{"asset": "assets/2"}] * 3, visibility="PUBLIC")
        self.do("page show")
        self.assertEqual([*self.todo()], ["./ro stats"])
        store.write_json(self.report(f"stats-{dt.date.today() - dt.timedelta(days=8)}.json"), {})
        self.assertIn("./ro stats", self.todo())
        store.write_json(self.report(f"stats-{store.today()}.json"), {})
        self.assertEqual(self.todo(), {})

    def test_nothing_is_asked_before_there_is_a_game(self):
        (store.game_dir("lemon-island") / "project/build/lemon-island.rbxl").unlink()
        self.assertEqual(self.todo(), {})
        store.forget_key("roblox")
        self.assertEqual(self.todo(), {})

    def test_what_is_live_decides_whether_there_is_something_new(self):
        self.build("one")
        self.do("publish")
        self.build("two")
        self.do("publish")
        self.build("one")  # taken back in the files, but players still have the second one
        self.assertIn("./ro publish", self.todo())
        self.do("publish --undo")
        self.build("two")  # the one that was just given up on
        self.assertNotIn("./ro publish", self.todo())
        self.build("three")
        self.assertIn("./ro publish", self.todo())

    def test_an_unknown_ending_comes_first(self):
        self.world.trouble("create", "lost")
        self.do("publish", 1)
        first = min(self.todo().values(), key=lambda one: one["rank"])
        self.assertEqual((first["do"], first["how"], first["rank"]), ("Find out how this ended: new game", "./ro publish", 2))
        self.assertIn("Find out how this ended: new game", self.do("today"))

    def test_the_key_is_about_to_stop(self):
        self.do("publish")
        self.used(50)
        self.assertFalse([how for how in self.todo() if "connect" in how])
        self.used(55)
        self.assertIn("5 are left", self.todo()["./ro page show"]["why"])
        self.used(0, end=f"{dt.date.today() + dt.timedelta(days=4)}T00:00:00Z")
        self.assertEqual(self.todo()["./ro connect roblox --again"]["who"], "person")
        self.used(61)
        self.assertIn("./ro connect roblox --check", self.todo())

    def test_a_game_kept_in_roblox_is_looked_after_too(self):
        """As ./ro new --link saves it: no project folder, so nothing to build or to publish from here."""
        number = self.world.add_game(public=True)
        page = {"pictures": 0, "words": 300, "public": True, "seen": store.today()}
        game = {"name": "Old Game", "theirs": True, "universeId": number, "placeId": number + 1, "page": page}
        store.save_game("old-game", game)

        def hows() -> list[str]:
            return [one["how"] for one in roblox.todo("old-game", store.pick("old-game")[1])]

        named = " --game old-game"
        self.assertEqual(hows(), [f"./ro page picture thumbnail FILE FILE FILE{named}", f"./ro stats{named}"])
        self.used(56)
        self.assertEqual(hows()[0], f"./ro page show{named}")
        store.save_game("old-game", {**game, "page": {**page, "pictures": 3, "seen": "2026-01-01"}})
        store.write_json(store.game_dir("old-game") / f"reports/stats-{store.today()}.json", {})
        self.used(0)
        self.assertEqual(hows(), [f"./ro page show{named}"])
        self.do("page --game old-game show")
        self.assertIn(f"./ro page picture icon FILE{named}", hows())
        store.forget_key("roblox")
        (one,) = roblox.todo("old-game", store.pick("old-game")[1])
        self.assertEqual((one["who"], one["how"]), ("person", "./ro connect roblox"))
        self.assertNotIn("built", one["why"])
        (store.game_dir("old-game") / "project/build").mkdir(parents=True)  # even when some files are here by mistake
        store.write_json(store.game_dir("old-game") / "project/default.project.json", {})
        (store.game_dir("old-game") / "project/build/old-game.rbxl").write_bytes(b"x")
        store.save_key("roblox", KEY)
        self.assertFalse([how for how in hows() if "publish" in how])


@unittest.skipUnless("roblox" in clicks.all_steps(), "the steps for the key are not written yet")
class KeyLink(unittest.TestCase):
    def test_the_link_asks_for_exactly_what_is_needed(self):
        """The person's key page is filled in by a link. It must never drift from what the code really uses."""
        links = re.findall(r"\(((?:https://create\.roblox\.com/dashboard/credentials)\?[^)\s]+)\)",
                           " ".join(clicks.steps("roblox")["do"]))
        self.assertEqual(len(links), 1)
        asked = {(scope.split(":")[0], can) for scope in parse_qs(urlsplit(links[0]).query)["scope"]
                 for can in scope.split(":")[2].split(",")}
        self.assertEqual(asked, {tuple(one.split(":")) for one in routes.NEEDED})


if __name__ == "__main__":
    unittest.main()
