#!/usr/bin/env python3
"""Start and end frames for a cinematic, cut from ONE image.

owner(2026-12-11): it "only works with reference images + propper prompting and nailing the
start and end frames for the animation before hand using chatgpt and generating both in 1 shot".
So a cutscene, team-up, ultimate or background animation starts from one image his image tool
drew with both frames in it (start on the left or top, end on the right or bottom). This tool
cuts that image into start.png and end.png and writes frames.json naming the one source. The
`check` command (and `flow_omni_video.py --cinematic DIR`) refuses a job whose two frames did
not come from one shot.

Usage:
  python3 scripts/cinematic_frames.py split oneshot.png -o cine/teamup_01 [--layout auto|lr|tb]
  python3 scripts/cinematic_frames.py check cine/teamup_01
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _gutter(a: np.ndarray, axis: int) -> int:
    """Index of the cleanest divider line near the middle along `axis` (0 = rows, 1 = columns):
    the line in the middle fifth whose pixels vary least (a gutter or panel border)."""
    n = a.shape[axis]
    lo, hi = int(n * 0.4), int(n * 0.6)
    best, best_v = n // 2, None
    for i in range(lo, hi + 1):
        line = a[i] if axis == 0 else a[:, i]
        v = float(line.std(axis=0).sum())
        if best_v is None or v < best_v:
            best, best_v = i, v
    return best


def _trim(im: Image.Image) -> Image.Image:
    """Drop a flat border (gutter colour) around a panel."""
    a = np.asarray(im.convert("RGB")).astype(int)
    bg = a[0, 0]
    diff = np.abs(a - bg).sum(axis=2) > 24
    ys, xs = np.nonzero(diff)
    if len(xs) == 0:
        return im
    return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def split(src: Path, out: Path, layout: str = "auto") -> dict:
    im = Image.open(src).convert("RGB")
    w, h = im.size
    if layout == "auto":
        layout = "lr" if w >= h else "tb"
    a = np.asarray(im).astype(float)
    if layout == "lr":
        x = _gutter(a, 1)
        start, end = im.crop((0, 0, x, h)), im.crop((x + 1, 0, w, h))
    else:
        y = _gutter(a, 0)
        start, end = im.crop((0, 0, w, y)), im.crop((0, y + 1, w, h))
    start, end = _trim(start), _trim(end)
    # one canvas size for both, so the video model gets matching frames
    cw, ch = max(start.width, end.width), max(start.height, end.height)
    def pad(p: Image.Image) -> Image.Image:
        c = Image.new("RGB", (cw, ch), tuple(int(v) for v in np.asarray(p)[0, 0]))
        c.paste(p, ((cw - p.width) // 2, (ch - p.height) // 2))
        return c
    out.mkdir(parents=True, exist_ok=True)
    sp, ep = out / "start.png", out / "end.png"
    pad(start).save(sp)
    pad(end).save(ep)
    meta = {"source": src.name, "sourceSha256": _sha(src), "layout": layout,
            "start": "start.png", "startSha256": _sha(sp), "end": "end.png", "endSha256": _sha(ep),
            "size": [cw, ch]}
    (out / "frames.json").write_text(json.dumps(meta, indent=2))
    return meta


def check(d: Path) -> list[str]:
    """Problems that stop a cinematic job; empty means both frames came from one shot."""
    meta_p = d / "frames.json"
    if not meta_p.exists():
        return [f"{d}: no frames.json. Draw the start and end frames together in ONE image with the "
                f"image tool, then run `cinematic_frames.py split` on it"]
    meta = json.loads(meta_p.read_text())
    probs = []
    for k in ("start", "end"):
        p = d / meta.get(k, f"{k}.png")
        if not p.exists():
            probs.append(f"{d}: {k} frame missing")
        elif _sha(p) != meta.get(f"{k}Sha256"):
            probs.append(f"{d}: {k} frame was swapped or edited after the split; re-split the one-shot image")
    if not meta.get("sourceSha256"):
        probs.append(f"{d}: frames.json names no one-shot source image")
    if not probs:
        a = np.asarray(Image.open(d / meta["start"]).convert("RGB")).astype(int)
        b = np.asarray(Image.open(d / meta["end"]).convert("RGB")).astype(int)
        if a.shape == b.shape and np.abs(a - b).mean() < 2:
            probs.append(f"{d}: start and end frames are the same picture; a cinematic needs the end pose")
    return probs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("split", help="cut one image holding both frames into start.png + end.png")
    p.add_argument("source", type=Path)
    p.add_argument("-o", "--out", type=Path, required=True)
    p.add_argument("--layout", choices=["auto", "lr", "tb"], default="auto")
    p = sub.add_parser("check", help="exit 1 unless the folder's start and end came from one shot")
    p.add_argument("folder", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "split":
        print(json.dumps(split(a.source, a.out, a.layout)))
        return 0
    probs = check(a.folder)
    print(json.dumps({"pass": not probs, "problems": probs}))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
