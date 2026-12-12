#!/usr/bin/env python3
"""Check an exported voxel model the way Studio will see it: re-import the FBX into an empty
Blender scene and measure it. Run inside Blender (or with the `bpy` module):

  blender -b --factory-startup -P scripts/voxel_check.py -- MODEL.fbx --front views/front.png --studs 5

Checks (each failure is one line in "problems", in the form art_runlog.py reads):
  triangles     at most --max-tris (default 10,000, Open-Ro's per-MeshPart cap)
  height        within 10% of --studs (at --meters-per-stud, 0.28 by default)
  ground        the lowest point is on the ground (z = 0), so it doesn't float or sink
  texture       a colour texture is embedded and at most 1024 px on a side
  rig           an armature with at least 2 bones; every vertex bound to exactly one bone
  animation     an action of at least 1 s; at least 2 bones move; the loop's last pose
                matches its first, so it doesn't pop when it repeats
  silhouette    the model's front silhouette matches the sheet's front view (IoU >= --min-iou)
  head_fraction_fbx  the Head bone's rest-pose z-extent is 0.28-0.38 of the model's rest height
  part_depth_fbx  per-bone rest-pose depth/width at most Head 0.95, Torso 0.80, Legs 1.05, Arms 1.15

The two FBX gates measure the bind (rest) shape from the mesh vertex groups (pose ignored).
A model that legitimately sits outside one (a creature cap, a staff taller than the head, a
foot longer than the leg is wide) can opt out per gate/bone with --opt-out-head-fbx /
--opt-out-depth-fbx BONE,... or a "limits" object in a run.json / --limits file; the opt-out
is recorded in measures.opt_outs and the measure is still reported. Thresholds never widen.

Prints one JSON line: {"pass", "problems", "measures"}; exit 0 on pass, 3 on fail.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def _args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


def silhouette_iou(model_mask, ref_mask):
    """IoU of two equal-size bool numpy masks."""
    inter = (model_mask & ref_mask).sum()
    union = (model_mask | ref_mask).sum()
    return float(inter / union) if union else 0.0


def _render_mask(bpy, lo, hi, w, h, path):
    from mathutils import Vector

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 1
    sc.cycles.use_denoising = False
    sc.render.film_transparent = True
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.image_settings.color_mode = "RGBA"
    cam = bpy.data.objects.new("CheckCam", bpy.data.cameras.new("CheckCam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(hi.x - lo.x, hi.z - lo.z)
    cam.data.sensor_fit = "AUTO"
    mid = (lo + hi) / 2
    cam.location = Vector((mid.x, lo.y - 10 * (hi.z - lo.z), mid.z))
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(str(path))
    return img


# FBX rest-pose gates (voxel workflow upgrade, docs/voxel-workflow-upgrade.md sec. 6, caps
# corrected to the audit's R6 anchor: torso 2 wide x 1 deep = 0.5, square limbs = 1.0, plus a
# little tolerance over the look-side caps Torso 0.75 / Legs 1.0 / Arms 1.0 / Head 0.9).
_DEPTH_CAPS = {"Head": 0.95, "Torso": 0.80, "LeftLeg": 1.05, "RightLeg": 1.05,
               "LeftArm": 1.15, "RightArm": 1.15}
_DEPTH_CATEGORY = {"Head": "Head", "Torso": "Torso", "LeftLeg": "Legs", "RightLeg": "Legs",
                   "LeftArm": "Arms", "RightArm": "Arms"}
_HEAD_FRACTION_BAND = (0.28, 0.38)


def _expand_depth_optout(value):
    """Bones/categories named by an opt-out, as a set of bone names (Legs/Arms expand)."""
    if value is True or (isinstance(value, str) and value.strip().lower() in ("all", "skip", "true")):
        return set(_DEPTH_CAPS)
    if isinstance(value, str):
        tokens = [t.strip() for t in value.split(",") if t.strip()]
    elif isinstance(value, (list, tuple, set)):
        tokens = [str(t).strip() for t in value if str(t).strip()]
    else:
        return set()
    out = set()
    for t in tokens:
        if t == "Legs":
            out |= {"LeftLeg", "RightLeg"}
        elif t == "Arms":
            out |= {"LeftArm", "RightArm"}
        else:
            out.add(t)  # bone name as given (unknown names simply never match a bone)
    return out


def _limits_of(data):
    if isinstance(data, dict) and isinstance(data.get("limits"), dict):
        return data["limits"]
    if isinstance(data, dict) and ("head_fraction_fbx" in data or "part_depth_fbx" in data):
        return data
    return {}


def _load_limits_file(path):
    try:
        return _limits_of(json.loads(Path(path).read_text()))
    except Exception:
        return {}


def _resolve_opt_outs(a):
    """Recorded opt-outs for the FBX gates: (head_opted, head_source, depth_bones, depth_source).

    Sources, in order: CLI flags, an explicit --limits file, then a "limits" object in a
    run.json beside the model (or beside --out). An opt-out never widens a threshold; it only
    stops that gate/bone from failing, and it is written into measures.opt_outs.
    """
    head, head_src = bool(a.opt_out_head_fbx), ("flag --opt-out-head-fbx" if a.opt_out_head_fbx else None)
    depth = _expand_depth_optout(a.opt_out_depth_fbx)
    depth_src = "flag --opt-out-depth-fbx" if a.opt_out_depth_fbx else None
    files = []
    if a.limits:
        files.append((Path(a.limits), f"--limits {a.limits}"))
    else:
        model_dir = Path(a.model).resolve().parent
        candidates = [model_dir / "run.json", model_dir.parent / "run.json"]
        if a.out:
            out_dir = Path(a.out).resolve().parent
            candidates += [out_dir / "run.json", out_dir.parent / "run.json"]
        seen = set()
        for c in candidates:
            if str(c) not in seen:
                seen.add(str(c))
                files.append((c, f"run.json limits: {c}"))
    for fpath, src in files:
        lim = _load_limits_file(fpath)
        if not lim:
            continue
        hv = lim.get("head_fraction_fbx")
        if not head and (hv is True or (isinstance(hv, str) and hv.strip().lower() in ("skip", "opt-out", "opt_out", "true"))):
            head, head_src = True, src
        if "part_depth_fbx" in lim:
            got = _expand_depth_optout(lim["part_depth_fbx"])
            if got - depth:
                depth |= got
                depth_src = src
        if head and depth_src is not None:
            break
    return head, head_src, depth, depth_src


def main(argv=None) -> int:
    import bpy
    import numpy as np
    from mathutils import Vector

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="the exported .fbx")
    ap.add_argument("--front", help="the cut front view (views/front.png) for the silhouette check")
    ap.add_argument("--studs", type=float, default=5.0)
    ap.add_argument("--meters-per-stud", type=float, default=0.28)
    ap.add_argument("--max-tris", type=int, default=10000)
    ap.add_argument("--min-iou", type=float, default=0.85)
    ap.add_argument("--out", help="write the JSON here too (and the silhouette PNG beside it)")
    ap.add_argument("--opt-out-head-fbx", action="store_true",
                    help="recorded opt-out: still measure head_fraction_fbx, but do not fail on it")
    ap.add_argument("--opt-out-depth-fbx", default="",
                    help="comma list of bones/categories (LeftLeg,RightLeg, Legs, Arms, Head, Torso) opted out of part_depth_fbx")
    ap.add_argument("--limits", help='JSON file (or run.json) whose limits object opts out of the FBX gates, e.g. {"head_fraction_fbx": true, "part_depth_fbx": ["Legs"]}')
    a = ap.parse_args(argv if argv is not None else _args())
    problems, m = [], {}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(Path(a.model).resolve()), use_anim=True)
    sc = bpy.context.scene
    meshes = [o for o in sc.objects if o.type == "MESH"]
    rigs = [o for o in sc.objects if o.type == "ARMATURE"]
    if not meshes:
        print(json.dumps({"pass": False, "problems": ["no mesh in the file"], "measures": {}}))
        return 3

    sc.frame_set(sc.frame_start)
    tris = sum(len(p.vertices) - 2 for o in meshes for p in o.data.polygons)
    m["triangles"] = tris
    if tris > a.max_tris:
        problems.append(f"{tris} triangles, over the {a.max_tris} cap; carve at a lower --height or merge colours")

    def bounds():
        dg = bpy.context.evaluated_depsgraph_get()
        pts = []
        for o in meshes:
            ev = o.evaluated_get(dg)
            pts += [ev.matrix_world @ v.co for v in ev.to_mesh().vertices]
            ev.to_mesh_clear()
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        return lo, hi

    lo, hi = bounds()
    height_m = hi.z - lo.z
    studs = height_m / a.meters_per_stud
    m.update({"height_m": round(height_m, 4), "height_studs": round(studs, 2),
              "size_studs": [round((hi.x - lo.x) / a.meters_per_stud, 2), round((hi.y - lo.y) / a.meters_per_stud, 2),
                             round(studs, 2)]})
    if abs(studs - a.studs) > 0.1 * a.studs:
        problems.append(f"{studs:.2f} studs tall, wanted {a.studs}; rebuild with --studs or fix --export-scale")
    m["lowest_z"] = round(lo.z, 4)
    if abs(lo.z) > 0.01 * height_m:
        problems.append(f"lowest point at z = {lo.z:.3f} m, not on the ground; it will float or sink")

    imgs = [n.image for o in meshes for s in o.material_slots if s.material and s.material.node_tree
            for n in s.material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    m["textures"] = [{"name": i.name, "size": list(i.size), "packed": bool(i.packed_file)} for i in imgs]
    if not imgs or not any(i.size[0] > 0 for i in imgs):
        problems.append("no colour texture came back from the file; export with embedded textures")
    for i in imgs:
        if max(i.size) > 1024:
            problems.append(f"texture {i.name} is {i.size[0]}x{i.size[1]}, over Roblox's 1024 limit")

    if not rigs:
        problems.append("no armature: the model has no rig, so it can't play an animation")
    else:
        rig = rigs[0]
        bones = [b.name for b in rig.data.bones]
        m["bones"] = bones
        if len(bones) < 2:
            problems.append(f"only {len(bones)} bone; a character needs a root and moving parts")
        unbound = multi = 0
        for o in meshes:
            names = {g.index: g.name for g in o.vertex_groups}
            for v in o.data.vertices:
                ws = [g for g in v.groups if g.weight > 0.001 and names.get(g.group) in bones]
                if not ws:
                    unbound += 1
                elif len(ws) > 1 or ws[0].weight < 0.99:
                    multi += 1
        m["unbound_vertices"], m["blended_vertices"] = unbound, multi
        if unbound:
            problems.append(f"{unbound} vertices bound to no bone; they will stay behind when the rig moves")
        if multi:
            problems.append(f"{multi} vertices bound to more than one bone; voxel blocks would bend")

        # FBX rest-pose gates: raw mesh vertices are the bind (rest) shape, so the pose and
        # armature modifier are ignored; each vertex goes to its strongest bone.
        head_opted, head_src, depth_opted, depth_src = _resolve_opt_outs(a)
        bone_lohi, rest_lo_z, rest_hi_z = {}, None, None
        for o in meshes:
            names = {g.index: g.name for g in o.vertex_groups}
            for v in o.data.vertices:
                p = o.matrix_world @ v.co
                rest_lo_z = p.z if rest_lo_z is None else min(rest_lo_z, p.z)
                rest_hi_z = p.z if rest_hi_z is None else max(rest_hi_z, p.z)
                gs = [(g.weight, names.get(g.group)) for g in v.groups
                      if g.weight > 0.001 and names.get(g.group) in bones]
                if not gs:
                    continue
                bn = max(gs)[1]
                cur = bone_lohi.get(bn)
                if cur is None:
                    bone_lohi[bn] = [[p.x, p.y, p.z], [p.x, p.y, p.z]]
                else:
                    for i, val in enumerate((p.x, p.y, p.z)):
                        cur[0][i] = min(cur[0][i], val)
                        cur[1][i] = max(cur[1][i], val)
        rest_h = (rest_hi_z - rest_lo_z) if rest_lo_z is not None else 0.0
        m["rest_height_m"] = round(rest_h, 4)
        if "Head" in bone_lohi and rest_h > 0:
            hlo, hhi = bone_lohi["Head"][0][2], bone_lohi["Head"][1][2]
            head_frac = (hhi - hlo) / rest_h
            m["head_fraction_fbx"] = round(head_frac, 4)
            if not head_opted and not (_HEAD_FRACTION_BAND[0] <= head_frac <= _HEAD_FRACTION_BAND[1]):
                problems.append(f"head bone is {head_frac:.3f} of the rest height (head_fraction_fbx, needs "
                                f"{_HEAD_FRACTION_BAND[0]}-{_HEAD_FRACTION_BAND[1]}); the export lost the voxel head proof or the sheet head is mis-sized")
        else:
            m["head_fraction_fbx"] = None
            if not head_opted:
                problems.append("no Head bone vertices in the rest pose, so head_fraction_fbx (needs 0.28-0.38) cannot be measured")
        depth_ratios, part_sizes = {}, {}
        for bn in sorted(bone_lohi):
            if bn not in _DEPTH_CAPS:
                continue
            blo, bhi = bone_lohi[bn]
            bw, bd = bhi[0] - blo[0], bhi[1] - blo[1]
            ratio = bd / bw if bw > 1e-9 else 999.0
            depth_ratios[bn] = round(ratio, 4)
            part_sizes[bn] = [round(bw, 4), round(bd, 4), round(bhi[2] - blo[2], 4)]
            cap = _DEPTH_CAPS[bn]
            if bn not in depth_opted and ratio > cap:
                problems.append(f"{bn} depth/width is {ratio:.2f} in the rest pose (part_depth_fbx, "
                                f"{_DEPTH_CATEGORY[bn]} cap {cap}); it may read girthy from the side, slim the depth or record an opt-out")
        m["part_depth_fbx"] = depth_ratios
        m["part_size_fbx"] = part_sizes
        m["opt_outs"] = {
            "head_fraction_fbx": {"opted_out": head_opted, "source": head_src},
            "part_depth_fbx": {"opted_out_bones": sorted(depth_opted), "source": depth_src},
        }
        act = rig.animation_data.action if rig.animation_data else None
        if not act:
            problems.append("no animation on the rig; the idle loop did not export")
        else:
            f0, f1 = (int(x) for x in act.frame_range)
            fps = sc.render.fps / sc.render.fps_base
            m.update({"action": act.name, "frames": [f0, f1], "seconds": round((f1 - f0) / fps, 2)})
            if (f1 - f0) / fps < 1.0:
                problems.append(f"idle loop is {(f1 - f0) / fps:.2f} s; make it at least 1 s")
            heads = {}
            for f in range(f0, f1 + 1, max(1, (f1 - f0) // 12)):
                sc.frame_set(f)
                for pb in rig.pose.bones:
                    heads.setdefault(pb.name, []).append((rig.matrix_world @ pb.tail).copy())
            moving = [n for n, ps in heads.items() if max((p - ps[0]).length for p in ps) > 0.002 * height_m]
            m["moving_bones"] = moving
            if len(moving) < 2:
                problems.append(f"only {len(moving)} bone(s) move in the idle; it will look frozen")
            sc.frame_set(f0)
            first = {pb.name: (rig.matrix_world @ pb.tail).copy() for pb in rig.pose.bones}
            sc.frame_set(f1)
            pop = max((rig.matrix_world @ pb.tail - first[pb.name]).length for pb in rig.pose.bones)
            m["loop_pop_m"] = round(pop, 5)
            if pop > 0.005 * height_m:
                problems.append(f"the loop's last pose is {pop:.3f} m off its first; it pops when it repeats")
            sc.frame_set(f0)

    if a.front:
        out_dir = Path(a.out).parent if a.out else Path(a.model).parent
        w = 128
        h = max(1, round(w * (hi.z - lo.z) / max(1e-6, hi.x - lo.x)))
        if h > w:
            w, h = max(1, round(128 * (hi.x - lo.x) / (hi.z - lo.z))), 128
        # measure the shape in the rest pose so a strong idle never counts as a mismatch
        rigs = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        was = [r.data.pose_position for r in rigs]
        for r in rigs:
            r.data.pose_position = "REST"
        bpy.context.view_layer.update()
        img = _render_mask(bpy, lo, hi, w, h, out_dir / "check_silhouette.png")
        for r, pp in zip(rigs, was):
            r.data.pose_position = pp
        bpy.context.view_layer.update()
        px = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)[::-1]
        mine = px[..., 3] > 0.5
        ref = bpy.data.images.load(str(Path(a.front).resolve()))
        rp = np.array(ref.pixels[:]).reshape(ref.size[1], ref.size[0], 4)[::-1][..., 3] > 0.5
        ys, xs = np.nonzero(rp)
        rp = rp[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        # nearest-neighbour resize of the sheet's mask to the render's size
        ri = (np.arange(mine.shape[0]) * rp.shape[0] / mine.shape[0]).astype(int)
        ci = (np.arange(mine.shape[1]) * rp.shape[1] / mine.shape[1]).astype(int)
        refm = rp[ri][:, ci]
        ys, xs = np.nonzero(mine)
        mine = mine[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(ys) else mine
        if mine.shape != refm.shape:
            ri = (np.arange(refm.shape[0]) * mine.shape[0] / refm.shape[0]).astype(int)
            ci = (np.arange(refm.shape[1]) * mine.shape[1] / refm.shape[1]).astype(int)
            mine = mine[ri][:, ci]
        iou = silhouette_iou(mine, refm)
        m["silhouette_iou"] = round(iou, 3)
        if iou < a.min_iou:
            problems.append(f"front silhouette matches the sheet only {iou:.0%} (needs {a.min_iou:.0%}); "
                            "compare front.png with the sheet and fix the shape")

    rep = {"pass": not problems, "problems": problems, "measures": m}
    line = json.dumps(rep)
    print("VOXEL_CHECK " + line)
    if a.out:
        Path(a.out).write_text(json.dumps(rep, indent=1))
    return 0 if rep["pass"] else 3


if __name__ == "__main__":
    sys.exit(main())
