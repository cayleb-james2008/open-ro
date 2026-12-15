#!/usr/bin/env python3
"""Open-Ro High-FPS Pixel Animation & Living Environment Forge.

Two zero-jitter production routes (replaces jittery 12-24 cell ChatGPT sprite grids):
  1. `pixelfx`: renders any of 244 MIT-licensed procedural pixel-art VFX / animated props
     (slashes, beams, orbs, explosions, portals, weather, critters) via `patch-gg/pixelfx`,
     snaps to the target game's locked `palette.json`, and packs into Roblox <=1024x1024
     flipbook sheets + Luau SpriteClipSpec metadata (zero credits, zero AI drift).
  2. `flow-loop`: takes a crisp pixel-art keyframe (`world.png` or chroma-green Ultimate
     keyframe), calls `scripts/flow_omni_video.py` (`--start-image == --end-image` for a
     mathematically seamless looping living environment, or `--start-image` + `--end-image`
     for a 12-24 frame Sakuga Ultimate), extracts N frames via FFmpeg, palette-snaps each
     frame cleanly, and packs into **chained <=1024x1024 Roblox flipbook sheets** so frames
     NEVER shrink below crisp pixel resolution!
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image

OPENRO_ROOT = Path(__file__).resolve().parent.parent
FLOW_DRIVER = OPENRO_ROOT / "scripts" / "flow_omni_video.py"
FX_PIXELFX = Path.home() / ".skill-library/packs/agent-sprite-forge/generate2dsprite/scripts/fx_pixelfx.py"
DEFAULT_PIXELFX_DIR = Path.home() / "Work/tools/pixelfx"
ROBLOX_MAX_TEX = 1024


def pack_chained_sheets(
    frame_paths: list[Path],
    out_dir: Path,
    prefix: str,
    max_tex: int = ROBLOX_MAX_TEX,
    scale: int = 1,
    fps: float = 12.0,
) -> dict[str, Any]:
    """Pack frames into 1..K chained Roblox-safe <=1024x1024 PNG flipbook sheets."""
    if not frame_paths:
        raise ValueError("No frames provided to pack_chained_sheets")
    out_dir.mkdir(parents=True, exist_ok=True)
    imgs = [Image.open(p).convert("RGBA") for p in frame_paths]
    fw0, fh0 = imgs[0].size
    fw, fh = fw0 * scale, fh0 * scale
    if fw > max_tex or fh > max_tex:
        raise ValueError(f"Single frame {fw}x{fh} exceeds Roblox {max_tex}x{max_tex} texture cap")

    cols = max(1, max_tex // fw)
    rows = max(1, max_tex // fh)
    per_sheet = cols * rows
    sheets_meta: list[dict[str, Any]] = []
    frame_entries: list[dict[str, Any]] = []
    dur = round(1.0 / max(1.0, fps), 4)

    for sheet_idx in range(math.ceil(len(imgs) / per_sheet)):
        chunk = imgs[sheet_idx * per_sheet : (sheet_idx + 1) * per_sheet]
        used_cols = min(cols, len(chunk))
        used_rows = math.ceil(len(chunk) / used_cols)
        sw, sh = used_cols * fw, used_rows * fh
        canvas = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        for local_i, im in enumerate(chunk):
            r, c = divmod(local_i, used_cols)
            scaled = im.resize((fw, fh), Image.Resampling.NEAREST) if scale != 1 else im
            canvas.paste(scaled, (c * fw, r * fh))
            frame_entries.append({
                "index": sheet_idx * per_sheet + local_i + 1,
                "sheetIndex": sheet_idx + 1,
                "offset": [c * fw, r * fh],
                "size": [fw, fh],
                "duration": dur,
            })
        sheet_name = f"{prefix}_s{sheet_idx + 1}.png"
        sheet_path = out_dir / sheet_name
        canvas.save(sheet_path)
        sheets_meta.append({
            "sheetIndex": sheet_idx + 1,
            "file": sheet_name,
            "sheetSize": [sw, sh],
            "frameCount": len(chunk),
        })

    manifest = {
        "schema": "openro.flipbook_chain.v1",
        "prefix": prefix,
        "frameSize": [fw, fh],
        "fps": fps,
        "totalFrames": len(imgs),
        "sheetCount": len(sheets_meta),
        "sheets": sheets_meta,
        "frames": frame_entries,
    }
    (out_dir / f"{prefix}_atlas.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def extract_and_snap_video_frames(
    video_path: Path,
    out_dir: Path,
    frame_count: int = 16,
    target_w: int = 512,
    target_h: int = 288,
    colors: int = 96,
    palette_json: Path | None = None,
) -> list[Path]:
    """Extract evenly spaced frames from a Flow MP4 and snap cleanly to crisp pixel art."""
    raw_dir = out_dir / "raw_frames"
    raw_dir.mkdir(parents=True, exist_ok=True)
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
    ], text=True).strip()
    dur = max(0.5, float(probe))
    fps = frame_count / dur
    subprocess.run([
        "ffmpeg", "-y", "-i", str(video_path),
        "-vf", f"fps={fps:.4f},scale={target_w}:{target_h}:flags=lanczos",
        "-frames:v", str(frame_count),
        str(raw_dir / "f_%03d.png"),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    pal_img = None
    if palette_json and palette_json.is_file():
        pdata = json.loads(palette_json.read_text())
        hexes = pdata if isinstance(pdata, list) else (pdata.get("colors") or pdata.get("palette") or [])
        rgb_flat: list[int] = []
        for hx in hexes[:256]:
            s = str(hx).lstrip("#")
            if len(s) >= 6:
                rgb_flat.extend([int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)])
        if rgb_flat:
            rgb_flat.extend([0] * (768 - len(rgb_flat)))
            pal_img = Image.new("P", (1, 1))
            pal_img.putpalette(rgb_flat[:768])

    snap_dir = out_dir / "snapped_frames"
    snap_dir.mkdir(parents=True, exist_ok=True)
    snapped: list[Path] = []
    for fp in sorted(raw_dir.glob("f_*.png")):
        im = Image.open(fp).convert("RGB")
        if pal_img is not None:
            q = im.quantize(palette=pal_img, dither=Image.Dither.NONE).convert("RGBA")
        else:
            q = im.quantize(colors=colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).convert("RGBA")
        dst = snap_dir / fp.name
        q.save(dst)
        snapped.append(dst)
    return snapped


def effect_edge_clips(frames: list[Path], margin: int = 2) -> list[int]:
    """Frame numbers where the effect comes within `margin` px of its canvas edge: a slash,
    burst or beam cut off there shows a hard straight edge in game."""
    import numpy as np  # local: the rest of this script runs without numpy
    hits = []
    for i, fp in enumerate(frames, 1):
        a = np.array(Image.open(fp).convert("RGBA"))[..., 3] > 127
        if not a.any():
            continue
        ys, xs = np.nonzero(a)
        h, w = a.shape
        if min(xs.min(), w - 1 - xs.max(), ys.min(), h - 1 - ys.max()) < margin:
            hits.append(i)
    return hits


def cmd_pixelfx(args: argparse.Namespace) -> int:
    env = os.environ.copy()
    env["PIXELFX_DIR"] = str(Path(args.pixelfx_dir or DEFAULT_PIXELFX_DIR).expanduser())
    if args.action == "check":
        return subprocess.run(["python3", str(FX_PIXELFX), "check"], env=env).returncode
    if args.action == "list":
        cmd = ["python3", str(FX_PIXELFX), "list"]
        if args.filter:
            cmd.extend(args.filter)
        return subprocess.run(cmd, env=env).returncode
    if args.action == "render":
        out_dir = Path(args.output_dir).expanduser()
        cmd = ["python3", str(FX_PIXELFX), "render", "--id", args.id, "--output-dir", str(out_dir)]
        if args.ramp:
            cmd.extend(["--ramp", args.ramp])
        if args.snap:
            cmd.extend(["--snap", str(args.snap)])
        rc = subprocess.run(cmd, env=env).returncode
        if rc != 0:
            return rc
        frames = sorted((out_dir / "frames").glob("*.png"))
        clipped = effect_edge_clips(frames)
        if clipped:
            print(json.dumps({"ok": False, "problem": f"the effect reaches its canvas edge at frames {clipped} "
                              "(cut off in game); render it on a bigger canvas or a smaller effect size"}))
            return 1
        if frames and args.pack_roblox:
            if args.max_frames and len(frames) > args.max_frames:
                step = len(frames) / args.max_frames
                frames = [frames[min(len(frames) - 1, int(round(i * step)))] for i in range(args.max_frames)]
            fw, fh = Image.open(frames[0]).size
            # Default to 1x-2x crisp pixel scale (Roblox ResampleMode.Pixelated scales losslessly!)
            # targeting 1-2 clean <=1024x1024 sheets instead of exploding into 30+ sheets.
            scale = args.scale or (2 if (fw * 2 <= 256 and fh * 2 <= 256) else 1)
            manifest = pack_chained_sheets(frames, out_dir / "roblox_sheets", args.id.replace("/", "_"), scale=scale, fps=args.fps)
            print(json.dumps({"ok": True, "sheets": manifest["sheetCount"], "totalFrames": manifest["totalFrames"], "frameSize": manifest["frameSize"]}))
        return 0
    return 2


def cmd_flow_loop(args: argparse.Namespace) -> int:
    out_dir = Path(args.output_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4 = Path(args.video) if args.video else (out_dir / "flow_loop.mp4")
    if not args.video:
        end_img = args.end_image or args.start_image
        cmd = [
            "python3", str(FLOW_DRIVER), args.prompt,
            "-o", str(mp4), "--mode", "frames",
            "--start-image", str(args.start_image),
            "--end-image", str(end_img),
            "--model", args.model, "--aspect", args.aspect, "--resolution", "720p",
        ]
        if args.dry_run:
            cmd.append("--dry-run")
        rc = subprocess.run(cmd).returncode
        if rc != 0 or args.dry_run:
            return rc
    frames = extract_and_snap_video_frames(
        mp4, out_dir, frame_count=args.frames,
        target_w=args.width, target_h=args.height,
        colors=args.colors, palette_json=Path(args.palette) if args.palette else None,
    )
    manifest = pack_chained_sheets(frames, out_dir / "roblox_sheets", args.prefix, scale=args.scale, fps=args.fps)
    print(json.dumps({"ok": True, "sheets": manifest["sheetCount"], "totalFrames": manifest["totalFrames"], "frameSize": manifest["frameSize"]}, indent=2))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="route", required=True)

    pf = sub.add_parser("pixelfx", help="MIT procedural 16-32 frame pixel-art VFX route (zero credits)")
    pf.add_argument("action", choices=["check", "list", "render"])
    pf.add_argument("filter", nargs="*")
    pf.add_argument("--id", help="Effect id e.g. arcane/arcane-orb")
    pf.add_argument("--ramp", help="Comma-separated dark-to-light hex color ramp")
    pf.add_argument("--snap", help="Target game palette.json")
    pf.add_argument("--output-dir", default=str(Path.home() / "Work" / "scratch" / "pixelfx-out"))
    pf.add_argument("--pixelfx-dir", default=None)
    pf.add_argument("--pack-roblox", action="store_true")
    pf.add_argument("--scale", type=int, default=0)
    pf.add_argument("--max-frames", type=int, default=16)
    pf.add_argument("--fps", type=float, default=16.0)

    fl = sub.add_parser("flow-loop", help="Google Flow seamless loop / 24f Ultimate -> chained Roblox flipbook sheets")
    fl.add_argument("--prompt", default="Subtle looping pixel art animation, no camera movement")
    fl.add_argument("--start-image", help="Start keyframe PNG")
    fl.add_argument("--end-image", help="End keyframe PNG (omit to use start-image for seamless loop)")
    fl.add_argument("--video", help="Use an existing MP4 instead of generating via Flow")
    fl.add_argument("--output-dir", required=True)
    fl.add_argument("--prefix", default="loop_fx")
    fl.add_argument("--frames", type=int, default=16)
    fl.add_argument("--width", type=int, default=512)
    fl.add_argument("--height", type=int, default=288)
    fl.add_argument("--scale", type=int, default=1)
    fl.add_argument("--colors", type=int, default=96)
    fl.add_argument("--palette", default=None)
    fl.add_argument("--fps", type=float, default=12.0)
    fl.add_argument("--model", default="omni")
    fl.add_argument("--aspect", default="16:9")
    fl.add_argument("--dry-run", action="store_true")

    args = p.parse_args()
    if args.route == "pixelfx":
        return cmd_pixelfx(args)
    return cmd_flow_loop(args)


if __name__ == "__main__":
    raise SystemExit(main())