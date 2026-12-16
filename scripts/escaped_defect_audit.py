#!/usr/bin/env python3
"""Permanent escaped-defect static & spatial gate for Roblox game repos (Open-Ro).

Graduates recurring defects caught during live `:99` blind persona playtests
(`apx-live1..3`, `seal-live2..4`, `fly-live2..3`) and desktop playtests into
fast offline gates run BEFORE launching Roblox Studio:

  1. `ui_kit_and_assets`: validates every literal `applyKitPlate(..., "<key>")` /
     `UiKitSlices["<key>"]` against `UiKitSlices*.luau` AND checks every `ui/*.png`
     asset URI referenced in `src/` exists on disk (`art/` or `assets/`).
  2. `billboards_and_nil_text`: flags unsafe `.Text = nil` assignments and
     single-sided (`NormalId.Front` without `NormalId.Back`) 3D plaza/weather boards.
  3. `scrolling_and_modal_preload`: flags `UIScale`-broken `CanvasPosition.Y`
     virtualization against raw pixel strides and verifies hidden-modal `PreloadAsync`,
     opaque modal backing, and `WorldModel` viewport centering.
  4. `topbar_and_click_sinks`: flags top-right HUD buttons placed inside Roblox's
     CoreGui TopBar hit-test strip (`0 <= Y < 46`) and full-screen modal backdrops
     that set `Active = false`.
  5. `copy_tofu_and_sprite_parity`: enforces Rule #155 (zero user-facing `"rune"` /
     `"runes"`), flags stale `"dice"` copy in Fate Card repos, detects replacement
     tofu glyphs (`\\uFFFD`), and provides `check_sprite_parity()` for card-vs-world
     character family parity.
  6. `symmetric_exit_clearance`: provides AABB clearance grading
     (`check_symmetric_exit_clearance`) verifying symmetric stairs/portals are never
     obstructed by hub rails, curbs, or gates.
  7. `loading_screen_and_plot_ux`: verifies animated loading screen presence
     (with `PreloadAsync` readiness & `CaptureDebugHotkeys` bypass), bans
     `[E]` `ProximityPrompt` clutter on wooden plot upgrade signs (`FenceSign`,
     `SlotsSign`, `TrainerEvolveSign`) and AFK `PlotTrainer` pads, and warns on
     redundant global AFK Dojo mats (`WeightDojoMat`) when personal pen pads exist.
8:   8. `character_aura_and_snow_safety`: bans solid mesh aura backblings (`125333928414178` or aura
     `backAccessory`), caps snow albedo luminance `<= 195` & Snow `BloomEffect`
     intensity `<= 0.15`, bans neon/Highlight outlines on stairs/architecture,
     and warns on flat 3D world lighting (missing `ColorCorrectionEffect`/
     `SunRaysEffect`) or custom flight missing `PlatformStand = true`.
  9. `runtime_anim_and_loop_antipatterns`: catches double-damped companion
     followers, conflicting `Heartbeat` `Motor6D.Transform` overrides alongside
     `KeyframeRigPlayer`, `R15_AuraCharge` misused for `train_lift`, unpitched
     horizontal flight (`CFrame.Angles(0, math.pi, steerBank)` without X pitch),
     and static `PenUnits` with zero pen wander loop.
  10. `r15_anim_bounds_and_layout_textfits`: inspects `R15AnimBank.luau` (when
      present under `src/`) for inverted overhead arm angles
      (`abs(upperArm.rx) > 75` or `upperArm.rx + lowerArm.rx > 150`) across
      `R15_Run`, `R15_WalkSwagger`, `R15_AnimeSprint`, `R15_Idle`, and
      `R15_WeightCurl`, AND flags `LAYOUT_AUDIT` client modules that omit
      `.TextFits` checking.

Usage:
  python3 scripts/escaped_defect_audit.py audit --game-root /path/to/game --json
"""

from __future__ import annotations

import argparse
import functools
import json
import math
import re
from pathlib import Path
from typing import Any

EXCLUDED_DIRS = {".git", "node_modules", "build", ".venv", "__pycache__", "archive", "verify"}

# 1. UiKitSlices & UI PNG paths
RE_SLICE_KEY_DEF = re.compile(r'^\s*(?:([A-Za-z_][A-Za-z0-9_]*)|\["([^"]+)"\])\s*=\s*\{', re.MULTILINE)
RE_APPLY_KIT_PLATE = re.compile(r'applyKitPlate\s*\([^,\n]+,\s*["\']([A-Za-z0-9_-]+)["\']')
RE_SLICE_INDEX = re.compile(r'UiKitSlices(?:\.([A-Za-z_][A-Za-z0-9_]*)|\[["\']([A-Za-z0-9_-]+)["\']\])')
RE_UI_PNG_URI = re.compile(r'["\'](?:rbxasset://[^"\'/]+/ui/|art/ui/|assets/ui/)([A-Za-z0-9_.-]+\.png)["\']')

# 2. Nil .Text and single-sided plaza billboards
RE_NIL_TEXT_ASSIGN = re.compile(r'\.Text\s*=\s*nil\b')
RE_SURFACE_GUI_DEF = re.compile(r'Instance\.new\s*\(\s*["\']SurfaceGui["\']\s*\)')
RE_PLAZA_BOARD_HINT = re.compile(r'(?:WeatherPortal|LiveWeather|Leaderboard|PlazaBoard|BoardGui)', re.IGNORECASE)

# 3. ScrollingFrame CanvasPosition.Y vs raw unscaled row stride
RE_BROKEN_CANVAS_CULL = re.compile(
    r'CanvasPosition\.Y\b[^\n]*[<>=~]+\s*[^\n]*\*\s*\d{2,4}\b'
)

# 4. Top-right HUD button in TopBar strip (Y < 46) & Active=false modal backdrop
RE_TOPRIGHT_BTN_BLOCK = re.compile(
    r'(?:["\'](?:MuteBtn|SfxBtn|SoundBtn|AudioBtn)["\']|\b(?:MuteBtn|SfxBtn|SoundBtn|AudioBtn)\s*=|\b(?:MuteBtn|SfxBtn|SoundBtn|AudioBtn)\.Position\s*=)',
    re.IGNORECASE,
)
RE_TOPRIGHT_POS = re.compile(
    r'UDim2\.new\s*\(\s*1\s*,\s*(-?\d+)\s*,\s*0\s*,\s*(\d+)\s*\)'
)
RE_BACKDROP_ACTIVE_FALSE = re.compile(
    r'(?:Backdrop|Scrim|Dimmer|ModalOverlay)[A-Za-z0-9_]*\.Active\s*=\s*false\b',
    re.IGNORECASE,
)

