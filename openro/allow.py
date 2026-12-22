"""`./ro allow`: ask the person for a spending limit, on a page only they can answer.

There is no command that sets a limit directly. The agent can ask; a grown-up says yes on this computer.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html

from . import limits, page, rounds, store


def last_day(until: str | None) -> dt.date:
    try:
        day = dt.date.fromisoformat(until) if until else dt.date.today() + dt.timedelta(days=limits.DAYS)
    except ValueError:
        raise store.Stop("Write the last day as YEAR-MONTH-DAY, for example 2027-01-31.") from None
    if not dt.date.today() <= day <= dt.date.today() + dt.timedelta(days=92):
        raise store.Stop("The last day has to be within the next three months.")
    return day


def make_server(kind: str, total: float, until: dt.date, purpose: str):
    amount, used = limits.money(kind, total), limits.spent(kind)

    def answer(fields: dict) -> str:
        if fields.get("button") == "no":
            return "Nothing will be spent."
        if fields.get("adult") is not True:
            raise store.Stop("Tick the box first. If you are under 18, ask a grown-up to do this with you.")
        store.save_person({**store.person(), "adult": True})
        limits.allow(kind, total, until.isoformat())
        return f"Allowed: up to {amount} in total, until {until:%d %B %Y}."

    already = f" {limits.money(kind, used)} of that has been used already." if used else ""
    body = (f"<ol><li>Your agent wants to spend it on: <b>{html.escape(purpose)}</b></li>"
            f"<li>It can never spend more than <b>{html.escape(amount)} in total</b>.{html.escape(already)}</li>"
            f"<li>Your yes ends by itself on <b>{until:%d %B %Y}</b>.</li></ol>"
            '<form><label class="tick"><input type="checkbox" name="adult">I am 18 or older, and I may spend this money.'
            '</label><button value="yes">Yes, allow it</button><button class="no" value="no">No</button></form>')
    return page.make_server(f"Allow up to {amount}?", "Nothing is spent until you say yes here.", body,
                            "To stop everything later, tell your agent: stop all ads.", answer)


def add_args(parser) -> None:
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--usd", type=float, metavar="TOTAL", help="US dollars in total, for everything together")
    what.add_argument("--robux", type=float, metavar="TOTAL", help="Robux in total, for everything together")
    parser.add_argument("--until", metavar="YEAR-MONTH-DAY", help=f"last day of the yes; {limits.DAYS} days if left out")
    parser.add_argument("--for", dest="purpose", default="", help="one plain sentence the person will read")
    parser.add_argument("--none", action="store_true", help="take the yes back: nothing more may be spent")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)


def run(args) -> int:
    if args.none:
        aside = limits.take_back()
        print("Nothing more may be spent. Ads that run now: ./ro ads stop" + (
            f"\nThe damaged list of what was spent is now {aside}. A new yes begins a new list." if aside else ""))
        return 0
    kind, total = ("usd", args.usd) if args.usd is not None else ("robux", args.robux)
    if total is None:
        print(limits.summary())
        return 0
    rounds.refuse_in_round("setting a limit")
    if not 0 < total <= 1_000_000:
        raise store.Stop("Ask for an amount above zero.")
    if not args.purpose.strip():
        raise store.Stop('Say what it is for, so the person can decide: --for "Roblox ads for Lemon Island, 7 days"')
    until = last_day(args.until)
    limits.spent(kind)  # a damaged list is said here, where the agent can read it
    if args.serve:
        return page.serve(*make_server(kind, total, until, args.purpose))
    words = ["allow", f"--{kind}", str(total), "--until", until.isoformat(), "--for", args.purpose]
    page.open_for_person(words)
    print(f"TELL THE PERSON: a page just opened in your browser. It asks if I may spend up to {limits.money(kind, total)} "
          f"on: {args.purpose}. Only you can answer it, and it needs someone who is 18 or older.")
    print("See the answer: ./ro allow")
    return 0
