#!/usr/bin/env python3
"""Turn a ready-made NVIDIA Kimodo clip into a bank clip: kimodo_clip.py preset.npz R15_Run [--loop] [--arm-max 72]

The presets are the .npz files in github.com/Bingeljell/image-to-3dlab (image_to_3dlab/motions), made with
Kimodo-SOMA-RP-v1.1: commercial use allowed, NVIDIA claims no ownership of outputs (NVIDIA Open Model License).
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RETARGET = ROOT / "skills/openro-quality/video-to-r6/web/retarget_r15.js"
NAMES = ["Hips","Spine1","Spine2","Chest","Neck1","Neck2","Head","HeadEnd","Jaw","LeftEye","RightEye","LeftShoulder","LeftArm","LeftForeArm","LeftHand"] \
    + ["LH%d" % i for i in range(24)] + ["RightShoulder","RightArm","RightForeArm","RightHand"] + ["RH%d" % i for i in range(24)] \
    + ["LeftLeg","LeftShin","LeftFoot","LeftToeBase","LeftToeEnd","RightLeg","RightShin","RightFoot","RightToeBase","RightToeEnd"]
I = {n: i for i, n in enumerate(NAMES)}
assert len(NAMES) == 77
PARENT = {"Spine1":"Hips","Spine2":"Spine1","Chest":"Spine2","Neck1":"Chest","Neck2":"Neck1","Head":"Neck2","LeftShoulder":"Chest","LeftArm":"LeftShoulder",
          "LeftForeArm":"LeftArm","LeftHand":"LeftForeArm","RightShoulder":"Chest","RightArm":"RightShoulder","RightForeArm":"RightArm","RightHand":"RightForeArm",
          "LeftLeg":"Hips","LeftShin":"LeftLeg","LeftFoot":"LeftShin","LeftToeBase":"LeftFoot","RightLeg":"Hips","RightShin":"RightLeg","RightFoot":"RightShin","RightToeBase":"RightFoot"}


def mats(q):
    x, y, z, w = (q[..., i] for i in range(4))
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                     2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                     2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1).reshape(*q.shape[:-1], 3, 3)


def capture(path):
    """The preset as the point frames retarget_r15.js reads."""
    z = np.load(path, allow_pickle=False)
    q = z["quats"].astype(float)[..., [1, 2, 3, 0]]  # stored wxyz
    q /= np.linalg.norm(q, axis=-1, keepdims=True)
    rot, j0, hips = mats(q), z["joints0"].astype(float), z["hips"].astype(float)
    off = {n: rot[0, I[p]].T @ (j0[I[n]] - j0[I[p]]) for n, p in PARENT.items()}  # T-pose offsets; parents listed first
    right = off["RightLeg"] - off["LeftLeg"]
    right /= np.linalg.norm(right)
    fwd = off["LeftToeBase"] * [1, 0, 1]
    fwd /= np.linalg.norm(fwd)
    frames = []
    for t in range(len(rot)):
        p = {"Hips": hips[t]}
        for n, parent in PARENT.items():
            p[n] = p[parent] + rot[t, I[parent]] @ off[n]
        pt = {s + key: p[side + bone] for side, s in (("Left", "l"), ("Right", "r")) for key, bone in
              (("Hip", "Leg"), ("Kn", "Shin"), ("An", "Foot"), ("Toe", "ToeBase"), ("Sh", "Arm"), ("El", "ForeArm"), ("Wr", "Hand"))}
        pt["headRight"] = rot[t, I["Head"]] @ right
        pt["headFwd"] = rot[t, I["Head"]] @ (fwd - np.array([0, 0.27, 0]))  # the nose sits below the ears
        out = {k: [round(float(x), 5) for x in v] for k, v in pt.items()}
        out["rootImg"] = {k: [out[k][0], out[k][1], 0] for k in ("lAn", "rAn", "lHip", "rHip")}  # for jumps
        frames.append(out)
    return {"fps": float(z["fps"]), "clean": True, "frames": frames}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("preset", type=Path)
    ap.add_argument("clip")
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--arm-max", type=float)
    ap.add_argument("--out", type=Path, default=ROOT / "assets/r15_anims/mocap")
    args = ap.parse_args()
    js = ('import fs from "fs"; import { captureToR15 } from "%s";'
          'console.log(JSON.stringify(captureToR15(JSON.parse(fs.readFileSync(0)), { loop: %s })));'
          % (RETARGET.as_uri(), str(args.loop).lower()))
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "r.mjs"
        script.write_text(js)
        run = subprocess.run(["node", str(script)], input=json.dumps(capture(args.preset)), capture_output=True,
                             text=True, check=True, timeout=120)
    anim = json.loads(run.stdout)
    r = lambda x: round(x, 4)
    data = {"source": "NVIDIA Kimodo preset " + args.preset.stem, "fps": anim["fps"], "duration": anim["duration"],
            **({"arm_max": args.arm_max} if args.arm_max else {}),
            "heights": [r(h) for h in anim["heights"]],
            "poses": [{j: [r(v) for v in quat] for j, quat in pose.items()} for pose in anim["poses"]]}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.clip}.json").write_text(json.dumps(data, separators=(",", ":")))
    print(f"{args.clip}: {args.preset.stem}, {anim['duration']:.2f}s")


if __name__ == "__main__":
    main()
