"""Blender 3D blocky-character stage: renders acted shots directly via headless Blender + EEVEE.

Matches scenes.py's film() and look() interface. Each shot is hashed with its cast, style, and renderer source
so unchanged shots are reused from media/scenes/.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .. import store, toolbox
from . import ffmpeg

RENDER_DIR = Path(__file__).with_name("blender_render")
RENDER_PY = RENDER_DIR / "render.py"
FRAMES = 30
LOOKS = (0.08, 0.5, 0.92)


def _mark() -> str:
    """Changes when any Blender renderer source file changes."""
    digest = hashlib.sha256()
    for path in sorted(RENDER_DIR.glob("*.py")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def _blender() -> str:
    exe = shutil.which("blender")
    if not exe:
        raise store.Stop("Blender is not installed on this computer. Install Blender to render 3D story styles, or use \"style\": \"studio\".")
    return exe


def _act(shot: dict, cast: dict, style: str) -> dict:
    who = {row.get("is") for row in shot["scene"].get("who", [])}
    return {
        "style": style,
        "cast": {name: looks for name, looks in cast.items() if name in who},
        "seconds": shot["frames"] / FRAMES,
        "frames": shot["frames"],
        "scene": shot["scene"],
    }


def _acted(plan: dict, folder: Path) -> list[tuple[str, dict, dict]]:
    mark, style = _mark(), plan.get("style", "storybook-knit")
    out: list[tuple[str, dict, dict]] = []
    for count, shot in enumerate(plan["shots"], 1):
        if shot.get("scene"):
            act = _act(shot, plan.get("cast") or {}, style)
            blob = json.dumps(act, sort_keys=True)
            shot["file"] = folder / f"{hashlib.sha256((mark + blob).encode()).hexdigest()[:20]}.mp4"
            out.append((f"Shot {count}", shot, act))
    return out


def _run_job(blender: str, job_path: Path, timeout_s: int = 600) -> str:
    cmd = [blender, "-b", "--python-exit-code", "1", "--python", str(RENDER_PY), "--", str(job_path)]
    done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout_s, check=False)
    if done.returncode:
        tail = (done.stderr or done.stdout)[-1200:]
        raise store.Stop(f"Blender failed to render:\n{tail}")
    return done.stdout


def film(slug: str, plan: dict, folder: Path) -> None:
    """Render all uncached scene shots in plan to MP4 files in folder."""
    acted = _acted(plan, folder)
    todo = [row for row in acted if not row[1]["file"].is_file()]
    if not todo:
        return
    blender = _blender()
    folder.mkdir(parents=True, exist_ok=True)
    res_w, res_h = int(plan.get("render_width", 720)), int(plan.get("render_height", 1280))
    samples = int(plan.get("render_samples", 8))
    print(f"Rendering {len(todo)} shots in Blender ({plan.get('style')}, {res_w}x{res_h} -> 1080x1920, {samples} samples)...", flush=True)
    for where, shot, act in todo:
        start = time.monotonic()
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            tmp = Path(temp)
            frames_dir = tmp / "frames"
            frames_dir.mkdir()
            job = {**act, "mode": "film", "out_dir": str(frames_dir), "width": res_w, "height": res_h, "samples": samples}
            job_path = tmp / "job.json"
            job_path.write_text(json.dumps(job), encoding="utf-8")
            _run_job(blender, job_path, timeout_s=max(300, shot["frames"] * 12))
            clip = tmp / "clip.mp4"
            ffmpeg("-v", "error", "-y", "-framerate", str(FRAMES), "-i", str(frames_dir / "%05d.png"),
                   "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p",
                   "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-video_track_timescale", "30000",
                   "-frames:v", str(shot["frames"]), str(clip))
            shutil.move(str(clip), str(shot["file"]))
        print(f"  {where}: {shot['frames'] / FRAMES:.1f}s rendered in {time.monotonic() - start:.1f}s", flush=True)


def look(slug: str, plan: dict, folder: Path, sheet: Path) -> list[str]:
    """Render 3 key moments of every acted shot into a single contact sheet before full filming."""
    acted = _acted(plan, folder)
    if not acted:
        raise store.Stop("This plan has no \"scene\", so there is nothing to look at before the video is made.")
    blender = _blender()
    res_w, res_h = int(plan.get("look_width", 540)), int(plan.get("look_height", 960))
    samples = int(plan.get("look_samples", 8))
    wrong: list[str] = []
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp)
        for row_idx, (where, shot, act) in enumerate(acted):
            row_dir = home / f"row-{row_idx:03}"
            row_dir.mkdir()
            job = {**act, "mode": "look", "look_points": list(LOOKS), "out_dir": str(row_dir),
                   "width": res_w, "height": res_h, "samples": samples}
            job_path = home / f"job-{row_idx:03}.json"
            job_path.write_text(json.dumps(job), encoding="utf-8")
            _run_job(blender, job_path, timeout_s=240)
            for col in range(len(LOOKS)):
                src = row_dir / f"look-{col:02}.png"
                dst = home / f"look-{row_idx * len(LOOKS) + col:03}.png"
                if src.is_file():
                    shutil.copyfile(src, dst)
                else:
                    wrong.append(f"{where}: missing preview frame {col + 1}")
        wide = 2 if len(acted) > 3 else 1
        rows = -(-len(acted) // wide)
        ffmpeg("-v", "error", "-y", "-framerate", "1", "-i", "look-%03d.png",
               "-vf", f"scale=270:480,tile={wide * len(LOOKS)}x{rows}:padding=6",
               "-frames:v", "1", str(sheet.resolve()), folder=home)
    return wrong
