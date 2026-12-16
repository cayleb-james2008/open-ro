#!/usr/bin/env python3
"""Bake 60fps IK-solved R15 KeyframeSequence JSONs into shared Luau runtime modules.

Outputs:
  assets/r15_anims/R15AnimBank.luau      -- Compact slerp-interpolated CFrame pose bank
  assets/r15_anims/KeyframeRigPlayer.luau -- Zero-upload Stepped Motor6D.Transform runtime player
  assets/r15_anims/ugc_bundles.json      -- Curated catalog of 14 public non-Roblox UGC R15 bundles
"""

import argparse
import json
import math
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_OUT = os.path.join(ROOT, "assets", "r15_anims")
MOCAP_DIR = os.path.join(ASSETS_OUT, "mocap")  # captured by video_to_r6.py --rig r15; named after the clip it replaces
DEFAULT_JSON_DIR = os.path.join(os.path.expanduser("~"), "Work", "scratch", "r15-anim-forge", "kit_root", "out")

# (clip_name, loop, priority, sample_stride_from_60fps)
CLIPS = [
    ("R15_Run", True, "Movement", 2),
    ("R15_AnimeSprint", True, "Movement", 2),
    ("R15_WalkSwagger", True, "Movement", 2),
    ("R15_Idle", True, "Idle", 4),
    ("R15_IdleFloatAura", True, "Idle", 3),
    ("R15_IdleSwordsman", True, "Idle", 4),
    ("R15_IdleChill", True, "Idle", 4),
    ("R15_AuraCharge", True, "Action", 3),
    ("R15_WeightCurl", True, "Action", 3),
    ("R15_FlightHero", True, "Action", 3),
    ("R15_VictoryFlex", False, "Action2", 2),
    ("R15_Dash", False, "Action", 2),
    ("R15_M1_4", False, "Action", 2),
    ("R15_Throw", False, "Action2", 2),
]

JOINTS = [
    "LowerTorso",
    "UpperTorso",
    "Head",
    "RightUpperArm",
    "RightLowerArm",
    "RightHand",
    "LeftUpperArm",
    "LeftLowerArm",
    "LeftHand",
    "RightUpperLeg",
    "RightLowerLeg",
    "RightFoot",
    "LeftUpperLeg",
    "LeftLowerLeg",
    "LeftFoot",
]

