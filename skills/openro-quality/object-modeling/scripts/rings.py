"""Ring-by-ring ("floors") modeling for Blender bmesh: stacked vertex rings with sharp corners or a single straight
chamfer, recesses with straight walls, steps between rings with different vertex counts, a final toy bend and a mesh
check.

Usage:  import rings as R;  bm = bmesh.new();  r0 = R.ring(bm, 0.0, 0.6);  r1 = R.ring(bm, 0.85, 0.5);  R.bridge(bm, r0, r1)
Rings start at the (-x, -y) corner and run counter-clockwise seen from above; front = -Y; base at z = 0.
"""
import math

import bmesh
from mathutils import Matrix, Vector

CORNERS = [Vector((-1, -1)), Vector((1, -1)), Vector((1, 1)), Vector((-1, 1))]


def ring(bm, z, width, depth=None, chamfer=0.0, center=(0.0, 0.0)):
    """Rectangle at height z. chamfer = 0: 4 sharp corners; chamfer > 0: each corner cut straight (8 vertices, one
    segment, never a rounded bevel)."""
    hx, hy = width / 2, (depth if depth is not None else width) / 2
    cx, cy = center
    if chamfer <= 0:
        pts = [(c.x * hx, c.y * hy) for c in CORNERS]
    else:
        c = chamfer
        pts = [(-hx + c, -hy), (hx - c, -hy), (hx, -hy + c), (hx, hy - c),
               (hx - c, hy), (-hx + c, hy), (-hx, hy - c), (-hx, -hy + c)]
    return [bm.verts.new((cx + x, cy + y, z)) for x, y in pts]


def polygon(bm, z, radius, sides, turn=0.0, center=(0.0, 0.0)):
    """Regular ring with n sides (turn in degrees; 0 = first vertex toward -Y). Round parts use 6 to 10 sides, never
    smooth."""
    cx, cy = center
    return [bm.verts.new((cx + radius * math.sin(math.radians(turn) + 2 * math.pi * k / sides),
                          cy - radius * math.cos(math.radians(turn) + 2 * math.pi * k / sides), z)) for k in range(sides)]


def bridge(bm, A, B):
    """Wall between two rings with the same count (A below, B above). Returns the faces."""
    n = len(A)
    assert n == len(B), f"rings with different counts ({n} and {len(B)}): use step()"
    return [bm.faces.new((A[k], A[(k + 1) % n], B[(k + 1) % n], B[k])) for k in range(n)]


def stack(bm, profile, default_chamfer=0.0, cap=True):
    """profile = list of (z, width[, chamfer[, depth]]). One ring per floor, bridged and capped at both ends.
    Two floors at the same z with different widths = a flat 90-degree step (a ledge). Returns the list of rings."""
    rings = []
    for p in profile:
        z, w = p[0], p[1]
        c = p[2] if len(p) > 2 else default_chamfer
        d = p[3] if len(p) > 3 else None
        rings.append(ring(bm, z, w, d, c))
    for X, Y in zip(rings[:-1], rings[1:]):
        if len(X) == len(Y):
            bridge(bm, X, Y)
        else:
            step(bm, X, Y)
    if cap:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    return rings


def step(bm, A, B):
    """Stitches two convex rings with different counts (e.g. 4 sharp corners -> 8 chamfered). Triangles by angle around
    the center, merged into quads where possible. Works as a flat ledge (same z) or a sloped transition."""
    c = sum((v.co for v in A), Vector()) / len(A)

    def angle(v):
        return math.atan2(v.co.y - c.y, v.co.x - c.x)

    a0 = angle(A[0])

    def rel(v):
        return (angle(v) - a0) % (2 * math.pi)

    j0 = min(range(len(B)), key=lambda j: min(rel(B[j]), 2 * math.pi - rel(B[j])))
    Bs = B[j0:] + B[:j0]
    i = j = 0
    new = []
    while i < len(A) or j < len(Bs):
        ai, aj = A[i % len(A)], A[(i + 1) % len(A)]
        bi, bj = Bs[j % len(Bs)], Bs[(j + 1) % len(Bs)]
        ra = rel(aj) if i + 1 < len(A) else 2 * math.pi
        rb = rel(bj) if j + 1 < len(Bs) else 2 * math.pi
        if j >= len(Bs) or (i < len(A) and ra <= rb):
            new.append(bm.faces.new((ai, aj, bi)))
            i += 1
        else:
            new.append(bm.faces.new((ai, bj, bi)))
            j += 1
    bmesh.ops.join_triangles(bm, faces=new, angle_face_threshold=math.radians(1), angle_shape_threshold=math.radians(180))
    return new


