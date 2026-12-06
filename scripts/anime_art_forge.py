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
import re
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
FORBIDDEN_MODERATION_TERMS = (
    "skull",
    "cigarette",
    "tobacco",
    "profanity",
    "blood",
    "bleeding",
    "gore",
)
FORBIDDEN_BAKED_TERMS = (
    "baked text",
    "watermark",
    "logo",
    "card border",
    "baked frame",
    "poster border",
)
BAD_REF_MARKERS = ("youtube", "yt_", "midjourney", "civitai", "ai_slop")
DEFAULT_CAMERA_ANGLE = "three-quarter over-the-shoulder medium close-up"

# Curated real anime IP names/aliases. These are the DEFAULT subject anchors:
# direct style transfer preserves the real likeness; renaming happens in-game.
REAL_IP_ANCHORS = (
    "Sukuna",
    "Satoru Gojo",
    "Gojo Satoru",
    "Gojo",
    "Toji Fushiguro",
    "Toji",
    "Choso",
    "Mahoraga",
    "Yuji Itadori",
    "Megumi Fushiguro",
    "Nobara Kugisaki",
    "Maki Zenin",
    "Hakari Kinji",
    "Son Goku",
    "Goku",
    "Vegeta",
    "Naruto Uzumaki",
    "Sasuke Uchiha",
    "Kakashi Hatake",
    "Monkey D. Luffy",
    "Luffy",
    "Roronoa Zoro",
    "Zoro",
    "Sanji",
    "Tanjiro Kamado",
    "Nezuko Kamado",
    "Ichigo Kurosaki",
    "Kenpachi Zaraki",
    "Jotaro Kujo",
    "Dio Brando",
    "Eren Yeager",
    "Mikasa Ackerman",
    "Frieren",
    "Jinwoo Sung",
    "Sung Jin-Woo",
    "Igris",
    "Pikachu",
    "Jujutsu Kaisen",
    "Demon Slayer",
    "One Piece",
    "Dragon Ball",
    "Attack on Titan",
    "Solo Leveling",
    "Genshin Impact",
    "Six Eyes",
    "King of Curses",
    "Inverted Spear of Heaven",
    "Split-Soul Katana",
    "Shadow Monarch",
    "Joyful Sun Emperor",
    "Hollow Purple",
    "Black Flash",
    "Rasengan",
    "Sharingan",
    "Gear Fifth",
    "Bankai",
)

REAL_IP_RENAME_CLAUSE = (
    "Copy the exact character likeness, linework, palette and lighting from the verified human "
    "reference; keep the real character recognizable under a new in-game name and title that "
    "differ from the source franchise; zero baked text, zero logos, zero watermarks."
)


def _normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def find_real_ip_anchors(text: str) -> list[str]:
    """Return curated real anime IP names/aliases present in a prompt or path."""
    norm = _normalize(text)
    hits: list[str] = []
    for name in REAL_IP_ANCHORS:
        needle = _normalize(name)
        if re.search(rf"(?<![a-z0-9]){re.escape(needle)}(?![a-z0-9])", norm):
            hits.append(name)
    return hits


def validate_real_ip(*texts: str) -> None:
    """Real anime IPs are the default; only unvetted sources are rejected."""
    for text in texts:
        low = text.lower()
        for bad in BAD_REF_MARKERS:
            if bad in low:
                raise ValueError(f"Unvetted reference {text!r} matched blocked source {bad!r}.")


def validate_inputs(
    kind: str,
    subject: str,
    refs: list[str],
    allow_missing_refs: bool,
    camera_angle: str | None = None,
) -> None:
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
    for gore in FORBIDDEN_GORE_TERMS + FORBIDDEN_MODERATION_TERMS:
        if gore in low:
            raise ValueError(f"Forbidden gore/moderation term '{gore}' violates Roblox safety.")
    for baked in FORBIDDEN_BAKED_TERMS:
        if baked in low:
            raise ValueError(
                f"Forbidden baked UI term '{baked}' — Roblox UI draws text, logos and borders natively."
            )
    if kind in ("card", "store-poster") and camera_angle == DEFAULT_CAMERA_ANGLE:
        raise ValueError(
            "Camera-angle diversity requires an explicit --camera-angle per card/poster "
            "(never reuse the default framing across a roster)."
        )
    validate_real_ip(subject, camera_angle or "", *refs)
    if "rune" in low.split():
        raise ValueError("Forbidden term 'Rune' (#155); use Arcane/Spirit/Sigil instead.")
    if kind == "store-poster" and ("collage" in low or "split grid" in low):
        raise ValueError("Store thumbnails must be strictly 1 poster layout per image.")