UGC_BUNDLES = [
    {
        "bundleId": 99448026127696,
        "name": "Anime Ninja Animation Pack",
        "creator": "Juno's Animations",
        "idle": 117322572778283,
        "walk": 107322817236908,
        "run": 116399984119263,
    },
    {
        "bundleId": 204258350688486,
        "name": "Speedster Sprinter Arms Back Run",
        "creator": "Juno's Animations",
        "idle": 70580690662624,
        "walk": 76425219349853,
        "run": 132081356921849,
    },
    {
        "bundleId": 191486663121324,
        "name": "Lotus Float - Floating Aura Meditation Levitate",
        "creator": "Dawn Animations",
        "idle": 89578527771445,
        "walk": 74836780140263,
        "run": 105357219982410,
    },
    {
        "bundleId": 395031074396741,
        "name": "Infinite Aura Animation Pack",
        "creator": "ast ugc's",
        "idle": 131398100846351,
        "walk": 75899490340753,
        "run": 81629895338122,
    },
    {
        "bundleId": 289850421021324,
        "name": "Demon Aura Flying Animation Pack",
        "creator": "ast ugc's",
        "idle": 89104981795952,
        "walk": 107391791581597,
        "run": 78267865511293,
    },
    {
        "bundleId": 256549446289250,
        "name": "Flying Super Hero (AURA)",
        "creator": "Animations Bundles UGC",
        "idle": 132064865750707,
        "walk": 83331155386749,
        "run": 84107018273295,
    },
    {
        "bundleId": 145263396374872,
        "name": "Kickboxer Shadow Fight Aura",
        "creator": "JamDev Bundles",
        "idle": 104512755875659,
        "walk": 86235143189857,
        "run": 74369674087966,
    },
    {
        "bundleId": 125021364330579,
        "name": "Ryu's Classic 1991 Fighting Animation Bundle",
        "creator": "InCharacter",
        "idle": 135148234090390,
        "walk": 85004583336821,
        "run": 131557870489659,
    },
    {
        "bundleId": 223537655061269,
        "name": "Sword Fight Animation Pack",
        "creator": "Clockset's Crazy UGC Creations",
        "idle": 113887361150575,
        "walk": 77947216902854,
        "run": 86645379792713,
    },
    {
        "bundleId": 4294795,
        "name": "adidas aura animation pack",
        "creator": "adidas",
        "idle": 73137983344853,
        "walk": 75183215343859,
        "run": 123973978164540,
    },
    {
        "bundleId": 49615035335572,
        "name": "Ready For Combat Animation Pack",
        "creator": "ScreamTime UGC",
        "idle": 75706885928508,
        "walk": 124572756170415,
        "run": 74588091775250,
    },
    {
        "bundleId": 62175492252395,
        "name": "Shadow Animation Pack ORIGINAL",
        "creator": "Jokun Emotes",
        "idle": 78827447281226,
        "walk": 127326697644990,
        "run": 71414059548623,
    },
    {
        "bundleId": 417338441028175,
        "name": "Zen Meditation Float Pack",
        "creator": "Animation Homestore",
        "idle": 134497748843612,
        "walk": 122348757273526,
        "run": 76693856067894,
    },
    {
        "bundleId": 550133665208111,
        "name": "Superman Aura Animation pack",
        "creator": "Animation Homestore",
        "idle": 137104747775317,
        "walk": 139106203907136,
        "run": 126466976086398,
    },
]


