#!/usr/bin/env python3
"""Draw original test reference sheets (Moss Scout, Ember Warden, Glowcap) for the voxel workflow.

It stands in for the sheet the owner's image tool makes: front, side and back views
on one white canvas, soft edges, light shading and noise, and a text label under
each view (the cutter has to ignore labels). The character is original, made only to
test the pipeline; it is not anyone's IP.

  python3 scripts/voxel_testsheet.py out/moss-scout-sheet.png
  python3 scripts/voxel_testsheet.py out/ember-warden-sheet.png --character ember-warden
  python3 scripts/voxel_testsheet.py out/glowcap-sheet.png --character glowcap
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

U = 9  # pixels per design unit in the final sheet
SS = 4  # supersampling for soft edges

SKIN = (236, 190, 150)
HAIR = (92, 58, 38)
TUNIC = (70, 140, 80)
SLEEVE = (58, 118, 68)
BELT = (120, 78, 40)
PANTS = (70, 72, 86)
BOOT = (104, 64, 36)
EYE = (28, 24, 30)
PACK = (226, 128, 46)
STRAP = (150, 90, 40)


def _views():
    """Each view: list of (rect, colour) in design units, x right, z up from the feet."""
    legs = [((-7, 0, -2, 5), BOOT), ((2, 0, 7, 5), BOOT), ((-7, 5, -2, 18), PANTS), ((2, 5, 7, 18), PANTS)]
    torso = [((-9, 18, 9, 38), TUNIC), ((-9, 20, 9, 22), BELT)]
    arms = [((-14, 20, -9, 30), SKIN), ((9, 20, 14, 30), SKIN), ((-14, 30, -9, 37), SLEEVE), ((9, 30, 14, 37), SLEEVE)]
    head = [((-3, 38, 3, 40), SKIN), ((-9, 40, 9, 56), SKIN), ((-10, 52, 10, 60), HAIR)]
    front = legs + torso + arms + head + [((-6, 46, -3, 50), EYE), ((3, 46, 6, 50), EYE), ((-2, 43, 2, 44), (180, 90, 80)),
                                          ((-8, 24, -5, 36), STRAP), ((5, 24, 8, 36), STRAP)]
    back = legs + torso + arms + head + [((-10, 42, 10, 60), HAIR), ((-7, 22, 7, 36), PACK), ((-5, 30, 5, 32), STRAP)]
    # side view: character faces image-left, x here is depth (front = negative)
    side = [((-4, 0, 5, 5), BOOT), ((-3, 5, 3, 18), PANTS), ((-5, 18, 5, 38), TUNIC), ((-5, 20, 5, 22), BELT),
            ((5, 22, 10, 36), PACK), ((-2, 20, 2, 30), SKIN), ((-2, 30, 2, 37), SLEEVE),
            ((-2, 38, 2, 40), SKIN), ((-8, 40, 8, 56), SKIN), ((-8, 52, 9, 60), HAIR), ((-2, 42, 9, 56), HAIR),
            ((-7, 46, -5, 50), EYE)]
    return [("FRONT", front), ("SIDE", side), ("BACK", back)]


def make_sheet(seed: int = 7) -> Image.Image:
    rnd = random.Random(seed)
    view_w, view_h = 34 * U, 66 * U
    W, H = (view_w * 3 + U * 12), view_h + U * 12
    big = Image.new("RGB", (W * SS, H * SS), (250, 250, 248))
    d = ImageDraw.Draw(big)
    for i, (label, rects) in enumerate(_views()):
        ox = (U * 4 + i * (view_w + U * 2) + view_w // 2) * SS
        base = (U * 3 + view_h - U * 2) * SS
        for (x0, z0, x1, z1), col in rects:
            # light top-down shading, like a painted sheet
            shade = 1.0 + 0.04 * (z1 - 30) / 30
            c = tuple(max(0, min(255, int(v * shade))) for v in col)
            d.rectangle([ox + x0 * U * SS, base - z1 * U * SS, ox + x1 * U * SS - 1, base - z0 * U * SS - 1], fill=c)
        d.text((ox - 14 * SS, base + U * 3 * SS), label, fill=(120, 120, 120), font_size=11 * SS)
    img = big.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
    px = img.load()
    for y in range(H):
        for x in range(W):
            r, g, b = px[x, y]
            n = rnd.randint(-5, 5)
            px[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)))
    return img


# --------------------------------------------------------------------------- Ember Warden
# A second, more detailed original test character: a hooded warden in a crimson robe with
# steel pauldrons, gold trim, glowing eyes under the hood and a staff with a glowing ember
# crystal. Painted with three tones per shape (light from the upper left) so the voxel
# route has real shading, small details and glow to keep. Not anyone's IP.

def _tones(base, dark=0.68, light=1.28):
    return (tuple(int(min(255, c * light)) for c in base), base, tuple(int(c * dark) for c in base))


ROBE = _tones((150, 32, 40))
TRIM = ((250, 214, 120), (222, 170, 60), (160, 108, 30))
STEEL = _tones((150, 158, 172), 0.66, 1.38)
LEATHER = _tones((96, 58, 36))
PANTS2 = _tones((56, 50, 64))
WOOD = _tones((120, 78, 44))
HOOD_IN = ((40, 24, 32),) * 3
EYE_GLOW = ((255, 132, 40),) * 3
CRYSTAL = ((255, 240, 190), (255, 128, 36), (240, 96, 24))
GLOVE = _tones((70, 44, 34))

GLOW_COLORS = ["#ff8428", "#fff0be", "#f06018"]  # eyes and crystal: pass to carve --glow


def _warden_views():
    """(kind, geometry, tones, light) per shape, design units: x right, z up from the feet.

    kind 'poly' takes a point list, 'ellipse' a box (x0, z0, x1, z1). light 'l' = lit from the
    left of the picture, 'r' from the right (the back view is mirrored).
    """
    def mirror(shapes):
        out = []
        for kind, g, t, lt in shapes:
            if kind == "poly":
                out.append((kind, [(-x, z) for x, z in g], t, "l"))
            else:
                x0, z0, x1, z1 = g
                out.append((kind, (-x1, z0, -x0, z1), t, "l"))
        return out

    boots = [("poly", [(-7.5, 0), (-1.5, 0), (-2, 7), (-7, 7)], LEATHER, "l"),
             ("poly", [(1.5, 0), (7.5, 0), (7, 7), (2, 7)], LEATHER, "l"),
             ("poly", [(-7.5, 6), (-1.5, 6), (-1.5, 8), (-7.5, 8)], TRIM, "l"),
             ("poly", [(1.5, 6), (7.5, 6), (7.5, 8), (1.5, 8)], TRIM, "l")]
    legs = [("poly", [(-6.5, 8), (-2, 8), (-2, 14), (-6.5, 14)], PANTS2, "l"),
            ("poly", [(2, 8), (6.5, 8), (6.5, 14), (2, 14)], PANTS2, "l")]
    robe = [("poly", [(-10, 13), (10, 13), (8, 30), (-8, 30)], ROBE, "l"),
            ("poly", [(-8, 28), (8, 28), (8, 41), (-8, 41)], ROBE, "l")]
    staff = [("poly", [(-12.8, 1), (-11.4, 1), (-11.4, 60), (-12.8, 60)], WOOD, "l"),
             ("poly", [(-13.6, 57), (-10.6, 57), (-10.6, 59), (-13.6, 59)], TRIM, "l"),
             ("poly", [(-12.1, 58.5), (-9.8, 62.5), (-12.1, 68), (-14.4, 62.5)], CRYSTAL, "l")]
    arms = [("poly", [(-13.5, 24), (-8.5, 24), (-8.5, 40), (-13.5, 40)], ROBE, "l"),
            ("poly", [(8.5, 24), (13.5, 24), (13.5, 40), (8.5, 40)], ROBE, "l"),
            ("poly", [(-14, 23), (-8, 23), (-8, 26), (-14, 26)], TRIM, "l"),
            ("poly", [(8, 23), (14, 23), (14, 26), (8, 26)], TRIM, "l"),
            ("poly", [(-13.8, 17), (-8.6, 17), (-8.6, 23), (-13.8, 23)], GLOVE, "l"),
            ("poly", [(8.6, 17), (13.8, 17), (13.8, 23), (8.6, 23)], GLOVE, "l")]
    pauldrons = [("ellipse", (-15, 36, -5, 44), STEEL, "l"), ("ellipse", (5, 36, 15, 44), STEEL, "l")]
    hood = [("poly", [(-7.5, 40), (7.5, 40), (8, 50), (5, 57), (0, 60), (-5, 57), (-8, 50)], ROBE, "l")]
    front = (boots + legs + robe
             + [("poly", [(-1.6, 13), (1.6, 13), (1.6, 41), (-1.6, 41)], TRIM, "l"),
                ("poly", [(-8, 24), (8, 24), (8, 27), (-8, 27)], LEATHER, "l"),
                ("poly", [(-2, 23.5), (2, 23.5), (2, 27.5), (-2, 27.5)], TRIM, "l"),
                ("poly", [(-7, 29), (7, 29), (6, 39), (-6, 39)], STEEL, "l"),
                ("poly", [(-1, 31), (1, 31), (1, 37), (-1, 37)], TRIM, "l")]
             + arms + pauldrons + hood
             + [("poly", [(-4.5, 44), (4.5, 44), (5, 50), (3, 54), (-3, 54), (-5, 50)], HOOD_IN, "l"),
                ("poly", [(-3.4, 48), (-1.4, 48), (-1.4, 49.6), (-3.4, 49.6)], EYE_GLOW, "l"),
                ("poly", [(1.4, 48), (3.4, 48), (3.4, 49.6), (1.4, 49.6)], EYE_GLOW, "l")]
             + staff)
    back = (boots + legs + robe
            + [("poly", [(-8, 24), (8, 24), (8, 27), (-8, 27)], LEATHER, "r"),
               ("ellipse", (-3.5, 30, 3.5, 37), TRIM, "r"),
               ("ellipse", (-2, 31.5, 2, 35.5), ROBE, "r")]
            + arms + pauldrons + hood
            + [("poly", [(-0.6, 42), (0.6, 42), (0.6, 58), (-0.6, 58)], TRIM, "r")]
            + mirror(staff))
    back = [(k, g, t, "r" if lt == "l" else lt) for k, g, t, lt in back]
    # side: faces image-left, x is depth with the front negative
    side = [("poly", [(-5, 0), (5, 0), (4, 7), (-3, 7)], LEATHER, "l"),
            ("poly", [(-3.5, 6), (4.5, 6), (4.5, 8), (-3.5, 8)], TRIM, "l"),
            ("poly", [(-3, 8), (3, 8), (3, 14), (-3, 14)], PANTS2, "l"),
            ("poly", [(-6.5, 13), (6.5, 13), (5, 30), (-5, 30)], ROBE, "l"),
            ("poly", [(-5, 28), (5, 28), (5, 41), (-5, 41)], ROBE, "l"),
            ("poly", [(-5.4, 24), (5.4, 24), (5.4, 27), (-5.4, 27)], LEATHER, "l"),
            ("poly", [(-5.6, 29), (-3, 29), (-3, 39), (-5.6, 39)], STEEL, "l"),
            ("poly", [(-2.4, 24), (2.4, 24), (2.4, 40), (-2.4, 40)], ROBE, "l"),
            ("poly", [(-2.8, 23), (2.8, 23), (2.8, 26), (-2.8, 26)], TRIM, "l"),
            ("poly", [(-2.4, 17), (2.4, 17), (2.4, 23), (-2.4, 23)], GLOVE, "l"),
            ("ellipse", (-5.5, 36, 5.5, 44), STEEL, "l"),
            ("poly", [(-6.5, 40), (5, 40), (7.5, 47), (6, 56), (1, 60), (-4, 58), (-7, 52)], ROBE, "l"),
            ("poly", [(-7, 44), (-4.5, 44), (-4, 54), (-6.6, 52)], HOOD_IN, "l"),
            ("poly", [(-6.8, 48), (-5.4, 48), (-5.4, 49.6), (-6.8, 49.6)], EYE_GLOW, "l"),
            ("poly", [(-0.7, 1), (0.7, 1), (0.7, 60), (-0.7, 60)], WOOD, "l"),
            ("poly", [(-1.5, 57), (1.5, 57), (1.5, 59), (-1.5, 59)], TRIM, "l"),
            ("poly", [(0, 58.5), (2.3, 62.5), (0, 68), (-2.3, 62.5)], CRYSTAL, "l")]
    return [("FRONT", front), ("SIDE", side), ("BACK", back)]


def make_warden_sheet(seed: int = 11) -> Image.Image:
    return _paint_sheet(_warden_views(), seed)


def _paint_sheet(views, seed: int) -> Image.Image:
    """Paint shaded views (kind, geometry, tones, light) side by side on one white sheet."""
    import numpy as np

    rnd = random.Random(seed)
    u = 8
    view_w, view_h = 36 * u, 74 * u
    W, H = view_w * 3 + u * 12, view_h + u * 12
    S = SS
    canvas = np.full((H * S, W * S, 3), 250.0)
    for i, (label, shapes) in enumerate(views):
        ox = (u * 4 + i * (view_w + u * 2) + view_w // 2) * S
        base = (u * 3 + view_h - u * 2) * S

        def P(x, z):
            return (ox + x * u * S, base - z * u * S)

        for kind, g, (hi, mid, lo), lt in shapes:
            m = Image.new("L", (W * S, H * S), 0)
            d = ImageDraw.Draw(m)
            if kind == "poly":
                d.polygon([P(x, z) for x, z in g], fill=255)
            else:
                x0, z0, x1, z1 = g
                (a, b), (c, e) = P(x0, z1), P(x1, z0)
                d.ellipse([a, b, c, e], fill=255)
            mk = np.asarray(m) > 127
            ys, xs = np.nonzero(mk)
            if not len(xs):
                continue
            uu = (xs - xs.min()) / max(1, xs.max() - xs.min())
            if lt == "r":
                uu = 1 - uu
            vv = (ys.max() - ys) / max(1, ys.max() - ys.min())  # 0 at the bottom
            tone = np.where((uu < 0.24) & (vv > 0.25), 0, np.where((uu > 0.7) | (vv < 0.12), 2, 1))
            cols = np.array([hi, mid, lo], dtype=float)
            canvas[ys, xs] = cols[tone]
    img = Image.fromarray(np.uint8(canvas.clip(0, 255)), "RGB")
    d = ImageDraw.Draw(img)
    for i, (label, _) in enumerate(views):
        ox = (u * 4 + i * (view_w + u * 2) + view_w // 2) * S
        base = (u * 3 + view_h - u * 2) * S
        d.text((ox - 14 * S, base + u * 3 * S), label, fill=(120, 120, 120), font_size=11 * S)
    img = img.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.5))
    a = np.asarray(img).astype(int)
    a = a + np.array([[rnd.randint(-4, 4) for _ in range(W)] for _ in range(H)])[..., None]
    return Image.fromarray(np.uint8(a.clip(0, 255)), "RGB")


# --------------------------------------------------------------------------- Glowcap Wanderer
# A third original test character with a different build: a short wanderer under a huge
# mushroom cap (wider than the shoulders) with glowing spots, a scarf, a satchel on the back
# and a glowing lantern hanging from the left hand. Arms hang free of the body and nothing
# needs a parts file, so it tests the route with no hand fixes. Not anyone's IP.

CAP = _tones((74, 52, 140))
GILL = _tones((176, 150, 196))
SPOT = ((120, 250, 240),) * 3
STEM = _tones((236, 222, 196))
EYE2 = ((34, 28, 44),) * 3
TUNIC2 = _tones((84, 120, 70))
SCARF = _tones((222, 120, 48))
BELT2 = _tones((90, 60, 40))
IRON = _tones((60, 62, 72))
FLAME = ((255, 226, 110),) * 3
BAG = _tones((150, 104, 62))

GLOWCAP_GLOW = ["#78faf0", "#ffe26e"]  # cap spots and lantern: pass to carve --glow


def _glowcap_views():
    def dome(x0, x1, zb, zt, n=24):
        import math
        cx, rx, rz = (x0 + x1) / 2, (x1 - x0) / 2, zt - zb
        return [(cx - rx * math.cos(math.pi * i / n), zb + rz * math.sin(math.pi * i / n)) for i in range(n + 1)]

    def spot(x, z, r=1.7):
        return ("ellipse", (x - r, z - r, x + r, z + r), SPOT, "l")

    boots = [("poly", [(-7, 0), (-1.5, 0), (-1.5, 5), (-7, 5)], BELT2, "l"),
             ("poly", [(1.5, 0), (7, 0), (7, 5), (1.5, 5)], BELT2, "l")]
    legs = [("poly", [(-6.5, 5), (-2, 5), (-2, 13), (-6.5, 13)], IRON, "l"),
            ("poly", [(2, 5), (6.5, 5), (6.5, 13), (2, 13)], IRON, "l")]
    body = [("poly", [(-8, 12), (8, 12), (8, 33), (-8, 33)], TUNIC2, "l"),
            ("poly", [(-8, 18), (8, 18), (8, 20.5), (-8, 20.5)], BELT2, "l")]
    arms = [("poly", [(-13.5, 18), (-9.5, 18), (-9.5, 32), (-13.5, 32)], TUNIC2, "l"),
            ("poly", [(9.5, 18), (13.5, 18), (13.5, 32), (9.5, 32)], TUNIC2, "l"),
            ("poly", [(-13.5, 14), (-9.5, 14), (-9.5, 18), (-13.5, 18)], STEM, "l"),
            ("poly", [(9.5, 14), (13.5, 14), (13.5, 18), (9.5, 18)], STEM, "l")]
    lantern = [("poly", [(9.8, 4), (13.2, 4), (13.2, 14), (9.8, 14)], IRON, "l"),
               ("poly", [(10.4, 6), (12.6, 6), (12.6, 11.5), (10.4, 11.5)], FLAME, "l")]
    scarf = [("poly", [(-8.6, 29.5), (8.6, 29.5), (8.6, 33.5), (-8.6, 33.5)], SCARF, "l")]
    face = [("poly", [(-5.5, 32), (5.5, 32), (5.5, 43), (-5.5, 43)], STEM, "l")]
    cap = [("poly", dome(-15, 15, 43, 62), CAP, "l"),
           ("poly", [(-14, 41.5), (14, 41.5), (15, 43.5), (-15, 43.5)], GILL, "l")]
    front = (boots + legs + body + arms + lantern + scarf
             + [("poly", [(4, 30), (7, 30), (7, 24), (4, 24)], SCARF, "l"),
                ("poly", [(-6.5, 14), (-2.5, 14), (-2.5, 18), (-6.5, 18)], BAG, "l")]
             + face + [("poly", [(-3.6, 36), (-1.6, 36), (-1.6, 39), (-3.6, 39)], EYE2, "l"),
                       ("poly", [(1.6, 36), (3.6, 36), (3.6, 39), (1.6, 39)], EYE2, "l")]
             + cap + [spot(-8, 50), spot(3, 56, 2.0), spot(9.5, 48), spot(-2.5, 47, 1.4), spot(-10.5, 45.5, 1.2)])
    mirror_lantern = [("poly", [(-13.2, 4), (-9.8, 4), (-9.8, 14), (-13.2, 14)], IRON, "r"),
                      ("poly", [(-12.6, 6), (-10.4, 6), (-10.4, 11.5), (-12.6, 11.5)], FLAME, "r")]
    back = (boots + legs + body + arms + scarf
            + [("poly", [(-5.5, 20.5), (5.5, 20.5), (5.5, 30), (-5.5, 30)], BAG, "r"),
               ("poly", [(-5.5, 27), (5.5, 27), (5.5, 28.5), (-5.5, 28.5)], BELT2, "r")]
            + face + cap + [spot(7, 51), spot(-4, 56, 2.0), spot(-10, 47), spot(2, 46, 1.4)]
            + mirror_lantern)
    back = [(k, g, t, "r") for k, g, t, _ in back]
    side = [("poly", [(-5, 0), (4, 0), (4, 5), (-5, 5)], BELT2, "l"),
            ("poly", [(-3, 5), (3, 5), (3, 13), (-3, 13)], IRON, "l"),
            ("poly", [(-5, 12), (5, 12), (5, 33), (-5, 33)], TUNIC2, "l"),
            ("poly", [(-5.2, 18), (5.2, 18), (5.2, 20.5), (-5.2, 20.5)], BELT2, "l"),
            ("poly", [(5, 20.5), (8.5, 20.5), (8.5, 30), (5, 30)], BAG, "l"),
            ("poly", [(-5.6, 29.5), (5.6, 29.5), (5.6, 33.5), (-5.6, 33.5)], SCARF, "l"),
            ("poly", [(-2, 18), (2, 18), (2, 32), (-2, 32)], TUNIC2, "l"),
            ("poly", [(-2, 14), (2, 14), (2, 18), (-2, 18)], STEM, "l"),
            ("poly", [(-1.7, 4), (1.7, 4), (1.7, 14), (-1.7, 14)], IRON, "l"),
            ("poly", [(-1.1, 6), (1.1, 6), (1.1, 11.5), (-1.1, 11.5)], FLAME, "l"),
            ("poly", [(-4.5, 32), (4.5, 32), (4.5, 43), (-4.5, 43)], STEM, "l"),
            ("poly", [(-4.5, 36), (-3, 36), (-3, 39), (-4.5, 39)], EYE2, "l"),
            ("poly", dome(-14, 14, 43, 62), CAP, "l"),
            ("poly", [(-13, 41.5), (13, 41.5), (14, 43.5), (-14, 43.5)], GILL, "l"),
            spot(-7, 51), spot(5, 55, 2.0), spot(9, 47)]
    return [("FRONT", front), ("SIDE", side), ("BACK", back)]


def make_glowcap_sheet(seed: int = 23) -> Image.Image:
    return _paint_sheet(_glowcap_views(), seed)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="draw an original test reference sheet")
    ap.add_argument("out", nargs="?", default="moss-scout-sheet.png")
    ap.add_argument("--character", choices=["moss-scout", "ember-warden", "glowcap"], default="moss-scout")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    {"moss-scout": make_sheet, "ember-warden": make_warden_sheet, "glowcap": make_glowcap_sheet}[args.character]().save(out)
    print(out)
