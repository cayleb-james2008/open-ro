"""How a campaign comes to life, and what is true about it on Roblox now. daily.py looks after it from then on.

The order in `bring_up` is the money rule: write it down, set the money aside, only then ask Roblox for anything.
"""

from __future__ import annotations

import datetime as dt
from contextlib import suppress

from .. import store
from . import book, campaign, money, results, tally, web
from .campaign import SITE, Live, NotMade

GIVE_UP = dt.timedelta(hours=24)  # so long Roblox knows a repeated request. What is not there by then was never made
CLOSED = "The game is not open to everyone, so people who click would find nothing."
ASKED = "The person asked for that."


class StillOn(store.Stop):
    """It could not be paused, so it may still run."""


class NoYes(store.Stop):
    """What the person allows now does not cover it."""


def command(row: dict, verb: str) -> str:
    return f"./ro ads {verb} --game {row['slug']}"


# ---------------------------------------------------------------- making it run

def start(slug: str, new_row, budget: int | None = None, days: int | None = None) -> int:
    """Make it run: finish what was left halfway, go on after a pause, or make a new one from the last plan. new_row() gives
    that campaign and what the person should hear about it. `budget` and `days` only say which one is meant."""
    with store.only_one("ads"):
        for one in book.rows():  # of every game, because the limit is for all of them together
            if one["slug"] != slug:
                look(one)
            elif one["state"] != "closed":
                tally.cost_so_far(one)
            tally.count_again(one)
        row = book.open_row(slug)
        if row:
            was, live = row["state"], meet(row)  # it may have ended since, or turned out to exist
            if row["state"] in book.OPEN and live:
                only_as_asked(row, live)
            size, meant = f"{money.say(row['total'])} for {book.many(row['days'], 'day')}", is_meant(row, budget, days)
            if row["state"] == "running" and not (was == "asking" and meant):
                raise store.Stop(f"Roblox ads for {row['game']} run already: {size}. How they do: {command(row, 'check')}\n"
                                 f"For other ones, end them first: {command(row, 'stop')}")
            if row["state"] in book.OPEN and not meant:
                raise store.Stop(f"Not started. There are ads for {row['game']} already: {size}, and that never changes. Go on "
                                 f"with those: {command(row, 'start')} --budget {row['total'] / 100:.2f} --days {row['days']}\n"
                                 f"For other ones, end them first: {command(row, 'stop')}")
            if row["state"] == "running":
                print("The campaign from last time was made after all.")
                return running(row)
            if row["state"] == "paused":
                if row.get("why") == "blind":
                    look_first(row)
                return go_on(row, live)
            if row["state"] == "asking":
                try:
                    return bring_up(row)
                except NotMade:
                    print("The one from last time was never made, so nothing was spent on it. Here is a new one.")
        row, words = new_row()
        for one in book.rows(states=book.OPEN):
            if one["universe"] == row["universe"]:  # the folder of the game has another name now
                raise store.Stop(f"Not started. There are ads for this game already, from when its folder was called "
                                 f"{one['slug']}. End them first: {command(one, 'stop')}")
        for name in campaign.unknown():
            where = f" --game {row['slug']}" if name.startswith(f"Open-Ro {row['slug']} ") else ""
            raise store.Stop(f'Not started. "{web.quote(name)}" is running in this ads account, and it is not in the list on '
                             f"this computer. Maybe another computer made it. End it first: ./ro ads stop{where}")
        print(f"TELL THE PERSON: {words}")
        book.save(row)
        return bring_up(row)


def is_meant(row: dict, budget: int | None, days: int | None) -> bool:
    """Is this the campaign that should go on? Who gives no numbers means the last plan, and that can be another one."""
    seen = book.last_plan(row["slug"])
    return ((seen.get("total", row["total"]) if budget is None else budget) == row["total"]
            and (seen.get("days", row["days"]) if days is None else days) == row["days"])


