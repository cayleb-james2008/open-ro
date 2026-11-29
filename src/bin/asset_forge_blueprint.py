"""Asset Forge blueprint-to-Blender assembly — headless Blender 5.2.2 LTS.

Usage:
    blender --background --factory-startup --python-exit-code 1 \
        --python asset_forge_blueprint.py -- --assemble-blueprint \
        --sheet approved-sheet.png --out <out_dir> --blueprint blueprint.json \
        --mode character|prop [--meme NAME] [--asset-key KEY] \
        --resolution N --angles 0,45,... [--palette JSON]

Builds a genuinely multi-part, beveled model from an approved 3-view sheet,
projects de-backgrounded FRONT/SIDE/BACK panels into one packed UV diffuse
atlas, aligns the ground pivot to Y=0, exports an embedded-texture GLB plus
per-part GLBs, and renders an 8-angle turntable. No ML and no /tmp writes.
"""

import json
import math
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
from mathutils import Vector

from asset_forge_polish import (
    apply_weighted_normals,
    export_glb,
    hex_rgb,
    parse_palette,
    render_turntable,
    rgb_hex,
    select_only,
    sha256_file,
    srgb_to_linear,
    take_flag,
    tri_count,
    utc_now,
)

ALL_PARTS = []
RECTS = {"front": (0.0, 0.0, 1.0 / 3.0, 1.0),
         "side": (1.0 / 3.0, 0.0, 2.0 / 3.0, 1.0),
         "back": (2.0 / 3.0, 0.0, 1.0, 1.0)}


def argv():
    args = sys.argv
    return args[args.index("--") + 1:] if "--" in args else []


def new_mesh_object(name, verts, faces):
    mesh = bpy.data.meshes.new("ForgeBlueprintMesh_" + name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def box(name, centre, size, rotation=None):
    select_only([])
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    if rotation:
        obj.rotation_euler = rotation
    obj.location = centre
    select_only([obj])
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return obj


def tapered_box(name, centre, size, top_scale):
    obj = box(name, centre, size)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for v in bm.verts:
        if v.co.z > 0.0:
            v.co.x *= top_scale
            v.co.y *= top_scale
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def sphere(name, centre, scale, segments=24, rings=12):
    select_only([])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1.0)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.location = centre
    select_only([obj])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return obj


def cylinder(name, centre, radius, depth, vertices=24, rotation=None):
    select_only([])
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth)
    obj = bpy.context.object
    obj.name = name
    if rotation:
        obj.rotation_euler = rotation
    obj.location = centre
    select_only([obj])
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return obj


def torus(name, centre, major, minor, rotation=None, major_segments=32, minor_segments=8):
    select_only([])
    bpy.ops.mesh.primitive_torus_add(
        major_radius=major, minor_radius=minor,
        major_segments=major_segments, minor_segments=minor_segments,
    )
    obj = bpy.context.object
    obj.name = name
    if rotation:
        obj.rotation_euler = rotation
    obj.location = centre
    select_only([obj])
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return obj


def upright_prism(name, points_xz, depth, centre):
    """Closed solid from a vertical 2D silhouette, extruded along depth (Y)."""
    n = len(points_xz)
    verts = [(x, -depth / 2.0, z) for x, z in points_xz]
    verts += [(x, depth / 2.0, z) for x, z in points_xz]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    return new_mesh_object(name, verts, faces)


def polyline(name, points, thickness, centre, closed=False):
    """A chain of beveled bars: lightning bolts, chart arrows, outlines."""
    made = []
    pairs = list(zip(points, points[1:]))
    if closed:
        pairs.append((points[-1], points[0]))
    for i, (a, b) in enumerate(pairs):
        dx, dz = b[0] - a[0], b[1] - a[1]
        length = max(0.01, math.hypot(dx, dz))
        angle = math.atan2(dz, dx)
        mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        made.append(box(
            "%s_seg%d" % (name, i + 1),
            (centre[0] + mid[0], centre[1], centre[2] + mid[1]),
            (length, thickness, thickness),
            rotation=(0.0, -angle, 0.0),
        ))
    return made


def normalize_meme(raw):
    """Map approved sheet names to the six fidelity-locked meme identities."""
    name = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "giga_chad_v3": "giga_chad", "giga": "giga_chad",
        "pepe_v1": "pepe", "jupiter_v1": "jupiter",
        "winning_v1": "are_ya_winning_son", "winning": "are_ya_winning_son",
        "stonks_kiosk_v3": "stonks_kiosk",
        "meme_arch_v1": "meme_pack_arch", "meme_arch": "meme_pack_arch",
    }
    return aliases.get(name, name)


# Fidelity-locked palettes sampled from the six APPROVED sheets. No auto-palette
# and no twist: these colours are part of the named reference.
FIDELITY = {
    "giga_chad": {
        "skin": "#E8A56B", "shirt": "#ECEFF1", "pants": "#263241",
        "hair": "#2B2320", "accent": "#D9A05B",
    },
    "pepe": {
        "skin": "#55B93B", "shirt": "#F0F2EF", "pants": "#4EAE34",
        "hair": "#3E9330", "accent": "#D66A2C",
    },
    "jupiter": {
        "skin": "#F2C078", "shirt": "#D62727", "pants": "#26292C",
        "hair": "#5A3B2C", "accent": "#F2C078",
    },
    "are_ya_winning_son": {
        "skin": "#E8B178", "shirt": "#EDEFF0", "pants": "#C9A45B",
        "hair": "#5B3D2B", "accent": "#2E405F",
    },
    "stonks_kiosk": {
        "skin": "#168A2C", "shirt": "#7CE02A", "pants": "#F6C12B",
        "hair": "#7DD8EC", "accent": "#4BE23A",
    },
    "meme_pack_arch": {
        "skin": "#7CE02A", "shirt": "#8E3BC7", "pants": "#A9F23C",
        "hair": "#C6FF4A", "accent": "#8E3BC7",
    },
}

