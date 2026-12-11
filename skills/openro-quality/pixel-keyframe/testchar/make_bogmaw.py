"""Bogmaw: an original test creature (a squat swamp toad-brute in a rope belt and loincloth),
drawn in code so effects can be tuned and proved without touching any game's cast.

    python3 make_bogmaw.py OUT_DIR

writes rest / attack_windup / attack_impact keys at 224x224 (drawn on a 2 px grid, like a
4x4 reference sheet cell), plus palette.json and keys.json, ready for
`pixel_keyframe.py animate OUT_DIR --recipe ...`. Not game art: only a test bench."""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

S = 224           # canvas pixels
U = 2             # canvas pixels per drawing unit (shapes are placed on a 112-unit plan)
GROUND = 86
OUT = (24, 20, 26)
SKIN = [(46, 72, 44), (74, 110, 58), (110, 148, 74), (150, 182, 100)]
BELLY = [(150, 150, 96), (186, 184, 124), (214, 210, 152)]
MOUTH = (70, 22, 34)
TONGUE = (170, 70, 84)
TEETH = (238, 226, 192)
EYE = [(200, 150, 40), (246, 206, 80)]
PUPIL = (30, 22, 20)
CLOTH = [(70, 46, 30), (106, 72, 44), (140, 100, 62)]
CLAW = (150, 140, 112)

Y, X = np.mgrid[0:S, 0:S].astype(float) / U


def rot(px, py, deg, cx, cy):
    a = math.radians(deg)
    dx, dy = px - cx, py - cy
    return cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)


def frame(deg, cx, cy, ox=0.0, oy=0.0):
    """Coordinates of the part's own (unrotated) drawing for every canvas pixel."""
    a = math.radians(-deg)
    dx, dy = X - cx - ox, Y - cy - oy
    return cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)


def ell(x, y, cx, cy, rx, ry):
    return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1


