"""OpenRO v1.46.0 - local-only Hunyuan3D-2 texture paint on a PREDECIMATED mesh.

Full-quality albedo path: strict depth + normal visibility culling of the three
reference panels before conditioning, the same front-facing test on the baked
texture (kills back-panel bleed-through), a >=4px UV margin dilation to remove
seam lines, and matte/stylized Roblox PBR defaults (metallic 0, roughness 0.85,
sRGB baseColor). The flaky dehighlight recorrect_rgb step stays bypassed: the
approved sheets are flat even-lit renders and eroded-alpha gain caused the
v1.44 dark speckle / sRGB mismatch.

Paint runs only AFTER predecimation (~24k tris); a raw dense mesh fails closed
so each asset stays in the 4-8 minute envelope on gfx1151.

Emits one structured PAINT_JSON line with measured duration and VRAM peak.
"""

import json
import os
import sys
import time
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")

SCHEMA = "openro-mv-paint/v1"
MODEL = "tencent/Hunyuan3D-2"
VIEWS = ("front", "left", "back")
MIN_ALPHA = 128
VIS_GRID = 64
UV_MARGIN_PX = 4
MAX_PAINT_TRIANGLES = 30000
FRONT_FACING_EPS = 0.05
MATERIAL_DEFAULTS = {
    "metallic": 0.0,
    "roughness": 0.85,
    "double_sided": False,
    "base_color_space": "sRGB",
}

# Camera rays in the asset's Y-up / front -Z frame. The sheet SIDE cell is the
# canonical +X side and the shape runner maps it to the model's "left" key.
# horizontal sign -1 for left/back mirrors the image to the view's screen right.
VIEW_RAYS = {
    "front": {"direction": (0.0, 0.0, 1.0), "origin_axis": 2,
              "origin_sign": -1, "horizontal_axis": 0, "horizontal_sign": 1},
    "left": {"direction": (1.0, 0.0, 0.0), "origin_axis": 0,
             "origin_sign": -1, "horizontal_axis": 2, "horizontal_sign": -1},
    "back": {"direction": (0.0, 0.0, -1.0), "origin_axis": 2,
             "origin_sign": 1, "horizontal_axis": 0, "horizontal_sign": -1},
}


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


