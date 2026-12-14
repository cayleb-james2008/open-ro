#!/usr/bin/env python3
"""Steadier animation from a game's own drawings, same characters, no new art.

Idle: one drawn frame, the body above the hips sinking a few pixels (feet and face never stretch), one blink.
Attack and hit: a held pose stays one drawing instead of changing size and shading frame by frame, and the
standing frames are the idle drawing. Sheets keep the game's frame rectangles.

    sprite_steady.py --game <game repo> --out <new folder> [hero ...]
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

CLIPS = ("idle", "attack", "hit")
EYES = Path(__file__).resolve().parents[1] / "skills/openro-quality/code-sprites/eyes.json"
INK = (20, 10, 16, 255)


def frame_rects(game: Path, art: str) -> dict:
    """{clip: [(x, y, w, h)]} from the game's sprite config, found by the drawing's file name."""
    text = (game / "src/shared/Config/PixelSprites.luau").read_text()
    out = {}
    for clip in CLIPS:
        block = re.search(r"assetId = AssetIds\.UI\.PixelSprites\.%s_%s,(.*?)\n\t\t}\)," % (re.escape(art), clip), text, re.S)
        if block:
            out[clip] = [tuple(map(int, m)) for m in re.findall(
                r"offset = Vector2\.new\((\d+), (\d+)\),\s*size = Vector2\.new\((\d+), (\d+)\)", block.group(1))]
    return out


def box(frame):
    return Image.fromarray(frame).getbbox()


def breathe(frame, down):
    """The drawing with everything above the hips lowered by `down` pixels."""
    ys = np.nonzero(frame[..., 3] > 127)[0]
    cut = int(ys.max() - (ys.max() - ys.min()) * 0.2)
    out = frame.copy()
    if down:
        out[:cut] = 0
        out[down:cut] = frame[:cut - down]
    return out


def blink(frame, eyes):
    """Close the eyes: `eyes` is a box measured from (feet middle - 30, top of figure + 10)."""
    ys, xs = np.nonzero(frame[..., 3] > 127)
    low = xs[ys > ys.max() - 14]
    left, top = (low.min() + low.max()) // 2 - 30, ys.min() + 10
    x0, y0, x1, y1 = left + eyes[0], top + eyes[1], left + eyes[2], top + eyes[3]
    around = np.zeros(frame.shape[:2], bool)
    around[max(y0 - 3, 0):y1 + 3, max(x0 - 3, 0):x1 + 3] = True
    around[y0:y1, x0:x1] = False  # only what rings the eyes, never the eyes themselves
    ring = frame[around & (frame[..., 3] > 127)]
    lit = ring[ring[:, :3].sum(axis=1, dtype=int) > 180]  # skin, not outline or hair shadow
    colours, counts = np.unique((lit if len(lit) else ring), axis=0, return_counts=True)
    face = colours[counts.argmax()]
    out = frame.copy()
    area = out[y0:y1, x0:x1]
    changed = (area[..., 3] > 127) & (np.abs(area[..., :3].astype(int) - face[:3].astype(int)).sum(axis=-1) > 60)
    area[changed] = face
    lid = min((y1 - y0) * 2 // 3, y1 - y0 - 2)
    area[lid:lid + 2][changed[lid:lid + 2]] = INK
    return out


def place(drawing, like):
    """`drawing` moved into a frame the size of `like`, feet and middle where `like` had them."""
    a, b = box(drawing), box(like)
    out = Image.new("RGBA", (like.shape[1], like.shape[0]))
    out.paste(Image.fromarray(drawing).crop(a), (round((b[0] + b[2]) / 2 - (a[2] - a[0]) / 2), b[3] - (a[3] - a[1])))
    return np.array(out)


def same_pose(drawing, frame):
    """True when `frame` is `drawing` again, only resized or reshaded (not a new pose, flash or effect)."""
    a, b = box(drawing), box(frame)
    if abs((a[2] - a[0]) - (b[2] - b[0])) > 0.1 * (a[2] - a[0]) or abs((a[3] - a[1]) - (b[3] - b[1])) > 0.16 * (a[3] - a[1]):
        return False
    g = np.array(Image.fromarray(drawing).crop(a).resize((b[2] - b[0], b[3] - b[1]), Image.NEAREST))
    f = np.array(Image.fromarray(frame).crop(b))
    x, y = g[..., 3] > 127, f[..., 3] > 127
    if (x & y).sum() / max((x | y).sum(), 1) < 0.86:
        return False
    return (np.abs(g[..., :3].astype(int) - f[..., :3].astype(int)).sum(axis=-1)[x & y] > 90).mean() < 0.3


def neutral(drawn):
    """The idle drawing of middle height: neither stretched nor squashed."""
    heights = [box(f)[3] - box(f)[1] for f in drawn]
    return drawn[int(np.argsort(heights, kind="stable")[len(heights) // 2])]


def idle_frames(drawn, eyes=None):
    base, n = neutral(drawn), len(drawn)
    b = box(base)
    deep = max(2, round((b[3] - b[1]) * 0.025))
    out = [breathe(base, round(deep * (1 - math.cos(2 * math.pi * i / n)) / 2)) for i in range(n)]
    if eyes and n > 3:
        out[n - 3] = blink(out[n - 3], eyes)
    return out


def held_frames(drawn, rest):
    held, out = None, []
    for frame in drawn:
        if box(frame) is None:
            out.append(frame)
            continue
        if same_pose(rest, frame):
            held = rest
        elif held is None or box(held) is None or not same_pose(held, frame):
            held = frame
        out.append(frame if held is frame else place(held, frame))
    return out


def steady(game: Path, hero: str, out: Path, eyes: dict) -> dict:
    rects = frame_rects(game, hero)
    if "idle" not in rects:
        raise ValueError(f"no hero art called {hero}")
    report, rest = {"hero": hero, "blink": hero in eyes}, None
    for clip in CLIPS:
        if clip not in rects:
            continue
        sheet = Image.open(game / f"assets/ui/sprites/{hero}_{clip}.png").convert("RGBA")
        drawn = [np.array(sheet.crop((x, y, x + w, y + h))) for x, y, w, h in rects[clip]]
        if clip == "idle":
            if len({f.shape for f in drawn}) > 1:
                raise ValueError(f"{hero}: idle frames differ in size")
            rest = neutral(drawn)
            frames = idle_frames(drawn, eyes.get(hero))
        else:
            frames = held_frames(drawn, rest)
        report[clip] = sum(not np.array_equal(a, b) for a, b in zip(drawn, frames))
        for frame, (x, y, _, _) in zip(frames, rects[clip]):
            sheet.paste(Image.fromarray(frame), (x, y))
        sheet.save(out / f"{hero}_{clip}.png")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("heroes", nargs="*", help="drawing names; default every sheet in the game")
    p.add_argument("--game", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True)
    heroes = a.heroes or sorted(f.name[: -len("_idle.png")] for f in (a.game / "assets/ui/sprites").glob("*_idle.png"))
    eyes = json.loads(EYES.read_text())
    for hero in heroes:
        if not a.heroes and ("placeholder" in hero or "idle" not in frame_rects(a.game, hero)):
            continue
        print(json.dumps(steady(a.game, hero, a.out, eyes)))


if __name__ == "__main__":
    sys.exit(main())
