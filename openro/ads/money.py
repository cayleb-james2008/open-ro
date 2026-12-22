"""The money of one campaign: whole cents, and a mark that ties the campaign to what is set aside in limits.py.

Nothing that can cost money is sent unless `held(mark)` covers all of it. The mark is at the end of the line in the list
of spending, so a crash, a second run or a lost list of campaigns can never make the same money count twice.
"""

from __future__ import annotations

import datetime as dt
import re
import secrets
from decimal import ROUND_CEILING, Decimal, InvalidOperation

from .. import limits, store

MOST = 1_000_000  # dollars. The page that asks the person takes no more either


class Odd(store.Stop):
    """Something that should be an amount and is not. Never guessed at."""


def cents(dollars) -> int:
    """Dollars as whole cents, rounded up. Anything that is not a plain amount is refused."""
    try:
        amount = Decimal(str(dollars))
        if not 0 <= amount <= MOST:
            raise InvalidOperation
    except InvalidOperation:
        raise Odd(f"That is not an amount of money I can use: {str(dollars)[:30]}") from None
    return int((amount * 100).to_integral_value(ROUND_CEILING))


def from_micros(text) -> int:
    """Roblox counts in millionths of a dollar. Rounded up to a cent."""
    if not isinstance(text, str) or not re.fullmatch(r"-?[0-9]{1,15}", text):
        raise Odd(f"Roblox gave an amount that cannot be read: {str(text)[:30]}")
    return -(-int(text) // 10_000)


def to_micros(amount: int) -> str:
    return str(amount * 10_000)


def say(amount: int) -> str:
    return limits.money("usd", amount / 100)


# ---------------------------------------------------------------- what the person allowed

def left() -> int:
    return cents(limits.left("usd"))


def ends() -> dt.datetime | None:
    """The last moment of the person's yes: the end of their last day, on this computer's clock."""
    last = limits.until("usd")
    return dt.datetime.combine(last + dt.timedelta(days=1), dt.time()).astimezone() if last else None


def yes_is_gone() -> bool:
    """Their last day has passed, or they lowered the total below what is set aside."""
    return limits.over("usd") or limits.allowed("usd") < limits.spent("usd")


def begun_anew() -> dt.datetime | None:
    """When the person last let a damaged list of spending go (./ro allow --none). Their yes after that is only for new
    money, so what ended before it does not count any more."""
    last = max((path.stem[17:36] for path in store.private_home().glob("spending-damaged-*.jsonl")), default="")
    return dt.datetime.strptime(last, "%Y-%m-%dT%H-%M-%S").astimezone() if last else None


# ---------------------------------------------------------------- what is set aside for one campaign

def new_mark() -> str:
    return secrets.token_hex(4)


def held(mark: str) -> int:
    """Cents set aside for this campaign right now."""
    return sum(round(float(row["amount"]) * 100) for row in limits.rows()
               if row["kind"] == "usd" and str(row.get("what")).endswith(f"[{mark}]"))


def set_aside(mark: str, total: int, what: str) -> None:
    """All of it, before anything is made. Doing it twice sets nothing aside twice."""
    lack = total - held(mark)
    if lack > 0:
        limits.reserve("usd", lack / 100, f"{what} [{mark}]")


def settle(mark: str, used: int, what: str) -> int:
    """Give back what a finished campaign did not use. Returns the cents it went over that no limit has room for."""
    have = held(mark)
    if used < have:
        limits.give_back("usd", (have - used) / 100, f"{what} [{mark}]")
    elif used > have:
        try:
            limits.reserve("usd", (used - have) / 100, f"{what} [{mark}]")
        except store.Stop:
            return used - have
    return 0
