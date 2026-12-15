#!/usr/bin/env python3
"""Reusable TerKungTH-style Roblox 4x4 VFX flipbook & particle mask generator for Open-Ro games.

Usage:
  python3 ~/Work/projects/open-ro/scripts/vfx_flipbook_forge.py --out-dir assets/meshes/vfx_tex
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TILE = 256
GRID = 4
SHEET = TILE * GRID  # 1024x1024 for Enum.ParticleFlipbookLayout.Grid4x4


def _grid_sheet() -> Image.Image:
    return Image.new("RGBA", (SHEET, SHEET), (0, 0, 0, 0))


def _paste_tile(sheet: Image.Image, tile: Image.Image, idx: int) -> None:
    r, c = divmod(idx, GRID)
    sheet.paste(tile, (c * TILE, r * TILE), tile)


def _clamp_u8(v: float) -> int:
    return 0 if v < 0 else (255 if v > 255 else int(v))


def build_slash_4x4() -> Image.Image:
    """4x4 animated sweeping anime crescent slash arc (16 frames)."""
    sheet = _grid_sheet()
    cx = cy = TILE * 0.5
    for idx in range(16):
        t = idx / 15.0
        tile = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
        px = tile.load()
        head = -math.pi * 0.85 + t * math.pi * 2.15
        tail = head - (math.pi * 1.15 * (1.0 - 0.55 * t))
        fade = 1.0 - max(0.0, (t - 0.55) / 0.45) * 0.85
        r_mid = TILE * (0.34 + 0.05 * t)
        for y in range(TILE):
            dy = y - cy
            for x in range(TILE):
                dx = x - cx
                r = math.hypot(dx, dy)
                if r < TILE * 0.16 or r > TILE * 0.48:
                    continue
                ang = math.atan2(dy, dx)
                diff = (head - ang) % (2.0 * math.pi)
                arc_len = head - tail
                if diff > arc_len:
                    continue
                u = diff / max(0.05, arc_len)
                taper = math.sin(u * math.pi) ** 0.72 * (1.0 - 0.35 * u)
                half_w = TILE * (0.015 + 0.075 * taper * (1.0 - 0.35 * t))
                dist_r = abs(r - r_mid)
                if dist_r > half_w:
                    continue
                radial = max(0.0, 1.0 - (dist_r / max(1.0, half_w)) ** 1.6)
                jagged = 0.86 + 0.14 * math.sin(ang * 14.0 + idx * 1.3)
                alpha = _clamp_u8(255.0 * radial * taper * fade * jagged)
                if alpha > 0:
                    px[x, y] = (255, 255, 255, alpha)
        _paste_tile(sheet, tile, idx)
    return sheet


def build_ring_4x4() -> Image.Image:
    """4x4 expanding jagged shockwave ring + radial rays (16 frames)."""
    sheet = _grid_sheet()
    cx = cy = TILE * 0.5
    for idx in range(16):
        t = idx / 15.0
        tile = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
        px = tile.load()
        r_ring = TILE * (0.10 + 0.36 * (t ** 0.68))
        half_w = TILE * (0.085 * (1.0 - 0.75 * t) + 0.012)
        fade = 1.0 - (t ** 1.45) * 0.92
        for y in range(TILE):
            dy = y - cy
            for x in range(TILE):
                dx = x - cx
                r = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                spikes = math.sin(ang * 12.0 + idx * 0.4) * 5.5 * (1.0 - 0.5 * t)
                dist = abs(r - (r_ring + spikes))
                ring_v = max(0.0, 1.0 - dist / max(2.0, half_w)) ** 1.4
                spoke = max(0.0, math.cos(ang * 8.0 + idx * 0.25)) ** 6
                spoke_band = max(0.0, 1.0 - abs(r - r_ring) / (TILE * 0.14)) * spoke * 0.7
                a = _clamp_u8(255.0 * min(1.0, (ring_v + spoke_band) * fade))
                if a > 0:
                    px[x, y] = (255, 255, 255, a)
        _paste_tile(sheet, tile, idx)
    return sheet


def build_flame_wisp_4x4() -> Image.Image:
    """4x4 stylized rising anime flame / chakra aura tongue (16 frames)."""
    sheet = _grid_sheet()
    cx = TILE * 0.5
    for idx in range(16):
        phase = (idx / 16.0) * 2.0 * math.pi
        tile = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
        px = tile.load()
        for y in range(TILE):
            ny = 1.0 - (y / (TILE - 1))
            if ny < 0.04 or ny > 0.96:
                continue
            wobble = math.sin(ny * 7.2 - phase) * (TILE * 0.11 * ny) + math.sin(ny * 13.0 + phase) * (TILE * 0.04)
            width = TILE * (0.28 * math.sin(ny * math.pi * 0.92) * (1.0 - 0.45 * ny) + 0.03)
            for x in range(TILE):
                dx = abs((x - cx) - wobble)
                if dx > width:
                    continue
                core = max(0.0, 1.0 - (dx / max(1.0, width)) ** 1.55)
                vertical_env = min(1.0, ny / 0.18) * (1.0 - max(0.0, (ny - 0.72) / 0.28))
                lick = 0.85 + 0.15 * math.sin(ny * 18.0 - phase * 2.0)
                a = _clamp_u8(255.0 * core * vertical_env * lick)
                if a > 0:
                    px[x, y] = (255, 255, 255, a)
        _paste_tile(sheet, tile, idx)
    return sheet


def build_lightning_4x4() -> Image.Image:
    """4x4 sharp crackling anime lightning bolt burst (16 frames)."""
    sheet = _grid_sheet()
    for idx in range(16):
        tile = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
        d = ImageDraw.Draw(tile)
        pts: list[tuple[float, float]] = []
        steps = 8
        for s in range(steps + 1):
            frac = s / steps
            seed = ((idx + 1) * 37 + s * 97) % 101
            jitter = ((seed / 100.0) - 0.5) * TILE * 0.42 * math.sin(frac * math.pi)
            pts.append((TILE * 0.5 + jitter, TILE * (0.06 + 0.88 * frac)))
        glow = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for i in range(len(pts) - 1):
            w_seg = max(4, int(14 * math.sin(((i + 0.5) / steps) * math.pi)))
            gd.line([pts[i], pts[i + 1]], fill=(255, 255, 255, 165), width=w_seg + 8)
            d.line([pts[i], pts[i + 1]], fill=(255, 255, 255, 255), width=w_seg)
            if i in (2, 4, 5):
                b_dir = 1 if ((idx + i) % 2 == 0) else -1
                bx = pts[i][0] + b_dir * TILE * (0.16 + ((idx * 19 + i * 29) % 15) * 0.01)
                by = pts[i][1] + TILE * 0.15
                gd.line([pts[i], (bx, by)], fill=(255, 255, 255, 130), width=7)
                d.line([pts[i], (bx, by)], fill=(255, 255, 255, 240), width=3)
        glow = glow.filter(ImageFilter.GaussianBlur(radius=4.5))
        _paste_tile(sheet, Image.alpha_composite(glow, tile), idx)
    return sheet


def build_spark_streak() -> Image.Image:
    """256x256 razor-sharp tapered energy needle for VelocityParallel sparks."""
    im = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
    px = im.load()
    cx = cy = TILE * 0.5
    for y in range(TILE):
        ny = abs(y - cy) / (TILE * 0.46)
        if ny >= 1.0:
            continue
        w = TILE * 0.08 * ((1.0 - ny) ** 0.75)
        for x in range(TILE):
            dx = abs(x - cx)
            if dx >= w:
                continue
            core = (1.0 - dx / max(1.0, w)) ** 1.4
            v = (1.0 - ny ** 1.3) * core
            a = _clamp_u8(255.0 * v)
            if a > 0:
                px[x, y] = (255, 255, 255, a)
    return im


def build_star_flare() -> Image.Image:
    """256x256 crisp 4-point anime star flare + soft radial corona."""
    im = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
    px = im.load()
    cx = cy = TILE * 0.5
    for y in range(TILE):
        dy = abs(y - cy) / (TILE * 0.48)
        for x in range(TILE):
            dx = abs(x - cx) / (TILE * 0.48)
            r = math.hypot(dx, dy)
            if r >= 1.0:
                continue
            orb = max(0.0, 1.0 - r * 2.1) ** 2.2
            h_arm = max(0.0, 1.0 - dx) ** 1.8 * max(0.0, 1.0 - dy * 11.0) ** 1.6
            v_arm = max(0.0, 1.0 - dy) ** 1.8 * max(0.0, 1.0 - dx * 11.0) ** 1.6
            a = _clamp_u8(255.0 * min(1.0, orb + max(h_arm, v_arm)))
            if a > 0:
                px[x, y] = (255, 255, 255, a)
    return im


def build_rune_circle() -> Image.Image:
    """256x256 crisp glowing forge/magic sigil circle for ground auras."""
    im = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
    px = im.load()
    cx = cy = TILE * 0.5
    for y in range(TILE):
        dy = y - cy
        for x in range(TILE):
            dx = x - cx
            r = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)
            ring1 = max(0.0, 1.0 - abs(r - TILE * 0.43) / 5.5) ** 1.5
            ring2 = max(0.0, 1.0 - abs(r - TILE * 0.34) / 3.8) ** 1.5
            ring3 = max(0.0, 1.0 - abs(r - TILE * 0.21) / 3.0) ** 1.5
            glyph = (1.0 if (math.sin(ang * 16.0) > 0.25 and TILE * 0.36 <= r <= TILE * 0.415) else 0.0) * 0.9
            rays = (max(0.0, math.cos(ang * 4.0)) ** 14) * (1.0 if TILE * 0.14 <= r <= TILE * 0.44 else 0.0) * 0.85
            a = _clamp_u8(255.0 * min(1.0, ring1 + ring2 + ring3 + glyph + rays))
            if a > 0:
                px[x, y] = (255, 255, 255, a)
    return im


def build_dust_mote() -> Image.Image:
    """256x256 soft-core stylized glowing orb mote for biome atmosphere & embers."""
    im = Image.new("RGBA", (TILE, TILE), (0, 0, 0, 0))
    px = im.load()
    cx = cy = TILE * 0.5
    for y in range(TILE):
        dy = (y - cy) / (TILE * 0.45)
        for x in range(TILE):
            dx = (x - cx) / (TILE * 0.45)
            r = math.hypot(dx, dy)
            if r >= 1.0:
                continue
            v = ((1.0 - r) ** 2.0) * 0.85 + max(0.0, 1.0 - r * 2.6) ** 1.5
            a = _clamp_u8(255.0 * min(1.0, v))
            if a > 0:
                px[x, y] = (255, 255, 255, a)
    return im


BUILDERS = {
    "vfx_slash_4x4": build_slash_4x4,
    "vfx_ring_4x4": build_ring_4x4,
    "vfx_flame_wisp_4x4": build_flame_wisp_4x4,
    "vfx_lightning_4x4": build_lightning_4x4,
    "vfx_spark_streak": build_spark_streak,
    "vfx_star_flare": build_star_flare,
    "vfx_rune_circle": build_rune_circle,
    "vfx_dust_mote": build_dust_mote,
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, required=True, help="Directory for output PNG flipbooks/particles")
    ap.add_argument("--preview", type=Path, default=None, help="Optional contact sheet PNG path")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    previews: list[tuple[str, Image.Image]] = []
    for name, fn in BUILDERS.items():
        img = fn()
        img.save(args.out_dir / f"{name}.png")
        previews.append((name, img))

    if args.preview:
        cols, cell, pad = 4, 220, 16
        rows = (len(previews) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (cell + pad) + pad, rows * (cell + 34) + 52), (14, 18, 26))
        d = ImageDraw.Draw(sheet)
        font = ImageFont.load_default()
        d.text((pad, 14), f"Open-Ro TerKungTH VFX Flipbooks ({len(previews)} masks)", fill=(240, 246, 255), font=font)
        for idx, (label, img) in enumerate(previews):
            r, c = divmod(idx, cols)
            x, y = pad + c * (cell + pad), 44 + r * (cell + 34)
            card = Image.new("RGB", (cell, cell), (18, 22, 34))
            thumb = img.resize((cell, cell), Image.Resampling.BILINEAR)
            card.paste(thumb, (0, 0), thumb)
            sheet.paste(card, (x, y))
            d.rectangle((x, y, x + cell - 1, y + cell - 1), outline=(52, 62, 84))
            d.text((x, y + cell + 5), label, fill=(210, 224, 245), font=font)
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(args.preview)

    print(f"Generated {len(BUILDERS)} VFX textures -> {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
