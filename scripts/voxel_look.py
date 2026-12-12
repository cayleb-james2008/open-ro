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
             Shading flattener first: half-voxel mode filter then posterize
             each view to its top-N colours (default 16, --shading-colors),
             so sheet shading lands as flat regions in the carve.
  apply      model.vox.json -> passes in the plan order, then writes look.json
             with the derived colours and boxes:
               palette dedup (<38, glow + derived face colours protected)
               -> per-part quantize (top K colours per part, K=5 default,
                  everything else snaps to the nearest kept colour)
               -> per-part flatten (<3% snaps to nearest >=3% within 55)
               -> despeckle (tiny front components touching a dominant colour
                  repainted to it, outside the recorded face boxes)
               -> anti-banding median-of-3 along z (front, then side faces;
                  last of the shading steps, face boxes excluded)
               -> face window: a sheet face that already passes the gates is
                  PRESERVED untouched (hair cleared only in front of a
                  detected eye box or brow row, framing otherwise kept);
                  only missing/too-small/hair-covered features
                  are cleared to skin and repainted (frame+iris+highlight
                  eyes, smile mouth, between-hair-and-skin brow)
               -> hands: SOLID ROBLOX BLOCKS. No finger grooves ever (owner,
                  2026-12-12): hand measured ALONG THE ARM AXIS (shoulder
                  centroid of the top 15% z-rows to the farthest arm voxel;
                  last max(4, 12% of arm length) along the axis within the
                  arm's median perpendicular spread +1, never wider than the
                  arm at the wrist) - row-based regions
                  include hip-edge/forearm voxels on diagonal arms and when
                  the sheet hand overlaps the hip. Its bbox is filled solid
                  with the dominant colour, boundary and rig untouched.
               -> per-part depth caps (trim y only, front shape untouched)
               -> far-leg side-face tint x0.88
  check      model.vox.json -> {"pass", "problems", "measures"} like
             voxel_check.py; exit 0 pass, 3 fail. Seconds, pre-build.

Threshold reconciliations (docs/voxel-workflow-upgrade.md sections 1-6, as
amended by the measurement audit in snipe-for-anime-pixel/docs/voxel-audit.md
and the owner corrections of 2026-12-12; where the audit defines a measure
differently from the plan, the audit definition wins):

  depth       audit bbox depth/width per part (Y-span/X-span by part label),
              R6-based caps: Torso <= 0.75 (0.84-1.00 read girthy to the owner,
              0.55 read slab-thin in the side view - 0.75 is the balance),
              Legs/Arms <= 1.00, Head <= 0.75 (hair volume made the head read
              slab-deep over the body in the side view - loop 3). The plan per-row
              cap is kept as a second gate with the same caps; apply trims
              per row, which satisfies both. Accessories exempt; Torso below
              arms_from (robe hem) exempt. No torso-slab/taper gate: a uniform
              R6 torso is correct, so taper is reported as a measure only.
  hair        gates measure the actual failure - hair over the face - not
              hair volume: the gate is zero hair voxels in front of the
              detected eye boxes themselves (eye-component cells excluded,
              hair-coloured = within 35 RGB of the dominant hair colour).
              The face-window hair share, audit head-front hair share
              (top-15% colours expanded) and eye-band share are reported as
              measures only: big hair around a clear face (new Nami sheet,
              Ichigo, Chopper's hat) legitimately covers 50-60% of the head
              front, and clearing the whole window strips the sheet fringe
              framing (bare forehead, straight clearing edge across the
              face - blind-judge verdict on the proof model, 2026-12-12).
  face rows   audit: each eye >= 5% of model height wide and >= 4 voxels tall,
              with a distinct brow row and a distinct mouth row (plus plan
              buffers: >= 1 skin row brow-to-eye and brow-to-hairline and
              around the mouth, >= 2 rows eye-to-mouth). The template eye
              width therefore takes the audit minimum over the plan formula.
  palette     plan <38 dedup/gate, but over USED colours only (audit
              definition). Protected: glow colours, derived
              eye/iris/highlight/brow/mouth colours, sheet face-box colours
              and tint colours (recorded in the model look block).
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
EYE_DOMINANT_MIN = 0.3              # dominant share floor: sheet eyes with large sclera can sit near 35%
DEPTH_CAPS = {"Head": 0.75, "Torso": 0.75, "LeftLeg": 1.00, "RightLeg": 1.00,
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
        for key in ("eye", "iris", "highlight", "brow", "mouth"):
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
    # the dominant light front colour is skin even if it appears in the top
    # rows (bald forehead, or despeckle repainting hairline singles to skin):
    # never let it into the hair core, or skin detection flips to a tan tone
    _light_dom = _top(collections.Counter(v[7] for v in hf.values() if _lum(pal[v[7]]) >= 90))
    if _light_dom is not None:
        core.discard(_light_dom)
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
    # iris + highlight for the improved eye template, from the sheet's own
    # eye boxes when those colours exist there; otherwise darkened skin / white
    eye_box_cols = collections.Counter()
    for side in ("Left", "Right"):
        eb = geom["eyes"][side]
        for (x, z), v in hf.items():
            if eb[0] <= x <= eb[1] and eb[2] <= z <= eb[3]:
                eye_box_cols[v[7]] += 1
    eye_lum = _lum(eye_rgb)
    iris_mid = (eye_lum + skin_lum) / 2
    iris_cands = [(n, i) for i, n in eye_box_cols.items()
                  if list(pal[i]) != eye_rgb and i not in audit["skin_idx"]
                  and eye_lum + 15 < _lum(pal[i]) < skin_lum - 25 and n >= 3]
    if iris_cands:
        iris_cands.sort(key=lambda ni: (-ni[0], abs(_lum(pal[ni[1]]) - iris_mid), ni[1]))
        iris_rgb = list(pal[iris_cands[0][1]])
        iris_src = "eye_box_cluster"
    else:
        iris_rgb = _scale(skin_rgb, 0.55)
        iris_src = "skin_x0.55"
    hl_cands = [(_lum(pal[i]), i) for i in eye_box_cols
                if i not in audit["skin_idx"] and list(pal[i]) not in (eye_rgb, iris_rgb)]
    if hl_cands and max(hl_cands)[0] >= _lum(iris_rgb) + 30:
        hl_cands.sort(key=lambda li: (-li[0], li[1]))
        highlight_rgb = list(pal[hl_cands[0][1]])
        highlight_src = "eye_box_lightest"
    else:
        highlight_rgb = [250, 250, 250]
        highlight_src = "white_fallback"
    # brow: prefer a head-front colour darker than skin and lighter than hair,
    # closest to a hair->skin mix; else the sheet brow cluster, else hair x0.8
    hair_lum = _lum(hair_rgb)
    brow_target = [round(hair_rgb[k] * 0.65 + skin_rgb[k] * 0.35) for k in range(3)]
    brow_cols_pre = collections.Counter()
    for side in ("Left", "Right"):
        b = geom["brows"][side]
        for (x, z), v in hf.items():
            if b[0] <= x <= b[1] and neck + int(0.5 * hh) <= z <= win[3] and v[7] not in audit["skin_idx"]:
                brow_cols_pre[v[7]] += 1
    # dark brow preference: a sheet brow tone (darker than skin, not hair-coloured)
    # reads as a brow against both skin and fringe; light between-tone brows blend in
    dark_cands = [(n, i) for i, n in brow_cols_pre.items()
                  if n >= 2 and list(pal[i]) not in (eye_rgb, iris_rgb) and _dist(pal[i], hair_rgb) > 35 and _lum(pal[i]) <= skin_lum - 40]
    if dark_cands:
        dark_cands.sort(key=lambda ni: (-ni[0], _lum(pal[ni[1]]), ni[1]))
        brow_rgb = list(pal[dark_cands[0][1]])
        brow_src = "brow_band_dark"
    between = [i for i in brow_cols_pre if hair_lum + 10 < _lum(pal[i]) < skin_lum - 20]
    if dark_cands:
        pass
    elif between:
        bi = min(between, key=lambda i: (_dist(pal[i], brow_target), i))
        brow_rgb = list(pal[bi])
        brow_src = "between_hair_and_skin"
    else:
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
            "iris": {"rgb": iris_rgb, "source": iris_src},
            "highlight": {"rgb": highlight_rgb, "source": highlight_src},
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


def _pass_flatten(model, protected_rgbs, exclude_cells=None):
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
        if exclude_cells and (v[0], v[2]) in exclude_cells:
            continue  # recorded face boxes: the sheet face is preserved as-is
        mp = maps.get(v[3]) or {}
        for s in range(4, 10):
            if v[s] in mp:
                v[s] = mp[v[s]]
                changed += 1
    return {"remapped_faces": changed, "parts": {p: len(m) for p, m in maps.items()}}


def _pass_quantize(model, protected_rgbs, cfg, exclude_cells=None):
    """Per-part quantize (before flatten): keep the top K colours of each part
    by face count (K=5 default, config quantize_k) plus protected colours,
    snap every other colour in the part to the nearest kept colour. Sheet
    shading lands many tone islands per part; this collapses each part to a
    few flat colours. Face-box voxels are left alone (face preservation)."""
    if cfg.get("quantize") is False:
        return {"skipped": "config quantize=false"}
    try:
        K = int(cfg.get("quantize_k", cfg.get("quantize_top_k", 5)))
    except (TypeError, ValueError):
        K = 5
    if K <= 0:
        return {"skipped": "quantize_k<=0", "k": K}
    pal = model["palette"]
    protected = {tuple(rgb) for rgb in protected_rgbs}
    per = {}
    for v in model["voxels"]:
        c = per.setdefault(v[3], collections.Counter())
        for ci in v[4:10]:
            c[ci] += 1
    # never snap away a part's dominant front colour (e.g. Head skin can rank
    # below K by all-face count yet be most of the front plane)
    _front_dom = {}
    for _part, _grid in _part_fronts(model).items():
        if _grid:
            _front_dom[_part] = _top(collections.Counter(v[7] for v in _grid.values()))
    maps = {}
    kept_by_part = {}
    for part, counter in per.items():
        ranked = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))
        kept = {i for i, _n in ranked[:K]} | {i for i in counter if tuple(pal[i]) in protected}
        if _front_dom.get(part) in counter:
            kept.add(_front_dom[part])
        kept_by_part[part] = sorted(kept)
        maps[part] = {i: min(kept, key=lambda j: (_dist(pal[i], pal[j]), j))
                      for i in counter if i not in kept} if kept else {}
    # arm bottom-row voxels are exempt: quantize would snap skirt/hip voxels
    # mislabelled as arm (hand over hip, no silhouette gap) to arm colours,
    # corrupting the hand axis end selection downstream
    hand_zone = set()
    for _part in ("LeftArm", "RightArm"):
        _vs = [v for v in model["voxels"] if v[3] == _part]
        if _vs:
            _zlo = min(v[2] for v in _vs)
            _low = _zlo + max(4, math.ceil(0.20 * (max(v[2] for v in _vs) - _zlo + 1))) - 1
            for v in _vs:
                if v[2] <= _low:
                    hand_zone.add((v[0], v[2]))
    changed = 0
    for v in model["voxels"]:
        if exclude_cells and v[3] == "Head" and (v[0], v[2]) in exclude_cells:
            continue
        if v[3] in ("LeftArm", "RightArm") and (v[0], v[2]) in hand_zone:
            continue
        mp = maps.get(v[3]) or {}
        for s in range(4, 10):
            if v[s] in mp:
                v[s] = mp[v[s]]
                changed += 1
    return {"k": K, "remapped_faces": changed,
            "parts": {p: len(m) for p, m in maps.items()}, "kept": kept_by_part}


