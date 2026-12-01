"""OpenRO v1.45.0 - local-only Hunyuan3D-2mv ROCm multi-view image-to-3D adapter.

The front hero view of an approved sheet is isolated by deterministic alpha
matting (neutral-background segmentation + largest-component filtering), then
fed to the locally cloned Strix-Halo ROCm Hunyuan3D-2 port. Generation, texture
paint, Blender 5.2.2 polish and the unmodified parity gate all run on this
machine. Owner reference art is NEVER uploaded: no network client is imported.

Run with the verified venv python (not Blender's python):
    python asset_forge_sota3d.py -- --probe
    python asset_forge_sota3d.py -- --sheet sheet.png --out-dir DIR --mode prop

One structured JSON line prefixed SOTA_JSON: is the only machine-readable
output. Every failure is explicit: no mesh is fabricated and no texture is
claimed unless a baked albedo image is actually present in the exported GLB.
"""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time

import numpy as np

try:  # Blender fallback only; the venv has Pillow.
    from PIL import Image
except ImportError:
    Image = None
try:  # Present when invoked inside Blender; never required for generation.
    import bpy
except ImportError:
    bpy = None

SCHEMA = "openro-sota3d/v145-mv"
PROVENANCE = "hunyuan3d_local_rocm"
PROVIDER = "hunyuan3d2-rocm"
DEFAULT_PYTHON = os.path.expanduser("~/Work/scratch/sota3d-venv/bin/python")
DEFAULT_ROOT = os.path.expanduser("~/Work/scratch/hunyuan3d-strixhalo")
DEFAULT_HF_HOME = os.path.expanduser("~/Work/scratch/hf-cache")
DEFAULT_MODEL = "tencent/Hunyuan3D-2mv"
PAINT_MODEL = "tencent/Hunyuan3D-2"
MV_SUBFOLDERS = {"standard": "hunyuan3d-dit-v2-mv", "turbo": "hunyuan3d-dit-v2-mv-turbo"}
DEFAULT_VARIANT = "turbo"
DEFAULT_BLENDER = "/usr/bin/blender"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MIN_SHEET_DIM = 128
MAX_SHEET_DIM = 4096
PANEL_SIZE = 512
PANEL_FILL = 0.85
MIN_FOREGROUND = 32
MIN_EDGE_STRENGTH = 0.06
MAX_UPSCALE_ROW_RATIO = 0.62
BG_TOLERANCE = 28
PROBE_TIMEOUT = 90
GENERATE_TIMEOUT = 3600
BLENDER_TIMEOUT = 300
# Bounded per-stage ceilings; a stage that hangs is named explicitly and the
# adapter exits non-zero instead of hiding behind one global timeout.
STAGE_TIMEOUTS = {"shape": 900, "predecimate": 300, "uv_paint": 1200, "blender_final": 300}
STAGE_ORDER = ("shape", "predecimate", "uv_paint", "blender_final")

# Shape + paint weights that must be present locally. Missing/incomplete files
# are reported verbatim; the pipeline is never asked to download owner art.
SHAPE_WEIGHTS = [
    ("hunyuan3d-dit-v2-mv-turbo/model.fp16.safetensors",),
]
OPTIONAL_SHAPE_WEIGHTS = [
    ("hunyuan3d-dit-v2-mv/model.fp16.safetensors",),
]
VAE_WEIGHTS = [
    ("hunyuan3d-vae-v2-0-turbo/model.fp16.safetensors",),
]
PAINT_WEIGHTS = [
    ("hunyuan3d-paint-v2-0-turbo/unet/diffusion_pytorch_model.safetensors",),
    ("hunyuan3d-paint-v2-0-turbo/image_encoder/model.safetensors",),
    ("hunyuan3d-paint-v2-0-turbo/vae/diffusion_pytorch_model.safetensors",
     "hunyuan3d-paint-v2-0-turbo/vae/diffusion_pytorch_model.bin"),
]

