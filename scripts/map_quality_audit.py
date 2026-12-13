#!/usr/bin/env python3
"""Map quality & hub visual-richness auditor (Open-Ro).

Audits three permanent map-quality pillars:
  1. Player Pen Dimensions (`--world-luau`): parses Luau `WorldBuilder.luau` for
     pen width and depth (`xMin`/`xMax` & `zMin`/`zMax`, `penWidth`/`penDepth`,
     `PenFloor`/`PlotFloor` `Vector3.new`, or `slotPositions` span), enforcing
     `pen_width >= --min-pen-w` and `pen_depth >= --min-pen-d`.
  2. Landmark Mesh Count (`--meshes-dir`): inspects `.luau` mesh modules and
     counts nontrivial landmark/map meshes (`>= --min-tris` triangles/voxels,
     default 100), excluding small character/weight/mount/accessory/seal modules.
  3. Hub Visual Richness (`--hub-image`): verifies non-blank PNG and scores
     edge density, HSV saturation, and color spread across 3 horizontal bands
     (top/middle/bottom).

Exits 0 only when pen dimensions, landmark count, and hub image checks pass.

Usage:
  python3 scripts/map_quality_audit.py audit \
      --world-luau game/src/Server/WorldBuilder.luau \
      --meshes-dir game/src/Shared/Meshes \
      --hub-image captures/hub.png \
      --min-pen-w 24 --min-pen-d 38 --min-landmark-meshes 6 --json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageStat

DEFAULT_MIN_PEN_W = 24.0
DEFAULT_MIN_PEN_D = 38.0
DEFAULT_MIN_LANDMARK_MESHES = 6
DEFAULT_MIN_TRIS = 100
DEFAULT_MIN_IMAGE_STDDEV = 2.0

NON_LANDMARK_PREFIXES = (
    "r6bevel_",
    "r15_",
    "char_",
    "character_",
    "weight_",
    "mount_",
    "weapon_",
    "sword_",
    "accessory_",
    "hair_",
    "seal_",
)
NON_LANDMARK_SUFFIXES = (
    "_hair",
    "_cape",
    "_blades",
    "_staff",
    "_mantle",
    "_hathair",
    "_hairhorns",
)


def _strip_luau_comments(text: str) -> str:
    text = re.sub(r"--\[\[.*?\]\]", "", text, flags=re.S)
    return re.sub(r"--[^\n]*", "", text)


def _eval_pair_span(expr_lo: str, expr_hi: str) -> float | None:
    """Compute `hi - lo` for numeric literals or `var - A, var + B` expressions."""
    expr_lo = expr_lo.strip()
    expr_hi = expr_hi.strip()
    num_re = r"[-+]?\d+(?:\.\d+)?"

    m_lo = re.fullmatch(num_re, expr_lo)
    m_hi = re.fullmatch(num_re, expr_hi)
    if m_lo and m_hi:
        return abs(float(m_hi.group(0)) - float(m_lo.group(0)))

    # Handle `<ident> +/- <num>` on both sides with matching ident
    rel_re = re.compile(rf"^([A-Za-z_][A-Za-z0-9_]*)\s*([+-])\s*({num_re})$")
    r_lo = rel_re.match(expr_lo)
    r_hi = rel_re.match(expr_hi)
    if r_lo and r_hi and r_lo.group(1) == r_hi.group(1):
        v_lo = float(r_lo.group(3)) * (-1.0 if r_lo.group(2) == "-" else 1.0)
        v_hi = float(r_hi.group(3)) * (-1.0 if r_hi.group(2) == "-" else 1.0)
        return abs(v_hi - v_lo)
    return None


def parse_pen_dimensions(luau_text: str) -> dict[str, Any]:
    """Parse pen width & depth from WorldBuilder.luau using multiple supported patterns."""
    code = _strip_luau_comments(luau_text)
    width: float | None = None
    depth: float | None = None
    sources: list[str] = []

    # 1. Tuple assignments: local xMin, xMax = ... and local zMin, zMax = ...
    xm = re.search(r"\bxMin\s*,\s*xMax\s*=\s*([^,\n]+)\s*,\s*([^\n]+)", code)
    zm = re.search(r"\bzMin\s*,\s*zMax\s*=\s*([^,\n]+)\s*,\s*([^\n]+)", code)
    if xm:
        span_x = _eval_pair_span(xm.group(1), xm.group(2))
        if span_x is not None:
            width = span_x
            sources.append("xMin/xMax")
    if zm:
        span_z = _eval_pair_span(zm.group(1), zm.group(2))
        if span_z is not None:
            depth = span_z
            sources.append("zMin/zMax")

    # 1b. Separate xMin = ... / xMax = ... assignments
    if width is None:
        m_lo = re.search(r"\b(?:pen|plot)?xMin\s*=\s*([^\n;]+)", code, re.I)
        m_hi = re.search(r"\b(?:pen|plot)?xMax\s*=\s*([^\n;]+)", code, re.I)
        if m_lo and m_hi:
            span_x = _eval_pair_span(m_lo.group(1), m_hi.group(1))
            if span_x is not None:
                width = span_x
                sources.append("xMin/xMax_single")
    if depth is None:
        m_lo = re.search(r"\b(?:pen|plot)?zMin\s*=\s*([^\n;]+)", code, re.I)
        m_hi = re.search(r"\b(?:pen|plot)?zMax\s*=\s*([^\n;]+)", code, re.I)
        if m_lo and m_hi:
            span_z = _eval_pair_span(m_lo.group(1), m_hi.group(1))
            if span_z is not None:
                depth = span_z
                sources.append("zMin/zMax_single")

    # 2. Explicit width/depth variables (PEN_W, penWidth, plotWidth, etc.)
    if width is None:
        mw = re.search(
            r"\b(?:PEN_WIDTH|PEN_W|penWidth|penW|plotWidth|plotW)\s*=\s*([-+]?\d+(?:\.\d+)?)",
            code,
        )
        if mw:
            width = abs(float(mw.group(1)))
            sources.append("penWidth_var")
    if depth is None:
        md = re.search(
            r"\b(?:PEN_DEPTH|PEN_D|penDepth|penD|plotDepth|plotD)\s*=\s*([-+]?\d+(?:\.\d+)?)",
            code,
        )
        if md:
            depth = abs(float(md.group(1)))
            sources.append("penDepth_var")

    # 3. PenFloor / PlotFloor Vector3.new(w, h, d)
    if width is None or depth is None:
        floor_m = re.search(
            r"(?:PenFloor|PlotFloor).{0,240}?Vector3\.new\(\s*([-+]?\d+(?:\.\d+)?)\s*,\s*[-+]?\d+(?:\.\d+)?\s*,\s*([-+]?\d+(?:\.\d+)?)\s*\)",
            code,
            re.S,
        )
        if floor_m:
            if width is None:
                width = abs(float(floor_m.group(1)))
                sources.append("PenFloor")
            if depth is None:
                depth = abs(float(floor_m.group(2)))
                sources.append("PenFloor")

    # 4. slotPositions literal Vector3.new list span
    if width is None or depth is None:
        slots_block = re.search(r"slotPositions\s*(?::[^=]+)?=\s*\{(.*?)\}", code, re.S)
        if slots_block:
            pts = re.findall(
                r"Vector3\.new\(\s*([-+]?\d+(?:\.\d+)?)\s*,\s*[-+]?\d+(?:\.\d+)?\s*,\s*([-+]?\d+(?:\.\d+)?)\s*\)",
                slots_block.group(1),
            )
            if len(pts) >= 2:
                xs = [float(x) for x, _ in pts]
                zs = [float(z) for _, z in pts]
                if width is None:
                    width = max(xs) - min(xs)
                    sources.append("slotPositions_span")
                if depth is None:
                    depth = max(zs) - min(zs)
                    sources.append("slotPositions_span")

    return {
        "width": round(width, 3) if width is not None else None,
        "depth": round(depth, 3) if depth is not None else None,
        "sources": sources,
    }


def is_excluded_non_landmark(path: Path) -> bool:
    stem = path.stem.lower()
    if stem.startswith(("landmark_", "map_")):
        return False
    if stem.startswith(NON_LANDMARK_PREFIXES):
        return True
    if stem.endswith(NON_LANDMARK_SUFFIXES):
        return True
    return False


def count_mesh_primitives(luau_text: str) -> dict[str, int]:
    """Count triangles and/or voxels inside a `.luau` mesh module."""
    code = _strip_luau_comments(luau_text)
    tri_count = 0
    for m in re.finditer(r"\btris\s*=\s*\{", code):
        start = m.end()
        # Scan balanced braces for this tris table
        depth = 1
        pos = start
        n = len(code)
        while pos < n and depth > 0:
            ch = code[pos]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            pos += 1
        block = code[start : pos - 1]
        tri_count += len(re.findall(r"\{\s*\d+\s*,\s*\d+\s*,\s*\d+", block))

    voxel_count = 0
    for m in re.finditer(r"\b(?:voxels|blocks|cubes)\s*=\s*\{", code):
        start = m.end()
        depth = 1
        pos = start
        n = len(code)
        while pos < n and depth > 0:
            ch = code[pos]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            pos += 1
        block = code[start : pos - 1]
        voxel_count += len(re.findall(r"\{[^{}]+\}", block))

    vert_count = len(re.findall(r"Vector3\.new\(", code))
    total = tri_count + voxel_count
    if total == 0 and vert_count >= 3:
        total = vert_count // 3
    return {
        "tris": tri_count,
        "voxels": voxel_count,
        "verts": vert_count,
        "total": total,
    }


def audit_meshes_dir(
    meshes_dir: Path,
    *,
    min_tris: int = DEFAULT_MIN_TRIS,
) -> dict[str, Any]:
    """Scan `.luau` mesh modules in `meshes_dir` and count nontrivial landmark meshes."""
    files = sorted(meshes_dir.rglob("*.luau"))
    landmarks: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    trivial: list[dict[str, Any]] = []

    for fp in files:
        counts = count_mesh_primitives(fp.read_text(encoding="utf-8", errors="replace"))
        entry = {
            "name": fp.stem,
            "path": str(fp),
            **counts,
        }
        if is_excluded_non_landmark(fp):
            excluded.append(entry)
        elif counts["total"] >= min_tris:
            landmarks.append(entry)
        else:
            trivial.append(entry)

    return {
        "total_luau_files": len(files),
        "nontrivial_landmark_count": len(landmarks),
        "excluded_non_landmark_count": len(excluded),
        "trivial_landmark_count": len(trivial),
        "landmarks": landmarks,
        "trivial": trivial,
    }


def score_hub_image(
    hub_image_path: Path,
    *,
    min_stddev: float = DEFAULT_MIN_IMAGE_STDDEV,
) -> dict[str, Any]:
    """Score hub PNG visual richness across 3 horizontal bands (edge density + saturation + spread)."""
    result: dict[str, Any] = {
        "ok": False,
        "path": str(hub_image_path),
        "size": None,
        "stddev": 0.0,
        "richness_score": 0.0,
        "bands": [],
        "problems": [],
    }
    if not hub_image_path.is_file():
        result["problems"].append(f"hub image not found: {hub_image_path}")
        return result

    try:
        with Image.open(hub_image_path) as opened:
            opened.load()
            rgb_im = opened.convert("RGB")
    except Exception as exc:
        result["problems"].append(f"could not decode hub image: {exc}")
        return result

    w, h = rgb_im.size
    result["size"] = [w, h]
    stat = ImageStat.Stat(rgb_im)
    max_std = float(max(stat.stddev)) if stat.stddev else 0.0
    result["stddev"] = round(max_std, 3)
    if max_std < min_stddev:
        result["problems"].append(
            f"blank/flat hub image (stddev {max_std:.2f} < {min_stddev:.2f})"
        )
        return result

    arr = np.asarray(rgb_im, dtype=np.float32)
    if h < 3 or w < 3:
        result["problems"].append(f"hub image too small to score 3 bands: {w}x{h}")
        return result

    band_bounds = [
        ("top", 0, h // 3),
        ("middle", h // 3, (2 * h) // 3),
        ("bottom", (2 * h) // 3, h),
    ]
    bands: list[dict[str, Any]] = []
    band_scores: list[float] = []

    for label, y0, y1 in band_bounds:
        sub = arr[y0:y1]
        lum = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
        if lum.shape[0] >= 2 and lum.shape[1] >= 2:
            gx = np.abs(lum[:, 1:] - lum[:, :-1])[:-1, :]
            gy = np.abs(lum[1:, :] - lum[:-1, :])[:, :-1]
            grad = np.hypot(gx, gy)
            edge_density = float((grad > 18.0).mean())
        else:
            edge_density = 0.0

        cmax = sub.max(axis=2)
        cmin = sub.min(axis=2)
        sat = np.where(cmax > 1.0, (cmax - cmin) / np.maximum(cmax, 1.0), 0.0)
        mean_sat = float(sat.mean())
        colorful_pct = float(100.0 * (sat > 0.25).mean())
        color_spread = float(np.std(sub, axis=(0, 1)).mean())

        # Normalized 0..100 richness score per band
        edge_term = min(1.0, edge_density / 0.18) * 40.0
        sat_term = min(1.0, mean_sat / 0.35) * 30.0
        spread_term = min(1.0, color_spread / 55.0) * 30.0
        score = edge_term + sat_term + spread_term
        band_scores.append(score)

        bands.append(
            {
                "band": label,
                "y_range": [y0, y1],
                "edge_density": round(edge_density, 4),
                "mean_saturation": round(mean_sat, 4),
                "colorful_pct": round(colorful_pct, 2),
                "color_spread": round(color_spread, 2),
                "score": round(score, 2),
            }
        )

    result["bands"] = bands
    result["richness_score"] = round(sum(band_scores) / len(band_scores), 2)
    result["ok"] = True
    return result


def run_audit(
    world_luau: Path,
    meshes_dir: Path,
    hub_image: Path,
    *,
    min_pen_w: float = DEFAULT_MIN_PEN_W,
    min_pen_d: float = DEFAULT_MIN_PEN_D,
    min_landmark_meshes: int = DEFAULT_MIN_LANDMARK_MESHES,
    min_tris: int = DEFAULT_MIN_TRIS,
    min_richness: float = 0.0,
) -> dict[str, Any]:
    """Run all three map-quality audit checks and aggregate pass/fail."""
    problems: list[str] = []

    if not world_luau.is_file():
        pen_info: dict[str, Any] = {"width": None, "depth": None, "sources": []}
        problems.append(f"world luau file not found: {world_luau}")
    else:
        pen_info = parse_pen_dimensions(world_luau.read_text(encoding="utf-8", errors="replace"))
        pw, pd = pen_info["width"], pen_info["depth"]
        if pw is None or pd is None:
            problems.append(
                f"could not parse pen width/depth from {world_luau} (parsed width={pw}, depth={pd})"
            )
        else:
            if pw < min_pen_w:
                problems.append(f"pen width {pw} < min_pen_w {min_pen_w}")
            if pd < min_pen_d:
                problems.append(f"pen depth {pd} < min_pen_d {min_pen_d}")

    if not meshes_dir.is_dir():
        mesh_info: dict[str, Any] = {
            "total_luau_files": 0,
            "nontrivial_landmark_count": 0,
            "excluded_non_landmark_count": 0,
            "trivial_landmark_count": 0,
            "landmarks": [],
            "trivial": [],
        }
        problems.append(f"meshes directory not found: {meshes_dir}")
    else:
        mesh_info = audit_meshes_dir(meshes_dir, min_tris=min_tris)
        if mesh_info["nontrivial_landmark_count"] < min_landmark_meshes:
            problems.append(
                f"landmark mesh count {mesh_info['nontrivial_landmark_count']} < "
                f"min_landmark_meshes {min_landmark_meshes}"
            )

    hub_info = score_hub_image(hub_image)
    problems.extend(hub_info["problems"])
    if hub_info["ok"] and min_richness > 0.0 and hub_info["richness_score"] < min_richness:
        problems.append(
            f"hub richness_score {hub_info['richness_score']:.2f} < min_richness {min_richness:.2f}"
        )

    return {
        "ok": len(problems) == 0,
        "world_luau": str(world_luau),
        "meshes_dir": str(meshes_dir),
        "hub_image": str(hub_image),
        "thresholds": {
            "min_pen_w": min_pen_w,
            "min_pen_d": min_pen_d,
            "min_landmark_meshes": min_landmark_meshes,
            "min_tris": min_tris,
            "min_richness": min_richness,
        },
        "pen": pen_info,
        "meshes": mesh_info,
        "hub": hub_info,
        "problems": problems,
    }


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

    aud = sub.add_parser("audit", help="audit WorldBuilder pen size, landmark meshes, and hub image richness")
    aud.add_argument("--world-luau", required=True, help="path to WorldBuilder.luau")
    aud.add_argument("--meshes-dir", required=True, help="directory of .luau mesh modules")
    aud.add_argument("--hub-image", required=True, help="hub overview screenshot PNG")
    aud.add_argument("--min-pen-w", type=float, default=DEFAULT_MIN_PEN_W)
    aud.add_argument("--min-pen-d", type=float, default=DEFAULT_MIN_PEN_D)
    aud.add_argument("--min-landmark-meshes", type=int, default=DEFAULT_MIN_LANDMARK_MESHES)
    aud.add_argument("--min-tris", type=int, default=DEFAULT_MIN_TRIS)
    aud.add_argument("--min-richness", type=float, default=0.0)
    aud.add_argument(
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
    if args.command != "audit":
        parser.error(f"unknown command: {args.command}")

    report = run_audit(
        Path(args.world_luau),
        Path(args.meshes_dir),
        Path(args.hub_image),
        min_pen_w=args.min_pen_w,
        min_pen_d=args.min_pen_d,
        min_landmark_meshes=args.min_landmark_meshes,
        min_tris=args.min_tris,
        min_richness=args.min_richness,
    )
    _emit_json(args.json, report)
    if args.json != "-":
        status = "PASS" if report["ok"] else "FAIL"
        pen = report["pen"]
        print(
            f"{status} pen={pen['width']}x{pen['depth']} "
            f"landmarks={report['meshes']['nontrivial_landmark_count']} "
            f"hub_richness={report['hub']['richness_score']}"
        )
        for prob in report["problems"]:
            print(f"  - {prob}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
