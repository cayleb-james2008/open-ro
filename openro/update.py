"""`./ro update`: fetch the newest Open-Ro. Games, notes and keys are never touched, and the version before is kept."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from . import VERSION, store, toolbox, yours

HOME = "https://github.com/cayleb-james2008/open-ro"
LATEST = "https://api.github.com/repos/cayleb-james2008/open-ro/releases/latest"
MOST = 80_000_000  # bytes; Open-Ro is far smaller
OLD, FRESH = ".version-before", ".version-new"
LEAVE = {"my-games", ".git", OLD, FRESH}
BEFORE = "refs/open-ro/before"  # where git finds the version before


def as_numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def newest() -> str:
    request = urllib.request.Request(LATEST, headers={"User-Agent": "open-ro", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=6) as reply:
            tag = str(json.loads(reply.read(500_000)).get("tag_name"))
    except (OSError, ValueError, AttributeError) as error:
        raise store.Stop(f"Could not look for a newer version ({error}). Check the internet connection and try again.") from None
    found = re.fullmatch(r"v?(\d+\.\d+\.\d+)", tag)
    if not found:
        raise store.Stop(f"The newest release has a name I do not understand: {tag[:40]}")
    return found[1]


# ---------------------------------------------------------------- once a day: is there a newer one?

def _known(**more) -> dict:
    """What is remembered about newer versions. A file that cannot be read or written is no reason to stop anything."""
    path = store.private_home() / "newest.json"
    try:
        known = store.read_facts(path)
    except (store.Stop, OSError):
        known = {}
    if more:
        known.update(more)
        try:
            store.write_json(path, known)
        except OSError:
            pass
    return known


def waiting() -> str | None:
    """A newer version, asked for once a day at most. Not one the person went back from. Being offline is fine."""
    known = _known()
    if known.get("asked") != store.today():
        try:
            known = _known(asked=store.today(), version=newest())
        except store.Stop:
            known = _known(asked=store.today())
    version = str(known.get("version"))
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or version == known.get("unwanted"):
        return None
    return version if as_numbers(version) > as_numbers(VERSION) else None


# ---------------------------------------------------------------- putting a version in its place

def unpack(data: bytes, into: Path) -> None:
    """GitHub puts everything in one folder. That name is dropped, and nothing may point outside `into`."""
    with zipfile.ZipFile(io.BytesIO(data)) as box:
        rows = box.infolist()
        if sum(row.file_size for row in rows) > MOST * 4:
            raise store.Stop("The new version is bigger than it should be. Nothing was changed.")
        for row in rows:
            parts = PurePosixPath(row.filename).parts[1:]
            link = (row.external_attr >> 16) & 0o170000 == 0o120000
            if link or "\\" in row.filename or ":" in row.filename or ".." in parts or row.filename.startswith("/"):
                raise store.Stop(f"The new version has a strange file in it ({row.filename[:80]}). Nothing was changed.")
            if row.is_dir() or not parts or parts[0] in LEAVE:
                continue
            path = into.joinpath(*parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(box.read(row))
            if (row.external_attr >> 16) & 0o111:
                path.chmod(0o755)


def fetch(version: str, into: Path) -> Path:
    unpack(toolbox.fetch(f"{HOME}/archive/refs/tags/v{version}.zip", MOST), into)
    if not (into / "START.md").is_file() or installed(into) != version:
        raise store.Stop("The download is not the version it should be. Nothing was changed.")
    return into


def came_with(version: str, into: Path) -> Path | None:
    """The version that is here now, the way it once came. It tells the person's own files from Open-Ro's."""
    try:
        return fetch(version, into)
    except (store.Stop, OSError, zipfile.BadZipFile):
        return None


def installed(root: Path) -> str:
    file = root / "openro" / "__init__.py"
    found = re.search(r'^VERSION = "(\d+\.\d+\.\d+)"', file.read_text(encoding="utf-8"), re.M) if file.is_file() else None
    return found[1] if found else VERSION


def heal(root: Path) -> None:
    """A run that was cut off between two moves left one thing in the folder of the version before."""
    for old in list((root / OLD).iterdir()) if (root / OLD).is_dir() else []:
        if not os.path.lexists(root / old.name):
            old.rename(root / old.name)


def swap(source: Path, keep: Path, root: Path) -> None:
    """Everything in `source` takes its place in `root`; what was there goes to `keep`. All of it, or nothing.

    The program comes last. If the computer stops before that, the old one still runs. If it stops right between those two
    moves, `ro` and `ro.cmd` put the old one back.
    """
    keep.mkdir(parents=True)
    done = []
    try:
        for new in sorted(source.iterdir(), key=lambda one: (one.name == "openro", one.name)):
            here, was_there = root / new.name, os.path.lexists(root / new.name)
            if new.is_file() and here.is_file():  # in one move, so there always is a ./ro
                shutil.copy2(here, keep / new.name)
                os.replace(new, here)
                done.append((new, here, was_there))
                continue
            if was_there:
                here.rename(keep / new.name)
            done.append((new, here, was_there))
            new.rename(here)
    except OSError as error:
        try:
            for new, here, was_there in reversed(done):
                if os.path.lexists(here):
                    here.rename(new)
                if was_there:
                    (keep / new.name).rename(here)
        except OSError as again:
            raise store.Stop(f"A file is in use ({error}), and not everything could be put back ({again}). Restart the "
                             "computer, then run ./ro update again. It finishes what was begun.") from None
        shutil.rmtree(keep, ignore_errors=True)
        raise store.Stop(f"A file is in use ({error}), so nothing was changed. Close other programs that use this folder "
                         "and try again.") from None


def exchange(source: Path, keep: Path, root: Path, back: bool = False) -> str:
    """The version in `source` for the one in `root`, with everything that is not Open-Ro's own. Returns what to say about it."""
    have = installed(root)
    aside = yours.free_folder(have, store.games_home() / "changed-files")
    try:
        said = yours.carry(root, source, came_with(have, root / FRESH / "was"), aside, back)
        swap(source, keep, root)
    except BaseException:
        shutil.rmtree(aside, ignore_errors=True)  # only copies: everything is still in its place
        raise
    return said


