#!/usr/bin/env python3
"""How the hidden Roblox client is started, and the checks that keep it off the owner's desktop and sound.

Used by sober_rig.py; live_play_scout.py re-exports these names.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from urllib.parse import quote

import sober_owner

CAPPED_BIN = Path.home() / "Work" / "scratch" / "games-20261214" / "capped"
WIDTH, HEIGHT = 1920, 1080
CAPTURE_FPS = 30
FORBIDDEN_DISPLAYS = {":0", ":0.0", ":99", ":99.0"}


def assert_safe_display(display_str: str) -> str:
    """Refuse to target the user's desktop (`:0`) or Studio (`:99`) display."""
    clean = (display_str or "").strip()
    if not clean or not clean.startswith(":"):
        raise RuntimeError(f"Invalid or empty X11 display {display_str!r}; refusing launch.")
    base = clean.split(".", 1)[0]
    if clean in FORBIDDEN_DISPLAYS or base in {":0", ":99"}:
        raise RuntimeError(f"Refusing to run on protected display {clean!r} (desktop :0 or Studio :99).")
    return clean


def assert_no_personal_sober(
    *,
    allow_shared_account: bool = False,
    isolated_data_dir: Path | None = None,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> None:
    """Refuse to launch Sober while the owner's own is running or starting, without account isolation."""
    if isolated_data_dir is not None or allow_shared_account:
        return
    res = runner(["pgrep", "-x", "sober"], capture_output=True, text=True, check=False)
    # pgrep sees the program only; a launch that is still setting up shows in flatpak ps or as `flatpak run`.
    if (res.returncode == 0 and res.stdout.strip()) or sober_owner.theirs(set(), set(), runner):
        raise RuntimeError(
            "Personal Sober process is open or starting; "
            "refusing shared-account launch to avoid kicking the owner's live session. "
            "Wait until Sober exits or pass --isolated-data-dir with a separate account."
        )


def build_ffmpeg_command(
    out_video: Path,
    *,
    fps: int = CAPTURE_FPS,
    audio_source: str | None = None,
    use_capped: bool = True,
) -> list[str]:
    """Build the continuous `grim -t ppm -` -> `capped ffmpeg` command."""
    cmd: list[str] = []
    if use_capped and CAPPED_BIN.is_file() and os.access(CAPPED_BIN, os.X_OK):
        cmd.append(str(CAPPED_BIN))
    cmd += [
        "ffmpeg",
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "ppm",
        "-framerate",
        str(fps),
        "-i",
        "-",
    ]
    if audio_source:
        cmd += ["-f", "pulse", "-i", audio_source]
    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
    ]
    if audio_source:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    else:
        cmd.append("-an")
    cmd += ["-movflags", "+faststart", str(out_video)]
    return cmd


def pactl(*args: str) -> str | None:
    """pactl's output, or None when there is no sound server or it refused."""
    try:
        res = subprocess.run(["pactl", *args], capture_output=True, text=True, check=False, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout if res.returncode == 0 else None


def desktop_shows_sober() -> bool:
    """Whether the real desktop (Hyprland) has a Sober window."""
    res = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True, check=False, timeout=5)
    try:
        clients = json.loads(res.stdout or "[]")
        return any("sober" in f"{c.get('class', '')} {c.get('initialClass', '')}".lower() for c in clients)
    except (ValueError, TypeError, AttributeError):
        return False


def sober_launch(
    place_id: int,
    *,
    rt_dir: Path,
    xdisp: str,
    isolated_data_dir: Path | None = None,
    wayland_sock: Path | None = None,
    environ: Mapping[str, str] | None = None,
    launch_data: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    """The command and environment that open the client on the hidden desktop only.

    By default it runs in the private Xwayland display `xdisp`. With `wayland_sock` it runs natively on that hidden
    Wayland desktop, which keeps the mouse working once a game locks it. `launch_data` is what the game reads as
    `Player:GetJoinData().LaunchData`.
    """
    # flatpak mounts the X socket of its own DISPLAY, whatever --env says inside: with the desktop's the game
    # opened on the owner's screen (16 Dec 2026). So the launcher itself gets only the private one.
    environ = os.environ if environ is None else environ
    env = {k: v for k, v in environ.items()
           if k not in ("DISPLAY", "WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "XAUTHORITY")}
    if wayland_sock is None:
        env["DISPLAY"] = assert_safe_display(xdisp)
        cmd = ["flatpak", "run", "--nosocket=wayland", "--nosocket=fallback-x11", "--socket=x11",
               f"--filesystem={rt_dir}", "--unset-env=WAYLAND_DISPLAY", "--unset-env=HYPRLAND_INSTANCE_SIGNATURE"]
    else:
        sock = Path(wayland_sock)
        if not sock.is_absolute() or sock.parent != Path(rt_dir):
            raise RuntimeError(f"{str(sock)!r} is not the hidden desktop's socket; refusing launch.")
        env["WAYLAND_DISPLAY"] = str(sock)  # absolute, so it can never resolve to the desktop's
        cmd = ["flatpak", "run", "--socket=wayland", "--nosocket=x11", "--nosocket=fallback-x11",
               "--unset-env=DISPLAY", "--unset-env=HYPRLAND_INSTANCE_SIGNATURE"]
    if isolated_data_dir is not None:
        cmd += [f"--filesystem={isolated_data_dir}", f"--env=XDG_DATA_HOME={isolated_data_dir}"]
    link = f"roblox://placeId={place_id}"
    if launch_data:
        link += f"&launchData={quote(launch_data, safe='')}"
    cmd += ["org.vinegarhq.Sober", link]
    return cmd, env
