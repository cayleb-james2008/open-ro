#!/usr/bin/env python3
"""Open-Ro TikTok Content Machine (3-Stage Code Previz -> Flow Omni 1.2 -> Clean Trending Assembly).

On-demand CLI workflow (never a background cron/daemon) producing full 45-60s
11-beat "In This Town" vertical shorts (or 30-35s 5-beat Sanji shorts) grounded in
real enemies/raids/gameplay with per-video in-game attribution codes:
  1. plan             - create batch.json (11-beat or sanji-30s scripts, narration, captions,
                        openmotion_brief.json, and attribution_codes.luau)
  2. render-previz    - Stage 1 ($0): code-animated 3D dynamic-camera previz + TTS + ASS captions
  3. render-keyframes - optional character-consistent 9:16 keyframes via chatgpt-imagegen
  4. render-clips     - Stage 2: enhance Stage-1 previz (or keyframes) via Google Flow Omni 1.2 Flash
  5. assemble         - Stage 3: clean Fredoka center-pop captions (ZERO ugly headers/boxes),
                        >= 18 unique FPS gameplay cut, centered logo + CTA code outro (-14 LUFS)
  6. upload           - account-locked TikTok Studio uploader/scheduler over CDP 9222
  7. status           - report daily quota, credits, assembled MP4s, and uploaded posts
"""

from __future__ import annotations

import argparse
import datetime as dt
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

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from cdp_quiet_tab import open_quiet_page  # noqa: E402
FLOW_SCRIPT = HERE / "flow_omni_video.py"
DEFAULT_CHATGPT_CLI = Path.home() / ".agents" / "skills" / "chatgpt-image-gen" / "chatgpt-imagegen"
KEYFRAME_TIMEOUT_S = 1200  # the image tool waits up to 600s for the browser and 420s for the picture
DEFAULT_VIDEO_MODEL = "Omni 1.2 Flash"
DEFAULT_COMPOSITION_ENGINE = "openmotion"
DEFAULT_STORY_FORMAT = "in-this-town"
STORY_FORMATS = ("in-this-town", "sanji-30s")
DEFAULT_PREVIZ_ENGINE = "town-story-engine"
PREVIZ_ENGINES = ("town-story-engine", "pillow-fallback")
DEFAULT_TOWN_STORY_DIR = Path(
    os.environ.get(
        "OPENRO_TOWN_STORY_ENGINE",
        str(Path.home() / "Work" / "scratch" / "games-20261214" / "in-this-town-audit" / "town-story-engine"),
    )
)
DEFAULT_TOWN_STORY_PY = Path(
    os.environ.get(
        "OPENRO_TOWN_STORY_PYTHON",
        str(Path.home() / "Work" / "scratch" / "games-20261214" / "town-story-venv" / "bin" / "python"),
    )
)
CAPPED_BIN = Path.home() / "Work" / "scratch" / "games-20261214" / "capped"
MIN_UNIQUE_FPS = 18.0
ASSETS_FONTS_DIR = HERE.parent / "assets" / "fonts"
FREDOKA_FONT_PATH = ASSETS_FONTS_DIR / "Fredoka-var.ttf"
DEFAULT_CREDITS_PER_CLIP = 24
DEFAULT_SLOTS = ("09:00", "12:30", "16:00", "19:30", "21:30", "23:00")
# Positive-only Roblox blocky traits + 2D anime cel-art alignment (zero glossy plastic bevels).
ROBLOX_R6_POSITIVE_TRAITS = (
    "blocky Roblox R6 proportions (2x2x1 torso, flush 1x2x1 legs, "
    "solid 1x2x1 beveled rectangular block hands, 1.2x1.2x1.2 rounded barrel head "
    "with expressive anime eyes, 2D hand-drawn anime ink outlines and cel-shading)"
)

GENERIC_SLOP_MARKERS = (
    "generic",
    "random",
    "placeholder",
    "tbd",
    "todo",
    "unknown",
    "demon boss",
    "shadow boss",
    "miniboss",
    "rival shadows",
    "bully",
)

STORY_ARCHETYPES: list[dict[str, str]] = [
    {
        "slug": "last-coin-secret",
        "hook_text": "99 PULLS... ZERO SECRETS.",
        "hook_scene": "sprinting straight toward the camera across {raid_or_event} in {game_name} while towering {enemy_name} chases close behind",
        "weak_scene": "holding one tiny cracked summon orb at the entrance of {raid_or_event} while {enemy_name} guards the arena",
        "conflict_scene": "{enemy_name} slams the {raid_or_event} floor knocking {hero_name} back to 1 HP as the last coin rolls away",
        "comeback_scene": "cracking open the final orb into a blinding crimson-and-violet Secret comeback ultimate against {enemy_name} inside {raid_or_event}",
        "payoff_scene": "standing victorious over defeated {enemy_name} in {raid_or_event} surrounded by blazing aura lightning and rare raid drops",
        "clip1_dialogue": "My last coin... ninety-nine failed pulls and {enemy_name} in {raid_or_event} is right behind me!",
        "clip2_dialogue": "Everybody laughed when {enemy_name} flattened me. One last summon... wait, the orb is cracking!",
        "clip3_dialogue": "Secret pull cleared {enemy_name} in {raid_or_event}! Grab the code at the end.",
    },
    {
        "slug": "raid-wipe-comeback",
        "hook_text": "{enemy_name} ONE-SHOT MY TEAM...",
        "hook_scene": "charging straight into the camera as lightning crackles off {hero_name} escaping {enemy_name} inside {raid_or_event}",
        "weak_scene": "standing outside {raid_or_event} with one starter unit while top players farm {enemy_name}",
        "conflict_scene": "{enemy_name} unleashes a massive {raid_or_event} shockwave leaving {hero_name} at 1 HP",
        "comeback_scene": "fusing matching units mid-air into an awakened Secret counter-ultimate tearing straight through {enemy_name}",
        "payoff_scene": "clearing {enemy_name} solo inside {raid_or_event} as raid chests and rare drops rain down",
        "clip1_dialogue": "{enemy_name} wiped my starter squad in {raid_or_event} in two seconds flat.",
        "clip2_dialogue": "One HP left... I hit merge on my last units and countered {enemy_name}!",
        "clip3_dialogue": "{enemy_name} down! Drop the code at the end if you want my starter boost.",
    },
    {
        "slug": "boss-revenge-clear",
        "hook_text": "CANNOT BEAT {enemy_name}?",
        "hook_scene": "leaping directly toward the lens through shattering debris in {raid_or_event} as {enemy_name} roars behind",
        "weak_scene": "respawning outside the {raid_or_event} gate with an empty bench and a ticking boss timer",
        "conflict_scene": "{enemy_name} unleashes a sweeping {raid_or_event} attack that knocks {hero_name} across the stage",
        "comeback_scene": "activating the hidden full-squad Ultimate resonance chain right in front of {enemy_name}",
        "payoff_scene": "claiming the glowing {raid_or_event} boss chest over fallen {enemy_name}",
        "clip1_dialogue": "{enemy_name} kept gatekeeping my {raid_or_event} clear all night.",
        "clip2_dialogue": "I rebirthed once, rolled the synergy, and walked straight back at {enemy_name}.",
        "clip3_dialogue": "{raid_or_event} cleared in one ultimate! Try beating my run tonight.",
    },
    {
        "slug": "overnight-afk-drop",
        "hook_text": "FARMED {raid_or_event} ALL NIGHT...",
        "hook_scene": "bursting straight toward the camera out of {raid_or_event} after defeating {enemy_name} with glowing Secret drops",
        "weak_scene": "leaving a tiny starter squad outside {raid_or_event} before midnight trying to scratch {enemy_name}",
        "conflict_scene": "{enemy_name} and waves from {raid_or_event} corner the starter squad as the timer hits zero",
        "comeback_scene": "a prismatic Secret drop pillar erupts from {enemy_name}'s {raid_or_event} chest illuminating the hub",
        "payoff_scene": "waking up with a maxed squad flexing {enemy_name}'s rare {raid_or_event} loot in the main plaza",
        "clip1_dialogue": "I left my starter squad grinding {raid_or_event} against {enemy_name} with zero Robux spent.",
        "clip2_dialogue": "{enemy_name} almost ended the run... then the prismatic drop beam hit!",
        "clip3_dialogue": "Woke up with {enemy_name}'s Secret drop! Grab the starter code now.",
    },
    {
        "slug": "boss-drop-race",
        "hook_text": "0.1% {enemy_name} DROP...",
        "hook_scene": "dashing straight toward the camera clutching {enemy_name}'s glowing relic while {enemy_name} lunges through {raid_or_event}",
        "weak_scene": "watching stronger players camp {enemy_name}'s spawn inside {raid_or_event} taking every drop",
        "conflict_scene": "ambushed during {enemy_name}'s final phase in {raid_or_event} with zero stamina left",
        "comeback_scene": "triggering a Mythic counter-ultimate that freezes {raid_or_event} and shatters {enemy_name}'s shield",
        "payoff_scene": "holding up the 0.1 percent {enemy_name} boss drop in {raid_or_event} while the lobby watches",
        "clip1_dialogue": "Everyone in {raid_or_event} kept stealing {enemy_name}'s boss drop from me.",
        "clip2_dialogue": "Right before {enemy_name}'s final slam, my secret counter bar hit one hundred percent!",
        "clip3_dialogue": "Secured {enemy_name}'s rare drop in {raid_or_event} solo. Good luck topping that.",
    },
    {
        "slug": "minute-one-to-boss",
        "hook_text": "MIN 1 VS {enemy_name}...",
        "hook_scene": "zooming straight into the camera as {hero_name} transforms mid-sprint to clash with {enemy_name} in {raid_or_event}",
        "weak_scene": "spawning at Level 1 with zero upgrades while {enemy_name} towers over {raid_or_event}",
        "conflict_scene": "trapped under {enemy_name}'s slam inside {raid_or_event} at minute three with the squad bar blinking red",
        "comeback_scene": "hitting first rebirth at minute four and unleashing an ultimate barrage straight into {enemy_name}",
        "payoff_scene": "standing atop {raid_or_event} over defeated {enemy_name} surrounded by an elite squad",
        "clip1_dialogue": "Minute one I spawned weak with no shot against {enemy_name} in {raid_or_event}.",
        "clip2_dialogue": "Minute four I rebirthed and unlocked the secret counter against {enemy_name}.",
        "clip3_dialogue": "Minute five {enemy_name} melted! Use the code on screen for a head start.",
    },
]


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _safe_code(prefix: str, idx: int) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", prefix).upper() or "PLAY"
    return f"{clean}{idx:02d}"


def _escape_drawtext(text: str) -> str:
    """Escape text for ffmpeg drawtext filter argument."""
    out = text.replace("\\", "\\\\")
    out = out.replace(":", "\\:")
    out = out.replace("'", "\\'")
    out = out.replace("%", "\\%")
    out = out.replace(",", "\\,")
    return out


