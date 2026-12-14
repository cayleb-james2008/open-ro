#!/usr/bin/env python3
"""Character ViewportFrame & reference-vs-ingame verification tools (Open-Ro).

Two subcommands:
  1. `check-viewports`: samples each ViewportFrame ROI inside Index or Drawer
     screenshots (sampling the inner 70% core to skip rounded corner strokes and
     bezel frames), failing non-zero with exact empty/solid-color slot indices.
  2. `compare`: stitches labeled side-by-side Reference vs In-Game Character
     inspection sheets from either `--pairs-json` or `--refs-dir` + `--renders-dir`.

Usage:
  python3 scripts/character_verify_sheet.py check-viewports \
      --image index_modal.png --grid 4,3,120,160,180,210,16,16 --json
  python3 scripts/character_verify_sheet.py check-viewports \
      --image drawer.png --rois-json slots.json --min-stddev 6.0 --json
  python3 scripts/character_verify_sheet.py compare \
      --refs-dir art/refs --renders-dir captures/chars --out compare_sheet.png
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageStat

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
DEFAULT_MIN_STDDEV = 6.0
INNER_CORE_FRACTION = 0.70


def _load_font(size: int = 14, bold: bool = False) -> ImageFont.ImageFont:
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


def parse_grid_spec(spec: str) -> tuple[int, int, int, int, int, int, int, int]:
    """Parse 'cols,rows,x0,y0,w,h,gap_x,gap_y' into 8 integers."""
    parts = [p.strip() for p in spec.split(",")]
    if len(parts) != 8:
        raise ValueError(
            f"--grid must be cols,rows,x0,y0,w,h,gap_x,gap_y (8 values), got {spec!r}"
        )
    try:
        cols, rows, x0, y0, w, h, gx, gy = (int(round(float(p))) for p in parts)
    except ValueError as exc:
        raise ValueError(f"--grid values must be numeric: {spec!r}") from exc
    if cols < 1 or rows < 1 or w < 1 or h < 1:
        raise ValueError(f"--grid cols/rows/w/h must be >= 1: {spec!r}")
    return cols, rows, x0, y0, w, h, gx, gy


def rois_from_grid(cols: int, rows: int, x0: int, y0: int, w: int, h: int, gap_x: int, gap_y: int) -> list[dict[str, Any]]:
    rois: list[dict[str, Any]] = []
    idx = 0
    for r in range(rows):
        for c in range(cols):
            rois.append(
                {
                    "index": idx,
                    "name": f"slot_{idx}",
                    "x": x0 + c * (w + gap_x),
                    "y": y0 + r * (h + gap_y),
                    "w": w,
                    "h": h,
                }
            )
            idx += 1
    return rois


def load_rois_json(path: Path) -> list[dict[str, Any]]:
    """Load ViewportFrame ROIs from a JSON file (list of rects, or dict with rois/grid)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        if "grid" in data and isinstance(data["grid"], dict):
            g = data["grid"]
            return rois_from_grid(
                int(g["cols"]),
                int(g["rows"]),
                int(g["x0"]),
                int(g["y0"]),
                int(g["w"]),
                int(g["h"]),
                int(g.get("gap_x", 0)),
                int(g.get("gap_y", 0)),
            )
        raw = data.get("rois") or data.get("slots")
        if not isinstance(raw, list):
            raise ValueError(f"{path}: expected 'rois' or 'slots' list in JSON object")
    elif isinstance(data, list):
        raw = data
    else:
        raise ValueError(f"{path}: ROIs JSON must be a list or object")

    rois: list[dict[str, Any]] = []
    for idx, item in enumerate(raw):
        if isinstance(item, (list, tuple)) and len(item) == 4:
            x, y, w, h = (int(v) for v in item)
            name = f"slot_{idx}"
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("label") or f"slot_{idx}")
            if all(k in item for k in ("x", "y", "w", "h")):
                x, y, w, h = int(item["x"]), int(item["y"]), int(item["w"]), int(item["h"])
            elif all(k in item for k in ("x0", "y0", "x1", "y1")):
                x, y = int(item["x0"]), int(item["y0"])
                w, h = int(item["x1"]) - x, int(item["y1"]) - y
            else:
                raise ValueError(f"{path}: ROI #{idx} needs x,y,w,h or x0,y0,x1,y1")
        else:
            raise ValueError(f"{path}: ROI #{idx} has invalid format")
        rois.append({"index": idx, "name": name, "x": x, "y": y, "w": w, "h": h})
    return rois