def _build_prompt_base(kind: str, subject: str, camera_angle: str, sheet_idx: int = 1) -> str:
    if kind == "store-poster":
        return (
            f"Copy the exact movie poster composition, color blocking, and title-area negative space "
            f"from the attached refs. Generate ONE single cohesive movie poster only. Camera: {camera_angle}. "
            f"Strictly 2 arms and 2 hands total, canonical weapon, mature shonen energy without gore. "
            f"Zero text, zero baked text, zero logos, zero watermarks, zero card borders, zero baked frames "
            f"(Roblox UI draws typography and frames natively). Subject: {subject}"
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
            f"ordered TL->TR->BL->BR. This is 1 of 3 chained 2x2 sheets = 12 frames total at 24 FPS (0.50s playback). "
            f"Scene: {bg_clause}, camera: {camera_angle}. "
            f"Constraints: strictly 2 arms and 2 hands total per character in every panel (never 3 arms), canonical weapon silhouette, "
            f"zero text, zero numbers, zero graphic gore or skulls. Subject: {subject}"
        )
    return (
        f"Copy the exact brushwork, lighting, palette, linework, and simplified atmosphere directly from ref 1. "
        f"Camera angle: {camera_angle}. Strictly 2 arms and 2 hands total, canonical weapon silhouette, "
        f"mature shonen tone without graphic gore, zero text, zero borders, zero watermarks. Subject: {subject}"
    )


def build_prompt(kind: str, subject: str, camera_angle: str, sheet_idx: int = 1) -> str:
    """Prompt with the real-IP likeness and rename clause appended to every kind."""
    base = _build_prompt_base(kind, subject, camera_angle, sheet_idx=sheet_idx)
    return f"{base} {REAL_IP_RENAME_CLAUSE}"


def validate_generated_prompt(kind: str, prompt: str) -> None:
    """Fail closed if a generated prompt lost a craft lesson from the game notes."""
    low = prompt.lower()
    if kind == "store-poster":
        required = (
            "one single cohesive movie poster",
            "zero baked text",
            "zero logos",
            "zero card borders",
            "2 arms and 2 hands",
        )
    elif kind == "card":
        required = ("zero text", "zero borders", "zero watermarks", "2 arms and 2 hands")
    elif kind in ("chained-12f-cinematic", "chained-12f-stand"):
        required = ("2x2", "12 frames total at 24 fps", "zero text", "2 arms and 2 hands")
    elif kind == "card-border":
        required = ("#00ff00", "zero text")
    else:  # icon-sheet
        required = ("#00ff00", "zero grid lines", "zero text")
    missing = [token for token in required if token not in low]
    if missing:
        raise ValueError(f"Forge prompt lost required craft constraints: {missing}")
    if "new in-game name and title" not in low:
        raise ValueError("Forge prompt must keep the real likeness under a new in-game name and title")
    validate_real_ip(prompt)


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
    parser.add_argument(
        "--camera-angle",
        default=DEFAULT_CAMERA_ANGLE,
        help="Distinct framing per card/poster; the default is rejected for card and poster kinds",
    )
    parser.add_argument("--subject", required=True)
    parser.add_argument("--sheet-index", type=int, default=1, choices=[1, 2, 3])
    parser.add_argument("--out", required=True)
    parser.add_argument("--no-character-art", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        validate_inputs(
            args.kind,
            args.subject,
            args.ref_images,
            allow_missing_refs=args.dry_run,
            camera_angle=args.camera_angle,
        )
        prompt = build_prompt(args.kind, args.subject, args.camera_angle, sheet_idx=args.sheet_index)
        validate_generated_prompt(args.kind, prompt)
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
