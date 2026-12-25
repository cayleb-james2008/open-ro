"""Looking after campaigns: the daily check, pausing and stopping.

Alone, this only ever switches things off. Starting, going on after a pause and more money are never decided here: the
person may have said no in the meantime, on Roblox's own page or on another computer.
"""

from __future__ import annotations

import datetime as dt
import math
from contextlib import suppress

from .. import store
from . import book, campaign, flow, money, results, rules, tally, web
from .campaign import SITE, Live
from .flow import command

SILENT = dt.timedelta(days=5)  # more, when Roblox still says nothing about the cost
PAUSED = {
    "asked": "It is paused, because the person asked for it. When they want it to go on: {go}",
    "by hand": "Somebody paused it at {site}. Ask the person if it may go on. If yes: {go}",
    "no yes": "It is paused, because the person's yes to spend did not cover it any more. After a new yes: {go}",
    "waits": "It is paused, because its numbers could not be read for a while. They can be read again. Ask the person if it may "
             "go on. If yes: {go}",
    "closed": "It is paused, because the game was not open to everyone. Look again: ./ro page show. When it is open: {go}",
    "different": "It is paused, because it was not what was asked for. End it: {stop}",
}


def check(slug: str | None) -> int:
    """The daily look: read, decide, and do what is safe to do alone."""
    return _each("check", slug, (*book.OPEN, "over"), care)


def care(row: dict) -> None:
    live = flow.meet(row)
    now = book.now()  # after an answer from Roblox, so by its clock
    if row["state"] == "closed":
        return print("It was never made, so nothing was spent. The money that was set aside is free again.")
    row["checked"] = book.stamp()
    book.save(row)
    with suppress(store.Stop):  # what the person allows now can be too little for it. Then it is paused below
        tally.count_again(row)
    if row["state"] == "asking":
        return print("Nobody knows yet if it was made. Its money stays set aside, so nothing can be spent twice."
                     if row.get("stopping") or row.get("why") == "asked" else
                     f"It is not finished. Go on with it: {command(row, 'start')}")
    if row["state"] == "over":
        return finish(row, now)
    for note in live.notes:
        print(note)
    if live.wrong:
        return flow.hold(row, live, "different", flow.differs(row, live))
    if row["state"] == "paused" and row["why"] != "blind":
        return print(PAUSED[row["why"]].format(go=command(row, "start"), stop=command(row, "stop"), site=SITE))
    try:
        flow.set_aside(row, live)
    except flow.NoYes as no:
        return flow.hold(row, live, "no yes", str(no))
    if book.is_closed(row["slug"]):
        return flow.hold(row, live, "closed", flow.CLOSED)
    try:
        seen = results.read(row)
    except (web.Refused, web.Unsure, money.Odd) as problem:
        return flow.hold(row, live, "blind", f"{rules.decide(row['total'], None, now, now, []).why} {problem} The next check "
                         "looks again.")
    row["seen"] = max(row.get("seen", 0), seen.spent)
    book.save(row)
    judge(row, live, seen, now)


