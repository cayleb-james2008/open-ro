#!/usr/bin/env python3
"""The hidden desktop with the Roblox client on it: headless Sway, Sober, a recorder, and the watch that stops it.

live_play_scout.py drives it from a vision model; live_visit.py drives it one command at a time.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import studio_seat  # noqa: E402
from sober_launch import (  # noqa: E402
    CAPTURE_FPS,
    HEIGHT,
    WIDTH,
    assert_no_personal_sober,
    assert_safe_display,
    build_ffmpeg_command,
    desktop_shows_sober,
    pactl,
    sober_launch,
)

SCRATCH_ROOT = Path.home() / "Work" / "scratch" / "live-play-scout"


class IsolatedSoberRig:
    """Manages an isolated headless Sway + Xwayland + Sober + grim/ffmpeg process tree.

    Owns and terminates ONLY PIDs spawned by this instance. Never signals external processes.
    `native=True` opens the client on the hidden Wayland desktop instead of Xwayland (drive it with wayland_hands.py;
    XTest does not reach it).
    """

    def __init__(
        self,
        *,
        place_id: int,
        slug: str,
        out_dir: Path,
        isolated_data_dir: Path | None = None,
        allow_shared_account: bool = False,
        fps: int = CAPTURE_FPS,
        native: bool = False,
    ) -> None:
        self.place_id = int(place_id)
        self.slug = slug
        self.out_dir = Path(out_dir)
        self.isolated_data_dir = Path(isolated_data_dir) if isolated_data_dir else None
        self.allow_shared_account = allow_shared_account
        self.fps = fps
        self.native = native
        self.rt_dir = SCRATCH_ROOT / f"{slug}-{os.getpid()}-rt"
        self.sway_sock: str | None = None
        self.xdisp: str | None = None
        self.sway_proc: subprocess.Popen | None = None
        self.sober_proc: subprocess.Popen | None = None
        self.ffmpeg_proc: subprocess.Popen | None = None
        self._capture_stop = threading.Event()
        self._capture_thread: threading.Thread | None = None
        self._owned_pids: list[int] = []
        self.sink = f"openro_scout_{os.getpid()}"
        self.sink_module: str | None = None
        self.escaped: str | None = None
        self._watch_thread: threading.Thread | None = None
        self.latest_frame = self.out_dir / "latest_frame.png"
        self.full_video = self.out_dir / "full_capture.mp4"

    def _base_user_xdg(self) -> str:
        return os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"

    def _sway_env(self) -> dict[str, str]:
        env = dict(os.environ)
        for k in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "SWAYSOCK"):
            env.pop(k, None)
        env["XDG_RUNTIME_DIR"] = str(self.rt_dir)
        env["WLR_BACKENDS"] = "headless"
        env["WLR_LIBINPUT_NO_DEVICES"] = "1"
        env["WLR_RENDERER"] = "gles2"
        return env

    def _discover_display(self, pre_existing: set[str]) -> tuple[str, str]:
        deadline = time.time() + 15.0
        while time.time() < deadline:
            socks = sorted(self.rt_dir.glob("sway-ipc.*.sock"))
            if socks:
                sway_sock = str(socks[0])
                x11_dir = Path("/tmp/.X11-unix")
                candidates = []
                if x11_dir.is_dir():
                    for p in sorted(x11_dir.iterdir()):
                        if p.name.startswith("X") and p.name[1:].isdigit():
                            disp = f":{p.name[1:]}"
                            if disp not in pre_existing and disp not in {":0", ":99"}:
                                candidates.append(disp)
                for disp in candidates:
                    try:
                        from Xlib import display as xdisplay  # noqa: PLC0415

                        d = xdisplay.Display(disp)
                        w, h = d.screen().width_in_pixels, d.screen().height_in_pixels
                        d.close()
                        if w == WIDTH and h == HEIGHT:
                            return sway_sock, assert_safe_display(disp)
                    except Exception:
                        continue
            time.sleep(0.25)
        raise RuntimeError("Headless Sway + Xwayland did not publish a safe 1920x1080 display within 15s.")

    def wayland_socket(self) -> Path:
        """The hidden desktop's socket, never the owner's."""
        found = [p for p in sorted(self.rt_dir.glob("wayland-*")) if not p.name.endswith(".lock")]
        if not found:
            raise RuntimeError("no hidden desktop socket yet; not opening the client")
        return found[0]

    def start(self) -> dict[str, Any]:
        assert_no_personal_sober(
            allow_shared_account=self.allow_shared_account,
            isolated_data_dir=self.isolated_data_dir,
            runner=subprocess.run,
        )
        # proposed(claude, 2026-12-16): no launch unless a window on the desktop would be seen and purchases read.
        if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or not shutil.which("hyprctl"):
            raise RuntimeError("cannot watch the desktop for a leaked Sober window (no Hyprland session); not launching")
        if not shutil.which("tesseract"):
            raise RuntimeError("tesseract is not installed, so purchase prompts could not be seen; not launching")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.rt_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.rt_dir, 0o700)

        x11_dir = Path("/tmp/.X11-unix")
        pre_existing = (
            {f":{p.name[1:]}" for p in x11_dir.iterdir() if p.name.startswith("X") and p.name[1:].isdigit()}
            if x11_dir.is_dir()
            else set()
        )

        conf = self.rt_dir / "sway.conf"
        conf.write_text(
            f"xwayland enable\n"
            f"output HEADLESS-1 resolution {WIDTH}x{HEIGHT} scale 1\n"
            f"default_border none\n"
            f"for_window [all] fullscreen enable\n",
            encoding="utf-8",
        )
        sway_env = self._sway_env()
        sway_log = open(self.out_dir / "sway.log", "wb")
        self.sway_proc = subprocess.Popen(
            ["sway", "-c", str(conf)],
            env=sway_env,
            stdin=subprocess.DEVNULL,
            stdout=sway_log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self._owned_pids.append(self.sway_proc.pid)

        self.sway_sock, self.xdisp = self._discover_display(pre_existing)

        if self.isolated_data_dir is not None:
            self.isolated_data_dir.mkdir(parents=True, exist_ok=True)
        sober_cmd, sober_env = sober_launch(
            self.place_id,
            rt_dir=self.rt_dir,
            xdisp=self.xdisp,
            isolated_data_dir=self.isolated_data_dir,
            wayland_sock=self.wayland_socket() if self.native else None,
        )
        # The game plays into a silent sink of its own, so a recording never holds the desktop's sound.
        loaded = (pactl("load-module", "module-null-sink", f"sink_name={self.sink}") or "").strip()
        self.sink_module = loaded if loaded.isdigit() else None
        if self.sink_module:
            sober_env["PULSE_SINK"] = self.sink

        sober_log = open(self.out_dir / "sober.log", "wb")
        self.sober_proc = subprocess.Popen(
            sober_cmd,
            env=sober_env,
            stdin=subprocess.DEVNULL,
            stdout=sober_log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self._owned_pids.append(self.sober_proc.pid)

        # Start continuous grim -> capped ffmpeg + PipeWire audio pipe.
        audio_src = f"{self.sink}.monitor" if self.sink_module else None
        ff_cmd = build_ffmpeg_command(self.full_video, fps=self.fps, audio_source=audio_src, use_capped=True)
        ff_env = dict(os.environ)
        ff_env["XDG_RUNTIME_DIR"] = self._base_user_xdg()
        ff_log = open(self.out_dir / "ffmpeg.log", "wb")
        self.ffmpeg_proc = subprocess.Popen(
            ff_cmd,
            env=ff_env,
            stdin=subprocess.PIPE,
            stdout=ff_log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self._owned_pids.append(self.ffmpeg_proc.pid)

        self._capture_thread = threading.Thread(target=self._grim_pump, daemon=True)
        self._capture_thread.start()
        self._watch_thread = threading.Thread(target=self._watch, daemon=True)
        self._watch_thread.start()
        return {"display": self.xdisp, "sway_sock": self.sway_sock, "audio_source": audio_src}

    def own_instances(self) -> list[str]:
        """The flatpak instances this rig launched; never one the owner opened."""
        if self.sober_proc is None:
            return []
        mine = set(studio_seat.tree(self.sober_proc.pid))
        res = subprocess.run(["flatpak", "ps", "--columns=instance,pid,child-pid,application"],
                             capture_output=True, text=True, check=False, timeout=10)
        rows = (line.split() for line in res.stdout.splitlines())
        return [row[0] for row in rows if len(row) >= 3 and row[-1] == "org.vinegarhq.Sober"
                and mine & {int(p) for p in row[1:-1] if p.isdigit()}]

    def kill_own_sober(self) -> None:
        for instance in self.own_instances():
            subprocess.run(["flatpak", "kill", instance], capture_output=True, check=False, timeout=10)

    def check_desktop(self) -> None:
        if not self.escaped and desktop_shows_sober():
            self.escaped = ("a Sober window is on the real desktop (the scout's leaked, or the owner opened it); "
                            "the scout stopped its own copy")
            self.kill_own_sober()

    def _move_sound(self) -> None:
        """Sober does not always honour PULSE_SINK. While it is the only Sober, its streams are moved over."""
        res = subprocess.run(["flatpak", "ps", "--columns=instance,application"], capture_output=True, text=True,
                             check=False, timeout=10)
        running = [line.split()[0] for line in res.stdout.splitlines() if line.endswith("org.vinegarhq.Sober")]
        if not self.sink_module or set(running) - set(self.own_instances()):
            return
        for block in re.split(r"\n(?=Sink Input #)", pactl("list", "sink-inputs") or ""):
            found = re.match(r"Sink Input #(\d+)", block)
            if found and re.search(r'application\.(process\.binary|name) = "[^"]*sober', block, re.I):
                pactl("move-sink-input", found[1], self.sink)

    def _watch(self) -> None:
        moved = 0.0
        while not self._capture_stop.wait(1.0):
            try:
                self.check_desktop()
                if time.monotonic() - moved >= 2.0:
                    self._move_sound()
                    moved = time.monotonic()
            except (OSError, subprocess.SubprocessError) as error:
                print(f"live_play_scout: desktop watch failed: {error}", file=sys.stderr, flush=True)

    def _grim_pump(self) -> None:
        env = dict(os.environ)
        env["XDG_RUNTIME_DIR"] = str(self.rt_dir)
        env["SWAYSOCK"] = str(self.sway_sock)
        for sock in sorted(self.rt_dir.glob("wayland-*")):
            if not sock.name.endswith(".lock"):
                env["WAYLAND_DISPLAY"] = sock.name
                break
        interval = 1.0 / max(1, self.fps)
        while not self._capture_stop.is_set():
            t0 = time.monotonic()
            res = subprocess.run(["grim", "-t", "ppm", "-"], env=env, capture_output=True, check=False)
            if res.returncode == 0 and res.stdout and self.ffmpeg_proc and self.ffmpeg_proc.stdin:
                try:
                    self.ffmpeg_proc.stdin.write(res.stdout)
                    self.ffmpeg_proc.stdin.flush()
                except OSError:
                    break
            sleep_for = interval - (time.monotonic() - t0)
            if sleep_for > 0:
                time.sleep(sleep_for)

    def grab_png(self, dest: Path) -> Path:
        env = dict(os.environ)
        env["XDG_RUNTIME_DIR"] = str(self.rt_dir)
        env["SWAYSOCK"] = str(self.sway_sock)
        for sock in sorted(self.rt_dir.glob("wayland-*")):
            if not sock.name.endswith(".lock"):
                env["WAYLAND_DISPLAY"] = sock.name
                break
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["grim", str(dest)], env=env, check=True, timeout=10)
        return dest

    def wait_until_rendered(self, timeout_s: float = 45.0) -> Path:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                self.grab_png(self.latest_frame)
                with Image.open(self.latest_frame) as im:
                    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
                if float(arr.std()) > 12.0:
                    return self.latest_frame
            except Exception:
                pass
            time.sleep(1.5)
        raise RuntimeError(f"Sober display {self.xdisp} stayed dark/unrendered after {timeout_s:.0f}s.")

    def stop(self) -> None:
        self._capture_stop.set()
        for thread in (self._capture_thread, self._watch_thread):
            if thread and thread.is_alive():
                thread.join(timeout=3.0)
        try:
            self.kill_own_sober()  # ending its launcher alone can leave the sandbox running
        except (OSError, subprocess.SubprocessError) as error:
            print(f"live_play_scout: could not stop Sober: {error}", file=sys.stderr)
        if self.ffmpeg_proc and self.ffmpeg_proc.stdin:
            try:
                self.ffmpeg_proc.stdin.close()
            except OSError:
                pass
        for proc in (self.ffmpeg_proc, self.sober_proc, self.sway_proc):
            if proc is not None and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                except OSError:
                    pass
        if self.sink_module:
            pactl("unload-module", self.sink_module)
            self.sink_module = None
        shutil.rmtree(self.rt_dir, ignore_errors=True)
