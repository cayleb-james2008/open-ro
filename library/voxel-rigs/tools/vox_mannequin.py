"""A plain voxel mannequin in the house proportions (chibi hero: boots, legs, trunks, torso, big head, straight
arms with fists) used to calibrate the rig tools (tools/vox_rig.py, tools/vox_tear.py) and as the retarget
reference for tools/vox_mocap.py. Not a card; it is never written to the game's creature data."""
from __future__ import annotations

from voxkit import Grid, ramp


def mannequin(arm_out=0):
    """arm_out: cells the arm drifts outward over its length (0 = hanging straight; 2 = a gentle A-pose)."""
    g = Grid("mannequin")
    B, R, S = ramp("#4C6EF5"), ramp("#E8590C"), ramp("#F2C39B")
    g.sym(1, 6, 0, 4, -4, 3, R["base"], rounded=1, edges="vert")  # boots
    g.sym(1, 6, 4, 14, -3, 3, B["deep"])  # legs
    g.rbox(-6, 6, 12, 19, -4, 4, R["base"], r=1, edges="vert")  # trunks
    g.rbox(-6, 6, 19, 25, -4, 4, B["base"], r=1, edges="vert")  # waist and chest
    g.rbox(-8, 8, 25, 32, -4, 4, B["base"], r=1, edges="top")  # shoulders
    g.box(-2, 2, 32, 33, -2, 2, S["shade"])  # neck
    for s in (1, -1):  # arms: straight (or a small A), fists below
        for i, y in enumerate(range(31, 17, -1)):
            xs = 8 + round(arm_out * i / 13)
            x0, x1 = (xs, xs + 5) if s == 1 else (-xs - 5, -xs)
            g.box(x0, x1, y, y + 1, -2, 3, B["base"])
        fx = 8 + arm_out - 1
        fx0, fx1 = (fx, fx + 7) if s == 1 else (-fx - 7, -fx)
        g.rbox(fx0, fx1, 11, 18, -3, 4, S["base"], r=1)
    g.rbox(-6, 6, 33, 45, -6, 6, S["base"], r=1, edges="all")  # head
    g.rbox(-7, 7, 42, 47, -6, 7, "#24202B", r=1, edges="top")  # hair
    g.stamp(4, 40, -6, [".KK..KK.", ".KK..KK."], {"K": "#15121C"})  # eyes
    return g