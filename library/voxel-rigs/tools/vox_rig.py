#!/usr/bin/env python3
"""Rig assigner for the voxel humanoids (standard: docs/VOXEL-RIG.md).

  python3 tools/vox_rig.py skycaptain            assign, report, write rig JSON to $W/rig-<id>.json
  python3 tools/vox_rig.py --write [ids]          rebuild src/server/CreatureRig_VoxChars.luau (the rigged rows + joints)
  python3 tools/vox_rig.py skycaptain --preview   also write a group-coloured render ($W/rig-<id>.png)

Takes a finished character (its voxel Grid from tools/voxel_chars.py) and gives every voxel to one R15-named
rig part. Hints per character live in art/voxel-chars/rig.json (cell units, +x is the character's right, y up,
front is -Z; a coordinate is the cell's lower corner, so cell i spans [i, i + 1)):

  neck       y of the lowest cell row of the head
  waist      y where LowerTorso (the hips) ends and UpperTorso begins
  shoulder   [x, y, z?]  right shoulder joint (left is mirrored); same for elbow, wrist, hip, knee, ankle
  arm        [x0, x1, y0, y1, z0, z1]  box holding the right arm (cells), mirrored for the left
  regions    [{ "group": "Cape", "box": [...], "ride": "UpperTorso" }, ...]  first match wins, before the body
  anchors    { "Aura": [x, y, z] }  named points the effects use (no voxels)

Everything else (head above the neck, torso, legs split by the sign of x, then each limb cut at its joints) is
worked out. Nothing here is random."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from voxlib import U, _merge, num  # noqa: E402

HINTS = ROOT / "art/voxel-chars/rig.json"
OUT = ROOT / "src/server/CreatureRig_VoxChars.luau"
WORK = Path(os.environ.get("W", "/home/cayleb/Work/scratch/iter-1216/voxrig-work"))

# Parents before children, as Moves/Pose.PARTS. (part, parent, joint)
PARTS = [
    ("LowerTorso", "HumanoidRootPart", "Root"),
    ("UpperTorso", "LowerTorso", "Waist"),
    ("Head", "UpperTorso", "Neck"),
    ("RightUpperArm", "UpperTorso", "RightShoulder"),
    ("RightLowerArm", "RightUpperArm", "RightElbow"),
    ("RightHand", "RightLowerArm", "RightWrist"),
    ("LeftUpperArm", "UpperTorso", "LeftShoulder"),
    ("LeftLowerArm", "LeftUpperArm", "LeftElbow"),
    ("LeftHand", "LeftLowerArm", "LeftWrist"),
    ("RightUpperLeg", "LowerTorso", "RightHip"),
    ("RightLowerLeg", "RightUpperLeg", "RightKnee"),
    ("RightFoot", "RightLowerLeg", "RightAnkle"),
    ("LeftUpperLeg", "LowerTorso", "LeftHip"),
    ("LeftLowerLeg", "LeftUpperLeg", "LeftKnee"),
    ("LeftFoot", "LeftLowerLeg", "LeftAnkle"),
]
RIDES = {"Cape": "UpperTorso", "Tail": "LowerTorso", "Hair": "Head", "Weapon": "RightHand", "Wings": "UpperTorso"}
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
FILL_LIMIT = 6000  # most cells a void fill may add (a void bigger than this is a hollow design, not a gap)


# ------------------------------------------------------------------ cells
def cells_from_grid(grid):
    """{cell: (hex, neon)} from a voxlib Grid (every cell, hidden ones too)."""
    return dict(grid.v)


def cells_from_rows(rows):
    """{cell: (hex, neon)} from creature rows (the culled boxes); enclosed gaps are filled by fill_voids."""
    cells = {}
    for r in rows:
        x0, y0, z0 = (round((r[i] - r[i + 3] / 2) / U) for i in range(3))
        for dx in range(round(r[3] / U)):
            for dy in range(round(r[4] / U)):
                for dz in range(round(r[5] / U)):
                    cells[(x0 + dx, y0 + dy, z0 + dz)] = (r[6], bool(r[7]) if len(r) > 7 else False)
    return fill_voids(cells)


def fill_voids(cells):
    """Solid-fill enclosed empty cells with the colour of their nearest filled neighbour, so a cut through a limb
    shows a solid face instead of a hollow."""
    lo = [min(c[i] for c in cells) - 1 for i in range(3)]
    hi = [max(c[i] for c in cells) + 2 for i in range(3)]
    outside = {tuple(lo)}
    stack = [tuple(lo)]
    while stack:
        p = stack.pop()
        for d in SIDES:
            q = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
            if q in outside or q in cells:
                continue
            if any(q[i] < lo[i] or q[i] >= hi[i] for i in range(3)):
                continue
            outside.add(q)
            stack.append(q)
    voids = [
        (x, y, z)
        for x in range(lo[0], hi[0])
        for y in range(lo[1], hi[1])
        for z in range(lo[2], hi[2])
        if (x, y, z) not in cells and (x, y, z) not in outside
    ]
    if len(voids) > FILL_LIMIT:
        return cells
    out = dict(cells)
    for _ in range(8):  # grow the colour inward, layer by layer
        todo = [p for p in voids if p not in out]
        if not todo:
            break
        grown = {}
        for p in todo:
            for d in SIDES:
                q = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
                if q in out:
                    grown[p] = (out[q][0], False)
                    break
        out.update(grown)
    return out


# ------------------------------------------------------------------ hints
def load_hints(cid):
    data = json.loads(HINTS.read_text()) if HINTS.exists() else {}
    if cid not in data:
        raise SystemExit(f"no rig hints for {cid} in {HINTS}")
    return data[cid]


def _v3(p, z):
    return np.array([p[0], p[1], p[2] if len(p) > 2 else z], dtype=float)


def mirror_box(b):
    return [-b[1], -b[0], b[2], b[3], b[4], b[5]]


def in_box(c, b):
    return b[0] <= c[0] < b[1] and b[2] <= c[1] < b[3] and b[4] <= c[2] < b[5]


def joints_of(h):
    """Joint points by Pose joint name; right-side hints are mirrored for the left."""
    z = h.get("z", 0.0)
    out = {}
    for key, names in (
        ("shoulder", ("RightShoulder", "LeftShoulder")),
        ("elbow", ("RightElbow", "LeftElbow")),
        ("wrist", ("RightWrist", "LeftWrist")),
        ("hip", ("RightHip", "LeftHip")),
        ("knee", ("RightKnee", "LeftKnee")),
        ("ankle", ("RightAnkle", "LeftAnkle")),
    ):
        p = _v3(h[key], z)
        out[names[0]] = p
        out[names[1]] = p * np.array([-1, 1, 1])
    out["Waist"] = np.array([0.0, h["waist"], z])
    out["Neck"] = np.array([0.0, h["neck"], z])
    out["Root"] = np.array([0.0, h["waist"], z])
    return out


# ------------------------------------------------------------------ assignment
def _unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else np.array([0.0, -1.0, 0.0])


def assign(cells, h):
    """{cell: (rig part, group or None)}."""
    J = joints_of(h)
    out = {}
    arm_box = {"Right": h["arm"], "Left": h.get("armL", mirror_box(h["arm"]))}
    regions = h.get("regions", [])
    seg = {}
    for side in ("Right", "Left"):
        s, e, w = J[side + "Shoulder"], J[side + "Elbow"], J[side + "Wrist"]
        d0, d1 = _unit(e - s), _unit(w - e)
        seg[side] = {"elbow": (e, _unit(d0 + d1)), "wrist": (w, d1)}
        hp, kn, an = J[side + "Hip"], J[side + "Knee"], J[side + "Ankle"]
        l0, l1 = _unit(kn - hp), _unit(an - kn)
        seg[side + "Leg"] = {"knee": (kn, _unit(l0 + l1))}
    neck_y, waist_y = h["neck"], h["waist"]
    hip_y = h["hip"][1]
    ankle_y = h["ankle"][1]
    for c in cells:
        p = np.array(c, dtype=float) + 0.5
        done = None
        for region in regions:
            if in_box(c, region["box"]):
                done = (region.get("ride") or RIDES.get(region.get("group"), "UpperTorso"), region.get("group"))
                break
        if done:
            out[c] = done
            continue
        side = None
        for sd in ("Right", "Left"):
            if in_box(c, arm_box[sd]):
                side = sd
        if side:
            elbow, en = seg[side]["elbow"]
            wrist, wn = seg[side]["wrist"]
            if np.dot(p - wrist, wn) >= 0:
                part = side + "Hand"
            elif np.dot(p - elbow, en) >= 0:
                part = side + "LowerArm"
            else:
                part = side + "UpperArm"
            out[c] = (part, None)
        elif c[1] >= neck_y:
            out[c] = ("Head", None)
        elif c[1] >= waist_y:
            out[c] = ("UpperTorso", None)
        elif c[1] >= hip_y:
            out[c] = ("LowerTorso", None)
        else:
            side = "Right" if p[0] >= 0 else "Left"
            knee, kn = seg[side + "Leg"]["knee"]
            if c[1] < ankle_y:
                part = side + "Foot"
            elif np.dot(p - knee, kn) >= 0:
                part = side + "LowerLeg"
            else:
                part = side + "UpperLeg"
            out[c] = (part, None)
    return out


# ------------------------------------------------------------------ rows and rig spec
COVER_R = 2.6  # cells from a pivot: the parent rows copied into the child as its joint cover


def joint_covers(cells, owner, h):
    """Copies of the parent segment's cells within COVER_R of each pivot, riding the child segment.
    At rest they coincide with the parent's own cells (same colours, nothing changes visually);
    when the child rotates they swing over the outside of the bend, hiding the wedge gap that a
    bare cube cut opens. Cover cells may duplicate a cell the child already owns."""
    J = joints_of(h)
    covers = {}
    by_part = {}
    for c, (part, _g) in owner.items():
        by_part.setdefault(part, []).append(c)
    for part, parent, joint in PARTS:
        if joint == "Root" or parent not in by_part:
            continue
        jp = J[joint]
        for c in by_part[parent]:
            if np.linalg.norm(np.array(c, dtype=float) + 0.5 - jp) <= COVER_R:
                covers.setdefault(c, []).append((part, owner[c][1]))
    return covers


def rig_rows(cells, owner, covers=None):
    """Merged boxes per (part, group, colour); cells whose six neighbours all belong to the same part are hidden
    (wildcards for the merge), the rest stay because a moving neighbour can uncover them."""
    keep, interior = {}, set()
    for c, (hexc, neon) in cells.items():
        own = owner[c]
        if all(owner.get((c[0] + d[0], c[1] + d[1], c[2] + d[2])) == own for d in SIDES):
            interior.add(c)
        else:
            keep[c] = (hexc, neon, own[0], own[1])
    rows = []
    for (x, y, z), (w, h, d), (hexc, neon, part, group) in _merge(keep, interior):
        rows.append(
            [
                round((x + w / 2) * U, 3),
                round((y + h / 2) * U, 3),
                round((z + d / 2) * U, 3),
                round(w * U, 3),
                round(h * U, 3),
                round(d * U, 3),
                hexc,
                bool(neon),
                part,
                group,
            ]
        )
    if covers:
        ckeep = {}
        for c, riders in covers.items():
            hexc, neon = cells[c]
            for part, group in riders:
                if owner[c][0] == part:
                    continue  # the child already owns this cell; its normal row covers it
                ckeep[(c, part)] = (hexc, neon, part, group)
        merged = {}
        for (c, part), v in ckeep.items():
            merged.setdefault(part, {})[c] = v
        for part, keep_part in merged.items():
            for (x, y, z), (w, hh, d), (hexc, neon, _p, group) in _merge(keep_part, set()):
                rows.append(
                    [
                        round((x + w / 2) * U, 3),
                        round((y + hh / 2) * U, 3),
                        round((z + d / 2) * U, 3),
                        round(w * U, 3),
                        round(hh * U, 3),
                        round(d * U, 3),
                        hexc,
                        bool(neon),
                        part,
                        group,
                    ]
                )
    rows.sort(key=lambda r: (r[8], r[1], r[2], r[0]))
    return rows


def spec_of(cid, owner, h):
    """The rig as data: part boxes (centre, size), joint attachments, rest axes, anchors. Creature units."""
    J = joints_of(h)
    boxes = {}
    for c, (part, _g) in owner.items():
        b = boxes.setdefault(part, [c[0], c[0] + 1, c[1], c[1] + 1, c[2], c[2] + 1])
        b[0], b[1] = min(b[0], c[0]), max(b[1], c[0] + 1)
        b[2], b[3] = min(b[2], c[1]), max(b[3], c[1] + 1)
        b[4], b[5] = min(b[4], c[2]), max(b[5], c[2] + 1)
    centre, size = {}, {}
    for part, _parent, joint in PARTS:
        if part in boxes:
            b = boxes[part]
            centre[part] = np.array([(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2])
            size[part] = np.array([b[1] - b[0], b[3] - b[2], b[5] - b[4]], dtype=float)
        else:
            centre[part] = J[joint]
            size[part] = np.array([1.0, 1.0, 1.0])
    centre["HumanoidRootPart"] = centre["LowerTorso"].copy()
    size["HumanoidRootPart"] = np.array([2.0, 2.0, 1.0])
    joints = {}
    for part, parent, joint in PARTS:
        jp = centre["LowerTorso"] if joint == "Root" else J[joint]
        joints[part] = {"parent": parent, "a": (jp - centre[parent]) * U, "b": (jp - centre[part]) * U}
        lim = h.get("limits", {}).get(part)
        if lim is not None:
            joints[part]["limit"] = float(lim)
    axis = {}
    for side in ("Right", "Left"):
        for part, a, b in (
            (side + "UpperArm", side + "Shoulder", side + "Elbow"),
            (side + "LowerArm", side + "Elbow", side + "Wrist"),
            (side + "UpperLeg", side + "Hip", side + "Knee"),
            (side + "LowerLeg", side + "Knee", side + "Ankle"),
        ):
            d = _unit(J[b] - J[a])
            if d[1] > -0.9999:
                axis[part] = d
    anchors = {k: _v3(v, h.get("z", 0.0)) * U for k, v in h.get("anchors", {}).items()}
    limits = {k: float(v) for k, v in h.get("limits", {}).items()}
    return {
        "id": cid,
        "parts": {k: {"c": (centre[k] * U).tolist(), "s": (size[k] * U).tolist()} for k in centre},
        "joints": {
            k: {"parent": v["parent"], "a": v["a"].tolist(), "b": v["b"].tolist(), **({"limit": v["limit"]} if "limit" in v else {})}
            for k, v in joints.items()
        },
        "axis": {k: v.tolist() for k, v in axis.items()},
        "anchors": {k: v.tolist() for k, v in anchors.items()},
        "limits": limits,
    }


def report(cid, cells, owner):
    counts = {}
    for _c, (part, group) in owner.items():
        counts[group or part] = counts.get(group or part, 0) + 1
    empty = [p for p, _a, _b in PARTS if p not in {v[0] for v in owner.values()}]
    lines = [f"{cid}: {len(cells)} cells -> " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))]
    if empty:
        lines.append(f"  EMPTY rig parts (will be tiny stand-ins): {', '.join(empty)}")
    return lines


# ------------------------------------------------------------------ preview
PALETTE = {
    "Head": "#E8C547",
    "UpperTorso": "#4C8DF6",
    "LowerTorso": "#2B4FA8",
    "RightUpperArm": "#E4572E",
    "RightLowerArm": "#F6A04D",
    "RightHand": "#FFE0A3",
    "LeftUpperArm": "#2E9E5B",
    "LeftLowerArm": "#7BD389",
    "LeftHand": "#D1F5D3",
    "RightUpperLeg": "#B04BD1",
    "RightLowerLeg": "#D98BEA",
    "RightFoot": "#F0C8F8",
    "LeftUpperLeg": "#16A6A6",
    "LeftLowerLeg": "#5ED3D3",
    "LeftFoot": "#B8F2F2",
}
GROUP_COLOUR = {"Cape": "#C0392B", "Tail": "#8E44AD", "Hair": "#2C3E50", "Weapon": "#F39C12", "Wings": "#7F8C8D"}


def preview(owner, path):
    import voxel_render
    from PIL import Image

    rows = []
    for c, (part, group) in owner.items():
        col = GROUP_COLOUR.get(group, "#999999") if group else PALETTE.get(part, "#888888")
        rows.append([(c[0] + 0.5) * U, (c[1] + 0.5) * U, (c[2] + 0.5) * U, U, U, U, col, False])
    tiles = [voxel_render.render(rows, yaw=yaw, pitch=8.0, size=480) for yaw in (0, 35, 90, 180)]
    sheet = Image.new("RGBA", (480 * len(tiles), 480), (30, 30, 36, 255))
    for i, t in enumerate(tiles):
        sheet.alpha_composite(t.convert("RGBA"), (i * 480, 0))
    sheet.convert("RGB").save(path)


# ------------------------------------------------------------------ lua
def _vec(v):
    return "{ " + ", ".join(num(x) for x in v) + " }"


def lua_block(spec, rows):
    L = [f"    {spec['id']} = {{", "        rows = {"]
    for r in rows:
        tail = ", true" if r[7] else ", false"
        grp = f', "{r[9]}"' if r[9] else ""
        L.append("            { " + ", ".join(num(v) for v in r[:6]) + f', "{r[6]}"{tail}, "{r[8]}"{grp} }},')
    L.append("        },")
    L.append("        parts = {")
    for k in sorted(spec["parts"]):
        p = spec["parts"][k]
        L.append(f"            {k} = {{ c = {_vec(p['c'])}, s = {_vec(p['s'])} }},")
    L.append("        },")
    L.append("        joints = {")
    for k in sorted(spec["joints"]):
        j = spec["joints"][k]
        lim = f', limit = {num(j["limit"])}' if j.get("limit") is not None else ""
        L.append(f'            {k} = {{ parent = "{j["parent"]}", a = {_vec(j["a"])}, b = {_vec(j["b"])}{lim} }},')
    L.append("        },")
    L.append("        axis = {")
    for k in sorted(spec["axis"]):
        L.append(f"            {k} = {_vec(spec['axis'][k])},")
    L.append("        },")
    L.append("        anchors = {")
    for k in sorted(spec["anchors"]):
        L.append(f"            {k} = {_vec(spec['anchors'][k])},")
    L.append("        },")
    L.append("    },")
    return L


def build(cid):
    if cid.startswith("mannequin"):
        import vox_mannequin

        cells = cells_from_grid(vox_mannequin.mannequin(0 if cid == "mannequin" else 5 if cid == "mannequin_apose" else 2))
    else:
        import voxel_chars  # noqa: F401  (registers every character)
        from voxkit import CHARS

        cells = cells_from_grid(CHARS[cid]())
    h = load_hints(cid)
    owner = assign(cells, h)
    return cells, owner, rig_rows(cells, owner, joint_covers(cells, owner, h)), spec_of(cid, owner, h)


def main(argv):
    flags = {a for a in argv if a.startswith("--")}
    ids = [a for a in argv if not a.startswith("--")]
    WORK.mkdir(parents=True, exist_ok=True)
    if "--write" in flags and not ids:
        ids = [k for k in json.loads(HINTS.read_text()) if not k.startswith("_")]
    if not ids:
        sys.exit(__doc__)
    blocks = []
    for cid in ids:
        cells, owner, rows, spec = build(cid)
        for line in report(cid, cells, owner):
            print(line)
        print(f"  rows {len(rows)} (rig parts used: {len({r[8] for r in rows})})")
        (WORK / f"rig-{cid}.json").write_text(json.dumps({"spec": spec, "rows": rows}))
        if "--preview" in flags:
            preview(owner, WORK / f"rig-{cid}.png")
            print(f"  preview {WORK / f'rig-{cid}.png'}")
        blocks += lua_block(spec, rows)
    if "--write" in flags:
        text = [
            "-- Generated by tools/vox_rig.py (rig hints: art/voxel-chars/rig.json); edit those, not this.",
            "-- Rows as CreatureData plus the rig part each box rides and an optional group (Cape, Hair, ...).",
            "return {",
            *blocks,
            "}",
        ]
        OUT.write_text("\n".join(text) + "\n")
        os.system(f"stylua {OUT}")
        print("wrote", OUT, ids)


if __name__ == "__main__":
    main(sys.argv[1:])