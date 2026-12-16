#!/usr/bin/env python3
"""Comparable quality-bar gate: put your work beside the niche reference bar before calling it done.

    bar_check.py REFERENCE OURS -o bar_compare_sheet.png [--grade [MODEL]] [--json-out bar_report.json]

REFERENCE and OURS are each an image, a video/GIF, or a folder of PNG/JPG frames.
Outputs a high-res side-by-side comparison sheet (`bar_compare_sheet.png` or `-o` path)
and a structured `bar_report.json` scoring 6 parity dimensions:
  1. Look / SSIM / palette parity
  2. Optical-flow / motion-curve / snap / stutter parity
  3. UI layout / clutter / mobile readability parity
  4. Map sightline / depth parity
  5. Cold strong-model structured JSON rubric (0-10 per dimension; default-FAIL if any < 8.0 or any gap)
  6. Strict exit 1 on any failure
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from scipy import ndimage

try:
    import cv2  # Apache-2.0 (opencv-python-headless), optional accelerated Farneback flow
except ImportError:  # pragma: no cover - CI minimal venv uses scipy dense Lucas-Kanade fallback
    cv2 = None

FPS = 20
MOVING = {".mp4", ".mov", ".webm", ".mkv", ".gif"}
JUDGE = os.environ.get("OPENRO_BAR_JUDGE", "google-ai-plan/gemini-4-hydrogen")
MIN_PASS_SCORE = 8.0
MIN_METRIC_SCORE = 6.5

JUDGE_AGENT = {
    "$schema": "https://opencode.ai/config.json",
    "agent": {
        "bar-judge": {
            "mode": "primary",
            "description": "Cold adversarial visual parity judge. Outputs strict JSON only.",
            "prompt": "You answer with exactly one valid JSON object and nothing else. You have no tools.",
            "permission": {"*": "deny"},
        }
    },
}

RUBRIC_PROMPT = (
    "You are a cold, adversarial Roblox player-experience and visual bar reviewer. "
    "You did NOT build this game. Look ONLY at the attached comparison sheet: TOP row is REFERENCE (the niche bar), "
    "BOTTOM row is OURS (candidate build), plus any motion graphs and telemetry below. "
    "Be harsh: if a real Roblox player would notice ANY drop in polish, clarity, feel, visual richness, HUD readability, "
    "or world depth, list it and score below 8.0. Do NOT praise. "
    "For `map_sightline_depth`, enforce the Map Composition & Breathing-Room Standard: 40-60% calm readable negative space "
    "(open floor/sky, never prop-stuffed tunnels), wide unobstructed Spawn-to-Goal center sightlines (>= 36 stud clear run lane "
    "/ >= 42 stud open hub center), outer-edge landmark placement (>= 18 studs between hub buildings), and at most single high "
    "entrance arches (Y >= 24) instead of repeated mid-lane overhead arch/chain clutter. Score below 8.0 if the center lane or spawn feels crowded. "
    "Reply with ONLY one valid JSON object matching this exact schema:\n"
    '{"scores": {"look_palette": <0-10 float>, "motion_feel": <0-10 float>, '
    '"ui_layout_readability": <0-10 float>, "map_sightline_depth": <0-10 float>, '
    '"overall_bar_parity": <0-10 float>}, '
    '"player_noticeable_gaps": ["concrete gap 1", ...], '
    '"verdict": "PASS" or "FAIL"}\n'
    "Rule: verdict MUST be FAIL if ANY score is < 8.0 or if player_noticeable_gaps is non-empty."
)

RUBRIC_PROMPT_UNIQUE_THEME = (
    "You are a cold, adversarial Roblox player-experience and visual bar reviewer. "
    "You did NOT build this game. Look ONLY at the attached comparison sheet: TOP row is REFERENCE (the niche bar), "
    "BOTTOM row is OURS (candidate build), plus any motion graphs and telemetry below. "
    "UNIQUE THEME & PALETTE MODE (ignore_palette=true): OURS intentionally has its own world theme and color palette — "
    "NEVER deduct points or list a gap because OURS uses different colors than REFERENCE! "
    "Grade `look_palette` strictly on craft polish, lighting contrast, model/map detail density, animation punch, and unique visual appeal. "
    "For `map_sightline_depth`, enforce the Map Composition & Breathing-Room Standard: 40-60% calm readable negative space "
    "(open floor/sky, never prop-stuffed tunnels), wide unobstructed Spawn-to-Goal center sightlines (>= 36 stud clear run lane "
    "/ >= 42 stud open hub center), outer-edge landmark placement (>= 18 studs between hub buildings), and at most single high "
    "entrance arches (Y >= 24) instead of repeated mid-lane overhead arch/chain clutter. "
    "Grade `motion_feel`, `ui_layout_readability`, `map_sightline_depth`, and `overall_bar_parity` harshly at full player bar (fail below 8.0 if UI clips, map feels crowded/tunnels, or animation feels flat). "
    "Reply with ONLY one valid JSON object matching this exact schema:\n"
    '{"scores": {"look_palette": <0-10 float>, "motion_feel": <0-10 float>, '
    '"ui_layout_readability": <0-10 float>, "map_sightline_depth": <0-10 float>, '
    '"overall_bar_parity": <0-10 float>}, '
    '"player_noticeable_gaps": ["concrete gap 1", ...], '
    '"verdict": "PASS" or "FAIL"}\n'
    "Rule: verdict MUST be FAIL if ANY score is < 8.0 or if player_noticeable_gaps is non-empty."
)

DIMENSION_ALIASES = {
    "look": "look_ssim_palette",
    "palette": "look_ssim_palette",
    "look_ssim_palette": "look_ssim_palette",
    "motion": "motion_optical_flow",
    "flow": "motion_optical_flow",
    "motion_optical_flow": "motion_optical_flow",
    "ui": "ui_layout_readability",
    "ui_layout_readability": "ui_layout_readability",
    "map": "map_sightline_depth",
    "sightline": "map_sightline_depth",
    "map_sightline_depth": "map_sightline_depth",
    "judge": "cold_judge_rubric",
    "cold_judge_rubric": "cold_judge_rubric",
}
ALL_CORE_DIMENSIONS = ("look_ssim_palette", "motion_optical_flow", "ui_layout_readability", "map_sightline_depth")


def parse_active_dimensions(raw: str | list[str] | None, *, skip_palette: bool = False) -> set[str]:
    """Resolve dynamic dimension selection from CLI `--dimensions` or `bar_contract.json`."""
    if raw is None:
        active = set(ALL_CORE_DIMENSIONS) | {"cold_judge_rubric"}
    else:
        tokens = raw.split(",") if isinstance(raw, str) else list(raw)
        active = set()
        for tok in tokens:
            key = DIMENSION_ALIASES.get(str(tok).strip().lower())
            if not key:
                raise ValueError(f"Unknown bar_check dimension {tok!r}; valid: {sorted(set(DIMENSION_ALIASES))}")
            active.add(key)
    if skip_palette:
        active.discard("look_ssim_palette")
    return active


def frames(path: Path) -> list[Image.Image]:
    """Load an image, a directory of sorted frames, or decode a video/GIF via ffmpeg."""
    if path.is_dir():
        files = sorted(p for p in path.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
        return [Image.open(p).convert("RGB") for p in files]
    if path.suffix.lower() not in MOVING:
        return [Image.open(path).convert("RGB")]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={FPS},scale=640:-2", f"{tmp}/%05d.png"],
            check=True,
            timeout=300,
        )
        return [Image.open(p).convert("RGB") for p in sorted(Path(tmp).glob("*.png"))]


def _sample(shots: list[Image.Image], max_count: int = 8) -> list[Image.Image]:
    if len(shots) <= max_count:
        return shots
    return [shots[round(i * (len(shots) - 1) / (max_count - 1))] for i in range(max_count)]


def _ssim_pair(img_a: Image.Image, img_b: Image.Image, size: tuple[int, int] = (240, 135)) -> float:
    """Compute Wang et al. (2004) Structural Similarity Index (SSIM) on luminance."""
    a = np.asarray(img_a.convert("L").resize(size, Image.Resampling.BILINEAR), dtype=np.float64) / 255.0
    b = np.asarray(img_b.convert("L").resize(size, Image.Resampling.BILINEAR), dtype=np.float64) / 255.0
    c1, c2 = 0.01**2, 0.03**2
    mu_a = ndimage.gaussian_filter(a, sigma=1.5)
    mu_b = ndimage.gaussian_filter(b, sigma=1.5)
    sig_a = ndimage.gaussian_filter(a * a, sigma=1.5) - mu_a * mu_a
    sig_b = ndimage.gaussian_filter(b * b, sigma=1.5) - mu_b * mu_b
    sig_ab = ndimage.gaussian_filter(a * b, sigma=1.5) - mu_a * mu_b
    num = (2.0 * mu_a * mu_b + c1) * (2.0 * sig_ab + c2)
    den = (mu_a * mu_a + mu_b * mu_b + c1) * (sig_a + sig_b + c2)
    return float(np.clip(np.mean(num / np.maximum(den, 1e-12)), -1.0, 1.0))


def _palette_similarity(shots_a: list[Image.Image], shots_b: list[Image.Image]) -> float:
    """Cosine similarity of normalized 2D Hue-Saturation histograms across sampled shots."""
    def hist(shots: list[Image.Image]) -> np.ndarray:
        acc = np.zeros((16, 8), dtype=np.float64)
        for shot in _sample(shots, 8):
            hsv = np.asarray(shot.convert("HSV").resize((160, 90), Image.Resampling.BILINEAR))
            h_bins = np.clip(hsv[..., 0] // 16, 0, 15)
            s_bins = np.clip(hsv[..., 1] // 32, 0, 7)
            np.add.at(acc, (h_bins.ravel(), s_bins.ravel()), 1.0)
        flat = acc.ravel()
        norm = np.linalg.norm(flat)
        return flat / norm if norm > 1e-12 else flat

    ha, hb = hist(shots_a), hist(shots_b)
    return float(np.clip(np.dot(ha, hb), 0.0, 1.0))


def look(shots: list[Image.Image]) -> dict[str, float]:
    """Average saturation, brightness and edge detail, each 0..1."""
    rows = []
    for shot in _sample(shots, 8):
        small = ImageOps.contain(shot, (480, 480))
        hsv = np.asarray(small.convert("HSV"), float) / 255
        grey = np.asarray(small.convert("L"), float) / 255
        edges = (np.abs(np.diff(grey, axis=0))[:, :-1] + np.abs(np.diff(grey, axis=1))[:-1, :] > 0.08).mean()
        rows.append((hsv[..., 1].mean(), hsv[..., 2].mean(), edges))
    sat, val, detail = np.mean(rows, axis=0)
    return {"saturation": round(float(sat), 3), "brightness": round(float(val), 3), "detail": round(float(detail), 3)}


def motion(shots: list[Image.Image]) -> np.ndarray:
    """Frame-to-frame RGB pixel-delta motion curve (catches iso-luminant color motion too)."""
    small = [np.asarray(s.resize((160, 90)), float) / 255 for s in shots]
    return np.array([np.abs(b - a).mean() for a, b in zip(small, small[1:])])


def optical_flow_curve(shots: list[Image.Image]) -> tuple[np.ndarray, str]:
    """Compute per-step dense optical flow magnitude curve (Farneback via cv2 or Lucas-Kanade fallback)."""
    grays = [np.asarray(s.convert("L").resize((160, 90), Image.Resampling.BILINEAR), dtype=np.float32) for s in shots]
    if cv2 is not None:
        mags = []
        for a, b in zip(grays, grays[1:]):
            flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
            mag = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
            mags.append(float(np.mean(mag)))
        return np.array(mags, dtype=np.float64), "opencv-farneback"

    # Pure scipy/numpy dense Lucas-Kanade fallback when cv2 is absent
    mags = []
    for a, b in zip(grays, grays[1:]):
        a_n, b_n = a / 255.0, b / 255.0
        ix = ndimage.sobel(a_n, axis=1) / 8.0
        iy = ndimage.sobel(a_n, axis=0) / 8.0
        it = b_n - a_n
        ixx = ndimage.gaussian_filter(ix * ix, sigma=2.5)
        iyy = ndimage.gaussian_filter(iy * iy, sigma=2.5)
        ixy = ndimage.gaussian_filter(ix * iy, sigma=2.5)
        ixt = ndimage.gaussian_filter(ix * it, sigma=2.5)
        iyt = ndimage.gaussian_filter(iy * it, sigma=2.5)
        det = ixx * iyy - ixy * ixy + 1e-4
        u = (-iyy * ixt + ixy * iyt) / det
        v = (ixy * ixt - ixx * iyt) / det
        mag = np.clip(np.sqrt(u * u + v * v), 0.0, 12.0)
        mags.append(float(np.mean(mag)))
    return np.array(mags, dtype=np.float64), "scipy-lucas-kanade"


def timing(curve: np.ndarray) -> dict[str, Any]:
    """Summarize duration, active span, peak timing, snap, and stutter from a motion curve."""
    peak = float(curve.max()) if len(curve) else 0.0
    if peak < 0.002:
        return {"seconds": round((len(curve) + 1) / FPS, 2), "moving": False}
    live = np.flatnonzero(curve > peak * 0.1)
    span = curve[live[0] : live[-1] + 1]
    return {
        "seconds": round((len(curve) + 1) / FPS, 2),
        "moving": True,
        "action_seconds": round(len(span) / FPS, 2),
        "peak_at": round(float(span.argmax()) / max(1, len(span) - 1), 2),
        "snap": round(peak / float(span.mean()), 2),
        "stutter": round(float((span < peak * 0.03).mean()), 2),
    }


def _curve_similarity(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) == 0 or len(b) == 0:
        return 0.0
    n = 32
    xa = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(a)), a)
    xb = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(b)), b)
    na, nb = np.linalg.norm(xa), np.linalg.norm(xb)
    if na < 1e-9 and nb < 1e-9:
        return 1.0
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(np.clip(np.dot(xa, xb) / (na * nb), 0.0, 1.0))


def _edge_map(grey: np.ndarray, thresh: float = 0.08) -> np.ndarray:
    gx = np.abs(np.diff(grey, axis=1, prepend=grey[:, :1]))
    gy = np.abs(np.diff(grey, axis=0, prepend=grey[:1, :]))
    return (gx + gy) > thresh


def ui_metrics(shots: list[Image.Image]) -> dict[str, float]:
    """Measure center viewport openness, HUD rail edge/color activity, contrast, and border clipping."""
    center_open, rail_busy, contrasts, border_clips = [], [], [], []
    for shot in _sample(shots, 6):
        small = shot.resize((320, 180), Image.Resampling.BILINEAR)
        grey = np.asarray(small.convert("L"), dtype=np.float64) / 255.0
        sat = np.asarray(small.convert("HSV"), dtype=np.float64)[..., 1] / 255.0
        edges = _edge_map(grey, 0.10)
        h, w = grey.shape
        cy0, cy1, cx0, cx1 = int(h * 0.25), int(h * 0.75), int(w * 0.25), int(w * 0.75)
        center_edges = edges[cy0:cy1, cx0:cx1].mean()
        center_open.append(float(np.clip(1.0 - center_edges * 2.2, 0.0, 1.0)))
        edge_mask = np.ones((h, w), dtype=bool)
        edge_mask[int(h * 0.16) : int(h * 0.82), int(w * 0.14) : int(w * 0.86)] = False
        rail_density = float((edges[edge_mask] | (sat[edge_mask] > 0.55)).mean())
        rail_busy.append(rail_density)
        contrasts.append(float(np.percentile(grey[edge_mask], 92) - np.percentile(grey[edge_mask], 8)))
        clip_band = np.zeros((h, w), dtype=bool)
        clip_band[:, :3] = True
        clip_band[:, -3:] = True
        clip_band[-3:, :] = True
        border_clips.append(float(edges[clip_band].mean()))
    return {
        "center_open_ratio": round(float(np.mean(center_open)), 3),
        "hud_rail_density": round(float(np.mean(rail_busy)), 3),
        "ui_contrast_span": round(float(np.mean(contrasts)), 3),
        "border_clip_density": round(float(np.mean(border_clips)), 3),
    }


def viewport_fx_clip_metrics(shots: list[Image.Image]) -> dict[str, float]:
    """Detect saturated high-contrast FX/aura streaks clipped abruptly at outer 3px viewport borders."""
    max_border_fx = 0.0
    for shot in _sample(shots, 8):
        small = shot.resize((320, 180), Image.Resampling.BILINEAR)
        hsv = np.asarray(small.convert("HSV"), dtype=np.float64) / 255.0
        sat, val = hsv[..., 1], hsv[..., 2]
        fx_glow = (sat > 0.72) & (val > 0.68)
        for sl in (fx_glow[:, :3], fx_glow[:, -3:], fx_glow[:3, :], fx_glow[-3:, :]):
            frac = float(sl.mean())
            if frac > max_border_fx:
                max_border_fx = frac
    return {"max_border_fx_ratio": round(max_border_fx, 3)}


def sightline_metrics(shots: list[Image.Image]) -> dict[str, float]:
    """Measure vertical depth bands (sky/horizon, focal middle, foreground ground), void flatness, and calm negative space."""
    void_ratios, depth_spreads, sky_sats, calm_ratios = [], [], [], []
    for shot in _sample(shots, 6):
        small = shot.resize((320, 180), Image.Resampling.BILINEAR)
        grey = np.asarray(small.convert("L"), dtype=np.float64) / 255.0
        hsv = np.asarray(small.convert("HSV"), dtype=np.float64) / 255.0
        edges = _edge_map(grey, 0.06)
        h = grey.shape[0]
        top = grey[: h // 3]
        mid = grey[h // 3 : 2 * h // 3]
        bot = grey[2 * h // 3 :]
        mid_flat = (1.0 - edges[h // 3 : 2 * h // 3].astype(float)) * (hsv[h // 3 : 2 * h // 3, :, 1] < 0.12)
        void_ratios.append(float(mid_flat.mean()))
        depth_spreads.append(float(max(abs(bot.mean() - mid.mean()), abs(top.mean() - mid.mean()), np.std(mid))))
        sky_sats.append(float(hsv[: h // 3, :, 1].mean()))
        calm_ratios.append(float(1.0 - edges.mean()))
    return {
        "horizon_void_ratio": round(float(np.mean(void_ratios)), 3),
        "depth_luminance_spread": round(float(np.mean(depth_spreads)), 3),
        "upper_band_saturation": round(float(np.mean(sky_sats)), 3),
        "calm_negative_space_ratio": round(float(np.mean(calm_ratios)), 3),
    }


def gaps(
    ref: dict[str, Any],
    ours: dict[str, Any],
    *,
    skip_palette: bool = False,
    active_dims: set[str] | None = None,
) -> list[str]:
    """List concrete measurable look and timing gaps between reference and ours."""
    out = []
    ratio = lambda k: (ours[k] + 0.01) / (ref[k] + 0.01)
    if not skip_palette and (active_dims is None or "look_ssim_palette" in active_dims):
        for key in ("saturation", "brightness"):
            if abs(ours[key] - ref[key]) > 0.15:
                out.append(f"{key}: reference {ref[key]}, ours {ours[key]}")
    if active_dims is None or "look_ssim_palette" in active_dims or "map_sightline_depth" in active_dims:
        if not 0.6 <= ratio("detail") <= 1.7:
            out.append(f"detail: reference {ref['detail']}, ours {ours['detail']}")
    if active_dims is not None and "motion_optical_flow" not in active_dims:
        return out
    if "moving" not in ref:
        return out
    if not ours["moving"]:
        return out + (["ours does not move"] if ref["moving"] else [])
    if not ref["moving"]:
        return out
    if not 0.75 <= ratio("action_seconds") <= 1.33:
        out.append(f"length of the action: reference {ref['action_seconds']}s, ours {ours['action_seconds']}s")
    if abs(ours["peak_at"] - ref["peak_at"]) > 0.2:
        out.append(f"timing of the hit (0 start, 1 end): reference {ref['peak_at']}, ours {ours['peak_at']}")
    if not 0.65 <= ratio("snap") <= 1.55:
        out.append(f"snap: reference {ref['snap']}, ours {ours['snap']}")
    if ours["stutter"] > ref["stutter"] + 0.1:
        out.append(f"stutter: {ours['stutter']:.0%} of the action is frozen, reference {ref['stutter']:.0%}")
    return out


def compute_dimensions(
    ref: list[Image.Image],
    ours: list[Image.Image],
    ref_metrics: dict[str, Any],
    ours_metrics: dict[str, Any],
    ref_flow: np.ndarray | None,
    ours_flow: np.ndarray | None,
    ref_curve: np.ndarray | None,
    ours_curve: np.ndarray | None,
    flow_backend: str | None,
    *,
    skip_palette: bool = False,
    active_dims: set[str] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Compute Dimensions 1-4 metrics, 0-10 scores, and extra parity gaps (honoring dynamic dimension toggles)."""
    extra_gaps: list[str] = []
    enabled = active_dims if active_dims is not None else (set(ALL_CORE_DIMENSIONS) - ({"look_ssim_palette"} if skip_palette else set()))

    # 1. Look / SSIM / palette parity (optional when game has its own unique palette/theme)
    if "look_ssim_palette" in enabled and not skip_palette:
        ref_s, ours_s = _sample(ref, 8), _sample(ours, 8)
        n_pairs = min(len(ref_s), len(ours_s))
        ssim_vals = [
            _ssim_pair(ref_s[round(i * (len(ref_s) - 1) / max(1, n_pairs - 1))],
                       ours_s[round(i * (len(ours_s) - 1) / max(1, n_pairs - 1))])
            for i in range(n_pairs)
        ]
        mean_ssim = float(np.mean(ssim_vals))
        pal_sim = _palette_similarity(ref, ours)
        sat_pen = min(1.0, abs(ours_metrics["saturation"] - ref_metrics["saturation"]) / 0.35)
        bri_pen = min(1.0, abs(ours_metrics["brightness"] - ref_metrics["brightness"]) / 0.35)
        det_ratio = (ours_metrics["detail"] + 0.01) / (ref_metrics["detail"] + 0.01)
        det_pen = min(1.0, abs(np.log2(max(det_ratio, 0.05))) / 1.5)
        look_score = round(
            float(np.clip(10.0 * (0.35 * max(0.0, mean_ssim) + 0.35 * pal_sim + 0.30 * (1.0 - (sat_pen + bri_pen + det_pen) / 3.0)), 0.0, 10.0)),
            2,
        )
        if pal_sim < 0.55 and abs(ours_metrics["saturation"] - ref_metrics["saturation"]) > 0.10:
            extra_gaps.append(f"palette mismatch: cosine similarity {pal_sim:.2f} (< 0.55)")
        dim1: dict[str, Any] = {
            "applicable": True,
            "ssim": round(mean_ssim, 3),
            "palette_cosine_sim": round(pal_sim, 3),
            "score": look_score,
            "passed": look_score >= MIN_METRIC_SCORE and not any(
                k in g for g in gaps(ref_metrics, ours_metrics, skip_palette=skip_palette, active_dims=enabled) + extra_gaps
                for k in ("saturation", "brightness", "detail", "palette")
            ),
        }
    else:
        dim1 = {
            "applicable": False,
            "skipped_reason": "ignore_palette" if skip_palette else "excluded_by_dimensions",
            "score": None,
            "passed": True,
        }

    # 2. Optical-flow / motion-curve / snap / stutter parity
    if "motion_optical_flow" in enabled and ref_flow is not None and ours_flow is not None and ref_curve is not None and ours_curve is not None:
        flow_corr = _curve_similarity(ref_flow, ours_flow)
        delta_corr = _curve_similarity(ref_curve, ours_curve)
        ref_mean_flow = float(np.mean(ref_flow)) if len(ref_flow) else 0.0
        ours_mean_flow = float(np.mean(ours_flow)) if len(ours_flow) else 0.0
        flow_ratio = (ours_mean_flow + 0.01) / (ref_mean_flow + 0.01)
        flow_mag_parity = max(0.0, 1.0 - abs(np.log2(max(flow_ratio, 0.05))) / 2.0)
        stutter_pen = max(0.0, ours_metrics.get("stutter", 0.0) - ref_metrics.get("stutter", 0.0))
        if not ours_metrics.get("moving", False) and ref_metrics.get("moving", False):
            motion_score = 0.0
        else:
            raw_m = 10.0 * (0.40 * flow_corr + 0.30 * delta_corr + 0.30 * flow_mag_parity) - 10.0 * stutter_pen
            motion_score = round(float(np.clip(raw_m, 0.0, 10.0)), 2)
        if ours_metrics.get("moving") and ref_metrics.get("moving") and flow_corr < 0.45:
            extra_gaps.append(f"optical flow trajectory diverges: correlation {flow_corr:.2f} (< 0.45)")
        dim2 = {
            "applicable": True,
            "backend": flow_backend,
            "flow_curve_correlation": round(flow_corr, 3),
            "delta_curve_correlation": round(delta_corr, 3),
            "ref_mean_flow": round(ref_mean_flow, 3),
            "ours_mean_flow": round(ours_mean_flow, 3),
            "score": motion_score,
            "passed": motion_score >= MIN_METRIC_SCORE and not any(
                k in g for g in gaps(ref_metrics, ours_metrics, skip_palette=skip_palette, active_dims=enabled) + extra_gaps
                for k in ("move", "action", "timing", "snap", "stutter", "optical flow")
            ),
        }
    else:
        dim2 = {"applicable": False, "score": None, "passed": True}

    # 3. UI layout / clutter / mobile readability parity
    if "ui_layout_readability" in enabled:
        ref_ui, ours_ui = ui_metrics(ref), ui_metrics(ours)
        open_diff = abs(ours_ui["center_open_ratio"] - ref_ui["center_open_ratio"])
        rail_ratio = (ours_ui["hud_rail_density"] + 0.02) / (ref_ui["hud_rail_density"] + 0.02)
        clip_excess = max(0.0, ours_ui["border_clip_density"] - ref_ui["border_clip_density"] - 0.08)
        ui_score = round(
            float(
                np.clip(
                    10.0 * (1.0 - min(1.0, open_diff * 2.2) * 0.4 - min(1.0, abs(np.log2(max(rail_ratio, 0.1))) / 2.2) * 0.35 - min(1.0, clip_excess * 4.0) * 0.25),
                    0.0,
                    10.0,
                )
            ),
            2,
        )
        if ours_ui["border_clip_density"] > max(0.35, ref_ui["border_clip_density"] + 0.20):
            extra_gaps.append(f"HUD border clipping risk: edge density {ours_ui['border_clip_density']} vs ref {ref_ui['border_clip_density']}")
        if ours_ui["center_open_ratio"] + 0.22 < ref_ui["center_open_ratio"]:
            extra_gaps.append(f"center viewport cluttered: open {ours_ui['center_open_ratio']} vs ref {ref_ui['center_open_ratio']}")
        ref_fx_clip = viewport_fx_clip_metrics(ref)["max_border_fx_ratio"]
        ours_fx_clip = viewport_fx_clip_metrics(ours)["max_border_fx_ratio"]
        if ours_fx_clip > max(0.28, ref_fx_clip + 0.20):
            extra_gaps.append(f"viewport-edge FX clipping: border glow ratio {ours_fx_clip} vs ref {ref_fx_clip}")
        dim3: dict[str, Any] = {
            "applicable": True,
            "reference": ref_ui,
            "ours": ours_ui,
            "viewport_fx_clip": {"reference": ref_fx_clip, "ours": ours_fx_clip},
            "score": ui_score,
            "passed": ui_score >= MIN_METRIC_SCORE and not any(
                "HUD" in g or "cluttered" in g or "viewport-edge FX" in g for g in extra_gaps
            ),
        }
    else:
        dim3 = {"applicable": False, "skipped_reason": "excluded_by_dimensions", "score": None, "passed": True}

    # 4. Map sightline / depth parity
    if "map_sightline_depth" in enabled:
        ref_map, ours_map = sightline_metrics(ref), sightline_metrics(ours)
        void_excess = max(0.0, ours_map["horizon_void_ratio"] - ref_map["horizon_void_ratio"] - 0.12)
        depth_diff = abs(ours_map["depth_luminance_spread"] - ref_map["depth_luminance_spread"])
        sky_diff = abs(ours_map["upper_band_saturation"] - ref_map["upper_band_saturation"])
        map_score = round(
            float(np.clip(10.0 * (1.0 - min(1.0, void_excess * 3.0) * 0.45 - min(1.0, depth_diff * 2.5) * 0.35 - min(1.0, sky_diff * 1.5) * 0.20), 0.0, 10.0)),
            2,
        )
        if void_excess > 0.20:
            extra_gaps.append(f"flat empty horizon/void: {ours_map['horizon_void_ratio']} vs ref {ref_map['horizon_void_ratio']}")
        dim4: dict[str, Any] = {
            "applicable": True,
            "reference": ref_map,
            "ours": ours_map,
            "score": map_score,
            "passed": map_score >= MIN_METRIC_SCORE and not any("horizon" in g for g in extra_gaps),
        }
    else:
        dim4 = {"applicable": False, "skipped_reason": "excluded_by_dimensions", "score": None, "passed": True}

    dims = {
        "look_ssim_palette": dim1,
        "motion_optical_flow": dim2,
        "ui_layout_readability": dim3,
        "map_sightline_depth": dim4,
    }
    return dims, extra_gaps