def inner_core_box(x: int, y: int, w: int, h: int, fraction: float = INNER_CORE_FRACTION) -> tuple[int, int, int, int]:
    """Return centered inner core `(cx0, cy0, cx1, cy1)` skipping outer rounded corner strokes."""
    cw = max(1, round(w * fraction))
    ch = max(1, round(h * fraction))
    cx0 = x + (w - cw) // 2
    cy0 = y + (h - ch) // 2
    return cx0, cy0, cx0 + cw, cy0 + ch


def check_viewports(
    image_path: Path,
    rois: list[dict[str, Any]],
    *,
    min_stddev: float = DEFAULT_MIN_STDDEV,
    out_path: Path | None = None,
) -> dict[str, Any]:
    """Sample inner 70% core of each ViewportFrame ROI; fail on empty or solid-color slots."""
    report: dict[str, Any] = {
        "ok": False,
        "image": str(image_path),
        "min_stddev": min_stddev,
        "core_fraction": INNER_CORE_FRACTION,
        "slot_count": len(rois),
        "slots": [],
        "failed_slots": [],
        "problems": [],
    }
    if not image_path.is_file():
        report["problems"].append(f"image not found: {image_path}")
        return report
    if not rois:
        report["problems"].append("no viewport ROIs supplied")
        return report

    try:
        with Image.open(image_path) as opened:
            opened.load()
            rgb = opened.convert("RGB")
    except Exception as exc:
        report["problems"].append(f"could not decode image {image_path}: {exc}")
        return report

    img_w, img_h = rgb.size
    report["image_size"] = [img_w, img_h]
    failed: list[int] = []
    overlay = rgb.copy() if out_path else None
    draw = ImageDraw.Draw(overlay) if overlay is not None else None
    font = _load_font(12, bold=True) if overlay is not None else None

    for roi in rois:
        idx = int(roi["index"])
        name = str(roi.get("name") or f"slot_{idx}")
        x, y, w, h = int(roi["x"]), int(roi["y"]), int(roi["w"]), int(roi["h"])
        cx0, cy0, cx1, cy1 = inner_core_box(x, y, w, h)

        slot_rec: dict[str, Any] = {
            "index": idx,
            "name": name,
            "roi": [x, y, w, h],
            "core_box": [cx0, cy0, cx1, cy1],
            "ok": False,
            "stddev": 0.0,
            "mean_stddev": 0.0,
            "reason": None,
        }

        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > img_w or y + h > img_h:
            slot_rec["reason"] = f"ROI out of bounds for {img_w}x{img_h}"
            failed.append(idx)
            report["problems"].append(f"slot {idx} ({name}): {slot_rec['reason']}")
        else:
            crop = rgb.crop((cx0, cy0, cx1, cy1))
            stat = ImageStat.Stat(crop)
            max_std = float(max(stat.stddev)) if stat.stddev else 0.0
            mean_std = float(sum(stat.stddev) / len(stat.stddev)) if stat.stddev else 0.0
            slot_rec["stddev"] = round(max_std, 4)
            slot_rec["mean_stddev"] = round(mean_std, 4)
            slot_rec["mean_rgb"] = [round(v, 1) for v in stat.mean]

            if max_std < min_stddev:
                slot_rec["reason"] = (
                    f"empty/solid viewport core (stddev {max_std:.2f} < {min_stddev:.2f})"
                )
                failed.append(idx)
                report["problems"].append(f"slot {idx} ({name}): {slot_rec['reason']}")
            else:
                slot_rec["ok"] = True

        if draw is not None and font is not None:
            color = (72, 224, 130) if slot_rec["ok"] else (245, 78, 78)
            if 0 <= x < img_w and 0 <= y < img_h:
                draw.rectangle((x, y, min(img_w - 1, x + w), min(img_h - 1, y + h)), outline=color, width=2)
                draw.rectangle((cx0, cy0, min(img_w - 1, cx1), min(img_h - 1, cy1)), outline=(255, 214, 72), width=1)
                draw.text((x + 4, y + 4), f"#{idx}", fill=color, font=font)

        report["slots"].append(slot_rec)

    if overlay is not None and out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        overlay.save(out_path, format="PNG")
        report["debug_image"] = str(out_path)

    report["failed_slots"] = failed
    report["ok"] = len(failed) == 0 and len(report["problems"]) == 0
    return report


