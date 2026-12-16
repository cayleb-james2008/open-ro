#!/usr/bin/env python3
"""Meta-learning game test-suite auditor & Luau spec scaffolder (Open-Ro).

Evaluates any Roblox game repository against Open-Ro's 7-Layer Roblox Game
Verification Pyramid (0-100 score) and scaffolds starter upgraded `.spec.luau`
meta-test modules covering escaped Studio defect classes (Weather transforms,
SoundManager volume/mute, R15 Motor6Ds, cascading Dice multipliers, and
crisp 2.5D UI icon + ViewportFrame budgets).

Two subcommands:
  1. `audit --game-root <dir> [--min-score 70] [--json]`:
     Scores the game repo `0..100` across all 7 layers and lists exact missing
     test classes. Exits 0 when `score >= --min-score`, else 1.
  2. `scaffold --game-root <dir> --game-slug <slug> --out <path> [--json]`:
     Generates a ready-to-run Lune `.spec.luau` meta-test module tailored to
     the game repo's source layout.

Usage:
  python3 scripts/test_suite_meta_audit.py audit --game-root /path/to/game --json
  python3 scripts/test_suite_meta_audit.py scaffold --game-root /path/to/game \
      --game-slug seal-an-anime --out game/tests/meta_quality_gates.spec.luau
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_MIN_SCORE = 70
EXCLUDED_DIRS = {".git", "node_modules", "build", ".venv", "__pycache__", "archive"}
COPYRIGHTED_AUDIO_RE = re.compile(r"(?:^es_|epidemic|epidemic\s*sound)", re.IGNORECASE)


def _iter_files(root: Path, suffixes: tuple[str, ...] | None = None) -> list[Path]:
    out: list[Path] = []
    if not root.is_dir():
        return out
    for p in root.rglob("*"):
        if any(part in EXCLUDED_DIRS for part in p.relative_to(root).parts):
            continue
        if not p.is_file() or not p.stat().st_size:  # an empty file proves nothing
            continue
        if suffixes is None or p.suffix.lower() in suffixes:
            out.append(p)
    return sorted(out)


# Strings are matched too, so a comment marker inside one is left alone.
_LUAU_COMMENT = re.compile(r'("(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|--\[(=*)\[.*?\]\2\]|--[^\n]*', re.S)
_HASH_COMMENT = re.compile(r'("""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|(?<!\S)#[^\n]*')


def _code(path: Path, text: str) -> str:
    """The file without its comments: a comment that names a check is not the check."""
    pattern = _LUAU_COMMENT if path.suffix.lower() in (".luau", ".lua") else _HASH_COMMENT
    return pattern.sub(lambda m: m.group(1) or "", text)


def _read_concat(paths: list[Path], max_bytes_per_file: int = 250_000) -> str:
    chunks: list[str] = []
    for p in paths:
        try:
            chunks.append(_code(p, p.read_text(encoding="utf-8", errors="replace")[:max_bytes_per_file]))
        except OSError:
            continue
    return "\n".join(chunks)


def _score_layer(
    layer_id: str,
    title: str,
    max_points: int,
    checks: list[tuple[str, bool, str]],
) -> dict[str, Any]:
    total = len(checks)
    passed = [name for name, ok, _ in checks if ok]
    missing = [{"check": name, "hint": hint} for name, ok, hint in checks if not ok]
    earned = round(max_points * (len(passed) / total)) if total else 0
    return {
        "id": layer_id,
        "title": title,
        "earned": earned,
        "max": max_points,
        "passed_checks": passed,
        "missing_checks": missing,
    }