# 5. Banned user-facing copy (Rule #155 "rune"/"runes", stale "dice" in card-deck games, tofu)
RE_QUOTED_STR = re.compile(r'"((?:[^"\\]|\\.)*)"|\'((?:[^\'\\]|\\.)*)\'')
RE_BANNED_RUNE = re.compile(r'\brunes?\b', re.IGNORECASE)
RE_STALE_DICE = re.compile(r'\bdice\b', re.IGNORECASE)
RE_INTERNAL_TOKEN = re.compile(r'^[a-z0-9_./:-]+$')
RE_USER_FACING_PROP = re.compile(
    r'(?:\.Text\s*=|title\s*=|name\s*=|label\s*=|subtitle\s*=|desc(?:ription)?\s*=|banner\s*=|hint\s*=|prompt\s*=|ActionText\s*=|ObjectText\s*=|displayName\s*=)',
    re.IGNORECASE,
)
RE_FATE_CARD_PRESENT = re.compile(r'(?:FateCard|Fate\s*Card|card_silver|card_gold|card_diamond)', re.IGNORECASE)

# 7. Loading screen & plot upgrade sign / AFK pad ProximityPrompt ban
RE_LOADING_SCREEN_IDENT = re.compile(
    r'(?:LoadingScreen|LoadingOverlay|LoadingSplash|BootLoading|IntroLoading)',
    re.IGNORECASE,
)
RE_PLOT_SIGN_PROMPT_CALL = re.compile(
    r'(?:makePrompt|addPrompt|createPrompt)\s*\(\s*[A-Za-z0-9_.]*(?:FenceSign|SlotsSign|TrainerEvolveSign|PlotTrainer|TrainPad|UpgradeSign)[A-Za-z0-9_.]*',
    re.IGNORECASE,
)
RE_PLOT_SIGN_PROMPT_PARENT = re.compile(
    r'\.Parent\s*=\s*[A-Za-z0-9_.]*(?:FenceSign|SlotsSign|TrainerEvolveSign|PlotTrainer|TrainPad|UpgradeSign)[A-Za-z0-9_.]*',
    re.IGNORECASE,
)
RE_PROXIMITY_PROMPT_NEW = re.compile(r'Instance\.new\s*\(\s*["\']ProximityPrompt["\']\s*\)')

# 8. Solid mesh aura backblings, Snow albedo/bloom, stair neon outlines
BANNED_SOLID_AURA_ASSET_IDS = frozenset({"125333928414178"})
# owner(2026-12-13): "dont use those basic ass crisp 'official animations' thats exactly the slop animations we want to avoid"
SLOP_OFFICIAL_ANIM_IDS = re.compile(
    r'rbxassetid://(?:109211\d{5}|109212\d{5}|5077\d{4,6}|6561\d{6}|6575\d{6}|6161\d{6}|9100\d{6})'
)
RE_BACK_ACCESSORY_ASSIGN = re.compile(r'\bbackAccessory\s*=\s*["\']([^"\']+)["\']')
RE_SNOW_RGB_ASSIGN = re.compile(
    r'(?:SNOW_(?:TURF|GROUND|FOLIAGE|CAP|DRIFT|TERRAIN|PATH)[A-Za-z0-9_]*|SnowCap[A-Za-z0-9_.]*\.Color|snowColor)\s*=\s*Color3\.fromRGB\s*\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)',
    re.IGNORECASE,
)
RE_SNOW_PRESET_HEADER = re.compile(
    r'(?:["\']Snow(?:fall)?["\']|\bSnow(?:fall)?\s*=\s*\{|activeWeather\s*==\s*["\']Snow(?:fall)?["\']|weatherId\s*==\s*["\']Snow(?:fall)?["\'])',
    re.IGNORECASE,
)
RE_BLOOM_INTENSITY_VAL = re.compile(
    r'(?:bloomIntensity|BloomIntensity|bloom\.Intensity)\s*=\s*(\d+(?:\.\d+)?)',
)
RE_STAIR_NEON = re.compile(
    r'(?:StairGlow|StairOutline|StairNeon|ArchOutline|ArchGlow)[A-Za-z0-9_]*',
    re.IGNORECASE,
)
RE_MATERIAL_NEON = re.compile(r'Enum\.Material\.Neon\b')

# 9. Runtime animation & loop antipatterns
RE_FOLLOW_SPEED_DT = re.compile(r'\bfollowSpeed\s*\*\s*dt\b')
RE_DOUBLE_DAMP_LERP = re.compile(
    r'(?:PivotTo\s*\([^)]*:Lerp\s*\([^)]*\bdt\s*\*|\b(?:curCF|desiredCF|pos|Pos|targetCF)\w*\s*:Lerp\s*\([^)]*\bdt\s*\*)'
)
RE_TRANSFORM_ASSIGN = re.compile(r'\.Transform\s*=')
RE_HEARTBEAT_LOOP = re.compile(r'\bHeartbeat\s*:\s*(?:Wait|Connect)\b')
RE_UNPITCHED_FLIGHT_ANGLES = re.compile(
    r'CFrame\.Angles\s*\(\s*0\s*,\s*[^,\n]+,\s*steerBank\s*\)'
)
RE_FLIGHT_X_PITCH = re.compile(
    r'\*\s*CFrame\.Angles\s*\(\s*(?!0\s*,)[^,\n]+,\s*0\s*,\s*0\s*\)'
)

