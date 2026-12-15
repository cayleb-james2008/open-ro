#!/usr/bin/env python3
"""Open-Ro sprite-artist route: animate a character frame by frame from its own key poses.

The owner's image tool draws a 4x4 (or older 4x3) reference sheet of the character: every
pose it needs, on flat magenta. `pixel_frames.py keysheet` slices it into native-size keys.
This script then animates the way a sprite artist does, with no video model and no credits:

  * the key drawings are the anchor poses (the character always stays the owner's art);
  * every drawn pose between them is the nearest key re-posed in code: squash and stretch
    anchored at the feet, a lean that grows toward the head, a chest swell for breathing,
    a lunge or recoil offset, a blink, a hit flash, a smear on the fastest move. Each pose
    is resampled nearest-neighbour (no new colours, no soft pixels) and re-outlined;
  * effects are drawn in code on their own layer from a small library (cursed energy,
    bite snap, claw arcs, speed streaks, dust, hit wisps), sized to the character, in the
    character's effect colours, and always inside the canvas (the canvas grows if needed);
  * holds give the timing at 24 fps (8 to 12 drawn poses per action, ART-003).

Subcommands
  defringe  remove the magenta key fringe the image tool leaves on the outline (ART-006)
  animate   keys + a recipe JSON -> body frames, fx frames, composite frames, check JSON,
            PNG contact sheet, 24 fps grading GIF, timeline
  compare   side-by-side 24 fps GIF (another route's frames + timeline next to ours), for the owner
  layout    print the 4x4 reference-sheet layout (cell names + what to draw) for the image tool

Agents grade the PNG contact sheets; GIFs are for the owner.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_frames as pf  # noqa: E402
import sprite_bleed_check as sbc  # noqa: E402

FPS = 24

# Effect palettes. Pick the one that matches the character's own move in its show.
FX_PALETTES = {
    # JJK cursed energy: dark, inky purple with a pale core
    "cursed": [(12, 4, 22), (46, 16, 78), (92, 40, 146), (150, 86, 210), (210, 168, 246), (250, 242, 255)],
    # blue/white chakra or ki
    "chakra": [(8, 14, 40), (20, 52, 120), (40, 110, 210), (100, 180, 250), (190, 232, 255), (250, 252, 255)],
    # fire
    "fire": [(40, 8, 4), (120, 28, 8), (210, 70, 14), (250, 150, 30), (255, 220, 110), (255, 250, 220)],
    # steel slash (blades, kunai)
    "steel": [(20, 22, 34), (70, 78, 104), (130, 142, 170), (190, 202, 222), (232, 238, 248), (255, 255, 255)],
}
DUST = [(70, 60, 74), (130, 118, 128), (178, 166, 170), (214, 204, 204)]


# ---------------------------------------------------------------- small raster helpers
def _shift(m: np.ndarray, dy: int, dx: int) -> np.ndarray:
    out = np.zeros_like(m)
    h, w = m.shape[:2]
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = m[ys, xs]
    return out


def edge_pixels(op: np.ndarray) -> np.ndarray:
    """Opaque pixels with a transparent 4-neighbour (or on the canvas edge)."""
    inner = op.copy()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        inner &= _shift(op, dy, dx)
    return op & ~inner


def luma(rgb: np.ndarray) -> np.ndarray:
    rgb = rgb.astype(np.float32)
    return 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]


def magenta_fringe(rgb: np.ndarray) -> np.ndarray:
    """Colours that come from the image tool's magenta key bleeding into the outline:
    red and blue both up, green almost gone. The character's own purples keep their green."""
    r, g, b = (rgb[..., i].astype(np.int32) for i in range(3))
    lo = np.minimum(r, b)
    return (lo > 36) & (g < 0.42 * lo) & (np.abs(r - b) < 0.6 * np.maximum(r, b))


def defringe(arr: np.ndarray, outline: tuple[int, int, int], passes: int = 3) -> tuple[np.ndarray, int]:
    """Outline pixels in key-fringe colours: dropped where a dark outline already sits inside
    them, recoloured to the outline colour where they ARE the outline."""
    out = arr.copy()
    fixed = 0
    for _ in range(passes):
        op = out[..., 3] > 127
        e = edge_pixels(op)
        bad = e & magenta_fringe(out[..., :3])
        if not bad.any():
            break
        dark = op & (luma(out[..., :3]) < 40) & ~bad
        has_dark = np.zeros_like(op)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            has_dark |= _shift(dark, dy, dx)
        drop = bad & has_dark
        recol = bad & ~has_dark
        out[drop, 3] = 0
        out[recol, :3] = outline
        fixed += int(bad.sum())
    # interior fringe colours (rare): take the outline colour too
    op = out[..., 3] > 127
    inner_bad = op & magenta_fringe(out[..., :3])
    out[inner_bad, :3] = outline
    return out, fixed + int(inner_bad.sum())


def fringe_count(arr: np.ndarray) -> int:
    op = arr[..., 3] > 127
    return int((op & magenta_fringe(arr[..., :3])).sum())


def outline_colour(palette: np.ndarray) -> tuple[int, int, int]:
    return tuple(int(v) for v in palette[np.argmin(luma(palette[None])[0])])


# ---------------------------------------------------------------- landmarks
def _largest_blob(mask: np.ndarray) -> np.ndarray:
    seen = np.zeros_like(mask)
    best: list = []
    h, w = mask.shape
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        blob, stack = [], [(y0, x0)]
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            blob.append((y, x))
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if len(blob) > len(best):
            best = blob
    out = np.zeros_like(mask)
    for y, x in best:
        out[y, x] = True
    return out


def landmarks(arr: np.ndarray, spec: dict | None = None) -> dict:
    """Where things are on a drawn pose: feet, top, centre, facing, mouth, eye.
    Colour rules come from the recipe's `landmarks` block (defaults fit pale teeth and
    light eyes); a character without them still gets a head point from the silhouette."""
    spec = spec or {}
    op = arr[..., 3] > 127
    b = pf.bbox(arr)
    if b is None:
        return {}
    x0, y0, x1, y1 = b
    rgb = arr[..., :3].astype(np.int32)
    r, g, bl = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    teeth = op & (r > 195) & (g > 150) & (r - bl > 25) & (g - bl > 5)
    eye = op & (r > 165) & (bl > 155) & (g > 115) & (bl - g > 18) & (r - g > 20)
    lm = {"bbox": [x0, y0, x1, y1], "ground": y1, "top": y0, "cx": (x0 + x1) / 2,
          "footX": pf.foot_x(arr), "height": y1 - y0 + 1}
    if teeth.sum() >= 4:
        # the mouth is the biggest cluster of teeth pixels (pale claw tips elsewhere don't count)
        grown = teeth.copy()
        for _ in range(2):
            g = grown.copy()
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                g |= _shift(grown, dy, dx)
            grown = g
        teeth = teeth & _largest_blob(grown)
        ys, xs = np.nonzero(teeth)
        lm["mouth"] = [float(xs.mean()), float(ys.mean())]
        lm["mouthFront"] = [float(xs.min()), float(xs.max())]
        # the character's own tooth colour (its most common tooth pixel), so effect fangs match it
        tc, cnt = np.unique(arr[ys, xs, :3].reshape(-1, 3), axis=0, return_counts=True)
        lm["toothColor"] = [int(v) for v in tc[cnt.argmax()]]
    if eye.sum() >= 6:
        e = _largest_blob(eye)
        ys, xs = np.nonzero(e)
        lm["eye"] = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
    facing = spec.get("facing")
    if facing is None:
        ref = lm.get("mouth", [None])[0]
        if ref is None and "eye" in lm:
            ref = (lm["eye"][0] + lm["eye"][2]) / 2
        facing = -1 if (ref is not None and ref < lm["cx"]) else 1
    lm["facing"] = int(facing)
    if "mouth" not in lm:  # head point from the silhouette: front edge, upper third
        hy = int(y0 + 0.3 * (y1 - y0))
        xs = np.nonzero(op[hy])[0]
        fx = xs.min() if lm["facing"] < 0 else xs.max()
        lm["mouth"] = [float(fx), float(hy)]
        lm["mouthFront"] = [float(fx), float(fx)]
    # the front-most body point (claws, fists), for claw and punch effects
    cols = np.nonzero(op[y0:int(y1 - 0.15 * (y1 - y0))].any(0))[0]
    fx = cols.min() if lm["facing"] < 0 else cols.max()
    rows = np.nonzero(op[:, fx])[0]
    lm["front"] = [float(fx), float(rows.mean())]
    return lm


