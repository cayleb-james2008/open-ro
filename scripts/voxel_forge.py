#!/usr/bin/env python3
"""Open-Ro voxel model forge: a reference sheet in, a rigged, animated voxel model out.

The free route for 3D characters, bosses and pets (decision MODEL-001). The owner's
image tool draws a multi-angle reference sheet; this script turns the sheet into an
editable voxel model, then Blender (headless, or the owner's live Blender through the
free Blender MCP) builds the mesh, the rig and the idle loop and exports it for Studio.

Plain Python steps (need Pillow and numpy):

  cut     find the views on the sheet (labels and specks are ignored), key out the flat
          background, and save views/front.png, side.png, back.png on one footing:
          side always faces image-left, back is mirrored to line up with the front
  carve   views -> model.vox.json: a voxel hull (front silhouette x side silhouette),
          every face coloured from the view that sees it, one shared palette, body parts
          found from the front silhouette (head, torso, arms, legs), limbs given their
          own depth so arms are not slabs. Writes parts.png so a person or agent can
          check the part split before the rig is built
  edit    apply a small JSON list of edits (fill, carve, paint boxes) to model.vox.json,
          the way an agent fixes what the hull got wrong
  sheet   turn the renders into the grading images: turntable and idle contact sheets
          (PNG, for agents and for the owner) and GIFs (for the owner only)
  run     all of it in one go, sheet to grading images: cut, normalize (R6 head
          proportions, views-r6/), carve on the normalized views, the look passes,
          edit (optional), look check (a bad look fails here, pre-build), build,
          exported-file check, then preview. The default preview is the three.js
          viewer in tools/voxel-viewer (--preview threejs): the static grading set
          in about a second, with a Blender render as fallback if it cannot run.
          --preview blender is the Cycles render; --idle also runs that render for
          the idle frames/sheet/GIF. --no-look is todays sequence for
          comparison builds; --no-render stops after the checks. Same sheet and
          settings give the same model, and run.json records the settings, the look
          measures, both check results and the fingerprints that show it

Blender steps (run inside Blender: `blender -b --factory-startup -P scripts/voxel_forge.py
-- build ...`, or with the `bpy` module from PyPI, or pasted into the Blender MCP's
execute_blender_code):

  build   model.vox.json -> greedy-meshed voxel mesh with a small palette texture, a
          simple bone rig with every voxel bound to one bone, a looping idle animation,
          then exports .fbx (rig + idle + embedded texture), .glb, .obj and .blend
  render  turntable and idle frames of the built .blend, plus front.png: the model's
          front silhouette next to the sheet's front view

Check the result with scripts/voxel_check.py. Log the run with scripts/art_runlog.py.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

VIEWS = ("front", "side", "back")
DIRS = ("px", "nx", "py", "ny", "pz", "nz")  # face directions, Blender axes; the model faces -Y
PARTS = ("Torso", "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg")


# --------------------------------------------------------------------------- plain python

def _need_pil():
    try:
        import numpy as np  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as e:  # pragma: no cover
        sys.exit(f"this step needs Pillow and numpy ({e}); run it with normal python, not inside Blender")


def foreground(img, tol: int = 28):
    """Bool mask of the drawing: everything not connected to the sheet's border background."""
    import numpy as np
    from PIL import Image, ImageDraw

    rgb = np.asarray(img.convert("RGB")).astype(int)
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(border, axis=0)
    near = (np.abs(rgb - bg).max(axis=2) <= tol)
    pad = np.pad(near, 1, constant_values=True).astype(np.uint8) * 255
    m = Image.fromarray(pad, "L").copy()  # a copy: Pillow may not draw into a numpy-backed image
    ImageDraw.floodfill(m, (0, 0), 128)
    filled = np.asarray(m)[1:-1, 1:-1] == 128
    return ~filled, bg


def _runs(flags, gap: int):
    """Index runs of True in a 1-D bool list, joining runs separated by fewer than `gap` Falses."""
    runs, start, last = [], None, None
    for i, f in enumerate(flags):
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