def _find_bold_font() -> str | None:
    if FREDOKA_FONT_PATH.is_file():
        return str(FREDOKA_FONT_PATH)
    if shutil.which("fc-match"):
        proc = subprocess.run(
            ["fc-match", "-f", "%{file}", "sans-serif:bold"],
            capture_output=True,
            text=True,
            check=False,
        )
        cand = proc.stdout.strip()
        if proc.returncode == 0 and cand and Path(cand).is_file():
            return cand
    for fallback in (
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf",
    ):
        if Path(fallback).is_file():
            return fallback
    return None


def _ffprobe_info(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur = float((data.get("format") or {}).get("duration") or 0.0)
    return {
        "width": int(v_stream["width"]) if v_stream and "width" in v_stream else 0,
        "height": int(v_stream["height"]) if v_stream and "height" in v_stream else 0,
        "has_audio": a_stream is not None,
        "duration": round(dur, 3),
    }


def measure_unique_fps(path: Path) -> dict[str, float | int]:
    """Measure true non-duplicate frame rate via ffmpeg mpdecimate (catches 2-3 FPS software capture stutter)."""
    info = _ffprobe_info(path)
    dur = float(info.get("duration") or 0.0)
    if dur <= 0:
        return {"unique_frames": 0, "unique_fps": 0.0, "duration": 0.0}
    proc = subprocess.run(
        ["ffmpeg", "-i", str(path), "-vf", "mpdecimate=hi=64*12:lo=64*5:frac=0.33", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg mpdecimate failed for {path}: {(proc.stderr or '')[-400:]}")
    matches = re.findall(r"frame=\s*(\d+)", (proc.stderr or "") + "\n" + (proc.stdout or ""))
    unique_frames = int(matches[-1]) if matches else 0
    return {"unique_frames": unique_frames, "unique_fps": round(unique_frames / dur, 2), "duration": dur}


def verify_gameplay_unique_fps(path: Path, min_unique_fps: float = MIN_UNIQUE_FPS) -> dict[str, float | int]:
    """Fail closed if a gameplay clip's measured unique FPS is below `min_unique_fps` (default 18.0)."""
    metrics = measure_unique_fps(path)
    if min_unique_fps > 0 and float(metrics["unique_fps"]) < min_unique_fps:
        raise ValueError(
            f"Gameplay clip {path.name} has only {metrics['unique_fps']:.2f} real unique FPS "
            f"({metrics['unique_frames']} unique frames / {metrics['duration']:.2f}s), below required "
            f"{min_unique_fps:.1f} FPS floor. Capture via GPU-accelerated Isolated Sober (`scripts/live_play_scout.py --fps 30`)."
        )
    return metrics


def _check_non_generic(label: str, value: str) -> str:
    clean = _one_line(value)
    if len(clean) < 3:
        raise ValueError(f"{label} must be a real in-game name (got {value!r})")
    low = clean.lower()
    for bad in GENERIC_SLOP_MARKERS:
        if bad in low:
            raise ValueError(f"{label} cannot use generic placeholder {bad!r} (got {clean!r}); name a real enemy/raid/event from the game")
    return clean


def _require_existing_file(label: str, path_value: str | Path) -> Path:
    p = Path(str(path_value or ""))
    if not str(p) or not p.is_file():
        raise FileNotFoundError(f"{label} not found: {p}")
    if p.stat().st_size == 0:
        raise ValueError(f"{label} is empty: {p}")
    return p


def validate_game_grounding(manifest: dict[str, Any], *, min_unique_fps: float = MIN_UNIQUE_FPS) -> None:
    """Fail closed unless batch.json grounds every post in real enemy, high-FPS gameplay clip, game logo, and OpenMotion."""
    enemy = _check_non_generic("enemy_name", str(manifest.get("enemy_name", "")))
    raid = _check_non_generic("raid_or_event", str(manifest.get("raid_or_event", "")))
    _require_existing_file("hero reference image", manifest.get("hero_ref", ""))
    _require_existing_file("enemy reference image", manifest.get("enemy_ref", ""))
    gp_root = _require_existing_file("real gameplay clip", manifest.get("gameplay_clip", ""))
    if min_unique_fps > 0:
        verify_gameplay_unique_fps(gp_root, min_unique_fps=min_unique_fps)
    _require_existing_file("centered game logo", manifest.get("game_logo", ""))
    engine = str(manifest.get("composition_engine", "")).strip().lower()
    if engine != DEFAULT_COMPOSITION_ENGINE:
        raise ValueError(
            f"composition_engine must be {DEFAULT_COMPOSITION_ENGINE!r} for polished short-story edits (got {engine!r})"
        )
    checked_gp: set[Path] = {gp_root.resolve()}
    for post in manifest.get("posts", []):
        joined = " ".join(
            [str(post.get("hook_text", ""))]
            + [str(k.get("prompt", "")) for k in post.get("keyframes", [])]
            + [str(c.get("prompt", "")) for c in post.get("clips", [])]
        ).lower()
        if enemy.lower() not in joined:
            raise ValueError(f"Post {post.get('id')} is not grounded in real enemy {enemy!r}")
        if raid.lower() not in joined:
            raise ValueError(f"Post {post.get('id')} does not name real raid/event {raid!r}")
        for bad in ("giant rival shadows", "floor 50 demon boss", "giant miniboss", "shadow bosses", "real in-game footage"):
            if bad in joined:
                raise ValueError(f"Post {post.get('id')} contains banned generic-slop/banner phrase {bad!r}")
        beat_names = {str(b.get("beat", "")) for b in post.get("beats", [])}
        if "gameplay_cut" not in beat_names or "logo_wrapup" not in beat_names:
            raise ValueError(
                f"Post {post.get('id')} must include 'gameplay_cut' and 'logo_wrapup' beats (got {sorted(beat_names)})"
            )
        p_gp = _require_existing_file(f"post {post.get('id')} gameplay clip", post.get("gameplay_clip", manifest.get("gameplay_clip", "")))
        if min_unique_fps > 0 and p_gp.resolve() not in checked_gp:
            verify_gameplay_unique_fps(p_gp, min_unique_fps=min_unique_fps)
            checked_gp.add(p_gp.resolve())
        _require_existing_file(f"post {post.get('id')} game logo", post.get("game_logo", manifest.get("game_logo", "")))


def _build_eleven_beat_script(
    *,
    arch: dict[str, str],
    game_name: str,
    hero_clean: str,
    enemy_clean: str,
    raid_clean: str,
    code: str,
    story_format: str,
) -> tuple[list[dict[str, Any]], str]:
    """Build either 11-beat 45-60s 'In This Town' narration + beats (~264 WPM) or 30s+ Sanji 5-beat arc."""
    if story_format == "sanji-30s":
        lines = [
            f"In this world, {enemy_clean} steals everything inside {raid_clean}.",
            f"Starter squads get wiped in two seconds flat.",
            f"I spent ninety-nine pulls and hatched zero secrets.",
            f"So I gambled my last coin on one final summon as {hero_clean}.",
            f"{enemy_clean} rushed the gate right as the secret orb cracked!",
            f"One in a thousand! Watch me clear {raid_clean} in {game_name} now.",
            f"Use code {code} at the end to claim your starter boost. Good luck.",
        ]
        beats = [
            {"beat": "hook", "window": "0-3s", "camera": "low_wide_rush", "goal": arch["hook_scene"]},
            {"beat": "weak_start", "window": "3-8s", "camera": "over_shoulder", "goal": arch["weak_scene"]},
            {"beat": "conflict", "window": "8-14s", "camera": "dutch_tilt", "goal": arch["conflict_scene"]},
            {"beat": "comeback", "window": "14-21s", "camera": "whip_pan_zoom", "goal": arch["comeback_scene"]},
            {"beat": "gameplay_cut", "window": "21-26s", "camera": "live_gameplay", "goal": f"Seamless real gameplay cut in {game_name}"},
            {"beat": "punch", "window": "26-29s", "camera": "hero_pose", "goal": arch["payoff_scene"]},
            {"beat": "logo_wrapup", "window": "29-32s", "camera": "centered_card", "goal": f"Centered logo + CODE: {code}"},
        ]
        return beats, " ".join(lines)

    # Full 45-60s 11-beat "In This Town" engine (~220-255 words @ ~260-264 WPM, 1.4-2.6s rapid cuts).
    lines = [
        f"In this world, {enemy_clean} takes every drop inside {raid_clean}, or you stay stuck at level one forever.",
        f"Every ten seconds players farm coins to buy one more roll, hoping a single unit breaks one percent odds.",
        f"New players line up outside {raid_clean} praying {enemy_clean} drops a common chest without wiping their whole team.",
        f"Meanwhile maxed leaderboard squads walk straight past the gate and melt bosses twice the size before anyone else moves.",
        f"And me? I spawned into {game_name} as {hero_clean} with one cracked starter roll and zero Robux spent.",
        f"Nobody notices the hidden rule in {raid_clean}: saving your burst until the shield cracks multiplies your final hit by ten.",
        f"Then {enemy_clean} woke up early, slammed the floor, and knocked my squad down to one single HP while the raid timer bled red!",
        f"I tried ninety-nine pulls, watched every orb shatter empty, and lost three straight runs with ten seconds left on the clock.",
        f"Wait—that is when I noticed {enemy_clean} flashes purple right before the slam, leaving the core wide open.",
        f"So on my very last coin I unleashed the secret {hero_clean} ultimate straight into {enemy_clean}'s weak point and watched the entire raid ignite!",
        f"Now {raid_clean} bows to {hero_clean}, and everyone begs for code {code} before queuing next. Good luck beating my clear.",
    ]
    beats = [
        {"beat": "rule", "pct": "0-5%", "window": "0-3s", "camera": "low_wide_rush", "goal": f"Rule live in frame 1: {arch['hook_scene']}"},
        {"beat": "mechanics", "pct": "5-15%", "window": "3-8s", "camera": "over_shoulder", "goal": f"Concrete loop & odds in {raid_clean}"},
        {"beat": "proof_a", "pct": "15-22%", "window": "8-12s", "camera": "wide_tracking", "goal": arch["weak_scene"]},
        {"beat": "proof_b", "pct": "22-30%", "window": "12-16s", "camera": "whip_pan", "goal": f"Top squads farming {enemy_clean}"},
        {"beat": "exception", "pct": "30-35%", "window": "16-19s", "camera": "medium_close", "goal": f"Except me ({hero_clean}) + planted loophole"},
        {"beat": "trouble", "pct": "35-48%", "window": "19-26s", "camera": "dutch_tilt_hit", "goal": arch["conflict_scene"]},
        {"beat": "escalation", "pct": "48-64%", "window": "26-33s", "camera": "rapid_cut_montage", "goal": f"99 failed attempts & ticking clock in {raid_clean}"},
        {"beat": "idea", "pct": "64-74%", "window": "33-38s", "camera": "tight_eye_push", "goal": f"Spotting {enemy_clean}'s weak-spot loophole"},
        {"beat": "twist_payoff", "pct": "74-84%", "window": "38-44s", "camera": "orbital_climax", "goal": arch["comeback_scene"]},
        {"beat": "gameplay_cut", "pct": "84-90%", "window": "44-47.5s", "camera": "live_gameplay", "goal": f"Seamless real {game_name} gameplay weave (no banner)"},
        {"beat": "punch", "pct": "90-95%", "window": "47.5-51s", "camera": "hero_callback", "goal": arch["payoff_scene"]},
        {"beat": "logo_wrapup", "pct": "95-100%", "window": "51-54s", "camera": "centered_card", "goal": f"Centered logo + CODE: {code}"},
    ]
    return beats, " ".join(lines)


def _build_post_openmotion_brief(
    *,
    post_id: str,
    game_name: str,
    code: str,
    hook_text: str,
    cta_subtitle: str,
    clips: list[dict[str, Any]],
    gameplay_clip: Path,
    game_logo: Path,
    base_dir: Path,
    story_format: str = DEFAULT_STORY_FORMAT,
    narration_script: str = "",
) -> dict[str, Any]:
    return {
        "schema": "openmotion_brief_v2",
        "composition_engine": DEFAULT_COMPOSITION_ENGINE,
        "story_format": story_format,
        "mcp_workflows": ["openmotion-director", "openmotion-production"],
        "format": {"width": 1080, "height": 1920, "fps": 30, "lufs": -14.0, "music_bed_duck_db": -10.0},
        "captions": {
            "style": "fredoka_bold_center_pop_no_box",
            "font": str(FREDOKA_FONT_PATH),
            "baseline_pct": 0.62,
            "border_box": False,
            "header_banners": False,
            "highlight_color": "#FFE033",
        },
        "post_id": post_id,
        "game_name": game_name,
        "code": code,
        "hook_text": hook_text,
        "narration_script": narration_script,
        "stage_1_previz": [
            {
                "clip_id": c["id"],
                "previz_file": str(base_dir / c["previz_file"]),
                "cut_cadence_s": [1.4, 2.6],
            }
            for c in clips
            if c.get("previz_file")
        ],
        "scenes": [
            *[
                {"order": idx + 1, "kind": "omni_enhanced_story_clip", "id": c["id"], "file": str(base_dir / c["file"])}
                for idx, c in enumerate(clips)
            ],
            {
                "order": len(clips) + 1,
                "kind": "real_gameplay_cut",
                "file": str(gameplay_clip),
                "seamless_transition": True,
                "header_banner": False,
                "target_seconds": 3.5,
            },
            {
                "order": len(clips) + 2,
                "kind": "centered_logo_wrapup",
                "logo_file": str(game_logo),
                "headline": game_name.upper(),
                "cta": f"CODE: {code}",
                "subtitle": cta_subtitle,
                "target_seconds": 2.8,
            },
        ],
    }


def create_daily_batch(
    *,
    game_name: str,
    hero_name: str,
    hero_ref: Path,
    enemy_name: str,
    enemy_ref: Path,
    raid_or_event: str,
    gameplay_clip: Path,
    game_logo: Path,
    out_dir: Path,
    count: int = 5,
    code_prefix: str = "ACL",
    expected_handle: str = "@harmony.games.rblx",
    reward_text: str = "500 Coins + 1 Free Rare Summon",
    start_index: int = 1,
    composition_engine: str = DEFAULT_COMPOSITION_ENGINE,
    story_format: str = DEFAULT_STORY_FORMAT,
    min_unique_fps: float = MIN_UNIQUE_FPS,
    date_str: str | None = None,
) -> dict[str, Any]:
    if not (1 <= count <= 12):
        raise ValueError("count must be between 1 and 12")
    if story_format not in STORY_FORMATS:
        raise ValueError(f"story_format must be one of {STORY_FORMATS} (got {story_format!r})")
    hero_clean = _check_non_generic("hero_name", hero_name)
    enemy_clean = _check_non_generic("enemy_name", enemy_name)
    raid_clean = _check_non_generic("raid_or_event", raid_or_event)
    _require_existing_file("hero reference image", hero_ref)
    _require_existing_file("enemy reference image", enemy_ref)
    _require_existing_file("real gameplay clip", gameplay_clip)
    _require_existing_file("centered game logo", game_logo)
    if composition_engine.strip().lower() != DEFAULT_COMPOSITION_ENGINE:
        raise ValueError(f"composition_engine must be {DEFAULT_COMPOSITION_ENGINE!r}")

    out_dir.mkdir(parents=True, exist_ok=True)
    run_date = date_str or dt.date.today().isoformat()
    posts: list[dict[str, Any]] = []
    ctx = {"game_name": game_name, "hero_name": hero_clean, "enemy_name": enemy_clean, "raid_or_event": raid_clean}

    for i in range(count):
        seq = start_index + i
        raw_arch = STORY_ARCHETYPES[i % len(STORY_ARCHETYPES)]
        arch = {k: v.format(**ctx) for k, v in raw_arch.items()}
        code = _safe_code(code_prefix, seq)
        post_id = f"post_{seq:02d}_{arch['slug']}"
        slot_time = DEFAULT_SLOTS[i % len(DEFAULT_SLOTS)]
        post_dir = out_dir / post_id
        post_dir.mkdir(parents=True, exist_ok=True)

        keyframes = [
            {
                "id": "k1_hook",
                "file": f"{post_id}/keyframes/k1_hook.png",
                "refs": [str(hero_ref), str(enemy_ref)],
                "prompt": _one_line(
                    f"Scene: {raid_clean} in {game_name}, {arch['hook_scene']}. "
                    f"Subjects: {hero_clean} matching ref 1 rendered in {ROBLOX_R6_POSITIVE_TRAITS} and enemy boss {enemy_clean} matching ref 2 (keep exact silhouettes, outfits, and colors). "
                    f"Camera: dynamic eye-level 9:16 vertical portrait shot, motion fills frame within 6 frames as {hero_clean} rushes toward lens while {enemy_clean} pursues behind. "
                    f"Constraints: zero text, zero logos, zero watermarks, vibrant clean game lighting."
                ),
            },
            {
                "id": "k2_conflict",
                "file": f"{post_id}/keyframes/k2_conflict.png",
                "refs": [str(hero_ref), str(enemy_ref)],
                "prompt": _one_line(
                    f"Scene: {raid_clean} boss clash in {game_name}, {arch['conflict_scene']}. "
                    f"Subjects: {hero_clean} matching ref 1 knocked back by {enemy_clean} matching ref 2. "
                    f"Camera: intense 9:16 vertical action framing with dramatic glowing boss energy from {enemy_clean}. "
                    f"Constraints: zero text, zero logos, zero watermarks."
                ),
            },
            {
                "id": "k3_comeback",
                "file": f"{post_id}/keyframes/k3_comeback.png",
                "refs": [str(hero_ref), str(enemy_ref)],
                "prompt": _one_line(
                    f"Scene: explosive comeback inside {raid_clean} in {game_name}, {arch['comeback_scene']}. "
                    f"Subjects: {hero_clean} matching ref 1 unleashing mythic aura directly against {enemy_clean} matching ref 2. "
                    f"Camera: dramatic 9:16 vertical portrait, luminous particle sparks and energy rings. "
                    f"Constraints: zero text, zero logos, zero watermarks."
                ),
            },
            {
                "id": "k4_payoff",
                "file": f"{post_id}/keyframes/k4_payoff.png",
                "refs": [str(hero_ref), str(enemy_ref)],
                "prompt": _one_line(
                    f"Scene: triumphant victory inside {raid_clean} in {game_name}, {arch['payoff_scene']}. "
                    f"Subjects: {hero_clean} matching ref 1 standing victorious beside defeated {enemy_clean} (ref 2) and rare raid loot. "
                    f"Camera: clean hero-shot 9:16 vertical framing with top and bottom breathing room for end-card overlays. "
                    f"Constraints: zero text, zero logos, zero watermarks."
                ),
            },
        ]

        clips = [
            {
                "id": "clip_1_hook",
                "file": f"{post_id}/clips/clip_1_hook.mp4",
                "previz_file": f"{post_id}/previz/clip_1_hook_previz.mp4",
                "camera": "low_wide_rush",
                "start_keyframe": "k1_hook",
                "end_keyframe": "k2_conflict",
                "prompt": _one_line(
                    f"Enhance this Stage-1 previz with 2D anime VFX, crisp dynamic cuts (1.4-2.4s per shot, zero text): "
                    f"{hero_clean} sprints straight toward the camera in {raid_clean}, quick cut to {arch['weak_scene']}, "
                    f"whip-cut into {arch['conflict_scene']}. "
                    f'Energetic narrator says: "{arch["clip1_dialogue"]}" '
                    f"Sound: punchy anime swoosh, fast footsteps, {enemy_clean} impact boom, bass drop."
                ),
            },
            {
                "id": "clip_2_turn",
                "file": f"{post_id}/clips/clip_2_turn.mp4",
                "previz_file": f"{post_id}/previz/clip_2_turn_previz.mp4",
                "camera": "dutch_tilt_hit",
                "start_keyframe": "k2_conflict",
                "end_keyframe": "k3_comeback",
                "prompt": _one_line(
                    f"Enhance this Stage-1 previz with anime kinetic slashes & impacts (1.4-2.4s cuts, zero text): "
                    f"{enemy_clean}'s shockwave knocks {hero_clean} back inside {raid_clean}, tight push-in on eye realization, "
                    f"awakened aura burst as {arch['comeback_scene']}. "
                    f'Energetic narrator says: "{arch["clip2_dialogue"]}" '
                    f"Sound: glass crack, rising power charge, mythic chime and thunder boom."
                ),
            },
            {
                "id": "clip_3_payoff",
                "file": f"{post_id}/clips/clip_3_payoff.mp4",
                "previz_file": f"{post_id}/previz/clip_3_payoff_previz.mp4",
                "camera": "orbital_climax",
                "start_keyframe": "k3_comeback",
                "end_keyframe": "k4_payoff",
                "prompt": _one_line(
                    f"Enhance this Stage-1 previz climax (1.4-2.4s cuts, zero text): "
                    f"blazing ultimate sweeps {enemy_clean} inside {raid_clean}, boss shatters into loot sparks, "
                    f"{hero_clean} lands into {arch['payoff_scene']}. "
                    f'Energetic narrator says: "{arch["clip3_dialogue"]}" '
                    f"Sound: crisp blade impact, chord swell, coin shower sparkle."
                ),
            },
        ]
        if story_format == "in-this-town":
            clips = [
                {**clips[0], "id": "clip_1_rule_world", "file": f"{post_id}/clips/clip_1_rule_world.mp4", "previz_file": f"{post_id}/previz/clip_1_rule_world_previz.mp4"},
                {
                    "id": "clip_2_proofs_loophole",
                    "file": f"{post_id}/clips/clip_2_proofs_loophole.mp4",
                    "previz_file": f"{post_id}/previz/clip_2_proofs_loophole_previz.mp4",
                    "camera": "whip_pan",
                    "start_keyframe": "k1_hook",
                    "end_keyframe": "k2_conflict",
                    "prompt": _one_line(
                        f"Enhance Stage-1 previz (1.4-2.4s rapid cuts, zero text) inside {raid_clean}: starter players farming while "
                        f"maxed squads obliterate {enemy_clean}, cutting tight onto {hero_clean} revealing the hidden shield-crack loophole."
                    ),
                },
                {**clips[1], "id": "clip_3_trouble_escalation", "file": f"{post_id}/clips/clip_3_trouble_escalation.mp4", "previz_file": f"{post_id}/previz/clip_3_trouble_escalation_previz.mp4"},
                {
                    "id": "clip_4_failed_tries_idea",
                    "file": f"{post_id}/clips/clip_4_failed_tries_idea.mp4",
                    "previz_file": f"{post_id}/previz/clip_4_failed_tries_idea_previz.mp4",
                    "camera": "tight_eye_push",
                    "start_keyframe": "k2_conflict",
                    "end_keyframe": "k3_comeback",
                    "prompt": _one_line(
                        f"Enhance Stage-1 previz (1.4-2.4s rapid cuts, zero text) inside {raid_clean}: 99 failed pulls shattering, "
                        f"ticking timer, tight anime close-up as {hero_clean} spots {enemy_clean}'s purple weak-spot flash."
                    ),
                },
                {**clips[2], "id": "clip_5_climax_twist", "file": f"{post_id}/clips/clip_5_climax_twist.mp4", "previz_file": f"{post_id}/previz/clip_5_climax_twist_previz.mp4"},
                {
                    "id": "clip_6_callback_punch",
                    "file": f"{post_id}/clips/clip_6_callback_punch.mp4",
                    "previz_file": f"{post_id}/previz/clip_6_callback_punch_previz.mp4",
                    "camera": "hero_callback",
                    "start_keyframe": "k3_comeback",
                    "end_keyframe": "k4_payoff",
                    "prompt": _one_line(
                        f"Enhance Stage-1 previz finale (1.4-2.4s cuts, zero text): defeated {enemy_clean} collapses in {raid_clean} as "
                        f"{hero_clean} stands atop the loot pile while rival players stare in shock."
                    ),
                },
            ]

        beats, narration_script = _build_eleven_beat_script(
            arch=arch,
            game_name=game_name,
            hero_clean=hero_clean,
            enemy_clean=enemy_clean,
            raid_clean=raid_clean,
            code=code,
            story_format=story_format,
        )
        (post_dir / "narration_script.txt").write_text(narration_script + "\n", encoding="utf-8")

        brief = _build_post_openmotion_brief(
            post_id=post_id,
            game_name=game_name,
            code=code,
            hook_text=arch["hook_text"],
            cta_subtitle=reward_text.upper(),
            clips=clips,
            gameplay_clip=gameplay_clip,
            game_logo=game_logo,
            base_dir=out_dir,
            story_format=story_format,
            narration_script=narration_script,
        )
        (post_dir / "openmotion_brief.json").write_text(json.dumps(brief, indent=2) + "\n", encoding="utf-8")

        caption = (
            f"{arch['hook_text']} Play {game_name} ({raid_clean}) on Roblox now! "
            f"Redeem code {code} in the Codes tab for {reward_text}. "
            f"#roblox #robloxanime #{re.sub(r'[^a-z0-9]', '', game_name.lower())} #robloxgames"
        )
        pinned_comment = (
            f"Game: {game_name} on Roblox ({raid_clean} vs {enemy_clean})! Use code {code} inside the top-bar UPD -> Codes tab for {reward_text}."
        )
        (post_dir / "caption.txt").write_text(caption + "\n", encoding="utf-8")
        (post_dir / "pinned_comment.txt").write_text(pinned_comment + "\n", encoding="utf-8")

        posts.append(
            {
                "id": post_id,
                "archetype": arch["slug"],
                "code": code,
                "enemy_name": enemy_clean,
                "raid_or_event": raid_clean,
                "gameplay_clip": str(gameplay_clip),
                "game_logo": str(game_logo),
                "openmotion_brief": f"{post_id}/openmotion_brief.json",
                "scheduled_slot": f"{run_date} {slot_time}",
                "hook_text": arch["hook_text"],
                "cta_subtitle": reward_text.upper(),
                "story_format": story_format,
                "narration_script": narration_script,
                "caption": caption,
                "pinned_comment": pinned_comment,
                "beats": beats,
                "keyframes": keyframes,
                "clips": clips,
                "output_video": f"{post_id}/final_{code}.mp4",
                "uploaded": False,
            }
        )

    manifest = {
        "schema_version": 4,
        "date": run_date,
        "game_name": game_name,
        "hero_name": hero_clean,
        "hero_ref": str(hero_ref),
        "enemy_name": enemy_clean,
        "enemy_ref": str(enemy_ref),
        "raid_or_event": raid_clean,
        "gameplay_clip": str(gameplay_clip),
        "game_logo": str(game_logo),
        "composition_engine": DEFAULT_COMPOSITION_ENGINE,
        "story_format": story_format,
        "target_duration_s": "45-60s" if story_format == "in-this-town" else "30-35s",
        "expected_handle": _normalize_handle(expected_handle),
        "image_engine": "chatgpt-imagegen",
        "video_model": DEFAULT_VIDEO_MODEL,
        "aspect": "9:16",
        "resolution": "720p",
        "estimated_credits_per_clip": DEFAULT_CREDITS_PER_CLIP,
        "posts": posts,
    }
    validate_game_grounding(manifest, min_unique_fps=min_unique_fps)
    (out_dir / "batch.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Emit ready-to-drop Luau tracking code snippet for the game's Codes config
    luau_lines = [
        f"-- Auto-generated TikTok per-video attribution codes for {game_name} ({run_date})",
        "-- All codes grant the same starter boost and log code_redeemed to LiveTelemetry.",
        "return {",
    ]
    for post in posts:
        luau_lines.append(
            f'\t["{post["code"]}"] = {{ source = "tiktok", postId = "{post["id"]}", reward = "{reward_text}", active = true }},'
        )
    luau_lines.append("}")
    (out_dir / "attribution_codes.luau").write_text("\n".join(luau_lines) + "\n", encoding="utf-8")
    return manifest


def _normalize_handle(handle: str) -> str:
    clean = handle.strip().lstrip("/").lstrip("@").lower()
    return f"@{clean}" if clean else ""


def verify_tiktok_handle(expected_handle: str, observed_hrefs: list[str]) -> str:
    """Fail closed unless the live signed-in TikTok Studio handle matches expected_handle."""
    exp = _normalize_handle(expected_handle)
    if not exp:
        raise RuntimeError("Refusing TikTok upload: --expected-handle is required")
    observed: list[str] = []
    for raw in observed_hrefs:
        m = re.search(r"@([A-Za-z0-9._-]+)", raw or "")
        if m:
            h = f"@{m.group(1).lower()}"
            if h not in observed:
                observed.append(h)
    if not observed:
        raise RuntimeError(
            f"Refusing TikTok upload: no signed-in TikTok handle detected (expected {exp})"
        )
    if exp not in observed:
        raise RuntimeError(
            f"Refusing TikTok upload: signed-in handle {observed[0]} does not match expected {exp}. "
            "Sign into the target game TikTok account first."
        )
    return exp


def enforce_credit_budget(
    *,
    manifest_path: Path,
    max_credits: int,
    credits_per_clip: int = DEFAULT_CREDITS_PER_CLIP,
) -> dict[str, int]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_dir = manifest_path.parent
    pending_clips = 0
    existing_clips = 0
    for post in manifest.get("posts", []):
        for clip in post.get("clips", []):
            p = base_dir / clip["file"]
            if p.exists() and p.stat().st_size > 10_000:
                existing_clips += 1
            else:
                pending_clips += 1
    estimated = pending_clips * credits_per_clip
    if estimated > max_credits:
        raise ValueError(
            f"Estimated Flow credit cost ({estimated} credits for {pending_clips} pending clips) "
            f"exceeds --max-credits ({max_credits}). Raise --max-credits or reduce batch count."
        )
    return {
        "pending_clips": pending_clips,
        "existing_clips": existing_clips,
        "estimated_credits": estimated,
        "max_credits": max_credits,
    }


def _format_ass_ts(sec: float) -> str:
    cs = max(0, int(round(sec * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, c = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _escape_filter_path(path: Path) -> str:
    s = str(path).replace("\\", "\\\\")
    for ch in (":", "'", ",", "[", "]"):
        s = s.replace(ch, f"\\{ch}")
    return s


def write_trending_ass_captions(
    script_text: str,
    total_duration_s: float,
    out_ass: Path,
    *,
    stress_words: set[str] | None = None,
    wpm: float = 264.0,
) -> Path:
    """Write clean Fredoka Bold center-pop ASS captions (NO dark header/footer boxes)."""
    out_ass.parent.mkdir(parents=True, exist_ok=True)
    words = [w for w in script_text.split() if w.strip()]
    if not words:
        words = ["PLAY", "NOW"]
    stress = {w.lower().strip(".,!?\"'") for w in (stress_words or set())} | {
        "secret", "zero", "one", "last", "99", "ninety-nine", "1", "hp", "ultimate", "now", "luck", "win", "shatter"
    }
    chunks: list[str] = []
    i = 0
    while i < len(words):
        w1 = words[i]
        if i + 1 < len(words) and len(w1) <= 4 and len(words[i + 1]) <= 6:
            chunks.append(f"{w1} {words[i + 1]}")
            i += 2
        else:
            chunks.append(w1)
            i += 1
    dur = max(1.0, total_duration_s)
    step = dur / max(1, len(chunks))

    header = "\n".join([
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "WrapStyle: 2",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        # BorderStyle=1 (outline+shadow only, ZERO box!), Fredoka Bold white/yellow at lower-center (~62% down).
        "Style: Pop,Fredoka,86,&H00FFFFFF,&H0033E0FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,7,3,2,60,60,720,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])
    lines = [header]
    for idx, ch in enumerate(chunks):
        t0 = idx * step
        t1 = min(dur, (idx + 1) * step)
        clean_parts = []
        for token in ch.split():
            bare = token.lower().strip(".,!?\"'")
            if bare in stress or token.isupper() or any(c.isdigit() for c in token):
                clean_parts.append(r"{\c&H0033E0FF&}" + token.upper() + r"{\c&H00FFFFFF&}")
            else:
                clean_parts.append(token.lower())
        anim = r"{\fscx78\fscy78\t(0,90,\fscx100\fscy100)}"
        lines.append(f"Dialogue: 0,{_format_ass_ts(t0)},{_format_ass_ts(t1)},Pop,,0,0,0,,{anim}{' '.join(clean_parts)}")
    out_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_ass


def _render_pillow_fallback_mp4(
    out_mp4: Path,
    *,
    camera_style: str,
    label: str,
    duration_s: float = 8.0,
    fps: int = 30,
) -> tuple[Path, Path]:
    """Optional offline 2D perspective fallback ONLY when `--previz-engine pillow-fallback` is explicitly requested."""
    import math
    from PIL import Image, ImageDraw

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    w, h = 540, 960
    total_frames = max(int(round(duration_s * fps)), 30)
    shot_len = max(int(1.8 * fps), 36)

    with tempfile.TemporaryDirectory(prefix="previz-frames-") as td:
        fdir = Path(td)
        start_img_path = out_mp4.with_name(out_mp4.stem + "_start.png")
        end_img_path = out_mp4.with_name(out_mp4.stem + "_end.png")
        for f_idx in range(total_frames):
            t = f_idx / fps
            shot_id = f_idx // shot_len
            u = (f_idx % shot_len) / max(1, shot_len - 1)
            tilt = (-8.0 if shot_id % 3 == 1 else (7.0 if shot_id % 3 == 2 else -2.0))
            horizon_y = int(h * (0.58 + 0.08 * math.sin(u * math.pi + shot_id)))
            im = Image.new("RGB", (w, h), (18, 22, 40) if shot_id % 2 == 0 else (28, 16, 38))
            draw = ImageDraw.Draw(im)
            for row in range(1, 12):
                yy = horizon_y + int((h - horizon_y) * (row / 11.0) ** 1.7)
                draw.line([(0, yy), (w, yy)], fill=(55, 68, 102), width=2)
            for col in range(-6, 7):
                x0 = w // 2 + col * 24
                x1 = w // 2 + col * 140
                draw.line([(x0, horizon_y), (x1, h)], fill=(45, 58, 92), width=2)
            boss_s = 1.0 + 0.35 * u + (0.2 if "climax" in camera_style else 0.0)
            bx = int(w * (0.5 + 0.12 * math.sin(t * 2.5 + shot_id)))
            by = int(horizon_y - 30 * boss_s)
            bw, bh = int(110 * boss_s), int(185 * boss_s)
            draw.rectangle([bx - bw // 2, by - bh, bx + bw // 2, by], fill=(185, 38, 62), outline=(255, 190, 90), width=4)
            hs = 0.9 + 0.75 * u
            hx = int(w * (0.35 + 0.3 * math.cos(t * 3.1)))
            hy = int(h * 0.86 - 40 * u)
            hw, hh = int(78 * hs), int(130 * hs)
            draw.rectangle([hx - hw // 2, hy - hh, hx + hw // 2, hy], fill=(56, 189, 248), outline=(255, 255, 255), width=4)
            draw.rectangle([hx - hw // 3, hy - hh - int(42 * hs), hx + hw // 3, hy - hh], fill=(245, 205, 176), outline=(255, 255, 255), width=3)
            if abs(tilt) > 0.5:
                im = im.rotate(tilt * 0.45, resample=Image.Resampling.BILINEAR, fillcolor=(14, 16, 28))
            frame_file = fdir / f"{f_idx:04d}.png"
            im.save(frame_file)
            if f_idx == 0:
                im.save(start_img_path)
            if f_idx == total_frames - 1:
                im.save(end_img_path)

        proc = subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", str(fps), "-i", str(fdir / "%04d.png"),
                "-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=48000:d={duration_s:.2f}",
                "-vf", "scale=1080:1920:flags=bilinear,format=yuv420p",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-shortest", str(out_mp4),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"previz ffmpeg failed for {out_mp4}: {proc.stderr[-500:]}")
    return start_img_path, end_img_path


def build_town_story_plan(
    *,
    post: dict[str, Any],
    manifest: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Build valid MIT `town-story-engine` script.txt + plan.json with real 3D Roblox sets, cast, and spring acting."""
    narration = str(post.get("narration_script") or "").strip()
    if not narration:
        narration = f"In this world, {manifest.get('enemy_name', 'boss')} rules {manifest.get('raid_or_event', 'raid')}. Now watch me win."
    raw_sentences = [s.strip() for s in re.findall(r"[^.!?]+[.!?\"]*", narration) if s.strip()]
    # Merge tiny micro-sentences (< 6 words, e.g. "And me?") into the following beat so cuts stay >= 1.5s.
    sentences: list[str] = []
    carry = ""
    for sent in raw_sentences:
        merged = f"{carry} {sent}".strip() if carry else sent
        if len(merged.split()) < 6:
            carry = merged
            continue
        sentences.append(merged)
        carry = ""
    if carry:
        if sentences:
            sentences[-1] = f"{sentences[-1]} {carry}".strip()
        else:
            sentences.append(carry)

    sets_cycle = ("maze_gate", "baseplate", "maze_hall", "park", "school_front")
    beats: list[dict[str, Any]] = []
    for idx, line in enumerate(sentences):
        low = line.lower()
        if re.search(r"\b(?:gate|gates|door|doors)\b", low):
            set_name = "maze_gate"
        elif re.search(r"\b(?:school|hall|locker)\b", low):
            set_name = "school_front"
        elif re.search(r"\b(?:park|bench|trees?)\b", low):
            set_name = "park"
        else:
            set_name = sets_cycle[idx % len(sets_cycle)]

        place = {
            "hero": [-3.2, 1.0, -10],
            "rival": [3.8, 0.8, 10],
            "boss": [0.3, -2.8, 0],
        }
        if idx == 0:
            # Start hero further back and sprint forward toward +y so hook moves >= 2.5 studs while facing camera.
            place["hero"] = [-3.2, -3.8, 0]
            do_list = [
                {"who": "hero", "do": "run", "to": [-3.2, 1.0], "at": 0},
                {"who": "hero", "do": "face", "face": "shock", "at": "w3"},
                {"who": "rival", "do": "wave", "at": "w2"},
            ]
        elif idx == len(sentences) - 1:
            do_list = [
                {"who": "hero", "do": "jump", "at": "w1"},
                {"who": "hero", "do": "face", "face": "joy", "at": "w2"},
                {"who": "boss", "do": "face", "face": "worried", "at": "w3"},
            ]
        elif idx % 3 == 1:
            place["rival"] = [3.8, -2.4, 0]
            do_list = [
                {"who": "rival", "do": "walk", "to": [3.8, 0.8], "at": 0},
                {"who": "hero", "do": "face", "face": "angry", "at": "w1"},
                {"who": "boss", "do": "face", "face": "smug", "at": "w2"},
            ]
        elif idx % 3 == 2:
            do_list = [
                {"who": "hero", "do": "fall", "at": "w2"},
                {"who": "hero", "do": "get_up", "at": "w6"},
                {"who": "boss", "do": "face", "face": "grin", "at": "w1"},
            ]
        else:
            place["hero"] = [-3.2, -2.2, 0]
            do_list = [
                {"who": "hero", "do": "run", "to": [-3.2, 1.0], "at": "w0"},
                {"who": "hero", "do": "face", "face": "shock", "at": "w2"},
            ]

        if re.search(r"\bpoint(?:s|ed|ing)?\b", low) and not any(d.get("do") == "point" for d in do_list):
            do_list.append({"who": "rival", "do": "point", "xy": [0.3, -2.8], "at": "w2"})

        n_words = len(line.split())
        cut_indices = [0] + [k for k in range(6, max(7, n_words - 2), 6)]
        shot_targets = ("hero", "boss", "rival")
        shots: list[dict[str, Any]] = []
        for c_idx, w_idx in enumerate(cut_indices):
            target = "hero" if (idx == 0 and c_idx == 0) else shot_targets[(idx + c_idx) % len(shot_targets)]
            az = -8 if target == "hero" else (8 if target == "rival" else 0)
            shots.append(
                {
                    "at": 0 if w_idx == 0 else f"w{w_idx}",
                    "on": target,
                    "size": "medium",
                    "height": "chest",
                    "az": az,
                    "world_az": True,
                    "follow": bool(idx == 0 and c_idx == 0),
                }
            )

        beats.append(
            {
                "text": line,
                "set": set_name,
                "place": place,
                "do": do_list,
                "shots": shots,
                "life": [0, 0],
            }
        )
    plan = {
        "cast": {"hero": "red", "rival": "kai", "boss": "fogg"},
        "beats": beats,
    }
    return " ".join(sentences), plan


def _run_town_story_previz(
    *,
    post: dict[str, Any],
    manifest: dict[str, Any],
    base_dir: Path,
    engine_dir: Path,
    engine_python: Path,
    quality: str = "preview",
    dry_run: bool = False,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> dict[str, Any]:
    """Stage 1 ($0): Render real 3D Roblox avatars, clothing, spring-bounce sets & voice via MIT `town-story-engine`."""
    if not engine_dir.is_dir() or not (engine_dir / "make_video.py").is_file():
        raise FileNotFoundError(
            f"town-story-engine not found at {engine_dir}; set OPENRO_TOWN_STORY_ENGINE or pass --engine-dir"
        )
    post_dir = base_dir / post["id"]
    previz_dir = post_dir / "previz"
    previz_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9_]", "_", f"openro_{manifest.get('game_name', 'game')}_{post['id']}".lower())[:48]
    clip_dir = engine_dir / "bounce" / "clips" / slug
    audio_dir = clip_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    script_text, plan = build_town_story_plan(post=post, manifest=manifest)
    (clip_dir / "script.txt").write_text(script_text + "\n", encoding="utf-8")
    (clip_dir / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    story_py = clip_dir / "story.py"
    if not story_py.exists():
        story_py.write_text(
            'import os, sys\n'
            'sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools"))\n'
            'import plan_story\n'
            'FPS, SEGMENTS, frames_of, build = plan_story.load(os.path.dirname(os.path.abspath(__file__)))\n',
            encoding="utf-8",
        )

    py_bin = str(engine_python if engine_python.is_file() else sys.executable)
    target_sec = "48" if manifest.get("story_format", DEFAULT_STORY_FORMAT) == "in-this-town" else "25"
    prefix = [str(CAPPED_BIN)] if (CAPPED_BIN.is_file() and os.access(CAPPED_BIN, os.X_OK)) else []
    cmd_voice = [py_bin, "make_video.py", "voice", slug, "--target", target_sec]
    cmd_check = [py_bin, "make_video.py", "check", slug]
    cmd_render = prefix + ["timeout", "600", py_bin, "make_video.py", "final" if quality == "final" else "preview", slug]

    out_story = previz_dir / "town_story_3d.mp4"
    if dry_run:
        return {
            "post": post["id"],
            "previz_engine": "town-story-engine",
            "clip_name": slug,
            "plan_json": str(clip_dir / "plan.json"),
            "story_video": str(out_story),
            "commands": [" ".join(cmd_voice), " ".join(cmd_check), " ".join(cmd_render)],
        }

    runner(cmd_voice, cwd=engine_dir, stdin=subprocess.DEVNULL, check=True)
    chk = runner(cmd_check, cwd=engine_dir, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if chk.returncode != 0 or ("0 problem(s)" not in (chk.stdout or "")):
        raise RuntimeError(f"town-story-engine staging check failed for {slug}:\n{chk.stdout}\n{chk.stderr}")
    runner(cmd_render, cwd=engine_dir, stdin=subprocess.DEVNULL, check=True)

    rendered_mp4 = clip_dir / "out.mp4"
    _require_existing_file("town-story-engine output video", rendered_mp4)
    shutil.copy2(rendered_mp4, out_story)
    post["previz_engine"] = "town-story-engine"
    post["story_video"] = str(out_story.relative_to(base_dir))
    post["captions_burned"] = True

    # Slice Stage-1 segments + endpoints for optional Stage-2 Flow Omni enhancement.
    clips_meta = post.get("clips", [])
    total_dur = max(1.0, float(_ffprobe_info(out_story).get("duration") or 12.0))
    seg_dur = total_dur / max(1, len(clips_meta))
    previz_paths: list[str] = []
    for idx, clip in enumerate(clips_meta):
        p_rel = clip.get("previz_file") or f"{post['id']}/previz/{clip['id']}_previz.mp4"
        p_out = base_dir / p_rel
        p_out.parent.mkdir(parents=True, exist_ok=True)
        t0 = idx * seg_dur
        runner(
            prefix + [
                "ffmpeg", "-y", "-ss", f"{t0:.2f}", "-t", f"{seg_dur:.2f}", "-i", str(out_story),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", str(p_out),
            ],
            capture_output=True,
            check=True,
        )
        st_png = p_out.with_name(p_out.stem + "_start.png")
        en_png = p_out.with_name(p_out.stem + "_end.png")
        runner(["ffmpeg", "-y", "-i", str(p_out), "-vframes", "1", str(st_png)], capture_output=True, check=True)
        runner(["ffmpeg", "-y", "-sseof", "-0.1", "-i", str(p_out), "-update", "1", "-vframes", "1", str(en_png)], capture_output=True, check=True)
        clip["previz_file"] = p_rel
        clip["previz_start"] = str(st_png.relative_to(base_dir))
        clip["previz_end"] = str(en_png.relative_to(base_dir))
        previz_paths.append(str(p_out))

    return {
        "post": post["id"],
        "previz_engine": "town-story-engine",
        "story_video": str(out_story),
        "previz_clips": previz_paths,
        "captions_burned": True,
    }


def render_previz(
    *,
    batch_path: Path,
    post_filter: str | None = None,
    dry_run: bool = False,
    previz_engine: str = DEFAULT_PREVIZ_ENGINE,
    engine_dir: Path = DEFAULT_TOWN_STORY_DIR,
    engine_python: Path = DEFAULT_TOWN_STORY_PY,
    quality: str = "preview",
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> dict[str, Any]:
    """Stage 1 ($0): Build real 3D Blender Roblox story previz via `town-story-engine` (or explicit `pillow-fallback`)."""
    if previz_engine not in PREVIZ_ENGINES:
        raise ValueError(f"previz_engine must be one of {PREVIZ_ENGINES} (got {previz_engine!r})")
    manifest = json.loads(batch_path.read_text(encoding="utf-8"))
    base_dir = batch_path.parent
    built: list[dict[str, Any]] = []
    for post in manifest.get("posts", []):
        if post_filter and post["id"] != post_filter:
            continue
        if previz_engine == "town-story-engine":
            built.append(
                _run_town_story_previz(
                    post=post,
                    manifest=manifest,
                    base_dir=base_dir,
                    engine_dir=engine_dir,
                    engine_python=engine_python,
                    quality=quality,
                    dry_run=dry_run,
                    runner=runner,
                )
            )
            continue

        post_dir = base_dir / post["id"]
        narration = str(post.get("narration_script") or "")
        clips_meta = post.get("clips", [])
        story_dur = max(12.0, len(clips_meta) * 8.0)
        ass_path = post_dir / "captions.ass"
        stress = {manifest.get("enemy_name", ""), manifest.get("hero_name", ""), post.get("code", "")}
        if not dry_run:
            write_trending_ass_captions(narration, story_dur, ass_path, stress_words=stress)
            post["captions_ass"] = str(ass_path.relative_to(base_dir))
            previz_paths: list[Path] = []
            for clip in clips_meta:
                p_rel = clip.get("previz_file") or f"{post['id']}/previz/{clip['id']}_previz.mp4"
                p_out = base_dir / p_rel
                st_png, en_png = _render_pillow_fallback_mp4(
                    p_out,
                    camera_style=clip.get("camera", "low_wide_rush"),
                    label=clip["id"],
                    duration_s=8.0,
                )
                clip["previz_file"] = p_rel
                clip["previz_start"] = str(st_png.relative_to(base_dir))
                clip["previz_end"] = str(en_png.relative_to(base_dir))
                previz_paths.append(p_out)
            built.append({"post": post["id"], "previz_engine": "pillow-fallback", "previz_clips": [str(p) for p in previz_paths], "captions_ass": str(ass_path)})
        else:
            built.append({"post": post["id"], "previz_engine": "pillow-fallback", "previz_clips": [str(base_dir / c["previz_file"]) for c in clips_meta], "captions_ass": str(ass_path)})
    if not dry_run:
        batch_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "dry_run": dry_run, "previz_engine": previz_engine, "posts": built}


def assemble_vertical_post(
    *,
    clip_paths: list[Path],
    gameplay_clip: Path,
    game_logo: Path,
    out_path: Path,
    game_name: str,
    code: str,
    hook_text: str,
    cta_subtitle: str = "FREE RARE SUMMON",
    gameplay_seconds: float = 3.5,
    endcard_seconds: float = 2.8,
    captions_ass: Path | None = None,
    narration_script: str = "",
    music_bed: Path | None = None,
    min_unique_fps: float = MIN_UNIQUE_FPS,
    burn_captions: bool = True,
) -> dict[str, Any]:
    if not clip_paths:
        raise ValueError("clip_paths must contain at least one video file")
    for cp in clip_paths:
        _require_existing_file("story clip", cp)
    _require_existing_file("real gameplay clip", gameplay_clip)
    if min_unique_fps > 0:
        verify_gameplay_unique_fps(gameplay_clip, min_unique_fps=min_unique_fps)
    _require_existing_file("centered game logo", game_logo)
    if music_bed is not None:
        _require_existing_file("music bed", music_bed)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    font = _find_bold_font()
    font_opt = f":fontfile='{_escape_drawtext(font)}'" if font else ""

    cmd: list[str] = ["ffmpeg", "-y"]
    filter_parts: list[str] = []
    concat_inputs: list[str] = []

    gp_info = _ffprobe_info(gameplay_clip)
    gp_dur = min(gameplay_seconds, max(0.5, gp_info["duration"]))
    all_video_inputs: list[tuple[Path, dict[str, Any], bool]] = [
        (cp, _ffprobe_info(cp), False) for cp in clip_paths
    ] + [(gameplay_clip, gp_info, True)]

    story_dur = sum(max(0.5, info["duration"]) for _, info, is_gp in all_video_inputs if not is_gp)
    if burn_captions and captions_ass is None and (narration_script.strip() or hook_text.strip()):
        captions_ass = out_path.with_suffix(".ass")
        write_trending_ass_captions(narration_script or hook_text, story_dur + gp_dur, captions_ass)

    for idx, (cp, info, is_gameplay) in enumerate(all_video_inputs):
        cmd.extend(["-i", str(cp)])
        trim_opt = f"trim=duration={gp_dur:.3f},setpts=PTS-STARTPTS," if is_gameplay else ""
        # Scale and center-crop cleanly to 1080x1920 30fps — ZERO header/banner boxes!
        v_chain = (
            f"[{idx}:v]{trim_opt}scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,fps=30,format=yuv420p,setsar=1[v{idx}]"
        )
        filter_parts.append(v_chain)

        if info["has_audio"]:
            atrim = f"atrim=duration={gp_dur:.3f},asetpts=PTS-STARTPTS," if is_gameplay else ""
            filter_parts.append(
                f"[{idx}:a]{atrim}aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo[a{idx}]"
            )
        else:
            dur = gp_dur if is_gameplay else max(0.5, info["duration"])
            filter_parts.append(
                f"anullsrc=channel_layout=stereo:sample_rate=48000:d={dur:.3f}[a{idx}]"
            )
        concat_inputs.append(f"[v{idx}][a{idx}]")

    # Concatenate story + seamless gameplay, then burn clean Fredoka center-pop captions when not already burned.
    story_n = len(all_video_inputs)
    filter_parts.append(f"{''.join(concat_inputs)}concat=n={story_n}:v=1:a=1[vstory_raw][astory]")
    if burn_captions and captions_ass is not None and captions_ass.is_file():
        ass_esc = _escape_filter_path(captions_ass)
        fonts_esc = _escape_filter_path(ASSETS_FONTS_DIR if ASSETS_FONTS_DIR.is_dir() else Path(font).parent if font else Path("/usr/share/fonts"))
        filter_parts.append(f"[vstory_raw]ass='{ass_esc}':fontsdir='{fonts_esc}',format=yuv420p[vstory]")
    else:
        filter_parts.append("[vstory_raw]format=yuv420p[vstory]")

    # Clean centered logo + attribution code wrap-up scene (no ugly cyan border box).
    logo_idx = story_n
    cmd.extend(["-loop", "1", "-t", f"{endcard_seconds:.2f}", "-i", str(game_logo)])
    safe_title = _escape_drawtext(game_name.upper())
    safe_code_lbl = _escape_drawtext(f"CODE: {code}")
    safe_sub = _escape_drawtext(cta_subtitle[:42])
    safe_cta = _escape_drawtext("PLAY ON ROBLOX")
    filter_parts.append(
        f"[{logo_idx}:v]scale=w=540:h=380:force_original_aspect_ratio=decrease,format=rgba[logo_scaled]"
    )
    filter_parts.append(
        f"color=c=0x0b1020:s=1080x1920:r=30:d={endcard_seconds:.2f},format=yuv420p,setsar=1[endcard_bg]"
    )
    filter_parts.append(
        f"[endcard_bg][logo_scaled]overlay=x=(W-w)/2:y=360:shortest=1"
        f",drawtext=text='{safe_cta}'{font_opt}:fontsize=42:fontcolor=0x38bdf8:borderw=4:bordercolor=black:x=(w-text_w)/2:y=780"
        f",drawtext=text='{safe_title}'{font_opt}:fontsize=64:fontcolor=white:borderw=5:bordercolor=black:x=(w-text_w)/2:y=860"
        f",drawtext=text='{safe_code_lbl}'{font_opt}:fontsize=80:fontcolor=0xffe033:borderw=6:bordercolor=black:x=(w-text_w)/2:y=985"
        f",drawtext=text='{safe_sub}'{font_opt}:fontsize=38:fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=1120,format=yuv420p[vend]"
    )
    filter_parts.append(f"anullsrc=channel_layout=stereo:sample_rate=48000:d={endcard_seconds:.2f}[aend]")
    filter_parts.append("[vstory][astory][vend][aend]concat=n=2:v=1:a=1[vcat][acat_raw]")

    if music_bed is not None:
        m_idx = logo_idx + 1
        total_dur = story_dur + gp_dur + endcard_seconds
        cmd.extend(["-stream_loop", "-1", "-i", str(music_bed)])
        filter_parts.append(
            f"[{m_idx}:a]atrim=duration={total_dur:.3f},asetpts=PTS-STARTPTS,volume=-10dB,aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo[mbed]"
        )
        filter_parts.append("[acat_raw][mbed]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-14.0:TP=-1.5:LRA=7.0[aout]")
    else:
        filter_parts.append("[acat_raw]loudnorm=I=-14.0:TP=-1.5:LRA=7.0[aout]")

    tmp_out = out_path.with_suffix(".tmp.mp4")
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vcat]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(tmp_out),
        ]
    )

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg assemble failed: {proc.stderr[-800:]}")
    tmp_out.replace(out_path)

    probed = _ffprobe_info(out_path)
    raw = out_path.read_bytes()
    receipt = {
        "ok": True,
        "out": str(out_path),
        "code": code,
        "game_name": game_name,
        "gameplay_clip": str(gameplay_clip),
        "game_logo": str(game_logo),
        "composition_engine": DEFAULT_COMPOSITION_ENGINE,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        **probed,
    }
    out_path.with_suffix(".receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def render_keyframes(
    *,
    batch_path: Path,
    chatgpt_cli: Path,
    dry_run: bool = False,
    post_filter: str | None = None,
) -> dict[str, Any]:
    manifest = json.loads(batch_path.read_text(encoding="utf-8"))
    validate_game_grounding(manifest)
    base_dir = batch_path.parent
    hero_ref = Path(manifest["hero_ref"])
    enemy_ref = Path(manifest["enemy_ref"])
    planned: list[dict[str, str]] = []
    rendered = 0
    skipped = 0

    for post in manifest.get("posts", []):
        if post_filter and post["id"] != post_filter:
            continue
        for kf in post.get("keyframes", []):
            out_png = base_dir / kf["file"]
            if out_png.exists() and out_png.stat().st_size > 10_000:
                skipped += 1
                continue
            out_png.parent.mkdir(parents=True, exist_ok=True)
            refs = [Path(r) for r in kf.get("refs", [str(hero_ref), str(enemy_ref)])]
            cmd = [
                sys.executable,
                str(chatgpt_cli),
                kf["prompt"],
                "--mode",
                "edit",
            ]
            for r_path in refs:
                cmd.extend(["--ref-image", str(r_path)])
            cmd.extend([
                "--submit-method",
                "keyboard-button",
                "-o",
                str(out_png),
                "--json",
            ])
            planned.append({"post": post["id"], "keyframe": kf["id"], "out": str(out_png), "cmd": " ".join(cmd)})
            if not dry_run:
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=KEYFRAME_TIMEOUT_S)
                except subprocess.TimeoutExpired:
                    raise RuntimeError(f"chatgpt-imagegen gave no {kf['file']} within {KEYFRAME_TIMEOUT_S}s") from None
                if proc.returncode != 0:
                    raise RuntimeError(f"chatgpt-imagegen failed for {kf['file']} (exit {proc.returncode}): {proc.stderr or proc.stdout}")
                rendered += 1

    return {
        "ok": True,
        "dry_run": dry_run,
        "planned_keyframes": len(planned),
        "rendered_keyframes": rendered,
        "skipped_existing": skipped,
        "items": planned,
    }


def render_clips(
    *,
    batch_path: Path,
    max_credits: int,
    project_url: str | None,
    cdp_url: str,
    dry_run: bool = False,
    post_filter: str | None = None,
    enhance_mode: str = "auto",
) -> dict[str, Any]:
    budget = enforce_credit_budget(manifest_path=batch_path, max_credits=max_credits)
    manifest = json.loads(batch_path.read_text(encoding="utf-8"))
    validate_game_grounding(manifest, min_unique_fps=0.0)
    base_dir = batch_path.parent
    hero_ref = Path(manifest["hero_ref"])
    enemy_ref = Path(manifest["enemy_ref"])
    planned: list[dict[str, Any]] = []
    rendered = 0

    for post in manifest.get("posts", []):
        if post_filter and post["id"] != post_filter:
            continue
        kf_map = {k["id"]: base_dir / k["file"] for k in post.get("keyframes", [])}
        for clip in post.get("clips", []):
            out_mp4 = base_dir / clip["file"]
            if out_mp4.exists() and out_mp4.stat().st_size > 10_000:
                continue
            out_mp4.parent.mkdir(parents=True, exist_ok=True)
            previz_rel = clip.get("previz_file")
            previz_path = (base_dir / previz_rel) if previz_rel else None
            use_video_ref = (
                enhance_mode == "video-ref"
                or (enhance_mode == "auto" and previz_path is not None and previz_path.is_file())
            )
            cmd = [
                sys.executable,
                str(FLOW_SCRIPT),
                clip["prompt"],
                "-o",
                str(out_mp4),
            ]
            if use_video_ref and previz_path is not None and previz_path.is_file():
                cmd.extend([
                    "--mode", "ingredients",
                    "--video-ref", str(previz_path),
                    "--ingredient", str(hero_ref),
                    "--ingredient", str(enemy_ref),
                ])
            else:
                start_kf = (base_dir / clip["previz_start"]) if clip.get("previz_start") and (base_dir / clip["previz_start"]).is_file() else kf_map[clip["start_keyframe"]]
                end_kf = (base_dir / clip["previz_end"]) if clip.get("previz_end") and (base_dir / clip["previz_end"]).is_file() else (kf_map.get(clip["end_keyframe"]) if clip.get("end_keyframe") else None)
                cmd.extend(["--mode", "frames", "--start-image", str(start_kf)])
                if end_kf:
                    cmd.extend(["--end-image", str(end_kf)])
            cmd.extend([
                "--model",
                manifest.get("video_model", DEFAULT_VIDEO_MODEL),
                "--aspect",
                manifest.get("aspect", "9:16"),
                "--resolution",
                manifest.get("resolution", "720p"),
                "--cdp-url",
                cdp_url,
            ])
            if project_url:
                cmd.extend(["--project-url", project_url])
            planned.append({"post": post["id"], "clip": clip["id"], "out": str(out_mp4), "stage2_mode": "video-ref" if use_video_ref else "frames"})
            if not dry_run:
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                if proc.returncode != 0:
                    raise RuntimeError(f"flow_omni_video failed for {clip['file']}: {proc.stderr or proc.stdout}")
                rendered += 1

    return {
        "ok": True,
        "dry_run": dry_run,
        **budget,
        "rendered_clips": rendered,
        "items": planned,
    }


# What TikTok Studio shows once a submit really happened.
SUBMITTED = {
    "draft": re.compile(r"draft (has been |was )?saved|saved (as|to) drafts?", re.I),
    "publish": re.compile(
        r"video (has been |was )?(published|posted)|(published|posted) successfully|your video is being (uploaded|posted)",
        re.I,
    ),
}


def _submit(page: Any, button: Any, name: str, mode: str) -> bool:
    """Click the submit button and wait up to 30s for a visible success state."""
    if button.count() == 0 or not button.is_enabled():
        raise RuntimeError(f"TikTok '{name}' button is missing or disabled after upload; nothing was submitted")
    button.click()
    for _ in range(60):
        page.wait_for_timeout(500)
        if "/tiktokstudio/content" in page.url or page.get_by_text(SUBMITTED[mode]).first.is_visible():
            return True
    return False


def upload_to_tiktok_studio(
    *,
    video_path: Path,
    caption: str,
    expected_handle: str,
    cdp_url: str = "http://127.0.0.1:9222",
    mode: str = "draft",
    armed: bool = False,
    dry_run: bool = False,
    ledger_path: Path | None = None,
    code: str = "",
) -> dict[str, Any]:
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if mode in ("publish", "schedule") and not armed:
        raise RuntimeError(
            f"Refusing live TikTok {mode}: pass --armed only after explicit owner approval."
        )
    if mode not in SUBMITTED:
        raise ValueError(f"Unsupported upload mode: {mode} (draft or publish)")

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp_url)
        ctx = browser.contexts[0]
        page = open_quiet_page(browser, ctx, group="TikTok Studio")
        try:
            page.goto("https://www.tiktok.com/tiktokstudio", wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3500)
            handles = list(
                page.evaluate("() => Array.from(document.querySelectorAll('a[href*=\"/@\"]')).map(a => a.getAttribute('href') || '')")
            )
            verified_handle = verify_tiktok_handle(expected_handle, handles)

            if dry_run:
                return {
                    "ok": True,
                    "dry_run": True,
                    "verified_handle": verified_handle,
                    "mode": mode,
                    "video": str(video_path),
                    "caption_preview": caption[:120],
                }

            page.goto("https://www.tiktok.com/tiktokstudio/upload", wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3500)
            if hasattr(page, "get_by_role"):
                discard_btn = page.get_by_role("button", name=re.compile(r"^Discard$", re.I)).first
                if discard_btn.count() > 0 and discard_btn.is_visible():
                    discard_btn.click()
                    page.wait_for_timeout(1200)
                    modal_discard = page.locator(
                        ".TUXModal-overlay button, [role='dialog'] button, [data-floating-ui-portal] button",
                        has_text=re.compile(r"^Discard$", re.I),
                    ).first
                    if modal_discard.count() > 0 and modal_discard.is_visible():
                        modal_discard.click()
                        page.wait_for_timeout(1200)
            file_input = page.locator("input[type='file']").first
            file_input.set_input_files(str(video_path))
            page.wait_for_timeout(3000)

            caption_box = page.locator("div[contenteditable='true']").first
            if caption_box.count() > 0:
                caption_box.click()
                page.keyboard.press("Control+A")
                page.keyboard.type(caption, delay=10)
                page.wait_for_timeout(1200)

            button = (
                page.locator("button", has_text="Save draft").first
                if mode == "draft"
                else page.locator("button", has_text=re.compile(r"^Post$", re.I)).last
            )
            # Wait up to 75s for TikTok Studio to finish transcoding before Save draft / Post becomes enabled.
            for _ in range(75):
                if button.count() > 0 and button.is_enabled():
                    break
                page.wait_for_timeout(1000)

            if mode == "draft":
                confirmed, action_taken = _submit(page, button, "Save draft", mode), "saved_draft"
            else:
                confirmed, action_taken = _submit(page, button, "Post", mode), "published"

            record = {
                "ok": confirmed,
                "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
                "verified_handle": verified_handle,
                "mode": mode,
                "action": action_taken if confirmed else "unconfirmed",
                "code": code,
                "video": str(video_path),
                "sha256": hashlib.sha256(video_path.read_bytes()).hexdigest(),
            }
            if ledger_path:
                ledger_path.parent.mkdir(parents=True, exist_ok=True)
                with open(ledger_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record) + "\n")
            if not confirmed:
                # It may still have gone through, so it is written down and never retried blindly.
                raise RuntimeError(f"TikTok did not confirm the {mode}; check TikTok Studio before trying again")
            return record
        finally:
            page.close()


def batch_status(batch_path: Path) -> dict[str, Any]:
    manifest = json.loads(batch_path.read_text(encoding="utf-8"))
    base_dir = batch_path.parent
    posts = manifest.get("posts", [])
    kf_ready = 0
    kf_total = 0
    clip_ready = 0
    clip_total = 0
    assembled = 0
    uploaded = 0

    for post in posts:
        for kf in post.get("keyframes", []):
            kf_total += 1
            p = base_dir / kf["file"]
            if p.exists() and p.stat().st_size > 10_000:
                kf_ready += 1
        for clip in post.get("clips", []):
            clip_total += 1
            p = base_dir / clip["file"]
            if p.exists() and p.stat().st_size > 10_000:
                clip_ready += 1
        out_vid = base_dir / post["output_video"]
        if out_vid.exists() and out_vid.stat().st_size > 10_000:
            assembled += 1
        if post.get("uploaded"):
            uploaded += 1

    return {
        "ok": True,
        "date": manifest.get("date"),
        "game_name": manifest.get("game_name"),
        "expected_handle": manifest.get("expected_handle"),
        "video_model": manifest.get("video_model"),
        "total_posts": len(posts),
        "keyframes_ready": f"{kf_ready}/{kf_total}",
        "clips_ready": f"{clip_ready}/{clip_total}",
        "assembled_posts": assembled,
        "uploaded_posts": uploaded,
        "remaining_estimated_credits": (clip_total - clip_ready) * int(manifest.get("estimated_credits_per_clip", DEFAULT_CREDITS_PER_CLIP)),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Open-Ro TikTok Content Machine (ChatGPT Image Gen + Google Flow Omni 1.2)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="Scaffold a 4-6 post daily batch and attribution_codes.luau")
    p_plan.add_argument("--game", required=True)
    p_plan.add_argument("--hero", required=True)
    p_plan.add_argument("--hero-ref", required=True, type=Path)
    p_plan.add_argument("--enemy", required=True, help="Real in-game enemy or boss name (never generic)")
    p_plan.add_argument("--enemy-ref", required=True, type=Path, help="Real in-game enemy/boss reference image")
    p_plan.add_argument("--raid-or-event", required=True, help="Real in-game raid, boss fight, or live event")
    p_plan.add_argument("--gameplay-clip", required=True, type=Path, help="Real Studio gameplay clip from the actual game")
    p_plan.add_argument("--game-logo", required=True, type=Path, help="Game logo PNG for centered wrap-up + CTA scene")
    p_plan.add_argument("--composition-engine", default=DEFAULT_COMPOSITION_ENGINE, help="Polished composition engine (openmotion)")
    p_plan.add_argument("--story-format", choices=STORY_FORMATS, default=DEFAULT_STORY_FORMAT, help="45-60s 11-beat 'in-this-town' (default) or 30-35s 'sanji-30s'")
    p_plan.add_argument("--min-unique-fps", type=float, default=MIN_UNIQUE_FPS, help="Fail if gameplay clip unique FPS via mpdecimate is below this floor (default 18.0)")
    p_plan.add_argument("--out", required=True, type=Path)
    p_plan.add_argument("--count", type=int, default=5)
    p_plan.add_argument("--code-prefix", default="ACL")
    p_plan.add_argument("--expected-handle", default="@harmony.games.rblx")
    p_plan.add_argument("--reward", default="500 Coins + 1 Free Rare Summon")
    p_plan.add_argument("--start-index", type=int, default=1)

    p_previz = sub.add_parser("render-previz", help="Stage 1 ($0): build real 3D Blender Roblox story previz via town-story-engine")
    p_previz.add_argument("--batch", required=True, type=Path)
    p_previz.add_argument("--previz-engine", choices=PREVIZ_ENGINES, default=DEFAULT_PREVIZ_ENGINE)
    p_previz.add_argument("--engine-dir", type=Path, default=DEFAULT_TOWN_STORY_DIR)
    p_previz.add_argument("--engine-python", type=Path, default=DEFAULT_TOWN_STORY_PY)
    p_previz.add_argument("--quality", choices=["preview", "final"], default="preview")
    p_previz.add_argument("--post", help="Optional single post id")
    p_previz.add_argument("--dry-run", action="store_true")

    p_kf = sub.add_parser("render-keyframes", help="Generate character-consistent 9:16 keyframes via chatgpt-imagegen")
    p_kf.add_argument("--batch", required=True, type=Path)
    p_kf.add_argument("--chatgpt-cli", type=Path, default=Path(os.environ.get("CHATGPT_IMAGEGEN_CLI", str(DEFAULT_CHATGPT_CLI))))
    p_kf.add_argument("--post", help="Optional single post id")
    p_kf.add_argument("--dry-run", action="store_true")

    p_cl = sub.add_parser("render-clips", help="Stage 2: enhance Stage-1 previz or keyframes via Google Flow Omni 1.2 Flash")
    p_cl.add_argument("--batch", required=True, type=Path)
    p_cl.add_argument("--max-credits", type=int, default=450)
    p_cl.add_argument("--project-url", default=os.environ.get("OPENRO_FLOW_PROJECT_URL"))
    p_cl.add_argument("--cdp-url", default=os.environ.get("OPENRO_CDP_URL", "http://127.0.0.1:9222"))
    p_cl.add_argument("--enhance-mode", choices=["auto", "video-ref", "frames"], default="auto")
    p_cl.add_argument("--post", help="Optional single post id")
    p_cl.add_argument("--dry-run", action="store_true")

    p_asm = sub.add_parser("assemble", help="Stage 3: assemble 1080x1920 vertical MP4s with Fredoka captions + gameplay + logo wrap-up")
    p_asm.add_argument("--batch", required=True, type=Path)
    p_asm.add_argument("--post", help="Optional single post id")
    p_asm.add_argument("--music-bed", type=Path, help="Optional instrumental music bed ducked -10 dB")
    p_asm.add_argument("--min-unique-fps", type=float, default=MIN_UNIQUE_FPS)

    p_up = sub.add_parser("upload", help="Account-locked TikTok Studio upload (draft by default)")
    p_up.add_argument("--batch", required=True, type=Path)
    p_up.add_argument("--post", required=True, help="Post id to upload")
    p_up.add_argument("--mode", choices=["draft", "publish"], default="draft")
    p_up.add_argument("--armed", action="store_true", help="Required alongside --mode publish (owner approval gate)")
    p_up.add_argument("--cdp-url", default=os.environ.get("OPENRO_CDP_URL", "http://127.0.0.1:9222"))
    p_up.add_argument("--dry-run", action="store_true")

    p_st = sub.add_parser("status", help="Show daily batch quota and credit status")
    p_st.add_argument("--batch", required=True, type=Path)
    p_st.add_argument("--json", action="store_true")

    p_chk = sub.add_parser("check-grounding", help="Verify batch.json names real in-game enemy, ref image, raid/event, and >=18 unique FPS gameplay")
    p_chk.add_argument("--batch", required=True, type=Path)
    p_chk.add_argument("--min-unique-fps", type=float, default=MIN_UNIQUE_FPS)

    args = ap.parse_args(argv)

    if args.cmd == "plan":
        manifest = create_daily_batch(
            game_name=args.game,
            hero_name=args.hero,
            hero_ref=args.hero_ref,
            enemy_name=args.enemy,
            enemy_ref=args.enemy_ref,
            raid_or_event=args.raid_or_event,
            gameplay_clip=args.gameplay_clip,
            game_logo=args.game_logo,
            out_dir=args.out,
            count=args.count,
            code_prefix=args.code_prefix,
            expected_handle=args.expected_handle,
            reward_text=args.reward,
            start_index=args.start_index,
            composition_engine=args.composition_engine,
            story_format=args.story_format,
            min_unique_fps=args.min_unique_fps,
        )
        print(json.dumps({"ok": True, "batch": str(args.out / "batch.json"), "posts": len(manifest["posts"]), "story_format": manifest["story_format"], "codes": [p["code"] for p in manifest["posts"]]}, indent=2))
        return 0

    if args.cmd == "render-previz":
        res = render_previz(
            batch_path=args.batch,
            post_filter=args.post,
            dry_run=args.dry_run,
            previz_engine=args.previz_engine,
            engine_dir=args.engine_dir,
            engine_python=args.engine_python,
            quality=args.quality,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "check-grounding":
        manifest = json.loads(args.batch.read_text(encoding="utf-8"))
        validate_game_grounding(manifest, min_unique_fps=args.min_unique_fps)
        print(
            json.dumps(
                {
                    "ok": True,
                    "enemy_name": manifest["enemy_name"],
                    "raid_or_event": manifest["raid_or_event"],
                    "gameplay_clip": manifest["gameplay_clip"],
                    "game_logo": manifest["game_logo"],
                    "composition_engine": manifest["composition_engine"],
                    "posts": len(manifest["posts"]),
                },
                indent=2,
            )
        )
        return 0

    if args.cmd == "render-keyframes":
        res = render_keyframes(batch_path=args.batch, chatgpt_cli=args.chatgpt_cli, dry_run=args.dry_run, post_filter=args.post)
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "render-clips":
        res = render_clips(
            batch_path=args.batch,
            max_credits=args.max_credits,
            project_url=args.project_url,
            cdp_url=args.cdp_url,
            dry_run=args.dry_run,
            post_filter=args.post,
            enhance_mode=args.enhance_mode,
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "assemble":
        manifest = json.loads(args.batch.read_text(encoding="utf-8"))
        validate_game_grounding(manifest, min_unique_fps=args.min_unique_fps)
        base_dir = args.batch.parent
        results = []
        for post in manifest.get("posts", []):
            if args.post and post["id"] != args.post:
                continue
            clips = [base_dir / c["file"] for c in post.get("clips", [])]
            story_vid = (base_dir / post["story_video"]) if post.get("story_video") else None
            # Prefer Omni-enhanced clips if all rendered, else cleanly use town-story-engine's rendered 3D out.mp4.
            use_story_vid = story_vid is not None and story_vid.is_file() and not all(p.is_file() for p in clips)
            ass_rel = post.get("captions_ass")
            rec = assemble_vertical_post(
                clip_paths=[story_vid] if use_story_vid else clips,
                gameplay_clip=Path(post.get("gameplay_clip") or manifest["gameplay_clip"]),
                game_logo=Path(post.get("game_logo") or manifest["game_logo"]),
                out_path=base_dir / post["output_video"],
                game_name=manifest["game_name"],
                code=post["code"],
                hook_text=post["hook_text"],
                cta_subtitle=post.get("cta_subtitle", "FREE RARE SUMMON"),
                captions_ass=(base_dir / ass_rel) if ass_rel else None,
                narration_script=str(post.get("narration_script") or ""),
                music_bed=args.music_bed,
                min_unique_fps=args.min_unique_fps,
                burn_captions=not (use_story_vid and bool(post.get("captions_burned", False))),
            )
            results.append(rec)
        print(json.dumps({"ok": True, "assembled": len(results), "results": results}, indent=2))
        return 0

    if args.cmd == "upload":
        manifest = json.loads(args.batch.read_text(encoding="utf-8"))
        base_dir = args.batch.parent
        target = next((p for p in manifest.get("posts", []) if p["id"] == args.post), None)
        if not target:
            raise ValueError(f"Post id not found in batch: {args.post}")
        rec = upload_to_tiktok_studio(
            video_path=base_dir / target["output_video"],
            caption=target["caption"],
            expected_handle=manifest["expected_handle"],
            cdp_url=args.cdp_url,
            mode=args.mode,
            armed=args.armed,
            dry_run=args.dry_run,
            ledger_path=base_dir / "tiktok-ledger.jsonl",
            code=target["code"],
        )
        print(json.dumps(rec, indent=2))
        return 0

    if args.cmd == "status":
        st = batch_status(args.batch)
        if args.json:
            print(json.dumps(st, indent=2))
        else:
            print(
                f"TikTok Machine ({st['date']}) — {st['game_name']} [{st['expected_handle']}]\n"
                f"  posts={st['total_posts']}  keyframes={st['keyframes_ready']}  "
                f"clips={st['clips_ready']}  assembled={st['assembled_posts']}  uploaded={st['uploaded_posts']}\n"
                f"  model={st['video_model']}  est_remaining_credits={st['remaining_estimated_credits']}"
            )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())