def _despeckle_once(model, exclude_cells=None):
    """Despeckle (after flatten, before anti-banding): any same-colour front
    component smaller than the speckle gate floor that touches the part's
    dominant front colour is repainted to that dominant colour, except
    components inside the recorded face boxes (preserved sheet face)."""
    exclude = set(exclude_cells or ())
    fronts = _part_fronts(model)
    changes = []
    by_part = {}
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
                if exclude and sum(1 for c in comp if c in exclude) >= 0.5 * len(comp):
                    continue
                _compset = set(comp)
                touches = any((nx, nz) in grid and (nx, nz) not in _compset and grid[(nx, nz)][7] == dom
                              for (x, z) in comp for (nx, nz) in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)))
                if touches:
                    bad += 1
                    for c in comp:
                        changes.append((grid[c], dom))
        if bad:
            by_part[part] = bad
    for v, dom in changes:
        v[7] = dom
    return {"repainted_cells": len(changes), "components": sum(by_part.values()), "by_part": by_part}


def _pass_despeckle(model, exclude_cells=None):
    """Despeckle iterated to a fixpoint (max 3 rounds): repainting one small
    component can split a neighbour into a new small component."""
    total_cells = total_comps = 0
    by_part = {}
    last = {"repainted_cells": 0, "components": 0, "by_part": {}}
    for _round in range(6):
        last = _despeckle_once(model, exclude_cells)
        total_cells += last["repainted_cells"]
        total_comps += last["components"]
        for _p, _n in last["by_part"].items():
            by_part[_p] = by_part.get(_p, 0) + _n
        if not last["repainted_cells"]:
            break
    return {"repainted_cells": total_cells, "components": total_comps, "by_part": by_part, "rounds": _round + 1}


