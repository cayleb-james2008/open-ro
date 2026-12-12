#!/usr/bin/env python3
"""Pack a finished cutscene mp4 into a game frame sheet (Open-Ro).

This is the last step of the cinematic-cutscene chain: after
`cinematic_frames.py split` and `flow_omni_video.py --cinematic` produce
clip.mp4, `pack` resamples it evenly to the target panel length,
centre-crops every frame to the target aspect (no stretch, no bars),
steps the frame size down until the sheet fits the ship limit, and
writes the sheet PNG plus its JSON record beside it. `check` verifies a
packed sheet against that JSON. Game specifics (slot names, the CLIPS
table, the art manifest) stay in the game's own thin wrapper, which
calls this tool; see the cinematic-cutscene skill.

Usage:
  python3 scripts/cutscene_sheet.py pack --video clip.mp4 --seconds 1.4 \
      --impact 0.62 --fps 20 --frame-width 512 --max-sheet-side 1024 \
      -o sheet.png [--aspect 16:9] [--json sheet.json]
  python3 scripts/cutscene_sheet.py check sheet.png [sheet.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

DEFAULT_FPS = 20
DEFAULT_FRAME_WIDTH = 512
DEFAULT_MAX_SIDE = 1024
DEFAULT_ASPECT = "16:9"
MIN_FRAME_WIDTH = 16


class ToolError(Exception):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_aspect(value: str) -> tuple[float, str]:
    """Return (ratio, label) for '16:9' or a plain float like '1.777'."""
    text = str(value).strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)", text)
    if m:
        w, h = float(m.group(1)), float(m.group(2))
        if w <= 0 or h <= 0:
            raise ToolError(f"aspect must be positive: {value!r}")
        return w / h, f"{m.group(1)}:{m.group(2)}".replace(".0:", ":").replace(".0", "")
    try:
        ratio = float(text)
    except ValueError:
        raise ToolError(f"aspect must look like 16:9 or 1.777: {value!r}") from None
    if ratio <= 0:
        raise ToolError(f"aspect must be positive: {value!r}")
    return ratio, text


def choose_layout(frame_count: int, frame_width: int, ratio: float,
                  max_side: int) -> tuple[int, int, int, int]:
    """Return (frame_w, frame_h, columns, rows) fitting max_side per side.

    Starts at the preferred frame width and halves it until the whole
    sheet (columns*frame_w by rows*frame_h) fits the limit.
    """
    width = frame_width
    while width >= MIN_FRAME_WIDTH:
        height = max(1, round(width / ratio))
        columns = max(1, max_side // width) if width <= max_side else 1
        rows = math.ceil(frame_count / columns)
        if columns * width <= max_side and rows * height <= max_side:
            return width, height, columns, rows
        width //= 2
    raise ToolError(
        f"no layout fits a {max_side}px-per-side sheet for {frame_count} frames "
        f"at frame width {frame_width}; lower --fps/--seconds or raise --max-sheet-side"
    )


def sample_indices(total: int, frame_count: int) -> list[int]:
    if frame_count == 1 or total == 1:
        return [0] * frame_count
    return [round(i * (total - 1) / (frame_count - 1)) for i in range(frame_count)]


def centre_crop(image: Image.Image, ratio: float,
                frame_size: tuple[int, int]) -> Image.Image:
    width, height = image.size
    if width / height > ratio:
        crop_w, crop_h = int(height * ratio), height
    else:
        crop_w, crop_h = width, int(width / ratio)
    crop_w = max(1, crop_w)
    crop_h = max(1, crop_h)
    left, top = (width - crop_w) // 2, (height - crop_h) // 2
    cropped = image.convert("RGB").crop((left, top, left + crop_w, top + crop_h))
    if cropped.size != frame_size:
        cropped = cropped.resize(frame_size, Image.LANCZOS)
    return cropped


def probe_video(path: Path) -> dict:
    if not path.is_file():
        raise ToolError(f"video not found: {path}")
    if shutil.which("ffprobe") is None or shutil.which("ffmpeg") is None:
        raise ToolError("ffmpeg and ffprobe are required but were not found on PATH")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,avg_frame_rate,r_frame_rate,nb_frames,duration",
         "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise ToolError(f"ffprobe failed for {path}: {(result.stderr or result.stdout).strip()[:400]}")
    try:
        data = json.loads(result.stdout)
        stream = data["streams"][0]
        duration = float(data.get("format", {}).get("duration") or stream.get("duration"))
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ToolError(f"could not read duration/size from {path}: {exc}") from exc
    if not duration or duration <= 0:
        raise ToolError(f"video has no usable duration: {path}")
    return {"duration": duration, "width": stream.get("width"), "height": stream.get("height")}


def extract_all_frames(video: Path, tmp_dir: Path) -> list[Path]:
    # One sequential decode, no seeking: seeking to the last frame's
    # timestamp returns nothing on this ffmpeg, and endpoints must be
    # the video's real first and last frames. -fps_mode passthrough
    # keeps every source frame (ffmpeg 9 dropped -vsync).
    pattern = tmp_dir / "frame_%04d.png"
    result = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(video),
         "-fps_mode", "passthrough", str(pattern)],
        capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise ToolError(
            f"ffmpeg could not decode frames from {video}: "
            f"{(result.stderr or '').strip()[:300]}")
    frames = [f for f in sorted(tmp_dir.glob("frame_*.png")) if f.stat().st_size > 0]
    if not frames:
        raise ToolError(f"ffmpeg decoded no frames from {video}")
    return frames


def pack(video: Path, seconds: float, out: Path, json_path: Path | None = None,
         fps: int = DEFAULT_FPS, frame_width: int = DEFAULT_FRAME_WIDTH,
         max_sheet_side: int = DEFAULT_MAX_SIDE, aspect: str = DEFAULT_ASPECT,
         impact: float | None = None) -> dict:
    """Pack `video` into `out` (PNG sheet) plus its JSON record; return the record."""
    video, out = Path(video), Path(out)
    if seconds <= 0:
        raise ToolError(f"--seconds must be positive: {seconds}")
    if fps < 1:
        raise ToolError(f"--fps must be positive: {fps}")
    if frame_width < MIN_FRAME_WIDTH:
        raise ToolError(f"--frame-width must be at least {MIN_FRAME_WIDTH}: {frame_width}")
    if max_sheet_side < 1:
        raise ToolError(f"--max-sheet-side must be positive: {max_sheet_side}")
    if impact is not None and not 0 < impact < 1:
        raise ToolError(f"--impact must be between 0 and 1: {impact}")
    ratio, aspect_label = parse_aspect(aspect)
    info = probe_video(video)
    frame_count = max(1, round(seconds * fps))
    frame_w, frame_h, columns, rows = choose_layout(
        frame_count, frame_width, ratio, max_sheet_side)
    playback = frame_count / fps
    if abs(playback - seconds) / seconds > 0.05:
        print(f"warning: playback {playback:.3f}s is more than 5% off the "
              f"{seconds}s target; `check` will fail it", file=sys.stderr)

    out.parent.mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGB", (columns * frame_w, rows * frame_h))
    with tempfile.TemporaryDirectory(prefix=".cutscene-sheet-", dir=str(out.parent)) as tmp:
        source_frames = extract_all_frames(video, Path(tmp))
        if len(source_frames) < frame_count:
            print(f"warning: source has {len(source_frames)} frames, sampling "
                  f"{frame_count} with repeats", file=sys.stderr)
        for index, source_index in enumerate(sample_indices(len(source_frames), frame_count)):
            with Image.open(source_frames[source_index]) as frame:
                cell = centre_crop(frame, ratio, (frame_w, frame_h))
            col, row = index % columns, index // columns
            sheet.paste(cell, (col * frame_w, row * frame_h))
    sheet.save(out)

    record = {
        "assetName": out.name,
        "aspect": aspect_label,
        "columns": columns,
        "fps": fps,
        "frameCount": frame_count,
        "frameSize": [frame_w, frame_h],
        "maxSheetSide": max_sheet_side,
        "playbackSeconds": playback,
        "rows": rows,
        "seconds": seconds,
        "sheetSize": [sheet.size[0], sheet.size[1]],
        "sourceDuration": info["duration"],
        "sourceSha256": sha256_file(video),
    }
    if impact is not None:
        record["impact"] = impact
    record_path = Path(json_path) if json_path is not None else out.with_suffix(".json")
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record


def check(sheet: Path, json_path: Path | None = None) -> list[str]:
    """Problems with a packed sheet + JSON; empty means the sheet verifies."""
    sheet = Path(sheet)
    if not sheet.is_file():
        return [f"{sheet}: sheet not found"]
    record_path = Path(json_path) if json_path is not None else sheet.with_suffix(".json")
    if not record_path.is_file():
        return [f"{record_path}: sheet JSON not found; pack writes it beside the sheet"]
    try:
        meta = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{record_path}: could not read sheet JSON: {exc}"]
    if not isinstance(meta, dict):
        return [f"{record_path}: sheet JSON must be an object"]

    probs = []
    frame_size = meta.get("frameSize")
    columns, frame_count = meta.get("columns"), meta.get("frameCount")
    fps, seconds = meta.get("fps"), meta.get("seconds")
    if not (isinstance(frame_size, list) and len(frame_size) == 2
            and all(isinstance(v, int) and v > 0 for v in frame_size)):
        probs.append(f"{record_path}: frameSize must be [width, height] of positive ints")
    for field, value in (("columns", columns), ("frameCount", frame_count),
                         ("fps", fps)):
        if not (isinstance(value, int) and value > 0):
            probs.append(f"{record_path}: {field} must be a positive int")
    if not (isinstance(seconds, (int, float)) and seconds > 0):
        probs.append(f"{record_path}: seconds must be positive")
    if not meta.get("assetName"):
        probs.append(f"{record_path}: assetName is missing")
    if not meta.get("sourceSha256"):
        probs.append(f"{record_path}: sourceSha256 is missing")
    if probs:
        return probs

    fw, fh = frame_size
    rows = math.ceil(frame_count / columns)
    if "rows" in meta and meta["rows"] != rows:
        probs.append(f"rows {meta['rows']} does not match frameCount/columns ({rows})")
    if "aspect" in meta:
        try:
            ratio, _ = parse_aspect(str(meta["aspect"]))
            if abs(fh - round(fw / ratio)) > 1:
                probs.append(f"frameSize {fw}x{fh} does not match aspect {meta['aspect']}")
        except ToolError as exc:
            probs.append(str(exc))
    try:
        with Image.open(sheet) as im:
            width, height = im.size
    except Exception as exc:  # unreadable image is a failed check, not a crash
        return probs + [f"{sheet}: could not read sheet image: {exc}"]
    if width != columns * fw:
        probs.append(f"sheet width {width} does not match columns*frameWidth "
                     f"({columns}x{fw}={columns * fw})")
    if height != rows * fh:
        probs.append(f"sheet height {height} does not match rows*frameHeight "
                     f"({rows}x{fh}={rows * fh} from frameCount {frame_count} and columns {columns})")
    if isinstance(meta.get("sheetSize"), list) and meta["sheetSize"] != [width, height]:
        probs.append(f"sheetSize in JSON {meta['sheetSize']} does not match the image {[width, height]}")
    max_side = meta.get("maxSheetSide")
    if isinstance(max_side, int) and max_side > 0 and (width > max_side or height > max_side):
        probs.append(f"sheet {width}x{height} exceeds maxSheetSide {max_side}")
    playback = frame_count / fps
    if abs(playback - seconds) / seconds > 0.05:
        probs.append(f"duration {playback:.3f}s (frameCount/fps) is more than 5% "
                     f"off seconds {seconds}s")
    return probs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack", help="pack a finished mp4 into a frame sheet PNG + JSON")
    p.add_argument("--video", required=True, type=Path, help="finished mp4 (e.g. from flow_omni_video.py)")
    p.add_argument("--seconds", required=True, type=float, help="target playback length in seconds")
    p.add_argument("--impact", type=float, default=None,
                   help="optional impact point as a fraction of the panel (e.g. 0.62); recorded in the JSON")
    p.add_argument("--fps", type=int, default=DEFAULT_FPS, help=f"playback fps (default {DEFAULT_FPS})")
    p.add_argument("--frame-width", type=int, default=DEFAULT_FRAME_WIDTH,
                   help=f"preferred frame width; steps down to fit the sheet limit (default {DEFAULT_FRAME_WIDTH})")
    p.add_argument("--max-sheet-side", type=int, default=DEFAULT_MAX_SIDE,
                   help=f"max sheet pixels per side (default {DEFAULT_MAX_SIDE})")
    p.add_argument("--aspect", default=DEFAULT_ASPECT, help=f"target aspect, centre-cropped (default {DEFAULT_ASPECT})")
    p.add_argument("--json", dest="json_path", type=Path, default=None,
                   help="JSON record path (default: beside the sheet, same stem)")
    p.add_argument("-o", "--out", required=True, type=Path, help="output sheet PNG")
    c = sub.add_parser("check", help="exit 1 unless a sheet + JSON verify (dimensions, frame count, duration)")
    c.add_argument("sheet", type=Path)
    c.add_argument("json", nargs="?", type=Path, default=None, help="sheet JSON (default: beside the sheet)")
    c.add_argument("--json", dest="json_flag", type=Path, default=None, help="sheet JSON (overrides the positional)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "pack":
            rec = pack(a.video, a.seconds, a.out, json_path=a.json_path, fps=a.fps,
                       frame_width=a.frame_width, max_sheet_side=a.max_sheet_side,
                       aspect=a.aspect, impact=a.impact)
            fw, fh = rec["frameSize"]
            print(f"sheet: {a.out} size: {rec['sheetSize'][0]}x{rec['sheetSize'][1]} "
                  f"frameSize: {fw}x{fh} columns: {rec['columns']} rows: {rec['rows']} "
                  f"frameCount: {rec['frameCount']} fps: {rec['fps']}")
            json_path = a.json_path if a.json_path is not None else a.out.with_suffix(".json")
            print(f"json: {json_path}")
            print("RESULT_JSON " + json.dumps(rec, sort_keys=True))
            return 0
        probs = check(a.sheet, json_path=a.json_flag or a.json)
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"pass": not probs, "problems": probs}))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())