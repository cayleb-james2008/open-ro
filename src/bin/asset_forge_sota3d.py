"""OpenRO v1.43.0 — declared SOTA neural Image-to-3D adapter (Blender side).

This adapter only ACCEPTS isolated, alpha-matted single/multi-view crops and
reports the honest capability gap. It never writes a GLB, never calls a
generation tool and never uploads owner art. Rust owns provider declaration and
probing; this stub proves the crop contract and emits one structured JSON line.
"""

import json
import os
import sys

import numpy as np

import bpy

UNLOCK = {
    "hunyuan3d2-rocm": "install ROCm PyTorch + tencent/Hunyuan3D-2 with owner authorization, set OPENRO_SOTA_TORCH_PYTHON and OPENRO_SOTA_MODEL, export OPENRO_SOTA_OWNER_AUTHORIZED=1, then rerun forge/mesh",
    "trellis-rocm": "install ROCm PyTorch + microsoft/TRELLIS with owner authorization, set OPENRO_SOTA_TORCH_PYTHON and OPENRO_SOTA_MODEL, export OPENRO_SOTA_OWNER_AUTHORIZED=1, then rerun forge/mesh",
    "instantmesh-rocm": "install ROCm PyTorch + InstantMesh weights with owner authorization, set OPENRO_SOTA_TORCH_PYTHON and OPENRO_SOTA_MODEL, export OPENRO_SOTA_OWNER_AUTHORIZED=1, then rerun forge/mesh",
    "tripo-api": "obtain owner authorization for Tripo API, export OPENRO_SOTA_OWNER_AUTHORIZED=1 and OPENRO_TRIPO_API_KEY, then rerun forge/mesh",
    "meshy-api": "obtain owner authorization for Meshy API, export OPENRO_SOTA_OWNER_AUTHORIZED=1 and OPENRO_MESHY_API_KEY, then rerun forge/mesh",
    "hunyuan-space": "obtain owner authorization for Hunyuan Space/CDP, export OPENRO_SOTA_OWNER_AUTHORIZED=1 and OPENRO_SOTA_CDP_URL, then rerun forge/mesh",
}


def argv():
    args = sys.argv
    return args[args.index("--") + 1:] if "--" in args else []


def take_flag(args, flag):
    if flag not in args:
        return None
    pos = args.index(flag)
    if pos + 1 >= len(args):
        raise RuntimeError("missing value for %s" % flag)
    value = args[pos + 1]
    del args[pos:pos + 2]
    return value


def validate_crop(path):
    image = bpy.data.images.load(os.path.abspath(path), check_existing=False)
    w, h = image.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(buf)
    rgba = buf.reshape(h, w, 4)
    alpha = rgba[..., 3]
    border = np.concatenate([alpha[0, :], alpha[-1, :], alpha[:, 0], alpha[:, -1]])
    if float(np.max(border)) > 0.02:
        raise RuntimeError("crop has opaque border pixels: %s" % os.path.basename(path))
    if float(np.count_nonzero(alpha >= 0.5)) < 32:
        raise RuntimeError("crop has no alpha-matted subject: %s" % os.path.basename(path))
    return {"file": os.path.basename(path), "width": w, "height": h,
            "foreground_pixels": int(np.count_nonzero(alpha >= 0.5))}


def main():
    try:
        args = argv()
        views_dir = take_flag(args, "--views-dir")
        provider = take_flag(args, "--provider") or "hunyuan3d2-rocm"
        if not views_dir or not os.path.isdir(views_dir):
            raise RuntimeError("SOTA adapter needs an isolated crop directory")
        if provider not in UNLOCK:
            raise RuntimeError("unknown SOTA provider '%s'" % provider)
        crops = sorted(f for f in os.listdir(views_dir) if f.lower().endswith(".png"))
        if not crops:
            raise RuntimeError("no isolated PNG crops in %s" % views_dir)
        accepted = [validate_crop(os.path.join(views_dir, name)) for name in crops]
        result = {
            "schema": "openro-sota3d/v1",
            "status": "CapabilityRequired",
            "provider": provider,
            "mesh_written": False,
            "crops_accepted": accepted,
            "missing": [
                "ROCm PyTorch with working rocm backend (system torch is CUDA-only, cuda=False)",
                "a named SOTA HF model or authorised API/CDP service for " + provider,
                "owner authorization for external model use and downloads",
            ],
            "unlock": UNLOCK[provider],
        }
    except Exception as exc:
        result = {"schema": "openro-sota3d/v1", "status": "CapabilityRequired",
                  "mesh_written": False, "error": str(exc)}
    print("SOTA_JSON:" + json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