# Executed by the venv python. No imports from OpenRO and no network calls.
ROCM_PROBE_CODE = r"""
import json, os, sys
os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")
root, model = sys.argv[1], sys.argv[2]
load_model = "--load-model" in sys.argv[3:]
info = {"torch": None, "hip": None, "cuda": False, "device": None,
        "gcn_arch": None, "vram_mb": 0, "import_error": None,
        "model": model, "model_complete": False, "model_loaded": False,
        "model_load_error": None, "missing_model_files": [], "rasterizer": False}
try:
    import torch
    info["torch"] = torch.__version__
    try:
        info["hip"] = torch.version.hip
    except Exception:
        pass
    info["cuda"] = bool(torch.cuda.is_available())
    if info["cuda"]:
        props = torch.cuda.get_device_properties(0)
        info["device"] = props.name
        info["gcn_arch"] = getattr(props, "gcnArchName", None)
        info["vram_mb"] = int(props.total_memory // 1048576)
except Exception as exc:
    info["import_error"] = str(exc)
shape_weights = [("hunyuan3d-dit-v2-mv-turbo/model.fp16.safetensors",)]
vae_weights = [("hunyuan3d-vae-v2-0-turbo/model.fp16.safetensors",)]
paint_weights = [
    ("hunyuan3d-paint-v2-0-turbo/unet/diffusion_pytorch_model.safetensors",),
    ("hunyuan3d-paint-v2-0-turbo/image_encoder/model.safetensors",),
    ("hunyuan3d-paint-v2-0-turbo/vae/diffusion_pytorch_model.safetensors",
     "hunyuan3d-paint-v2-0-turbo/vae/diffusion_pytorch_model.bin"),
]
hf = os.environ.get("HF_HOME", "")
def snapshot(repo):
    if not hf:
        return None
    candidate = os.path.join(hf, "hub", "models--" + repo.replace("/", "--"), "snapshots")
    if not os.path.isdir(candidate):
        return None
    revisions = sorted(os.listdir(candidate))
    return os.path.join(candidate, revisions[-1]) if revisions else None
mv_root, base_root = snapshot("tencent/Hunyuan3D-2mv"), snapshot("tencent/Hunyuan3D-2")
missing = []
if not mv_root:
    missing.append("HF snapshot for tencent/Hunyuan3D-2mv")
else:
    for options in shape_weights:
        if not any(os.path.isfile(os.path.join(mv_root, rel)) for rel in options):
            missing.append("tencent/Hunyuan3D-2mv/" + "/".join(options))
    info["standard_weights_available"] = os.path.isfile(
        os.path.join(mv_root, "hunyuan3d-dit-v2-mv", "model.fp16.safetensors"))
if not base_root:
    missing.append("HF snapshot for tencent/Hunyuan3D-2 (VAE + paint)")
else:
    for options in vae_weights + paint_weights:
        if not any(os.path.isfile(os.path.join(base_root, rel)) for rel in options):
            missing.append("tencent/Hunyuan3D-2/" + "/".join(options))
info["missing_model_files"] = missing
info["model_complete"] = not missing
sys.path.insert(0, root)
sys.path.insert(0, os.path.join(root, "hy3dgen", "texgen", "custom_rasterizer"))
sys.path.insert(0, os.path.join(root, "hy3dgen", "texgen"))
try:
    import custom_rasterizer  # noqa: F401
    info["rasterizer"] = True
except Exception:
    info["rasterizer"] = False
# Optional deep check: actually instantiate the shape pipeline in VRAM.
# HF_HUB_OFFLINE is set by the caller, so a missing weight fails fast instead
# of silently downloading during a status probe.
if load_model and info["cuda"] and info["model_complete"]:
    try:
        from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline
        pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
            model, subfolder='hunyuan3d-dit-v2-mv-turbo', variant='fp16')
        info["model_loaded"] = True
        del pipe
        import torch
        torch.cuda.empty_cache()
    except Exception as exc:
        info["model_load_error"] = str(exc)
print("ROCM_INFO:" + json.dumps(info, sort_keys=True))
"""


def argv():
    """Accept both Blender's '--' separator and direct python script argv."""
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


def parse_flags(args, names):
    """Consume known --flags into a dict so probes never see stray argv values."""
    opts = {}
    for name in names:
        value = take_flag(args, name)
        if value is not None:
            opts[name[2:].replace("-", "_")] = value
    return opts


def reject_tmp(path):
    text = os.path.abspath(path)
    if text == "/tmp" or text.startswith("/tmp/"):
        raise RuntimeError("work paths must not be inside /tmp: %s" % text)


def load_rgba(path):
    """Return top-down float32 RGBA in [0, 1]; Pillow first, Blender fallback."""
    if Image is not None:
        with Image.open(path) as image:
            if image.format != "PNG":
                raise RuntimeError("input is %s, only lossless PNG is accepted" % image.format)
            return np.asarray(image.convert("RGBA"), dtype=np.float32) / 255.0
    if bpy is not None:
        image = bpy.data.images.load(os.path.abspath(path), check_existing=False)
        w, h = image.size
        buf = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(buf)
        return buf.reshape(h, w, 4)[::-1]
    raise RuntimeError("no PNG decoder available (install Pillow or run inside Blender)")


def edge_strength(rgb):
    """99th-percentile spatial gradient; flat cartoon fills keep sharp edges."""
    dx = np.max(np.abs(np.roll(rgb, 1, 1) - rgb), axis=2)
    dy = np.max(np.abs(np.roll(rgb, 1, 0) - rgb), axis=2)
    return float(np.percentile(np.maximum(dx, dy), 99))


