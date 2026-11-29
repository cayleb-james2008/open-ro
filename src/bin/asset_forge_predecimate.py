"""OpenRO v1.45.0 - local predecimate + real orientation alignment.

Runs in the verified venv python BEFORE UV unwrap / texture paint. Removes
floaters, repairs normals, and reduces the raw Hunyuan3D mesh to ~24k tris so
paint never has to inpaint on a 600k-triangle mesh. Then it verifies the
canonical view convention (front camera -Z, side camera +X, ground Y=0)
against the three matted reference panels and rotates the mesh to the best
yaw. No external service, no Blender startup, no fabricated verdict.

Emits one structured PREDECIMATE_JSON line and writes an alignment JSON file.
"""

import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

SCHEMA = "openro-mv-predecimate/v1"
VIEWS = ("front", "left", "back")
CANVAS = 128
FILL = 0.85
YAWS = (0, 90, 180, 270)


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
    print("PREDECIMATE_JSON:" + json.dumps(result, sort_keys=True))


def load_mesh(path):
    import trimesh
    obj = trimesh.load(path, force=None)
    if isinstance(obj, trimesh.Scene):
        obj = obj.dump(concatenate=True)
    if not isinstance(obj, trimesh.Trimesh):
        raise RuntimeError("input is not a triangle mesh: %s" % path)
    return obj


