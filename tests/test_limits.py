"""The money rule: nothing past what a grown-up allowed on their own page, whatever happens to the files."""

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import Case  # noqa: E402

from openro import allow, limits, page, store  # noqa: E402

AGO = (dt.date.today() - dt.timedelta(days=20)).isoformat()


class Money(Case):
    def allow(self, total=35):
        store.save_person({"adult": True})
        limits.allow("usd", total)

    def refused(self, kind="usd", amount=1.0):
        with self.assertRaises(store.Stop) as told:
            limits.reserve(kind, amount, "ads")
        return str(told.exception)

    def test_nothing_may_be_spent_before_a_yes(self):
        self.refused()
        store.save_person({"adult": True})
        self.refused()
        limits.allow("usd", 35)
        store.save_person({})  # the tick is gone, so the limit alone pays for nothing
        self.assertIn("18 or older", self.refused())

    def test_the_total_holds(self):
        self.allow()
        limits.reserve("usd", 20, "first")
        self.refused(amount=15.01)
        limits.reserve("usd", 15, "third")
        self.assertEqual(limits.left("usd"), 0)
        limits.give_back("usd", 5, "ended early")
        self.assertEqual(limits.left("usd"), 5)

    def test_odd_amounts_are_refused(self):
        self.allow()
        for amount in (0, -5, float("nan"), float("inf"), "10", None, True):
            with self.subTest(amount=amount):
                self.refused(amount=amount)
        with self.assertRaises(store.Stop):
            limits.give_back("usd", 1, "never reserved")

    def test_tiny_amounts_count_too(self):
        self.allow()
        for _ in range(4):
            limits.reserve("usd", 0.0049, "a tiny one")
        self.assertEqual(limits.spent("usd"), 0.04)
        limits.give_back("usd", 0.0149, "ended early")
        self.assertEqual(limits.spent("usd"), 0.03)

    def test_a_yes_runs_out(self):
        self.allow()
        limits.allow("usd", 35, "2020-01-01")
        self.assertEqual(limits.left("usd"), 0)
        self.assertIn("their yes ended on 2020-01-01", self.refused())

    def test_many_runs_at_once_never_pass_the_total(self):
        self.allow(35)
        # Each looks at the list slowly, so without a lock all of them would see the same rest.
        code = ("import time\nreal = limits.left\nlimits.left = lambda kind: (real(kind), time.sleep(0.03))[0]\n"
                "for _ in range(3):\n    try: limits.reserve('usd', 10, 'one of many'); print('got ten')\n    except store.Stop: pass")
        runs = [self.other(code) for _ in range(6)]
        self.assertEqual("".join(run.communicate()[0] for run in runs), "got ten\n" * 3)
        self.assertEqual(limits.spent("usd"), 30)

    def test_it_says_in_plain_words_where_the_money_stands(self):
        self.assertEqual(limits.summary(), "nothing may be spent yet")
        self.allow(35)
        limits.allow("usd", 35, "2999-01-31")
        limits.reserve("usd", 20, "first")
        self.assertEqual(limits.summary(), "$20.00 used of $35.00, until 2999-01-31")
        limits.allow("usd", 35, "2020-01-01")
        self.assertIn("$35.00, but their yes ended on 2020-01-01", limits.summary())


class TwoKinds(Case):
    """Dollars and Robux each have their own yes, with its own last day."""

    def test_a_yes_to_ten_robux_does_not_wake_up_an_old_yes_to_dollars(self):
        store.write_json(store.private_home() / "limits.json", {"usd": 500, "until": AGO})
        self.open(allow.make_server("robux", 10, allow.last_day(None), "a Robux ad"))
        self.assertTrue(self.press(button="yes", adult=True)["ok"])
        self.assertEqual((limits.left("usd"), limits.left("robux")), (0, 10))
        with self.assertRaisesRegex(store.Stop, AGO):
            limits.reserve("usd", 1, "ads")
        self.assertIn(f"$500.00, but their yes ended on {AGO}; 0 Robux used of 10 Robux, until {allow.last_day(None)}", self.ro("allow"))

    def test_one_last_day_for_both_from_before_still_counts(self):
        store.save_person({"adult": True})
        store.write_json(store.private_home() / "limits.json", {"usd": 20, "robux": 300, "until": "2999-01-31"})
        self.assertEqual((limits.left("usd"), limits.left("robux")), (20, 300))
        limits.allow("usd", 20, "2999-06-30")  # the Robux keep the day they had
        self.assertEqual((str(limits.until("usd")), str(limits.until("robux"))), ("2999-06-30", "2999-01-31"))