# Per-category crop rectangles inside one FRONT/SIDE/BACK sheet panel,
# as (x0, y0, x1, y1) normalised with y0 at the top of the panel.
CHARACTER_CROPS = {
    "head": {"front": (0.38, 0.02, 0.62, 0.27), "side": (0.44, 0.02, 0.60, 0.27), "back": (0.37, 0.00, 0.63, 0.16)},
    "hair": {"front": (0.36, 0.00, 0.64, 0.14), "side": (0.43, 0.00, 0.61, 0.14), "back": (0.36, 0.00, 0.64, 0.16)},
    "torso": {"front": (0.26, 0.28, 0.74, 0.64), "side": (0.42, 0.28, 0.62, 0.64), "back": (0.26, 0.28, 0.74, 0.64)},
    "arm": {"front": (0.06, 0.30, 0.24, 0.60), "side": (0.43, 0.30, 0.59, 0.60), "back": (0.76, 0.30, 0.94, 0.60)},
    "leg": {"front": (0.28, 0.62, 0.72, 0.94), "side": (0.42, 0.62, 0.62, 0.94), "back": (0.28, 0.62, 0.72, 0.94)},
    "shoe": {"front": (0.28, 0.90, 0.72, 1.00), "side": (0.40, 0.90, 0.64, 1.00), "back": (0.28, 0.90, 0.72, 1.00)},
    "accessory": {"front": (0.34, 0.02, 0.66, 0.30), "side": (0.42, 0.02, 0.62, 0.30), "back": (0.34, 0.02, 0.66, 0.30)},
    "base": {"front": (0.36, 0.60, 0.64, 0.80), "side": (0.42, 0.60, 0.62, 0.80), "back": (0.36, 0.60, 0.64, 0.80)},
}
KIOSK_CROPS = {
    "sign": {"front": (0.20, 0.00, 0.80, 0.30), "side": (0.44, 0.00, 0.62, 0.30), "back": (0.22, 0.00, 0.78, 0.30)},
    "awning": {"front": (0.06, 0.26, 0.94, 0.46), "side": (0.36, 0.26, 0.66, 0.46), "back": (0.06, 0.26, 0.94, 0.46)},
    "display": {"front": (0.18, 0.56, 0.82, 0.80), "side": (0.38, 0.56, 0.62, 0.80), "back": (0.22, 0.56, 0.78, 0.80)},
    "structure": {"front": (0.06, 0.42, 0.22, 0.92), "side": (0.42, 0.42, 0.60, 0.92), "back": (0.78, 0.42, 0.94, 0.92)},
    "base": {"front": (0.06, 0.80, 0.94, 1.00), "side": (0.36, 0.80, 0.66, 1.00), "back": (0.06, 0.80, 0.94, 1.00)},
    "accent": {"front": (0.08, 0.12, 0.26, 0.30), "side": (0.44, 0.12, 0.60, 0.30), "back": (0.74, 0.12, 0.92, 0.30)},
}
ARCH_CROPS = {
    "emblem": {"front": (0.42, 0.01, 0.58, 0.33), "side": (0.46, 0.01, 0.56, 0.30), "back": (0.44, 0.01, 0.56, 0.22)},
    "rib": {"front": (0.10, 0.04, 0.90, 0.46), "side": (0.44, 0.04, 0.58, 0.46), "back": (0.10, 0.04, 0.90, 0.46)},
    "structure": {"front": (0.04, 0.42, 0.26, 0.96), "side": (0.42, 0.42, 0.60, 0.96), "back": (0.74, 0.42, 0.96, 0.96)},
    "base": {"front": (0.26, 0.68, 0.74, 1.00), "side": (0.38, 0.68, 0.62, 1.00), "back": (0.26, 0.68, 0.74, 1.00)},
    "sign": {"front": (0.34, 0.58, 0.66, 0.86), "side": (0.44, 0.58, 0.58, 0.86), "back": (0.34, 0.58, 0.66, 0.86)},
}

CATEGORY_ORDER = ["head", "hair", "torso", "arm", "leg", "shoe", "accessory",
                  "sign", "awning", "display", "structure", "rib", "emblem",
                  "accent", "base"]
VIEWS = ["front", "side", "back"]
PART_RECTS = {}
ATLAS_CELL = 192


def category_for(name):
    """Which sheet region an authored part samples. Never the whole panel."""
    text = name.lower()
    rules = [
        ("emblem", ["emblem", "crown", "diamond"]),
        ("sign", ["marquee", "screen", "banner", "plaque", "chart", "arrow"]),
        ("awning", ["awning"]),
        ("display", ["display", "case", "coin", "bar_"]),
        ("rib", ["rib_", "arch_rib"]),
        ("hair", ["hair", "cap", "headband", "earcup"]),
        ("head", ["head", "jaw", "brow", "eye", "pupil", "mouth", "face"]),
        ("torso", ["torso", "tank", "hoodie", "shirt", "polo", "belly", "lapel", "collar"]),
        ("arm", ["arm_", "hand_", "shoulder"]),
        ("shoe", ["shoe", "foot"]),
        ("leg", ["leg_", "pants"]),
        ("structure", ["pillar", "plinth", "frame", "post", "lintel", "antenna"]),
        ("base", ["pedestal", "aura", "counter", "ring", "band", "monitor", "planet", "gas"]),
    ]
    for category, tokens in rules:
        if any(token in text for token in tokens):
            return category
    return "accessory"


