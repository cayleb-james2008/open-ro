"""Example BUILDING with the street-lamp method: a caricature half-timbered cottage shop.
Loose-stone plinth, walls that flare straight to the mouth, chamfered plaster corners, details built straight and
deformed together by the profile, a light roof (one bent slab per slope in 3 × 2 rectangles with a few loose plates sunk
into it and 3 ridge caps) with concave slopes, a dipped ridge and curled ends read at a few nodes, gables jutting out on
corbels, a dormer, a crooked chimney, and the whole house leaning at the end. Light: run buried.remove(obj) before export.

Copy the METHOD (order of the steps and profile / bend_roof / lean), not the look: the theme is just an example.

Live (Blender MCP):  p = r"<skill folder>/examples/cottage.py"
                     exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__file__": p, "__name__": "__main__"})
"""
import importlib
import math
import os
import sys

from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import architecture as A  # noqa: E402
import workshop  # noqa: E402

importlib.reload(workshop)
importlib.reload(A)
Workshop = workshop.Workshop

COLLECTION = globals().get("COLLECTION", "My Cottage")
MATS = [("Cream", "#FFF1D6"), ("Flower", "#ED719F"), ("Gold", "#FFD166"), ("Stone", "#7C7691"),
        ("Navy", "#1B1F3A"), ("Lamp", "#FF6A1F"), ("Wood", "#F8A658"), ("DarkWood", "#B36D45"),
        ("Sage", "#91AD78"), ("Iron", "#4E4A66")]


# ---------------------------------------------------------------------------------------------------------------
# The street-lamp concepts applied to a whole building:
#   walls that flare straight from the plinth to the mouth (no waist: it slices every window), chamfered corners;
#   everything built straight and deformed together by the profile (windows, posts and door follow the wall belly);
#   a drawn roof: concave slopes (sag), a ridge that dips in the middle (saddle), ends that curl up, read at a few
#   nodes (BEND) so the roof is a couple of big bent rectangles and every piece that touches it follows the same polyline;
#   gables jutting out on corbels, beam heads passing the corners, every piece set a little crooked;
#   the whole house leans at the end (~2 % of the height).
SHOP_POS = (0.0, 0.0, 0.0)
SHOP_X, SHOP_Y, SHOP_PLINTH, SHOP_WALL = 8.0, 5.0, 0.6, 3.2
SHOP_CHAMFER = 0.07                         # plaster corner chamfer
# wall profile: (z, factor x, factor y). Floor and top only: the wall opens straight to the mouth (+4 %). A waist floor
# would slice every window, post and door at that height and leave lines across flat faces
SHOP_PROFILE = [(0.6, 1.0, 1.0), (3.2, 1.035, 1.04)]
BEND = (3, 2)                               # the roof bends in 3 straight segments along the ridge, 2 down the slope
SHOP_ROOF = (9.0, 3.25, 2.9)                # length, half width to the eave, ridge height
SHOP_SAG, SHOP_SADDLE, SHOP_CURL = 0.2, 0.16, 0.2
SHOP_GABLE_JUT = 0.16                       # the gable sticks out on corbels
SHOP_LEAN = (0.15, 0.09)                    # dx, dy at the top (~2 % of the height)
STONES = ["Stone", "Stone", "Iron"]


