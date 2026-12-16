#!/usr/bin/env python3
"""Draw the aura textures used by skills/openro-quality/vfx-model-pipeline/aura/ (AuraKit).

    python3 scripts/aura_textures.py <out_dir>

White on transparent so the game tints them. 4x4 flipbooks come as <name>_<layer>.png (glow, body,
rim, core; same layout as vfx_flipbook.py, whose slash, burst, ring and puff are reused); the rest
are single textures (flake is a 2x2 sheet of four). Nothing is painted within 4 px of a frame edge.
Upload with scripts/roblox_asset_upload.py after a content-safety check; Roblox makes no new image
for bytes it already holds. Method: playbook/workflows/46-character-auras.md."""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import vfx_flipbook as base  # noqa: E402

N = base.N  # one frame, 256 px
OUT = Path("aura-textures")  # set from the command line
ease, soft, noise, stack = base.ease, base.soft, base.noise, base.stack


def xy(r, a):
    return r * np.cos(a), r * np.sin(a)  # y grows down, like the image


# -- flipbooks ------------------------------------------------------------------------------


def flame(r, a, t):
    """Aura wisp: a tongue of flame that rises, sways, tears apart at the tip and is gone."""
    x, y = xy(r, a)
    d = np.full(r.shape, 99.0)
    half = np.zeros(r.shape)
    across = np.full(r.shape, 99.0)
    tongues = ((0.0, 1.0, 0.0, 0.0), (-26.0, 0.55, 0.12, 2.1), (24.0, 0.45, 0.22, 4.4))
    for offset, scale, lag, phase in tongues:
        k = (t - lag) / (1 - lag)
        if k <= 0:
            continue
        base_y = 106 - 64 * ease(k) - 40 * k
        height = (62 + 118 * ease(k / 0.45)) * scale * (1 - 0.55 * ease((k - 0.55) / 0.45))
        width = 46 * scale * (1 - 0.75 * ease((k - 0.35) / 0.65))
        u = np.clip((base_y - y) / max(height, 1), -0.2, 1.2)
        inside = (u > -0.12) & (u < 1.0)
        shape = np.sqrt(np.clip((u + 0.12) / 0.3, 0, 1)) * np.clip(1 - u, 0, 1) ** 1.15
        h = width * shape * inside
        sway = 17 * u * np.sin(u * 4.6 + k * 8 + phase) + offset * (1 - 0.6 * u)
        side = x - sway
        dist = np.where(h > 0.4, np.abs(side) - h, 99.0)
        better = dist < d
        half = np.where(better, h, half)
        across = np.where(better, side, across)
        d = np.minimum(d, dist)
    layers = stack(half, d, across - 0)
    layers["core"] = layers["core"] * np.clip((y - 20 + 130 * t) / 40, 0, 1)  # hot at the root
    del layers["rim"]
    return layers


def bolt(r, a, t):
    """Electric arc: a jagged strike that jumps every frame and breaks up as it dies."""
    x, y = xy(r, a)
    step = int(t * 16)
    rng = np.random.default_rng(100 + step)
    d = np.full(r.shape, 99.0)
    half = np.zeros(r.shape)

    def segment(p, q, w0, w1):
        nonlocal d, half
        px, py = p
        vx, vy = q[0] - px, q[1] - py
        length = max(1e-3, vx * vx + vy * vy)
        u = np.clip(((x - px) * vx + (y - py) * vy) / length, 0, 1)
        h = w0 + (w1 - w0) * u
        dist = np.hypot(x - px - vx * u, y - py - vy * u) - h
        better = dist < d
        half = np.where(better, h, half)
        d = np.minimum(d, dist)

    top = np.array([rng.uniform(-24, 24), -100.0])
    bottom = np.array([rng.uniform(-24, 24), 100.0])
    points = [top]
    for i in range(1, 6):
        at = top + (bottom - top) * i / 6
        points.append(at + np.array([rng.uniform(-34, 34), rng.uniform(-9, 9)]))
    points.append(bottom)
    life = 1 - ease((t - 0.55) / 0.45)
    for i in range(len(points) - 1):
        ends = np.sin(np.pi * (i + 0.5) / (len(points) - 1))
        width = (2.2 + 6.0 * ends) * life
        if width > 0.6:
            segment(points[i], points[i + 1], width, width * 0.85)
    for _ in range(3):
        start = points[rng.integers(1, len(points) - 1)]
        sideways = rng.choice((-1, 1))
        mid = start + np.array([sideways * rng.uniform(18, 46), rng.uniform(-26, 26)])
        end = mid + np.array([sideways * rng.uniform(8, 34), rng.uniform(-34, 34)])
        if 3.0 * life > 0.6:
            segment(start, mid, 3.0 * life, 2.0 * life)
            segment(mid, end, 2.0 * life, 0.4)
    if step % 5 == 4:  # a dark beat: the flicker
        d = d + 1.5
    return {"glow": np.exp(-np.maximum(d, 0) / 11.0) * 0.8 * life, "body": soft(d)}


