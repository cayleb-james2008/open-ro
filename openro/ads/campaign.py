"""One campaign on Roblox: make it, find it again, switch it. flow.py and daily.py decide when."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field

from .. import store
from . import book, money, roblox, web

SITE = "https://create.roblox.com/advertise"  # where a person can do the same by hand
SOON = dt.timedelta(minutes=10)  # Roblox takes no start in the past, and a lost request may have to be sent again
GOAL = "PLAYS"  # "All plays" on Roblox's own page
GOALS = {"plays": "PLAYS", "long-plays": "LONG_PLAYS"}
GOAL_LABELS = {"PLAYS": "All plays", "LONG_PLAYS": "Long plays"}
ENDED = {"COMPLETED", "EXPIRED", "CANCELLED"}
REFUSED = {
    "MODERATED": "Roblox refused it, because something in it breaks its rules.",
    "CLICK_BAIT": "Roblox refused it, because a picture promises something the game does not have.",
    "GAME_FILTERED": "Roblox does not allow ads for this game.",
    "PRIVATE": "Nobody can see it, because the game is not public.",
    "PLACE_JOIN_RESTRICTED": "Nobody can see it, because not everybody may join the game.",
}
NO_CREDIT = "The ad credit is used up, so nothing is shown and nothing more can be charged."
NOT_THEIRS = ("UNIVERSE_NOT_ADVERTISABLE", "BILLING_ACCOUNT_REQUIRED")  # then nothing can have been made there with this key


class NotMade(store.Stop):
    """A clear no to a new campaign: nothing is there that could run. Only this frees the money. Other problems keep it."""


@dataclass
class Live:
    """What Roblox says about one campaign right now."""
    id: str
    state: str  # "on", "off" or "ended"
    ads: list = field(default_factory=list)  # each {"id", "what", "on"}
    wrong: list = field(default_factory=list)  # every way it differs from what was asked for
    notes: list = field(default_factory=list)  # what else is worth saying, in plain words
    ends: dt.datetime | None = None
    refused: bool = False  # all of its pictures, so nobody sees it
    shown: bool = False  # may anybody have seen it?
    learning: bool = False
    budget: int = 0  # cents, as Roblox has it now. 0 when it cannot be read


# ---------------------------------------------------------------- making it

def goal_code(goal: str | None = None) -> str:
    """Map CLI goal name ('plays'/'long-plays') or API objective to Roblox objective code."""
    if not goal:
        return GOAL
    if goal in GOALS:
        return GOALS[goal]
    if goal in GOAL_LABELS:
        return goal
    raise store.Stop(f"Unknown ad goal: {goal}. Choose plays or long-plays.")


def new_row(slug: str, game: dict, plan: dict) -> dict:
    """The campaign as it goes into our list, with the exact request that makes it."""
    mark, goal = money.new_mark(), goal_code(plan.get("goal"))
    row = {"mark": mark, "slug": slug, "game": game.get("name") or slug, "state": "asking", "why": "", "made": book.stamp(),
           "sent": None, "id": "", "name": book.name(slug, mark), "total": plan["total"], "days": plan["days"],
           "universe": plan["universe"], **({"goal": goal} if goal != GOAL else {})}
    row["body"] = {
        "idempotencyKey": str(uuid.uuid4()), "name": row["name"], "objective": goal, "paymentType": "ADS_CREDIT",
        "billingAccountId": plan["account"], "targetUniverseId": plan["universe"], "creativeAssetIds": plan["pictures"],
        "budget": {"type": "LIFETIME", "amountMicros": money.to_micros(plan["total"])},
        "schedule": {"startTime": f"{book.now() + SOON:%Y-%m-%dT%H:%M:%SZ}", "durationInDays": plan["days"]},
        "autoReloadAdCreditEnabled": False, **({"video": plan["video"]} if plan.get("video") else {})}
    return row


def make(row: dict) -> Live:
    """The campaign on Roblox. Sending it twice is safe: for 24 hours Roblox answers the same request with the same one."""
    again = bool(row.get("sent"))
    if not again:
        row["sent"] = book.stamp()
        book.save(row)
    try:
        row["id"] = str(roblox.call("make", body=row["body"], mark=row["mark"]).get("id") or "")
        book.save(row)
    except web.Refused as no:
        # After an earlier run this says nothing about the request from then. "This is wrong" does, because Roblox would
        # have answered with the campaign from then.
        if not again or (no.status == 400 and find(row) is None):
            raise NotMade(str(no)) from None
    except web.Unsure:
        pass
    found = find(row)  # read it back: what counts is what is there, not what was sent
    if not found:
        raise web.Unsure("Roblox did not say if the campaign was made.")
    return found


# ---------------------------------------------------------------- finding it

def find(row: dict) -> Live | None:
    if row.get("id"):
        try:
            found = roblox.call("campaign", {"campaign": row["id"]})
        except web.Refused as no:
            if no.status == 404:
                return None
            raise
    else:
        found = next((one for one in _every(row["universe"]) if one.get("name") == row["name"]), None)
    if not found:
        return None
    return _live(row, found, roblox.pages("ads", "ads", {"campaign": found.get("id")}, {"maxPageSize": 100}))


def _every(universe=None) -> list[dict]:
    """The campaigns for one game, whoever pays. Without a game: the ones in the person's own ads account."""
    return roblox.pages("campaigns", "campaigns", query={"maxPageSize": 100,
                                                         **({"targetUniverseIds": universe} if universe else {})})


