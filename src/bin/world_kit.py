#!/usr/bin/env python3
"""OpenRO v2.0.1 Roblox Studio World, Architecture & PBR Kit (Blender 5.x).

Generates UV-mapped Roblox FileMesh v2.00 (.mesh) + paired PBR texture atlases:
  - <asset>.png           (albedo copy for MeshPart.TextureID compatibility)
  - <asset>_albedo.png    (2x2 quadrant stylized sRGB albedo)
  - <asset>_normal.png    (2x2 tangent-space normal map derived from material heightfield)
  - <asset>_roughness.png (2x2 PBR roughness map for SurfaceAppearance)

Canonical Studio biome presets (`--theme`):
  - sanctuary (13 assets, default sunlit sanctuary + hero hair crowns)
  - harbor    (8 assets, coastal harbor & archipelago)
  - metro     (8 assets, twilight urban district)
  - citadel   (8 assets, obsidian bastion vault)
  - valley    (8 assets, lush highland valley ruins)
  - skyisland (8 assets, floating sky islands)

Usage:
  /usr/bin/blender --background --python world_kit.py -- --out-dir <dir> [--theme sanctuary] [--assets a,b] [--tex-size 512]
"""

import argparse
import json
import math
import os
import struct
import sys
import time
import zlib

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector


SANCTUARY_DEFAULT_ASSETS = [
    "sanctuary_sanctum_hall",
    "sanctuary_marble_colonnade",
    "sanctuary_arched_bridge",
    "sanctuary_craggy_cliff",
    "sanctuary_cypress_cluster",
    "sanctuary_olive_tree",
    "sanctuary_summon_altar",
    "sanctuary_brazier_post",
    "sanctuary_amphora_cluster",
    "sanctuary_terrace_planter",
    "sanctuary_hero_crown_crest",
    "sanctuary_hero_swept_lock",
    "sanctuary_hero_laurel_braid",
]


def write_png_rgb(path: str, rgb: np.ndarray) -> None:
    """Write uint8 (H, W, 3) RGB array as an 8-bit PNG using stdlib zlib."""
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(data)


def _pattern_fields(half: int, spec: dict, yy: np.ndarray, xx: np.ndarray, yn: np.ndarray, xn: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (albedo_rgb float32, height 0..1 float32, roughness 0..1 float32) for one quadrant."""
    base = np.array(spec["base"], dtype=np.float32)
    hi = np.array(spec.get("hi", np.clip(base * 1.18, 0, 255)), dtype=np.float32)
    lo = np.array(spec.get("lo", base * 0.72), dtype=np.float32)
    pattern = spec.get("pattern", "stone")

    t = np.clip(1.0 - yn * 0.85, 0.0, 1.0)
    tile = lo[None, None, :] * (1.0 - t[:, :, None]) + hi[None, None, :] * t[:, :, None]
    height = np.full((half, half), 0.65, dtype=np.float32)
    rough = np.full((half, half), float(spec.get("rough", 0.58)), dtype=np.float32)

    if pattern == "marble":
        row = (yy // 32).astype(np.int32)
        seam = ((yy % 32) < 2) | (((xx + (row % 2) * 32) % 64) < 2)
        vein = np.sin(xn * 9.0 + yn * 5.0 + np.sin(xn * 14.0) * 0.7)
        vein_mask = np.abs(vein) < 0.09
        tile = np.where(vein_mask[:, :, None], lo[None, None, :] * 0.88 + 18.0, tile)
        tile[seam] = lo * 0.70
        height = np.where(seam, 0.20, 0.75 + 0.06 * vein)
        rough = np.where(seam, 0.72, 0.30)
    elif pattern == "planks":
        seam = ((yy % 32) < 2) | (((xx + (yy // 32) * 48) % 96) < 2)
        grain = np.sin(xx * 0.25 + np.sin(yy * 0.12) * 2.0)
        tile = np.clip(tile + grain[:, :, None] * 6.0, 0, 255)
        tile[seam] = lo * 0.65
        height = np.where(seam, 0.15, 0.65 + 0.12 * grain)
        rough = np.where(seam, 0.88, 0.72 - 0.05 * grain)
    elif pattern == "shingles":
        row = (yy // 24).astype(np.int32)
        row_edge = (yy % 24) < 3
        col_edge = ((xx + (row % 2) * 18) % 36) < 2
        step_shade = (yy % 24) / 24.0
        tile = hi[None, None, :] * (1.0 - step_shade[:, :, None] * 0.35) + lo[None, None, :] * (step_shade[:, :, None] * 0.35)
        tile[row_edge | col_edge] = lo * 0.62
        height = np.where(row_edge | col_edge, 0.18, 0.82 - step_shade * 0.38)
        rough = np.where(row_edge | col_edge, 0.85, 0.64)
    elif pattern == "stone":
        row = (yy // 28).astype(np.int32)
        seam = ((yy % 28) < 2) | (((xx + (row % 2) * 28) % 56) < 2)
        speck = np.sin(xx * 0.41) * np.cos(yy * 0.37)
        tile = np.clip(tile + speck[:, :, None] * 8.0, 0, 255)
        tile[seam] = lo * 0.66
        height = np.where(seam, 0.22, 0.68 + 0.10 * speck)
        rough = np.where(seam, 0.86, 0.70 + 0.08 * speck)
    elif pattern == "lattice":
        border = (yy < 10) | (yy > half - 11) | (xx < 10) | (xx > half - 11)
        grid = ((yy % 42) < 4) | ((xx % 42) < 4)
        glow = np.exp(-((xn - 0.5) ** 2 + (yn - 0.5) ** 2) * 3.0)[:, :, None]
        tile = base[None, None, :] * 0.72 + hi[None, None, :] * (0.28 + 0.32 * glow)
        tile[border | grid] = lo * 0.55
        height = np.where(border | grid, 0.85, 0.38)
        rough = np.where(border | grid, 0.58, 0.22)
    elif pattern == "foliage":
        d1 = np.sin(xx * 0.19 + yy * 0.11) + np.cos(yy * 0.23 - xx * 0.08)
        cel = np.where(d1 > 0.55, 1.0, np.where(d1 > -0.35, 0.5, 0.0))
        tile = lo[None, None, :] * (1.0 - cel[:, :, None]) + hi[None, None, :] * cel[:, :, None]
        height = 0.45 + 0.32 * cel
        rough = 0.68 - 0.12 * cel
    elif pattern == "hair":
        strand = np.sin(xx * 0.45 + np.sin(yn * 5.0) * 1.2)
        band = np.exp(-((yn - 0.34) ** 2) / 0.012)
        tile = base[None, None, :] + strand[:, :, None] * 14.0 + (hi - base)[None, None, :] * (band[:, :, None] * 0.85)
        tile = np.where(yn[:, :, None] > 0.76, lo[None, None, :], tile)
        height = 0.55 + 0.18 * strand
        rough = 0.38 - 0.12 * band
    elif pattern == "cliff":
        crevice = np.sin(xn * 17.0 + np.sin(yn * 6.5) * 1.15) * 0.6 + np.cos(xn * 33.0 - yn * 3.5) * 0.4
        rock_shade = np.where(crevice > 0.28, 0.72, np.where(crevice > -0.25, 0.48, 0.22))
        grass_edge = 0.21 + 0.055 * np.sin(xn * 11.5) + 0.025 * np.cos(xn * 23.0)
        is_grass = yn < grass_edge
        moss_vein = (yn < grass_edge + 0.14) & (crevice > 0.15)
        grass_hi = np.array(spec.get("cap", hi), dtype=np.float32)
        moss_lo = grass_hi * 0.76
        rock_col = lo[None, None, :] * (1.0 - rock_shade[:, :, None]) + hi[None, None, :] * rock_shade[:, :, None]
        tile = np.where(
            is_grass[:, :, None],
            grass_hi[None, None, :],
            np.where(moss_vein[:, :, None], moss_lo[None, None, :], rock_col),
        )
        height = np.where(is_grass, 0.78, 0.40 + 0.35 * rock_shade)
        rough = np.where(is_grass, 0.66, 0.84)
    elif pattern == "emissive_trim":
        rim = (yy < 12) | (yy > half - 13) | (xx < 12) | (xx > half - 13)
        scan = ((yy % 36) < 3) & ((xn > 0.14) & (xn < 0.86))
        tile = base[None, None, :] * (0.85 + 0.15 * (1.0 - yn[:, :, None]))
        tile[rim | scan] = hi
        height = np.where(rim | scan, 0.88, 0.42)
        rough = np.where(rim | scan, 0.18, 0.36)
    elif pattern == "metal":
        flute = np.sin(xn * 22.0) * 0.5 + 0.5
        tile = lo[None, None, :] * (1.0 - flute[:, :, None]) + hi[None, None, :] * flute[:, :, None]
        height = 0.45 + 0.35 * flute
        rough = 0.22 + 0.12 * (1.0 - flute)

    return np.clip(tile, 0, 255), np.clip(height, 0.0, 1.0), np.clip(rough, 0.05, 0.98)


def make_zone_pbr_maps(tex_size: int, zones: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build matched 2x2 quadrant PBR maps: (albedo_rgb, normal_rgb, roughness_rgb)."""
    half = tex_size // 2
    albedo = np.zeros((tex_size, tex_size, 3), dtype=np.uint8)
    normal = np.zeros((tex_size, tex_size, 3), dtype=np.uint8)
    roughness = np.zeros((tex_size, tex_size, 3), dtype=np.uint8)

    coords = [
        (0, half, 0, half),
        (0, half, half, tex_size),
        (half, tex_size, 0, half),
        (half, tex_size, half, tex_size),
    ]
    yy, xx = np.mgrid[0:half, 0:half].astype(np.float32)
    yn = yy / max(half - 1, 1)
    xn = xx / max(half - 1, 1)

    for idx in range(4):
        y0, y1, x0, x1 = coords[idx]
        spec = zones[idx % len(zones)]
        tile_rgb, h_map, r_map = _pattern_fields(half, spec, yy, xx, yn, xn)

        # Tangent-space finite-difference normal from heightfield inside this quadrant
        gx = np.gradient(h_map, axis=1) * 3.2
        gy = np.gradient(h_map, axis=0) * 3.2
        nz = np.ones_like(gx)
        inv_len = 1.0 / np.sqrt(gx * gx + gy * gy + nz * nz)
        nx = -gx * inv_len
        ny = -gy * inv_len
        nz = nz * inv_len
        n_rgb = np.stack([(nx * 0.5 + 0.5) * 255.0, (ny * 0.5 + 0.5) * 255.0, (nz * 0.5 + 0.5) * 255.0], axis=-1)
        r_byte = (r_map * 255.0)[:, :, None]
        r_rgb = np.repeat(r_byte, 3, axis=2)

        albedo[y0:y1, x0:x1] = tile_rgb.astype(np.uint8)
        normal[y0:y1, x0:x1] = np.clip(n_rgb, 0, 255).astype(np.uint8)
        roughness[y0:y1, x0:x1] = np.clip(r_rgb, 0, 255).astype(np.uint8)

    return albedo, normal, roughness


def zone_uv_bounds(zone_idx: int) -> tuple[float, float, float, float]:
    pad = 0.04
    if zone_idx == 0:
        return (pad, 0.5 - pad, 0.5 + pad, 1.0 - pad)
    if zone_idx == 1:
        return (0.5 + pad, 1.0 - pad, 0.5 + pad, 1.0 - pad)
    if zone_idx == 2:
        return (pad, 0.5 - pad, pad, 0.5 - pad)
    return (0.5 + pad, 1.0 - pad, pad, 0.5 - pad)


def add_box(bm: bmesh.types.BMesh, center: tuple[float, float, float], size: tuple[float, float, float],
            rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0), zone: int = 0, bevel: float = 0.0) -> None:
    mat = Matrix.Translation(Vector(center)) @ Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    for v in verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
        v.co = mat @ v.co
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = zone
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        b_out = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        for nf in b_out.get("faces", []):
            nf.material_index = zone