def twinkle(r, a, t):
    """A four-point sparkle: pops, turns a little, shrinks."""
    x, y = xy(r, a)
    size = 104 * ease(t / 0.3) * (1 - ease((t - 0.45) / 0.55)) + 1
    turn = 0.5 * t
    u = x * np.cos(turn) - y * np.sin(turn)
    v = x * np.sin(turn) + y * np.cos(turn)
    star = (np.abs(u / size) ** 0.52 + np.abs(v / size) ** 0.52) ** (1 / 0.52) - 1
    small = size * 0.45
    p = (u + v) * 0.7071
    q = (u - v) * 0.7071
    cross = (np.abs(p / small) ** 0.6 + np.abs(q / small) ** 0.6) ** (1 / 0.6) - 1
    d = np.minimum(star * size * 0.3, cross * small * 0.3)
    core = soft(np.hypot(u, v) - size * 0.14)
    return {"glow": np.exp(-r / (size * 0.34 + 1)) * np.clip(size / 40, 0, 1) * 0.85, "body": np.maximum(soft(d), core)}


def crack(r, a, t):
    """Ground crack from a slam: jagged spokes shoot out, hold, then fade."""
    x, y = xy(r, a)
    rng = np.random.default_rng(31)
    grow = ease(t / 0.22)
    fade = 1 - ease((t - 0.6) / 0.4)
    d = np.full(r.shape, 99.0)

    def segment(p, q, w0, w1):
        nonlocal d
        vx, vy = q[0] - p[0], q[1] - p[1]
        length = max(1e-3, vx * vx + vy * vy)
        u = np.clip(((x - p[0]) * vx + (y - p[1]) * vy) / length, 0, 1)
        h = w0 + (w1 - w0) * u
        d = np.minimum(d, np.hypot(x - p[0] - vx * u, y - p[1] - vy * u) - h)

    for i in range(9):
        angle = (i + rng.uniform(-0.25, 0.25)) * 2 * np.pi / 9
        reach = rng.uniform(72, 112) * grow
        points = [np.array([0.0, 0.0])]
        for s in range(1, 5):
            bend = angle + rng.uniform(-0.35, 0.35)
            points.append(np.array([np.cos(bend), np.sin(bend)]) * reach * s / 4)
        for s in range(4):
            segment(points[s], points[s + 1], 7.5 * (1 - s / 4) * fade + 0.3, 7.5 * (1 - (s + 1) / 4) * fade + 0.3)
        fork = points[2]
        other = angle + rng.choice((-1, 1)) * rng.uniform(0.5, 0.9)
        segment(fork, fork + np.array([np.cos(other), np.sin(other)]) * reach * 0.3, 3.2 * fade + 0.2, 0.2)
    d = np.minimum(d, r - 17 * grow * fade)
    return {"glow": np.exp(-np.maximum(d, 0) / 13.0) * 0.75 * fade, "body": soft(d) * fade}


