"""Everything that touches a person's Roblox account: putting the game there, its page, what it sells, its numbers."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from .. import build, store
from ..today import item
from . import key, state, versions
from .answers import part


def todo(slug: str, game: dict) -> list[dict]:
    """What the Roblox side needs now. It only reads files on this computer, so it is quick and needs no connection."""
    try:
        place = build.place_file(slug)
    except store.Stop:  # no files here yet, or a game that is kept on Roblox and published in Studio
        place = None
    ready = place if place and place.is_file() else None
    if not store.has_key("roblox"):
        why = ("With a key you can look after its page, what it sells and its numbers." if game.get("universeId")
               else "The game is built. With a key it can go on Roblox, where only they can see it at first.")
        wanted = ready or game.get("universeId")
        return [item("person", "Connect Roblox", why, "./ro connect roblox", 20)] if wanted else []
    named = state.which(slug)
    out = [item("agent", note.get("title") or f"Find out how this ended: {str(note['what']).replace('-', ' ')}",
                note.get("why") or "Roblox never answered the last time. This looks first, so nothing is done twice.",
                note.get("how") or f"./ro publish{named}", 2) for note in state.unfinished(slug)]
    if game.get("universeId"):
        out += _key(named) + (_version(slug, game, ready, named) if ready else []) + _page(slug, game, named)
    elif ready:
        out.append(item("agent", "Put the game on Roblox", "Only the person can open it there, and then they can play "
                        "it on their own phone.", f"./ro publish{named}", 25))
    once = {}
    for one in out:
        once.setdefault(one["how"], one)  # each command once, for its most important reason
    return list(once.values())


def _key(named: str) -> list[dict]:
    left = key.days_left()
    if not left or left[0] > 7:
        return []
    days, why = left
    if days <= 0:
        return [item("agent", "See if the Roblox key still works", "Its time is up.", "./ro connect roblox --check", 5)]
    if why == "unused":
        return [item("agent", "Use the Roblox key once", f"Roblox switches off a key nobody uses for {key.UNUSED_DAYS} "
                     f"days. {days} are left.", f"./ro page show{named}", 5)]
    return [item("person", "Make a new Roblox key", f"The one from before ends in {days} days.",
                 "./ro connect roblox --again", 6)]


def _version(slug: str, game: dict, ready: Path, named: str) -> list[dict]:
    """Is the game on this computer newer than what was published last?"""
    if versions.was_sent(slug, game, ready):
        return []
    return [item("agent", "Publish the newest build", "Roblox still has the one from before.", f"./ro publish{named}",
                 15)]


def _page(slug: str, game: dict, named: str) -> list[dict]:
    seen, out = part(game, "page"), []
    week, looked = str(dt.date.today() - dt.timedelta(days=6)), str(seen.get("seen") or "")
    if looked < week:
        out.append(item("agent", "Look at the game's page on Roblox", f"Last looked: {looked or 'never'}.",
                        f"./ro page show{named}", 30))
    if seen.get("icon") is False:
        out.append(item("agent", "Make an icon", "The game has none, so nobody stops to look.",
                        f"./ro page picture icon FILE{named}", 22))
    if seen.get("words") == 0:
        out.append(item("agent", "Write the description", "The page does not say what the game is.",
                        f"./ro page set --description-file FILE{named}", 24))
    if seen.get("pictures") == 0:
        out.append(item("agent", "Put pictures on the page", "Nobody can see what the game looks like.",
                        f"./ro page picture thumbnail FILE FILE FILE{named}", 26))
    reports = sorted((store.game_dir(slug) / "reports").glob("stats-*.json"))
    last = reports[-1].stem[len("stats-"):] if reports else ""
    if seen.get("public") and last < week:  # before the game is open to people there is nothing to count
        out.append(item("agent", "Look at this week's numbers", f"Last looked: {last or 'never'}.",
                        f"./ro stats{named}", 35))
    return out