def install(version: str, root: Path) -> str:
    fresh, keep = root / FRESH, root / OLD
    shutil.rmtree(fresh, ignore_errors=True)
    try:
        fetch(version, fresh / "next")
        shutil.rmtree(keep, ignore_errors=True)
        return exchange(fresh / "next", keep, root)
    except (OSError, zipfile.BadZipFile) as error:
        raise store.Stop(f"The new version could not be unpacked ({error}). Nothing was changed.") from None
    finally:
        shutil.rmtree(fresh, ignore_errors=True)


def undo(root: Path) -> str:
    keep, fresh = root / OLD, root / FRESH
    if not keep.is_dir():
        return undo_by_git(root)
    shutil.rmtree(fresh, ignore_errors=True)
    said = exchange(keep, fresh / "now", root, back=True)
    shutil.rmtree(keep, ignore_errors=True)
    (fresh / "now").rename(keep)
    shutil.rmtree(fresh, ignore_errors=True)
    return said


# ---------------------------------------------------------------- a folder that came from `git clone`

def git(root: Path, *words: str) -> str | None:
    """What git says, or None when it says no or is not there."""
    if not (root / ".git").exists() or not shutil.which("git"):
        return None
    try:
        done = subprocess.run(["git", *words], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None if done.returncode else done.stdout.strip()


def by_git(version: str, root: Path) -> bool:
    """Git moves on to the release and leaves every other file alone. It refuses when a file that was changed here is in the
    way, or when this is another git folder. Then the new version comes the same way as for everybody else."""
    before = git(root, "rev-parse", "HEAD")
    if (not before or git(root, "fetch", "--quiet", HOME, f"refs/tags/v{version}") is None
            or git(root, "merge", "--quiet", "--ff-only", "FETCH_HEAD") is None or installed(root) != version):
        return False
    git(root, "update-ref", BEFORE, before)
    shutil.rmtree(root / OLD, ignore_errors=True)  # an older one, and the way back leads to the version before this one
    return True


def undo_by_git(root: Path) -> str:
    before, now = git(root, "rev-parse", "--verify", "--quiet", BEFORE), git(root, "rev-parse", "HEAD")
    if not before or not now:
        raise store.Stop("There is no version from before to go back to.")
    if git(root, "reset", "--quiet", "--keep", before) is None:
        raise store.Stop("Git does not go back, because a file that is different in the version before was changed here. "
                         "Nothing was changed. See which: git status")
    git(root, "update-ref", BEFORE, now)
    return ""


# ---------------------------------------------------------------- the command

def add_args(parser) -> None:
    parser.add_argument("--undo", action="store_true", help="go back to the version before")


def run(args) -> int:
    root, version = store.ROOT, None if args.undo else newest()
    with store.only_one("update", wait=2):
        heal(root)
        have = installed(root)  # another run may have been faster
        if args.undo:
            said = undo(root)
            _known(unwanted=have)
            print(f"Back to {installed(root)}. Games, notes and keys were not touched.{said}\n"
                  "Run ./ro update --undo again to return to the newer one.")
            return 0
        if as_numbers(version) <= as_numbers(have):
            print(f"This is the newest version: {have}")
            return 0
        said = "" if by_git(version, root) else install(version, root)
    print(f"Updated from {have} to {version}. Games, notes and keys were not touched.{said}\nWhat is new: {HOME}/releases\n"
          "Read AGENTS.md again, it may have changed. Something wrong with it? ./ro update --undo")
    return 0