def kiflame(r, a, t):
    """The anime power-up shell: a tall body of flame with sharp tongues that climb and die."""
    x, y = xy(r, a)
    k = 2 * np.pi * t
    u = np.clip(x / 80.0, -1, 1)
    envelope = np.clip(1 - np.abs(u) ** 2.2, 0, 1) * 104
    spikes = np.zeros(r.shape)
    rng = np.random.default_rng(5)
    for i in range(11):
        cx = -72 + i * 14.4 + rng.uniform(-6, 6)
        life = (t + rng.uniform(0, 1)) % 1
        tall = 74 * (0.3 + 0.7 * np.sin(np.pi * life)) * (1 - 0.45 * abs(cx) / 80)
        wide = rng.uniform(11, 19)
        lean = cx + 9 * np.sin(k + i * 1.7) * np.clip((100 - y) / 200, 0, 1) * 2
        tongue = np.clip(1 - np.abs(x - lean) / wide, 0, 1) ** 1.25 * tall + 16 * life
        spikes = np.maximum(spikes, tongue)
    top = 98 - (envelope + spikes * np.clip(1.15 - np.abs(u) ** 3, 0, 1))
    over, side, under = top - y, np.abs(x) - 86, y - 112 + 26 * u * u
    d = np.maximum(over, np.maximum(side, under))
    far = np.hypot(np.maximum(np.maximum(over, under), 0), np.maximum(side, 0))  # no seams in the glow
    inside = soft(d, 2)
    rim = np.clip(1 - np.abs(d + 8) / 9, 0, 1) * inside
    streak = 0.7 + 0.3 * np.sin(x / 6.0 + 2 * np.sin(y / 23.0 + k))
    low = np.clip((y + 40) / 150, 0, 1)
    body = np.clip(inside * (0.34 + 0.3 * low) * streak + rim * 0.66, 0, 1)
    glow = np.exp(-far / 11.0) * 0.55 * np.clip((y + 100) / 120, 0.35, 1) * np.clip((122 - np.maximum(np.abs(x), np.abs(y))) / 14, 0, 1)
    return {"glow": glow, "body": body}


def orb(r, a, t):
    """A sphere of power: bright heart, spinning arms inside, a hard rim."""
    turn = np.pi * t * 2
    ball = soft(r - 78, 3)
    arms = np.clip(np.cos(3 * a - r / 9.0 + turn) * 1.6 - 0.35, 0, 1)
    rim = np.clip(1 - np.abs(r - 76) / 7, 0, 1)
    core = np.clip(1 - r / 40.0, 0, 1) ** 1.3
    body = np.clip(ball * (0.28 + 0.62 * arms) + rim * 0.8 + core, 0, 1)
    return {"glow": np.exp(-np.maximum(r - 70, 0) / 18.0) * 0.8 * np.clip((124 - r) / 30, 0, 1), "body": body}


FLIPBOOKS = {
    "kiflame": kiflame,
    "orb": orb,
    "slash": base.slash,
    "burst": base.burst,
    "ring": base.ring,
    "puff": base.puff,
    "flame": flame,
    "bolt": bolt,
    "twinkle": twinkle,
    "crack": crack,
}


# -- single textures ------------------------------------------------------------------------


def canvas(size):
    y, x = np.mgrid[0:size, 0:size] + 0.5 - size / 2
    return x, y, np.hypot(x, y)


def guard(alpha, margin=4):
    alpha = alpha.copy()
    alpha[:margin], alpha[-margin:], alpha[:, :margin], alpha[:, -margin:] = 0, 0, 0, 0
    return alpha


def mote():
    _, _, r = canvas(256)
    return guard(np.clip(1 - r / 122, 0, 1) ** 2.2 * 0.75 + soft(r - 26, 24) * 0.55)


def spark():
    """A streak that points up: particles fly along it."""
    x, y, _ = canvas(256)
    u = np.clip(y / 122, -1, 1)
    half = 17 * (1 - np.abs(u)) ** 1.1
    body = soft(np.abs(x) - half, 3) * (np.abs(y) < 122)
    glow = np.exp(-np.maximum(np.abs(x) - half, 0) / 13.0) * np.clip(1 - np.abs(u), 0, 1) * 0.6
    return guard(np.maximum(body, glow))


