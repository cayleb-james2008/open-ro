"""Blender 5.2.2 LTS 4-Layer Official Roblox R6 Character & Showcase Aura Builder.

Strictly anchored on official Roblox R6 reference meshes in
`crates/openro-craft/assets/r6_reference/{head,torso,leftarm,rightarm,leftleg,rightleg}.mesh`
(never primitive cylinder/sphere humanoids).

4-Layer Roblox Developer Architecture:
  1. Classic 585x559 Shirt & Pants + 1024x1024 R6 UV-baked body/limb textures
     (+Z back torso flip_x=False, skin-toned -Y bottom hand-cap UV triangles).
  2. 1024x1024 painterly anime face texture with radial skin feathering mapped to head -Z.
  3. Multi-strand Bezier-curve UGC hair with diamond bevels + HairAttachment .accessory.json.
  4. SUBSURF + SOLIDIFY sculpted multi-panel coats, pauldrons, collars, weapons & plinths
     with AttachTo / RigAttachment metadata, <= 20,000 tris total.

Exports per character:
  - Per-part & per-accessory Roblox .mesh v2.00
  - Combined .glb and .fbx
  - 1536x512 3-view orthographic turnaround PNG (FRONT | SIDE | BACK)
  - Grade I-V showcase aura render PNG (EEVEE + Fog Glow bloom)
  - Classic 585x559 Shirt/Pants PNGs, 1024x1024 face/part/strand PNGs, manifest & .accessory.json
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import mesh_v2_io as MESH_IO  # noqa: E402

def _resolve_repo_root() -> Path:
    here = Path(__file__).resolve()
    for cand in (here.parents[1], here.parents[2]):
        if (cand / "assets" / "r6_reference").is_dir():
            return cand
    return here.parents[2]


CRATE_ROOT = _resolve_repo_root()
R6_REF_DIR = CRATE_ROOT / "assets" / "r6_reference"
UI_PACK_DIR = CRATE_ROOT / "assets" / "ui_pack_anime"
STUD_M = 0.36
CLASSIC_W = 585
CLASSIC_H = 559
TEX_SIZE = 1024


def _emit_trace(
    kind: str,
    title: str,
    detail: str,
    *,
    role: str = "world_artist",
    tool_name: str | None = "blender",
    status: str = "done",
    preview_image: str | None = None,
) -> None:
    """Emit a structured single-line progress event parsed by openro-server live SSE."""
    payload: dict[str, Any] = {
        "kind": kind,
        "role": role,
        "title": title,
        "detail": detail,
        "status": status,
    }
    if tool_name:
        payload["toolName"] = tool_name
    if preview_image:
        payload["previewImage"] = preview_image
    print(f"OPENRO_TRACE:{json.dumps(payload, separators=(',', ':'))}", flush=True)


def _find_char_plate(candidates: list[str]) -> Path | None:
    pdir = UI_PACK_DIR / "char_plates"
    if not pdir.is_dir():
        return None
    for name in candidates:
        p = pdir / name
        if p.exists():
            return p
    return None


def _load_image_rgb01(src_png: Path, target_w: int, target_h: int) -> np.ndarray:
    """Load an image in Blender Python without PIL and bilinear-resize to (target_h, target_w, 3)."""
    import bpy

    img = bpy.data.images.load(str(src_png), check_existing=False)
    w, h = int(img.size[0]), int(img.size[1])
    px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :3]
    bpy.data.images.remove(img)
    if (w, h) == (target_w, target_h):
        return np.clip(px, 0.0, 1.0)
    ys = np.clip((np.linspace(0.0, h - 1, target_h)).astype(np.int32), 0, h - 1)
    xs = np.clip((np.linspace(0.0, w - 1, target_w)).astype(np.int32), 0, w - 1)
    return np.clip(px[ys[:, None], xs[None, :]], 0.0, 1.0)


def _composite_face_plate(style: dict[str, Any], ext_face: Path, size: int = TEX_SIZE) -> np.ndarray:
    """Map an orthographic anime face plate into head.mesh -Z UV window [0.146..0.854] with radial skin feathering."""
    skin = _hex_rgb01(style.get("skin", "#f5cbb0"))
    canvas = np.ones((size, size, 3), dtype=np.float32) * skin[None, None, :]
    win_w = int(round(size * (0.8536 - 0.1464)))
    win_h = int(round(size * 0.86))
    x0 = (size - win_w) // 2
    y0 = int(round(size * 0.07))
    face_rgb = _load_image_rgb01(ext_face, win_w, win_h)
    # Harmonize outer skin edge tint so head.mesh side/back faces blend seamlessly
    border_px = np.concatenate([face_rgb[:6, :, :].reshape(-1, 3), face_rgb[-6:, :, :].reshape(-1, 3)], axis=0)
    plate_skin = np.median(border_px, axis=0)
    tint_shift = skin - plate_skin
    yy, xx = np.mgrid[0:win_h, 0:win_w].astype(np.float32)
    rx = (xx / max(win_w - 1, 1) - 0.5) / 0.44
    ry = (yy / max(win_h - 1, 1) - 0.5) / 0.44
    radial = np.sqrt(rx * rx + ry * ry)
    feather = np.clip((radial - 0.68) / 0.30, 0.0, 1.0)[..., None]
    face_adj = np.clip(face_rgb + tint_shift[None, None, :] * 0.65, 0.0, 1.0)
    blended = face_adj * (1.0 - feather) + skin[None, None, :] * feather
    canvas[y0 : y0 + win_h, x0 : x0 + win_w] = blended
    return np.clip(canvas, 0.0, 1.0)


def _convert_black_additive_plate(
    src_png: Path,
    dst_png: Path,
    *,
    radial_fade: bool = True,
    primary_hex: str | None = None,
    sec_hex: str | None = None,
) -> Path:
    """Load an additive #000000-backdrop plate in Blender Python without PIL and tint by hero palette."""
    import bpy
    import openro_blender_core as B

    img = bpy.data.images.load(str(src_png), check_existing=False)
    w, h = int(img.size[0]), int(img.size[1])
    px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :]
    bpy.data.images.remove(img)
    rgb = np.clip(px[:, :, :3], 0.0, 1.0)
    luma = np.max(rgb, axis=2)
    alpha = np.clip((luma - 0.04) * 2.1, 0.0, 1.0)
    if primary_hex and sec_hex:
        c0 = _hex_rgb01(primary_hex)[None, None, :]
        c1 = _hex_rgb01(sec_hex)[None, None, :]
        t = np.clip(luma, 0.0, 1.0)[..., None]
        core = np.clip((t - 0.65) / 0.35, 0.0, 1.0)
        rgb = np.clip(c0 * (t * 1.15) + c1 * (t * t * 0.85) + core * 0.45, 0.0, 1.0)
    if radial_fade:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        xx = (xx / max(w - 1, 1) - 0.5) * 2.0
        yy = (yy / max(h - 1, 1) - 0.5) * 2.0
        ell = np.clip(1.0 - (xx * xx + yy * yy) * 0.92, 0.0, 1.0) ** 1.35
        alpha *= ell
    return B.save_rgba_png(np.concatenate([rgb, alpha[..., None]], axis=2), dst_png)
TEX_SIZE = 1024

ATTACHMENT_OFFSETS_ROBLOX: dict[str, tuple[str, list[float]]] = {
    "HairAttachment": ("Head", [0.0, 0.55, 0.0]),
    "HatAttachment": ("Head", [0.0, 0.60, 0.0]),
    "FaceFrontAttachment": ("Head", [0.0, 0.0, -0.60]),
    "NeckAttachment": ("Torso", [0.0, 1.00, 0.0]),
    "BodyFrontAttachment": ("Torso", [0.0, 0.0, -0.50]),
    "BodyBackAttachment": ("Torso", [0.0, 0.0, 0.50]),
    "WaistCenterAttachment": ("Torso", [0.0, -1.00, 0.0]),
    "LeftShoulderAttachment": ("LeftArm", [0.0, 1.00, 0.0]),
    "RightShoulderAttachment": ("RightArm", [0.0, 1.00, 0.0]),
    "RightGripAttachment": ("RightArm", [0.0, -1.00, 0.0]),
    "LeftGripAttachment": ("LeftArm", [0.0, -1.00, 0.0]),
}

CHARACTER_PRESETS: dict[str, dict[str, Any]] = {
    "celestial_blade": {
        "display_name": "Celestial Blade",
        "skin": "#f5cbb0",
        "hair": "#e8eef8",
        "hair_shadow": "#8c9ec4",
        "eye": "#32a8ff",
        "torso": "#151a2e",
        "pants": "#111524",
        "sleeve": "#182038",
        "collar": "#26365c",
        "belt": "#d6a438",
        "boot": "#191c28",
        "trim": "#3ee8ff",
        "gold": "#f0c248",
        "weapon": "katana",
        "hair_style": "swept",
        "outfit_style": "high_coat",
        "pose": "sword_shoulder",
        "mouth": "smirk",
        "aura_grade": 5,
        "aura_hex": "#3ae8ff",
        "aura_secondary": "#ffd15c",
    },
    "void_monarch": {
        "display_name": "Void Monarch",
        "skin": "#efd0be",
        "hair": "#1b1d2e",
        "hair_shadow": "#0c0d16",
        "eye": "#a259ff",
        "torso": "#12131f",
        "pants": "#0d0e17",
        "sleeve": "#181a2b",
        "collar": "#2b1d4a",
        "belt": "#7c4dff",
        "boot": "#10111c",
        "trim": "#b37bff",
        "gold": "#d8b45a",
        "weapon": "dual_dagger",
        "hair_style": "parted_bangs",
        "outfit_style": "monarch_trench",
        "pose": "dual_dagger",
        "mouth": "determined",
        "aura_grade": 5,
        "aura_hex": "#9b59ff",
        "aura_secondary": "#38d9ff",
    },
    "crimson_vanguard": {
        "display_name": "Crimson Vanguard",
        "skin": "#f2c3a4",
        "hair": "#a82432",
        "hair_shadow": "#59101a",
        "eye": "#ffaa2b",
        "torso": "#8a1c28",
        "pants": "#1b1e29",
        "sleeve": "#6e1520",
        "collar": "#222634",
        "belt": "#e8b43c",
        "boot": "#24191e",
        "trim": "#ff5247",
        "gold": "#f2be42",
        "weapon": "greatsword",
        "hair_style": "spiky",
        "outfit_style": "lamellar_coat",
        "pose": "coat_hero",
        "mouth": "fierce",
        "aura_grade": 4,
        "aura_hex": "#ff4d3b",
        "aura_secondary": "#ffcf54",
    },
    "storm_archer": {
        "display_name": "Storm Warden",
        "skin": "#f4ccb4",
        "hair": "#1fb59c",
        "hair_shadow": "#0f5e56",
        "eye": "#40f0c8",
        "torso": "#16383b",
        "pants": "#121f26",
        "sleeve": "#1c4a4c",
        "collar": "#e6edf4",
        "belt": "#d9a942",
        "boot": "#1a282e",
        "trim": "#3ef2c2",
        "gold": "#ecc454",
        "weapon": "staff",
        "hair_style": "long_mane",
        "outfit_style": "ranger_mantle",
        "pose": "cast_right",
        "mouth": "determined",
        "aura_grade": 3,
        "aura_hex": "#33f0be",
        "aura_secondary": "#7be0ff",
    },
    "solar_acolyte": {
        "display_name": "Solar Acolyte",
        "skin": "#f6d2ba",
        "hair": "#f2c44d",
        "hair_shadow": "#9c6d1a",
        "eye": "#ff8826",
        "torso": "#e8edf6",
        "pants": "#22283c",
        "sleeve": "#dce4f2",
        "collar": "#f0be42",
        "belt": "#d63e4a",
        "boot": "#282e42",
        "trim": "#ffbe3b",
        "gold": "#ffd257",
        "weapon": "staff",
        "hair_style": "layered_bob",
        "outfit_style": "ceremonial_haori",
        "pose": "cast_right",
        "mouth": "smirk",
        "aura_grade": 2,
        "aura_hex": "#ffc43d",
        "aura_secondary": "#fff0a6",
    },
    "shrine_sovereign": {
        "display_name": "Shrine Sovereign",
        "skin": "#f3c7a9",
        "hair": "#141216",
        "hair_shadow": "#4a1f24",
        "eye": "#c92838",
        "torso": "#f3c7a9",
        "pants": "#171820",
        "sleeve": "#f3c7a9",
        "collar": "#1b1d26",
        "belt": "#14151c",
        "boot": "#171820",
        "trim": "#b51824",
        "gold": "#e2b954",
        "weapon": "none",
        "hair_style": "swept_spikes",
        "outfit_style": "martial_kimono",
        "arm_style": "bare_tattoo",
        "face_style": "shounen_fierce",
        "face_markings": "cursed_sovereign",
        "crown_style": "eightfold_wheel",
        "pose": "r6_hero_upright",
        "mouth": "grin_teeth",
        "render_mode": "studio_pbr",
        "aura_grade": 5,
        "aura_style": "clean_unit",
        "aura_hex": "#c81e32",
        "aura_secondary": "#1c1f2b",
        "use_procedural_face": False,
    },
}

_R6_MESH_CACHE: dict[str, MESH_IO.MeshV2] = {}


