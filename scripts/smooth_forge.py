#!/usr/bin/env python3
"""Open-Ro smooth model forge: a reference sheet in, a clean textured Roblox mesh out.

The free route for smooth (not voxel, not pixel) 3D characters, bosses, pets and props
(decision MODEL-002). Hunyuan3D-2mv, run free on the owner's desktop through ComfyUI,
makes a raw shape from the sheet's views. The raw shape is a starting point only: it is
heavy, lumpy, has floaters and holes and no texture. This script cleans it, rebuilds it
at a Roblox triangle budget, paints it from the sheet and exports it for Studio.

Plain Python steps (Pillow and numpy):

  views     cut the sheet (front, side, back) and write the three square, centred, white
            background images Hunyuan3D-2mv takes (hy_front, hy_left, hy_back)
  generate  run Hunyuan3D-2mv on the desktop's ComfyUI (scripts/comfy_run.py with
            workflows/comfy/hunyuan3d2_mv_shape.api.json) -> raw.glb
  paint     project the sheet's views onto the cleaned mesh's UVs: per texel, the view
            that sees it most squarely wins, hidden texels are filled from the nearest
            painted surface, ink outlines are dropped, colours snap to the sheet's palette
  sheet     grading images: raw beside final, turntable sheet, sheet-vs-model views
  run       clean, paint, finish, check, render, sheet in one go -> run.json

Blender steps (`blender -b --factory-startup -P scripts/smooth_forge.py -- clean ...`, or
the `bpy` module from PyPI with plain python):

  clean     raw.glb -> turned to face -Y (found from the sheet), floaters removed, holes
            closed, rebuilt as one watertight surface, smoothed, decimated to --tris,
            scaled to --studs, feet on the ground, UV-unwrapped -> NAME.blend + surface.npz
  finish    put the painted texture on, export NAME.fbx / NAME.glb / NAME.obj
  render    turntable, straight-on views and the raw mesh from the same angles

Check the result with scripts/smooth_check.py. Log the run with scripts/art_runlog.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
METERS_PER_STUD = 0.28


def _vf():
    sys.path.insert(0, str(HERE))
    import voxel_forge  # noqa: E402  (reuse the sheet cutter and the grading sheet)

    return voxel_forge


# --------------------------------------------------------------------------- plain python

def _square(im, size: int, border: float = 0.12):
    """RGBA view -> square RGB on white, centred, the drawing filling (1 - 2*border) of it."""
    from PIL import Image

    im = im.crop(im.getbbox())
    s = size * (1 - 2 * border) / max(im.size)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    out.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    return out.convert("RGB")


def cmd_views(a) -> int:
    from PIL import Image

    out = Path(a.out)
    rc = _vf().main(["cut", a.sheet, "--out", str(out), "--views", a.views, "--side-faces", a.side_faces])
    if rc:
        return rc
    # cut gives side facing image-left (the model's left side) and back mirrored onto the front;
    # Hunyuan wants the real views: front, left side, and the back as a camera behind sees it
    for name, src, flip in (("front", "front", False), ("left", "side", False), ("back", "back", True)):
        p = out / f"{src}.png"
        if not p.exists():
            continue
        im = Image.open(p).convert("RGBA")
        if flip:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        _square(im, a.size).save(out / f"hy_{name}.png")
    print(json.dumps({"pass": True, "out": str(out), "hunyuan_inputs": sorted(p.name for p in out.glob("hy_*.png"))}))
    return 0


def cmd_generate(a) -> int:
    sys.path.insert(0, str(HERE))
    import comfy_run

    v = Path(a.views)
    wf = json.loads(Path(a.workflow).read_text())
    sets = {"FRONT_IMAGE": str(v / "hy_front.png"), "LEFT_IMAGE": str(v / "hy_left.png"),
            "BACK_IMAGE": str(v / "hy_back.png"), "CKPT": a.ckpt, "SEED": str(a.seed),
            "STEPS": str(a.steps), "OCTREE": str(a.octree)}
    tmp = Path(a.out).with_suffix("")
    meta = comfy_run.run(a.server.rstrip("/"), wf, sets, tmp, a.timeout)
    glbs = sorted(tmp.glob("*.glb"))
    if not glbs:
        print(json.dumps({"pass": False, "problems": ["ComfyUI finished but returned no .glb"], "comfy": meta}))
        return 3
    Path(a.out).write_bytes(glbs[-1].read_bytes())
    rep = {"pass": True, "raw": a.out, "seconds": meta["seconds"], "seed": a.seed, "steps": a.steps,
           "octree": a.octree, "ckpt": a.ckpt, "bytes": Path(a.out).stat().st_size}
    Path(a.out).with_suffix(".json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))
    return 0


# --------------------------------------------------------------------------- cli

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("views", help="cut the sheet and write the Hunyuan inputs")
    p.add_argument("sheet")
    p.add_argument("--out", required=True)
    p.add_argument("--views", default="front,side,back")
    p.add_argument("--side-faces", default="left", choices=("left", "right"))
    p.add_argument("--size", type=int, default=512)
    p.set_defaults(fn=cmd_views)
    p = sub.add_parser("generate", help="Hunyuan3D-2mv on the local ComfyUI -> raw.glb")
    p.add_argument("views")
    p.add_argument("--out", required=True)
    p.add_argument("--workflow", default=str(HERE.parent / "workflows/comfy/hunyuan3d2_mv_shape.api.json"))
    p.add_argument("--ckpt", default="hunyuan3d-dit-v2-mv.safetensors")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--steps", type=int, default=30)
    p.add_argument("--octree", type=int, default=256)
    p.add_argument("--server", default="http://127.0.0.1:8188")
    p.add_argument("--timeout", type=float, default=3600)
    p.set_defaults(fn=cmd_generate)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