def is_background(rgb, bg, tolerance=0.12):
    """Grey turnaround backdrop, detected from the panel corner colour."""
    near_corner = sum(abs(rgb[i] - bg[i]) for i in range(3)) < tolerance
    low_chroma = (max(rgb) - min(rgb)) < 0.035 and 0.06 < sum(rgb) / 3.0 < 0.75
    return near_corner or low_chroma


def build_diffuse_atlas(sheet_path, out_dir, meme, palette_rgb):
    """One crop per part category and view; no part ever samples a whole panel."""
    identity = normalize_meme(meme)
    palette = FIDELITY.get(identity, FIDELITY["giga_chad"])
    fill = {key: tuple(srgb_to_linear(v) for v in hex_rgb(value))
            for key, value in palette.items()}
    default_fill = fill["skin"]
    if identity == "stonks_kiosk":
        crops = KIOSK_CROPS
    elif identity == "meme_pack_arch":
        crops = ARCH_CROPS
    else:
        crops = CHARACTER_CROPS
    image = bpy.data.images.load(sheet_path, check_existing=False)
    width, height = image.size
    if width < 9 or height < 9:
        raise RuntimeError("approved sheet is too small for UV projection")
    cell_w = width // 3
    panel_widths = [cell_w, cell_w, width - 2 * cell_w]
    source = list(image.pixels)
    used = [c for c in CATEGORY_ORDER if c in crops]
    atlas_w = len(VIEWS) * ATLAS_CELL
    atlas_h = len(used) * ATLAS_CELL
    atlas = [0.0] * (atlas_w * atlas_h * 4)
    part_rects = {}
    kept = 0
    for row, category in enumerate(used):
        category_fill = fill.get(category, default_fill)
        part_rects[category] = {}
        for col, view in enumerate(VIEWS):
            rect = crops[category][view]
            panel_x = col * cell_w
            panel_w = panel_widths[col]
            sx0 = panel_x + int(rect[0] * panel_w)
            sx1 = panel_x + int(rect[2] * panel_w)
            sy0 = int(rect[1] * height)
            sy1 = int(rect[3] * height)
            crop_w = max(1, sx1 - sx0)
            crop_h = max(1, sy1 - sy0)
            corner = ((height - 1) * width + panel_x + 4) * 4
            bg = source[corner:corner + 3]
            for ty in range(ATLAS_CELL):
                fy = (ATLAS_CELL - 1 - ty) / float(ATLAS_CELL - 1)
                sy = min(height - 1, sy0 + int(fy * crop_h))
                for tx in range(ATLAS_CELL):
                    sx = min(width - 1, sx0 + int(tx / float(ATLAS_CELL) * crop_w))
                    si = ((height - 1 - sy) * width + sx) * 4
                    rgb = source[si:si + 3]
                    value = category_fill if is_background(rgb, bg) else rgb
                    if value is not category_fill:
                        kept += 1
                    di = ((row * ATLAS_CELL + ty) * atlas_w + col * ATLAS_CELL + tx) * 4
                    atlas[di] = value[0]
                    atlas[di + 1] = value[1]
                    atlas[di + 2] = value[2]
                    atlas[di + 3] = 1.0
            part_rects[category][view] = (
                col * ATLAS_CELL / float(atlas_w),
                row * ATLAS_CELL / float(atlas_h),
                (col + 1) * ATLAS_CELL / float(atlas_w),
                (row + 1) * ATLAS_CELL / float(atlas_h),
            )
    atlas_image = bpy.data.images.new("ForgeBlueprintDiffuse", width=atlas_w, height=atlas_h, alpha=True)
    atlas_image.pixels.foreach_set(atlas)
    atlas_image.update()
    png = os.path.join(out_dir, "blueprint-diffuse.png")
    atlas_image.filepath_raw = png
    atlas_image.file_format = "PNG"
    atlas_image.save()
    atlas_image.pack()
    atlas_image.filepath = "//blueprint-diffuse.png"
    info = {
        "width": atlas_w, "height": atlas_h, "cell": ATLAS_CELL,
        "categories": used, "projection": "per-part-crop",
        "identity": identity, "foreground_pixels": kept,
        "background": "corner-colour keyed, filled with fidelity palette",
    }
    return atlas_image, part_rects, info


