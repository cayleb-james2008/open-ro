"""OpenRO v1.43.0 — uncheatable reference-vs-3D parity gate.

Run headless:
    blender --background --factory-startup --python-exit-code 1 \
        --python asset_forge_parity.py -- \
        --sheet approved-sheet.png --glb candidate.glb \
        --mode character|prop --out DIR [--resolution 256]

It renders orthographic FRONT/SIDE/BACK views of the GLB, normalises both the
approved sheet cells and the renders by foreground centroid + scale, and
compares silhouettes, axis-aligned face ratio (anti sticker-box) and foreground
colour histograms. One side-by-side parity_compare.png and one structured JSON
line prefixed with PARITY_JSON: are the only outputs. No mesh is ever written.
"""

import json
import math
import os
import sys

import numpy as np

import bpy
from mathutils import Vector

VIEWS = ("front", "side", "back")
GRID = 96
MIN_FOREGROUND = 32
LOW_COLOUR_CORRELATION = 0.55
STICKER_AXIS_RATIO = 0.65
STICKER_MAX_DISTINCT_NORMALS = 32
STICKER_MAX_CURVED_AREA = 0.30
THRESHOLDS = {"character": 0.72, "prop": 0.75}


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


def image_topdown(path):
    """Load a PNG through Blender and return linear float RGBA, row 0 = top."""
    image = bpy.data.images.load(os.path.abspath(path), check_existing=False)
    width, height = image.size
    if width < 8 or height < 8:
        raise RuntimeError("image too small: %dx%d" % (width, height))
    buf = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(buf)
    return buf.reshape(height, width, 4)[::-1]


def foreground_mask(rgba):
    h, w = rgba.shape[:2]
    corners = np.concatenate([
        rgba[0, 0, :3], rgba[0, -1, :3], rgba[-1, 0, :3], rgba[-1, -1, :3],
    ]).reshape(4, 3).mean(axis=0)
    alpha = rgba[..., 3]
    delta = np.abs(rgba[..., :3] - corners).max(axis=2)
    transparent_bg = float(np.mean(alpha < 0.5)) > 0.5
    return (alpha >= 0.5) & (delta > 0.06) if transparent_bg else (delta > 0.06)


def normalise(rgba, grid=GRID):
    """Centroid + max-extent normalisation; pure translation/scale is neutral."""
    mask = foreground_mask(rgba)
    ys, xs = np.nonzero(mask)
    if len(xs) < MIN_FOREGROUND:
        raise RuntimeError("view has no isolated foreground (%d px)" % len(xs))
    cx, cy = float(xs.mean()), float(ys.mean())
    span = float(max(xs.max() - xs.min() + 1, ys.max() - ys.min() + 1))
    if span <= 1.0:
        raise RuntimeError("foreground span is degenerate")
    ox, oy = np.meshgrid(np.arange(grid), np.arange(grid))
    sx = cx + ((ox + 0.5) / grid - 0.5) * span
    sy = cy + ((oy + 0.5) / grid - 0.5) * span
    w, h = rgba.shape[1], rgba.shape[0]
    ix = np.clip(np.rint(sx).astype(np.int32), 0, w - 1)
    iy = np.clip(np.rint(sy).astype(np.int32), 0, h - 1)
    return mask[iy, ix], np.clip(rgba[iy, ix, :3], 0.0, 1.0), [round(cx, 3), round(cy, 3), round(span, 3)]


def sheet_cells(path):
    rgba = image_topdown(path)
    w = rgba.shape[1]
    h = rgba.shape[0]
    if w >= h * 5 // 2 and w >= 9:
        cell = w // 3
        return [rgba[:, i * cell:(i + 1) * cell if i < 2 else w] for i in range(3)]
    raise RuntimeError("parity needs a 3-view FRONT/SIDE/BACK turnaround sheet")


def iou(a, b):
    inter = float(np.count_nonzero(a & b))
    union = float(np.count_nonzero(a | b))
    return inter / union if union > 0 else 0.0


