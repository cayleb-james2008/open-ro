#!/usr/bin/env python3
"""OpenRO built-in default Anime Art & 24 FPS Chained 12-Frame Forge CLI (Law 11).

Implements the proven direct-style-transfer pipeline:
  - Repeatable `--ref-image` human art & R6 mannequin grounding (zero AI/YouTube slop)
  - Zero generic AI style buzzwords (gouache, impasto, chiaroscuro)
  - Camera-angle diversity enforcement
  - Strict 1-poster-per-asset R6 store thumbnails
  - Chained 3x(2x2) -> 12-frame @ 24 FPS (0.50s) Cinematics & #00FF00 Stand Attacks
  - Close-tabs-by-default (NEVER passes --keep-tab)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

FORBIDDEN_STYLE_BUZZWORDS = (
    "gouache",
    "impasto",
    "chiaroscuro",
    "cel shaded generic",
    "ai art",
)
FORBIDDEN_GORE_TERMS = ("graphic gore", "severed", "decapitat", "entrails")
BAD_REF_MARKERS = ("youtube", "yt_", "midjourney", "civitai", "ai_slop")


def validate_inputs(kind: str, subject: str, refs: list[str], allow_missing_refs: bool) -> None:
    if not refs:
        raise ValueError("Direct style transfer requires >= 1 --ref-image path.")
    for r in refs:
        rl = r.lower()
        for bad in BAD_REF_MARKERS:
            if bad in rl:
                raise ValueError(f"Unvetted reference path '{r}' matched blocked source '{bad}'.")
        if not allow_missing_refs and not Path(r).exists():
            raise ValueError(f"Reference image does not exist on disk: {r}")
    low = subject.lower()
    for buzz in FORBIDDEN_STYLE_BUZZWORDS:
        if buzz in low:
            raise ValueError(
                f"Generic style buzzword '{buzz}' forbidden — copy style directly from --ref-image."
            )
    for gore in FORBIDDEN_GORE_TERMS:
        if gore in low:
            raise ValueError(f"Forbidden gore term '{gore}' violates Roblox moderation safety.")
    if "rune" in low.split():
        raise ValueError("Forbidden term 'Rune' (#155); use Arcane/Spirit/Sigil instead.")
    if kind == "store-poster" and ("collage" in low or "split grid" in low):
        raise ValueError("Store thumbnails must be strictly 1 poster layout per image.")


def build_prompt(kind: str, subject: str, camera_angle: str, sheet_idx: int = 1) -> str:
    if kind == "store-poster":
        return (
            f"Copy the exact movie poster composition, color blocking, typography silhouette, and blocky Roblox R6 character styling "
            f"from the attached refs. Generate ONE single cohesive movie poster only. Camera: {camera_angle}. "
            f"Strictly 2 arms and 2 hands total, canonical weapon, mature shonen energy without gore. Subject: {subject}"
        )
    if kind == "card-border":
        return (
            f"Copy the ornate metallic/enamel border styling directly from ref 1. Render ONE centered vertical collector card frame "
            f"hugging the outer edges, leaving >=85% interior solid flat pure #00FF00 green chroma window. "
            f"Zero text, zero characters inside window. Subject: {subject}"
        )
    if kind == "icon-sheet":
        return (
            f"Copy the exact game UI icon finish, shading, and bold silhouette from ref 1 in an identical borderless grid on solid pure #00FF00 chroma green. "
            f"Zero grid lines, zero text labels. Subject: {subject}"
        )
    if kind in ("chained-12f-cinematic", "chained-12f-stand"):
        f_start = (sheet_idx - 1) * 4 + 1
        f_range = f"Frames {f_start}, {f_start+1}, {f_start+2}, {f_start+3}"
        bg_clause = (
            "flat solid pure #00FF00 bright chroma-green background across all 4 borderless equal 2x2 cells (ZERO white gutters, ZERO grid lines)"
            if kind == "chained-12f-stand"
            else "full-bleed widescreen 16:9 anime cinematic panels across all 4 borderless equal 2x2 cells (ZERO white gutters, ZERO grid lines)"
        )
        chain_clause = (
            "in an identical borderless 2x2 grid"
            if sheet_idx == 1
            else f"and continue sequentially right after Bottom-Right Frame {f_start - 1} of the attached 2x2 sheet (ref 2) in an identical borderless 2x2 grid"
        )
        return (
            f"Copy the exact art style, linework, palette, and character likeness from ref 1, {chain_clause} for {f_range} "
            f"ordered TL->TR->BL->BR. Scene: {bg_clause}, camera: {camera_angle}. "
            f"Constraints: strictly 2 arms and 2 hands total per character in every panel (never 3 arms), canonical weapon silhouette, "
            f"zero text, zero numbers, zero graphic gore or skulls. Subject: {subject}"
        )
    return (
        f"Copy the exact brushwork, lighting, palette, linework, and simplified atmosphere directly from ref 1. "
        f"Camera angle: {camera_angle}. Strictly 2 arms and 2 hands total, canonical weapon silhouette, "
        f"mature shonen tone without graphic gore, zero text, zero borders, zero watermarks. Subject: {subject}"
    )


IMAGEGEN_ENV_VAR = "CHATGPT_IMAGEGEN"
IMAGEGEN_HOME_REL = Path(".agents") / "skills" / "chatgpt-image-gen" / "chatgpt-imagegen"


def _is_executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def resolve_imagegen_executable(env: dict | None = None, home: Path | None = None) -> str:
    """Resolve the chatgpt-imagegen CLI, failing closed when it is absent.

    Order: $CHATGPT_IMAGEGEN -> PATH -> ~/.agents/skills/chatgpt-image-gen/chatgpt-imagegen.
    No workstation path is hardcoded: the fallback is always relative to Path.home().
    """
    env = dict(os.environ) if env is None else dict(env)
    base = Path.home() if home is None else Path(home)
    fallback = base / IMAGEGEN_HOME_REL

    override = (env.get(IMAGEGEN_ENV_VAR) or "").strip()
    if override:
        candidate = Path(override).expanduser()
        if _is_executable(candidate):
            return str(candidate)
        which_hit = shutil.which(override, path=env.get("PATH"))
        if which_hit:
            return which_hit
        raise FileNotFoundError(
            f"${IMAGEGEN_ENV_VAR} is set to {override!r} but no executable was found there; "
            f"unset it or point it at a real chatgpt-imagegen binary."
        )

    found = shutil.which("chatgpt-imagegen", path=env.get("PATH"))
    if found:
        return found

    if _is_executable(fallback):
        return str(fallback)

    raise FileNotFoundError(
        "chatgpt-imagegen executable not found: set $"
        f"{IMAGEGEN_ENV_VAR}, put 'chatgpt-imagegen' on PATH, or install it at {fallback}."
    )


def build_imagegen_cmd(
    prompt: str,
    refs: list[str],
    out_path: str,
    character_art: bool,
    executable: str | None = None,
) -> list[str]:
    exe = executable or resolve_imagegen_executable()
    cmd = [exe, prompt, "--mode", "edit"]
    for ref in refs:
        cmd.extend(["--ref-image", str(ref)])
    if character_art:
        cmd.append("--character-art")
    # NEVER pass --keep-tab: close automation tabs by default.
    cmd.extend(["--submit-method", "button", "-o", str(out_path), "--json"])
    return cmd


def check_cdp_no_leaked_chatgpt(cdp_url: str = "http://127.0.0.1:9222/json/list") -> dict:
    try:
        with urllib.request.urlopen(cdp_url, timeout=2.0) as resp:
            tabs = json.loads(resp.read().decode("utf-8"))
        leaked = [t.get("url", "") for t in tabs if "chatgpt" in (t.get("url", "")).lower()]
        return {"reachable": True, "total_tabs": len(tabs), "leaked_chatgpt_tabs": len(leaked)}
    except Exception as exc:
        return {"reachable": False, "error": str(exc)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kind",
        required=True,
        choices=[
            "card",
            "store-poster",
            "card-border",
            "icon-sheet",
            "chained-12f-cinematic",
            "chained-12f-stand",
        ],
    )
    parser.add_argument("--ref-image", action="append", default=[], dest="ref_images")
    parser.add_argument("--camera-angle", default="three-quarter over-the-shoulder medium close-up")
    parser.add_argument("--subject", required=True)
    parser.add_argument("--sheet-index", type=int, default=1, choices=[1, 2, 3])
    parser.add_argument("--out", required=True)
    parser.add_argument("--no-character-art", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        validate_inputs(args.kind, args.subject, args.ref_images, allow_missing_refs=args.dry_run)
        prompt = build_prompt(args.kind, args.subject, args.camera_angle, sheet_idx=args.sheet_index)
        cmd = build_imagegen_cmd(
            prompt, args.ref_images, args.out, character_art=not args.no_character_art
        )
    except (ValueError, FileNotFoundError) as err:
        payload = {"ok": False, "error": str(err)}
        print(json.dumps(payload, indent=2) if args.json else f"ERROR: {err}", file=sys.stderr)
        return 2

    if args.dry_run:
        payload = {
            "ok": True,
            "kind": args.kind,
            "prompt": prompt,
            "imagegen": cmd[0],
            "cmd": cmd,
            "keep_tab": False,
        }
        print(json.dumps(payload, indent=2))
        return 0

    proc = subprocess.run(cmd, capture_output=True, text=True)
    tab_audit = check_cdp_no_leaked_chatgpt()
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        return proc.returncode
    if args.json:
        print(json.dumps({"ok": True, "out": args.out, "tab_audit": tab_audit}))
    else:
        print(proc.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