def flakes():
    """Four snowflakes in a 2x2 sheet."""
    sheet = np.zeros((512, 512))
    x, y, r = canvas(256)
    a = np.arctan2(y, x)
    for index, (arms, branch, hub) in enumerate(((6, 0.55, 20), (6, 0.72, 34), (4, 0.5, 26), (6, 0.35, 14))):
        fold = np.abs(((a + np.pi / arms) % (2 * np.pi / arms)) - np.pi / arms)
        along, across = r * np.cos(fold), r * np.sin(fold)
        d = np.maximum(across - 9, along - 106)
        start = 106 * branch
        twig = np.abs(across - (along - start) * 0.95) - 6.5
        twig = np.maximum(twig, np.maximum(start - along, along - start - 34))
        d = np.minimum(np.minimum(d, twig), r - hub)
        row, col = divmod(index, 2)
        sheet[row * 256 : (row + 1) * 256, col * 256 : (col + 1) * 256] = guard(soft(d, 3), 12)
    return sheet


def rays():
    x, y, r = canvas(512)
    a = np.arctan2(y, x)
    rng = np.random.default_rng(3)
    alpha = np.zeros(r.shape)
    count = 18
    for i in range(count):
        angle = i * 2 * np.pi / count + rng.uniform(-0.05, 0.05)
        long = 250 if i % 2 == 0 else rng.uniform(170, 215)
        wide = (0.085 if i % 2 == 0 else 0.055) * rng.uniform(0.8, 1.2)
        diff = np.abs((a - angle + np.pi) % (2 * np.pi) - np.pi)
        beam = np.clip((wide - diff) / (wide * 0.6), 0, 1) * np.clip((long - r) / (long * 0.55), 0, 1)
        alpha = np.maximum(alpha, beam)
    alpha *= np.clip((r - 26) / 60, 0, 1)
    alpha = np.maximum(alpha, np.clip(1 - r / 130, 0, 1) ** 1.6 * 0.75)
    return guard(alpha)


def shaft():
    """A soft bar of light: bright down the middle, gone at the sides."""
    x, y, _ = canvas(256)
    across = np.clip(1 - np.abs(x) / 124, 0, 1)
    ends = np.clip((124 - np.abs(y)) / 14, 0, 1)
    streak = 0.82 + 0.18 * np.sin(x / 9.0) * np.sin(x / 23.0 + 1)
    return guard((across**1.7 * 0.7 + soft(np.abs(x) - 30, 44) * 0.3) * streak * ends)


def disc():
    """A solid white circle with a soft edge: the heart of a hit."""
    _, _, r = canvas(256)
    return guard(soft(r - 96, 30))


def bubble():
    """The chased runner's shield: a thick rim and a faint fill."""
    _, _, r = canvas(256)
    rim = soft(np.abs(r - 98) - 17, 10)
    fill = soft(r - 98, 20) * 0.2
    return guard(np.maximum(rim, fill))


# -- motif shapes for the card auras ----------------------------------------------------------


def seg(x, y, p, q, w0, w1=None):
    """Signed distance to a tapered segment."""
    w1 = w0 if w1 is None else w1
    vx, vy = q[0] - p[0], q[1] - p[1]
    u = np.clip(((x - p[0]) * vx + (y - p[1]) * vy) / max(1e-3, vx * vx + vy * vy), 0, 1)
    return np.hypot(x - p[0] - vx * u, y - p[1] - vy * u) - (w0 + (w1 - w0) * u)


def poly(x, y, points):
    """Signed distance to a closed polygon (negative inside)."""
    d = np.full(x.shape, 1e9)
    inside = np.zeros(x.shape, bool)
    for i, p in enumerate(points):
        q = points[(i + 1) % len(points)]
        d = np.minimum(d, seg(x, y, p, q, 0))
        cross = ((p[1] > y) != (q[1] > y)) & (x < (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1] + 1e-9) + p[0])
        inside ^= cross
    return np.where(inside, -d, d)