def colour_histogram(rgb, mask):
    q = np.clip(rgb, 0.0, 1.0)
    idx = ((q[..., 0] * 7).astype(np.int32) * 64
           + (q[..., 1] * 7).astype(np.int32) * 8
           + (q[..., 2] * 7).astype(np.int32))
    hist = np.bincount(idx[mask].ravel(), minlength=512).astype(np.float64)
    return hist / max(1.0, hist.sum())


def histogram_correlation(a, b):
    if a.std() < 1e-12 or b.std() < 1e-12:
        return 1.0 if np.array_equal(a, b) else 0.0
    return float(np.clip(np.corrcoef(a, b)[0, 1], -1.0, 1.0))


def mesh_objects():
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        raise RuntimeError("candidate GLB has no mesh objects")
    return objs


def mesh_curvature(objects):
    axis_area = 0.0
    total_area = 0.0
    normals = set()
    for obj in objects:
        mesh = obj.data
        mesh.calc_loop_triangles()
        world = obj.matrix_world
        for tri in mesh.loop_triangles:
            a, b, c = [world @ mesh.vertices[i].co for i in tri.vertices]
            n = (b - a).cross(c - a)
            area = 0.5 * n.length
            if area < 1e-10:
                continue
            n.normalize()
            total_area += area
            if max(abs(n.x), abs(n.y), abs(n.z)) > 0.98:
                axis_area += area
            normals.add((round(n.x, 1), round(n.y, 1), round(n.z, 1)))
    axis_ratio = axis_area / total_area if total_area > 1e-10 else 1.0
    return {
        "axis_aligned_face_ratio": round(axis_ratio, 4),
        "distinct_normals": len(normals),
        "curved_area_ratio": round(1.0 - axis_ratio, 4),
        "triangles": sum(len(o.data.loop_triangles) for o in objects),
    }


def flatten_materials():
    """Emission shading keeps render colours identical to the GLB base colours."""
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        nodes = mat.node_tree.nodes
        out = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
        bsdf = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if out is None or bsdf is None:
            continue
        base = bsdf.inputs.get("Base Color")
        if base is None:
            continue
        emission = nodes.new("ShaderNodeEmission")
        if base.is_linked and base.links:
            mat.node_tree.links.new(base.links[0].from_socket, emission.inputs["Color"])
        else:
            emission.inputs["Color"].default_value = base.default_value
        mat.node_tree.links.new(emission.outputs["Emission"], out.inputs["Surface"])


