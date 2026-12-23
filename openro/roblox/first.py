"""The first time a game goes on Roblox: make one new private game and never two, or link the one that is there."""

from __future__ import annotations

from .. import store
from . import api, page, state, versions
from .answers import Refused, Unsure, moment, part, rows, whole

WHERE = "https://create.roblox.com/dashboard/creations"
COPY_ID = "point at your game, click the three dots, click Copy Universe ID, and send me that number"
# what is known about the page of one game says nothing about another
UNKNOWN = {**dict.fromkeys(("icon", "ownIcon", "pictures", "words", "public")), "seen": ""}


def look_first(slug: str) -> str:
    named = state.which(slug)
    return ("Roblox did not answer when the new game was being made, so there may be one and there may be none. Making "
            "it again could leave two, so nothing more was sent.\n"
            f"TELL THE PERSON: open {WHERE} and look for a game that was made just now. It may have a name you did not "
            f"pick, like Baseplate. If it is there, {COPY_ID}. If there is no new game, just tell me.\n"
            f"Then run one of these:\n  ./ro publish --found THE_NUMBER{named}\n  ./ro publish --not-made{named}")


# ---------------------------------------------------------------- a new one

def starter_place() -> int:
    """A new game on Roblox begins as a copy of one of Roblox's own starter places. Our file replaces it right after."""
    found = [part(one, "universe") for one in rows(api.call("starter places"), "data")]
    found = [one for one in found if whole(one.get("rootPlaceId"))]
    if not found:
        raise store.Stop("Roblox did not say which starter place to use, so no game was made. Try again later.")
    return whole(sorted(found, key=lambda one: one.get("name") != "Baseplate")[0]["rootPlaceId"])


def make(slug: str, game: dict) -> None:
    """One new private game. If it is not certain that the last try failed, this stops and says how to look."""
    if state.find(slug, "new-game"):
        raise store.Stop(look_first(slug))
    name = game.get("name") or slug
    wording = page.wording(name, game.get("description"))  # said now when Roblox would not like it
    starter = starter_place()
    state.start(slug, "new-game")
    try:
        made = api.call("make game", body={"templatePlaceId": starter})
    except Refused:
        state.done(slug, "new-game")
        raise
    except Unsure:
        raise store.Stop(look_first(slug)) from None
    universe, place = whole(made.get("universeId")), whole(made.get("rootPlaceId"))
    if not universe or not place:
        raise store.Stop(look_first(slug))
    state.own(slug, game, universe, place, new=True)  # before anything else can go wrong
    state.done(slug, "new-game")
    print(f"Made a new private game on Roblox for {name}.")
    try:
        page.send(game, wording)
    except store.Stop as problem:
        print(f"NOT DONE YET: its name is not set. {problem}\nTry again after this: ./ro page set --name NAME")


# ---------------------------------------------------------------- one that is there

def link(slug: str, game: dict, number: str) -> bool:
    """The person found the game on Roblox, or already had one: remember which it is. True when something is in it."""
    wanted, had = whole(number), game.get("universeId")
    if not wanted:
        raise store.Stop("That is not a Universe ID: it is one long number and nothing else. TELL THE PERSON: open "
                         f"{WHERE}, {COPY_ID}.")
    if had and had != wanted and (versions.ours(slug, game) or any(part(game, "selling").values())):
        raise store.Stop(f"{slug} already belongs to game {had} on Roblox, and things were put there from here. For "
                         "another game, start a new one here first: ./ro new")
    found = api.call("read game", {"game": wanted})
    name, owner = found.get("displayName"), found.get("user")
    place = whole(str(found.get("rootPlace") or "").rsplit("/", 1)[-1])
    if owner and owner != f"users/{api.user_id()}":
        raise store.Stop(f'Game {wanted} is called "{name}" and belongs to somebody else. Check the number: it is the '
                         "one behind Copy Universe ID.")
    if not place:
        raise store.Stop("Roblox does not say which place that game starts in. Check the number and try again.")
    try:
        there = versions.on_roblox({"game": wanted, "place": place}, live=False)
    except Refused as no:
        if no.status not in (401, 403, 404):
            raise
        raise store.Stop(f'Game {wanted} is called "{name}", and this key may not work on it, so it was not linked. '
                         f"Check the number. If a group owns it, this account needs a role that may edit it.\n{no}"
                         ) from None
    tried = state.find(slug, "new-game")
    age = moment(found.get("createTime")) - state.clock(tried["at"]) if tried else 0
    ours = bool(tried) and -120 < age < 180 and (not there or there[0]["number"] <= 1)  # made when we asked for one
    if had != wanted:
        state.save(slug, game, page=UNKNOWN)
    state.own(slug, game, wanted, place, new=ours or had == wanted and state.made_here(game))
    state.done(slug, "new-game")
    print(f'{slug} is now linked to "{name}" on Roblox.')
    return bool(there)


def what_next(slug: str, game: dict, something_there: bool) -> None:
    named = state.which(slug)
    print(f"Next: ./ro publish{named}" if state.made_here(game) or not something_there else
          f"That game was there before. To put the one from here in its place: ./ro publish{named}. It stops and asks "
          f"before it replaces anything.\nTo keep what is there and make it better: ./ro publish --keep{named}")


def keep(slug: str, game: dict) -> None:
    """The person goes on with the game that is on Roblox. From now on nothing from here can replace it."""
    state.ids(game)
    if state.made_here(game):
        raise store.Stop("This game was made here, so there is nothing on Roblox that is not in its files.")
    state.save(slug, game, theirs=True)
    print(f"{slug} stays on Roblox as it is, and nothing from here can replace it. It is worked on in Studio: "
          f"./ro play {slug}\nWhat to do first: playbook/5-grow/existing-game.md")