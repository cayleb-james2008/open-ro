"""Removes the buried faces of a static model before export (2026-12-10, performance): a model built from closed blocks
(frames, plates, beams, steps) has faces that sit entirely inside another block (the bottom of a plate sunk in the roof
slab, the back of a frame inside the wall, the end of a beam in the gable). Nobody ever sees them, but they cost
triangles and room in the paint UV.

A face is buried when every sample point on it (the center and the corners pulled 15 % toward the center, a little off
the face along its normal) is inside the volume of another loose piece of the same object (inside = an odd number of
crossings along a ray). Faces only partly buried stay. The pieces stay where they are; their hidden sides become open,
which nobody sees.

Usage: import buried; buried.remove(obj)  (after building, before the UV and the export)
"""
import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

RAY = Vector((0.31, 0.27, 0.91)).normalized()     # a skewed ray direction (never along an edge of a box)


def _pieces(bm):
    """Loose pieces as lists of faces."""
    seen, out = set(), []
    for f0 in bm.faces:
        if f0 in seen:
            continue
        st, fs = [f0], []
        while st:
            f = st.pop()
            if f in seen:
                continue
            seen.add(f)
            fs.append(f)
            for e in f.edges:
                st += [g for g in e.link_faces if g not in seen]
        out.append(fs)
    return out


def _inside(bvh, p):
    n, o = 0, p.copy()
    for _ in range(64):
        hit = bvh.ray_cast(o, RAY, 100.0)
        if hit[0] is None:
            break
        n += 1
        o = hit[0] + RAY * 1e-4
    return n % 2 == 1


def remove(obj, margin=0.004):
    """Deletes obj's buried faces; returns how many."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    pieces = _pieces(bm)
    info = []
    for fs in pieces:
        vs = list({v for f in fs for v in f.verts})
        bvh = BVHTree.FromPolygons([v.co for v in vs], [[vs.index(v) for v in f.verts] for f in fs]) \
            if len(vs) < 4000 else None
        lo = Vector([min(v.co[i] for v in vs) for i in range(3)])
        hi = Vector([max(v.co[i] for v in vs) for i in range(3)])
        info.append((bvh, lo, hi))
    owner = {}
    for k, fs in enumerate(pieces):
        for f in fs:
            owner[f] = k
    dead = []
    for f in bm.faces:
        c = f.calc_center_median()
        pts = [c] + [c.lerp(v.co, 0.85) for v in f.verts]
        pts = [p + f.normal * margin for p in pts]
        cands = [k for k, (bvh, lo, hi) in enumerate(info) if k != owner[f] and bvh is not None
                 and all(lo[i] - 1e-3 <= c[i] <= hi[i] + 1e-3 for i in range(3))]
        if not cands:
            continue
        if all(any(_inside(info[k][0], p) for k in cands
                   if all(info[k][1][i] <= p[i] <= info[k][2][i] for i in range(3))) for p in pts):
            dead.append(f)
    bmesh.ops.delete(bm, geom=dead, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    me.update()
    print(f"[game:Blender] {obj.name}: {len(dead)} buried faces removed", flush=True)
    return len(dead)
