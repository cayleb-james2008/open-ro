#!/usr/bin/env python3
"""Draw game effects with code as layered white 4x4 flipbooks (the vfx-model-pipeline skill).

    vfx_flipbook.py build OUT_DIR                  writes <effect>_<layer>.png (1024x1024, 16 frames)
    vfx_flipbook.py preview OUT_DIR color=#4FC3FF  writes preview.png, the layers stacked and tinted

Everything is white on transparent so the game colours each layer. Nothing is painted within 4 px of a frame edge.
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

N = 256  # one frame
LAYERS = ("glow", "rim", "body", "core")
TINT = {"glow": 0.55, "rim": 0.75, "body": 1.0, "core": 1.6}  # preview only; >1 whitens


def noise(x: np.ndarray, y: np.ndarray, seed: int) -> np.ndarray:
    """Smooth value noise in 0..1."""
    table = np.random.default_rng(seed).random((64, 64))
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    at = lambda i, j: table[i % 64, j % 64]
    top = at(xi, yi) * (1 - fx) + at(xi + 1, yi) * fx
    low = at(xi, yi + 1) * (1 - fx) + at(xi + 1, yi + 1) * fx
    return top * (1 - fy) + low * fy


def soft(d: np.ndarray, width: float = 1.5) -> np.ndarray:
    """Coverage from a signed distance in pixels (negative is inside)."""
    return np.clip(0.5 - d / width, 0, 1)


def ease(t: float) -> float:
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def stack(half: np.ndarray, d: np.ndarray, core_shift: np.ndarray) -> dict:
    """Four layers from the body's signed distance (d) and local half thickness."""
    body = soft(d)
    return {
        "body": body,
        "rim": np.clip(soft(d - 3.5) - soft(d + 3.0), 0, 1),
        "core": soft(np.abs(core_shift) - half * 0.28) * body,
        "glow": np.exp(-np.maximum(d, 0) / 9.0) * np.clip(half / 9.0, 0, 1) * 0.85,
    }


def slash(r, a, t):
    """Crescent: thick head, long thin tail, both ends to a point, torn along the flow."""
    head = -2.5 + 4.6 * ease(t / 0.45)                      # sweeps in
    tail = -2.7 + 3.9 * ease((t - 0.42) / 0.58)             # tail catches up
    u = np.clip((a - tail) / max(head - tail, 1e-3), 0, 1)  # 0 tail .. 1 head
    inside = (a > tail) & (a < head)
    shape = np.where(u < 0.8, (u / 0.8) ** 1.5, np.sqrt(np.clip((1 - u) / 0.2, 0, 1)))
    half = 27.0 * shape * (1 - 0.55 * ease((t - 0.6) / 0.4)) * inside
    centre = 80.0 + 12.0 * (u - 0.5)                        # asymmetric: opens toward the head
    off = r - centre
    tear = noise(a * 3.0, off / 3.5, 3)                     # stretched along the arc
    holes = (tear > 0.80 - 0.45 * t) & (u < 0.72)
    d = np.where(half > 0.4, np.abs(off) - half, 99.0)
    d = np.where(holes, np.maximum(d, 6.0 * (tear - 0.55)), d)
    return stack(half, d, off - half * 0.35)


def burst(r, a, t):
    """Hit flash: a hard star of thin uneven spikes with sparks thrown past it."""
    rng = np.random.default_rng(5)
    y, x = r * np.sin(a), r * np.cos(a)
    d, half, across = np.full(r.shape, 99.0), np.zeros(r.shape), np.full(r.shape, 99.0)
    grow, leave = ease(t / 0.25), max(0.0, (t - 0.2) / 0.8)
    for i in range(14):
        ang = (i + 0.7 * rng.random()) * 2 * np.pi / 14
        long = i % 4 == 0
        reach = (112 if long else 40 + 35 * rng.random()) * grow
        start = (reach - 4) * leave ** 0.8
        along = x * np.cos(ang) + y * np.sin(ang)
        side = np.abs(y * np.cos(ang) - x * np.sin(ang))
        u = np.clip((along - start) / max(reach - start, 1), 0, 1)
        h = (11 if long else 7) * np.minimum(u / 0.12, 1) * (1 - u) ** 1.1 * (1 - 0.5 * t)
        h = np.where((along > start) & (along < reach), h, 0.0)
        dist = np.where(h > 0.4, side - h, 99.0)
        half, across = np.where(dist < d, h, half), np.where(dist < d, side, across)
        d = np.minimum(d, dist)
        spark = 4.5 * (1 - t) * (0.5 + rng.random())
        far = (35 + 80 * rng.random()) * ease(t / 0.8)
        ang2 = ang + 0.25
        dot = np.hypot(x - far * np.cos(ang2), y - far * np.sin(ang2))
        if spark > 0.6:
            half, across = np.where(dot - spark < d, spark, half), np.where(dot - spark < d, dot, across)
            d = np.minimum(d, dot - spark)
    disc = 34 * (1 - ease(t / 0.3))
    half, across = np.where(r - disc < d, disc, half), np.where(r - disc < d, r, across)
    return stack(half, np.minimum(d, r - disc), across)


