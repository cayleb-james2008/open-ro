"""Three distinct blocky-Roblox visual style presets for Blender 5.3 EEVEE."""

from __future__ import annotations

import bpy

PRESETS = {
    "storybook-knit": {
        "bevel": 0.08,
        "bevel_segments": 3,
        "roughness": 0.80,
        "specular": 0.22,
        "coat": 0.0,
        "sss": 0.14,
        "bump": 0.22,
        "outline": 0.0,
        "cel": False,
        "bloom": 0.28,
        "dof": True,
        "key_mult": 1.0,
        "rim_mult": 0.55,
        "sat": 1.02,
        "look": "AgX - Medium High Contrast",
    },
    "vinyl-toy": {
        "bevel": 0.032,
        "bevel_segments": 2,
        "roughness": 0.30,
        "specular": 0.65,
        "coat": 0.38,
        "sss": 0.04,
        "bump": 0.04,
        "outline": 0.0,
        "cel": False,
        "bloom": 0.10,
        "dof": False,
        "key_mult": 1.30,
        "rim_mult": 1.25,
        "sat": 1.28,
        "look": "AgX - High Contrast",
    },
    "comic-block": {
        "bevel": 0.042,
        "bevel_segments": 2,
        "roughness": 0.90,
        "specular": 0.10,
        "coat": 0.0,
        "sss": 0.0,
        "bump": 0.08,
        "outline": 0.022,
        "cel": True,
        "bloom": 0.08,
        "dof": False,
        "key_mult": 1.22,
        "rim_mult": 1.05,
        "sat": 1.20,
        "look": "AgX - High Contrast",
    },
}


def preset(style_name: str) -> dict:
    return PRESETS.get(style_name, PRESETS["storybook-knit"])


def _boost_sat(rgb: tuple[float, float, float], sat: float) -> tuple[float, float, float, float]:
    luma = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
    return (
        max(0.0, min(1.0, luma + (rgb[0] - luma) * sat)),
        max(0.0, min(1.0, luma + (rgb[1] - luma) * sat)),
        max(0.0, min(1.0, luma + (rgb[2] - luma) * sat)),
        1.0,
    )


def make_material(name: str, rgb: tuple[float, float, float], style_name: str, *,
                  kind: str = "cloth", emission: float = 0.0, alpha: float = 1.0,
                  metallic: float = 0.0, roughness: float | None = None) -> bpy.types.Material:
    """Create a style-aware Principled or 3-band Cel material with optional procedural texture bump."""
    cfg = preset(style_name)
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    col = _boost_sat(rgb, cfg["sat"])

    if emission > 0.0 and alpha >= 0.99 and kind == "glow":
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = col
        em.inputs["Strength"].default_value = emission
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        return mat

    if cfg["cel"] and alpha >= 0.99 and kind not in ("glass", "glow"):
        bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
        bsdf.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        s2r = nt.nodes.new("ShaderNodeShaderToRGB")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        e0 = ramp.color_ramp.elements[0]
        e0.position = 0.0
        e0.color = (col[0] * 0.42, col[1] * 0.40, col[2] * 0.50, 1.0)
        e1 = ramp.color_ramp.elements[1]
        e1.position = 0.34
        e1.color = (col[0] * 0.80, col[1] * 0.78, col[2] * 0.82, 1.0)
        e2 = ramp.color_ramp.elements.new(0.68)
        e2.color = (min(1.0, col[0] * 1.12), min(1.0, col[1] * 1.10), min(1.0, col[2] * 1.08), 1.0)
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = 1.0
        nt.links.new(bsdf.outputs["BSDF"], s2r.inputs["Shader"])
        nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        return mat

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Metallic"].default_value = metallic
    rval = roughness if roughness is not None else cfg["roughness"]
    if kind == "skin":
        rval = max(0.32, rval - 0.12)
        if "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = cfg["sss"]
    elif kind == "metal":
        rval = min(0.45, max(0.22, rval - 0.25))
    elif kind == "wood" and style_name == "storybook-knit":
        rval = 0.76
    bsdf.inputs["Roughness"].default_value = rval
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = cfg["specular"]
    if "Coat Weight" in bsdf.inputs and cfg["coat"] > 0 and kind not in ("glow", "frost"):
        bsdf.inputs["Coat Weight"].default_value = cfg["coat"]
        bsdf.inputs["Coat Roughness"].default_value = 0.18
    if emission > 0.0 and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = col
        bsdf.inputs["Emission Strength"].default_value = emission
    if alpha < 0.99:
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"

    # Procedural tactile bump for knit / corduroy / wood / stone
    bump_amt = cfg["bump"]
    if bump_amt > 0.01 and kind in ("knit", "corduroy", "wood", "stone", "plaid"):
        tex = nt.nodes.new("ShaderNodeTexCoord")
        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "X" if kind in ("corduroy", "wood") else "DIAGONAL"
        wave.inputs["Scale"].default_value = {"knit": 28.0, "corduroy": 38.0, "wood": 14.0, "stone": 12.0, "plaid": 22.0}[kind]
        wave.inputs["Distortion"].default_value = 2.6 if kind == "knit" else 1.4
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_amt * (1.25 if kind in ("knit", "corduroy") else 0.85)
        bump.inputs["Distance"].default_value = 0.02
        nt.links.new(tex.outputs["Object"], wave.inputs["Vector"])
        nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_outline_mat() -> bpy.types.Material:
    mat = bpy.data.materials.new(name="InkOutline")
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.04, 0.03, 0.05, 1.0)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_outline(obj: bpy.types.Object, style_name: str, outline_mat: bpy.types.Material, scale: float = 1.0) -> None:
    cfg = preset(style_name)
    if cfg["outline"] <= 0 or obj.type != "MESH":
        return
    obj.data.materials.append(outline_mat)
    mod = obj.modifiers.new(name="Outline", type="SOLIDIFY")
    mod.thickness = -cfg["outline"] * scale
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = len(obj.data.materials) - 1


def configure_scene(scene: bpy.types.Scene, style_name: str, width: int, height: int, samples: int) -> None:
    cfg = preset(style_name)
    engines = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = samples
    elif hasattr(scene.eevee, "samples"):
        scene.eevee.samples = samples
    if hasattr(scene.eevee, "use_shadows"):
        scene.eevee.use_shadows = True
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = cfg["look"]
    except TypeError:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = -0.28 if style_name == "vinyl-toy" else (-0.22 if style_name == "storybook-knit" else -0.14)
    scene.view_settings.gamma = 1.0
