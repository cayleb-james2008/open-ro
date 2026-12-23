"""The numbers part of the pretend Roblox ads service: what each ad did on each day, what it really cost, and what ad credit
costs in Robux.

`late` is how long a day's numbers stay hidden after the day has ended. `really_spent` knows about them at once.
"""

from __future__ import annotations

import datetime as dt
import math

from test_ads_door import No, Service

SERIES = 10  # lines Roblox gives at most when the numbers are split by ad
SPOT = {"SponsoredAdsImpressions": 0, "SponsoredAdsClicks": 1, "SponsoredAdsSpendUsd": 2}


class Numbers(Service):
    def __init__(self):
        super().__init__()
        self.results, self.odd, self.late, self.slow, self.jobs, self.robux = {}, {}, dt.timedelta(), False, {}, 1_000_000

    def result(self, campaign: str, ad: int, day: int, views: int, clicks: int, usd: float) -> None:
        """What one ad did on one day, counted from the day the campaign was made."""
        made = dt.datetime.fromisoformat(self.campaigns[campaign]["createTime"].replace("Z", "+00:00"))
        self.put(campaign, ad, f"{made + dt.timedelta(days=day):%Y-%m-%d}", views, clicks, usd)

    def put(self, campaign: str, ad: int, day: str, views: int, clicks: int, usd: float) -> None:
        self.results.setdefault(campaign, {})[(self.ads[campaign][ad]["id"], day)] = (views, clicks, usd)

    def really_spent(self, campaign: str = "") -> int:
        """In cents, for one campaign or for all of them."""
        return round(100 * sum(numbers[2] for one, days in self.results.items() if campaign in ("", one)
                               for numbers in days.values()))

    def spend_a_bit(self, cents: int) -> None:
        """Everything that is shown right now costs something today. A service never takes more than the budget."""
        for number in self.campaigns:
            cents_now = min(cents, self.budget(number) - self.really_spent(number))
            if self.costs(number) and cents_now > 0:
                day = f"{self.now():%Y-%m-%d}"
                before = self.results.get(number, {}).get((self.ads[number][0]["id"], day), (0, 0, 0))
                self.put(number, 0, day, before[0] + 100, before[1] + 2, before[2] + cents_now / 100)

    def goes_over(self, times: float) -> None:
        """The service takes more than its own budget, which it promises not to do."""
        for days in self.results.values():
            days.update({spot: (views, clicks, usd * times) for spot, (views, clicks, usd) in days.items()})

    def price(self, one, number):
        """What ad credit would cost in Robux. Like the real one it answers with both amounts, also when they have too few."""
        body = one["body"]
        if set(body) != {"adCreditAmountMicros"} or not str(body["adCreditAmountMicros"]).isdigit():
            raise No(400, {"errors": [{"code": "INVALID_ARGUMENT", "message": "Bad amount."}]})
        robux = math.ceil(int(body["adCreditAmountMicros"]) / 1_000_000 * 300)
        few = {"reason": {"code": "X", "message": "You need more Robux.", "remediation": "Choose a smaller amount."}}
        return 200, {"adCreditAmountMicros": body["adCreditAmountMicros"], "robuxAmount": self.odd.get("robuxAmount", str(robux)),
                     "valid": robux <= self.robux, **({} if robux <= self.robux else few)}

    def metrics(self, one, game):
        body, want = one["body"], one["body"].get("filter") or []
        spot = SPOT.get(body["metric"])
        fine = len(want) == 1 and want[0]["dimension"] == "CampaignId" and want[0]["operation"] == "In"
        if spot is None or game not in (self.game, self.second_game) or not fine:
            raise No(400, {"done": True, "error": {"code": 2001, "message": "Bad question."}})
        lines: dict = {}
        for campaign in want[0]["values"]:
            for (ad, day), numbers in self.results.get(campaign, {}).items():
                ended = dt.datetime.fromisoformat(day + "T00:00:00+00:00") + dt.timedelta(days=1)
                if body["startTime"][:10] <= day < body["endTime"][:10] and (not self.late or ended + self.late <= self.now()):
                    line = lines.setdefault(ad if body.get("breakdown") else "", {})
                    line[day] = line.get(day, 0) + numbers[spot]
        ranked = sorted(lines.items(), key=lambda line: -sum(line[1].values()))[:SERIES]
        answer = {"done": True, "response": {"values": [
            {"breakdowns": [{"dimension": "AdId", "value": ad}] if ad else [],
             "dataPoints": [{"time": f"{day}T00:00:00Z", "value": self.odd.get(body["metric"], value)}
                            for day, value in sorted(days.items())]} for ad, days in ranked]}}
        if not self.slow:
            return 200, answer
        name = f"job{self.new_number()}"
        self.jobs[name] = [2, answer]
        return 202, {"path": f"v1/universes/{game}/operations/metrics/{name}", "done": False}

    def progress(self, one, game, name):
        self.jobs[name][0] -= 1
        return 200, self.jobs[name][1] if self.jobs[name][0] <= 0 else {"path": one["path"], "done": False}