# 10. R15AnimBank arm-angle bounds & LAYOUT_AUDIT TextFits gate
CHECKED_R15_TRACKS = ("R15_Run", "R15_WalkSwagger", "R15_AnimeSprint", "R15_Idle", "R15_WeightCurl")
MAX_UPPER_ARM_ABS_RX_DEG = 75.0
MAX_ARM_CHAIN_RX_SUM_DEG = 150.0
RE_QUAT_JOINT = re.compile(
    r'\b((?:Right|Left)(?:Upper|Lower)Arm)\s*=\s*(?:pq|q)\(\s*([^)]+)\s*\)'
)
RE_EULER_JOINT = re.compile(
    r'\b((?:Right|Left)(?:Upper|Lower)Arm)\s*=\s*\{([^}]+)\}'
)
RE_RX_FIELD = re.compile(r'\brx\s*=\s*(-?\d+(?:\.\d+)?)')
RE_RY_FIELD = re.compile(r'\bry\s*=\s*(-?\d+(?:\.\d+)?)')
RE_RZ_FIELD = re.compile(r'\brz\s*=\s*(-?\d+(?:\.\d+)?)')


@functools.lru_cache(maxsize=2048)  # ten checks read the same files; stripping them again took most of the run
def _strip_luau_comments(src: str) -> str:
    """Remove `--[[ ... ]]` block and `-- ...` line comments preserving line numbers."""
    src = re.sub(r"--\[\[.*?\]\]", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.DOTALL)
    out_lines: list[str] = []
    for line in src.splitlines():
        in_sq = False
        in_dq = False
        esc = False
        cut = len(line)
        for i, ch in enumerate(line):
            if esc:
                esc = False
                continue
            if ch == "\\" and (in_sq or in_dq):
                esc = True
                continue
            if ch == '"' and not in_sq:
                in_dq = not in_dq
            elif ch == "'" and not in_dq:
                in_sq = not in_sq
            elif ch == "-" and not in_sq and not in_dq and i + 1 < len(line) and line[i + 1] == "-":
                cut = i
                break
        out_lines.append(line[:cut])
    return "\n".join(out_lines)


def _iter_src_luau(game_root: Path) -> list[Path]:
    files: list[Path] = []
    for p in sorted(game_root.rglob("*.luau")):
        rel = p.relative_to(game_root)
        parts_low = [pt.lower() for pt in rel.parts]
        if any(pt in EXCLUDED_DIRS for pt in parts_low):
            continue
        if "test" in parts_low or "tests" in parts_low or p.name.endswith(".spec.luau"):
            continue
        files.append(p)
    return files


def _collect_disk_ui_pngs(game_root: Path) -> set[str]:
    names: set[str] = set()
    for base in (game_root / "art", game_root / "assets", game_root / "content"):
        if not base.is_dir():
            continue
        for p in base.rglob("*.png"):
            names.add(p.name)
    return names


def check_ui_kit_and_assets(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 1: validate literal applyKitPlate/UiKitSlices keys and referenced UI PNG files."""
    errors: list[str] = []
    warnings: list[str] = []

    defined_keys: set[str] = set()
    slice_files = [p for p in src_files if "uikitslices" in p.name.lower()]
    for sf in slice_files:
        txt = _strip_luau_comments(sf.read_text(encoding="utf-8", errors="replace"))
        # Locate the table body `local UiKitSlices ... = { ... }`
        m_tbl = re.search(r"UiKitSlices[^=]*=\s*\{", txt)
        body = txt[m_tbl.end() :] if m_tbl else txt
        for m in RE_SLICE_KEY_DEF.finditer(body):
            key = m.group(1) or m.group(2)
            if key and key not in ("cornerInset",):
                defined_keys.add(key)

    disk_pngs = _collect_disk_ui_pngs(game_root)
    checked_plate_calls = 0
    checked_ui_pngs = 0

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))
        if defined_keys:
            for m in RE_APPLY_KIT_PLATE.finditer(txt):
                checked_plate_calls += 1
                key = m.group(1)
                if key not in defined_keys:
                    line_no = txt.count("\n", 0, m.start()) + 1
                    errors.append(
                        f"MISSING_UI_KIT_SLICE: {rel}:{line_no} references unknown slice key {key!r} "
                        f"(valid: {sorted(defined_keys)})"
                    )
            for m in RE_SLICE_INDEX.finditer(txt):
                key = m.group(1) or m.group(2)
                if key and key not in defined_keys and key not in ("KitPiece",):
                    checked_plate_calls += 1
                    line_no = txt.count("\n", 0, m.start()) + 1
                    errors.append(f"MISSING_UI_KIT_SLICE: {rel}:{line_no} indexes unknown UiKitSlices key {key!r}")

        if disk_pngs:
            for m in RE_UI_PNG_URI.finditer(txt):
                fname = m.group(1)
                checked_ui_pngs += 1
                if fname not in disk_pngs:
                    line_no = txt.count("\n", 0, m.start()) + 1
                    errors.append(f"MISSING_UI_ASSET: {rel}:{line_no} references {fname!r} not found under art/ or assets/")

    return {
        "ok": len(errors) == 0,
        "defined_slice_keys": sorted(defined_keys),
        "checked_plate_calls": checked_plate_calls,
        "checked_ui_pngs": checked_ui_pngs,
        "errors": errors,
        "warnings": warnings,
    }


def check_billboards_and_nil_text(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 2: flag unsafe `.Text = nil` assignments and single-sided plaza SurfaceGuis."""
    errors: list[str] = []
    warnings: list[str] = []

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))
        for m in RE_NIL_TEXT_ASSIGN.finditer(txt):
            line_no = txt.count("\n", 0, m.start()) + 1
            errors.append(f"NIL_TEXT_ASSIGN: {rel}:{line_no} assigns `.Text = nil` (use `\"\"` or `tostring(...)`)")

        if RE_SURFACE_GUI_DEF.search(txt) and RE_PLAZA_BOARD_HINT.search(txt):
            has_front = "NormalId.Front" in txt
            has_back = "NormalId.Back" in txt
            if has_front and not has_back:
                errors.append(
                    f"SINGLE_SIDED_PLAZA_BILLBOARD: {rel} sets `Enum.NormalId.Front` on plaza/weather board without `Enum.NormalId.Back`"
                )
            elif has_back and not has_front:
                warnings.append(
                    f"SINGLE_SIDED_PLAZA_BILLBOARD_WARN: {rel} sets `Enum.NormalId.Back` without `Enum.NormalId.Front`"
                )

    return {"ok": len(errors) == 0, "errors": errors, "warnings": warnings}


