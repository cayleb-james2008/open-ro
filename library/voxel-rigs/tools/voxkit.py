"""Shared pieces for the voxel humanoid characters (see tools/voxel_chars.py): the registry, pixel stamps,
stepped limbs and the texture rules. No randomness anywhere."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from voxlib import Grid, ramp, shade  # noqa: E402,F401

CHARS = {}
ORDER = []

INK = "#15121C"
WHITE = "#FFFFFF"


def character(cid):
    def wrap(fn):
        CHARS[cid] = fn
        ORDER.append(cid)
        return fn

    return wrap


def disc(g, cx, cy, z, r, fill, rim=None):
    """A flat round badge: cells within r of (cx, cy) on the z plane; the outer ring is `rim`. Returns its cells."""
    cells = {
        (x, y)
        for x in range(int(cx - r - 2), int(cx + r + 3))
        for y in range(int(cy - r - 2), int(cy + r + 3))
        if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r * r
    }
    for x, y in cells:
        edge = any((x + dx, y + dy) not in cells for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        g.put(x, y, z, rim if (rim and edge) else fill, False, None)
    return cells


def limb(g, side, segs, w, d, z0, c, tone=True):
    """A stepped limb: segs = [(y_top, y_bottom, x_start_at_top, x_start_at_bottom)]; one slab per row, x shifting
    along the way. side +1 builds on the +x side, -1 mirrors it. Cells are w wide (x), d deep (z) from z0."""
    for ytop, ybot, xa, xb in segs:
        n = ytop - ybot
        for i in range(n):
            y = ytop - 1 - i
            xs = xa + round((xb - xa) * (i + 0.5) / n)
            x0, x1 = (xs, xs + w) if side == 1 else (-xs - w, -xs)
            g.box(x0, x1, y, y + 1, z0, z0 + d, c, tone=tone)


# ---------------------------------------------------------------- texture rules: (g, cell, colour) -> colour | None
def r_top(amount=0.07, where=None):
    def rule(g, p, c):
        if g.group.get(p) is None or (where and not where(p)):
            return None
        return shade(c, amount) if g.exposed(p, (0, 1, 0)) else None

    return rule


def r_under(amount=0.08, where=None):
    def rule(g, p, c):
        if g.group.get(p) is None or (where and not where(p)):
            return None
        return shade(c, -amount) if g.exposed(p, (0, -1, 0)) else None

    return rule


def r_stripes(period, width, tilt, amount, where, step=1):
    """Cloth folds: darker lines that lean (tilt cells per `step` rows)."""

    def rule(g, p, c):
        if g.group.get(p) is None or not where(p):
            return None
        return shade(c, -amount) if ((p[0] + (p[1] // step) * tilt) % period) < width else None

    return rule


def r_checker(period, amount, where):
    """A woven or quilted surface: every other cell of a period x period grid a step lighter."""

    def rule(g, p, c):
        if g.group.get(p) is None or not where(p):
            return None
        return shade(c, amount) if ((p[0] // period) + (p[1] // period)) % 2 == 0 else None

    return rule