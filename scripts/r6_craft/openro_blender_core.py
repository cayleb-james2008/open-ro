"""Shared Blender 5.2.2 LTS stylized anime geometry, 3-band cel shading, and render helpers.

Coordinate convention:
  - Blender scene space: Z-up, front facing -Y, ground at Z = 0.
  - Exported .mesh v2.00 / .glb / .fbx: Y-up (-Z forward, +Y up).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Iterable

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

import mesh_v2_io as MESH_IO

MAX_ROBLOX_TRIS = 20_000
CEL_GROUP_NAME = "OpenRo_Cel3Band"


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(hex_str: str) -> tuple[float, float, float, float]:
    h = hex_str.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    rgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return (srgb_to_linear(rgb[0]), srgb_to_linear(rgb[1]), srgb_to_linear(rgb[2]), 1.0)


def hex_to_rgb01(hex_str: str) -> np.ndarray:
    h = hex_str.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return np.array([int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)


def ensure_nodes(owner: Any) -> bpy.types.NodeTree:
    nt = getattr(owner, "node_tree", None)
    if nt is None:
        owner.use_nodes = True
        nt = owner.node_tree
    return nt


def reset_scene() -> bpy.types.Scene:
    """Reset Blender to an empty EEVEE scene with Standard color management."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    try:
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "None"
    except Exception:
        pass
    return sc


def setup_eevee_bloom(
    sc: bpy.types.Scene | None = None,
    threshold: float = 0.85,
    strength: float = 0.55,
    size: float = 0.65,
) -> None:
    """Configure Blender 5.2+ EEVEE CompositorNodeGlare ('Fog Glow') for crisp aura bloom."""
    scene = sc or bpy.context.scene
    if hasattr(scene, "compositing_node_group"):
        ng = bpy.data.node_groups.get("OpenRo_FogGlowComp")
        if ng is None:
            ng = bpy.data.node_groups.new("OpenRo_FogGlowComp", "CompositorNodeTree")
            ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            rl = ng.nodes.new("CompositorNodeRLayers")
            rl.location = (-360, 0)
            gl = ng.nodes.new("CompositorNodeGlare")
            gl.location = (0, 0)
            go = ng.nodes.new("NodeGroupOutput")
            go.location = (340, 0)
            ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
            ng.links.new(gl.outputs["Image"], go.inputs["Image"])
        else:
            gl = next((n for n in ng.nodes if n.bl_idname == "CompositorNodeGlare"), None)
        if gl is not None:
            gl.inputs["Type"].default_value = "Fog Glow"
            gl.inputs["Quality"].default_value = "High"
            gl.inputs["Threshold"].default_value = threshold
            gl.inputs["Strength"].default_value = strength
            gl.inputs["Size"].default_value = size
            if "Smoothness" in gl.inputs:
                gl.inputs["Smoothness"].default_value = 0.25
        scene.compositing_node_group = ng
    try:
        scene.render.use_compositing = True
    except Exception:
        pass


