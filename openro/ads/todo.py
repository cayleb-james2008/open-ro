"""What the ads need now, for `./ro today`. It only looks at files on this computer, so it is quick and costs nothing."""

from __future__ import annotations

import datetime as dt

from .. import store
from ..today import item
from . import book, money, rules

QUIET = 30  # days before somebody who was asked about ads is asked again


def todo(slug: str, game: dict) -> list[dict]:
    if store.person().get("age") == "under-13":
        return []
    return [one for row in book.rows(slug, (*book.OPEN, "over")) for one in _row(row)] or _first(slug, game)


def _row(row: dict) -> list[dict]:
    how = f"./ro ads {{}} --game {row['slug']}"
    if row["state"] == "asking":
        unwanted = row.get("stopping") or row.get("why") == "asked"
        return [item("agent", "Find out if the Roblox ads were made", "The last run broke off or got no answer. Their money "
                     "is set aside until that is known.", how.format("check" if unwanted else "start"), 3)]
    if row["state"] == "over":
        return [item("agent", "Finish the Roblox ads that ended", "Their numbers are final now. What was not used is free "
                     "again after this.", how.format("check"), 18)] if book.now() > book.final(row) else []
    if row.get("why") == "different":
        return [item("agent", "End the Roblox ads that are not what was asked for", str(row.get("different")),
                     how.format("stop"), 5)]
    out = []
    if row.get("refused"):
        out.append(item("agent", "End the Roblox ads and make other ones", "Roblox refused all of them, so nobody sees them. "
                        "./ro ads check says why.", how.format("stop"), 9))
    elif not row.get("checked") or book.age(row["checked"]) > rules.A_DAY:
        out.append(item("agent", "Look at the Roblox ads", "They can cost money, and one that does not work should go early.",
                        how.format("check"), 8))
    if row.get("why") == "no yes":
        out.append(item("person", "Say if the Roblox ads may go on", "They are paused, because the yes to spend does not "
                        "cover them any more. No is a fine answer.", "./ro allow", 26))
    if row.get("why") == "waits":
        out.append(item("person", "Say if the Roblox ads may go on", "They were paused, because Roblox did not say what they "
                        "cost. It does again. No is a fine answer.", how.format("start"), 26))
    return out


def _first(slug: str, game: dict) -> list[dict]:
    """At most one suggestion for a first test, and only when more players would probably like the game too."""
    if book.rows(slug) or not (game.get("page") or {}).get("public") or not rules.liked(book.numbers(slug)):
        return []
    why = "It is public, and players stay and come back at least as much as in similar games."
    if money.left() > 0:
        return [item("agent", "Plan a first small ad", why + " Money for it is allowed.", "./ro ads plan", 45)]
    asked = game.get("adsAsked")
    if asked and asked > str(dt.date.today() - dt.timedelta(days=QUIET)):
        return []
    return [item("person", "Say if a small ad for the game is a good idea", why + " It costs money, so it needs a yes from a "
                 "grown-up. No is a fine answer.", "./ro ads plan", 90)]