# ---------------------------------------------------------------- re-posing a key
def warp(arr: np.ndarray, ground: int, cx: float, facing: int, sy: float = 1.0, sx: float = 1.0,
         lean: float = 0.0, chest: float = 0.0, dx: float = 0.0, dy: float = 0.0, lock: int = 5,
         head_dy: float = 0.0) -> np.ndarray:
    """Re-pose one drawing: squash/stretch anchored at the feet (the bottom `lock` rows never
    move), a lean that grows toward the top (in the facing direction), a chest swell around
    mid-height, a whole-body offset, and a head bob. Nearest-neighbour inverse mapping: every
    output pixel is one source pixel, so no new colours and no soft edges."""
    h, w = arr.shape[:2]
    b = pf.bbox(arr)
    if b is None:
        return arr.copy()
    top = b[1]
    tall = max(1.0, ground - top)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # destination height above the ground after the offset
    hd = ground - (yy - dy)
    # vertical: feet rows locked, the rest scaled by sy, plus a head bob that fades to 0 at mid-body
    hs = np.where(hd <= lock, hd, lock + (hd - lock) / sy)
    t = np.clip((hs - lock) / max(1.0, tall - lock), 0, 1)
    hs = hs - head_dy * np.clip((t - 0.45) / 0.55, 0, 1) ** 1.2
    sy_src = ground - hs
    # horizontal: lean grows with height (eased), chest swell is a bump around 55% height
    t2 = np.clip((hs - lock) / max(1.0, tall - lock), 0, 1)
    shift = facing * lean * t2 ** 1.6
    bump = chest * np.exp(-((t2 - 0.55) / 0.22) ** 2)
    sxx = sx * (1 + bump)
    sx_src = cx + (xx - dx * facing - cx - shift) / sxx
    sy_i = np.rint(sy_src).astype(int)
    sx_i = np.rint(sx_src).astype(int)
    ok = (sy_i >= 0) & (sy_i < h) & (sx_i >= 0) & (sx_i < w) & (hd >= -0.5)
    out = np.zeros_like(arr)
    out[ok] = arr[sy_i[ok], sx_i[ok]]
    return out


def reoutline(arr: np.ndarray, outline: tuple[int, int, int], max_luma: float = 60) -> np.ndarray:
    """Close outline gaps a resample opened: a silhouette pixel brighter than the outline
    takes the outline colour (the owner's sprites are fully outlined)."""
    out = arr.copy()
    op = out[..., 3] > 127
    e = edge_pixels(op) & (luma(out[..., :3]) > max_luma)
    out[e, :3] = outline
    return out