def leaf():
    x, y, _ = canvas(256)
    half = 58 * np.clip(1 - (y / 104) ** 2, 0, 1) ** 0.85
    body = soft(np.abs(x) - half, 2) * (np.abs(y) < 104)
    rib = soft(np.abs(x - 0.06 * y) - 3.5, 2) * (y > -70)
    stem = soft(seg(x, y, (0, 96), (10, 118), 5), 2)
    return guard(np.maximum(body * (1 - rib * 0.55), stem))


def petal():
    x, y, _ = canvas(256)
    half = 62 * np.sqrt(np.clip((100 - y) / 200, 0, 1)) * np.clip((y + 110) / 70, 0, 1) ** 0.5
    body = np.maximum(np.abs(x) - half, np.maximum(y - 100, -108 - y))
    notch = 26 - np.hypot(x, y + 118)
    shade = 0.72 + 0.28 * np.clip((y + 60) / 160, 0, 1)
    return guard(soft(np.maximum(body, notch), 2) * shade)


def feather():
    x, y, _ = canvas(256)
    bend = x - 18 * ((y / 110) ** 2) + 8
    half = 40 * np.clip(1 - ((y + 10) / 100) ** 2, 0, 1) ** 0.7
    barbs = 1 - 0.5 * np.clip(np.sin((y + np.abs(bend) * 1.3) / 7.5) - 0.55, 0, 1) * 2
    body = soft(np.abs(bend) - half, 3) * barbs
    quill = soft(seg(bend, y, (0, -96), (0, 118), 2.5, 4), 2)
    return guard(np.maximum(body * 0.92, quill))


def bat():
    x, y, r = canvas(256)
    ax = np.abs(x)
    wing = [(8, -6), (44, -46), (118, -34), (104, -8), (90, 26), (68, 4), (50, 34), (32, 12), (12, 40)]
    d = poly(ax, y, wing)
    body = (np.hypot(x / 18, (y - 6) / 36) - 1) * 18
    head = np.hypot(x, y + 30) - 17
    ears = poly(ax, y, [(5, -38), (17, -62), (18, -30)])
    return guard(soft(np.minimum(np.minimum(np.minimum(d, body), head), ears), 2))


def shard():
    x, y, _ = canvas(256)
    d = poly(x, y, [(0, -116), (36, -22), (20, 92), (-6, 116), (-34, 20)])
    facet = np.clip(0.62 + 0.38 * np.sign(x + 0.08 * y), 0, 1)
    return guard(soft(d, 2) * facet)


def drop():
    x, y, _ = canvas(256)
    ball = np.hypot(x, y - 34) - 66
    tip = poly(x, y, [(0, -112), (58, 2), (-58, 2)])
    shine = soft(np.hypot(x + 24, y - 40) - 15, 8)
    body = soft(np.minimum(ball, tip), 2)
    return guard(np.maximum(body * 0.86, shine * body))


def rune():
    """A magic circle for the floor: two rings, ticks and a six-point star in thin lines."""
    x, y, r = canvas(512)
    a = np.arctan2(y, x)
    d = np.minimum(np.abs(r - 232) - 6, np.abs(r - 196) - 3)
    d = np.minimum(d, np.abs(r - 92) - 3)
    tick = np.maximum(np.abs(((a * 24 / (2 * np.pi)) % 1) - 0.5) * 40 - 5, np.abs(r - 214) - 12)
    d = np.minimum(d, tick)
    for turn in (0.0, np.pi / 3):
        points = [(np.cos(turn + i * 2 * np.pi / 3 - np.pi / 2) * 194, np.sin(turn + i * 2 * np.pi / 3 - np.pi / 2) * 194) for i in range(3)]
        for i in range(3):
            d = np.minimum(d, seg(x, y, points[i], points[(i + 1) % 3], 2.5))
    for i in range(6):
        cx, cy = np.cos(i * np.pi / 3) * 148, np.sin(i * np.pi / 3) * 148
        d = np.minimum(d, np.abs(np.hypot(x - cx, y - cy) - 18) - 2.5)
    return guard(np.maximum(soft(d, 2), np.exp(-np.maximum(d, 0) / 9.0) * 0.4))


