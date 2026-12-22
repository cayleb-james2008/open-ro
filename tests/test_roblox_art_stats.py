"""The daily save and the report of roblox_art_stats.py against the stand-in Roblox."""
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
from art_stats_fake import DAY, NAMES, TODAY, YARD, StandIn, asset, stats


class Save(StandIn):
    def test_a_day_missing_on_roblox_is_taken_later(self):
        self.fill(NAMES[:1], TODAY - 8 * DAY, TODAY - 4 * DAY, 400, 0.05)
        del self.fake.home[asset(NAMES[0])][TODAY - 6 * DAY]
        self.run_tool("save")
        self.assertRegex(self.row(self.text(), NAMES[0]), r"shown 1600 ")
        self.fake.put(NAMES[0], TODAY - 6 * DAY, 400, 20)
        self.run_tool("save", day=TODAY + DAY)
        self.assertRegex(self.row(self.text(TODAY + DAY), NAMES[0]), r"shown 2000 ")

    def test_a_week_off_gives_what_daily_runs_give(self):
        self.fill(NAMES[:3], TODAY - 12 * DAY, TODAY - DAY, 300, 0.05)
        for offset in range(9, -1, -1):
            self.run_tool("save", day=TODAY - offset * DAY)
        daily = self.text()
        self.state().unlink()
        self.run_tool("save", day=TODAY)
        once = self.text()
        self.assertEqual(daily.split("== HOME")[1], once.split("== HOME")[1])

    def test_a_restated_day_takes_the_new_number_and_keeps_the_old_line(self):
        self.fill(NAMES[:1], TODAY - 5 * DAY, TODAY - 4 * DAY, 600, 0.05)
        self.run_tool("save")
        before = self.state().read_text()
        self.fake.put(NAMES[0], TODAY - 5 * DAY, 900, 45)
        self.run_tool("save", day=TODAY + DAY)
        self.assertTrue(self.state().read_text().startswith(before))
        self.assertRegex(self.row(self.text(TODAY + DAY), NAMES[0]), r"shown 1500 ")

    def test_two_runs_change_nothing(self):
        self.fill(NAMES[:5], TODAY - 6 * DAY, TODAY - DAY, 500, 0.05)
        self.fake.campaigns = {"c1": [("ad1", asset(NAMES[0]))]}
        self.fake.ads = {"ad1": {TODAY - 5 * DAY: (2000, 40, 0.5)}}
        self.run_tool("daily")
        lines, page = self.state().read_text().splitlines(), self.state("report.html").read_text()
        self.run_tool("daily")
        again = self.state().read_text().splitlines()
        self.assertEqual(again[:len(lines)], lines)
        self.assertEqual([json.loads(line)["kind"] for line in again[len(lines):]], ["run"])
        self.assertEqual(self.state("report.html").read_text(), page)

    def test_a_half_written_line_breaks_nothing(self):
        self.fill(NAMES[:1], TODAY - 6 * DAY, TODAY - 4 * DAY, 600, 0.05)
        self.run_tool("save")
        with self.state().open("a") as out:
            out.write('{"kind": "day", "src": "ho')
        self.fake.put(NAMES[0], TODAY - 3 * DAY, 600, 30)
        self.run_tool("save", day=TODAY + DAY)
        self.assertRegex(self.row(self.text(TODAY + DAY), NAMES[0]), r"shown 2400 ")

    def test_403_on_ads_only_keeps_the_home_numbers_and_names_the_permission(self):
        self.fill(NAMES[:2], TODAY - 6 * DAY, TODAY - 4 * DAY, 500, 0.05)
        self.fake.ads = {"ad1": {TODAY - 5 * DAY: (2000, 40, 0.5)}}
        for refused, permission in (("adsmanagement", "ad.campaign:read"), ("adsmetrics", "universe.analytics:read")):
            self.fake.refuse = {refused}
            said = self.run_tool("save", code=1)
            lines = [line for line in said.splitlines() if permission in line]
            self.assertEqual(len(lines), 1, said)
            self.assertNotIn("Traceback", said)
            self.assertNotIn("test-key", said)
            self.assertRegex(self.row(self.text(), NAMES[0]), r"shown 1500 ")

    def test_a_day_whose_plays_could_not_be_read_is_not_counted_as_nobody_playing(self):
        self.fill(NAMES[:1], TODAY - 5 * DAY, TODAY - 4 * DAY, 600, 0.05)
        self.fake.refuse = {"ThumbnailQualifiedPlays"}
        self.run_tool("save", code=1)
        self.assertNotIn("%", self.row(self.text(), NAMES[0]))
        self.fake.refuse = set()
        self.run_tool("save", day=TODAY + DAY)
        self.assertIn("shown 1200  played 60  rate 5.00%", self.row(self.text(TODAY + DAY), NAMES[0]))

    def test_no_plays_point_is_nobody_playing_but_never_erases_plays(self):
        self.fill(NAMES[:1], TODAY - 5 * DAY, TODAY - 5 * DAY, 600, 0.05)
        self.fake.put(NAMES[0], TODAY - 4 * DAY, 600, None)  # Roblox sends no point for a day without plays
        self.run_tool("save")
        self.assertIn("shown 1200  played 30  rate 2.50%", self.row(self.text(), NAMES[0]))
        self.fake.put(NAMES[0], TODAY - 5 * DAY, 600, None)
        self.run_tool("save", day=TODAY + DAY)
        self.assertIn("played 30 ", self.row(self.text(TODAY + DAY), NAMES[0]))

    def test_the_games_own_key_is_tried_first(self):
        import roblox_cloud

        secrets = self.dir.parent / "config" / "secrets"
        secrets.mkdir(parents=True)
        (secrets / "analytics_key_the-game").write_text("own-fake\n")
        (secrets / "analytics_key").write_text("shared-fake\n")
        self.fill(NAMES[:1], TODAY - 5 * DAY, TODAY - 4 * DAY, 500, 0.05)
        with mock.patch.object(roblox_cloud, "CONFIG", secrets.parent), mock.patch.dict("os.environ"):
            del __import__("os").environ["ROBLOX_CLOUD_KEY_FILE"]
            said = self.run_tool("save")
        self.assertEqual(set(self.fake.keys), {"own-fake"})
        self.assertNotIn("own-fake", said)