def check_scrolling_and_modal_preload(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 3: catch UIScale-broken ScrollingFrame culling & check hidden-modal preload/backing."""
    errors: list[str] = []
    warnings: list[str] = []

    has_viewport_ui = False
    has_preload = False
    has_world_model = False
    has_modal_backing = False

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))
        for m in RE_BROKEN_CANVAS_CULL.finditer(txt):
            # Allow if the surrounding 6 lines normalize via AbsolutePosition or UIScale
            start = max(0, m.start() - 250)
            end = min(len(txt), m.end() + 250)
            window = txt[start:end]
            if "AbsolutePosition" not in window and "UIScale" not in window and "scale" not in window.lower():
                line_no = txt.count("\n", 0, m.start()) + 1
                errors.append(
                    f"UISCALE_BROKEN_SCROLL_CULL: {rel}:{line_no} compares CanvasPosition.Y directly to unscaled stride (use AbsolutePosition.Y / AbsoluteSize.Y)"
                )

        if "ViewportFrame" in txt:
            has_viewport_ui = True
        if "PreloadAsync" in txt:
            has_preload = True
        if "WorldModel" in txt:
            has_world_model = True
        if "ModalSolidBacking" in txt or "BackgroundTransparency = 0.0" in txt or "BackgroundTransparency = 0\n" in txt:
            has_modal_backing = True

    if has_viewport_ui and not has_preload:
        warnings.append("MISSING_UI_PRELOAD: no ContentProvider:PreloadAsync found for hidden-modal UI icons/textures")
    if has_viewport_ui and not has_world_model:
        warnings.append("MISSING_VIEWPORT_WORLDMODEL: ViewportFrame previews should wrap centered clones inside a WorldModel")
    if has_viewport_ui and not has_modal_backing:
        warnings.append("MISSING_OPAQUE_MODAL_BACKING: add an opaque ModalSolidBacking behind 9-slice modal frames")

    return {"ok": len(errors) == 0, "errors": errors, "warnings": warnings}


def check_topbar_and_click_sinks(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 4: catch top-right HUD buttons inside Roblox CoreGui TopBar (Y < 46) and non-sinking backdrops."""
    errors: list[str] = []
    warnings: list[str] = []

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))
        lines = txt.splitlines()

        for idx, line in enumerate(lines):
            if RE_TOPRIGHT_BTN_BLOCK.search(line):
                for j in range(idx, min(len(lines), idx + 6)):
                    cand_line = lines[j]
                    if ".Size" in cand_line:
                        continue
                    for pm in RE_TOPRIGHT_POS.finditer(cand_line):
                        x_off = int(pm.group(1))
                        y_off = int(pm.group(2))
                        if x_off <= 0 and 0 <= y_off < 46:
                            errors.append(
                                f"TOPBAR_CLICK_TRAP: {rel}:{j + 1} places top-right HUD button at Y={y_off} (< 46px CoreGui TopBar safe zone)"
                            )

        for m in RE_BACKDROP_ACTIVE_FALSE.finditer(txt):
            line_no = txt.count("\n", 0, m.start()) + 1
            errors.append(
                f"MODAL_CLICK_BLEED: {rel}:{line_no} sets Active = false on modal backdrop/scrim (clicks pass through)"
            )

    return {"ok": len(errors) == 0, "errors": errors, "warnings": warnings}


def check_sprite_parity(roster: list[dict[str, Any]]) -> dict[str, Any]:
    """Verify every roster unit's card/portrait asset stem matches its battlefield/world idle & cast family."""
    mismatches: list[str] = []

    def _stem_family(path_or_id: str) -> str:
        base = Path(str(path_or_id)).stem.lower()
        # Strip common asset role prefixes/suffixes (`card_`, `hero_`, `_idle`, `_cast`, `_thumb`, `_sheet`, `_v2`)
        base = re.sub(r"^(?:card|portrait|hero|unit|char|sprite|icon)_", "", base)
        base = re.sub(r"_(?:card|portrait|idle|cast|attack|ult|walk|thumb|sheet|strip|front|v\d+)$", "", base)
        return base

    for entry in roster:
        uid = str(entry.get("id") or entry.get("name") or "<unknown>")
        card = entry.get("card") or entry.get("portrait")
        idle = entry.get("idle") or entry.get("battlefield")
        cast = entry.get("cast")
        if not card:
            continue
        card_fam = _stem_family(str(card))
        for role, val in (("idle", idle), ("cast", cast)):
            if not val:
                continue
            role_fam = _stem_family(str(val))
            if card_fam and role_fam and card_fam != role_fam:
                mismatches.append(
                    f"SPRITE_PARITY_MISMATCH: unit={uid} card={card!r} ({card_fam}) != {role}={val!r} ({role_fam})"
                )

    return {"ok": len(mismatches) == 0, "checked": len(roster), "errors": mismatches}


def check_copy_tofu_and_sprite_parity(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 5: enforce zero user-facing 'rune' (#155), stale 'dice' on Fate Card games, and zero tofu."""
    errors: list[str] = []
    warnings: list[str] = []

    all_src_text = "\n".join(_strip_luau_comments(p.read_text(encoding="utf-8", errors="replace")) for p in src_files)
    uses_fate_cards = bool(RE_FATE_CARD_PRESENT.search(all_src_text))

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))
        for line_no, line in enumerate(txt.splitlines(), start=1):
            if "\ufffd" in line:
                errors.append(f"TOFU_REPLACEMENT_CHAR: {rel}:{line_no} contains U+FFFD replacement glyph")
            if not RE_USER_FACING_PROP.search(line):
                continue
            for m in RE_QUOTED_STR.finditer(line):
                val = m.group(1) if m.group(1) is not None else m.group(2)
                if not val or RE_INTERNAL_TOKEN.match(val):
                    continue
                if RE_BANNED_RUNE.search(val):
                    errors.append(f"BANNED_RUNE_COPY: {rel}:{line_no} user-facing string contains 'rune' (#155): {val!r}")
                if uses_fate_cards and RE_STALE_DICE.search(val):
                    errors.append(f"STALE_DICE_COPY: {rel}:{line_no} user-facing string still says 'dice' in Fate Card game: {val!r}")

    return {"ok": len(errors) == 0, "uses_fate_cards": uses_fate_cards, "errors": errors, "warnings": warnings}


