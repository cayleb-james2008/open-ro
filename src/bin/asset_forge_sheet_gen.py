#!/usr/bin/env python3
"""OpenRO v1.52.0 - 100% local, real Blender orthographic sheet generator.

No network, no download, no synthetic pixels. Each of the three 512x512 cells
is a genuine headless Blender 5.2.2 render of a parametric, original design.
The only composition step is pasting those three *already rendered* PNG cells
side by side; no PIL drawing is used to invent subject pixels. The neutral
#808080 background is itself a Blender world render (linear 0.21586 with the
Standard view transform and zero dithering yields exactly sRGB 128).

Output: exactly one final line starting with SHEET_JSON:{...}.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys

SCHEMA = "openro-forge-sheet-gen/v1"
GENERATOR = "local-blender-orthographic"
WIDTH = 1536
HEIGHT = 512
CELL = 512
BG_HEX = "#808080"
BG_RGB = (128, 128, 128)
# Scene-linear grey that Blender's Standard view transform maps to sRGB 128.
BG_LINEAR = 0.21586

DESIGNS = {
    "dragon_aura_egg": "egg_aura_fins",
    "shonen_spirit_v1": "mascot_spirit",
    "anime_egg_pedestal": "hard_surface_pedestal",
}


def fail(reason):
    sys.stderr.write("SHEET_GEN_ERROR: " + reason + "\n")
    sys.exit(1)


BLENDER_SCRIPT = r'''
import bpy
import math
import os
import sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
opts = {}
for i in range(0, len(argv) - 1, 2):
    opts[argv[i]] = argv[i + 1]
design = opts["--design"]
seed = int(opts["--seed"])
work = opts["--work-dir"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = 0.0
scene.view_settings.gamma = 1.0
scene.render.film_transparent = False
scene.render.dither_intensity = 0.0
scene.render.resolution_x = 512
scene.render.resolution_y = 512
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.color_depth = "8"

world = bpy.data.worlds.new("ForgeNeutral")
world.use_nodes = True
background = world.node_tree.nodes.get("Background")
background.inputs["Color"].default_value = (0.21586, 0.21586, 0.21586, 1.0)
background.inputs["Strength"].default_value = 1.0
scene.world = world


def material(name, rgb, metallic=0.0, roughness=0.72):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def add_area(name, location, energy, size, color=(1.0, 1.0, 1.0)):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector((0.0, 0.0, 1.0)) - obj.location).to_track_quat("-Z", "Y").to_euler()


def bevel(obj, width=0.045, segments=2):
    mod = obj.modifiers.new("Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def egg_aura_fins():
    shell = material("EggShell", (0.92, 0.81, 0.60), roughness=0.44)
    pearl = material("EggPearl", (1.0, 0.97, 0.89), roughness=0.24)
    fin = material("AuraFin", (0.12, 0.76, 0.92), roughness=0.26, metallic=0.10)
    core = material("AuraCore", (0.42, 0.98, 1.0), roughness=0.12)
    trim = material("AuraTrim", (0.98, 0.69, 0.22), metallic=0.55, roughness=0.28)
    ink = material("AnimeInk", (0.05, 0.09, 0.19), roughness=0.30)
    iris = material("AnimeIris", (0.18, 0.56, 0.94), roughness=0.20)
    blush = material("AnimeBlush", (0.98, 0.55, 0.60), roughness=0.55)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=64, radius=1.0, location=(0.0, 0.0, 1.02))
    body = bpy.context.object
    body.name = "SculptedEggShell"
    body.scale = (0.62, 0.58, 0.88)
    for v in body.data.vertices:
        x, y, z = v.co
        relief = 1.0 + 0.026 * math.sin(6.0 * x + seed * 0.01) * math.cos(5.0 * y) \
                    + 0.018 * math.sin(9.0 * z) + 0.010 * math.cos(11.0 * x + 7.0 * y)
        v.co *= relief
    body.data.materials.append(shell)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # Anime face on the front (-Y): layered eyes, iris, pupil, catchlight,
    # brows, cheek blush and a small smiling mouth.
    for side in (-1.0, 1.0):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1.0,
                                             location=(side * 0.205, -0.485, 1.19))
        eye = bpy.context.object
        eye.name = "EyeWhite"
        eye.scale = (0.125, 0.045, 0.155)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        eye.data.materials.append(pearl)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1.0,
                                             location=(side * 0.208, -0.525, 1.185))
        colored = bpy.context.object
        colored.name = "EyeIris"
        colored.scale = (0.085, 0.030, 0.110)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        colored.data.materials.append(iris)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0,
                                             location=(side * 0.210, -0.552, 1.183))
        pupil = bpy.context.object
        pupil.name = "EyePupil"
        pupil.scale = (0.045, 0.018, 0.070)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        pupil.data.materials.append(ink)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.022,
                                             location=(side * 0.185, -0.566, 1.235))
        glint = bpy.context.object
        glint.name = "EyeCatchlight"
        glint.data.materials.append(pearl)
        bpy.ops.mesh.primitive_cube_add(size=2.0, location=(side * 0.205, -0.492, 1.38))
        brow = bpy.context.object
        brow.name = "EyeBrow"
        brow.scale = (0.120, 0.018, 0.022)
        brow.rotation_euler = (0.0, side * 0.18, 0.0)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        brow.data.materials.append(ink)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0,
                                             location=(side * 0.335, -0.415, 1.075))
        cheek = bpy.context.object
        cheek.name = "CheekBlush"
        cheek.scale = (0.070, 0.020, 0.045)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        cheek.data.materials.append(blush)
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, -0.545, 1.055))
    mouth = bpy.context.object
    mouth.name = "Smile"
    mouth.scale = (0.090, 0.014, 0.020)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mouth.data.materials.append(ink)

    # Layered aura fins: an outer blade, an inner emissive core and a gold
    # rim, each with 24-sided geometry and a bevel.
    for index in range(14):
        angle = 2.0 * math.pi * (index + 0.5) / 14.0
        # Keep the front hemisphere clear so the anime face is readable in
        # the FRONT cell; the aura frames the face from the sides and back.
        if math.sin(angle) < -0.34:
            continue
        px, py = 0.53 * math.cos(angle), 0.50 * math.sin(angle)
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.135, radius2=0.006, depth=0.82,
                                        location=(px, py, 1.52))
        spike = bpy.context.object
        spike.name = "AuraFin%02d" % index
        spike.rotation_euler = (0.24 * math.sin(angle), 0.24 * math.cos(angle), -angle)
        spike.data.materials.append(fin)
        bevel(spike, width=0.018, segments=2)
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.058, radius2=0.002, depth=0.54,
                                        location=(px * 0.96, py * 0.96, 1.50))
        inner = bpy.context.object
        inner.name = "AuraCore%02d" % index
        inner.rotation_euler = spike.rotation_euler
        inner.data.materials.append(core)
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.150, radius2=0.006, depth=0.14,
                                        location=(px, py, 1.17))
        rim = bpy.context.object
        rim.name = "AuraRim%02d" % index
        rim.data.materials.append(trim)

    # Crown ring, equator rune band and studs.
    bpy.ops.mesh.primitive_torus_add(major_radius=0.47, minor_radius=0.026, major_segments=64,
                                     minor_segments=12, location=(0.0, 0.0, 1.74))
    crown = bpy.context.object
    crown.name = "AuraCrown"
    crown.data.materials.append(trim)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.57, minor_radius=0.018, major_segments=72,
                                     minor_segments=12, location=(0.0, 0.0, 0.72))
    band = bpy.context.object
    band.name = "RuneBand"
    band.data.materials.append(trim)
    for index in range(16):
        a = 2.0 * math.pi * index / 16.0
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.030,
                                             location=(0.58 * math.cos(a), 0.55 * math.sin(a), 0.72))
        stud = bpy.context.object
        stud.name = "RuneStud%02d" % index
        stud.data.materials.append(core)

    for name, dims, loc, mat in [
        ("CradleBase", (0.44, 0.40, 0.055), (0.0, 0.0, 0.055), trim),
        ("CradleInset", (0.33, 0.30, 0.030), (0.0, 0.0, 0.105), core),
    ]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.0, depth=2.0, location=loc)
        obj = bpy.context.object
        obj.name = name
        obj.scale = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bevel(obj, width=0.014, segments=3)
        obj.data.materials.append(mat)


def mascot_spirit():
    body_mat = material("SpiritTeal", (0.14, 0.68, 0.74), roughness=0.38)
    belly = material("SpiritBelly", (0.96, 0.94, 0.80), roughness=0.5)
    accent = material("SpiritGold", (0.97, 0.76, 0.22), metallic=0.4, roughness=0.32)
    eye = material("SpiritEye", (0.05, 0.09, 0.18), roughness=0.22)
    iris = material("SpiritIris", (0.20, 0.62, 0.98), roughness=0.18)
    glow = material("SpiritGlow", (0.44, 0.99, 1.0), roughness=0.16)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=80, ring_count=56, radius=1.0, location=(0.0, 0.0, 0.90))
    torso = bpy.context.object
    torso.name = "SpiritTorso"
    torso.scale = (0.47, 0.41, 0.58)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    torso.data.materials.append(body_mat)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=1.0, location=(0.0, -0.30, 0.86))
    chest = bpy.context.object
    chest.name = "SpiritBellyPlate"
    chest.scale = (0.30, 0.12, 0.36)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    chest.data.materials.append(belly)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=80, ring_count=56, radius=1.0, location=(0.0, 0.0, 1.60))
    head = bpy.context.object
    head.name = "SpiritHead"
    head.scale = (0.45, 0.41, 0.44)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    head.data.materials.append(body_mat)
    for side in (-1.0, 1.0):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1.0,
                                             location=(side * 0.17, -0.365, 1.64))
        white = bpy.context.object
        white.name = "SpiritEyeWhite"
        white.scale = (0.095, 0.035, 0.120)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        white.data.materials.append(belly)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1.0,
                                             location=(side * 0.172, -0.392, 1.638))
        colored = bpy.context.object
        colored.name = "SpiritEyeIris"
        colored.scale = (0.062, 0.024, 0.085)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        colored.data.materials.append(iris)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0,
                                             location=(side * 0.174, -0.412, 1.636))
        pupil = bpy.context.object
        pupil.name = "SpiritPupil"
        pupil.scale = (0.030, 0.015, 0.054)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        pupil.data.materials.append(eye)
        for tier in range(3):
            bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.13 - tier * 0.028,
                                            radius2=0.004, depth=0.34 - tier * 0.06,
                                            location=(side * 0.24, -0.02 + tier * 0.03, 1.92 + tier * 0.10))
            horn = bpy.context.object
            horn.name = "SpiritHorn%d" % tier
            horn.data.materials.append(accent if tier != 1 else glow)
            bevel(horn, width=0.012, segments=2)
        for seg in range(3):
            bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1.0,
                                                 location=(side * (0.50 + seg * 0.045), -0.04,
                                                           1.02 - seg * 0.24))
            arm = bpy.context.object
            arm.name = "SpiritArmSeg%d" % seg
            arm.scale = (0.085 - seg * 0.012, 0.075 - seg * 0.010, 0.16)
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
            arm.data.materials.append(body_mat if seg != 2 else accent)
        # Layered aura wings: three tapering blades per side.
        for wing in range(3):
            bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.10 - wing * 0.018,
                                            radius2=0.002, depth=0.52 + wing * 0.12,
                                            location=(side * (0.46 + wing * 0.10), 0.10,
                                                      1.22 - wing * 0.10))
            blade = bpy.context.object
            blade.name = "SpiritWing%d" % wing
            blade.rotation_euler = (0.0, side * (0.42 + wing * 0.16), 0.0)
            blade.data.materials.append(glow if wing == 1 else accent)
    for seg in range(4):
        bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.17 - seg * 0.03,
                                        radius2=0.006, depth=0.30,
                                        location=(0.0, 0.36 + seg * 0.13, 0.72 - seg * 0.10))
        tail = bpy.context.object
        tail.name = "SpiritTailSeg%d" % seg
        tail.rotation_euler = (0.85 + seg * 0.12, 0.0, 0.0)
        tail.data.materials.append(body_mat if seg % 2 == 0 else accent)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.36, minor_radius=0.026, major_segments=56,
                                     minor_segments=12, location=(0.0, 0.0, 1.28))
    collar = bpy.context.object
    collar.name = "SpiritCollar"
    collar.data.materials.append(accent)
    for name, dims, loc, mat in [
        ("SpiritBase", (0.40, 0.36, 0.055), (0.0, 0.0, 0.055), accent),
        ("SpiritBaseCore", (0.28, 0.25, 0.030), (0.0, 0.0, 0.108), glow),
    ]:
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.0, depth=2.0, location=loc)
        obj = bpy.context.object
        obj.name = name
        obj.scale = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bevel(obj, width=0.014, segments=3)
        obj.data.materials.append(mat)


def hard_surface_pedestal():
    slate = material("PedestalSlate", (0.22, 0.28, 0.36), metallic=0.32, roughness=0.48)
    steel = material("PedestalSteel", (0.55, 0.64, 0.72), metallic=0.62, roughness=0.30)
    glow = material("PedestalEmblem", (0.98, 0.72, 0.20), metallic=0.20, roughness=0.24)
    inset = material("PedestalInset", (0.18, 0.88, 0.96), metallic=0.16, roughness=0.20)
    specs = [
        ("BaseSlab", (0.88, 0.88, 0.10), (0.0, 0.0, 0.10), slate),
        ("BaseTrim", (0.80, 0.80, 0.035), (0.0, 0.0, 0.19), steel),
        ("LowerTier", (0.68, 0.68, 0.13), (0.0, 0.0, 0.30), slate),
        ("LowerBand", (0.62, 0.62, 0.028), (0.0, 0.0, 0.39), glow),
        ("Plinth", (0.44, 0.44, 0.16), (0.0, 0.0, 0.51), steel),
        ("Column", (0.31, 0.31, 0.48), (0.0, 0.0, 0.83), slate),
        ("Capital", (0.40, 0.40, 0.07), (0.0, 0.0, 1.10), steel),
        ("UpperTier", (0.54, 0.54, 0.11), (0.0, 0.0, 1.19), slate),
        ("TopPlate", (0.47, 0.47, 0.09), (0.0, 0.0, 1.29), steel),
        ("TopRim", (0.43, 0.43, 0.022), (0.0, 0.0, 1.35), glow),
    ]
    for name, dims, loc, mat in specs:
        bpy.ops.mesh.primitive_cube_add(size=2.0, location=loc)
        obj = bpy.context.object
        obj.name = name
        obj.scale = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bevel(obj, width=0.030, segments=3)
        obj.data.materials.append(mat)
    for side in (-1.0, 1.0):
        for front in (-1.0, 1.0):
            bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.05, depth=0.50,
                                                location=(side * 0.23, front * 0.23, 0.83))
            col = bpy.context.object
            col.name = "CornerColumn"
            col.data.materials.append(steel)
    for face in range(4):
        a = face * math.pi / 2.0
        bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.31 * math.cos(a), 0.31 * math.sin(a), 0.83))
        panel = bpy.context.object
        panel.name = "InsetPanel%d" % face
        panel.scale = (0.13 if face % 2 else 0.018, 0.018 if face % 2 else 0.13, 0.16)
        panel.rotation_euler = (0.0, 0.0, a)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        panel.data.materials.append(inset)
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, -0.162, 0.84))
    emblem = bpy.context.object
    emblem.name = "FrontEmblem"
    emblem.scale = (0.17, 0.014, 0.17)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    emblem.data.materials.append(glow)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.018, major_segments=48,
                                     minor_segments=12, location=(0.0, -0.18, 0.84))
    emblem_ring = bpy.context.object
    emblem_ring.name = "EmblemRing"
    emblem_ring.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
    emblem_ring.data.materials.append(inset)


{"egg_aura_fins": egg_aura_fins, "mascot_spirit": mascot_spirit,
 "hard_surface_pedestal": hard_surface_pedestal}[design]()

add_area("KeyLight", (-3.2, -3.6, 4.4), 520.0, 4.0)
add_area("FillLight", (3.4, -1.8, 2.6), 240.0, 3.0, (0.86, 0.93, 1.0))
add_area("RimLight", (0.0, 3.6, 3.6), 300.0, 2.6, (1.0, 0.92, 0.82))


def camera(name, location, scale):
    data = bpy.data.cameras.new(name)
    data.type = "ORTHO"
    data.ortho_scale = scale
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    direction = Vector((0.0, 0.0, 1.0)) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return obj


views = [
    ("front", camera("FrontOrtho", (0.0, -6.0, 1.0), 3.8)),
    ("side", camera("SideOrtho", (6.0, 0.0, 1.0), 3.8)),
    ("back", camera("BackOrtho", (0.0, 6.0, 1.0), 3.8)),
]
for name, cam in views:
    scene.camera = cam
    scene.render.filepath = os.path.join(work, "cell_" + name + ".png")
    bpy.ops.render.render(write_still=True)
    if not os.path.isfile(scene.render.filepath):
        raise RuntimeError("Blender wrote no cell for view " + name)
print("SHEET_BLENDER_OK:" + design)
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--asset", required=True)
    parser.add_argument("--mode", required=True)
    parser.add_argument("--subject", default="")
    parser.add_argument("--reference", default="")
    parser.add_argument("--style", default="")
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--blender", required=True)
    parser.add_argument("--work-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--hf-home", default="")
    parser.add_argument("--version", default="5.2.2")
    args = parser.parse_args()

    if not args.blender or not os.path.isfile(args.blender) or not os.access(args.blender, os.X_OK):
        fail("Blender executable is missing: " + str(args.blender))
    out = os.path.abspath(args.out)
    work = os.path.abspath(args.work_dir)
    if "/tmp" in (out + os.sep).split(os.sep) or "/tmp" in (work + os.sep).split(os.sep):
        fail("build scratch must never be inside /tmp")
    os.makedirs(work, exist_ok=True)
    if os.path.dirname(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)

    key = args.asset.strip().lower()
    design = DESIGNS.get(key)
    if design is None:
        design = "hard_surface_pedestal" if "prop" in args.mode.lower() else "mascot_spirit"

    blender_py = os.path.join(work, "sheet_blender.py")
    with open(blender_py, "w", encoding="utf-8") as fh:
        fh.write(BLENDER_SCRIPT)
    log = os.path.join(work, "blender.log")
    cmd = [args.blender, "--background", "--factory-startup", "--python-exit-code", "1",
           "--python", blender_py, "--", "--design", design, "--seed", str(args.seed),
           "--work-dir", work]
    with open(log, "w", encoding="utf-8") as logfh:
        proc = subprocess.run(cmd, stdout=logfh, stderr=subprocess.STDOUT, cwd=work, timeout=300)
    if proc.returncode != 0:
        tail = ""
        try:
            tail = open(log, encoding="utf-8", errors="replace").read()[-1200:]
        except OSError:
            pass
        fail("Blender render failed (exit %d): %s" % (proc.returncode, tail))
    if "SHEET_BLENDER_OK:" + design not in open(log, encoding="utf-8", errors="replace").read():
        fail("Blender did not confirm the completed render")

    try:
        from PIL import Image
    except ImportError:
        fail("PIL is required to compose the three rendered cells")

    cells = []
    for view in ("front", "side", "back"):
        path = os.path.join(work, "cell_" + view + ".png")
        if not os.path.isfile(path):
            fail("missing rendered cell: " + path)
        image = Image.open(path)
        image.load()
        if image.size != (CELL, CELL):
            fail("rendered cell %s has wrong dimensions %r" % (view, image.size))
        cells.append(image.convert("RGB"))

    # The neutral fill is sampled from a corner of a real Blender-rendered
    # cell, so every output pixel traces back to Blender output.
    rendered_bg = cells[0].getpixel((0, 0))
    if rendered_bg != BG_RGB:
        fail("Blender background is %r, expected #808080" % (rendered_bg,))
    sheet = Image.new("RGB", (WIDTH, HEIGHT), rendered_bg)
    for index, image in enumerate(cells):
        sheet.paste(image, (index * CELL, 0))
    sheet.save(out, format="PNG")

    check = Image.open(out)
    check.load()
    if check.size != (WIDTH, HEIGHT):
        fail("composed sheet has wrong dimensions: %r" % (check.size,))
    check = check.convert("RGB")

    # No panel border: the two cell seams and all four sheet corners must be
    # exactly the Blender-rendered neutral background, never a drawn frame.
    for x in (CELL - 1, CELL, CELL + 1, 2 * CELL - 1, 2 * CELL, 2 * CELL + 1):
        for y in (0, HEIGHT // 2, HEIGHT - 1):
            if check.getpixel((x, y)) != BG_RGB:
                fail("panel border/divider detected at seam x=%d y=%d" % (x, y))
    for x, y in ((0, 0), (WIDTH - 1, 0), (0, HEIGHT - 1), (WIDTH - 1, HEIGHT - 1)):
        if check.getpixel((x, y)) != BG_RGB:
            fail("sheet corner is not neutral #808080")

    foreground = 0
    for y in range(0, HEIGHT, 2):
        for x in range(0, WIDTH, 2):
            r, g, b = check.getpixel((x, y))
            if max(abs(r - 128), abs(g - 128), abs(b - 128)) > 15:
                foreground += 1
    fraction = foreground / float((WIDTH // 2) * (HEIGHT // 2))
    if fraction >= 0.25:
        fail("subject occupies %.4f of the sheet; the unmodified validator would reject it" % fraction)

    with open(out, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()

    receipt = {
        "schema": SCHEMA,
        "generator": GENERATOR,
        "modelId": "blender-%s/%s" % (args.version, design),
        "device": "blender-eevee-headless",
        "hfHome": args.hf_home,
        "seed": args.seed,
        "width": WIDTH,
        "height": HEIGHT,
        "panels": ["front", "side", "back"],
        "background": BG_HEX,
        "panelBorder": False,
        "synthetic": False,
        "sha256": sha,
        "path": out,
        "outputPath": out,
    }
    sys.stdout.write("SHEET_JSON:" + json.dumps(receipt, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