def judge(row: dict, live: Live, seen: results.Seen, now: dt.datetime) -> None:
    started, cuts = book.when(row.get("started") or row["sent"]), row.setdefault("cuts", {})
    clicks, plays = seen.count("clicks"), seen.count("plays")
    ratio = rules.click_to_play(clicks, plays) if plays else None
    play_note = f", {plays:,} plays ({ratio:.0%} click-to-play)" if ratio is not None else ""
    counts = f"{seen.count('views'):,} views, {clicks:,} clicks{play_note}."
    if seen.empty and not row["seen"]:
        said = f"Roblox has not said yet what it cost. So far {counts}" if seen.count("views") else (
            "There are no numbers yet. They can come a day or two late.")
    else:
        said = f"{money.say(row['seen'])} of {money.say(row['total'])} used, {counts}"
    print(f"Day {(now - started).days + 1} of {row['days']}. {said}")
    if plays and rules.is_click_bait(clicks, plays):
        print(f"WARNING: click-to-play is {ratio:.0%} (under 25%). High-CTR thumbnails may be promising something the store page "
              "or first minute does not deliver. Check playbook/4-launch/store-page.md.")
    ads = [{**ad, "days": seen.days.get(ad["id"], {})} for ad in live.ads]
    just_cut = any(now - book.when(moment) < rules.A_DAY for moment in cuts.values())
    step = rules.decide(row["total"], row["seen"], started, now, ads, just_cut, live.learning)
    if step.do == "stop all":
        flow.stop(row)
        return print(f"DID: ended it. {step.why}")
    if row["state"] == "paused":
        row["why"] = "waits"
        book.save(row)
        return print(PAUSED["waits"].format(go=command(row, "start")))
    if step.do == "pause ad":
        cuts[step.ad] = book.stamp()  # before it is done, so after a crash no second one goes on the same day
        book.save(row)
        campaign.switch_off_ad(row, step.ad)
        print(f"DID: switched off one ad, so the money goes to the better ones. {step.why}")
    else:
        print(f"Nothing to change. {step.why}")


def finish(row: dict, now: dt.datetime) -> None:
    """Once the numbers are final, what was not used goes back to what the person allowed."""
    final = book.final(row)
    if now < final:
        days = book.many(math.ceil((final - now) / dt.timedelta(days=1)), "day")
        return print(f"It has ended. Its numbers are final in about {days}. The first check after that gives back what it did "
                     "not use.")
    seen = results.read(row)
    used, nobody_knows = max(row.get("seen", 0), seen.spent), False
    if seen.empty and row.get("shown") and not used:
        if now < final + SILENT:
            return print("It has ended and was shown, but Roblox says nothing about what it cost. Its money stays set aside "
                         "for now.")
        used, nobody_knows = row["total"], True
    have = money.held(row["mark"])
    counts = min(used, have) if tally.before_anew(row) else used  # a new list: the new yes is not for this one
    more = money.settle(row["mark"], counts, "not used after all" if counts < have else "cost more")
    row.update(state="closed", used=used)
    book.save(row)
    free = f" {money.say(have - used)} is free again." if used < have else ""
    print((f"DONE. Roblox never said what it cost, so all {money.say(used)} count as used" if nobody_knows else
           f"DONE. It cost {money.say(used)} of {money.say(row['total'])}")
          + f": {seen.count('views'):,} views, {seen.count('clicks'):,} clicks.{free}\nBefore another one, see how many "
          "players came from ads, and if players stay: ./ro stats")
    if more:
        print(f"TELL THE PERSON: this campaign cost {money.say(more)} more than you allowed. No new one can start until you "
              "allow more.")


# ---------------------------------------------------------------- pausing and stopping by hand

def pause(slug: str | None) -> int:
    return _each("pause", slug, book.OPEN, _pause_one)


def _pause_one(row: dict) -> None:
    """First the pause itself. It needs only the number, so it also works when nothing about the campaign can be read."""
    row.update(state="asking" if row["state"] == "asking" else "running", why="asked")  # until it is certain that it is paused
    book.note(row)
    if row.get("id"):
        with suppress(flow.StillOn):  # it may have ended. The look below says so, or tries once more
            return flow.hold(row, None, "asked", flow.ASKED)
    flow.meet(row)
    if row["state"] == "asking":
        print("It is not certain yet if it was made. If it was, the next check pauses it.")
    elif row["state"] != "paused":
        print("It does not run any more.")


