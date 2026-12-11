"""Numpy helpers shared by smooth_forge.py and smooth_check.py (no Blender, no Pillow).

Coordinates are Blender's: the model faces -Y, z is up. Views, as the sheet cutter
(voxel_forge cut) leaves them:
  front  seen from -Y; image x runs with +X (the model's right hand is on image-left)
  side   seen from +X (the model's left side); image x runs with +Y, so the face is on image-left
  back   seen from +Y, then mirrored to line up with the front; image x runs with +X
  rside  the model's right side, seen from -X, mirrored to line up with the side view
"""
from __future__ import annotations

import numpy as np

# view -> (image-x axis, depth axis, depth sign toward the camera, direction to the camera)
VIEWS = {
    "front": (0, 1, -1, np.array([0.0, -1.0, 0.0])),
    "side": (1, 0, 1, np.array([1.0, 0.0, 0.0])),
    "back": (0, 1, 1, np.array([0.0, 1.0, 0.0])),
    "rside": (1, 0, -1, np.array([-1.0, 0.0, 0.0])),
}


def view_xy(P, view, lo, hi, W, H):
    """3D points -> pixel coords (x right, y down) in a W x H image that spans the model's box."""
    ax = VIEWS[view][0]
    x = (P[:, ax] - lo[ax]) / max(hi[ax] - lo[ax], 1e-9) * W
    y = (hi[2] - P[:, 2]) / max(hi[2] - lo[2], 1e-9) * H
    return np.stack([x, y], 1)


def depth(P, view):
    _, dax, sign, _ = VIEWS[view]
    return -sign * P[:, dax]  # smaller = closer to the camera


def raster(P2, Z, T, W, H, attrs=None):
    """Z-buffer triangles. P2 (V,2) pixel coords, Z (V,) depth, T (F,3) vertex ids.
    Returns zbuf (H,W) with inf where empty, fid (H,W) face id or -1, and bary (H,W,3)."""
    zb = np.full((H, W), np.inf)
    fid = np.full((H, W), -1, dtype=np.int64)
    bary = np.zeros((H, W, 3))
    A, B, C = P2[T[:, 0]], P2[T[:, 1]], P2[T[:, 2]]
    x0 = np.clip(np.floor(np.minimum(np.minimum(A[:, 0], B[:, 0]), C[:, 0])).astype(int), 0, W - 1)
    x1 = np.clip(np.ceil(np.maximum(np.maximum(A[:, 0], B[:, 0]), C[:, 0])).astype(int), 0, W - 1)
    y0 = np.clip(np.floor(np.minimum(np.minimum(A[:, 1], B[:, 1]), C[:, 1])).astype(int), 0, H - 1)
    y1 = np.clip(np.ceil(np.maximum(np.maximum(A[:, 1], B[:, 1]), C[:, 1])).astype(int), 0, H - 1)
    for i in range(len(T)):
        if x1[i] < x0[i] or y1[i] < y0[i]:
            continue
        xs = np.arange(x0[i], x1[i] + 1) + 0.5
        ys = np.arange(y0[i], y1[i] + 1) + 0.5
        gx, gy = np.meshgrid(xs, ys)
        a, b, c = A[i], B[i], C[i]
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        w0 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / den
        w1 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / den
        w2 = 1 - w0 - w1
        ins = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not ins.any():
            continue
        z = w0 * Z[T[i, 0]] + w1 * Z[T[i, 1]] + w2 * Z[T[i, 2]]
        sy, sx = slice(y0[i], y1[i] + 1), slice(x0[i], x1[i] + 1)
        cur = zb[sy, sx]
        win = ins & (z < cur)
        if not win.any():
            continue
        cur[win] = z[win]
        fid[sy, sx][win] = i
        bb = bary[sy, sx]
        bb[win] = np.stack([w0[win], w1[win], w2[win]], 1)
    return zb, fid, bary


def silhouette(P, T, view, W, H, lo=None, hi=None):
    lo = P.min(0) if lo is None else lo
    hi = P.max(0) if hi is None else hi
    zb, _, _ = raster(view_xy(P, view, lo, hi, W, H), depth(P, view), T, W, H)
    return np.isfinite(zb)


def resize_mask(m, W, H):
    """Nearest-neighbour resize of a bool mask."""
    ys = np.minimum((np.arange(H) + 0.5) * m.shape[0] / H, m.shape[0] - 1).astype(int)
    xs = np.minimum((np.arange(W) + 0.5) * m.shape[1] / W, m.shape[1] - 1).astype(int)
    return m[ys][:, xs]


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 0.0


def splat_mask(P2, W, H, grow=1):
    """Points -> a filled mask (for dense raw meshes, faster than rastering every triangle)."""
    m = np.zeros((H, W), bool)
    x = np.clip(P2[:, 0].astype(int), 0, W - 1)
    y = np.clip(P2[:, 1].astype(int), 0, H - 1)
    m[y, x] = True
    for _ in range(grow):
        m = dilate(m)
    for _ in range(grow):
        m = erode(m)
    return m


def dilate(m):
    o = m.copy()
    o[1:] |= m[:-1]
    o[:-1] |= m[1:]
    o[:, 1:] |= m[:, :-1]
    o[:, :-1] |= m[:, 1:]
    return o


def erode(m):
    return ~dilate(~m)
