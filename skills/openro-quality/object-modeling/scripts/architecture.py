"""Toy architecture pieces (on top of workshop.Workshop): window with frame, mullions, sill, flower box and shutters;
plank door with lintel, braces, hinges and knob; striped awning with a scalloped edge; valance; wall lantern; hanging
sign; bench; flower pot; stone chimney.
Stylized pieces (few, chunky, with marked chamfers): protruding frame, framed window, sconce, roof plate, potted
plant with big leaves (big_leaf), iron scroll.

Everything is built facing -Y, base at z = 0, wall plane at y = 0 (the piece sticks out toward -y). Then:
w.move(vs, rot=(0, 0, turn), pos=(x, y, z)).
Material names used: DarkWood, Wood, Cream, Lamp (glass that glows), Sage, Iron, Gold, Flower, Stone; the stylized
pieces also use Navy (dark glass) and Clay (pot). Include them in
the Workshop MATS (or pass your own names in the arguments that allow it).
"""
import math

from mathutils import Vector

import rings as R


def window(w, width, height, cols=2, rows=2, flower_box=True, shutters=False, frame="DarkWood",
           mullion="Cream", glass="Lamp", shutter_color="Sage", open_deg=14):
    vs = set()
    vs |= w.box((0, 0.0, height / 2), (width, 0.04, height), glass)                                 # glass
    for sx in (-1, 1):                                                                               # jambs
        vs |= w.box((sx * (width / 2 + 0.05), -0.04, height / 2), (0.1, 0.1, height + 0.16), frame, chamfer=0.015)
    vs |= w.box((0, -0.05, height + 0.07), (width + 0.3, 0.13, 0.14), frame, chamfer=0.02,
                rot=(0, w.rand(-1.5, 1.5), 0))                                                       # lintel
    vs |= w.box((0, -0.08, -0.04), (width + 0.36, 0.2, 0.08), frame, chamfer=0.02,
                rot=(0, w.rand(-1.5, 1.5), 0))                                                       # sill
    for k in range(1, cols):                                                                         # mullions
        vs |= w.box((-width / 2 + k * width / cols, -0.03, height / 2), (0.045, 0.04, height), mullion)
    for k in range(1, rows):
        vs |= w.box((0, -0.035, k * height / rows), (width, 0.04, 0.045), mullion)
    if flower_box:
        vs |= w.box((0, -0.2, -0.2), (width + 0.12, 0.22, 0.2), "Wood", chamfer=0.02)
        vs |= w.box((0, -0.2, -0.1), (width + 0.02, 0.16, 0.01), "DarkWood")                       # soil
        for sx in (-1, 1):
            vs |= w.bar((sx * width * 0.35, -0.02, -0.45), (sx * width * 0.35, -0.24, -0.3), (0.05, 0.05), frame)
        n = max(2, round(width / 0.24))
        for k in range(n):
            x = -width / 2 + 0.08 + k * (width - 0.16) / max(1, n - 1)
            vs |= w.bush((x + w.rand(-0.03, 0.03), -0.2 + w.rand(-0.03, 0.03), -0.12), w.rand(0.1, 0.14),
                         flowers=w.rng.choice((1, 2, 3)), flower_mat=w.rng.choice(("Flower", "Gold", "Flower")))
    if shutters:
        sw = width / 2 + 0.04
        for sx in (-1, 1):
            v = w.box((sx * sw / 2, 0, height / 2), (sw, 0.045, height + 0.06), shutter_color, chamfer=0.01)
            for z in [0.08 + i * 0.1 for i in range(int((height - 0.1) / 0.1))]:
                v |= w.box((sx * sw / 2, -0.03, z), (sw - 0.09, 0.02, 0.035), shutter_color, rot=(-20, 0, 0))  # louvers
            v |= w.box((sx * 0.025, -0.035, height * 0.22), (0.09, 0.015, 0.03), "Iron")                     # hinges
            v |= w.box((sx * 0.025, -0.035, height * 0.78), (0.09, 0.015, 0.03), "Iron")
            w.move(v, (0, 0, sx * open_deg), (sx * (width / 2 + 0.1), -0.05, 0))
            vs |= v
    return vs


