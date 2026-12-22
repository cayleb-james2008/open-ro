#!/usr/bin/env python3
"""The owner's own Roblox: how it is seen, what he started, and how it is given back to him.

Sober runs one instance at a time: a second one logs "An instance of Sober is already running", shows a dialog and
ends. So a client he opens during a visit fails unless ours is gone before it looks (about two seconds after launch,
on the one occasion measured). Nothing in this module signals a process.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path

APP = "org.vinegarhq.Sober"
PROC = Path("/proc")
LOGS = Path.home() / ".var" / "app" / APP / "data" / "sober" / "sober_logs"
REFUSED = b"An instance of Sober is already running"
POLL_S, SETTLE_S, REFUSED_WAIT_S, CONFIRM_S = 0.25, 8.0, 60.0, 5.0


def argv(pid: int) -> list[str]:
    try:
        raw = (PROC / str(pid) / "cmdline").read_bytes()
    except OSError:
        return []
    return [part.decode(errors="surrogateescape") for part in raw.split(b"\0")[:-1]]


def tree(pid: int) -> list[int]:
    """pid and every process under it."""
    found, todo = [], [pid]
    while todo:
        each = todo.pop()
        found.append(each)
        try:
            for task in (PROC / str(each) / "task").iterdir():
                todo += [int(c) for c in (task / "children").read_text().split()]
        except OSError:
            continue
    return found


def under_portal(pid: int) -> bool:
    """Whether an app's own sandbox asked for this one (flatpak-spawn), which no launch of his does."""
    for _ in range(20):
        try:
            lines = (PROC / str(pid) / "status").read_text().splitlines()
        except OSError:
            return False
        status = dict(line.split(":\t", 1) for line in lines if ":\t" in line)
        if status.get("Name") == "flatpak-portal":
            return True
        pid = int(status.get("PPid", "0"))
        if pid <= 1:
            return False
    return False


def instances(run: Callable) -> list[tuple[str, list[int]]]:
    """(instance, [pid, child pid]) of every Sober in flatpak ps. OSError when it cannot be asked: not "none"."""
    for _ in range(3):
        res = run(["flatpak", "ps", "--columns=instance,pid,child-pid,application"],
                  capture_output=True, text=True, check=False, timeout=10)
        if not res.returncode:
            break
        time.sleep(POLL_S)
    else:
        raise OSError("flatpak ps failed")
    rows = (line.split() for line in res.stdout.splitlines())
    return [(row[0], [int(p) for p in row[1:-1] if p.isdigit() and p != "0"])
            for row in rows if len(row) >= 2 and row[-1] == APP]


def is_launch(args: list[str]) -> bool:
    """A `flatpak run` of Sober, by its arguments: text that only mentions one is not a launch."""
    return len(args) > 2 and Path(args[0]).name == "flatpak" and "run" in args[1:3] and APP in args


def theirs(own_pids: set[int], own_ids: set[str], run: Callable) -> set[int]:
    """The processes of every Sober that is not this visit's, from the moment its launcher exists."""
    found = set()
    for ident, pids in instances(run):
        # One with no pid yet cannot be told from ours; a launch of his shows as `flatpak run` below meanwhile.
        if not pids or ident in own_ids or own_pids & set(pids) or under_portal(pids[0]):
            continue
        found.add(pids[0])
    running = (int(p.name) for p in PROC.iterdir() if p.name.isdigit())
    return found | {pid for pid in running if pid not in own_pids and is_launch(argv(pid))}


def launch_command(found: set[int]) -> list[str] | None:
    """What he started, to start it again. It can hold a one-time sign-in ticket: never print or log it."""
    members = [each for pid in sorted(found) for each in tree(pid)]
    for pid in members:
        if is_launch(args := argv(pid)):
            return ["flatpak", *args[1:]]
    for pid in members:  # flatpak run has handed over to bwrap: rebuild from the arguments given to `sober`
        args = argv(pid)
        for i, part in enumerate(args):
            if Path(part).name == "sober" and (i == 0 or Path(args[0]).name == "bwrap"):
                return ["flatpak", "run", APP, *args[i + 1:]]
    return None


def refused_since(since: float) -> bool:
    """Whether the newest Sober launch since then was turned away by one already running.

    Logs are named after their start time. Only the newest counts: one he opens after that is a healthy one.
    """
    for log in sorted((p for p in LOGS.glob("*.log") if p.name != "latest.log"), reverse=True):
        try:
            if log.stat().st_mtime < since:
                continue
            with log.open("rb") as handle:
                return REFUSED in handle.read(65536)
        except OSError:
            continue
    return False


def start_as_him(command: list[str], run: Callable) -> bool:
    """Start it as a unit of his user manager: the desktop's environment and its own cgroup, nothing of the visit's."""
    try:
        res = run(["systemd-run", "--user", "--quiet", "--collect", "--expand-environment=no",
                   "--description=Roblox, reopened after a visit stepped aside", "--", *command],
                  capture_output=True, text=True, check=False, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False  # the error would carry the command, so it is not passed on
    return res.returncode == 0


def give_back(command: list[str] | None, present: Callable[[], set[int]], since: float,
              run: Callable) -> tuple[bool, str]:
    """Call once ours is gone. (whether his is open, what was done). Starts his again at most once, only if ended."""
    began = time.monotonic()
    while True:
        if not present():  # twice in a row, so one missed listing is not taken for an end
            time.sleep(POLL_S)
            if not present():
                break
            continue
        refused = refused_since(since)
        if time.monotonic() - began >= (REFUSED_WAIT_S if refused else SETTLE_S):
            if refused:
                return False, "his still shows that Sober is already running; close that and open Roblox again"
            return True, "his was still running and was left alone"
        time.sleep(POLL_S)
    again = time.time()
    if not start_as_him(command or ["flatpak", "run", APP], run):
        return False, "his had ended and could not be started again"
    started, up = time.monotonic(), None
    while time.monotonic() - started < 3 * CONFIRM_S:
        if not present():
            up = None
        elif up is None:
            up = time.monotonic()
        elif time.monotonic() - up >= CONFIRM_S and not refused_since(again):
            return True, "his had ended, so it was started again" + ("" if command else " (without its arguments)")
        time.sleep(POLL_S)
    return False, "his had ended; it was started again but did not stay open"
