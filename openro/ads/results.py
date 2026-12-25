"""What one campaign did so far, in Roblox's own numbers."""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from decimal import Decimal

from . import book, money, roblox, web


@dataclass
class Seen:
    spent: int  # cents, rounded up
    days: dict  # {ad: {"2026-12-22": {"views": 1, "clicks": 1, "plays": 0}}}
    empty: bool  # Roblox says nothing about the cost, which is not the same as zero

    def count(self, what: str) -> int:
        return sum(day.get(what, 0) for ad in self.days.values() for day in ad.values())


def read(row: dict) -> Seen:
    """The cost comes as one line for the whole campaign, because Roblox may leave out ads from a long list of them."""
    first = book.when(row["sent"]).date()
    last = min(book.now(), book.when(row["ended"]) if row.get("ended") else book.now()).date() + dt.timedelta(days=1)
    cost = _ask(row, "SponsoredAdsSpendUsd", first, last)
    views, clicks = (_ask(row, metric, first, last, ["AdId"]) for metric in ("SponsoredAdsImpressions", "SponsoredAdsClicks"))
    try:
        plays = _ask(row, "SponsoredAdsPlays", first, last, ["AdId"])
    except (web.Refused, money.Odd):
        plays = []
    days: dict = {}
    for what, values in (("views", views), ("clicks", clicks), ("plays", plays)):
        for line in values:
            ad = next((str(one.get("value")) for one in line.get("breakdowns") or [] if one.get("dimension") == "AdId"), "")
            for day, value in _points(line, whole=True):
                row_day = days.setdefault(ad, {}).setdefault(day, {"views": 0, "clicks": 0, "plays": 0})
                row_day[what] += int(value)
    spent = [value for line in cost for _, value in _points(line)]
    return Seen(money.cents(sum(spent, Decimal(0))), days, empty=not spent)


def _ask(row: dict, metric: str, first: dt.date, last: dt.date, split: list | None = None) -> list[dict]:
    body = {"metric": metric, "granularity": "OneDay", "startTime": f"{first}T00:00:00Z", "endTime": f"{last}T00:00:00Z",
            "filter": [{"dimension": "CampaignId", "values": [row["id"]], "operation": "In"}],
            **({"breakdown": split} if split else {})}
    answer = roblox.call("numbers", {"game": row["universe"]}, body=body)
    for turn in range(15):
        if answer.get("done", True):
            break
        web.sleep(min(5, 1 + turn))
        answer = roblox.call("numbers progress", {"game": row["universe"], "job": str(answer.get("path")).rsplit("/", 1)[-1]})
    response = answer.get("response")
    values = response.get("values") or [] if isinstance(response, dict) else None
    if answer.get("error") or not answer.get("done", True) or not isinstance(values, list):
        raise web.Refused("Roblox could not work out the numbers.")
    return values


def _points(line: dict, whole: bool = False) -> list[tuple]:
    """(day, value) pairs. One odd value and nothing from this answer is used."""
    out = []
    for point in line.get("dataPoints") or []:
        value, day = point.get("value"), str(point.get("time"))[:10]
        fine = type(value) in (int, float) and math.isfinite(value) and 0 <= value < 1e12 and (not whole or value == int(value))
        try:
            dt.date.fromisoformat(day)
        except ValueError:
            fine = False
        if not fine:
            raise money.Odd(f"Roblox gave a number that cannot be right: {str(value)[:30]}")
        out.append((day, Decimal(str(value))))
    return out