def save_rgba_png(arr_top_down: np.ndarray, out_path: Path) -> Path:
    """Save an (H, W, 3|4) float32 sRGB [0..1] top-down numpy array to PNG via bpy.data.images."""
    h, w, ch = arr_top_down.shape
    if ch == 3:
        rgba = np.concatenate([arr_top_down, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    else:
        rgba = arr_top_down
    rgba = np.clip(rgba, 0.0, 1.0)
    flipped = np.ascontiguousarray(rgba[::-1, :, :])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im = bpy.data.images.new(out_path.stem, width=w, height=h, alpha=True)
    im.colorspace_settings.name = "sRGB"
    im.pixels.foreach_set(flipped.ravel())
    im.filepath_raw = str(out_path)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)
    return out_path


def make_cel_material(
    name: str,
    base_hex: str,
    shadow_hex: str | None = None,
    highlight_hex: str | None = None,
    finish: str = "matte",
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    """Create a Principled BSDF material tagged with 3-band anime cel parameters."""
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing

    mat = bpy.data.materials.new(name=name)
    nt = ensure_nodes(mat)
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)

    base_rgba = hex_to_linear(base_hex)
    if shadow_hex is None:
        shadow_rgba = (
            max(0.0, base_rgba[0] * 0.50),
            max(0.0, base_rgba[1] * 0.48),
            max(0.0, min(1.0, base_rgba[2] * 0.72 + 0.025)),
            1.0,
        )
    else:
        shadow_rgba = hex_to_linear(shadow_hex)

    if highlight_hex is not None:
        hi_rgba = hex_to_linear(highlight_hex)
    else:
        hi_rgba = (
            min(1.0, base_rgba[0] * 1.24 + 0.06),
            min(1.0, base_rgba[1] * 1.24 + 0.06),
            min(1.0, base_rgba[2] * 1.28 + 0.08),
            1.0,
        )

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (250, 0)
    bsdf.inputs["Base Color"].default_value = base_rgba

    is_glow = finish == "glow" or emission_strength > 0.0
    if is_glow:
        bsdf.inputs["Roughness"].default_value = 0.16
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = base_rgba
            bsdf.inputs["Emission Strength"].default_value = emission_strength if emission_strength > 0.0 else 3.2
    elif finish == "metal":
        bsdf.inputs["Metallic"].default_value = 0.86
        bsdf.inputs["Roughness"].default_value = 0.22
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.72
    elif finish == "gloss":
        bsdf.inputs["Metallic"].default_value = 0.04
        bsdf.inputs["Roughness"].default_value = 0.42
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.28
    elif finish == "toon_matte":
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.92
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.0
    else:
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.82
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.08

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mat["cel_is_glow"] = bool(is_glow)
    mat["cel_finish"] = finish
    mat["cel_base"] = list(base_rgba)
    mat["cel_shadow"] = list(shadow_rgba)
    mat["cel_hi"] = list(hi_rgba)
    return mat


def make_textured_cel_material(
    name: str,
    image_path: Path,
    finish: str = "matte",
    shadow_tint: tuple[float, float, float] = (0.56, 0.52, 0.74),
) -> bpy.types.Material:
    """Create a material backed by an sRGB texture image (GLB/FBX safe + cel-shaded in QA)."""
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing

    mat = bpy.data.materials.new(name=name)
    nt = ensure_nodes(mat)
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-180, 120)
    img = bpy.data.images.load(str(image_path), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    tex.image = img

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (250, 0)
    bsdf.inputs["Metallic"].default_value = 0.0
    if finish == "toon_matte":
        bsdf.inputs["Roughness"].default_value = 0.92
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.0
    else:
        bsdf.inputs["Roughness"].default_value = 0.78 if finish == "matte" else 0.42
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.08 if finish == "matte" else 0.28
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mat["cel_is_glow"] = False
    mat["cel_finish"] = finish
    mat["cel_use_tex"] = True
    mat["cel_tex_name"] = img.name
    mat["cel_shadow_tint"] = list(shadow_tint)
    return mat


def make_roblox_pbr_material(
    name: str,
    base_hex: str,
    *,
    finish: str = "cloth",
    metallic: float | None = None,
    roughness: float | None = None,
    specular: float | None = None,
    emission_hex: str | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    """Create a smooth stylized Roblox Studio Principled BSDF material without harsh cel quantization."""
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing

    presets = {
        "skin": (0.0, 0.62, 0.22),
        "cloth": (0.0, 0.78, 0.14),
        "hair": (0.0, 0.56, 0.26),
        "metal": (0.88, 0.24, 0.75),
        "armor": (0.16, 0.34, 0.48),
        "glow": (0.0, 0.18, 0.35),
    }
    def_m, def_r, def_s = presets.get(finish, (0.0, 0.72, 0.18))
    m_val = def_m if metallic is None else metallic
    r_val = def_r if roughness is None else roughness
    s_val = def_s if specular is None else specular

    mat = bpy.data.materials.new(name=name)
    nt = ensure_nodes(mat)
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    base_rgba = hex_to_linear(base_hex)
    bsdf.inputs["Base Color"].default_value = base_rgba
    bsdf.inputs["Metallic"].default_value = m_val
    bsdf.inputs["Roughness"].default_value = r_val
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = s_val
    if emission_hex is not None or emission_strength > 0.0 or finish == "glow":
        em_rgba = hex_to_linear(emission_hex or base_hex)
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = em_rgba
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength if emission_strength > 0.0 else 2.2
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mat["openro_studio_pbr"] = True
    mat["cel_is_glow"] = bool(finish == "glow" or emission_strength > 0.0)
    mat["cel_finish"] = finish
    mat["cel_base"] = list(base_rgba)
    return mat


def make_textured_roblox_pbr_material(
    name: str,
    image_path: Path,
    *,
    finish: str = "cloth",
    metallic: float = 0.0,
    roughness: float | None = None,
    specular: float | None = None,
    emission_path: Path | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    """Create a textured Principled BSDF material for Roblox Studio stylized PBR renders."""
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing

    def_r = 0.60 if finish == "skin" else 0.56 if finish == "hair" else 0.74 if finish == "cloth" else 0.34
    def_s = 0.22 if finish == "skin" else 0.26 if finish == "hair" else 0.16 if finish == "cloth" else 0.42
    r_val = def_r if roughness is None else roughness
    s_val = def_s if specular is None else specular

    mat = bpy.data.materials.new(name=name)
    nt = ensure_nodes(mat)
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-200, 120)
    img = bpy.data.images.load(str(image_path), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    tex.image = img

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = r_val
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = s_val
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if emission_path is not None and emission_strength > 0.0:
        etex = nt.nodes.new("ShaderNodeTexImage")
        etex.location = (-200, -160)
        eimg = bpy.data.images.load(str(emission_path), check_existing=True)
        eimg.colorspace_settings.name = "sRGB"
        etex.image = eimg
        if "Emission Color" in bsdf.inputs:
            nt.links.new(etex.outputs["Color"], bsdf.inputs["Emission Color"])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    mat["openro_studio_pbr"] = True
    mat["cel_is_glow"] = False
    mat["cel_finish"] = finish
    mat["cel_use_tex"] = True
    mat["cel_tex_name"] = img.name
    return mat


def _build_cel3band_group() -> bpy.types.NodeTree:
    existing = bpy.data.node_groups.get(CEL_GROUP_NAME)
    if existing is not None:
        return existing

    ng = bpy.data.node_groups.new(CEL_GROUP_NAME, "ShaderNodeTree")
    for nm, kind, default in (
        ("Base Color", "Color", (0.8, 0.8, 0.8, 1.0)),
        ("Shadow Color", "Color", (0.35, 0.32, 0.52, 1.0)),
        ("Highlight Color", "Color", (0.95, 0.95, 1.0, 1.0)),
        ("Rim Strength", "Float", 0.32),
        ("Spec Strength", "Float", 0.24),
        ("Spec Size", "Float", 0.14),
    ):
        sock = ng.interface.new_socket(nm, in_out="INPUT", socket_type=f"NodeSocket{kind}")
        sock.default_value = default
    ng.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")

    gi = ng.nodes.new("NodeGroupInput")
    gi.location = (-860, 0)
    go = ng.nodes.new("NodeGroupOutput")
    go.location = (820, 0)

    diff = ng.nodes.new("ShaderNodeBsdfDiffuse")
    diff.location = (-840, -240)
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)

    s2r = ng.nodes.new("ShaderNodeShaderToRGB")
    s2r.location = (-640, -240)
    ng.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])

    bw = ng.nodes.new("ShaderNodeRGBToBW")
    bw.location = (-440, -240)
    ng.links.new(s2r.outputs["Color"], bw.inputs["Color"])

    mid_mix = ng.nodes.new("ShaderNodeMix")
    mid_mix.data_type = "RGBA"
    mid_mix.location = (-440, 120)
    mid_mix.inputs["Factor"].default_value = 0.48
    ng.links.new(gi.outputs["Shadow Color"], mid_mix.inputs[6])
    ng.links.new(gi.outputs["Base Color"], mid_mix.inputs[7])

    step_mid = ng.nodes.new("ShaderNodeMapRange")
    step_mid.interpolation_type = "SMOOTHSTEP"
    step_mid.clamp = True
    step_mid.location = (-240, -140)
    step_mid.inputs[1].default_value = 0.22
    step_mid.inputs[2].default_value = 0.26
    ng.links.new(bw.outputs["Val"], step_mid.inputs[0])

    step_lit = ng.nodes.new("ShaderNodeMapRange")
    step_lit.interpolation_type = "SMOOTHSTEP"
    step_lit.clamp = True
    step_lit.location = (-240, -340)
    step_lit.inputs[1].default_value = 0.46
    step_lit.inputs[2].default_value = 0.50
    ng.links.new(bw.outputs["Val"], step_lit.inputs[0])

    col_sm = ng.nodes.new("ShaderNodeMix")
    col_sm.data_type = "RGBA"
    col_sm.location = (0, 120)
    ng.links.new(step_mid.outputs[0], col_sm.inputs[0])
    ng.links.new(gi.outputs["Shadow Color"], col_sm.inputs[6])
    ng.links.new(mid_mix.outputs[2], col_sm.inputs[7])

    col_ml = ng.nodes.new("ShaderNodeMix")
    col_ml.data_type = "RGBA"
    col_ml.location = (190, 120)
    ng.links.new(step_lit.outputs[0], col_ml.inputs[0])
    ng.links.new(col_sm.outputs[2], col_ml.inputs[6])
    ng.links.new(gi.outputs["Base Color"], col_ml.inputs[7])

    gloss = ng.nodes.new("ShaderNodeBsdfGlossy")
    gloss.location = (-840, -520)
    gloss.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    gloss.inputs["Roughness"].default_value = 0.22

    gs2r = ng.nodes.new("ShaderNodeShaderToRGB")
    gs2r.location = (-640, -520)
    ng.links.new(gloss.outputs["BSDF"], gs2r.inputs["Shader"])

    gbw = ng.nodes.new("ShaderNodeRGBToBW")
    gbw.location = (-440, -520)
    ng.links.new(gs2r.outputs["Color"], gbw.inputs["Color"])

    spec_step = ng.nodes.new("ShaderNodeMapRange")
    spec_step.interpolation_type = "SMOOTHSTEP"
    spec_step.clamp = True
    spec_step.location = (-240, -520)
    spec_step.inputs[1].default_value = 0.34
    spec_step.inputs[2].default_value = 0.40
    ng.links.new(gbw.outputs["Val"], spec_step.inputs[0])

    spec_mul = ng.nodes.new("ShaderNodeMath")
    spec_mul.operation = "MULTIPLY"
    spec_mul.use_clamp = True
    spec_mul.location = (0, -480)
    ng.links.new(spec_step.outputs[0], spec_mul.inputs[0])
    ng.links.new(gi.outputs["Spec Strength"], spec_mul.inputs[1])

    col_spec = ng.nodes.new("ShaderNodeMix")
    col_spec.data_type = "RGBA"
    col_spec.location = (380, 80)
    ng.links.new(spec_mul.outputs[0], col_spec.inputs[0])
    ng.links.new(col_ml.outputs[2], col_spec.inputs[6])
    ng.links.new(gi.outputs["Highlight Color"], col_spec.inputs[7])

    lw = ng.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-440, 380)
    lw.inputs["Blend"].default_value = 0.25

    rim_step = ng.nodes.new("ShaderNodeMapRange")
    rim_step.interpolation_type = "SMOOTHSTEP"
    rim_step.clamp = True
    rim_step.location = (-240, 380)
    rim_step.inputs[1].default_value = 0.64
    rim_step.inputs[2].default_value = 0.76
    ng.links.new(lw.outputs["Facing"], rim_step.inputs[0])

    rim_mul = ng.nodes.new("ShaderNodeMath")
    rim_mul.operation = "MULTIPLY"
    rim_mul.use_clamp = True
    rim_mul.location = (0, 380)
    ng.links.new(rim_step.outputs[0], rim_mul.inputs[0])
    ng.links.new(gi.outputs["Rim Strength"], rim_mul.inputs[1])

    col_rim = ng.nodes.new("ShaderNodeMix")
    col_rim.data_type = "RGBA"
    col_rim.location = (560, 80)
    ng.links.new(rim_mul.outputs[0], col_rim.inputs[0])
    ng.links.new(col_spec.outputs[2], col_rim.inputs[6])
    ng.links.new(gi.outputs["Highlight Color"], col_rim.inputs[7])

    em = ng.nodes.new("ShaderNodeEmission")
    em.location = (690, 0)
    em.inputs["Strength"].default_value = 1.0
    ng.links.new(col_rim.outputs[2], em.inputs["Color"])
    ng.links.new(em.outputs["Emission"], go.inputs["Shader"])

    return ng