def add_cone_or_cyl(bm: bmesh.types.BMesh, center: tuple[float, float, float], r1: float, r2: float, height: float,
                    segs: int = 10, rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0), zone: int = 0, smooth: bool = False) -> None:
    mat = Matrix.Translation(Vector(center)) @ Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=height)
    verts = res["verts"]
    for v in verts:
        v.co = mat @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = zone
        f.smooth = smooth and abs(f.normal.z) < 0.92


def add_icosphere(bm: bmesh.types.BMesh, center: tuple[float, float, float], scale: tuple[float, float, float],
                  subdivs: int = 2, rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
                  noise_amp: float = 0.0, seed: int = 0, zone: int = 0, smooth: bool = False) -> None:
    mat = Matrix.Translation(Vector(center)) @ Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdivs, radius=1.0)
    verts = res["verts"]
    for v in verts:
        if noise_amp > 0.0:
            n = 1.0 + noise_amp * (
                0.65 * math.sin(v.co.x * 3.7 + seed) * math.cos(v.co.y * 4.1 - seed * 0.7) * math.sin(v.co.z * 2.7 + seed * 1.3)
                + 0.35 * math.cos(v.co.x * 6.3 - v.co.y * 5.2 + seed * 1.9)
            )
            v.co *= n
        v.co.x *= scale[0]
        v.co.y *= scale[1]
        v.co.z *= scale[2]
        v.co = mat @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = zone
        f.smooth = smooth


def add_classical_column(bm: bmesh.types.BMesh, x: float, y: float, z_base: float, height: float, radius: float = 0.46, zone_col: int = 0, zone_trim: int = 1) -> None:
    """Fluted classical column with square plinth, torus base, echinus + abacus capital."""
    add_box(bm, (x, y, z_base + 0.18), (radius * 2.7, radius * 2.7, 0.36), zone=zone_trim, bevel=0.04)
    add_cone_or_cyl(bm, (x, y, z_base + 0.48), radius * 1.25, radius * 1.05, 0.28, segs=12, zone=zone_col, smooth=True)
    shaft_h = max(1.0, height - 1.1)
    add_cone_or_cyl(bm, (x, y, z_base + 0.62 + shaft_h * 0.5), radius, radius * 0.88, shaft_h, segs=14, zone=zone_col, smooth=True)
    add_cone_or_cyl(bm, (x, y, z_base + height - 0.32), radius * 0.90, radius * 1.30, 0.28, segs=12, zone=zone_trim, smooth=True)
    add_box(bm, (x, y, z_base + height - 0.10), (radius * 2.8, radius * 2.8, 0.22), zone=zone_trim, bevel=0.04)


def add_gabled_roof(bm: bmesh.types.BMesh, z_base: float, width: float, depth: float, height: float,
                    overhang: float = 0.85, zone_roof: int = 2, zone_trim: int = 1) -> None:
    """Overhanging classical temple pediment / hipped eave roof with stepped cornice."""
    hw = width * 0.5 + overhang
    hd = depth * 0.5 + overhang
    add_box(bm, (0.0, 0.0, z_base + 0.22), (hw * 2.04, hd * 2.04, 0.44), zone=zone_trim, bevel=0.05)
    pts_bot = [
        Vector((-hw, -hd, z_base + 0.42)),
        Vector((hw, -hd, z_base + 0.42)),
        Vector((hw, hd, z_base + 0.42)),
        Vector((-hw, hd, z_base + 0.42)),
    ]
    pts_top = [
        Vector((-hw * 0.04, -hd * 0.92, z_base + height)),
        Vector((hw * 0.04, -hd * 0.92, z_base + height)),
        Vector((hw * 0.04, hd * 0.92, z_base + height)),
        Vector((-hw * 0.04, hd * 0.92, z_base + height)),
    ]
    vb = [bm.verts.new(p) for p in pts_bot]
    vt = [bm.verts.new(p) for p in pts_top]
    bm.faces.new(list(reversed(vb))).material_index = zone_trim
    for i in range(4):
        inext = (i + 1) % 4
        bm.faces.new((vb[i], vb[inext], vt[inext], vt[i])).material_index = zone_roof
    bm.faces.new(vt).material_index = zone_trim
    # Crown ridge & corner acroteria finials
    add_box(bm, (0.0, 0.0, z_base + height + 0.18), (0.45, hd * 1.92, 0.36), zone=zone_trim, bevel=0.04)
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        add_box(bm, (sx * hw * 0.94, sy * hd * 0.94, z_base + 0.68), (0.55, 0.55, 0.55), zone=zone_trim, bevel=0.06)


def add_upturned_roof(bm: bmesh.types.BMesh, z_base: float, width: float, depth: float, height: float,
                      overhang: float = 0.9, flare: float = 0.38, zone_roof: int = 2, zone_trim: int = 1) -> None:
    """Stepped hipped pavilion roof with swept corner eaves."""
    hw = width * 0.5 + overhang
    hd = depth * 0.5 + overhang
    rw = width * 0.34
    rd = depth * 0.34
    rings = [
        (z_base + flare * 0.55, hw, hd),
        (z_base + height * 0.48, (hw + rw) * 0.48, (hd + rd) * 0.48),
        (z_base + height, rw * 0.72, rd * 0.72),
    ]
    ring_verts = []
    for rz, rx, ry in rings:
        pts = [
            Vector((-rx, -ry, rz + (flare if rz == rings[0][0] else 0.0))),
            Vector((0.0, -ry * 0.94, rz)),
            Vector((rx, -ry, rz + (flare if rz == rings[0][0] else 0.0))),
            Vector((rx * 0.96, 0.0, rz)),
            Vector((rx, ry, rz + (flare if rz == rings[0][0] else 0.0))),
            Vector((0.0, ry * 0.94, rz)),
            Vector((-rx, ry, rz + (flare if rz == rings[0][0] else 0.0))),
            Vector((-rx * 0.96, 0.0, rz)),
        ]
        ring_verts.append([bm.verts.new(p) for p in pts])

    for r_i in range(len(ring_verts) - 1):
        a, b = ring_verts[r_i], ring_verts[r_i + 1]
        n = len(a)
        for j in range(n):
            jn = (j + 1) % n
            bm.faces.new((a[j], a[jn], b[jn], b[j])).material_index = zone_roof
    bm.faces.new(list(reversed(ring_verts[0]))).material_index = zone_trim
    bm.faces.new(ring_verts[-1]).material_index = zone_roof
    add_box(bm, (0.0, 0.0, z_base + height + 0.16), (rw * 1.45, 0.38, 0.34), zone=zone_trim, bevel=0.04)


def add_sculpted_crag(bm: bmesh.types.BMesh, seed: int, width: float, depth: float, height: float,
                      zone_rock: int = 0, zone_trim: int = 1, zone_cap: int = 2) -> None:
    """Craggy terraced geological ridge — layered irregular boulders + strata shelves (zero cylindrical bands)."""
    add_box(bm, (0.0, 0.0, 1.4), (width * 0.96, depth * 0.88, 2.8), rot_deg=(0.0, 0.0, 4.0), zone=zone_rock, bevel=0.45)
    add_icosphere(bm, (-width * 0.24, 0.2, height * 0.34), (width * 0.38, depth * 0.44, height * 0.36), subdivs=2, rot_deg=(6, -8, 12), noise_amp=0.28, seed=seed, zone=zone_rock)
    add_icosphere(bm, (width * 0.22, -0.4, height * 0.42), (width * 0.36, depth * 0.40, height * 0.44), subdivs=2, rot_deg=(-7, 9, -15), noise_amp=0.30, seed=seed + 11, zone=zone_rock)
    add_icosphere(bm, (0.0, 0.3, height * 0.66), (width * 0.44, depth * 0.36, height * 0.30), subdivs=2, rot_deg=(5, 4, -8), noise_amp=0.25, seed=seed + 23, zone=zone_cap)
    # Asymmetric terrace ledges & crest stones
    add_box(bm, (-width * 0.18, -depth * 0.22, height * 0.48), (width * 0.42, depth * 0.34, 1.25), rot_deg=(4, -6, 11), zone=zone_trim, bevel=0.18)
    add_box(bm, (width * 0.20, -depth * 0.18, height * 0.72), (width * 0.38, depth * 0.30, 1.05), rot_deg=(-5, 7, -14), zone=zone_cap, bevel=0.16)
    add_icosphere(bm, (0.0, 0.0, height * 0.86), (width * 0.32, depth * 0.28, 1.65), subdivs=2, noise_amp=0.22, seed=seed + 37, zone=zone_cap)


def add_hair_lock(bm: bmesh.types.BMesh, base: tuple[float, float, float], tip: tuple[float, float, float],
                  mid_offset: tuple[float, float, float], width: float, thickness: float, zone: int = 0) -> None:
    """Create a sculpted 3-ring curved tapered stylized hair lock."""
    p0 = Vector(base)
    p2 = Vector(tip)
    p1 = p0.lerp(p2, 0.48) + Vector(mid_offset)
    tangent0 = (p1 - p0).normalized()
    tangent1 = (p2 - p1).normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(tangent0.z) < 0.9 else Vector((1.0, 0.0, 0.0))

    def ring_verts(pt: Vector, tang: Vector, w: float, th: float):
        side = tang.cross(up_ref).normalized()
        normal = side.cross(tang).normalized()
        pts = [pt - side * w, pt + normal * th, pt + side * w, pt - normal * (th * 0.65)]
        return [bm.verts.new(p) for p in pts]

    r0 = ring_verts(p0, tangent0, width, thickness)
    r1 = ring_verts(p1, (tangent0 + tangent1).normalized(), width * 0.68, thickness * 0.72)
    vt = bm.verts.new(p2)
    bm.faces.new(list(reversed(r0))).material_index = zone
    for j in range(4):
        jn = (j + 1) % 4
        bm.faces.new((r0[j], r0[jn], r1[jn], r1[j])).material_index = zone
        bm.faces.new((r1[j], r1[jn], vt)).material_index = zone


