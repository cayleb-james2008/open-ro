#!/usr/bin/env python3
"""A real visit to a Roblox place with a real mouse and keyboard, one command at a time.

    python3 scripts/live_visit.py PLACE_ID OUTDIR [MAX_MINUTES] [--launch-data TEXT]     (default 12 minutes)

TEXT reaches the game as `Player:GetJoinData().LaunchData`: a game can use it to give our visits a save of their own.

The client runs natively on a hidden Wayland desktop (never the owner's), so the mouse keeps working once a game locks
it. Use a new OUTDIR for each visit. Append one JSON object per line to OUTDIR/cmd.jsonl (each line ends with a newline). Places are 0..1 of the screen.

    {"shot": "name"}                        one picture -> shots/name.png
    {"burst": ["name", count, every]}       `count` pictures, one each `every` seconds -> shots/name_000.png ...
    {"film": ["name", seconds, x, y, w, h]} film that part (pixels of 1920x1080) as fast as it goes, up to 30 s,
                                            while the next commands run -> film/name/name_<frame>_<milliseconds>.jpg
    {"type": "text"}                        type it
    {"key": "w", "sec": 2}                  hold one key (sec optional)
                                            Enter and Space can press a selected button, so any of these three that
                                            sends one reads the screen first and is refused on a purchase prompt
    {"keys": ["w", "space"], "sec": 1}      hold several together
    {"to": [x, y]}                          move the pointer there
    {"click": [x, y]}                       click there; on a purchase prompt it presses Cancel or nothing
    {"fire": seconds}                       hold the mouse button where the pointer is; refused on a purchase prompt
    {"move": [dx, dy], "sec": s}            move the mouse by pixels (turns a locked camera)
    {"wait": seconds}
    {"stop": true}                          end the visit; a running film is cut short and its frames are written

OUTDIR/driver.log says what was done, refused or failed; start sending commands after "mouse and keyboard ready".
The whole visit is recorded to OUTDIR/full_capture.mp4. It ends by itself after MAX_MINUTES, the moment the owner
opens Roblox (his is left open, or started again if ours had stopped it from starting) or if our own window shows on
the real desktop; the log's last line says which. It refuses to start while the owner's client is running or starting.
"""

from __future__ import annotations

import argparse
import io
import os
import signal
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import live_play_scout as scout  # noqa: E402
from visit_commands import parse  # noqa: E402
from wayland_hands import Hands  # noqa: E402


def frame_name(name: str, index: int, ms: int) -> str:
    return f"{name}_{index:03d}_{ms:05d}.jpg"


def film(env: dict[str, str], folder: Path, name: str, sec: float, box: tuple[int, int, int, int],
         over: Callable[[], bool], say: Callable[..., None]) -> None:
    """Grab one part of the hidden desktop as fast as grim gives it, then write the frames named by their time."""
    x, y, w, h = box
    frames: list[tuple[float, bytes]] = []
    start = time.monotonic()
    while (at := time.monotonic() - start) < sec and not over():
        res = subprocess.run(["grim", "-g", f"{x},{y} {w}x{h}", "-t", "ppm", "-"], env=env, capture_output=True,
                             check=False, timeout=10)
        if res.returncode:
            say("film failed", name, res.stderr.decode(errors="replace")[:200])
            break
        frames.append((at, res.stdout))
    took = time.monotonic() - start
    for i, (at, raw) in enumerate(frames):
        Image.open(io.BytesIO(raw)).save(folder / frame_name(name, i, int(at * 1000)), quality=88)
    say(f"film {name}: {len(frames)} frames in {took:.1f} s, {len(frames) / max(took, 0.001):.1f} a second -> {folder}")


