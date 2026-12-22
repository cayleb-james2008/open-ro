"""What Roblox answers, read without trusting its shape: an odd answer gives a plain message and never a crash."""

from __future__ import annotations

import json
import re

from .. import store

ODD = "Roblox sent an answer that cannot be read. Try again later."
UNSURE = ("Roblox did not answer, so this may or may not have happened. It was not sent again. "
          "Look at the game first: ./ro page show")


class Refused(store.Stop):
    """Roblox said no, or was never reached, so nothing changed there."""

    def __init__(self, text: str, status: int = 0, words: str = ""):
        super().__init__(text)
        self.status, self.words = status, words


class Unsure(store.Stop):
    """The answer never came back: the change may or may not have happened. Look before sending it again."""


class Working(Unsure):
    """Roblox took it in and has not finished it."""


def parsed(raw: bytes, reading: bool, plain: bool = False) -> dict:
    """The facts in an answer. `plain` is for the few requests that only answer with a word."""
    try:
        answer = json.loads(raw) if raw.strip() else {}
    except ValueError:
        answer = None
    if plain:
        return answer if isinstance(answer, dict) else {}
    if not isinstance(answer, dict):
        raise Refused(ODD, 502) if reading else Unsure(UNSURE)
    return answer


def rows(answer: dict, name: str) -> list[dict]:
    """A list in an answer. Roblox may leave out an empty one. Anything else that is no list of rows stops here, because
    "there is nothing" is what allows a new pass to be made or a game to be replaced."""
    found = answer.get(name) or []
    if not isinstance(found, list) or not all(isinstance(one, dict) for one in found):
        raise Refused(ODD, 502)
    return found


def part(answer, name: str) -> dict:
    """What an answer holds under this name, or nothing."""
    found = answer.get(name) if isinstance(answer, dict) else None
    return found if isinstance(found, dict) else {}


def words(answer: dict, name: str) -> list[str]:
    found = answer.get(name)
    return [str(one) for one in found] if isinstance(found, list) else []


def whole(value) -> int:
    """The number Roblox gave something, or 0 when this is not one."""
    return int(value) if re.fullmatch(r"[1-9][0-9]{0,18}", str(value)) else 0


def moment(text) -> float:
    """When something was made, as clock time, or 0 when Roblox does not say."""
    try:
        return store.stamp(f"{str(text)[:19]}+00:00")
    except ValueError:
        return 0.0


def said(raw: bytes, secret: str = "") -> str:
    """Roblox's own words from any of its error shapes, short and without the key."""
    try:
        found = json.loads(raw)
    except ValueError:  # some parts of Roblox answer in plain words. A whole web page says nothing useful
        found = "" if raw.lstrip()[:1] == b"<" else raw[:900].decode("utf-8", "replace")
    for name in ("error", "errors"):
        if isinstance(found, dict) and isinstance(found.get(name), (dict, list)) and found[name]:
            found = found[name][0] if isinstance(found[name], list) else found[name]
    if isinstance(found, dict):
        named = (found.get(name) for name in ("message", "errorMessage", "title"))
        found = next(filter(None, named), None) or next(iter(found.values()), "")
    text = " ".join(str(found).split())
    return (text.replace(secret, "(key hidden)") if secret else text)[:300]