#!/usr/bin/env python3
"""A real visit to a Roblox place with a real mouse and keyboard, one command at a time.

    python3 scripts/live_visit.py PLACE_ID OUTDIR [MAX_MINUTES]      (default 12 minutes)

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
The whole visit is recorded to OUTDIR/full_capture.mp4. It ends by itself after MAX_MINUTES or when a Roblox window
shows on the real desktop, and it refuses to start while the owner's own client is running.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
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
from wayland_hands import KEYS, Hands, keystroke  # noqa: E402

FILM_MAX_S, HOLD_MAX_S, MOVE_MAX_S, BURST_MAX, TYPE_MAX = 30.0, 120.0, 10.0, 600, 500
NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,59}")
VERBS = ("shot", "burst", "film", "type", "key", "keys", "to", "click", "fire", "move", "wait", "stop")


def _num(value: Any, what: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ValueError(f"{what} must be a number from {lo:g} to {hi:g}, not {value!r}")
    return value


def _list(value: Any, what: str, length: int) -> list:
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"{what} takes {length} values, not {value!r}")
    return value


def _name(value: Any) -> str:
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError(f"a name is letters, digits, _ - and . (not first), not {value!r}")
    return value


def _key(value: Any) -> str:
    if not isinstance(value, str) or value.lower() not in KEYS:
        raise ValueError(f"unknown key {value!r}")
    return value.lower()


def parse(line: str) -> tuple[str, tuple]:
    """(verb, arguments) of one command line; ValueError says what is wrong with it."""
    command = json.loads(line)
    if not isinstance(command, dict):
        raise ValueError("a command is one JSON object")
    verbs = [v for v in VERBS if v in command]
    if len(verbs) != 1:
        raise ValueError(f"one command per line, one of: {', '.join(VERBS)}")
    verb = verbs[0]
    extra = set(command) - {verb} - ({"sec"} if verb in ("key", "keys", "move") else set())
    if extra:
        raise ValueError(f"{verb} does not take {', '.join(sorted(extra))}")
    value = command[verb]
    if verb == "shot":
        return verb, (_name(value),)
    if verb == "burst":
        name, count, every = _list(value, verb, 3)
        return verb, (_name(name), int(_num(count, "count", 1, BURST_MAX)), _num(every, "every", 0, 60))
    if verb == "film":
        name, sec, x, y, w, h = _list(value, verb, 6)
        x, y = int(_num(x, "x", 0, scout.WIDTH - 1)), int(_num(y, "y", 0, scout.HEIGHT - 1))
        w, h = int(_num(w, "w", 1, scout.WIDTH - x)), int(_num(h, "h", 1, scout.HEIGHT - y))
        return verb, (_name(name), _num(sec, "seconds", 0.1, FILM_MAX_S), x, y, w, h)
    if verb == "type":
        if not isinstance(value, str) or not 0 < len(value) <= TYPE_MAX:
            raise ValueError(f"type takes 1 to {TYPE_MAX} characters")
        for ch in value:
            keystroke(ch)
        return verb, (value,)
    if verb == "key":
        return verb, (_key(value), _num(command.get("sec", 0.06), "sec", 0, HOLD_MAX_S))
    if verb == "keys":
        if not isinstance(value, list) or not value:
            raise ValueError("keys takes a list of key names")
        return verb, ([_key(k) for k in value], _num(command.get("sec", 1), "sec", 0, HOLD_MAX_S))
    if verb in ("to", "click"):
        x, y = _list(value, verb, 2)
        return verb, (_num(x, "x", 0, 1), _num(y, "y", 0, 1))
    if verb == "move":
        dx, dy = _list(value, verb, 2)
        return verb, (_num(dx, "dx", -20000, 20000), _num(dy, "dy", -20000, 20000),
                      _num(command.get("sec", 0.4), "sec", 0, MOVE_MAX_S))
    if verb in ("fire", "wait"):
        return verb, (_num(value, verb, 0, HOLD_MAX_S if verb == "fire" else 3600),)
    if value is not True:
        raise ValueError('stop is {"stop": true}')
    return verb, ()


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

        rig = scout.IsolatedSoberRig(place_id=args.place_id, slug="live-visit", out_dir=out, fps=6, native=True)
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
    return 1 if rig.escaped else 0


if __name__ == "__main__":
    raise SystemExit(main())
