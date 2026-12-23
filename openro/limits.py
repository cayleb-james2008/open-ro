"""What the person allowed, and the money rule that no command may step over.

The person answers once, on their own page (allow.py): how much in total, until which day. After that the agent works
alone inside it and only comes back when something would go past it. Every spend is written down before it happens.
Both files are kept with the keys, outside the folder the agent edits all day.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path

from . import store

MONEY = {"usd": "US dollars", "robux": "Robux"}
LAST = {"usd": "until", "robux": "robux until"}  # each yes has its own last day. Older files have one, `until`, for both
DAYS = 30  # a yes to spend runs out by itself, so an old one can never surprise anyone


def spending_file() -> Path:
    return store.private_home() / "spending.jsonl"


def _limits_file() -> Path:
    return store.private_home() / "limits.json"


def _limits() -> dict:
    return store.read_facts(_limits_file())


def _number(value) -> bool:
    """JSON can also hold true, NaN and Infinity where an amount should be. None of those is one."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


# ---------------------------------------------------------------- what the person said

def _last(found: dict, kind: str):
    return found[LAST[kind]] if LAST[kind] in found else found.get("until")


def until(kind: str = "usd") -> dt.date | None:
    """The last day of their yes for this kind of money. None when there is none that can be read."""
    try:
        return dt.date.fromisoformat(_last(_limits(), kind))
    except (TypeError, ValueError):
        return None


def allowed(kind: str) -> float:
    total = _limits().get(kind)
    return float(total) if _number(total) and total > 0 else 0.0


def over(kind: str = "usd") -> bool:
    """They said yes, and its last day has passed. Without a day that can be read it does not count either."""
    last = until(kind)
    return allowed(kind) > 0 and (last is None or dt.date.today() > last)


def _ended(kind: str) -> str:
    last = until(kind)
    return f"their yes ended on {last}" if last else "the last day of their yes cannot be read, so it does not count"


def allow(kind: str, total: float, until: str | None = None) -> None:
    """Called by the person's own yes in allow.py, and by tests. Never call it from another command."""
    if kind not in MONEY or not _number(total) or total < 0:
        raise store.Stop("A limit is an amount of usd or robux, zero or more.")
    try:
        last = dt.date.fromisoformat(until) if until else dt.date.today() + dt.timedelta(days=DAYS)
    except ValueError:
        raise store.Stop("Write the last day as YEAR-MONTH-DAY, for example 2027-01-31.") from None
    with store.only_one("spending"):
        try:
            found = _limits()
        except store.Stop:  # damaged, so it allowed nothing
            found = {}
        # The other kind keeps its own last day: a yes to ten Robux must not wake up an old yes to dollars.
        kept = {LAST[other]: _last(found, other) for other in MONEY if other != kind and other in found}
        store.write_json(_limits_file(), {**found, **kept, kind: round(float(total), 2), LAST[kind]: last.isoformat()})


def take_back() -> Path | None:
    """Nothing more may be spent. A list of spending that is damaged is put aside then: the next yes begins a new one."""
    with store.only_one("spending"):
        store.write_json(_limits_file(), {})
        try:
            rows()
        except store.Stop:
            aside = spending_file().with_name(f"spending-damaged-{store.now()[:19].replace(':', '-')}.jsonl")
            spending_file().rename(aside)
            return aside
    return None


# ---------------------------------------------------------------- what was spent

def rows() -> list[dict]:
    """Every spend that was written down. When one cannot be read nobody knows how much is left, so nothing more is spent."""
    found = []
    for number, text in enumerate(store.raw_lines(spending_file()), 1):
        try:
            row = json.loads(text)
            if not isinstance(row, dict) or not isinstance(row.get("kind"), str) or not _number(row.get("amount")):
                raise ValueError
            found.append(row)
        except ValueError:
            if "\0" in text or text.startswith("{") and not text.endswith("}"):
                continue  # the computer stopped while this was written, so that spend never began: see _reserve
            raise store.Stop(
                f"Row {number} of {spending_file()} is damaged, so nobody knows how much was spent, and nothing more may be. "
                "TELL THE PERSON: the list of what I spent is damaged. I can begin a new one, but then your next yes has to "
                "be for new money only, because what was spent before is not counted in it. If that is fine: ./ro allow "
                "--none, and then ask for the new yes.") from None
    return found


def spent(kind: str) -> float:
    """Everything reserved so far. A campaign that ends early gives back what it did not use."""
    return round(sum(float(row["amount"]) for row in rows() if row["kind"] == kind), 2)


def left(kind: str) -> float:
    return 0.0 if over(kind) else round(max(0.0, allowed(kind) - spent(kind)), 2)


def money(kind: str, amount: float) -> str:
    return f"${amount:,.2f}" if kind == "usd" else f"{amount:,.0f} Robux"


def _cents(amount: float, rounding: str) -> float:
    return float(Decimal(str(round(amount, 6))).quantize(Decimal("0.01"), rounding))


def reserve(kind: str, amount: float, what: str) -> None:
    """Call before any spend, with the most it could ever cost, so even a forgotten campaign stays inside."""
    if kind not in MONEY or not _number(amount) or amount <= 0:
        raise store.Stop("A spend needs a kind (usd or robux) and an amount above zero.")
    if os.environ.get("OPENRO_ROUND") == "closed":  # this round cannot reach the limit or the record, see sandbox.py
        raise store.Stop("Nothing can be spent inside this daily round. Leave it for the chat with the person.")
    with store.only_one("spending"):
        _reserve(kind, _cents(amount, ROUND_CEILING), what)  # many tiny ones must not count as nothing


def _reserve(kind: str, amount: float, what: str) -> None:
    if not store.person().get("adult"):
        raise store.Stop("Spending needs a yes from someone who is 18 or older. Ask with: ./ro allow --usd TOTAL "
                         '--for "what it is for"')
    if amount > left(kind):
        ended = f" ({_ended(kind)})" if over(kind) else ""
        raise store.Stop(
            f"STOP: {what} could cost {money(kind, amount)}, but only {money(kind, left(kind))} is left of the "
            f"{money(kind, allowed(kind))} the person allowed{ended}. Do not look for a way around this. Tell them "
            f"what you would do with more, and only if they say yes: ./ro allow --{kind} NEW_TOTAL --for \"what it is for\"")
    # The row is on the disk when this returns, and only then may the spend begin.
    store.append_line(spending_file(), {"at": store.now(), "kind": kind, "amount": amount, "what": what})


def give_back(kind: str, amount: float, what: str) -> None:
    """After a campaign has ended for less than it could have cost."""
    with store.only_one("spending"):
        if not _number(amount) or not 0 <= amount <= spent(kind):
            raise store.Stop("That gives back more than was ever reserved.")
        amount = _cents(amount, ROUND_FLOOR)
        if amount:
            store.append_line(spending_file(), {"at": store.now(), "kind": kind, "amount": -amount, "what": what})


def summary() -> str:
    """Never fails: it is part of what `today` and `me` say."""
    said = []
    try:
        for kind in MONEY:
            if allowed(kind):
                said.append(f"{money(kind, spent(kind))} used of {money(kind, allowed(kind))}"
                            + (f", but {_ended(kind)}" if over(kind) else f", until {until(kind)}"))
    except (store.Stop, OSError) as problem:
        return f"nothing may be spent now. {problem}"
    return "; ".join(said) or "nothing may be spent yet"