def apply_cel_shading(obs: Iterable[bpy.types.Object]) -> None:
    """Convert non-glow materials on obs to crisp 3-band cel shaders for QA renders."""
    cel_ng = _build_cel3band_group()
    seen: set[str] = set()
    for ob in obs:
        if ob.type != "MESH":
            continue
        for slot in ob.material_slots:
            mat = slot.material
            if mat is None or mat.name in seen:
                continue
            seen.add(mat.name)
            if mat.get("cel_is_glow", False) or mat.get("openro_studio_pbr", False):
                continue

            nt = ensure_nodes(mat)
            # Preserve texture or Principled Base Color on imported GLB materials (Hunyuan3D / Forma)
            inferred_img = bpy.data.images.get(mat.get("cel_tex_name", "")) if mat.get("cel_use_tex", False) else None
            inferred_base = mat.get("cel_base", None)
            if inferred_img is None and inferred_base is None:
                for node in nt.nodes:
                    if node.type == "TEX_IMAGE" and getattr(node, "image", None) is not None:
                        inferred_img = node.image
                        break
                if inferred_img is None:
                    for node in nt.nodes:
                        if node.type == "BSDF_PRINCIPLED":
                            col = tuple(node.inputs["Base Color"].default_value)
                            inferred_base = list(col)
                            break

            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            out.location = (420, 0)
            grp = nt.nodes.new("ShaderNodeGroup")
            grp.node_tree = cel_ng
            grp.location = (120, 0)

            finish = mat.get("cel_finish", "matte")
            if finish == "metal":
                grp.inputs["Rim Strength"].default_value = 0.42
                grp.inputs["Spec Strength"].default_value = 0.60
            elif finish == "gloss":
                grp.inputs["Rim Strength"].default_value = 0.24
                grp.inputs["Spec Strength"].default_value = 0.18
            elif finish == "toon_matte":
                grp.inputs["Rim Strength"].default_value = 0.14
                grp.inputs["Spec Strength"].default_value = 0.0
            else:
                grp.inputs["Rim Strength"].default_value = 0.16
                grp.inputs["Spec Strength"].default_value = 0.03

            if inferred_img is not None:
                img = inferred_img
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.location = (-360, 120)
                tex.image = img
                tint = mat.get("cel_shadow_tint", [0.64, 0.60, 0.76])
                sh_mix = nt.nodes.new("ShaderNodeMix")
                sh_mix.data_type = "RGBA"
                sh_mix.blend_type = "MULTIPLY"
                sh_mix.location = (-120, -20)
                sh_mix.inputs[0].default_value = 1.0
                sh_mix.inputs[7].default_value = (float(tint[0]), float(tint[1]), float(tint[2]), 1.0)
                nt.links.new(tex.outputs["Color"], sh_mix.inputs[6])
                nt.links.new(tex.outputs["Color"], grp.inputs["Base Color"])
                nt.links.new(sh_mix.outputs[2], grp.inputs["Shadow Color"])
                hi_mix = nt.nodes.new("ShaderNodeMix")
                hi_mix.data_type = "RGBA"
                hi_mix.blend_type = "MIX"
                hi_mix.location = (-120, 180)
                hi_mix.inputs[0].default_value = 0.22
                hi_mix.inputs[7].default_value = (0.94, 0.95, 1.0, 1.0)
                nt.links.new(tex.outputs["Color"], hi_mix.inputs[6])
                nt.links.new(hi_mix.outputs[2], grp.inputs["Highlight Color"])
            else:
                base_col = tuple(inferred_base) if inferred_base is not None else (0.8, 0.8, 0.8, 1.0)
                sh_col = mat.get("cel_shadow", None)
                if sh_col is None:
                    sh_col = [base_col[0] * 0.50, base_col[1] * 0.48, min(1.0, base_col[2] * 0.72 + 0.025), 1.0]
                hi_col = mat.get("cel_hi", None)
                if hi_col is None:
                    hi_col = [min(1.0, base_col[0] * 1.24 + 0.06), min(1.0, base_col[1] * 1.24 + 0.06), min(1.0, base_col[2] * 1.28 + 0.08), 1.0]
                grp.inputs["Base Color"].default_value = base_col
                grp.inputs["Shadow Color"].default_value = tuple(sh_col)
                grp.inputs["Highlight Color"].default_value = tuple(hi_col)

            nt.links.new(grp.outputs["Shader"], out.inputs["Surface"])