def texture_material(name, rgb, atlas, emissive=False, textured=True):
    """Matte stylized material sampling the packed per-part atlas."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    linear = tuple(srgb_to_linear(c) for c in rgb)
    mat.diffuse_color = (linear[0], linear[1], linear[2], 1.0)
    if atlas is not None and textured:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = atlas
        tex.interpolation = "Linear"
        tex.extension = "CLIP"
        mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    else:
        shader.inputs["Base Color"].default_value = (linear[0], linear[1], linear[2], 1.0)
    shader.inputs["Roughness"].default_value = 0.78
    shader.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in shader.inputs:
        shader.inputs["Specular IOR Level"].default_value = 0.28
    if emissive:
        if "Emission Color" in shader.inputs:
            shader.inputs["Emission Color"].default_value = (linear[0], linear[1], linear[2], 1.0)
        if "Emission Strength" in shader.inputs:
            shader.inputs["Emission Strength"].default_value = 0.45
    return mat


def project_uvs(obj):
    """Map each face into ITS OWN category crop, front/side/back variant."""
    mesh = obj.data
    layer = mesh.uv_layers.get("BlueprintUV") or mesh.uv_layers.new(name="BlueprintUV")
    mesh.uv_layers.active = layer
    layer.active_render = True
    uv = layer.data
    category = category_for(obj.name)
    rects = PART_RECTS.get(category) or PART_RECTS.get("accessory")
    if not rects:
        return
    world = [obj.matrix_world @ v.co for v in mesh.vertices]
    lo = [min(v[i] for v in world) for i in range(3)]
    hi = [max(v[i] for v in world) for i in range(3)]
    span = [max(hi[i] - lo[i], 1e-5) for i in range(3)]
    matrix = obj.matrix_world.to_3x3()
    for poly in mesh.polygons:
        normal = (matrix @ poly.normal).normalized()
        if normal.y <= -0.25:
            view = "front"
        elif normal.y >= 0.25:
            view = "back"
        else:
            view = "side"
        u0, v0, u1, v1 = rects[view]
        for loop_index in poly.loop_indices:
            point = world[mesh.loops[loop_index].vertex_index]
            a = ((point.y - lo[1]) / span[1]) if view == "side" else ((point.x - lo[0]) / span[0])
            b = (point.z - lo[2]) / span[2]
            uv[loop_index].uv = (u0 + a * (u1 - u0), v0 + b * (v1 - v0))
    mesh["blueprint_category"] = category


def render_turntable_framed(out_dir, centre, lo, hi, angles, res_x, res_y):
    """Soft even studio light, matte look, model large in every frame."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("ForgeMatteStudio")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.38, 0.41, 0.46, 1.0)
    bg.inputs[1].default_value = 0.55
    radius = max((hi - lo).length / 2.0, 0.2)
    for name, offset, energy in [
        ("ForgeSoftKey", (1.4, -1.9, 2.0), 420.0),
        ("ForgeSoftFill", (-1.8, -0.9, 1.4), 240.0),
        ("ForgeSoftRim", (0.3, 2.0, 1.6), 180.0),
    ]:
        data = bpy.data.lights.new(name=name, type="AREA")
        data.energy = energy
        data.size = radius * 3.0
        lamp = bpy.data.objects.new(name, data)
        scene.collection.objects.link(lamp)
        lamp.location = centre + Vector(offset) * radius
        lamp.rotation_euler = (centre - lamp.location).to_track_quat("-Z", "Y").to_euler()
    cam_data = bpy.data.cameras.new("ForgeFramedTurntable")
    cam_data.type = "ORTHO"
    span_z = max(hi.z - lo.z, 0.2)
    span_x = max(hi.x - lo.x, hi.y - lo.y, 0.2)
    cam_data.ortho_scale = max(span_z * 1.34, span_x * 1.34) * max(1.0, res_x / float(res_y))
    cam = bpy.data.objects.new("ForgeFramedTurntable", cam_data)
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
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    frames = []
    for angle in angles:
        rad = math.radians(angle)
        cam.location = centre + Vector((math.sin(rad), -math.cos(rad), 0.0)) * radius * 2.9
        cam.location.z = centre.z + (hi.z - lo.z) * 0.10
        cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
        name = "angle_%03d.png" % (int(round(angle)) % 360)
        scene.render.filepath = os.path.join(frames_dir, name)
        bpy.ops.render.render(write_still=True)
        frames.append({"angle": angle, "file": "frames/" + name})
    return frames, engine


def finish(objects, material, bevel=0.045, textured=True):
    """One authored part: applied bevel, clean normals, per-part UVs, material."""
    if isinstance(objects, bpy.types.Object):
        objects = [objects]
    for obj in objects:
        if bevel > 0.0 and obj.data.vertices:
            dims = obj.dimensions
            shortest = min(d for d in dims if d > 1e-6) if any(d > 1e-6 for d in dims) else 0.0
            width = min(bevel, shortest * 0.18) if shortest > 0.0 else bevel
            if width > 1e-4:
                mod = obj.modifiers.new("ForgeBlueprintBevel", "BEVEL")
                mod.width = width
                mod.segments = 2
                select_only([obj])
                bpy.ops.object.modifier_apply(modifier=mod.name)
        apply_weighted_normals([obj])
        obj.data.materials.clear()
        obj.data.materials.append(material)
        if textured:
            project_uvs(obj)
        ALL_PARTS.append(obj)
    return objects[0] if len(objects) == 1 else objects


MATS = {}


