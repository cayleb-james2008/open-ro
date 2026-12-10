#!/usr/bin/env python3
"""OpenRO built-in default Anime Art & 24 FPS Chained 12-Frame Forge CLI (Law 11).

Implements the proven direct-style-transfer pipeline:
  - Repeatable `--ref-image` human art grounding (zero AI/YouTube slop)
  - Zero generic AI style buzzwords (gouache, impasto, chiaroscuro)
  - Camera-angle diversity enforcement
  - Strict 1-poster-per-asset store thumbnails
  - Chained 3x(2x2) -> 12-frame @ 24 FPS (0.50s) Cinematics & #00FF00 Stand Attacks
  - Close-tabs-by-default (NEVER passes --keep-tab)
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import urllib.parse
from collections import defaultdict
from pathlib import Path
from typing import Any

IMAGEGEN_TIMEOUT_SECS = 600  # browser imagegen can legitimately take minutes; bound it anyway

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
FORBIDDEN_SLOPPY_FX_TERMS = (
    "fx_speedlines",
    "radial speed lines",
    "spinning speedlines",
    "generic speedlines",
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

REFERENCE_FIDELITY_CLAUSE = (
    "Copy the exact character likeness, linework, palette and lighting from the verified human "
    "reference when a character is requested; follow the target project's naming decisions and "
    "preserve existing IDs; zero baked text, zero logos, zero watermarks."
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
    for sloppy_fx in FORBIDDEN_SLOPPY_FX_TERMS:
        if sloppy_fx in low:
            raise ValueError(
                f"Sloppy speed-line term '{sloppy_fx}' forbidden — generate bespoke 4-6 frame "
                "Anime Sakuga Impact Frame sequences instead."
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
    if kind == "style-locked-icon-sheet":
        return (
            f"Use ref 1 as the ONE single style-lock reference across every UI, HUD, potion, upgrade, skill, and GamePass/Store Pass icon in the game: "
            f"copy its exact bold black ink outlines, sharp angled comic ink shadow creases, vivid multi-tone anime cel-shaded gradient fills, "
            f"and razor-sharp diagonal glossy highlights on a solid flat pure #000000 black background (Instant power=0, clean wide #000000 black gutters). "
            f"Zero grid lines, zero boxes or frames, zero text labels, zero numbers, zero reused HUD symbols. Subject: {subject}"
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
    """Prompt with reference fidelity and project naming guidance."""
    base = _build_prompt_base(kind, subject, camera_angle, sheet_idx=sheet_idx)
    return f"{base} {REFERENCE_FIDELITY_CLAUSE}"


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
    elif kind == "style-locked-icon-sheet":
        required = ("single style-lock reference", "#000000", "zero grid lines", "zero text")
    else:  # icon-sheet
        required = ("#00ff00", "zero grid lines", "zero text")
    missing = [token for token in required if token not in low]
    if missing:
        raise ValueError(f"Forge prompt lost required craft constraints: {missing}")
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
    # Preserve cloud data: the image CLI's cleanup can permanently empty trash.
    # Keep the usual automatic closure of automation tabs.
    cmd.extend(["--keep-cloud", "--submit-method", "button", "-o", str(out_path), "--json"])
    return cmd


def check_cdp_no_leaked_chatgpt(cdp_url: str = "http://127.0.0.1:9222/json/list") -> dict:
    try:
        with urllib.request.urlopen(cdp_url, timeout=2.0) as resp:
            tabs = json.loads(resp.read().decode("utf-8"))
        leaked = [t.get("url", "") for t in tabs if "chatgpt" in (t.get("url", "")).lower()]
        return {"reachable": True, "total_tabs": len(tabs), "leaked_chatgpt_tabs": len(leaked)}
    except Exception as exc:
        return {"reachable": False, "error": str(exc)}


# ---------------------------------------------------------------------------
# Style-Locked Night+Day Icon Slicing, Day Twin Derivation, Headshots & Audit
# ---------------------------------------------------------------------------

DEFAULT_HEADSHOT_CROP = (0.50, 0.27, 0.48)
_UPGRADE_TIER_RE = re.compile(r"^(?:upg|upgrade)[_:](.+?)_t([123])$", re.IGNORECASE)


def _require_imaging_deps() -> tuple[Any, Any, Any, Any, Any]:
    import numpy as np
    from PIL import Image, ImageFilter
    from scipy import ndimage

    return np, Image, ImageFilter, ndimage, Image.Resampling.LANCZOS


def _open_image(src: Path | str | Any, mode: str) -> Any:
    _, Image, _, _, _ = _require_imaging_deps()
    if isinstance(src, Image.Image):
        return src.convert(mode)
    path = Path(src)
    if not path.is_file():
        raise FileNotFoundError(f"Image file not found: {path}")
    with Image.open(path) as opened:
        return opened.convert(mode)


def _border_max_alpha(rgba_arr: Any) -> int:
    alpha = rgba_arr[:, :, 3]
    if alpha.size == 0:
        return 0
    return int(
        max(
            int(alpha[0, :].max()),
            int(alpha[-1, :].max()),
            int(alpha[:, 0].max()),
            int(alpha[:, -1].max()),
        )
    )


def _alpha_bleed(rgba: Any, iters: int = 8) -> Any:
    np, _, _, ndimage, _ = _require_imaging_deps()
    out = rgba.copy()
    alpha = out[:, :, 3]
    rgb = out[:, :, :3].astype(np.float32)
    valid = alpha > 16
    struct3 = np.ones((3, 3), dtype=bool)
    for _ in range(iters):
        if bool(valid.all()):
            break
        dilated = ndimage.binary_dilation(valid, structure=struct3)
        ring = dilated & (~valid)
        if not bool(ring.any()):
            break
        cnt_nb = ndimage.uniform_filter(valid.astype(np.float32), size=3, mode="nearest")
        for c in range(3):
            sum_nb = ndimage.uniform_filter(
                np.where(valid, rgb[:, :, c], 0.0), size=3, mode="nearest"
            )
            avg = np.where(cnt_nb > 1e-5, sum_nb / np.maximum(cnt_nb, 1e-5), rgb[:, :, c])
            rgb[:, :, c] = np.where(ring, avg, rgb[:, :, c])
        valid = dilated
    out[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out


def _find_split_indices(line_max: Any, count: int) -> list[int]:
    """Find `count - 1` split positions along clean pure-black gutters."""
    np, _, _, _, _ = _require_imaging_deps()
    n = int(len(line_max))
    if count <= 1:
        return []
    splits: list[int] = []
    for k in range(1, count):
        lo = max(1, int(round(n * (k - 0.30) / count)))
        hi = min(n - 1, int(round(n * (k + 0.30) / count)))
        if splits:
            lo = max(lo, splits[-1] + 1)
        if lo >= hi:
            splits.append(int(round(n * k / count)))
            continue
        empty = [i for i in range(lo, hi) if int(line_max[i]) <= 12]
        if empty:
            splits.append((min(empty) + max(empty)) // 2)
        else:
            splits.append(int(lo + int(np.argmin(line_max[lo:hi]))))
    return splits


def _extract_black_bg_icon(
    cell: Any,
    icon_name: str,
    *,
    keep_interior_dark: set[str] | frozenset[str],
    hole_min_area_overrides: dict[str, int],
    dark_bg_threshold: float = 16.0,
    enclosed_black_threshold: float = 7.0,
    default_hole_min_area: int = 120,
) -> Any:
    """Extract a crisp anime cel icon from a pure #000000 black background while keeping dark ink."""
    np, Image, _, ndimage, _ = _require_imaging_deps()
    arr = np.array(cell.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    max_rgb = arr.max(axis=2)
    min_rgb = arr.min(axis=2)
    sat = (max_rgb - min_rgb) / np.maximum(max_rgb, 1.0)
    struct3 = np.ones((3, 3), dtype=bool)

    # 1. Outer connected-component flood-fill of near-black background from all 4 cell edges.
    dark_bg_cand = max_rgb <= dark_bg_threshold
    seeds = np.zeros((h, w), dtype=bool)
    seeds[0, :] = dark_bg_cand[0, :]
    seeds[-1, :] = dark_bg_cand[-1, :]
    seeds[:, 0] = dark_bg_cand[:, 0]
    seeds[:, -1] = dark_bg_cand[:, -1]
    bg = ndimage.binary_propagation(seeds, mask=dark_bg_cand, structure=struct3)

    # 2. Clear genuine enclosed pure-black pockets (rings, padlock shackles, crossed-blade gaps),
    #    requiring inscribed radius >= 3.2px so thin dark ink outlines are preserved intact.
    if icon_name not in keep_interior_dark:
        min_area = int(hole_min_area_overrides.get(icon_name, default_hole_min_area))
        pure_black = (max_rgb <= enclosed_black_threshold) & (~bg)
        labeled, num = ndimage.label(pure_black, structure=struct3)
        if num > 0:
            sizes = ndimage.sum(pure_black, labeled, range(1, num + 1))
            for comp_id, sz in enumerate(sizes, start=1):
                if sz >= min_area:
                    comp_mask = labeled == comp_id
                    max_r = float(ndimage.distance_transform_edt(comp_mask).max())
                    if max_r >= 3.2:
                        bg |= comp_mask

    # 3. Distance-weighted anti-aliasing and outer glow un-premultiplication.
    dist_from_bg = ndimage.distance_transform_edt(~bg)
    alpha = np.where(bg, 0.0, 255.0)
    outer_glow = (
        (~bg)
        & (dist_from_bg <= 12.0)
        & (max_rgb < 110.0)
        & ((dist_from_bg <= 2.2) | ((sat > 0.25) & (max_rgb < 75.0)) | (max_rgb < 28.0))
    )
    glow_alpha = np.clip((max_rgb - 8.0) / 96.0, 0.0, 1.0) * 255.0
    dist_weight = np.clip((dist_from_bg - 1.4) / 8.0, 0.0, 1.0)
    blended_alpha = np.where(
        max_rgb < 36.0,
        glow_alpha,
        glow_alpha * (1.0 - dist_weight * 0.75) + 255.0 * (dist_weight * 0.75),
    )
    alpha = np.where(outer_glow, np.minimum(alpha, blended_alpha), alpha)

    a_norm = alpha / 255.0
    unpremult_mask = outer_glow & (a_norm > 0.02) & (a_norm < 0.98)
    denom = np.maximum(a_norm, 0.30)[:, :, None]
    rgb_bright = np.clip(arr / denom, 0.0, 255.0)
    rgb = np.where(unpremult_mask[:, :, None], rgb_bright, arr)

    # 4. Drop tiny stray isolated noise specks (<16px) outside main icon silhouette.
    fg = alpha >= 24.0
    labeled_fg, num_fg = ndimage.label(fg, structure=struct3)
    if num_fg > 1:
        sizes_fg = ndimage.sum(fg, labeled_fg, range(1, num_fg + 1))
        for cid, sz in enumerate(sizes_fg, start=1):
            if sz < 16:
                alpha[labeled_fg == cid] = 0.0

    rgba = np.dstack(
        [
            np.clip(rgb[:, :, 0], 0, 255).astype(np.uint8),
            np.clip(rgb[:, :, 1], 0, 255).astype(np.uint8),
            np.clip(rgb[:, :, 2], 0, 255).astype(np.uint8),
            np.clip(alpha, 0, 255).astype(np.uint8),
        ]
    )
    rgba = _alpha_bleed(rgba, iters=8)
    return Image.fromarray(rgba, mode="RGBA")


def _normalize_icon_canvas(extracted: Any, *, size: int = 256, content_size: int = 216) -> Any:
    """Center and fit an extracted RGBA icon into a square canvas with border_max_alpha == 0."""
    np, Image, _, _, lanczos = _require_imaging_deps()
    if size < 16:
        raise ValueError(f"icon canvas size must be >= 16, got {size}")
    max_content = max(8, size - 4)
    fit = min(max(8, content_size), max_content)

    arr = np.array(extracted.convert("RGBA"))
    ys, xs = np.where(arr[:, :, 3] > 20)
    if len(xs) > 0 and len(ys) > 0:
        bx0, by0 = int(xs.min()), int(ys.min())
        bx1, by1 = int(xs.max()) + 1, int(ys.max()) + 1
        cropped = extracted.crop((bx0, by0, bx1, by1))
    else:
        cropped = extracted

    cw, ch = cropped.size
    scale = min(fit / max(1, cw), fit / max(1, ch))
    nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), lanczos)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(resized, ((size - nw) // 2, (size - nh) // 2), resized)
    return canvas


def derive_day_icon(
    src: Path | str | Any,
    out_path: Path | str | None = None,
    *,
    outline_rgb: tuple[int, int, int] = (20, 24, 36),
    outline_px: float = 2.4,
    border_margin_px: int = 3,
) -> Any:
    """Derive a matched sunlit Day-mode twin icon for #F4F7FB light surfaces.

    Preserves the locked Night icon silhouette while trimming muddy dark outer bloom,
    recalibrating shadows/saturation for daylight contrast, and adding a crisp deep
    charcoal-ink outer contour (#141824 by default) with border_max_alpha == 0.
    """
    np, Image, ImageFilter, ndimage, _ = _require_imaging_deps()
    night_im = _open_image(src, "RGBA")
    arr = np.array(night_im, dtype=np.float32)
    h, w, _ = arr.shape
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]

    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    max_c = rgb.max(axis=2)
    min_c = rgb.min(axis=2)
    sat = (max_c - min_c) / np.maximum(max_c, 1.0)

    # 1. Trim soft low-alpha dark night-bloom haze so icons stay crisp on #F4F7FB.
    a_norm = alpha / 255.0
    trimmed_a = np.where(
        a_norm < 0.85,
        np.clip((a_norm - 0.14) / (0.85 - 0.14), 0.0, 1.0) * 0.85,
        a_norm,
    )
    dark_haze = (a_norm < 0.55) & (lum < 55.0)
    trimmed_a = np.where(
        dark_haze, trimmed_a * np.clip((lum - 18.0) / 37.0, 0.0, 1.0), trimmed_a
    )

    # 2. Sunlit daytime cel-shading recalibration (preserving internal charcoal ink).
    ink_weight = np.clip((38.0 - lum) / 24.0, 0.0, 1.0) * np.clip((0.42 - sat) / 0.25, 0.0, 1.0)
    color_weight = 1.0 - ink_weight

    r01 = np.clip(rgb / 255.0, 0.0, 1.0)
    lifted = np.power(r01, 0.88) * 255.0
    hi_boost = np.clip((lum - 145.0) / 110.0, 0.0, 1.0)[:, :, None]
    lifted = lifted + hi_boost * 12.0

    l_lum = (
        0.299 * lifted[:, :, 0] + 0.587 * lifted[:, :, 1] + 0.114 * lifted[:, :, 2]
    )[:, :, None]
    sat_boost = 1.0 + 0.14 * np.clip(sat / 0.25, 0.0, 1.0)[:, :, None]
    vivid = l_lum + (lifted - l_lum) * sat_boost

    charcoal = np.array(outline_rgb, dtype=np.float32)[None, None, :]
    recal_rgb = np.clip(
        vivid * color_weight[:, :, None] + charcoal * ink_weight[:, :, None], 0.0, 255.0
    )
    sharp_im = Image.fromarray(recal_rgb.astype(np.uint8), mode="RGB").filter(
        ImageFilter.UnsharpMask(radius=1.0, percent=45, threshold=4)
    )
    recal_rgb = np.array(sharp_im, dtype=np.float32)

    # 3. Crisp dark contour strictly inside the safe border margin (border_max_alpha == 0).
    margin = max(0, min(int(border_margin_px), min(h, w) // 4))
    if margin > 0:
        trimmed_a[0, :] = 0.0
        trimmed_a[-1, :] = 0.0
        trimmed_a[:, 0] = 0.0
        trimmed_a[:, -1] = 0.0

    core_mask = trimmed_a >= 0.45
    if bool(core_mask.any()) and outline_px > 0.0:
        dist_outside = ndimage.distance_transform_edt(~core_mask)
        stroke_alpha = np.clip(((outline_px + 0.5) - dist_outside) / 1.15, 0.0, 1.0)
    else:
        stroke_alpha = np.zeros((h, w), dtype=np.float32)

    if margin > 0:
        stroke_alpha[:margin, :] = 0.0
        stroke_alpha[-margin:, :] = 0.0
        stroke_alpha[:, :margin] = 0.0
        stroke_alpha[:, -margin:] = 0.0

    fg_a = trimmed_a
    bg_a = stroke_alpha
    out_a = fg_a + bg_a * (1.0 - fg_a)
    safe_out_a = np.maximum(out_a, 1e-5)
    out_rgb = (
        recal_rgb * fg_a[:, :, None] + charcoal * (bg_a * (1.0 - fg_a))[:, :, None]
    ) / safe_out_a[:, :, None]

    out_rgba = np.dstack(
        [
            np.clip(out_rgb[:, :, 0], 0, 255).astype(np.uint8),
            np.clip(out_rgb[:, :, 1], 0, 255).astype(np.uint8),
            np.clip(out_rgb[:, :, 2], 0, 255).astype(np.uint8),
            np.clip(out_a * 255.0, 0, 255).astype(np.uint8),
        ]
    )
    out_rgba = _alpha_bleed(out_rgba, iters=6)
    day_im = Image.fromarray(out_rgba, mode="RGBA")
    if out_path is not None:
        dest = Path(out_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        day_im.save(dest, format="PNG", optimize=True)
    return day_im


def slice_style_locked_icon_grid(
    sheet: Path | str | Any,
    names: list[str],
    *,
    cols: int = 2,
    rows: int = 2,
    out_dir: Path | str | None = None,
    day_out_dir: Path | str | None = None,
    size: int = 256,
    content_size: int = 216,
    keep_interior_dark: set[str] | frozenset[str] | None = None,
    hole_min_area_overrides: dict[str, int] | None = None,
    dark_bg_threshold: float = 16.0,
    enclosed_black_threshold: float = 7.0,
    default_hole_min_area: int = 120,
) -> dict[str, dict[str, Any]]:
    """Slice a pure-#000000 style-locked icon grid into RGBA Night icons (+ optional Day twins).

    Uses dynamic black-gutter split detection, outer + enclosed pure-black flood-fill
    preserving dark manga ink outlines, and guarantees border_max_alpha == 0.
    """
    np, _, _, _, _ = _require_imaging_deps()
    if cols < 1 or rows < 1:
        raise ValueError(f"cols and rows must be >= 1, got cols={cols}, rows={rows}")
    if not names:
        raise ValueError("names must contain at least one icon name")
    if len(names) > cols * rows:
        raise ValueError(f"Received {len(names)} names for a {cols}x{rows} grid")

    im = _open_image(sheet, "RGB")
    arr = np.array(im)
    h, w, _ = arr.shape
    x_splits = [0, *_find_split_indices(arr.max(axis=(0, 2)), cols), w]
    y_splits = [0, *_find_split_indices(arr.max(axis=(1, 2)), rows), h]

    boxes: list[tuple[int, int, int, int]] = []
    for r in range(rows):
        for c in range(cols):
            boxes.append((x_splits[c], y_splits[r], x_splits[c + 1], y_splits[r + 1]))

    keep_set = frozenset(keep_interior_dark or ())
    overrides = dict(hole_min_area_overrides or {})
    night_dir = Path(out_dir) if out_dir is not None else None
    day_dir = Path(day_out_dir) if day_out_dir is not None else None
    if night_dir is not None:
        night_dir.mkdir(parents=True, exist_ok=True)
    if day_dir is not None:
        day_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, dict[str, Any]] = {}
    for name, box in zip(names, boxes):
        cell = im.crop(box)
        extracted = _extract_black_bg_icon(
            cell,
            name,
            keep_interior_dark=keep_set,
            hole_min_area_overrides=overrides,
            dark_bg_threshold=dark_bg_threshold,
            enclosed_black_threshold=enclosed_black_threshold,
            default_hole_min_area=default_hole_min_area,
        )
        night_im = _normalize_icon_canvas(extracted, size=size, content_size=content_size)
        na = np.array(night_im)
        border_alpha = _border_max_alpha(na)
        if border_alpha != 0:
            raise ValueError(
                f"Sliced icon '{name}' violated border_max_alpha == 0 (got {border_alpha})"
            )
        transparent_pct = round(100.0 * float((na[:, :, 3] < 10).sum()) / float(na[:, :, 3].size), 2)

        entry: dict[str, Any] = {
            "image": night_im,
            "size": (size, size),
            "border_max_alpha": border_alpha,
            "transparent_pct": transparent_pct,
        }
        if night_dir is not None:
            dest = night_dir / f"{name}.png"
            night_im.save(dest, format="PNG", optimize=True)
            entry["path"] = str(dest)
            entry["sha256"] = _sha256_file(dest)

        if day_dir is not None:
            day_dest = day_dir / f"{name}.png"
            day_im = derive_day_icon(night_im, day_dest)
            da = np.array(day_im)
            day_border = _border_max_alpha(da)
            if day_border != 0:
                raise ValueError(
                    f"Day icon '{name}' violated border_max_alpha == 0 (got {day_border})"
                )
            entry["day_image"] = day_im
            entry["day_path"] = str(day_dest)
            entry["day_border_max_alpha"] = day_border
            entry["day_sha256"] = _sha256_file(day_dest)

        results[name] = entry

    return results


def extract_character_headshot(
    src: Path | str | Any,
    out_path: Path | str | None = None,
    *,
    size: int = 128,
    crop_override: tuple[float, float, float] | None = None,
    sharpen: bool = True,
) -> Any:
    """Smart upper-center portrait crop -> crisp square RGB character headshot (default 128x128)."""
    np, Image, ImageFilter, _, lanczos = _require_imaging_deps()
    if size < 16:
        raise ValueError(f"headshot size must be >= 16, got {size}")

    rgba_im = _open_image(src, "RGBA")
    w, h = rgba_im.size
    rgba_arr = np.array(rgba_im)
    rgb_im = rgba_im.convert("RGB")
    rgb_arr = np.array(rgb_im, dtype=np.float32)

    if crop_override is not None:
        cx_f, cy_f, side_f = crop_override
        cx = int(round(w * cx_f))
        cy = int(round(h * cy_f))
        side = int(round(w * side_f))
    else:
        alpha = rgba_arr[:, :, 3]
        has_alpha_cutout = bool(alpha.min() < 20 and alpha.max() > 200)
        if has_alpha_cutout:
            ys, xs = np.where(alpha > 20)
            bx0, bx1 = int(xs.min()), int(xs.max()) + 1
            by0, by1 = int(ys.min()), int(ys.max()) + 1
            bw = max(1, bx1 - bx0)
            bh = max(1, by1 - by0)
            cx = int(round(0.5 * (bx0 + bx1)))
            cy = int(round(by0 + 0.24 * bh))
            side = int(round(0.48 * bw))
        else:
            # Upper-center portrait prior refined by upper-band foreground contrast saliency.
            prior_cx = w * DEFAULT_HEADSHOT_CROP[0]
            prior_cy = h * DEFAULT_HEADSHOT_CROP[1]
            y0_b, y1_b = int(round(h * 0.06)), max(2, int(round(h * 0.50)))
            x0_b, x1_b = int(round(w * 0.12)), max(2, int(round(w * 0.88)))
            band = rgb_arr[y0_b:y1_b, x0_b:x1_b]
            border_samples = np.concatenate(
                [rgb_arr[0, :, :], rgb_arr[-1, :, :], rgb_arr[:, 0, :], rgb_arr[:, -1, :]],
                axis=0,
            )
            bg_med = np.median(border_samples, axis=0)
            color_diff = np.linalg.norm(band - bg_med[None, None, :], axis=2)
            lum_band = 0.299 * band[:, :, 0] + 0.587 * band[:, :, 1] + 0.114 * band[:, :, 2]
            gy, gx = np.gradient(lum_band) if band.shape[0] > 1 and band.shape[1] > 1 else (0.0, 0.0)
            grad = np.hypot(gx, gy)
            sal = np.maximum(color_diff - 14.0, 0.0) + 1.4 * grad

            bh_b, bw_b = sal.shape
            yy, xx = np.indices((bh_b, bw_b), dtype=np.float32)
            abs_x = xx + x0_b
            abs_y = yy + y0_b
            prior_w = np.exp(
                -(
                    ((abs_x - prior_cx) / max(1.0, w * 0.28)) ** 2
                    + ((abs_y - prior_cy) / max(1.0, h * 0.20)) ** 2
                )
            )
            weights = sal * prior_w
            w_sum = float(weights.sum())
            if w_sum > 1e-3:
                sal_cx = float((weights * abs_x).sum() / w_sum)
                sal_cy = float((weights * abs_y).sum() / w_sum)
                cx = int(round(max(w * 0.22, min(w * 0.78, 0.35 * prior_cx + 0.65 * sal_cx))))
                cy = int(round(max(h * 0.14, min(h * 0.42, 0.35 * prior_cy + 0.65 * sal_cy))))
            else:
                cx = int(round(prior_cx))
                cy = int(round(prior_cy))
            side = int(round(w * DEFAULT_HEADSHOT_CROP[2]))

    min_side = min(64, w, h)
    side = max(min_side, min(side, w, h))
    x0 = max(0, min(w - side, cx - side // 2))
    y0 = max(0, min(h - side, cy - side // 2))

    crop = rgb_im.crop((x0, y0, x0 + side, y0 + side))
    head = crop.resize((size, size), lanczos)
    if sharpen:
        head = head.filter(ImageFilter.UnsharpMask(radius=1.1, percent=115, threshold=2))
    if out_path is not None:
        dest = Path(out_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        head.save(dest, format="PNG", optimize=True)
    return head


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _classify_icon_category(name: str) -> str:
    low = name.strip().lower()
    if low.startswith(("potion_", "potion:")):
        return "potion"
    if low.startswith(("upg_", "upgrade_", "upg:", "upgrade:")):
        return "upgrade"
    if low.startswith(("skill_", "skill:")):
        return "skill"
    if low.startswith(("stat_", "stat:")):
        return "stat"
    return "hud"


def audit_icon_uniqueness(
    icons_dir: Path | str | None = None,
    *,
    slot_map: dict[str, Path | str] | None = None,
    hud_dir: Path | str | None = None,
    require_upgrade_tiers: bool = False,
) -> dict[str, Any]:
    """Audit SHA-256 uniqueness across potion/upgrade/skill/stat icons and flag reused HUD icons."""
    if icons_dir is None and slot_map is None:
        raise ValueError("Provide icons_dir and/or slot_map to audit_icon_uniqueness()")

    entries: list[tuple[str, str, Path]] = []
    if icons_dir is not None:
        root = Path(icons_dir)
        if not root.is_dir():
            raise FileNotFoundError(f"Icons directory not found: {root}")
        for png in sorted(root.glob("*.png")):
            entries.append((png.stem, _classify_icon_category(png.stem), png))

    if slot_map is not None:
        for logical_name, raw_path in sorted(slot_map.items()):
            entries.append((logical_name, _classify_icon_category(logical_name), Path(raw_path)))

    hud_hashes: dict[str, list[str]] = defaultdict(list)
    if hud_dir is not None:
        hroot = Path(hud_dir)
        if not hroot.is_dir():
            raise FileNotFoundError(f"HUD icons directory not found: {hroot}")
        for png in sorted(hroot.glob("*.png")):
            hud_hashes[_sha256_file(png)].append(png.stem)

    missing_files: list[str] = []
    hash_to_items: dict[str, list[tuple[str, str]]] = defaultdict(list)
    category_counts: dict[str, int] = defaultdict(int)
    upgrade_tiers: dict[str, set[str]] = defaultdict(set)

    for name, cat, path in entries:
        category_counts[cat] += 1
        m = _UPGRADE_TIER_RE.match(name)
        if m:
            upgrade_tiers[m.group(1).lower()].add(f"t{m.group(2)}")
        if not path.is_file():
            missing_files.append(f"{name} -> {path}")
            continue
        digest = _sha256_file(path)
        hash_to_items[digest].append((name, cat))
        if cat == "hud" and name not in hud_hashes[digest]:
            hud_hashes[digest].append(name)

    duplicate_groups: list[dict[str, Any]] = []
    reused_hud_icons: list[dict[str, Any]] = []
    incomplete_upgrade_tiers: list[dict[str, Any]] = []
    violations: list[str] = []

    for missing in missing_files:
        violations.append(f"missing icon file: {missing}")

    for digest, items in sorted(hash_to_items.items()):
        non_hud = [(n, c) for (n, c) in items if c != "hud"]
        hud_names = sorted(set(hud_hashes.get(digest, [])))
        if non_hud and hud_names:
            offending = sorted({n for (n, _) in non_hud})
            reused_hud_icons.append(
                {
                    "sha256": digest,
                    "icons": offending,
                    "hud_icons": hud_names,
                }
            )
            violations.append(
                f"reused HUD icon ({digest[:12]}): {', '.join(offending)} reuses HUD icon(s) "
                f"{', '.join(hud_names)} — generate distinct bespoke item/potion/upgrade art"
            )
        if len(items) > 1:
            names_sorted = sorted(n for (n, _) in items)
            cats_sorted = sorted({c for (_, c) in items})
            duplicate_groups.append(
                {
                    "sha256": digest,
                    "icons": names_sorted,
                    "categories": cats_sorted,
                }
            )
            violations.append(
                f"duplicate icon SHA-256 ({digest[:12]}): {', '.join(names_sorted)} "
                f"(categories: {', '.join(cats_sorted)})"
            )

    if require_upgrade_tiers:
        for base, tiers in sorted(upgrade_tiers.items()):
            missing_t = [t for t in ("t1", "t2", "t3") if t not in tiers]
            if missing_t:
                incomplete_upgrade_tiers.append({"upgrade": base, "missing_tiers": missing_t})
                violations.append(
                    f"incomplete upgrade evolution for '{base}': missing {', '.join(missing_t)} "
                    "(every upgrade requires distinct T1 -> T2 -> T3 evolution icons)"
                )

    return {
        "ok": len(violations) == 0,
        "checked_count": len(entries),
        "unique_hash_count": len(hash_to_items),
        "category_counts": dict(sorted(category_counts.items())),
        "duplicate_groups": duplicate_groups,
        "reused_hud_icons": reused_hud_icons,
        "incomplete_upgrade_tiers": incomplete_upgrade_tiers,
        "missing_files": missing_files,
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Multi-project targeting: one forge, many game repos, never cross-write
# ---------------------------------------------------------------------------

PROJECT_MARKER_REL = Path(".openro") / "project.json"
MANIFEST_REL = Path(".openro") / "art-manifest.json"
REVIEWS_REL = Path(".openro") / "art-reviews"


def _common_git_dir(path: Path) -> Path | None:
    try:
        for parent in (path, *path.parents):
            dotgit = parent / '.git'
            if dotgit.is_dir():
                return dotgit.resolve()
            if dotgit.is_file():
                pointer = dotgit.read_text(encoding='utf-8').strip()
                if not pointer.startswith('gitdir: '):
                    return None
                gitdir = (parent / pointer[8:]).resolve()
                common = gitdir / 'commondir'
                return (gitdir / common.read_text(encoding='utf-8').strip()).resolve() if common.is_file() else gitdir
    except (OSError, UnicodeError, ValueError):
        return None
    return None


def game_project_name(project_root: Path | str) -> str | None:
    root = Path(project_root).expanduser().resolve()
    games = ('untitled-anime-card-game-v2', 'anime-card-legends')
    for parent in (root, *root.parents):
        if parent.name in games:
            return parent.name
    common = _common_git_dir(root)
    if common is None:
        return None
    for game in games:
        project = Path.home() / 'Work' / 'projects' / game
        if (project / '.git').exists() and _common_git_dir(project) == common:
            return game
    return None


def validate_game_pinterest(project_root: Path | str, source_url: str, image: str, refs: list[str]) -> None:
    # owner(2026-12-09): "REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED";
    # clarified by owner: every generated visual in these two games.
    root = Path(project_root).expanduser().resolve()
    if game_project_name(root) is None:
        return
    url = urllib.parse.urlsplit(source_url)
    if url.scheme != "https" or url.netloc not in ("pinterest.com", "www.pinterest.com") or not re.fullmatch(r"/pin/\d+/?", url.path):
        raise ValueError("Pinterest reference needs a full https://www.pinterest.com/pin/<id>/ source URL")
    if not image:
        raise ValueError("Pinterest reference needs an actual attached image")
    target = ensure_inside_project(image, root)
    if not target.is_relative_to(root) or not target.is_file():
        raise ValueError("Pinterest image must be a file inside the target game")
    try:
        from PIL import Image
        with Image.open(target) as candidate:
            if candidate.format not in ("PNG", "JPEG", "WEBP"):
                raise ValueError("Pinterest reference must be a PNG, JPEG or WebP image")
            candidate.verify()
    except (OSError, SyntaxError) as error:
        raise ValueError(f"Pinterest reference is not a readable image: {error}") from error
    attached = [ensure_inside_project(ref, root) for ref in refs]
    if target not in attached:
        raise ValueError("Pinterest image must be attached via --ref-image")


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def read_project_marker(project_root: Path | str) -> dict[str, Any] | None:
    marker = Path(project_root) / PROJECT_MARKER_REL
    if not marker.is_file():
        return None
    try:
        payload = json.loads(marker.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise ValueError(f"{marker} is not valid JSON: {err}") from err
    if not isinstance(payload, dict) or not payload.get("name"):
        raise ValueError(f"{marker} must hold a JSON object with a name")
    return payload


def resolve_project_root(raw: Path | str) -> Path:
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"target project root is not a directory: {root}")
    return root


def find_project_root(path: Path) -> Path | None:
    current = path.resolve()
    for parent in (current, *current.parents):
        if (parent / PROJECT_MARKER_REL).is_file():
            return parent
    return None


def ensure_inside_project(out_path: Path | str, project_root: Path | str) -> Path:
    """Resolve an output path and refuse anything outside the target project.

    Relative paths are taken from the project root. A path that lands inside a
    different project (one carrying its own .openro/project.json) is refused, so
    a UACG expansion can never write into the Legends checkout.
    """
    root = resolve_project_root(project_root)
    raw = Path(out_path).expanduser()
    target = raw if raw.is_absolute() else (root / raw)
    target = target.resolve()
    if not target.is_relative_to(root):
        raise ValueError(f"refusing to write {target} outside the target project {root}")
    owner = find_project_root(target.parent)
    if owner is not None and owner != root:
        raise ValueError(
            f"refusing to write {target}: it belongs to another project ({owner}); "
            f"the target project is {root}"
        )
    return target


def record_art_manifest(
    project_root: Path | str,
    art_path: Path | str,
    *,
    kind: str = "",
    prompt: str = "",
    pinterest_url: str = "",
    pinterest_image: str = "",
) -> Path:
    """Log a generated artifact (project-relative path + sha256) in the target project."""
    root = resolve_project_root(project_root)
    art = ensure_inside_project(art_path, root)
    if not art.is_file():
        raise ValueError(f"art file does not exist: {art}")
    manifest_path = root / MANIFEST_REL
    data: dict[str, Any] = {}
    if manifest_path.is_file():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{manifest_path} must hold a JSON object")
    data.setdefault("version", 1)
    artifacts = data.setdefault("artifacts", {})
    artifacts[art.relative_to(root).as_posix()] = {
        "sha256": _sha256_file(art),
        "size": art.stat().st_size,
        "kind": kind,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest() if prompt else None,
        "pinterest_url": pinterest_url or None,
        "pinterest_image": str(ensure_inside_project(pinterest_image, root).relative_to(root)) if pinterest_image else None,
        "pinterest_image_sha256": _sha256_file(ensure_inside_project(pinterest_image, root)) if pinterest_image else None,
        "recorded_at": _utc_now(),
    }
    _write_json_atomic(manifest_path, data)
    return manifest_path


def import_openro_art(project_root: Path | str, art_path: Path | str) -> Path:
    """Import the native Open-Ro image's reference receipt, without inventing a review."""
    # owner(2026-12-09): "REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED".
    root = resolve_project_root(project_root)
    art = ensure_inside_project(art_path, root)
    if not art.is_file():
        raise ValueError('Open-Ro image does not exist')
    meta = json.loads(art.with_suffix('.meta.json').read_text(encoding='utf-8'))
    if not isinstance(meta, dict) or meta.get('status') not in ('generated', 'approved') or meta.get('path') != art.relative_to(root).as_posix() or meta.get('sha256') != _sha256_file(art):
        raise ValueError('Open-Ro receipt does not match this image')
    attached = meta.get('reference_images', [])
    hashes = meta.get('reference_hashes', [])
    if not isinstance(attached, list) or not isinstance(hashes, list):
        raise ValueError('Open-Ro receipt has no attached reference list')
    for item in hashes:
        if not isinstance(item, dict) or not item.get('pinterest_source') or item.get('path') not in attached:
            continue
        ref = ensure_inside_project(item['path'], root)
        validate_game_pinterest(root, item['pinterest_source'], str(ref), [str(ref)])
        if not ref.is_file() or item.get('sha256') != _sha256_file(ref):
            raise ValueError('Open-Ro reference image has changed')
        return record_art_manifest(root, art, kind=meta.get('kind') or '',
                                   pinterest_url=item['pinterest_source'], pinterest_image=str(ref))
    raise ValueError('Open-Ro receipt has no attached Pinterest reference')


def record_derived_art(project_root: Path | str, source_path: Path | str, art_path: Path | str) -> Path:
    """Carry a recorded reference to a locally derived image; this is not a review."""
    # owner(2026-12-09): "REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED".
    root = resolve_project_root(project_root)
    source = ensure_inside_project(source_path, root)
    result = ensure_inside_project(art_path, root)
    if source == result or not source.is_file() or not result.is_file():
        raise ValueError('derived art and its existing source must be distinct files')
    from PIL import Image
    for path in (source, result):
        with Image.open(path) as image:
            image.verify()
    manifest_path = root / MANIFEST_REL
    data = json.loads(manifest_path.read_text(encoding='utf-8'))
    artifacts = data.get('artifacts', {}) if isinstance(data, dict) else {}
    record = artifacts.get(source.relative_to(root).as_posix(), {}) if isinstance(artifacts, dict) else {}
    if not isinstance(record, dict) or record.get('sha256') != _sha256_file(source):
        raise ValueError('source image has no matching generation record')
    if not record.get('pinterest_image') or not record.get('pinterest_url'):
        raise ValueError('source image has no recorded Pinterest reference')
    reference = ensure_inside_project(record.get('pinterest_image') or '', root)
    validate_game_pinterest(root, record.get('pinterest_url') or '', str(reference), [str(reference)])
    if not reference.is_file() or record.get('pinterest_image_sha256') != _sha256_file(reference):
        raise ValueError('source reference is missing or has changed')
    artifacts[result.relative_to(root).as_posix()] = {
        'sha256': _sha256_file(result),
        'size': result.stat().st_size,
        'kind': 'derived',
        'source_image': source.relative_to(root).as_posix(),
        'source_sha256': _sha256_file(source),
        'pinterest_url': record['pinterest_url'],
        'pinterest_image': reference.relative_to(root).as_posix(),
        'pinterest_image_sha256': _sha256_file(reference),
        'recorded_at': _utc_now(),
    }
    _write_json_atomic(manifest_path, data)
    return manifest_path


def record_art_review(
    art_path: Path | str,
    project_root: Path | str,
    *,
    reviewer: str,
    verdict: str = "pass",
    notes: str = "",
    full_size_review: bool = True,
    content_safety: str = "pending",
) -> Path:
    """Record an independent review of one exact file, locked to its sha256."""
    root = resolve_project_root(project_root)
    art = ensure_inside_project(art_path, root)
    if not art.is_file():
        raise ValueError(f"art file does not exist: {art}")
    if not reviewer.strip():
        raise ValueError("a review needs the reviewer's name")
    if verdict not in ("pass", "fail", "override"):
        raise ValueError(f"verdict must be pass, fail or override, got {verdict!r}")
    if content_safety not in ("pass", "fail", "pending"):
        raise ValueError(f"content_safety must be pass, fail or pending, got {content_safety!r}")
    digest = _sha256_file(art)
    record = {
        "sha256": digest,
        "path": art.relative_to(root).as_posix(),
        "verdict": verdict,
        "full_size_review": bool(full_size_review),
        "content_safety": content_safety,
        "reviewer": reviewer,
        "notes": notes,
        "recorded_at": _utc_now(),
    }
    dest = root / REVIEWS_REL / f"{digest}.json"
    _write_json_atomic(dest, record)
    return dest


def check_art_review(art_path: Path | str, project_root: Path | str) -> dict[str, Any]:
    """Approve only a file whose exact sha256 carries a passing full-size review.

    An owner override is a recorded override, never a pass, so it is refused here.
    """
    root = resolve_project_root(project_root)
    art = ensure_inside_project(art_path, root)
    if not art.is_file():
        raise ValueError(f"art file does not exist: {art}")
    digest = _sha256_file(art)
    record_path = root / REVIEWS_REL / f"{digest}.json"
    if not record_path.is_file():
        raise ValueError(
            f"no recorded review for this exact file (sha256 {digest}); "
            "look at it at full size, then record the verdict"
        )
    record = json.loads(record_path.read_text(encoding="utf-8"))
    if record.get("verdict") != "pass":
        raise ValueError(f"the recorded verdict is {record.get('verdict')!r}, not a pass")
    if record.get("full_size_review") is not True:
        raise ValueError("the review was not recorded as a full-size review")
    if record.get("content_safety") != "pass":
        raise ValueError(f"content-safety is {record.get('content_safety')!r}, not pass")
    return record


def _run_review_mode(args: argparse.Namespace) -> int:
    if not args.project_root:
        raise ValueError(f"--{args.mode} needs --project-root (the target game project)")
    if args.mode == "record-review":
        dest = record_art_review(
            args.out,
            args.project_root,
            reviewer=args.reviewer,
            verdict=args.verdict,
            notes=args.notes,
            full_size_review=not args.no_full_size_review,
            content_safety=args.content_safety,
        )
        message = f"recorded review: {dest}"
        payload = {"ok": True, "record": str(dest)}
    else:
        record = check_art_review(args.out, args.project_root)
        message = f"review OK: {record['reviewer']} passed {record['path']} ({record['sha256'][:12]})"
        payload = {"ok": True, "review": record}
    print(json.dumps(payload, indent=2) if args.json else message)
    return 0


def _run_generate(args: argparse.Namespace) -> int:
    if not args.kind:
        raise ValueError("--kind is required to generate")
    if not args.subject:
        raise ValueError("--subject is required to generate")
    if args.project_root:
        validate_game_pinterest(args.project_root, args.pinterest_url, args.pinterest_image, args.ref_images)
        game_name = game_project_name(args.project_root)
        if game_name in ("untitled-anime-card-game-v2", "anime-card-legends"):
            args.ref_images = [str(ensure_inside_project(ref, args.project_root)) for ref in args.ref_images]
            args.pinterest_image = str(ensure_inside_project(args.pinterest_image, args.project_root))
        if game_name == "untitled-anime-card-game-v2" and args.kind == "card" and len(args.ref_images) != 1:
            raise ValueError("Untitled Anime Card Game character cards use exactly one Pinterest character reference")
    validate_inputs(
        args.kind,
        args.subject,
        args.ref_images,
        allow_missing_refs=args.dry_run,
        camera_angle=args.camera_angle,
    )
    prompt = build_prompt(args.kind, args.subject, args.camera_angle, sheet_idx=args.sheet_index)
    validate_generated_prompt(args.kind, prompt)
    if args.project_root:
        out_path = ensure_inside_project(args.out, args.project_root)
    elif args.dry_run:
        out_path = Path(args.out)
    else:
        raise ValueError(
            "real generation requires --project-root: the output must stay inside the target game project"
        )
    cmd = build_imagegen_cmd(
        prompt, args.ref_images, str(out_path), character_art=not args.no_character_art
    )

    if args.dry_run:
        payload = {
            "ok": True,
            "kind": args.kind,
            "prompt": prompt,
            "imagegen": cmd[0],
            "cmd": cmd,
            "out": str(out_path),
            "keep_tab": False,
        }
        print(json.dumps(payload, indent=2))
        return 0

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=IMAGEGEN_TIMEOUT_SECS)
    except subprocess.TimeoutExpired:
        sys.stderr.write(f"imagegen timed out after {IMAGEGEN_TIMEOUT_SECS}s\n")
        return 124
    tab_audit = check_cdp_no_leaked_chatgpt()
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        return proc.returncode
    manifest = None
    if args.project_root and out_path.is_file():
        manifest = record_art_manifest(args.project_root, out_path, kind=args.kind, prompt=prompt,
                                       pinterest_url=args.pinterest_url, pinterest_image=args.pinterest_image)
    if args.json:
        print(json.dumps({
            "ok": True,
            "out": str(out_path),
            "manifest": str(manifest) if manifest else None,
            "tab_audit": tab_audit,
        }))
    else:
        print(proc.stdout)
        if manifest:
            print(f"manifest: {manifest}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=["generate", "record-review", "check-review", "record-derived", "import-openro"],
        default="generate",
        help="generate art, record an independent review, or check a recorded review",
    )
    parser.add_argument(
        "--project-root",
        help="the target game project; outputs and review records may not leave it",
    )
    parser.add_argument(
        "--kind",
        choices=[
            "card",
            "store-poster",
            "card-border",
            "icon-sheet",
            "style-locked-icon-sheet",
            "chained-12f-cinematic",
            "chained-12f-stand",
        ],
    )
    parser.add_argument("--ref-image", action="append", default=[], dest="ref_images")
    parser.add_argument("--pinterest-url", default="", help="source pin URL for the attached reference")
    parser.add_argument("--pinterest-image", default="", help="the Pinterest image already passed via --ref-image")
    parser.add_argument("--source-art", default="", help="record-derived: existing source image with recorded reference")
    parser.add_argument(
        "--camera-angle",
        default=DEFAULT_CAMERA_ANGLE,
        help="Distinct framing per card/poster; the default is rejected for card and poster kinds",
    )
    parser.add_argument("--subject")
    parser.add_argument("--sheet-index", type=int, default=1, choices=[1, 2, 3])
    parser.add_argument("--out", required=True, help="output image (generate) or the art file (review modes)")
    parser.add_argument("--no-character-art", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--reviewer", default="", help="review modes: who looked at the file")
    parser.add_argument("--verdict", choices=["pass", "fail", "override"], default="pass")
    parser.add_argument("--notes", default="", help="review modes: what was checked and seen")
    parser.add_argument(
        "--content-safety",
        choices=["pass", "fail", "pending"],
        default="pending",
        help="review modes: the content-safety result for this exact file",
    )
    parser.add_argument(
        "--no-full-size-review",
        action="store_true",
        help="review modes: record that the file was not looked at at full size (never approvable)",
    )
    args = parser.parse_args()

    try:
        if args.mode == 'import-openro':
            if not args.project_root:
                raise ValueError('--mode import-openro needs --project-root')
            path = import_openro_art(args.project_root, args.out)
            print(json.dumps({'ok': True, 'manifest': str(path)}) if args.json else f'Open-Ro art recorded: {path}')
            return 0
        if args.mode == 'record-derived':
            if not args.project_root or not args.source_art:
                raise ValueError('--mode record-derived needs --project-root and --source-art')
            path = record_derived_art(args.project_root, args.source_art, args.out)
            print(json.dumps({'ok': True, 'manifest': str(path)}) if args.json else f'derived art recorded: {path}')
            return 0
        if args.mode in ("record-review", "check-review"):
            return _run_review_mode(args)
        return _run_generate(args)
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as err:
        payload = {"ok": False, "error": str(err)}
        print(json.dumps(payload, indent=2) if args.json else f"ERROR: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