def apply_ink_outlines(
    obs: Iterable[bpy.types.Object],
    *,
    thickness: float = 0.0042,
    ink_hex: str = "#0B0C12",
) -> None:
    """Attach a non-destructive backface-culled inverted-hull cel ink outline modifier for QA renders."""
    mat_name = "OpenRo_InkOutlineMat"
    ink_mat = bpy.data.materials.get(mat_name)
    if ink_mat is None:
        ink_mat = bpy.data.materials.new(name=mat_name)
        ink_mat.use_backface_culling = True
        nt = ensure_nodes(ink_mat)
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (280, 0)
        em = nt.nodes.new("ShaderNodeEmission")
        em.location = (40, 0)
        em.inputs["Color"].default_value = hex_to_linear(ink_hex)
        em.inputs["Strength"].default_value = 1.0
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
        ink_mat["cel_is_glow"] = True

    for ob in obs:
        if ob.type != "MESH" or ob.name.startswith("RenderOnly_"):
            continue
        if any(m is not None and m.get("cel_is_glow", False) for m in ob.data.materials):
            continue
        if any(mod.name == "OpenRo_InkOutline" for mod in ob.modifiers):
            continue
        slot_idx = -1
        for i, m in enumerate(ob.data.materials):
            if m is ink_mat:
                slot_idx = i
                break
        if slot_idx < 0:
            ob.data.materials.append(ink_mat)
            slot_idx = len(ob.data.materials) - 1
        mod = ob.modifiers.new("OpenRo_InkOutline", "SOLIDIFY")
        mod.thickness = abs(thickness)
        mod.offset = 1.0
        mod.use_even_offset = True
        mod.use_flip_normals = True
        mod.use_rim = False
        mod.material_offset = slot_idx


def remove_ink_outlines(obs: Iterable[bpy.types.Object]) -> None:
    """Strip QA ink outline modifiers cleanly if exporting geometry afterwards."""
    for ob in obs:
        if ob.type != "MESH":
            continue
        mod = ob.modifiers.get("OpenRo_InkOutline")
        if mod is not None:
            ob.modifiers.remove(mod)


def finalize_bmesh(
    bm: bmesh.types.BMesh,
    name: str,
    mat: bpy.types.Material,
    *,
    smooth: bool = True,
    attach_to: str | None = None,
) -> bpy.types.Object:
    """Create a Blender mesh object from a BMesh, link it to the active scene, and assign UV/material."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")

    for poly in mesh.polygons:
        poly.use_smooth = smooth

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if attach_to:
        obj["AttachTo"] = attach_to
    return obj


def make_beveled_prism(
    name: str,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    bevel_width: float = 0.015,
    bevel_segments: int = 2,
    taper_top: tuple[float, float] = (1.0, 1.0),
    attach_to: str | None = None,
) -> bpy.types.Object:
    """Create a beveled, optionally top-tapered prism (never a raw flat box)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
        if v.co.z > 0.0:
            v.co.x *= taper_top[0]
            v.co.y *= taper_top[1]
    if bevel_width > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=bm.edges[:],
            offset=bevel_width,
            segments=bevel_segments,
            profile=0.5,
            affect="EDGES",
        )
    rot_m = Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    xform = Matrix.Translation(center) @ rot_m
    bmesh.ops.transform(bm, matrix=xform, verts=bm.verts[:])
    return finalize_bmesh(bm, name, mat, smooth=True, attach_to=attach_to)


def make_tapered_limb(
    name: str,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    mat: bpy.types.Material,
    *,
    segments: int = 12,
    rings: int = 3,
    attach_to: str | None = None,
) -> bpy.types.Object:
    """Create a smooth tapered multi-ring cylinder between p0 and p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    axis = v1 - v0
    length = axis.length
    if length < 1e-5:
        axis = Vector((0.0, 0.0, 1.0))
        length = 1e-4
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(axis.normalized())
    rot_m = quat.to_matrix().to_4x4()

    bm = bmesh.new()
    ring_verts: list[list[bmesh.types.BMVert]] = []
    for ri in range(rings + 1):
        t = ri / rings
        z = t * length
        rad = r0 * (1.0 - t) + r1 * t
        row: list[bmesh.types.BMVert] = []
        for si in range(segments):
            ang = (2.0 * math.pi * si) / segments
            pt = v0 + (rot_m @ Vector((math.cos(ang) * rad, math.sin(ang) * rad, z)))
            row.append(bm.verts.new(pt))
        ring_verts.append(row)

    for ri in range(rings):
        for si in range(segments):
            sn = (si + 1) % segments
            bm.faces.new(
                (ring_verts[ri][si], ring_verts[ri][sn], ring_verts[ri + 1][sn], ring_verts[ri + 1][si])
            )
    bm.faces.new(list(reversed(ring_verts[0])))
    bm.faces.new(ring_verts[-1])
    return finalize_bmesh(bm, name, mat, smooth=True, attach_to=attach_to)


def make_sculpted_ellipsoid(
    name: str,
    center: tuple[float, float, float],
    radii: tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    u_seg: int = 16,
    v_seg: int = 10,
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    attach_to: str | None = None,
) -> bpy.types.Object:
    """Create a smooth UV-sphere ellipsoid."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u_seg, v_segments=v_seg, radius=1.0)
    rx, ry, rz = radii
    rot_m = Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    for v in bm.verts:
        v.co = Vector(center) + (rot_m @ Vector((v.co.x * rx, v.co.y * ry, v.co.z * rz)))
    return finalize_bmesh(bm, name, mat, smooth=True, attach_to=attach_to)


