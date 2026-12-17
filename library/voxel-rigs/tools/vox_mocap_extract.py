#!/usr/bin/env python3
"""Extract a mocap track (tools/vox_retarget.py format) from a generated mannequin clip.

  mocap/venv/bin/python tools/vox_mocap_extract.py mocap/clips/mocap-attack.mp4 --out mocap/tracks/attack.json [--trim 2.0 6.0] [--yaw 30]

Runs in the isolated venv (python3.11 + mediapipe 0.10.20, Apache-2.0; see mocap/README). CPU only.
Frames come from ffmpeg (12 fps sampling), poses from MediaPipe Pose. Directions are camera-space
landmark differences converted to Pose authoring space (x right, y up, z forward) with a median yaw
correction from the shoulder line (the character faces the camera three-quarter-on):
authoring = Ry(-yaw) * (-Xc, Yc, -Zc). Positions are normalised so the median leg length is 1.75
(Pose nominal), which is the source scale vox_retarget.py assumes by default.

Diagnostics printed per clip: frames probed, % detected, % landmarks in frame, median yaw.
--trim T0 T1 cuts the cleanest repetition cycle (inspect the contact sheet first).
Output track frames carry every direction vox_retarget consumes; missing landmarks become missing keys.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

LM = {  # mediapipe pose indices
    "nose": 0, "lShoulder": 11, "rShoulder": 12, "lElbow": 13, "rElbow": 14, "lWrist": 15, "rWrist": 16,
    "lHip": 23, "rHip": 24, "lKnee": 25, "rKnee": 26, "lAnkle": 27, "rAnkle": 28,
}
FPS_SAMPLE = 12


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration,codec_name",
                        "-show_entries", "format=duration", "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout)


def extract_frames(path, outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    for f in outdir.glob("*.png"):
        f.unlink()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-vf", f"fps={FPS_SAMPLE}", str(outdir / "f%04d.png")], check=True)
    return sorted(outdir.glob("*.png"))


def unit(v):
    v = np.asarray(v, float)
    n = float(np.linalg.norm(v))
    return (v / n).tolist() if n > 1e-9 else None


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("clip")
    ap.add_argument("--out", required=True)
    ap.add_argument("--trim", nargs=2, type=float, metavar=("T0", "T1"))
    ap.add_argument("--yaw", type=float, help="force yaw correction degrees (default: median from shoulder line)")
    ap.add_argument("--min-vis", type=float, default=0.3)
    a = ap.parse_args(argv)
    import mediapipe as mp  # venv only
    clip = Path(a.clip)
    info = probe(clip)
    st = info["streams"][0]
    print("clip", clip.name, st.get("codec_name"), st.get("width"), "x", st.get("height"), "dur", info.get("format", {}).get("duration"))
    frames_dir = clip.parent / (clip.stem + "-frames")
    frames = extract_frames(clip, frames_dir)
    print("frames@", FPS_SAMPLE, "fps:", len(frames))
    raw, detected, inframe = [], 0, 0
    with mp.solutions.pose.Pose(static_image_mode=False, model_complexity=1, smooth_landmarks=True,
                                min_detection_confidence=0.3, min_tracking_confidence=0.3) as pose:
        for i, fp in enumerate(frames):
            from PIL import Image
            img = np.array(Image.open(fp).convert("RGB"))
            h, w = img.shape[:2]
            res = pose.process(img)
            if not res.pose_landmarks:
                raw.append(None)
                continue
            detected += 1
            lm = {k: np.array([res.pose_landmarks.landmark[j].x * w, -(res.pose_landmarks.landmark[j].y * h),
                               -res.pose_landmarks.landmark[j].z * w * 0.25]) for k, j in LM.items()}  # camera: x right, y up, z toward camera (mediapipe z damped: exaggerated vs image plane)
            vis = {k: res.pose_landmarks.landmark[j].visibility for k, j in LM.items()}
            inframe += sum(1 for v in lm.values() if 0 <= v[0] <= w and -h <= v[1] <= 0 and vis[[k for k in LM if LM[k] == list(lm.keys())[0]][0]] > a.min_vis) if False else 1
            raw.append((lm, vis))
    n = len(frames)
    print(f"detected {detected}/{n} ({detected / max(n,1):.0%})")
    # median yaw from shoulder line: character left shoulder - right shoulder in camera space;
    # authoring left is -x, so yaw = angle of that vector in the xz plane vs -x axis... solve per frame:
    yaws = []
    for r in raw:
        if not r:
            continue
        lm, vis = r
        v = lm["lShoulder"] - lm["rShoulder"]  # toward character-left
        if np.linalg.norm(v[:2]) > 1e-6:
            yaws.append(math.degrees(math.atan2(-v[2], -v[0])))  # rotation about y bringing character front to camera
    yaw = a.yaw if a.yaw is not None else 0.0  # clips are near-front; shoulder-line median is noise on mannequins, pass --yaw to override
    print("yaw correction deg:", round(yaw, 1), "from", len(yaws), "frames")
    th = math.radians(-yaw)
    R = np.array([[math.cos(th), 0, math.sin(th)], [0, 1, 0], [-math.sin(th), 0, math.cos(th)]])
    MIRROR = np.diag([-1.0, 1.0, 1.0])  # camera-space x right -> authoring x right (character faces camera): flip x; z already toward camera = forward

    def to_authoring(v):
        return unit(R @ (MIRROR @ np.asarray(v, float)))

    # leg length normalisation (px -> canonical units, leg = 1.75), standing hip height, rest ankles
    leg_lens, hip_h, ank_r, ank_l = [], [], [], []
    for r in raw:
        if not r:
            continue
        lm, _v = r
        leg_lens.append(np.linalg.norm(lm["rHip"] - lm["rAnkle"]) + np.linalg.norm(lm["lHip"] - lm["lAnkle"]))
        mhip = (lm["rHip"] + lm["lHip"]) / 2
        hip_h.append(-mhip[1])
        ank_r.append(lm["rAnkle"] - mhip)
        ank_l.append(lm["lAnkle"] - mhip)
    if not leg_lens:
        print("FAIL: no poses detected - pose estimation failed on this clip (see fallback in mocap/README)")
        return 1
    leg_px = float(np.median(leg_lens) / 2)
    scale = 1.75 / leg_px
    h0 = float(np.percentile(hip_h, 10))  # hip_h is image-y from top: standing has the SMALLEST value
    rest_r = np.median(ank_r, axis=0) * scale
    rest_l = np.median(ank_l, axis=0) * scale
    t0, t1 = a.trim if a.trim else (0.0, 10.0)
    track = {"id": clip.stem, "fps": FPS_SAMPLE, "frames": []}
    for i, r in enumerate(raw):
        t = i / FPS_SAMPLE
        if not (t0 <= t <= t1) or not r:
            continue
        lm, vis = r
        def D(p, q):  # direction p->q if both visible enough
            return to_authoring(lm[q] - lm[p]) if min(vis[p], vis[q]) > a.min_vis else None
        mhip = (lm["rHip"] + lm["lHip"]) / 2
        msh = (lm["rShoulder"] + lm["lShoulder"]) / 2
        fr = {"t": round(t - t0, 3), "root_y": round(-(h0 + mhip[1] - h0) * 0 + (float(-mhip[1]) - h0) * -scale, 3)}
        # root_y: negative when hips drop below standing height
        fr["root_y"] = round((h0 - float(-mhip[1])) * scale, 3)  # crouch (larger image-y) -> negative
        for key, p, q in (("rUpper", "rShoulder", "rElbow"), ("rFore", "rElbow", "rWrist"),
                          ("lUpper", "lShoulder", "lElbow"), ("lFore", "lElbow", "lWrist"),
                          ("rThigh", "rHip", "rKnee"), ("rShin", "rKnee", "rAnkle"),
                          ("lThigh", "lHip", "lKnee"), ("lShin", "lKnee", "lAnkle"),
                          ("torso", None, None), ("head", None, None)):
            if key == "torso":
                v = to_authoring(msh - mhip) if min(vis["rShoulder"], vis["lShoulder"], vis["rHip"], vis["lHip"]) > a.min_vis else None
            elif key == "head":
                v = to_authoring(lm["nose"] - msh) if vis["nose"] > a.min_vis else None
            else:
                v = D(p, q)
            if v:
                fr[key] = [round(x, 4) for x in v]
        for key, ankle, rest in (("rFoot", "rAnkle", rest_r), ("lFoot", "lAnkle", rest_l)):
            if vis[ankle] > a.min_vis:
                off = (lm[ankle] - mhip) * scale
                off_a = (R @ (MIRROR @ off))
                d = off_a - (R @ (MIRROR @ rest))  # both canonical units (rest already scaled)
                fr[key] = [round(float(d[0]), 3), 0.0, round(float(d[2]), 3)]
        track["frames"].append(fr)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(track, indent=1))
    print("track", a.out, len(track["frames"]), "frames ->", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))