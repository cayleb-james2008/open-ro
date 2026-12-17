#!/usr/bin/env python3
"""Deterministic Launch-Package & 2+2+2 Ads Gate.

Validates a Roblox game's complete launch kit end-to-end before live-ops/release:
  1. 512x512 store icon + listing.json integrity (zero 'Discord' strings)
  2. 6 ad/thumbnail graphics following the 2+2+2 strategy (2 poster, 2 reference_style, 2 fresh_concept) at 1920x1080
  3. 150px legibility check on icon, iconTest candidates, and all 6 graphics
  4. poster_dedupe_check compliance (intra-batch + global registry, generic 'movie poster' query)
  5. Content-safety receipts bound to exact file sha256 (.openro/art-reviews/<sha>.json or manifest receipts)
  6. Numeric claim truth check (goal_report.py + source-backed claims + no invented player milestones)
  7. gameplay_video.py check (>= 18.0 unique FPS, <= 30 MB, 6..60 s, <= 4096x2160, silent Home preview)
  8. listing.json iconTest (>= 2 square) + homeThumbnails (2..5 16:9 under 3 MB)

Usage:
  python3 scripts/launch_package_gate.py audit --game-root DIR [--manifest FILE] [--poster-registry FILE] [--json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import gameplay_video
import goal_report
import poster_dedupe_check
import roblox_art_test
import roblox_listing

MANIFEST_CANDIDATES = (
    "launch_package.json",
    ".openro/launch-package.json",
    "art/store/launch_package.json",
)
ICON_SIZE = (512, 512)
THUMB_SIZE = (1920, 1080)
CATEGORIES_222 = ("poster", "reference_style", "fresh_concept")
LEGIBILITY_MIN_STDDEV = 10.0
LEGIBILITY_MIN_RANGE = 35.0
LEGIBILITY_MIN_GRADIENT = 4.0

NUMERIC_TOKEN_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?%?(?=\s|$|[.,!?;:/])")
BANNED_HYPE_RE = re.compile(
    r"\b(?:#1\s+(?:game|roblox)|millions?\s+of\s+players?|100k\+?\s+players?|guaranteed\s+(?:win|robux))\b",
    re.I,
)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest().lower()


def resolve_manifest_path(game_root: Path, explicit: Path | None = None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_absolute() else (game_root / explicit)
    for rel in MANIFEST_CANDIDATES:
        cand = game_root / rel
        if cand.is_file():
            return cand
    return None


def has_launch_manifest(game_root: Path) -> bool:
    return resolve_manifest_path(game_root) is not None


def _resolve_in_root(game_root: Path, raw: str | Path) -> Path:
    p = Path(str(raw)).expanduser()
    resolved = (p if p.is_absolute() else (game_root / p)).resolve()
    root_resolved = game_root.resolve()
    if not resolved.is_relative_to(root_resolved):
        raise ValueError(f"path escapes game root: {raw}")
    return resolved


def check_150px_legibility(image_path: Path, *, is_icon: bool = True) -> dict[str, Any]:
    """Verify an icon or 16:9 thumbnail remains crisp and legible at 150px height."""
    if not image_path.is_file():
        return {"ok": False, "path": str(image_path), "reason": "missing file"}
    try:
        with Image.open(image_path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            target_size = (150, 150) if is_icon else (max(1, round(150 * w / max(1, h))), 150)
            small = rgb.resize(target_size, Image.Resampling.LANCZOS).convert("L")
    except Exception as exc:
        return {"ok": False, "path": str(image_path), "reason": f"unreadable image: {exc}"}

    arr = np.asarray(small, dtype=np.float32)
    stddev = float(arr.std())
    p5, p95 = float(np.percentile(arr, 5)), float(np.percentile(arr, 95))
    dyn_range = p95 - p5
    gx = np.abs(np.diff(arr, axis=1)).mean()
    gy = np.abs(np.diff(arr, axis=0)).mean()
    gradient = float(gx + gy)
    reasons: list[str] = []
    if stddev < LEGIBILITY_MIN_STDDEV:
        reasons.append(f"stddev {stddev:.1f} < {LEGIBILITY_MIN_STDDEV}")
    if dyn_range < LEGIBILITY_MIN_RANGE:
        reasons.append(f"contrast range {dyn_range:.1f} < {LEGIBILITY_MIN_RANGE}")
    if gradient < LEGIBILITY_MIN_GRADIENT:
        reasons.append(f"edge detail {gradient:.1f} < {LEGIBILITY_MIN_GRADIENT}")
    return {
        "ok": not reasons,
        "path": str(image_path),
        "target_px": list(target_size),
        "stddev": round(stddev, 2),
        "contrast_range": round(dyn_range, 2),
        "edge_gradient": round(gradient, 2),
        "reason": "; ".join(reasons) if reasons else "legible at 150px",
    }


def _check_image_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def _check_content_safety_receipt(
    game_root: Path,
    image_path: Path,
    explicit_receipts: dict[str, Any],
) -> str | None:
    """Return error string if exact sha256 lacks a passing content-safety receipt."""
    if not image_path.is_file():
        return f"cannot verify content-safety: missing {image_path}"
    sha = file_sha256(image_path)
    resolved_img = image_path.resolve()
    resolved_root = game_root.resolve()
    if not resolved_img.is_relative_to(resolved_root):
        return f"{image_path}: path escapes game root"
    rel = resolved_img.relative_to(resolved_root).as_posix()

    # 1. Standard .openro/art-reviews/<sha256>.json written by anime_art_forge.py
    review_file = game_root / ".openro" / "art-reviews" / f"{sha}.json"
    if review_file.is_file():
        try:
            rec = json.loads(review_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return f"corrupt content-safety receipt {review_file.name}: {exc}"
        if rec.get("sha256") != sha:
            return f"{rel}: receipt sha256 mismatch"
        if rec.get("content_safety") != "pass":
            return f"{rel}: content_safety={rec.get('content_safety')!r} (expected 'pass')"
        if rec.get("verdict") not in ("pass", "override"):
            return f"{rel}: review verdict={rec.get('verdict')!r}"
        return None

    # 2. Inline/referenced receipt in launch_package.json content_safety_receipts
    rec = explicit_receipts.get(rel) or explicit_receipts.get(image_path.name) or explicit_receipts.get(sha)
    if isinstance(rec, str):
        rec_path = _resolve_in_root(game_root, rec)
        if not rec_path.is_file():
            return f"{rel}: missing content-safety receipt file {rec}"
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
    if isinstance(rec, dict):
        if rec.get("sha256") and str(rec.get("sha256")).lower() != sha:
            return f"{rel}: content-safety receipt sha256 mismatch (file changed since review)"
        if rec.get("content_safety") != "pass":
            return f"{rel}: content_safety={rec.get('content_safety')!r} (expected 'pass')"
        if not rec.get("sha256"):
            return f"{rel}: content-safety receipt missing sha256 lock"
        return None

    return f"{rel}: missing content-safety receipt for sha256 {sha[:12]}"


def _poster_already_recorded_for_this_asset(
    registry: dict[str, Any],
    *,
    game: str,
    thumbnail: str,
    pin_id: str,
    sha256: str,
    poster_name: str,
) -> bool:
    norm_name = poster_dedupe_check.normalize_name(poster_name)
    for entry in registry.get("entries", []):
        if not isinstance(entry, dict):
            continue
        if (
            entry.get("game") == game
            and entry.get("thumbnail") == thumbnail
            and entry.get("pin_id") == pin_id
            and entry.get("sha256") == sha256
            and (not norm_name or poster_dedupe_check.normalize_name(entry.get("poster_name", "")) == norm_name)
        ):
            return True
    return False


def _extract_json_path(data: Any, dot_path: str) -> Any:
    cur = data
    for part in dot_path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            raise KeyError(dot_path)
    return cur


def _check_numeric_claims(
    game_root: Path,
    manifest: dict[str, Any],
    listing_data: dict[str, Any],
) -> list[str]:
    problems: list[str] = []

    # 1. Check banned hype / Discord strings
    text_fields = [
        ("listing.name", str(listing_data.get("name", ""))),
        ("listing.description", str(listing_data.get("description", ""))),
    ] + [
        (f"listing.thumbnails[{i}].alt", str(t.get("alt", "")))
        for i, t in enumerate(listing_data.get("thumbnails", []))
    ]
    for label, text in text_fields:
        if "discord" in text.lower():
            problems.append(f"{label} mentions 'Discord' (use 'Community Server')")
        if BANNED_HYPE_RE.search(text):
            problems.append(f"{label} contains unverified hype/player-count claim")

    # 2. Check declared goal reports via scripts/goal_report.py
    for rel in manifest.get("goal_reports", []):
        try:
            rep_path = _resolve_in_root(game_root, rel)
            if not rep_path.is_file():
                problems.append(f"missing goal report: {rel}")
                continue
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            gr_probs = goal_report.check(rep)
            for p in gr_probs:
                problems.append(f"goal report {rel}: {p}")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            problems.append(f"goal report {rel}: {exc}")

    # 3. Check declared numeric claims against real game source/evidence files
    verified_numbers: set[str] = {
        str(v).replace(",", "").strip() for v in manifest.get("verified_numbers", [])
    }
    claims = manifest.get("claims", [])
    if not isinstance(claims, list):
        problems.append("launch_package.claims must be a list")
        claims = []
    for idx, claim in enumerate(claims):
        if not isinstance(claim, dict):
            problems.append(f"claims[{idx}] must be an object")
            continue
        expected = claim.get("value")
        source_rel = claim.get("source")
        if expected is None or not source_rel:
            problems.append(f"claims[{idx}] missing 'value' or 'source'")
            continue
        try:
            src_path = _resolve_in_root(game_root, source_rel)
        except ValueError as exc:
            problems.append(f"claims[{idx}]: {exc}")
            continue
        if not src_path.is_file():
            problems.append(f"claims[{idx}] missing evidence source {source_rel}")
            continue
        exp_norm = str(expected).replace(",", "").strip()
        if claim.get("json_path"):
            try:
                src_json = json.loads(src_path.read_text(encoding="utf-8"))
                actual = _extract_json_path(src_json, str(claim["json_path"]))
            except (OSError, json.JSONDecodeError, KeyError) as exc:
                problems.append(f"claims[{idx}] cannot read {claim['json_path']} from {source_rel}: {exc}")
                continue
            if str(actual).replace(",", "").strip() != exp_norm:
                problems.append(f"claims[{idx}] value {expected!r} != source {actual!r} ({source_rel})")
                continue
        else:
            raw_text = src_path.read_text(encoding="utf-8", errors="replace").replace(",", "")
            if not re.search(rf"(?<!\d){re.escape(exp_norm)}(?!\d)", raw_text):
                problems.append(f"claims[{idx}] value {expected!r} not found in {source_rel}")
                continue
        verified_numbers.add(exp_norm)

    # 4. Any numeric tokens in listing text or ad copy must be backed by verified_numbers or truth_sources
    truth_corpus = ""
    for rel in manifest.get("truth_sources", []):
        try:
            p = _resolve_in_root(game_root, rel)
            if p.is_file():
                truth_corpus += "\n" + p.read_text(encoding="utf-8", errors="replace").replace(",", "")
        except (OSError, ValueError):
            pass

    allowed_benign = {str(x).replace(",", "") for x in manifest.get("benign_numbers", [])}
    for label, text in text_fields:
        for tok in NUMERIC_TOKEN_RE.findall(text):
            norm = tok.replace(",", "")
            if norm in verified_numbers or norm in allowed_benign:
                continue
            if truth_corpus and re.search(rf"(?<!\d){re.escape(norm)}(?!\d)", truth_corpus):
                continue
            problems.append(f"{label} numeric claim {tok!r} is not backed by verified claims or truth_sources")

    return problems


def _check_gameplay_video(game_root: Path, manifest: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    problems: list[str] = []
    rel = manifest.get("gameplay_video")
    if not rel:
        return ["launch_package missing gameplay_video path"], {}
    try:
        video_path = _resolve_in_root(game_root, rel)
    except ValueError as exc:
        return [str(exc)], {}
    if not video_path.is_file():
        return [f"missing gameplay_video: {rel}"], {}

    try:
        info = gameplay_video.probe(video_path)
    except SystemExit as exc:
        return [f"gameplay_video probe failed: {exc}"], {}

    fmt = info.get("format", {})
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    size = int(fmt.get("size", 0))
    duration = float(fmt.get("duration", 0) or 0)
    container = fmt.get("format_name", "")

    if not any(name in container for name in gameplay_video.ALLOWED_CONTAINERS):
        problems.append(f"gameplay_video container {container!r} is not mp4 or mov")
    if size > gameplay_video.MAX_BYTES:
        problems.append(f"gameplay_video size {size / 1e6:.1f} MB > 30 MB limit")
    if duration < gameplay_video.MIN_SECONDS:
        problems.append(f"gameplay_video duration {duration:.1f}s < {gameplay_video.MIN_SECONDS:.0f}s")
    if duration > gameplay_video.MAX_SECONDS:
        problems.append(f"gameplay_video duration {duration:.1f}s > {gameplay_video.MAX_SECONDS:.0f}s")
    if video is None:
        problems.append("gameplay_video has no video stream")
        return problems, {"size": size, "duration": duration}

    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    if width > gameplay_video.MAX_WIDTH or height > gameplay_video.MAX_HEIGHT:
        problems.append(f"gameplay_video resolution {width}x{height} exceeds {gameplay_video.MAX_WIDTH}x{gameplay_video.MAX_HEIGHT}")
    if height > width:
        problems.append(f"gameplay_video {width}x{height} must be landscape (16:9)")
    if manifest.get("require_silent_preview", True) and audio:
        problems.append("gameplay_video must have 0 audio streams for Roblox Home preview (09-gameplay-video.md)")

    try:
        ufps = gameplay_video.measure_unique_fps(video_path, duration)
    except SystemExit as exc:
        problems.append(f"gameplay_video unique FPS check failed: {exc}")
        return problems, {"size": size, "duration": duration, "width": width, "height": height}

    min_ufps = max(gameplay_video.MIN_UNIQUE_FPS, float(manifest.get("min_unique_fps", gameplay_video.MIN_UNIQUE_FPS)))
    if float(ufps["unique_fps"]) < min_ufps:
        problems.append(
            f"gameplay_video unique FPS {ufps['unique_fps']:.2f} < {min_ufps:.1f} minimum"
        )
    summary = {
        "path": str(video_path),
        "size_mb": round(size / 1e6, 2),
        "duration_s": round(duration, 2),
        "width": width,
        "height": height,
        "audio_streams": len(audio),
        "unique_fps": ufps["unique_fps"],
        "unique_frames": ufps["unique_frames"],
    }
    return problems, summary


def audit_launch_package(
    game_root: Path,
    *,
    manifest_path: Path | None = None,
    poster_registry_path: Path = poster_dedupe_check.DEFAULT_REGISTRY_PATH,
) -> dict[str, Any]:
    """Run all 8 deterministic launch-package & 2+2+2 checks for one game."""
    root = Path(game_root).expanduser().resolve()
    if not root.is_dir():
        return {"ok": False, "game_root": str(root), "errors": [f"missing game root: {root}"], "checks": {}}

    mpath = resolve_manifest_path(root, manifest_path)
    if mpath is None or not mpath.is_file():
        return {
            "ok": False,
            "game_root": str(root),
            "errors": [f"missing launch package manifest (expected one of {', '.join(MANIFEST_CANDIDATES)})"],
            "checks": {},
        }
    try:
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "game_root": str(root), "errors": [f"invalid {mpath.name}: {exc}"], "checks": {}}
    if not isinstance(manifest, dict):
        return {"ok": False, "game_root": str(root), "errors": [f"{mpath.name} must hold a JSON object"], "checks": {}}

    errors: list[str] = []
    checks: dict[str, Any] = {}
    game_slug = str(manifest.get("game") or root.name)

    # 1. listing.json + icon 512x512 + iconTest + homeThumbnails
    listing_rel = manifest.get("listing", "listing.json")
    listing_probs: list[str] = []
    listing_data: dict[str, Any] = {}
    icon_path: Path | None = None
    icon_test_files: list[Path] = []
    home_thumb_files: list[Path] = []
    try:
        listing_path = _resolve_in_root(root, listing_rel)
        if not listing_path.is_file():
            listing_probs.append(f"missing listing file: {listing_rel}")
        else:
            listing_data = roblox_listing.load(listing_path)
            if not listing_data.get("icon"):
                listing_probs.append("listing.json missing 'icon'")
            else:
                candidate_icon = _resolve_in_root(root, listing_path.parent / listing_data["icon"])
                icon_path = candidate_icon
                dims = _check_image_dimensions(icon_path)
                if dims != ICON_SIZE:
                    listing_probs.append(f"icon {listing_data['icon']} is {dims}, expected 512x512")

            if not listing_data.get("iconTest"):
                listing_probs.append("listing.json missing 'iconTest' (>=2 square candidates)")
            else:
                icon_test_files = [
                    _resolve_in_root(root, p)
                    for p in roblox_art_test.candidates(listing_path, listing_data, "iconTest")
                ]
            if not listing_data.get("homeThumbnails"):
                listing_probs.append("listing.json missing 'homeThumbnails' (2..5 16:9 candidates under 3 MB)")
            else:
                home_thumb_files = [
                    _resolve_in_root(root, p)
                    for p in roblox_art_test.candidates(listing_path, listing_data, "homeThumbnails")
                ]
    except (SystemExit, ValueError, OSError, json.JSONDecodeError) as exc:
        listing_probs.append(str(exc))

    checks["listing_and_icon"] = {"ok": not listing_probs, "problems": listing_probs}
    errors.extend(listing_probs)

    # 2. 6 x 2+2+2 ad/thumbnail graphics
    g_probs: list[str] = []
    graphics = manifest.get("graphics_2_2_2") or manifest.get("ad_graphics") or []
    counts = {cat: 0 for cat in CATEGORIES_222}
    graphic_paths: list[Path] = []
    poster_items: list[dict[str, Any]] = []
    if not isinstance(graphics, list) or len(graphics) != 6:
        g_probs.append(f"expected exactly 6 2+2+2 graphics, found {len(graphics) if isinstance(graphics, list) else type(graphics).__name__}")
    else:
        for idx, item in enumerate(graphics):
            if not isinstance(item, dict):
                g_probs.append(f"graphics[{idx}] must be an object")
                continue
            cat = str(item.get("category", "")).strip()
            if cat not in counts:
                g_probs.append(f"graphics[{idx}] invalid category {cat!r} (expected one of {CATEGORIES_222})")
                continue
            counts[cat] += 1
            rel_file = item.get("file")
            if not rel_file:
                g_probs.append(f"graphics[{idx}] missing file")
                continue
            try:
                gpath = _resolve_in_root(root, rel_file)
            except ValueError as exc:
                g_probs.append(str(exc))
                continue
            if not gpath.is_file():
                g_probs.append(f"graphics[{idx}] missing file: {rel_file}")
                continue
            dims = _check_image_dimensions(gpath)
            if dims != THUMB_SIZE:
                g_probs.append(f"graphics[{idx}] ({rel_file}) is {dims}, expected 1920x1080")
            graphic_paths.append(gpath)

            if cat == "poster":
                pinfo = item.get("poster")
                if not isinstance(pinfo, dict):
                    g_probs.append(f"graphics[{idx}] category 'poster' missing poster reference metadata")
                else:
                    pfile_raw = pinfo.get("poster_file", "")
                    try:
                        pfile = _resolve_in_root(root, pfile_raw) if pfile_raw else Path("")
                    except ValueError as exc:
                        g_probs.append(f"graphics[{idx}] poster_file: {exc}")
                        continue
                    poster_items.append({
                        "game": game_slug,
                        "thumbnail": str(rel_file),
                        "poster_name": str(pinfo.get("poster_name", "")).strip(),
                        "search_query": str(pinfo.get("search_query", "")).strip(),
                        "pin_url": str(pinfo.get("pin_url", "")).strip(),
                        "poster_file": str(pfile),
                    })
            elif cat == "reference_style":
                if not str(item.get("reference_game", "")).strip() and not str(item.get("reference_file", "")).strip():
                    g_probs.append(f"graphics[{idx}] category 'reference_style' must name reference_game or reference_file")
            elif cat == "fresh_concept":
                if not str(item.get("concept", "")).strip():
                    g_probs.append(f"graphics[{idx}] category 'fresh_concept' must describe concept")
        if counts != {cat: 2 for cat in CATEGORIES_222}:
            g_probs.append(f"2+2+2 category counts must be 2/2/2, got {counts}")

    checks["graphics_2_2_2"] = {"ok": not g_probs, "counts": counts, "problems": g_probs}
    errors.extend(g_probs)

    # 3. 150px legibility check
    leg_probs: list[str] = []
    leg_results: list[dict[str, Any]] = []
    for is_icon, path_list in ((True, ([icon_path] if icon_path else []) + icon_test_files), (False, graphic_paths)):
        for img_path in path_list:
            if not img_path.is_file():
                continue
            res = check_150px_legibility(img_path, is_icon=is_icon)
            leg_results.append(res)
            if not res["ok"]:
                leg_probs.append(f"150px legibility failed for {img_path.name}: {res['reason']}")
    checks["legibility_150px"] = {"ok": not leg_probs, "checked": len(leg_results), "problems": leg_probs}
    errors.extend(leg_probs)

    # 4. poster_dedupe_check compliance
    dedupe_probs: list[str] = []
    if poster_items:
        reg = poster_dedupe_check.load_registry(poster_registry_path)
        rep = poster_dedupe_check.check_posters(poster_items, registry_path=poster_registry_path)
        for v in rep["violations"]:
            reason = v.get("reason", "")
            idx = int(v.get("index", 0))
            cand = poster_items[idx]
            resolved = rep["items"][idx]
            if reason in ("reused_pin_id_global", "reused_poster_sha256_global", "reused_poster_name_global"):
                if _poster_already_recorded_for_this_asset(
                    reg,
                    game=cand["game"],
                    thumbnail=cand["thumbnail"],
                    pin_id=resolved["pin_id"],
                    sha256=resolved["sha256"],
                    poster_name=cand["poster_name"],
                ):
                    continue
            dedupe_probs.append(f"poster[{idx}] {reason}: {json.dumps(v, sort_keys=True)}")
    checks["poster_dedupe"] = {"ok": not dedupe_probs, "checked": len(poster_items), "problems": dedupe_probs}
    errors.extend(dedupe_probs)

    # 5. Content-safety receipts across every store image
    safety_probs: list[str] = []
    explicit_receipts = manifest.get("content_safety_receipts") or {}
    if not isinstance(explicit_receipts, dict):
        safety_probs.append("content_safety_receipts must be an object")
        explicit_receipts = {}
    all_images: list[Path] = []
    seen_img: set[Path] = set()
    for p in ([icon_path] if icon_path else []) + icon_test_files + home_thumb_files + graphic_paths:
        rp = p.resolve()
        if rp not in seen_img:
            seen_img.add(rp)
            all_images.append(rp)
    for img_path in all_images:
        err = _check_content_safety_receipt(root, img_path, explicit_receipts)
        if err:
            safety_probs.append(err)
    checks["content_safety"] = {"ok": not safety_probs, "checked": len(all_images), "problems": safety_probs}
    errors.extend(safety_probs)

    # 6. Numeric claim truth check
    claim_probs = _check_numeric_claims(root, manifest, listing_data)
    checks["numeric_claims"] = {"ok": not claim_probs, "problems": claim_probs}
    errors.extend(claim_probs)

    # 7. Gameplay video check (>= 18 unique FPS, <= 30 MB, silent Home preview)
    vid_probs, vid_summary = _check_gameplay_video(root, manifest)
    checks["gameplay_video"] = {"ok": not vid_probs, "summary": vid_summary, "problems": vid_probs}
    errors.extend(vid_probs)

    return {
        "ok": not errors,
        "game": game_slug,
        "game_root": str(root),
        "manifest": str(mpath),
        "error_count": len(errors),
        "errors": errors,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("audit", help="validate a game's launch package end-to-end")
    p.add_argument("--game-root", type=Path, required=True)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--poster-registry", type=Path, default=poster_dedupe_check.DEFAULT_REGISTRY_PATH)
    p.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    report = audit_launch_package(
        args.game_root,
        manifest_path=args.manifest,
        poster_registry_path=args.poster_registry,
    )
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "PASS" if report["ok"] else "FAIL"
        print(f"launch_package_gate: {status} ({report.get('game', '?')}, {len(report['errors'])} error(s))")
        for err in report["errors"]:
            print(f"  - {err}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