def assign_zone_box_uvs(bm: bmesh.types.BMesh) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        u0, u1, v0, v1 = zone_uv_bounds(f.material_index)
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        pts = []
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                pts.append((co.x, co.y))
            elif ax >= ay and ax >= az:
                pts.append((co.y, co.z))
            else:
                pts.append((co.x, co.z))
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(max_x - min_x, 1e-4)
        span_y = max(max_y - min_y, 1e-4)
        for loop, (px, py) in zip(f.loops, pts):
            tx = (px - min_x) / span_x
            ty = (py - min_y) / span_y
            loop[uv_layer].uv = (u0 + tx * (u1 - u0), v0 + ty * (v1 - v0))


def ground_and_center_bmesh(bm: bmesh.types.BMesh) -> None:
    if not bm.verts:
        return
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    min_z = min(zs)
    for v in bm.verts:
        v.co.x -= cx
        v.co.y -= cy
        v.co.z -= min_z


def export_bmesh_to_roblox_v2(bm: bmesh.types.BMesh, path: str) -> tuple[int, int]:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    assign_zone_box_uvs(bm)
    ground_and_center_bmesh(bm)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])

    me = bpy.data.meshes.new("WorldKitTmp")
    bm.to_mesh(me)
    me.calc_loop_triangles()
    uv_layer = me.uv_layers.active.data if me.uv_layers.active else None

    verts_blob = bytearray()
    faces_blob = bytearray()
    vert_map = {}
    vert_count = 0
    face_count = 0

    for tri in me.loop_triangles:
        if tri.area < 1e-8:
            continue
        f_idx = []
        nrm_f = tri.normal
        smooth_tri = tri.use_smooth
        for k in range(3):
            li = tri.loops[k]
            vi = tri.vertices[k]
            co = me.vertices[vi].co
            vno = me.vertices[vi].normal if smooth_tri else nrm_f
            px, py, pz = float(co.x), float(co.z), float(-co.y)
            nx, ny, nz = float(vno.x), float(vno.z), float(-vno.y)
            nlen = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nx, ny, nz = nx / nlen, ny / nlen, nz / nlen
            if uv_layer is not None:
                uv = uv_layer[li].uv
                tu, tv = float(uv.x), float(1.0 - uv.y)
            else:
                tu, tv = 0.0, 0.0
            key = (
                round(px, 5), round(py, 5), round(pz, 5),
                round(nx, 4), round(ny, 4), round(nz, 4),
                round(tu, 5), round(tv, 5),
            )
            idx = vert_map.get(key)
            if idx is None:
                idx = vert_count
                vert_map[key] = idx
                vert_count += 1
                verts_blob.extend(struct.pack("<8f4b", px, py, pz, nx, ny, nz, tu, tv, 127, 0, 0, 127))
            f_idx.append(idx)
        faces_blob.extend(struct.pack("<3I", f_idx[0], f_idx[1], f_idx[2]))
        face_count += 1

    bpy.data.meshes.remove(me)
    header = b"version 2.00\n" + struct.pack("<HBBII", 12, 36, 12, vert_count, face_count)
    with open(path, "wb") as fh:
        fh.write(header)
        fh.write(verts_blob)
        fh.write(faces_blob)
    return vert_count, face_count


# --- SANCTUARY PRESET (Sunlit Sanctuary + Hero Hair Crowns) ---

def build_sanctuary_sanctum_hall() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Stepped marble stylobate + front stairs
    add_box(bm, (0.0, 0.0, 0.55), (15.0, 12.2, 1.1), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 1.35), (13.8, 11.0, 0.6), zone=0, bevel=0.06)
    add_box(bm, (0.0, -6.4, 0.48), (4.6, 1.6, 0.96), zone=3, bevel=0.05)
    add_box(bm, (0.0, -7.1, 0.25), (4.8, 0.9, 0.50), zone=3, bevel=0.04)
    # Cella hall + gilded bronze portal frame
    add_box(bm, (0.0, 0.6, 4.4), (10.6, 8.0, 5.5), zone=0, bevel=0.05)
    add_box(bm, (0.0, -3.45, 3.6), (3.4, 0.45, 4.0), zone=1, bevel=0.04)
    add_box(bm, (0.0, -3.52, 3.4), (2.4, 0.30, 3.4), zone=3)
    # Front portico colonnade
    for cx in (-5.6, -2.8, 2.8, 5.6):
        add_classical_column(bm, cx, -4.4, 1.65, 5.6, radius=0.42, zone_col=0, zone_trim=1)
    for cx in (-5.6, 5.6):
        add_classical_column(bm, cx, 0.0, 1.65, 5.6, radius=0.40, zone_col=0, zone_trim=1)
        add_classical_column(bm, cx, 4.4, 1.65, 5.6, radius=0.40, zone_col=0, zone_trim=1)
    # Entablature & classical gabled temple roof
    add_box(bm, (0.0, -0.1, 7.55), (13.4, 10.6, 0.65), zone=1, bevel=0.05)
    add_gabled_roof(bm, 7.85, 13.0, 10.4, 3.6, overhang=0.9, zone_roof=2, zone_trim=1)
    zones = [
        {"base": [242, 238, 228], "hi": [254, 250, 242], "lo": [202, 194, 178], "pattern": "marble"},
        {"base": [218, 174, 68], "hi": [248, 212, 110], "lo": [154, 114, 34], "pattern": "metal"},
        {"base": [182, 76, 52], "hi": [216, 102, 72], "lo": [126, 46, 30], "pattern": "shingles"},
        {"base": [34, 46, 72], "hi": [92, 208, 246], "lo": [22, 30, 48], "pattern": "lattice"},
    ]
    return bm, zones


def build_sanctuary_marble_colonnade() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.50), (14.4, 5.4, 1.0), zone=3, bevel=0.08)
    for cx in (-5.4, -1.8, 1.8, 5.4):
        add_classical_column(bm, cx, -1.5, 1.0, 5.8, radius=0.38, zone_col=0, zone_trim=1)
        add_classical_column(bm, cx, 1.5, 1.0, 5.8, radius=0.38, zone_col=0, zone_trim=1)
    add_box(bm, (0.0, 0.0, 7.2), (13.6, 4.6, 0.8), zone=0, bevel=0.06)
    add_gabled_roof(bm, 7.6, 13.4, 4.4, 2.2, overhang=0.65, zone_roof=2, zone_trim=1)
    zones = [
        {"base": [240, 236, 226], "hi": [252, 249, 240], "lo": [196, 190, 176], "pattern": "marble"},
        {"base": [214, 168, 62], "hi": [246, 206, 102], "lo": [146, 108, 32], "pattern": "metal"},
        {"base": [48, 114, 176], "hi": [78, 152, 218], "lo": [28, 72, 122], "pattern": "shingles"},
        {"base": [168, 162, 148], "hi": [194, 188, 174], "lo": [118, 112, 102], "pattern": "stone"},
    ]
    return bm, zones


def build_sanctuary_arched_bridge() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    segments = 9
    span = 14.0
    for i in range(segments):
        t = (i / (segments - 1)) - 0.5
        x = t * span
        z = 1.65 * (1.0 - (2.0 * t) ** 2) + 0.55
        pitch = math.degrees(math.atan2(-4.0 * 1.65 * (2.0 * t) / span, 1.0))
        add_box(bm, (x, 0.0, z), (span / segments + 0.25, 5.2, 0.52), rot_deg=(0.0, -pitch, 0.0), zone=0, bevel=0.04)
        for sy in (-2.4, 2.4):
            add_box(bm, (x, sy, z + 0.72), (span / segments + 0.2, 0.34, 0.96), rot_deg=(0.0, -pitch, 0.0), zone=1, bevel=0.04)
    for sx in (-1.0, 1.0):
        for sy in (-2.45, 2.45):
            add_classical_column(bm, sx * (span * 0.52), sy, 0.0, 3.0, radius=0.30, zone_col=0, zone_trim=1)
    add_box(bm, (-span * 0.54, 0.0, 0.30), (2.2, 5.6, 0.6), zone=3, bevel=0.06)
    add_box(bm, (span * 0.54, 0.0, 0.30), (2.2, 5.6, 0.6), zone=3, bevel=0.06)
    zones = [
        {"base": [238, 232, 220], "hi": [250, 246, 236], "lo": [194, 188, 174], "pattern": "marble"},
        {"base": [210, 166, 62], "hi": [244, 202, 98], "lo": [146, 108, 30], "pattern": "metal"},
        {"base": [176, 84, 58], "hi": [208, 108, 76], "lo": [126, 54, 34], "pattern": "shingles"},
        {"base": [158, 152, 138], "hi": [186, 180, 166], "lo": [112, 106, 94], "pattern": "stone"},
    ]
    return bm, zones


def build_sanctuary_craggy_cliff() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_sculpted_crag(bm, seed=17, width=22.0, depth=14.0, height=28.0, zone_rock=0, zone_trim=1, zone_cap=2)
    zones = [
        {"base": [154, 146, 134], "hi": [188, 180, 166], "lo": [104, 98, 88], "cap": [86, 168, 74], "pattern": "cliff"},
        {"base": [132, 124, 112], "hi": [164, 156, 142], "lo": [88, 82, 74], "pattern": "stone"},
        {"base": [78, 158, 68], "hi": [114, 198, 92], "lo": [48, 108, 42], "pattern": "foliage"},
        {"base": [198, 172, 118], "hi": [228, 204, 148], "lo": [140, 118, 76], "pattern": "marble"},
    ]
    return bm, zones


def build_sanctuary_cypress_cluster() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Organic multi-limb flared trunk + layered sculpted canopy lobes (zero single-sphere lollipop!)
    add_cone_or_cyl(bm, (0.0, 0.0, 2.2), 0.72, 0.34, 4.4, segs=9, zone=0, smooth=True)
    add_cone_or_cyl(bm, (-0.75, 0.4, 4.2), 0.24, 0.10, 2.5, segs=7, rot_deg=(-12, 24, 0), zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.72, -0.3, 4.5), 0.22, 0.10, 2.4, segs=7, rot_deg=(10, -22, 0), zone=0, smooth=True)
    for idx, (cx, cy, cz, sx, sy, sz) in enumerate([
        (0.0, 0.0, 5.4, 1.8, 1.7, 2.4),
        (-1.05, 0.55, 6.2, 1.35, 1.30, 2.0),
        (1.02, -0.45, 6.5, 1.32, 1.28, 1.95),
        (-0.35, -0.65, 8.2, 1.25, 1.20, 2.2),
        (0.30, 0.40, 9.8, 0.96, 0.94, 2.1),
        (0.0, 0.0, 11.4, 0.65, 0.65, 1.5),
    ]):
        add_icosphere(bm, (cx, cy, cz), (sx, sy, sz), subdivs=2, noise_amp=0.24, seed=101 + idx * 7, zone=1 if idx % 2 == 0 else 2, smooth=True)
    zones = [
        {"base": [112, 76, 48], "hi": [144, 102, 66], "lo": [74, 48, 28], "pattern": "planks"},
        {"base": [44, 124, 68], "hi": [78, 166, 98], "lo": [26, 82, 42], "pattern": "foliage"},
        {"base": [62, 148, 82], "hi": [98, 188, 114], "lo": [34, 96, 48], "pattern": "foliage"},
        {"base": [220, 182, 72], "hi": [248, 214, 112], "lo": [156, 124, 42], "pattern": "metal"},
    ]
    return bm, zones


