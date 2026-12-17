#!/usr/bin/env python3
"""Batch seam + rest-pose test over every rig spec: ONE command, ONE table.

  python3 tools/vox_batch_seam.py                       5 baserig templates + every cube id in rig.json
  python3 tools/vox_batch_seam.py --spec-dir DIR        every seg.json / rig-*.json in DIR (voxel lane specs)
  python3 tools/vox_batch_seam.py mannequin_apose small giant
  python3 tools/vox_batch_seam.py --json out.json       machine-readable rows too

Each row: id, PASS/FAIL, worst gap (open seam directions of 50 at the extremes), worst clip (cells), and
joint-limit hits across the test poses plus the generic action library (Actions.luau, mode "batch" in
tools/vox_pose_eval.luau). A new rig spec is validated in seconds: vox_batch_seam.py --spec newrig.json.

Spec formats accepted:
  - cube id: character in art/voxel-chars/rig.json built by tools/vox_rig.py (code path C);
  - baserig type name (small/average/tall-lean/broad/giant): synthetic calibration boxes built from
    art/voxel-chars/baserigs.json pivots with the type sleeve - proves the numbers, not a character;
  - seg.json: {id, segments:[{part, boxes:[[x0,x1,y0,y1,z0,z1]]}], pivots} (our segmented format A/B);
  - rig-*.json: {segments:{Name:{parent,joint,pivot_studs,box_size_cells,rest_centre_cells}}} (voxel lane).
A rig passes when the rest checks pass (A-pose arms free, legs straight, seams closed) and no pose in the
batch (test poses + generic actions) has a SEAM, CLIP, LIMIT, SINK or TEXTURE-SEAM flag. Exit 1 on any FAIL."""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import vox_seam  # noqa: E402
from voxlib import U  # noqa: E402

WORK = vox_seam.WORK


def axis_box(p0, p1, thick, sleeve=0.0):
    """Axis-aligned box covering segment p0->p1 (cells), extended sleeve cells toward p0."""
    import numpy as _np
    a, b = _np.array(p0, float), _np.array(p1, float)
    d = a - b
    n = float(_np.linalg.norm(d)) or 1.0
    a2 = a + d / n * sleeve
    lo = _np.minimum(a2, b) - thick / 2
    hi = _np.maximum(a2, b) + thick / 2
    return [float(lo[0]), float(hi[0]), float(lo[1]), float(hi[1]), float(lo[2]), float(hi[2])]


def template_spec(name):
    """Calibration boxes for a baserig type: one axis box per segment from its pivots (cells)."""
    data = json.loads((ROOT / "art/voxel-chars/baserigs.json").read_text())
    t = data["types"][name.replace("-", "_")]
    sl = t["sleeve"]
    th = t["arm_thickness"]
    waist, neck = t["waist"], t["neck"]
    sh = [t["shoulder"][0], t["shoulder"][1], 0.0]
    el = [t["elbow"][0], t["elbow"][1], 0.0]
    wr = [t["wrist"][0], t["wrist"][1], 0.0]
    hand_tip = [wr[0], wr[1] - th, 0.0]
    hip = [t["hip"][0], t["hip"][1], 0.0]
    knee = [t["hip"][0], t["knee"][1], 0.0]
    ankle = [t["hip"][0], t["ankle"][1], 0.0]
    foot_on = [ankle[0], ankle[1], -th]
    half_t = t["torso_half_width"]
    segs = [
        ("LowerTorso", [[-half_t * 0.8, half_t * 0.8, waist - 3, waist + sl, -th, th + sl]]),
        ("UpperTorso", [[-half_t, half_t, waist, neck, -half_t * 0.55, half_t * 0.55]]),
        ("Head", [[-th * 1.4, th * 1.4, neck, t["height"], -th * 1.4, th * 1.4]]),
        ("RightUpperArm", [axis_box(sh, el, th, sl)]),
        ("RightLowerArm", [axis_box(el, wr, th, sl)]),
        ("RightHand", [axis_box(wr, hand_tip, th, sl)]),
        ("LeftUpperArm", [axis_box([-sh[0], sh[1], 0], [-el[0], el[1], 0], th, sl)]),
        ("LeftLowerArm", [axis_box([-el[0], el[1], 0], [-wr[0], wr[1], 0], th, sl)]),
        ("LeftHand", [axis_box([-wr[0], wr[1], 0], [-hand_tip[0], hand_tip[1], 0], th, sl)]),
        ("RightUpperLeg", [axis_box(hip, knee, t["leg_thickness"], sl)]),
        ("RightLowerLeg", [axis_box(knee, ankle, t["leg_thickness"], sl)]),
        ("RightFoot", [axis_box(ankle, foot_on, t["leg_thickness"] * 0.7, sl)]),
        ("LeftUpperLeg", [axis_box([-hip[0], hip[1], 0], [-knee[0], knee[1], 0], t["leg_thickness"], sl)]),
        ("LeftLowerLeg", [axis_box([-knee[0], knee[1], 0], [-ankle[0], ankle[1], 0], t["leg_thickness"], sl)]),
        ("LeftFoot", [axis_box([-ankle[0], ankle[1], 0], [-foot_on[0], ankle[1], -th], t["leg_thickness"] * 0.7, sl)]),
    ]
    def clamp_arm(bb, sgn):
        out = []
        for box in bb:
            x0, x1, y0, y1, z0, z1 = box
            if sgn > 0:
                x0 = max(x0, half_t)
            else:
                x1 = min(x1, -half_t)
            out.append([x0, x1, y0, y1, z0, z1])
        return out
    segs = [(p, clamp_arm(bb, -1 if p.startswith("Left") else 1) if ("Arm" in p or "Hand" in p) else bb) for p, bb in segs]
    h = {"neck": neck, "waist": waist, "shoulder": t["shoulder"], "elbow": t["elbow"], "wrist": t["wrist"],
         "hip": t["hip"], "knee": t["knee"], "ankle": t["ankle"], "z": 0.0}
    boxes = {p: b for p, b in segs}
    cells = {}
    for part, bb in boxes.items():
        cells[part] = vox_seam._subcells(bb)
    spec, _j = vox_seam.spec_from_boxes(cells, boxes, h, f"template-{name}")
    return f"template-{name}", cells, spec, {}


