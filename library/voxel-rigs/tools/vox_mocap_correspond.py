#!/usr/bin/env python3
"""Numeric correspondence check: extracted source track vs in-game (retargeted) keys, per action.

  python3 tools/vox_mocap_correspond.py --kind attack --source mocap/tracks/attack.json --action mocap/actions/attack.json
  python3 tools/vox_mocap_correspond.py --kind victory --source mocap/tracks/victory.json --action mocap/actions/victory.json

Curves (both resampled to normalised cycle time 0..1):
  attack:  punching-arm elbow bend angle (deg; 0 = fully straight extension). Arm = the side whose
           bend reaches lowest in the source (the punching arm); game side is the retargeted rArm.
  victory: arms-up angle (deg between the mean upper-arm direction and world up; 0 = overhead) and
           crouch depth (-root_y, canonical units).
Metrics per curve: Pearson correlation of the two resampled curves, peak timing offset in seconds
(argmax on the normalised axis times the source cycle duration; attack peak = minimum bend,
arms-up peak = minimum elevation, crouch peak = maximum depth), and maximum absolute joint-angle
error on the grid. PASS bars (owner round 3): correlation >= 0.80 and peak offset <= 0.15 s.
The action JSON is the sidecar written by tools/vox_retarget.py --json-out (the exact keys sent to
the game); directions there are the dirs Pose consumes, 1:1. Exit 1 unless every curve passes."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def ang(a, b):
    d = max(-1.0, min(1.0, sum(a[i] * b[i] for i in range(3))))
    return math.degrees(math.acos(d))


def resample(ts, vs, n=101):
    if not ts:
        return [0.0] * n
    t0, t1 = ts[0], ts[-1] or 1.0
    out = []
    for i in range(n):
        t = t0 + (t1 - t0) * i / (n - 1)
        j = min(range(len(ts)), key=lambda k: abs(ts[k] - t))
        if j > 0 and ts[j - 1] <= t <= ts[j] and ts[j] > ts[j - 1]:
            s = (t - ts[j - 1]) / (ts[j] - ts[j - 1])
            out.append(vs[j - 1] + (vs[j] - vs[j - 1]) * s)
        else:
            out.append(vs[j])
    return out


def pearson(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    num = sum((a[i] - ma) * (b[i] - mb) for i in range(n))
    da = math.sqrt(sum((x - ma) ** 2 for x in a))
    db = math.sqrt(sum((x - mb) ** 2 for x in b))
    return num / (da * db) if da > 1e-9 and db > 1e-9 else 0.0


def metric(name, src_t, src_v, game_t, game_v, peak, duration):
    a = resample(src_t, src_v)
    b = resample(game_t, game_v)
    corr = pearson(a, b)
    err = max(abs(a[i] - b[i]) for i in range(len(a)))
    pa = (a.index(min(a)) if peak == "min" else a.index(max(a))) / (len(a) - 1)
    pb = (b.index(min(b)) if peak == "min" else b.index(max(b))) / (len(b) - 1)
    off = abs(pa - pb) * duration
    ok = corr >= 0.8 and off <= 0.15
    return {"curve": name, "corr": round(corr, 3), "peak_offset_s": round(off, 3),
            "max_err": round(err, 2), "src_peak_t": round(pa * duration, 2),
            "game_peak_t": round(pb * duration, 2), "pass": ok}


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--kind", choices=["attack", "victory", "hurt", "reveal"], required=True)
    ap.add_argument("--source", required=True, help="extracted track JSON (trimmed cycle)")
    ap.add_argument("--action", required=True, help="retargeted keys JSON (--json-out sidecar)")
    ap.add_argument("--json-out")
    a = ap.parse_args(argv)
    src = json.loads(Path(a.source).read_text())
    act = json.loads(Path(a.action).read_text())
    sf = [f for f in src["frames"] if "rUpper" in f or "lUpper" in f]
    dur = (sf[-1]["t"] - sf[0]["t"]) if len(sf) > 1 else 1.0
    print(f"{a.kind}: source cycle {dur:.2f}s, {len(sf)} frames; game keys {len(act['keys'])}")
    rows = []
    if a.kind == "attack":
        pick = None
        for side, uk, fk in (("r", "rUpper", "rFore"), ("l", "lUpper", "lFore")):
            vals = [ang(f[uk], f[fk]) for f in sf if uk in f and fk in f]
            if vals and (pick is None or min(vals) < pick[0]):
                pick = (min(vals), side, uk, fk)
        _, side, uk, fk = pick
        st = [f["t"] for f in sf if uk in f and fk in f]
        sv = [ang(f[uk], f[fk]) for f in sf if uk in f and fk in f]
        gt, gv = [], []
        for k in act["keys"]:
            arm = k["pose"].get("rArm")
            if arm:
                gt.append(k["t"])
                gv.append(ang(arm["up"], arm["fore"]))
        rows.append(metric(f"punch extension bend ({side} arm)", st, sv, gt, gv, "min", dur))
    elif a.kind == "victory":
        def mean_up(f):
            ds = [f[k] for k in ("rUpper", "lUpper") if k in f]
            if not ds:
                return None
            m = [sum(d[i] for d in ds) / len(ds) for i in range(3)]
            n = math.sqrt(sum(x * x for x in m)) or 1.0
            return [x / n for x in m]
        st = [f["t"] for f in sf if mean_up(f)]
        sv = [ang(mean_up(f), [0, 1, 0]) for f in sf if mean_up(f)]
        gt, gv = [], []
        for k in act["keys"]:
            arm = k["pose"].get("rArm")
            if arm:
                gt.append(k["t"])
                gv.append(ang(arm["up"], [0, 1, 0]))
        rows.append(metric("arms-up angle (rUpper)", st, sv, gt, gv, "min", dur))
        st2 = [f["t"] for f in sf if "root_y" in f]
        sv2 = [-f["root_y"] for f in sf if "root_y" in f]
        gt2, gv2 = [], []
        for k in act["keys"]:
            r = k["pose"].get("root") or {}
            if "y" in r:
                gt2.append(k["t"])
                gv2.append(-r["y"])
        rows.append(metric("crouch depth (-root_y)", st2, sv2, gt2, gv2, "max", dur))
    elif a.kind == "hurt":
        # recoil: signed torso pitch (forward +, recoil back -) and arms flail up (mean elevation)
        st = [f["t"] for f in sf if "torso" in f]
        sv = [round(math.degrees(math.atan2(f["torso"][2], f["torso"][1])), 1) for f in sf if "torso" in f]
        gt, gv = [], []
        for k in act["keys"]:
            gt.append(k["t"])
            gv.append((k["pose"].get("waist") or {}).get("lean", 0))
        rows.append(metric("torso pitch (recoil)", st, sv, gt, gv, "min", dur))

        st, sv = [], []
        for f in sf:
            es = [ang(f[k], [0, 1, 0]) for k in ("rUpper", "lUpper") if k in f]
            if es:
                st.append(f["t"])
                sv.append(min(es))
        gt, gv = [], []
        for k in act["keys"]:
            es = []
            for side in ("rArm", "lArm"):
                arm = k["pose"].get(side)
                if arm:
                    es.append(ang(arm["up"], [0, 1, 0]))
            if es:
                gt.append(k["t"])
                gv.append(min(es))
        rows.append(metric("arms-up angle (flail)", st, sv, gt, gv, "min", dur))
    elif a.kind == "reveal":
        # flourish: best (lowest) arms-up elevation over both arms; step: largest foot z offset
        st, sv = [], []
        for f in sf:
            es = [ang(f[k], [0, 1, 0]) for k in ("rUpper", "lUpper") if k in f]
            if es:
                st.append(f["t"])
                sv.append(min(es))
        gt, gv = [], []
        for k in act["keys"]:
            es = []
            for side in ("rArm", "lArm"):
                arm = k["pose"].get(side)
                if arm:
                    es.append(ang(arm["up"], [0, 1, 0]))
            if es:
                gt.append(k["t"])
                gv.append(min(es))
        rows.append(metric("arms-up angle (flourish)", st, sv, gt, gv, "min", dur))
        st = [f["t"] for f in sf if "rFoot" in f or "lFoot" in f]
        sv = [max(abs(f.get("rFoot", [0, 0, 0])[2]), abs(f.get("lFoot", [0, 0, 0])[2])) for f in sf if "rFoot" in f or "lFoot" in f]
        gt, gv = [], []
        for k in act["keys"]:
            zs = []
            for side in ("rFoot", "lFoot"):
                ft = k["pose"].get(side)
                if ft:
                    zs.append(abs(ft[2]))
            if zs:
                gt.append(k["t"])
                gv.append(max(zs))
        rows.append(metric("step forward (foot z)", st, sv, gt, gv, "max", dur))
    print(f"{'curve':28} {'corr':>6} {'peakoff_s':>9} {'max_err':>8} {'src_pk':>7} {'game_pk':>7}  pass")
    for r in rows:
        print(f"{r['curve']:28} {r['corr']:>6} {r['peak_offset_s']:>9} {r['max_err']:>8} {r['src_peak_t']:>7} {r['game_peak_t']:>7}  {'YES' if r['pass'] else 'no'}")
    ok = all(r["pass"] for r in rows)
    print("PASS" if ok else "FAIL", f"(bars: corr>=0.80, peak offset<=0.15s)")
    if a.json_out:
        Path(a.json_out).write_text(json.dumps({"kind": a.kind, "duration": dur, "rows": rows, "pass": ok}, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))