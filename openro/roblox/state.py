"""What is known about one game on Roblox: its numbers, and any change whose outcome is still unknown.

A note is written before a change that must never happen twice, and removed once the outcome is known. If the answer
gets lost, or the computer stops halfway, the note is still there next time, so Open-Ro looks first.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import shlex
import time
from contextlib import contextmanager
from pathlib import Path

from .. import store
from .answers import part, whole

WAIT = 20  # seconds to wait for another run on the same game
NOT_THERE = "This game is not on Roblox yet. Put it there first: ./ro publish"


# ---------------------------------------------------------------- which game

def game_option(parser, after_the_verb: bool = False) -> None:
    """--game can stand before the verb and after it. The second one must not wipe out the first."""
    parser.add_argument("--game", help="which game; leave out for the one you worked on last",
                        **({"default": argparse.SUPPRESS} if after_the_verb else {}))


def pick(name: str | None) -> tuple[str, dict]:
    """The game somebody means. It is said aloud when there are more, so nothing happens to the wrong one unseen."""
    slug, game = _read(name)
    if which(slug):
        if name:
            save(slug, game)  # from now on this is the game that a command without --game means
        print(f"This is about {slug}. There are more games here, so add --game {slug} to each command below that does "
              "not name one.")
    return slug, game


def _read(name: str | None) -> tuple[str, dict]:
    """Its numbers are put back when something wrote over them."""
    slug, game = store.pick(name)
    kept = store.read_json(_numbers(slug), {})
    if not game.get("universeId") and isinstance(kept, dict) and kept.get("universeId"):
        print(f"The number of {slug} on Roblox was gone from its game.json. It was put back from {_numbers(slug)}.")
        save(slug, game, **kept)
    return slug, game


def which(slug: str) -> str:
    """For a command that is run later: names the game as soon as there is more than one."""
    return f" --game {slug}" if len(store.games()) > 1 else ""


def ids(game: dict) -> dict:
    if not game.get("universeId") or not game.get("placeId"):
        raise store.Stop(NOT_THERE)
    return {"game": game["universeId"], "place": game["placeId"]}


def made_here(game: dict) -> bool:
    """Only a game that was made from here has nothing in it that is nowhere else. It holds for that one number."""
    return bool(game.get("universeId")) and game.get("madeHere") == game["universeId"]


@contextmanager
def alone(slug: str):
    """The game's facts, with nobody else changing this game on Roblox meanwhile."""
    with store.lock(store.game_dir(slug) / "reports" / "roblox.lock", WAIT,
                    f"Another run is busy with {slug} on Roblox. Wait until it is done, then try again."):
        yield _read(slug)[1]  # read again: the run before may have changed it


# ---------------------------------------------------------------- what is written down about it

def save(slug: str, game: dict, page: dict | None = None, **facts) -> None:
    """Changes only these facts in game.json: something else may have been written there since it was read."""
    with store.only_one(f"game-{slug}", needed=False):
        fresh = {**store.read_facts(store.game_dir(slug) / "game.json"), **facts}
        if page is not None:
            fresh["page"] = {**part(fresh, "page"), **page}
        store.save_game(slug, fresh)
    game.update(fresh)


def _numbers(slug: str) -> Path:
    return store.game_dir(slug) / "reports" / "roblox-game.json"


def own(slug: str, game: dict, universe: int, place: int, new: bool) -> None:
    """Which game on Roblox this is. Kept in a second file too: other parts write game.json as well, and if the numbers
    got lost there, the next publish would make a second game."""
    facts = {"universeId": universe, "placeId": place, "madeHere": universe if new else False}
    store.write_json(_numbers(slug), facts)
    save(slug, game, **facts)


# ---------------------------------------------------------------- unfinished changes

def _note(slug: str, what: str) -> Path:
    return store.game_dir(slug) / "reports" / "unfinished" / f"{store.slugify(what)}.json"


def start(slug: str, what: str, **facts) -> None:
    store.write_json(_note(slug, what), {"at": store.now(), "what": what, **facts})


def add(slug: str, what: str, **facts) -> None:
    """Something more is known about a change that was started."""
    store.write_json(_note(slug, what), {**(find(slug, what) or {}), **facts})


def find(slug: str, what: str) -> dict | None:
    path = _note(slug, what)
    try:
        note = store.read_json(path)
    except store.Stop:  # damaged, but something was started
        note = {}
    if note is None and not path.is_file():
        return None
    note = note if isinstance(note, dict) else {}
    if not clock(note.get("at")) or not note.get("what"):
        written = dt.datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat()
        note = {**note, "what": what, "at": written}
    if whole(note.get("hours")) and minutes_since(note["at"]) > whole(note["hours"]) * 60:
        done(slug, what)  # it does not matter any more
        return None
    return note


def done(slug: str, what: str) -> None:
    _note(slug, what).unlink(missing_ok=True)


def unfinished(slug: str) -> list[dict]:
    folder = _note(slug, "x").parent
    found = [find(slug, path.stem) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []
    return [note for note in found if note]


def clock(moment) -> float:
    """Something written down with now() as clock time, or 0 when it is not a moment."""
    try:
        return store.stamp(str(moment))
    except ValueError:
        return 0.0


def minutes_since(moment) -> float:
    """A moment in the future was written while the clock was wrong, so it counts as long ago."""
    minutes = (time.time() - clock(moment)) / 60
    return minutes if minutes > -2 else float("inf")


# ---------------------------------------------------------------- what the person or the agent types

def path_of(text: str) -> Path:
    try:
        return Path(text).expanduser()
    except RuntimeError:  # ~somebody, and there is no such person here
        return Path(text)


def command(*parts) -> str:
    """A command that can be copied into any terminal. Double quotes also work in the old one of Windows."""
    def quoted(word: str) -> str:
        if re.fullmatch(r"[\w./:,@+=-]+", word):
            return word
        return shlex.quote(word) if re.search(r'["$`%!\r\n]|\\\\|\\$', word) else f'"{word}"'
    return "./ro " + " ".join(quoted(str(one)) for one in parts)