class Report(StandIn):
    def test_no_data_at_all_shows_no_number_and_says_what_it_waits_for(self):
        self.run_tool("daily")
        text = self.state("report.txt").read_text()
        self.assertIn("No numbers yet", text)
        self.assertIn("Waiting for", text)
        self.assertNotRegex(text, r"[0-9]%")
        self.assertIn("not shown yet", self.row(text, NAMES[0]))
        page = self.state("report.html").read_text()
        self.assertIn("No numbers yet", page)
        self.assertIn("data:image/", page)

    def test_a_picture_never_shown_has_no_rate(self):
        self.fill(NAMES[:2], TODAY - 9 * DAY, TODAY - 4 * DAY, 500, 0.05)
        self.run_tool("save")
        line = self.row(self.text(), NAMES[4])
        self.assertIn("not shown yet", line)
        self.assertNotIn("%", line)

    def test_900_views_is_too_few_to_say(self):
        self.fill(NAMES[:2], TODAY - 6 * DAY, TODAY - 4 * DAY, 1000, 0.05)
        self.fake.put(NAMES[2], TODAY - 5 * DAY, 900, 90)
        self.run_tool("save")
        text = self.text()
        line = self.row(text, NAMES[2])
        self.assertIn("shown 900", line)
        self.assertIn("too few views to say", line)
        self.assertIn("not known yet", line)
        self.assertLess(text.index(NAMES[0]), text.index(NAMES[2]), "ten percent on 900 views is not ranked first")

    def test_clearly_better_needs_more_than_a_lead(self):
        rate = dict(zip(NAMES[:3], (0.052, 0.05, 0.02)))
        self.fill(NAMES[:3], TODAY - 9 * DAY, TODAY - 4 * DAY, 500, rate)
        self.run_tool("save")
        text = self.text()
        self.assertIn("ahead, but could be luck", self.row(text, NAMES[0]))
        self.assertIn("behind, could be luck", self.row(text, NAMES[1]))
        self.assertIn("swap out", self.row(text, NAMES[2]))
        self.fill(NAMES[:1], TODAY - 9 * DAY, TODAY - 4 * DAY, 500, 0.09)
        self.run_tool("save", day=TODAY + DAY)
        line = self.row(self.text(TODAY + DAY), NAMES[0])
        self.assertIn("clearly better", line)
        self.assertRegex(line, r"keep")

    def test_the_newest_two_days_are_saved_but_not_counted(self):
        self.fill(NAMES[:1], TODAY - 4 * DAY, TODAY - DAY, 500, 0.05)
        self.run_tool("save")
        self.assertRegex(self.row(self.text(), NAMES[0]), r"shown 1000 ")

    def test_ads_are_apart_from_home_and_a_click_is_not_called_a_play(self):
        self.fill(NAMES[:2], TODAY - 9 * DAY, TODAY - 4 * DAY, 500, 0.05)
        self.fake.campaigns = {"c1": [("ad1", asset(NAMES[0])), ("ad2", "5551"), ("ad3", "5552")]}
        self.fake.creative_names = {"5551": "thumb_02"}
        self.fake.ads = {ad: {TODAY - 5 * DAY: (4000, 80, 1.25)} for ad in ("ad1", "ad2", "ad3")}
        self.run_tool("save")
        text = self.text()
        self.assertIn("clicked 80", self.row(text, NAMES[0], "ADS"))
        self.assertIn("clicked 80", self.row(text, NAMES[1], "ADS"))
        self.assertNotIn("played", self.row(text, NAMES[0], "ADS"))
        self.assertIn("5552", text)
        self.run_tool("name", "5552", NAMES[2])
        self.assertIn("clicked 80", self.row(self.text(), NAMES[2], "ADS"))

    def test_a_picture_is_called_by_its_label_and_a_tiny_gap_is_no_hint(self):
        self.traits["pictures"][NAMES[0]]["label"] = "Night poster"
        (self.dir / "listing.art.json").write_text(json.dumps(self.traits))
        rate = {name: (0.051 if i % 2 == 0 else 0.05) for i, name in enumerate(NAMES[:5])}
        self.fill(NAMES[:5], TODAY - 9 * DAY, TODAY - 4 * DAY, 2000, rate)
        self.run_tool("save")
        text = self.text()
        self.assertIn("Night poster", text)
        self.assertIn("No hint yet", text)

    def test_hints_need_two_pictures_and_enough_views_on_both_sides(self):
        rate = {name: (0.06 if i % 2 == 0 else 0.03) for i, name in enumerate(NAMES[:5])}
        self.fill(NAMES[:5], TODAY - 9 * DAY, TODAY - 4 * DAY, 500, rate)
        self.run_tool("save")
        text = self.text()
        self.assertIn("a big number: 6.0%, without: 3.0%", text)
        self.assertIn("hint, not proof", text)
        self.assertNotIn("main colour blue", text)  # every picture is blue: nothing on the other side
        self.fake.home = {}
        self.state().unlink()
        self.fill(NAMES[:2], TODAY - 9 * DAY, TODAY - 4 * DAY, 500, 0.05)
        self.run_tool("save")
        self.assertIn("No hint yet", self.text())


