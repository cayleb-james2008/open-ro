"""Blender 5.2.2 LTS Automated Retopo, Manifold Audit, Concept-Projection & AO Baker.

Converts raw Hunyuan3D / external `.glb` meshes into production Roblox assets:
  - Strips floating noise islands & repairs non-manifold geometry (`holes_fill` / Voxel Remesh for accessories)
  - Normalizes canonical Roblox orientation (-Z forward, +Y up), pivot, and stud scale
  - Enforces strict triangle budgets (<= 3,800 tris for Layer 6 accessories/hair; <= max_tris for props/weapons)
  - Unwraps Smart UVs and bakes a 1024x1024 concept-projected + curvature/AO cavity stylized albedo texture
  - Exports FileMesh version 2.00 (.mesh), .glb, .fbx, .accessory.json/.tool.json, turnaround & showcase PNGs.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import mesh_v2_io as MESH_IO  # noqa: E402

KINDS = ("prop", "weapon", "accessory", "hair", "garment", "egg", "tree")
MATERIAL_PROFILES = ("cloth", "hair", "armor", "metal", "visor")
DEFAULT_MAX_TRIS = {
    "accessory": 3800,
    "hair": 3500,
    "garment": 6500,
    "weapon": 5200,
    "egg": 5500,
    "prop": 6000,
    "tree": 7500,
}
DEFAULT_HEIGHT_STUDS = {
    "accessory": 1.65,
    "hair": 1.85,
    "garment": 3.20,
    "weapon": 4.60,
    "egg": 4.20,
    "prop": 4.00,
    "tree": 14.00,
}
DEFAULT_ATTACHMENTS = {
    "accessory": "HatAttachment",
    "hair": "HairAttachment",
    "garment": "BodyFrontAttachment",
    "weapon": "RightGripAttachment",
}


def _strip_floating_islands(bm: Any, keep_min_ratio: float = 0.08) -> None:
    """Keep largest connected shell plus any secondary shell >= keep_min_ratio of faces."""
    verts = list(bm.verts)
    if not verts:
        return
    visited: set[int] = set()
    components: list[set[int]] = []
    for v in verts:
        if v.index in visited:
            continue
        comp: set[int] = set()
        q = deque([v])
        visited.add(v.index)
        while q:
            cur = q.popleft()
            comp.add(cur.index)
            for e in cur.link_edges:
                nb = e.other_vert(cur)
                if nb.index not in visited:
                    visited.add(nb.index)
                    q.append(nb)
        components.append(comp)

    if len(components) <= 1:
        return
    components.sort(key=len, reverse=True)
    largest = len(components[0])
    keep_verts: set[int] = set(components[0])
    for comp in components[1:]:
        if len(comp) >= max(32, int(largest * keep_min_ratio)):
            keep_verts.update(comp)
    for v in list(bm.verts):
        if v.index not in keep_verts:
            bm.verts.remove(v)


def _count_quantized_manifold(obj: Any) -> tuple[int, int]:
    """Count boundary and non-manifold edges using 1e-4 quantized spatial positions (matches Open-Ro Rust audit)."""
    me = obj.data
    me.calc_loop_triangles()
    pos_to_id: dict[tuple[int, int, int], int] = {}
    v_id = [0] * len(me.vertices)
    nxt = 0
    for i, v in enumerate(me.vertices):
        key = (int(round(v.co.x * 10_000.0)), int(round(v.co.y * 10_000.0)), int(round(v.co.z * 10_000.0)))
        tid = pos_to_id.get(key)
        if tid is None:
            tid = nxt
            pos_to_id[key] = tid
            nxt += 1
        v_id[i] = tid
    counts: dict[tuple[int, int], int] = {}
    for lt in me.loop_triangles:
        ta, tb, tc = v_id[lt.vertices[0]], v_id[lt.vertices[1]], v_id[lt.vertices[2]]
        for a, b in ((ta, tb), (tb, tc), (tc, ta)):
            e = (a, b) if a < b else (b, a)
            counts[e] = counts.get(e, 0) + 1
    boundary = sum(1 for c in counts.values() if c == 1)
    non_manifold = sum(1 for c in counts.values() if c > 2)
    return boundary, non_manifold


def _ensure_watertight_accessory(obj: Any) -> tuple[int, int]:
    """Repair boundary/non-manifold edges via bmesh holes_fill and Voxel Remesh fallback if needed."""
    import bmesh
    import bpy

    b_cnt, nm_cnt = _count_quantized_manifold(obj)
    if b_cnt == 0 and nm_cnt == 0:
        return b_cnt, nm_cnt

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.001)
    open_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    if open_edges:
        try:
            bmesh.ops.holes_fill(bm, edges=open_edges, sides=16)
        except Exception:
            pass
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()

    b_cnt, nm_cnt = _count_quantized_manifold(obj)
    if b_cnt == 0 and nm_cnt == 0:
        return b_cnt, nm_cnt

    # Strict manifold guarantee via Voxel Remesh for accessories
    from mathutils import Vector

    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    max_dim = max(
        max(p.x for p in pts) - min(p.x for p in pts),
        max(p.y for p in pts) - min(p.y for p in pts),
        max(p.z for p in pts) - min(p.z for p in pts),
        0.5,
    )
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    rem = obj.modifiers.new("OpenRoManifoldRemesh", "REMESH")
    rem.mode = "VOXEL"
    rem.voxel_size = max(0.015, max_dim / 52.0)
    rem.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier=rem.name)
    return _count_quantized_manifold(obj)


def _prepare_concept_plate(concept_png: Path | None) -> np.ndarray | None:
    """Load concept image, flood-remove studio background, peel outer ink outline, and dilate pigment."""
    if concept_png is None or not concept_png.exists():
        return None
    import bpy

    img = bpy.data.images.load(str(concept_png), check_existing=False)
    w, h = int(img.size[0]), int(img.size[1])
    px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :]
    bpy.data.images.remove(img)

    # Downsample to 512x512 first for fast border flood-fill + crisp high-res projection
    tw, th = 512, 512
    iy = np.clip(np.linspace(0, h - 1, th).astype(np.int32), 0, h - 1)
    ix = np.clip(np.linspace(0, w - 1, tw).astype(np.int32), 0, w - 1)
    spx = px[iy[:, None], ix[None, :]]
    rgb = np.clip(spx[..., :3], 0.0, 1.0)
    alpha = spx[..., 3]

    if float(np.mean(alpha < 0.92)) > 0.05:
        fg = alpha > 0.58
    else:
        # Connected exterior flood-fill for white/light studio backgrounds (preserves interior white highlights)
        c_max = np.max(rgb, axis=2)
        c_min = np.min(rgb, axis=2)
        bg_cand = (c_min > 0.85) & ((c_max - c_min) < 0.16)
        visited = np.zeros((th, tw), dtype=bool)
        q: deque[tuple[int, int]] = deque()
        for sy in range(th):
            for sx in (0, tw - 1):
                if bg_cand[sy, sx] and not visited[sy, sx]:
                    visited[sy, sx] = True
                    q.append((sy, sx))
        for sx in range(tw):
            for sy in (0, th - 1):
                if bg_cand[sy, sx] and not visited[sy, sx]:
                    visited[sy, sx] = True
                    q.append((sy, sx))
        while q:
            cy, cx = q.popleft()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < th and 0 <= nx < tw and not visited[ny, nx] and bg_cand[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))
        fg = ~visited

    # Also mask enclosed pure-white sky pockets trapped between branches/loops
    fg &= ~((np.min(rgb, axis=2) > 0.945) & ((np.max(rgb, axis=2) - np.min(rgb, axis=2)) < 0.045))

    # Erode 3px along outer silhouette so comic outlines don't streak along 3D side faces
    for _ in range(3):
        eroded = fg.copy()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            eroded &= np.roll(np.roll(fg, dy, axis=0), dx, axis=1)
        if np.any(eroded):
            fg = eroded

    ys, xs = np.where(fg)
    if len(xs) == 0 or len(ys) == 0:
        return None

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    crop_rgb = rgb[y0:y1, x0:x1].copy()
    crop_fg = fg[y0:y1, x0:x1].copy()

    iy2 = np.clip(np.linspace(0, crop_rgb.shape[0] - 1, th).astype(np.int32), 0, crop_rgb.shape[0] - 1)
    ix2 = np.clip(np.linspace(0, crop_rgb.shape[1] - 1, tw).astype(np.int32), 0, crop_rgb.shape[1] - 1)
    buf = crop_rgb[iy2[:, None], ix2[None, :]]
    mask = crop_fg[iy2[:, None], ix2[None, :]]

    for _ in range(36):
        empty = ~mask
        if not np.any(empty):
            break
        acc = np.zeros_like(buf)
        cnt = np.zeros((th, tw, 1), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            sb = np.roll(np.roll(buf, dy, axis=0), dx, axis=1)
            sm = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
            m_f = sm[..., None].astype(np.float32)
            acc += sb * m_f
            cnt += m_f
        fill = empty & (cnt[..., 0] > 0)
        buf[fill] = acc[fill] / cnt[fill]
        mask[fill] = True
    return np.clip(buf, 0.0, 1.0)


def _compute_vertex_cavity(me: Any) -> np.ndarray:
    """Compute gentle curvature + upward light shading in [0.84, 1.06]."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    cav = np.ones(len(bm.verts), dtype=np.float32)
    for i, v in enumerate(bm.verts):
        angles = []
        for e in v.link_edges:
            if len(e.link_faces) == 2:
                try:
                    angles.append(e.calc_face_angle_signed(0.0))
                except Exception:
                    pass
        mean_ang = float(sum(angles) / len(angles)) if angles else 0.0
        ridge_boost = max(-0.10, min(0.06, mean_ang * 0.16))
        top_bias = float(v.normal.z) * 0.04
        cav[i] = max(0.84, min(1.06, 0.98 + ridge_boost + top_bias))
    bm.free()
    return cav


