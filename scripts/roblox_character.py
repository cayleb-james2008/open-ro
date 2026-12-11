#!/usr/bin/env python3
"""Full Roblox character from cleaned Hunyuan meshes: R15 body, layered clothing, accessories.

Input is what `smooth_forge.py run` leaves (a painted, cleaned GLB) for two sheets of the same
character: the base body (fitted shorts, boots) and the clothed character. Weapons and other
simple props are built from primitives (props.json), the way the routing rule says.

    python3 scripts/roblox_character.py body  body.glb  --out OUT [--joints joints.json]
    python3 scripts/roblox_character.py cloth clothed.glb --body OUT --garments garments.json --out OUT
    python3 scripts/roblox_character.py props props.json --body OUT --out OUT
    python3 scripts/roblox_character.py check OUT
    python3 scripts/roblox_character.py render OUT
    python3 scripts/roblox_character.py run  body.glb clothed.glb --garments g.json --props p.json --out OUT

Coordinates inside are Blender's, in meters (0.28 m per stud): the character faces -Y, z is up,
+X is the character's LEFT hand. Every output FBX uses the same R15 armature, so the body, each
garment and each prop can be swapped on their own.

Cages: Open-Ro's own fixed-topology cage (15 tubes, one per body part, the same vertex order and
UVs on every character), fitted to each body. Body outer cages, garment inner cages and garment
outer cages all share it, so any Open-Ro garment fits any Open-Ro body. Roblox's own template cages
(needed only to sell on the Marketplace or to fit players' own avatars) are not downloadable from
the cloud; see the skill.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MPS = 0.28  # meters per stud

SIDES = {"Left": 1.0, "Right": -1.0}  # +X is the character's left

# R15 bones: name -> (head joint, tail joint, parent)
BONES = {
    "Root": ("ground", "ground_up", None),
    "HumanoidRootNode": ("pelvis", "pelvis_up", "Root"),
    "LowerTorso": ("pelvis", "waist", "HumanoidRootNode"),
    "UpperTorso": ("waist", "neck", "LowerTorso"),
    "Head": ("neck", "head_top", "UpperTorso"),
}
for _s in SIDES:
    BONES[f"{_s}UpperArm"] = (f"{_s}_shoulder", f"{_s}_elbow", "UpperTorso")
    BONES[f"{_s}LowerArm"] = (f"{_s}_elbow", f"{_s}_wrist", f"{_s}UpperArm")
    BONES[f"{_s}Hand"] = (f"{_s}_wrist", f"{_s}_tip", f"{_s}LowerArm")
    BONES[f"{_s}UpperLeg"] = (f"{_s}_hip", f"{_s}_knee", "LowerTorso")
    BONES[f"{_s}LowerLeg"] = (f"{_s}_knee", f"{_s}_ankle", f"{_s}UpperLeg")
    BONES[f"{_s}Foot"] = (f"{_s}_ankle", f"{_s}_toe", f"{_s}LowerLeg")

PARTS = [b for b in BONES if b not in ("Root", "HumanoidRootNode")]  # the 15 body parts

# Roblox imports a body as six assets with these triangle caps (leave a little room)
ASSETS = {
    "DynamicHead": (["Head"], 4000),
    "Torso": (["UpperTorso", "LowerTorso"], 1750),
    "LeftArm": (["LeftUpperArm", "LeftLowerArm", "LeftHand"], 1248),
    "RightArm": (["RightUpperArm", "RightLowerArm", "RightHand"], 1248),
    "LeftLeg": (["LeftUpperLeg", "LeftLowerLeg", "LeftFoot"], 1248),
    "RightLeg": (["RightUpperLeg", "RightLowerLeg", "RightFoot"], 1248),
}
BUDGET_SHARE = 0.94  # aim this far under each cap

# Body attachments the Avatar Importer wants (name -> part)
ATTACH = {
    "FaceCenter_Att": "Head", "FaceFront_Att": "Head", "Hat_Att": "Head", "Hair_Att": "Head",
    "LeftCollar_Att": "UpperTorso", "RightCollar_Att": "UpperTorso", "Neck_Att": "UpperTorso",
    "BodyBack_Att": "UpperTorso", "BodyFront_Att": "UpperTorso",
    "Root_Att": "LowerTorso", "WaistFront_Att": "LowerTorso", "WaistBack_Att": "LowerTorso",
    "WaistCenter_Att": "LowerTorso",
    "LeftShoulder_Att": "LeftUpperArm", "RightShoulder_Att": "RightUpperArm",
    "LeftGrip_Att": "LeftHand", "RightGrip_Att": "RightHand",
    "LeftFoot_Att": "LeftFoot", "RightFoot_Att": "RightFoot",
}

# The Open-Ro cage: one tube per part. part -> (rings, segments, cap at the far end)
CAGE = {
    "Head": (8, 12, True), "UpperTorso": (8, 16, False), "LowerTorso": (5, 16, False),
}
for _s in SIDES:
    CAGE.update({f"{_s}UpperArm": (5, 10, False), f"{_s}LowerArm": (5, 10, False), f"{_s}Hand": (4, 8, True),
                 f"{_s}UpperLeg": (6, 12, False), f"{_s}LowerLeg": (6, 12, False), f"{_s}Foot": (4, 10, True)})
CAGE_OVERLAP = 0.12  # each tube runs this share of its bone past both ends, so tubes overlap at joints
CAGE_MARGIN = 0.012  # meters outside the surface
CAGE_SLOTS = 4  # UV atlas: 4 x 4 slots, one per part


# --------------------------------------------------------------------------- small helpers

def _norm(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _seg_dist(P, A, B):
    """Distance from points P (N,3) to segment AB, and the 0..1 position along it."""
    AB = B - A
    t = np.clip(((P - A) @ AB) / max(AB @ AB, 1e-12), 0, 1)
    return np.linalg.norm(P - (A + t[:, None] * AB), axis=1), t


def _frame(axis):
    """Two unit vectors perpendicular to axis, chosen the same way on every character:
    u points as close to the character's front (-Y) as it can, v = axis x u."""
    a = _norm(axis)
    ref = np.array([0.0, -1.0, 0.0])
    if abs(a @ ref) > 0.9:  # foot bones run along Y: use down instead
        ref = np.array([0.0, 0.0, -1.0])
    u = _norm(ref - (ref @ a) * a)
    return u, np.cross(a, u)


def _args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


# --------------------------------------------------------------------------- Blender io

def _reset(bpy):
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _import_mesh(bpy, path):
    """Import a GLB/FBX/OBJ, bake every mesh into one object. Returns the object."""
    p = str(Path(path).resolve())
    before = set(bpy.data.objects)
    if p.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=p)
    elif p.endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=p)
    else:
        bpy.ops.wm.obj_import(filepath=p)
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    for o in meshes:
        o.data.transform(o.matrix_world)
        o.parent = None
        o.matrix_world.identity()
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    _triangulate(bpy, o)
    return o


def _triangulate(bpy, o):
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(o.data)
    bm.free()