def door(w, width, height, small_window=True):
    vs = set()
    vs |= w.planks(-width / 2, width / 2, 0, height, 0.06, "Wood", width=0.17, y=-0.01,
                   mats=["Wood", "Wood", "DarkWood"])
    for z in (0.2 * height, 0.85 * height):                                                          # rails
        vs |= w.box((0, -0.06, z), (width - 0.06, 0.04, 0.12), "DarkWood", chamfer=0.01)
    vs |= w.bar((-width / 2 + 0.1, -0.06, 0.2 * height + 0.05), (width / 2 - 0.1, -0.06, 0.85 * height - 0.05),
                (0.1, 0.04), "DarkWood", chamfer=0.01)                                                # diagonal (Z)
    for z in (0.2 * height, 0.85 * height):                                                          # hinges
        vs |= w.box((-width / 2 + 0.22, -0.085, z), (0.42, 0.02, 0.05), "Iron")
        vs |= w.cylinder((-width / 2 + 0.43, -0.085, z), 0.045, 0.02, "Iron", sides=8, rot=(90, 0, 0))
    vs |= w.box((width / 2 - 0.13, -0.075, 0.5 * height), (0.07, 0.02, 0.2), "Iron", chamfer=0.01)    # plate
    vs |= w.lathe([(0, 0.02), (0.03, 0.035), (0.06, 0.04), (0.07, 0.0)], "Gold", sides=6, rot=(90, 0, 0),
                  pos=(width / 2 - 0.13, -0.085, 0.47 * height))                                      # knob
    if small_window:
        vs |= w.box((0.08, -0.05, 0.66 * height), (0.3, 0.03, 0.3), "Lamp")
        vs |= w.box((0.08, -0.07, 0.66 * height), (0.36, 0.03, 0.04), "DarkWood")
        vs |= w.box((0.08, -0.07, 0.66 * height), (0.04, 0.03, 0.36), "DarkWood")
    for sx in (-1, 1):                                                                               # jambs
        vs |= w.box((sx * (width / 2 + 0.07), -0.05, height / 2), (0.14, 0.14, height + 0.1), "DarkWood", chamfer=0.02)
    vs |= w.box((0, -0.07, height + 0.12), (width + 0.55, 0.18, 0.2), "DarkWood", chamfer=0.03,
                rot=(0, w.rand(-2, 2), 0))                                                            # wide lintel
    return vs


def awning(w, x0, x1, z_top, depth=1.0, drop=0.45, stripe=0.34, colors=("Flower", "Cream")):
    vs = set()
    n = max(2, round((x1 - x0) / stripe))
    lw = (x1 - x0) / n
    ang = math.degrees(math.atan2(drop, depth))
    length = math.hypot(depth, drop)
    for k in range(n):
        xc = x0 + (k + 0.5) * lw
        color = colors[k % 2]
        vs |= w.box((xc, -depth / 2, z_top - drop / 2), (lw - 0.004, length + 0.04, 0.04), color, rot=(ang, 0, 0))
        e = lw / 2 - 0.003                    # gap: neighbor scallops do not weld
        pts = [(-e, 0.0), (e, 0.0), (e, -0.13), (lw * 0.28, -0.21), (-lw * 0.28, -0.21), (-e, -0.13)]
        b = w.prism(pts, -0.015, 0.015, color)
        w.move(b, (0, 0, 90), (xc, -depth - 0.01, z_top - drop + 0.02))
        vs |= b
    vs |= w.box(((x0 + x1) / 2, -0.03, z_top + 0.02), (x1 - x0 + 0.1, 0.06, 0.08), "Iron")         # rail
    for x in (x0 + 0.08, x1 - 0.08):                                                                # iron arms
        vs |= w.bar((x, -0.02, z_top - 0.75), (x, -depth + 0.05, z_top - drop - 0.02), (0.035, 0.035), "Iron",
                    chamfer=0.0)
    return vs


def valance(w, x0, x1, pitch=0.19, h=0.17, tip=0.09, mat="Cream"):
    """Row of hanging cut-out boards (top at z = 0), along x, on the plane y = 0."""
    vs = set()
    x = x0 + pitch / 2
    while x < x1 - pitch / 2 + 1e-3:
        pts = [(-0.075, 0.0), (0.075, 0.0), (0.075, -h), (0.0, -h - tip), (-0.075, -h)]
        p = w.prism(pts, -0.02, 0.02, mat)
        w.move(p, (0, 0, 90), (x, 0, 0))
        vs |= p
        x += pitch
    return vs