def seg(x, y, ax, ay, bx, by, r):
    vx, vy = bx - ax, by - ay
    t = np.clip(((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy), 0, 1)
    return (x - ax - t * vx) ** 2 + (y - ay - t * vy) ** 2 <= r * r


def tri(x, y, p):
    (x1, y1), (x2, y2), (x3, y3) = p
    d = lambda ax, ay, bx, by: (x - bx) * (ay - by) - (ax - bx) * (y - by)
    a, b, c = d(x1, y1, x2, y2), d(x2, y2, x3, y3), d(x3, y3, x1, y1)
    return ~(((a < 0) | (b < 0) | (c < 0)) & ((a > 0) | (b > 0) | (c > 0)))


def sh(m, dy, dx):
    dy, dx = dy * U, dx * U
    o = np.zeros_like(m)
    ys = slice(max(dy, 0), S + min(dy, 0)); yd = slice(max(-dy, 0), S + min(-dy, 0))
    xs = slice(max(dx, 0), S + min(dx, 0)); xd = slice(max(-dx, 0), S + min(-dx, 0))
    o[ys, xs] = m[yd, xd]
    return o


def shade(img, m, ramp):
    """Light from the upper left: rim highlight, mid body, shadow on the lower right."""
    n = len(ramp)
    img[m] = ramp[n - 2] if n > 2 else ramp[-1]
    dark = m & ~sh(m, -3, -2)          # lower-right band
    img[dark] = ramp[0 if n > 2 else 0]
    mid = m & ~sh(m, -2, -1) & ~dark
    img[mid] = ramp[1] if n > 3 else ramp[0]
    lit = m & ~sh(m, 2, 2)
    img[lit] = ramp[-1]


def outline(img, alpha, m):
    edge = m & ~(sh(m, 1, 0) & sh(m, -1, 0) & sh(m, 0, 1) & sh(m, 0, -1))
    img[edge] = OUT
    alpha |= m


def pose(lean, mouth, arm, crouch, reach, back_leg):
    img = np.zeros((S, S, 3), np.uint8)
    al = np.zeros((S, S), bool)
    hipx, hipy = 58, 72 + crouch
    # legs stay planted: back leg, front leg
    bl = seg(X, Y, hipx + 8, hipy, hipx + 12 + back_leg, GROUND - 3, 5.5) | ell(X, Y, hipx + 12 + back_leg, GROUND - 2, 8, 3.5)
    fl = seg(X, Y, hipx - 8, hipy, hipx - 12, GROUND - 3, 6) | ell(X, Y, hipx - 15, GROUND - 2, 9, 3.5)
    for m in (bl, fl):
        shade(img, m, SKIN)
        outline(img, al, m)
    # upper body leans about the hip
    x, y = frame(lean, hipx, hipy, -reach, 0)
    body = ell(x, y, 58, 56 + crouch, 21, 19)
    head = ell(x, y, 42, 41 + crouch, 19, 12.5) | ell(x, y, 38, 45 + crouch + mouth * 0.5, 15, 7 + mouth * 0.35)
    bump = ell(x, y, 39, 31 + crouch, 5.5, 5) | ell(x, y, 52, 31 + crouch, 5.5, 5)
    shade(img, body, SKIN)
    outline(img, al, body)
    belly = ell(x, y, 50, 61 + crouch, 12, 11) & body
    shade(img, belly & ~sh(belly, 0, 0) | belly, BELLY)
    shade(img, head | bump, SKIN)
    outline(img, al, head | bump)
    # eyes on the bumps
    for ex in (39, 52):
        e = ell(x, y, ex, 30 + crouch, 3, 2.6)
        img[e] = EYE[1]
        img[e & ~sh(e, -1, 0)] = EYE[0]
        img[ell(x, y, ex - 0.8, 30.5 + crouch, 1.1, 1.6)] = PUPIL
    # warts
    for wx, wy in ((62, 44), (70, 52), (66, 62), (48, 38)):
        img[ell(x, y, wx, wy + crouch, 1.3, 1.1) & body] = SKIN[0]
    # mouth: a wide slit that opens into a maw with two rows of teeth
    my = 46 + crouch
    lip_y = my - 1
    jaw = mouth
    gape = (x > 24) & (x < 50) & (y > lip_y - 0.6 * jaw - 0.8) & (y < lip_y + jaw + 0.8)
    gape &= head
    gape &= ell(x, y, 33, lip_y + jaw * 0.25, 13 + jaw * 0.3, 1.2 + jaw * 0.75)
    img[gape] = MOUTH
    if jaw > 2:
        img[gape & ell(x, y, 35, lip_y + jaw * 0.8, 7, 1.6)] = TONGUE
    teeth = np.zeros((S, S), bool)
    for tx in (26, 30, 34, 38, 42):
        top = lip_y - 0.75 * jaw * 0.5
        teeth |= tri(x, y, [(tx - 1.4, top - 0.6), (tx + 1.4, top - 0.6), (tx, top + 2.4 + 0.15 * jaw)])
        bot = lip_y + jaw * 0.95
        teeth |= tri(x, y, [(tx + 0.6, bot + 0.6), (tx + 3.2, bot + 0.6), (tx + 1.9, bot - 2.2 - 0.15 * jaw)])
    teeth &= head
    img[teeth] = TEETH
    # rope belt and loincloth (keeps it covered)
    belt = (np.abs(y - (68 + crouch) - 0.18 * (x - 58)) < 2.2) & body
    shade(img, belt, CLOTH)
    img[belt & (((x.astype(int) + y.astype(int)) % 3) == 0)] = CLOTH[0]
    flap = tri(x, y, [(40, 68 + crouch), (60, 69 + crouch), (49, 82 + crouch)])
    shade(img, flap, CLOTH)
    outline(img, al, flap)
    al |= belt
    # front arm, with three claws
    sx, sy = 46, 56 + crouch
    hx, hy = sx + arm[0], sy + arm[1]
    a = seg(x, y, sx, sy, hx, hy, 4.2)
    shade(img, a, SKIN)
    outline(img, al, a)
    ang = math.atan2(hy - sy, hx - sx)
    for k in (-0.5, 0, 0.5):
        c = seg(x, y, hx, hy, hx + 5 * math.cos(ang + k), hy + 5 * math.sin(ang + k), 1.1)
        img[c] = CLAW
        al |= c
    big = np.zeros((S, S, 4), np.uint8)
    big[..., :3] = img
    big[..., 3] = np.where(al, 255, 0)
    return big


POSES = {
    "rest": dict(lean=0, mouth=0, arm=(-9, 11), crouch=0, reach=0, back_leg=0),
    "attack_windup": dict(lean=22, mouth=3, arm=(9, 5), crouch=-2, reach=5, back_leg=-2),
    "attack_impact": dict(lean=-22, mouth=9, arm=(-17, 3), crouch=5, reach=-7, back_leg=7),
}


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cols = set()
    cells = {}
    for name, p in POSES.items():
        arr = pose(**p)
        Image.fromarray(arr, "RGBA").save(out / f"{name}.png")
        op = arr[..., 3] > 0
        cols |= {tuple(c) for c in arr[op][:, :3].tolist()}
        ys = np.nonzero(op.any(1))[0]
        cells[name] = {"height": int(ys.max() - ys.min() + 1), "area": int(op.sum()), "problems": []}
    (out / "palette.json").write_text(json.dumps({"colours": sorted(cols)}, indent=1))
    (out / "keys.json").write_text(json.dumps({"pass": True, "rest": "rest", "keys": list(POSES),
        "size": [S, S], "pad": 32, "groundRow": U * GROUND, "pixelStep": 2.0,
        "colours": len(cols), "cells": cells, "testCharacter": "Bogmaw (original, code-drawn)"}, indent=1))
    print(json.dumps({"out": str(out), "keys": list(POSES), "colours": len(cols)}))


if __name__ == "__main__":
    main(sys.argv[1])
