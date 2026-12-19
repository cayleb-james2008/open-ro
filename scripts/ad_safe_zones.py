#!/usr/bin/env python3
"""TikTok UI keep-out zone checking + zone-overlay contact sheets for video_ad_studio.py.

Round-2 UACG ask (owner, 2026-12-19): every rendered overlay (word captions, title/update
tag, logo, badge sub, code pill) must stay out of TikTok UI zones on the 1080x1920 canvas:
  * nothing above y=160
  * nothing below y=1450
  * nothing in the right 140px (x>=940) between y=620 and y=1520

Scene footage can fill the whole frame; this module checks the rendered overlay layer
(alpha bounding box, including the pop animation's largest scale) and renders zone-overlay
contact sheets every 0.5 s from the final master for visual proof.
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
TIKTOK_TOP_LIMIT = 160
TIKTOK_BOTTOM_LIMIT = 1450
TIKTOK_RIGHT_X = 940
TIKTOK_RIGHT_Y0 = 620
TIKTOK_RIGHT_Y1 = 1520
POP_MAX_SCALE = 1.35
ZONE_PROOF_STEP = 0.5

TIKTOK_ZONES: list[dict[str, Any]] = [
    {"name": "top_160", "label": "TOP 160", "rect": [0, 0, W, TIKTOK_TOP_LIMIT],
     "rule": "no overlay above y=160"},
    {"name": "bottom_after_1450", "label": "BOTTOM y>1450", "rect": [0, TIKTOK_BOTTOM_LIMIT, W, H],
     "rule": "no overlay below y=1450"},
    {"name": "right_140px_620_1520", "label": "RIGHT 140px", "rect": [TIKTOK_RIGHT_X, TIKTOK_RIGHT_Y0, W, TIKTOK_RIGHT_Y1],
     "rule": "no overlay in x>=940 between y=620 and y=1520"},
]


def overlay_bbox(ov: Any, *, include_pop: bool = True) -> list[int] | None:
    """Worst-case canvas bounding box of an Overlay's visible pixels.

    Uses the actual alpha-channel bbox offset inside the overlay image (includes asymmetric
    stroke/shadow padding) mapped to canvas coordinates. When a pop animation is configured
    (starts at 1.35x), the whole image is resized about its own centre exactly as paste_overlay
    does, and the alpha bbox corners are transformed with that resize.
    """
    img = ov.img
    if getattr(img, "mode", "") == "RGBA":
        b = img.getchannel("A").getbbox()
    else:
        b = (0, 0, img.width, img.height)
    if not b:
        return None
    x0, y0, x1, y1 = b
    w, h = img.width, img.height
    if not (include_pop and getattr(ov, "pop", 0.0) > 0.0):
        return [int(ov.x) + x0, int(ov.y) + y0, int(ov.x) + x1, int(ov.y) + y1]
    nw, nh = max(1, int(w * POP_MAX_SCALE)), max(1, int(h * POP_MAX_SCALE))
    px = int(ov.x - (nw - w) / 2.0)
    py = int(ov.y - (nh - h) / 2.0)
    sx, sy = nw / float(w), nh / float(h)
    return [
        int(math.floor(px + x0 * sx)),
        int(math.floor(py + y0 * sy)),
        int(math.ceil(px + x1 * sx)),
        int(math.ceil(py + y1 * sy)),
    ]


def rect_zone_overlaps(rect: list[int], zones: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for zone in zones if zones is not None else TIKTOK_ZONES:
        zx0, zy0, zx1, zy1 = zone["rect"]
        iw = min(rect[2], zx1) - max(rect[0], zx0)
        ih = min(rect[3], zy1) - max(rect[1], zy0)
        if iw > 0 and ih > 0:
            hits.append({"zone": zone["name"], "overlap_px": [int(iw), int(ih)]})
    return hits


def overlay_safe_report(overlays: list[Any], *, video: str | None = None) -> dict[str, Any]:
    entries: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []
    for i, ov in enumerate(overlays):
        rect = overlay_bbox(ov)
        name = str(getattr(ov, "name", "") or f"overlay_{i}")
        hits = rect_zone_overlaps(rect) if rect else []
        row = {
            "index": i,
            "name": name,
            "t0": round(float(ov.t0), 3),
            "t1": round(float(ov.t1), 3),
            "rect": rect,
            "pop": float(getattr(ov, "pop", 0.0) or 0.0),
            "zone_overlaps": hits,
        }
        entries.append(row)
        if hits:
            violations.append({"index": i, "name": name, "t0": row["t0"], "t1": row["t1"], "rect": rect, "zones": hits})
    xs0 = [e["rect"][0] for e in entries if e["rect"]]
    ys0 = [e["rect"][1] for e in entries if e["rect"]]
    xs1 = [e["rect"][2] for e in entries if e["rect"]]
    ys1 = [e["rect"][3] for e in entries if e["rect"]]
    return {
        "schema": "tiktok_overlay_safe_report_v1",
        "video": video,
        "canvas": [W, H],
        "zones": TIKTOK_ZONES,
        "overlay_count": len(entries),
        "violation_count": len(violations),
        "violations": violations,
        "extents": {
            "x0": min(xs0) if xs0 else None,
            "y0": min(ys0) if ys0 else None,
            "x1": max(xs1) if xs1 else None,
            "y1": max(ys1) if ys1 else None,
        },
        "overlays": entries,
    }


def assert_overlays_safe(overlays: list[Any], *, label: str = "") -> dict[str, Any]:
    report = overlay_safe_report(overlays)
    if report["violations"]:
        head = "; ".join(
            f"{v['name']} rect={v['rect']} hits {[z['zone'] for z in v['zones']]}"
            for v in report["violations"][:6]
        )
        raise ValueError(f"{label or 'video'}: {len(report['violations'])} overlay(s) violate TikTok UI zones: {head}")
    return report


def _zone_font(size: int = 13) -> Any:
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def write_zone_sheets(
    video: str | Path,
    out_dir: str | Path,
    *,
    step: float = ZONE_PROOF_STEP,
    cols: int = 6,
    rows: int = 4,
    width: int = 320,
    overlay_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract one frame every step seconds, shade the three TikTok UI zones, tile labelled sheets."""
    video = Path(video)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("zones_*.jpg"):
        old.unlink()
    if overlay_report is None:
        overlay_report = overlay_safe_report([], video=str(video))
    (out_dir / "overlays.json").write_text(json.dumps(overlay_report, indent=2) + "\n", encoding="utf-8")

    fps = 1.0 / float(step)
    font = _zone_font(max(11, int(width * 0.045)))
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True, timeout=60,
    ).stdout.strip()
    duration = float(probe)
    sample_times = [round(i * float(step), 3) for i in range(int(math.floor((duration - 1e-6) / float(step))) + 1)]
    with tempfile.TemporaryDirectory(prefix="story_zones_", dir=str(out_dir)) as td:
        td_path = Path(td)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps={fps},scale={width}:-2",
             "-q:v", "3", str(td_path / "f_%05d.jpg")],
            check=True, timeout=300,
        )
        files = sorted(td_path.glob("f_*.jpg"))
        if len(files) < len(sample_times):
            for idx in range(len(files), len(sample_times)):
                out_f = td_path / f"f_{idx + 1:05d}.jpg"
                subprocess.run(
                    ["ffmpeg", "-v", "error", "-y", "-ss", f"{sample_times[idx]:.3f}", "-i", str(video),
                     "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3", str(out_f)],
                    check=True, timeout=60,
                )
            files = sorted(td_path.glob("f_*.jpg"))
        files = files[: len(sample_times)]
        if not files or len(files) != len(sample_times):
            raise ValueError(f"expected {len(sample_times)} zone frames from {video}, got {len(files)}")
        per = cols * rows
        sheets: list[dict[str, Any]] = []
        for si in range(0, len(files), per):
            chunk = files[si:si + per]
            with Image.open(chunk[0]) as first:
                fw, fh = first.size
            sheet = Image.new("RGB", (cols * fw, rows * fh), (10, 10, 10))
            dr = ImageDraw.Draw(sheet)
            times: list[float] = []
            for fi, f in enumerate(chunk):
                t = sample_times[si + fi]
                times.append(t)
                with Image.open(f) as im:
                    rgb = im.convert("RGB").resize((fw, fh), Image.LANCZOS)
                alpha = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
                ad = ImageDraw.Draw(alpha)
                sx, sy = fw / W, fh / H
                for zone in TIKTOK_ZONES:
                    zx0, zy0, zx1, zy1 = zone["rect"]
                    box = [int(round(zx0 * sx)), int(round(zy0 * sy)), int(round(zx1 * sx)) - 1, int(round(zy1 * sy)) - 1]
                    ad.rectangle(box, fill=(255, 24, 72, 78), outline=(255, 90, 120, 255), width=2)
                    label = zone["label"]
                    tb = ad.textbbox((0, 0), label, font=font)
                    tw, th = tb[2] - tb[0], tb[3] - tb[1]
                    lx = box[0] + 4
                    ly = box[1] + 4 if zone["name"] == "top_160" else max(box[1] + 4, box[3] - th - 8)
                    ad.rectangle([lx - 2, ly - 1, lx + tw + 3, ly + th + 3], fill=(0, 0, 0, 185))
                    ad.text((lx, ly), label, fill=(255, 210, 220, 255), font=font)
                framed = Image.alpha_composite(rgb.convert("RGBA"), alpha).convert("RGB")
                x, y = (fi % cols) * fw, (fi // cols) * fh
                sheet.paste(framed, (x, y))
                dr.rectangle([x, y, x + 66, y + 18], fill=(0, 0, 0))
                dr.text((x + 3, y + 3), f"{t:.2f}s", fill=(255, 255, 0))
            sp = out_dir / f"zones_{si // per:02d}.jpg"
            sheet.save(sp, quality=88)
            sheets.append({"sheet": str(sp), "times": [times[0], times[-1]], "frames": len(chunk)})
    manifest = {
        "schema": "tiktok_zone_proof_v1",
        "video": str(video),
        "step": step,
        "duration_s": round(duration, 3),
        "sample_times": sample_times,
        "cols": cols,
        "rows": rows,
        "sheet_width": width,
        "zones": TIKTOK_ZONES,
        "overlay_proof": {
            "overlay_count": overlay_report.get("overlay_count"),
            "violation_count": overlay_report.get("violation_count", 0),
            "violations": overlay_report.get("violations", []),
            "extents": overlay_report.get("extents"),
        },
        "sheets": sheets,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