def wall_lantern(w, arm=0.32):
    """Iron arm out of the wall and a little house-shaped lantern (glass that glows, small roof, ring)."""
    vs = set()
    vs |= w.box((0, -0.02, 0), (0.12, 0.04, 0.22), "Iron", chamfer=0.02)                            # wall plate
    vs |= w.bar((0, -0.02, 0.0), (0, -arm, 0.0), (0.035, 0.035), "Iron", chamfer=0.0)
    vs |= w.bar((0, -0.02, -0.1), (0, -arm * 0.6, 0.0), (0.025, 0.025), "Iron", chamfer=0.0)
    y = -arm
    vs |= w.box((0, y, -0.25), (0.16, 0.16, 0.04), "Iron", chamfer=0.02)                            # bottom
    vs |= w.box((0, y, -0.12), (0.13, 0.13, 0.22), "Lamp", chamfer=0.015)                           # glass
    for sx in (-1, 1):
        for sy in (-1, 1):
            vs |= w.box((sx * 0.07, y + sy * 0.07, -0.12), (0.025, 0.025, 0.24), "Iron")
    vs |= w.lathe([(0, 0.13), (0.03, 0.13), (0.12, 0.0)], "Iron", sides=4, ring_turn=45, pos=(0, y, 0.0))
    vs |= w.cylinder((0, y, 0.0), 0.012, 0.06, "Iron", sides=4)
    return vs


def hanging_sign(w, arm=1.0):
    """Sign hanging from an iron arm with a finial: framed board with a coffee cup and steam in relief."""
    vs = set()
    vs |= w.box((0, -0.02, 0), (0.14, 0.04, 0.4), "Iron", chamfer=0.02)
    vs |= w.bar((0, -0.02, 0.1), (0, -arm, 0.1), (0.045, 0.045), "Iron", chamfer=0.0)
    vs |= w.bar((0, -0.02, -0.18), (0, -arm * 0.55, 0.1), (0.035, 0.035), "Iron", chamfer=0.0)
    vs |= w.lathe([(0, 0.04), (0.04, 0.05), (0.08, 0.0)], "Gold", sides=6, rot=(90, 0, 0),
                  pos=(0, -arm - 0.03, 0.1))                                                          # finial
    yc = -arm * 0.55
    for sy in (-1, 1):                                                                               # chains
        for k in range(2):
            vs |= w.box((0, yc + sy * 0.22, 0.03 - k * 0.09), (0.02, 0.05, 0.1), "Iron", rot=(0, 0, 90 * (k % 2)))
    zc = -0.38
    vs |= w.box((0, yc, zc), (0.06, 0.62, 0.46), "Wood", chamfer=0.04, rot=(w.rand(-3, 3), 0, 0))
    vs |= w.box((0, yc, zc), (0.08, 0.68, 0.06), "DarkWood")
    # cup in relief, through the board (shows on both sides)
    vs |= w.lathe([(0, 0.075), (0.13, 0.095), (0.15, 0.095)], "Cream", sides=8, pos=(0, yc - 0.03, zc - 0.1))
    vs |= w.tube([(0, yc + 0.06, zc - 0.03), (0, yc + 0.13, zc - 0.03), (0, yc + 0.13, zc - 0.1),
                  (0, yc + 0.055, zc - 0.1)], 0.014, "Cream", sides=4)                                # handle
    vs |= w.cylinder((0, yc - 0.03, zc - 0.11), 0.14, 0.025, "Cream", sides=8)                       # saucer
    for dy in (-0.06, 0.0, 0.06):                                                                    # steam
        vs |= w.tube([(0, yc - 0.03 + dy, zc + 0.07), (0, yc + dy, zc + 0.12), (0, yc - 0.03 + dy, zc + 0.17)], 0.011,
                     "Cream", sides=4, smooth=2)
    return vs


def bench(w, length=1.6):
    vs = set()
    for k, y in enumerate((-0.16, 0.0, 0.16)):
        vs |= w.box((0, y, 0.45 + 0.005 * (k % 2)), (length, 0.14, 0.05), "Wood", chamfer=0.012,
                    rot=(0, w.rand(-0.6, 0.6), w.rand(-0.4, 0.4)))
    for k, z in enumerate((0.68, 0.84)):
        vs |= w.box((0, 0.3 + (z - 0.6) * 0.18, z), (length, 0.05, 0.13), "Wood", chamfer=0.012,
                    rot=(-10, w.rand(-0.6, 0.6), 0))
    for sx in (-1, 1):
        x = sx * (length / 2 - 0.12)
        vs |= w.bar((x, -0.18, 0.0), (x, -0.13, 0.43), (0.08, 0.08), "DarkWood")
        vs |= w.bar((x, 0.26, 0.0), (x, 0.36, 0.95), (0.08, 0.08), "DarkWood")
        vs |= w.box((x, 0.02, 0.4), (0.07, 0.5, 0.06), "DarkWood")
        vs |= w.box((x, 0.0, 0.66), (0.09, 0.52, 0.06), "DarkWood", chamfer=0.02)                    # armrest
        vs |= w.bar((x, -0.2, 0.47), (x, -0.22, 0.64), (0.06, 0.06), "DarkWood")
    return vs


