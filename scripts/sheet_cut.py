#!/usr/bin/env python3
"""Cut an image-model sheet drawn on solid magenta into named transparent parts.

  python3 scripts/sheet_cut.py sheet.png --names coin,gem,sword --out parts/

Names are given in reading order (left to right, top to bottom). Ask the image tool for
"flat solid #FF00FF background, no shadows or glow, clear gaps between items"; never for
transparency. If the art itself is hot pink or magenta, ask for #00FF00 and pass --key 00FF00.
Writes <name>.png plus manifest.json, or prints every problem, writes nothing and exits 1:
fake transparency checkerboard, wrong background, key-coloured fringe, merged, missing or
extra parts, a part cut off by the sheet edge.

The edge despill and fringe measure are adapted from 0x0funky/agent-sprite-forge (MIT,
Copyright (c) 2026 0x0funky), commit 7c9266a, forge_matte.despill / extract_prop_pack.edge_fringe.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

KEY_TOLERANCE = 80      # RGB distance from the drawn key that counts as background
HOLE_TOLERANCE = 30     # median distance for an enclosed region to be a hole
DESPILL_PX = 2          # edge band that is re-coloured and softened
FRINGE_PX = 6           # band the fringe check reads
SPILL_MARGIN, FRINGE_EXCESS = 12, 60
FRINGE_SHARE, FRINGE_MIN_PX = 0.02, 20
SQUARE = np.ones((3, 3), bool)


def is_checkerboard(line: np.ndarray) -> bool:
    """True when a run of RGB pixels alternates two light greys at a regular pitch."""
    line = line.astype(int)
    if len(line) < 32:
        return False
    grey = (np.ptp(line, axis=1) < 14) & (line.mean(axis=1) > 150)
    if grey.mean() < 0.8:
        return False
    v = line[grey].mean(axis=1)
    low, high = np.percentile(v, [10, 90])
    if high - low < 14 or (np.minimum(v - low, high - v) < 8).mean() < 0.9:
        return False
    runs = np.diff(np.flatnonzero(np.diff(v > (low + high) / 2)))
    return len(runs) >= 3 and runs.mean() >= 3 and (np.abs(runs - np.median(runs)) <= 2).mean() >= 0.8


def ring_lines(rgb: np.ndarray) -> list[np.ndarray]:
    i = min(2, min(rgb.shape[:2]) // 2)
    return [rgb[i], rgb[-1 - i], rgb[:, i], rgb[:, -1 - i]]


def excess(rgb: np.ndarray, key: np.ndarray) -> np.ndarray:
    """How far each pixel leans to the key hue: min(key channels) - max(other channels)."""
    high = key > 127
    return rgb[..., high].astype(int).min(axis=-1) - rgb[..., ~high].astype(int).max(axis=-1)


def pure(rgb: np.ndarray, key: np.ndarray) -> np.ndarray:
    """Pixels that are the key itself, lit or shaded, rather than art that only shares its hue (purple):
    almost none of the other channels, and the key channels in balance."""
    high = key > 127
    lit, rest = rgb[..., high].astype(float), rgb[..., ~high]
    return ((excess(rgb, key) > FRINGE_EXCESS) & (rest.max(axis=-1) < 0.35 * lit.min(axis=-1))
            & (lit.min(axis=-1) > 0.8 * lit.max(axis=-1)))


def matte(rgb: np.ndarray, key: np.ndarray) -> np.ndarray:
    """RGBA: key pixels cleared (enclosed holes too), spill removed from a thin edge band."""
    distance = np.sqrt(((rgb.astype(float) - key) ** 2).sum(-1))
    near, count = ndimage.label(distance <= KEY_TOLERANCE)
    # background reaches the sheet edge; an enclosed hole counts only if it is flat key, so pink art survives
    flat = np.zeros(count + 1, bool)
    flat[1:] = ndimage.median(distance, near, np.arange(1, count + 1)) <= HOLE_TOLERANCE
    flat[np.concatenate([near[0], near[-1], near[:, 0], near[:, -1]])] = True
    flat[0] = False
    drawn = ~flat[near]
    alpha = np.where(drawn, 255, 0)
    out = rgb.astype(float)
    band = ndimage.binary_dilation(~drawn, SQUARE, iterations=DESPILL_PX)
    spill = excess(rgb, key)
    own = np.zeros_like(spill)
    core = drawn & ~band
    if core.any():  # purple art keeps its own lean: only what exceeds the nearest inside pixel is spill
        iy, ix = ndimage.distance_transform_edt(~core, return_distances=False, return_indices=True)
        own = np.where(pure(rgb, key)[iy, ix], 0, np.clip(spill[iy, ix], 0, 200))
    spill = spill - own
    # an edge pixel is a mix of art and key: recover how much is art, then the art colour
    edge = drawn & band & (spill > SPILL_MARGIN)
    a = np.clip(1 - spill[edge] / (255 - own[edge]), 1 / 255, 1)[:, None]
    out[edge] = np.clip((out[edge] - (1 - a) * key) / a, 0, 255)
    alpha[edge] = np.rint(a[:, 0] * 255)
    out[alpha == 0] = 0
    return np.dstack([np.rint(out), alpha]).astype(np.uint8)


def reading_order(boxes: list[tuple[slice, slice]]) -> list[int]:
    """Indexes of boxes left to right, top to bottom; a row is boxes whose centres overlap its first."""
    rows: list[list[int]] = []
    for i in sorted(range(len(boxes)), key=lambda i: boxes[i][0].start + boxes[i][0].stop):
        y = boxes[i][0]
        first = boxes[rows[-1][0]][0] if rows else None
        if first and (y.start + y.stop) / 2 < first.stop:
            rows[-1].append(i)
        else:
            rows.append([i])
    return [i for row in rows for i in sorted(row, key=lambda i: boxes[i][1].start)]


def cut(rgb: np.ndarray, names: list[str], key: np.ndarray, join: int, min_area: int, pad: int):
    """([(name, rgba, box)], problems)."""
    ring = np.concatenate(ring_lines(rgb))
    near = ring[np.sqrt(((ring.astype(float) - key) ** 2).sum(-1)) < 100]
    if len(near) < 0.6 * len(ring):
        if any(is_checkerboard(line) for line in ring_lines(rgb)):
            return [], ["fake transparency checkerboard background: regenerate on the solid key colour"]
        return [], ["background is not the key colour: regenerate on a flat solid key background"]
    drawn_key = np.median(near, axis=0)
    rgba = matte(rgb, drawn_key)
    visible = rgba[..., 3] > 16
    # parts closer than `join` px belong to one item
    grown = ndimage.binary_dilation(visible, SQUARE, iterations=(join + 1) // 2) if join else visible
    labels = ndimage.label(grown, SQUARE)[0] * visible
    areas = np.bincount(labels.ravel())
    found = [(n, box) for n, box in enumerate(ndimage.find_objects(labels), 1) if box and areas[n] >= min_area]
    found = [found[i] for i in reading_order([box for _, box in found])]

    problems = []
    if len(found) < len(names):
        problems.append(f"merged or missing parts: {len(found)} found for {len(names)} names")
    elif len(found) > len(names):
        problems.append(f"extra parts: {len(found)} found for {len(names)} names (raise --join for loose pieces)")
    if problems:
        problems += [f"  part at x={b[1].start} y={b[0].start} {b[1].stop - b[1].start}x{b[0].stop - b[0].start}"
                     for _, b in found]
        return [], problems

    items = []
    height, width = visible.shape
    for name, (n, (ys, xs)) in zip(names, found):
        if ys.start == 0 or xs.start == 0 or ys.stop == height or xs.stop == width:
            problems.append(f"{name}: cut off by the sheet edge")
        own = labels[ys, xs] == n
        part = np.where(own[..., None], rgba[ys, xs], 0).astype(np.uint8)
        part = np.pad(part, ((pad, pad), (pad, pad), (0, 0)))
        solid = part[..., 3] > 16
        band = solid & ndimage.binary_dilation(~solid, SQUARE, iterations=FRINGE_PX)
        fringe = int(pure(part[..., :3], drawn_key)[band].sum())
        if fringe > max(FRINGE_MIN_PX, FRINGE_SHARE * band.sum()):
            problems.append(f"{name}: key-colour fringe ({fringe} px): no glow or shadow on the key; "
                            "if the art is that colour, use another --key")
        if any(is_checkerboard(line) for line in ring_lines(rgb[ys, xs])):
            problems.append(f"{name}: drawn on a fake transparency checkerboard")
        items.append((name, part, [xs.start, ys.start, xs.stop, ys.stop]))
    return items, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sheet", type=Path)
    ap.add_argument("--names", required=True, help="comma list, in reading order")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--key", default="FF00FF", help="background hex: FF00FF (default) or 00FF00")
    ap.add_argument("--join", type=int, help="px gap under which pieces are one part (default: short side / 50)")
    ap.add_argument("--min-area", type=int, help="smaller specks are ignored (default: 0.02%% of the sheet)")
    ap.add_argument("--pad", type=int, default=8)
    a = ap.parse_args(argv)
    names = [n.strip() for n in a.names.split(",") if n.strip()]
    if not names or len(set(names)) != len(names) or not all(re.fullmatch(r"[A-Za-z0-9_-]+", n) for n in names):
        ap.error("--names must be unique, letters, digits, - and _ only")
    if not re.fullmatch(r"#?[0-9A-Fa-f]{6}", a.key):
        ap.error("--key must be a 6-digit hex colour")
    key = np.array([int(a.key.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)])
    if not 0 < (key > 127).sum() < 3:
        ap.error("--key must be a saturated colour, not black, white or grey")

    with Image.open(a.sheet) as im:
        rgb = np.asarray(im.convert("RGB"))
    height, width = rgb.shape[:2]
    join = a.join if a.join is not None else max(2, min(width, height) // 50)
    min_area = a.min_area if a.min_area is not None else max(16, round(width * height * 0.0002))
    items, problems = cut(rgb, names, key, join, min_area, a.pad)
    if problems:
        print(f"FAIL {a.sheet}\n" + "\n".join(problems), file=sys.stderr)
        return 1

    a.out.mkdir(parents=True, exist_ok=True)
    records = []
    for name, part, box in items:
        path = a.out / f"{name}.png"
        Image.fromarray(part, "RGBA").save(path)
        records.append({"name": name, "file": path.name, "box": box,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (a.out / "manifest.json").write_text(json.dumps(
        {"sheet": a.sheet.name, "sheet_sha256": hashlib.sha256(a.sheet.read_bytes()).hexdigest(),
         "key": a.key.lstrip("#").upper(), "items": records}, indent=1) + "\n")
    print(f"OK {len(records)} parts -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
