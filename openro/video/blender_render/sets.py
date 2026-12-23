"""Diorama environments and iconic story props for Blender 3D blocky-story shorts."""

from __future__ import annotations

import math

import bpy

from . import rig, styles


def _lighting(mood: str, style_name: str) -> None:
    cfg = styles.preset(style_name)
    world = bpy.data.worlds.new("StoryWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if mood in ("night", "spooky"):
        bg.inputs["Color"].default_value = (0.03, 0.05, 0.16, 1.0)
        bg.inputs["Strength"].default_value = 0.48
        sun_col, sun_e, sun_rot = (0.45, 0.56, 0.98), 0.90, (0.9, 0.2, 0.5)
        rim_col, rim_e = (1.0, 0.68, 0.28), 32.0
    elif mood == "sunset":
        bg.inputs["Color"].default_value = (0.88, 0.46, 0.28, 1.0)
        bg.inputs["Strength"].default_value = 0.68
        sun_col, sun_e, sun_rot = (1.0, 0.66, 0.34), 3.0, (1.12, 0.15, -0.6)
        rim_col, rim_e = (0.45, 0.66, 1.0), 16.0
    elif mood == "winter":
        bg.inputs["Color"].default_value = (0.40, 0.54, 0.78, 1.0)
        bg.inputs["Strength"].default_value = 0.65
        sun_col, sun_e, sun_rot = (0.78, 0.88, 1.0), 2.4, (0.95, 0.2, -0.4)
        rim_col, rim_e = (0.48, 0.74, 1.0), 18.0
    else:  # sunny pastel daylight matching storybook village
        bg.inputs["Color"].default_value = (0.48, 0.56, 0.84, 1.0)
        bg.inputs["Strength"].default_value = 0.66
        sun_col, sun_e, sun_rot = (1.0, 0.90, 0.74), 2.9, (0.92, 0.15, -0.5)
        rim_col, rim_e = (0.92, 0.80, 1.0), 14.0

    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.color = sun_col
    sun_d.energy = sun_e * cfg["key_mult"]
    sun_d.angle = math.radians(10 if style_name == "storybook-knit" else 3)
    sun = bpy.data.objects.new("KeySun", sun_d)
    bpy.context.collection.objects.link(sun)
    sun.rotation_euler = sun_rot

    rim_d = bpy.data.lights.new("RimLight", type="AREA")
    rim_d.color = rim_col
    rim_d.energy = rim_e * cfg["rim_mult"]
    rim_d.size = 3.5
    rim = bpy.data.objects.new("RimLight", rim_d)
    bpy.context.collection.objects.link(rim)
    rim.location = (-3.2, 4.2, 4.0)
    rim.rotation_euler = (-1.1, 0.0, -2.5)


def _cobble_ground(style_name: str, frost: bool = False) -> None:
    col = (0.46, 0.58, 0.76) if frost else (0.54, 0.46, 0.36)
    gmat = styles.make_material("Ground", col, style_name, kind="stone")
    rig.beveled_box("GroundSlab", (28.0, 32.0, 0.3), 0.04, 1, (0.0, 4.0, -0.15), gmat, style_name=style_name)
    alt = styles.make_material("StoneAlt", (0.42, 0.36, 0.28) if not frost else (0.60, 0.72, 0.86), style_name, kind="stone")
    for r in range(-3, 12):
        for c in range(-4, 5):
            if (r + c) % 2 == 0:
                rig.beveled_box(f"Cob_{r}_{c}", (0.88, 0.72, 0.05), 0.02, 1,
                                (c * 1.05 + (0.45 if r % 2 else 0.0), r * 0.95, 0.0), alt, style_name=style_name)


def build_street(mood: str, style_name: str, outline_mat) -> None:
    _lighting(mood, style_name)
    _cobble_ground(style_name, frost=(mood == "winter"))
    wall_palettes = [(0.78, 0.60, 0.44), (0.48, 0.62, 0.70), (0.82, 0.52, 0.42), (0.62, 0.68, 0.50)]
    roof_m = styles.make_material("Roof", (0.46, 0.24, 0.18), style_name, kind="wood")
    win_e = 2.6 if mood in ("night", "spooky") else 0.0
    win_m = styles.make_material("HouseWin", (1.0, 0.82, 0.42) if win_e else (0.62, 0.76, 0.86),
                                 style_name, kind="glow" if win_e else "glass", emission=win_e)
    for side, sx in (("L", -4.6), ("R", 4.6)):
        for i in range(4):
            y = -1.5 + i * 3.8
            wmat = styles.make_material(f"Wall_{side}_{i}", wall_palettes[(i + (1 if side == "R" else 0)) % 4], style_name, kind="wood")
            rig.beveled_box(f"House_{side}_{i}", (3.0, 3.2, 4.4), 0.06, 2, (sx, y, 2.2), wmat, style_name=style_name, outline_mat=outline_mat)
            roof = rig.beveled_box(f"Roof_{side}_{i}", (3.4, 3.5, 1.3), 0.06, 2, (sx, y, 4.9), roof_m, style_name=style_name)
            roof.rotation_euler = (0.0, 0.16 if side == "L" else -0.16, 0.0)
            wx = sx + (1.52 if side == "L" else -1.52)
            rig.beveled_box(f"Win_{side}_{i}", (0.12, 0.9, 1.0), 0.02, 1, (wx, y, 2.3), win_m, style_name=style_name)


def build_room(mood: str, style_name: str, outline_mat) -> None:
    _lighting(mood, style_name)
    floor_m = styles.make_material("FloorWood", (0.42, 0.26, 0.14), style_name, kind="wood")
    wall_m = styles.make_material("RoomWall", (0.70, 0.64, 0.50), style_name, kind="cloth")
    trim_m = styles.make_material("RoomTrim", (0.18, 0.44, 0.40), style_name, kind="wood")
    curtain_m = styles.make_material("Curtain", (0.88, 0.68, 0.18), style_name, kind="knit")
    rig.beveled_box("RoomFloor", (10.0, 10.0, 0.24), 0.03, 1, (0.0, 1.0, -0.12), floor_m, style_name=style_name)
    # Back wall with window cutout (left, right, bottom, top)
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
    # Top heirloom shelf on left wall
    shelf_m = styles.make_material("ShelfWood", (0.50, 0.32, 0.18), style_name, kind="wood")
    rig.beveled_box("TopShelf", (1.9, 0.72, 0.12), 0.03, 2, (-2.0, 3.25, 2.95), shelf_m, style_name=style_name, outline_mat=outline_mat)
    # Warm practical room lamp light
    lamp_d = bpy.data.lights.new("RoomLamp", type="POINT")
    lamp_d.color = (1.0, 0.80, 0.48) if mood != "night" else (0.72, 0.82, 1.0)
    lamp_d.energy = 60.0 if mood != "night" else 22.0
    lamp = bpy.data.objects.new("RoomLamp", lamp_d)
    bpy.context.collection.objects.link(lamp)
    lamp.location = (0.0, 0.5, 3.8)


def build_hill(mood: str, style_name: str, outline_mat) -> None:
    _lighting(mood, style_name)
    snow_m = styles.make_material("HillSnow", (0.52, 0.62, 0.78) if mood == "night" else (0.86, 0.90, 0.96), style_name, kind="stone")
    ground = rig.beveled_box("HillGround", (24.0, 28.0, 0.5), 0.05, 1, (0.0, 5.0, -0.25), snow_m, style_name=style_name)
    ground.rotation_euler = (0.08, 0.0, 0.0)
    fence_m = styles.make_material("FenceWood", (0.42, 0.34, 0.28), style_name, kind="wood")
    for i in range(6):
        rig.beveled_box(f"Post_{i}", (0.16, 0.16, 1.4), 0.03, 1, (2.2, -1.0 + i * 2.0, 0.65), fence_m, style_name=style_name)
    rig.beveled_box("RailTop", (0.12, 11.0, 0.12), 0.02, 1, (2.2, 4.0, 1.15), fence_m, style_name=style_name)
    rig.beveled_box("RailBot", (0.12, 11.0, 0.12), 0.02, 1, (2.2, 4.0, 0.62), fence_m, style_name=style_name)


def build_valley(mood: str, style_name: str, outline_mat) -> None:
    _lighting(mood, style_name)
    grass_m = styles.make_material("ValleyGrass", (0.44, 0.66, 0.36), style_name, kind="stone")
    rig.beveled_box("ValleyFloor", (40.0, 44.0, 0.4), 0.04, 1, (0.0, 8.0, -0.2), grass_m, style_name=style_name)
    hill_m = styles.make_material("FarHill", (0.46, 0.58, 0.48), style_name, kind="stone")
    for i, (hx, hy, hs) in enumerate(((-6.0, 16.0, 4.2), (5.5, 18.0, 5.0), (0.0, 22.0, 6.4))):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=hs, location=(hx, hy, -hs * 0.45))
        m = bpy.context.active_object
        m.name = f"FarHill_{i}"
        m.scale = (1.6, 1.0, 0.85)
        m.data.materials.append(hill_m)