def check_symmetric_exit_clearance(
    exits: list[dict[str, Any]],
    obstacles: list[dict[str, Any]],
    *,
    min_clearance: float = 4.0,
) -> dict[str, Any]:
    """Check 6: verify symmetric stair/portal exits have >= `min_clearance` studs AABB clearance from obstacles."""
    errors: list[str] = []

    def _bounds_xz(box: dict[str, Any]) -> tuple[float, float, float, float]:
        cx = float(box["x"])
        cz = float(box["z"])
        hw = float(box.get("w", 2.0)) * 0.5
        hd = float(box.get("d", 2.0)) * 0.5
        return cx - hw, cx + hw, cz - hd, cz + hd

    for ex in exits:
        ex_name = str(ex.get("name", "exit"))
        ex_x0, ex_x1, ex_z0, ex_z1 = _bounds_xz(ex)
        for ob in obstacles:
            if ob.get("can_collide") is False:
                continue
            ob_name = str(ob.get("name", "obstacle"))
            ob_x0, ob_x1, ob_z0, ob_z1 = _bounds_xz(ob)
            dx = max(0.0, max(ex_x0 - ob_x1, ob_x0 - ex_x1))
            dz = max(0.0, max(ex_z0 - ob_z1, ob_z0 - ex_z1))
            dist = (dx * dx + dz * dz) ** 0.5
            if dist < min_clearance:
                errors.append(
                    f"EXIT_OBSTRUCTED: {ex_name} is only {dist:.2f} studs from collidable {ob_name} (need >= {min_clearance:.1f})"
                )

    return {"ok": len(errors) == 0, "checked_exits": len(exits), "checked_obstacles": len(obstacles), "errors": errors}


