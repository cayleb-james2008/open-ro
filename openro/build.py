"""Turn a game's files into one place file that Studio and Roblox can open."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from . import by_hand, store, toolbox

BUSY = 120  # seconds; comparing a very big game with what was made in Studio takes a while


def project(slug: str) -> Path:
    folder = store.game_dir(slug) / "project"
    if (store.games().get(slug) or {}).get("theirs"):
        raise store.Stop(f"{slug} is kept on Roblox, so there are no files to build here. Work on it in Studio: ./ro play {slug}")
    if not (folder / "default.project.json").is_file():
        raise store.Stop(f"{slug} has no project folder yet. Make one: ./ro new --game {slug}")
    return folder


def place_file(slug: str) -> Path:
    return project(slug) / "build" / f"{slug}.rbxl"


def alone(place: Path):
    """The built game is replaced by one run at a time."""
    return store.lock(place.parent / "build.lock", BUSY, "Another run is building this game. Wait for it to finish, then try again.")


def build(slug: str) -> Path:
    """Builds next to the real file and returns the new one, so a mistake never costs the last good build."""
    folder = project(slug)
    fresh = folder / "build" / f"new-{os.getpid()}.rbxl"  # two runs can build at once
    fresh.parent.mkdir(exist_ok=True)
    for left in fresh.parent.glob("new*.rbxl"):  # by a run that was cut off
        if left == fresh or time.time() - left.stat().st_mtime > 3600:
            left.unlink(missing_ok=True)
    done = subprocess.run([toolbox.need("rojo"), "build", "default.project.json", "--output", str(fresh)], cwd=folder,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
    if done.returncode or not fresh.is_file():
        raise store.Stop(f"The game could not be built. Fix this and build again:\n{(done.stderr or done.stdout)[-1500:]}")
    return fresh


def move_in(fresh: Path, place: Path) -> None:
    try:
        with alone(place):
            by_hand.put_aside(place, fresh)
            store.patiently(lambda: os.replace(fresh, place))
            by_hand.remember(place)
    except PermissionError:
        raise store.Stop(f"{place.name} is in use by another program. Close that Studio window, then try again.") from None
    finally:
        fresh.unlink(missing_ok=True)


def add_args(parser) -> None:
    parser.add_argument("game", nargs="?", help="which game; leave out for the one you worked on last")


def run(args) -> int:
    slug, _ = store.pick(args.game)
    place = place_file(slug)
    move_in(build(slug), place)
    print(f"Built {place} ({place.stat().st_size // 1024} KB). See it: ./ro play {slug}")
    return 0