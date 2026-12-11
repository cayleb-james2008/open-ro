#!/usr/bin/env python3
"""Open-Ro smooth model forge: a reference sheet in, a clean textured Roblox mesh out.

The free route for smooth (not voxel, not pixel) 3D characters, bosses, pets and props
(decision MODEL-002). Hunyuan3D-2mv, run free on the owner's desktop through ComfyUI,
makes a raw shape from the sheet's views. The raw shape is a starting point only: it is
heavy, lumpy, has floaters and holes and no texture. This script cleans it, rebuilds it
at a Roblox triangle budget, paints it from the sheet and exports it for Studio.

Plain Python steps (Pillow and numpy):

  views     cut the sheet (front, side, back) and write the three square, centred, white
            background images Hunyuan3D-2mv takes (hy_front, hy_left, hy_back)
  generate  run Hunyuan3D-2mv on the desktop's ComfyUI (scripts/comfy_run.py with
            workflows/comfy/hunyuan3d2_mv_shape.api.json) -> raw.glb
  paint     project the sheet's views onto the cleaned mesh's UVs: per texel, the view
            that sees it most squarely wins, hidden texels are filled from the nearest
            painted surface, ink outlines are dropped, colours snap to the sheet's palette
  sheet     grading images: raw beside final, turntable sheet, sheet-vs-model views
  run       clean, paint, finish, check, render, sheet in one go -> run.json

Blender steps (`blender -b --factory-startup -P scripts/smooth_forge.py -- clean ...`, or
the `bpy` module from PyPI with plain python):

  clean     raw.glb -> turned to face -Y (found from the sheet), floaters removed, holes
            closed, rebuilt as one watertight surface, smoothed, decimated to --tris,
            scaled to --studs, feet on the ground, UV-unwrapped -> NAME.blend + surface.npz
  finish    put the painted texture on, export NAME.fbx / NAME.glb / NAME.obj
  render    turntable, straight-on views and the raw mesh from the same angles

Check the result with scripts/smooth_check.py. Log the run with scripts/art_runlog.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
METERS_PER_STUD = 0.28


def _vf():
    sys.path.insert(0, str(HERE))
    import voxel_forge  # noqa: E402  (reuse the sheet cutter and the grading sheet)

    return voxel_forge


# --------------------------------------------------------------------------- plain python

def _square(im, size: int, border: float = 0.12):
    """RGBA view -> square RGB on white, centred, the drawing filling (1 - 2*border) of it."""
    from PIL import Image

    im = im.crop(im.getbbox())
    s = size * (1 - 2 * border) / max(im.size)
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    out.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    return out.convert("RGB")


def cmd_views(a) -> int:
    from PIL import Image

    out = Path(a.out)
    rc = _vf().main(["cut", a.sheet, "--out", str(out), "--views", a.views, "--side-faces", a.side_faces])
    if rc:
        return rc
    # cut gives side facing image-left (the model's left side) and back mirrored onto the front;
    # Hunyuan wants the real views: front, left side, and the back as a camera behind sees it
    for name, src, flip in (("front", "front", False), ("left", "side", False), ("back", "back", True)):
        p = out / f"{src}.png"
        if not p.exists():
            continue
        im = Image.open(p).convert("RGBA")
        if flip:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        _square(im, a.size).save(out / f"hy_{name}.png")
    import numpy as np

    masks = {}
    for v in ("front", "side", "back"):
        if (out / f"{v}.png").exists():
            al = np.asarray(Image.open(out / f"{v}.png").convert("RGBA"))[..., 3] > 127
            ys, xs = np.nonzero(al)
            masks[v] = al[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    np.savez_compressed(out / "masks.npz", **masks)  # Blender steps read these (no Pillow there)
    print(json.dumps({"pass": True, "out": str(out), "hunyuan_inputs": sorted(p.name for p in out.glob("hy_*.png"))}))
    return 0


def cmd_generate(a) -> int:
    sys.path.insert(0, str(HERE))
    import comfy_run

    v = Path(a.views)
    wf = json.loads(Path(a.workflow).read_text())
    sets = {"FRONT_IMAGE": str(v / "hy_front.png"), "LEFT_IMAGE": str(v / "hy_left.png"),
            "BACK_IMAGE": str(v / "hy_back.png"), "CKPT": a.ckpt, "SEED": str(a.seed),
            "STEPS": str(a.steps), "OCTREE": str(a.octree)}
    tmp = Path(a.out).with_suffix("")
    meta = comfy_run.run(a.server.rstrip("/"), wf, sets, tmp, a.timeout)
    glbs = sorted(tmp.glob("*.glb"))
    if not glbs:
        print(json.dumps({"pass": False, "problems": ["ComfyUI finished but returned no .glb"], "comfy": meta}))
        return 3
    Path(a.out).write_bytes(glbs[-1].read_bytes())
    rep = {"pass": True, "raw": a.out, "seconds": meta["seconds"], "seed": a.seed, "steps": a.steps,
           "octree": a.octree, "ckpt": a.ckpt, "bytes": Path(a.out).stat().st_size}
    Path(a.out).with_suffix(".json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))
    return 0


def _load_ref(views: Path, name: str):
    """A cut view cropped to its drawing: rgb (H,W,3) float 0-1 and mask (H,W)."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(views / f"{name}.png").convert("RGBA")).astype(float) / 255
    m = a[..., 3] > 0.5
    ys, xs = np.nonzero(m)
    a, m = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return a[..., :3], m


def _ink_mask(rgb, mask, width: int = 3):
    """Drawn outlines and their soft edges: greyish, darkish pixels in thin strokes. Big dark
    shapes (eyes, a black coat) survive because an opening keeps anything wider than a stroke."""
    import numpy as np
    from smooth_lib import dilate, erode

    lum = rgb @ np.array([0.299, 0.587, 0.114])
    sat = (rgb.max(-1) - rgb.min(-1)) / np.maximum(rgb.max(-1), 1e-6)
    d = (((sat < 0.28) & (lum < 0.62)) | (lum < 0.2)) & mask
    core = d
    for _ in range(width):
        core = erode(core)
    for _ in range(width):
        core = dilate(core)
    ink = d & ~core
    # the outline colour, learned from the drawing's own outer edge (it is all line), catches
    # the wide line rings around eyes and lenses that the thin-stroke test keeps
    band = mask & ~erode(erode(erode(mask)))
    if band.sum() > 50:
        bl = lum[band]
        edge = rgb[band][bl <= np.median(bl)]
        ink_rgb = np.median(edge, 0)
        near = (np.linalg.norm(rgb - ink_rgb, axis=-1) < 0.16) & (sat < 0.3)
        ink |= near & mask
    return dilate(ink) & mask


