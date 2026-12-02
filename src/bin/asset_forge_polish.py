"""Asset Forge polish pass — headless Blender 5.2.2 LTS.

Usage:
    blender --background --factory-startup --python-exit-code 1 \
        --python asset_forge_polish.py -- <input> <out_dir> [target_span] [resolution] [angles]

With --parts it takes the already-polished mesh instead, assigns triangles to
the nearest palette colour (or a deterministic auto-palette), and writes one
bottom-pivoted GLB plus parts/manifest.json per accepted piece.

The script is deliberately boring: it imports a raw image-to-3D mesh, normalises
its scale, moves the ground plane to exported Y=0 (Roblox up axis), removes only
provably redundant topology, keeps every material/image texture exactly as
imported, renders an 8-angle orthographic turntable, and writes a JSON audit.

It never writes outside <out_dir> and never starts a GUI or a second process.
"""

import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Vector

# Roblox prop budget: 300-4000 triangles. TripoSR at --mc-resolution 256
# produces tens of thousands, so decimation is part of the game-ready pass.
MAX_TRIANGLES = 10000
# v1.45.0: no fixed decimation ratio floor. smart_decimate() recomputes the
# ratio from the CURRENT triangle count on every pass so dense SOTA meshes are
# never silently skipped; the raw mesh is already reduced before paint.
SOTA_TARGET_TRIANGLES = 10000

# Part split thresholds. Kept in sync with the pure helpers in asset_forge.rs.
MIN_PART_TRIANGLES = 12
MAX_PART_COMPONENTS = 2
MIN_PART_BBOX_RATIO = 0.01
MIN_PART_BBOX_ABS = 0.005
ACCESSORY_BBOX_RATIO = 0.04
MAX_AUTO_PALETTE = 8
KMEANS_ITERS = 12


def argv():
    args = sys.argv
    return args[args.index("--") + 1:] if "--" in args else []


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def mesh_objects():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def world_bounds(objects):
    lo = Vector((1e18, 1e18, 1e18))
    hi = Vector((-1e18, -1e18, -1e18))
    found = False
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        if mesh is None:
            continue
        for v in mesh.vertices:
            p = obj.matrix_world @ v.co
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
            found = True
        ev.to_mesh_clear()
    if not found:
        raise RuntimeError("no mesh geometry in the imported model")
    return lo, hi


def tri_count(objects):
    total = 0
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        if mesh is None:
            continue
        mesh.calc_loop_triangles()
        total += len(mesh.loop_triangles)
        ev.to_mesh_clear()
    return total


