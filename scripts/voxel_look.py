#!/usr/bin/env python3
"""Voxel look passes and gates: fix the known visible failures in the method, pre-build.

Three commands, all plain Python (normalize also needs Pillow + numpy):

  normalize  cut views -> views-r6/ with an R6 head (~1/3 of height). The neck is
             found only in the band a 0.28-0.38 head puts it in (z 0.62H-0.72H,
             narrowest contiguous centre run, tie-break nearest the band centre),
             so a narrow waist below the band can never be taken for the neck.
             Per-character override: look.head_from (row, or fraction <= 1),
             via --config or --head-from; always recorded in look.json as
             head_from (voxel row at --height), head_from_image_row and
             head_from_fraction_bottom_up, for the forge split to reuse.
             Outside the band: nearest-row resample, one shared row map for
             every view, widths untouched, hip rescales with the body factor.
  apply      model.vox.json -> passes in the plan order, then writes look.json
             with the derived colours and boxes:
               palette dedup (<38, glow + derived face colours protected)
               -> per-part flatten (<3% snaps to nearest >=3% within 55)
               -> anti-banding median-of-3 along z (front, then side faces)
               -> face window (hair cleared to skin, templated eyes/brows/mouth
                  on skin buffers; colours derived from the sheet palette)
               -> hands: SOLID ROBLOX BLOCKS. No finger grooves ever (owner,
                  2026-12-12): hand = dominant-colour segment within the arm's
                  lowest max(4, ceil(20% of z-span)) rows (no hip clause - on
                  diagonal arms those rows also contain forearm); its bbox is
                  filled solid with the dominant colour, boundary/rig untouched.
               -> per-part depth caps (trim y only, front shape untouched)
               -> far-leg side-face tint x0.88
  check      model.vox.json -> {"pass", "problems", "measures"} like
             voxel_check.py; exit 0 pass, 3 fail. Seconds, pre-build.

Threshold reconciliations (docs/voxel-workflow-upgrade.md sections 1-6, as
amended by the measurement audit in snipe-for-anime-pixel/docs/voxel-audit.md
and the owner corrections of 2026-12-12; where the audit defines a measure
differently from the plan, the audit definition wins):

  depth       audit bbox depth/width per part (Y-span/X-span by part label),
              R6 caps: Torso <= 0.60 (aim ~0.55; R6 torso is 2 wide x 1 deep),
              Legs/Arms <= 1.00, Head <= 0.90 (hair volume). The plan per-row
              cap is kept as a second gate with the same caps; apply trims
              per row, which satisfies both. Accessories exempt; Torso below
              arms_from (robe hem) exempt. No torso-slab/taper gate: a uniform
              R6 torso is correct, so taper is reported as a measure only.
  hair        audit hair% = hair cells over the whole head front plane
              (top-15% colours expanded: dominant <70 RGB, other cores <45),
              gate <= 40%. Plus the plan face-window gate (<= 5% of window
              front cells within 35 RGB of the hair colour; templated eye/brow
              boxes are excluded from that count - fringe inside the eye area
              is caught by the next gate instead), 0% hair over the mirrored
              eye area (eye-component cells excluded), and audit eye-band
              hair < 55% (eye-component cells excluded).
  face rows   audit: each eye >= 5% of model height wide and >= 4 voxels tall,
              with a distinct brow row and a distinct mouth row (plus plan
              buffers: >= 1 skin row brow-to-eye and brow-to-hairline and
              around the mouth, >= 2 rows eye-to-mouth). The template eye
              width therefore takes the audit minimum over the plan formula.
  palette     plan <38 dedup/gate, but over USED colours only (audit
              definition). Protected: glow colours, derived eye/brow/mouth
              colours and tint colours (recorded in the model look block).
  hands       owner correction replaces finger grooves: solid single-colour
              block, gate hands_blocked. Hand width < 6 is a warning only.
              Opt out for non-humanoid hands with config {"hands": false}.
  head gate   head part share of height in 0.28-0.38 AND torso part share
              >= 0.15 (measured on the current Nami build, where the wrong
              waist split labels the whole upper body Head).

Face/hands gates fail only bipeds: config {"face": false} opts out, and a
model with no skin cluster (darkest-light head colour under 9 cells) is
treated as a creature and the face passes are skipped. Chopper-style hats:
config {"hair_exempt": true} (or face opt-out) skips the hair gates;
accessory parts (Hat, antlers, ...) are never Head front cells.
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import math
import sys
from pathlib import Path

DIRS = ("px", "nx", "py", "ny", "pz", "nz")  # face slots 4..9; front is ny (slot 7), model faces -Y
STANDARD_PARTS = ("Head", "Torso", "LeftArm", "RightArm", "LeftLeg", "RightLeg")

HEAD_BAND = (0.28, 0.38)
HEAD_TARGET = 0.33
HEAD_BAND_Z = (0.62, 0.72)          # neck rows for a head in HEAD_BAND
FACE_HAIR_WINDOW_MAX = 0.05         # plan: window front cells within 35 of hair
HAIR_HEAD_FRONT_MAX = 0.40          # audit: hair share of whole head front plane
EYEBAND_HAIR_MAX = 0.55             # audit: eye-band hair must be < 55%
EYE_MIN_W_FRAC = 0.05               # audit: eye width >= 5% of model height
EYE_MIN_H = 4                       # audit: eye height >= 4 voxels
DEPTH_CAPS = {"Head": 0.90, "Torso": 0.60, "LeftLeg": 1.00, "RightLeg": 1.00,
              "LeftArm": 1.00, "RightArm": 1.00}   # audit/R6 caps (plan torso 0.95 superseded)
PALETTE_MERGE_DIST = 38.0
FLATTEN_PCT = 0.03
FLATTEN_MAX_DIST = 55.0
LEG_SEP_MIN = 0.08                  # far leg side faces >= 8% darker (mean luminance)
LEG_TINT = 0.88
TORSO_MIN_SHARE = 0.15
HAND_WARN_WIDTH = 6


# --------------------------------------------------------------------------- small helpers

def _dist(a, b):
    return math.sqrt(sum((int(a[i]) - int(b[i])) ** 2 for i in range(3)))


def _lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]   # audit luminance weights


def _scale(rgb, f):
    return [max(0, min(255, round(int(v) * f))) for v in rgb]


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _top(counter):
    """Most common key, ties to the smallest key (deterministic)."""
    if not counter:
        return None
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def _components(cells):
    """4-connected components of a set of (x, z) cells."""
    left = set(cells)
    out = []
    while left:
        seed = left.pop()
        stack, comp = [seed], [seed]
        while stack:
            x, z = stack.pop()
            for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if n in left:
                    left.discard(n)
                    stack.append(n)
                    comp.append(n)
        out.append(comp)
    return out


def _bbox(cells):
    xs = [c[0] for c in cells]
    zs = [c[1] for c in cells]
    return [min(xs), max(xs), min(zs), max(zs)]   # [x0, x1, z0, z1]


def _comp_info(cells, hf):
    """Measure one front-plane component; hf maps (x,z) -> voxel."""
    cells = list(cells)
    col = _top(collections.Counter(hf[c][7] for c in cells))
    return {"cells": cells, "bbox": _bbox(cells), "w": _bbox(cells)[1] - _bbox(cells)[0] + 1,
            "h": _bbox(cells)[3] - _bbox(cells)[2] + 1, "area": len(cells),
            "cx": sum(c[0] for c in cells) / len(cells), "cz": sum(c[1] for c in cells) / len(cells),
            "colour_idx": col, "solid_share": (collections.Counter(hf[c][7] for c in cells)[col] / len(cells)) if cells else 0.0}


def _skin_neigh_frac(comp_cells, hf, skin_idx):
    s = set(comp_cells)
    tot = sk = 0
    for (x, z) in s:
        for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if n in hf and n not in s:
                tot += 1
                if hf[n][7] in skin_idx:
                    sk += 1
    return sk / tot if tot else 0.0


def _occ(model):
    return {(v[0], v[1], v[2]): v for v in model["voxels"]}


def _part_fronts(model):
    """part -> {(x,z): voxel at min y of that part} (audit front-plane definition)."""
    fronts = {}
    for v in model["voxels"]:
        d = fronts.setdefault(v[3], {})
        k = (v[0], v[2])
        if k not in d or v[1] < d[k][0]:
            d[k] = (v[1], v)
    return {p: {k: val[1] for k, val in d.items()} for p, d in fronts.items()}


def _mix_config(model, config):
    cfg = {}
    if isinstance(model.get("look"), dict):
        cfg.update(model["look"].get("config") or {})
        for k in ("arms_from", "side_faces", "face", "hands", "hair_exempt", "single_eye", "glow"):
            if k in model["look"]:
                cfg[k] = model["look"][k]
    if config:
        cfg.update(config)
    return cfg


def _load_config(path):
    if not path:
        return {}
    data = json.loads(Path(path).read_text())
    if isinstance(data.get("look"), dict):
        merged = dict(data)
        merged.update(data["look"])
        return merged
    return data


def _glow_rgbs(model, cfg):
    out = []
    pal = model["palette"]
    for v in model["voxels"]:
        if len(v) > 10 and v[10]:
            rgb = list(pal[v[8]])
            if rgb not in out:
                out.append(rgb)
    for c in cfg.get("glow") or []:
        if isinstance(c, str):
            s = c.lstrip("#")
            rgb = [int(s[i:i + 2], 16) for i in (0, 2, 4)]
        else:
            rgb = [int(x) for x in c]
        if rgb not in out:
            out.append(rgb)
    if isinstance(cfg.get("glow"), str):
        for part in cfg["glow"].split(","):
            part = part.strip()
            if part:
                s = part.lstrip("#")
                rgb = [int(s[i:i + 2], 16) for i in (0, 2, 4)]
                if rgb not in out:
                    out.append(rgb)
    return out


def _metadata_protected(model):
    out = []
    look = model.get("look") if isinstance(model.get("look"), dict) else {}
    dc = look.get("derived_colours") or {}
    vals = []
    if isinstance(dc, dict):
        vals = [v for v in dc.values() if v and v.get("rgb")]
        vals = [v["rgb"] for v in vals]
    elif isinstance(dc, list):
        vals = dc
    for key in ("protected_colours", "tint_colours"):
        for rgb in look.get(key) or []:
            if rgb and list(rgb) not in vals:
                vals.append(list(rgb))
    for rgb in vals:
        rgb = [int(x) for x in rgb]
        if rgb not in out:
            out.append(rgb)
    return out


def _protected_rgbs(model, cfg, derived=None):
    out = []
    for rgb in _glow_rgbs(model, cfg) + _metadata_protected(model):
        if rgb not in out:
            out.append(rgb)
    if derived:
        for key in ("eye", "brow", "mouth"):
            d = derived.get(key) or {}
            rgb = d.get("rgb") if isinstance(d, dict) else None
            if rgb and list(rgb) not in out:
                out.append([int(x) for x in rgb])
    return out


# --------------------------------------------------------------------------- head / audit colours / face geometry

def _head_info(model):
    parts = model.get("parts") or {}
    head = [v for v in model["voxels"] if v[3] == "Head"]
    H = model["size"][2]
    if not head:
        neck = parts.get("neck")
        return {"present": False, "neck": neck, "top": None, "height": None, "frac": ((H - neck) / H if neck is not None else None)}
    neck = min(v[2] for v in head)
    top = max(v[2] for v in head)
    rows = {}
    for v in head:
        rows.setdefault(v[2], []).append(v[0])
    head_widest = max(max(xs) - min(xs) + 1 for xs in rows.values())
    hx0 = min(v[0] for v in head)
    hx1 = max(v[0] for v in head)
    centre = parts.get("center_x")
    if centre is None:
        centre = (hx0 + hx1) / 2
    return {"present": True, "neck": neck, "top": top, "height": top - neck + 1,
            "frac": (top - neck + 1) / H, "head_widest": head_widest,
            "bbox": [hx0, hx1, neck, top], "centre_x": centre}


def _audit_colours(model, hf):
    """Audit definitions: hair set from top-15% head-front colours; skin = commonest
    light non-hair head colour, skin set within 55 RGB of it."""
    pal = model["palette"]
    if not hf:
        return {"hair_idx": set(), "hair_dom_idx": None, "skin_main_idx": None, "skin_idx": set(), "skin_cells": 0}
    zs = [z for (_, z) in hf]
    hz0, hz1 = min(zs), max(zs)
    hh = hz1 - hz0 + 1
    top_cells = [v[7] for (x, z), v in hf.items() if z >= hz0 + 0.85 * (hh - 1)]
    tc = collections.Counter(top_cells)
    thresh = max(5, 0.02 * len(top_cells)) if top_cells else 5
    core = {i for i, n in tc.items() if n >= thresh}
    dom = _top(tc)
    hair_idx = set()
    for i in range(len(pal)):
        if i in core:
            hair_idx.add(i)
        elif dom is not None and _dist(pal[i], pal[dom]) < 70:
            hair_idx.add(i)
        elif any(_dist(pal[i], pal[c]) < 45 for c in core):
            hair_idx.add(i)
    cand = collections.Counter(v[7] for v in hf.values() if v[7] not in hair_idx and _lum(pal[v[7]]) >= 90)
    skin_main = _top(cand)
    skin_idx = {i for i in range(len(pal)) if skin_main is not None and _dist(pal[i], pal[skin_main]) < 55 and i not in hair_idx}
    skin_cells = sum(1 for v in hf.values() if v[7] in skin_idx)
    return {"hair_idx": hair_idx, "hair_dom_idx": dom, "skin_main_idx": skin_main,
            "skin_idx": skin_idx, "skin_cells": skin_cells, "core_idx": core}


def _face_geometry(model, head, cfg):
    H = model["size"][2]
    neck, hh = head["neck"], head["height"]
    head_w = head["head_widest"]
    centre = head["centre_x"]
    wx0 = math.floor(centre - 0.32 * head_w)
    wx1 = math.ceil(centre + 0.32 * head_w) - 1
    wz0 = neck + math.floor(0.15 * hh)
    wz1 = neck + math.ceil(0.78 * hh) - 1
    face_w = wx1 - wx0 + 1
    eye_w_plan = _clamp(round(face_w * 0.17), 3, 5)
    eye_w_min = max(3, math.ceil(EYE_MIN_W_FRAC * H))
    eye_w = max(eye_w_plan, eye_w_min)
    cap = face_w // 4
    structural_cap_applied = False
    if cap >= eye_w_min:
        if eye_w > cap:
            eye_w = cap
            structural_cap_applied = True
    eye_h = _clamp(round(hh * 0.16), EYE_MIN_H, 6)
    eye_cz = int(round(neck + 0.60 * hh))
    eye_z0 = eye_cz - eye_h // 2
    eye_z1 = eye_z0 + eye_h - 1
    brow_h = 1 if H < 144 else 2
    brow_w = eye_w + 1
    brow_z0 = eye_z1 + 2
    mouth_w = _clamp(round(face_w * 0.30), 3, max(6, math.ceil(0.06 * H)))
    mouth_h = 1 if H < 144 else 2
    mouth_cz = int(round(neck + 0.32 * hh))
    mouth_z0 = mouth_cz - mouth_h // 2
    hb = head["bbox"]

    def clamp_box(box):
        return [max(hb[0], box[0]), min(hb[1], box[1]), max(neck, box[2]), min(hb[3], box[3])]

    def centred_box(cx, w, z0, h):
        x0 = int(round(cx - w / 2))
        return clamp_box([x0, x0 + w - 1, z0, z0 + h - 1])

    left_cx = centre - face_w * 0.28
    right_cx = centre + face_w * 0.28
    geom = {
        "centre_x": centre, "head_widest": head_w, "face_w": face_w,
        "window": clamp_box([wx0, wx1, wz0, wz1]),
        "eye_w": eye_w, "eye_h": eye_h, "eye_w_audit_min": eye_w_min,
        "eye_structural_cap_applied": structural_cap_applied,
        "eyes": {"Left": centred_box(left_cx, eye_w, eye_z0, eye_h),
                 "Right": centred_box(right_cx, eye_w, eye_z0, eye_h)},
        "brows": {"Left": centred_box(left_cx, brow_w, brow_z0, brow_h),
                  "Right": centred_box(right_cx, brow_w, brow_z0, brow_h)},
        "mouth": centred_box(centre, mouth_w, mouth_z0, mouth_h),
        "mouth_centre_z": mouth_cz, "eye_centre_z": eye_cz,
    }
    return geom


def _derive_feature_colours(model, hf, audit, geom, head):
    """Plan section 2 colour derivation, on audit skin/hair. Returns rgb dicts."""
    pal = model["palette"]
    skin_idx_main = audit["skin_main_idx"]
    if skin_idx_main is None:
        return None
    skin_rgb = list(pal[skin_idx_main])
    hair_rgb = list(pal[audit["hair_dom_idx"]]) if audit["hair_dom_idx"] is not None else list(skin_rgb)
    skin_lum = _lum(skin_rgb)
    neck, hh = head["neck"], head["height"]
    win = geom["window"]
    win_cells = [v for (x, z), v in hf.items() if win[0] <= x <= win[1] and win[2] <= z <= win[3]]
    # eye: darkest eye-band cluster >= 40 luminance below skin, big enough, else hair x0.55
    ez0 = neck + math.floor(0.52 * hh)
    ez1 = neck + math.ceil(0.68 * hh) - 1
    band = collections.Counter(v[7] for (x, z), v in hf.items()
                               if win[0] <= x <= win[1] and ez0 <= z <= ez1 and v[7] not in audit["skin_idx"])
    thresh = max(9, math.ceil(0.005 * max(1, len(win_cells))))
    cand = [( _lum(pal[i]), -n, i) for i, n in band.items() if n >= thresh and _lum(pal[i]) <= skin_lum - 40]
    if cand:
        cand.sort()
        eye_rgb = list(pal[cand[0][2]])
        eye_src = "eye_band_cluster"
    else:
        eye_rgb = _scale(hair_rgb, 0.55)
        eye_src = "hair_x0.55"
    # brow: commonest non-skin colour in the eye columns above the eyes, else hair x0.8
    brow_z0 = geom["eyes"]["Left"][3] + 2
    brow_cols = collections.Counter()
    for side in ("Left", "Right"):
        b = geom["brows"][side]
        for (x, z), v in hf.items():
            if b[0] <= x <= b[1] and brow_z0 <= z <= win[3] and v[7] not in audit["skin_idx"]:
                brow_cols[v[7]] += 1
    if brow_cols and max(brow_cols.values()) >= 3:
        bi = _top(brow_cols)
        brow_rgb = list(pal[bi])
        brow_src = "brow_cluster"
    else:
        brow_rgb = _scale(hair_rgb, 0.8)
        brow_src = "hair_x0.8"
    # mouth: darkest mouth-band cluster within 60 of skin-dark (skin x0.55), else skin x0.55
    skin_dark = _scale(skin_rgb, 0.55)
    mb = geom["mouth"]
    mouth_cols = collections.Counter()
    for (x, z), v in hf.items():
        if mb[0] - 1 <= x <= mb[1] + 1 and mb[2] - 1 <= z <= mb[3] + 1 and v[7] not in audit["skin_idx"]:
            mouth_cols[v[7]] += 1
    mcand = [(_lum(pal[i]), -n, i) for i, n in mouth_cols.items() if _dist(pal[i], skin_dark) <= 60]
    if mcand:
        mcand.sort()
        mouth_rgb = list(pal[mcand[0][2]])
        mouth_src = "mouth_band_cluster"
    else:
        mouth_rgb = skin_dark
        mouth_src = "skin_x0.55"
    return {"skin": {"rgb": skin_rgb, "idx": skin_idx_main},
            "hair": {"rgb": hair_rgb, "idx": audit["hair_dom_idx"]},
            "eye": {"rgb": eye_rgb, "source": eye_src},
            "brow": {"rgb": brow_rgb, "source": brow_src},
            "mouth": {"rgb": mouth_rgb, "source": mouth_src}}


def _ensure_colour(palette, rgb):
    rgb = [int(x) for x in rgb]
    if rgb in palette:
        return palette.index(rgb)
    palette.append(rgb)
    return len(palette) - 1


# --------------------------------------------------------------------------- passes: dedup, flatten, anti-banding

def _pass_dedup(model, protected_rgbs):
    pal = model["palette"]
    usage = collections.Counter()
    for v in model["voxels"]:
        for c in v[4:10]:
            usage[c] += 1
    protected = {tuple(rgb) for rgb in protected_rgbs}
    merges = []
    for _ in range(len(pal) * 4 + 4):
        used = [i for i in range(len(pal)) if usage.get(i, 0) > 0]
        best = None
        for ai, i in enumerate(used):
            if tuple(pal[i]) in protected:
                continue
            for j in used[ai + 1:]:
                if tuple(pal[j]) in protected:
                    continue
                d = _dist(pal[i], pal[j])
                if d < PALETTE_MERGE_DIST and (best is None or d < best[0]):
                    best = (d, i, j)
        if best is None:
            break
        d, i, j = best
        wi, wj = usage[i], usage[j]
        new_rgb = [round((pal[i][k] * wi + pal[j][k] * wj) / (wi + wj)) for k in range(3)]
        merges.append({"from": [list(pal[i]), list(pal[j])], "to": new_rgb, "distance": round(d, 1),
                       "usage": [wi, wj]})
        pal[i] = new_rgb
        for v in model["voxels"]:
            for s in range(4, 10):
                if v[s] == j:
                    v[s] = i
        usage[i] = wi + wj
        usage[j] = 0
    keep = [i for i in range(len(pal)) if usage.get(i, 0) > 0]
    remap = {old: new for new, old in enumerate(keep)}
    for v in model["voxels"]:
        for s in range(4, 10):
            v[s] = remap[v[s]]
    model["palette"] = [pal[i] for i in keep]
    return {"merges": merges, "palette_after": len(model["palette"])}


def _pass_flatten(model, protected_rgbs):
    pal = model["palette"]
    protected = {tuple(rgb) for rgb in protected_rgbs}
    per = {}
    for v in model["voxels"]:
        c = per.setdefault(v[3], collections.Counter())
        for ci in v[4:10]:
            c[ci] += 1
    maps = {}
    changed = 0
    for part, counter in per.items():
        total = sum(counter.values())
        dom = [i for i, n in counter.items() if n >= FLATTEN_PCT * total]
        mp = {}
        for i, n in counter.items():
            if n < FLATTEN_PCT * total and tuple(pal[i]) not in protected:
                near = None
                for j in dom:
                    d = _dist(pal[i], pal[j])
                    if d <= FLATTEN_MAX_DIST and (near is None or d < near[0]):
                        near = (d, j)
                if near:
                    mp[i] = near[1]
        maps[part] = mp
    for v in model["voxels"]:
        mp = maps.get(v[3]) or {}
        for s in range(4, 10):
            if v[s] in mp:
                v[s] = mp[v[s]]
                changed += 1
    return {"remapped_faces": changed, "parts": {p: len(m) for p, m in maps.items()}}


def _pass_antibanding(model):
    fixed_front = fixed_side = 0
    fronts = _part_fronts(model)
    snap = {}
    for part, grid in fronts.items():
        for (x, z), v in grid.items():
            snap[(part, x, z)] = v[7]
    changes = []
    for part, grid in fronts.items():
        for (x, z), v in grid.items():
            a = snap.get((part, x, z - 1))
            b = snap.get((part, x, z + 1))
            if a is not None and a == b and snap[(part, x, z)] != a:
                changes.append((v, a))
    for v, a in changes:
        v[7] = a
        fixed_front += 1
    for slot in (4, 5):  # px, nx side faces, median-of-3 along z per (part, x, y) column
        cols = {}
        for v in model["voxels"]:
            cols.setdefault((v[3], v[0], v[1]), {})[v[2]] = (v, v[slot])
        side_changes = []
        for col in cols.values():
            zs = sorted(col)
            for z in zs:
                if z - 1 in col and z + 1 in col:
                    a, b = col[z - 1][1], col[z + 1][1]
                    if a == b and col[z][1] != a:
                        side_changes.append((col[z][0], a))
        for v, a in side_changes:
            v[slot] = a
            fixed_side += 1
    return {"front_fixed": fixed_front, "side_fixed": fixed_side}


# --------------------------------------------------------------------------- passes: face, hands, depth, tint

def _paint_front(hf, box, idx):
    n = 0
    for z in range(box[2], box[3] + 1):
        for x in range(box[0], box[1] + 1):
            v = hf.get((x, z))
            if v is not None:
                v[7] = idx
                n += 1
    return n


def _pass_face(model, hf, audit, geom, derived, cfg):
    pal = model["palette"]
    skin_idx = _ensure_colour(pal, derived["skin"]["rgb"])
    eye_idx = _ensure_colour(pal, derived["eye"]["rgb"])
    brow_idx = _ensure_colour(pal, derived["brow"]["rgb"])
    mouth_idx = _ensure_colour(pal, derived["mouth"]["rgb"])
    hair_rgb = derived["hair"]["rgb"]
    win = geom["window"]
    hair_done = 0
    for (x, z), v in hf.items():
        if win[0] <= x <= win[1] and win[2] <= z <= win[3] and _dist(pal[v[7]], hair_rgb) <= 35:
            v[7] = skin_idx
            hair_done += 1
    painted = {}
    for side in ("Left", "Right"):
        eb = geom["eyes"][side]
        bb = geom["brows"][side]
        # skin buffers: brow-to-eye row, brow-to-hairline row, brow box itself first
        painted[f"skin_buffer_eye_{side}"] = _paint_front(hf, [bb[0], bb[1], eb[3] + 1, eb[3] + 1], skin_idx)
        painted[f"skin_buffer_hairline_{side}"] = _paint_front(hf, [bb[0], bb[1], bb[3] + 1, bb[3] + 1], skin_idx)
        painted[f"skin_under_brow_{side}"] = _paint_front(hf, bb, skin_idx)
        painted[f"brow_{side}"] = _paint_front(hf, bb, brow_idx)
        painted[f"eye_{side}"] = _paint_front(hf, eb, eye_idx)
    mb = geom["mouth"]
    painted["skin_around_mouth"] = _paint_front(hf, [mb[0], mb[1], mb[2] - 1, mb[3] + 1], skin_idx)
    painted["mouth"] = _paint_front(hf, mb, mouth_idx)
    glow_done = 0
    glow_set = {tuple(rgb) for rgb in _glow_rgbs(model, cfg)}
    if tuple(derived["eye"]["rgb"]) in glow_set:
        for side in ("Left", "Right"):
            eb = geom["eyes"][side]
            for z in range(eb[2], eb[3] + 1):
                for x in range(eb[0], eb[1] + 1):
                    v = hf.get((x, z))
                    if v is not None:
                        if len(v) == 10:
                            v.append(1)
                        else:
                            v[10] = 1
                        glow_done += 1
    return {"hair_recoloured": hair_done, "painted": painted, "glow_eye_voxels": glow_done,
            "indices": {"skin": skin_idx, "eye": eye_idx, "brow": brow_idx, "mouth": mouth_idx}}


def _hip_row(model, cfg):
    if cfg.get("arms_from") is not None:
        return int(cfg["arms_from"])  # depth-exemption fallback row
    parts = model.get("parts") or {}
    if parts.get("hip") is not None:
        return int(parts["hip"])
    torso = [v[2] for v in model["voxels"] if v[3] == "Torso"]
    return min(torso) if torso else model["size"][2] // 3


def _hand_region_voxels(model, part):
    """Hand = the bottom end of the arm only: the lowest max(4, ceil(20% of the
    arm z-span)) rows of that arm part, with no hip clause. Within those rows
    the hand itself is the dominant-base-colour segment (skin or glove): on a
    diagonal/A-pose arm the bottom rows also contain forearm, and the extent
    of the whole rows is still a 17-voxel paddle on Sanji (measured; the
    hand-colour segment bbox there is 9 wide). The bbox is the extent of that
    hand segment; the region is every arm voxel inside the bbox (fist shading
    voxels included), so the block fill recolours the whole hand area.
    Fallback: no dominant-colour voxel in the rows -> the whole bottom rows."""
    vs = [v for v in model["voxels"] if v[3] == part]
    if not vs:
        return [], None
    zlo = min(v[2] for v in vs)
    zhi = max(v[2] for v in vs)
    span = zhi - zlo + 1
    low = zlo + max(4, math.ceil(0.20 * span)) - 1
    bottom = [v for v in vs if v[2] <= low]
    if not bottom:
        return [], None
    dom = _top(collections.Counter(v[8] for v in bottom))
    seg = [v for v in bottom if v[8] == dom] or bottom
    bbox = [min(v[0] for v in seg), max(v[0] for v in seg),
            min(v[1] for v in seg), max(v[1] for v in seg),
            min(v[2] for v in seg), max(v[2] for v in seg)]
    region = [v for v in vs if bbox[0] <= v[0] <= bbox[1] and bbox[2] <= v[1] <= bbox[3]
              and bbox[4] <= v[2] <= bbox[5]]
    return region, bbox


def _pass_hands(model, cfg):
    info = {}
    if cfg.get("hands") is False:
        return {"skipped": "config hands=false", "hands": info}
    has_glow_slot = any(len(v) > 10 for v in model["voxels"])
    for part in ("LeftArm", "RightArm"):
        region, bbox = _hand_region_voxels(model, part)
        if not region:
            continue
        counter = collections.Counter()
        for v in region:
            for c in v[4:10]:
                counter[c] += 1
        dom = _top(counter)
        occ = _occ(model)
        filled = overlapped = 0
        for x in range(bbox[0], bbox[1] + 1):
            for y in range(bbox[2], bbox[3] + 1):
                for z in range(bbox[4], bbox[5] + 1):
                    cur = occ.get((x, y, z))
                    if cur is None:
                        nv = [x, y, z, part] + [dom] * 6
                        if has_glow_slot:
                            nv.append(0)
                        model["voxels"].append(nv)
                        occ[(x, y, z)] = nv
                        filled += 1
                    elif cur[3] != part:
                        overlapped += 1
        recoloured = 0
        for v in region:
            for s in range(4, 10):
                if v[s] != dom:
                    v[s] = dom
                    recoloured += 1
        width = bbox[1] - bbox[0] + 1
        info[part] = {"bbox_xyz": bbox, "width_x": width, "dominant_colour_idx": dom,
                      "dominant_colour_rgb": list(model["palette"][dom]), "filled_cells": filled,
                      "recoloured_faces": recoloured, "overlap_other_part_cells": overlapped,
                      "warning": (f"{part} hand width {width} < {HAND_WARN_WIDTH} voxels; "
                                  "solid block filled anyway, gate warns only" if width < HAND_WARN_WIDTH else None)}
    return {"hands": info}


def _pass_depth(model, cfg):
    caps = dict(DEPTH_CAPS)
    if isinstance(cfg.get("depth_caps"), dict):
        caps.update(cfg["depth_caps"])
    arms_from = cfg.get("arms_from")
    exempt_all = set(cfg.get("depth_exempt_parts") or [])
    # part depth centroid is global per part (plan: centred on part depth centroid),
    # so per-row windows line up and the part bbox depth obeys the cap too.
    part_centroid = {}
    by_part = {}
    for v in model["voxels"]:
        by_part.setdefault(v[3], []).append(v)
    for part, vs in by_part.items():
        part_centroid[part] = sum(v[1] for v in vs) / len(vs)
    # one aligned global depth window per part, sized by the part bbox cap, so
    # per-row windows nest inside it and the bbox depth obeys the cap as well
    # (rows can otherwise drift by a voxel and the union span breaks the cap).
    part_window = {}
    for part, vs in by_part.items():
        if part not in caps:
            continue
        use = [v for v in vs if not (part == "Torso" and arms_from is not None and v[2] < int(arms_from))]
        if not use:
            continue
        bw = max(v[0] for v in use) - min(v[0] for v in use) + 1
        limit = max(1, int(math.floor(caps[part] * bw)))
        gstart = int(round(part_centroid[part] - (limit - 1) / 2))
        part_window[part] = (limit, gstart)
    # front colour per (part, x, z) column before trimming: newly exposed front
    # voxels take this colour, so the front plane (incl. painted face features
    # on the old front layer) survives the trim exactly.
    front_colour = {}
    for v in model["voxels"]:
        k = (v[3], v[0], v[2])
        if k not in front_colour or v[1] < front_colour[k][0]:
            front_colour[k] = (v[1], v[7])
    front_colour = {k: val[1] for k, val in front_colour.items()}
    groups = {}
    for v in model["voxels"]:
        groups.setdefault((v[3], v[2]), []).append(v)
    remove = set()
    trimmed_rows = []
    per_part = {}
    for (part, z), vs in sorted(groups.items()):
        if part in exempt_all or part not in caps:
            continue
        if part == "Torso" and arms_from is not None and z < int(arms_from):
            continue
        width = max(v[0] for v in vs) - min(v[0] for v in vs) + 1
        depth = max(v[1] for v in vs) - min(v[1] for v in vs) + 1
        cap_int = max(1, int(math.floor(caps[part] * width)))
        centroid = part_centroid[part]
        win_limit, win_start = part_window.get(part, (cap_int, int(round(centroid - (cap_int - 1) / 2))))
        cap_int = min(cap_int, win_limit)
        if depth <= cap_int:
            continue
        start = win_start + (win_limit - cap_int) // 2
        marked = {id(v) for v in vs if v[1] < start or v[1] >= start + cap_int}
        # keep the front silhouette: a column that would vanish keeps its voxel nearest the centroid
        cols = {}
        for v in vs:
            cols.setdefault(v[0], []).append(v)
        for col in cols.values():
            if all(id(v) in marked for v in col):
                keep = min(col, key=lambda v: (abs(v[1] - centroid), v[1]))
                marked.discard(id(keep))
        remove |= marked
        trimmed_rows.append({"part": part, "z": z, "width": width, "depth_before": depth, "cap_depth": cap_int})
        per_part[part] = per_part.get(part, 0) + len(marked)
    recoloured = 0
    trimmed_keys = {(r["part"], r["z"]) for r in trimmed_rows}
    for (part, z), vs in groups.items():
        if (part, z) in trimmed_keys:
            for v in vs:
                if id(v) not in remove:
                    fc = front_colour.get((part, v[0], v[2]), v[7])
                    for s in (4, 5, 6, 7):  # px, nx, py, ny recoloured from the column front colour
                        if v[s] != fc:
                            v[s] = fc
                            recoloured += 1
    before = len(model["voxels"])
    model["voxels"] = [v for v in model["voxels"] if id(v) not in remove]
    return {"trimmed_voxels": before - len(model["voxels"]), "recoloured_faces": recoloured,
            "rows_trimmed": len(trimmed_rows), "per_part": per_part, "trimmed_rows": trimmed_rows[:50]}

def _far_near_legs(cfg):
    if cfg.get("side_faces") == "right":
        return "LeftLeg", "RightLeg"
    return "RightLeg", "LeftLeg"   # default --side-faces left: +X (LeftLeg) is the near side


def _pass_tint(model, cfg):
    far, near = _far_near_legs(cfg)
    occ = _occ(model)
    added = []
    tinted = 0
    for v in model["voxels"]:
        if v[3] != far:
            continue
        x, y, z = v[0], v[1], v[2]
        for slot, dx in ((4, 1), (5, -1)):
            nb = occ.get((x + dx, y, z))
            if nb is None or nb[3] != v[3]:
                target = _scale(model["palette"][v[slot]], LEG_TINT)
                idx = _ensure_colour(model["palette"], target)
                if target not in added and model["palette"].count(target) == 1 and idx == len(model["palette"]) - 1:
                    added.append(target)
                elif target not in added and target not in model["palette"][:-1]:
                    added.append(target)
                v[slot] = idx
                tinted += 1
    return {"far_leg": far, "near_leg": near, "factor": LEG_TINT, "faces_tinted": tinted, "colours_added": added}


def apply_look(model_in, config=None):
    """Run every look pass in plan order on a deep copy. Returns (model, look_record)."""
    model = copy.deepcopy(model_in)
    cfg = _mix_config(model, config or {})
    record_cfg = {k: v for k, v in cfg.items() if isinstance(v, (str, int, float, bool, list, dict)) or v is None}
    pal_before = len(model["palette"])
    fronts = _part_fronts(model)
    hf = fronts.get("Head", {})
    head = _head_info(model)
    audit = _audit_colours(model, hf) if hf else {"hair_idx": set(), "hair_dom_idx": None, "skin_main_idx": None, "skin_idx": set(), "skin_cells": 0}
    geom = _face_geometry(model, head, cfg) if head["present"] else None
    derived = None
    face_skip = None
    if cfg.get("face") is False:
        face_skip = "config face=false"
    elif not head["present"]:
        face_skip = "no Head part"
    elif audit["skin_main_idx"] is None or audit["skin_cells"] < 9:
        face_skip = "no skin cluster (creature)"
    else:
        derived = _derive_feature_colours(model, hf, audit, geom, head)
    protected = _protected_rgbs(model, cfg, derived)
    passes = {}
    passes["dedup"] = _pass_dedup(model, protected)
    passes["flatten"] = _pass_flatten(model, protected)
    passes["anti_banding"] = _pass_antibanding(model)
    # face colours may have been remapped by dedup (protected survivors keep their RGB);
    # re-resolve indices by RGB at paint time via _ensure_colour.
    if derived:
        fronts = _part_fronts(model)
        hf = fronts.get("Head", {})
        # audit skin/hair RGBs survive dedup (only protected feature colours are guaranteed);
        # recompute audit on the deduped model so skin is the merged skin RGB actually present.
        audit2 = _audit_colours(model, hf)
        if audit2["skin_main_idx"] is not None:
            derived["skin"]["rgb"] = list(model["palette"][audit2["skin_main_idx"]])
            derived["skin"]["idx"] = audit2["skin_main_idx"]
            derived["hair"]["rgb"] = list(model["palette"][audit2["hair_dom_idx"]]) if audit2["hair_dom_idx"] is not None else derived["hair"]["rgb"]
        passes["face"] = _pass_face(model, hf, audit2, geom, derived, cfg)
    else:
        passes["face"] = {"skipped": face_skip}
    passes["hands"] = _pass_hands(model, cfg)
    passes["depth"] = _pass_depth(model, cfg)
    passes["tint"] = _pass_tint(model, cfg)
    protected_final = _protected_rgbs(model, cfg, derived)
    for rgb in passes["tint"].get("colours_added") or []:
        if list(rgb) not in protected_final:
            protected_final.append(list(rgb))
    look = {
        "format": "openro-voxel-look/1",
        "config": record_cfg,
        "head_fraction": (round(head["frac"], 4) if head.get("frac") is not None else None),
        "head_from": (head["neck"] if head["present"] else (model.get("parts") or {}).get("neck")),
        "palette_before": pal_before,
        "derived_colours": ({k: {"rgb": v["rgb"], "source": v.get("source")} for k, v in derived.items()} if derived else {}),
        "protected_colours": protected_final,
        "tint_colours": passes["tint"].get("colours_added") or [],
        "face": ({"skipped": face_skip} if not derived else
                 {"window": geom["window"], "eyes": geom["eyes"], "brows": geom["brows"], "mouth": geom["mouth"],
                  "eye_w": geom["eye_w"], "eye_h": geom["eye_h"],
                  "eye_w_audit_min": geom["eye_w_audit_min"],
                  "eye_structural_cap_applied": geom["eye_structural_cap_applied"]}),
        "passes": passes,
    }
    model["look"] = look
    return model, look


# --------------------------------------------------------------------------- check: face analysis

def _skin_row(hf, skin_idx, x0, x1, z):
    cells = [v[7] for (x, zz), v in hf.items() if zz == z and x0 <= x <= x1]
    if not cells:
        return False
    return sum(1 for c in cells if c in skin_idx) / len(cells) >= 0.5


def _colour_components_in(hf, palette, skin_idx, pred, max_lum=None):
    groups = {}
    for (x, z), v in hf.items():
        if pred(x, z) and v[7] not in skin_idx and (max_lum is None or _lum(palette[v[7]]) <= max_lum):
            groups.setdefault(v[7], set()).add((x, z))
    out = []
    for idx, cells in groups.items():
        for comp in _components(cells):
            if len(comp) < 2:
                continue
            ci = _comp_info(comp, hf)
            ci["skin_neigh"] = _skin_neigh_frac(comp, hf, skin_idx)
            out.append(ci)
    return out


def _analyse_face(model, hf, head, audit, geom, derived, cfg):
    pal = model["palette"]
    H = model["size"][2]
    skin_idx = audit["skin_idx"]
    skin_lum = _lum(pal[audit["skin_main_idx"]])
    centre = geom["centre_x"]
    win = geom["window"]
    measures = {}
    problems = []

    def _box_component(box):
        """Largest single-colour non-skin component inside a template box, plus the
        skin share of the box perimeter ring (genuine features sit on skin buffers;
        a hair mass filling the box has a hair perimeter and is rejected)."""
        groups = {}
        for z in range(box[2], box[3] + 1):
            for x in range(box[0], box[1] + 1):
                v = hf.get((x, z))
                if v is not None and v[7] not in skin_idx:
                    groups.setdefault(v[7], set()).add((x, z))
        best = None
        for cells in groups.values():
            for comp in _components(cells):
                ci = _comp_info(comp, hf)
                ci["skin_neigh"] = _skin_neigh_frac(comp, hf, skin_idx)
                if best is None or ci["area"] > best["area"]:
                    best = ci
        ring = [(x, z) for z in range(box[2] - 1, box[3] + 2) for x in range(box[0] - 1, box[1] + 2)
                if (x == box[0] - 1 or x == box[1] + 1 or z == box[2] - 1 or z == box[3] + 1) and (x, z) in hf]
        perim = (sum(1 for c in ring if hf[c][7] in skin_idx) / len(ring)) if ring else 0.0
        area = (box[1] - box[0] + 1) * (box[3] - box[2] + 1)
        return best, perim, area

    def eye_side(side):
        box = geom["eyes"][side]
        bcx, bcz = (box[0] + box[1]) / 2, (box[2] + box[3]) / 2
        # template source: non-skin cells inside the template box
        tcells = {(x, z) for z in range(box[2], box[3] + 1) for x in range(box[0], box[1] + 1)
                  if (x, z) in hf and hf[(x, z)][7] not in skin_idx}
        best_t = None
        for comp in _components(tcells):
            ci = _comp_info(comp, hf)
            score = (ci["area"], -abs(ci["cx"] - bcx) - abs(ci["cz"] - bcz))
            if best_t is None or score > best_t[0]:
                best_t = (score, ci)
        best_t = best_t[1] if best_t else None
        ring = [(x, z) for z in range(box[2] - 1, box[3] + 2) for x in range(box[0] - 1, box[1] + 2)
                if (x == box[0] - 1 or x == box[1] + 1 or z == box[2] - 1 or z == box[3] + 1) and (x, z) in hf]
        perim_skin = (sum(1 for c in ring if hf[c][7] in skin_idx) / len(ring)) if ring else 0.0
        # audit source: non-skin, non-hair components in the eye band
        acells = {(x, z) for (x, z), v in hf.items()
                  if geom["eyes"][side][2] - 2 <= z <= geom["eyes"][side][3] + 2
                  and win[0] <= x <= win[1] and v[7] not in skin_idx and v[7] not in audit["hair_idx"]}
        best_a = None
        for comp in _components(acells):
            ci = _comp_info(comp, hf)
            if ci["w"] > 0.32 * head["head_widest"] or ci["h"] > 0.38 * head["height"] or ci["h"] < 2:
                continue
            if side == "Left" and ci["cx"] >= centre:
                continue
            if side == "Right" and ci["cx"] <= centre:
                continue
            overlap = len(set(comp) & {(x, z) for z in range(box[2], box[3] + 1) for x in range(box[0], box[1] + 1)})
            score = (ci["area"] + 2 * overlap, ci["area"])
            if best_a is None or score > best_a[0]:
                best_a = (score, ci)
        best_a = best_a[1] if best_a else None
        box_area = (box[1] - box[0] + 1) * (box[3] - box[2] + 1)
        if best_t and perim_skin >= 0.5 and best_t["area"] >= 0.6 * box_area:
            chosen, source = best_t, "template"
        elif best_a:
            chosen, source = best_a, "audit"
        elif best_t:
            chosen, source = best_t, "template_unbuffered"
        else:
            chosen, source = None, "none"
        if chosen:
            chosen = dict(chosen)
            chosen["source"] = source
            chosen["perimeter_skin_share"] = round(perim_skin, 3)
            chosen["colour_rgb"] = list(pal[chosen["colour_idx"]])
        return chosen

    eyes = {side: eye_side(side) for side in ("Left", "Right")}
    pair = bool(eyes["Left"] and eyes["Right"])
    single = bool(eyes["Left"]) != bool(eyes["Right"])
    measures["eye_mode"] = "pair" if pair else ("single" if single else "none")
    for side in ("Left", "Right"):
        e = eyes[side]
        measures[f"eye_{side}"] = None if not e else {
            "bbox": e["bbox"], "w": e["w"], "h": e["h"], "area": e["area"],
            "colour_rgb": e["colour_rgb"], "solid_share": round(e["solid_share"], 3),
            "source": e["source"], "centre": [round(e["cx"], 2), round(e["cz"], 2)]}
    eye_min_w = max(3, math.ceil(EYE_MIN_W_FRAC * H))
    size_bad = []
    for side in ("Left", "Right"):
        e = eyes[side]
        if not e:
            size_bad.append(f"{side} eye missing")
        elif e["w"] < eye_min_w or e["h"] < EYE_MIN_H:
            size_bad.append(f"{side} eye {e['w']}x{e['h']} (need w>={eye_min_w}, h>={EYE_MIN_H})")
    if size_bad:
        problems.append("eyes too small or missing: " + "; ".join(size_bad) +
                        f"; audit gate is width >=5% of height ({eye_min_w}) and height >=4")
    if single and not cfg.get("single_eye"):
        problems.append("only one eye found; a biped face needs both eyes (or config single_eye for a documented one-eye look)")
    solid_bad = [side for side in ("Left", "Right") if eyes[side] and eyes[side]["solid_share"] < 0.8]
    if solid_bad:
        detail = ", ".join("{} {:.0%}".format(s, eyes[s]["solid_share"]) for s in solid_bad)
        problems.append(f"{', '.join(solid_bad)} eye(s) are not a solid colour ({detail}); templated eyes must be one solid colour")
    cap_area = (geom["face_w"] / 4) * 6
    big = [side for side in ("Left", "Right") if eyes[side] and eyes[side]["area"] > cap_area]
    if big:
        problems.append(f"{', '.join(big)} eye area over the structural cap ({cap_area:.0f} cells = (faceW/4)*6)")
    if pair:
        sym = abs((eyes["Left"]["cx"] + eyes["Right"]["cx"]) / 2 - centre)
        zerr = abs(eyes["Left"]["cz"] - eyes["Right"]["cz"])
        measures["eye_centre_symmetry_err"] = round(sym, 2)
        measures["eye_centre_z_err"] = round(zerr, 2)
        if sym > 1 or zerr > 1:
            problems.append(f"eye centres asymmetric by {sym:.1f} x / {zerr:.1f} z voxels (>1); mirror the template boxes around the face centre")
    # hair over the (mirrored) eye area: hair cells in eye boxes + their mirrors, excluding eye-component cells
    union_cells = set()
    eye_cells = set()
    for side in ("Left", "Right"):
        e = eyes[side]
        box = e["bbox"] if e else geom["eyes"][side]
        if e:
            eye_cells |= set(e["cells"])
        for z in range(box[2], box[3] + 1):
            for x in range(box[0], box[1] + 1):
                union_cells.add((x, z))
        mx0 = int(round(2 * centre - box[1]))
        mx1 = int(round(2 * centre - box[0]))
        for z in range(box[2], box[3] + 1):
            for x in range(mx0, mx1 + 1):
                union_cells.add((x, z))
    present = [c for c in union_cells if c in hf]
    hair_over = [c for c in present if hf[c][7] in audit["hair_idx"] and c not in eye_cells]
    mirror_pct = len(hair_over) / max(1, len(present))
    measures["mirror_eye_hair_pct"] = round(mirror_pct, 4)
    measures["eye_hair_occlusion_pct"] = round(mirror_pct, 4)
    if mirror_pct > 0:
        label = "mirrored eye area" if single else "eye area"
        problems.append(f"hair covers {mirror_pct:.0%} of the {label} (gate 0%); clear the fringe over the eyes")
    # eye-band hair (audit central band)
    if eyes["Left"] or eyes["Right"]:
        zlo = min(e["bbox"][2] for e in eyes.values() if e)
        zhi = max(e["bbox"][3] for e in eyes.values() if e)
    else:
        zlo, zhi = geom["eyes"]["Left"][2], geom["eyes"]["Right"][3]
    hb = head["bbox"]
    bx0 = hb[0] + 0.2 * head["head_widest"]
    bx1 = hb[0] + 0.8 * head["head_widest"]
    band = [((x, z), v) for (x, z), v in hf.items() if zlo <= z <= zhi and bx0 <= x <= bx1]
    # eye-component cells are the eyes themselves, not fringe over them
    band_pct = (sum(1 for c, v in band if v[7] in audit["hair_idx"] and c not in eye_cells) / len(band)) if band else 0.0
    measures["eye_band_hair_pct"] = round(band_pct, 4)
    if band_pct >= EYEBAND_HAIR_MAX:
        problems.append(f"hair covers {band_pct:.0%} of the eye band (>=55% audit gate); the fringe is still over the eyes")
    # brows
    def brow_side(side):
        e = eyes[side]
        eye_top = e["bbox"][3] if e else geom["eyes"][side][3]
        eye_x = (e["bbox"][0], e["bbox"][1]) if e else (geom["eyes"][side][0], geom["eyes"][side][1])
        br = geom["brows"][side]
        tcomp, perim, tarea = _box_component(br)
        if tcomp and perim >= 0.5 and tcomp["area"] >= 0.6 * tarea:
            return tcomp
        zlo2 = eye_top + 1
        zhi2 = eye_top + 1 + max(2, round(0.25 * head["height"]))
        comps = _colour_components_in(
            hf, pal, skin_idx,
            lambda x, z: zlo2 <= z <= zhi2 and br[0] - 1 <= x <= br[1] + 1,
            max_lum=skin_lum - 20)
        cands = []
        for ci in comps:
            if ci["w"] < 3 or ci["w"] < ci["h"] or ci["h"] > max(2, round(0.12 * head["height"])) or ci["skin_neigh"] < 0.30:
                continue
            if ci["bbox"][2] < eye_top + 1:
                continue
            dist = abs(ci["cx"] - (br[0] + br[1]) / 2) + abs(ci["cz"] - (br[2] + br[3]) / 2)
            cands.append((dist, -ci["area"], ci))
        if not cands:
            return None
        cands.sort(key=lambda t: (t[0], t[1]))
        return cands[0][2]

    brows = {side: brow_side(side) for side in ("Left", "Right")}
    brow_present = {s: b is not None for s, b in brows.items()}
    measures["brow_present"] = brow_present
    if not all(brow_present.values()):
        problems.append("no distinct brow row over both eyes (audit face-row gate); paint a 1-row brow on skin above each eye")
    def buffer_rows(x0, x1, z_start, step, z_limit):
        n = 0
        z = z_start
        while (step > 0 and z <= z_limit) or (step < 0 and z >= z_limit):
            if not _skin_row(hf, skin_idx, x0, x1, z):
                break
            n += 1
            z += step
            if n >= 6:
                break
        return n

    brow_eye_buf = {}
    brow_hair_buf = {}
    for side in ("Left", "Right"):
        b = brows[side]
        if not b:
            brow_eye_buf[side] = 0
            brow_hair_buf[side] = 0
            continue
        e = eyes[side]
        eye_top = e["bbox"][3] if e else geom["eyes"][side][3]
        brow_eye_buf[side] = buffer_rows(b["bbox"][0], b["bbox"][1], eye_top + 1, 1, b["bbox"][2] - 1) if b["bbox"][2] > eye_top + 1 else 0
        brow_hair_buf[side] = buffer_rows(b["bbox"][0], b["bbox"][1], b["bbox"][3] + 1, 1, head["top"])
    measures["brow_eye_buffer_rows"] = brow_eye_buf
    measures["brow_hairline_buffer_rows"] = brow_hair_buf
    if all(brow_present.values()):
        if min(brow_eye_buf.values()) < 1:
            problems.append("brow-to-eye skin buffer under 1 row; leave a skin row between brow and eye")
        if min(brow_hair_buf.values()) < 1:
            problems.append("brow-to-hairline skin buffer under 1 row; leave a skin row above the brow")
    # mouth
    mb = geom["mouth"]
    mcomps = _colour_components_in(
        hf, pal, skin_idx,
        lambda x, z: mb[2] - max(2, round(0.08 * head["height"])) <= z <= mb[3] + max(2, round(0.08 * head["height"]))
        and mb[0] - 2 <= x <= mb[1] + 2,
        max_lum=skin_lum - 20)
    mcands = []
    for ci in mcomps:
        if ci["w"] < 3 or ci["w"] < 2 * ci["h"] or ci["h"] > max(5, round(0.15 * head["height"])) or ci["skin_neigh"] < 0.30:
            continue
        dist = abs(ci["cx"] - (mb[0] + mb[1]) / 2) + abs(ci["cz"] - (mb[2] + mb[3]) / 2)
        mcands.append((dist, -ci["area"], ci))
    mouth = None
    if mcands:
        mcands.sort(key=lambda t: (t[0], t[1]))
        mouth = mcands[0][2]
    tcomp, perim, tarea = _box_component(mb)
    if tcomp and perim >= 0.5 and tcomp["area"] >= 0.6 * tarea:
        mouth = tcomp  # templated mouth in the template box, on skin buffers
    measures["mouth_present"] = mouth is not None
    if mouth:
        measures["mouth"] = {"bbox": mouth["bbox"], "w": mouth["w"], "h": mouth["h"], "colour_rgb": list(pal[mouth["colour_idx"]])}
    else:
        problems.append("no distinct mouth row (audit face-row gate); paint a clear mouth on skin below the eyes")
    if mouth:
        above = buffer_rows(mouth["bbox"][0], mouth["bbox"][1], mouth["bbox"][2] - 1, -1, head["neck"])
        below = buffer_rows(mouth["bbox"][0], mouth["bbox"][1], mouth["bbox"][3] + 1, 1, head["top"])
        measures["mouth_buffer_rows"] = {"above": above, "below": below}
        if above < 1 or below < 1:
            problems.append("mouth needs >=1 skin row buffer above and below it")
        eye_bottom = min(e["bbox"][2] for e in eyes.values() if e) if (eyes["Left"] or eyes["Right"]) else geom["eyes"]["Left"][2]
        gap = eye_bottom - mouth["bbox"][3] - 1
        measures["eye_to_mouth_rows"] = gap
        if gap < 2:
            problems.append(f"only {gap} rows between eye and mouth (need >=2)")
    return measures, problems


# --------------------------------------------------------------------------- check: whole model

def check_model(model, config=None, model_path=None):
    cfg = _mix_config(model if isinstance(model, dict) else {}, config or {})
    problems = []
    measures = {"warnings": []}
    if not isinstance(model, dict) or "palette" not in model or "voxels" not in model or "size" not in model:
        return {"pass": False, "problems": ["not a model.vox.json (needs size, palette, voxels)"], "measures": measures}
    pal = model["palette"]
    W, D, H = model["size"]
    measures["model_height"] = H
    fronts = _part_fronts(model)
    hf = fronts.get("Head", {})
    head = _head_info(model)
    audit = _audit_colours(model, hf) if hf else {"hair_idx": set(), "hair_dom_idx": None, "skin_main_idx": None, "skin_idx": set(), "skin_cells": 0}
    derived = None
    geom = None
    face_skip = None
    if cfg.get("face") is False:
        face_skip = "config face=false"
    elif not head["present"]:
        face_skip = "no Head part (creature)"
    elif audit["skin_main_idx"] is None or audit["skin_cells"] < 9:
        face_skip = "no skin cluster (creature)"
    measures["face_skipped"] = face_skip
    # head / torso shares (voxel-derived; catches the neck=43 waist split)
    if head.get("frac") is not None:
        measures["head_fraction"] = round(head["frac"], 4)
        measures["head_neck_z"] = head["neck"]
        if not (HEAD_BAND[0] <= head["frac"] <= HEAD_BAND[1]):
            problems.append(f"head is {head['frac']:.0%} of height (neck z={head['neck']}), outside the R6 band "
                            f"{HEAD_BAND[0]:.0%}-{HEAD_BAND[1]:.0%}; fix the sheet proportions or the head_from split")
    torso_zs = [v[2] for v in model["voxels"] if v[3] == "Torso"]
    if torso_zs:
        torso_share = (max(torso_zs) - min(torso_zs) + 1) / H
        measures["torso_fraction"] = round(torso_share, 4)
        if torso_share < TORSO_MIN_SHARE:
            problems.append(f"torso part is only {torso_share:.0%} of height (<{TORSO_MIN_SHARE:.0%}); "
                            "the split likely labelled the upper body as Head (waist taken for the neck)")
        # taper is a measure only: a uniform-width R6 torso is correct
        by_z = {}
        for v in model["voxels"]:
            if v[3] == "Torso":
                by_z.setdefault(v[2], []).append(v[0])
        widths = {z: max(xs) - min(xs) + 1 for z, xs in by_z.items()}
        if widths:
            zs_sorted = sorted(widths)
            k = max(1, len(zs_sorted) // 5)
            waist = sum(widths[z] for z in zs_sorted[:k]) / k
            shoulder = sum(widths[z] for z in zs_sorted[-k:]) / k
            measures["torso_taper_shoulder_waist"] = round(shoulder / waist, 3) if waist else None
    if hf and not cfg.get("hair_exempt") and cfg.get("face") is not False:
        hair_pct = sum(1 for v in hf.values() if v[7] in audit["hair_idx"]) / len(hf)
        measures["hair_head_front_pct"] = round(hair_pct, 4)
        if hair_pct > HAIR_HEAD_FRONT_MAX:
            problems.append(f"hair covers {hair_pct:.0%} of the head front plane (>40% audit gate); "
                            "clear hair off the face or redraw the sheet with hair behind the face")
    if hf and audit["skin_main_idx"] is not None and audit["skin_cells"] >= 9 and head["present"]:
        geom = _face_geometry(model, head, cfg)
        derived = _derive_feature_colours(model, hf, audit, geom, head)
        if cfg.get("face") is not False:
            win = geom["window"]
            wcells = [v for (x, z), v in hf.items() if win[0] <= x <= win[1] and win[2] <= z <= win[3]]
            hair_rgb = derived["hair"]["rgb"]
            # templated eye/brow feature cells are not hair, even when the eye colour
            # is within 35 of the hair colour (e.g. black eyes on black hair); fringe
            # inside the eye area is caught separately by the mirror/occlusion gate.
            feat_boxes = list(geom["eyes"].values()) + list(geom["brows"].values())
            def _in_feat(x, z):
                return any(b[0] <= x <= b[1] and b[2] <= z <= b[3] for b in feat_boxes)
            cov = (sum(1 for (x, z), v in hf.items()
                       if win[0] <= x <= win[1] and win[2] <= z <= win[3] and not _in_feat(x, z)
                       and _dist(pal[v[7]], hair_rgb) <= 35) / len(wcells)) if wcells else 0.0
            measures["face_hair_coverage"] = round(cov, 4)
            measures["face_window"] = win
            if cov > FACE_HAIR_WINDOW_MAX:
                problems.append(f"hair covers {cov:.0%} of the face window front (>5% gate); clear the fringe from the window")
            fm, fp = _analyse_face(model, hf, head, audit, geom, derived, cfg)
            measures.update(fm)
            problems.extend(fp)
    # depth: audit bbox caps + plan per-row caps (same caps), accessories exempt
    caps = dict(DEPTH_CAPS)
    if isinstance(cfg.get("depth_caps"), dict):
        caps.update(cfg["depth_caps"])
    arms_from = cfg.get("arms_from")
    part_bbox = {}
    for v in model["voxels"]:
        if v[3] == "Torso" and arms_from is not None and v[2] < int(arms_from):
            continue  # robe hem below arms_from is exempt from the depth caps
        b = part_bbox.get(v[3])
        if b is None:
            part_bbox[v[3]] = [v[0], v[0], v[1], v[1], v[2], v[2]]
        else:
            b[0] = min(b[0], v[0]); b[1] = max(b[1], v[0]); b[2] = min(b[2], v[1]); b[3] = max(b[3], v[1])
    depth_bbox = {}
    for part, cap in caps.items():
        if part not in part_bbox:
            continue
        b = part_bbox[part]
        ratio = (b[3] - b[2] + 1) / (b[1] - b[0] + 1)
        depth_bbox[part] = round(ratio, 4)
        if ratio > cap:
            problems.append(f"{part} depth/width {ratio:.2f} (bbox) exceeds the {cap:.2f} cap (audit/R6 gate); "
                            "trim the depth toward the R6 section or redraw the sheet")
    measures["depth_bbox"] = depth_bbox
    rows = {}
    for v in model["voxels"]:
        if v[3] in caps:
            rows.setdefault((v[3], v[2]), []).append(v)
    worst_row = {}
    for (part, z), vs in rows.items():
        if part == "Torso" and arms_from is not None and z < int(arms_from):
            continue
        w = max(v[0] for v in vs) - min(v[0] for v in vs) + 1
        d = max(v[1] for v in vs) - min(v[1] for v in vs) + 1
        r = d / w
        if part not in worst_row or r > worst_row[part][0]:
            worst_row[part] = (r, z, w, d)
    measures["depth_row_max"] = {p: round(v[0], 4) for p, v in worst_row.items()}
    for part, (r, z, w, d) in sorted(worst_row.items()):
        if r > caps[part]:
            problems.append(f"{part} depth/width {r:.2f} at z={z} ({d} deep x {w} wide) exceeds the per-row cap {caps[part]:.2f}")
    # leg separation
    occ = _occ(model)
    def side_mean(part):
        vals = []
        for v in model["voxels"]:
            if v[3] != part:
                continue
            x, y, z = v[0], v[1], v[2]
            for slot, dx in ((4, 1), (5, -1)):
                nb = occ.get((x + dx, y, z))
                if nb is None or nb[3] != part:
                    vals.append(_lum(pal[v[slot]]))
        return (sum(vals) / len(vals)) if vals else None
    far, near = _far_near_legs(cfg)
    lum_far, lum_near = side_mean(far), side_mean(near)
    if lum_far is not None and lum_near:
        sep = (lum_near - lum_far) / lum_near
        measures["leg_separation_pct"] = round(sep, 4)
        measures["leg_side_lum"] = {"far": round(lum_far, 2), "near": round(lum_near, 2), "far_part": far, "near_part": near}
        if sep < LEG_SEP_MIN:
            problems.append(f"far leg ({far}) side faces are only {sep:.0%} darker than the near leg (need >=8%); "
                            "tint the far leg side faces x0.88 so the legs separate in profile")
    # palette dupes over used colours, protected pairs ignored
    used = sorted({c for v in model["voxels"] for c in v[4:10]})
    extra_protected = []
    look_path_protected = []
    if model_path is not None:
        sidecar = Path(model_path).parent / "look.json"
        if sidecar.exists() and sidecar.is_file():
            try:
                lj = json.loads(sidecar.read_text())
                for rgb in lj.get("protected_colours") or []:
                    look_path_protected.append([int(x) for x in rgb])
                dc = lj.get("derived_colours") or {}
                if isinstance(dc, dict):
                    for v in dc.values():
                        if isinstance(v, dict) and v.get("rgb"):
                            look_path_protected.append([int(x) for x in v["rgb"]])
            except Exception:
                pass
    protected = _protected_rgbs(model, cfg, derived)
    for rgb in look_path_protected:
        if rgb not in protected:
            protected.append(rgb)
    measures["protected_colours"] = protected
    pset = {tuple(rgb) for rgb in protected}
    pairs = []
    for ai, i in enumerate(used):
        if tuple(pal[i]) in pset:
            continue
        for j in used[ai + 1:]:
            if tuple(pal[j]) in pset:
                continue
            d = _dist(pal[i], pal[j])
            if d < PALETTE_MERGE_DIST:
                pairs.append((d, i, j))
    measures["palette_dupes"] = len(pairs)
    measures["palette_used"] = len(used)
    if pairs:
        pairs.sort()
        d, i, j = pairs[0]
        problems.append(f"{len(pairs)} used palette pairs within 38 RGB (worst #{i} {pal[i]} / #{j} {pal[j]} at {d:.1f}); "
                        "merge near-duplicates (look apply dedup)")
    # speckle: tiny same-colour front components touching the part's dominant colour.
    # Face feature boxes are exempt: templated eyes/brows/mouth are intentionally small.
    face_cells = set()
    if geom:
        for box in list(geom["eyes"].values()) + list(geom["brows"].values()) + [geom["mouth"]]:
            for z in range(box[2] - 1, box[3] + 2):  # feature rows plus their 1-row skin buffers
                for x in range(box[0], box[1] + 1):
                    face_cells.add((x, z))
    speckle_total = 0
    speckle_by_part = {}
    for part, grid in fronts.items():
        if not grid:
            continue
        counts = collections.Counter(v[7] for v in grid.values())
        dom = _top(counts)
        thr = max(4, math.ceil(0.005 * len(grid)))
        by_col = {}
        for (x, z), v in grid.items():
            by_col.setdefault(v[7], set()).add((x, z))
        bad = 0
        for cells in by_col.values():
            for comp in _components(cells):
                if len(comp) >= thr:
                    continue
                if face_cells and sum(1 for c in comp if c in face_cells) >= 0.5 * len(comp):
                    continue
                touches = any((nx, nz) in grid and grid[(nx, nz)][7] == dom
                              for (x, z) in comp for (nx, nz) in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)))
                if touches:
                    bad += 1
        if bad:
            speckle_by_part[part] = bad
            speckle_total += bad
    measures["speckle_components"] = speckle_by_part
    if speckle_total:
        problems.append(f"{speckle_total} speckle front components under the size floor touching a dominant colour "
                        f"({speckle_by_part}); flatten each part so rare colours snap to the nearest dominant")
    # banding: A-B-A single-row flips wider than 3 cells on part front grids
    flips = 0
    flip_cells = 0
    for part, grid in fronts.items():
        by_z = {}
        for (x, z), v in grid.items():
            by_z.setdefault(z, {})[x] = v[7]
        for z, row in by_z.items():
            if z - 1 not in by_z or z + 1 not in by_z:
                continue
            run_key = None
            run_len = 0
            for x in sorted(row):
                a, b, c = by_z[z - 1].get(x), row[x], by_z[z + 1].get(x)
                if (x, z) in face_cells:
                    a = None  # intentional face rows (brow/mouth) are not banding
                if a is not None and a == c and b != a:
                    key = (z, a, b)
                    if key == run_key and x == prev_x + 1:
                        run_len += 1
                    else:
                        if run_key is not None and run_len > 3:
                            flips += 1
                            flip_cells += run_len
                        run_key, run_len = key, 1
                else:
                    if run_key is not None and run_len > 3:
                        flips += 1
                        flip_cells += run_len
                    run_key, run_len = None, 0
                prev_x = x
            if run_key is not None and run_len > 3:
                flips += 1
                flip_cells += run_len
    measures["banding_flips"] = flips
    measures["banding_cells"] = flip_cells
    if flips:
        problems.append(f"{flips} A-B-A single-row banding flips wider than 3 cells on front faces; "
                        "run the median-of-3 anti-banding pass")
    # hands: solid Roblox blocks (owner correction; no grooves ever)
    if cfg.get("hands") is not False:
        hands = {}
        for part in ("LeftArm", "RightArm"):
            region, bbox = _hand_region_voxels(model, part)
            if not region:
                continue
            width = bbox[1] - bbox[0] + 1
            counter = collections.Counter()
            for v in region:
                for c in v[4:10]:
                    counter[c] += 1
            dom = _top(counter)
            single = all(all(c == dom for c in v[4:10]) for v in region)
            vol = (bbox[1] - bbox[0] + 1) * (bbox[3] - bbox[2] + 1) * (bbox[5] - bbox[4] + 1)
            arm_cells = sum(1 for v in model["voxels"] if v[3] == part and bbox[0] <= v[0] <= bbox[1]
                            and bbox[2] <= v[1] <= bbox[3] and bbox[4] <= v[2] <= bbox[5])
            occupancy = arm_cells / vol if vol else 0.0
            blocked = occupancy >= 1.0 and single
            warn = width < HAND_WARN_WIDTH
            hands[part] = {"bbox_xyz": bbox, "width_x": width, "occupancy": round(occupancy, 4),
                           "single_colour": bool(single), "blocked": bool(blocked),
                           "warning_lt6": bool(warn),
                           "dominant_colour_rgb": list(pal[dom]) if dom is not None else None}
            if warn:
                measures["warnings"].append(f"{part} hand width {width} < {HAND_WARN_WIDTH} voxels (hands_blocked is warning-only below 6; sheet redraw or edits decide)")
            elif not blocked:
                problems.append(f"{part} hand is not a solid Roblox block (bbox fill {occupancy:.0%}, "
                                f"single_colour={single}); fill the hand bbox with its dominant colour, no finger grooves")
        measures["hands"] = hands
    measures["warnings"] = measures["warnings"]
    return {"pass": not problems, "problems": problems, "measures": measures}


# --------------------------------------------------------------------------- normalize (image space)

def _need_pil():
    try:
        import numpy  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as e:
        raise SystemExit(f"normalize needs Pillow and numpy ({e})")


def _runs_bool(row, gap=0):
    runs, start, last = [], None, None
    for i, f in enumerate(row):
        if f:
            if start is None:
                start = i
            elif i - last - 1 > gap:
                runs.append((start, last + 1))
                start = i
            last = i
    if start is not None:
        runs.append((start, last + 1))
    return runs


def _centre_run_widths(mask):
    """Bottom-up centre-run widths: mask is top-down bool fg cropped to the drawing."""
    H = mask.shape[0]
    F = mask[::-1]
    xs = [x for x in range(mask.shape[1]) if any(F[:, x])]
    if not xs:
        return [], 0.0
    cx = (min(xs) + max(xs) + 1) / 2
    widths = []
    for z in range(H):
        runs = _runs_bool(F[z].tolist(), 0)
        c = [r for r in runs if r[0] <= cx < r[1]]
        widths.append(c[0][1] - c[0][0] if c else 0)
    return widths, cx


def _detect_neck(mask, override=None):
    """Band-constrained neck detector (2026-12-12 authority): narrowest centre-run
    row with z in [0.62H, 0.72H], tie-break nearest the band centre (0.67H).
    If the winner sits on a band edge, extend the search on that side only
    (z in [0.50H, lo] or [hi, 0.90H]) for the warp measurement: an edge winner
    means the true neck lies outside the band. Returns a dict."""
    H = mask.shape[0]
    widths, cx = _centre_run_widths(mask)
    lo = math.ceil(HEAD_BAND_Z[0] * H)
    hi = math.floor(HEAD_BAND_Z[1] * H)
    band_centre = 0.67 * H
    if override is not None:
        if isinstance(override, float):
            neck = int(round(override * H))
            neck = _clamp(neck, 0, H - 1)
            src = "override_fraction"
        else:
            neck = _clamp(int(override), 0, H - 1)
            src = "override_row"
        return {"neck_z": neck, "method": src, "centre_x": cx, "widths": widths}
    def pick(zs):
        return min(zs, key=lambda z: (widths[z], abs(z - band_centre), z))
    neck = pick(list(range(lo, hi + 1)))
    method = "band_narrowest_centre_run"
    if neck == lo:
        ext = pick(list(range(math.ceil(0.50 * H), lo))) if lo > math.ceil(0.50 * H) else None
        if ext is not None and widths[ext] < widths[neck]:
            neck, method = ext, "band_edge_extension_down"
    elif neck == hi:
        ext = pick(list(range(hi + 1, math.floor(0.90 * H) + 1))) if hi < math.floor(0.90 * H) else None
        if ext is not None and widths[ext] < widths[neck]:
            neck, method = ext, "band_edge_extension_up"
    return {"neck_z": neck, "method": method, "centre_x": cx, "widths": widths, "band": [lo, hi]}


def _hip_row_image(mask):
    H = mask.shape[0]
    F = mask[::-1]
    xs = [x for x in range(mask.shape[1]) if any(F[:, x])]
    if not xs:
        return 0
    cx = (min(xs) + max(xs) + 1) / 2
    hip = 0
    while hip < H:
        runs = _runs_bool(F[hip].tolist(), 0)
        if len(runs) >= 2 and runs[0][1] <= cx <= runs[-1][0] + 0.5:
            hip += 1
        else:
            break
    return hip


def _load_views(inp, views_names, side_faces):
    _need_pil()
    import numpy as np
    from PIL import Image
    inp = Path(inp)
    views = {}
    info = {"input": str(inp), "kind": "directory" if inp.is_dir() else "sheet"}
    if inp.is_dir():
        for name in views_names:
            p = inp / f"{name}.png"
            if p.exists():
                im = Image.open(p).convert("RGBA")
                a = np.asarray(im)
                m = a[..., 3] > 127
                ys, xs = np.nonzero(m)
                if len(ys) == 0:
                    raise ValueError(f"{p} has no foreground pixels")
                im = im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
                views[name] = im
        if "front" not in views:
            raise ValueError(f"no front.png in {inp}; normalize needs at least the front cut view")
        info["views"] = sorted(views)
        return views, info
    # a sheet: cut it the way voxel_forge.cut does (front, side, back left to right)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import voxel_forge as vf
    sheet = Image.open(inp).convert("RGB")
    fg, _bg = vf.foreground(sheet)
    panels = vf.find_panels(fg)
    if len(panels) != len(views_names):
        raise ValueError(f"found {len(panels)} panels on sheet {inp} but --views names {len(views_names)} {views_names}")
    arr = np.asarray(sheet)
    for name, (x0, y0, x1, y1) in zip(views_names, panels):
        if name == "skip":
            continue
        rgba = np.dstack([arr[y0:y1, x0:x1], (fg[y0:y1, x0:x1] * 255).astype(np.uint8)])
        im = Image.fromarray(rgba, "RGBA")
        if (name == "side" and side_faces == "right") or name == "back":
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        a = np.asarray(im)
        m = a[..., 3] > 127
        ys, xs = np.nonzero(m)
        im = im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
        views[name] = im
    if "front" not in views:
        raise ValueError("sheet produced no front view")
    info["views"] = sorted(views)
    info["panels"] = panels
    return views, info


def normalize_views(inp, out_dir, views_names=("front", "side", "back"), side_faces="left",
                    head_from_override=None, height=96, target=HEAD_TARGET):
    _need_pil()
    import numpy as np
    from PIL import Image
    views, info = _load_views(inp, views_names, side_faces)
    front = views["front"]
    H = front.size[1]
    mask = np.asarray(front)[..., 3] > 127
    det = _detect_neck(mask, head_from_override)
    neck = det["neck_z"]
    old_head = H - neck
    frac = old_head / H if H else 0.0
    hip_img = _hip_row_image(mask)
    warped = not (HEAD_BAND[0] <= frac <= HEAD_BAND[1])
    target_head = int(round(target * H))
    target_body = H - target_head
    body_factor = (target_body / neck) if (warped and neck > 0) else 1.0
    hip_after = int(round(hip_img * body_factor)) if warped else hip_img
    # one shared row map, bottom-up source row for each output row
    if warped:
        src = []
        for zo in range(H):
            if zo >= target_body:
                s = neck + int((zo - target_body) * old_head / max(1, target_head))
            else:
                s = int(zo * neck / max(1, target_body)) if target_body else 0
            src.append(min(H - 1, s))
    else:
        src = list(range(H))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = {}
    for name, im in views.items():
        a = np.asarray(im)
        # common height first (shared baseline), then the shared row map
        if a.shape[0] != H:
            idx = (np.arange(H) * a.shape[0] / H).astype(int)
            a = a[idx]
        bottom = a[::-1]
        warped_a = bottom[src][::-1]
        Image.fromarray(warped_a, "RGBA").save(out / f"{name}.png")
        written[name] = str(out / f"{name}.png")
    warped_neck = (H - target_head) if warped else neck
    vox_neck = int(round((warped_neck / H) * height)) if H else 0
    problems = []
    after_frac = (H - warped_neck) / H if H else 0.0
    if not (HEAD_BAND[0] - 0.01 <= after_frac <= HEAD_BAND[1] + 0.01):
        problems.append(f"head fraction after warp {after_frac:.2f} still outside the band")
    measures = {
        "source": info,
        "image_height": H,
        "neck_z_image": neck,
        "neck_method": det["method"],
        "head_fraction": round(frac, 4),
        "head_fraction_after": round(after_frac, 4),
        "warped": warped,
        "target_head_fraction": target,
        "hip_z_image_before": hip_img,
        "hip_z_image_after": hip_after,
        "hip_z_vox_before": int(round((hip_img / H) * height)) if H else 0,
        "hip_z_vox_after": int(round((hip_after / H) * height)) if H else 0,
        "head_from": vox_neck,
        "head_from_image_row": warped_neck,
        "head_from_image_row_before_warp": neck,
        "head_from_fraction_bottom_up": round(warped_neck / H, 4) if H else None,
        "head_from_vox_height": height,
        "override": head_from_override,
        "views_written": written,
        "detector_band_z": det.get("band"),
    }
    rep = {"pass": not problems, "problems": problems, "measures": measures,
           "head_from": vox_neck, "head_fraction": round(frac, 4), "warped": warped}
    (out / "look.json").write_text(json.dumps(rep, indent=1))
    (out / "normalize.json").write_text(json.dumps(rep, indent=1))
    return rep


# --------------------------------------------------------------------------- CLI

def _cmd_normalize(a) -> int:
    cfg = _load_config(a.config)
    override = a.head_from if a.head_from is not None else cfg.get("head_from")
    if isinstance(override, str):
        override = float(override) if ("." in override and float(override) <= 1.0) else int(float(override))
    try:
        rep = normalize_views(a.input, a.out, tuple(v.strip() for v in a.views.split(",")),
                              a.side_faces, override, a.height, a.target)
    except (ValueError, FileNotFoundError) as e:
        print(json.dumps({"pass": False, "problems": [str(e)], "measures": {}}))
        return 3
    print(json.dumps(rep))
    return 0 if rep["pass"] else 3


def _cmd_apply(a) -> int:
    try:
        cfg = _load_config(a.config)
    except Exception as e:
        print(json.dumps({"pass": False, "problems": [f"bad --config: {e}"], "measures": {}}))
        return 3
    cli = {}
    if a.no_face:
        cli["face"] = False
    if a.no_hands:
        cli["hands"] = False
    if a.side_faces:
        cli["side_faces"] = a.side_faces
    if a.arms_from is not None:
        cli["arms_from"] = a.arms_from
    if a.glow:
        cli["glow"] = [c.strip() for c in a.glow.split(",") if c.strip()]
    cfg.update(cli)
    src = Path(a.model)
    try:
        model = json.loads(src.read_text())
        out_model, look = apply_look(model, cfg)
    except Exception as e:
        print(json.dumps({"pass": False, "problems": [f"apply failed: {e}"], "measures": {}}))
        return 3
    dest = Path(a.out) if a.out else src
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out_model))
    look_out = None
    if not a.no_look_json:
        look_out = Path(a.look_out) if a.look_out else (dest.parent / "look.json")
        look_out.write_text(json.dumps(look, indent=1))
    print(json.dumps({"pass": True, "problems": [], "measures": {
        "out": str(dest), "look_json": (str(look_out) if look_out else None),
        "palette_before": look["palette_before"], "palette_after": len(out_model["palette"]),
        "voxels": len(out_model["voxels"]), "head_from": look["head_from"],
        "derived_colours": look["derived_colours"], "passes": look["passes"]}}))
    return 0


def _cmd_check(a) -> int:
    try:
        cfg = _load_config(a.config)
    except Exception as e:
        print(json.dumps({"pass": False, "problems": [f"bad --config: {e}"], "measures": {}}))
        return 3
    cli = {}
    if a.side_faces:
        cli["side_faces"] = a.side_faces
    cfg.update(cli)
    src = Path(a.model)
    try:
        model = json.loads(src.read_text())
    except Exception as e:
        print(json.dumps({"pass": False, "problems": [f"cannot read model: {e}"], "measures": {}}))
        return 3
    rep = check_model(model, cfg, model_path=src)
    if a.out:
        Path(a.out).write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))
    return 0 if rep["pass"] else 3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pn = sub.add_parser("normalize", help="cut views (or a sheet) -> views-r6/ at R6 head proportions")
    pn.add_argument("input", help="views directory (front.png, ...) or a reference sheet PNG")
    pn.add_argument("--out", required=True, help="output views-r6 directory (also writes look.json there)")
    pn.add_argument("--views", default="front,side,back")
    pn.add_argument("--side-faces", choices=["left", "right"], default="left")
    pn.add_argument("--head-from", help="neck override: bottom-up image row, or fraction like 0.67 (recorded in look.json)")
    pn.add_argument("--config", help='JSON config, e.g. {"look": {"head_from": 647}}')
    pn.add_argument("--height", type=int, default=96, help="voxel height head_from is scaled to (default 96)")
    pn.add_argument("--target", type=float, default=HEAD_TARGET)
    pa = sub.add_parser("apply", help="run the look passes on a model.vox.json")
    pa.add_argument("model")
    pa.add_argument("--out", help="output model.vox.json (default: overwrite the input)")
    pa.add_argument("--look-out", help="look.json path (default: beside the output model)")
    pa.add_argument("--no-look-json", action="store_true")
    pa.add_argument("--config", help="JSON look config (face, hands, arms_from, side_faces, glow, depth_caps...)")
    pa.add_argument("--side-faces", choices=["left", "right"])
    pa.add_argument("--arms-from", type=int)
    pa.add_argument("--glow", help="comma-separated glow colours, e.g. #ffcc33")
    pa.add_argument("--no-face", action="store_true")
    pa.add_argument("--no-hands", action="store_true")
    pc = sub.add_parser("check", help="run the look gates on a model.vox.json (exit 3 on fail)")
    pc.add_argument("model")
    pc.add_argument("--config")
    pc.add_argument("--side-faces", choices=["left", "right"])
    pc.add_argument("--out")
    a = ap.parse_args(argv)
    if a.cmd == "normalize":
        return _cmd_normalize(a)
    if a.cmd == "apply":
        return _cmd_apply(a)
    return _cmd_check(a)


if __name__ == "__main__":
    sys.exit(main())