def swirl():
    """Three spiral arms for the floor."""
    x, y, r = canvas(512)
    a = np.arctan2(y, x)
    arm = np.cos(3 * a - r / 34.0)
    body = np.clip((arm - 0.55) / 0.45, 0, 1)
    fade = np.clip((r - 30) / 50, 0, 1) * np.clip((240 - r) / 80, 0, 1)
    return guard(body * fade)


def pixel():
    x, y, _ = canvas(256)
    d = np.maximum(np.abs(x), np.abs(y)) - 88
    inner = np.clip(0.72 + 0.28 * soft(np.maximum(np.abs(x + 18), np.abs(y + 18)) - 44, 2), 0, 1)
    return guard(soft(d, 2) * inner)


def zap():
    """A jagged arc running the whole length, for lightning beams."""
    x, y, _ = canvas(256)
    rng = np.random.default_rng(7)
    points = [(0.0, -128.0)]
    for i in range(1, 8):
        points.append((float(rng.uniform(-46, 46)), -128.0 + 32 * i))
    points.append((0.0, 128.0))
    d = np.full(x.shape, 1e9)
    for i in range(len(points) - 1):
        d = np.minimum(d, seg(x, y, points[i], points[i + 1], 7))
    out = np.maximum(soft(d, 2), np.exp(-np.maximum(d, 0) / 14.0) * 0.7)
    out[:, :4], out[:, -4:] = 0, 0
    return out


def wisp():
    """A curling ghost of a streak: smoke, spirit and chakra wraps."""
    x, y, _ = canvas(256)
    out = np.zeros(x.shape)
    for amp, phase, width, weight in ((34, 0.0, 15, 1.0), (20, 2.3, 7, 0.65)):
        k = (y + 112) / 224
        path = amp * np.sin(k * 4.4 + phase) * (0.35 + 0.65 * k)
        taper = np.clip(np.sin(np.pi * np.clip(k, 0, 1)), 0, 1) ** 0.8
        d = np.abs(x - path) - width * taper
        out = np.maximum(out, weight * soft(d, 8) * taper * (np.abs(y) < 112))
    return guard(out)


def flow():
    """Flowing streaks for ribbons (water, sand, energy): tiles along its length."""
    x, y, _ = canvas(256)
    edge = np.clip(1 - np.abs(x) / 118, 0, 1) ** 0.6
    out = np.zeros(x.shape)
    for i, (at, width, waves, amp) in enumerate(((-52, 9, 2, 16), (-8, 14, 1, 22), (40, 7, 3, 12), (70, 4, 2, 8))):
        path = at + amp * np.sin(2 * np.pi * waves * y / 256 + i * 1.9)
        out = np.maximum(out, soft(np.abs(x - path) - width, 7) * (0.7 + 0.3 * np.sin(2 * np.pi * (waves + 1) * y / 256 + i)))
    out = np.clip(out * edge + 0.22 * edge, 0, 1)
    out[:, :4], out[:, -4:] = 0, 0
    return out


def rings():
    """Ripples spreading in the air: distortion around a sphere of power."""
    x, y, r = canvas(512)
    out = np.zeros(r.shape)
    for radius, width, weight in ((226, 7, 1.0), (176, 5, 0.7), (132, 4, 0.5), (96, 3, 0.35)):
        line = np.clip(1 - np.abs(r - radius) / width, 0, 1)
        halo = np.exp(-np.abs(r - radius) / 12.0) * 0.35
        out = np.maximum(out, weight * np.maximum(line, halo))
    return guard(out)


def rock():
    """A broken chunk of rock: an uneven polygon with two lit faces."""
    x, y, _ = canvas(256)
    outline = [(-88, -20), (-40, -86), (34, -70), (92, -24), (70, 52), (8, 90), (-62, 62)]
    d = poly(x, y, outline)
    top = poly(x, y, [(-88, -20), (-40, -86), (34, -70), (10, -6), (-40, 4)])
    side = poly(x, y, [(34, -70), (92, -24), (70, 52), (10, -6)])
    shade = np.where(top < 0, 1.0, np.where(side < 0, 0.62, 0.42))
    return guard(soft(d, 2) * shade)


