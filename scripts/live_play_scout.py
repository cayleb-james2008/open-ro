#!/usr/bin/env python3
"""Live-play reference scout via isolated Flatpak Sober (headless Sway + Xwayland + XTest + grim).

Playtests live Roblox niche reference games inside a strictly isolated headless Sway
compositor (never desktop `:0`, never Studio `:99`), drives synthetic WASD/mouse/hold
inputs via XTest (`python-xlib`), records continuous 1080p video (`grim -t ppm -` piped
into `capped ffmpeg`) + PipeWire audio, logs timestamped progression (`session_log.jsonl`),
and slices key moment clips + `bar_check.py`-compatible frame folders.

Examples:
    python3 scripts/live_play_scout.py --place-id 111605641107400 --slug melt-steal-egg --duration-minutes 60
    python3 scripts/live_play_scout.py --place-id 111605641107400 --slug melt-steal-egg --dry-run
    python3 scripts/live_play_scout.py slice-moments --video full_capture.mp4 --log session_log.jsonl --out moments
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import player_panel  # noqa: E402
from sober_launch import (  # noqa: E402,F401 - re-exported: callers and tests use these names from here
    CAPPED_BIN,
    CAPTURE_FPS,
    FORBIDDEN_DISPLAYS,
    HEIGHT,
    WIDTH,
    assert_no_personal_sober,
    assert_safe_display,
    build_ffmpeg_command,
    desktop_shows_sober,
    pactl,
)
from sober_rig import SCRATCH_ROOT, IsolatedSoberRig  # noqa: E402,F401

DEFAULT_OUT_ROOT = Path.home() / "Work" / "vault" / "references" / "live-play"
MOMENT_TAGS = ("0s_spawn", "first_grab", "first_upgrade", "minigame", "rare_reveal", "shop")
COVERAGE_AREAS = ("spawn_map", "models_3d", "ui_layouts", "shops_economy", "loop_animations", "audio")
# Words Roblox's purchase prompts show. proposed(claude, 2026-12-16): the scout never buys anything.
PURCHASE = re.compile(r"buy item|after (this )?transaction|confirm purchase|buy robux|your balance|purchase now|"
                      r"get robux|robux balance|buy now for|insufficient robux", re.I)

KEYSYMS = {
    "w": 0x0077,
    "a": 0x0061,
    "s": 0x0073,
    "d": 0x0064,
    "e": 0x0065,
    "q": 0x0071,
    "space": 0x0020,
    "shift": 0xFFE1,
    "1": 0x0031,
    "2": 0x0032,
    "3": 0x0033,
    "4": 0x0034,
    "escape": 0xFF1B,
}


def screen_words(frame: Path) -> list[tuple[str, int, int, int, int]] | None:
    """(word, left, top, width, height) of the text on a frame, or None when it could not be read."""
    try:
        res = subprocess.run(["tesseract", str(frame), "stdout", "--psm", "11", "tsv"], capture_output=True,
                             text=True, check=False, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode:
        return None
    rows = (line.split("\t") for line in res.stdout.splitlines()[1:])
    return [(c[11], int(c[6]), int(c[7]), int(c[8]), int(c[9])) for c in rows if len(c) >= 12 and c[11].strip()]


def safe_click(action: dict[str, Any], words: list[tuple[str, int, int, int, int]] | None,
               *, width: int = WIDTH, height: int = HEIGHT) -> dict[str, Any]:
    """The action, unless it would click while a purchase prompt is up: then its Cancel button, or nothing."""
    if "click" not in action and "hold_click" not in action:
        return action
    if words is None:
        return {"wait": 2.0}
    if not PURCHASE.search(" ".join(word[0] for word in words)):
        return action
    print("live_play_scout: a purchase prompt is up, not clicking it", flush=True)
    for word, x, y, w, h in words:
        if word.strip(".:!").lower() == "cancel":
            return {"click": [(x + w / 2) / width, (y + h / 2) / height]}
    return {"wait": 2.0}


def scout_prompt(elapsed_s: float, history: list[dict[str, Any]], goal: str) -> str:
    """Build the vision-scout prompt requesting structured progression, chase telemetry, and one action."""
    recent = [
        {"t": round(h["elapsed_s"], 1), "see": h.get("see", ""), "action": h.get("action", {})}
        for h in history[-5:]
    ]
    return (
        f"You are an expert Roblox game-feel & systems scout playing at t={elapsed_s:.1f}s.\n"
        f"Research goal: {goal}\n"
        f"Recent turns: {json.dumps(recent)}\n\n"
        "Study ONLY the attached 1920x1080 screenshot and return ONE valid JSON object:\n"
        "{\n"
        '  "see": "<short summary of zone, target, prompts, HUD>",\n'
        '  "currency": "<exact visible cash/gems string or empty>",\n'
        '  "upgrades": ["<visible upgrade or shop tier>"],\n'
        '  "unlocks": ["<unlocked item/egg/zone>"],\n'
        '  "moment_tag": "<one of 0s_spawn|first_grab|first_upgrade|minigame|rare_reveal|shop or empty>",\n'
        '  "covered_areas": ["<any newly observed area from spawn_map|models_3d|ui_layouts|shops_economy|loop_animations|audio>"],\n'
        '  "grabbed_prize": <true if carrying prize OR alert/chase just started, else false>,\n'
        '  "guardian_alert": {"detected": <bool>, "wake_delay_s": <number or null>, '
        '"chase_speed_note": "<faster/slower/matched vs starter>", "boot_threshold": "<observed speed/tier note>"},\n'
        '  "feel_note": "<concise tactile feel note: pacing, prompt clarity, audio/VFX/UI>",\n'
        '  "action": <ONE of {"move":"w|a|s|d","sec":1.5} | {"click":[x,y]} | '
        '{"hold_click":[x,y,sec]} | {"hold_key":"e","sec":1.2} | '
        '{"tap":"1|2|space|e"} | {"look_drag":[dx,dy]} | {"escape_base":true,"sec":3.0} | {"wait":1.5}>\n'
        "}\n"
        "Play naturally across UI screens, shops, index, map zones, 3D models, animations, and economy. "
        'If a chase/grab beat happens, bolt back via {"escape_base": true, "sec": 3.0}; do not stall if a twitch chase cannot be cleared.'
    )


def sanitize_scout_reply(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize model JSON output and clamp action bounds safely."""
    data = raw if isinstance(raw, dict) else {}
    num = lambda v, lo, hi: max(lo, min(hi, float(v)))  # noqa: E731
    raw_act = data.get("action") if isinstance(data.get("action"), dict) else {}

    grabbed = bool(data.get("grabbed_prize", False))
    guardian = data.get("guardian_alert") if isinstance(data.get("guardian_alert"), dict) else {}
    guardian_detected = bool(guardian.get("detected", False))

    act: dict[str, Any] = {"wait": 1.5}
    try:
        if raw_act.get("escape_base") or grabbed or guardian_detected:
            act = {"escape_base": True, "sec": num(raw_act.get("sec", 3.0), 0.5, 6.0)}
        elif raw_act.get("hold_click") and len(raw_act["hold_click"]) >= 3:
            x, y, sec = raw_act["hold_click"][:3]
            act = {"hold_click": [num(x, 0.0, 1.0), num(y, 0.0, 1.0), num(sec, 0.2, 6.0)]}
        elif raw_act.get("click") and len(raw_act["click"]) >= 2:
            x, y = raw_act["click"][:2]
            act = {"click": [num(x, 0.0, 1.0), num(y, 0.0, 1.0)]}
        elif str(raw_act.get("move", "")).lower() in {"w", "a", "s", "d"}:
            act = {"move": str(raw_act["move"]).lower(), "sec": num(raw_act.get("sec", 1.5), 0.2, 5.0)}
        elif raw_act.get("hold_key") and str(raw_act["hold_key"]).lower() in KEYSYMS:
            act = {"hold_key": str(raw_act["hold_key"]).lower(), "sec": num(raw_act.get("sec", 1.2), 0.2, 4.0)}
        elif str(raw_act.get("tap", "")).lower() in KEYSYMS:
            act = {"tap": str(raw_act["tap"]).lower()}
        elif raw_act.get("look_drag") and len(raw_act["look_drag"]) >= 2:
            dx, dy = raw_act["look_drag"][:2]
            act = {"look_drag": [int(num(dx, -600, 600)), int(num(dy, -300, 300))]}
        elif raw_act.get("wait") is not None:
            act = {"wait": num(raw_act["wait"], 0.2, 6.0)}
    except (TypeError, ValueError):
        act = {"wait": 1.5}

    tag = str(data.get("moment_tag", "")).strip()
    if tag not in MOMENT_TAGS:
        tag = ""

    covered = [str(a).strip() for a in (data.get("covered_areas") or []) if str(a).strip() in COVERAGE_AREAS]

    return {
        "see": str(data.get("see", "")).strip()[:240],
        "currency": str(data.get("currency", "")).strip()[:80],
        "upgrades": [str(u)[:80] for u in (data.get("upgrades") or []) if str(u).strip()][:8],
        "unlocks": [str(u)[:80] for u in (data.get("unlocks") or []) if str(u).strip()][:8],
        "moment_tag": tag,
        "covered_areas": covered,
        "grabbed_prize": grabbed,
        "guardian_alert": {
            "detected": guardian_detected,
            "wake_delay_s": guardian.get("wake_delay_s"),
            "chase_speed_note": str(guardian.get("chase_speed_note", "")).strip()[:120],
            "boot_threshold": str(guardian.get("boot_threshold", "")).strip()[:120],
        },
        "feel_note": str(data.get("feel_note", "")).strip()[:240],
        "action": act,
    }