def side_faces(bm, z0, z1, normal, tol=0.3):
    """Faces whose normal points to `normal` (e.g. (0, -1, 0) = front) between z0 and z1.
    Pick every column before cutting recesses: the walls of a recess face sideways and would be picked up."""
    bm.normal_update()
    n = Vector(normal).normalized()
    return [f for f in bm.faces if f.normal.dot(n) > 1 - tol and
            min(v.co.z for v in f.verts) >= z0 - 1e-4 and max(v.co.z for v in f.verts) <= z1 + 1e-4]


def recess(bm, faces, side, depth, bottom=0.0, top=0.0):
    """Panel / window as a RECESS in a column of upright faces on the same side (one face, or several stacked on a curved
    wall): flat frame with the given margins, straight walls going in (horizontal) and a flat back. Never a ramp.
    bottom/top = 0: the recess touches that edge and the neighbor face (e.g. a lid ledge) becomes its ceiling/floor.
    No floor may sit inside the bottom/top frame band nor exactly on the recess edge.
    Returns the back faces (to swap material: glass, darker wood...)."""
    faces = list(faces)
    n = sum((f.normal for f in faces), Vector())
    n.z = 0
    n.normalize()
    right = Vector((0, 0, 1)).cross(n)
    rows = {}
    for v in {v for f in faces for v in f.verts}:
        rows.setdefault(round(v.co.z, 5), []).append(v)
    zs = sorted(rows)
    L = [min(rows[z], key=lambda v: v.co.dot(right)) for z in zs]
    Rr = [max(rows[z], key=lambda v: v.co.dot(right)) for z in zs]
    zb, zt = zs[0] + bottom, zs[-1] - top
    middle = [k for k, z in enumerate(zs) if zb + 1e-4 < z < zt - 1e-4]
    assert all(not (zs[0] + 1e-4 < z <= zb + 1e-4 or zt - 1e-4 <= z < zs[-1] - 1e-4) for z in zs), \
        "a floor sits inside the frame or on the recess edge: change the profile or the margins"

    def on_edge(C, z):
        for a, b in zip(C[:-1], C[1:]):
            if a.co.z - 1e-6 <= z <= b.co.z + 1e-6:
                return a.co.lerp(b.co, (z - a.co.z) / (b.co.z - a.co.z) if b.co.z > a.co.z else 0)

    def inner(z):
        e, d = on_edge(L, z), on_edge(Rr, z)
        u = (d - e).normalized()
        return bm.verts.new(e + u * side), bm.verts.new(d - u * side)

    heights = [zb] + [zs[k] for k in middle] + [zt]
    IL, IR = zip(*[inner(z) for z in heights])
    FL = [bm.verts.new(v.co - n * depth) for v in IL]
    FR = [bm.verts.new(v.co - n * depth) for v in IR]
    mat = faces[0].material_index
    bmesh.ops.delete(bm, geom=faces, context="FACES")      # the inner edges of the column go away too
    new, back = [], []
    outer = [0] + middle + [len(zs) - 1]                   # outer floor matching each inner floor (ends = corners)
    for k in range(len(heights) - 1):
        a, b = outer[k], outer[k + 1]
        new.append(bm.faces.new([L[a], IL[k], IL[k + 1]] + [L[i] for i in range(b, a, -1)]))
        new.append(bm.faces.new([Rr[i] for i in range(a, b + 1)] + [IR[k + 1], IR[k]]))
        new.append(bm.faces.new((IL[k], FL[k], FL[k + 1], IL[k + 1])))
        new.append(bm.faces.new((IR[k], IR[k + 1], FR[k + 1], FR[k])))
        back.append(bm.faces.new((FL[k], FR[k], FR[k + 1], FL[k + 1])))
    for j, (Lo, Ro, i) in enumerate(((L[0], Rr[0], 0), (L[-1], Rr[-1], -1))):
        path = [IL[i], FL[i], FR[i], IR[i]]
        if (bottom if j == 0 else top) > 0:
            new.append(bm.faces.new((Lo, Ro, IR[i], IL[i]) if j == 0 else (Ro, Lo, IL[i], IR[i])))
            new.append(bm.faces.new(path))
        else:
            _insert(bm, Lo, Ro, path)
    for f in new + back:
        f.material_index = mat
    return back


