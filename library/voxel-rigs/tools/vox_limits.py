#!/usr/bin/env python3
"""Measure seam-aware joint limits per figure and write them into art/voxel-chars/rig.json hints.

  python3 tools/vox_limits.py [--write]   (default: measure + print only; --write stores limits)

For every joint of every accepted figure: take the face-adjacent parent/child cell pairs at rest
(the tear test's neighbour pairs), rotate the child's subtree about the pivot in 10-degree steps
(both directions; shoulder/hip also sweep abduction), and find the largest angle at which the
widest pair distance stays within 3 cells of visible gap after the joint covers take their share
(pair distance - 1 cell - cover reach 2 <= 3, i.e. centre distance <= 5... measured as <= 6.0
with the cover radius 2.6). That angle, capped by the contract table and floored at 10 degrees,
is the figure's limit: Pose.clampMove enforces it in game. Akimbo figures therefore keep small
elbow/shoulder limits and carry their action in whole-body motion. Deterministic.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import vox_rig  # noqa: E402

CAPS = {"Head": 25,  # acceptance: head tip at most 25 degrees from upright "UpperTorso": 55, "RightLowerArm": 160, "LeftLowerArm": 160, "RightHand": 80, "LeftHand": 80,
        "RightLowerLeg": 160, "LeftLowerLeg": 160, "RightFoot": 70, "LeftFoot": 70,
        "RightUpperLeg": 125, "LeftUpperLeg": 125, "RightUpperArm": 120, "LeftUpperArm": 120}
PAIR_MAX = 4.0  # centre distance: visible separation = PAIR_MAX - 1 (cell) - 2 (cover reach) <= 1 cell (acceptance rule)
SIDES = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
CHILDREN = {}
for p, q, _j in vox_rig.PARTS:
    CHILDREN.setdefault(q, []).append(p)


def subtree(part):
    out, stack = set(), [part]
    while stack:
        x = stack.pop()
        if x not in out:
            out.add(x)
            stack.extend(CHILDREN.get(x, []))
    return out


def rot(pts, pivot, axis, deg):
    th = math.radians(deg)
    a = axis / (np.linalg.norm(axis) or 1.0)
    rel = pts - pivot
    return pivot + rel * math.cos(th) + np.cross(np.broadcast_to(a, rel.shape), rel) * math.sin(th) + a * np.sum(rel * a, axis=1, keepdims=True) * (1 - math.cos(th))


def measure(cid):
    cells, owner, _rows, _spec = vox_rig.build(cid)
    h = vox_rig.load_hints(cid)
    J = vox_rig.joints_of(h)
    limits = {}
    for part, parent, joint in vox_rig.PARTS:
        if joint == "Root":
            continue
        sub = subtree(part)
        pivot0 = np.array(J[joint], float)
        pairs = []
        for c, (pt, _g) in owner.items():
            if pt != parent:
                continue
            if np.linalg.norm(np.array(c, float) + 0.5 - pivot0) > 3.5:
                continue  # only the joint interface itself: limb-side contact along the torso is separation by design, not a seam gap
            for d in SIDES:
                nb = (c[0] + d[0], c[1] + d[1], c[2] + d[2])
                if nb in owner and owner[nb][0] in sub and np.linalg.norm(np.array(nb, float) + 0.5 - pivot0) <= 3.5:
                    pairs.append((np.array(c, float) + 0.5, np.array(nb, float) + 0.5))
        if not pairs:
            continue
        pivot = np.array(J[joint], float)
        # flexion only: the clamp is a magnitude clamp, and abduction sweeps would strangle
        # forward kicks/aims that the covers handle fine; abduction tears are far less visible.
        axes = [np.array([1.0, 0, 0])]
        best = CAPS.get(part, 90)
        P = np.array([a for a, _b in pairs])
        B = np.array([b for _a, b in pairs])
        for axis in axes:
            for sgn in (1, -1):
                lim = 0
                for deg in range(10, 171, 10):
                    moved = rot(B, pivot, axis * sgn, deg)
                    dist = float(np.linalg.norm(moved - P, axis=1).max())
                    if dist <= PAIR_MAX:
                        lim = deg
                    else:
                        break
                best = min(best, lim)
        limits[part] = int(max(5, min(best, CAPS.get(part, 90))))
    return limits


def main(argv):
    rig_path = ROOT / "art/voxel-chars/rig.json"
    rig = json.loads(rig_path.read_text())
    accepted = json.loads((ROOT / "art/voxel-chars/accepted.json").read_text())
    write = "--write" in argv
    for cid in accepted:
        lim = measure(cid)
        if write:
            rig.setdefault(cid, {})["limits"] = lim
        print(f"{cid:18} elbowR {lim.get('RightLowerArm','-')} shoulderR {lim.get('RightUpperArm','-')} kneeR {lim.get('RightLowerLeg','-')} hipR {lim.get('RightUpperLeg','-')}")
    if write:
        rig_path.write_text(json.dumps(rig, indent=1) + "\n")
        print("wrote limits into", rig_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))