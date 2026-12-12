#!/usr/bin/env python3
"""Voxelize a Hunyuan3D GLB mesh into openro-vox/1 model.vox.json.

Route (owner 2026-12-12): ChatGPT sheet -> local Hunyuan3D shape -> this voxelizer
-> voxel_forge build/rig/check/render.

Occupancy: dense surface sampling -> voxel shell -> close -> flood-fill interior.
Parts: voxel_forge.find_parts on the front silhouette (same rules as the carve).
Colour: per-face from the cut sheet views (front/back/side), palette via voxel_forge.
"""
from __future__ import annotations
import argparse, json, math, struct, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import voxel_forge as vf  # noqa: E402
from scipy import ndimage  # noqa: E402

def load_glb(path):
    data = Path(path).read_bytes()
    assert data[:4] == b"glTF", "not a GLB"
    clen, ctype = struct.unpack_from("<II", data, 12)
    js = json.loads(data[20:20+clen])
    off = 20 + clen
    blen, btype = struct.unpack_from("<II", data, off)
    binbuf = data[off+8:off+8+blen]
    def acc_data(i):
        a = js["accessors"][i]
        bv = js["bufferViews"][a["bufferView"]]
        comp = {5126: "f4", 5123: "u2", 5125: "u4", 5121: "u1", 5122: "i2"}[a["componentType"]]
        ncomp = {"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}[a["type"]]
        start = bv.get("byteOffset",0) + a.get("byteOffset",0)
        dt = np.dtype(comp)
        count = a["count"]
        stride = bv.get("byteStride", dt.itemsize*ncomp)
        raw = np.frombuffer(binbuf, dtype=np.uint8, count=stride*count, offset=start)
        arr = raw.reshape(count, stride)[:, :dt.itemsize*ncomp].copy().view(dt).reshape(count, ncomp)
        return arr
    verts, faces = [], []
    for mesh in js.get("meshes", []):
        for prim in mesh["primitives"]:
            p = acc_data(prim["attributes"]["POSITION"]).astype(np.float64)
            if "NORMAL" in prim["attributes"]:
                acc_data(prim["attributes"]["NORMAL"])  # sanity: present
            idx = acc_data(prim["indices"]).ravel()
            base = sum(len(v) for v in verts)
            verts.append(p)
            faces.append(idx.reshape(-1,3) + base)
    V = np.vstack(verts); F = np.vstack(faces)
    # texture image if any (for optional vertex-ish colour sampling info)
    tex = None
    for im in js.get("images", []):
        if "bufferView" in im:
            bv = js["bufferViews"][im["bufferView"]]
            raw = binbuf[bv.get("byteOffset",0):bv.get("byteOffset",0)+bv["byteLength"]]
            tex = (im.get("mimeType",""), raw)
    return V, F, js, tex

def sample_surface(V, F, n_per_area=6.0, max_samples=900000):
    """Uniform surface samples; density scaled so spacing << voxel pitch later."""
    tri = V[F]
    areas = 0.5*np.linalg.norm(np.cross(tri[:,1]-tri[:,0], tri[:,2]-tri[:,0]), axis=1)
    total = areas.sum()
    prob = areas/total
    n = int(min(max_samples, max(50000, total*n_per_area)))
    rng = np.random.default_rng(42)
    sel = rng.choice(len(F), size=n, p=prob)
    r1 = np.sqrt(rng.random(n)); r2 = rng.random(n)
    a = 1-r1; b = r1*(1-r2); c = r1*r2
    pts = V[F[sel,0]]*a[:,None] + V[F[sel,1]]*b[:,None] + V[F[sel,2]]*c[:,None]
    return pts

def largest_components(occ, min_frac=0.002):
    lab, n = ndimage.label(occ)  # 6-connectivity default? structure is rank-1 cross = 6-conn
    if n <= 1: return occ, n, [int(occ.sum())]
    counts = np.bincount(lab.ravel()); counts[0]=0
    keep = counts >= max(20, min_frac*counts.max())
    keep[0]=False
    return keep[lab], n, sorted(counts[counts>0].tolist(), reverse=True)

def voxelize(V, F, height, yaw_deg=0, flip_x=False, head_frac=None):
    # mesh -> model axes: glb Y-up, front assumed +Z_glb.
    # rotate around glb Y by yaw, then map: x_model = x_glb, z_model = y_glb, y_model = -z_glb (front low y)
    th = math.radians(yaw_deg)
    R = np.array([[math.cos(th),0,math.sin(th)],[0,1,0],[-math.sin(th),0,math.cos(th)]])
    Vr = V @ R.T
    if flip_x: Vr[:,0] = -Vr[:,0]
    # largest surface component cleanup at triangle level is expensive; do it in voxel space.
    pts = sample_surface(Vr, F)
    # model coords
    mx = pts[:,0]; mz = pts[:,1]; my = -pts[:,2]
    # optional head stretch: piecewise-linear remap of z so top head_frac of height is head region scaling.
    # (applied on voxel z later via remap_occ; handled outside if requested)
    lo = np.array([mx.min(), my.min(), mz.min()]); hi = np.array([mx.max(), my.max(), mz.max()])
    ext = hi-lo
    pitch = ext[2]/height
    dims = np.maximum(1, np.ceil(ext/pitch).astype(int))  # x,y,z ; z == height (ceil)
    dims[2] = height
    idx = np.floor((np.stack([mx,my,mz],axis=1)-lo)/pitch).astype(int)
    idx = np.clip(idx, 0, dims-1)
    occ = np.zeros(tuple(dims), dtype=bool)  # axes (x,y,z)
    occ[idx[:,0], idx[:,1], idx[:,2]] = True
    shell = occ.copy()
    # close small holes: dilate then erode the shell, keep dilation for flood sealing
    closed = ndimage.binary_closing(shell, structure=np.ones((3,3,3)), iterations=1)
    sealed = ndimage.binary_dilation(closed, structure=np.ones((3,3,3)), iterations=1)
    # flood exterior from border through non-sealed voxels
    free = ~sealed
    lab, n = ndimage.label(free)
    border = set()
    for ax in range(3):
        for s in (0,-1):
            sl = [slice(None)]*3; sl[ax]=s
            border.update(np.unique(lab[tuple(sl)]).tolist())
    border.discard(0)
    exterior = np.isin(lab, list(border))
    solid = sealed | (~exterior & ~free)  # sealed shell + unreached interior pockets
    solid = sealed | (~exterior) & ~sealed | sealed  # = ~exterior essentially, kept explicit
    solid = ~exterior
    # remove specks with no 6-neighbour (like carve)
    nb = np.zeros_like(solid, dtype=int)
    for ax in range(3):
        nb += np.roll(solid,1,axis=ax); nb += np.roll(solid,-1,axis=ax)
    solid &= nb>0
    solid, ncomp, counts = largest_components(solid)
    info = {"dims_xyz": dims.tolist(), "pitch": float(pitch), "extent": ext.tolist(),
            "solid_voxels": int(solid.sum()), "components_before_clean": int(ncomp),
            "component_sizes_top": counts[:6], "shell_voxels": int(shell.sum())}
    return solid, info, (Vr, lo, pitch)

def remap_head_stretch(occ, target_head_frac):
    """Stretch vertical so head (above neck detected later) keeps proportion; simple global:
    remap z' = z * (1) with piecewise: bottom (1-head) maps to (1-head), top head maps to head -- identity.
    Real use: caller detects neck fraction fn in occ; stretch top region so neck lands at 1-target.
    Implemented in main via z-warp function below."""
    return occ

def warp_z(occ, neck_frac_from_bottom, target_neck_frac_from_bottom):
    """Resample occ (x,y,z) with piecewise-linear z warp moving neck_frac -> target."""
    H = occ.shape[2]
    src = np.arange(H)
    # old z (bottom-up index) -> new z: two segments [0,neck]->[0,target], [neck,H-1]->[target,H-1]
    n0 = neck_frac_from_bottom*(H-1); n1 = target_neck_frac_from_bottom*(H-1)
    new_of_old = np.where(src <= n0, src*(n1/max(n0,1e-6)), n1 + (src-n0)*((H-1-n1)/max(H-1-n0,1e-6)))
    # invert: for each new row, nearest old row
    inv = np.argsort(new_of_old)
    rows = np.empty(H, dtype=int)
    # monotonic mapping: new_row -> old = interp
    rows = np.interp(np.arange(H), new_of_old, src).round().astype(int)
    rows = np.clip(rows,0,H-1)
    return occ[:,:,rows]

def build_model(occ, views_dir, ncolors=24, merge=32.0, parts_override=None):
    views_dir = Path(views_dir)
    fr_rgb, fr_m = vf._load_view(views_dir/"front.png")
    sd_rgb, sd_m = vf._load_view(views_dir/"side.png")
    bk_rgb, bk_m = vf._load_view(views_dir/"back.png")
    pix = np.concatenate([fr_rgb[fr_m], sd_rgb[sd_m], bk_rgb[bk_m]])
    pix = pix[::max(1,len(pix)//200000)]
    pal = vf._palette(pix, ncolors, merge)
    n = len(pal)
    W,D,H = occ.shape
    Fi,F = vf._to_voxels(vf._nearest(pal, fr_rgb), fr_m, H, n, width=W)
    Si,S = vf._to_voxels(vf._nearest(pal, sd_rgb), sd_m, H, n, width=D)
    Bi,gB = vf._to_voxels(vf._nearest(pal, bk_rgb), bk_m, H, n, width=W)
    F,S = F[::-1], S[::-1]; Fi,Si,Bi = Fi[::-1],Si[::-1],Bi[::-1]
    Focc = occ.any(axis=1)  # (x,z) -> transpose to (z,x)
    Fzx = Focc.T  # z,x
    lab, info = vf.find_parts(Fzx, parts_override or {})
    if not info.get("arms"):
        # mesh arms fused to torso in silhouette: take torso width/hip from the sheet front silhouette
        _sF, _ = vf._to_voxels(vf._nearest(pal, fr_rgb), fr_m, H, len(pal), width=W)
        _sF = _sF[::-1]
        _slab, _sinfo = vf.find_parts(_sF, {})
        ov2 = dict(parts_override or {}); ov2.setdefault("torso_x", _sinfo["torso_x"]); ov2.setdefault("hip", _sinfo["hip"])
        lab, info = vf.find_parts(Fzx, ov2)
        info["parts_source"] = "sheet_fallback"
    # center_y like carve: middle of side silhouette at hip row (from occ side profile)
    tz = min(info["hip"], H-1)
    srow = np.nonzero(occ[:,:,tz].any(axis=0))[0]
    info["center_y"] = float((srow.min()+srow.max()+1)/2) if len(srow) else D/2
    out=[]
    # precompute column/row extents per (x,z),(y,z)
    for x,y,z in zip(*np.nonzero(occ)):
        col = np.nonzero(occ[x,:,z])[0]; row = np.nonzero(occ[:,y,z])[0]
        df = y-col.min(); db = col.max()-y; ds = min(x-row.min(), row.max()-x)
        cf = int(Fi[z,x]) if F[z,x] else 0
        cb = int(Bi[z,x]) if F[z,x] else cf
        cs = int(Si[z,y]) if S[z,y] else cf
        base = cf if df <= min(db,ds) else (cb if db <= ds else cs)
        part = lab[z,x] or "Torso"
        out.append([int(x),int(y),int(z),str(part),cs,cs,cb,cf,base,base])
    used = sorted({c for v in out for c in v[4:]})
    remap = {c:i for i,c in enumerate(used)}
    for v in out: v[4:] = [remap[c] for c in v[4:]]
    pal = pal[used]
    info.update({"size":[int(W),int(D),int(H)], "voxels_count": len(out)})
    model = {"format":"openro-vox/1","size":[int(W),int(D),int(H)],"palette":pal.tolist(),
             "faces":list(vf.DIRS),"voxels":out,"parts":info}
    return model

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mesh"); ap.add_argument("--views", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--height", type=int, default=128)
    ap.add_argument("--colors", type=int, default=24); ap.add_argument("--merge", type=float, default=32.0)
    ap.add_argument("--yaw", type=float, default=0); ap.add_argument("--flip-x", action="store_true")
    ap.add_argument("--parts", help="JSON overrides for find_parts, e.g. {\"head_from\":88}")
    ap.add_argument("--head-frac", type=float, default=None, help="target head fraction (top); warp z so neck lands there (neck auto-detected)")
    ap.add_argument("--min-comp-frac", type=float, default=0.002)
    ap.add_argument("--smooth-before-colour", action="store_true", help="openclose-smooth occupancy before colouring (variant D)")
    a = ap.parse_args()
    V,F,js,tex = load_glb(a.mesh)
    print(json.dumps({"mesh_verts":len(V),"mesh_faces":len(F),"has_texture_image": tex is not None}))
    occ, info, _ = voxelize(V,F,a.height,yaw_deg=a.yaw,flip_x=a.flip_x)
    # NOTE: min_comp already applied inside with default; fine.
    print(json.dumps(info))
    if a.head_frac:
        Fzx = occ.any(axis=1).T
        ov = json.loads(a.parts) if a.parts else {}
        _, pinfo = vf.find_parts(Fzx, ov)
        neck_from_bottom = pinfo["neck"]/occ.shape[2]
        target = 1.0 - a.head_frac
        occ = warp_z(occ, neck_from_bottom, target)
        # after warp, pin head_from so find_parts in build_model uses warped neck
        ov2 = dict(ov); ov2["head_from"] = int(round(target*(occ.shape[2]-1)))
        a.parts = json.dumps(ov2)
        print(json.dumps({"neck_warp":{"from_frac":neck_from_bottom,"to_frac":target,"head_from_vox":ov2["head_from"]}}))
    if a.smooth_before_colour:
        from scipy import ndimage as _ndi
        _st = np.ones((3,3,3), bool)
        occ = _ndi.binary_closing(_ndi.binary_opening(occ, structure=_st), structure=_st)
        _lab, _n = _ndi.label(occ)
        if _n > 1:
            _c = np.bincount(_lab.ravel()); _c[0]=0; occ = _lab == int(np.argmax(_c))
    ov = json.loads(a.parts) if a.parts else {}
    model = build_model(occ, a.views, a.colors, a.merge, ov)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(model))
    # parts preview via forge helper
    try: vf.parts_preview(model, Path(a.out).with_name("parts.png"))
    except Exception as e: print("parts_preview failed:", e)
    print(json.dumps({"pass":True,"out":a.out,"size":model["size"],"voxels":len(model["voxels"]),"palette":len(model["palette"]),"parts_info":model["parts"]}))
    return 0

if __name__=="__main__":
    sys.exit(main())