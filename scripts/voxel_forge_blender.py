#!/usr/bin/env python3
"""Universal Blender 5.3 Stepped-Voxel Engine & Voxel-Only Map Auditor for Open-Ro.

Supports ALL scales (`accessory`, `prop`, `building`, `map`) using a unified pipeline:
  1. Integer stepped-voxel occupancy grid + 6-neighbor `fix_diagonal_contacts()` manifold repair
  2. Clean Blender BMesh generation (`dissolve_limited`, `triangulate`, `nm=0, bd=0`, `Shade Flat`)
  3. Optional micro-bevel (`--bevel`) and optional TwinPlayz inverted-hull `Solidify` outline (`--outline`)
  4. Mandatory 3-angle Render Contact Sheet (`front`, `3/4 side`, `back 3/4`) under `Standard` color management
  5. Single-material 256..1024px Cycles Diffuse/AO atlas bake + `.obj`, `.fbx` (1 stud = 0.28m), and Luau EditableMesh export
  6. `--audit-luau` static verifier proving 100% voxel-only map compliance in Roblox Luau builders.

Runs seamlessly under either system `python3` (auto-delegating to Blender when needed) or:
  blender --background --factory-startup --python scripts/voxel_forge_blender.py -- <args>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

try:
    import bmesh
    import bpy
    from mathutils import Vector

    IN_BLENDER = True
except ImportError:
    bmesh = None  # type: ignore[assignment]
    bpy = None  # type: ignore[assignment]
    Vector = None  # type: ignore[assignment]
    IN_BLENDER = False

SCALE_TIERS: dict[str, dict[str, Any]] = {
    "accessory": {"vox": 0.08, "max_tris": 1600, "tex_res": 256, "ao_dist": 0.14},
    "prop": {"vox": 0.09, "max_tris": 2000, "tex_res": 512, "ao_dist": 0.18},
    "building": {"vox": 0.35, "max_tris": 4000, "tex_res": 1024, "ao_dist": 0.55},
    "map": {"vox": 1.00, "max_tris": 6500, "tex_res": 1024, "ao_dist": 1.40},
}

NON_VOXEL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("WedgePart", re.compile(r"\b(?:WedgePart|CornerWedgePart)\b")),
    ("SmoothPartType", re.compile(r"Enum\.PartType\.(?:Ball|Cylinder|Wedge)\b")),
    ("QuotedSmoothShape", re.compile(r"\.Shape\s*=\s*['\"](?:Ball|Cylinder|Wedge)['\"]")),
    (
        "NonVoxelMaterial",
        re.compile(
            r"Enum\.Material\.(?:WoodPlanks|Cobblestone|Marble|Granite|Slate|Brick|Grass|Sand|Pebble|Ground|Mud)\b"
        ),
    ),
]


def audit_luau_text(source: str, filename: str = "<string>") -> list[dict[str, Any]]:
    """Return non-voxel part or material violations outside Lua `--` line comments."""
    findings: list[dict[str, Any]] = []
    in_block_comment = False
    for lineno, raw_line in enumerate(source.splitlines(), start=1):
        line = raw_line
        if in_block_comment:
            end_idx = line.find("]]")
            if end_idx == -1:
                continue
            line = line[end_idx + 2 :]
            in_block_comment = False
        while "--[[" in line:
            start_idx = line.find("--[[")
            end_idx = line.find("]]", start_idx + 4)
            if end_idx == -1:
                line = line[:start_idx]
                in_block_comment = True
                break
            line = line[:start_idx] + line[end_idx + 2 :]
        # Strip inline `-- ...` comment outside quotes naively after checking quote parity
        if "--" in line:
            cut = line.find("--")
            prefix = line[:cut]
            if prefix.count('"') % 2 == 0 and prefix.count("'") % 2 == 0:
                line = prefix
        for kind, pat in NON_VOXEL_PATTERNS:
            m = pat.search(line)
            if m:
                findings.append(
                    {
                        "file": filename,
                        "line": lineno,
                        "kind": kind,
                        "token": m.group(0),
                        "text": raw_line.strip()[:120],
                    }
                )
    return findings


def audit_luau_files(paths: list[Path]) -> list[dict[str, Any]]:
    """Audit one or more `.luau` files (or directories recursively) for non-voxel geometry/materials."""
    all_findings: list[dict[str, Any]] = []
    targets: list[Path] = []
    for p in paths:
        if p.is_dir():
            targets.extend(sorted(p.rglob("*.luau")))
        elif p.is_file():
            targets.append(p)
        else:
            raise FileNotFoundError(f"Audit target not found: {p}")
    for path in targets:
        text = path.read_text(encoding="utf-8", errors="replace")
        all_findings.extend(audit_luau_text(text, str(path)))
    return all_findings


def fix_diagonal_contacts(
    occ: np.ndarray, forbidden: np.ndarray | None = None
) -> np.ndarray:
    """Eliminate diagonal edge/vertex-only voxel contacts so BMesh extraction is 100% manifold (`nm=0, bd=0`)."""
    occ = np.asarray(occ, dtype=bool).copy()
    if forbidden is None:
        forbidden = np.zeros(occ.shape, dtype=bool)
    else:
        forbidden = np.asarray(forbidden, dtype=bool)
    sx, sy, sz = occ.shape
    for _ in range(16):
        changed = False
        for x in range(sx - 1):
            for y in range(sy - 1):
                sub = occ[x : x + 2, y : y + 2, :]
                c1 = sub[0, 0] & sub[1, 1] & ~sub[1, 0] & ~sub[0, 1]
                for z in np.where(c1)[0]:
                    if not forbidden[x + 1, y, z]:
                        occ[x + 1, y, z] = True
                    elif not forbidden[x, y + 1, z]:
                        occ[x, y + 1, z] = True
                    else:
                        occ[x + 1, y + 1, z] = False
                    changed = True
                c2 = sub[1, 0] & sub[0, 1] & ~sub[0, 0] & ~sub[1, 1]
                for z in np.where(c2)[0]:
                    if not forbidden[x, y, z]:
                        occ[x, y, z] = True
                    elif not forbidden[x + 1, y + 1, z]:
                        occ[x + 1, y + 1, z] = True
                    else:
                        occ[x + 1, y, z] = False
                    changed = True
        for x in range(sx - 1):
            for z in range(sz - 1):
                sub = occ[x : x + 2, :, z : z + 2]
                c1 = sub[0, :, 0] & sub[1, :, 1] & ~sub[1, :, 0] & ~sub[0, :, 1]
                for y in np.where(c1)[0]:
                    if not forbidden[x + 1, y, z]:
                        occ[x + 1, y, z] = True
                    elif not forbidden[x, y, z + 1]:
                        occ[x, y, z + 1] = True
                    else:
                        occ[x + 1, y, z + 1] = False
                    changed = True
                c2 = sub[1, :, 0] & sub[0, :, 1] & ~sub[0, :, 0] & ~sub[1, :, 1]
                for y in np.where(c2)[0]:
                    if not forbidden[x, y, z]:
                        occ[x, y, z] = True
                    elif not forbidden[x + 1, y, z + 1]:
                        occ[x + 1, y, z + 1] = True
                    else:
                        occ[x + 1, y, z] = False
                    changed = True
        for y in range(sy - 1):
            for z in range(sz - 1):
                sub = occ[:, y : y + 2, z : z + 2]
                c1 = sub[:, 0, 0] & sub[:, 1, 1] & ~sub[:, 1, 0] & ~sub[:, 0, 1]
                for x in np.where(c1)[0]:
                    if not forbidden[x, y + 1, z]:
                        occ[x, y + 1, z] = True
                    elif not forbidden[x, y, z + 1]:
                        occ[x, y, z + 1] = True
                    else:
                        occ[x, y + 1, z + 1] = False
                    changed = True
                c2 = sub[:, 1, 0] & sub[:, 0, 1] & ~sub[:, 0, 0] & ~sub[:, 1, 1]
                for x in np.where(c2)[0]:
                    if not forbidden[x, y, z]:
                        occ[x, y, z] = True
                    elif not forbidden[x, y + 1, z + 1]:
                        occ[x, y + 1, z + 1] = True
                    else:
                        occ[x, y + 1, z] = False
                    changed = True
        if not changed:
            break
    return occ


def make_grid(rx: tuple[int, int], ry: tuple[int, int], rz: tuple[int, int]):
    """Create integer voxel coordinates `(I, J, K)`, boolean occupancy grid, and palette index grid."""
    xs = np.arange(rx[0], rx[1])
    ys = np.arange(ry[0], ry[1])
    ks = np.arange(rz[0], rz[1])
    I, J, K = np.meshgrid(xs, ys, ks, indexing="ij")
    occ = np.zeros(I.shape, dtype=bool)
    col = np.zeros(I.shape, dtype=np.int16)
    return xs, ys, ks, I, J, K, occ, col


def paint_grid(col: np.ndarray, occ: np.ndarray, default_id: int = 1) -> np.ndarray:
    """Apply diagonal-contact manifold repair and assign default palette ids to newly bridged voxels."""
    fixed = fix_diagonal_contacts(occ)
    out = np.where(fixed & (col > 0), col, 0)
    out[fixed & (out == 0)] = default_id
    return out


# ------------------------------------------------------------------
# Blender Scene, Material, Bake, Export, and Multi-Angle Contact Sheet
# ------------------------------------------------------------------


def _lin(hexcol: str) -> tuple[float, float, float]:
    h = hexcol.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4))


def _bsdf(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def _make_material(name: str, hexcol: str, rough: float = 0.50):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = _bsdf(m)
    b.inputs["Base Color"].default_value = (*_lin(hexcol), 1.0)
    b.inputs["Roughness"].default_value = rough
    m.diffuse_color = (*_lin(hexcol), 1.0)
    return m


def _mul_into_base(m, sock, fac: float = 1.0):
    nt = m.node_tree
    b = _bsdf(m)
    s = b.inputs["Base Color"]
    prev = s.links[0].from_socket if s.links else None
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = fac
    if prev is not None:
        nt.links.new(prev, mx.inputs[6])
    else:
        mx.inputs[6].default_value = s.default_value[:]
    nt.links.new(sock, mx.inputs[7])
    nt.links.new(mx.outputs[2], s)


def _tile_image(tex_dir: Path, px: int = 64):
    """Generate a crisp classic Roblox square-stud brick print around neutral 0.50."""
    img = np.full((px, px), 0.50, np.float32)
    yy, xx = np.mgrid[0:px, 0:px]
    u = (xx + 0.5) / px
    v = 1.0 - (yy + 0.5) / px

    # Outer brick tile seam
    img[(u < 0.035) | (v > 0.965)] = 0.58
    img[(u > 0.965) | (v < 0.035)] = 0.39

    # Crisp 4-sided outline around centered square stud (readable on light & dark colors)
    ring_outer = (u >= 0.21) & (u <= 0.79) & (v >= 0.21) & (v <= 0.79)
    in_stud = (u >= 0.24) & (u <= 0.76) & (v >= 0.24) & (v <= 0.76)
    img[ring_outer & ~in_stud] = 0.42

    # Bottom-right cast shadow around raised stud
    shadow_outer = (
        ((u >= 0.76) & (u <= 0.82) & (v >= 0.18) & (v <= 0.74))
        | ((v >= 0.18) & (v <= 0.24) & (u >= 0.26) & (u <= 0.82))
    )
    img[shadow_outer] = 0.36

    # Raised square stud bevels + bright cap
    stud_cap = (u > 0.33) & (u < 0.67) & (v > 0.33) & (v < 0.67)
    stud_tl = in_stud & ~stud_cap & ((u <= 0.33) | (v > 0.67))
    stud_br = in_stud & ~stud_cap & ((u >= 0.67) | (v <= 0.33))
    img[stud_cap] = 0.55
    img[stud_tl] = 0.68
    img[stud_br] = 0.30
    img[in_stud & ~stud_cap & (u >= 0.67) & (v >= 0.67) & ((1.0 - u) < (1.0 - v))] = 0.30
    img[in_stud & ~stud_cap & (u <= 0.33) & (v <= 0.33) & (u < v)] = 0.68

    im = bpy.data.images.new("_voxel_tile_bevel", px, px, is_data=True)
    rgba = np.ones((px, px, 4), np.float32)
    rgba[..., :3] = img[::-1, :, None]
    im.pixels.foreach_set(rgba.ravel())
    path = tex_dir / "_voxel_tile_bevel.png"
    im.filepath_raw = str(path)
    im.file_format = "PNG"
    im.save()
    return im, path


def _add_tile_and_ao(mat, tile_img, zmin: float, zmax: float, ao_dist: float):
    nt = mat.node_tree
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "TileUV"
    ti = nt.nodes.new("ShaderNodeTexImage")
    ti.image = tile_img
    x2 = nt.nodes.new("ShaderNodeVectorMath")
    x2.operation = "MULTIPLY"
    x2.inputs[1].default_value = (2.0, 2.0, 2.0)
    nt.links.new(uvn.outputs[0], ti.inputs[0])
    nt.links.new(ti.outputs[0], x2.inputs[0])
    _mul_into_base(mat, x2.outputs[0], 0.90)

    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs[1].default_value = -1.0
    mr.inputs[2].default_value = 1.0
    mr.inputs[3].default_value = 0.88
    mr.inputs[4].default_value = 1.05
    nt.links.new(sep.outputs["Z"], mr.inputs[0])
    _mul_into_base(mat, mr.outputs[0], 1.0)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sz.inputs[0])
    mz = nt.nodes.new("ShaderNodeMapRange")
    mz.inputs[1].default_value = zmin
    mz.inputs[2].default_value = max(zmin + 0.05, zmax)
    nt.links.new(sz.outputs["Z"], mz.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.85, 0.84, 0.86, 1.0)
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(mz.outputs[0], ramp.inputs[0])
    _mul_into_base(mat, ramp.outputs[0], 0.42)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = ao_dist
    ao.only_local = True
    _mul_into_base(mat, ao.outputs["Color"], 0.28)


def _clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def parse_obj_for_luau(obj_path: Path) -> dict[str, Any]:
    """Parse exported `.obj` (Blender `-Y` forward, `+Z` up) into Roblox coordinates (`+Y` up, `-Z` forward)."""
    verts: list[list[float]] = []
    uvs: list[list[float]] = []
    tris: list[list[int]] = []
    tri_uvs: list[list[int]] = []

    for line in obj_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("v "):
            _, x, y, z = line.split()[:4]
            verts.append([float(x), float(y), float(z)])
        elif line.startswith("vt "):
            _, u, v = line.split()[:3]
            uvs.append([float(u), 1.0 - float(v)])
        elif line.startswith("f "):
            parts = line.split()[1:]
            vi: list[int] = []
            ti: list[int] = []
            for p in parts:
                toks = p.split("/")
                vi.append(int(toks[0]))
                ti.append(int(toks[1]) if len(toks) > 1 and toks[1] else 1)
            for k in range(1, len(vi) - 1):
                tris.append([vi[0], vi[k], vi[k + 1]])
                tri_uvs.append([ti[0], ti[k], ti[k + 1]])

    xs = [v[0] for v in verts]
    ys = [v[1] for v in verts]
    zs = [v[2] for v in verts]
    cx = (min(xs) + max(xs)) * 0.5
    cy = min(ys)
    cz = (min(zs) + max(zs)) * 0.5
    sx = max(0.05, max(xs) - min(xs))
    sy = max(0.05, max(ys) - min(ys))
    sz = max(0.05, max(zs) - min(zs))
    norm_verts = [[round(v[0] - cx, 4), round(v[1] - cy, 4), round(v[2] - cz, 4)] for v in verts]
    norm_uvs = [[round(u[0], 5), round(u[1], 5)] for u in uvs]
    return {
        "verts": norm_verts,
        "uvs": norm_uvs,
        "tris": tris,
        "triUvs": tri_uvs,
        "size": [round(sx, 4), round(sy, 4), round(sz, 4)],
    }


def emit_luau_mesh_module(asset_name: str, data: dict[str, Any], asset_prefix: str = "rbxasset://models/") -> str:
    """Emit a `--!strict` Luau EditableMesh geometry module matching `LocalMeshBuilder`."""
    sx, sy, sz = data["size"]
    lines = [
        "--!strict",
        f"-- Stepped-voxel 3D geometry generated by Open-Ro voxel_forge_blender.py ({len(data['tris'])} tris)",
        "return {",
        f'\tid = "{asset_name}",',
        f'\ttexture = "{asset_prefix}{asset_name}.png",',
        f"\tsize = Vector3.new({sx}, {sy}, {sz}),",
        "\tverts = {",
    ]
    for v in data["verts"]:
        lines.append(f"\t\tVector3.new({v[0]}, {v[1]}, {v[2]}),")
    lines.append("\t},")
    lines.append("\tuvs = {")
    for u in data["uvs"]:
        lines.append(f"\t\tVector2.new({u[0]}, {u[1]}),")
    lines.append("\t},")
    lines.append("\ttris = {")
    for t in data["tris"]:
        lines.append(f"\t\t{{ {t[0]}, {t[1]}, {t[2]} }},")
    lines.append("\t},")
    lines.append("\ttriUvs = {")
    for t in data["triUvs"]:
        lines.append(f"\t\t{{ {t[0]}, {t[1]}, {t[2]} }},")
    lines.append("\t},")
    lines.append("}")
    return "\n".join(lines) + "\n"


def render_contact_sheet(obj, out_png: Path, cam_dist_mult: float = 2.55) -> Path:
    """Render Front, 3/4 Side, and Back 3/4 studio contact sheet under `Standard` color transform."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 16
    tile_w, tile_h = 384, 384
    sc.render.resolution_x = tile_w
    sc.render.resolution_y = tile_h
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("VoxelStudioWorld")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.76, 0.84, 0.80, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    corners = [obj.matrix_world @ Vector(b) for b in obj.bound_box]
    bmin = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    bmax = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
    center = (bmin + bmax) * 0.5
    radius = max(0.35, (bmax - bmin).length * 0.5)
    dist = radius * cam_dist_mult

    bpy.ops.mesh.primitive_plane_add(size=max(8.0, radius * 10.0), location=(center.x, center.y, bmin.z - 0.005))
    floor = bpy.context.active_object
    fmat = _make_material("StudioFloor", "d0d6dc", rough=0.85)
    floor.data.materials.append(fmat)

    def add_sun(name: str, energy: float, rot_deg: tuple[float, float, float], color=(1.0, 1.0, 1.0)):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = color
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        sc.collection.objects.link(lobj)

    add_sun("KeySun", 2.8, (52.0, 12.0, -35.0), (1.0, 0.98, 0.95))
    add_sun("FillSun", 1.1, (65.0, 0.0, 135.0), (0.88, 0.94, 1.0))

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 48.0
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam

    views = [
        ("FRONT", (0.0, -dist, 0.25 * dist)),
        ("3_4_SIDE", (dist * 0.72, -dist * 0.70, 0.38 * dist)),
        ("BACK_3_4", (-dist * 0.72, dist * 0.70, 0.42 * dist)),
    ]
    tmp_dir = out_png.parent / "_tmp_renders"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    sheet_arr = np.zeros((tile_h, tile_w * len(views), 4), dtype=np.float32)

    for idx, (label, offset) in enumerate(views):
        loc = center + Vector(offset)
        cam.location = loc
        direction = (center - loc).normalized()
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        tmp_png = tmp_dir / f"{out_png.stem}_{label}.png"
        sc.render.filepath = str(tmp_png)
        bpy.ops.render.render(write_still=True)
        lim = bpy.data.images.load(str(tmp_png))
        px = np.array(lim.pixels[:], dtype=np.float32).reshape((tile_h, tile_w, 4))
        sheet_arr[:, idx * tile_w : (idx + 1) * tile_w, :] = px
        bpy.data.images.remove(lim)
        tmp_png.unlink(missing_ok=True)
    try:
        tmp_dir.rmdir()
    except OSError:
        pass

    out_png.parent.mkdir(parents=True, exist_ok=True)
    sim = bpy.data.images.new(f"Sheet_{out_png.stem}", tile_w * len(views), tile_h, alpha=True)
    sim.pixels.foreach_set(sheet_arr.ravel())
    sim.filepath_raw = str(out_png)
    sim.file_format = "PNG"
    sim.save()
    bpy.data.images.remove(sim)
    return out_png


