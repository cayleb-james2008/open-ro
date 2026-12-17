#!/usr/bin/env python3
"""Voxel grid library for the voxel humanoid characters (tools/voxel_chars.py).

One cell is one voxel, U = 0.25 creature-data units, so every row is exact in two decimals. The grid is
authored in integer cells; x is mirrored about 0 (cell i covers [i, i+1) so mirror(i) = -1 - i), y is up
with the feet at 0, the front of the character is -Z (as CastBuilder.creature expects).

What it does, in order of a build:
  1. Grid.box / rbox / sym / stamp / paint / carve author the shape and the pixel details.
  2. Grid.texture(...) bakes the surface treatment: tone ramps with a hue shift, top-edge highlights,
     shadowed undersides, cloth folds, seams, trim, all as deterministic functions of the cell.
  3. Grid.rim(...) darkens the outer shell of chosen colours so each region keeps a hard edge at 64 px.
  4. Grid.rows() culls enclosed cells, then merges what is left into maximal same-colour boxes (rows as
     CreatureData: x, y, z, w, h, d, colour, neon).
Nothing here is random: the same script always gives the same rows.
"""
from __future__ import annotations

import colorsys
import hashlib
import json
from pathlib import Path

U = 0.25  # creature-data units per voxel; CastBuilder scales the whole model to its height
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


# ------------------------------------------------------------------ colour
def hex2rgb(h):
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def rgb2hex(c):
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(v)))) for v in c)


def _toward(h, target, f):
    d = ((target - h + 0.5) % 1.0) - 0.5
    return (h + d * f) % 1.0


def shade(hexc, dl=0.0, warm=0.0, ds=0.0):
    """Lightness shift with a hue shift: negative dl drifts toward violet-blue, positive toward warm yellow."""
    r, g, b = (v / 255 for v in hex2rgb(hexc))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s > 0.08 and 0.06 < l < 0.96:
        if dl < 0:
            h = _toward(h, 0.72, min(0.12, -dl * 0.45))
        elif dl > 0:
            h = _toward(h, 0.12, min(0.10, dl * 0.35))
    h = (h + warm) % 1.0
    l = min(1.0, max(0.0, l + dl))
    s = min(1.0, max(0.0, s + ds))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return rgb2hex((r * 255, g * 255, b * 255))


def ramp(base, spread=0.085):
    """Four tones of one colour: deep, shade, base, hi."""
    return {
        "deep": shade(base, -spread * 2.1, ds=0.02),
        "shade": shade(base, -spread, ds=0.01),
        "base": base,
        "hi": shade(base, spread * 1.25, ds=-0.02),
    }


