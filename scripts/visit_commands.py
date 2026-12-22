#!/usr/bin/env python3
"""The command lines live_visit.py takes: one JSON object each, checked before anything is done with it.

The commands themselves are listed in live_visit.py's docstring.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from sober_launch import HEIGHT, WIDTH  # noqa: E402
from wayland_hands import KEYS, keystroke  # noqa: E402

FILM_MAX_S, HOLD_MAX_S, MOVE_MAX_S, BURST_MAX, TYPE_MAX = 30.0, 120.0, 10.0, 600, 500
NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,59}")
VERBS = ("shot", "burst", "film", "type", "key", "keys", "to", "click", "fire", "move", "wait", "stop")


def _num(value: Any, what: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ValueError(f"{what} must be a number from {lo:g} to {hi:g}, not {value!r}")
    return value


def _list(value: Any, what: str, length: int) -> list:
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"{what} takes {length} values, not {value!r}")
    return value


def _name(value: Any) -> str:
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError(f"a name is letters, digits, _ - and . (not first), not {value!r}")
    return value


def _key(value: Any) -> str:
    if not isinstance(value, str) or value.lower() not in KEYS:
        raise ValueError(f"unknown key {value!r}")
    return value.lower()


def parse(line: str) -> tuple[str, tuple]:
    """(verb, arguments) of one command line; ValueError says what is wrong with it."""
    command = json.loads(line)
    if not isinstance(command, dict):
        raise ValueError("a command is one JSON object")
    verbs = [v for v in VERBS if v in command]
    if len(verbs) != 1:
        raise ValueError(f"one command per line, one of: {', '.join(VERBS)}")
    verb = verbs[0]
    extra = set(command) - {verb} - ({"sec"} if verb in ("key", "keys", "move") else set())
    if extra:
        raise ValueError(f"{verb} does not take {', '.join(sorted(extra))}")
    value = command[verb]
    if verb == "shot":
        return verb, (_name(value),)
    if verb == "burst":
        name, count, every = _list(value, verb, 3)
        return verb, (_name(name), int(_num(count, "count", 1, BURST_MAX)), _num(every, "every", 0, 60))
    if verb == "film":
        name, sec, x, y, w, h = _list(value, verb, 6)
        x, y = int(_num(x, "x", 0, WIDTH - 1)), int(_num(y, "y", 0, HEIGHT - 1))
        w, h = int(_num(w, "w", 1, WIDTH - x)), int(_num(h, "h", 1, HEIGHT - y))
        return verb, (_name(name), _num(sec, "seconds", 0.1, FILM_MAX_S), x, y, w, h)
    if verb == "type":
        if not isinstance(value, str) or not 0 < len(value) <= TYPE_MAX:
            raise ValueError(f"type takes 1 to {TYPE_MAX} characters")
        for ch in value:
            keystroke(ch)
        return verb, (value,)
    if verb == "key":
        return verb, (_key(value), _num(command.get("sec", 0.06), "sec", 0, HOLD_MAX_S))
    if verb == "keys":
        if not isinstance(value, list) or not value:
            raise ValueError("keys takes a list of key names")
        return verb, ([_key(k) for k in value], _num(command.get("sec", 1), "sec", 0, HOLD_MAX_S))
    if verb in ("to", "click"):
        x, y = _list(value, verb, 2)
        return verb, (_num(x, "x", 0, 1), _num(y, "y", 0, 1))
    if verb == "move":
        dx, dy = _list(value, verb, 2)
        return verb, (_num(dx, "dx", -20000, 20000), _num(dy, "dy", -20000, 20000),
                      _num(command.get("sec", 0.4), "sec", 0, MOVE_MAX_S))
    if verb in ("fire", "wait"):
        return verb, (_num(value, verb, 0, HOLD_MAX_S if verb == "fire" else 3600),)
    if value is not True:
        raise ValueError('stop is {"stop": true}')
    return verb, ()
