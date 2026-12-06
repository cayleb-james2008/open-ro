"""Render the canonical Roblox R6 3D base mannequin reference sheet (`1536x1024`).

Used as the visual proportions anchor attached to 2D concept generation prompts so
modular clothes/armor/footwear match exact blocky Roblox R6 geometry (2x2x1 torso,
1x2x1 rectangular arms & legs, 1.2x1.2x1.2 cylindrical head) instead of slim
human apparel.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
CRATE_ROOT = (
    SCRIPT_DIR.parent
    if (SCRIPT_DIR.parent / "assets" / "r6_reference").is_dir()
    else SCRIPT_DIR.parents[1]
)
DEFAULT_OUT = CRATE_ROOT / "assets" / "r6_reference" / "r6_base_mannequin_ref.png"

sys.path.insert(0, str(SCRIPT_DIR))


def render_r6_reference_sheet(out_path: Path = DEFAULT_OUT) -> Path:
    import openro_blender_core as B
    import openro_r6_character as R6

    out_path = out_path.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    B.reset_scene()
    s = R6.STUD_M
    z_feet = 0.0
    hip_z = z_feet + 2.0 * s
    sh_z = z_feet + 3.5 * s
    torso_z = z_feet + 3.0 * s
    head_z = z_feet + 4.46 * s
    arm_x = 1.50 * s

    mat_torso = B.make_roblox_pbr_material("R6Ref_Torso", "#c9ced8", finish="matte", roughness=0.72)
    mat_arm = B.make_roblox_pbr_material("R6Ref_Arm", "#d6dbe3", finish="matte", roughness=0.72)
    mat_leg = B.make_roblox_pbr_material("R6Ref_Leg", "#bcc3cf", finish="matte", roughness=0.72)
    mat_head = B.make_roblox_pbr_material("R6Ref_Head", "#e1e5ec", finish="matte", roughness=0.68)

    r6_obs = [
        R6._spawn_r6_mesh_part("R6Ref_LeftLeg", "leftleg", (0.52 * s, 0.0, hip_z), (0.0, 0.0, -1.0 * s), s, mat_leg, (0.0, 0.0, 0.0), attach_to="LeftLeg"),
        R6._spawn_r6_mesh_part("R6Ref_RightLeg", "rightleg", (-0.52 * s, 0.0, hip_z), (0.0, 0.0, -1.0 * s), s, mat_leg, (0.0, 0.0, 0.0), attach_to="RightLeg"),
        R6._spawn_r6_mesh_part("R6Ref_Torso", "torso", (0.0, 0.0, torso_z), (0.0, 0.0, 0.0), s, mat_torso, (0.0, 0.0, 0.0), attach_to="Torso"),
        R6._spawn_r6_mesh_part("R6Ref_LeftArm", "leftarm", (arm_x, 0.0, sh_z), (0.0, 0.0, -0.5 * s), s, mat_arm, (0.0, 0.0, 0.0), attach_to="LeftArm"),
        R6._spawn_r6_mesh_part("R6Ref_RightArm", "rightarm", (-arm_x, 0.0, sh_z), (0.0, 0.0, -0.5 * s), s, mat_arm, (0.0, 0.0, 0.0), attach_to="RightArm"),
        R6._spawn_r6_mesh_part("R6Ref_Head", "head", (0.0, 0.0, head_z), (0.0, 0.0, 0.0), s, mat_head, (0.0, 0.0, 0.0), attach_to="Head"),
    ]
    B.apply_ink_outlines(r6_obs, thickness=0.0036)

    tmp_dir = out_path.parent / "_tmp_r6_ref"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    front_png = tmp_dir / "front.png"
    three_q_png = tmp_dir / "three_quarter.png"

    B.render_perspective_shot(
        r6_obs,
        front_png,
        width=768,
        height=1024,
        cam_dir=(0.0, -1.0, 0.04),
        distance_mult=2.25,
        bloom=False,
        transparent=True,
        studio_pbr=True,
    )
    B.render_perspective_shot(
        r6_obs,
        three_q_png,
        width=768,
        height=1024,
        cam_dir=(0.62, -1.0, 0.24),
        distance_mult=2.28,
        bloom=False,
        transparent=True,
        studio_pbr=True,
    )

    import bpy

    def _load_rgba(p: Path) -> np.ndarray:
        img = bpy.data.images.load(str(p), check_existing=False)
        w, h = img.size
        arr = np.asarray(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
        bpy.data.images.remove(img)
        return arr

    f_arr = _load_rgba(front_png)
    q_arr = _load_rgba(three_q_png)
    combined = np.concatenate([f_arr, q_arr], axis=1)
    bg = np.array([242.0 / 255.0, 244.0 / 255.0, 248.0 / 255.0], dtype=np.float32)
    alpha = combined[..., 3:4]
    rgb = combined[..., :3] * alpha + bg[None, None, :] * (1.0 - alpha)
    out_rgba = np.concatenate([rgb, np.ones_like(alpha)], axis=2)

    h_out, w_out = out_rgba.shape[:2]
    out_img = bpy.data.images.new("R6BaseRefSheet", width=w_out, height=h_out, alpha=False)
    out_img.pixels.foreach_set(out_rgba.ravel())
    out_img.filepath_raw = str(out_path)
    out_img.file_format = "PNG"
    out_img.save()
    bpy.data.images.remove(out_img)
    return out_path


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render canonical Roblox R6 base reference sheet")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    out = render_r6_reference_sheet(args.out)
    print(json.dumps({"ok": True, "r6_ref_png": str(out)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
