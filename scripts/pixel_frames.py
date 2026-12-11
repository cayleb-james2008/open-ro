#!/usr/bin/env python3
"""Open-Ro pixel frame tools: templates for model-drawn frames, cleanup, and look checks.

The model draws every pose (keys and in-betweens) as pixel art. This script never
draws, blends, moves or composites body parts. It only:

  native    find the image model's big-pixel grid and take one sample per big pixel
            (never a smooth resize: that is what made soft, many-colour "pixel art")
  palette   pull the locked palette (up to 48 colours, fitted so the master looks unchanged) from the master sprite
  template  make the canvas a ChatGPT edit call fills: [previous | blank ... | next]
            on a key colour far from the character's palette, with the ground line
            and height guide drawn faintly, at a chunky block size
  cut       cut a returned template image back into sprite-resolution frames
  clean     key out the background, remove fringe, snap every pixel to the palette,
            binary alpha, drop stray specks
  register  put the feet of every grounded frame on the master's ground line
  fxsplit   split an effect layer from a frame drawn over the body frame (diff)
  check     the look checks: key residue, off-palette, soft alpha, holes, foot line,
            scale, ghosting (two poses overlaid), repeated drawn frames; with --master also
            palette loss, soft/blurry speckle and (--planted) feet sliding sideways
  sheet     PNG contact sheet with ground line, height guide, frame numbers, holds
  keysheet  slice the owner's start/end pose sheet (his image tool, 4x3 on flat magenta) into
            named key frames on one shared, padded canvas: background keyed, one sample per
            sprite pixel, snapped to the rest pose's palette, feet on the ground row
  play      expand drawn poses with holds to a 24 fps timeline, write the grading
            GIF (for the owner only; agents never open it) and timeline.json

Agents look at PNG contact sheets only. Never pass a GIF, WebP or video to a model.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

KEYS = {
    "magenta": (255, 0, 255),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "cyan": (0, 255, 255),
}
FPS = 24


# ---------------------------------------------------------------- basics
def load_rgba(path: Path | str) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"))


def save_rgba(arr: np.ndarray, path: Path | str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr.astype(np.uint8), "RGBA").save(path)


def frame_paths(folder: Path) -> list[Path]:
    framed = sorted(Path(folder).glob("frame_*.png"))
    return framed or sorted(p for p in Path(folder).glob("*.png") if not p.stem.startswith(("contact", "sheet")))


def split_grid(arr: np.ndarray, cols: int, rows: int, count: int | None = None) -> list[np.ndarray]:
    h, w = arr.shape[:2]
    cw, ch = w // cols, h // rows
    out = [arr[r * ch:(r + 1) * ch, c * cw:(c + 1) * cw].copy() for r in range(rows) for c in range(cols)]
    return out[:count] if count else out


def is_near(rgb: np.ndarray, colour, tol: int) -> np.ndarray:
    d = np.abs(rgb.astype(int) - np.array(colour, dtype=int)).max(axis=-1)
    return d <= tol


def keyish(rgb: np.ndarray, key) -> np.ndarray:
    """Pixels whose colour leans toward the key hue (the fringe that a plain key misses)."""
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    k = np.array(key) > 127
    on = [c for c, f in zip((r, g, b), k) if f]
    off = [c for c, f in zip((r, g, b), k) if not f]
    if not on or not off:
        return np.zeros(rgb.shape[:2], bool)
    lo_on = np.minimum.reduce(on) if len(on) > 1 else on[0]
    hi_off = np.maximum.reduce(off) if len(off) > 1 else off[0]
    return (lo_on > 170) & (lo_on - hi_off > 110)


# ---------------------------------------------------------------- palette
def extract_palette(arr: np.ndarray, key=None, min_count: int = 3, max_colours: int = 48) -> np.ndarray:
    """Locked palette from the master's own colours. A master with more colours than
    max_colours is fitted (max-coverage start, then k-means on its real colours), so
    snapping to it leaves the master looking the same instead of posterised."""
    m = arr[..., 3] > 127
    cols = arr[m][:, :3]
    if key is not None and len(cols):
        cols = cols[~keyish(cols[None], key)[0]]
    if not len(cols):
        raise ValueError("no opaque pixels to build a palette from")
    u, c = np.unique(cols, axis=0, return_counts=True)
    if len(u) <= max_colours:
        return u[np.argsort(-c)].astype(np.uint8)
    strip = Image.fromarray(cols.reshape(1, -1, 3).astype(np.uint8), "RGB")
    q = strip.quantize(colors=max_colours, method=Image.Quantize.MAXCOVERAGE)  # keeps small hues (eyes, cloth)
    pal = np.array(q.getpalette()[: max_colours * 3], float).reshape(-1, 3)
    pal = pal[np.unique(np.array(q).ravel())]
    uf, w = u.astype(float), c.astype(float)
    for _ in range(15):
        assign = ((uf[:, None, :] - pal[None]) ** 2).sum(-1).argmin(1)
        for k in range(len(pal)):
            sel = assign == k
            if sel.any():
                pal[k] = (uf[sel] * w[sel, None]).sum(0) / w[sel].sum()
    return np.unique(np.round(pal).astype(np.uint8), axis=0)


def snap_error(arr: np.ndarray, palette: np.ndarray) -> float:
    """Mean colour change (0-255) snapping causes; above about 5 the look visibly suffers."""
    m = arr[..., 3] > 127
    if not m.any():
        return 0.0
    s = snap(arr[..., :3], palette)
    return float(np.abs(s.astype(int) - arr[..., :3].astype(int))[m].mean())


def native_block(arr: np.ndarray, max_block: int = 24) -> tuple[int, int, int]:
    """Size and offset of the pixel grid an image model drew on (its 'big pixels')."""
    rgb = arr[..., :3].astype(int)
    ex = (np.abs(np.diff(rgb, axis=1)).max(-1) > 24).sum(0)  # edges between column x and x+1
    ey = (np.abs(np.diff(rgb, axis=0)).max(-1) > 24).sum(1)
    def best(edges):
        total = edges.sum()
        if not total:
            return 1, 0, 0.0
        # Divisors of the true size line up with every edge too; multiples line up with
        # only some. So the true size is the largest one that nearly every edge sits on.
        covs = {}
        for b in range(2, max_block + 1):
            hits = [edges[(np.arange(len(edges)) % b) == o].sum() for o in range(b)]
            o = int(np.argmax(hits))
            covs[b] = (hits[o] / total, o)
        ref = max(c for c, _ in covs.values())
        if ref < 0.7:  # a smooth image: no big-pixel grid to find
            return 1, 0, ref
        b = max(b for b, (c, _) in covs.items() if c >= 0.85 * ref)
        return b, (covs[b][1] + 1) % b, covs[b][0]

    bx, ox, _ = best(ex)
    by, oy, _ = best(ey)
    b = bx if bx == by or by == 1 else min(bx, by)
    return b, ox, oy


def to_native(arr: np.ndarray, block: int, ox: int = 0, oy: int = 0) -> np.ndarray:
    """One sample from the centre of each big pixel: crisp sprite pixels, no averaging."""
    if block <= 1:
        return arr.copy()
    ys = np.arange(oy + block // 2, arr.shape[0], block)
    xs = np.arange(ox + block // 2, arr.shape[1], block)
    return arr[np.ix_(ys, xs)]


def pick_key(palette: np.ndarray) -> str:
    """The key colour farthest from every palette colour (never green on a green goblin)."""
    best, best_d = "magenta", -1
    for name, k in KEYS.items():
        d = np.abs(palette.astype(int) - np.array(k)).sum(axis=1).min()
        if d > best_d:
            best, best_d = name, d
    return best


def snap(rgb: np.ndarray, palette: np.ndarray) -> np.ndarray:
    flat = rgb.reshape(-1, 3).astype(int)
    pal = palette.astype(int)
    d = ((flat[:, None, :] - pal[None, :, :]) ** 2).sum(-1)
    return pal[d.argmin(1)].reshape(rgb.shape).astype(np.uint8)


# ---------------------------------------------------------------- clean
def _drop_specks(mask: np.ndarray, min_px: int) -> np.ndarray:
    if min_px <= 1:
        return mask
    h, w = mask.shape
    seen = np.zeros_like(mask)
    keep = np.zeros_like(mask)
    for y, x in zip(*np.nonzero(mask)):
        if seen[y, x]:
            continue
        stack, comp = [(y, x)], []
        seen[y, x] = True
        while stack:
            cy, cx = stack.pop()
            comp.append((cy, cx))
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if len(comp) >= min_px:
            for cy, cx in comp:
                keep[cy, cx] = True
    return keep


def clean_frame(arr: np.ndarray, palette: np.ndarray, key=None, key_tol: int = 60, min_speck: int = 3) -> np.ndarray:
    rgb = arr[..., :3]
    alpha = arr[..., 3] > 127
    if key is not None:
        pal_d = np.sqrt(((rgb[..., None, :].astype(int) - palette.astype(int)[None, None]) ** 2).sum(-1)).min(-1)
        key_d = np.sqrt(((rgb.astype(int) - np.array(key)) ** 2).sum(-1))
        background = is_near(rgb, key, key_tol) | (key_d < pal_d) | keyish(rgb, key)
        alpha &= ~background
    alpha = _drop_specks(alpha, min_speck)
    out = np.zeros_like(arr)
    out[..., :3] = snap(rgb, palette)
    out[..., 3] = np.where(alpha, 255, 0)
    out[~alpha, :3] = 0
    return out


# ---------------------------------------------------------------- measure
def bbox(arr: np.ndarray):
    ys, xs = np.nonzero(arr[..., 3] > 127)
    if not len(ys):
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def foot_line(arr: np.ndarray) -> int | None:
    b = bbox(arr)
    return None if b is None else b[3]


def area(arr: np.ndarray) -> int:
    return int((arr[..., 3] > 127).sum())


def sprite_height(arr: np.ndarray) -> int:
    b = bbox(arr)
    return 0 if b is None else b[3] - b[1] + 1


def doubled_share(arr: np.ndarray, min_edges: int = 200) -> float:
    """Share of colour edges that sit on a 2-pixel grid (best offset). Real art at its own size
    puts about half of them there; a low-res drawing blown up 2x puts all of them there, with
    half the detail its size needs. 0.0 when the sprite is too small or plain to judge."""
    rgba = arr.astype(int)
    op = arr[..., 3] > 127
    ex = (np.abs(np.diff(rgba, axis=1)).max(-1) > 0) & (op[:, 1:] | op[:, :-1])  # between x and x+1
    ey = (np.abs(np.diff(rgba, axis=0)).max(-1) > 0) & (op[1:] | op[:-1])
    total = int(ex.sum() + ey.sum())
    if total < min_edges:
        return 0.0
    cx, cy = ex.sum(0), ey.sum(1)
    best = 0.0
    for o in (0, 1):  # an edge between pixel k and k+1 is on the grid when k+1-o is even
        on = cx[(np.arange(len(cx)) + 1 - o) % 2 == 0].sum() + cy[(np.arange(len(cy)) + 1 - o) % 2 == 0].sum()
        best = max(best, on / total)
    return round(float(best), 3)


def enclosed_holes(arr: np.ndarray) -> int:
    """Transparent pixels walled in by the body: where key colour sat inside the character."""
    t = arr[..., 3] <= 127
    h, w = t.shape
    outside = np.zeros_like(t)
    stack = [(y, x) for y in range(h) for x in (0, w - 1) if t[y, x]] + \
            [(y, x) for x in range(w) for y in (0, h - 1) if t[y, x]]
    for y, x in stack:
        outside[y, x] = True
    while stack:
        y, x = stack.pop()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < h and 0 <= nx < w and t[ny, nx] and not outside[ny, nx]:
                outside[ny, nx] = True
                stack.append((ny, nx))
    return int((t & ~outside).sum())


def register_feet(arr: np.ndarray, ground_y: int) -> np.ndarray:
    fy = foot_line(arr)
    if fy is None or fy == ground_y:
        return arr
    dy = ground_y - fy
    out = np.zeros_like(arr)
    h = arr.shape[0]
    if dy > 0:
        out[dy:] = arr[:h - dy]
    else:
        out[:h + dy] = arr[-dy:]
    return out


# ---------------------------------------------------------------- checks
def main_colours(arr: np.ndarray, min_share: float = 0.005) -> set[tuple]:
    """The master's colours that cover a real part of it (not single accent pixels)."""
    op = arr[..., 3] > 127
    if not op.any():
        return set()
    cols, n = np.unique(arr[op][:, :3], axis=0, return_counts=True)
    keep = n >= max(4, min_share * op.sum())
    return {tuple(int(v) for v in c) for c in cols[keep]}


