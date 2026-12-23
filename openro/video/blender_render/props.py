"""Iconic story props (glowing jars, furnace, street lamps, quilt bed, frost, sparks)."""

from __future__ import annotations

import bpy

from . import rig, styles


def add_prop(spec: dict, style_name: str, outline_mat) -> bpy.types.Object | None:
    kind = spec.get("is", "")
    at = spec.get("at", [0.0, 0.0])
    z = float(spec.get("up", 0.0))
    scale = float(spec.get("high", 1.0))
    col = rig.resolve_rgb(spec.get("color"), (0.95, 0.12, 0.10))

    if kind == "lantern_jar":
        root = bpy.data.objects.new(spec.get("name", "lantern_jar"), None)
        bpy.context.collection.objects.link(root)
        root.location = (at[0], at[1], z)
        is_crimson = spec.get("color") == "crimson"
        glass = styles.make_material("JarGlass", (0.94, 0.96, 1.0), style_name,
                                     kind="glass", alpha=0.20, roughness=0.06)
        glow_col = (0.98, 0.012, 0.012) if is_crimson else col
        outer = styles.make_material("JarGlowOut", glow_col, style_name, kind="glow", emission=2.8, alpha=0.92)
        inner = styles.make_material("JarGlowIn", (1.0, 0.08, 0.02) if is_crimson else (1.0, 0.82, 0.18),
                                     style_name, kind="glow", emission=5.0, alpha=1.0)
        brass = styles.make_material("JarBrass", (0.82, 0.62, 0.22), style_name,
                                     kind="metal", metallic=0.90, roughness=0.22)
        rig.beveled_box("JarBody", (0.44 * scale, 0.44 * scale, 0.58 * scale), 0.06 * scale, 2,
                        (0, 0, 0.30 * scale), glass, root, style_name, outline_mat)
        rig.beveled_box("JarCap", (0.48 * scale, 0.48 * scale, 0.11 * scale), 0.025 * scale, 2,
                        (0, 0, 0.62 * scale), brass, root, style_name, outline_mat)
        rig.beveled_box("JarBase", (0.46 * scale, 0.46 * scale, 0.07 * scale), 0.02 * scale, 1,
                        (0, 0, 0.035 * scale), brass, root, style_name, outline_mat)
        rig._teardrop("JarFlameOut", 0.16 * scale, 0.38 * scale, outer, root, (0, 0, 0.11 * scale))
        rig._teardrop("JarFlameIn", 0.095 * scale, 0.22 * scale, inner, root, (0, -0.01, 0.16 * scale))
        ld = bpy.data.lights.new("JarLight", type="POINT")
        ld.color = (1.0, 0.12, 0.08) if is_crimson else col
        ld.energy = 68.0 * scale
        ld.shadow_soft_size = 0.22
        lo = bpy.data.objects.new("JarLight", ld)
        bpy.context.collection.objects.link(lo)
        lo.parent = root
        lo.location = (0, -0.22, 0.32 * scale)
        return root

    if kind == "empty_jar":
        glass = styles.make_material("EmptyJar", (0.82, 0.90, 0.96), style_name,
                                     kind="glass", alpha=0.28, roughness=0.08)
        return rig.beveled_box(spec.get("name", "empty_jar"), (0.40 * scale, 0.40 * scale, 0.54 * scale),
                               0.05 * scale, 2, (at[0], at[1], z + 0.27 * scale), glass,
                               style_name=style_name, outline_mat=outline_mat)

    if kind == "furnace":
        root = bpy.data.objects.new(spec.get("name", "furnace"), None)
        bpy.context.collection.objects.link(root)
        root.location = (at[0], at[1], z)
        iron = styles.make_material("FurnaceIron", (0.16, 0.18, 0.22), style_name,
                                    kind="metal", metallic=0.84, roughness=0.34)
        brass = styles.make_material("FurnBrass", (0.78, 0.56, 0.20), style_name,
                                     kind="metal", metallic=0.88, roughness=0.24)
        lit = spec.get("does") == "open" or spec.get("color") == "gold"
        fire_out = styles.make_material("FurnFireOut", (1.0, 0.38, 0.06) if lit else (0.55, 0.18, 0.06),
                                        style_name, kind="glow", emission=10.0 if lit else 2.2)
        fire_in = styles.make_material("FurnFireIn", (1.0, 0.90, 0.42) if lit else (0.82, 0.36, 0.10),
                                       style_name, kind="glow", emission=16.0 if lit else 3.2)
        rig.beveled_box("FurnBody", (2.2 * scale, 1.8 * scale, 2.4 * scale), 0.08, 2,
                        (0, 0, 1.2 * scale), iron, root, style_name, outline_mat)
        rig.beveled_box("FurnTrim", (2.32 * scale, 1.92 * scale, 0.16 * scale), 0.04, 1,
                        (0, 0, 2.38 * scale), brass, root, style_name, outline_mat)
        rig.beveled_box("FurnChimney", (0.9 * scale, 0.9 * scale, 2.6 * scale), 0.05, 2,
                        (0, 0.15 * scale, 3.6 * scale), iron, root, style_name, outline_mat)
        rig.beveled_box("FurnGlowOut", (1.2 * scale, 0.16 * scale, 1.05 * scale), 0.04, 1,
                        (0, -0.88 * scale, 0.95 * scale), fire_out, root, style_name)
        rig.beveled_box("FurnGlowIn", (0.82 * scale, 0.18 * scale, 0.68 * scale), 0.04, 1,
                        (0, -0.90 * scale, 0.88 * scale), fire_in, root, style_name)
        ld = bpy.data.lights.new("FurnLight", type="POINT")
        ld.color, ld.energy = (1.0, 0.56, 0.16), (260.0 if lit else 38.0) * scale
        ld.shadow_soft_size = 0.45
        lo = bpy.data.objects.new("FurnLight", ld)
        bpy.context.collection.objects.link(lo)
        lo.parent = root
        lo.location = (0, -1.7 * scale, 1.2 * scale)
        return root

    if kind == "street_lamp":
        root = bpy.data.objects.new(spec.get("name", "lamp"), None)
        bpy.context.collection.objects.link(root)
        root.location = (at[0], at[1], z)
        pole_m = styles.make_material("LampPole", (0.16, 0.18, 0.22), style_name, kind="metal", metallic=0.82)
        glow_e = 0.0 if spec.get("color") == "black" else 9.0
        glow_m = styles.make_material("LampBulb", (1.0, 0.82, 0.36) if glow_e else (0.18, 0.20, 0.26),
                                      style_name, kind="glow" if glow_e else "glass", emission=glow_e)
        rig.beveled_box("Pole", (0.14, 0.14, 3.0), 0.02, 1, (0, 0, 1.5), pole_m, root, style_name)
        rig.beveled_box("Lantern", (0.44, 0.44, 0.50), 0.04, 1, (0, 0, 3.15), glow_m, root, style_name)
        rig.beveled_box("Cap", (0.56, 0.56, 0.12), 0.02, 1, (0, 0, 3.44), pole_m, root, style_name)
        if glow_e > 0:
            ld = bpy.data.lights.new("LampPt", type="POINT")
            ld.color, ld.energy = (1.0, 0.78, 0.36), 65.0
            ld.shadow_soft_size = 0.3
            lo = bpy.data.objects.new("LampPt", ld)
            bpy.context.collection.objects.link(lo)
            lo.parent = root
            lo.location = (0, -0.30, 3.1)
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
        fm = styles.make_material("FrostLine", (0.64, 0.84, 1.0), style_name,
                                  kind="frost", emission=0.9, alpha=0.45)
        return rig.beveled_box(spec.get("name", "frost"), (12.0 * scale, 0.22, 0.22), 0.02, 1,
                               (at[0], at[1], z + 0.11), fm, style_name=style_name)

    if kind == "match_spark":
        sm = styles.make_material("Spark", (1.0, 0.80, 0.26), style_name, kind="glow", emission=12.0)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.14 * scale, location=(at[0], at[1], z + 0.2))
        s = bpy.context.active_object
        s.data.materials.append(sm)
        return s

    return None