class Rounds(StandIn):
    def test_ten_pictures_over_two_rounds_and_a_third(self):
        start = TODAY - 20 * DAY
        first = [*YARD, *NAMES[2:5]]
        self.fill(first, start, start + 2 * DAY, 300, 0.05)
        self.run_tool("save", day=start + 3 * DAY)
        said = self.run_tool("rounds", day=start + 3 * DAY)
        self.assertIn("round 1", said)
        self.assertIn("not ready", said)
        self.assertIn("900 of 1000", said)
        self.run_tool("turn", "--yes", day=start + 3 * DAY, code=1)
        self.assertEqual(self.fake.writes, [])
        self.fill(first, start + 3 * DAY, start + 6 * DAY, 300, 0.05)
        self.run_tool("save", day=start + 7 * DAY)
        said = self.run_tool("rounds", day=start + 7 * DAY)
        self.assertIn("is ready to turn", said)
        for name in [*YARD, *NAMES[5:8]]:
            self.assertIn(name, said)
        self.run_tool("turn", day=start + 7 * DAY, code=2)
        self.assertEqual(self.fake.writes, [])
        self.fake.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": f"h{i}"} for i in range(1, 6)]}
        self.run_tool("turn", "--yes", day=start + 7 * DAY)
        self.assertEqual([t["homepageThumbnailId"] for t in self.fake.config["thumbnails"]],
                         ["h1", "h2", "h6", "h7", "h8"])
        # the second week is a better week for everybody: the yardsticks show it
        second = [*YARD, *NAMES[5:8]]
        rate = dict.fromkeys(second, 0.10) | {NAMES[5]: 0.12}
        self.fill(second, start + 7 * DAY, start + 13 * DAY, 800, rate)
        self.run_tool("save", day=start + 16 * DAY)
        said = self.run_tool("rounds", day=start + 16 * DAY)
        self.assertIn("round 2", said)
        for name in [*YARD, *NAMES[8:]]:
            self.assertIn(name, said)
        text = self.text(start + 16 * DAY)
        home = text.split("== HOME")[1].split("\n== ")[0]
        self.assertLess(home.index(NAMES[5]), home.index(NAMES[2]), "best first")
        self.assertIn("+20% against the yardsticks", self.row(text, NAMES[5]))
        self.assertIn("+0% against the yardsticks", self.row(text, NAMES[2]))
        self.assertIn("+0% against the yardsticks", self.row(text, NAMES[6]))
        # its lead over pictures of the other week rests on fewer plays, so it is not called clear
        self.assertIn("ahead, but could be luck", self.row(text, NAMES[5]))

    def test_seven_days_turn_a_round_that_never_got_1000_views(self):
        self.fill([*YARD, *NAMES[2:5]], TODAY - 7 * DAY, TODAY - DAY, 20, 0.05)
        self.run_tool("save")
        said = self.run_tool("rounds")
        self.assertIn("140 of 1000", said)
        self.assertIn("is ready to turn", said)

    def test_pictures_not_yet_shown_leave_the_round_not_started(self):
        said = self.run_tool("rounds")
        self.assertIn("not started", said)
        self.run_tool("turn", "--yes", code=1)

    def test_a_round_turned_elsewhere_is_read_from_roblox(self):
        self.fake.config = {"id": "cfg", "thumbnails": [{"homepageThumbnailId": f"h{i}"} for i in (1, 2, 6, 7, 8)]}
        self.fill([*YARD, *NAMES[5:8]], TODAY - 3 * DAY, TODAY - DAY, 100, 0.05)
        self.run_tool("save")
        self.assertIn("round 2", self.run_tool("rounds"))


class Traits(StandIn):
    def test_a_missing_traits_file_is_said_in_one_line(self):
        (self.dir / "listing.art.json").unlink()
        said = self.run_tool("report", code=1)
        self.assertIn("listing.art.json", said)
        self.assertNotRegex(said, re.compile("Traceback"))


if __name__ == "__main__":
    unittest.main()
