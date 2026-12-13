#!/usr/bin/env python3
"""3x3 Anime icon sheet slicer, background remover, and quality checker (Open-Ro).

Two subcommands:
  1. `slice`: splits a 3x3 (or CxR) icon sheet into crisp RGBA PNGs
     (`icon_<name>.png`), removes solid dark/black/near-black or uniform chroma
     backgrounds via corner-seeded flood-fill + soft edge feathering (preserving
     dark comic outlines inside the icon!), trims/tight-crops with 6% padding
     centered on a 256x256 RGBA canvas, and writes `_preview.png` + `_manifest.json`.
  2. `check`: validates every `icon_*.png` in `--dir` is valid RGBA, exact
     256x256 (or `--size`), real alpha transparency (`5% <= transparent <= 88%`),
     rich artwork (`stddev >= 18.0`), and non-clipped borders (`<= 12%` opaque
     pixels touching outer 2px border).

Usage:
  python3 scripts/anime_icon_sheet.py slice --sheet sheet.png \
      --names sword,shield,potion,gem,scroll,coin,crown,orb,key --out-dir out_icons
  python3 scripts/anime_icon_sheet.py check --dir out_icons --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DEFAULT_SIZE = 256
DEFAULT_GRID = "3x3"
DEFAULT_PREFIX = "icon_"
PADDING_FRACTION = 0.06
MIN_TRANSPARENT_PCT = 5.0
MAX_TRANSPARENT_PCT = 88.0
MIN_ARTWORK_STDDEV = 18.0
MAX_BORDER_OPAQUE_PCT = 12.0


def _load_font(size: int = 12, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_grid(spec: str) -> tuple[int, int]:
    """Parse 'CxR' (e.g. '3x3') into `(cols, rows)`."""
    m = re.fullmatch(r"\s*(\d+)\s*[xX×,]\s*(\d+)\s*", spec)
    if not m:
        raise ValueError(f"--grid must look like 3x3, got {spec!r}")
    cols, rows = int(m.group(1)), int(m.group(2))
    if cols < 1 or rows < 1:
        raise ValueError(f"--grid cols and rows must be >= 1: {spec!r}")
    return cols, rows


def _estimate_corner_bg(rgb: np.ndarray) -> tuple[np.ndarray, float]:
    """Estimate background RGB and corner spread from the 4 corners of an RGB float array."""
    h, w, _ = rgb.shape
    k = max(1, min(6, min(h, w) // 16))
    patches = np.concatenate(
        [
            rgb[:k, :k].reshape(-1, 3),
            rgb[:k, w - k :].reshape(-1, 3),
            rgb[h - k :, :k].reshape(-1, 3),
            rgb[h - k :, w - k :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_rgb = np.median(patches, axis=0)
    dists = np.linalg.norm(patches - bg_rgb, axis=1)
    spread = float(np.percentile(dists, 90)) if len(dists) else 0.0
    return bg_rgb, spread


def _find_grid_splits(rgb: np.ndarray, count: int, axis: int) -> list[int]:
    """Find `count - 1` split lines along `axis` (0=columns/X, 1=rows/Y) preferring gutters."""
    if count <= 1:
        return []
    h, w, _ = rgb.shape
    length = w if axis == 0 else h
    bg_rgb, _ = _estimate_corner_bg(rgb)
    dist = np.linalg.norm(rgb - bg_rgb, axis=2)
    # Profile of maximum deviation from background along each column (axis=0) or row (axis=1)
    line_score = dist.mean(axis=0) if axis == 0 else dist.mean(axis=1)

    splits: list[int] = []
    margin = max(2, int(length * 0.05))
    for i in range(1, count):
        target = round(i * length / count)
        lo = max(1, target - margin)
        hi = min(length - 1, target + margin)
        if hi <= lo:
            splits.append(target)
            continue
        window = line_score[lo:hi]
        min_val = float(window.min())
        if min_val <= 18.0:
            near_min = np.where(window <= min_val + 4.0)[0]
            splits.append(int(lo + int(np.median(near_min))))
        else:
            splits.append(target)
    return splits


def _corner_seeded_flood_fill(cand: np.ndarray) -> np.ndarray:
    """8-connected BFS flood-fill over `cand` seeded from corners and border pixels."""
    h, w = cand.shape
    cand_flat = cand.ravel().tolist()
    visited = bytearray(h * w)
    q: deque[int] = deque()

    def try_seed(idx: int) -> None:
        if cand_flat[idx] and not visited[idx]:
            visited[idx] = 1
            q.append(idx)

    # Seed corners and matching border pixels
    for x in range(w):
        try_seed(x)
        try_seed((h - 1) * w + x)
    for y in range(h):
        try_seed(y * w)
        try_seed(y * w + (w - 1))

    while q:
        idx = q.popleft()
        y = idx // w
        x = idx - y * w
        y0 = y - 1 if y > 0 else 0
        y1 = y + 1 if y + 1 < h else h - 1
        x0 = x - 1 if x > 0 else 0
        x1 = x + 1 if x + 1 < w else w - 1
        for ny in range(y0, y1 + 1):
            row_off = ny * w
            for nx in range(x0, x1 + 1):
                nidx = row_off + nx
                if cand_flat[nidx] and not visited[nidx]:
                    visited[nidx] = 1
                    q.append(nidx)

    return np.frombuffer(visited, dtype=np.uint8).reshape(h, w).astype(bool)


def _dilate3(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1, mode="edge")
    return (
        p[:-2, :-2]
        | p[:-2, 1:-1]
        | p[:-2, 2:]
        | p[1:-1, :-2]
        | p[1:-1, 1:-1]
        | p[1:-1, 2:]
        | p[2:, :-2]
        | p[2:, 1:-1]
        | p[2:, 2:]
    )


def _bleed_transparent_rgb(rgba: np.ndarray, iters: int = 3) -> np.ndarray:
    """Propagate foreground edge RGB into alpha==0 neighbors so LANCZOS resize has no dark halo."""
    out = rgba.copy()
    rgb = out[:, :, :3].astype(np.float32)
    alpha = out[:, :, 3]
    known = alpha > 16
    for _ in range(iters):
        if known.all() or not known.any():
            break
        p_rgb = np.pad(rgb, ((1, 1), (1, 1), (0, 0)), mode="edge")
        p_k = np.pad(known, 1, mode="constant", constant_values=False)
        acc = np.zeros_like(rgb)
        cnt = np.zeros(known.shape, dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                ys = slice(1 + dy, 1 + dy + known.shape[0])
                xs = slice(1 + dx, 1 + dx + known.shape[1])
                m = p_k[ys, xs]
                acc += np.where(m[:, :, None], p_rgb[ys, xs], 0.0)
                cnt += m
        fill = (~known) & (cnt > 0)
        if not fill.any():
            break
        rgb[fill] = acc[fill] / cnt[fill, None]
        known |= fill
    out[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out


def extract_icon_rgba(cell: Image.Image) -> tuple[Image.Image, list[int]]:
    """Remove solid dark or uniform chroma background via corner-seeded flood-fill + soft feather."""
    rgba_in = cell.convert("RGBA")
    arr_rgba = np.asarray(rgba_in, dtype=np.float32)
    arr_rgb = arr_rgba[:, :, :3]
    in_alpha = arr_rgba[:, :, 3]

    bg_rgb, spread = _estimate_corner_bg(arr_rgb)
    is_dark_bg = float(bg_rgb.max()) <= 28.0
    if is_dark_bg:
        tol = max(20.0, min(36.0, 22.0 + spread * 1.5))
    else:
        tol = max(24.0, min(42.0, 26.0 + spread * 1.5))

    dist = np.linalg.norm(arr_rgb - bg_rgb, axis=2)
    cand = (dist <= tol) | (in_alpha <= 12.0)
    bg_mask = _corner_seeded_flood_fill(cand)

    alpha = np.where(bg_mask, 0.0, in_alpha)
    ring1 = _dilate3(bg_mask) & (~bg_mask)
    ring2 = _dilate3(bg_mask | ring1) & (~bg_mask) & (~ring1)

    # Soft edge feathering along 1-2px perimeter adjacent to removed background
    feather1_mask = ring1 & (dist < tol * 2.4)
    if feather1_mask.any():
        ramp1 = np.clip((dist - tol) / max(1.0, tol * 1.4), 0.14, 1.0) * 255.0
        alpha = np.where(feather1_mask, np.minimum(alpha, ramp1), alpha)

    feather2_mask = ring2 & (dist < tol * 1.7)
    if feather2_mask.any():
        ramp2 = np.clip((dist - tol) / max(1.0, tol * 0.7), 0.45, 1.0) * 255.0
        alpha = np.where(feather2_mask, np.minimum(alpha, ramp2), alpha)

    # Gentle de-fringing on semi-transparent perimeter pixels
    a_norm = alpha / 255.0
    defringe = (ring1 | ring2) & (a_norm > 0.05) & (a_norm < 0.96)
    denom = np.maximum(a_norm, 0.28)[:, :, None]
    unblended = np.clip((arr_rgb - bg_rgb[None, None, :] * (1.0 - a_norm[:, :, None])) / denom, 0.0, 255.0)
    rgb_out = np.where(defringe[:, :, None], unblended, arr_rgb)

    out_arr = np.dstack(
        [
            np.clip(rgb_out[:, :, 0], 0, 255).astype(np.uint8),
            np.clip(rgb_out[:, :, 1], 0, 255).astype(np.uint8),
            np.clip(rgb_out[:, :, 2], 0, 255).astype(np.uint8),
            np.clip(alpha, 0, 255).astype(np.uint8),
        ]
    )
    out_arr = _bleed_transparent_rgb(out_arr, iters=3)
    return Image.fromarray(out_arr, mode="RGBA"), [int(round(v)) for v in bg_rgb]


def normalize_icon_canvas(
    extracted: Image.Image,
    *,
    size: int = DEFAULT_SIZE,
    padding_fraction: float = PADDING_FRACTION,
) -> Image.Image:
    """Trim/tight-crop icon alpha bbox and center with `padding_fraction` margin on `size x size`."""
    if size < 16:
        raise ValueError(f"icon canvas size must be >= 16, got {size}")
    arr = np.asarray(extracted.convert("RGBA"))
    ys, xs = np.where(arr[:, :, 3] > 16)
    if len(xs) == 0 or len(ys) == 0:
        ys, xs = np.where(arr[:, :, 3] > 0)
    if len(xs) == 0 or len(ys) == 0:
        raise ValueError("extracted icon cell is completely transparent (no foreground pixels)")

    bx0, by0 = int(xs.min()), int(ys.min())
    bx1, by1 = int(xs.max()) + 1, int(ys.max()) + 1
    cropped = extracted.crop((bx0, by0, bx1, by1))

    pad = max(2, round(size * padding_fraction))
    inner = max(8, size - 2 * pad)
    cw, ch = cropped.size
    scale = min(inner / max(1, cw), inner / max(1, ch))
    nw = max(1, round(cw * scale))
    nh = max(1, round(ch * scale))
    resized = cropped.resize((nw, nh), Image.LANCZOS)

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox = (size - nw) // 2
    oy = (size - nh) // 2
    canvas.paste(resized, (ox, oy), resized)
    return canvas


def inspect_icon(
    path: Path,
    *,
    expected_size: int = DEFAULT_SIZE,
    min_transparent_pct: float = MIN_TRANSPARENT_PCT,
    max_transparent_pct: float = MAX_TRANSPARENT_PCT,
    min_stddev: float = MIN_ARTWORK_STDDEV,
    max_border_opaque_pct: float = MAX_BORDER_OPAQUE_PCT,
) -> dict[str, Any]:
    """Validate an icon PNG against RGBA, size, transparency, richness, and border-clip rules."""
    rec: dict[str, Any] = {
        "path": str(path),
        "name": path.name,
        "ok": False,
        "problems": [],
        "mode": None,
        "size": None,
        "alpha_transparent_pct": 0.0,
        "stddev": 0.0,
        "full_stddev": 0.0,
        "border_opaque_pct": 0.0,
    }
    if not path.is_file():
        rec["problems"].append("file does not exist")
        return rec

    try:
        with Image.open(path) as im:
            im.load()
            rec["mode"] = im.mode
            rec["size"] = [im.width, im.height]
            if im.mode != "RGBA":
                rec["problems"].append(f"expected RGBA mode, got {im.mode}")
            if (im.width, im.height) != (expected_size, expected_size):
                rec["problems"].append(
                    f"expected {expected_size}x{expected_size}, got {im.width}x{im.height}"
                )
            arr = np.asarray(im.convert("RGBA"), dtype=np.float32)
    except Exception as exc:
        rec["problems"].append(f"failed to decode PNG: {exc}")
        return rec

    alpha = arr[:, :, 3]
    rgb = arr[:, :, :3]
    transparent_pct = float(100.0 * (alpha < 16.0).mean())
    rec["alpha_transparent_pct"] = round(transparent_pct, 2)
    if not (min_transparent_pct <= transparent_pct <= max_transparent_pct):
        rec["problems"].append(
            f"alpha_transparent_pct {transparent_pct:.2f}% outside [{min_transparent_pct}%, {max_transparent_pct}%]"
        )

    fg_mask = alpha >= 16.0
    full_stddev = float(np.std(rgb, axis=(0, 1)).max())
    if fg_mask.any():
        fg_stddev = float(np.std(rgb[fg_mask], axis=0).max())
    else:
        fg_stddev = 0.0
    rec["stddev"] = round(fg_stddev, 2)
    rec["full_stddev"] = round(full_stddev, 2)
    if fg_stddev < min_stddev:
        rec["problems"].append(f"low artwork stddev {fg_stddev:.2f} < {min_stddev:.2f}")

    h, w = alpha.shape
    border_mask = np.zeros((h, w), dtype=bool)
    b = min(2, h, w)
    border_mask[:b, :] = True
    border_mask[-b:, :] = True
    border_mask[:, :b] = True
    border_mask[:, -b:] = True
    border_opaque_pct = float(100.0 * (alpha[border_mask] >= 128.0).mean())
    rec["border_opaque_pct"] = round(border_opaque_pct, 2)
    if border_opaque_pct > max_border_opaque_pct:
        rec["problems"].append(
            f"clipped border: {border_opaque_pct:.2f}% opaque pixels on outer 2px > {max_border_opaque_pct:.2f}%"
        )

    rec["ok"] = len(rec["problems"]) == 0
    return rec


def _make_checkerboard(size: int, sq: int = 12) -> Image.Image:
    ys, xs = np.indices((size, size))
    pat = ((xs // sq) + (ys // sq)) % 2
    arr = np.where(pat[:, :, None] == 0, 38, 52).astype(np.uint8)
    return Image.fromarray(np.repeat(arr, 3, axis=2), mode="RGB")


def _render_preview_sheet(
    items: list[dict[str, Any]],
    images: list[Image.Image],
    *,
    cols: int,
    out_path: Path,
    tile_size: int = 160,
) -> None:
    rows = max(1, math.ceil(len(images) / cols))
    pad = 14
    gap = 12
    label_h = 26
    sheet_w = pad * 2 + cols * tile_size + max(0, cols - 1) * gap
    sheet_h = pad * 2 + rows * (tile_size + label_h) + max(0, rows - 1) * gap
    sheet = Image.new("RGB", (sheet_w, sheet_h), (16, 19, 26))
    draw = ImageDraw.Draw(sheet)
    font = _load_font(12, bold=True)
    checker = _make_checkerboard(tile_size)

    for idx, (meta, im) in enumerate(zip(items, images)):
        c = idx % cols
        r = idx // cols
        x0 = pad + c * (tile_size + gap)
        y0 = pad + r * (tile_size + label_h + gap)
        bg = checker.copy()
        thumb = im.resize((tile_size, tile_size), Image.LANCZOS)
        bg.paste(thumb, (0, 0), thumb)
        sheet.paste(bg, (x0, y0))
        draw.rectangle((x0 - 1, y0 - 1, x0 + tile_size, y0 + tile_size), outline=(66, 74, 96), width=1)
        draw.text((x0 + 2, y0 + tile_size + 5), meta["filename"], fill=(228, 234, 244), font=font)

    sheet.save(out_path, format="PNG")


def slice_sheet(
    sheet_path: Path,
    names: list[str],
    out_dir: Path,
    *,
    size: int = DEFAULT_SIZE,
    grid: str = DEFAULT_GRID,
    prefix: str = DEFAULT_PREFIX,
) -> dict[str, Any]:
    """Slice a grid icon sheet into individual RGBA PNGs, `_preview.png`, and `_manifest.json`."""
    cols, rows = parse_grid(grid)
    if not names:
        raise ValueError("--names must list at least one icon name")
    if len(names) > cols * rows:
        raise ValueError(f"received {len(names)} names for a {cols}x{rows} grid")
    if not sheet_path.is_file():
        raise FileNotFoundError(f"sheet not found: {sheet_path}")

    with Image.open(sheet_path) as opened:
        opened.load()
        sheet_rgba = opened.convert("RGBA")

    arr_rgb = np.asarray(sheet_rgba.convert("RGB"), dtype=np.float32)
    h, w, _ = arr_rgb.shape
    x_splits = [0, *_find_grid_splits(arr_rgb, cols, axis=0), w]
    y_splits = [0, *_find_grid_splits(arr_rgb, rows, axis=1), h]

    boxes: list[tuple[int, int, int, int]] = []
    for r in range(rows):
        for c in range(cols):
            boxes.append((x_splits[c], y_splits[r], x_splits[c + 1], y_splits[r + 1]))

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_icons: list[dict[str, Any]] = []
    rendered_images: list[Image.Image] = []
    problems: list[str] = []

    for idx, (raw_name, box) in enumerate(zip(names, boxes)):
        clean_name = raw_name.strip()
        if not clean_name:
            raise ValueError(f"empty icon name at index {idx}")
        filename = f"{clean_name}.png" if (prefix and clean_name.startswith(prefix)) else f"{prefix}{clean_name}.png"
        dest = out_dir / filename

        cell = sheet_rgba.crop(box)
        extracted, bg_rgb = extract_icon_rgba(cell)
        normalized = normalize_icon_canvas(extracted, size=size, padding_fraction=PADDING_FRACTION)
        normalized.save(dest, format="PNG")
        rendered_images.append(normalized)

        chk = inspect_icon(dest, expected_size=size)
        entry = {
            "index": idx,
            "name": clean_name,
            "filename": filename,
            "path": str(dest),
            "cell_box": list(box),
            "detected_bg_rgb": bg_rgb,
            "sha256": _sha256_file(dest),
            "alpha_transparent_pct": chk["alpha_transparent_pct"],
            "stddev": chk["stddev"],
            "border_opaque_pct": chk["border_opaque_pct"],
            "ok": chk["ok"],
            "problems": chk["problems"],
        }
        manifest_icons.append(entry)
        for p in chk["problems"]:
            problems.append(f"{filename}: {p}")

    preview_path = out_dir / "_preview.png"
    _render_preview_sheet(manifest_icons, rendered_images, cols=cols, out_path=preview_path)

    manifest = {
        "ok": len(problems) == 0,
        "source_sheet": str(sheet_path),
        "sheet_size": [w, h],
        "grid": f"{cols}x{rows}",
        "size": size,
        "prefix": prefix,
        "icon_count": len(manifest_icons),
        "preview_path": str(preview_path),
        "icons": manifest_icons,
        "problems": problems,
    }
    manifest_path = out_dir / "_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest


def check_dir(
    icon_dir: Path,
    *,
    size: int = DEFAULT_SIZE,
    prefix: str = DEFAULT_PREFIX,
) -> dict[str, Any]:
    """Validate all `{prefix}*.png` icons in `icon_dir`."""
    report: dict[str, Any] = {
        "ok": False,
        "dir": str(icon_dir),
        "expected_size": size,
        "prefix": prefix,
        "icon_count": 0,
        "icons": [],
        "problems": [],
    }
    if not icon_dir.is_dir():
        report["problems"].append(f"directory does not exist: {icon_dir}")
        return report

    paths = sorted(
        p
        for p in icon_dir.glob(f"{prefix}*.png")
        if p.is_file() and not p.name.startswith("_")
    )
    if not paths:
        report["problems"].append(f"no {prefix}*.png files found in {icon_dir}")
        return report

    report["icon_count"] = len(paths)
    for p in paths:
        res = inspect_icon(p, expected_size=size)
        report["icons"].append(res)
        for prob in res["problems"]:
            report["problems"].append(f"{p.name}: {prob}")

    report["ok"] = len(report["problems"]) == 0
    return report


def _emit_json(arg_json: str | None, payload: dict[str, Any]) -> None:
    if arg_json == "-":
        print(json.dumps(payload, indent=2))
    elif arg_json:
        jp = Path(arg_json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sl = sub.add_parser("slice", help="slice a 3x3 sheet into centered 256x256 RGBA icons")
    sl.add_argument("--sheet", required=True, help="source icon sheet PNG path")
    sl.add_argument("--names", required=True, help="comma-separated icon names (e.g. a,b,c,...)")
    sl.add_argument("--out-dir", required=True, help="output directory for icons, _preview.png, _manifest.json")
    sl.add_argument("--size", type=int, default=DEFAULT_SIZE, help=f"output square icon size (default: {DEFAULT_SIZE})")
    sl.add_argument("--grid", default=DEFAULT_GRID, help=f"grid layout CxR (default: {DEFAULT_GRID})")
    sl.add_argument("--prefix", default=DEFAULT_PREFIX, help=f"filename prefix (default: {DEFAULT_PREFIX!r})")
    sl.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout or write JSON report to path",
    )

    chk = sub.add_parser("check", help="validate sliced icon_*.png files in a directory")
    chk.add_argument("--dir", required=True, help="directory containing icon_*.png files")
    chk.add_argument("--size", type=int, default=DEFAULT_SIZE, help=f"expected icon size (default: {DEFAULT_SIZE})")
    chk.add_argument("--prefix", default=DEFAULT_PREFIX, help=f"icon filename prefix (default: {DEFAULT_PREFIX!r})")
    chk.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout or write JSON report to path",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "slice":
        names = [n.strip() for n in args.names.split(",") if n.strip()]
        try:
            manifest = slice_sheet(
                Path(args.sheet),
                names,
                Path(args.out_dir),
                size=args.size,
                grid=args.grid,
                prefix=args.prefix,
            )
        except (ValueError, OSError) as exc:
            parser.error(str(exc))

        _emit_json(args.json, manifest)
        if args.json != "-":
            status = "PASS" if manifest["ok"] else "FAIL"
            print(f"{status} sliced={manifest['icon_count']} out_dir={args.out_dir}")
            for prob in manifest["problems"]:
                print(f"  - {prob}")
        return 0 if manifest["ok"] else 1

    if args.command == "check":
        report = check_dir(Path(args.dir), size=args.size, prefix=args.prefix)
        _emit_json(args.json, report)
        if args.json != "-":
            status = "PASS" if report["ok"] else "FAIL"
            print(f"{status} icons={report['icon_count']} dir={args.dir}")
            for prob in report["problems"]:
                print(f"  - {prob}")
        return 0 if report["ok"] else 1

    parser.error(f"unknown command: {args.command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