def largest_component(mask):
    """4-connected largest component on a downscaled mask, upscaled by nearest."""
    h, w = mask.shape
    scale = min(1.0, 256.0 / float(max(h, w)))
    sw, sh = max(1, int(w * scale)), max(1, int(h * scale))
    small = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).resize(
        (sw, sh), resample=Image.NEAREST), dtype=np.uint8) > 127
    seen = np.zeros((sh, sw), dtype=bool)
    best, best_count = None, 0
    for sy in range(sh):
        for sx in range(sw):
            if not small[sy, sx] or seen[sy, sx]:
                continue
            stack = [(sy, sx)]
            seen[sy, sx] = True
            cells = []
            while stack:
                y, x = stack.pop()
                cells.append((y, x))
                for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if 0 <= ny < sh and 0 <= nx < sw and small[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            if len(cells) > best_count:
                best, best_count = cells, len(cells)
    out = np.zeros((sh, sw), dtype=bool)
    if best:
        for y, x in best:
            out[y, x] = True
    return np.asarray(Image.fromarray((out * 255).astype(np.uint8)).resize(
        (w, h), resample=Image.NEAREST), dtype=np.uint8) > 127, best_count


def validate_sheet(path):
    """Reject JPEG, upscaled and blurry sheets before they reach the generator."""
    lower = path.lower()
    if lower.endswith((".jpg", ".jpeg", ".jpe", ".webp", ".bmp", ".gif")):
        raise RuntimeError("rejected non-PNG input (lossy/upscaled source): %s" % os.path.basename(path))
    with open(path, "rb") as fh:
        head = fh.read(16)
    if head[:2] == b"\xff\xd8" or head[:8] != PNG_MAGIC:
        raise RuntimeError("rejected non-PNG input (magic bytes): %s" % os.path.basename(path))
    rgba = load_rgba(path)
    h, w = rgba.shape[:2]
    if min(h, w) < MIN_SHEET_DIM or max(h, w) > MAX_SHEET_DIM:
        raise RuntimeError("sheet dimensions %dx%d outside [%d, %d] (upscaled/too small)" % (
            w, h, MIN_SHEET_DIM, MAX_SHEET_DIM))
    sharpness = edge_strength(rgba[..., :3])
    if sharpness < MIN_EDGE_STRENGTH:
        raise RuntimeError("sheet is blurry (edge strength %.3f < %.3f)" % (
            sharpness, MIN_EDGE_STRENGTH))
    gray = rgba[..., :3] @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    row_same = float(np.mean(np.all(np.abs(gray[1:, :] - gray[:-1, :]) < 0.004, axis=1)))
    col_same = float(np.mean(np.all(np.abs(gray[:, 1:] - gray[:, :-1]) < 0.004, axis=0)))
    # Nearest-neighbour upscaling repeats BOTH rows and columns; a flat hero
    # with a few grid lines repeats rows only and must not be rejected.
    if min(row_same, col_same) > MAX_UPSCALE_ROW_RATIO or max(row_same, col_same) > 0.9:
        raise RuntimeError("sheet looks upscaled (row %.2f, col %.2f repeated)" % (
            row_same, col_same))
    return {"file": os.path.basename(path), "width": w, "height": h,
            "edge_strength": round(sharpness, 4),
            "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest()}


def isolate_front_crop(sheet, out_dir):
    """Keep only the clean front silhouette; drop grid, borders and labels."""
    rgba = load_rgba(sheet)
    h, w = rgba.shape[:2]
    corners = np.concatenate([
        rgba[:16, :16].reshape(-1, 4), rgba[:16, -16:].reshape(-1, 4),
        rgba[-16:, :16].reshape(-1, 4), rgba[-16:, -16:].reshape(-1, 4)])
    bg = np.median(corners[:, :3], axis=0)
    rgb = rgba[..., :3]
    delta = np.max(np.abs(rgb - bg[None, None, :]), axis=2)
    mask = (delta > BG_TOLERANCE / 255.0) & (rgba[..., 3] >= 0.5)
    mask, components = largest_component(mask)
    ys, xs = np.nonzero(mask)
    if len(xs) < MIN_FOREGROUND:
        raise RuntimeError("isolated crop has no alpha-matted subject (%d px)" % len(xs))
    pad = int(max(4, 0.02 * max(h, w)))
    x0, x1 = max(0, int(xs.min()) - pad), min(w, int(xs.max()) + pad + 1)
    y0, y1 = max(0, int(ys.min()) - pad), min(h, int(ys.max()) + pad + 1)
    crop = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.float32)
    crop[..., :3] = rgb[y0:y1, x0:x1]
    crop[..., 3] = mask[y0:y1, x0:x1].astype(np.float32)
    border = np.concatenate([crop[0, :, 3], crop[-1, :, 3], crop[:, 0, 3], crop[:, -1, 3]])
    if float(np.max(border)) > 0.02:
        raise RuntimeError("isolated crop has opaque border pixels")
    fill = float(np.count_nonzero(crop[..., 3] >= 0.5)) / float(crop.shape[0] * crop.shape[1])
    if fill < 0.12:
        raise RuntimeError("isolated crop foreground is too small (fill %.3f)" % fill)
    crops = os.path.join(out_dir, "crops")
    os.makedirs(crops, exist_ok=True)
    path = os.path.join(crops, "front.png")
    if Image is not None:
        Image.fromarray((np.clip(crop, 0, 1) * 255).astype(np.uint8), "RGBA").save(path)
    elif bpy is not None:
        image = bpy.data.images.new("front", width=crop.shape[1], height=crop.shape[0], alpha=True)
        image.pixels.foreach_set((crop[::-1].reshape(-1)))
        image.filepath_raw = path
        image.file_format = "PNG"
        image.save()
    else:
        raise RuntimeError("no PNG encoder available")
    return {"file": os.path.basename(path), "width": crop.shape[1], "height": crop.shape[0],
            "foreground_pixels": int(np.count_nonzero(crop[..., 3] >= 0.5)),
            "fill_ratio": round(fill, 4), "components_removed": components,
            "background_rgb": [round(float(v), 4) for v in bg], "path": path}


def sheet_view_regions(width, height):
    """Deterministic front/side/back thirds, identical to Rust sheet_cell_regions."""
    if width >= height * 5 // 2 and width >= 3:
        cell = width // 3
        return [(("front", "left", "back")[i], i * cell,
                 width - i * cell if i == 2 else cell) for i in range(3)]
    return [("front", 0, width)]


def extract_multiview_panels(sheet, out_dir):
    """Alpha-matte each designated sheet third into a tight, equal square panel.

    Never segments the whole sheet: the FRONT/SIDE/BACK regions are explicit.
    The grey backdrop, panel borders, shadows and any text/label remnants are
    removed by corner keying + largest-component filtering + a hard alpha
    border. Every panel is trimmed to its own bbox, padded, and centred into
    the same PANEL_SIZE square with identical fill ratio. Transparent pixels
    carry zero RGB, so no grey can bleed into conditioning or painting.
    """
    rgba = load_rgba(sheet)
    h, w = rgba.shape[:2]
    regions = sheet_view_regions(w, h)
    if len(regions) != 3:
        raise RuntimeError("multi-view extraction needs a 3-panel turnaround sheet")
    panels_dir = os.path.join(out_dir, "views")
    os.makedirs(panels_dir, exist_ok=True)
    panels = []
    for view, x0, cw in regions:
        cell = rgba[:, x0:x0 + cw].copy()
        # Kill 1px panel dividers / outer borders before keying.
        edge = max(3, int(0.004 * min(h, cw)))
        cell[:edge, :, 3] = 0.0
        cell[-edge:, :, 3] = 0.0
        cell[:, :edge, 3] = 0.0
        cell[:, -edge:, 3] = 0.0
        corners = np.concatenate([
            cell[:16, :16].reshape(-1, 4), cell[:16, -16:].reshape(-1, 4),
            cell[-16:, :16].reshape(-1, 4), cell[-16:, -16:].reshape(-1, 4)])
        bg = np.median(corners[:, :3], axis=0)
        rgb = cell[..., :3]
        delta = np.max(np.abs(rgb - bg[None, None, :]), axis=2)
        transparent = float(np.mean(cell[..., 3] < 0.5)) > 0.5
        mask = ((cell[..., 3] >= 0.5) if transparent
                else ((delta > BG_TOLERANCE / 255.0) & (cell[..., 3] >= 0.5)))
        mask, removed = largest_component(mask)
        ys, xs = np.nonzero(mask)
        if len(xs) < MIN_FOREGROUND:
            raise RuntimeError("view %s has no alpha-matted subject (%d px)" % (view, len(xs)))
        pad = max(3, int(0.02 * max(h, cw)))
        x1, x2 = max(0, int(xs.min()) - pad), min(cw, int(xs.max()) + pad + 1)
        y1, y2 = max(0, int(ys.min()) - pad), min(h, int(ys.max()) + pad + 1)
        tight = np.zeros((y2 - y1, x2 - x1, 4), dtype=np.float32)
        tight[..., :3] = rgb[y1:y2, x1:x2]
        tight[..., 3] = mask[y1:y2, x1:x2].astype(np.float32)
        border = np.concatenate([tight[0, :, 3], tight[-1, :, 3],
                                 tight[:, 0, 3], tight[:, -1, 3]])
        if float(np.max(border)) > 0.02:
            raise RuntimeError("view %s has an opaque panel border" % view)
        fill = float(np.count_nonzero(tight[..., 3] >= 0.5)) / float(
            tight.shape[0] * tight.shape[1])
        if fill < 0.10:
            raise RuntimeError("view %s foreground too small (fill %.3f)" % (view, fill))
        # Same square canvas, same scale/centering for all three views.
        scale = (PANEL_SIZE * PANEL_FILL) / float(max(tight.shape[0], tight.shape[1]))
        nw = max(1, int(round(tight.shape[1] * scale)))
        nh = max(1, int(round(tight.shape[0] * scale)))
        ox, oy = (PANEL_SIZE - nw) // 2, (PANEL_SIZE - nh) // 2
        canvas = np.zeros((PANEL_SIZE, PANEL_SIZE, 4), dtype=np.float32)
        resized = np.asarray(Image.fromarray(
            (np.clip(tight, 0, 1) * 255).astype(np.uint8), "RGBA").resize(
                (nw, nh), resample=Image.BICUBIC), dtype=np.float32) / 255.0
        canvas[oy:oy + nh, ox:ox + nw] = resized
        canvas[..., 3] = (canvas[..., 3] >= 0.5).astype(np.float32)
        # Transparent pixels carry NO grey: zero RGB outside the alpha matte.
        canvas[..., :3][canvas[..., 3] < 0.5] = 0.0
        # Hunyuan3D-2mv expects front / left / back; the sheet's SIDE is left.
        key = "left" if view == "side" else view
        path = os.path.join(panels_dir, key + ".png")
        Image.fromarray((canvas * 255).astype(np.uint8), "RGBA").save(path)
        panels.append({
            "sheet_view": view, "model_key": key, "file": key + ".png", "path": path,
            "width": PANEL_SIZE, "height": PANEL_SIZE,
            "foreground_pixels": int(np.count_nonzero(canvas[..., 3] >= 0.5)),
            "fill_ratio": round(fill, 4), "text_and_border_components_removed": int(removed),
            "border_alpha_clean": True,
            "background_rgb": [round(float(v), 4) for v in bg],
            "grey_background_removed": True,
        })
    equal = len({(p["width"], p["height"]) for p in panels}) == 1
    return {"panel_count": len(panels), "panels": panels,
            "equal_dimensions": equal, "panel_size": [PANEL_SIZE, PANEL_SIZE],
            "directory": panels_dir}


def stage_plan():
    """Machine-readable stage layout: names, order and bounded timeouts."""
    return {"schema": "openro-forge-stages/v1", "order": list(STAGE_ORDER),
            "stages": [{"name": name, "timeout_secs": STAGE_TIMEOUTS[name],
                        "bounded": STAGE_TIMEOUTS[name] > 0}
                       for name in STAGE_ORDER],
            "fail_closed_on_timeout": True}


def orientation_plan():
    """Declared canonical convention, verified against refs before parity."""
    return {"schema": "openro-orientation-alignment/v1",
            "front_view_direction": "-Z", "side_view_axis": "+X",
            "ground": "Y=0", "verified_before_parity": True,
            "front": "-Z", "side": "+X", "ground_y": 0.0}


def stage_timing(stage, started_ms, ended_ms, vram_mb=0, **extra):
    record = {"stage": stage, "started_ms": int(started_ms),
              "ended_ms": int(ended_ms), "duration_ms": int(ended_ms - started_ms),
              "vram_mb": int(vram_mb or 0)}
    record.update(extra)
    print("STAGE_JSON:" + json.dumps(record, sort_keys=True))
    return record


def run_stage(name, cmd, cwd, env, result, json_prefix=None):
    """Run one bounded stage; never let a stage hang or fail silently."""
    timeout = STAGE_TIMEOUTS[name]
    started = int(time.time() * 1000)
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True,
                              text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        result["stages"].append(stage_timing(name, started, int(time.time() * 1000),
                                             status="timeout", timeout_secs=timeout))
        raise RuntimeError("stage '%s' exceeded %ds and was stopped: %s" % (
            name, timeout, str(exc)[:200]))
    ended = int(time.time() * 1000)
    text = (proc.stdout or "") + chr(10) + (proc.stderr or "")
    vram = 0
    parsed = None
    if json_prefix:
        for line in text.splitlines():
            if line.startswith(json_prefix + ":") and parsed is None:
                try:
                    parsed = json.loads(line[len(json_prefix) + 1:])
                    vram = int(parsed.get("vram_mb") or 0)
                except ValueError:
                    pass
    if proc.returncode != 0:
        result["stages"].append(stage_timing(name, started, ended, vram,
                                             status="failed", exit_code=proc.returncode,
                                             error=text[-800:]))
        raise RuntimeError("stage '%s' exited %d: %s" % (
            name, proc.returncode, text[-800:]))
    result["stages"].append(stage_timing(name, started, ended, vram,
                                         status="ok", exit_code=0))
    if json_prefix and parsed is None:
        raise RuntimeError("stage '%s' emitted no %s record" % (name, json_prefix))
    return parsed


def probe_runtime(opts):
    python = opts.get("python") or DEFAULT_PYTHON
    root = opts.get("root") or DEFAULT_ROOT
    runner = opts.get("runner") or os.path.join(root, "generate.py")
    hf_home = opts.get("hf_home") or os.environ.get("HF_HOME") or DEFAULT_HF_HOME
    model = opts.get("model") or DEFAULT_MODEL
    missing = []
    if not os.path.isfile(python):
        missing.append("local ROCm python not found at %s (set OPENRO_SOTA3D_PYTHON)" % python)
    if not os.path.isfile(runner):
        missing.append("Hunyuan3D-2 runner not found at %s" % runner)
    if not os.path.isdir(root):
        missing.append("Hunyuan3D-2 ROCm port root not found at %s" % root)
    info = {}
    if os.path.isfile(python) and os.path.isdir(root):
        env = os.environ.copy()
        env["HF_HOME"] = hf_home
        env["HF_HUB_OFFLINE"] = "1"
        env["TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        cmd = [python, "-c", ROCM_PROBE_CODE, root, model]
        if opts.get("load_model"):
            cmd.append("--load-model")
        try:
            proc = subprocess.run(cmd,
                                  cwd=root, env=env, capture_output=True, text=True,
                                  timeout=PROBE_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as exc:
            missing.append("ROCm probe could not run: %s" % exc)
        else:
            for line in proc.stdout.splitlines():
                if line.startswith("ROCM_INFO:"):
                    try:
                        info = json.loads(line[len("ROCM_INFO:"):])
                    except ValueError as exc:
                        missing.append("ROCm probe returned invalid JSON: %s" % exc)
                    break
            if not info:
                missing.append("ROCm probe produced no ROCM_INFO line: %s" % proc.stderr[-400:])
    if info:
        if info.get("import_error"):
            missing.append("torch/HIP import failed: %s" % info["import_error"])
        if not info.get("cuda"):
            missing.append("torch.cuda.is_available() is false (no ROCm HIP backend)")
        if info.get("cuda") and info.get("gcn_arch") != "gfx1151":
            missing.append("GPU is %s not gfx1151" % info.get("gcn_arch"))
        vram = int(info.get("vram_mb") or 0)
        if info.get("cuda") and vram < 8192:
            missing.append("only %d MB VRAM detected" % vram)
        if not info.get("model_complete"):
            missing.append("Hunyuan3D-2 weights incomplete in HF cache: %s" %
                           ", ".join(info.get("missing_model_files") or []))
        if not info.get("rasterizer"):
            missing.append("custom_rasterizer HIP extension unavailable (texture paint would be a lie)")
        if info.get("model_load_error"):
            missing.append("model load failed: %s" % info["model_load_error"])
    ready = not missing
    return {"provider": PROVIDER, "provenance": PROVENANCE, "ready": ready,
            "python": python, "root": root, "runner": runner,
            "hf_home": hf_home, "model": model,
            "torch": info.get("torch"), "hip": info.get("hip"),
            "device": info.get("device"), "gcn_arch": info.get("gcn_arch"),
            "vram_mb": int(info.get("vram_mb") or 0),
            "model_complete": bool(info.get("model_complete")),
            "missing_model_files": info.get("missing_model_files") or [],
            "rasterizer": bool(info.get("rasterizer")),
            "model_loaded": bool(info.get("model_loaded")),
            "model_load_error": info.get("model_load_error"),
            "missing": missing}


def glb_texture_info(path):
    """Read the GLB JSON chunk; never trust a claimed texture without pixels."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < 20 or data[:4] != b"glTF":
        raise RuntimeError("generator produced no GLB: %s" % path)
    off = 12
    while off + 8 <= len(data):
        length = int.from_bytes(data[off:off + 4], "little")
        ctype = data[off + 4:off + 8]
        off += 8
        chunk = data[off:off + length]
        off += length
        if ctype == b"JSON":
            doc = json.loads(chunk)
            images = [img for img in doc.get("images", []) if "bufferView" in img or "uri" in img]
            textured_materials = sum(
                1 for m in doc.get("materials", [])
                if "baseColorTexture" in (m.get("pbrMetallicRoughness") or {}))
            return {"images": len(images), "textured_materials": textured_materials,
                    "textured": bool(images and textured_materials)}
    raise RuntimeError("GLB has no JSON chunk: %s" % path)


def run_blender(blender, script, extra, timeout=BLENDER_TIMEOUT):
    if not os.path.isfile(blender):
        raise RuntimeError("Blender executable not found: %s" % blender)
    if not os.path.isfile(script):
        raise RuntimeError("Blender script not found: %s" % script)
    reject_tmp(blender)
    reject_tmp(script)
    cmd = [blender, "--background", "--factory-startup", "--python-exit-code", "1",
           "--python", script, "--"] + extra
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError("Blender step failed (%s): %s" % (
            os.path.basename(script), (proc.stderr + proc.stdout)[-600:]))
    return (proc.stdout + proc.stderr)[-2000:]


def emit(result):
    result.setdefault("schema", SCHEMA)
    result.setdefault("provenance", PROVENANCE)
    result.setdefault("mesh_written", False)
    print("SOTA_JSON:" + json.dumps(result, sort_keys=True))


def sibling(name):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def parity_verdict(blender, parity_script, sheet, glb, mode, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    cmd = [blender, "--background", "--factory-startup", "--python-exit-code", "1",
           "--python", parity_script, "--", "--sheet", os.path.abspath(sheet),
           "--glb", glb, "--mode", "character" if mode == "character" else "prop",
           "--out", out_dir]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError("parity gate exited %d: %s" % (
            proc.returncode, (proc.stderr + proc.stdout)[-600:]))
    text = (proc.stdout or "") + "\n" + (proc.stderr or "")
    for line in text.splitlines():
        if line.startswith("PARITY_JSON:"):
            return json.loads(line[len("PARITY_JSON:"):])
    raise RuntimeError("unmodified parity gate emitted no PARITY_JSON verdict")


def generate(opts, result, sheet, readiness, variant, out_dir):
    """One full bounded multi-view run: 4 timed stages + unmodified parity."""
    python = readiness["python"]
    root = readiness["root"]
    env = os.environ.copy()
    env["HF_HOME"] = readiness["hf_home"]
    env["TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["HF_HUB_OFFLINE"] = "1"
    shape_runner = opts.get("shape_runner") or sibling("asset_forge_mv_shape.py")
    predec_runner = opts.get("predecimate_runner") or sibling("asset_forge_predecimate.py")
    paint_runner = opts.get("paint_runner") or sibling("asset_forge_mv_paint.py")
    blender = opts.get("blender") or DEFAULT_BLENDER
    polish_script = opts.get("polish_script") or sibling("asset_forge_polish.py")
    parity_script = opts.get("parity_script") or sibling("asset_forge_parity.py")
    for label, path in (("shape runner", shape_runner), ("predecimate runner", predec_runner),
                        ("paint runner", paint_runner), ("blender", blender),
                        ("polish script", polish_script), ("parity script", parity_script)):
        if not os.path.isfile(path):
            raise RuntimeError("%s not found: %s" % (label, path))

    views_dir = result["panels"]["directory"] if "panels" in result else None
    if views_dir is None:
        # Single-view legacy sheet: the same panel conditions all three views.
        views_dir = os.path.join(out_dir, "views")
        os.makedirs(views_dir, exist_ok=True)
        front = result["crops_accepted"][0]["path"]
        for key in ("front", "left", "back"):
            destination = os.path.join(views_dir, key + ".png")
            with Image.open(front) as image:
                image.save(destination)
        result["panels"] = {"panel_count": 1, "directory": views_dir,
                            "equal_dimensions": True, "single_view_fallback": True}

    raw_glb = os.path.join(out_dir, "shape.glb")
    decimated = os.path.join(out_dir, "predecimated.glb")
    painted = os.path.join(out_dir, "painted.glb")
    alignment_path = os.path.join(out_dir, "alignment.json")
    reused_shape = opts.get("shape_glb")
    if reused_shape and os.path.isfile(reused_shape):
        import shutil
        shutil.copyfile(reused_shape, raw_glb)
        result["stages"].append(stage_timing("shape", int(time.time() * 1000),
                                             int(time.time() * 1000), 0,
                                             status="reused", exit_code=0))
        result["shape"] = {"variant": variant, "reused_from": reused_shape}
    else:
        shape = run_stage("shape", [
            python, shape_runner, "--views", views_dir, "--out", raw_glb,
            "--variant", variant, "--steps", str(opts.get("steps") or (5 if variant == "turbo" else 50)),
            "--octree", str(opts.get("octree") or "380"),
            "--seed", str(opts.get("seed") or "12345"), "--root", root,
        ], root, env, result, "SHAPE_JSON")
        result["shape"] = {k: shape.get(k) for k in ("variant", "shape_ms", "load_ms", "vram_mb", "triangles")}

    predec = run_stage("predecimate", [
        python, predec_runner, "--in", raw_glb, "--out", decimated,
        "--views", views_dir, "--alignment-out", alignment_path,
        "--target-tris", str(opts.get("target_tris") or "24000"),
    ], root, env, result, "PREDECIMATE_JSON")
    result["predecimate"] = {k: predec.get(k) for k in (
        "triangles_before", "triangles_after", "floaters_removed_faces", "simplifier")}
    result["alignment"] = predec["alignment"]
    if not result["alignment"].get("ground_aligned"):
        raise RuntimeError("orientation alignment failed: ground is not Y=0: %s" % result["alignment"])
    if float(result["alignment"].get("mean_iou") or 0.0) < 0.10:
        raise RuntimeError("orientation alignment failed: mean silhouette IoU %.4f < 0.10" %
                           float(result["alignment"]["mean_iou"]))

    paint_args = [
        python, paint_runner, "--in", decimated, "--out", painted,
        "--views", views_dir, "--root", root,
    ]
    if opts.get("delight_paint"):
        paint_args.append("--delight")
    paint = run_stage("uv_paint", paint_args, root, env, result, "PAINT_JSON")
    result["paint"] = {k: paint.get(k) for k in (
        "variant", "delight", "paint_ms", "load_ms", "vram_mb", "triangles")}
    tex = glb_texture_info(painted)
    result["generated_texture"] = tex
    if not tex["textured"]:
        raise RuntimeError("paint stage produced no embedded albedo/UV; refusing to claim textured")
    result["textured"] = True

    polish_out = os.path.join(out_dir, "polished")
    os.makedirs(polish_out, exist_ok=True)
    mode = opts.get("mode") or "prop"
    run_stage("blender_final", [
        blender, "--background", "--factory-startup", "--python-exit-code", "1",
        "--python", polish_script, "--", painted, polish_out, "2.0", "256",
        "0,45,90,135,180,225,270,315", "--sota", "--kind", mode, "--require-manifold",
    ], out_dir, {}, result)
    polished = os.path.join(polish_out, "polished.glb")
    if not os.path.isfile(polished):
        raise RuntimeError("Blender final prep produced no polished.glb")
    polished_tex = glb_texture_info(polished)
    if not polished_tex["textured"]:
        raise RuntimeError("Blender final prep lost the baked albedo/UV textures")
    result["polished"] = True
    result["polished_texture"] = polished_tex

    parity_out = os.path.join(out_dir, "parity")
    result["parity"] = parity_verdict(blender, parity_script, os.path.abspath(sheet),
                                      polished, mode, parity_out)
    result["status"] = "Ok"
    result["mesh_written"] = True
    result["output_glb"] = polished
    result["variant"] = variant
    return result


def main():
    result = {"status": "CapabilityRequired", "provider": PROVIDER,
              "missing": [], "textured": False, "polished": False, "parity": None,
              "stages": []}
    try:
        args = argv()
        opts = {}
        if "--load-model" in args:
            opts["load_model"] = True
            args.remove("--load-model")
        # v1.53.0: de-light the sheet before baking albedo. Needed for soft-lit ChatGPT art;
        # flat Blender sheets keep the identity path.
        if "--delight" in args:
            opts["delight_paint"] = True
            args.remove("--delight")
        opts.update(parse_flags(args, [
            "--provider", "--python", "--root", "--runner", "--hf-home", "--model",
            "--out-dir", "--sheet", "--steps", "--octree", "--seed", "--mode",
            "--blender", "--polish-script", "--parity-script", "--variant",
            "--shape-runner", "--predecimate-runner", "--paint-runner", "--target-tris",
            "--views-dir", "--shape-glb",
        ]))
        provider = opts.get("provider") or PROVIDER
        if provider.replace("_", "-") != PROVIDER:
            raise RuntimeError("unknown local SOTA provider '%s'" % provider)
        if "--stage-plan" in args:
            result["stage_plan"] = stage_plan()
            result["status"] = "Ok"
            emit(result)
            return
        if "--orientation-schema" in args:
            result["orientation"] = orientation_plan()
            result["status"] = "Ok"
            emit(result)
            return
        if "--probe" in args:
            probe = probe_runtime(opts)
            result["readiness"] = probe
            result["missing"] = list(probe["missing"])
            result["status"] = "Ready" if probe["ready"] else "CapabilityRequired"
            emit(result)
            return
        out_dir = opts.get("out_dir")
        if not out_dir:
            raise RuntimeError("generation needs --out-dir")
        reject_tmp(out_dir)
        os.makedirs(out_dir, exist_ok=True)
        sheet = opts.get("sheet")
        if not sheet or not os.path.isfile(sheet):
            raise RuntimeError("generation needs an approved --sheet PNG")
        result["sheet"] = validate_sheet(os.path.abspath(sheet))
        crop = isolate_front_crop(os.path.abspath(sheet), out_dir)
        result["crops_accepted"] = [crop]
        supplied_views = opts.get("views_dir")
        if supplied_views and os.path.isdir(supplied_views):
            expected = [os.path.join(supplied_views, key + ".png")
                        for key in ("front", "left", "back")]
            if not all(os.path.isfile(path) for path in expected):
                raise RuntimeError("supplied --views-dir is missing front/left/back panels")
            result["panels"] = {
                "panel_count": 3, "directory": supplied_views,
                "equal_dimensions": True, "prepared_by": "rust_isolate_sota_views",
                "files": [os.path.basename(path) for path in expected],
            }
        elif len(sheet_view_regions(result["sheet"]["width"], result["sheet"]["height"])) == 3:
            result["panels"] = extract_multiview_panels(os.path.abspath(sheet), out_dir)
        if "--panels" in args:
            result["status"] = "Ok"
            emit(result)
            return
        readiness = probe_runtime(opts)
        result["readiness"] = readiness
        result["missing"] = list(readiness["missing"])
        if "--probe" in args:
            result["status"] = "Ready" if readiness["ready"] else "CapabilityRequired"
            emit(result)
            return
        if not readiness["ready"]:
            result["status"] = "CapabilityRequired"
            emit(result)
            return
        if "--benchmark" in args:
            bench = {}
            for variant in ("standard", "turbo"):
                sub = os.path.join(out_dir, "benchmark", variant)
                os.makedirs(sub, exist_ok=True)
                one = dict(result)
                one["stages"] = []
                one["parity"] = None
                one["status"] = "CapabilityRequired"
                generate(opts, one, sheet, readiness, variant, sub)
                parity = one.get("parity") or {}
                bench[variant] = {
                    "status": one["status"],
                    "duration_ms": sum(s["duration_ms"] for s in one["stages"]),
                    "shape_ms": (one.get("shape") or {}).get("shape_ms"),
                    "vram_mb": max([s["vram_mb"] for s in one["stages"]] or [0]),
                    "parity_passed": bool(parity.get("passed")),
                    "front_iou": (parity.get("measurements") or {}).get("front_iou"),
                    "side_iou": (parity.get("measurements") or {}).get("side_iou"),
                    "mean_colour_correlation": (parity.get("measurements") or {}).get("mean_colour_correlation"),
                    "parity": parity,
                }
                print("BENCHMARK_JSON:" + json.dumps({variant: bench[variant]}, sort_keys=True))
            passing = {k: v for k, v in bench.items() if v["parity_passed"]}
            pool = passing or bench
            chosen = min(pool, key=lambda k: pool[k]["duration_ms"]) if pool else DEFAULT_VARIANT
            result["benchmark"] = {"runs": bench, "chosen_variant": chosen,
                                   "chosen_honest_pass": bool(passing)}
            with open(os.path.join(out_dir, "benchmark.json"), "w", encoding="utf-8") as fh:
                json.dump(result["benchmark"], fh, indent=2, sort_keys=True)
            result["status"] = "Ok"
            emit(result)
            return
        variant = opts.get("variant") or DEFAULT_VARIANT
        if variant not in MV_SUBFOLDERS:
            raise RuntimeError("unknown multiview variant: %s" % variant)
        generate(opts, result, sheet, readiness, variant, out_dir)
    except Exception as exc:
        if result["status"] == "CapabilityRequired" and result["missing"]:
            pass
        else:
            result["status"] = "GenerationFailed"
        result["error"] = str(exc)
    emit(result)


if __name__ == "__main__":
    main()