def _pass_antibanding(model, exclude_cells=None):
    fixed_front = fixed_side = 0
    fronts = _part_fronts(model)
    snap = {}
    for part, grid in fronts.items():
        for (x, z), v in grid.items():
            snap[(part, x, z)] = v[7]
    changes = []
    for part, grid in fronts.items():
        for (x, z), v in grid.items():
            if exclude_cells and (x, z) in exclude_cells:
                continue  # recorded face boxes: intentional rows/highlights, not banding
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
    frame_idx = _ensure_colour(pal, derived["eye"]["rgb"])
    iris_idx = _ensure_colour(pal, derived["iris"]["rgb"]) if derived.get("iris") else frame_idx
    hl_idx = _ensure_colour(pal, derived["highlight"]["rgb"]) if derived.get("highlight") else frame_idx
    brow_idx = _ensure_colour(pal, derived["brow"]["rgb"])
    mouth_idx = _ensure_colour(pal, derived["mouth"]["rgb"])
    hair_rgb = derived["hair"]["rgb"]
    win = geom["window"]
    # Detect the sheet's own face as it stands now. A feature that exists, is
    # clear of hair and meets the gate minimums is PRESERVED untouched; only
    # missing / too-small / hair-covered features are cleared and repainted.
    head = _head_info(model)
    if audit.get("skin_main_idx") is not None and head["present"]:
        measures, _face_problems, details = _analyse_face(model, hf, head, audit, geom, derived, cfg)
    else:
        measures, details = {}, {"eyes": {}, "brows": {}, "mouth": None}

    def _eye_ok(side):
        e = measures.get("eye_" + side)
        return bool(e and e["w"] >= geom["eye_w_audit_min"] and e["h"] >= EYE_MIN_H
                    and e["solid_share"] >= EYE_DOMINANT_MIN
                    and (e["source"] in ("audit_pair", "audit") or e["area"] <= (geom["face_w"] / 4) * 6))

    # hair-coloured cells (within 35 of the hair colour) in the eye boxes that
    # sit OUTSIDE the window would survive window clearing and block preservation;
    # those inside the window are cleared around preserved eyes
    hair_blockers = 0
    if measures.get("eye_mode") == "pair":
        _comp_cells = set()
        for side in ("Left", "Right"):
            _c = (details.get("eyes") or {}).get(side)
            if _c:
                _comp_cells |= set(_c["cells"])
        for side in ("Left", "Right"):
            _c = (details.get("eyes") or {}).get(side)
            if not _c:
                continue
            _b = _c["bbox"]
            for _z in range(_b[2] + 1, _b[3]):
                for _x in range(_b[0] + 1, _b[1]):
                    _v = hf.get((_x, _z))
                    if _v is None or (_x, _z) in _comp_cells:
                        continue
                    if _dist(pal[_v[7]], derived["hair"]["rgb"]) <= 35 and not (win[0] <= _x <= win[1] and win[2] <= _z <= win[3]):
                        hair_blockers += 1
    eyes_pres = bool(measures.get("eye_mode") == "pair" and _eye_ok("Left") and _eye_ok("Right")
                     and measures.get("eye_centre_symmetry_err", 99) <= 1
                     and measures.get("eye_centre_z_err", 99) <= 1
                     and hair_blockers == 0)
    # uneven eyes (off by more than a voxel, or one missing): mirror the
    # better eye (meets the minimums, largest) onto the other side rather
    # than repainting both eyes from the template
    mirrored_cells = set()
    if not eyes_pres:
        _eye_comps = {s: (details.get("eyes") or {}).get(s) for s in ("Left", "Right")}
        def _meets(c):
            return bool(c and c["w"] >= geom["eye_w_audit_min"] and c["h"] >= EYE_MIN_H
                        and c["solid_share"] >= EYE_DOMINANT_MIN
                        and c["area"] <= (geom["face_w"] / 4) * 6)
        _cands = [(s, c) for s, c in _eye_comps.items() if _meets(c)]
        if _cands:
            _bside, _better = max(_cands, key=lambda sc: (sc[1]["area"], sc[1]["solid_share"]))
            _other = "Right" if _bside == "Left" else "Left"
            _oc = _eye_comps.get(_other)
            if _oc:
                for (_x, _z) in _oc["cells"]:
                    _v = hf.get((_x, _z))
                    if _v is not None:
                        _v[7] = skin_idx
            for (_x, _z) in _better["cells"]:
                _mx = int(round(2 * geom["centre_x"] - _x))
                _v = hf.get((_mx, _z))
                if _v is not None:
                    _v[7] = hf[(_x, _z)][7]
                    mirrored_cells.add((_mx, _z))
            if mirrored_cells:
                eyes_pres = True
    bp = measures.get("brow_present") or {}
    be = measures.get("brow_eye_buffer_rows") or {}
    bh = measures.get("brow_hairline_buffer_rows") or {}
    brows_pres = bool(bp.get("Left") and bp.get("Right")
                      and be.get("Left", 0) >= 1 and be.get("Right", 0) >= 1
                      and bh.get("Left", 0) >= 1 and bh.get("Right", 0) >= 1)
    mm = measures.get("mouth") or {}
    mbuf = measures.get("mouth_buffer_rows") or {}
    mouth_pres = bool(measures.get("mouth_present") and mm.get("w", 0) >= 3
                      and mbuf.get("above", 0) >= 1 and mbuf.get("below", 0) >= 1
                      and measures.get("eye_to_mouth_rows", 0) >= 2)
    # brow boxes for clearing/repaint: anchored to the detected eye when
    # there is one, capped at template eyeW+1 wide, skin between them
    brow_bbs = {}
    brow_ebs = {}
    for side in ("Left", "Right"):
        _ec = (details.get("eyes") or {}).get(side)
        _eb = _ec["bbox"] if _ec else geom["eyes"][side]
        brow_ebs[side] = _eb
        _bw = min((_eb[1] - _eb[0] + 1) + 1, geom["eye_w"] + 1)
        _bx0 = int(round((_eb[0] + _eb[1]) / 2 - _bw / 2))
        _bh = geom["brows"][side][3] - geom["brows"][side][2] + 1
        brow_bbs[side] = [_bx0, _bx0 + _bw - 1, _eb[3] + 2, _eb[3] + 1 + _bh]
    if brow_bbs["Left"][1] >= brow_bbs["Right"][0]:
        _mid = int(round(geom["centre_x"]))
        brow_bbs["Left"][1] = min(brow_bbs["Left"][1], _mid - 1)
        brow_bbs["Right"][0] = max(brow_bbs["Right"][0], _mid + 1)
    protected_cells = set()
    if eyes_pres:
        for side in ("Left", "Right"):
            comp = (details.get("eyes") or {}).get(side)
            if comp:
                protected_cells |= set(comp["cells"])
        protected_cells |= mirrored_cells
    if brows_pres:
        for side in ("Left", "Right"):
            comp = (details.get("brows") or {}).get(side)
            if comp:
                protected_cells |= set(comp["cells"])
    if mouth_pres and details.get("mouth"):
        protected_cells |= set(details["mouth"]["cells"])
    # clear hair only where it sits in front of a detected eye box or a
    # brow row; the rest of the sheet fringe framing the face stays as drawn
    _clear_boxes = []
    for side in ("Left", "Right"):
        _c = (details.get("eyes") or {}).get(side)
        _clear_boxes.append(_c["bbox"] if _c else geom["eyes"][side])
    _clear_boxes += list(brow_bbs.values())
    # at least two skin rows between the fringe's lowest edge and the brow
    # rows inside the window, so fringe edge and brows do not read as one line
    _brow_top_max = max(bb[3] for bb in brow_bbs.values())
    _clear_boxes.append([win[0], win[1], _brow_top_max + 1, _brow_top_max + 2])

    def _in_clear(x, z):
        return any(b[0] <= x <= b[1] and b[2] <= z <= b[3] for b in _clear_boxes)

    hair_done = 0
    for (x, z), v in hf.items():
        if (x, z) in protected_cells:
            continue
        if _in_clear(x, z) and _dist(pal[v[7]], hair_rgb) <= 35:
            v[7] = skin_idx
            hair_done += 1
    painted = {}
    glow_done = 0
    glow_set = {tuple(rgb) for rgb in _glow_rgbs(model, cfg)}
    if eyes_pres:
        painted["eyes"] = "mirrored_better_eye" if mirrored_cells else "preserved_sheet"
    else:
        painted["eyes"] = "template_repaint"
        for side in ("Left", "Right"):
            eb = geom["eyes"][side]
            _paint_front(hf, [eb[0] - 1, eb[1] + 1, eb[2] - 1, eb[3] + 1], skin_idx)  # clear the band
            n = 0
            for z in range(eb[2], eb[3] + 1):
                for x in range(eb[0], eb[1] + 1):
                    v = hf.get((x, z))
                    if v is None:
                        continue
                    interior = eb[0] < x < eb[1] and eb[2] < z < eb[3]
                    v[7] = iris_idx if interior else frame_idx
                    n += 1
                    if tuple(derived["eye"]["rgb"]) in glow_set:
                        if len(v) == 10:
                            v.append(1)
                        else:
                            v[10] = 1
                        glow_done += 1
            if eb[1] - eb[0] + 1 >= 3 and eb[3] - eb[2] + 1 >= 3:
                hv = hf.get((eb[0] + 1, eb[3] - 1))  # one-voxel highlight, same relative spot on both eyes
                if hv is not None:
                    hv[7] = hl_idx
            painted["eye_" + side] = n
    if brows_pres:
        painted["brows"] = "preserved_sheet"
    else:
        painted["brows"] = "template_repaint"
        for side in ("Left", "Right"):
            eb = brow_ebs[side]
            bb = brow_bbs[side]
            painted[f"skin_buffer_eye_{side}"] = _paint_front(hf, [bb[0], bb[1], eb[3] + 1, eb[3] + 1], skin_idx)
            painted[f"skin_buffer_hairline_{side}"] = _paint_front(hf, [bb[0], bb[1], bb[3] + 1, bb[3] + 1], skin_idx)
            painted[f"skin_under_brow_{side}"] = _paint_front(hf, bb, skin_idx)
            painted[f"brow_{side}"] = _paint_front(hf, bb, brow_idx)
    if mouth_pres:
        painted["mouth"] = "preserved_sheet"
    else:
        painted["mouth"] = "template_repaint"
        mb = geom["mouth"]
        mz = mb[2]
        _ecomps = [c for c in [(details.get("eyes") or {}).get(s) for s in ("Left", "Right")] if c]
        if _ecomps:
            # anchor the smile below the detected eyes (sheet mouth comp can be
            # a chin-shading row; the eye-anchored row lands on the sheet mouth),
            # but never below the template mouth row
            mz = min(mb[2], min(c["bbox"][2] for c in _ecomps) - max(4, round(0.13 * head["height"])))
        elif details.get("mouth"):
            mz = details["mouth"]["bbox"][2]  # repaint at the sheet mouth's own row
        painted["skin_around_mouth"] = _paint_front(hf, [mb[0], mb[1], mz - 1, mz + 2], skin_idx)
        main = _paint_front(hf, [mb[0], mb[1], mz, mz], mouth_idx)
        corners = 0
        for cx in (mb[0], mb[1]):  # corners one voxel up: a small smile, not a flat bar
            v = hf.get((cx, mz + 1))
            if v is not None:
                v[7] = mouth_idx
                corners += 1
        painted["mouth_cells"] = main + corners
    return {"hair_recoloured": hair_done, "painted": painted, "glow_eye_voxels": glow_done,
            "preserved": {"eyes": eyes_pres, "brows": brows_pres, "mouth": mouth_pres},
            "indices": {"skin": skin_idx, "eye": frame_idx, "iris": iris_idx,
                        "highlight": hl_idx, "brow": brow_idx, "mouth": mouth_idx}}