def extract_json(text: str) -> dict[str, Any] | None:
    """Extract the first JSON object from model stdout (stripping ANSI codes)."""
    clean = re.sub(r"\x1b\[[0-9;]*m", "", text)
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", clean):
        try:
            obj, _ = decoder.raw_decode(clean[m.start() :])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def _ask_judge(model: str, image: Path, prompt: str, opencode_bin: str) -> dict[str, Any] | None:
    with tempfile.TemporaryDirectory(prefix="bar-judge-") as tmp:
        tmp_path = Path(tmp)
        (tmp_path / "opencode.json").write_text(json.dumps(JUDGE_AGENT))
        img_copy = tmp_path / image.name
        shutil.copy(image, img_copy)
        cmd = [
            opencode_bin, "run", "--standalone", "--archived",
            "--agent", "bar-judge", "-m", model, "-f", img_copy.name, prompt,
        ]
        try:
            done = subprocess.run(cmd, cwd=tmp_path, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        except subprocess.TimeoutExpired:
            return None
        return extract_json(done.stdout)


STILL_RULE = (
    "REFERENCE and OURS are single still pictures: nothing moves, so motion is not scored and is never a gap. "
    "Score `map_sightline_depth` whenever either picture shows a 3D world; set it to null only when neither does "
    "(a flat menu or card screen).\n"
)


def judge_rubric(*, skip_palette: bool, still: bool) -> str:
    rubric = RUBRIC_PROMPT_UNIQUE_THEME if skip_palette else RUBRIC_PROMPT
    if still:  # a judge asked to score motion on two pictures answers 0, so no still could ever pass
        rubric = STILL_RULE + rubric.replace('"motion_feel": <0-10 float>, ', "").replace("Grade `motion_feel`, ", "Grade ")
    return rubric


def run_cold_judge(sheet_path: Path, model: str, min_score: float, *, skip_palette: bool = False,
                   still: bool = False) -> dict[str, Any]:
    """Run an isolated cold vision judge with a can-see probe and strict fail-closed rubric validation."""
    opencode_bin = os.environ.get("BAR_CHECK_OPENCODE", "opencode")
    # 1. Vision probe so a blind/stub model cannot auto-pass
    probe_num = 7394
    with tempfile.TemporaryDirectory(prefix="bar-probe-") as tmp:
        probe_img = Path(tmp) / "probe.png"
        im = Image.new("RGB", (360, 140), (24, 30, 44))
        ImageDraw.Draw(im).text((30, 45), f"BAR {probe_num}", fill="white", font=ImageFont.load_default(size=36))
        im.save(probe_img)
        probe_ans = _ask_judge(model, probe_img, 'Reply ONLY with JSON: {"bar": <number after BAR>}', opencode_bin)
        try:
            saw_probe = int(probe_ans["bar"]) == probe_num
        except (TypeError, KeyError, ValueError):
            saw_probe = False
    if not saw_probe:
        return {
            "status": "failed_probe",
            "model": model,
            "passed": False,
            "min_required_score": min_score,
            "scores": {},
            "player_noticeable_gaps": [f"cold judge {model} failed vision probe"],
            "verdict": "FAIL",
        }

    # 2. Structured rubric judgment on comparison sheet
    ans = _ask_judge(model, sheet_path, judge_rubric(skip_palette=skip_palette, still=still), opencode_bin)
    required_keys = ("look_palette", "motion_feel", "ui_layout_readability", "map_sightline_depth", "overall_bar_parity")
    if still:
        required_keys = tuple(k for k in required_keys if k != "motion_feel")
    if not isinstance(ans, dict) or not isinstance(ans.get("scores"), dict):
        return {
            "status": "malformed_response",
            "model": model,
            "passed": False,
            "min_required_score": min_score,
            "scores": {},
            "player_noticeable_gaps": [f"cold judge {model} returned invalid JSON"],
            "verdict": "FAIL",
        }
    scores: dict[str, float] = {}
    for k in required_keys:
        if still and k == "map_sightline_depth" and k in ans["scores"] and ans["scores"][k] is None:
            continue  # no 3D world in either picture
        try:
            scores[k] = round(float(ans["scores"][k]), 2)
        except (KeyError, TypeError, ValueError):
            return {
                "status": "missing_score",
                "model": model,
                "passed": False,
                "min_required_score": min_score,
                "scores": scores,
                "player_noticeable_gaps": [f"cold judge missing score '{k}'"],
                "verdict": "FAIL",
            }
    raw_gaps = ans.get("player_noticeable_gaps")
    judge_gaps = [str(g).strip() for g in raw_gaps] if isinstance(raw_gaps, list) else ["missing gaps array"]
    judge_gaps = [g for g in judge_gaps if g]
    raw_verdict = str(ans.get("verdict", "FAIL")).strip().upper()
    below = [f"{k}={v} (< {min_score})" for k, v in scores.items() if v < min_score]
    passed = raw_verdict == "PASS" and not below and not judge_gaps
    return {
        "status": "completed",
        "model": model,
        "passed": passed,
        "min_required_score": min_score,
        "scores": scores,
        "below_threshold": below,
        "player_noticeable_gaps": judge_gaps,
        "verdict": "PASS" if passed else "FAIL",
    }


def sheet(
    ref: list[Image.Image],
    ours: list[Image.Image],
    delta_curves: list[np.ndarray],
    flow_curves: list[np.ndarray],
    dims: dict[str, Any],
    all_gaps: list[str],
    out: Path,
) -> None:
    """Render high-res side-by-side comparison sheet with dual motion graphs and 6-dimension scorecard."""
    font = ImageFont.load_default(size=26)
    small_font = ImageFont.load_default(size=20)
    rows: list[Image.Image] = []

    for label, shots in (("REFERENCE (the niche bar)", ref), ("OURS (candidate build)", ours)):
        count = 1 if len(shots) == 1 else 8
        picks = [shots[round(i * (len(shots) - 1) / max(1, count - 1))] for i in range(count)]
        tile_box = (1880, 720) if count == 1 else (480, 270)
        tiles = [ImageOps.contain(p, tile_box) for p in picks]
        row_w = max(1920, sum(t.width for t in tiles[:4]))
        row_h = 46 + tiles[0].height * (1 + (count > 4))
        row = Image.new("RGB", (row_w, row_h), "#14161c")
        ImageDraw.Draw(row).text((12, 8), label, font=font, fill="white")
        for i, tile in enumerate(tiles):
            row.paste(tile, ((i % 4) * tiles[0].width, 46 + (i // 4) * tiles[0].height))
        rows.append(row)

    if delta_curves:
        plot = Image.new("RGB", (1920, 280), "#14161c")
        draw = ImageDraw.Draw(plot)
        draw.text((12, 8), "Motion: Pixel-Delta (white=ref, orange=ours) | Optical Flow (cyan=ref, magenta=ours)", font=small_font, fill="white")
        for curve_set, colors, y_base, height in (
            (delta_curves, ("white", "#ff8c24"), 265, 195),
            (flow_curves, ("#48cae4", "#f72585"), 265, 195),
        ):
            top = max(float(c.max()) for c in curve_set if len(c)) or 1.0
            longest = max(len(c) for c in curve_set)
            for curve, colour in zip(curve_set, colors):
                if len(curve) >= 2:
                    pts = [(12 + i * 1896 / max(1, longest - 1), y_base - v / top * height) for i, v in enumerate(curve)]
                    draw.line(pts, fill=colour, width=3)
        rows.append(plot)

    # Dimension summary strip
    score_panel = Image.new("RGB", (1920, 180), "#101218")
    sd = ImageDraw.Draw(score_panel)
    sd.text((12, 8), "6-DIMENSION BAR SCORECARD", font=font, fill="#ffd166")
    y = 44
    for name in ("look_ssim_palette", "motion_optical_flow", "ui_layout_readability", "map_sightline_depth"):
        d = dims[name]
        if d.get("skipped_reason"):
            status = f"SKIPPED ({d['skipped_reason']})"
        elif d.get("score") is None:
            status = "N/A"
        else:
            status = f"{d['score']}/10 ({'PASS' if d['passed'] else 'FAIL'})"
        col = "#a8dadc" if d.get("score") is None else ("#42f54e" if d["passed"] else "#ff4d4d")
        sd.text((16, y), f"- {name}: {status}", font=small_font, fill=col)
        y += 28
    gap_text = "GAPS: " + ("; ".join(all_gaps[:3]) if all_gaps else "None detected by deterministic checks")
    sd.text((860, 44), gap_text[:95], font=small_font, fill="#ff8080" if all_gaps else "#90be6d")
    if len(gap_text) > 95:
        sd.text((860, 74), gap_text[95:190], font=small_font, fill="#ff8080")
    rows.append(score_panel)

    canvas = Image.new("RGB", (max(r.width for r in rows), sum(r.height + 8 for r in rows)), "black")
    cy = 0
    for row in rows:
        canvas.paste(row, (0, cy))
        cy += row.height + 8
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)


def evaluate(
    reference: Path,
    ours: Path,
    out_sheet: Path,
    json_out: Path | None = None,
    grade_model: str | None = None,
    require_grade: bool = False,
    min_score: float = MIN_PASS_SCORE,
    sprite_grid: tuple[int, int] | None = None,
    skip_palette: bool = False,
    dimensions: str | list[str] | None = None,
    contract_path: Path | None = None,
) -> tuple[dict[str, Any], int]:
    """Run dynamic 6-dimension bar check, write comparison sheet + JSON report, and return (report, exit_code)."""
    contract_data: dict[str, Any] = {}
    if contract_path is not None and contract_path.is_file():
        contract_data = json.loads(contract_path.read_text(encoding="utf-8"))
    eff_skip_palette = bool(skip_palette or contract_data.get("ignore_palette", False))
    eff_dims_raw = dimensions if dimensions is not None else contract_data.get("dimensions")
    active_dims = parse_active_dimensions(eff_dims_raw, skip_palette=eff_skip_palette)
    if "look_ssim_palette" not in active_dims:
        eff_skip_palette = True

    ref_frames, ours_frames = frames(reference), frames(ours)
    if not ref_frames or not ours_frames:
        raise SystemExit("No frames found.")

    measured = [look(ref_frames), look(ours_frames)]
    delta_curves: list[np.ndarray] = []
    flow_curves: list[np.ndarray] = []
    flow_backend: str | None = None

    if len(ref_frames) > 1 or len(ours_frames) > 1:
        if len(ref_frames) < 2 or len(ours_frames) < 2:
            sys.exit("One side moves and the other is a single picture: capture the same kind for both.")
        delta_curves = [motion(ref_frames), motion(ours_frames)]
        flow_a, flow_backend = optical_flow_curve(ref_frames)
        flow_b, _ = optical_flow_curve(ours_frames)
        flow_curves = [flow_a, flow_b]
        for numbers, curve in zip(measured, delta_curves):
            numbers.update(timing(curve))

    dims, extra_gaps = compute_dimensions(
        ref_frames,
        ours_frames,
        measured[0],
        measured[1],
        flow_curves[0] if flow_curves else None,
        flow_curves[1] if flow_curves else None,
        delta_curves[0] if delta_curves else None,
        delta_curves[1] if delta_curves else None,
        flow_backend,
        skip_palette=eff_skip_palette,
        active_dims=active_dims,
    )
    found_gaps = gaps(*measured, skip_palette=eff_skip_palette, active_dims=active_dims) + extra_gaps
    if sprite_grid is not None:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import sprite_bleed_check as sbc
        bleed = sbc.check_sheet(ours, cols=sprite_grid[0], rows=sprite_grid[1])
        dims["sprite_cell_bleed"] = {
            "passed": bleed["passed"],
            "finding_count": bleed["finding_count"],
            "findings": bleed["findings"][:20],
        }
        if not bleed["passed"]:
            for bf in bleed["findings"][:5]:
                found_gaps.append(
                    f"sprite cell {bf['cell_index']} {bf['edge']} bleed={bf['bleed_px']}px "
                    f"cross={bf['connected_cross_seam_px']} detached={bf['detached_edge_components']}"
                )
    sheet(ref_frames, ours_frames, delta_curves, flow_curves, dims, found_gaps, out_sheet)

    if grade_model and "cold_judge_rubric" in active_dims:
        cold = run_cold_judge(out_sheet.resolve(), grade_model, min_score, skip_palette=eff_skip_palette,
                              still=len(ref_frames) == 1 and len(ours_frames) == 1)
    else:
        cold = {
            "status": "skipped",
            "model": None,
            "passed": False if require_grade else None,
            "min_required_score": min_score,
            "scores": {},
            "player_noticeable_gaps": ["cold judge not run (--grade required for production certification)"] if require_grade else [],
            "verdict": "FAIL" if require_grade else "SKIPPED",
        }

    dims["cold_judge_rubric"] = cold
    metric_pass = all(d["passed"] for k, d in dims.items() if k != "cold_judge_rubric") and not found_gaps
    cold_pass = cold["passed"] is True if (grade_model or require_grade) else True
    overall_passed = bool(metric_pass and cold_pass)
    dims["strict_exit_gate"] = {
        "metric_passed": metric_pass,
        "cold_judge_passed": cold["passed"],
        "overall_passed": overall_passed,
        "exit_code": 0 if overall_passed else 1,
    }

    report_path = json_out if json_out else out_sheet.parent / "bar_report.json"
    report = {
        "schema_version": 2,
        "ours_sha256": hashlib.sha256(ours.read_bytes()).hexdigest() if ours.is_file() else None,
        "reference_sha256": hashlib.sha256(reference.read_bytes()).hexdigest() if reference.is_file() else None,
        "ignore_palette": eff_skip_palette,
        "active_dimensions": sorted(active_dims),
        "reference": measured[0],
        "ours": measured[1],
        "dimensions": dims,
        "gaps": found_gaps + (cold.get("player_noticeable_gaps", []) if (grade_model or require_grade) else []),
        "overall_passed": overall_passed,
        "production_bar_certified": bool(metric_pass and cold.get("passed") is True),
        "sheet": str(out_sheet),
        "report_json": str(report_path),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report, (0 if overall_passed else 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", type=Path)
    parser.add_argument("ours", type=Path)
    parser.add_argument("-o", "--out", type=Path, required=True, help="output comparison sheet PNG")
    parser.add_argument("--json-out", type=Path, help="output structured bar_report.json (default: beside --out)")
    parser.add_argument("--grade", nargs="?", const=JUDGE, help="cold vision model for structured JSON rubric")
    parser.add_argument("--require-grade", action="store_true", help="fail if --grade was omitted")
    parser.add_argument("--min-score", type=float, default=MIN_PASS_SCORE, help="minimum cold judge score per dimension (default: 8.0)")
    parser.add_argument("--sprite-grid", type=int, nargs=2, metavar=("COLS", "ROWS"), help="also run sprite_bleed_check on OURS sprite sheet")
    parser.add_argument("--skip-palette", action="store_true", help="skip exact look/color palette matching when OURS intentionally uses a unique theme")
    parser.add_argument("--dimensions", help="comma list of dimensions to score (look,motion,ui,map,judge)")
    parser.add_argument("--contract", type=Path, help="optional bar_contract.json specifying ignore_palette / dimensions")
    args = parser.parse_args()
    report, code = evaluate(
        args.reference,
        args.ours,
        args.out,
        json_out=args.json_out,
        grade_model=args.grade,
        require_grade=args.require_grade,
        min_score=args.min_score,
        sprite_grid=tuple(args.sprite_grid) if args.sprite_grid else None,
        skip_palette=args.skip_palette,
        dimensions=args.dimensions,
        contract_path=args.contract,
    )
    print(json.dumps(report, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
