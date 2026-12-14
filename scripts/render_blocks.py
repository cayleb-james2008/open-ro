"""Draw a stud block list the way StudBlocks.luau builds it, from two angles.

blender -b --factory-startup -P render_blocks.py -- blocks.json out.png
A block is [x, y, z, w, h, d, "#hex", "s"|"n"]: y is up, -z is the front, 1 unit is 1 stud.
"""
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

src, out = (Path(a).resolve() for a in sys.argv[sys.argv.index("--") + 1:][:2])
STUD = Path(__file__).resolve().parents[1] / "skills/openro-quality/roblox-voxel-forge/stud_face.png"
FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def linear(h):
    return [(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)] + [1]


bpy.ops.wm.read_factory_settings(use_empty=True)
stud = bpy.data.images.load(str(STUD)) if STUD.is_file() else None
materials = {}


def material(colour, glow):
    if (colour, glow) not in materials:
        m = materials[(colour, glow)] = bpy.data.materials.new(colour)
        m.use_nodes = True
        nodes, links = m.node_tree.nodes, m.node_tree.links
        bsdf = nodes["Principled BSDF"]
        bsdf.inputs["Roughness"].default_value = 0.55
        bsdf.inputs["Base Color"].default_value = linear(colour)
        if glow:
            bsdf.inputs["Emission Color"].default_value = linear(colour)
            bsdf.inputs["Emission Strength"].default_value = 1.2
        elif stud:
            tex, mix = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeMixRGB")
            tex.image = stud
            mix.inputs[1].default_value = linear(colour)
            links.new(tex.outputs["Color"], mix.inputs[2])
            links.new(tex.outputs["Alpha"], mix.inputs[0])
            links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    return materials[(colour, glow)]


low, high = Vector((1e9,) * 3), Vector((-1e9,) * 3)
for x, y, z, w, h, d, colour, kind in json.loads(src.read_text()):
    lo, size = Vector((x, z, y)), Vector((w, d, h))  # Blender is z-up
    verts = [lo + Vector((size.x * i, size.y * j, size.z * k)) for k in (0, 1) for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))]
    mesh = bpy.data.meshes.new("b")
    mesh.from_pydata(verts, [], FACES)
    uv = mesh.uv_layers.new()
    for poly in mesh.polygons:
        axis = max(range(3), key=lambda a: abs(poly.normal[a]))
        a, b = [i for i in range(3) if i != axis]
        for li in poly.loop_indices:
            p = mesh.vertices[mesh.loops[li].vertex_index].co - lo
            uv.data[li].uv = (p[a], p[b])  # one stud per unit
    mesh.materials.append(material(colour, kind == "n"))
    bpy.context.collection.objects.link(bpy.data.objects.new("b", mesh))
    low = Vector(map(min, low, lo))
    high = Vector(map(max, high, lo + size))

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = scene.render.resolution_y = 700
scene.view_settings.view_transform = "Standard"
world = scene.world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = linear("#8FCBFF")
world.node_tree.nodes["Background"].inputs[1].default_value = 0.9
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 2.2
sun.rotation_euler = (0.8, 0.25, -0.5)
scene.collection.objects.link(sun)
cam = scene.camera = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
cam.data.lens = 50
centre, radius = (low + high) / 2, max((high - low).length / 2, 1)

shots = []
for i, direction in enumerate((Vector((0.45, -1, 0.35)), Vector((-0.9, -0.6, 0.75)))):  # front-right, high-left
    cam.location = centre + direction.normalized() * radius * 2.9
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(out.with_name(f"{out.stem}_{i}.png"))
    bpy.ops.render.render(write_still=True)
    shots.append(scene.render.filepath)

pair = bpy.data.images.new("pair", 1400, 700)
pixels = [0.0] * (1400 * 700 * 4)
for i, path in enumerate(shots):
    part = list(bpy.data.images.load(path).pixels)
    for row in range(700):
        start = (row * 1400 + i * 700) * 4
        pixels[start:start + 2800] = part[row * 2800:(row + 1) * 2800]
    Path(path).unlink()
pair.pixels = pixels
pair.filepath_raw = str(out)
pair.file_format = "PNG"
pair.save()
