"""The suggested campaign and why. It asks Roblox for advice, a forecast and a price. It changes nothing and buys nothing.

What it showed last is kept (book.py), and `row` makes the campaign out of exactly that. So nothing can ever start with an
amount or for a time that the person did not see.
"""

from __future__ import annotations

import datetime as dt
import re
import sys

from .. import limits, store
from ..roblox import state
from . import book, campaign, money, ready, roblox, rules, tally, web

LATER = dt.timedelta(hours=2)  # a campaign starts and ends a little later than counted from now
WEEK = dt.timedelta(days=7)  # so long a plan counts after it was shown


def make(slug: str, found: dict, budget: int | None = None, days: int | None = None, goal: str = campaign.GOAL) -> dict:
    """The plan. {} when something is missing that has to come first."""
    if not (found["account"] and found["pictures"] and found["least"]):
        return {}
    goal = campaign.goal_code(goal)
    asks = {"objective": goal, "targetUniverseId": found["universe"]}
    advice = roblox.call("advice", body={"campaignContext": asks})
    options = sorted(money.from_micros(one) for one in advice.get("budgetOptionsMicros") or [])
    daily, room = max(found["least"], options[0] if options else 0), days_left(found["room"])
    total, length = rules.size(found["least"], daily, money.left(), room, budget, days)
    if not total:
        raise store.Stop(too_small(slug, found["least"], room, budget, days))
    return {"universe": found["universe"], "account": found["account"], "pictures": found["pictures"], "total": total,
            "days": length, "options": options, "asks": asks, "goal": goal,
            **({"video": found["video"]} if found.get("video") else {})}


# ---------------------------------------------------------------- from the plan to the campaign

def agreed(slug: str, game: dict, budget: int | None, days: int | None, goal: str | None = None) -> dict:
    """The last plan that was shown for this game. It has to be the one that is meant, and each one is for one ad."""
    seen, asked = book.last_plan(slug), {"total": budget, "days": days, "goal": goal}
    if not seen.get("total") or seen["universe"] != str(game.get("universeId") or ""):
        raise store.Stop(f"Not started. An ad only starts from a plan that the person saw, and there is none for "
                         f"{game.get('name') or slug}. Show them one first: {line('plan', slug, asked)}")
    if any(row.get("plan") == seen["mark"] for row in book.rows()):
        raise store.Stop("Not started. An ad was made from the last plan already, and each plan is for one ad. Show the person "
                         f"a new one first: {line('plan', slug, asked)}")
    seen_goal = seen.get("goal", campaign.GOAL)
    if budget not in (None, seen["total"]) or days not in (None, seen["days"]) or goal not in (None, seen_goal):
        raise store.Stop(f"Not started. The person saw a plan for {money.say(seen['total'])} in "
                         f"{book.many(seen['days'], 'day')}, and these are other numbers. Show them those first: "
                         f"{line('plan', slug, asked)}\nOr start what they saw: {line('start', slug, seen)}")
    return seen


def row(slug: str, game: dict, budget: int | None, days: int | None, goal: str | None = None) -> tuple[dict, str]:
    """(the campaign, what the person should hear) for flow.start. It has the amount and the days that the person saw last,
    never what is allowed or what Roblox suggests by now. Everything is there, and Roblox says it would take it."""
    seen = agreed(slug, game, budget, days, goal)
    seen_goal = seen.get("goal", campaign.GOAL)
    found = ready.look(slug, game, seen_goal)
    if abs(book.age(seen["shown"])) > WEEK:  # Roblox has answered, so this is by its clock
        raise store.Stop(f"Not started. The plan is older than {WEEK.days} days, and prices change. Show it to the person "
                         f"again: {line('plan', slug, seen)}")
    ready.nothing_missing(found)
    plan = make(slug, found, seen["total"], seen["days"], seen_goal)
    if money.left() < plan["total"]:  # said before anything is written down. The lock itself is in limits.py
        raise store.Stop(f"Not started. It could cost {money.say(plan['total'])}, and only {money.say(money.left())} is left "
                         f"of what the person allowed. What to ask them: {line('plan', slug, plan)}")
    made = {**campaign.new_row(slug, game, plan), "plan": seen["mark"]}
    problems = refusals(made)
    if problems:
        raise store.Stop("Not started. Roblox would not take this campaign:\n" + "\n".join(problems))
    last = book.now() + dt.timedelta(days=plan["days"])
    return made, (
        f"ads for {made['game']} run inside Roblox for {book.many(plan['days'], 'day')}, until about {last:%d %B %Y}. They "
        f"show {book.many(len(plan['pictures']), 'picture')} of the game to other players. The most this can cost is "
        f"{money.say(plan['total'])}, and it comes out of the ad credit you bought. Then they stop by themselves.")


# ---------------------------------------------------------------- what fits

def days_left(most: int) -> int:
    """How many days fit before the person's yes ends. Without a yes, as many as Roblox takes."""
    ends = money.ends()
    if not ends or money.left() <= 0:
        return most
    return min(most, max(0, int((ends - book.now() - LATER) / dt.timedelta(days=1))))


