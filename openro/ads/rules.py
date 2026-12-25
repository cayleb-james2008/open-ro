"""The daily rules, as plain functions: numbers in, decisions out. Nothing here talks to Roblox or touches money.

Judging too early is the usual way to waste an ad budget. So a day only counts once it ended 48 hours ago, an ad is only
switched off when it is clearly worse, two always stay on, and nothing here ever asks for more money.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import NamedTuple

WAIT_HOURS = 48  # until the numbers of a day do not change any more
FIRST_DAYS = 3  # full days before anything is judged, so the first ad can go on day 4
KEEP = 2  # ads that always stay on
MIN_VIEWS = 2000  # for an ad to be judged at all
MIN_BEST_CLICKS = 100  # for the best ad to be something to compare with
MIN_EXPECTED_CLICKS = 60  # what the weaker ad would have had at the best one's rate
WORSE = 1.5  # the best one's click rate has to be this many times higher
SURE = 2.58  # and the gap this many times the noise: about one mistake in a hundred
USUAL_DAYS = 7
A_DAY = dt.timedelta(hours=20)  # a little less, so a daily round may start earlier than yesterday
BAIT_MIN_PLAY_RATE = 0.25  # below 25% click-to-play flags likely high-CTR bait or a store-page mismatch
BAIT_MIN_CLICKS = 20  # avoid flagging noisy early click counts


class Step(NamedTuple):
    do: str  # "stop all", "pause ad" or "wait"
    why: str  # a plain sentence, always
    ad: str = ""


def settled(days: dict, now: dt.datetime) -> tuple[int, int]:
    """(views, clicks) of the full days that ended at least 48 hours ago. `days` is {"2026-12-22": {"views": 1, ...}}."""
    last = (now.astimezone(dt.timezone.utc) - dt.timedelta(hours=WAIT_HOURS)).date()
    counted = [row for day, row in days.items() if dt.date.fromisoformat(day) < last]
    return sum(row["views"] for row in counted), sum(row["clicks"] for row in counted)


def rate(row: tuple) -> float:
    return row[2] / row[1]


def _gap(row: tuple, best: tuple) -> float:
    """How far the two click rates are apart, measured in noise."""
    together = min(1.0, (row[2] + best[2]) / (row[1] + best[1]))
    noise = math.sqrt(together * (1 - together) * (1 / row[1] + 1 / best[1]))
    return (rate(best) - rate(row)) / noise if noise > 0 else 0.0


def clear_loser(rows: list[tuple]) -> tuple | None:
    """(the worst, the best) when one ad is clearly behind. Rows are (ad, views, clicks)."""
    seen = [row for row in rows if row[1] > 0]
    best = max(seen, key=rate, default=None)
    if not best or best[1] < MIN_VIEWS or best[2] < MIN_BEST_CLICKS:
        return None
    behind = [row for row in seen if row[1] >= MIN_VIEWS and row[1] * rate(best) >= MIN_EXPECTED_CLICKS
              and rate(row) * WORSE < rate(best) and _gap(row, best) >= SURE]
    return (min(behind, key=rate), best) if behind else None


def decide(total: int, spent: int | None, started: dt.datetime, now: dt.datetime, ads: list[dict],
           just_cut: bool = False, learning: bool = False) -> Step:
    """What to do with one campaign today. `spent` is None when the numbers cannot be read.

    Each ad is {"id": ..., "what": what a person calls it, "on": bool, "days": see settled()}.
    """
    if spent is None:
        return Step("stop all", "What the ads cost cannot be read right now, so nothing runs until it can.")
    if spent >= total:
        return Step("stop all", "The whole budget is used.")
    if now - started < dt.timedelta(days=FIRST_DAYS):
        return Step("wait", "It has not run for 3 full days yet, and numbers that young say little.")
    if learning:
        return Step("wait", "Roblox is still finding out who to show it to, so nothing is judged today.")
    if just_cut:
        return Step("wait", "One ad was already switched off within the last day. One a day is the most.")
    running = [ad for ad in ads if ad["on"]]
    if len(running) <= KEEP:
        return Step("wait", f"{len(running)} ads are on. At least {KEEP} always stay, so there is something to compare.")
    found = clear_loser([(ad["id"], *settled(ad["days"], now)) for ad in running])
    if not found:
        return Step("wait", "No ad is clearly worse than the best one yet, so all of them stay on.")
    worst, best = found
    names = {ad["id"]: ad["what"] for ad in running}
    bad = names[worst[0]]
    return Step("pause ad", f"{bad[0].upper()}{bad[1:]} was clicked by {rate(worst):.1%} of the people who saw it, and "
                f"{names[best[0]]} by {rate(best):.1%}. That gap is too big to be luck.", worst[0])


def size(least: int, daily: int, left: int, room: int, budget: int | None = None,
         days: int | None = None) -> tuple[int, int]:
    """(total in cents, days) of a campaign.

    `least` is the smallest amount a day that Roblox takes, `daily` what it suggests, `left` what is still allowed and
    `room` how many days fit before the yes ends. What the person asked for wins. Otherwise it is a usual test. When less
    is left it takes the smallest amount a day, for as many days as that pays for, but never so few that they teach
    nothing: then the person has to allow more. It never aims for all that is left: a limit is not a wish.
    A size that cannot work comes back as (0, the days it was for).
    """
    if least <= 0 or room < 1 or (days is not None and not 1 <= days <= room):
        return 0, days or 0
    if budget is not None:
        fits = min(budget // least, room)
        days = days or min(USUAL_DAYS, fits)
        return (budget, days) if 1 <= days <= fits else (0, days)
    length = days or min(USUAL_DAYS, room)
    total = max(least, daily) * length
    if least * (days or min(FIRST_DAYS, room)) <= left < total:
        length = min(length, left // least)
        total = least * length
    return total, length


def click_to_play(clicks: int, plays: int) -> float | None:
    """Share of clicks that turned into plays (0.0 to 1.0+), or None when there are no clicks."""
    return plays / clicks if clicks > 0 else None


def is_click_bait(clicks: int, plays: int) -> bool:
    """True when enough clicks arrived and fewer than 25% converted into plays."""
    ratio = click_to_play(clicks, plays)
    return ratio is not None and clicks >= BAIT_MIN_CLICKS and ratio < BAIT_MIN_PLAY_RATE


def liked(seen: dict) -> bool | None:
    """Do players like this game enough to pay for more of them? Roblox says to look at two numbers first: how many come
    back the next day and how long a visit lasts. Both have to be at least what similar games have. None: nobody knows."""
    fine = True
    for name in ("nextDay", "minutes"):
        row = (seen.get("numbers") or {}).get(name) or {}
        now, usual = row.get("now") or {}, row.get("usual")
        if not usual or now.get("few") or now.get("value") is None:
            return None
        fine = fine and now["value"] >= usual
    return fine