def look(row: dict) -> None:
    """Before anything new, what Roblox says about another game's ads: one that is not as asked for is paused, and what it
    cost so far is written down, also when that is more than its budget."""
    if row["state"] not in (*book.OPEN, "over") or not row.get("id"):
        return
    with suppress(web.Refused, web.Unsure, money.Odd):
        live = campaign.find(row)
        if live and live.wrong and live.state == "on":
            row["atmost"] = live.budget
            hold(row, live, "different", differs(row, live))
    tally.cost_so_far(row)


def bring_up(row: dict) -> int:
    """From a line in the list to a campaign that runs. After a crash at any point it can simply be done again."""
    if row.get("stopping"):
        raise store.Stop("This campaign was stopped while nobody knew if it exists. That is certain within a day. Look "
                         f"again tomorrow: {command(row, 'check')}")
    try:
        set_aside(row)
    except store.Stop:
        if not row.get("sent"):
            drop(row)
        raise
    try:
        live = safely(row, lambda: campaign.make(row))
    except NotMade:
        drop(row)
        raise
    except (web.Refused, web.Unsure) as problem:
        raise web.Unsure(f"{problem} It is not certain if the campaign exists, so its money stays set aside and nothing is "
                         f"made twice. Run this again in a few minutes: {command(row, 'start')}") from None
    safely(row, lambda: accept(row, live))
    return running(row)


def safely(row: dict, do):
    """Right after something was switched on: whatever goes wrong that nobody thought of, it does not stay on unlooked at."""
    try:
        return do()
    except (store.Stop, OSError):
        raise
    except Exception as problem:
        try:
            campaign.pause(row)
            row.update(state="paused", why="blind")
            book.note(row)
            done = f"I paused it to be safe. The next check looks again: {command(row, 'check')}"
        except Exception:
            done = f"It could not be paused. TELL THE PERSON: pause it yourself at {SITE}"
        raise store.Stop(f"{web.words(problem)} {done}") from None


def set_aside(row: dict, live: Live | None = None) -> None:
    """All of its money, inside the yes that the person gives now."""
    ends, why = money.ends(), ""
    if money.yes_is_gone():
        why = "The person's yes to spend has ended or was lowered"
    elif live and live.ends and ends and live.ends > ends:
        why = f"The ads run until {live.ends:%d %B %Y}, and the person's yes ends before that"
    if why:
        raise NoYes(f"{why}, so nothing goes on. Ask them again: "
                    './ro allow --usd TOTAL --until YEAR-MONTH-DAY --for "what it is for"')
    try:
        money.set_aside(row["mark"], row["total"], f"Roblox ads for {row['game']}, {book.many(row['days'], 'day')}")
    except store.Stop as no:
        raise NoYes(str(no)) from None


def drop(row: dict) -> None:
    """It was never made, so its money is free again."""
    money.settle(row["mark"], 0, "never started")
    row["state"] = "closed"
    book.forget(row)


def only_as_asked(row: dict, live: Live) -> None:
    """It never runs when it is not exactly what was asked for."""
    if live.wrong:
        row.update(id=live.id, atmost=live.budget)
        hold(row, live, "different", differs(row, live))
        raise store.Stop("It does not run now.")


def accept(row: dict, live: Live | None) -> None:
    """It is there and on. It only stays on when it is what was asked for, and when the person's yes covers all of it."""
    if live:
        only_as_asked(row, live)
    if not live or live.state != "on":
        raise web.Unsure("Roblox does not show the campaign as switched on. Its money stays set aside. Run this again in a few "
                         f"minutes: {command(row, 'start')}")
    row["id"] = live.id
    try:
        set_aside(row, live)
    except NoYes as no:
        hold(row, live, "no yes", str(no))
        raise store.Stop("It does not run now.") from None
    if not row.get("started"):
        row["started"] = row["checked"] = book.stamp()  # it was just looked at, so the first daily look is tomorrow
    if live.ends:
        row["until"] = live.ends.isoformat()
    row.update(state="running", why="")
    book.save(row)


def differs(row: dict, live: Live) -> str:
    row["different"] = "; ".join(live.wrong)
    return (f"It is not what I asked for: {row['different']}. Tell the person what happened. If they did not change it "
            f"themselves, end it: {command(row, 'stop')}")