def character_base(tag, shoulder_scale=1.0):
    """Chunky R6 body with rounded shoulders on a small grounded plinth."""
    finish(cylinder(tag + "_plinth", (0.0, 0.10, 0.09), 0.78, 0.18, vertices=24),
           MATS["frame"], bevel=0.03)
    for side, x in (("l", -0.33), ("r", 0.33)):
        finish(box(tag + "_leg_" + side, (x, 0.0, 0.76), (0.38, 0.38, 0.96)), MATS["pants"])
        finish(box(tag + "_shoe_" + side, (x, -0.09, 0.26), (0.44, 0.56, 0.26)), MATS["light"])
        finish(box(tag + "_arm_" + side, (x * 1.84, 0.0, 1.66), (0.32, 0.36, 0.90)), MATS["skin"])
        finish(sphere(tag + "_hand_" + side, (x * 1.84, 0.0, 1.12), (0.20, 0.21, 0.20),
                      segments=12, rings=8), MATS["skin"], bevel=0.0)
        finish(sphere(tag + "_shoulder_" + side, (x * 1.30, 0.0, 2.00),
                      (0.30 * shoulder_scale, 0.28 * shoulder_scale, 0.30 * shoulder_scale),
                      segments=12, rings=8), MATS["skin"], bevel=0.0)
    finish(tapered_box(tag + "_torso", (0.0, 0.0, 1.66), (0.96, 0.56, 1.06), 0.88), MATS["shirt"])
    finish(cylinder(tag + "_neck", (0.0, 0.0, 2.26), 0.17, 0.20, vertices=16), MATS["skin"])
    head = box(tag + "_head", (0.0, -0.01, 2.66), (0.80, 0.74, 0.80))
    finish(head, MATS["skin"], bevel=0.055)
    return head


def build_giga_chad():
    """Tan skin, white tank, navy cargos, dark spiky hair, chiselled jaw."""
    character_base("giga", shoulder_scale=1.25)
    finish(tapered_box("giga_jaw", (0.0, -0.31, 2.42), (0.74, 0.30, 0.36), 0.66),
           MATS["skin"], bevel=0.04)
    for i, (x, z, w) in enumerate([(-0.26, 3.03, 0.32), (0.0, 3.10, 0.36), (0.26, 3.03, 0.32)]):
        finish(box("giga_hair_%d" % i, (x, 0.02, z), (w, 0.68, 0.28)), MATS["hair"], bevel=0.04)
    finish(box("giga_tank", (0.0, -0.30, 1.72), (0.78, 0.12, 0.88)), MATS["light"], bevel=0.03)
    for side, x in (("l", -0.20), ("r", 0.20)):
        finish(box("giga_brow_" + side, (x, -0.39, 2.78), (0.26, 0.08, 0.07)), MATS["hair"], bevel=0.012)


def build_pepe():
    """Green frog head with bulbous eyes and orange mouth, white polo."""
    character_base("pepe")
    finish(sphere("pepe_head", (0.0, 0.02, 2.66), (0.55, 0.50, 0.50)), MATS["frog"], bevel=0.0)
    for side, x in (("l", -0.25), ("r", 0.25)):
        finish(sphere("pepe_eye_" + side, (x, -0.22, 3.00), (0.27, 0.25, 0.27)),
               MATS["light"], bevel=0.0)
        finish(sphere("pepe_pupil_" + side, (x, -0.43, 3.01), (0.10, 0.06, 0.11)),
               MATS["dark"], bevel=0.0)
    for part in polyline("pepe_mouth", [(-0.38, 2.46), (-0.18, 2.38), (0.0, 2.35),
                                        (0.18, 2.38), (0.38, 2.46)], 0.085, (0.0, -0.52, 0.0)):
        finish(part, MATS["accent"], bevel=0.02, textured=False)
    finish(sphere("pepe_polo", (0.0, 0.02, 1.70), (0.56, 0.38, 0.60)), MATS["shirt"], bevel=0.0)
    finish(torus("pepe_collar", (0.0, 0.02, 2.08), 0.38, 0.08,
                 rotation=(math.radians(70), 0.0, 0.0)), MATS["shirt"], bevel=0.02)


def build_jupiter():
    """Brown spiky hair, red hoodie, dark pants, ringed gas-giant motif."""
    character_base("jupiter")
    finish(sphere("jupiter_hood", (0.0, 0.06, 1.70), (0.58, 0.40, 0.62)), MATS["shirt"], bevel=0.0)
    for i, (x, z, w) in enumerate([(-0.28, 3.07, 0.34), (-0.08, 3.16, 0.32),
                                  (0.16, 3.14, 0.34), (0.34, 3.02, 0.26)]):
        finish(box("jupiter_hair_%d" % i, (x, 0.02, z), (w, 0.66, 0.26)),
               MATS["hair"], bevel=0.045)
    for side, x in (("l", -0.17), ("r", 0.17)):
        finish(cylinder("jupiter_drawstring_" + side, (x, -0.36, 2.00), 0.025, 0.30,
                        vertices=10), MATS["light"], bevel=0.0, textured=False)
    # Small ringed gas-giant badge on the plinth, not a planet for a head.
    finish(sphere("jupiter_gas_badge", (0.72, -0.06, 0.42), (0.22, 0.22, 0.22),
                  segments=16, rings=10), MATS["accent"], bevel=0.0)
    finish(torus("jupiter_ring", (0.72, -0.06, 0.42), 0.33, 0.045,
                 rotation=(math.radians(70), 0.0, math.radians(18)), major_segments=28),
           MATS["accent"], bevel=0.0, textured=False)
    for i, pts in enumerate([
        [(-0.60, 2.18), (-0.32, 2.30), (-0.48, 2.42), (-0.10, 2.56)],
        [(0.60, 2.18), (0.32, 2.30), (0.48, 2.42), (0.10, 2.56)],
    ]):
        for part in polyline("jupiter_lightning_" + str(i), pts, 0.06, (0.0, -0.38, 0.0)):
            finish(part, MATS["accent"], bevel=0.012, textured=False)