def pot(w, r=0.22, h=0.4, flowers=4):
    vs = w.lathe([(0, r * 0.7), (h * 0.85, r), (h * 0.85, r * 1.12), (h, r * 1.12), (h, r * 0.95),
                  (h - 0.04, r * 0.9)], "DarkWood", sides=8)
    vs |= w.bush((0, 0, h - 0.06), r * 1.25, flowers=flowers, flower_mat=w.rng.choice(("Flower", "Gold")))
    return vs


def chimney(w, width, z0, z1, mats=("Stone", "Iron", "Stone", "Cream")):
    """Column of stacked stones (each course a bit crooked), cap and two little pots."""
    vs = set()
    z = z0
    k = 0
    while z < z1:
        hh = 0.22 * w.rand(0.85, 1.1)
        vs |= w.box((w.rand(-0.02, 0.02), w.rand(-0.02, 0.02), z + hh / 2),
                    (width * w.rand(0.94, 1.04), width * w.rand(0.94, 1.04), hh - 0.012), mats[k % len(mats)],
                    chamfer=0.05, rot=(0, 0, w.rand(-5, 5)))
        z += hh
        k += 1
    vs |= w.box((0, 0, z + 0.05), (width + 0.16, width + 0.16, 0.1), "Stone", chamfer=0.05)
    vs |= w.cylinder((-width * 0.18, 0, z + 0.22), 0.09, 0.26, "Iron", sides=8, top_radius=0.11)
    vs |= w.cylinder((width * 0.2, 0.03, z + 0.17), 0.07, 0.16, "DarkWood", sides=8, top_radius=0.085)
    return vs


# ---- stylized: few chunky pieces, marked chamfers, oversized accessories ----
def scroll(w, cx, cz, r, direction, y=0.0, mat="Iron", radius=0.018):
    """Iron scroll (volute): a spiral in the wall plane (x, z). direction = 1 or -1."""
    pts = []
    n = 14
    for i in range(n):
        t = i / (n - 1) * 1.6 * 2 * math.pi
        rr = r * (1 - 0.72 * i / (n - 1))
        pts.append((cx + direction * rr * math.cos(t), y, cz + rr * math.sin(t)))
    return w.tube(pts, radius, mat, sides=4)


def frame(w, width, height, band=0.2, depth=0.17, mat="Cream", corner=0.08, chamfer=0.05):
    """Chunky frame jutting out of the wall around a width x height opening (facing -Y, opening base at z = 0): outer
    corners cut (seen from the front), a chamfer on the front edge and on the mouth. Six 8-vertex rings bridged all
    around: one closed ring of plaster, no hole to cut in the wall."""
    m = w.mark()
    W, H, c = width + 2 * band, height + 2 * band, (0.0, height / 2)
    q = 0.586                                     # chamfer leg lost when the ring shrinks by 1 (2 - sqrt 2)
    rings = [R.ring(w.bm, 0.0, W, H, corner, c),
             R.ring(w.bm, depth - chamfer, W, H, corner, c),
             R.ring(w.bm, depth, W - 2 * chamfer, H - 2 * chamfer, corner - q * chamfer, c),         # front chamfer
             R.ring(w.bm, depth, width + 2 * chamfer, height + 2 * chamfer, 0.03 + q * chamfer, c),  # mouth
             R.ring(w.bm, depth - chamfer, width, height, 0.03, c),
             R.ring(w.bm, 0.0, width, height, 0.03, c)]
    for X, Y in zip(rings, rings[1:] + rings[:1]):
        R.bridge(w.bm, X, Y)
    vs, fs = w.since(m)
    w.paint(fs, mat)
    return w.move(vs, (90, 0, 0))                # built lying down (z = how far it juts): z becomes -y, y becomes z


