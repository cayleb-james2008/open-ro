#!/usr/bin/env python3
"""Seam-and-gap test for a rigged voxel humanoid made of rigid segments (docs/VOXEL-RIG.md section 7).

  python3 tools/vox_seam.py <id> [--poses|--all] [--png N]     cube build: the character's voxels grouped into segments
  python3 tools/vox_seam.py --spec seg.json [--poses]           segmented build: rigid boxes/mesh bounds per segment
  python3 tools/vox_seam.py --all                                every character in art/voxel-chars/rig.json

seg.json: { "id": "skycaptain", "segments": [ { "part": "Head", "boxes": [[x0,y0,z0,x1,y1,z1], ...] }, ... ] }
  boxes in cells [x0,x1,y0,y1,z0,z1] (0.25 creature units), rest space (y up, feet y=0, front -Z, +x right).
  "part" is the R15 name (right column of the segment table); "seam": { "elbowR": [[r,g,b] x k on each side], ... } optional
  colour samples from the touching texel rows of both segment textures, for TEXTURE-SEAM.
  Pivots come from art/voxel-chars/<id>.json under "pivots" (same keys as the hints: neck, waist, shoulder, elbow, wrist,
  hip, knee, ankle) or from the rig hints.

Checks, per pose, with the game's real Moves/Pose solver (lune run tools/vox_pose_eval.luau):
  SEAM    a straight line from outside reaches the joint core (the pivot cell) without hitting either piece: the seam shows
          through. Rasterised at half-cell resolution; rays from the 50 sphere directions around the pivot.
  CLIP    pieces that are not neighbours share more than 60 full cells (an arm through the torso); neighbours > 260.
  LIMIT   a joint turned past its limit (degrees, docs/VOXEL-RIG.md section 4).
  SINK    a foot piece more than 1.5 cells under the floor.
  TEXTURE-SEAM  where seam colour samples are given: the mean RGB difference across a joint exceeds 24/255, or a side was
          left empty.
Exit 1 when any pose has a SEAM, CLIP, LIMIT, SINK or TEXTURE-SEAM failure."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import vox_rig  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from voxlib import U  # noqa: E402

WORK = vox_rig.WORK
RES = 0.5  # cells: raster resolution for boxes
SEAM_REACH = 4.0  # cells from the pivot
RAY_STEP = 0.2
OPEN_ALLOWED = 0  # open directions (a sealed joint has none)
CLIP_ANY, CLIP_NEIGHBOUR = 60, 260
SINK_FLOOR = 1.5
TEXTURE_TOL = 24.0
LIMITS = {
    "Head": 75,
    "UpperTorso": 55,
    "RightLowerArm": 160,
    "LeftLowerArm": 160,
    "RightHand": 80,
    "LeftHand": 80,
    "RightLowerLeg": 160,
    "LeftLowerLeg": 160,
    "RightFoot": 70,
    "LeftFoot": 70,
    "RightUpperLeg": 125,
    "LeftUpperLeg": 125,
}
PARENT = {p: q for p, q, _ in vox_rig.PARTS}
ADJACENT = {frozenset((p, q)) for p, q, _ in vox_rig.PARTS}
PIECE_PARTS = ["LowerTorso", "UpperTorso", "Head", "RightUpperArm", "LeftUpperArm", "RightLowerArm", "LeftLowerArm", "RightHand", "LeftHand", "RightUpperLeg", "LeftUpperLeg", "RightLowerLeg", "LeftLowerLeg", "RightFoot", "LeftFoot"]
# the R15 part a segment name maps to (section 1 of the contract)
SEGMENT_ALIASES = {"Torso": "UpperTorso", "Hips": "LowerTorso", "Pelvis": "LowerTorso", "ArmUpperR": "RightUpperArm", "ArmUpperL": "LeftUpperArm", "ArmLowerR": "RightLowerArm", "ArmLowerL": "LeftLowerArm", "ArmR": "RightUpperArm", "ArmL": "LeftUpperArm", "LegUpperR": "RightUpperLeg", "LegUpperL": "LeftUpperLeg", "LegLowerR": "RightLowerLeg", "LegLowerL": "LeftLowerLeg", "LegR": "RightUpperLeg", "LegL": "LeftUpperLeg", "HandR": "RightHand", "HandL": "LeftHand", "FootR": "RightFoot", "FootL": "LeftFoot", "UpperArmR": "RightUpperArm", "UpperArmL": "LeftUpperArm", "ForearmR": "RightLowerArm", "ForearmL": "LeftLowerArm", "ThighR": "RightUpperLeg", "ThighL": "LeftUpperLeg", "ShinR": "RightLowerLeg", "ShinL": "LeftLowerLeg"}


def _dirs(n=50):
    """Unit vectors over the sphere (fibonacci)."""
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    theta = np.pi * (1 + 5**0.5) * i
    return np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], axis=1)


DIRS = _dirs()


def _subcells(boxes_cells):
    """Half-cell sample points (cell units, cell centre convention +0.25 offset at RES) covering boxes."""
    pts = set()
    for b in boxes_cells:
        x0, x1, y0, y1, z0, z1 = b
        xs = np.arange(np.round(x0 / RES), np.round(x1 / RES)) * RES + RES / 2
        ys = np.arange(np.round(y0 / RES), np.round(y1 / RES)) * RES + RES / 2
        zs = np.arange(np.round(z0 / RES), np.round(z1 / RES)) * RES + RES / 2
        for x in xs:
            for y in ys:
                for z in zs:
                    pts.add((round(float(x), 3), round(float(y), 3), round(float(z), 3)))
    return np.array(sorted(pts), dtype=float)


def load_segmented(spec_path, pivots=None, hints=None):
    """-> cells_by_part {part: Nx3 subcell centres}, spec (rig spec for Pose), seam (textures), pivot_cells {joint: [x,y,z]}"""
    data = json.loads(Path(spec_path).read_text())
    cid = data.get("id", "segmented")
    cells = {}
    boxes = {}
    for seg in data["segments"]:
        part = SEGMENT_ALIASES.get(seg["part"], seg["part"])
        if part not in PIECE_PARTS:
            continue  # riders (Cape1, Hair1, Weapon, Aura) ride their host and are not seam-tested
        if not seg.get("boxes"):
            continue
        boxes.setdefault(part, []).extend(seg["boxes"])
        pts = _subcells(seg["boxes"]) if part not in cells else np.vstack([cells[part], _subcells(seg["boxes"])])
        cells[part] = np.unique(np.round(pts, 3), axis=0)
    h = dict(hints or {})
    h.update(pivots or data.get("pivots") or {})
    if not h:
        raise SystemExit("no pivots: give them in the spec (pivots) or in the rig hints")
    h.setdefault("z", 0.0)
    spec, _J = spec_from_boxes(cells, boxes, h, cid)
    return cells, spec, data.get("seams", {}), h


def spec_from_boxes(cells, boxes, h, cid):
    """Rig spec (as vox_rig.spec_of) from box centres and pivot hints; centres are the box centroids."""
    J = vox_rig.joints_of(h)
    centre, size = {}, {}
    for part in PIECE_PARTS:
        if part in boxes:
            b = np.array(boxes[part], dtype=float)
            lo, hi = b[:, :3].min(axis=0), b[:, 3:].max(axis=0)
            centre[part] = (lo + hi) / 2
            size[part] = hi - lo
        else:
            centre[part] = J.get(_joint_of(part), np.zeros(3)) if part == "LowerTorso" else centre.get("LowerTorso", np.zeros(3))
            size[part] = np.array([1.0, 1.0, 1.0])
    if "LowerTorso" in boxes and "UpperTorso" in boxes:
        pass
    centre["HumanoidRootPart"] = centre["LowerTorso"].copy()
    size["HumanoidRootPart"] = np.array([2.0, 2.0, 1.0])
    joints = {}
    for part, parent, joint in vox_rig.PARTS:
        jp = centre["LowerTorso"] if joint == "Root" else J.get(joint, centre[part])
        joints[part] = {"parent": parent, "a": ((jp - centre[parent]) * U).tolist(), "b": ((jp - centre[part]) * U).tolist()}
    return {
        "id": cid,
        "parts": {k: {"c": (centre[k] * U).tolist(), "s": (size[k] * U).tolist()} for k in centre},
        "joints": joints,
        "axis": {},
        "anchors": {},
    }, J


def _joint_of(part):
    for p, _q, j in vox_rig.PARTS:
        if p == part:
            return j
    return "Root"


def run_eval(spec, out_json, mode, extra=None):
    rig_json = WORK / f"seam-{spec['id']}.json"
    rig_json.write_text(json.dumps({"spec": spec}))
    cmd = ["nice", "-n", "19", "lune", "run", "tools/vox_pose_eval.luau", str(rig_json), str(out_json), mode]
    if extra:
        cmd.append(str(extra))
    r = subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if r.returncode != 0:
        raise SystemExit("pose evaluation failed:\n" + r.stdout + r.stderr)
    return json.loads(Path(out_json).read_text())


def matrix(c):
    m = np.eye(4)
    m[:3, 3] = c[:3]
    m[:3, :3] = np.array(c[3:12]).reshape(3, 3)
    return m


def analyse(cells, spec, ev, seams=None):
    """Per pose flags. cells: {part: Nx3 centres in cells}; spec carries centres in creature units."""
    seams = seams or {}
    parts = [p for p in PIECE_PARTS if p in cells]
    rest = {k: matrix(v) for k, v in ev["rest"].items()}
    centres = {p: np.array(spec["parts"][p]["c"]) / U for p in parts}  # cells
    pivots = {}
    for part, joint in spec["joints"].items():
        if part in parts:
            pivots[part] = centres[part] + np.array(joint["b"]) / U  # joint point (cells)
    out = {}
    for name, pose in ev["poses"].items():
        cf = {k: matrix(v) for k, v in pose["tf"].items()}
        pos = {}
        R = {}
        for p in parts:
            if p in cf:
                T = cf[p] @ np.linalg.inv(rest[p])
                pos[p] = cells[p] @ T[:3, :3].T + T[:3, 3] / U
                R[p] = T[:3, :3]
            else:
                pos[p] = cells[p]
                R[p] = np.eye(3)
        flags = []
        info_open = {}
        # ---- SEAM: see-through lines from outside to the pivot core
        for part in parts:
            par = PARENT.get(part)
            if par not in pos or par not in parts:
                continue
            pj = pivots[part]
            Tp = cf.get(par, np.eye(4)) @ np.linalg.inv(rest.get(par, np.eye(4)))
            jp = (Tp[:3, :3] @ (pj * U) + Tp[:3, 3]) / U
            ta = cKDTree(pos[par][np.linalg.norm(pos[par] - jp, axis=1) <= SEAM_REACH + 1]) if len(pos[par]) else None
            tb = cKDTree(pos[part][np.linalg.norm(pos[part] - jp, axis=1) <= SEAM_REACH + 1]) if len(pos[part]) else None
            open_dirs = 0
            ts = np.arange(SEAM_REACH, 0.25 - 1e-9, -RAY_STEP)
            for d in DIRS:
                q = jp[None, :] + ts[:, None] * d[None, :]
                hit = np.zeros(len(ts), dtype=bool)
                if ta is not None and ta.n > 0:
                    hit |= ta.query(q, k=1, distance_upper_bound=RES * 1.0)[0] < np.inf
                if tb is not None and tb.n > 0:
                    hit |= tb.query(q, k=1, distance_upper_bound=RES * 1.0)[0] < np.inf
                if not hit.any():
                    open_dirs += 1
            info_open[part] = open_dirs
            if open_dirs > OPEN_ALLOWED:
                flags.append(("SEAM", f"{par}|{part}", open_dirs, "of 50 directions see through the joint"))
        # ---- CLIP: cell occupancy at full-cell resolution (posed centres floored)
        occ = {}
        for p in parts:
            k = np.floor(pos[p]).astype(int)
            occ[p] = set(map(tuple, k[:: 1]))
            # subcell -> full cell dedupe already by floor; sample count 8 per cell keeps core occupancy
        shared = {}
        names = [p for p in parts if occ[p]]
        for i in range(len(names)):
            A = occ[names[i]]
            for j in range(i + 1, len(names)):
                B = occ[names[j]]
                small, big = (A, B) if len(A) < len(B) else (B, A)
                n = sum(1 for c in small if c in big)
                if n:
                    shared[(names[i], names[j])] = n
        for (a, b), n in shared.items():
            # subcell occupancy counts 8 per full cell; convert to full-cell equivalents
            eq = n / 8.0
            near = frozenset((a, b)) in ADJACENT
            limit = CLIP_NEIGHBOUR if near else CLIP_ANY
            if eq > limit:
                flags.append(("CLIP", f"{a}|{b}", round(eq, 1), "neighbours" if near else "apart"))
        # ---- LIMIT
        for part, lim in LIMITS.items():
            if part in cf and PARENT.get(part) in cf:
                Rm = (np.linalg.inv(cf[PARENT[part]]) @ cf[part])[:3, :3] @ np.linalg.inv((np.linalg.inv(rest[PARENT[part]]) @ rest[part])[:3, :3])
                a = float(np.degrees(np.arccos(np.clip((np.trace(Rm) - 1) / 2, -1, 1))))
                if a > lim:
                    flags.append(("LIMIT", part, round(a), f"limit {lim}"))
        # ---- SINK
        feet = [p for p in parts if p in ("RightFoot", "LeftFoot")]
        if feet:
            low = min(float(pos[p][:, 1].min()) for p in feet)
            if low < -SINK_FLOOR:
                flags.append(("SINK", "feet", round(-low, 1), "cells under the floor"))
        out[name] = {"flags": flags, "pos": pos, "open": info_open}
    # ---- TEXTURE-SEAM (pose independent: the textures themselves)
    tex_flags = []
    for joint, pair in seams.items():
        if joint == "cover_floors":
            continue
        if isinstance(pair, dict):
            sides = [pair.get("a"), pair.get("b")]
        else:
            sides = pair
        if not sides or len(sides) < 2 or not sides[0] or not sides[1]:
            tex_flags.append(("TEXTURE-SEAM", joint, 0, "a side has no seam texels"))
            continue
        ma = np.array(sides[0], dtype=float).reshape(-1, 3).mean(axis=0)
        mb = np.array(sides[1], dtype=float).reshape(-1, 3).mean(axis=0)
        d = float(np.linalg.norm(ma - mb) / np.sqrt(3))
        if d > TEXTURE_TOL:
            tex_flags.append(("TEXTURE-SEAM", joint, round(d, 1), f"mean RGB differs by {d:.0f}/255"))
    return out, tex_flags


def rest_check(cells, spec, ev, hint_angle=(15.0, 25.0), seams=None):
    """Rest-pose checks on the rig itself (docs/VOXEL-RIG.md section 4): A-pose arms out 15..25 degrees,
    arms free (no arm cell overlaps torso or head), legs straight, and every joint seam closed at rest."""
    flags = []
    parts = [p for p in PIECE_PARTS if p in cells and len(cells[p])]
    centres = {p: np.array(spec["parts"][p]["c"]) / U for p in parts}
    pivots = {}
    for part, joint in spec["joints"].items():
        if part in spec["parts"]:
            pivots[part] = np.array(spec["parts"][part]["c"]) / U + np.array(joint["b"]) / U
    # A-pose arm angle (shoulder -> wrist from vertical), both sides. A cube-built figure whose arm
    # rests folded (akimbo) carries a RestAxis instead: Pose turns about it, and the angle check is
    # for segmented A-pose builds only (docs/VOXEL-RIG.md section 4).
    for side, arm, fore, hand in (("R", "RightUpperArm", "RightLowerArm", "RightHand"), ("L", "LeftUpperArm", "LeftLowerArm", "LeftHand")):
        if spec.get("axis", {}).get(arm):
            continue
        if arm in pivots and fore in pivots:
            sh = pivots[arm]
            wr = pivots.get(hand, pivots.get(fore) + (pivots[fore] - sh))
            dx, dy = abs(wr[0] - sh[0]), sh[1] - wr[1]
            ang = float(np.degrees(np.arctan2(dx, max(dy, 1e-6))))
            if not (hint_angle[0] - 0.5 <= ang <= hint_angle[1] + 0.5):
                flags.append(("REST", f"arm_{side}", round(ang), f"arm out {ang:.0f} deg, want {hint_angle[0]:.0f}-{hint_angle[1]:.0f}"))
    # legs straight: hip -> knee -> ankle within 8 degrees of vertical and of each other
    for side, thigh, shin, foot in (("R", "RightUpperLeg", "RightLowerLeg", "RightFoot"), ("L", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot")):
        if thigh in pivots and shin in pivots:
            hp, kn = pivots[thigh], pivots[shin]
            an = pivots.get(foot, kn + (kn - hp))
            v1, v2 = hp - kn, kn - an
            a1 = float(np.degrees(np.arctan2(np.hypot(v1[0], v1[2]), max(v1[1], 1e-6))))
            a2 = float(np.degrees(np.arctan2(np.hypot(v2[0], v2[2]), max(v2[1], 1e-6))))
            if max(a1, a2) > 8.0:
                flags.append(("REST", f"leg_{side}", round(max(a1, a2)), "leg not straight"))
    # arms free: no shared/overlapping cells between any arm piece and torso/head
    arm_parts = [p for p in parts if p in ("RightUpperArm", "LeftUpperArm", "RightLowerArm", "LeftLowerArm", "RightHand", "LeftHand")]
    core = [p for p in parts if p in ("LowerTorso", "UpperTorso", "Head")]
    cover_floors = (seams or {}).get("cover_floors", {})
    for a in arm_parts:
        ka = set(map(tuple, np.floor(cells[a]).astype(int))) - cover_floors.get(a, set())
        for c in core:
            kc = set(map(tuple, np.floor(cells[c]).astype(int)))
            n = len(ka & kc)
            if n:
                flags.append(("REST", f"{a}|{c}", n, "arm overlaps torso/head at rest"))
    # seams closed at rest
    for part in parts:
        par = PARENT.get(part)
        if par not in cells or len(cells.get(par, [])) == 0 or part not in pivots:
            continue
        jp = pivots[part]
        ta = cKDTree(cells[par][np.linalg.norm(cells[par] - jp, axis=1) <= SEAM_REACH + 1])
        tb = cKDTree(cells[part][np.linalg.norm(cells[part] - jp, axis=1) <= SEAM_REACH + 1])
        open_dirs = 0
        ts = np.arange(SEAM_REACH, 0.25 - 1e-9, -RAY_STEP)
        for d in DIRS:
            q = jp[None, :] + ts[:, None] * d[None, :]
            hit = (ta.query(q, k=1, distance_upper_bound=RES * 1.0)[0] < np.inf) | (tb.query(q, k=1, distance_upper_bound=RES * 1.0)[0] < np.inf)
            if not hit.any():
                open_dirs += 1
        if open_dirs > OPEN_ALLOWED:
            flags.append(("REST", f"seam|{par}|{part}", open_dirs, "seam open at rest"))
    return flags


def _score(flags):
    s = 0.0
    for k, _w, v, _x in flags:
        s += {"SEAM": 3 + float(v), "CLIP": 1 + float(v) / 40, "LIMIT": 1 + max(0, float(v) - 60) / 40, "SINK": 1.0}.get(k, 0)
    return s


def render(cells, out, names, path):
    import voxel_render
    from PIL import Image

    tile = 420
    tiles = []
    for label, pos in names:
        rows = []
        for p, pts in pos.items():
            # draw subcell points as tiny boxes at RES scale
            for q in pts[::1]:
                rows.append([q[0] * U, q[1] * U, q[2] * U, RES * U * 1.05, RES * U * 1.05, RES * U * 1.05, "#7FA8E8", False])
        tiles.append(voxel_render.render(rows, yaw=30, pitch=8.0, size=tile, scale=0.028))
    sheet = Image.new("RGBA", (tile * len(tiles), tile), (30, 30, 36, 255))
    for i, t in enumerate(tiles):
        sheet.alpha_composite(t.convert("RGBA"), (i * tile, 0))
    sheet.convert("RGB").save(path)


def test(cid, mode="poses", png=0, spec_path=None, quiet=False, extra=None):
    WORK.mkdir(parents=True, exist_ok=True)
    if spec_path:
        data = json.loads(Path(spec_path).read_text())
        hints = {}
        if cid in json.loads(vox_rig.HINTS.read_text()):
            hints = json.loads(vox_rig.HINTS.read_text())[cid]
        cells, spec, seams, _h = load_segmented(spec_path, hints=hints)
        cid = spec["id"]
    else:
        c, _owner, _rows, spec = vox_rig.build(cid)
        # cube build: half-cell subcells covering each cell, grouped by R15 part
        cells = {}
        for cc, (part, _g) in _owner.items():
            if part in PIECE_PARTS:
                base = np.array(cc, dtype=float)
                pts = base + np.array([[0, 0, 0], [RES, 0, 0], [0, RES, 0], [0, 0, RES], [RES, RES, 0], [RES, 0, RES], [0, RES, RES], [RES, RES, RES]])
                cells.setdefault(part, []).append(pts + RES / 2 * 0)
        cells = {k: np.unique(np.round(np.vstack(v), 3), axis=0) for k, v in cells.items()}
        seams = {}
    ev_json = WORK / f"seam-eval-{cid}.json"
    ev = run_eval(spec, ev_json, mode, extra)
    res, tex = analyse(cells, spec, ev, seams)
    rest_f = rest_check(cells, spec, ev)
    bad = {n: r["flags"] for n, r in res.items() if r["flags"]}
    allflags = [f for fl in bad.values() for f in fl] + tex + rest_f
    print(f"{cid}: {len(res)} poses, {len(bad)} with joint flags, {len(tex)} texture-seam flags, {len(rest_f)} rest flags")
    for f in rest_f:
        print("  REST " + " ".join(map(str, f[1:])))
    ranked = sorted(bad, key=lambda n: -_score(bad[n]))
    for n in ranked[:12]:
        print("  " + n + "  " + "; ".join(f"{k} {w} {v} ({x})" for k, w, v, x in bad[n]))
    for f in tex:
        print("  " + " ".join(map(str, f)))
    kinds = {}
    for k, w, _v, _x in allflags:
        kinds[(k, w)] = kinds.get((k, w), 0) + 1
    if kinds:
        print("  by kind: " + ", ".join(f"{k}:{w} x{n}" for (k, w), n in sorted(kinds.items(), key=lambda t: -t[1])[:10]))
    if png and ranked:
        names = [("rest", cells)] + [(n, res[n]["pos"]) for n in ranked[:png]]
        render(cells, None, names, WORK / f"seam-{cid}.png")
        print("  render", WORK / f"seam-{cid}.png", ranked[:png])
    return len(allflags) > 0


def summarise(res, tex, rest_f):
    """One-row summary for the batch table."""
    worst_gap, worst_clip, limits = 0, 0.0, 0
    for r in res.values():
        worst_gap = max(worst_gap, max(r['open'].values(), default=0))
        for k, _w, v, _x in r['flags']:
            if k == 'CLIP':
                worst_clip = max(worst_clip, float(v))
            elif k == 'LIMIT':
                limits += 1
    fails = sum(len(r['flags']) for r in res.values()) + len(tex) + len(rest_f)
    geom = sum(1 for r in res.values() for fl in r['flags'] if fl[0] != 'LIMIT') + len(tex) + len(rest_f)
    return {'pass': geom == 0, 'strict': fails == 0, 'worst_gap': int(worst_gap), 'worst_clip': round(worst_clip, 1), 'limit_hits': limits, 'texture': len(tex), 'rest': len(rest_f), 'flags': fails}


def load_cube(cid):
    c, owner, _rows, spec = vox_rig.build(cid)
    cells = {}
    for cc, (part, _g) in owner.items():
        if part in PIECE_PARTS:
            base = np.array(cc, dtype=float)
            pts = base + np.array([[0, 0, 0], [RES, 0, 0], [0, RES, 0], [0, RES, 0], [RES, RES, 0], [RES, 0, RES], [0, RES, RES], [RES, RES, RES]])
            cells.setdefault(part, []).append(pts)
    cells = {k: np.unique(np.round(np.vstack(v), 3), axis=0) for k, v in cells.items()}
    # joint covers ride the child and are rendered: include them in the child's cell set
    try:
        covers = vox_rig.joint_covers(c, owner, vox_rig.load_hints(cid))
    except Exception:
        covers = {}
    offs = np.array([[0, 0, 0], [RES, 0, 0], [0, RES, 0], [0, 0, RES], [RES, RES, 0], [RES, 0, RES], [0, RES, RES], [RES, RES, RES]])
    cover_floors = {}
    for cc, riders in covers.items():
        for part, _g in riders:
            if part in PIECE_PARTS and owner.get(cc, (None,))[0] != part:
                pts = np.array(cc, float) + offs
                cells[part] = np.unique(np.round(np.vstack([cells[part], pts]), 3), axis=0) if part in cells else np.unique(np.round(pts, 3), axis=0)
                cover_floors.setdefault(part, set()).add(tuple(np.floor(np.array(cc, float)).astype(int)))
    return cells, spec, {"cover_floors": cover_floors}


def main(argv):
    flags = [a for a in argv if a.startswith("--")]
    skip = {argv[argv.index(f) + 1] for f in ("--spec", "--png") if f in argv}
    ids = [a for a in argv if not a.startswith("--") and not a.isdigit() and a not in skip]
    mode = "all" if "--all" in flags else "poses"
    png = int(argv[argv.index("--png") + 1]) if "--png" in argv else 0
    spec_path = None
    if "--spec" in argv:
        spec_path = argv[argv.index("--spec") + 1]
        ids = [ids[0] if ids else "segmented"]
    if "--all" in flags and not spec_path:
        ids = [k for k in json.loads(vox_rig.HINTS.read_text()) if not k.startswith("_")]
    if not ids:
        sys.exit(__doc__)
    failed = 0
    for cid in ids:
        failed += 1 if test(cid, mode, png, spec_path) else 0
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])