class Damaged(Case):
    def setUp(self):
        super().setUp()
        store.save_person({"adult": True})
        limits.allow("usd", 35)

    def test_a_spend_that_cannot_be_read_stops_all_spending(self):
        limits.reserve("usd", 20, "first")
        good = limits.spending_file().read_text(encoding="utf-8")
        for row in ("20 dollars for ads", '{"kind": "usd", "amount": "abc"}', '{"kind": "usd", "amount": NaN}', '{"amount": 5}', "[5]"):
            with self.subTest(row):
                store.write_text(limits.spending_file(), good + row + "\n")
                with self.assertRaisesRegex(store.Stop, "Row 2 of .* is damaged"):
                    limits.reserve("usd", 5, "second")
                self.assertIn("nothing may be spent now", self.ro("me"))
                self.assertIn("allow --none", self.ro("allow", "--usd", 50, "--for", "ads"))
        self.assertIn("is now", self.ro("allow", "--none"))
        self.assertEqual(self.ro("allow").strip(), "nothing may be spent yet")
        self.assertTrue(list(store.private_home().glob("spending-damaged-*.jsonl")))
        limits.allow("usd", 5)
        limits.reserve("usd", 5, "with a new yes")

    def test_a_spend_cut_off_while_it_was_written_never_began(self):
        limits.reserve("usd", 20, "first")
        for tail in ('{"at": "2026-12-22T10:00:00+01:00", "kind": "usd", "am', '{"at": "2026-\0\0\0\0', "\0\0\0"):
            with self.subTest(tail):
                store.write_text(limits.spending_file(), limits.spending_file().read_text(encoding="utf-8") + tail)
                limits.reserve("usd", 5, "after it")
        self.assertEqual(limits.spent("usd"), 35)
        with self.assertRaises(store.Stop):
            limits.reserve("usd", 1, "one more")

    def test_a_text_with_an_odd_sign_in_it_is_one_spend(self):
        for sign in "\u2028\u0085\u2029\x0b\x0c\r\n":
            limits.reserve("usd", 5, f"ads for Lemon{sign}Island")
        self.assertEqual(limits.spent("usd"), 35)

    def test_odd_limits_allow_nothing(self):
        for text in ('{"usd": "abc"}', '{"usd": 5, "until": 7}', '{"usd": 5}', '{"usd": 1e400, "until": "2999-01-01"}',
                     '{"usd": NaN, "until": "2999-01-01"}', '{"usd": true, "until": "2999-01-01"}', "[]", '{"usd": 5,'):
            with self.subTest(text):
                store.write_text(store.private_home() / "limits.json", text)
                self.assertNotRegex(self.ro("allow"), "None|^$")
                self.assertEqual(self.code, 0)
                with self.assertRaises(store.Stop) as told:
                    limits.reserve("usd", 1, "ads")
                self.assertNotIn("None", str(told.exception))
        limits.allow("usd", 5)  # the next yes puts it right
        limits.reserve("usd", 5, "ads")


class Asking(Case):
    """`./ro allow`: the agent can only ask."""

    def test_only_a_ticked_yes_allows_money(self):
        self.open(allow.make_server("usd", 35, allow.last_day(None), "ads for <b>my game</b>"))
        self.assertIn("ads for &lt;b&gt;my game&lt;/b&gt;", self.ask()[1])
        self.assertFalse(self.press(button="yes", adult=False)["ok"])
        self.assertFalse(self.press(button="yes", adult="true")["ok"])
        self.assertEqual(limits.left("usd"), 0)
        self.assertTrue(self.press(button="yes", adult=True)["ok"])
        self.assertEqual(limits.left("usd"), 35)

    def test_no_means_no(self):
        self.open(allow.make_server("usd", 35, allow.last_day(None), "ads"))
        self.assertTrue(self.press(button="no", adult=True)["ok"])
        self.assertEqual(limits.left("usd"), 0)

    def test_the_command_only_opens_the_page(self):
        store.save_person({"adult": True})
        with mock.patch.object(page, "open_for_person") as opened:
            self.assertIn("Only you can answer it", self.ro("allow", "--usd", 35, "--for", "ads"))
        self.assertEqual(opened.call_args[0][0][:3], ["allow", "--usd", "35.0"])
        self.assertEqual((limits.allowed("usd"), self.ro("allow").strip()), (0, "nothing may be spent yet"))

    def test_a_yes_can_be_taken_back(self):
        store.save_person({"adult": True})
        for kind in limits.MONEY:
            limits.allow(kind, 35)
        self.ro("allow", "--none")
        self.assertEqual((limits.left("usd"), limits.left("robux")), (0, 0))

    def test_a_yes_for_longer_than_three_months_cannot_be_asked_for(self):
        with mock.patch.object(page, "open_for_person") as opened:
            for day in ("2999-01-01", "2020-01-01", "soon"):
                self.ro("allow", "--usd", 35, "--for", "ads", "--until", day)
                self.assertEqual(self.code, 1, day)
        opened.assert_not_called()


if __name__ == "__main__":
    unittest.main()