def stop(slug: str | None) -> int:
    """For good. One that fails never keeps the others running, and ones that our own list does not know count too."""
    try:
        bad = _each("stop", slug, book.OPEN, _stop_one)
    except Exception as problem:  # whatever it is, the person has to hear that something may still run
        bad = 1
        print(web.words(problem))
    if bad:
        print(f"\nNOT EVERYTHING IS CERTAIN TO BE STOPPED. Run this again in a few minutes: ./ro ads stop"
              f"{f' --game {slug}' if slug else ''}\nTELL THE PERSON: I could not stop everything yet. You can do it yourself "
              f"too at {SITE}. What still runs can go on costing money until it ends by itself.")
    elif not slug and store.has_key("roblox-ads"):
        print("\nTELL THE PERSON: all the ads of mine that I could find are stopped. So that nothing new can start either, I can take back the "
              "spending limit: ./ro allow --none")
    return bad


def _stop_one(row: dict) -> None:
    flow.stop(row)
    if row["state"] == "asking":
        raise store.Stop("Nobody knows yet if this campaign was made. If it shows up, the next check ends it: "
                         f"{command(row, 'check')}. It can cost up to {tally.most(row)}.")
    print("STOPPED for good. What it did not use is free again in about three days, after the daily check."
          if row["state"] == "over" else "It was never made, so there is nothing to stop.")


# ---------------------------------------------------------------- one after the other

def _each(verb: str, slug: str | None, states: tuple, do) -> int:
    """Every campaign on its own: a problem with one is said, and the next one still gets its turn."""
    bad = 0
    with store.only_one("ads", wait=150 if verb == "stop" else 20):
        rows, found, woke = [], [], 0
        try:
            bad, woke = _wake(slug)
            rows, found = book.rows(), book.rows(slug, ("over", *states) if verb == "check" else states)
        except store.Stop as problem:
            bad = 1
            print(problem)
        for row in found:
            print(f"\n{row['game']}:")
            try:
                do(row)
            except Exception as problem:  # whatever it is, the campaigns after this one still have to be looked after
                bad = 1
                print(web.words(problem) if isinstance(problem, flow.StillOn) else f"{web.words(problem)} {_to_be_safe(row)}")
        try:
            more = campaign.strays(slug, verb, {row["name"] for row in rows})
        except Exception as problem:
            bad = more = 1
            print(web.words(problem))
        if not (found or woke or more or bad):
            print("No ads of ours run now." if store.has_key("roblox-ads") else
                  "Roblox ads are not connected on this computer, so none were made here. If some run anyway, the person can "
                  f"see and stop them at {SITE}")
    return bad


def _wake(slug: str | None) -> tuple[int, int]:
    """One that was done can be given more days on Roblox's page. Then it is looked after again: ended if it is on, and
    what it cost is counted once more."""
    closed = [row for row in book.rows(slug, ("closed",)) if row.get("id")]
    if not (closed and store.has_key("roblox-ads")):
        return 0, 0
    bad, woken = 0, campaign.woken(closed)
    for row, state, end in woken:
        print(f"\n{row['game']}:\nIt was done, and on Roblox's page it was given more time.")
        row.pop("used", None)
        row.update(state="over", ended=end.isoformat() if end and end < book.now() else book.stamp(),
                   until=end.isoformat() if end else row.get("until"))
        book.note(row)
        if state != "ended":
            try:
                campaign.end(row)
                print("DID: ended it.")
            except store.Stop as problem:
                bad = 1
                print(f"COULD NOT END IT: {problem} TELL THE PERSON: end it yourself at {SITE}")
        with suppress(store.Stop):
            tally.count_again(row)
    return bad, len(woken)


def _to_be_safe(row: dict) -> str:
    """Nobody can look after what cannot be read, so it does not run meanwhile."""
    if row.get("id") and row["state"] in book.OPEN:
        try:
            campaign.pause(row)
        except Exception as problem:
            return (f"It could not be paused either. {web.words(problem)} It can cost up to {tally.most(row)}. "
                    f"TELL THE PERSON: you can pause it yourself at {SITE}")
        if row["state"] != "paused":
            row.update(state="paused", why=row.get("why") or "blind")
        with suppress(store.Stop):
            book.note(row)
        return "DID: paused it, to be safe. The next check looks again."
    return f"It can cost up to {tally.most(row)}."