def _insert(bm, a, b, path):
    """Puts the path vertices (from a to b) into the neighbor face that owns edge a-b."""
    e = next((e for e in a.link_edges if e.other_vert(a) is b), None)
    if e is None or not e.link_faces:
        bm.faces.new([a] + path + [b])
        return
    f = e.link_faces[0]
    vs = list(f.verts)
    i, j = vs.index(a), vs.index(b)
    if (i + 1) % len(vs) == j:
        verts = vs[:i + 1] + path + vs[i + 1:]
    else:
        verts = vs[:j + 1] + list(reversed(path)) + vs[j + 1:]
    m = f.material_index
    bm.faces.remove(f)
    bm.faces.new(verts).material_index = m
    if not e.link_faces:
        bm.edges.remove(e)                    # the old a-b edge would be left dangling


def rotate(bm, verts, degrees, axis="X", center=(0.0, 0.0, 0.0)):
    """Rotates vertices (e.g. a block built upright and laid down afterwards: slat, arm, rail). Cut recesses BEFORE
    rotating: recess() only works on upright faces (floors along z)."""
    bmesh.ops.rotate(bm, verts=list(verts), cent=Vector(center), matrix=Matrix.Rotation(math.radians(degrees), 3, axis))


def move(bm, verts, delta):
    """Translates vertices (place a block built around the origin)."""
    bmesh.ops.translate(bm, verts=list(verts), vec=Vector(delta))


def bend(bm, z0, z1, dx=0.0, dy=0.0):
    """The toy "crooked" look: shifts everything above z0, growing up to z1 (dx along sin^2, dy along an arc that comes
    back). Apply at the end, after the recesses. Small values: 2 to 3 % of the height."""
    for v in bm.verts:
        if v.co.z > z0:
            t = min(1.0, (v.co.z - z0) / (z1 - z0))
            v.co.x += dx * math.sin(math.pi * 0.5 * t) ** 2
            v.co.y += dy * math.sin(math.pi * t)


def close(bm):
    """Welds duplicate vertices and recalculates normals. Call before bending and before turning into a mesh."""
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def check(bm):
    """Closed mesh with no extra vertex: open edges, non-manifold vertices and vertices in a straight line with their
    two neighbors. The goal is open 0, non_manifold 0, extra 0."""
    open_edges = sum(1 for e in bm.edges if len(e.link_faces) < 2)
    non_manifold = sum(1 for v in bm.verts if not v.is_manifold)
    extra = 0
    for v in bm.verts:
        if len(v.link_edges) == 2:
            a, b = (e.other_vert(v).co - v.co for e in v.link_edges)
            if a.length > 1e-6 and b.length > 1e-6 and a.normalized().dot(b.normalized()) < -0.999:
                extra += 1
    r = {"vertices": len(bm.verts), "faces": len(bm.faces), "open": open_edges, "non_manifold": non_manifold,
         "extra": extra}
    print("[rings]", r)
    return r
