"""OpenRO v1.46.0 - local-only Hunyuan3D-2mv MULTI-VIEW shape generation.

Full-quality hero default: the standard "hunyuan3d-dit-v2-mv" subfolder with
classifier-free + dual guidance, 50 steps and a 416 octree. Turbo is an explicit
opt-in diagnostic (--variant turbo / --quality turbo) and is never the hero
default. Three alpha-matted RGBA panels are passed as a dict in the exact order
the vendored MVImageProcessorV2 expects (front=0, left=1, back=2). Border trims
guarantee zero sheet-grey / panel-line pixels enter generation.

Runs in the verified venv python (never Blender). No network client is
imported; HF_HUB_OFFLINE=1 is set by the caller so missing weights fail closed.

Emits one structured SHAPE_JSON line with measured duration and VRAM peak.
"""

import json
import os
import sys
import time

from PIL import Image

os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")

SCHEMA = "openro-mv-shape/v1"
MODEL = "tencent/Hunyuan3D-2mv"
SUBFOLDERS = {"standard": "hunyuan3d-dit-v2-mv",
              "turbo": "hunyuan3d-dit-v2-mv-turbo"}
DEFAULT_VARIANT = "standard"
DEFAULT_STEPS = {"standard": 50, "turbo": 5}
DEFAULT_OCTREE = {"standard": 416, "turbo": 380}
GUIDANCE_SCALE = {"standard": 7.5, "turbo": 1.0}
DUAL_GUIDANCE_SCALE = {"standard": 10.5, "turbo": 1.0}
DUAL_GUIDANCE = {"standard": True, "turbo": False}
BORDER_TRIM_PX = 4
MIN_ALPHA = 128

# Vendored hy3dgen/shapegen/preprocessors.py: MVImageProcessorV2.view2idx.
# "left" is the clockwise-90 view of the front, i.e. the turnaround sheet's
# SIDE cell (canonical +X side axis); "right" is index 3 and is not used by 2mv.
MODEL_VIEW_INDEX = {"front": 0, "left": 1, "back": 2, "right": 3}
VIEWS = ("front", "left", "back")
SIDE_KEY = "left"
SIDE_AXIS = "+X"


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


def view_key_mapping():
    """Exact key order/index handed to the vendored multi-view conditioner."""
    return {key: MODEL_VIEW_INDEX[key] for key in VIEWS}


def scrub_border(image, trim=BORDER_TRIM_PX):
    """Binary alpha matte with a hard border trim and zero RGB under alpha.

    The approved sheet has a 1px neutral panel divider and a grey field. A
    tight trim plus zeroed transparent RGB stops both from conditioning
    generation. Sheet borders are a diagnostic-only parity artefact, never a
    reason to weaken an official gate.
    """
    rgba = image.convert("RGBA")
    width, height = rgba.size
    if trim < 0 or trim * 2 >= min(width, height):
        raise RuntimeError("border trim is degenerate for %sx%s" % (width, height))
    raw = bytearray(rgba.tobytes())
    removed = 0
    for y in range(height):
        row = y * width * 4
        for x in range(width):
            idx = row + x * 4
            in_border = (x < trim or x >= width - trim
                         or y < trim or y >= height - trim)
            if raw[idx + 3] < MIN_ALPHA or in_border:
                if raw[idx + 3] >= MIN_ALPHA:
                    removed += 1
                raw[idx] = raw[idx + 1] = raw[idx + 2] = raw[idx + 3] = 0
            else:
                raw[idx + 3] = 255
    return Image.frombytes("RGBA", (width, height), bytes(raw)), removed


def main():
    result = {"status": "error", "error": None, "model": MODEL}
    try:
        import torch
        args = argv()
        views_dir = take_flag(args, "--views")
        out = take_flag(args, "--out")
        root = take_flag(args, "--root") or os.path.expanduser("~/Work/scratch/hunyuan3d-strixhalo")
        variant = take_flag(args, "--variant") or take_flag(args, "--quality") or DEFAULT_VARIANT
        steps = int(take_flag(args, "--steps") or DEFAULT_STEPS[variant])
        octree = int(take_flag(args, "--octree") or DEFAULT_OCTREE[variant])
        guidance = float(take_flag(args, "--guidance-scale") or GUIDANCE_SCALE[variant])
        seed = int(take_flag(args, "--seed") or "12345")
        if variant not in SUBFOLDERS:
            raise RuntimeError("unknown multiview variant: %s" % variant)
        if steps < 1 or octree < 256:
            raise RuntimeError("degenerate shape config: steps=%d octree=%d" % (steps, octree))
        if not views_dir or not os.path.isdir(views_dir):
            raise RuntimeError("multiview shape needs --views directory")
        if not out:
            raise RuntimeError("multiview shape needs --out GLB path")
        images = []
        sizes = []
        border_pixels_removed = 0
        for view in VIEWS:
            path = os.path.join(views_dir, view + ".png")
            if not os.path.isfile(path):
                raise RuntimeError("missing %s panel: %s" % (view, path))
            with Image.open(path) as image:
                if image.format != "PNG":
                    raise RuntimeError("panel %s is not a lossless PNG" % view)
                rgba = image.convert("RGBA")
                sizes.append(rgba.size)
                clean, removed = scrub_border(rgba)
                border_pixels_removed += removed
                images.append(clean)
        if len(set(sizes)) != 1:
            raise RuntimeError("multiview panels have unequal dimensions: %s" % (sizes,))
        # Dict order is irrelevant to the conditioner (it sorts by index), but
        # keeping the canonical order makes the provenance auditable.
        conditioning = {view: image for view, image in zip(VIEWS, images)}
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
        mesh = pipe(image=conditioning, num_inference_steps=steps,
                    guidance_scale=guidance,
                    dual_guidance=DUAL_GUIDANCE[variant],
                    dual_guidance_scale=DUAL_GUIDANCE_SCALE[variant],
                    octree_resolution=octree, num_chunks=20000,
                    generator=gen, output_type="trimesh")[0]
        torch.cuda.synchronize()
        shape_ms = int((time.perf_counter() - t_shape) * 1000)
        if mesh is None or len(mesh.faces) == 0:
            raise RuntimeError("Hunyuan3D-2mv produced an empty mesh")
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        mesh.export(out)
        vram_mb = int(torch.cuda.max_memory_allocated() // 1048576)
        result.update({"status": "ok", "variant": variant, "quality": variant,
                       "subfolder": subfolder, "panels": list(VIEWS),
                       "view_key_mapping": view_key_mapping(),
                       "side_key": SIDE_KEY, "side_axis": SIDE_AXIS,
                       "border_trim_px": BORDER_TRIM_PX,
                       "border_pixels_removed": border_pixels_removed,
                       "panel_size": list(sizes[0]), "steps": steps, "octree": octree,
                       "guidance_scale": guidance,
                       "dual_guidance": DUAL_GUIDANCE[variant],
                       "dual_guidance_scale": DUAL_GUIDANCE_SCALE[variant],
                       "seed": seed, "load_ms": load_ms, "shape_ms": shape_ms,
                       "vram_mb": vram_mb, "triangles": int(len(mesh.faces)),
                       "output": out,
                       "device": str(torch.cuda.get_device_properties(0).name)})
    except Exception as exc:
        result["error"] = str(exc)
    emit(result)
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