def missing_coverage(entries: list[dict[str, Any]]) -> list[str]:
    """Return full-game coverage areas still remaining before goal-driven stop."""
    seen: set[str] = set()
    for e in entries:
        for area in e.get("covered_areas") or []:
            if area in COVERAGE_AREAS:
                seen.add(area)
    return [a for a in COVERAGE_AREAS if a not in seen]


def detect_twitch_chase(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Detect real-time chase resets exceeding 2-4s LLM loop latency (never misclassify as game bug).

    Flags only the specific twitch beat with `needs_youtube_clip_ref: true` so the scout
    continues covering UI/shops/map/3D/animations/audio naturally.
    """
    reset_markers = ("spawn", "reset", "respawn", "home pad", "died", "caught", "cooked", "go to the egg")
    chase_resets: list[float] = []
    for idx, entry in enumerate(entries):
        is_chase = bool(
            entry.get("grabbed_prize")
            or (entry.get("guardian_alert") or {}).get("detected")
            or entry.get("action", {}).get("escape_base")
        )
        if not is_chase:
            continue
        for nxt in entries[idx + 1 : idx + 3]:
            see_l = str(nxt.get("see", "")).lower()
            if any(m in see_l for m in reset_markers) and not nxt.get("unlocks"):
                chase_resets.append(float(entry.get("elapsed_s", 0.0)))
                break
    if len(chase_resets) >= 2:
        return {
            "classification": "twitch_chase_mechanic",
            "needs_youtube_clip_ref": True,
            "youtube_clip_beat": "guardian_chase_escape",
            "chase_reset_count": len(chase_resets),
            "timestamps_s": chase_resets,
            "note": (
                "Repeated pickup->reset cycles exceed 2-4s vision-loop latency; NOT a broken game. "
                "Skip macro hacks, keep playing UI/shops/map/3D/audio in Sober, and supply a targeted "
                "YouTube clip via `merge-youtube-beat` for this chase beat only."
            ),
        }
    return None


def _x11_key_hold(dpy, xtest, sym: int, sec: float) -> None:
    kc = dpy.keysym_to_keycode(sym)
    if not kc:
        return
    xtest.fake_input(dpy, 2, kc)  # X.KeyPress
    dpy.sync()
    time.sleep(max(0.05, sec))
    xtest.fake_input(dpy, 3, kc)  # X.KeyRelease
    dpy.sync()


def execute_xtest_action(display_str: str, action: dict[str, Any], *, width: int = WIDTH, height: int = HEIGHT) -> None:
    """Execute one sanitized action inside the isolated Xwayland display via XTest."""
    from Xlib import X, display as xdisplay  # noqa: PLC0415
    from Xlib.ext import xtest  # noqa: PLC0415

    assert_safe_display(display_str)
    dpy = xdisplay.Display(display_str)
    try:
        root = dpy.screen().root
        if action.get("escape_base"):
            # Normal-player immediate retreat back toward base.
            _x11_key_hold(dpy, xtest, KEYSYMS["s"], float(action.get("sec", 3.0)))
        elif "move" in action:
            _x11_key_hold(dpy, xtest, KEYSYMS[action["move"]], float(action.get("sec", 1.5)))
        elif "hold_key" in action:
            _x11_key_hold(dpy, xtest, KEYSYMS[action["hold_key"]], float(action.get("sec", 1.2)))
        elif "tap" in action:
            _x11_key_hold(dpy, xtest, KEYSYMS[action["tap"]], 0.08)
        elif "click" in action:
            px = max(1, min(width - 2, int(action["click"][0] * width)))
            py = max(1, min(height - 2, int(action["click"][1] * height)))
            root.warp_pointer(px, py)
            dpy.sync()
            time.sleep(0.05)
            xtest.fake_input(dpy, X.ButtonPress, 1)
            dpy.sync()
            time.sleep(0.08)
            xtest.fake_input(dpy, X.ButtonRelease, 1)
            dpy.sync()
        elif "hold_click" in action:
            px = max(1, min(width - 2, int(action["hold_click"][0] * width)))
            py = max(1, min(height - 2, int(action["hold_click"][1] * height)))
            sec = float(action["hold_click"][2])
            root.warp_pointer(px, py)
            dpy.sync()
            time.sleep(0.05)
            xtest.fake_input(dpy, X.ButtonPress, 1)
            dpy.sync()
            time.sleep(max(0.1, sec))
            xtest.fake_input(dpy, X.ButtonRelease, 1)
            dpy.sync()
        elif "look_drag" in action:
            dx, dy = int(action["look_drag"][0]), int(action["look_drag"][1])
            cx, cy = width // 2, height // 2
            root.warp_pointer(cx, cy)
            dpy.sync()
            xtest.fake_input(dpy, X.ButtonPress, 3)
            dpy.sync()
            steps = 8
            for i in range(1, steps + 1):
                root.warp_pointer(cx + (dx * i) // steps, cy + (dy * i) // steps)
                dpy.sync()
                time.sleep(0.02)
            xtest.fake_input(dpy, X.ButtonRelease, 3)
            dpy.sync()
        else:
            time.sleep(float(action.get("wait", 1.5)))
    finally:
        dpy.close()


def make_contact_sheet(frames: list[Path], dest: Path, labels: list[str] | None = None, cols: int = 3) -> Path:
    """Build a crisp RGB PNG contact sheet (never GIF) for vision grading or review."""
    if not frames:
        raise ValueError("Cannot build contact sheet from empty frame list.")
    tile_w, tile_h = 640, 360
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (16, 18, 24))
    draw = ImageDraw.Draw(sheet)
    for idx, fpath in enumerate(frames):
        with Image.open(fpath) as im:
            tile = im.convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        x0, y0 = (idx % cols) * tile_w, (idx // cols) * tile_h
        sheet.paste(tile, (x0, y0))
        label = (labels[idx] if labels and idx < len(labels) else fpath.stem)[:42]
        draw.rectangle((x0 + 8, y0 + 8, x0 + 280, y0 + 32), fill=(12, 14, 20))
        draw.text((x0 + 14, y0 + 13), label, fill=(245, 245, 245))
    dest.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dest)
    return dest


def slice_moments(
    video_path: Path,
    log_path: Path,
    moments_dir: Path,
    *,
    window_pre_s: float = 2.0,
    window_dur_s: float = 6.0,
    extract_fps: int = 10,
    use_capped: bool = True,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> dict[str, Any]:
    """Slice tagged moments from `full_capture.mp4` into clips, PNG frame folders (`bar_check.py`), and sheets."""
    moments_dir.mkdir(parents=True, exist_ok=True)
    events: dict[str, float] = {"0s_spawn": 0.0}
    if log_path.is_file():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            tag = str(row.get("moment_tag", "")).strip()
            if tag in MOMENT_TAGS and tag not in events:
                events[tag] = float(row.get("elapsed_s", 0.0))

    manifest: dict[str, Any] = {}
    env = dict(os.environ)
    env["XDG_RUNTIME_DIR"] = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    prefix = [str(CAPPED_BIN)] if (use_capped and CAPPED_BIN.is_file() and os.access(CAPPED_BIN, os.X_OK)) else []

    for tag, t_sec in events.items():
        start_s = 0.0 if tag == "0s_spawn" else max(0.0, t_sec - window_pre_s)
        clip_out = moments_dir / f"{tag}.mp4"
        frames_dir = moments_dir / f"{tag}_frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        runner(
            prefix
            + [
                "ffmpeg",
                "-y",
                "-ss",
                f"{start_s:.2f}",
                "-t",
                f"{window_dur_s:.2f}",
                "-i",
                str(video_path),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                str(clip_out),
            ],
            env=env,
            capture_output=True,
            check=True,
        )
        runner(
            prefix
            + [
                "ffmpeg",
                "-y",
                "-ss",
                f"{start_s:.2f}",
                "-t",
                f"{window_dur_s:.2f}",
                "-i",
                str(video_path),
                "-vf",
                f"fps={extract_fps},scale={WIDTH}:{HEIGHT}",
                str(frames_dir / "frame_%03d.png"),
            ],
            env=env,
            capture_output=True,
            check=True,
        )
        pngs = sorted(frames_dir.glob("frame_*.png"))
        sheet_out: Path | None = None
        if pngs:
            stride = max(1, len(pngs) // 6)
            picks = pngs[::stride][:6]
            sheet_out = make_contact_sheet(picks, moments_dir / f"{tag}_sheet.png", [f"{tag} #{i+1}" for i in range(len(picks))])
        manifest[tag] = {
            "timestamp_s": round(t_sec, 2),
            "start_s": round(start_s, 2),
            "clip": str(clip_out),
            "frames_dir": str(frames_dir),
            "frame_count": len(pngs),
            "sheet": str(sheet_out) if sheet_out else None,
        }
    (moments_dir / "moments_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def merge_youtube_beat(
    *,
    beat: str,
    moments_dir: Path,
    clip_path: Path | None = None,
    youtube_url: str | None = None,
    start_s: float = 0.0,
    dur_s: float = 6.0,
    extract_fps: int = 10,
    use_capped: bool = True,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> dict[str, Any]:
    """Slice ONLY a targeted beat (e.g. `guardian_chase_escape`) from a YouTube/local clip into `moments/`."""
    if not clip_path and not youtube_url:
        raise ValueError("Provide either --clip or --youtube-url for merge-youtube-beat.")
    moments_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["XDG_RUNTIME_DIR"] = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    prefix = [str(CAPPED_BIN)] if (use_capped and CAPPED_BIN.is_file() and os.access(CAPPED_BIN, os.X_OK)) else []

    with tempfile.TemporaryDirectory() as tmp:
        src = clip_path
        if src is None:
            dl = Path(tmp) / "yt_source.mp4"
            runner(["yt-dlp", "-f", "mp4/best", "-o", str(dl), str(youtube_url)], env=env, capture_output=True, check=True)
            src = dl

        clip_out = moments_dir / f"{beat}.mp4"
        frames_dir = moments_dir / f"{beat}_frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        runner(
            prefix
            + [
                "ffmpeg",
                "-y",
                "-ss",
                f"{max(0.0, start_s):.2f}",
                "-t",
                f"{max(0.5, dur_s):.2f}",
                "-i",
                str(src),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                str(clip_out),
            ],
            env=env,
            capture_output=True,
            check=True,
        )
        runner(
            prefix
            + [
                "ffmpeg",
                "-y",
                "-ss",
                f"{max(0.0, start_s):.2f}",
                "-t",
                f"{max(0.5, dur_s):.2f}",
                "-i",
                str(src),
                "-vf",
                f"fps={extract_fps},scale={WIDTH}:{HEIGHT}",
                str(frames_dir / "frame_%03d.png"),
            ],
            env=env,
            capture_output=True,
            check=True,
        )

    pngs = sorted(frames_dir.glob("frame_*.png"))
    sheet_out = make_contact_sheet(pngs[:: max(1, len(pngs) // 6)][:6], moments_dir / f"{beat}_sheet.png") if pngs else None
    manifest_path = moments_dir / "moments_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    manifest[beat] = {
        "source": "youtube_targeted_beat",
        "youtube_url": youtube_url or "",
        "start_s": round(start_s, 2),
        "clip": str(clip_out),
        "frames_dir": str(frames_dir),
        "frame_count": len(pngs),
        "sheet": str(sheet_out) if sheet_out else None,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest[beat]


def write_breakdown(
    out_dir: Path,
    *,
    place_id: int,
    slug: str,
    entries: list[dict[str, Any]],
    manifest: dict[str, Any],
    dry_run: bool = False,
) -> Path:
    """Write human-readable live-play breakdown covering progression, chase math, and `bar_check.py` links."""
    currencies = [e["currency"] for e in entries if e.get("currency")]
    upgrades = []
    unlocks = []
    feel_notes = []
    guardian_notes = []
    for e in entries:
        for u in e.get("upgrades") or []:
            if u not in upgrades:
                upgrades.append(u)
        for u in e.get("unlocks") or []:
            if u not in unlocks:
                unlocks.append(u)
        if e.get("feel_note"):
            feel_notes.append(f"t={e.get('elapsed_s', 0):.0f}s: {e['feel_note']}")
        g = e.get("guardian_alert") or {}
        if g.get("detected") or g.get("chase_speed_note") or g.get("boot_threshold"):
            guardian_notes.append(
                f"t={e.get('elapsed_s', 0):.0f}s: wake={g.get('wake_delay_s')}s | "
                f"speed={g.get('chase_speed_note') or '-'} | boots={g.get('boot_threshold') or '-'}"
            )

    twitch = detect_twitch_chase(entries)
    remaining = missing_coverage(entries)
    lines = [
        f"# Live-Play Reference Breakdown: {slug}",
        "",
        f"- **Place ID:** `{place_id}` (`https://www.roblox.com/games/{place_id}`)",
        f"- **Mode:** {'DRY-RUN (synthetic test session)' if dry_run else 'Real isolated Flatpak Sober session'}",
        f"- **Logged Turns:** `{len(entries)}`",
        f"- **Full-Game Coverage Missing:** {', '.join(remaining) if remaining else 'ALL 6 AREAS COVERED (spawn_map, models_3d, ui_layouts, shops_economy, loop_animations, audio)'}",
        f"- **Currency Trajectory:** {' -> '.join(currencies) if currencies else 'not observed'}",
        f"- **Upgrades Observed:** {', '.join(upgrades) if upgrades else 'none logged'}",
        f"- **Unlocks Observed:** {', '.join(unlocks) if unlocks else 'none logged'}",
        "",
        "## Chase & Escape Telemetry (Steal-a-___ / Guardian Loops)",
        *(["- " + n for n in guardian_notes[:12]] or ["- No guardian alert observed yet."]),
        *(
            [
                "",
                "## Targeted YouTube Beat Pairing (`twitch_chase_mechanic`)",
                f"- **needs_youtube_clip_ref:** `{twitch['needs_youtube_clip_ref']}` (`beat={twitch['youtube_clip_beat']}`, resets={twitch['chase_reset_count']})",
                f"- {twitch['note']}",
            ]
            if twitch
            else []
        ),
        "",
        "## Moment Clips & `bar_check.py` Frame Folders",
    ]
    for tag, meta in manifest.items():
        lines.append(
            f"- `{tag}` (`t={meta['timestamp_s']}s`): clip `{meta['clip']}`, "
            f"frames `{meta['frames_dir']}` (`{meta['frame_count']}` PNGs)"
        )
    lines += [
        "",
        "## Comparable Bar Command",
        "```bash",
        f"python3 scripts/bar_check.py {out_dir}/moments/0s_spawn_frames <our_studio_frames> "
        f"-o bar_compare_sheet.png --json-out bar_report.json --grade",
        "```",
        "",
        "## Feel Notes",
        *(["- " + n for n in feel_notes[:15]] or ["- None logged."]),
        "",
    ]
    dest = out_dir / "breakdown.md"
    dest.write_text("\n".join(lines), encoding="utf-8")
    return dest


def run_dry_session(
    *,
    place_id: int,
    slug: str,
    out_dir: Path,
    duration_minutes: float,
    model: str,
    goal: str,
) -> dict[str, Any]:
    """Run an offline deterministic dry-run writing `session_log.jsonl`, `dry_run_plan.json`, and `breakdown.md`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "moments" / "0s_spawn_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    sample_entries = [
        {
            "turn": 1,
            "elapsed_s": 0.0,
            "minute": 0.0,
            "see": "Spawn pad facing starter zone eggs",
            "currency": "$0",
            "upgrades": [],
            "unlocks": [],
            "moment_tag": "0s_spawn",
            "grabbed_prize": False,
            "guardian_alert": {"detected": False, "wake_delay_s": None, "chase_speed_note": "", "boot_threshold": ""},
            "feel_note": "Clear forward sightline and immediate objective banner",
            "action": {"move": "w", "sec": 2.0},
            "frame": str(frames_dir / "frame_001.png"),
        },
        {
            "turn": 2,
            "elapsed_s": 4.2,
            "minute": 0.07,
            "see": "Target prize grabbed, guardian waking up!",
            "currency": "$25",
            "upgrades": ["Starter Speed (x1)"],
            "unlocks": ["Common Egg"],
            "moment_tag": "first_grab",
            "grabbed_prize": True,
            "guardian_alert": {
                "detected": True,
                "wake_delay_s": 0.7,
                "chase_speed_note": "slightly slower than starter sprint if bolting immediately",
                "boot_threshold": "Zone 1 clearable at Speed x1; Zone 2 requires Speed +2",
            },
            "feel_note": "Instant escape reflex avoids lingering while guardian charges",
            "action": {"escape_base": True, "sec": 3.0},
            "frame": str(frames_dir / "frame_002.png"),
        },
        {
            "turn": 3,
            "elapsed_s": 9.5,
            "minute": 0.16,
            "see": "Upgrade shop kiosk at home pad",
            "currency": "$25",
            "upgrades": ["Speed Boots Lv.2"],
            "unlocks": [],
            "moment_tag": "shop",
            "grabbed_prize": False,
            "guardian_alert": {"detected": False, "wake_delay_s": None, "chase_speed_note": "", "boot_threshold": ""},
            "feel_note": "Shop opens cleanly on return",
            "action": {"click": [0.06, 0.25]},
            "frame": str(frames_dir / "frame_003.png"),
        },
    ]

    log_path = out_dir / "session_log.jsonl"
    log_path.write_text("\n".join(json.dumps(e) for e in sample_entries) + "\n", encoding="utf-8")

    # Minimal 2-frame valid PNGs for dry-run bar_check compatibility check.
    for idx in (1, 2):
        im = Image.new("RGB", (640, 360), (40 * idx, 80, 140))
        im.save(frames_dir / f"frame_{idx:03d}.png")

    manifest = {
        "0s_spawn": {
            "timestamp_s": 0.0,
            "start_s": 0.0,
            "clip": str(out_dir / "moments" / "0s_spawn.mp4"),
            "frames_dir": str(frames_dir),
            "frame_count": 2,
            "sheet": None,
        }
    }
    breakdown = write_breakdown(out_dir, place_id=place_id, slug=slug, entries=sample_entries, manifest=manifest, dry_run=True)
    plan = {
        "dry_run": True,
        "place_id": place_id,
        "slug": slug,
        "duration_minutes": duration_minutes,
        "model": model,
        "goal": goal,
        "log_path": str(log_path),
        "breakdown_path": str(breakdown),
        "tools_present": {t: shutil.which(t) is not None for t in ("sway", "Xwayland", "grim", "ffmpeg", "flatpak", "pactl")},
    }
    (out_dir / "dry_run_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return plan


def run_live_scout(
    *,
    place_id: int,
    slug: str,
    out_dir: Path,
    duration_minutes: float,
    model: str | None = None,
    goal: str = "Play core loop for 60 minutes, steal/collect prizes, escape guardians immediately, buy upgrades, and document feel.",
    isolated_data_dir: Path | None = None,
    allow_shared_account: bool = False,
    fps: int = CAPTURE_FPS,
    step_delay_s: float = 0.8,
    max_turns: int | None = None,
    ask_fn: Callable[[str, Path, str], dict[str, Any] | None] = player_panel.ask_model,
) -> dict[str, Any]:
    """Launch isolated Sober, drive vision-guided play for `duration_minutes`, log telemetry, and slice moments."""
    chosen_model = model
    if not chosen_model:
        chosen_model, _ = player_panel.pick_model(player_panel.MODELS, ask=ask_fn)

    rig = IsolatedSoberRig(
        place_id=place_id,
        slug=slug,
        out_dir=out_dir,
        isolated_data_dir=isolated_data_dir,
        allow_shared_account=allow_shared_account,
        fps=fps,
    )
    turns_dir = out_dir / "turns"
    turns_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "session_log.jsonl"
    entries: list[dict[str, Any]] = []

    def _handle_sig(*_: Any) -> None:
        raise KeyboardInterrupt

    prev_term = signal.signal(signal.SIGTERM, _handle_sig)
    try:
        info = rig.start()
        rig.wait_until_rendered(timeout_s=60.0)
        start_ts = time.monotonic()
        end_ts = start_ts + max(0.1, duration_minutes) * 60.0
        turn = 0
        while time.monotonic() < end_ts:
            if max_turns is not None and turn >= max_turns:
                break
            if rig.escaped:
                raise RuntimeError(rig.escaped)
            turn += 1
            elapsed = time.monotonic() - start_ts
            frame_path = turns_dir / f"turn_{turn:04d}.png"
            rig.grab_png(frame_path)
            screen = player_panel.screen_for_model(frame_path, phone=False)
            raw_reply = ask_fn(chosen_model, screen, scout_prompt(elapsed, entries, goal))
            parsed = sanitize_scout_reply(raw_reply)
            if turn == 1 and not parsed["moment_tag"]:
                parsed["moment_tag"] = "0s_spawn"

            if "click" in parsed["action"] or "hold_click" in parsed["action"]:
                # The model takes seconds: read the screen as it is now, not the one it was shown.
                now = turns_dir / "before_click.png"
                rig.grab_png(now)
                parsed["action"] = safe_click(parsed["action"], screen_words(now))
            execute_xtest_action(info["display"], parsed["action"])
            entry = {
                "turn": turn,
                "elapsed_s": round(elapsed, 2),
                "minute": round(elapsed / 60.0, 2),
                **parsed,
                "frame": str(frame_path),
            }
            entries.append(entry)
            twitch = detect_twitch_chase(entries)
            if twitch and not entry.get("needs_youtube_clip_ref"):
                entry["classification"] = twitch["classification"]
                entry["needs_youtube_clip_ref"] = True
                entry["youtube_clip_beat"] = twitch["youtube_clip_beat"]
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            # Goal-driven stop once full game coverage checklist is captured (after >=6 turns).
            if turn >= len(COVERAGE_AREAS) and not missing_coverage(entries):
                break
            time.sleep(step_delay_s)
    finally:
        signal.signal(signal.SIGTERM, prev_term)
        rig.stop()

    manifest = {}
    if rig.full_video.is_file():
        manifest = slice_moments(rig.full_video, log_path, out_dir / "moments")
    breakdown = write_breakdown(out_dir, place_id=place_id, slug=slug, entries=entries, manifest=manifest, dry_run=False)
    return {
        "place_id": place_id,
        "slug": slug,
        "model": chosen_model,
        "turns": len(entries),
        "video": str(rig.full_video),
        "log": str(log_path),
        "breakdown": str(breakdown),
        "moments": manifest,
    }


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if not raw or raw[0].startswith("-"):
        raw = ["run", *raw]

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="Playtest a live Roblox place in isolated Sober")
    run_p.add_argument("--place-id", type=int, required=True, help="Roblox PlaceId to launch")
    run_p.add_argument("--slug", required=True, help="Reference folder slug (e.g. melt-steal-egg)")
    run_p.add_argument("--duration-minutes", type=float, default=20.0, help="Max session ceiling in minutes (stops earlier once full-game coverage completes; default 20)")
    run_p.add_argument("--out", help="Output folder (default ~/Work/vault/references/live-play/<slug>/)")
    run_p.add_argument("--model", help="Vision model override (default auto-picked via player_panel)")
    run_p.add_argument("--goal", default="Explore the full game (spawn/map, 3D models, UI layouts, shops/economy, loop/animations, audio).")
    run_p.add_argument("--isolated-data-dir", type=Path, help="Separate Flatpak XDG_DATA_HOME for isolated test account")
    run_p.add_argument("--allow-shared-account", action="store_true", help="Allow running even if personal Sober check fires")
    run_p.add_argument("--fps", type=int, default=CAPTURE_FPS)
    run_p.add_argument("--max-turns", type=int, help="Optional turn cap")
    run_p.add_argument("--youtube-fallback-clip", type=Path, help="Optional local YouTube reference clip to attach if a twitch chase beat is flagged")
    run_p.add_argument("--dry-run", action="store_true", help="Write dry-run telemetry/breakdown without launching Sober")

    slice_p = sub.add_parser("slice-moments", help="Slice moment clips and bar_check frame folders from an existing capture")
    slice_p.add_argument("--video", type=Path, required=True)
    slice_p.add_argument("--log", type=Path, required=True)
    slice_p.add_argument("--out", type=Path, required=True)
    slice_p.add_argument("--place-id", type=int, default=0)
    slice_p.add_argument("--slug", default="reference")

    yt_p = sub.add_parser("merge-youtube-beat", help="Import ONLY a targeted YouTube/local clip for an unplayable twitch beat into moments/")
    yt_p.add_argument("--beat", required=True, help="Moment tag e.g. guardian_chase_escape")
    yt_p.add_argument("--out", type=Path, required=True, help="Target moments/ directory")
    yt_p.add_argument("--clip", type=Path, help="Local MP4 clip path")
    yt_p.add_argument("--youtube-url", help="YouTube URL (requires yt-dlp)")
    yt_p.add_argument("--start-s", type=float, default=0.0)
    yt_p.add_argument("--dur-s", type=float, default=6.0)

    args = ap.parse_args(raw)
    if args.cmd == "run":
        out_dir = Path(args.out).expanduser() if args.out else (DEFAULT_OUT_ROOT / args.slug)
        if args.dry_run:
            plan = run_dry_session(
                place_id=args.place_id,
                slug=args.slug,
                out_dir=out_dir,
                duration_minutes=args.duration_minutes,
                model=args.model or player_panel.MODELS[0],
                goal=args.goal,
            )
            print(json.dumps(plan, indent=2))
            return 0
        summary = run_live_scout(
            place_id=args.place_id,
            slug=args.slug,
            out_dir=out_dir,
            duration_minutes=args.duration_minutes,
            model=args.model,
            goal=args.goal,
            isolated_data_dir=args.isolated_data_dir,
            allow_shared_account=args.allow_shared_account,
            fps=args.fps,
            max_turns=args.max_turns,
        )
        if args.youtube_fallback_clip and Path(args.youtube_fallback_clip).is_file():
            log_path = out_dir / "session_log.jsonl"
            logged = [json.loads(ln) for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            twitch = detect_twitch_chase(logged)
            if twitch:
                summary["youtube_beat"] = merge_youtube_beat(
                    beat=twitch["youtube_clip_beat"],
                    moments_dir=out_dir / "moments",
                    clip_path=Path(args.youtube_fallback_clip),
                )
        print(json.dumps(summary, indent=2))
        return 0

    if args.cmd == "merge-youtube-beat":
        res = merge_youtube_beat(
            beat=args.beat,
            moments_dir=args.out,
            clip_path=args.clip,
            youtube_url=args.youtube_url,
            start_s=args.start_s,
            dur_s=args.dur_s,
        )
        print(json.dumps(res, indent=2))
        return 0

    manifest = slice_moments(args.video, args.log, args.out)
    entries = [json.loads(line) for line in args.log.read_text(encoding="utf-8").splitlines() if line.strip()]
    write_breakdown(args.out.parent, place_id=args.place_id, slug=args.slug, entries=entries, manifest=manifest)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