def build_sanctuary_olive_tree() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Gnarled wide olive trunk + 3 twisted limbs + 6 overlapping silvery-green canopy clusters
    add_cone_or_cyl(bm, (0.0, 0.0, 1.9), 0.92, 0.46, 3.8, segs=9, rot_deg=(3, -4, 0), zone=0, smooth=True)
    limbs = [(-1.35, 0.55, 3.8, -14, 28), (1.30, 0.42, 4.0, -10, -26), (0.10, -1.25, 3.9, 26, 4)]
    for lx, ly, lz, rx, ry in limbs:
        add_cone_or_cyl(bm, (lx * 0.55, ly * 0.55, lz), 0.30, 0.14, 2.8, segs=7, rot_deg=(rx, ry, 0), zone=0, smooth=True)
    puffs = [
        (-1.65, 0.75, 5.2, 1.9, 1.7, 1.35),
        (1.60, 0.55, 5.4, 1.85, 1.65, 1.30),
        (0.15, -1.65, 5.3, 1.8, 1.7, 1.30),
        (-0.55, 0.25, 6.5, 2.0, 1.9, 1.45),
        (0.85, -0.35, 6.6, 1.75, 1.65, 1.30),
        (0.0, 0.0, 7.6, 1.55, 1.45, 1.20),
    ]
    for idx, (cx, cy, cz, sx, sy, sz) in enumerate(puffs):
        add_icosphere(bm, (cx, cy, cz), (sx, sy, sz), subdivs=2, noise_amp=0.26, seed=211 + idx * 9, zone=1 if idx % 2 == 0 else 2, smooth=True)
    zones = [
        {"base": [116, 86, 58], "hi": [148, 114, 78], "lo": [76, 54, 34], "pattern": "planks"},
        {"base": [108, 146, 94], "hi": [152, 188, 134], "lo": [68, 102, 58], "pattern": "foliage"},
        {"base": [132, 168, 114], "hi": [174, 208, 152], "lo": [84, 118, 70], "pattern": "foliage"},
        {"base": [228, 184, 68], "hi": [252, 218, 118], "lo": [162, 124, 38], "pattern": "metal"},
    ]
    return bm, zones


def build_sanctuary_summon_altar() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.45), (10.4, 10.4, 0.9), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 1.15), (8.2, 8.2, 0.5), zone=1, bevel=0.06)
    for angle_deg in (0, 60, 120, 180, 240, 300):
        rad = math.radians(angle_deg)
        add_classical_column(bm, math.cos(rad) * 3.6, math.sin(rad) * 3.6, 1.4, 5.4, radius=0.34, zone_col=0, zone_trim=1)
    add_cone_or_cyl(bm, (0.0, 0.0, 7.15), 4.6, 4.2, 0.7, segs=18, zone=1, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 8.2), 4.2, 0.6, 1.6, segs=18, zone=2, smooth=True)
    add_icosphere(bm, (0.0, 0.0, 3.3), (0.95, 0.95, 1.35), subdivs=2, zone=3, smooth=True)
    add_box(bm, (0.0, 0.0, 1.85), (2.2, 2.2, 0.9), zone=1, bevel=0.06)
    zones = [
        {"base": [242, 238, 228], "hi": [254, 250, 244], "lo": [198, 192, 178], "pattern": "marble"},
        {"base": [216, 170, 58], "hi": [248, 210, 106], "lo": [148, 112, 32], "pattern": "metal"},
        {"base": [52, 122, 188], "hi": [86, 164, 230], "lo": [28, 76, 128], "pattern": "shingles"},
        {"base": [34, 198, 242], "hi": [132, 244, 255], "lo": [18, 116, 172], "pattern": "emissive_trim"},
    ]
    return bm, zones


def build_sanctuary_brazier_post() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.40), (1.7, 1.7, 0.8), zone=0, bevel=0.06)
    add_classical_column(bm, 0.0, 0.0, 0.80, 4.4, radius=0.28, zone_col=0, zone_trim=1)
    add_cone_or_cyl(bm, (0.0, 0.0, 5.55), 0.55, 1.15, 0.72, segs=12, zone=1, smooth=True)
    add_icosphere(bm, (0.0, 0.0, 6.25), (0.58, 0.58, 0.85), subdivs=2, noise_amp=0.18, seed=9, zone=2, smooth=True)
    zones = [
        {"base": [232, 226, 214], "hi": [248, 244, 234], "lo": [184, 178, 166], "pattern": "marble"},
        {"base": [204, 152, 54], "hi": [240, 194, 92], "lo": [136, 98, 28], "pattern": "metal"},
        {"base": [252, 164, 48], "hi": [255, 228, 128], "lo": [210, 86, 22], "pattern": "emissive_trim"},
        {"base": [126, 122, 114], "hi": [156, 150, 140], "lo": [84, 80, 74], "pattern": "stone"},
    ]
    return bm, zones


def build_sanctuary_amphora_cluster() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (-0.8, 0.2, 0.72), (1.5, 1.5, 1.44), zone=0, bevel=0.05)
    for ax, ay, sc in ((0.75, 0.35, 1.0), (0.55, -0.82, 0.82), (-0.75, -0.78, 0.74)):
        add_cone_or_cyl(bm, (ax, ay, 0.35 * sc), 0.26 * sc, 0.54 * sc, 0.7 * sc, segs=12, zone=2, smooth=True)
        add_cone_or_cyl(bm, (ax, ay, 1.0 * sc), 0.54 * sc, 0.22 * sc, 0.65 * sc, segs=12, zone=2, smooth=True)
        add_cone_or_cyl(bm, (ax, ay, 1.45 * sc), 0.22 * sc, 0.34 * sc, 0.32 * sc, segs=12, zone=1, smooth=True)
    zones = [
        {"base": [168, 122, 76], "hi": [198, 150, 96], "lo": [112, 78, 46], "pattern": "planks"},
        {"base": [212, 168, 66], "hi": [244, 206, 108], "lo": [144, 108, 36], "pattern": "metal"},
        {"base": [186, 98, 62], "hi": [218, 126, 86], "lo": [126, 62, 36], "pattern": "shingles"},
        {"base": [146, 140, 130], "hi": [176, 168, 156], "lo": [100, 94, 86], "pattern": "stone"},
    ]
    return bm, zones


def build_sanctuary_terrace_planter() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.55), (5.8, 2.8, 1.1), zone=0, bevel=0.06)
    add_box(bm, (0.0, 0.0, 1.18), (6.1, 3.1, 0.24), zone=1, bevel=0.04)
    for idx, bx in enumerate((-1.8, -0.6, 0.6, 1.8)):
        add_icosphere(bm, (bx, (idx % 2) * 0.22 - 0.11, 1.72), (0.95, 0.85, 0.72), subdivs=2, noise_amp=0.22, seed=40 + idx * 5, zone=2, smooth=True)
    for bx in (-1.2, 0.0, 1.2):
        add_icosphere(bm, (bx, 0.0, 2.2), (0.36, 0.36, 0.34), subdivs=1, noise_amp=0.14, seed=90 + int(bx * 10), zone=3, smooth=True)
    zones = [
        {"base": [232, 226, 214], "hi": [248, 244, 234], "lo": [186, 180, 168], "pattern": "marble"},
        {"base": [210, 166, 62], "hi": [244, 202, 102], "lo": [142, 106, 32], "pattern": "metal"},
        {"base": [62, 148, 78], "hi": [98, 188, 114], "lo": [34, 96, 46], "pattern": "foliage"},
        {"base": [238, 182, 72], "hi": [254, 218, 124], "lo": [174, 122, 34], "pattern": "foliage"},
    ]
    return bm, zones


def build_sanctuary_hero_crown_crest() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_icosphere(bm, (0.0, 0.05, 0.70), (0.72, 0.74, 0.56), subdivs=2, noise_amp=0.08, seed=1, zone=0, smooth=True)
    locks = [
        ((0.0, 0.0, 1.05), (0.0, -0.45, 1.72), (0.0, -0.20, 0.25), 0.24, 0.16),
        ((-0.42, 0.02, 0.95), (-1.05, -0.25, 1.48), (-0.18, -0.10, 0.20), 0.22, 0.14),
        ((0.42, 0.02, 0.95), (1.05, -0.25, 1.48), (0.18, -0.10, 0.20), 0.22, 0.14),
        ((-0.58, 0.16, 0.76), (-1.12, 0.35, 1.15), (-0.18, 0.12, 0.12), 0.20, 0.13),
        ((0.58, 0.16, 0.76), (1.12, 0.35, 1.15), (0.18, 0.12, 0.12), 0.20, 0.13),
        ((0.0, 0.45, 0.85), (0.0, 1.08, 1.25), (0.0, 0.24, 0.16), 0.25, 0.15),
    ]
    for b, t, m, w, th in locks:
        add_hair_lock(bm, b, t, m, w, th, zone=0)
    # Golden laurel diadem headband
    add_cone_or_cyl(bm, (0.0, 0.02, 0.52), 0.76, 0.76, 0.16, segs=14, zone=1, smooth=True)
    zones = [
        {"base": [244, 198, 56], "hi": [255, 232, 128], "lo": [178, 124, 24], "pattern": "hair"},
        {"base": [216, 174, 58], "hi": [250, 214, 108], "lo": [146, 108, 28], "pattern": "metal"},
        {"base": [44, 176, 238], "hi": [116, 224, 255], "lo": [22, 102, 166], "pattern": "emissive_trim"},
        {"base": [240, 236, 224], "hi": [254, 252, 244], "lo": [188, 182, 168], "pattern": "marble"},
    ]
    return bm, zones


def build_sanctuary_hero_swept_lock() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_icosphere(bm, (0.0, 0.06, 0.72), (0.70, 0.72, 0.54), subdivs=2, noise_amp=0.07, seed=3, zone=0, smooth=True)
    locks = [
        ((-0.24, -0.45, 0.82), (0.58, -0.78, 0.35), (0.14, -0.18, 0.06), 0.22, 0.13),
        ((0.28, -0.42, 0.86), (0.94, -0.48, 0.58), (0.20, -0.12, 0.08), 0.20, 0.12),
        ((-0.55, 0.05, 0.78), (-0.82, 0.62, 0.45), (-0.16, 0.18, 0.04), 0.22, 0.14),
        ((0.0, 0.46, 0.78), (0.18, 1.02, 0.55), (0.06, 0.22, 0.10), 0.26, 0.15),
    ]
    for b, t, m, w, th in locks:
        add_hair_lock(bm, b, t, m, w, th, zone=0)
    zones = [
        {"base": [26, 32, 54], "hi": [68, 92, 152], "lo": [12, 16, 30], "pattern": "hair"},
        {"base": [212, 168, 62], "hi": [246, 206, 108], "lo": [144, 108, 32], "pattern": "metal"},
        {"base": [52, 186, 242], "hi": [126, 230, 255], "lo": [24, 108, 174], "pattern": "emissive_trim"},
        {"base": [232, 228, 218], "hi": [250, 246, 238], "lo": [178, 172, 162], "pattern": "marble"},
    ]
    return bm, zones