def framed_window(w, width, height, band=0.2, glass="Navy", bars="Iron", bar_pitch=0.34, frame_mat="Cream",
                  ledge_mat="Stone"):
    """Stylized window: chunky protruding frame, thick cornice and sill, glass deep at the back, a grille of few thick
    bars and one cross bar (facing -Y, opening base at z = 0). bars=None leaves it without a grille."""
    vs = w.box((0, 0.01, height / 2), (width + 0.06, 0.04, height + 0.06), glass)
    vs |= frame(w, width, height, band, mat=frame_mat)
    W = width + 2 * band
    vs |= w.box((0, -0.1, height + band + 0.045), (W + 0.12, 0.25, 0.1), ledge_mat, chamfer=0.04,
                rot=(0, w.rand(-2, 2), 0))                                                          # cornice
    vs |= w.box((0, -0.15, -band - 0.05), (W + 0.18, 0.33, 0.11), ledge_mat, chamfer=0.05, taper=0.94,
                rot=(0, w.rand(-2, 2), 0))                                                          # sill
    if bars:
        y = -0.08
        n = max(2, round(width / bar_pitch))
        for k in range(1, n):
            x = -width / 2 + k * width / n
            vs |= w.bar((x, y, -0.02), (x, y, height + 0.02), (0.05, 0.05), bars, chamfer=0.0)
        zm = height * 0.62
        vs |= w.bar((-width / 2 - 0.02, y - 0.002, zm), (width / 2 + 0.02, y - 0.002, zm), (0.055, 0.055), bars,
                    chamfer=0.0)
    return vs


def roof_plate(w, width, length, ribs, mat):
    """Big stylized roof plate (instead of realistic corrugation): a thick sheet and a few fat ribs with cut corners,
    in segments so it bends with the roof. Built lying down: x from -width/2 to width/2, y from 0 to length (down
    the slope), z up. Lay rows of them with on_plane, each row overlapping the one below with a visible step."""
    vs = w.move(w.box((0, 0, 0), (length, width, 0.05), mat, chamfer=0.02, segments=6), (0, 0, 90),
                (0, length / 2, 0))
    for k in range(ribs):
        v = w.box((0, 0, 0), (length + 0.03, 0.17, 0.1), mat, chamfer=0.045, segments=6)
        vs |= w.move(v, (0, 0, 90), (-width / 2 + (k + 0.5) * width / ribs, length / 2 + 0.015, 0.06))
    return vs


def sconce(w, scale=1.0):
    """Chunky stylized wall lantern: back plate with a rosette, thick arm with a curved brace and a scroll, a hexagonal
    lantern with bulging glass (glows) on a conical foot, a wide-brimmed hat and a gold knob (facing -Y, arm at
    z = 0). scale > 1 = caricature, bigger than real (1.25 reads well over a garage gate)."""
    vs = w.box((0, -0.03, 0.0), (0.22, 0.06, 0.4), "Iron", chamfer=0.07)
    vs |= w.lathe([(0, 0.075), (0.04, 0.06), (0.07, 0.0)], "Gold", sides=6, rot=(90, 0, 0), pos=(0, -0.055, 0.11))
    vs |= w.bar((0, -0.05, 0.0), (0, -0.4, 0.0), (0.07, 0.07), "Iron", chamfer=0.02)
    vs |= w.tube([(0, -0.05, -0.16), (0, -0.16, -0.15), (0, -0.25, -0.1), (0, -0.3, -0.03)], 0.025, "Iron", sides=4,
                 smooth=2)
    vs |= scroll(w, 0.0, -0.13, 0.05, 1, y=-0.06)
    p = (0, -0.4, 0.035)
    vs |= w.lathe([(0.0, 0.035), (0.05, 0.12), (0.1, 0.12)], "Iron", sides=6, pos=p)                    # foot
    vs |= w.lathe([(0.1, 0.095), (0.24, 0.125), (0.37, 0.145)], "Lamp", sides=6, pos=p)                 # glass
    for k in range(6):                                                                                  # ribs
        a = math.radians(30 + 60 * k)
        d = Vector((math.sin(a), -math.cos(a), 0))
        pts = [tuple(Vector(p) + d * r + Vector((0, 0, z))) for z, r in ((0.1, 0.1), (0.24, 0.13), (0.37, 0.15))]
        vs |= w.tube(pts, 0.014, "Iron", sides=4)
    vs |= w.lathe([(0.37, 0.17), (0.42, 0.23), (0.47, 0.23), (0.58, 0.1), (0.66, 0.0)], "Iron", sides=6, pos=p)
    vs |= w.lathe([(0.63, 0.0), (0.68, 0.05), (0.74, 0.0)], "Gold", sides=6, pos=p)                    # knob
    for v in vs:
        v.co *= scale
    return vs