SINGLES = {
    "mote": mote,
    "spark": spark,
    "flake": flakes,
    "rays": rays,
    "shaft": shaft,
    "disc": disc,
    "bubble": bubble,
    "leaf": leaf,
    "petal": petal,
    "feather": feather,
    "bat": bat,
    "shard": shard,
    "drop": drop,
    "rune": rune,
    "swirl": swirl,
    "pixel": pixel,
    "zap": zap,
    "wisp": wisp,
    "flow": flow,
    "rings": rings,
    "rock": rock,
}


def save(path, alpha):
    rgba = np.full((*alpha.shape, 4), 255, np.uint8)
    rgba[..., 3] = np.round(np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(path, optimize=True)


SHARED = ("slash", "burst", "ring", "puff")


def build():
    for name, effect in FLIPBOOKS.items():
        for layer, alpha in base.frames_for(effect).items():
            if name in SHARED:
                # An invisible mark (1/255): Roblox made no new image for bytes it already holds,
                # and Open-Ro's own copies of the shared shapes are uploaded.
                alpha[10, 10 + len(layer)] = 1 / 255
            save(OUT / f"{name}_{layer}.png", alpha)
    for name, draw in SINGLES.items():
        save(OUT / f"{name}.png", draw())


def preview(color="#8c5aff"):
    """Flipbooks stacked and tinted (six frames each), then the single textures, on dark."""
    tone = np.array([int(color.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)], float)
    tints = {"glow": 0.55, "rim": 0.72, "body": 1.0, "core": 1.6}
    rows = []
    for name in FLIPBOOKS:
        sheet = np.zeros((N * 4, N * 4, 3)) + (30, 34, 52)
        for layer in base.LAYERS:
            file = OUT / f"{name}_{layer}.png"
            if not file.is_file():
                continue
            alpha = np.array(Image.open(file), float)[..., 3:] / 255
            k = tints[layer]
            tint = tone + (255 - tone) * min(1.0, k - 1) if k > 1 else tone * k
            sheet = sheet * (1 - alpha) + tint * alpha
        picks = [sheet[(i // 4) * N : (i // 4 + 1) * N, (i % 4) * N : (i % 4 + 1) * N] for i in (1, 3, 5, 7, 10, 13)]
        rows.append(np.hstack(picks))
    singles = []
    for name in SINGLES:
        alpha = np.array(Image.open(OUT / f"{name}.png").resize((N, N)), float)[..., 3:] / 255
        singles.append(np.zeros((N, N, 3)) + (30, 34, 52) + (tone - (30, 34, 52)) * alpha)
    while len(singles) % 6:
        singles.append(np.zeros((N, N, 3)) + (30, 34, 52))
    for i in range(0, len(singles), 6):
        rows.append(np.hstack(singles[i : i + 6]))
    Image.fromarray(np.vstack(rows).astype(np.uint8)).save(OUT / "preview.png")


def frames_for(effect):
    """base.frames for any set of layers: 16 frames left to right, top to bottom, soft at the edges."""
    y, x = np.mgrid[0:N, 0:N] + 0.5 - N / 2
    r, a = np.hypot(x, y), np.arctan2(y, x)
    window = soft(np.maximum(np.abs(x), np.abs(y)) - (N / 2 - 9), 6)
    sheets = {}
    for i in range(16):
        for layer, cover in effect(r, a, (i + 0.5) / 16).items():
            sheet = sheets.setdefault(layer, np.zeros((N * 4, N * 4)))
            row, col = divmod(i, 4)
            cover = cover * window
            cover[:4], cover[-4:], cover[:, :4], cover[:, -4:] = 0, 0, 0, 0
            sheet[row * N : (row + 1) * N, col * N : (col + 1) * N] = cover
    return sheets


base.frames_for = frames_for

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: aura_textures.py <out_dir>")
    OUT = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    build()
    preview()
    print(f"wrote {len(list(OUT.glob('*.png'))) - 1} textures and preview.png to {OUT}")
