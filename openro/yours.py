"""What the person or their agent added or changed inside Open-Ro's own folders. No update ever loses any of it."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

PROGRAM = {"openro", "ro", "ro.cmd"}  # never mixed with anything else, so that it always starts
LEFTOVERS = {"__pycache__", ".ruff_cache", ".DS_Store", "Thumbs.db", "desktop.ini"}  # made by programs, not by people
NAMED = 6


def files(top: Path):
    """Every file below, and every link as it is."""
    if top.name in LEFTOVERS:
        return
    if top.is_dir() and not top.is_symlink():
        for one in sorted(top.iterdir()):
            yield from files(one)
    elif os.path.lexists(top):
        yield top


def same(one: Path, other: Path | None) -> bool:
    """Line ends do not count: git and some editors change those by themselves."""
    def text(path: Path) -> bytes:
        return path.read_bytes().replace(b"\r\n", b"\n")
    return other is not None and one.is_file() and other.is_file() and text(one) == text(other)


def copy(here: Path, to: Path) -> bool:
    """False when a file is where a folder would have to be."""
    try:
        to.parent.mkdir(parents=True, exist_ok=True)
    except (FileExistsError, NotADirectoryError):
        return False
    shutil.copy2(here, to, follow_symlinks=False)
    return True


def carry(root: Path, into: Path, was: Path | None, aside: Path, back: bool = False) -> str:
    """Call this before what is in `into` takes the place of what is in `root`. Returns what to say about it.

    `was` is the version in `root` the way it came, or None when nobody knows that any more. A file that did not come with
    it goes along to its old place. So does one that was changed here, as long as the other version has the same one. Of
    every other file that was changed a copy goes to `aside`. `back` is for the way back, where an older copy of somebody's
    own file may lie: the one from now counts.
    """
    along, copied = [], []
    for top in sorted(into.iterdir()):
        for here in files(root / top.name):
            name = here.relative_to(root)
            new, old = into / name, was / name if was else None
            if same(here, new) or same(here, old):
                continue
            came = old is not None and old.is_file()
            stays = same(old, new) if came else not os.path.lexists(new) or (back and was is not None and new.is_file())
            if top.name not in PROGRAM and stays and copy(here, new):
                along.append(name.as_posix())
            elif copy(here, aside / name):
                copied.append(name.as_posix())
    said = f"\nKEPT the way they were, because they were made or changed here: {_named(along)}." if along else ""
    if copied and was:
        said += (f"\nCHANGED HERE before, and different in this version: {_named(copied)}. What was here is in {aside}. Look if "
                 "something in it is still needed.")
    elif copied:
        said += (f"\nIt could not be checked which files were changed here, so all {len(copied)} that are different now are also "
                 f"in {aside}, the way they were.")
    return said


def _named(names: list[str]) -> str:
    return ", ".join(names[:NAMED]) + (f" and {len(names) - NAMED} more" if len(names) > NAMED else "")


def free_folder(name: str, home: Path) -> Path:
    folder, number = home / name, 1
    while folder.exists():
        number += 1
        folder = home / f"{name}-{number}"
    return folder