def check_loading_screen_and_plot_ux(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 7: verify animated loading screen readiness & ban [E] ProximityPrompts on plot signs/AFK pads."""
    errors: list[str] = []
    warnings: list[str] = []

    loading_files: list[tuple[str, str]] = []
    has_personal_train_pad = False
    has_global_afk_dojo = False

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))
        lines = txt.splitlines()

        if RE_LOADING_SCREEN_IDENT.search(fp.name) or RE_LOADING_SCREEN_IDENT.search(txt):
            loading_files.append((rel, txt))
        if re.search(r'\b(?:PlotTrainPad|PlotTrainer)\b', txt):
            has_personal_train_pad = True
        if re.search(r'\b(?:WeightDojoMat|AFKPowerDojo|GlobalAfkDojo)\b', txt):
            has_global_afk_dojo = True

        for idx, line in enumerate(lines):
            if RE_PLOT_SIGN_PROMPT_CALL.search(line):
                errors.append(
                    f"PLOT_SIGN_PROXIMITY_PROMPT: {rel}:{idx + 1} attaches a ProximityPrompt to a plot upgrade sign or AFK pad "
                    f"(use clickable SurfaceGui TextButton + ClickDetector on wooden signs; AFK PlotTrainer needs zero [E] prompt)"
                )
            elif RE_PROXIMITY_PROMPT_NEW.search(line):
                window = "\n".join(lines[idx : min(len(lines), idx + 12)])
                if RE_PLOT_SIGN_PROMPT_PARENT.search(window):
                    errors.append(
                        f"PLOT_SIGN_PROXIMITY_PROMPT: {rel}:{idx + 1} parents ProximityPrompt to a plot upgrade sign or AFK pad "
                        f"(use clickable SurfaceGui TextButton + ClickDetector on wooden signs; AFK PlotTrainer needs zero [E] prompt)"
                    )

    if not loading_files:
        warnings.append(
            "MISSING_LOADING_SCREEN: no animated LoadingScreen found (add LoadingScreen with ContentProvider:PreloadAsync readiness, fade-out, and CaptureDebugHotkeys bypass)"
        )
    else:
        combined_loading = "\n".join(txt for _, txt in loading_files)
        if "PreloadAsync" not in combined_loading:
            warnings.append(
                "LOADING_SCREEN_NO_PRELOAD: LoadingScreen does not wait on ContentProvider:PreloadAsync readiness"
            )
        if "CaptureDebugHotkeys" not in combined_loading:
            warnings.append(
                "LOADING_SCREEN_NO_DEBUG_BYPASS: LoadingScreen should auto-bypass when CaptureDebugHotkeys is active"
            )

    if has_personal_train_pad and has_global_afk_dojo:
        warnings.append(
            "REDUNDANT_GLOBAL_AFK_DOJO: repo defines both personal pen training pads (PlotTrainPad/PlotTrainer) and a redundant global AFK Dojo (WeightDojoMat)"
        )

    return {
        "ok": len(errors) == 0,
        "has_loading_screen": len(loading_files) > 0,
        "errors": errors,
        "warnings": warnings,
    }


def check_character_aura_and_snow_safety(
    game_root: Path,
    src_files: list[Path],
    *,
    max_snow_luminance: float = 195.0,
    max_snow_bloom: float = 0.15,
) -> dict[str, Any]:
    """Check 8: ban solid mesh aura backblings; enforce snow albedo/bloom caps & zero stair neon."""
    errors: list[str] = []
    warnings: list[str] = []

    has_world_builder = False
    has_color_correction = False
    has_sun_rays = False
    has_custom_flight = False
    has_platform_stand = False

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        raw = fp.read_text(encoding="utf-8", errors="replace")
        raw_lines = raw.splitlines()
        txt = _strip_luau_comments(raw)
        lines = txt.splitlines()

        if "worldbuilder" in fp.name.lower():
            has_world_builder = True
        if "ColorCorrectionEffect" in txt:
            has_color_correction = True
        if "SunRaysEffect" in txt:
            has_sun_rays = True
        if re.search(r'\b(?:runSpaceFlight|startFlight|beginFlight|launchFlight)\b', txt):
            has_custom_flight = True
        if re.search(r'\.PlatformStand\s*=\s*true\b', txt):
            has_platform_stand = True

        # 8b. Solid mesh aura backblings (banned asset IDs or aura-tagged backAccessory)
        for line_no, line in enumerate(lines, start=1):
            for banned_id in BANNED_SOLID_AURA_ASSET_IDS:
                if banned_id in line:
                    errors.append(
                        f"SOLID_MESH_AURA_BACKBLING: {rel}:{line_no} uses banned solid mesh aura backbling {banned_id!r} "
                        f"(build real ParticleEmitter + Beam + PointLight VFX aura instead)"
                    )
            m_back = RE_BACK_ACCESSORY_ASSIGN.search(line)
            if m_back:
                asset_id = m_back.group(1)
                raw_line = raw_lines[line_no - 1] if line_no - 1 < len(raw_lines) else line
                if asset_id not in BANNED_SOLID_AURA_ASSET_IDS and "aura" in raw_line.lower():
                    errors.append(
                        f"SOLID_MESH_AURA_BACKBLING: {rel}:{line_no} assigns aura backAccessory {asset_id!r} "
                        f"(build real ParticleEmitter + Beam + PointLight VFX aura instead)"
                    )

        # 8c. Snow albedo luminance cap (<= 195)
        for m in RE_SNOW_RGB_ASSIGN.finditer(txt):
            r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            if lum > max_snow_luminance:
                line_no = txt.count("\n", 0, m.start()) + 1
                errors.append(
                    f"SNOW_ALBEDO_TOO_BRIGHT: {rel}:{line_no} snow Color3.fromRGB({r},{g},{b}) luminance={lum:.1f} > {max_snow_luminance:.0f} "
                    f"(use cool winter blue-grey <= {max_snow_luminance:.0f} so snow never blows out white)"
                )

        # 8d. Snow BloomEffect.Intensity cap (<= 0.15)
        if "weather" in fp.name.lower() or "Snow" in txt:
            for idx, line in enumerate(lines):
                if RE_SNOW_PRESET_HEADER.search(line):
                    # Inspect up to 16 lines within this snow block, stopping if another weather preset starts
                    for j in range(idx, min(len(lines), idx + 16)):
                        if j > idx and re.search(
                            r'(?:["\'](?:Sunny|Clear|Rain|Rainstorm|Storm|Night|Ember|Eclipse|Sakura|BloodMoon)["\']|\b(?:Sunny|Clear|Rain|Rainstorm|Storm|Night|Ember|Eclipse|Sakura|BloodMoon)\s*=\s*\{|\belseif\b|\belse\b)',
                            lines[j],
                            re.IGNORECASE,
                        ):
                            break
                        bm = RE_BLOOM_INTENSITY_VAL.search(lines[j])
                        if bm:
                            val = float(bm.group(1))
                            if val > max_snow_bloom:
                                errors.append(
                                    f"SNOW_BLOOM_TOO_HIGH: {rel}:{j + 1} Snow preset Bloom intensity={val:.2f} > {max_snow_bloom:.2f} cap"
                                )

        # 8e. Zero architectural / stair neon outlines
        for idx, line in enumerate(lines):
            if RE_STAIR_NEON.search(line):
                window = "\n".join(lines[max(0, idx - 2) : min(len(lines), idx + 8)])
                if RE_MATERIAL_NEON.search(window):
                    errors.append(
                        f"ARCHITECTURAL_NEON_OUTLINE: {rel}:{idx + 1} applies Enum.Material.Neon to stair/architectural outline "
                        f"(keep Highlight/neon outlines strictly on characters & seals)"
                    )

        # 8f. Zero basic official Roblox avatar pack animation IDs (use R15AnimBank + KeyframeRigPlayer)
        for line_no, line in enumerate(lines, start=1):
            m_slop = SLOP_OFFICIAL_ANIM_IDS.search(line)
            if m_slop:
                errors.append(
                    f"SLOP_OFFICIAL_ANIM_PACK: {rel}:{line_no} references basic official Roblox avatar pack ID {m_slop.group(0)!r} "
                    f"(use ReplicatedStorage.Shared.Anims.KeyframeRigPlayer + R15AnimBank 60fps IK clips)"
                )

    if has_world_builder and (not has_color_correction or not has_sun_rays):
        warnings.append(
            "FLAT_LIGHTING_MISSING_ATMOSPHERE_FX: 3D WorldBuilder repo should configure both ColorCorrectionEffect and SunRaysEffect for Vibrant Living Atmosphere"
        )
    if has_custom_flight and not has_platform_stand:
        warnings.append(
            "FLIGHT_MISSING_PLATFORMSTAND: custom flight script should set Humanoid.PlatformStand = true and suppress Animate so Roblox Freefall never leaks through"
        )

    return {"ok": len(errors) == 0, "errors": errors, "warnings": warnings}


def check_runtime_anim_and_loop_antipatterns(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 9: catch double-damped followers, Heartbeat Transform conflicts, misused AuraCharge, flat flight & static PenUnits."""
    errors: list[str] = []
    warnings: list[str] = []

    stripped_by_file: list[tuple[Path, str, str]] = []
    uses_keyframe_player = False
    uses_pen_units = False
    has_pen_wander_loop = False

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))
        stripped_by_file.append((fp, rel, txt))
        if "KeyframeRigPlayer" in txt:
            uses_keyframe_player = True
        if '"PenUnits"' in txt or "'PenUnits'" in txt:
            uses_pen_units = True
        if ("PenUnits" in txt or "penWander" in txt) and "PivotTo" in txt:
            has_pen_wander_loop = True

    for fp, rel, txt in stripped_by_file:
        lines = txt.splitlines()
        fname_low = fp.name.lower()

        # 9a. Double-damped follower (`followSpeed * dt` followed shortly by full-CFrame `:Lerp(..., dt *`)
        for idx, line in enumerate(lines):
            if RE_FOLLOW_SPEED_DT.search(line):
                window = "\n".join(lines[idx : min(len(lines), idx + 36)])
                if RE_DOUBLE_DAMP_LERP.search(window):
                    errors.append(
                        f"DOUBLE_DAMPED_FOLLOWER: {rel}:{idx + 1} combines `followSpeed * dt` with a full-CFrame `:Lerp(..., dt * ...)` "
                        f"(step position directly and slerp rotation only)"
                    )

        # 9b. Conflicting Heartbeat Motor6D.Transform overrides alongside KeyframeRigPlayer
        if uses_keyframe_player and not any(
            k in fname_low for k in ("keyframerigplayer", "voxelcharanimator", "r15animbank")
        ):
            for idx, line in enumerate(lines):
                if RE_TRANSFORM_ASSIGN.search(line):
                    win = "\n".join(lines[max(0, idx - 25) : min(len(lines), idx + 26)])
                    if RE_HEARTBEAT_LOOP.search(win):
                        errors.append(
                            f"CONFLICTING_HEARTBEAT_MOTOR6D: {rel}:{idx + 1} overrides `.Transform =` inside a `Heartbeat` loop alongside `KeyframeRigPlayer` "
                            f"(drive actions via `VoxelCharAnimator.setPlayerAction` instead)"
                        )
                        break

        # 9c. R15_AuraCharge misused for train_lift
        for idx, line in enumerate(lines):
            if "train_lift" in line:
                for j in range(idx, min(len(lines), idx + 6)):
                    if j > idx and re.search(r'\b(?:elseif|else|end)\b', lines[j]):
                        break
                    if "R15_AuraCharge" in lines[j]:
                        errors.append(
                            f"AURA_CHARGE_MISUSED_FOR_LIFT: {rel}:{j + 1} plays `R15_AuraCharge` for `train_lift` "
                            f"(use athletic `R15_WeightCurl` instead)"
                        )

        # 9d. Unpitched horizontal flight inside enterFlightStage / placePairAtY
        if "placePairAtY" in txt or "enterFlightStage" in txt:
            in_flight_fn = False
            for idx, line in enumerate(lines):
                if "placePairAtY" in line or "enterFlightStage" in line:
                    in_flight_fn = True
                if in_flight_fn and RE_UNPITCHED_FLIGHT_ANGLES.search(line):
                    pair_win = line + " " + (lines[idx + 1] if idx + 1 < len(lines) else "")
                    if not RE_FLIGHT_X_PITCH.search(pair_win):
                        errors.append(
                            f"UNPITCHED_HORIZONTAL_FLIGHT: {rel}:{idx + 1} orients flight with `{line.strip()}` without skyward X pitch "
                            f"(multiply by `CFrame.Angles(pitchRad, 0, 0)` so riders face skyward)"
                        )

    # 9e. Static PenUnits with zero pen wander loop when PenUnits exists
    if uses_pen_units and not has_pen_wander_loop:
        errors.append(
            "STATIC_PEN_UNITS_NO_WANDER: repo spawns/watches `PenUnits` with zero client pen-wander `PivotTo` loop"
        )

    return {
        "ok": len(errors) == 0,
        "uses_pen_units": uses_pen_units,
        "has_pen_wander_loop": has_pen_wander_loop,
        "errors": errors,
        "warnings": warnings,
    }


