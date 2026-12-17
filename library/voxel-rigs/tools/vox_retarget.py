#!/usr/bin/env python3
"""Retarget one generic mocap track onto ANY voxel rig spec by limb-length normalisation.

  python3 tools/vox_retarget.py TRACK.json --to average --out attack.luau [--keys 10]
  python3 tools/vox_retarget.py TRACK.json --to mannequin_apose --out attack.luau
  python3 tools/vox_retarget.py TRACK.json --to seg.json --out attack.luau
  python3 tools/vox_retarget.py --demo --to giant --out demo.luau   synthetic punch track, printed lengths

Why this scales to 100+ rigs (owner, 2026-12-17: roughly one rig per character): every segment is one rigid
piece on a parametric rig, so a retarget needs only per-frame joint DIRECTIONS. The target rig supplies its own
limb lengths; nothing about the source body is copied except directions and length-normalised offsets:

  - aim directions (shoulder->elbow, elbow->wrist, hip->knee, knee->ankle, plus torso/head) are unit vectors
    in Pose authoring space (x right, y up, z forward) and copy across unchanged;
  - root height and foot offsets are divided by the source rig scale (leg length / 1.75) into Pose nominal
    units, so Pose re-multiplies by the TARGET rig's scale (its own leg length / 1.75) at play time;
  - the same normalisation applies to reach targets when a track gives hand positions: position / source arm
    length (armScale = arm length / 1.62), emitted as a nominal reach.

So one generic clip set recorded on 1 reference mannequin (average; add tall and small only if the seam test
shows retarget error) serves every rig spec: about 18 clips for the 6 generic actions, plus at most 30
per-character Legendary+ signature clips. Each clip is always 10 s; ask for 2-3 repetitions inside the clip
and cut the cleanest cycle before extraction.

Track JSON (per frame, authoring space, unit vectors):
  { "id": "attack", "fps": 24, "loop": false,
    "frames": [ { "t": 0.0, "root_y": 0.0, "root_f": 0.0,
                  "rUpper": [..], "rFore": [..], "lUpper": [..], "lFore": [..],
                  "rThigh": [..], "rShin": [..], "lThigh": [..], "lShin": [..],
                  "torso": [..], "head": [..], "rFootDir": [..], "lFootDir": [..],
                  "rFoot": [dx,dy,dz], "lFoot": [dx,dy,dz] } ] }
Any field may be missing on a frame (that limb then rests). Directions are smoothed on the sphere, clamped to
the contract joint limits (docs/VOXEL-RIG.md section 4), reduced to --keys keys, and written as a Luau action
table in the Library/Actions format. Verify with: python3 tools/vox_seam.py --spec <spec> --actions <out.luau>
(batch mode evaluates the retargeted keys on the target rig)."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

LIMITS = {"neck": 75.0, "waist": 55.0, "elbow": 160.0, "knee": 160.0, "wrist": 80.0, "ankle": 70.0, "hip": 125.0}
NOMINAL_ARM, NOMINAL_LEG = 1.62, 1.75


def v3(a):
    x, y, z = (list(a) + [0.0, 0.0, 0.0])[:3]
    m = math.sqrt(x * x + y * y + z * z)
    return [x / m, y / m, z / m] if m > 1e-9 else [0.0, -1.0, 0.0]


def angle(a, b):
    d = max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))
    return math.degrees(math.acos(d))


def clamp_dir(d, ref, limit):
    """Rotate d toward ref until the angle between them is at most limit degrees (slerp on the sphere)."""
    d, ref = v3(d), v3(ref)
    a = math.radians(angle(d, ref))
    if a <= math.radians(limit) or a < 1e-6:
        return d
    t = math.radians(limit) / a
    s = math.sin(a)
    wa, wb = math.sin((1 - t) * a) / s, math.sin(t * a) / s
    return v3([wa * ref[i] + wb * d[i] for i in range(3)])


def smooth(frames, keys, window=3):
    out = []
    n = len(frames)
    h = window // 2
    for i in range(n):
        f = dict(frames[i])
        for k in keys:
            if k in frames[i]:
                acc = [0.0, 0.0, 0.0]
                for j in range(max(0, i - h), min(n, i + h + 1)):
                    if k in frames[j]:
                        for c in range(3):
                            acc[c] += frames[j][k][c]
                f[k] = v3(acc)
        out.append(f)
    return out


def dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def lengths_from_pivots(p):
    """p: {neck, waist, shoulderR, elbowR, wristR, hipR, kneeR, ankleR, ...} in cells -> (leg, arm) creature units."""
    U = 0.25
    leg = dist(p["hipR"], p["ankleR"]) * U
    arm = (dist(p["shoulderR"], p["elbowR"]) + dist(p["elbowR"], p["wristR"])) * U
    return leg, arm


def baserig_lengths(name):
    data = json.loads((ROOT / "art/voxel-chars/baserigs.json").read_text())
    t = data["types"][name]
    sx, sy = t["shoulder"]
    ex, ey = t["elbow"]
    wx, wy = t["wrist"]
    hx, hy = t["hip"]
    p = {"shoulderR": [sx, sy, 0], "elbowR": [ex, ey, 0], "wristR": [wx, wy, 0],
         "hipR": [hx, hy, 0], "ankleR": [hx, t["ankle"][1] if isinstance(t["ankle"], list) else t["ankle"], 0]}
    return lengths_from_pivots(p)


def spec_lengths(path):
    """side effect free: read a seg.json (segments list) or voxel-lane rig-*.json (segments dict)."""
    data = json.loads(Path(path).read_text())
    segs = data.get("segments")
    if isinstance(segs, dict):
        # voxel lane rig-<type>.json: pivot_studs, 1 cell = 0.1 stud
        def piv(joint):
            for s in segs.values():
                if s.get("joint") == joint:
                    return [v / 0.1 for v in s["pivot_studs"]]
            raise KeyError(joint)
        p = {"shoulderR": piv("RightShoulder"), "elbowR": piv("RightElbow"), "wristR": piv("RightWrist"),
             "hipR": piv("RightHip"), "ankleR": piv("RightAnkle")}
        leg = dist(p["hipR"], p["ankleR"]) * 0.1 / 0.25  # to our cells*U creature units
        arm = (dist(p["shoulderR"], p["elbowR"]) + dist(p["elbowR"], p["wristR"])) * 0.1 / 0.25
        return leg, arm
    # our seg.json: pivots in the spec or rig hints, cells
    import vox_seam  # noqa: E402
    _cells, spec, _seams, h = vox_seam.load_segmented(path)
    return spec_lengths_from_spec(spec)


def spec_lengths_from_spec(spec):
    U = 0.25
    c = {k: [v / U for v in spec["parts"][k]["c"]] for k in spec["parts"]}
    piv = {}
    for part, j in spec["joints"].items():
        piv[part] = [c[part][i] + j["b"][i] / U for i in range(3)]
    leg = dist(piv["RightUpperLeg"], piv["RightFoot"]) 
    arm = dist(piv["RightUpperArm"], piv["RightLowerArm"]) + dist(piv["RightLowerArm"], piv["RightHand"])
    return leg * U, arm * U


def cube_lengths(cid):
    import vox_rig  # noqa: E402
    _c, _o, _r, spec = vox_rig.build(cid)
    return spec_lengths_from_spec(spec)


def resolve_lengths(target):
    p = Path(target)
    if p.exists() and p.is_file():
        return spec_lengths(str(p))
    try:
        return baserig_lengths(target)
    except (KeyError, FileNotFoundError):
        return cube_lengths(target)


def lean_turn(d):
    d = v3(d)
    lean = math.degrees(math.atan2(d[2], d[1]))
    turn = math.degrees(math.atan2(d[0], max(d[1], 1e-6)))
    return round(lean, 1), round(max(-80.0, min(80.0, turn)), 1)


def retarget(track, target_lengths, source_leg=NOMINAL_LEG, source_arm=NOMINAL_ARM, keys=10, smooth_window=3):
    leg, arm = target_lengths
    src_scale = source_leg / NOMINAL_LEG
    src_arm_scale = source_arm / NOMINAL_ARM
    dir_keys = ["rUpper", "rFore", "lUpper", "lFore", "rThigh", "rShin", "lThigh", "lShin", "torso", "head", "rFootDir", "lFootDir"]
    frames = [dict(f) for f in track["frames"]]
    frames = smooth(frames, dir_keys, smooth_window) if smooth_window > 1 else frames
    # joint-limit clamps (directions only; lengths never enter)
    for f in frames:
        if "rFore" in f and "rUpper" in f:
            f["rFore"] = clamp_dir(f["rFore"], f["rUpper"], LIMITS["elbow"])
        if "lFore" in f and "lUpper" in f:
            f["lFore"] = clamp_dir(f["lFore"], f["lUpper"], LIMITS["elbow"])
        if "rShin" in f and "rThigh" in f:
            f["rShin"] = clamp_dir(f["rShin"], f["rThigh"], LIMITS["knee"])
        if "lShin" in f and "lThigh" in f:
            f["lShin"] = clamp_dir(f["lShin"], f["lThigh"], LIMITS["knee"])
        if "rThigh" in f:
            f["rThigh"] = clamp_dir(f["rThigh"], [0, -1, 0], LIMITS["hip"])
        if "lThigh" in f:
            f["lThigh"] = clamp_dir(f["lThigh"], [0, -1, 0], LIMITS["hip"])
        if "torso" in f:
            f["torso"] = clamp_dir(f["torso"], [0, 1, 0], LIMITS["waist"])
        if "head" in f and "torso" in f:
            f["head"] = clamp_dir(f["head"], f["torso"], LIMITS["neck"])
        if "rFootDir" in f and "rShin" in f:
            f["rFootDir"] = clamp_dir(f["rFootDir"], f["rShin"], LIMITS["ankle"] + 90)
        if "lFootDir" in f and "lShin" in f:
            f["lFootDir"] = clamp_dir(f["lFootDir"], f["lShin"], LIMITS["ankle"] + 90)
    # reduce to keys: uniform picks incl first/last, or every frame when fewer
    n = len(frames)
    picks = sorted({round(i * (n - 1) / max(keys - 1, 1)) for i in range(keys)}) if n > keys else list(range(n))
    if n > keys:
        # keep the action's peak frames through the reduction (punch extension, arms-up, crouch)
        def _bend(f, uk, fk):
            return angle(f[uk], f[fk]) if uk in f and fk in f else 999.0
        extra = set()
        for uk, fk in (("rUpper", "rFore"), ("lUpper", "lFore")):
            extra.add(min(range(n), key=lambda i: _bend(frames[i], uk, fk)))
        extra.add(min(range(n), key=lambda i: min([angle(frames[i][k], [0, 1, 0]) for k in ("rUpper", "lUpper") if k in frames[i]] or [999.0])))
        extra.add(min(range(n), key=lambda i: frames[i].get("root_y", 0.0)))
        extra.add(max(range(n), key=lambda i: frames[i].get("root_y", 0.0)))
        picks = sorted(set(picks) | extra)
    out_keys = []
    for i in picks:
        f = frames[i]
        pose = {}
        root = {}
        if "root_y" in f:
            root["y"] = round(f["root_y"] / src_scale, 3)
        if "root_f" in f:
            root["f"] = round(f["root_f"] / src_scale, 3)
        if "root_turn" in f:
            root["turn"] = round(float(f["root_turn"]), 1)  # degrees, character-space yaw (profile punch reads side-on)
        if root:
            pose["root"] = root
        if "torso" in f:
            lean, turn = lean_turn(f["torso"])
            pose["waist"] = {"lean": lean, "turn": turn}
        if "head" in f:
            if "torso" in f:
                # signed pitch of head dir vs torso dir about the right-hand x axis (forward nod positive);
                # safe when the head dir points down (face-down kneel), unlike an atan2 on raw components.
                hd, bd = v3(f["head"]), v3(f["torso"])
                dot = max(-1.0, min(1.0, sum(hd[i] * bd[i] for i in range(3))))
                cross_x = bd[1] * hd[2] - bd[2] * hd[1]
                nod = round(math.degrees(math.atan2(cross_x, dot)), 1)
            else:
                nod = lean_turn(f["head"])[0]
            pose["head"] = {"nod": nod}
        for side, up_k, fore_k in (("r", "rUpper", "rFore"), ("l", "lUpper", "lFore")):
            if up_k in f or fore_k in f:
                pose[side + "Arm"] = {"up": [round(v, 3) for v in f.get(up_k, [0, -1, 0])],
                                      "fore": [round(v, 3) for v in f.get(fore_k, f.get(up_k, [0, -1, 0]))]}
        for side, up_k, low_k in (("r", "rThigh", "rShin"), ("l", "lThigh", "lShin")):
            if (side + "Foot") in f:
                continue  # planted foot wins over leg aim, as in Actions.attack
            if up_k in f or low_k in f:
                pose[side + "Leg"] = {"up": [round(v, 3) for v in f.get(up_k, [0, -1, 0])],
                                      "fore": [round(v, 3) for v in f.get(low_k, f.get(up_k, [0, -1, 0]))]}
        for side, fk in (("r", "rFoot"), ("l", "lFoot")):
            if fk in f:
                pose[side + "Foot"] = [round(v / src_scale, 3) for v in f[fk]]
        out_keys.append({"t": round(float(f.get("t", i / max(track.get("fps", 24), 1))), 3), "ease": "smooth", "pose": pose})
    info = {"target_leg": round(leg, 3), "target_arm": round(arm, 3),
            "target_scale": round(leg / NOMINAL_LEG, 3), "target_armScale": round(arm / NOMINAL_ARM, 3),
            "source_scale": round(src_scale, 3), "source_armScale": round(src_arm_scale, 3), "keys": len(out_keys)}
    return out_keys, info


def fmt(v):
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {fmt(x)}" for k, x in v.items()) + " }"
    if isinstance(v, list):
        return "{ " + ", ".join(fmt(x) for x in v) + " }"
    if isinstance(v, str):
        return '"' + v + '"'
    return repr(v)


def emit(track_id, keys, loop, info, source_desc):
    lines = [f"-- Retargeted by tools/vox_retarget.py from {source_desc}: {json.dumps(info)}.",
             "-- Directions copied; root/foot offsets are in Pose nominal units (divide source scale,",
             "-- Pose re-multiplies by the target rig scale). Verify: vox_seam.py batch mode.",
             "return {"]
    if loop:
        lines.append("    loop = true,")
    lines.append("    keys = {")
    for k in keys:
        lines.append(f"        {{ t = {k['t']}, ease = \"{k['ease']}\", pose = {fmt(k['pose'])} }},")
    lines.append("    },")
    lines.append("    marks = {},")
    lines.append("}")
    return "\n".join(lines) + "\n"


def demo_track():
    """Synthetic 2 s punch: guard -> wind up -> straight right -> recover, both reps in one clip."""
    down, back = [0.3, -1, -0.2], [-0.3, -1, -0.2]
    guard_u, guard_f = [0.75, -0.25, -0.6], [0.4, 0.2, -0.9]
    punch_u, punch_f = [0.06, 0.06, 1], [0.04, 0.1, 1]
    frames = []
    seq = [(0.0, down, down, 0.0), (0.3, guard_u, guard_f, -0.22), (0.5, punch_u, punch_f, -0.34),
           (0.9, punch_u, punch_f, -0.3), (1.3, down, down, 0.0), (1.6, guard_u, guard_f, -0.22),
           (1.8, punch_u, punch_f, -0.34), (2.2, down, down, 0.0)]
    dense = []
    for (t0, u0, f0, y0), (t1, u1, f1, y1) in zip(seq, seq[1:]):
        steps = max(1, int((t1 - t0) * 10))
        for i in range(steps):
            s = i / steps
            mix = lambda a, b: [a[j] + (b[j] - a[j]) * s for j in range(3)]
            dense.append({"t": round(t0 + (t1 - t0) * s, 2), "root_y": y0 + (y1 - y0) * s,
                          "rUpper": mix(u0, u1), "rFore": mix(f0, f1), "lUpper": [-0.3, -1, -0.2], "lFore": [-0.3, -1, 0.1],
                          "rThigh": [0.1, -1, 0], "rShin": [0.1, -1, 0], "lThigh": [-0.1, -1, 0], "lShin": [-0.1, -1, 0],
                          "rFoot": [0.15, 0, 0.7], "lFoot": [-0.3, 0, -0.55]})
    dense.append({"t": seq[-1][0], "root_y": seq[-1][3], "rUpper": seq[-1][1], "rFore": seq[-1][2],
                  "lUpper": [-0.3, -1, -0.2], "lFore": [-0.3, -1, 0.1], "rThigh": [0.1, -1, 0], "rShin": [0.1, -1, 0],
                  "lThigh": [-0.1, -1, 0], "lShin": [-0.1, -1, 0], "rFoot": [0.15, 0, 0.7], "lFoot": [-0.3, 0, -0.55]})
    return {"id": "demo_punch", "fps": 24, "frames": dense}


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("track", nargs="?", help="track JSON (omit with --demo)")
    ap.add_argument("--to", required=True, help="baserig type, rig.json id, seg.json, or voxel-lane rig-*.json")
    ap.add_argument("--out", help="Luau action file (default stdout)")
    ap.add_argument("--keys", type=int, default=10)
    ap.add_argument("--source-leg", type=float, default=NOMINAL_LEG)
    ap.add_argument("--source-arm", type=float, default=NOMINAL_ARM)
    ap.add_argument("--smooth", type=int, default=3, help="direction smoothing window (1 = none, for sparse hand-keyed tracks)")
    ap.add_argument("--json-out", help="also write the emitted keys as JSON (for tools/vox_mocap_correspond.py)")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args(argv)
    track = demo_track() if a.demo else json.loads(Path(a.track).read_text())
    lens = resolve_lengths(a.to)
    keys, info = retarget(track, lens, a.source_leg, a.source_arm, a.keys, a.smooth)
    text = emit(track.get("id", "retargeted"), keys, bool(track.get("loop")), info, f"track {a.track or 'demo'} -> {a.to}")
    if a.json_out:
        Path(a.json_out).write_text(json.dumps({"id": track.get("id", "retargeted"), "keys": keys}, indent=1))
    if a.out:
        Path(a.out).write_text(text)
        print(a.out, info)
    else:
        print(text)


if __name__ == "__main__":
    main(sys.argv[1:])