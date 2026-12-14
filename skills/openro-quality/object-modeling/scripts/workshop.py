"""Toy detail workshop (on top of rings.py): box with a straight chamfer and a turn, lathe by floors, curved tube, roof
with one tile at a time, planks, loose stones, bar between two points, bush. Everything goes into ONE bmesh, with a
material per face and a seeded random (each crooked detail is the same on every run).

Buildings (the street-lamp method applied to a whole house):
- profile(vs, floors): walls by floors (plinth, waist, a mouth that opens). Build walls, posts, windows and doors straight
  and deform them together: it slices the mesh at each floor and scales x/y, so every detail follows the wall belly;
- bend_roof(vs, ..., segments=(3, 2)): concave roof slopes (sag), a ridge that dips in the middle (saddle) and ends that
  curl up, read at a few nodes and straight between them;
- plate_roof(...): the roof as one bent slab per slope with a few loose plates sunk into it and 2-3 ridge caps;
- lean(vs, ...): the whole building leans at the end (2 to 3 % of the height).

Usage:  w = Workshop(MATS, seed=3);  w.box((0, 0, 0.5), (0.4, 0.3, 1.0), "Wood", chamfer=0.03, rot=(0, 0, 5))
        ...;  w.build("Lamp_Post", "My Lamp", pos=(2.6, 0, 0))
MATS = [("Wood", "#F8A658"), ("DarkWood", "#B36D45"), ...]: (name, hex). Defaults used by some helpers: "Sage" (bush),
"Flower" (bush flowers), "DarkWood" (roof eave): include them in MATS or pass the material explicitly.
"""
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rings as R  # noqa: E402


