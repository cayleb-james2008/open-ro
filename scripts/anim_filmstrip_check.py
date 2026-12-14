#!/usr/bin/env python3
"""Frame-by-frame animation filmstrip & motion-delta verifier (Open-Ro).

Verifies that a sequence of animation frames (idle, walk, run, attack, cutscene)
are non-corrupt, non-blank PNGs (`stddev >= 2.0`), computes pairwise mean absolute
pixel differences (`mad`) and `% changed pixels` (full-frame or inside `--roi`),
and stitches a labeled horizontal filmstrip (`t0..tN` headers + pairwise delta
badges) for visual inspection.

Exits 0 only when every frame is valid/non-blank and `max_motion_delta >=
--min-motion-delta`. Exits non-zero with clear failure codes (`BAD_FRAME`,
`BLANK_FRAME`, `STATIC_ANIMATION`, `INSUFFICIENT_FRAMES`) otherwise.

Usage:
  python3 scripts/anim_filmstrip_check.py check --frames f0.png f1.png f2.png \
      --roi 100,80,300,340 --min-motion-delta 0.35 --label "Gojo Idle" \
      --out strip.png --json report.json
  python3 scripts/anim_filmstrip_check.py check --dir captures/idle --glob "*.png" \
      --out strip.png --json
  python3 scripts/anim_filmstrip_check.py video-to-sheet --video clip.mp4 \
      --out sheet.png --frames 6 --label "Run Cycle" --json report.json
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageStat

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DEFAULT_MIN_STDDEV = 2.0
DEFAULT_MIN_MOTION_DELTA = 0.35
DEFAULT_PIXEL_DIFF_THRESHOLD = 2.0


def _natural_key(path: Path) -> list[Any]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", path.name)]


def _load_font(size: int = 13, bold: bool = False) -> ImageFont.ImageFont:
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


def parse_roi(spec: str) -> tuple[int, int, int, int]:
    """Parse 'x0,y0,x1,y1' into a validated integer box."""
    parts = [p.strip() for p in spec.split(",")]
    if len(parts) != 4:
        raise ValueError(f"--roi must be x0,y0,x1,y1, got {spec!r}")
    try:
        x0, y0, x1, y1 = (int(p) for p in parts)
    except ValueError as exc:
        raise ValueError(f"--roi coordinates must be integers: {spec!r}") from exc
    if x0 < 0 or y0 < 0 or x1 <= x0 or y1 <= y0:
        raise ValueError(f"invalid --roi bounds (need 0 <= x0 < x1 and 0 <= y0 < y1): {spec!r}")
    return x0, y0, x1, y1


def validate_png_bytes(data: bytes) -> list[str]:
    """Verify PNG signature, chunk CRCs, IHDR, IDAT, and IEND presence."""
    problems: list[str] = []
    if not data.startswith(PNG_SIGNATURE):
        return ["not a PNG (signature missing)"]
    pos = len(PNG_SIGNATURE)
    seen_ihdr = False
    seen_idat = False
    seen_iend = False
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        crc_bytes = data[pos + 8 + length : pos + 12 + length]
        if len(payload) != length or len(crc_bytes) != 4:
            problems.append(f"truncated PNG chunk {ctype.decode('latin-1', 'replace')!r}")
            break
        (crc,) = struct.unpack(">I", crc_bytes)
        if zlib.crc32(ctype + payload) & 0xFFFFFFFF != crc:
            problems.append(f"bad CRC in chunk {ctype.decode('latin-1', 'replace')!r}")
        if ctype == b"IHDR":
            seen_ihdr = True
            if length != 13:
                problems.append(f"invalid IHDR length {length}")
        elif ctype == b"IDAT":
            seen_idat = True
        elif ctype == b"IEND":
            seen_iend = True
            pos += 12 + length
            break
        pos += 12 + length
    if pos != len(data):
        problems.append(f"{len(data) - pos} trailing bytes after IEND")
    if not seen_ihdr:
        problems.append("missing IHDR chunk")
    if not seen_idat:
        problems.append("missing IDAT chunk")
    if not seen_iend:
        problems.append("missing IEND chunk (truncated file)")
    return problems


def load_and_check_frame(
    path: Path,
    *,
    min_stddev: float = DEFAULT_MIN_STDDEV,
) -> tuple[Image.Image | None, dict[str, Any]]:
    """Validate PNG structure, decode RGB pixels, and check blankness (`stddev >= min_stddev`)."""
    info: dict[str, Any] = {
        "path": str(path),
        "ok": False,
        "code": None,
        "problems": [],
        "width": None,
        "height": None,
        "stddev": 0.0,
    }
    if not path.is_file():
        info["code"] = "BAD_FRAME"
        info["problems"].append("file does not exist")
        return None, info

    try:
        data = path.read_bytes()
    except OSError as exc:
        info["code"] = "BAD_FRAME"
        info["problems"].append(f"could not read file: {exc}")
        return None, info

    png_probs = validate_png_bytes(data)
    if png_probs:
        info["code"] = "BAD_FRAME"
        info["problems"].extend(png_probs)
        return None, info

    try:
        with Image.open(path) as opened:
            opened.load()
            rgb = opened.convert("RGB")
    except Exception as exc:
        info["code"] = "BAD_FRAME"
        info["problems"].append(f"Pillow decode failed: {exc}")
        return None, info

    w, h = rgb.size
    stat = ImageStat.Stat(rgb)
    stddev = float(max(stat.stddev)) if stat.stddev else 0.0
    info["width"] = w
    info["height"] = h
    info["stddev"] = round(stddev, 4)

    if stddev < min_stddev:
        info["code"] = "BLANK_FRAME"
        info["problems"].append(
            f"blank/flat frame (max channel stddev {stddev:.3f} < {min_stddev:.2f})"
        )
        return rgb, info

    info["ok"] = True
    return rgb, info


def compute_pair_motion(
    frame_a: Image.Image,
    frame_b: Image.Image,
    *,
    roi: tuple[int, int, int, int] | None = None,
    pixel_threshold: float = DEFAULT_PIXEL_DIFF_THRESHOLD,
) -> dict[str, Any]:
    """Compute pairwise MAD and % changed pixels between two RGB frames."""
    if roi is not None:
        x0, y0, x1, y1 = roi
        a_crop = frame_a.crop((x0, y0, x1, y1))
        b_crop = frame_b.crop((x0, y0, x1, y1))
    else:
        a_crop = frame_a
        b_crop = frame_b

    if a_crop.size != b_crop.size:
        b_crop = b_crop.resize(a_crop.size, Image.BILINEAR)

    arr_a = np.asarray(a_crop, dtype=np.float32)
    arr_b = np.asarray(b_crop, dtype=np.float32)
    diff = np.abs(arr_a - arr_b)
    mad = float(diff.mean())
    changed_mask = diff.max(axis=2) > pixel_threshold
    changed_pct = float(100.0 * changed_mask.mean())
    return {
        "mad": round(mad, 4),
        "changed_pct": round(changed_pct, 3),
    }


def render_filmstrip(
    frames: list[Image.Image],
    pairs: list[dict[str, Any]],
    *,
    out_path: Path,
    label: str | None = None,
    roi: tuple[int, int, int, int] | None = None,
    min_motion_delta: float = DEFAULT_MIN_MOTION_DELTA,
    max_cell_height: int = 240,
    max_cell_width: int = 320,
    frame_labels: list[str] | None = None,
) -> None:
    """Stitch a horizontal labeled filmstrip PNG with `t0..tN` headers and delta badges."""
    if not frames:
        return

    src_w, src_h = frames[0].size
    scale = min(1.0, max_cell_width / max(1, src_w), max_cell_height / max(1, src_h))
    cell_w = max(64, round(src_w * scale))
    cell_h = max(64, round(src_h * scale))

    pad_x = 12
    gap_x = 16
    top_banner_h = 34 if label else 0
    header_h = 26
    footer_h = 34
    total_w = pad_x * 2 + len(frames) * cell_w + max(0, len(frames) - 1) * gap_x
    total_h = top_banner_h + header_h + cell_h + footer_h + 10

    canvas = Image.new("RGB", (total_w, total_h), (16, 19, 26))
    draw = ImageDraw.Draw(canvas)
    title_font = _load_font(15, bold=True)
    header_font = _load_font(13, bold=True)
    badge_font = _load_font(11, bold=True)

    if label:
        draw.rectangle((0, 0, total_w, top_banner_h), fill=(26, 31, 44))
        max_mad = max((p["mad"] for p in pairs), default=0.0)
        status_txt = "PASS" if max_mad >= min_motion_delta else "STATIC"
        status_col = (84, 224, 132) if max_mad >= min_motion_delta else (245, 92, 92)
        draw.text((pad_x, 8), f"{label}", fill=(242, 245, 250), font=title_font)
        badge_summary = f"[{status_txt}] max MAD={max_mad:.2f} (min {min_motion_delta:.2f})"
        draw.text((max(pad_x + 180, total_w - 310), 9), badge_summary, fill=status_col, font=header_font)

    y_head = top_banner_h + 4
    y_img = top_banner_h + header_h
    y_foot = y_img + cell_h + 6

    for idx, im in enumerate(frames):
        x0 = pad_x + idx * (cell_w + gap_x)
        thumb = im.convert("RGB").resize((cell_w, cell_h), Image.LANCZOS)
        canvas.paste(thumb, (x0, y_img))
        draw.rectangle((x0 - 1, y_img - 1, x0 + cell_w, y_img + cell_h), outline=(60, 68, 88), width=1)

        if roi is not None:
            sx = cell_w / max(1, im.width)
            sy = cell_h / max(1, im.height)
            rx0 = x0 + round(roi[0] * sx)
            ry0 = y_img + round(roi[1] * sy)
            rx1 = x0 + round(roi[2] * sx)
            ry1 = y_img + round(roi[3] * sy)
            draw.rectangle((rx0, ry0, rx1, ry1), outline=(72, 218, 255), width=2)

        lbl = frame_labels[idx] if frame_labels and idx < len(frame_labels) else f"t{idx}"
        draw.text((x0 + 4, y_head), lbl, fill=(215, 224, 240), font=header_font)

    for idx, pair in enumerate(pairs):
        mad = pair["mad"]
        pct = pair["changed_pct"]
        ok = mad >= min_motion_delta
        bg = (26, 78, 48) if ok else (92, 28, 34)
        border = (74, 214, 128) if ok else (245, 92, 92)
        fg = (232, 255, 240) if ok else (255, 225, 225)
        seam_x = pad_x + (idx + 1) * cell_w + idx * gap_x + gap_x // 2
        bw, bh = 124, 22
        bx0 = max(pad_x, min(total_w - pad_x - bw, seam_x - bw // 2))
        by0 = y_foot
        draw.rounded_rectangle((bx0, by0, bx0 + bw, by0 + bh), radius=6, fill=bg, outline=border, width=1)
        draw.text((bx0 + 6, by0 + 4), f"d={mad:.2f} {pct:.1f}%", fill=fg, font=badge_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, format="PNG")


def check_frames(
    frame_paths: list[Path],
    *,
    roi: tuple[int, int, int, int] | None = None,
    min_motion_delta: float = DEFAULT_MIN_MOTION_DELTA,
    min_stddev: float = DEFAULT_MIN_STDDEV,
    pixel_threshold: float = DEFAULT_PIXEL_DIFF_THRESHOLD,
    label: str | None = None,
    out_path: Path | None = None,
    frame_labels: list[str] | None = None,
) -> dict[str, Any]:
    """Run blank/corruption and pairwise motion checks across ordered frames."""
    report: dict[str, Any] = {
        "ok": False,
        "status": "FAIL",
        "label": label,
        "roi": list(roi) if roi is not None else None,
        "min_motion_delta": min_motion_delta,
        "min_stddev": min_stddev,
        "frame_count": len(frame_paths),
        "frames": [],
        "pairs": [],
        "max_motion_delta": 0.0,
        "mean_motion_delta": 0.0,
        "max_changed_pct": 0.0,
        "failure_codes": [],
        "problems": [],
        "strip_path": str(out_path) if out_path else None,
    }

    codes: list[str] = []
    loaded_images: list[Image.Image] = []

    if len(frame_paths) < 2:
        codes.append("INSUFFICIENT_FRAMES")
        report["problems"].append(f"need at least 2 frames to verify motion, got {len(frame_paths)}")

    for idx, fp in enumerate(frame_paths):
        img, info = load_and_check_frame(fp, min_stddev=min_stddev)
        info["index"] = idx
        if not info["ok"]:
            if info["code"] and info["code"] not in codes:
                codes.append(info["code"])
            for p in info["problems"]:
                report["problems"].append(f"frame t{idx} ({fp.name}): {p}")
        if img is not None:
            if roi is not None:
                x0, y0, x1, y1 = roi
                if x1 > img.width or y1 > img.height:
                    info["ok"] = False
                    info["code"] = "BAD_ROI"
                    msg = f"ROI {roi} exceeds frame size {img.width}x{img.height}"
                    info["problems"].append(msg)
                    if "BAD_ROI" not in codes:
                        codes.append("BAD_ROI")
                    report["problems"].append(f"frame t{idx} ({fp.name}): {msg}")
            loaded_images.append(img)
        report["frames"].append(info)

    pairs: list[dict[str, Any]] = []
    if len(loaded_images) == len(frame_paths) and len(loaded_images) >= 2 and "BAD_ROI" not in codes:
        for idx in range(len(loaded_images) - 1):
            m = compute_pair_motion(
                loaded_images[idx],
                loaded_images[idx + 1],
                roi=roi,
                pixel_threshold=pixel_threshold,
            )
            m["from_index"] = idx
            m["to_index"] = idx + 1
            m["pair"] = f"t{idx}->t{idx + 1}"
            pairs.append(m)

    report["pairs"] = pairs
    if pairs:
        mads = [p["mad"] for p in pairs]
        pcts = [p["changed_pct"] for p in pairs]
        report["max_motion_delta"] = round(max(mads), 4)
        report["mean_motion_delta"] = round(sum(mads) / len(mads), 4)
        report["max_changed_pct"] = round(max(pcts), 3)
        if report["max_motion_delta"] < min_motion_delta:
            if "STATIC_ANIMATION" not in codes:
                codes.append("STATIC_ANIMATION")
            report["problems"].append(
                f"max motion delta {report['max_motion_delta']:.4f} < {min_motion_delta:.4f} (static animation)"
            )
    elif len(frame_paths) >= 2 and "BAD_FRAME" not in codes and "BAD_ROI" not in codes:
        if "STATIC_ANIMATION" not in codes:
            codes.append("STATIC_ANIMATION")
        report["problems"].append("no valid frame pairs to measure motion")

    if out_path is not None and loaded_images:
        render_filmstrip(
            loaded_images,
            pairs,
            out_path=out_path,
            label=label,
            roi=roi,
            min_motion_delta=min_motion_delta,
            frame_labels=frame_labels,
        )

    report["failure_codes"] = codes
    report["ok"] = len(codes) == 0 and len(report["problems"]) == 0
    report["status"] = "PASS" if report["ok"] else "FAIL"
    return report


def _resolve_frame_inputs(frames: list[str] | None, dir_arg: str | None, glob_pat: str) -> list[Path]:
    paths: list[Path] = []
    if frames:
        paths.extend(Path(f) for f in frames)
    if dir_arg:
        d = Path(dir_arg)
        if d.is_dir():
            paths.extend(sorted((p for p in d.glob(glob_pat) if p.is_file()), key=_natural_key))
    return paths


def probe_video_duration(video_path: Path) -> tuple[float | None, dict[str, Any]]:
    """Inspect video metadata using ffprobe and return (duration_seconds, info)."""
    if not video_path.is_file():
        return None, {"error": f"video file not found: {video_path}"}
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        return None, {"error": "ffprobe binary not found on PATH"}
    try:
        res = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height,nb_frames,r_frame_rate,duration",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, {"error": f"ffprobe failed: {exc}"}

    if res.returncode != 0:
        return None, {"error": f"ffprobe exit {res.returncode}: {(res.stderr or '').strip()}"}

    try:
        meta = json.loads(res.stdout or "{}")
    except ValueError as exc:
        return None, {"error": f"ffprobe returned invalid JSON: {exc}"}

    streams = meta.get("streams") or []
    if not streams:
        return None, {"error": "no video stream found"}

    dur_raw = streams[0].get("duration") or (meta.get("format") or {}).get("duration")
    try:
        duration = float(dur_raw)
    except (TypeError, ValueError):
        return None, {"error": f"missing or invalid video duration: {dur_raw!r}"}
    if not math.isfinite(duration) or duration <= 0.0:
        return None, {"error": f"non-positive video duration: {duration!r}"}

    return duration, {"stream": streams[0], "format": meta.get("format") or {}}


def video_to_sheet(
    video_path: Path,
    out_path: Path,
    *,
    num_frames: int = 6,
    label: str | None = None,
    roi: tuple[int, int, int, int] | None = None,
    min_motion_delta: float = DEFAULT_MIN_MOTION_DELTA,
    min_stddev: float = DEFAULT_MIN_STDDEV,
) -> dict[str, Any]:
    """Extract N uniform PNG frames via ffprobe+ffmpeg, check them, and stitch a labeled contact sheet."""
    if num_frames < 2:
        return {
            "ok": False,
            "status": "FAIL",
            "video": str(video_path),
            "label": label,
            "frame_count": 0,
            "frames": [],
            "pairs": [],
            "max_motion_delta": 0.0,
            "mean_motion_delta": 0.0,
            "max_changed_pct": 0.0,
            "failure_codes": ["INSUFFICIENT_FRAMES"],
            "problems": [f"--frames must be >= 2, got {num_frames}"],
            "strip_path": str(out_path),
        }

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return {
            "ok": False,
            "status": "FAIL",
            "video": str(video_path),
            "label": label,
            "frame_count": 0,
            "frames": [],
            "pairs": [],
            "max_motion_delta": 0.0,
            "mean_motion_delta": 0.0,
            "max_changed_pct": 0.0,
            "failure_codes": ["MISSING_FFMPEG"],
            "problems": ["ffmpeg binary not found on PATH"],
            "strip_path": str(out_path),
        }

    duration, probe_info = probe_video_duration(video_path)
    if duration is None:
        return {
            "ok": False,
            "status": "FAIL",
            "video": str(video_path),
            "label": label,
            "frame_count": 0,
            "frames": [],
            "pairs": [],
            "max_motion_delta": 0.0,
            "mean_motion_delta": 0.0,
            "max_changed_pct": 0.0,
            "failure_codes": ["BAD_VIDEO"],
            "problems": [probe_info.get("error", "could not probe video")],
            "strip_path": str(out_path),
        }

    timestamps: list[float] = []
    for idx in range(num_frames):
        t = (idx + 0.5) * duration / num_frames
        if duration > 0.08:
            t = min(t, duration - 0.03)
        timestamps.append(round(max(0.0, t), 3))

    frame_labels = [f"t={t:.2f}s" for t in timestamps]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_path.parent / (".tmp_" + out_path.stem)
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    extracted: list[Path] = []
    extract_errors: list[str] = []
    try:
        for idx, t in enumerate(timestamps):
            frame_png = tmp_dir / f"frame_{idx:02d}.png"
            try:
                proc = subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-v",
                        "error",
                        "-i",
                        str(video_path),
                        "-ss",
                        f"{t:.4f}",
                        "-frames:v",
                        "1",
                        str(frame_png),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=25,
                )
                if proc.returncode != 0 or not frame_png.is_file():
                    err_msg = (proc.stderr or "").strip() or f"exit {proc.returncode}"
                    extract_errors.append(f"frame t={t:.2f}s extraction failed: {err_msg}")
            except (OSError, subprocess.TimeoutExpired) as exc:
                extract_errors.append(f"frame t={t:.2f}s extraction failed: {exc}")
            extracted.append(frame_png)

        report = check_frames(
            extracted,
            roi=roi,
            min_motion_delta=min_motion_delta,
            min_stddev=min_stddev,
            label=label or video_path.stem,
            out_path=out_path,
            frame_labels=frame_labels,
        )
        if extract_errors:
            if "BAD_VIDEO" not in report["failure_codes"]:
                report["failure_codes"].append("BAD_VIDEO")
            report["problems"].extend(extract_errors)
            report["ok"] = False
            report["status"] = "FAIL"

        for idx, finfo in enumerate(report.get("frames", [])):
            if idx < len(timestamps):
                finfo["timestamp_s"] = timestamps[idx]
                finfo["frame_label"] = frame_labels[idx]
        report["video"] = str(video_path)
        report["duration_s"] = round(duration, 4)
        report["timestamps"] = timestamps
        report["frame_labels"] = frame_labels
        return report
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    chk = sub.add_parser("check", help="verify animation frames and render labeled filmstrip")
    chk.add_argument("--frames", nargs="+", help="ordered PNG frame paths (t0..tN)")
    chk.add_argument("--dir", help="directory of frames to scan")
    chk.add_argument("--glob", default="*.png", help="glob pattern when using --dir (default: *.png)")
    chk.add_argument("--roi", help="optional crop region x0,y0,x1,y1 for motion check")
    chk.add_argument(
        "--min-motion-delta",
        type=float,
        default=DEFAULT_MIN_MOTION_DELTA,
        help=f"minimum required max pairwise MAD (default: {DEFAULT_MIN_MOTION_DELTA})",
    )
    chk.add_argument(
        "--min-stddev",
        type=float,
        default=DEFAULT_MIN_STDDEV,
        help=f"minimum required per-frame channel stddev (default: {DEFAULT_MIN_STDDEV})",
    )
    chk.add_argument("--label", help="filmstrip header label")
    chk.add_argument("--out", help="optional output filmstrip PNG path")
    chk.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout (--json) or write JSON report to path (--json report.json)",
    )

    vts = sub.add_parser("video-to-sheet", help="extract N uniform frames from MP4 via ffmpeg and render labeled contact sheet")
    vts.add_argument("--video", required=True, help="input MP4 video path")
    vts.add_argument("--out", required=True, help="output labeled contact-sheet PNG path")
    vts.add_argument("--frames", type=int, default=6, help="number of uniform frames to extract (default: 6)")
    vts.add_argument("--label", help="contact sheet header label")
    vts.add_argument("--roi", help="optional crop region x0,y0,x1,y1 for motion check")
    vts.add_argument(
        "--min-motion-delta",
        type=float,
        default=DEFAULT_MIN_MOTION_DELTA,
        help=f"minimum required max pairwise MAD (default: {DEFAULT_MIN_MOTION_DELTA})",
    )
    vts.add_argument(
        "--min-stddev",
        type=float,
        default=DEFAULT_MIN_STDDEV,
        help=f"minimum required per-frame channel stddev (default: {DEFAULT_MIN_STDDEV})",
    )
    vts.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout (--json) or write JSON report to path (--json report.json)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command not in ("check", "video-to-sheet"):
        parser.error(f"unknown command: {args.command}")

    roi: tuple[int, int, int, int] | None = None
    if args.roi:
        try:
            roi = parse_roi(args.roi)
        except ValueError as exc:
            parser.error(str(exc))

    if args.command == "check":
        if not args.frames and not args.dir:
            parser.error("provide --frames or --dir")
        frame_paths = _resolve_frame_inputs(args.frames, args.dir, args.glob)
        out_path = Path(args.out) if args.out else None
        report = check_frames(
            frame_paths,
            roi=roi,
            min_motion_delta=args.min_motion_delta,
            min_stddev=args.min_stddev,
            label=args.label,
            out_path=out_path,
        )
    else:
        report = video_to_sheet(
            Path(args.video),
            Path(args.out),
            num_frames=args.frames,
            label=args.label,
            roi=roi,
            min_motion_delta=args.min_motion_delta,
            min_stddev=args.min_stddev,
        )

    if args.json == "-":
        print(json.dumps(report, indent=2))
    elif args.json:
        jp = Path(args.json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.json != "-":
        tag = report["status"]
        lbl = f" [{report['label']}]" if report.get("label") else ""
        print(
            f"{tag}{lbl} frames={report['frame_count']} "
            f"max_mad={report['max_motion_delta']:.3f} "
            f"max_changed={report['max_changed_pct']:.2f}%"
        )
        for prob in report["problems"]:
            print(f"  - {prob}")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
