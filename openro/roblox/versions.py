"""Which versions went to Roblox from here: the log, the copies for going back, and what became of a lost upload."""

from __future__ import annotations

import contextlib
import hashlib
import os
from pathlib import Path

from .. import store
from . import api, state
from .answers import ODD, Refused, Unsure, Working, moment, rows, whole

KEEP = 5  # copies kept on this computer, for --undo
WORKING = 60  # minutes after which an upload that Roblox never finishes is given up on


# ---------------------------------------------------------------- the log

def log(slug: str) -> Path:
    return store.game_dir(slug) / "reports" / "versions.jsonl"


def ours(slug: str, game: dict, live: bool = True) -> list[dict]:
    """What was published from here to this very game, oldest first. The folder may have had another number before."""
    return [row for row in store.read_lines(log(slug)) if row.get("game") == game.get("universeId")
            and whole(row.get("version")) and row.get("sha256") and (row.get("live", True) or not live)]


def record(slug: str, game: dict, note: dict, version: int, live: bool = True) -> None:
    """One line in the log, and the copy under its number. Only the last few copies are kept."""
    if version not in {row["version"] for row in ours(slug, game, live=False)}:
        more = {name: note[name] for name in ("copy_of",) if note.get(name)} | ({} if live else {"live": False})
        store.append_line(log(slug), {"at": store.now(), "game": game["universeId"], "version": version,
                                      "sha256": note["sha256"], "note": note.get("note") or "", **more})
    state.done(slug, "upload")
    ending = note.get("ending") or ".rbxl"
    if not note.get("copy_of"):
        with contextlib.suppress(OSError):  # on Windows a file that is open somewhere cannot be moved
            os.replace(_waiting(slug, note["sha256"], ending), copies(slug) / f"{version}{ending}")
    numbered = [path for path in copies(slug).glob("*.rbxl*") if path.stem.isdigit()]
    for old in sorted(numbered, key=lambda path: int(path.stem))[:-KEEP]:
        with contextlib.suppress(OSError):
            old.unlink()


def was_sent(slug: str, game: dict, file: Path) -> bool:
    """Is this file what was published last? After going back, the one that was taken away counts too: it must not come
    back by itself."""
    sent = ours(slug, game)
    if sent and not sent[-1].get("copy_of"):
        sent = sent[-1:]
    return file.is_file() and hashlib.sha256(file.read_bytes()).hexdigest() in {row["sha256"] for row in sent}


# ---------------------------------------------------------------- the copies

def copies(slug: str) -> Path:
    return store.game_dir(slug) / "project" / "build" / "versions"


def _waiting(slug: str, mark: str, ending: str) -> Path:
    return copies(slug) / f"sending-{mark[:16]}{ending}"


@contextlib.contextmanager
def held(slug: str, data: bytes):
    """A copy of the game. This copy is checked and sent, whatever happens to the file meanwhile. It gets its number
    once Roblox gave it one."""
    copy = _waiting(slug, hashlib.sha256(data).hexdigest(), ".rbxl" if data.startswith(b"<roblox!") else ".rbxlx")
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_bytes(data)
    try:
        yield copy
    finally:
        if not state.find(slug, "upload"):  # else it is still needed to find out what became of that upload
            for left in copies(slug).glob("sending-*"):
                with contextlib.suppress(OSError):
                    left.unlink()


# ---------------------------------------------------------------- what Roblox has

def on_roblox(numbers: dict, live: bool = True) -> list[dict]:
    """[{"number", "made"}], newest first: the versions that went live, or also those that were only saved in Studio."""
    found, query = {}, {"maxPageSize": 50, **({"filter": "published == true"} if live else {})}
    for _ in range(100):
        answer = api.call("versions", numbers, query=query)
        here = {whole(str(one.get("path")).rsplit("/", 1)[-1]): moment(one.get("createTime"))
                for one in rows(answer, "assetVersions")}
        if 0 in here:
            raise Refused(ODD, 502)
        newer = max(here, default=0) > max(found, default=0)  # no page says which end the list starts from
        found.update(here)
        if not newer or not answer.get("nextPageToken"):
            return [{"number": number, "made": found[number]} for number in sorted(found, reverse=True)]
        query["pageToken"] = answer["nextPageToken"]
    raise Refused("This game has more versions than Open-Ro can look through, so nothing was sent.", 502)


def before_this(logged: list[dict], live: int) -> int:
    """The version players had before the one that is live now. Going back twice goes back two steps."""
    if not logged:
        return 0
    spot = next((n for n, row in enumerate(logged) if row["version"] == live), None)
    if spot is None:  # what is live now came from Studio, so the last one from here was before it
        return logged[-1].get("copy_of") or logged[-1]["version"]
    while spot > 0 and logged[spot].get("copy_of"):
        spot = next((n for n, row in enumerate(logged[:spot]) if row["version"] == logged[spot]["copy_of"]), 0)
    while spot > 0 and logged[spot - 1]["sha256"] == logged[spot]["sha256"]:  # the same file, published twice
        spot -= 1
    return (logged[spot - 1].get("copy_of") or logged[spot - 1]["version"]) if spot > 0 else 0


# ---------------------------------------------------------------- an upload that got no answer

def settle(slug: str, game: dict) -> dict | None:
    """Before sending anything: did the last upload arrive after all? Returns its note with the version if it did."""
    note = state.find(slug, "upload")
    if not note or not note.get("sha256") or note.get("game") != game["universeId"]:  # cut short before it was sent
        state.done(slug, "upload")
        return None
    print("Looking first at how the last upload ended.", flush=True)
    try:
        made = _asked(note)
    except Refused as no:
        state.done(slug, "upload")
        print(f"It did not arrive. {no}")
        return None
    version = whole(made.get("revisionId"))
    if version and made.get("isPublished") is False:
        record(slug, game, note, version, live=False)
        print(f"Roblox saved it as version {version} but did not put it live.")
        return None
    version = version if made.get("isPublished") else _looked_up(slug, game, note)
    if not version:
        return None
    record(slug, game, note, version)
    print(f"The upload from before did arrive: it is version {version}.")
    return {**note, "version": version}


def _asked(note: dict) -> dict:
    """Roblox's own last word about an upload it took in, or nothing when it does not say."""
    if not note.get("job"):
        return {}
    try:
        return api.finish({"path": f"operations/{note['job']}"}, minutes=2)
    except Working:
        if state.minutes_since(note["at"]) < WORKING:
            raise store.Stop("Roblox is still working on the last upload. Nothing new was sent. Run this again in "
                             "five minutes: it looks first, so nothing is sent twice.") from None
    except Unsure:
        pass
    return {}


def _looked_up(slug: str, game: dict, note: dict) -> int:
    """Without an answer, a new version on Roblox is the only sign. It can also come from Studio."""
    fresh = [row for row in on_roblox(state.ids(game)) if row["number"] > whole(note.get("before"))]
    last = note.get("lost") or note["at"]
    for row in reversed(fresh):
        after = row["made"] - state.clock(last)  # nobody else publishes in the moment while this run is looking
        if row["made"] and after < (10 * 60 if state.made_here(game) else 30):
            return row["number"]
    if fresh and not state.made_here(game):
        print(f"LOOK: version {fresh[0]['number']} came to Roblox after the last try from here. It may be that one, or "
              "somebody published in Studio.")
    if not fresh and state.minutes_since(last) < 5:
        raise store.Stop("The last upload may still be on its way. Wait five minutes, then run this again. It will "
                         "look first, so nothing is sent twice.")
    state.done(slug, "upload")
    return 0