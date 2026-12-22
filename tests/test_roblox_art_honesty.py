"""What the page may not claim, and when a round may not turn. Each case came out of a cold review."""
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
from art_stats_fake import DAY, NAMES, TODAY, YARD, StandIn, asset  # noqa: E402

import roblox_art_math as math_  # noqa: E402


def days(count, shown, rate, first=0):
    return {f"2027-01-{first + i + 1:02}": {"shown": shown, "hits": round(shown * rate), "spend": 0, "minutes": 0,
                                           "minute_plays": 0} for i in range(count)}


class Turning(StandIn):
    def test_a_picture_never_shown_is_not_dropped_after_seven_days(self):
        self.fill([*YARD, *NAMES[2:4]], TODAY - 8 * DAY, TODAY - DAY, 500, 0.05)
        self.run_tool("save")
        said = self.run_tool("rounds")
        self.assertIn("is not ready to turn", said)
        self.assertIn("never shown", said)

    def test_a_set_outside_the_plan_keeps_the_round_and_is_not_turned(self):
        second = [*YARD, *NAMES[5:8]]
        self.fake.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": f"h{i}"} for i in (1, 2, 6, 7, 8)]}
        self.fill(second, TODAY - 9 * DAY, TODAY - DAY, 500, 0.05)
        self.run_tool("save", day=TODAY - DAY)
        self.fake.config["thumbnails"].pop()
        self.run_tool("save")
        said = self.run_tool("rounds")
        self.assertIn("round 2", said)
        self.assertIn("not in the plan", said)
        self.run_tool("turn", "--yes", code=1)
        self.assertEqual(self.fake.writes, [])

    def test_a_picture_uploaded_by_hand_is_named_as_such_and_crashes_nothing(self):
        self.fake.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": i}
                                                        for i in ("h1", "h2", "h3", "h4", "made-by-hand")]}
        self.fill([*YARD, *NAMES[2:4]], TODAY - 9 * DAY, TODAY - DAY, 500, 0.05)
        self.run_tool("daily")
        for mode, code in (("rounds", 0), ("turn", 1)):
            self.assertIn("a picture this tool did not upload", self.run_tool(mode, code=code))
        self.assertNotIn("made-by-hand", self.text())

    def test_a_refused_picture_does_not_stop_the_rounds_for_good(self):
        self.fake.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": f"h{i}"} for i in range(1, 5)]}
        self.fill([*YARD, *NAMES[2:4]], TODAY - 20 * DAY, TODAY - DAY, 500, 0.05)
        self.run_tool("save")
        said = self.run_tool("turn", "--yes", code=1)
        self.assertIn("turn <listing.json> --yes --anyway", said)
        self.assertNotIn("needs 1000 views", said)
        self.run_tool("turn", "--anyway", code=2)
        self.assertEqual(self.fake.writes, [])
        self.run_tool("turn", "--yes", "--anyway")
        self.assertEqual([t["homepageThumbnailId"] for t in self.fake.config["thumbnails"]],
                         ["h1", "h2", "h6", "h7", "h8"])

    def test_turn_looks_at_what_home_runs_now_before_changing_it(self):
        self.fill([*YARD, *NAMES[2:5]], TODAY - 9 * DAY, TODAY - DAY, 500, 0.05)
        self.run_tool("save")
        self.fake.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": "h1"}]}  # changed since the save
        self.run_tool("turn", "--yes", code=1)
        self.assertEqual(self.fake.writes, [])