def _fit_cell(im: Image.Image, size: int, bg: tuple[int, int, int] = (24, 28, 38)) -> Image.Image:
    cell = Image.new("RGB", (size, size), bg)
    if im.mode == "RGBA":
        rgba = im
    else:
        rgba = im.convert("RGBA")
    w, h = rgba.size
    scale = min((size - 16) / max(1, w), (size - 16) / max(1, h))
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    resized = rgba.resize((nw, nh), Image.LANCZOS)
    ox, oy = (size - nw) // 2, (size - nh) // 2
    cell.paste(resized, (ox, oy), resized)
    return cell


def _missing_tile(size: int, label: str) -> Image.Image:
    tile = Image.new("RGB", (size, size), (48, 22, 26))
    draw = ImageDraw.Draw(tile)
    font = _load_font(14, bold=True)
    draw.rectangle((2, 2, size - 3, size - 3), outline=(220, 72, 72), width=2)
    draw.text((16, size // 2 - 10), f"MISSING: {label}", fill=(255, 190, 190), font=font)
    return tile


def load_pairs_from_json(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    base = path.parent
    raw_items: list[dict[str, Any]] = []
    if isinstance(data, dict) and "pairs" in data and isinstance(data["pairs"], list):
        raw_items = data["pairs"]
    elif isinstance(data, dict):
        for name, val in data.items():
            if isinstance(val, dict):
                raw_items.append({"name": name, **val})
    elif isinstance(data, list):
        raw_items = data
    else:
        raise ValueError(f"{path}: invalid pairs JSON format")

    pairs: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        name = str(item.get("name") or item.get("character") or f"char_{idx}")
        ref_raw = item.get("ref") or item.get("reference")
        ren_raw = item.get("render") or item.get("ingame") or item.get("in_game")
        ref_p = Path(ref_raw) if ref_raw else None
        ren_p = Path(ren_raw) if ren_raw else None
        if ref_p and not ref_p.is_absolute() and not ref_p.exists() and (base / ref_p).exists():
            ref_p = base / ref_p
        if ren_p and not ren_p.is_absolute() and not ren_p.exists() and (base / ren_p).exists():
            ren_p = base / ren_p
        pairs.append({"name": name, "ref": ref_p, "render": ren_p})
    return pairs


def _stem_key(path: Path) -> str:
    s = path.stem.lower()
    for suffix in ("_reference", "_ref", "_render", "_ingame", "_in_game"):
        if s.endswith(suffix):
            s = s[: -len(suffix)]
            break
    for prefix in ("ref_", "render_", "ingame_"):
        if s.startswith(prefix):
            s = s[len(prefix) :]
            break
    return s


def load_pairs_from_dirs(refs_dir: Path, renders_dir: Path) -> list[dict[str, Any]]:
    refs = sorted(
        (p for p in refs_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda p: p.stem.lower(),
    )
    renders = sorted(
        (p for p in renders_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES),
        key=lambda p: p.stem.lower(),
    )
    render_by_exact = {p.stem.lower(): p for p in renders}
    render_by_norm = {_stem_key(p): p for p in renders}

    pairs: list[dict[str, Any]] = []
    for ref in refs:
        exact = render_by_exact.get(ref.stem.lower())
        norm = render_by_norm.get(_stem_key(ref))
        pairs.append({"name": ref.stem, "ref": ref, "render": exact or norm})
    return pairs


def build_compare_sheet(
    pairs: list[dict[str, Any]],
    out_path: Path,
    *,
    cell_size: int = 256,
    cols: int | None = None,
) -> dict[str, Any]:
    """Render side-by-side Reference vs In-Game Character sheet and return report."""
    report: dict[str, Any] = {
        "ok": False,
        "out": str(out_path),
        "pair_count": len(pairs),
        "pairs": [],
        "problems": [],
    }
    if not pairs:
        report["problems"].append("no character pairs found to compare")
        return report

    pair_cols = cols if cols is not None else (1 if len(pairs) <= 6 else 2)
    pair_cols = max(1, pair_cols)
    pair_rows = math.ceil(len(pairs) / pair_cols)

    pad = 16
    inner_gap = 8
    card_gap_x = 24
    card_gap_y = 18
    card_w = cell_size * 2 + inner_gap + 16
    card_h = cell_size + 52
    title_h = 44

    sheet_w = pad * 2 + pair_cols * card_w + max(0, pair_cols - 1) * card_gap_x
    sheet_h = title_h + pad + pair_rows * card_h + max(0, pair_rows - 1) * card_gap_y + pad

    sheet = Image.new("RGB", (sheet_w, sheet_h), (14, 17, 24))
    draw = ImageDraw.Draw(sheet)
    title_font = _load_font(16, bold=True)
    name_font = _load_font(14, bold=True)
    sub_font = _load_font(12, bold=True)

    draw.rectangle((0, 0, sheet_w, title_h), fill=(24, 29, 42))
    draw.text(
        (pad, 12),
        f"Character Reference vs In-Game Inspection ({len(pairs)} pairs)",
        fill=(242, 246, 252),
        font=title_font,
    )

    for idx, pair in enumerate(pairs):
        name = str(pair["name"])
        ref_p: Path | None = pair.get("ref")
        ren_p: Path | None = pair.get("render")
        c = idx % pair_cols
        r = idx // pair_cols
        cx = pad + c * (card_w + card_gap_x)
        cy = title_h + pad + r * (card_h + card_gap_y)

        draw.rounded_rectangle(
            (cx, cy, cx + card_w, cy + card_h),
            radius=8,
            fill=(20, 24, 34),
            outline=(56, 65, 86),
            width=1,
        )
        draw.text((cx + 10, cy + 7), name, fill=(255, 224, 112), font=name_font)
        draw.text((cx + 10, cy + 28), "REFERENCE", fill=(140, 210, 255), font=sub_font)
        draw.text((cx + 8 + cell_size + inner_gap + 2, cy + 28), "IN-GAME", fill=(132, 238, 168), font=sub_font)

        pair_probs: list[str] = []
        if ref_p and ref_p.is_file():
            try:
                with Image.open(ref_p) as im:
                    im.load()
                    ref_tile = _fit_cell(im, cell_size)
            except Exception as exc:
                ref_tile = _missing_tile(cell_size, "REF DECODE")
                pair_probs.append(f"{name}: ref decode failed ({exc})")
        else:
            ref_tile = _missing_tile(cell_size, "REF")
            pair_probs.append(f"{name}: missing reference image ({ref_p})")

        if ren_p and ren_p.is_file():
            try:
                with Image.open(ren_p) as im:
                    im.load()
                    ren_tile = _fit_cell(im, cell_size)
            except Exception as exc:
                ren_tile = _missing_tile(cell_size, "RENDER DECODE")
                pair_probs.append(f"{name}: render decode failed ({exc})")
        else:
            ren_tile = _missing_tile(cell_size, "IN-GAME")
            pair_probs.append(f"{name}: missing in-game render ({ren_p})")

        sheet.paste(ref_tile, (cx + 8, cy + 44))
        sheet.paste(ren_tile, (cx + 8 + cell_size + inner_gap, cy + 44))

        report["pairs"].append(
            {
                "name": name,
                "ref": str(ref_p) if ref_p else None,
                "render": str(ren_p) if ren_p else None,
                "ok": len(pair_probs) == 0,
                "problems": pair_probs,
            }
        )
        report["problems"].extend(pair_probs)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    report["ok"] = len(report["problems"]) == 0
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    vp = sub.add_parser(
        "check-viewports",
        help="verify ViewportFrame slots inside Index/Drawer screenshots are non-empty",
    )
    vp.add_argument("--image", required=True, help="screenshot PNG path")
    group = vp.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--grid",
        help="grid spec cols,rows,x0,y0,w,h,gap_x,gap_y",
    )
    group.add_argument("--rois-json", help="JSON file listing ViewportFrame ROIs")
    vp.add_argument(
        "--min-stddev",
        type=float,
        default=DEFAULT_MIN_STDDEV,
        help=f"minimum required inner-70%% core channel stddev (default: {DEFAULT_MIN_STDDEV})",
    )
    vp.add_argument("--out", help="optional annotated debug PNG path")
    vp.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout or write JSON report to path",
    )

    cmp_p = sub.add_parser(
        "compare",
        help="stitch labeled side-by-side Reference vs In-Game Character inspection sheet",
    )
    cmp_p.add_argument("--pairs-json", help="JSON mapping/list of {name, ref, render}")
    cmp_p.add_argument("--refs-dir", help="directory of reference character images")
    cmp_p.add_argument("--renders-dir", help="directory of in-game character screenshots")
    cmp_p.add_argument("--out", required=True, help="output comparison sheet PNG path")
    cmp_p.add_argument("--cell-size", type=int, default=256, help="tile size in px (default: 256)")
    cmp_p.add_argument("--cols", type=int, default=None, help="pair columns per row")
    cmp_p.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout or write JSON report to path",
    )
    return parser


def _emit_json(arg_json: str | None, report: dict[str, Any]) -> None:
    if arg_json == "-":
        print(json.dumps(report, indent=2))
    elif arg_json:
        jp = Path(arg_json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check-viewports":
        try:
            if args.grid:
                rois = rois_from_grid(*parse_grid_spec(args.grid))
            else:
                rois = load_rois_json(Path(args.rois_json))
        except (ValueError, OSError, KeyError) as exc:
            parser.error(str(exc))

        report = check_viewports(
            Path(args.image),
            rois,
            min_stddev=args.min_stddev,
            out_path=Path(args.out) if args.out else None,
        )
        _emit_json(args.json, report)
        if args.json != "-":
            status = "PASS" if report["ok"] else "FAIL"
            print(
                f"{status} slots={report['slot_count']} "
                f"failed_slots={report['failed_slots']}"
            )
            for prob in report["problems"]:
                print(f"  - {prob}")
        return 0 if report["ok"] else 1

    if args.command == "compare":
        if args.pairs_json:
            try:
                pairs = load_pairs_from_json(Path(args.pairs_json))
            except (ValueError, OSError) as exc:
                parser.error(str(exc))
        elif args.refs_dir and args.renders_dir:
            refs_dir, renders_dir = Path(args.refs_dir), Path(args.renders_dir)
            if not refs_dir.is_dir():
                parser.error(f"--refs-dir is not a directory: {refs_dir}")
            if not renders_dir.is_dir():
                parser.error(f"--renders-dir is not a directory: {renders_dir}")
            pairs = load_pairs_from_dirs(refs_dir, renders_dir)
        else:
            parser.error("provide either --pairs-json or both --refs-dir and --renders-dir")

        report = build_compare_sheet(
            pairs,
            Path(args.out),
            cell_size=args.cell_size,
            cols=args.cols,
        )
        _emit_json(args.json, report)
        if args.json != "-":
            status = "PASS" if report["ok"] else "FAIL"
            print(f"{status} pairs={report['pair_count']} out={report['out']}")
            for prob in report["problems"]:
                print(f"  - {prob}")
        return 0 if report["ok"] else 1

    parser.error(f"unknown command: {args.command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
