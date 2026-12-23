"""Find Roblox Studio on Windows, a Mac, or Linux (where the community app Vinegar runs it)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from .. import store

VINEGAR = "org.vinegarhq.Vinegar"
LINUX = ["pgrep", "-f", "RobloxStudioBeta[.]exe"]
MAC_APPS = ("/Applications/RobloxStudio.app", "~/Applications/RobloxStudio.app")


def _windows_home() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Roblox"


def _mac_app() -> Path | None:
    return next((Path(app).expanduser() for app in MAC_APPS if Path(app).expanduser().is_dir()), None)


def _vinegar_home() -> Path:
    return Path.home() / ".var/app" / VINEGAR / "data/vinegar"


def _vinegar_window() -> str | None:
    """The sandbox that Studio runs in. After a crash the old one stays for a while, so it is found through Studio itself."""
    try:
        numbers = subprocess.run(LINUX, capture_output=True, text=True, timeout=30, check=False).stdout.split()
    except OSError:
        return None
    for number in numbers:
        try:
            about = Path(f"/proc/{number}/root/.flatpak-info").read_text(encoding="utf-8")
        except OSError:
            continue
        found = re.search(r"^instance-id=(\d+)", about, re.M)
        if found:
            return found[1]
    return None


def installed() -> bool:
    if os.name == "nt":
        return any((_windows_home() / "Versions").glob("*/RobloxStudioBeta.exe"))
    if sys.platform == "darwin":
        return _mac_app() is not None
    return any((_vinegar_home() / "versions").glob("*/RobloxStudioBeta.exe"))


def running() -> bool | None:
    """Is a Studio window open? None when this computer will not tell."""
    if os.name == "nt":
        ask = ["tasklist", "/FI", "IMAGENAME eq RobloxStudioBeta.exe", "/NH"]
    else:
        ask = ["pgrep", "-x", "RobloxStudio"] if sys.platform == "darwin" else LINUX
    try:
        said = subprocess.run(ask, capture_output=True, text=True, errors="replace", timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return "RobloxStudioBeta" in said.stdout if os.name == "nt" else said.returncode == 0


def helper_command() -> list[str]:
    """How to start Studio's agent helper on this computer."""
    if not installed():
        raise store.Stop("Roblox Studio is not on this computer yet. Show the person: ./ro clicks studio")
    if os.name == "nt":
        bat = _windows_home() / "mcp.bat"
        if bat.is_file():
            return ["cmd.exe", "/c", str(bat)]
    elif sys.platform == "darwin":
        helper = _mac_app() / "Contents/MacOS/StudioMCP"
        if helper.is_file():
            return [str(helper)]
    else:
        return _vinegar_command()
    raise store.Stop("This Roblox Studio is too old to work with an agent. Open it, let it update, then try again.")


def _vinegar_command() -> list[str]:
    home = _vinegar_home()
    prefix = home / "prefixes/studio"
    bats = list(prefix.glob("drive_c/users/*/AppData/Local/Roblox/mcp.bat"))
    named = re.search(r'"Z:(\\[^"]*\\StudioMCP\.exe)"', bats[0].read_text(encoding="utf-8", errors="replace"), re.I) if bats else None
    helper = Path(named[1].replace("\\", "/")) if named else None
    if not helper or not helper.is_file():
        found = sorted((home / "versions").glob("*/StudioMCP.exe"), key=lambda path: path.stat().st_mtime)
        helper = found[-1] if found else None
    window = _vinegar_window()
    if not helper or not window:
        raise store.Stop("Roblox Studio is not open. Open it first: ./ro studio open")
    return ["flatpak", "enter", window, "env", f"WINEPREFIX={prefix}", "WINEDEBUG=-all",
            str(home / "kombucha/bin/wine"), str(helper)]


def launch(place: Path | None = None) -> None:
    """Open a place file in Studio the same way as double-clicking it. Without one, Studio shows its start page."""
    if not installed():
        raise store.Stop("Roblox Studio is not on this computer yet. Show the person: ./ro clicks studio")
    if os.name != "nt" and sys.platform != "darwin" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise store.Stop("There is no screen for Studio to open on here (nothing is set as the display). This is not a "
                         "sign-in problem. Run this from a terminal on the computer's own desktop.")
    if os.name == "nt":
        newest = max((_windows_home() / "Versions").glob("*/RobloxStudioBeta.exe"), key=lambda path: path.stat().st_mtime)
        os.startfile(str(place or newest))  # noqa: S606 - a file this tool just built, or Studio itself
        return
    if sys.platform == "darwin":
        command = ["open", "-a", str(_mac_app()), *([str(place)] if place else [])]
    else:
        # All games, not only this one: a window that is still open would not be able to read the next game's file.
        command = ["flatpak", "run", f"--filesystem={store.games_home().resolve()}", VINEGAR, *([str(place)] if place else [])]
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
