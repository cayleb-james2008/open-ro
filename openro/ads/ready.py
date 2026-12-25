"""What is missing before ads can run, each with who does it and how. This only looks."""

from __future__ import annotations

from .. import store
from ..roblox import state
from . import book, money, roblox, rules, web

GOOD_PICTURES = 5  # so the daily rules have something to compare
GOOD_WORDS = 100  # letters in a description that really says what the game is
GUIDE = 500  # cents a day, the least in the example of Roblox's own guide. Only for when Roblox gives no number itself
STEPS, BUYING, SUPPORT = "./ro clicks roblox-ads", "./ro clicks roblox-credit", "https://www.roblox.com/support"
BETTER = "WOULD MAKE THE ADS WORK BETTER"


def need(who: str, do: str, how: str, stops: bool = True) -> dict:
    """`stops` is False for what only makes the ads work better."""
    return {"who": who, "do": do, "how": how, "stops": stops}


def look(slug: str, game: dict, goal: str = "PLAYS") -> dict:
    """Everything Roblox says about advertising this game."""
    found: dict = {"missing": _worth_it(slug), "credit": None, "account": "", "least": 0, "guess": False, "pictures": [],
                   "video": None, "goal": goal, "room": roblox.LONGEST, "universe": str(game.get("universeId") or ""),
                   "public": None}
    _look(game, found)
    if found["public"] is not None and book.is_closed(slug) is found["public"]:  # the last look at the game is out of date
        state.save(slug, game, page={"public": found["public"]})
    return found


def _worth_it(slug: str) -> list[dict]:
    """An ad only brings people to the door. This stops nothing, because the person decides."""
    fine = rules.liked(book.numbers(slug))
    if fine is None:
        return [need("agent", "Find out if players like the game. Nobody knows yet, and one who leaves at once costs as much "
                     "as one who stays.", "./ro stats", stops=False)]
    return [] if fine else [need("agent", "Make players stay longer and come back first. Similar games are better at that, and "
                                 "one who leaves at once costs as much as one who stays.", "playbook/5-grow/updates-and-numbers.md",
                                 stops=False)]


def _look(game: dict, found: dict) -> None:
    missing, universe = found["missing"], found["universe"]
    if not universe:
        return missing.append(need("agent", "Put the game on Roblox first.", "./ro publish"))
    if not store.has_key("roblox-ads"):
        return missing.append(need("person", "Connect your Roblox ads account. The page shows how to open one. Nothing is "
                                   "bought there.", "./ro connect roblox-ads"))
    try:
        options = roblox.call("options", query={"universeId": universe})
    except web.Refused as no:
        if no.reason != "UNIVERSE_NOT_ADVERTISABLE":
            raise
        return missing.append(_not_theirs())
    allowed, goal = options.get("eligibility") or {}, _named(options.get("objectiveOptions"), "objective", found["goal"])
    if "NO_PERMISSION" in (allowed.get("reasons") or []):
        return missing.append(_not_theirs())
    if not allowed.get("eligible") or not goal.get("available"):
        said = " ".join(f"{one.get('message') or ''} {one.get('remediation') or ''}" for one in
                        (allowed.get("details") or []) + (goal.get("unavailableReasons") or []))
        missing.append(need("person", f'Roblox does not allow ads for this game now. It says: "{web.quote(said)}"',
                            "https://create.roblox.com/advertise"))
    whole = _named(options.get("budgetConstraints"), "budgetType", "LIFETIME")
    live = money.from_micros(whole.get("minimumAmountMicros") or "0")
    found["least"], found["guess"] = (live, False) if live > 0 else (GUIDE, True)
    found["room"] = min(roblox.LONGEST, int(whole.get("maximumDurationInDays") or roblox.LONGEST))
    accounts = options.get("billingAccounts") or []
    if not accounts:
        missing.append(need("person", "Open the Roblox ads account. It is free.", STEPS))
    if money.left() < found["least"]:  # before everything that has to be paid: Robux never come back from ad credit
        missing.append({**need("person", "Say how much may be spent. That takes your yes on the allow page, also when it is paid with ad "
                               f"credit. {money.say(money.left())} is left, and one day costs at least "
                               f"{money.say(found['least'])}.", "./ro ads plan (it prints the question to ask)"), "yes": True})
    if accounts:
        _pictures(_account(accounts, found), options.get("creativeRequirements") or {}, found)
    _page(game, found)


def _not_theirs() -> dict:
    return need("person", "Make the ads key with the Roblox account that owns this game. The account behind this key may not "
                "advertise it, and Open-Ro only advertises your own games.", "./ro connect roblox-ads --again")


def _named(rows, field: str, value: str) -> dict:
    return next((row for row in rows or [] if row.get(field) == value), {})


