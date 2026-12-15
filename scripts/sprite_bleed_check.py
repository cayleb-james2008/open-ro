#!/usr/bin/env python3
"""Sprite-sheet cell-bleed & cross-frame contamination gate.

Detects:
  1. Non-background pixels touching internal cell borders/gutters (1-3px seam band).
  2. Cross-seam continuity between adjacent cells (matching alpha + colour crossing
     the boundary from cell i into cell i+1 or the row below).
  3. Detached edge-hugging fragments disconnected from the cell's main component.

Usage:
  python3 scripts/sprite_bleed_check.py SHEET.png [--cols 6 --rows 4] [--debug-out debug.png]
  python3 scripts/sprite_bleed_check.py DIR_OR_GLOB --luau path/to/PixelSprites.luau [--json-out report.json]

Exit 0 when all checked sheets pass; exit 1 on any bleed finding.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

DEFAULT_BORDER_PX = 3
DEFAULT_EDGE_BAND_PX = 6
DEFAULT_CLIP_GUTTER_PX = 5
DEFAULT_ALPHA_MIN = 11
DEFAULT_BG_TOL = 28
DEFAULT_SEAM_COLOR_TOL = 56
DEFAULT_MIN_FRAGMENT_PX = 2


def _colinear_segments(mask_1d: np.ndarray, min_seg: int = 2) -> tuple[int, int, int]:
    """Return (segments >= min_seg, total foreground px, max contiguous run) on a 1D edge slice."""
    if not mask_1d.any():
        return 0, 0, 0
    padded = np.concatenate(([False], mask_1d, [False]))
    diffs = np.diff(padded.astype(int))
    lens = np.flatnonzero(diffs == -1) - np.flatnonzero(diffs == 1)
    return int((lens >= min_seg).sum()), int(mask_1d.sum()), int(lens.max()) if len(lens) else 0


def _hard_clip_on_edge(
    cell_fg: np.ndarray,
    cell_rgb: np.ndarray,
    edge: str,
    clip_gutter: int = DEFAULT_CLIP_GUTTER_PX,
) -> int:
    """Return clipped pixel count (>0) if foreground terminates in a flat hard-sliced edge near a cell border."""
    ys, xs = np.nonzero(cell_fg)
    if not len(ys):
        return 0
    ch, cw = cell_fg.shape
    if edge == "L":
        pos, dist = int(xs.min()), int(xs.min())
        m1, rgb1, min_run = cell_fg[:, pos], cell_rgb[:, pos], 10
    elif edge == "R":
        pos, dist = int(xs.max()), cw - 1 - int(xs.max())
        m1, rgb1, min_run = cell_fg[:, pos], cell_rgb[:, pos], 10
    elif edge == "T":
        pos, dist = int(ys.min()), int(ys.min())
        m1, rgb1, min_run = cell_fg[pos, :], cell_rgb[pos, :], 10
    else:
        pos, dist = int(ys.max()), ch - 1 - int(ys.max())
        m1, rgb1, min_run = cell_fg[pos, :], cell_rgb[pos, :], 22
    if dist > clip_gutter:
        return 0
    segs, total_px, max_run = _colinear_segments(m1)
    if total_px == 0:
        return 0
    bright_unoutlined = float((rgb1[m1].max(axis=1) > 100).mean())
    is_flat = (segs >= 2 and total_px >= 6) or (max_run >= min_run)
    if not is_flat:
        return 0
    # Dark-outlined sprites >= 4px inside the cell are valid padded feet/wings, not cropped FX walls.
    if dist >= 4 and bright_unoutlined <= 0.25:
        return 0
    if bright_unoutlined > 0.25 or max_run >= 26 or (segs >= 2 and total_px >= 6):
        return total_px
    return 0


def foreground_mask(arr: np.ndarray, bg_mode: str = "auto", alpha_min: int = DEFAULT_ALPHA_MIN, bg_tol: int = DEFAULT_BG_TOL) -> np.ndarray:
    """Return boolean HxW mask of non-background pixels (supports RGBA alpha or solid chroma key)."""
    alpha = arr[..., 3]
    has_transparency = bool((alpha < 250).any())
    if bg_mode == "alpha" or (bg_mode == "auto" and has_transparency):
        return alpha >= alpha_min
    if bg_mode == "magenta":
        key = np.array([255, 0, 255], dtype=np.int16)
    elif bg_mode == "green":
        key = np.array([0, 255, 0], dtype=np.int16)
    else:
        corners = np.array([arr[0, 0, :3], arr[0, -1, :3], arr[-1, 0, :3], arr[-1, -1, :3]], dtype=np.int16)
        key = np.median(corners, axis=0).astype(np.int16)
    rgb = arr[..., :3].astype(np.int16)
    dist = np.abs(rgb - key).max(axis=2)
    return (alpha >= alpha_min) & (dist > bg_tol)


def infer_grid(width: int, height: int) -> tuple[int, int]:
    """Infer standard sprite-sheet grid (cols, rows) when not explicitly provided."""
    for cols, rows in ((6, 4), (4, 4), (4, 3), (3, 5), (6, 2), (6, 3), (3, 4)):
        if width % cols == 0 and height % rows == 0:
            return cols, rows
    raise ValueError(f"Cannot infer uniform grid for {width}x{height}; pass --cols and --rows or --luau")


def parse_luau_rects(luau_path: Path) -> dict[str, list[tuple[int, int, int, int]]]:
    """Extract {sprite_asset_name: [(x, y, w, h), ...]} from a PixelSprites.luau config."""
    text = luau_path.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, list[tuple[int, int, int, int]]] = {}
    clip_pat = re.compile(r"assetId\s*=\s*AssetIds\.UI\.PixelSprites\.([\w_]+).*?frames\s*=\s*freezeFrames\(\{(.*?)\}\)", re.S)
    rect_pat = re.compile(r"Vector2\.new\((\d+),\s*(\d+)\),\s*size\s*=\s*Vector2\.new\((\d+),\s*(\d+)\)")
    for name, body in clip_pat.findall(text):
        rects = [(int(x), int(y), int(w), int(h)) for x, y, w, h in rect_pat.findall(body)]
        if rects:
            out[name] = rects
    return out


def _rects_from_grid(width: int, height: int, cols: int, rows: int) -> list[tuple[int, int, int, int]]:
    cw, ch = width // cols, height // rows
    return [(c * cw, r * ch, cw, ch) for r in range(rows) for c in range(cols)]


def _adjacent_pairs(rects: list[tuple[int, int, int, int]]) -> list[tuple[int, int, str]]:
    """Find horizontally or vertically touching cell pairs [(idx_a, idx_b, 'R->next'|'B->below')]."""
    pairs: list[tuple[int, int, str]] = []
    for i, (x1, y1, w1, h1) in enumerate(rects):
        for j, (x2, y2, w2, h2) in enumerate(rects):
            if i == j:
                continue
            if x1 + w1 == x2 and max(y1, y2) < min(y1 + h1, y2 + h2):
                pairs.append((i, j, "R->next"))
            if y1 + h1 == y2 and max(x1, x2) < min(x1 + w1, x2 + h2):
                pairs.append((i, j, "B->below"))
    return pairs


def _write_debug_png(
    arr: np.ndarray,
    rects: list[tuple[int, int, int, int]],
    flagged_pixels: np.ndarray,
    flagged_cells: set[int],
    out_path: Path,
) -> None:
    """Save magenta-annotated debug PNG highlighting cell bounds and bleed pixels."""
    base = Image.fromarray(arr).convert("RGBA")
    # Darken background slightly if completely transparent so magenta pops cleanly
    bg = Image.new("RGBA", base.size, (18, 20, 28, 255))
    vis = Image.alpha_composite(bg, base)
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ov_arr = np.zeros((arr.shape[0], arr.shape[1], 4), dtype=np.uint8)
    ov_arr[flagged_pixels] = [255, 0, 255, 220]
    overlay = Image.fromarray(ov_arr, mode="RGBA")
    vis = Image.alpha_composite(vis, overlay)
    draw = ImageDraw.Draw(vis)
    font = ImageFont.load_default(size=14)
    for idx, (x, y, w, h) in enumerate(rects, 1):
        is_bad = idx in flagged_cells
        colour = (255, 0, 255, 255) if is_bad else (80, 120, 140, 130)
        draw.rectangle([x, y, x + w - 1, y + h - 1], outline=colour, width=2 if is_bad else 1)
        draw.text((x + 3, y + 2), f"#{idx}{'!' if is_bad else ''}", font=font, fill=(255, 0, 255, 255) if is_bad else (180, 200, 210, 180))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vis.convert("RGB").save(out_path)


def check_sheet(
    sheet_path: Path,
    cols: int | None = None,
    rows: int | None = None,
    rects: list[tuple[int, int, int, int]] | None = None,
    border_px: int = DEFAULT_BORDER_PX,
    edge_band_px: int = DEFAULT_EDGE_BAND_PX,
    bg_mode: str = "auto",
    seam_color_tol: int = DEFAULT_SEAM_COLOR_TOL,
    min_fragment_px: int = DEFAULT_MIN_FRAGMENT_PX,
    debug_out: Path | None = None,
) -> dict[str, Any]:
    """Check one sprite sheet for border bleed, cross-seam continuity, and detached edge fragments."""
    arr = np.asarray(Image.open(sheet_path).convert("RGBA"))
    h, w = arr.shape[:2]
    if rects is None:
        if cols is None or rows is None:
            cols, rows = infer_grid(w, h)
        rects = _rects_from_grid(w, h, cols, rows)

    fg = foreground_mask(arr, bg_mode=bg_mode)
    flagged_pixels = np.zeros((h, w), dtype=bool)
    findings: list[dict[str, Any]] = []
    flagged_cells: set[int] = set()

    # Precompute per-cell cross-seam counts
    cross_counts: dict[tuple[int, str], int] = {}
    for i, j, direction in _adjacent_pairs(rects):
        x1, y1, w1, h1 = rects[i]
        x2, y2, w2, h2 = rects[j]
        if direction == "R->next":
            ya, yb = max(y1, y2), min(y1 + h1, y2 + h2)
            a_col, b_col = x1 + w1 - 1, x2
            both = fg[ya:yb, a_col] & fg[ya:yb, b_col]
            if both.any():
                diff = np.abs(arr[ya:yb, a_col, :3].astype(np.int16) - arr[ya:yb, b_col, :3].astype(np.int16)).max(axis=1)
                matched = both & (diff <= seam_color_tol)
                cnt = int(matched.sum())
                if cnt > 0:
                    cross_counts[(i + 1, "R")] = cross_counts.get((i + 1, "R"), 0) + cnt
                    cross_counts[(j + 1, "L")] = cross_counts.get((j + 1, "L"), 0) + cnt
                    flagged_pixels[ya:yb, a_col] |= matched
                    flagged_pixels[ya:yb, b_col] |= matched
        elif direction == "B->below":
            xa, xb = max(x1, x2), min(x1 + w1, x2 + w2)
            a_row, b_row = y1 + h1 - 1, y2
            both = fg[a_row, xa:xb] & fg[b_row, xa:xb]
            if both.any():
                diff = np.abs(arr[a_row, xa:xb, :3].astype(np.int16) - arr[b_row, xa:xb, :3].astype(np.int16)).max(axis=1)
                matched = both & (diff <= seam_color_tol)
                cnt = int(matched.sum())
                if cnt > 0:
                    cross_counts[(i + 1, "B")] = cross_counts.get((i + 1, "B"), 0) + cnt
                    cross_counts[(j + 1, "T")] = cross_counts.get((j + 1, "T"), 0) + cnt
                    flagged_pixels[a_row, xa:xb] |= matched
                    flagged_pixels[b_row, xa:xb] |= matched

    struct8 = np.ones((3, 3), dtype=int)
    for idx, (x, y, cw, ch) in enumerate(rects, 1):
        cell_fg = fg[y : y + ch, x : x + cw]
        if not cell_fg.any():
            continue

        # Detached edge-hugging components disconnected from the cell's main component
        lbl, ncomp = ndimage.label(cell_fg, structure=struct8)
        detached_by_edge = {"L": 0, "R": 0, "T": 0, "B": 0}
        if ncomp > 1:
            sizes = np.bincount(lbl.ravel())[1:]
            main_id = int(np.argmax(sizes)) + 1
            for cid in range(1, ncomp + 1):
                if cid == main_id or sizes[cid - 1] < min_fragment_px:
                    continue
                comp = lbl == cid
                eb = min(edge_band_px, cw, ch)
                hit_edge = False
                if comp[:, :eb].any():
                    detached_by_edge["L"] += 1
                    hit_edge = True
                if comp[:, -eb:].any():
                    detached_by_edge["R"] += 1
                    hit_edge = True
                if comp[:eb, :].any():
                    detached_by_edge["T"] += 1
                    hit_edge = True
                if comp[-eb:, :].any():
                    detached_by_edge["B"] += 1
                    hit_edge = True
                if hit_edge:
                    flagged_pixels[y : y + ch, x : x + cw] |= comp

        bp = min(border_px, cw, ch)
        edge_masks = {
            "L": (slice(None), slice(0, bp)),
            "R": (slice(None), slice(cw - bp, cw)),
            "T": (slice(0, bp), slice(None)),
            "B": (slice(ch - bp, ch), slice(None)),
        }
        cell_rgb = arr[y : y + ch, x : x + cw, :3]
        for edge, (ys_m, xs_m) in edge_masks.items():
            bleed_px = int(cell_fg[ys_m, xs_m].sum())
            cross_px = cross_counts.get((idx, edge), 0)
            det_cnt = detached_by_edge[edge]
            hard_clip_px = _hard_clip_on_edge(cell_fg, cell_rgb, edge)
            if bleed_px > 0 or cross_px > 0 or det_cnt > 0 or hard_clip_px > 0:
                if bleed_px > 0:
                    flagged_pixels[y : y + ch, x : x + cw][ys_m, xs_m] |= cell_fg[ys_m, xs_m]
                if hard_clip_px > 0:
                    c_ys, c_xs = np.nonzero(cell_fg)
                    if edge == "L":
                        flagged_pixels[y : y + ch, x + int(c_xs.min())] |= cell_fg[:, int(c_xs.min())]
                    elif edge == "R":
                        flagged_pixels[y : y + ch, x + int(c_xs.max())] |= cell_fg[:, int(c_xs.max())]
                    elif edge == "T":
                        flagged_pixels[y + int(c_ys.min()), x : x + cw] |= cell_fg[int(c_ys.min()), :]
                    else:
                        flagged_pixels[y + int(c_ys.max()), x : x + cw] |= cell_fg[int(c_ys.max()), :]
                flagged_cells.add(idx)
                findings.append({
                    "sheet": str(sheet_path),
                    "cell_index": idx,
                    "edge": edge,
                    "bleed_px": bleed_px,
                    "connected_cross_seam_px": cross_px,
                    "detached_edge_components": det_cnt,
                    "hard_clip_px": hard_clip_px,
                    "cell_rect": [x, y, cw, ch],
                })

    if debug_out is not None:
        _write_debug_png(arr, rects, flagged_pixels, flagged_cells, debug_out)

    return {
        "sheet": str(sheet_path),
        "size": [w, h],
        "cells_checked": len(rects),
        "passed": len(findings) == 0,
        "finding_count": len(findings),
        "findings": findings,
        "debug_png": str(debug_out) if debug_out else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("targets", nargs="+", type=Path, help="PNG sprite sheet(s) or directory of sheets")
    parser.add_argument("--cols", type=int, help="uniform grid columns")
    parser.add_argument("--rows", type=int, help="uniform grid rows")
    parser.add_argument("--luau", type=Path, help="PixelSprites.luau config for exact frame rectangles")
    parser.add_argument("--border-px", type=int, default=DEFAULT_BORDER_PX, help="inner border seam band in px (default: 3)")
    parser.add_argument("--edge-band-px", type=int, default=DEFAULT_EDGE_BAND_PX, help="edge band for detached fragment check (default: 6)")
    parser.add_argument("--bg", choices=("auto", "alpha", "magenta", "green"), default="auto")
    parser.add_argument("--debug-out", type=Path, help="write magenta-annotated debug PNG (single target) or dir (multiple)")
    parser.add_argument("--json-out", type=Path, help="write JSON report to file")
    args = parser.parse_args(argv)

    sheets: list[Path] = []
    for t in args.targets:
        if t.is_dir():
            sheets.extend(sorted(t.glob("*.png")))
        elif t.is_file():
            sheets.append(t)
        else:
            sys.exit(f"Target not found: {t}")
    if not sheets:
        sys.exit("No PNG sprite sheets found.")

    luau_rects = parse_luau_rects(args.luau) if args.luau else {}
    results: list[dict[str, Any]] = []
    for sheet_path in sheets:
        rects = luau_rects.get(sheet_path.stem)
        if rects is None and args.luau and args.cols is None:
            # Skip non-clip PNGs if scanning a mixed folder with --luau unless grid specified
            continue
        dbg = None
        if args.debug_out:
            dbg = args.debug_out if (len(sheets) == 1 and args.debug_out.suffix.lower() == ".png") else args.debug_out / f"{sheet_path.stem}_bleed_debug.png"
        res = check_sheet(
            sheet_path,
            cols=args.cols,
            rows=args.rows,
            rects=rects,
            border_px=args.border_px,
            edge_band_px=args.edge_band_px,
            bg_mode=args.bg,
            debug_out=dbg,
        )
        results.append(res)

    passed = bool(results) and all(r["passed"] for r in results)
    report = {
        "passed": passed,
        "sheets_checked": len(results),
        "failed_sheets": [r["sheet"] for r in results if not r["passed"]],
        "results": results,
    }
    text = json.dumps(report, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text)
    print(text, end="")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
