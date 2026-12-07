#!/usr/bin/env python3
"""OpenRO v2.2.0 Blender 3D UI Icon & Chrome Studio (Blender 5.2 LTS headless).

Sculpts multi-part beveled 3D PBR game icons and chrome elements with unified
3-point studio lighting, bright softbox environment reflections, orthographic
framing, and true transparent RGBA output (film_transparent=True, zero #FF00FF).

Usage:
  blender --background --python ui_icon_studio.py -- \
    --out-dir <dir> --skin <obsidian|daylight|crimson|steel|minimal> \
    [--icons all|icon_crown,icon_swords,...] [--size 512]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import struct
import sys
import time
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    import bmesh
    import bpy
    from mathutils import Euler, Matrix, Vector
    HAS_BLENDER = True
except ImportError:
    bmesh = None  # type: ignore[assignment]
    bpy = None  # type: ignore[assignment]
    Euler = Matrix = Vector = None  # type: ignore[assignment]
    HAS_BLENDER = False

import numpy as np

ICON_NAMES = [
    "icon_shop",
    "icon_crown",
    "icon_coin",
    "icon_gem",
    "icon_swords",
    "icon_battle",
    "icon_summon",
    "icon_portal",
    "icon_shield",
    "icon_spark",
    "icon_clover",
    "icon_potion",
    "icon_backpack",
    "icon_scroll",
    "icon_gear",
    "icon_quest",
    "icon_codex",
    "icon_rewards",
    "icon_deck",
]

CHROME_NAMES = [
    "corner_bracket",
    "header_crest",
    "close_orb",
    "rarity_sunburst",
]

ALL_ASSETS = ICON_NAMES + CHROME_NAMES

SKIN_ALIASES = {
    "athena": "obsidian",
    "apollo": "daylight",
    "iris": "crimson",
    "hephaestus": "steel",
    "nyx": "minimal",
}

SKIN_PALETTES = {
    "obsidian": {
        "primary": (0.04, 0.44, 0.92),
        "secondary": (0.28, 0.08, 0.82),
        "metal_dark": (0.07, 0.09, 0.16),
        "rim_light": (0.35, 0.85, 1.0),
        "crest_fill": (0.04, 0.06, 0.14),
        "crest_trim": (0.92, 0.56, 0.04),
    },
    "daylight": {
        "primary": (0.92, 0.46, 0.03),
        "secondary": (0.05, 0.38, 0.86),
        "metal_dark": (0.09, 0.12, 0.20),
        "rim_light": (1.0, 0.84, 0.42),
        "crest_fill": (0.06, 0.09, 0.18),
        "crest_trim": (0.94, 0.60, 0.06),
    },
    "crimson": {
        "primary": (0.82, 0.08, 0.30),
        "secondary": (0.92, 0.50, 0.06),
        "metal_dark": (0.10, 0.05, 0.12),
        "rim_light": (1.0, 0.48, 0.72),
        "crest_fill": (0.08, 0.04, 0.10),
        "crest_trim": (0.92, 0.44, 0.62),
    },
    "steel": {
        "primary": (0.03, 0.66, 0.54),
        "secondary": (0.90, 0.32, 0.04),
        "metal_dark": (0.08, 0.12, 0.15),
        "rim_light": (0.38, 0.95, 0.86),
        "crest_fill": (0.05, 0.09, 0.12),
        "crest_trim": (0.16, 0.72, 0.64),
    },
    "minimal": {
        "primary": (0.58, 0.66, 0.78),
        "secondary": (0.14, 0.42, 0.85),
        "metal_dark": (0.08, 0.10, 0.16),
        "rim_light": (0.85, 0.92, 1.0),
        "crest_fill": (0.05, 0.07, 0.12),
        "crest_trim": (0.62, 0.68, 0.78),
    },
}


def write_png_rgba(path: str, rgba: np.ndarray) -> None:
    """Write uint8 (H, W, 4) RGBA array cleanly without external dependencies."""
    h, w, _ = rgba.shape
    raw = b"".join(b"\x00" + rgba[y].tobytes() for y in range(h))

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )
    with open(path, "wb") as fh:
        fh.write(data)


# ---------------------------------------------------------------------------
# Reusable ACX Style-Locked Night+Day Icon, Headshot & Uniqueness Helpers
# (Standalone: works in standard Python AND inside headless Blender)
# ---------------------------------------------------------------------------

DEFAULT_HEADSHOT_CROP = (0.50, 0.27, 0.48)
_UPGRADE_TIER_RE = re.compile(r"^(?:upg|upgrade)[_:](.+?)_t([123])$", re.IGNORECASE)


def _border_max_alpha(rgba_arr: np.ndarray) -> int:
    alpha = rgba_arr[:, :, 3]
    if alpha.size == 0:
        return 0
    return int(
        max(
            int(alpha[0, :].max()),
            int(alpha[-1, :].max()),
            int(alpha[:, 0].max()),
            int(alpha[:, -1].max()),
        )
    )


def _numpy_dilate3(mask: np.ndarray) -> np.ndarray:
    padded = np.pad(mask, 1, mode="constant", constant_values=False)
    h, w = mask.shape
    out = np.zeros_like(mask, dtype=bool)
    for dy in range(3):
        for dx in range(3):
            out |= padded[dy : dy + h, dx : dx + w]
    return out


def _numpy_box_sum3(arr: np.ndarray) -> np.ndarray:
    padded = np.pad(arr, 1, mode="edge")
    h, w = arr.shape
    acc = np.zeros_like(arr, dtype=np.float32)
    for dy in range(3):
        for dx in range(3):
            acc += padded[dy : dy + h, dx : dx + w]
    return acc


def _alpha_bleed_rgba(rgba: np.ndarray, iters: int = 8) -> np.ndarray:
    out = rgba.copy()
    alpha = out[:, :, 3]
    rgb = out[:, :, :3].astype(np.float32)
    valid = alpha > 16
    try:
        from scipy import ndimage  # type: ignore

        struct3 = np.ones((3, 3), dtype=bool)
        for _ in range(iters):
            if bool(valid.all()):
                break
            dilated = ndimage.binary_dilation(valid, structure=struct3)
            ring = dilated & (~valid)
            if not bool(ring.any()):
                break
            cnt_nb = ndimage.uniform_filter(valid.astype(np.float32), size=3, mode="nearest")
            for c in range(3):
                sum_nb = ndimage.uniform_filter(
                    np.where(valid, rgb[:, :, c], 0.0), size=3, mode="nearest"
                )
                avg = np.where(cnt_nb > 1e-5, sum_nb / np.maximum(cnt_nb, 1e-5), rgb[:, :, c])
                rgb[:, :, c] = np.where(ring, avg, rgb[:, :, c])
            valid = dilated
    except ImportError:
        for _ in range(iters):
            if bool(valid.all()):
                break
            dilated = _numpy_dilate3(valid)
            ring = dilated & (~valid)
            if not bool(ring.any()):
                break
            cnt_nb = _numpy_box_sum3(valid.astype(np.float32))
            for c in range(3):
                sum_nb = _numpy_box_sum3(np.where(valid, rgb[:, :, c], 0.0))
                avg = np.where(cnt_nb > 1e-5, sum_nb / np.maximum(cnt_nb, 1e-5), rgb[:, :, c])
                rgb[:, :, c] = np.where(ring, avg, rgb[:, :, c])
            valid = dilated
    out[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out


def _distance_outside_mask(core_mask: np.ndarray, max_steps: int = 5) -> np.ndarray:
    try:
        from scipy import ndimage  # type: ignore

        return ndimage.distance_transform_edt(~core_mask).astype(np.float32)
    except ImportError:
        h, w = core_mask.shape
        dist = np.full((h, w), float(max_steps + 2), dtype=np.float32)
        dist[core_mask] = 0.0
        frontier = core_mask.copy()
        for step in range(1, max_steps + 1):
            nxt = _numpy_dilate3(frontier) & (~frontier)
            if not bool(nxt.any()):
                break
            dist[nxt] = float(step)
            frontier |= nxt
        return dist


def derive_day_icon_rgba(
    rgba: np.ndarray,
    *,
    outline_rgb: tuple[int, int, int] = (20, 24, 36),
    outline_px: float = 2.4,
    border_margin_px: int = 3,
) -> np.ndarray:
    """Derive a matched sunlit Day-mode twin uint8 RGBA array for #F4F7FB light surfaces."""
    arr = rgba.astype(np.float32)
    h, w, _ = arr.shape
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]

    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    max_c = rgb.max(axis=2)
    min_c = rgb.min(axis=2)
    sat = (max_c - min_c) / np.maximum(max_c, 1.0)

    a_norm = alpha / 255.0
    trimmed_a = np.where(
        a_norm < 0.85,
        np.clip((a_norm - 0.14) / (0.85 - 0.14), 0.0, 1.0) * 0.85,
        a_norm,
    )
    dark_haze = (a_norm < 0.55) & (lum < 55.0)
    trimmed_a = np.where(
        dark_haze, trimmed_a * np.clip((lum - 18.0) / 37.0, 0.0, 1.0), trimmed_a
    )

    ink_weight = np.clip((38.0 - lum) / 24.0, 0.0, 1.0) * np.clip((0.42 - sat) / 0.25, 0.0, 1.0)
    color_weight = 1.0 - ink_weight

    r01 = np.clip(rgb / 255.0, 0.0, 1.0)
    lifted = np.power(r01, 0.88) * 255.0
    hi_boost = np.clip((lum - 145.0) / 110.0, 0.0, 1.0)[:, :, None]
    lifted = lifted + hi_boost * 12.0

    l_lum = (
        0.299 * lifted[:, :, 0] + 0.587 * lifted[:, :, 1] + 0.114 * lifted[:, :, 2]
    )[:, :, None]
    sat_boost = 1.0 + 0.14 * np.clip(sat / 0.25, 0.0, 1.0)[:, :, None]
    vivid = l_lum + (lifted - l_lum) * sat_boost

    charcoal = np.array(outline_rgb, dtype=np.float32)[None, None, :]
    recal_rgb = np.clip(
        vivid * color_weight[:, :, None] + charcoal * ink_weight[:, :, None], 0.0, 255.0
    )

    try:
        from PIL import Image, ImageFilter  # type: ignore

        sharp = Image.fromarray(recal_rgb.astype(np.uint8), mode="RGB").filter(
            ImageFilter.UnsharpMask(radius=1.0, percent=45, threshold=4)
        )
        recal_rgb = np.array(sharp, dtype=np.float32)
    except ImportError:
        pass

    margin = max(0, min(int(border_margin_px), min(h, w) // 4))
    if margin > 0:
        trimmed_a[0, :] = 0.0
        trimmed_a[-1, :] = 0.0
        trimmed_a[:, 0] = 0.0
        trimmed_a[:, -1] = 0.0

    core_mask = trimmed_a >= 0.45
    if bool(core_mask.any()) and outline_px > 0.0:
        dist_outside = _distance_outside_mask(core_mask, max_steps=max(4, int(math.ceil(outline_px)) + 2))
        stroke_alpha = np.clip(((outline_px + 0.5) - dist_outside) / 1.15, 0.0, 1.0)
    else:
        stroke_alpha = np.zeros((h, w), dtype=np.float32)

    if margin > 0:
        stroke_alpha[:margin, :] = 0.0
        stroke_alpha[-margin:, :] = 0.0
        stroke_alpha[:, :margin] = 0.0
        stroke_alpha[:, -margin:] = 0.0

    fg_a = trimmed_a
    bg_a = stroke_alpha
    out_a = fg_a + bg_a * (1.0 - fg_a)
    safe_out_a = np.maximum(out_a, 1e-5)
    out_rgb = (
        recal_rgb * fg_a[:, :, None] + charcoal * (bg_a * (1.0 - fg_a))[:, :, None]
    ) / safe_out_a[:, :, None]

    out_rgba = np.dstack(
        [
            np.clip(out_rgb[:, :, 0], 0, 255).astype(np.uint8),
            np.clip(out_rgb[:, :, 1], 0, 255).astype(np.uint8),
            np.clip(out_rgb[:, :, 2], 0, 255).astype(np.uint8),
            np.clip(out_a * 255.0, 0, 255).astype(np.uint8),
        ]
    )
    return _alpha_bleed_rgba(out_rgba, iters=6)


def _read_png_rgba(path: Path) -> np.ndarray:
    try:
        from PIL import Image  # type: ignore

        with Image.open(path) as im:
            return np.array(im.convert("RGBA"), dtype=np.uint8)
    except ImportError:
        if HAS_BLENDER and bpy is not None:
            img = bpy.data.images.load(str(path), check_existing=False)
            try:
                w, h = int(img.size[0]), int(img.size[1])
                px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
                px = np.flipud(px)
                return np.clip(px * 255.0, 0, 255).astype(np.uint8)
            finally:
                bpy.data.images.remove(img)
        raise


def derive_day_icon(
    src: Path | str | Any,
    out_path: Path | str | None = None,
    *,
    outline_rgb: tuple[int, int, int] = (20, 24, 36),
    outline_px: float = 2.4,
    border_margin_px: int = 3,
) -> Any:
    """Generate a matched Day-mode twin icon with crisp dark contour & trimmed night bloom."""
    if isinstance(src, np.ndarray):
        rgba = src.astype(np.uint8)
        day_rgba = derive_day_icon_rgba(
            rgba,
            outline_rgb=outline_rgb,
            outline_px=outline_px,
            border_margin_px=border_margin_px,
        )
        if out_path is not None:
            dest = Path(out_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            write_png_rgba(str(dest), day_rgba)
        return day_rgba

    try:
        from PIL import Image  # type: ignore

        if isinstance(src, Image.Image):
            rgba = np.array(src.convert("RGBA"), dtype=np.uint8)
        else:
            p = Path(src)
            if not p.is_file():
                raise FileNotFoundError(f"Icon file not found: {p}")
            with Image.open(p) as im:
                rgba = np.array(im.convert("RGBA"), dtype=np.uint8)
        day_rgba = derive_day_icon_rgba(
            rgba,
            outline_rgb=outline_rgb,
            outline_px=outline_px,
            border_margin_px=border_margin_px,
        )
        day_im = Image.fromarray(day_rgba, mode="RGBA")
        if out_path is not None:
            dest = Path(out_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            day_im.save(dest, format="PNG", optimize=True)
        return day_im
    except ImportError:
        p = Path(src)
        if not p.is_file():
            raise FileNotFoundError(f"Icon file not found: {p}")
        rgba = _read_png_rgba(p)
        day_rgba = derive_day_icon_rgba(
            rgba,
            outline_rgb=outline_rgb,
            outline_px=outline_px,
            border_margin_px=border_margin_px,
        )
        if out_path is not None:
            dest = Path(out_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            write_png_rgba(str(dest), day_rgba)
        return day_rgba


def _find_split_indices(line_max: np.ndarray, count: int) -> list[int]:
    n = int(len(line_max))
    if count <= 1:
        return []
    splits: list[int] = []
    for k in range(1, count):
        lo = max(1, int(round(n * (k - 0.30) / count)))
        hi = min(n - 1, int(round(n * (k + 0.30) / count)))
        if splits:
            lo = max(lo, splits[-1] + 1)
        if lo >= hi:
            splits.append(int(round(n * k / count)))
            continue
        empty = [i for i in range(lo, hi) if int(line_max[i]) <= 12]
        if empty:
            splits.append((min(empty) + max(empty)) // 2)
        else:
            splits.append(int(lo + int(np.argmin(line_max[lo:hi]))))
    return splits


def slice_style_locked_icon_grid(
    sheet: Path | str | Any,
    names: list[str],
    *,
    cols: int = 2,
    rows: int = 2,
    out_dir: Path | str | None = None,
    day_out_dir: Path | str | None = None,
    size: int = 256,
    content_size: int = 216,
    keep_interior_dark: set[str] | frozenset[str] | None = None,
    hole_min_area_overrides: dict[str, int] | None = None,
    dark_bg_threshold: float = 16.0,
    enclosed_black_threshold: float = 7.0,
    default_hole_min_area: int = 120,
) -> dict[str, dict[str, Any]]:
    """Slice pure-#000000 style-locked icon sheets with outer+enclosed flood-fill (border_max_alpha=0)."""
    from PIL import Image  # type: ignore
    from scipy import ndimage  # type: ignore

    if cols < 1 or rows < 1:
        raise ValueError(f"cols and rows must be >= 1, got cols={cols}, rows={rows}")
    if not names:
        raise ValueError("names must contain at least one icon name")
    if len(names) > cols * rows:
        raise ValueError(f"Received {len(names)} names for a {cols}x{rows} grid")

    if isinstance(sheet, Image.Image):
        im = sheet.convert("RGB")
    else:
        p = Path(sheet)
        if not p.is_file():
            raise FileNotFoundError(f"Icon sheet not found: {p}")
        with Image.open(p) as opened:
            im = opened.convert("RGB")

    arr = np.array(im)
    h, w, _ = arr.shape
    x_splits = [0, *_find_split_indices(arr.max(axis=(0, 2)), cols), w]
    y_splits = [0, *_find_split_indices(arr.max(axis=(1, 2)), rows), h]
    boxes = [
        (x_splits[c], y_splits[r], x_splits[c + 1], y_splits[r + 1])
        for r in range(rows)
        for c in range(cols)
    ]

    keep_set = frozenset(keep_interior_dark or ())
    overrides = dict(hole_min_area_overrides or {})
    night_dir = Path(out_dir) if out_dir is not None else None
    day_dir = Path(day_out_dir) if day_out_dir is not None else None
    if night_dir is not None:
        night_dir.mkdir(parents=True, exist_ok=True)
    if day_dir is not None:
        day_dir.mkdir(parents=True, exist_ok=True)

    struct3 = np.ones((3, 3), dtype=bool)
    results: dict[str, dict[str, Any]] = {}
    for name, box in zip(names, boxes):
        cell = im.crop(box)
        carr = np.array(cell, dtype=np.float32)
        ch, cw, _ = carr.shape
        max_rgb = carr.max(axis=2)
        min_rgb = carr.min(axis=2)
        sat = (max_rgb - min_rgb) / np.maximum(max_rgb, 1.0)

        dark_bg_cand = max_rgb <= dark_bg_threshold
        seeds = np.zeros((ch, cw), dtype=bool)
        seeds[0, :] = dark_bg_cand[0, :]
        seeds[-1, :] = dark_bg_cand[-1, :]
        seeds[:, 0] = dark_bg_cand[:, 0]
        seeds[:, -1] = dark_bg_cand[:, -1]
        bg = ndimage.binary_propagation(seeds, mask=dark_bg_cand, structure=struct3)

        if name not in keep_set:
            min_area = int(overrides.get(name, default_hole_min_area))
            pure_black = (max_rgb <= enclosed_black_threshold) & (~bg)
            labeled, num = ndimage.label(pure_black, structure=struct3)
            if num > 0:
                sizes = ndimage.sum(pure_black, labeled, range(1, num + 1))
                for comp_id, sz in enumerate(sizes, start=1):
                    if sz >= min_area:
                        comp_mask = labeled == comp_id
                        if float(ndimage.distance_transform_edt(comp_mask).max()) >= 3.2:
                            bg |= comp_mask

        dist_from_bg = ndimage.distance_transform_edt(~bg)
        alpha = np.where(bg, 0.0, 255.0)
        outer_glow = (
            (~bg)
            & (dist_from_bg <= 12.0)
            & (max_rgb < 110.0)
            & ((dist_from_bg <= 2.2) | ((sat > 0.25) & (max_rgb < 75.0)) | (max_rgb < 28.0))
        )
        glow_alpha = np.clip((max_rgb - 8.0) / 96.0, 0.0, 1.0) * 255.0
        dist_weight = np.clip((dist_from_bg - 1.4) / 8.0, 0.0, 1.0)
        blended_alpha = np.where(
            max_rgb < 36.0,
            glow_alpha,
            glow_alpha * (1.0 - dist_weight * 0.75) + 255.0 * (dist_weight * 0.75),
        )
        alpha = np.where(outer_glow, np.minimum(alpha, blended_alpha), alpha)

        a_norm = alpha / 255.0
        unpremult_mask = outer_glow & (a_norm > 0.02) & (a_norm < 0.98)
        denom = np.maximum(a_norm, 0.30)[:, :, None]
        rgb = np.where(unpremult_mask[:, :, None], np.clip(carr / denom, 0.0, 255.0), carr)

        fg = alpha >= 24.0
        labeled_fg, num_fg = ndimage.label(fg, structure=struct3)
        if num_fg > 1:
            sizes_fg = ndimage.sum(fg, labeled_fg, range(1, num_fg + 1))
            for cid, sz in enumerate(sizes_fg, start=1):
                if sz < 16:
                    alpha[labeled_fg == cid] = 0.0

        rgba = _alpha_bleed_rgba(
            np.dstack(
                [
                    np.clip(rgb[:, :, 0], 0, 255).astype(np.uint8),
                    np.clip(rgb[:, :, 1], 0, 255).astype(np.uint8),
                    np.clip(rgb[:, :, 2], 0, 255).astype(np.uint8),
                    np.clip(alpha, 0, 255).astype(np.uint8),
                ]
            ),
            iters=8,
        )
        extracted = Image.fromarray(rgba, mode="RGBA")
        ys, xs = np.where(rgba[:, :, 3] > 20)
        if len(xs) > 0 and len(ys) > 0:
            cropped = extracted.crop(
                (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
            )
        else:
            cropped = extracted
        fit = min(max(8, content_size), max(8, size - 4))
        scale = min(fit / max(1, cropped.size[0]), fit / max(1, cropped.size[1]))
        nw = max(1, int(round(cropped.size[0] * scale)))
        nh = max(1, int(round(cropped.size[1] * scale)))
        resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)
        night_im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        night_im.paste(resized, ((size - nw) // 2, (size - nh) // 2), resized)

        na = np.array(night_im)
        border_alpha = _border_max_alpha(na)
        if border_alpha != 0:
            raise ValueError(f"Sliced icon '{name}' violated border_max_alpha == 0 ({border_alpha})")
        entry: dict[str, Any] = {
            "image": night_im,
            "size": (size, size),
            "border_max_alpha": border_alpha,
            "transparent_pct": round(100.0 * float((na[:, :, 3] < 10).sum()) / float(na[:, :, 3].size), 2),
        }
        if night_dir is not None:
            dest = night_dir / f"{name}.png"
            night_im.save(dest, format="PNG", optimize=True)
            entry["path"] = str(dest)
            entry["sha256"] = _sha256_file(dest)
        if day_dir is not None:
            day_dest = day_dir / f"{name}.png"
            day_im = derive_day_icon(night_im, day_dest)
            day_border = _border_max_alpha(np.array(day_im))
            if day_border != 0:
                raise ValueError(f"Day icon '{name}' violated border_max_alpha == 0 ({day_border})")
            entry["day_image"] = day_im
            entry["day_path"] = str(day_dest)
            entry["day_border_max_alpha"] = day_border
            entry["day_sha256"] = _sha256_file(day_dest)
        results[name] = entry
    return results


def extract_character_headshot(
    src: Path | str | Any,
    out_path: Path | str | None = None,
    *,
    size: int = 128,
    crop_override: tuple[float, float, float] | None = None,
    sharpen: bool = True,
) -> Any:
    """Smart upper-center portrait crop -> crisp square RGB character avatar (default 128x128)."""
    from PIL import Image, ImageFilter  # type: ignore

    if size < 16:
        raise ValueError(f"headshot size must be >= 16, got {size}")

    if isinstance(src, Image.Image):
        rgba_im = src.convert("RGBA")
    else:
        p = Path(src)
        if not p.is_file():
            raise FileNotFoundError(f"Portrait file not found: {p}")
        with Image.open(p) as opened:
            rgba_im = opened.convert("RGBA")

    w, h = rgba_im.size
    rgba_arr = np.array(rgba_im)
    rgb_im = rgba_im.convert("RGB")
    rgb_arr = np.array(rgb_im, dtype=np.float32)

    if crop_override is not None:
        cx_f, cy_f, side_f = crop_override
        cx, cy, side = int(round(w * cx_f)), int(round(h * cy_f)), int(round(w * side_f))
    else:
        alpha = rgba_arr[:, :, 3]
        if bool(alpha.min() < 20 and alpha.max() > 200):
            ys, xs = np.where(alpha > 20)
            bx0, bx1 = int(xs.min()), int(xs.max()) + 1
            by0, by1 = int(ys.min()), int(ys.max()) + 1
            cx = int(round(0.5 * (bx0 + bx1)))
            cy = int(round(by0 + 0.24 * max(1, by1 - by0)))
            side = int(round(0.48 * max(1, bx1 - bx0)))
        else:
            prior_cx = w * DEFAULT_HEADSHOT_CROP[0]
            prior_cy = h * DEFAULT_HEADSHOT_CROP[1]
            y0_b, y1_b = int(round(h * 0.06)), max(2, int(round(h * 0.50)))
            x0_b, x1_b = int(round(w * 0.12)), max(2, int(round(w * 0.88)))
            band = rgb_arr[y0_b:y1_b, x0_b:x1_b]
            border_samples = np.concatenate(
                [rgb_arr[0, :, :], rgb_arr[-1, :, :], rgb_arr[:, 0, :], rgb_arr[:, -1, :]],
                axis=0,
            )
            bg_med = np.median(border_samples, axis=0)
            color_diff = np.linalg.norm(band - bg_med[None, None, :], axis=2)
            lum_band = 0.299 * band[:, :, 0] + 0.587 * band[:, :, 1] + 0.114 * band[:, :, 2]
            gy, gx = np.gradient(lum_band) if band.shape[0] > 1 and band.shape[1] > 1 else (0.0, 0.0)
            sal = np.maximum(color_diff - 14.0, 0.0) + 1.4 * np.hypot(gx, gy)
            yy, xx = np.indices(sal.shape, dtype=np.float32)
            abs_x, abs_y = xx + x0_b, yy + y0_b
            prior_w = np.exp(
                -(
                    ((abs_x - prior_cx) / max(1.0, w * 0.28)) ** 2
                    + ((abs_y - prior_cy) / max(1.0, h * 0.20)) ** 2
                )
            )
            weights = sal * prior_w
            w_sum = float(weights.sum())
            if w_sum > 1e-3:
                sal_cx = float((weights * abs_x).sum() / w_sum)
                sal_cy = float((weights * abs_y).sum() / w_sum)
                cx = int(round(max(w * 0.22, min(w * 0.78, 0.35 * prior_cx + 0.65 * sal_cx))))
                cy = int(round(max(h * 0.14, min(h * 0.42, 0.35 * prior_cy + 0.65 * sal_cy))))
            else:
                cx, cy = int(round(prior_cx)), int(round(prior_cy))
            side = int(round(w * DEFAULT_HEADSHOT_CROP[2]))

    side = max(min(64, w, h), min(side, w, h))
    x0 = max(0, min(w - side, cx - side // 2))
    y0 = max(0, min(h - side, cy - side // 2))
    head = rgb_im.crop((x0, y0, x0 + side, y0 + side)).resize((size, size), Image.Resampling.LANCZOS)
    if sharpen:
        head = head.filter(ImageFilter.UnsharpMask(radius=1.1, percent=115, threshold=2))
    if out_path is not None:
        dest = Path(out_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        head.save(dest, format="PNG", optimize=True)
    return head


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _classify_icon_category(name: str) -> str:
    low = name.strip().lower()
    if low.startswith(("potion_", "potion:")):
        return "potion"
    if low.startswith(("upg_", "upgrade_", "upg:", "upgrade:")):
        return "upgrade"
    if low.startswith(("skill_", "skill:")):
        return "skill"
    if low.startswith(("stat_", "stat:")):
        return "stat"
    return "hud"


def audit_icon_uniqueness(
    icons_dir: Path | str | None = None,
    *,
    slot_map: dict[str, Path | str] | None = None,
    hud_dir: Path | str | None = None,
    require_upgrade_tiers: bool = False,
) -> dict[str, Any]:
    """Audit SHA-256 uniqueness across potion/upgrade/skill/stat icons and flag reused HUD icons."""
    if icons_dir is None and slot_map is None:
        raise ValueError("Provide icons_dir and/or slot_map to audit_icon_uniqueness()")

    entries: list[tuple[str, str, Path]] = []
    if icons_dir is not None:
        root = Path(icons_dir)
        if not root.is_dir():
            raise FileNotFoundError(f"Icons directory not found: {root}")
        for png in sorted(root.glob("*.png")):
            entries.append((png.stem, _classify_icon_category(png.stem), png))

    if slot_map is not None:
        for logical_name, raw_path in sorted(slot_map.items()):
            entries.append((logical_name, _classify_icon_category(logical_name), Path(raw_path)))

    hud_hashes: dict[str, list[str]] = defaultdict(list)
    if hud_dir is not None:
        hroot = Path(hud_dir)
        if not hroot.is_dir():
            raise FileNotFoundError(f"HUD icons directory not found: {hroot}")
        for png in sorted(hroot.glob("*.png")):
            hud_hashes[_sha256_file(png)].append(png.stem)

    missing_files: list[str] = []
    hash_to_items: dict[str, list[tuple[str, str]]] = defaultdict(list)
    category_counts: dict[str, int] = defaultdict(int)
    upgrade_tiers: dict[str, set[str]] = defaultdict(set)

    for name, cat, path in entries:
        category_counts[cat] += 1
        m = _UPGRADE_TIER_RE.match(name)
        if m:
            upgrade_tiers[m.group(1).lower()].add(f"t{m.group(2)}")
        if not path.is_file():
            missing_files.append(f"{name} -> {path}")
            continue
        digest = _sha256_file(path)
        hash_to_items[digest].append((name, cat))
        if cat == "hud" and name not in hud_hashes[digest]:
            hud_hashes[digest].append(name)

    duplicate_groups: list[dict[str, Any]] = []
    reused_hud_icons: list[dict[str, Any]] = []
    incomplete_upgrade_tiers: list[dict[str, Any]] = []
    violations: list[str] = []

    for missing in missing_files:
        violations.append(f"missing icon file: {missing}")

    for digest, items in sorted(hash_to_items.items()):
        non_hud = [(n, c) for (n, c) in items if c != "hud"]
        hud_names = sorted(set(hud_hashes.get(digest, [])))
        if non_hud and hud_names:
            offending = sorted({n for (n, _) in non_hud})
            reused_hud_icons.append({"sha256": digest, "icons": offending, "hud_icons": hud_names})
            violations.append(
                f"reused HUD icon ({digest[:12]}): {', '.join(offending)} reuses HUD icon(s) "
                f"{', '.join(hud_names)} — generate distinct bespoke item/potion/upgrade art"
            )
        if len(items) > 1:
            names_sorted = sorted(n for (n, _) in items)
            cats_sorted = sorted({c for (_, c) in items})
            duplicate_groups.append(
                {"sha256": digest, "icons": names_sorted, "categories": cats_sorted}
            )
            violations.append(
                f"duplicate icon SHA-256 ({digest[:12]}): {', '.join(names_sorted)} "
                f"(categories: {', '.join(cats_sorted)})"
            )

    if require_upgrade_tiers:
        for base, tiers in sorted(upgrade_tiers.items()):
            missing_t = [t for t in ("t1", "t2", "t3") if t not in tiers]
            if missing_t:
                incomplete_upgrade_tiers.append({"upgrade": base, "missing_tiers": missing_t})
                violations.append(
                    f"incomplete upgrade evolution for '{base}': missing {', '.join(missing_t)} "
                    "(every upgrade requires distinct T1 -> T2 -> T3 evolution icons)"
                )

    return {
        "ok": len(violations) == 0,
        "checked_count": len(entries),
        "unique_hash_count": len(hash_to_items),
        "category_counts": dict(sorted(category_counts.items())),
        "duplicate_groups": duplicate_groups,
        "reused_hud_icons": reused_hud_icons,
        "incomplete_upgrade_tiers": incomplete_upgrade_tiers,
        "missing_files": missing_files,
        "violations": violations,
    }


def set_bsdf(node, name: str, value) -> None:
    if name in node.inputs:
        node.inputs[name].default_value = value


def make_mat(
    name: str,
    color: tuple[float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.32,
    coat: float = 0.45,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
):
    mat = bpy.data.materials.new(name=name)
    if not getattr(mat, "use_nodes", True):
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    set_bsdf(bsdf, "Base Color", (color[0], color[1], color[2], 1.0))
    set_bsdf(bsdf, "Metallic", metallic)
    set_bsdf(bsdf, "Roughness", roughness)
    set_bsdf(bsdf, "Coat Weight", coat)
    set_bsdf(bsdf, "Coat Roughness", 0.14)
    set_bsdf(bsdf, "Specular IOR Level", 0.55)
    if emission is not None and emission_strength > 0.0:
        set_bsdf(bsdf, "Emission Color", (emission[0], emission[1], emission[2], 1.0))
        set_bsdf(bsdf, "Emission Strength", emission_strength)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def build_materials(skin: str) -> dict[str, bpy.types.Material]:
    pal = SKIN_PALETTES[skin]
    p = pal["primary"]
    s = pal["secondary"]
    d = pal["metal_dark"]
    trim = pal["crest_trim"]
    fill = pal["crest_fill"]
    return {
        "gold": make_mat("StudioGold", (1.0, 0.72, 0.08), metallic=0.88, roughness=0.18, coat=0.60),
        "gold_deep": make_mat("StudioGoldDeep", (0.76, 0.40, 0.03), metallic=0.86, roughness=0.26, coat=0.40),
        "steel": make_mat("StudioSteel", (0.68, 0.76, 0.86), metallic=0.88, roughness=0.18, coat=0.60),
        "steel_dark": make_mat("StudioSteelDark", d, metallic=0.76, roughness=0.30, coat=0.40),
        "obsidian": make_mat("StudioObsidian", fill, metallic=0.28, roughness=0.24, coat=0.65),
        "accent": make_mat(
            "StudioAccent",
            p,
            metallic=0.18,
            roughness=0.18,
            coat=0.75,
            emission=p,
            emission_strength=0.16,
        ),
        "accent_glow": make_mat(
            "StudioAccentGlow",
            p,
            metallic=0.08,
            roughness=0.14,
            coat=0.85,
            emission=p,
            emission_strength=0.45,
        ),
        "secondary": make_mat(
            "StudioSecondary",
            s,
            metallic=0.20,
            roughness=0.20,
            coat=0.75,
            emission=s,
            emission_strength=0.20,
        ),
        "trim": make_mat("StudioTrim", trim, metallic=0.86, roughness=0.22, coat=0.55),
        "ivory": make_mat("StudioIvory", (0.80, 0.78, 0.72), metallic=0.02, roughness=0.36, coat=0.30),
        "parchment": make_mat("StudioParchment", (0.76, 0.58, 0.32), metallic=0.0, roughness=0.52, coat=0.15),
        "crimson": make_mat(
            "StudioCrimson",
            (0.56, 0.025, 0.06),
            metallic=0.10,
            roughness=0.24,
            coat=0.65,
            emission=(0.50, 0.02, 0.05),
            emission_strength=0.12,
        ),
        "emerald": make_mat(
            "StudioEmerald",
            (0.03, 0.56, 0.14),
            metallic=0.08,
            roughness=0.22,
            coat=0.70,
            emission=(0.02, 0.45, 0.10),
            emission_strength=0.14,
        ),
        "leather": make_mat("StudioLeather", (0.28, 0.12, 0.045), metallic=0.02, roughness=0.46, coat=0.22),
        "leather_dark": make_mat("StudioLeatherDark", (0.14, 0.06, 0.02), metallic=0.02, roughness=0.50, coat=0.18),
        "amber": make_mat(
            "StudioAmber",
            (0.95, 0.42, 0.03),
            metallic=0.12,
            roughness=0.20,
            coat=0.75,
            emission=(0.90, 0.38, 0.02),
            emission_strength=0.28,
        ),
        "glass": make_mat(
            "StudioGlass",
            (0.46, 0.76, 0.94),
            metallic=0.06,
            roughness=0.10,
            coat=1.0,
            emission=(0.18, 0.52, 0.85),
            emission_strength=0.12,
        ),
        "wood": make_mat("StudioWood", (0.22, 0.10, 0.035), metallic=0.0, roughness=0.54, coat=0.15),
        "violet": make_mat(
            "StudioViolet",
            (0.32, 0.08, 0.86),
            metallic=0.18,
            roughness=0.18,
            coat=0.80,
            emission=(0.30, 0.08, 0.82),
            emission_strength=0.35,
        ),
    }


def setup_studio_scene(skin: str, size: int) -> tuple[bpy.types.Scene, bpy.types.Collection, bpy.types.Object]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # Calibrated studio softbox HDRI gradient so metals catch rich dark-to-bright reflections without blowing out
    world = bpy.data.worlds.new("IconStudioWorld")
    scene.world = world
    if not getattr(world, "use_nodes", True):
        world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    bg = wnt.nodes.new("ShaderNodeBackground")
    tc = wnt.nodes.new("ShaderNodeTexCoord")
    sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = wnt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.06, 0.09, 0.15, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.45)
    e_mid.color = (0.22, 0.28, 0.40, 1.0)
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = (0.72, 0.78, 0.88, 1.0)
    bg.inputs["Strength"].default_value = 0.90
    wnt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])

    # Dedicated subject collection cleared between icons
    subj_col = bpy.data.collections.new("IconSubject")
    scene.collection.children.link(subj_col)

    # 3-Point + Bounce studio lights
    pal = SKIN_PALETTES[skin]

    def add_area(name: str, loc: tuple[float, float, float], energy: float, color: tuple[float, float, float], area_size: float):
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.color = color
        ldata.size = area_size
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = Vector(loc)
        lobj.rotation_euler = (Vector((0.0, 0.0, 0.0)) - lobj.location).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lobj)

    add_area("KeyLight", (-2.6, -3.4, 3.2), 145.0, (1.0, 0.96, 0.90), 3.4)
    add_area("FillLight", (3.2, -2.8, 1.4), 62.0, (0.72, 0.86, 1.0), 4.6)
    add_area("RimLightPrimary", (2.0, 3.0, 2.5), 135.0, pal["rim_light"], 2.8)
    add_area("RimLightSecondary", (-2.2, 2.8, 1.8), 90.0, (1.0, 0.82, 0.42), 2.8)
    add_area("FrontBounce", (0.0, -4.2, -1.0), 34.0, (0.94, 0.97, 1.0), 4.2)

    cam_data = bpy.data.cameras.new("IconStudioCam")
    cam_data.type = "ORTHO"
    cam_data.clip_start = 0.1
    cam_data.clip_end = 100.0
    cam_obj = bpy.data.objects.new("IconStudioCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    for candidate in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"):
        try:
            scene.render.engine = candidate
            break
        except Exception:
            continue

    if scene.render.engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 16
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True
    elif scene.render.engine == "CYCLES":
        scene.cycles.samples = 12
        scene.cycles.device = "CPU"

    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 6
    scene.render.film_transparent = True
    for vt in ("AgX", "Standard"):
        try:
            scene.view_settings.view_transform = vt
            break
        except Exception:
            continue
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
        try:
            scene.view_settings.look = lk
            break
        except Exception:
            continue
    scene.view_settings.exposure = 0.15
    scene.view_settings.gamma = 1.0

    return scene, subj_col, cam_obj


def clear_subject(subj_col: bpy.types.Collection) -> None:
    for obj in list(subj_col.objects):
        mesh = obj.data if obj.type == "MESH" else None
        bpy.data.objects.remove(obj, do_unlink=True)
        if mesh is not None and mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def link_bm(
    subj_col: bpy.types.Collection,
    name: str,
    bm: bmesh.types.BMesh,
    mat: bpy.types.Material,
    loc: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel_width: float = 0.0,
    bevel_segments: int = 2,
    smooth: bool = True,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
    obj.data.materials.append(mat)
    subj_col.objects.link(obj)
    if bevel_width > 0.0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel_width
        mod.segments = bevel_segments
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(26.0)
        mod.harden_normals = False
    if smooth and hasattr(obj.data, "shade_smooth"):
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj


def make_box(
    subj_col,
    name: str,
    sx: float,
    sy: float,
    sz: float,
    mat,
    loc=(0.0, 0.0, 0.0),
    rot_deg=(0.0, 0.0, 0.0),
    bevel: float = 0.04,
):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
    return link_bm(subj_col, name, bm, mat, loc=loc, rot_deg=rot_deg, bevel_width=bevel, smooth=True)


def make_cyl(
    subj_col,
    name: str,
    r1: float,
    r2: float,
    depth: float,
    segs: int,
    mat,
    loc=(0.0, 0.0, 0.0),
    rot_deg=(0.0, 0.0, 0.0),
    bevel: float = 0.025,
):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=r2,
        depth=depth,
    )
    return link_bm(subj_col, name, bm, mat, loc=loc, rot_deg=rot_deg, bevel_width=bevel, smooth=True)


def make_sphere(
    subj_col,
    name: str,
    radius: float,
    mat,
    loc=(0.0, 0.0, 0.0),
    scale=(1.0, 1.0, 1.0),
    rot_deg=(0.0, 0.0, 0.0),
    segs: int = 24,
    rings: int = 16,
):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius)
    for v in bm.verts:
        v.co.x *= scale[0]
        v.co.y *= scale[1]
        v.co.z *= scale[2]
    return link_bm(subj_col, name, bm, mat, loc=loc, rot_deg=rot_deg, bevel_width=0.0, smooth=True)


def make_torus(
    subj_col,
    name: str,
    major_r: float,
    minor_r: float,
    mat,
    loc=(0.0, 0.0, 0.0),
    rot_deg=(0.0, 0.0, 0.0),
    major_segs: int = 36,
    minor_segs: int = 16,
    arc_rad: float = math.tau,
):
    bm = bmesh.new()
    rings = []
    closed = arc_rad >= math.tau - 1e-4
    steps = major_segs if closed else major_segs + 1
    for i in range(steps):
        t = (i / major_segs) * arc_rad
        cx, cy = math.cos(t), math.sin(t)
        ring = []
        for j in range(minor_segs):
            p = (j / minor_segs) * math.tau
            rr = major_r + minor_r * math.cos(p)
            zz = minor_r * math.sin(p)
            ring.append(bm.verts.new((rr * cx, rr * cy, zz)))
        rings.append(ring)
    count = major_segs if closed else major_segs
    for i in range(count):
        r0 = rings[i]
        r1 = rings[(i + 1) % len(rings)]
        for j in range(minor_segs):
            j1 = (j + 1) % minor_segs
            bm.faces.new((r0[j], r1[j], r1[j1], r0[j1]))
    if not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    return link_bm(subj_col, name, bm, mat, loc=loc, rot_deg=rot_deg, bevel_width=0.0, smooth=True)


def make_extruded_poly(
    subj_col,
    name: str,
    pts_xz: list[tuple[float, float]],
    depth_y: float,
    mat,
    loc=(0.0, 0.0, 0.0),
    rot_deg=(0.0, 0.0, 0.0),
    bevel: float = 0.03,
    smooth: bool = True,
):
    bm = bmesh.new()
    hy = depth_y * 0.5
    front = [bm.verts.new((x, -hy, z)) for (x, z) in pts_xz]
    back = [bm.verts.new((x, hy, z)) for (x, z) in pts_xz]
    bm.faces.new(front)
    bm.faces.new(list(reversed(back)))
    n = len(pts_xz)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((front[i], back[i], back[j], front[j]))
    return link_bm(subj_col, name, bm, mat, loc=loc, rot_deg=rot_deg, bevel_width=bevel, smooth=smooth)


# ---------------------------------------------------------------------------
# 19 Multi-Part Sculpted 3D Icons + 3D Chrome Builders
# ---------------------------------------------------------------------------

def build_icon_crown(col, m):
    # Royal headband circlet
    make_cyl(col, "BaseBand", 0.92, 0.98, 0.34, 32, m["gold_deep"], loc=(0, 0, -0.52), bevel=0.03)
    make_torus(col, "BaseRim", 0.96, 0.09, m["gold"], loc=(0, 0, -0.68), rot_deg=(0, 0, 0))
    # 5 flared crown prongs with faceted jewel tips
    for idx in range(5):
        ang = math.radians(idx * 72.0 - 90.0)
        x = math.cos(ang) * 0.86
        y = math.sin(ang) * 0.86
        is_front = idx == 0
        h = 0.92 if is_front else 0.72
        tilt_out = 16.0
        rx = -math.sin(ang) * tilt_out
        ry = math.cos(ang) * tilt_out
        make_cyl(col, f"Prong_{idx}", 0.24, 0.10, h, 8, m["gold"], loc=(x * 1.05, y * 1.05, -0.04), rot_deg=(rx, ry, 0), bevel=0.02)
        make_sphere(col, f"CrownOrb_{idx}", 0.16 if is_front else 0.13, m["accent_glow"] if is_front else m["gold"], loc=(x * 1.24, y * 1.24, 0.42 if is_front else 0.34))
    # Front central diamond jewel & trim bezel
    make_box(col, "FrontGemBezel", 0.38, 0.18, 0.38, m["gold"], loc=(0, -0.96, -0.45), rot_deg=(0, 45, 0), bevel=0.03)
    make_box(col, "FrontGem", 0.26, 0.22, 0.26, m["accent_glow"], loc=(0, -1.0, -0.45), rot_deg=(0, 45, 0), bevel=0.03)
    # Velvet cushion crown interior
    make_sphere(col, "Cushion", 0.78, m["crimson"], loc=(0, 0, -0.18), scale=(1.0, 1.0, 0.62))


def build_icon_swords(col, m):
    def add_blade(prefix: str, roll_deg: float, hilt_mat, blade_mat):
        # Tapered broadsword blade + central fuller ridge
        pts = [(-0.14, -0.35), (0.14, -0.35), (0.11, 0.82), (0.0, 1.28), (-0.11, 0.82)]
        obj = make_extruded_poly(col, f"{prefix}_Blade", pts, 0.11, blade_mat, rot_deg=(0, roll_deg, 0), bevel=0.025)
        ridge = make_box(col, f"{prefix}_Fuller", 0.05, 0.14, 1.15, m["gold"], loc=(0, 0, 0.34), rot_deg=(0, roll_deg, 0), bevel=0.01)
        # Rotate children nicely by placing in local coords via pivot math
        rad = math.radians(roll_deg)
        def rot_pos(px: float, py: float, pz: float):
            return (px * math.cos(rad) + pz * math.sin(rad), py, -px * math.sin(rad) + pz * math.cos(rad))
        ridge.location = Vector(rot_pos(0, 0, 0.34))
        guard = make_box(col, f"{prefix}_Guard", 0.66, 0.18, 0.14, hilt_mat, loc=rot_pos(0, 0, -0.36), rot_deg=(0, roll_deg, 0), bevel=0.03)
        grip = make_cyl(col, f"{prefix}_Grip", 0.075, 0.085, 0.44, 12, m["leather"], loc=rot_pos(0, 0, -0.64), rot_deg=(0, roll_deg, 0), bevel=0.015)
        pommel = make_sphere(col, f"{prefix}_Pommel", 0.13, m["accent_glow"], loc=rot_pos(0, 0, -0.92), scale=(1.0, 0.85, 1.0))
        _ = (obj, guard, grip, pommel)

    add_blade("SwordA", 38.0, m["gold"], m["steel"])
    add_blade("SwordB", -38.0, m["gold"], m["steel"])
    # Crisp subtle gold center stud on blade crossing
    make_box(col, "ClashCore", 0.16, 0.18, 0.16, m["accent_glow"], loc=(0, -0.14, 0.08), rot_deg=(18, 45, 0), bevel=0.02)


def build_icon_battle(col, m):
    # Hexagonal shield emblem backing + crossed crimson war axes
    make_cyl(col, "BackEmblem", 0.96, 0.96, 0.20, 6, m["obsidian"], loc=(0, 0.16, 0.0), rot_deg=(90, 0, 0), bevel=0.04)
    make_cyl(col, "BackEmblemTrim", 0.84, 0.84, 0.24, 6, m["trim"], loc=(0, 0.15, 0.0), rot_deg=(90, 0, 0), bevel=0.03)
    make_cyl(col, "BackInner", 0.72, 0.72, 0.27, 6, m["steel_dark"], loc=(0, 0.14, 0.0), rot_deg=(90, 0, 0), bevel=0.02)
    for idx, roll in enumerate((-36.0, 36.0)):
        rad = math.radians(roll)
        def rpos(px, py, pz):
            return (px * math.cos(rad) + pz * math.sin(rad), py, -px * math.sin(rad) + pz * math.cos(rad))
        make_cyl(col, f"AxeShaft_{idx}", 0.07, 0.075, 1.85, 12, m["wood"], loc=rpos(0, -0.14 - idx * 0.05, 0.0), rot_deg=(0, roll, 0), bevel=0.015)
        blade_pts = [(0.02, 0.22), (0.48, 0.45), (0.56, 0.08), (0.46, -0.24), (0.02, -0.06)]
        if roll < 0:
            blade_pts = [(-x, z) for (x, z) in blade_pts]
        make_extruded_poly(col, f"AxeBlade_{idx}", blade_pts, 0.12, m["steel"], loc=rpos(0, -0.14 - idx * 0.05, 0.45), rot_deg=(0, roll, 0), bevel=0.02)
        make_sphere(col, f"AxeCap_{idx}", 0.11, m["gold"], loc=rpos(0, -0.14 - idx * 0.05, 0.96))
    make_box(col, "ClashSpark", 0.30, 0.22, 0.30, m["crimson"], loc=(0, -0.32, 0.04), rot_deg=(0, 45, 0), bevel=0.03)


def build_icon_gem(col, m):
    # Multi-faceted brilliant-cut anime crystal diamond
    bm = bmesh.new()
    top_ring = []
    mid_ring = []
    segs = 8
    for i in range(segs):
        a = (i / segs) * math.tau + math.pi / 8.0
        top_ring.append(bm.verts.new((0.58 * math.cos(a), 0.58 * math.sin(a), 0.55)))
        mid_ring.append(bm.verts.new((1.00 * math.cos(a), 1.00 * math.sin(a), 0.15)))
    tip = bm.verts.new((0.0, 0.0, -1.08))
    bm.faces.new(top_ring)
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((top_ring[i], mid_ring[i], mid_ring[j], top_ring[j]))
        bm.faces.new((mid_ring[i], tip, mid_ring[j]))
    link_bm(col, "DiamondBody", bm, m["accent_glow"], bevel_width=0.015, smooth=False)
    # Floating metallic facet collar & small orbiting crystal shards
    make_torus(col, "GemHalo", 1.18, 0.045, m["gold"], rot_deg=(28, -22, 0))
    for k, pos in enumerate(((0.95, -0.3, 0.85), (-0.98, 0.2, -0.55))):
        make_box(col, f"Shard_{k}", 0.18, 0.18, 0.32, m["secondary"], loc=pos, rot_deg=(25, 45, 15), bevel=0.02)


def build_icon_coin(col, m):
    # Thick minted gold coin with stepped chamfered rim + raised star crest + floating 4-point sparkle
    make_cyl(col, "CoinDisc", 1.02, 1.02, 0.28, 32, m["gold"], rot_deg=(90, 0, 0), bevel=0.04)
    make_torus(col, "CoinRim", 0.90, 0.08, m["gold_deep"], loc=(0, -0.11, 0), rot_deg=(90, 0, 0))
    make_cyl(col, "CoinFace", 0.74, 0.74, 0.30, 28, m["gold"], loc=(0, 0, 0), rot_deg=(90, 0, 0), bevel=0.02)
    # Embossed 4-point emblem diamond on front face
    make_box(col, "CoinCrestA", 0.44, 0.38, 0.44, m["gold_deep"], loc=(0, 0, 0), rot_deg=(0, 45, 0), bevel=0.03)
    make_box(col, "CoinCrestCore", 0.22, 0.42, 0.22, m["accent_glow"], loc=(0, 0, 0), rot_deg=(0, 45, 0), bevel=0.02)
    make_box(col, "SparkleV", 0.09, 0.09, 0.32, m["accent_glow"], loc=(1.12, -0.18, 0.90), bevel=0.02)
    make_box(col, "SparkleH", 0.32, 0.09, 0.09, m["accent_glow"], loc=(1.12, -0.18, 0.90), bevel=0.02)


def build_icon_shield(col, m):
    # Sculpted curved kite shield + rim + raised boss emblem
    pts = [
        (-0.82, 0.72),
        (0.0, 0.96),
        (0.82, 0.72),
        (0.76, -0.18),
        (0.0, -1.04),
        (-0.76, -0.18),
    ]
    make_extruded_poly(col, "ShieldBody", pts, 0.26, m["steel_dark"], bevel=0.04)
    inner_pts = [(x * 0.82, z * 0.82) for (x, z) in pts]
    make_extruded_poly(col, "ShieldFace", inner_pts, 0.32, m["accent"], bevel=0.03)
    rim_pts = [(x * 1.03, z * 1.03) for (x, z) in pts]
    make_extruded_poly(col, "ShieldRim", rim_pts, 0.20, m["gold"], loc=(0, 0.04, 0), bevel=0.035)
    # Center boss medallion
    make_cyl(col, "BossRing", 0.34, 0.34, 0.40, 20, m["gold"], loc=(0, -0.05, 0.08), rot_deg=(90, 0, 0), bevel=0.03)
    make_sphere(col, "BossGem", 0.20, m["accent_glow"], loc=(0, -0.22, 0.08), scale=(1.0, 0.65, 1.0))


def build_icon_shop(col, m):
    # Merchant storefront stall with striped scalloped awning + counter + lantern
    make_box(col, "BackWall", 1.50, 0.80, 1.10, m["ivory"], loc=(0, 0.16, -0.25), bevel=0.04)
    make_box(col, "Counter", 1.68, 1.05, 0.38, m["wood"], loc=(0, 0.0, -0.62), bevel=0.04)
    make_box(col, "CounterTrim", 1.72, 1.08, 0.10, m["gold"], loc=(0, 0.0, -0.44), bevel=0.02)
    # Striped 5-scallop awning
    for idx in range(5):
        x = (idx - 2) * 0.34
        mat = m["crimson"] if idx % 2 == 0 else m["ivory"]
        make_box(col, f"AwningTile_{idx}", 0.34, 1.15, 0.16, mat, loc=(x, -0.04, 0.56), rot_deg=(28, 0, 0), bevel=0.03)
        make_cyl(col, f"AwningScallop_{idx}", 0.17, 0.17, 0.18, 16, mat, loc=(x, -0.54, 0.30), rot_deg=(90, 0, 0), bevel=0.02)
    make_box(col, "RoofCap", 1.78, 0.30, 0.22, m["gold"], loc=(0, 0.42, 0.78), bevel=0.03)
    make_sphere(col, "SignGem", 0.24, m["accent_glow"], loc=(0, -0.42, -0.02), scale=(1.25, 0.65, 0.9))


def build_icon_summon(col, m):
    # Winged celestial star-prism above concentric portal halo
    make_torus(col, "BaseHalo", 0.92, 0.09, m["gold"], loc=(0, 0, -0.64), rot_deg=(72, 0, 0))
    make_torus(col, "InnerHalo", 0.68, 0.055, m["accent_glow"], loc=(0, 0, -0.58), rot_deg=(72, 0, 0))
    # Octahedral star crystal
    bm = bmesh.new()
    top = bm.verts.new((0, 0, 0.92))
    bot = bm.verts.new((0, 0, -0.38))
    mid = [
        bm.verts.new((0.46, 0, 0.28)),
        bm.verts.new((0, 0.46, 0.28)),
        bm.verts.new((-0.46, 0, 0.28)),
        bm.verts.new((0, -0.46, 0.28)),
    ]
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((top, mid[i], mid[j]))
        bm.faces.new((bot, mid[j], mid[i]))
    link_bm(col, "StarCrystal", bm, m["accent_glow"], bevel_width=0.02, smooth=False)
    # Twin sculpted wings
    wing_pts = [(0.18, 0.10), (1.05, 0.72), (0.90, 0.25), (1.12, 0.14), (0.68, -0.18), (0.20, -0.10)]
    make_extruded_poly(col, "WingR", wing_pts, 0.10, m["gold"], loc=(0.24, 0.06, 0.26), rot_deg=(0, 0, -10), bevel=0.02)
    wing_pts_l = [(-x, z) for (x, z) in wing_pts]
    make_extruded_poly(col, "WingL", wing_pts_l, 0.10, m["gold"], loc=(-0.24, 0.06, 0.26), rot_deg=(0, 0, 10), bevel=0.02)


def build_icon_portal(col, m):
    # Carved outer arch ring + glowing swirling vortex core + floating keystone shards
    make_torus(col, "OuterGate", 0.92, 0.20, m["steel_dark"], rot_deg=(90, 0, 0))
    make_torus(col, "GateTrim", 0.80, 0.075, m["gold"], loc=(0, -0.06, 0), rot_deg=(90, 0, 0))
    make_cyl(col, "VortexDisc", 0.72, 0.72, 0.14, 32, m["accent_glow"], rot_deg=(90, 0, 0), bevel=0.02)
    make_torus(col, "InnerSwirlA", 0.46, 0.06, m["secondary"], loc=(0, -0.09, 0), rot_deg=(90, 18, 0))
    make_torus(col, "InnerSwirlB", 0.24, 0.05, m["ivory"], loc=(0, -0.12, 0), rot_deg=(90, -24, 0))
    for i in range(4):
        ang = math.radians(i * 90.0 + 45.0)
        make_box(col, f"Rune_{i}", 0.20, 0.22, 0.28, m["gold"], loc=(math.cos(ang) * 0.95, -0.08, math.sin(ang) * 0.95), rot_deg=(0, math.degrees(ang), 0), bevel=0.02)


def build_icon_spark(col, m):
    # Bold beveled 3D lightning bolt + energy ring + floating sparks
    pts = [
        (0.24, 1.06),
        (-0.56, 0.08),
        (-0.04, 0.06),
        (-0.34, -1.08),
        (0.60, -0.04),
        (0.06, -0.02),
    ]
    make_extruded_poly(col, "BoltCore", pts, 0.26, m["amber"], bevel=0.04)
    inner = [(x * 0.72, z * 0.84) for (x, z) in pts]
    make_extruded_poly(col, "BoltInner", inner, 0.30, m["ivory"], bevel=0.02)
    make_torus(col, "SparkHalo", 1.02, 0.045, m["accent_glow"], rot_deg=(58, -32, 0))
    make_box(col, "MiniSparkA", 0.18, 0.18, 0.18, m["accent_glow"], loc=(0.76, -0.18, 0.65), rot_deg=(0, 45, 0), bevel=0.02)
    make_box(col, "MiniSparkB", 0.15, 0.15, 0.15, m["gold"], loc=(-0.74, -0.18, -0.62), rot_deg=(0, 45, 0), bevel=0.02)


def build_icon_clover(col, m):
    # Sculpted four-leaf lucky emerald clover + curved stem + gold sparkle studs
    for i in range(4):
        ang = math.radians(i * 90.0 + 45.0)
        cx, cz = math.cos(ang) * 0.44, math.sin(ang) * 0.44
        # Two overlapping plump spheres per heart lobe
        px, pz = -math.sin(ang) * 0.17, math.cos(ang) * 0.17
        make_sphere(col, f"LeafL_{i}", 0.36, m["emerald"], loc=(cx + px, -0.04, cz + pz), scale=(1.0, 0.56, 1.0))
        make_sphere(col, f"LeafR_{i}", 0.36, m["emerald"], loc=(cx - px, -0.04, cz - pz), scale=(1.0, 0.56, 1.0))
    make_cyl(col, "Stem", 0.09, 0.13, 0.84, 14, m["emerald"], loc=(0.12, 0.04, -0.68), rot_deg=(0, 18, 0), bevel=0.02)
    make_sphere(col, "CenterDew", 0.18, m["gold"], loc=(0, -0.18, 0.0), scale=(1.0, 0.65, 1.0))
    make_box(col, "LuckSpark", 0.22, 0.22, 0.22, m["gold"], loc=(0.82, -0.22, 0.78), rot_deg=(0, 45, 0), bevel=0.02)


def build_icon_potion(col, m):
    # Alchemist glass flask + luminous liquid sphere + wide collar + cork + leather strap
    make_sphere(col, "FlaskGlass", 0.78, m["glass"], loc=(0, 0, -0.28), scale=(1.05, 0.90, 0.94))
    make_sphere(col, "LiquidCore", 0.64, m["accent_glow"], loc=(0, 0, -0.32), scale=(1.02, 0.86, 0.86))
    make_cyl(col, "Neck", 0.28, 0.32, 0.48, 24, m["glass"], loc=(0, 0, 0.56), bevel=0.02)
    make_torus(col, "LipRing", 0.34, 0.08, m["gold"], loc=(0, 0, 0.80))
    make_cyl(col, "Cork", 0.22, 0.28, 0.36, 18, m["leather"], loc=(0, 0, 0.96), bevel=0.03)
    make_torus(col, "NeckStrap", 0.32, 0.055, m["leather_dark"], loc=(0, 0, 0.46))
    make_box(col, "BottleTag", 0.30, 0.14, 0.30, m["gold"], loc=(0.36, -0.52, -0.18), rot_deg=(0, 45, 0), bevel=0.02)


def build_icon_backpack(col, m):
    # Sculpted leather adventure pack + overlapping top flap + dual straps + gold buckles
    make_box(col, "PackBody", 1.24, 0.88, 1.38, m["leather"], loc=(0, 0.04, -0.12), bevel=0.16)
    make_box(col, "TopFlap", 1.30, 0.96, 0.52, m["leather_dark"], loc=(0, -0.02, 0.46), rot_deg=(8, 0, 0), bevel=0.12)
    make_box(col, "FrontPocket", 0.92, 0.34, 0.58, m["leather_dark"], loc=(0, -0.46, -0.36), bevel=0.08)
    for sx in (-0.36, 0.36):
        make_box(col, f"Strap_{sx}", 0.16, 0.18, 0.72, m["leather_dark"], loc=(sx, -0.48, 0.22), bevel=0.02)
        make_box(col, f"Buckle_{sx}", 0.24, 0.20, 0.22, m["gold"], loc=(sx, -0.52, 0.05), bevel=0.03)
    make_torus(col, "CarryHandle", 0.28, 0.075, m["gold"], loc=(0, 0.02, 0.82), rot_deg=(90, 0, 0), arc_rad=math.pi)


def build_icon_scroll(col, m):
    # Rolled diagonal parchment scroll + curled ends + turned gold rod finials + wax seal
    rot = (0, 22, 0)
    make_box(col, "ParchmentSheet", 1.05, 0.22, 1.36, m["parchment"], rot_deg=rot, bevel=0.04)
    make_cyl(col, "TopRoll", 0.24, 0.24, 1.24, 24, m["parchment"], loc=(-0.26, -0.06, 0.68), rot_deg=(0, 90 + 22, 0), bevel=0.03)
    make_cyl(col, "BotRoll", 0.24, 0.24, 1.24, 24, m["parchment"], loc=(0.26, -0.06, -0.68), rot_deg=(0, 90 + 22, 0), bevel=0.03)
    for lx, lz in ((-0.86, 0.92), (0.32, 0.44), (-0.32, -0.44), (0.86, -0.92)):
        make_sphere(col, f"Cap_{lx}_{lz}", 0.16, m["gold"], loc=(lx, -0.06, lz))
    # Ribbon + crimson wax seal
    make_box(col, "RibbonBand", 1.10, 0.28, 0.20, m["crimson"], rot_deg=rot, bevel=0.02)
    make_cyl(col, "WaxSeal", 0.28, 0.28, 0.16, 20, m["crimson"], loc=(0, -0.18, 0), rot_deg=(90, 0, 0), bevel=0.03)
    make_box(col, "SealCrest", 0.18, 0.18, 0.18, m["gold"], loc=(0, -0.25, 0), rot_deg=(0, 45, 0), bevel=0.02)


def build_icon_gear(col, m):
    # Precision machined 8-tooth cogwheel + recessed inner ring + glowing center core
    make_torus(col, "GearRing", 0.68, 0.19, m["steel"], rot_deg=(90, 0, 0))
    make_cyl(col, "GearWeb", 0.62, 0.62, 0.24, 24, m["steel_dark"], rot_deg=(90, 0, 0), bevel=0.02)
    for i in range(8):
        ang = math.radians(i * 45.0)
        tx, tz = math.cos(ang) * 0.90, math.sin(ang) * 0.90
        make_box(col, f"Tooth_{i}", 0.28, 0.30, 0.26, m["steel"], loc=(tx, 0, tz), rot_deg=(0, -math.degrees(ang), 0), bevel=0.035)
    make_torus(col, "HubTrim", 0.34, 0.06, m["gold"], loc=(0, -0.10, 0), rot_deg=(90, 0, 0))
    make_sphere(col, "HubCore", 0.22, m["accent_glow"], loc=(0, -0.12, 0), scale=(1.0, 0.6, 1.0))


def build_icon_quest(col, m):
    # Tilted quest board + ornate clip + floating bold 3D golden exclamation emblem
    make_box(col, "QuestBoard", 1.28, 0.20, 1.60, m["obsidian"], rot_deg=(0, -10, 0), bevel=0.06)
    make_box(col, "QuestSheet", 1.06, 0.24, 1.34, m["parchment"], loc=(0, -0.02, -0.04), rot_deg=(0, -10, 0), bevel=0.04)
    make_box(col, "BoardClip", 0.56, 0.28, 0.26, m["gold"], loc=(-0.12, -0.06, 0.78), rot_deg=(0, -10, 0), bevel=0.04)
    make_cyl(col, "ExclaimStem", 0.14, 0.08, 0.66, 12, m["gold"], loc=(0.06, -0.28, 0.16), bevel=0.02)
    make_sphere(col, "ExclaimDot", 0.14, m["accent_glow"], loc=(0.06, -0.28, -0.36))


def build_icon_codex(col, m):
    # Open arcane grimoire tome with arched twin pages, gilded cover & floating glyph gem
    make_box(col, "CoverL", 0.88, 1.24, 0.14, m["obsidian"], loc=(-0.44, 0.06, -0.18), rot_deg=(18, -22, 0), bevel=0.03)
    make_box(col, "CoverR", 0.88, 1.24, 0.14, m["obsidian"], loc=(0.44, 0.06, -0.18), rot_deg=(18, 22, 0), bevel=0.03)
    make_box(col, "PageL", 0.78, 1.12, 0.14, m["ivory"], loc=(-0.40, 0.02, -0.08), rot_deg=(18, -18, 0), bevel=0.03)
    make_box(col, "PageR", 0.78, 1.12, 0.14, m["ivory"], loc=(0.40, 0.02, -0.08), rot_deg=(18, 18, 0), bevel=0.03)
    make_cyl(col, "Spine", 0.13, 0.13, 1.26, 16, m["gold"], loc=(0, 0.06, -0.28), rot_deg=(72, 0, 0), bevel=0.02)
    make_box(col, "Bookmark", 0.16, 0.56, 0.05, m["crimson"], loc=(0.24, -0.58, -0.46), rot_deg=(48, 0, 0), bevel=0.01)
    make_box(col, "ArcaneGlyph", 0.34, 0.34, 0.34, m["accent_glow"], loc=(0, -0.18, 0.56), rot_deg=(18, 45, 0), bevel=0.03)


def build_icon_rewards(col, m):
    # Ornate open treasure chest with curved lid + brass ribs + glowing treasure pile
    make_box(col, "ChestBase", 1.38, 0.92, 0.72, m["wood"], loc=(0, 0.04, -0.42), bevel=0.05)
    for bx in (-0.54, 0.0, 0.54):
        make_box(col, f"BaseBand_{bx}", 0.14, 0.98, 0.76, m["gold"], loc=(bx, 0.04, -0.42), bevel=0.02)
    make_box(col, "ChestTrim", 1.46, 0.98, 0.12, m["gold"], loc=(0, 0.04, -0.06), bevel=0.02)
    # Tilted open curved lid
    make_cyl(col, "ChestLid", 0.46, 0.46, 1.38, 24, m["crimson"], loc=(0, 0.42, 0.42), rot_deg=(0, 90, 22), bevel=0.03)
    for bx in (-0.54, 0.54):
        make_cyl(col, f"LidBand_{bx}", 0.49, 0.49, 0.14, 24, m["gold"], loc=(bx, 0.42, 0.42), rot_deg=(0, 90, 22), bevel=0.02)
    # Treasure coins & glowing jewel spilling out
    for px, pz, r in ((-0.26, 0.02, 0.22), (0.04, 0.12, 0.28), (0.30, 0.04, 0.22)):
        make_sphere(col, f"LootOrb_{px}", r, m["amber"], loc=(px, -0.10, pz), scale=(1.0, 0.85, 0.85))
    make_box(col, "LockPlate", 0.26, 0.14, 0.30, m["gold"], loc=(0, -0.46, -0.14), bevel=0.03)


def build_icon_deck(col, m):
    # Three fanned collector cards with stepped metallic borders & glowing center gem
    specs = [(-18.0, -0.34, 0.18, m["steel"]), (0.0, 0.0, 0.0, m["gold"]), (18.0, 0.34, -0.18, m["accent"])]
    for idx, (roll, dx, dy, rim_mat) in enumerate(specs):
        make_box(col, f"CardRim_{idx}", 0.88, 0.10, 1.24, rim_mat, loc=(dx, dy, 0.0), rot_deg=(0, roll, 0), bevel=0.04)
        make_box(col, f"CardFace_{idx}", 0.72, 0.12, 1.06, m["obsidian"], loc=(dx, dy - 0.02, 0.0), rot_deg=(0, roll, 0), bevel=0.02)
    make_box(col, "DeckCrest", 0.34, 0.18, 0.34, m["accent_glow"], loc=(0.34, -0.26, 0.04), rot_deg=(0, 45 + 18, 0), bevel=0.03)


# ---------------------------------------------------------------------------
# 4 Sleek Chrome Elements
# ---------------------------------------------------------------------------

def build_chrome_corner_bracket(col, m):
    # Crisp architectural chamfered L-corner bracket with luminous accent inlay
    pts = [(-0.92, 0.92), (0.92, 0.92), (0.72, 0.58), (-0.58, 0.58), (-0.58, -0.72), (-0.92, -0.92)]
    make_extruded_poly(col, "BracketBase", pts, 0.18, m["obsidian"], bevel=0.035)
    trim_pts = [(-0.84, 0.84), (0.78, 0.84), (0.68, 0.68), (-0.68, 0.68), (-0.68, -0.68), (-0.84, -0.78)]
    make_extruded_poly(col, "BracketTrim", trim_pts, 0.22, m["trim"], bevel=0.02)
    make_box(col, "CornerGem", 0.24, 0.28, 0.24, m["accent_glow"], loc=(-0.74, -0.04, 0.74), rot_deg=(0, 45, 0), bevel=0.03)


def build_chrome_header_crest(col, m):
    # Wide architectural chamfered header plaque with angled wings + center keystone diamond
    pts = [
        (-2.35, 0.42),
        (-1.95, 0.62),
        (1.95, 0.62),
        (2.35, 0.42),
        (2.55, 0.0),
        (2.35, -0.42),
        (1.95, -0.62),
        (-1.95, -0.62),
        (-2.35, -0.42),
        (-2.55, 0.0),
    ]
    make_extruded_poly(col, "PlaqueRim", pts, 0.22, m["trim"], bevel=0.04)
    inner_pts = [(x * 0.94, z * 0.82) for (x, z) in pts]
    make_extruded_poly(col, "PlaqueBody", inner_pts, 0.26, m["obsidian"], bevel=0.03)
    for sx in (-2.05, 2.05):
        make_box(col, f"WingStud_{sx}", 0.22, 0.30, 0.22, m["accent_glow"], loc=(sx, -0.04, 0.0), rot_deg=(0, 45, 0), bevel=0.02)


def build_chrome_close_orb(col, m):
    # Faceted crimson crystal orb framed in metallic ring + bold crisp ivory 3D X
    make_torus(col, "OrbRing", 0.88, 0.13, m["trim"], rot_deg=(90, 0, 0))
    make_sphere(col, "CrimsonOrb", 0.82, m["crimson"], scale=(1.0, 0.52, 1.0))
    make_box(col, "XArmA", 0.20, 0.28, 0.92, m["ivory"], loc=(0, -0.32, 0), rot_deg=(0, 45, 0), bevel=0.04)
    make_box(col, "XArmB", 0.20, 0.28, 0.92, m["ivory"], loc=(0, -0.32, 0), rot_deg=(0, -45, 0), bevel=0.04)


def render_rarity_sunburst_png(out_path: str, size: int) -> None:
    """Render silky soft radial starburst glow (neutral white-gold alpha) for ImageColor3 tinting."""
    coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    yy, xx = np.meshgrid(coords, coords, indexing="ij")
    rr = np.sqrt(xx * xx + yy * yy)
    ang = np.arctan2(yy, xx)

    # Smooth radial core + 12 soft rays + crisp diamond cross flare, strictly zero at edges
    edge_fade = np.clip(1.0 - rr, 0.0, 1.0) ** 1.8
    core = np.exp(-(rr * rr) * 7.5)
    rays_12 = (0.5 + 0.5 * np.cos(ang * 12.0)) ** 3.2
    rays_4 = (0.5 + 0.5 * np.cos(ang * 4.0)) ** 6.0
    intensity = edge_fade * np.clip(core * 0.95 + (rays_12 * 0.42 + rays_4 * 0.35) * np.exp(-rr * 2.1), 0.0, 1.0)
    intensity = np.where(rr >= 0.96, 0.0, intensity)

    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = 255
    rgba[:, :, 1] = np.clip(242 + 13 * core, 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip(215 + 40 * core, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(intensity * 255.0, 0, 255).astype(np.uint8)
    write_png_rgba(out_path, rgba)


BUILDERS = {
    "icon_shop": build_icon_shop,
    "icon_crown": build_icon_crown,
    "icon_coin": build_icon_coin,
    "icon_gem": build_icon_gem,
    "icon_swords": build_icon_swords,
    "icon_battle": build_icon_battle,
    "icon_summon": build_icon_summon,
    "icon_portal": build_icon_portal,
    "icon_shield": build_icon_shield,
    "icon_spark": build_icon_spark,
    "icon_clover": build_icon_clover,
    "icon_potion": build_icon_potion,
    "icon_backpack": build_icon_backpack,
    "icon_scroll": build_icon_scroll,
    "icon_gear": build_icon_gear,
    "icon_quest": build_icon_quest,
    "icon_codex": build_icon_codex,
    "icon_rewards": build_icon_rewards,
    "icon_deck": build_icon_deck,
    "corner_bracket": build_chrome_corner_bracket,
    "header_crest": build_chrome_header_crest,
    "close_orb": build_chrome_close_orb,
}


def frame_camera_on_subject(scene, subj_col, cam_obj, yaw_deg: float, pitch_deg: float, aspect: float = 1.0, pad: float = 1.18) -> None:
    bpy.context.view_layer.update()
    pts = []
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in subj_col.objects:
        eval_obj = obj.evaluated_get(depsgraph)
        for corner in eval_obj.bound_box:
            pts.append(eval_obj.matrix_world @ Vector(corner))
    if not pts:
        return
    bb_min = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    bb_max = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (bb_min + bb_max) * 0.5
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    cam_dir = Vector((
        math.sin(yaw) * math.cos(pitch),
        -math.cos(yaw) * math.cos(pitch),
        math.sin(pitch),
    )).normalized()
    cam_obj.location = center + cam_dir * 6.5
    cam_rot = (center - cam_obj.location).to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = cam_rot.to_euler()
    inv = cam_rot.inverted()

    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")
    for p in pts:
        lp = inv @ (p - center)
        min_x = min(min_x, lp.x)
        max_x = max(max_x, lp.x)
        min_y = min(min_y, lp.y)
        max_y = max(max_y, lp.y)
    span_x = max(max_x - min_x, 0.25) * pad
    span_y = max(max_y - min_y, 0.25) * pad
    # In orthographic Blender camera, ortho_scale corresponds to horizontal width when width >= height
    cam_obj.data.ortho_scale = max(span_x, span_y * aspect)


def render_asset(scene, subj_col, cam_obj, mats, asset_name: str, out_dir: str, size: int) -> tuple[str, int, int, list[int] | None]:
    out_path = os.path.join(out_dir, f"{asset_name}.png")
    if asset_name == "rarity_sunburst":
        render_rarity_sunburst_png(out_path, size)
        return out_path, size, size, None

    clear_subject(subj_col)
    BUILDERS[asset_name](subj_col, mats)

    if asset_name == "header_crest":
        res_x, res_y = size, max(128, size // 4)
        yaw, pitch, pad = 0.0, 3.0, 1.06
        slice_rect = [max(24, res_x // 10), max(16, res_y // 5), res_x - max(24, res_x // 10), res_y - max(16, res_y // 5)]
    elif asset_name == "corner_bracket":
        res_x, res_y = size, size
        yaw, pitch, pad = 0.0, 0.0, 1.16
        slice_rect = [res_x // 4, res_y // 4, (res_x * 3) // 4, (res_y * 3) // 4]
    elif asset_name == "close_orb":
        res_x, res_y = size, size
        yaw, pitch, pad = 0.0, 5.0, 1.12
        slice_rect = None
    else:
        res_x, res_y = size, size
        yaw, pitch, pad = 18.0, 15.0, 1.16
        slice_rect = None

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    frame_camera_on_subject(scene, subj_col, cam_obj, yaw, pitch, aspect=res_x / float(res_y), pad=pad)
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    return out_path, res_x, res_y, slice_rect


def update_slices(slices_path: str, skin: str, entries: list[tuple[str, str, int, int, list[int] | None]], out_dir: str) -> None:
    doc: dict = {}
    if os.path.isfile(slices_path):
        try:
            with open(slices_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                doc = loaded
        except Exception:
            doc = {}

    doc["sheet_source"] = "blender_studio_3d"
    doc["skin"] = skin
    norm_out = out_dir.replace("\\", "/").rstrip("/")
    rel_prefix = f"art/ui/{skin}"
    if "/art/ui/" in norm_out:
        rel_prefix = "art/ui/" + norm_out.split("/art/ui/", 1)[1]

    for name, _out_path, w, h, slice_rect in entries:
        rel_path = f"{rel_prefix}/{name}.png"
        key = f"{skin}/{name}"
        item = {
            "size": [w, h],
            "path": rel_path,
            "sheet_source": "blender_studio_3d",
            "is_9slice": slice_rect is not None,
        }
        if slice_rect is not None:
            item["slice"] = slice_rect
        doc[key] = item

    os.makedirs(os.path.dirname(os.path.abspath(slices_path)), exist_ok=True)
    tmp_path = slices_path + ".tmp-studio"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    os.replace(tmp_path, slices_path)


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="OpenRO v2.2.0 Blender 3D UI Icon Studio")
    parser.add_argument("--out-dir", required=True, help="Output directory for PNG icons and chrome")
    parser.add_argument("--skin", default="obsidian", help="obsidian|daylight|crimson|steel|minimal")
    parser.add_argument("--icons", default="all", help="'all' or comma-separated asset names")
    parser.add_argument("--size", type=int, default=512, help="Square icon resolution (default: 512)")
    parser.add_argument("--slices-json", default=None, help="Optional slices.json destination path")
    parser.add_argument(
        "--emit-day-twins",
        action="store_true",
        help="Also derive matched #F4F7FB Day-mode twin PNGs for rendered icons",
    )
    parser.add_argument(
        "--day-out-dir",
        default=None,
        help="Optional output directory for derived Day-mode twin PNGs (implies --emit-day-twins)",
    )
    return parser.parse_args(argv)


def main() -> int:
    t0 = time.monotonic()
    args = parse_args(sys.argv)
    if not HAS_BLENDER or bpy is None:
        raise SystemExit(
            "Blender bpy runtime is required for 3D icon rendering; import ui_icon_studio "
            "directly for derive_day_icon, slice_style_locked_icon_grid, "
            "extract_character_headshot, and audit_icon_uniqueness."
        )
    skin = SKIN_ALIASES.get(args.skin.strip().lower(), args.skin.strip().lower())
    if skin not in SKIN_PALETTES:
        raise SystemExit(f"Unsupported skin '{args.skin}'. Valid: {', '.join(SKIN_PALETTES)}")

    if args.icons.strip().lower() == "all":
        targets = list(ALL_ASSETS)
    else:
        targets = [x.strip() for x in args.icons.split(",") if x.strip()]
        unknown = [t for t in targets if t not in BUILDERS and t != "rarity_sunburst"]
        if unknown:
            raise SystemExit(f"Unknown icon/chrome name(s): {', '.join(unknown)}")

    out_dir = os.path.abspath(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    emit_day = bool(args.emit_day_twins or args.day_out_dir)
    day_out_dir = (
        os.path.abspath(args.day_out_dir)
        if args.day_out_dir
        else (out_dir.rstrip("/\\") + "_day")
    )
    if emit_day:
        os.makedirs(day_out_dir, exist_ok=True)

    scene, subj_col, cam_obj = setup_studio_scene(skin, args.size)
    mats = build_materials(skin)

    entries = []
    day_rendered: list[str] = []
    for name in targets:
        out_path, w, h, slice_rect = render_asset(scene, subj_col, cam_obj, mats, name, out_dir, args.size)
        entries.append((name, out_path, w, h, slice_rect))
        if emit_day and name.startswith("icon_"):
            day_dest = os.path.join(day_out_dir, f"{name}.png")
            derive_day_icon(out_path, day_dest)
            day_rendered.append(name)

    local_slices = os.path.join(out_dir, "slices.json")
    update_slices(local_slices, skin, entries, out_dir)
    if args.slices_json:
        update_slices(os.path.abspath(args.slices_json), skin, entries, out_dir)
    elif os.path.basename(out_dir) == skin and os.path.basename(os.path.dirname(out_dir)) == "ui":
        update_slices(os.path.join(os.path.dirname(out_dir), "slices.json"), skin, entries, out_dir)

    elapsed = round(time.monotonic() - t0, 2)
    payload = {
        "ok": True,
        "sheet_source": "blender_studio_3d",
        "skin": skin,
        "size": args.size,
        "rendered_count": len(entries),
        "rendered": [e[0] for e in entries],
        "engine": scene.render.engine,
        "elapsed_sec": elapsed,
        "out_dir": out_dir,
    }
    if emit_day:
        payload["day_out_dir"] = day_out_dir
        payload["day_rendered_count"] = len(day_rendered)
        payload["day_rendered"] = day_rendered
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