def mat3_to_quat(cf):
    """12-element Roblox CFrame list -> normalized quaternion (qx, qy, qz, qw) matching Roblox order."""
    m00, m01, m02 = cf[3], cf[4], cf[5]
    m10, m11, m12 = cf[6], cf[7], cf[8]
    m20, m21, m22 = cf[9], cf[10], cf[11]
    tr = m00 + m11 + m22
    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        qw = 0.25 * s
        qx = (m21 - m12) / s
        qy = (m02 - m20) / s
        qz = (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2.0
        qw = (m21 - m12) / s
        qx = 0.25 * s
        qy = (m01 + m10) / s
        qz = (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2.0
        qw = (m02 - m20) / s
        qx = (m01 + m10) / s
        qy = 0.25 * s
        qz = (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2.0
        qw = (m10 - m01) / s
        qx = (m02 + m20) / s
        qy = (m12 + m21) / s
        qz = 0.25 * s
    norm = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw) or 1.0
    return (qx / norm, qy / norm, qz / norm, qw / norm)


def roblox_alpha(style, direction, u):
    if style == "Linear":
        return u
    if style == "Constant":
        if direction == "In":
            return 1.0 if u > 0 else 0.0
        if direction == "Out":
            return 1.0 if u >= 1 else 0.0
        return 1.0 if u >= 0.5 else 0.0
    if style in ("CubicV2", "Cubic"):
        if style == "Cubic":
            direction = {"In": "Out", "Out": "In"}.get(direction, direction)
        if direction == "In":
            return u ** 3
        if direction == "Out":
            return 1.0 - (1.0 - u) ** 3
        return 4.0 * u ** 3 if u < 0.5 else 1.0 - (-2.0 * u + 2.0) ** 3 / 2.0
    return u


def slerp_q(qa, qb, alpha):
    ax, ay, az, aw = qa
    bx, by, bz, bw = qb
    dot = ax * bx + ay * by + az * bz + aw * bw
    if dot < 0.0:
        bx, by, bz, bw = -bx, -by, -bz, -bw
        dot = -dot
    if dot > 0.9995:
        x = ax + alpha * (bx - ax)
        y = ay + alpha * (by - ay)
        z = az + alpha * (bz - az)
        w = aw + alpha * (bw - aw)
        n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
        return (x / n, y / n, z / n, w / n)
    dot = min(1.0, max(-1.0, dot))
    theta0 = math.acos(dot)
    sin0 = math.sin(theta0)
    theta = theta0 * alpha
    s1 = math.sin(theta) / sin0
    s0 = math.cos(theta) - dot * s1
    return (s0 * ax + s1 * bx, s0 * ay + s1 * by, s0 * az + s1 * bz, s0 * aw + s1 * bw)


def sample_clip(data, stride):
    """Evaluate a fwjelaa JSON clip onto uniform timestamps (60/stride fps) across all 15 joints."""
    length = data["length"]
    fps = data["fps"]
    duration = length / float(fps)
    per_joint = {j: [] for j in JOINTS}
    for kf in data["keyframes"]:
        t = kf["time"]
        for j, pose in kf["poses"].items():
            if j in per_joint:
                cf = pose["cf"]
                per_joint[j].append((t, (cf[0], cf[1], cf[2]), mat3_to_quat(cf), pose["style"], pose["dir"]))

    sample_times = [f / float(fps) for f in range(0, length + 1, stride)]
    if abs(sample_times[-1] - duration) > 1e-4:
        sample_times.append(duration)

    frames = []
    for t in sample_times:
        frame = {}
        for j in JOINTS:
            track = per_joint[j]
            if not track:
                frame[j] = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
                continue
            if t <= track[0][0]:
                frame[j] = (track[0][1], track[0][2])
                continue
            if t >= track[-1][0]:
                frame[j] = (track[-1][1], track[-1][2])
                continue
            idx = 0
            while idx + 1 < len(track) and track[idx + 1][0] <= t:
                idx += 1
            ta, pa, qa, style, d = track[idx]
            tb, pb, qb, _, _ = track[idx + 1]
            span = max(1e-6, tb - ta)
            u = (t - ta) / span
            alpha = roblox_alpha(style, d, u)
            pos = (
                pa[0] + (pb[0] - pa[0]) * alpha,
                pa[1] + (pb[1] - pa[1]) * alpha,
                pa[2] + (pb[2] - pa[2]) * alpha,
            )
            q = slerp_q(qa, qb, alpha)
            frame[j] = (pos, q)
        frames.append((t, frame))
    return duration, frames


def fmt_num(v):
    if abs(v) < 0.0005:
        return "0"
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def euler_xyz_to_quat(rx_deg, ry_deg, rz_deg):
    rx = math.radians(rx_deg) * 0.5
    ry = math.radians(ry_deg) * 0.5
    rz = math.radians(rz_deg) * 0.5
    qx = (math.sin(rx), 0.0, 0.0, math.cos(rx))
    qy = (0.0, math.sin(ry), 0.0, math.cos(ry))
    qz = (0.0, 0.0, math.sin(rz), math.cos(rz))
    q = qmul(qmul(qx, qy), qz)
    n = math.sqrt(sum(c * c for c in q)) or 1.0
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def _turn(quat, gain):
    """The same rotation, `gain` times as far."""
    x, y, z, w = quat if quat[3] >= 0 else [-v for v in quat]
    s = math.sqrt(x * x + y * y + z * z)
    if s < 1e-9:
        return (x, y, z, w)
    half = math.atan2(s, w) * gain
    k = math.sin(half) / s
    return (x * k, y * k, z * k, math.cos(half))


def _rx_deg(quat):
    x, y, z, w = quat
    return math.degrees(math.atan2(-2 * (y * z - x * w), 1 - 2 * (x * x + y * y)))


def mocap_clip(data):
    """(duration, [(time, {joint: (pos, quat)})]) from a video capture. No arm clean-up: the video's arms are the point.

    Optional per clip: lift (studs added to the root), speed, legs (hip swing gain, for runs filmed in place),
    arm_max (degrees an upper arm may pitch; the games' specs hold locomotion to 75), pitch (degrees more lean).
    """
    frames = []
    n = len(data["poses"])
    speed, legs, arm_max = data.get("speed", 1.0), data.get("legs", 1.0), data.get("arm_max")
    # at most about 30 keys a clip (never above 15 fps): the player blends between them and the bank stays small
    for i in sorted({*range(0, n, max(2, -(-n // 30))), n - 1}):
        pose, height = data["poses"][i], data["heights"][i]
        out = {j: tuple(pose[j]) for j in JOINTS}
        if data.get("pitch"):  # extra forward lean for the whole body, in degrees
            h = -math.radians(data["pitch"]) / 2
            x, y, z, w = out["LowerTorso"]
            c, sn = math.cos(h), math.sin(h)
            out["LowerTorso"] = (c * x + sn * w, c * y - sn * z, c * z + sn * y, c * w - sn * x)
        for side in ("Right", "Left"):
            out[side + "UpperLeg"] = _turn(out[side + "UpperLeg"], legs)
            while arm_max and abs(_rx_deg(out[side + "UpperArm"])) > arm_max:
                out[side + "UpperArm"] = _turn(out[side + "UpperArm"], 0.95)
        frames.append((i / data["fps"] / speed, {
            j: ((0.0, height + data.get("lift", 0.0) if j == "LowerTorso" else 0.0, 0.0), out[j]) for j in JOINTS}))
    return data["duration"] / speed, frames


def build_weight_curl_clip():
    """Athletic upright dumbbell bicep curl: RightUpperArm pinned by side, RightLowerArm curls +10<->+112."""
    duration = 0.9
    step = 0.05
    num_frames = int(round(duration / step)) + 1
    # Key poses: (t, {joint: (pos, (rx_deg, ry_deg, rz_deg))})
    keys = [
        (0.00, {
            "LowerTorso": ((0.0, -0.025, 0.0), (-2.0, 2.0, 0.0)),
            "UpperTorso": ((0.0, 0.0, 0.0), (-2.0, -3.0, 0.0)),
            "Head": ((0.0, 0.0, 0.0), (2.0, 2.0, 0.0)),
            "RightUpperArm": ((0.0, 0.0, 0.0), (-2.0, -4.0, 6.0)),
            "RightLowerArm": ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0)),
            "RightHand": ((0.0, 0.0, 0.0), (-4.0, 0.0, 0.0)),
            "LeftUpperArm": ((0.0, 0.0, 0.0), (-6.0, 6.0, -12.0)),
            "LeftLowerArm": ((0.0, 0.0, 0.0), (16.0, 0.0, 0.0)),
            "LeftHand": ((0.0, 0.0, 0.0), (-6.0, 0.0, 0.0)),
            "RightUpperLeg": ((0.0, 0.0, 0.0), (6.0, -4.0, 6.0)),
            "RightLowerLeg": ((0.0, 0.0, 0.0), (-6.0, 0.0, 0.0)),
            "RightFoot": ((0.0, 0.0, 0.0), (2.0, 4.0, -2.0)),
            "LeftUpperLeg": ((0.0, 0.0, 0.0), (5.0, 4.0, -6.0)),
            "LeftLowerLeg": ((0.0, 0.0, 0.0), (-5.0, 0.0, 0.0)),
            "LeftFoot": ((0.0, 0.0, 0.0), (2.0, -4.0, 2.0)),
        }),
        (0.35, {
            "LowerTorso": ((0.0, -0.04, 0.0), (1.0, -2.0, 0.0)),
            "UpperTorso": ((0.0, 0.0, 0.0), (4.0, 4.0, -1.0)),
            "Head": ((0.0, 0.0, 0.0), (-1.0, -2.0, 0.0)),
            "RightUpperArm": ((0.0, 0.0, 0.0), (16.0, -4.0, 6.0)),
            "RightLowerArm": ((0.0, 0.0, 0.0), (112.0, 0.0, 0.0)),
            "RightHand": ((0.0, 0.0, 0.0), (-4.0, 0.0, 0.0)),
            "LeftUpperArm": ((0.0, 0.0, 0.0), (8.0, 8.0, -12.0)),
            "LeftLowerArm": ((0.0, 0.0, 0.0), (28.0, 0.0, 0.0)),
            "LeftHand": ((0.0, 0.0, 0.0), (-6.0, 0.0, 0.0)),
            "RightUpperLeg": ((0.0, 0.0, 0.0), (9.0, -4.0, 6.0)),
            "RightLowerLeg": ((0.0, 0.0, 0.0), (-10.0, 0.0, 0.0)),
            "RightFoot": ((0.0, 0.0, 0.0), (4.0, 4.0, -2.0)),
            "LeftUpperLeg": ((0.0, 0.0, 0.0), (8.0, 4.0, -6.0)),
            "LeftLowerLeg": ((0.0, 0.0, 0.0), (-9.0, 0.0, 0.0)),
            "LeftFoot": ((0.0, 0.0, 0.0), (3.0, -4.0, 2.0)),
        }),
        (0.50, {
            "LowerTorso": ((0.0, -0.04, 0.0), (1.0, -2.0, 0.0)),
            "UpperTorso": ((0.0, 0.0, 0.0), (4.0, 4.0, -1.0)),
            "Head": ((0.0, 0.0, 0.0), (-1.0, -2.0, 0.0)),
            "RightUpperArm": ((0.0, 0.0, 0.0), (16.0, -4.0, 6.0)),
            "RightLowerArm": ((0.0, 0.0, 0.0), (112.0, 0.0, 0.0)),
            "RightHand": ((0.0, 0.0, 0.0), (-4.0, 0.0, 0.0)),
            "LeftUpperArm": ((0.0, 0.0, 0.0), (8.0, 8.0, -12.0)),
            "LeftLowerArm": ((0.0, 0.0, 0.0), (28.0, 0.0, 0.0)),
            "LeftHand": ((0.0, 0.0, 0.0), (-6.0, 0.0, 0.0)),
            "RightUpperLeg": ((0.0, 0.0, 0.0), (9.0, -4.0, 6.0)),
            "RightLowerLeg": ((0.0, 0.0, 0.0), (-10.0, 0.0, 0.0)),
            "RightFoot": ((0.0, 0.0, 0.0), (4.0, 4.0, -2.0)),
            "LeftUpperLeg": ((0.0, 0.0, 0.0), (8.0, 4.0, -6.0)),
            "LeftLowerLeg": ((0.0, 0.0, 0.0), (-9.0, 0.0, 0.0)),
            "LeftFoot": ((0.0, 0.0, 0.0), (3.0, -4.0, 2.0)),
        }),
        (0.90, {
            "LowerTorso": ((0.0, -0.025, 0.0), (-2.0, 2.0, 0.0)),
            "UpperTorso": ((0.0, 0.0, 0.0), (-2.0, -3.0, 0.0)),
            "Head": ((0.0, 0.0, 0.0), (2.0, 2.0, 0.0)),
            "RightUpperArm": ((0.0, 0.0, 0.0), (-2.0, -4.0, 6.0)),
            "RightLowerArm": ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0)),
            "RightHand": ((0.0, 0.0, 0.0), (-4.0, 0.0, 0.0)),
            "LeftUpperArm": ((0.0, 0.0, 0.0), (-6.0, 6.0, -12.0)),
            "LeftLowerArm": ((0.0, 0.0, 0.0), (16.0, 0.0, 0.0)),
            "LeftHand": ((0.0, 0.0, 0.0), (-6.0, 0.0, 0.0)),
            "RightUpperLeg": ((0.0, 0.0, 0.0), (6.0, -4.0, 6.0)),
            "RightLowerLeg": ((0.0, 0.0, 0.0), (-6.0, 0.0, 0.0)),
            "RightFoot": ((0.0, 0.0, 0.0), (2.0, 4.0, -2.0)),
            "LeftUpperLeg": ((0.0, 0.0, 0.0), (5.0, 4.0, -6.0)),
            "LeftLowerLeg": ((0.0, 0.0, 0.0), (-5.0, 0.0, 0.0)),
            "LeftFoot": ((0.0, 0.0, 0.0), (2.0, -4.0, 2.0)),
        }),
    ]
    frames = []
    for i in range(num_frames):
        t = round(i * step, 4)
        idx = 0
        while idx + 1 < len(keys) and keys[idx + 1][0] <= t:
            idx += 1
        if idx + 1 >= len(keys):
            ta, ka = keys[-1]
            tb, kb = keys[-1]
            alpha = 0.0
        else:
            ta, ka = keys[idx]
            tb, kb = keys[idx + 1]
            u = (t - ta) / max(1e-6, tb - ta)
            alpha = roblox_alpha("CubicV2", "InOut", u)
        frame = {}
        for j in JOINTS:
            pa, ea = ka[j]
            pb, eb = kb[j]
            pos = tuple(pa[k] + (pb[k] - pa[k]) * alpha for k in range(3))
            qa = euler_xyz_to_quat(*ea)
            qb = euler_xyz_to_quat(*eb)
            frame[j] = (pos, slerp_q(qa, qb, alpha))
        frames.append((t, frame))
    return duration, frames


def apply_clean_arm_tracks(clip_name, duration, frames):
    """Replace inverted/over-head arm tracks on core locomotion & idle clips with clean anatomical ranges."""
    zero = (0.0, 0.0, 0.0)
    if clip_name not in ("R15_Run", "R15_AnimeSprint", "R15_WalkSwagger", "R15_Idle"):
        return frames
    for t, frame in frames:
        theta = 2.0 * math.pi * (t / max(1e-4, duration))
        s = math.cos(theta)
        if clip_name == "R15_Run":
            # Opposite to legs: at t=0 RightUpperLeg is forward (+40 deg), so LeftUpperArm is forward (+34)
            rua = (2.0 - 32.0 * s, -6.0 * s, 11.0)
            rla = (38.0 - 16.0 * s, 0.0, 0.0)
            lua = (2.0 + 32.0 * s, -6.0 * s, -11.0)
            lla = (38.0 + 16.0 * s, 0.0, 0.0)
            rh = (-8.0, 0.0, 0.0)
            lh = (-8.0, 0.0, 0.0)
        elif clip_name == "R15_AnimeSprint":
            # Clean trailing anime sprint behind hips: UpperArm rx [-53..-38], LowerArm [+8..+20]
            rua = (-45.5 - 7.5 * s, 12.0, 14.0)
            rla = (14.0 - 6.0 * s, 0.0, 0.0)
            lua = (-45.5 + 7.5 * s, -12.0, -14.0)
            lla = (14.0 + 6.0 * s, 0.0, 0.0)
            rh = (0.0, 0.0, 0.0)
            lh = (0.0, 0.0, 0.0)
        elif clip_name == "R15_WalkSwagger":
            # Smooth opposite-to-leg walk swing: UpperArm [-24..+24], LowerArm [+12..+36]
            rua = (-24.0 * s, 4.0, 9.0)
            rla = (24.0 - 12.0 * s, 0.0, 0.0)
            lua = (24.0 * s, -4.0, -9.0)
            lla = (24.0 + 12.0 * s, 0.0, 0.0)
            rh = (-4.0, 0.0, 0.0)
            lh = (-4.0, 0.0, 0.0)
        else:  # R15_Idle
            b = 0.5 - 0.5 * s
            rua = (6.0 + 10.0 * b, 10.0, 12.0)
            rla = (28.0 + 12.0 * b, 0.0, 0.0)
            lua = (10.0 + 10.0 * b, -10.0, -12.0)
            lla = (24.0 + 12.0 * b, 0.0, 0.0)
            rh = (-6.0, 0.0, 0.0)
            lh = (-6.0, 0.0, 0.0)
        frame["RightUpperArm"] = (zero, euler_xyz_to_quat(*rua))
        frame["RightLowerArm"] = (zero, euler_xyz_to_quat(*rla))
        frame["RightHand"] = (zero, euler_xyz_to_quat(*rh))
        frame["LeftUpperArm"] = (zero, euler_xyz_to_quat(*lua))
        frame["LeftLowerArm"] = (zero, euler_xyz_to_quat(*lla))
        frame["LeftHand"] = (zero, euler_xyz_to_quat(*lh))
    return frames


def emit_luau(json_dir):
    lines = [
        "--!nonstrict",
        "-- Generated by open-ro/scripts/r15_anim_forge.py from 60fps IK-solved R15 KeyframeSequences.",
        "-- Pre-compiles uniform resampled CFrame tables for zero-upload RunService.Stepped playback.",
        "",
        "export type AnimClip = {",
        "\tname: string,",
        "\tduration: number,",
        "\tloop: boolean,",
        "\tpriority: string,",
        "\tframes: { { [string]: CFrame } },",
        "\ttimes: { number },",
        "}",
        "",
        "local function q(qx: number, qy: number, qz: number, qw: number): CFrame",
        "\treturn CFrame.new(0, 0, 0, qx, qy, qz, qw)",
        "end",
        "",
        "local function pq(px: number, py: number, pz: number, qx: number, qy: number, qz: number, qw: number): CFrame",
        "\treturn CFrame.new(px, py, pz, qx, qy, qz, qw)",
        "end",
        "",
        "local R15AnimBank: { [string]: AnimClip } = {}",
        "",
    ]

    for clip_name, loop, priority, stride in CLIPS:
        mocap = os.path.join(MOCAP_DIR, f"{clip_name}.json")
        if os.path.exists(mocap):
            with open(mocap) as f:
                duration, frames = mocap_clip(json.load(f))
        elif clip_name == "R15_Throw":  # video only: there is no hand-made version to fall back to
            continue
        elif clip_name == "R15_WeightCurl":
            duration, frames = build_weight_curl_clip()
        else:
            path = os.path.join(json_dir, f"{clip_name}.json")
            with open(path) as f:
                data = json.load(f)
            duration, frames = sample_clip(data, stride)
            frames = apply_clean_arm_tracks(clip_name, duration, frames)
        lines.append(f"R15AnimBank.{clip_name} = {{")
        lines.append(f'\tname = "{clip_name}",')
        lines.append(f"\tduration = {fmt_num(duration)},")
        lines.append(f"\tloop = {'true' if loop else 'false'},")
        lines.append(f'\tpriority = "{priority}",')
        t_list = ", ".join(fmt_num(t) for t, _ in frames)
        lines.append(f"\ttimes = {{ {t_list} }},")
        lines.append("\tframes = {")
        for _, fdict in frames:
            parts = []
            for j in JOINTS:
                pos, quat = fdict[j]
                if j == "LowerTorso" or max(abs(pos[0]), abs(pos[1]), abs(pos[2])) > 0.001:
                    args = ", ".join(fmt_num(x) for x in (*pos, *quat))
                    parts.append(f"{j} = pq({args})")
                else:
                    args = ", ".join(fmt_num(x) for x in quat)
                    parts.append(f"{j} = q({args})")
            lines.append("\t\t{ " + ", ".join(parts) + " },")
        lines.append("\t},")
        lines.append("}")
        lines.append("")

    lines.append("return R15AnimBank")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    # Parsed before anything is written: the build overwrites assets/r15_anims.
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    os.makedirs(ASSETS_OUT, exist_ok=True)
    bank_src = emit_luau(DEFAULT_JSON_DIR)
    bank_path = os.path.join(ASSETS_OUT, "R15AnimBank.luau")
    with open(bank_path, "w") as f:
        f.write(bank_src)
    if stylua := shutil.which("stylua"):
        subprocess.run([stylua, bank_path], check=True, timeout=300)
    ugc_path = os.path.join(ASSETS_OUT, "ugc_bundles.json")
    with open(ugc_path, "w") as f:
        json.dump({"bundles": UGC_BUNDLES}, f, indent=2)
    print(f"Wrote {bank_path} ({os.path.getsize(bank_path):,} bytes) and {ugc_path} ({len(UGC_BUNDLES)} bundles).")


if __name__ == "__main__":
    main()
