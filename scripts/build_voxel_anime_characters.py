#!/usr/bin/env python3
"""Open-Ro Sculpted Stylized Anime Character Forge (v3).

Builds 6-part articulated Blender 5.3 anime characters (Torso, Head, LeftArm,
RightArm, LeftLeg, RightLeg) from three dedicated sculpted beveled-blocky base
body meshes (`male`, `female` hourglass, `chibi`) layered with chunky sculpted
3D UGC-style anime hair, headwear, outfits, coats/haori/armor/capes, iconic
weapons, and each character's exact generated 512px RGBA Roblox anime face
(auto-cropped to its facial features and baked at full crispness into the
top-left 512x512 quadrant of Char_<Key>.png).

Usage:
  blender -b --python /home/cayleb/Work/projects/open-ro/scripts/build_voxel_anime_characters.py -- \\
    --faces-dir /home/cayleb/Work/projects/seal-an-anime/art/faces \\
    --nami-face /home/cayleb/Work/projects/seal-an-anime/art/nami/faces/happy.png \\
    --out-dir /home/cayleb/Work/scratch/voxel_chars_v3 \\
    --sheet /home/cayleb/Work/scratch/voxel_anime_cast_sheet.png
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector
import numpy as np


# ------------------------------------------------------------------
# Sculpted Loft & Procedural Solid Primitives (100% closed 2-manifold)
# ------------------------------------------------------------------
def _rounded_rect_ring(
    rx: float,
    ry: float,
    z: float,
    chamfer: float = 0.16,
    dy: float = 0.0,
) -> list[tuple[float, float, float]]:
    """8-point beveled rectangle ring CCW in XY at height Z (clean flat front panel + rounded sides)."""
    cx = min(rx * 0.44, chamfer)
    cy = min(ry * 0.44, chamfer)
    return [
        (rx - cx, -ry + dy, z),
        (rx, -ry + cy + dy, z),
        (rx, ry - cy + dy, z),
        (rx - cx, ry + dy, z),
        (-rx + cx, ry + dy, z),
        (-rx, ry - cy + dy, z),
        (-rx, -ry + cy + dy, z),
        (-rx + cx, -ry + dy, z),
    ]


def add_loft(
    bm: bmesh.types.BMesh,
    rings: list[tuple[float, float, float, float, float]],
    mat_idx: int | list[int],
    x_offset: float = 0.0,
    front_face_mat: int | None = None,
    front_z_range: tuple[float, float] | None = None,
) -> None:
    """Create a closed watertight loft with optional per-band material indices and clean front face tagging."""
    ring_verts: list[list[bmesh.types.BMVert]] = []
    for z, rx, ry, ch, dy in rings:
        pts = _rounded_rect_ring(rx, ry, z, ch, dy)
        ring_verts.append([bm.verts.new((px + x_offset, py, pz)) for (px, py, pz) in pts])

    n = len(ring_verts[0])
    m0 = mat_idx[0] if isinstance(mat_idx, list) else mat_idx
    m_top = mat_idx[-1] if isinstance(mat_idx, list) else mat_idx
    bm.faces.new(ring_verts[0][::-1]).material_index = m0
    bm.faces.new(ring_verts[-1]).material_index = m_top

    for r_i in range(len(ring_verts) - 1):
        a = ring_verts[r_i]
        b = ring_verts[r_i + 1]
        band_mat = mat_idx[r_i] if isinstance(mat_idx, list) else mat_idx
        z_a = rings[r_i][0]
        z_b = rings[r_i + 1][0]
        in_front_z = front_z_range is None or (z_a >= front_z_range[0] - 1e-4 and z_b <= front_z_range[1] + 1e-4)
        for j in range(n):
            jn = (j + 1) % n
            f = bm.faces.new([a[j], a[jn], b[jn], b[j]])
            # j == 7 connects (-rx+cx, -ry) -> (rx-cx, -ry), which is the exact flat -Y front panel!
            if front_face_mat is not None and j == 7 and in_front_z:
                f.material_index = front_face_mat
            else:
                f.material_index = band_mat


def add_solid_box(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    mat_idx: int,
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel: float = 0.03,
    segments: int = 2,
) -> None:
    """Build a crisp closed box in an isolated BMesh, transform cleanly, and merge into bm."""
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    sx, sy, sz = size
    for v in tmp.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel > 0.004:
        bmesh.ops.bevel(
            tmp,
            geom=list(tmp.edges),
            offset=bevel,
            segments=segments,
            affect="EDGES",
            clamp_overlap=True,
        )
    rot_m = Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    xform = Matrix.Translation(center) @ rot_m
    bmesh.ops.transform(tmp, matrix=xform, verts=list(tmp.verts))
    vmap = {v: bm.verts.new(v.co) for v in tmp.verts}
    for f in tmp.faces:
        nf = bm.faces.new([vmap[v] for v in f.verts])
        nf.material_index = mat_idx
    tmp.free()


def add_lock(
    bm: bmesh.types.BMesh,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    w0: float,
    d0: float,
    w1: float,
    d1: float,
    mat_idx: int,
) -> None:
    """Create a chunky stylized sculpted hair lock / horn / blade aligned from p0 -> p1."""
    vec = Vector(p1) - Vector(p0)
    if vec.length < 1e-4:
        return
    z_axis = vec.normalized()
    up_ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.92 else Vector((0, 1, 0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    def ring_pt(cx: float, cy: float, cz: float, hw: float, hd: float, c_fac: float = 0.25):
        base = Vector((cx, cy, cz))
        pts = [
            base + x_axis * (hw * (1 - c_fac)) - y_axis * hd,
            base + x_axis * hw - y_axis * (hd * (1 - c_fac)),
            base + x_axis * hw + y_axis * (hd * (1 - c_fac)),
            base + x_axis * (hw * (1 - c_fac)) + y_axis * hd,
            base - x_axis * (hw * (1 - c_fac)) + y_axis * hd,
            base - x_axis * hw + y_axis * (hd * (1 - c_fac)),
            base - x_axis * hw - y_axis * (hd * (1 - c_fac)),
            base - x_axis * (hw * (1 - c_fac)) - y_axis * hd,
        ]
        return [bm.verts.new(p) for p in pts]

    mid = (Vector(p0) + Vector(p1)) * 0.56
    # Keep minimum tip width >= 0.12 so Cycles UV margin never bleeds adjacent dark ink at tips!
    rw0, rd0 = max(0.06, w0 * 0.5), max(0.06, d0 * 0.5)
    rw1, rd1 = max(0.07, w1 * 0.5), max(0.06, d1 * 0.5)
    r0 = ring_pt(p0[0], p0[1], p0[2], rw0, rd0)
    r_m = ring_pt(mid.x, mid.y, mid.z, rw0 * 0.45 + rw1 * 0.55, rd0 * 0.45 + rd1 * 0.55)
    r1 = ring_pt(p1[0], p1[1], p1[2], rw1, rd1)
    bm.faces.new(r0[::-1]).material_index = mat_idx
    bm.faces.new(r1).material_index = mat_idx
    for a, b in ((r0, r_m), (r_m, r1)):
        for j in range(8):
            jn = (j + 1) % 8
            bm.faces.new([a[j], a[jn], b[jn], b[j]]).material_index = mat_idx


def add_uv_sphere(bm: bmesh.types.BMesh, center: tuple[float, float, float], r: float, mat_idx: int) -> None:
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=2, radius=r)
    bmesh.ops.transform(tmp, matrix=Matrix.Translation(center), verts=list(tmp.verts))
    vmap = {v: bm.verts.new(v.co) for v in tmp.verts}
    for f in tmp.faces:
        nf = bm.faces.new([vmap[v] for v in f.verts])
        nf.material_index = mat_idx
    tmp.free()


def add_cylinder_part(
    bm: bmesh.types.BMesh,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    mat_idx: int,
    segs: int = 16,
) -> None:
    vec = Vector(p1) - Vector(p0)
    if vec.length < 1e-4:
        return
    z_axis = vec.normalized()
    up_ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.92 else Vector((0, 1, 0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    rings = []
    for base, rad in ((Vector(p0), r0), (Vector(p1), r1)):
        ring = []
        for i in range(segs):
            ang = (i / segs) * math.pi * 2.0
            pt = base + (x_axis * math.cos(ang) + y_axis * math.sin(ang)) * rad
            ring.append(bm.verts.new(pt))
        rings.append(ring)
    bm.faces.new(rings[0][::-1]).material_index = mat_idx
    bm.faces.new(rings[1]).material_index = mat_idx
    for j in range(segs):
        jn = (j + 1) % segs
        bm.faces.new([rings[0][j], rings[0][jn], rings[1][jn], rings[1][j]]).material_index = mat_idx


# ------------------------------------------------------------------
# Three Dedicated Sculpted Stylized Base Body Specs (male / female / chibi)
# ------------------------------------------------------------------
def get_body_archetype(arch: str) -> dict[str, Any]:
    if arch == "female":
        return {
            "leg_top_z": 2.06,
            "torso_top_z": 3.92,
            "shoulder_z": 3.66,
            "shoulder_x": 0.94,
            "arm_cx": 1.16,
            "arm_bot_z": 2.02,
            "arm_top_z": 3.84,
            "arm_w": 0.56,
            "leg_cx": 0.41,
            "leg_w": 0.62,
            "head_cz": 4.78,
            "head_w": 1.24,
            "head_d": 1.14,
            "head_h": 1.24,
            "neck_r": 0.19,
            "torso_rings": [
                # (z, rx, ry, chamfer, dy_offset) — sculpted feminine hourglass silhouette
                (2.04, 0.78, 0.44, 0.18, 0.00),
                (2.38, 0.70, 0.40, 0.17, 0.00),
                (2.85, 0.56, 0.34, 0.15, 0.01),
                (3.38, 0.72, 0.43, 0.17, -0.02),
                (3.78, 0.76, 0.40, 0.18, 0.00),
                (3.92, 0.66, 0.35, 0.18, 0.00),
            ],
        }
    if arch == "chibi":
        return {
            "leg_top_z": 1.12,
            "torso_top_z": 2.45,
            "shoulder_z": 2.25,
            "shoulder_x": 0.84,
            "arm_cx": 1.02,
            "arm_bot_z": 1.18,
            "arm_top_z": 2.38,
            "arm_w": 0.50,
            "leg_cx": 0.38,
            "leg_w": 0.56,
            "head_cz": 3.36,
            "head_w": 1.44,
            "head_d": 1.32,
            "head_h": 1.38,
            "neck_r": 0.22,
            "torso_rings": [
                (1.10, 0.68, 0.48, 0.20, 0.0),
                (1.60, 0.74, 0.52, 0.22, -0.02),
                (2.25, 0.66, 0.46, 0.20, 0.0),
                (2.45, 0.56, 0.40, 0.18, 0.0),
            ],
        }
    return {
        "leg_top_z": 2.08,
        "torso_top_z": 4.08,
        "shoulder_z": 3.80,
        "shoulder_x": 1.16,
        "arm_cx": 1.42,
        "arm_bot_z": 2.04,
        "arm_top_z": 4.00,
        "arm_w": 0.72,
        "leg_cx": 0.48,
        "leg_w": 0.78,
        "head_cz": 4.98,
        "head_w": 1.34,
        "head_d": 1.22,
        "head_h": 1.32,
        "neck_r": 0.23,
        "torso_rings": [
            (2.06, 0.82, 0.44, 0.16, 0.0),
            (2.65, 0.78, 0.42, 0.16, 0.0),
            (3.45, 0.96, 0.50, 0.18, -0.02),
            (3.92, 0.98, 0.48, 0.18, 0.0),
            (4.08, 0.86, 0.42, 0.18, 0.0),
        ],
    }


def _build_sculpted_parts(spec: dict[str, Any]) -> tuple[dict[str, bmesh.types.BMesh], dict[str, str], dict[str, Any]]:
    """Build 6 sculpted closed-manifold BMesh parts on top of male/female/chibi base bodies."""
    arch = get_body_archetype(spec.get("body", "male"))
    pal = {
        "skin": spec["skin"],
        "face": spec["skin"],
        "hair": spec["hair"],
        "hair_hi": spec.get("hair_hi", spec["hair"]),
        "hair_dk": spec.get("hair_dk", spec["hair"]),
        "shirt": spec["shirt"],
        "shirt2": spec.get("shirt2", spec["shirt"]),
        "pants": spec["pants"],
        "boots": spec.get("boots", "262a38"),
        "acc": spec["acc"],
        "acc2": spec.get("acc2", spec["acc"]),
        "metal": spec.get("metal", "d8e2f0"),
        "wep": spec.get("wep", spec["acc"]),
        "wep_hi": spec.get("wep_hi", "f8fbff"),
        "hand_col": spec.get("hand_col", spec["skin"]),
        "belt": spec.get("belt", spec["acc"]),
        "collar": spec.get("collar", spec["acc"]),
        "cape": spec.get("cape", spec["acc"]),
        "chest_mark": spec.get("chest_mark", spec["skin"]),
        "leg_trim": spec.get("leg_trim", spec["pants"]),
        "leg_stripe": spec.get("leg_stripe", spec["acc"]),
        "left_sleeve": spec.get("left_sleeve", spec["shirt"]),
        "right_sleeve": spec.get("right_sleeve", spec["shirt"]),
        "pauldron": spec.get("pauldron", spec["acc"]),
        "cuff": spec.get("cuff", spec["acc"]),
        "headband": spec.get("headband", spec["acc"]),
        "ink": "12141e",
        "eye_w": "f8faff",
    }
    m = {k: i for i, k in enumerate(pal)}

    ltz = arch["leg_top_z"]
    ttz = arch["torso_top_z"]
    arm_cx = arch["arm_cx"]
    arm_bz = arch["arm_bot_z"]
    arm_tz = arch["arm_top_z"]
    arm_w = arch["arm_w"]
    leg_cx = arch["leg_cx"]
    leg_w = arch["leg_w"]
    hcz = arch["head_cz"]
    hw = arch["head_w"]
    hd = arch["head_d"]
    hh = arch["head_h"]

    parts: dict[str, bmesh.types.BMesh] = {}

    # ------------------------------------------------------------------
    # 1 & 2. Legs + Grounded Sculpted Boots (sole flush at Z = 0.0!)
    # ------------------------------------------------------------------
    for side_name, sx in (("LeftLeg", -leg_cx), ("RightLeg", leg_cx)):
        bm = bmesh.new()
        sole_h = 0.14
        boot_h = ltz * (0.30 if spec.get("boots_tall") else 0.22)
        hw_l = leg_w * 0.5
        add_loft(
            bm,
            [
                (boot_h, hw_l * 0.90, hw_l * 0.88, 0.12, 0.0),
                (ltz * 0.62, hw_l * 0.94, hw_l * 0.92, 0.13, 0.0),
                (ltz, hw_l * 1.00, hw_l * 0.98, 0.13, 0.0),
            ],
            m["pants"],
            x_offset=sx,
        )
        add_loft(
            bm,
            [
                (sole_h, hw_l * 0.96, hw_l * 1.08, 0.12, -0.05),
                (boot_h, hw_l * 0.94, hw_l * 0.94, 0.12, -0.01),
            ],
            m["boots"],
            x_offset=sx,
        )
        add_loft(
            bm,
            [
                (0.0, hw_l * 0.98, hw_l * 1.12, 0.11, -0.06),
                (sole_h, hw_l * 0.96, hw_l * 1.10, 0.11, -0.05),
            ],
            m["ink"],
            x_offset=sx,
        )
        add_solid_box(bm, (sx, -hw_l * 0.98, boot_h * 0.62), (hw_l * 0.86, 0.12, boot_h * 0.36), m["acc2"], bevel=0.02)
        if spec.get("leg_trim"):
            add_loft(
                bm,
                [
                    (boot_h - 0.02, hw_l * 1.02, hw_l * 1.02, 0.13, 0.0),
                    (boot_h + 0.14, hw_l * 1.02, hw_l * 1.02, 0.13, 0.0),
                ],
                m["leg_trim"],
                x_offset=sx,
            )
        if spec.get("leg_stripe"):
            ox = sx - hw_l * 0.98 if side_name == "LeftLeg" else sx + hw_l * 0.98
            add_solid_box(bm, (ox, 0.0, (boot_h + ltz) * 0.5), (0.06, 0.16, ltz - boot_h - 0.10), m["leg_stripe"], bevel=0.01)
        parts[side_name] = bm

    # ------------------------------------------------------------------
    # 3. Torso + Seamless Contiguous Multi-Band Outfits & Iconic Back Gear
    # ------------------------------------------------------------------
    tbm = bmesh.new()
    rings = arch["torso_rings"]
    mid_ring = rings[len(rings) // 2]
    t_rx_waist = rings[1][1]
    t_rx_chest = mid_ring[1]
    t_ry = mid_ring[2]
    outfit = spec.get("outfit", "tunic")

    if outfit == "striped":
        # Seamless contiguous loft bands for TidelineThief sailor stripes (ZERO Z-fighting!)
        z0, z1 = rings[0][0], ttz
        h_band = (z1 - z0) / 8.0
        striped_rings = []
        band_mats = []
        for i in range(9):
            zi = z0 + i * h_band
            t_norm = i / 8.0
            rx_i = 0.78 * (1 - t_norm) + 0.56 * math.sin(t_norm * math.pi) * (-0.32) + 0.72 * t_norm
            # Interpolate smoothly along female hourglass curve
            if t_norm < 0.45:
                k = t_norm / 0.45
                rx_i = 0.78 * (1 - k) + 0.56 * k
                ry_i = 0.44 * (1 - k) + 0.34 * k
            else:
                k = (t_norm - 0.45) / 0.55
                rx_i = 0.56 * (1 - k) + 0.75 * k
                ry_i = 0.34 * (1 - k) + 0.41 * k
            striped_rings.append((zi, rx_i, ry_i, 0.16, 0.0))
            if i < 8:
                band_mats.append(m["pants"] if i == 0 else (m["shirt2"] if i % 2 == 1 else m["shirt"]))
        add_loft(tbm, striped_rings, band_mats)
        add_solid_box(tbm, (0, -(t_ry * 0.96), ttz - 0.18), (0.58, 0.18, 0.24), m["acc"], bevel=0.04)
    else:
        add_loft(tbm, rings, m["shirt"])

    # Clean sculpted neck connecting smoothly into Head!
    add_cylinder_part(tbm, (0, 0, ttz - 0.08), (0, 0, hcz - hh * 0.38), arch["neck_r"], arch["neck_r"] * 0.94, m["skin"])

    # Waist belt protruding cleanly beyond loft surface
    belt_z = rings[0][0] + (ttz - rings[0][0]) * 0.14
    add_loft(
        tbm,
        [
            (belt_z - 0.11, t_rx_waist * 1.07, t_ry * 1.08, 0.15, 0.0),
            (belt_z + 0.11, t_rx_waist * 1.07, t_ry * 1.08, 0.15, 0.0),
        ],
        m["belt"],
    )
    add_solid_box(tbm, (0, -(t_ry * 1.10), belt_z), (0.34, 0.12, 0.22), m["acc2"], bevel=0.02)

    if outfit == "open_vest":
        chest_h = ttz - belt_z - 0.16
        chest_cz = (belt_z + ttz) * 0.5 + 0.05
        add_solid_box(tbm, (0, -(t_ry * 0.56), chest_cz), (t_rx_chest * 0.84, t_ry * 1.04, chest_h), m["skin"], bevel=0.03)
        if spec.get("chest_mark"):
            add_lock(tbm, (-0.26, -(t_ry * 1.10), chest_cz - 0.24), (0.26, -(t_ry * 1.10), chest_cz + 0.24), 0.10, 0.06, 0.10, 0.06, m["chest_mark"])
            add_lock(tbm, (0.26, -(t_ry * 1.10), chest_cz - 0.24), (-0.26, -(t_ry * 1.10), chest_cz + 0.24), 0.10, 0.06, 0.10, 0.06, m["chest_mark"])
        for side_s in (-1.0, 1.0):
            add_solid_box(tbm, (side_s * t_rx_chest * 0.64, -(t_ry * 0.96), chest_cz), (t_rx_chest * 0.44, 0.24, chest_h), m["shirt"], bevel=0.03)
            add_solid_box(tbm, (side_s * t_rx_chest * 0.44, -(t_ry * 1.06), chest_cz), (0.16, 0.16, chest_h), m["acc"], bevel=0.02)
            for bz in (chest_cz - 0.40, chest_cz, chest_cz + 0.40):
                add_uv_sphere(tbm, (side_s * t_rx_chest * 0.44, -(t_ry * 1.15), bz), 0.075, m["acc2"])
        for side_s in (-1.0, 1.0):
            add_solid_box(tbm, (side_s * t_rx_waist * 0.58, 0, rings[0][0] - 0.10), (t_rx_waist * 0.78, t_ry * 2.16, 0.32), m["shirt"], bevel=0.04)
    elif outfit == "haramaki":
        add_loft(tbm, [(rings[0][0], t_rx_waist * 1.08, t_ry * 1.10, 0.15, 0.0), (rings[0][0] + 0.66, t_rx_waist * 1.06, t_ry * 1.08, 0.15, 0.0)], m["shirt2"])
        add_solid_box(tbm, (0, -(t_ry * 0.62), ttz - 0.32), (t_rx_chest * 0.66, t_ry * 0.92, 0.64), m["skin"], bevel=0.03)
        for side_s in (-1.0, 1.0):
            add_solid_box(tbm, (side_s * 0.38, -(t_ry * 1.06), ttz - 0.55), (0.20, 0.14, 0.95), m["acc"], bevel=0.02)
    elif outfit == "suit_tie":
        add_solid_box(tbm, (0, -(t_ry * 0.96), ttz - 0.55), (0.48, 0.14, 1.05), m["shirt2"], bevel=0.02)
        add_solid_box(tbm, (0, -(t_ry * 1.06), ttz - 0.62), (0.16, 0.12, 0.92), m["acc"], bevel=0.02)
        add_solid_box(tbm, (0, 0.14, ttz + 0.12), (t_rx_chest * 0.92, t_ry * 1.25, 0.38), m["shirt"], bevel=0.04)
        add_loft(tbm, [(rings[0][0] - 0.24, t_rx_waist * 1.06, t_ry * 1.08, 0.15, 0.0), (rings[0][0] + 0.10, t_rx_waist * 1.04, t_ry * 1.06, 0.15, 0.0)], m["shirt"])
    elif outfit == "armor":
        add_loft(tbm, [(belt_z + 0.12, t_rx_waist * 1.08, t_ry * 1.12, 0.15, 0.0), (ttz - 0.06, t_rx_chest * 1.06, t_ry * 1.10, 0.16, 0.0)], m["shirt2"])
        add_solid_box(tbm, (0, -(t_ry * 1.10), (belt_z + ttz) * 0.52), (t_rx_chest * 1.25, 0.20, 0.92), m["acc"], bevel=0.03)
        for rx_s in (-0.36, 0.0, 0.36):
            add_solid_box(tbm, (rx_s, -(t_ry * 1.18), (belt_z + ttz) * 0.52), (0.14, 0.10, 1.00), m["acc2"], bevel=0.02)
        for side_s in (-1.0, 1.0):
            add_solid_box(tbm, (side_s * (t_rx_chest * 1.02), 0.0, ttz - 0.12), (0.76, t_ry * 2.20, 0.24), m["pauldron"], rot_deg=(0, side_s * -16.0, 0), bevel=0.04)
            add_solid_box(tbm, (side_s * 0.58, 0.0, rings[0][0] - 0.12), (0.68, t_ry * 2.08, 0.38), m["shirt2"], rot_deg=(0, side_s * 8.0, 0), bevel=0.04)
    elif outfit == "haori":
        add_loft(tbm, [(belt_z - 0.14, t_rx_waist * 1.10, t_ry * 1.12, 0.15, 0.0), (belt_z + 0.22, t_rx_waist * 1.10, t_ry * 1.12, 0.15, 0.0)], m["acc"])
        add_solid_box(tbm, (0, -(t_ry * 0.94), ttz - 0.58), (0.48, 0.18, 1.06), m["shirt2"], bevel=0.02)
        for side_s in (-1.0, 1.0):
            add_solid_box(tbm, (side_s * t_rx_chest * 0.62, -(t_ry * 0.98), (belt_z + ttz) * 0.5), (t_rx_chest * 0.56, 0.18, 1.25), m["shirt"], bevel=0.03)
            add_solid_box(tbm, (side_s * t_rx_waist * 0.60, 0, rings[0][0] - 0.10), (t_rx_waist * 0.84, t_ry * 2.16, 0.38), m["shirt"], bevel=0.04)
        if spec.get("checker"):
            for r_z in (2.52, 2.98, 3.44):
                for c_x in (-0.64, -0.34, 0.34, 0.64):
                    if ((int(r_z * 3) + int(c_x * 4)) % 2) == 0:
                        add_solid_box(tbm, (c_x, -(t_ry * 1.08), r_z), (0.24, 0.10, 0.32), m["acc2"], bevel=0.01)
                        add_solid_box(tbm, (c_x, (t_ry * 1.08), r_z), (0.24, 0.10, 0.32), m["acc2"], bevel=0.01)
        if spec.get("sash"):
            add_cylinder_part(tbm, (-0.70, -(t_ry * 1.10), ttz - 0.10), (0.72, -(t_ry * 1.10), belt_z), 0.11, 0.11, m["acc2"])
    elif outfit == "gi":
        add_solid_box(tbm, (0, -(t_ry * 0.96), ttz - 0.36), (0.58, 0.18, 0.68), m["shirt2"], bevel=0.02)
        add_uv_sphere(tbm, (0.45, -(t_ry * 1.04), ttz - 0.42), 0.16, m["acc"])
        add_lock(tbm, (-0.10, -(t_ry * 1.10), belt_z - 0.05), (-0.36, -(t_ry * 1.26), rings[0][0] - 0.42), 0.16, 0.10, 0.12, 0.08, m["belt"])
        add_lock(tbm, (0.14, -(t_ry * 1.10), belt_z - 0.05), (0.42, -(t_ry * 1.26), rings[0][0] - 0.36), 0.16, 0.10, 0.12, 0.08, m["belt"])
    else:
        add_solid_box(tbm, (0, -(t_ry * 0.96), (belt_z + ttz) * 0.5), (t_rx_chest * 0.56, 0.18, 1.30), m["shirt2"], bevel=0.03)
        add_solid_box(tbm, (0, 0.12, ttz + 0.10), (t_rx_chest * 0.96, t_ry * 1.28, 0.34), m["collar"], bevel=0.04)
        add_loft(tbm, [(rings[0][0] - 0.24, t_rx_waist * 1.06, t_ry * 1.08, 0.15, 0.0), (rings[0][0] + 0.10, t_rx_waist * 1.04, t_ry * 1.06, 0.15, 0.0)], m["shirt"])

    # Prominent Back Gear built cleanly onto Torso
    bz = t_ry + 0.16
    back_kind = spec.get("back", "none")
    if back_kind == "cape":
        add_solid_box(tbm, (0, bz + 0.18, (rings[0][0] + ttz) * 0.44), (t_rx_chest * 2.05, 0.12, 2.75), m["cape"], rot_deg=(7.0, 0, 0), bevel=0.03)
        add_solid_box(tbm, (0, t_ry + 0.08, ttz - 0.04), (t_rx_chest * 1.65, 0.16, 0.16), m["acc2"], bevel=0.03)
        for side_s in (-0.56, 0.56):
            add_uv_sphere(tbm, (side_s, -(t_ry * 1.04), ttz - 0.18), 0.12, m["acc2"])
    elif back_kind == "coat_tails":
        for side_s in (-0.54, 0.54):
            add_solid_box(tbm, (side_s, bz + 0.12, rings[0][0] - 0.15), (t_rx_waist * 0.92, 0.14, 1.55), m["cape"], rot_deg=(6.0, side_s * -4.0, 0), bevel=0.03)
    elif back_kind == "quiver":
        add_cylinder_part(tbm, (-0.34, bz + 0.08, belt_z + 0.10), (0.36, bz + 0.12, ttz + 0.25), 0.20, 0.22, m["boots"])
        for ox in (-0.08, 0.10):
            add_cylinder_part(tbm, (0.36 + ox, bz + 0.12, ttz + 0.20), (0.50 + ox, bz + 0.15, ttz + 0.64), 0.045, 0.045, m["acc"])
            add_uv_sphere(tbm, (0.50 + ox, bz + 0.15, ttz + 0.64), 0.09, m["acc2"])
    elif back_kind == "scabbards":
        for z0_o, z1_o in ((-0.35, 0.35), (-0.05, 0.55), (0.25, 0.75)):
            add_cylinder_part(tbm, (-1.22, bz + 0.12, belt_z + 0.35 + z0_o), (1.28, bz + 0.12, ttz - 0.15 + z1_o), 0.075, 0.075, m["ink"])
            add_cylinder_part(tbm, (1.28, bz + 0.12, ttz - 0.15 + z1_o), (1.52, bz + 0.12, ttz + 0.05 + z1_o), 0.09, 0.06, m["acc2"])
    elif back_kind == "staff_back":
        add_cylinder_part(tbm, (-1.15, bz + 0.12, belt_z - 0.30), (1.22, bz + 0.12, ttz + 0.72), 0.085, 0.085, m["wep"])
        add_uv_sphere(tbm, (-1.15, bz + 0.12, belt_z - 0.30), 0.18, m["acc2"])
        add_uv_sphere(tbm, (1.22, bz + 0.12, ttz + 0.72), 0.20, m["wep_hi"])
    elif back_kind == "ribbon":
        add_uv_sphere(tbm, (0, bz + 0.10, belt_z + 0.28), 0.22, m["acc2"])
        add_lock(tbm, (-0.12, bz + 0.12, belt_z + 0.28), (-0.75, bz + 0.35, belt_z - 0.65), 0.24, 0.14, 0.34, 0.12, m["acc2"])
        add_lock(tbm, (0.12, bz + 0.12, belt_z + 0.28), (0.75, bz + 0.35, belt_z - 0.65), 0.24, 0.14, 0.34, 0.12, m["acc2"])

    parts["Torso"] = tbm

    # ------------------------------------------------------------------
    # 4 & 5. Separated Sculpted Arms (Contiguous Sleeve+Hand Loft!) & Weapons
    # ------------------------------------------------------------------
    for is_left in (True, False):
        side_name = "LeftArm" if is_left else "RightArm"
        abm = bmesh.new()
        sx = -arm_cx if is_left else arm_cx
        arm_h = arm_tz - arm_bz
        sleeve_col = "left_sleeve" if is_left else "right_sleeve"
        hand_col = "hand_col"
        if is_left and spec.get("left_arm_metal"):
            sleeve_col = "metal"
            hand_col = "metal"
        sl_z = arm_bz + arm_h * spec.get("sleeve_frac", 0.56)
        hw_a = arm_w * 0.5

        add_loft(
            abm,
            [
                (arm_bz, hw_a * 0.84, hw_a * 0.84, 0.11, 0.0),
                (sl_z, hw_a * 0.92, hw_a * 0.92, 0.11, 0.0),
                (arm_tz - 0.16, hw_a * 1.00, hw_a * 1.00, 0.13, 0.0),
                (arm_tz, hw_a * 0.88, hw_a * 0.88, 0.13, 0.0),
            ],
            [m[hand_col], m[sleeve_col], m[sleeve_col]],
            x_offset=sx,
        )
        if spec.get("cuff"):
            add_loft(abm, [(sl_z - 0.06, hw_a * 1.04, hw_a * 1.04, 0.12, 0.0), (sl_z + 0.12, hw_a * 1.04, hw_a * 1.04, 0.12, 0.0)], m["cuff"], x_offset=sx)
        if is_left and spec.get("left_arm_metal"):
            add_loft(abm, [(arm_tz - 0.52, hw_a * 1.05, hw_a * 1.05, 0.12, 0.0), (arm_tz - 0.18, hw_a * 1.05, hw_a * 1.05, 0.12, 0.0)], m["acc2"], x_offset=sx)

        wep_kind = spec.get("weapon", "none")
        hand_y = -0.22
        hand_z = arm_bz + 0.16
        if (not is_left) and wep_kind != "none":
            if wep_kind == "katana":
                add_cylinder_part(abm, (sx, 0.12, hand_z), (sx, -0.45, hand_z + 0.08), 0.065, 0.065, m["ink"])
                add_solid_box(abm, (sx, -0.48, hand_z + 0.09), (0.26, 0.08, 0.26), m["acc2"], rot_deg=(-8, 0, 0), bevel=0.02)
                add_lock(abm, (sx, -0.52, hand_z + 0.10), (sx + 0.14, -2.55, hand_z + 1.05), 0.14, 0.18, 0.12, 0.12, m["wep"])
            elif wep_kind == "cleaver":
                add_cylinder_part(abm, (sx, 0.08, hand_z), (sx, -0.52, hand_z + 0.08), 0.08, 0.08, m["eye_w"])
                add_lock(abm, (sx, -0.52, hand_z + 0.10), (sx + 0.25, -2.75, hand_z + 1.45), 0.14, 0.48, 0.12, 0.18, m["wep"])
            elif wep_kind == "bow":
                add_cylinder_part(abm, (sx, -0.52, hand_z - 0.72), (sx, -0.78, hand_z), 0.07, 0.08, m["wep"])
                add_cylinder_part(abm, (sx, -0.78, hand_z), (sx, -0.52, hand_z + 0.72), 0.08, 0.07, m["wep"])
                add_uv_sphere(abm, (sx, -0.52, hand_z - 0.72), 0.11, m["acc2"])
                add_uv_sphere(abm, (sx, -0.52, hand_z + 0.72), 0.11, m["acc2"])
            elif wep_kind == "dagger":
                add_cylinder_part(abm, (sx, 0.08, hand_z), (sx, -0.44, hand_z + 0.06), 0.06, 0.06, m["ink"])
                add_lock(abm, (sx, -0.44, hand_z + 0.06), (sx, -1.75, hand_z + 0.42), 0.14, 0.16, 0.12, 0.12, m["wep"])
            elif wep_kind == "twin_dagger":
                add_cylinder_part(abm, (sx, 0.08, hand_z), (sx, -0.44, hand_z + 0.06), 0.06, 0.06, m["ink"])
                add_solid_box(abm, (sx, -0.46, hand_z + 0.07), (0.24, 0.08, 0.22), m["acc2"], bevel=0.02)
                add_lock(abm, (sx, -0.48, hand_z + 0.07), (sx + 0.18, -2.10, hand_z + 0.56), 0.14, 0.18, 0.12, 0.12, m["wep"])
            elif wep_kind == "energy":
                add_uv_sphere(abm, (sx, hand_y - 0.25, hand_z), 0.34, m["wep"])
                add_uv_sphere(abm, (sx, hand_y - 0.25, hand_z), 0.20, m["wep_hi"])
        elif is_left and wep_kind == "twin_dagger":
            add_cylinder_part(abm, (sx, 0.08, hand_z), (sx, -0.44, hand_z + 0.06), 0.06, 0.06, m["ink"])
            add_solid_box(abm, (sx, -0.46, hand_z + 0.07), (0.24, 0.08, 0.22), m["acc2"], bevel=0.02)
            add_lock(abm, (sx, -0.48, hand_z + 0.07), (sx - 0.18, -2.10, hand_z + 0.56), 0.14, 0.18, 0.12, 0.12, m["wep"])

        parts[side_name] = abm

    # ------------------------------------------------------------------
    # 6. Smooth Rounded Classic Head + Full-Scale 512px Roblox Face + Chunky Anime Hair
    # ------------------------------------------------------------------
    hbm = bmesh.new()
    hrx = hw * 0.5
    hry = hd * 0.5
    hz0 = hcz - hh * 0.5
    hz1 = hcz + hh * 0.5
    # Build smooth 4-ring beveled-blocky classic head loft with ZERO choppy bottom step!
    # The middle ring band [hz0 + 0.16 .. hz1 - 0.14] owns the clean flat -Y face panel.
    chamf = min(hrx, hry) * 0.42
    fz0 = hz0 + 0.14
    fz1 = hz1 - 0.14
    add_loft(
        hbm,
        [
            (hz0, hrx * 0.78, hry * 0.78, chamf * 0.9, 0.0),
            (fz0, hrx, hry, chamf, 0.0),
            (fz1, hrx, hry, chamf, 0.0),
            (hz1, hrx * 0.84, hry * 0.84, chamf * 0.9, 0.0),
        ],
        m["skin"],
        front_face_mat=m["face"],
        front_z_range=(fz0, fz1),
    )

    # Exact flat front panel bounds (matches the flat -Y face quad from -(hrx - cx)..(hrx - cx))
    face_flat_rx = hrx - chamf
    face_uv_bounds = (-face_flat_rx, face_flat_rx, fz0, fz1)

    for side_s in (-1.0, 1.0):
        add_solid_box(hbm, (side_s * (hrx + 0.04), 0.05, hcz - 0.04), (0.14, 0.18, 0.28), m["skin"], bevel=0.04)

    hstyle = spec.get("hair_style", "spiky")

    def add_hair_helmet(back_drop: float = 0.0, include_bangs: bool = True, z_brow: float = 0.36) -> None:
        # Seamless chunky rounded hair skull cap + side frames + clean bangs above brows
        add_solid_box(hbm, (0.0, 0.05, hz1 - 0.06), (hw * 1.12, hd * 1.12, hh * 0.38), m["hair"], bevel=0.14, segments=2)
        add_solid_box(hbm, (0.0, hry * 0.76, hcz + 0.02 - back_drop * 0.5), (hw * 1.10, hd * 0.48, hh * 0.90 + back_drop), m["hair"], bevel=0.10, segments=2)
        for side_s in (-1.0, 1.0):
            add_solid_box(hbm, (side_s * (hrx * 1.00), 0.14, hcz + 0.10), (0.24, hd * 0.80, hh * 0.78), m["hair"], bevel=0.06)
            add_lock(hbm, (side_s * (hrx * 0.94), -(hry * 0.70), hz1 - 0.14), (side_s * (hrx * 1.06), -(hry * 0.82), hcz - 0.14), 0.28, 0.22, 0.14, 0.12, m["hair"])
        if include_bangs:
            brow_y = -(hry * 0.98)
            brow_z = hcz + hh * z_brow
            for bx, off_y, dz_l in ((-0.40, 0.04, -0.05), (-0.15, 0.07, 0.0), (0.15, 0.07, -0.02), (0.40, 0.04, -0.05)):
                add_lock(hbm, (bx, brow_y, hz1 - 0.04), (bx * 1.05, brow_y - off_y, brow_z + dz_l), 0.32, 0.22, 0.14, 0.12, m["hair"])

    if hstyle == "bald":
        pass
    elif hstyle == "long_wave":
        add_hair_helmet(back_drop=0.95, include_bangs=True, z_brow=0.38)
        add_lock(hbm, (0.0, hry * 0.96, hcz + 0.10), (0.0, hry * 1.28, hz0 - 0.98), 0.88, 0.36, 0.48, 0.20, m["hair_dk"])
        for side_s in (-1.0, 1.0):
            add_lock(hbm, (side_s * hrx * 0.94, -(hry * 0.65), hcz + 0.10), (side_s * hrx * 1.08, -(hry * 0.72), hz0 - 0.68), 0.32, 0.24, 0.16, 0.14, m["hair_hi"])
    elif hstyle == "ponytail":
        add_hair_helmet(back_drop=0.20, include_bangs=True, z_brow=0.38)
        add_uv_sphere(hbm, (0.0, hry * 1.08, hz1 - 0.16), 0.20, m["acc2"])
        add_lock(hbm, (0.0, hry * 1.12, hz1 - 0.16), (0.0, hry * 1.56, hz0 - 0.85), 0.42, 0.32, 0.18, 0.16, m["hair_hi"])
    elif hstyle == "bowl_shine":
        add_hair_helmet(back_drop=0.06, include_bangs=True, z_brow=0.36)
        add_solid_box(hbm, (0.0, 0.0, hz1 + 0.02), (hw * 1.14, hd * 1.14, 0.26), m["hair"], bevel=0.10)
        add_solid_box(hbm, (0.0, -(hry * 0.98), hz1 - 0.04), (hw * 0.80, 0.16, 0.10), m["hair_hi"], bevel=0.03)
    elif hstyle == "swirl_blond":
        add_hair_helmet(back_drop=0.06, include_bangs=False)
        add_lock(hbm, (-0.34, -(hry * 0.98), hz1 - 0.02), (-0.40, -(hry * 1.10), hcz - 0.06), 0.56, 0.22, 0.22, 0.14, m["hair"])
        add_lock(hbm, (0.12, -(hry * 0.98), hz1 - 0.02), (0.48, -(hry * 1.06), hcz + 0.36), 0.42, 0.20, 0.16, 0.12, m["hair_hi"])
    elif hstyle == "straw_hat":
        add_hair_helmet(back_drop=0.05, include_bangs=True, z_brow=0.35)
        add_cylinder_part(hbm, (0.0, 0.10, hz1 - 0.06), (0.0, 0.12, hz1 + 0.05), 1.16, 1.12, m["acc2"], segs=24)
        add_cylinder_part(hbm, (0.0, 0.10, hz1 + 0.04), (0.0, 0.12, hz1 + 0.22), 0.72, 0.68, m["acc"], segs=24)
        add_cylinder_part(hbm, (0.0, 0.10, hz1 + 0.20), (0.0, 0.12, hz1 + 0.56), 0.68, 0.48, m["acc2"], segs=24)
    elif hstyle == "doctor_hat":
        add_hair_helmet(back_drop=0.05, include_bangs=False)
        add_cylinder_part(hbm, (0.0, 0.0, hz1 - 0.14), (0.0, 0.0, hz1 + 0.04), 0.92, 0.90, m["shirt2"], segs=20)
        add_cylinder_part(hbm, (0.0, 0.0, hz1 + 0.02), (0.0, 0.0, hz1 + 0.68), 0.78, 0.60, m["acc2"], segs=20)
        # Centered raised crisp White X on Chopper's pink hat front!
        add_solid_box(hbm, (0.0, -0.74, hz1 + 0.34), (0.38, 0.14, 0.10), m["eye_w"], rot_deg=(0, 42, 0), bevel=0.02)
        add_solid_box(hbm, (0.0, -0.74, hz1 + 0.34), (0.38, 0.14, 0.10), m["eye_w"], rot_deg=(0, -42, 0), bevel=0.02)
        for side_s in (-1.0, 1.0):
            add_lock(hbm, (side_s * 0.64, 0.0, hz1 + 0.02), (side_s * 1.18, 0.0, hz1 + 0.92), 0.20, 0.20, 0.14, 0.14, m["acc"])
            add_lock(hbm, (side_s * 0.92, 0.0, hz1 + 0.50), (side_s * 1.24, 0.0, hz1 + 0.66), 0.14, 0.14, 0.12, 0.12, m["acc"])
    elif hstyle == "spotted_cap":
        add_hair_helmet(back_drop=0.05, include_bangs=True, z_brow=0.35)
        add_cylinder_part(hbm, (0.0, 0.0, hz1 - 0.12), (0.0, 0.0, hz1 + 0.54), 0.78, 0.72, m["acc2"], segs=20)
        add_cylinder_part(hbm, (0.0, -0.14, hz1 - 0.12), (0.0, -0.14, hz1 + 0.08), 0.84, 0.82, m["acc2"], segs=20)
        for sx_d, sy_d, sz_d in ((-0.52, -0.50, 0.24), (0.48, -0.52, 0.28), (0.0, 0.66, 0.22), (-0.64, 0.20, 0.18), (0.64, 0.22, 0.20)):
            add_uv_sphere(hbm, (sx_d, sy_d, hz1 + sz_d), 0.16, m["ink"])
    elif hstyle == "bandana":
        add_hair_helmet(back_drop=0.05, include_bangs=True, z_brow=0.36)
        add_cylinder_part(hbm, (0.0, 0.0, hz1 - 0.26), (0.0, 0.0, hz1 + 0.10), 0.74, 0.72, m["ink"], segs=18)
        add_lock(hbm, (-0.10, hry * 1.06, hz1 - 0.08), (-0.52, hry * 1.38, hcz - 0.06), 0.18, 0.10, 0.12, 0.10, m["ink"])
        add_lock(hbm, (0.10, hry * 1.06, hz1 - 0.08), (0.52, hry * 1.38, hcz - 0.02), 0.18, 0.10, 0.12, 0.10, m["ink"])
        for sx_p in (-0.36, 0.0, 0.36):
            add_lock(hbm, (sx_p, 0.0, hz1 + 0.05), (sx_p * 1.3, 0.16, hz1 + 0.56), 0.38, 0.30, 0.16, 0.14, m["hair_hi"])
    elif hstyle in ("flame_tall", "tall_spikes"):
        # Chunky swept-back UGC-style anime spikes (NO thin forks or black UV bleed!)
        add_hair_helmet(back_drop=0.08, include_bangs=True, z_brow=0.38)
        if spec.get("key") == "BlindfoldSensei":
            add_solid_box(hbm, (0.0, -0.02, hz1 - 0.18), (hw * 1.12, hd * 1.12, 0.22), m["ink"], bevel=0.05)
        for p0, p1, w0 in (
            ((0.0, -0.08, hz1 - 0.02), (-0.12, 0.24, hz1 + 1.04), 0.74),
            ((-0.34, 0.08, hz1 - 0.04), (-0.84, 0.42, hz1 + 0.86), 0.64),
            ((0.34, 0.08, hz1 - 0.04), (0.84, 0.42, hz1 + 0.86), 0.64),
            ((-0.52, -0.02, hz1 - 0.12), (-1.08, 0.28, hz1 + 0.52), 0.54),
            ((0.52, -0.02, hz1 - 0.12), (1.08, 0.28, hz1 + 0.52), 0.54),
            ((0.0, 0.36, hz1 - 0.06), (0.0, 1.04, hz1 + 0.62), 0.68),
            ((-0.42, 0.38, hz1 - 0.20), (-0.94, 0.94, hz1 + 0.24), 0.50),
            ((0.42, 0.38, hz1 - 0.20), (0.94, 0.94, hz1 + 0.24), 0.50),
        ):
            add_lock(hbm, p0, p1, w0, w0 * 0.78, 0.18, 0.16, m["hair_hi"])
    elif hstyle == "parted_sleek":
        add_hair_helmet(back_drop=0.14, include_bangs=True, z_brow=0.35)
        add_lock(hbm, (-0.16, -(hry * 0.94), hz1), (-0.54, -(hry * 1.04), hcz + 0.18), 0.38, 0.22, 0.16, 0.12, m["hair_hi"])
        add_lock(hbm, (0.16, -(hry * 0.94), hz1), (0.54, -(hry * 1.04), hcz + 0.22), 0.38, 0.22, 0.16, 0.12, m["hair_hi"])
        add_lock(hbm, (0.0, 0.32, hz1), (0.0, 0.88, hz1 + 0.52), 0.54, 0.36, 0.18, 0.16, m["hair_hi"])
    else:
        add_hair_helmet(back_drop=0.06, include_bangs=True, z_brow=0.36)
        for p0, p1, w0 in (
            ((-0.34, 0.02, hz1), (-0.76, 0.24, hz1 + 0.66), 0.54),
            ((0.34, 0.02, hz1), (0.76, 0.24, hz1 + 0.66), 0.54),
            ((0.0, 0.14, hz1), (-0.06, 0.48, hz1 + 0.78), 0.58),
            ((-0.52, 0.36, hz1 - 0.14), (-0.96, 0.86, hz1 + 0.24), 0.46),
            ((0.52, 0.36, hz1 - 0.14), (0.96, 0.86, hz1 + 0.24), 0.46),
        ):
            add_lock(hbm, p0, p1, w0, w0 * 0.80, 0.16, 0.14, m["hair_hi"])
        if spec.get("headband"):
            add_solid_box(hbm, (0.0, 0.0, hz1 - 0.24), (hw * 1.12, hd * 1.12, 0.22), m["headband"], bevel=0.05)
            add_solid_box(hbm, (0.0, -(hry * 1.12), hz1 - 0.24), (0.48, 0.08, 0.18), m["metal"], bevel=0.02)

    parts["Head"] = hbm
    return parts, pal, {"arch": arch, "face_uv_bounds": face_uv_bounds}


CHARACTER_SPECS: list[dict[str, Any]] = [
    {
        "key": "TidelineThief", "face_file": "nami_happy", "body": "female",
        "skin": "fbd8bc", "hair": "f0761e", "hair_hi": "ffa44c", "hair_dk": "c65612",
        "hair_style": "long_wave", "shirt": "ffffff", "shirt2": "2474e8", "outfit": "striped",
        "pants": "26448a", "boots": "8a4c28", "acc": "f4c640", "acc2": "34c6ff",
        "wep": "34a4ff", "wep_hi": "a8e8ff", "back": "staff_back", "weapon": "none", "sleeve_frac": 0.42,
    },
    {
        "key": "TinyDoctor", "face_file": "tiny_doctor.png", "body": "chibi",
        "skin": "e6a470", "hair": "d88848", "hair_hi": "f0aa6c", "hair_style": "doctor_hat",
        "shirt": "e85c8c", "shirt2": "54c4ff", "outfit": "tunic", "pants": "c63e52",
        "boots": "5a3420", "acc": "684028", "acc2": "f278a8", "back": "quiver", "weapon": "none", "sleeve_frac": 0.45,
    },
    {
        "key": "WindScout", "face_file": "wind_scout.png", "body": "male",
        "skin": "fad6bc", "hair": "1e4032", "hair_hi": "328058", "hair_style": "spiky",
        "shirt": "2ca04c", "shirt2": "1c302c", "outfit": "tunic", "pants": "224a32",
        "boots": "e03c3c", "acc": "ffffff", "acc2": "f4d048", "left_sleeve": "1c2824", "right_sleeve": "1c2824",
        "back": "none", "weapon": "energy", "wep": "48ff94", "wep_hi": "e4ffef", "sleeve_frac": 0.45,
    },
    {
        "key": "StoneApprentice", "face_file": "stone_apprentice.png", "body": "male",
        "skin": "f4cab0", "hair": "241d1a", "hair_hi": "e8eef8", "hair_style": "bowl_shine",
        "shirt": "328c4e", "shirt2": "266e3c", "outfit": "open_vest",
        "pants": "2e7c48", "boots": "262a34", "acc": "e23e3e", "acc2": "ffd868",
        "leg_trim": "f4f4f8", "back": "none", "weapon": "none", "sleeve_frac": 0.45,
    },
    {
        "key": "TideRunner", "face_file": "tide_runner.png", "body": "male",
        "skin": "f6ccaa", "hair": "f4c848", "hair_hi": "ffe484", "hair_style": "spiky",
        "headband": "284688", "shirt": "f47a24", "shirt2": "1e2432", "outfit": "tunic",
        "pants": "f47a24", "boots": "283044", "acc": "283044", "acc2": "38c8ff",
        "back": "quiver", "weapon": "none", "sleeve_frac": 0.42,
    },
    {
        "key": "ThreeBladeRover", "face_file": "three_blade_rover.png", "body": "male",
        "skin": "f0caa8", "hair": "38be56", "hair_hi": "66e67a", "hair_style": "bandana",
        "shirt": "266e44", "shirt2": "2a8c50", "outfit": "haramaki", "pants": "1e2a24",
        "boots": "202428", "acc": "e63c48", "acc2": "f0c248", "wep": "d6e4f6", "wep_hi": "ffffff",
        "back": "scabbards", "weapon": "katana", "sleeve_frac": 0.50,
    },
    {
        "key": "GaleChef", "face_file": "gale_chef.png", "body": "male",
        "skin": "f8d4b8", "hair": "f6cb42", "hair_hi": "ffe67c", "hair_style": "swirl_blond",
        "shirt": "1e222e", "shirt2": "387ce8", "outfit": "suit_tie", "pants": "181a24",
        "boots": "14161c", "acc": "14161c", "acc2": "f6c438", "leg_stripe": "264688",
        "back": "none", "weapon": "none", "sleeve_frac": 0.80,
    },
    {
        "key": "FrostDancer", "face_file": "frost_dancer.png", "body": "female",
        "skin": "fce0d4", "hair": "24283a", "hair_hi": "404868", "hair_style": "ponytail",
        "shirt": "d8f0ff", "shirt2": "5cb8ff", "outfit": "haori", "pants": "2c5a98",
        "boots": "e8f6ff", "acc": "3288e6", "acc2": "9ee8ff", "wep": "88e8ff", "wep_hi": "ffffff",
        "back": "ribbon", "weapon": "katana", "sleeve_frac": 0.56,
    },
    {
        "key": "ForestHunter", "face_file": "forest_hunter.png", "body": "male",
        "skin": "f2c6a6", "hair": "e4624c", "hair_hi": "ff8a70", "hair_style": "spiky",
        "shirt": "287c4e", "shirt2": "e86c34", "outfit": "tunic", "pants": "225c3c",
        "boots": "3c2c22", "acc": "e8aa38", "acc2": "54d878", "wep": "785234",
        "back": "quiver", "weapon": "bow", "sleeve_frac": 0.42,
    },
    {
        "key": "WaveSwordsman", "face_file": "wave_swordsman.png", "body": "male",
        "skin": "f6d2b6", "hair": "4e1c22", "hair_hi": "7c2e38", "hair_style": "spiky",
        "shirt": "181a22", "shirt2": "262834", "outfit": "haori", "checker": True,
        "pants": "1a1c26", "boots": "e8ecf4", "acc": "2ec88a", "acc2": "161820", "wep": "38b6ff", "wep_hi": "c8f2ff",
        "back": "none", "weapon": "katana", "sleeve_frac": 0.62,
    },
    {
        "key": "StrawCaptain", "face_file": "straw_captain.png", "body": "male",
        "skin": "f6cca8", "hair": "1e202c", "hair_hi": "383c4c", "hair_style": "straw_hat",
        "chest_mark": "c87860", "shirt": "d82832", "shirt2": "ffffff", "outfit": "open_vest",
        "pants": "2856a8", "boots": "a47842", "acc": "f4c63c", "acc2": "ffdf5c",
        "back": "none", "weapon": "none", "sleeve_frac": 0.48, "leg_trim": "f4f6fc",
    },
    {
        "key": "MetalAlchemist", "face_file": "metal_alchemist.png", "body": "male",
        "skin": "fae0c6", "hair": "f4cc42", "hair_hi": "ffe478", "hair_dk": "d0a428",
        "hair_style": "long_wave", "shirt": "b8242c", "shirt2": "1e2028", "outfit": "open_vest",
        "pants": "1c1e26", "boots": "242630", "acc": "f0be40", "acc2": "d8e2ee",
        "left_arm_metal": True, "back": "coat_tails", "cape": "b8242c", "weapon": "dagger",
        "wep": "dce6f4", "sleeve_frac": 0.56,
    },
    {
        "key": "HollowReaper", "face_file": "hollow_reaper.png", "body": "male",
        "skin": "f6d2ba", "hair": "f47a22", "hair_hi": "ffa852", "hair_style": "tall_spikes",
        "shirt": "181a24", "shirt2": "f8f8fc", "outfit": "haori", "sash": True, "pants": "161822",
        "boots": "f8f8fc", "acc": "c8303e", "acc2": "f4f6fc", "wep": "343a4c", "wep_hi": "e8f0fc",
        "back": "none", "weapon": "cleaver", "sleeve_frac": 0.62,
    },
    {
        "key": "SparkHopper", "face_file": "spark_hopper.png", "body": "male",
        "skin": "f8d0b2", "hair": "f8d63e", "hair_hi": "fff088", "hair_style": "spiky",
        "shirt": "ec9a22", "shirt2": "f4ce42", "outfit": "haori", "pants": "382a1e",
        "boots": "f8f4ec", "acc": "ffffff", "acc2": "ffd848", "wep": "ffe858", "wep_hi": "ffffff",
        "back": "none", "weapon": "katana", "sleeve_frac": 0.60,
    },
    {
        "key": "BlindfoldSensei", "face_file": "blindfold_sensei.png", "body": "male",
        "skin": "fce4d8", "hair": "eef4ff", "hair_hi": "ffffff", "hair_style": "tall_spikes",
        "shirt": "1e243a", "shirt2": "2c3452", "outfit": "suit_tie", "pants": "181d2e",
        "boots": "141824", "acc": "3cd4ff", "acc2": "ffffff",
        "back": "none", "weapon": "energy", "wep": "38d8ff", "wep_hi": "e6fbff", "sleeve_frac": 0.80,
    },
    {
        "key": "SolarStriker", "face_file": "solar_striker.png", "body": "male",
        "skin": "f4cca8", "hair": "f8d840", "hair_hi": "fff28c", "hair_style": "flame_tall",
        "shirt": "ec6c1e", "shirt2": "2452b4", "outfit": "gi", "pants": "ec6c1e",
        "boots": "224698", "acc": "2452b4", "acc2": "ffe666", "boots_tall": True,
        "back": "none", "weapon": "energy", "wep": "ffda48", "wep_hi": "fffbe0", "sleeve_frac": 0.34, "belt": "2452b4",
    },
    {
        "key": "ProudPrince", "face_file": "proud_prince.png", "body": "male",
        "skin": "f2caa8", "hair": "1a1c26", "hair_hi": "323648", "hair_style": "flame_tall",
        "shirt": "24469c", "shirt2": "f4f6fc", "outfit": "armor", "pants": "24469c",
        "boots": "f4f6fc", "acc": "f0be3c", "acc2": "ffe070", "pauldron": "f0be3c", "hand_col": "f4f6fc",
        "boots_tall": True, "back": "none", "weapon": "energy", "wep": "9658ff", "wep_hi": "f0e2ff", "sleeve_frac": 0.42,
    },
    {
        "key": "CursedKing", "face_file": "cursed_king.png", "body": "male",
        "skin": "f4c6b2", "hair": "f498b8", "hair_hi": "ffc2d8", "hair_style": "tall_spikes",
        "shirt": "f2eef6", "shirt2": "2c2440", "outfit": "haori", "pants": "221c30",
        "boots": "f4f4f8", "acc": "262036", "acc2": "ff627c",
        "back": "none", "weapon": "energy", "wep": "ff486c", "wep_hi": "ffd8e0", "sleeve_frac": 0.60,
    },
    {
        "key": "SurgeonCaptain", "face_file": "surgeon_captain.png", "body": "male",
        "skin": "f2ccb0", "hair": "1c1e28", "hair_hi": "343848", "hair_style": "spotted_cap",
        "shirt": "262834", "shirt2": "f4b828", "outfit": "open_vest", "pants": "26406c",
        "boots": "22242e", "acc": "f4b828", "acc2": "f4f4f8", "wep": "c8d8ee", "wep_hi": "ffffff",
        "back": "coat_tails", "cape": "262834", "weapon": "katana", "sleeve_frac": 0.72,
    },
    {
        "key": "ShadowMonarch", "face_file": "shadow_monarch.png", "body": "male",
        "skin": "eee4ea", "hair": "161824", "hair_hi": "2e344c", "hair_style": "parted_sleek",
        "shirt": "181a28", "shirt2": "6e36d8", "outfit": "tunic", "collar": "542ca8",
        "pants": "141622", "boots": "1e2030", "acc": "8a48ff", "acc2": "d2a6ff",
        "wep": "9c52ff", "wep_hi": "ebd6ff", "hand_col": "eee4ea",
        "back": "coat_tails", "cape": "181a28", "weapon": "twin_dagger", "sleeve_frac": 0.72,
    },
    {
        "key": "CapedPuncher", "face_file": "caped_puncher.png", "body": "male",
        "skin": "fbd4ba", "hair": "fbd4ba", "hair_hi": "ffffff", "hair_style": "bald",
        "shirt": "f4cc2c", "shirt2": "ffffff", "outfit": "tunic", "pants": "f4cc2c",
        "boots": "d42832", "acc": "d42832", "acc2": "f4c640", "cuff": "d42832", "boots_tall": True,
        "hand_col": "d42832", "back": "cape", "cape": "f6f8fc", "weapon": "none", "sleeve_frac": 0.68,
    },
]


def _lin(hexcol: str) -> tuple[float, float, float]:
    h = hexcol.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4))


def _bsdf(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def _make_mat(name: str, hexcol: str, rough: float = 0.46):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = _bsdf(m)
    b.inputs["Base Color"].default_value = (*_lin(hexcol), 1.0)
    b.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*_lin(hexcol), 1.0)
    return m


def _tile_image(cache_dir: Path, px: int = 64):
    path = cache_dir / "tile_stud_char.png"
    if not path.is_file():
        cache_dir.mkdir(parents=True, exist_ok=True)
        arr = np.ones((px, px, 4), dtype=np.float32)
        s = px // 4
        m_w = s // 2
        arr[:2, :, :3] = 0.94
        arr[-2:, :, :3] = 0.94
        arr[:, :2, :3] = 0.94
        arr[:, -2:, :3] = 0.94
        arr[s : px - s, s : px - s, :3] = 0.92
        arr[s : s + 2, s : px - s, :3] = 0.82
        arr[px - s - 2 : px - s, s : px - s, :3] = 0.82
        arr[s : px - s, s : s + 2, :3] = 0.82
        arr[s : px - s, px - s - 2 : px - s, :3] = 0.82
        arr[s + 2 : s + m_w, s + 2 : px - s - 2, :3] = 1.0
        arr[px - s - m_w : px - s - 2, s + 2 : px - s - 2, :3] = 0.86
        img = bpy.data.images.new("TileStudChar", px, px, alpha=True)
        img.pixels.foreach_set(arr[::-1].reshape(-1))
        img.filepath_raw = str(path)
        img.file_format = "PNG"
        img.save()
    return bpy.data.images.load(str(path), check_existing=True)


def _compute_face_uv_crop(face_img) -> tuple[float, float, float, float]:
    """Return tight normalized (u0, v0, u1, v1) UV window around facial features so every 512px face fills the head front cleanly."""
    w, h = face_img.size[0], face_img.size[1]
    arr = np.array(face_img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    ys, xs = np.where(arr[:, :, 3] > 0.08)
    if len(xs) == 0:
        return (0.0, 0.0, 1.0, 1.0)
    x0, x1 = xs.min() / w, (xs.max() + 1) / w
    y0, y1 = ys.min() / h, (ys.max() + 1) / h
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    span = max(x1 - x0, y1 - y0) * 1.24  # keep balanced ~12% margin around outer lashes/chin
    span = max(0.35, min(1.0, span))
    return (cx - span * 0.5, cy - span * 0.5, cx + span * 0.5, cy + span * 0.5)


def _wire_material_shader(
    mat_name: str,
    m_obj,
    tile_img,
    face_img=None,
    skip_stud: bool = False,
) -> None:
    """Wire razor-sharp cropped 512px face alpha-over-skin for 'face', smooth AO for skin, subtle studs for outfits."""
    nt = m_obj.node_tree
    b = _bsdf(m_obj)
    col_in = b.inputs["Base Color"]
    base_rgba = col_in.default_value[:]

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.only_local = True
    ao.inputs["Distance"].default_value = 0.40

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.inputs[0].default_value = 0.06 if mat_name == "face" else (0.14 if skip_stud else 0.22)
    mix_ao.inputs[6].default_value = base_rgba
    nt.links.new(ao.outputs["AO"], mix_ao.inputs[7])

    if mat_name == "face" and face_img is not None:
        uv_node = nt.nodes.new("ShaderNodeUVMap")
        uv_node.uv_map = "FaceUV"
        ftex = nt.nodes.new("ShaderNodeTexImage")
        ftex.image = face_img
        ftex.extension = "CLIP"
        nt.links.new(uv_node.outputs[0], ftex.inputs[0])

        mix_face = nt.nodes.new("ShaderNodeMix")
        mix_face.data_type = "RGBA"
        mix_face.blend_type = "MIX"
        nt.links.new(ftex.outputs["Alpha"], mix_face.inputs[0])
        nt.links.new(mix_ao.outputs[2], mix_face.inputs[6])
        nt.links.new(ftex.outputs["Color"], mix_face.inputs[7])
        nt.links.new(mix_face.outputs[2], col_in)
        return

    if skip_stud or mat_name in ("skin", "hair", "hair_hi", "hair_dk", "eye_w", "ink", "wep_hi", "chest_mark"):
        nt.links.new(mix_ao.outputs[2], col_in)
        return

    uv_node = nt.nodes.new("ShaderNodeUVMap")
    uv_node.uv_map = "TileUV"
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = tile_img
    nt.links.new(uv_node.outputs[0], tex.inputs[0])

    mix_stud = nt.nodes.new("ShaderNodeMix")
    mix_stud.data_type = "RGBA"
    mix_stud.blend_type = "MULTIPLY"
    mix_stud.inputs[0].default_value = 0.20
    nt.links.new(mix_ao.outputs[2], mix_stud.inputs[6])
    nt.links.new(tex.outputs[0], mix_stud.inputs[7])
    nt.links.new(mix_stud.outputs[2], col_in)


def _finalize_bmesh_object(
    part_name: str,
    bm: bmesh.types.BMesh,
    mats_by_name: dict[str, Any],
    pal_keys: list[str],
    face_uv_bounds: tuple[float, float, float, float] | None = None,
    face_crop: tuple[float, float, float, float] | None = None,
) -> bpy.types.Object:
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))

    nm = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bd = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    assert nm == 0 and bd == 0, f"{part_name} not watertight: nm={nm}, bd={bd}"

    tile_uv = bm.loops.layers.uv.new("TileUV")
    face_uv = bm.loops.layers.uv.new("FaceUV")
    uv_main = bm.loops.layers.uv.new("UVMap")
    face_mat_id = pal_keys.index("face")
    cu0, cv0, cu1, cv1 = face_crop or (0.0, 0.0, 1.0, 1.0)

    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        is_face = (f.material_index == face_mat_id) and (face_uv_bounds is not None)
        for loop in f.loops:
            co = loop.vert.co
            if ax >= ay and ax >= az:
                loop[tile_uv].uv = (co.y * 2.0, co.z * 2.0)
            elif ay >= ax and ay >= az:
                loop[tile_uv].uv = (co.x * 2.0, co.z * 2.0)
            else:
                loop[tile_uv].uv = (co.x * 2.0, co.y * 2.0)

            if is_face and face_uv_bounds is not None:
                fx0, fx1, fz0, fz1 = face_uv_bounds
                u_norm = (co.x - fx0) / max(1e-4, fx1 - fx0)
                v_norm = (co.z - fz0) / max(1e-4, fz1 - fz0)
                # Map face panel cleanly onto cropped 512px Roblox face artwork!
                loop[face_uv].uv = (cu0 + u_norm * (cu1 - cu0), cv0 + v_norm * (cv1 - cv0))
                u_clamped = max(0.0, min(1.0, u_norm))
                v_clamped = max(0.0, min(1.0, v_norm))
                loop[uv_main].uv = (0.03 + 0.44 * u_clamped, 0.53 + 0.44 * v_clamped)
            else:
                loop[face_uv].uv = (-1.0, -1.0)

    me = bpy.data.meshes.new(f"ME_{part_name}")
    bm.to_mesh(me)
    bm.free()

    for poly in me.polygons:
        poly.use_smooth = False

    obj = bpy.data.objects.new(part_name, me)
    bpy.context.scene.collection.objects.link(obj)
    for k in pal_keys:
        obj.data.materials.append(mats_by_name[k])
    obj.data.uv_layers.active = obj.data.uv_layers["UVMap"]
    return obj


def _obj_to_roblox(v: tuple[float, float, float]) -> tuple[float, float, float]:
    ox, oy, oz = v
    return (round(ox, 6), round(oz, 6), round(-oy, 6))


def _parse_and_center_obj(obj_path: Path) -> dict[str, Any]:
    raw_verts: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    normals: list[tuple[float, float, float]] = []
    tris: list[tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]] = []

    for raw in obj_path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        p = line.split()
        tag = p[0]
        if tag == "v":
            raw_verts.append(_obj_to_roblox((float(p[1]), float(p[2]), float(p[3]))))
        elif tag == "vt":
            uvs.append((round(float(p[1]), 6), round(1.0 - float(p[2]), 6)))
        elif tag == "vn":
            normals.append(_obj_to_roblox((float(p[1]), float(p[2]), float(p[3]))))
        elif tag == "f":
            corners: list[tuple[int, int, int]] = []
            for tok in p[1:]:
                s = tok.split("/")
                corners.append((int(s[0]), int(s[1]) if len(s) > 1 and s[1] else 1, int(s[2]) if len(s) > 2 and s[2] else 1))
            for i in range(1, len(corners) - 1):
                tris.append((corners[0], corners[i], corners[i + 1]))

    xs, ys, zs = [v[0] for v in raw_verts], [v[1] for v in raw_verts], [v[2] for v in raw_verts]
    bmin = (min(xs), min(ys), min(zs))
    bmax = (max(xs), max(ys), max(zs))
    world_ctr = tuple(round((bmin[i] + bmax[i]) * 0.5, 6) for i in range(3))
    size = tuple(round(bmax[i] - bmin[i], 6) for i in range(3))
    centered_verts = [
        (round(vx - world_ctr[0], 6), round(vy - world_ctr[1], 6), round(vz - world_ctr[2], 6))
        for vx, vy, vz in raw_verts
    ]
    return {
        "verts": centered_verts,
        "uvs": uvs,
        "normals": normals,
        "tris": tris,
        "worldCenter": world_ctr,
        "size": size,
    }


def _render_34_thumb(part_objs: list[bpy.types.Object], arch: dict[str, Any], out_png: Path) -> None:
    sc = bpy.context.scene
    w = bpy.data.worlds.new("ThumbWorld")
    sc.world = w
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.48, 0.52, 0.60, 1.0)
    sc.render.film_transparent = True
    sc.render.engine = "BLENDER_EEVEE"
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x = sc.render.resolution_y = 512

    key = bpy.data.objects.new("KeySun", bpy.data.lights.new("KeySun", "SUN"))
    sc.collection.objects.link(key)
    key.rotation_euler = (math.radians(38), 0, math.radians(-28))
    key.data.energy = 2.6
    key.data.use_shadow = False

    fill = bpy.data.objects.new("FillSun", bpy.data.lights.new("FillSun", "SUN"))
    sc.collection.objects.link(fill)
    fill.rotation_euler = (math.radians(65), 0, math.radians(150))
    fill.data.energy = 1.65
    fill.data.use_shadow = False

    by_name = {o.name: o for o in part_objs}

    def _rotate_around(obj, pivot_co: tuple[float, float, float], euler_deg: tuple[float, float, float]):
        piv = Vector(pivot_co)
        obj.location = piv
        me = obj.data
        for v in me.vertices:
            v.co -= piv
        obj.rotation_euler = tuple(math.radians(d) for d in euler_deg)

    sx_sh = arch["shoulder_x"]
    sz_sh = arch["shoulder_z"]
    lx_h = arch["leg_cx"]
    lz_h = arch["leg_top_z"]
    tz_n = arch["torso_top_z"]
    _rotate_around(by_name["LeftArm"], (-sx_sh, 0.0, sz_sh), (14, -14, -10))
    _rotate_around(by_name["RightArm"], (sx_sh, 0.0, sz_sh), (-20, 14, 12))
    _rotate_around(by_name["LeftLeg"], (-lx_h, 0.0, lz_h), (-10, 0, -3))
    _rotate_around(by_name["RightLeg"], (lx_h, 0.0, lz_h), (10, 0, 3))
    _rotate_around(by_name["Head"], (0.0, 0.0, tz_n), (-3, 0, -10))

    bpy.context.view_layer.update()
    pts = [o.matrix_world @ v.co for o in part_objs for v in o.data.vertices]
    cmin = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    cmax = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (cmin + cmax) * 0.5
    span = max(cmax.x - cmin.x, cmax.y - cmin.y, cmax.z - cmin.z, 1.0)

    cam = bpy.data.objects.new("ThumbCam", bpy.data.cameras.new("ThumbCam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    az, el = math.radians(-24), math.radians(11)
    dist = span * 2.6
    cam.location = ctr + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * dist
    cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = span * 1.16

    raw_path = out_png.with_suffix(".raw.png")
    sc.render.filepath = str(raw_path)
    bpy.ops.render.render(write_still=True)

    im_raw = bpy.data.images.load(str(raw_path), check_existing=False)
    arr = np.array(im_raw.pixels[:], dtype=np.float32).reshape(512, 512, 4)
    a = arr[:, :, 3]
    r_px = 4
    pad = np.pad(a, r_px, mode="constant")
    dil = np.zeros_like(a)
    for dy in range(-r_px, r_px + 1):
        for dx in range(-r_px, r_px + 1):
            if dx * dx + dy * dy <= r_px * r_px + 2:
                dil = np.maximum(dil, pad[r_px + dy : r_px + dy + 512, r_px + dx : r_px + dx + 512])
    out = np.zeros_like(arr)
    ink = np.array([10.0 / 255.0, 12.0 / 255.0, 18.0 / 255.0], dtype=np.float32)
    out[:, :, :3] = arr[:, :, :3] * a[:, :, None] + ink[None, None, :] * dil[:, :, None] * (1.0 - a[:, :, None])
    out[:, :, 3] = np.maximum(a, dil)
    safe = out[:, :, 3] > 1e-4
    out[safe, :3] = np.clip(out[safe, :3] / out[safe, 3:4], 0.0, 1.0)

    im_out = bpy.data.images.new("ThumbOut", 512, 512, alpha=True)
    im_out.pixels.foreach_set(out.reshape(-1))
    im_out.filepath_raw = str(out_png)
    im_out.file_format = "PNG"
    im_out.save()
    raw_path.unlink(missing_ok=True)


def emit_char_luau(key: str, part_data: dict[str, dict[str, Any]], arch: dict[str, Any], total_height: float) -> str:
    w_torso = part_data["Torso"]["worldCenter"]
    pivots_rblx: dict[str, tuple[str, tuple[float, float, float]]] = {
        "Torso": ("HumanoidRootPart", w_torso),
        "Head": ("Torso", (0.0, round(arch["torso_top_z"], 6), 0.0)),
        "LeftArm": ("Torso", (round(-arch["shoulder_x"], 6), round(arch["shoulder_z"], 6), 0.0)),
        "RightArm": ("Torso", (round(arch["shoulder_x"], 6), round(arch["shoulder_z"], 6), 0.0)),
        "LeftLeg": ("Torso", (round(-arch["leg_cx"], 6), round(arch["leg_top_z"], 6), 0.0)),
        "RightLeg": ("Torso", (round(arch["leg_cx"], 6), round(arch["leg_top_z"], 6), 0.0)),
    }

    lines = [
        "--!strict",
        f"-- Auto-generated Blender 5.3 sculpted 6-part articulated character data for {key}.",
        "",
        "local CharData = {",
        f"\tkey = {json.dumps(key)},",
        f"\theight = {round(total_height, 5)},",
        f"\trootHeight = {w_torso[1]},",
        "\tparts = {",
    ]
    for pname in ("Torso", "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg"):
        d = part_data[pname]
        attach_to, jw = pivots_rblx[pname]
        pw = (0.0, 0.0, 0.0) if attach_to == "HumanoidRootPart" else part_data[attach_to]["worldCenter"]
        cw = d["worldCenter"]
        c0 = (0.0, 0.0, 0.0) if pname == "Torso" else tuple(round(jw[i] - pw[i], 6) for i in range(3))
        c1 = (0.0, 0.0, 0.0) if pname == "Torso" else tuple(round(jw[i] - cw[i], 6) for i in range(3))
        lines.extend([
            f"\t\t{pname} = {{",
            f"\t\t\tattachTo = {json.dumps(attach_to)},",
            f"\t\t\tc0 = Vector3.new({c0[0]}, {c0[1]}, {c0[2]}),",
            f"\t\t\tc1 = Vector3.new({c1[0]}, {c1[1]}, {c1[2]}),",
            f"\t\t\tsize = Vector3.new({d['size'][0]}, {d['size'][1]}, {d['size'][2]}),",
            "\t\t\tverts = {",
        ])
        for vx, vy, vz in d["verts"]:
            lines.append(f"\t\t\t\tVector3.new({vx}, {vy}, {vz}),")
        lines.append("\t\t\t},")
        lines.append("\t\t\tuvs = {")
        for u, v in d["uvs"]:
            lines.append(f"\t\t\t\tVector2.new({u}, {v}),")
        lines.append("\t\t\t},")
        lines.append("\t\t\tnormals = {")
        for nx, ny, nz in d["normals"]:
            lines.append(f"\t\t\t\tVector3.new({nx}, {ny}, {nz}),")
        lines.append("\t\t\t},")
        lines.append("\t\t\ttris = {")
        for (v0, vt0, vn0), (v1, vt1, vn1), (v2, vt2, vn2) in d["tris"]:
            lines.append(f"\t\t\t\t{{ {v0}, {v1}, {v2}, {vt0}, {vt1}, {vt2}, {vn0}, {vn1}, {vn2} }},")
        lines.append("\t\t\t},")
        lines.append("\t\t},")
    lines.extend(["\t},", "}", "", "return table.freeze(CharData)", ""])
    return "\n".join(lines)


def build_character(
    spec: dict[str, Any],
    faces_dir: Path,
    nami_face: Path,
    out_dir: Path,
    tex_dir: Path,
    mesh_dir: Path,
) -> dict[str, Any]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    key = spec["key"]
    bmesh_parts, pal, meta = _build_sculpted_parts(spec)
    pal_keys = list(pal.keys())
    mats = {k: _make_mat(f"SRC_{k}", v) for k, v in pal.items()}

    face_rel = spec["face_file"]
    face_path = nami_face if face_rel == "nami_happy" else (faces_dir / face_rel)
    assert face_path.is_file(), f"Missing face image for {key}: {face_path}"
    face_img = bpy.data.images.load(str(face_path), check_existing=True)
    face_crop = _compute_face_uv_crop(face_img)

    part_objs: list[bpy.types.Object] = []
    for pname in ("Torso", "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg"):
        f_bounds = meta["face_uv_bounds"] if pname == "Head" else None
        f_crop = face_crop if pname == "Head" else None
        part_objs.append(_finalize_bmesh_object(pname, bmesh_parts[pname], mats, pal_keys, f_bounds, f_crop))

    # Smart-project all parts cleanly with generous 14px island margin (zero dark bleed!),
    # pack non-face islands in right half [0.51..0.99], and pin "face" to top-left 512px quad!
    res = 1024
    face_mat_id = pal_keys.index("face")
    bpy.context.view_layer.objects.active = part_objs[0]
    for o in bpy.context.view_layer.objects:
        o.select_set(o in part_objs)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(32.0), island_margin=14.0 / res, correct_aspect=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    for obj in part_objs:
        me = obj.data
        uv_layer = me.uv_layers["UVMap"].data
        face_uv_layer = me.uv_layers["FaceUV"].data
        for poly in me.polygons:
            if obj.name == "Head" and poly.material_index == face_mat_id:
                for li in poly.loop_indices:
                    fu, fv = face_uv_layer[li].uv
                    cu0, cv0, cu1, cv1 = face_crop
                    u_n = (fu - cu0) / max(1e-4, cu1 - cu0)
                    v_n = (fv - cv0) / max(1e-4, cv1 - cv0)
                    uv_layer[li].uv = (0.03 + 0.44 * max(0.0, min(1.0, u_n)), 0.53 + 0.44 * max(0.0, min(1.0, v_n)))
            else:
                for li in poly.loop_indices:
                    u, v = uv_layer[li].uv
                    uv_layer[li].uv = (0.51 + u * 0.48, 0.01 + v * 0.98)

    tile = _tile_image(out_dir)
    for k, m_obj in mats.items():
        is_skin_hand = k == "hand_col" and spec.get("hand_col") is None
        _wire_material_shader(k, m_obj, tile, face_img=(face_img if k == "face" else None), skip_stud=is_skin_hand)

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.render.bake.margin = 4
    img = bpy.data.images.new(f"T_Char_{key}", res, res)
    undo = []
    for m_obj in mats.values():
        nt = m_obj.node_tree
        b = _bsdf(m_obj)
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        em = nt.nodes.new("ShaderNodeEmission")
        src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].links else None
        if src:
            nt.links.new(src, em.inputs[0])
        prev = out.inputs["Surface"].links[0].from_socket
        nt.links.new(em.outputs[0], out.inputs["Surface"])
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        nt.nodes.active = tn
        undo.append((nt, em, tn, prev, out))

    for o in bpy.context.view_layer.objects:
        o.select_set(o in part_objs)
    bpy.ops.object.bake(type="EMIT")

    for nt, em, tn, prev, out in undo:
        nt.links.new(prev, out.inputs["Surface"])
        nt.nodes.remove(em)
        nt.nodes.remove(tn)

    tex_path = tex_dir / f"Char_{key}.png"
    img.filepath_raw = str(tex_path)
    img.file_format = "PNG"
    img.save()

    baked_mat = _make_mat(f"M_Char_{key}", "ffffff", rough=0.48)
    tn = baked_mat.node_tree.nodes.new("ShaderNodeTexImage")
    tn.image = bpy.data.images.load(str(tex_path), check_existing=True)
    baked_mat.node_tree.links.new(tn.outputs[0], _bsdf(baked_mat).inputs["Base Color"])

    total_tris = 0
    part_data: dict[str, dict[str, Any]] = {}
    max_height = 0.0
    for obj in part_objs:
        obj.data.materials.clear()
        obj.data.materials.append(baked_mat)
        for uvn in ("TileUV", "FaceUV"):
            if uvn in obj.data.uv_layers:
                obj.data.uv_layers.remove(obj.data.uv_layers[uvn])

        for o in bpy.context.view_layer.objects:
            o.select_set(o == obj)
        bpy.context.view_layer.objects.active = obj

        obj_path = out_dir / f"Char_{key}_{obj.name}.obj"
        bpy.ops.wm.obj_export(
            filepath=str(obj_path),
            export_selected_objects=True,
            export_materials=True,
            path_mode="COPY",
            forward_axis="NEGATIVE_Y",
            up_axis="Z",
        )
        d = _parse_and_center_obj(obj_path)
        part_data[obj.name] = d
        total_tris += len(d["tris"])
        max_height = max(max_height, d["worldCenter"][1] + d["size"][1] * 0.5)

    assert total_tris <= 9000, f"Char_{key} triangles {total_tris} > 9000 cap"
    luau_path = mesh_dir / f"Char_{key}.luau"
    luau_path.write_text(emit_char_luau(key, part_data, meta["arch"], max_height), encoding="utf-8")

    thumb_path = tex_dir / f"Char_{key}_thumb.png"
    _render_34_thumb(part_objs, meta["arch"], thumb_path)

    tex_bytes = tex_path.read_bytes()
    thumb_bytes = thumb_path.read_bytes()
    print(f"CHAR {key:18s}: body={spec['body']:6s} tris={total_tris:4d} height={max_height:.2f}st")
    return {
        "key": key,
        "body": spec["body"],
        "tris": total_tris,
        "height_studs": round(max_height, 3),
        "atlas_png": str(tex_path),
        "atlas_sha256": hashlib.sha256(tex_bytes).hexdigest(),
        "atlas_bytes": len(tex_bytes),
        "thumb_png": str(thumb_path),
        "thumb_sha256": hashlib.sha256(thumb_bytes).hexdigest(),
        "thumb_bytes": len(thumb_bytes),
        "luau": str(luau_path),
    }


def build_cast_sheet(records: list[dict[str, Any]], sheet_path: Path) -> None:
    cols = 7
    rows = math.ceil(len(records) / cols)
    tw = 512
    sheet = np.full((rows * tw, cols * tw, 4), [0.13, 0.17, 0.24, 1.0], dtype=np.float32)
    for idx, rec in enumerate(records):
        im = bpy.data.images.load(rec["thumb_png"], check_existing=True)
        arr = np.array(im.pixels[:], dtype=np.float32).reshape(tw, tw, 4)
        r, c = divmod(idx, cols)
        y0 = (rows - 1 - r) * tw
        x0 = c * tw
        bg = sheet[y0 : y0 + tw, x0 : x0 + tw, :3]
        a = arr[:, :, 3:4]
        sheet[y0 : y0 + tw, x0 : x0 + tw, :3] = arr[:, :, :3] * a + bg * (1.0 - a)
    out = bpy.data.images.new("CastSheet", cols * tw, rows * tw, alpha=True)
    out.pixels.foreach_set(sheet.reshape(-1))
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    out.filepath_raw = str(sheet_path)
    out.file_format = "PNG"
    out.save()


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Build 21 sculpted base-body anime characters with 512px Roblox faces")
    p.add_argument("--faces-dir", type=Path, required=True)
    p.add_argument("--nami-face", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--sheet", type=Path, default=None)
    p.add_argument("--keys", nargs="*", default=None)
    args = p.parse_args(argv)

    out_dir = args.out_dir
    tex_dir = out_dir / "tex"
    mesh_dir = out_dir / "meshes"
    for d in (out_dir, tex_dir, mesh_dir):
        d.mkdir(parents=True, exist_ok=True)

    wanted = set(args.keys) if args.keys else None
    specs = [s for s in CHARACTER_SPECS if wanted is None or s["key"] in wanted]
    records = [
        build_character(
            s,
            faces_dir=args.faces_dir,
            nami_face=args.nami_face,
            out_dir=out_dir,
            tex_dir=tex_dir,
            mesh_dir=mesh_dir,
        )
        for s in specs
    ]

    manifest_path = out_dir / "CHARACTER_MANIFEST.json"
    manifest_path.write_text(json.dumps({"characters": records}, indent=2) + "\n", encoding="utf-8")

    if args.sheet is not None:
        build_cast_sheet(records, args.sheet)
        print(f"Saved cast sheet -> {args.sheet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
