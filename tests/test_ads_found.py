"""What a second reviewer found: things changed on Roblox's page, another computer, a full disk, lost or damaged lists."""

from __future__ import annotations

import datetime as dt
import json
import shutil
import unittest
from unittest import mock

from test_ads_case import KEY, SLUG, Case  # first: it makes openro importable

from openro import files, limits, store
from openro.ads import book, campaign, money, results, roblox

SIZE = "--budget 20 --days 3"


class Found(Case):
    def tearDown(self):  # things are done by hand here that no plan covers, so each test says what must be true
        self.assertNotIn(KEY, self.printed)

    def on(self) -> list[str]:
        return [row["status"] for row in self.world.campaigns.values() if row["status"] == "ACTIVE"
                and not {"COMPLETED"} & set(self.world.show(row["id"]).get("deliveryStatusReasons") or [])]

    def kite(self) -> None:
        store.save_game("kite-hill", {"name": "Kite Hill", "slug": "kite-hill", "universeId": 888})

    def yes_anew(self, dollars: int) -> None:
        with limits.spending_file().open("a", encoding="utf-8") as file:
            file.write("twenty dollars\n")
        limits.take_back()
        if dollars:
            self.allow(dollars)

    def budget(self, dollars: int) -> None:
        self.world.only_first()["budget"] = {"type": "LIFETIME", "amountMicros": str(dollars * 1_000_000)}

    def longer(self, days: int) -> None:
        row = self.world.only_first()
        end = self.world.now() + dt.timedelta(days=days)
        row["schedule"] = {**row["schedule"], "endTime": f"{end:%Y-%m-%dT%H:%M:%SZ}"}

    # ------------------------------------------------ a budget raised on Roblox's page
    def test_what_it_cost_beyond_its_budget_counts_before_a_new_one(self):
        self.kite()
        self.begin(f"--game {SLUG} {SIZE}")
        self.budget(400)
        self.later(hours=2)
        self.world.spend_a_bit(6000)
        self.later(hours=20)
        self.do("check")
        said = self.begin("--game kite-hill --budget 30 --days 3", 1)
        self.assertIn("is left", said)
        self.assertEqual(len(self.world.campaigns), 1)

    def test_a_raised_budget_that_cannot_be_paused_is_named(self):
        self.begin(SIZE)
        self.budget(400)
        self.world.trouble("PATCH", 500, 8)
        said = self.do("check", 1)
        self.assertIn("$400.00", said)
        self.assertNotIn("never cost more than $20.00", said)

    # ------------------------------------------------ an ended one that gets more days
    def ended_and_counted(self) -> None:
        self.begin("--budget 50 --days 3")
        self.later(hours=1)
        self.world.spend_a_bit(1000)
        self.later(days=4)
        self.do("check")
        self.later(days=4)
        self.assertIn("$40.00 is free again", self.do("check"))

    def test_more_days_after_the_end_is_ended_again_and_counted(self):
        for verb in ("check", "pause", "stop"):
            with self.subTest(verb):
                self.ended_and_counted()
                self.longer(10)
                said = self.do(verb)
                self.assertNotIn("No ads of ours run now", said)
                self.assertEqual(self.world.only["status"], "CANCELLED")
                self.assertEqual(limits.spent("usd"), 50.0)
                self.anew()

    def test_more_days_that_ran_out_before_anybody_looked_are_counted(self):
        self.ended_and_counted()
        self.longer(3)
        for _ in range(3):
            self.world.spend_a_bit(1000)
            self.later(days=1)
        self.later(days=5)
        self.do("check")
        self.assertEqual(limits.spent("usd"), 40.0)

    def test_more_days_before_its_numbers_were_final(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                self.begin("--budget 50 --days 3")
                self.later(hours=1)
                self.world.spend_a_bit(1000)
                self.later(days=4)
                self.do("check")
                self.longer(3)
                for _ in range(1 if stop else 3):
                    self.world.spend_a_bit(3000 if stop else 1000)
                    self.later(days=1)
                if stop:
                    self.do("stop")
                self.later(days=5)
                self.do("check")
                self.assertGreaterEqual(money.cents(limits.spent("usd")), self.world.really_spent())
                self.anew()

    def test_nothing_new_starts_beside_one_that_runs_again(self):
        self.ended_and_counted()
        self.longer(10)
        said = self.begin("--budget 40 --days 3", 1)
        self.assertIn("./ro ads stop", said)
        self.assertEqual(len(self.world.campaigns), 1)

    # ------------------------------------------------ lost lists, other computers
    def test_an_unknown_ad_for_another_game_stops_a_new_start(self):
        self.kite()
        self.begin(f"--game {SLUG} --budget 50 --days 3")
        for name in ("ads.json", "spending.jsonl"):
            (store.private_home() / name).unlink()
        said = self.begin("--game kite-hill --budget 50 --days 3", 1)
        self.assertIn("./ro ads stop", said)
        self.assertEqual(len(self.world.campaigns), 1)

    def test_pause_and_check_see_the_whole_ads_account(self):
        for verb in ("pause", "check"):
            with self.subTest(verb):
                self.begin(SIZE)
                shutil.rmtree(store.games_home())
                (store.private_home() / "ads.json").unlink()
                store.save_person({"age": "18+", "adult": True})
                self.kite()
                self.assertNotIn("No ads of ours", self.do(verb))
                self.assertEqual(self.on(), [])
                self.anew()

    def test_a_renamed_folder_never_gets_a_second_ad(self):
        self.begin(SIZE)
        shutil.move(str(store.game_dir(SLUG)), str(store.game_dir("lemonade")))
        said = self.begin(f"--game lemonade {SIZE}", 1)
        self.assertIn(f"./ro ads stop --game {SLUG}", said)
        self.assertEqual(len(self.world.campaigns), 1)

    # ------------------------------------------------ a disk, a file, an odd answer
    def two_games(self) -> None:
        self.kite()
        self.begin(f"--game {SLUG} --budget 10 --days 2")
        self.begin("--game kite-hill --budget 10 --days 2")

    def test_a_full_disk_never_keeps_an_ad_running(self):
        for verb, wanted in (("pause", "PAUSED"), ("stop", "CANCELLED")):
            with self.subTest(verb):
                self.two_games()
                with mock.patch.object(files.tempfile, "mkstemp", side_effect=OSError(28, "No space left on device")):
                    self.try_to(verb)
                self.assertEqual([one["status"] for one in self.world.campaigns.values()], [wanted] * 2)
                self.anew()

    def test_a_list_that_cannot_be_opened(self):
        for verb, wanted in (("pause", "PAUSED"), ("stop", "CANCELLED")):
            with self.subTest(verb):
                self.begin(SIZE)
                book._file().unlink()
                book._file().mkdir()
                self.try_to(verb)
                self.assertEqual(self.world.only["status"], wanted)
                self.anew()

    def test_a_damaged_list_and_a_game_that_is_named(self):
        for verb, wanted in (("pause", "PAUSED"), ("stop", "CANCELLED")):
            with self.subTest(verb):
                self.begin(SIZE)
                store.write_text(book._file(), "{")
                self.try_to(f"{verb} --game {SLUG}")
                self.assertEqual(self.world.only["status"], wanted)
                self.anew()

    def test_an_odd_reason_for_a_refused_picture(self):
        for issues in (["CLICK_BAIT"], "CLICK_BAIT", {"message": "x"}):
            with self.subTest(issues=issues):
                self.begin(SIZE)
                self.world.ads[self.world.only_first()["id"]][0].update(reviewStatus="REJECTED", reviewIssues=issues)
                self.assertIn("Roblox refused picture 11", self.do("check"))
                self.anew()

    def test_a_surprise_right_after_it_was_made_pauses_it(self):
        self.do(f"plan {SIZE}")
        with mock.patch.object(campaign, "_live", side_effect=AttributeError("odd")):
            got, said = self.try_to(f"start {SIZE}")
        self.assertEqual((got, self.world.only["status"]), (1, "PAUSED"), said)
        self.assertIn("nobody thought of", said)

    # what is said
    def test_no_cost_yet_is_not_zero(self):
        self.begin(SIZE)
        self.later(hours=1)
        self.world.spend_a_bit(1000)
        self.later(days=1)
        real = results._ask

        with mock.patch.object(results, "_ask", lambda row, metric, *rest: [] if metric.endswith("Usd") else real(row, metric, *rest)):
            said = self.do("check")
        self.assertNotIn("$0.00 of", said)
        self.assertIn("has not said yet what it cost", said)

    def test_stop_never_claims_money_is_set_aside_when_none_is(self):
        self.begin(SIZE)
        for name in ("ads.json", "spending.jsonl"):
            (store.private_home() / name).unlink()
        self.world.trouble("PATCH", 500, 8)
        said = self.do("stop", 1)
        self.assertNotIn("set aside for it", said)
        self.assertNotIn("all ads", said)

    def test_stop_says_only_what_it_could_find(self):
        self.begin(SIZE)
        self.assertIn("all the ads of mine that I could find are stopped", self.do("stop"))

    def test_the_plan_never_says_nothing_runs_about_another_game(self):
        self.two_games()
        self.do("stop")
        self.anew()
        self.begin(SIZE)
        self.kite()
        self.world.change_new = {"budget": {"type": "DAILY", "amountMicros": "20000000"}}
        self.assertNotIn("Nothing runs now", self.begin("--game kite-hill --budget 20 --days 3", 1))

    def test_the_key_never_comes_back_in_a_link(self):
        answer = {"errors": [{"message": "No", "actionUrl": f"https://create.roblox.com/dashboard/credentials?key={KEY}"}]}
        real = roblox.web.ask
        for part, status in (("campaign-options", 400), (":validate", 200)):
            body = json.dumps(answer if status == 400 else {"valid": False, **answer}).encode()

            def ask(method, address, *rest, part=part, status=status, body=body):
                return (status, body, False) if part in address else real(method, address, *rest)
            with self.subTest(part), mock.patch.object(roblox.web, "ask", ask):
                self.assertIn('"No', self.try_to(f"plan {SIZE}")[1])

    # ------------------------------------------------ a new list of spending
    def test_what_ended_before_a_new_list_is_never_taken_from_the_new_yes(self):
        for hour in (10, 20):
            with self.subTest(hour=hour):
                now = self.world.now().astimezone()
                self.later(seconds=(now.replace(hour=hour) - now).total_seconds() % 86400)
                self.begin("--budget 40 --days 3")
                self.later(hours=1)
                self.world.spend_a_bit(1500)
                self.later(hours=1)
                self.do("stop")
                self.later(minutes=5)
                self.yes_anew(10)
                self.later(days=4)
                said = self.do("check")
                self.assertNotIn("more than you allowed", said)
                self.assertNotIn("free again", said)
                self.begin("--budget 10 --days 2")
                self.anew()

    def test_what_ran_after_a_new_list_stays_counted(self):
        self.yes_anew(50)
        self.later(minutes=5)
        self.begin("--budget 30 --days 3")
        self.later(hours=1)
        self.world.spend_a_bit(2500)
        self.later(minutes=5)
        self.do("stop")
        self.later(days=4)
        self.do("check")
        limits.spending_file().unlink()
        self.begin("--budget 30 --days 3", 1)
        self.assertEqual(limits.spent("usd"), 25.0)

    def test_the_plan_asks_for_enough_after_a_new_list(self):
        for before in ((), ("pause",), ("stop",)):
            with self.subTest(before):
                self.kite()
                self.begin(f"--game {SLUG} {SIZE}")
                self.later(hours=2)
                for line in before:
                    self.do(line)
                self.yes_anew(0)
                said = self.do(f"plan --game kite-hill {SIZE}")
                self.assertIn("--usd 40.00", said)
                self.allow(40)
                self.do(f"start --game kite-hill {SIZE}")
                self.anew()


if __name__ == "__main__":
    unittest.main()