def _hip_row(model, cfg):
    if cfg.get("arms_from") is not None:
        return int(cfg["arms_from"])  # depth-exemption fallback row
    parts = model.get("parts") or {}
    if parts.get("hip") is not None:
        return int(parts["hip"])
    torso = [v[2] for v in model["voxels"] if v[3] == "Torso"]
    return min(torso) if torso else model["size"][2] // 3


def _hand_region_voxels(model, part):
    """Hand along the arm axis: shoulder = centroid of the arm voxels in the
    top 15% of the z-range; end = arm voxel farthest from the shoulder;
    hand voxels = projection within max(4, 12% of arm length) of the end
    along the axis and perpendicular distance <= median perpendicular
    spread + 1. Region returned = every arm voxel inside the cluster bbox.
    (Row-based definitions fail when the sheet hand overlaps the hip with
    no silhouette gap: those rows include hip-edge voxels - a 15-wide slab
    on the new Nami sheet; and on diagonal arms they include forearm.)"""
    vs = [v for v in model["voxels"] if v[3] == part]
    if not vs:
        return [], None
    if len(vs) == 1:
        v = vs[0]
        return vs, [v[0], v[0], v[1], v[1], v[2], v[2]]
    zlo = min(v[2] for v in vs)
    zhi = max(v[2] for v in vs)
    span = zhi - zlo + 1
    top_rows = max(1, math.ceil(0.15 * span))
    shoulder_vs = [v for v in vs if v[2] >= zhi - top_rows + 1] or vs
    S = tuple(sum(v[i] for v in shoulder_vs) / len(shoulder_vs) for i in (0, 1, 2))

    def dist2(v):
        return sum((v[i] - S[i]) ** 2 for i in (0, 1, 2))

    # hand end: farthest hand-coloured voxel (dominant base colour of the
    # bottom rows) from the shoulder. On the raw Nami carve the farthest arm
    # voxel overall is the inner hip-edge wedge tip (skirt pixels labelled
    # arm), which would put the block at the hip, not the fist.
    _bottom_n = max(4, math.ceil(0.20 * span))
    _bottom_vs = [v for v in vs if v[2] <= zlo + _bottom_n - 1]
    _dom_base = _top(collections.Counter(v[8] for v in _bottom_vs))
    # end candidates: the largest dominant-colour component (forearm+fist blob);
    # isolated boundary voxels where the hand touches the hip/skirt would
    # otherwise win "farthest" and put the block on the hip edge
    _dom_coords = {(v[0], v[1], v[2]): v for v in vs if v[8] == _dom_base}
    _comps = []
    _seen = set()
    for _c0 in _dom_coords:
        if _c0 in _seen:
            continue
        _stack, _comp = [_c0], []
        _seen.add(_c0)
        while _stack:
            _p = _stack.pop()
            _comp.append(_dom_coords[_p])
            for _dx, _dy, _dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                _n = (_p[0] + _dx, _p[1] + _dy, _p[2] + _dz)
                if _n in _dom_coords and _n not in _seen:
                    _seen.add(_n)
                    _stack.append(_n)
        _comps.append(_comp)
    _end_cands = max(_comps, key=len) if _comps else vs
    end = max(_end_cands, key=lambda v: (dist2(v), -v[0], -v[1], -v[2]))
    L = math.sqrt(dist2(end))
    if L == 0:
        bbox = [min(v[0] for v in vs), max(v[0] for v in vs),
                min(v[1] for v in vs), max(v[1] for v in vs),
                min(v[2] for v in vs), max(v[2] for v in vs)]
        return vs, bbox
    u = tuple((end[i] - S[i]) / L for i in (0, 1, 2))
    ts, perps = [], []
    for v in vs:
        d = tuple(v[i] - S[i] for i in (0, 1, 2))
        t = sum(d[i] * u[i] for i in range(3))
        perp = math.sqrt(max(0.0, sum((d[i] - t * u[i]) ** 2 for i in range(3))))
        ts.append(t)
        perps.append(perp)
    median_perp = sorted(perps)[len(perps) // 2]
    hand_len = max(4.0, 0.12 * L)
    thr = median_perp + 1.0
    cluster = [v for v, t, p in zip(vs, ts, perps) if t >= L - hand_len - 1e-9 and p <= thr + 1e-9] or [end]
    bbox = [min(v[0] for v in cluster), max(v[0] for v in cluster),
            min(v[1] for v in cluster), max(v[1] for v in cluster),
            min(v[2] for v in cluster), max(v[2] for v in cluster)]
    # never wider than the arm at the wrist (cross-section where the hand
    # segment starts along the axis): shrink the bbox x-range if wider
    _wrist = [v for v, t in zip(vs, ts) if abs(t - (L - hand_len)) <= 2.0]
    if _wrist:
        _ww = max(v[0] for v in _wrist) - min(v[0] for v in _wrist) + 1
        if bbox[1] - bbox[0] + 1 > _ww:
            _nx0 = int(round((bbox[0] + bbox[1]) / 2 - _ww / 2))
            _nx0 = max(bbox[0], min(_nx0, bbox[1] - _ww + 1))
            bbox[0], bbox[1] = _nx0, _nx0 + _ww - 1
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
    # bbox enforcement: preserved columns can re-expand the union span past
    # the global window by a voxel - trim those back out (whole rows kept)
    _bbox_keys = set()
    for _part, (_limit, _gstart) in part_window.items():
        if _part in exempt_all:
            continue
        _rows_part = {z: vs for (p, z), vs in groups.items()
                      if p == _part and not (_part == "Torso" and arms_from is not None and z < int(arms_from))}
        _ys = [v[1] for vs in _rows_part.values() for v in vs if id(v) not in remove]
        if not _ys or max(_ys) - min(_ys) + 1 <= _limit:
            continue
        for _z, _vs in _rows_part.items():
            _live = [v for v in _vs if id(v) not in remove]
            _cand = [v for v in _live if v[1] < _gstart or v[1] >= _gstart + _limit]
            if _cand and len(_cand) < len(_live):
                for v in _cand:
                    remove.add(id(v))
                _bbox_keys.add((_part, _z))
    recoloured = 0
    trimmed_keys = {(r["part"], r["z"]) for r in trimmed_rows} | _bbox_keys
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
    pal = model["palette"]
    added = []
    tinted = 0

    def _tint_faces(factor):
        nonlocal tinted
        n = 0
        for v in model["voxels"]:
            if v[3] != far:
                continue
            x, y, z = v[0], v[1], v[2]
            for slot, dx in ((4, 1), (5, -1)):
                nb = occ.get((x + dx, y, z))
                if nb is None or nb[3] != v[3]:
                    target = _scale(pal[v[slot]], factor)
                    is_new = target not in pal
                    idx = _ensure_colour(pal, target)
                    if is_new and target not in added:
                        added.append(target)
                    v[slot] = idx
                    n += 1
        tinted += n
        return n

    def _side_mean(part):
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

    _tint_faces(LEG_TINT)
    lum_far, lum_near = _side_mean(far), _side_mean(near)
    extra = None
    if lum_far and lum_near and lum_far > 0.90 * lum_near:
        # far leg was brighter to start with: x0.88 alone cannot reach the >=8%
        # separation gate, so darken further toward a 10% margin (clamped)
        extra = max(0.5, min(1.0, (0.90 * lum_near) / lum_far))
        if extra < 0.999:
            _tint_faces(extra)
            lum_far = _side_mean(far)
    return {"far_leg": far, "near_leg": near, "factor": LEG_TINT, "extra_factor": extra,
            "faces_tinted": tinted, "colours_added": added,
            "final_lum": {"far": (round(lum_far, 2) if lum_far else None),
                          "near": (round(lum_near, 2) if lum_near else None)}}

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
    # recorded face boxes: sheet face colours there are protected through every
    # shading pass, and the passes skip those cells (face preservation)
    face_cells = set()
    if geom and derived:
        for box in list(geom["eyes"].values()) + list(geom["brows"].values()) + [geom["mouth"]]:
            for z in range(box[2] - 1, box[3] + 2):
                for x in range(box[0] - 1, box[1] + 2):
                    face_cells.add((x, z))
        # detected sheet face (eyes/brows/mouth where the sheet actually drew
        # them, plus the strip above each detected eye): shading passes must
        # not quantize/flatten/despeckle the sheet face away before _pass_face
        # gets to preserve it - template boxes alone miss offset sheet faces
        try:
            _raw_meas, _raw_probs, _raw_det = _analyse_face(model, hf, head, audit, geom, derived, cfg)
        except Exception:
            _raw_det = {}
        _det_comps = []
        for _side in ("Left", "Right"):
            _c = (_raw_det.get("eyes") or {}).get(_side)
            if _c:
                _det_comps.append(_c)
                _b = _c["bbox"]
                for _z in range(_b[3] + 1, _b[3] + 2 + max(3, round(0.15 * head["height"]))):
                    for _x in range(_b[0] - 3, _b[1] + 4):
                        face_cells.add((_x, _z))
            _c = (_raw_det.get("brows") or {}).get(_side)
            if _c:
                _det_comps.append(_c)
        if _raw_det.get("mouth"):
            _det_comps.append(_raw_det["mouth"])
        for _c in _det_comps:
            for _cell in _c["cells"]:
                face_cells.add(tuple(_cell))
            _b = _c["bbox"]
            for _z in range(_b[2] - 3, _b[3] + 4):
                for _x in range(_b[0] - 3, _b[1] + 4):
                    face_cells.add((_x, _z))
        for (x, z), v in hf.items():
            if (x, z) in face_cells and v[7] not in audit["skin_idx"]:
                rgb = list(model["palette"][v[7]])
                if rgb not in protected:
                    protected.append(rgb)
    passes = {}
    passes["dedup"] = _pass_dedup(model, protected)
    # audit colours for the face pass are captured right after dedup: later
    # shading passes (despeckle repainting hairline singles to skin) must not
    # be allowed to redefine what skin/hair are midway through apply
    _fronts_dedup = _part_fronts(model)
    audit2 = _audit_colours(model, _fronts_dedup.get("Head", {}))
    if derived and audit2["skin_main_idx"] is not None:
        derived["skin"]["rgb"] = list(model["palette"][audit2["skin_main_idx"]])
        derived["skin"]["idx"] = audit2["skin_main_idx"]
        derived["hair"]["rgb"] = list(model["palette"][audit2["hair_dom_idx"]]) if audit2["hair_dom_idx"] is not None else derived["hair"]["rgb"]
    passes["quantize"] = _pass_quantize(model, protected, cfg, face_cells)
    passes["flatten"] = _pass_flatten(model, protected, face_cells)
    passes["despeckle"] = _pass_despeckle(model, face_cells)
    passes["anti_banding"] = _pass_antibanding(model, face_cells)
    # face colours may have been remapped by dedup (protected survivors keep their RGB);
    # re-resolve indices by RGB at paint time via _ensure_colour.
    if derived:
        fronts = _part_fronts(model)
        hf = fronts.get("Head", {})
        passes["face"] = _pass_face(model, hf, audit2, geom, derived, cfg)
    else:
        passes["face"] = {"skipped": face_skip}
    passes["hands"] = _pass_hands(model, cfg)
    passes["depth"] = _pass_depth(model, cfg)
    # final despeckle after depth: catches single pixels anti-banding, face
    # clearing and depth front-recolour leave at jagged boundaries (the
    # checker speckle gate uses the same rule on the final model)
    passes["despeckle_final"] = _pass_despeckle(model, face_cells)
    passes["tint"] = _pass_tint(model, cfg)
    protected_final = list(protected)
    for rgb in _protected_rgbs(model, cfg, derived):
        if list(rgb) not in protected_final:
            protected_final.append(list(rgb))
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

    # audit-style pair search over the whole window: sheet eyes need not sit
    # in the template boxes (new Nami sheet eyes sit ~5 rows below them)
    # dark cores only for pair candidates: feat-union comps merge the eye with
    # cheek shading below it (h12 on the flattened Nami carve) and get filtered out
    _feat_cells = {(x, z) for (x, z), v in hf.items()
                   if win[0] <= x <= win[1]
                   and head["neck"] + 0.10 * head["height"] <= z <= head["neck"] + 0.85 * head["height"]
                   and v[7] not in skin_idx and v[7] not in audit["hair_idx"]}
    _pair_cands = []
    for comp in _components(_feat_cells):
        # trim merged comps (eye + cheek/side-lock column below it) to the
        # dense eye band: contiguous rows around the peak row with enough cells
        _rc = collections.Counter(z for (_x, z) in comp)
        _peak_n = max(_rc.values())
        _peak_rows = sorted(z for z, n in _rc.items() if n == _peak_n)
        _peak_z = _peak_rows[len(_peak_rows) // 2]
        _thr = max(2, 0.3 * _peak_n)
        _lo = _peak_z
        while _lo - 1 in _rc and _rc[_lo - 1] >= _thr:
            _lo -= 1
        _hi = _peak_z
        while _hi + 1 in _rc and _rc[_hi + 1] >= _thr:
            _hi += 1
        _trimmed = [c for c in comp if _lo <= c[1] <= _hi] or comp
        ci = _comp_info(_trimmed, hf)
        if ci["area"] >= 3 and ci["w"] <= 0.32 * head["head_widest"] and ci["h"] <= 0.60 * head["height"] and ci["area"] <= 0.10 * len(hf):
            _pair_cands.append(ci)
    audit_pair = None
    for a in _pair_cands:
        for b in _pair_cands:
            if a is b:
                continue
            L, R = (a, b) if a["cx"] < b["cx"] else (b, a)
            if R["cx"] - L["cx"] < 2:
                continue
            merr = abs((L["cx"] + R["cx"]) / 2 - centre)
            zerr = abs(L["cz"] - R["cz"])
            ar = a["area"] / max(1, b["area"])
            if merr > max(2, 0.08 * head["head_widest"]) or zerr > max(1.5, 0.06 * head["height"]) or ar < 0.35 or ar > 2.9:
                continue
            prior = 0.0
            for c_ in (a, b):
                frac = (c_["cz"] - head["neck"]) / max(1, head["height"])
                prior += math.exp(-((frac - 0.5) / 0.35) ** 2)
            score = (a["area"] + b["area"]) * (prior / 2) - 3 * merr - 3 * zerr
            if audit_pair is None or score > audit_pair[0]:
                audit_pair = (score, L, R)
    if audit_pair:
        # expand dark cores to adjacent light feat cells (sclera/iris), as the
        # audit script does: eye width is the full eye, not just its dark core
        def _expand_light(ci):
            # grow into adjacent feat cells (sclera/outline/iris of any tone)
            # but only within the dark bbox grown by 2, so cheek shading and
            # brow cells further away cannot merge into the eye component
            cells = set(ci["cells"])
            b0 = ci["bbox"]
            lo = (b0[0] - 2, b0[2])  # no downward growth: cheek shading below the eye must not merge in
            hi = (b0[1] + 2, b0[3] + 2)
            frontier = set(cells)
            while True:
                nxt = set()
                for (x, z) in frontier:
                    for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                        if n in hf and n not in cells and lo[0] <= n[0] <= hi[0] and lo[1] <= n[1] <= hi[1] and hf[n][7] not in skin_idx and hf[n][7] not in audit["hair_idx"]:
                            nxt.add(n)
                if not nxt:
                    break
                cells |= nxt
                frontier = nxt
            return _comp_info(list(cells), hf)

        audit_pair = (audit_pair[0], _expand_light(audit_pair[1]), _expand_light(audit_pair[2]))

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
                  if head["neck"] + 0.10 * head["height"] <= z <= head["neck"] + 0.85 * head["height"]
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
        pair_comp = (audit_pair[1] if side == "Left" else audit_pair[2]) if audit_pair else None
        eye_min_w_local = max(3, math.ceil(EYE_MIN_W_FRAC * H))
        # a symmetric size-passing audit pair beats a template-box component
        # (forehead hair filling the template box can otherwise shadow the
        # sheet's real eyes, which sit below the template boxes)
        pair_both_ok = bool(audit_pair and audit_pair[1]["w"] >= eye_min_w_local and audit_pair[1]["h"] >= EYE_MIN_H
                            and audit_pair[2]["w"] >= eye_min_w_local and audit_pair[2]["h"] >= EYE_MIN_H)
        t_ok = bool(best_t and perim_skin >= 0.5 and best_t["area"] >= 0.6 * box_area)
        # a template-box component that fails the size minimum (e.g. hair cells
        # filling the template box while the real sheet eye sits lower) must
        # not shadow a size-passing audit pair component
        _pair_size_ok = bool(pair_comp and pair_comp["w"] >= eye_min_w_local and pair_comp["h"] >= EYE_MIN_H)
        _template_hair = bool(best_t and audit.get("hair_dom_idx") is not None
                              and _dist(pal[best_t["colour_idx"]], pal[audit["hair_dom_idx"]]) <= 35
                              and best_t["area"] < 0.9 * box_area)  # a genuine templated eye fills its box
        if pair_both_ok or _pair_size_ok:
            chosen, source = pair_comp, "audit_pair"
        elif t_ok and best_t["w"] >= eye_min_w_local and best_t["h"] >= EYE_MIN_H and not _template_hair:
            chosen, source = best_t, "template"
        elif pair_comp:
            chosen, source = pair_comp, "audit_pair"
        elif t_ok:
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
    solid_bad = [side for side in ("Left", "Right") if eyes[side] and eyes[side]["solid_share"] < EYE_DOMINANT_MIN]
    if solid_bad:
        detail = ", ".join("{} {:.0%}".format(s, eyes[s]["solid_share"]) for s in solid_bad)
        problems.append(f"{', '.join(solid_bad)} eye(s) have no dominant colour ({detail}); an eye is a dark frame with iris/highlight or one solid colour (dominant >=30%)")
    cap_area = (geom["face_w"] / 4) * 6
    # the area cap is a templated-eye structural limit; sheet eyes found by the
    # audit pair search may legitimately be larger (big anime eyes)
    big = [side for side in ("Left", "Right") if eyes[side] and eyes[side]["source"] not in ("audit_pair", "audit") and eyes[side]["area"] > cap_area]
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
    # gate (replaces volume/mirror gates): no hair voxel in front of the
    # detected eye boxes themselves, eye-component cells excluded. The
    # mirrored-eye and eye-band shares above stay as measures only.
    box_cells = set()
    for side in ("Left", "Right"):
        e = eyes[side]
        box = e["bbox"] if e else geom["eyes"][side]
        for z in range(box[2], box[3] + 1):
            for x in range(box[0], box[1] + 1):
                box_cells.add((x, z))
    present_box = [c for c in box_cells if c in hf]
    # hair-coloured = within 35 of the dominant hair colour (the window-clearing
    # definition); eye-outline tones within 70 of the hair colour are the eye
    # itself (part of the component's neighbourhood), not fringe over it
    _hair_rgb = pal[audit["hair_dom_idx"]] if audit.get("hair_dom_idx") is not None else None
    hair_in_box = [c for c in present_box if c not in eye_cells
                   and (_hair_rgb is None or _dist(pal[hf[c][7]], _hair_rgb) <= 35)]
    measures["eye_box_hair_count"] = len(hair_in_box)
    measures["eye_box_hair_pct"] = round(len(hair_in_box) / max(1, len(present_box)), 4)
    if hair_in_box:
        problems.append(f"{len(hair_in_box)} hair voxels in front of the detected eye boxes (gate 0); clear the fringe over the eyes")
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
    measures["eye_band_hair_pct"] = round(band_pct, 4)  # measure only: fringe beside clear eyes is window/eye-box hair, gated there
    # brows
    def brow_side(side):
        e = eyes[side]
        eye_top = e["bbox"][3] if e else geom["eyes"][side][3]
        eye_x = (e["bbox"][0], e["bbox"][1]) if e else (geom["eyes"][side][0], geom["eyes"][side][1])
        br = geom["brows"][side]
        tcomp, perim, tarea = _box_component(br)
        _tcell_hair = bool(tcomp and audit.get("hair_dom_idx") is not None
                           and _dist(pal[tcomp["colour_idx"]], pal[audit["hair_dom_idx"]]) <= 35
                           and tcomp["area"] < 0.9 * tarea)
        if tcomp and perim >= 0.5 and tcomp["area"] >= 0.6 * tarea and not _tcell_hair                 and tcomp["bbox"][2] <= eye_top + max(2, round(0.25 * head["height"])):
            return tcomp  # template-box brow only if it lies above the detected eye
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
            _eye_cx = (e["bbox"][0] + e["bbox"][1]) / 2 if e else (br[0] + br[1]) / 2
            dist = abs(ci["bbox"][2] - (eye_top + 2)) + abs(ci["cx"] - _eye_cx)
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
    # mouth: search below the detected eyes across the window (the sheet
    # mouth need not sit in the template box either)
    mb = geom["mouth"]
    _eye_bottom_m = min(e["bbox"][2] for e in eyes.values() if e) if (eyes["Left"] or eyes["Right"]) else None
    _mz_hi = (_eye_bottom_m - 2) if _eye_bottom_m is not None else mb[3] + max(2, round(0.08 * head["height"]))
    _mz_lo = head["neck"] + round(0.08 * head["height"])
    _mx_lo = centre - 0.45 * geom["face_w"]
    _mx_hi = centre + 0.45 * geom["face_w"]
    mcomps = _colour_components_in(
        hf, pal, skin_idx,
        lambda x, z: _mz_lo <= z <= _mz_hi and _mx_lo <= x <= _mx_hi,
        max_lum=skin_lum - 20)
    mcands = []
    for ci in mcomps:
        if ci["w"] < 3 or ci["w"] < 2 * ci["h"] or ci["h"] > max(5, round(0.15 * head["height"])) or ci["skin_neigh"] < 0.30:
            continue
        if eyes["Left"] and eyes["Right"]:
            _span = max(eyes["Left"]["bbox"][1], eyes["Right"]["bbox"][1]) - min(eyes["Left"]["bbox"][0], eyes["Right"]["bbox"][0])
            _mlo = min(eyes["Left"]["bbox"][0], eyes["Right"]["bbox"][0]) - 0.15 * _span
            _mhi = max(eyes["Left"]["bbox"][1], eyes["Right"]["bbox"][1]) + 0.15 * _span
            if not (_mlo <= ci["cx"] <= _mhi):
                continue
            dist = abs(ci["cx"] - centre) + 0.5 * abs(ci["cz"] - (mb[2] + mb[3]) / 2)
        else:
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
    return measures, problems, {"eyes": eyes, "brows": brows, "mouth": mouth}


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
    _face_details = None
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
        measures["hair_head_front_pct"] = round(hair_pct, 4)  # measure only (see docstring): hair volume around a clear face is legitimate
    if hf and audit["skin_main_idx"] is not None and audit["skin_cells"] >= 9 and head["present"]:
        geom = _face_geometry(model, head, cfg)
        derived = _derive_feature_colours(model, hf, audit, geom, head)
        if cfg.get("face") is not False:
            win = geom["window"]
            wcells = [v for (x, z), v in hf.items() if win[0] <= x <= win[1] and win[2] <= z <= win[3]]
            hair_rgb = derived["hair"]["rgb"]
            # templated eye/brow feature cells are not hair, even when the eye colour
            # is within 35 of the hair colour (e.g. black eyes on black hair); fringe
            # in front of the eyes themselves is caught by the eye-box hair gate.
            feat_boxes = list(geom["eyes"].values()) + list(geom["brows"].values())
            def _in_feat(x, z):
                return any(b[0] <= x <= b[1] and b[2] <= z <= b[3] for b in feat_boxes)
            cov = (sum(1 for (x, z), v in hf.items()
                       if win[0] <= x <= win[1] and win[2] <= z <= win[3] and not _in_feat(x, z)
                       and _dist(pal[v[7]], hair_rgb) <= 35) / len(wcells)) if wcells else 0.0
            measures["face_hair_coverage"] = round(cov, 4)
            measures["face_window"] = win
            # window hair share is a measure only (see docstring): fringe
            # framing a clear face is the sheet's, not a failure
            fm, fp, _face_details = _analyse_face(model, hf, head, audit, geom, derived, cfg)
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
                for x in range(box[0] - 1, box[1] + 2):
                    face_cells.add((x, z))
    if _face_details:
        for _side in ("Left", "Right"):
            _c = (_face_details.get("eyes") or {}).get(_side)
            if _c:
                _b = _c["bbox"]
                for _z in range(_b[3] + 1, _b[3] + 2 + max(3, round(0.15 * head["height"]))):
                    for _x in range(_b[0] - 3, _b[1] + 4):
                        face_cells.add((_x, _z))
        for _c in list((_face_details.get("eyes") or {}).values()) + list((_face_details.get("brows") or {}).values()) + ([_face_details["mouth"]] if _face_details.get("mouth") else []):
            if not _c:
                continue
            for _cell in _c["cells"]:
                face_cells.add(tuple(_cell))
            _b = _c["bbox"]
            for _z in range(_b[2] - 3, _b[3] + 4):
                for _x in range(_b[0] - 3, _b[1] + 4):
                    face_cells.add((_x, _z))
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
                _compset = set(comp)
                touches = any((nx, nz) in grid and (nx, nz) not in _compset and grid[(nx, nz)][7] == dom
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
        # verify the recorded hand box when the model carries one (apply-time
        # axis selection on the pre-depth model); recomputing the axis on the
        # final model can shift the cluster by a voxel or two after trimming
        _recorded_hands = (((model.get("look") or {}).get("passes") or {}).get("hands") or {}).get("hands") or {}
        for part in ("LeftArm", "RightArm"):
            _rec = _recorded_hands.get(part) or {}
            if _rec.get("bbox_xyz"):
                bbox = list(_rec["bbox_xyz"])
                region = [v for v in model["voxels"] if v[3] == part
                          and bbox[0] <= v[0] <= bbox[1] and bbox[2] <= v[1] <= bbox[3]
                          and bbox[4] <= v[2] <= bbox[5]]
            else:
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


def _flatten_view(im, target_height, top_n):
    """Shading flattener for one cut view. Palette by hue family: colours are
    grouped by hue bin (30 degrees) and saturation bin (quarters), ignoring
    lightness; each kept family's representative is its most frequent exact
    colour, so a family keeps its own hue (blue skirt stays blue, green trim
    survives beside a dark top). Every foreground pixel snaps to its family's
    representative (dropped families snap to the nearest kept representative).
    Then a mode filter about half a voxel wide (background dilated first so
    edges do not erode), then snap to the palette again; pixels near colour
    edges in the snapped image are restored from it, so the mode filter does
    not straighten jagged fringe/outline edges into single straight rows."""
    import numpy as np
    from PIL import Image, ImageFilter
    arr = np.asarray(im).astype(int)
    h = arr.shape[0]
    alpha = arr[..., 3] > 127
    rgb = arr[..., :3].copy()
    kernel = int(round(h / (2 * max(1, target_height))))
    if kernel % 2 == 0:
        kernel += 1
    kernel = max(3, kernel)
    fg_pixels = rgb[alpha]
    if len(fg_pixels) == 0:
        return im, {"kernel": kernel, "colours_before": 0, "colours_after": 0, "fg_pixels": 0, "families": []}
    codes = (fg_pixels[:, 0] << 16) | (fg_pixels[:, 1] << 8) | fg_pixels[:, 2]
    uniq_codes, inverse, counts = np.unique(codes, return_inverse=True, return_counts=True)
    uniq_rgb = np.stack([uniq_codes >> 16, (uniq_codes >> 8) & 255, uniq_codes & 255], axis=1).astype(int)
    f = uniq_rgb.astype(float) / 255.0
    r, g, b = f[:, 0], f[:, 1], f[:, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    delta = mx - mn
    sat = np.where(mx == 0, 0.0, delta / np.where(mx == 0, 1.0, mx))
    hue = np.zeros_like(mx)
    has_d = delta > 0
    idx_r = has_d & (mx == r)
    idx_g = has_d & (mx == g) & ~idx_r
    idx_b = has_d & (mx == b) & ~idx_r & ~idx_g
    hue[idx_r] = 60.0 * (((g - b)[idx_r] / delta[idx_r]) % 6)
    hue[idx_g] = 60.0 * (((b - r)[idx_g] / delta[idx_g]) + 2)
    hue[idx_b] = 60.0 * (((r - g)[idx_b] / delta[idx_b]) + 4)
    hue_bin = (((hue + 15) // 30).astype(int)) % 12
    sat_bin = np.minimum(3, (sat * 4).astype(int))
    fam = hue_bin * 4 + sat_bin
    fam_tot = np.bincount(fam, weights=counts, minlength=48)
    order_fams = [int(x) for x in np.argsort(-fam_tot, kind="stable") if fam_tot[x] > 0]
    keep_fams = order_fams[:max(1, int(top_n))]
    keep_set = set(keep_fams)
    rep_by_uniq = np.empty_like(uniq_rgb)
    families_info = []
    keep_rgb_list = []
    for fidx in keep_fams:
        members = np.where(fam == fidx)[0]
        rep_i = members[int(np.argmax(counts[members]))]
        rep_by_uniq[members] = uniq_rgb[rep_i]
        keep_rgb_list.append(uniq_rgb[rep_i])
        families_info.append({"hue_bin": int(fidx // 4), "sat_bin": int(fidx % 4),
                              "pixels": int(fam_tot[fidx]),
                              "representative": [int(x) for x in uniq_rgb[rep_i]]})
    keep_rgb = np.array(keep_rgb_list, dtype=int)
    dropped = [fx for fx in range(48) if fam_tot[fx] > 0 and fx not in keep_set]
    for fidx in dropped:
        members = np.where(fam == fidx)[0]
        d = ((uniq_rgb[members][:, None, :] - keep_rgb[None, :, :]) ** 2).sum(axis=2)
        rep_by_uniq[members] = keep_rgb[d.argmin(axis=1)]
    snapped_fg = rep_by_uniq[inverse]

    def _snap(pixels):
        out = np.empty_like(pixels)
        for i in range(0, len(pixels), 65536):
            chunk = pixels[i:i + 65536]
            d = ((chunk[:, None, :] - keep_rgb[None, :, :]) ** 2).sum(axis=2)
            out[i:i + 65536] = keep_rgb[d.argmin(axis=1)]
        return out

    # dilate foreground colours into the background for the mode filter
    filled = rgb.copy()
    known = alpha.copy()
    filled[alpha] = snapped_fg
    for _ in range(kernel):
        if known.all():
            break
        src, srck = filled.copy(), known.copy()
        newknown = known.copy()
        m = srck[:-1, :] & ~known[1:, :]
        filled[1:, :][m] = src[:-1, :][m]
        newknown[1:, :] |= m
        m = srck[1:, :] & ~known[:-1, :]
        filled[:-1, :][m] = src[1:, :][m]
        newknown[:-1, :] |= m
        m = srck[:, :-1] & ~known[:, 1:]
        filled[:, 1:][m] = src[:, :-1][m]
        newknown[:, 1:] |= m
        m = srck[:, 1:] & ~known[:, :-1]
        filled[:, :-1][m] = src[:, 1:][m]
        newknown[:, :-1] |= m
        known = newknown
    snapped_img = filled.copy()
    filtered = np.asarray(Image.fromarray(filled.astype(np.uint8), "RGB")
                          .filter(ImageFilter.ModeFilter(kernel))).astype(int)
    flat = filtered.reshape(-1, 3).copy()
    mask_flat = alpha.reshape(-1)
    flat[mask_flat] = _snap(flat[mask_flat])
    out_img = flat.reshape(arr.shape[0], arr.shape[1], 3)
    # restore colour-edge pixels from the snapped image (fringe/outline
    # jaggedness survives the mode filter)
    edge = np.zeros(alpha.shape, bool)
    dh = np.any(snapped_img[1:] != snapped_img[:-1], axis=2)
    edge[1:] |= dh
    edge[:-1] |= dh
    dv = np.any(snapped_img[:, 1:] != snapped_img[:, :-1], axis=2)
    edge[:, 1:] |= dv
    edge[:, :-1] |= dv
    edge_d = edge.copy()
    edge_d[1:] |= edge[:-1]
    edge_d[:-1] |= edge[1:]
    edge_d[:, 1:] |= edge[:, :-1]
    edge_d[:, :-1] |= edge[:, 1:]
    restore = edge_d & alpha
    out_img[restore] = snapped_img[restore]
    result = arr.copy()
    result[..., :3] = out_img
    return (Image.fromarray(result.astype(np.uint8), "RGBA"),
            {"kernel": kernel, "colours_before": int(len(uniq_codes)),
             "colours_after": int(len(keep_rgb)), "fg_pixels": int(alpha.sum()),
             "palette": [list(map(int, c)) for c in keep_rgb],
             "families": families_info, "dropped_families": len(dropped)})

def normalize_views(inp, out_dir, views_names=("front", "side", "back"), side_faces="left",
                    head_from_override=None, height=96, target=HEAD_TARGET, shading_top_n=16):
    _need_pil()
    import numpy as np
    from PIL import Image
    views, info = _load_views(inp, views_names, side_faces)
    flatten_info = {}
    if shading_top_n and int(shading_top_n) > 0:
        for _name in list(views):
            views[_name], flatten_info[_name] = _flatten_view(views[_name], height, int(shading_top_n))
    else:
        flatten_info = {"skipped": "shading_top_n<=0"}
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
        "shading_flatten": flatten_info,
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
    top_n = a.shading_colors if a.shading_colors is not None else cfg.get("shading_top_n", 16)
    try:
        rep = normalize_views(a.input, a.out, tuple(v.strip() for v in a.views.split(",")),
                              a.side_faces, override, a.height, a.target, top_n)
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
    pn.add_argument("--shading-colors", type=int, default=None,
                    help="posterize each view to its top N colours after the mode filter (default 16, config shading_top_n; 0 disables)")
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