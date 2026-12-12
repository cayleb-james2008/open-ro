#!/usr/bin/env python3
"""Agent touch-ups on the voxelized Hunyuan model (owner rules: solid block hands, no fingers).
1) Hands: fill finger gaps in the lowest arm rows, recolour hand zone to skin.
2) Neckline: recover the olive V trim on front torso faces by direct sheet pixel sampling
   (the 128px majority vote loses a 2px trim).
Writes touchup-log.json beside the model."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import voxel_forge as vf
from scipy import ndimage

mpath = Path(sys.argv[1]) if len(sys.argv)>1 else Path("model.vox.json")
VIEWS = Path(sys.argv[2]) if len(sys.argv)>2 else mpath.parent
m = json.load(open(mpath))
pal = [list(c) for c in m["palette"]]
def nearest_idx(rgb):
    d = [sum((a-b)**2 for a,b in zip(c,rgb)) for c in pal]
    return int(np.argmin(d)), min(d)**0.5
skin_idx, skin_d = nearest_idx([254,198,154])
olive_rgb = [113,104,55]
olive_idx, olive_d = nearest_idx(olive_rgb)
if olive_d > 12:
    pal.append(olive_rgb); olive_idx = len(pal)-1
print(f"skin idx={skin_idx} {pal[skin_idx]} d={skin_d:.1f}; olive idx={olive_idx} {pal[olive_idx]} d={olive_d:.1f}")

vox = {(v[0],v[1],v[2]): v for v in m["voxels"]}
log = {"skin": pal[skin_idx], "olive": pal[olive_idx], "hands": {}, "neckline_painted": 0}

# ---- 1) solid hands
for part in ("LeftArm","RightArm"):
    from collections import Counter as _C
    _rows = _C(v[2] for v in vox.values() if v[3]==part)
    _cand = [z for z in sorted(_rows) if _rows[z] >= max(8, round(30*m["size"][2]/128))]
    if not _cand:
        print(part, "no hand rows found, skipping hand recolour (handbox/parts issue upstream)")
        continue
    zmin = min(_cand)  # true hand rows (skirt-edge strays below are <10/row)
    ztop = zmin+5
    added = 0
    for z in range(zmin, ztop+1):
        ys = sorted({v[1] for v in vox.values() if v[3]==part and v[2]==z})
        for y in ys:
            xs = sorted(v[0] for v in vox.values() if v[3]==part and v[2]==z and v[1]==y)
            if not xs: continue
            for a_, b_ in zip(xs, xs[1:]):
                if 1 < b_-a_ <= 4:  # finger gaps only (<=3 empty); never bridge skirt->hand air
                    for x in range(a_+1, b_):
                        if (x,y,z) not in vox:
                            vox[(x,y,z)] = [x,y,z,part] + [skin_idx]*6; added += 1
    recol = 0
    for v in vox.values():
        if v[3]==part and v[2]<=ztop:
            v[4:] = [skin_idx]*6; recol += 1
    log["hands"][part] = {"zmin": zmin, "hand_rows": [zmin, ztop], "gap_voxels_filled": added, "recoloured_skin": recol}
    print(part, log["hands"][part])

# ---- 2) olive neckline trim on front torso faces
fr_rgb, fr_m = vf._load_view(VIEWS/"front.png")
ih, iw = fr_rgb.shape[:2]
W,D,H = m["size"]
# front surface per (x,z): min y
colmin = {}
for (x,y,z) in vox: colmin[(x,z)] = min(colmin.get((x,z), 999), y)
painted = 0
for (x,y,z), v in list(vox.items()):
    if v[3] != "Torso" or y != colmin.get((x,z)): continue
    if not (0.53*H <= z <= 0.68*H and 0.33*W <= x <= 0.67*W): continue
    px = int((x+0.5)/W*iw); py = int((1-(z+0.5)/H)*ih)
    r,g,b = [int(c) for c in fr_rgb[py,px]]
    lum = 0.299*r+0.587*g+0.114*b
    if g >= r-8 and r > b+12 and 50 < lum < 155 and r < 200:
        v[7] = olive_idx; painted += 1  # ny face = front (-Y)
log["neckline_painted"] = painted
print("neckline painted ny faces:", painted)

m["palette"] = pal
m["voxels"] = list(vox.values())
# component check (6-connected)
occ = np.zeros(tuple(m["size"]), dtype=bool)
for (x,y,z) in vox: occ[x,y,z] = True
lab, n = ndimage.label(occ)
counts = sorted(np.bincount(lab.ravel())[1:].tolist(), reverse=True)
log["components"] = {"count": int(n), "sizes_top": counts[:5], "voxels": int(occ.sum())}
print("components:", log["components"])
mpath.write_text(json.dumps(m))
(mpath.parent/"touchup-log.json").write_text(json.dumps(log, indent=1))
print(json.dumps({"pass": True, "voxels": len(m["voxels"]), "palette": len(pal)}))