def build_sanctuary_hero_laurel_braid() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_icosphere(bm, (0.0, 0.02, 0.72), (0.70, 0.70, 0.54), subdivs=2, noise_amp=0.06, seed=5, zone=0, smooth=True)
    add_hair_lock(bm, (0.0, 0.58, 0.72), (0.0, 1.18, -0.05), (0.0, 0.42, 0.18), 0.22, 0.16, zone=0)
    add_hair_lock(bm, (-0.36, -0.45, 0.74), (-0.54, -0.78, 0.34), (-0.12, -0.16, 0.05), 0.18, 0.11, zone=0)
    add_hair_lock(bm, (0.36, -0.45, 0.74), (0.54, -0.78, 0.34), (0.12, -0.16, 0.05), 0.18, 0.11, zone=0)
    add_cone_or_cyl(bm, (0.0, 0.58, 0.76), 0.18, 0.18, 0.18, segs=10, zone=1, smooth=True)
    zones = [
        {"base": [168, 42, 52], "hi": [224, 78, 86], "lo": [108, 22, 30], "pattern": "hair"},
        {"base": [216, 172, 58], "hi": [250, 212, 108], "lo": [146, 108, 28], "pattern": "metal"},
        {"base": [56, 184, 118], "hi": [106, 224, 156], "lo": [32, 116, 68], "pattern": "foliage"},
        {"base": [238, 232, 220], "hi": [252, 248, 240], "lo": [188, 180, 168], "pattern": "marble"},
    ]
    return bm, zones


# --- HARBOR PRESET (Coastal Harbor & Archipelago) ---

def build_harbor_timber_pier() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for px in (-6.0, -2.0, 2.0, 6.0):
        for py in (-2.4, 2.4):
            add_cone_or_cyl(bm, (px, py, 1.5), 0.36, 0.32, 3.0, segs=9, zone=0)
            add_box(bm, (px, py, 3.45), (0.48, 0.48, 0.72), zone=1, bevel=0.05)
    add_box(bm, (0.0, 0.0, 2.95), (14.6, 5.6, 0.42), zone=0, bevel=0.04)
    for y_rope in (-2.4, 2.4):
        add_box(bm, (0.0, y_rope, 3.55), (12.4, 0.14, 0.14), zone=2)
    zones = [
        {"base": [146, 102, 66], "hi": [178, 128, 86], "lo": [92, 62, 38], "pattern": "planks"},
        {"base": [182, 146, 86], "hi": [214, 176, 114], "lo": [126, 98, 54], "pattern": "metal"},
        {"base": [196, 172, 130], "hi": [224, 200, 158], "lo": [138, 118, 84], "pattern": "stone"},
        {"base": [62, 142, 198], "hi": [108, 188, 238], "lo": [34, 88, 138], "pattern": "marble"},
    ]
    return bm, zones


def build_harbor_harbor_villa() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.7), (14.0, 11.0, 1.4), zone=3, bevel=0.08)
    add_box(bm, (0.0, 0.0, 3.8), (12.6, 9.6, 4.8), zone=0, bevel=0.05)
    add_box(bm, (0.0, 0.0, 7.6), (11.2, 8.2, 3.2), zone=0, bevel=0.05)
    for cx in (-4.8, -1.6, 1.6, 4.8):
        add_classical_column(bm, cx, -5.0, 1.4, 4.4, radius=0.28, zone_col=0, zone_trim=1)
    add_box(bm, (0.0, -5.0, 5.95), (12.8, 2.2, 0.38), zone=1, bevel=0.04)
    add_gabled_roof(bm, 9.2, 11.6, 8.6, 3.4, overhang=0.95, zone_roof=2, zone_trim=1)
    zones = [
        {"base": [242, 236, 224], "hi": [254, 250, 240], "lo": [202, 194, 180], "pattern": "marble"},
        {"base": [44, 128, 194], "hi": [78, 168, 232], "lo": [24, 82, 134], "pattern": "planks"},
        {"base": [192, 82, 52], "hi": [224, 108, 72], "lo": [132, 48, 28], "pattern": "shingles"},
        {"base": [168, 160, 146], "hi": [196, 188, 174], "lo": [116, 108, 96], "pattern": "stone"},
    ]
    return bm, zones


def build_harbor_watchtower() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 1.0), 4.0, 3.7, 2.0, segs=12, zone=0)
    add_cone_or_cyl(bm, (0.0, 0.0, 6.2), 3.4, 2.9, 8.4, segs=12, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 10.8), 3.6, 3.8, 1.0, segs=12, zone=1)
    for deg in range(0, 360, 45):
        rad = math.radians(deg)
        add_box(bm, (math.cos(rad) * 3.55, math.sin(rad) * 3.55, 11.7), (0.85, 0.72, 0.9), rot_deg=(0.0, 0.0, deg), zone=1, bevel=0.05)
    add_cone_or_cyl(bm, (0.0, 0.0, 13.6), 3.8, 0.25, 3.8, segs=12, zone=2, smooth=True)
    zones = [
        {"base": [226, 218, 202], "hi": [244, 238, 224], "lo": [176, 166, 150], "pattern": "stone"},
        {"base": [174, 164, 148], "hi": [202, 192, 174], "lo": [120, 112, 98], "pattern": "marble"},
        {"base": [190, 74, 48], "hi": [222, 98, 66], "lo": [128, 44, 28], "pattern": "shingles"},
        {"base": [248, 174, 58], "hi": [255, 224, 116], "lo": [182, 108, 28], "pattern": "emissive_trim"},
    ]
    return bm, zones


def build_harbor_sea_cliff() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_sculpted_crag(bm, seed=31, width=22.0, depth=14.0, height=27.0, zone_rock=0, zone_trim=1, zone_cap=2)
    zones = [
        {"base": [194, 184, 164], "hi": [226, 218, 198], "lo": [134, 124, 106], "cap": [84, 162, 92], "pattern": "cliff"},
        {"base": [158, 146, 128], "hi": [188, 176, 156], "lo": [108, 98, 84], "pattern": "stone"},
        {"base": [74, 154, 88], "hi": [108, 192, 122], "lo": [46, 104, 56], "pattern": "foliage"},
        {"base": [232, 224, 208], "hi": [250, 244, 232], "lo": [176, 168, 152], "pattern": "marble"},
    ]
    return bm, zones


def build_harbor_palm_groves() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Twin curved multi-segment trunks + arched palm fronds (no sphere crown!)
    for tx, ty, lean_y, hscale in ((-0.7, 0.2, 8.0, 1.0), (0.85, -0.35, -10.0, 0.84)):
        segs = 5
        for s in range(segs):
            z = s * 1.45 * hscale + 0.72 * hscale
            x_off = tx + math.sin(s * 0.4) * (lean_y * 0.08)
            add_cone_or_cyl(bm, (x_off, ty, z), (0.48 - s * 0.04) * hscale, (0.42 - s * 0.04) * hscale, 1.55 * hscale, segs=8, rot_deg=(0, lean_y * 0.6, 0), zone=0, smooth=True)
        top_x = tx + math.sin(4 * 0.4) * (lean_y * 0.08)
        top_z = 7.4 * hscale
        for deg in range(0, 360, 60):
            rad = math.radians(deg)
            fx = top_x + math.cos(rad) * 2.1 * hscale
            fy = ty + math.sin(rad) * 2.1 * hscale
            add_box(bm, (fx, fy, top_z - 0.15 * hscale), (3.4 * hscale, 0.95 * hscale, 0.18 * hscale), rot_deg=(0.0, 16.0, deg), zone=1 if deg % 120 == 0 else 2, bevel=0.05)
            add_box(bm, (top_x + math.cos(rad) * 3.3 * hscale, ty + math.sin(rad) * 3.3 * hscale, top_z - 0.75 * hscale), (1.4 * hscale, 0.68 * hscale, 0.14 * hscale), rot_deg=(0.0, 36.0, deg), zone=2, bevel=0.04)
    zones = [
        {"base": [138, 96, 58], "hi": [168, 122, 78], "lo": [88, 58, 32], "pattern": "planks"},
        {"base": [54, 152, 68], "hi": [88, 194, 102], "lo": [32, 102, 42], "pattern": "foliage"},
        {"base": [72, 174, 82], "hi": [112, 212, 118], "lo": [42, 118, 48], "pattern": "foliage"},
        {"base": [194, 148, 78], "hi": [226, 178, 104], "lo": [132, 96, 46], "pattern": "stone"},
    ]
    return bm, zones


def build_harbor_ship_prow() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 1.2), (4.6, 7.6, 2.4), zone=0, bevel=0.18)
    add_box(bm, (0.0, -4.6, 2.0), (2.2, 4.4, 1.8), rot_deg=(-14.0, 0.0, 0.0), zone=1, bevel=0.12)
    add_cone_or_cyl(bm, (0.0, -6.4, 1.4), 0.72, 0.16, 2.4, segs=10, rot_deg=(82.0, 0.0, 0.0), zone=1, smooth=True)
    add_cone_or_cyl(bm, (0.0, 1.6, 4.8), 0.24, 0.16, 6.2, segs=10, zone=0, smooth=True)
    add_box(bm, (0.0, 1.4, 5.4), (3.8, 0.14, 2.8), rot_deg=(0.0, 0.0, 4.0), zone=2, bevel=0.04)
    zones = [
        {"base": [132, 86, 52], "hi": [166, 114, 72], "lo": [84, 52, 28], "pattern": "planks"},
        {"base": [212, 168, 62], "hi": [244, 206, 104], "lo": [146, 108, 32], "pattern": "metal"},
        {"base": [242, 236, 224], "hi": [254, 250, 244], "lo": [192, 184, 168], "pattern": "marble"},
        {"base": [38, 118, 186], "hi": [74, 158, 224], "lo": [20, 74, 126], "pattern": "shingles"},
    ]
    return bm, zones


def build_harbor_harbor_lantern() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.38), (1.3, 1.3, 0.76), zone=0, bevel=0.06)
    add_cone_or_cyl(bm, (0.0, 0.0, 3.1), 0.18, 0.14, 4.8, segs=10, zone=1)
    add_box(bm, (0.0, 0.72, 5.2), (0.18, 1.6, 0.18), zone=1)
    add_box(bm, (0.0, 1.42, 4.65), (0.68, 0.68, 0.85), zone=2, bevel=0.04)
    add_gabled_roof(bm, 5.05, 0.88, 0.88, 0.42, overhang=0.14, zone_roof=1, zone_trim=1)
    zones = [
        {"base": [162, 154, 140], "hi": [192, 184, 168], "lo": [110, 104, 92], "pattern": "stone"},
        {"base": [52, 62, 74], "hi": [92, 106, 124], "lo": [26, 32, 40], "pattern": "metal"},
        {"base": [252, 198, 76], "hi": [255, 236, 152], "lo": [212, 134, 34], "pattern": "emissive_trim"},
        {"base": [128, 92, 56], "hi": [160, 118, 76], "lo": [82, 56, 32], "pattern": "planks"},
    ]
    return bm, zones


