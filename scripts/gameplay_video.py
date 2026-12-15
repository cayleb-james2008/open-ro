#!/usr/bin/env python3
"""Gameplay video helper for Roblox Home and game-page videos.

    record  capture a playtest on an X display (ffmpeg x11grab)
    cut     trim segments out of a recording and join them: no audio, no overlays
    check   validate a file against the Roblox limits and print the content rules

Rules this enforces (Roblox video guidelines and the 2026-08-31 Home announcement, read 2026-12-09):
  * real, current in-game footage that shows the core loop in the first seconds
  * no cinematic trailers, dramatized gameplay or graphics enhanced beyond what a player sees
  * no real-life footage, voiceovers, narration, voice chat or music with lyrics
  * text overlays only to describe gameplay, never advertisements or claims
  * mp4 or mov, at most 30 MB, 6 to 60 seconds, at most 4096x2160, landscape preferred
  * three uploads a month per experience; upload in Creator Hub > Configure > Places > Videos
This tool never adds text, music or effects. It only records, trims and checks.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

MAX_BYTES = 30 * 1024 * 1024
MIN_SECONDS = 6.0
MAX_SECONDS = 60.0
MAX_WIDTH = 4096
MAX_HEIGHT = 2160
MIN_UNIQUE_FPS = 18.0
ALLOWED_CONTAINERS = {"mov,mp4,m4a,3gp,3g2,mj2", "mp4", "mov"}
RECORD_GRACE_SECS = 120  # record runs ffmpeg -t <seconds>; allow this much past it before giving up
CUT_TIMEOUT_SECS = 120
PROBE_TIMEOUT_SECS = 30

RULES = [
    "real, current in-game footage; the core loop is obvious in the first seconds",
    "no cinematic trailer, dramatized gameplay or graphics enhanced beyond what a player sees",
    "no real-life footage, voiceover, narration, voice chat or music with lyrics",
    "text overlays only to describe gameplay, never an advertisement or a claim",
    "nothing shown that is not in the game today",
]


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("ffmpeg is not installed")
    return exe


def _ffprobe() -> str:
    exe = shutil.which("ffprobe")
    if not exe:
        raise SystemExit("ffprobe is not installed")
    return exe


def _run(cmd: list[str], timeout: float) -> None:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"command timed out after {timeout:.0f}s: {' '.join(cmd[:6])} ...")
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr[-2000:])
        raise SystemExit(f"command failed: {' '.join(cmd[:6])} ...")


def cmd_record(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        _ffmpeg(), "-y", "-f", "x11grab", "-framerate", str(args.fps),
        "-video_size", f"{args.width}x{args.height}", "-i", args.display,
        "-t", str(args.seconds), "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out),
    ]
    if args.dry_run:
        print(" ".join(cmd))
        return 0
    _run(cmd, timeout=args.seconds + RECORD_GRACE_SECS)
    print(f"recorded {args.seconds}s of {args.display} to {out}")
    return 0


def _parse_segments(raw: str) -> list[tuple[float, float]]:
    segments: list[tuple[float, float]] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" not in part:
            raise SystemExit(f"segment {part!r} must look like START-END in seconds")
        start_s, end_s = part.split("-", 1)
        start, end = float(start_s), float(end_s)
        if end <= start:
            raise SystemExit(f"segment {part!r} ends before it starts")
        segments.append((start, end))
    if not segments:
        raise SystemExit("no segments given")
    return segments


def cmd_cut(args: argparse.Namespace) -> int:
    segments = _parse_segments(args.segments)
    total = sum(end - start for start, end in segments)
    if total > MAX_SECONDS:
        raise SystemExit(f"segments total {total:.1f}s, over the {MAX_SECONDS:.0f}s limit")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = []
    labels = []
    for i, (start, end) in enumerate(segments):
        parts.append(f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS[v{i}]")
        labels.append(f"[v{i}]")
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(segments)}:v=1:a=0[out]"
    cmd = [
        _ffmpeg(), "-y", "-i", str(args.input), "-filter_complex", graph,
        "-map", "[out]", "-an", "-c:v", "libx264", "-preset", "medium",
        "-crf", str(args.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out),
    ]
    if args.dry_run:
        print(" ".join(cmd))
        return 0
    _run(cmd, timeout=CUT_TIMEOUT_SECS)
    print(f"cut {len(segments)} segment(s), {total:.1f}s, to {out} (no audio, no overlays)")
    return 0


def probe(path: Path) -> dict:
    try:
        proc = subprocess.run(
            [_ffprobe(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=PROBE_TIMEOUT_SECS,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(f"ffprobe timed out after {PROBE_TIMEOUT_SECS}s reading {path}")
    if proc.returncode != 0:
        raise SystemExit(f"ffprobe could not read {path}: {proc.stderr.strip()[:400]}")
    return json.loads(proc.stdout)


def measure_unique_fps(path: Path, duration: float) -> dict[str, float | int]:
    """Count non-duplicate frames via ffmpeg mpdecimate to catch padded low-FPS captures (e.g. 2-3 FPS in 30fps)."""
    if duration <= 0:
        return {"unique_frames": 0, "unique_fps": 0.0}
    try:
        proc = subprocess.run(
            [_ffmpeg(), "-i", str(path), "-vf", "mpdecimate=hi=64*12:lo=64*5:frac=0.33", "-f", "null", "-"],
            capture_output=True, text=True, timeout=PROBE_TIMEOUT_SECS,
        )
    except subprocess.TimeoutExpired:
        raise SystemExit(f"ffmpeg mpdecimate timed out after {PROBE_TIMEOUT_SECS}s reading {path}")
    if proc.returncode != 0:
        raise SystemExit(f"ffmpeg mpdecimate failed on {path}: {(proc.stderr or '')[-400:]}")
    matches = re.findall(r"frame=\s*(\d+)", (proc.stderr or "") + "\n" + (proc.stdout or ""))
    unique_frames = int(matches[-1]) if matches else 0
    return {"unique_frames": unique_frames, "unique_fps": round(unique_frames / duration, 2)}


def cmd_check(args: argparse.Namespace) -> int:
    path = Path(args.input)
    if not path.exists():
        raise SystemExit(f"{path} does not exist")
    info = probe(path)
    fmt = info.get("format", {})
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    problems: list[str] = []
    notes: list[str] = []

    size = int(fmt.get("size", 0))
    duration = float(fmt.get("duration", 0) or 0)
    container = fmt.get("format_name", "")
    if not any(name in container for name in ALLOWED_CONTAINERS):
        problems.append(f"container {container!r} is not mp4 or mov")
    if size > MAX_BYTES:
        problems.append(f"size {size / 1e6:.1f} MB is over the 30 MB limit")
    if duration < MIN_SECONDS:
        problems.append(f"duration {duration:.1f}s is under {MIN_SECONDS:.0f}s")
    if duration > MAX_SECONDS:
        problems.append(f"duration {duration:.1f}s is over {MAX_SECONDS:.0f}s")
    if video is None:
        problems.append("no video stream")
    else:
        width = int(video.get("width", 0))
        height = int(video.get("height", 0))
        if width > MAX_WIDTH or height > MAX_HEIGHT:
            problems.append(f"resolution {width}x{height} is over {MAX_WIDTH}x{MAX_HEIGHT}")
        if height > width:
            notes.append(f"{width}x{height} is portrait; landscape is preferred")
        min_ufps = float(getattr(args, "min_unique_fps", MIN_UNIQUE_FPS))
        if min_ufps > 0 and duration > 0:
            ufps = measure_unique_fps(path, duration)
            notes.append(f"unique_frames={ufps['unique_frames']} unique_fps={ufps['unique_fps']}")
            if float(ufps["unique_fps"]) < min_ufps:
                problems.append(
                    f"real unique FPS {ufps['unique_fps']:.2f} ({ufps['unique_frames']} frames/{duration:.1f}s) "
                    f"is below {min_ufps:.1f} minimum (software Xvfb stutter? Re-record via GPU-accelerated Sober)"
                )
    if audio:
        notes.append("there is an audio track: no voiceover, narration, voice chat or music with lyrics")

    print(f"{path}: {duration:.1f}s, {size / 1e6:.1f} MB, {container}")
    if video is not None:
        print(f"video {video.get('codec_name')} {video.get('width')}x{video.get('height')} "
              f"at {video.get('avg_frame_rate')}")
    for note in notes:
        print(f"note: {note}")
    for rule in RULES:
        print(f"rule: {rule}")
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print("PASS: fits the Roblox limits. Uploading still needs the owner's go.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    rec = sub.add_parser("record", help="capture a playtest on an X display")
    rec.add_argument("--display", default=":99")
    rec.add_argument("--width", type=int, default=1920)
    rec.add_argument("--height", type=int, default=1080)
    rec.add_argument("--fps", type=int, default=30)
    rec.add_argument("--seconds", type=float, default=30.0)
    rec.add_argument("--crf", type=int, default=20)
    rec.add_argument("--out", required=True)
    rec.add_argument("--dry-run", action="store_true")
    rec.set_defaults(func=cmd_record)

    cut = sub.add_parser("cut", help="trim segments and join them without audio or overlays")
    cut.add_argument("--input", required=True)
    cut.add_argument("--segments", required=True, help="START-END seconds, comma separated")
    cut.add_argument("--crf", type=int, default=20)
    cut.add_argument("--out", required=True)
    cut.add_argument("--dry-run", action="store_true")
    cut.set_defaults(func=cmd_cut)

    chk = sub.add_parser("check", help="validate a file against the Roblox limits and real unique FPS")
    chk.add_argument("input")
    chk.add_argument("--min-unique-fps", type=float, default=MIN_UNIQUE_FPS, help="Fail if real unique FPS via mpdecimate is below this floor (default 18.0)")
    chk.set_defaults(func=cmd_check)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