def find_panels(fg, min_frac: float = 0.02):
    """Boxes (x0, y0, x1, y1) of the views on a sheet, left to right. Text labels and specks drop out."""
    h, w = fg.shape
    gap = max(3, w // 100)
    boxes = []
    for x0, x1 in _runs(fg.any(axis=0), gap):
        col = fg[:, x0:x1]
        rows = _runs(col.any(axis=1), max(3, h // 60))
        # the tallest run in this column is the drawing; shorter ones are labels
        y0, y1 = max(rows, key=lambda r: r[1] - r[0])
        sub = col[y0:y1]
        xs = _runs(sub.any(axis=0), 1)
        boxes.append((x0 + xs[0][0], y0, x0 + xs[-1][1], y1, int(sub.sum())))
    if not boxes:
        return []
    big = max(b[4] for b in boxes)
    return [b[:4] for b in boxes if b[4] >= big * min_frac]


def cmd_cut(a) -> int:
    _need_pil()
    import numpy as np
    from PIL import Image, ImageDraw

    sheet = Image.open(a.sheet).convert("RGB")
    fg, bg = foreground(sheet, a.tol)
    panels = find_panels(fg)
    names = [v.strip() for v in a.views.split(",")]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    prev = sheet.copy()
    d = ImageDraw.Draw(prev)
    for i, (x0, y0, x1, y1) in enumerate(panels):
        d.rectangle([x0, y0, x1 - 1, y1 - 1], outline=(255, 0, 0), width=3)
        d.text((x0 + 4, y0 + 4), names[i] if i < len(names) else "?", fill=(255, 0, 0))
    prev.save(out / "panels.png")
    if len(panels) != len(names):
        print(json.dumps({"pass": False, "problems": [
            f"found {len(panels)} views on the sheet but --views names {len(names)}; look at panels.png and "
            "name every panel left to right (use 'skip' for a view to ignore, like a 3/4 view)"]}))
        return 3
    rep = {"pass": True, "problems": [], "views": {}, "background": [int(v) for v in bg]}
    arr = np.asarray(sheet)
    for name, (x0, y0, x1, y1) in zip(names, panels):
        if name == "skip":
            continue
        if name not in VIEWS:
            sys.exit(f"unknown view name {name!r}; use front, side, back or skip")
        rgba = np.dstack([arr[y0:y1, x0:x1], (fg[y0:y1, x0:x1] * 255).astype(np.uint8)])
        im = Image.fromarray(rgba, "RGBA")
        if (name == "side" and a.side_faces == "right") or name == "back":
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        im.save(out / f"{name}.png")
        rep["views"][name] = {"box": [x0, y0, x1, y1], "size": list(im.size)}
    for need in ("front", "side"):
        if need not in rep["views"]:
            rep["pass"] = False
            rep["problems"].append(f"no {need} view: the carve needs at least a front and a side view")
    print(json.dumps(rep))
    return 0 if rep["pass"] else 3


def _load_view(path: Path):
    """A view cropped to its drawing: (rgb HxWx3 int, mask HxW bool), row 0 = top, full resolution."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(path).convert("RGBA")).astype(int)
    m = a[..., 3] > 127
    ys, xs = np.nonzero(m)
    a, m = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return a[..., :3], m


def _to_voxels(idx, mask, height: int, ncolors: int, width: int | None = None):
    """Majority vote per voxel cell: each voxel takes the palette colour most of its pixels have.

    A vote, not an average, so the soft edge between two colours on the sheet never turns
    into a third, muddy colour. The cell is solid when at least half its pixels are drawing.
    """
    import numpy as np

    from PIL import Image, ImageFilter

    h, w = mask.shape
    nw = width or max(1, round(w * height / h))
    # colours vote only from pixels away from the outline (the outline is blended with the background)
    k = max(3, (int(h / height / 3) // 2) * 2 + 1)
    inner = np.asarray(Image.fromarray(np.uint8(mask) * 255).filter(ImageFilter.MinFilter(k))) > 0
    ys = np.linspace(0, h, height + 1).round().astype(int)
    xs = np.linspace(0, w, nw + 1).round().astype(int)
    out_i = np.zeros((height, nw), dtype=int)
    out_m = np.zeros((height, nw), dtype=bool)
    for r in range(height):
        for c in range(nw):
            cm = mask[ys[r]:ys[r + 1], xs[c]:xs[c + 1]]
            if cm.size == 0:
                continue
            out_m[r, c] = cm.mean() >= 0.5
            ci = idx[ys[r]:ys[r + 1], xs[c]:xs[c + 1]][inner[ys[r]:ys[r + 1], xs[c]:xs[c + 1]]]
            if len(ci) == 0:
                ci = idx[ys[r]:ys[r + 1], xs[c]:xs[c + 1]][cm]
            if len(ci):
                out_i[r, c] = np.bincount(ci, minlength=ncolors).argmax()
    return out_i, out_m


def _palette(colors, n: int, merge: float = 32.0):
    """Up to n colours by median cut, then shades closer than `merge` (RGB distance) folded together.

    Image models paint soft shading; a voxel model reads best with a few flat colours, and
    near-duplicate browns or skins only make speckle.
    """
    import numpy as np
    from PIL import Image

    px = np.uint8(np.asarray(colors).reshape(1, -1, 3))
    # cut finer than asked (so small dark details like eyes keep their own box), then fold shades
    q = Image.fromarray(px, "RGB").quantize(colors=min(256, n * 3), method=Image.Quantize.MEDIANCUT,
                                            dither=Image.Dither.NONE)
    idx = np.asarray(q).ravel()
    pal = np.asarray(q.getpalette()[: 3 * min(256, n * 3)]).reshape(-1, 3).astype(float)
    counts = np.bincount(idx, minlength=len(pal)).astype(float)
    keep = []  # (colour, weight), biggest first
    for i in np.argsort(-counts):
        if counts[i] == 0:
            continue
        for k in keep:
            if np.sqrt(((k[0] - pal[i]) ** 2).sum()) < merge:
                w = k[1] + counts[i]
                k[0] = (k[0] * k[1] + pal[i] * counts[i]) / w
                k[1] = w
                break
        else:
            keep.append([pal[i].copy(), counts[i]])
    keep = keep[:n]  # biggest first; leftovers snap to their nearest kept colour later
    return np.array([k[0] for k in keep]).round().astype(int)


def _hex(c):
    c = c.lstrip("#")
    return [int(c[i:i + 2], 16) for i in (0, 2, 4)]


def _nearest(pal, rgb):
    """Index of the nearest palette colour for every pixel (in chunks, so big sheets fit in memory)."""
    import numpy as np

    flat = rgb.reshape(-1, 3).astype(np.int32)
    pal = np.asarray(pal, dtype=np.int32)
    out = np.empty(len(flat), dtype=int)
    for i in range(0, len(flat), 65536):
        c = flat[i:i + 65536]
        out[i:i + 65536] = ((c[:, None, :] - pal[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)
    return out.reshape(rgb.shape[:-1])


def find_parts(F, overrides: dict | None = None):
    """Label the front silhouette F (rows bottom-up, F[z, x]) into body parts.

    Returns (labels HxW of part names or '', info dict). Legs: the rows from the feet up
    that split into two runs. Torso width: the torso's bottom row. Arms: whatever sits
    outside the torso width above the hips (and hangs down from there). Head: from the
    narrowest row (the neck) in the upper body, else the top 30%.
    """
    import numpy as np

    o = overrides or {}
    H, W = F.shape
    lab = np.full((H, W), "", dtype=object)
    runs = [_runs(F[z].tolist(), 0) for z in range(H)]
    cx = (np.nonzero(F.any(axis=0))[0].min() + np.nonzero(F.any(axis=0))[0].max() + 1) / 2
    hip = 0
    while hip < H and len(runs[hip]) >= 2 and runs[hip][0][1] <= cx <= runs[hip][-1][0] + 0.5:
        hip += 1
    hip = int(o.get("hip", hip))
    def center_run(z):
        rs = [r for r in _runs(F[z].tolist(), 0) if r[0] <= cx < r[1] + 0.5]
        return rs[0] if rs else None

    # widths of the body's own run (a staff or tail beside it doesn't count)
    cw = np.array([(lambda r: r[1] - r[0] if r else 0)(center_run(z)) for z in range(H)])
    neck = None
    if "head_from" in o:
        neck = int(o["head_from"])
    else:
        # the head starts at the first row, going up, that is clearly narrower than the shoulders below
        for z in range(max(hip + 1, int(H * 0.45)), int(H * 0.95)):
            if 0 < cw[z] <= 0.8 * cw[hip:z].max():
                neck = z
                break
        if neck is None:
            neck = int(H * 0.7)
    tz = min(hip, H - 1)
    if "torso_x" in o:
        tx0, tx1 = o["torso_x"]
    else:
        # torso width: a narrow body row between hips and neck (rows where the arms hang free),
        # not the hip row, which a robe, a skirt or a staff can widen
        rows = [z for z in range(hip, max(hip + 1, neck)) if cw[z] > 0] or [tz]
        ws = sorted(rows, key=lambda z: cw[z])
        zt = ws[len(ws) // 5]
        if cw[tz] and cw[tz] < cw[zt]:
            zt = tz  # a plain hip row (no robe) is the torso's width
        r = center_run(zt) or (0, W)
        tx0, tx1 = int(r[0]), int(r[1])
    # leg x-ranges measured well below the hip, where hanging hands do not reach
    # (probe row = half the hip height): a below-hip voxel inside a leg range is
    # a leg even when a hand hangs in the same column, so the grow-down below
    # only claims arm columns outside every leg range. (Reading the range at
    # the hip row instead put outer leg columns, which sit outside the torso
    # width on wide legs, into the arm range as thin strips down both legs.)
    leg_ranges = []
    if hip > 0:
        zp = max(0, hip // 2)
        for x0, x1 in _runs(F[zp].tolist(), 0):
            # a leg run is solid from the ground up to the probe row; a hand
            # column beside the legs ends well above the ground
            if any(F[0:zp + 1, x].all() for x in range(x0, x1)):
                leg_ranges.append((int(x0), int(x1)))
        if not leg_ranges:
            leg_ranges = [(int(a), int(b)) for a, b in _runs(F[zp].tolist(), 0)]

    def _in_leg_range(x):
        return any(a <= x < b for a, b in leg_ranges)

    for z in range(H):
        for x in np.nonzero(F[z])[0]:
            if z >= neck:
                lab[z, x] = "Head"
            elif z >= hip:
                if x < tx0:
                    lab[z, x] = "RightArm"  # the character's right is the viewer's left (-X)
                elif x >= tx1:
                    lab[z, x] = "LeftArm"
                else:
                    lab[z, x] = "Torso"
            else:
                lab[z, x] = "RightLeg" if x < cx else "LeftLeg"
    # hands hanging below the hips belong to the arms: grow arm labels down outside
    # the torso width, but never into a leg range (an outer leg column sits
    # outside the torso width on wide legs and must stay a leg)
    for z in range(hip - 1, -1, -1):
        for x in np.nonzero(F[z])[0]:
            if _in_leg_range(x):
                continue
            if (x < tx0 or x >= tx1) and lab[z + 1, x] in ("LeftArm", "RightArm"):
                lab[z, x] = lab[z + 1, x]
    # a robe, skirt or coat that flares wider than the torso below the hands is body, not arm:
    # "arms_from": z keeps arm labels only from that row up, so the hem keeps the body's full depth
    if "arms_from" in o:
        af = int(o["arms_from"])
        for z in range(min(af, H)):
            for x in np.nonzero(F[z])[0]:
                if lab[z, x] in ("LeftArm", "RightArm"):
                    lab[z, x] = "Torso" if z >= hip else ("RightLeg" if x < cx else "LeftLeg")
    # accessories (staff, sword, tail, wings...): front columns (and rows) given in the overrides
    accs = []
    for acc in o.get("accessories", []):
        x0, x1 = acc["x"]
        z0, z1 = acc.get("z", [0, H])
        for z in range(max(0, z0), min(H, z1)):
            for x in range(max(0, x0), min(W, x1)):
                if F[z, x]:
                    lab[z, x] = acc["name"]
        accs.append({"name": acc["name"], "parent": acc.get("parent", "Torso"), "y": acc.get("y")})
    has_arms = any((lab == p).any() for p in ("LeftArm", "RightArm"))
    has_legs = hip > 0
    return lab, {"hip": hip, "neck": neck, "torso_x": [int(tx0), int(tx1)], "center_x": float(cx),
                 "arms": bool(has_arms), "legs": bool(has_legs), "accessories": accs}


def _look_head_from(views_dir: Path, height: int):
    """Neck row (bottom-up, voxel rows at height) recorded by voxel_look normalize, or None.

    normalize writes look.json in the views-r6 directory with head_from (at the
    --height it was given), head_from_vox_height and head_from_fraction_bottom_up.
    The fraction rescales when the carve height differs. With no look.json the
    caller behaves exactly as before (auto neck search in find_parts).
    """
    p = Path(views_dir) / "look.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text())
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    m = data.get("measures") if isinstance(data.get("measures"), dict) else {}
    frac = m.get("head_from_fraction_bottom_up", data.get("head_from_fraction_bottom_up"))
    vox_h = m.get("head_from_vox_height", data.get("head_from_vox_height"))
    hf = m.get("head_from", data.get("head_from"))
    neck = None
    if frac is not None and vox_h is not None and int(vox_h) != int(height):
        neck = int(round(float(frac) * height))
    elif hf is not None:
        neck = int(hf)
    elif frac is not None:
        neck = int(round(float(frac) * height))
    if neck is None:
        return None
    return max(0, min(int(height) - 1, neck))


def carve(views_dir: Path, height: int, ncolors: int, parts_override: dict | None = None, square_limbs=True,
          glow_colors: list | None = None, glow_dist: float = 40.0, merge: float = 32.0):
    """Build the voxel model dict from the cut views."""
    import numpy as np

    fr_rgb, fr_m = _load_view(views_dir / "front.png")
    sd_rgb, sd_m = _load_view(views_dir / "side.png")
    has_back = (views_dir / "back.png").exists()
    bk_rgb, bk_m = _load_view(views_dir / "back.png") if has_back else (fr_rgb, fr_m)
    # one palette for all views, from the drawing's own pixels (sampled for speed)
    pix = np.concatenate([fr_rgb[fr_m], sd_rgb[sd_m], bk_rgb[bk_m]])
    pix = pix[:: max(1, len(pix) // 200000)]
    pal = _palette(pix, ncolors, merge)
    if glow_colors:
        # keep each glow colour exactly: median cut can fold a small bright lantern into a pale neighbour,
        # which then neither glows nor matches the drawing
        for c in glow_colors:
            g = np.array(_hex(c))
            if (np.sqrt(((pix.astype(float) - g) ** 2).sum(axis=1)) <= glow_dist).sum() >= 4 and \
                    np.sqrt(((pal - g) ** 2).sum(axis=1)).min() > 6:
                pal = np.vstack([pal, g])
    n = len(pal)
    Fi, F = _to_voxels(_nearest(pal, fr_rgb), fr_m, height, n)
    Si, S = _to_voxels(_nearest(pal, sd_rgb), sd_m, height, n)
    Bi, _ = _to_voxels(_nearest(pal, bk_rgb), bk_m, height, n, width=F.shape[1])
    # flip rows so index 0 is the feet
    F, S, Fi, Si, Bi = F[::-1], S[::-1], Fi[::-1], Si[::-1], Bi[::-1]
    H, W = F.shape
    D = S.shape[1]
    ov = dict(parts_override or {})
    if "head_from" not in ov:
        # a views-r6 look.json from voxel_look normalize pins the neck row, so
        # the head split lands on the real neck even when find_parts own search
        # (from 45% height up) would pin the waist; an explicit --parts wins
        hf = _look_head_from(Path(views_dir), height)
        if hf is not None:
            ov["head_from"] = hf
    lab, info = find_parts(F, ov)
    if ov.get("head_from") is not None and not (parts_override or {}).get("head_from"):
        info["head_from_source"] = "look.json"
    # body centre depth: the middle of the side silhouette at the torso's bottom row
    tz = min(info["hip"], H - 1)
    srow = np.nonzero(S[tz])[0]
    yc = (srow.min() + srow.max() + 1) / 2 if len(srow) else D / 2
    info["center_y"] = float(yc)
    acc_y = {acc["name"]: acc["y"] for acc in info["accessories"]}
    vox = np.zeros((W, D, H), dtype=bool)
    for z in range(H):
        for x in np.nonzero(F[z])[0]:
            ys = np.nonzero(S[z])[0]
            if (square_limbs and lab[z, x] in ("LeftArm", "RightArm")) or lab[z, x] in acc_y:
                # a limb or accessory is as deep as it is wide, centred on the body (or its own "y"):
                # the side view can't tell an arm or a staff apart from the body behind it
                run = [r for r in _runs(F[z].tolist(), 0) if r[0] <= x < r[1]][0]
                part_cols = [c for c in range(run[0], run[1]) if lab[z, c] == lab[z, x]]
                t = max(1, len(part_cols))
                c0 = acc_y.get(lab[z, x]) if acc_y.get(lab[z, x]) is not None else yc
                ys = ys[(ys >= c0 - t / 2) & (ys < c0 + t / 2)]
                if not len(ys):
                    ys = np.arange(int(c0 - t / 2), int(c0 - t / 2) + t)
            vox[x, ys, z] = True
    # drop specks: voxels whose 6 neighbours are all empty
    nb = np.zeros_like(vox, dtype=int)
    for ax in range(3):
        for s in (1, -1):
            nb += np.roll(vox, s, axis=ax) & True
    vox &= nb > 0
    # what covers the body in each view: accessories (a staff in front of the robe) and, in the
    # side view, the arms. A body voxel hidden behind them takes its colour from the nearest
    # uncovered pixel of that row instead, so a staff isn't painted onto the robe's other side.
    acc_names = set(acc_y)
    side_cover, front_cover, acc_side = set(), set(), set()
    for x, y, z in zip(*np.nonzero(vox)):
        if lab[z, x] in acc_names:
            side_cover.add((y, z))
            acc_side.add((y, z))
            front_cover.add((x, z))
        elif lab[z, x] in ("LeftArm", "RightArm"):
            side_cover.add((y, z))

    def uncovered(row_mask, idx_row, pos, cover, z):
        if (pos, z) not in cover:
            return int(idx_row[pos])
        for d in range(1, len(row_mask)):
            for q in (pos - d, pos + d):
                if 0 <= q < len(row_mask) and row_mask[q] and (q, z) not in cover:
                    return int(idx_row[q])
        return int(idx_row[pos])

    # per-voxel colours: each face from the view that sees it; top/bottom from the nearest view
    out = []
    for x, y, z in zip(*np.nonzero(vox)):
        col = vox[x, :, z].nonzero()[0]
        row = vox[:, y, z].nonzero()[0]
        df, db = y - col.min(), col.max() - y
        ds = min(x - row.min(), row.max() - x)
        if lab[z, x] in acc_names:
            cf, cb = int(Fi[z, x]), int(Bi[z, x])
            cs = int(Si[z, y]) if S[z, y] else cf
        else:
            cf = uncovered(F[z], Fi[z], x, front_cover, z)
            cb = uncovered(F[z], Bi[z], x, front_cover, z)
            cs = uncovered(S[z], Si[z], y, side_cover if lab[z, x] not in ("LeftArm", "RightArm") else acc_side, z) \
                if S[z, y] else cf
        base = cf if df <= min(db, ds) else (cb if db <= ds else cs)
        out.append([int(x), int(y), int(z), lab[z, x] or "Torso", cs, cs, cb, cf, base, base])
    # keep only the colours some face actually uses
    used = sorted({c for v in out for c in v[4:]})
    remap = {c: i for i, c in enumerate(used)}
    for v in out:
        v[4:] = [remap[c] for c in v[4:]]
    pal = pal[used]
    if glow_colors:
        # glow: voxels whose own colour (from the view nearest to them) is one of the sheet's glow colours
        gl = np.array([_hex(c) for c in glow_colors], dtype=float)
        gidx = {i for i, c in enumerate(pal) if np.sqrt(((gl - c) ** 2).sum(axis=1)).min() <= glow_dist}
        for v in out:
            v.append(1 if v[8] in gidx else 0)
        info["glow_voxels"] = sum(v[10] for v in out)
    info.update({"size": [int(W), int(D), int(H)], "voxels_count": len(out)})
    return {"format": "openro-vox/1", "size": [int(W), int(D), int(H)], "palette": pal.tolist(),
            "faces": list(DIRS), "voxels": out, "parts": info}


def parts_preview(model: dict, path: Path, scale: int = 8):
    from PIL import Image

    W, D, H = model["size"]
    colors = {"Head": (240, 200, 60), "Torso": (60, 160, 230), "LeftArm": (230, 80, 80), "RightArm": (170, 60, 200),
              "LeftLeg": (60, 200, 110), "RightLeg": (40, 120, 70)}
    front = {}
    for v in model["voxels"]:
        x, y, z, part = v[:4]
        if (x, z) not in front or y < front[(x, z)][0]:
            front[(x, z)] = (y, part)
    im = Image.new("RGB", (W, H), (255, 255, 255))
    for (x, z), (_, part) in front.items():
        im.putpixel((x, H - 1 - z), colors.get(part, (250, 140, 30)))  # accessories orange
    im = im.resize((W * scale, H * scale), Image.NEAREST)
    # a faint line every 10 voxels (x from the left, z from the feet) for writing --parts overrides
    from PIL import ImageDraw

    d = ImageDraw.Draw(im)
    for x in range(10, W, 10):
        d.line([(x * scale, 0), (x * scale, H * scale)], fill=(200, 200, 200))
    for z in range(10, H, 10):
        d.line([(0, (H - z) * scale), (W * scale, (H - z) * scale)], fill=(200, 200, 200))
    im.save(path)


def cmd_carve(a) -> int:
    _need_pil()
    ov = json.loads(Path(a.parts).read_text()) if a.parts else None
    model = carve(Path(a.views), a.height, a.colors, ov, not a.no_square_limbs,
                  [c for c in a.glow.split(",") if c] if a.glow else None,
                  merge=getattr(a, "merge", 32.0))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(model))
    parts_preview(model, out.with_name("parts.png"))
    info = model["parts"]
    problems = []
    if not info["legs"]:
        problems.append("no legs found (no two-run rows at the feet); fine for a creature or robe, otherwise set hip in --parts")
    if not info["arms"]:
        problems.append("no arms found outside the torso width; fine for a creature, otherwise set torso_x in --parts")
    print(json.dumps({"pass": True, "warnings": problems, "parts": info, "palette": len(model["palette"]),
                      "out": str(out)}))
    return 0


def apply_edits(model: dict, edits: list[dict]) -> dict:
    """Edits: {"op": "fill"|"carve"|"paint"|"glow", "box": [x0,y0,z0,x1,y1,z1] (inclusive), "color": [r,g,b], "part": name}.

    fill adds voxels, carve removes them, paint recolours existing ones (all faces, or
    only "faces": ["ny"] etc.). Colours not in the palette are added to it.
    """
    pal = [list(c) for c in model["palette"]]

    def ci(rgb):
        rgb = [int(v) for v in rgb]
        if rgb not in pal:
            pal.append(rgb)
        return pal.index(rgb)

    vox = {(v[0], v[1], v[2]): v for v in model["voxels"]}
    for e in edits:
        x0, y0, z0, x1, y1, z1 = e["box"]
        cells = [(x, y, z) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) for z in range(z0, z1 + 1)]
        if e["op"] == "carve":
            for c in cells:
                vox.pop(c, None)
        elif e["op"] == "fill":
            c = ci(e["color"])
            for p in cells:
                vox[p] = [*p, e.get("part", "Torso")] + [c] * 6
        elif e["op"] == "paint":
            c = ci(e["color"])
            idx = [4 + DIRS.index(f) for f in e.get("faces", DIRS)]
            for p in cells:
                if p in vox:
                    for i in idx:
                        vox[p][i] = c
                    if "part" in e:
                        vox[p][3] = e["part"]
        elif e["op"] == "glow":
            for p in cells:
                if p in vox:
                    vox[p] = vox[p][:10] + [0 if e.get("off") else 1]
        else:
            raise ValueError(f"unknown edit op {e['op']!r}")
    W, D, H = model["size"]
    xs = [p[0] for p in vox] or [0]
    ys = [p[1] for p in vox] or [0]
    zs = [p[2] for p in vox] or [0]
    if min(xs) < 0 or min(ys) < 0 or min(zs) < 0:
        raise ValueError("edits must stay at x, y, z >= 0")
    model["size"] = [max(W, max(xs) + 1), max(D, max(ys) + 1), max(H, max(zs) + 1)]
    model["palette"] = pal
    model["voxels"] = list(vox.values())
    return model


def cmd_edit(a) -> int:
    model = json.loads(Path(a.model).read_text())
    model = apply_edits(model, json.loads(Path(a.edits).read_text()))
    Path(a.out or a.model).write_text(json.dumps(model))
    if (Path(a.out or a.model).parent / "parts.png").exists() or a.out:
        try:
            parts_preview(model, Path(a.out or a.model).with_name("parts.png"))
        except ImportError:
            pass
    print(json.dumps({"pass": True, "voxels": len(model["voxels"]), "palette": len(model["palette"])}))
    return 0


def cmd_sheet(a) -> int:
    _need_pil()
    from PIL import Image, ImageDraw

    d = Path(a.renders)
    out = Path(a.out or d)
    made = {}
    for name in ("turntable", "idle"):
        frames = sorted(d.glob(f"{name}_[0-9][0-9].png"))
        if not frames:
            continue
        ims = [Image.open(f).convert("RGB") for f in frames]
        w, h = ims[0].size
        cols = min(len(ims), 8)
        rows = math.ceil(len(ims) / cols)
        sheet = Image.new("RGB", (w * cols, h * rows), (255, 255, 255))
        dr = ImageDraw.Draw(sheet)
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % cols) * w, (i // cols) * h))
            dr.text(((i % cols) * w + 6, (i // cols) * h + 4), str(i), fill=(90, 90, 90))
        sheet.save(out / f"{name}_sheet.png")
        ms = 1000 // a.fps if name == "idle" else 120
        ims[0].save(out / f"{name}.gif", save_all=True, append_images=ims[1:], duration=ms, loop=0)
        made[name] = len(ims)
    def pair(ref_path, render_path, label):
        # the sheet's view beside the model's straight-on render of the same view, same height
        ref = Image.open(ref_path).convert("RGBA")
        ref = ref.crop(ref.getbbox())
        mine = Image.open(render_path).convert("RGB")
        h = mine.height
        bg = Image.new("RGBA", ref.size, (255, 255, 255, 255))
        bg.alpha_composite(ref)
        ref = bg.convert("RGB").resize((max(1, round(ref.width * h * 0.8 / ref.height)), round(h * 0.8)), Image.LANCZOS)
        both = Image.new("RGB", (ref.width + mine.width + 20, h), (255, 255, 255))
        both.paste(ref, (10, (h - ref.height) // 2))
        both.paste(mine, (ref.width + 20, 0))
        dr = ImageDraw.Draw(both)
        dr.text((10, 4), f"sheet {label}", fill=(90, 90, 90))
        dr.text((ref.width + 26, 4), f"model {label}", fill=(90, 90, 90))
        return both

    if a.front and (d / "front_ortho.png").exists():
        pair(a.front, d / "front_ortho.png", "front").save(out / "compare_front.png")
        made["compare_front"] = 1
        # side and back too, when the cut views and the renders are there
        pairs = [pair(a.front, d / "front_ortho.png", "front")]
        for v in ("side", "back"):
            ref = Path(a.front).with_name(f"{v}.png")
            if ref.exists() and (d / f"{v}_ortho.png").exists():
                pairs.append(pair(ref, d / f"{v}_ortho.png", v))
        if len(pairs) > 1:
            row = Image.new("RGB", (sum(p.width for p in pairs) + 10 * (len(pairs) - 1), pairs[0].height),
                            (255, 255, 255))
            x = 0
            for p_ in pairs:
                row.paste(p_, (x, 0))
                x += p_.width + 10
            row.save(out / "compare_views.png")
            made["compare_views"] = len(pairs)
    print(json.dumps({"pass": bool(made), "made": made, "out": str(out)}))
    return 0 if made else 3


# --------------------------------------------------------------------------- Blender

def greedy_quads(filled_faces):
    """filled_faces: dict (dir, slice, u, v) -> key. Returns [(dir, slice, u0, v0, u1, v1, key)].

    Merges same-key faces in each slice into rectangles (classic greedy meshing).
    """
    by_slice = {}
    for (d, k, u, v), key in filled_faces.items():
        by_slice.setdefault((d, k), {})[(u, v)] = key
    quads = []
    for (d, k), cells in by_slice.items():
        used = set()
        for (u, v) in sorted(cells, key=lambda c: (c[1], c[0])):
            if (u, v) in used:
                continue
            key = cells[(u, v)]
            u1 = u
            while (u1 + 1, v) in cells and (u1 + 1, v) not in used and cells[(u1 + 1, v)] == key:
                u1 += 1
            v1 = v
            while all((uu, v1 + 1) in cells and (uu, v1 + 1) not in used and cells[(uu, v1 + 1)] == key
                      for uu in range(u, u1 + 1)):
                v1 += 1
            for uu in range(u, u1 + 1):
                for vv in range(v, v1 + 1):
                    used.add((uu, vv))
            quads.append((d, k, u, v, u1 + 1, v1 + 1, key))
    return quads


AXES = {"px": (0, 1), "nx": (0, -1), "py": (1, 1), "ny": (1, -1), "pz": (2, 1), "nz": (2, -1)}


def mesh_data(model: dict):
    """Exposed faces -> greedy quads -> (verts, faces, face_color, face_part). Voxel units, no offset."""
    vox = {(v[0], v[1], v[2]): v for v in model["voxels"]}
    faces = {}
    for (x, y, z), v in vox.items():
        p = (x, y, z)
        for di, d in enumerate(DIRS):
            ax, s = AXES[d]
            n = list(p)
            n[ax] += s
            if tuple(n) in vox and vox[tuple(n)][3] == v[3]:
                continue  # hidden inside the same part
            if tuple(n) in vox and d in ("pz", "nz"):
                continue  # between parts stacked vertically (neck, hips): hidden
            if tuple(n) in vox and vox[tuple(n)][3] != v[3] and ax != 2:
                # side by side different parts (arm against torso): keep the face so a moving
                # arm never opens a hole, unless both sides are the same colour block
                pass
            b, c = (ax + 1) % 3, (ax + 2) % 3
            faces[(d, p[ax], p[b], p[c])] = (v[4 + di], v[3])
    quads = greedy_quads(faces)
    verts, vidx, polys, pcol, ppart = [], {}, [], [], []
    for d, k, u0, v0, u1, v1, (col, part) in quads:
        ax, s = AXES[d]
        b, c = (ax + 1) % 3, (ax + 2) % 3
        plane = k + (1 if s > 0 else 0)
        corners = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        if s < 0:
            corners.reverse()
        ids = []
        for (u, v) in corners:
            co = [0, 0, 0]
            co[ax], co[b], co[c] = plane, u, v
            key = (part, *co)
            if key not in vidx:
                vidx[key] = len(verts)
                verts.append(tuple(co))
            ids.append(vidx[key])
        polys.append(ids)
        pcol.append(col)
        ppart.append(part)
    return verts, polys, pcol, ppart


# Baked light per face direction (Roblox lights the model too, so these stay mild) and
# ambient occlusion per face corner: 0 to 3 solid neighbours in front of the corner.
FACE_TONE = {"pz": 1.04, "nz": 0.80, "px": 0.96, "nx": 0.96, "py": 0.98, "ny": 1.0}
AO_LEVELS = (1.0, 0.92, 0.85, 0.78)


def _glow(v):
    return len(v) > 10 and bool(v[10])


def surface_faces(model: dict):
    """Every visible voxel face: {(dir, slice, u, v): (colour index, (part, glow))}.

    A face is hidden between two voxels of the same part, and between parts stacked
    vertically (neck, hips). Side by side different parts (arm against torso) keep the face,
    so a moving arm never opens a hole.
    """
    vox = {(v[0], v[1], v[2]): v for v in model["voxels"]}
    faces = {}
    for p, v in vox.items():
        for di, d in enumerate(DIRS):
            ax, s = AXES[d]
            n = list(p)
            n[ax] += s
            nv = vox.get(tuple(n))
            if nv is not None and (nv[3] == v[3] or ax == 2):
                continue
            b, c = (ax + 1) % 3, (ax + 2) % 3
            faces[(d, p[ax], p[b], p[c])] = (v[4 + di], (v[3], _glow(v)))
    return vox, faces


def _corner_ao(occ, d, k, u, v):
    """AO level (0-3) at the 4 corners of face (d, k, u, v): [(u0,v0), (u1,v0), (u0,v1), (u1,v1)]."""
    ax, s = AXES[d]
    b, c = (ax + 1) % 3, (ax + 2) % 3

    def solid(du, dv):
        q = [0, 0, 0]
        q[ax], q[b], q[c] = k + s, u + du, v + dv
        return tuple(q) in occ

    out = []
    for dv in (-1, 1):
        for du in (-1, 1):
            s1, s2, cr = solid(du, 0), solid(0, dv), solid(du, dv)
            out.append(3 if (s1 and s2) else int(s1) + int(s2) + int(cr))
    return out


def atlas_mesh(model: dict, px: int = 4, ao: bool = True, bevel: float = 0.0, max_size: int = 1024):
    """Greedy meshing per part with a texture atlas: every voxel face keeps its own colour, baked AO
    and a light bevel on outside edges, while big flat areas still merge into one quad.

    Returns (verts, polys, loop_uvs, poly_keys, atlas HxWx3 float (row 0 = bottom), px used).
    Quads only merge within one part (so each moves with one bone); colour no longer splits
    them, which is what lets the voxel count go up without the triangle count following.
    """
    import numpy as np

    vox, faces = surface_faces(model)
    occ = set(vox)
    pal = np.asarray(model["palette"], dtype=float) / 255.0
    keyed = {f: key for f, (col, key) in faces.items()}
    quads = greedy_quads(keyed)
    g = 1  # gutter pixels around each quad (edge texels repeated), so mipmaps don't bleed
    while True:
        sizes = [((u1 - u0) * px + 2 * g, (v1 - v0) * px + 2 * g) for (_, _, u0, v0, u1, v1, _) in quads]
        area = sum(w * h for w, h in sizes)
        W = 64
        while W * W < area * 1.15:
            W *= 2
        order = sorted(range(len(quads)), key=lambda i: -sizes[i][1])
        place, x, y, shelf = {}, 0, 0, 0
        for i in order:
            w, h = sizes[i]
            if w > W:
                W *= 2
            if x + w > W:
                x, y, shelf = 0, y + shelf, 0
            place[i] = (x, y)
            x += w
            shelf = max(shelf, h)
        H = 64
        while H < y + shelf:
            H *= 2
        if max(W, H) <= max_size or px == 1:
            break
        px //= 2
    atlas = np.ones((H, W, 3))
    verts, vidx, polys, uvs, pkeys = [], {}, [], [], []
    for i, (d, k, u0, v0, u1, v1, key) in enumerate(quads):
        ax, s = AXES[d]
        b, c = (ax + 1) % 3, (ax + 2) % 3
        ox, oy = place[i]
        w, h = u1 - u0, v1 - v0
        tile = np.zeros((h * px, w * px, 3))
        t = (np.arange(px) + 0.5) / px
        for uu in range(u0, u1):
            for vv in range(v0, v1):
                col = pal[faces[(d, k, uu, vv)][0]] * FACE_TONE[d]
                cell = np.broadcast_to(col, (px, px, 3)).copy()
                if ao:
                    a = [AO_LEVELS[l] for l in _corner_ao(occ, d, k, uu, vv)]
                    # bilinear between the corners: rows are v, columns are u
                    f = ((1 - t)[:, None] * ((1 - t)[None, :] * a[0] + t[None, :] * a[1])
                         + t[:, None] * ((1 - t)[None, :] * a[2] + t[None, :] * a[3]))
                    cell *= f[..., None]
                if bevel and px >= 4:
                    # outside edge: no voxel beside this one in the face's plane, on that side
                    def edge(du, dv):
                        q = [0, 0, 0]
                        q[ax], q[b], q[c] = k, uu + du, vv + dv
                        return tuple(q) not in occ
                    if edge(-1, 0):
                        cell[:, 0] *= bevel
                    if edge(1, 0):
                        cell[:, -1] *= bevel
                    if edge(0, -1):
                        cell[0, :] *= bevel
                    if edge(0, 1):
                        cell[-1, :] *= bevel
                r0, c0 = (vv - v0) * px, (uu - u0) * px
                tile[r0:r0 + px, c0:c0 + px] = cell
        tile = np.pad(tile, ((g, g), (g, g), (0, 0)), mode="edge")
        atlas[oy:oy + tile.shape[0], ox:ox + tile.shape[1]] = tile
        plane = k + (1 if s > 0 else 0)
        corners = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        if s < 0:
            corners.reverse()
        ids, luv = [], []
        for (u, v) in corners:
            co = [0, 0, 0]
            co[ax], co[b], co[c] = plane, u, v
            vk = (key, *co)
            if vk not in vidx:
                vidx[vk] = len(verts)
                verts.append(tuple(co))
            ids.append(vidx[vk])
            luv.append(((ox + g + (u - u0) * px) / W, (oy + g + (v - v0) * px) / H))
        polys.append(ids)
        uvs.append(luv)
        pkeys.append(key)
    return verts, polys, uvs, pkeys, np.clip(atlas, 0, 1), px



def _sha(path: Path) -> str:
    import hashlib

    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def _sha256(path) -> str | None:
    """Full sha256 of a file, or None when it cannot be read (recorded as such in run.json)."""
    import hashlib

    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _blender_cmd(script: Path, blender: str | None) -> list:
    """How to run a Blender step: the given Blender binary, this Python if it has the bpy module, or
    `blender` on the PATH."""
    import importlib.util
    import shutil

    if blender:
        return [blender, "-b", "--factory-startup", "-P", str(script), "--"]
    if importlib.util.find_spec("bpy"):
        return [sys.executable, str(script), "--"]
    if shutil.which("blender"):
        return ["blender", "-b", "--factory-startup", "-P", str(script), "--"]
    raise SystemExit("run needs Blender: pass --blender /path/to/blender, or run with a Python that has bpy")


def _viewer_capture(here: Path) -> Path:
    return Path(here).parent / "tools" / "voxel-viewer" / "capture.mjs"


def _preview_cmd(a, here: Path, model: Path, renders: Path, eff_views: Path) -> list:
    """three.js static grading set: node tools/voxel-viewer/capture.mjs <model> <renders> --views <views> --size N."""
    import shutil

    node = shutil.which("node") or "node"
    return [node, str(_viewer_capture(here)), str(model), str(renders),
            "--views", str(eff_views), "--size", str(getattr(a, "size", 480) or 480)]


def _blender_render_cmd(a, bl: list, build: Path, renders: Path) -> list:
    cmd = bl + ["render", str(build / f"{a.name}.blend"), "--out", str(renders), "--size", str(a.size)]
    if getattr(a, "render_samples", None) is not None:
        cmd += ["--samples", str(a.render_samples)]
    return cmd


def _sheet_cmd(py: list, renders: Path, eff_front: Path) -> list:
    return py + ["sheet", str(renders), "--front", str(eff_front)]


def _preview_mode(a) -> str:
    # The run CLI defaults to threejs. Programmatic callers that omit preview
    # (hand-built arg namespaces predating the flag) keep the historical
    # blender plan, so _run_plan stays backward compatible for them.
    p = getattr(a, "preview", None)
    if p is None:
        return "blender"
    p = str(p).lower()
    if p not in ("threejs", "blender"):
        raise ValueError(f"preview must be 'threejs' or 'blender', got {p!r}")
    return p


def _run_plan(a, here: Path, py: list, look_py: list, bl: list, blc: list, out: Path):
    """The ordered steps of run plus the paths/effective settings they share.

    (steps, ctx): steps is [(name, cmd), ...] in run order. Look path:
    cut, normalize, carve (views-r6), look apply, edits, look check, build,
    exported check (--front views-r6/front.png), preview, sheet. Preview is
    three.js by default (--preview threejs, the CLI default): a 'preview' step
    runs tools/voxel-viewer/capture.mjs and writes the static grading set into
    renders/, then 'sheet' completes it. --preview blender keeps the Cycles
    'render' step; --idle with three.js adds that render after the preview so
    the idle frames/sheet/GIF exist. --no-look is todays sequence (views/, old
    merge 22) so comparison builds keep the same model fingerprint;
    --no-render drops preview/render/sheet entirely.
    """
    look_on = not getattr(a, "no_look", False)
    merge = getattr(a, "merge", None)
    if merge is None:
        merge = 22.0 if not look_on else 32.0
    views, views_r6 = out / "views", out / "views-r6"
    model, build, renders = out / "model.vox.json", out / "build", out / "renders"
    eff_views = views_r6 if look_on else views
    eff_front = eff_views / "front.png"
    look_config = getattr(a, "look_config", None)
    look_config_args = ["--config", str(look_config)] if look_config else []
    carve_args = ["--height", str(a.height), "--colors", str(a.colors), "--merge", str(merge)]
    if getattr(a, "parts", None):
        carve_args += ["--parts", a.parts]
    if getattr(a, "glow", None):
        carve_args += ["--glow", a.glow]
    steps = [("cut", py + ["cut", a.sheet, "--out", str(views), "--views", a.views,
                            "--side-faces", a.side_faces])]
    if look_on:
        steps.append(("normalize", look_py + ["normalize", str(views), "--out", str(views_r6),
                        "--views", a.views, "--side-faces", a.side_faces, "--height", str(a.height)]
                      + look_config_args))
    steps.append(("carve", py + ["carve", str(eff_views), "--out", str(model)] + carve_args))
    if look_on:
        steps.append(("look_apply", look_py + ["apply", str(model)] + look_config_args))
    if getattr(a, "edits", None):
        steps.append(("edit", py + ["edit", str(model), a.edits]))
    if look_on:
        steps.append(("look_check", look_py + ["check", str(model), "--out", str(out / "look-check.json")]
                      + look_config_args))
    steps += [("build", bl + ["build", str(model), "--out", str(build), "--name", a.name,
                              "--studs", str(a.studs), "--texture", a.texture]
               + (["--flip-forward"] if getattr(a, "flip_forward", False) else [])),
              ("check", blc + [str(build / f"{a.name}.fbx"), "--front", str(eff_front),
                               "--studs", str(a.studs), "--out", str(out / "check.json")])]
    preview = _preview_mode(a)
    idle = bool(getattr(a, "idle", False))
    if not getattr(a, "no_render", False):
        if preview == "threejs":
            steps.append(("preview", _preview_cmd(a, here, model, renders, eff_views)))
            if idle:
                steps.append(("render", _blender_render_cmd(a, bl, build, renders)))
            steps.append(("sheet", _sheet_cmd(py, renders, eff_front)))
        else:
            steps += [("render", _blender_render_cmd(a, bl, build, renders)),
                      ("sheet", _sheet_cmd(py, renders, eff_front))]
    ctx = {"views": views, "views_r6": views_r6, "eff_views": eff_views, "eff_front": eff_front,
           "model": model, "build": build, "renders": renders, "look_on": look_on, "merge": merge,
           "look_config": look_config, "preview": preview, "idle": idle}
    return steps, ctx


def _read_json(path: Path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None


def _attach_look(log: dict, ctx: dict, out: Path) -> None:
    """Record the look measures and both check results in run.json (additive keys)."""
    look = {"enabled": bool(ctx["look_on"]), "normalize": None, "apply": None, "check": None}
    if ctx["look_on"]:
        rep = _read_json(ctx["views_r6"] / "look.json")
        if isinstance(rep, dict):
            look["normalize"] = rep.get("measures", rep)
        look["apply"] = _read_json(out / "look.json")
        look["check"] = _read_json(out / "look-check.json")
    log["look"] = look
    log["look_check"] = look["check"]
    log["exported_check"] = _read_json(out / "check.json")


def cmd_run(a) -> int:
    """Sheet in, checked model and grading images out, one step after another; stops at the first
    step that fails and says which. With the look passes on (default) a bad look fails at
    look_check, pre-build and in seconds, with its problem lines."""
    import subprocess
    import time

    here = Path(__file__).resolve().parent
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    py = [sys.executable, str(here / "voxel_forge.py")]
    look_py = [sys.executable, str(here / "voxel_look.py")]
    bl = _blender_cmd(here / "voxel_forge.py", a.blender)
    blc = _blender_cmd(here / "voxel_check.py", a.blender)
    steps, ctx = _run_plan(a, here, py, look_py, bl, blc, out)
    model, build, renders = ctx["model"], ctx["build"], ctx["renders"]
    log = {"sheet": str(a.sheet), "sheet_sha": _sha(a.sheet), "name": a.name,
           "settings": {"height": a.height, "colors": a.colors, "studs": a.studs, "views": a.views,
                        "side_faces": a.side_faces, "texture": a.texture, "glow": getattr(a, "glow", None),
                        "flip_forward": bool(getattr(a, "flip_forward", False)),
                        "merge": ctx["merge"], "no_look": not ctx["look_on"],
                        "look_config": str(ctx["look_config"]) if ctx.get("look_config") else None,
                        "look_config_sha256": _sha256(ctx["look_config"]) if ctx.get("look_config") else None,
                        "no_render": bool(getattr(a, "no_render", False)),
                        "preview": ctx["preview"], "idle": ctx["idle"],
                        "preview_effective": (None if getattr(a, "no_render", False) else ctx["preview"]),
                        "render_samples": getattr(a, "render_samples", None)},
           "parts": json.loads(Path(a.parts).read_text()) if getattr(a, "parts", None) else None,
           "edits": json.loads(Path(a.edits).read_text()) if getattr(a, "edits", None) else None, "steps": [],
           "preview": {"requested": ctx["preview"], "effective": (None if getattr(a, "no_render", False) else ctx["preview"]), "fallback": False, "reason": None, "idle": ctx["idle"]},
           "preview_fallback": None}
    t0 = time.time()
    for idx, (name, cmd) in enumerate(steps):
        t = time.time()
        try:
            r = subprocess.run(cmd, capture_output=True, text=True)
            rc, rout, rerr = r.returncode, r.stdout or "", r.stderr or ""
        except OSError as e:  # e.g. node missing for the threejs preview
            rc, rout, rerr = 1, "", f"{type(e).__name__}: {e}"
        log["steps"].append({"step": name, "ok": rc == 0, "seconds": round(time.time() - t, 1)})
        if rc != 0 and name == "preview" and ctx["preview"] == "threejs":
            # three.js could not run (no node/chromium, capture failed): fall back
            # to the Blender render so a build never ends without preview images.
            reason = (rerr or rout).strip()[-1500:]
            log["preview"] = {"requested": "threejs", "effective": "blender", "fallback": True, "reason": reason, "idle": ctx["idle"]}
            log["preview_fallback"] = {"from": "threejs", "to": "blender", "reason": reason}
            log["settings"]["preview_effective"] = "blender"
            sys.stderr.write(f"preview (threejs) failed, falling back to Blender render: {reason[-500:]}\n")
            if "render" not in [n for n, _ in steps[idx + 1:]]:
                rt = time.time()
                try:
                    rr = subprocess.run(_blender_render_cmd(a, bl, build, renders), capture_output=True, text=True)
                    rrc, rrout, rrerr = rr.returncode, rr.stdout or "", rr.stderr or ""
                except OSError as e:
                    rrc, rrout, rrerr = 1, "", f"{type(e).__name__}: {e}"
                log["steps"].append({"step": "render", "ok": rrc == 0, "seconds": round(time.time() - rt, 1), "fallback": True})
                if rrc != 0:
                    log["failed"] = "render"
                    _attach_look(log, ctx, out)
                    (out / "run.json").write_text(json.dumps(log, indent=1))
                    sys.stderr.write((rrout + rrerr)[-3000:])
                    print(json.dumps({"pass": False, "failed_step": "render", "out": str(out), "preview_fallback": True}))
                    return 1
            continue
        if rc != 0:
            log["failed"] = name
            _attach_look(log, ctx, out)
            extra = {}
            if name == "look_check":
                rep = log.get("look_check") or {}
                problems = rep.get("problems") or []
                if not problems:
                    try:
                        problems = json.loads((rout or "").strip().splitlines()[-1]).get("problems", [])
                    except Exception:
                        problems = []
                log["problems"] = problems
                for line in problems:
                    sys.stderr.write(f"look check: {line}\n")
                extra = {"problems": problems}
            (out / "run.json").write_text(json.dumps(log, indent=1))
            sys.stderr.write((rout + rerr)[-3000:])
            print(json.dumps({"pass": False, "failed_step": name, "out": str(out)} | extra))
            return 1
    check = json.loads((out / "check.json").read_text())
    b = json.loads((build / "build.json").read_text())
    _attach_look(log, ctx, out)
    look_check = log.get("look_check") or {}
    log.update({"seconds": round(time.time() - t0, 1), "pass": bool(check.get("pass")),
                "problems": check.get("problems", []),
                "fingerprint": {"model": _sha(model), "texture": _sha(build / f"{a.name}_atlas.png")
                                if (build / f"{a.name}_atlas.png").exists() else None},
                "triangles": b.get("triangles"), "bones": b.get("bones"), "objects": b.get("objects"),
                "silhouette_iou": check.get("measures", {}).get("silhouette_iou"),
                "parts_found": json.loads(model.read_text())["parts"]})
    (out / "run.json").write_text(json.dumps(log, indent=1))
    print(json.dumps({k: log[k] for k in ("pass", "problems", "seconds", "fingerprint", "triangles", "silhouette_iou")}
                     | {"out": str(out), "look_pass": (look_check.get("pass") if ctx["look_on"] else None), "preview": log.get("preview"), "preview_fallback": bool(log.get("preview_fallback")),
                        "grade": [str(renders / f) for f in
                                  ("compare_views.png", "turntable_sheet.png", "idle_sheet.png")
                                  if (renders / f).exists()]}))
    return 0 if log["pass"] else 2
def _bpy_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    return argv


def _clear_scene(bpy):
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _palette_image(bpy, pal, name="voxel_palette"):
    n = len(pal)
    cells = 1
    while cells * cells < n:
        cells *= 2
    cell_px = max(4, 64 // cells)
    size = cells * cell_px
    img = bpy.data.images.new(name, size, size, alpha=False)
    px = [0.0] * (size * size * 4)
    for i, (r, g, b) in enumerate(pal):
        cx, cy = i % cells, i // cells
        for yy in range(cy * cell_px, (cy + 1) * cell_px):
            for xx in range(cx * cell_px, (cx + 1) * cell_px):
                o = (yy * size + xx) * 4
                # Blender image pixels are linear floats for float images, sRGB bytes otherwise;
                # a byte image keeps sRGB, so store the sheet colours as they are
                px[o:o + 4] = [r / 255, g / 255, b / 255, 1.0]
    img.pixels.foreach_set(px)
    img.update()
    return img, cells


def cmd_build(a) -> int:
    import bpy
    from mathutils import Matrix, Quaternion, Vector

    model = json.loads(Path(a.model).read_text())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    name = a.name
    W, D, H = model["size"]
    info = model["parts"]
    height_m = a.studs * a.meters_per_stud
    vs = height_m / H  # metres per voxel
    cx, cy = info["center_x"], info["center_y"]
    _clear_scene(bpy)
    scene = bpy.context.scene
    scene.render.fps = a.fps

    def material(mname, img, glow=False):
        mat = bpy.data.materials.new(mname)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.interpolation = "Closest"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.85
        if glow:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = a.glow_strength
        return mat

    def new_object(oname, verts, polys):
        co = [((x - cx) * vs, (y - cy) * vs, z * vs) for (x, y, z) in verts]
        me = bpy.data.meshes.new(oname)
        me.from_pydata(co, [], polys)
        me.update()
        o = bpy.data.objects.new(oname, me)
        scene.collection.objects.link(o)
        return o

    pieces = []  # (object, poly parts)
    tex_px = None
    if a.texture == "palette":
        verts, polys, pcol, ppart = mesh_data(model)
        obj = new_object(name, verts, polys)
        me = obj.data
        img, cells = _palette_image(bpy, model["palette"], f"{name}_palette")
        uv = me.uv_layers.new(name="UVMap")
        for poly, col in zip(me.polygons, pcol):
            u = ((col % cells) + 0.5) / cells
            v = ((col // cells) + 0.5) / cells
            for li in poly.loop_indices:
                uv.data[li].uv = (u, v)
        me.materials.append(material(f"{name}_mat", img))
        pieces.append((obj, ppart))
    else:
        import numpy as np

        verts, polys, uvs, pkeys, atlas, tex_px = atlas_mesh(model, px=a.texel, ao=not a.no_ao,
                                                             bevel=1.05 if a.bevel else 0)
        h_, w_ = atlas.shape[:2]
        img = bpy.data.images.new(f"{name}_atlas", w_, h_, alpha=False)
        rgba = np.concatenate([atlas, np.ones((h_, w_, 1))], axis=2).astype(np.float32)
        img.pixels.foreach_set(rgba.ravel())
        img.update()
        for glow in (False, True):
            sel = [i for i, k in enumerate(pkeys) if k[1] == glow]
            if not sel:
                continue
            used = sorted({vi for i in sel for vi in polys[i]})
            remap = {vi: j for j, vi in enumerate(used)}
            oname = f"{name}_Glow" if glow else name
            o = new_object(oname, [verts[vi] for vi in used], [[remap[vi] for vi in polys[i]] for i in sel])
            uv = o.data.uv_layers.new(name="UVMap")
            for poly, i in zip(o.data.polygons, sel):
                for li, t in zip(poly.loop_indices, uvs[i]):
                    uv.data[li].uv = t
            o.data.materials.append(material(f"{oname}_mat", img, glow))
            pieces.append((o, [pkeys[i][0] for i in sel]))
        obj = pieces[0][0]
    img.filepath_raw = str(out / f"{img.name}.png")
    img.file_format = "PNG"
    img.save()
    ppart = [p for _, pp in pieces for p in pp]

    # rig: one bone per part, every vertex bound to its part's bone at weight 1
    hip, neck = info["hip"] * vs, info["neck"] * vs
    parts_present = sorted(set(ppart))
    zr = {}  # part -> [lowest z, highest z + 1, min x, max x + 1] in voxels
    for v in model["voxels"]:
        r = zr.setdefault(v[3], [10 ** 9, -1, 10 ** 9, -1])
        r[0], r[1] = min(r[0], v[2]), max(r[1], v[2] + 1)
        r[2], r[3] = min(r[2], v[0]), max(r[3], v[0] + 1)
    arm = bpy.data.armatures.new(f"{name}_rig")
    rig = bpy.data.objects.new(f"{name}_Rig", arm)
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.edit_bones

    def bone(bname, head, tail, parent=None):
        b = eb.new(bname)
        b.head, b.tail = Vector(head), Vector(tail)
        if parent:
            b.parent = eb[parent]
        return b

    bone("Root", (0, 0, 0), (0, 0, max(hip, height_m * 0.1)))
    bone("Torso", (0, 0, hip), (0, 0, neck), "Root")
    if "Head" in parts_present:
        bone("Head", (0, 0, neck), (0, 0, height_m), "Torso")
    for side in ("Left", "Right"):
        if f"{side}Arm" in parts_present:
            lo, hi, x0, x1 = zr[f"{side}Arm"]
            ax = ((x0 + x1) / 2 - cx) * vs
            bone(f"{side}Arm", (ax, 0, (hi - 0.5) * vs), (ax, 0, lo * vs), "Torso")
        if f"{side}Leg" in parts_present:
            lo, hi, x0, x1 = zr[f"{side}Leg"]
            lx = ((x0 + x1) / 2 - cx) * vs
            bone(f"{side}Leg", (lx, 0, hi * vs), (lx, 0, lo * vs), "Root")
    # accessories (staff, tail, wings...): a bone from where they touch their parent part, pointing up
    std = {"Root", "Torso", "Head", "LeftArm", "RightArm", "LeftLeg", "RightLeg"}
    acc_parent = {acc["name"]: acc["parent"] for acc in info.get("accessories", [])}
    vpart = {(v[0], v[1], v[2]): v[3] for v in model["voxels"]}
    extra = [p for p in parts_present if p not in std]
    for pname in extra:
        parent = acc_parent.get(pname, "Torso")
        parent = parent if parent in eb else "Torso"
        mine = [k for k, p in vpart.items() if p == pname]
        touch = [k for k in mine if any(vpart.get((k[0] + dx, k[1] + dy, k[2] + dz)) == parent
                                        for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0),
                                                           (0, 0, 1), (0, 0, -1)))]
        pts = touch or mine
        hx = sum(k[0] for k in pts) / len(pts)
        hy = sum(k[1] for k in pts) / len(pts)
        hz = sum(k[2] for k in pts) / len(pts)
        top = max(k[2] for k in mine) + 1
        head = ((hx + 0.5 - cx) * vs, (hy + 0.5 - cy) * vs, (hz + 0.5) * vs)
        tail = (head[0], head[1], max(top * vs, head[2] + vs))
        bone(pname, head, tail, parent)
    bpy.ops.object.mode_set(mode="OBJECT")
    for o, pp in pieces:
        o.parent = rig
        mod = o.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
        by_group = {}
        for poly, part in zip(o.data.polygons, pp):
            by_group.setdefault(part, set()).update(poly.vertices)
        for part, ids in by_group.items():
            o.vertex_groups.new(name=part).add(sorted(ids), 1.0, "REPLACE")

    # idle loop: small sways about world axes, arms only swing outward so they never enter the torso
    frames = max(2, round(a.idle * a.fps))
    act = bpy.data.actions.new(f"{name}_Idle")
    rig.animation_data_create()
    rig.animation_data.action = act
    deg = math.radians
    sway = {
        # mostly turns about the vertical axis: a nod lifts a hood or cap's front edge off the collar
        # and opens a gap, so pitch stays small
        "Torso": [((1, 0, 0), deg(1.5), 0.0, False), ((0, 0, 1), deg(4.0), 0.25, False)],
        "Head": [((0, 0, 1), deg(9.0), 0.1, False), ((1, 0, 0), deg(1.5), 0.5, False)],
        "LeftArm": [((0, 1, 0), -deg(10.0), 0.0, True), ((1, 0, 0), deg(9.0), 0.3, False)],
        "RightArm": [((0, 1, 0), deg(10.0), 0.0, True), ((1, 0, 0), -deg(9.0), 0.3, False)],
    }
    for i, pname in enumerate(extra):
        if acc_parent.get(pname) in ("LeftArm", "RightArm"):
            continue  # a held staff or sword follows the hand; swinging it on its own looks loose
        sway[pname] = [((1, 0, 0), deg(3.0), 0.15 + 0.1 * i, False), ((0, 1, 0), deg(2.0), 0.4, False)]
    # breathing: the upper body settles down a little and back (down only, so no gap opens at the hips)
    settle = 0.02 * height_m  # about 2 voxels on a 96-voxel model
    step = max(1, a.fps // 10)
    keys = list(range(0, frames, step)) + [frames]
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    for f in keys:
        t = (f % frames) / frames
        for bname, motions in sway.items():
            if bname not in rig.pose.bones:
                continue
            pb = rig.pose.bones[bname]
            rest = pb.bone.matrix_local.to_3x3()
            q = Quaternion()
            for axis, amp, ph, outward in motions:
                s = 0.5 - 0.5 * math.cos(2 * math.pi * (t + ph)) if outward else math.sin(2 * math.pi * (t + ph))
                q = Quaternion(axis, amp * s) @ q
            local = (rest.inverted() @ q.to_matrix() @ rest).to_quaternion()
            pb.rotation_quaternion = local
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
        if "Torso" in rig.pose.bones:
            pb = rig.pose.bones["Torso"]
            dz = -settle * (0.5 - 0.5 * math.cos(2 * math.pi * t))
            pb.location = pb.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, dz))
            pb.keyframe_insert("location", frame=f + 1)
    scene.frame_start, scene.frame_end = 1, frames + 1
    for fc in (act.fcurves if hasattr(act, "fcurves") else []):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
    scene.frame_set(1)

    # exports
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for o, _ in pieces:
        o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    fwd = "Z" if a.flip_forward else "-Z"
    bpy.ops.export_scene.fbx(filepath=str(out / f"{name}.fbx"), use_selection=True,
                             object_types={"ARMATURE", "MESH"}, add_leaf_bones=False, bake_anim=True,
                             bake_anim_use_all_actions=False, bake_anim_use_nla_strips=False,
                             bake_anim_force_startend_keying=True, bake_anim_simplify_factor=0.0,
                             path_mode="COPY", embed_textures=True, mesh_smooth_type="FACE",
                             axis_forward=fwd, axis_up="Y", global_scale=a.export_scale,
                             apply_scale_options="FBX_SCALE_ALL")
    bpy.ops.export_scene.gltf(filepath=str(out / f"{name}.glb"), export_format="GLB", use_selection=True,
                              export_animations=True)
    bpy.ops.wm.obj_export(filepath=str(out / f"{name}.obj"), export_selected_objects=True,
                          export_materials=True, path_mode="COPY", export_animation=False)
    img.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(out / f"{name}.blend"))
    tris = sum(len(p.vertices) - 2 for o, _ in pieces for p in o.data.polygons)
    rep = {"pass": True, "name": name, "out": str(out), "triangles": tris, "voxels": len(model["voxels"]),
           "height_studs": a.studs, "height_m": height_m, "bones": [b.name for b in arm.bones],
           "idle_frames": frames, "fps": a.fps, "palette": len(model["palette"]), "texture": a.texture,
           "texture_size": list(img.size), "texel_px": tex_px, "objects": [o.name for o, _ in pieces]}
    print("VOXEL_BUILD " + json.dumps(rep))
    (out / "build.json").write_text(json.dumps(rep, indent=1))
    # studio-import.json: the proven Studio importer settings for this FBX (see SKILL step 9).
    # Deterministic: same name/settings in, same bytes out. Scale Unit must be Meter, not the
    # Stud default: the FBX is in metres, so Stud lands it ~3.57x too small (1 stud = 0.28 m).
    studio_import = {"name": name, "expected_height_studs": a.studs,
                     "scale_unit": "Meter", "scale_factor": 1,
                     "world_forward": "Front", "world_up": "Top",
                     "import_only_as_model": True, "upload_to_roblox": False,
                     "add_to_workspace": True, "set_pivot_to_scene_origin": True}
    (out / "studio-import.json").write_text(json.dumps(studio_import, indent=1, sort_keys=True) + "\n")
    return 0


def _render_setup(bpy, res, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    try:
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "Standard"
    world = sc.world or bpy.data.worlds.new("World")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.86, 0.88, 0.9, 1)
    bg.inputs[1].default_value = 0.9
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 3.0
    sun.data.angle = math.radians(25)  # soft shadow edges, closer to Studio's
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-35))
    sc.collection.objects.link(sun)
    return sc


def cmd_render(a) -> int:
    import bpy
    from mathutils import Vector

    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sc = _render_setup(bpy, (a.size, a.size), a.samples)
    meshes = [o for o in sc.objects if o.type == "MESH"]
    for o in meshes:  # glow parts render as pure light in their own colour (Studio: Neon)
        for mat in o.data.materials:
            nt = mat.node_tree if mat and mat.use_nodes else None
            bsdf = nt.nodes.get("Principled BSDF") if nt else None
            if bsdf and bsdf.inputs["Emission Strength"].default_value > 0:
                tex = next(n for n in nt.nodes if n.type == "TEX_IMAGE")
                em = nt.nodes.new("ShaderNodeEmission")
                em.inputs["Strength"].default_value = 1.0
                nt.links.new(tex.outputs["Color"], em.inputs["Color"])
                outn = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
                nt.links.new(em.outputs["Emission"], outn.inputs["Surface"])
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    mid = (lo + hi) / 2
    h = hi.z - lo.z
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = h * 1.25
    pivot = bpy.data.objects.new("Pivot", None)
    sc.collection.objects.link(pivot)
    pivot.location = mid
    cam.parent = pivot
    dist = h * 4
    made = []

    def shoot(path, yaw_deg, pitch_deg=12):
        yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
        # yaw 0 = looking at the model's front (camera on -Y)
        cam.location = (dist * math.sin(yaw) * math.cos(pitch), -dist * math.cos(yaw) * math.cos(pitch),
                        dist * math.sin(pitch))
        direction = -Vector(cam.location)
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        made.append(Path(path).name)

    sc.frame_set(sc.frame_start)
    for i in range(a.turns):
        shoot(out / f"turntable_{i:02d}.png", 360 * i / a.turns)
    n = max(2, a.idle_frames)
    span = sc.frame_end - sc.frame_start
    for i in range(n):
        sc.frame_set(sc.frame_start + round(span * i / n))
        shoot(out / f"idle_{i:02d}.png", 30, 8)
    sc.frame_set(sc.frame_start)
    rigs = [o for o in sc.objects if o.type == "ARMATURE"]
    for r in rigs:
        r.data.pose_position = "REST"  # the straight-on comparison uses the rest pose, not an idle frame
    shoot(out / "front_ortho.png", 0, 0)
    shoot(out / "side_ortho.png", 90, 0)  # front to the picture's left, like the sheet's side view
    shoot(out / "back_ortho.png", 180, 0)
    for r in rigs:
        r.data.pose_position = "POSE"
    print("VOXEL_RENDER " + json.dumps({"pass": True, "out": str(out), "made": made}))
    return 0


# --------------------------------------------------------------------------- cli

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("cut", help="find and cut the views on a reference sheet")
    p.add_argument("sheet"); p.add_argument("--out", required=True)
    p.add_argument("--views", default="front,side,back", help="panel names left to right: front, side, back, skip")
    p.add_argument("--side-faces", choices=["left", "right"], default="left",
                   help="which way the character faces in the side view")
    p.add_argument("--tol", type=int, default=28, help="background colour tolerance (0-255)")
    p = sub.add_parser("carve", help="views -> model.vox.json")
    p.add_argument("views"); p.add_argument("--out", required=True)
    p.add_argument("--height", type=int, default=48, help="model height in voxels (32 pet, 48 character, 64+ boss)")
    p.add_argument("--colors", type=int, default=24, help="palette size")
    p.add_argument("--parts", help='JSON overrides: {"hip": z, "head_from": z, "arms_from": z, "torso_x": [x0, x1], "accessories": [...]}')
    p.add_argument("--no-square-limbs", action="store_true", help="keep arms at full hull depth")
    p.add_argument("--merge", type=float, default=32.0, help="palette merge distance (RGB): shades closer than this fold together")
    p.add_argument("--glow", help="comma-separated hex colours that glow on the sheet (eyes, crystals): #ff8428,#fff0be")
    p = sub.add_parser("edit", help="apply a JSON list of fill/carve/paint edits")
    p.add_argument("model"); p.add_argument("edits"); p.add_argument("--out")
    p = sub.add_parser("sheet", help="contact sheets and GIFs from the renders")
    p.add_argument("renders"); p.add_argument("--out"); p.add_argument("--fps", type=int, default=8)
    p.add_argument("--front", help="views/front.png, to add compare_front.png and compare_views.png (each sheet view beside the model's)")
    p = sub.add_parser("build", help="(Blender) model.vox.json -> rigged, animated mesh and exports")
    p.add_argument("model"); p.add_argument("--out", required=True); p.add_argument("--name", default="VoxelModel")
    p.add_argument("--studs", type=float, default=5.0, help="model height in studs (Roblox character ~5)")
    p.add_argument("--meters-per-stud", type=float, default=0.28)
    p.add_argument("--idle", type=float, default=2.0, help="idle loop length in seconds")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--export-scale", type=float, default=1.0)
    p.add_argument("--flip-forward", action="store_true", help="export facing the other way (if Studio shows its back)")
    p.add_argument("--texture", choices=["atlas", "palette"], default="atlas",
                   help="atlas: every voxel face its own texels with baked shading (default); palette: flat colour blocks")
    p.add_argument("--texel", type=int, default=4, help="atlas pixels per voxel (halved until the atlas fits 1024)")
    p.add_argument("--no-ao", action="store_true", help="atlas without baked ambient occlusion")
    p.add_argument("--bevel", action="store_true", help="lighten outside-edge texels (off by default: it bands curved shapes)")
    p.add_argument("--glow-strength", type=float, default=1.0, help="emission of glow voxels (Blender/GLB only)")
    p = sub.add_parser("render", help="(Blender) turntable and idle frames of the built .blend")
    p.add_argument("blend"); p.add_argument("--out", required=True)
    p.add_argument("--size", type=int, default=360); p.add_argument("--samples", type=int, default=64)
    p.add_argument("--turns", type=int, default=8); p.add_argument("--idle-frames", type=int, default=16)
    p = sub.add_parser("run", help="sheet -> checked model and grading images, all steps in one go")
    p.add_argument("sheet"); p.add_argument("--out", required=True); p.add_argument("--name", default="VoxelModel")
    p.add_argument("--height", type=int, default=96, help="voxels tall: 48 simple, 96 detailed (default)")
    p.add_argument("--colors", type=int, default=24)
    p.add_argument("--studs", type=float, default=5.0)
    p.add_argument("--views", default="front,side,back"); p.add_argument("--side-faces", choices=["left", "right"], default="left")
    p.add_argument("--parts", help="parts overrides JSON file (only when the auto split is wrong)")
    p.add_argument("--glow", help="comma-separated hex colours that glow")
    p.add_argument("--edits", help="edits JSON file (fill, carve, paint), applied after the carve")
    p.add_argument("--texture", choices=["atlas", "palette"], default="atlas")
    p.add_argument("--flip-forward", action="store_true")
    p.add_argument("--size", type=int, default=480, help="render size in pixels")
    p.add_argument("--merge", type=float, default=None, help="palette merge distance (RGB); default 32 with the look passes, 22 (the old default) with --no-look so comparison builds keep today's fingerprint")
    p.add_argument("--no-look", action="store_true", help="skip voxel_look normalize/apply/check: today's sequence (cut, carve, edit, build, check, render, sheet) for comparison builds")
    p.add_argument("--look-config", help='per-character voxel_look JSON config (e.g. {"look": {"single_eye": true}}); passed to normalize/apply/check and recorded (path + sha256) in run.json settings')
    p.add_argument("--preview", choices=["threejs", "blender"], default="threejs", help="static grading previews after build+check: threejs (default, tools/voxel-viewer capture, ~1s; falls back to blender if it cannot run) or blender (Cycles render+sheet, as before)")
    p.add_argument("--idle", action="store_true", help="with --preview threejs, also run the Blender render for the idle frames/sheet/GIF (shared static names are then Blender's)")
    p.add_argument("--no-render", action="store_true", help="build and check only, no preview/render/sheet images at all (fast iteration); overrides --preview/--idle")
    p.add_argument("--render-samples", type=int, default=None, help="Cycles samples for the render step (render --samples; default: the render default)")
    p.add_argument("--blender", help="Blender binary (default: this Python's bpy, else blender on the PATH)")
    a = ap.parse_args(argv)
    return {"cut": cmd_cut, "carve": cmd_carve, "edit": cmd_edit, "sheet": cmd_sheet,
            "build": cmd_build, "render": cmd_render, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(_bpy_args()))