def first_hit_triangles(triangles, origins, directions, chunk=64):
    """Frontmost triangle index per ray (vectorised Moller-Trumbore).

    Deliberately avoids trimesh's BVH: the verified venv has no rtree wheel,
    and a missing optional dep must never turn visibility culling off.
    """
    count = len(origins)
    hits = np.full(count, -1, dtype=np.int64)
    v0 = triangles[:, 0]
    e1 = triangles[:, 1] - v0
    e2 = triangles[:, 2] - v0
    eps = 1e-9
    for start in range(0, count, chunk):
        end = min(start + chunk, count)
        o = origins[start:end, None, :]
        d = directions[start:end, None, :]
        pvec = np.cross(d, e2[None, :, :])
        det = np.einsum("ctj,tj->ct", pvec, e1)
        # Accept both winding orders: backfaces are still depth hits and are
        # rejected later by the explicit normal test (that is the cull).
        ok_det = np.abs(det) > eps
        inv = np.where(ok_det, 1.0 / np.where(ok_det, det, 1.0), 0.0)
        tvec = o - v0[None, :, :]
        u = np.einsum("ctj,ctj->ct", tvec, pvec) * inv
        qvec = np.cross(tvec, e1[None, :, :])
        v = np.einsum("cj,ctj->ct", d[:, 0, :], qvec) * inv
        t = np.einsum("tj,ctj->ct", e2, qvec) * inv
        valid = ok_det & (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & ((u + v) <= 1.0) & (t > eps)
        candidate = np.where(valid, t, np.inf)
        idx = np.argmin(candidate, axis=1)
        nearest = candidate[np.arange(end - start), idx]
        found = np.isfinite(nearest)
        hits[start:end] = np.where(found, idx, -1).astype(np.int64)
    return hits


def visibility_from_mesh(mesh, grid=VIS_GRID):
    """Frontmost, front-facing surface hit per ray for front/left/back.

    A hit is accepted only when the ray is the first surface along the view
    direction AND the face normal points back toward the camera. This is the
    depth/normal visibility cull used for both reference conditioning and the
    baked albedo; backfaces and interior panels can never vote for a texel.
    """
    if grid < 8:
        raise RuntimeError("visibility grid too small: %d" % grid)
    bounds = np.asarray(mesh.bounds, dtype=float)
    if bounds.shape != (2, 3) or not np.all(np.isfinite(bounds)):
        raise RuntimeError("mesh bounds are degenerate")
    span = bounds[1] - bounds[0]
    margin = max(float(span.max()) * 0.5, 0.1)
    normals = np.asarray(mesh.face_normals, dtype=float)
    triangles = np.asarray(mesh.triangles, dtype=float)
    if triangles.ndim != 3 or triangles.shape[1:] != (3, 3) or len(triangles) == 0:
        raise RuntimeError("mesh has no triangles for visibility culling")
    result = {}
    for view in VIEWS:
        spec = VIEW_RAYS[view]
        ha = spec["horizontal_axis"]
        axis = spec["origin_axis"]
        direction = np.tile(np.asarray(spec["direction"], dtype=float), (grid * grid, 1))
        h_coords = np.linspace(bounds[0, ha], bounds[1, ha], grid)
        if spec["horizontal_sign"] < 0:
            h_coords = h_coords[::-1]
        v_coords = np.linspace(bounds[1, 1], bounds[0, 1], grid)
        origins = np.zeros((grid * grid, 3), dtype=float)
        origins[:, ha] = np.tile(h_coords, grid)
        origins[:, 1] = np.repeat(v_coords, grid)
        origins[:, axis] = (bounds[0, axis] - margin if spec["origin_sign"] < 0
                            else bounds[1, axis] + margin)
        faces = first_hit_triangles(triangles, origins, direction)
        safe = np.clip(faces, 0, max(len(normals) - 1, 0))
        facing = np.einsum("ij,ij->i", normals[safe], direction)
        visible = (faces >= 0) & (facing <= -FRONT_FACING_EPS)
        result[view] = {
            "hits": visible.reshape(grid, grid).tolist(),
            "visible_faces": {int(f) for f in np.unique(faces[visible])},
            "hit_cells": int(visible.sum()),
        }
    return result


def cull_reference_views(images, visibility, grid=VIS_GRID):
    """Clear reference pixels whose surface is depth-hidden or back-facing."""
    cleaned = []
    stats = {}
    for view, image in zip(VIEWS, images):
        rgba = np.array(image.convert("RGBA"), dtype=np.uint8).copy()
        alpha_mask = np.asarray(
            image.getchannel("A").resize((grid, grid), Image.NEAREST)) >= MIN_ALPHA
        hits = np.asarray(visibility[view]["hits"], dtype=bool)
        drop = alpha_mask & ~hits
        ys = np.linspace(0, rgba.shape[0], grid + 1).astype(int)
        xs = np.linspace(0, rgba.shape[1], grid + 1).astype(int)
        for cy, cx in zip(*np.nonzero(drop)):
            rgba[ys[cy]:ys[cy + 1], xs[cx]:xs[cx + 1]] = 0
        rgba[rgba[..., 3] < MIN_ALPHA, :3] = 0
        cleaned.append(Image.fromarray(rgba, "RGBA"))
        stats[view] = {"culled_cells": int(drop.sum()),
                       "kept_cells": int((alpha_mask & hits).sum())}
    return cleaned, stats


def dilate_uv_texture(texture, margin=UV_MARGIN_PX, invalid_pixels=None):
    """Fill invalid/uncovered texels from visible neighbours, margin >= 4px."""
    if margin < 4:
        raise RuntimeError("UV margin %d is below the 4px floor" % margin)
    rgba = np.array(texture.convert("RGBA"), dtype=np.uint8).copy()
    valid = rgba[..., 3] >= MIN_ALPHA
    if invalid_pixels:
        for x, y in invalid_pixels:
            if 0 <= x < rgba.shape[1] and 0 <= y < rgba.shape[0]:
                valid[y, x] = False
    target = Image.fromarray((valid.astype(np.uint8) * 255), "L")
    for _ in range(margin):
        target = target.filter(ImageFilter.MaxFilter(3))
    target_arr = np.asarray(target) >= 128
    filled = valid.copy()
    queue = deque(zip(*np.nonzero(valid)))
    while queue:
        y, x = queue.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if (0 <= ny < rgba.shape[0] and 0 <= nx < rgba.shape[1]
                    and target_arr[ny, nx] and not filled[ny, nx]):
                rgba[ny, nx, :3] = rgba[y, x, :3]
                rgba[ny, nx, 3] = 255
                filled[ny, nx] = True
                queue.append((ny, nx))
    return Image.fromarray(rgba, "RGBA"), int(np.count_nonzero(target_arr & ~valid))


def cull_baked_texture(mesh, texture, visibility, margin=UV_MARGIN_PX):
    """Drop texels owned only by non-visible faces, then dilate into the gap."""
    uv = np.asarray(mesh.visual.uv, dtype=float)
    faces = np.asarray(mesh.faces, dtype=int)
    if uv.shape[0] != len(mesh.vertices) or uv.ndim != 2 or uv.shape[1] != 2:
        return texture, 0
    visible = np.zeros(len(faces), dtype=bool)
    union = set()
    for view in VIEWS:
        union.update(visibility[view]["visible_faces"])
    if union:
        visible[list(union)] = True
    centroids = uv[faces].mean(axis=1)
    width, height = texture.size
    px = np.clip((centroids[:, 0] * width).astype(int), 0, width - 1)
    py = np.clip(((1.0 - centroids[:, 1]) * height).astype(int), 0, height - 1)
    invalid = list(zip(px[~visible].tolist(), py[~visible].tolist()))
    return dilate_uv_texture(texture, margin=margin, invalid_pixels=invalid)


def apply_matte_pbr(mesh):
    """Matte stylized Roblox PBR: metallic 0, roughness 0.85, sRGB baseColor."""
    original = mesh.visual.material
    materials = original if isinstance(original, (list, tuple)) else [original]
    updated = []
    for material in materials:
        if material is None:
            updated.append(material)
            continue
        if not hasattr(material, "metallicFactor") and hasattr(material, "to_pbr"):
            material = material.to_pbr()
        if hasattr(material, "metallicFactor"):
            material.metallicFactor = MATERIAL_DEFAULTS["metallic"]
        if hasattr(material, "roughnessFactor"):
            material.roughnessFactor = MATERIAL_DEFAULTS["roughness"]
        if hasattr(material, "doubleSided"):
            material.doubleSided = MATERIAL_DEFAULTS["double_sided"]
        base = getattr(material, "baseColorTexture", None)
        if base is not None:
            base.info["colorspace"] = MATERIAL_DEFAULTS["base_color_space"]
        updated.append(material)
    if not isinstance(original, (list, tuple)):
        mesh.visual.material = updated[0]
    return len(updated)


def require_predecimated(mesh, limit=MAX_PAINT_TRIANGLES):
    tris = int(len(mesh.faces))
    if tris > limit:
        raise RuntimeError("paint requires predecimated mesh <= %d tris (got %d)"
                           % (limit, tris))
    return tris


def main():
    result = {"status": "error", "error": None, "model": MODEL}
    try:
        import torch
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
        mesh = trimesh.load(src, force=None)
        if isinstance(mesh, trimesh.Scene):
            mesh = mesh.dump(concatenate=True)
        tris_before = require_predecimated(mesh)
        visibility = visibility_from_mesh(mesh)
        images, cull_stats = cull_reference_views(images, visibility)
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
        torch.cuda.reset_peak_memory_stats()
        t_paint = time.perf_counter()
        mesh = paint(mesh, image=images)
        torch.cuda.synchronize()
        paint_ms = int((time.perf_counter() - t_paint) * 1000)
        texels_filled = 0
        base = getattr(mesh.visual.material, "baseColorTexture", None)
        if base is not None:
            base, texels_filled = cull_baked_texture(
                mesh, base.convert("RGBA"), visibility, UV_MARGIN_PX)
            mesh.visual.material.baseColorTexture = base
        materials_updated = apply_matte_pbr(mesh)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        mesh.export(out)
        vram_mb = int(torch.cuda.max_memory_allocated() // 1048576)
        result.update({"status": "ok", "variant": "paint", "subfolder": subfolder,
                       "delight": "enabled" if allow_delight else "bypassed_flat_albedo",
                       "reference_views": list(VIEWS), "visibility_culled": True,
                       "culled_cells": cull_stats, "uv_margin_px": UV_MARGIN_PX,
                       "texels_filled": texels_filled,
                       "material_defaults": MATERIAL_DEFAULTS,
                       "materials_updated": materials_updated,
                       "load_ms": load_ms, "paint_ms": paint_ms, "vram_mb": vram_mb,
                       "triangles": int(len(mesh.faces)),
                       "triangles_before": tris_before,
                       "predecimated": True,
                       "output": out,
                       "device": str(torch.cuda.get_device_properties(0).name)})
    except Exception as exc:
        result["error"] = str(exc)
    emit(result)
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