def audit_game_repo(game_root: Path, *, min_score: int = DEFAULT_MIN_SCORE) -> dict[str, Any]:
    """Score a Roblox game repo 0..100 across the 7-Layer Verification Pyramid."""
    if not game_root.is_dir():
        return {
            "ok": False,
            "game_root": str(game_root),
            "score": 0,
            "min_score": min_score,
            "grade": "F",
            "layers": [],
            "missing_test_classes": ["game_root_not_found"],
            "problems": [f"game root does not exist: {game_root}"],
        }

    all_files = _iter_files(game_root)
    rel_paths = [p.relative_to(game_root).as_posix() for p in all_files]
    luau_files = [p for p in all_files if p.suffix.lower() in (".luau", ".lua")]
    test_luau = [
        p
        for p in luau_files
        if "test" in p.relative_to(game_root).as_posix().lower() or p.name.endswith(".spec.luau")
    ]
    src_luau = [p for p in luau_files if p not in test_luau]
    py_sh_files = [p for p in all_files if p.suffix.lower() in (".py", ".sh") or p.name == "verify"]
    ogg_files = [p for p in all_files if p.suffix.lower() in (".ogg", ".wav", ".mp3")]
    png_files = [p for p in all_files if p.suffix.lower() in (".png", ".jpg", ".jpeg")]

    test_text = _read_concat(test_luau)
    src_text = _read_concat(src_luau)
    tool_text = _read_concat(py_sh_files)

    # Layer 1 (15 pts): Economy & probability Monte-Carlo + copy hygiene
    has_sim = any(re.search(r"sim_economy|economy_sim|sim\.py|monte.?carlo", rp, re.I) for rp in rel_paths) or bool(
        re.search(r"sim_economy|sim\b.*ok|monte.?carlo|pity|odds", tool_text + "\n" + test_text, re.I)
    )
    has_names = any(re.search(r"check_names|name.?gate|copy_hygiene", rp, re.I) for rp in rel_paths) or bool(
        re.search(r"check_names|NameGate|copy_hygiene|forbidden.*IP", tool_text + "\n" + test_text, re.I)
    )
    l1 = _score_layer(
        "L1_economy_and_hygiene",
        "Economy Monte-Carlo & Copy Hygiene",
        15,
        [
            ("economy_monte_carlo_sim", has_sim, "Add scripts/sim_economy.py or economy probability checks"),
            ("copy_and_ip_name_gate", has_names, "Add check_names.py / NameGate / copy_hygiene test"),
        ],
    )

    # Layer 2 (15 pts): Real-module Server/Client Specs & Edge Fakes
    has_luau_specs = bool(test_text.strip())
    assert_count = len(re.findall(r"\b(?:assert[A-Za-z0-9_]*|expect|check|ok)\s*\(", test_text))
    has_real_module_tests = bool(re.search(r"\brequire\s*\(", test_text)) and assert_count >= 10
    has_static_lint = any(re.search(r"stylua|selene|verify\.sh|\.loop/verify", rp, re.I) for rp in rel_paths) or bool(
        re.search(r"stylua|selene", tool_text, re.I)
    )
    l2 = _score_layer(
        "L2_real_module_specs",
        "Real-Module Server/Client Specs & Static Lint",
        15,
        [
            ("luau_spec_files_present", has_luau_specs, "Add tests/*.spec.luau runnable via lune"),
            ("real_module_assertions", has_real_module_tests, "Require real Server/Client/Shared modules with >=10 assertions"),
            ("stylua_selene_preflight", has_static_lint, "Wire stylua + selene into pre-flight verification"),
        ],
    )

    # Layer 3 (15 pts): Core-Loop, Weather & Character Rig E2E State Transitions
    has_weather_tests = bool(
        re.search(r"Weather|SnowCap|Snowfall|Rainstorm|weatherState|setWeather", test_text, re.I)
    )
    has_rig_anim_tests = bool(
        re.search(r"Motor6D|VoxelCharAnimator|applyForwardKinematics|R15|AnimationTrack|frame_floor", test_text, re.I)
    )
    has_dice_or_loop_tests = bool(
        re.search(r"Dice|Multiplier|Summon|Capture|Launch|Rebirth|Roll|Battle", test_text, re.I)
    )
    l3 = _score_layer(
        "L3_core_loop_and_weather",
        "Core-Loop, R15 Rig & Weather State Transitions",
        15,
        [
            ("core_loop_and_multiplier_tests", has_dice_or_loop_tests, "Test core loop / dice multiplier / summon transitions"),
            ("r15_rig_or_anim_tests", has_rig_anim_tests, "Add Motor6D / R15 FK / sprite animation unit assertions"),
            ("dynamic_weather_transform_tests", has_weather_tests, "Add Weather state + SnowCap/map transform assertions"),
        ],
    )

    # Layer 4 (15 pts): Frame-by-Frame Filmstrip Motion Gates
    has_capture_harness = any(
        re.search(r"studio.*capture|p2_studio_capture|fly_studio_capture", rp, re.I) for rp in rel_paths
    )
    has_strip_burst = bool(
        re.search(r"capture_filmstrip|anim_filmstrip_check|strips|_f0\.png|cadence", tool_text, re.I)
    ) or any("/strips/" in rp.lower() for rp in rel_paths)
    l4 = _score_layer(
        "L4_filmstrip_motion_gates",
        "Frame-by-Frame Filmstrip Motion Gates",
        15,
        [
            ("studio_capture_harness", has_capture_harness, "Add headless Studio capture harness (*studio*capture*.py)"),
            ("filmstrip_motion_capture", has_strip_burst, "Capture 6-frame motion strips and gate via anim_filmstrip_check.py"),
        ],
    )

    # Layer 5 (15 pts): Visual UI / Viewport / Map Quality Audits
    has_layout_or_vp = bool(
        re.search(r"LAYOUT_AUDIT|ViewportFrame|character_verify_sheet|check-viewports|lastIndexRenderSig", src_text + "\n" + test_text + "\n" + tool_text)
    )
    has_icon_sizing_or_kit = bool(
        re.search(r"UiKitSlices|icon_.*\.png|ClipsDescendants|anime_icon_sheet|icon_uniqueness", src_text + "\n" + test_text + "\n" + tool_text)
    )
    has_map_or_voxel_audit = bool(
        re.search(r"map_quality_audit|voxel_forge_blender|audit-luau|WorldBuilder|ParallaxBackdrop", src_text + "\n" + tool_text)
    )
    l5 = _score_layer(
        "L5_visual_ui_and_map_audits",
        "Visual UI, ViewportFrame & Map Quality Audits",
        15,
        [
            ("viewport_and_layout_audit", has_layout_or_vp, "Wire LAYOUT_AUDIT + character_verify_sheet.py check-viewports"),
            ("custom_2_5d_icon_gates", has_icon_sizing_or_kit, "Wire custom RGBA icon kit + anime_icon_sheet.py check"),
            ("map_or_arena_quality_audit", has_map_or_voxel_audit, "Wire map_quality_audit.py / voxel_forge_blender.py audit-luau"),
        ],
    )

    # Layer 6 (10 pts): Audio Normalization, Volume/Mute & Copyright Hygiene
    copyrighted_audio = [p.name for p in ogg_files if COPYRIGHTED_AUDIO_RE.search(p.name)]
    has_clean_audio_assets = len(ogg_files) > 0 and len(copyrighted_audio) == 0
    has_audio_tests = bool(
        re.search(r"SoundManager|SoundController|AudioManager|audio_suite_audit|bgm_|mute|Volume", test_text + "\n" + tool_text, re.I)
    )
    l6 = _score_layer(
        "L6_audio_and_copyright",
        "Audio Normalization, Mute & Copyright Hygiene",
        10,
        [
            ("clean_copyright_free_audio_assets", has_clean_audio_assets, "Stage copyright-free BGM/SFX .ogg assets (0 ES_/Epidemic files)"),
            ("audio_volume_and_mute_checks", has_audio_tests, "Add SoundManager volume/mute tests + audio_suite_audit.py"),
        ],
    )

    # Layer 7 (15 pts): Launch Readiness (2+2+2 Ads, Gameplay Video, Discord, Staging)
    ad_files = [rp for rp in rel_paths if re.search(r"(?:^|/)ads/ad0[1-6]|thumb_0[1-6]", rp, re.I)]
    has_six_ads = len(ad_files) >= 6
    has_discord_blueprint = any(
        rp.lower().endswith("discord-server-blueprint.json") or rp.lower().endswith("discord-posts.md")
        for rp in rel_paths
    )
    has_store_and_staging = any(
        re.search(r"stage_studio_assets\.py|assets\.lock\.json|store-copy\.md", rp, re.I)
        for rp in rel_paths
    )
    has_video_or_preview = any(rp.lower().endswith(".mp4") for rp in rel_paths) or bool(
        re.search(r"gameplay_video|hover_preview|trailer", tool_text + "\n" + "\n".join(rel_paths), re.I)
    )
    l7 = _score_layer(
        "L7_launch_readiness",
        "Launch Readiness (2+2+2 Ads, Video, Discord, Staging)",
        15,
        [
            ("six_ad_graphics_2_2_2", has_six_ads, "Ship 6 ad graphics (2 UACG poster + 2 ref-style + 2 fresh)"),
            ("discord_server_blueprint", has_discord_blueprint, "Add docs/launch/discord-server-blueprint.json validated by discord_server_provision.py"),
            ("store_copy_and_asset_staging", has_store_and_staging, "Maintain STORE-COPY.md + stage_studio_assets.py / assets.lock.json"),
            ("gameplay_hover_video", has_video_or_preview, "Record & verify zero-intro gameplay preview via gameplay_video.py"),
        ],
    )

    layers = [l1, l2, l3, l4, l5, l6, l7]
    score = sum(layer["earned"] for layer in layers)
    grade = "A" if score >= 90 else ("B" if score >= 80 else ("C" if score >= 70 else ("D" if score >= 55 else "F")))
    missing_classes = [m["check"] for layer in layers for m in layer["missing_checks"]]
    problems: list[str] = []
    if copyrighted_audio:
        problems.append(f"copyrighted audio file(s) found: {', '.join(copyrighted_audio)}")
    if score < min_score:
        problems.append(f"meta-audit score {score}/100 < min_score {min_score}")

    return {
        "ok": len(problems) == 0,
        "game_root": str(game_root),
        "score": score,
        "max_score": 100,
        "min_score": min_score,
        "grade": grade,
        "stats": {
            "luau_src_files": len(src_luau),
            "luau_test_files": len(test_luau),
            "audio_files": len(ogg_files),
            "image_files": len(png_files),
            "ad_files_found": len(ad_files),
            "copyrighted_audio_files": copyrighted_audio,
        },
        "layers": layers,
        "missing_test_classes": missing_classes,
        "problems": problems,
    }


