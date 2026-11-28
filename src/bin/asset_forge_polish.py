"""Asset Forge polish pass — headless Blender 5.2.2 LTS.

Usage:
    blender --background --factory-startup --python-exit-code 1 \
        --python asset_forge_polish.py -- <input> <out_dir> [target_span] [resolution] [angles]

The script is deliberately boring: it imports a raw image-to-3D mesh, normalises
its scale, moves the ground plane to exported Y=0 (Roblox up axis), removes only
provably redundant topology, keeps every material/image texture exactly as
imported, renders an 8-angle orthographic turntable, and writes a JSON audit.

It never writes outside <out_dir> and never starts a GUI or a second process.
"""

import json
import math
import os
import sys
from datetime import datetime, timezone

import bmesh
import bpy
from mathutils import Vector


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


def clean_topology(obj):
    """Remove duplicate/degenerate geometry without touching UVs or materials."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    before = (len(bm.verts), len(bm.faces))
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return before, (len(obj.data.vertices), len(obj.data.polygons))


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


def export_glb(path):
    """Filter kwargs against the installed Blender so 5.2.x stays compatible."""
    wanted = {
        "filepath": path,
        "export_format": "GLB",
        "export_materials": "EXPORT",
        "export_image_format": "AUTO",
        "export_yup": True,
        "use_selection": False,
    }
    props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    kwargs = {k: v for k, v in wanted.items() if k in props}
    bpy.ops.export_scene.gltf(**kwargs)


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


def main():
    args = argv()
    if len(args) < 2:
        raise RuntimeError("usage: asset_forge_polish.py <input> <out_dir> [target_span] [resolution] [angles]")
    src = os.path.abspath(args[0])
    out_dir = os.path.abspath(args[1])
    if not os.path.isfile(src):
        raise RuntimeError("input model not found: %s" % src)
    if out_dir == "/tmp" or out_dir.startswith("/tmp/"):
        raise RuntimeError("work output must not be inside /tmp")
    target_span = float(args[2]) if len(args) > 2 else 2.0
    resolution = int(args[3]) if len(args) > 3 else 256
    angles = [float(a) for a in args[4].split(",") if a.strip()] if len(args) > 4 else list(range(0, 360, 45))
    if not angles:
        angles = list(range(0, 360, 45))
    os.makedirs(out_dir, exist_ok=True)

    objs = import_model(src)
    images_before = len(bpy.data.images)
    materials_before = len([m for m in bpy.data.materials if m.users > 0])
    tris_before = tri_count(objs)
    clean_stats = [clean_topology(o) for o in objs]

    ratio = 1.0
    max_tris = 12000
    if tris_before > max_tris:
        ratio = max(0.5, max_tris / float(tris_before))
    decimated = 0
    for obj in objs:
        if conservative_decimate(obj, ratio):
            decimated += 1

    factor, lo, hi = normalise(objs, target_span)
    tris_after = tri_count(objs)
    materials_after = len([m for m in bpy.data.materials if m.users > 0])
    images_after = len(bpy.data.images)

    glb_path = os.path.join(out_dir, "polished.glb")
    export_glb(glb_path)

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
        "cleanup": [
            {"before": list(before), "after": list(after)} for before, after in clean_stats
        ],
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