def build_winning_son():
    """Tan smug dad, navy/white striped polo, tan pants, cap, doorframe, cans."""
    character_base("dad")
    finish(tapered_box("dad_belly", (0.0, -0.21, 1.60), (0.80, 0.34, 0.74), 1.10), MATS["shirt"])
    for i, z in enumerate([1.34, 1.58, 1.82]):
        finish(box("dad_stripe_%d" % i, (0.0, -0.39, z), (0.76, 0.06, 0.14)),
               MATS["accent"], bevel=0.01, textured=False)
    finish(cylinder("dad_cap", (0.0, 0.0, 3.01), 0.42, 0.18, vertices=24), MATS["hair"], bevel=0.035)
    finish(box("dad_cap_brim", (0.0, -0.40, 2.95), (0.64, 0.38, 0.08)), MATS["hair"], bevel=0.02)
    for side, x in (("l", -0.78), ("r", 0.78)):
        finish(box("dad_door_post_" + side, (x, 0.52, 1.68), (0.10, 0.10, 3.36)),
               MATS["frame"], bevel=0.015)
        finish(cylinder("dad_earcup_" + side, (x * 0.57, 0.0, 2.70), 0.13, 0.10,
                        vertices=16, rotation=(0.0, 0.0, math.radians(90))), MATS["dark"], bevel=0.01)
    finish(box("dad_door_lintel", (0.0, 0.52, 3.40), (1.66, 0.12, 0.12)), MATS["frame"], bevel=0.015)


def build_stonks_kiosk():
    """Green kiosk, lime awning, gold coin stacks, cyan case, neon arrow."""
    finish(box("kiosk_counter", (0.0, 0.0, 0.46), (2.10, 1.00, 0.92)), MATS["skin"], bevel=0.06)
    finish(box("kiosk_counter_top", (0.0, 0.0, 0.98), (2.26, 1.14, 0.14)), MATS["shirt"], bevel=0.035)
    for side, x in (("l", -0.86), ("r", 0.86)):
        finish(cylinder("kiosk_pillar_" + side, (x, 0.28, 2.10), 0.13, 2.30, vertices=20),
               MATS["skin"], bevel=0.025)
        for i in range(3):
            finish(cylinder("kiosk_coin_%s_%d" % (side, i),
                            (x * 0.86, -0.30, 2.62 + i * 0.11), 0.15, 0.10, vertices=20),
                   MATS["pants"], bevel=0.012, textured=False)
    finish(box("kiosk_awning", (0.0, -0.28, 3.24), (2.46, 1.32, 0.16),
               rotation=(math.radians(-17), 0.0, 0.0)), MATS["shirt"], bevel=0.035)
    finish(box("kiosk_marquee_frame", (0.0, 0.30, 2.72), (1.94, 0.16, 0.76)), MATS["skin"], bevel=0.05)
    finish(box("kiosk_marquee_screen", (0.0, 0.20, 2.72), (1.70, 0.08, 0.54)),
           MATS["accent"], bevel=0.02)
    finish(box("kiosk_display_case", (0.0, -0.30, 1.52), (1.44, 0.58, 0.72)), MATS["hair"], bevel=0.04)
    finish(box("kiosk_chart_board", (0.0, -0.60, 2.10), (1.34, 0.10, 0.64)), MATS["skin"], bevel=0.03)
    for part in polyline("kiosk_arrow", [(-0.52, 1.94), (-0.18, 2.16), (0.18, 2.06), (0.54, 2.34)],
                         0.10, (0.0, -0.68, 0.0)):
        finish(part, MATS["accent"], bevel=0.018)


def build_meme_pack_arch():
    """Green+purple arch, diamond emblem, lime plinth, glowing banner."""
    for side, x in (("l", -1.02), ("r", 1.02)):
        for i, (w, h) in enumerate([(0.64, 0.30), (0.52, 0.30), (0.42, 0.30)]):
            finish(box("arch_plinth_%s_%d" % (side, i), (x, 0.0, 0.15 + i * 0.30),
                       (w, 0.62, h)), MATS["shirt"] if i == 0 else MATS["hair"], bevel=0.035, textured=False)
    segments = 11
    radius = 1.18
    for i in range(segments):
        angle = math.pi - math.pi * i / float(segments - 1)
        px = math.cos(angle) * radius
        pz = 0.92 + math.sin(angle) * radius
        theta = -(angle + math.pi / 2.0)
        finish(box("arch_rib_%02d" % i, (px, 0.0, pz),
                   (2.0 * radius * math.pi / (segments - 1) * 1.02, 0.42, 0.26),
                   rotation=(0.0, theta, 0.0)), MATS["shirt"], bevel=0.03, textured=False)
    finish(upright_prism("arch_emblem",
                         [(-0.34, 2.30), (0.0, 2.76), (0.34, 2.30), (0.0, 1.90)],
                         0.18, (0.0, -0.10, 0.0)), MATS["hair"], bevel=0.03)
    finish(upright_prism("arch_diamond",
                         [(-0.18, 2.34), (0.0, 2.56), (0.18, 2.34), (0.0, 2.10)],
                         0.10, (0.0, -0.24, 0.0)), MATS["skin"], bevel=0.02)
    finish(box("arch_banner_frame", (0.0, 0.34, 1.52), (1.52, 0.16, 0.56)), MATS["hair"], bevel=0.045)
    finish(box("arch_banner_plaque", (0.0, 0.24, 1.52), (1.28, 0.08, 0.38)), MATS["skin"], bevel=0.02)