def ring(r, a, t):
    """Ground shockwave: fast thin ring that breaks into arcs."""
    radius = 18 + 92 * ease(t / 0.8)
    wob = noise(a * 4.0, a * 0 + t * 3, 9)
    half = (15 * (1 - t) ** 0.7 + 1.0) * (0.55 + 0.9 * wob)
    off = r - radius - 6 * (wob - 0.5)
    left = np.clip((noise(a * 5.0, a * 0 + 2.0, 11) - 0.95 * ease((t - 0.35) / 0.65)) * 8 + 0.5, 0, 1)
    half = half * np.where(t > 0.35, left, 1.0)
    d = np.where(half > 0.4, np.abs(off) - half, 99.0)
    return stack(half, d, off + half * 0.4)


def puff(r, a, t):
    """Stylised smoke: round lobes that burst out, roll apart and shrink to nothing."""
    rng = np.random.default_rng(13)
    y, x = r * np.sin(a), r * np.cos(a)
    d, light = np.full(r.shape, 99.0), np.full(r.shape, 99.0)
    grow, fade = ease(t / 0.3), max(0.0, (t - 0.35) / 0.65)
    for i in range(11):
        ang = (i + rng.random()) * 2 * np.pi / 10
        out = 0.0 if i == 10 else 30 + 26 * rng.random()
        size = (38 if i == 10 else 16 + 18 * rng.random()) * (0.4 + 0.6 * grow) * max(0.0, 1 - fade * (0.8 + 0.5 * rng.random()))
        if size < 1:
            continue
        cx = out * np.cos(ang) * (0.35 + 0.65 * grow + 0.35 * fade)
        cy = out * 0.75 * np.sin(ang) * (0.35 + 0.65 * grow + 0.35 * fade) - 26 * t
        lobe = np.hypot(x - cx, y - cy) - size
        d = np.minimum(d, lobe)
        light = np.minimum(light, np.maximum(lobe + size * 0.18, np.hypot(x - cx + size * 0.3, y - cy + size * 0.34) - size * 0.55))
    body = soft(d)
    return {"body": body, "rim": np.clip(soft(d - 3.5) - soft(d + 3.0), 0, 1),
            "core": soft(light) * body, "glow": np.exp(-np.maximum(d, 0) / 9.0) * (1 - fade) * 0.6 * (d < 40)}


EFFECTS = {"slash": slash, "burst": burst, "ring": ring, "puff": puff}


def frames(effect) -> dict:
    """{layer: 1024x1024 alpha array} with 16 frames, left to right, top to bottom."""
    y, x = np.mgrid[0:N, 0:N] + 0.5 - N / 2
    r, a = np.hypot(x, y), np.arctan2(y, x)
    window = soft(np.maximum(np.abs(x), np.abs(y)) - (N / 2 - 9), 6)  # fades out before the edge
    sheets = {layer: np.zeros((N * 4, N * 4)) for layer in LAYERS}
    for i in range(16):
        for layer, cover in effect(r, a, (i + 0.5) / 16).items():
            row, col = divmod(i, 4)
            cover = cover * window
            cover[:4], cover[-4:], cover[:, :4], cover[:, -4:] = 0, 0, 0, 0
            sheets[layer][row * N:(row + 1) * N, col * N:(col + 1) * N] = cover
    return sheets


def build(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, effect in EFFECTS.items():
        for layer, alpha in frames(effect).items():
            rgba = np.full((*alpha.shape, 4), 255, np.uint8)
            rgba[..., 3] = np.round(alpha * 255).astype(np.uint8)
            Image.fromarray(rgba, "RGBA").save(out / f"{name}_{layer}.png")


def preview(out: Path, color: str) -> None:
    base = np.array([int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)], float)
    rows = []
    for name in EFFECTS:
        canvas = np.zeros((N * 4, N * 4, 3)) + (22, 24, 34)
        for layer in LAYERS:
            alpha = np.array(Image.open(out / f"{name}_{layer}.png"), float)[..., 3:] / 255
            tint = base + (255 - base) * min(1.0, TINT[layer] - 1) if TINT[layer] > 1 else base * TINT[layer]
            canvas = canvas * (1 - alpha) + tint * alpha
        picks = [canvas[(i // 4) * N:(i // 4 + 1) * N, (i % 4) * N:(i % 4 + 1) * N] for i in (1, 3, 5, 7, 10, 13)]
        rows.append(np.hstack(picks))
    Image.fromarray(np.vstack(rows).astype(np.uint8)).save(out / "preview.png")


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("build", "preview"):
        sys.exit(__doc__)
    if sys.argv[1] == "build":
        build(Path(sys.argv[2]))
    else:
        preview(Path(sys.argv[2]), (sys.argv[3] if len(sys.argv) > 3 else "color=#4FC3FF").split("=")[1])