def too_small(slug: str, least: int, room: int, budget: int | None, days: int | None) -> str:
    """Why no campaign fits, and the plan that would."""
    if room < 1:
        return "The person's yes ends too soon for even one day of ads. Ask for a later last day: ./ro allow"
    if days is not None and not 1 <= days <= room:
        return (f"Choose 1 to {room} days. A campaign has to end before the person's yes does. For example: "
                f"{line('plan', slug, {'days': min(rules.FIRST_DAYS, room)})}")
    pays = (budget or 0) // least
    if pays < 1:
        first = min(rules.FIRST_DAYS, room)
        return (f"{money.say(budget or 0)} is not enough for one day, because that costs at least {money.say(least)}. The "
                f"smallest test that makes sense is {money.say(least * first)} for {book.many(first, 'day')}: "
                f"{line('plan', slug, {'total': least * first, 'days': first})}")
    return (f"{money.say(budget or 0)} is not enough for {book.many(days or 1, 'day')}. One day costs at least "
            f"{money.say(least)}, so it pays for {book.many(pays, 'day')} at most: "
            f"{line('plan', slug, {'total': budget, 'days': min(pays, room)})}")


# ---------------------------------------------------------------- what Roblox says about it

def refusals(made: dict) -> list[str]:
    """What Roblox would say to this campaign. This makes nothing."""
    said = roblox.call("try", body=made["body"])
    if said.get("valid") is True:
        return []
    rows = [one for one in said.get("errors") or [] if isinstance(one, dict)]
    return [f'- Roblox says: "{_quote(one)}"' + roblox.fix_it(one.get("actionUrl")) for one in rows] or [
        "- Roblox gives no reason."]


def _quote(one: dict) -> str:
    return web.quote(f"{one.get('message') or ''} {one.get('remediation') or ''}")


def plays(plan: dict) -> str:
    """Roblox's own guess, or nothing. It is never filled in from anywhere else."""
    try:
        said = roblox.call("estimate", body={
            "campaignContext": plan["asks"], "forecastInput": {"budget": {"amountMicroUsd": money.to_micros(plan["total"])}},
            "forecastScope": {"budgetType": "LIFETIME", "durationInDays": plan["days"]}})
        few, many = (int(said["outcome"]["lifetimeValueRange"][end]) for end in ("lowerBound", "upperBound"))
        return f"{few:,} to {many:,} plays"
    except (web.Refused, KeyError, TypeError, ValueError):
        return ""