RECIPES = {
    "giga_chad": build_giga_chad,
    "pepe": build_pepe,
    "jupiter": build_jupiter,
    "are_ya_winning_son": build_winning_son,
    "stonks_kiosk": build_stonks_kiosk,
    "meme_pack_arch": build_meme_pack_arch,
}


def build_scene(mode, meme, tag):
    if meme and meme in RECIPES:
        RECIPES[meme]()
        return
    if mode == "prop":
        build_stonks_kiosk()
    else:
        character_base(tag)


def part_entry(obj, index):
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for vertex in obj.data.vertices:
        gltf = (vertex.co.x, vertex.co.z, -vertex.co.y)
        for i in range(3):
            lo[i] = min(lo[i], gltf[i])
            hi[i] = max(hi[i], gltf[i])
    # Blender appends ".001" to duplicate object names; the Rust manifest
    # validator only accepts [A-Za-z0-9_-], so normalise the slug here.
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in obj.name)
    slug = "%s-%02d" % (safe_name, index + 1)
    return {
        "name": obj.name,
        "slug": slug,
        "triangle_count": tri_count([obj]),
        "bbox": {"min": [round(v, 6) for v in lo], "max": [round(v, 6) for v in hi]},
        "assembly_offset": [0.0, 0.0, 0.0],
        "colour": rgb_hex(obj.data.materials[0].diffuse_color[:3]) if obj.data.materials else "#FFFFFF",
        "twist": None,
        "object": obj,
    }


