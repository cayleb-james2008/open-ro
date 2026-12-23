"""Animated R6 blocky Roblox-style character rig for Blender."""

from __future__ import annotations

import math
from pathlib import Path

import bmesh
import bpy

from . import faces, poses, styles

apply_pose = poses.apply_pose

COLORS = {
    "light": (0.94, 0.80, 0.69), "tan": (0.85, 0.66, 0.50),
    "brown": (0.56, 0.37, 0.25), "pale": (0.95, 0.86, 0.80),
    "blue": (0.18, 0.48, 0.78), "navy": (0.11, 0.17, 0.30),
    "teal": (0.14, 0.48, 0.50), "yellow": (0.94, 0.78, 0.18),
    "red": (0.84, 0.20, 0.18), "crimson": (0.92, 0.08, 0.08),
    "green": (0.18, 0.56, 0.32), "orange": (0.90, 0.46, 0.16),
    "purple": (0.46, 0.28, 0.64), "pink": (0.92, 0.58, 0.66),
    "brown_dark": (0.30, 0.20, 0.13), "corduroy": (0.62, 0.38, 0.19),
    "charcoal": (0.16, 0.18, 0.23), "dark": (0.14, 0.16, 0.22),
    "gray": (0.48, 0.50, 0.55), "white": (0.92, 0.91, 0.90),
    "black": (0.08, 0.08, 0.10), "gold": (0.96, 0.76, 0.22),
    "silver": (0.84, 0.86, 0.88), "frost": (0.62, 0.82, 0.96),
}