# ------------------------------------------------------------------ grid
class Grid:
    def __init__(self, name=""):
        self.name = name
        self.v = {}  # (x,y,z) -> (hex, neon)
        self.group = {}  # cell -> tone-group base colour (cells the shading pass may tone)

    # --- authoring
    def put(self, x, y, z, c, neon=False, group=None):
        self.v[(x, y, z)] = (c, neon)
        if group is not None:
            self.group[(x, y, z)] = group
        else:
            self.group.pop((x, y, z), None)

    def box(self, x0, x1, y0, y1, z0, z1, c, neon=False, tone=True):
        """Fill [x0,x1) x [y0,y1) x [z0,z1). `tone` registers the colour for the shading pass."""
        for x in range(x0, x1):
            for y in range(y0, y1):
                for z in range(z0, z1):
                    self.put(x, y, z, c, neon, c if tone else None)

    def rbox(self, x0, x1, y0, y1, z0, z1, c, r=1, edges="all", neon=False, tone=True):
        """A stepped rounded block: the 12 edges (or only the vertical / top ones) cut r cells deep."""
        for x in range(x0, x1):
            for y in range(y0, y1):
                for z in range(z0, z1):
                    ex = x < x0 + r or x >= x1 - r
                    ey = y < y0 + r or y >= y1 - r
                    ez = z < z0 + r or z >= z1 - r
                    et = y >= y1 - r
                    if edges == "all" and (ex + ey + ez) >= 2:
                        continue
                    if edges == "vert" and ex and ez:
                        continue
                    if edges == "top" and ((ex and ez) or (et and (ex or ez))):
                        continue
                    if edges == "corners" and (ex + ey + ez) >= 3:
                        continue
                    self.put(x, y, z, c, neon, c if tone else None)

    def sym(self, x0, x1, y0, y1, z0, z1, c, neon=False, tone=True, rounded=0, edges="all"):
        """Box on the +x side and its mirror on -x. x0 < x1 given for the +x side."""
        for sx0, sx1 in ((x0, x1), (-x1, -x0)):
            if rounded:
                self.rbox(sx0, sx1, y0, y1, z0, z1, c, rounded, edges, neon, tone)
            else:
                self.box(sx0, sx1, y0, y1, z0, z1, c, neon, tone)

    def paint(self, x0, x1, y0, y1, z0, z1, c, only=None, neon=False, tone=False, mirror=False):
        """Recolour cells that already exist (optionally only those currently `only` colour(s))."""
        only = {only} if isinstance(only, str) else only
        ranges = [(x0, x1)]
        if mirror:
            ranges.append((-x1, -x0))
        for a, b in ranges:
            for x in range(a, b):
                for y in range(y0, y1):
                    for z in range(z0, z1):
                        cell = self.v.get((x, y, z))
                        if cell is None:
                            continue
                        if only is not None and cell[0] not in only:
                            continue
                        self.put(x, y, z, c, neon, c if tone else None)

    def carve(self, x0, x1, y0, y1, z0, z1, mirror=False):
        ranges = [(x0, x1)]
        if mirror:
            ranges.append((-x1, -x0))
        for a, b in ranges:
            for x in range(a, b):
                for y in range(y0, y1):
                    for z in range(z0, z1):
                        self.v.pop((x, y, z), None)
                        self.group.pop((x, y, z), None)

    def stamp(self, x0, ytop, z, art, legend, plane="front", neon_keys="", mirror_x=False, add=True, tone=False):
        """Pixel art onto a z plane. art rows run top to bottom; '.' or ' ' leaves what is there.
        Front art is read as the viewer sees it (the picture's left is +x, the character's right hand), so cell
        x = x0 - col; back art is read from behind, so cell x = x0 + col."""
        for row, line in enumerate(art):
            for col, ch in enumerate(line):
                if ch in ". ":
                    continue
                colour = legend[ch]
                x = x0 - col if plane == "front" else x0 + col
                y = ytop - row
                cells = [(x, y)]
                if mirror_x:
                    cells.append((-1 - x, y))
                for cx, cy in cells:
                    if not add and (cx, cy, z) not in self.v:
                        continue
                    self.put(cx, cy, z, colour, ch in neon_keys, colour if tone else None)

    # --- queries
    def bounds(self):
        xs = [k[0] for k in self.v]
        ys = [k[1] for k in self.v]
        zs = [k[2] for k in self.v]
        return (min(xs), max(xs) + 1, min(ys), max(ys) + 1, min(zs), max(zs) + 1)

    def exposed(self, p, d):
        return (p[0] + d[0], p[1] + d[1], p[2] + d[2]) not in self.v

    # --- surface treatment
    def texture(self, *rules):
        """Apply rules (g, cell, colour) -> new colour or None in order to every non-neon cell."""
        for rule in rules:
            changes = {}
            for p, (c, neon) in self.v.items():
                if neon:
                    continue
                new = rule(self, p, c)
                if new and new != c:
                    changes[p] = new
            for p, new in changes.items():
                self.v[p] = (new, self.v[p][1])
        return self

    def rim(self, colours, amount=0.14, bottom=True, top=False, back=False):
        """Darken the outer shell: cells of `colours` that touch empty space left/right (and below) get a deeper tone."""
        cs = set(colours)
        changes = {}
        for p, (c, neon) in self.v.items():
            if neon or c not in cs:
                continue
            hit = self.exposed(p, (1, 0, 0)) or self.exposed(p, (-1, 0, 0))
            hit = hit or (bottom and self.exposed(p, (0, -1, 0)))
            hit = hit or (top and self.exposed(p, (0, 1, 0)))
            hit = hit or (back and self.exposed(p, (0, 0, 1)))
            if hit:
                changes[p] = shade(c, -amount)
        for p, c in changes.items():
            self.v[p] = (c, self.v[p][1])
        return self

    # --- output
    def culled(self):
        """(cells with a visible face, hidden cells)."""
        keep, interior = {}, set()
        for p, val in self.v.items():
            if any((p[0] + d[0], p[1] + d[1], p[2] + d[2]) not in self.v for d in SIDES):
                keep[p] = val
            else:
                interior.add(p)
        return keep, interior

    def rows(self):
        """Merged boxes in creature units: [x, y, z, w, h, d, '#hex', neon]."""
        keep, interior = self.culled()
        out = []
        for (x, y, z), (w, h, d), (c, neon) in _merge(keep, interior):
            out.append(
                [
                    _n((x + w / 2) * U),
                    _n((y + h / 2) * U),
                    _n((z + d / 2) * U),
                    _n(w * U),
                    _n(h * U),
                    _n(d * U),
                    c,
                    bool(neon),
                ]
            )
        return out

    def stats(self):
        keep, _ = self.culled()
        return {"cells": len(self.v), "visible": len(keep), "colours": len({c for c, _ in keep.values()})}


def _n(v):
    return round(v, 3)


def _merge(keep, interior):
    """Greedy maximal boxes of one colour; hidden cells are wildcards any box may swallow."""
    todo = dict(keep)
    wild = set(interior)
    boxes = []
    order = sorted(todo, key=lambda p: (p[1], p[2], p[0]))

    def free(q, val):
        cur = todo.get(q)
        if cur is not None:
            return cur == val
        return q in wild

    for p in order:
        val = todo.get(p)
        if val is None:
            continue
        best = None
        for axes in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
            size = [1, 1, 1]
            for a in axes:
                while True:
                    ext = list(size)
                    ext[a] += 1
                    ok = True
                    # only the new slab needs checking
                    ranges = [range(ext[i]) if i != a else range(size[a], ext[a]) for i in range(3)]
                    for dx in ranges[0]:
                        for dy in ranges[1]:
                            for dz in ranges[2]:
                                if not free((p[0] + dx, p[1] + dy, p[2] + dz), val):
                                    ok = False
                                    break
                            if not ok:
                                break
                        if not ok:
                            break
                    if not ok:
                        break
                    size = ext
            real = sum(
                1
                for dx in range(size[0])
                for dy in range(size[1])
                for dz in range(size[2])
                if todo.get((p[0] + dx, p[1] + dy, p[2] + dz)) == val
            )
            if best is None or real > best[0]:
                best = (real, tuple(size))
        size = best[1]
        for dx in range(size[0]):
            for dy in range(size[1]):
                for dz in range(size[2]):
                    q = (p[0] + dx, p[1] + dy, p[2] + dz)
                    if todo.get(q) == val:
                        del todo[q]
                    wild.discard(q)
        boxes.append((p, size, val))
    return boxes


# ------------------------------------------------------------------ lua + lineage
def num(v):
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def lua_rows(rows):
    out = []
    for r in rows:
        tail = ", true" if r[7] else ""
        out.append("        { " + ", ".join(num(v) for v in r[:6]) + f', "{r[6]}"{tail} }},')
    return "\n".join(out)


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:16]