def clean_mesh(mesh):
    import trimesh
    before = [len(mesh.faces), len(mesh.vertices)]
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.update_faces(mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    mesh.fix_normals()
    components = mesh.split(only_watertight=False)
    if not components:
        raise RuntimeError("mesh has no connected components after cleanup")
    components.sort(key=lambda m: len(m.faces), reverse=True)
    keep = components[0]
    removed = sum(len(m.faces) for m in components[1:])
    mesh = keep
    mesh.remove_unreferenced_vertices()
    mesh.fix_normals()
    return mesh, before, removed


def decimate_mesh(mesh, target):
    if len(mesh.faces) <= target:
        return mesh, 0
    try:
        out = mesh.simplify_quadric_decimation(face_count=int(target))
    except Exception:
        import pymeshlab
        import tempfile
        scratch = os.environ.get("OPENRO_PREDECIMATE_TMP") or os.path.expanduser(
            "~/Work/scratch/predecimate-tmp")
        scratch = os.path.abspath(scratch)
        os.makedirs(scratch, exist_ok=True)
        src = os.path.join(scratch, "in.obj")
        dst = os.path.join(scratch, "out.obj")
        mesh.export(src)
        ms = pymeshlab.MeshSet()
        ms.load_new_mesh(src)
        ms.meshing_decimation_quadric_edge_collapse(targetfacenum=int(target))
        ms.save_current_mesh(dst)
        out = load_mesh(dst)
    return out, 1


def rotate_y(verts, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    out = verts.copy()
    out[:, 0] = verts[:, 0] * c + verts[:, 2] * s
    out[:, 2] = -verts[:, 0] * s + verts[:, 2] * c
    return out


def normalise_mask(mask, canvas=CANVAS, fill=FILL):
    ys, xs = np.nonzero(mask)
    if len(xs) < 8:
        raise RuntimeError("reference panel has no foreground for alignment")
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    bw, bh = x1 - x0, y1 - y0
    scale = (canvas * fill) / max(bw, bh)
    nw = max(1, int(round(bw * scale)))
    nh = max(1, int(round(bh * scale)))
    ox, oy = (canvas - nw) // 2, (canvas - nh) // 2
    small = Image.fromarray((mask[y0:y1, x0:x1] * 255).astype(np.uint8)).resize(
        (nw, nh), resample=Image.NEAREST)
    out = np.zeros((canvas, canvas), dtype=bool)
    out[oy:oy + nh, ox:ox + nw] = np.asarray(small) > 127
    return out


def iou(a, b):
    inter = int(np.count_nonzero(a & b))
    union = int(np.count_nonzero(a | b))
    return inter / union if union else 0.0


def projected_mask(verts, faces, view, canvas=CANVAS, fill=FILL):
    # Parity convention in glTF/Y-up: front camera at +Z looking -Z,
    # side camera at +X looking -X, back camera at -Z looking +Z.
    if view == "front":
        u, v = verts[:, 0], verts[:, 1]
    elif view == "left":
        u, v = -verts[:, 2], verts[:, 1]
    else:
        u, v = -verts[:, 0], verts[:, 1]
    u_span = max(float(np.ptp(u)), 1e-9)
    v_span = max(float(np.ptp(v)), 1e-9)
    scale = (canvas * fill) / max(u_span, v_span)
    px = (u - float(u.min())) * scale + (canvas - u_span * scale) / 2.0
    py = (float(v.max()) - v) * scale + (canvas - v_span * scale) / 2.0
    img = Image.new("L", (canvas, canvas), 0)
    draw = ImageDraw.Draw(img)
    stride = max(1, len(faces) // 4000)
    for tri in faces[::stride]:
        draw.polygon([(float(px[i]), float(py[i])) for i in tri], fill=255)
    return np.asarray(img) > 127


def main():
    result = {"status": "error", "error": None}
    started = time.perf_counter()
    try:
        import trimesh  # noqa: F401
        args = argv()
        src = take_flag(args, "--in")
        out = take_flag(args, "--out")
        views_dir = take_flag(args, "--views")
        alignment_out = take_flag(args, "--alignment-out")
        target = int(take_flag(args, "--target-tris") or "24000")
        if not src or not os.path.isfile(src):
            raise RuntimeError("predecimate needs an existing --in GLB")
        if not out or not views_dir or not os.path.isdir(views_dir):
            raise RuntimeError("predecimate needs --out and --views")
        refs = {}
        for view in VIEWS:
            path = os.path.join(views_dir, view + ".png")
            if not os.path.isfile(path):
                raise RuntimeError("missing %s panel for alignment: %s" % (view, path))
            with Image.open(path) as im:
                alpha = np.asarray(im.convert("RGBA"))[..., 3]
            refs[view] = normalise_mask(alpha >= 128)

        mesh, before, floaters = clean_mesh(load_mesh(src))
        mesh, simplifier = decimate_mesh(mesh, target)
        verts = np.asarray(mesh.vertices, dtype=np.float64)
        faces = np.asarray(mesh.faces, dtype=np.int64)
        scored = []
        for yaw in YAWS:
            rotated = rotate_y(verts, yaw)
            ious = {view: round(iou(projected_mask(rotated, faces, view), refs[view]), 4)
                    for view in VIEWS}
            scored.append({"yaw_deg": yaw, "ious": ious,
                           "mean_iou": round(sum(ious.values()) / 3.0, 4)})
        best = max(scored, key=lambda row: row["mean_iou"])
        verts = rotate_y(verts, best["yaw_deg"])
        # Ground the mesh on Y=0 in glTF coordinates before paint/parity.
        verts[:, 1] -= float(np.min(verts[:, 1]))
        mesh.vertices = verts
        mesh.remove_unreferenced_vertices()
        mesh.fix_normals()
        # Quadric collapse can leave tiny boundary loops. Close them here,
        # before paint, so Blender's --require-manifold gate never fails late.
        mesh.fill_holes()
        from collections import Counter
        counts = Counter(tuple(sorted(edge)) for edge in mesh.edges).values()
        boundary = sum(1 for count in counts if count == 1)
        overconnected = sum(1 for count in counts if count > 2)
        if boundary:
            raise RuntimeError("predecimate left %d boundary edges" % boundary)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        mesh.export(out)

        # Y=0 ground in glTF coordinates, verified on the exported vertices.
        ground = float(np.min(np.asarray(mesh.vertices)[:, 1]))
        alignment = {
            "schema": "openro-orientation-alignment/v1",
            "status": "ok",
            "front_view_direction": "-Z",
            "side_view_axis": "+X",
            "ground": "Y=0",
            "ground_min_y": round(ground, 6),
            "ground_aligned": abs(ground) < 1e-4,
            "chosen_yaw_deg": best["yaw_deg"],
            "candidates": scored,
            "ious": best["ious"],
            "mean_iou": best["mean_iou"],
            "matched_against": list(VIEWS),
            "verified_before_parity": True,
        }
        if alignment_out:
            os.makedirs(os.path.dirname(os.path.abspath(alignment_out)), exist_ok=True)
            with open(alignment_out, "w", encoding="utf-8") as fh:
                json.dump(alignment, fh, indent=2, sort_keys=True)
        result.update({"status": "ok", "overconnected_edges": overconnected,
                       "triangles_before": before[0],
                       "vertices_before": before[1], "triangles_after": int(len(mesh.faces)),
                       "floaters_removed_faces": floaters, "simplifier": simplifier,
                       "target_triangles": target, "alignment": alignment,
                       "duration_ms": int((time.perf_counter() - started) * 1000),
                       "output": out})
    except Exception as exc:
        result["error"] = str(exc)
    emit(result)
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