def _account(accounts: list[dict], found: dict) -> dict:
    """The first ads account that can pay with ad credit bought before. No other way of paying is ever used."""
    paying = next((one for one in accounts if "ADS_CREDIT" in (one.get("paymentTypes") or [])), None)
    account = paying or accounts[0]
    found["account"] = account["id"]
    found["credit"] = money.from_micros(roblox.call("account", {"account": account["id"]}).get("adCreditBalanceMicros") or "0")
    if account.get("paymentStatus") == "DISABLED":
        found["missing"].append(need("person", "Roblox has switched this ads account off. Ask Roblox support why.", SUPPORT))
    elif not paying:
        found["missing"].append(need("person", "Buy ad credit, as much as the plan says. There is "
                                     f"{money.say(max(0, found['credit']))} now, and one day costs at least "
                                     f"{money.say(found['least'])}.", BUYING))
    return account


def _pictures(account: dict, asked: dict, found: dict) -> None:
    """First the pictures on the game's page, then the ones in the ads library. Refused ones are left out."""
    page = roblox.call("page pictures", {"game": found["universe"]}).get("data") or []
    group = (account.get("creator") or {}).get("groupId")
    library = roblox.pages("pictures", "creatives", query={"universeId": found["universe"], "isArchived": "false",
                                                           "maxPageSize": 500, **({"groupId": group} if group else {})})
    refused = {str(one.get("assetId")) for one in library if one.get("moderationStatus") == "REJECTED" or one.get("isArchived")}
    every = [str(one.get("imageId")) for one in page if one.get("assetType") == "Image" and one.get("approved")]
    every += [str(one.get("assetId")) for one in library]
    found["pictures"] = [one for one in dict.fromkeys(every) if one.isdigit() and one not in refused][
        :int(asked.get("maximumCount") or 1)]
    videos = [str(one.get("assetId")) for one in library
              if (one.get("creativeType") == "PREVIEW_VIDEO" or one.get("assetType") == "Video")
              and one.get("moderationStatus") != "REJECTED" and not one.get("isArchived")
              and str(one.get("assetId") or "").isdigit()]
    if videos:
        found["video"] = {"creativeType": "PREVIEW_VIDEO", "assetId": videos[0]}
    count, fewest = len(found["pictures"]), int(asked.get("minimumCount") or 1)
    if count < fewest:
        found["missing"].append(need("agent", f"Put at least {fewest} picture{'s' if fewest > 1 else ''} on the game's page. "
                                     "The ads show them.", "./ro page picture thumbnail FILE FILE"))
    elif count < GOOD_PICTURES:
        found["missing"].append(need("agent", f"There {'is 1 picture' if count == 1 else f'are {count} pictures'}. With "
                                     f"{GOOD_PICTURES} different ones the ads can find out which one works.",
                                     "./ro page picture thumbnail FILE FILE", stops=False))


def _page(game: dict, found: dict) -> None:
    """An ad only brings people to the page. What they see there decides if they play."""
    known, add = game.get("page") or {}, found["missing"].append
    try:
        public = found["public"] = roblox.call("game", {"game": found["universe"]}).get("visibility") == "PUBLIC"
    except web.Refused as no:
        if no.status not in (401, 403):  # the ads key may not be allowed to look; then the last look at the page counts
            raise
        public = known.get("public")
    if public is None:
        add(need("agent", "Look if the game is public. Roblox refuses ads for one that is not.", "./ro page show", stops=False))
    elif not public:
        add(need("person", "Open the game to everyone. Roblox refuses ads for a game that is not public.",
                 "./ro clicks release"))
    page = next(iter(roblox.call("page", query={"universeIds": found["universe"]}).get("data") or []), {})
    if len(page.get("description") or "") < GOOD_WORDS:
        add(need("agent", "Write a better description. People who click an ad read it before they play.",
                 "./ro page set --description-file FILE", stops=False))
    if known.get("icon") is False:
        add(need("agent", "Make an icon. Without one the page looks unfinished.", "./ro page picture icon FILE", stops=False))


# ---------------------------------------------------------------- saying it

def nothing_missing(found: dict) -> None:
    """No campaign starts while something it needs is not there."""
    stops = [one for one in found["missing"] if one["stops"]]
    if stops:
        raise store.Stop("Not started. This has to come first:\n" + "\n".join(
            f"- {'THE PERSON' if one['who'] == 'person' else 'YOU'}: {one['do']}\n  how: {one['how']}" for one in stops))


def show(name: str, found: dict) -> int:
    stops, better = ([one for one in found["missing"] if one["stops"] is stop] for stop in (True, False))
    print(f"Roblox ads for {name}: " + ("everything that is needed is there." if not stops else
                                        f"{len(stops)} thing{'s are' if len(stops) > 1 else ' is'} missing."))
    if found["credit"] is not None:
        print(f"Ad credit in the account: {money.say(max(0, found['credit']))}")
    for heading, rows in (("MISSING", stops), (BETTER, better)):
        if rows:
            print(f"\n{heading}")
        for number, one in enumerate(rows, 1):
            print(f"{number}. {'THE PERSON' if one['who'] == 'person' else 'YOU'}: {one['do']}\n   how: {one['how']}")
    print("\nNEXT: the first one under MISSING, then look again: ./ro ads ready" if stops else "\nNEXT: ./ro ads plan")
    return 1 if stops else 0