def _mesh_arrays(o):
    """V (N,3), T (F,3) triangle vertex ids, UV (F,3,2) per corner or None, image (H,W,3) or None."""
    me = o.data
    V = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    V = V.reshape(-1, 3)
    me.calc_loop_triangles()
    T = np.zeros(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", T)
    T = T.reshape(-1, 3)
    UV = img = None
    if me.uv_layers.active is not None:
        L = np.zeros(len(me.loop_triangles) * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("loops", L)
        uv = np.zeros(len(me.loops) * 2)
        me.uv_layers.active.data.foreach_get("uv", uv)
        UV = uv.reshape(-1, 2)[L].reshape(-1, 3, 2)
    for m in me.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is not None:
                    w, h = n.image.size
                    px = np.zeros(w * h * 4, dtype=np.float32)
                    n.image.pixels.foreach_get(px)
                    img = px.reshape(h, w, 4)[::-1, :, :3].copy()  # top row first
                    break
        if img is not None:
            break
    return V, T, UV, img


def _new_mesh(bpy, name, V, T, UV=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in V], [], [tuple(int(i) for i in t) for t in T])
    me.update()
    if UV is not None:
        lay = me.uv_layers.new(name="UVMap")
        lay.data.foreach_set("uv", np.asarray(UV, float).reshape(-1))
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def _image_material(bpy, name, img_path):
    img = bpy.data.images.load(str(Path(img_path).resolve()))
    img.pack()
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.8
    return mat


# --------------------------------------------------------------------------- joints

def estimate_joints(V, T):
    """Guess the R15 joints of a body standing in an A-pose (arms clear of the body), facing -Y.

    Horizontal slices are split into blobs by gaps along X: legs are two blobs, the torso with
    hanging arms is three. Everything else comes from where those change and from proportions.
    """
    z0, z1 = V[:, 2].min(), V[:, 2].max()
    H = z1 - z0
    nz = 160
    edges = np.linspace(z0, z1, nz + 1)
    zi = np.clip(((V[:, 2] - z0) / H * nz).astype(int), 0, nz - 1)
    gap = 0.012 * H

    def blobs(i):
        x = np.sort(V[zi == i, 0])
        if len(x) < 3:
            return []
        cut = np.where(np.diff(x) > gap)[0]
        starts = np.r_[0, cut + 1]
        ends = np.r_[cut, len(x) - 1]
        return [(x[s], x[e]) for s, e in zip(starts, ends) if e - s >= 2]

    rows = [blobs(i) for i in range(nz)]
    mid = lambda i: (edges[i] + edges[i + 1]) / 2  # noqa: E731
    # crotch: the highest slice in the lower half still split into exactly two legs
    legs2 = [i for i in range(int(nz * 0.55)) if len(rows[i]) == 2]
    crotch_i = max(legs2) if legs2 else int(nz * 0.45)
    crotch = mid(crotch_i)
    # arms hang clear of the torso between the hands and the armpits: 3 blobs, side ones small
    arm_rows = [i for i in range(crotch_i, int(nz * 0.85)) if len(rows[i]) >= 3]
    armpit_i = max(arm_rows) if arm_rows else int(nz * 0.72)
    hand_i = min(arm_rows) if arm_rows else int(nz * 0.45)
    j = {"ground": np.array([0.0, 0.0, z0]), "head_top": np.array([0.0, 0.0, z1])}
    # neck: narrowest slice between the armpits and the top 8%
    widths = [(r[0][1] - r[0][0]) if len(r) == 1 else 9e9 for r in rows]
    lo_i, hi_i = armpit_i + 3, int(nz * 0.92)
    neck_i = min(range(lo_i, max(lo_i + 1, hi_i)), key=lambda i: widths[i]) if hi_i > lo_i else int(nz * 0.83)
    neck = mid(neck_i)
    sel = (zi >= neck_i - 1) & (zi <= neck_i + 1)
    ny = float(np.median(V[sel, 1])) if sel.any() else 0.0
    j["neck"] = np.array([0.0, ny, neck])
    j["head_top"][1] = ny
    pel_y = float(np.median(V[(zi >= crotch_i) & (zi <= crotch_i + 6), 1]))
    j["pelvis"] = np.array([0.0, pel_y, crotch + 0.05 * H])
    j["waist"] = np.array([0.0, pel_y, crotch + 0.16 * H])
    for s, sg in SIDES.items():
        # legs: blob centres below the crotch
        cx = []
        for i in range(int(nz * 0.06), crotch_i):
            r = rows[i]
            if len(r) == 2:
                b = r[1] if sg > 0 else r[0]
                cx.append(((b[0] + b[1]) / 2, mid(i)))
        cx = np.array(cx) if cx else np.array([[sg * 0.1 * H, crotch]])
        hipx = float(np.median(cx[-8:, 0]))
        ankle_z = z0 + 0.06 * H
        hip = np.array([hipx, pel_y, crotch + 0.02 * H])
        anklex = float(np.median(cx[:6, 0])) if len(cx) >= 6 else hipx
        foot = V[(V[:, 2] < z0 + 0.08 * H) & (np.sign(V[:, 0]) == sg)]
        ay = float(np.median(foot[:, 1])) if len(foot) else 0.0
        toe_y = float(foot[:, 1].min()) if len(foot) else ay - 0.1 * H
        j[f"{s}_hip"] = hip
        j[f"{s}_ankle"] = np.array([anklex, ay + 0.25 * (pel_y - ay), ankle_z])
        j[f"{s}_knee"] = (j[f"{s}_hip"] + j[f"{s}_ankle"]) / 2 + np.array([0, -0.01 * H, 0.02 * H])
        j[f"{s}_toe"] = np.array([anklex, toe_y + 0.02 * H, z0 + 0.02 * H])
        # arms: centre of the outer blob from the hand up to the armpit, a straight line fit
        pts = []
        for i in range(hand_i, armpit_i + 1):
            r = rows[i]
            if len(r) >= 3:
                b = r[-1] if sg > 0 else r[0]
                band = (zi == i) & (V[:, 0] >= b[0]) & (V[:, 0] <= b[1])
                pts.append([(b[0] + b[1]) / 2, float(np.median(V[band, 1])), mid(i)])
        pts = np.array(pts) if len(pts) >= 4 else None
        if pts is None:
            sh = np.array([sg * 0.13 * H, ny, neck - 0.07 * H])
            j[f"{s}_shoulder"] = sh
            j[f"{s}_tip"] = sh + np.array([sg * 0.12 * H, 0, -0.42 * H])
        else:
            c = pts.mean(0)
            d = _norm(np.linalg.svd(pts - c)[2][0])
            if d[2] > 0:
                d = -d  # point down the arm
            arm_top_z = mid(armpit_i) + 0.03 * H
            k = (arm_top_z - c[2]) / d[2]
            sh = c + k * d
            sh[0] = sg * max(abs(sh[0]) - 0.015 * H, 0.08 * H)
            j[f"{s}_shoulder"] = sh
            # fingertip: the lowest point on that side outside the legs' line
            side = V[(np.sign(V[:, 0]) == sg) & (np.abs(V[:, 0]) > abs(hipx) + 0.06 * H) & (V[:, 2] < c[2])]
            tz = float(side[:, 2].min()) if len(side) else z0 + 0.38 * H
            kt = (tz - sh[2]) / d[2]
            j[f"{s}_tip"] = sh + kt * d
        L = j[f"{s}_tip"] - j[f"{s}_shoulder"]
        j[f"{s}_elbow"] = j[f"{s}_shoulder"] + 0.43 * L + np.array([0, 0.01 * H, 0])
        j[f"{s}_wrist"] = j[f"{s}_shoulder"] + 0.80 * L
    j["ground_up"] = j["ground"] + np.array([0, 0, 0.05 * H])
    j["pelvis_up"] = j["pelvis"] + np.array([0, 0, 0.05 * H])
    return j


def load_joints(V, T, path=None):
    j = estimate_joints(V, T)
    if path:
        for k, v in json.loads(Path(path).read_text()).items():
            if k in j:
                j[k] = np.array(v, float) * MPS  # file is in studs
    j["ground"] = np.array([0.0, 0.0, 0.0])
    j["ground_up"] = np.array([0.0, 0.0, 0.05])
    j["pelvis_up"] = j["pelvis"] + np.array([0, 0, 0.05])
    return j


def joints_json(j):
    return {k: [round(float(x) / MPS, 3) for x in v] for k, v in j.items()}


# --------------------------------------------------------------------------- body split

def _coarse_labels(C, j):
    """Each face centre -> one of head/torso/limb chains, by distance to the chain's bones,
    scaled by how thick that chain is."""
    groups = {
        "torso": [("pelvis", "neck")],
        "head": [("neck", "head_top")],
    }
    for s in SIDES:
        groups[f"{s}_arm"] = [(f"{s}_shoulder", f"{s}_elbow"), (f"{s}_elbow", f"{s}_wrist"), (f"{s}_wrist", f"{s}_tip")]
        groups[f"{s}_leg"] = [(f"{s}_hip", f"{s}_knee"), (f"{s}_knee", f"{s}_ankle"), (f"{s}_ankle", f"{s}_toe")]
    names = list(groups)
    D = np.full((len(C), len(names)), np.inf)
    for gi, g in enumerate(names):
        for a, b in groups[g]:
            d, _ = _seg_dist(C, j[a], j[b])
            D[:, gi] = np.minimum(D[:, gi], d)
    # thickness of each chain: median distance of the faces that are nearest to it
    lab = D.argmin(1)
    rad = np.array([np.median(D[lab == gi, gi]) if (lab == gi).any() else 0.05 for gi in range(len(names))])
    lab = (D / np.maximum(rad, 1e-3)).argmin(1)
    # the head never reaches below the neck, the torso never below the crotch line
    neckz = j["neck"][2]
    lab[(np.array(names)[lab] == "head") & (C[:, 2] < neckz - 0.02)] = names.index("torso")
    return np.array(names)[lab]


def split_body(bpy, o, j):
    """Cut the body mesh into the 15 R15 parts along planes at the joints. Returns {part: object}."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(o.data)
    lay = bm.faces.layers.int.new("part")
    C = np.array([f.calc_center_median() for f in bm.faces])
    coarse = _coarse_labels(C, j)
    code = {p: i for i, p in enumerate(PARTS)}
    start = {"torso": "LowerTorso", "head": "Head"}
    for s in SIDES:
        start[f"{s}_arm"] = f"{s}UpperArm"
        start[f"{s}_leg"] = f"{s}UpperLeg"
    for f, c in zip(bm.faces, coarse):
        f[lay] = code[start[c]]

    def cut(sub_parts, co, no, pos_part, neg_part, near=None):
        co, no = np.asarray(co, float), _norm(no)
        faces = [f for f in bm.faces if PARTS[f[lay]] in sub_parts]
        if near is not None:
            ctr, rad = near
            faces = [f for f in faces if np.linalg.norm(np.array(f.calc_center_median()) - ctr) < rad]
        if not faces:
            return
        geom = list({v for f in faces for v in f.verts}) + list({e for f in faces for e in f.edges}) + faces
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, dist=1e-6)
        bm.faces.ensure_lookup_table()
        for f in bm.faces:
            if PARTS[f[lay]] not in sub_parts:
                continue
            c = np.array(f.calc_center_median())
            if near is not None and np.linalg.norm(c - near[0]) >= near[1] * 1.05:
                continue
            f[lay] = code[pos_part] if (c - co) @ no > 0 else code[neg_part]

    H = j["head_top"][2]
    # neck and waist
    cut({"Head", "LowerTorso"}, j["neck"], (0, 0, 1), "Head", "LowerTorso", near=(j["neck"], 0.12 * H))
    cut({"LowerTorso"}, j["waist"], (0, 0, 1), "UpperTorso", "LowerTorso")
    for s, sg in SIDES.items():
        up = j[f"{s}_elbow"] - j[f"{s}_shoulder"]
        lo = j[f"{s}_wrist"] - j[f"{s}_elbow"]
        hd = j[f"{s}_tip"] - j[f"{s}_wrist"]
        torso_like = {"UpperTorso", "LowerTorso", f"{s}UpperArm"}
        shoulder_no = _norm(_norm(up) + np.array([sg * 0.6, 0, 0.3]))
        cut(torso_like, j[f"{s}_shoulder"], shoulder_no, f"{s}UpperArm", "UpperTorso",
            near=(j[f"{s}_shoulder"], 0.16 * H))
        cut({f"{s}UpperArm"}, j[f"{s}_elbow"], _norm(up) + _norm(lo), f"{s}LowerArm", f"{s}UpperArm")
        cut({f"{s}LowerArm"}, j[f"{s}_wrist"], _norm(lo) + _norm(hd), f"{s}Hand", f"{s}LowerArm")
        ul = j[f"{s}_knee"] - j[f"{s}_hip"]
        ll = j[f"{s}_ankle"] - j[f"{s}_knee"]
        hip_no = _norm(_norm(ul) + np.array([sg * 0.5, 0, 0]))
        cut({"LowerTorso", f"{s}UpperLeg"}, j[f"{s}_hip"] + np.array([0, 0, -0.02 * H]), hip_no,
            f"{s}UpperLeg", "LowerTorso", near=(j[f"{s}_hip"], 0.14 * H))
        cut({f"{s}UpperLeg"}, j[f"{s}_knee"], _norm(ul) + _norm(ll), f"{s}LowerLeg", f"{s}UpperLeg")
        cut({f"{s}LowerLeg"}, j[f"{s}_ankle"] + np.array([0, 0, 0.01 * H]), (0, 0, -1), f"{s}Foot", f"{s}LowerLeg")
    # a cut can leave a crumb of one part stuck to another: give every crumb to its biggest neighbour
    for _ in range(3):
        changed = 0
        seen = set()
        bm.faces.index_update()
        counts = {}
        for f in bm.faces:
            counts[f[lay]] = counts.get(f[lay], 0) + 1
        for f0 in bm.faces:
            if f0.index in seen:
                continue
            lab0 = f0[lay]
            comp, stack = [], [f0]
            seen.add(f0.index)
            while stack:
                f = stack.pop()
                comp.append(f)
                for e in f.edges:
                    for g in e.link_faces:
                        if g.index not in seen and g[lay] == lab0:
                            seen.add(g.index)
                            stack.append(g)
            if len(comp) < 0.5 * counts.get(lab0, 1):
                nb = {}
                for f in comp:
                    for e in f.edges:
                        for g in e.link_faces:
                            if g[lay] != lab0:
                                nb[g[lay]] = nb.get(g[lay], 0) + 1
                if nb:
                    new = max(nb, key=nb.get)
                    for f in comp:
                        f[lay] = new
                    counts[lab0] -= len(comp)
                    counts[new] = counts.get(new, 0) + len(comp)
                    changed += 1
        if not changed:
            break
    labels = np.array([f[lay] for f in bm.faces])
    bm.to_mesh(o.data)
    bm.free()
    out = {}
    for pi, p in enumerate(PARTS):
        bmp = bmesh.new()
        bmp.from_mesh(o.data)
        bmp.faces.ensure_lookup_table()
        kill = [f for f, lb in zip(bmp.faces, labels) if lb != pi]
        bmesh.ops.delete(bmp, geom=kill, context="FACES")
        loose = [v for v in bmp.verts if not v.link_faces]
        bmesh.ops.delete(bmp, geom=loose, context="VERTS")
        _cap_holes(bmp)
        me = bpy.data.meshes.new(f"{p}_Geo")
        bmp.to_mesh(me)
        bmp.free()
        po = bpy.data.objects.new(f"{p}_Geo", me)
        bpy.context.scene.collection.objects.link(po)
        out[p] = po
    return out


def _cap_holes(bm):
    """Close every open boundary loop with a fan around its centre, so each part is watertight."""
    import bmesh

    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    edges = [e for e in bm.edges if e.is_boundary]
    used = set()
    for e0 in edges:
        if e0 in used:
            continue
        loop = [e0.verts[0], e0.verts[1]]
        used.add(e0)
        ok = True
        while loop[-1] is not loop[0]:
            nxt = [e for e in loop[-1].link_edges if e.is_boundary and e not in used]
            if not nxt:
                ok = False
                break
            used.add(nxt[0])
            loop.append(nxt[0].other_vert(loop[-1]))
            if len(loop) > 5000:
                ok = False
                break
        if not ok or len(loop) < 4:
            continue
        ring = loop[:-1]
        c = bm.verts.new(np.mean([v.co for v in ring], axis=0))
        for a, b in zip(ring, ring[1:] + ring[:1]):
            try:
                bm.faces.new((b, a, c))
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def _area(o):
    return sum(pl.area for pl in o.data.polygons)


def _seal(bpy, o, rounds=4):
    """Make a part a closed shell again after decimation: drop faces on edges shared by more than
    two faces, then cap the holes that leaves. FBX splits those edges, which Roblox reads as open."""
    import bmesh

    for _ in range(rounds):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bad = {f for e in bm.edges if len(e.link_faces) > 2 for f in e.link_faces}
        bad |= {f for f in bm.faces if f.calc_area() < 1e-12}
        seen = {}
        for f in bm.faces:  # the same triangle twice (a flap): FBX import keeps one and opens a hole
            seen.setdefault(frozenset(v.index for v in f.verts), []).append(f)
        bad |= {f for fs in seen.values() if len(fs) > 1 for f in fs}
        if not bad and not any(e.is_boundary for e in bm.edges):
            bm.free()
            return True
        if bad:
            bmesh.ops.delete(bm, geom=list(bad), context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        _cap_holes(bm)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.to_mesh(o.data)
        bm.free()
    o.data.validate(verbose=False)
    return False


def _closed_shell(bpy, o, voxel, cap):
    """Rebuild a mesh as one closed, manifold shell (voxel remesh), then bring it under cap
    triangles. UVs and texture are made afterwards, so throwing the old topology away is free."""
    bpy.context.view_layer.objects.active = o
    m = o.modifiers.new("vox", "REMESH")
    m.mode = "VOXEL"
    m.voxel_size = voxel
    m.adaptivity = 0.0
    m.use_smooth_shade = False
    bpy.ops.object.modifier_apply(modifier="vox")
    _triangulate(bpy, o)
    tris = len(o.data.polygons)
    if tris > cap:
        m = o.modifiers.new("dec", "DECIMATE")
        m.ratio = cap / tris
        m.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier="dec")
    _seal(bpy, o)
    return len(o.data.polygons)


def decimate_parts(bpy, parts):
    """Bring each of the six import assets under its triangle cap. The budget is shared out by
    surface area, so a hand doesn't keep more triangles than the forearm it hangs from."""
    rep = {}
    for asset, (names, cap) in ASSETS.items():
        objs = [parts[n] for n in names]
        target = cap * BUDGET_SHARE
        areas = np.array([_area(o) for o in objs])
        zs = [v.co.z for o in parts.values() for v in o.data.vertices]
        voxel = 0.0028 * (max(zs) - min(zs))  # about 6 mm on a 6-stud character
        for attempt in range(4):
            for o, ar in zip(objs, areas):
                _closed_shell(bpy, o, voxel, max(int(target * ar / areas.sum()), 60))
            total = sum(len(o.data.polygons) for o in objs)
            if total <= cap:
                break
            target *= 0.92
        rep[asset] = {"tris": total, "cap": cap}
    return rep


# --------------------------------------------------------------------------- texture rebake

def unwrap_together(bpy, objs, margin=0.006):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")


def rebake(bpy, src_V, src_T, src_UV, src_img, objs, size, out_png, pad=6):
    """Paint the new UV atlas of objs from the source mesh's texture: every texel finds the
    closest point on the source surface and takes its colour."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from PIL import Image

    sys.path.insert(0, str(HERE))
    from smooth_lib import dilate, raster

    bvh = BVHTree.FromPolygons([tuple(v) for v in src_V], [tuple(int(i) for i in t) for t in src_T])
    out = np.zeros((size, size, 3), np.float32)
    have = np.zeros((size, size), bool)
    sh, sw = src_img.shape[:2]
    for o in objs:
        V, T, UV, _ = _mesh_arrays(o)
        P2 = UV.reshape(-1, 2).copy()
        P2[:, 0] *= size
        P2[:, 1] = (1 - P2[:, 1]) * size
        TT = np.arange(len(T) * 3).reshape(-1, 3)
        PV = V[T].reshape(-1, 3)
        zb, fid, bary = raster(P2, np.zeros(len(P2)), TT, size, size)
        ys, xs = np.nonzero(fid >= 0)
        f = fid[ys, xs]
        b = bary[ys, xs]
        P = (PV[TT[f, 0]] * b[:, :1] + PV[TT[f, 1]] * b[:, 1:2] + PV[TT[f, 2]] * b[:, 2:3])
        col = np.zeros((len(P), 3), np.float32)
        hitf = np.zeros(len(P), np.int64)
        hitp = np.zeros((len(P), 3))
        for i, p in enumerate(P):
            loc, _, idx, _ = bvh.find_nearest(Vector(p))
            hitf[i] = idx
            hitp[i] = loc
        A, B, Cc = src_V[src_T[hitf, 0]], src_V[src_T[hitf, 1]], src_V[src_T[hitf, 2]]
        v0, v1, v2 = B - A, Cc - A, hitp - A
        d00 = (v0 * v0).sum(1)
        d01 = (v0 * v1).sum(1)
        d11 = (v1 * v1).sum(1)
        d20 = (v2 * v0).sum(1)
        d21 = (v2 * v1).sum(1)
        den = np.maximum(d00 * d11 - d01 * d01, 1e-18)
        w1 = (d11 * d20 - d01 * d21) / den
        w2 = (d00 * d21 - d01 * d20) / den
        w0 = 1 - w1 - w2
        uv = src_UV[hitf, 0] * w0[:, None] + src_UV[hitf, 1] * w1[:, None] + src_UV[hitf, 2] * w2[:, None]
        sx = np.clip((uv[:, 0] * sw).astype(int), 0, sw - 1)
        sy = np.clip(((1 - uv[:, 1]) * sh).astype(int), 0, sh - 1)
        col = src_img[sy, sx]
        out[ys, xs] = col
        have[ys, xs] = True
    # pad islands so filtering never reaches the empty background
    for _ in range(pad):
        grown = dilate(have) & ~have
        if not grown.any():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros(have.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sh_have = np.roll(have, (dy, dx), (0, 1))
            acc += np.roll(out, (dy, dx), (0, 1)) * sh_have[..., None]
            cnt += sh_have
        fill = grown & (cnt > 0)
        out[fill] = acc[fill] / cnt[fill][:, None]
        have |= fill
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out_png)
    return out_png


# --------------------------------------------------------------------------- armature, skin

def make_armature(bpy, j, name="R15"):
    arm = bpy.data.armatures.new(name)
    ao = bpy.data.objects.new(name, arm)
    bpy.context.scene.collection.objects.link(ao)
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for b, (h, t, par) in BONES.items():
        e = arm.edit_bones.new(b)
        e.head = tuple(j[h])
        e.tail = tuple(j[t]) if np.linalg.norm(j[t] - j[h]) > 1e-4 else tuple(j[h] + np.array([0, 0, 0.05]))
        e.roll = 0.0
        if par:
            e.parent = eb[par]
        eb[b] = e
    bpy.ops.object.mode_set(mode="OBJECT")
    return ao


def bone_segments(j):
    return {b: (j[h], j[t]) for b, (h, t, _) in BONES.items() if b not in ("Root", "HumanoidRootNode")}


def blend_weights(P, j, sigma=0.025, keep=4, allowed=None):
    """Smooth skin weights for clothing and cages: the nearest bones by distance, at most 4."""
    segs = bone_segments(j)
    names = [b for b in segs if allowed is None or b in allowed]
    D = np.stack([_seg_dist(P, *segs[b])[0] for b in names], 1)
    W = np.exp(-(D - D.min(1, keepdims=True)) / sigma)
    order = np.argsort(-W, axis=1)
    W2 = np.zeros_like(W)
    rows = np.arange(len(P))[:, None]
    W2[rows, order[:, :keep]] = W[rows, order[:, :keep]]
    W2[W2 < 0.02] = 0
    W2 /= np.maximum(W2.sum(1, keepdims=True), 1e-9)
    return names, W2


def skin(bpy, o, arm_obj, names=None, W=None, rigid=None):
    """Bind o to the armature: rigid to one bone, or with weights W (N, len(names))."""
    o.vertex_groups.clear()
    n = len(o.data.vertices)
    if rigid:
        g = o.vertex_groups.new(name=rigid)
        g.add(list(range(n)), 1.0, "REPLACE")
    else:
        for bi, b in enumerate(names):
            col = W[:, bi]
            idx = np.nonzero(col > 0)[0]
            if not len(idx):
                continue
            g = o.vertex_groups.new(name=b)
            for i in idx:
                g.add([int(i)], float(col[i]), "REPLACE")
    m = o.modifiers.new("Armature", "ARMATURE")
    m.object = arm_obj
    o.parent = arm_obj


# --------------------------------------------------------------------------- attachments

def attach_points(parts, j):
    """Where each body attachment goes, from the joints and the part surfaces. -> name: (pos, euler)"""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    def surface(part, origin, direction):
        o = parts[part]
        bvh = BVHTree.FromObject(o, bpy_depsgraph())
        d = _norm(direction)
        far = np.asarray(origin) + d * 2.0
        loc, _, _, _ = bvh.ray_cast(Vector(far), Vector(-d))
        return np.array(loc) if loc is not None else np.asarray(origin)

    head_c = (j["neck"] + j["head_top"]) / 2
    eye = j["neck"] + 0.55 * (j["head_top"] - j["neck"])
    chest = j["waist"] + 0.6 * (j["neck"] - j["waist"])
    waist = (j["pelvis"] + j["waist"]) / 2
    out = {
        "FaceCenter_Att": (head_c, (0, 0, 0)),
        "FaceFront_Att": (surface("Head", eye, (0, -1, 0)), (0, 0, 0)),
        "Hat_Att": (surface("Head", head_c, (0, 0, 1)), (0, 0, 0)),
        "Hair_Att": (surface("Head", head_c, (0, 0, 1)), (0, 0, 0)),
        "Neck_Att": (j["neck"].copy(), (0, 0, 0)),
        "BodyFront_Att": (surface("UpperTorso", chest, (0, -1, 0)), (0, 0, 0)),
        "BodyBack_Att": (surface("UpperTorso", chest, (0, 1, 0)), (0, 0, 0)),
        "Root_Att": (np.zeros(3), (0, 0, 0)),
        "WaistCenter_Att": (waist.copy(), (0, 0, 0)),
        "WaistFront_Att": (surface("LowerTorso", waist, (0, -1, 0)), (0, 0, 0)),
        "WaistBack_Att": (surface("LowerTorso", waist, (0, 1, 0)), (0, 0, 0)),
    }
    for s, sg in SIDES.items():
        col = j["neck"] + np.array([sg * 0.45 * abs(j[f"{s}_shoulder"][0]), 0, -0.02])
        out[f"{s}Collar_Att"] = (surface("UpperTorso", col, (0, 0, 1)), (0, 0, 0))
        sh_mid = j[f"{s}_shoulder"] + 0.15 * (j[f"{s}_elbow"] - j[f"{s}_shoulder"])
        out[f"{s}Shoulder_Att"] = (surface(f"{s}UpperArm", sh_mid, (0, 0, 1)), (0, 0, 0))
        grip = j[f"{s}_wrist"] + 0.45 * (j[f"{s}_tip"] - j[f"{s}_wrist"])
        out[f"{s}Grip_Att"] = (grip, (-math.pi / 2, 0, 0))  # perpendicular to the lower arm
        foot = (j[f"{s}_ankle"] + j[f"{s}_toe"]) / 2
        out[f"{s}Foot_Att"] = (np.array([foot[0], foot[1], 0.0]), (0, 0, 0))
    return out


def bpy_depsgraph():
    import bpy

    return bpy.context.evaluated_depsgraph_get()


def add_attachments(bpy, parts, pts, size=0.012):
    made = []
    for name, (pos, rot) in pts.items():
        bm_v = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]]) * size / 2
        F = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0)]
        o = _new_mesh(bpy, name, bm_v, F)
        o.location = tuple(pos)
        o.rotation_euler = tuple(rot)
        o.parent = parts[ATTACH[name]]
        made.append(name)
    return made


# --------------------------------------------------------------------------- Open-Ro cage

def cage_topology():
    """The fixed cage: per part, vertex count, faces (local ids) and per-corner UVs. Identical
    for every character."""
    out = {}
    for pi, p in enumerate(PARTS):
        rings, segs, cap = CAGE[p]
        nv = rings * segs + (1 if cap else 0)
        F, UV = [], []
        su, sv = pi % CAGE_SLOTS, pi // CAGE_SLOTS
        pad = 0.06

        def uv(k, s):
            u = (su + pad + (1 - 2 * pad) * (s / segs)) / CAGE_SLOTS
            v = (sv + pad + (1 - 2 * pad) * (k / max(rings - 1, 1)) * 0.9) / CAGE_SLOTS
            return (u, v)

        for k in range(rings - 1):
            for s in range(segs):
                a, b = k * segs + s, k * segs + (s + 1) % segs
                c, d = (k + 1) * segs + (s + 1) % segs, (k + 1) * segs + s
                F += [(a, b, c), (a, c, d)]
                UV += [(uv(k, s), uv(k, s + 1), uv(k + 1, s + 1)), (uv(k, s), uv(k + 1, s + 1), uv(k + 1, s))]
        if cap:
            ci = rings * segs
            k = rings - 1
            top = ((su + 0.5) / CAGE_SLOTS, (sv + 1 - pad) / CAGE_SLOTS)
            for s in range(segs):
                a, b = k * segs + s, k * segs + (s + 1) % segs
                F.append((a, b, ci))
                UV.append((uv(k, s), uv(k, s + 1), top))
        out[p] = (nv, np.array(F), np.array(UV))
    return out


def _cage_rays(p, j):
    """Origins and directions of the part's cage vertices: rings along the bone, spokes around it."""
    h, t, _ = BONES[p]
    A, B = j[h], j[t]
    rings, segs, cap = CAGE[p]
    axis = B - A
    a_n = _norm(axis)
    u, v = _frame(axis)
    O, D = [], []
    for k in range(rings):
        f = -CAGE_OVERLAP + (1 + 2 * CAGE_OVERLAP) * k / (rings - 1)
        c = A + f * axis
        for s in range(segs):
            th = 2 * math.pi * s / segs
            O.append(c)
            D.append(math.cos(th) * u + math.sin(th) * v)
    if cap:
        O.append(A + (1 - CAGE_OVERLAP) * axis)
        D.append(a_n)
    return np.array(O), np.array(D)


def fit_cage(bpy, target_objs, j, margin=CAGE_MARGIN, mode="inner", inner=None, reach=0.25):
    """Fit the fixed cage to a surface. mode 'inner': each spoke stops at the first surface it
    meets going out from the bone (the body). mode 'outer': start from the inner cage and push each
    spoke past the last surface of target_objs within reach (the garment), else keep the inner one.
    Returns {part: (N,3) vertex positions}."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    dg = bpy_depsgraph()
    bvh_all = {k: BVHTree.FromObject(o, dg) for k, o in target_objs.items()}
    res = {}
    for p in PARTS:
        O, D = _cage_rays(p, j)
        R = np.zeros(len(O))
        ok = np.zeros(len(O), bool)
        if mode == "inner":
            near = [p] + [q for q in PARTS if BONES[q][2] == p or BONES[p][2] == q]
            for i, (o_, d_) in enumerate(zip(O, D)):
                best = None
                for q in near:
                    if q not in bvh_all:
                        continue
                    loc, _, _, dist = bvh_all[q].ray_cast(Vector(o_), Vector(d_), reach)
                    if loc is not None and (best is None or dist < best):
                        best = dist
                if best is not None:
                    R[i], ok[i] = best + margin, True
        else:
            base = inner[p]
            r0 = np.linalg.norm(base - O, axis=1)
            for i, (o_, d_) in enumerate(zip(O, D)):
                far = None
                for bvh in bvh_all.values():
                    start, travelled = Vector(o_), 0.0
                    for _ in range(12):
                        loc, _, _, dist = bvh.ray_cast(start, Vector(d_), reach - travelled)
                        if loc is None:
                            break
                        travelled += dist + 1e-4
                        far = travelled if far is None or travelled > far else far
                        start = loc + Vector(d_) * 1e-4
                R[i] = max(r0[i], (far + margin) if far is not None else 0.0)
                ok[i] = True
        if not ok.all():
            # spokes that hit nothing take the mean of their ring (or the part's median)
            rings, segs, cap = CAGE[p]
            for i in np.nonzero(~ok)[0]:
                k = i // segs if i < rings * segs else rings - 1
                ring = slice(k * segs, (k + 1) * segs)
                good = ok[ring]
                R[i] = R[ring][good].mean() if good.any() else (np.median(R[ok]) if ok.any() else 0.05)
        # smooth radii around each ring once, so one stray hit doesn't make a spike
        rings, segs, cap = CAGE[p]
        Rr = R[: rings * segs].reshape(rings, segs)
        Rr = 0.5 * Rr + 0.25 * np.roll(Rr, 1, 1) + 0.25 * np.roll(Rr, -1, 1)
        R[: rings * segs] = Rr.reshape(-1)
        res[p] = O + D * R[:, None]
    return res


def cage_objects(bpy, fitted, topo, suffix, per_part=True, name=None):
    """Make cage meshes: one per part (body outer cages) or all parts in one (garment cages)."""
    objs = []
    if per_part:
        for p in PARTS:
            nv, F, UV = topo[p]
            objs.append(_new_mesh(bpy, f"{p}_{suffix}", fitted[p], F, UV))
        return objs
    Vs, Fs, UVs, off = [], [], [], 0
    for p in PARTS:
        nv, F, UV = topo[p]
        Vs.append(fitted[p])
        Fs.append(F + off)
        UVs.append(UV)
        off += nv
    return [_new_mesh(bpy, f"{name}_{suffix}", np.vstack(Vs), np.vstack(Fs), np.vstack(UVs))]


# --------------------------------------------------------------------------- export

def export_fbx(bpy, objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={"MESH", "ARMATURE"},
                             path_mode="COPY", embed_textures=True, mesh_smooth_type="FACE",
                             axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL",
                             add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X",
                             use_armature_deform_only=False, bake_anim=False)


def _save_blend(bpy, path):
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(path).resolve()))


# --------------------------------------------------------------------------- props (primitives)

def _prim(bpy, sh):
    """One primitive from a props.json shape, in studs, character space. Returns (V, F) in meters."""
    import bmesh
    from mathutils import Euler, Matrix, Vector

    k = sh["shape"]
    bm = bmesh.new()
    s = MPS
    if k == "box":
        bmesh.ops.create_cube(bm, size=1.0)
        sz = np.array(sh["size"], float) * s
        bmesh.ops.scale(bm, vec=Vector(sz), verts=bm.verts)
        if sh.get("round"):
            bmesh.ops.bevel(bm, geom=bm.edges[:] + bm.verts[:], offset=sh["round"] * s, segments=2, affect="EDGES")
    elif k in ("cylinder", "cone"):
        a = np.array(sh["from"], float) * s
        b = np.array(sh["to"], float) * s
        r1 = sh["radius"] * s
        r2 = sh.get("radius2", 0.0 if k == "cone" else sh["radius"]) * s
        L = float(np.linalg.norm(b - a))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=sh.get("segments", 12), radius1=r1, radius2=r2, depth=L)
        q = Vector(_norm(b - a)).to_track_quat("Z", "Y")
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector((a + b) / 2)) @ q.to_matrix().to_4x4(), verts=bm.verts)
        sh = dict(sh, at=[0, 0, 0], rot=[0, 0, 0])
    elif k == "sphere":
        bmesh.ops.create_uvsphere(bm, u_segments=sh.get("segments", 12), v_segments=8, radius=sh["radius"] * s)
    elif k == "torus":
        R, rr = sh["radius"] * s, sh["thickness"] * s
        n, m = sh.get("segments", 16), 6
        vs = [[bm.verts.new(((R + rr * math.cos(b)) * math.cos(a), (R + rr * math.cos(b)) * math.sin(a), rr * math.sin(b)))
               for b in np.linspace(0, 2 * math.pi, m, endpoint=False)] for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]
        for i in range(n):
            for jx in range(m):
                bm.faces.new((vs[i][jx], vs[(i + 1) % n][jx], vs[(i + 1) % n][(jx + 1) % m], vs[i][(jx + 1) % m]))
        if sh.get("scale"):
            bmesh.ops.scale(bm, vec=Vector(sh["scale"]), verts=bm.verts)
    elif k == "polygon":
        # an outline in the shape's own x/z plane (studs), extruded along y by thickness
        pts = [bm.verts.new((x * s, 0.0, z * s)) for x, z in sh["points"]]
        f = bm.faces.new(pts)
        ext = bmesh.ops.extrude_face_region(bm, geom=[f])
        bmesh.ops.translate(bm, vec=Vector((0, sh["thickness"] * s, 0)),
                            verts=[v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)])
        bmesh.ops.translate(bm, vec=Vector((0, -sh["thickness"] * s / 2, 0)), verts=bm.verts)
        if sh.get("edge"):  # thin the cutting edge: pinch verts flagged by index
            for i in sh["edge"]:
                for v in bm.verts:
                    if abs(v.co.x - pts[i].co.x) < 1e-7 and abs(v.co.z - pts[i].co.z) < 1e-7:
                        v.co.y *= 0.15
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
    elif k == "chain":
        # links along a polyline, every other one turned a quarter
        path = np.array(sh["path"], float) * s
        R, rr = sh["link"] * s, sh["thickness"] * s
        segl = np.linalg.norm(np.diff(path, axis=0), axis=1)
        total, step = segl.sum(), 1.6 * R
        nlinks = max(2, int(total / step))
        cum = np.r_[0, np.cumsum(segl)]
        for li in range(nlinks):
            d = li * step
            si = min(np.searchsorted(cum, d, side="right") - 1, len(segl) - 1)
            t = (d - cum[si]) / max(segl[si], 1e-9)
            c = path[si] + t * (path[si + 1] - path[si])
            ax = _norm(path[si + 1] - path[si])
            sub = bmesh.new()
            n, m = 10, 5
            vs = [[sub.verts.new(((R * 0.6 + rr * math.cos(b)) * math.cos(a), (R + rr * math.cos(b)) * math.sin(a), rr * math.sin(b)))
                   for b in np.linspace(0, 2 * math.pi, m, endpoint=False)] for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]
            for i in range(n):
                for jx in range(m):
                    sub.faces.new((vs[i][jx], vs[(i + 1) % n][jx], vs[(i + 1) % n][(jx + 1) % m], vs[i][(jx + 1) % m]))
            q = Vector(ax).to_track_quat("Y", "Z")
            rot = q.to_matrix().to_4x4() @ Matrix.Rotation(math.pi / 2 * (li % 2), 4, "Y")
            bmesh.ops.transform(sub, matrix=Matrix.Translation(Vector(c)) @ rot, verts=sub.verts)
            me = bpy.data.meshes.new("tmp")
            sub.to_mesh(me)
            sub.free()
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
        sh = dict(sh, at=[0, 0, 0], rot=[0, 0, 0])
    else:
        raise SystemExit(f"props: unknown shape {k}")
    if k not in ("cylinder", "cone", "chain"):
        rot = Euler([math.radians(x) for x in sh.get("rot", [0, 0, 0])]).to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(np.array(sh.get("at", [0, 0, 0]), float) * s)) @ rot, verts=bm.verts)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    V = np.array([v.co[:] for v in bm.verts])
    F = np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    return V, F


def build_props(bpy, spec, out_dir):
    """Each prop -> one mesh with a small palette texture. Returns [(name, object, attach)]."""
    from PIL import Image

    made = []
    for pr in spec["props"]:
        colors = sorted({sh["color"] for sh in pr["shapes"]})
        n = len(colors)
        cell = 8
        size = cell * max(2, int(math.ceil(math.sqrt(n))))
        pal = np.zeros((size, size, 3), np.uint8)
        cuv = {}
        per = size // cell
        for i, c in enumerate(colors):
            cx, cy = i % per, i // per
            pal[cy * cell:(cy + 1) * cell, cx * cell:(cx + 1) * cell] = [int(x * 255) for x in _hex(c)]
            cuv[c] = ((cx + 0.5) * cell / size, 1 - (cy + 0.5) * cell / size)
        png = Path(out_dir) / f"{pr['name']}_texture.png"
        Image.fromarray(pal).save(png)
        Vs, Fs, UVs, off = [], [], [], 0
        for sh in pr["shapes"]:
            V, F = _prim(bpy, sh)
            Vs.append(V)
            Fs.append(F + off)
            UVs.append(np.tile(np.array(cuv[sh["color"]]), (len(F), 3, 1)))
            off += len(V)
        VV = np.vstack(Vs)
        if pr.get("rot") or pr.get("at"):  # place the whole prop: shapes are in its own frame
            from mathutils import Euler

            R = np.array(Euler([math.radians(x) for x in pr.get("rot", [0, 0, 0])]).to_matrix())
            VV = VV @ R.T + np.array(pr.get("at", [0, 0, 0]), float) * MPS
        o = _new_mesh(bpy, pr["name"], VV, np.vstack(Fs), np.vstack(UVs))
        o.data.materials.append(_image_material(bpy, pr["name"], png))
        made.append((pr["name"], o, pr["attach"], png))
    return made


# --------------------------------------------------------------------------- garments

def _face_colors(V, T, UV, img):
    c = UV.mean(1)
    h, w = img.shape[:2]
    x = np.clip((c[:, 0] * w).astype(int), 0, w - 1)
    y = np.clip(((1 - c[:, 1]) * h).astype(int), 0, h - 1)
    return img[y, x]


def _align_translation(src_P, dst_P, iters=12):
    """Translation that best lays src points onto dst points (nearest neighbours, robust mean)."""
    from scipy.spatial import cKDTree

    tree = cKDTree(dst_P)
    off = np.zeros(3)
    for _ in range(iters):
        d, idx = tree.query(src_P + off)
        keep = d <= np.percentile(d, 80)
        off += (dst_P[idx[keep]] - (src_P[keep] + off)).mean(0)
    return off


def build_garments(bpy, clothed_path, spec, body, out_dir, texture=1024):
    """Cut each garment out of the painted clothed character by its colours, close it into a thin
    shell, skin it, give it inner and outer cages. Returns [(name, object, attach)]."""
    import bmesh

    o = _import_mesh(bpy, clothed_path)
    V, T, UV, img = _mesh_arrays(o)
    j = body["joints"]
    # line the clothed model up with the body by the head (bare on both sheets)
    neckz = j["neck"][2]
    off = _align_translation(V[V[:, 2] > neckz + 0.02], body["V"][body["V"][:, 2] > neckz + 0.02])
    off[2] = 0.0 if abs(off[2]) < 0.01 else off[2]
    V = V + off
    o.data.vertices.foreach_set("co", V.reshape(-1))
    o.data.update()
    fc = _face_colors(V, T, UV, img)
    tol = spec.get("tolerance", 0.14)
    all_cols = []
    for gname, g in spec["garments"].items():
        for c in g["colors"]:
            all_cols.append((gname, np.array(_hex(c))))
    for c in spec.get("not_garment", []):
        all_cols.append((None, np.array(_hex(c))))
    P = np.array([c for _, c in all_cols])
    d = np.linalg.norm(fc[:, None, :] - P[None], axis=2)
    nearest = d.argmin(1)
    owner = np.array([all_cols[i][0] or "" for i in nearest], dtype=object)
    owner[d.min(1) > tol] = ""
    made = []
    topo = body["topo"]
    for gname, g in spec["garments"].items():
        keep = owner == gname
        if keep.sum() < 50:
            print(f"cloth: {gname} has only {int(keep.sum())} faces with its colours, skipped", file=sys.stderr)
            continue
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f, k in zip(bm.faces, keep) if not k], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        # drop crumbs: islands under 3% of the garment
        bm.faces.ensure_lookup_table()
        seen, comps = set(), []
        for f0 in bm.faces:
            if f0.index in seen:
                continue
            comp, stack = [], [f0]
            seen.add(f0.index)
            while stack:
                f = stack.pop()
                comp.append(f)
                for e in f.edges:
                    for h in e.link_faces:
                        if h.index not in seen:
                            seen.add(h.index)
                            stack.append(h)
            comps.append(comp)
        total = sum(len(c) for c in comps)
        crumbs = [f for c in comps if len(c) < 0.03 * total for f in c]
        bmesh.ops.delete(bm, geom=crumbs, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        me = bpy.data.meshes.new(gname)
        bm.to_mesh(me)
        bm.free()
        go = bpy.data.objects.new(gname, me)
        bpy.context.scene.collection.objects.link(go)
        go.data.materials.clear()
        # thin shell, closed at the rims, under the 4,000-triangle cap
        m = go.modifiers.new("shell", "SOLIDIFY")
        m_thick = g.get("thickness", 0.06) * MPS
        m.thickness = m_thick
        m.offset = -1.0
        m.use_rim = True
        m.use_even_offset = True
        bpy.context.view_layer.objects.active = go
        bpy.ops.object.modifier_apply(modifier="shell")
        _closed_shell(bpy, go, min(0.004, m_thick / 3), g.get("max_tris", 3800))
        unwrap_together(bpy, [go])
        png = Path(out_dir) / f"{gname}_texture.png"
        rebake(bpy, V, T, UV, img, [go], texture, png)
        go.data.materials.append(_image_material(bpy, gname, png))
        # cages: inner = the body's cage, outer = pushed past this garment
        inner = body["cage"]
        outer = fit_cage(bpy, {gname: go}, j, mode="outer", inner=inner, reach=0.35)
        ci = cage_objects(bpy, inner, topo, "InnerCage", per_part=False, name=gname)[0]
        co = cage_objects(bpy, outer, topo, "OuterCage", per_part=False, name=gname)[0]
        att = g.get("attach", "BodyFront")
        a = _new_mesh(bpy, f"{att}_Att", np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]]) * 0.006,
                      [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0)])
        a.location = tuple(body["attach"][f"{att}_Att"][0])
        a.parent = go
        made.append((gname, go, ci, co, a, att, png, g.get("type", "Jacket")))
    bpy.data.objects.remove(o)
    return made


# --------------------------------------------------------------------------- commands

def _roblox_xyz(p):
    """Blender meters -> Roblox studs, with the same axis change the FBX export uses."""
    from bpy_extras.io_utils import axis_conversion

    M = np.array(axis_conversion(from_forward="Y", from_up="Z", to_forward="-Z", to_up="Y"))
    return (M @ (np.asarray(p, float) / MPS)).round(4).tolist()


def kit_luau(rep):
    """The character's data for CharacterKit.Assemble in Studio: which imported pieces are
    garments and props, and where each one's handle attachment sits."""
    def v3(xs):
        return "Vector3.new(" + ", ".join(f"{x:g}" for x in xs) + ")"
    lines = ["-- Made by scripts/roblox_character.py run. Data for CharacterKit.Assemble.", "return {",
             f'\tname = "{rep["name"]}",', "\tgarments = {"]
    for g in rep["garments"]:
        lines.append(f'\t\t{{ name = "{g["name"]}", accessoryType = "{g["type"]}", attachment = "{g["attachment"]}", '
                     f'handleAttachment = {v3(g["handle_attachment_position"])} }},')
    lines.append("\t},")
    lines.append("\tprops = {")
    for pr in rep["props"]:
        lines.append(f'\t\t{{ name = "{pr["name"]}", attachment = "{pr["attachment"]}", '
                     f'handleAttachment = {v3(pr["handle_attachment_position"])} }},')
    lines += ["\t},", "}", ""]
    return "\n".join(lines)


def cmd_run(a) -> int:
    import bpy

    t0 = time.time()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    steps = {}
    tick = [time.time()]

    def lap(k):
        steps[k] = round(time.time() - tick[0], 1)
        tick[0] = time.time()
        print(f"character: {k} {steps[k]}s", file=sys.stderr, flush=True)

    _reset(bpy)
    # ---- body
    src = _import_mesh(bpy, a.body)
    V, T, UV, img = _mesh_arrays(src)
    if UV is None or img is None:
        raise SystemExit("body: the GLB needs UVs and a texture (run smooth_forge.py run first)")
    j = load_joints(V, T, a.joints)
    (out / "joints.json").write_text(json.dumps(joints_json(j), indent=1))
    lap("joints")
    parts = split_body(bpy, src, j)
    bpy.data.objects.remove(src)
    lap("split")
    budget = decimate_parts(bpy, parts)
    lap("decimate")
    plist = [parts[p] for p in PARTS]
    unwrap_together(bpy, plist)
    rebake(bpy, V, T, UV, img, plist, a.texture, out / "body_texture.png")
    mat = _image_material(bpy, "Body", out / "body_texture.png")
    for o in plist:
        o.data.materials.clear()
        o.data.materials.append(mat)
    lap("texture")
    arm = make_armature(bpy, j)
    for p in PARTS:
        skin(bpy, parts[p], arm, rigid=p)
    pts = attach_points(parts, j)
    add_attachments(bpy, parts, pts)
    topo = cage_topology()
    cage = fit_cage(bpy, parts, j, mode="inner")
    cages = cage_objects(bpy, cage, topo, "OuterCage")
    for p, c in zip(PARTS, cages):
        skin(bpy, c, arm, rigid=p)
    lap("rig_cage")
    export_fbx(bpy, [arm] + plist + cages + [o for o in bpy.data.objects if o.name.endswith("_Att")], out / f"{a.name}_Body.fbx")
    lap("export_body")
    body = {"joints": j, "V": V, "attach": pts, "cage": cage, "topo": topo}
    report = {"name": a.name, "body": {"fbx": f"{a.name}_Body.fbx", "assets": budget},
              "garments": [], "props": [], "attachments": {k: _roblox_xyz(v[0]) for k, v in pts.items()}}
    hidden = set()
    # ---- garments
    if a.clothed and a.garments:
        spec = json.loads(Path(a.garments).read_text())
        for gname, go, ci, co, att, attname, png, gtype in build_garments(bpy, a.clothed, spec, body, out, a.texture):
            names, W = blend_weights(_mesh_arrays(go)[0], j)
            skin(bpy, go, arm, names, W)
            for c in (ci, co):
                n2, W2 = blend_weights(_mesh_arrays(c)[0], j)
                skin(bpy, c, arm, n2, W2)
            export_fbx(bpy, [arm, go, ci, co, att], out / f"{a.name}_{gname}.fbx")
            Vg = _mesh_arrays(go)[0]
            gc = (Vg.min(0) + Vg.max(0)) / 2
            gp = pts[f"{attname}_Att"][0]
            report["garments"].append({"name": gname, "fbx": f"{a.name}_{gname}.fbx", "type": gtype,
                                       "attachment": f"{attname}Attachment", "tris": len(go.data.polygons),
                                       "handle_attachment_position": [round(x, 4) for x in (np.array(_roblox_xyz(gp)) - np.array(_roblox_xyz(gc))).tolist()]})
            hidden |= {ci.name, co.name, att.name}
        lap("garments")
    # ---- props
    if a.props:
        spec = json.loads(Path(a.props).read_text())
        for name, po, attach, png in build_props(bpy, spec, out):
            Vp = _mesh_arrays(po)[0]
            centre = (Vp.min(0) + Vp.max(0)) / 2
            bp = pts[f"{attach}_Att"][0]
            bpy.ops.object.select_all(action="DESELECT")
            po.select_set(True)
            bpy.context.view_layer.objects.active = po
            bpy.ops.export_scene.fbx(filepath=str(out / f"{a.name}_{name}.fbx"), use_selection=True, object_types={"MESH"},
                                     path_mode="COPY", embed_textures=True, mesh_smooth_type="FACE",
                                     axis_forward="-Z", axis_up="Y", apply_scale_options="FBX_SCALE_ALL")
            size_studs = ((Vp.max(0) - Vp.min(0)) / MPS).round(3).tolist()
            report["props"].append({"name": name, "fbx": f"{a.name}_{name}.fbx", "attachment": f"{attach}Attachment",
                                    "handle_attachment_position": [round(x, 4) for x in (np.array(_roblox_xyz(bp)) - np.array(_roblox_xyz(centre))).tolist()],
                                    "tris": len(po.data.polygons), "size_studs": size_studs})
        lap("props")
    for o in bpy.data.objects:
        if o.name.endswith(("_OuterCage", "_InnerCage")) or o.name.endswith("_Att"):
            o.hide_render = True
            o.hide_set(True)
    _save_blend(bpy, out / f"{a.name}.blend")
    report["seconds"] = round(time.time() - t0, 1)
    report["steps"] = steps
    report["settings"] = {k: v for k, v in vars(a).items() if k != "fn"}
    (out / "character.json").write_text(json.dumps(report, indent=1))
    (out / f"{a.name}_Kit.luau").write_text(kit_luau(report))
    print("CHARACTER " + json.dumps({"seconds": report["seconds"], "garments": len(report["garments"]), "props": len(report["props"])}))
    return 0


def cmd_fixture(a) -> int:
    """A plain test mannequin (body.glb) and the same with a vest-coat and wide trousers
    (clothed.glb), painted in flat colours: for testing the scripts without Hunyuan. Never shown
    as a result."""
    import bpy
    import bmesh  # noqa: F401
    from PIL import Image

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    H = 6.0 * MPS
    sh_x, sh_z = 0.15 * H, 0.80 * H
    ang = math.radians(30)

    def body_elems(mb, clothed):
        def ball(p, r):
            e = mb.elements.new(type="BALL")
            e.co, e.radius = p, r

        def cap(a_, b_, r):
            a_, b_ = np.array(a_), np.array(b_)
            n = max(2, int(np.linalg.norm(b_ - a_) / (r * 0.5)))
            for t in np.linspace(0, 1, n):
                ball(tuple(a_ + t * (b_ - a_)), r)

        ball((0, 0, 0.92 * H), 0.075 * H)  # head
        cap((0, 0, 0.82 * H), (0, 0, 0.86 * H), 0.045 * H)  # neck
        cap((-0.07 * H, 0, 0.74 * H), (0.07 * H, 0, 0.74 * H), 0.09 * H)  # chest
        cap((0, 0, 0.66 * H), (0, 0, 0.56 * H), 0.075 * H)  # belly
        cap((-0.05 * H, 0, 0.52 * H), (0.05 * H, 0, 0.52 * H), 0.07 * H)  # hips
        for sg in (1, -1):
            sh = np.array([sg * sh_x, 0, sh_z])
            d = np.array([sg * math.sin(ang), 0, -math.cos(ang)])
            el, wr, tip = sh + 0.17 * H * d, sh + 0.33 * H * d, sh + 0.43 * H * d
            cap(sh, el, 0.042 * H)
            cap(el, wr, 0.034 * H)
            cap(wr, tip, 0.028 * H)
            hip = np.array([sg * 0.055 * H, 0, 0.48 * H])
            kn = np.array([sg * 0.06 * H, 0, 0.27 * H])
            an = np.array([sg * 0.06 * H, 0, 0.05 * H])
            cap(hip, kn, 0.058 * H)
            cap(kn, an, 0.042 * H)
            cap(an, an + np.array([0, -0.08 * H, -0.02 * H]), 0.032 * H)
            if clothed:
                cap(hip + np.array([sg * 0.01 * H, 0, 0]), kn + np.array([sg * 0.02 * H, 0, -0.03 * H]), 0.085 * H)
                cap(kn + np.array([sg * 0.02 * H, 0, -0.03 * H]), an + np.array([0, 0, 0.06 * H]), 0.07 * H)
        if clothed:
            cap((-0.075 * H, 0, 0.73 * H), (0.075 * H, 0, 0.73 * H), 0.1 * H)
            for z, r in ((0.56 * H, 0.105 * H), (0.46 * H, 0.12 * H), (0.38 * H, 0.13 * H)):
                cap((-0.03 * H, 0, z), (0.03 * H, 0, z), r)

    def make(clothed):
        _reset(bpy)
        mbd = bpy.data.metaballs.new("mb")
        mbd.resolution = 0.012
        mbd.threshold = 0.6
        mo = bpy.data.objects.new("mb", mbd)
        bpy.context.scene.collection.objects.link(mo)
        body_elems(mbd, clothed)
        bpy.context.view_layer.objects.active = mo
        mo.select_set(True)
        bpy.ops.object.convert(target="MESH")
        o = bpy.context.view_layer.objects.active
        V = _mesh_arrays(o)[0]
        o.data.vertices.foreach_set("co", (V - np.array([0, 0, V[:, 2].min()])).reshape(-1))
        m = o.modifiers.new("d", "DECIMATE")
        m.ratio = min(1.0, 24000 / max(1, len(o.data.polygons)))
        bpy.ops.object.modifier_apply(modifier="d")
        _triangulate(bpy, o)
        V, T, _, _ = _mesh_arrays(o)
        C = V[T].mean(1)
        x, y, z = C[:, 0], C[:, 1], C[:, 2]
        col = np.tile(np.array(_hex("#a8724f")), (len(C), 1))  # skin
        col[(z > 0.95 * H)] = _hex("#b5521f")  # hair
        col[(z > 0.84 * H) & (z < 0.9 * H) & (y < -0.02 * H)] = _hex("#b5521f")  # beard
        col[(z < 0.07 * H)] = _hex("#4a2e1c")  # boots
        if clothed:
            torso = (z > 0.5 * H) & (z < 0.82 * H) & (np.abs(x) < 0.17 * H)
            col[torso] = _hex("#c4622d")
            col[torso & (np.abs(x + (z - 0.66 * H) * 0.9) < 0.025 * H) & (y < 0)] = _hex("#1f4e5a")  # sash
            col[(z > 0.5 * H) & (z < 0.54 * H) & (np.abs(x) < 0.17 * H)] = _hex("#3b2416")  # belt
            col[(z > 0.07 * H) & (z < 0.5 * H)] = _hex("#d8c39a")  # trousers
            col[(z > 0.3 * H) & (z < 0.5 * H) & (np.abs(x) > 0.09 * H)] = _hex("#c4622d")  # coat hem
        else:
            col[(z > 0.38 * H) & (z < 0.56 * H) & (np.abs(x) < 0.15 * H)] = _hex("#2b2b30")  # shorts
        unwrap_together(bpy, [o])
        V, T, UV, _ = _mesh_arrays(o)
        sys.path.insert(0, str(HERE))
        from smooth_lib import raster

        S = 512
        P2 = UV.reshape(-1, 2).copy()
        P2[:, 0] *= S
        P2[:, 1] = (1 - P2[:, 1]) * S
        TT = np.arange(len(T) * 3).reshape(-1, 3)
        _, fid, _ = raster(P2, np.zeros(len(P2)), TT, S, S)
        tex = np.zeros((S, S, 3))
        tex[fid >= 0] = col[fid[fid >= 0]]
        name = "clothed" if clothed else "body"
        Image.fromarray((tex * 255).astype(np.uint8)).save(out / f"{name}_tex.png")
        o.data.materials.append(_image_material(bpy, name, out / f"{name}_tex.png"))
        o.name = name
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.ops.export_scene.gltf(filepath=str(out / f"{name}.glb"), export_format="GLB", use_selection=True)

    make(False)
    make(True)
    print(f"FIXTURE {out}")
    return 0


def _render_setup(bpy, size, samples=24):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.render.resolution_x = sc.render.resolution_y = size
    sc.render.film_transparent = False
    if sc.world is None:
        sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.92, 0.93, 0.95, 1)
    bg.inputs["Strength"].default_value = 0.9
    for n, rot, e in (("key", (math.radians(50), 0, math.radians(-35)), 3.2), ("fill", (math.radians(65), 0, math.radians(150)), 1.2)):
        if n not in bpy.data.objects:
            ld = bpy.data.lights.new(n, "SUN")
            ld.energy = e
            lo = bpy.data.objects.new(n, ld)
            sc.collection.objects.link(lo)
            lo.rotation_euler = rot
    if "cam" not in bpy.data.objects:
        cd = bpy.data.cameras.new("cam")
        cd.type = "ORTHO"
        co = bpy.data.objects.new("cam", cd)
        sc.collection.objects.link(co)
        sc.camera = co
    return sc.camera


