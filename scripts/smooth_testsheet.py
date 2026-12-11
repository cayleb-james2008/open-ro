#!/usr/bin/env python3
"""Draw an original test character (Bramble Courier) for the smooth-model workflow.

Runs inside Blender (or with the `bpy` module from PyPI):

  python3 scripts/smooth_testsheet.py sheet  out/bramble-courier-sheet.png
  python3 scripts/smooth_testsheet.py standin out/standin_raw.glb

sheet    a front / side / back reference sheet on white, flat colours, toon rim shading
         and ink outlines, a label under each view, the way the owner's image tool draws
         one. It stands in for that sheet so the pipeline can be tested end to end.
standin  a fake "raw image-to-3D" mesh of the same character for the tests ONLY: the shape
         fused into one surface, bumpy, with floaters and holes, untextured. It is not
         Hunyuan3D output and is never shown to the owner as such.

The character is original, made only to test the pipeline; it is not anyone's IP.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

SKIN = (0.93, 0.74, 0.60)
JACKET = (0.16, 0.55, 0.58)
PANTS = (0.17, 0.19, 0.30)
BOOT = (0.42, 0.26, 0.15)
SCARF = (0.93, 0.47, 0.16)
BEANIE = (0.35, 0.58, 0.24)
POM = (0.96, 0.92, 0.80)
EYE = (0.10, 0.09, 0.12)
BAG = (0.58, 0.38, 0.20)
LENS = (0.98, 0.74, 0.20)


def _args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


def build_character(bpy):
    """The character as separate smooth pieces, facing -Y, feet at z = 0, about 2 units tall."""
    from mathutils import Vector

    bpy.ops.wm.read_factory_settings(use_empty=True)
    made = []

    def mat(name, rgb):
        m = bpy.data.materials.get(name)
        if m:
            return m
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        m["rgb"] = list(rgb)
        m.diffuse_color = (*rgb, 1)
        return m

    def finish(o, rgb, name, subdiv=2):
        o.name = name
        o.data.materials.append(mat(name.split(".")[0], rgb))
        if subdiv:
            sd = o.modifiers.new("sd", "SUBSURF")
            sd.levels = sd.render_levels = subdiv
        for p in o.data.polygons:
            p.use_smooth = True
        made.append(o)
        return o

    def sphere(loc, scale, rgb, name, seg=32):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc)
        o = bpy.context.object
        o.scale = scale
        return finish(o, rgb, name, subdiv=1)

    def capsule(a, b, r, rgb, name):
        a, b = Vector(a), Vector(b)
        d = b - a
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=d.length, location=(a + b) / 2)
        o = bpy.context.object
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = d.to_track_quat("Z", "Y")
        finish(o, rgb, name, subdiv=0)
        for end in (a, b):
            sphere(end, (r, r, r), rgb, name + "End", seg=24)
        return o

    def rbox(loc, size, rgb, name, bevel=0.35):
        bpy.ops.mesh.primitive_cube_add(location=loc)
        o = bpy.context.object
        o.scale = [s / 2 for s in size]
        bpy.ops.object.transform_apply(scale=True)
        bv = o.modifiers.new("bv", "BEVEL")
        bv.width = min(size) * bevel / 2
        bv.segments = 4
        return finish(o, rgb, name, subdiv=1)

    for sx in (-1, 1):
        rbox((0.17 * sx, -0.05, 0.08), (0.22, 0.36, 0.17), BOOT, "Boot")
        capsule((0.16 * sx, 0, 0.18), (0.15 * sx, 0, 0.6), 0.11, PANTS, "Leg")
        capsule((0.32 * sx, 0, 1.04), (0.55 * sx, -0.02, 0.66), 0.085, JACKET, "Arm")
        sphere((0.58 * sx, -0.03, 0.6), (0.1, 0.1, 0.11), SKIN, "Hand")
        sphere((0.12 * sx, -0.31, 1.44), (0.045, 0.02, 0.07), EYE, "Eye")
        bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.075, depth=0.06,
                                            location=(0.12 * sx, -0.31, 1.66), rotation=(math.radians(90), 0, 0))
        finish(bpy.context.object, LENS, "Lens", subdiv=0)
    sphere((0, 0, 0.86), (0.33, 0.23, 0.34), JACKET, "Torso")
    capsule((0, 0, 0.62), (0, 0, 0.7), 0.24, PANTS, "Hips")
    bpy.ops.mesh.primitive_torus_add(major_radius=0.2, minor_radius=0.085, location=(0, 0, 1.13))
    finish(bpy.context.object, SCARF, "Scarf", subdiv=1)
    rbox((0.1, 0.24, 0.92), (0.14, 0.07, 0.36), SCARF, "ScarfTail")
    rbox((0.37, 0.02, 0.7), (0.11, 0.26, 0.22), BAG, "Bag")
    sphere((0, 0, 1.44), (0.34, 0.33, 0.33), SKIN, "Head")
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=(0, 0, 1.5))
    b = bpy.context.object
    b.scale = (0.37, 0.36, 0.35)
    bpy.ops.object.mode_set(mode="EDIT")
    import bmesh
    bm = bmesh.from_edit_mesh(b.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -0.05], context="VERTS")
    bmesh.update_edit_mesh(b.data)
    bpy.ops.object.mode_set(mode="OBJECT")
    sol = b.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = 0.12
    finish(b, BEANIE, "Beanie", subdiv=1)
    sphere((0, 0.02, 1.88), (0.1, 0.1, 0.1), POM, "Pom")
    return made


def _flat_toon(bpy):
    """Flat colour with a darker rim band: reads like a drawn sheet, works in Cycles."""
    for m in bpy.data.materials:
        rgb = m.get("rgb")
        if rgb is None:
            continue
        rgb = [c ** 2.2 for c in rgb]  # the colours above are sRGB; Cycles works in linear
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        em = nt.nodes.new("ShaderNodeEmission")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.35
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].color = (*rgb, 1)
        ramp.color_ramp.elements[1].position = 0.55
        ramp.color_ramp.elements[1].color = (rgb[0] * 0.72, rgb[1] * 0.72, rgb[2] * 0.76, 1)
        nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def cmd_sheet(out_path: Path, px: int = 640):
    import bpy
    from PIL import Image, ImageDraw

    build_character(bpy)
    _flat_toon(bpy)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 16
    sc.cycles.use_denoising = False
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x, sc.render.resolution_y = int(px * 0.62), px
    sc.render.film_transparent = False
    sc.world = bpy.data.worlds.new("W")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    sc.render.use_freestyle = True
    sc.render.line_thickness_mode = "ABSOLUTE"
    sc.render.line_thickness = 1.6
    ls = sc.view_layers[0].freestyle_settings.linesets[0]
    if ls.linestyle is None:
        ls.linestyle = bpy.data.linestyles.new("Ink")
    ls.linestyle.color = (0.12, 0.1, 0.12)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2.25
    tmp = out_path.parent / "_views"
    tmp.mkdir(parents=True, exist_ok=True)
    shots = []
    for label, loc, rot in (("FRONT", (0, -10, 0.98), (90, 0, 0)), ("SIDE", (10, 0, 0.98), (90, 0, 90)),
                            ("BACK", (0, 10, 0.98), (90, 0, 180))):
        cam.location = loc
        cam.rotation_euler = [math.radians(r) for r in rot]
        sc.render.filepath = str(tmp / f"{label}.png")
        bpy.ops.render.render(write_still=True)
        shots.append((label, Image.open(tmp / f"{label}.png").convert("RGB")))
    w, h = shots[0][1].size
    gap = 40
    sheet = Image.new("RGB", (w * 3 + gap * 4, h + 90), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    for i, (label, im) in enumerate(shots):
        x = gap + i * (w + gap)
        sheet.paste(im, (x, 20))
        dr.text((x + w // 2 - 18, h + 45), label, fill=(60, 60, 60))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    for f in tmp.iterdir():
        f.unlink()
    tmp.rmdir()
    print(f"sheet -> {out_path}")


def cmd_standin(out_path: Path, seed: int = 3):
    """Fused, bumpy, holed, floater-ridden copy of the character: a test input only."""
    import random

    import bpy
    import bmesh

    rnd = random.Random(seed)
    pieces = build_character(bpy)
    for o in pieces:
        bpy.context.view_layer.objects.active = o
        for m in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)
    bpy.ops.object.select_all(action="DESELECT")
    for o in pieces:
        o.select_set(True)
    bpy.context.view_layer.objects.active = pieces[0]
    bpy.ops.object.join()
    o = bpy.context.object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    rm = o.modifiers.new("rm", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = 0.009
    bpy.ops.object.modifier_apply(modifier="rm")
    tex = bpy.data.textures.new("bump", "CLOUDS")
    tex.noise_scale = 0.05
    dp = o.modifiers.new("dp", "DISPLACE")
    dp.texture = tex
    dp.strength = 0.012
    bpy.ops.object.modifier_apply(modifier="dp")
    bm = bmesh.new()
    bm.from_mesh(o.data)
    faces = list(bm.faces)
    holes = []
    for _ in range(4):  # a few holes, like a thin part the decoder lost
        c = rnd.choice(faces).calc_center_median()
        holes += [f for f in faces if (f.calc_center_median() - c).length < 0.03]
    bmesh.ops.delete(bm, geom=list(set(holes)), context="FACES")
    for i in range(5):  # floaters
        r = 0.02 + 0.02 * rnd.random()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r,
                                   matrix=__import__("mathutils").Matrix.Translation(
                                       (rnd.uniform(-0.8, 0.8), rnd.uniform(-0.4, 0.4), rnd.uniform(0.1, 1.9))))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    o.data.materials.clear()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out_path), export_format="GLB", use_selection=False)
    print(f"standin -> {out_path} ({len(o.data.polygons)} triangles)")


if __name__ == "__main__":
    args = _args()
    if len(args) < 2 or args[0] not in ("sheet", "standin"):
        sys.exit(__doc__)
    {"sheet": cmd_sheet, "standin": cmd_standin}[args[0]](Path(args[1]))