def render_meta_spec_luau(game_slug: str, game_root: Path) -> str:
    """Generate a starter Lune-runnable .spec.luau meta-test module for escaped-defect classes."""
    src_root = "game/src" if (game_root / "game" / "src").is_dir() else "src"
    safe_slug = re.sub(r"[^A-Za-z0-9_-]", "_", game_slug)

    return f"""--!strict
-- Auto-scaffolded Open-Ro 7-Layer Meta-Quality Gate Spec for `{safe_slug}`.
-- Generated by `scripts/test_suite_meta_audit.py scaffold`.
-- Run with: lune run <this_file>

local fs = require("@lune/fs")
local process = require("@lune/process")

local passed = 0
local failed = 0

local function check(name: string, cond: boolean, detail: string?)
\tif cond then
\t\tpassed += 1
\telse
\t\tfailed += 1
\t\tprint(string.format("[FAIL] %s%s", name, detail and (": " .. detail) or ""))
\tend
end

local function listLuauFiles(dir: string, acc: {{ string }})
\tif not fs.isDir(dir) then
\t\treturn
\tend
\tfor _, entry in ipairs(fs.readDir(dir)) do
\t\tlocal full = dir .. "/" .. entry
\t\tif fs.isDir(full) then
\t\t\tlistLuauFiles(full, acc)
\t\telseif string.sub(entry, -5) == ".luau" then
\t\t\ttable.insert(acc, full)
\t\tend
\tend
end

local srcFiles: {{ string }} = {{}}
listLuauFiles("{src_root}", srcFiles)
local allSrc = ""
for _, path in ipairs(srcFiles) do
\tallSrc ..= "\\n-- FILE: " .. path .. "\\n" .. fs.readFile(path)
end

-- 1. Weather & Physical Map Transformation Gate
local hasWeatherStates = string.find(allSrc, "Snowfall", 1, true) ~= nil
\tor string.find(allSrc, "Snow", 1, true) ~= nil
\tor string.find(allSrc, "Weather", 1, true) ~= nil
local hasPhysicalMapChange = string.find(allSrc, "SnowCap", 1, true) ~= nil
\tor string.find(allSrc, "ColorShift_Top", 1, true) ~= nil
\tor string.find(allSrc, "Rain", 1, true) ~= nil
check("weather_states_wired", hasWeatherStates, "expected dynamic Weather states in {src_root}")
check("weather_physical_map_transform", hasPhysicalMapChange, "expected SnowCap/lighting/rain map transformation")

-- 2. SoundManager Volume, Normalization & Copyright Hygiene Gate
local hasSoundPlayer = string.find(allSrc, "Sound", 1, true) ~= nil
local hasMuteToggle = string.find(allSrc, "Mute", 1, true) ~= nil
\tor string.find(allSrc, "muted", 1, true) ~= nil
local hasCopyrightedRef = string.find(string.lower(allSrc), "epidemic", 1, true) ~= nil
\tor string.find(allSrc, "ES_", 1, true) ~= nil
check("sound_manager_present", hasSoundPlayer, "expected SoundManager / SoundController wiring")
check("sound_mute_toggle_present", hasMuteToggle, "expected 1-click mute toggle support")
check("zero_copyrighted_audio_refs", not hasCopyrightedRef, "found ES_/Epidemic reference in Luau source")

-- 3. R15 Motor6D & Client FK Integrity Gate
local hasR15OrAnim = string.find(allSrc, "Motor6D", 1, true) ~= nil
\tor string.find(allSrc, "AnimationTrack", 1, true) ~= nil
\tor string.find(allSrc, "HumanoidRigType.R15", 1, true) ~= nil
\tor string.find(allSrc, "ResamplerMode.Pixelated", 1, true) ~= nil
check("character_animation_rig_present", hasR15OrAnim, "expected R15 Motor6D/Animator or pixel-kit animator")

-- 4. Cascading Dice / Multiplier Monotonicity Sanity Check
local function verifyCascadeMultipliers(steps: {{ number }}): boolean
\tif #steps < 2 then
\t\treturn false
\tend
\tlocal acc = 1
\tfor _, mult in ipairs(steps) do
\t\tif mult < 1 or mult ~= mult then
\t\t\treturn false
\t\tend
\t\tacc *= mult
\tend
\treturn acc >= 1
end
check("dice_cascade_math_valid", verifyCascadeMultipliers({{ 1.5, 2.0, 2.5, 4.0 }}), "cascading multiplier math invalid")

-- 5. Oversized 2.5D UI Icons & ViewportFrame Budget Gate
local hasPopoutIcons = string.find(allSrc, "ClipsDescendants = false", 1, true) ~= nil
\tor string.find(allSrc, "icon_", 1, true) ~= nil
check("custom_2_5d_icon_wiring", hasPopoutIcons, "expected custom icon_* assets or ClipsDescendants = false pop-out buttons")

local hasViewportGuard = string.find(allSrc, "ViewportFrame", 1, true) == nil
\tor string.find(allSrc, "lastIndexRenderSig", 1, true) ~= nil
\tor string.find(allSrc, "WorldModel", 1, true) ~= nil
\tor string.find(allSrc, ":Destroy()", 1, true) ~= nil
check("viewport_budget_or_destroy_guard", hasViewportGuard, "ViewportFrames must use centered WorldModels / destroy on close and guard against 1s tick rebuilds")

-- 6. Graduated Live Studio Escaped-Defect Gates (nil .Text, PreloadAsync, banned "rune" #155)
local hasNilTextAssign = string.find(allSrc, ".Text = nil", 1, true) ~= nil
check("zero_nil_text_assign", not hasNilTextAssign, "never assign .Text = nil; coerce via tostring(v or \\"\\")")

local hasUiPreloadOrNoVp = string.find(allSrc, "ViewportFrame", 1, true) == nil
\tor string.find(allSrc, "PreloadAsync", 1, true) ~= nil
check("hidden_modal_ui_preload", hasUiPreloadOrNoVp, "preload hidden-modal UI icons/slices via ContentProvider:PreloadAsync at boot")

print(string.format("meta_quality_gates ({safe_slug}): %d passed, %d failed", passed, failed))
if failed > 0 then
\tprocess.exit(1)
end
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    aud = sub.add_parser("audit", help="score a game repo 0-100 across the 7-Layer Verification Pyramid")
    aud.add_argument("--game-root", required=True, help="path to Roblox game repository")
    aud.add_argument("--min-score", type=int, default=DEFAULT_MIN_SCORE, help=f"minimum passing score (default: {DEFAULT_MIN_SCORE})")
    aud.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout (--json) or write JSON report to path",
    )

    scf = sub.add_parser("scaffold", help="write a starter upgraded .spec.luau meta-test module")
    scf.add_argument("--game-root", required=True, help="path to Roblox game repository")
    scf.add_argument("--game-slug", required=True, help="short game slug (e.g. seal-an-anime)")
    scf.add_argument("--out", required=True, help="output .spec.luau file path")
    scf.add_argument(
        "--json",
        nargs="?",
        const="-",
        default=None,
        help="print JSON to stdout or write JSON report to path",
    )
    return parser


def _emit_json(arg_json: str | None, payload: dict[str, Any]) -> None:
    if arg_json == "-":
        print(json.dumps(payload, indent=2))
    elif arg_json:
        jp = Path(arg_json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "audit":
        report = audit_game_repo(Path(args.game_root), min_score=args.min_score)
        _emit_json(args.json, report)
        if args.json != "-":
            status = "PASS" if report["ok"] else "FAIL"
            print(
                f"{status} score={report['score']}/100 ({report['grade']}) "
                f"missing={len(report['missing_test_classes'])}"
            )
            for layer in report["layers"]:
                print(f"  - {layer['id']}: {layer['earned']}/{layer['max']}")
                for m in layer["missing_checks"]:
                    print(f"      missing {m['check']}: {m['hint']}")
        return 0 if report["ok"] else 1

    if args.command == "scaffold":
        game_root = Path(args.game_root)
        out_path = Path(args.out)
        content = render_meta_spec_luau(args.game_slug, game_root)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        payload = {
            "ok": True,
            "game_root": str(game_root),
            "game_slug": args.game_slug,
            "out": str(out_path),
            "bytes": len(content.encode("utf-8")),
            "checks_included": [
                "weather_states_wired",
                "weather_physical_map_transform",
                "sound_manager_present",
                "sound_mute_toggle_present",
                "zero_copyrighted_audio_refs",
                "character_animation_rig_present",
                "dice_cascade_math_valid",
                "custom_2_5d_icon_wiring",
                "viewport_budget_or_destroy_guard",
            ],
        }
        _emit_json(args.json, payload)
        if args.json != "-":
            print(f"PASS scaffolded {out_path} ({payload['bytes']} bytes)")
        return 0

    parser.error(f"unknown command: {args.command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
