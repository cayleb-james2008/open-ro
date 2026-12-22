"""What needs doing on Discord, for the daily check. It only looks at files, so it is fast and never calls Discord."""

from __future__ import annotations

from .. import store
from ..today import item
from . import api, ledger, plan
from .ledger import ro


def todo(slug: str, game: dict) -> list:
    """Never raises: a damaged file is something to do as well."""
    try:
        return _todo(slug, game)
    except store.Stop as problem:
        why = str(problem)
    except Exception as problem:  # whatever is wrong with a file here, the other parts of the daily check go on
        why = f"Something in my-games/{slug}/discord is damaged ({type(problem).__name__}: {problem})."
    return [item("agent", "Repair the Discord files of this game", why, ro(slug, "start"), 15)]


def _todo(slug: str, game: dict) -> list:
    link = game.get("discord") or {}
    if store.person().get("age") == "under-13" or ledger.paused(slug):
        return []  # too young for Discord, or the person stopped it: then nobody is reminded of it
    no_key = not store.has_key("discord") or api.key_refused()
    if not link.get("guild"):
        # An empty server looks sad, so it waits until the game is open to people, unless they began with it already.
        begun = store.has_key("discord") and not any(other.get("discord") for other in store.games().values())
        if not begun and not (game.get("page") or {}).get("public"):
            return []
        return [item("person", "Connect Discord", "Players have no place to talk yet.",
                     f"{ro(slug, 'start')}, or if they do not want that: {ro(slug, 'pause')}", 40) if no_key else
                item("agent", "Build the Discord server", "The bot is ready, the server is not.", ro(slug, "start"),
                     30)]
    if no_key:
        return [item("person", "Connect Discord again", "Without a working key nobody looks after the server.",
                     ro(slug, "start"), 10)]
    state, words, out = ledger.state_of(slug), plan.load(slug, game), []
    if not state["cards"]:
        return [item("agent", "Build the Discord server", "It is linked, but not finished.", ro(slug, "start"), 30)]
    if not state.get("ran") or ledger.age({"at": state["ran"]}) >= 20 * ledger.HOUR:
        out.append(item("agent", "Do the daily pass on Discord", "It keeps the chat alive and finds what players need.",
                        ro(slug, "run"), 20))
    if words["pings"] and not state.get("community"):
        out.append(item("person", "Turn on Community for the Discord server", "Then new members can pick what they get "
                        "a ping for.", ro(slug, "start"), 35))
    if "read_chat" not in link:
        out.append(item("person", "Ask if you may read the open channels of the Discord server", "Then you can sum up "
                        "ideas, bugs and questions, and notice when somebody seems to be in danger.",
                        f"{ro(slug, 'digest --reading yes')} (or no)", 50))
    return out
