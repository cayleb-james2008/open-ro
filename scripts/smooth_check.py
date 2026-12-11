#!/usr/bin/env python3
"""Check an exported smooth model the way Studio will see it: re-import the FBX into an empty
Blender scene and measure it. Run inside Blender (or with the `bpy` module):

  python3 scripts/smooth_check.py MODEL.fbx --views VIEWS_DIR --studs 5
  blender -b --factory-startup -P scripts/smooth_check.py -- MODEL.fbx --views VIEWS_DIR

Checks (each failure is one line in "problems"):
  triangles     at most --max-tris (default 10,000, Open-Ro's per-MeshPart cap)
  height        within 10% of --studs (at --meters-per-stud, 0.28 by default)
  ground        the lowest point is on the ground (z = 0), so it doesn't float or sink
  texture       a colour texture is embedded and at most 1024 px on a side
  closed        no open edges (holes) and at most --max-nonmanifold non-manifold edges
  parts         at most --max-pieces connected pieces (1 + the rebuilt parts): no floaters
  uv            every UV inside 0..1, so the texture never wraps
  silhouette    front and side silhouettes match the sheet (IoU >= --min-front / --min-side)

Prints one JSON line: {"pass", "problems", "measures"}; exit 0 on pass, 3 on fail.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
METERS_PER_STUD = 0.28


def _args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("model")
    p.add_argument("--views", required=True, help="folder with masks.npz from smooth_forge.py views")
    p.add_argument("--studs", type=float, default=5.0)
    p.add_argument("--meters-per-stud", type=float, default=METERS_PER_STUD)
    p.add_argument("--max-tris", type=int, default=10000)
    p.add_argument("--max-pieces", type=int, default=1, help="1 + the number of rebuilt parts")
    p.add_argument("--max-texture", type=int, default=1024)
    p.add_argument("--max-nonmanifold", type=int, default=0)
    p.add_argument("--min-front", type=float, default=0.85)
    p.add_argument("--min-side", type=float, default=0.80)
    p.add_argument("--out")
    a = p.parse_args(argv if argv is not None else _args())

    import bpy
    import bmesh
    import numpy as np

    sys.path.insert(0, str(HERE))
    from smooth_lib import iou, resize_mask, silhouette

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(Path(a.model).resolve()))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    problems, m = [], {}
    if not objs:
        problems.append("model: no mesh in the file")
        return _done(a, problems, m)
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    for o in objs:
        me = o.evaluated_get(dg).to_mesh()
        me.transform(o.matrix_world)
        bm.from_mesh(me)
        o.evaluated_get(dg).to_mesh_clear()
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    P = np.array([v.co[:] for v in bm.verts])
    bm.verts.index_update()
    T = np.array([[v.index for v in f.verts] for f in bm.faces])
    m["triangles"] = len(T)
    if m["triangles"] > a.max_tris:
        problems.append(f"triangles: {m['triangles']} > {a.max_tris}")
    lo, hi = P.min(0), P.max(0)
    m["height_studs"] = round(float(hi[2] - lo[2]) / a.meters_per_stud, 2)
    if abs(m["height_studs"] - a.studs) > 0.1 * a.studs:
        problems.append(f"height: {m['height_studs']} studs, wanted {a.studs}")
    m["lowest_z"] = round(float(lo[2]), 4)
    if abs(lo[2]) > 0.01:
        problems.append(f"ground: lowest point at z={m['lowest_z']} m, not 0")
    m["open_edges"] = sum(1 for e in bm.edges if e.is_boundary)
    m["nonmanifold_edges"] = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
    if m["open_edges"]:
        problems.append(f"closed: {m['open_edges']} open edges (holes)")
    if m["nonmanifold_edges"] > a.max_nonmanifold:
        problems.append(f"closed: {m['nonmanifold_edges']} non-manifold edges")
    # connected pieces
    par = np.arange(len(P))

    def root(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for t in T:
        a0 = root(t[0])
        for j in t[1:]:
            b0 = root(j)
            if a0 != b0:
                par[b0] = a0
    m["parts"] = len({root(i) for i in range(len(P))})
    if m["parts"] > a.max_pieces:
        problems.append(f"parts: {m['parts']} separate pieces, wanted at most {a.max_pieces} (floaters?)")
    uv_layer = bm.loops.layers.uv.active
    if uv_layer is None:
        problems.append("uv: no UV map")
    else:
        uv = np.array([l[uv_layer].uv[:] for f in bm.faces for l in f.loops])
        m["uv_range"] = [round(float(uv.min()), 4), round(float(uv.max()), 4)]
        if uv.min() < -1e-4 or uv.max() > 1 + 1e-4:
            problems.append(f"uv: outside 0..1 ({m['uv_range']})")
    bm.free()
    imgs = [i for i in bpy.data.images if i.size[0] > 0]
    if not imgs:
        problems.append("texture: no embedded colour texture")
    else:
        m["texture_px"] = max(max(i.size) for i in imgs)
        if m["texture_px"] > a.max_texture:
            problems.append(f"texture: {m['texture_px']} px > {a.max_texture}")
    masks = dict(np.load(Path(a.views) / "masks.npz"))
    for v, floor in (("front", a.min_front), ("side", a.min_side)):
        if v not in masks:
            continue
        H = 256
        W = max(8, round(H * masks[v].shape[1] / masks[v].shape[0]))
        s = iou(silhouette(P, T, v, W, H), resize_mask(masks[v], W, H))
        m[f"iou_{v}"] = round(s, 3)
        if s < floor:
            problems.append(f"silhouette: {v} IoU {s:.3f} < {floor}")
    return _done(a, problems, m)


def _done(a, problems, m) -> int:
    rep = {"pass": not problems, "problems": problems, "measures": m, "model": str(a.model)}
    if a.out:
        Path(a.out).write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))
    return 0 if not problems else 3


if __name__ == "__main__":
    sys.exit(main())