def shop(name="Cottage_Shop", pos=SHOP_POS, seed=60):
    w = Workshop(MATS, seed)
    hx, hy = (SHOP_X - 0.12) / 2, (SHOP_Y - 0.12) / 2           # plaster faces
    ZS, ZW = SHOP_PLINTH, SHOP_WALL
    wall, ground, roof = set(), set(), set()
    wall |= w.box((0, 0, ZW / 2), (2 * hx, 2 * hy, ZW), "Cream", chamfer=SHOP_CHAMFER)       # plaster
    # loose-stone plinth on the 4 sides (it is on the ground: stays out of the profile)
    for s in (-1, 1):
        ground |= w.stones(-hx - 0.12, hx + 0.12, 0, ZS, 0.28, STONES, y=s * hy, rows=2, size=0.46)
        v = w.stones(-hy + 0.05, hy - 0.05, 0, ZS, 0.28, STONES, y=0, rows=2, size=0.46)
        ground |= w.move(v, (0, 0, 90), (s * hx, 0, 0))
    # half-timbering: sill and top plate with heads passing the corners, crooked posts, diagonals
    for z in (ZS + 0.07, ZW - 0.1):
        for s in (-1, 1):
            wall |= w.box((w.rand(-0.05, 0.05), s * (hy + 0.03), z), (2 * hx + 0.55, 0.09, 0.17),
                          "DarkWood", chamfer=0.03, segments=BEND[0], rot=(0, w.rand(-0.8, 0.8), 0))
            wall |= w.box((s * (hx + 0.03), w.rand(-0.05, 0.05), z + 0.005), (2 * hy + 0.55, 0.09, 0.17),
                          "DarkWood", chamfer=0.03, segments=2 * BEND[1], rot=(0, w.rand(-0.8, 0.8), 90))
    za, zb = ZS + 0.15, ZW - 0.18

    def post(x, y, gz):
        e = w.box((0, 0, (za + zb) / 2), (0.18, 0.09, zb - za + 0.04), "DarkWood", chamfer=0.02,
                  rot=(0, w.rand(-2.0, 2.0), 0))
        return w.move(e, (0, 0, gz), (x, y, 0))

    yF = -hy - 0.03
    for x in (-hx + 0.1, -3.25, 0.15, 2.0, hx - 0.1):
        wall |= post(x, yF, 0)
    for x in (-hx + 0.1, -1.3, 1.3, hx - 0.1):
        wall |= post(x, -yF, 0)
    for s in (-1, 1):
        for y in (-hy + 0.1, 0.0, hy - 0.1):
            wall |= post(s * (hx + 0.03), y, 90)
    wall |= w.bar((2.12, yF, za), (2.75, yF, 1.3), (0.15, 0.08), "DarkWood")
    wall |= w.bar((hx - 0.17, yF, za), (3.17, yF, 1.3), (0.15, 0.08), "DarkWood")
    wall |= w.bar((-hx + 0.16, yF, za), (-3.33, yF, zb), (0.15, 0.08), "DarkWood")
    for s in (-1, 1):
        x = s * (hx + 0.03)
        wall |= w.bar((x, 0.1, za), (x, hy - 0.18, zb), (0.08, 0.15), "DarkWood")
        wall |= w.bar((x, hy - 0.18, za), (x, 0.1, zb), (0.08, 0.15), "DarkWood")
        wall |= w.bar((s * 1.42, -yF, za), (s * (hx - 0.17), -yF, zb), (0.15, 0.08), "DarkWood")
    # shop window with an awning; door; lantern; sign; windows (each one set a little crooked)
    crooked = lambda: (0, w.rand(-2.0, 2.0), 0)                             # noqa: E731
    v = A.window(w, 2.9, 1.5, cols=4, rows=2, flower_box=False)
    wall |= w.move(v, crooked(), (-1.55, yF + 0.03, 1.0))
    v = A.awning(w, -3.15, 0.05, 2.84, depth=0.95, drop=0.45)
    wall |= w.move(v, (0, w.rand(-1, 1), 0), (0, yF - 0.02, 0))
    v = A.door(w, 1.1, 2.05)
    wall |= w.move(v, (0, w.rand(-1.2, 1.2), 0), (1.07, yF + 0.03, ZS))
    v = A.wall_lantern(w)
    wall |= w.move(v, (0, 0, w.rand(-6, 6)), (0.15, yF - 0.04, 2.42))
    v = A.hanging_sign(w, arm=0.72)
    wall |= w.move(v, (0, 0, w.rand(-4, 4)), (-hx + 0.08, yF - 0.04, 2.42))
    v = A.window(w, 0.85, 0.95, shutters=True)
    wall |= w.move(v, crooked(), (2.96, yF + 0.03, 1.45))
    for s in (-1, 1):
        v = A.window(w, 1.0, 1.0, shutters=True)
        g = crooked()
        wall |= w.move(v, (g[0], g[1], 90 * s), (s * hx, -1.2, 1.4))
    v = A.window(w, 1.0, 1.0)
    g = crooked()
    wall |= w.move(v, (g[0], g[1], 180), (0, -yF - 0.03, 1.4))
    # jutting gables: beam on 3 corbels, plaster triangle sticking out, post, diagonals, small window or round window
    L, W, H = SHOP_ROOF
    a = math.atan2(H, W)
    cosa = math.cos(a)
    deck = 0.08
    hy_mouth = hy * SHOP_PROFILE[-1][2] + 0.05                              # the wall mouth opens: the roof rises too
    z_e = ZW + deck / cosa - H * (1 - hy_mouth / W) + SHOP_SAG * math.sin(math.pi * hy_mouth / W)
    plane = lambda y: z_e + H * (1 - abs(y) / W)                            # noqa: E731  (roof still straight)
    apex = plane(0) - deck / cosa
    jut = SHOP_GABLE_JUT
    for s in (-1, 1):
        xe = s * (hx + jut)
        wall |= w.box((s * (hx + jut / 2 + 0.02), 0, ZW + 0.09), (2 * hy + 0.35, jut + 0.16, 0.18),
                      "DarkWood", chamfer=0.03, segments=2 * BEND[1], rot=(0, 0, 90))      # gable beam
        for y in (-1.6, 0.0, 1.6):                                                          # corbels
            wall |= w.box((s * (hx + 0.05), y, ZW - 0.15), (0.12, 0.16, 0.32), "DarkWood", chamfer=0.02, taper=1.9)
        yb, zb2, nv = hy - 0.18 * W / H, ZW + 0.18, BEND[1]    # one vertex per bend segment: the triangle bends with the roof
        pts = [(-yb, zb2), (yb, zb2)] + [(yb * (1 - k / nv), zb2 + (apex - zb2) * k / nv) for k in range(1, nv + 1)]
        pts += [(-yb * k / nv, zb2 + (apex - zb2) * (1 - k / nv)) for k in range(1, nv)]
        x0, x1 = sorted((xe, xe - s * 0.06))
        wall |= w.prism(pts, x0, x1, "Cream")
        xt = xe + s * 0.03
        wall |= w.bar((xt, -1.55, ZW + 0.22), (xt, -0.5, ZW + 1.1), (0.08, 0.14), "DarkWood")
        wall |= w.bar((xt, 1.55, ZW + 0.22), (xt, 0.5, ZW + 1.1), (0.08, 0.14), "DarkWood")
        wall |= w.box((xt, 0, ZW + 1.17), (0.08, 1.3, 0.14), "DarkWood", chamfer=0.02)
        wall |= w.box((xt, 0, (ZW + 1.25 + apex) / 2), (0.08, 0.16, apex - ZW - 1.25), "DarkWood")
        if s > 0:
            v = A.window(w, 0.55, 0.6, flower_box=False)
            wall |= w.move(v, (0, w.rand(-3, 3), 90), (xe + 0.03, 0.0, ZW + 0.36))
        else:
            wall |= w.cylinder((xe - 0.04, 0, ZW + 0.65), 0.28, 0.06, "DarkWood", sides=10, rot=(0, 90, 0))
            wall |= w.cylinder((xe - 0.07, 0, ZW + 0.65), 0.2, 0.03, "Lamp", sides=10, rot=(0, 90, 0))
    # roof (still straight): one slab per slope with loose plates, fascia, valance, barge board, finials
    t = w.plate_roof(L, W, H, ["Stone"] * 3 + ["Navy"], "Iron", eave_mat="DarkWood", segments=BEND, deck=deck,
                     ends=(0.2, 0.2))
    roof |= w.move(t, pos=(0, 0, z_e))
    for s in (-1, 1):
        roof |= w.box((0, s * (W - 0.03), z_e - 0.09), (L + 0.04, 0.05, 0.2), "Cream", segments=BEND[0])
        spans = [(-L / 2, L / 2)] if s > 0 else [(-L / 2, -3.3), (0.2, L / 2)]
        for x0, x1 in spans:
            v = A.valance(w, x0, x1)
            roof |= w.move(v, pos=(0, s * (W - 0.03), z_e - 0.19))
    for s in (-1, 1):
        xb = s * (L / 2 + 0.01)
        for sy in (-1, 1):                                                   # barge board in segments (it bends)
            p0, p1 = Vector((xb, sy * (W + 0.05), z_e - 0.12)), Vector((xb, 0, plane(0) + 0.02))
            n = BEND[1]                                                      # one bar per bend segment
            for k in range(n):
                q0, q1 = p0.lerp(p1, k / n), p0.lerp(p1, (k + 1) / n)
                roof |= w.bar(q0, q1, (0.06, 0.24), "Cream", chamfer=0.0, extra=-0.004)
        roof |= w.lathe([(0, 0.1), (0.14, 0.13), (0.26, 0.06), (0.36, 0.09), (0.46, 0.06), (0.8, 0.0)], "Cream",
                        sides=6, pos=(xb, 0, plane(0) + 0.06))
        roof |= w.lathe([(-0.42, 0.0), (-0.3, 0.06), (-0.16, 0.09), (0.0, 0.07)], "Cream", sides=6,
                        pos=(xb, 0, plane(0) - 0.3))                                            # pendant
    # dormer on the front slope
    xd, yd0, yd1 = -1.55, -1.75, -0.2
    zd0, zd1 = 3.55, 4.85
    wall |= w.box((xd, (yd0 + yd1) / 2, (zd0 + zd1) / 2), (1.3, yd1 - yd0, zd1 - zd0), "Cream", chamfer=0.04)
    for sx in (-1, 1):
        wall |= w.box((xd + sx * 0.6, yd0 - 0.02, (zd0 + zd1) / 2 + 0.1), (0.12, 0.08, zd1 - zd0 + 0.1),
                      "DarkWood", chamfer=0.015, rot=(0, w.rand(-2, 2), 0))
    v = A.window(w, 0.62, 0.5, flower_box=False)
    wall |= w.move(v, crooked(), (xd, yd0, 4.15))
    td = w.plate_roof(1.95, 0.9, 0.62, ["Stone"], "Iron", eave_mat="DarkWood", segments=(2, 2), deck=0.06,
                      base=0.08, plate=(0.08, 0.04), plate_w=(0.4, 0.8), row=0.45, ends=(0.08, 0.08))
    w.bend_roof(td, 1.95, 0.9, sag=0.06, curl=0.08, segments=(2, 2))
    wall |= w.move(td, (0, 0, 90), (xd, (yd0 + yd1) / 2 - 0.05, zd1 - 0.02))
    pr = w.prism([(-0.65, zd1), (0.65, zd1), (0, zd1 + 0.5)], -0.03, 0.03, "Cream")
    wall |= w.move(pr, (0, 0, 90), (xd, yd0 + 0.02, 0))
    wall |= w.lathe([(0, 0.06), (0.1, 0.08), (0.2, 0.04), (0.42, 0.0)], "Cream", sides=6,
                    pos=(xd, yd0 - 0.08, zd1 + 0.62))
    # stone chimney on the back slope, hourglass-like (each course a bit different) and crooked
    v = A.chimney(w, 0.72, ZW, plane(0) + 0.9)
    w.lean(v, ZW, plane(0) + 1.2, w.rand(-0.12, 0.12), w.rand(-0.05, 0.05))
    wall |= w.move(v, pos=(2.7, 1.25, 0))
    # ground things: steps, doormat, bench, pots, bushes
    ground |= w.box((1.07, yF - 0.47, 0.15), (1.75, 0.42, 0.3), "Stone", chamfer=0.06, rot=(0, 0, w.rand(-3, 3)))
    ground |= w.box((1.07, yF - 0.24, 0.45), (1.5, 0.34, 0.3), "Iron", chamfer=0.05, rot=(0, 0, w.rand(-3, 3)))
    ground |= w.box((1.07, yF - 0.24, 0.605), (0.8, 0.26, 0.015), "Flower", chamfer=0.03, rot=(0, 0, w.rand(-6, 6)))
    v = A.bench(w, 1.7)
    ground |= w.move(v, (0, 0, w.rand(-4, 4)), (-1.55, yF - 0.66, 0))
    for x in (-0.05, 2.2):
        v = A.pot(w, 0.2, 0.42, flowers=4)
        ground |= w.move(v, (0, 0, w.rand(0, 40)), (x, yF - 0.48, 0))
    for x, y, r in [(-3.8, -3.05, 0.38), (3.65, -3.0, 0.32), (-4.5, 1.0, 0.4), (4.45, 1.8, 0.3), (-2.2, 3.0, 0.34),
                    (2.4, 3.1, 0.42)]:
        ground |= w.bush((x, y, 0), r, flowers=w.rng.choice((0, 3, 5)))
    # 1) walls by floors: the profile slices and bends everything attached to them (the roof starts at their mouth)
    wall = w.profile(wall, SHOP_PROFILE)
    # 2) the drawn roof: concave slopes, dipped ridge, curled ends. The top of the wall (from the eave to the top
    #    plate) follows the ridge and the ends gradually; the slope sag only touches what meets the roof (gable
    #    triangle, dormer, chimney), otherwise the gable beam bends into a "smile"
    w.bend_roof(roof, L, W, SHOP_SAG, SHOP_SADDLE, SHOP_CURL, segments=BEND)
    w.bend_roof(wall, L, W, 0.0, SHOP_SADDLE, SHOP_CURL, z0=z_e, ramp=ZW - z_e, segments=BEND)
    w.bend_roof(wall, L, W, SHOP_SAG, z0=ZW + 0.18, ramp=0.6, segments=BEND)       # sag: only what touches the roof
    # 3) the whole house leans (~2 % of the height), with an arc
    w.lean(wall | roof | ground, ZS, apex + 1.2, SHOP_LEAN[0] * w.rng.choice((-1, 1)),
           SHOP_LEAN[1] * w.rng.choice((-1, 1)))
    return w.build(name, COLLECTION, pos)


if __name__ == "__main__":
    obj, r = shop(globals().get("NAME", "Example_Cottage"))
    print(obj.name, r)