def drop_specks(arr: np.ndarray) -> np.ndarray:
    """Lone opaque pixels with no opaque 4-neighbour (resample crumbs)."""
    out = arr.copy()
    op = out[..., 3] > 127
    n = sum(_shift(op, dy, dx).astype(int) for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    out[op & (n == 0), 3] = 0
    return out


def blink(arr: np.ndarray, lm: dict, amount: float, outline: tuple[int, int, int]) -> np.ndarray:
    """Close the eye by `amount` (0..1): skin colour from just above the eye slides down over
    it, with an outline-colour lid edge. The skin colour is the character's own."""
    if "eye" not in lm or amount <= 0:
        return arr
    x0, y0, x1, y1 = lm["eye"]
    out = arr.copy()
    op = out[..., 3] > 127
    # skin: the most common non-outline colour in the band just above the eye
    band = out[max(0, y0 - 4):y0, x0:x1 + 1]
    m = (band[..., 3] > 127) & (luma(band[..., :3]) > 60)
    if not m.any():
        return arr
    cols, n = np.unique(band[m][:, :3], axis=0, return_counts=True)
    skin = tuple(int(v) for v in cols[n.argmax()])
    # the eye shape: its light blob with the pupil filled in (row spans between blob pixels)
    lav = op & (out[..., 0] > 165) & (out[..., 2] > 155) & (out[..., 1] > 115)
    eye = np.zeros_like(op)
    for y in range(y0, y1 + 1):
        xs = np.nonzero(lav[y, x0:x1 + 1])[0]
        if len(xs):
            eye[y, x0 + xs.min():x0 + xs.max() + 1] = True
    lid = y0 + int(round(min(1.0, amount) * 0.92 * (y1 - y0 + 1)))
    for y in range(y0, min(lid, y1 + 1)):
        out[y][eye[y]] = (*skin, 255)
    if lid <= y1:
        row = eye[lid]
        out[lid][row] = (*outline, 255)
        if lid - 1 >= y0:  # a shade line just above the lid edge
            # the character's own colour nearest a darker skin, so no new colour enters the palette
            want = np.array([v * 0.8 for v in skin])
            own = np.unique(out[op][:, :3], axis=0).astype(float)
            shade = tuple(int(v) for v in own[np.argmin(((own - want) ** 2).sum(1))])
            out[lid - 1][eye[lid - 1]] = (*shade, 255)
    return out


def flash(arr: np.ndarray, colour=(255, 250, 255), keep_outline: bool = True) -> np.ndarray:
    out = arr.copy()
    op = out[..., 3] > 127
    m = op & (luma(out[..., :3]) > 45) if keep_outline else op
    out[m, :3] = colour
    return out


# ---------------------------------------------------------------- effect library
class Layer:
    """An RGBA effect layer at sprite resolution; strokes are built from stamped discs in
    nested colour bands (outline outside, core inside), so every stroke is outlined pixel art."""

    def __init__(self, h: int, w: int, pal: list[tuple]):
        self.a = np.zeros((h, w, 4), np.uint8)
        self.pal = pal
        self.h, self.w = h, w
        yy, xx = np.mgrid[-8:9, -8:9]
        self._d2 = yy ** 2 + xx ** 2

    def disc(self, x: float, y: float, r: float, colour) -> None:
        if r < 0.45:
            return
        ri = int(math.ceil(r))
        xi, yi = int(round(x)), int(round(y))
        for dy in range(-ri, ri + 1):
            for dx in range(-ri, ri + 1):
                if dx * dx + dy * dy <= r * r + 0.25:
                    px, py = xi + dx, yi + dy
                    if 0 <= px < self.w and 0 <= py < self.h:
                        self.a[py, px, :3] = colour
                        self.a[py, px, 3] = 255

    def stroke(self, pts: list[tuple[float, float]], radii: list[float], bands: int = 5,
               offsets=(1.0, 0.0, -1.0, -2.0, -3.0)) -> None:
        """Outlined, tapered stroke. bands picks how far toward the core colour it goes."""
        levels = list(zip(self.pal[:bands], offsets[:bands]))
        for colour, off in levels:
            for (x, y), r in zip(pts, radii):
                self.disc(x, y, r + off, colour)

    def dot(self, x: float, y: float, colour) -> None:
        xi, yi = int(round(x)), int(round(y))
        if 0 <= xi < self.w and 0 <= yi < self.h:
            self.a[yi, xi, :3] = colour
            self.a[yi, xi, 3] = 255

    def polygon(self, pts: list[tuple[float, float]], colour) -> None:
        img = Image.new("L", (self.w, self.h), 0)
        ImageDraw.Draw(img).polygon([(round(x), round(y)) for x, y in pts], fill=255)
        m = np.array(img) > 0
        self.a[m, :3] = colour
        self.a[m, 3] = 255


def _sample(n: int, f) -> list:
    return [f(i / max(1, n - 1)) for i in range(n)]


def fx_aura(L: Layer, body: np.ndarray, lm: dict, phase: int, strength: float = 1.0) -> None:
    """Cursed energy around the body (drawn behind it): a dark rim that hugs the silhouette,
    thickest at the top, with flame tongues licking up off the upper edge. `phase` flickers it,
    `strength` sizes it (0.5 a glow, 1 a flare, 1.5 a blaze)."""
    op = body[..., 3] > 127
    x0, y0, x1, y1 = lm["bbox"]
    tall = max(1, y1 - y0)
    # rim: grow the silhouette 1..3 px, more toward the top
    grown = op.copy()
    rim_w = max(1, int(round(1 + 1.4 * strength)))
    for _ in range(rim_w):
        g = grown.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            g |= _shift(grown, dy, dx)
        grown = g
    yy = np.arange(op.shape[0])[:, None]
    upper = yy < y0 + (0.55 + 0.2 * strength) * tall
    rim = grown & ~op & upper
    inner = rim.copy()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        inner &= (_shift(rim, dy, dx) | _shift(op, dy, dx))
    L.a[rim, :3] = L.pal[0]
    L.a[rim, 3] = 255
    L.a[inner, :3] = L.pal[2] if strength >= 1 else L.pal[1]
    L.a[inner, 3] = 255
    # round puffs of cursed energy that leave the top of the body and rise (no spikes: spikes
    # read as horns or spines the character does not have)
    e = edge_pixels(op)
    ys, xs = np.nonzero(e & (yy < y0 + 0.4 * tall))
    if not len(ys):
        return
    n = int(2 + 2 * strength)
    order = np.argsort(xs)
    picks = order[np.linspace(0, len(order) - 1, n + 2).astype(int)][1:-1]
    for k, i in enumerate(picks):
        x, y = float(xs[i]), float(ys[i])
        life = ((k * 2 + phase) % 3) / 2  # 0 just left the body .. 1 nearly gone
        r = (1.6 + 1.0 * strength) * (1 - 0.55 * life)
        cy = y - 2 - r - (3 + 5 * strength) * life
        cx = x + (1 if k % 2 else -1) * life * 1.5
        L.stroke([(cx, cy)], [r], bands=4 if life < 0.6 else 3, offsets=(1.0, 0.0, -1.0, -1.8))


def fx_bite(L: Layer, lm: dict, phase: int, size: float) -> None:
    """The character's own chomp, drawn around its mouth: cursed-energy jaws open above and
    below the teeth, snap shut, and a puff of dark energy bursts off the shut jaws, then fades.
    phase 0 open, 1 closing, 2 shut + puff, 3 puff fading, 4 last specks."""
    f = lm["facing"]
    mxc, my = lm["mouth"]
    front = lm["mouthFront"][0] if f < 0 else lm["mouthFront"][1]
    back = lm["mouthFront"][1] if f < 0 else lm["mouthFront"][0]
    R = size
    x_back = back - f * 2
    x_tip = front + f * 0.55 * R
    tip = {0: 0.55, 1: 0.3, 2: 0.06}.get(phase)
    if tip is not None:
        for side in (-1, 1):  # upper jaw over the teeth, lower jaw under them
            pts = _sample(32, lambda t: (x_back + (x_tip - x_back) * t,
                                         my + side * (3 + R * tip * math.sin(math.pi * (0.15 + 0.85 * t)))))
            rad = _sample(32, lambda t: 1.4 + 1.3 * math.sin(math.pi * (0.2 + 0.8 * t)))
            L.stroke(pts, rad, bands=5, offsets=(1.0, 0.0, -0.9, -1.6, -2.3))
            if phase < 2:  # fangs on the jaw's front half, pointing at the bite line
                for t in (0.55, 0.75, 0.92):
                    x, y = pts[int(t * 31)]
                    y -= side * 1.5
                    L.polygon([(x - 3.0, y - side * 0.5), (x + 3.0, y - side * 0.5), (x, y - side * 7.0)], L.pal[0])
                    L.polygon([(x - 1.8, y), (x + 1.8, y), (x, y - side * 5.5)], L.pal[5])
    if phase in (2, 3):  # dark energy puffing off the shut jaws (round, rising, no star)
        for k in range(4):
            a = -math.pi / 2 + (k - 1.5) * 0.7
            d = R * (0.12 + 0.18 * (phase - 2) + 0.05 * k)
            x = x_tip - f * 0.15 * R + f * d * abs(math.cos(a)) * 0.8
            y = my + d * math.sin(a) - (phase - 2) * 3
            r = (2.8 - 0.4 * k) * (1.0 if phase == 2 else 0.6)
            L.stroke([(x, y)], [max(0.9, r)], bands=4 if phase == 2 else 3, offsets=(1.0, 0.0, -1.0, -1.8))
    elif phase == 4:
        for k in range(3):
            L.dot(x_tip + f * k * 2, my - 4 - 3 * k, L.pal[2])


def fx_claw(L: Layer, lm: dict, phase: int, size: float, count: int = 3) -> None:
    """Claw sweep: `count` parallel arcs sweeping down through the front of the body.
    phase 0 leading edge, 1 full arcs, 2 thinning, 3 breaking up."""
    f = lm["facing"]
    fx_, fy_ = lm["front"]
    R = size
    cx = fx_ + f * R * 0.25
    cy = fy_ - R * 0.1
    a0, a1 = -2.2, 0.9  # sweep from up-back to down-front (radians, facing right)
    reach = {0: 0.45, 1: 1.0, 2: 1.0, 3: 1.0}[min(phase, 3)]
    start = {0: 0.0, 1: 0.0, 2: 0.35, 3: 0.65}[min(phase, 3)]
    thick = {0: 2.2, 1: 2.6, 2: 1.8, 3: 1.1}[min(phase, 3)]
    for k in range(count):
        rk = R * (0.78 + 0.16 * k)
        ts = np.linspace(start, reach, 16)
        pts = [(cx + f * rk * math.cos(a0 + (a1 - a0) * t) * 0.9, cy + rk * math.sin(a0 + (a1 - a0) * t))
               for t in ts]
        rad = [thick * (0.3 + 0.7 * math.sin(math.pi * min(1, max(0, (t - start) / max(1e-3, reach - start)))))
               for t in ts]
        L.stroke(pts, rad, bands=5 if phase <= 1 else 4)


def fx_streaks(L: Layer, body: np.ndarray, lm: dict, phase: int, length: float = 18) -> None:
    """Speed streaks trailing behind a lunge (opposite the facing side)."""
    op = body[..., 3] > 127
    x0, y0, x1, y1 = lm["bbox"]
    f = lm["facing"]
    rows = np.linspace(y0 + 0.2 * (y1 - y0), y0 + 0.8 * (y1 - y0), 6).astype(int)
    k = max(0.25, 1.0 - 0.35 * phase)
    for i, y in enumerate(rows):
        xs = np.nonzero(op[y])[0]
        if not len(xs):
            continue
        back = xs.max() if f < 0 else xs.min()
        ln = length * k * (0.55 + 0.45 * ((i * 5) % 3) / 2)
        x_start = back - f * 3
        for j in range(int(ln)):
            x = x_start - f * j
            c = L.pal[4] if j < ln * 0.5 else L.pal[3]
            L.dot(x, y, c)


def fx_dust(L: Layer, lm: dict, phase: int, side: int = -1) -> None:
    """Small dust puffs at the feet; side -1 = behind the facing direction."""
    f = lm["facing"]
    x0, y0, x1, y1 = lm["bbox"]
    gx = lm.get("footX") or (x0 + x1) / 2
    base_x = gx + side * f * (x1 - x0) * 0.42
    gy = lm["ground"]
    grow = 1 + 0.7 * phase
    for i, (ox, r) in enumerate(((-4, 2.2), (0, 3.0), (5, 2.0))):
        x = base_x + ox * grow * 0.8
        y = gy - r * grow * 0.7 - phase * 0.8
        rr = r * (1.0 if phase < 2 else 0.8)
        L.disc(x, y, rr + 1, DUST[0])
        L.disc(x, y, rr, DUST[2] if phase < 2 else DUST[1])
        L.disc(x - 0.7, y - 0.7, rr - 1.2, DUST[3] if phase < 2 else DUST[2])


def fx_wisps(L: Layer, lm: dict, phase: int) -> None:
    """Cursed energy knocked out of the body by a hit: round droplets that start on the body
    and burst outward, away from it, shrinking as they go (they leave the body; nothing comes in)."""
    f = lm["facing"]
    x0, y0, x1, y1 = lm["bbox"]
    tall = y1 - y0
    cx, cy = (x0 + x1) / 2, y0 + 0.45 * tall
    back = -f
    dirs = [(back * 0.9, -0.45), (back * 0.35, -0.95), (back * 1.0, 0.1), (-back * 0.3, -1.0)]
    for k, (vx, vy) in enumerate(dirs):
        n = math.hypot(vx, vy)
        vx, vy = vx / n, vy / n
        reach = 0.36 * tall + (4 + 2 * (k % 3)) * phase
        x, y = cx + vx * reach, cy + vy * reach - phase * 1.0
        r = max(1.0, 3.4 - 0.6 * phase - 0.2 * k)
        L.stroke([(x, y)], [r], bands=4 if phase < 2 else 3, offsets=(1.0, 0.0, -1.0, -1.8))
        if phase < 2:  # a small trailing drop back toward the body shows which way it is going
            L.stroke([(x - vx * (r + 2.5), y - vy * (r + 2.5))], [max(0.6, r * 0.45)], bands=3,
                     offsets=(1.0, 0.0, -0.6))


# ---------------------------------------------------------------- effect layer, drawn as sprite art
# The effects above are stroke-built. The ones below are drawn the way a pixel artist paints a
# sprite effect: a solid shape on the character's pixel grid, shaded by how deep each pixel sits
# inside it (outline, shadow band, mid, light, hot core), lit from the same upper-front side as
# the character, cleaned of stray pixels, in a ramp taken from the character's own palette.
# Every shape is placed from points measured on that frame's drawing (mouth, front claw, body
# centre, silhouette edge), so the effect follows the pose without anyone matching it by hand.

def fx_ramp(palette: np.ndarray | None, outline, base: str = "cursed", reuse: float = 26.0) -> list[tuple]:
    """Six tones, dark to hot: the character's own outline, then the effect colours, each swapped
    for the character's nearest own colour when one is close (so the effect shares its palette)."""
    target = FX_PALETTES[base]
    ramp = [tuple(int(v) for v in outline)]
    own = None if palette is None or not len(palette) else np.asarray(palette, float)
    for t in target[1:]:
        if own is not None:
            d = np.sqrt(((own - np.array(t, float)) ** 2).sum(1))  # plain RGB, so hue counts
            i = int(d.argmin())
            if d[i] <= reuse:
                ramp.append(tuple(int(v) for v in own[i]))
                continue
        ramp.append(tuple(int(v) for v in t))
    return ramp


def _grow(m: np.ndarray, n: int = 1) -> np.ndarray:
    for _ in range(n):
        g = m.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            g |= _shift(m, dy, dx)
        m = g
    return m


def _depth(m: np.ndarray) -> np.ndarray:
    """How many pixels in from the shape's edge each pixel sits (1 = on the edge)."""
    d = np.zeros(m.shape, np.int16)
    cur, k = m.copy(), 0
    while cur.any():
        k += 1
        d[cur] = k
        e = cur.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            e &= _shift(cur, dy, dx)
        cur = e
    return d


def _reach(src: np.ndarray, limit: int) -> np.ndarray:
    """Pixel steps from `src` (0 on it), up to `limit`."""
    d = np.full(src.shape, limit + 1, np.int16)
    d[src] = 0
    cur = src.copy()
    for k in range(1, limit + 1):
        g = _grow(cur)
        d[g & ~cur] = k
        cur = g
    return d


def _clean(m: np.ndarray) -> np.ndarray:
    """Pixel-art tidy of a shape: no lone pixels, no one-pixel spurs, no pin holes."""
    n = sum(_shift(m, dy, dx).astype(int) for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    m = m & (n >= 2)
    n = sum(_shift(m, dy, dx).astype(int) for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    return m | (~m & (n >= 3))


def _disc_m(h: int, w: int, x: float, y: float, r: float) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    return (xx - x) ** 2 + (yy - y) ** 2 <= r * r + 0.3


def _poly_m(h: int, w: int, pts) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).polygon([(round(x), round(y)) for x, y in pts], fill=255)
    return np.array(img) > 0


def _drop_m(h: int, w: int, x: float, y: float, r: float, tx: float, ty: float) -> np.ndarray:
    """Teardrop: a round end of radius r at (x, y), tapering to a point at (tx, ty)."""
    m = _disc_m(h, w, x, y, r)
    vx, vy = tx - x, ty - y
    dist = math.hypot(vx, vy)
    if dist <= r + 0.5:
        return m
    a = math.atan2(vy, vx)
    off = math.acos(min(1.0, r / dist))
    p1 = (x + r * math.cos(a + off), y + r * math.sin(a + off))
    p2 = (x + r * math.cos(a - off), y + r * math.sin(a - off))
    return m | _poly_m(h, w, [p1, (tx, ty), p2])


def _arc_m(h: int, w: int, pts, radii) -> np.ndarray:
    m = np.zeros((h, w), bool)
    for (x, y), r in zip(pts, radii):
        if r >= 0.5:
            m |= _disc_m(h, w, x, y, r)
    return m


def paint_shape(L: Layer, m: np.ndarray, facing: int, hot: bool = True, solid: np.ndarray | None = None,
                glow_from: np.ndarray | None = None, edge_tone: int = 0) -> None:
    """Shade a shape onto the layer like a sprite: outline at the edge, a shadow band, mid, a
    light band, a hot core deep inside; light comes from the upper front, like the character.
    `solid` counts as inside when finding edges (an aura pressed against the body has no outline
    there). `glow_from` shades by nearness to that mask instead (glow brightest next to it)."""
    m = _clean(m)
    if not m.any():
        return
    inside = m | (solid if solid is not None else False)
    d = _depth(inside)
    tone = np.zeros(m.shape, np.int8)
    if glow_from is not None:
        near = _reach(glow_from, 8)
        tone[m] = np.select([near[m] <= 1, near[m] <= 3, near[m] <= 5], [4, 3, 2], 1)
    else:
        dd = d[m]
        tone[m] = np.select([dd == 1, dd == 2, dd <= 4], [0, 1, 2], 3)
        # light: pixels a step or two in from the upper-front edge catch it
        lit = m & (d >= 2) & ~(_shift(inside, 1, -facing) & _shift(inside, 2, -2 * facing))
        tone[lit] = np.minimum(tone[lit] + 1, 4)
        if hot and d[m].max() >= 4:
            tone[m & (d >= d[m].max() - 1)] = 5
    tone[m & (d == 1)] = edge_tone  # the shape's own outline (0 = the character's outline colour)
    # one smoothing pass: a lone tone pixel takes the tone most of its neighbours have
    for y, x in zip(*np.nonzero(m & (d > 1))):
        nb = [tone[y + dy, x + dx] for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= y + dy < m.shape[0] and 0 <= x + dx < m.shape[1] and m[y + dy, x + dx]]
        if nb and tone[y, x] not in nb:
            vals, cnt = np.unique(nb, return_counts=True)
            if cnt.max() >= 3:
                tone[y, x] = vals[cnt.argmax()]
    for k in range(6):
        sel = m & (tone == k)
        L.a[sel, :3] = L.pal[k]
        L.a[sel, 3] = 255


def _open(m: np.ndarray, n: int = 1) -> np.ndarray:
    """Remove every part of a shape thinner than 2n+1 pixels (no thin spikes or hairs)."""
    e = m.copy()
    for _ in range(n):
        k = e.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            k &= _shift(e, dy, dx)
        e = k
    return _grow(e, n) & m


def fx_flame(L: Layer, body: np.ndarray, lm: dict, phase: int, strength: float = 1.0) -> None:
    """Cursed energy flaring off the body (behind it): a thick mantle hugging the upper body with
    broad, round-topped flames rising off it, swept back. No part
    is thinner than 3 px, so it never reads as spikes or hair. Bright against the body, deep at
    its outer edge, edged in the effect's darkest purple rather than the black outline.
    phase steps the flicker."""
    h, w = body.shape[:2]
    op = body[..., 3] > 127
    x0, y0, x1, y1 = lm["bbox"]
    tall = max(1, y1 - y0)
    f = lm["facing"]
    s = strength
    yy = np.arange(h)[:, None]
    m = _grow(op, max(3, int(round(2.5 + 1.5 * s)))) & (yy < y0 + (0.55 + 0.2 * s) * tall)
    cols = [x for x in range(x0, x1 + 1) if op[:, x].any()]
    tops = {x: int(np.nonzero(op[:, x])[0].min()) for x in cols}
    n = int(round(4 + 2 * s))
    picks = [cols[int(i)] for i in np.linspace(0, len(cols) - 1, n + 2)[1:-1]]
    for k, x in enumerate(picks):
        y = tops[x]
        cyc = (k * 2 + phase) % 3
        hk = (0.05 + 0.04 * cyc + 0.02 * (k % 2)) * tall * s + 3
        rb = 4.0 + 1.5 * s
        rt = max(2.0, 0.5 * rb)
        pts, rad = [], []
        for t in np.linspace(0, 1, 14):
            sway = -f * 0.45 * hk * t ** 1.4 + (1.0 * math.sin(phase * 2.1 + k + 3 * t) if t > 0.5 else 0)
            pts.append((x + sway, y + 1 - hk * t))
            rad.append(rb + (rt - rb) * t ** 0.8)
        m |= _arc_m(h, w, pts, rad)
    m = _open(m) & ~op
    m = _clean(m)
    if not m.any():
        return
    near = _reach(op, 12)
    dm = _depth(m | op)
    dm_own = _depth(m)
    tone = np.zeros(m.shape, np.int8)
    tone[m] = np.select([near[m] <= 1, near[m] <= 3, dm_own[m] >= 4, dm_own[m] >= 2], [4, 3, 3, 2], 1)
    hot = m & (near <= 1) & (np.arange(h)[:, None] < y0 + 0.25 * tall)
    tone[hot] = 5
    tone[m & (dm == 1)] = 1
    for k in range(6):
        sel = m & (tone == k)
        L.a[sel, :3] = L.pal[k]
        L.a[sel, 3] = 255


def fx_smear(L: Layer, body: np.ndarray, lm: dict, phase: int, length: float = 18) -> None:
    """Motion smear trailing a lunge: chunky tapered bars off the back of the body, drawn in the
    body's own colours fading into the effect's shadow tones. phase 0 full, 1 shorter, 2 last."""
    op = body[..., 3] > 127
    x0, y0, x1, y1 = lm["bbox"]
    f = lm["facing"]
    h, w = op.shape
    k = {0: 1.0, 1: 0.6, 2: 0.3}.get(phase, 0.2)
    rows = np.arange(int(y0 + 0.2 * (y1 - y0)), int(y0 + 0.75 * (y1 - y0)), 5)
    for i, y in enumerate(rows):
        xs = np.nonzero(op[y])[0]
        if not len(xs) or i % 3 == 2:
            continue
        back = xs.max() if f < 0 else xs.min()
        ln = length * k * (0.6 + 0.4 * ((i * 7) % 5) / 4)
        if ln < 3:
            continue
        x_start = back + (1 if f < 0 else -1)
        x_end = x_start - f * ln
        own = body[y, back + f * 3, :3] if 0 <= back + f * 3 < w else L.pal[3]
        pts = [(x_start + (x_end - x_start) * t, y + 0.5) for t in np.linspace(0, 1, 10)]
        rad = [1.3 * (1 - t) + 0.6 for t in np.linspace(0, 1, 10)]
        bar = _arc_m(h, w, pts, rad) & ~op
        reach = np.abs(np.arange(w)[None, :] - x_start)
        near = bar & (reach < ln * 0.45)
        L.a[bar, :3] = L.pal[2]
        L.a[bar, 3] = 255


def fx_jaws(L: Layer, lm: dict, phase: int, size: float, burst: bool = True, back: Layer | None = None) -> None:
    """The character's own bite, flared with cursed energy around its real mouth: an arched
    upper jaw over the snout and a lower jaw under it, reaching a little past the snout, each a
    dark band carrying bone-white fangs pointing at the other jaw. They open, close, clamp with
    the fangs interlocking (the bands never join into a ring), then crumble into a few drops
    just ahead of the snout and are gone. Nothing leaves the mouth: no orb, no beam.
    phase 0 open, 1 closing, 2 clamp, 3 crumble, 4 gone. (`back` is unused; kept so a
    recipe can move part of an effect behind the body later.)"""
    h, w = L.h, L.w
    f = lm["facing"]
    mx, my = lm["mouth"]
    front = lm["mouthFront"][0] if f < 0 else lm["mouthFront"][1]
    R = size
    half = 0.52 * R
    cx = front + f * 0.40 * R
    hx, hy = cx, my
    ln = half / 0.75
    gap = {0: 0.55, 1: 0.34, 2: 0.3}.get(phase)
    # fangs in the character's own tooth colour (from its drawing) so they read as its bite
    tooth = np.array(lm.get("toothColor", L.pal[5]), dtype=L.a.dtype)
    if gap is not None:
        band = np.zeros((h, w), bool)
        fangs = np.zeros((h, w), bool)
        rows = []
        for side, k_side in ((-1, 1.0), (1, 0.85)):
            yj = my + side * gap * R * k_side
            n = 22
            us = np.linspace(0, 1, n)
            pts = [(cx - half + 2 * half * u, yj + side * 0.12 * R * math.sin(math.pi * u)) for u in us]
            rad = [(0.07 * R + 1.4) * (0.55 + 0.45 * math.sin(math.pi * u)) for u in us]
            band |= _arc_m(h, w, pts, rad)
            # clamped: the two rows sit half a fang apart, so they interlock
            if phase == 2:
                # shut: even, staggered fangs that each just reach the bite line, so the closed
                # jaw reads as one neat zigzag of teeth instead of a cluster of crossing spikes
                fang_us = ()                         # drawn below as one meshed row
                rows.append(pts)
            else:
                fang_us = ((0.25, 0.85), (0.55, 1.0), (0.85, 0.7)) if side < 0 else ((0.4, 0.85), (0.7, 0.8))
            for u, k in fang_us:
                i = int(round(u * (n - 1)))
                x, y = pts[i]
                base = y - side * (rad[i] - 1)
                fl = (0.32 * R + 1) * k * k_side
                if phase == 2:
                    fl = abs(base - my) + 1          # tip lands just past the bite line
                fw = 0.10 * R + 0.6
                fangs |= _poly_m(h, w, [(x - fw, base), (x + fw, base), (x, base - side * fl)])
        if phase == 2 and len(rows) == 2:
            # shut: the space between the bands fills with one row of interlocked teeth, light
            # with a dark zigzag where the upper and lower fangs mesh
            up, lo = rows
            fangs = _poly_m(h, w, list(up) + list(lo[::-1])) & ~band
            zz = np.zeros((h, w), bool)
            nz = 3
            x0, x1 = up[0][0], up[-1][0]
            yt = max(y for _, y in up[len(up) // 3: 2 * len(up) // 3])
            yb = min(y for _, y in lo[len(lo) // 3: 2 * len(lo) // 3])
            prev = None
            for i in range(nz + 1):
                x = x0 + (x1 - x0) * (0.08 + 0.84 * i / nz)
                y = yt + (yb - yt) * (0.85 if i % 2 else 0.15)
                if prev is not None:
                    seg = [(prev[0] + (x - prev[0]) * t, prev[1] + (y - prev[1]) * t) for t in np.linspace(0, 1, 10)]
                    zz |= _arc_m(h, w, seg, [0.5] * len(seg))
                prev = (x, y)
            band &= ~fangs
            paint_shape(L, band, f)
            cf = _clean(fangs)
            L.a[cf, :3] = tooth
            L.a[(zz & cf) | (edge_pixels(cf) & ~_grow(band, 0)), :3] = L.pal[0]
            L.a[cf, 3] = 255
            return
        band &= ~fangs
        paint_shape(L, band, f)
        cf = _clean(fangs)
        e = edge_pixels(cf)
        L.a[cf & ~e, :3] = tooth
        L.a[e, :3] = L.pal[0]
        L.a[cf, 3] = 255
    elif burst and phase == 3:
        # after the snap: two or three small sparks right where the jaws met, so the bite ends on
        # the spot it landed (no loose dots drifting off ahead of the snout)
        m = np.zeros((h, w), bool)
        core = np.zeros((h, w), bool)
        for dx, dy, k in ((0.0, 0.0, 1.0), (0.32, -0.26, 0.65), (0.24, 0.28, 0.55)):
            x = cx + f * dx * R
            y = my + dy * R
            arm = max(2.5, 0.22 * R * k)
            m |= _poly_m(h, w, [(x - arm, y), (x, y - arm * 0.45), (x + arm, y), (x, y + arm * 0.45)])
            m |= _poly_m(h, w, [(x, y - arm), (x + arm * 0.45, y), (x, y + arm), (x - arm * 0.45, y)])
            core |= _disc_m(h, w, x, y, max(0.8, 0.04 * R * k))
        m = _clean(m)
        e = edge_pixels(m)
        L.a[m, :3] = L.pal[3]
        L.a[core & m, :3] = L.pal[5]
        L.a[e, :3] = L.pal[0]
        L.a[m, 3] = 255


def fx_burst(L: Layer, x: float, y: float, phase: int, r: float, facing: int = -1) -> None:
    """Impact burst on the sprite grid: a jagged star with a hot core (phase 0), a ring breaking
    into chunks (1), chunks thrown out as drops (2), a last few specks (3)."""
    h, w = L.h, L.w
    if phase == 0:
        pts = []
        n = 8
        for i in range(2 * n):
            a = math.pi * i / n + 0.2
            rr = r * (1.0 if i % 2 == 0 else 0.42) * (0.85 + 0.3 * ((i * 5) % 3) / 2 if i % 2 == 0 else 1)
            pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
        paint_shape(L, _poly_m(h, w, pts) | _disc_m(h, w, x, y, 0.38 * r), facing)
    elif phase == 1:
        ring = _disc_m(h, w, x, y, 1.05 * r) & ~_disc_m(h, w, x, y, 0.62 * r)
        yy, xx = np.mgrid[0:h, 0:w]
        ang = (np.degrees(np.arctan2(yy - y, xx - x)) + 360) % 360
        ring &= (ang % 60) < 38
        paint_shape(L, ring | _disc_m(h, w, x, y, 0.28 * r), facing, hot=False)
    elif phase == 2:
        m = np.zeros((h, w), bool)
        for i in range(6):
            a = math.radians(i * 60 + 22)
            d = 1.25 * r
            cx, cy = x + d * math.cos(a), y + d * math.sin(a) - 1
            m |= _drop_m(h, w, cx, cy, 0.17 * r + 0.8, cx - 0.32 * r * math.cos(a), cy - 0.32 * r * math.sin(a))
        paint_shape(L, m, facing, hot=False)
    elif phase == 3:
        for i in range(4):
            a = math.radians(i * 90 + 40)
            d = 1.55 * r
            cx, cy = x + d * math.cos(a), y + d * math.sin(a) - 2
            sel = _disc_m(h, w, cx, cy, 1.1)
            L.a[sel, :3] = L.pal[2]
            L.a[sel, 3] = 255


def fx_splash(L: Layer, lm: dict, phase: int, size: float = 1.0) -> None:
    """A hit knocks cursed energy out of the body: drops burst out of it, away from the side
    that was struck, and fall apart (they leave the body; nothing flies in)."""
    h, w = L.h, L.w
    f = lm["facing"]
    x0, y0, x1, y1 = lm["bbox"]
    tall = y1 - y0
    cx, cy = (x0 + x1) / 2, y0 + 0.42 * tall
    back = -f
    m = np.zeros((h, w), bool)
    dirs = [(back * 0.95, -0.35), (back * 0.45, -0.95), (back * 1.0, 0.2), (-back * 0.25, -1.0), (back * 0.7, -0.7)]
    for k, (vx, vy) in enumerate(dirs):
        n = math.hypot(vx, vy)
        vx, vy = vx / n, vy / n
        reach = (0.3 + 0.06 * (k % 2)) * tall + (5 + 2 * (k % 3)) * phase
        r = max(1.2, (3.6 - 0.7 * phase - 0.25 * k) * size)
        px, py = cx + vx * reach, cy + vy * reach + phase * phase * 0.6
        tail = r * (2.4 - 0.5 * phase)
        m |= _drop_m(h, w, px, py, r, px - vx * tail, py - vy * tail)
    paint_shape(L, m, f, hot=phase == 0)


# ---------------------------------------------------------------- uncovered-body check
# Owner correction, Dec 11: Finger Bearer "gotta keep a shirt/rope, its a fully nude looking
# cursed spirit, even with no genetalia i feel like roblox would flag it". A body drawn in one
# skin-like material from the head down through the hips reads as nude, clothes or not. This
# check flags that so the character is redrawn in a show outfit (or a robe/rope cloth for a
# creature with none) before anyone animates it. Calibrated on the ACL cast: the nude-looking
# Grade 4 Curse flags; clothed heroes, the shirtless-in-the-show boar fighter and robed villains
# do not. It reports; the redraw is a person's call, never automatic.

def cover_check(arr: np.ndarray) -> dict:
    op = arr[..., 3] > 127
    if not op.any():
        return {"bare": False}
    ys, _ = np.nonzero(op)
    y0, y1 = ys.min(), ys.max()
    H = y1 - y0 + 1
    rgb = arr[..., :3].astype(float) / 255
    lum = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]) * 255
    keep = op & (lum > 55) & (lum < 240)  # outline and highlights don't count
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn + 1e-9
    hue = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    sat = np.where(mx > 0, d / np.maximum(mx, 1e-9), 0)
    flesh = keep & ((hue >= 330) | (hue <= 45)) & (sat >= 0.12) & (sat <= 0.68) & (mx >= 0.35)
    yy = np.arange(arr.shape[0])[:, None]
    torso = keep & (yy >= y0 + 0.35 * H) & (yy <= y0 + 0.8 * H)
    head = keep & (yy < y0 + 0.3 * H)
    if not torso.any():
        return {"bare": False}
    fam = np.where(sat < 0.12, -1, (hue // 30).astype(int))
    vals, cnt = np.unique(fam[torso], return_counts=True)
    top = vals[cnt.argmax()]
    one = float(cnt.max() / cnt.sum())
    head_same = float((fam[head] == top).mean()) if head.any() else 0.0
    skin = float(flesh[torso].sum() / torso.sum())
    skin_family = top in (0, 1, 11)  # the one material is a skin hue (330-60 degrees), not an effect colour
    bare = bool(one >= 0.75 and head_same >= 0.6 and skin_family and skin >= 0.6)
    return {"bare": bare, "skinTorso": round(skin, 2), "oneMaterialTorso": round(one, 2),
            "headMatchesTorso": round(head_same, 2)}


# ---------------------------------------------------------------- recipes
# 4x3 and 4x4 sheets name the same drawings differently; a recipe works with either sheet
KEY_ALIASES = {"attack_impact": ["attack_strike"], "attack_strike": ["attack_impact"],
               "attack_launch": ["attack_windup"], "attack_follow": ["attack_strike", "attack_impact"],
               "hit_recover": ["hit"], "hit_heavy": ["hit"]}


def _key_name(keys: dict, name: str) -> str:
    if name in keys:
        return name
    for alt in KEY_ALIASES.get(name, []):
        if alt in keys:
            return alt
    raise KeyError(f"the sheet has no '{name}' pose (looked for {[name] + KEY_ALIASES.get(name, [])})")


def _scale_lm(lm: dict, g: int) -> dict:
    out = {}
    for k, v in lm.items():
        if k in ("facing", "toothColor") or v is None:   # a colour is not a position
            out[k] = v
        elif isinstance(v, (list, tuple)):
            out[k] = [x / g if isinstance(x, float) else int(x) // g for x in v]
        elif isinstance(v, float):
            out[k] = v / g
        else:
            out[k] = int(v) // g
    return out


def _upscale(a: np.ndarray, g: int, h: int, w: int) -> np.ndarray:
    return np.repeat(np.repeat(a, g, 0), g, 1)[:h, :w]


def render_recipe(keys: dict[str, np.ndarray], recipe: dict, outline: tuple[int, int, int],
                  palette: np.ndarray | None = None, grid: int = 1):
    """Turn a recipe (anchor keys + per-pose re-posing + effects + holds) into body frames,
    behind-fx frames, front-fx frames and holds. Effects are drawn on the character's own pixel
    grid: `grid` is how many image pixels one drawn pixel of the sheet spans (keys.json
    pixelStep), so an effect's pixels are exactly as big as the character's."""
    fxpal = fx_ramp(palette, outline, recipe.get("fxPalette", "cursed"))
    lmspec = recipe.get("landmarks", {})
    rest_lm = landmarks(keys[recipe.get("rest", "rest")], lmspec)
    facing = rest_lm["facing"]
    lmspec = {**lmspec, "facing": facing}
    size_full = size = rest_lm["height"]
    bodies, behind, front, holds, notes = [], [], [], [], []
    for p in recipe["poses"]:
        key = keys[_key_name(keys, p["key"])]
        klm = landmarks(key, lmspec)
        src = key
        if p.get("blink"):
            if float(p["blink"]) >= 1 and p["key"] == "rest" and "blink" in keys:
                src = keys["blink"]  # the sheet's own drawn blink wins over the made-up lid
            else:
                src = blink(src, klm, float(p["blink"]), outline)
        body = warp(src, klm["ground"], klm["footX"] or klm["cx"], facing,
                    sy=p.get("sy", 1.0), sx=p.get("sx", 1.0), lean=p.get("lean", 0.0) * size_full / 100,
                    chest=p.get("chest", 0.0), dx=p.get("fwd", 0.0) * size_full / 100,
                    dy=p.get("up", 0.0) * -size_full / 100, head_dy=p.get("head", 0.0) * size_full / 100)
        if p.get("shake"):
            body = _shift(body, 0, int(p["shake"]))
        body = drop_specks(reoutline(body, outline))
        if p.get("flash"):
            body = flash(body)
        lm_full = landmarks(body, lmspec)
        h, w = body.shape[:2]
        g = max(1, int(grid))
        # sprite-art effects draw on the character's own pixel grid; the older stroke effects
        # keep the image grid they were tuned on
        lbs, lfs = Layer(-(-h // g), -(-w // g), fxpal), Layer(-(-h // g), -(-w // g), fxpal)
        lb, lf = Layer(h, w, fxpal), Layer(h, w, fxpal)
        lms, small, sz = _scale_lm(lm_full, g), body[::g, ::g], size_full / g
        lm, size = lm_full, size_full
        for fx in p.get("fx", []):
            name, phase = fx[0], int(fx[1])
            opts = fx[2] if len(fx) > 2 else {}
            if name == "aura":
                fx_aura(lb, body, lm, phase, opts.get("strength", 1.0))
            elif name == "bite":
                fx_bite(lf, lm, phase, opts.get("size", 0.24) * size)
            elif name == "claw":
                fx_claw(lf, lm, phase, opts.get("size", 0.45) * size, opts.get("count", 3))
            elif name == "streaks":
                fx_streaks(lb, body, lm, phase, opts.get("length", 0.16) * size)
            elif name == "dust":
                fx_dust(lb, lm, phase, opts.get("side", -1))
            elif name == "wisps":
                fx_wisps(lf, lm, phase)
            elif name == "flame":
                fx_flame(lbs, small, lms, phase, opts.get("strength", 1.0))
            elif name == "smear":
                fx_smear(lbs, small, lms, phase, opts.get("length", 0.16) * sz)
            elif name == "jaws":
                fx_jaws(lfs, lms, phase, opts.get("size", 0.34) * sz, opts.get("burst", True))
            elif name == "burst":
                fx_burst(lfs, lms["front"][0] + lms["facing"] * opts.get("ahead", 0.05) * sz, lms["front"][1],
                         phase, opts.get("size", 0.16) * sz, lms["facing"])
            elif name == "splash":
                fx_splash(lfs, lms, phase, opts.get("size", 1.0))
            else:
                raise ValueError(f"unknown effect {name}")
        bodies.append(body)
        for full, sm, out in ((lb, lbs, behind), (lf, lfs, front)):
            up = _upscale(sm.a, g, h, w)
            m = full.a[..., 3] > 0
            up[m] = full.a[m]
            out.append(up)
        holds.append(int(p.get("hold", 2)))
        notes.append(p.get("note", ""))
    return bodies, behind, front, holds, notes


def composite(body: np.ndarray, behind: np.ndarray, front: np.ndarray) -> np.ndarray:
    out = behind.copy()
    m = body[..., 3] > 127
    out[m] = body[m]
    m = front[..., 3] > 127
    out[m] = front[m]
    return out


def fx_only(behind: np.ndarray, front: np.ndarray, body: np.ndarray) -> np.ndarray:
    """The effect layer as the game would play it over the body: behind-fx where the body
    doesn't cover it, front-fx everywhere."""
    out = np.zeros_like(body)
    m = (behind[..., 3] > 127) & ~(body[..., 3] > 127)
    out[m] = behind[m]
    m = front[..., 3] > 127
    out[m] = front[m]
    return out


def pad_all(frames: list[np.ndarray], px: int) -> list[np.ndarray]:
    return [pf.pad_canvas(f, px, px) for f in frames]


# ---------------------------------------------------------------- 4x4 reference sheet
LAYOUT_4X4 = {
    "grid": "4x4",
    "about": ("A 4x4 reference sheet drawn by a local image model: one character, 16 cells, flat magenta "
              "(#FF00FF) background, every pose that character needs. It is a reference: the key drawings "
              "the frame-by-frame route animates between. Same size, same side view facing left, feet on "
              "one shared ground line in every cell, nothing touching a cell edge, no shadows, no text. "
              "Poses in a chain (wind-up, launch, strike, follow; hit, recover, rest) are drawn one step "
              "apart, because the animator only nudges between neighbouring drawings: the bigger the jump "
              "between two cells, the more the animation snaps."),
    "cells": [
        {"name": "rest", "pose": "rest / idle stance, full body, facing left, weapon or hands as normally held"},
        {"name": "idle_breath", "pose": "same stance breathing in: chest and shoulders up a pixel or two"},
        {"name": "blink", "pose": "rest stance with eyes closed (skip for characters with no visible eyes)"},
        {"name": "attack_windup", "pose": "main attack anticipation: drawn back or reared up, weight on the back foot"},
        {"name": "attack_launch", "pose": "main attack launch: halfway from the wind-up to the strike, body tipping forward"},
        {"name": "attack_strike", "pose": "main attack at full extension: the character's own move from its show"},
        {"name": "attack_follow", "pose": "main attack follow-through, just after contact"},
        {"name": "cast_charge", "pose": "skill charge: gathering power the way it does in the show"},
        {"name": "cast_release", "pose": "skill release: arm, weapon or mouth thrust out"},
        {"name": "ult_charge", "pose": "ultimate build-up: biggest crouch or wind-up"},
        {"name": "ult_release", "pose": "ultimate release: strongest, most extended pose"},
        {"name": "ult_impact", "pose": "ultimate finish: follow-through after the blow"},
        {"name": "hit", "pose": "hit recoil: thrown back, flinching, eyes squeezed"},
        {"name": "hit_recover", "pose": "recovering from the hit: halfway from the recoil back to the rest stance"},
        {"name": "death", "pose": "defeated: lying on the ground"},
        {"name": "victory", "pose": "victory or taunt pose"},
    ],
    "prompt": ("Pixel art character reference sheet, 4 columns x 4 rows, 16 equal cells, flat pure magenta "
               "#FF00FF background, the same character [NAME from SHOW, outfit as in the show] in every cell, "
               "side view facing left, same size and same ground line in every cell, crisp 1px dark outline, "
               "limited palette, no shadows, no text, no cell borders. Cells left to right, top to bottom: "
               "{cells}."),
}


def layout_prompt(lay: dict) -> str:
    return lay["prompt"].format(cells="; ".join(f"{i + 1}) {c['pose']}" for i, c in enumerate(lay["cells"])))


# ---------------------------------------------------------------- compare GIF
def _load_route(folder: Path, timeline: Path | None) -> tuple[list[np.ndarray], list[int]]:
    frames = [pf.load_rgba(p) for p in pf.frame_paths(folder)]
    if timeline and timeline.exists():
        tl = json.loads(timeline.read_text())["timeline"]
    else:
        tl = list(range(len(frames)))
    return frames, tl


def compare_gif(left: tuple, right: tuple, labels: tuple[str, str], out: Path, scale: int = 3,
                once: bool = False) -> dict:
    """Side-by-side 24 fps GIF. Loops (idles) repeat each side to the longer one's length;
    `once` (attacks, hits) plays each side once and holds its last frame until both finish,
    then a short pause before the GIF restarts."""
    (lf, ltl), (rf, rtl) = left, right
    h = max(lf[0].shape[0], rf[0].shape[0])
    w = max(lf[0].shape[1], rf[0].shape[1])
    ticks = max(len(ltl), len(rtl)) + (12 if once else 0)
    gap, label_h = 8, 18
    W, H = (w * 2) * scale + gap * 3, h * scale + label_h + gap * 2
    frames_out, durs = [], []
    pattern = [42, 41, 42]
    last_key = None
    for t in range(ticks):
        idx = []
        for tl in (ltl, rtl):
            idx.append(tl[min(t, len(tl) - 1)] if once else tl[t % len(tl)])
        key = tuple(idx)
        if key == last_key:  # same picture as the tick before: lengthen it instead of a new frame
            durs[-1] += pattern[t % 3]
            continue
        last_key = key
        canvas = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(canvas)
        for col, (frames, i, lab) in enumerate(((lf, idx[0], labels[0]), (rf, idx[1], labels[1]))):
            f = frames[i]
            fh, fw = f.shape[:2]
            tile = Image.new("RGBA", (w, h), (255, 255, 255, 255))
            tile.alpha_composite(Image.fromarray(f, "RGBA"), ((w - fw) // 2, h - fh))
            x0 = gap + col * (w * scale + gap)
            canvas.paste(tile.convert("RGB").resize((w * scale, h * scale), Image.NEAREST), (x0, label_h + gap))
            d.text((x0, 4), lab, fill=(20, 20, 20))
        frames_out.append(canvas)
        durs.append(pattern[t % 3])
    # one palette from every frame (effect colours that appear only mid-action must survive)
    cols = np.unique(np.concatenate([np.asarray(f).reshape(-1, 3) for f in frames_out]), axis=0)
    if len(cols) <= 256:
        pal = Image.new("P", (1, 1))
        flat = cols.astype(np.uint8).reshape(-1).tolist()
        pal.putpalette(flat + flat[-3:] * (256 - len(cols)))
    else:
        strip = Image.new("RGB", (W, H * len(frames_out)))
        for i, f in enumerate(frames_out):
            strip.paste(f, (0, i * H))
        pal = strip.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames_out]
    q[0].save(out, save_all=True, append_images=q[1:], duration=durs, loop=0, disposal=1, optimize=True)
    return {"gif": str(out), "ticks": ticks, "frames": len(q), "bytes": out.stat().st_size}


# ---------------------------------------------------------------- cli
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("defringe", help="clean magenta key fringe off every key in a keysheet folder (in place)")
    p.add_argument("keys")

    p = sub.add_parser("animate", help="keys folder + recipe JSON -> frames, check, sheet, GIF")
    p.add_argument("keys"); p.add_argument("--recipe", required=True); p.add_argument("--name", required=True)
    p.add_argument("-o", "--out", required=True); p.add_argument("--scale", type=int, default=3)

    p = sub.add_parser("compare", help="side-by-side 24 fps GIF for the owner")
    p.add_argument("--left", required=True, help="frames folder"); p.add_argument("--left-timeline")
    p.add_argument("--left-label", default="before")
    p.add_argument("--right", required=True); p.add_argument("--right-timeline")
    p.add_argument("--right-label", default="frame by frame")
    p.add_argument("-o", "--out", required=True); p.add_argument("--scale", type=int, default=3)
    p.add_argument("--once", action="store_true", help="one-shot actions: play once, hold the last frame")

    p = sub.add_parser("cover", help="flag poses or sprites whose body reads as uncovered (nude-looking)")
    p.add_argument("images", nargs="+", help="key PNGs, or a keys folder (checks rest.png)")
    p = sub.add_parser("layout", help="write the 4x4 reference-sheet layout JSON and print the image-tool prompt")
    p.add_argument("-o", "--out")

    a = ap.parse_args(argv)

    if a.cmd == "layout":
        if a.out:
            Path(a.out).write_text(json.dumps(LAYOUT_4X4, indent=1))
        print(layout_prompt(LAYOUT_4X4))
        return 0

    if a.cmd == "defringe":
        kd = Path(a.keys)
        pal = json.loads((kd / "palette.json").read_text())
        palette = np.array(pal["colours"], np.uint8)
        outline = outline_colour(palette)
        report = {}
        for f in sorted(kd.glob("*.png")):
            if f.name.endswith("_sheet.png") or f.name == "keys_sheet.png":
                continue
            arr = pf.load_rgba(f)
            fixed, n = defringe(arr, outline)
            pf.save_rgba(fixed, f)
            report[f.stem] = n
        keep = [c for c in pal["colours"] if not magenta_fringe(np.array([[c]], np.uint8))[0, 0]]
        pal["colours"] = keep
        pal["defringed"] = report
        (kd / "palette.json").write_text(json.dumps(pal, indent=1))
        print(json.dumps({"fixedPixels": report, "paletteColours": len(keep)}))
        return 0

    if a.cmd == "animate":
        t0 = time.time()
        kd = Path(a.keys)
        pal = json.loads((kd / "palette.json").read_text())
        palette = np.array(pal["colours"], np.uint8)
        outline = outline_colour(palette)
        recipe = json.loads(Path(a.recipe).read_text())
        need = {p["key"] for p in recipe["poses"]} | {recipe.get("rest", "rest")}
        keys = {}
        room = int(recipe.get("room", 64))  # work canvas margin: effects are never cut while drawing
        have = {f.stem for f in kd.glob("*.png")}
        if any(p.get("blink", 0) >= 1 for p in recipe["poses"]) and "blink" in have:
            need.add("blink")
        for n in need:
            names = [n] + KEY_ALIASES.get(n, [])
            found = next((m for m in names if m in have), None)
            if found is None:
                raise SystemExit(f"{kd} has no '{n}' pose (looked for {names})")
            arr = pf.load_rgba(kd / f"{found}.png")
            if fringe_count(arr):
                arr, _ = defringe(arr, outline)
            keys[n] = pf.pad_canvas(arr, room, room)
        kj = kd / "keys.json"
        step = json.loads(kj.read_text()).get("pixelStep", 1) if kj.exists() else 1
        grid = int(recipe.get("grid", max(1, round(float(step or 1)))))
        bodies, behind, front, holds, notes = render_recipe(keys, recipe, outline, palette, grid)
        comps = [composite(b, bh, fr) for b, bh, fr in zip(bodies, behind, front)]
        # nothing clips (ART-007): trim the work canvas back evenly, in steps of 8, but only as far
        # as every frame keeps >= 4 px of clear border. The art is never scaled.
        gap = min(g for g in (pf.edge_gap(c) for c in comps) if g is not None)
        trim = max(0, min(room, (gap - 4) // 8 * 8))
        cut = lambda f: f[trim:f.shape[0] - trim, trim:f.shape[1] - trim] if trim else f
        bodies, behind, front, comps = ([cut(f) for f in x] for x in (bodies, behind, front, comps))
        pad = room - trim
        fxs = [fx_only(bh, fr, b) for b, bh, fr in zip(bodies, behind, front)]
        out = Path(a.out)
        for sub_name, frames in (("frames", comps), ("body", bodies), ("fx", fxs)):
            d = out / sub_name
            d.mkdir(parents=True, exist_ok=True)
            for old in d.glob("*.png"):
                old.unlink()
            for i, f in enumerate(frames, 1):
                pf.save_rgba(f, d / f"{a.name}_{i:02d}.png")
        rest = keys[recipe.get("rest", "rest")]
        rest = rest[trim:rest.shape[0] - trim, trim:rest.shape[1] - trim] if trim else rest
        airborne = {i + 1 for i, p in enumerate(recipe["poses"]) if p.get("airborne")}
        body_check = pf.check_frames(bodies, palette, ground_y=pf.foot_line(rest), master_area=pf.area(rest),
                                     airborne=airborne, master=rest, planted=bool(recipe.get("planted")),
                                     min_height=recipe.get("minHeight"))
        fxpal = np.array(fx_ramp(palette, outline, recipe.get("fxPalette", "cursed")) + DUST, np.uint8)
        comp_check = pf.check_frames(comps, np.concatenate([palette, fxpal]), master_area=pf.area(rest),
                                     scale_band=(0.0, 99.0), ghost_ratio=99.0)
        fringe = [fringe_count(b) for b in bodies]
        flashed = {i + 1 for i, p in enumerate(recipe["poses"]) if p.get("flash")}
        problems = [p for p in body_check["problems"]
                    if not (int(p.split(":")[0].split()[1]) in flashed and ("offPalette" in p or "palette loss" in p))] + [p for p in comp_check["problems"] if "edge" in p]
        problems += [f"frame {i + 1}: {n} key-fringe pixels" for i, n in enumerate(fringe) if n]
        # Cell-bleed & detached edge-aura check across all generated composite frames
        bleed_findings = []
        if comps:
            ch_c, cw_c = comps[0].shape[:2]
            strip = Image.new("RGBA", (cw_c * len(comps), ch_c), (0, 0, 0, 0))
            for idx_c, frame_arr in enumerate(comps):
                strip.paste(Image.fromarray(frame_arr, mode="RGBA"), (idx_c * cw_c, 0))
            with tempfile.TemporaryDirectory() as _btmp:
                strip_p = Path(_btmp) / "strip.png"
                strip.save(strip_p)
                bleed_res = sbc.check_sheet(strip_p, cols=len(comps), rows=1)
            bleed_findings = bleed_res["findings"]
            for bf in bleed_findings:
                problems.append(
                    f"frame {bf['cell_index']} ({bf['edge']}): cell-bleed {bf['bleed_px']}px "
                    f"cross={bf['connected_cross_seam_px']} detached={bf['detached_edge_components']} "
                    f"hard_clip={bf.get('hard_clip_px', 0)}"
                )
        meta = pf.write_play(comps, holds, out, a.name, a.scale)
        top = pf.bbox(rest)[1] if pf.bbox(rest) else None
        pf.contact_sheet(comps, 2, pf.foot_line(rest), top, holds).save(out / f"{a.name}_sheet.png")
        pf.contact_sheet(bodies, 2, pf.foot_line(rest), top, holds).save(out / f"{a.name}_body_sheet.png")
        report = {"pass": not problems, "problems": problems, "name": a.name, "drawnPoses": len(bodies),
                  "holds": holds, "seconds": meta["seconds"], "pad": pad, "canvas": list(comps[0].shape[1::-1]),
                  "notes": notes, "renderSeconds": round(time.time() - t0, 2), "cost": 0,
                  "body": {k: v for k, v in body_check.items() if k != "problems"},
                  "composite": {"edgeTouch": comp_check["edgeTouch"],
                                "edgeGap": [r["edgeGap"] for r in comp_check["frames"]]},
                  "fringe": fringe, "bleed": bleed_findings, "cover": cover_check(rest)}
        if report["cover"]["bare"]:
            # reported, not a failure: the clip still renders, but it doesn't go to the owner
            print(f"WARNING: {a.name}: the body reads as uncovered (one skin-like material head to hips). "
                  "Redraw the 4x4 sheet in the character's show outfit, or a robe/rope cloth if it has none, "
                  "before this goes to the owner.", file=sys.stderr)
        (out / f"{a.name}_check.json").write_text(json.dumps(report, indent=1))
        print(json.dumps({k: report[k] for k in ("pass", "problems", "drawnPoses", "seconds", "pad", "renderSeconds")}
                         | {"bareBody": report["cover"]["bare"]}))
        return 0 if report["pass"] else 1

    if a.cmd == "cover":
        rows, flagged = [], 0
        for im in a.images:
            path = Path(im)
            if path.is_dir():
                path = path / "rest.png"
            res = cover_check(pf.load_rgba(path))
            flagged += res["bare"]
            rows.append({"image": str(path), **res})
        print(json.dumps(rows, indent=1))
        return 1 if flagged else 0

    if a.cmd == "compare":
        left = _load_route(Path(a.left), Path(a.left_timeline) if a.left_timeline else None)
        right = _load_route(Path(a.right), Path(a.right_timeline) if a.right_timeline else None)
        print(json.dumps(compare_gif(left, right, (a.left_label, a.right_label), Path(a.out), a.scale, a.once)))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
