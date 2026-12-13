#!/usr/bin/env python3
"""Permanent escaped-defect static & spatial gate for Roblox game repos (Open-Ro).

Graduates recurring defects caught during live `:99` blind persona playtests
(`apx-live1..3`, `seal-live2..3`, `fly-live2..3`) into fast offline gates run
BEFORE launching Roblox Studio:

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

Usage:
  python3 scripts/escaped_defect_audit.py audit --game-root /path/to/game --json
"""

from __future__ import annotations

import argparse
import json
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

    checks = {
        "ui_kit_and_assets": c1,
        "billboards_and_nil_text": c2,
        "scrolling_and_modal_preload": c3,
        "topbar_and_click_sinks": c4,
        "copy_tofu_and_sprite_parity": c5,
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
