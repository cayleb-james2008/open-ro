#!/usr/bin/env python3
"""Draw an original test reference sheet ("Moss Scout") for the voxel workflow.

It stands in for the sheet the owner's image tool makes: front, side and back views
on one white canvas, soft edges, light shading and noise, and a text label under
each view (the cutter has to ignore labels). The character is original, made only to
test the pipeline; it is not anyone's IP.

  python3 scripts/voxel_testsheet.py out/moss-scout-sheet.png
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


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "moss-scout-sheet.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    make_sheet().save(out)
    print(out)
