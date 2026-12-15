#!/usr/bin/env python3
"""Open-Ro TikTok Content Machine (on-demand playbook workflow; ChatGPT Image Gen + Google Flow Omni 1.2 Flash).

On-demand CLI workflow (never a background cron/daemon) for generating 4-6 post
batches of vertical (9:16) 25-30s Roblox story TikToks following
the 5-beat Core-Loop Story Arc with per-video in-game attribution codes:
  1. plan             - create batch.json (4-6 posts), captions, pinned comments,
                        and attribution_codes.luau for the game's Codes modal
  2. render-keyframes - generate character-consistent 9:16 keyframes via chatgpt-imagegen
  3. render-clips     - animate keyframes into 720p 9:16 clips with Google Flow Omni 1.2 Flash
                        (fail-closed --max-credits cap)
  4. assemble         - stitch clips + TikTok-safe-zone hook & CTA end-card + -14 LUFS audio
                        via ffmpeg and verify with ffprobe
  5. upload           - account-locked TikTok Studio uploader/scheduler over CDP 9222
                        (hard-refuses wrong account handle; requires --armed for live publish)
  6. status           - report daily quota, credits, assembled MP4s, and uploaded posts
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
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from cdp_quiet_tab import open_quiet_page  # noqa: E402
FLOW_SCRIPT = HERE / "flow_omni_video.py"
DEFAULT_CHATGPT_CLI = Path.home() / ".agents" / "skills" / "chatgpt-image-gen" / "chatgpt-imagegen"
DEFAULT_VIDEO_MODEL = "Omni 1.2 Flash"
DEFAULT_COMPOSITION_ENGINE = "openmotion"
DEFAULT_CREDITS_PER_CLIP = 24
DEFAULT_SLOTS = ("09:00", "12:30", "16:00", "19:30", "21:30", "23:00")
ROBLOX_R6_POSITIVE_TRAITS = (
    "blocky Roblox R6 proportions (2x2x1 torso, flush 1x2x1 legs, "
    "solid 1x2x1 beveled rectangular block hands, 1.2x1.2x1.2 rounded barrel head "
    "with flat 2D face decal, glossy SmoothPlastic)"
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


def validate_game_grounding(manifest: dict[str, Any]) -> None:
    """Fail closed unless batch.json grounds every post in real enemy, gameplay clip, game logo, and OpenMotion."""
    enemy = _check_non_generic("enemy_name", str(manifest.get("enemy_name", "")))
    raid = _check_non_generic("raid_or_event", str(manifest.get("raid_or_event", "")))
    _require_existing_file("hero reference image", manifest.get("hero_ref", ""))
    _require_existing_file("enemy reference image", manifest.get("enemy_ref", ""))
    _require_existing_file("real gameplay clip", manifest.get("gameplay_clip", ""))
    _require_existing_file("centered game logo", manifest.get("game_logo", ""))
    engine = str(manifest.get("composition_engine", "")).strip().lower()
    if engine != DEFAULT_COMPOSITION_ENGINE:
        raise ValueError(
            f"composition_engine must be {DEFAULT_COMPOSITION_ENGINE!r} for polished short-story edits (got {engine!r})"
        )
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
        for bad in ("giant rival shadows", "floor 50 demon boss", "giant miniboss", "shadow bosses"):
            if bad in joined:
                raise ValueError(f"Post {post.get('id')} contains banned generic-slop villain phrase {bad!r}")
        beat_names = {str(b.get("beat", "")) for b in post.get("beats", [])}
        if "gameplay_cut" not in beat_names or "logo_wrapup" not in beat_names:
            raise ValueError(
                f"Post {post.get('id')} must include 'gameplay_cut' and 'logo_wrapup' beats (got {sorted(beat_names)})"
            )
        _require_existing_file(f"post {post.get('id')} gameplay clip", post.get("gameplay_clip", manifest.get("gameplay_clip", "")))
        _require_existing_file(f"post {post.get('id')} game logo", post.get("game_logo", manifest.get("game_logo", "")))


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
) -> dict[str, Any]:
    return {
        "schema": "openmotion_brief_v1",
        "composition_engine": DEFAULT_COMPOSITION_ENGINE,
        "mcp_workflows": ["openmotion-director", "openmotion-production"],
        "format": {"width": 1080, "height": 1920, "fps": 30, "lufs": -14.0},
        "post_id": post_id,
        "game_name": game_name,
        "code": code,
        "hook_text": hook_text,
        "scenes": [
            *[
                {"order": idx + 1, "kind": "ai_story_clip", "id": c["id"], "file": str(base_dir / c["file"])}
                for idx, c in enumerate(clips)
            ],
            {
                "order": len(clips) + 1,
                "kind": "real_gameplay_cut",
                "file": str(gameplay_clip),
                "badge": f"REAL GAMEPLAY · {game_name.upper()}",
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
    date_str: str | None = None,
) -> dict[str, Any]:
    if not (1 <= count <= 12):
        raise ValueError("count must be between 1 and 12")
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
                "start_keyframe": "k1_hook",
                "end_keyframe": "k2_conflict",
                "prompt": _one_line(
                    f"Fast-paced Roblox action cuts in {raid_clean} (no shot held over 2.5 seconds): {hero_clean} sprints straight toward the camera "
                    f"on frame 1, quick cut to {arch['weak_scene']}, quick whip-cut into {arch['conflict_scene']}. "
                    f'Energetic young gamer narrator says: "{arch["clip1_dialogue"]}" '
                    f"Sound: punchy anime swoosh, fast footsteps, {enemy_clean} impact boom, high-energy bass drop. Keep frame free of text and watermarks."
                ),
            },
            {
                "id": "clip_2_turn",
                "file": f"{post_id}/clips/clip_2_turn.mp4",
                "start_keyframe": "k2_conflict",
                "end_keyframe": "k3_comeback",
                "prompt": _one_line(
                    f"Rapid 2-second kinetic cuts in {raid_clean}: {enemy_clean}'s shockwave knocks {hero_clean} back, close-up on comeback activation, "
                    f"explosive camera push-in as {arch['comeback_scene']}. "
                    f'Energetic young gamer narrator says: "{arch["clip2_dialogue"]}" '
                    f"Sound: dramatic glass crack, rising power charge, massive mythic reveal chime and thunder boom. Keep frame free of text and watermarks."
                ),
            },
            {
                "id": "clip_3_payoff",
                "file": f"{post_id}/clips/clip_3_payoff.mp4",
                "start_keyframe": "k3_comeback",
                "end_keyframe": "k4_payoff",
                "prompt": _one_line(
                    f"Rapid 2-second climax cuts in {raid_clean}: blazing ultimate slash sweeps {enemy_clean}, boss shatters into glowing loot sparks, "
                    f"{hero_clean} lands into {arch['payoff_scene']}. "
                    f'Energetic young gamer narrator says: "{arch["clip3_dialogue"]}" '
                    f"Sound: crisp blade impact, triumphant chord swell, coin shower sparkle. Keep frame free of text and watermarks."
                ),
            },
        ]

        beats = [
            {"beat": "hook", "window": "0-3s", "goal": arch["hook_scene"]},
            {"beat": "weak_start", "window": "3-8s", "goal": arch["weak_scene"]},
            {"beat": "conflict", "window": "8-14s", "goal": arch["conflict_scene"]},
            {"beat": "comeback", "window": "14-20s", "goal": arch["comeback_scene"]},
            {"beat": "gameplay_cut", "window": "20-23.5s", "goal": f"Real Studio gameplay clip from {game_name} ({gameplay_clip.name})"},
            {"beat": "logo_wrapup", "window": "23.5-26.5s", "goal": f"Centered {game_logo.name} wrap-up + CTA CODE: {code}"},
        ]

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
        "schema_version": 3,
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
        "expected_handle": _normalize_handle(expected_handle),
        "image_engine": "chatgpt-imagegen",
        "video_model": DEFAULT_VIDEO_MODEL,
        "aspect": "9:16",
        "resolution": "720p",
        "estimated_credits_per_clip": DEFAULT_CREDITS_PER_CLIP,
        "posts": posts,
    }
    validate_game_grounding(manifest)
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
) -> dict[str, Any]:
    if not clip_paths:
        raise ValueError("clip_paths must contain at least one video file")
    for cp in clip_paths:
        _require_existing_file("story clip", cp)
    _require_existing_file("real gameplay clip", gameplay_clip)
    _require_existing_file("centered game logo", game_logo)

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

    for idx, (cp, info, is_gameplay) in enumerate(all_video_inputs):
        cmd.extend(["-i", str(cp)])
        trim_opt = f"trim=duration={gp_dur:.3f},setpts=PTS-STARTPTS," if is_gameplay else ""
        # Scale and center-crop every clip to crisp 1080x1920 30fps
        v_chain = (
            f"[{idx}:v]{trim_opt}scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,fps=30,format=yuv420p,setsar=1"
        )
        # On clip 0, burn the 0-2.5s high-contrast hook text in the TikTok safe zone
        if idx == 0 and hook_text.strip():
            safe_hook = _escape_drawtext(hook_text.strip())
            v_chain += (
                f",drawtext=text='{safe_hook}'{font_opt}:fontsize=56:fontcolor=white"
                f":borderw=5:bordercolor=black:box=1:boxcolor=black@0.55:boxborderw=18"
                f":x=(w-text_w)/2:y=320:enable='between(t,0,2.5)'"
            )
        # Persistent top safe-zone badge distinguishing AI story vs real Studio gameplay
        badge = f"REAL GAMEPLAY · {game_name.upper()}" if is_gameplay else f"PLAY: {game_name}"
        safe_game = _escape_drawtext(badge)
        v_chain += (
            f",drawtext=text='{safe_game}'{font_opt}:fontsize=34:fontcolor=white"
            f":borderw=3:bordercolor=black:box=1:boxcolor=0x0b1020@0.72:boxborderw=12"
            f":x=(w-text_w)/2:y=155[v{idx}]"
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

    # Generate crisp 1080x1920 wrap-up scene with centered game logo + attribution code
    logo_idx = len(all_video_inputs)
    cmd.extend(["-loop", "1", "-t", f"{endcard_seconds:.2f}", "-i", str(game_logo)])
    end_idx = logo_idx
    safe_title = _escape_drawtext(game_name.upper())
    safe_code_lbl = _escape_drawtext(f"CODE: {code}")
    safe_sub = _escape_drawtext(cta_subtitle[:42])
    safe_cta = _escape_drawtext("SEARCH ON ROBLOX NOW")
    filter_parts.append(
        f"[{logo_idx}:v]scale=w=520:h=360:force_original_aspect_ratio=decrease,format=rgba[logo_scaled]"
    )
    filter_parts.append(
        f"color=c=0x0b1020:s=1080x1920:r=30:d={endcard_seconds:.2f},format=yuv420p,setsar=1"
        f",drawbox=x=90:y=260:w=900:h=1180:color=0x16223d@0.95:t=fill"
        f",drawbox=x=90:y=260:w=900:h=1180:color=0x38bdf8@0.95:t=6[endcard_bg]"
    )
    filter_parts.append(
        f"[endcard_bg][logo_scaled]overlay=x=(W-w)/2:y=320:shortest=1"
        f",drawtext=text='{safe_cta}'{font_opt}:fontsize=40:fontcolor=0x38bdf8:x=(w-text_w)/2:y=740"
        f",drawtext=text='{safe_title}'{font_opt}:fontsize=60:fontcolor=white:borderw=4:bordercolor=black:x=(w-text_w)/2:y=830"
        f",drawtext=text='{safe_code_lbl}'{font_opt}:fontsize=76:fontcolor=0x58f703:borderw=5:bordercolor=black:x=(w-text_w)/2:y=980"
        f",drawtext=text='{safe_sub}'{font_opt}:fontsize=36:fontcolor=white:x=(w-text_w)/2:y=1140,format=yuv420p[v{end_idx}]"
    )
    filter_parts.append(
        f"anullsrc=channel_layout=stereo:sample_rate=48000:d={endcard_seconds:.2f}[a{end_idx}]"
    )
    concat_inputs.append(f"[v{end_idx}][a{end_idx}]")

    n_segs = len(all_video_inputs) + 1
    filter_parts.append(
        f"{''.join(concat_inputs)}concat=n={n_segs}:v=1:a=1[vcat][acat]"
    )
    filter_parts.append("[acat]loudnorm=I=-14.0:TP=-1.5:LRA=7.0[aout]")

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
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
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
) -> dict[str, Any]:
    budget = enforce_credit_budget(manifest_path=batch_path, max_credits=max_credits)
    manifest = json.loads(batch_path.read_text(encoding="utf-8"))
    validate_game_grounding(manifest)
    base_dir = batch_path.parent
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
            start_kf = kf_map[clip["start_keyframe"]]
            end_kf = kf_map.get(clip["end_keyframe"]) if clip.get("end_keyframe") else None
            cmd = [
                sys.executable,
                str(FLOW_SCRIPT),
                clip["prompt"],
                "-o",
                str(out_mp4),
                "--mode",
                "frames",
                "--start-image",
                str(start_kf),
                "--model",
                manifest.get("video_model", DEFAULT_VIDEO_MODEL),
                "--aspect",
                manifest.get("aspect", "9:16"),
                "--resolution",
                manifest.get("resolution", "720p"),
                "--cdp-url",
                cdp_url,
            ]
            if end_kf:
                cmd.extend(["--end-image", str(end_kf)])
            if project_url:
                cmd.extend(["--project-url", project_url])
            planned.append({"post": post["id"], "clip": clip["id"], "out": str(out_mp4)})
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
            file_input = page.locator("input[type='file']").first
            file_input.set_input_files(str(video_path))
            page.wait_for_timeout(8000)

            caption_box = page.locator("div[contenteditable='true']").first
            if caption_box.count() > 0:
                caption_box.click()
                page.keyboard.press("Control+A")
                page.keyboard.type(caption, delay=10)
                page.wait_for_timeout(1200)

            action_taken = "uploaded_unsubmitted"
            if mode == "draft":
                draft_btn = page.locator("button", has_text="Save draft").first
                if draft_btn.count() > 0 and draft_btn.is_enabled():
                    draft_btn.click()
                    page.wait_for_timeout(2500)
                    action_taken = "saved_draft"
            elif mode == "publish" and armed:
                post_btn = page.locator("button", has_text=re.compile(r"^Post$", re.I)).last
                if post_btn.count() == 0 or not post_btn.is_enabled():
                    raise RuntimeError("TikTok Post button not enabled after upload")
                post_btn.click()
                page.wait_for_timeout(4000)
                action_taken = "published"

            record = {
                "ok": True,
                "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
                "verified_handle": verified_handle,
                "mode": mode,
                "action": action_taken,
                "code": code,
                "video": str(video_path),
                "sha256": hashlib.sha256(video_path.read_bytes()).hexdigest(),
            }
            if ledger_path:
                ledger_path.parent.mkdir(parents=True, exist_ok=True)
                with open(ledger_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record) + "\n")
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
    p_plan.add_argument("--out", required=True, type=Path)
    p_plan.add_argument("--count", type=int, default=5)
    p_plan.add_argument("--code-prefix", default="ACL")
    p_plan.add_argument("--expected-handle", default="@harmony.games.rblx")
    p_plan.add_argument("--reward", default="500 Coins + 1 Free Rare Summon")
    p_plan.add_argument("--start-index", type=int, default=1)

    p_kf = sub.add_parser("render-keyframes", help="Generate character-consistent 9:16 keyframes via chatgpt-imagegen")
    p_kf.add_argument("--batch", required=True, type=Path)
    p_kf.add_argument("--chatgpt-cli", type=Path, default=Path(os.environ.get("CHATGPT_IMAGEGEN_CLI", str(DEFAULT_CHATGPT_CLI))))
    p_kf.add_argument("--post", help="Optional single post id")
    p_kf.add_argument("--dry-run", action="store_true")

    p_cl = sub.add_parser("render-clips", help="Generate 720p 9:16 video clips via Google Flow Omni 1.2 Flash")
    p_cl.add_argument("--batch", required=True, type=Path)
    p_cl.add_argument("--max-credits", type=int, default=450)
    p_cl.add_argument("--project-url", default=os.environ.get("OPENRO_FLOW_PROJECT_URL"))
    p_cl.add_argument("--cdp-url", default=os.environ.get("OPENRO_CDP_URL", "http://127.0.0.1:9222"))
    p_cl.add_argument("--post", help="Optional single post id")
    p_cl.add_argument("--dry-run", action="store_true")

    p_asm = sub.add_parser("assemble", help="Assemble finished 1080x1920 vertical MP4s with CTA end card")
    p_asm.add_argument("--batch", required=True, type=Path)
    p_asm.add_argument("--post", help="Optional single post id")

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

    p_chk = sub.add_parser("check-grounding", help="Verify batch.json names real in-game enemy, ref image, and raid/event")
    p_chk.add_argument("--batch", required=True, type=Path)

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
        )
        print(json.dumps({"ok": True, "batch": str(args.out / "batch.json"), "posts": len(manifest["posts"]), "codes": [p["code"] for p in manifest["posts"]]}, indent=2))
        return 0

    if args.cmd == "check-grounding":
        manifest = json.loads(args.batch.read_text(encoding="utf-8"))
        validate_game_grounding(manifest)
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
        )
        print(json.dumps(res, indent=2))
        return 0

    if args.cmd == "assemble":
        manifest = json.loads(args.batch.read_text(encoding="utf-8"))
        validate_game_grounding(manifest)
        base_dir = args.batch.parent
        results = []
        for post in manifest.get("posts", []):
            if args.post and post["id"] != args.post:
                continue
            clips = [base_dir / c["file"] for c in post.get("clips", [])]
            rec = assemble_vertical_post(
                clip_paths=clips,
                gameplay_clip=Path(post.get("gameplay_clip") or manifest["gameplay_clip"]),
                game_logo=Path(post.get("game_logo") or manifest["game_logo"]),
                out_path=base_dir / post["output_video"],
                game_name=manifest["game_name"],
                code=post["code"],
                hook_text=post["hook_text"],
                cta_subtitle=post.get("cta_subtitle", "FREE RARE SUMMON"),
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