def build_set(env: str, mood: str, style_name: str, outline_mat) -> None:
    if env == "room":
        build_room(mood, style_name, outline_mat)
    elif env == "hill":
        build_hill(mood, style_name, outline_mat)
    elif env == "valley":
        build_valley(mood, style_name, outline_mat)
    else:
        build_street(mood, style_name, outline_mat)


def add_prop(spec: dict, style_name: str, outline_mat) -> bpy.types.Object | None:
    kind = spec.get("is", "")
    at = spec.get("at", [0.0, 0.0])
    z = float(spec.get("up", 0.0))
    scale = float(spec.get("high", 1.0))
    col = rig.resolve_rgb(spec.get("color"), (0.95, 0.28, 0.22))

    if kind == "lantern_jar":
        root = bpy.data.objects.new(spec.get("name", "lantern_jar"), None)
        bpy.context.collection.objects.link(root)
        root.location = (at[0], at[1], z)
        glass = styles.make_material("JarGlass", (0.92, 0.96, 1.0), style_name, kind="glass", alpha=0.35, roughness=0.1)
        glow_col = (0.92, 0.05, 0.08) if spec.get("color") == "crimson" else col
        core = styles.make_material("JarGlow", glow_col, style_name, kind="glow", emission=4.4)
        cap_m = styles.make_material("JarCap", (0.30, 0.20, 0.12), style_name, kind="wood")
        rig.beveled_box("JarBody", (0.42 * scale, 0.42 * scale, 0.56 * scale), 0.06 * scale, 2, (0, 0, 0.28 * scale),
                        glass, root, style_name, outline_mat)
        rig.beveled_box("JarCap", (0.46 * scale, 0.46 * scale, 0.10 * scale), 0.02 * scale, 1, (0, 0, 0.58 * scale),
                        cap_m, root, style_name, outline_mat)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.14 * scale, location=(0, 0, 0.26 * scale))
        orb = bpy.context.active_object
        orb.data.materials.append(core)
        orb.parent = root
        ld = bpy.data.lights.new("JarLight", type="POINT")
        ld.color, ld.energy = col, 22.0 * scale
        lo = bpy.data.objects.new("JarLight", ld)
        bpy.context.collection.objects.link(lo)
        lo.parent = root
        lo.location = (0, -0.1, 0.28 * scale)
        return root

    if kind == "empty_jar":
        glass = styles.make_material("EmptyJar", (0.82, 0.90, 0.96), style_name, kind="glass", alpha=0.38, roughness=0.12)
        return rig.beveled_box(spec.get("name", "empty_jar"), (0.40 * scale, 0.40 * scale, 0.54 * scale), 0.05 * scale, 2,
                               (at[0], at[1], z + 0.27 * scale), glass, style_name=style_name, outline_mat=outline_mat)

    if kind == "furnace":
        root = bpy.data.objects.new(spec.get("name", "furnace"), None)
        bpy.context.collection.objects.link(root)
        root.location = (at[0], at[1], z)
        iron = styles.make_material("FurnaceIron", (0.16, 0.18, 0.22), style_name, kind="metal", metallic=0.82, roughness=0.40)
        lit = spec.get("does") == "open" or spec.get("color") == "gold"
        fire_e = 14.0 if lit else 1.8
        fire_m = styles.make_material("FurnaceFire", (1.0, 0.58, 0.14) if lit else (0.55, 0.22, 0.08),
                                      style_name, kind="glow", emission=fire_e)
        rig.beveled_box("FurnBody", (2.2 * scale, 1.8 * scale, 2.4 * scale), 0.08, 2, (0, 0, 1.2 * scale),
                        iron, root, style_name, outline_mat)
        rig.beveled_box("FurnChimney", (0.9 * scale, 0.9 * scale, 2.6 * scale), 0.05, 2, (0, 0.15 * scale, 3.6 * scale),
                        iron, root, style_name, outline_mat)
        rig.beveled_box("FurnGlow", (1.1 * scale, 0.16 * scale, 0.95 * scale), 0.04, 1, (0, -0.88 * scale, 0.95 * scale),
                        fire_m, root, style_name)
        ld = bpy.data.lights.new("FurnLight", type="POINT")
        ld.color, ld.energy = (1.0, 0.62, 0.22), 180.0 * scale if lit else 22.0 * scale
        lo = bpy.data.objects.new("FurnLight", ld)
        bpy.context.collection.objects.link(lo)
        lo.parent = root
        lo.location = (0, -1.6 * scale, 1.2 * scale)
        return root

    if kind == "street_lamp":
        root = bpy.data.objects.new(spec.get("name", "lamp"), None)
        bpy.context.collection.objects.link(root)
        root.location = (at[0], at[1], z)
        pole_m = styles.make_material("LampPole", (0.16, 0.18, 0.22), style_name, kind="metal", metallic=0.8)
        glow_e = 0.0 if spec.get("color") == "black" else 7.5
        glow_m = styles.make_material("LampBulb", (1.0, 0.80, 0.36) if glow_e else (0.18, 0.20, 0.26),
                                      style_name, kind="glow" if glow_e else "glass", emission=glow_e)
        rig.beveled_box("Pole", (0.14, 0.14, 3.0), 0.02, 1, (0, 0, 1.5), pole_m, root, style_name)
        rig.beveled_box("Lantern", (0.44, 0.44, 0.50), 0.04, 1, (0, 0, 3.15), glow_m, root, style_name)
        if glow_e > 0:
            ld = bpy.data.lights.new("LampPt", type="POINT")
            ld.color, ld.energy = (1.0, 0.78, 0.38), 42.0
            lo = bpy.data.objects.new("LampPt", ld)
            bpy.context.collection.objects.link(lo)
            lo.parent = root
            lo.location = (0, -0.25, 3.1)
        return root

    if kind == "bed":
        root = bpy.data.objects.new(spec.get("name", "bed"), None)
        bpy.context.collection.objects.link(root)
        root.location = (at[0], at[1], z)
        quilt_cols = [(0.34, 0.62, 0.66), (0.94, 0.80, 0.42), (0.86, 0.56, 0.42), (0.58, 0.74, 0.82)]
        for r in range(3):
            for c in range(3):
                qm = styles.make_material(f"Quilt_{r}_{c}", quilt_cols[(r + c) % 4], style_name, kind="knit")
                rig.beveled_box(f"QPatch_{r}_{c}", (0.78, 0.68, 0.18), 0.04, 2,
                                ((c - 1) * 0.76, (r - 1) * 0.66, 0.16), qm, root, style_name)
        return root

    if kind == "frost_line":
        fm = styles.make_material("FrostLine", (0.64, 0.84, 1.0), style_name, kind="frost", emission=0.8, alpha=0.45)
        return rig.beveled_box(spec.get("name", "frost"), (12.0 * scale, 0.22, 0.22), 0.02, 1,
                               (at[0], at[1], z + 0.11), fm, style_name=style_name)

    if kind == "match_spark":
        sm = styles.make_material("Spark", (1.0, 0.74, 0.24), style_name, kind="glow", emission=10.0)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.14 * scale, location=(at[0], at[1], z + 0.2))
        s = bpy.context.active_object
        s.data.materials.append(sm)
        return s

    return None