def _moment(text) -> dt.datetime | None:
    try:
        return book.when(text)
    except ValueError:
        return None


def _state(found: dict) -> str:
    if found.get("status") == "CANCELLED" or ENDED & set(found.get("deliveryStatusReasons") or []):
        return "ended"
    return "off" if found.get("status") == "PAUSED" else "on"


def _live(row: dict, found: dict, ads: list[dict]) -> Live:
    reasons, refused = set(found.get("deliveryStatusReasons") or []), [ad for ad in ads if ad.get("reviewStatus") == "REJECTED"]
    notes = [words for code, words in REFUSED.items() if code in reasons]
    if found.get("deliveryStatus") == "IN_REVIEW":
        notes.append("Roblox is still checking it. That takes up to a day.")
    if "INSUFFICIENT_AD_CREDIT" in reasons:
        notes.append(NO_CREDIT)
    if "QPP_AUTO_PAUSED" in reasons:
        notes.append(f"Roblox paused it by itself. The person can see why at {SITE}")
    for ad in refused:
        issues = ad.get("reviewIssues")
        issue = next((one for one in issues if isinstance(one, dict)), {}) if isinstance(issues, list) else {}
        notes.append(f"Roblox refused picture {ad.get('creativeAssetId')}"
                     + (f'. It said: "{web.quote(issue.get("message"))}"' if issue.get("message") else ""))
    return Live(
        id=str(found.get("id") or ""), state=_state(found), wrong=_wrong(row, found), notes=notes,
        ads=[{"id": str(ad.get("id")), "what": f"picture {ad.get('creativeAssetId')}", "on": ad.get("status") == "ACTIVE"
              and ad.get("reviewStatus") != "REJECTED"} for ad in ads if ad.get("status") != "REMOVED"],
        ends=_moment((found.get("schedule") or {}).get("endTime")), learning="LEARNING" in reasons,
        refused=found.get("deliveryStatus") == "REJECTED" or bool(ads and len(refused) == len(ads)),
        shown=found.get("deliveryStatus") == "SERVING" or any(ad.get("reviewStatus") == "APPROVED" for ad in ads),
        budget=_budget(found))


def _budget(found: dict) -> int:
    try:
        return money.from_micros((found.get("budget") or {}).get("amountMicros"))
    except money.Odd:
        return 0


def _wrong(row: dict, found: dict) -> list[str]:
    """Every way the campaign there differs from the one that was asked for, as far as it matters for the money.

    More money or more days than planned is never fine. Later on a person may lower the budget or add a picture on Roblox's
    page. That is fine, so only until it was accepted once does all of it have to match.
    """
    asked, budget, end = row["body"], found.get("budget") or {}, _moment((found.get("schedule") or {}).get("endTime"))
    new, out = not row.get("started"), []
    try:
        total = money.from_micros(budget.get("amountMicros"))
        if total > row["total"] or (new and total != row["total"]):
            out.append(f"its budget is {money.say(total)}, not {money.say(row['total'])}")
    except money.Odd:
        out.append("its budget cannot be read")
    if budget.get("type") != "LIFETIME":
        out.append("its budget is for every single day, not for all days together")
    if not end:
        out.append("it has no end date that can be read")
    elif end > book.when(asked["schedule"]["startTime"]) + dt.timedelta(days=row["days"] + 1):
        out.append(f"it runs until {end:%d %B %Y}, longer than {book.many(row['days'], 'day')}")
    if found.get("paymentType") != "ADS_CREDIT":
        out.append("it is not paid with ad credit")
    if found.get("autoReloadAdCreditEnabled"):
        out.append("it buys new ad credit by itself")
    if str(found.get("targetUniverseId")) != row["universe"]:
        out.append("it is for another game")
    if new and found.get("billingAccountId") != asked["billingAccountId"]:
        out.append("another account pays for it")
    if new and found.get("objective") != asked["objective"]:
        out.append("it has another goal")
    if new and set(found.get("creativeAssetIds") or []) != set(asked["creativeAssetIds"]):
        out.append("it shows other pictures")
    return out