class Visit:
    """Carries out commands on a started rig until stop, the time limit or an escaped window."""

    def __init__(self, rig, hand, out: Path, say: Callable[..., None], deadline: float) -> None:
        self.rig, self.hand, self.out, self.say, self.deadline = rig, hand, out, say, deadline
        self.films: list[threading.Thread] = []
        self.ended = threading.Event()

    def over(self) -> bool:
        return time.monotonic() >= self.deadline or bool(self.rig.escaped)

    def nap(self, sec: float) -> None:
        """Sleep, but not past the end of the visit."""
        end = time.monotonic() + sec
        while not self.over() and (left := end - time.monotonic()) > 0:
            time.sleep(min(left, 0.1))

    def shot(self, name: str) -> Path:
        return self.rig.grab_png(self.out / "shots" / f"{name}.png")

    def purchase_checked(self, click: dict[str, Any]) -> dict[str, Any]:
        return scout.safe_click(click, scout.screen_words(self.shot("_before_click")))

    def prompted(self) -> bool:
        """Whether a purchase prompt is up (or the screen cannot be read)."""
        probe = {"click": [0.5, 0.5]}
        return self.purchase_checked(probe) is not probe

    def start_film(self, name: str, sec: float, x: int, y: int, w: int, h: int) -> None:
        folder = self.out / "film" / name
        folder.mkdir(parents=True)  # an earlier film of this name is kept: this one fails instead
        env = dict(os.environ, XDG_RUNTIME_DIR=str(self.rig.rt_dir), WAYLAND_DISPLAY=str(self.rig.wayland_socket()))
        env.pop("DISPLAY", None)

        def run() -> None:
            try:
                film(env, folder, name, sec, (x, y, w, h), lambda: self.ended.is_set() or self.over(), self.say)
            except Exception as error:  # a lost film must be said, not silently missing
                self.say("film failed", name, repr(error)[:300])

        self.films.append(threading.Thread(target=run, daemon=True))
        self.films[-1].start()

    def run(self, verb: str, args: tuple) -> str:
        """Carry out one parsed command; "refused" when the purchase guard stopped it."""
        if verb == "shot":
            self.shot(*args)
        elif verb == "burst":
            name, count, every = args
            for i in range(count):
                if self.over():
                    break
                began = time.monotonic()
                self.shot(f"{name}_{i:03d}")
                self.nap(every - (time.monotonic() - began))
        elif verb == "film":
            self.start_film(*args)
        elif verb == "type":
            if set(" \n") & set(args[0]) and self.prompted():
                return "refused"
            self.hand.type(*args)
        elif verb in ("key", "keys"):
            names, sec = [args[0]] if verb == "key" else args[0], args[1]
            if {"enter", "space"} & set(names) and self.prompted():
                return "refused"
            with self.hand.holding(*names):
                self.nap(sec)
        elif verb == "to":
            self.hand.to(*args)
        elif verb == "click":
            click = {"click": list(args)}
            safe = self.purchase_checked(click)
            if "click" not in safe:
                return "refused"
            self.hand.click(*safe["click"])
            if safe is not click:
                return "purchase prompt up, pressed Cancel instead of"
        elif verb == "fire":
            if self.prompted():
                return "refused"
            with self.hand.holding_button():
                self.nap(args[0])
        elif verb == "move":
            self.hand.sweep(*args)
        elif verb == "wait":
            self.nap(*args)
        return "did"

    def follow(self, cmds: Path) -> None:
        seen = 0
        while not self.over():
            lines = cmds.read_bytes().split(b"\n")[:-1]  # a line still being written waits
            if len(lines) <= seen:
                time.sleep(0.1)
                continue
            line = lines[seen].decode("utf-8", errors="replace").strip()
            seen += 1
            if not line:
                continue
            try:
                verb, args = parse(line)
                self.say(self.run(verb, args), line[:140])
                if verb == "stop":
                    return
            except Exception as error:  # one bad command must not end the visit
                self.say("failed", line[:140], repr(error)[:300])

    def finish(self) -> None:
        """Cut running films short and wait for their frames, while the hidden desktop still exists."""
        self.ended.set()
        for thread in self.films:
            thread.join()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("place_id", type=int)
    ap.add_argument("out", type=Path, help="output folder; cmd.jsonl in it is emptied")
    ap.add_argument("minutes", type=float, nargs="?", default=12.0, help="time limit (default 12)")
    ap.add_argument("--launch-data", help="what the game reads as the player's LaunchData")
    args = ap.parse_args(argv)
    out = args.out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    cmds = out / "cmd.jsonl"
    start = time.monotonic()

    def interrupt(*_: Any) -> None:
        raise KeyboardInterrupt

    with open(out / "driver.log", "a", buffering=1, encoding="utf-8") as log:
        def say(*words: Any) -> None:
            print(f"{time.monotonic() - start:7.1f}", time.strftime("%H:%M:%S"), *words, file=log)

        rig = scout.IsolatedSoberRig(place_id=args.place_id, slug="live-visit", out_dir=out, fps=6, native=True,
                                     launch_data=args.launch_data)
        # A hangup or a kill must still stop the client, which runs in its own session. An ignored one (nohup) stays so.
        before = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)}
        for sig, handler in before.items():
            if handler != signal.SIG_IGN:
                signal.signal(sig, interrupt)
        visit = None
        try:
            say("start", rig.start())
            cmds.write_text("", encoding="utf-8")  # only now: a refused start must not empty a running visit's file
            visit = Visit(rig, Hands(rig.wayland_socket()), out, say, start + args.minutes * 60)
            say("mouse and keyboard ready")
            visit.follow(cmds)
            say("ending", f"escaped: {rig.escaped}" if rig.escaped else "")
        except BaseException:
            say(traceback.format_exc())
            raise
        finally:
            for sig in before:
                signal.signal(sig, signal.SIG_IGN)  # a second signal must not cut the clean-up short
            try:
                if visit:
                    visit.finish()
            finally:
                rig.stop()
                for sig, handler in before.items():
                    signal.signal(sig, handler)
                say("stopped")
                for line in rig.notes:  # what happened to the owner's Roblox; the verdict is the log's last line
                    say(line)
    return 1 if rig.escaped else 0


if __name__ == "__main__":
    raise SystemExit(main())
