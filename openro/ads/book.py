"""Every campaign Open-Ro makes, written down before the first request and kept until its last number is known.

A campaign is in one of these states:
  asking    it may or may not exist there: the answer got lost, or the run ended halfway
  running   it can be shown and can cost money
  paused    it can go on
  over      it has ended, but its last numbers are not final yet
  closed    done, and what it did not use is given back

`why` says why it is paused. "asked" can also stand there before it is: then the person wants it paused as soon as that works.

Next to them is the last plan that was shown for each game, because a campaign is only ever made from one.

The list is kept with the keys, outside the folder the agent edits. Losing it costs nothing: what was set aside stays
set aside, and pausing and stopping also find our campaigns by their name.
"""

from __future__ import annotations

import datetime as dt
import re

from .. import store
from . import web

OPEN = ("asking", "running", "paused")
ALWAYS = {"mark", "slug", "game", "state", "name", "total", "days", "universe"}  # what every line in the list has
PLANNED = {"mark", "slug", "shown", "total", "days", "universe"}  # and every plan
FINAL = dt.timedelta(hours=60)  # after the last day: two days until its numbers stop changing, and half a day to be safe
FRESH = 14  # days a look at the game's numbers counts for
OURS = re.compile(r"Open-Ro ([a-z0-9-]{1,40}) \d{4}-\d\d-\d\d [0-9a-f]{8}")  # with the short name of the game in it


def now() -> dt.datetime:
    """By Roblox's clock, once it has answered."""
    return web.clock() + web.ahead


def stamp() -> str:
    return now().isoformat(timespec="seconds")


def when(text: str) -> dt.datetime:
    """A moment as Roblox writes it. Python 3.9 does not read a Z at the end or odd fractions of a second."""
    moment = dt.datetime.fromisoformat(re.sub(r"\.\d+", "", str(text)).replace("Z", "+00:00"))
    return moment if moment.tzinfo else moment.replace(tzinfo=dt.timezone.utc)


def many(count: int, what: str) -> str:
    return f"{count} {what}{'' if count == 1 else 's'}"


def age(moment: str) -> dt.timedelta:
    return now() - when(moment)


def final(row: dict) -> dt.datetime:
    """From then on the numbers of a campaign that has ended do not change any more."""
    last = when(row["ended"]).astimezone(dt.timezone.utc).date()
    return dt.datetime.combine(last + dt.timedelta(days=1), dt.time(), dt.timezone.utc) + FINAL


def name(slug: str, mark: str) -> str:
    return f"Open-Ro {slug} {now():%Y-%m-%d} {mark}"


# ---------------------------------------------------------------- the list

def _file():
    return store.private_home() / "ads.json"


def _read() -> dict:
    try:
        found = {"plans": [], **store.read_json(_file(), {"campaigns": []})}
        if not (all(ALWAYS <= set(row) for row in found["campaigns"]) and all(PLANNED <= set(one) for one in found["plans"])):
            raise KeyError
    except (KeyError, TypeError, OSError, store.Stop):
        raise store.Stop(f"The list of ads is damaged or cannot be opened: {_file()}. First end everything: ./ro ads stop. It finds our ads by "
                         "their name too. Then delete that file.") from None
    return found


def rows(slug: str | None = None, states: tuple = ()) -> list[dict]:
    return [row for row in _read()["campaigns"] if slug in (None, row["slug"]) and (not states or row["state"] in states)]


def save(row: dict) -> None:
    store.write_json(_file(), {**_read(), "campaigns": [*(one for one in rows() if one["mark"] != row["mark"]), row]})


def note(row: dict) -> None:
    """For switching off: when this computer cannot write (a full disk), the ads are still switched off."""
    try:
        save(row)
    except OSError as problem:
        print(f"This computer could not write that down ({problem.strerror}). TELL THE PERSON: make room on the disk.")


def forget(row: dict) -> None:
    """It was never made there, so there is nothing to look after. The list of spending still shows it."""
    store.write_json(_file(), {**_read(), "campaigns": [one for one in rows() if one["mark"] != row["mark"]]})


def open_row(slug: str) -> dict | None:
    """A game has at most one campaign that can still cost money."""
    return next(iter(rows(slug, OPEN)), None)


# ---------------------------------------------------------------- what the person saw

def keep_plan(slug: str, mark: str, plan: dict) -> None:
    """Called when all of it was shown. A game has one, and the newest of all games is the last."""
    kept = {"mark": mark, "slug": slug, "shown": stamp(), **{name: plan[name] for name in ("total", "days", "universe")},
            **({"goal": plan["goal"]} if plan.get("goal") and plan["goal"] != "PLAYS" else {})}
    with store.only_one("ads"):
        store.write_json(_file(), {**_read(), "plans": [*(one for one in _read()["plans"] if one["slug"] != slug), kept]})


def another_plan(slug: str) -> None:
    """Somebody asks for another one, so the one before does not count any more, even if the new one is never shown. A plan for
    nothing takes its place, and from that nothing starts."""
    keep_plan(slug, "", {"total": 0, "days": 0, "universe": ""})


def last_plan(slug: str | None = None) -> dict:
    """The last one for this game, or for any game. {} when there is none."""
    return next((one for one in reversed(_read()["plans"]) if slug in (None, one["slug"])), {})


# ---------------------------------------------------------------- what was seen last of the game

def game(slug: str) -> dict:
    """Only its own file, so a broken one of another game changes nothing for this one."""
    return store.read_facts(store.game_dir(slug) / "game.json")


def is_closed(slug: str) -> bool:
    """Did the last look at the game say that not everybody can play it?"""
    return (game(slug).get("page") or {}).get("public") is False


def numbers(slug: str) -> dict:
    """The newest look at what players did in the game, if it is not too old."""
    found = sorted((store.game_dir(slug) / "reports").glob("stats-*.json"))
    recent = found and found[-1].stem[6:] >= str(dt.date.today() - dt.timedelta(days=FRESH))
    return store.read_facts(found[-1]) if recent else {}