def voxel_lane_spec(path):
    """rig-<type>.json from the voxel lane: segments dict, 1 cell = 0.1 stud, arms rotated about z."""
    data = json.loads(Path(path).read_text())
    segs = data["segments"]
    cells, centres, sizes, pivots = {}, {}, {}, {}
    RES = vox_seam.RES
    for name, s in segs.items():
        part = vox_seam.SEGMENT_ALIASES.get(name, name)
        if part not in vox_seam.PIECE_PARTS:
            continue
        size = np.array(s["box_size_cells"], float)
        centre = np.array(s["rest_centre_cells"], float)
        rot = s.get("rest_rotation") or {}
        pts = []
        steps = [max(1, int(round(size[i] / RES))) for i in range(3)]
        for ix in range(steps[0]):
            for iy in range(steps[1]):
                for iz in range(steps[2]):
                    q = -size / 2 + (np.array([ix, iy, iz]) + 0.5) * RES
                    if rot.get("axis") == "z" and rot.get("deg"):
                        th = math.radians(rot["deg"])
                        q = np.array([q[0] * math.cos(th) - q[1] * math.sin(th), q[0] * math.sin(th) + q[1] * math.cos(th), q[2]])
                    pts.append(centre + q)
        cells[part] = np.unique(np.round(np.array(pts), 3), axis=0)
        centres[part] = centre
        sizes[part] = size
        pivots[part] = np.array(s["pivot_studs"], float) / 0.1
    centres["HumanoidRootPart"] = pivots.get("LowerTorso", np.zeros(3))
    sizes["HumanoidRootPart"] = np.array([2.0, 2.0, 1.0])
    joints = {}
    for name, s in segs.items():
        part = vox_seam.SEGMENT_ALIASES.get(name, name)
        if part not in vox_seam.PIECE_PARTS:
            continue
        jp = pivots[part]
        joints[part] = {"parent": s["parent"],
                        "a": ((jp - centres[s["parent"]]) * U).tolist(),
                        "b": ((jp - centres[part]) * U).tolist()}
    spec = {"id": Path(path).stem, "parts": {k: {"c": (centres[k] * U).tolist(), "s": (sizes[k] * U).tolist()} for k in centres},
            "joints": joints, "axis": {}, "anchors": {}}
    return spec["id"], cells, spec, {}


