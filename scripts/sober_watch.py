#!/usr/bin/env python3
"""The rig's watch over the owner's desktop: step aside the moment he opens Roblox, then see that he has it.

Mixed into sober_rig.IsolatedSoberRig, which owns the processes. Only the instances this rig launched are ever ended.
"""

from __future__ import annotations

import re
import subprocess
import sys
import time

import sober_owner
from sober_launch import desktop_shows_sober, pactl

OWNER_OPEN = "the owner opened Roblox: his is open, ours stepped aside"
OWNER_NOT_OPEN = "the owner opened Roblox: ours stepped aside, but his is NOT open"
OWNER_CLOSED = "the owner opened Roblox: ours stepped aside; he has closed his since"
LEAKED = "our own window leaked to the desktop"


class DesktopWatch:
    def _init_watch(self) -> None:
        self.escaped: str | None = None  # why the visit must end now
        self.notes: list[str] = []  # after stop(): what happened to his Roblox, the verdict last
        self.owner_seen = False
        self.owner_command: list[str] | None = None  # may hold a sign-in ticket: never print it
        self.launched_at = 0.0
        self.his_settled = False  # his ran its few seconds beside no client of ours
        self._his_up_since: float | None = None
        self._own_ids: set[str] = set()

    def mark_launch(self) -> None:
        self.launched_at = time.time()

    def own_pids(self) -> set[int]:
        return set(sober_owner.tree(self.sober_proc.pid)) if self.sober_proc else set()

    def own_instances(self) -> list[str]:
        """The flatpak instances this rig launched; never one the owner opened."""
        if self.sober_proc is None:
            return []
        mine, listed = self.own_pids(), sober_owner.instances(subprocess.run)
        self._own_ids |= {ident for ident, pids in listed if mine & set(pids)}
        return [ident for ident, _ in listed if ident in self._own_ids]

    def kill_own_sober(self) -> None:
        for instance in self.own_instances():
            subprocess.run(["flatpak", "kill", instance], capture_output=True, check=False, timeout=10)

    def owner_pids(self) -> set[int]:
        self.own_instances()  # learn which are ours first
        return sober_owner.theirs(self.own_pids(), self._own_ids, subprocess.run)

    def notice_owner(self) -> bool:
        """Whether he has a Sober up or starting; the first time, remember what he started."""
        try:
            found = self.owner_pids()
        except (OSError, subprocess.SubprocessError) as error:
            print(f"live_play_scout: cannot list Sober instances: {type(error).__name__}", file=sys.stderr)
            return False
        if not found:
            return False
        self.owner_seen = True
        self.owner_command = self.owner_command or sober_owner.launch_command(found)
        self.escaped = self.escaped or "the owner opened Roblox; ours is stepping aside"
        return True

    def _watch_his(self) -> None:
        """Once ours is gone: has his had its few seconds? Then closing it later is his own doing."""
        if not self.owner_seen or self.his_settled:
            return
        if self.own_instances() or not self.owner_pids() or sober_owner.refused_since(self.launched_at):
            self._his_up_since = None
            return
        if self._his_up_since is None:
            self._his_up_since = time.monotonic()
        self.his_settled = time.monotonic() - self._his_up_since >= sober_owner.SETTLE_S

    def check_desktop(self) -> None:
        if self.escaped:
            self._watch_his()
            return
        if not self.notice_owner():
            if not desktop_shows_sober():
                return
            if not self.notice_owner():  # his may have appeared between the two looks
                self.escaped = LEAKED
        self.kill_own_sober()

    def _ours_gone(self) -> bool:
        deadline = time.monotonic() + 10.0
        while self.own_instances() or self.sober_proc.poll() is None:
            if time.monotonic() >= deadline:
                return False
            time.sleep(sober_owner.POLL_S)
        return True

    def hand_back(self) -> None:
        """After ours is torn down: if he opened Roblox, see that it is open. Fills `notes`."""
        if self.sober_proc is None:  # never launched, so nothing of his was touched
            return
        if not (self.notice_owner() or self.owner_seen):
            self.notes = [LEAKED] if self.escaped else []
            return
        try:
            if not self._ours_gone():
                self.notes = ["ours would not end, so nothing was started", OWNER_NOT_OPEN]
                return
            if self.his_settled and not self.owner_pids():
                self.notes = ["his had opened and was closed later, not by this visit", OWNER_CLOSED]
                return
            opened, what = sober_owner.give_back(self.owner_command, self.owner_pids, self.launched_at,
                                                 subprocess.run)
        except (OSError, subprocess.SubprocessError) as error:
            opened, what = False, f"could not check on his: {type(error).__name__}"
        self.notes = [what, OWNER_OPEN if opened else OWNER_NOT_OPEN]

    def _move_sound(self) -> None:
        """Sober does not always honour PULSE_SINK. While it is the only Sober, its streams are moved over."""
        if not self.sink_module or self.owner_pids():
            return
        for block in re.split(r"\n(?=Sink Input #)", pactl("list", "sink-inputs") or ""):
            found = re.match(r"Sink Input #(\d+)", block)
            if found and re.search(r'application\.(process\.binary|name) = "[^"]*sober', block, re.I):
                pactl("move-sink-input", found[1], self.sink)

    def _watch(self) -> None:
        moved = 0.0
        while not self._capture_stop.wait(sober_owner.POLL_S):
            try:
                self.check_desktop()
                if not self.escaped and time.monotonic() - moved >= 2.0:
                    self._move_sound()
                    moved = time.monotonic()
            except (OSError, subprocess.SubprocessError) as error:
                print(f"live_play_scout: desktop watch failed: {error}", file=sys.stderr, flush=True)