def render_views(objects, out_dir, resolution, bg=(128.0 / 255.0,) * 3):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("ParityWorld")
    scene.world = world
    world.use_nodes = True
    back = world.node_tree.nodes.get("Background")
    if back is not None:
        back.inputs[0].default_value = (bg[0], bg[1], bg[2], 1.0)
        back.inputs[1].default_value = 0.0
    xs = []
    ys = []
    zs = []
    for obj in objects:
        for corner in obj.bound_box:
            v = obj.matrix_world @ Vector(corner)
            xs.append(v.x)
            ys.append(v.y)
            zs.append(v.z)
    lo = Vector((min(xs), min(ys), min(zs)))
    hi = Vector((max(xs), max(ys), max(zs)))
    centre = (lo + hi) * 0.5
    span = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    if span <= 1e-6:
        raise RuntimeError("candidate geometry has zero span")

    camera_data = bpy.data.cameras.new("ParityOrtho")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = span * 1.45
    camera = bpy.data.objects.new("ParityOrtho", camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    engine = None
    for candidate in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            scene.render.engine = candidate
            engine = candidate
            break
        except Exception:
            continue
    if engine is None:
        raise RuntimeError("no usable Blender render engine")
    if engine == "CYCLES":
        scene.cycles.samples = 8
        scene.cycles.device = "CPU"
    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    try:
        scene.view_settings.look = "None"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    flatten_materials()

    directions = {
        "front": (0.0, -1.0, 0.0),
        "side": (1.0, 0.0, 0.0),
        "back": (0.0, 1.0, 0.0),
    }
    frames = {}
    render_dir = os.path.join(out_dir, "renders")
    os.makedirs(render_dir, exist_ok=True)
    for view in VIEWS:
        d = Vector(directions[view])
        camera.location = centre + d * span * 4.0
        camera.rotation_euler = (centre - camera.location).to_track_quat("-Z", "Y").to_euler()
        path = os.path.join(render_dir, view + ".png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        frames[view] = path
    return frames


def write_compare(reference, rendered, path):
    bg = np.array([128.0 / 255.0] * 3, dtype=np.float32)
    canvas = np.tile(bg, (GRID * 2, GRID * 3, 1))
    alpha = np.ones((GRID * 2, GRID * 3, 1), dtype=np.float32)
    canvas = np.concatenate([canvas, alpha], axis=2)
    for col, view in enumerate(VIEWS):
        for row, pair in enumerate((reference, rendered)):
            mask, colour = pair[view]["mask"], pair[view]["colour"]
            tile = canvas[row * GRID:(row + 1) * GRID, col * GRID:(col + 1) * GRID, :3]
            tile[mask] = colour[mask]
    image = bpy.data.images.new("ParityCompare", width=GRID * 3, height=GRID * 2, alpha=True)
    image.pixels.foreach_set(canvas[::-1].ravel())
    image.filepath_raw = os.path.abspath(path)
    image.file_format = "PNG"
    image.save()


def blockout_sidecar(glb_path):
    """v1.42 blueprint/sticker-box builders leave an auditable sidecar signature."""
    parent = os.path.dirname(os.path.abspath(glb_path))
    found = []
    for name in ("blueprint-audit.json", "parts/manifest.json"):
        path = os.path.join(parent, name)
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (ValueError, OSError):
            continue
        builder = str(doc.get("builder", "")).lower()
        if builder in ("blueprint_blender", "character_blueprint_blender",
                       "prop_blueprint_blender") or doc.get("blockout_only") is True:
            found.append({"file": name, "builder": builder or None})
    if "blueprint-blender" in parent.replace("\\", "/").lower():
        found.append({"file": os.path.basename(glb_path), "builder": "blueprint_blender"})
    return found


def run():
    args = argv()
    sheet = take_flag(args, "--sheet")
    crop = take_flag(args, "--crop")
    glb = take_flag(args, "--glb")
    out_dir = take_flag(args, "--out")
    mode = take_flag(args, "--mode") or "character"
    resolution = int(take_flag(args, "--resolution") or "256")
    if not sheet or not glb or not out_dir:
        raise RuntimeError("usage: --sheet PNG --glb GLB --out DIR [--mode character|prop]")
    if mode not in THRESHOLDS:
        raise RuntimeError("unknown parity mode '%s'" % mode)
    for label, path in (("sheet", sheet), ("glb", glb), ("out", out_dir)):
        if path == "/tmp" or path.startswith("/tmp/"):
            raise RuntimeError("%s must not be inside /tmp" % label)
    sheet, glb = os.path.abspath(sheet), os.path.abspath(glb)
    if not os.path.isfile(sheet) or not os.path.isfile(glb):
        raise RuntimeError("sheet or candidate GLB not found")
    os.makedirs(out_dir, exist_ok=True)
    crop_stats = None
    if crop:
        if not os.path.isfile(crop):
            raise RuntimeError("isolated clean crop not found: %s" % crop)
        crop_rgba = image_topdown(crop)
        alpha = crop_rgba[..., 3]
        border = np.concatenate([alpha[0, :], alpha[-1, :], alpha[:, 0], alpha[:, -1]])
        if float(np.max(border)) > 0.02:
            raise RuntimeError("isolated crop has an opaque sheet border")
        if int(np.count_nonzero(alpha >= 0.5)) < MIN_FOREGROUND:
            raise RuntimeError("isolated crop has no alpha-matted subject")
        crop_stats = {"file": os.path.basename(crop),
                      "foreground_pixels": int(np.count_nonzero(alpha >= 0.5))}

    reference = {}
    for view, cell in zip(VIEWS, sheet_cells(sheet)):
        mask, colour, stats = normalise(cell)
        reference[view] = {"mask": mask, "colour": colour, "normalisation": stats}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.import_scene.gltf(filepath=glb)
    except Exception as exc:
        raise RuntimeError("candidate is not a readable GLB: %s" % exc)
    objects = mesh_objects()
    curvature = mesh_curvature(objects)
    frames = render_views(objects, out_dir, resolution)
    rendered = {}
    for view in VIEWS:
        mask, colour, stats = normalise(image_topdown(frames[view]))
        rendered[view] = {"mask": mask, "colour": colour, "normalisation": stats}

    compare = os.path.join(out_dir, "parity_compare.png")
    write_compare(reference, rendered, compare)

    ious = {view: round(iou(reference[view]["mask"], rendered[view]["mask"]), 4) for view in VIEWS}
    correlations = {
        view: round(histogram_correlation(
            colour_histogram(reference[view]["colour"], reference[view]["mask"]),
            colour_histogram(rendered[view]["colour"], rendered[view]["mask"]),
        ), 4)
        for view in VIEWS
    }
    min_iou = THRESHOLDS[mode]
    reasons = []
    for view in ("front", "side"):
        if ious[view] < min_iou:
            reasons.append("SILHOUETTE_IOU_%s: %.4f < %.2f" % (view.upper(), ious[view], min_iou))
    sticker = curvature["axis_aligned_face_ratio"] > STICKER_AXIS_RATIO
    if sticker:
        reasons.append("AXIS_ALIGNED_BOX_GEOMETRY: axis ratio %.4f > %.2f" % (
            curvature["axis_aligned_face_ratio"], STICKER_AXIS_RATIO))
    blockout = blockout_sidecar(glb)
    if blockout:
        reasons.append("BLOCKOUT_BUILDER_DETECTED: %s" % ", ".join(
            "%s=%s" % (e["file"], e["builder"]) for e in blockout))
    mean_corr = sum(correlations.values()) / float(len(correlations))
    if mean_corr < LOW_COLOUR_CORRELATION:
        reasons.append("COLOUR_HISTOGRAM_CORRELATION: %.4f < %.2f" % (mean_corr, LOW_COLOUR_CORRELATION))
    return {
        "schema": "openro-parity/v1",
        "passed": not reasons,
        "mode": mode,
        "reasons": reasons,
        "thresholds": {
            "min_front_iou": min_iou, "min_side_iou": min_iou,
            "max_axis_aligned_face_ratio": STICKER_AXIS_RATIO,
            "min_colour_correlation": LOW_COLOUR_CORRELATION,
        },
        "measurements": {
            "front_iou": ious["front"], "side_iou": ious["side"], "back_iou": ious["back"],
            "colour_correlation": {view: correlations[view] for view in VIEWS},
            "mean_colour_correlation": round(mean_corr, 4),
            "curvature": curvature,
            "curvature_complexity": round(1.0 - curvature["axis_aligned_face_ratio"], 4),
            "blockout_builder_detected": bool(blockout),
            "grid": GRID,
            "resolution": resolution,
            "reference_normalisation": {view: reference[view]["normalisation"] for view in VIEWS},
            "render_normalisation": {view: rendered[view]["normalisation"] for view in VIEWS},
        },
        "inputs": {"reference": os.path.basename(sheet), "crop": crop_stats,
                   "glb": os.path.basename(glb)},
        "blockout_evidence": blockout,
        "compare": "parity_compare.png",
        "renderer": bpy.context.scene.render.engine,
    }


def main():
    try:
        result = run()
    except Exception as exc:
        result = {
            "schema": "openro-parity/v1", "passed": False,
            "reasons": ["PARITY_ERROR: %s" % exc], "measurements": {},
        }
    print("PARITY_JSON:" + json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
