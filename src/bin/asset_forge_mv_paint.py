"""OpenRO v1.45.0 - local-only Hunyuan3D-2 texture paint on a PREDECIMATED mesh.

Runs in the verified venv python. The three matted reference panels are passed
as a list (the paint pipeline accepts a list) so front/side/back all inform the
albedo. The flaky dehighlight recorrect_rgb step is bypassed by default: the
approved sheets are already flat, evenly lit renders, and recorrect_rgb's
eroded-alpha gain produced the v1.44.0 dark speckle and sRGB/linear mismatch.

Emits one structured PAINT_JSON line with measured duration and VRAM peak.
"""

import json
import os
import sys
import time

os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")

SCHEMA = "openro-mv-paint/v1"
MODEL = "tencent/Hunyuan3D-2"
VIEWS = ("front", "left", "back")


def argv():
    args = list(sys.argv)
    return args[args.index("--") + 1:] if "--" in args else args[1:]


def take_flag(args, flag):
    if flag not in args:
        return None
    pos = args.index(flag)
    if pos + 1 >= len(args):
        raise RuntimeError("missing value for %s" % flag)
    value = args[pos + 1]
    del args[pos:pos + 2]
    return value


def emit(result):
    result.setdefault("schema", SCHEMA)
    result.setdefault("status", "error")
    print("PAINT_JSON:" + json.dumps(result, sort_keys=True))


class IdentityDelight:
    """Keep the approved flat albedo; no eroded-alpha gain, no NaN speckle."""

    def __call__(self, image):
        return image.convert("RGBA")

    def __repr__(self):
        return "OpenROIdentityDelight"


def main():
    result = {"status": "error", "error": None, "model": MODEL}
    try:
        import torch
        from PIL import Image
        import trimesh
        args = argv()
        src = take_flag(args, "--in")
        out = take_flag(args, "--out")
        views_dir = take_flag(args, "--views")
        root = take_flag(args, "--root") or os.path.expanduser("~/Work/scratch/hunyuan3d-strixhalo")
        subfolder = take_flag(args, "--subfolder") or "hunyuan3d-paint-v2-0-turbo"
        allow_delight = "--delight" in args
        if not src or not os.path.isfile(src):
            raise RuntimeError("paint needs an existing --in GLB")
        if not out or not views_dir or not os.path.isdir(views_dir):
            raise RuntimeError("paint needs --out and --views")
        images = []
        for view in VIEWS:
            path = os.path.join(views_dir, view + ".png")
            if not os.path.isfile(path):
                raise RuntimeError("missing %s panel: %s" % (view, path))
            with Image.open(path) as image:
                if image.format != "PNG":
                    raise RuntimeError("paint panel %s is not a lossless PNG" % view)
                images.append(image.convert("RGBA"))
        sys.path.insert(0, root)
        sys.path.insert(0, os.path.join(root, "hy3dgen", "texgen", "custom_rasterizer"))
        sys.path.insert(0, os.path.join(root, "hy3dgen", "texgen"))
        import custom_rasterizer  # noqa: F401  (HIP rasterizer must be importable)
        from hy3dgen.texgen import Hunyuan3DPaintPipeline

        t_load = time.perf_counter()
        paint = Hunyuan3DPaintPipeline.from_pretrained(MODEL, subfolder=subfolder)
        if not allow_delight and "delight_model" in paint.models:
            paint.models["delight_model"] = IdentityDelight()
        load_ms = int((time.perf_counter() - t_load) * 1000)
        mesh = trimesh.load(src, force=None)
        if isinstance(mesh, trimesh.Scene):
            mesh = mesh.dump(concatenate=True)
        tris_before = int(len(mesh.faces))
        torch.cuda.reset_peak_memory_stats()
        t_paint = time.perf_counter()
        mesh = paint(mesh, image=images)
        torch.cuda.synchronize()
        paint_ms = int((time.perf_counter() - t_paint) * 1000)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        mesh.export(out)
        vram_mb = int(torch.cuda.max_memory_allocated() // 1048576)
        result.update({"status": "ok", "variant": "paint", "subfolder": subfolder,
                       "delight": "enabled" if allow_delight else "bypassed_flat_albedo",
                       "reference_views": list(VIEWS), "load_ms": load_ms,
                       "paint_ms": paint_ms, "vram_mb": vram_mb,
                       "triangles": int(len(mesh.faces)), "triangles_before": tris_before,
                       "output": out,
                       "device": str(torch.cuda.get_device_properties(0).name)})
    except Exception as exc:
        result["error"] = str(exc)
    emit(result)
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