def bake_and_export_voxel_asset(
    asset_name: str,
    col_raw: np.ndarray,
    occ: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    ks: np.ndarray,
    palette: dict[str, str],
    out_dir: Path,
    mesh_luau_dir: Path | None = None,
    scale_tier: str = "prop",
    bevel_width: float = 0.0,
    outline: bool = False,
    contact_sheet_path: Path | None = None,
    export_fbx: bool = False,
    asset_prefix: str = "rbxasset://models/",
) -> dict[str, Any]:
    """Build manifold stepped-voxel mesh in Blender, optionally bevel/outline/render sheet, bake atlas, and export."""
    if not IN_BLENDER:
        raise RuntimeError("bake_and_export_voxel_asset must run inside Blender")

    tier = SCALE_TIERS[scale_tier]
    vox = float(tier["vox"])
    res = int(tier["tex_res"])
    ao_dist = float(tier["ao_dist"])
    max_tris = int(tier["max_tris"])

    _clear_scene()
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_dir / "_build_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    names = list(palette.keys())
    col = paint_grid(col_raw, occ, 1)

    bm = bmesh.new()
    tile_uv = bm.loops.layers.uv.new("TileUV")
    vc: dict[tuple[int, int, int], Any] = {}
    padded = np.pad(col, 1)

    def vert(p):
        if p in vc:
            return vc[p]
        v = bm.verts.new((p[0] * vox, p[1] * vox, p[2] * vox))
        vc[p] = v
        return v

    for i, j, k in np.argwhere(col > 0):
        mid = int(col[i, j, k]) - 1
        x, y, z = int(xs[0] + i), int(ys[0] + j), int(ks[0] + k)
        lo = (x, y, z)
        hi = (x + 1, y + 1, z + 1)
        for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            if padded[i + 1 + dx, j + 1 + dy, k + 1 + dz] != 0:
                continue
            if dx:
                xx = hi[0] if dx > 0 else lo[0]
                q = [(xx, lo[1], lo[2]), (xx, hi[1], lo[2]), (xx, hi[1], hi[2]), (xx, lo[1], hi[2])]
            elif dy:
                yy = hi[1] if dy > 0 else lo[1]
                q = [(lo[0], yy, lo[2]), (lo[0], yy, hi[2]), (hi[0], yy, hi[2]), (hi[0], yy, lo[2])]
            else:
                zz = hi[2] if dz > 0 else lo[2]
                q = [(lo[0], lo[1], zz), (hi[0], lo[1], zz), (hi[0], hi[1], zz), (lo[0], hi[1], zz)]
            if (dx > 0) or (dy < 0) or (dz < 0):
                q = q[::-1]
            try:
                f = bm.faces.new([vert(p) for p in q])
            except ValueError:
                continue
            f.material_index = mid
            for loop, (px, py, pz) in zip(f.loops, q):
                if dx:
                    loop[tile_uv].uv = (py if dx > 0 else -py, pz)
                elif dy:
                    loop[tile_uv].uv = (-px if dy > 0 else px, pz)
                else:
                    loop[tile_uv].uv = (px, py if dz > 0 else -py)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("SM_" + asset_name)
    bm.to_mesh(me)
    bm.free()

    obj = bpy.data.objects.new(asset_name, me)
    bpy.context.scene.collection.objects.link(obj)
    for k in names:
        obj.data.materials.append(_make_material(f"SRC_{k}", palette[k]))

    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.dissolve_limited(angle_limit=math.radians(1.0), delimit={"MATERIAL", "UV"})
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    bm2 = bmesh.new()
    bm2.from_mesh(obj.data)
    bmesh.ops.triangulate(bm2, faces=[f for f in bm2.faces if len(f.verts) > 4])
    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces[:])
    nm = sum(1 for e in bm2.edges if len(e.link_faces) != 2)
    bd = sum(1 for e in bm2.edges if len(e.link_faces) == 1)
    bm2.to_mesh(obj.data)
    bm2.free()
    for p in obj.data.polygons:
        p.use_smooth = False

    assert nm == 0 and bd == 0, f"{asset_name} not watertight: nm={nm}, bd={bd}"

    if bevel_width > 0.0:
        bev = obj.modifiers.new("VoxelBevel", type="BEVEL")
        bev.width = bevel_width * vox
        bev.segments = 1
        bev.limit_method = "ANGLE"
        bpy.ops.object.modifier_apply(modifier=bev.name)

    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me_eval = ev.to_mesh()
    me_eval.calc_loop_triangles()
    tris = len(me_eval.loop_triangles)
    ev.to_mesh_clear()
    assert tris <= max_tris, f"{asset_name} tris={tris} > {max_tris}"

    if not obj.data.uv_layers.get("UVMap"):
        obj.data.uv_layers.new(name="UVMap")
    obj.data.uv_layers.active = obj.data.uv_layers["UVMap"]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(30.0), island_margin=6.0 / res, correct_aspect=False)
    bpy.ops.object.mode_set(mode="OBJECT")

    tile, tile_tmp_path = _tile_image(tmp_dir)
    z_coords = [v.co.z for v in obj.data.vertices]
    zmin, zmax = min(z_coords), max(z_coords)
    for m in obj.data.materials:
        _add_tile_and_ao(m, tile, zmin, zmax, ao_dist)

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.render.bake.margin = 6
    sc.view_settings.view_transform = "Standard"
    img = bpy.data.images.new(f"T_{asset_name}_BC", res, res)
    undo = []
    for slot in obj.material_slots:
        nt = slot.material.node_tree
        b = _bsdf(slot.material)
        out_node = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        em = nt.nodes.new("ShaderNodeEmission")
        src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].links else None
        if src:
            nt.links.new(src, em.inputs[0])
        else:
            em.inputs[0].default_value = b.inputs["Base Color"].default_value
        prev = out_node.inputs["Surface"].links[0].from_socket
        nt.links.new(em.outputs[0], out_node.inputs["Surface"])
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        nt.nodes.active = tn
        undo.append((nt, em, tn, prev, out_node))

    for o in bpy.context.view_layer.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.object.bake(type="EMIT")
    for nt, em, tn, prev, out_node in undo:
        nt.links.new(prev, out_node.inputs["Surface"])
        nt.nodes.remove(em)
        nt.nodes.remove(tn)

    tex_path = out_dir / f"{asset_name}.png"
    img.filepath_raw = str(tex_path)
    img.file_format = "PNG"
    img.save()

    baked_mat = _make_material("M_" + asset_name, palette[names[0]], rough=0.55)
    tn = baked_mat.node_tree.nodes.new("ShaderNodeTexImage")
    tn.image = bpy.data.images.load(str(tex_path), check_existing=True)
    tn.interpolation = "Closest"
    baked_mat.node_tree.links.new(tn.outputs[0], _bsdf(baked_mat).inputs["Base Color"])
    obj.data.materials.clear()
    obj.data.materials.append(baked_mat)
    if "TileUV" in obj.data.uv_layers:
        obj.data.uv_layers.remove(obj.data.uv_layers["TileUV"])

    if outline:
        out_mat = _make_material(f"{asset_name}_Outline", "0c0e14", rough=1.0)
        out_mat.use_backface_culling = True
        sol = obj.modifiers.new("InvertedHullOutline", type="SOLIDIFY")
        sol.thickness = vox * 0.14
        sol.offset = 1.0
        sol.use_flip_normals = True
        sol.use_rim = False
        sol.material_offset = len(obj.data.materials)
        obj.data.materials.append(out_mat)

    sheet_out = None
    if contact_sheet_path is not None:
        sheet_out = render_contact_sheet(obj, contact_sheet_path)

    for o in bpy.context.view_layer.objects:
        o.select_set(o == obj)
    bpy.context.view_layer.objects.active = obj

    obj_path = tmp_dir / f"{asset_name}.obj"
    bpy.ops.wm.obj_export(
        filepath=str(obj_path),
        export_selected_objects=True,
        export_materials=True,
        path_mode="COPY",
        forward_axis="NEGATIVE_Y",
        up_axis="Z",
    )

    fbx_out = None
    if export_fbx:
        fbx_out = out_dir / f"{asset_name}.fbx"
        bpy.ops.export_scene.fbx(
            filepath=str(fbx_out),
            use_selection=True,
            global_scale=0.28,
            apply_scale_options="FBX_SCALE_ALL",
            axis_forward="Z",
            axis_up="Y",
            path_mode="COPY",
            embed_textures=True,
            add_leaf_bones=False,
        )

    data = parse_obj_for_luau(obj_path)
    luau_path = None
    if mesh_luau_dir is not None:
        mesh_luau_dir.mkdir(parents=True, exist_ok=True)
        luau_path = mesh_luau_dir / f"{asset_name}.luau"
        luau_path.write_text(emit_luau_mesh_module(asset_name, data, asset_prefix=asset_prefix), encoding="utf-8")

    tile_tmp_path.unlink(missing_ok=True)

    tex_bytes = tex_path.read_bytes()
    return {
        "asset": asset_name,
        "scale_tier": scale_tier,
        "voxel_size": vox,
        "triangles": tris,
        "non_manifold_edges": nm,
        "boundary_edges": bd,
        "size": data["size"],
        "texture": str(tex_path),
        "sha256": hashlib.sha256(tex_bytes).hexdigest(),
        "luau": str(luau_path) if luau_path else None,
        "fbx": str(fbx_out) if fbx_out else None,
        "contact_sheet": str(sheet_out) if sheet_out else None,
    }


