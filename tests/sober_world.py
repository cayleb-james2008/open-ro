"""A stand-in desktop for the rig: fake flatpak, hyprctl, systemd-run, pactl, /proc and clock. Nothing real runs.

It models what Sober does: one instance at a time. A second one that looks while the first is still there writes
"already running" to its log, shows a dialog and ends when that is closed.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import sober_rig  # noqa: E402

try:
    import sober_owner
    import sober_watch
except ImportError:  # so these tests can be run against the rig as it was
    sober_owner = sober_watch = None

APP = "org.vinegarhq.Sober"
LINK = "roblox-player:1+launchmode:play+gameinfo:SECRET-TICKET%3A+$HOME"
OURS, HIS = 2_000_000_000, 500
LOOKS_AT = 2.4  # seconds after its launch that Sober looks for another instance (13:37:11.9 -> 14.3 on the day)


def launcher(*args):
    return ["/usr/bin/flatpak", "run", "--branch=stable", "--arch=x86_64", "--command=sober",
            "--file-forwarding", APP, "--", *args]


class World:
    def __init__(self, tmp_path):
        self.proc, self.logs = tmp_path / "proc", tmp_path / "sober_logs"
        self.proc.mkdir()
        self.logs.mkdir()
        self.now, self.instances, self.window = 0.0, {}, False
        self.ran, self.popen, self.killed = [], [], []
        self.ours_dies_at = self.ours_gone_at = None
        self.kill_delay, self.ours_ignores_kill = 0.3, False
        self.his = None  # "starting" | "refused" | "open"
        self.looks_at = self.refused_at = None
        self.closes_after = 2.0  # his error dialog ends this long after ours is gone; None: it stays
        self.relaunch_works = True
        self.ps_failures = 0  # this many `flatpak ps` calls fail once ours is gone
        self.later = []  # (time, what happens then), for things he does while the rig is giving his back
        self.ours_pid_known = True  # flatpak ps can list an instance a moment before it knows its pid

    # --- clock ---
    def clock(self):
        return SimpleNamespace(monotonic=lambda: self.now, time=lambda: 1_000_000.0 + self.now, sleep=self.sleep)

    def sleep(self, seconds):
        assert self.now < 600, "the stand-in clock ran away"
        self.now += seconds
        self.tick()

    def tick(self):
        while self.later and self.now >= self.later[0][0]:
            self.later.pop(0)[1]()
        if self.ours_dies_at is not None and self.now >= self.ours_dies_at:
            self.ours_dies_at, self.ours_gone_at = None, self.now
            self.remove("111", OURS)
        if self.his == "starting" and self.now >= self.looks_at:
            self.window = True
            if "111" in self.instances:
                self.his, self.refused_at = "refused", self.now
                self.log("FATAL: Crash: An instance of Sober is already running.\n")
            else:
                self.his = "open"
                self.log("info: app: lifecycle: logging_started\n")
        if (self.his == "refused" and self.closes_after is not None and self.ours_gone_at is not None
                and self.now >= max(self.ours_gone_at, self.refused_at) + self.closes_after):
            self.close_his()

    def log(self, text):
        """Sober names each run's log after its start time, so names sort by age."""
        path = self.logs / f"{self.now:09.3f}.log"
        path.write_text(text)
        os.utime(path, (1_000_000.0 + self.now,) * 2)

    # --- processes ---
    def process(self, pid, argv, ppid=1, name="x"):
        folder = self.proc / str(pid)
        (folder / "task" / str(pid)).mkdir(parents=True, exist_ok=True)
        (folder / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in argv))
        (folder / "status").write_text(f"Name:\t{name}\nPPid:\t{ppid}\n")
        (folder / "task" / str(pid) / "children").write_text("")

    def remove(self, instance, pid):
        self.instances.pop(instance, None)
        for each in (pid, pid + 1):
            (self.proc / str(each) / "cmdline").unlink(missing_ok=True)

    def owner_opens(self, argv=None, *, instance="999", pid=HIS, listed=True):
        """His launch: argv is what /proc shows for the launcher (flatpak run, or bwrap once it has taken over)."""
        self.process(pid, argv or launcher("@@u", "@@"))
        if listed:
            self.instances[instance] = (pid, pid + 1)
        self.his, self.looks_at, self.window = "starting", self.now + LOOKS_AT, False

    def close_his(self):
        self.remove("999", HIS)
        self.his, self.window = None, False

    # --- programs ---
    def run(self, cmd, **kw):
        self.ran.append(cmd)
        self.tick()
        out, code = "", 0
        if cmd[:2] == ["flatpak", "ps"] and self.ours_gone_at is not None and self.ps_failures:
            self.ps_failures -= 1
            code = 1
        elif cmd[:2] == ["flatpak", "ps"]:
            columns = cmd[2].split("=")[1].split(",")
            for ident, (pid, child) in self.instances.items():
                if ident == "111" and not self.ours_pid_known:
                    pid = child = ""
                row = {"instance": ident, "pid": pid, "child-pid": child, "application": APP}
                out += "\t".join(str(row[c]) for c in columns) + "\n"
        elif cmd[:2] == ["flatpak", "kill"]:
            self.killed.append(cmd[2])
            if cmd[2] == "111" and not self.ours_ignores_kill and self.ours_dies_at is None:
                self.ours_dies_at = self.now + self.kill_delay
        elif cmd[0] == "systemd-run":
            if self.relaunch_works:
                self.owner_opens(cmd[cmd.index("--") + 1:], instance="1000", pid=600)
        elif cmd[0] == "hyprctl":
            out = json.dumps([{"class": APP, "initialClass": "sober"}] if self.window else [])
        elif cmd[0] == "pgrep":
            code = 1  # his `sober` program is not up yet: the case pgrep misses
        elif cmd[:2] == ["pactl", "load-module"]:
            out = "42\n"
        return subprocess.CompletedProcess(cmd, code, out, "")

    def spawn(self, cmd, **kw):
        world = self
        ours = APP in cmd

        class Proc:
            pid, stdin = OURS if ours else OURS + 10 + len(world.popen), None
            args = cmd

            def poll(self):
                return None if ours and world.ours_gone_at is None else 0

            def terminate(self):
                pass

            def wait(self, timeout=None):
                return 0

        if ours:
            self.process(OURS, cmd)
            self.instances["111"] = (OURS, OURS + 1)
        self.popen.append(Proc())
        return self.popen[-1]

    # --- what the tests ask ---
    def relaunches(self):
        return [c[c.index("--") + 1:] for c in self.ran if c[0] == "systemd-run"]

    def launched_ours(self):
        return any(APP in p.args for p in self.popen)


def install(monkeypatch, tmp_path):
    world = World(tmp_path)
    monkeypatch.setattr(sober_rig.subprocess, "run", world.run)
    monkeypatch.setattr(sober_rig.subprocess, "Popen", world.spawn)
    monkeypatch.setattr(sober_rig.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(sober_rig, "SCRATCH_ROOT", tmp_path / "scratch")

    def discover(rig, seen):
        (rig.rt_dir / "wayland-1").touch()
        return "sock", ":57"

    monkeypatch.setattr(sober_rig.IsolatedSoberRig, "_discover_display", discover)
    monkeypatch.setattr(sober_rig.IsolatedSoberRig, "_grim_pump", lambda self: None)
    monkeypatch.setattr(sober_rig.IsolatedSoberRig, "_watch", lambda self: None)  # the tests look by hand
    if sober_owner:
        monkeypatch.setattr(sober_owner, "PROC", world.proc)
        monkeypatch.setattr(sober_owner, "LOGS", world.logs)
        monkeypatch.setattr(sober_owner, "time", world.clock())
        monkeypatch.setattr(sober_watch, "time", world.clock())
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "abc")
    return world