# ---------------------------------------------------------------- switching it

def go_on(row: dict) -> None:
    roblox.call("switch", {"campaign": row["id"]}, body={"status": "ACTIVE"}, mark=row["mark"], total=row["total"])


def pause(row: dict) -> None:
    _off(row, "PAUSED")


def end(row: dict) -> None:
    _off(row, "CANCELLED")


def _off(row: dict, status: str) -> None:
    """These need only the number of the campaign, so they work when nothing else about it can be read."""
    if roblox.call("switch", {"campaign": row["id"]}, body={"status": status}).get("status") != status:
        raise web.Unsure("Roblox did not confirm that it is off.")


def switch_off_ad(row: dict, ad: str) -> None:
    roblox.call("switch ad", {"campaign": row["id"], "ad": ad}, body={"status": "PAUSED"})


# ---------------------------------------------------------------- the ones that our own list does not know

def unknown() -> list[str]:
    """Campaigns of ours, for any game, that are on and that nothing here looks after: our list can get lost, another
    computer can have made them, or one that was done was given more days on Roblox's page."""
    known = {one["name"] for one in book.rows() if one["state"] != "closed"}
    there, bad = _look_everywhere(None)
    if bad:
        raise web.Refused("\n".join(dict.fromkeys(bad)))
    found = (str(one.get("name")) for one in there.values() if _state(one) == "on")
    return [name for name in found if book.OURS.fullmatch(name) and name not in known]


def woken(closed: list[dict]) -> list[tuple[dict, str, dt.datetime | None]]:
    """Of the campaigns that were done: the ones that were given more days since, as (row, state now, last moment now)."""
    by_name, out = {row["name"]: row for row in closed}, []
    for one in _look_everywhere(None)[0].values():
        row = by_name.get(one.get("name"))
        if row:
            state, end = _state(one), _moment((one.get("schedule") or {}).get("endTime"))
            later = end and row.get("until") and end > book.when(row["until"]) + dt.timedelta(hours=1)
            if state != "ended" or later:
                out.append((row, state, end))
    return out


def strays(slug: str | None, verb: str, known: set) -> int:
    """Look by name too, because our own list can get lost, and another computer can have made some.

    "stop" ends all of ours, "pause" pauses them, and "check" pauses those that are not in the list, because nobody looks
    after them here. The person's own ones are only named. Returns how many it found.
    """
    if not store.has_key("roblox-ads"):
        return 0
    (there, bad), count = _look_everywhere(slug), 0
    for number, one in there.items():
        name, state = web.quote(one.get("name")), _state(one)
        ours = book.OURS.fullmatch(name)
        if not ours:
            if state == "on" and verb != "check":
                count += 1
                print(f'LEFT ALONE: the campaign "{name}" was not made here. The person can stop it at {SITE}')
            continue
        if state == "ended" or (state == "off" and verb != "stop") or (verb == "check" and name in known):
            continue
        count += 1
        try:
            (end if verb == "stop" else pause)({"id": number})
            print(f"{'STOPPED for good' if verb == 'stop' else 'DID: paused'}: {name}." + ("" if name in known else
                  " It is not in the list on this computer, so nobody looks after it here."
                  + ("" if verb == "stop" else f" End it for good: ./ro ads stop --game {ours[1]}")))
        except Exception as problem:  # when everything has to stop, nothing may keep the next one running
            bad.append(f"{name}: {web.words(problem)}")
    if bad:
        raise store.Stop("\n".join(dict.fromkeys(bad)))
    return count


def _look_everywhere(slug: str | None) -> tuple[dict, list]:
    """(every campaign for the games in this folder, by number; what went wrong). Without a game it also looks at
    everything in the person's own ads account, because the folder of a game can be gone too, or be on another computer.
    Then only the name of a campaign says which game it is for."""
    there, places, bad = {}, [], []
    try:
        games = [book.game(slug)] if slug else store.games().values()
        places = [game["universeId"] for game in games if game.get("universeId")]
    except store.Stop as problem:
        bad.append(str(problem))
    for universe in places if places and slug else [*places, None]:
        try:
            there.update({one.get("id"): one for one in _every(universe)
                          if universe or not slug or str(one.get("name")).startswith(f"Open-Ro {slug} ")})
        except store.Stop as problem:
            if getattr(problem, "reason", "") not in NOT_THEIRS:
                bad.append(str(problem))
    return there, bad