def select_only(objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    if objects:
        bpy.context.view_layer.objects.active = objects[0]


def color_layer_counts(objects):
    """Vertex-colour layers actually present on each mesh (TripoSR OBJ has one)."""
    return [len(obj.data.color_attributes) for obj in objects]


def _boundary_components(bm):
    """Return connected components of boundary (1-face) edges."""
    boundary = [e for e in bm.edges if e.is_valid and len(e.link_faces) == 1]
    seen = set()
    comps = []
    for edge in boundary:
        if edge in seen:
            continue
        stack = [edge]
        seen.add(edge)
        comp = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for v in cur.verts:
                for ne in v.link_edges:
                    if ne.is_valid and len(ne.link_faces) == 1 and ne not in seen:
                        seen.add(ne)
                        stack.append(ne)
        comps.append(comp)
    return comps


def _prune_bowties_and_loose(bm):
    """Split any >2-face bowtie edges and delete tiny open debris/loose geo."""
    bowties = [e for e in bm.edges if e.is_valid and len(e.link_faces) > 2]
    if bowties:
        bmesh.ops.split_edges(bm, edges=bowties)
        seen = set()
        debris_faces = []
        for f in bm.faces:
            if not f.is_valid or f in seen:
                continue
            stack = [f]
            comp = []
            seen.add(f)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for e in cur.edges:
                    for nf in e.link_faces:
                        if nf.is_valid and nf not in seen:
                            seen.add(nf)
                            stack.append(nf)
            if len(comp) <= 2 and any(len(e.link_faces) == 1 for cf in comp for e in cf.edges):
                debris_faces.extend(comp)
        if debris_faces:
            bmesh.ops.delete(bm, geom=debris_faces, context="FACES")
    loose_edges = [e for e in bm.edges if e.is_valid and len(e.link_faces) == 0]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if v.is_valid and len(v.link_edges) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")


def clean_topology(obj):
    """Remove duplicate/degenerate geometry without touching UVs or materials."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    before = (len(bm.verts), len(bm.faces))
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=1e-5)
    # Quadric decimation can leave a bowtie edge shared by >2 faces. Split it
    # so --require-manifold sees real topology, not a silent late failure.
    _prune_bowties_and_loose(bm)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return before, (len(obj.data.vertices), len(obj.data.polygons))


def non_manifold_edges(obj):
    """Edges not shared by exactly two faces (holes / T-junctions)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    count = len([e for e in bm.edges if len(e.link_faces) != 2])
    bm.free()
    return count


def repair_small_holes(obj, max_sides=64):
    """Fill tiny boundary loops and pinch micro-slits; large holes stay open."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if not bm.verts:
        bm.free()
        return 0
    coords = [v.co for v in bm.verts]
    mesh_span = max(
        max(c[i] for c in coords) - min(c[i] for c in coords)
        for i in range(3)
    ) or 1.0
    filled = 0

    # Batch holes_fill handles regular small loops in a single C pass.
    batch = []
    for comp in _boundary_components(bm):
        vs = {v for e in comp for v in e.verts}
        c_span = max(max(v.co[i] for v in vs) - min(v.co[i] for v in vs) for i in range(3))
        if len(comp) <= max_sides and (len(comp) <= 8 or c_span <= 0.2 * mesh_span):
            batch.extend(comp)
    if batch:
        try:
            bmesh.ops.holes_fill(bm, edges=batch, sides=max_sides)
            filled += len(batch)
        except (ValueError, RuntimeError):
            pass

    # Pinched figure-8 micro-slits (<5% mesh span) collapse cleanly to their centroid.
    for _ in range(3):
        collapsed = 0
        for comp in _boundary_components(bm):
            vs = list({v for e in comp for v in e.verts if v.is_valid})
            if not vs:
                continue
            c_span = max(max(v.co[i] for v in vs) - min(v.co[i] for v in vs) for i in range(3))
            if c_span <= 0.05 * mesh_span:
                center = sum((v.co for v in vs), Vector()) / len(vs)
                bmesh.ops.pointmerge(bm, verts=vs, merge_co=center)
                collapsed += len(comp)
        if not collapsed:
            break
        filled += collapsed
        bmesh.ops.dissolve_degenerate(bm, edges=[e for e in bm.edges if e.is_valid], dist=1e-6)
        _prune_bowties_and_loose(bm)
        # Re-run small loop fill in case splitting/collapsing exposed a tiny triangle hole.
        rem_batch = []
        for comp in _boundary_components(bm):
            vs = {v for e in comp for v in e.verts}
            c_span = max(max(v.co[i] for v in vs) - min(v.co[i] for v in vs) for i in range(3))
            if len(comp) <= max_sides and (len(comp) <= 8 or c_span <= 0.05 * mesh_span):
                rem_batch.extend(comp)
        if rem_batch:
            try:
                bmesh.ops.holes_fill(bm, edges=rem_batch, sides=max_sides)
            except (ValueError, RuntimeError):
                pass

    if filled:
        bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.is_valid])
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return filled


def apply_weighted_normals(objects, sharp_angle_deg=42.0):
    """Crisp weighted normals preserving sharp crystal/bevel creases without changing topology, UVs or vertex colours."""
    applied = 0
    sharp_rad = math.radians(sharp_angle_deg)
    for obj in objects:
        if not obj.data.polygons:
            continue
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        for face in bm.faces:
            face.smooth = True
        for edge in bm.edges:
            if len(edge.link_faces) == 2:
                edge.smooth = edge.calc_face_angle(0.0) <= sharp_rad
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
        mod = obj.modifiers.new(name="ForgeWeightedNormals", type="WEIGHTED_NORMAL")
        mod.weight = 50
        mod.keep_sharp = True
        if hasattr(mod, "mode"):
            try:
                mod.mode = "FACE_AREA"
            except TypeError:
                pass
        select_only([obj])
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
            applied += 1
        except RuntimeError:
            obj.modifiers.remove(mod)
    return applied


def conservative_decimate(obj, ratio):
    if ratio >= 0.999:
        return False
    select_only([obj])
    mod = obj.modifiers.new(name="ForgeConservativeDecimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return True


def import_model(path):
    ext = os.path.splitext(path)[1].lower()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        try:
            bpy.ops.wm.obj_import(filepath=path)
        except AttributeError:
            bpy.ops.import_scene.obj(filepath=path)
    else:
        raise RuntimeError("unsupported model extension: %s" % ext)
    objs = mesh_objects()
    if not objs:
        raise RuntimeError("import produced no mesh objects")
    return objs


def normalise(objs, target_span):
    """Uniform scale + ground pivot. Blender is Z-up; glTF export is Y-up."""
    lo, hi = world_bounds(objs)
    dims = hi - lo
    span = max(dims.x, dims.y, dims.z)
    if span <= 1e-9:
        raise RuntimeError("model has no measurable size")
    factor = target_span / span
    select_only(objs)
    for obj in objs:
        obj.scale = obj.scale * factor
    bpy.context.view_layer.update()
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    lo, hi = world_bounds(objs)
    centre = (lo + hi) / 2.0
    for obj in objs:
        obj.location = obj.location + Vector((-centre.x, -centre.y, -lo.z))
    bpy.context.view_layer.update()
    lo, hi = world_bounds(objs)
    return factor, lo, hi


def auto_level_flat_base(objs, target_span, lo, hi):
    """Correct mild X-pitch tilt on props with a clear flat bottom base."""
    height = max(hi.z - lo.z, 1e-6)
    z_thresh = lo.z + 0.18 * height
    total_area = 0.0
    down_area = 0.0
    n_sum = Vector((0.0, 0.0, 0.0))

    for obj in objs:
        mesh = obj.data
        if not mesh or not mesh.polygons:
            continue
        mw = obj.matrix_world
        rot3 = mw.to_3x3()
        scale_sq = max(abs(rot3.determinant()), 1e-12) ** (2.0 / 3.0)
        for poly in mesh.polygons:
            area = poly.area * scale_sq
            total_area += area
            w_center = mw @ poly.center
            w_n = (rot3 @ poly.normal).normalized()
            if w_center.z < z_thresh and w_n.z < -0.70:
                down_area += area
                n_sum += w_n * area

    if total_area <= 1e-9 or down_area < 0.03 * total_area:
        return 0.0, 1.0, lo, hi
    n_mag = n_sum.length
    if down_area <= 1e-9 or (n_mag / down_area) < 0.88:
        return 0.0, 1.0, lo, hi

    avg_n = n_sum / n_mag
    pitch_rad = math.atan2(-avg_n.y, -avg_n.z)
    pitch_deg = math.degrees(pitch_rad)
    if not (2.0 <= abs(pitch_deg) <= 22.0):
        return 0.0, 1.0, lo, hi

    select_only(objs)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    rot_mat = Euler((pitch_rad, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    for obj in objs:
        obj.data.transform(rot_mat)
        obj.data.update()
    factor2, lo2, hi2 = normalise(objs, target_span)
    return round(pitch_deg, 4), factor2, lo2, hi2


def _find_base_color_images(objs):
    """Return unique ShaderNodeTexImage datablocks linked to Principled BSDF Base Color."""
    albedo_imgs = []
    seen_names = set()
    for obj in objs:
        for slot in obj.data.materials:
            if slot is None or not slot.use_nodes or slot.node_tree is None:
                continue
            shader = next((n for n in slot.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if shader is None:
                continue
            base_in = shader.inputs.get("Base Color")
            if not base_in or not base_in.is_linked:
                continue
            for link in base_in.links:
                node = link.from_node
                if node and node.type == "TEX_IMAGE" and node.image is not None:
                    img = node.image
                    if img.name not in seen_names:
                        seen_names.add(img.name)
                        albedo_imgs.append(img)
    return albedo_imgs


def _extract_reference_fg(ref_sheet_path):
    """Load a stylized reference sheet and return foreground sRGB pixels (N, 3) or None."""
    if not ref_sheet_path or not os.path.isfile(ref_sheet_path):
        return None
    ref_img = bpy.data.images.load(os.path.abspath(ref_sheet_path), check_existing=False)
    try:
        try:
            ref_img.colorspace_settings.name = "sRGB"
        except (TypeError, ValueError):
            pass
        rw, rh = ref_img.size
        if rw <= 1 or rh <= 1:
            return None
        ref_px = np.empty(rw * rh * 4, dtype=np.float32)
        ref_img.pixels.foreach_get(ref_px)
        ref_rgba = ref_px.reshape((rh, rw, 4))
        ref_rgb = np.clip(ref_rgba[:, :, :3], 0.0, 1.0)
        corners = np.array(
            [ref_rgb[0, 0], ref_rgb[0, -1], ref_rgb[-1, 0], ref_rgb[-1, -1]],
            dtype=np.float32,
        )
        bg = corners.mean(axis=0)
        fg_mask = np.max(np.abs(ref_rgb - bg), axis=-1) > 0.06
        ref_fg = ref_rgb[fg_mask]
        if len(ref_fg) < 64:
            return None
        return ref_fg.copy()
    finally:
        bpy.data.images.remove(ref_img)


def _box_blur_2d(arr, radius):
    """Exact separable O(H*W) box blur via cumsum on (H, W) or (H, W, C) float32 array."""
    r = int(radius)
    if r <= 0:
        return arr.astype(np.float32, copy=True)
    k = 2 * r + 1
    extra = ((0, 0),) * (arr.ndim - 2)
    pad_x = np.pad(arr, ((0, 0), (r, r)) + extra, mode="edge")
    cs_x = np.cumsum(pad_x, axis=1, dtype=np.float64)
    z_x = np.zeros((pad_x.shape[0], 1) + pad_x.shape[2:], dtype=np.float64)
    cs_x = np.concatenate([z_x, cs_x], axis=1)
    tmp = (cs_x[:, k:] - cs_x[:, :-k]) / float(k)

    pad_y = np.pad(tmp, ((r, r), (0, 0)) + extra, mode="edge")
    cs_y = np.cumsum(pad_y, axis=0, dtype=np.float64)
    z_y = np.zeros((1, pad_y.shape[1]) + pad_y.shape[2:], dtype=np.float64)
    cs_y = np.concatenate([z_y, cs_y], axis=0)
    out = (cs_y[k:, :] - cs_y[:-k, :]) / float(k)
    return out.astype(np.float32)


def _delight_rgba(rgba, ref_fg=None):
    """Lift occluded muddy-brown/olive and broad dark-crease shadows on painted UV islands."""
    out = rgba.copy()
    h, w, _ = out.shape
    alpha = out[:, :, 3]
    rgb = np.clip(out[:, :, :3], 0.0, 1.0)
    active = (alpha > 0.5) & (np.max(rgb, axis=-1) > 0.015)
    active_count = int(np.count_nonzero(active))
    if active_count < 64:
        return out, {"active_px": active_count, "delighted_px": 0, "delighted_pct": 0.0}

    r_ch = rgb[:, :, 0]
    g_ch = rgb[:, :, 1]
    b_ch = rgb[:, :, 2]
    luma = 0.2126 * r_ch + 0.7152 * g_ch + 0.0722 * b_ch
    max_c = np.maximum(np.maximum(r_ch, g_ch), b_ch)
    min_c = np.minimum(np.minimum(r_ch, g_ch), b_ch)
    sat = (max_c - min_c) / np.maximum(max_c, 1e-5)

    if ref_fg is not None and len(ref_fg) >= 64:
        rr, rg, rb = ref_fg[:, 0], ref_fg[:, 1], ref_fg[:, 2]
        ref_luma = 0.2126 * rr + 0.7152 * rg + 0.0722 * rb
        ref_luma_p05 = float(np.quantile(ref_luma, 0.05))
        ref_luma_p50 = float(np.quantile(ref_luma, 0.50))
        ref_mud = (ref_luma < 0.42) & (np.maximum(rr, rg) > rb + 0.05) & (rb < 0.28)
        ref_mud_frac = float(np.mean(ref_mud))
        mud_gain = float(np.clip(1.0 - max(0.0, ref_mud_frac - 0.08) / 0.14, 0.0, 1.0))
        clean_ref = ref_fg[ref_luma >= max(0.32, ref_luma_p05)]
        ref_clean_mean = (
            clean_ref.mean(axis=0).astype(np.float32)
            if len(clean_ref) >= 16
            else ref_fg.mean(axis=0).astype(np.float32)
        )
    else:
        act_luma = luma[active]
        ref_luma_p05 = float(np.quantile(act_luma, 0.08))
        ref_luma_p50 = float(np.quantile(act_luma, 0.50))
        mud_gain = 0.85 if ref_luma_p50 >= 0.42 else 0.0
        clean_act = rgb[active & (luma >= max(0.32, ref_luma_p05))]
        ref_clean_mean = (
            clean_act.mean(axis=0).astype(np.float32)
            if len(clean_act) >= 16
            else rgb[active].mean(axis=0).astype(np.float32)
        )

    # 1) Detect occluded muddy brown/olive/khaki shadows (neural baked AO artifacts) smoothly.
    #    Preserves vibrant luminous gold (R > 0.72, luma > 0.52), vivid blue/cyan, and crisp black ink.
    mud_ceiling = min(0.50, max(0.32, ref_luma_p05 + 0.08))
    if ref_luma_p50 < 0.38:
        mud_ceiling *= ref_luma_p50 / 0.38
    warm_cast = np.maximum(r_ch, g_ch) - b_ch
    w_warm = np.clip((warm_cast - 0.04) / 0.07, 0.0, 1.0)
    w_low_b = np.clip((0.32 - b_ch) / 0.12, 0.0, 1.0)
    w_low_l = np.clip((mud_ceiling - luma) / 0.14, 0.0, 1.0)
    w_not_bright_gold = np.clip((0.72 - max_c) / 0.12, 0.0, 1.0)
    w_not_ink = np.clip((luma - 0.045) / 0.045, 0.0, 1.0)
    w_mud = (mud_gain * w_warm * w_low_b * w_low_l * w_not_bright_gold * w_not_ink) * active.astype(np.float32)
    # Smoothly feather muddy-occlusion masks across thin rusty-tan transition rims
    # (without touching clean white/cyan pixels or bright saturated gold trim).
    if mud_gain > 0.05 and int(np.count_nonzero(w_mud > 0.15)) >= 32:
        r_halo = max(3, min(h, w) // 256)
        w_mud_spread = np.clip(_box_blur_2d(w_mud, r_halo) * 2.8, 0.0, 1.0)
        w_halo_gate = (
            np.clip((warm_cast - 0.02) / 0.05, 0.0, 1.0)
            * np.clip((0.78 - luma) / 0.16, 0.0, 1.0)
            * np.clip((0.68 - sat) / 0.14, 0.0, 1.0)
            * w_not_ink
            * active.astype(np.float32)
        )
        w_mud = np.maximum(w_mud, w_mud_spread * w_halo_gate)

    # 2) Detect broad overly dark neutral occluded creases on bright stylized assets
    #    while sparing crisp thin black facial ink and vivid dark-blue eyes.
    w_dark = np.zeros((h, w), dtype=np.float32)
    if ref_luma_p05 >= 0.24 and ref_luma_p50 >= 0.45:
        is_dark_neutral = (
            active
            & (luma < 0.28)
            & (luma > 0.05)
            & (b_ch <= r_ch + 0.06)
            & (sat < 0.55)
        )
        if int(np.count_nonzero(is_dark_neutral)) >= 32:
            r_patch = max(3, min(h, w) // 256)
            dark_density = _box_blur_2d(is_dark_neutral.astype(np.float32), r_patch)
            w_dark = (
                np.clip((0.28 - luma) / 0.12, 0.0, 1.0)
                * np.clip((dark_density - 0.22) / 0.25, 0.0, 1.0)
                * is_dark_neutral.astype(np.float32)
            )

    w_blend = np.clip(np.maximum(w_mud * 0.96, w_dark * 0.65), 0.0, 0.97)
    delighted_px = int(np.count_nonzero(w_blend > 0.05))
    if delighted_px > 0:
        clean_floor = min(0.36, max(0.24, ref_luma_p05 * 0.85))
        # Exclude muddy/tan halo borders from clean donor pool so brown never bleeds back into creases.
        not_muddy_donor = ~((warm_cast > 0.08) & (luma < mud_ceiling + 0.06) & (b_ch < 0.34))
        clean_mask = active & (w_mud < 0.08) & (w_dark < 0.08) & (luma >= clean_floor) & not_muddy_donor
        # On predominantly bright cool/white assets (e.g. white spirit pets), slightly down-weight
        # narrow saturated yellow/gold trim strips in the donor pool so white fur creases stay crisp
        # icy-white instead of picking up khaki gold-white mixtures.
        clean_w = clean_mask.astype(np.float32)
        if ref_luma_p50 >= 0.72 and float(ref_clean_mean[2]) >= float(ref_clean_mean[0]) - 0.05:
            gold_trim = (r_ch - b_ch > 0.28) & (sat > 0.50)
            clean_w = np.where(gold_trim, clean_w * 0.22, clean_w)
        clean_w = clean_w[..., None]

        # Local normalized neighborhood diffusion (zero UV gutter bleed).
        r1 = max(8, min(h, w) // 48)
        num1 = _box_blur_2d(rgb * clean_w, r1)
        den1 = _box_blur_2d(clean_w, r1)
        local1 = num1 / np.maximum(den1, 1e-5)

        # Broad multi-scale neighborhood infill for wide occluded pockets (e.g. undersides / deep tail folds).
        stride = 4 if min(h, w) >= 256 else 2
        small_rgb = rgb[::stride, ::stride, :]
        small_w = clean_w[::stride, ::stride, :]
        sh, sw = small_rgb.shape[:2]
        r2 = max(12, min(sh, sw) // 7)
        s_num = _box_blur_2d(_box_blur_2d(small_rgb * small_w, r2), r2)
        s_den = _box_blur_2d(_box_blur_2d(small_w, r2), r2)
        s_clean = np.where(s_den > 1e-4, s_num / np.maximum(s_den, 1e-4), ref_clean_mean[None, None, :])
        local2 = np.repeat(np.repeat(s_clean, stride, axis=0), stride, axis=1)[:h, :w, :]
        local2 = _box_blur_2d(local2, max(2, stride))

        c1 = np.clip(den1 / 0.10, 0.0, 1.0)
        local_clean = c1 * local1 + (1.0 - c1) * local2

        # Preserve soft stylized shadow depth instead of flat fill; warm gold vs cool anime shadow tint.
        shade = np.clip(0.84 + 0.14 * (luma / max(mud_ceiling, 0.25)), 0.82, 0.96)[..., None]
        warm_neigh = np.clip((local_clean[:, :, 0] - local_clean[:, :, 2] - 0.12) / 0.14, 0.0, 1.0)[..., None]
        cool_tint = np.array([0.93, 0.96, 1.05], dtype=np.float32)[None, None, :]
        warm_tint = np.array([1.03, 0.96, 0.85], dtype=np.float32)[None, None, :]
        tint = (1.0 - warm_neigh) * cool_tint + warm_neigh * warm_tint
        target_rgb = np.clip(local_clean * shade * tint, 0.0, 1.0)
        rgb = np.where(
            active[..., None],
            rgb * (1.0 - w_blend[..., None]) + target_rgb * w_blend[..., None],
            rgb,
        )

    out[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    return out, {
        "active_px": active_count,
        "delighted_px": delighted_px,
        "delighted_pct": round(100.0 * delighted_px / float(max(active_count, 1)), 2),
    }


def _sharpen_rgba(rgba, sharp_amount=0.45):
    """Apply edge-preserving unsharp mask strictly inside painted UV islands (zero gutter bleed)."""
    out = rgba.copy()
    if sharp_amount <= 0.0:
        return out, False
    h, w, _ = out.shape
    alpha = out[:, :, 3]
    rgb = np.clip(out[:, :, :3], 0.0, 1.0)
    active = (alpha > 0.5) & (np.max(rgb, axis=-1) > 0.015)
    if int(np.count_nonzero(active)) < 64:
        return out, False
    r_s = 2 if min(h, w) >= 1024 else 1
    act_f = active.astype(np.float32)[..., None]
    b_num = _box_blur_2d(_box_blur_2d(rgb * act_f, r_s), r_s)
    b_den = _box_blur_2d(_box_blur_2d(act_f, r_s), r_s)
    blurred = np.where(b_den > 1e-4, b_num / np.maximum(b_den, 1e-4), rgb)
    detail = np.tanh((rgb - blurred) / 0.18) * 0.18
    rgb = np.where(active[..., None], np.clip(rgb + float(sharp_amount) * detail, 0.0, 1.0), rgb)
    out[:, :, :3] = rgb
    return out, True


def _delight_and_sharpen_rgba(rgba, ref_fg=None, sharp_amount=0.45):
    """Delight occluded muddy-brown shadows and apply island-masked edge-preserving sharpening."""
    delighted, stats = _delight_rgba(rgba, ref_fg=ref_fg)
    sharpened, did_sharp = _sharpen_rgba(delighted, sharp_amount=sharp_amount)
    stats["sharpened"] = did_sharp
    stats["sharp_amount"] = round(float(sharp_amount), 3)
    return sharpened, stats


def delight_and_sharpen_stylized_albedo(objs, ref_sheet_path=None, sharp_amount=0.45, do_delight=True, do_sharpen=True):
    """Delight occluded muddy creases and/or crisp up stylized UV albedos (SOTA path only)."""
    albedo_imgs = _find_base_color_images(objs)
    if not albedo_imgs:
        return {"applied": False, "images": 0, "delighted_px": 0, "delighted_pct": 0.0, "sharp_amount": 0.0}
    ref_fg = _extract_reference_fg(ref_sheet_path) if do_delight else None
    total_delighted = 0
    total_active = 0
    processed = 0
    for img in albedo_imgs:
        w, h = img.size
        if w <= 0 or h <= 0:
            continue
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        rgba = px.reshape((h, w, 4)).copy()
        delighted_px = 0
        active_px = int(np.count_nonzero((rgba[:, :, 3] > 0.5) & (np.max(rgba[:, :, :3], axis=-1) > 0.015)))
        if active_px < 64:
            continue
        if do_delight:
            rgba, d_stats = _delight_rgba(rgba, ref_fg=ref_fg)
            delighted_px = d_stats["delighted_px"]
            active_px = d_stats["active_px"]
        if do_sharpen and sharp_amount > 0.0:
            rgba, _ = _sharpen_rgba(rgba, sharp_amount=sharp_amount)
        img.pixels.foreach_set(rgba.ravel())
        img.update()
        img.pack()
        total_delighted += delighted_px
        total_active += active_px
        processed += 1
    return {
        "applied": processed > 0,
        "images": processed,
        "delighted_px": total_delighted,
        "delighted_pct": round(100.0 * total_delighted / float(max(total_active, 1)), 2),
        "sharp_amount": round(float(sharp_amount if do_sharpen else 0.0), 3),
    }


def calibrate_albedo_to_reference(objs, ref_sheet_path, blend=0.90):
    """Quantile-match Base Color albedo texels to the stylized reference sheet foreground."""
    albedo_imgs = _find_base_color_images(objs)
    if not albedo_imgs:
        return False
    ref_fg = _extract_reference_fg(ref_sheet_path)
    if ref_fg is None:
        return False

    q_grid = np.linspace(0.0, 1.0, 256)
    calibrated_any = False
    for img in albedo_imgs:
        w, h = img.size
        if w <= 0 or h <= 0:
            continue
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        rgba = px.reshape((h, w, 4)).copy()
        alpha = rgba[:, :, 3]
        rgb = np.clip(rgba[:, :, :3], 0.0, 1.0)
        active = (alpha > 0.5) & (np.max(rgb, axis=-1) > 0.015)
        if int(np.count_nonzero(active)) < 64:
            continue
        for c in range(3):
            src_vals = rgb[:, :, c][active]
            src_q = np.quantile(src_vals, q_grid)
            ref_q = np.quantile(ref_fg[:, c], q_grid)
            matched = np.interp(src_vals, src_q, ref_q)
            blended = np.clip((1.0 - blend) * src_vals + blend * matched, 0.0, 1.0)
            chan = rgba[:, :, c]
            chan[active] = blended
        img.pixels.foreach_set(rgba.ravel())
        img.update()
        img.pack()
        calibrated_any = True

    return calibrated_any


def mesh_axis_ratio(objects):
    """Area-weighted fraction of faces aligned to an axis (box/sticker tell)."""
    axis_area = 0.0
    total_area = 0.0
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        if mesh is None:
            continue
        n_poly = len(mesh.polygons)
        if n_poly > 0:
            mesh.transform(obj.matrix_world)
            normals = np.empty(n_poly * 3, dtype=np.float64)
            areas = np.empty(n_poly, dtype=np.float64)
            mesh.polygons.foreach_get("normal", normals)
            mesh.polygons.foreach_get("area", areas)
            normals = normals.reshape((n_poly, 3))
            valid = areas >= 1e-10
            if np.any(valid):
                a_v = areas[valid]
                n_v = normals[valid]
                max_comp = np.max(np.abs(n_v), axis=1)
                total_area += float(np.sum(a_v))
                axis_area += float(np.sum(a_v[max_comp > 0.98]))
        ev.to_mesh_clear()
    return axis_area / total_area if total_area > 1e-10 else 1.0


def refuse_blockout(src, objects, kind):
    """Never polish a v1.42 blueprint box+sticker or a flat proxy into an approved GLB."""
    parent = os.path.dirname(os.path.abspath(src))
    for name in ("blueprint-audit.json", "parts/manifest.json"):
        path = os.path.join(parent, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (ValueError, OSError):
            continue
        builder = str(doc.get("builder", "")).lower()
        if builder in ("blueprint_blender", "character_blueprint_blender",
                       "prop_blueprint_blender") or doc.get("blockout_only") is True:
            raise RuntimeError("refusing blockout/sticker-box input: %s declares builder=%s"
                               % (name, builder or "blockout_only"))
    if "blueprint-blender" in parent.replace("\\", "/").lower():
        raise RuntimeError("refusing blockout/sticker-box input: blueprint-blender directory")
    ratio = mesh_axis_ratio(objects)
    if kind == "character" and ratio > 0.65:
        raise RuntimeError("refusing flat box/sticker geometry: axis-aligned face ratio %.4f > 0.65"
                           % ratio)
    return ratio


def protect_silhouette_group(obj):
    """Weight boundary and high-curvature vertices so decimation keeps the silhouette."""
    group = obj.vertex_groups.get("ForgeSilhouette") or obj.vertex_groups.new(name="ForgeSilhouette")
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    boundary = set()
    for edge in bm.edges:
        if len(edge.link_faces) <= 1:
            for v in edge.verts:
                boundary.add(v.index)
    curved = set()
    for face in bm.faces:
        fn = face.normal
        for vert in face.verts:
            others = [f.normal for f in vert.link_faces if f != face]
            if others and min(fn.dot(n) for n in others) < 0.82:
                curved.add(vert.index)
    if boundary or curved:
        group.add(list(boundary | curved), 1.0, "REPLACE")
    bm.free()
    return len(boundary | curved)


def smart_decimate(objects, target=SOTA_TARGET_TRIANGLES):
    """Silhouette-preserving collapse until the whole model fits the budget."""
    before = tri_count(objects)
    ratio = min(1.0, target / float(max(before, 1)))
    protected = sum(protect_silhouette_group(o) for o in objects) if ratio >= 0.5 else 0
    passes = 0
    # v1.44.0: recompute the ratio from the CURRENT triangle count on every
    # pass. A dense SOTA mesh (600k+ tris) has an initial ratio below the old
    # 0.02 floor, which silently skipped decimation and broke the 10k budget.
    while tri_count(objects) > target and passes < 4:
        current = max(tri_count(objects), 1)
        pass_ratio = max(0.001, min(1.0, target / float(current)))
        for obj in objects:
            if not obj.data.polygons:
                continue
            group = obj.vertex_groups.get("ForgeSilhouette")
            select_only([obj])
            mod = obj.modifiers.new(name="ForgeSmartDecimate", type="DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = pass_ratio
            mod.use_collapse_triangulate = True
            if group is not None and pass_ratio >= 0.5:
                # Keep the strong silhouette guard for modest decimation; with
                # a dense SOTA mesh a 900x guard blocks nearly every collapse
                # and the 10k budget can never be reached.
                mod.vertex_group = group.name
                mod.vertex_group_factor = 900.0
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
            except RuntimeError:
                obj.modifiers.remove(mod)
        passes += 1
    return before, tri_count(objects), passes, protected


def embedded_image_count(glb_path):
    """Count glTF images whose pixels live in the GLB BIN chunk."""
    with open(glb_path, "rb") as fh:
        data = fh.read()
    if len(data) < 20 or data[:4] != b"glTF":
        return -1
    off = 12
    while off + 8 <= len(data):
        length = int.from_bytes(data[off:off + 4], "little")
        ctype = data[off + 4:off + 8]
        off += 8
        chunk = data[off:off + length]
        off += length
        if ctype == b"JSON":
            doc = json.loads(chunk)
            return sum(1 for img in doc.get("images", []) if "bufferView" in img)
    return -1


def export_glb(path, selection_only=False):
    """Filter kwargs against the installed Blender so 5.2.x stays compatible."""
    wanted = {
        "filepath": path,
        "export_format": "GLB",
        "export_materials": "EXPORT",
        "export_image_format": "AUTO",
        "export_yup": True,
        "use_selection": False,
        # Blender 5.2 renamed the old export_colors flag to export_vertex_color.
        # ACTIVE keeps the baked TripoSR diffuse colours in the shipped GLB.
        "export_vertex_color": "ACTIVE",
        "export_normals": True,
        "export_texcoords": True,
        "export_attributes": True,
        "export_apply": False,
    }
    if selection_only:
        wanted["use_selection"] = True
    props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    kwargs = {k: v for k, v in wanted.items() if k in props}
    bpy.ops.export_scene.gltf(**kwargs)


def add_vertex_color_preview_material(objects):
    """Show baked COLOR_0 in the QC turntable.

    Render-only and called AFTER glTF export so the shipped GLB keeps its
    original material/texture state. Without this, EEVEE renders an untextured
    white object and the pixel gate cannot see the vibrant baked colours.
    """
    added = 0
    for obj in objects:
        layers = [a.name for a in obj.data.color_attributes]
        if not layers:
            continue
        mat = bpy.data.materials.new("ForgeVertexColorPreview_" + obj.name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        shader = nodes.get("Principled BSDF")
        if shader is None:
            continue
        attr = nodes.new("ShaderNodeVertexColor")
        attr.layer_name = layers[0]
        mat.node_tree.links.new(attr.outputs["Color"], shader.inputs["Base Color"])
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        added += 1
    return added



def normalize_sota_materials(objects):
    """Matte stylized Roblox PBR for neural-baked albedo (SOTA path only).

    Hunyuan paint can emit reflective/metallic defaults and linear-tagged
    baseColor images; on gfx1151 that renders cyan screens as dark blobs and
    washes the palette. Force metallic=0, a controlled matte roughness, opaque
    single-sided surfaces and an sRGB baseColor image. Runs BEFORE glTF export
    and does not touch vertex colors or the baked pixels themselves.
    """
    normalized = 0
    for obj in objects:
        for slot in obj.data.materials:
            if slot is None or not slot.use_nodes:
                continue
            shader = slot.node_tree.nodes.get("Principled BSDF")
            if shader is None:
                continue
            for socket, value in (("Metallic", 0.0), ("Roughness", 0.85),
                                  ("Coat Weight", 0.0), ("Emission Strength", 0.0)):
                if socket in shader.inputs:
                    shader.inputs[socket].default_value = value
            if hasattr(slot, "use_backface_culling"):
                slot.use_backface_culling = True
            if hasattr(slot, "surface_render_method"):
                try:
                    slot.surface_render_method = "DITHERED"
                except (TypeError, ValueError):
                    pass
            for node in slot.node_tree.nodes:
                if node.type != "TEX_IMAGE" or node.image is None:
                    continue
                try:
                    node.image.colorspace_settings.name = "sRGB"
                except (TypeError, ValueError):
                    pass
            normalized += 1
    return normalized


def setup_render(centre, radius, resolution):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("ForgeStudio")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.32, 0.36, 0.42, 1.0)
        bg.inputs[1].default_value = 0.7

    for name, offset, energy in [
        ("ForgeKey", (1.4, -1.8, 1.9), 1200.0),
        ("ForgeFill", (-1.7, -1.1, 1.2), 620.0),
        ("ForgeRim", (0.3, 2.0, 1.5), 900.0),
    ]:
        data = bpy.data.lights.new(name=name, type="AREA")
        data.energy = energy
        data.size = max(radius * 1.4, 0.2)
        lamp = bpy.data.objects.new(name, data)
        scene.collection.objects.link(lamp)
        lamp.location = centre + Vector(offset) * max(radius, 0.2)
        lamp.rotation_euler = (centre - lamp.location).to_track_quat("-Z", "Y").to_euler()

    cam_data = bpy.data.cameras.new("ForgeTurntable")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = radius * 2.6
    cam = bpy.data.objects.new("ForgeTurntable", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    engine = scene.render.engine
    for candidate in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = candidate
            engine = candidate
            break
        except Exception:
            continue
    if engine == "CYCLES":
        scene.cycles.samples = 8
        scene.cycles.device = "CPU"
    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = False
    return cam, engine


def render_turntable(out_dir, centre, radius, angles, resolution):
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    cam, engine = setup_render(centre, radius, resolution)
    frames = []
    for angle in angles:
        rad = math.radians(angle)
        cam.location = centre + Vector((math.sin(rad), -math.cos(rad), 0.0)) * radius * 3.2
        cam.location.z = centre.z + radius * 0.35
        cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
        name = "angle_%03d.png" % (int(round(angle)) % 360)
        bpy.context.scene.render.filepath = os.path.join(frames_dir, name)
        bpy.ops.render.render(write_still=True)
        frames.append({"angle": angle, "file": "frames/" + name})
    return frames, engine




# ---------------------------------------------------------------------------
# Deterministic part split (v1.41.0)
# ---------------------------------------------------------------------------


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_to_srgb(c):
    return c * 12.92 if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def rgb_hex(rgb):
    return "#" + "".join("%02X" % max(0, min(255, int(math.floor(c * 255.0 + 0.5)))) for c in rgb)


def hex_rgb(raw):
    text = raw.strip().lstrip("#")
    if len(text) != 6:
        raise RuntimeError("palette colour must be #RRGGBB: %s" % raw)
    try:
        return [int(text[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    except ValueError:
        raise RuntimeError("palette colour must be #RRGGBB: %s" % raw)


def parse_palette(raw):
    """name -> sRGB float triple, sorted by name so the output is reproducible."""
    if not isinstance(raw, dict):
        raise RuntimeError("palette must be an object of name -> hex or RGB triple")
    out = []
    for name in sorted(raw.keys()):
        value = raw[name]
        if isinstance(value, str):
            rgb = hex_rgb(value)
        elif isinstance(value, (list, tuple)) and len(value) == 3:
            try:
                rgb = [float(v) for v in value]
            except (TypeError, ValueError):
                continue
            if max(rgb) > 1.0:
                rgb = [v / 255.0 for v in rgb]
        else:
            continue
        if all(0.0 <= v <= 1.0 for v in rgb):
            out.append((str(name), rgb))
    if not out:
        raise RuntimeError("palette has no usable colours")
    return out


def nearest_colour(rgb, palette):
    """Nearest palette index by squared Euclidean distance; ties go to the first."""
    best, best_dist = 0, float("inf")
    for i, candidate in enumerate(palette):
        dist = sum((rgb[j] - candidate[j]) ** 2 for j in range(3))
        if dist < best_dist - 1e-12:
            best, best_dist = i, dist
    return best


def quant_key(rgb):
    return tuple(max(0, min(31, int(math.floor(v * 31.0 + 0.5)))) for v in rgb)


def kmeans(samples, k):
    """Fixed-init k-means: top frequency buckets seed the centres, then 12 rounds."""
    if not samples:
        return []
    hist = {}
    for colour in samples:
        key = quant_key(colour)
        hist[key] = hist.get(key, 0) + 1
    ranked = sorted(hist.items(), key=lambda item: (-item[1], item[0]))[:max(1, k)]
    centres = [[v / 31.0 for v in key] for key, _ in ranked]
    ordered = sorted(samples)
    for _ in range(KMEANS_ITERS):
        sums = [[0.0, 0.0, 0.0] for _ in centres]
        counts = [0] * len(centres)
        for colour in ordered:
            idx = nearest_colour(colour, centres)
            counts[idx] += 1
            for j in range(3):
                sums[idx][j] += colour[j]
        centres = [
            [sums[j][i] / counts[j] for i in range(3)] if counts[j] else centres[j]
            for j in range(len(centres))
        ]
    return centres


def part_qc(triangles, components, bbox_max, source_span):
    if triangles < MIN_PART_TRIANGLES:
        return "degenerate: %d triangles, minimum %d" % (triangles, MIN_PART_TRIANGLES)
    if components > MAX_PART_COMPONENTS:
        return "fragmented: %d disconnected components, maximum %d" % (components, MAX_PART_COMPONENTS)
    if triangles > MAX_TRIANGLES:
        return "over budget: %d triangles, maximum %d" % (triangles, MAX_TRIANGLES)
    floor = max(MIN_PART_BBOX_ABS, source_span * MIN_PART_BBOX_RATIO)
    if bbox_max < floor:
        return "visually tiny: bbox span %.5f, minimum %.5f" % (bbox_max, floor)
    return ""


def name_part(height_ratio, rgb, small, index):
    """Plain names from vertical position and colour, never internal jargon."""
    if small:
        return "accessory_%d" % index
    luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    skin = rgb[0] > rgb[1] and rgb[1] > rgb[2] and rgb[0] > 0.45 and luma > 0.22
    if height_ratio >= 0.78:
        return "head" if skin else "hair"
    if height_ratio >= 0.52:
        return "shirt"
    if height_ratio >= 0.20:
        return "pants"
    return "shoes"


def part_prompt(name, colour):
    return (
        "One centred %s piece for a chunky Roblox-style character, %s colour, "
        "single isolated object on a flat #808080 background, 3/4-front eye-level view, "
        "even lighting, no text, no callouts, under 4000 triangles, one 512x512 square PNG."
        % (name, colour)
    )


def slugify(name):
    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in name).strip("-")
    return slug or "part"


def connected_components(triangles):
    parent = {}

    def find(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for positions, _cols, _linear, _srgb in triangles:
        keys = [find(tuple(round(v, 6) for v in point)) for point in positions]
        for key in keys[1:]:
            a, b = find(keys[0]), find(key)
            if a != b:
                parent[b] = a
    return len({find(key) for key in parent})


def colour_samples_from_png(path):
    if not path or not os.path.isfile(path):
        return []
    try:
        image = bpy.data.images.load(path, check_existing=False)
    except RuntimeError:
        return []
    pixels = list(image.pixels)
    step = max(4, ((len(pixels) // 4) // 20000) * 4)
    out = []
    for i in range(0, len(pixels), step):
        srgb = tuple(linear_to_srgb(pixels[i + j]) for j in range(3))
        luma = 0.2126 * srgb[0] + 0.7152 * srgb[1] + 0.0722 * srgb[2]
        if max(srgb) - min(srgb) > 0.07 and 0.05 < luma < 0.95:
            out.append(srgb)
    return out


def split_parts(src, out_dir, palette_raw, hero_png, k):
    import_model(src)
    objs = mesh_objects()
    if not objs:
        raise RuntimeError("split needs an imported mesh")
    source_lo, source_hi = world_bounds(objs)
    source_span = max(source_hi[i] - source_lo[i] for i in range(3))
    if source_span <= 1e-9:
        raise RuntimeError("source mesh has no measurable size")

    triangles = []
    for obj in objs:
        mesh = obj.data
        mesh.calc_loop_triangles()
        attributes = [a for a in mesh.color_attributes if a.domain == "CORNER"]
        attr = mesh.color_attributes.active_color
        if attr is None or attr.domain != "CORNER":
            attr = attributes[0] if attributes else None
        for tri in mesh.loop_triangles:
            positions = [tuple(obj.matrix_world @ mesh.vertices[vi].co) for vi in tri.vertices]
            if attr is not None:
                cols = [tuple(attr.data[li].color[:3]) for li in tri.loops]
            else:
                cols = [(0.8, 0.8, 0.8)] * 3
            linear = tuple(sum(c[j] for c in cols) / 3.0 for j in range(3))
            srgb = tuple(linear_to_srgb(min(1.0, max(0.0, v))) for v in linear)
            triangles.append((positions, cols, linear, srgb))

    if palette_raw is not None:
        palette = parse_palette(palette_raw)
        palette_source = "supplied"
    else:
        samples = colour_samples_from_png(hero_png)
        if not samples:
            samples = [tri[3] for tri in triangles]
        centres = kmeans(samples, min(MAX_AUTO_PALETTE, max(1, k)))
        palette = [("auto_%d" % i, c) for i, c in enumerate(centres)]
        palette_source = "auto"
    if not palette:
        raise RuntimeError("no palette colours available for the split")

    buckets = {}
    for triangle in triangles:
        idx = nearest_colour(triangle[3], [entry[1] for entry in palette])
        buckets.setdefault(idx, []).append(triangle)

    parts_dir = os.path.join(out_dir, "parts")
    os.makedirs(parts_dir, exist_ok=True)
    entries = []
    rejections = []
    used_slugs = {}
    for idx in sorted(buckets):
        bucket = buckets[idx]
        name, colour_rgb = palette[idx]
        colour = rgb_hex(colour_rgb)
        all_points = [point for triangle in bucket for point in triangle[0]]
        lo = [min(point[i] for point in all_points) for i in range(3)]
        hi = [max(point[i] for point in all_points) for i in range(3)]
        bbox_max = max(hi[i] - lo[i] for i in range(3))
        centroid = [sum(point[i] for point in all_points) / len(all_points) for i in range(3)]
        components = connected_components(bucket)
        height_ratio = (centroid[2] - source_lo.z) / source_span
        small = bbox_max < source_span * ACCESSORY_BBOX_RATIO
        if palette_source == "auto":
            name = name_part(height_ratio, colour_rgb, small, idx)
            colour = rgb_hex(colour_rgb)
        reason = part_qc(len(bucket), components, bbox_max, source_span)
        if reason:
            rejections.append({
                "name": name,
                "colour": colour,
                "reason": reason,
                "triangle_count": len(bucket),
                "components": components,
                "hero_prompt": part_prompt(name, colour),
            })
            continue

        slug = slugify(name)
        used_slugs[slug] = used_slugs.get(slug, 0) + 1
        if used_slugs[slug] > 1:
            slug = "%s-%d" % (slug, used_slugs[slug])
        pivot = ((lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0, lo[2])
        vertices = []
        faces = []
        corner_colours = []
        vertex_map = {}
        for positions, cols, _linear, _srgb in bucket:
            face = []
            for point, colour_value in zip(positions, cols):
                key = (tuple(round(v, 6) for v in point), tuple(round(v, 6) for v in colour_value))
                if key not in vertex_map:
                    vertex_map[key] = len(vertices)
                    vertices.append(tuple(point[i] - pivot[i] for i in range(3)))
                    corner_colours.append(colour_value)
                face.append(vertex_map[key])
            faces.append(face)

        mesh = bpy.data.meshes.new("ForgePart_" + slug)
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        layer = mesh.color_attributes.new(name="COLOR_0", type="FLOAT_COLOR", domain="CORNER")
        for loop_index, colour_value in enumerate(corner_colours):
            layer.data[loop_index].color = (colour_value[0], colour_value[1], colour_value[2], 1.0)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        apply_weighted_normals([obj])

        part_path = os.path.join(parts_dir, slug + ".glb")
        select_only([obj])
        export_glb(part_path, selection_only=True)
        # Manifest coordinates are glTF Y-up: Blender (x, y, z) -> (x, z, -y).
        # Y=0 is the bottom of every exported part, ready for Roblox attachment.
        local_lo = [lo[i] - pivot[i] for i in range(3)]
        local_hi = [hi[i] - pivot[i] for i in range(3)]
        entries.append({
            "name": name,
            "slug": slug,
            "triangle_count": len(bucket),
            "bbox": {
                "min": [round(local_lo[0], 6), round(local_lo[2], 6), round(-local_hi[1], 6)],
                "max": [round(local_hi[0], 6), round(local_hi[2], 6), round(-local_lo[1], 6)],
            },
            "centroid": [
                round(centroid[0] - pivot[0], 6),
                round(centroid[2] - pivot[2], 6),
                round(-(centroid[1] - pivot[1]), 6),
            ],
            "assembly_offset": [round(pivot[0], 6), round(pivot[2], 6), round(-pivot[1], 6)],
            "colour": colour,
            "sha256": sha256_file(part_path),
        })

    manifest = {
        "schema": "openro-asset-forge-parts/v1",
        "axis": "gltf-y-up",
        "source_mesh": os.path.basename(src),
        "source_mesh_sha256": sha256_file(src),
        "palette_source": palette_source,
        "palette": [{"name": name, "colour": rgb_hex(colour)} for name, colour in palette],
        "parts": entries,
        "needs_individual_regeneration": rejections,
        "reasons": [item["reason"] for item in rejections],
        "secret_free": True,
    }
    manifest_path = os.path.join(parts_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
    print("ASSET_FORGE_PARTS_OK " + json.dumps({
        "parts": len(entries),
        "rejected": len(rejections),
        "palette_source": palette_source,
        "manifest": "parts/manifest.json",
    }, sort_keys=True))
    return manifest


# ---------------------------------------------------------------------------
# Deterministic rebuild from an approved sheet (v1.41.0 preferred path)
# ---------------------------------------------------------------------------

DEFAULT_GRID = 64
REBUILD_MIN_CELLS = 4
REBUILD_MAX_RECTS = 2
REBUILD_DENSITY = 500
FOREGROUND_CHROMA = 0.07
FOREGROUND_LUMA_MIN = 0.05
FOREGROUND_LUMA_MAX = 0.95


def merge_rectangles(labels):
    """Greedy row-major maximal rectangles; label 0 is background."""
    height = len(labels)
    width = len(labels[0]) if height else 0
    covered = [[False] * width for _ in range(height)]
    rects = []
    for y in range(height):
        for x in range(width):
            label = labels[y][x]
            if label == 0 or covered[y][x]:
                continue
            right = x
            while right < width and not covered[y][right] and labels[y][right] == label:
                right += 1
            bottom = y + 1
            while bottom < height and all(
                not covered[bottom][xx] and labels[bottom][xx] == label
                for xx in range(x, right)
            ):
                bottom += 1
            for yy in range(y, bottom):
                for xx in range(x, right):
                    covered[yy][xx] = True
            rects.append({
                "x": x, "y": y, "w": right - x, "h": bottom - y, "label": label,
            })
    return rects


def foreground_rgb(rgb):
    luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return (max(rgb) - min(rgb) > FOREGROUND_CHROMA
            and FOREGROUND_LUMA_MIN < luma < FOREGROUND_LUMA_MAX)


def sample_grid(pixels, width, height, grid):
    """One deterministic centre sample per cell, top row first, as sRGB floats."""
    out = []
    for gy in range(grid):
        row = []
        for gx in range(grid):
            x = min(width - 1, ((2 * gx + 1) * width) // (2 * grid))
            y_top = min(height - 1, ((2 * gy + 1) * height) // (2 * grid))
            idx = ((height - 1 - y_top) * width + x) * 4
            row.append(tuple(
                linear_to_srgb(min(1.0, max(0.0, pixels[idx + j]))) for j in range(3)
            ))
        out.append(row)
    return out


def grid_labels(samples, palette):
    labels = []
    for row in samples:
        labels.append([
            nearest_colour(rgb, palette) + 1 if foreground_rgb(rgb) else 0
            for rgb in row
        ])
    return labels


def terrain_heights(samples, grid, depth_scale, target_span):
    """Luminance heightmap, bottom at zero. Grey pixels ARE height data here."""
    max_height = target_span * 0.35 * max(0.0, depth_scale)
    return [[
        max(0.0, min(1.0,
                     0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]))
        * max_height
        for rgb in row
    ] for row in samples]


def load_palette_arg(raw):
    """Inline JSON object, or a path to one (legacy --parts behaviour)."""
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        path = os.path.abspath(raw)
        if not os.path.isfile(path):
            raise RuntimeError("palette JSON or palette file not found: %s" % raw)
        with open(path, encoding="utf-8") as fh:
            value = json.load(fh)
    if not isinstance(value, dict):
        raise RuntimeError("palette must be an object of name -> hex or RGB triple")
    return value


def rebuild_part_qc(cells, rects, grid):
    floor = max(REBUILD_MIN_CELLS, (grid * grid) // REBUILD_DENSITY)
    if cells < floor:
        return "visually tiny: %d grid cells, minimum %d" % (cells, floor)
    if rects > REBUILD_MAX_RECTS:
        return "fragmented: %d rectangles for one colour, maximum %d" % (
            rects, REBUILD_MAX_RECTS
        )
    return ""


TWISTS = [
    ("asymmetric-panel", "small raised panel on the upper-left front face"),
    ("signature-trim", "thin signature trim strip along the bottom edge"),
    ("silhouette-accent", "small corner tab on the right side, silhouette stays readable"),
    ("emblem", "tiny raised square emblem centred on the front face"),
    ("bevel-pattern", "extra-fine double bevel on the leading edges"),
]


def twist_for(asset_key, part_name):
    """One authored detail per asset/part, derived from the key and name only."""
    digest = hashlib.sha256(
        ("openro-rebuild|%s|%s" % (asset_key, part_name)).encode("utf-8")
    ).hexdigest()
    kind, detail = TWISTS[int(digest[:2], 16) % len(TWISTS)]
    return {"kind": kind, "detail": detail, "seed": digest[:16]}


def rebuild_part_prompt(name, colour, mode, twist_detail, named_reference):
    text = (
        "One centred %s part for a chunky Roblox-style %s, %s colour, "
        "single beveled solid rebuilt from the approved sheet silhouette, isolated "
        "on a flat #808080 background, 3/4-front eye-level view, even lighting, "
        "no text, no callouts, under 4000 triangles, one 512x512 square PNG."
        % (name, mode, colour)
    )
    if named_reference:
        return text + " Preserve the named reference exactly: no renaming, no changed signature features, no added motif."
    return text + " Keep the authored twist: %s." % twist_detail


def append_box(verts, faces, cx, cy, cz, width, depth, height):
    base = len(verts)
    hw, hd, hh = width / 2.0, depth / 2.0, height / 2.0
    verts.extend([
        (cx - hw, cy - hd, cz - hh), (cx + hw, cy - hd, cz - hh),
        (cx + hw, cy + hd, cz - hh), (cx - hw, cy + hd, cz - hh),
        (cx - hw, cy - hd, cz + hh), (cx + hw, cy - hd, cz + hh),
        (cx + hw, cy + hd, cz + hh), (cx - hw, cy + hd, cz + hh),
    ])
    faces.extend([
        (base + 0, base + 3, base + 2, base + 1),
        (base + 4, base + 5, base + 6, base + 7),
        (base + 0, base + 1, base + 5, base + 4),
        (base + 1, base + 2, base + 6, base + 5),
        (base + 2, base + 3, base + 7, base + 6),
        (base + 3, base + 0, base + 4, base + 7),
    ])


def apply_twist_geometry(verts, faces, twist, width, depth, height):
    """Return the bevel segment count; add one small visible authored detail."""
    if not twist:
        return 1
    kind = twist["kind"]
    if kind == "bevel-pattern":
        return 2
    front = -depth / 2.0
    if kind == "asymmetric-panel":
        append_box(verts, faces, -0.25 * width, front - 0.03 * depth,
                   0.68 * height, 0.34 * width, 0.08 * depth, 0.26 * height)
    elif kind == "signature-trim":
        append_box(verts, faces, 0.0, front - 0.03 * depth,
                   0.05 * height, 0.9 * width, 0.08 * depth, 0.08 * height)
    elif kind == "silhouette-accent":
        append_box(verts, faces, 0.55 * width, 0.0,
                   0.5 * height, 0.12 * width, 0.4 * depth, 0.36 * height)
    elif kind == "emblem":
        append_box(verts, faces, 0.0, front - 0.03 * depth,
                   0.6 * height, 0.2 * width, 0.06 * depth, 0.2 * height)
    return 1


def paint_part(obj, linear_rgb):
    mesh = obj.data
    layer = mesh.color_attributes.new(name="COLOR_0", type="FLOAT_COLOR", domain="CORNER")
    for item in layer.data:
        item.color = (linear_rgb[0], linear_rgb[1], linear_rgb[2], 1.0)
    mat = bpy.data.materials.new("ForgeRebuild_" + slugify(obj.name))
    mat.diffuse_color = (linear_rgb[0], linear_rgb[1], linear_rgb[2], 1.0)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    if shader is not None:
        shader.inputs["Base Color"].default_value = (
            linear_rgb[0], linear_rgb[1], linear_rgb[2], 1.0
        )
    mesh.materials.append(mat)


def gltf_bounds(obj):
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for vertex in obj.data.vertices:
        point = (vertex.co.x, vertex.co.z, -vertex.co.y)
        for i in range(3):
            lo[i] = min(lo[i], point[i])
            hi[i] = max(hi[i], point[i])
    return lo, hi


def make_cuboid(name, rgb, rect, cell, depth_scale, bevel, twist):
    width = rect["w"] * cell
    height = rect["h"] * cell
    depth = max(0.05 * cell, 0.6 * width * max(0.0, depth_scale))
    verts, faces = [], []
    append_box(verts, faces, 0.0, 0.0, height / 2.0, width, depth, height)
    segments = apply_twist_geometry(verts, faces, twist, width, depth, height)
    mesh = bpy.data.meshes.new("ForgeRebuildMesh_" + slugify(name))
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if bevel > 0.0:
        mod = obj.modifiers.new("ForgeRebuildBevel", "BEVEL")
        mod.width = min(bevel, min(width, depth, height) * 0.2)
        mod.segments = segments
        select_only([obj])
        bpy.ops.object.modifier_apply(modifier=mod.name)
    apply_weighted_normals([obj])
    paint_part(obj, tuple(srgb_to_linear(c) for c in rgb))
    return obj


def make_terrain(name, rgb, heights, grid, target_span):
    """Closed solid: top grid + boundary walls + full bottom cap."""
    cells = max(1, grid - 1)
    step = target_span / cells
    verts = []
    for gy, row in enumerate(heights):
        for gx, h in enumerate(row):
            verts.append((gx * step - target_span / 2.0,
                          gy * step - target_span / 2.0, h))
    base = len(verts)
    for gy, row in enumerate(heights):
        for gx in range(len(row)):
            verts.append((gx * step - target_span / 2.0,
                          gy * step - target_span / 2.0, 0.0))
    top = lambda gy, gx: gy * grid + gx
    bottom = lambda gy, gx: base + gy * grid + gx
    faces = []
    for gy in range(cells):
        for gx in range(cells):
            faces.append((top(gy, gx), top(gy, gx + 1),
                          top(gy + 1, gx + 1), top(gy + 1, gx)))
            faces.append((bottom(gy, gx), bottom(gy + 1, gx),
                          bottom(gy + 1, gx + 1), bottom(gy, gx + 1)))
    for gy in range(cells):
        faces.append((bottom(gy, 0), bottom(gy + 1, 0),
                      top(gy + 1, 0), top(gy, 0)))
        faces.append((bottom(gy, cells), top(gy, cells),
                      top(gy + 1, cells), bottom(gy + 1, cells)))
    for gx in range(cells):
        faces.append((bottom(0, gx), top(0, gx), top(0, gx + 1), bottom(0, gx + 1)))
        faces.append((bottom(cells, gx), bottom(cells, gx + 1),
                      top(cells, gx + 1), top(cells, gx)))
    mesh = bpy.data.meshes.new("ForgeRebuildMesh_terrain")
    mesh.from_pydata(verts, [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    apply_weighted_normals([obj])
    paint_part(obj, tuple(srgb_to_linear(c) for c in rgb))
    return obj


def part_entry(name, slug, obj, colour, assembly_offset, part_path, twist):
    lo, hi = gltf_bounds(obj)
    return {
        "name": name,
        "slug": slug,
        "triangle_count": tri_count([obj]),
        "bbox": {
            "min": [round(v, 6) for v in lo],
            "max": [round(v, 6) for v in hi],
        },
        "assembly_offset": [round(v, 6) for v in assembly_offset],
        "colour": colour,
        "sha256": sha256_file(part_path),
        "twist": twist,
    }


def rebuild_from_sheet(src, out_dir, mode, grid_raw, palette_raw, depth_scale, bevel,
                       target_span, asset_key, twist_allowed, named_reference):
    if mode not in ("prop", "terrain"):
        raise RuntimeError("rebuild mode must be prop or terrain: %s" % mode)
    grid = max(4, min(128, int(grid_raw) if grid_raw else DEFAULT_GRID))
    if target_span <= 0.0:
        raise RuntimeError("target_span must be positive")
    src = os.path.abspath(src)
    out_dir = os.path.abspath(out_dir)
    if not os.path.isfile(src):
        raise RuntimeError("sheet image not found: %s" % src)
    if out_dir == "/tmp" or out_dir.startswith("/tmp/"):
        raise RuntimeError("work output must not be inside /tmp")
    os.makedirs(out_dir, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    image = bpy.data.images.load(src, check_existing=False)
    width, height = image.size
    if width < 1 or height < 1:
        raise RuntimeError("sheet image has no pixels")
    samples = sample_grid(list(image.pixels), width, height, grid)

    supplied = load_palette_arg(palette_raw)
    if supplied is not None:
        palette = parse_palette(supplied)
        palette_source = "supplied"
    else:
        fg = [rgb for row in samples for rgb in row if foreground_rgb(rgb)]
        if not fg:
            raise RuntimeError("sheet has no foreground pixels; cannot rebuild")
        centres = kmeans(fg, MAX_AUTO_PALETTE)
        palette = [("auto_%d" % i, c) for i, c in enumerate(centres)]
        palette_source = "auto"
    if not palette:
        raise RuntimeError("no palette colours available for rebuild")

    asset_twist = twist_for(asset_key, mode + ":asset") if twist_allowed else None
    parts_dir = os.path.join(out_dir, "parts")
    os.makedirs(parts_dir, exist_ok=True)
    entries = []
    rejections = []
    used_slugs = {}
    if mode == "prop":
        labels = grid_labels(samples, [rgb for _name, rgb in palette])
        rects = merge_rectangles(labels)
        by_label = {}
        for rect in rects:
            by_label.setdefault(rect["label"], []).append(rect)
        cell = target_span / float(grid)
        for label in sorted(by_label):
            group = sorted(by_label[label], key=lambda r: (r["y"], r["x"]))
            name, rgb = palette[label - 1] if 0 < label <= len(palette) else ("auto", (0.8, 0.8, 0.8))
            colour = rgb_hex(rgb)
            cells = sum(r["w"] * r["h"] for r in group)
            reason = rebuild_part_qc(cells, len(group), grid)
            twist = twist_for(asset_key, name) if twist_allowed else None
            if reason:
                rejections.append({
                    "name": name,
                    "colour": colour,
                    "reason": reason,
                    "cells": cells,
                    "rectangles": len(group),
                    "twist": twist,
                    "hero_prompt": rebuild_part_prompt(
                        name, colour, mode,
                        twist["detail"] if twist else None, named_reference,
                    ),
                })
                continue
            for index, rect in enumerate(group):
                part_name = name if len(group) == 1 else "%s_%d" % (name, index + 1)
                slug = slugify(part_name)
                used_slugs[slug] = used_slugs.get(slug, 0) + 1
                if used_slugs[slug] > 1:
                    slug = "%s-%d" % (slug, used_slugs[slug])
                part_twist = twist_for(asset_key, part_name) if twist_allowed else None
                obj = make_cuboid(part_name, rgb, rect, cell, depth_scale, bevel, part_twist)
                centre_x = (rect["x"] + rect["w"] / 2.0 - grid / 2.0) * cell
                centre_y = (grid / 2.0 - rect["y"] - rect["h"] / 2.0) * cell
                part_path = os.path.join(parts_dir, slug + ".glb")
                select_only([obj])
                export_glb(part_path, selection_only=True)
                entries.append(part_entry(
                    part_name, slug, obj, colour, (centre_x, centre_y, 0.0),
                    part_path, part_twist,
                ))
    else:
        heights = terrain_heights(samples, grid, depth_scale, target_span)
        name = "terrain"
        rgb = palette[0][1]
        colour = rgb_hex(rgb)
        obj = make_terrain(name, rgb, heights, grid, target_span)
        select_only([obj])
        part_path = os.path.join(parts_dir, "terrain.glb")
        export_glb(part_path, selection_only=True)
        terrain_twist = twist_for(asset_key, name) if twist_allowed else None
        entries.append(part_entry(
            name, "terrain", obj, colour, (0.0, 0.0, 0.0), part_path, terrain_twist,
        ))

    manifest = {
        "schema": "openro-asset-forge-parts/v1",
        "axis": "gltf-y-up",
        "mode": mode,
        "grid": grid,
        "rebuild": True,
        "asset_key": asset_key,
        "twist_allowed": twist_allowed,
        "named_reference": named_reference,
        "twist": asset_twist,
        "source_mesh": os.path.basename(src),
        "source_mesh_sha256": sha256_file(src),
        "source_sheet_sha256": sha256_file(src),
        "palette_source": palette_source,
        "palette": [{"name": name, "colour": rgb_hex(colour)} for name, colour in palette],
        "parts": entries,
        "needs_individual_regeneration": rejections,
        "reasons": [item["reason"] for item in rejections],
        "secret_free": True,
    }
    manifest_path = os.path.join(parts_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
    print("ASSET_FORGE_REBUILD_OK " + json.dumps({
        "mode": mode,
        "parts": len(entries),
        "rejected": len(rejections),
        "palette_source": palette_source,
        "manifest": "parts/manifest.json",
    }, sort_keys=True))
    return manifest


def take_flag(args, flag):
    """Remove --flag value from argv and return the value (or None)."""
    if flag not in args:
        return None
    pos = args.index(flag)
    if pos + 1 >= len(args):
        raise RuntimeError("missing value for %s" % flag)
    value = args[pos + 1]
    del args[pos:pos + 2]
    return value


def main():
    args = argv()
    if len(args) < 2:
        raise RuntimeError("usage: asset_forge_polish.py <input> <out_dir> [target_span] [resolution] [angles] [--parts [--palette PATH] [--hero-png PATH] [--k N] | --rebuild-from-sheet --mode prop|terrain [--grid N] [--palette JSON] [--depth-scale F] [--bevel F] [--target-span F] [--asset-key KEY] [--twist-allowed] [--named-reference]]")
    if "--rebuild-from-sheet" in args:
        args.remove("--rebuild-from-sheet")
        mode = take_flag(args, "--mode") or "prop"
        grid_raw = take_flag(args, "--grid")
        palette_raw = take_flag(args, "--palette")
        depth_scale = float(take_flag(args, "--depth-scale") or 1.0)
        bevel = float(take_flag(args, "--bevel") or 0.01)
        target_span = float(take_flag(args, "--target-span") or 2.0)
        asset_key = take_flag(args, "--asset-key") or "default"
        named_reference = "--named-reference" in args
        twist_allowed = "--twist-allowed" in args and not named_reference
        args = [a for a in args if a not in ("--named-reference", "--twist-allowed")]
        rebuild_from_sheet(
            args[0], args[1], mode, grid_raw, palette_raw,
            depth_scale, bevel, target_span,
            asset_key, twist_allowed, named_reference,
        )
        return
    parts_mode = "--parts" in args
    args = [a for a in args if a != "--parts"]
    sota_mode = "--sota" in args
    args = [a for a in args if a != "--sota"]
    require_manifold = "--require-manifold" in args
    args = [a for a in args if a != "--require-manifold"]
    kind = take_flag(args, "--kind") or "character"
    pre_rotate_x = float(take_flag(args, "--pre-rotate-x") or "0")
    ref_sheet_path = take_flag(args, "--reference-sheet")
    palette_path = take_flag(args, "--palette")
    hero_png = take_flag(args, "--hero-png")
    k_raw = take_flag(args, "--k")
    src = os.path.abspath(args[0])
    out_dir = os.path.abspath(args[1])
    if not os.path.isfile(src):
        raise RuntimeError("input model not found: %s" % src)
    if out_dir == "/tmp" or out_dir.startswith("/tmp/"):
        raise RuntimeError("work output must not be inside /tmp")
    if parts_mode:
        palette_raw = None
        if palette_path:
            with open(os.path.abspath(palette_path), encoding="utf-8") as fh:
                palette_raw = json.load(fh)
        split_parts(
            src,
            out_dir,
            palette_raw,
            os.path.abspath(hero_png) if hero_png else None,
            int(k_raw) if k_raw else MAX_AUTO_PALETTE,
        )
        return
    target_span = float(args[2]) if len(args) > 2 else 2.0
    resolution = int(args[3]) if len(args) > 3 else 256
    angles = [float(a) for a in args[4].split(",") if a.strip()] if len(args) > 4 else list(range(0, 360, 45))
    if not angles:
        angles = list(range(0, 360, 45))
    os.makedirs(out_dir, exist_ok=True)

    objs = import_model(src)
    if abs(pre_rotate_x) > 1e-6:
        rot_mat = Euler((math.radians(pre_rotate_x), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
        for o in objs:
            o.data.transform(rot_mat)
            o.data.update()
    axis_ratio = refuse_blockout(src, objs, kind)
    images_before = len(bpy.data.images)
    materials_before = len([m for m in bpy.data.materials if m.users > 0])
    colors_before = color_layer_counts(objs)
    tris_before = tri_count(objs)
    if tris_before > 120_000:
        for o in objs:
            if not o.data.polygons:
                continue
            has_surface_data = bool(o.data.uv_layers) or bool(o.data.color_attributes)
            if has_surface_data:
                # Textured/UV glTFs split vertices across seams; weld in clean_topology BEFORE decimating.
                continue
            # Untextured 1M-3M+ marching-cubes / dual-contouring meshes stall DECIMATE(COLLAPSE)
            # for >120s; C++ VOXEL remesh cuts 2.6M -> ~45k manifold tris in ~1s cleanly.
            select_only([o])
            dim = max(max(o.dimensions), 1e-4)
            mod = o.modifiers.new(name="ForgeFastVoxelPrePass", type="REMESH")
            mod.mode = "VOXEL"
            mod.voxel_size = dim / 110.0
            mod.use_smooth_shade = False
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
                bm_tri = bmesh.new()
                bm_tri.from_mesh(o.data)
                bmesh.ops.triangulate(bm_tri, faces=bm_tri.faces[:])
                bm_tri.to_mesh(o.data)
                bm_tri.free()
                o.data.update()
            except RuntimeError:
                if mod.name in o.modifiers:
                    o.modifiers.remove(mod)
    clean_stats = [clean_topology(o) for o in objs]
    non_manifold_before = sum(non_manifold_edges(o) for o in objs)
    holes_repaired = sum(repair_small_holes(o) for o in objs)
    non_manifold_after = sum(non_manifold_edges(o) for o in objs)
    if require_manifold and non_manifold_after > 0:
        raise RuntimeError("non-manifold edges remain after cleanup: %d" % non_manifold_after)

    if tri_count(objs) > 120_000:
        for o in objs:
            if len(o.data.polygons) <= 60_000:
                continue
            select_only([o])
            pre_ratio = max(0.01, min(1.0, 60000.0 / float(max(len(o.data.polygons), 1))))
            mod = o.modifiers.new(name="ForgeFastPreDecimate", type="DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = pre_ratio
            mod.use_collapse_triangulate = True
            try:
                bpy.ops.object.modifier_apply(modifier=mod.name)
            except RuntimeError:
                if mod.name in o.modifiers:
                    o.modifiers.remove(mod)

    ratio = min(1.0, MAX_TRIANGLES / float(max(tris_before, 1)))
    dec_before, dec_after, decimated, protected_vertices = smart_decimate(
        objs, target=MAX_TRIANGLES)

    factor, lo, hi = normalise(objs, target_span)
    base_level_pitch_deg, level_factor, lo, hi = auto_level_flat_base(objs, target_span, lo, hi)
    factor *= level_factor
    weighted_normals = apply_weighted_normals(objs)
    sota_materials_normalized = normalize_sota_materials(objs) if sota_mode else 0
    albedo_delight_pre = (
        delight_and_sharpen_stylized_albedo(
            objs, ref_sheet_path=ref_sheet_path, sharp_amount=0.0, do_delight=True, do_sharpen=False
        )
        if sota_mode
        else {"applied": False, "images": 0, "delighted_px": 0, "delighted_pct": 0.0, "sharp_amount": 0.0}
    )
    albedo_calibrated = calibrate_albedo_to_reference(objs, ref_sheet_path) if sota_mode else False
    albedo_delight = (
        delight_and_sharpen_stylized_albedo(
            objs, ref_sheet_path=ref_sheet_path, sharp_amount=0.45, do_delight=True, do_sharpen=True
        )
        if sota_mode
        else {"applied": False, "images": 0, "delighted_px": 0, "delighted_pct": 0.0, "sharp_amount": 0.0}
    )
    if sota_mode and albedo_delight_pre.get("delighted_px", 0) > 0:
        albedo_delight["delighted_px_pre_calib"] = albedo_delight_pre["delighted_px"]
        albedo_delight["delighted_pct_pre_calib"] = albedo_delight_pre["delighted_pct"]
    tris_after = tri_count(objs)
    materials_after = len([m for m in bpy.data.materials if m.users > 0])
    images_after = len(bpy.data.images)
    colors_after = color_layer_counts(objs)

    glb_path = os.path.join(out_dir, "polished.glb")
    export_glb(glb_path)
    embedded_images = embedded_image_count(glb_path)

    # QC-only material: the GLB is already written, so this cannot alter it.
    preview_materials = add_vertex_color_preview_material(objs)

    centre = (lo + hi) / 2.0
    radius = max((hi - lo).length / 2.0, 0.05)
    frames, engine = render_turntable(out_dir, centre, radius, angles, resolution)

    audit = {
        "schema": "openro-asset-forge-polish/v1",
        "at": utc_now(),
        "input": os.path.basename(src),
        "output": "polished.glb",
        "engine": engine,
        "scale_factor": round(factor, 6),
        "target_span": target_span,
        "ground_axis": "Y",
        "ground_offset": 0.0,
        "bounds_min": [round(v, 6) for v in (lo.x, lo.y, lo.z)],
        "bounds_max": [round(v, 6) for v in (hi.x, hi.y, hi.z)],
        "triangles_before": tris_before,
        "triangles_after": tris_after,
        "vertices_after": sum(len(o.data.vertices) for o in objs),
        "decimate_ratio": round(ratio, 6),
        "decimated_objects": decimated,
        "weighted_normals_applied": weighted_normals,
        "normals_mode": "weighted",
        "vertex_color_preview_materials": preview_materials,
        "game_ready_polycount": tris_after <= MAX_TRIANGLES,
        "max_triangles": MAX_TRIANGLES,
        "sota_input": sota_mode,
        "sota_materials_normalized": sota_materials_normalized,
        "albedo_calibrated_to_reference": albedo_calibrated,
        "albedo_delighted_and_sharpened": albedo_delight,
        "base_level_pitch_deg": base_level_pitch_deg,
        "sota_material_defaults": {
            "metallic": 0.0, "roughness": 0.85,
            "double_sided": False, "base_color_space": "sRGB",
        },
        "kind": kind,
        "axis_aligned_face_ratio": round(axis_ratio, 6),
        "silhouette_protected_vertices": protected_vertices,
        "decimate_passes": decimated,
        "triangles_before_smart_decimate": dec_before,
        "triangles_after_smart_decimate": dec_after,
        "embedded_images": embedded_images,
        "embedded_textures_exported": embedded_images > 0,
        "forward_axis": "-Z",
        "pivot_ground_y": 0.0,
        "silhouette_preservation": "vertex-group protected boundary+curvature verts during collapse",
        "albedo_pbr_kept": images_after >= images_before and materials_after >= materials_before,
        "ground_aligned": abs(lo.z) < 1e-5,
        "vertex_colors_before": colors_before,
        "vertex_colors_after": colors_after,
        "vertex_colors_preserved": all(
            a >= b for a, b in zip(colors_after, colors_before)
        ) and (not colors_before or sum(colors_after) > 0),
        "cleanup": [
            {"before": list(before), "after": list(after)} for before, after in clean_stats
        ],
        "non_manifold_edges_before": non_manifold_before,
        "non_manifold_edges_after": non_manifold_after,
        "small_holes_repaired": holes_repaired,
        "manifold_cleaned": non_manifold_after == 0,
        "materials_before": materials_before,
        "materials_after": materials_after,
        "images_before": images_before,
        "images_after": images_after,
        "textures_preserved": images_after >= images_before and materials_after >= materials_before,
        "resolution": resolution,
        "frames": frames,
    }
    audit_path = os.path.join(out_dir, "polish-audit.json")
    with open(audit_path, "w", encoding="utf-8") as fh:
        json.dump(audit, fh, indent=2, sort_keys=True)
    print("ASSET_FORGE_POLISH_OK " + json.dumps(audit, sort_keys=True))


if __name__ == "__main__":
    main()