def _infer_material_profile(kind: str, material_profile: str | None) -> str:
    if material_profile and material_profile in MATERIAL_PROFILES:
        return material_profile
    if kind == "hair":
        return "hair"
    if kind == "weapon":
        return "armor"
    return "cloth"


def _apply_gentle_surface_smooth(obj: Any, profile: str) -> None:
    """Smooth high-frequency decimation ripples so armor/hair shade cleanly without foil facets."""
    import bpy

    mod = obj.modifiers.new("OpenRoGentleSmooth", "SMOOTH")
    mod.factor = 0.22 if profile in ("hair", "metal") else 0.34
    mod.iterations = 1 if profile in ("hair", "metal") else 2
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)


def _assign_triplanar_bmesh_uvs(me: Any) -> None:
    """Assign clean non-overlapping 6-chart triplanar UVs directly via bmesh (zero bpy.ops Edit mode bugs)."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    cos = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    lo = cos.min(axis=0)
    span = np.maximum(cos.max(axis=0) - lo, 1e-4)

    uv_layer = bm.loops.layers.uv.verify()
    tile_w = 1.0 / 3.0
    tile_h = 0.5
    pad = 0.03

    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        if ay >= ax and ay >= az:
            col, row = (0, 0) if n.y <= 0.0 else (1, 0)  # front -Y, back +Y
        elif ax >= ay and ax >= az:
            col, row = (2, 0) if n.x < 0.0 else (0, 1)   # left -X, right +X
        else:
            col, row = (1, 1) if n.z >= 0.0 else (2, 1)  # top +Z, bottom -Z

        for loop in f.loops:
            v = loop.vert.co
            nx = float((v.x - lo[0]) / span[0])
            ny = float((v.y - lo[1]) / span[1])
            nz = float((v.z - lo[2]) / span[2])
            if ay >= ax and ay >= az:
                lu, lv = nx, nz
            elif ax >= ay and ax >= az:
                lu, lv = ny, nz
            else:
                lu, lv = nx, ny
            u = (col + pad + max(0.0, min(1.0, lu)) * (1.0 - 2.0 * pad)) * tile_w
            v_uv = (row + pad + max(0.0, min(1.0, lv)) * (1.0 - 2.0 * pad)) * tile_h
            loop[uv_layer].uv = (u, v_uv)

    bm.to_mesh(me)
    bm.free()
    me.update()


def _bake_concept_ao_texture(
    obj: Any,
    concept_png: Path | None,
    out_tex_path: Path,
    *,
    concept_back_png: Path | None = None,
    size: int = 1024,
    fallback_hex: str = "#3a4d7a",
) -> Path:
    """Bake a 1024x1024 dual-sided (front -Y / back +Y) concept-projected + AO albedo map."""
    import openro_blender_core as B

    me = obj.data
    _assign_triplanar_bmesh_uvs(me)

    me.calc_loop_triangles()
    uv_obj = me.uv_layers.active or me.uv_layers[0]
    uv_data = uv_obj.data
    verts = me.vertices
    cos = np.array([[v.co.x, v.co.y, v.co.z] for v in verts], dtype=np.float32)
    lo = cos.min(axis=0)
    span = np.maximum(cos.max(axis=0) - lo, 1e-4)
    ny_pos = np.clip((cos[:, 1] - lo[1]) / span[1], 0.0, 1.0)
    w_back_v = np.clip((ny_pos - 0.42) / 0.16, 0.0, 1.0)

    cav = _compute_vertex_cavity(me)

    front_plate = _prepare_concept_plate(concept_png)
    back_plate = _prepare_concept_plate(concept_back_png)
    v_nx = np.clip((cos[:, 0] - lo[0]) / span[0], 0.0, 1.0)
    v_nz = np.clip(1.0 - (cos[:, 2] - lo[2]) / span[2], 0.0, 1.0)
    base_c = B.hex_to_rgb01(fallback_hex)

    def _sample_dual(nx_arr: np.ndarray, nz_arr: np.ndarray, wb_arr: np.ndarray) -> np.ndarray:
        if front_plate is None and back_plate is None:
            return np.broadcast_to(base_c, (len(nx_arr), 3)).copy()
        f_col = None
        if front_plate is not None:
            fh, fw, _ = front_plate.shape
            fx = np.clip(np.round(nx_arr * (fw - 1)).astype(np.int32), 0, fw - 1)
            fz = np.clip(np.round(nz_arr * (fh - 1)).astype(np.int32), 0, fh - 1)
            f_col = front_plate[fz, fx]
        b_col = f_col
        if back_plate is not None:
            bh, bw, _ = back_plate.shape
            # Orthographic back image has viewer-left (+X) to viewer-right (-X)
            bx = np.clip(np.round((1.0 - nx_arr) * (bw - 1)).astype(np.int32), 0, bw - 1)
            bz = np.clip(np.round(nz_arr * (bh - 1)).astype(np.int32), 0, bh - 1)
            b_col = back_plate[bz, bx]
        if f_col is None:
            f_col = b_col
        assert f_col is not None and b_col is not None
        wb = wb_arr[:, None]
        return f_col * (1.0 - wb) + b_col * wb

    tex = np.zeros((size, size, 3), dtype=np.float32)
    cov = np.zeros((size, size), dtype=bool)
    fmax = float(size - 1)

    for lt in me.loop_triangles:
        vi0, vi1, vi2 = lt.vertices[0], lt.vertices[1], lt.vertices[2]
        li0, li1, li2 = lt.loops[0], lt.loops[1], lt.loops[2]
        u0_raw, v0_raw = float(uv_data[li0].uv[0]), float(uv_data[li0].uv[1])
        u1_raw, v1_raw = float(uv_data[li1].uv[0]), float(uv_data[li1].uv[1])
        u2_raw, v2_raw = float(uv_data[li2].uv[0]), float(uv_data[li2].uv[1])
        if not all(math.isfinite(x) for x in (u0_raw, v0_raw, u1_raw, v1_raw, u2_raw, v2_raw)):
            continue
        u0, v0 = max(0.0, min(1.0, u0_raw)) * fmax, (1.0 - max(0.0, min(1.0, v0_raw))) * fmax
        u1, v1 = max(0.0, min(1.0, u1_raw)) * fmax, (1.0 - max(0.0, min(1.0, v1_raw))) * fmax
        u2, v2 = max(0.0, min(1.0, u2_raw)) * fmax, (1.0 - max(0.0, min(1.0, v2_raw))) * fmax

        area = (u1 - u0) * (v2 - v0) - (u2 - u0) * (v1 - v0)
        if not math.isfinite(area) or abs(area) < 1e-3:
            for tx_i, ty_i, vi_k in ((int(round(u0)), int(round(v0)), vi0), (int(round(u1)), int(round(v1)), vi1), (int(round(u2)), int(round(v2)), vi2)):
                tx_i = max(0, min(size - 1, tx_i))
                ty_i = max(0, min(size - 1, ty_i))
                c_pt = _sample_dual(
                    np.array([v_nx[vi_k]], dtype=np.float32),
                    np.array([v_nz[vi_k]], dtype=np.float32),
                    np.array([w_back_v[vi_k]], dtype=np.float32),
                )[0]
                tex[ty_i, tx_i] = np.clip(c_pt * cav[vi_k], 0.0, 1.0)
                cov[ty_i, tx_i] = True
            continue
        x0 = max(0, int(math.floor(min(u0, u1, u2))))
        x1 = min(size - 1, int(math.ceil(max(u0, u1, u2))))
        y0 = max(0, int(math.floor(min(v0, v1, v2))))
        y1 = min(size - 1, int(math.ceil(max(v0, v1, v2))))
        if x1 < x0 or y1 < y0:
            continue

        xs = np.arange(x0, x1 + 1, dtype=np.float32)[None, :]
        ys = np.arange(y0, y1 + 1, dtype=np.float32)[:, None]
        w0 = ((u1 - xs) * (v2 - ys) - (u2 - xs) * (v1 - ys)) / area
        w1 = ((u2 - xs) * (v0 - ys) - (u0 - xs) * (v2 - ys)) / area
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.04) & (w1 >= -0.04) & (w2 >= -0.04)
        if not np.any(inside):
            continue

        w0c = np.clip(w0[inside], 0.0, 1.0)
        w1c = np.clip(w1[inside], 0.0, 1.0)
        w2c = np.clip(w2[inside], 0.0, 1.0)
        wsum = np.maximum(w0c + w1c + w2c, 1e-5)
        w0c /= wsum
        w1c /= wsum
        w2c /= wsum
        cav_in = (w0c * cav[vi0] + w1c * cav[vi1] + w2c * cav[vi2])[:, None]
        nx_in = w0c * v_nx[vi0] + w1c * v_nx[vi1] + w2c * v_nx[vi2]
        nz_in = w0c * v_nz[vi0] + w1c * v_nz[vi1] + w2c * v_nz[vi2]
        wb_in = w0c * w_back_v[vi0] + w1c * w_back_v[vi1] + w2c * w_back_v[vi2]
        rgb_in = _sample_dual(nx_in, nz_in, wb_in) * cav_in
        patch_tex = tex[y0 : y1 + 1, x0 : x1 + 1]
        patch_cov = cov[y0 : y1 + 1, x0 : x1 + 1]
        patch_tex[inside] = np.clip(rgb_in, 0.0, 1.0)
        patch_cov[inside] = True

    # 8-pass seam bleed so filtered mipmaps never sample black gutters
    for _ in range(8):
        empty = ~cov
        if not np.any(empty):
            break
        acc = np.zeros_like(tex)
        cnt = np.zeros((size, size, 1), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            st = np.roll(np.roll(tex, dy, axis=0), dx, axis=1)
            sc = np.roll(np.roll(cov, dy, axis=0), dx, axis=1)
            mf = sc[..., None].astype(np.float32)
            acc += st * mf
            cnt += mf
        fill = empty & (cnt[..., 0] > 0)
        tex[fill] = acc[fill] / cnt[fill]
        cov[fill] = True

    if not np.all(cov):
        tex[~cov] = B.hex_to_rgb01(fallback_hex)

    return B.save_rgba_png(tex, out_tex_path)


def _make_plinth_cyl(
    bmesh: Any,
    bpy: Any,
    name: str,
    radius1: float,
    radius2: float,
    depth: float,
    z_center: float,
    mat: Any,
    segments: int = 24,
) -> Any:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=True,
        segments=segments,
        radius1=radius1,
        radius2=radius2,
        depth=depth,
    )
    for v in bm.verts:
        v.co.z += z_center
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def _build_render_only_plinth(
    B: Any, bmesh: Any, bpy: Any, *, min_z: float, span_xy: float, cur_h: float
) -> list[Any]:
    """Build non-exported RenderOnly_ obsidian/gold/cyan showcase pedestal under the asset."""
    r = max(1.10, min(2.6, max(span_xy * 0.78, cur_h * 0.36)))
    mat_obs = B.make_cel_material("RenderOnly_Obsidian", "#1A2238", finish="metal")
    mat_slate = B.make_cel_material("RenderOnly_SlateStep", "#24304E", finish="matte")
    mat_gold = B.make_cel_material("RenderOnly_GoldRim", "#F2BD39", finish="metal")
    mat_cyan = B.make_cel_material("RenderOnly_CyanSeal", "#3FE6FF", finish="matte", emission_strength=2.4)
    return [
        _make_plinth_cyl(bmesh, bpy, "RenderOnly_PlinthFoot", r * 1.15, r * 1.05, 0.14, min_z - 0.24, mat_slate, 8),
        _make_plinth_cyl(bmesh, bpy, "RenderOnly_PlinthBase", r, r * 0.90, 0.20, min_z - 0.12, mat_obs, 16),
        _make_plinth_cyl(bmesh, bpy, "RenderOnly_PlinthGold", r * 0.93, r * 0.93, 0.06, min_z - 0.04, mat_gold, 24),
        _make_plinth_cyl(bmesh, bpy, "RenderOnly_PlinthSeal", r * 0.74, r * 0.74, 0.045, min_z - 0.015, mat_cyan, 24),
    ]


def _polish_studio_sheet(bpy: Any, png_path: Path, *, cols: int = 3) -> None:
    """Composite crisp studio radial vignette, blueprint grid, dividers, and gold brackets via numpy + bpy."""
    if not png_path.exists():
        return
    im = bpy.data.images.load(str(png_path), check_existing=False)
    w, h = im.size[0], im.size[1]
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    rgba = buf.reshape(h, w, 4).copy()

    cell_w = max(1, w // max(1, cols))
    ys = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xs_cell = np.linspace(-1.0, 1.0, cell_w, dtype=np.float32)[None, :]
    xs = np.tile(xs_cell, (1, max(1, cols)))
    if xs.shape[1] < w:
        xs = np.pad(xs, ((0, 0), (0, w - xs.shape[1])), mode="edge")
    xs = xs[:, :w]
    rad = np.sqrt(xs * xs + ys * ys)
    glow = np.clip(1.0 - rad * 0.78, 0.0, 1.0)
    step_px = 32 if cols > 1 else 40
    grid_line = (((np.arange(h) % step_px) == 0)[:, None]) | (((np.arange(w) % step_px) == 0)[None, :])

    has_alpha = float(np.min(rgba[:, :, 3])) < 0.99
    if has_alpha:
        bg = np.empty((h, w, 3), dtype=np.float32)
        bg[:, :, 0] = 0.075 + glow * 0.055
        bg[:, :, 1] = 0.090 + glow * 0.085
        bg[:, :, 2] = 0.140 + glow * 0.165
        bg[grid_line, 0] += 0.038
        bg[grid_line, 1] += 0.056
        bg[grid_line, 2] += 0.095
        alpha = rgba[:, :, 3:4]
        rgba[:, :, :3] = rgba[:, :, :3] * alpha + bg * (1.0 - alpha)
        rgba[:, :, 3] = 1.0
    else:
        bg_dist = np.abs(rgba[:, :, 0] - 0.075) + np.abs(rgba[:, :, 1] - 0.09) + np.abs(rgba[:, :, 2] - 0.14)
        bg_mask = bg_dist < 0.03
        gline = bg_mask & grid_line
        rgba[bg_mask, 0] += glow[bg_mask] * 0.055
        rgba[bg_mask, 1] += glow[bg_mask] * 0.085
        rgba[bg_mask, 2] += glow[bg_mask] * 0.165
        rgba[gline, 0] += 0.038
        rgba[gline, 1] += 0.056
        rgba[gline, 2] += 0.095

    line_col = np.array([0.24, 0.34, 0.52, 1.0], dtype=np.float32)
    gold_col = np.array([0.92, 0.74, 0.28, 1.0], dtype=np.float32)
    rgba[:2, :] = line_col
    rgba[-2:, :] = line_col
    rgba[:, :2] = line_col
    rgba[:, -2:] = line_col
    for idx in range(max(1, cols)):
        x0 = idx * cell_w
        if idx > 0 and x0 + 1 < w:
            rgba[:, x0 - 1 : x0 + 1] = line_col
        for bx in (x0 + 14, min(w - 30, x0 + cell_w - 30)):
            rgba[14:16, bx : bx + 16] = gold_col
            rgba[h - 16 : h - 14, bx : bx + 16] = gold_col
        for vx in (x0 + 14, min(w - 16, x0 + cell_w - 16)):
            rgba[14:30, vx : vx + 2] = gold_col
            rgba[h - 30 : h - 14, vx : vx + 2] = gold_col

    np.clip(rgba, 0.0, 1.0, out=rgba)
    im.pixels.foreach_set(rgba.ravel())
    im.filepath_raw = str(png_path)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)


def _save_blender_image(img: Any, dst_path: Path) -> Path:
    """Save an internal/packed Blender image cleanly as an uncompressed RGBA PNG."""
    import bpy

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    w, h = int(img.size[0]), int(img.size[1])
    if w <= 0 or h <= 0:
        raise RuntimeError(f"Empty Blender image {img.name}")
    copy = bpy.data.images.new(f"export_{img.name}", width=w, height=h, alpha=True)
    copy.pixels.foreach_set(img.pixels[:])
    copy.filepath_raw = str(dst_path)
    copy.file_format = "PNG"
    copy.save()
    bpy.data.images.remove(copy)
    return dst_path


def _extract_native_pbr_maps(obj: Any, tex_dir: Path, name: str) -> dict[str, Path]:
    """Inspect imported Principled BSDF materials for native multi-view PBR maps (Albedo/ORM/Roughness/Metallic/Normal)."""
    maps: dict[str, Path] = {}
    for mat in obj.data.materials:
        if mat is None or not getattr(mat, "use_nodes", False) or mat.node_tree is None:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue

        def _trace_tex_and_chan(sock: Any, depth: int = 0) -> tuple[Any, str | None]:
            if sock is None or not sock.is_linked or depth > 5:
                return None, None
            link = sock.links[0]
            src_node = link.from_node
            chan = link.from_socket.name if src_node.type in ("SEPARATE_COLOR", "SEPARATE_RGB") else None
            if src_node.type == "TEX_IMAGE" and getattr(src_node, "image", None) is not None:
                return src_node.image, None
            for inp in src_node.inputs:
                res_img, res_ch = _trace_tex_and_chan(inp, depth + 1)
                if res_img is not None:
                    return res_img, (chan or res_ch)
            return None, None

        alb_img, _ = _trace_tex_and_chan(bsdf.inputs.get("Base Color"))
        if alb_img is not None and "albedo" not in maps:
            maps["albedo"] = _save_blender_image(alb_img, tex_dir / f"{name}_albedo.png")

        r_img, r_chan = _trace_tex_and_chan(bsdf.inputs.get("Roughness"))
        m_img, m_chan = _trace_tex_and_chan(bsdf.inputs.get("Metallic"))
        if r_img is not None and (r_img == m_img or r_chan in ("Green", "G") or m_chan in ("Blue", "B")):
            if "orm" not in maps:
                maps["orm"] = _save_blender_image(r_img, tex_dir / f"{name}_orm.png")
        else:
            if r_img is not None and "roughness" not in maps:
                maps["roughness"] = _save_blender_image(r_img, tex_dir / f"{name}_roughness.png")
            if m_img is not None and "metallic" not in maps:
                maps["metallic"] = _save_blender_image(m_img, tex_dir / f"{name}_metallic.png")

        n_img, _ = _trace_tex_and_chan(bsdf.inputs.get("Normal"))
        if n_img is not None and "normal" not in maps:
            maps["normal"] = _save_blender_image(n_img, tex_dir / f"{name}_normal.png")
    return maps


def _clamp_profile_bounds(profile: str) -> tuple[tuple[float, float], tuple[float, float], float]:
    """Return ((r_min, r_max), (m_min, m_max), specular_ior_level) for stylized PBR shading."""
    if profile == "cloth":
        return (0.68, 0.90), (0.0, 0.04), 0.12
    if profile == "hair":
        return (0.56, 0.78), (0.0, 0.04), 0.18
    if profile == "armor":
        return (0.34, 0.56), (0.06, 0.55), 0.34
    if profile == "metal":
        return (0.26, 0.44), (0.45, 0.72), 0.45
    if profile == "visor":
        return (0.18, 0.62), (0.04, 0.25), 0.36
    return (0.62, 0.86), (0.0, 0.06), 0.16


def _add_map_range(nt: Any, src_socket: Any, dst_socket: Any, to_min: float, to_max: float, x: float, y: float) -> None:
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.location = (x, y)
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = float(to_min)
    mr.inputs["To Max"].default_value = float(to_max)
    nt.links.new(src_socket, mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], dst_socket)


def _bake_stylized_orm_map(
    albedo_path: Path, profile: str, tex_dir: Path, name: str
) -> tuple[Path | None, Path | None]:
    """Generate clean 1024px ORM (and optional visor emission) driven by 1024px albedo pigments."""
    if profile not in ("armor", "visor"):
        return None, None

    import bpy
    import openro_blender_core as B

    img = bpy.data.images.load(str(albedo_path), check_existing=False)
    w, h = int(img.size[0]), int(img.size[1])
    arr = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))[::-1, :, :3]
    bpy.data.images.remove(img)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]

    if profile == "armor":
        # Clean satin pearl/silver plate (R=0.44, M=0.10), warm gold trim (R=0.34, M=0.52), gem accents (R=0.24, M=0.06)
        warm_gold = (r > 0.42) & (b < 0.36) & ((r - b) > 0.18) & ((g - b) > 0.08)
        crimson_gem = (r > 0.38) & (g < 0.24) & (b < 0.28)
        rough = np.full((h, w), 0.44, dtype=np.float32)
        metal = np.full((h, w), 0.10, dtype=np.float32)
        rough[warm_gold] = 0.34
        metal[warm_gold] = 0.52
        rough[crimson_gem] = 0.24
        metal[crimson_gem] = 0.06
        orm = np.stack([np.ones((h, w), dtype=np.float32), rough, metal], axis=-1)
        orm_path = B.save_rgba_png(np.clip(orm, 0.0, 1.0), tex_dir / f"{name}_orm.png")
        return orm_path, None

    # profile == "visor"
    cyan_lens = (b > 0.42) & (g > 0.34) & (r < 0.36)
    rough = np.where(cyan_lens, 0.18, 0.56).astype(np.float32)
    metal = np.where(cyan_lens, 0.05, 0.18).astype(np.float32)
    orm = np.stack([np.ones((h, w), dtype=np.float32), rough, metal], axis=-1)
    orm_path = B.save_rgba_png(np.clip(orm, 0.0, 1.0), tex_dir / f"{name}_orm.png")
    em = np.zeros_like(arr)
    em[cyan_lens] = arr[cyan_lens] * 0.55
    em_path = B.save_rgba_png(np.clip(em, 0.0, 1.0), tex_dir / f"{name}_emission.png")
    return orm_path, em_path


def _build_stylized_pbr_material(name: str, albedo_path: Path, profile: str, tex_dir: Path) -> tuple[Any, dict[str, Path]]:
    """Create crisp stylized Roblox anime Principled BSDF material without harsh mirror foil."""
    import bpy
    import openro_blender_core as B

    orm_path, em_path = _bake_stylized_orm_map(albedo_path, profile, tex_dir, name)
    r_bounds, m_bounds, spec_lvl = _clamp_profile_bounds(profile)
    maps: dict[str, Path] = {"albedo": albedo_path}
    if orm_path is not None:
        maps["orm"] = orm_path
    if em_path is not None:
        maps["emission"] = em_path

    mat = bpy.data.materials.new(name=f"{name}_StylizedPBRMat")
    nt = B.ensure_nodes(mat)
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec_lvl

    alb_tex = nt.nodes.new("ShaderNodeTexImage")
    alb_tex.location = (-320, 220)
    alb_img = bpy.data.images.load(str(albedo_path), check_existing=False)
    alb_img.colorspace_settings.name = "sRGB"
    alb_tex.image = alb_img
    nt.links.new(alb_tex.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path is not None:
        orm_tex = nt.nodes.new("ShaderNodeTexImage")
        orm_tex.location = (-320, -40)
        orm_img = bpy.data.images.load(str(orm_path), check_existing=False)
        orm_img.colorspace_settings.name = "Non-Color"
        orm_tex.image = orm_img
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-20, -40)
        nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5 * (r_bounds[0] + r_bounds[1])
        bsdf.inputs["Metallic"].default_value = 0.5 * (m_bounds[0] + m_bounds[1])

    if em_path is not None and "Emission Color" in bsdf.inputs:
        em_tex = nt.nodes.new("ShaderNodeTexImage")
        em_tex.location = (-320, -300)
        em_img = bpy.data.images.load(str(em_path), check_existing=False)
        em_img.colorspace_settings.name = "sRGB"
        em_tex.image = em_img
        nt.links.new(em_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 0.85

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mat["openro_studio_pbr"] = True
    mat["openro_material_profile"] = profile
    mat["cel_use_tex"] = True
    mat["cel_tex_name"] = alb_img.name
    return mat, maps


def _build_native_pbr_material(name: str, pbr_maps: dict[str, Path], finish: str = "cloth") -> Any:
    """Create a clamped Studio Principled BSDF material driven by native PBR maps."""
    import bpy
    import openro_blender_core as B

    mat = bpy.data.materials.new(name=f"{name}_NativePBRMat")
    nt = B.ensure_nodes(mat)
    nt.nodes.clear()

    r_bounds, m_bounds, spec_lvl = _clamp_profile_bounds(finish)

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (280, 0)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec_lvl

    def _load_tex(path: Path, colorspace: str, y: float) -> Any:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.location = (-360, y)
        img = bpy.data.images.load(str(path), check_existing=False)
        img.colorspace_settings.name = colorspace
        tex.image = img
        return tex

    alb_tex = _load_tex(pbr_maps["albedo"], "sRGB", 260)
    nt.links.new(alb_tex.outputs["Color"], bsdf.inputs["Base Color"])

    if "orm" in pbr_maps:
        orm_tex = _load_tex(pbr_maps["orm"], "Non-Color", -20)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-120, -20)
        nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
        _add_map_range(nt, sep.outputs["Green"], bsdf.inputs["Roughness"], r_bounds[0], r_bounds[1], 80, 20)
        _add_map_range(nt, sep.outputs["Blue"], bsdf.inputs["Metallic"], m_bounds[0], m_bounds[1], 80, -140)
    else:
        if "roughness" in pbr_maps:
            r_tex = _load_tex(pbr_maps["roughness"], "Non-Color", 20)
            _add_map_range(nt, r_tex.outputs["Color"], bsdf.inputs["Roughness"], r_bounds[0], r_bounds[1], 80, 20)
        else:
            bsdf.inputs["Roughness"].default_value = 0.5 * (r_bounds[0] + r_bounds[1])

        if "metallic" in pbr_maps:
            m_tex = _load_tex(pbr_maps["metallic"], "Non-Color", -200)
            _add_map_range(nt, m_tex.outputs["Color"], bsdf.inputs["Metallic"], m_bounds[0], m_bounds[1], 80, -180)
        else:
            bsdf.inputs["Metallic"].default_value = m_bounds[0]

    if "normal" in pbr_maps and "Normal" in bsdf.inputs:
        n_tex = _load_tex(pbr_maps["normal"], "Non-Color", -360)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (20, -360)
        nt.links.new(n_tex.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mat["openro_studio_pbr"] = True
    mat["openro_material_profile"] = finish
    mat["cel_use_tex"] = True
    mat["cel_tex_name"] = alb_tex.image.name
    return mat


def _fill_boundary_holes_uv_safe(obj: Any) -> tuple[int, int]:
    """Close small pinholes via bmesh holes_fill without running destructive Voxel Remesh."""
    import bmesh

    b_cnt, nm_cnt = _count_quantized_manifold(obj)
    if b_cnt == 0 and nm_cnt == 0:
        return b_cnt, nm_cnt
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0005)
    open_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    if open_edges:
        try:
            bmesh.ops.holes_fill(bm, edges=open_edges, sides=16)
        except Exception:
            pass
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()
    return _count_quantized_manifold(obj)


def retopo_and_bake(
    *,
    input_glb: Path,
    name: str,
    kind: str,
    out_dir: Path,
    concept_png: Path | None = None,
    concept_back_png: Path | None = None,
    material_profile: str | None = None,
    max_tris: int | None = None,
    target_height_studs: float | None = None,
    attachment: str | None = None,
    flip_front: bool = False,
    preserve_pbr: bool | None = None,
    skip_render: bool = False,
) -> dict[str, Any]:
    import bmesh
    import bpy
    from mathutils import Vector
    import openro_blender_core as B

    if kind not in KINDS:
        raise ValueError(f"Unsupported kind {kind!r}; expected {KINDS}")
    profile = _infer_material_profile(kind, material_profile)

    input_glb = Path(input_glb).resolve()
    if not input_glb.is_file():
        raise FileNotFoundError(f"Input GLB not found: {input_glb}")

    eff_max_tris = int(max_tris or DEFAULT_MAX_TRIS.get(kind, 5500))
    if kind in ("accessory", "hair"):
        eff_max_tris = min(eff_max_tris, 3800)
    target_h = float(target_height_studs or DEFAULT_HEIGHT_STUDS.get(kind, 4.0))

    out_dir = Path(out_dir).resolve()
    tex_dir = out_dir / "textures"
    mesh_dir = out_dir / "meshes"
    qa_dir = out_dir / "qa"
    for d in (out_dir, tex_dir, mesh_dir, qa_dir):
        d.mkdir(parents=True, exist_ok=True)

    B.reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(input_glb))
    imported = [ob for ob in bpy.data.objects if ob.type == "MESH" and len(ob.data.vertices) > 0]
    if not imported:
        raise RuntimeError(f"No mesh objects found in {input_glb}")

    obj = B.join_objects(imported, name)
    pbr_maps = _extract_native_pbr_maps(obj, tex_dir, name)
    has_uvs = len(obj.data.uv_layers) > 0
    if preserve_pbr is None:
        use_native_pbr = bool("albedo" in pbr_maps and has_uvs)
    else:
        use_native_pbr = bool(preserve_pbr and "albedo" in pbr_maps and has_uvs)

    if flip_front:
        obj.rotation_euler = (0.0, 0.0, math.pi)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # 1. Clean tiny disconnected islands & degenerate faces
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0005)
    _strip_floating_islands(bm, keep_min_ratio=0.04 if use_native_pbr else 0.08)
    for v in list(bm.verts):
        if not v.link_faces:
            bm.verts.remove(v)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    for f in list(bm.faces):
        if f.calc_area() <= 1e-8:
            bm.faces.remove(f)
    if boundary_edges_init := sum(1 for e in bm.edges if len(e.link_faces) == 1) <= 20:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()

    # 2. Repair manifold gently first to preserve sharp anime spikes/trim; Voxel Remesh only if severely torn
    boundary_edges, non_manifold_edges = _count_quantized_manifold(obj)
    if kind in ("accessory", "hair") and (boundary_edges > 0 or non_manifold_edges > 0):
        boundary_edges, non_manifold_edges = _fill_boundary_holes_uv_safe(obj)
        if not use_native_pbr and (boundary_edges > 64 or non_manifold_edges > 64):
            boundary_edges, non_manifold_edges = _ensure_watertight_accessory(obj)

    # 3. Decimate to Roblox budget (preserve UV boundaries in native PBR mode!)
    for _ in range(3):
        obj.data.calc_loop_triangles()
        cur_tris = len(obj.data.loop_triangles)
        if cur_tris <= eff_max_tris:
            break
        ratio = max(0.001, (eff_max_tris * 0.90) / float(cur_tris))
        mod = obj.modifiers.new("OpenRoRetopoDecimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        if use_native_pbr and hasattr(mod, "delimit"):
            mod.delimit = {"UV"}
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.modifier_apply(modifier=mod.name)

    # Final triangulation + zero-area cleanup + smooth shading
    bm2 = bmesh.new()
    bm2.from_mesh(obj.data)
    bmesh.ops.triangulate(bm2, faces=bm2.faces[:])
    for f in list(bm2.faces):
        if f.calc_area() <= 1e-7:
            bm2.faces.remove(f)
    for v in list(bm2.verts):
        if not v.link_faces:
            bm2.verts.remove(v)
    if sum(1 for e in bm2.edges if len(e.link_faces) == 1) <= 20:
        bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces[:])
    bm2.to_mesh(obj.data)
    bm2.free()
    for p in obj.data.polygons:
        p.use_smooth = True

    if kind in ("accessory", "hair"):
        boundary_edges, non_manifold_edges = _fill_boundary_holes_uv_safe(obj)
        if not use_native_pbr and (boundary_edges > 64 or non_manifold_edges > 64):
            boundary_edges, non_manifold_edges = _ensure_watertight_accessory(obj)
        bm3 = bmesh.new()
        bm3.from_mesh(obj.data)
        bmesh.ops.triangulate(bm3, faces=bm3.faces[:])
        bm3.to_mesh(obj.data)
        bm3.free()
        for _ in range(3):
            obj.data.calc_loop_triangles()
            if len(obj.data.loop_triangles) <= eff_max_tris:
                break
            B.decimate_object_to_cap(obj, eff_max_tris)
        boundary_edges, non_manifold_edges = _count_quantized_manifold(obj)

    # Note: skip vertex-smoothing on double-walled cloth/armor so inner & outer walls never intersect.

    # 4. Normalize scale to target Roblox stud height & canonical pivot
    bpy.context.view_layer.update()
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    min_x, max_x = min(p.x for p in pts), max(p.x for p in pts)
    min_y, max_y = min(p.y for p in pts), max(p.y for p in pts)
    min_z, max_z = min(p.z for p in pts), max(p.z for p in pts)
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5
    cur_h = max(1e-4, max_z - min_z)
    scale = target_h / cur_h
    if kind in ("prop", "egg", "tree"):
        pivot_z = min_z  # bottom-center min.Y == 0 in Roblox!
    elif kind == "weapon":
        pivot_z = min_z + cur_h * 0.16  # BodyAttach/Handle grip near lower 16% of weapon
    else:
        pivot_z = (min_z + max_z) * 0.5  # RigAttachment centered

    for v in obj.data.vertices:
        v.co.x = (v.co.x - cx) * scale
        v.co.y = (v.co.y - cy) * scale
        v.co.z = (v.co.z - pivot_z) * scale
    obj.data.update()
    bpy.context.view_layer.update()

    # 5. Bind clamped native PBR material OR stylized dual-sided 1024px concept-projected PBR material
    baked_maps: dict[str, Path] = {}
    if use_native_pbr:
        albedo_path = pbr_maps["albedo"]
        mat = _build_native_pbr_material(name, pbr_maps, finish=profile)
        obj.data.materials.clear()
        obj.data.materials.append(mat)
    else:
        albedo_path = _bake_concept_ao_texture(
            obj,
            concept_png,
            tex_dir / f"{name}_albedo.png",
            concept_back_png=concept_back_png,
            size=1024,
        )
        mat, baked_maps = _build_stylized_pbr_material(name, albedo_path, profile, tex_dir)
        obj.data.materials.clear()
        obj.data.materials.append(mat)

    # 6. Export Roblox FileMesh v2.00 + GLB + FBX
    mesh_path = mesh_dir / f"{name}.mesh"
    nv, nf = MESH_IO.export_blender_object(obj, mesh_path, stud_scale=1.0)
    v_res = MESH_IO.validate_mesh_v2(
        mesh_path, max_tris=(4000 if kind in ("accessory", "hair") else MESH_IO.MAX_ROBLOX_TRIS)
    )
    if not v_res["ok"]:
        raise RuntimeError(f"Retopo .mesh v2 validation failed: {v_res['errors']}")

    glb_path = out_dir / f"{name}.glb"
    fbx_path = out_dir / f"{name}.fbx"
    B.export_glb_and_fbx([obj], glb_path, fbx_path)

    pts_final = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    size_x = round(max(p.x for p in pts_final) - min(p.x for p in pts_final), 4)
    size_y = round(max(p.z for p in pts_final) - min(p.z for p in pts_final), 4)
    size_z = round(max(p.y for p in pts_final) - min(p.y for p in pts_final), 4)
    min_y_rb = round(min(p.z for p in pts_final), 4)
    max_y_rb = round(max(p.z for p in pts_final), 4)

    active_maps = pbr_maps if use_native_pbr else baked_maps
    pbr_list = [str(p) for p in active_maps.values()]
    extra_meta: dict[str, Any] = {
        "native_pbr_preserved": use_native_pbr,
        "material_profile": profile,
    }
    if kind in ("accessory", "hair", "garment"):
        att_name = attachment or DEFAULT_ATTACHMENTS[kind]
        acc_meta = {
            "name": name,
            "accessory_type": kind,
            "attachment_name": att_name,
            "original_size": [size_x, size_y, size_z],
            "triangle_count": nf,
            "vertex_count": nv,
            "watertight": boundary_edges == 0 and non_manifold_edges == 0,
            "boundary_edges": boundary_edges,
            "non_manifold_edges": non_manifold_edges,
            "mesh_path": str(mesh_path),
            "glb_path": str(glb_path),
            "fbx_path": str(fbx_path),
            "pbr_textures": pbr_list,
        }
        (mesh_dir / f"{name}.accessory.json").write_text(json.dumps(acc_meta, indent=2), encoding="utf-8")
        extra_meta["accessory_meta"] = acc_meta
    elif kind == "weapon":
        blade_span = max(0.8, max_y_rb - max(0.35, min_y_rb + 0.5))
        dmg_pts = [
            [0.0, round(0.45 + blade_span * f, 3), -0.10] for f in (0.15, 0.40, 0.65, 0.90)
        ]
        tool_meta = {
            "name": name,
            "tool_kind": "breaker",
            "grip_motor6d": "ToolGrip6D",
            "body_attach": "BodyAttach",
            "dmg_points": dmg_pts,
            "trail_attachments": {
                "TrailBottom": [0.0, round(0.45, 3), 0.0],
                "TrailTop": [0.0, round(max_y_rb, 3), 0.0],
            },
            "active_window_sec": 0.26,
            "hitstop_sec": 0.08,
            "shake_preset": "CrackImpact",
            "triangle_count": nf,
            "vertex_count": nv,
            "mesh_path": str(mesh_path),
            "glb_path": str(glb_path),
            "fbx_path": str(fbx_path),
            "pbr_textures": {
                "ColorMap": str(albedo_path),
                **({"RoughnessMap": str(pbr_maps["roughness"])} if "roughness" in pbr_maps else {}),
                **({"MetalnessMap": str(pbr_maps["metallic"])} if "metallic" in pbr_maps else {}),
                **({"NormalMap": str(pbr_maps["normal"])} if "normal" in pbr_maps else {}),
            },
        }
        (mesh_dir / f"{name}.tool.json").write_text(json.dumps(tool_meta, indent=2), encoding="utf-8")
        (out_dir / f"{name}.tool.json").write_text(json.dumps(tool_meta, indent=2), encoding="utf-8")
        extra_meta["tool_meta"] = tool_meta

    turnaround_png = qa_dir / f"{name}_turnaround_1536x512.png"
    showcase_png = qa_dir / f"{name}_showcase.png"
    if not skip_render:
        render_only_obs = _build_render_only_plinth(
            B, bmesh, bpy, min_z=min_y_rb, span_xy=max(size_x, size_z, 0.9), cur_h=max(0.5, max_y_rb - min_y_rb)
        )
        scene_obs = [obj, *render_only_obs]
        B.render_turnaround_1536x512(
            scene_obs, turnaround_png, cell_size=512, panel_height=512, studio_pbr=True, studio_grid_floor=True
        )
        _polish_studio_sheet(bpy, turnaround_png, cols=3)
        B.render_perspective_shot(
            scene_obs,
            showcase_png,
            width=1024,
            height=1024,
            cam_dir=(0.35, -1.0, 0.22),
            distance_mult=2.45,
            bloom=False,
            transparent=True,
            studio_pbr=True,
        )
        _polish_studio_sheet(bpy, showcase_png, cols=1)
        for ro in render_only_obs:
            mdata = ro.data
            bpy.data.objects.remove(ro, do_unlink=True)
            bpy.data.meshes.remove(mdata)

    return {
        "ok": True,
        "name": name,
        "kind": kind,
        "mesh_path": str(mesh_path),
        "glb_path": str(glb_path),
        "fbx_path": str(fbx_path),
        "albedo_png": str(albedo_path),
        "pbr_maps": {k: str(v) for k, v in pbr_maps.items()},
        "turnaround_png": str(turnaround_png),
        "showcase_png": str(showcase_png),
        "vertex_count": nv,
        "triangle_count": nf,
        "original_size": [size_x, size_y, size_z],
        "watertight": boundary_edges == 0 and non_manifold_edges == 0,
        "boundary_edges": boundary_edges,
        "non_manifold_edges": non_manifold_edges,
        **extra_meta,
    }


def _parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    parser = argparse.ArgumentParser(description="Blender retopo + PBR preservation / concept-projection bake for Hunyuan3D GLBs")
    parser.add_argument("--input-glb", required=True)
    parser.add_argument("--concept-png", default=None)
    parser.add_argument("--concept-back-png", default=None)
    parser.add_argument("--material-profile", default=None, choices=MATERIAL_PROFILES)
    parser.add_argument("--name", required=True)
    parser.add_argument("--kind", default="prop", choices=KINDS)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--max-tris", type=int, default=None)
    parser.add_argument("--target-height-studs", type=float, default=None)
    parser.add_argument("--attachment", default=None)
    parser.add_argument("--flip-front", action="store_true")
    parser.add_argument("--preserve-pbr", action="store_true", help="Prefer preserved multi-view PBR maps from input GLB")
    parser.add_argument("--force-concept-bake", action="store_true", help="Force UV overwrite and single-view concept-AO bake")
    parser.add_argument("--skip-render", action="store_true")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    preserve = False if args.force_concept_bake else (True if args.preserve_pbr else None)
    res = retopo_and_bake(
        input_glb=Path(args.input_glb),
        name=args.name,
        kind=args.kind,
        out_dir=Path(args.out_dir),
        concept_png=Path(args.concept_png) if args.concept_png else None,
        concept_back_png=Path(args.concept_back_png) if args.concept_back_png else None,
        material_profile=args.material_profile,
        max_tris=args.max_tris,
        target_height_studs=args.target_height_studs,
        attachment=args.attachment,
        flip_front=args.flip_front,
        preserve_pbr=preserve,
        skip_render=args.skip_render,
    )
    print(json.dumps(res))