def _hex6(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _kmeans(X, k: int, iters: int = 25, seed: int = 0, merge: float = 0.12):
    import numpy as np

    rng = np.random.default_rng(seed)
    X = X[rng.permutation(len(X))[:60000]]
    C = [X[rng.integers(len(X))]]
    for _ in range(1, k):  # k-means++ start, fixed seed: same palette every run
        d = np.min(((X[:, None] - np.array(C)[None]) ** 2).sum(-1), 1)
        C.append(X[rng.choice(len(X), p=d / d.sum())])
    C = np.array(C)
    for _ in range(iters):
        lab = np.argmin(((X[:, None] - C[None]) ** 2).sum(-1), 1)
        for j in range(k):
            if (lab == j).any():
                C[j] = X[lab == j].mean(0)
    counts = np.bincount(lab, minlength=k)
    keep = counts > len(X) * 0.002
    C, counts = C[keep], counts[keep]
    # shade variants of one colour (the drawing's rim light, a darker fold) become one flat colour:
    # merge any two entries closer than `merge`, keeping the more common one
    while len(C) > 1:
        d = np.sqrt(((C[:, None] - C[None]) ** 2).sum(-1)) + np.eye(len(C)) * 9
        i, j = np.unravel_index(d.argmin(), d.shape)
        if d[i, j] >= merge:
            break
        lo_, hi_ = (i, j) if counts[i] < counts[j] else (j, i)
        counts[hi_] += counts[lo_]
        C, counts = np.delete(C, lo_, 0), np.delete(counts, lo_)
    return C


def cmd_paint(a) -> int:
    """surface.npz + the cut views -> texture.png: the sheet painted onto the cleaned mesh."""
    import numpy as np
    from PIL import Image

    sys.path.insert(0, str(HERE))
    from smooth_lib import VIEWS, depth, dilate, erode, raster, view_xy

    t0 = time.time()
    views = Path(a.views)
    S = np.load(a.surface)
    P, T, UV, N = S["P"], S["T"], S["UV"], S["N"]
    PID = S["PID"] if "PID" in S.files else np.full(len(T), -1)
    PCOL = S["PCOL"] if "PCOL" in S.files else np.zeros((0, 3))
    mps = float(S["MPS"]) if "MPS" in S.files else 0.28
    spec = json.loads(Path(a.parts).read_text()) if a.parts else {}
    lo, hi = P.min(0), P.max(0)
    hgt = hi[2] - lo[2]
    R = a.size * a.supersample  # paint big, then shrink: colour edges come out smooth, not stair-stepped
    # 1. every texel: its 3D point and normal (raster the UV triangles)
    UVp = UV.reshape(-1, 2) * [R, R]
    UVp[:, 1] = R - UVp[:, 1]
    tri = np.arange(len(T) * 3).reshape(-1, 3)
    zb, fid, bary = raster(UVp, np.zeros(len(UVp)), tri, R, R)
    has = fid >= 0
    f = fid[has]
    b = bary[has]
    pos = (P[T[f]] * b[..., None]).sum(1)
    nrm = (N[f] * b[..., None]).sum(1)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    tpid = PID[f]
    pm = tpid >= 0  # texels on rebuilt parts: they get their own flat colour at the end
    # 2. every view: depth buffer of the mesh, then sample the sheet where the texel is visible
    best_w = np.zeros(len(pos))
    acc = np.zeros((len(pos), 3))
    wsum = np.zeros(len(pos))
    seen_by = {}
    refs = {}
    for v in ("front", "side", "back"):
        if (views / f"{v}.png").exists():
            refs[v] = _load_ref(views, v)
    if a.mirror_side and "side" in refs:
        refs["rside"] = refs["side"]
    pal_px = []
    per_view = []
    for v, (rgb, mask) in refs.items():
        H, W = mask.shape
        ink = _ink_mask(rgb, mask) if a.drop_ink else np.zeros_like(mask)
        inner = mask
        for _ in range(a.edge):  # the drawing's soft rim is half background: never sample it
            inner = erode(inner)
        good = inner & ~dilate(ink)
        if v != "rside":  # palette from clean interior colour only, away from every line
            pal_px.append(rgb[inner & ~dilate(dilate(ink))])
        # paint over every line and the soft rim in the drawing itself, from the nearest clean
        # pixel: each colour zone grows to meet its neighbour halfway, so lenses stay round and
        # no grey line ever reaches the model
        if good.any():
            from scipy.ndimage import distance_transform_edt

            _, (iy, ix) = distance_transform_edt(~good, return_indices=True)
            rgb = rgb[iy, ix]
        ink = np.zeros_like(mask)
        zv, _, _ = raster(view_xy(P, v, lo, hi, W, H), depth(P, v), T, W, H)
        xy = view_xy(pos, v, lo, hi, W, H)
        xi = np.clip(xy[:, 0].astype(int), 0, W - 1)
        yi = np.clip(xy[:, 1].astype(int), 0, H - 1)
        facing = nrm @ VIEWS[v][3]
        vis = (facing > a.min_facing) & (depth(pos, v) <= zv[yi, xi] + a.depth_tol * hgt)
        ok = vis & mask[yi, xi] & ~ink[yi, xi]
        # side drawings show faces and details edge-on and thin, so front and back lead
        w = np.where(ok, facing ** a.sharp, 0) * (a.side_weight if v in ("side", "rside") else 1.0)
        per_view.append((v, w, rgb[yi, xi], np.where(w > 0, facing, 0)))
        seen_by[v] = int(ok.sum())
    # where front or back sees a texel well enough, the side drawings do not get a say: they
    # smear details like lenses around the bumps they sit on
    fb = np.zeros(len(pos))
    for v, w, c, fc in per_view:
        if v in ("front", "back"):
            fb = np.maximum(fb, fc)
    for v, w, c, fc in per_view:
        if v in ("side", "rside"):
            w = np.where(fb > a.prio_facing, 0, w)
        acc += w[:, None] * c
        wsum += w
    seen = wsum > 1e-6
    col = np.zeros((len(pos), 3))
    col[seen] = acc[seen] / wsum[seen, None]
    # 3. texels no view sees (top of the head, under the arms): nearest painted surface, via a 3D grid
    g = a.fill_grid
    cell = np.clip(((pos - lo) / (hi - lo + 1e-9) * g).astype(int), 0, g - 1)
    flat = cell[:, 0] * g * g + cell[:, 1] * g + cell[:, 2]
    gsum = np.zeros((g ** 3, 3))
    gcnt = np.zeros(g ** 3)
    np.add.at(gsum, flat[seen], col[seen])
    np.add.at(gcnt, flat[seen], 1)
    grid = gsum.reshape(g, g, g, 3)
    cnt = gcnt.reshape(g, g, g)
    for _ in range(g):
        if (cnt[cell[~seen, 0], cell[~seen, 1], cell[~seen, 2]] > 0).all():
            break
        nb_s = np.zeros_like(grid)
        nb_c = np.zeros_like(cnt)
        for ax in range(3):
            for sh in (1, -1):
                nb_s += np.roll(grid, sh, ax)
                nb_c += np.roll(cnt, sh, ax)
        empty = cnt == 0
        grid[empty] = nb_s[empty]
        cnt[empty] = nb_c[empty]
    filled = grid / np.maximum(cnt, 1e-9)[..., None]
    col[~seen] = filled[cell[~seen, 0], cell[~seen, 1], cell[~seen, 2]]
    # 4. snap to the sheet's palette: flat, clean colour zones instead of blended mush
    palette = None
    if a.colors > 0 and pal_px:
        palette = _kmeans(np.concatenate(pal_px), a.colors, merge=a.merge)
        lab = np.argmin(((col[:, None] - palette[None]) ** 2).sum(-1), 1)
        # smooth the colour zones over the surface itself (in 3D, so across UV seams too): each
        # texel takes the main colour of the surface within --zone-radius of it. Where the three
        # drawings disagree about an edge (a hem, a cuff) this gives one clean line, not a tear
        if a.zone_blur > 0:
            # smooth the colour zones over the surface itself (in 3D, so across UV seams and across
            # the joins between drawings): blur each colour's coverage in a 3D grid and take the
            # strongest at every texel. Torn, toothed edges between zones become clean curves;
            # small features (eyes, lenses) keep the shape the drawing gave them
            from scipy.ndimage import gaussian_filter, map_coordinates

            cellsz = hgt / a.zone_grid
            gi = ((pos - lo) / cellsz).astype(int)
            dims = gi.max(0) + 1
            flat = np.ravel_multi_index(gi.T, dims)
            sig = a.zone_blur * hgt / cellsz
            coords = ((pos - lo) / cellsz - 0.5).T
            k = len(palette)
            big_s = np.zeros((len(pos), k), np.float32)
            small_s = np.zeros((len(pos), k), np.float32)
            for c in range(k):
                g = np.bincount(flat[(lab == c) & ~pm], minlength=int(np.prod(dims))).reshape(dims).astype(np.float32)
                big_s[:, c] = map_coordinates(gaussian_filter(g, sig), coords, order=1, mode="nearest")
                small_s[:, c] = map_coordinates(gaussian_filter(g, sig / 2.5), coords, order=1, mode="nearest")
            share = np.bincount(lab, minlength=k) / len(lab)
            small_col = share < a.zone_keep
            lab = big_s.argmax(1)
            fine = small_s.argmax(1)  # small features get a lighter blur of their own, laid on top
            lab = np.where(small_col[fine], fine, lab)
        # repaint rules: a colour the generator's wrong part left on the body (the melted pouch's
        # brown, a speck between the boots) takes the nearest other colour on the surface
        rules = spec.get("repaint", [])
        if rules:
            from scipy.spatial import cKDTree

            for r in rules:
                b = np.array(r["box"], float) * mps
                c = int(np.argmin(((palette - np.array(_hex6(r["color"]))) ** 2).sum(1)))
                inb = (pos >= b[:3]).all(1) & (pos <= b[3:]).all(1)
                bad = inb & (lab == c) & ~pm
                donor = ~pm & (lab != c) & ~inb
                if r.get("to"):  # only take this colour (the hip, not the hand next to it)
                    donor &= lab == int(np.argmin(((palette - np.array(_hex6(r["to"]))) ** 2).sum(1)))
                if bad.any() and donor.any():
                    _, j = cKDTree(pos[donor]).query(pos[bad])
                    lab[bad] = lab[donor][j]
        col = palette[lab]
    # 5. clean specks and ragged edges: a mode filter on the palette labels, inside the islands
    img = np.zeros((R, R, 3))
    if palette is not None:
        L = np.full((R, R), -1)
        L[has] = lab
        k = len(palette)
        from scipy.ndimage import uniform_filter

        size = 2 * a.despeckle_radius + 1
        for _ in range(a.despeckle):  # mode filter: each texel takes its neighbourhood's main colour
            votes = np.stack([uniform_filter((L == c).astype(np.float32), size, mode="constant") for c in range(k)])
            own = np.take_along_axis(votes, np.maximum(L, 0)[None], 0)[0]
            win = votes.argmax(0)
            L = np.where(has & (votes.max(0) > own + 1e-6), win, L)
        img[has] = palette[L[has]]
    else:
        img[has] = col
    hy, hx = np.nonzero(has)
    # stripes: thin lines the ink removal took away, like belt lines, drawn back at set heights
    for st in spec.get("stripes", []):
        z0, z1 = (v * mps for v in st["z"])
        sel = ~pm & (pos[:, 2] >= z0) & (pos[:, 2] <= z1) & (np.abs(pos[:, 0]) <= st.get("max_x", 99) * mps)
        if palette is not None and st.get("on"):
            c = int(np.argmin(((palette - np.array(_hex6(st["on"]))) ** 2).sum(1)))
            sel &= L[hy, hx] == c
        img[hy[sel], hx[sel]] = _hex6(st["color"])
    if pm.any():  # rebuilt parts: one flat colour each, exactly as the parts file gives it
        img[hy[pm], hx[pm]] = PCOL[tpid[pm]]
    # 6. pad every island outward with its own edge colour so seams never show the background
    from scipy.ndimage import distance_transform_edt

    dist, (iy, ix) = distance_transform_edt(~has, return_indices=True)
    near = (~has) & (dist <= a.pad)
    img[near] = img[iy[near], ix[near]]
    out = Path(a.out)
    im = Image.fromarray((np.clip(img, 0, 1) * 255).round().astype(np.uint8))
    if a.supersample > 1:
        im = im.resize((a.size, a.size), Image.BOX)
    im.save(out)
    rep = {"pass": True, "texture": str(out), "size": a.size, "supersample": a.supersample, "texels": int(has.sum()),
           "seen_pct": round(100 * float(seen.mean()), 1), "seen_by": seen_by,
           "palette": [("#%02x%02x%02x" % tuple((c * 255).round().astype(int))) for c in palette] if palette is not None else None,
           "seconds": round(time.time() - t0, 1)}
    out.with_name("paint.json").write_text(json.dumps(rep, indent=1))
    print("SMOOTH_PAINT " + json.dumps(rep))
    return 0


def cmd_sheet(a) -> int:
    """Grading images: raw_vs_final.png, plus the voxel route's turntable sheet and view compare."""
    from PIL import Image, ImageDraw

    d = Path(a.renders)
    rc = _vf().main(["sheet", str(d), "--front", str(Path(a.views) / "front.png")])
    rows = []
    info = json.loads((d / "render.json").read_text()) if (d / "render.json").exists() else {}
    for tag, label in (("raw", f"raw Hunyuan3D ({info.get('raw_tris', '?'):,} triangles, untextured)"
                        if isinstance(info.get("raw_tris"), int) else "raw Hunyuan3D"),
                       ("final", f"cleaned ({info.get('final_tris', '?'):,} triangles)"
                        if isinstance(info.get("final_tris"), int) else "cleaned")):
        ims = [Image.open(p).convert("RGB") for p in sorted(d.glob(f"{tag}_view_*.png"))]
        if not ims:
            continue
        w, h = ims[0].size
        row = Image.new("RGB", (w * len(ims), h + 28), (255, 255, 255))
        for i, im in enumerate(ims):
            row.paste(im, (i * w, 28))
        ImageDraw.Draw(row).text((8, 8), label, fill=(40, 40, 40))
        rows.append(row)
    if len(rows) == 2:
        both = Image.new("RGB", (rows[0].width, rows[0].height + rows[1].height), (255, 255, 255))
        both.paste(rows[0], (0, 0))
        both.paste(rows[1], (0, rows[0].height))
        both.save(d / "raw_vs_final.png")
    print(json.dumps({"pass": rc == 0, "raw_vs_final": len(rows) == 2}))
    return rc


def _blender_cmd(script: Path, blender: str | None) -> list:
    import shutil

    if blender:
        return [blender, "-b", "--factory-startup", "-P", str(script), "--"]
    try:
        import bpy  # noqa: F401

        return [sys.executable, str(script)]
    except ImportError:
        pass
    if shutil.which("blender"):
        return ["blender", "-b", "--factory-startup", "-P", str(script), "--"]
    sys.exit("no Blender: install Blender 4.2+ (desktop) or `pip install bpy` (cloud), or pass --blender PATH")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def cmd_run(a) -> int:
    """raw.glb + views -> cleaned, painted, checked, rendered model and run.json."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bl = _blender_cmd(Path(__file__).resolve(), a.blender)
    chk = _blender_cmd(HERE / "smooth_check.py", a.blender)
    name = a.name
    views = Path(a.views)
    n_parts = len(json.loads(Path(a.parts).read_text()).get("parts", [])) if a.parts else 0
    steps = [
        ("clean", bl + ["clean", a.raw, "--views", str(views), "--out", str(out), "--name", name,
                        "--studs", str(a.studs), "--tris", str(a.tris), "--yaw", a.yaw,
                        "--voxel", str(a.voxel), "--smooth", str(a.smooth)] + (["--symmetry"] if a.symmetry else [])
                 + (["--parts", a.parts] if a.parts else [])),
        ("paint", [sys.executable, __file__, "paint", str(out / "surface.npz"), "--views", str(views),
                   "--out", str(out / "texture.png"), "--size", str(a.texture), "--colors", str(a.colors)]
                  + (["--parts", a.parts] if a.parts else [])),
        ("finish", bl + ["finish", str(out / f"{name}.blend"), "--texture", str(out / "texture.png"), "--out", str(out)]),
        ("check", chk + [str(out / f"{name}.fbx"), "--views", str(views), "--studs", str(a.studs),
                         "--max-tris", str(a.max_tris), "--max-pieces", str(1 + n_parts), "--out", str(out / "check.json")]),
        ("render", bl + ["render", str(out / f"{name}.blend"), "--raw", a.raw, "--out", str(out / "renders")]),
        ("sheet", [sys.executable, __file__, "sheet", str(out / "renders"), "--views", str(views)]),
    ]
    rep = {"name": name, "raw": a.raw, "settings": {k: getattr(a, k) for k in
           ("studs", "tris", "yaw", "voxel", "smooth", "symmetry", "texture", "colors", "max_tris", "parts")}, "steps": {}}
    ok = True
    for label, cmd in steps:
        t = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True)
        rep["steps"][label] = {"seconds": round(time.time() - t, 1), "exit": r.returncode}
        if r.returncode not in (0, 2) or (label == "check" and r.returncode):
            rep["steps"][label]["tail"] = (r.stdout + r.stderr)[-1500:]
            if label != "check":
                ok = False
                break
            ok = False
    if (out / "check.json").exists():
        rep["check"] = json.loads((out / "check.json").read_text())
    for f in (f"{name}.fbx", "texture.png"):
        if (out / f).exists():
            rep.setdefault("fingerprint", {})[f] = _sha(out / f)
    rep["pass"] = ok
    rep["seconds"] = round(sum(s["seconds"] for s in rep["steps"].values()), 1)
    (out / "run.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ("pass", "seconds")} | {"steps": {k: v["exit"] for k, v in rep["steps"].items()}}))
    return 0 if ok else 2


# --------------------------------------------------------------------------- Blender

def _bpy_args():
    return sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]


def _join_all(bpy):
    """Every mesh in the scene baked into one object with identity transform."""
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in meshes:
        o.data.transform(o.matrix_world)
        o.parent = None
        o.matrix_world.identity()
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.data.materials.clear()
    return o


def _verts(o):
    import numpy as np

    V = np.zeros(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("co", V)
    return V.reshape(-1, 3)


def _stats(o):
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(o.data)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    nonman = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
    tris = sum(len(f.verts) - 2 for f in bm.faces)
    bm.free()
    return {"triangles": tris, "boundary_edges": boundary, "nonmanifold_edges": nonman}


def _find_yaw(V, masks, yaw: str):
    """Turn the raw mesh so it faces -Y: try the four quarter turns, keep the one whose front
    and side silhouettes match the sheet best (the side view tells front from back)."""
    import numpy as np

    sys.path.insert(0, str(HERE))
    from smooth_lib import iou, resize_mask, splat_mask, view_xy

    scores = {}
    for deg in (0, 90, 180, 270):
        if yaw != "auto" and int(yaw) != deg:
            continue
        r = math.radians(deg)
        Rz = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
        P = V @ Rz.T
        lo, hi = P.min(0), P.max(0)
        s = 0.0
        for v in ("front", "side"):
            if v not in masks:
                continue
            H = 128
            ax = 0 if v == "front" else 1
            W = max(8, round(H * (hi[ax] - lo[ax]) / (hi[2] - lo[2])))
            mine = splat_mask(view_xy(P, v, lo, hi, W, H), W, H, grow=2)
            s += iou(mine, resize_mask(masks[v], W, H))
        scores[deg] = round(s, 3)
    best = max(scores, key=scores.get)
    return best, scores


def cmd_clean(a) -> int:
    import bpy
    import bmesh
    import numpy as np
    from mathutils import Matrix

    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(Path(a.raw).resolve()))
    o = _join_all(bpy)
    timing = {}
    tick = [time.time()]

    def lap(label):
        timing[label] = round(time.time() - tick[0], 1)
        tick[0] = time.time()
        print(f"clean: {label} {timing[label]}s", file=sys.stderr, flush=True)

    rep = {"raw": _stats(o), "timing": timing}
    # the decoder writes every triangle with its own corners: weld them into one surface first
    bm = bmesh.new()
    bm.from_mesh(o.data)
    span = float(np.ptp(_verts(o), axis=0).max())
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=span * 1e-5)
    bm.to_mesh(o.data)
    bm.free()
    rep["welded"] = _stats(o)
    lap("weld")
    masks = dict(np.load(Path(a.views) / "masks.npz"))
    yaw, scores = _find_yaw(_verts(o), masks, a.yaw)
    rep["yaw"], rep["yaw_scores"] = yaw, scores
    R = Matrix.Rotation(math.radians(yaw), 4, "Z")
    o.data.transform(R)
    lap("turn")
    # floaters: small loose pieces far from anything (not a real separate part like a hat)
    V = _verts(o)
    faces = [tuple(p.vertices) for p in o.data.polygons]
    parent = list(range(len(V)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for f in faces:
        r0 = find(f[0])
        for v in f[1:]:
            r = find(v)
            if r != r0:
                parent[r] = r0
    root = np.array([find(i) for i in range(len(V))])
    face_root = np.array([root[f[0]] for f in faces])
    labels, counts = np.unique(face_root, return_counts=True)
    hgt = float(np.ptp(V[:, 2]))
    total = len(faces)
    drop_labels, dropped = set(), []
    for lab, n in zip(labels, counts):
        pv = V[root == lab]
        diag = float(np.linalg.norm(pv.max(0) - pv.min(0)))
        if n < a.min_part * total and diag < 0.08 * hgt:
            drop_labels.add(lab)
            dropped.append({"faces": int(n), "size_pct": round(100 * diag / hgt, 1)})
    rep["pieces"] = int(len(labels))
    rep["floaters_removed"] = dropped
    if drop_labels:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        kill = [bm.faces[i] for i, r in enumerate(face_root) if r in drop_labels]
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
    lap("floaters")
    # holes: cap every open border so the rebuild sees a closed surface
    bm = bmesh.new()
    bm.from_mesh(o.data)
    before = sum(1 for e in bm.edges if e.is_boundary)
    res = bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    rep["holes_filled"] = len(res["faces"])
    rep["open_edges_before"] = before
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    # rebuild: one watertight surface at an even resolution, then smooth the decoder's lumps away
    lap("holes")
    hgt = float(np.ptp(_verts(o)[:, 2]))
    rm = o.modifiers.new("rebuild", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = hgt * a.voxel
    rm.adaptivity = 0.0
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier="rebuild")
    if a.symmetry:  # left and right made to match, from whichever side the sheet's front matches better
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.symmetrize(direction="NEGATIVE_X")
        bpy.ops.object.mode_set(mode="OBJECT")
    if a.smooth:
        sm = o.modifiers.new("smooth", "LAPLACIANSMOOTH")
        sm.iterations = a.smooth
        sm.lambda_factor = 0.6
        sm.use_volume_preserve = True
        bpy.ops.object.modifier_apply(modifier="smooth")
    rep["rebuilt_tris"] = _stats(o)["triangles"]
    lap("rebuild")
    for _ in range(3):  # decimate to the budget (collapse keeps the silhouette, gives triangles)
        n = _stats(o)["triangles"]
        if n <= a.tris:
            break
        dm = o.modifiers.new("budget", "DECIMATE")
        dm.decimate_type = "COLLAPSE"
        dm.ratio = a.tris / n * 0.98
        dm.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier="budget")
    # the rebuild and the collapse can each leave a crumb (a lone triangle, a sliver shell): drop
    # every piece under --min-part of the faces, so the export is one clean surface
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.index_update()
    seen, crumbs = set(), []
    for f0 in bm.faces:
        if f0.index in seen:
            continue
        stack, isl = [f0], []
        seen.add(f0.index)
        while stack:
            f = stack.pop()
            isl.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        if len(isl) < a.min_part * len(bm.faces):
            crumbs.extend(isl)
    if crumbs:
        bmesh.ops.delete(bm, geom=crumbs, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(o.data)
    rep["crumbs_removed"] = len(crumbs)
    bm.free()
    lap("decimate")
    # size, ground and pivot: --studs tall, feet on z = 0, centred on x and y
    V = _verts(o)
    lo, hi = V.min(0), V.max(0)
    k = a.studs * a.meters_per_stud / (hi[2] - lo[2])
    M = Matrix.Diagonal((k, k, k, 1)) @ Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    o.data.transform(M)
    rep["raw_to_final"] = [list(r) for r in (M @ R)]
    o.name = o.data.name = a.name
    parts = {"made": [], "colors": []}
    if a.parts:
        parts = _add_parts(bpy, o, json.loads(Path(a.parts).read_text()), a.meters_per_stud)
        rep["parts"] = parts
        lap("parts")
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(a.smooth_angle))
    # UVs: angle-based islands, packed
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.006, area_weight=0.0, correct_aspect=True)
    bpy.ops.uv.pack_islands(margin=0.006, rotate=True, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    lap("uv")
    me = o.data
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    T = np.zeros(nt * 3, dtype=np.int64)
    L = np.zeros(nt * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", T)
    me.loop_triangles.foreach_get("loops", L)
    uv = np.zeros(len(me.loops) * 2)
    me.uv_layers.active.data.foreach_get("uv", uv)
    cn = np.zeros(len(me.loops) * 3)
    me.corner_normals.foreach_get("vector", cn)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pid = np.full(nt, -1, dtype=np.int64)
    if "part_id" in me.attributes:
        poly = np.zeros(nt, dtype=np.int64)
        me.loop_triangles.foreach_get("polygon_index", poly)
        pv = np.zeros(len(me.polygons), dtype=np.int64)
        me.attributes["part_id"].data.foreach_get("value", pv)
        pid = pv[poly]
    np.savez_compressed(out / "surface.npz", P=_verts(o), T=T.reshape(-1, 3),
                        UV=uv.reshape(-1, 2)[L].reshape(-1, 3, 2), N=cn.reshape(-1, 3)[L].reshape(-1, 3, 3),
                        PID=pid, PCOL=np.array([_hex(c) for c in parts["colors"]]).reshape(-1, 3),
                        MPS=np.array(a.meters_per_stud))
    rep["final"] = _stats(o)
    rep["height_m"] = round(float(_verts(o)[:, 2].max()), 4)
    rep["seconds"] = round(time.time() - t0, 1)
    bpy.ops.wm.save_as_mainfile(filepath=str((out / f"{a.name}.blend").resolve()))
    (out / "clean.json").write_text(json.dumps(rep, indent=1))
    print("SMOOTH_CLEAN " + json.dumps({k: rep[k] for k in ("raw", "final", "yaw", "holes_filled", "seconds")}))
    return 0


def _hex(h):
    h = h.lstrip("#")
    return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]


def _add_parts(bpy, o, spec, mps):
    """Touch-up: rebuild the parts the generator got wrong as clean shapes (a box pouch, lens
    discs with rims, boot blocks) and join them to the model. Each part keeps its own flat colour
    (face attribute part_id) and sits in the vertex group "parts", so paint and finish leave it
    alone. Positions are in --studs units, origin between the feet on the ground, +X the model's
    left hand (image-right in the front view), -Y the front."""
    import bmesh
    import numpy as np
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    u = mps if spec.get("unit", "studs") == "studs" else 1.0
    bm0 = bmesh.new()
    bm0.from_mesh(o.data)
    tree = BVHTree.FromBMesh(bm0)
    bm0.free()
    dirs = {"front": Vector((0, 1, 0)), "back": Vector((0, -1, 0)), "left": Vector((-1, 0, 0)),
            "right": Vector((1, 0, 0)), "top": Vector((0, 0, -1))}

    def cast(frm, a0, a1):
        d = dirs[frm]
        if frm in ("front", "back"):
            org = Vector((a0, -10 * d.y, a1))
        elif frm in ("left", "right"):
            org = Vector((-10 * d.x, a0, a1))
        else:
            org = Vector((a0, a1, 10))
        hit = tree.ray_cast(org, d, 100)
        return hit[0]

    pa = o.data.attributes.get("part_id") or o.data.attributes.new("part_id", "INT", "FACE")
    pa.data.foreach_set("value", [-1] * len(o.data.polygons))
    colors, made = [], []
    objs = []
    for i, p in enumerate(spec.get("parts", [])):
        bm = bmesh.new()
        shape = p["shape"]
        if shape == "box":
            sx, sy, sz = (s * u for s in p["size"])
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1)))
            r = p.get("round", 0) * u
            if r > 0:
                bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(r, sx / 2.05, sy / 2.05, sz / 2.05),
                                segments=p.get("segments", 3), profile=0.5, affect="EDGES", clamp_overlap=True)
        elif shape == "disc":  # a cylinder along its local +Z, front face at z = 0
            d = p["depth"] * u
            bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=p.get("segments", 32),
                                  radius1=p["radius"] * u, radius2=p["radius"] * u, depth=d,
                                  matrix=Matrix.Translation((0, 0, -d / 2)))
        elif shape == "ring":  # a torus around local Z, in the z = 0 plane
            R, rr = p["radius"] * u, p["thickness"] * u
            n, m = p.get("segments", 32), p.get("sides", 6)
            vs = [[bm.verts.new((math.cos(2 * math.pi * a / n) * (R + rr * math.cos(2 * math.pi * b / m)),
                                 math.sin(2 * math.pi * a / n) * (R + rr * math.cos(2 * math.pi * b / m)),
                                 rr * math.sin(2 * math.pi * b / m))) for b in range(m)] for a in range(n)]
            for a in range(n):
                for b in range(m):
                    bm.faces.new((vs[a][b], vs[(a + 1) % n][b], vs[(a + 1) % n][(b + 1) % m], vs[a][(b + 1) % m]))
        else:
            raise SystemExit(f"part {p.get('name', i)}: unknown shape {shape}")
        if "attach" in p:  # sit on the surface where a ray from that side hits, facing out of it
            at = p["attach"]
            frm, a0, a1 = at.get("from", "front"), at["x"] * u, at["z"] * u
            rr = at.get("spread", p.get("radius", 0.15)) * u
            ring = [cast(frm, a0 + dx, a1 + dz) for dx, dz in ((rr, 0), (-rr, 0), (0, rr), (0, -rr))]
            mid = cast(frm, a0, a1)
            if mid is None or any(h is None for h in ring):
                raise SystemExit(f"part {p.get('name', i)}: nothing to attach to at x={at['x']} z={at['z']}")
            nrm = (ring[0] - ring[1]).cross(ring[2] - ring[3]).normalized()
            if nrm.dot(dirs[frm]) > 0:
                nrm = -nrm
            centre = sum(ring, Vector()) / 4
            centre = centre + nrm * max(0.0, (mid - centre).dot(nrm)) + nrm * at.get("lift", 0) * u
            rot = nrm.to_track_quat("Z", "Y").to_matrix().to_4x4()
            M = Matrix.Translation(centre) @ rot
        else:
            M = Matrix.Translation(Vector(p["at"]) * u) @ Matrix.Rotation(math.radians(p.get("rot", 0)), 4, "Z")
        bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(p.get("name", f"part{i}"))
        bm.to_mesh(me)
        bm.free()
        po = bpy.data.objects.new(me.name, me)
        bpy.context.scene.collection.objects.link(po)
        col = p["color"]
        ci = colors.index(col) if col in colors else len(colors)
        if ci == len(colors):
            colors.append(col)
        a2 = me.attributes.new("part_id", "INT", "FACE")
        a2.data.foreach_set("value", [ci] * len(me.polygons))
        vg = po.vertex_groups.new(name="parts")
        vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
        objs.append(po)
        made.append({"name": me.name, "shape": shape, "triangles": sum(len(f.vertices) - 2 for f in me.polygons),
                     "centre_studs": [round(c / u, 3) for c in M.translation]})
    if objs:
        o.vertex_groups.new(name="parts")
        bpy.ops.object.select_all(action="DESELECT")
        for x in objs + [o]:
            x.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.join()
    return {"made": made, "colors": colors}


def _feature_smooth(o, img, paint_json: Path, a):
    """Touch-up: the small painted features (lenses, eyes, a pouch) sit on bumps the generator made
    lumpy. Smooth the surface under every small-colour zone, plus a ring around it, so each
    feature reads as one clean, soft shape instead of a crumpled one."""
    import bmesh
    import numpy as np

    if not paint_json.exists():
        return {"skipped": "no paint.json"}
    pal = np.array([[int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)] for h in json.loads(paint_json.read_text())["palette"]])
    W, H = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, 4)[..., :3]
    me = o.data
    uv = np.zeros(len(me.loops) * 2)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    lv = np.zeros(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("vertex_index", lv)
    xi = np.clip((uv[:, 0] * W).astype(int), 0, W - 1)
    yi = np.clip((uv[:, 1] * H).astype(int), 0, H - 1)  # Blender pixels start at the bottom row
    lab = np.argmin(((px[yi, xi][:, None] - pal[None]) ** 2).sum(-1), 1)
    vl = np.zeros((len(me.vertices), len(pal)))
    np.add.at(vl, (lv, lab), 1)
    vlab = vl.argmax(1)
    share = np.bincount(vlab, minlength=len(pal)) / len(vlab)
    small = share[vlab] < a.feature_share
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    sel = set(np.nonzero(small)[0].tolist())
    for _ in range(a.feature_ring):
        sel |= {n.index for i in list(sel) for e in bm.verts[i].link_edges for n in e.verts}
    bm.free()
    if "parts" in o.vertex_groups:  # rebuilt parts are already clean shapes: never melt them
        gi = o.vertex_groups["parts"].index
        sel -= {v.index for v in me.vertices if any(g.group == gi for g in v.groups)}
    vg = o.vertex_groups.new(name="features")
    vg.add(sorted(sel), 1.0, "REPLACE")
    sm = o.modifiers.new("feature_smooth", "LAPLACIANSMOOTH")
    sm.iterations = a.feature_smooth
    sm.lambda_factor = 0.5
    sm.use_volume_preserve = True
    sm.vertex_group = "features"
    import bpy

    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier="feature_smooth")
    o.vertex_groups.remove(o.vertex_groups["features"])  # re-fetch: the apply invalidates `vg`
    return {"vertices": len(sel), "colours": [i for i in range(len(pal)) if share[i] < a.feature_share]}


def cmd_finish(a) -> int:
    import bpy

    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    o = next(x for x in bpy.context.scene.objects if x.type == "MESH")
    img = bpy.data.images.load(str(Path(a.texture).resolve()))
    img.pack()
    mat = bpy.data.materials.new(o.name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest" if a.closest else "Linear"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.8  # satin, no foil: Roblox lighting does the shading
    bsdf.inputs["Metallic"].default_value = 0.0
    o.data.materials.clear()
    o.data.materials.append(mat)
    rep = {"fbx": None, "texture": list(img.size)}
    if a.feature_smooth:
        rep["feature_smooth"] = _feature_smooth(o, img, Path(a.texture).with_name("paint.json"), a)
    out = Path(a.out)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    fwd = "Z" if a.flip_forward else "-Z"
    bpy.ops.export_scene.fbx(filepath=str(out / f"{o.name}.fbx"), use_selection=True, object_types={"MESH"},
                             path_mode="COPY", embed_textures=True, mesh_smooth_type="FACE",
                             axis_forward=fwd, axis_up="Y", apply_scale_options="FBX_SCALE_ALL")
    bpy.ops.export_scene.gltf(filepath=str(out / f"{o.name}.glb"), export_format="GLB", use_selection=True)
    bpy.ops.wm.obj_export(filepath=str(out / f"{o.name}.obj"), export_selected_objects=True,
                          export_materials=True, path_mode="COPY")
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(a.blend).resolve()))
    rep["fbx"] = str(out / f"{o.name}.fbx")
    print("SMOOTH_FINISH " + json.dumps(rep))
    return 0


def cmd_render(a) -> int:
    """Turntable + straight-on views of the final, and the raw mesh from the same angles."""
    import bpy
    from mathutils import Matrix, Vector

    vf = _vf()
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    sc = vf._render_setup(bpy, (a.size, a.size), a.samples)
    final = next(x for x in sc.objects if x.type == "MESH")
    info = {"final_tris": sum(len(p.vertices) - 2 for p in final.data.polygons)}
    raw = None
    if a.raw:
        clean = json.loads((Path(a.blend).parent / "clean.json").read_text())
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(Path(a.raw).resolve()))
        new = [x for x in bpy.data.objects if x not in before]
        for x in new:
            if x.type == "MESH":
                x.data.transform(x.matrix_world)
                x.matrix_world.identity()
                x.parent = None
        meshes = [x for x in new if x.type == "MESH"]
        for x in new:
            if x.type != "MESH":
                bpy.data.objects.remove(x)
        clay = bpy.data.materials.new("Clay")
        clay.use_nodes = True
        clay.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.62, 0.62, 0.64, 1)
        M = Matrix([list(r) for r in clean["raw_to_final"]])
        for x in meshes:
            x.data.transform(M)
            x.data.materials.clear()
            x.data.materials.append(clay)
            for p in x.data.polygons:
                p.use_smooth = False
        info["raw_tris"] = sum(len(p.vertices) - 2 for x in meshes for p in x.data.polygons)
        raw = meshes
    pts = [final.matrix_world @ Vector(c) for c in final.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    mid, h = (lo + hi) / 2, hi.z - lo.z
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = h * 1.25

    def shoot(path, yaw_deg, pitch_deg=12):
        yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
        d = h * 4
        cam.location = mid + Vector((d * math.sin(yaw) * math.cos(pitch), -d * math.cos(yaw) * math.cos(pitch),
                                     d * math.sin(pitch)))
        cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)

    def show(objs, on):
        for x in objs:
            x.hide_render = not on

    angles = (0, 35, 90, 180)
    if raw:
        show([final], False)
        for i, y in enumerate(angles):
            shoot(out / f"raw_view_{i}.png", y)
        show(raw, False)
        show([final], True)
    for i, y in enumerate(angles):
        shoot(out / f"final_view_{i}.png", y)
    for i in range(a.turns):
        shoot(out / f"turntable_{i:02d}.png", 360 * i / a.turns)
    shoot(out / "front_ortho.png", 0, 0)
    shoot(out / "side_ortho.png", 90, 0)
    shoot(out / "back_ortho.png", 180, 0)
    (out / "render.json").write_text(json.dumps(info))
    print("SMOOTH_RENDER " + json.dumps(info))
    return 0


# --------------------------------------------------------------------------- cli

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("views", help="cut the sheet and write the Hunyuan inputs")
    p.add_argument("sheet")
    p.add_argument("--out", required=True)
    p.add_argument("--views", default="front,side,back")
    p.add_argument("--side-faces", default="left", choices=("left", "right"))
    p.add_argument("--size", type=int, default=512)
    p.set_defaults(fn=cmd_views)
    p = sub.add_parser("generate", help="Hunyuan3D-2mv on the local ComfyUI -> raw.glb")
    p.add_argument("views")
    p.add_argument("--out", required=True)
    p.add_argument("--workflow", default=str(HERE.parent / "workflows/comfy/hunyuan3d2_mv_shape.api.json"))
    p.add_argument("--ckpt", default="hunyuan3d-dit-v2-mv.safetensors")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--steps", type=int, default=30)
    p.add_argument("--octree", type=int, default=256)
    p.add_argument("--server", default="http://127.0.0.1:8188")
    p.add_argument("--timeout", type=float, default=3600)
    p.set_defaults(fn=cmd_generate)
    p = sub.add_parser("paint", help="project the sheet onto the cleaned mesh's UVs -> texture.png")
    p.add_argument("surface")
    p.add_argument("--views", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--size", type=int, default=1024)
    p.add_argument("--colors", type=int, default=12, help="snap to this many sheet colours (0: keep blends)")
    p.add_argument("--sharp", type=float, default=12.0, help="higher: the most head-on view wins more")
    p.add_argument("--depth-tol", type=float, default=0.012)
    p.add_argument("--fill-grid", type=int, default=48)
    p.add_argument("--pad", type=int, default=8)
    p.add_argument("--edge", type=int, default=2, help="pixels of the drawing's rim never sampled")
    p.add_argument("--min-facing", type=float, default=0.1, help="ignore a view this close to edge-on")
    p.add_argument("--side-weight", type=float, default=1.0, help="trust in the side view vs front/back")
    p.add_argument("--prio-facing", type=float, default=0.4, help="front/back facing above this overrules the sides")
    p.add_argument("--supersample", type=int, default=2)
    p.add_argument("--merge", type=float, default=0.12, help="palette colours closer than this become one")
    p.add_argument("--despeckle-radius", type=int, default=2)
    p.add_argument("--zone-blur", type=float, default=0.015, help="colour-zone smoothing, fraction of height (0: off)")
    p.add_argument("--zone-grid", type=int, default=320, help="cells over the height for zone smoothing")
    p.add_argument("--zone-keep", type=float, default=0.04, help="colours under this share of the surface keep their drawn shape")
    p.add_argument("--despeckle", type=int, default=2, help="rounds of majority vote on the texture")
    p.add_argument("--no-mirror-side", dest="mirror_side", action="store_false")
    p.add_argument("--keep-ink", dest="drop_ink", action="store_false")
    p.add_argument("--parts", help="parts.json: its stripes and repaint rules are applied here")
    p.set_defaults(fn=cmd_paint)
    p = sub.add_parser("sheet", help="grading images from the renders")
    p.add_argument("renders")
    p.add_argument("--views", required=True)
    p.set_defaults(fn=cmd_sheet)
    p = sub.add_parser("run", help="clean, paint, finish, check, render, sheet")
    p.add_argument("raw")
    p.add_argument("--views", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--studs", type=float, default=5.0)
    p.add_argument("--tris", type=int, default=6000)
    p.add_argument("--max-tris", type=int, default=10000)
    p.add_argument("--yaw", default="auto")
    p.add_argument("--voxel", type=float, default=0.006)
    p.add_argument("--smooth", type=int, default=12)
    p.add_argument("--symmetry", action="store_true")
    p.add_argument("--parts", help="parts.json: touch-up shapes, stripes and repaint rules")
    p.add_argument("--texture", type=int, default=1024)
    p.add_argument("--colors", type=int, default=12)
    p.add_argument("--blender")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("clean", help="(Blender) raw.glb -> clean, budgeted, unwrapped mesh")
    p.add_argument("raw")
    p.add_argument("--views", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--studs", type=float, default=5.0)
    p.add_argument("--meters-per-stud", type=float, default=METERS_PER_STUD)
    p.add_argument("--tris", type=int, default=6000)
    p.add_argument("--yaw", default="auto", help="auto, or 0/90/180/270 to turn the raw mesh by hand")
    p.add_argument("--voxel", type=float, default=0.006, help="rebuild resolution, as a fraction of the height")
    p.add_argument("--smooth", type=int, default=12, help="smoothing passes after the rebuild")
    p.add_argument("--smooth-angle", type=float, default=40)
    p.add_argument("--min-part", type=float, default=0.01)
    p.add_argument("--symmetry", action="store_true", help="mirror the model's right half onto its left")
    p.add_argument("--parts", help="parts.json: clean shapes that replace parts the generator got wrong")
    p.set_defaults(fn=cmd_clean)
    p = sub.add_parser("finish", help="(Blender) put the texture on and export fbx/glb/obj")
    p.add_argument("blend")
    p.add_argument("--texture", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--closest", action="store_true")
    p.add_argument("--feature-smooth", type=int, default=20, help="smoothing passes under small painted features (0: off)")
    p.add_argument("--feature-share", type=float, default=0.04)
    p.add_argument("--feature-ring", type=int, default=2)
    p.add_argument("--flip-forward", action="store_true")
    p.set_defaults(fn=cmd_finish)
    p = sub.add_parser("render", help="(Blender) turntable, straight-on views, raw beside final")
    p.add_argument("blend")
    p.add_argument("--out", required=True)
    p.add_argument("--raw")
    p.add_argument("--size", type=int, default=420)
    p.add_argument("--samples", type=int, default=24)
    p.add_argument("--turns", type=int, default=8)
    p.set_defaults(fn=cmd_render)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main(_bpy_args() if "--" in sys.argv else None))
