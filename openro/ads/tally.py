"""How much of what the person allowed belongs to each campaign, from our own list. The list of spending has to agree."""

from __future__ import annotations

from contextlib import suppress

from . import book, money, results, web


def cost_so_far(row: dict) -> None:
    if row.get("id") and row.get("sent"):
        with suppress(web.Refused, web.Unsure, money.Odd):  # then all of its budget stays set aside, as before
            row["seen"] = max(row.get("seen", 0), results.read(row).spent)
            book.save(row)


def before_anew(row: dict) -> bool:
    """Did it end before the person began a new list of spending? Their yes since then is not for it."""
    anew = money.begun_anew()
    return bool(anew and row.get("ended") and book.when(row["ended"]) <= anew)


def takes(row: dict) -> int:
    """Cents of what the person allowed that belong to this campaign, as far as our own list knows. 0 when none do."""
    if not row.get("sent") or (row["state"] == "closed" and before_anew(row)):
        return 0
    return row["used"] if row["state"] == "closed" else max(row["total"], row.get("seen", 0))


def uncounted() -> int:
    """Cents that are missing in the list of spending and will be set aside again before anything new starts."""
    return sum(max(0, takes(row) - money.held(row["mark"])) for row in book.rows())


def count_again(row: dict) -> None:
    """The list of spending can get lost. Our own list still knows what every campaign took, so what is missing there is set
    aside again. Nearly always nothing is."""
    if takes(row):
        money.set_aside(row["mark"], takes(row), f"Roblox ads for {row['game']}, counted again")


def most(row: dict) -> str:
    """What it can cost, also when somebody raised its budget on Roblox's page."""
    return money.say(max(row["total"], row.get("atmost", 0)))