def speckle_share(arr: np.ndarray) -> float:
    """Share of opaque pixels whose colour matches none of their opaque 4-neighbours: the
    salt-and-pepper boil a blurred or soft frame turns into once it is snapped to a palette."""
    op = arr[..., 3] > 127
    if not op.any():
        return 0.0
    rgb = arr[..., :3].astype(np.int32)
    code = (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2]
    code = np.where(op, code, -1)
    pad = np.pad(code, 1, constant_values=-2)
    c = pad[1:-1, 1:-1]
    same = np.zeros(c.shape, bool)
    nbrs = 0
    for nb in (pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]):
        same |= nb == c
        nbrs = nbrs + (nb >= 0)
    lonely = op & ~same & (nbrs >= 3)  # interior pixels only; outline tips are fine
    return float(lonely.sum() / op.sum())


def foot_span(arr: np.ndarray, rows: int = 3) -> tuple[int, int] | None:
    fy = foot_line(arr)
    if fy is None:
        return None
    xs = np.nonzero(arr[max(0, fy - rows + 1):fy + 1, :, 3] > 127)[1]
    return (int(xs.min()), int(xs.max())) if len(xs) else None


def foot_x(arr: np.ndarray, rows: int = 3, xspan: tuple[int, int] | None = None) -> float | None:
    """Mean column of the lowest `rows` opaque rows: where the feet stand. With `xspan`
    (the master's feet, widened), only those columns count, so a club or blade that hits
    the ground beside the feet isn't taken for a step."""
    a = arr[..., 3] > 127
    if xspan is not None:
        a = a.copy()
        a[:, :max(0, xspan[0])] = False
        a[:, xspan[1] + 1:] = False
    ys = np.nonzero(a.any(1))[0]
    if not len(ys):
        return None
    fy = int(ys.max())
    xs = np.nonzero(a[max(0, fy - rows + 1):fy + 1])[1]
    return float(xs.mean())


