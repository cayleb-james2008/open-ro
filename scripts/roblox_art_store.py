#!/usr/bin/env python3
"""Where the store picture numbers are kept (roblox_art_stats.py), outside every git checkout.

~/.local/share/openro/art-stats/<universe id>/numbers.jsonl (OPENRO_ART_STATS moves the folder).
Lines are only ever added: a number Roblox restates is a new line and the newest one counts, a line cut off by
a crash is skipped, and a number that did not change adds nothing.
"""
import datetime as dt
import fcntl
import json
import os
from pathlib import Path


def folder(universe: int) -> Path:
    base = os.environ.get("OPENRO_ART_STATS")
    return (Path(base) if base else Path.home() / ".local/share/openro/art-stats") / str(universe)


def read(universe: int) -> list:
    path = folder(universe) / "numbers.jsonl"
    rows = []
    for line in path.read_text(errors="replace").splitlines() if path.is_file() else []:
        try:
            row = json.loads(line)
        except ValueError:
            continue  # half written
        if isinstance(row, dict) and "kind" in row:
            rows.append(row)
    return rows


def append(universe: int, rows: list) -> None:
    if not rows:
        return
    path = folder(universe) / "numbers.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as out:
        fcntl.flock(out, fcntl.LOCK_EX)
        if out.seek(0, os.SEEK_END):
            out.seek(-1, os.SEEK_END)
            if out.read(1) != b"\n":
                out.write(b"\n")  # a half-written last line stays alone on its own line
        out.write("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows).encode())


def merged(rows: list) -> dict:
    """{(source, day, picture id): {metric: newest value seen}}. A number Roblox stops sending stays."""
    found = {}
    for row in rows:
        if row["kind"] == "day":
            found.setdefault((row["src"], row["day"], row["id"]), {}).update(row["m"])
    return found


def changed(rows: list, fresh: dict, at: str) -> list:
    """The lines to add so that `merged` also holds `fresh` ({(source, day, id): {metric: value}})."""
    old = merged(rows)
    lines = []
    for (src, day, who), metrics in sorted(fresh.items()):
        news = {name: value for name, value in metrics.items() if old.get((src, day, who), {}).get(name) != value}
        if news:
            lines.append({"kind": "day", "src": src, "day": day, "id": who, "m": news, "at": at})
    return lines


def latest(rows: list, kind: str) -> dict | None:
    return next((row for row in reversed(rows) if row["kind"] == kind), None)


def day_of(stamp: str) -> dt.date:
    return dt.date.fromisoformat(stamp[:10])
