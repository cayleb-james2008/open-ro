#!/usr/bin/env python3
"""Airtight Roblox-block hands (owner 2026-12-12): single-colour box, straight edges,
sized to the hand's main silhouette run (not the arm bbox, not the skirt-edge strip).
Band arm voxels outside the box and strip voxels below it are relabelled Torso
with nearest-torso colours. Usage: handbox.py MODEL [--out OUT] [--hand-frac 0.075]
Exits 3 if any arm voxel remains below the box in its footprint, outside the box
in the band, or any non-skin face remains inside the box."""
import json, sys
import numpy as np
from pathlib import Path
from scipy.spatial import cKDTree

def runs_of(xs):
    runs = []
    for x in sorted(xs):
        if runs and x == runs[-1][1]+1: runs[-1][1] = x
        else: runs.append([x, x])
    return runs

def main():
    mp = Path(sys.argv[1]); outp = mp; hand_frac = 0.075
    args = sys.argv[2:]
    if "--out" in args: outp = Path(args[args.index("--out")+1])
    if "--hand-frac" in args: hand_frac = float(args[args.index("--hand-frac")+1])
    m = json.load(open(mp)); pal = [list(c) for c in m["palette"]]
    W,D,H = m["size"]; tx0, tx1 = m["parts"]["torso_x"]
    def nearest(rgb):
        d=[sum((a-b)**2 for a,b in zip(c,rgb)) for c in pal]; return int(np.argmin(d))
    skin = nearest([253,196,151])
    vox = {(v[0],v[1],v[2]): list(v) for v in m["voxels"]}
    hand_h = max(4, round(hand_frac*H))
    report = {"skin_rgb": pal[skin], "hands": {}}
    for part, side in (("RightArm","L"), ("LeftArm","R")):
        arm = {k:v for k,v in vox.items() if v[3]==part}
        if not arm: continue
        def touches_torso(run):
            a,b = run
            return (side=="L" and b >= tx0-3) or (side=="R" and a <= tx1+2)
        # main run per z: widest run not touching torso edge; merged rows fall back to widest run (flagged)
        main_runs = {}; main_cand = {}
        for z in range(H):
            xs = sorted({x for (x,y,zz) in arm if zz==z})
            if not xs: continue
            rs = runs_of(xs)
            cand = [r for r in rs if not touches_torso(r)]
            main_runs[z] = max(cand, key=lambda r: r[1]-r[0]) if cand else max(rs, key=lambda r: r[1]-r[0])
            main_cand[z] = bool(cand)
        full = [z for z,r in main_runs.items() if main_cand[z] and r[1]-r[0]+1 >= int(0.05*W)]
        if not full:
            full = [z for z,r in main_runs.items() if r[1]-r[0]+1 >= int(0.05*W)]
        zb = min(full) if full else min(main_runs)
        # extend zb down through fingertip rows (candidate main runs overlapping the main x-range)
        while zb-1 in main_runs and main_cand.get(zb-1):
            r0 = main_runs[zb]; r1 = main_runs[zb-1]
            if r1[1] < r0[0]-3 or r1[0] > r0[1]+3: break
            zb -= 1
        zt = zb + hand_h - 1
        # box x from main runs in the bottom rows of the band (separation clearest there)
        band_main = [main_runs[z] for z in range(zb, min(zt, zb+6)+1) if z in main_runs]
        x0 = min(r[0] for r in band_main); x1 = max(r[1] for r in band_main)
        band_main_vox = [v for v in arm.values() if zb<=v[2]<=zt and x0<=v[0]<=x1]
        y0 = min(v[1] for v in band_main_vox); y1 = max(v[1] for v in band_main_vox)
        # relabel arm voxels in band outside box + below box -> Torso (nearest torso colours)
        removed = [k for k,v in list(vox.items()) if v[3]==part and ((zb<=k[2]<=zt and not (x0<=k[0]<=x1 and y0<=k[1]<=y1)) or k[2]<zb)]
        t_pts = np.array([[v[0],v[1],v[2]] for v in vox.values() if v[3]=="Torso"])
        if len(t_pts):
            tree = cKDTree(t_pts); tmap = {(v[0],v[1],v[2]): v for v in vox.values() if v[3]=="Torso"}
            for k in removed:
                _, idx = tree.query(k); src = tmap[tuple(t_pts[idx].tolist())]
                vox[k][3] = "Torso"; vox[k][4:] = list(src[4:])
        overwritten = {}; added = 0
        for x in range(x0,x1+1):
            for y in range(y0,y1+1):
                for z in range(zb,zt+1):
                    cur = vox.get((x,y,z))
                    if cur is None:
                        vox[(x,y,z)] = [x,y,z,part]+[skin]*6; added += 1
                    else:
                        overwritten[cur[3]] = overwritten.get(cur[3],0)+1
                        cur[3]=part; cur[4:]=[skin]*6
        missed_below = [k for k,v in vox.items() if v[3]==part and k[2]<zb and x0<=k[0]<=x1 and y0<=k[1]<=y1]
        missed_band = [k for k,v in vox.items() if v[3]==part and zb<=k[2]<=zt and not (x0<=k[0]<=x1 and y0<=k[1]<=y1)]
        nonskin = sum(1 for (x,y,z),v in vox.items() if x0<=x<=x1 and y0<=y<=y1 and zb<=z<=zt and v[4:]!=[skin]*6)
        info = {"box_xyz":[x0,x1,y0,y1,zb,zt], "box_dims":[x1-x0+1,y1-y0+1,zt-zb+1],
                "added_cells": added, "overwritten_by_part": overwritten,
                "relabelled_torso": len(removed),
                "missed_below": len(missed_below), "missed_in_band_outside_box": len(missed_band),
                "non_skin_faces_in_box": int(nonskin)}
        report["hands"][part] = info; print(part, json.dumps(info))
    ok = all(h["missed_below"]==0 and h["missed_in_band_outside_box"]==0 and h["non_skin_faces_in_box"]==0 for h in report["hands"].values())
    m["voxels"] = list(vox.values()); outp.write_text(json.dumps(m))
    (outp.parent/"handbox-log.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({"pass": ok, "voxels": len(m["voxels"])}))
    return 0 if ok else 3

if __name__=="__main__":
    sys.exit(main())