def build_harbor_cargo_barrels() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for bx, by, bz in ((-0.75, -0.35, 0.9), (0.72, -0.25, 0.9), (0.0, 0.82, 0.9), (0.0, 0.12, 2.5)):
        add_cone_or_cyl(bm, (bx, by, bz), 0.64, 0.56, 1.75, segs=12, zone=0, smooth=True)
        add_cone_or_cyl(bm, (bx, by, bz - 0.52), 0.66, 0.66, 0.14, segs=12, zone=1)
        add_cone_or_cyl(bm, (bx, by, bz + 0.52), 0.66, 0.66, 0.14, segs=12, zone=1)
    zones = [
        {"base": [146, 98, 56], "hi": [178, 126, 76], "lo": [94, 60, 32], "pattern": "planks"},
        {"base": [182, 152, 76], "hi": [218, 184, 102], "lo": [118, 94, 42], "pattern": "metal"},
        {"base": [176, 92, 54], "hi": [210, 120, 76], "lo": [118, 56, 30], "pattern": "shingles"},
        {"base": [158, 150, 138], "hi": [188, 180, 166], "lo": [108, 102, 92], "pattern": "stone"},
    ]
    return bm, zones


# --- METRO PRESET (Twilight Urban District) ---

def build_metro_citadel_tower() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.8), (11.2, 11.2, 1.6), zone=0, bevel=0.10)
    add_box(bm, (0.0, 0.0, 5.2), (8.8, 8.8, 7.2), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 11.8), (6.6, 6.6, 6.0), zone=1, bevel=0.06)
    for sx in (-1.0, 1.0):
        add_box(bm, (sx * 4.55, 0.0, 5.2), (0.36, 5.4, 5.8), zone=2)
        add_box(bm, (0.0, sx * 4.55, 5.2), (5.4, 0.36, 5.8), zone=2)
    add_upturned_roof(bm, 14.8, 6.8, 6.8, 2.8, overhang=0.8, flare=0.35, zone_roof=3, zone_trim=2)
    zones = [
        {"base": [44, 50, 72], "hi": [78, 88, 122], "lo": [24, 28, 42], "pattern": "stone"},
        {"base": [62, 68, 96], "hi": [104, 114, 152], "lo": [34, 38, 56], "pattern": "marble"},
        {"base": [248, 188, 64], "hi": [255, 228, 132], "lo": [178, 124, 32], "pattern": "emissive_trim"},
        {"base": [194, 96, 46], "hi": [228, 128, 68], "lo": [132, 60, 26], "pattern": "shingles"},
    ]
    return bm, zones


def build_metro_sun_archway() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for sx in (-4.4, 4.4):
        add_classical_column(bm, sx, 0.0, 0.0, 7.4, radius=0.55, zone_col=0, zone_trim=1)
    add_box(bm, (0.0, 0.0, 7.9), (11.2, 2.4, 1.1), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 9.2), (12.2, 2.6, 0.7), zone=1, bevel=0.06)
    add_cone_or_cyl(bm, (0.0, 0.0, 10.6), 1.45, 1.45, 0.52, segs=16, rot_deg=(90.0, 0.0, 0.0), zone=2, smooth=True)
    zones = [
        {"base": [48, 56, 82], "hi": [84, 96, 134], "lo": [28, 32, 48], "pattern": "marble"},
        {"base": [224, 174, 62], "hi": [252, 214, 108], "lo": [154, 114, 32], "pattern": "metal"},
        {"base": [252, 168, 48], "hi": [255, 232, 136], "lo": [204, 108, 22], "pattern": "emissive_trim"},
        {"base": [128, 122, 114], "hi": [162, 154, 144], "lo": [84, 80, 74], "pattern": "stone"},
    ]
    return bm, zones


def build_metro_astral_kiosk() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.5), (5.4, 4.4, 1.0), zone=0, bevel=0.06)
    add_box(bm, (0.0, 0.0, 2.6), (4.6, 3.6, 3.2), zone=0, bevel=0.05)
    add_box(bm, (0.0, -1.9, 2.7), (3.4, 0.25, 2.2), zone=2)
    add_gabled_roof(bm, 4.2, 5.0, 4.0, 1.8, overhang=0.55, zone_roof=1, zone_trim=2)
    zones = [
        {"base": [52, 58, 86], "hi": [88, 98, 138], "lo": [28, 32, 50], "pattern": "stone"},
        {"base": [216, 168, 56], "hi": [248, 206, 104], "lo": [146, 108, 28], "pattern": "metal"},
        {"base": [62, 206, 248], "hi": [152, 242, 255], "lo": [24, 122, 178], "pattern": "emissive_trim"},
        {"base": [228, 222, 212], "hi": [246, 242, 232], "lo": [172, 166, 156], "pattern": "marble"},
    ]
    return bm, zones


def build_metro_skywalk_span() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.45), (14.4, 4.8, 0.9), zone=0, bevel=0.06)
    for sy in (-2.2, 2.2):
        add_box(bm, (0.0, sy, 1.35), (14.2, 0.28, 0.95), zone=1, bevel=0.04)
        add_box(bm, (0.0, sy, 1.92), (14.2, 0.34, 0.22), zone=2)
    zones = [
        {"base": [56, 62, 92], "hi": [92, 102, 142], "lo": [32, 36, 56], "pattern": "marble"},
        {"base": [212, 166, 58], "hi": [244, 204, 104], "lo": [144, 108, 30], "pattern": "metal"},
        {"base": [252, 178, 52], "hi": [255, 228, 128], "lo": [196, 114, 24], "pattern": "emissive_trim"},
        {"base": [128, 122, 116], "hi": [160, 154, 146], "lo": [84, 80, 76], "pattern": "stone"},
    ]
    return bm, zones


def build_metro_torch_pylon() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.45), (1.8, 1.8, 0.9), zone=0, bevel=0.06)
    add_cone_or_cyl(bm, (0.0, 0.0, 3.8), 0.56, 0.32, 5.8, segs=8, zone=0)
    add_box(bm, (0.0, 0.0, 7.0), (1.35, 1.35, 0.8), zone=1, bevel=0.06)
    add_icosphere(bm, (0.0, 0.0, 7.85), (0.58, 0.58, 0.82), subdivs=2, noise_amp=0.16, seed=19, zone=2, smooth=True)
    zones = [
        {"base": [52, 58, 86], "hi": [88, 98, 138], "lo": [28, 32, 50], "pattern": "stone"},
        {"base": [214, 168, 56], "hi": [248, 208, 104], "lo": [144, 108, 28], "pattern": "metal"},
        {"base": [252, 164, 48], "hi": [255, 234, 142], "lo": [204, 96, 22], "pattern": "emissive_trim"},
        {"base": [232, 226, 214], "hi": [248, 244, 234], "lo": [180, 174, 164], "pattern": "marble"},
    ]
    return bm, zones


def build_metro_brass_orrery() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.45), (3.4, 3.4, 0.9), zone=0, bevel=0.06)
    add_cone_or_cyl(bm, (0.0, 0.0, 1.45), 0.88, 0.62, 1.1, segs=12, zone=1, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 2.75), 1.45, 1.45, 0.22, segs=18, rot_deg=(28.0, 18.0, 0.0), zone=1, smooth=True)
    add_icosphere(bm, (0.0, 0.0, 2.75), (0.68, 0.68, 0.68), subdivs=2, zone=2, smooth=True)
    zones = [
        {"base": [50, 56, 84], "hi": [84, 94, 134], "lo": [28, 32, 48], "pattern": "marble"},
        {"base": [216, 170, 58], "hi": [248, 210, 108], "lo": [148, 110, 30], "pattern": "metal"},
        {"base": [252, 186, 54], "hi": [255, 238, 148], "lo": [206, 122, 24], "pattern": "emissive_trim"},
        {"base": [148, 142, 132], "hi": [178, 172, 160], "lo": [98, 94, 86], "pattern": "stone"},
    ]
    return bm, zones


def build_metro_court_planter() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.55), (5.6, 2.8, 1.1), zone=0, bevel=0.06)
    add_box(bm, (0.0, 0.0, 1.18), (5.9, 3.1, 0.22), zone=1, bevel=0.04)
    for idx, bx in enumerate((-1.7, -0.5, 0.7, 1.8)):
        add_icosphere(bm, (bx, (idx % 2) * 0.2 - 0.1, 1.72), (0.88, 0.82, 0.68), subdivs=2, noise_amp=0.22, seed=60 + idx, zone=2, smooth=True)
    zones = [
        {"base": [54, 62, 92], "hi": [92, 104, 144], "lo": [30, 36, 54], "pattern": "stone"},
        {"base": [218, 174, 62], "hi": [250, 212, 110], "lo": [148, 112, 32], "pattern": "metal"},
        {"base": [52, 168, 124], "hi": [88, 208, 162], "lo": [28, 108, 76], "pattern": "foliage"},
        {"base": [252, 190, 58], "hi": [255, 230, 128], "lo": [194, 128, 28], "pattern": "emissive_trim"},
    ]
    return bm, zones


def build_metro_basalt_cliff() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_sculpted_crag(bm, seed=53, width=22.0, depth=14.0, height=28.0, zone_rock=0, zone_trim=1, zone_cap=2)
    zones = [
        {"base": [56, 62, 88], "hi": [92, 102, 138], "lo": [30, 34, 52], "cap": [64, 168, 122], "pattern": "cliff"},
        {"base": [44, 48, 70], "hi": [74, 82, 114], "lo": [22, 26, 40], "pattern": "stone"},
        {"base": [58, 160, 116], "hi": [94, 200, 152], "lo": [34, 104, 74], "pattern": "foliage"},
        {"base": [236, 176, 56], "hi": [254, 216, 118], "lo": [168, 114, 26], "pattern": "emissive_trim"},
    ]
    return bm, zones


# --- CITADEL PRESET (Obsidian Vault Bastion) ---

def build_citadel_obsidian_gate() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.55), (13.4, 4.4, 1.1), zone=0, bevel=0.08)
    for sx in (-4.4, 4.4):
        add_box(bm, (sx, 0.0, 5.4), (2.4, 2.8, 8.8), zone=0, bevel=0.08)
        add_box(bm, (sx * 0.72, -1.45, 5.4), (0.38, 0.25, 7.6), zone=2)
    add_box(bm, (0.0, 0.0, 10.6), (12.4, 3.2, 2.2), zone=1, bevel=0.08)
    add_box(bm, (0.0, 0.0, 5.4), (6.0, 1.0, 8.0), zone=3, bevel=0.05)
    add_cone_or_cyl(bm, (0.0, -0.55, 5.4), 1.9, 1.9, 0.45, segs=16, rot_deg=(90.0, 0.0, 0.0), zone=2, smooth=True)
    zones = [
        {"base": [30, 32, 46], "hi": [54, 58, 82], "lo": [16, 18, 28], "pattern": "stone"},
        {"base": [52, 48, 66], "hi": [86, 78, 108], "lo": [28, 26, 38], "pattern": "marble"},
        {"base": [228, 172, 52], "hi": [254, 216, 108], "lo": [152, 108, 24], "pattern": "metal"},
        {"base": [186, 48, 68], "hi": [244, 96, 118], "lo": [108, 22, 34], "pattern": "emissive_trim"},
    ]
    return bm, zones