class Claims(StandIn):
    def test_a_good_week_is_not_shown_as_a_good_trait(self):
        # round 2 is a week twice as good for everyone; the pictures with a big number are no better
        for i, name in enumerate(NAMES):
            self.traits["pictures"][name]["big_number"] = 5 <= i < 8
        (self.dir / "listing.art.json").write_text(json.dumps(self.traits))
        self.fill([*YARD, *NAMES[2:5]], TODAY - 17 * DAY, TODAY - 11 * DAY, 8000, 0.04)
        self.fill([*YARD, *NAMES[5:8]], TODAY - 10 * DAY, TODAY - 4 * DAY, 8000, 0.08)
        self.fill(NAMES[5:8], TODAY - 10 * DAY, TODAY - 4 * DAY, 8000, 0.0816)
        self.run_tool("save")
        traits = self.text().split("== WHAT THE TRAITS SAY")[1].split("== WHAT TO DO")[0]
        self.assertIn("No hint yet", traits)

    def test_a_gap_that_chance_explains_is_no_hint(self):
        rate = {name: (0.03 if i % 2 == 0 else 0.025) for i, name in enumerate(NAMES[:5])}
        self.fill(NAMES[:5], TODAY - 6 * DAY, TODAY - 4 * DAY, 400, rate)
        self.run_tool("save")
        self.assertIn("No hint yet", self.text())

    def test_try_names_only_what_a_hint_named(self):
        rate = {name: (0.06 if i % 2 == 0 else 0.03) for i, name in enumerate(NAMES[:5])}
        self.fill(NAMES[:5], TODAY - 9 * DAY, TODAY - 4 * DAY, 500, rate)
        self.run_tool("save")
        line = next(l for l in self.text().splitlines() if l.startswith("Try:"))
        self.assertIn("a big number", line)
        self.assertNotIn("words", line)

    def test_a_clear_winner_in_ads_is_said_once_and_ads_have_no_rounds(self):
        self.fake.campaigns = {"c1": [("ad1", asset(NAMES[2])), ("ad2", asset(NAMES[0]))]}
        self.fake.ads = {"ad1": {TODAY - n * DAY: (3000, 210, 1) for n in range(4, 8)},
                         "ad2": {TODAY - n * DAY: (3000, 90, 1) for n in range(4, 8)}}
        self.run_tool("save")
        text = self.text()
        self.assertNotIn("after the last round", text.split("== ADS")[1].split("== WHAT")[0])
        self.assertIn(f"Make more like {NAMES[2]}", text)
        self.assertNotIn("no picture is clearly ahead", text)

    def test_nothing_is_ahead_when_the_yardsticks_cannot_tie_the_weeks(self):
        data = {"a": days(5, 500, 0.06), "b": days(5, 500, 0.04, first=10), "y": days(2, 50, 0.02)}
        rows = {r["picture"]: r for r in math_.judge(data, ["a", "b"], ["y"])}
        self.assertEqual(rows["a"]["verdict"], "not comparable yet")

    def test_one_shared_day_does_not_outweigh_the_weeks(self):
        data = {"a": days(8, 1200, 0.02), "b": days(8, 1200, 0.05, first=7), "y": days(15, 1200, 0.03)}
        data["a"]["2027-01-08"]["hits"] = 120
        self.assertLess(math_.compare("a", "b", data, ["y"]), 0)

    def test_the_bar_allows_for_picking_the_best_of_many(self):
        # eight equal-sized pictures: the leader is 2.8 standard errors over the last, which chance gives often
        data = {f"p{i}": days(5, 2000, 0.03) for i in range(8)}
        data["p0"] = days(5, 2000, 0.0345)
        data["p7"] = days(5, 2000, 0.0276)
        rows = math_.judge(data, list(data), [])
        self.assertNotIn(math_.BEHIND, [r["verdict"] for r in rows])


class Failures(StandIn):
    def test_an_ad_picture_without_a_name_is_asked_again(self):
        self.fake.campaigns = {"c1": [("ad1", "5551")]}
        self.fake.ads = {"ad1": {TODAY - 5 * DAY: (4000, 80, 1.0)}}
        self.run_tool("save")
        self.fake.creative_names = {"5551": "thumb_02"}
        self.run_tool("save")
        self.assertIn("clicked 80", self.row(self.text(), NAMES[1], "ADS"))

    def test_refused_icon_numbers_are_said_and_not_stored(self):
        icons = ["icon.png", "icon2.png"]
        (self.dir / "icon2.png").write_bytes((self.dir / "icon.png").read_bytes() + b"2")
        self.listing.write_text(json.dumps(json.loads(self.listing.read_text()) | {"iconTest": icons}))
        made = {hashlib.sha256((self.dir / name).read_bytes()).hexdigest(): str(i + 1) for i, name in enumerate(icons)}
        (self.dir / "listing.ids.json").write_text(json.dumps({"images": made}))
        with (self.dir / "listing.arttest.jsonl").open("a") as log:
            for i in range(1, 17):  # both icons get every weekday
                log.write(json.dumps({"kind": "icon", "at": f"2027-01-{i:02}T00:05:00+00:00", "file": icons[i % 2],
                                      "found": str((i - 1) % 2 + 1), "now": str(i % 2 + 1)}) + "\n")
        self.fake.refuse = {"icons"}
        said = self.run_tool("save", code=1)
        self.assertIn("Icon numbers not saved: the key lacks universe.analytics:read", said)
        self.assertNotIn('"icons"', self.state().read_text())

    def test_bad_input_ends_in_one_line(self):
        (self.dir / "listing.art.json").write_text("{not json")
        said = self.run_tool("report", code=1)
        self.assertIn("listing.art.json", said)
        self.write_game()
        (self.dir.parent / "state").write_text("a file where the folder should be")
        said = self.run_tool("save", code=1)
        self.assertIn("roblox_art_stats:", said)

    def test_turn_takes_a_bare_key_name_as_the_art_test_does(self):
        import roblox_cloud

        secrets = self.dir.parent / "config" / "secrets"
        secrets.mkdir(parents=True)
        (secrets / "thumbnail_key_the-game").write_text("thumb-fake\n")
        self.fill([*YARD, *NAMES[2:5]], TODAY - 9 * DAY, TODAY - DAY, 500, 0.05)
        self.run_tool("save")
        with mock.patch.object(roblox_cloud, "CONFIG", secrets.parent):
            self.run_tool("turn", "--yes", "--thumbnail-key", "thumbnail_key_the-game")
        self.assertIn("thumb-fake", self.fake.keys)


if __name__ == "__main__":
    unittest.main()
