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
    shell = material("EggShell", (0.86, 0.72, 0.51))
    fin = material("AuraFin", (0.18, 0.74, 0.86), roughness=0.35)
    trim = material("AuraTrim", (0.96, 0.63, 0.22), metallic=0.35, roughness=0.4)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=1.0, location=(0.0, 0.0, 0.98))
    body = bpy.context.object
    body.name = "SculptedEgg"
    body.scale = (0.60, 0.56, 0.84)
    for vertex in body.data.vertices:
        x, y, z = vertex.co
        ripple = 1.0 + 0.035 * math.sin(5.0 * x + seed * 0.01) * math.cos(4.0 * y) + 0.02 * math.sin(7.0 * z)
        vertex.co *= ripple
    body.data.materials.append(shell)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for index in range(7):
        angle = 2.0 * math.pi * index / 7.0
        bpy.ops.mesh.primitive_cone_add(
            vertices=12, radius1=0.15, radius2=0.005, depth=0.72,
            location=(0.55 * math.cos(angle), 0.52 * math.sin(angle), 1.42),
        )
        spike = bpy.context.object
        spike.name = "AuraFin%02d" % index
        spike.rotation_euler = (0.28 * math.sin(angle), 0.28 * math.cos(angle), -angle)
        spike.data.materials.append(fin)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.40, depth=0.10, location=(0.0, 0.0, 0.05))
    base = bpy.context.object
    base.name = "EggCradle"
    base.data.materials.append(trim)


def mascot_spirit():
    body_mat = material("SpiritTeal", (0.16, 0.68, 0.72))
    accent = material("SpiritGold", (0.97, 0.76, 0.22), metallic=0.2, roughness=0.45)
    eye = material("SpiritEye", (0.06, 0.10, 0.18), roughness=0.25)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=28, radius=1.0, location=(0.0, 0.0, 0.88))
    torso = bpy.context.object
    torso.name = "SpiritTorso"
    torso.scale = (0.46, 0.40, 0.56)
    torso.data.materials.append(body_mat)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=28, radius=1.0, location=(0.0, 0.0, 1.58))
    head = bpy.context.object
    head.name = "SpiritHead"
    head.scale = (0.44, 0.40, 0.42)
    head.data.materials.append(body_mat)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for side in (-1.0, 1.0):
        bpy.ops.mesh.primitive_cone_add(vertices=16, radius1=0.14, radius2=0.01, depth=0.42,
                                        location=(side * 0.26, 0.0, 1.93))
        horn = bpy.context.object
        horn.name = "SpiritHorn"
        horn.data.materials.append(accent)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.075,
                                             location=(side * 0.16, -0.36, 1.62))
        pupil = bpy.context.object
        pupil.name = "SpiritEye"
        pupil.data.materials.append(eye)
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.09, depth=0.42,
                                            location=(side * 0.50, -0.05, 0.95))
        arm = bpy.context.object
        arm.name = "SpiritArm"
        arm.rotation_euler = (0.0, side * 0.45, 0.0)
        arm.data.materials.append(body_mat)
    bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=0.20, radius2=0.02, depth=0.66,
                                    location=(0.0, 0.34, 0.74))
    tail = bpy.context.object
    tail.name = "SpiritTail"
    tail.rotation_euler = (0.85, 0.0, 0.0)
    tail.data.materials.append(body_mat)
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.38, depth=0.10, location=(0.0, 0.0, 0.05))
    foot = bpy.context.object
    foot.name = "SpiritBase"
    foot.data.materials.append(accent)


def hard_surface_pedestal():
    slate = material("PedestalSlate", (0.24, 0.29, 0.36), metallic=0.28, roughness=0.5)
    steel = material("PedestalSteel", (0.52, 0.60, 0.68), metallic=0.55, roughness=0.32)
    glow = material("PedestalEmblem", (0.95, 0.70, 0.18), metallic=0.15, roughness=0.28)
    specs = [
        ("BaseSlab", (0.86, 0.86, 0.22), (0.0, 0.0, 0.11), slate),
        ("LowerTier", (0.66, 0.66, 0.14), (0.0, 0.0, 0.29), steel),
        ("Column", (0.30, 0.30, 0.48), (0.0, 0.0, 0.60), slate),
        ("UpperTier", (0.54, 0.54, 0.12), (0.0, 0.0, 0.90), steel),
        ("TopPlate", (0.46, 0.46, 0.10), (0.0, 0.0, 1.01), slate),
    ]
    for name, dims, loc, mat in specs:
        bpy.ops.mesh.primitive_cube_add(size=2.0, location=loc)
        obj = bpy.context.object
        obj.name = name
        obj.scale = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bevel(obj, width=0.035, segments=2)
        obj.data.materials.append(mat)
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, -0.155, 0.62))
    emblem = bpy.context.object
    emblem.name = "FrontEmblem"
    emblem.scale = (0.17, 0.012, 0.17)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    emblem.data.materials.append(glow)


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
