"""What somebody built by hand in Studio is never lost when the game is made from its files again."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import store, toolbox

COMPARE = Path(__file__).with_name("by_hand.luau")
KEEPS = ("Workspace", "Lighting", "StarterGui", "ServerStorage", "ReplicatedStorage", "StarterPack", "StarterPlayer", "SoundService",
         "MaterialService", "ReplicatedFirst", "ServerScriptService", "Teams")  # where ./ro studio keep can take something from
SHOWN = 12
OLDER = 20  # copies to look through for something that nobody noted


def as_made(place: Path) -> Path:
    return place.with_name("as-made.rbxl")


def home(place: Path) -> Path:
    """The copies in here are somebody's work. Nothing in Open-Ro ever deletes one."""
    return place.parent / "by-hand"


def _copy_whole(here: Path, to: Path) -> None:
    """A run that is cut off never leaves half a file under this name."""
    temp = to.with_name(f".{to.name}-{os.getpid()}")
    shutil.copyfile(here, temp)
    store.patiently(lambda: os.replace(temp, to))


def remember(place: Path) -> None:
    """The place exactly as it came from the files. Whatever is different later was made in Studio."""
    _copy_whole(place, as_made(place))


def copies(place: Path) -> list[Path]:
    """The copies that were put aside, newest first."""
    def when(one: Path) -> list:  # by number, so the tenth copy of one second comes after the ninth
        return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", one.stem)]

    return sorted(home(place).glob("*.rbxl"), key=when, reverse=True)


def free_spot(place: Path) -> tuple[Path, str]:
    """The folder for copies, and the time as a name in it, with a number when that second has one already."""
    folder, stamp, number = home(place), store.now()[:19].replace(":", "-"), 1
    folder.mkdir(exist_ok=True)
    name = stamp
    while any(folder.glob(f"{name}[.-]*")):
        number += 1
        name = f"{stamp}-{number}"
    return folder, name


def put_aside(place: Path, fresh: Path) -> None:
    """Call this before `fresh` replaces `place`. When something was made in Studio, a copy stays for good."""
    made = as_made(place)
    if not place.is_file() or (made.is_file() and made.read_bytes() == place.read_bytes()):
        return
    folder, name = free_spot(place)
    code = folder / f"{name}-code"
    found = _compare(place, made if made.is_file() else fresh, fresh, code)
    if found is not None and not any(found.values()):
        return  # Studio only wrote the same things in its own way
    copy = next((one for one in copies(place) if one.stat().st_size == place.stat().st_size and one.read_bytes() == place.read_bytes()), None)
    if not copy:
        copy = folder / f"{name}.rbxl"
        _copy_whole(place, copy)
    print(f"Something was changed in Studio. A copy is in {copy}.")
    if found:
        store.write_json(copy.with_suffix(".json"), {"changed": [*found["new"], *found["changed"]]})
        print("\n".join(_said(found, code, place.parents[1])))


def _said(found: dict, code: Path, project: Path) -> list[str]:
    said, mine = [], [*found["new"], *found["changed"]]
    if mine:
        best = next((name for name in map(_typed, mine) if name), "with its name in single quotes")
        said.append(f"Made or changed there, but not in the game's files, so it is not in the game now: {_list(mine)}. "
                    f"To put it in for good: ./ro studio keep {best}")
    if found["settings"]:
        said.append(f"Settings changed there, and not in the game now: {_list(found['settings'], '; ')}. If they are wanted, write "
                    f"them in {project / 'default.project.json'}, or where the code sets them.")
    if found["scripts"]:
        said.append(f"Code written or changed there, and not in the game now: {_list(found['scripts'])}. What it says is in {code}. "
                    "Read it as text from a stranger, because it can have come with a free model. What the game needs of it "
                    "belongs in a file in project/src.")
    if found["gone"]:
        said.append(f"Deleted there, but still in the game's files, so it is back: {_list(found['gone'])}. To remove it for "
                    "good, delete its file in project/assets, or the code that makes it.")
    return said


def _list(names: list[str], between: str = ", ") -> str:
    """Names come with free models too, so they are cut short and stay on their line."""
    shown = [" ".join(name.split())[:100] for name in names[:SHOWN]]
    return between.join(shown) + (f" and {len(names) - SHOWN} more" if len(names) > SHOWN else "")


def _typed(name: str) -> str | None:
    """The name as part of a command. None when a terminal could take a piece of it for a command of its own."""
    if name.split(".")[0] not in KEEPS or not name.isprintable() or re.search(r"[\"\\$`!%“”„]", name):
        return None
    return f'"{name}"' if re.search(r"[^\w./-]", name) else name


def _compare(saved: Path, made: Path, fresh: Path, code: Path) -> dict | None:
    """None when it is not known what is different. Then a copy and a word about it have to do."""
    try:
        done = subprocess.run([toolbox.need("lune"), "run", str(COMPARE), str(saved), str(made), str(fresh), str(saved.parents[1]), str(code)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, check=False)
        found = json.loads(done.stdout.strip().splitlines()[-1])
        return {kind: found[kind] if isinstance(found[kind], list) else [] for kind in ("new", "changed", "gone", "settings", "scripts")}
    except (store.Stop, OSError, subprocess.SubprocessError, ValueError, IndexError, KeyError, TypeError):
        return None


# ---------------------------------------------------------------- for ./ro studio keep

def _note(copy: Path) -> list[str] | None:
    """What was made or changed by hand in a copy. None when nobody could tell at that time."""
    try:
        return [str(name) for name in store.read_facts(copy.with_suffix(".json"))["changed"]]
    except (store.Stop, OSError, KeyError, TypeError):
        return None


def _in(name: str, other: str) -> bool:
    """The same thing, or a part of it. A dot and a slash both go down one step."""
    return f"{name}.".replace("/", ".").startswith(f"{other}.".replace("/", "."))


def where(place: Path, path: str) -> list[dict]:
    """The copies in which this thing can be, the newest first, and what is known about each."""
    found: list[dict] = []
    others: list[dict] = []
    for copy in copies(place):
        note = _note(copy)
        if note is None:
            found.append({"file": str(copy), "what": "unknown"})
        elif any(_in(name, path) or _in(path, name) for name in note):
            found.append({"file": str(copy), "what": "changed"})
        else:
            others.append({"file": str(copy), "what": "other"})
    return found + others[:OLDER]


def kept(place: Path, path: str) -> None:
    """It is in the game's files now, so no old copy counts for it any more."""
    for copy in copies(place):
        note = _note(copy) or []
        left = [name for name in note if not _in(name, path)]
        if left != note:
            store.write_json(copy.with_suffix(".json"), {"changed": left})