def _quat_to_euler_xyz_deg(qx: float, qy: float, qz: float, qw: float) -> tuple[float, float, float]:
    """Convert normalized Roblox CFrame quaternion (qx, qy, qz, qw) to intrinsic XYZ Euler degrees."""
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw) or 1.0
    x, y, z, w = qx / n, qy / n, qz / n, qw / n
    m00 = 1.0 - 2.0 * (y * y + z * z)
    m01 = 2.0 * (x * y - z * w)
    m02 = 2.0 * (x * z + y * w)
    m12 = 2.0 * (y * z - x * w)
    m22 = 1.0 - 2.0 * (x * x + y * y)
    m11 = 1.0 - 2.0 * (x * x + z * z)
    m21 = 2.0 * (y * z + x * w)

    sb = max(-1.0, min(1.0, m02))
    b = math.asin(sb)
    if abs(abs(sb) - 1.0) > 1e-6:
        a = math.atan2(-m12, m22)
        c = math.atan2(-m01, m00)
    else:
        a = math.atan2(m21, m11)
        c = 0.0
    return math.degrees(a), math.degrees(b), math.degrees(c)


def _extract_brace_block(text: str, open_brace_idx: int) -> str:
    """Return substring inside `{ ... }` starting at `open_brace_idx` (inclusive)."""
    depth = 0
    for i in range(open_brace_idx, len(text)):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_idx : i + 1]
    return text[open_brace_idx:]


def _iter_frames_in_track(track_block: str) -> list[str]:
    """Split `frames = { { ... }, { ... } }` inside a track table into per-frame strings."""
    m_frames = re.search(r'\bframes\s*=\s*\{', track_block)
    if not m_frames:
        return []
    frames_body = _extract_brace_block(track_block, m_frames.end() - 1)
    frames: list[str] = []
    depth = 0
    start_idx: int | None = None
    for i, ch in enumerate(frames_body):
        if ch == "{":
            depth += 1
            if depth == 2:
                start_idx = i
        elif ch == "}":
            if depth == 2 and start_idx is not None:
                frames.append(frames_body[start_idx : i + 1])
                start_idx = None
            depth -= 1
    return frames


def _parse_arm_euler_from_frame(frame_txt: str) -> dict[str, tuple[float, float, float]]:
    """Parse Right/Left Upper/LowerArm `{rx, ry, rz}` degrees from q/pq quaternions or `{rx, ry, rz}` tables."""
    joints: dict[str, tuple[float, float, float]] = {}
    for m in RE_QUAT_JOINT.finditer(frame_txt):
        jname = m.group(1)
        parts = [p.strip() for p in m.group(2).split(",")]
        try:
            vals = [float(p) for p in parts]
        except ValueError:
            continue
        if len(vals) == 7:
            joints[jname] = _quat_to_euler_xyz_deg(vals[3], vals[4], vals[5], vals[6])
        elif len(vals) == 4:
            joints[jname] = _quat_to_euler_xyz_deg(vals[0], vals[1], vals[2], vals[3])

    for m in RE_EULER_JOINT.finditer(frame_txt):
        jname = m.group(1)
        body = m.group(2)
        mx = RE_RX_FIELD.search(body)
        if mx:
            rx = float(mx.group(1))
            my = RE_RY_FIELD.search(body)
            mz = RE_RZ_FIELD.search(body)
            ry = float(my.group(1)) if my else 0.0
            rz = float(mz.group(1)) if mz else 0.0
            joints[jname] = (rx, ry, rz)
    return joints