def _shoot(bpy, cam, objs, yaw_deg, path, pad=1.12, pitch=0.0):
    from mathutils import Euler, Vector

    pts = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        pts += [oe.matrix_world @ v.co for v in me.vertices]
        oe.to_mesh_clear()
    P = np.array([p[:] for p in pts])
    lo, hi = P.min(0), P.max(0)
    c = (lo + hi) / 2
    r = float(np.linalg.norm(hi - lo)) / 2
    yaw = math.radians(yaw_deg)
    d = np.array([math.sin(yaw), -math.cos(yaw), 0.0])  # yaw 0: from the front (-Y)
    cam.location = Vector(c + d * (r * 4) + np.array([0, 0, math.sin(math.radians(pitch)) * r * 4]))
    cam.rotation_euler = Euler((math.radians(90 - pitch), 0, yaw), "XYZ")
    cam.data.ortho_scale = max(hi[2] - lo[2], max(hi[0] - lo[0], hi[1] - lo[1])) * pad
    cam.data.clip_end = r * 10
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def cmd_render(a) -> int:
    """Grading pictures: the dressed character from eight sides, the kit (body / garments /
    props laid out), a pose test that bends the rig, and the cages over the body."""
    import bpy
    from PIL import Image, ImageDraw

    out = Path(a.out)
    rd = out / "renders"
    rd.mkdir(exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    cam = _render_setup(bpy, a.size)
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    body = [o for o in objs if o.name.endswith("_Geo")]
    cages_body = [o for o in objs if o.name.endswith("_OuterCage") and o.name[:-10] in PARTS]
    garments = [o for o in objs if o.type == "MESH" and not o.name.endswith(("_Geo", "Cage", "_Att")) and o.parent and o.parent.type == "ARMATURE"]
    props = [o for o in objs if not o.name.endswith(("_Geo", "Cage", "_Att")) and o not in garments]
    show = body + garments + props

    def only(vis):
        for o in objs:
            o.hide_render = o not in vis

    only(show)
    frames = []
    for i, yaw in enumerate(range(0, 360, 45)):
        p = rd / f"turn_{i}.png"
        _shoot(bpy, cam, show, yaw, p)
        frames.append(Image.open(p).convert("RGB"))
    W = a.size
    sheet = Image.new("RGB", (W * 4, W * 2), "white")
    for i, f in enumerate(frames):
        sheet.paste(f, ((i % 4) * W, (i // 4) * W))
    sheet.save(rd / "turntable_sheet.png")
    frames[0].save(rd / "turntable.gif", save_all=True, append_images=frames[1:], duration=350, loop=0)
    # the kit, side by side: body, garments, props
    tiles = []
    for label, vis in (("body", body), ("garments", garments), ("props", props), ("dressed", show)):
        if not vis:
            continue
        only(vis)
        p = rd / f"kit_{label}.png"
        _shoot(bpy, cam, show, 25, p)
        im = Image.open(p).convert("RGB")
        ImageDraw.Draw(im).text((10, 10), label, fill=(30, 30, 30))
        tiles.append(im)
    kit = Image.new("RGB", (W * len(tiles), W), "white")
    for i, t in enumerate(tiles):
        kit.paste(t, (i * W, 0))
    kit.save(rd / "kit.png")
    # cages over the body (wire look: cages in a see-through blue)
    if cages_body:
        mat = bpy.data.materials.new("cage")
        mat.use_nodes = True
        b = mat.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.1, 0.45, 1.0, 1)
        b.inputs["Alpha"].default_value = 0.35
        for c in cages_body:
            c.hide_set(False)
            c.data.materials.clear()
            c.data.materials.append(mat)
        only(body + cages_body)
        _shoot(bpy, cam, body + cages_body, 25, rd / "cages.png")
    # pose test: bend arms, legs and head on the rig, render dressed
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if arm is not None:
        from mathutils import Euler

        pose = {"LeftUpperArm": (0, -35, 0), "RightUpperArm": (40, 0, 0), "LeftLowerArm": (0, 0, 0),
                "RightLowerArm": (50, 0, 0), "LeftUpperLeg": (-35, 0, 0), "LeftLowerLeg": (45, 0, 0),
                "Head": (0, 0, 20), "UpperTorso": (0, 0, -12)}
        for b, r in pose.items():
            pb = arm.pose.bones.get(b)
            if pb:
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = Euler([math.radians(x) for x in r])
        bpy.context.view_layer.update()
        only(body + garments)
        _shoot(bpy, cam, body + garments, 25, rd / "pose_test.png")
        for b in pose:
            pb = arm.pose.bones.get(b)
            if pb:
                pb.rotation_euler = Euler((0, 0, 0))
    print(f"RENDER {rd}")
    return 0


# --------------------------------------------------------------------------- import checks

def _mesh_stats(o):
    """Triangles, open edges, max influences, Root weight, vertex count of one imported mesh."""
    me = o.data
    tris = sum(len(pl.vertices) - 2 for pl in me.polygons)
    count = {}
    for pl in me.polygons:
        for e in pl.edge_keys:
            count[e] = count.get(e, 0) + 1
    open_edges = sum(1 for c in count.values() if c == 1)
    shared_edges = sum(1 for c in count.values() if c > 2)
    keys = [frozenset(pl.vertices) for pl in me.polygons]
    shared_edges += len(keys) - len(set(keys))  # a doubled face is a flap, not a closed surface
    gname = {g.index: g.name for g in o.vertex_groups}
    infl, root = 0, 0.0
    for v in me.vertices:
        ws = [g for g in v.groups if g.weight > 1e-4]
        infl = max(infl, len(ws))
        for g in ws:
            if gname.get(g.group) == "Root":
                root = max(root, g.weight)
    return {"tris": tris, "open_edges": open_edges, "shared_edges": shared_edges, "influences": infl, "root_weight": round(root, 4),
            "verts": len(me.vertices)}


def _import_fbx(bpy, path):
    _reset(bpy)
    bpy.ops.import_scene.fbx(filepath=str(path))
    return {o.name.split(".")[0]: o for o in bpy.data.objects}


def check_character(bpy, out):
    """Re-import every FBX the run wrote and hold it to the Roblox avatar and Open-Ro rules.
    Returns the report: one entry per file with its fails (empty list = passes)."""
    out = Path(out)
    rep = json.loads((out / "character.json").read_text())
    topo = cage_topology()
    rows = []

    def row(fbx, fails, info):
        rows.append({"fbx": fbx, "pass": not fails, "fails": fails, **info})

    # ---- body
    fbx = rep["body"]["fbx"]
    objs = _import_fbx(bpy, out / fbx)
    fails, info = [], {"assets": {}}
    arms = [o for o in objs.values() if o.type == "ARMATURE"]
    if len(arms) != 1:
        fails.append(f"want one armature, found {len(arms)}")
    else:
        bones = arms[0].data.bones
        for b, (_, _, parent) in BONES.items():
            if b not in bones:
                fails.append(f"bone {b} missing")
            elif (bones[b].parent.name if bones[b].parent else None) != parent:
                fails.append(f"bone {b} parent is {bones[b].parent.name if bones[b].parent else None}, want {parent}")
    stats = {}
    for p in PARTS:
        o = objs.get(f"{p}_Geo")
        if o is None:
            fails.append(f"{p}_Geo missing")
            continue
        st = stats[p] = _mesh_stats(o)
        if st["open_edges"] or st["shared_edges"]:
            fails.append(f"{p}_Geo not watertight ({st['open_edges']} open, {st['shared_edges']} over-shared edges)")
        if st["influences"] > 4:
            fails.append(f"{p}_Geo has {st['influences']} bone influences on one vertex (max 4)")
        if st["root_weight"] > 0:
            fails.append(f"{p}_Geo is weighted to Root")
        c = objs.get(f"{p}_OuterCage")
        if c is None:
            fails.append(f"{p}_OuterCage missing")
        elif len(c.data.vertices) != topo[p][0]:
            fails.append(f"{p}_OuterCage has {len(c.data.vertices)} verts, the Open-Ro cage has {topo[p][0]}")
    for asset, (members, cap) in ASSETS.items():
        n = sum(stats[m]["tris"] for m in members if m in stats)
        info["assets"][asset] = {"tris": n, "cap": cap}
        if n > cap:
            fails.append(f"{asset} has {n} triangles (cap {cap})")
    for att, part in ATTACH.items():
        o = objs.get(att)
        if o is None:
            fails.append(f"{att} missing")
        elif not o.parent or o.parent.name.split(".")[0] != f"{part}_Geo":
            fails.append(f"{att} should sit under {part}_Geo")
    geo = [o for o in objs.values() if o.name.endswith("_Geo")]
    if geo:
        import mathutils
        zs = [(o.matrix_world @ mathutils.Vector(c)).z for o in geo for c in o.bound_box]
        info["height_studs"] = round((max(zs) - min(zs)) / MPS, 2)
        if not 3.5 <= info["height_studs"] <= 9:
            fails.append(f"body is {info['height_studs']} studs tall (want 3.5 to 9)")
    row(fbx, fails, info)

    # ---- garments
    for g in rep.get("garments", []):
        objs = _import_fbx(bpy, out / g["fbx"])
        fails, name = [], g["name"]
        o = objs.get(name)
        ci, co = objs.get(f"{name}_InnerCage"), objs.get(f"{name}_OuterCage")
        att = objs.get(g["attachment"].replace("Attachment", "_Att"))
        if o is None:
            fails.append(f"mesh {name} missing")
            row(g["fbx"], fails, {})
            continue
        st = _mesh_stats(o)
        if st["tris"] > 4000:
            fails.append(f"{st['tris']} triangles (cap 4000)")
        if st["open_edges"] or st["shared_edges"]:
            fails.append(f"not watertight ({st['open_edges']} open, {st['shared_edges']} over-shared edges)")
        if st["influences"] > 4:
            fails.append(f"{st['influences']} influences on one vertex (max 4)")
        if st["root_weight"] > 0:
            fails.append("weighted to Root")
        want = sum(t[0] for t in topo.values())
        for c, nm in ((ci, "InnerCage"), (co, "OuterCage")):
            if c is None:
                fails.append(f"{name}_{nm} missing")
            elif len(c.data.vertices) != want:
                fails.append(f"{name}_{nm} has {len(c.data.vertices)} verts, want {want}")
        if ci is not None and co is not None and len(ci.data.vertices) == len(co.data.vertices):
            ui = [tuple(round(x, 5) for x in d.uv) for d in ci.data.uv_layers[0].data] if ci.data.uv_layers else []
            uo = [tuple(round(x, 5) for x in d.uv) for d in co.data.uv_layers[0].data] if co.data.uv_layers else []
            if ui != uo or not ui:
                fails.append("inner and outer cage UVs differ")
            Vi = np.array([v.co for v in ci.data.vertices])
            Vo = np.array([v.co for v in co.data.vertices])
            st["outer_gap_mm"] = round(float(np.linalg.norm(Vo - Vi, axis=1).mean()) * 1000, 1)
        if att is None:
            fails.append(f"{g['attachment']} missing")
        for img in bpy.data.images:
            if img.size[0] > 2048 or img.size[1] > 2048:
                fails.append(f"texture {img.name} is {img.size[0]}x{img.size[1]} (max 2048)")
        row(g["fbx"], fails, st)

    # ---- props (rigid accessories)
    for pr in rep.get("props", []):
        objs = _import_fbx(bpy, out / pr["fbx"])
        meshes = [o for o in objs.values() if o.type == "MESH"]
        fails = []
        if len(meshes) != 1:
            fails.append(f"want one mesh, found {len(meshes)}")
        st = _mesh_stats(meshes[0]) if meshes else {}
        if st and st["tris"] > 4000:
            fails.append(f"{st['tris']} triangles (cap 4000)")
        if max(pr["size_studs"]) > 12:
            fails.append(f"{max(pr['size_studs'])} studs long (looks wrong for a held or worn prop)")
        row(pr["fbx"], fails, st)

    ok = all(r["pass"] for r in rows)
    report = {"pass": ok, "files": rows}
    (out / "check.json").write_text(json.dumps(report, indent=1))
    return report


def cmd_check(a) -> int:
    import bpy
    rep = check_character(bpy, a.out)
    for r in rep["files"]:
        print(("PASS " if r["pass"] else "FAIL ") + r["fbx"] + ("" if r["pass"] else ": " + "; ".join(r["fails"])))
    return 0 if rep["pass"] else 3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="body + garments + props -> FBX files, character.blend, character.json")
    p.add_argument("body", help="painted, cleaned body GLB (smooth_forge.py run on the body sheet)")
    p.add_argument("--clothed", help="painted, cleaned clothed GLB (same character, same pose)")
    p.add_argument("--garments", help="garments.json: which painted colours belong to which garment")
    p.add_argument("--props", help="props.json: weapons and other props built from primitives")
    p.add_argument("--joints", help="joints.json (studs) to override any guessed joint")
    p.add_argument("--out", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--texture", type=int, default=1024)
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("fixture", help="a plain test mannequin, bare and clothed (tests only)")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_fixture)
    p = sub.add_parser("check", help="re-import the FBX files and check them against the Roblox rules")
    p.add_argument("out", help="the folder run wrote")
    p.set_defaults(fn=cmd_check)
    p = sub.add_parser("render", help="grading pictures from the character .blend")
    p.add_argument("blend")
    p.add_argument("--out", required=True)
    p.add_argument("--size", type=int, default=420)
    p.set_defaults(fn=cmd_render)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
