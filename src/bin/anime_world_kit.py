#!/usr/bin/env python3
"""OpenRO v1.57.0 Stylized Clean-Room Biome World, Architecture & Hair Kit (Blender 5.x).

Generates UV-mapped Roblox FileMesh v2.00 (.mesh) + stylized cel-shaded diffuse (.png)
pairs in <15s per theme under headless Blender across 4 themes (`--theme`):
  - sakura_sanctum (13 assets, default)
  - vault_raid (8 assets)
  - corsair_harbor (8 assets)
  - neon_ward (8 assets)

Usage:
  /usr/bin/blender --background --python anime_world_kit.py -- --out-dir <dir> [--theme sakura_sanctum] [--assets a,b] [--tex-size 512]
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


WORLD_KIT_ASSETS = [
    "village_house_timber",
    "grand_shrine_tower",
    "arched_village_bridge",
    "cliff_backdrop_segment",
    "layered_sakura_tree",
    "layered_pine_tree",
    "ornate_summon_shrine",
    "village_lantern_post",
    "crate_prop_cluster",
    "courtyard_planter_bed",
    "hair_spiky_shonen",
    "hair_swept_rival",
    "hair_ronin_tail",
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


def make_zone_atlas(tex_size: int, zones: list[dict]) -> np.ndarray:
    """Build a crisp 2x2 cel-shaded stylized anime diffuse texture atlas.

    Each zone occupies one quadrant:
      0: (u: 0.0..0.5, v: 0.5..1.0) -> top-left in image (y: 0..h/2, x: 0..w/2)
      1: (u: 0.5..1.0, v: 0.5..1.0) -> top-right (y: 0..h/2, x: w/2..w)
      2: (u: 0.0..0.5, v: 0.0..0.5) -> bottom-left (y: h/2..h, x: 0..w/2)
      3: (u: 0.5..1.0, v: 0.0..0.5) -> bottom-right (y: h/2..h, x: w/2..w)
    """
    half = tex_size // 2
    img = np.zeros((tex_size, tex_size, 3), dtype=np.uint8)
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
        base = np.array(spec["base"], dtype=np.float32)
        hi = np.array(spec.get("hi", np.clip(base * 1.18, 0, 255)), dtype=np.float32)
        lo = np.array(spec.get("lo", base * 0.72), dtype=np.float32)
        pattern = spec.get("pattern", "gradient")

        t = np.clip(1.0 - yn * 0.85, 0.0, 1.0)
        tile = lo[None, None, :] * (1.0 - t[:, :, None]) + hi[None, None, :] * t[:, :, None]

        if pattern == "planks":
            seam = ((yy % 32) < 2) | (((xx + (yy // 32) * 48) % 96) < 2)
            grain = np.sin(xx * 0.25 + np.sin(yy * 0.12) * 2.0) * 6.0
            tile = np.clip(tile + grain[:, :, None], 0, 255)
            tile[seam] = lo * 0.65
        elif pattern == "shingles":
            row = (yy // 24).astype(np.int32)
            row_edge = (yy % 24) < 3
            col_edge = ((xx + (row % 2) * 18) % 36) < 2
            step_shade = ((yy % 24) / 24.0)[:, :, None]
            tile = hi[None, None, :] * (1.0 - step_shade * 0.35) + lo[None, None, :] * (step_shade * 0.35)
            tile[row_edge | col_edge] = lo * 0.62
        elif pattern == "stone":
            row = (yy // 28).astype(np.int32)
            seam = ((yy % 28) < 2) | (((xx + (row % 2) * 28) % 56) < 2)
            speck = (np.sin(xx * 0.41) * np.cos(yy * 0.37)) * 8.0
            tile = np.clip(tile + speck[:, :, None], 0, 255)
            tile[seam] = lo * 0.66
        elif pattern == "shoji":
            # Warm glowing lattice window with wood muntin grid
            border = (yy < 10) | (yy > half - 11) | (xx < 10) | (xx > half - 11)
            grid = ((yy % 42) < 4) | ((xx % 42) < 4)
            glow = np.exp(-((xn - 0.5) ** 2 + (yn - 0.5) ** 2) * 3.0)[:, :, None]
            tile = base[None, None, :] * 0.72 + hi[None, None, :] * (0.28 + 0.32 * glow)
            tile[border | grid] = lo * 0.55
        elif pattern == "foliage":
            d1 = np.sin(xx * 0.19 + yy * 0.11) + np.cos(yy * 0.23 - xx * 0.08)
            cel = np.where(d1 > 0.55, 1.0, np.where(d1 > -0.35, 0.5, 0.0))[:, :, None]
            tile = lo[None, None, :] * (1.0 - cel) + hi[None, None, :] * cel
        elif pattern == "hair":
            strand = np.sin(xx * 0.45 + np.sin(yn * 5.0) * 1.2)
            band = np.exp(-((yn - 0.34) ** 2) / 0.012)
            tile = base[None, None, :] + strand[:, :, None] * 14.0 + (hi - base)[None, None, :] * (band[:, :, None] * 0.85)
            tile = np.where(yn[:, :, None] > 0.76, lo[None, None, :], tile)
        elif pattern == "cliff":
            # Vertical fluted rock crevices + dappled moss veins + organic lush grass crest (no horizontal zebra bands)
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
        elif pattern == "neon":
            rim = (yy < 12) | (yy > half - 13) | (xx < 12) | (xx > half - 13)
            scan = ((yy % 36) < 3) & ((xn > 0.14) & (xn < 0.86))
            tile = base[None, None, :] * (0.85 + 0.15 * (1.0 - yn[:, :, None]))
            tile[rim | scan] = hi

        img[y0:y1, x0:x1] = np.clip(tile, 0, 255).astype(np.uint8)
    return img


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
    for i, v in enumerate(verts):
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


def add_upturned_roof(bm: bmesh.types.BMesh, z_base: float, width: float, depth: float, height: float,
                      overhang: float = 0.9, flare: float = 0.42, zone_roof: int = 2, zone_trim: int = 1) -> None:
    """Curved pagoda-style gabled/hipped eave roof with upturned anime silhouette corners."""
    hw = width * 0.5 + overhang
    hd = depth * 0.5 + overhang
    rw = width * 0.36
    rd = depth * 0.36
    # Main tiered hipped roof slab with flared eave ring -> mid slope -> ridge cap
    rings = [
        (z_base + flare * 0.55, hw, hd),
        (z_base + height * 0.48, (hw + rw) * 0.48, (hd + rd) * 0.48),
        (z_base + height, rw * 0.75, rd * 0.75),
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
            f = bm.faces.new((a[j], a[jn], b[jn], b[j]))
            f.material_index = zone_roof
    # Bottom cap & top cap
    f_bot = bm.faces.new(list(reversed(ring_verts[0])))
    f_bot.material_index = zone_trim
    f_top = bm.faces.new(ring_verts[-1])
    f_top.material_index = zone_roof
    # Ornamental ridge beam + upturned corner finials
    add_box(bm, (0.0, 0.0, z_base + height + 0.16), (rw * 1.55, 0.36, 0.32), zone=zone_trim)
    for sx in (-1.0, 1.0):
        add_box(bm, (sx * rw * 0.85, 0.0, z_base + height + 0.36), (0.34, 0.42, 0.48), rot_deg=(0.0, sx * -18.0, 0.0), zone=zone_trim)


def add_hair_spike(bm: bmesh.types.BMesh, base: tuple[float, float, float], tip: tuple[float, float, float],
                   mid_offset: tuple[float, float, float], width: float, thickness: float, zone: int = 0) -> None:
    """Create a sculpted 3-ring curved tapered anime hair lock."""
    p0 = Vector(base)
    p2 = Vector(tip)
    p1 = p0.lerp(p2, 0.48) + Vector(mid_offset)
    tangent0 = (p1 - p0).normalized()
    tangent1 = (p2 - p1).normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(tangent0.z) < 0.9 else Vector((1.0, 0.0, 0.0))

    def ring_verts(pt: Vector, tang: Vector, w: float, th: float):
        side = tang.cross(up_ref).normalized()
        normal = side.cross(tang).normalized()
        pts = [
            pt - side * w,
            pt + normal * th,
            pt + side * w,
            pt - normal * (th * 0.65),
        ]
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
        # Skip zero-area degenerate triangles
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
            # Y-up Roblox coordinates: (x, z, -y)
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


# --- 12 Asset Builders ---

def build_village_house_timber() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: warm cream plaster walls, Zone 1: rich warm timber beams, Zone 2: deep slate/crimson roof tiles, Zone 3: glowing amber shoji + carved stone foundation
    # Raised carved stone foundation plinth + front staircase
    add_box(bm, (0.0, 0.0, 0.75), (14.4, 11.4, 1.5), zone=3, bevel=0.08)
    add_box(bm, (0.0, -6.2, 0.52), (4.4, 1.4, 1.04), zone=3, bevel=0.05)
    add_box(bm, (0.0, -6.9, 0.28), (4.6, 0.9, 0.56), zone=3, bevel=0.04)
    # Ground floor plaster mass (larger bold village guild footprint)
    add_box(bm, (0.0, 0.0, 4.1), (13.0, 10.0, 5.2), zone=0)
    # Corner & cross timber framing + porch posts
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box(bm, (sx * 6.45, sy * 4.95, 4.1), (0.64, 0.64, 5.4), zone=1)
        add_box(bm, (sx * 6.55, 0.0, 4.1), (0.4, 10.0, 0.48), zone=1)
        add_box(bm, (sx * 2.2, -5.65, 3.3), (0.46, 0.46, 4.0), zone=1)
    # Entry porch canopy + doorway + glowing amber shoji windows
    add_upturned_roof(bm, 5.05, 5.0, 2.2, 1.25, overhang=0.55, flare=0.28, zone_roof=2, zone_trim=1)
    add_box(bm, (0.0, -5.05, 3.1), (2.7, 0.3, 3.3), zone=1)
    add_box(bm, (0.0, -5.14, 3.05), (2.15, 0.18, 2.95), zone=3)
    for wx in (-4.1, 4.1):
        add_box(bm, (wx, -5.06, 4.1), (2.5, 0.26, 2.2), zone=1)
        add_box(bm, (wx, -5.14, 4.1), (2.0, 0.16, 1.75), zone=3)
    # Lower grand upturned eave roof
    add_upturned_roof(bm, 6.6, 13.8, 10.8, 2.5, overhang=1.45, flare=0.56, zone_roof=2, zone_trim=1)
    # Bold second story timber loft + wraparound balcony + twin side gables
    add_box(bm, (0.0, 0.25, 9.6), (9.8, 8.0, 4.0), zone=0)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box(bm, (sx * 4.85, 0.25 + sy * 3.95, 9.6), (0.54, 0.54, 4.1), zone=1)
        add_box(bm, (sx * 2.5, -3.85, 9.5), (2.1, 0.26, 1.9), zone=1)
        add_box(bm, (sx * 2.5, -3.92, 9.5), (1.7, 0.16, 1.55), zone=3)
    add_box(bm, (0.0, -4.45, 7.85), (6.8, 1.25, 0.36), zone=1)
    add_upturned_roof(bm, 11.5, 10.4, 8.6, 3.5, overhang=1.35, flare=0.68, zone_roof=2, zone_trim=1)
    zones = [
        {"base": [228, 212, 184], "hi": [244, 232, 208], "lo": [174, 154, 124], "pattern": "stone"},
        {"base": [98, 56, 34], "hi": [134, 78, 46], "lo": [52, 28, 18], "pattern": "planks"},
        {"base": [40, 48, 78], "hi": [64, 76, 118], "lo": [24, 28, 48], "pattern": "shingles"},
        {"base": [252, 194, 88], "hi": [255, 228, 140], "lo": [162, 128, 86], "pattern": "shoji"},
    ]
    return bm, zones


def build_grand_shrine_tower() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: crimson-lacquer pillars/walls, Zone 1: warm timber & gilded gold trim + glowing amber windows, Zone 2: dark slate/crimson pagoda tiles, Zone 3: stone stepped base
    # 2-tier stepped stone dais + ceremonial front staircase
    add_cone_or_cyl(bm, (0.0, 0.0, 0.75), 11.8, 11.2, 1.5, segs=8, zone=3)
    add_cone_or_cyl(bm, (0.0, 0.0, 2.1), 9.6, 9.1, 1.2, segs=8, zone=3)
    add_box(bm, (0.0, -10.8, 0.65), (5.2, 2.4, 1.3), zone=3, bevel=0.06)
    # Tier 1 sanctum hall + 8 colonnade pillars + glowing amber doors
    add_box(bm, (0.0, 0.0, 5.4), (10.6, 10.6, 5.4), zone=0)
    add_box(bm, (0.0, -5.36, 5.0), (3.4, 0.25, 3.6), zone=1)
    for ang in range(0, 360, 45):
        rad = math.radians(ang)
        add_cone_or_cyl(bm, (math.cos(rad) * 6.5, math.sin(rad) * 6.5, 5.4), 0.52, 0.44, 5.6, segs=10, zone=0)
    add_upturned_roof(bm, 8.1, 12.6, 12.6, 3.0, overhang=1.8, flare=0.76, zone_roof=2, zone_trim=1)
    # Tier 2 upper shrine hall + glowing amber lattice balconies
    add_box(bm, (0.0, 0.0, 13.0), (8.0, 8.0, 4.4), zone=0)
    for sy in (-4.06, 4.06):
        add_box(bm, (0.0, sy, 13.0), (3.6, 0.24, 2.5), zone=1)
    add_upturned_roof(bm, 15.2, 9.8, 9.8, 2.8, overhang=1.55, flare=0.68, zone_roof=2, zone_trim=1)
    # Tier 3 belfry & tall gilded finial spire
    add_box(bm, (0.0, 0.0, 19.6), (5.4, 5.4, 3.4), zone=1)
    add_upturned_roof(bm, 21.3, 6.8, 6.8, 2.6, overhang=1.3, flare=0.62, zone_roof=2, zone_trim=1)
    add_cone_or_cyl(bm, (0.0, 0.0, 25.8), 0.78, 0.1, 4.4, segs=10, zone=1)
    add_icosphere(bm, (0.0, 0.0, 25.1), (0.82, 0.82, 0.82), subdivs=2, zone=1, smooth=True)
    zones = [
        {"base": [168, 40, 38], "hi": [208, 64, 54], "lo": [104, 22, 22], "pattern": "planks"},
        {"base": [232, 178, 66], "hi": [255, 220, 112], "lo": [134, 92, 32], "pattern": "shoji"},
        {"base": [34, 42, 72], "hi": [54, 68, 112], "lo": [20, 24, 44], "pattern": "shingles"},
        {"base": [156, 148, 136], "hi": [188, 180, 166], "lo": [98, 92, 82], "pattern": "stone"},
    ]
    return bm, zones


def build_arched_village_bridge() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: plank deck, Zone 1: dark timber/crimson rails, Zone 2: warm lantern cap, Zone 3: stone abutments
    span = 16.0
    segs = 10
    arch_h = 2.1
    for i in range(segs):
        t = (i + 0.5) / segs - 0.5
        x = t * span
        z = math.cos(t * math.pi) * arch_h + 0.6
        slope_deg = math.degrees(math.atan(-math.sin(t * math.pi) * math.pi * arch_h / span))
        add_box(bm, (x, 0.0, z), (span / segs + 0.25, 5.4, 0.55), rot_deg=(0.0, -slope_deg, 0.0), zone=0)
        for sy in (-2.55, 2.55):
            add_box(bm, (x, sy, z + 0.95), (span / segs + 0.22, 0.26, 0.26), rot_deg=(0.0, -slope_deg, 0.0), zone=1)
    # Posts + lantern caps
    for sx in (-7.6, -3.8, 0.0, 3.8, 7.6):
        t = sx / span
        z = math.cos(t * math.pi) * arch_h + 0.6
        for sy in (-2.55, 2.55):
            add_box(bm, (sx, sy, z + 0.95), (0.42, 0.42, 1.9), zone=1)
            if abs(sx) > 7.0 or sx == 0.0:
                add_box(bm, (sx, sy, z + 2.1), (0.56, 0.56, 0.48), zone=2)
    # Stone approach abutments
    for sx in (-8.6, 8.6):
        add_box(bm, (sx, 0.0, 0.45), (2.2, 6.2, 0.9), zone=3, bevel=0.05)
    zones = [
        {"base": [168, 114, 68], "hi": [198, 142, 88], "lo": [112, 72, 42], "pattern": "planks"},
        {"base": [156, 44, 40], "hi": [196, 68, 58], "lo": [94, 26, 24], "pattern": "planks"},
        {"base": [248, 206, 108], "hi": [255, 232, 158], "lo": [192, 146, 56], "pattern": "shoji"},
        {"base": [158, 152, 142], "hi": [188, 182, 170], "lo": [108, 102, 94], "pattern": "stone"},
    ]
    return bm, zones


def build_cliff_backdrop_segment() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Smooth-shaded organic anime massif ridges + terraced mossy ledges
    peaks = [
        ((0.0, 0.0, 14.5), (15.0, 9.6, 15.8), 0.22, 11, 0),
        ((-11.5, 1.4, 10.2), (10.6, 8.0, 11.2), 0.20, 23, 0),
        ((12.0, 1.0, 11.0), (11.2, 8.2, 11.8), 0.20, 37, 0),
        ((-5.8, -3.6, 5.5), (8.8, 6.4, 6.0), 0.16, 51, 1),
        ((6.4, -3.4, 5.1), (8.6, 6.2, 5.7), 0.16, 67, 1),
    ]
    for ctr, sc, amp, sd, zn in peaks:
        add_icosphere(bm, ctr, sc, subdivs=3, noise_amp=amp, seed=sd, zone=zn, smooth=True)
    # Flatten bottom below z=0 so it grounds cleanly
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    zones = [
        {"base": [132, 110, 90], "hi": [166, 142, 118], "lo": [78, 66, 54], "cap": [84, 158, 74], "pattern": "cliff"},
        {"base": [104, 88, 76], "hi": [134, 114, 98], "lo": [64, 54, 46], "cap": [72, 142, 64], "pattern": "cliff"},
        {"base": [82, 154, 72], "hi": [114, 186, 94], "lo": [52, 108, 48], "pattern": "foliage"},
        {"base": [122, 110, 98], "hi": [148, 136, 122], "lo": [78, 70, 62], "pattern": "stone"},
    ]
    return bm, zones


def build_layered_sakura_tree() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: sakura blossom clusters, Zone 1: light blossom highlight clusters, Zone 2: gnarled dark bark trunk/branches
    # Root flare + curved multi-segment trunk
    add_cone_or_cyl(bm, (0.0, 0.0, 0.8), 1.45, 0.88, 1.6, segs=8, zone=2)
    add_cone_or_cyl(bm, (0.15, -0.1, 2.7), 0.88, 0.62, 2.4, segs=8, rot_deg=(4.0, 8.0, 0.0), zone=2)
    add_cone_or_cyl(bm, (0.45, 0.15, 4.6), 0.62, 0.36, 2.2, segs=7, rot_deg=(-8.0, 14.0, 0.0), zone=2)
    # 3 spreading structural boughs
    boughs = [
        ((-1.2, 0.6, 5.0), 0.42, 0.2, 3.0, (18.0, -34.0, 0.0)),
        ((1.6, -0.8, 5.2), 0.40, 0.2, 3.2, (-20.0, 32.0, 0.0)),
        ((0.2, 1.4, 5.5), 0.38, 0.18, 2.8, (30.0, 8.0, 0.0)),
    ]
    for ctr, r1, r2, h, rot in boughs:
        add_cone_or_cyl(bm, ctr, r1, r2, h, segs=7, rot_deg=rot, zone=2)
    # 8 overlapping layered sculpted blossom clouds (never a single lollipop sphere!)
    clouds = [
        ((0.2, 0.2, 7.6), (3.4, 3.2, 2.1), 11, 0),
        ((-2.4, 0.8, 6.3), (2.7, 2.5, 1.7), 21, 1),
        ((2.7, -1.0, 6.5), (2.8, 2.6, 1.8), 31, 0),
        ((0.4, 2.5, 6.7), (2.5, 2.4, 1.6), 41, 1),
        ((-1.1, -2.1, 6.2), (2.4, 2.2, 1.5), 51, 0),
        ((1.8, 1.8, 7.1), (2.2, 2.1, 1.5), 61, 1),
        ((-1.8, -0.4, 7.3), (2.1, 2.0, 1.4), 71, 0),
        ((0.0, 0.0, 8.8), (2.2, 2.1, 1.3), 81, 1),
    ]
    for ctr, sc, sd, zn in clouds:
        add_icosphere(bm, ctr, sc, subdivs=2, noise_amp=0.16, seed=sd, zone=zn)
    zones = [
        {"base": [244, 138, 182], "hi": [255, 194, 222], "lo": [196, 86, 136], "pattern": "foliage"},
        {"base": [252, 174, 206], "hi": [255, 222, 236], "lo": [212, 114, 158], "pattern": "foliage"},
        {"base": [88, 56, 44], "hi": [116, 76, 58], "lo": [52, 32, 26], "pattern": "planks"},
        {"base": [244, 138, 182], "hi": [255, 194, 222], "lo": [196, 86, 136], "pattern": "foliage"},
    ]
    return bm, zones


def build_layered_pine_tree() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: emerald pine foliage, Zone 1: sunlit jade tips, Zone 2: pine bark
    add_cone_or_cyl(bm, (0.0, 0.0, 2.2), 0.78, 0.42, 4.4, segs=8, zone=2)
    add_cone_or_cyl(bm, (0.0, 0.0, 6.2), 0.42, 0.14, 4.2, segs=7, zone=2)
    tiers = [
        (3.4, 3.3, 2.1, 0),
        (5.0, 2.8, 1.9, 1),
        (6.5, 2.3, 1.8, 0),
        (7.9, 1.7, 1.6, 1),
        (9.1, 1.1, 1.4, 0),
    ]
    for zc, rad, h, zn in tiers:
        for k in range(5):
            ang = math.radians(k * 72.0 + zc * 19.0)
            ox = math.cos(ang) * rad * 0.35
            oy = math.sin(ang) * rad * 0.35
            add_cone_or_cyl(bm, (ox, oy, zc), rad * 0.68, 0.18, h, segs=7, rot_deg=(0.0, 0.0, k * 25.0), zone=zn)
    zones = [
        {"base": [44, 122, 72], "hi": [74, 166, 98], "lo": [24, 76, 44], "pattern": "foliage"},
        {"base": [58, 146, 84], "hi": [96, 192, 114], "lo": [32, 92, 52], "pattern": "foliage"},
        {"base": [84, 54, 38], "hi": [112, 74, 52], "lo": [52, 32, 22], "pattern": "planks"},
        {"base": [44, 122, 72], "hi": [74, 166, 98], "lo": [24, 76, 44], "pattern": "foliage"},
    ]
    return bm, zones


def build_ornate_summon_shrine() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: obsidian-slate stone dais, Zone 1: gilded gold filigree, Zone 2: crimson/sapphire torii lintel, Zone 3: glowing celestial crystal orb
    add_cone_or_cyl(bm, (0.0, 0.0, 0.45), 6.2, 5.8, 0.9, segs=8, zone=0)
    add_cone_or_cyl(bm, (0.0, 0.0, 1.25), 4.8, 4.5, 0.7, segs=8, zone=0)
    # Torii pillars + double curved lintels
    for sx in (-3.2, 3.2):
        add_cone_or_cyl(bm, (sx, 0.0, 4.6), 0.54, 0.44, 6.2, segs=10, zone=2)
        add_cone_or_cyl(bm, (sx, 0.0, 1.85), 0.72, 0.62, 0.7, segs=8, zone=1)
    add_box(bm, (0.0, 0.0, 6.4), (7.6, 0.68, 0.58), zone=2)
    add_box(bm, (0.0, 0.0, 7.85), (9.4, 0.96, 0.74), zone=1)
    for sx in (-4.4, 4.4):
        add_box(bm, (sx, 0.0, 8.1), (1.3, 1.0, 0.7), rot_deg=(0.0, sx * -4.2, 0.0), zone=1)
    # Central celestial orb pedestal
    add_cone_or_cyl(bm, (0.0, 0.0, 2.3), 1.35, 0.95, 1.4, segs=8, zone=1)
    add_icosphere(bm, (0.0, 0.0, 3.9), (1.05, 1.05, 1.05), subdivs=2, zone=3)
    zones = [
        {"base": [62, 68, 86], "hi": [92, 102, 126], "lo": [34, 38, 52], "pattern": "stone"},
        {"base": [224, 174, 62], "hi": [252, 214, 104], "lo": [146, 104, 32], "pattern": "shoji"},
        {"base": [168, 42, 52], "hi": [212, 68, 78], "lo": [104, 24, 32], "pattern": "planks"},
        {"base": [96, 218, 255], "hi": [184, 244, 255], "lo": [44, 134, 212], "pattern": "shoji"},
    ]
    return bm, zones


def build_village_lantern_post() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: dark timber post, Zone 1: stone plinth, Zone 2: slate cap, Zone 3: warm lantern core
    add_box(bm, (0.0, 0.0, 0.45), (1.35, 1.35, 0.9), zone=1, bevel=0.06)
    add_box(bm, (0.0, 0.0, 3.6), (0.48, 0.48, 5.6), zone=0)
    add_box(bm, (0.85, 0.0, 6.2), (2.1, 0.36, 0.36), zone=0)
    add_box(bm, (1.55, 0.0, 5.15), (0.95, 0.95, 1.25), zone=3)
    add_upturned_roof(bm, 5.8, 1.35, 1.35, 0.75, overhang=0.32, flare=0.14, zone_roof=2, zone_trim=0)
    # Shift upper roof to cantilever over lantern
    for v in bm.verts:
        if v.co.z > 5.78 and abs(v.co.x) < 1.2 and v.co.x > -0.95:
            pass
    # Actually place roof centered at x=1.55 directly via helper offset:
    # Let's rebuild lantern head cleanly centered around x=1.55 by removing faces > 5.75 and adding centered box cap:
    bm2 = bmesh.new()
    add_box(bm2, (0.0, 0.0, 0.45), (1.35, 1.35, 0.9), zone=1, bevel=0.06)
    add_box(bm2, (0.0, 0.0, 3.6), (0.48, 0.48, 5.6), zone=0)
    add_box(bm2, (0.85, 0.0, 6.2), (2.2, 0.36, 0.36), zone=0)
    add_box(bm2, (1.55, 0.0, 5.15), (0.92, 0.92, 1.25), zone=3)
    add_box(bm2, (1.55, 0.0, 5.95), (1.45, 1.45, 0.25), zone=2)
    add_cone_or_cyl(bm2, (1.55, 0.0, 6.32), 0.78, 0.16, 0.55, segs=4, rot_deg=(0.0, 0.0, 45.0), zone=2)
    bm.free()
    zones = [
        {"base": [78, 52, 36], "hi": [108, 72, 48], "lo": [48, 30, 20], "pattern": "planks"},
        {"base": [148, 144, 136], "hi": [178, 174, 166], "lo": [98, 94, 88], "pattern": "stone"},
        {"base": [48, 58, 82], "hi": [72, 86, 118], "lo": [28, 34, 52], "pattern": "shingles"},
        {"base": [255, 214, 112], "hi": [255, 242, 184], "lo": [218, 152, 48], "pattern": "shoji"},
    ]
    return bm2, zones


def build_crate_prop_cluster() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: crate planks, Zone 1: iron trim, Zone 2: barrel stave wood, Zone 3: canvas sack
    add_box(bm, (-0.85, 0.0, 0.9), (1.8, 1.8, 1.8), rot_deg=(0.0, 0.0, 12.0), zone=0, bevel=0.04)
    add_box(bm, (-0.85, 0.0, 1.72), (1.86, 1.86, 0.18), rot_deg=(0.0, 0.0, 12.0), zone=1)
    add_box(bm, (0.95, 0.35, 0.7), (1.4, 1.4, 1.4), rot_deg=(0.0, 0.0, -18.0), zone=0, bevel=0.04)
    add_box(bm, (-0.45, 0.15, 2.35), (1.1, 1.1, 1.1), rot_deg=(0.0, 0.0, 32.0), zone=0, bevel=0.04)
    add_cone_or_cyl(bm, (0.7, -1.05, 0.95), 0.72, 0.66, 1.9, segs=10, zone=2)
    add_cone_or_cyl(bm, (0.7, -1.05, 1.45), 0.75, 0.75, 0.16, segs=10, zone=1)
    add_cone_or_cyl(bm, (0.7, -1.05, 0.45), 0.75, 0.75, 0.16, segs=10, zone=1)
    add_icosphere(bm, (-0.2, -1.25, 0.55), (0.68, 0.56, 0.56), subdivs=1, noise_amp=0.1, seed=9, zone=3)
    zones = [
        {"base": [174, 118, 66], "hi": [206, 148, 88], "lo": [116, 76, 40], "pattern": "planks"},
        {"base": [74, 82, 96], "hi": [108, 118, 134], "lo": [44, 48, 58], "pattern": "stone"},
        {"base": [146, 92, 52], "hi": [178, 118, 68], "lo": [96, 58, 32], "pattern": "planks"},
        {"base": [212, 194, 158], "hi": [236, 220, 186], "lo": [156, 138, 108], "pattern": "stone"},
    ]
    return bm, zones


def build_hair_spiky_shonen() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: dark indigo-black spiky anime hair, Zone 1: subtle navy highlight / headband trim
    add_icosphere(bm, (0.0, 0.0, 0.65), (0.84, 0.86, 0.76), subdivs=2, zone=0)
    # 12 radial dynamic spikes fanning around crown, bangs, and back
    spikes = [
        ((0.0, -0.58, 0.92), (0.12, -1.22, 0.58), (0.06, -0.15, 0.14), 0.24, 0.14),
        ((-0.34, -0.55, 0.92), (-0.64, -1.16, 0.54), (-0.1, -0.14, 0.12), 0.22, 0.13),
        ((0.34, -0.55, 0.92), (0.66, -1.14, 0.56), (0.1, -0.14, 0.12), 0.22, 0.13),
        ((-0.58, -0.12, 0.96), (-1.44, -0.24, 1.18), (-0.2, 0.0, 0.22), 0.26, 0.15),
        ((0.58, -0.12, 0.96), (1.46, -0.22, 1.16), (0.2, 0.0, 0.22), 0.26, 0.15),
        ((-0.44, 0.34, 1.04), (-1.28, 0.88, 1.38), (-0.15, 0.15, 0.24), 0.28, 0.16),
        ((0.44, 0.34, 1.04), (1.28, 0.88, 1.38), (0.15, 0.15, 0.24), 0.28, 0.16),
        ((0.0, 0.42, 1.12), (0.04, 1.18, 1.56), (0.0, 0.12, 0.26), 0.3, 0.17),
        ((-0.38, 0.62, 0.72), (-0.98, 1.36, 0.74), (-0.12, 0.2, 0.1), 0.24, 0.14),
        ((0.38, 0.62, 0.72), (0.98, 1.36, 0.74), (0.12, 0.2, 0.1), 0.24, 0.14),
        ((0.0, 0.68, 0.66), (0.0, 1.46, 0.54), (0.0, 0.22, 0.08), 0.26, 0.15),
        ((0.0, 0.12, 1.24), (-0.18, 0.42, 1.78), (-0.08, 0.1, 0.15), 0.24, 0.14),
    ]
    for base, tip, mid, w, th in spikes:
        add_hair_spike(bm, base, tip, mid, w, th, zone=0)
    zones = [
        {"base": [36, 44, 72], "hi": [84, 108, 168], "lo": [18, 22, 38], "pattern": "hair"},
        {"base": [48, 62, 102], "hi": [104, 134, 202], "lo": [24, 30, 52], "pattern": "hair"},
        {"base": [36, 44, 72], "hi": [84, 108, 168], "lo": [18, 22, 38], "pattern": "hair"},
        {"base": [36, 44, 72], "hi": [84, 108, 168], "lo": [18, 22, 38], "pattern": "hair"},
    ]
    return bm, zones


def build_hair_swept_rival() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Sleek silver-white asymmetric swept rival hair
    add_icosphere(bm, (0.0, 0.0, 0.65), (0.83, 0.86, 0.75), subdivs=2, zone=0)
    spikes = [
        ((0.18, -0.56, 0.96), (-0.42, -1.14, 0.48), (-0.18, -0.18, 0.12), 0.30, 0.14),
        ((0.42, -0.46, 0.92), (-0.08, -1.16, 0.52), (-0.14, -0.16, 0.1), 0.24, 0.12),
        ((-0.44, -0.34, 0.94), (-0.82, -0.96, 0.44), (-0.14, -0.12, 0.08), 0.24, 0.12),
        ((-0.54, 0.12, 0.92), (-1.12, 0.66, 0.78), (-0.18, 0.14, 0.1), 0.26, 0.14),
        ((0.54, 0.12, 0.92), (1.14, 0.66, 0.78), (0.18, 0.14, 0.1), 0.26, 0.14),
        ((0.0, 0.48, 1.02), (0.0, 1.24, 0.98), (0.0, 0.22, 0.16), 0.34, 0.16),
        ((-0.36, 0.58, 0.84), (-0.72, 1.32, 0.46), (-0.1, 0.22, 0.06), 0.28, 0.14),
        ((0.36, 0.58, 0.84), (0.72, 1.32, 0.46), (0.1, 0.22, 0.06), 0.28, 0.14),
        ((0.0, 0.66, 0.62), (0.0, 1.36, 0.18), (0.0, 0.22, 0.04), 0.32, 0.14),
    ]
    for base, tip, mid, w, th in spikes:
        add_hair_spike(bm, base, tip, mid, w, th, zone=0)
    zones = [
        {"base": [216, 224, 242], "hi": [248, 252, 255], "lo": [146, 158, 188], "pattern": "hair"},
        {"base": [196, 206, 228], "hi": [242, 246, 255], "lo": [128, 140, 172], "pattern": "hair"},
        {"base": [216, 224, 242], "hi": [248, 252, 255], "lo": [146, 158, 188], "pattern": "hair"},
        {"base": [216, 224, 242], "hi": [248, 252, 255], "lo": [146, 158, 188], "pattern": "hair"},
    ]
    return bm, zones


def build_hair_ronin_tail() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: crimson-auburn samurai ponytail hair, Zone 1: gold hair tie band
    add_icosphere(bm, (0.0, 0.0, 0.66), (0.83, 0.86, 0.75), subdivs=2, zone=0)
    # Parted front bangs
    add_hair_spike(bm, (-0.18, -0.56, 0.94), (-0.64, -1.04, 0.46), (-0.14, -0.14, 0.1), 0.24, 0.12, zone=0)
    add_hair_spike(bm, (0.18, -0.56, 0.94), (0.64, -1.04, 0.46), (0.14, -0.14, 0.1), 0.24, 0.12, zone=0)
    # Gold ponytail clasp + cascading high ponytail
    add_cone_or_cyl(bm, (0.0, 0.78, 0.98), 0.24, 0.22, 0.28, segs=10, rot_deg=(65.0, 0.0, 0.0), zone=1)
    add_hair_spike(bm, (0.0, 0.82, 0.98), (0.0, 1.88, 0.12), (0.0, 0.48, 0.34), 0.36, 0.22, zone=0)
    add_hair_spike(bm, (-0.16, 0.80, 0.94), (-0.42, 1.66, 0.22), (-0.12, 0.42, 0.22), 0.24, 0.14, zone=0)
    add_hair_spike(bm, (0.16, 0.80, 0.94), (0.42, 1.66, 0.22), (0.12, 0.42, 0.22), 0.24, 0.14, zone=0)
    zones = [
        {"base": [146, 38, 48], "hi": [212, 74, 88], "lo": [78, 18, 26], "pattern": "hair"},
        {"base": [232, 182, 62], "hi": [255, 224, 118], "lo": [148, 106, 28], "pattern": "shoji"},
        {"base": [146, 38, 48], "hi": [212, 74, 88], "lo": [78, 18, 26], "pattern": "hair"},
        {"base": [146, 38, 48], "hi": [212, 74, 88], "lo": [78, 18, 26], "pattern": "hair"},
    ]
    return bm, zones


def build_courtyard_planter_bed() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Zone 0: carved stone curb + corner bollards, Zone 1: lush grass & leafy shrubs, Zone 2: sakura blossom tufts, Zone 3: golden marigold accents
    add_box(bm, (0.0, 0.0, 0.45), (9.4, 5.2, 0.9), zone=0, bevel=0.07)
    add_box(bm, (0.0, 0.0, 0.65), (8.4, 4.2, 0.72), zone=1)
    for sx in (-4.45, 4.45):
        for sy in (-2.35, 2.35):
            add_box(bm, (sx, sy, 0.75), (0.68, 0.68, 1.5), zone=0, bevel=0.05)
    # Sculpted lush shrub mounds + blooming flower clusters
    shrubs = [
        ((-2.6, 0.0, 1.25), (1.75, 1.45, 0.95), 11, 1),
        ((0.0, 0.25, 1.45), (2.05, 1.65, 1.15), 23, 1),
        ((2.6, -0.1, 1.25), (1.7, 1.4, 0.95), 37, 1),
        ((-1.2, -0.8, 1.15), (1.25, 1.05, 0.78), 47, 1),
        ((1.3, 0.85, 1.15), (1.25, 1.05, 0.78), 59, 1),
    ]
    for ctr, sc, sd, zn in shrubs:
        add_icosphere(bm, ctr, sc, subdivs=2, noise_amp=0.18, seed=sd, zone=zn, smooth=True)
    for fx, fy, fz, zn, sd in [
        (-2.8, 0.4, 2.05, 2, 13), (-0.4, 0.1, 2.45, 2, 29), (2.4, 0.3, 2.05, 2, 43),
        (-1.4, -0.7, 1.8, 3, 61), (1.5, -0.5, 1.85, 3, 73), (0.5, 0.9, 2.1, 3, 89),
    ]:
        add_icosphere(bm, (fx, fy, fz), (0.52, 0.52, 0.42), subdivs=1, noise_amp=0.14, seed=sd, zone=zn, smooth=True)
    zones = [
        {"base": [162, 154, 142], "hi": [194, 186, 174], "lo": [104, 98, 88], "pattern": "stone"},
        {"base": [62, 148, 72], "hi": [96, 188, 102], "lo": [34, 96, 44], "pattern": "foliage"},
        {"base": [244, 138, 182], "hi": [255, 198, 224], "lo": [196, 86, 136], "pattern": "foliage"},
        {"base": [248, 196, 74], "hi": [255, 228, 128], "lo": [194, 132, 34], "pattern": "foliage"},
    ]
    return bm, zones


# --- vault_raid (8 assets) ---

def _vault_zones() -> list[dict]:
    return [
        {"base": [34, 40, 56], "hi": [64, 76, 104], "lo": [18, 22, 32], "pattern": "stone"},
        {"base": [78, 86, 108], "hi": [114, 128, 158], "lo": [44, 48, 64], "pattern": "stone"},
        {"base": [228, 178, 56], "hi": [255, 224, 108], "lo": [146, 104, 24], "pattern": "shoji"},
        {"base": [18, 28, 46], "hi": [56, 224, 255], "lo": [12, 16, 28], "pattern": "neon"},
    ]


def build_vault_obsidian_door() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Heavy circular/octagonal vault blast door inside chamfered obsidian bulkhead frame
    add_box(bm, (0.0, 0.0, 0.5), (14.4, 3.8, 1.0), zone=0, bevel=0.08)
    for sx in (-5.6, 5.6):
        add_box(bm, (sx, 0.0, 6.2), (2.4, 3.2, 11.4), zone=0, bevel=0.08)
        add_box(bm, (sx * 0.85, -1.65, 6.2), (0.45, 0.28, 9.8), zone=3)
    add_box(bm, (0.0, 0.0, 11.4), (13.6, 3.4, 2.2), zone=1, bevel=0.08)
    # Recessed blast wheel door & hydraulic ring
    add_box(bm, (0.0, 0.15, 5.7), (9.2, 1.4, 9.4), zone=1, bevel=0.1)
    add_cone_or_cyl(bm, (0.0, -0.75, 5.7), 3.6, 3.4, 0.9, segs=12, rot_deg=(90.0, 0.0, 0.0), zone=2, smooth=True)
    add_cone_or_cyl(bm, (0.0, -1.25, 5.7), 2.3, 2.1, 0.55, segs=12, rot_deg=(90.0, 0.0, 0.0), zone=0, smooth=True)
    add_icosphere(bm, (0.0, -1.55, 5.7), (1.05, 0.55, 1.05), subdivs=2, zone=3, smooth=True)
    for ang in range(0, 360, 45):
        rad = math.radians(ang)
        add_box(bm, (math.cos(rad) * 2.9, -1.05, 5.7 + math.sin(rad) * 2.9), (0.42, 0.5, 1.15), rot_deg=(0.0, ang + 90.0, 0.0), zone=2)
    return bm, _vault_zones()


def build_vault_relic_pedestal() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 0.45), 3.8, 3.4, 0.9, segs=8, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 1.45), 2.7, 2.3, 1.1, segs=8, zone=1, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 2.65), 1.85, 2.05, 1.3, segs=8, zone=0, smooth=True)
    for ang in range(0, 360, 90):
        rad = math.radians(ang)
        add_box(bm, (math.cos(rad) * 2.05, math.sin(rad) * 2.05, 2.2), (0.42, 0.42, 2.2), zone=2)
    # Suspended glowing diamond relic
    add_cone_or_cyl(bm, (0.0, 0.0, 5.2), 0.95, 0.06, 1.65, segs=6, zone=3)
    add_cone_or_cyl(bm, (0.0, 0.0, 3.85), 0.06, 0.95, 1.15, segs=6, zone=3)
    return bm, _vault_zones()


def build_vault_laser_arch() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for sx in (-4.4, 4.4):
        add_box(bm, (sx, 0.0, 0.5), (2.2, 2.2, 1.0), zone=0, bevel=0.06)
        add_box(bm, (sx, 0.0, 4.8), (1.35, 1.35, 7.6), zone=1, bevel=0.05)
        for z in (2.2, 4.4, 6.6):
            add_box(bm, (sx - (0.68 if sx > 0 else -0.68), 0.0, z), (0.28, 0.45, 0.45), zone=3)
    add_box(bm, (0.0, 0.0, 8.9), (11.2, 1.8, 1.35), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 9.75), (7.6, 1.1, 0.6), zone=2)
    for z in (2.2, 4.4, 6.6):
        add_cone_or_cyl(bm, (0.0, 0.0, z), 0.09, 0.09, 7.6, segs=8, rot_deg=(0.0, 90.0, 0.0), zone=3, smooth=True)
    return bm, _vault_zones()


def build_vault_bunker_wall() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.7), (16.0, 4.6, 1.4), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 5.2), (15.6, 3.2, 7.6), zone=1)
    for sx in (-6.2, 0.0, 6.2):
        add_box(bm, (sx, -1.65, 4.6), (1.6, 1.1, 8.0), rot_deg=(-8.0, 0.0, 0.0), zone=0, bevel=0.06)
        add_box(bm, (sx, -2.15, 5.2), (0.42, 0.22, 5.6), zone=3)
    add_box(bm, (0.0, 0.0, 9.35), (16.2, 4.2, 0.9), zone=2, bevel=0.06)
    return bm, _vault_zones()


def build_vault_gold_chest() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 1.15), (4.4, 2.8, 2.3), zone=0, bevel=0.08)
    for sx in (-1.9, 0.0, 1.9):
        add_box(bm, (sx, 0.0, 1.25), (0.38, 2.95, 2.4), zone=2)
    add_box(bm, (0.0, 0.25, 2.85), (4.55, 2.95, 1.3), rot_deg=(-12.0, 0.0, 0.0), zone=1, bevel=0.1)
    add_box(bm, (0.0, -1.48, 2.1), (0.85, 0.3, 0.95), zone=2)
    add_icosphere(bm, (0.0, -1.65, 2.1), (0.34, 0.2, 0.42), subdivs=2, zone=3, smooth=True)
    return bm, _vault_zones()


def build_vault_extract_beacon() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 0.45), 5.6, 5.1, 0.9, segs=12, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 1.05), 3.9, 3.6, 0.45, segs=12, zone=3, smooth=True)
    for ang in (0, 120, 240):
        rad = math.radians(ang)
        add_box(bm, (math.cos(rad) * 2.4, math.sin(rad) * 2.4, 3.6), (0.62, 0.62, 5.4), rot_deg=(0.0, 0.0, ang), zone=1, bevel=0.05)
    add_cone_or_cyl(bm, (0.0, 0.0, 6.2), 1.4, 0.95, 1.2, segs=10, zone=2, smooth=True)
    add_icosphere(bm, (0.0, 0.0, 8.1), (1.1, 1.1, 1.6), subdivs=2, zone=3, smooth=True)
    return bm, _vault_zones()


def build_vault_neon_pillar() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 0.65), 2.3, 2.0, 1.3, segs=8, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 6.0), 1.45, 1.35, 9.6, segs=8, zone=1, smooth=True)
    for z in (3.2, 6.2, 9.2):
        add_cone_or_cyl(bm, (0.0, 0.0, z), 1.65, 1.65, 0.45, segs=8, zone=3, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 11.4), 1.75, 2.25, 1.2, segs=8, zone=2, smooth=True)
    return bm, _vault_zones()


def build_vault_tactical_crates() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (-0.95, 0.0, 0.95), (2.2, 1.9, 1.9), rot_deg=(0.0, 0.0, 10.0), zone=0, bevel=0.06)
    add_box(bm, (-0.95, 0.0, 1.75), (2.28, 1.98, 0.25), rot_deg=(0.0, 0.0, 10.0), zone=2)
    add_box(bm, (1.15, 0.4, 0.75), (1.6, 1.5, 1.5), rot_deg=(0.0, 0.0, -16.0), zone=1, bevel=0.05)
    add_box(bm, (-0.35, 0.1, 2.55), (1.35, 1.2, 1.3), rot_deg=(0.0, 0.0, 28.0), zone=1, bevel=0.05)
    add_cone_or_cyl(bm, (0.7, -1.15, 0.9), 0.58, 0.58, 1.8, segs=10, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.7, -1.15, 1.4), 0.62, 0.62, 0.2, segs=10, zone=3, smooth=True)
    return bm, _vault_zones()


# --- corsair_harbor (8 assets) ---

def _harbor_zones() -> list[dict]:
    return [
        {"base": [146, 98, 62], "hi": [182, 128, 84], "lo": [88, 56, 34], "pattern": "planks"},
        {"base": [156, 146, 132], "hi": [194, 184, 168], "lo": [96, 88, 78], "pattern": "stone"},
        {"base": [148, 52, 44], "hi": [194, 78, 64], "lo": [88, 28, 24], "pattern": "shingles"},
        {"base": [250, 206, 96], "hi": [255, 236, 152], "lo": [168, 122, 42], "pattern": "shoji"},
    ]


def build_harbor_timber_pier() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Weathered dock deck planks + pilings + mooring cleats
    add_box(bm, (0.0, 0.0, 2.2), (16.0, 7.2, 0.65), zone=0, bevel=0.04)
    for sx in (-7.2, -2.4, 2.4, 7.2):
        for sy in (-3.1, 3.1):
            add_cone_or_cyl(bm, (sx, sy, 1.9), 0.44, 0.40, 3.8, segs=10, zone=0, smooth=True)
            add_cone_or_cyl(bm, (sx, sy, 3.65), 0.5, 0.48, 0.25, segs=10, zone=3, smooth=True)
    add_box(bm, (0.0, -3.5, 1.15), (3.6, 1.8, 1.8), zone=1, bevel=0.06)
    return bm, _harbor_zones()


def build_harbor_tavern_house() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.7), (13.8, 10.6, 1.4), zone=1, bevel=0.08)
    add_box(bm, (0.0, 0.0, 3.9), (12.4, 9.2, 5.0), zone=1)
    for sx in (-6.15, 6.15):
        for sy in (-4.55, 4.55):
            add_box(bm, (sx, sy, 4.0), (0.6, 0.6, 5.2), zone=0)
    add_box(bm, (0.0, -4.68, 2.9), (2.4, 0.25, 3.0), zone=0)
    add_box(bm, (0.0, -4.74, 2.9), (1.85, 0.16, 2.65), zone=3)
    for wx in (-3.8, 3.8):
        add_box(bm, (wx, -4.68, 3.9), (2.1, 0.24, 1.8), zone=0)
        add_box(bm, (wx, -4.74, 3.9), (1.65, 0.16, 1.4), zone=3)
    add_upturned_roof(bm, 6.4, 13.0, 9.8, 2.6, overhang=1.2, flare=0.45, zone_roof=2, zone_trim=0)
    add_box(bm, (0.0, 0.0, 9.1), (8.2, 6.8, 3.2), zone=0)
    add_box(bm, (0.0, -3.45, 9.1), (3.4, 0.22, 1.7), zone=3)
    add_upturned_roof(bm, 10.7, 8.8, 7.4, 3.0, overhang=1.1, flare=0.52, zone_roof=2, zone_trim=0)
    return bm, _harbor_zones()


def build_harbor_cannon_tower() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 0.8), 5.6, 5.2, 1.6, segs=12, zone=1, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 5.8), 4.6, 3.9, 8.4, segs=12, zone=1, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 10.6), 4.5, 4.6, 1.3, segs=12, zone=0, smooth=True)
    for ang in range(0, 360, 45):
        rad = math.radians(ang)
        add_box(bm, (math.cos(rad) * 4.2, math.sin(rad) * 4.2, 11.7), (1.05, 0.75, 1.0), rot_deg=(0.0, 0.0, ang), zone=1)
    add_cone_or_cyl(bm, (0.0, -4.4, 9.0), 0.45, 0.35, 3.2, segs=10, rot_deg=(90.0, 0.0, 0.0), zone=3, smooth=True)
    add_upturned_roof(bm, 12.1, 6.8, 6.8, 2.8, overhang=0.95, flare=0.42, zone_roof=2, zone_trim=0)
    return bm, _harbor_zones()


def build_harbor_sea_cliff() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for ctr, sc, amp, sd, zn in [
        ((0.0, 0.0, 13.0), (14.5, 9.2, 14.5), 0.22, 19, 0),
        ((-10.5, 1.2, 9.0), (10.0, 7.6, 10.0), 0.19, 31, 0),
        ((10.8, 0.9, 9.6), (10.2, 7.8, 10.6), 0.19, 43, 1),
    ]:
        add_icosphere(bm, ctr, sc, subdivs=3, noise_amp=amp, seed=sd, zone=zn, smooth=True)
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    zones = [
        {"base": [96, 98, 104], "hi": [132, 134, 140], "lo": [54, 56, 62], "cap": [66, 158, 86], "pattern": "cliff"},
        {"base": [78, 82, 90], "hi": [112, 116, 124], "lo": [44, 46, 54], "cap": [54, 144, 74], "pattern": "cliff"},
        {"base": [66, 158, 86], "hi": [98, 194, 114], "lo": [38, 104, 52], "pattern": "foliage"},
        {"base": [146, 98, 62], "hi": [182, 128, 84], "lo": [88, 56, 34], "pattern": "planks"},
    ]
    return bm, zones


def build_harbor_palm_cluster() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    # Two curved segmented trunks + arched smooth palm frond blades
    for dx, dy, lean_x, lean_y, hscale in [(-0.8, 0.0, -1.6, 0.8, 1.0), (1.1, 0.5, 1.8, -0.7, 0.82)]:
        top = Vector((dx + lean_x, dy + lean_y, 9.2 * hscale))
        for seg in range(5):
            t = (seg + 0.5) / 5.0
            cx = dx + lean_x * (t ** 1.4)
            cy = dy + lean_y * (t ** 1.4)
            cz = (t * 9.2 * hscale)
            r = (0.58 - 0.28 * t) * hscale
            add_cone_or_cyl(bm, (cx, cy, cz), r * 1.12, r * 0.9, 2.0 * hscale, segs=8, rot_deg=(-lean_y * 3.0, lean_x * 3.0, 0.0), zone=0, smooth=True)
        for k in range(6):
            ang = math.radians(k * 60.0)
            tip = top + Vector((math.cos(ang) * 4.2 * hscale, math.sin(ang) * 4.2 * hscale, -1.2 * hscale))
            add_hair_spike(bm, tuple(top), tuple(tip), (math.cos(ang) * 1.1, math.sin(ang) * 1.1, 1.35), 0.78 * hscale, 0.14 * hscale, zone=1)
    zones = [
        {"base": [132, 92, 58], "hi": [168, 122, 78], "lo": [82, 54, 34], "pattern": "planks"},
        {"base": [52, 152, 74], "hi": [92, 198, 104], "lo": [28, 96, 44], "pattern": "foliage"},
        {"base": [224, 174, 72], "hi": [248, 208, 112], "lo": [146, 108, 38], "pattern": "stone"},
        {"base": [52, 152, 74], "hi": [92, 198, 104], "lo": [28, 96, 44], "pattern": "foliage"},
    ]
    return bm, zones


def build_harbor_galleon_bow() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.6), (8.4, 12.0, 1.2), zone=1, bevel=0.08)
    add_box(bm, (0.0, 1.0, 3.2), (6.4, 9.0, 4.2), zone=0, bevel=0.12)
    add_cone_or_cyl(bm, (0.0, -5.8, 3.4), 2.8, 0.6, 5.6, segs=8, rot_deg=(72.0, 0.0, 0.0), zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, -7.8, 6.2), 0.36, 0.14, 7.6, segs=10, rot_deg=(72.0, 0.0, 0.0), zone=3, smooth=True)
    add_box(bm, (0.0, 1.0, 5.5), (6.8, 8.8, 0.55), zone=2)
    return bm, _harbor_zones()


def build_harbor_lantern_post() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 0.55), 0.95, 0.8, 1.1, segs=8, zone=1, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 3.8), 0.34, 0.28, 5.6, segs=8, zone=0, smooth=True)
    add_box(bm, (0.85, 0.0, 6.3), (2.1, 0.32, 0.32), zone=0)
    add_cone_or_cyl(bm, (1.55, 0.0, 5.25), 0.52, 0.42, 1.25, segs=8, zone=3, smooth=True)
    add_cone_or_cyl(bm, (1.55, 0.0, 6.05), 0.72, 0.14, 0.55, segs=8, zone=2, smooth=True)
    return bm, _harbor_zones()


def build_harbor_barrel_stack() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for bx, by, bz in [(-0.85, 0.0, 1.05), (0.95, 0.25, 1.05), (0.0, -0.3, 2.95)]:
        add_cone_or_cyl(bm, (bx, by, bz), 0.88, 0.82, 2.1, segs=12, zone=0, smooth=True)
        for rz in (bz - 0.55, bz + 0.55):
            add_cone_or_cyl(bm, (bx, by, rz), 0.92, 0.92, 0.16, segs=12, zone=1, smooth=True)
    add_box(bm, (1.2, -1.25, 0.65), (1.3, 1.3, 1.3), rot_deg=(0.0, 0.0, 22.0), zone=2, bevel=0.04)
    return bm, _harbor_zones()


# --- neon_ward (8 assets) ---

def _neon_zones() -> list[dict]:
    return [
        {"base": [34, 38, 54], "hi": [64, 72, 98], "lo": [18, 20, 30], "pattern": "stone"},
        {"base": [20, 26, 44], "hi": [54, 228, 255], "lo": [12, 16, 28], "pattern": "neon"},
        {"base": [44, 30, 58], "hi": [244, 78, 178], "lo": [22, 14, 34], "pattern": "neon"},
        {"base": [252, 208, 102], "hi": [255, 240, 164], "lo": [174, 128, 46], "pattern": "shoji"},
    ]


def build_neon_shophouse_tower() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.65), (13.6, 10.8, 1.3), zone=0, bevel=0.08)
    add_box(bm, (0.0, 0.0, 4.2), (12.4, 9.6, 5.8), zone=0)
    add_box(bm, (0.0, -4.9, 4.9), (11.2, 1.6, 0.55), rot_deg=(12.0, 0.0, 0.0), zone=2)
    add_box(bm, (0.0, -4.85, 2.8), (6.4, 0.25, 3.2), zone=3)
    add_box(bm, (0.0, 0.0, 9.8), (11.0, 8.6, 5.4), zone=1)
    add_box(bm, (4.8, -4.45, 9.6), (1.8, 0.35, 4.2), zone=2)
    add_box(bm, (-4.8, -4.45, 9.6), (1.8, 0.35, 4.2), zone=1)
    add_upturned_roof(bm, 12.5, 11.4, 9.0, 2.8, overhang=1.1, flare=0.45, zone_roof=0, zone_trim=1)
    return bm, _neon_zones()


def build_neon_archway_gate() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for sx in (-4.8, 4.8):
        add_box(bm, (sx, 0.0, 0.7), (2.4, 2.4, 1.4), zone=0, bevel=0.08)
        add_box(bm, (sx, 0.0, 5.4), (1.4, 1.4, 8.2), zone=0, bevel=0.05)
        add_box(bm, (sx, -0.75, 5.4), (0.45, 0.25, 7.2), zone=1)
    add_box(bm, (0.0, 0.0, 8.6), (11.4, 1.3, 0.9), zone=2)
    add_box(bm, (0.0, 0.0, 10.2), (13.2, 1.7, 1.1), zone=1, bevel=0.06)
    add_box(bm, (0.0, -0.92, 10.2), (5.8, 0.25, 0.7), zone=3)
    return bm, _neon_zones()


def build_neon_holo_kiosk() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.4), (5.2, 3.8, 0.8), zone=0, bevel=0.06)
    add_box(bm, (0.0, 0.2, 2.7), (4.4, 2.8, 3.8), zone=0, bevel=0.05)
    add_box(bm, (0.0, -1.25, 2.9), (3.4, 0.2, 2.2), zone=1)
    add_box(bm, (0.0, -0.35, 4.9), (5.0, 3.6, 0.75), rot_deg=(10.0, 0.0, 0.0), zone=2)
    add_box(bm, (0.0, -1.9, 5.5), (3.8, 0.24, 0.8), zone=3)
    return bm, _neon_zones()


def build_neon_skywalk_bridge() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.65), (16.0, 5.8, 0.75), zone=0, bevel=0.05)
    for sy in (-2.75, 2.75):
        add_box(bm, (0.0, sy, 1.55), (15.8, 0.28, 1.25), zone=1)
        for sx in (-6.5, -2.2, 2.2, 6.5):
            add_box(bm, (sx, sy, 1.55), (0.38, 0.42, 1.55), zone=2)
    return bm, _neon_zones()


def build_neon_streetlamp() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_cone_or_cyl(bm, (0.0, 0.0, 0.5), 0.9, 0.75, 1.0, segs=8, zone=0, smooth=True)
    add_cone_or_cyl(bm, (0.0, 0.0, 4.3), 0.28, 0.22, 6.8, segs=8, zone=0, smooth=True)
    add_box(bm, (1.1, 0.0, 7.6), (2.4, 0.3, 0.3), rot_deg=(0.0, -12.0, 0.0), zone=1)
    add_box(bm, (2.05, 0.0, 7.75), (1.15, 0.65, 0.28), zone=1)
    add_box(bm, (-0.5, 0.0, 5.2), (0.28, 0.22, 1.4), zone=2)
    return bm, _neon_zones()


def build_neon_rooftop_vents() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (-0.9, 0.0, 1.05), (3.2, 2.6, 2.1), zone=0, bevel=0.06)
    add_cone_or_cyl(bm, (-0.9, -1.35, 1.05), 0.85, 0.85, 0.35, segs=12, rot_deg=(90.0, 0.0, 0.0), zone=1, smooth=True)
    add_box(bm, (1.8, 0.3, 0.75), (1.8, 1.8, 1.5), zone=0, bevel=0.05)
    add_cone_or_cyl(bm, (1.8, 0.3, 2.1), 0.36, 0.32, 1.5, segs=10, zone=2, smooth=True)
    return bm, _neon_zones()


def build_neon_cyber_planter() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    add_box(bm, (0.0, 0.0, 0.45), (9.0, 4.8, 0.9), zone=0, bevel=0.06)
    add_box(bm, (0.0, 0.0, 0.82), (9.12, 4.92, 0.18), zone=1)
    for ctr, sc, sd in [
        ((-2.3, 0.0, 1.25), (1.65, 1.35, 0.95), 17),
        ((0.0, 0.2, 1.45), (1.95, 1.55, 1.1), 31),
        ((2.3, -0.1, 1.25), (1.65, 1.35, 0.95), 47),
    ]:
        add_icosphere(bm, ctr, sc, subdivs=2, noise_amp=0.16, seed=sd, zone=2, smooth=True)
    zones = [
        {"base": [36, 40, 56], "hi": [68, 76, 102], "lo": [20, 22, 32], "pattern": "stone"},
        {"base": [18, 28, 46], "hi": [56, 228, 255], "lo": [12, 16, 28], "pattern": "neon"},
        {"base": [44, 152, 92], "hi": [84, 214, 134], "lo": [24, 92, 54], "pattern": "foliage"},
        {"base": [244, 78, 178], "hi": [255, 158, 222], "lo": [144, 34, 108], "pattern": "foliage"},
    ]
    return bm, zones


def build_neon_cliff_wall() -> tuple[bmesh.types.BMesh, list[dict]]:
    bm = bmesh.new()
    for ctr, sc, amp, sd, zn in [
        ((0.0, 0.0, 13.5), (14.5, 9.0, 14.8), 0.21, 13, 0),
        ((-10.8, 1.1, 9.6), (10.2, 7.6, 10.6), 0.19, 29, 0),
        ((11.0, 0.8, 10.2), (10.4, 7.8, 11.0), 0.19, 41, 1),
    ]:
        add_icosphere(bm, ctr, sc, subdivs=3, noise_amp=amp, seed=sd, zone=zn, smooth=True)
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    zones = [
        {"base": [62, 68, 92], "hi": [96, 104, 138], "lo": [34, 38, 54], "cap": [54, 174, 122], "pattern": "cliff"},
        {"base": [48, 52, 74], "hi": [78, 84, 114], "lo": [26, 28, 42], "cap": [46, 154, 108], "pattern": "cliff"},
        {"base": [54, 174, 122], "hi": [88, 214, 154], "lo": [32, 108, 74], "pattern": "foliage"},
        {"base": [20, 26, 44], "hi": [54, 228, 255], "lo": [12, 16, 28], "pattern": "neon"},
    ]
    return bm, zones


THEME_ASSETS = {
    "sakura_sanctum": list(WORLD_KIT_ASSETS),
    "vault_raid": [
        "vault_obsidian_door", "vault_relic_pedestal", "vault_laser_arch", "vault_bunker_wall",
        "vault_gold_chest", "vault_extract_beacon", "vault_neon_pillar", "vault_tactical_crates",
    ],
    "corsair_harbor": [
        "harbor_timber_pier", "harbor_tavern_house", "harbor_cannon_tower", "harbor_sea_cliff",
        "harbor_palm_cluster", "harbor_galleon_bow", "harbor_lantern_post", "harbor_barrel_stack",
    ],
    "neon_ward": [
        "neon_shophouse_tower", "neon_archway_gate", "neon_holo_kiosk", "neon_skywalk_bridge",
        "neon_streetlamp", "neon_rooftop_vents", "neon_cyber_planter", "neon_cliff_wall",
    ],
}


BUILDERS = {
    "village_house_timber": build_village_house_timber,
    "grand_shrine_tower": build_grand_shrine_tower,
    "arched_village_bridge": build_arched_village_bridge,
    "cliff_backdrop_segment": build_cliff_backdrop_segment,
    "layered_sakura_tree": build_layered_sakura_tree,
    "layered_pine_tree": build_layered_pine_tree,
    "ornate_summon_shrine": build_ornate_summon_shrine,
    "village_lantern_post": build_village_lantern_post,
    "crate_prop_cluster": build_crate_prop_cluster,
    "courtyard_planter_bed": build_courtyard_planter_bed,
    "hair_spiky_shonen": build_hair_spiky_shonen,
    "hair_swept_rival": build_hair_swept_rival,
    "hair_ronin_tail": build_hair_ronin_tail,
    "vault_obsidian_door": build_vault_obsidian_door,
    "vault_relic_pedestal": build_vault_relic_pedestal,
    "vault_laser_arch": build_vault_laser_arch,
    "vault_bunker_wall": build_vault_bunker_wall,
    "vault_gold_chest": build_vault_gold_chest,
    "vault_extract_beacon": build_vault_extract_beacon,
    "vault_neon_pillar": build_vault_neon_pillar,
    "vault_tactical_crates": build_vault_tactical_crates,
    "harbor_timber_pier": build_harbor_timber_pier,
    "harbor_tavern_house": build_harbor_tavern_house,
    "harbor_cannon_tower": build_harbor_cannon_tower,
    "harbor_sea_cliff": build_harbor_sea_cliff,
    "harbor_palm_cluster": build_harbor_palm_cluster,
    "harbor_galleon_bow": build_harbor_galleon_bow,
    "harbor_lantern_post": build_harbor_lantern_post,
    "harbor_barrel_stack": build_harbor_barrel_stack,
    "neon_shophouse_tower": build_neon_shophouse_tower,
    "neon_archway_gate": build_neon_archway_gate,
    "neon_holo_kiosk": build_neon_holo_kiosk,
    "neon_skywalk_bridge": build_neon_skywalk_bridge,
    "neon_streetlamp": build_neon_streetlamp,
    "neon_rooftop_vents": build_neon_rooftop_vents,
    "neon_cyber_planter": build_neon_cyber_planter,
    "neon_cliff_wall": build_neon_cliff_wall,
}


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--theme", default="sakura_sanctum")
    ap.add_argument("--assets", default="")
    ap.add_argument("--tex-size", type=int, default=512)
    args = ap.parse_args(argv)

    theme = (args.theme or "sakura_sanctum").strip().lower()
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
        verts, faces = export_bmesh_to_roblox_v2(bm, mesh_path)
        bm.free()
        img = make_zone_atlas(tex_size, zones)
        write_png_rgb(png_path, img)
        results.append({
            "name": name,
            "mesh": f"{name}.mesh",
            "texture": f"{name}.png",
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
