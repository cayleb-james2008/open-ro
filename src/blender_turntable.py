"""Headless Blender turntable renderer.

Usage:
    blender --background --factory-startup --python-exit-code 1 \
            --python blender_turntable.py -- <model.glb> <out_dir> <angle,angle,...> <size>

Renders an orthographic multi-angle contact sheet of a model with a transparent
film (so the caller can measure the silhouette) and writes `turntable.json`
describing the render, the model bounds and the engine that was used.

The script never writes outside <out_dir>.
"""

import json
import math
import os
import sys

import bpy
from mathutils import Vector


def argv():
    args = sys.argv
    if "--" in args:
        return args[args.index("--") + 1:]
    return []


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_model(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        try:
            bpy.ops.wm.obj_import(filepath=path)
        except AttributeError:
            bpy.ops.import_scene.obj(filepath=path)
    else:
        raise RuntimeError("unsupported model extension: %s" % ext)


def model_bounds():
    lo = Vector((1e18, 1e18, 1e18))
    hi = Vector((-1e18, -1e18, -1e18))
    found = False
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in bpy.context.scene.objects:
        if obj.type not in ("MESH", "CURVE", "SURFACE", "FONT"):
            continue
        found = True
        try:
            ev = obj.evaluated_get(deps)
            mesh = ev.to_mesh()
        except Exception:
            mesh = None
        if mesh is None or len(mesh.vertices) == 0:
            if mesh is not None:
                ev.to_mesh_clear()
            continue
        for v in mesh.vertices:
            w = obj.matrix_world @ v.co
            for i in range(3):
                lo[i] = min(lo[i], w[i])
                hi[i] = max(hi[i], w[i])
        ev.to_mesh_clear()
    if not found:
        raise RuntimeError("no mesh objects found in the imported model")
    return lo, hi


def setup_world(strength=0.55):
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.06, 0.07, 0.10, 1.0)
        bg.inputs[1].default_value = strength


def setup_lights(center, radius):
    specs = [
        ("Key", (-1.6, -2.0, 1.8), 900.0, 2.2),
        ("Fill", (2.2, -1.2, 0.7), 320.0, 3.0),
        ("Rim", (0.4, 2.6, 1.4), 520.0, 2.4),
    ]
    for name, offset, energy, size in specs:
        data = bpy.data.lights.new(name=name, type="AREA")
        data.energy = energy
        data.size = size * max(radius, 0.2)
        obj = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = Vector(center) + Vector(offset) * max(radius, 0.2)
        direction = Vector(center) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_camera(center, radius, elevation_deg):
    data = bpy.data.cameras.new("Turntable")
    data.type = "ORTHO"
    data.ortho_scale = radius * 2.45
    obj = bpy.data.objects.new("Turntable", data)
    bpy.context.scene.collection.objects.link(obj)
    cam = obj
    cam.location = Vector(center) + Vector((0.0, -radius * 3.2, radius * math.tan(math.radians(elevation_deg))))
    direction = Vector(center) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    return cam


def pick_engine():
    scene = bpy.context.scene
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH", "CYCLES"):
        try:
            scene.render.engine = engine
            return engine
        except Exception:
            continue
    return scene.render.engine


def configure_render(engine, size):
    scene = bpy.context.scene
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    if engine == "CYCLES":
        scene.cycles.samples = 24
        scene.cycles.device = "CPU"
    elif engine == "BLENDER_WORKBENCH":
        shading = scene.display.shading
        shading.light = "STUDIO"
        shading.studio_light = "Default"
        shading.color_type = "MATERIAL"
        shading.show_shadows = True
        shading.show_cavity = True
    else:
        try:
            scene.eevee.taa_render_samples = 16
        except Exception:
            pass


def main():
    args = argv()
    if len(args) < 4:
        raise RuntimeError("usage: blender_turntable.py <model> <out_dir> <angles> <size>")
    model_path = os.path.abspath(args[0])
    out_dir = os.path.abspath(args[1])
    angles = [float(a) for a in args[2].replace(" ", "").split(",") if a]
    size = int(args[3]) if len(args) > 3 else 320
    if not angles:
        angles = [0, 45, 90, 135, 180, 225, 270, 315]
    os.makedirs(out_dir, exist_ok=True)

    clear_scene()
    import_model(model_path)
    lo, hi = model_bounds()
    center = (lo + hi) / 2.0
    radius = max((hi - lo).length / 2.0, 0.05)

    setup_world()
    setup_lights(center, radius)
    cam = setup_camera(center, radius, 18.0)
    engine = pick_engine()
    configure_render(engine, size)

    frames = []
    for angle in angles:
        rad = math.radians(angle)
        offset = Vector((math.sin(rad), -math.cos(rad), 0.0)) * radius * 3.2
        cam.location = Vector(center) + offset
        direction = Vector(center) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        fname = "angle_%03d.png" % int(round(angle)) % 360
        bpy.context.scene.render.filepath = os.path.join(out_dir, fname)
        bpy.ops.render.render(write_still=True)
        frames.append({"angle": angle, "file": fname})

    tris = 0
    verts = 0
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        try:
            ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            mesh = ev.to_mesh()
        except Exception:
            mesh = None
        if mesh is None:
            continue
        mesh.calc_loop_triangles()
        tris += len(mesh.loop_triangles)
        verts += len(mesh.vertices)
        ev.to_mesh_clear()

    manifest = {
        "model": os.path.basename(model_path),
        "engine": engine,
        "resolution": size,
        "bounds_min": [lo.x, lo.y, lo.z],
        "bounds_max": [hi.x, hi.y, hi.z],
        "dimensions": [hi.x - lo.x, hi.y - lo.y, hi.z - lo.z],
        "radius": radius,
        "triangles": tris,
        "vertices": verts,
        "frames": frames,
    }
    with open(os.path.join(out_dir, "turntable.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
    print("TURNTABLE_OK " + json.dumps(manifest))


if __name__ == "__main__":
    main()