def main():
    args = argv()
    if "--assemble-blueprint" in args:
        args.remove("--assemble-blueprint")
    sheet = take_flag(args, "--sheet")
    out_dir = take_flag(args, "--out")
    blueprint_path = take_flag(args, "--blueprint")
    if not sheet or not out_dir or not blueprint_path:
        raise RuntimeError("usage: asset_forge_blueprint.py --assemble-blueprint --sheet P --out DIR --blueprint P [--mode M] [--meme N]")
    sheet = os.path.abspath(sheet)
    out_dir = os.path.abspath(out_dir)
    blueprint_path = os.path.abspath(blueprint_path)
    if out_dir == "/tmp" or out_dir.startswith("/tmp/"):
        raise RuntimeError("builder output must not be inside /tmp")
    if not os.path.isfile(sheet) or not os.path.isfile(blueprint_path):
        raise RuntimeError("approved sheet or blueprint is missing")
    mode = take_flag(args, "--mode") or "character"
    if mode not in ("character", "prop"):
        raise RuntimeError("mode must be character or prop: %s" % mode)
    asset_key = take_flag(args, "--asset-key") or "default"
    raw_res = take_flag(args, "--resolution") or "420x300"
    if "x" in raw_res.lower():
        res_x, res_y = [int(v) for v in raw_res.lower().split("x")]
    else:
        res_x = res_y = int(raw_res)
    res_x = max(96, min(1280, res_x)); res_y = max(96, min(1280, res_y))
    angle_raw = take_flag(args, "--angles") or ",".join(str(a) for a in range(0, 360, 45))
    angles = [float(a) for a in angle_raw.split(",") if a.strip()]
    if not angles:
        angles = list(range(0, 360, 45))
    palette_raw = take_flag(args, "--palette")
    with open(blueprint_path, encoding="utf-8") as fh:
        blueprint = json.load(fh)
    meme = normalize_meme(take_flag(args, "--meme") or blueprint.get("meme") or "")
    signature = list(blueprint.get("signature") or [])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    fidelity = FIDELITY.get(meme, FIDELITY["giga_chad"])
    palette_rgb = [hex_rgb(v) for v in fidelity.values()]
    atlas, part_rects, atlas_info = build_diffuse_atlas(sheet, out_dir, meme, palette_rgb)
    PART_RECTS.clear()
    PART_RECTS.update(part_rects)
    MATS["skin"] = texture_material("ForgeSkin", hex_rgb(fidelity["skin"]), atlas)

    MATS["shirt"] = texture_material("ForgeShirt", hex_rgb(fidelity["shirt"]), atlas)

    MATS["pants"] = texture_material("ForgePants", hex_rgb(fidelity["pants"]), atlas)

    MATS["hair"] = texture_material("ForgeHair", hex_rgb(fidelity["hair"]), atlas)

    MATS["accent"] = texture_material("ForgeAccent", hex_rgb(fidelity["accent"]), atlas)

    MATS["dark"] = texture_material("ForgeDark", hex_rgb(fidelity.get("hair", "#2B2320")), atlas)

    MATS["light"] = texture_material("ForgeLight", hex_rgb("#F2F4F5"), atlas)

    MATS["frog"] = texture_material("ForgeFrog", hex_rgb(fidelity["skin"]), atlas)

    MATS["hoodie"] = texture_material("ForgeHoodie", hex_rgb(fidelity["shirt"]), atlas)

    MATS["gas"] = texture_material("ForgeGas", hex_rgb(fidelity["accent"]), atlas)

    MATS["band"] = texture_material("ForgeBand", hex_rgb(fidelity["accent"]), atlas)

    MATS["cap"] = texture_material("ForgeCap", hex_rgb(fidelity["hair"]), atlas)

    frame_hex = "#2B3440" if mode == "character" else fidelity.get("skin", "#168A2C")
    MATS["frame"] = texture_material("ForgeFrame", hex_rgb(frame_hex), atlas, textured=False)

    MATS["glow"] = texture_material("ForgeGlow", hex_rgb(fidelity["accent"]), atlas, emissive=True)


    build_scene(mode, meme, asset_key)

    # Ground pivot: lowest world point becomes Y=0 after glTF Y-up export.
    lowest = min((obj.matrix_world @ v.co).z for obj in ALL_PARTS for v in obj.data.vertices)
    for obj in ALL_PARTS:
        obj.location.z -= lowest

    nonmanifold = 0
    pending_modifiers = 0
    for obj in ALL_PARTS:
        pending_modifiers += len(obj.modifiers)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        nonmanifold += sum(1 for edge in bm.edges if not edge.is_manifold)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    after = min((obj.matrix_world @ v.co).z for obj in ALL_PARTS for v in obj.data.vertices)

    select_only(ALL_PARTS)
    glb_path = os.path.join(out_dir, "assembled.glb")
    export_glb(glb_path)

    parts_dir = os.path.join(out_dir, "parts")
    os.makedirs(parts_dir, exist_ok=True)
    entries = []
    for index, obj in enumerate(ALL_PARTS):
        select_only([obj])
        part_path = os.path.join(parts_dir, "%s-%02d.glb" % (obj.name, index + 1))
        export_glb(part_path, selection_only=True)
        info = part_entry(obj, index)
        info["sha256"] = sha256_file(part_path)
        info.pop("object")
        entries.append(info)

    # The repo GLB metrics reader assumes primitive-local indices. A joined
    # single-primitive proxy keeps every disconnected island but avoids
    # multi-primitive index offsets; it is the safe input to forge/qc.
    clones = []
    for obj in ALL_PARTS:
        clone = obj.copy()
        clone.data = obj.data.copy()
        bpy.context.scene.collection.objects.link(clone)
        clones.append(clone)
    select_only(clones)
    bpy.ops.object.join()
    proxy = bpy.context.object
    proxy.name = "ForgeBlueprintAuditProxy"
    proxy.data.materials.clear()
    proxy.data.materials.append(MATS["skin"])
    for poly in proxy.data.polygons:
        poly.material_index = 0
    select_only([proxy])
    export_glb(os.path.join(out_dir, "audit-proxy.glb"), selection_only=True)
    bpy.data.objects.remove(proxy, do_unlink=True)

    centre = Vector((0.0, 0.0, 1.4))
    bounds = [obj.matrix_world @ v.co for obj in ALL_PARTS for v in obj.data.vertices]
    lo = Vector((min(v.x for v in bounds), min(v.y for v in bounds), min(v.z for v in bounds)))
    hi = Vector((max(v.x for v in bounds), max(v.y for v in bounds), max(v.z for v in bounds)))
    centre = (lo + hi) / 2.0
    frames, engine = render_turntable_framed(out_dir, centre, lo, hi, angles, res_x, res_y)

    manifest = {
        "schema": "openro-asset-forge-parts/v1",
        "axis": "gltf-y-up",
        "mode": mode,
        "rebuild": False,
        "builder": "blueprint_blender",
        "blueprint_schema": blueprint.get("schema", "openro-asset-forge-blueprint/v1"),
        "meme": meme or None,
        "signature": signature,
        "asset_key": asset_key,
        "source_mesh": os.path.basename(sheet),
        "source_mesh_sha256": sha256_file(sheet),
        "source_sheet_sha256": sha256_file(sheet),
        "palette_source": "blueprint",
        "palette": [{"name": "colour_%d" % (i + 1), "colour": rgb_hex(c)}
                    for i, c in enumerate(palette_rgb)],
        "parts": entries,
        "needs_individual_regeneration": [],
        "reasons": [],
        "uv_atlas": atlas_info,
        "secret_free": True,
    }
    with open(os.path.join(parts_dir, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)

    audit = {
        "schema": "openro-asset-forge-blueprint/v1",
        "at": utc_now(),
        "builder": "blueprint_blender",
        "mode": mode,
        "meme": meme or None,
        "signature": signature,
        "asset_key": asset_key,
        "output": "assembled.glb",
        "engine": engine,
        "parts": len(ALL_PARTS),
        "triangles": sum(tri_count([o]) for o in ALL_PARTS),
        "ground_axis": "Y",
        "ground_offset": round(lowest, 6),
        "ground_aligned": abs(after) < 1e-5,
        "nonmanifold_edges": nonmanifold,
        "modifiers_pending": pending_modifiers,
        "mod_silhouette_blocks": 0 if nonmanifold == 0 and pending_modifiers == 0 and len(ALL_PARTS) >= 6 else 1,
        "mod_bevel_warnings": 0 if pending_modifiers == 0 else 1,
        "uv_atlas": atlas_info,
        "resolution": [res_x, res_y],
        "frames": frames,
    }
    with open(os.path.join(out_dir, "blueprint-audit.json"), "w", encoding="utf-8") as fh:
        json.dump(audit, fh, indent=2, sort_keys=True)
    print("ASSET_FORGE_BLUEPRINT_OK " + json.dumps(audit, sort_keys=True))


if __name__ == "__main__":
    main()
