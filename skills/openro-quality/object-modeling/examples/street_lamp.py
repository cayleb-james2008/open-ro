"""Full example of the ring-by-ring method: a toy street lamp, measured against a reference and approved.
Solid trapezoid foot with a recessed panel, lid with chamfered corners and a notch, hourglass shaft with a collar, a
lantern that flares in a curve with recessed windows, a slab-and-pyramid roof and a flattened top; slightly bent at
the end.

Live (Blender MCP):  p = r"<skill folder>/examples/street_lamp.py"
                     exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__file__": p, "NAME": "My_Lamp"})
"""
import os
import sys

import bmesh
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import rings as R  # noqa: E402

NAME = globals().get("NAME", "Example_Street_Lamp")
bm = bmesh.new()

# 1. foot: solid trapezoid with sharp corners (60 -> 50 cm over 85 cm)
foot = R.stack(bm, [(0.0, 0.60), (0.85, 0.50)], cap=False)
bm.faces.new(list(reversed(foot[0])))


# 2. lid: 57 cm, corners cut 6 cm, a 2 cm notch in the middle of each side (own 12-vertex ring)
def lid_ring(z, w=0.57, c=0.06, e=0.02):
    h = w / 2
    pts = []
    for s in range(4):
        a, b = R.CORNERS[s], R.CORNERS[(s + 1) % 4]
        u = (b - a).normalized()
        n = ((a + b) / 2).normalized()
        pts += [a * h + u * c, (a + b) / 2 * h - n * e, b * h - u * c]
    return [bm.verts.new((p.x, p.y, z)) for p in pts]


L0, L1 = lid_ring(0.85), lid_ring(1.0)
R.step(bm, foot[1], L0)                      # flat 90-degree ledge (foot -> lid)
R.bridge(bm, L0, L1)

# 3. shaft: (z, width, chamfer). Thin in the middle, thicker below and above; a 35 cm collar; two floors at the same
#    z (1.40) = a flat ledge on top of the collar
SHAFT = [(1.00, .277, .035), (1.20, .272, .035), (1.21, .35, .04), (1.40, .35, .04),
         (1.40, .25, .03), (1.70, .238, .03), (2.05, .238, .03), (2.40, .276, .03)]
shaft = [R.ring(bm, z, w, chamfer=c) for z, w, c in SHAFT]
R.step(bm, L1, shaft[0])
for X, Y in zip(shaft[:-1], shaft[1:]):
    R.bridge(bm, X, Y)

# 4. lantern: flat bottom at 2.40, flares in a curve (extra floors: slow at the bottom, fast at the top), sharp corners
LANTERN = [(2.40, 0.49), (2.70, 0.535), (2.95, 0.585), (3.20, 0.65)]
lantern = [R.ring(bm, z, w) for z, w in LANTERN]
R.step(bm, shaft[-1], lantern[0])
for X, Y in zip(lantern[:-1], lantern[1:]):
    R.bridge(bm, X, Y)

# 5. roof: 74 cm slab with a flat underside, steps back to 57, pyramid up to 18 cm, flattened 7 cm top
ROOF = [(3.20, 0.74), (3.312, 0.74), (3.312, 0.57), (3.494, 0.182), (3.564, 0.182)]
roof = [R.ring(bm, z, w) for z, w in ROOF]
R.bridge(bm, lantern[-1], roof[0])
for X, Y in zip(roof[:-1], roof[1:]):
    R.bridge(bm, X, Y)
bm.faces.new(roof[-1])

# 6. recessed details (straight walls, never a ramp): the foot panel touches the lid; windows with a 9-10 cm frame
#    (pick every face BEFORE cutting: the walls of a recess face sideways and would confuse the search)
SIDES = ((0, -1, 0), (1, 0, 0), (0, 1, 0), (-1, 0, 0))
panels = [R.side_faces(bm, 0.0, 0.85, n) for n in SIDES]
windows = [R.side_faces(bm, 2.40, 3.20, n) for n in SIDES]
for f in panels:
    R.recess(bm, f, side=0.07, depth=0.025, bottom=0.11, top=0)
for f in windows:
    R.recess(bm, f, side=0.09, depth=0.03, bottom=0.10, top=0.08)

# 7. weld, bend slightly (a toy is never straight) and check
R.close(bm)
R.bend(bm, 1.0, 3.6, dx=0.07, dy=0.03)
R.close(bm)
R.check(bm)

o = bpy.data.objects.get(NAME)
if o is None:
    o = bpy.data.objects.new(NAME, bpy.data.meshes.new(NAME))
    bpy.context.scene.collection.objects.link(o)
if o.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
bm.to_mesh(o.data)
bm.free()
o.data.update()