def make_curve_hair_lock(
    name: str,
    root: tuple[float, float, float],
    direction: tuple[float, float, float],
    length: float,
    width: float,
    mat: bpy.types.Material,
    *,
    curve_bend: tuple[float, float, float] = (0.0, 0.0, -0.08),
    profile: str = "diamond",
    tilt_deg: float = 0.0,
    root_taper: float = 0.72,
    mid_swell: float = 1.18,
    resolution_u: int = 8,
    attach_to: str = "Head",
) -> bpy.types.Object:
    """Create a sculpted Bezier-curve hair lock with diamond/ribbon bevel profile converted to mesh."""
    # Diamond or broad ribbon bevel profile
    prof_curve = bpy.data.curves.new(f"{name}_Prof", type="CURVE")
    prof_curve.dimensions = "2D"
    prof_sp = prof_curve.splines.new("POLY")
    if profile == "diamond":
        pts = [(0.0, 0.30, 0.0), (1.0, 0.0, 0.0), (0.0, -0.26, 0.0), (-1.0, 0.0, 0.0)]
    elif profile == "blade":
        pts = [(0.0, 0.42, 0.0), (1.0, -0.05, 0.0), (0.0, -0.18, 0.0), (-1.0, -0.05, 0.0)]
    else:
        pts = [
            (-1.0, -0.08, 0.0),
            (-0.45, 0.24, 0.0),
            (0.45, 0.24, 0.0),
            (1.0, -0.08, 0.0),
            (0.35, -0.20, 0.0),
            (-0.35, -0.20, 0.0),
        ]
    prof_sp.points.add(len(pts) - 1)
    for i, (px, py, pz) in enumerate(pts):
        prof_sp.points[i].co = (px * width * 0.5, py * width * 0.5, pz, 1.0)
    prof_sp.use_cyclic_u = True
    prof_obj = bpy.data.objects.new(f"{name}_ProfObj", prof_curve)
    bpy.context.scene.collection.objects.link(prof_obj)

    curve = bpy.data.curves.new(f"{name}_Curve", type="CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = resolution_u
    curve.bevel_mode = "OBJECT"
    curve.bevel_object = prof_obj
    curve.use_fill_caps = True

    sp = curve.splines.new("BEZIER")
    sp.bezier_points.add(3)
    d = Vector(direction).normalized()
    r_v = Vector(root)
    b_v = Vector(curve_bend)

    radii = [root_taper, mid_swell, 0.72, 0.04]
    fracs = [0.0, 0.34, 0.72, 1.0]
    for i, (fr, rad) in enumerate(zip(fracs, radii)):
        pt = sp.bezier_points[i]
        pos = r_v + d * (length * fr) + b_v * (fr * fr)
        pt.co = pos
        pt.radius = rad
        pt.tilt = math.radians(tilt_deg)
        pt.handle_left_type = "AUTO"
        pt.handle_right_type = "AUTO"

    c_obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(c_obj)
    bpy.context.view_layer.update()

    bpy.ops.object.select_all(action="DESELECT")
    c_obj.select_set(True)
    bpy.context.view_layer.objects.active = c_obj
    bpy.ops.object.convert(target="MESH")
    mesh_obj = bpy.context.view_layer.objects.active
    mesh_obj.data.materials.append(mat)
    for p in mesh_obj.data.polygons:
        p.use_smooth = True
    mesh_obj["AttachTo"] = attach_to

    bpy.data.objects.remove(prof_obj, do_unlink=True)
    bpy.data.curves.remove(prof_curve)
    return mesh_obj


def apply_subsurf_solidify(
    obj: bpy.types.Object,
    subsurf_levels: int = 1,
    thickness: float = 0.018,
    offset: float = 0.0,
) -> bpy.types.Object:
    """Apply smooth Subdivision + Solidify to a garment/panel mesh."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    if subsurf_levels > 0:
        sub = obj.modifiers.new("OpenRoSubsurf", "SUBSURF")
        sub.levels = subsurf_levels
        sub.render_levels = subsurf_levels
        bpy.ops.object.modifier_apply(modifier=sub.name)

    if thickness > 0.0:
        sol = obj.modifiers.new("OpenRoSolidify", "SOLIDIFY")
        sol.thickness = thickness
        sol.offset = offset
        sol.use_rim = True
        bpy.ops.object.modifier_apply(modifier=sol.name)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def make_cloth_surface(
    name: str,
    grid_pts: list[list[tuple[float, float, float]]],
    mat: bpy.types.Material,
    *,
    subsurf_levels: int = 1,
    thickness: float = 0.018,
    offset: float = 0.0,
    attach_to: str | None = "Torso",
) -> bpy.types.Object:
    """Build a quad-grid garment panel and sculpt it with Subsurf + Solidify."""
    bm = bmesh.new()
    vert_grid = [[bm.verts.new(pt) for pt in row] for row in grid_pts]
    n_rows = len(vert_grid)
    n_cols = len(vert_grid[0])
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for r in range(n_rows - 1):
        v0, v1 = r / max(n_rows - 1, 1), (r + 1) / max(n_rows - 1, 1)
        for c in range(n_cols - 1):
            u0, u1 = c / max(n_cols - 1, 1), (c + 1) / max(n_cols - 1, 1)
            try:
                f = bm.faces.new(
                    (vert_grid[r][c], vert_grid[r][c + 1], vert_grid[r + 1][c + 1], vert_grid[r + 1][c])
                )
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_layer].uv = uv
            except ValueError:
                pass
    obj = finalize_bmesh(bm, name, mat, smooth=True, attach_to=attach_to)
    return apply_subsurf_solidify(obj, subsurf_levels=subsurf_levels, thickness=thickness, offset=offset)


def apply_box_uv_if_missing(obs: Iterable[bpy.types.Object]) -> None:
    """Ensure every mesh object has valid non-zero UV coordinates while preserving existing R6 UVs."""
    for ob in obs:
        if ob.type != "MESH" or ob.data is None:
            continue
        me = ob.data
        if not me.uv_layers:
            me.uv_layers.new(name="UVMap")
        uv_obj = me.uv_layers.active or me.uv_layers[0]
        me.uv_layers.active = uv_obj
        uv_layer = uv_obj.data
        verts = me.vertices
        mats = ob.data.materials
        for poly in me.polygons:
            if 0 <= poly.material_index < len(mats):
                mat = mats[poly.material_index]
                if mat is not None and mat.get("cel_use_tex", False):
                    continue
            # Preserve existing non-zero UVs if already authored (e.g. cloth grids or R6 meshes)
            has_nonzero = any(
                abs(uv_layer[li].uv[0]) > 1e-5 or abs(uv_layer[li].uv[1]) > 1e-5 for li in poly.loop_indices
            )
            if has_nonzero:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                co = verts[me.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    u, v = co.x * 0.35 + 0.5, co.y * 0.35 + 0.5
                elif ax >= ay and ax >= az:
                    u, v = co.y * 0.35 + 0.5, co.z * 0.35 + 0.5
                else:
                    u, v = co.x * 0.35 + 0.5, co.z * 0.35 + 0.5
                uv_layer[li].uv = (max(0.0, min(1.0, u)), max(0.0, min(1.0, v)))


def count_tris(obs: Iterable[bpy.types.Object]) -> int:
    total = 0
    for ob in obs:
        if ob.type == "MESH" and ob.data is not None:
            ob.data.calc_loop_triangles()
            total += len(ob.data.loop_triangles)
    return total


def decimate_object_to_cap(ob: bpy.types.Object, max_tris: int) -> int:
    me = ob.data
    me.calc_loop_triangles()
    tris = len(me.loop_triangles)
    if tris <= max_tris:
        return tris
    ratio = max(0.01, (max_tris * 0.90) / float(tris))
    mod = ob.modifiers.new("OpenRoCap", "DECIMATE")
    mod.ratio = ratio
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=mod.name)
    me.calc_loop_triangles()
    return len(me.loop_triangles)


def join_objects(obs: list[bpy.types.Object], name: str) -> bpy.types.Object:
    mesh_obs = [o for o in obs if o.type == "MESH" and len(o.data.vertices) > 0]
    if not mesh_obs:
        raise RuntimeError(f"No mesh objects to join for {name}")
    apply_box_uv_if_missing(mesh_obs)
    for o in mesh_obs:
        if o.data.uv_layers:
            o.data.uv_layers[0].active = True
            o.data.uv_layers[0].active_render = True
    bpy.ops.object.select_all(action="DESELECT")
    for o in mesh_obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = mesh_obs[0]
    if len(mesh_obs) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = name
    if joined.data.uv_layers:
        joined.data.uv_layers[0].active = True
        joined.data.uv_layers[0].active_render = True
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return joined


def export_glb_and_fbx(obs: list[bpy.types.Object], glb_path: Path, fbx_path: Path) -> None:
    """Export selected objects to .glb and .fbx cleanly."""
    glb_path.parent.mkdir(parents=True, exist_ok=True)
    fbx_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in obs:
        if ob.type == "MESH":
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob

    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_animations=False,
    )
    bpy.ops.export_scene.fbx(
        filepath=str(fbx_path),
        use_selection=True,
        object_types={"MESH"},
        use_mesh_modifiers=True,
        mesh_smooth_type="FACE",
        add_leaf_bones=False,
        use_triangles=True,
        apply_scale_options="FBX_SCALE_UNITS",
        path_mode="AUTO",
        bake_anim=False,
    )


def setup_studio_lights(
    center: Vector,
    radius: float,
    *,
    bg_color: tuple[float, float, float, float] = (0.06, 0.08, 0.14, 1.0),
    bg_strength: float = 0.65,
    twilight_horizon: bool = False,
) -> list[bpy.types.Object]:
    sc = bpy.context.scene
    world = bpy.data.worlds.get("OpenRo_World") or bpy.data.worlds.new("OpenRo_World")
    sc.world = world
    nt = ensure_nodes(world)
    bg = nt.nodes.get("Background")
    if twilight_horizon:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputWorld")
        out.location = (500, 0)
        bg_node = nt.nodes.new("ShaderNodeBackground")
        bg_node.location = (260, 0)
        bg_node.inputs[1].default_value = 0.95
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-460, 0)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-260, 0)
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-40, 0)
        cr = ramp.color_ramp
        cr.elements[0].position = 0.0
        cr.elements[0].color = (0.04, 0.10, 0.22, 1.0)
        cr.elements[1].position = 0.45
        cr.elements[1].color = (0.03, 0.04, 0.11, 1.0)
        e_hor = cr.elements.new(0.14)
        e_hor.color = (0.14, 0.12, 0.30, 1.0)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-160, 0)
        mr.inputs[1].default_value = -0.1
        mr.inputs[2].default_value = 0.65
        nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Z"], mr.inputs[0])
        nt.links.new(mr.outputs[0], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bg_node.inputs["Color"])
        nt.links.new(bg_node.outputs["Background"], out.inputs["Surface"])
    elif bg:
        bg.inputs[0].default_value = bg_color
        bg.inputs[1].default_value = bg_strength

    lights: list[bpy.types.Object] = []
    specs = [
        ("OpenRo_Key", (-1.6, -2.8, 1.35), 2.5, "SUN", (1.0, 0.96, 0.90), True, 20.0),
        ("OpenRo_Fill", (1.9, -2.2, 0.35), 1.3, "SUN", (0.76, 0.88, 1.0), False, 30.0),
        ("OpenRo_FaceFill", (0.0, -3.2, -0.10), 0.72, "SUN", (1.0, 0.98, 0.96), False, 35.0),
        ("OpenRo_Rim", (0.5, 2.6, 1.6), 1.85, "SUN", (0.65, 0.86, 1.0), False, 12.0),
    ]
    for name, offset, energy, ltype, col, use_sh, ang_deg in specs:
        ldata = bpy.data.lights.new(name=name, type=ltype)
        ldata.energy = energy
        ldata.color = col
        ldata.use_shadow = use_sh
        if ltype == "SUN":
            ldata.angle = math.radians(ang_deg)
        lobj = bpy.data.objects.new(name, ldata)
        sc.collection.objects.link(lobj)
        lobj.location = center + Vector(offset) * max(radius, 0.5)
        lobj.rotation_euler = (center - lobj.location).to_track_quat("-Z", "Y").to_euler()
        lights.append(lobj)
    return lights


def setup_roblox_studio_lights(
    center: Vector,
    radius: float,
    *,
    bg_color: tuple[float, float, float, float] = (0.004, 0.005, 0.008, 1.0),
    bg_strength: float = 0.68,
) -> list[bpy.types.Object]:
    """Configure soft 3D Roblox Studio PBR lighting with even front+back readability."""
    sc = bpy.context.scene
    world = bpy.data.worlds.get("OpenRo_World") or bpy.data.worlds.new("OpenRo_World")
    sc.world = world
    nt = ensure_nodes(world)
    bg = nt.nodes.get("Background")
    if bg is None:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputWorld")
        bg = nt.nodes.new("ShaderNodeBackground")
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    bg.inputs[0].default_value = bg_color
    bg.inputs[1].default_value = bg_strength

    lights: list[bpy.types.Object] = []
    specs = [
        ("OpenRo_StudioKeyFront", (-1.4, -3.0, 1.6), 2.35, "SUN", (1.0, 0.97, 0.93), True, 34.0),
        ("OpenRo_StudioFillFront", (1.8, -2.6, 0.5), 1.45, "SUN", (0.90, 0.94, 1.0), False, 40.0),
        ("OpenRo_StudioBackKey", (1.3, 3.0, 1.5), 2.15, "SUN", (0.98, 0.97, 1.0), False, 34.0),
        ("OpenRo_StudioBackFill", (-1.5, 2.4, 0.4), 1.20, "SUN", (0.86, 0.90, 0.98), False, 42.0),
        ("OpenRo_StudioTop", (0.0, 0.0, 3.5), 0.90, "SUN", (1.0, 0.98, 0.96), False, 45.0),
    ]
    for name, offset, energy, ltype, col, use_sh, ang_deg in specs:
        ldata = bpy.data.lights.new(name=name, type=ltype)
        ldata.energy = energy
        ldata.color = col
        ldata.use_shadow = use_sh
        ldata.angle = math.radians(ang_deg)
        lobj = bpy.data.objects.new(name, ldata)
        sc.collection.objects.link(lobj)
        lobj.location = center + Vector(offset) * max(radius, 0.5)
        lobj.rotation_euler = (center - lobj.location).to_track_quat("-Z", "Y").to_euler()
        lights.append(lobj)
    return lights


def _spawn_studio_grid_floor(z_level: float = 0.0, half_extent: float = 12.0, spacing: float = 0.36) -> bpy.types.Object:
    """Spawn a temporary subtle dark Blender grid studio floor for turntable/front-back renders."""
    mat_name = "OpenRo_StudioGridFloorMat"
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        mat = bpy.data.materials.new(name=mat_name)
        nt = ensure_nodes(mat)
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (760, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (480, 0)
        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.85
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.08

        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-560, 0)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-380, 0)
        nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

        def _grid_axis(sock: Any, x_off: int, y_off: int) -> Any:
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = (2.0 * math.pi) / max(spacing, 0.05)
            mul.location = (x_off, y_off)
            nt.links.new(sock, mul.inputs[0])
            cs = nt.nodes.new("ShaderNodeMath")
            cs.operation = "COSINE"
            cs.location = (x_off + 150, y_off)
            nt.links.new(mul.outputs[0], cs.inputs[0])
            gt = nt.nodes.new("ShaderNodeMapRange")
            gt.location = (x_off + 300, y_off)
            gt.inputs[1].default_value = 0.96
            gt.inputs[2].default_value = 0.995
            gt.clamp = True
            nt.links.new(cs.outputs[0], gt.inputs[0])
            return gt.outputs[0]

        gx = _grid_axis(sep.outputs["X"], -180, 120)
        gy = _grid_axis(sep.outputs["Y"], -180, -120)
        comb = nt.nodes.new("ShaderNodeMath")
        comb.operation = "MAXIMUM"
        comb.location = (220, 40)
        nt.links.new(gx, comb.inputs[0])
        nt.links.new(gy, comb.inputs[1])

        mix_c = nt.nodes.new("ShaderNodeMix")
        mix_c.data_type = "RGBA"
        mix_c.location = (340, 120)
        mix_c.inputs[6].default_value = (0.004, 0.005, 0.007, 1.0)
        mix_c.inputs[7].default_value = (0.025, 0.029, 0.040, 1.0)
        nt.links.new(comb.outputs[0], mix_c.inputs[0])
        nt.links.new(mix_c.outputs[2], bsdf.inputs["Base Color"])
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        mat["openro_studio_pbr"] = True
        mat["cel_is_glow"] = True

    bm = bmesh.new()
    v0 = bm.verts.new((-half_extent, -half_extent, z_level))
    v1 = bm.verts.new((half_extent, -half_extent, z_level))
    v2 = bm.verts.new((half_extent, half_extent, z_level))
    v3 = bm.verts.new((-half_extent, half_extent, z_level))
    bm.faces.new((v0, v1, v2, v3))
    return finalize_bmesh(bm, "RenderOnly_StudioGrid", mat, smooth=False)


def _remove_temp_object(obj: bpy.types.Object | None) -> None:
    if obj is None:
        return
    me = obj.data if obj.type == "MESH" else None
    bpy.data.objects.remove(obj, do_unlink=True)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me)


def render_turnaround_1536x512(
    obs: list[bpy.types.Object],
    out_path: Path,
    *,
    cell_size: int = 512,
    panel_height: int = 512,
    studio_pbr: bool = False,
    studio_grid_floor: bool = False,
) -> Path:
    """Render a 1536x512 FRONT | SIDE | BACK turnaround PNG."""
    sc = bpy.context.scene
    bpy.context.view_layer.update()

    mesh_obs = [o for o in obs if o.type == "MESH"]
    bbox_obs = [o for o in mesh_obs if not o.name.startswith("RenderOnly_")] or mesh_obs
    pts = [o.matrix_world @ Vector(c) for o in bbox_obs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (lo + hi) * 0.5
    span_x, span_y, span_z = hi.x - lo.x, hi.y - lo.y, hi.z - lo.z
    aspect = float(cell_size) / float(panel_height)
    ortho_scale = max(span_z, span_x / aspect, span_y / aspect, 0.8) * 1.24
    radius = max((hi - lo).length * 0.5, 0.5)

    floor_obj = _spawn_studio_grid_floor(z_level=lo.z, half_extent=radius * 8.0) if studio_grid_floor else None
    if not studio_pbr:
        apply_cel_shading(mesh_obs)
        lights = setup_studio_lights(center, radius)
    else:
        lights = setup_roblox_studio_lights(center, radius)

    cam_data = bpy.data.cameras.new("OpenRo_OrthoCam")
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "VERTICAL"
    cam_data.ortho_scale = ortho_scale
    cam_data.clip_start = 0.05
    cam_data.clip_end = radius * 30.0
    cam = bpy.data.objects.new("OpenRo_OrthoCam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam

    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = cell_size
    sc.render.resolution_y = panel_height
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = not studio_grid_floor
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    try:
        sc.eevee.taa_render_samples = 40 if studio_pbr else 24
    except Exception:
        pass

    view_dirs = [
        ("front", Vector((0.0, -1.0, 0.06)).normalized()),
        ("side", Vector((1.0, 0.0, 0.06)).normalized()),
        ("back", Vector((0.0, 1.0, 0.06)).normalized()),
    ]
    panels: list[np.ndarray] = []
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_path.parent / ".tmp_views"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    bg_rgb = np.array([0.020, 0.024, 0.034] if studio_pbr else [0.075, 0.09, 0.14], dtype=np.float32)[None, None, :]
    for tag, dvec in view_dirs:
        cam.location = center + dvec * (radius * 4.5)
        cam.rotation_euler = (-dvec).to_track_quat("-Z", "Y").to_euler()
        tmp_png = tmp_dir / f"{out_path.stem}_{tag}.png"
        sc.render.filepath = str(tmp_png)
        bpy.ops.render.render(write_still=True)

        im = bpy.data.images.load(str(tmp_png), check_existing=False)
        arr = np.empty(cell_size * panel_height * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        rgba = arr.reshape(panel_height, cell_size, 4)
        alpha = rgba[:, :, 3:4]
        rgb = rgba[:, :, :3] * alpha + bg_rgb * (1.0 - alpha)
        comp = np.concatenate([rgb, np.ones_like(alpha)], axis=2)
        panels.append(comp)
        tmp_png.unlink(missing_ok=True)

    try:
        tmp_dir.rmdir()
    except OSError:
        pass

    sheet = np.concatenate(panels, axis=1)
    im_out = bpy.data.images.new("OpenRo_Turnaround", cell_size * 3, panel_height, alpha=True)
    im_out.pixels.foreach_set(sheet.ravel())
    im_out.filepath_raw = str(out_path)
    im_out.file_format = "PNG"
    im_out.save()
    bpy.data.images.remove(im_out)

    _remove_temp_object(floor_obj)
    bpy.data.objects.remove(cam)
    bpy.data.cameras.remove(cam_data)
    for lobj in lights:
        ldata = lobj.data
        bpy.data.objects.remove(lobj)
        bpy.data.lights.remove(ldata)

    return out_path


def render_studio_front_back(
    obs: list[bpy.types.Object],
    out_path: Path,
    *,
    cell_width: int = 768,
    panel_height: int = 1024,
) -> Path:
    """Render a 1536x1024 BACK | FRONT Blender Studio grid turnaround matching 2K developer sheets."""
    sc = bpy.context.scene
    bpy.context.view_layer.update()

    mesh_obs = [o for o in obs if o.type == "MESH"]
    bbox_obs = [o for o in mesh_obs if not o.name.startswith("RenderOnly_")] or mesh_obs
    pts = [o.matrix_world @ Vector(c) for o in bbox_obs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (lo + hi) * 0.5
    radius = max((hi - lo).length * 0.5, 0.5)

    floor_obj = _spawn_studio_grid_floor(z_level=lo.z, half_extent=radius * 10.0)
    lights = setup_roblox_studio_lights(center, radius)

    cam_data = bpy.data.cameras.new("OpenRo_StudioCam")
    cam_data.type = "PERSP"
    cam_data.lens = 58.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = radius * 30.0
    cam = bpy.data.objects.new("OpenRo_StudioCam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam

    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = cell_width
    sc.render.resolution_y = panel_height
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    try:
        sc.eevee.taa_render_samples = 48
    except Exception:
        pass

    view_dirs = [
        ("back", Vector((0.0, 1.0, 0.14)).normalized()),
        ("front", Vector((0.0, -1.0, 0.14)).normalized()),
    ]
    panels: list[np.ndarray] = []
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_path.parent / ".tmp_fb"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    look_target = Vector((center.x, center.y, lo.z + (hi.z - lo.z) * 0.52))
    dist = radius * 2.75
    for tag, dvec in view_dirs:
        cam.location = look_target + dvec * dist
        cam.rotation_euler = (look_target - cam.location).to_track_quat("-Z", "Y").to_euler()
        tmp_png = tmp_dir / f"{out_path.stem}_{tag}.png"
        sc.render.filepath = str(tmp_png)
        bpy.ops.render.render(write_still=True)

        im = bpy.data.images.load(str(tmp_png), check_existing=False)
        arr = np.empty(cell_width * panel_height * 4, dtype=np.float32)
        im.pixels.foreach_get(arr)
        bpy.data.images.remove(im)
        panels.append(arr.reshape(panel_height, cell_width, 4))
        tmp_png.unlink(missing_ok=True)

    try:
        tmp_dir.rmdir()
    except OSError:
        pass

    sheet = np.concatenate(panels, axis=1)
    im_out = bpy.data.images.new("OpenRo_StudioFB", cell_width * 2, panel_height, alpha=True)
    im_out.pixels.foreach_set(sheet.ravel())
    im_out.filepath_raw = str(out_path)
    im_out.file_format = "PNG"
    im_out.save()
    bpy.data.images.remove(im_out)

    _remove_temp_object(floor_obj)
    bpy.data.objects.remove(cam)
    bpy.data.cameras.remove(cam_data)
    for lobj in lights:
        ldata = lobj.data
        bpy.data.objects.remove(lobj)
        bpy.data.lights.remove(ldata)
    return out_path


def render_perspective_shot(
    obs: list[bpy.types.Object],
    out_path: Path,
    *,
    width: int = 1280,
    height: int = 720,
    cam_dir: tuple[float, float, float] = (0.58, -1.0, 0.42),
    distance_mult: float = 2.65,
    bloom: bool = True,
    transparent: bool = False,
    twilight_horizon: bool = False,
    bg_color: tuple[float, float, float, float] = (0.04, 0.05, 0.10, 1.0),
    studio_pbr: bool = False,
    studio_grid_floor: bool = False,
) -> Path:
    """Render a dramatic 3/4 perspective PNG with optional EEVEE Fog Glow bloom."""
    sc = bpy.context.scene
    bpy.context.view_layer.update()

    mesh_obs = [o for o in obs if o.type == "MESH"]
    bbox_obs = [o for o in mesh_obs if not o.name.startswith("RenderOnly_")] or mesh_obs
    pts = [o.matrix_world @ Vector(c) for o in bbox_obs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (lo + hi) * 0.5
    radius = max((hi - lo).length * 0.5, 0.8)

    floor_obj = _spawn_studio_grid_floor(z_level=lo.z, half_extent=radius * 10.0) if (studio_grid_floor and not transparent) else None
    if not studio_pbr:
        apply_cel_shading(mesh_obs)
        lights = setup_studio_lights(center, radius, bg_color=bg_color, bg_strength=0.45, twilight_horizon=twilight_horizon)
    else:
        lights = setup_roblox_studio_lights(center, radius)

    if bloom:
        setup_eevee_bloom(sc, threshold=0.80, strength=0.62, size=0.68)

    cam_data = bpy.data.cameras.new("OpenRo_PerspCam")
    cam_data.lens = 48.0 if studio_pbr else 40.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = radius * 30.0
    cam = bpy.data.objects.new("OpenRo_PerspCam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam

    d = Vector(cam_dir).normalized()
    cam.location = center + d * (radius * distance_mult)
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()

    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = width
    sc.render.resolution_y = height
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = transparent
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    try:
        sc.eevee.taa_render_samples = 48 if studio_pbr else 32
    except Exception:
        pass

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sc.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)

    _remove_temp_object(floor_obj)
    bpy.data.objects.remove(cam)
    bpy.data.cameras.remove(cam_data)
    for lobj in lights:
        ldata = lobj.data
        bpy.data.objects.remove(lobj)
        bpy.data.lights.remove(ldata)
    return out_path