def check_r15_anim_bounds_and_layout_textfits(game_root: Path, src_files: list[Path]) -> dict[str, Any]:
    """Check 10: inspect R15AnimBank.luau arm angles and verify LAYOUT_AUDIT checks TextFits."""
    errors: list[str] = []
    warnings: list[str] = []
    tracks_checked: list[str] = []
    frames_checked = 0
    layout_audit_files: list[str] = []

    for fp in src_files:
        rel = fp.relative_to(game_root).as_posix()
        txt = _strip_luau_comments(fp.read_text(encoding="utf-8", errors="replace"))

        if fp.name == "R15AnimBank.luau" and "/src/" in f"/{rel}":
            for track_name in CHECKED_R15_TRACKS:
                m_tr = re.search(rf'(?:R15AnimBank\.)?\b{track_name}\s*=\s*\{{', txt)
                if not m_tr:
                    continue
                tracks_checked.append(track_name)
                track_block = _extract_brace_block(txt, m_tr.end() - 1)
                frames = _iter_frames_in_track(track_block)
                for f_idx, frame_txt in enumerate(frames):
                    frames_checked += 1
                    joints = _parse_arm_euler_from_frame(frame_txt)
                    for side in ("Right", "Left"):
                        upper = joints.get(f"{side}UpperArm")
                        lower = joints.get(f"{side}LowerArm")
                        if upper is None:
                            continue
                        u_rx = upper[0]
                        if abs(u_rx) > MAX_UPPER_ARM_ABS_RX_DEG:
                            errors.append(
                                f"INVERTED_OVERHEAD_ARM_ANGLES: {rel} {track_name} frame {f_idx + 1} "
                                f"{side}UpperArm rx={u_rx:.1f}deg exceeds |{MAX_UPPER_ARM_ABS_RX_DEG:.0f}|deg"
                            )
                        if lower is not None:
                            l_rx = lower[0]
                            chain_sum = u_rx + l_rx
                            if chain_sum > MAX_ARM_CHAIN_RX_SUM_DEG:
                                errors.append(
                                    f"INVERTED_OVERHEAD_ARM_ANGLES: {rel} {track_name} frame {f_idx + 1} "
                                    f"{side}UpperArm.rx + {side}LowerArm.rx = {u_rx:.1f} + {l_rx:.1f} = {chain_sum:.1f}deg > {MAX_ARM_CHAIN_RX_SUM_DEG:.0f}deg"
                                )

        if "LAYOUT_AUDIT" in txt:
            layout_audit_files.append(rel)
            if "TextFits" not in txt:
                errors.append(
                    f"LAYOUT_AUDIT_MISSING_TEXTFITS: {rel} emits LAYOUT_AUDIT without checking `.TextFits` "
                    f"(TextBounds alone misses subpixel/clipped UI text)"
                )

    return {
        "ok": len(errors) == 0,
        "tracks_checked": tracks_checked,
        "frames_checked": frames_checked,
        "layout_audit_files": layout_audit_files,
        "errors": errors,
        "warnings": warnings,
    }


def audit_game_escaped_defects(game_root: Path, *, strict_warnings: bool = False) -> dict[str, Any]:
    """Run all static escaped-defect gates against `game_root`."""
    if not game_root.is_dir():
        return {"ok": False, "game_root": str(game_root), "errors": [f"game root not found: {game_root}"], "warnings": []}

    src_files = _iter_src_luau(game_root)
    c1 = check_ui_kit_and_assets(game_root, src_files)
    c2 = check_billboards_and_nil_text(game_root, src_files)
    c3 = check_scrolling_and_modal_preload(game_root, src_files)
    c4 = check_topbar_and_click_sinks(game_root, src_files)
    c5 = check_copy_tofu_and_sprite_parity(game_root, src_files)
    c7 = check_loading_screen_and_plot_ux(game_root, src_files)
    c8 = check_character_aura_and_snow_safety(game_root, src_files)
    c9 = check_runtime_anim_and_loop_antipatterns(game_root, src_files)
    c10 = check_r15_anim_bounds_and_layout_textfits(game_root, src_files)

    checks = {
        "ui_kit_and_assets": c1,
        "billboards_and_nil_text": c2,
        "scrolling_and_modal_preload": c3,
        "topbar_and_click_sinks": c4,
        "copy_tofu_and_sprite_parity": c5,
        "loading_screen_and_plot_ux": c7,
        "character_aura_and_snow_safety": c8,
        "runtime_anim_and_loop_antipatterns": c9,
        "r15_anim_bounds_and_layout_textfits": c10,
    }
    all_errors = [e for c in checks.values() for e in c["errors"]]
    all_warnings = [w for c in checks.values() for w in c["warnings"]]
    ok = len(all_errors) == 0 and (not strict_warnings or len(all_warnings) == 0)

    return {
        "ok": ok,
        "game_root": str(game_root.resolve()),
        "src_files_scanned": len(src_files),
        "error_count": len(all_errors),
        "warning_count": len(all_warnings),
        "errors": all_errors,
        "warnings": all_warnings,
        "checks": checks,
    }


def _emit_json(arg_json: str | None, payload: dict[str, Any]) -> None:
    if arg_json == "-":
        print(json.dumps(payload, indent=2))
    elif arg_json:
        jp = Path(arg_json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    au = sub.add_parser("audit", help="run all graduated escaped-defect static checks on a Roblox game repo")
    au.add_argument("--game-root", required=True, help="path to game repository root")
    au.add_argument("--strict-warnings", action="store_true", help="fail non-zero on warnings as well as errors")
    au.add_argument("--json", nargs="?", const="-", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    payload = audit_game_escaped_defects(Path(args.game_root), strict_warnings=args.strict_warnings)
    _emit_json(args.json, payload)
    if args.json != "-":
        tag = "PASS" if payload["ok"] else "FAIL"
        print(
            f"{tag} escaped_defect_audit: {payload['src_files_scanned']} src files, "
            f"errors={payload['error_count']}, warnings={payload['warning_count']}"
        )
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
