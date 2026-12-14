#!/usr/bin/env python3
"""Bespoke 8-Piece Voxel & Pixel UI Kit Generator + 9-Slice Sizing Auditor for Open-Ro.

Solves the 9-slice vs sizing problem across ALL UI elements (never forcing a giant modal frame
onto tiny pills, bars, or square buttons):
  - 6 Stretchable 9-slice classes (`ScaleType.Slice`, aspect-matched with pre-1024px `SliceCenter`):
      modal_frame   (944x440)  - main popups
      header_banner (640x104)  - top HUD/title banners & modal headers
      card_frame    (320x420)  - shop/index cards (neutral tintable border via ImageColor3)
      action_btn    (360x108)  - buy/equip/confirm CTAs (neutral tintable via ImageColor3)
      hud_pill      (400x92)   - currency pills, goal cards, partner badges, toast pills
      bar_track     (480x60)   - gauge/progress track trough
      bar_fill      (360x44)   - gauge/progress fill bar (neutral tintable via ImageColor3)
  - 3 Fixed-Aspect 1:1 classes (`ScaleType.Fit`, never 9-sliced!):
      rail_tile     (256x256)  - square left/right HUD rail trigger tiles (neutral tintable)
      close_btn     (192x192)  - square crimson [X] close plate
      dice_chip     (192x192)  - square die slot socket (neutral tintable Gold vs Slate)

Supports two backends:
  - `voxel-render` (0 credits, pure Pillow/NumPy stepped-voxel & crisp pixel plate synthesis)
  - `forgegui`     (frugal count=1 MCP test calls; auto chroma-despill + tight crop + 9-slice gate)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
try:
    from PIL import Image, ImageDraw
except ImportError:
    from PIL import Image
    ImageDraw = None  # type: ignore[assignment]

FORGEGUI_MCP_URL = "https://azyjlkhpdgafuobyxoax.supabase.co/functions/v1/forgegui-mcp"

# Class layout contract: dimensions + stepped-corner margin in pixels (at authored resolution <= 1024px)
KIT_SPECS: dict[str, dict[str, Any]] = {
    "modal_frame": {
        "w": 944,
        "h": 440,
        "scale_type": "Slice",
        "step": 8,
        "pad_x": 88,
        "pad_y": 64,
        "slice_scale": 0.65,
        "inset": (80, 14, 14, 14),
        "tintable": False,
    },
    "header_banner": {
        "w": 640,
        "h": 104,
        "scale_type": "Slice",
        "step": 6,
        "pad_x": 42,
        "pad_y": 20,
        "slice_scale": 0.65,
        "inset": (6, 18, 6, 18),
        "tintable": True,
    },
    "card_frame": {
        "w": 320,
        "h": 420,
        "scale_type": "Slice",
        "step": 6,
        "pad_x": 36,
        "pad_y": 38,
        "slice_scale": 0.65,
        "inset": (8, 8, 8, 8),
        "tintable": True,
    },
    "action_btn": {
        "w": 360,
        "h": 108,
        "scale_type": "Slice",
        "step": 6,
        "pad_x": 34,
        "pad_y": 19,
        "slice_scale": 0.65,
        "inset": (4, 10, 8, 10),
        "tintable": True,
    },
    "hud_pill": {
        "w": 400,
        "h": 92,
        "scale_type": "Slice",
        "step": 5,
        "pad_x": 30,
        "pad_y": 18,
        "slice_scale": 0.65,
        "inset": (4, 10, 4, 10),
        "tintable": True,
    },
    "bar_track": {
        "w": 480,
        "h": 60,
        "scale_type": "Slice",
        "step": 4,
        "pad_x": 22,
        "pad_y": 10,
        "slice_scale": 0.65,
        "inset": (4, 4, 4, 4),
        "tintable": False,
    },
    "bar_fill": {
        "w": 360,
        "h": 44,
        "scale_type": "Slice",
        "step": 4,
        "pad_x": 16,
        "pad_y": 8,
        "slice_scale": 0.65,
        "inset": (0, 0, 0, 0),
        "tintable": True,
    },
    "rail_tile": {
        "w": 256,
        "h": 256,
        "scale_type": "Fit",
        "step": 8,
        "pad_x": 32,
        "pad_y": 32,
        "slice_scale": 1.0,
        "inset": (6, 6, 12, 6),
        "tintable": True,
    },
    "close_btn": {
        "w": 192,
        "h": 192,
        "scale_type": "Fit",
        "step": 6,
        "pad_x": 24,
        "pad_y": 24,
        "slice_scale": 1.0,
        "inset": (6, 6, 10, 6),
        "tintable": False,
    },
    "dice_chip": {
        "w": 192,
        "h": 192,
        "scale_type": "Fit",
        "step": 6,
        "pad_x": 24,
        "pad_y": 24,
        "slice_scale": 1.0,
        "inset": (4, 4, 6, 4),
        "tintable": True,
    },
}

STYLE_THEMES: dict[str, dict[str, Any]] = {
    "seal": {
        "panel_fill": (22, 24, 42),
        "panel_border": (176, 48, 56),
        "panel_trim": (244, 194, 66),
        "dark_ink": (12, 14, 24),
        "recess_fill": (20, 26, 44),
        "track_fill": (18, 22, 36),
        "track_rim": (72, 84, 118),
        "close_fill": (218, 52, 62),
        "neutral_hi": (250, 252, 255),
        "neutral_mid": (224, 230, 242),
        "neutral_low": (146, 156, 178),
    },
    "fly": {
        "panel_fill": (18, 24, 48),
        "panel_border": (44, 118, 212),
        "panel_trim": (74, 228, 255),
        "panel_trim_alt": (248, 198, 68),
        "dark_ink": (10, 14, 26),
        "recess_fill": (16, 22, 42),
        "track_fill": (16, 20, 38),
        "track_rim": (74, 108, 164),
        "close_fill": (218, 52, 62),
        "neutral_hi": (250, 252, 255),
        "neutral_mid": (224, 232, 246),
        "neutral_low": (142, 158, 188),
    },
}


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(round(a[0] * (1 - t) + b[0] * t)),
        int(round(a[1] * (1 - t) + b[1] * t)),
        int(round(a[2] * (1 - t) + b[2] * t)),
    )


def _scale_col(c: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(round(v * f)))) for v in c)  # type: ignore[return-value]


def _chamfer_mask(w: int, h: int, notch_steps: int, grid: int) -> np.ndarray:
    """Boolean mask on a coarse stepped-voxel grid with staircase 45-degree chamfered corners."""
    gw = max(4, w // grid)
    gh = max(4, h // grid)
    gy, gx = np.mgrid[0:gh, 0:gw]
    d = gx + gy
    keep = np.ones((gh, gw), dtype=bool)
    if notch_steps > 0:
        keep &= d >= notch_steps
        keep &= ((gw - 1 - gx) + gy) >= notch_steps
        keep &= (gx + (gh - 1 - gy)) >= notch_steps
        keep &= ((gw - 1 - gx) + (gh - 1 - gy)) >= notch_steps
    # Upsample strictly by integer nearest-neighbor steps so edges stay crisp stepped voxels
    mask = np.repeat(np.repeat(keep, grid, axis=0), grid, axis=1)
    # Fit exact (h, w)
    out = np.zeros((h, w), dtype=bool)
    sh = min(h, mask.shape[0])
    sw = min(w, mask.shape[1])
    out[:sh, :sw] = mask[:sh, :sw]
    return out


def _distance_inside(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute stepped distance-to-outer-edge (chebyshev + vertical top/bottom masks) in integer pixels."""
    h, w = mask.shape
    padded = np.pad(mask, 1, constant_values=False)
    # Top/left/right/bottom clearance via iterative erosion for exact pixel thickness bands
    dist = np.zeros((h, w), dtype=np.int32)
    cur = mask.copy()
    step = 1
    while np.any(cur) and step <= 96:
        p = np.pad(cur, 1, constant_values=False)
        eroded = (
            p[1:-1, 1:-1]
            & p[:-2, 1:-1]
            & p[2:, 1:-1]
            & p[1:-1, :-2]
            & p[1:-1, 2:]
        )
        dist[cur & ~eroded] = step
        cur = eroded
        step += 1
    dist[cur] = step
    return dist, padded[:-2, 1:-1], padded[2:, 1:-1]


