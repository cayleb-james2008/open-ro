"""OpenRO v1.45.0 - local-only Hunyuan3D-2mv MULTI-VIEW shape generation.

Runs in the verified venv python (never Blender). Three alpha-matted RGBA
panels (front/left/back) are passed as a dict to the vendored Hunyuan3D-2mv
shape pipeline. No network client is imported; HF_HUB_OFFLINE=1 is set by the
caller so a missing weight fails closed instead of downloading owner art.

Emits one structured SHAPE_JSON line with measured duration and VRAM peak.
"""

import json
import os
import sys
import time

os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")

SCHEMA = "openro-mv-shape/v1"
MODEL = "tencent/Hunyuan3D-2mv"
SUBFOLDERS = {"standard": "hunyuan3d-dit-v2-mv",
              "turbo": "hunyuan3d-dit-v2-mv-turbo"}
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
    print("SHAPE_JSON:" + json.dumps(result, sort_keys=True))


def main():
    result = {"status": "error", "error": None, "model": MODEL}
    try:
        import torch
        from PIL import Image
        args = argv()
        views_dir = take_flag(args, "--views")
        out = take_flag(args, "--out")
        root = take_flag(args, "--root") or os.path.expanduser("~/Work/scratch/hunyuan3d-strixhalo")
        variant = take_flag(args, "--variant") or "turbo"
        steps = int(take_flag(args, "--steps") or (5 if variant == "turbo" else 50))
        octree = int(take_flag(args, "--octree") or "380")
        seed = int(take_flag(args, "--seed") or "12345")
        if variant not in SUBFOLDERS:
            raise RuntimeError("unknown multiview variant: %s" % variant)
        if not views_dir or not os.path.isdir(views_dir):
            raise RuntimeError("multiview shape needs --views directory")
        if not out:
            raise RuntimeError("multiview shape needs --out GLB path")
        images = {}
        sizes = []
        for view in VIEWS:
            path = os.path.join(views_dir, view + ".png")
            if not os.path.isfile(path):
                raise RuntimeError("missing %s panel: %s" % (view, path))
            with Image.open(path) as image:
                if image.format != "PNG":
                    raise RuntimeError("panel %s is not a lossless PNG" % view)
                rgba = image.convert("RGBA")
                sizes.append(rgba.size)
                images[view] = rgba
        if len(set(sizes)) != 1:
            raise RuntimeError("multiview panels have unequal dimensions: %s" % (sizes,))
        sys.path.insert(0, root)
        sys.path.insert(0, os.path.join(root, "hy3dgen", "texgen", "custom_rasterizer"))
        sys.path.insert(0, os.path.join(root, "hy3dgen", "texgen"))
        from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline

        subfolder = SUBFOLDERS[variant]
        t_load = time.perf_counter()
        pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
            MODEL, subfolder=subfolder, variant="fp16")
        if variant == "turbo":
            pipe.enable_flashvdm()
        load_ms = int((time.perf_counter() - t_load) * 1000)
        torch.cuda.reset_peak_memory_stats()
        gen = torch.Generator(device="cuda").manual_seed(seed)
        t_shape = time.perf_counter()
        mesh = pipe(image=images, num_inference_steps=steps, octree_resolution=octree,
                    num_chunks=20000, generator=gen, output_type="trimesh")[0]
        torch.cuda.synchronize()
        shape_ms = int((time.perf_counter() - t_shape) * 1000)
        if mesh is None or len(mesh.faces) == 0:
            raise RuntimeError("Hunyuan3D-2mv produced an empty mesh")
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        mesh.export(out)
        vram_mb = int(torch.cuda.max_memory_allocated() // 1048576)
        result.update({"status": "ok", "variant": variant, "subfolder": subfolder,
                       "panels": list(VIEWS), "panel_size": list(sizes[0]),
                       "steps": steps, "octree": octree, "seed": seed,
                       "load_ms": load_ms, "shape_ms": shape_ms, "vram_mb": vram_mb,
                       "triangles": int(len(mesh.faces)), "output": out,
                       "device": str(torch.cuda.get_device_properties(0).name)})
    except Exception as exc:
        result["error"] = str(exc)
    emit(result)
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