def rows_spec(path):
    """{spec, rows} from tools/vox_rig.py: cells are the row boxes grouped by their Joint column."""
    data = json.loads(Path(path).read_text())
    spec = data["spec"]
    cells = {}
    for row in data["rows"]:
        part = vox_seam.SEGMENT_ALIASES.get(row[8], row[8])
        if part not in vox_seam.PIECE_PARTS:
            continue
        cx, cy, cz, sx, sy, sz = row[0] / U, row[1] / U, row[2] / U, row[3] / U, row[4] / U, row[5] / U
        box = [[cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, cz - sz / 2, cz + sz / 2]]
        pts = vox_seam._subcells(box)
        cells[part] = np.unique(np.round(np.vstack([cells[part], pts]), 3), axis=0) if part in cells else pts
    return spec["id"], cells, spec, {}


def load_any(arg):
    """-> (id, cells, spec, seams) for a spec file, baserig type, or cube id."""
    p = Path(arg)
    if p.is_file():
        data = json.loads(p.read_text())
        if isinstance(data.get("segments"), dict):
            return voxel_lane_spec(str(p))
        if "spec" in data and "rows" in data:
            return rows_spec(str(p))
        cells, spec, seams, _h = vox_seam.load_segmented(str(p))
        return spec["id"], cells, spec, seams
    data = json.loads((ROOT / "art/voxel-chars/baserigs.json").read_text())
    if arg in data.get("types", {}) or arg.replace("-", "_") in data.get("types", {}):
        return template_spec(arg)
    cells, spec, seams = vox_seam.load_cube(arg)
    return arg, cells, spec, seams


def run_one(arg, mode="batch", extra=None):
    cid, cells, spec, seams = load_any(arg)
    WORK.mkdir(parents=True, exist_ok=True)
    ev = vox_seam.run_eval(spec, WORK / f"batch-eval-{spec['id']}.json", mode, extra)
    res, tex = vox_seam.analyse(cells, spec, ev, seams)
    rest_f = vox_seam.rest_check(cells, spec, ev, seams=seams)
    row = vox_seam.summarise(res, tex, rest_f)
    row = {"id": cid, **row, "poses": len(res),
           "worst": sorted({f"{k} {w} {v}" for r in res.values() for k, w, v, _x in r["flags"]})[:3]}
    return row


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("targets", nargs="*", help="spec files, baserig types, or cube ids (default: 5 templates + rig.json ids)")
    ap.add_argument("--spec-dir", action="append", default=[], help="dir of seg.json / rig-*.json specs (repeatable)")
    ap.add_argument("--json", help="also write rows as JSON here")
    ap.add_argument("--mode", default="batch", help="eval mode: batch (test poses + actions), poses, all")
    ap.add_argument("--actions", help="extra Luau action file (e.g. a retargeted action) evaluated on every spec")
    a = ap.parse_args(argv)
    targets = list(a.targets)
    for d in a.spec_dir:
        files = sorted(Path(d).glob("*.json"))
        targets += [str(f) for f in files if f.name not in ("rig.json", "baserigs.json", "briefs.json", "lineage.json", "manifest.json")]
    if not targets:
        base = json.loads((ROOT / "art/voxel-chars/baserigs.json").read_text())
        targets = list(base["types"].keys())
        hints = json.loads((ROOT / "art/voxel-chars/rig.json").read_text())
        targets += [k for k in hints if not k.startswith("_")]
    rows, t0 = [], time.time()
    print(f"{'id':28} {'result':6} {'gap/50':>6} {'clip':>6} {'limit':>5} {'rest':>4} {'tex':>3}  poses")
    for t in targets:
        try:
            row = run_one(t, a.mode, a.actions)
        except Exception as e:  # keep the table going; a broken spec is a FAIL row, not a crash
            row = {"id": Path(t).stem, "pass": False, "worst_gap": -1, "worst_clip": 0, "limit_hits": 0, "rest": -1, "texture": -1, "flags": 1, "poses": 0, "worst": [f"error: {e}"]}
        rows.append(row)
        print(f"{row['id']:28} {'PASS' if row['pass'] else 'FAIL':6} {row['worst_gap']:>6} {row['worst_clip']:>6} {row['limit_hits']:>5} {row['rest']:>4} {row['texture']:>3}  {row['poses']}  {'; '.join(row.get('worst', []))}")
    print(f"{len(rows)} specs, {sum(r['pass'] for r in rows)} pass, {time.time() - t0:.1f}s")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))
    sys.exit(0 if all(r["pass"] for r in rows) else 1)


if __name__ == "__main__":
    main(sys.argv[1:])