def resolve_rgb(val, fallback: tuple[float, float, float]) -> tuple[float, float, float]:
    if isinstance(val, (list, tuple)) and len(val) == 3:
        return (float(val[0]), float(val[1]), float(val[2]))
    if isinstance(val, str):
        key = val.strip().lower().replace(" ", "_")
        if key in COLORS:
            return COLORS[key]
        if key.startswith("#") and len(key) == 7:
            return tuple(int(key[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    return fallback


def beveled_box(name: str, size: tuple[float, float, float], bevel: float, segs: int,
                loc: tuple[float, float, float] = (0, 0, 0), mat=None, parent=None,
                style_name: str = "storybook-knit", outline_mat=None, outline_scale: float = 1.0) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=min(bevel, min(size) * 0.28), segments=segs,
                    affect="EDGES", clamp_overlap=True)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    if mat is not None:
        obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    if outline_mat is not None:
        styles.add_outline(obj, style_name, outline_mat, scale=outline_scale)
    return obj


def _teardrop(name: str, radius: float, height: float, mat, parent,
              loc: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=12, radius=radius)
    for v in bm.verts:
        u = max(0.0, min(1.0, (v.co.z / max(radius, 0.001) + 1.0) * 0.5))  # 0 bottom .. 1 tip
        taper = max(0.08, (1.0 - u) ** 0.78 * 1.18) if u > 0.35 else (0.85 + u * 0.55)
        v.co.x *= taper
        v.co.y *= taper * 0.92 + (u * u) * 0.06
        v.co.z = u * height
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.location = loc
    obj.data.materials.append(mat)
    obj.parent = parent
    return obj


def _face_material(name: str, img_path: Path, style_name: str) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(img_path), check_existing=False)
    tex.extension = "EXTEND"
    if style_name == "comic-block":
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = 0.95
        nt.links.new(tex.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    else:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        cfg = styles.preset(style_name)
        bsdf.inputs["Roughness"].default_value = 0.18 if style_name == "vinyl-toy" else max(0.38, cfg["roughness"] - 0.12)
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = cfg["specular"] * 0.7
        if "Coat Weight" in bsdf.inputs and cfg["coat"] > 0:
            bsdf.inputs["Coat Weight"].default_value = cfg["coat"] * 0.7
            bsdf.inputs["Coat Roughness"].default_value = cfg["coat_roughness"]
        if "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = cfg["sss"]
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_face_plane(name: str, img_path: Path, style_name: str, parent) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    hw, hh = 0.255, 0.255
    verts = [(-hw, -0.285, -hh), (hw, -0.285, -hh), (hw, -0.285, hh), (-hw, -0.285, hh)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for idx, uv in enumerate(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        uv_layer.data[idx].uv = uv
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(_face_material(f"{name}_mat", img_path, style_name))
    return obj


def _add_hair(hair_spec: str, hair_rgb, head, style_name: str, bevel: float, segs: int, outline_mat) -> None:
    if not hair_spec or hair_spec.lower() == "none":
        return
    hmat = styles.make_material(f"Hair_{head.name}", hair_rgb, style_name, kind="knit")
    low = hair_spec.lower()
    if "tuft" in low or "bald" in low:
        for sx in (-0.29, 0.29):
            t = beveled_box(f"{head.name}_side", (0.14, 0.26, 0.16), bevel * 0.65, segs,
                            (sx, 0.05, 0.08), hmat, head, style_name, outline_mat)
            t.rotation_euler = (0.12, -0.22 if sx < 0 else 0.22, 0.0)
        return
    beveled_box(f"{head.name}_hcap", (0.64, 0.62, 0.17), bevel * 0.85, segs, (0.0, 0.02, 0.26), hmat, head, style_name, outline_mat)
    beveled_box(f"{head.name}_hback", (0.62, 0.20, 0.44), bevel * 0.7, segs, (0.0, 0.24, 0.06), hmat, head, style_name, outline_mat)
    for idx, (ox, ang_y, rot_z) in enumerate(((-0.20, 0.26, -0.14), (-0.07, -0.18, 0.10), (0.07, 0.22, -0.10), (0.20, -0.28, 0.14))):
        tuft = beveled_box(f"{head.name}_bang{idx}", (0.16, 0.12, 0.20), bevel * 0.5, segs,
                           (ox, -0.255, 0.21), hmat, head, style_name, outline_mat)
        tuft.rotation_euler = (0.42, ang_y, rot_z)
    if "hoodie" in low or "bob" in low or "puffs" in low:
        for sx in (-0.30, 0.30):
            beveled_box(f"{head.name}_hside", (0.14, 0.34, 0.38), bevel * 0.7, segs,
                        (sx, 0.06, -0.02), hmat, head, style_name, outline_mat)


def _add_head_flame(name: str, parent, style_name: str, intensity: float) -> dict:
    """Two-layer sculpted glowing teardrop flame above a character's head."""
    flame_root = bpy.data.objects.new(f"{name}_flame_root", None)
    bpy.context.collection.objects.link(flame_root)
    flame_root.parent = parent
    flame_root.location = (0.0, 0.0, 0.36)
    sc = max(0.32, intensity)
    outer_m = styles.make_material(f"{name}_flame_out", (1.0, 0.22, 0.01), style_name,
                                   kind="glow", emission=3.4 * max(0.65, sc), alpha=0.72)
    inner_m = styles.make_material(f"{name}_flame_in", (1.0, 0.80, 0.12), style_name,
                                   kind="glow", emission=6.4 * max(0.75, sc), alpha=1.0)
    _teardrop(f"{name}_flame_outer", 0.21, 0.56, outer_m, flame_root, (0.0, 0.0, 0.0))
    _teardrop(f"{name}_flame_inner", 0.125, 0.34, inner_m, flame_root, (0.0, -0.02, 0.05))
    ld = bpy.data.lights.new(f"{name}_flame_light", type="POINT")
    ld.color = (1.0, 0.64, 0.20)
    ld.energy = 38.0 * sc
    ld.shadow_soft_size = 0.28
    light = bpy.data.objects.new(f"{name}_flame_light", ld)
    bpy.context.collection.objects.link(light)
    light.parent = flame_root
    light.location = (0.0, -0.18, 0.24)
    return {"root": flame_root, "light": ld, "base_energy": ld.energy, "base_scale": sc}


def _add_keeper_details(name: str, spec: dict, head, style_name: str, bv: float, segs: int, outline_mat) -> None:
    if spec.get("beard"):
        bmat = styles.make_material(f"{name}_beard", (0.90, 0.90, 0.92), style_name, kind="knit")
        beveled_box(f"{name}_beard_top", (0.48, 0.18, 0.16), bv * 0.7, segs, (0.0, -0.25, -0.24), bmat, head, style_name, outline_mat)
        beveled_box(f"{name}_beard_mid", (0.38, 0.16, 0.20), bv * 0.7, segs, (0.0, -0.26, -0.38), bmat, head, style_name, outline_mat)
        beveled_box(f"{name}_beard_tip", (0.24, 0.14, 0.16), bv * 0.6, segs, (0.0, -0.25, -0.51), bmat, head, style_name, outline_mat)
        beveled_box(f"{name}_mustache", (0.36, 0.11, 0.08), bv * 0.4, segs, (0.0, -0.30, -0.11), bmat, head, style_name, outline_mat)
    if spec.get("glasses"):
        gmat = styles.make_material(f"{name}_glasses", (0.94, 0.76, 0.26), style_name, kind="metal", metallic=0.92, roughness=0.18)
        for sx in (-0.125, 0.125):
            bpy.ops.mesh.primitive_torus_add(major_radius=0.088, minor_radius=0.013, location=(sx, -0.305, 0.05), rotation=(math.pi / 2, 0, 0))
            rim = bpy.context.active_object
            rim.name = f"{name}_gl_{sx:.2f}"
            rim.data.materials.append(gmat)
            rim.parent = head
        beveled_box(f"{name}_gl_bridge", (0.09, 0.02, 0.02), 0.004, 1, (0.0, -0.305, 0.055), gmat, head)
        for sx in (-0.23, 0.23):
            beveled_box(f"{name}_gl_stem_{sx:.1f}", (0.02, 0.26, 0.02), 0.004, 1, (sx, -0.18, 0.055), gmat, head)


def build_character(name: str, spec: dict, style_name: str, outline_mat, tmp_dir: Path,
                    emotion: str = "neutral", talks: bool = False) -> dict:
    """Construct an animated R6 blocky character returning its transform handles."""
    cfg = styles.preset(style_name)
    bv, segs = cfg["bevel"], cfg["bevel_segments"]
    root = bpy.data.objects.new(f"Char_{name}", None)
    bpy.context.collection.objects.link(root)
    skin_rgb = resolve_rgb(spec.get("skin"), (0.94, 0.80, 0.69))
    skin_255 = tuple(int(max(0, min(255, round(c * 255)))) for c in skin_rgb)
    shirt_rgb = resolve_rgb(spec.get("shirt") or spec.get("sweater"), (0.20, 0.48, 0.76))
    pants_rgb = resolve_rgb(spec.get("pants"), (0.58, 0.36, 0.20))
    hair_rgb = resolve_rgb(spec.get("hair color"), (0.26, 0.18, 0.12))
    shirt_kind = "plaid" if spec.get("plaid") else ("knit" if spec.get("sweater") else "cloth")
    skin_m = styles.make_material(f"{name}_skin", skin_rgb, style_name, kind="skin")
    shirt_m = styles.make_material(f"{name}_shirt", shirt_rgb, style_name, kind=shirt_kind)
    pants_m = styles.make_material(f"{name}_pants", pants_rgb, style_name, kind="corduroy")
    boot_m = styles.make_material(f"{name}_boot", (0.34, 0.24, 0.16), style_name, kind="cloth")
    hips = bpy.data.objects.new(f"{name}_hips", None)
    bpy.context.collection.objects.link(hips)
    hips.parent, hips.location = root, (0.0, 0.0, 0.74)
    torso = beveled_box(f"{name}_torso", (0.76, 0.42, 0.76), bv, segs, (0.0, 0.0, 0.38), shirt_m, hips, style_name, outline_mat)
    belt_m = styles.make_material(f"{name}_belt", (0.28, 0.20, 0.14), style_name, kind="cloth")
    beveled_box(f"{name}_belt", (0.79, 0.45, 0.11), bv * 0.4, segs, (0.0, 0.0, -0.32), belt_m, torso, style_name, outline_mat)
    if spec.get("coat"):
        coat_m = styles.make_material(f"{name}_coat", resolve_rgb(spec.get("coat"), (0.14, 0.16, 0.22)), style_name, kind="cloth")
        beveled_box(f"{name}_coat_l", (0.36, 0.48, 0.84), bv * 0.7, segs, (-0.23, 0.01, -0.02), coat_m, torso, style_name, outline_mat)
        beveled_box(f"{name}_coat_r", (0.36, 0.48, 0.84), bv * 0.7, segs, (0.23, 0.01, -0.02), coat_m, torso, style_name, outline_mat)
    if spec.get("scarf"):
        scarf_m = styles.make_material(f"{name}_scarf", resolve_rgb(spec.get("scarf"), (0.82, 0.62, 0.20)), style_name, kind="knit")
        beveled_box(f"{name}_scarf_neck", (0.70, 0.50, 0.16), bv * 0.7, segs, (0.0, 0.0, 0.42), scarf_m, torso, style_name, outline_mat)
    head_piv = bpy.data.objects.new(f"{name}_head_piv", None)
    bpy.context.collection.objects.link(head_piv)
    head_piv.parent, head_piv.location = torso, (0.0, 0.0, 0.42)
    head = beveled_box(f"{name}_head", (0.58, 0.56, 0.56), bv * 1.15, segs, (0.0, 0.0, 0.28), skin_m, head_piv, style_name, outline_mat)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.056, location=(0.0, -0.30, -0.03))
    nose = bpy.context.active_object
    nose.name, nose.parent = f"{name}_nose", head
    nose.data.materials.append(skin_m)
    if style_name == "storybook-knit" and bool(spec.get("blush", True)):
        blush_m = styles.make_material(f"{name}_blush", (0.94, 0.56, 0.52), style_name, kind="skin")
        for sx in (-0.17, 0.17):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.068, location=(sx, -0.275, -0.07))
            ch = bpy.context.active_object
            ch.scale, ch.parent = (1.15, 0.42, 0.85), head
            ch.data.materials.append(blush_m)
    face_png = faces.draw_face(tmp_dir / f"{name}_{emotion}.png", emotion, skin=skin_255,
                               blush=bool(spec.get("blush", True)), freckles=bool(spec.get("freckles", False)),
                               talks=0.8 if talks else 0.0)
    _build_face_plane(f"{name}_face", face_png, style_name, head)
    _add_hair(str(spec.get("hair", "short")), hair_rgb, head, style_name, bv, segs, outline_mat)
    _add_keeper_details(name, spec, head, style_name, bv, segs, outline_mat)
    arms = {}
    for side, sx in (("l", -0.51), ("r", 0.51)):  # Snugly socketed shoulders with zero gap
        piv = bpy.data.objects.new(f"{name}_arm_{side}", None)
        bpy.context.collection.objects.link(piv)
        piv.parent, piv.location = torso, (sx, 0.0, 0.25)
        beveled_box(f"{name}_sleeve_{side}", (0.34, 0.34, 0.52), bv * 0.85, segs, (0.0, 0.0, -0.22), shirt_m, piv, style_name, outline_mat)
        beveled_box(f"{name}_hand_{side}", (0.30, 0.30, 0.22), bv * 0.8, segs, (0.0, 0.0, -0.54), skin_m, piv, style_name, outline_mat)
        arms[side] = piv
    legs = {}
    for side, sx in (("l", -0.20), ("r", 0.20)):
        piv = bpy.data.objects.new(f"{name}_leg_{side}", None)
        bpy.context.collection.objects.link(piv)
        piv.parent, piv.location = hips, (sx, 0.0, 0.0)
        beveled_box(f"{name}_pant_{side}", (0.35, 0.36, 0.54), bv * 0.8, segs, (0.0, 0.0, -0.27), pants_m, piv, style_name, outline_mat)
        beveled_box(f"{name}_boot_{side}", (0.38, 0.44, 0.22), bv * 0.65, segs, (0.0, -0.04, -0.63), boot_m, piv, style_name, outline_mat)
        legs[side] = piv
    flame_lvl = float(spec.get("flame", 0.0) or 0.0)
    flame = _add_head_flame(name, head, style_name, flame_lvl) if flame_lvl > 0 else None
    scale = float(spec.get("high", 1.0))
    root.scale = (scale, scale, scale)
    return {"root": root, "hips": hips, "torso": torso, "head": head_piv, "arms": arms, "legs": legs, "flame": flame, "scale": scale}
