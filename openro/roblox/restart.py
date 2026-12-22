"""Move the people who are playing to the version that is live now. Servers that already run it are left alone.

What Roblox does then: https://create.roblox.com/docs/projects/update-games
"""

from __future__ import annotations

from .. import build, store
from . import api, state, versions
from .answers import Unsure

MINUTES = 10  # so nobody is taken out in the middle of something
HOURS = 24  # after that nearly every server was empty once, so nobody has to be moved any more


def is_all(slug: str, game: dict, file: str | None, note: str) -> bool:
    """Is moving people all there is to do? Then nothing is published. A game that is kept on Roblox is published in
    Studio, and moving its players replaces nothing."""
    if game.get("theirs") and not file:
        return True
    if versions.was_sent(slug, game, state.path_of(file) if file else build.place_file(slug)):
        print("What was built here is on Roblox already, so nothing new is published. This only moves people.")
        return True
    if state.find(slug, "restart") and not (file or note or state.find(slug, "upload")):
        print("The last try to move people did not work, so this only does that. What was built since then is not "
              "published yet. When it is ready, run the same command once more.")
        return True
    return False


def players(slug: str, game: dict, at_once: bool = False, published: bool = False) -> bool:
    """Says what happens to the people who are playing. A no takes nothing back: what was published stays."""
    numbers, last = state.ids(game), state.find(slug, "restart") or {}
    at_once = at_once or bool(last.get("at_once"))
    body = {"bleedOffServers": not at_once}
    if not at_once:
        body["bleedOffDurationMinutes"] = MINUTES
    if not game.get("theirs"):  # somebody's own game can have several places with a new version
        body["placeIds"] = [int(numbers["place"])]
    state.start(slug, "restart", at_once=at_once, hours=HOURS, how=f"./ro publish --restart --game {slug}",
                title="Move the people who are still playing an older version",
                why="Roblox did not do it the last time. Until their server is empty, they keep the version they have.")
    try:
        api.call("restart old servers", numbers, body=body)
    except store.Stop as problem:
        live = "this version is live, but " if published else ""
        print(f"NOT CERTAIN: {live}Roblox did not say whether it moved the people who are playing."
              if isinstance(problem, Unsure) else
              f"NOT DONE: {live}the people who are playing were not moved to the newest version. {problem}")
        print("Until their server is empty they keep the version they have. Try again: ./ro publish --restart"
              f"{state.which(slug)}\nThat is safe: it publishes nothing and only moves people.")
        return False
    state.done(slug, "restart")
    print("Everybody who was playing an older version is moved to this one now." if at_once else
          f"People who are playing an older version have {MINUTES} minutes, then Roblox moves them to the newest one.")
    return True