def _demo_shrine_gate() -> tuple:
    pal = {"stone": "464d60", "trim": "727d96", "crimson": "c83440", "gold": "f4c43e"}
    ids = {k: i + 1 for i, k in enumerate(pal)}
    xs, ys, ks, I, J, K, occ, col = make_grid((-6, 7), (-3, 4), (0, 11))
    base_l = (I >= -5) & (I <= -2) & (np.abs(J) <= 2) & (K <= 1)
    base_r = (I >= 2) & (I <= 5) & (np.abs(J) <= 2) & (K <= 1)
    pil_l = (I >= -4) & (I <= -3) & (np.abs(J) <= 1) & (K >= 1) & (K <= 7)
    pil_r = (I >= 3) & (I <= 4) & (np.abs(J) <= 1) & (K >= 1) & (K <= 7)
    lintel = (np.abs(I) <= 5) & (np.abs(J) <= 1) & (K == 7)
    roof = (np.abs(I) <= 6) & (np.abs(J) <= 2) & (K >= 8) & (K <= 9)
    crest = (np.abs(I) <= 1) & (np.abs(J) <= 1) & (K == 10)
    occ = base_l | base_r | pil_l | pil_r | lintel | roof | crest
    col[base_l | base_r] = ids["stone"]
    col[pil_l | pil_r | lintel] = ids["crimson"]
    col[roof] = ids["trim"]
    col[crest] = ids["gold"]
    return col, occ, xs, ys, ks, pal


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if "--" in raw_argv and IN_BLENDER:
        raw_argv = raw_argv[raw_argv.index("--") + 1 :]

    parser = argparse.ArgumentParser(description="Open-Ro Universal Blender Stepped-Voxel Engine")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_audit = sub.add_parser("audit-luau", help="Verify voxel-only parts and materials in Luau map files")
    p_audit.add_argument("paths", nargs="+", type=Path, help="Luau files or folders to inspect")
    p_audit.add_argument("--json", action="store_true", help="Emit JSON report")

    p_demo = sub.add_parser("demo-sheet", help="Build & render a 3-angle studio contact sheet in Blender")
    p_demo.add_argument("--out-dir", type=Path, required=True, help="Output directory for demo asset + sheet")
    p_demo.add_argument("--scale", choices=sorted(SCALE_TIERS.keys()), default="building")

    args = parser.parse_args(raw_argv)

    if args.cmd == "audit-luau":
        findings = audit_luau_files(args.paths)
        if args.json:
            print(json.dumps({"violations": len(findings), "findings": findings}, indent=2))
        else:
            print(f"voxel_audit: {len(findings)} non-voxel violation(s)")
            for f in findings[:25]:
                print(f"  {f['file']}:{f['line']} [{f['kind']}] {f['token']} :: {f['text']}")
        return 1 if findings else 0

    if args.cmd == "demo-sheet":
        if not IN_BLENDER:
            cmd = [
                "blender",
                "-b",
                "--factory-startup",
                "--python",
                str(Path(__file__).resolve()),
                "--",
                *raw_argv,
            ]
            return subprocess.run(cmd).returncode
        col, occ, xs, ys, ks, pal = _demo_shrine_gate()
        info = bake_and_export_voxel_asset(
            asset_name="DemoShrineGate",
            col_raw=col,
            occ=occ,
            xs=xs,
            ys=ys,
            ks=ks,
            palette=pal,
            out_dir=args.out_dir,
            mesh_luau_dir=args.out_dir,
            scale_tier=args.scale,
            contact_sheet_path=args.out_dir / "DemoShrineGate_sheet.png",
        )
        print(json.dumps(info, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