def build_citadel_relic_plinth() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.45), (4.6, 4.6, 0.9), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 1.4), (3.4, 3.4, 1.1), zone=1, bevel=0.06)
    add_cone_or_cyl(bm, (0.0, 0.0, 2.8), 1.1, 0.9, 1.8, segs=8, zone=0)
    add_icosphere(bm, (0.0, 0.0, 4.6), (0.85, 0.85, 1.25), subdivs=2, zone=3, smooth=True)
    zones = [
        {"base": [32, 34, 48], "hi": [56, 60, 86], "lo": [18, 18, 28], "pattern": "stone"},
        {"base": [222, 170, 52], "hi": [252, 214, 108], "lo": [148, 108, 24], "pattern": "metal"},
        {"base": [56, 52, 72], "hi": [88, 84, 114], "lo": [30, 28, 42], "pattern": "marble"},
        {"base": [244, 92, 68], "hi": [255, 168, 122], "lo": [168, 42, 28], "pattern": "emissive_trim"},
    ]
    return bm, zones


def build_citadel_ward_arch() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for sx in (-3.6, 3.6):
        add_box(bm, (sx, 0.0, 4.4), (1.3, 1.6, 8.8), zone=0, bevel=0.06)
    add_box(bm, (0.0, 0.0, 9.2), (9.2, 1.8, 1.3), zone=1, bevel=0.06)
    add_box(bm, (0.0, 0.0, 8.2), (6.0, 0.45, 0.45), zone=2)
    zones = [
        {"base": [32, 34, 48], "hi": [58, 62, 88], "lo": [18, 18, 28], "pattern": "stone"},
        {"base": [220, 168, 52], "hi": [252, 212, 104], "lo": [146, 106, 24], "pattern": "metal"},
        {"base": [242, 78, 92], "hi": [255, 152, 164], "lo": [164, 34, 46], "pattern": "emissive_trim"},
        {"base": [60, 56, 78], "hi": [92, 86, 118], "lo": [32, 30, 44], "pattern": "marble"},
    ]
    return bm, zones


def build_citadel_bastion_wall() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.65), (14.4, 3.6, 1.3), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 4.8), (13.6, 2.6, 7.2), zone=0, bevel=0.06)
    for px in (-5.6, 0.0, 5.6):
        add_box(bm, (px, -1.38, 4.8), (1.4, 0.65, 7.6), zone=1, bevel=0.05)
    add_box(bm, (0.0, 0.0, 8.9), (14.2, 3.2, 1.0), zone=2, bevel=0.06)
    zones = [
        {"base": [32, 34, 48], "hi": [56, 60, 86], "lo": [16, 18, 28], "pattern": "stone"},
        {"base": [52, 54, 76], "hi": [84, 88, 120], "lo": [28, 30, 44], "pattern": "marble"},
        {"base": [220, 168, 52], "hi": [252, 210, 104], "lo": [146, 106, 24], "pattern": "metal"},
        {"base": [232, 74, 86], "hi": [255, 144, 156], "lo": [152, 32, 42], "pattern": "emissive_trim"},
    ]
    return bm, zones


def build_citadel_gilded_coffer() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 1.05), (4.2, 2.8, 2.1), zone=0, bevel=0.08)
    add_cone_or_cyl(bm, (0.0, 0.0, 2.25), 1.42, 1.42, 4.28, segs=12, rot_deg=(0.0, 90.0, 0.0), zone=1, smooth=True)
    for bx in (-1.45, 0.0, 1.45):
        add_box(bm, (bx, 0.0, 1.45), (0.34, 2.98, 2.35), zone=1, bevel=0.04)
    add_box(bm, (0.0, -1.52, 1.85), (0.72, 0.25, 0.85), zone=2, bevel=0.04)
    zones = [
        {"base": [38, 36, 52], "hi": [68, 64, 92], "lo": [20, 18, 28], "pattern": "planks"},
        {"base": [232, 182, 54], "hi": [255, 224, 112], "lo": [158, 114, 24], "pattern": "metal"},
        {"base": [244, 84, 96], "hi": [255, 162, 172], "lo": [168, 38, 48], "pattern": "emissive_trim"},
        {"base": [148, 140, 130], "hi": [178, 170, 158], "lo": [98, 92, 84], "pattern": "stone"},
    ]
    return bm, zones


def build_citadel_soul_beacon() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.45), (5.2, 5.2, 0.9), zone=0, bevel=0.08)
    add_cone_or_cyl(bm, (0.0, 0.0, 1.45), 2.1, 1.5, 1.1, segs=12, zone=1)
    for deg in (0, 90, 180, 270):
        rad = math.radians(deg)
        add_box(bm, (math.cos(rad) * 1.8, math.sin(rad) * 1.8, 3.6), (0.65, 0.65, 3.8), zone=0, bevel=0.05)
    add_icosphere(bm, (0.0, 0.0, 5.8), (0.95, 0.95, 2.2), subdivs=2, zone=2, smooth=True)
    zones = [
        {"base": [34, 36, 52], "hi": [60, 64, 90], "lo": [18, 20, 30], "pattern": "stone"},
        {"base": [224, 172, 54], "hi": [252, 214, 108], "lo": [148, 108, 24], "pattern": "metal"},
        {"base": [244, 86, 104], "hi": [255, 164, 178], "lo": [168, 36, 48], "pattern": "emissive_trim"},
        {"base": [58, 56, 76], "hi": [92, 88, 118], "lo": [32, 30, 44], "pattern": "marble"},
    ]
    return bm, zones


def build_citadel_rune_pillar() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.55), (2.8, 2.8, 1.1), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 5.8), (1.85, 1.85, 9.4), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 11.0), (2.4, 2.4, 1.0), zone=1, bevel=0.06)
    add_box(bm, (0.0, 0.0, 5.8), (1.98, 0.36, 7.6), zone=2)
    zones = [
        {"base": [32, 34, 48], "hi": [56, 60, 86], "lo": [18, 18, 28], "pattern": "stone"},
        {"base": [224, 172, 52], "hi": [252, 214, 108], "lo": [148, 108, 24], "pattern": "metal"},
        {"base": [244, 82, 94], "hi": [255, 158, 168], "lo": [166, 34, 44], "pattern": "emissive_trim"},
        {"base": [56, 54, 74], "hi": [88, 84, 116], "lo": [30, 28, 42], "pattern": "marble"},
    ]
    return bm, zones


def build_citadel_iron_crates() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (-0.85, -0.35, 0.85), (1.7, 1.7, 1.7), zone=0, bevel=0.06)
    add_box(bm, (0.95, 0.25, 0.72), (1.44, 1.44, 1.44), rot_deg=(0.0, 0.0, 18.0), zone=1, bevel=0.06)
    add_box(bm, (-0.35, 0.05, 2.30), (1.24, 1.24, 1.24), rot_deg=(0.0, 0.0, -12.0), zone=2, bevel=0.05)
    zones = [
        {"base": [44, 48, 66], "hi": [78, 84, 112], "lo": [24, 26, 38], "pattern": "metal"},
        {"base": [112, 82, 54], "hi": [144, 108, 72], "lo": [72, 50, 32], "pattern": "planks"},
        {"base": [224, 172, 52], "hi": [252, 214, 108], "lo": [148, 108, 24], "pattern": "metal"},
        {"base": [244, 86, 98], "hi": [255, 162, 172], "lo": [164, 38, 46], "pattern": "emissive_trim"},
    ]
    return bm, zones


# --- VALLEY PRESET (Highland Valley Ruins) ---

def build_valley_ruined_arch() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_classical_column(bm, -3.4, 0.0, 0.0, 6.8, radius=0.48, zone_col=0, zone_trim=1)
    add_classical_column(bm, 3.4, 0.0, 0.0, 5.2, radius=0.48, zone_col=0, zone_trim=1)
    add_box(bm, (-1.2, 0.0, 7.25), (6.4, 1.5, 0.9), rot_deg=(0.0, 7.0, 0.0), zone=0, bevel=0.08)
    add_icosphere(bm, (-3.1, 0.0, 7.8), (1.4, 1.2, 0.9), subdivs=2, noise_amp=0.25, seed=71, zone=2, smooth=True)
    add_icosphere(bm, (3.4, 0.0, 5.6), (1.2, 1.1, 0.8), subdivs=2, noise_amp=0.25, seed=73, zone=2, smooth=True)
    zones = [
        {"base": [182, 174, 158], "hi": [214, 206, 188], "lo": [126, 120, 106], "pattern": "stone"},
        {"base": [156, 148, 132], "hi": [186, 178, 160], "lo": [108, 102, 88], "pattern": "marble"},
        {"base": [64, 156, 76], "hi": [102, 198, 112], "lo": [38, 104, 46], "pattern": "foliage"},
        {"base": [196, 162, 72], "hi": [228, 194, 102], "lo": [134, 108, 42], "pattern": "metal"},
    ]
    return bm, zones


def build_valley_mossy_pavilion() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.65), (12.0, 12.0, 1.3), zone=0, bevel=0.08)
    for sx in (-4.4, 4.4):
        for sy in (-4.4, 4.4):
            add_classical_column(bm, sx, sy, 1.3, 5.4, radius=0.40, zone_col=0, zone_trim=1)
    add_upturned_roof(bm, 6.7, 10.6, 10.6, 3.0, overhang=0.85, flare=0.35, zone_roof=2, zone_trim=1)
    add_icosphere(bm, (-3.6, -3.6, 9.6), (1.6, 1.5, 0.9), subdivs=2, noise_amp=0.25, seed=81, zone=3, smooth=True)
    zones = [
        {"base": [184, 176, 158], "hi": [216, 208, 190], "lo": [128, 122, 106], "pattern": "stone"},
        {"base": [144, 104, 62], "hi": [176, 132, 82], "lo": [94, 64, 36], "pattern": "planks"},
        {"base": [92, 134, 72], "hi": [132, 174, 104], "lo": [56, 88, 42], "pattern": "shingles"},
        {"base": [62, 158, 78], "hi": [104, 200, 118], "lo": [36, 104, 48], "pattern": "foliage"},
    ]
    return bm, zones


def build_valley_vine_oak() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_olive_tree()


def build_valley_waterfall_cliff() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_craggy_cliff()


def build_valley_stone_bridge() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_arched_bridge()