def running(row: dict) -> int:
    print(f"RUNNING. Roblox ads for {row['game']}: at most {money.say(row['total'])} in {book.many(row['days'], 'day')}, then "
          f"they end by themselves. That amount is set aside.\nNEXT: once a day, {command(row, 'check')}")
    return 0


def look_first(row: dict) -> None:
    """It was paused because its numbers could not be read. That has to work again before it goes on."""
    try:
        results.read(row)
    except store.Stop as problem:
        raise store.Stop(f"It stays paused, because what it cost still cannot be read. {problem} The next check looks again: "
                         f"{command(row, 'check')}") from None


def go_on(row: dict, live: Live) -> int:
    """After a pause. `live` is what Roblox just said about it, and it was compared with what was asked for."""
    if book.is_closed(row["slug"]):
        raise store.Stop(f"{CLOSED} Look again: ./ro page show")
    set_aside(row, live)
    campaign.go_on(row)
    safely(row, lambda: accept(row, campaign.find(row)))
    return running(row)


# ---------------------------------------------------------------- what is true there now

def meet(row: dict) -> Live | None:
    """Look at the campaign on Roblox and write down what is new about it. None when it is not there."""
    live, was = campaign.find(row), row["state"]
    if live is None:
        if was in ("running", "paused") or (was == "asking" and row.get("id")):  # Roblox gave it a number, so it was made
            raise web.Refused(f"Roblox does not show the campaign {row['name']}. Its money stays set aside. See if the right "
                              "account is connected: ./ro connect roblox-ads --check")
        if was == "asking" and (not row.get("sent") or book.age(row["sent"]) > GIVE_UP):
            drop(row)
        return None
    longer = live.ends and row.get("until") and live.ends > book.when(row["until"]) + dt.timedelta(hours=1)
    row.update(id=live.id, refused=live.refused, shown=bool(row.get("shown") or live.shown), atmost=live.budget)
    if live.ends:
        row["until"] = live.ends.isoformat()
    if live.state == "ended":
        if was != "over":
            by_itself = live.ends and live.ends < book.now()
            row.update(state="over", ended=live.ends.isoformat() if by_itself else book.stamp())
        elif longer:  # given more days on Roblox's page, so it can have cost something since. Those days are read too
            row["ended"] = min(live.ends, book.now()).isoformat()
    elif (row.get("stopping") and was != "over") or (live.state == "on" and was == "over"):
        return end(row)  # stopped before anybody knew it was there, or switched on again after it was stopped
    elif was in ("asking", "running") and row.get("why") == "asked":  # it did not work before, or it was not there yet
        hold(row, live, "asked", ASKED)
    elif was == "asking" and live.state == "on":
        accept(row, live)
    elif live.state == "off" and was in ("running", "asking"):
        row.update(state="paused", why="by hand")
    elif was == "paused" and live.state == "on":
        row.update(state="running", why="")
    book.save(row)
    return live


# ---------------------------------------------------------------- switching it off. Both need only its number

def hold(row: dict, live: Live | None, why: str, words: str) -> None:
    """Pause all of it. That is always allowed, and it can be taken back. `live` is None when nobody looked at it."""
    was_on = live is None or live.state == "on"
    if was_on:
        try:
            campaign.pause(row)
        except store.Stop as problem:
            raise StillOn(f"COULD NOT PAUSE IT: {problem} {words} It can cost up to {tally.most(row)}. "
                          f"Try again: {command(row, 'pause')}. TELL THE PERSON if it keeps failing: you can pause it "
                          f"yourself at {SITE}") from None
    row.update(state="paused", why=why)
    book.note(row)
    print(f"{'DID: paused all of it.' if was_on else 'It stays paused.'} {words}"
          + (f" When they want it to go on: {command(row, 'start')}" if why == "asked" else ""))


def end(row: dict) -> None:
    """For good."""
    campaign.end(row)
    row.update(state="over", ended=book.stamp())
    book.note(row)


def stop(row: dict) -> None:
    """End it, also when nothing about it can be read now."""
    row["stopping"] = book.stamp()  # from here on nothing brings it back
    book.note(row)
    try:
        if row.get("id"):
            return end(row)
    except store.Stop:
        pass  # it may have ended by itself. This look says so, or it asks once more
    meet(row)
