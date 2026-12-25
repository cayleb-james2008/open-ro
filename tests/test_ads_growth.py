"""Growth v4.1.0 ad features: --goal long-plays, conditional PREVIEW_VIDEO, and click-to-play bait check."""

from __future__ import annotations

import datetime as dt
import unittest

from test_ads_case import SLUG, Case  # first: it makes openro importable

from openro.ads import book, campaign, daily, results, rules


class LongPlaysGoal(Case):
    def setUp(self):
        super().setUp()
        orig_work_out = self.world.work_out

        def work_out_with_long_plays(one):
            code, body = orig_work_out(one)
            if one["path"].endswith("/campaign-options") and code == 200:
                body["objectiveOptions"].append(
                    {"objective": "LONG_PLAYS", "available": True, "supportsTargeting": True, "audienceTypes": []}
                )
            return code, body

        self.world.work_out = work_out_with_long_plays

    def test_plan_and_start_long_plays_goal(self):
        self.assertEqual(campaign.goal_code("plays"), "PLAYS")
        self.assertEqual(campaign.goal_code("long-plays"), "LONG_PLAYS")
        said = self.do("plan --budget 35 --days 7 --goal long-plays")
        self.assertIn('Roblox calls it "Long plays"', said)
        self.assertIn("--goal long-plays", said)
        self.assertEqual(book.last_plan(SLUG)["goal"], "LONG_PLAYS")

        self.do("start --budget 35 --days 7 --goal long-plays")
        self.assertEqual(self.world.only["objective"], "LONG_PLAYS")

    def test_start_rejects_goal_mismatch(self):
        self.do("plan --budget 35 --days 7 --goal plays")
        said = self.do("start --budget 35 --days 7 --goal long-plays", 1)
        self.assertIn("Not started", said)


class PreviewVideoCreative(Case):
    def test_attaches_approved_preview_video_when_available(self):
        self.world.library = [
            {"assetId": "9001", "creativeType": "PREVIEW_VIDEO", "moderationStatus": "REJECTED", "isArchived": False},
            {"assetId": "9002", "creativeType": "PREVIEW_VIDEO", "moderationStatus": "APPROVED", "isArchived": True},
            {"assetId": "9003", "creativeType": "PREVIEW_VIDEO", "moderationStatus": "APPROVED", "isArchived": False},
        ]
        said = self.do("plan --budget 35 --days 7")
        self.assertIn("PREVIEW_VIDEO asset 9003", said)
        self.do("start --budget 35 --days 7")
        self.assertEqual(self.world.only["video"], {"creativeType": "PREVIEW_VIDEO", "assetId": "9003"})

    def test_omits_video_when_none_approved(self):
        self.world.library = [
            {"assetId": "9001", "creativeType": "PREVIEW_VIDEO", "moderationStatus": "REJECTED", "isArchived": False},
        ]
        said = self.do("plan --budget 35 --days 7")
        self.assertNotIn("PREVIEW_VIDEO", said)
        self.do("start --budget 35 --days 7")
        self.assertNotIn("video", self.world.only)


class ClickToPlayCheck(Case):
    def test_rules_thresholds(self):
        self.assertIsNone(rules.click_to_play(0, 0))
        self.assertAlmostEqual(rules.click_to_play(100, 20), 0.20)
        self.assertTrue(rules.is_click_bait(100, 20))
        self.assertFalse(rules.is_click_bait(100, 25))
        self.assertFalse(rules.is_click_bait(10, 1))

    def test_daily_judge_warns_below_25_percent(self):
        now = dt.datetime(2026, 12, 25, tzinfo=dt.timezone.utc)
        row = {"started": "2026-12-20T00:00:00Z", "sent": "2026-12-20T00:00:00Z",
               "days": 7, "seen": 500, "total": 3500, "state": "running"}
        live = campaign.Live(id="c1", state="on")

        bait = results.Seen(500, {"ad1": {"2026-12-21": {"views": 5000, "clicks": 100, "plays": 20}}}, empty=False)
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            daily.judge(row, live, bait, now)
        out = buf.getvalue()
        self.assertIn("20 plays (20% click-to-play)", out)
        self.assertIn("WARNING: click-to-play is 20% (under 25%)", out)

        healthy = results.Seen(500, {"ad1": {"2026-12-21": {"views": 5000, "clicks": 100, "plays": 40}}}, empty=False)
        buf = io.StringIO()
        with redirect_stdout(buf):
            daily.judge(row, live, healthy, now)
        out = buf.getvalue()
        self.assertIn("40 plays (40% click-to-play)", out)
        self.assertNotIn("WARNING: click-to-play", out)


if __name__ == "__main__":
    unittest.main()
