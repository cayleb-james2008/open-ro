#!/usr/bin/env python3
"""Hold one Play Solo session and drive it click by click, looking at each frame.

  studio_seat.py --limit 900 -- python3 studio_drive.py build.rbxlx OUTDIR [--phone]

Use it to settle one question a player panel raised ("this button does nothing") or to walk every screen a
patch changed. Append one command per line to OUTDIR/cmd: "name x y" (a click, 0..1 of the frame),
"name wait SECONDS", or "quit". Each writes OUTDIR/shot_name.png; shot_start.png is the first screen.
A line it cannot read is reported and skipped.
It ends after 100 idle seconds so the seat is not held by a session nobody is reading.
"""
import argparse
import re
import shutil
import sys
import time
from pathlib import Path

import player_panel as panel

IDLE_SEC = 100


def command(line: str) -> tuple[str, dict]:
    """"name x y" or "name wait SECONDS"; anything else raises ValueError."""
    name, x, y = line.split()
    if not re.fullmatch(r"[\w-]+", name):
        raise ValueError(name)
    if x == "wait":
        return name, {"wait": float(y)}
    return name, {"click": (float(x), float(y)), "wait": panel.SETTLE_SEC}


def drive(place: Path, out: Path, *, idle: float = IDLE_SEC, dry_run: bool = False, phone: bool = False) -> int:
    studio = panel.studio
    out.mkdir(parents=True, exist_ok=True)
    if not dry_run:  # commands left from an earlier session must not replay
        (out / "cmd").unlink(missing_ok=True)
    studio.cmd_start(place, panel.ROOT / "playbook/personas/01-impatient-dopamine-kid.md", out, dry_run=dry_run)
    done = 0
    try:
        if not dry_run:
            panel.start_play(place, out, phone=phone)
            shutil.copy(out / "frames" / "step_000.png", out / "shot_start.png")
        (out / "cmd").touch()
        print("ready", flush=True)
        since = time.time()
        while time.time() - since < idle:
            lines = (out / "cmd").read_text().splitlines()
            if len(lines) <= done:
                time.sleep(0.5)
                continue
            line = lines[done].strip()
            done += 1
            if line == "quit":
                break
            if not line:
                continue
            since = time.time()
            try:
                name, action = command(line)
            except ValueError:
                print(f"bad line, skipped: {line!r} (use: name x y | name wait SECONDS | quit)", flush=True)
                continue
            frame = studio.cmd_act(out, dry_run=dry_run, **action)["frame_path"]
            shutil.copy(frame, out / f"shot_{name}.png")
            print("did", " ".join(line.split()), flush=True)
            since = time.time()
    finally:
        studio.cmd_stop(out, dry_run=dry_run) if dry_run else panel.close_studio(out)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("place", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--phone", action="store_true", help="the phone-sized game view")
    args = ap.parse_args()
    return drive(args.place.resolve(), args.out.resolve(), phone=args.phone)


if __name__ == "__main__":
    sys.exit(main())
