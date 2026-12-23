"""The free Roblox tools the agent needs, at fixed versions, checked before they are used.

Each file comes from its project's own GitHub release and must match the sha256 written in toolbox.json.
They go in ~/.openro/tools: no admin rights, nothing added to PATH, and deleting that folder removes them.
"""

from __future__ import annotations

import hashlib
import io
import os
import platform
import shutil
import stat
import subprocess
import tarfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import store

PINS = Path(__file__).with_name("toolbox.json")
NEEDED = ("rojo", "lune")  # the other two make the code nicer; a game can be built without them


def pins() -> dict:
    return store.read_json(PINS, {})


def machine() -> str:
    system = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(platform.system())
    chip = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}.get(
        platform.machine().lower())
    if not system or not chip:
        raise store.Stop(f"These tools do not run on {platform.system()} {platform.machine()}.")
    return f"{system}-{chip}"


def version_of(pin: dict) -> str:
    """The version for this computer. Now and then a project stops building for one kind, and that one stays behind."""
    try:
        file = pin["files"].get(machine()) or {}
    except store.Stop:  # no version for this kind of computer at all
        file = {}
    return file.get("version") or pin["version"]


def _program(name: str, version: str) -> Path:
    inside = (pins().get(name) or {}).get("program", name)
    ending = ".exe" if os.name == "nt" and not Path(inside).suffix else ""
    return store.private_home() / "tools" / f"{name}-{version}" / (inside + ending)


def find(name: str) -> str | None:
    """The pinned copy if it is there, else one already on this computer."""
    pin = pins().get(name)
    if pin and _program(name, version_of(pin)).is_file():
        return str(_program(name, version_of(pin)))
    return None if pin and pin.get("keep") else shutil.which(name)


def need(name: str) -> str:
    return find(name) or install(name)


def fetch(url: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "open-ro"})
    try:
        with urllib.request.urlopen(request, timeout=120) as reply:
            data = reply.read(limit + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise store.Stop(f"Could not download {url} ({error}). Check the internet connection and run it again.") from None
    if len(data) > limit:
        raise store.Stop(f"{url} is bigger than it should be. Nothing was installed.")
    return data


def install(name: str) -> str:
    pin = pins().get(name)
    if not pin:
        raise store.Stop(f"Unknown tool {name}. Known: {', '.join(pins())}.")
    file = pin["files"].get("any") or pin["files"].get(machine())
    if not file:
        raise store.Stop(f"{name} has no version for {machine()}.")
    data = fetch(file["url"], file["bytes"])
    if hashlib.sha256(data).hexdigest() != file["sha256"]:
        raise store.Stop(f"The {name} download does not match its known fingerprint, so it was thrown away.")
    target = _program(name, version_of(pin))
    if pin.get("keep"):
        unpack(data, pin["keep"], store.private_home() / "tools" / f"{name}-{version_of(pin)}")
        return str(target)
    with zipfile.ZipFile(io.BytesIO(data)) as box:
        inside = next((n for n in box.namelist() if Path(n).name.lower() == target.name.lower()
                       or (pin.get("starts") and Path(n).name.startswith(pin["starts"]))), None)
        if not inside:
            raise store.Stop(f"The {name} download has no {target.name} in it.")
        program = box.read(inside)  # only the program is written, so no path in the zip is ever followed
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = target.with_name(target.name + ".new")
    fresh.write_bytes(program)
    fresh.chmod(fresh.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    os.replace(fresh, target)
    return str(target)


def unpack(data: bytes, keep: list[str], home: Path) -> None:
    """The named files of a .tar.bz2, each in its place. Nothing can land outside the folder."""
    fresh = home.with_name(home.name + ".new")
    shutil.rmtree(fresh, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:bz2") as box:
        for one in box:
            inside = one.name.partition("/")[2]  # everything is in one folder, which is not needed
            if one.isreg() and inside.startswith(tuple(keep)) and ".." not in inside.split("/"):
                file = fresh / inside
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(box.extractfile(one).read())
                file.chmod(0o755 if one.mode & 0o100 else 0o644)
    shutil.rmtree(home, ignore_errors=True)
    os.replace(fresh, home)


def installed(name: str) -> bool:
    """The pinned version is here and it starts on this computer."""
    program = _program(name, version_of(pins()[name]))
    try:
        return program.is_file() and subprocess.run([str(program), "--version"], capture_output=True,
                                                    timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def run(args) -> int:
    failed = []
    for name, pin in pins().items():
        if pin.get("later"):  # big, and only some people need it: fetched the first time it is used
            continue
        if installed(name):
            print(f"ready      {name:<7} {pin['what']}")
            continue
        try:
            install(name)
            print(f"installed  {name:<7} {pin['what']}")
        except store.Stop as problem:
            if shutil.which(name):
                print(f"ready      {name:<7} using the copy already on this computer ({problem})")
                continue
            failed.append(name)
            print(f"failed     {name:<7} {problem}")
    missing = [name for name in failed if name in NEEDED]
    print("\nThe tools are ready." if not missing else f"\nStill needed: {', '.join(missing)}.")
    return 1 if missing else 0
