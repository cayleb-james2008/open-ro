"""Check a picture's size and shape, put it on Roblox once, and remember what it became. It can never cost Robux."""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

from .. import store
from . import api, state
from .answers import Unsure, part, whole

MB = 1024 * 1024
# what it is for: (width, height, may it be bigger, most bytes, in words)
SHAPES = {
    "icon": (512, 512, True, 20 * MB, "square, 512 x 512 or bigger, no side over 7999, and under 20 MB"),
    "thumbnail": (1920, 1080, True, 20 * MB, "16:9, 1920 x 1080 or bigger, no side over 7999, and under 20 MB"),
    "item": (512, 512, False, 5 * MB, "square, at most 512 x 512, and under 5 MB"),
}
TOO_BIG = 8000  # pixels on one side, Roblox takes less than this


# ---------------------------------------------------------------- the file

def measure(data: bytes) -> tuple[str, int, int] | None:
    """(kind, width, height), read from the picture itself and not from its name. Nothing when it is no PNG or JPG."""
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) > 24:
        return ("image/png", *struct.unpack(">II", data[16:24]))
    at = 2 if data.startswith(b"\xff\xd8") else len(data)
    while at + 9 < len(data) and data[at] == 0xFF:
        mark = data[at + 1]
        if mark == 0xFF:  # padding
            at += 1
        elif 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):  # the part of a JPG that holds its size
            height, width = struct.unpack(">HH", data[at + 5:at + 9])
            return "image/jpeg", width, height
        else:
            at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
    return None


def fit(file: str, use: str) -> tuple[str, bytes]:
    """The picture's kind and bytes when it has the right size and shape for its use."""
    path = state.path_of(file)
    try:
        data = path.read_bytes()
    except OSError:
        raise store.Stop(f"There is no picture at {path}.") from None
    found = measure(data)
    if not found:
        raise store.Stop(f"{path.name} is not a PNG or JPG picture. Save it as one of those first.")
    kind, width, height = found
    wide, high, bigger, most, words = SHAPES[use]
    right = width * high == height * wide and (width >= wide if bigger else width <= wide)
    if not right or max(width, height) >= TOO_BIG or len(data) > most:
        what = f"{len(data) / MB:.1f} MB" if right and len(data) > most else f"{width} x {height}"
        raise store.Stop(f"{path.name} is {what}. It has to be {words}. Make it again like that. Stretching it would "
                         "look bad. Nothing was uploaded.")
    return kind, data


# ---------------------------------------------------------------- what each file became on Roblox

def _list(slug: str) -> Path:
    return store.game_dir(slug) / "reports" / "roblox-pictures.json"


def _kept(slug: str) -> dict:
    """{number of the game: {fingerprint of a file: what it became there}}"""
    try:
        found = store.read_json(_list(slug), {})
    except store.Stop:  # damaged: at worst a picture is sent once more
        found = {}
    return found if isinstance(found, dict) else {}


def mark(picture: tuple) -> str:
    """The fingerprint of a file. It stays the same when the file gets another name."""
    return hashlib.sha256(picture[1]).hexdigest()


def every(slug: str, game: dict) -> dict:
    """{fingerprint: what that file became in this game on Roblox}"""
    here = part(_kept(slug), str(game["universeId"]))
    return {one: part(here, one) for one in here}


def known(slug: str, game: dict, one: str) -> dict:
    return every(slug, game).get(one, {})


def keep(slug: str, game: dict, one: str, **facts) -> None:
    """Something is known about the file with this fingerprint now. What is None is forgotten."""
    here = every(slug, game)
    here[one] = {name: fact for name, fact in {**here.get(one, {}), **facts}.items() if fact is not None}
    store.write_json(_list(slug), {**_kept(slug), str(game["universeId"]): here})


# ---------------------------------------------------------------- sending it

def once(slug: str, game: dict, picture: tuple, file: str, title: str, owner: dict) -> str:
    """Its number on Roblox. A picture that was sent before is not sent again."""
    number = known(slug, game, mark(picture)).get("asset") or upload(picture, file, title, owner)
    keep(slug, game, mark(picture), asset=number)
    return number


def upload(picture: tuple, file: str, title: str, owner: dict) -> str:
    """Puts one picture on the account, or in the group that owns the game, and returns its number. `expectedPrice` 0:
    Roblox refuses if it has a price."""
    about = {"assetType": "Image", "displayName": title[:50], "description": "A picture for the game's page",
             "creationContext": {"creator": owner, "assetPrivacy": "OpenUse", "expectedPrice": 0}}
    try:
        made = api.finish(api.call("add picture", form=[("request", json.dumps(about)), ("fileContent", picture)],
                                   seconds=300))
    except Unsure:
        raise store.Stop(f"Roblox did not say whether {file} arrived, and the page was not changed. Run it again. At "
                         "worst a copy that nobody uses stays on the account.") from None
    if part(made, "moderationResult").get("moderationState") == "Rejected":
        raise store.Stop(f"Roblox did not approve {file}, so the page was not changed. Make a different one: no "
                         "blood, nobody undressed, no real people, no brands, no writing that promises something.")
    number = whole(made.get("assetId"))
    if not number:
        raise store.Stop(f"Roblox took {file} but did not say its number, so the page was not changed. Run it again.")
    return str(number)