def big_leaf(w, base, heading, rise, length, width, mat="Sage", droop=0.35, fold=0.035, thickness=0.016):
    """Big stylized leaf: a midrib that climbs and droops at the tip, edges at 3 stations (widest in the middle),
    halves folded in a V. Base and tip are single vertices; closed mesh with thickness. heading and rise in radians."""
    d = Vector((math.cos(heading) * math.cos(rise), math.sin(heading) * math.cos(rise), math.sin(rise)))
    side = Vector((-math.sin(heading), math.cos(heading), 0.0))
    n = d.cross(side).normalized()
    B = Vector(base)
    P = lambda t: B + d * length * t - Vector((0, 0, droop * length * t * t))   # noqa: E731
    m = w.mark()
    top, bottom = [], []
    for t, f in ((0.22, 0.7), (0.5, 1.0), (0.78, 0.62)):
        c = P(t)
        trio = [c - side * width * f / 2 + n * fold, c, c + side * width * f / 2 + n * fold]
        top.append([w.bm.verts.new(v) for v in trio])
        bottom.append([w.bm.verts.new(v - n * thickness) for v in trio])
    vb, vt = w.bm.verts.new(B), w.bm.verts.new(P(1.0))
    F = w.bm.faces.new
    for rows in (top, bottom):
        F((vb, rows[0][1], rows[0][0]))
        F((vb, rows[0][2], rows[0][1]))
        for a, b in zip(rows[:-1], rows[1:]):
            F((a[0], a[1], b[1], b[0]))
            F((a[1], a[2], b[2], b[1]))
        F((rows[-1][0], rows[-1][1], vt))
        F((rows[-1][1], rows[-1][2], vt))
    for j in (0, 2):                                     # edges: stitch the top skin to the bottom one
        F((vb, top[0][j], bottom[0][j]))
        for a, b, c_, d_ in zip(top[:-1], top[1:], bottom[:-1], bottom[1:]):
            F((a[j], b[j], d_[j], c_[j]))
        F((top[-1][j], vt, bottom[-1][j]))
    vs, fs = w.since(m)
    w.paint(fs, mat)
    return vs


def potted_plant(w, r=0.25, h=0.46, leaves=7, pot_mat="Clay", band_mat="Cream", soil_mat="DarkWood"):
    """Fat clay pot with a painted band and a plant of a few big leaves: stalks, leaves fanning out and drooping at the
    tips (tall and low ones alternating), a rolled shoot in the middle and pebbles on the soil (base z = 0)."""
    vs = w.lathe([(0, r * 0.7), (h * 0.78, r), (h * 0.78, r * 1.16), (h, r * 1.16), (h, r * 0.96), (h - 0.05, r * 0.9)],
                 pot_mat, sides=8)
    vs |= w.lathe([(h * 0.32, r * 0.81 + 0.008), (h * 0.5, r * 0.88 + 0.008)], band_mat, sides=8)       # band
    vs |= w.cylinder((0, 0, h - 0.04), r * 0.92, 0.03, soil_mat, sides=8)
    for k in range(3):                                                                                 # pebbles
        a = w.rand(0, 6.28)
        vs |= w.lathe([(0, 0.0), (0.02, 0.035), (0.035, 0.0)], "Cream", sides=5,
                      pos=(math.cos(a) * r * 0.6, math.sin(a) * r * 0.6, h - 0.035))
    a0 = w.rand(0, 6.28)
    for k in range(leaves):
        heading = a0 + 2 * math.pi * k / leaves + w.rand(-0.2, 0.2)
        tall = k % 2 == 0
        rise = math.radians(w.rand(52, 62) if tall else w.rand(28, 38))
        up = w.rand(0.2, 0.32) if tall else w.rand(0.08, 0.14)
        out = Vector((math.cos(heading), math.sin(heading), 0))
        b = Vector((0, 0, h - 0.03)) + out * 0.06 + Vector((0, 0, up))
        vs |= w.tube([(out.x * 0.02, out.y * 0.02, h - 0.04), tuple(b)], 0.016, "Sage", sides=4)        # stalk
        vs |= big_leaf(w, b, heading, rise, w.rand(0.42, 0.52), w.rand(0.22, 0.27))
    vs |= w.lathe([(h - 0.04, 0.035), (h + 0.3, 0.02), (h + 0.42, 0.0)], "Sage", sides=4)             # shoot
    return vs