def edge_gap(arr: np.ndarray) -> int | None:
    """Fewest pixels between any opaque pixel and the canvas edge (0 = touching it, so the
    art is cut off there). None for an empty frame."""
    m = arr[..., 3] > 127
    if not m.any():
        return None
    ys, xs = np.nonzero(m)
    h, w = m.shape
    return int(min(xs.min(), w - 1 - xs.max(), ys.min(), h - 1 - ys.max()))


def pad_canvas(arr: np.ndarray, left: int, top: int, right: int | None = None, bottom: int | None = None) -> np.ndarray:
    """Same art on a bigger transparent canvas. Pixels are copied, never resampled."""
    right = left if right is None else right
    bottom = top if bottom is None else bottom
    h, w = arr.shape[:2]
    out = np.zeros((h + top + bottom, w + left + right, 4), np.uint8)
    out[top:top + h, left:left + w] = arr
    return out


def room_needed(frames: list[np.ndarray], margin: int = 2, step: int = 8) -> int:
    """Pixels to add on every side so every frame keeps `margin` clear of the edge,
    rounded up to `step` (0 when the canvas already fits)."""
    gaps = [g for g in (edge_gap(f) for f in frames) if g is not None]
    if not gaps or min(gaps) >= margin:
        return 0
    need = margin - min(gaps)
    return int(-(-need // step) * step)


def check_frames(frames: list[np.ndarray], palette: np.ndarray, key=None, ground_y: int | None = None,
                 master_area: int | None = None, airborne: set[int] | None = None,
                 scale_band=(0.72, 1.38), ghost_ratio: float = 1.18, hole_px: int = 40,
                 min_height: int | None = None, max_doubled: float = 0.9,
                 master: np.ndarray | None = None, planted: bool = False,
                 min_colour_keep: float = 0.7, max_slide: float = 4.0, edge_margin: int = 2) -> dict:
    """Every frame must keep `edge_margin` px clear of the canvas edge: art or an effect that
    touches the edge is cut off in game (owner's rule: nothing clips out of frame). The fix is
    more canvas (pad_canvas / room_needed), never smaller art.
    With `master`, three more of the owner's corrections become pass/fail: palette loss
    (a frame dropped the master's main colours), soft/blurry boil (far more lone speckle
    pixels than the master has) and, with `planted`, feet sliding sideways (idles and
    attacks that should not step)."""
    airborne = airborne or set()
    m_cols = main_colours(master) if master is not None else set()
    m_speck = speckle_share(master) if master is not None else 0.0
    m_span = foot_span(master) if master is not None else None
    if m_span is not None:
        m_span = (m_span[0] - 8, m_span[1] + 8)
    m_foot = foot_x(master, xspan=m_span) if master is not None else None
    pal = {tuple(int(v) for v in c) for c in palette}
    problems: list[str] = []
    rows = []
    areas = [area(f) for f in frames]
    if master_area is None:
        master_area = int(np.median(areas)) if areas else 0
    for i, f in enumerate(frames):
        a = f[..., 3]
        op = a > 127
        rgb = f[..., :3][op]
        row = {"frame": i + 1, "area": areas[i]}
        row["softAlpha"] = int(((a > 0) & (a < 255)).sum())
        row["offPalette"] = int(sum(1 for c in map(tuple, rgb.tolist()) if c not in pal)) if len(rgb) else 0
        row["keyResidue"] = int(keyish(rgb[None], key)[0].sum()) if (key is not None and len(rgb)) else 0
        row["holes"] = enclosed_holes(f)
        fy = foot_line(f)
        row["footLine"] = fy
        ratio = areas[i] / master_area if master_area else 1.0
        row["scaleRatio"] = round(ratio, 3)
        n = []
        if i > 0:
            n.append(areas[i - 1])
        if i + 1 < len(frames):
            n.append(areas[i + 1])
        # Two poses laid over each other make a frame clearly bigger than its neighbours.
        # A numeric hint only: the reviewer still counts heads and eyes on the PNG sheet.
        row["ghost"] = bool(n and areas[i] > max(n) * ghost_ratio and ratio > scale_band[0])
        row["repeatOfPrevious"] = bool(i > 0 and np.array_equal(f, frames[i - 1]))
        row["height"] = sprite_height(f)
        row["doubledShare"] = doubled_share(f)
        if row["doubledShare"] > max_doubled:
            problems.append(f"frame {i + 1}: drawn on a 2x grid ({row['doubledShare']:.0%} of edges), half the detail its size needs; draw it at full detail")
        if min_height and (i + 1) not in airborne and row["height"] < min_height * 0.85:
            problems.append(f"frame {i + 1}: sprite {row['height']} px tall, the rules ask about {min_height}")
        if row["holes"] > hole_px:
            problems.append(f"frame {i + 1}: {row['holes']} see-through pixels walled in by the body; if that is not real negative space (between arm and body), key colour was drawn there: redraw it")
        for k in ("softAlpha", "offPalette", "keyResidue"):
            if row[k]:
                problems.append(f"frame {i + 1}: {k} {row[k]}")
        if ground_y is not None and fy is not None and fy != ground_y and (i + 1) not in airborne:
            problems.append(f"frame {i + 1}: feet at row {fy}, ground line is {ground_y}")
        if not (scale_band[0] <= ratio <= scale_band[1]):
            problems.append(f"frame {i + 1}: size {ratio:.2f}x the master (scale drift)")
        if row["ghost"]:
            problems.append(f"frame {i + 1}: bigger than both neighbours, looks like two poses overlaid")
        row["edgeGap"] = edge_gap(f)
        if row["edgeGap"] is not None and row["edgeGap"] < edge_margin:
            problems.append(f"frame {i + 1}: art {row['edgeGap']} px from the canvas edge (needs {edge_margin}); "
                            f"it clips out of frame. Give the action more canvas (pixel_frames.py pad), keep the art size")
        if row["repeatOfPrevious"]:
            problems.append(f"frame {i + 1}: same drawing as frame {i}; use a hold in the timing, not a copy")
        if master is not None:
            have = {tuple(int(v) for v in c) for c in rgb.tolist()} if len(rgb) else set()
            kept = len(m_cols & have) / len(m_cols) if m_cols else 1.0
            row["masterColoursKept"] = round(kept, 3)
            if kept < min_colour_keep:
                problems.append(f"frame {i + 1}: keeps only {kept:.0%} of the master's main colours (palette loss)")
            row["speckle"] = round(speckle_share(f), 4)
            if row["speckle"] > max(2 * m_speck, m_speck + 0.01):
                problems.append(f"frame {i + 1}: {row['speckle']:.1%} lone speckle pixels vs the master's {m_speck:.1%} (soft or blurry pixels boiled into noise)")
            fx = foot_x(f, xspan=m_span)
            row["footShift"] = None if (fx is None or m_foot is None) else round(fx - m_foot, 2)
            if planted and (i + 1) not in airborne and m_foot is not None:
                if fx is None:
                    problems.append(f"frame {i + 1}: no feet where the master stands (feet slid away)")
                elif abs(row["footShift"]) > max_slide:
                    problems.append(f"frame {i + 1}: feet slid {row['footShift']:+.1f} px sideways from the master's stance")
        rows.append(row)
    return {"pass": not problems, "problems": problems, "frames": rows, "masterArea": master_area, "groundLine": ground_y,
            "edgeTouch": [i + 1 for i, row in enumerate(rows) if row.get("edgeGap") is not None and row["edgeGap"] < edge_margin]}


# ---------------------------------------------------------------- template / cut
ASPECTS = (1.0, 1.5, 2 / 3)  # the shapes ChatGPT image edits come back in (1024x1024, 1536x1024, 1024x1536)


def _layout(cells: int, w: int, h: int) -> int:
    """Columns for the cell grid whose shape is closest to a ChatGPT output shape."""
    best, best_err = cells, 1e9
    for cols in range(1, cells + 1):
        rows = -(-cells // cols)
        asp = (cols * w) / (rows * h)
        err = min(abs(np.log(asp / a)) for a in ASPECTS) + 0.05 * (rows * cols - cells)
        if err < best_err:
            best, best_err = cols, err
    return best


def make_template(prev: np.ndarray, nxt: np.ndarray, middles: int, block: int, key_name: str,
                  ground_y: int, top_y: int | None) -> tuple[Image.Image, dict]:
    """[previous | blank x middles | next], read left to right, top to bottom, on one
    big-pixel grid, padded with key colour to a shape ChatGPT returns unchanged."""
    h, w = prev.shape[:2]
    cells = middles + 2
    key = KEYS[key_name]
    gut = block  # one black big pixel between cells
    cols = _layout(cells, w, h)
    rows = -(-cells // cols)
    cw, ch = w * block + gut, h * block + gut
    W0, H0 = cols * cw - gut, rows * ch - gut
    asp = min(ASPECTS, key=lambda a: abs(np.log((W0 / H0) / a)))
    W, H = W0, H0
    if W0 / H0 < asp:
        W = int(np.ceil(H0 * asp / block)) * block
    else:
        H = int(np.ceil(W0 / asp / block)) * block
    canvas = Image.new("RGB", (W, H), key)
    guide = tuple(int(v * 0.75) for v in key)
    d = ImageDraw.Draw(canvas)
    origins = [((i % cols) * cw, (i // cols) * ch) for i in range(cells)]
    for i, (x, y) in enumerate(origins):
        gy = y + (ground_y + 1) * block
        if gy + block <= y + h * block:
            d.rectangle([x, gy, x + w * block - 1, gy + block - 1], fill=guide)
        if top_y is not None and top_y > 0:
            ty = y + (top_y - 1) * block
            for tx in range(x, x + w * block, block * 4):
                d.rectangle([tx, ty, tx + block * 2 - 1, ty + block - 1], fill=guide)
        if (i + 1) % cols and i + 1 < cells:
            d.rectangle([x + w * block, y, x + cw - 1, y + h * block - 1], fill=(0, 0, 0))
        if i + cols < cells or (i // cols) < rows - 1:
            d.rectangle([x, y + h * block, x + w * block - 1, y + ch - 1], fill=(0, 0, 0))
    for idx, src in ((0, prev), (cells - 1, nxt)):
        big = Image.fromarray(src, "RGBA").resize((w * block, h * block), Image.NEAREST)
        cell = Image.new("RGB", big.size, key)
        cell.paste(big, (0, 0), big)
        canvas.paste(cell, origins[idx])
    meta = {"frameSize": [w, h], "cells": cells, "middles": middles, "block": block, "gutter": gut,
            "cols": cols, "rows": rows, "origins": origins, "order": "left to right, top to bottom",
            "key": key_name, "keyRGB": list(key), "groundLine": ground_y, "topLine": top_y,
            "templateSize": [W, H]}
    return canvas, meta


def cut_template(img: Image.Image, meta: dict) -> list[np.ndarray]:
    W, H = meta["templateSize"]
    w, h = meta["frameSize"]
    b = meta["block"]
    big = np.array(img.convert("RGB").resize((W, H), Image.NEAREST))
    frames = []
    for x0, y0 in meta["origins"][1:-1]:
        cell = big[y0:y0 + h * b, x0:x0 + w * b]
        # centre sample of each big pixel: the model's own pixel, never an average
        small = cell[b // 2::b, b // 2::b][:h, :w]
        rgba = np.concatenate([small, np.full((h, w, 1), 255, np.uint8)], -1)
        frames.append(rgba)
    return frames


# ---------------------------------------------------------------- effects
def fx_split(drawn: np.ndarray, body: np.ndarray, tol: int = 8) -> tuple[np.ndarray, np.ndarray]:
    da, ba = drawn[..., 3] > 127, body[..., 3] > 127
    diff = da & (~ba | (np.abs(drawn[..., :3].astype(int) - body[..., :3].astype(int)).max(-1) > tol))
    fx = np.zeros_like(drawn)
    fx[diff] = drawn[diff]
    return fx, body.copy()


# ---------------------------------------------------------------- sheet / play
def parse_timing(spec: str, n: int) -> list[int]:
    if not spec:
        return [2] * n
    holds = [int(x) for x in spec.replace(" ", "").split(",") if x]
    if len(holds) != n:
        raise ValueError(f"timing has {len(holds)} holds for {n} drawn poses")
    return holds


def contact_sheet(frames: list[np.ndarray], scale: int, ground_y: int | None, top_y: int | None,
                  holds: list[int] | None = None, cols: int = 6, flags: dict | None = None) -> Image.Image:
    h, w = frames[0].shape[:2]
    pad, label = 4, 14
    cw, ch = w * scale + pad * 2, h * scale + pad * 2 + label
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cw * min(cols, len(frames)), ch * rows), (236, 236, 240))
    d = ImageDraw.Draw(sheet)
    for i, f in enumerate(frames):
        x0, y0 = (i % cols) * cw + pad, (i // cols) * ch + pad
        tile = Image.new("RGB", (w * scale, h * scale), (255, 255, 255))
        big = Image.fromarray(f, "RGBA").resize((w * scale, h * scale), Image.NEAREST)
        tile.paste(big, (0, 0), big)
        sheet.paste(tile, (x0, y0))
        if ground_y is not None:
            gy = y0 + (ground_y + 1) * scale
            d.line([(x0, gy), (x0 + w * scale, gy)], fill=(220, 30, 30), width=1)
        if top_y is not None:
            ty = y0 + top_y * scale
            d.line([(x0, ty), (x0 + w * scale, ty)], fill=(40, 120, 220), width=1)
        txt = f"{i + 1}" + (f" x{holds[i]}" if holds else "")
        bad = flags and (i + 1) in flags
        d.text((x0, y0 + h * scale + 1), txt + (" !" if bad else ""), fill=(200, 0, 0) if bad else (20, 20, 20))
    return sheet


def write_play(frames: list[np.ndarray], holds: list[int], out_dir: Path, name: str, scale: int) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    timeline = [i for i, hcount in enumerate(holds) for _ in range(hcount)]
    # GIF delays are in 10 ms steps; 4,4,5 cs averages 41.7 ms = 24 fps
    pattern = [40, 40, 50]
    durations = [pattern[t % 3] for t in range(len(timeline))]
    h, w = frames[0].shape[:2]
    imgs = []
    for idx in timeline:
        bg = Image.new("RGBA", (w, h), (255, 255, 255, 255))
        bg.alpha_composite(Image.fromarray(frames[idx], "RGBA"))
        imgs.append(bg.convert("RGB").resize((w * scale, h * scale), Image.NEAREST))
    gif = out_dir / f"{name}_24fps.gif"
    imgs[0].save(gif, save_all=True, append_images=imgs[1:], duration=durations, loop=0, disposal=2)
    meta = {"name": name, "fps": FPS, "drawnPoses": len(frames), "holds": holds, "ticks": len(timeline),
            "seconds": round(len(timeline) / FPS, 3), "timeline": timeline, "gradingGif": gif.name,
            "note": "The GIF is for the owner to watch. Agents check the PNG contact sheet only."}
    (out_dir / f"{name}_timeline.json").write_text(json.dumps(meta, indent=2))
    return meta


# ---------------------------------------------------------------- key pose sheet
def _cell_background(cell: np.ndarray) -> np.ndarray:
    """The flat background the image tool drew: the median colour of the cell's border."""
    border = np.concatenate([cell[:3].reshape(-1, 4), cell[-3:].reshape(-1, 4),
                             cell[:, :3].reshape(-1, 4), cell[:, -3:].reshape(-1, 4)])
    return np.median(border[:, :3], axis=0)


def key_cell(cell: np.ndarray, tol: int = 70) -> np.ndarray:
    """Transparent where the cell shows its flat background (and its fringe), opaque elsewhere."""
    out = cell.copy()
    bg = _cell_background(cell)
    rgb = cell[..., :3].astype(int)
    near = np.sqrt(((rgb - bg) ** 2).sum(-1)) < tol
    fringe = keyish(cell[..., :3], tuple(int(v) for v in bg)) if (bg.max() - bg.min()) > 150 else np.zeros_like(near)
    out[..., 3] = np.where(near | fringe | (cell[..., 3] < 128), 0, 255)
    return out


def sample_down(arr: np.ndarray, step: float) -> np.ndarray:
    """One sample from the centre of each sprite pixel, for a big-pixel size that may not be whole.
    Never averages, so no new colours."""
    if step <= 1:
        return arr.copy()
    ys = (np.arange(int(arr.shape[0] / step)) * step + step / 2).astype(int)
    xs = (np.arange(int(arr.shape[1] / step)) * step + step / 2).astype(int)
    return arr[np.ix_(ys[ys < arr.shape[0]], xs[xs < arr.shape[1]])]


def _place(sprite_px: np.ndarray, canvas: tuple[int, int], ground: int, foot_cx: float | None) -> np.ndarray:
    """Put a sprite on the canvas with its lowest row on the ground row and its feet under foot_cx."""
    w, h = canvas
    out = np.zeros((h, w, 4), np.uint8)
    b = bbox(sprite_px)
    if b is None:
        return out
    crop = sprite_px[b[1]:b[3] + 1, b[0]:b[2] + 1]
    fx = foot_x(crop)
    if foot_cx is None or fx is None:  # the rest pose: centre the whole drawing
        cx, target = crop.shape[1] / 2, w / 2
    else:  # every other pose: feet under the rest pose's feet
        cx, target = fx, foot_cx
    x0 = int(round(target - cx))
    y0 = ground - crop.shape[0] + 1
    for yy in range(crop.shape[0]):
        for_y = y0 + yy
        if not 0 <= for_y < h:
            continue
        xs0, xs1 = max(0, x0), min(w, x0 + crop.shape[1])
        if xs1 <= xs0:
            continue
        row = crop[yy, xs0 - x0:xs1 - x0]
        m = row[:, 3] > 127
        out[for_y, xs0:xs1][m] = row[m]
    return out


def keysheet(sheet: np.ndarray, cols: int, rows: int, names: list[str], canvas: tuple[int, int], ground: int,
             height: int, margin: int = 2, inset: float = 0.02, max_colours: int = 48) -> dict:
    """Slice a pose sheet into named key frames that share one canvas and one palette.

    The first named cell is the rest pose: its drawn height sets the sprite-pixel size for every
    cell (so poses keep their size relative to each other) and its colours set the palette.
    A cell named "" or "-" is skipped. Returns frames, palette and per-cell numbers."""
    cells = split_grid(sheet, cols, rows)
    keyed = {}
    for name, cell in zip(names, cells):
        if not name or name == "-":
            continue
        ih, iw = cell.shape[:2]
        dy, dx = int(ih * inset), int(iw * inset)
        keyed[name] = key_cell(cell[dy:ih - dy, dx:iw - dx])
    rest_name = next(n for n in names if n and n != "-")
    rest = keyed[rest_name]
    drawn_h = sprite_height(rest)
    if not drawn_h:
        raise ValueError(f"the rest cell ({rest_name}) has nothing on it after keying the background")
    step = drawn_h / height
    b, _, _ = native_block(rest)
    if b > 1 and abs(b - step) <= 0.15 * b:
        step = float(b)  # the tool drew on a clean grid: use it exactly
    small = {n: sample_down(c, step) for n, c in keyed.items()}
    palette = extract_palette(small[rest_name], max_colours=max_colours)
    small = {n: clean_frame(c, palette) for n, c in small.items()}
    rest_px = _place(small[rest_name], canvas, ground, None)
    foot_cx = foot_x(rest_px)
    frames = {n: _place(c, canvas, ground, foot_cx) for n, c in small.items()}
    # Room for every pose on one shared canvas, added only where a pose needs it. The game shows
    # battlefield sprites feet-locked (frame bottom pinned to the ground, centred sideways), so the
    # sides grow together and keep the feet centred; the top grows alone for raised weapons and
    # the bottom only if something hangs below the ground row. Growing all four sides by the
    # widest need made a sideways club swing push goons past what 360p holds at 2x.
    w0, h0 = canvas
    big = max(max(c.shape[1], c.shape[0]) for c in small.values()) + margin
    roomy = (w0 + 2 * big, h0 + 2 * big)
    need = {"side": 0, "top": 0, "bottom": 0}
    for c in small.values():
        bb = bbox(_place(c, roomy, ground + big, foot_cx + big if foot_cx is not None else None))
        if bb is None:
            continue
        x0, y0, x1, y1 = bb[0] - big, bb[1] - big, bb[2] - big, bb[3] - big  # on the rules canvas
        need["side"] = max(need["side"], margin - x0, x1 - (w0 - 1 - margin))
        need["top"] = max(need["top"], margin - y0)
        need["bottom"] = max(need["bottom"], y1 - (h0 - 1 - margin))
    side, top, bottom = (-(-max(0, need[k]) // 2) * 2 for k in ("side", "top", "bottom"))  # even px
    size = (w0 + 2 * side, h0 + top + bottom)
    frames = {n: _place(c, size, ground + top, foot_cx + side if foot_cx is not None else None)
              for n, c in small.items()}
    rest_area = area(frames[rest_name])
    report = {}
    for n, f in frames.items():
        row = {"height": sprite_height(f), "area": area(f), "edgeGap": edge_gap(f)}
        problems = []
        if rest_area and not 0.5 <= row["area"] / rest_area <= 1.7:
            problems.append(f"{row['area'] / rest_area:.0%} of the rest pose's size: a different scale, a cut-off "
                            "pose or a missed background; redraw this cell at the rest pose's size")
        if row["edgeGap"] is not None and row["edgeGap"] < margin:
            problems.append(f"{row['edgeGap']} px from the canvas edge: the pose is cut off in its cell; redraw it with room")
        row["problems"] = problems
        report[n] = row
    return {"frames": frames, "palette": palette, "step": round(step, 3),
            "pad": {"side": side, "top": top, "bottom": bottom},
            "size": [size[0], size[1]], "ground": ground + top, "cells": report}


# ---------------------------------------------------------------- cli
def _load_frames(args) -> list[np.ndarray]:
    if getattr(args, "grid", None):
        cols, rows = (int(v) for v in args.grid.lower().split("x"))
        return split_grid(load_rgba(args.src), cols, rows, args.count)
    src = Path(args.src)
    return [load_rgba(p) for p in frame_paths(src)] if src.is_dir() else [load_rgba(src)]


def _palette(args) -> np.ndarray:
    data = json.loads(Path(args.palette).read_text())
    return np.array(data["colours"], np.uint8)


def _key(args, data=None):
    name = getattr(args, "key", None) or (data or {}).get("key")
    return KEYS[name] if name else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("palette", help="locked palette from the master sprite")
    p.add_argument("master"); p.add_argument("-o", "--out", required=True)
    p.add_argument("--key", choices=KEYS); p.add_argument("--max-colours", type=int, default=48)

    p = sub.add_parser("native", help="find the model's big-pixel grid and sample it down to sprite pixels")
    p.add_argument("image"); p.add_argument("-o", "--out", required=True); p.add_argument("--block", type=int)

    p = sub.add_parser("template", help="[previous | blank x N | next] canvas for one edit call")
    p.add_argument("--prev", required=True); p.add_argument("--next", required=True)
    p.add_argument("--middles", type=int, default=1); p.add_argument("--block", type=int, default=6)
    p.add_argument("--palette", required=True); p.add_argument("--key", choices=KEYS)
    p.add_argument("--master", help="master sprite, for ground line and height guide")
    p.add_argument("-o", "--out", required=True)

    p = sub.add_parser("cut", help="cut a returned template into sprite-size frames")
    p.add_argument("returned"); p.add_argument("--meta", required=True); p.add_argument("-o", "--out", required=True)
    p.add_argument("--prefix", default="mid")

    for name in ("clean", "check", "sheet", "register"):
        p = sub.add_parser(name)
        p.add_argument("src", help="folder of frame PNGs, one PNG, or a grid sheet with --grid")
        p.add_argument("--grid"); p.add_argument("--count", type=int)
        p.add_argument("--palette"); p.add_argument("--key", choices=KEYS)
        p.add_argument("--master"); p.add_argument("--airborne", default="", help="frame numbers off the ground, e.g. 5,6")
        p.add_argument("-o", "--out")
        p.add_argument("--scale", type=int, default=3); p.add_argument("--timing", default="")
        p.add_argument("--min-height", type=int, help="sprite height in px from art/pixel_rules.json")
        p.add_argument("--planted", action="store_true", help="feet must stay where the master stands (idles, attacks without a step)")

    p = sub.add_parser("pad", help="same art on a bigger canvas: room for swings and effects (never resized)")
    p.add_argument("src"); p.add_argument("-o", "--out", required=True)
    p.add_argument("--px", type=int, help="pixels to add on every side")
    p.add_argument("--fit", help="folder of an action's frames: add just enough room for all of them")
    p.add_argument("--margin", type=int, default=2)

    p = sub.add_parser("fxsplit", help="effect layer = frame drawn over the body minus the body")
    p.add_argument("--drawn", required=True); p.add_argument("--body", required=True); p.add_argument("-o", "--out", required=True)

    p = sub.add_parser("keysheet", help="slice the owner's start/end pose sheet into named key frames")
    p.add_argument("sheet"); p.add_argument("--layout", required=True, help="JSON with grid and cell names")
    p.add_argument("--rules", help="the game's art/pixel_rules.json (canvas, sprite height, ground row)")
    p.add_argument("--class", dest="size_class", default="hero", help="size class in the rules: goon, hero or boss")
    p.add_argument("--margin", type=int, default=2); p.add_argument("-o", "--out", required=True)

    p = sub.add_parser("play", help="24 fps timeline with holds + grading GIF for the owner")
    p.add_argument("src"); p.add_argument("--timing", required=True, help="hold per drawn pose, e.g. 3,2,1,1,4,2")
    p.add_argument("--name", required=True); p.add_argument("-o", "--out", required=True); p.add_argument("--scale", type=int, default=3)

    a = ap.parse_args(argv)

    if a.cmd == "palette":
        m = load_rgba(a.master)
        pal = extract_palette(m, KEYS[a.key] if a.key else KEYS["green"], max_colours=a.max_colours)
        key = pick_key(pal)
        fy, b = foot_line(m), bbox(m)
        err = round(snap_error(m, pal), 2)
        out = {"colours": pal.tolist(), "key": key, "groundLine": fy, "topLine": b[1] if b else None,
               "masterArea": area(m), "frameSize": [m.shape[1], m.shape[0]], "snapError": err,
               "spriteHeight": sprite_height(m), "doubledShare": doubled_share(m)}
        if out["doubledShare"] > 0.9:
            print(f"warning: the master is a 2x blow-up ({out['doubledShare']:.0%} of its edges on a 2x grid): its real "
                  f"detail is about {out['spriteHeight'] // 2} px tall. Draw it again at full detail for this size.",
                  file=sys.stderr)
        if err > 5:
            print(f"warning: snapping changes the master by {err} on average; raise --max-colours "
                  "so cleanup keeps the drawn look", file=sys.stderr)
        Path(a.out).write_text(json.dumps(out, indent=1))
        print(json.dumps({k: v for k, v in out.items() if k != "colours"} | {"colourCount": len(pal)}))
        return 0

    if a.cmd == "native":
        big = load_rgba(a.image)
        b, ox, oy = (a.block, 0, 0) if a.block else native_block(big)
        small = to_native(big, b, ox, oy)
        save_rgba(small, a.out)
        print(json.dumps({"block": int(b), "offset": [int(ox), int(oy)], "size": [small.shape[1], small.shape[0]]}))
        return 0

    if a.cmd == "template":
        data = json.loads(Path(a.palette).read_text())
        key_name = a.key or data["key"]
        img, meta = make_template(load_rgba(a.prev), load_rgba(a.next), a.middles, a.block, key_name,
                                  data["groundLine"], data.get("topLine"))
        img.save(a.out)
        Path(a.out).with_suffix(".json").write_text(json.dumps(meta, indent=1))
        print(json.dumps(meta))
        return 0

    if a.cmd == "cut":
        meta = json.loads(Path(a.meta).read_text())
        frames = cut_template(Image.open(a.returned), meta)
        for i, f in enumerate(frames, 1):
            save_rgba(f, Path(a.out) / f"{a.prefix}_{i:02d}.png")
        print(f"cut {len(frames)} frame(s) into {a.out}")
        return 0

    if a.cmd == "pad":
        src = load_rgba(a.src)
        px = a.px
        if px is None:
            if not a.fit:
                ap.error("pad needs --px or --fit")
            px = room_needed([load_rgba(q) for q in sorted(Path(a.fit).glob("*.png"))], a.margin)
        save_rgba(pad_canvas(src, px, px), Path(a.out))
        h, w = src.shape[:2]
        print(json.dumps({"pad": px, "size": [w + 2 * px, h + 2 * px], "out": a.out}))
        return 0

    if a.cmd == "keysheet":
        lay = json.loads(Path(a.layout).read_text())
        cols, rows = (int(v) for v in lay["grid"].lower().split("x"))
        rules = json.loads(Path(a.rules).read_text()) if a.rules else {}
        canvas = tuple(rules.get("canvas", {}).get(a.size_class, lay.get("canvas", [128, 128])))
        height = rules.get("spriteHeight", {}).get(a.size_class, lay.get("spriteHeight", 112))
        ground = rules.get("groundRow", lay.get("groundRow", canvas[1] - 7))
        res = keysheet(load_rgba(a.sheet), cols, rows, [c["name"] for c in lay["cells"]], canvas, ground, height, a.margin)
        out = Path(a.out)
        for n, f in res["frames"].items():
            save_rgba(f, out / f"{n}.png")
        pal = res["palette"]
        rest = next(c["name"] for c in lay["cells"] if c["name"] not in ("", "-"))
        rf = res["frames"][rest]
        (out / "palette.json").write_text(json.dumps({"colours": pal.tolist(), "key": pick_key(pal),
                                                      "groundLine": foot_line(rf), "topLine": bbox(rf)[1],
                                                      "masterArea": area(rf), "frameSize": res["size"]}, indent=1))
        names = list(res["frames"])
        contact_sheet([res["frames"][n] for n in names], 2, res["ground"], bbox(rf)[1], None).save(out / "keys_sheet.png")
        bad = {n: c["problems"] for n, c in res["cells"].items() if c["problems"]}
        if min(640 // res["size"][0], 360 // res["size"][1]) < 2:
            bad["canvas"] = [f"{res['size'][0]}x{res['size'][1]} is too big for Flow's 360p at 2x: a pose reaches "
                             "far out (check keys_sheet.png); redraw that pose closer in, or use 720p"]
        meta = {"pass": not bad, "rest": rest, "keys": names, "size": res["size"], "pad": res["pad"],
                "groundRow": res["ground"], "pixelStep": res["step"], "colours": len(pal),
                "cells": res["cells"], "sheet": "keys_sheet.png",
                "flowScale360p": min(640 // res["size"][0], 360 // res["size"][1]),
                "next": "prep each key for Flow: pixel_from_video.py prep <out>/<key>.png --size 640x360 --scale 2 -o <flow>/<key>"}
        (out / "keys.json").write_text(json.dumps(meta, indent=1))
        print(json.dumps({k: v for k, v in meta.items() if k != "cells"} | {"problems": bad}))
        return 0 if not bad else 1

    if a.cmd == "fxsplit":
        fx, body = fx_split(load_rgba(a.drawn), load_rgba(a.body))
        save_rgba(fx, a.out)
        print(f"effect layer: {area(fx)} px -> {a.out}")
        return 0

    if a.cmd == "play":
        frames = [load_rgba(p) for p in frame_paths(Path(a.src))]
        meta = write_play(frames, parse_timing(a.timing, len(frames)), Path(a.out), a.name, a.scale)
        print(json.dumps({k: v for k, v in meta.items() if k != "timeline"}))
        return 0

    frames = _load_frames(a)
    data = json.loads(Path(a.palette).read_text()) if a.palette else {}
    pal = np.array(data["colours"], np.uint8) if data else None
    key = _key(a, data)
    ground = data.get("groundLine")
    top = data.get("topLine")
    if a.master:
        m = load_rgba(a.master)
        ground, top = foot_line(m), bbox(m)[1]
    airborne = {int(x) for x in a.airborne.split(",") if x}

    if a.cmd == "clean":
        if pal is None:
            ap.error("clean needs --palette")
        for i, f in enumerate(frames, 1):
            save_rgba(clean_frame(f, pal, key), Path(a.out) / f"frame_{i:02d}.png")
        print(f"cleaned {len(frames)} frame(s) into {a.out}")
        return 0

    if a.cmd == "register":
        if ground is None:
            ap.error("register needs --palette or --master for the ground line")
        for i, f in enumerate(frames, 1):
            g = f if i in airborne else register_feet(f, ground)
            save_rgba(g, Path(a.out) / f"frame_{i:02d}.png")
        print(f"feet on row {ground} for {len(frames) - len(airborne)} frame(s) into {a.out}")
        return 0

    if a.cmd == "check":
        if pal is None:
            ap.error("check needs --palette")
        rep = check_frames(frames, pal, key, ground, data.get("masterArea"), airborne, min_height=a.min_height,
                           master=m if a.master else None, planted=a.planted)
        if a.out:
            Path(a.out).write_text(json.dumps(rep, indent=1))
        print("PASS" if rep["pass"] else "FAIL")
        for line in rep["problems"]:
            print(" -", line)
        return 0 if rep["pass"] else 1

    if a.cmd == "sheet":
        holds = parse_timing(a.timing, len(frames)) if a.timing else None
        flags = None
        if pal is not None:
            rep = check_frames(frames, pal, key, ground, data.get("masterArea"), airborne,
                               master=m if a.master else None, planted=a.planted)
            flags = {int(p.split(":")[0].split()[1]) for p in rep["problems"]}
        sheet = contact_sheet(frames, a.scale, ground, top, holds, flags=flags)
        out = a.out or "contact_sheet.png"
        if not out.lower().endswith(".png"):
            ap.error("contact sheets are PNG only")
        sheet.save(out)
        print(f"contact sheet {sheet.size[0]}x{sheet.size[1]} -> {out}")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
