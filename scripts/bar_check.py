#!/usr/bin/env python3
"""Put your work beside the reference bar before calling it done.

    bar_check.py REFERENCE OURS -o report.png [--grade]

REFERENCE and OURS are each a picture, a video/GIF, or a folder of frames. Pictures are shown side by side and
compared on colour, brightness and detail. Anything that moves also gets matching frame strips, a motion-over-time
graph and timing numbers. Exit 1 lists the gaps: fix them and run it again. Numbers only catch rough misses;
--grade asks a fresh vision model that did not build it (a different one than yourself) for the gaps it sees.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

FPS = 20
MOVING = {".mp4", ".mov", ".webm", ".mkv", ".gif"}
JUDGE = "opencode/muse-ember-1.1-free"
ASK = ("The top of this picture is the quality bar and the bottom is new work trying to match it. Be harsh. "
       "Reply with PASS or FAIL on the first line, then each visible gap as one line saying what to change.")


def frames(path: Path) -> list[Image.Image]:
    if path.is_dir():
        files = sorted(p for p in path.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
        return [Image.open(p).convert("RGB") for p in files]
    if path.suffix.lower() not in MOVING:
        return [Image.open(path).convert("RGB")]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={FPS},scale=640:-2", f"{tmp}/%05d.png"],
                       check=True, timeout=300)
        return [Image.open(p).convert("RGB") for p in sorted(Path(tmp).glob("*.png"))]


def look(shots: list[Image.Image]) -> dict:
    """Average saturation, brightness and edge detail, each 0..1."""
    rows = []
    for shot in shots[:: max(1, len(shots) // 8)]:
        small = ImageOps.contain(shot, (480, 480))
        hsv = np.asarray(small.convert("HSV"), float) / 255
        grey = np.asarray(small.convert("L"), float) / 255
        edges = (np.abs(np.diff(grey, axis=0))[:, :-1] + np.abs(np.diff(grey, axis=1))[:-1, :] > 0.08).mean()
        rows.append((hsv[..., 1].mean(), hsv[..., 2].mean(), edges))
    sat, val, detail = np.mean(rows, axis=0)
    return {"saturation": round(float(sat), 3), "brightness": round(float(val), 3), "detail": round(float(detail), 3)}


def motion(shots: list[Image.Image]) -> np.ndarray:
    small = [np.asarray(s.convert("L").resize((160, 90)), float) / 255 for s in shots]
    return np.array([np.abs(b - a).mean() for a, b in zip(small, small[1:])])


def timing(curve: np.ndarray) -> dict:
    peak = float(curve.max())
    if peak < 0.002:
        return {"seconds": round((len(curve) + 1) / FPS, 2), "moving": False}
    live = np.flatnonzero(curve > peak * 0.1)
    span = curve[live[0]: live[-1] + 1]
    return {"seconds": round((len(curve) + 1) / FPS, 2), "moving": True, "action_seconds": round(len(span) / FPS, 2),
            "peak_at": round(float(span.argmax()) / max(1, len(span) - 1), 2),
            "snap": round(peak / float(span.mean()), 2),  # how much the hit stands out from the rest
            "stutter": round(float((span < peak * 0.03).mean()), 2)}  # frozen steps in the middle of the action


def gaps(ref: dict, ours: dict) -> list[str]:
    out = []
    ratio = lambda k: (ours[k] + 0.01) / (ref[k] + 0.01)
    for key in ("saturation", "brightness"):
        if abs(ours[key] - ref[key]) > 0.15:
            out.append(f"{key}: reference {ref[key]}, ours {ours[key]}")
    if not 0.6 <= ratio("detail") <= 1.7:
        out.append(f"detail: reference {ref['detail']}, ours {ours['detail']}")
    if "moving" not in ref:
        return out
    if not ours["moving"]:
        return out + (["ours does not move"] if ref["moving"] else [])
    if not ref["moving"]:
        return out
    if not 0.75 <= ratio("action_seconds") <= 1.33:
        out.append(f"length of the action: reference {ref['action_seconds']}s, ours {ours['action_seconds']}s")
    if abs(ours["peak_at"] - ref["peak_at"]) > 0.2:
        out.append(f"timing of the hit (0 start, 1 end): reference {ref['peak_at']}, ours {ours['peak_at']}")
    if not 0.65 <= ratio("snap") <= 1.55:
        out.append(f"snap: reference {ref['snap']}, ours {ours['snap']}")
    if ours["stutter"] > ref["stutter"] + 0.1:
        out.append(f"stutter: {ours['stutter']:.0%} of the action is frozen, reference {ref['stutter']:.0%}")
    return out


def sheet(ref: list, ours: list, curves: list, out: Path) -> None:
    font = ImageFont.load_default(size=28)
    rows = []
    for label, shots in (("REFERENCE (the bar)", ref), ("OURS", ours)):
        count = 1 if len(shots) == 1 else 8
        picks = [shots[round(i * (len(shots) - 1) / max(1, count - 1))] for i in range(count)]
        tiles = [ImageOps.contain(p, (1600, 620) if count == 1 else (400, 300)) for p in picks]
        row = Image.new("RGB", (max(1600, sum(t.width for t in tiles[:4])), 44 + tiles[0].height * (1 + (count > 4))), "#14161c")
        ImageDraw.Draw(row).text((10, 6), label, font=font, fill="white")
        for i, tile in enumerate(tiles):
            row.paste(tile, ((i % 4) * tiles[0].width, 44 + (i // 4) * tiles[0].height))
        rows.append(row)
    if curves:
        plot = Image.new("RGB", (1600, 260), "#14161c")
        draw = ImageDraw.Draw(plot)
        draw.text((10, 6), "Movement over time: reference white, ours orange", font=font, fill="white")
        top = max(c.max() for c in curves) or 1
        longest = max(len(c) for c in curves)
        for curve, colour in zip(curves, ("white", "orange")):
            pts = [(10 + i * 1580 / max(1, longest - 1), 250 - v / top * 190) for i, v in enumerate(curve)]
            draw.line(pts, fill=colour, width=3)
        rows.append(plot)
    canvas = Image.new("RGB", (max(r.width for r in rows), sum(r.height + 8 for r in rows)), "black")
    y = 0
    for row in rows:
        canvas.paste(row, (0, y))
        y += row.height + 8
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", type=Path)
    parser.add_argument("ours", type=Path)
    parser.add_argument("-o", "--out", type=Path, required=True)
    parser.add_argument("--grade", nargs="?", const=JUDGE, help="vision model that lists the gaps")
    args = parser.parse_args()
    ref, ours = frames(args.reference), frames(args.ours)
    if not ref or not ours:
        sys.exit("No frames found.")
    measured = [look(ref), look(ours)]
    curves = []
    if len(ref) > 1 or len(ours) > 1:
        if len(ref) < 2 or len(ours) < 2:
            sys.exit("One side moves and the other is a single picture: capture the same kind for both.")
        curves = [motion(ref), motion(ours)]
        for numbers, curve in zip(measured, curves):
            numbers.update(timing(curve))
    sheet(ref, ours, curves, args.out)
    found = gaps(*measured)
    print(json.dumps({"reference": measured[0], "ours": measured[1], "gaps": found, "sheet": str(args.out)}, indent=2))
    if args.grade:
        verdict = subprocess.run(["opencode", "run", "-m", args.grade, ASK, "-f", str(args.out.resolve())],
                                 capture_output=True, text=True, timeout=600)
        said = verdict.stdout.strip()
        print(f"--- {args.grade} ---\n{said or verdict.stderr.strip()[-800:]}")
        if not said.upper().startswith("PASS"):  # no answer is not a pass
            return 1
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