def build_valley_waystone_obelisk() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.55), (3.0, 3.0, 1.1), zone=0, bevel=0.08)
    add_cone_or_cyl(bm, (0.0, 0.0, 4.4), 1.1, 0.65, 6.6, segs=4, rot_deg=(0.0, 0.0, 45.0), zone=0)
    add_cone_or_cyl(bm, (0.0, 0.0, 8.2), 0.65, 0.02, 1.1, segs=4, rot_deg=(0.0, 0.0, 45.0), zone=1)
    add_icosphere(bm, (0.0, 0.0, 4.2), (0.88, 0.88, 1.1), subdivs=2, zone=2, smooth=True)
    zones = [
        {"base": [176, 170, 156], "hi": [208, 202, 186], "lo": [120, 114, 102], "pattern": "stone"},
        {"base": [212, 168, 62], "hi": [244, 206, 106], "lo": [144, 108, 32], "pattern": "metal"},
        {"base": [64, 218, 168], "hi": [142, 248, 206], "lo": [28, 144, 104], "pattern": "emissive_trim"},
        {"base": [64, 154, 78], "hi": [102, 196, 114], "lo": [38, 102, 48], "pattern": "foliage"},
    ]
    return bm, zones


def build_valley_flower_planter() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_terrace_planter()


def build_valley_shepherd_lantern() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_brazier_post()


# --- SKYISLAND PRESET (Floating Sky Islands) ---

def build_skyisland_sky_spires() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.8), (11.6, 11.6, 1.6), zone=0, bevel=0.10)
    add_cone_or_cyl(bm, (0.0, 0.0, 7.6), 2.4, 0.9, 12.0, segs=8, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 15.0), 0.95, 0.08, 2.8, segs=8, zone=2, smooth=True)
    for deg in (45, 135, 225, 315):
        rad = math.radians(deg)
        add_classical_column(bm, math.cos(rad) * 4.2, math.sin(rad) * 4.2, 1.6, 6.2, radius=0.34, zone_col=0, zone_trim=1)
    zones = [
        {"base": [238, 242, 250], "hi": [254, 255, 255], "lo": [186, 196, 218], "pattern": "marble"},
        {"base": [216, 174, 64], "hi": [248, 214, 112], "lo": [148, 112, 34], "pattern": "metal"},
        {"base": [78, 194, 252], "hi": [168, 236, 255], "lo": [32, 122, 198], "pattern": "emissive_trim"},
        {"base": [112, 132, 186], "hi": [152, 174, 226], "lo": [68, 82, 126], "pattern": "stone"},
    ]
    return bm, zones


def build_skyisland_celestial_gate() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_metro_sun_archway()


def build_skyisland_floating_dais() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 1.2), 2.2, 4.8, 2.4, segs=12, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 2.65), 4.9, 4.9, 0.5, segs=12, zone=1, smooth=True)
    add_icosphere(bm, (0.0, 0.0, 4.2), (1.0, 1.0, 1.5), subdivs=2, zone=2, smooth=True)
    zones = [
        {"base": [238, 242, 250], "hi": [254, 255, 255], "lo": [188, 198, 222], "pattern": "marble"},
        {"base": [218, 174, 62], "hi": [250, 214, 112], "lo": [148, 112, 32], "pattern": "metal"},
        {"base": [88, 206, 255], "hi": [174, 242, 255], "lo": [36, 126, 202], "pattern": "emissive_trim"},
        {"base": [124, 138, 182], "hi": [164, 180, 224], "lo": [74, 86, 124], "pattern": "stone"},
    ]
    return bm, zones


def build_skyisland_star_bridge() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_arched_bridge()


def build_skyisland_crystal_pillar() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_valley_waystone_obelisk()


def build_skyisland_cloud_cliff() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_craggy_cliff()


def build_skyisland_astrarium_orb() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_metro_brass_orrery()


def build_skyisland_lumina_brazier() -> tuple[bmesh.types.BMesh, list[dict]]:
    return build_sanctuary_brazier_post()


THEME_ASSETS = {
    "sanctuary": list(SANCTUARY_DEFAULT_ASSETS),
    "harbor": [
        "harbor_timber_pier", "harbor_harbor_villa", "harbor_watchtower", "harbor_sea_cliff",
        "harbor_palm_groves", "harbor_ship_prow", "harbor_harbor_lantern", "harbor_cargo_barrels",
    ],
    "metro": [
        "metro_citadel_tower", "metro_sun_archway", "metro_astral_kiosk", "metro_skywalk_span",
        "metro_torch_pylon", "metro_brass_orrery", "metro_court_planter", "metro_basalt_cliff",
    ],
    "citadel": [
        "citadel_obsidian_gate", "citadel_relic_plinth", "citadel_ward_arch", "citadel_bastion_wall",
        "citadel_gilded_coffer", "citadel_soul_beacon", "citadel_rune_pillar", "citadel_iron_crates",
    ],
    "valley": [
        "valley_ruined_arch", "valley_mossy_pavilion", "valley_vine_oak", "valley_waterfall_cliff",
        "valley_stone_bridge", "valley_waystone_obelisk", "valley_flower_planter", "valley_shepherd_lantern",
    ],
    "skyisland": [
        "skyisland_sky_spires", "skyisland_celestial_gate", "skyisland_floating_dais", "skyisland_star_bridge",
        "skyisland_crystal_pillar", "skyisland_cloud_cliff", "skyisland_astrarium_orb", "skyisland_lumina_brazier",
    ],
}


BUILDERS = {
    "sanctuary_sanctum_hall": build_sanctuary_sanctum_hall,
    "sanctuary_marble_colonnade": build_sanctuary_marble_colonnade,
    "sanctuary_arched_bridge": build_sanctuary_arched_bridge,
    "sanctuary_craggy_cliff": build_sanctuary_craggy_cliff,
    "sanctuary_cypress_cluster": build_sanctuary_cypress_cluster,
    "sanctuary_olive_tree": build_sanctuary_olive_tree,
    "sanctuary_summon_altar": build_sanctuary_summon_altar,
    "sanctuary_brazier_post": build_sanctuary_brazier_post,
    "sanctuary_amphora_cluster": build_sanctuary_amphora_cluster,
    "sanctuary_terrace_planter": build_sanctuary_terrace_planter,
    "sanctuary_hero_crown_crest": build_sanctuary_hero_crown_crest,
    "sanctuary_hero_swept_lock": build_sanctuary_hero_swept_lock,
    "sanctuary_hero_laurel_braid": build_sanctuary_hero_laurel_braid,
    "harbor_timber_pier": build_harbor_timber_pier,
    "harbor_harbor_villa": build_harbor_harbor_villa,
    "harbor_watchtower": build_harbor_watchtower,
    "harbor_sea_cliff": build_harbor_sea_cliff,
    "harbor_palm_groves": build_harbor_palm_groves,
    "harbor_ship_prow": build_harbor_ship_prow,
    "harbor_harbor_lantern": build_harbor_harbor_lantern,
    "harbor_cargo_barrels": build_harbor_cargo_barrels,
    "metro_citadel_tower": build_metro_citadel_tower,
    "metro_sun_archway": build_metro_sun_archway,
    "metro_astral_kiosk": build_metro_astral_kiosk,
    "metro_skywalk_span": build_metro_skywalk_span,
    "metro_torch_pylon": build_metro_torch_pylon,
    "metro_brass_orrery": build_metro_brass_orrery,
    "metro_court_planter": build_metro_court_planter,
    "metro_basalt_cliff": build_metro_basalt_cliff,
    "citadel_obsidian_gate": build_citadel_obsidian_gate,
    "citadel_relic_plinth": build_citadel_relic_plinth,
    "citadel_ward_arch": build_citadel_ward_arch,
    "citadel_bastion_wall": build_citadel_bastion_wall,
    "citadel_gilded_coffer": build_citadel_gilded_coffer,
    "citadel_soul_beacon": build_citadel_soul_beacon,
    "citadel_rune_pillar": build_citadel_rune_pillar,
    "citadel_iron_crates": build_citadel_iron_crates,
    "valley_ruined_arch": build_valley_ruined_arch,
    "valley_mossy_pavilion": build_valley_mossy_pavilion,
    "valley_vine_oak": build_valley_vine_oak,
    "valley_waterfall_cliff": build_valley_waterfall_cliff,
    "valley_stone_bridge": build_valley_stone_bridge,
    "valley_waystone_obelisk": build_valley_waystone_obelisk,
    "valley_flower_planter": build_valley_flower_planter,
    "valley_shepherd_lantern": build_valley_shepherd_lantern,
    "skyisland_sky_spires": build_skyisland_sky_spires,
    "skyisland_celestial_gate": build_skyisland_celestial_gate,
    "skyisland_floating_dais": build_skyisland_floating_dais,
    "skyisland_star_bridge": build_skyisland_star_bridge,
    "skyisland_crystal_pillar": build_skyisland_crystal_pillar,
    "skyisland_cloud_cliff": build_skyisland_cloud_cliff,
    "skyisland_astrarium_orb": build_skyisland_astrarium_orb,
    "skyisland_lumina_brazier": build_skyisland_lumina_brazier,
}


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--theme", default="sanctuary")
    ap.add_argument("--assets", default="")
    ap.add_argument("--tex-size", type=int, default=512)
    args = ap.parse_args(argv)

    theme = (args.theme or "sanctuary").strip().lower()
    if theme not in THEME_ASSETS:
        print(json.dumps({"ok": False, "error": f"unknown theme '{theme}'"}), file=sys.stderr)
        return 2

    os.makedirs(args.out_dir, exist_ok=True)
    tex_size = max(128, min(1024, args.tex_size))
    if tex_size % 2 != 0:
        tex_size += 1

    wanted = [a.strip() for a in args.assets.split(",") if a.strip()] if args.assets.strip() else list(THEME_ASSETS[theme])
    for name in wanted:
        if name not in BUILDERS:
            print(json.dumps({"ok": False, "error": f"unknown asset '{name}'"}), file=sys.stderr)
            return 2

    t0 = time.time()
    results = []
    for name in wanted:
        bm, zones = BUILDERS[name]()
        mesh_path = os.path.join(args.out_dir, f"{name}.mesh")
        png_path = os.path.join(args.out_dir, f"{name}.png")
        albedo_path = os.path.join(args.out_dir, f"{name}_albedo.png")
        normal_path = os.path.join(args.out_dir, f"{name}_normal.png")
        roughness_path = os.path.join(args.out_dir, f"{name}_roughness.png")
        verts, faces = export_bmesh_to_roblox_v2(bm, mesh_path)
        bm.free()
        albedo, normal, roughness = make_zone_pbr_maps(tex_size, zones)
        write_png_rgb(png_path, albedo)
        write_png_rgb(albedo_path, albedo)
        write_png_rgb(normal_path, normal)
        write_png_rgb(roughness_path, roughness)
        results.append({
            "name": name,
            "mesh": f"{name}.mesh",
            "texture": f"{name}.png",
            "albedo": f"{name}_albedo.png",
            "normal": f"{name}_normal.png",
            "roughness": f"{name}_roughness.png",
            "verts": verts,
            "faces": faces,
        })

    print(json.dumps({
        "ok": True,
        "theme": theme,
        "count": len(results),
        "elapsed_ms": int((time.time() - t0) * 1000),
        "assets": results,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
