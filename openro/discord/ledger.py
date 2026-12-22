"""What Open-Ro remembers about a server, and the brakes: a pause switch, a line written before every change, limits
counted from those lines, and one run at a time."""

from __future__ import annotations

import datetime as dt
import os
import secrets
from pathlib import Path

from .. import store
from .words import one_line

HOUR, DAY = 3600, 86400
# The most of each kind: (how many, in how many seconds). A try counts, also when Discord says no to it.
LIMITS = {
    "setup": ((150, HOUR), (200, DAY)), "card": ((15, HOUR), (30, DAY)),
    "post": ((5, HOUR), (10, DAY)), "ping": ((2, HOUR), (2, DAY)), "cheer": ((2, HOUR), (2, DAY)),
    "starter": ((1, 20 * HOUR),),  # a little under a day, so a daily run may start somewhat earlier than yesterday
    "delete": ((20, HOUR), (50, DAY)), "timeout": ((10, HOUR), (20, DAY)),
}
WAIT = 15  # seconds a run waits for the one before it
PARTS = ("roles", "groups", "cards", "filters", "settled", "starters", "numbers", "pings", "danger")
ROWS = ("cards", "filters", "settled")  # in these, every line has parts of its own


class Enough(store.Stop):
    """This kind of change has reached its limit. The other kinds can go on."""


def clock() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def home(slug: str) -> Path:
    return store.game_dir(slug) / "discord"


def ro(slug: str, words: str) -> str:
    """A command to print. It always names the game: without that, the one worked on last would be meant."""
    return f"./ro discord {words} --game {slug}"


def state_of(slug: str) -> dict:
    """What is remembered in discord/state.json: which roles, cards and filters are ours, and what was asked before."""
    path = home(slug) / "state.json"
    try:
        state = store.read_json(path, {})
    except store.Stop:
        state = None
    if not isinstance(state, dict) or not isinstance(state.get("start", []), list) \
            or any(not isinstance(state.get(part, {}), dict) for part in PARTS) \
            or any(not isinstance(row, dict) for part in ROWS for row in state.get(part, {}).values()):
        raise store.Stop(f"{path} is damaged. Delete that one file, then run: {ro(slug, 'start')}. It finds again what "
                         "is on the server, so nothing is made twice.")
    return {**{part: {} for part in PARTS}, **state}


# ---------------------------------------------------------------- pause

def paused(slug: str) -> bool:
    """Only "there is no such file" means go. Anything unclear counts as paused."""
    try:
        os.lstat(home(slug) / "paused")
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def says_paused(slug: str) -> bool:
    if paused(slug):
        print(f"PAUSED: nothing was done. Only when the person asks to go on: {ro(slug, 'resume')}")
        return True
    return False


def stop_if_paused(slug: str) -> None:
    if paused(slug):
        raise store.Stop("The Discord helper is paused, so nothing was sent. Only the person can end that. If they ask "
                         f"for it: {ro(slug, 'resume')}")


def pause(slug: str, why: str) -> None:
    store.write_json(home(slug) / "paused", {"at": clock().isoformat(timespec="seconds"), "why": why})


def resume(slug: str) -> bool:
    was = paused(slug)
    try:
        (home(slug) / "paused").unlink(missing_ok=True)
    except OSError as problem:
        raise store.Stop(f"Still paused: {home(slug) / 'paused'} could not be removed "
                         f"({type(problem).__name__}).") from None
    return was


# ---------------------------------------------------------------- what was done, and how much of it

def actions(slug: str) -> list:
    return store.read_lines(home(slug) / "actions.jsonl")


def made(slug: str, what: str, thing: str) -> bool:
    """Did one of our own runs make this? One that was cut off never heard the answer, so that counts as well."""
    rows = actions(slug)
    ends = {row["of"]: row for row in rows if "of" in row}
    tries = [ends.get(row.get("id"), {}) for row in rows if row.get("what") == one_line(what)]
    return any(end.get("made") == thing or end.get("result", "not sure") == "not sure" for end in tries)


def age(row: dict) -> float:
    """Seconds between this line and now. Without a readable time it counts as brand new, so it is never forgotten.
    A time in the future is from when the clock of this computer was wrong."""
    try:
        return abs((clock() - dt.datetime.fromisoformat(row["at"])).total_seconds())
    except (KeyError, TypeError, ValueError):
        return 0.0


def room(slug: str, kinds) -> None:
    rows = actions(slug)
    for kind in kinds:
        if kind not in LIMITS:
            raise store.Stop(f"There is no limit set for {kind}, so nothing was sent.")
        ages = sorted(age(row) for row in rows if kind in (row.get("kinds") or ()))
        for most, seconds in LIMITS[kind]:
            if len(ages) >= most and ages[most - 1] < seconds:
                what, wait = "server change" if kind == "setup" else kind, int((seconds - ages[most - 1]) // 60) + 1
                wait = f"{wait} minutes" if wait < 120 else f"{wait // 60 + 1} hours"
                raise Enough(f"That is enough for now: at most {most} {what}{'s' if most > 1 else ''} in "
                             f"{seconds // HOUR} hour{'s' if seconds > HOUR else ''}, so members are not flooded. "
                             f"The next one can go in {wait}.")


def write_down(slug: str, kinds, what: str, request: str) -> str:
    """The line comes first. If it cannot be written, the change is not made."""
    line = secrets.token_hex(6)
    try:
        room(slug, kinds)
        store.append_line(home(slug) / "actions.jsonl", {"at": clock().isoformat(timespec="seconds"), "id": line,
                                                         "kinds": list(kinds), "what": one_line(what),
                                                         "request": request})
    except OSError as problem:
        raise store.Stop(f"The list of actions could not be used ({type(problem).__name__}), so nothing was sent. "
                         f"Check that this folder can be written to: {home(slug)}") from None
    return line


def outcome(slug: str, line: str, result: str, thing: str = "") -> None:
    try:
        store.append_line(home(slug) / "actions.jsonl", {"at": clock().isoformat(timespec="seconds"), "of": line,
                                                         "result": result, **({"made": thing} if thing else {})})
    except OSError:
        pass  # the action itself is on the list already, and that is the line the limits count


# ---------------------------------------------------------------- one run at a time

def only_one(slug: str):
    """For everything a run does on a server, from the first look to the last line it writes down."""
    return store.lock(home(slug) / "lock", WAIT, "Another run is busy with this server. Wait a minute, then try again.")