def _rounded_aa_mask(w: int, h: int, radius: int, inset: int = 0) -> np.ndarray:
    """Anti-aliased float alpha mask `[0..1]` for a rounded rectangle via 2x supersampled drawing."""
    if ImageDraw is None:
        raise RuntimeError("Pillow ImageDraw is required for snipe-stud rendering")
    sw, sh = w * 2, h * 2
    ins = inset * 2
    r = max(2, (radius - inset) * 2)
    m = Image.new("L", (sw, sh), 0)
    d = ImageDraw.Draw(m)
    x1, y1 = sw - 1 - ins, sh - 1 - ins
    if x1 > ins and y1 > ins:
        d.rounded_rectangle([ins, ins, x1, y1], radius=min(r, (x1 - ins) // 2, (y1 - ins) // 2), fill=255)
    m = m.resize((w, h), Image.Resampling.LANCZOS)
    return np.asarray(m, dtype=np.float32) / 255.0


def _composite_over(dst: np.ndarray, src_rgba: tuple[int, int, int, int], mask: np.ndarray) -> None:
    """Alpha-composite a solid RGBA color scaled by `mask` `[0..1]` over float32 `(h, w, 4)` buffer."""
    sa = (src_rgba[3] / 255.0) * mask
    da = dst[:, :, 3]
    out_a = sa + da * (1.0 - sa)
    safe = np.where(out_a > 1e-6, out_a, 1.0)
    for ch in range(3):
        dst[:, :, ch] = np.where(
            out_a > 1e-6,
            (src_rgba[ch] * sa + dst[:, :, ch] * da * (1.0 - sa)) / safe,
            0.0,
        )
    dst[:, :, 3] = out_a


def _composite_grad_over(
    dst: np.ndarray,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    alpha_u8: int,
    mask: np.ndarray,
) -> None:
    """Alpha-composite a clean vertical gradient scaled by `mask` `[0..1]` over `(h, w, 4)` buffer."""
    h, w, _ = dst.shape
    t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    sa = (alpha_u8 / 255.0) * mask
    da = dst[:, :, 3]
    out_a = sa + da * (1.0 - sa)
    safe = np.where(out_a > 1e-6, out_a, 1.0)
    for ch in range(3):
        grad = top_rgb[ch] * (1.0 - t) + bot_rgb[ch] * t
        dst[:, :, ch] = np.where(
            out_a > 1e-6,
            (grad * sa + dst[:, :, ch] * da * (1.0 - sa)) / safe,
            0.0,
        )
    dst[:, :, 3] = out_a


def _render_snipe_stud_plate(kind: str, theme_name: str) -> tuple[Image.Image, list[int]]:
    """Render clean smooth rounded dark-slate/black-outline plate matching Snipe for Animals UI refs."""
    spec = KIT_SPECS[kind] if kind != "rail_tile_rainbow" else KIT_SPECS["rail_tile"]
    th = STYLE_THEMES[theme_name]
    w, h = int(spec["w"]), int(spec["h"])
    buf = np.zeros((h, w, 4), dtype=np.float32)
    ink = (10, 12, 18, 255)

    if kind == "modal_frame":
        r = 26
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_over(buf, (66, 78, 102, 255), _rounded_aa_mask(w, h, r, 6))
        _composite_over(buf, (16, 20, 28, 232), _rounded_aa_mask(w, h, r, 9))
        # Subtle inner fill reset to keep uniform translucent dark slate center (no stacked gray bleed)
        inner = _rounded_aa_mask(w, h, r, 9)
        fill_mask = inner > 0.5
        buf[fill_mask, 0] = 15.0
        buf[fill_mask, 1] = 19.0
        buf[fill_mask, 2] = 28.0
        buf[fill_mask, 3] = 232.0 / 255.0
        slice_rect = [40, 40, w - 40, h - 40]

    elif kind == "header_banner":
        r = 20
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_grad_over(buf, (255, 255, 255), (226, 234, 244), 255, _rounded_aa_mask(w, h, r, 5))
        slice_rect = [28, 22, w - 28, h - 22]

    elif kind == "card_frame":
        r = 22
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_over(buf, (255, 255, 255, 255), _rounded_aa_mask(w, h, r, 5))
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 10))
        inner = _rounded_aa_mask(w, h, r, 12)
        m = inner > 0.5
        buf[m, 0] = 16.0
        buf[m, 1] = 20.0
        buf[m, 2] = 30.0
        buf[m, 3] = 236.0 / 255.0
        slice_rect = [28, 28, w - 28, h - 28]

    elif kind == "action_btn":
        r = 18
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_over(buf, (186, 198, 218, 255), _rounded_aa_mask(w, h, r, 5))
        # Upper bright bevel face shifted up slightly so crisp darker bevel shows along bottom
        face = _rounded_aa_mask(w, h - 5, r, 5)
        pad_face = np.zeros((h, w), dtype=np.float32)
        pad_face[: h - 5, :] = face
        _composite_grad_over(buf, (255, 255, 255), (228, 236, 246), 255, pad_face)
        slice_rect = [26, 20, w - 26, h - 24]

    elif kind == "hud_pill":
        r = 18
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_over(buf, (255, 255, 255, 255), _rounded_aa_mask(w, h, r, 4))
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 7))
        inner = _rounded_aa_mask(w, h, r, 9)
        m = inner > 0.5
        buf[m, 0] = 15.0
        buf[m, 1] = 19.0
        buf[m, 2] = 28.0
        buf[m, 3] = 228.0 / 255.0
        slice_rect = [26, 18, w - 26, h - 18]

    elif kind == "bar_track":
        r = 24
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_over(buf, (54, 66, 92, 255), _rounded_aa_mask(w, h, r, 4))
        _composite_over(buf, (18, 23, 36, 255), _rounded_aa_mask(w, h, r, 6))
        slice_rect = [28, 14, w - 28, h - 14]

    elif kind == "bar_fill":
        r = 18
        _composite_grad_over(buf, (255, 255, 255), (224, 234, 246), 255, _rounded_aa_mask(w, h, r, 0))
        slice_rect = [20, 10, w - 20, h - 10]

    elif kind in ("rail_tile", "rail_tile_rainbow"):
        r = 44
        outer_m = _rounded_aa_mask(w, h, r, 0)
        rim_m = _rounded_aa_mask(w, h, r, 9)
        inner_m = _rounded_aa_mask(w, h, r, 16)
        _composite_over(buf, ink, outer_m)
        if kind == "rail_tile_rainbow":
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            # Symmetric rainbow sweep vertically so horizontal sym_diff stays within tolerance?
            # Wait: diagonal or vertical rainbow only shifts RGB (alpha stays 100% symmetric!)
            u = (xx + yy) / float(w + h - 2)
            stops = [
                (0.00, (255, 52, 138)),
                (0.25, (255, 206, 40)),
                (0.50, (56, 236, 94)),
                (0.75, (48, 186, 255)),
                (1.00, (176, 68, 255)),
            ]
            grad_rgb = np.zeros((h, w, 3), dtype=np.float32)
            for i in range(len(stops) - 1):
                u0, c0 = stops[i]
                u1, c1 = stops[i + 1]
                band = (u >= u0) & (u <= u1)
                frac = np.clip((u - u0) / max(1e-5, u1 - u0), 0.0, 1.0)
                for ch in range(3):
                    val = c0[ch] * (1.0 - frac) + c1[ch] * frac
                    grad_rgb[:, :, ch] = np.where(band, val, grad_rgb[:, :, ch])
            sa = rim_m
            da = buf[:, :, 3]
            out_a = sa + da * (1.0 - sa)
            safe = np.where(out_a > 1e-6, out_a, 1.0)
            for ch in range(3):
                buf[:, :, ch] = np.where(out_a > 1e-6, (grad_rgb[:, :, ch] * sa + buf[:, :, ch] * da * (1.0 - sa)) / safe, 0.0)
            buf[:, :, 3] = out_a
        else:
            _composite_over(buf, (246, 248, 254, 255), rim_m)
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 15))
        # Dark translucent charcoal interior matching 02_left_rail.png
        m = inner_m > 0.5
        buf[m, 0] = 16.0
        buf[m, 1] = 20.0
        buf[m, 2] = 28.0
        buf[m, 3] = 196.0 / 255.0
        slice_rect = [32, 32, w - 32, h - 32]

    elif kind == "close_btn":
        r = 34
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_grad_over(buf, (255, 76, 88), (214, 24, 38), 255, _rounded_aa_mask(w, h, r, 8))
        # 2x supersampled rounded white X + dark drop shadow
        if ImageDraw is None:
            raise RuntimeError("Pillow ImageDraw is required")
        xm = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
        xd = ImageDraw.Draw(xm)
        pad = int(w * 2 * 0.30)
        x0, y0, x1, y1 = pad, pad, w * 2 - pad, h * 2 - pad
        lw = 34
        xd.line([(x0, y0 + 10), (x1, y1 + 10)], fill=(10, 12, 18, 220), width=lw + 6)
        xd.line([(x1, y0 + 10), (x0, y1 + 10)], fill=(10, 12, 18, 220), width=lw + 6)
        for p in ((x0, y0 + 10), (x1, y1 + 10), (x1, y0 + 10), (x0, y1 + 10)):
            xd.ellipse([p[0] - lw // 2 - 2, p[1] - lw // 2 - 2, p[0] + lw // 2 + 2, p[1] + lw // 2 + 2], fill=(10, 12, 18, 220))
        xd.line([(x0, y0), (x1, y1)], fill=(255, 255, 255, 255), width=lw)
        xd.line([(x1, y0), (x0, y1)], fill=(255, 255, 255, 255), width=lw)
        for p in ((x0, y0), (x1, y1), (x1, y0), (x0, y1)):
            xd.ellipse([p[0] - lw // 2, p[1] - lw // 2, p[0] + lw // 2, p[1] + lw // 2], fill=(255, 255, 255, 255))
        xm = xm.resize((w, h), Image.Resampling.LANCZOS)
        xarr = np.asarray(xm, dtype=np.float32)
        sa = xarr[:, :, 3] / 255.0
        da = buf[:, :, 3]
        out_a = sa + da * (1.0 - sa)
        safe = np.where(out_a > 1e-6, out_a, 1.0)
        for ch in range(3):
            buf[:, :, ch] = np.where(out_a > 1e-6, (xarr[:, :, ch] * sa + buf[:, :, ch] * da * (1.0 - sa)) / safe, 0.0)
        buf[:, :, 3] = out_a
        slice_rect = [24, 24, w - 24, h - 24]

    elif kind == "dice_chip":
        r = 28
        _composite_over(buf, ink, _rounded_aa_mask(w, h, r, 0))
        _composite_grad_over(buf, (255, 255, 255), (218, 226, 240), 255, _rounded_aa_mask(w, h, r, 7))
        slice_rect = [24, 24, w - 24, h - 24]

    else:
        raise ValueError(f"Unknown UI kit class: {kind}")

    out_u8 = np.zeros((h, w, 4), dtype=np.uint8)
    out_u8[:, :, :3] = np.clip(np.round(buf[:, :, :3]), 0, 255).astype(np.uint8)
    out_u8[:, :, 3] = np.clip(np.round(buf[:, :, 3] * 255.0), 0, 255).astype(np.uint8)
    _ = th
    return Image.fromarray(out_u8, "RGBA"), slice_rect


def _render_snipe_overlays(out_dir: Path) -> dict[str, Path]:
    """Generate crisp diagonal header sheen and radial sunburst overlays for snipe-stud UI."""
    created: dict[str, Path] = {}

    # 1. Diagonal sheen overlay (512x128) for studded banners & Shop hero cards
    w, h = 512, 128
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    diag = xx - yy * 0.55
    s1 = (diag > 96) & (diag < 168)
    s2 = (diag > 192) & (diag < 224)
    s3 = (diag > 368) & (diag < 410)
    sheen = np.zeros((h, w, 4), dtype=np.uint8)
    sheen[:, :, :3] = 255
    alpha = np.where(s1 | s3, 42, 0) + np.where(s2, 26, 0)
    sheen[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    sheen_path = out_dir / "ui_diagonal_sheen.png"
    Image.fromarray(sheen, "RGBA").save(sheen_path, "PNG", optimize=True)
    created["diagonal_sheen"] = sheen_path

    # 2. Radial sunburst rays (512x512) for Featured Deal & Index Completion Reward cards
    sz = 512
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32)
    dx = xx - (sz - 1) * 0.5
    dy = yy - (sz - 1) * 0.5
    ang = np.arctan2(dy, dx)
    rad = np.sqrt(dx * dx + dy * dy) / (sz * 0.5)
    rays = np.cos(ang * 12.0) > 0.18
    fade = np.clip(1.0 - rad, 0.0, 1.0) ** 0.85
    sun = np.zeros((sz, sz, 4), dtype=np.uint8)
    sun[:, :, :3] = 255
    sun[:, :, 3] = np.clip(np.where(rays, 72.0 * fade, 0.0), 0, 255).astype(np.uint8)
    sun_path = out_dir / "ui_sunburst_rays.png"
    Image.fromarray(sun, "RGBA").save(sun_path, "PNG", optimize=True)
    created["sunburst_rays"] = sun_path

    return created


def _render_voxel_plate(
    kind: str,
    theme_name: str,
    style_mode: str = "snipe-stud",
) -> tuple[Image.Image, list[int]]:
    """Render one crisp Snipe-Stud, stepped-voxel, or crisp-pixel UI plate + exact `SliceCenter` `[l, t, r, b]`."""
    if style_mode == "snipe-stud":
        return _render_snipe_stud_plate(kind, theme_name=theme_name)
    spec = KIT_SPECS[kind]
    th = STYLE_THEMES[theme_name]
    w, h = int(spec["w"]), int(spec["h"])
    step = int(spec["step"])
    if style_mode == "pixel":
        step = max(4, step - 1)

    notch = 2 if min(w, h) >= 90 else 1
    outer = _chamfer_mask(w, h, notch_steps=notch, grid=step)
    dist, _, _ = _distance_inside(outer)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    ink = th["dark_ink"]

    def paint_band(cond: np.ndarray, rgb: tuple[int, int, int]):
        rgba[cond, 0] = rgb[0]
        rgba[cond, 1] = rgb[1]
        rgba[cond, 2] = rgb[2]
        rgba[cond, 3] = 255

    # Default interior & stepped 3D bands depend on plate role
    ink_t = step
    rim_t = step * 2 if kind in ("modal_frame", "rail_tile", "card_frame") else int(round(step * 1.5))

    if kind == "modal_frame":
        # Thick stepped-voxel border + gold corner L-brackets + solid dark interior
        interior_t = step * 4
        paint_band(outer, th["panel_fill"])
        # Stepped corner brackets (gold) on outer bezel band before ink
        yy, xx = np.mgrid[0:h, 0:w]
        corner_zone = (
            ((xx < spec["pad_x"] + 20) & (yy < spec["pad_y"] + 16))
            | ((xx >= w - spec["pad_x"] - 20) & (yy < spec["pad_y"] + 16))
            | ((xx < spec["pad_x"] + 20) & (yy >= h - spec["pad_y"] - 16))
            | ((xx >= w - spec["pad_x"] - 20) & (yy >= h - spec["pad_y"] - 16))
        )
        bezel = outer & (dist > ink_t) & (dist <= interior_t)
        paint_band(bezel, th["panel_border"])
        paint_band(bezel & corner_zone, th["panel_trim"])
        # Inner stepped bevel shadow under top header & inner rim
        inner_rim = outer & (dist > interior_t) & (dist <= interior_t + step)
        paint_band(inner_rim, ink)
        # Subtle stepped-voxel top header strip accent (top bezel slightly thicker look kept in slice)
        top_lip = outer & (dist > ink_t) & (dist <= ink_t + step) & (yy < h // 2)
        paint_band(top_lip, _mix(th["panel_border"], (255, 255, 255), 0.22))
        paint_band(top_lip & corner_zone, _mix(th["panel_trim"], (255, 255, 255), 0.25))
        paint_band(outer & (dist <= ink_t), ink)
        slice_rect = [spec["pad_x"] + 28, spec["pad_y"] + 20, w - (spec["pad_x"] + 28), h - (spec["pad_y"] + 20)]

    elif kind in ("action_btn", "rail_tile"):
        # Neutral tintable stepped-voxel button/tile (3D top highlight, main face, stepped 3D bottom lip)
        lip_h = step * 2
        bevel_top = step * 2
        yy, xx = np.mgrid[0:h, 0:w]
        paint_band(outer, th["neutral_mid"])
        # 3D bottom lip shadow (drawn in lower section inside ink)
        in_lip = outer & (dist > ink_t) & (yy >= h - ink_t - lip_h)
        paint_band(in_lip, th["neutral_low"])
        # Upper stepped catchlight
        in_top = outer & (dist > ink_t) & (dist <= ink_t + bevel_top) & (yy < h // 2)
        paint_band(in_top, th["neutral_hi"])
        # Subtle corner stud squares on rail_tile for voxel identity
        if kind == "rail_tile" and style_mode == "voxel":
            stud_sz = step * 2
            cx0, cx1 = step * 3, w - step * 3 - stud_sz
            cy0, cy1 = step * 3, h - step * 3 - lip_h - stud_sz
            for sx, sy in ((cx0, cy0), (cx1, cy0), (cx0, cy1), (cx1, cy1)):
                rgba[sy : sy + stud_sz, sx : sx + stud_sz, :3] = th["neutral_hi"]
        # Stepped dark outer ink outline
        paint_band(outer & (dist <= ink_t), ink)
        slice_rect = [spec["pad_x"], spec["pad_y"], w - spec["pad_x"], h - spec["pad_y"] - 4]

    elif kind == "close_btn":
        lip_h = step * 2
        yy, xx = np.mgrid[0:h, 0:w]
        c_mid = th["close_fill"]
        c_hi = _mix(c_mid, (255, 255, 255), 0.28)
        c_low = _scale_col(c_mid, 0.56)
        paint_band(outer, c_mid)
        paint_band(outer & (dist > ink_t) & (yy >= h - ink_t - lip_h), c_low)
        paint_band(outer & (dist > ink_t) & (dist <= ink_t + step * 2) & (yy < h // 2), c_hi)
        # Bold stepped-voxel white X inside center (no blurry thin icon)
        center_mask = np.zeros((h, w), dtype=bool)
        half = min(w, h) // 4
        cy, cx = h // 2 - step // 2, w // 2
        thick = step * 2
        for t in range(-half, half + 1):
            center_mask[
                max(0, cy + t - thick) : min(h, cy + t + thick + 1),
                max(0, cx + t - thick) : min(w, cx + t + thick + 1),
            ] = True
            center_mask[
                max(0, cy + t - thick) : min(h, cy + t + thick + 1),
                max(0, cx - t - thick) : min(w, cx - t + thick + 1),
            ] = True
        # Snap cross to stepped grid
        gs = max(4, step)
        sh_g, sw_g = h // gs, w // gs
        small = center_mask[: sh_g * gs, : sw_g * gs].reshape(sh_g, gs, sw_g, gs).mean(axis=(1, 3)) >= 0.45
        snap = np.zeros((h, w), dtype=bool)
        snap[: sh_g * gs, : sw_g * gs] = np.repeat(np.repeat(small, gs, axis=0), gs, axis=1)
        paint_band(snap, (255, 255, 255))
        paint_band(outer & (dist <= ink_t), ink)
        slice_rect = [spec["pad_x"], spec["pad_y"], w - spec["pad_x"], h - spec["pad_y"]]

    elif kind == "card_frame":
        # Light tintable outer rim + corner gold/neutral pips + deep solid dark center for text/3D Viewports
        rim_band = step * 2 + ink_t
        yy, xx = np.mgrid[0:h, 0:w]
        paint_band(outer, th["recess_fill"])
        paint_band(outer & (dist > ink_t) & (dist <= rim_band), th["neutral_mid"])
        paint_band(outer & (dist > ink_t) & (dist <= ink_t + step) & (yy < h // 2), th["neutral_hi"])
        paint_band(outer & (dist > ink_t) & (dist <= ink_t + step) & (yy >= h - step * 4), th["neutral_low"])
        paint_band(outer & (dist <= ink_t), ink)
        paint_band(outer & (dist > rim_band) & (dist <= rim_band + max(2, step // 2)), ink)
        slice_rect = [spec["pad_x"], spec["pad_y"], w - spec["pad_x"], h - spec["pad_y"]]

    elif kind in ("hud_pill", "header_banner", "dice_chip"):
        # Recessed dark neutral slate center (48, 56, 82) + crisp white stepped rim so ANY ImageColor3
        # (untinted white, gold, cyan, crimson, emerald) tints the outer stepped trim & keeps interior dark for high-contrast white text!
        rim_band = step * 2 + ink_t
        yy, xx = np.mgrid[0:h, 0:w]
        paint_band(outer, (46, 54, 80))
        paint_band(outer & (dist > ink_t) & (dist <= ink_t + step * 2) & (yy < h - rim_band), (226, 232, 246))
        paint_band(outer & (dist > ink_t) & (dist <= ink_t + step) & (yy < h // 2), (255, 255, 255))
        paint_band(outer & (dist > ink_t) & (dist <= rim_band) & (yy >= h - rim_band), (144, 156, 182))
        paint_band(outer & (dist > rim_band) & (dist <= rim_band + max(2, step // 2)), ink)
        paint_band(outer & (dist <= ink_t), ink)
        slice_rect = [spec["pad_x"], spec["pad_y"], w - spec["pad_x"], h - spec["pad_y"]]

    elif kind == "bar_track":
        yy, _ = np.mgrid[0:h, 0:w]
        paint_band(outer, th["track_fill"])
        paint_band(outer & (dist > ink_t) & (dist <= ink_t + step), th["track_rim"])
        paint_band(outer & (dist <= ink_t), ink)
        slice_rect = [spec["pad_x"], spec["pad_y"], w - spec["pad_x"], h - spec["pad_y"]]

    elif kind == "bar_fill":
        yy, _ = np.mgrid[0:h, 0:w]
        paint_band(outer, (236, 242, 252))
        paint_band(outer & (dist > 0) & (yy < h // 2), (255, 255, 255))
        paint_band(outer & (dist > 0) & (yy >= h - step * 2), (176, 186, 206))
        slice_rect = [spec["pad_x"], spec["pad_y"], w - spec["pad_x"], h - spec["pad_y"]]

    else:
        raise ValueError(f"Unknown UI kit class: {kind}")

    im = Image.fromarray(rgba, "RGBA")
    return im, slice_rect


# ------------------------------------------------------------------
# 9-Slice Quality & Sizing Gate (symmetry, corner ratio, uniform center)
# ------------------------------------------------------------------


def measure_inner_slice_rect(im: Image.Image) -> list[int]:
    """Measure the centered solid-interior rectangle suitable for Roblox `SliceCenter` `[l, t, r, b]`."""
    arr = np.array(im.convert("RGBA"))
    h, w, _ = arr.shape
    cx, cy = w // 2, h // 2
    center_rgb = arr[cy - 4 : cy + 5, cx - 4 : cx + 5, :3].mean(axis=(0, 1))
    alpha = arr[:, :, 3]
    diff = np.linalg.norm(arr[:, :, :3].astype(np.float32) - center_rgb, axis=2)
    solid = (alpha >= 235) & (diff <= 14.0)

    # Expand horizontally on middle band, vertically on center band
    mid_y0, mid_y1 = int(h * 0.35), int(h * 0.65)
    mid_x0, mid_x1 = int(w * 0.35), int(w * 0.65)

    left = cx
    while left > 8 and np.mean(solid[mid_y0:mid_y1, left - 1]) > 0.96:
        left -= 1
    right = cx
    while right < w - 8 and np.mean(solid[mid_y0:mid_y1, right + 1]) > 0.96:
        right += 1
    top = cy
    while top > 8 and np.mean(solid[top - 1, mid_x0:mid_x1]) > 0.96:
        top -= 1
    bottom = cy
    while bottom < h - 8 and np.mean(solid[bottom + 1, mid_x0:mid_x1]) > 0.96:
        bottom += 1
    return [int(left), int(top), int(right), int(bottom)]


def audit_nine_slice_plate(im: Image.Image, slice_rect: list[int], scale_type: str = "Slice") -> dict[str, Any]:
    """Verify a plate is symmetrical, under 1024px, has clean interior uniformity, and won't crush corners."""
    arr = np.array(im.convert("RGBA"))
    h, w, _ = arr.shape
    l, t, r, b = slice_rect
    issues: list[str] = []

    if max(w, h) > 1024:
        issues.append(f"dimensions {w}x{h} exceed 1024px Roblox upload cap")

    # Horizontal symmetry check on outer corners / silhouette
    alpha = arr[:, :, 3] > 20
    sym_diff = float(np.mean(alpha != alpha[:, ::-1]))
    if sym_diff > 0.08:
        issues.append(f"asymmetric silhouette (flip diff {sym_diff:.3f} > 0.08)")

    if scale_type == "Slice":
        span_w = r - l
        span_h = b - t
        corner_x_ratio = (l + (w - r)) / max(1, w)
        corner_y_ratio = (t + (h - b)) / max(1, h)
        if span_w <= int(w * 0.35) or span_h <= int(h * 0.30):
            issues.append(f"interior stretch region too small ({span_w}x{span_h} inside {w}x{h})")
        if corner_x_ratio > 0.45 or corner_y_ratio > 0.55:
            issues.append(f"corners too thick ({corner_x_ratio:.2f}x, {corner_y_ratio:.2f}y) — would crush small widgets")

        # Verify interior patch has uniform solid fill so stretching leaves zero smeared artifacts
        sub = arr[t : max(t + 2, b), l : max(l + 2, r), :]
        std_rgb = float(np.std(sub[:, :, :3].astype(np.float32)))
        min_alpha = int(np.min(sub[:, :, 3])) if sub.size else 0
        if min_alpha < 220:
            issues.append(f"transparent gap inside stretch center (min alpha {min_alpha})")
        if std_rgb > 18.0:
            issues.append(f"textured/busy center (rgb std {std_rgb:.1f} > 18.0) — would smear under 9-slice")
    else:
        std_rgb = 0.0
        corner_x_ratio = 0.0

    return {
        "passed": len(issues) == 0,
        "size": [w, h],
        "slice_rect": slice_rect,
        "sym_diff": round(sym_diff, 4),
        "center_std": round(std_rgb, 2),
        "corner_x_ratio": round(corner_x_ratio, 3),
        "issues": issues,
    }


# ------------------------------------------------------------------
# Frugal ForgeGUI Backend (Strictly count=1, never logs API keys)
# ------------------------------------------------------------------


def _forgegui_rpc(key: str, method: str, params: dict[str, Any] | None = None, req_id: int = 1) -> dict[str, Any]:
    body: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "id": req_id}
    if params is not None:
        body["params"] = params
    req = urllib.request.Request(
        FORGEGUI_MCP_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "X-ForgeGUI-Plugin-Version": "1.9.7",
            "X-ForgeGUI-Plugin-Client": "claude-code",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8", errors="replace").strip()
    if raw.startswith("{"):
        return json.loads(raw)
    events = [json.loads(line[6:].strip()) for line in raw.splitlines() if line.startswith("data: ") and line[6:].strip()]
    return events[-1] if events else {"raw": raw}


def _clean_forgegui_png(raw_bytes: bytes, target_max: int = 1024) -> Image.Image:
    from io import BytesIO

    im = Image.open(BytesIO(raw_bytes)).convert("RGBA")
    arr = np.array(im, dtype=np.int16)
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    green_halo = (a > 0) & (g > 110) & (g - np.maximum(r, b) > 35)
    arr[green_halo, 3] = 0
    edge = (a > 0) & (a < 230) & (g > np.maximum(r, b))
    arr[edge, 1] = np.maximum(r[edge], b[edge])
    im = Image.fromarray(arr.astype(np.uint8), "RGBA")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    w, h = im.size
    if max(w, h) > target_max:
        sc = target_max / max(w, h)
        im = im.resize((max(1, round(w * sc)), max(1, round(h * sc))), Image.Resampling.LANCZOS)
    return im


def generate_forgegui_kit_pieces(
    pieces: list[str],
    out_dir: Path,
    theme_name: str,
    max_calls: int = 4,
) -> dict[str, Any]:
    """Generate selected UI kit pieces via ForgeGUI (`count=1`), crop, despill, and run 9-slice audit."""
    if len(pieces) > max_calls:
        raise ValueError(f"Refusing {len(pieces)} ForgeGUI calls > safety cap max_calls={max_calls}")
    key_path = Path.home() / ".config" / "forgegui" / "api_key"
    if not key_path.is_file():
        raise FileNotFoundError("ForgeGUI API key file not found at ~/.config/forgegui/api_key")
    api_key = key_path.read_text(encoding="utf-8").strip()

    prompts = {
        "action_btn": (
            "Clean flat orthographic 9-slice Roblox game UI horizontal rectangular button frame only, "
            "chunky stepped-voxel 3D blocky bevel style, bright crisp white/light-silver tintable center fill and light-silver bevel face with dark stepped 3D bottom lip and bold dark pixel-stepped outer outline, "
            "completely solid uniform tintable interior across 75% of the button, NO text, NO icons, transparent outside corners"
        ),
        "rail_tile": (
            "Clean front orthographic square 1:1 Roblox HUD square button tile plate only, "
            "chunky stepped-voxel 3D blocky bevel style, neutral light-silver/white tintable square face with stepped 3D dark bottom shadow lip and bold crisp dark outer outline, "
            "completely empty clean center, NO icon, NO text, transparent outside corners"
        ),
        "card_frame": (
            "Clean front orthographic vertical rectangular Roblox shop card frame plate only, "
            "chunky stepped-voxel blocky border in neutral light-silver/white tintable trim with bold dark outer outline and completely solid uniform dark navy interior (#141A2C) across 80% of the middle, "
            "NO text, NO icons, transparent outside corners"
        ),
        "hud_pill": (
            "Clean front orthographic wide horizontal Roblox HUD status pill bar plate only, "
            "chunky stepped-voxel thin outer neutral light-silver border with bold dark outline and completely solid uniform white/light tintable center across 80% of the middle for dark tinting, "
            "NO text, NO icons, transparent outside corners"
        ),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}
    ts = int(time.time())
    for idx, kind in enumerate(pieces, start=1):
        prompt = prompts[kind]
        args = {
            "request_id": f"openro-uikit-{theme_name}-{kind}-{ts}-{idx}",
            "prompt": prompt,
            "type": "gui_panel",
            "count": 1,
        }
        res = _forgegui_rpc(api_key, "tools/call", {"name": "generation_gui", "arguments": args}, req_id=idx)
        sc = (res.get("result") or {}).get("structuredContent") or {}
        jid = sc.get("job_id")
        if not jid:
            results[kind] = {"status": "submit_error", "error": res.get("error") or sc or res}
            continue

        out_path = out_dir / f"forgegui_{kind}.png"
        final_sc: dict[str, Any] = sc
        for attempt in range(36):
            time.sleep(2.5)
            st = _forgegui_rpc(
                api_key,
                "tools/call",
                {"name": "generation_status", "arguments": {"job_id": jid}},
                req_id=100 * idx + attempt,
            )
            final_sc = (st.get("result") or {}).get("structuredContent") or {}
            status = final_sc.get("status")
            if status in ("succeeded", "failed", "canceled"):
                break
        status = final_sc.get("status")
        artifacts = (final_sc.get("result") or {}).get("artifacts") or []
        if status == "succeeded" and artifacts and artifacts[0].get("url"):
            raw_bytes = urllib.request.urlopen(
                urllib.request.Request(artifacts[0]["url"], headers={"User-Agent": "Mozilla/5.0"}),
                timeout=30,
            ).read()
            spec = KIT_SPECS[kind]
            target_max = max(int(spec["w"]), int(spec["h"]))
            im = _clean_forgegui_png(raw_bytes, target_max=min(1024, target_max))
            im.save(out_path, "PNG", optimize=True)
            slice_rect = measure_inner_slice_rect(im)
            audit = audit_nine_slice_plate(im, slice_rect, scale_type=spec["scale_type"])
            results[kind] = {"status": "succeeded", "path": str(out_path), "audit": audit}
        else:
            results[kind] = {"status": status, "error": final_sc.get("error")}
    return results


# ------------------------------------------------------------------
# Full Kit Build + UiKitSlices.luau Emission
# ------------------------------------------------------------------


def emit_uikit_slices_luau(kit_entries: dict[str, dict[str, Any]], asset_prefix: str) -> str:
    """Emit `--!strict` `UiKitSlices.luau` binding exact 9-slice vs Fit metadata for every kit piece."""
    lines = [
        "--!strict",
        "-- Auto-generated by Open-Ro ui_kit_forge.py (9-Slice vs Fixed-Aspect Fit Kit).",
        "export type KitPiece = {",
        "\tasset: string,",
        "\tscaleType: Enum.ScaleType,",
        "\tsliceCenter: Rect,",
        "\tsliceScale: number,",
        "\tresampleMode: Enum.ResamplerMode,",
        "\ttintable: boolean,",
        "\tcornerInset: { top: number, left: number, bottom: number, right: number },",
        "}",
        "",
        "local UiKitSlices: { [string]: KitPiece } = {",
    ]
    for kind in sorted(kit_entries.keys()):
        e = kit_entries[kind]
        l, t, r, b = e["slice_rect"]
        it, il, ib, ir = e["inset"]
        resample = "Enum.ResamplerMode.Pixelated" if e["style_mode"] == "pixel" else "Enum.ResamplerMode.Default"
        lines.extend(
            [
                f"\t{kind} = {{",
                f'\t\tasset = "{asset_prefix}{e["filename"]}",',
                f'\t\tscaleType = Enum.ScaleType.{e["scale_type"]},',
                f"\t\tsliceCenter = Rect.new({l}, {t}, {r}, {b}),",
                f'\t\tsliceScale = {e["slice_scale"]},',
                f"\t\tresampleMode = {resample},",
                f'\t\ttintable = {"true" if e["tintable"] else "false"},',
                f"\t\tcornerInset = {{ top = {it}, left = {il}, bottom = {ib}, right = {ir} }},",
                "\t},",
            ]
        )
    lines.extend(["}", "", "return UiKitSlices", ""])
    return "\n".join(lines)


def build_kit(
    out_dir: Path,
    theme_name: str,
    style_mode: str = "snipe-stud",
    prefix_filename: str = "kit_",
    asset_prefix: str = "rbxasset://ui/",
    luau_out: Path | None = None,
    overrides: dict[str, Path] | None = None,
) -> dict[str, Any]:
    """Generate the full 10-asset UI kit (`modal_frame`..`dice_chip`), plus `snipe-stud` extras, audit every plate, and emit Luau metadata."""
    out_dir.mkdir(parents=True, exist_ok=True)
    entries: dict[str, dict[str, Any]] = {}
    overrides = overrides or {}

    build_specs: list[tuple[str, dict[str, Any]]] = list(KIT_SPECS.items())
    if style_mode == "snipe-stud":
        build_specs.append(("rail_tile_rainbow", {**KIT_SPECS["rail_tile"], "tintable": False}))
        _render_snipe_overlays(out_dir)

    for kind, spec in build_specs:
        fname = f"{prefix_filename}{kind}.png"
        out_path = out_dir / fname
        if kind in overrides and overrides[kind].is_file():
            im = Image.open(overrides[kind]).convert("RGBA")
            w, h = im.size
            if max(w, h) > 1024:
                sc = 1024 / max(w, h)
                im = im.resize((max(1, round(w * sc)), max(1, round(h * sc))), Image.Resampling.LANCZOS)
            im.save(out_path, "PNG", optimize=True)
            slice_rect = measure_inner_slice_rect(im)
        else:
            im, slice_rect = _render_voxel_plate(kind, theme_name=theme_name, style_mode=style_mode)
            im.save(out_path, "PNG", optimize=True)

        audit = audit_nine_slice_plate(im, slice_rect, scale_type=spec["scale_type"])
        assert audit["passed"], f"UI kit plate {kind} failed 9-slice audit: {audit['issues']}"
        raw = out_path.read_bytes()
        entries[kind] = {
            "kind": kind,
            "filename": fname,
            "size": [im.size[0], im.size[1]],
            "scale_type": spec["scale_type"],
            "slice_rect": slice_rect,
            "slice_scale": spec["slice_scale"],
            "inset": spec["inset"],
            "tintable": spec["tintable"],
            "style_mode": style_mode,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "audit": audit,
        }

    manifest_path = out_dir / "UI_KIT_MANIFEST.json"
    manifest_path.write_text(json.dumps({"theme": theme_name, "style": style_mode, "pieces": entries}, indent=2) + "\n")

    if luau_out is not None:
        luau_out.parent.mkdir(parents=True, exist_ok=True)
        luau_out.write_text(emit_uikit_slices_luau(entries, asset_prefix=asset_prefix), encoding="utf-8")

    return {"out_dir": str(out_dir), "manifest": str(manifest_path), "pieces": entries}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open-Ro Bespoke Voxel & Pixel 8-Piece UI Kit Forge")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build", help="Generate complete bespoke UI kit + UiKitSlices.luau")
    p_build.add_argument("--out-dir", type=Path, required=True)
    p_build.add_argument("--theme", choices=sorted(STYLE_THEMES.keys()), default="seal")
    p_build.add_argument("--style", choices=("snipe-stud", "voxel", "pixel"), default="snipe-stud")
    p_build.add_argument("--prefix", default="kit_")
    p_build.add_argument("--asset-prefix", default="rbxasset://ui/")
    p_build.add_argument("--luau-out", type=Path, default=None)

    p_fg = sub.add_parser("test-forgegui", help="Run empirical frugal count=1 ForgeGUI plate test + audit")
    p_fg.add_argument("--out-dir", type=Path, required=True)
    p_fg.add_argument("--theme", choices=sorted(STYLE_THEMES.keys()), default="seal")
    p_fg.add_argument(
        "--pieces",
        nargs="+",
        default=["action_btn", "rail_tile", "card_frame", "hud_pill"],
    )

    p_audit = sub.add_parser("audit-png", help="Measure SliceCenter and audit a UI plate PNG")
    p_audit.add_argument("png", type=Path)
    p_audit.add_argument("--scale-type", choices=("Slice", "Fit"), default="Slice")

    args = parser.parse_args(argv)
    if args.cmd == "build":
        res = build_kit(
            out_dir=args.out_dir,
            theme_name=args.theme,
            style_mode=args.style,
            prefix_filename=args.prefix,
            asset_prefix=args.asset_prefix,
            luau_out=args.luau_out,
        )
        print(f"UI kit built ({args.style}/{args.theme}): {len(res['pieces'])} pieces -> {args.out_dir}")
        return 0
    if args.cmd == "test-forgegui":
        res = generate_forgegui_kit_pieces(pieces=args.pieces, out_dir=args.out_dir, theme_name=args.theme)
        print(json.dumps(res, indent=2))
        return 0
    if args.cmd == "audit-png":
        im = Image.open(args.png).convert("RGBA")
        sr = measure_inner_slice_rect(im)
        audit = audit_nine_slice_plate(im, sr, scale_type=args.scale_type)
        print(json.dumps(audit, indent=2))
        return 0 if audit["passed"] else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
