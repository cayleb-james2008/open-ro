"""Diorama environments and lighting rigs for Blender 3D blocky-story shorts."""

from __future__ import annotations

import math

import bpy

from . import props, rig, styles

add_prop = props.add_prop


def _sky_gradient(world: bpy.types.World, bottom: tuple[float, float, float],
                  top: tuple[float, float, float], strength: float) -> None:
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = strength
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*bottom, 1.0)
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (*top, 1.0)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def _add_area(name: str, color: tuple[float, float, float], energy: float,
              loc: tuple[float, float, float], rot: tuple[float, float, float], size: float = 3.5) -> None:
    d = bpy.data.lights.new(name, type="AREA")
    d.color, d.energy, d.size = color, energy, size
    o = bpy.data.objects.new(name, d)
    bpy.context.collection.objects.link(o)
    o.location, o.rotation_euler = loc, rot


def _lighting(mood: str, style_name: str) -> None:
    cfg = styles.preset(style_name)
    world = bpy.data.worlds.new("StoryWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    if mood in ("night", "spooky"):
        # Lifted deep-indigo ambient so Style A & B are never crushed pitch-black.
        _sky_gradient(world, (0.10, 0.16, 0.36), (0.04, 0.07, 0.22), 0.92)
        sun_col, sun_e, sun_rot = (0.62, 0.74, 1.0), 1.55, (0.92, 0.18, 0.46)
        rim_col, rim_e = (1.0, 0.70, 0.28), 58.0
        _add_area("NightLanternKey", (1.0, 0.74, 0.36), 95.0, (2.4, -2.2, 2.3), (1.18, 0.0, 0.72), size=2.4)
        _add_area("NightFill", (0.52, 0.68, 1.0), 42.0, (-2.8, -2.6, 2.0), (1.22, 0.0, -0.78), size=3.8)
    elif mood == "sunset":
        _sky_gradient(world, (1.0, 0.74, 0.46), (0.76, 0.44, 0.56), 0.88)
        sun_col, sun_e, sun_rot = (1.0, 0.72, 0.38), 3.1, (1.12, 0.15, -0.6)
        rim_col, rim_e = (0.48, 0.72, 1.0), 22.0
    elif mood == "winter":
        _sky_gradient(world, (0.62, 0.76, 0.94), (0.38, 0.52, 0.80), 0.76)
        sun_col, sun_e, sun_rot = (0.80, 0.90, 1.0), 2.5, (0.95, 0.2, -0.4)
        rim_col, rim_e = (0.46, 0.76, 1.0), 26.0
    else:
        _sky_gradient(world, (0.78, 0.80, 0.96), (0.52, 0.62, 0.90), 0.76)
        sun_col, sun_e, sun_rot = (1.0, 0.92, 0.76), 2.9, (0.92, 0.15, -0.5)
        rim_col, rim_e = (0.36, 0.86, 1.0) if style_name == "vinyl-toy" else (1.0, 0.88, 0.72), 24.0

    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.color = sun_col
    sun_d.energy = sun_e * cfg["key_mult"]
    sun_d.angle = math.radians(12 if style_name == "storybook-knit" else (1.5 if style_name == "vinyl-toy" else 3))
    sun = bpy.data.objects.new("KeySun", sun_d)
    bpy.context.collection.objects.link(sun)
    sun.rotation_euler = sun_rot
    _add_area("RimLight", rim_col, rim_e * cfg["rim_mult"], (-3.2, 4.0, 3.8), (-1.1, 0.0, -2.5), size=3.4)
    if style_name == "vinyl-toy":
        _add_area("ToyGoldRim", (1.0, 0.78, 0.34), 48.0, (3.4, 2.2, 3.0), (-1.05, 0.0, 2.2), size=3.8)
    elif style_name == "storybook-knit":
        _add_area("CozyBounce", (1.0, 0.86, 0.66), 28.0, (0.0, -3.2, 1.4), (1.32, 0.0, 0.0), size=5.0)


def _cobble_ground(style_name: str, frost: bool = False) -> None:
    col = (0.46, 0.58, 0.76) if frost else (0.58, 0.50, 0.40)
    gmat = styles.make_material("Ground", col, style_name, kind="stone")
    rig.beveled_box("GroundSlab", (28.0, 32.0, 0.3), 0.04, 1, (0.0, 4.0, -0.15), gmat, style_name=style_name)
    alt = styles.make_material("StoneAlt", (0.44, 0.38, 0.30) if not frost else (0.62, 0.74, 0.88), style_name, kind="stone")
    for r in range(-3, 12):
        for c in range(-4, 5):
            if (r + c) % 2 == 0:
                rig.beveled_box(f"Cob_{r}_{c}", (0.88, 0.72, 0.05), 0.02, 1,
                                (c * 1.05 + (0.45 if r % 2 else 0.0), r * 0.95, 0.0), alt, style_name=style_name)
    curb_m = styles.make_material("Curb", (0.50, 0.48, 0.46), style_name, kind="stone")
    for side, sx in (("L", -2.9), ("R", 2.9)):
        rig.beveled_box(f"Curb_{side}", (0.34, 22.0, 0.16), 0.03, 1, (sx, 4.5, 0.08), curb_m, style_name=style_name)


def build_street(mood: str, style_name: str, outline_mat) -> None:
    _lighting(mood, style_name)
    _cobble_ground(style_name, frost=(mood == "winter"))
    walls = [(0.86, 0.70, 0.54), (0.56, 0.72, 0.78), (0.88, 0.60, 0.50), (0.68, 0.76, 0.58)]
    roof_m = styles.make_material("Roof", (0.52, 0.26, 0.20), style_name, kind="wood")
    trim_m = styles.make_material("HouseTrim", (0.94, 0.92, 0.86), style_name, kind="wood")
    door_m = styles.make_material("Door", (0.20, 0.42, 0.54), style_name, kind="wood")
    shutter_m = styles.make_material("Shutter", (0.28, 0.50, 0.58), style_name, kind="wood")
    win_e = 3.2 if mood in ("night", "spooky") else 0.0
    win_m = styles.make_material("HouseWin", (1.0, 0.84, 0.44) if win_e else (0.56, 0.74, 0.88),
                                 style_name, kind="glow" if win_e else "glass", emission=win_e)
    for side, sx in (("L", -4.7), ("R", 4.7)):
        face = 1.0 if side == "L" else -1.0
        for i in range(4):
            y = -1.2 + i * 3.8
            wmat = styles.make_material(f"Wall_{side}_{i}", walls[(i + (1 if side == "R" else 0)) % 4], style_name, kind="wood")
            rig.beveled_box(f"House_{side}_{i}", (3.0, 3.2, 4.2), 0.06, 2, (sx, y, 2.1), wmat, style_name=style_name, outline_mat=outline_mat)
            # Double-pitched gabled roof
            for rs in (-1.0, 1.0):
                rf = rig.beveled_box(f"Roof_{side}_{i}_{rs}", (1.9, 3.45, 0.26), 0.04, 1,
                                     (sx + rs * 0.78, y, 4.72), roof_m, style_name=style_name)
                rf.rotation_euler = (0.0, rs * 0.52, 0.0)
            rig.beveled_box(f"Chimney_{side}_{i}", (0.52, 0.52, 1.0), 0.03, 1, (sx - face * 0.6, y + 0.8, 5.2), roof_m, style_name=style_name)
            wx = sx + face * 1.52
            rig.beveled_box(f"WinFrame_{side}_{i}", (0.14, 1.12, 1.18), 0.02, 1, (wx, y, 2.6), trim_m, style_name=style_name)
            rig.beveled_box(f"Win_{side}_{i}", (0.18, 0.88, 0.94), 0.02, 1, (wx, y, 2.6), win_m, style_name=style_name)
            for sy in (-0.64, 0.64):
                rig.beveled_box(f"Shut_{side}_{i}_{sy}", (0.10, 0.24, 1.08), 0.02, 1, (wx + face * 0.02, y + sy, 2.6), shutter_m, style_name=style_name)
            rig.beveled_box(f"Door_{side}_{i}", (0.16, 0.84, 1.65), 0.02, 1, (wx, y - 0.85, 0.82), door_m, style_name=style_name)
    for ly in (1.2, 5.8):
        add_prop({"is": "street_lamp", "name": f"LampL_{ly}", "at": [-2.7, ly]}, style_name, outline_mat)
        add_prop({"is": "street_lamp", "name": f"LampR_{ly}", "at": [2.7, ly + 2.0]}, style_name, outline_mat)


def build_room(mood: str, style_name: str, outline_mat) -> None:
    _lighting(mood, style_name)
    floor_m = styles.make_material("FloorWood", (0.44, 0.28, 0.16), style_name, kind="wood")
    wall_m = styles.make_material("RoomWall", (0.76, 0.70, 0.56), style_name, kind="cloth")
    trim_m = styles.make_material("RoomTrim", (0.20, 0.48, 0.44), style_name, kind="wood")
    curtain_m = styles.make_material("Curtain", (0.90, 0.70, 0.20), style_name, kind="knit")
    rig.beveled_box("RoomFloor", (10.0, 10.0, 0.24), 0.03, 1, (0.0, 1.0, -0.12), floor_m, style_name=style_name)
    rig.beveled_box("WallBackL", (2.6, 0.28, 5.2), 0.03, 1, (-2.8, 3.8, 2.6), wall_m, style_name=style_name)
    rig.beveled_box("WallBackR", (2.6, 0.28, 5.2), 0.03, 1, (2.8, 3.8, 2.6), wall_m, style_name=style_name)
    rig.beveled_box("WallBackBot", (3.2, 0.28, 0.7), 0.03, 1, (0.0, 3.8, 0.35), wall_m, style_name=style_name)
    rig.beveled_box("WallBackTop", (3.2, 0.28, 1.8), 0.03, 1, (0.0, 3.8, 4.3), wall_m, style_name=style_name)
    rig.beveled_box("WinFrameB", (3.1, 0.38, 0.14), 0.02, 1, (0.0, 3.8, 0.72), trim_m, style_name=style_name)
    rig.beveled_box("WinFrameT", (3.1, 0.38, 0.14), 0.02, 1, (0.0, 3.8, 3.40), trim_m, style_name=style_name)
    rig.beveled_box("CurtainL", (0.58, 0.18, 3.0), 0.05, 2, (-1.65, 3.55, 2.05), curtain_m, style_name=style_name)
    rig.beveled_box("CurtainR", (0.58, 0.18, 3.0), 0.05, 2, (1.65, 3.55, 2.05), curtain_m, style_name=style_name)
    rig.beveled_box("WallSideL", (0.28, 9.0, 5.2), 0.03, 1, (-4.1, 1.0, 2.6), wall_m, style_name=style_name)
    rig.beveled_box("WallSideR", (0.28, 9.0, 5.2), 0.03, 1, (4.1, 1.0, 2.6), wall_m, style_name=style_name)
    shelf_m = styles.make_material("ShelfWood", (0.52, 0.34, 0.18), style_name, kind="wood")
    rig.beveled_box("TopShelf", (2.1, 0.78, 0.14), 0.03, 2, (-2.0, 3.25, 2.95), shelf_m, style_name=style_name, outline_mat=outline_mat)
    lamp_d = bpy.data.lights.new("RoomLamp", type="POINT")
    lamp_d.color = (1.0, 0.78, 0.44)
    lamp_d.energy = 85.0 if mood != "night" else 76.0
    lamp_d.shadow_soft_size = 0.6
    lamp = bpy.data.objects.new("RoomLamp", lamp_d)
    bpy.context.collection.objects.link(lamp)
    lamp.location = (0.0, 0.5, 3.6)


def build_hill(mood: str, style_name: str, outline_mat) -> None:
    _lighting(mood, style_name)
    snow_m = styles.make_material("HillSnow", (0.48, 0.60, 0.78) if mood == "night" else (0.86, 0.90, 0.96), style_name, kind="stone")
    ground = rig.beveled_box("HillGround", (24.0, 28.0, 0.5), 0.05, 1, (0.0, 5.0, -0.25), snow_m, style_name=style_name)
    ground.rotation_euler = (0.08, 0.0, 0.0)
    fence_m = styles.make_material("FenceWood", (0.44, 0.36, 0.30), style_name, kind="wood")
    for i in range(6):
        rig.beveled_box(f"Post_{i}", (0.16, 0.16, 1.45), 0.03, 1, (2.2, -1.0 + i * 2.0, 0.68), fence_m, style_name=style_name)
    rig.beveled_box("RailTop", (0.12, 11.0, 0.12), 0.02, 1, (2.2, 4.0, 1.18), fence_m, style_name=style_name)
    rig.beveled_box("RailBot", (0.12, 11.0, 0.12), 0.02, 1, (2.2, 4.0, 0.64), fence_m, style_name=style_name)
    add_prop({"is": "street_lamp", "name": "HillLantern", "at": [2.1, 1.2], "up": 0.0}, style_name, outline_mat)


def _pine_tree(name: str, x: float, y: float, sc: float, trunk_m, leaf_m, style_name: str) -> None:
    rig.beveled_box(f"{name}_t", (0.26 * sc, 0.26 * sc, 0.9 * sc), 0.02, 1, (x, y, 0.45 * sc), trunk_m, style_name=style_name)
    for tier, (w, z) in enumerate(((1.5, 1.2), (1.15, 1.9), (0.75, 2.5))):
        rig.beveled_box(f"{name}_l{tier}", (w * sc, w * sc, 0.72 * sc), 0.05, 1, (x, y, z * sc), leaf_m, style_name=style_name)


def build_valley(mood: str, style_name: str, outline_mat) -> None:
    _lighting("sunset" if mood == "sunny" else mood, style_name)
    grass_m = styles.make_material("ValleyGrass", (0.42, 0.68, 0.34), style_name, kind="stone")
    rig.beveled_box("ValleyFloor", (48.0, 52.0, 0.4), 0.04, 1, (0.0, 10.0, -0.2), grass_m, style_name=style_name)
    hill_cols = [(0.38, 0.60, 0.38), (0.48, 0.62, 0.50), (0.64, 0.62, 0.68)]
    for i, (hx, hy, hs, cidx) in enumerate(((-6.8, 12.0, 4.6, 0), (6.5, 13.5, 5.2, 0),
                                            (-2.5, 20.0, 6.8, 1), (8.2, 23.0, 7.2, 1), (1.0, 29.0, 9.0, 2))):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=hs, location=(hx, hy, -hs * 0.42))
        m = bpy.context.active_object
        m.name, m.scale = f"Hill_{i}", (1.7, 1.0, 0.85)
        m.data.materials.append(styles.make_material(f"HillMat_{i}", hill_cols[cidx], style_name, kind="stone"))
    trunk_m = styles.make_material("PineTrunk", (0.36, 0.24, 0.14), style_name, kind="wood")
    leaf_m = styles.make_material("PineLeaf", (0.18, 0.44, 0.24), style_name, kind="knit")
    for idx, (tx, ty, sc) in enumerate(((-3.8, 4.8, 0.9), (-2.6, 6.4, 0.7), (3.4, 5.2, 1.0), (4.6, 7.0, 0.8), (-4.8, 8.2, 1.1))):
        _pine_tree(f"Pine_{idx}", tx, ty, sc, trunk_m, leaf_m, style_name)
    cot_m = styles.make_material("FarCot", (0.90, 0.78, 0.62), style_name, kind="wood")
    roof_m = styles.make_material("FarRoof", (0.58, 0.28, 0.22), style_name, kind="wood")
    win_m = styles.make_material("FarWin", (1.0, 0.84, 0.44), style_name, kind="glow", emission=4.0)
    for idx, (cx, cy) in enumerate(((-1.9, 8.6), (1.8, 9.4))):
        rig.beveled_box(f"Cot_{idx}", (1.4, 1.2, 1.1), 0.04, 1, (cx, cy, 0.55), cot_m, style_name=style_name, outline_mat=outline_mat)
        rig.beveled_box(f"CotRoof_{idx}", (1.65, 1.4, 0.48), 0.04, 1, (cx, cy, 1.28), roof_m, style_name=style_name)
        rig.beveled_box(f"CotWin_{idx}", (0.32, 0.12, 0.34), 0.01, 1, (cx, cy - 0.60, 0.60), win_m, style_name=style_name)


def build_set(env: str, mood: str, style_name: str, outline_mat) -> None:
    if env == "room":
        build_room(mood, style_name, outline_mat)
    elif env == "hill":
        build_hill(mood, style_name, outline_mat)
    elif env == "valley":
        build_valley(mood, style_name, outline_mat)
    else:
        build_street(mood, style_name, outline_mat)