def srgb(hexcolor):
    """'#RRGGBB' -> linear RGB (what Blender stores)."""
    h = hexcolor.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def material(name, hexcolor, roughness=0.6, metal=0.0, emission=0.0):
    """Flat-color Principled material (game engines import the base color). Reuses the material if it exists."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    c = srgb(hexcolor)
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Metallic"].default_value = metal
    if emission > 0:
        b.inputs["Emission Color"].default_value = (*c, 1)
        b.inputs["Emission Strength"].default_value = emission
    m.diffuse_color = (*c, 1)
    return m


def _rot(rot):
    return Euler([math.radians(g) for g in rot], "XYZ").to_matrix()


class Workshop:
    def __init__(self, mats, seed=1):
        self.bm = bmesh.new()
        self.mats = list(mats)
        self.index = {n: k for k, (n, _) in enumerate(mats)}
        self.rng = random.Random(seed)

    # ---- basics ----
    def mark(self):
        return set(self.bm.verts), set(self.bm.faces)

    def since(self, m):
        return set(self.bm.verts) - m[0], set(self.bm.faces) - m[1]

    def paint(self, faces, mat):
        for f in faces:
            f.material_index = self.index[mat]

    def rand(self, a, b):
        return self.rng.uniform(a, b)

    def move(self, vs, rot=(0, 0, 0), pos=(0, 0, 0)):
        """Rotates (XYZ degrees, around the origin) and translates a group of vertices."""
        Rm, p = _rot(rot), Vector(pos)
        for v in vs:
            v.co = Rm @ v.co + p
        return vs

    def lean(self, vs, z0, z1, dx=0.0, dy=0.0):
        """Leans everything above z0 (dx grows along sin^2, dy makes an arc that comes back). Buildings: 2 to 3 %."""
        for v in vs:
            if v.co.z > z0:
                t = min(1.0, (v.co.z - z0) / (z1 - z0))
                v.co.x += dx * math.sin(math.pi * 0.5 * t) ** 2
                v.co.y += dy * math.sin(math.pi * t)
        return vs

    def slice(self, vs, zs):
        """Slices the pieces of the group with z planes (bisect), so a later deformation has where to bend.
        Returns the group with the new vertices."""
        vs = set(vs)
        for z in zs:
            faces = [f for f in self.bm.faces if all(v in vs for v in f.verts)]
            if not faces:
                continue
            edges = {e for f in faces for e in f.edges}
            r = bmesh.ops.bisect_plane(self.bm, geom=list(vs) + list(edges) + faces, dist=1e-5,
                                       plane_co=(0, 0, z), plane_no=(0, 0, 1))
            vs |= {g for g in r["geom_cut"] if isinstance(g, bmesh.types.BMVert)}
        return vs

    def profile(self, vs, floors, center=(0.0, 0.0)):
        """Walls by floors, like the lamp-post shaft: floors = [(z, factor_x, factor_y)], bottom to top (e.g. plinth
        1.0, waist 0.975, mouth 1.04). Slices the group at each floor and scales x/y around the center with the
        interpolated factor; below the first and above the last the end factor applies. Build walls, posts, windows
        and doors straight and pass everything together: the details follow the wall belly."""
        vs = self.slice(vs, [z for z, _, _ in floors[1:-1]] + [floors[0][0], floors[-1][0]])
        zs = [a[0] for a in floors]
        cx, cy = center
        for v in vs:
            z = v.co.z
            if z <= zs[0]:
                fx, fy = floors[0][1:]
            elif z >= zs[-1]:
                fx, fy = floors[-1][1:]
            else:
                k = max(i for i in range(len(zs) - 1) if zs[i] <= z)
                t = (z - zs[k]) / (zs[k + 1] - zs[k])
                fx = floors[k][1] + t * (floors[k + 1][1] - floors[k][1])
                fy = floors[k][2] + t * (floors[k + 1][2] - floors[k][2])
            v.co.x = cx + (v.co.x - cx) * fx
            v.co.y = cy + (v.co.y - cy) * fy
        return vs

    def bend_roof(self, vs, length, half_width, sag=0.0, saddle=0.0, curl=0.0, z0=None, ramp=0.6, center=(0.0, 0.0),
                  segments=None):
        """A drawn roof, not a ruler one (ridge along x, eaves at y = +-half_width): sag = each slope concave (dips in the
        middle of the slope); saddle = the ridge dips in the middle of its length; curl = the ridge ends rise.
        z0: below z0 nothing moves, and between z0 and z0 + ramp the bend fades in (gables, chimneys and dormers follow
        the roof without coming off the wall).
        segments = (along the ridge, down the slope), e.g. (3, 2): the bend is read only at those nodes and is straight
        between them, so the roof is a few big bent rectangles (plate_roof) and every piece bent with the same segments
        (wall tops, gable, plates, ridge, trims) follows the same polyline. None: the smooth bend (needs many vertices)."""
        L2, W = length / 2, half_width
        cx, cy = center

        def f(x, u):
            return -sag * math.sin(math.pi * u) - saddle * (1 - min(1.0, x * x)) * (1 - u) + curl * min(1.0, abs(x)) ** 3

        for v in vs:
            p = 1.0 if z0 is None else max(0.0, min(1.0, (v.co.z - z0) / ramp))
            if p <= 0:
                continue
            x, u = (v.co.x - cx) / L2, min(1.0, abs(v.co.y - cy) / W)
            if segments is None:
                v.co.z += p * f(x, u)
                continue
            nx, nu = segments
            gx = (max(-1.0, min(1.0, x)) + 1) * nx / 2
            gu = u * nu
            i, j = min(int(gx), nx - 1), min(int(gu), nu - 1)
            fx, fu = gx - i, gu - j
            X0, X1 = -1 + 2 * i / nx, -1 + 2 * (i + 1) / nx
            U0, U1 = j / nu, (j + 1) / nu
            v.co.z += p * ((1 - fx) * (1 - fu) * f(X0, U0) + fx * (1 - fu) * f(X1, U0)
                           + (1 - fx) * fu * f(X0, U1) + fx * fu * f(X1, U1))
        return vs

    # ---- pieces ----
    def box(self, center, size, mat, chamfer=0.0, rot=(0, 0, 0), taper=1.0, segments=1):
        """Block (x, y, z) with a straight chamfer on the z edges; taper < 1 narrows the top (trapezoid).
        segments > 1: long piece along x (beam, slab, fascia) built as rings along x, chamfer on the long edges, so it
        follows bends and leans without cutting through its surroundings."""
        sx, sy, sz = size
        m = self.mark()
        if segments > 1:
            c = min(chamfer, sz / 2 - 1e-3, sy / 2 - 1e-3) if chamfer > 0 else 0.0
            R.stack(self.bm, [(-sx / 2 + k * sx / segments, sz, c, sy) for k in range(segments + 1)])
            vs, fs = self.since(m)
            self.move(vs, (0, 90, 0))
        else:
            c = min(chamfer, sx / 2 - 1e-3, sy / 2 - 1e-3) if chamfer > 0 else 0.0
            R.stack(self.bm, [(-sz / 2, sx, c, sy), (sz / 2, sx * taper, c * taper, sy * taper)])
            vs, fs = self.since(m)
        self.paint(fs, mat)
        return self.move(vs, rot, center)

    def tower(self, profile, mat, rot=(0, 0, 0), pos=(0, 0, 0)):
        """rings.stack [(z, width, chamfer, depth)] painted and placed. Returns (vertices, faces, rings)."""
        m = self.mark()
        rings = R.stack(self.bm, profile)
        vs, fs = self.since(m)
        self.paint(fs, mat)
        self.move(vs, rot, pos)
        return vs, fs, rings

    def lathe(self, profile, mat, sides=8, rot=(0, 0, 0), pos=(0, 0, 0), ring_turn=None):
        """Round solid by floors [(z, radius)]: radius 0 at an end makes a tip. Globe, barrel, tire, pot."""
        g = 180.0 / sides if ring_turn is None else ring_turn
        m = self.mark()
        rings = []
        for z, r in profile:
            rings.append([self.bm.verts.new((0, 0, z))] if r <= 1e-6 else R.polygon(self.bm, z, r, sides, turn=g))
        for X, Y in zip(rings[:-1], rings[1:]):
            if len(X) == len(Y):
                R.bridge(self.bm, X, Y)
            elif len(X) == 1:
                for k in range(len(Y)):
                    self.bm.faces.new((X[0], Y[(k + 1) % len(Y)], Y[k]))
            else:
                for k in range(len(X)):
                    self.bm.faces.new((X[k], X[(k + 1) % len(X)], Y[0]))
        if len(rings[0]) > 1:
            self.bm.faces.new(list(reversed(rings[0])))
        if len(rings[-1]) > 1:
            self.bm.faces.new(rings[-1])
        vs, fs = self.since(m)
        self.paint(fs, mat)
        return self.move(vs, rot, pos)

    def cylinder(self, center, radius, height, mat, sides=8, rot=(0, 0, 0), top_radius=None):
        rt = radius if top_radius is None else top_radius
        return self.lathe([(-height / 2, radius), (height / 2, rt)], mat, sides, rot, center)

    def tube(self, points, radius, mat, sides=6, smooth=1):
        """Tube (hose, pipe, cable) through points: one upright ring at each point, facing along the path.
        smooth = n > 1 adds n-1 points between each pair (Catmull-Rom), so the curve does not kink."""
        P = [Vector(p) for p in points]
        if smooth > 1:
            Q = [P[0]] + P + [P[-1]]
            S = []
            for i in range(1, len(Q) - 2):
                p0, p1, p2, p3 = Q[i - 1], Q[i], Q[i + 1], Q[i + 2]
                for k in range(smooth):
                    t = k / smooth
                    S.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t +
                                    (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
            P = S + [P[-1]]
        m = self.mark()
        rings = []
        u_prev = None
        for k, p in enumerate(P):
            t = (P[min(k + 1, len(P) - 1)] - P[max(k - 1, 0)]).normalized()
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            u = t.cross(ref).normalized()
            if u_prev is not None and u.dot(u_prev) < 0:
                u = -u                        # no twist when the reference flips
            u_prev = u
            w = t.cross(u).normalized()
            rings.append([self.bm.verts.new(p + radius * (math.cos(2 * math.pi * j / sides) * u +
                                                          math.sin(2 * math.pi * j / sides) * w)) for j in range(sides)])
        for X, Y in zip(rings[:-1], rings[1:]):
            R.bridge(self.bm, X, Y)
        self.bm.faces.new(list(reversed(rings[0])))
        self.bm.faces.new(rings[-1])
        vs, fs = self.since(m)
        self.paint(fs, mat)
        return vs

    def planks(self, x0, x1, z0, z1, thickness, mat, width=0.16, gap=0.015, y=0.0, wobble=1.5, mats=None):
        """Upright plank wall or door (front -Y), each plank a bit different in width and height."""
        vs = set()
        x = x0
        while x < x1 - 0.03:
            w = min(width * self.rand(0.8, 1.2), x1 - x)
            h = (z1 - z0) * self.rand(0.97, 1.0)
            mt = self.rng.choice(mats) if mats else mat
            vs |= self.box((x + w / 2, y, z0 + h / 2), (w - gap, thickness, h), mt, chamfer=min(0.012, w / 5),
                           rot=(0, self.rand(-wobble, wobble), 0))
            x += w
        return vs

    def stones(self, x0, x1, z0, height, depth, mats, y=0.0, rows=2, size=0.32):
        """Band of loose stones (wall base, low wall, chimney): staggered rows, each stone crooked."""
        vs = set()
        h = height / rows
        for f in range(rows):
            x = x0 - (size * 0.5 if f % 2 else 0)
            while x < x1:
                w = size * self.rand(0.7, 1.3)
                a, b = max(x, x0), min(x + w, x1)
                if b - a > 0.05:
                    hh = h * self.rand(0.85, 1.05)
                    d = depth * self.rand(0.9, 1.15)
                    vs |= self.box(((a + b) / 2, y + self.rand(-0.01, 0.015), z0 + f * h + hh / 2),
                                   (b - a - 0.02, d, hh - 0.015), self.rng.choice(mats),
                                   chamfer=min(0.035, (b - a) / 4, d / 4), rot=(0, self.rand(-3, 3), self.rand(-2, 2)))
                x += w
        return vs

    def roof(self, length, half_width, height, mats, tile=(0.36, 0.42, 0.05), eave_mat="DarkWood",
             curl=0.12, step=0.6, deck=0.07):
        """LEGACY, heavy (thousands of triangles on a house): prefer plate_roof. Gable roof with tiles one by one, ridge along X at z = height, eaves at y = +-half_width, z = 0. Each tile
        turns and changes size a little; the ridge ends rise (curl) like a drawing."""
        L2, W, H = length / 2, half_width, height
        a = math.atan2(H, W)
        S = math.hypot(W, H)
        tw, tl, tt = tile
        vs = set()
        for s in (-1, 1):
            d = Vector((0, s * math.cos(a), -math.sin(a)))
            n = Vector((0, s * math.sin(a), math.cos(a)))
            x = Vector((s, 0, 0))
            base = Matrix((x, d, n)).transposed()
            # deck below (closes the gaps, shows as a wooden eave), in rows and segments: it bends along
            nf = max(1, round(S / 0.5))
            for k in range(nf):
                c = Vector((0, 0, H)) + d * ((k + 0.5) * S / nf) - n * deck / 2
                lv = self.box((0, 0, 0), (length + 0.04, S / nf - 0.003 + (0.02 if k == nf - 1 else 0), deck),
                              eave_mat, segments=max(1, round(length / 0.6)))
                for v in lv:
                    v.co = base @ v.co + c
                vs |= lv
            # tile rows from the bottom up
            row = 0
            v_pos = S - tl / 2 + 0.06
            while v_pos > tl * 0.35:
                u = -L2 - (tw / 2 if row % 2 else 0)
                while u < L2:
                    w = tw * self.rand(0.85, 1.1)
                    ua, ub = max(u, -L2 - 0.03), min(u + w, L2 + 0.03)
                    if ub - ua > tw * 0.35:
                        tv = self.box((0, 0, 0), (ub - ua - 0.02, tl * self.rand(0.95, 1.05), tt),
                                      self.rng.choice(mats), chamfer=0.025,
                                      rot=(self.rand(4, 9), self.rand(-2.5, 2.5), self.rand(-3, 3)))
                        c = Vector((0, 0, H)) + d * v_pos + n * (tt / 2 + 0.025) + Vector(((ua + ub) / 2 * s, 0, 0))
                        for v in tv:
                            v.co = base @ v.co + c
                        vs |= tv
                    u += w
                v_pos -= tl * step
                row += 1
        # ridge: cap tiles across
        u = -L2 - 0.05
        while u < L2 + 0.05:
            w = tw * 0.8 * self.rand(0.9, 1.1)
            vs |= self.box((u + w / 2, 0, H + tt * 0.6), (w - 0.02, tl * 0.75, tt * 1.4), self.rng.choice(mats),
                           chamfer=0.03, rot=(0, self.rand(-4, 4), self.rand(-3, 3)))
            u += w
        if curl:
            for v in vs:
                v.co.z += curl * (abs(v.co.x) / L2) ** 3
        return vs

    def sheet(self, x0, x1, y0, y1, layers, top, bottom, nx, ny):
        """A closed slab of nx × ny rectangles (one piece, no inner seams): local x along the ridge, y down the slope, z up.
        layers = [(z, rim material of the band above), ..., (z_top, None)]: a rim band per layer (e.g. wood soffit under,
        tile on top); `top` and `bottom` paint the two big faces. Only the border gets the middle layers."""
        bm = self.bm
        m = self.mark()
        zs = [z for z, _ in layers]
        g = {}
        kt = len(zs) - 1
        for k, z in enumerate(zs):
            for j in range(ny + 1):
                for i in range(nx + 1):
                    if k in (0, kt) or i in (0, nx) or j in (0, ny):
                        g[k, i, j] = bm.verts.new((x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny, z))
        faces = {top: [], bottom: []}
        for j in range(ny):
            for i in range(nx):
                faces[top].append(bm.faces.new([g[kt, i, j], g[kt, i + 1, j], g[kt, i + 1, j + 1], g[kt, i, j + 1]]))
                faces[bottom].append(bm.faces.new([g[0, i, j + 1], g[0, i + 1, j + 1], g[0, i + 1, j], g[0, i, j]]))
        edge = [(i, 0) for i in range(nx)] + [(nx, j) for j in range(ny)] + [(i, ny) for i in range(nx, 0, -1)] + \
               [(0, j) for j in range(ny, 0, -1)]
        for k in range(kt):
            band = faces.setdefault(layers[k][1], [])
            for e, (i, j) in enumerate(edge):
                i2, j2 = edge[(e + 1) % len(edge)]
                band.append(bm.faces.new([g[k + 1, i, j], g[k, i, j], g[k, i2, j2], g[k + 1, i2, j2]]))
        bmesh.ops.recalc_face_normals(bm, faces=[f for fs in faces.values() for f in fs])
        for mat, fs in faces.items():
            self.paint(fs, mat)
        return self.since(m)[0]

    def plate_roof(self, length, half_width, height, plate_mats, slab_mat, eave_mat="DarkWood", ridge_mats=None,
                   segments=(3, 2), deck=0.08, base=0.12, plate=(0.11, 0.05), plate_w=(0.55, 1.5), row=0.78,
                   chance=(0.35, 0.8), tilt=(2.0, 4.0), ends=(0.15, 0.15), ridge=None):
        """Gable roof without drawing every tile (ridge along X at z = height, eaves at y = +-half_width, z = 0):
        per slope ONE closed slab (eave_mat soffit under, slab_mat tile on top) in segments[0] × segments[1] rectangles,
        so bend_roof(..., segments=segments) bends it; loose plates of mixed widths (plate_w) sunk into it (plate =
        (thickness, sink): only thickness - sink shows as a step, no air under them), a little crooked (tilt degrees, the
        lower edge lifts), few at the ridge and more toward the eaves (chance), the eave row hanging a bit past the edge;
        ends = (front, back) margins: no plate goes through a facade or a gable (give the facade's depth). Ridge: one big
        cap per segment along the ridge (ridge_mats, default plate_mats) on a mortar strip (ridge = (material, height) or
        None). Then: bend_roof(vs, length, half_width, ..., segments=segments) on it and on what touches it."""
        L2, W, H = length / 2, half_width, height
        a = math.atan2(H, W)
        S = math.hypot(W, H)
        nx, ny = segments
        pt, sink = plate
        vs = set()
        for s in (-1, 1):
            d = Vector((0, s * math.cos(a), -math.sin(a)))
            n = Vector((0, s * math.sin(a), math.cos(a)))
            basis = Matrix((Vector((s, 0, 0)), d, n)).transposed()
            top = Vector((0, 0, H))

            def place(verts, along, up, u=0.0):
                c = top + d * along + n * up + Vector((u * s, 0, 0))
                for v in verts:
                    v.co = basis @ v.co + c
                return verts

            slab = self.sheet(-L2 - 0.02, L2 + 0.02, -0.02, S + 0.06,                 # 2 cm past the ridge: never shared
                              [(-deck, eave_mat), (0.0, slab_mat), (base - 0.01, None)], slab_mat, eave_mat, nx, ny)
            vs |= place(slab, 0.0, 0.0)
            rows = max(2, round(S / row))
            step = S / rows
            lo, hi = -L2 + ends[0], L2 - ends[1]
            for r in range(rows):
                t = r / max(1, rows - 1)
                ch = chance[0] + (chance[1] - chance[0]) * t
                along = (r + 0.55) * step + (0.1 if r == rows - 1 else 0.0)
                u = lo + self.rand(0.0, 0.25)
                while u < hi - 0.3:
                    w = min(self.rand(*plate_w), hi - u)
                    if self.rand(0, 1) < ch and w > 0.3:
                        lv = self.box((0, 0, 0), (w * self.rand(0.86, 0.97), step * self.rand(0.85, 1.0), pt),
                                      self.rng.choice(plate_mats), chamfer=0.03,
                                      rot=(self.rand(*tilt), self.rand(-1.5, 1.5), self.rand(-3, 3)))
                        vs |= place(lv, along, base - 0.01 + pt / 2 - sink, u + w / 2)
                    u += w * self.rand(0.9, 1.05)
        if ridge:
            mat, rh = ridge
            vs |= self.box((0, 0, H + base - 0.02), (length + 0.06, 0.5, rh), mat, chamfer=0.05, segments=nx)
        w = (length + 0.06) / nx
        for k in range(nx):                                                     # one big ridge cap per segment
            tv = self.box((-L2 - 0.03 + (k + 0.5) * w, 0, H + base + 0.1), (w - 0.06, 0.5, 0.16),
                          self.rng.choice(ridge_mats or plate_mats), chamfer=0.06, rot=(0, self.rand(-2, 2), 0))
            vs |= tv
        return vs

    def bar(self, p0, p1, section, mat, chamfer=0.015, extra=0.0):
        """Straight piece from p0 to p1 (brace, knee brace, sign arm) with section (width, height)."""
        p0, p1 = Vector(p0), Vector(p1)
        dv = p1 - p0
        vs = self.box((0, 0, 0), (section[0], section[1], dv.length + extra), mat, chamfer=chamfer)
        Rm = Vector((0, 0, 1)).rotation_difference(dv.normalized()).to_matrix()
        c = (p0 + p1) / 2
        for v in vs:
            v.co = Rm @ v.co + c
        return vs

    def bush(self, pos, radius, mat="Sage", flowers=0, flower_mat="Flower", squash=0.75):
        """Faceted blob (bush, small crown) with shaken vertices; flowers = little balls on the surface."""
        r = radius
        prof = [(-r * squash, 0.0), (-r * squash * 0.6, r * 0.8), (0.0, r), (r * squash * 0.6, r * 0.8), (r * squash, 0.0)]
        vs = self.lathe(prof, mat, sides=7, ring_turn=self.rand(0, 50))
        for v in sorted(vs, key=lambda v: tuple(v.co)):    # stable order: same seed, same bush
            v.co += Vector((self.rand(-1, 1), self.rand(-1, 1), self.rand(-0.6, 0.6))) * r * 0.12
        self.move(vs, pos=(pos[0], pos[1], pos[2] + r * squash * 0.85))
        for _ in range(flowers):
            ang, el = self.rand(0, 6.28), self.rand(0.15, 1.2)
            p = Vector((math.cos(ang) * math.cos(el) * r, math.sin(ang) * math.cos(el) * r,
                        math.sin(el) * r * squash)) * 0.95
            vs |= self.lathe([(-0.035, 0.0), (0.0, 0.045), (0.035, 0.0)], flower_mat, sides=5,
                             pos=(pos[0] + p.x, pos[1] + p.y, pos[2] + r * squash * 0.85 + p.z))
        return vs

    def prism(self, points_yz, x0, x1, mat):
        """Plate with a convex outline [(y, z)] (gable, valance, cut-out sign) and thickness from x0 to x1."""
        m = self.mark()
        a = [self.bm.verts.new((x0, y, z)) for y, z in points_yz]
        b = [self.bm.verts.new((x1, y, z)) for y, z in points_yz]
        R.bridge(self.bm, a, b)
        self.bm.faces.new(list(reversed(a)))
        self.bm.faces.new(b)
        vs, fs = self.since(m)
        self.paint(fs, mat)
        return vs

    def on_plane(self, vs, s, angle, center):
        """Takes a block built around the origin onto a roof slope: x along the ridge, y going down the slope
        (s = -1 front, +1 back), z outward. angle in radians."""
        d = Vector((0, s * math.cos(angle), -math.sin(angle)))
        n = Vector((0, s * math.sin(angle), math.cos(angle)))
        base = Matrix((Vector((s, 0, 0)), d, n)).transposed()
        c = Vector(center)
        for v in vs:
            v.co = base @ v.co + c
        return vs

    # ---- end ----
    def build(self, name, collection, pos=(0, 0, 0)):
        """Welds, checks (prints open / non_manifold / extra) and writes the bmesh into object `name` inside
        `collection` (created and linked to the scene if needed). Returns (object, check result)."""
        R.close(self.bm)
        r = R.check(self.bm)
        o = bpy.data.objects.get(name)
        if o is None:
            o = bpy.data.objects.new(name, bpy.data.meshes.new(name))
            col = bpy.data.collections.get(collection) or bpy.data.collections.new(collection)
            if col.name not in bpy.context.scene.collection.children:
                bpy.context.scene.collection.children.link(col)
            col.objects.link(o)
        if o.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        o.data.materials.clear()              # before to_mesh: clearing afterwards resets the material indices
        for n, h in self.mats:
            o.data.materials.append(material(n, h))
        self.bm.to_mesh(o.data)
        self.bm.free()
        o.data.update()
        o.location = pos
        return o, r