def credit(found: dict, total: int) -> tuple[str, int]:
    """(in words, how many Robux) for the ad credit that is missing for this. Roblox works it out, and nothing is bought.
    0 Robux: nothing is missing, or Roblox did not say."""
    have, said = max(0, found["credit"] or 0), {}
    if have >= total:
        return f"There is {money.say(have)}, so nothing has to be bought", 0
    lack = -(-(total - have) // 100) * 100  # whole ones, because Roblox asks how many ad credits: one is one dollar
    more = f"There is {money.say(have)}. {money.say(lack)} more costs "
    try:
        said = roblox.call("price of credit", {"account": found["account"]},
                           body={"adCreditAmountMicros": money.to_micros(lack)})
    except web.Refused:
        pass
    if not re.fullmatch(r"[1-9][0-9]{0,11}", str(said.get("robuxAmount"))):
        return more + "Robux. Roblox shows how many before anybody presses Buy", 0
    robux, no = int(said["robuxAmount"]), _quote(said.get("reason") or {})
    return f"{more}{robux:,} Robux right now, Roblox says" + (f'. It also says: "{no}"' if no else ""), robux


# ---------------------------------------------------------------- showing it

def show(slug: str, game: dict, budget: int | None, days: int | None, goal: str = campaign.GOAL) -> int:
    goal = campaign.goal_code(goal)
    label = campaign.GOAL_LABELS[goal]
    found, name = ready.look(slug, game, goal), game.get("name") or slug
    plan = make(slug, found, budget, days, goal)
    if not plan:
        ready.show(name, found)
        print(f"\nWHAT IT WOULD COST\n{_smallest(found['least'] or ready.GUIDE)} {_least(found)}")
        return 1
    (buying, robux), guess, total = credit(found, plan["total"]), plays(plan), money.say(plan["total"])
    video_line = f"  video      PREVIEW_VIDEO asset {plan['video']['assetId']}\n" if plan.get("video") else ""
    print(f"A PLAN for {name}. Nothing was bought, made or changed.\n"
          f"  goal       the most players for the money. Roblox calls it \"{label}\"\n"
          f"  most cost  {total} for " + ("1 day\n" if plan["days"] == 1 else f"all {plan['days']} days together, about "
                                          f"{money.say(plan['total'] // plan['days'])} a day\n") +
          f"  paid with  ad credit, and nothing else. It never tops itself up\n"
          f"  ad credit  {buying}\n"
          f"  pictures   {len(plan['pictures'])}. Roblox shows them to different players, and the daily check switches off a "
          "clearly bad one\n" + video_line +
          f"  forecast   " + (f"{guess}. That is Roblox's own guess and no promise" if guess else
                              "Roblox gives none for this game right now"))
    print("\nWHY\n" + "\n".join(f"- {reason}" for reason in _why(found, plan, budget)))
    small = {**plan, "days": rules.FIRST_DAYS, "total": found["least"] * rules.FIRST_DAYS}
    if plan["days"] >= small["days"] and plan["total"] > small["total"]:
        guess = plays(small)
        print(f"\nWITH LESS MONEY\n{_smallest(found['least'])}" + (f" Roblox's own guess is {guess}." if guess else "")
              + f" {credit(found, small['total'])[0]}.\nSee it: {line('plan', slug, small)}")
    first = [one for one in found["missing"] if one["stops"] and not one.get("yes")]  # the yes is asked for by itself
    problems = [] if first else refusals(campaign.new_row(slug, game, plan))
    free = max(0, money.left() - tally.uncounted())  # what a damaged list lost is set aside again before anything starts
    better, asks = [one for one in found["missing"] if not one["stops"]], free < plan["total"]
    if better:
        print(f"\n{ready.BETTER}\n" + "\n".join(f"- {one['do']} {one['how']}" for one in better))
    if asks:
        state.save(slug, game, adsAsked=store.today())
        price = f". What still has to be bought costs {robux:,} Robux right now, Roblox says" if robux else ""
        print(question(f"Roblox ads for {name}: more players (goal {label}), {book.many(plan['days'], 'day')}, paid with ad "
                       f"credit{price}", plan))
    if first or problems:
        print(f"\n{'THEN' if asks else 'FIRST'}\n" + "\n".join([f"- {one['do']} {one['how']}" for one in first] + problems))
    sys.stdout.flush()  # it stops here when nobody reads this any more
    book.keep_plan(slug, money.new_mark(), plan)  # only now, when all of it was shown
    print(f"\n{'AFTER THAT' if first or problems or asks else 'NEXT'}: "
          + ("" if asks else "Tell the person what this can cost and for how long. Only when they want exactly this: ")
          + line("start", slug, plan))
    return 0


def line(verb: str, slug: str, size: dict) -> str:
    """The command for exactly this size, or for as much of it as somebody said."""
    amount = ("--budget", f"{size['total'] / 100:.2f}") if size.get("total") else ()
    goal = ("--goal", "long-plays") if size.get("goal") == "LONG_PLAYS" else ()
    return state.command("ads", verb, "--game", slug, *amount, *(("--days", size["days"]) if size.get("days") else ()), *goal)


def question(purpose: str, plan: dict) -> str:
    """How to ask when not enough is allowed: for this plan and no more. What was used before counts in the same total."""
    lost = tally.uncounted()
    until = dt.date.today() + dt.timedelta(days=min(plan["days"] + 7, 90))
    amount = limits.spent("usd") + (lost + plan["total"]) / 100
    ask = state.command("allow", "--usd", f"{amount:.2f}", "--until", until, "--for", purpose)
    return (f"\nFIRST A YES\nNothing should be bought or started before the person allows it on their own page. "
            f"{money.say(max(0, money.left() - lost))} is left now. Tell them the plan in one or two sentences, and that it is a test: all of "
            f"the money can be gone without it helping. If they still like it:\n{ask}")


def _why(found: dict, plan: dict, budget: int | None) -> list[str]:
    options, out = plan["options"], [_least(found)]
    if options:
        out.append(f"For this game it suggests {' or '.join(money.say(one) for one in options)} a day. "
                   + ("You chose the amount." if budget is not None else "This is a first test, so it stays at the low end."))
    if (found["credit"] or 0) < plan["total"]:
        out.append("Robux that became ad credit never come back, and it only pays for ads. The ads stop when it is used up.")
    return [*out, "The numbers of single days jump around, most of all at the start, and each day needs two more days until "
            f"its numbers are final. {book.many(plan['days'], 'day')} {_teaches(plan['days'])}."]


def _least(found: dict) -> str:
    if found["least"] and not found["guess"]:
        return f"{money.say(found['least'])} a day is the least Roblox takes."
    return f"{money.say(ready.GUIDE)} a day is the least in Roblox's own guide." + (
        " It gives no number for this game right now." if found["least"] else
        " The number for this game, and what that is in Robux, can be read when the ads account is connected.")


def _smallest(least: int) -> str:
    """For somebody with little money."""
    return (f"{money.say(least * rules.FIRST_DAYS)} for {rules.FIRST_DAYS} days is the smallest test that makes sense. It "
            f"{_teaches(rules.FIRST_DAYS)}.")


def _teaches(days: int) -> str:
    """What a campaign of this length can show."""
    if days < rules.FIRST_DAYS:
        return (f"{'is' if days == 1 else 'are'} too short to learn much. {rules.FIRST_DAYS} days is the least that makes "
                "sense")
    return ("leave time to learn from them" if days >= rules.USUAL_DAYS else
            "can show if people click, but not which picture is best")