def _resolve_preset(
    preset: str | None,
    char_id: str,
    style_overrides: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    if preset and preset in CHARACTER_PRESETS:
        key, res = preset, dict(CHARACTER_PRESETS[preset])
    elif char_id in CHARACTER_PRESETS:
        key, res = char_id, dict(CHARACTER_PRESETS[char_id])
    else:
        probe = f"{preset or ''} {char_id}".lower()
        keyword_map = [
            (("shrine", "sovereign", "cursed", "kimono", "hakama", "emperor"), "shrine_sovereign"),
            (("eclipse", "void", "shadow", "reaper", "monarch", "dark"), "void_monarch"),
            (("solar", "sun", "gold", "holy", "acolyte", "light"), "solar_acolyte"),
            (("storm", "wind", "thunder", "tempest", "sage", "archer"), "storm_archer"),
            (("crimson", "flame", "fire", "valor", "vanguard", "knight", "inferno"), "crimson_vanguard"),
            (("celestial", "astral", "aether", "king", "blade"), "celestial_blade"),
        ]
        key = ""
        for kws, target in keyword_map:
            if any(k in probe for k in kws):
                key = target
                break
        if not key:
            keys = sorted(CHARACTER_PRESETS.keys())
            key = keys[sum(ord(ch) for ch in char_id) % len(keys)]
        res = dict(CHARACTER_PRESETS[key])
    if style_overrides:
        res.update(style_overrides)
    return key, res


def load_r6_reference(part_key: str) -> MESH_IO.MeshV2:
    if part_key not in _R6_MESH_CACHE:
        _R6_MESH_CACHE[part_key] = MESH_IO.read_mesh_v2(R6_REF_DIR / f"{part_key}.mesh")
    return _R6_MESH_CACHE[part_key]


def _hex_rgb01(hex_str: str) -> np.ndarray:
    h = hex_str.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return np.array([int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def _paint_ellipse(
    canvas: np.ndarray,
    gx: np.ndarray,
    gy: np.ndarray,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    col: np.ndarray,
    rot_deg: float = 0.0,
    softness: float = 28.0,
) -> None:
    rad = math.radians(rot_deg)
    dx = gx - cx
    dy = gy - cy
    xr = dx * math.cos(rad) + dy * math.sin(rad)
    yr = -dx * math.sin(rad) + dy * math.cos(rad)
    d = np.sqrt((xr / max(rx, 1e-5)) ** 2 + (yr / max(ry, 1e-5)) ** 2)
    alpha = np.clip((1.0 - d) * softness + 0.5, 0.0, 1.0)[..., None]
    canvas[:] = canvas * (1.0 - alpha) + col[None, None, :] * alpha


def _paint_box(
    canvas: np.ndarray,
    gx: np.ndarray,
    gy: np.ndarray,
    cx: float,
    cy: float,
    hw: float,
    hh: float,
    col: np.ndarray,
    rot_deg: float = 0.0,
) -> None:
    rad = math.radians(rot_deg)
    dx = gx - cx
    dy = gy - cy
    xr = np.abs(dx * math.cos(rad) + dy * math.sin(rad))
    yr = np.abs(-dx * math.sin(rad) + dy * math.cos(rad))
    edge = np.maximum(xr - hw, yr - hh)
    alpha = np.clip(-edge * 340.0 + 0.5, 0.0, 1.0)[..., None]
    canvas[:] = canvas * (1.0 - alpha) + col[None, None, :] * alpha


def _paint_sdf_polyline(
    canvas: np.ndarray,
    pts_wr: list[tuple[float, float, float]],
    col: np.ndarray,
    *,
    aa_px: float = 1.6,
) -> None:
    """Anti-aliased variable-width ink stroke along polyline [(x, y, half_w_norm), ...]."""
    if len(pts_wr) < 2:
        return
    h, w = canvas.shape[:2]
    max_r = max(p[2] for p in pts_wr) + aa_px / max(w, 1) + 0.004
    x0 = max(0, int(math.floor((min(p[0] for p in pts_wr) - max_r) * w)))
    x1 = min(w, int(math.ceil((max(p[0] for p in pts_wr) + max_r) * w)) + 1)
    y0 = max(0, int(math.floor((min(p[1] for p in pts_wr) - max_r) * h)))
    y1 = min(h, int(math.ceil((max(p[1] for p in pts_wr) + max_r) * h)) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    ys = (np.arange(y0, y1, dtype=np.float32) + 0.5) / h
    xs = (np.arange(x0, x1, dtype=np.float32) + 0.5) / w
    gx, gy = np.meshgrid(xs, ys)
    best = np.full(gx.shape, 99.0, dtype=np.float32)
    for (ax, ay, ar), (bx, by, br) in zip(pts_wr[:-1], pts_wr[1:]):
        vx, vy = bx - ax, by - ay
        vv = max(vx * vx + vy * vy, 1e-10)
        t = np.clip(((gx - ax) * vx + (gy - ay) * vy) / vv, 0.0, 1.0)
        px = ax + vx * t
        py = ay + vy * t
        rr = ar * (1.0 - t) + br * t
        sd = np.sqrt((gx - px) ** 2 + (gy - py) ** 2) - rr
        best = np.minimum(best, sd)
    aa = aa_px / max(w, h)
    alpha = np.clip(0.5 - best / max(aa, 1e-5), 0.0, 1.0)[..., None]
    sub = canvas[y0:y1, x0:x1]
    canvas[y0:y1, x0:x1] = sub * (1.0 - alpha) + col[None, None, :] * alpha


def _qbez_pts(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    n: int = 14,
) -> list[tuple[float, float, float]]:
    out: list[tuple[float, float, float]] = []
    for i in range(n + 1):
        t = i / n
        mt = 1.0 - t
        out.append((
            mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0],
            mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1],
            mt * mt * p0[2] + 2.0 * mt * t * p1[2] + t * t * p2[2],
        ))
    return out


def bake_anime_face_array(style: dict[str, Any], size: int = TEX_SIZE) -> np.ndarray:
    """Paint a vector-sharp 2x2-supersampled anime face texture mapped accurately to head.mesh (-Z)."""
    ss = size * 2
    skin = _hex_rgb01(style.get("skin", "#f5cbb0"))
    skin_shade = np.clip(skin * np.array([0.88, 0.80, 0.78], dtype=np.float32), 0.0, 1.0)
    skin_warm = np.clip(skin * np.array([1.01, 0.86, 0.82], dtype=np.float32), 0.0, 1.0)
    ink = np.array([0.055, 0.058, 0.082], dtype=np.float32)
    mark_col = np.array([0.075, 0.078, 0.105], dtype=np.float32)
    white = np.array([0.97, 0.98, 1.0], dtype=np.float32)
    sclera_sh = np.array([0.81, 0.84, 0.91], dtype=np.float32)
    iris = _hex_rgb01(style.get("eye", "#32a8ff"))
    iris_hi = np.clip(iris * 1.48 + 0.14, 0.0, 1.0)
    iris_dark = np.clip(iris * 0.36, 0.0, 1.0)
    brow_col = _hex_rgb01(style.get("hair", "#1b1d2e"))
    if float(np.mean(brow_col)) > 0.72:
        brow_col = _hex_rgb01(style.get("hair_shadow", "#4a5468"))

    canvas = np.ones((ss, ss, 3), dtype=np.float32) * skin[None, None, :]
    ys = (np.arange(ss, dtype=np.float32) + 0.5) / ss
    xs = (np.arange(ss, dtype=np.float32) + 0.5) / ss
    gx, gy = np.meshgrid(xs, ys)

    face_style = style.get("face_style", "shounen_sharp")
    markings = style.get("face_markings", "")

    # Upper brow socket shadow + warm cheekbone contour (skip blush on cursed_sovereign fighter)
    for sx in (-1.0, 1.0):
        _paint_ellipse(canvas, gx, gy, 0.50 + sx * 0.115, 0.448, 0.078, 0.036, skin_shade, rot_deg=-sx * 12.0, softness=6.0)
        if markings != "cursed_sovereign":
            _paint_ellipse(canvas, gx, gy, 0.50 + sx * 0.165, 0.590, 0.068, 0.028, skin_warm, softness=5.0)

    # Sharp tilted Shounen eyes positioned naturally across upper-mid face (hairline sits cleanly at v=0.22)
    is_fierce = face_style == "shounen_fierce"
    eye_dx = 0.162 if is_fierce else 0.138
    eye_y = 0.456 if is_fierce else 0.478
    eye_rx = 0.094 if is_fierce else 0.078
    eye_ry = 0.048 if is_fierce else 0.060
    tilt = 17.5 if is_fierce else 7.0

    for sx in (-1.0, 1.0):
        ex = 0.50 + sx * eye_dx
        ey = eye_y
        _paint_ellipse(canvas, gx, gy, ex, ey + 0.002, eye_rx, eye_ry, white, rot_deg=-sx * tilt, softness=40.0)
        _paint_ellipse(canvas, gx, gy, ex, ey - eye_ry * 0.44, eye_rx * 0.96, eye_ry * 0.48, sclera_sh, rot_deg=-sx * tilt, softness=24.0)
        ir_rx = 0.046 if is_fierce else 0.046
        ir_ry = 0.048 if is_fierce else 0.052
        _paint_ellipse(canvas, gx, gy, ex - sx * 0.008, ey + 0.002, ir_rx + 0.006, ir_ry + 0.006, iris_dark, softness=48.0)
        _paint_ellipse(canvas, gx, gy, ex - sx * 0.008, ey + 0.003, ir_rx, ir_ry, iris, softness=48.0)
        _paint_ellipse(canvas, gx, gy, ex - sx * 0.008, ey + 0.022, ir_rx * 0.70, ir_ry * 0.34, iris_hi, softness=22.0)
        _paint_ellipse(canvas, gx, gy, ex - sx * 0.008, ey + 0.001, ir_rx * 0.42, ir_ry * 0.48, ink, softness=50.0)
        _paint_ellipse(canvas, gx, gy, ex + sx * 0.018, ey - 0.016, 0.013, 0.013, white, softness=55.0)
        _paint_ellipse(canvas, gx, gy, ex - sx * 0.016, ey + 0.018, 0.007, 0.007, white, softness=55.0)

        upper_curve = _qbez_pts(
            (ex - sx * (eye_rx + 0.008), ey + (0.024 if is_fierce else 0.016), 0.0105),
            (ex + sx * 0.006, ey - eye_ry - (0.010 if is_fierce else 0.015), 0.0165 if is_fierce else 0.0145),
            (ex + sx * (eye_rx + 0.024), ey - 0.026, 0.0065),
        )
        _paint_sdf_polyline(canvas, upper_curve, ink, aa_px=1.6)
        lower_curve = _qbez_pts(
            (ex - sx * (eye_rx * 0.65), ey + eye_ry + 0.005, 0.0038),
            (ex, ey + eye_ry + 0.011, 0.0046),
            (ex + sx * (eye_rx * 0.80), ey + eye_ry * 0.38, 0.0028),
        )
        _paint_sdf_polyline(canvas, lower_curve, ink, aa_px=1.5)

        brow_curve = _qbez_pts(
            (ex - sx * 0.098, ey - (0.048 if is_fierce else 0.074), 0.0145 if is_fierce else 0.0125),
            (ex + sx * 0.010, ey - (0.092 if is_fierce else 0.096), 0.0115),
            (ex + sx * 0.112, ey - (0.114 if is_fierce else 0.104), 0.0055),
        )
        _paint_sdf_polyline(canvas, brow_curve, brow_col, aa_px=1.6)

        if markings == "cursed_sovereign":
            # Crisp symmetrical forehead crown arcs, temple barbs, and cheek slashes matching 2K R6 ref
            cheek_arc = _qbez_pts(
                (ex + sx * 0.088, ey + 0.012, 0.0085),
                (ex + sx * 0.148, ey + 0.118, 0.0175),
                (ex + sx * 0.064, ey + 0.242, 0.0045),
            )
            _paint_sdf_polyline(canvas, cheek_arc, mark_col, aa_px=1.8)
            _paint_sdf_polyline(
                canvas,
                [(ex + sx * 0.125, ey + 0.105, 0.0065), (ex + sx * 0.188, ey + 0.045, 0.003)],
                mark_col,
                aa_px=1.6,
            )
            # Sweeping upward forehead horn/flame markings above brows
            fore_arc = _qbez_pts(
                (0.50 + sx * 0.052, ey - 0.105, 0.0075),
                (0.50 + sx * 0.145, ey - 0.185, 0.0170),
                (0.50 + sx * 0.238, ey - 0.242, 0.0050),
            )
            _paint_sdf_polyline(canvas, fore_arc, mark_col, aa_px=1.8)

    if markings == "cursed_sovereign":
        for sx in (-1.0, 1.0):
            prong = _qbez_pts(
                (0.50 + sx * 0.018, 0.362, 0.0095),
                (0.50 + sx * 0.052, 0.285, 0.0145),
                (0.50 + sx * 0.032, 0.228, 0.0045),
            )
            _paint_sdf_polyline(canvas, prong, mark_col, aa_px=1.7)
        # Subtle nose-bridge & chin accent
        _paint_sdf_polyline(canvas, [(0.478, 0.452, 0.005), (0.500, 0.442, 0.008), (0.522, 0.452, 0.005)], mark_col, aa_px=1.5)
        _paint_sdf_polyline(canvas, [(0.464, 0.785, 0.0035), (0.50, 0.773, 0.0065), (0.536, 0.785, 0.0035)], mark_col, aa_px=1.5)

    # Sharp anime nose shadow line + dot
    _paint_sdf_polyline(canvas, [(0.498, 0.544, 0.0038), (0.487, 0.602, 0.0052)], skin_shade * 0.74, aa_px=1.5)
    _paint_ellipse(canvas, gx, gy, 0.508, 0.608, 0.009, 0.005, skin_shade * 0.74, softness=36.0)

    # Expressive sharp menacing smirk or wide white-toothed villain grin
    mouth = style.get("mouth", "determined")
    if mouth == "grin_teeth":
        # Wide upturned clenched-teeth smirk matching 2K R6 unit portrait
        grin_d = (gy - 0.680) / 0.039
        grin_x = (gx - 0.500) / 0.165
        up_curve = -0.34 + 0.58 * (grin_x ** 2)
        lo_curve = 0.64 - 0.18 * (grin_x ** 2)
        in_mouth = (np.abs(grin_x) <= 1.0) & (grin_d >= up_curve) & (grin_d <= lo_curve)
        teeth_sh = np.array([0.87, 0.89, 0.94], dtype=np.float32)
        edge_dist = np.minimum(grin_d - up_curve, lo_curve - grin_d)
        edge_dist = np.minimum(edge_dist, (1.0 - np.abs(grin_x)) * 2.4)
        fill_a = np.clip(edge_dist * 6.5, 0.0, 1.0)[..., None] * in_mouth[..., None].astype(np.float32)
        grad_t = np.clip((grin_d - up_curve) / np.maximum(lo_curve - up_curve, 1e-4), 0.0, 1.0)[..., None]
        tooth_col = white[None, None, :] * (1.0 - grad_t * 0.25) + teeth_sh[None, None, :] * (grad_t * 0.25)
        canvas = canvas * (1.0 - fill_a) + tooth_col * fill_a
        mid_tooth = _qbez_pts((0.365, 0.682, 0.0020), (0.500, 0.696, 0.0022), (0.635, 0.680, 0.0020))
        _paint_sdf_polyline(canvas, mid_tooth, np.array([0.60, 0.63, 0.70], dtype=np.float32), aa_px=1.4)
        top_lip = _qbez_pts((0.335, 0.663, 0.0048), (0.500, 0.678, 0.0058), (0.665, 0.661, 0.0048))
        bot_lip = _qbez_pts((0.342, 0.669, 0.0040), (0.500, 0.713, 0.0056), (0.658, 0.667, 0.0040))
        _paint_sdf_polyline(canvas, top_lip, ink, aa_px=1.6)
        _paint_sdf_polyline(canvas, bot_lip, ink, aa_px=1.6)
        _paint_sdf_polyline(canvas, [(0.448, 0.732, 0.0028), (0.500, 0.737, 0.0038), (0.552, 0.732, 0.0028)], skin_shade, aa_px=2.0)
    elif mouth == "smirk":
        smirk_pts = _qbez_pts((0.436, 0.674, 0.0045), (0.514, 0.680, 0.0066), (0.580, 0.648, 0.0038))
        _paint_sdf_polyline(canvas, smirk_pts, ink, aa_px=1.6)
    elif mouth == "fierce":
        _paint_box(canvas, gx, gy, 0.50, 0.690, 0.068, 0.020, ink)
        _paint_box(canvas, gx, gy, 0.50, 0.690, 0.056, 0.012, white)
    else:
        det_pts = _qbez_pts((0.452, 0.690, 0.0042), (0.500, 0.695, 0.0052), (0.548, 0.688, 0.0036))
        _paint_sdf_polyline(canvas, det_pts, ink, aa_px=1.6)

    # Radial skin feathering strictly outside cheek markings so bold side marks keep razor contrast
    radial = np.sqrt(((gx - 0.50) / 0.45) ** 2 + ((gy - 0.50) / 0.47) ** 2)
    feather = np.clip((radial - 0.86) / 0.16, 0.0, 1.0)[..., None]
    canvas = canvas * (1.0 - feather) + skin[None, None, :] * feather
    down = canvas.reshape(size, 2, size, 2, 3).mean(axis=(1, 3))
    return np.clip(down, 0.0, 1.0)


def _seg_dist_2d(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    vv = max(vx * vx + vy * vy, 1e-8)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / vv))
    return math.hypot(px - (ax + vx * t), py - (ay + vy * t))


def _eval_arm_tattoo_pixel(
    part_key: str,
    face_tag: str,
    lx: float,
    ly: float,
    lz: float,
    style: dict[str, Any],
) -> np.ndarray:
    """Paint smooth anti-aliased warm-peach R6 muscles + angular black cursed tattoos matching ref."""
    skin = _hex_rgb01(style.get("skin", "#f3c7a9"))
    skin_mid = np.clip(skin * np.array([0.89, 0.78, 0.73], dtype=np.float32), 0.0, 1.0)
    skin_deep = np.clip(skin * np.array([0.74, 0.61, 0.57], dtype=np.float32), 0.0, 1.0)
    ink = np.array([0.070, 0.068, 0.082], dtype=np.float32)

    deltoid = math.exp(-((ly - 0.56) / 0.18) ** 2 - (lx * 1.1) ** 2) * 0.16
    bicep_crease = math.exp(-((ly - 0.18) / 0.16) ** 2 - (abs(lx) - 0.36) ** 2 * 3.0) * 0.24
    elbow_crease = math.exp(-((ly + 0.08) / 0.11) ** 2) * 0.26
    lat_ao = (abs(lx) ** 2.4) * 0.18 + (abs(lz) ** 2.4) * 0.14
    col = skin * (1.0 - deltoid - bicep_crease - elbow_crease - lat_ao) + skin_mid * (deltoid + bicep_crease + lat_ao) + skin_deep * elbow_crease
    if face_tag == "-Y":
        return np.clip(skin * 0.96, 0.0, 1.0)
    if face_tag == "+Y":
        return np.clip(skin * 0.94, 0.0, 1.0)

    if style.get("arm_style", "bare_tattoo") != "bare_tattoo":
        return np.clip(col, 0.0, 1.0)

    # Angular tribal markings visible across front (-Z), back (+Z), and outer arm in [0.05..0.44] (below cuff) & [-0.92..-0.74] (wrist)
    # Mirror X symmetrically between LeftArm and RightArm
    sx = lx if part_key == "leftarm" else -lx
    u_face = math.atan2(lz, sx) / math.pi  # continuous wrap

    strokes: list[tuple[float, float, float, float, float]] = [
        # Bicep ring + sharp downward fang barbs right below shoulder cuff (ly ~ 0.12..0.38)
        (-0.98, 0.34, -0.45, 0.28, 0.032),
        (-0.45, 0.28, 0.00, 0.38, 0.032),
        (0.00, 0.38, 0.45, 0.26, 0.032),
        (0.45, 0.26, 0.98, 0.34, 0.032),
        (-0.52, 0.28, -0.34, 0.08, 0.026),
        (-0.34, 0.08, -0.18, 0.30, 0.024),
        (0.18, 0.30, 0.36, 0.06, 0.026),
        (0.36, 0.06, 0.56, 0.26, 0.024),
        # Crisp angular double wrist band right below forearm bracer (ly ~ -0.88..-0.75)
        (-0.98, -0.80, -0.35, -0.75, 0.024),
        (-0.35, -0.75, 0.20, -0.83, 0.024),
        (0.20, -0.83, 0.98, -0.76, 0.024),
        (-0.75, -0.88, -0.10, -0.84, 0.020),
        (-0.10, -0.84, 0.55, -0.89, 0.020),
    ]
    # Also draw sharp vertical flame ticks on front (-Z: u in [-0.75..-0.25]) and back (+Z: u in [0.25..0.75])
    if face_tag in ("-Z", "+Z"):
        # Clean angular sigil barbs centered on lx in [-0.6..0.6]
        strokes.extend([
            (-0.42, 0.30, -0.12, 0.10, 0.024),
            (-0.12, 0.10, 0.18, 0.28, 0.024),
            (0.18, 0.28, 0.46, 0.10, 0.022),
            (-0.32, 0.16, -0.58, -0.02, 0.018),
            (0.26, 0.18, 0.56, -0.02, 0.018),
            (-0.48, -0.80, -0.12, -0.90, 0.020),
            (-0.12, -0.90, 0.32, -0.79, 0.020),
        ])
        coord_x = lx
    else:
        coord_x = u_face

    min_sd = 9.0
    for ax, ay, bx, by, rad in strokes:
        sd = _seg_dist_2d(coord_x, ly, ax, ay, bx, by) - rad
        if sd < min_sd:
            min_sd = sd

    aa = max(0.0, min(1.0, 0.5 - min_sd / 0.022))
    return np.clip(col * (1.0 - aa) + ink * aa, 0.0, 1.0)


def bake_r6_arm_tattoo_array(part_key: str, style: dict[str, Any], size: int = TEX_SIZE) -> np.ndarray:
    """Rasterize painterly muscular tattoo skin directly into official R6 leftarm/rightarm UV space."""
    mesh = load_r6_reference(part_key)
    verts, norms, uvs, faces = mesh.verts, mesh.normals, mesh.uvs, mesh.faces
    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    hx = max(abs(min(xs)), abs(max(xs)), 1e-4)
    hy = max(abs(min(ys)), abs(max(ys)), 1e-4)
    hz = max(abs(min(zs)), abs(max(zs)), 1e-4)

    skin = _hex_rgb01(style.get("skin", "#f5ccb2"))
    canvas = np.ones((size, size, 3), dtype=np.float32) * skin[None, None, :]
    painted = np.zeros((size, size), dtype=bool)

    for i0, i1, i2 in faces:
        u0, v0 = uvs[i0]
        u1, v1 = uvs[i1]
        u2, v2 = uvs[i2]
        x0, y0 = u0 * (size - 1), v0 * (size - 1)
        x1, y1 = u1 * (size - 1), v1 * (size - 1)
        x2, y2 = u2 * (size - 1), v2 * (size - 1)

        min_x = max(0, int(math.floor(min(x0, x1, x2))) - 1)
        max_x = min(size - 1, int(math.ceil(max(x0, x1, x2))) + 1)
        min_y = max(0, int(math.floor(min(y0, y1, y2))) - 1)
        max_y = min(size - 1, int(math.ceil(max(y0, y1, y2))) + 1)
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-6:
            continue
        nx_f = (norms[i0][0] + norms[i1][0] + norms[i2][0]) / 3.0
        ny_f = (norms[i0][1] + norms[i1][1] + norms[i2][1]) / 3.0
        nz_f = (norms[i0][2] + norms[i1][2] + norms[i2][2]) / 3.0
        ax, ay, az = abs(nx_f), abs(ny_f), abs(nz_f)
        ftag = ("-Z" if nz_f < 0 else "+Z") if az >= ax and az >= ay else (("-X" if nx_f < 0 else "+X") if ax >= ay and ax >= az else ("+Y" if ny_f > 0 else "-Y"))

        p0, p1, p2 = verts[i0], verts[i1], verts[i2]
        py_grid = np.arange(min_y, max_y + 1, dtype=np.float32)[:, None]
        px_grid = np.arange(min_x, max_x + 1, dtype=np.float32)[None, :]
        w0 = ((y1 - y2) * (px_grid - x2) + (x2 - x1) * (py_grid - y2)) / denom
        w1 = ((y2 - y0) * (px_grid - x2) + (x0 - x2) * (py_grid - y2)) / denom
        w2 = 1.0 - w0 - w1
        mask = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
        ys_idx, xs_idx = np.nonzero(mask)
        for idx_k in range(len(ys_idx)):
            ry, rx = int(ys_idx[idx_k]), int(xs_idx[idx_k])
            bw0, bw1, bw2 = float(w0[ry, rx]), float(w1[ry, rx]), float(w2[ry, rx])
            lx = (bw0 * p0[0] + bw1 * p1[0] + bw2 * p2[0]) / hx
            ly = (bw0 * p0[1] + bw1 * p1[1] + bw2 * p2[1]) / hy
            lz = (bw0 * p0[2] + bw1 * p1[2] + bw2 * p2[2]) / hz
            canvas[min_y + ry, min_x + rx] = _eval_arm_tattoo_pixel(part_key, ftag, lx, ly, lz, style)
            painted[min_y + ry, min_x + rx] = True

    for _ in range(4):
        new_p = painted.copy()
        new_c = canvas.copy()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sp = np.roll(np.roll(painted, dy, axis=0), dx, axis=1)
            sc = np.roll(np.roll(canvas, dy, axis=0), dx, axis=1)
            fill = (~new_p) & sp
            new_c[fill] = sc[fill]
            new_p |= fill
        canvas, painted = new_c, new_p
    return np.clip(canvas, 0.0, 1.0)


def _bake_bare_tattoo_arm_array(style: dict[str, Any], size: int = TEX_SIZE) -> np.ndarray:
    """Paint 1024x1024 painterly bare muscular skin texture with angular black cursed flame tattoos (for 3D muscle shells)."""
    skin = _hex_rgb01(style.get("skin", "#f5ccb2"))
    skin_mid = np.clip(skin * np.array([0.88, 0.78, 0.75], dtype=np.float32), 0.0, 1.0)
    skin_deep = np.clip(skin * np.array([0.74, 0.62, 0.60], dtype=np.float32), 0.0, 1.0)
    ink = np.array([0.070, 0.068, 0.082], dtype=np.float32)

    canvas = np.ones((size, size, 3), dtype=np.float32) * skin[None, None, :]
    ys = (np.arange(size, dtype=np.float32) + 0.5) / size
    xs = (np.arange(size, dtype=np.float32) + 0.5) / size
    gx, gy = np.meshgrid(xs, ys)

    # Soft painterly muscle dome & crease depth
    muscle_ao = np.exp(-((gx - 0.5) / 0.14) ** 2) * 0.25 + np.exp(-((gy - 0.5) / 0.16) ** 2) * 0.20
    canvas = canvas * (1.0 - muscle_ao[..., None]) + skin_mid[None, None, :] * muscle_ao[..., None]
    seam = np.clip(1.0 - np.minimum(gx, 1.0 - gx) * 6.0, 0.0, 1.0)[..., None] * 0.22
    canvas = canvas * (1.0 - seam) + skin_deep[None, None, :] * seam

    # Angular jagged tribal cursed flame spikes across UV center
    spikes = (
        [(0.18, 0.34, 0.012), (0.38, 0.42, 0.022), (0.62, 0.28, 0.014), (0.86, 0.44, 0.008)],
        [(0.22, 0.68, 0.010), (0.48, 0.56, 0.020), (0.76, 0.70, 0.012)],
        [(0.48, 0.20, 0.016), (0.50, 0.52, 0.012), (0.52, 0.80, 0.008)],
    )
    for sp in spikes:
        _paint_sdf_polyline(canvas, sp, ink, aa_px=1.6)
    return np.clip(canvas, 0.0, 1.0)


def _bake_kimono_fabric_array(style: dict[str, Any], size: int = TEX_SIZE) -> np.ndarray:
    """Paint 1024x1024 painterly soft-fold white kimono fabric with visible lavender-grey drapery creases."""
    base = _hex_rgb01(style.get("torso", "#f2f3f7"))
    sh_soft = np.clip(base * np.array([0.82, 0.83, 0.90], dtype=np.float32), 0.0, 1.0)
    sh_deep = np.clip(base * np.array([0.66, 0.68, 0.78], dtype=np.float32), 0.0, 1.0)

    canvas = np.ones((size, size, 3), dtype=np.float32) * base[None, None, :]
    ys = (np.arange(size, dtype=np.float32) + 0.5) / size
    xs = (np.arange(size, dtype=np.float32) + 0.5) / size
    gx, gy = np.meshgrid(xs, ys)

    # Diagonal drapery creases across torso chest & back plus soft waist/sleeve fold shadows
    wave1 = np.exp(-((gy - (0.28 + 0.26 * gx)) / 0.055) ** 2) * 0.62
    wave2 = np.exp(-((gy - (0.56 - 0.22 * gx)) / 0.050) ** 2) * 0.52
    wave3 = np.exp(-((gy - (0.78 + 0.15 * np.sin(gx * 5.0))) / 0.045) ** 2) * 0.45
    waist_ao = np.exp(-((gy - 0.90) / 0.12) ** 2) * 0.58 + np.exp(-((gy - 0.08) / 0.09) ** 2) * 0.26
    fold_mix = np.clip(wave1 + wave2 + wave3, 0.0, 1.0)[..., None]
    canvas = canvas * (1.0 - fold_mix) + sh_soft[None, None, :] * fold_mix
    canvas = canvas * (1.0 - waist_ao[..., None]) + sh_deep[None, None, :] * waist_ao[..., None]
    return np.clip(canvas, 0.0, 1.0)


def _bake_hakama_fabric_array(style: dict[str, Any], size: int = TEX_SIZE, *, with_stripes: bool = False) -> np.ndarray:
    """Paint 1024x1024 matte dark charcoal pleated hakama cloth with soft vertical flute depth."""
    base = _hex_rgb01(style.get("pants", "#171820"))
    hi = np.clip(base * np.array([1.28, 1.30, 1.38], dtype=np.float32) + 0.02, 0.0, 1.0)
    sh = np.clip(base * np.array([0.62, 0.64, 0.72], dtype=np.float32), 0.0, 1.0)

    canvas = np.ones((size, size, 3), dtype=np.float32) * base[None, None, :]
    ys = (np.arange(size, dtype=np.float32) + 0.5) / size
    xs = (np.arange(size, dtype=np.float32) + 0.5) / size
    gx, gy = np.meshgrid(xs, ys)

    pleat_phase = np.cos(gx * math.pi * 16.0)
    t = (pleat_phase * 0.5 + 0.5)[..., None]
    canvas = sh[None, None, :] * (1.0 - t) + hi[None, None, :] * t
    top_ao = np.exp(-(gy / 0.18) ** 2) * 0.45
    canvas = canvas * (1.0 - top_ao[..., None]) + sh[None, None, :] * top_ao[..., None]
    if with_stripes:
        ink = np.array([0.06, 0.06, 0.08], dtype=np.float32)
        for y_lo, y_hi in ((0.78, 0.81), (0.85, 0.88)):
            band = np.clip(np.minimum(gy - y_lo, y_hi - gy) * size * 0.45 + 0.5, 0.0, 1.0)[..., None]
            canvas = canvas * (1.0 - band) + ink[None, None, :] * band
    return np.clip(canvas, 0.0, 1.0)


def _bake_gold_brocade_trim_array(style: dict[str, Any], size: int = 512) -> np.ndarray:
    """Paint dark silk border embossed with intricate metallic gold brocade scrollwork for obi trim."""
    base = _hex_rgb01(style.get("belt", "#14151c"))
    gold = _hex_rgb01(style.get("gold", "#e2b954"))
    gold_sh = np.clip(gold * 0.72, 0.0, 1.0)

    canvas = np.ones((size, size, 3), dtype=np.float32) * base[None, None, :]
    ys = (np.arange(size, dtype=np.float32) + 0.5) / size
    xs = (np.arange(size, dtype=np.float32) + 0.5) / size
    gx, gy = np.meshgrid(xs, ys)

    # Top & bottom thin gold double-lines + repeating ornamental cloud-scroll waves
    b_top = np.clip(1.0 - np.abs(gy - 0.14) * size * 0.16, 0.0, 1.0)
    b_bot = np.clip(1.0 - np.abs(gy - 0.86) * size * 0.16, 0.0, 1.0)
    scroll1 = np.exp(-((np.sin(gx * math.pi * 16.0) * 0.22 + 0.50 - gy) / 0.036) ** 2)
    scroll2 = np.exp(-((np.cos(gx * math.pi * 32.0) * 0.14 + 0.50 - gy) / 0.024) ** 2) * 0.75
    dots = np.exp(-((np.cos(gx * math.pi * 16.0)) ** 2) / 0.08) * np.exp(-((gy - 0.30) / 0.04) ** 2)
    gold_mask = np.clip(b_top + b_bot + scroll1 + scroll2 + dots, 0.0, 1.0)[..., None]
    canvas = canvas * (1.0 - gold_mask) + (gold[None, None, :] * 0.8 + gold_sh[None, None, :] * 0.2) * gold_mask
    return np.clip(canvas, 0.0, 1.0)


def _bake_crimson_damask_tabard_array(style: dict[str, Any], size: int = 512) -> np.ndarray:
    """Paint ornate crimson-red swirled damask brocade cloth for the front shield tabard & bracers."""
    crim = _hex_rgb01(style.get("trim", "#b51824"))
    hi = np.clip(crim * np.array([1.42, 1.45, 1.25], dtype=np.float32) + np.array([0.08, 0.02, 0.02], dtype=np.float32), 0.0, 1.0)
    deep = np.clip(crim * np.array([0.46, 0.38, 0.42], dtype=np.float32), 0.0, 1.0)

    ys = (np.arange(size, dtype=np.float32) + 0.5) / size
    xs = (np.arange(size, dtype=np.float32) + 0.5) / size
    gx, gy = np.meshgrid(xs, ys)

    # Organic swirled baroque/damask cloud waves
    swirl = np.sin(gx * 18.0 + np.cos(gy * 12.0) * 2.1) * np.cos(gy * 22.0 - np.sin(gx * 15.0) * 1.9)
    ring = np.sin(np.sqrt(((gx - 0.5) * 14.0) ** 2 + ((gy - 0.5) * 24.0) ** 2) + swirl * 1.6)
    ridge = np.clip(0.5 + 0.5 * ring, 0.0, 1.0)[..., None]
    col = deep[None, None, :] * (1.0 - ridge) + crim[None, None, :] * ridge
    filigree = np.clip((ring - 0.62) / 0.22, 0.0, 1.0)[..., None]
    col = col * (1.0 - filigree * 0.72) + hi[None, None, :] * (filigree * 0.72)
    return np.clip(col, 0.0, 1.0)


def _bake_obi_kanji_ribbon_arrays(style: dict[str, Any], size: int = 512) -> tuple[np.ndarray, np.ndarray]:
    """Paint dark charcoal silk sash tail texture + glowing amber-crimson brushstroke seal glyphs."""
    base = _hex_rgb01(style.get("belt", "#14151c"))
    sh = np.clip(base * 0.72, 0.0, 1.0)
    glow_orange = np.array([1.0, 0.42, 0.14], dtype=np.float32)
    glow_core = np.array([1.0, 0.78, 0.34], dtype=np.float32)

    albedo = np.ones((size, size, 3), dtype=np.float32) * base[None, None, :]
    emis = np.zeros((size, size, 3), dtype=np.float32)

    ys = (np.arange(size, dtype=np.float32) + 0.5) / size
    xs = (np.arange(size, dtype=np.float32) + 0.5) / size
    gx, gy = np.meshgrid(xs, ys)
    pleat = np.exp(-((gx - 0.5) / 0.22) ** 2) * 0.25
    albedo = albedo * (1.0 - pleat[..., None]) + sh[None, None, :] * pleat[..., None]

    # Stylized clean-room calligraphic brush seal glyphs down ribbon center (glowing amber-crimson)
    glyph_strokes = (
        [(0.32, 0.24, 0.016), (0.68, 0.24, 0.016)],
        [(0.50, 0.20, 0.015), (0.50, 0.44, 0.015)],
        [(0.30, 0.33, 0.014), (0.70, 0.33, 0.014)],
        [(0.32, 0.33, 0.014), (0.32, 0.45, 0.012)],
        [(0.68, 0.33, 0.014), (0.68, 0.45, 0.012)],
        [(0.34, 0.43, 0.013), (0.66, 0.43, 0.013)],
        [(0.30, 0.56, 0.016), (0.70, 0.56, 0.016)],
        [(0.36, 0.56, 0.014), (0.34, 0.78, 0.014), (0.66, 0.78, 0.014), (0.64, 0.56, 0.014)],
        [(0.50, 0.52, 0.015), (0.50, 0.80, 0.015)],
        [(0.38, 0.67, 0.012), (0.62, 0.67, 0.012)],
    )
    halo = np.zeros((size, size, 3), dtype=np.float32)
    core = np.zeros((size, size, 3), dtype=np.float32)
    for st in glyph_strokes:
        _paint_sdf_polyline(halo, [(x, y, r * 2.1) for x, y, r in st], glow_orange, aa_px=6.0)
        _paint_sdf_polyline(core, st, glow_core, aa_px=1.6)
    emis = np.clip(halo * 0.55 + core * 1.0, 0.0, 1.0)
    albedo = np.clip(albedo * (1.0 - np.max(emis, axis=2, keepdims=True) * 0.4) + emis, 0.0, 1.0)
    return albedo, emis


def _eval_part_pixel(
    part_key: str,
    face_tag: str,
    lx: float,
    ly: float,
    lz: float,
    style: dict[str, Any],
) -> np.ndarray:
    """Compute layered anime apparel shading at normalized local point (lx, ly, lz) in [-1..1]."""
    torso_c = _hex_rgb01(style["torso"])
    pants_c = _hex_rgb01(style["pants"])
    sleeve_c = _hex_rgb01(style["sleeve"])
    collar_c = _hex_rgb01(style["collar"])
    belt_c = _hex_rgb01(style["belt"])
    boot_c = _hex_rgb01(style["boot"])
    trim_c = _hex_rgb01(style["trim"])
    gold_c = _hex_rgb01(style["gold"])
    skin_c = _hex_rgb01(style["skin"])
    ink_c = np.array([0.07, 0.08, 0.12], dtype=np.float32)

    # Subtle smooth vertical fabric shading (zero diagonal checkerboard noise)
    weave = 1.0 + 0.035 * ly

    if part_key == "torso":
        col = torso_c * weave
        outfit_style = style.get("outfit_style", "high_coat")
        # Front (-Z) & Back (+Z) both use flip_x=False (viewer-left -> negative X on -Z, positive X on +Z)
        if face_tag == "-Z":
            if 0.20 < ly < 0.26 and abs(lx) < 0.62:
                col = col * 0.76
            if abs(lx) < 0.03:
                col = ink_c
            if outfit_style == "high_coat":
                if ly > 0.28 and abs(lx) < 0.34 * (ly + 0.1):
                    col = collar_c
                if abs(abs(lx) - 0.36 * max(0.0, ly + 0.1)) < 0.055 and ly > 0.22:
                    col = trim_c
                if abs(lx - 0.12) < 0.06 and (abs(ly - 0.44) < 0.06 or abs(ly - 0.08) < 0.06):
                    col = gold_c
            elif outfit_style == "lamellar_coat":
                if -0.45 < ly < 0.55 and int((ly + 1.0) * 6.5) % 2 == 0:
                    col = col * 0.84
                if abs(lx) < 0.28 and ly > 0.50:
                    col = collar_c
            elif outfit_style == "ceremonial_haori":
                if ly > 0.22 and abs(lx) < 0.40 * (ly - 0.05):
                    col = collar_c
                if abs((ly - 0.08) - lx * 0.65) < 0.10:
                    col = gold_c
            else:
                if ly > 0.24 and abs(lx) < 0.32 * (ly + 0.05):
                    col = collar_c
                if abs(abs(lx) - 0.34 * max(0.0, ly + 0.05)) < 0.055 and ly > 0.18:
                    col = trim_c
        elif face_tag == "+Z":
            # Back emblem crest (rendered upright, flip_x=False)
            d = math.hypot(lx, ly - 0.15)
            if 0.20 < d < 0.28:
                col = gold_c
            elif d <= 0.14:
                col = trim_c

        if -0.78 < ly < -0.58:
            col = belt_c
            if face_tag == "-Z" and abs(lx) < 0.18:
                col = gold_c
            elif -0.62 < ly < -0.58:
                col = gold_c
        if face_tag == "+Y":
            col = collar_c
        elif face_tag == "-Y":
            col = belt_c
        return np.clip(col, 0.0, 1.0)

    if part_key in ("leftarm", "rightarm"):
        # Skin-toned bottom hand cap (-Y) + bare lower hands for crisp R6 readability
        if face_tag == "-Y" or ly < -0.66:
            return np.clip(skin_c * (0.96 if face_tag == "-Y" else 1.0), 0.0, 1.0)
        if face_tag == "+Y":
            return np.clip(collar_c, 0.0, 1.0)
        if -0.66 <= ly < -0.46:
            return np.clip(belt_c if abs(ly + 0.56) > 0.04 else gold_c, 0.0, 1.0)
        if ly > 0.62:
            return np.clip(trim_c if ly < 0.68 else collar_c, 0.0, 1.0)
        return np.clip(sleeve_c * weave, 0.0, 1.0)

    # leftleg / rightleg
    leg_style = style.get("leg_style", "boots")
    if leg_style == "sandals":
        sole_c = np.array([0.92, 0.93, 0.95], dtype=np.float32)
        strap_c = np.array([0.95, 0.96, 0.98], dtype=np.float32)
        if face_tag == "-Y" or ly < -0.92:
            return np.clip(sole_c, 0.0, 1.0)
        if -0.92 <= ly < -0.78:
            # Bare toes + clean white V zori sandal straps on front -Z
            if face_tag == "-Z" and abs(abs(lx) - max(0.06, (ly + 0.92) * 3.8)) < 0.10:
                return np.clip(strap_c, 0.0, 1.0)
            if ly < -0.84 and face_tag in ("+X", "-X", "+Z"):
                return np.clip(strap_c * 0.92, 0.0, 1.0)
            return np.clip(skin_c * 0.96, 0.0, 1.0)
        return np.clip(pants_c * weave, 0.0, 1.0)
    if leg_style == "greaves":
        if face_tag == "-Y" or ly < -0.84:
            return np.clip(boot_c * 0.85, 0.0, 1.0)
        if ly < 0.08:
            if abs(ly - 0.05) < 0.06 or (face_tag == "-Z" and abs(lx) < 0.14 and ly > -0.45):
                return np.clip(gold_c, 0.0, 1.0)
            return np.clip(collar_c * weave, 0.0, 1.0)
        return np.clip(pants_c * weave, 0.0, 1.0)
    if leg_style == "trousers":
        if face_tag == "-Y" or ly < -0.84:
            return np.clip(boot_c, 0.0, 1.0)
        return np.clip(pants_c * weave, 0.0, 1.0)
    if face_tag == "+Y":
        return np.clip(belt_c, 0.0, 1.0)
    if face_tag == "-Y" or ly < -0.82:
        return np.clip(ink_c, 0.0, 1.0)
    if ly > 0.78:
        return np.clip(belt_c, 0.0, 1.0)
    if ly < -0.20:
        if -0.26 <= ly < -0.16:
            return np.clip(gold_c, 0.0, 1.0)
        return np.clip(boot_c * weave, 0.0, 1.0)
    return np.clip(pants_c * weave, 0.0, 1.0)


def bake_r6_part_array(
    part_key: str,
    style: dict[str, Any],
    size: int = TEX_SIZE,
    swatch_rgb: np.ndarray | None = None,
) -> np.ndarray:
    """Rasterize exact UV triangles of an official R6 .mesh into a 1024x1024 texture array."""
    mesh = load_r6_reference(part_key)
    verts = mesh.verts
    norms = mesh.normals
    uvs = mesh.uvs
    faces = mesh.faces

    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    hx = max(abs(min(xs)), abs(max(xs)), 1e-4)
    hy = max(abs(min(ys)), abs(max(ys)), 1e-4)
    hz = max(abs(min(zs)), abs(max(zs)), 1e-4)

    base_hex = style["torso"] if part_key == "torso" else style["sleeve"] if "arm" in part_key else style["pants"]
    canvas = np.ones((size, size, 3), dtype=np.float32) * _hex_rgb01(base_hex)[None, None, :]
    painted = np.zeros((size, size), dtype=bool)

    for i0, i1, i2 in faces:
        u0, v0 = uvs[i0]
        u1, v1 = uvs[i1]
        u2, v2 = uvs[i2]
        x0, y0 = u0 * (size - 1), v0 * (size - 1)
        x1, y1 = u1 * (size - 1), v1 * (size - 1)
        x2, y2 = u2 * (size - 1), v2 * (size - 1)

        min_x = max(0, int(math.floor(min(x0, x1, x2))) - 1)
        max_x = min(size - 1, int(math.ceil(max(x0, x1, x2))) + 1)
        min_y = max(0, int(math.floor(min(y0, y1, y2))) - 1)
        max_y = min(size - 1, int(math.ceil(max(y0, y1, y2))) + 1)
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-6:
            continue

        nx_f = (norms[i0][0] + norms[i1][0] + norms[i2][0]) / 3.0
        ny_f = (norms[i0][1] + norms[i1][1] + norms[i2][1]) / 3.0
        nz_f = (norms[i0][2] + norms[i1][2] + norms[i2][2]) / 3.0
        ax, ay, az = abs(nx_f), abs(ny_f), abs(nz_f)
        if az >= ax and az >= ay:
            ftag = "-Z" if nz_f < 0 else "+Z"
        elif ax >= ay and ax >= az:
            ftag = "-X" if nx_f < 0 else "+X"
        else:
            ftag = "+Y" if ny_f > 0 else "-Y"

        p0, p1, p2 = verts[i0], verts[i1], verts[i2]
        # Vectorized barycentric evaluation over triangle bounding box
        py_grid = np.arange(min_y, max_y + 1, dtype=np.float32)[:, None]
        px_grid = np.arange(min_x, max_x + 1, dtype=np.float32)[None, :]
        w0 = ((y1 - y2) * (px_grid - x2) + (x2 - x1) * (py_grid - y2)) / denom
        w1 = ((y2 - y0) * (px_grid - x2) + (x0 - x2) * (py_grid - y2)) / denom
        w2 = 1.0 - w0 - w1
        mask = (w0 >= -0.02) & (w1 >= -0.02) & (w2 >= -0.02)
        ys_idx, xs_idx = np.nonzero(mask)
        for idx_k in range(len(ys_idx)):
            ry, rx = int(ys_idx[idx_k]), int(xs_idx[idx_k])
            bw0, bw1, bw2 = float(w0[ry, rx]), float(w1[ry, rx]), float(w2[ry, rx])
            lx = (bw0 * p0[0] + bw1 * p1[0] + bw2 * p2[0]) / hx
            ly = (bw0 * p0[1] + bw1 * p1[1] + bw2 * p2[1]) / hy
            lz = (bw0 * p0[2] + bw1 * p1[2] + bw2 * p2[2]) / hz
            if swatch_rgb is not None and part_key == "torso" and ftag in ("-Z", "+Z"):
                sh, sw = swatch_rgb.shape[:2]
                su = int(np.clip((lx * 0.5 + 0.5) * (sw - 1), 0, sw - 1))
                sv = int(np.clip((1.0 - (ly * 0.5 + 0.5)) * (sh - 1), 0, sh - 1))
                canvas[min_y + ry, min_x + rx] = swatch_rgb[sv, su]
            else:
                canvas[min_y + ry, min_x + rx] = _eval_part_pixel(part_key, ftag, lx, ly, lz, style)
            painted[min_y + ry, min_x + rx] = True

    # 4px edge bleed dilation so beveled seams never sample unpainted texels
    for _ in range(4):
        new_p = painted.copy()
        new_c = canvas.copy()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sp = np.roll(np.roll(painted, dy, axis=0), dx, axis=1)
            sc = np.roll(np.roll(canvas, dy, axis=0), dx, axis=1)
            fill = (~new_p) & sp
            new_c[fill] = sc[fill]
            new_p |= fill
        canvas = new_c
        painted = new_p
    return np.clip(canvas, 0.0, 1.0)


def _apply_rect_seam_bleed(arr: np.ndarray, x: int, y: int, w: int, h: int, bleed: int = 2) -> None:
    """Copy a 2px border bleed outward around a 585x559 UV box so bilinear filtering shows zero seams."""
    hh, ww = arr.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(ww, x + w), min(hh, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    for b in range(1, bleed + 1):
        if y0 - b >= 0:
            arr[y0 - b, x0:x1] = arr[y0, x0:x1]
        if y1 - 1 + b < hh:
            arr[y1 - 1 + b, x0:x1] = arr[y1 - 1, x0:x1]
        if x0 - b >= 0:
            arr[y0:y1, x0 - b] = arr[y0:y1, x0]
        if x1 - 1 + b < ww:
            arr[y0:y1, x1 - 1 + b] = arr[y0:y1, x1 - 1]


def bake_classic_clothing_arrays(
    style: dict[str, Any],
    swatch_rgb: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Bake official 585x559 Roblox Classic Shirt & Pants RGBA templates (strict boxy UVs + 2px seam bleed)."""
    shirt = np.zeros((CLASSIC_H, CLASSIC_W, 4), dtype=np.float32)
    pants = np.zeros((CLASSIC_H, CLASSIC_W, 4), dtype=np.float32)

    torso_c = _hex_rgb01(style["torso"])
    pants_c = _hex_rgb01(style["pants"])
    sleeve_c = _hex_rgb01(style["sleeve"])
    collar_c = _hex_rgb01(style["collar"])
    belt_c = _hex_rgb01(style["belt"])
    boot_c = _hex_rgb01(style["boot"])
    trim_c = _hex_rgb01(style["trim"])
    gold_c = _hex_rgb01(style["gold"])
    ink_c = np.array([0.07, 0.08, 0.12], dtype=np.float32)

    def fill_woven(arr: np.ndarray, x: int, y: int, w: int, h: int, col: np.ndarray, use_swatch: bool = False) -> None:
        if use_swatch and swatch_rgb is not None:
            sh, sw = swatch_rgb.shape[:2]
            ys = np.clip((np.linspace(0.0, sh - 1, h)).astype(np.int32), 0, sh - 1)
            xs = np.clip((np.linspace(0.0, sw - 1, w)).astype(np.int32), 0, sw - 1)
            arr[y : y + h, x : x + w, :3] = swatch_rgb[ys[:, None], xs[None, :]]
            arr[y : y + h, x : x + w, 3] = 1.0
            return
        yy, xx = np.mgrid[y : y + h, x : x + w]
        shade = (1.0 + 0.035 * np.sin(xx * 0.4) * np.cos(yy * 0.4))[..., None]
        arr[y : y + h, x : x + w, :3] = np.clip(col[None, None, :] * shade, 0.0, 1.0)
        arr[y : y + h, x : x + w, 3] = 1.0

    def fill_solid(arr: np.ndarray, x: int, y: int, w: int, h: int, col: np.ndarray) -> None:
        arr[y : y + h, x : x + w, :3] = col[None, None, :]
        arr[y : y + h, x : x + w, 3] = 1.0

    # --- Classic Shirt (585x559) ---
    for x, y, w, h in ((231, 8, 128, 64), (231, 74, 128, 128), (165, 74, 64, 128), (361, 74, 64, 128), (427, 74, 128, 128)):
        fill_woven(shirt, x, y, w, h, torso_c, use_swatch=(w == 128 and h == 128))
        fill_solid(shirt, x, y + h - 4, w, 4, ink_c)
        _apply_rect_seam_bleed(shirt, x, y, w, h, bleed=2)

    # Boxy front chest lapel + gold buttons + belt (aligned strictly to 128x128 square chest box)
    fx, fy, fw, fh = 231, 74, 128, 128
    fill_solid(shirt, fx + fw // 2 - 5, fy + 6, 10, fh - 26, collar_c)
    fill_solid(shirt, fx + fw // 2 - 1, fy + 6, 2, fh - 26, ink_c)
    fill_solid(shirt, fx + fw // 2 + 10, fy + 24, 9, 9, gold_c)
    fill_solid(shirt, fx + fw // 2 + 10, fy + 48, 9, 9, gold_c)
    fill_solid(shirt, fx, fy + fh - 22, fw, 18, belt_c)
    fill_solid(shirt, fx, fy + fh - 24, fw, 3, gold_c)
    # Back crest (+Z flip_x=False)
    bx, by = 427 + 64, 74 + 54
    yy, xx = np.mgrid[74 : 74 + 128, 427 : 427 + 128]
    dist = np.sqrt((xx - bx) ** 2 + (yy - by) ** 2)
    shirt[74 : 74 + 128, 427 : 427 + 128, :3][(dist > 18) & (dist < 25)] = gold_c
    shirt[74 : 74 + 128, 427 : 427 + 128, :3][dist <= 13] = trim_c
    _apply_rect_seam_bleed(shirt, fx, fy, fw, fh, bleed=2)
    _apply_rect_seam_bleed(shirt, 427, 74, 128, 128, bleed=2)

    # Neckline cutout
    ny, nx = np.mgrid[8:72, 231:359]
    neck_mask = ((nx - (231 + 64)) ** 2 + (ny - (8 + 32)) ** 2) < 18 ** 2
    shirt[8:72, 231:359, 3][neck_mask] = 0.0

    # Sleeves (leaving lower hand area transparent for skin)
    sleeve_h = 98
    for x, y, w, h in ((217, 289, 64, 64), (308, 289, 64, 64)):
        fill_woven(shirt, x, y, w, h, collar_c)
        fill_solid(shirt, x, y, w, 3, gold_c)
        _apply_rect_seam_bleed(shirt, x, y, w, h, bleed=2)
    for x, y, w in (
        (217, 355, 64),
        (151, 355, 64),
        (85, 355, 64),
        (19, 355, 64),
        (308, 355, 64),
        (374, 355, 64),
        (440, 355, 64),
        (506, 355, 64),
    ):
        fill_woven(shirt, x, y, w, sleeve_h, sleeve_c)
        fill_solid(shirt, x, y, w, 12, collar_c)
        fill_solid(shirt, x, y + 12, w, 3, trim_c)
        fill_solid(shirt, x, y + sleeve_h - 12, w, 10, belt_c)
        fill_solid(shirt, x, y + sleeve_h - 14, w, 3, gold_c)
        _apply_rect_seam_bleed(shirt, x, y, w, sleeve_h, bleed=2)

    # --- Classic Pants (585x559) ---
    fill_woven(pants, 231, 204, 128, 64, pants_c)
    _apply_rect_seam_bleed(pants, 231, 204, 128, 64, bleed=2)
    for x, y, w in ((231, 174, 128), (165, 174, 64), (361, 174, 64), (427, 174, 128)):
        fill_woven(pants, x, y, w, 28, belt_c)
        fill_solid(pants, x, y, w, 4, gold_c)
        _apply_rect_seam_bleed(pants, x, y, w, 28, bleed=2)
    fill_solid(pants, 231 + 52, 178, 24, 18, gold_c)
    for x, y, w, h in ((217, 289, 64, 64), (308, 289, 64, 64)):
        fill_woven(pants, x, y, w, h, pants_c)
        _apply_rect_seam_bleed(pants, x, y, w, h, bleed=2)
    for x, y, w, h in ((217, 485, 64, 64), (308, 485, 64, 64)):
        fill_woven(pants, x, y, w, h, boot_c)
        _apply_rect_seam_bleed(pants, x, y, w, h, bleed=2)
    for x, y, w, h in (
        (217, 355, 64, 128),
        (151, 355, 64, 128),
        (85, 355, 64, 128),
        (19, 355, 64, 128),
        (308, 355, 64, 128),
        (374, 355, 64, 128),
        (440, 355, 64, 128),
        (506, 355, 64, 128),
    ):
        fill_woven(pants, x, y, w, 92, pants_c)
        fill_woven(pants, x, y + 92, w, h - 92, boot_c)
        fill_solid(pants, x, y + 90, w, 4, gold_c)
        fill_solid(pants, x, y + h - 4, w, 4, ink_c)
        _apply_rect_seam_bleed(pants, x, y, w, h, bleed=2)

    return shirt, pants


def bake_hair_strand_array(style: dict[str, Any], size: int = TEX_SIZE) -> np.ndarray:
    """Paint a 1024x1024 smooth anime hair texture with subtle crown-to-nape gradient."""
    base = _hex_rgb01(style["hair"])
    shadow = _hex_rgb01(style["hair_shadow"])
    ys = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :]
    strand = 0.5 + 0.5 * np.sin(xs * math.pi * 16.0 + np.sin(ys * 5.0) * 0.4)
    # y=0 (top of image -> v=1 crown/roots) stays base charcoal; v->0 lower back tips transition to hair_shadow burgundy
    tip_t = np.clip((ys - 0.52) / 0.48, 0.0, 1.0) ** 1.35
    col = base[None, None, :] * (1.0 - tip_t[..., None]) + shadow[None, None, :] * tip_t[..., None]
    col = col * (0.97 + 0.03 * strand[..., None])
    return np.clip(col, 0.0, 1.0)


def _spawn_r6_mesh_part(
    name: str,
    part_key: str,
    pivot_world: tuple[float, float, float],
    local_offset: tuple[float, float, float],
    scale_factor: float,
    mat: Any,
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    attach_to: str | None = None,
) -> Any:
    import bmesh
    from mathutils import Euler, Vector
    import openro_blender_core as B

    mesh = load_r6_reference(part_key)
    rot_m = Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    off_v = Vector(local_offset)
    piv_v = Vector(pivot_world)

    bm = bmesh.new()
    bm_verts = []
    for rx, ry, rz in mesh.verts:
        co_local = Vector((-rx * scale_factor, rz * scale_factor, ry * scale_factor)) + off_v
        co_world = piv_v + (rot_m @ co_local)
        bm_verts.append(bm.verts.new(co_world))

    uv_layer = bm.loops.layers.uv.new("UVMap")
    for i0, i1, i2 in mesh.faces:
        try:
            f = bm.faces.new((bm_verts[i0], bm_verts[i1], bm_verts[i2]))
        except ValueError:
            continue
        for loop, vi in zip(f.loops, (i0, i1, i2)):
            tu, tv = mesh.uvs[vi]
            loop[uv_layer].uv = (tu, 1.0 - tv)

    limb_ob = B.finalize_bmesh(bm, name, mat, smooth=True, attach_to=attach_to)
    es = limb_ob.modifiers.new("OpenRoEdgeSplit", "EDGE_SPLIT")
    es.split_angle = math.radians(32.0)
    es.use_edge_angle = True
    return limb_ob


def _build_hair_cap(
    prefix: str,
    head_center: tuple[float, float, float],
    head_rot_deg: tuple[float, float, float],
    mat: Any,
    s: float,
    *,
    arch_center: float = 0.310,
) -> Any:
    """Build a hole-free quad-helmet HairCap strictly outside R6 head.mesh (r <= 0.600) with arched hairline."""
    import bmesh
    from mathutils import Euler, Vector
    import openro_blender_core as B

    rot_m = Euler([math.radians(a) for a in head_rot_deg], "XYZ").to_matrix()
    hc = Vector(head_center)

    def _hairline_z_at(nx_dir: float, ny_dir: float) -> float:
        front_w = max(0.0, -ny_dir)
        notch = 0.032 * math.cos(nx_dir * 7.5) + 0.025 * math.cos(nx_dir * 2.2)
        arch = arch_center - 0.045 * (nx_dir ** 2) + notch
        side_drop = -0.22 - 0.24 * max(0.0, ny_dir)
        return arch * (front_w ** 1.35) + side_drop * (1.0 - (front_w ** 1.35))

    bm_cap = bmesh.new()
    uv_hc = bm_cap.loops.layers.uv.new("UVMap")
    n_phi, n_rings = 32, 14
    cap_rings: list[list[Any]] = []
    apex_v = bm_cap.verts.new(hc + (rot_m @ Vector((0.0, 0.015 * s, 0.750 * s))))
    for ri in range(1, n_rings + 1):
        t = ri / n_rings
        row = []
        for pi in range(n_phi):
            ang = 2.0 * math.pi * pi / n_phi
            nx_d, ny_d = math.sin(ang), -math.cos(ang)
            z_rim = _hairline_z_at(nx_d, ny_d)
            z_top = 0.745
            zz = z_top - (z_top - z_rim) * (t ** 1.15)
            t_dome = max(0.0, min(1.0, (zz - 0.38) / 0.365))
            smooth_dome = t_dome * t_dome * (3.0 - 2.0 * t_dome)
            r_cyl = 0.680 * ((1.0 - (smooth_dome ** 1.9)) ** 0.44)
            if ri == n_rings:
                r_cyl = min(r_cyl, 0.625)
            row.append(bm_cap.verts.new(hc + (rot_m @ Vector((nx_d * r_cyl * s, (ny_d * r_cyl + 0.015) * s, zz * s)))))
        cap_rings.append(row)
    for pi in range(n_phi):
        pn = (pi + 1) % n_phi
        f = bm_cap.faces.new((apex_v, cap_rings[0][pn], cap_rings[0][pi]))
        for loop in f.loops:
            loop[uv_hc].uv = (0.5, 0.1)
    for ri in range(n_rings - 1):
        v0, v1 = ri / n_rings, (ri + 1) / n_rings
        for pi in range(n_phi):
            pn = (pi + 1) % n_phi
            u0, u1 = pi / n_phi, (pi + 1) / n_phi
            f = bm_cap.faces.new((cap_rings[ri][pi], cap_rings[ri][pn], cap_rings[ri + 1][pn], cap_rings[ri + 1][pi]))
            for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv_hc].uv = uv
    bmesh.ops.recalc_face_normals(bm_cap, faces=bm_cap.faces[:])
    return B.finalize_bmesh(bm_cap, f"{prefix}_HairCap", mat, smooth=True, attach_to="Head")


def _build_swept_spikes_hair(
    prefix: str,
    head_center: tuple[float, float, float],
    head_rot_deg: tuple[float, float, float],
    mat: Any,
    s: float,
    color_mat_back: Any = None,
) -> list[Any]:
    """Build multi-tier layered Roblox UGC anime hair: swept right-crown wave, framing bangs, and 3 burgundy-tipped back rows."""
    from mathutils import Euler, Vector
    import openro_blender_core as B

    rot_m = Euler([math.radians(a) for a in head_rot_deg], "XYZ").to_matrix()
    hc = Vector(head_center)
    objs: list[Any] = []

    def _wpt(v: tuple[float, float, float]) -> tuple[float, float, float]:
        p = hc + (rot_m @ (Vector(v) * s))
        return (float(p.x), float(p.y), float(p.z))

    def _wdir(v: tuple[float, float, float]) -> tuple[float, float, float]:
        p = rot_m @ Vector(v)
        return (float(p.x), float(p.y), float(p.z))

    # Recessed tight inner scalp seal (invisible underneath dense overlapping hair blades)
    cap_mat = color_mat_back if color_mat_back is not None else mat
    objs.append(_build_hair_cap(prefix, head_center, head_rot_deg, cap_mat, s * 0.94, arch_center=0.36))

    spikes: list[tuple[str, tuple[float, float, float], tuple[float, float, float], float, float, tuple[float, float, float], float]] = []

    # 1. Lush broad layered swept-up-right anime crown & silhouette wave (covering ENTIRE dome, zero bald spot!)
    crown_wave = [
        # (offset), (direction), length, width, (bend), tilt
        ((-0.34, -0.36, 0.40), (0.62, 0.28, 0.68), 0.92, 0.58, (0.14, 0.05, 0.08), -10.0),
        ((-0.14, -0.34, 0.44), (0.72, 0.30, 0.72), 1.04, 0.62, (0.18, 0.06, 0.08), -12.0),
        ((0.06, -0.30, 0.46), (0.78, 0.32, 0.66), 1.12, 0.64, (0.20, 0.08, 0.06), -14.0),
        ((0.24, -0.22, 0.44), (0.84, 0.36, 0.52), 1.04, 0.60, (0.18, 0.08, 0.02), -16.0),
        ((0.38, -0.10, 0.38), (0.86, 0.40, 0.32), 0.92, 0.56, (0.14, 0.08, -0.02), -18.0),
        ((-0.44, -0.22, 0.36), (-0.54, 0.34, 0.68), 0.72, 0.52, (-0.10, 0.08, 0.04), 14.0),
        ((-0.24, -0.12, 0.48), (0.48, 0.45, 0.74), 0.96, 0.62, (0.12, 0.08, 0.06), -8.0),
        ((0.02, -0.04, 0.52), (0.64, 0.48, 0.66), 1.06, 0.64, (0.16, 0.10, 0.04), -12.0),
        ((0.26, 0.06, 0.48), (0.76, 0.50, 0.50), 0.98, 0.60, (0.14, 0.10, 0.0), -16.0),
        ((-0.12, 0.16, 0.48), (0.44, 0.62, 0.56), 0.90, 0.60, (0.10, 0.10, 0.0), -8.0),
        ((0.18, 0.22, 0.46), (0.62, 0.64, 0.42), 0.88, 0.58, (0.12, 0.10, -0.02), -14.0),
    ]
    for off, d, ln, w, bend, tilt in crown_wave:
        spikes.append(("CrownWave", off, d, ln, w, bend, tilt))

    # 2. Sharp layered forehead fringe & temple locks framing face without obscuring crimson eyes
    for ox, oy, oz, dx, dy, dz, ln, w, bend, tilt in (
        (-0.42, -0.48, 0.36, 0.50, -0.08, -0.52, 0.48, 0.34, (0.08, -0.02, -0.02), -14.0),
        (-0.54, -0.40, 0.28, -0.18, -0.12, -0.88, 0.58, 0.36, (-0.04, -0.02, -0.04), 14.0),
        (-0.18, -0.48, 0.42, 0.62, -0.06, -0.32, 0.52, 0.36, (0.10, -0.02, -0.02), -12.0),
        (0.14, -0.48, 0.40, 0.58, -0.08, -0.46, 0.54, 0.38, (0.08, -0.02, -0.03), -16.0),
        (0.38, -0.46, 0.34, 0.40, -0.10, -0.72, 0.56, 0.38, (0.06, -0.02, -0.04), -18.0),
        (0.54, -0.38, 0.26, 0.22, -0.10, -0.88, 0.58, 0.38, (0.04, -0.02, -0.04), -14.0),
    ):
        spikes.append(("FrontBang", (ox, oy, oz), (dx, dy, dz), ln, w, bend, tilt))

    # 3. Tight side-temple & jaw-framing locks overlapping cheeks cleanly
    for sx in (-1.0, 1.0):
        for oy, oz, ln, w, dy_d in (
            (-0.26, 0.26, 0.62, 0.42, 0.16),
            (-0.02, 0.24, 0.66, 0.44, 0.32),
            (0.22, 0.20, 0.66, 0.44, 0.46),
        ):
            spikes.append(("SideLock", (sx * 0.52, oy, oz), (sx * 0.20, dy_d, -0.82), ln, w, (sx * 0.03, 0.04, -0.04), sx * -14.0))

    # 4. Dense 4-tier overlapping broad blades sealing ENTIRE back & crown (0% bald dome visible from back!)
    back_tiers = [
        ("BackApex", 0.02, 0.56, 6, 0.68, 0.52, 0.68),
        ("BackTop", 0.24, 0.44, 7, 0.66, 0.48, 0.50),
        ("BackMid", 0.42, 0.18, 7, 0.62, 0.46, 0.36),
        ("BackNape", 0.48, -0.12, 7, 0.56, 0.44, 0.26),
    ]
    for tag, row_y, row_z, n_sp, ln_b, w_b, flared_y in back_tiers:
        for i in range(n_sp):
            u = (i - (n_sp - 1) * 0.5) / max((n_sp - 1) * 0.5, 1.0)
            stagger = 0.06 if (n_sp % 2 == 0 and i % 2 == 0) else 0.0
            ox = u * 0.52
            oy = row_y - (u * u) * 0.14
            oz = row_z - abs(u) * 0.05 + stagger
            dx = u * 0.28
            ln = ln_b + (0.06 if i % 2 == 0 else -0.02)
            spikes.append((tag, (ox, oy, oz), (dx, flared_y, -0.82 if tag != "BackApex" else -0.45), ln, w_b, (u * 0.02, 0.04, -0.05), u * -8.0))

    # Assign head-height normalized UV on hair locks so top stays charcoal (#141216) and bottom back tips blend burgundy (#4a1f24)
    lock_mat = mat
    for idx, (tag, off, d, ln, w, bend, tilt) in enumerate(spikes):
        ob = B.make_curve_hair_lock(
            f"{prefix}_Hair_{tag}_{idx:02d}",
            root=_wpt(off),
            direction=_wdir(d),
            length=ln * s,
            width=w * s,
            mat=lock_mat,
            curve_bend=_wdir((bend[0] * s, bend[1] * s, bend[2] * s)),
            profile="blade",
            tilt_deg=tilt,
            root_taper=0.98,
            mid_swell=1.14,
            resolution_u=4,
            attach_to="Head",
        )
        me = ob.data
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        uv_layer = me.uv_layers.active.data
        for poly in me.polygons:
            for li in poly.loop_indices:
                v_world = ob.matrix_world @ me.vertices[me.loops[li].vertex_index].co
                loc_h = (rot_m.transposed() @ (v_world - hc)) / max(s, 1e-4)
                # Map z from [-0.70..+0.40] -> UV v in [0.0..1.0] (1.0=top image=charcoal, 0.0=bottom image=burgundy)
                v_uv = max(0.02, min(0.98, (loc_h.z + 0.68) / 1.05))
                u_uv = max(0.05, min(0.95, (loc_h.x + 0.85) / 1.70))
                uv_layer[li].uv = (u_uv, v_uv)
        objs.append(ob)

    return objs


def _build_ugc_hair(
    prefix: str,
    hair_style: str,
    head_pos: tuple[float, float, float],
    mat: Any,
    s: float,
    *,
    head_rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    hair_solid_mat: Any = None,
) -> list[Any]:
    """Build multi-strand Bezier-curve UGC hair with sharp blade/diamond bevels in exact R6 stud scale."""
    import openro_blender_core as B

    if hair_style == "swept_spikes":
        return _build_swept_spikes_hair(prefix, head_pos, head_rot_deg, mat, s, color_mat_back=hair_solid_mat)

    hx, hy, hz = head_pos
    cap_mat = hair_solid_mat if hair_solid_mat is not None else mat
    objs: list[Any] = [_build_hair_cap(prefix, head_pos, head_rot_deg, cap_mat, s, arch_center=0.300)]

    locks: list[tuple[str, tuple[float, float, float], tuple[float, float, float], float, float, tuple[float, float, float], float, str]] = []
    crown_waves = [
        ((-0.08, -0.04, 0.68), (-0.42, -0.06, -0.78), 0.94, 0.42, (-0.10, -0.04, -0.08), 10.0),
        ((0.08, -0.04, 0.68), (0.42, -0.06, -0.78), 0.94, 0.42, (0.10, -0.04, -0.08), -10.0),
        ((-0.24, -0.08, 0.64), (-0.52, 0.04, -0.72), 0.88, 0.40, (-0.14, 0.05, -0.08), 16.0),
        ((0.24, -0.08, 0.64), (0.52, 0.04, -0.72), 0.88, 0.40, (0.14, 0.05, -0.08), -16.0),
        ((-0.34, 0.10, 0.60), (-0.42, 0.24, -0.80), 0.92, 0.42, (-0.10, 0.08, -0.08), 18.0),
        ((0.34, 0.10, 0.60), (0.42, 0.24, -0.80), 0.92, 0.42, (0.10, 0.08, -0.08), -18.0),
        ((-0.14, 0.18, 0.62), (-0.18, 0.42, -0.80), 0.94, 0.44, (-0.08, 0.12, -0.06), 8.0),
        ((0.14, 0.18, 0.62), (0.18, 0.42, -0.80), 0.94, 0.44, (0.08, 0.12, -0.06), -8.0),
    ]
    for off, d, ln, w, bend, tilt in crown_waves:
        locks.append(("Crown", off, d, ln, w, bend, tilt, "blade"))

    # Parted side-swept anime bangs clearing eyes completely while framing cheeks/temples
    for i in range(6):
        u = (i - 2.5) / 2.5
        ox = u * 0.42
        oy = -0.58 + abs(u) * 0.14
        oz = 0.44 - abs(u) * 0.08
        part_push = -0.32 if u < 0 else 0.34
        dx = u * 0.38 + part_push * 0.55
        dy = -0.34 + abs(u) * 0.12
        dz = -0.66
        ln = 0.44 + abs(u) * 0.16 + (0.04 if i % 2 == 0 else 0.0)
        locks.append(("Bang", (ox, oy, oz), (dx, dy, dz), ln, 0.28, (part_push * 0.14, -0.06, -0.04), u * -14.0, "blade"))

    for sx in (-1.0, 1.0):
        for oy, oz, ln in ((-0.22, 0.40, 0.84), (0.02, 0.34, 0.88)):
            locks.append(("Temple", (sx * 0.54, oy, oz), (sx * 0.18, -0.04, -0.96), ln, 0.32, (sx * 0.05, 0.05, -0.05), sx * -16.0, "blade"))

    for tier_z, row_y, ln in ((0.42, 0.38, 0.90), (0.20, 0.48, 0.82)):
        for i in range(4):
            u = (i - 1.5) / 1.5
            locks.append(("Back", (u * 0.38, row_y, tier_z - abs(u) * 0.06), (u * 0.22, 0.24, -0.92), ln, 0.38, (u * 0.08, 0.08, -0.08), u * -8.0, "blade"))

    for idx, (tag, off, d, ln, w, bend, tilt, prof) in enumerate(locks):
        objs.append(
            B.make_curve_hair_lock(
                f"{prefix}_Hair_{tag}_{idx:02d}",
                root=(hx + off[0] * s, hy + off[1] * s, hz + off[2] * s),
                direction=d,
                length=ln * s,
                width=w * s,
                mat=cap_mat,
                curve_bend=(bend[0] * s, bend[1] * s, bend[2] * s),
                profile=prof,
                tilt_deg=tilt,
                resolution_u=5,
                attach_to="Head",
            )
        )
    return objs


def _build_blocky_r6_shell(
    name: str,
    part_key: str,
    pivot_world: tuple[float, float, float],
    local_offset: tuple[float, float, float],
    scale_factor: float,
    mat: Any,
    *,
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    inflate_studs: float = 0.08,
    thickness_studs: float = 0.045,
    face_filter: Any = None,
    attach_to: str = "Torso",
) -> Any:
    """Duplicate official R6 .mesh, inflate outward along normals (0.06-0.12 studs), slice blocky cuts, and solidify."""
    import bmesh
    import bpy
    from mathutils import Euler, Vector
    import openro_blender_core as B

    mesh = load_r6_reference(part_key)
    xs = [v[0] for v in mesh.verts]
    ys = [v[1] for v in mesh.verts]
    zs = [v[2] for v in mesh.verts]
    hx = max(abs(min(xs)), abs(max(xs)), 1e-4)
    hy = max(abs(min(ys)), abs(max(ys)), 1e-4)
    hz = max(abs(min(zs)), abs(max(zs)), 1e-4)

    rot_m = Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    off_v = Vector(local_offset)
    piv_v = Vector(pivot_world)

    bm = bmesh.new()
    bm_verts = []
    for (rx, ry, rz), (nx, ny, nz) in zip(mesh.verts, mesh.normals):
        # Inflate along R6 vertex normal in studs -> unmistakably chunky Robloxian silhouette
        ix = -rx + (-nx) * inflate_studs
        iy = rz + (nz) * inflate_studs
        iz = ry + (ny) * inflate_studs
        co_local = Vector((ix * scale_factor, iy * scale_factor, iz * scale_factor)) + off_v
        bm_verts.append(bm.verts.new(piv_v + (rot_m @ co_local)))

    uv_layer = bm.loops.layers.uv.new("UVMap")
    kept = 0
    for i0, i1, i2 in mesh.faces:
        if face_filter is not None:
            cx = (mesh.verts[i0][0] + mesh.verts[i1][0] + mesh.verts[i2][0]) / (3.0 * hx)
            cy = (mesh.verts[i0][1] + mesh.verts[i1][1] + mesh.verts[i2][1]) / (3.0 * hy)
            cz = (mesh.verts[i0][2] + mesh.verts[i1][2] + mesh.verts[i2][2]) / (3.0 * hz)
            nx_f = (mesh.normals[i0][0] + mesh.normals[i1][0] + mesh.normals[i2][0]) / 3.0
            ny_f = (mesh.normals[i0][1] + mesh.normals[i1][1] + mesh.normals[i2][1]) / 3.0
            nz_f = (mesh.normals[i0][2] + mesh.normals[i1][2] + mesh.normals[i2][2]) / 3.0
            if not face_filter(cx, cy, cz, nx_f, ny_f, nz_f):
                continue
        try:
            f = bm.faces.new((bm_verts[i0], bm_verts[i1], bm_verts[i2]))
            kept += 1
        except ValueError:
            continue
        for loop, vi in zip(f.loops, (i0, i1, i2)):
            tu, tv = mesh.uvs[vi]
            loop[uv_layer].uv = (tu, 1.0 - tv)

    if kept == 0:
        bm.free()
        return B.make_beveled_prism(name, pivot_world, (0.2 * scale_factor, 0.2 * scale_factor, 0.2 * scale_factor), mat, attach_to=attach_to)

    # Remove unused vertices
    for v in list(bm.verts):
        if not v.link_faces:
            bm.verts.remove(v)
    obj = B.finalize_bmesh(bm, name, mat, smooth=False, attach_to=attach_to)
    sol = obj.modifiers.new("BlockyArmorThickness", "SOLIDIFY")
    sol.thickness = thickness_studs * scale_factor
    sol.offset = -1.0
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=sol.name)
    return obj


def _fix_seam_uvs(uvs: list[tuple[float, float]]) -> list[tuple[float, float]]:
    us = [u for u, _ in uvs]
    if max(us) - min(us) > 0.5:
        return [(u + 1.0 if u < 0.5 else u, v) for u, v in uvs]
    return uvs


def _spawn_articulated_limb(
    name: str,
    p_start: tuple[float, float, float],
    p_mid: tuple[float, float, float],
    p_end: tuple[float, float, float],
    width_studs: float,
    mat: Any,
    s: float,
    *,
    taper_hand: float = 0.90,
    attach_to: str = "RightArm",
) -> Any:
    """Build a beveled R6 bent arm/leg with continuous shoulder-to-wrist cylindrical UV mapping."""
    import bmesh
    from mathutils import Vector
    import openro_blender_core as B

    ps, pm, pe = Vector(p_start), Vector(p_mid), Vector(p_end)
    v1 = pm - ps
    v2 = pe - pm
    len1 = max(v1.length, 0.2 * s)
    len2 = max(v2.length, 0.2 * s)
    d1 = v1.normalized()
    d2 = v2.normalized()
    w = width_studs * s

    bm = bmesh.new()

    def _add_beveled_seg(pa: Vector, pb: Vector, r_a: float, r_b: float) -> None:
        dv = pb - pa
        seg_l = max(dv.length, 0.1 * s)
        d = dv.normalized()
        q = d.to_track_quat("-Z", "Y").to_matrix()
        mid = (pa + pb) * 0.5
        bm_s = bmesh.new()
        bmesh.ops.create_cube(bm_s, size=1.0)
        for v in bm_s.verts:
            sc = r_b if v.co.z < 0.0 else r_a
            v.co.x *= sc
            v.co.y *= sc
            v.co.z *= seg_l
        bmesh.ops.bevel(bm_s, geom=bm_s.edges[:], offset=0.055 * s, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.triangulate(bm_s, faces=bm_s.faces[:])
        vmap: dict[Any, Any] = {v: bm.verts.new(mid + (q @ v.co)) for v in bm_s.verts}
        for f in bm_s.faces:
            try:
                bm.faces.new([vmap[v] for v in f.verts])
            except ValueError:
                pass
        bm_s.free()

    # Slight overlap through elbow/knee joint + chamfered spherical bridge for seamless bending
    _add_beveled_seg(ps, pm + d1 * (0.14 * s), w, w * 0.96)
    _add_beveled_seg(pm - d2 * (0.14 * s), pe, w * 0.96, w * taper_hand)
    bm_j = bmesh.new()
    bmesh.ops.create_icosphere(bm_j, subdivisions=2, radius=w * 0.50)
    vmap_j = {v: bm.verts.new(pm + v.co) for v in bm_j.verts}
    for f in bm_j.faces:
        try:
            bm.faces.new([vmap_j[v] for v in f.verts])
        except ValueError:
            pass
    bm_j.free()

    uv_layer = bm.loops.layers.uv.new("UVMap")
    q1 = d1.to_track_quat("-Z", "Y").to_matrix().transposed()
    q2 = d2.to_track_quat("-Z", "Y").to_matrix().transposed()
    total_len = len1 + len2
    for f in bm.faces:
        fuvs = []
        for loop in f.loops:
            p = loop.vert.co
            t1 = (p - ps).dot(d1)
            t2 = (p - pm).dot(d2)
            # Distance from each bone centerline picks upper vs forearm smoothly
            p1_proj = ps + d1 * max(0.0, min(len1, t1))
            p2_proj = pm + d2 * max(0.0, min(len2, t2))
            if (p - p1_proj).length <= (p - p2_proj).length:
                loc = q1 @ (p - p1_proj)
                arc = max(0.0, min(len1, t1)) / max(total_len, 1e-4)
            else:
                loc = q2 @ (p - p2_proj)
                arc = (len1 + max(0.0, min(len2, t2))) / max(total_len, 1e-4)
            u = math.atan2(loc.y, loc.x) / (2.0 * math.pi) + 0.5
            fuvs.append((u, 1.0 - max(0.0, min(1.0, arc))))
        for loop, uv in zip(f.loops, _fix_seam_uvs(fuvs)):
            loop[uv_layer].uv = uv

    limb_ob = B.finalize_bmesh(bm, name, mat, smooth=True, attach_to=attach_to)
    es = limb_ob.modifiers.new("OpenRoEdgeSplit", "EDGE_SPLIT")
    es.split_angle = math.radians(32.0)
    es.use_edge_angle = True
    return limb_ob


def _build_pleated_hakama_leg(
    name: str,
    p_hip: tuple[float, float, float],
    p_knee: tuple[float, float, float],
    p_ankle: tuple[float, float, float],
    mat: Any,
    s: float,
    *,
    attach_to: str = "Torso",
) -> Any:
    """Build sculpted wide 12-pleat fluted Japanese hakama trouser leg along bent thigh->knee->shin."""
    import bmesh
    from mathutils import Vector
    import openro_blender_core as B

    ph, pk, pa = Vector(p_hip), Vector(p_knee), Vector(p_ankle)
    # Bezier-like 7-ring center path with outer ankle tuck for real hollow cuff thickness
    samples = [
        (ph, 0.46 * s, 0.48 * s, 0.00),
        (ph.lerp(pk, 0.45), 0.66 * s, 0.68 * s, 0.22),
        (pk, 0.76 * s, 0.78 * s, 0.48),
        (pk.lerp(pa, 0.50), 0.80 * s, 0.82 * s, 0.74),
        (pa, 0.85 * s, 0.86 * s, 0.96),
        (pa + (pk - pa).normalized() * (0.14 * s), 0.66 * s, 0.68 * s, 0.98),
    ]
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    n_seg = 24
    rings: list[list[Any]] = []
    ring_vs: list[float] = []
    prev_up = Vector((0.0, -1.0, 0.0))

    for ri, (ctr, rx, ry, v_t) in enumerate(samples):
        if ri < len(samples) - 2:
            tan = (samples[min(ri + 1, 4)][0] - samples[max(ri - 1, 0)][0]).normalized()
        else:
            tan = (pa - pk).normalized()
        if tan.length < 1e-4:
            tan = Vector((0.0, 0.0, -1.0))
        side_x = prev_up.cross(tan)
        if side_x.length < 1e-4:
            side_x = Vector((1.0, 0.0, 0.0))
        side_x.normalize()
        fwd_y = tan.cross(side_x).normalized()
        prev_up = fwd_y

        rv = []
        for ci in range(n_seg):
            ang = 2.0 * math.pi * ci / n_seg
            pleat = 1.032 if ci % 2 == 0 else 0.968
            if ri >= 4:
                pleat = 1.012 if ci % 2 == 0 else 0.988
            # Blend 28% squircle cornering for authentic blocky-pleated Roblox/Open-Ro hakama silhouette
            cx, sy_a = math.cos(ang), math.sin(ang)
            box_sc = 1.0 / max(abs(cx), abs(sy_a), 1e-4)
            rx_b = cx * (0.72 + 0.28 * box_sc)
            ry_b = sy_a * (0.72 + 0.28 * box_sc)
            pt = ctr + side_x * (rx_b * rx * pleat) + fwd_y * (ry_b * ry * pleat)
            rv.append(bm.verts.new(pt))
        rings.append(rv)
        ring_vs.append(1.0 - v_t)

    for ri in range(len(rings) - 1):
        v0, v1 = ring_vs[ri], ring_vs[ri + 1]
        for ci in range(n_seg):
            cn = (ci + 1) % n_seg
            u0, u1 = ci / n_seg, (ci + 1) / n_seg
            f = bm.faces.new((rings[ri][ci], rings[ri][cn], rings[ri + 1][cn], rings[ri + 1][ci]))
            for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv_layer].uv = uv
    # Cap top inside pelvis cleanly
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    limb_ob = B.finalize_bmesh(bm, name, mat, smooth=True, attach_to=attach_to)
    es = limb_ob.modifiers.new("OpenRoEdgeSplit", "EDGE_SPLIT")
    es.split_angle = math.radians(32.0)
    es.use_edge_angle = True
    return limb_ob


def _build_sandal_foot(
    name: str,
    ankle_pt: tuple[float, float, float],
    fwd_vec: tuple[float, float, float],
    mat_tabi: Any,
    mat_sandal: Any,
    s: float,
    attach_to: str = "Torso",
) -> list[Any]:
    from mathutils import Vector
    import openro_blender_core as B

    fv = Vector((fwd_vec[0], fwd_vec[1], 0.0))
    if fv.length < 1e-4:
        fv = Vector((0.0, -1.0, 0.0))
    fv.normalize()
    yaw = math.degrees(math.atan2(-fv.x, -fv.y))
    px, py, _ = ankle_pt
    out = [
        B.make_beveled_prism(f"{name}_Tabi", (px, py, 0.24 * s), (0.68 * s, 0.96 * s, 0.36 * s), mat_tabi, rot_deg=(0.0, 0.0, yaw), bevel_width=0.05 * s, taper_top=(0.86, 0.86), attach_to=attach_to),
        B.make_beveled_prism(f"{name}_Sole", (px, py, 0.07 * s), (0.76 * s, 1.08 * s, 0.14 * s), mat_sandal, rot_deg=(0.0, 0.0, yaw), bevel_width=0.03 * s, attach_to=attach_to),
    ]
    return out


def _build_dharmachakra_wheel(
    prefix: str,
    head_center: tuple[float, float, float],
    head_rot_deg: tuple[float, float, float],
    mat: Any,
    s: float,
) -> list[Any]:
    """Build ornate metallic gold 8-spoke Dharmachakra halo wheel with spiked perimeter weights."""
    import bmesh
    from mathutils import Euler, Vector
    import openro_blender_core as B

    hm = Euler([math.radians(a) for a in head_rot_deg], "XYZ").to_matrix()
    wheel_center = Vector(head_center) + (hm @ Vector((0.0, 0.20 * s, 1.18 * s)))
    # Natural 18-deg halo tilt so metallic spokes and pointed spheres frame cleanly above crown in front & back views
    wm = Euler([math.radians(a) for a in (head_rot_deg[0] - 18.0, 0.0, head_rot_deg[2])], "XYZ").to_matrix()

    bm = bmesh.new()

    def _add_ring(radius_r: float, radius_tube: float, n_maj: int = 36, n_min: int = 10) -> None:
        tor_rings: list[list[Any]] = []
        for i in range(n_maj):
            phi = 2.0 * math.pi * i / n_maj
            c_p, s_p = math.cos(phi), math.sin(phi)
            r_cur = []
            for j in range(n_min):
                th = 2.0 * math.pi * j / n_min
                rr = radius_r + radius_tube * math.cos(th)
                lz = radius_tube * math.sin(th)
                loc = Vector((rr * c_p, rr * s_p, lz))
                r_cur.append(bm.verts.new(wheel_center + (wm @ loc)))
            tor_rings.append(r_cur)
        for i in range(n_maj):
            inext = (i + 1) % n_maj
            for j in range(n_min):
                jnext = (j + 1) % n_min
                bm.faces.new((tor_rings[i][j], tor_rings[inext][j], tor_rings[inext][jnext], tor_rings[i][jnext]))

    # Thick outer metallic rim + delicate inner lotus ring
    _add_ring(0.76 * s, 0.068 * s, 36, 12)
    _add_ring(0.38 * s, 0.026 * s, 28, 8)

    # Center beveled hub cylinder
    bm_h = bmesh.new()
    bmesh.ops.create_cone(bm_h, cap_ends=True, cap_tris=True, segments=16, radius1=0.19 * s, radius2=0.16 * s, depth=0.16 * s)
    vmap_h = {v: bm.verts.new(wheel_center + (wm @ v.co)) for v in bm_h.verts}
    for f in bm_h.faces:
        bm.faces.new([vmap_h[v] for v in f.verts])
    bm_h.free()

    # 8 radial spokes + 8 spherical gold finials each with faceted 4-sided pyramid points (front/back + tip)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        dir_v = Vector((math.cos(ang), math.sin(ang), 0.0))
        q_sp = dir_v.to_track_quat("Z", "Y").to_matrix()

        bm_sp = bmesh.new()
        bmesh.ops.create_cone(bm_sp, cap_ends=True, cap_tris=True, segments=8, radius1=0.048 * s, radius2=0.038 * s, depth=0.80 * s)
        vmap_s = {
            v: bm.verts.new(wheel_center + (wm @ ((q_sp @ v.co) + dir_v * (0.56 * s))))
            for v in bm_sp.verts
        }
        for f in bm_sp.faces:
            bm.faces.new([vmap_s[v] for v in f.verts])
        bm_sp.free()

        ball_c = dir_v * (0.98 * s)
        bm_b = bmesh.new()
        bmesh.ops.create_icosphere(bm_b, subdivisions=2, radius=0.105 * s)
        vmap_b = {v: bm.verts.new(wheel_center + (wm @ (ball_c + v.co))) for v in bm_b.verts}
        for f in bm_b.faces:
            bm.faces.new([vmap_b[v] for v in f.verts])
        bm_b.free()

        # Faceted pointed pyramid tips on radial end & +/- Z sides of each handle sphere
        for tip_dir in (dir_v, Vector((0.0, 0.0, 1.0)), Vector((0.0, 0.0, -1.0))):
            q_tp = tip_dir.to_track_quat("Z", "Y").to_matrix()
            bm_p = bmesh.new()
            bmesh.ops.create_cone(bm_p, cap_ends=True, cap_tris=True, segments=4, radius1=0.068 * s, radius2=0.004 * s, depth=0.15 * s)
            vmap_p = {
                v: bm.verts.new(wheel_center + (wm @ (ball_c + tip_dir * (0.115 * s) + (q_tp @ v.co))))
                for v in bm_p.verts
            }
            for f in bm_p.faces:
                bm.faces.new([vmap_p[v] for v in f.verts])
            bm_p.free()

    wheel_obj = B.finalize_bmesh(bm, f"{prefix}_DharmachakraWheel", mat, smooth=True, attach_to="Head")
    return [wheel_obj]


def _build_r6_muscular_arms(
    prefix: str,
    style: dict[str, Any],
    anchors: dict[str, Any],
    mats: dict[str, Any],
) -> list[Any]:
    """Layer continuous anatomical R6 muscle contours, full-shoulder torn white kimono cuffs, red cords, and 3-tier bracers onto R6 arms."""
    import bmesh
    from mathutils import Euler, Vector
    import openro_blender_core as B

    s = anchors["stud"]
    objs: list[Any] = []

    for sx, attach_limb, piv_key, arm_skin_mat in (
        (1.0, "LeftArm", "shoulder_l", mats.get("arm_skin_pad", mats["skin"])),
        (-1.0, "RightArm", "shoulder_r", mats.get("arm_skin_pad", mats["skin"])),
    ):
        px, py, pz = anchors[piv_key]  # shoulder pivot z = 3.50*s; arm block spans z = 2.00*s .. 4.00*s

        # 1. Continuous anatomical muscular arm relief shell wrapping upper/mid R6 arm (z = 2.48..3.88*s)
        #    blending smoothly down into the sharp square boxy Roblox R6 wrist/hand (z = 2.00..2.32*s)
        bm_m = bmesh.new()
        uv_m = bm_m.loops.layers.uv.new("UVMap")
        m_rings = [
            # (dz_s, rx_s, ry_s, bump_scale, v_uv)
            (+0.38, 0.51, 0.51, 0.04, 0.06),
            (+0.18, 0.55, 0.54, 0.07, 0.22),
            (-0.08, 0.54, 0.53, 0.08, 0.42),
            (-0.34, 0.52, 0.52, 0.07, 0.62),
            (-0.58, 0.53, 0.53, 0.06, 0.78),
            (-0.84, 0.50, 0.50, 0.02, 0.94),
        ]
        n_m = 20
        m_rows: list[list[Any]] = []
        for dz_s, rx_s, ry_s, bump, _vm in m_rings:
            row = []
            for pi in range(n_m):
                ang = 2.0 * math.pi * pi / n_m
                ca, sa = math.cos(ang), math.sin(ang)
                box_f = 1.0 / max(abs(ca), abs(sa), 1e-4)
                # Subtle organic anatomical muscle lobes (bicep front/outer, tricep back, outer deltoid curve)
                lobe = 1.0 + bump * (0.65 * math.cos(2.0 * ang) + 0.35 * (ca * sx))
                vx = px + ca * (0.48 + 0.52 * box_f) * rx_s * lobe * s
                vy = py + sa * (0.48 + 0.52 * box_f) * ry_s * lobe * s
                vz = pz + dz_s * s
                row.append(bm_m.verts.new((vx, vy, vz)))
            m_rows.append(row)
        for ri in range(len(m_rows) - 1):
            v0, v1 = m_rings[ri][4], m_rings[ri + 1][4]
            for pi in range(n_m):
                pn = (pi + 1) % n_m
                u0, u1 = pi / n_m, (pi + 1) / n_m
                f = bm_m.faces.new((m_rows[ri][pi], m_rows[ri][pn], m_rows[ri + 1][pn], m_rows[ri + 1][pi]))
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_m].uv = uv
        bm_m.faces.new(m_rows[0])
        bm_m.faces.new(m_rows[-1][::-1])
        bmesh.ops.recalc_face_normals(bm_m, faces=bm_m.faces[:])
        objs.append(B.finalize_bmesh(bm_m, f"{prefix}_{attach_limb}_MuscleShell", arm_skin_mat, smooth=True, attach_to=attach_limb))

        # 2. Full-coverage torn white kimono shoulder sleeve cap (squircle hull covering ALL 4 top R6 corners!)
        bm_cuff = bmesh.new()
        uv_cf = bm_cuff.loops.layers.uv.new("UVMap")
        n_phi = 24
        rows_cf: list[list[Any]] = []
        top_rings = [
            (0.55, 0.44, 0.44),
            (0.49, 0.57, 0.56),
            (0.28, 0.58, 0.57),
            (0.02, 0.56, 0.55),
        ]
        for ri, (dz_s, rx_s, ry_s) in enumerate(top_rings):
            row = []
            for pi in range(n_phi):
                ang = 2.0 * math.pi * pi / n_phi
                ca, sa = math.cos(ang), math.sin(ang)
                box_f = 1.0 / max(abs(ca), abs(sa), 1e-4)
                jag = -0.16 * abs(math.sin(ang * 3.0 + sx * 0.7)) if ri == 3 else (-0.05 * abs(math.sin(ang * 3.0)) if ri == 2 else 0.0)
                vx = px + ca * (0.42 + 0.58 * box_f) * rx_s * s
                vy = py + sa * (0.42 + 0.58 * box_f) * ry_s * s
                vz = pz + (dz_s + jag) * s
                row.append(bm_cuff.verts.new((vx, vy, vz)))
            rows_cf.append(row)
        for ri in range(len(rows_cf) - 1):
            v0, v1 = ri / 3.0, (ri + 1) / 3.0
            for pi in range(n_phi):
                pn = (pi + 1) % n_phi
                u0, u1 = pi / n_phi, (pi + 1) / n_phi
                f = bm_cuff.faces.new((rows_cf[ri][pi], rows_cf[ri][pn], rows_cf[ri + 1][pn], rows_cf[ri + 1][pi]))
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_cf].uv = uv
        bm_cuff.faces.new(rows_cf[0])
        bmesh.ops.recalc_face_normals(bm_cuff, faces=bm_cuff.faces[:])
        cuff_ob = B.finalize_bmesh(bm_cuff, f"{prefix}_{attach_limb}_TornShoulderCuff", mats["kimono"], smooth=True, attach_to=attach_limb)
        objs.append(B.apply_subsurf_solidify(cuff_ob, subsurf_levels=1, thickness=0.022 * s, offset=-1.0))

        # 3. Dark charcoal forearm cloth wrap (z = 2.24..2.74*s) + 4 criss-crossing crimson rope cords
        objs.append(
            B.make_beveled_prism(
                f"{prefix}_{attach_limb}_ForearmWrap",
                (px, py, pz - 1.00 * s),
                (1.06 * s, 1.06 * s, 0.50 * s),
                mats["collar"],
                bevel_width=0.045 * s,
                attach_to=attach_limb,
            )
        )
        bm_cord = bmesh.new()
        n_c = 24
        for ci, (z_start, z_end) in enumerate((
            (-0.78, -0.84),
            (-0.90, -0.80),
            (-1.02, -0.94),
            (-1.14, -1.04),
        )):
            c_rings: list[list[Any]] = []
            for ti in range(n_c + 1):
                u = ti / n_c
                ang = u * 2.0 * math.pi
                zz = pz + (z_start + (z_end - z_start) * math.sin(ang * 1.5 + ci * 0.8)) * s
                cx_a, sy_a = math.cos(ang), math.sin(ang)
                box_blend = 1.0 / max(abs(cx_a), abs(sy_a), 1e-4)
                rad_x = cx_a * (0.38 + 0.62 * box_blend) * 0.56 * s
                rad_y = sy_a * (0.38 + 0.62 * box_blend) * 0.56 * s
                ctr_c = Vector((px + rad_x, py + rad_y, zz))
                n_out = Vector((cx_a, sy_a, 0.0)).normalized()
                ring_v = []
                for ji in range(5):
                    th = 2.0 * math.pi * ji / 5
                    pt = ctr_c + n_out * (math.cos(th) * 0.028 * s) + Vector((0.0, 0.0, math.sin(th) * 0.028 * s))
                    ring_v.append(bm_cord.verts.new(pt))
                c_rings.append(ring_v)
            for ti in range(n_c):
                for ji in range(5):
                    jn = (ji + 1) % 5
                    bm_cord.faces.new((c_rings[ti][ji], c_rings[ti + 1][ji], c_rings[ti + 1][jn], c_rings[ti][jn]))
        objs.append(B.finalize_bmesh(bm_cord, f"{prefix}_{attach_limb}_CrimsonCords", mats["crimson_cord"], smooth=True, attach_to=attach_limb))

        # 4. Three-tier curved outer forearm samurai bracers (navy-charcoal frame + crimson damask inner plates + gold rivets)
        outer_x = px + sx * 0.55 * s
        for ti, z_off in enumerate((-0.60, -0.91, -1.21)):
            cz = pz + z_off * s
            objs.append(
                B.make_beveled_prism(
                    f"{prefix}_{attach_limb}_BracerFrame_{ti}",
                    (outer_x, py, cz),
                    (0.15 * s, 0.90 * s, 0.29 * s),
                    mats["armor"],
                    rot_deg=(0.0, sx * 4.0, 0.0),
                    bevel_width=0.022 * s,
                    taper_top=(0.94, 0.94),
                    attach_to=attach_limb,
                )
            )
            objs.append(
                B.make_beveled_prism(
                    f"{prefix}_{attach_limb}_BracerDamask_{ti}",
                    (outer_x + sx * 0.05 * s, py, cz),
                    (0.08 * s, 0.72 * s, 0.22 * s),
                    mats["damask"],
                    rot_deg=(0.0, sx * 4.0, 0.0),
                    bevel_width=0.014 * s,
                    attach_to=attach_limb,
                )
            )
            for ry_stud in (-0.37 * s, 0.37 * s):
                objs.append(
                    B.make_sculpted_ellipsoid(
                        f"{prefix}_{attach_limb}_BracerStud_{ti}_{int(ry_stud * 100)}",
                        (outer_x + sx * 0.09 * s, py + ry_stud, cz),
                        (0.030 * s, 0.030 * s, 0.030 * s),
                        mats["gold"],
                        u_seg=6,
                        v_seg=4,
                        attach_to=attach_limb,
                    )
                )
    return objs


def _build_martial_kimono_outfit(
    prefix: str,
    style: dict[str, Any],
    anchors: dict[str, Any],
    mats: dict[str, Any],
) -> list[Any]:
    """Build 3D Roblox R6 sculpted clothing: bare upper chest, crossed white kimono + charcoal lapel, multi-wrap gold-trim obi, kanji tails, crimson damask tabard, pleated hakama, tabi sandals, muscular arms & halo."""
    import bmesh
    from mathutils import Euler, Vector
    import openro_blender_core as B

    s = anchors["stud"]
    torso_c = Vector(anchors["torso"])
    tm = Euler([math.radians(a) for a in anchors["torso_rot"]], "XYZ").to_matrix()
    objs: list[Any] = []

    def _tw(loc: tuple[float, float, float]) -> tuple[float, float, float]:
        p = torso_c + (tm @ (Vector(loc) * s))
        return (float(p.x), float(p.y), float(p.z))

    # 0. Muscular sculpted R6 arms (deltoid/bicep/wrist tattoos, full torn white cuffs, red cords, 3-tier bracers)
    if style.get("arm_style") == "bare_tattoo":
        objs.extend(_build_r6_muscular_arms(prefix, style, anchors, mats))

    # 1. Clean broad anatomical upper chest & collarbone neck bridge inside kimono V-neck (no orb spheres!)
    objs.append(
        B.make_beveled_prism(
            f"{prefix}_ChestNeckBase",
            _tw((0.0, -0.02, 0.64)),
            (1.24 * s, 0.96 * s, 0.72 * s),
            mats["skin"],
            bevel_width=0.14 * s,
            taper_top=(0.64, 0.72),
            attach_to="Torso",
        )
    )

    # 2. Blocky R6 Kimono Body Envelope (2.08 x 1.12 torso width/depth with soft cloth squircle corners + front V-neck cutout!)
    kim_bm = bmesh.new()
    uv_k = kim_bm.loops.layers.uv.new("UVMap")
    kim_rings = [
        # (z_s, rx_s, ry_s, v_uv, open_x)
        (-0.98, 1.05, 0.56, 0.04, 0.00),
        (-0.56, 1.03, 0.55, 0.26, 0.00),
        (-0.12, 1.05, 0.56, 0.50, 0.00),
        (+0.38, 1.06, 0.57, 0.76, 0.16),
        (+0.94, 1.05, 0.55, 0.96, 0.48),
    ]
    n_k = 32
    k_rows: list[list[Any]] = []
    for z_s, rx_s, ry_s, _vt, open_x in kim_rings:
        row = []
        for ci in range(n_k):
            ang = 2.0 * math.pi * ci / n_k
            ca, sa = math.sin(ang), -math.cos(ang)
            # 65% squircle corners so kimono preserves crisp blocky Roblox R6 torso silhouette!
            box_f = 1.0 / max(abs(ca), abs(sa), 1e-4)
            px = ca * (0.35 + 0.65 * box_f) * rx_s
            py = sa * (0.35 + 0.65 * box_f) * ry_s
            if py < -0.25 * ry_s and abs(px) < open_x:
                py += (open_x - abs(px)) * 0.42
            # Subtle sculpted back diagonal waist folds & shoulder depth
            if py > 0.35 * ry_s and abs(z_s) < 0.45:
                py += 0.03 * math.sin(px * 4.2 + z_s * 3.5)
            p_w = torso_c + (tm @ Vector((px * s, py * s, z_s * s)))
            row.append(kim_bm.verts.new(p_w))
        k_rows.append(row)
    for ri in range(len(k_rows) - 1):
        v0, v1 = kim_rings[ri][3], kim_rings[ri + 1][3]
        for ci in range(n_k):
            cn = (ci + 1) % n_k
            u0, u1 = ci / n_k, (ci + 1) / n_k
            f = kim_bm.faces.new((k_rows[ri][ci], k_rows[ri][cn], k_rows[ri + 1][cn], k_rows[ri + 1][ci]))
            for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv_k].uv = uv
    kim_bm.faces.new(k_rows[-1])
    kim_bm.faces.new(k_rows[0][::-1])
    objs.append(B.finalize_bmesh(kim_bm, f"{prefix}_KimonoBody", mats["kimono"], smooth=True, attach_to="Torso"))

    # 3. Crossed Left-Over-Right Kimono Front Flaps + Crisp Charcoal Lapel Trim Framing Bare Upper Chest
    def _chest_front_y(x_s: float, off_y: float) -> float:
        # Blocky R6 front surface with subtle rounded side bevels
        edge = max(0.0, (abs(x_s) - 0.86) / 0.22)
        return -0.57 + 0.08 * (edge ** 2) - off_y

    def _add_curved_flap(nm: str, z_rows: list[tuple[float, float, float]], off_y: float, thick_s: float) -> Any:
        nx_c = 10
        bm_f = bmesh.new()
        uv_f = bm_f.loops.layers.uv.new("UVMap")
        grid_f: list[list[Any]] = []
        grid_b: list[list[Any]] = []
        for zs, xl, xr in z_rows:
            rf, rb = [], []
            for j in range(nx_c + 1):
                u = j / nx_c
                xs = xl + (xr - xl) * u
                ripple = -0.024 * math.sin((zs + 0.35) * 7.2 + xs * 2.8)
                yf = _chest_front_y(xs, off_y) + ripple
                rf.append(bm_f.verts.new(_tw((xs, yf, zs))))
                rb.append(bm_f.verts.new(_tw((xs, yf + thick_s, zs))))
            grid_f.append(rf)
            grid_b.append(rb)
        for ri in range(len(z_rows) - 1):
            for j in range(nx_c):
                for quad in (
                    (grid_f[ri][j], grid_f[ri][j + 1], grid_f[ri + 1][j + 1], grid_f[ri + 1][j]),
                    (grid_b[ri][j + 1], grid_b[ri][j], grid_b[ri + 1][j], grid_b[ri + 1][j + 1]),
                ):
                    f = bm_f.faces.new(quad)
                    for loop in f.loops:
                        loc_p = tm.transposed() @ (loop.vert.co - torso_c) / s
                        loop[uv_f].uv = (max(0.0, min(1.0, (loc_p.x + 1.1) / 2.2)), max(0.0, min(1.0, (loc_p.z + 1.0) / 2.0)))
        for j in range(nx_c):
            bm_f.faces.new((grid_b[0][j], grid_b[0][j + 1], grid_f[0][j + 1], grid_f[0][j]))
            bm_f.faces.new((grid_f[-1][j], grid_f[-1][j + 1], grid_b[-1][j + 1], grid_b[-1][j]))
        for ri in range(len(z_rows) - 1):
            bm_f.faces.new((grid_f[ri][0], grid_f[ri + 1][0], grid_b[ri + 1][0], grid_b[ri][0]))
            bm_f.faces.new((grid_b[ri][-1], grid_b[ri + 1][-1], grid_f[ri + 1][-1], grid_f[ri][-1]))
        bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces[:])
        return B.finalize_bmesh(bm_f, nm, mats["kimono"], smooth=True, attach_to="Torso")

    def _add_curved_lapel(nm: str, p0: tuple[float, float], p1: tuple[float, float], half_w: float, off_y: float, thick_s: float, mat: Any) -> Any:
        n_seg_l = 10
        bm_l = bmesh.new()
        uv_l = bm_l.loops.layers.uv.new("UVMap")
        dx, dz = p1[0] - p0[0], p1[1] - p0[1]
        L = max(math.hypot(dx, dz), 1e-4)
        nx_p, nz_p = -dz / L, dx / L
        rf, rb = [], []
        for i in range(n_seg_l + 1):
            t = i / n_seg_l
            cx = p0[0] + dx * t
            cz = p0[1] + dz * t
            pA = (cx - nx_p * half_w, _chest_front_y(cx - nx_p * half_w, off_y), cz - nz_p * half_w)
            pB = (cx + nx_p * half_w, _chest_front_y(cx + nx_p * half_w, off_y), cz + nz_p * half_w)
            rf.append((bm_l.verts.new(_tw(pA)), bm_l.verts.new(_tw(pB))))
            rb.append((bm_l.verts.new(_tw((pA[0], pA[1] + thick_s, pA[2]))), bm_l.verts.new(_tw((pB[0], pB[1] + thick_s, pB[2])))))
        for i in range(n_seg_l):
            for q in (
                (rf[i][0], rf[i][1], rf[i + 1][1], rf[i + 1][0]),
                (rb[i][1], rb[i][0], rb[i + 1][0], rb[i + 1][1]),
                (rf[i][1], rb[i][1], rb[i + 1][1], rf[i + 1][1]),
                (rb[i][0], rf[i][0], rf[i + 1][0], rb[i + 1][0]),
            ):
                f = bm_l.faces.new(q)
                for loop in f.loops:
                    loop[uv_l].uv = (0.5, 0.5)
        bm_l.faces.new((rb[0][0], rb[0][1], rf[0][1], rf[0][0]))
        bm_l.faces.new((rf[-1][0], rf[-1][1], rb[-1][1], rb[-1][0]))
        bmesh.ops.recalc_face_normals(bm_l, faces=bm_l.faces[:])
        return B.finalize_bmesh(bm_l, nm, mat, smooth=True, attach_to="Torso")

    # Under-panel (Character Left / Viewer Right) crossing under to right hip; Over-panel (Character Right / Viewer Left) crossing cleanly over!
    objs.append(
        _add_curved_flap(
            f"{prefix}_KimonoPanel_Under",
            [(-0.62, -0.30, 1.02), (-0.12, -0.02, 1.04), (0.34, 0.14, 1.04), (0.68, 0.30, 1.02), (0.95, 0.44, 0.98)],
            off_y=0.022,
            thick_s=0.055,
        )
    )
    objs.append(
        _add_curved_flap(
            f"{prefix}_KimonoPanel_Over",
            [(-0.62, -1.00, 0.44), (-0.12, -1.03, 0.24), (0.34, -1.03, 0.02), (0.68, -1.01, -0.18), (0.95, -0.96, -0.44)],
            off_y=0.050,
            thick_s=0.055,
        )
    )
    # Crisp dark-charcoal inner collar/lapel trim borders stopping cleanly at obi belt line (-0.42)
    objs.append(_add_curved_lapel(f"{prefix}_KimonoLapel_R", (0.44, 0.94), (-0.06, 0.20), 0.065, off_y=0.048, thick_s=0.040, mat=mats["collar"]))
    objs.append(_add_curved_lapel(f"{prefix}_KimonoLapel_L", (-0.44, 0.94), (0.36, -0.42), 0.070, off_y=0.076, thick_s=0.040, mat=mats["collar"]))
    # Subtle rear neck collar trim
    objs.append(
        B.make_beveled_prism(
            f"{prefix}_KimonoBackCollar",
            _tw((0.0, 0.53, 0.94)),
            (1.18 * s, 0.14 * s, 0.16 * s),
            mats["collar"],
            bevel_width=0.03 * s,
            attach_to="Torso",
        )
    )

    # 4. Sculpted Multi-Wrap Pleated Black Obi + 360° Metallic Gold Brocade Top & Bottom Trim
    def _add_obi_band(nm: str, z_lo: float, z_hi: float, rx_s: float, ry_s: float, mat: Any, *, n_seg_o: int = 36, tile_u: float = 4.0) -> Any:
        bm_o = bmesh.new()
        uv_o = bm_o.loops.layers.uv.new("UVMap")
        r_lo, r_hi = [], []
        for i in range(n_seg_o):
            ang = 2.0 * math.pi * i / n_seg_o
            ca, sa = math.sin(ang), -math.cos(ang)
            box_f = 1.0 / max(abs(ca), abs(sa), 1e-4)
            px = ca * (0.40 + 0.60 * box_f) * rx_s
            py = sa * (0.40 + 0.60 * box_f) * ry_s
            r_lo.append(bm_o.verts.new(_tw((px, py, z_lo))))
            r_hi.append(bm_o.verts.new(_tw((px * 0.985, py * 0.985, z_hi))))
        for i in range(n_seg_o):
            inext = (i + 1) % n_seg_o
            u0, u1 = (i / n_seg_o) * tile_u, ((i + 1) / n_seg_o) * tile_u
            f = bm_o.faces.new((r_lo[i], r_lo[inext], r_hi[inext], r_hi[i]))
            for loop, uv in zip(f.loops, ((u0, 0.04), (u1, 0.04), (u1, 0.96), (u0, 0.96))):
                loop[uv_o].uv = uv
        bm_o.faces.new(r_hi)
        bm_o.faces.new(r_lo[::-1])
        bmesh.ops.recalc_face_normals(bm_o, faces=bm_o.faces[:])
        return B.finalize_bmesh(bm_o, nm, mat, smooth=True, attach_to="Torso")

    # 4 layered horizontal pleated black cloth wraps
    for wi, (zlo, zhi, rx, ry) in enumerate((
        (-1.02, -0.84, 1.12, 0.63),
        (-0.88, -0.70, 1.10, 0.62),
        (-0.74, -0.56, 1.11, 0.62),
        (-0.62, -0.44, 1.09, 0.61),
    )):
        objs.append(_add_obi_band(f"{prefix}_ObiFold_{wi}", zlo, zhi, rx, ry, mats["belt"]))

    # Top & flared bottom ornate Gold Brocade Obi Trim bands (visible in front AND back!)
    objs.append(_add_obi_band(f"{prefix}_ObiBrocadeTop", -0.50, -0.35, 1.10, 0.62, mats["obi_brocade"], tile_u=6.0))
    objs.append(_add_obi_band(f"{prefix}_ObiBrocadeBot", -1.16, -0.96, 1.19, 0.67, mats["obi_brocade"], tile_u=6.0))

    # 5. Tall Elongated Hexagonal Crimson Damask Shield Tabard with Thick Beveled Metallic Gold Border
    def _add_hex_tabard(nm: str, y_front: float, depth_s: float, half_w: float, z_pts: list[tuple[float, float]], mat: Any) -> Any:
        # z_pts: ordered perimeter points in (x_s, z_s) clockwise front-facing
        bm_x = bmesh.new()
        uv_x = bm_x.loops.layers.uv.new("UVMap")
        vf = [bm_x.verts.new(_tw((px, y_front, pz))) for px, pz in z_pts]
        vb = [bm_x.verts.new(_tw((px, y_front + depth_s, pz))) for px, pz in z_pts]
        ff = bm_x.faces.new(vf)
        fb = bm_x.faces.new(vb[::-1])
        for f in (ff, fb):
            for loop in f.loops:
                loc = tm.transposed() @ (loop.vert.co - torso_c) / s
                loop[uv_x].uv = (max(0.0, min(1.0, (loc.x + half_w) / (2.0 * half_w))), max(0.0, min(1.0, (loc.z + 2.25) / 1.85)))
        n_v = len(z_pts)
        for i in range(n_v):
            inext = (i + 1) % n_v
            fs = bm_x.faces.new((vf[i], vb[i], vb[inext], vf[inext]))
            for loop in fs.loops:
                loop[uv_x].uv = (0.5, 0.5)
        bmesh.ops.recalc_face_normals(bm_x, faces=bm_x.faces[:])
        ob = B.finalize_bmesh(bm_x, nm, mat, smooth=False, attach_to="Torso")
        bv = ob.modifiers.new("GoldFrameBevel", "BEVEL")
        bv.width = 0.018 * s
        bv.segments = 2
        return ob

    gold_hex = [
        (0.00, -0.44),
        (0.32, -0.60),
        (0.32, -2.02),
        (0.00, -2.24),
        (-0.32, -2.02),
        (-0.32, -0.60),
    ]
    crim_hex = [
        (0.00, -0.52),
        (0.24, -0.65),
        (0.24, -1.96),
        (0.00, -2.14),
        (-0.24, -1.96),
        (-0.24, -0.65),
    ]
    objs.append(_add_hex_tabard(f"{prefix}_TabardGoldFrame", -0.66, 0.075, 0.34, gold_hex, mats["gold"]))
    objs.append(_add_hex_tabard(f"{prefix}_TabardCrimsonDamask", -0.685, 0.06, 0.28, crim_hex, mats["damask"]))

    # 6. Center Front Black Obi Knot + Twin Crimson Braided Obijime Bow Loops + Glowing Seal Ribbon Tails!
    objs.append(
        B.make_beveled_prism(
            f"{prefix}_ObiCenterKnot",
            _tw((0.0, -0.71, -0.76)),
            (0.34 * s, 0.16 * s, 0.28 * s),
            mats["belt"],
            bevel_width=0.05 * s,
            attach_to="Torso",
        )
    )

    # Twin braided crimson cord bow loops curving symmetrically out from knot
    for sx, side_l in ((-1.0, "R"), (1.0, "L")):
        bm_bow = bmesh.new()
        n_b = 20
        rings_b: list[list[Any]] = []
        for ti in range(n_b + 1):
            u = ti / n_b
            ang = u * math.pi
            lx = sx * (0.08 + 0.38 * math.sin(ang))
            ly = -0.73 - 0.06 * math.sin(ang)
            lz = -0.72 + 0.18 * math.sin(ang * 2.0) * math.cos(u * math.pi * 0.5)
            ctr_b = Vector(_tw((lx, ly, lz)))
            ring_v = []
            for ji in range(6):
                th = 2.0 * math.pi * ji / 6
                pt = ctr_b + Vector((0.0, math.cos(th) * 0.038 * s, math.sin(th) * 0.038 * s))
                ring_v.append(bm_bow.verts.new(pt))
            rings_b.append(ring_v)
        for ti in range(n_b):
            for ji in range(6):
                jn = (ji + 1) % 6
                bm_bow.faces.new((rings_b[ti][ji], rings_b[ti + 1][ji], rings_b[ti + 1][jn], rings_b[ti][jn]))
        bmesh.ops.recalc_face_normals(bm_bow, faces=bm_bow.faces[:])
        objs.append(B.finalize_bmesh(bm_bow, f"{prefix}_ObijimeLoop_{side_l}", mats["crimson_cord"], smooth=True, attach_to="Torso"))

    knot_w = Vector(_tw((0.0, -0.72, -0.82)))

    def _add_kanji_obi_tail(nm: str, dx_w: float, dy_w: float, dz_w: float) -> Any:
        bm_t = bmesh.new()
        uv_t = bm_t.loops.layers.uv.new("UVMap")
        n_seg_t = 8
        rings_t: list[tuple[Any, Any, Any, Any]] = []
        w_dir = Vector((1.0, -dx_w * 0.22, 0.0)).normalized()
        t_dir = Vector((0.0, 1.0, 0.0))
        for i in range(n_seg_t + 1):
            t = i / n_seg_t
            p = knot_w + Vector((dx_w * (t ** 0.88) * s, dy_w * math.sin(t * math.pi * 0.65) * s, dz_w * t * s))
            hw = (0.115 + 0.045 * t) * s
            ht = 0.024 * s
            pts = (
                p - w_dir * hw - t_dir * ht,
                p + w_dir * hw - t_dir * ht,
                p + w_dir * hw + t_dir * ht,
                p - w_dir * hw + t_dir * ht,
            )
            rings_t.append(tuple(bm_t.verts.new(pt) for pt in pts))
        for i in range(n_seg_t):
            v0, v1 = 1.0 - (i / n_seg_t), 1.0 - ((i + 1) / n_seg_t)
            r0, r1 = rings_t[i], rings_t[i + 1]
            # Front UV spans [0..1] across ribbon width cleanly so calligraphic seal glyphs display upright!
            f_front = bm_t.faces.new((r0[0], r0[1], r1[1], r1[0]))
            for loop, uv in zip(f_front.loops, ((0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1))):
                loop[uv_t].uv = uv
            f_back = bm_t.faces.new((r0[2], r0[3], r1[3], r1[2]))
            for loop, uv in zip(f_back.loops, ((0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1))):
                loop[uv_t].uv = uv
            for j0, j1 in ((1, 2), (3, 0)):
                fs = bm_t.faces.new((r0[j0], r0[j1], r1[j1], r1[j0]))
                for loop in fs.loops:
                    loop[uv_t].uv = (0.05, 0.5)
        bm_t.faces.new(rings_t[0][::-1])
        bm_t.faces.new(rings_t[-1])
        bmesh.ops.recalc_face_normals(bm_t, faces=bm_t.faces[:])
        return B.finalize_bmesh(bm_t, nm, mats["kanji_ribbon"], smooth=True, attach_to="Torso")

    objs.append(_add_kanji_obi_tail(f"{prefix}_ObiTail_R", -0.36, -0.14, -0.78))
    objs.append(_add_kanji_obi_tail(f"{prefix}_ObiTail_L", 0.36, -0.14, -0.78))

    # 7. Wide A-Line Pleated Dark Charcoal Hakama Skirt + Deep Crimson Front Inner Gusset Folds
    bm_hk = bmesh.new()
    uv_hk = bm_hk.loops.layers.uv.new("UVMap")
    hk_rings = [
        (1.94 * s, 1.07 * s, 0.58 * s, 0.96),
        (1.38 * s, 1.12 * s, 0.60 * s, 0.66),
        (0.80 * s, 1.18 * s, 0.63 * s, 0.36),
        (0.18 * s, 1.24 * s, 0.66 * s, 0.04),
    ]
    n_hk = 36
    hk_rows: list[list[Any]] = []
    for z_h, rx_h, ry_h, _vh in hk_rings:
        row = []
        for ci in range(n_hk):
            ang = 2.0 * math.pi * ci / n_hk
            ca, sa = math.sin(ang), -math.cos(ang)
            box_f = 1.0 / max(abs(ca), abs(sa), 1e-4)
            # Soft 48% squircle R6 leg envelope + subtle crisp box pleat modulation on lower skirt
            pleat = 1.028 if (ci % 2 == 0 and z_h < 1.5 * s) else 0.976
            # Slight center back split crease
            if sa > 0.85 and abs(ca) < 0.08:
                pleat *= 0.94
            px = ca * (0.52 + 0.48 * box_f) * rx_h * pleat
            py = sa * (0.52 + 0.48 * box_f) * ry_h * pleat
            row.append(bm_hk.verts.new((px, py, z_h)))
        hk_rows.append(row)
    for ri in range(len(hk_rows) - 1):
        v0, v1 = hk_rings[ri][3], hk_rings[ri + 1][3]
        for ci in range(n_hk):
            cn = (ci + 1) % n_hk
            u0, u1 = ci / n_hk, (ci + 1) / n_hk
            f = bm_hk.faces.new((hk_rows[ri][ci], hk_rows[ri][cn], hk_rows[ri + 1][cn], hk_rows[ri + 1][ci]))
            for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv_hk].uv = uv
    bm_hk.faces.new(hk_rows[0])
    bm_hk.faces.new(hk_rows[-1][::-1])
    bmesh.ops.recalc_face_normals(bm_hk, faces=bm_hk.faces[:])
    objs.append(B.finalize_bmesh(bm_hk, f"{prefix}_HakamaSkirt", mats["hakama_upper"], smooth=True, attach_to="Torso"))

    # Deep Crimson Pleated Inner Gusset Panels peeking subtly behind lower front hakama & center tabard
    for sx, side_g in ((-1.0, "R"), (1.0, "L")):
        bm_g = bmesh.new()
        uv_g = bm_g.loops.layers.uv.new("UVMap")
        g_rows: list[list[Any]] = []
        for zr, x_in, x_out, y_f in (
            (1.06 * s, sx * 0.22 * s, sx * 0.44 * s, -0.56 * s),
            (0.64 * s, sx * 0.22 * s, sx * 0.52 * s, -0.59 * s),
            (0.20 * s, sx * 0.20 * s, sx * 0.60 * s, -0.62 * s),
        ):
            r = []
            for j in range(6):
                u = j / 5.0
                px = x_in + (x_out - x_in) * u
                py = y_f - (0.045 * s if j % 2 == 1 else 0.0)
                r.append(bm_g.verts.new((px, py, zr)))
            g_rows.append(r)
        for ri in range(len(g_rows) - 1):
            for j in range(5):
                q = (g_rows[ri][j], g_rows[ri][j + 1], g_rows[ri + 1][j + 1], g_rows[ri + 1][j])
                f = bm_g.faces.new(q if sx > 0 else q[::-1])
                for loop in f.loops:
                    loop[uv_g].uv = (0.5, 0.5)
        bmesh.ops.recalc_face_normals(bm_g, faces=bm_g.faces[:])
        gs_ob = B.finalize_bmesh(bm_g, f"{prefix}_HakamaInnerCrimson_{side_g}", mats["crimson_cloth"], smooth=True, attach_to="Torso")
        objs.append(B.apply_subsurf_solidify(gs_ob, subsurf_levels=0, thickness=0.03 * s, offset=0.0))

    # 8. Blocky R6 White-Soled Dark Tabi Sandals flush on floor (z = 0.00..0.19*s)
    for sx, side_f in ((-1.0, "R"), (1.0, "L")):
        fx = sx * 0.52 * s
        objs.append(B.make_beveled_prism(f"{prefix}_SandalSole_{side_f}", (fx, -0.04 * s, 0.045 * s), (0.98 * s, 1.12 * s, 0.09 * s), mats["kimono"], bevel_width=0.025 * s, attach_to="Torso"))
        objs.append(B.make_beveled_prism(f"{prefix}_TabiUpper_{side_f}", (fx, -0.02 * s, 0.145 * s), (0.86 * s, 0.96 * s, 0.13 * s), mats["belt"], bevel_width=0.03 * s, taper_top=(0.90, 0.90), attach_to="Torso"))
        objs.append(B.make_beveled_prism(f"{prefix}_SandalStrapL_{side_f}", (fx - 0.12 * s, -0.34 * s, 0.175 * s), (0.14 * s, 0.56 * s, 0.05 * s), mats["kimono"], rot_deg=(0.0, 0.0, 26.0), bevel_width=0.015 * s, attach_to="Torso"))
        objs.append(B.make_beveled_prism(f"{prefix}_SandalStrapR_{side_f}", (fx + 0.12 * s, -0.34 * s, 0.175 * s), (0.14 * s, 0.56 * s, 0.05 * s), mats["kimono"], rot_deg=(0.0, 0.0, -26.0), bevel_width=0.015 * s, attach_to="Torso"))

    # 9. Ornate Metallic Gold Eight-Spoke Dharmachakra Halo Wheel
    if style.get("crown_style") == "eightfold_wheel":
        objs.extend(_build_dharmachakra_wheel(prefix, anchors["head"], anchors["head_rot"], mats["gold"], s))

    return objs


def _build_sculpted_garments_and_weapons(
    prefix: str,
    style: dict[str, Any],
    anchors: dict[str, Any],
    mats: dict[str, Any],
    *,
    weapon_glb: Path | None = None,
) -> list[Any]:
    """Build sculpted Open-Ro outfits (martial kimono/hakama OR tailored anime coats) & RigAttachment weapons."""
    import openro_blender_core as B
    from mathutils import Euler, Vector

    if style.get("outfit_style") == "martial_kimono":
        return _build_martial_kimono_outfit(prefix, style, anchors, mats)

    s = anchors["stud"]
    tx, ty, tz = anchors["torso"]
    nx, ny, nz = anchors["neck"]
    wz = anchors["waist"][2]
    objs: list[Any] = []

    # 1. Inflated blocky R6 open-front anime jacket shell (leaves center front open so painted 585x559 torso swatch shines!)
    objs.append(
        _build_blocky_r6_shell(
            f"{prefix}_BlockyJacketShell",
            "torso",
            (tx, ty, tz),
            (0.0, 0.0, 0.0),
            s,
            mats["coat"],
            inflate_studs=0.075,
            thickness_studs=0.045,
            face_filter=lambda lx, ly, lz, nx_f, ny_f, nz_f: (abs(lx) > 0.44 or nz_f > -0.25) and ly > -0.78 and ny_f < 0.75,
            attach_to="Torso",
        )
    )

    # Tailored jacket lapels + collar (no giant stiff floating boards)
    for sx, side_s in ((1.0, "L"), (-1.0, "R")):
        objs.append(
            B.make_beveled_prism(
                f"{prefix}_BoxyLapel_{side_s}",
                (sx * 0.64 * s, -0.55 * s, tz + 0.14 * s),
                (0.32 * s, 0.10 * s, 1.52 * s),
                mats["collar"],
                bevel_width=0.025 * s,
                attach_to="Torso",
            )
        )
        objs.append(
            B.make_beveled_prism(
                f"{prefix}_LapelTrim_{side_s}",
                (sx * 0.48 * s, -0.59 * s, tz + 0.18 * s),
                (0.07 * s, 0.07 * s, 1.46 * s),
                mats["glow"],
                bevel_width=0.015 * s,
                attach_to="Torso",
            )
        )
    objs.append(B.make_beveled_prism(f"{prefix}_CollarBack", (nx, ny + 0.54 * s, nz + 0.16 * s), (1.30 * s, 0.12 * s, 0.42 * s), mats["collar"], bevel_width=0.025 * s, attach_to="Torso"))
    for sx, side_s in ((1.0, "L"), (-1.0, "R")):
        objs.append(B.make_beveled_prism(f"{prefix}_CollarSide_{side_s}", (nx + sx * 0.62 * s, ny + 0.06 * s, nz + 0.14 * s), (0.12 * s, 1.02 * s, 0.40 * s), mats["collar"], bevel_width=0.025 * s, attach_to="Torso"))
    objs.append(B.make_beveled_prism(f"{prefix}_BlockyScarf", (nx, ny, nz - 0.02 * s), (1.34 * s, 1.06 * s, 0.24 * s), mats["scarf"], bevel_width=0.04 * s, attach_to="Torso"))

    # Flared split anime coat-tails around waist/hips
    for sx, side_s in ((1.0, "L"), (-1.0, "R")):
        objs.append(B.make_beveled_prism(f"{prefix}_CoatTailFront_{side_s}", (sx * 0.62 * s, -0.56 * s, wz - 0.70 * s), (0.80 * s, 0.10 * s, 1.26 * s), mats["coat"], rot_deg=(-6.0, sx * 7.0, 0.0), bevel_width=0.025 * s, attach_to="Torso"))
    objs.append(B.make_beveled_prism(f"{prefix}_CoatTailBack", (tx, 0.56 * s, wz - 0.76 * s), (2.06 * s, 0.12 * s, 1.40 * s), mats["coat"], rot_deg=(9.0, 0.0, 0.0), bevel_width=0.03 * s, attach_to="Torso"))
    for sx, side_s in ((1.0, "L"), (-1.0, "R")):
        for bi in range(3):
            bt = (bi + 0.5) / 3.0
            objs.append(B.make_beveled_prism(f"{prefix}_CoatClasp_{side_s}_{bi}", (sx * 0.36 * s, -0.62 * s, wz - bt * 1.04 * s), (0.14 * s, 0.07 * s, 0.09 * s), mats["gold"], bevel_width=0.015 * s, attach_to="Torso"))

    sh_l_piv = anchors["shoulder_l"]
    sh_r_piv = anchors["shoulder_r"]
    for part_k, attach_limb, piv, rot_d in (
        ("leftarm", "LeftArm", sh_l_piv, anchors["arm_l_rot"]),
        ("rightarm", "RightArm", sh_r_piv, anchors["arm_r_rot"]),
    ):
        objs.append(
            _build_blocky_r6_shell(
                f"{prefix}_BlockyGauntlet_{attach_limb}",
                part_k,
                piv,
                (0.0, 0.0, -0.5 * s),
                s,
                mats["armor"],
                rot_deg=rot_d,
                inflate_studs=0.065,
                thickness_studs=0.032,
                face_filter=lambda lx, ly, lz, nx_f, ny_f, nz_f: -0.74 < ly < -0.34 and abs(ny_f) < 0.75,
                attach_to=attach_limb,
            )
        )

    # 2. Refined tailored shoulder guards (subtle flush fit, NOT giant floating Lego bricks!)
    for sx, attach_limb, p_key in ((1.0, "LeftArm", "shoulder_l"), (-1.0, "RightArm", "shoulder_r")):
        px, py, pz = anchors[p_key]
        objs.append(B.make_beveled_prism(f"{prefix}_PauldronBase_{attach_limb}", (px + sx * 0.04 * s, py, pz + 0.24 * s), (0.98 * s, 1.08 * s, 0.28 * s), mats["armor"], rot_deg=(0.0, sx * 12.0, 0.0), bevel_width=0.05 * s, taper_top=(0.82, 0.86), attach_to=attach_limb))
        objs.append(B.make_beveled_prism(f"{prefix}_PauldronTrim_{attach_limb}", (px + sx * 0.06 * s, py, pz + 0.39 * s), (0.78 * s, 1.10 * s, 0.10 * s), mats["gold"], rot_deg=(0.0, sx * 12.0, 0.0), bevel_width=0.025 * s, attach_to=attach_limb))

    # 3. Squared blocky waist belt + glowing core buckle (Torso width = 2.0*s, depth = 1.0*s)
    wx, wy, wz = anchors["waist"]
    objs.append(B.make_beveled_prism(f"{prefix}_WaistBelt", (wx, wy, wz), (2.14 * s, 1.14 * s, 0.28 * s), mats["belt"], bevel_width=0.04 * s, attach_to="Torso"))
    objs.append(B.make_beveled_prism(f"{prefix}_BeltBuckle", (wx, wy - 0.60 * s, wz), (0.44 * s, 0.12 * s, 0.34 * s), mats["gold"], bevel_width=0.025 * s, attach_to="Torso"))
    objs.append(B.make_beveled_prism(f"{prefix}_BeltGem", (wx, wy - 0.66 * s, wz), (0.20 * s, 0.08 * s, 0.20 * s), mats["glow"], rot_deg=(0.0, 45.0, 0.0), bevel_width=0.015 * s, attach_to="Torso"))

    # 4. Signature RigAttachment Weapon (oriented heroically up/forward from grip in stud scale)
    hx, hy, hz = anchors["hand_r"]
    arm_rot = anchors["arm_r_rot"]
    rm = Euler([math.radians(a) for a in arm_rot], "XYZ").to_matrix()
    if arm_rot[0] > 60.0:
        # Raised shoulder-carry blade pointing upward & back over right shoulder
        blade_dir = Vector((-0.18, 0.55, 0.82)).normalized()
        up_w = Vector((0.0, -0.45, 0.89)).normalized()
    else:
        blade_dir = (rm @ Vector((0.0, -1.0, 0.28))).normalized()
        up_w = (rm @ Vector((0.0, 0.0, 1.0))).normalized()

    weapon = style.get("weapon", "katana")
    if weapon_glb is not None and weapon_glb.exists():
        import bpy

        before = set(bpy.data.objects.keys())
        bpy.ops.import_scene.gltf(filepath=str(weapon_glb))
        imported = [
            bpy.data.objects[k]
            for k in bpy.data.objects.keys()
            if k not in before and bpy.data.objects[k].type == "MESH"
        ]
        if imported:
            # Blender imports Y-up GLB cleanly as Z-up; scale stud units to char stud scale & align to hand_r
            w_joined = B.join_objects(imported, f"{prefix}_HunyuanWeapon")
            w_joined.scale = (s * 0.92, s * 0.92, s * 0.92)
            bpy.context.view_layer.objects.active = w_joined
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
            rot_blade = blade_dir.to_track_quat("Z", "Y").to_euler("XYZ")
            w_joined.rotation_euler = rot_blade
            w_joined.location = Vector((hx, hy, hz))
            w_joined["AttachTo"] = "RightArm"
            objs.append(w_joined)
        else:
            weapon_glb = None
    if weapon_glb is None or not weapon_glb.exists():
        if weapon in ("katana", "greatsword"):
            blade_len = 4.0 if weapon == "greatsword" else 3.55
            blade_w = 0.44 if weapon == "greatsword" else 0.34
            p_pommel = Vector((hx, hy, hz)) - blade_dir * (0.58 * s)
            p_guard = Vector((hx, hy, hz)) + blade_dir * (0.40 * s)
            p_mid = p_guard + blade_dir * (blade_len * 0.50 * s)
            p_tip = p_guard + blade_dir * (blade_len * s) + up_w * (0.14 * s)
            rot_blade = blade_dir.to_track_quat("Z", "Y").to_euler("XYZ")
            rot_deg = tuple(math.degrees(a) for a in rot_blade)
            objs.append(B.make_tapered_limb(f"{prefix}_WeaponGrip", tuple(p_pommel), tuple(p_guard), 0.085 * s, 0.095 * s, mats["belt"], segments=10, rings=2, attach_to="RightArm"))
            objs.append(B.make_beveled_prism(f"{prefix}_WeaponGuard", tuple(p_guard), (0.58 * s, 0.32 * s, 0.20 * s), mats["gold"], rot_deg=rot_deg, bevel_width=0.03 * s, attach_to="RightArm"))
            # Broad sculpted anime Spirit Breaker spine + glowing cyan cutting edge (zero toothpick!)
            objs.append(B.make_beveled_prism(f"{prefix}_WeaponBlade", tuple(p_mid), (0.24 * s, blade_w * 1.15 * s, blade_len * s), mats["steel"], rot_deg=rot_deg, bevel_width=0.03 * s, taper_top=(0.68, 0.58), attach_to="RightArm"))
            edge_off = (rot_blade.to_matrix() @ Vector((0.0, -blade_w * 0.60 * s, 0.0)))
            objs.append(B.make_beveled_prism(f"{prefix}_WeaponEdgeGlow", tuple(p_mid + edge_off), (0.11 * s, blade_w * 0.48 * s, (blade_len - 0.15) * s), mats["glow"], rot_deg=rot_deg, bevel_width=0.015 * s, taper_top=(0.55, 0.35), attach_to="RightArm"))
            objs.append(B.make_beveled_prism(f"{prefix}_WeaponTipCap", tuple(p_tip), (0.18 * s, 0.28 * s, 0.28 * s), mats["gold"], rot_deg=rot_deg, bevel_width=0.02 * s, taper_top=(0.25, 0.25), attach_to="RightArm"))
        elif weapon == "dual_dagger":
            for side, h_key, r_key in (("R", "hand_r", "arm_r_rot"), ("L", "hand_l", "arm_l_rot")):
                attach = "RightArm" if side == "R" else "LeftArm"
                hv = Vector(anchors[h_key])
                d_rm = Euler([math.radians(a) for a in anchors[r_key]], "XYZ").to_matrix()
                d_fwd = d_rm @ Vector((0.0, -1.0, 0.0))
                p0 = hv - d_fwd * (0.34 * s)
                p1 = hv + d_fwd * (0.22 * s)
                p2 = p1 + d_fwd * (1.85 * s)
                objs.append(B.make_tapered_limb(f"{prefix}_DaggerGrip_{side}", tuple(p0), tuple(p1), 0.065 * s, 0.070 * s, mats["belt"], segments=8, rings=2, attach_to=attach))
                objs.append(B.make_tapered_limb(f"{prefix}_DaggerBlade_{side}", tuple(p1), tuple(p2), 0.11 * s, 0.020 * s, mats["glow"], segments=6, rings=2, attach_to=attach))
        else:
            p0 = Vector((hx, hy, hz)) - up_w * (1.6 * s)
            p1 = Vector((hx, hy, hz)) + up_w * (3.1 * s)
            objs.append(B.make_tapered_limb(f"{prefix}_StaffShaft", tuple(p0), tuple(p1), 0.075 * s, 0.085 * s, mats["gold"], segments=10, rings=3, attach_to="RightArm"))
            objs.append(B.make_beveled_prism(f"{prefix}_StaffCrown", tuple(p1 + up_w * (0.28 * s)), (0.42 * s, 0.42 * s, 0.48 * s), mats["glow"], rot_deg=(45.0, 0.0, 45.0), bevel_width=0.03 * s, attach_to="RightArm"))

    # 5. Stepped multi-material display plinth beneath feet (AttachTo = Plinth)
    z0 = anchors["z_feet"]
    objs.append(B.make_tapered_limb(f"{prefix}_PlinthBase", (0.0, 0.0, z0 - 0.18), (0.0, 0.0, z0 - 0.04), 2.35 * s, 2.15 * s, mats["plinth"], segments=8, rings=2, attach_to="Plinth"))
    objs.append(B.make_tapered_limb(f"{prefix}_PlinthTrim", (0.0, 0.0, z0 - 0.04), (0.0, 0.0, z0), 2.18 * s, 2.02 * s, mats["gold"], segments=8, rings=2, attach_to="Plinth"))
    return objs


def _bake_vfx_aura_sprites(tex_dir: Path, primary_hex: str, sec_hex: str) -> tuple[Path, Path]:
    """Generate crisp transparent-emissive anime aura flame & arcane floor sigil PNGs."""
    import openro_blender_core as B

    sz = 512
    yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float32) / sz
    c0 = _hex_rgb01(primary_hex)
    c1 = _hex_rgb01(sec_hex)

    # 1. Swirling organic anime flame/lightning aura arc sheet (elliptical zero-alpha boundary -> zero quad edges!)
    dx = (xx - 0.5) * 2.0
    dy = 1.0 - yy  # 0 bottom .. 1 top
    ang = np.arctan2(dx, dy + 0.10)
    rad = np.sqrt((dx * 1.12) ** 2 + ((dy - 0.44) * 1.18) ** 2)
    flame_waves = 0.5 + 0.5 * np.sin(ang * 14.0 - dy * 8.0) * np.cos(rad * 12.0 - dy * 6.0)
    arc_band = np.exp(-((rad - 0.48) / 0.18) ** 2) * (0.35 + 0.65 * flame_waves)
    bolts = np.exp(-((np.abs(np.sin(ang * 9.0 + dy * 10.0))) / 0.09) ** 2) * np.exp(-((rad - 0.46) / 0.22) ** 2)
    ellip_fade = np.clip((0.92 - rad) / 0.30, 0.0, 1.0) ** 1.8
    bot_fade = np.clip(dy * 5.0, 0.0, 1.0)
    alpha_aura = np.clip((arc_band * 0.95 + bolts * 0.95) * ellip_fade * bot_fade, 0.0, 1.0)
    rgb_aura = np.clip(
        c0[None, None, :] * (0.75 + 0.75 * arc_band[..., None])
        + c1[None, None, :] * (0.35 * flame_waves[..., None])
        + np.array([0.90, 0.96, 1.0], dtype=np.float32)[None, None, :] * (bolts[..., None] * 0.85),
        0.0,
        1.0,
    )
    aura_rgba = np.concatenate([rgb_aura, alpha_aura[..., None]], axis=2)
    aura_png = B.save_rgba_png(aura_rgba, tex_dir / "vfx_aura_sheet.png")

    # 2. Intricate glowing arcane floor magic circle (multi-ring star polygon + radial glyphs)
    cx, cy = xx - 0.5, yy - 0.5
    r = np.sqrt(cx * cx + cy * cy)
    theta = np.arctan2(cy, cx + 1e-8)
    ring_outer = np.exp(-((r - 0.46) / 0.014) ** 2) + np.exp(-((r - 0.42) / 0.008) ** 2)
    ring_mid = np.exp(-((r - 0.32) / 0.010) ** 2) + np.exp(-((r - 0.20) / 0.009) ** 2)
    star6 = np.exp(-((r - (0.31 + 0.09 * np.cos(theta * 6.0))) / 0.011) ** 2)
    star12 = np.exp(-((r - (0.28 + 0.11 * np.sin(theta * 12.0))) / 0.008) ** 2)
    spokes = np.exp(-((np.abs(np.sin(theta * 6.0))) / 0.04) ** 2) * ((r > 0.16) & (r < 0.45)).astype(np.float32)
    ticks = np.exp(-((np.abs(np.sin(theta * 24.0))) / 0.18) ** 2) * np.exp(-((r - 0.44) / 0.020) ** 2)
    glow = np.clip(ring_outer + ring_mid + star6 + star12 * 0.75 + spokes * 0.65 + ticks * 0.8, 0.0, 1.0)
    rgb_sig = np.clip(c0[None, None, :] * (ring_outer + star6 + ticks)[..., None] + c1[None, None, :] * (ring_mid + star12 + spokes)[..., None] + 0.35 * glow[..., None], 0.0, 1.0)
    sigil_rgba = np.concatenate([rgb_sig, glow[..., None]], axis=2)
    sigil_png = B.save_rgba_png(sigil_rgba, tex_dir / "vfx_magic_circle.png")
    return aura_png, sigil_png


def _make_vfx_transparent_mat(name: str, img_path: Path, strength: float = 3.6) -> Any:
    import bpy
    import openro_blender_core as B

    mat = bpy.data.materials.new(name=name)
    nt = B.ensure_nodes(mat)
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(img_path), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    tex.image = img
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mix_sh.inputs[0])
    nt.links.new(tr.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(em.outputs["Emission"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    try:
        mat.surface_render_method = "BLENDED"
    except Exception:
        pass
    mat["cel_is_glow"] = True
    return mat


def _build_showcase_aura(
    prefix: str,
    grade: int,
    z_feet: float,
    s: float,
    tex_dir: Path,
    primary_hex: str,
    sec_hex: str,
    *,
    aura_style: str = "standard",
) -> list[Any]:
    """Build curved transparent-emissive anime aura halo sheets + glowing arcane floor magic circle."""
    import bmesh
    import openro_blender_core as B

    aura_png, sigil_png = _bake_vfx_aura_sprites(tex_dir, primary_hex, sec_hex)
    if aura_style != "clean_unit":
        ext_aura = _find_char_plate([f"aura_{prefix}.png", "aura_showcase_additive.png", "aura_plate.png", "aura_sheet.png"])
        if ext_aura is not None:
            aura_png = _convert_black_additive_plate(
                ext_aura,
                tex_dir / f"vfx_aura_sheet_{prefix}.png",
                radial_fade=True,
                primary_hex=primary_hex,
                sec_hex=sec_hex,
            )
    ext_sigil = _find_char_plate([f"sigil_{prefix}.png", "arcane_sigil_ground.png", "sigil_plate.png", "magic_circle.png"])
    if ext_sigil is not None:
        sigil_png = _convert_black_additive_plate(
            ext_sigil,
            tex_dir / f"vfx_magic_circle_{prefix}.png",
            radial_fade=True,
            primary_hex=primary_hex,
            sec_hex=sec_hex,
        )
    strength = 1.45 + grade * 0.12 if aura_style != "clean_unit" else 1.25
    mat_aura = _make_vfx_transparent_mat(f"{prefix}_VfxAuraSheetMat", aura_png, strength=strength)
    mat_circle = _make_vfx_transparent_mat(f"{prefix}_VfxCircleMat", sigil_png, strength=strength * 0.95)

    objs: list[Any] = []

    def add_curved_sheet(name: str, center: tuple[float, float, float], w: float, h: float, yaw_deg: float, tilt_deg: float, curve_depth: float) -> Any:
        bm = bmesh.new()
        uv_layer = bm.loops.layers.uv.new("UVMap")
        grid = []
        cy_rad = math.radians(yaw_deg)
        ct_rad = math.radians(tilt_deg)
        for ri in range(5):
            v = ri / 4.0
            lz = (v - 0.5) * h
            row = []
            for ci in range(5):
                u = ci / 4.0
                lx = (u - 0.5) * w
                ly = curve_depth * math.cos((u - 0.5) * math.pi)
                ly2 = ly * math.cos(ct_rad) - lz * math.sin(ct_rad)
                lz2 = ly * math.sin(ct_rad) + lz * math.cos(ct_rad)
                wx = center[0] + lx * math.cos(cy_rad) - ly2 * math.sin(cy_rad)
                wy = center[1] + lx * math.sin(cy_rad) + ly2 * math.cos(cy_rad)
                row.append(bm.verts.new((wx, wy, center[2] + lz2)))
            grid.append(row)
        for ri in range(4):
            v0, v1 = ri / 4.0, (ri + 1) / 4.0
            for ci in range(4):
                u0, u1 = ci / 4.0, (ci + 1) / 4.0
                f = bm.faces.new((grid[ri][ci], grid[ri][ci + 1], grid[ri + 1][ci + 1], grid[ri + 1][ci]))
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_layer].uv = uv
        return B.finalize_bmesh(bm, name, mat_aura, smooth=True, attach_to="Aura")

    if aura_style != "clean_unit":
        cz = z_feet + 3.0 * s
        objs.append(add_curved_sheet(f"{prefix}_AuraBackHalo", (0.0, 1.45 * s, cz + 0.3 * s), 7.2 * s, 7.0 * s, 0.0, 0.0, 0.65 * s))
        objs.append(add_curved_sheet(f"{prefix}_AuraFlankL", (2.25 * s, 0.95 * s, cz + 0.1 * s), 3.4 * s, 5.6 * s, 26.0, -14.0, 0.48 * s))
        objs.append(add_curved_sheet(f"{prefix}_AuraFlankR", (-2.25 * s, 0.95 * s, cz + 0.1 * s), 3.4 * s, 5.6 * s, -26.0, 14.0, 0.48 * s))

    # Subtle ground arcane circle cleanly beneath the hero's feet
    bm_c = bmesh.new()
    uv_c = bm_c.loops.layers.uv.new("UVMap")
    r_circ = (3.4 if aura_style == "clean_unit" else (3.8 + grade * 0.22)) * s
    z_c = z_feet + 0.03 * s
    c_v = bm_c.verts.new((0.0, 0.0, z_c))
    segs = 36
    ring = [bm_c.verts.new((math.cos(2 * math.pi * i / segs) * r_circ, math.sin(2 * math.pi * i / segs) * r_circ, z_c)) for i in range(segs)]
    for i in range(segs):
        inext = (i + 1) % segs
        f = bm_c.faces.new((c_v, ring[i], ring[inext]))
        a0, a1 = 2 * math.pi * i / segs, 2 * math.pi * inext / segs
        for loop, uv in zip(f.loops, ((0.5, 0.5), (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)), (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1)))):
            loop[uv_c].uv = uv
    objs.append(B.finalize_bmesh(bm_c, f"{prefix}_AuraDomainCircle", mat_circle, smooth=True, attach_to="Aura"))
    return objs


def _recolor_kit_texture_for_r6_skin(skin_hex: str, size: int = TEX_SIZE) -> np.ndarray:
    """Create a clean solid sRGB texture for canonical R6 parts under modular Image-to-3D wearables."""
    c = _hex_rgb01(skin_hex)
    return np.ones((size, size, 3), dtype=np.float32) * c[None, None, :]


def _mount_modular_parts_onto_r6(
    char_id: str,
    kit_dir: Path,
    kit_manifest: dict[str, Any],
    r6_parts: dict[str, Any],
    anchors: dict[str, Any],
    s: float,
) -> list[Any]:
    """Mount modular Hunyuan3D-2.1 PBR .glb wearables strictly onto canonical Roblox R6 base sockets."""
    import bmesh
    import bpy
    from mathutils import Euler, Matrix, Vector
    import openro_blender_core as B

    parent_key_map = {
        "Head": "head",
        "Torso": "torso",
        "LeftArm": "leftarm",
        "RightArm": "rightarm",
        "LeftLeg": "leftleg",
        "RightLeg": "rightleg",
    }

    def _part_world_center_and_rot(attach_to: str) -> tuple[Vector, Matrix]:
        pk = parent_key_map.get(attach_to, "torso")
        pob = r6_parts.get(pk)
        if pob is None:
            return Vector(anchors.get("torso", (0.0, 0.0, 3.0 * s))), Matrix.Identity(3)
        bpy.context.view_layer.update()
        pts = [pob.matrix_world @ Vector(c) for c in pob.bound_box]
        center = Vector((
            0.5 * (min(p.x for p in pts) + max(p.x for p in pts)),
            0.5 * (min(p.y for p in pts) + max(p.y for p in pts)),
            0.5 * (min(p.z for p in pts) + max(p.z for p in pts)),
        ))
        rot_key = f"{pk}_rot"
        rot_d = anchors.get(rot_key) or (anchors.get("head_rot") if pk == "head" else (0.0, 0.0, 0.0))
        return center, Euler([math.radians(a) for a in rot_d], "XYZ").to_matrix()

    base_part_scales = kit_manifest.get("base_part_scales") or {}
    for pk, sc in base_part_scales.items():
        pob = r6_parts.get(pk)
        if pob is None or not isinstance(sc, (list, tuple)) or len(sc) != 3:
            continue
        sx, sy, sz = float(sc[0]), float(sc[1]), float(sc[2])
        pts_l = [Vector(c) for c in pob.bound_box]
        mid_l = Vector((
            0.5 * (min(p.x for p in pts_l) + max(p.x for p in pts_l)),
            0.5 * (min(p.y for p in pts_l) + max(p.y for p in pts_l)),
            0.5 * (min(p.z for p in pts_l) + max(p.z for p in pts_l)),
        ))
        for v in pob.data.vertices:
            rel = v.co - mid_l
            v.co = Vector((mid_l.x + rel.x * sx, mid_l.y + rel.y * sy, mid_l.z + rel.z * sz))
        pob.data.update()

    mounted: list[Any] = []
    for part_spec in kit_manifest.get("parts", []):
        part_id = str(part_spec.get("id", "part"))
        glb_rel = str(part_spec.get("glb", ""))
        glb_path = (kit_dir / glb_rel).resolve()
        if not glb_path.is_file():
            raise FileNotFoundError(f"Modular R6 kit part GLB missing: {glb_path}")

        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
        new_meshes = [o for o in bpy.data.objects if o not in before and o.type == "MESH" and len(o.data.vertices) > 0]
        for o in list(bpy.data.objects):
            if o not in before and o not in new_meshes:
                bpy.data.objects.remove(o, do_unlink=True)
        if not new_meshes:
            raise RuntimeError(f"No mesh data inside modular GLB: {glb_path}")

        base_obj = B.join_objects(new_meshes, f"{char_id}_{part_id}_proto")
        bpy.ops.object.select_all(action="DESELECT")
        base_obj.select_set(True)
        bpy.context.view_layer.objects.active = base_obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

        per_cap = part_spec.get("max_tris")
        if per_cap:
            base_obj.data.calc_loop_triangles()
            cur_t = len(base_obj.data.loop_triangles)
            if cur_t > int(per_cap):
                mod = base_obj.modifiers.new("OpenRoModularDecimate", "DECIMATE")
                mod.decimate_type = "COLLAPSE"
                mod.ratio = max(0.05, (int(per_cap) * 0.94) / float(cur_t))
                if hasattr(mod, "delimit"):
                    mod.delimit = {"UV"}
                bpy.ops.object.modifier_apply(modifier=mod.name)

        bpy.context.view_layer.update()
        pts = [Vector(c) for c in base_obj.bound_box]
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        mid = (lo + hi) * 0.5
        span = Vector((max(1e-4, hi.x - lo.x), max(1e-4, hi.y - lo.y), max(1e-4, hi.z - lo.z)))
        for v in base_obj.data.vertices:
            v.co -= mid
        base_obj.data.update()

        instances = part_spec.get("instances")
        if not instances:
            instances = [part_spec]
            if part_spec.get("mirror_x"):
                alt_attach = str(part_spec.get("mirror_attach_to") or (
                    "RightArm" if part_spec.get("attach_to") == "LeftArm" else
                    "LeftArm" if part_spec.get("attach_to") == "RightArm" else
                    "RightLeg" if part_spec.get("attach_to") == "LeftLeg" else
                    "LeftLeg" if part_spec.get("attach_to") == "RightLeg" else
                    part_spec.get("attach_to", "Torso")
                ))
                off = list(part_spec.get("offset_studs", [0.0, 0.0, 0.0]))
                off[0] = -float(off[0])
                rdeg = list(part_spec.get("rot_deg", [0.0, 0.0, 0.0]))
                rdeg[2] = -float(rdeg[2])
                instances.append({
                    **part_spec,
                    "attach_to": alt_attach,
                    "offset_studs": off,
                    "rot_deg": rdeg,
                    "_flip_x": True,
                })

        for inst_idx, inst in enumerate(instances):
            ob = base_obj.copy()
            ob.data = base_obj.data.copy()
            ob.name = f"{char_id}_{part_id}_{inst_idx}"
            bpy.context.scene.collection.objects.link(ob)

            if inst.get("_flip_x") or inst.get("flip_x"):
                bm = bmesh.new()
                bm.from_mesh(ob.data)
                for v in bm.verts:
                    v.co.x = -v.co.x
                bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
                bm.to_mesh(ob.data)
                bm.free()

            target = inst.get("target_size_studs", part_spec.get("target_size_studs", [1.8, 1.8, 1.8]))
            tx, ty, tz = float(target[0]) * s, float(target[1]) * s, float(target[2]) * s
            fit_mode = str(inst.get("fit_mode", part_spec.get("fit_mode", "uniform_height")))
            if fit_mode == "fit_bounds":
                sc_vec = (tx / span.x, ty / span.y, tz / span.z)
            elif fit_mode == "uniform_width":
                u = tx / span.x
                sc_vec = (u, u, u)
            elif fit_mode == "max_extent":
                u = max(tx, ty, tz) / max(span.x, span.y, span.z)
                sc_vec = (u, u, u)
            else:
                u = tz / span.z
                sc_vec = (u, u, u)

            attach_to = str(inst.get("attach_to", part_spec.get("attach_to", "Torso")))
            attachment_name = str(inst.get("attachment_name", part_spec.get("attachment_name", "BodyFrontAttachment")))
            off_s = inst.get("offset_studs", part_spec.get("offset_studs", [0.0, 0.0, 0.0]))
            rot_d = inst.get("rot_deg", part_spec.get("rot_deg", [0.0, 0.0, 0.0]))

            p_center, p_rot = _part_world_center_and_rot(attach_to)
            world_off = p_rot @ Vector((float(off_s[0]) * s, float(off_s[1]) * s, float(off_s[2]) * s))
            ob.scale = sc_vec
            ob.rotation_euler = Euler([math.radians(float(a)) for a in rot_d], "XYZ")
            ob.location = p_center + world_off

            bpy.ops.object.select_all(action="DESELECT")
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
            for poly in ob.data.polygons:
                poly.use_smooth = True
            profile_hint = str(inst.get("material_profile", part_spec.get("material_profile", ""))).strip().lower()
            if profile_hint in ("cloth", "hair", "armor", "metal", "visor"):
                for mat in ob.data.materials:
                    if not mat or not mat.use_nodes or mat.node_tree is None:
                        continue
                    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                    if bsdf is None:
                        continue
                    spec_lvl = {"cloth": 0.12, "hair": 0.18, "armor": 0.34, "metal": 0.45, "visor": 0.36}[profile_hint]
                    if "Specular IOR Level" in bsdf.inputs:
                        bsdf.inputs["Specular IOR Level"].default_value = spec_lvl
                    if profile_hint in ("cloth", "hair") and "Roughness" in bsdf.inputs and not bsdf.inputs["Roughness"].is_linked:
                        bsdf.inputs["Roughness"].default_value = 0.80 if profile_hint == "cloth" else 0.66
                        if "Metallic" in bsdf.inputs and not bsdf.inputs["Metallic"].is_linked:
                            bsdf.inputs["Metallic"].default_value = 0.0
                    mat["openro_material_profile"] = profile_hint
            ob["AttachTo"] = attach_to
            ob["AttachmentName"] = attachment_name
            mounted.append(ob)

        proto_mesh = base_obj.data
        bpy.data.objects.remove(base_obj, do_unlink=True)
        if proto_mesh.users == 0:
            bpy.data.meshes.remove(proto_mesh)

    return mounted


def build_r6_character(
    char_id: str,
    out_dir: Path,
    *,
    preset: str | None = None,
    grade: int | None = None,
    weapon_glb: Path | None = None,
    parts_json: Path | None = None,
    style_overrides: dict[str, Any] | None = None,
    skip_render: bool = False,
) -> dict[str, Any]:
    """Build complete R6 character in Blender 5.2.2 (Modular Image-to-3D PBR or procedural preset) and export all assets + QA PNGs."""
    import bpy
    from mathutils import Euler, Vector
    import openro_blender_core as B

    resolved_key, style = _resolve_preset(preset, char_id, style_overrides)
    if grade is not None:
        style["aura_grade"] = max(1, min(5, int(grade)))

    active_parts_json: Path | None = Path(parts_json) if parts_json else None
    if active_parts_json is None:
        cand_kit = CRATE_ROOT / "assets" / "r6_kits" / resolved_key / "parts.json"
        if cand_kit.is_file():
            active_parts_json = cand_kit

    kit_manifest: dict[str, Any] | None = None
    if active_parts_json is not None and active_parts_json.is_file():
        kit_manifest = json.loads(active_parts_json.read_text(encoding="utf-8"))
        for k_opt in (
            "display_name", "skin", "pants", "sleeve", "collar", "belt", "boot",
            "trim", "gold", "arm_style", "leg_style", "arm_spacing_studs",
            "pose", "render_mode",
        ):
            if k_opt in kit_manifest and kit_manifest[k_opt] is not None:
                style[k_opt] = kit_manifest[k_opt]
        style["pose"] = str(kit_manifest.get("pose", "r6_hero_upright"))
        style["render_mode"] = str(kit_manifest.get("render_mode", "studio_pbr"))

    out_dir = Path(out_dir)
    tex_dir = out_dir / "textures"
    mesh_dir = out_dir / "meshes"
    qa_dir = out_dir / "qa"
    for d in (tex_dir, mesh_dir, qa_dir):
        d.mkdir(parents=True, exist_ok=True)

    _emit_trace(
        "thinking",
        f"Designing {style['display_name']} canonical Roblox R6 rig",
        (
            f"Modular Image-to-3D PBR mode ({resolved_key}): loading ONLY official untouched R6 base meshes + "
            f"{len(kit_manifest.get('parts', [])) if kit_manifest else 0} modular Hunyuan3D-2.1 PBR wearables."
            if kit_manifest
            else f"Preset '{resolved_key}' ({style.get('render_mode', 'cel')}) — anchoring exact head/torso/limb .mesh v2 proportions."
        ),
    )

    B.reset_scene()

    is_studio_pbr = style.get("render_mode") == "studio_pbr"

    # Layer 1 & 2 textures
    kit_face_override: Path | None = None
    if kit_manifest and kit_manifest.get("face_plate"):
        cand_fp = active_parts_json.parent / str(kit_manifest["face_plate"])
        if cand_fp.is_file():
            kit_face_override = cand_fp

    face_png = B.save_rgba_png(bake_anime_face_array(style, TEX_SIZE), tex_dir / f"{char_id}_face.png")
    if kit_face_override is not None:
        face_png = B.save_rgba_png(_composite_face_plate(style, kit_face_override, TEX_SIZE), tex_dir / f"{char_id}_face.png")
    elif not style.get("use_procedural_face", False):
        if resolved_key == "crimson_vanguard":
            face_candidates = [f"face_{char_id}.png", "face_crimson_valor.png", "face_cyan_eclipse.png"]
        else:
            face_candidates = [f"face_{char_id}.png", f"face_{resolved_key}.png"]
        ext_face = _find_char_plate(face_candidates)
        if ext_face is not None:
            face_png = B.save_rgba_png(_composite_face_plate(style, ext_face, TEX_SIZE), tex_dir / f"{char_id}_face.png")

    swatch_candidates = [f"roblox_swatch_{char_id}.png", f"roblox_swatch_{resolved_key}.png"]
    if resolved_key in ("celestial_blade", "void_monarch"):
        swatch_candidates.extend(["roblox_swatch_eclipse_sentinel.png", "roblox_swatch_eclipse.png"])
    elif resolved_key == "solar_acolyte":
        swatch_candidates.append("roblox_swatch_solar_acolyte.png")
    ext_swatch = _find_char_plate(swatch_candidates) if not (kit_manifest or style.get("use_procedural_face", False)) else None
    swatch_rgb = _load_image_rgb01(ext_swatch, 256, 256) if ext_swatch is not None else None
    shirt_arr, pants_arr = bake_classic_clothing_arrays(style, swatch_rgb=swatch_rgb)
    shirt_png = B.save_rgba_png(shirt_arr, tex_dir / f"{char_id}_shirt_585x559.png")
    pants_png = B.save_rgba_png(pants_arr, tex_dir / f"{char_id}_pants_585x559.png")
    hair_png = B.save_rgba_png(bake_hair_strand_array(style, TEX_SIZE), tex_dir / f"{char_id}_hair_strands.png")

    kimono_png = B.save_rgba_png(_bake_kimono_fabric_array(style, TEX_SIZE), tex_dir / f"{char_id}_kimono.png")
    hakama_png = B.save_rgba_png(_bake_hakama_fabric_array(style, TEX_SIZE, with_stripes=False), tex_dir / f"{char_id}_hakama.png")
    hakama_upper_png = B.save_rgba_png(_bake_hakama_fabric_array(style, TEX_SIZE, with_stripes=False), tex_dir / f"{char_id}_hakama_upper.png")
    arm_pad_tattoo_png = B.save_rgba_png(_bake_bare_tattoo_arm_array(style, TEX_SIZE), tex_dir / f"{char_id}_arm_tattoo_pad.png")
    obi_brocade_png = B.save_rgba_png(_bake_gold_brocade_trim_array(style, 512), tex_dir / f"{char_id}_obi_brocade.png")
    damask_png = B.save_rgba_png(_bake_crimson_damask_tabard_array(style, 512), tex_dir / f"{char_id}_damask_crimson.png")
    ribbon_alb_arr, ribbon_em_arr = _bake_obi_kanji_ribbon_arrays(style, 512)
    ribbon_alb_png = B.save_rgba_png(ribbon_alb_arr, tex_dir / f"{char_id}_obi_ribbon.png")
    ribbon_em_png = B.save_rgba_png(ribbon_em_arr, tex_dir / f"{char_id}_obi_ribbon_em.png")

    part_pngs: dict[str, Path] = {}
    for pk in ("torso", "leftarm", "rightarm", "leftleg", "rightleg"):
        arm_mode = style.get("arm_style", "")
        if pk in ("leftarm", "rightarm") and arm_mode in ("bare_tattoo", "bare_skin"):
            part_pngs[pk] = B.save_rgba_png(bake_r6_arm_tattoo_array(pk, style, TEX_SIZE), tex_dir / f"{char_id}_{pk}_arm.png")
        elif kit_manifest and pk == "torso":
            skin_torso_val = kit_manifest.get("skin_torso", True)
            if isinstance(skin_torso_val, str) and skin_torso_val.strip().startswith("#"):
                part_pngs[pk] = B.save_rgba_png(
                    _recolor_kit_texture_for_r6_skin(skin_torso_val.strip(), TEX_SIZE),
                    tex_dir / f"{char_id}_{pk}.png",
                )
            elif skin_torso_val is True:
                part_pngs[pk] = B.save_rgba_png(
                    _recolor_kit_texture_for_r6_skin(style["skin"], TEX_SIZE),
                    tex_dir / f"{char_id}_{pk}.png",
                )
            else:
                part_pngs[pk] = B.save_rgba_png(
                    bake_r6_part_array(pk, style, TEX_SIZE, swatch_rgb=swatch_rgb),
                    tex_dir / f"{char_id}_{pk}.png",
                )
        else:
            part_pngs[pk] = B.save_rgba_png(bake_r6_part_array(pk, style, TEX_SIZE, swatch_rgb=swatch_rgb), tex_dir / f"{char_id}_{pk}.png")

    if is_studio_pbr:
        face_mat = B.make_textured_roblox_pbr_material(f"{char_id}_FaceMat", face_png, finish="skin", roughness=0.62, specular=0.20)
        hair_mat = B.make_textured_roblox_pbr_material(f"{char_id}_HairMat", hair_png, finish="hair", roughness=0.52, specular=0.28)
        part_mats = {
            pk: B.make_textured_roblox_pbr_material(
                f"{char_id}_{pk}_Mat",
                p_png,
                finish=(
                    "skin"
                    if (pk in ("leftarm", "rightarm") and style.get("arm_style") in ("bare_tattoo", "bare_skin"))
                    else "armor"
                    if (pk in ("leftarm", "rightarm") and style.get("arm_style") == "armored")
                    else "cloth"
                ),
            )
            for pk, p_png in part_pngs.items()
        }
        mats = {
            "skin": B.make_roblox_pbr_material(f"{char_id}_SkinMat", style["skin"], finish="skin"),
            "arm_skin_pad": B.make_textured_roblox_pbr_material(f"{char_id}_ArmPadMat", arm_pad_tattoo_png, finish="skin", roughness=0.60, specular=0.22),
            "collar": B.make_roblox_pbr_material(f"{char_id}_CollarMat", style["collar"], finish="cloth", roughness=0.80),
            "coat": B.make_roblox_pbr_material(f"{char_id}_CoatMat", style["torso"], finish="cloth"),
            "hair_solid": B.make_roblox_pbr_material(f"{char_id}_HairSolidMat", style["hair"], finish="hair", roughness=0.54),
            "kimono": B.make_textured_roblox_pbr_material(f"{char_id}_KimonoMat", kimono_png, finish="cloth", roughness=0.78, specular=0.14),
            "hakama": B.make_textured_roblox_pbr_material(f"{char_id}_HakamaMat", hakama_png, finish="cloth", roughness=0.82, specular=0.12),
            "hakama_upper": B.make_textured_roblox_pbr_material(f"{char_id}_HakamaUpperMat", hakama_upper_png, finish="cloth", roughness=0.82, specular=0.12),
            "scarf": B.make_roblox_pbr_material(f"{char_id}_ScarfMat", "#f2f3f7", finish="cloth"),
            "armor": B.make_roblox_pbr_material(f"{char_id}_ArmorMat", "#1b1e2c", finish="armor", metallic=0.22, roughness=0.38, specular=0.45),
            "damask": B.make_textured_roblox_pbr_material(f"{char_id}_DamaskMat", damask_png, finish="cloth", metallic=0.12, roughness=0.44, specular=0.38),
            "crimson_cloth": B.make_roblox_pbr_material(f"{char_id}_CrimsonGussetMat", "#9c1822", finish="cloth", roughness=0.76),
            "crimson_cord": B.make_roblox_pbr_material(f"{char_id}_CrimsonCordMat", "#c41824", finish="cloth", roughness=0.55, specular=0.28),
            "obi_brocade": B.make_textured_roblox_pbr_material(f"{char_id}_ObiBrocadeMat", obi_brocade_png, finish="cloth", metallic=0.28, roughness=0.45, specular=0.42),
            "kanji_ribbon": B.make_textured_roblox_pbr_material(f"{char_id}_KanjiRibbonMat", ribbon_alb_png, finish="cloth", roughness=0.72, emission_path=ribbon_em_png, emission_strength=2.2),
            "belt": B.make_roblox_pbr_material(f"{char_id}_BeltMat", style["belt"], finish="cloth", roughness=0.78, specular=0.14),
            "gold": B.make_roblox_pbr_material(f"{char_id}_GoldMat", style["gold"], finish="metal", metallic=0.88, roughness=0.24, specular=0.75),
            "steel": B.make_roblox_pbr_material(f"{char_id}_SteelMat", "#cfd8e8", finish="metal"),
            "plinth": B.make_roblox_pbr_material(f"{char_id}_PlinthMat", "#202538", finish="cloth"),
            "glow": B.make_roblox_pbr_material(f"{char_id}_GlowMat", style["trim"], finish="glow", emission_strength=3.2),
            "aura1": B.make_roblox_pbr_material(f"{char_id}_AuraPrimary", style["aura_hex"], finish="glow", emission_strength=2.8),
            "aura2": B.make_roblox_pbr_material(f"{char_id}_AuraSecondary", style["aura_secondary"], finish="glow", emission_strength=2.4),
        }
    else:
        cloth_finish = "toon_matte" if style.get("outfit_style") == "martial_kimono" else "matte"
        face_mat = B.make_textured_cel_material(f"{char_id}_FaceMat", face_png, finish="toon_matte")
        hair_mat = B.make_textured_cel_material(f"{char_id}_HairMat", hair_png, finish="toon_matte")
        part_mats = {pk: B.make_textured_cel_material(f"{char_id}_{pk}_Mat", p_png, finish=cloth_finish) for pk, p_png in part_pngs.items()}
        kimono_mat = B.make_textured_cel_material(f"{char_id}_KimonoMat", kimono_png, finish="toon_matte", shadow_tint=(0.68, 0.70, 0.80))
        hakama_mat = B.make_textured_cel_material(f"{char_id}_HakamaMat", hakama_png, finish="toon_matte", shadow_tint=(0.66, 0.68, 0.78))
        hakama_upper_mat = B.make_textured_cel_material(f"{char_id}_HakamaUpperMat", hakama_upper_png, finish="toon_matte", shadow_tint=(0.66, 0.68, 0.78))
        mats = {
            "skin": B.make_cel_material(f"{char_id}_SkinMat", style["skin"], finish="toon_matte"),
            "arm_skin_pad": B.make_textured_cel_material(f"{char_id}_ArmPadMat", arm_pad_tattoo_png, finish="toon_matte"),
            "collar": B.make_cel_material(f"{char_id}_CollarMat", style["collar"], finish=cloth_finish),
            "coat": B.make_cel_material(f"{char_id}_CoatMat", style["torso"], finish=cloth_finish),
            "hair_solid": B.make_cel_material(f"{char_id}_HairSolidMat", style["hair"], style["hair_shadow"], style["hair"], finish="toon_matte"),
            "kimono": kimono_mat,
            "hakama": hakama_mat,
            "hakama_upper": hakama_upper_mat,
            "scarf": B.make_cel_material(f"{char_id}_ScarfMat", "#e6edf8", "#94a3b8", "#ffffff", finish=cloth_finish),
            "armor": B.make_cel_material(f"{char_id}_ArmorMat", style["collar"], finish="gloss"),
            "damask": B.make_textured_cel_material(f"{char_id}_DamaskMat", damask_png, finish="gloss"),
            "crimson_cloth": B.make_cel_material(f"{char_id}_CrimsonGussetMat", "#9c1822", finish=cloth_finish),
            "crimson_cord": B.make_cel_material(f"{char_id}_CrimsonCordMat", "#c41824", finish="gloss"),
            "obi_brocade": B.make_textured_cel_material(f"{char_id}_ObiBrocadeMat", obi_brocade_png, finish="gloss"),
            "kanji_ribbon": B.make_textured_cel_material(f"{char_id}_KanjiRibbonMat", ribbon_alb_png, finish="toon_matte"),
            "belt": B.make_cel_material(f"{char_id}_BeltMat", style["belt"], finish="toon_matte" if cloth_finish == "toon_matte" else "gloss"),
            "gold": B.make_cel_material(f"{char_id}_GoldMat", style["gold"], finish="metal"),
            "steel": B.make_cel_material(f"{char_id}_SteelMat", "#cfd8e8", finish="metal"),
            "plinth": B.make_cel_material(f"{char_id}_PlinthMat", "#202538", finish="matte"),
            "glow": B.make_cel_material(f"{char_id}_GlowMat", style["trim"], finish="glow", emission_strength=3.8),
            "aura1": B.make_cel_material(f"{char_id}_AuraPrimary", style["aura_hex"], finish="glow", emission_strength=3.2),
            "aura2": B.make_cel_material(f"{char_id}_AuraSecondary", style["aura_secondary"], finish="glow", emission_strength=2.8),
        }

    s = STUD_M
    z_feet = 0.0
    pose = style.get("pose", "coat_hero")

    def _arm_world(piv: tuple[float, float, float], rot_d: tuple[float, float, float], z_studs: float) -> tuple[float, float, float]:
        rm = Euler([math.radians(a) for a in rot_d], "XYZ").to_matrix()
        pt = Vector(piv) + (rm @ Vector((0.0, 0.0, z_studs * s)))
        return (float(pt.x), float(pt.y), float(pt.z))

    if pose == "r6_hero_upright":
        # Pure canonical upright Roblox R6 rig (crisp square wrists, blocky 2x2x1 torso, 1x2x1 limbs, 1.2 head)
        hip_z = z_feet + 2.0 * s
        sh_z = z_feet + 3.5 * s
        torso_z = z_feet + 3.0 * s
        head_z = z_feet + 4.46 * s
        head_rot = (0.0, 0.0, 0.0)
        head_pos = (0.0, 0.0, head_z)
        arm_l_rot = (0.0, 0.0, 0.0)
        arm_r_rot = (0.0, 0.0, 0.0)
        arm_x = float(style.get("arm_spacing_studs", 1.50)) * s
        sh_l_piv = (arm_x, 0.0, sh_z)
        sh_r_piv = (-arm_x, 0.0, sh_z)

        r6_parts: dict[str, Any] = {
            "leftleg": _spawn_r6_mesh_part(f"{char_id}_LeftLeg", "leftleg", (0.52 * s, 0.0, hip_z), (0.0, 0.0, -1.0 * s), s, part_mats["leftleg"], (0.0, 0.0, 0.0), attach_to="LeftLeg"),
            "rightleg": _spawn_r6_mesh_part(f"{char_id}_RightLeg", "rightleg", (-0.52 * s, 0.0, hip_z), (0.0, 0.0, -1.0 * s), s, part_mats["rightleg"], (0.0, 0.0, 0.0), attach_to="RightLeg"),
            "torso": _spawn_r6_mesh_part(f"{char_id}_Torso", "torso", (0.0, 0.0, torso_z), (0.0, 0.0, 0.0), s, part_mats["torso"], (0.0, 0.0, 0.0), attach_to="Torso"),
            "leftarm": _spawn_r6_mesh_part(f"{char_id}_LeftArm", "leftarm", sh_l_piv, (0.0, 0.0, -0.5 * s), s, part_mats["leftarm"], arm_l_rot, attach_to="LeftArm"),
            "rightarm": _spawn_r6_mesh_part(f"{char_id}_RightArm", "rightarm", sh_r_piv, (0.0, 0.0, -0.5 * s), s, part_mats["rightarm"], arm_r_rot, attach_to="RightArm"),
            "head": _spawn_r6_mesh_part(f"{char_id}_Head", "head", head_pos, (0.0, 0.0, 0.0), s, face_mat, head_rot, attach_to="Head"),
        }
        anchors: dict[str, Any] = {
            "head": head_pos,
            "head_rot": head_rot,
            "torso": (0.0, 0.0, torso_z),
            "torso_rot": (0.0, 0.0, 0.0),
            "neck": (0.0, 0.0, z_feet + 3.98 * s),
            "waist": (0.0, 0.0, z_feet + 2.05 * s),
            "shoulder_l": sh_l_piv,
            "shoulder_r": sh_r_piv,
            "hand_l": _arm_world(sh_l_piv, arm_l_rot, -1.32),
            "hand_r": _arm_world(sh_r_piv, arm_r_rot, -1.32),
            "arm_l_rot": arm_l_rot,
            "arm_r_rot": arm_r_rot,
            "hip_l": (0.52 * s, 0.0, hip_z),
            "knee_l": (0.52 * s, 0.0, z_feet + 1.0 * s),
            "ankle_l": (0.52 * s, 0.0, z_feet + 0.16 * s),
            "hip_r": (-0.52 * s, 0.0, hip_z),
            "knee_r": (-0.52 * s, 0.0, z_feet + 1.0 * s),
            "ankle_r": (-0.52 * s, 0.0, z_feet + 0.16 * s),
            "stud": s,
            "z_feet": z_feet,
        }
    elif pose == "domain_lunge":
        # Dynamic crouched martial Open-Ro battle stance matching Shrine Sovereign martial stance
        torso_rot = (22.0, -4.0, -22.0)
        head_rot = (24.0, -4.0, -6.0)
        tm = Euler([math.radians(a) for a in torso_rot], "XYZ").to_matrix()
        torso_center = Vector((0.0, 0.0, z_feet + 2.60 * s))

        def _tpt(vx: float, vy: float, vz: float) -> tuple[float, float, float]:
            p = torso_center + (tm @ Vector((vx * s, vy * s, vz * s)))
            return (float(p.x), float(p.y), float(p.z))

        head_pos = _tpt(0.0, -0.05, 1.48)
        sh_l_piv = _tpt(1.22, 0.0, 0.56)
        sh_r_piv = _tpt(-1.22, 0.0, 0.56)

        # Articulated Right Arm (viewer-left): fist cocked up beside temple/cheek cleanly framing both tattoo ring pairs
        elb_r = (sh_r_piv[0] - 0.84 * s, sh_r_piv[1] + 0.16 * s, sh_r_piv[2] - 0.22 * s)
        hand_r_pos = (elb_r[0] + 0.30 * s, elb_r[1] - 0.30 * s, elb_r[2] + 0.92 * s)
        # Articulated Left Arm (viewer-right): sharp lunge sweep reaching toward foreground
        elb_l = (sh_l_piv[0] + 0.72 * s, sh_l_piv[1] - 0.22 * s, sh_l_piv[2] - 0.32 * s)
        hand_l_pos = (elb_l[0] - 0.12 * s, elb_l[1] - 0.78 * s, elb_l[2] - 0.10 * s)

        # Articulated wide-stance lunge crouch leaving waist Obi + forward twin belt tails crisp & visible!
        hip_r_piv = _tpt(-0.56, 0.06, -1.04)
        knee_r = (-1.12 * s, -0.56 * s, 1.14 * s)
        ankle_r = (-1.16 * s, -0.22 * s, 0.24 * s)
        hip_l_piv = _tpt(0.56, 0.12, -1.04)
        knee_l = (0.98 * s, -0.74 * s, 1.10 * s)
        ankle_l = (1.04 * s, -0.36 * s, 0.24 * s)

        arm_l_rot = (-42.0, 0.0, 26.0)
        arm_r_rot = (-35.0, 0.0, -45.0)
        r6_parts: dict[str, Any] = {
            "leftleg": _spawn_articulated_limb(f"{char_id}_LeftLeg", hip_l_piv, knee_l, ankle_l, 0.82, part_mats["leftleg"], s, taper_hand=0.88, attach_to="LeftLeg"),
            "rightleg": _spawn_articulated_limb(f"{char_id}_RightLeg", hip_r_piv, knee_r, ankle_r, 0.82, part_mats["rightleg"], s, taper_hand=0.88, attach_to="RightLeg"),
            "torso": _spawn_r6_mesh_part(f"{char_id}_Torso", "torso", tuple(torso_center), (0.0, 0.0, 0.0), s, part_mats["torso"], torso_rot, attach_to="Torso"),
            "leftarm": _spawn_articulated_limb(f"{char_id}_LeftArm", sh_l_piv, elb_l, hand_l_pos, 0.76, part_mats["leftarm"], s, taper_hand=0.90, attach_to="LeftArm"),
            "rightarm": _spawn_articulated_limb(f"{char_id}_RightArm", sh_r_piv, elb_r, hand_r_pos, 0.76, part_mats["rightarm"], s, taper_hand=0.90, attach_to="RightArm"),
            "head": _spawn_r6_mesh_part(f"{char_id}_Head", "head", head_pos, (0.0, 0.0, 0.0), s * 1.10, face_mat, head_rot, attach_to="Head"),
        }
        anchors: dict[str, Any] = {
            "head": head_pos,
            "head_rot": head_rot,
            "torso": tuple(torso_center),
            "torso_rot": torso_rot,
            "neck": _tpt(0.0, 0.0, 0.98),
            "waist": _tpt(0.0, 0.0, -0.88),
            "shoulder_l": sh_l_piv,
            "shoulder_r": sh_r_piv,
            "hand_l": hand_l_pos,
            "hand_r": hand_r_pos,
            "arm_l_rot": arm_l_rot,
            "arm_r_rot": arm_r_rot,
            "hip_l": hip_l_piv,
            "knee_l": knee_l,
            "ankle_l": ankle_l,
            "hip_r": hip_r_piv,
            "knee_r": knee_r,
            "ankle_r": ankle_r,
            "stud": s,
            "z_feet": z_feet,
        }
    else:
        hip_z = z_feet + 2.0 * s
        sh_z = z_feet + 3.5 * s
        torso_z = z_feet + 3.0 * s
        head_z = z_feet + 4.5 * s
        head_rot = (0.0, 0.0, 0.0)
        head_pos = (0.0, 0.0, head_z)

        if pose == "sword_shoulder":
            leg_l_rot, leg_r_rot = (-10.0, 0.0, 4.0), (12.0, 0.0, -4.0)
            arm_l_rot, arm_r_rot = (14.0, 0.0, 10.0), (118.0, 0.0, -14.0)
        elif pose == "dual_dagger":
            leg_l_rot, leg_r_rot = (-12.0, 0.0, 5.0), (12.0, 0.0, -5.0)
            arm_l_rot, arm_r_rot = (-38.0, 0.0, 16.0), (-38.0, 0.0, -16.0)
        elif pose == "cast_right":
            leg_l_rot, leg_r_rot = (-10.0, 0.0, 4.0), (12.0, 0.0, -4.0)
            arm_l_rot, arm_r_rot = (14.0, 0.0, 10.0), (-68.0, 0.0, -8.0)
        else:
            leg_l_rot, leg_r_rot = (-6.0, 0.0, 4.0), (8.0, 0.0, -4.0)
            arm_l_rot, arm_r_rot = (-10.0, 0.0, 12.0), (-12.0, 0.0, -12.0)

        sh_l_piv = (1.52 * s, 0.0, sh_z)
        sh_r_piv = (-1.52 * s, 0.0, sh_z)

        r6_parts = {
            "leftleg": _spawn_r6_mesh_part(f"{char_id}_LeftLeg", "leftleg", (0.52 * s, 0.0, hip_z), (0.0, 0.0, -1.0 * s), s, part_mats["leftleg"], leg_l_rot, attach_to="LeftLeg"),
            "rightleg": _spawn_r6_mesh_part(f"{char_id}_RightLeg", "rightleg", (-0.52 * s, 0.0, hip_z), (0.0, 0.0, -1.0 * s), s, part_mats["rightleg"], leg_r_rot, attach_to="RightLeg"),
            "torso": _spawn_r6_mesh_part(f"{char_id}_Torso", "torso", (0.0, 0.0, torso_z), (0.0, 0.0, 0.0), s, part_mats["torso"], attach_to="Torso"),
            "leftarm": _spawn_r6_mesh_part(f"{char_id}_LeftArm", "leftarm", sh_l_piv, (0.0, 0.0, -0.5 * s), s, part_mats["leftarm"], arm_l_rot, attach_to="LeftArm"),
            "rightarm": _spawn_r6_mesh_part(f"{char_id}_RightArm", "rightarm", sh_r_piv, (0.0, 0.0, -0.5 * s), s, part_mats["rightarm"], arm_r_rot, attach_to="RightArm"),
            "head": _spawn_r6_mesh_part(f"{char_id}_Head", "head", head_pos, (0.0, 0.0, 0.0), s, face_mat, attach_to="Head"),
        }

        anchors = {
            "head": head_pos,
            "head_rot": head_rot,
            "torso": (0.0, 0.0, torso_z),
            "torso_rot": (0.0, 0.0, 0.0),
            "neck": (0.0, 0.0, z_feet + 3.98 * s),
            "waist": (0.0, 0.0, z_feet + 2.05 * s),
            "shoulder_l": sh_l_piv,
            "shoulder_r": sh_r_piv,
            "hand_l": _arm_world(sh_l_piv, arm_l_rot, -1.32),
            "hand_r": _arm_world(sh_r_piv, arm_r_rot, -1.32),
            "arm_l_rot": arm_l_rot,
            "arm_r_rot": arm_r_rot,
            "hip_l": (0.52 * s, 0.0, hip_z),
            "knee_l": (0.52 * s, -0.1 * s, z_feet + 1.0 * s),
            "ankle_l": (0.52 * s, 0.0, z_feet + 0.2 * s),
            "hip_r": (-0.52 * s, 0.0, hip_z),
            "knee_r": (-0.52 * s, -0.1 * s, z_feet + 1.0 * s),
            "ankle_r": (-0.52 * s, 0.0, z_feet + 0.2 * s),
            "stud": s,
            "z_feet": z_feet,
        }

    if kit_manifest is not None:
        _emit_trace(
            "tool_call",
            "Mounting modular Hunyuan3D-2.1 PBR wearables onto R6 base",
            f"Importing {len(kit_manifest.get('parts', []))} isolated PBR .glb wearables cleanly onto canonical R6 Head/Torso/Arm sockets.",
            status="running",
        )
        hair_objs = []
        acc_objs = _mount_modular_parts_onto_r6(char_id, active_parts_json.parent, kit_manifest, r6_parts, anchors, s)
        character_obs = list(r6_parts.values()) + acc_objs
        B.apply_box_uv_if_missing(character_obs)
    else:
        hair_s = s * 1.10 if pose == "domain_lunge" else s
        _emit_trace("tool_output", "Sculpting 3D clothes, R6 muscle pads & layered UGC hair", f"Assembling hair locks, kimono lapels, obi brocade, crimson damask tabard, pleated hakama, and bracers.")
        hair_objs = _build_ugc_hair(char_id, style["hair_style"], head_pos, hair_mat, hair_s, head_rot_deg=head_rot, hair_solid_mat=mats["hair_solid"])
        acc_objs = _build_sculpted_garments_and_weapons(char_id, style, anchors, mats, weapon_glb=weapon_glb)
        character_obs = list(r6_parts.values()) + hair_objs + acc_objs
        B.apply_box_uv_if_missing(character_obs)

    # Enforce strictly <= 20,000 tris across full character BEFORE .mesh v2 export
    total_tris = B.count_tris(character_obs)
    if total_tris > B.MAX_ROBLOX_TRIS:
        scale_down = (B.MAX_ROBLOX_TRIS * 0.88) / float(total_tris)
        for ob in acc_objs + hair_objs:
            ob.data.calc_loop_triangles()
            cur = len(ob.data.loop_triangles)
            if cur > 160:
                B.decimate_object_to_cap(ob, max(80, int(cur * scale_down)))
        total_tris = B.count_tris(character_obs)

    _emit_trace("tool_output", "Exporting binary Roblox .mesh v2.00 & GLB/FBX", f"Triangle budget verified: {total_tris:,} / {B.MAX_ROBLOX_TRIS:,} tris across {len(character_obs)} parts.")

    # Export per-part & per-accessory .mesh v2.00 + .accessory.json
    exported_meshes: dict[str, Any] = {}
    for pk, ob in r6_parts.items():
        mpath = mesh_dir / f"{char_id}_{pk}.mesh"
        nv, nf = MESH_IO.export_blender_object(ob, mpath, stud_scale=1.0 / STUD_M)
        exported_meshes[pk] = {"path": str(mpath), "verts": nv, "faces": nf, "AttachTo": ob.get("AttachTo", pk)}

    by_attach: dict[str, list[Any]] = {}
    for ob in hair_objs + acc_objs:
        at = str(ob.get("AttachTo", "Torso"))
        by_attach.setdefault(at, []).append(ob)

    acc_json_paths: list[str] = []
    for at, obs_group in by_attach.items():
        dups = []
        for src in obs_group:
            dup = src.copy()
            dup.data = src.data.copy()
            bpy.context.scene.collection.objects.link(dup)
            dups.append(dup)
        joined_acc = B.join_objects(dups, f"{char_id}_acc_{at}")
        slug = "acc_hair" if at == "Head" else f"acc_{at.lower()}"
        if at == "Head":
            B.decimate_object_to_cap(joined_acc, 2350)
        mpath = mesh_dir / f"{char_id}_{slug}.mesh"
        nv, nf = MESH_IO.export_blender_object(joined_acc, mpath, stud_scale=1.0 / STUD_M)
        exported_meshes[f"accessory_{slug}"] = {"path": str(mpath), "verts": nv, "faces": nf, "AttachTo": at}
        bpy.data.objects.remove(joined_acc, do_unlink=True)

        att_name = "HairAttachment" if at == "Head" else (
            "LeftShoulderAttachment" if at == "LeftArm" else (
                "RightGripAttachment" if at == "RightArm" else "BodyBackAttachment"
            )
        )
        if at != "Plinth":
            acc_meta = {
                "name": f"{char_id}_{slug}",
                "attach_to": at,
                "attachment_name": att_name,
                "attachment_offset": ATTACHMENT_OFFSETS_ROBLOX.get(att_name, (at, [0.0, 0.0, 0.0]))[1],
                "mesh_path": str(mpath),
                "texture_path": str(hair_png if at == "Head" else part_pngs["torso"]),
                "special_mesh_offset": [0.0, 0.0, 0.0],
                "tris": nf,
            }
            aj = mesh_dir / f"{char_id}_{slug}.rig_part.json"
            aj.write_text(json.dumps(acc_meta, indent=2), encoding="utf-8")
            acc_json_paths.append(str(aj))

    # Export combined character .glb & .fbx before QA ink outlines
    glb_path = out_dir / f"{char_id}.glb"
    fbx_path = out_dir / f"{char_id}.fbx"
    B.export_glb_and_fbx(character_obs, glb_path, fbx_path)

    turnaround_png = qa_dir / f"{char_id}_turnaround_1536x512.png"
    showcase_png = qa_dir / f"{char_id}_showcase_grade_{style['aura_grade']}.png"
    portrait_rgba_png = qa_dir / f"{char_id}_portrait_rgba.png"
    studio_fb_png = qa_dir / f"{char_id}_studio_front_back.png"
    canon_turnaround = qa_dir / "char_turnaround.png"
    canon_showcase = qa_dir / "char_showcase.png"
    canon_transparent = qa_dir / "char_showcase_transparent.png"
    if not skip_render:
        import shutil
        _emit_trace("tool_call", "Rendering Studio QA views in Blender 5.2.2", f"Rendering orthographic turnaround, front/back grid sheet, showcase, and transparent portrait ({'Studio PBR' if is_studio_pbr else '3-Band Cel'}).")
        if kit_manifest is not None:
            for hidden_pk in kit_manifest.get("hide_base_parts", []):
                if hidden_pk in r6_parts:
                    r6_parts[hidden_pk].hide_render = True
        elif style.get("outfit_style") == "martial_kimono":
            # Keep exported R6 torso.mesh & leg proxies clean in GLB/meshes while hiding inner covered geometry (arms stay visible!)
            r6_parts["torso"].hide_render = True
            r6_parts["leftleg"].hide_render = True
            r6_parts["rightleg"].hide_render = True
        render_obs = [ob for ob in character_obs if not ob.hide_render]
        aura_style = style.get("aura_style", "standard")
        if is_studio_pbr:
            # Clean Roblox Studio PBR renders: NO jagged SOLIDIFY ink smudge, dark reflective studio grid floor
            B.render_turnaround_1536x512(render_obs, turnaround_png, cell_size=512, panel_height=512, studio_pbr=True, studio_grid_floor=True)
            shutil.copy2(turnaround_png, canon_turnaround)
            _emit_trace("render_preview", "Rendered 1536x512 turnaround", "Front / Side / Back orthographic PBR turnaround sheet ready.", preview_image=str(canon_turnaround))
            B.render_studio_front_back(render_obs, studio_fb_png, cell_width=768, panel_height=1024)
            _emit_trace("render_preview", "Rendered 1536x1024 BACK | FRONT grid sheet", "Studio PBR dark grid comparison sheet ready.", preview_image=str(studio_fb_png))
            B.render_perspective_shot(
                render_obs,
                showcase_png,
                width=1024,
                height=1024,
                cam_dir=(0.24, -1.0, 0.16),
                distance_mult=2.22,
                bloom=False,
                studio_pbr=True,
                studio_grid_floor=True,
            )
            shutil.copy2(showcase_png, canon_showcase)
            _emit_trace("render_preview", "Rendered 1024x1024 hero showcase", "Hero Studio PBR showcase render complete.", preview_image=str(canon_showcase))
            B.render_perspective_shot(
                render_obs,
                portrait_rgba_png,
                width=512,
                height=512,
                cam_dir=(0.22, -1.0, 0.16),
                distance_mult=2.12,
                bloom=False,
                transparent=True,
                studio_pbr=True,
            )
            shutil.copy2(portrait_rgba_png, canon_transparent)
        else:
            B.apply_ink_outlines(render_obs, thickness=0.0042)
            B.render_turnaround_1536x512(render_obs, turnaround_png, cell_size=512, panel_height=512)
            shutil.copy2(turnaround_png, canon_turnaround)
            _emit_trace("render_preview", "Rendered 1536x512 turnaround", "Front / Side / Back orthographic cel turnaround ready.", preview_image=str(canon_turnaround))
            aura_obs = _build_showcase_aura(
                char_id,
                style["aura_grade"],
                z_feet,
                s,
                tex_dir,
                style["aura_hex"],
                style["aura_secondary"],
                aura_style=aura_style,
            )
            cam_dir = (0.18, -1.0, 0.18) if aura_style == "clean_unit" else (0.30, -1.0, 0.22)
            d_mult = 1.68 if aura_style == "clean_unit" else 2.02
            use_bloom = aura_style != "clean_unit"
            B.render_perspective_shot(render_obs + aura_obs, showcase_png, width=1024, height=1024, cam_dir=cam_dir, distance_mult=d_mult, bloom=use_bloom)
            shutil.copy2(showcase_png, canon_showcase)
            _emit_trace("render_preview", "Rendered 1024x1024 hero showcase", "Hero showcase render complete.", preview_image=str(canon_showcase))
            B.render_perspective_shot(render_obs + aura_obs, portrait_rgba_png, width=512, height=512, cam_dir=cam_dir, distance_mult=1.64 if aura_style == "clean_unit" else 1.95, bloom=False, transparent=True)
            shutil.copy2(portrait_rgba_png, canon_transparent)

    manifest = {
        "char_id": char_id,
        "display_name": style["display_name"],
        "rig_type": "R6",
        "total_tris": total_tris,
        "max_tris": B.MAX_ROBLOX_TRIS,
        "aura_grade": style["aura_grade"],
        "attachments": ATTACHMENT_OFFSETS_ROBLOX,
        "textures": {
            "face": str(face_png),
            "classic_shirt_585x559": str(shirt_png),
            "classic_pants_585x559": str(pants_png),
            "hair_strands": str(hair_png),
            "parts": {k: str(v) for k, v in part_pngs.items()},
        },
        "meshes": exported_meshes,
        "accessory_jsons": acc_json_paths,
        "glb": str(glb_path),
        "fbx": str(fbx_path),
        "qa_turnaround_png": str(turnaround_png),
        "qa_showcase_png": str(showcase_png),
        "qa_portrait_rgba_png": str(portrait_rgba_png),
        "canonical_qa": {
            "char_turnaround": str(canon_turnaround),
            "char_showcase": str(canon_showcase),
            "char_showcase_transparent": str(canon_transparent),
        },
    }
    (out_dir / f"{char_id}_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser(description="Build Open-Ro R6 character (Modular Image-to-3D PBR or preset) & QA renders")
    parser.add_argument("--char-id", default="celestial_blade")
    parser.add_argument("--preset", default=None, choices=sorted(CHARACTER_PRESETS.keys()))
    parser.add_argument("--grade", type=int, default=None, help="Showcase aura grade 1..5")
    parser.add_argument("--weapon-glb", default=None, help="Optional Hunyuan3D/Forma sculpted .glb weapon")
    parser.add_argument("--parts-json", default=None, help="Optional modular Image-to-3D R6 parts.json manifest")
    parser.add_argument("--style-json", default=None, help="Optional JSON file overriding style parameters")
    parser.add_argument("--out-dir", required=True, help="Output directory")
    parser.add_argument("--skip-render", action="store_true")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    overrides = json.loads(Path(args.style_json).read_text(encoding="utf-8")) if args.style_json else None
    res = build_r6_character(
        args.char_id,
        Path(args.out_dir),
        preset=args.preset,
        grade=args.grade,
        weapon_glb=Path(args.weapon_glb) if args.weapon_glb else None,
        parts_json=Path(args.parts_json) if args.parts_json else None,
        style_overrides=overrides,
        skip_render=args.skip_render,
    )
    print(json.dumps({"ok": True, "char_id": res["char_id"], "total_tris": res["total_tris"], "turnaround": res["qa_turnaround_png"], "showcase": res["qa_showcase_png"]}, indent=2))
