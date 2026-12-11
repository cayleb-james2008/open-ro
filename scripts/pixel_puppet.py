#!/usr/bin/env python3
"""Motion rig for the free local pixel route: our own motion, the model's drawing.

PixelLab animates cleanly because its model follows a pose for every frame. An open video
model given only a text prompt invents the motion, and fast actions smear (LTX-2.5's goblin
attack did). This script makes the motion ourselves, from the character's own master:

  rig   (one small JSON per character: joints on the 128 px master, which an agent places
         by reading `pixel_puppet.py grid` output; pixels go to the nearest bone)
  +
  action (one JSON per action in actions/: bone angles over time, side view, facing left;
         idle, attack, hit... shared by every character of a body type)
  ->
  control clips (rgb, depth, edges): the master's own pixels moved rigidly bone by bone (a cut-out puppet),
  on the key colour, the same size and grid as `pixel_from_video.py prep`.

The control clip is never shipped. It is the structure guide for LTX-2.5's Union Control
IC-LoRA (depth or canny), which redraws every frame as a whole character following it.
`pixel_from_video.py convert` then snaps the model's frames to the master's grid and palette.

  python3 scripts/pixel_puppet.py grid  art/master/goblin.png -o work/goblin/grid.png
  python3 scripts/pixel_puppet.py check art/master/goblin.png --rig art/rigs/goblin.json -o work/goblin/rig
  python3 scripts/pixel_puppet.py render art/master/goblin.png --rig art/rigs/goblin.json \
      --action skills/openro-quality/pixel-animate-local/actions/attack_smash.json \
      --prep work/goblin/prep/prep.json -o work/goblin/attack_control
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_frames as pf  # noqa: E402

# Bone -> (parent joint, child joint, parent bone). Joint names are the rig's own.
BONES = {
    "spine":   ("pelvis", "chest", None),
    "head":    ("neck", "head_top", "spine"),
    "f_upper": ("f_shoulder", "f_elbow", "spine"),
    "f_fore":  ("f_elbow", "f_hand", "f_upper"),
    "weapon":  ("f_hand", "weapon_tip", "f_fore"),
    "b_upper": ("b_shoulder", "b_elbow", "spine"),
    "b_fore":  ("b_elbow", "b_hand", "b_upper"),
    "f_thigh": ("f_hip", "f_knee", None),
    "f_shin":  ("f_knee", "f_foot", "f_thigh"),
    "b_thigh": ("b_hip", "b_knee", None),
    "b_shin":  ("b_knee", "b_foot", "b_thigh"),
}
REQUIRED = ["pelvis", "chest", "neck", "head_top", "f_shoulder", "f_elbow", "f_hand",
            "b_shoulder", "b_elbow", "b_hand", "f_hip", "f_knee", "f_foot", "b_hip", "b_knee", "b_foot"]
# Back to front. Back limbs behind the body, front limbs and the weapon in front.
DEFAULT_Z = ["b_upper", "b_fore", "b_thigh", "b_shin", "spine", "head", "f_thigh", "f_shin",
             "f_upper", "f_fore", "weapon"]
LEGS = {"f": ("f_thigh", "f_shin", "f_hip", "f_knee", "f_foot"),
        "b": ("b_thigh", "b_shin", "b_hip", "b_knee", "b_foot")}


# ---------------------------------------------------------------- rig
def load_rig(path: Path | str) -> dict:
    rig = json.loads(Path(path).read_text())
    j = rig["joints"]
    missing = [n for n in REQUIRED if n not in j]
    if missing:
        raise ValueError(f"rig is missing joints: {', '.join(missing)}")
    rig.setdefault("facing", "left")
    rig.setdefault("z", DEFAULT_Z)
    rig.setdefault("regions", [])
    return rig


def bones_of(rig: dict) -> list[str]:
    return [b for b in BONES if BONES[b][1] in rig["joints"] and BONES[b][0] in rig["joints"]]


def _seg_dist(px: np.ndarray, py: np.ndarray, a, b) -> np.ndarray:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = np.clip(((px - ax) * dx + (py - ay) * dy) / L, 0, 1) if L else np.zeros_like(px)
    return np.hypot(px - (ax + t * dx), py - (ay + t * dy))


def label_pixels(master: np.ndarray, rig: dict) -> np.ndarray:
    """Every opaque master pixel gets one bone: the nearest bone segment, unless a region in
    the rig claims it (boxes [x0, y0, x1, y1] inclusive, later regions win)."""
    h, w = master.shape[:2]
    names = bones_of(rig)
    ys, xs = np.mgrid[0:h, 0:w].astype(float)
    J = rig["joints"]
    d = np.stack([_seg_dist(xs + 0.5, ys + 0.5, J[BONES[b][0]], J[BONES[b][1]]) for b in names])
    lab = d.argmin(0)
    for reg in rig["regions"]:
        x0, y0, x1, y1 = reg["box"]
        lab[max(0, y0):y1 + 1, max(0, x0):x1 + 1] = names.index(reg["bone"])
    lab = lab.astype(np.int16)
    lab[master[..., 3] < 128] = -1
    return lab


# ---------------------------------------------------------------- action
def _ease(t: float, kind: str) -> float:
    if kind == "linear":
        return t
    if kind == "out":
        return 1 - (1 - t) ** 2
    if kind == "in":
        return t * t
    return t * t * (3 - 2 * t)  # inout


def load_action(path: Path | str) -> dict:
    a = json.loads(Path(path).read_text())
    keys = sorted(a["keys"], key=lambda k: k["t"])
    if keys[0]["t"] != 0 or keys[-1]["t"] != 1:
        raise ValueError("an action's keys must start at t=0 and end at t=1")
    a["keys"] = keys
    a.setdefault("frames", 33)
    a.setdefault("loop", False)
    return a


def pose_at(action: dict, t: float) -> dict:
    """Bone angles (degrees, clockwise on screen, relative to rest) and root offset [dx, dy]
    in master pixels at time t in [0, 1]; each key's ease shapes the move INTO that key."""
    keys = action["keys"]
    for i in range(1, len(keys)):
        if t <= keys[i]["t"] or i == len(keys) - 1:
            a, b = keys[i - 1], keys[i]
            span = b["t"] - a["t"]
            u = _ease(0 if span <= 0 else min(1, max(0, (t - a["t"]) / span)), b.get("ease", "inout"))
            out = {}
            # "back": bones drawn behind the body (a weapon raised behind the head), taken
            # from whichever of the two keys is nearer in time
            near = a if u < 0.5 else b
            if near.get("back"):
                out["back"] = list(near["back"])
            for name in set(a) | set(b):
                if name in ("t", "ease", "back", "note"):
                    continue
                va, vb = a.get(name, 0), b.get(name, 0)
                if isinstance(va, list) or isinstance(vb, list):
                    va = va if isinstance(va, list) else [0, 0]
                    vb = vb if isinstance(vb, list) else [0, 0]
                    out[name] = [va[0] + (vb[0] - va[0]) * u, va[1] + (vb[1] - va[1]) * u]
                else:
                    out[name] = va + (vb - va) * u
            return out
    return {}


# ---------------------------------------------------------------- kinematics
def _rot(deg: float) -> np.ndarray:
    r = math.radians(deg)
    return np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])


def _two_bone_ik(hip, foot, l1, l2, bend_sign):
    """Knee for a planted foot: a 2-bone leg reaching from hip to foot, bending the way the
    rest pose bends."""
    hip, foot = np.asarray(hip, float), np.asarray(foot, float)
    d = foot - hip
    dist = min(np.linalg.norm(d), l1 + l2 - 1e-6)
    dist = max(dist, abs(l1 - l2) + 1e-6)
    base = math.atan2(d[1], d[0])
    cos_a = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
    a = math.acos(max(-1, min(1, cos_a)))
    ang = base + bend_sign * a
    return hip + l1 * np.array([math.cos(ang), math.sin(ang)])


def solve(rig: dict, pose: dict) -> dict[str, np.ndarray]:
    """Each bone's 2x3 affine (rest master coords -> posed master coords)."""
    J = {k: np.asarray(v, float) for k, v in rig["joints"].items()}
    sign = 1 if rig["facing"] == "left" else -1  # actions are authored facing left
    root = np.asarray(pose.get("root", [0, 0]), float) * np.array([sign, 1])
    mats: dict[str, np.ndarray] = {}

    def make(R, pivot_rest, pivot_new):
        M = np.zeros((2, 3))
        M[:, :2] = R
        M[:, 2] = pivot_new - R @ pivot_rest
        return M

    def apply(M, p):
        return M[:, :2] @ p + M[:, 2]

    # body chain hangs from the pelvis, which moves with the root
    for b in ["spine", "head", "f_upper", "f_fore", "weapon", "b_upper", "b_fore"]:
        if b not in bones_of(rig):
            continue
        pj, cj, parent = BONES[b]
        ang = sign * pose.get(b, 0.0)
        if parent is None:
            R = _rot(ang)
            mats[b] = make(R, J[pj], J[pj] + root)
        else:
            P = mats[parent]
            R = P[:, :2] @ _rot(ang)
            mats[b] = make(R, J[pj], apply(P, J[pj]))
    # legs: hips ride the pelvis, feet stay planted (plus any foot offset the action asks)
    for side, (thigh, shin, hip, knee, foot) in LEGS.items():
        if thigh not in bones_of(rig):
            continue
        hip_new = J[hip] + root
        foot_new = J[foot] + np.asarray(pose.get(f"{side}_foot", [0, 0]), float) * np.array([sign, 1])
        l1 = np.linalg.norm(J[knee] - J[hip])
        l2 = np.linalg.norm(J[foot] - J[knee])
        # bend the way the rest pose bends: the sign that puts the knee back where it was
        bend = min((1, -1), key=lambda sg: np.linalg.norm(_two_bone_ik(J[hip], J[foot], l1, l2, sg) - J[knee]))
        knee_new = _two_bone_ik(hip_new, foot_new, l1, l2, bend)

        def seg_mat(a0, b0, a1, b1):
            v0, v1 = b0 - a0, b1 - a1
            ang = math.degrees(math.atan2(v1[1], v1[0]) - math.atan2(v0[1], v0[0]))
            return make(_rot(ang), a0, a1)
        mats[thigh] = seg_mat(J[hip], J[knee], hip_new, knee_new)
        mats[shin] = seg_mat(J[knee], J[foot], knee_new, foot_new)
    if pose.get("back"):
        mats["_back"] = pose["back"]
    return mats


def posed_joints(rig: dict, mats: dict) -> dict[str, list[float]]:
    out = {}
    for b, M in mats.items():
        if b.startswith("_"):
            continue
        for jn in BONES[b][:2]:
            p = np.asarray(rig["joints"][jn], float)
            out[jn] = (M[:, :2] @ p + M[:, 2]).tolist()
    return out


# ---------------------------------------------------------------- render
def _grow(mask: np.ndarray, n: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(n):
        g = out.copy()
        g[1:] |= out[:-1]; g[:-1] |= out[1:]; g[:, 1:] |= out[:, :-1]; g[:, :-1] |= out[:, 1:]
        out = g
    return out


def render(master: np.ndarray, rig: dict, labels: np.ndarray, mats: dict, size: tuple[int, int],
           scale: int, offset: tuple[int, int], bg=None, overlap: int = 1, layers: bool = False):
    """Draw the posed puppet at `scale` screen pixels per art pixel into a canvas of `size`,
    master pixel (0, 0) at `offset`. Each bone samples only its own pixels (grown by
    `overlap` into neighbouring opaque pixels, so joints don't open gaps when they bend).
    With `layers`, also return which z layer drew each screen pixel (-1 = background)."""
    W, H = size
    canvas = np.zeros((H, W, 4), np.uint8)
    layer = np.full((H, W), -1, np.int16)
    if bg is not None:
        canvas[..., :3] = bg
        canvas[..., 3] = 255
    names = bones_of(rig)
    opaque = master[..., 3] >= 128
    ys, xs = np.mgrid[0:H, 0:W]
    # screen -> master space (pixel centres)
    sx = (xs + 0.5 - offset[0]) / scale
    sy = (ys + 0.5 - offset[1]) / scale
    h, w = master.shape[:2]
    order = rig["z"]
    back = mats.get("_back") or []
    if back:
        order = [b for b in order if b in back] + [b for b in order if b not in back]
    for zi, b in enumerate(order):
        if b not in mats or b not in names:
            continue
        own = labels == names.index(b)
        if not own.any():
            continue
        mask = _grow(own, overlap) & opaque
        M = mats[b]
        R, t = M[:, :2], M[:, 2]
        Ri = np.linalg.inv(R)
        u = Ri[0, 0] * (sx - t[0]) + Ri[0, 1] * (sy - t[1])
        v = Ri[1, 0] * (sx - t[0]) + Ri[1, 1] * (sy - t[1])
        ui, vi = np.floor(u).astype(int), np.floor(v).astype(int)
        ok = (ui >= 0) & (ui < w) & (vi >= 0) & (vi < h)
        hit = np.zeros_like(ok)
        hit[ok] = mask[vi[ok], ui[ok]]
        canvas[hit] = master[vi[hit], ui[hit]]
        canvas[hit, 3] = 255
        layer[hit] = zi
    return (canvas, layer) if layers else canvas


def depth_frame(layer: np.ndarray, n_layers: int) -> np.ndarray:
    """Depth-style control (what Union Control's depth mode was trained on: near = bright,
    background black). The puppet knows its own z order, so each part gets its own level and
    the model sees which arm is in front, which a depth estimator guesses at on a flat sprite."""
    out = np.zeros(layer.shape + (3,), np.uint8)
    fg = layer >= 0
    lvl = 120 + (layer[fg].astype(float) / max(1, n_layers - 1)) * 135
    out[fg] = np.repeat(lvl[:, None], 3, 1).astype(np.uint8)
    return out


def edge_frame(rgb_canvas: np.ndarray, layer: np.ndarray, width: int = 2) -> np.ndarray:
    """Canny-style control: white lines on black where colour or part changes, so the
    model keeps the inner shapes (face, belt, club bands), not only the outline."""
    # luminance steps only above `step`, so shading noise stays out and the black outline,
    # eyes, teeth and part boundaries stay in (a busy map makes the model copy texture)
    lum = rgb_canvas[..., :3].astype(float) @ np.array([0.299, 0.587, 0.114])
    e = np.zeros(layer.shape, bool)
    step = 70
    dx = (np.abs(lum[:, 1:] - lum[:, :-1]) > step) | ((layer[:, 1:] >= 0) != (layer[:, :-1] >= 0))
    dy = (np.abs(lum[1:] - lum[:-1]) > step) | ((layer[1:] >= 0) != (layer[:-1] >= 0))
    e[:, 1:] |= dx
    e[1:] |= dy
    e = _grow(e, max(0, width - 1))
    out = np.zeros(layer.shape + (3,), np.uint8)
    out[e] = 255
    return out


def window_spill(frame128: np.ndarray, master_size: tuple[int, int], margin: int) -> int:
    """Opaque pixels that fall outside the master's own canvas (drawn on a canvas `margin`
    px larger on each side): these would be cut off in game."""
    w, h = master_size
    inside = np.zeros(frame128.shape[:2], bool)
    inside[margin:margin + h, margin:margin + w] = True
    return int(((frame128[..., 3] > 127) & ~inside).sum())


def shift_rig(rig: dict, dx: int, dy: int) -> dict:
    """The same rig for the master drawn `dx`, `dy` px further right and down (a padded canvas)."""
    out = json.loads(json.dumps(rig))
    out["joints"] = {n: [p[0] + dx, p[1] + dy] for n, p in rig["joints"].items()}
    for reg in out.get("regions", []):
        x0, y0, x1, y1 = reg["box"]
        reg["box"] = [x0 + dx, y0 + dy, x1 + dx, y1 + dy]
    return out


def canvas_gaps(master, rig, action, room: int = 48) -> list[int]:
    """Per frame: fewest pixels between the posed art and the master's own canvas edge
    (negative = that many pixels outside it)."""
    labels = label_pixels(master, rig)
    h, w = master.shape[:2]
    gaps = []
    for t in frame_times(action):
        small = render(master, rig, labels, solve(rig, pose_at(action, t)), (w + 2 * room, h + 2 * room), 1, (room, room))
        g = pf.edge_gap(small)
        gaps.append(room if g is None else g - room)
    return gaps


def fit_canvas(master, rig, actions: list[dict], margin: int = 2, step: int = 8) -> tuple[int, dict]:
    """One canvas for every action of a character (so they line up in game): the transparent
    border, in px per side, that keeps every frame of every action `margin` px inside."""
    per = {}
    for act in actions:
        per[act.get("name", "action")] = min(canvas_gaps(master, rig, act))
    worst = min(per.values()) if per else margin
    need = margin - worst
    pad = int(-(-need // step) * step) if need > 0 else 0
    return pad, per


def frame_times(action: dict) -> list[float]:
    n = action["frames"]
    if action["loop"]:
        return [i / n for i in range(n)] + [1.0]  # ends on the start pose, like first-last-frame
    return [i / (n - 1) for i in range(n)]


def build_clip(master, rig, action, prep_meta: dict | None, margin: int = 24):
    """Control frames for one action. Returns a dict: rgb / depth / edges (lists of RGB
    frames at video size), small (RGBA frames at 1 px per art pixel with `margin` around),
    poses (joint positions per frame) and spill (art pixels outside the master canvas)."""
    labels = label_pixels(master, rig)
    h, w = master.shape[:2]
    times = frame_times(action)
    if prep_meta:
        k = prep_meta["scale"]
        ox, oy = prep_meta["offset"]
        vw, vh = prep_meta["videoSize"]
        key = pf.KEYS[prep_meta["key"]]
    else:
        k = 4
        ox, oy = margin * k, margin * k
        vw, vh = (w + 2 * margin) * k, (h + 2 * margin) * k
        key = pf.KEYS[pf.pick_key(pf.extract_palette(master))]
    n_layers = len(rig["z"])
    clip = {"rgb": [], "depth": [], "edges": [], "small": [], "poses": []}
    for t in times:
        pose = pose_at(action, t)
        mats = solve(rig, pose)
        rgb, layer = render(master, rig, labels, mats, (vw, vh), k, (ox, oy), bg=key, layers=True)
        clip["rgb"].append(rgb[..., :3])
        clip["depth"].append(depth_frame(layer, n_layers))
        clip["edges"].append(edge_frame(rgb, layer))
        clip["small"].append(render(master, rig, labels, mats, (w + 2 * margin, h + 2 * margin), 1, (margin, margin)))
        clip["poses"].append(posed_joints(rig, mats))
    clip["spill"] = [window_spill(f, (w, h), margin) for f in clip["small"]]
    clip["edgeGap"] = [(margin if g is None else g - margin) for g in (pf.edge_gap(f) for f in clip["small"])]
    return clip


def write_mp4(frames: list[np.ndarray], path: Path, fps: int) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    tmp = path.parent / (path.stem + "_png")
    tmp.mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(frames):
        Image.fromarray(np.ascontiguousarray(f[..., :3])).save(tmp / f"f_{i:03d}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", str(tmp / "f_%03d.png"),
                    "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(path)], check=True)
    shutil.rmtree(tmp)
    return True


def rig_sheet(master: np.ndarray, rig: dict, labels: np.ndarray, scale: int = 5) -> Image.Image:
    """The master with each bone's pixels tinted and the skeleton drawn on top: one PNG an
    agent reads to see whether every part went to the right bone."""
    names = bones_of(rig)
    rng = np.random.default_rng(5)
    tint = {i: tuple(int(c) for c in rng.integers(60, 255, 3)) for i in range(len(names))}
    h, w = master.shape[:2]
    left = Image.fromarray(master, "RGBA").resize((w * scale, h * scale), Image.NEAREST)
    lab_img = np.zeros((h, w, 4), np.uint8)
    for i in range(len(names)):
        m = labels == i
        lab_img[m, :3] = tint[i]
        lab_img[m, 3] = 255
    right = Image.fromarray(lab_img, "RGBA").resize((w * scale, h * scale), Image.NEAREST)
    sheet = Image.new("RGB", (w * scale * 2 + 10, h * scale), (250, 250, 250))
    sheet.paste(left, (0, 0), left)
    sheet.paste(right, (w * scale + 10, 0), right)
    d = ImageDraw.Draw(sheet)
    J = rig["joints"]
    for x0 in (0, w * scale + 10):
        for i, b in enumerate(names):
            a, c = J[BONES[b][0]], J[BONES[b][1]]
            d.line([(x0 + a[0] * scale, a[1] * scale), (x0 + c[0] * scale, c[1] * scale)], fill=(220, 0, 0), width=3)
        for n, p in J.items():
            d.ellipse([x0 + p[0] * scale - 4, p[1] * scale - 4, x0 + p[0] * scale + 4, p[1] * scale + 4], fill=(255, 255, 0), outline=(0, 0, 0))
    for i, b in enumerate(names):
        d.text((w * scale + 14, 4 + 12 * i), b, fill=tint[i])
    return sheet


def grid_image(master: np.ndarray, scale: int = 7) -> Image.Image:
    h, w = master.shape[:2]
    big = Image.new("RGB", (w * scale, h * scale), (255, 255, 255))
    up = Image.fromarray(master, "RGBA").resize((w * scale, h * scale), Image.NEAREST)
    big.paste(up, (0, 0), up)
    d = ImageDraw.Draw(big)
    for v in range(0, max(w, h) + 1, 8):
        c = (255, 0, 0) if v % 32 == 0 else (190, 190, 255)
        d.line([(v * scale, 0), (v * scale, h * scale)], fill=c)
        d.line([(0, v * scale), (w * scale, v * scale)], fill=c)
        d.text((v * scale + 2, 2), str(v), fill=(200, 0, 0))
        d.text((2, v * scale + 2), str(v), fill=(200, 0, 0))
    return big


# ---------------------------------------------------------------- cli
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("grid", help="master with a coordinate grid, for placing rig joints")
    p.add_argument("master"); p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("check", help="rig sheet: which pixels went to which bone")
    p.add_argument("master"); p.add_argument("--rig", required=True); p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("canvas", help="pad the master (and shift the rig) so every action keeps clear of the edge")
    p.add_argument("master"); p.add_argument("--rig", required=True)
    p.add_argument("--action", action="append", required=True, help="every action of the character, repeated")
    p.add_argument("--edge-margin", type=int, default=2); p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("render", help="control clip for one action")
    p.add_argument("master"); p.add_argument("--rig", required=True); p.add_argument("--action", required=True)
    p.add_argument("--prep", help="prep.json from pixel_from_video.py prep (same size and grid as the model's clip)")
    p.add_argument("--fps", type=int, default=24); p.add_argument("--margin", type=int, default=24)
    p.add_argument("--edge-margin", type=int, default=2, help="px every frame keeps clear of the canvas edge")
    p.add_argument("-o", "--out", required=True)
    a = ap.parse_args(argv)
    master = pf.load_rgba(a.master)
    out = Path(a.out)
    if a.cmd == "grid":
        out.parent.mkdir(parents=True, exist_ok=True)
        grid_image(master).save(out)
        return 0
    rig = load_rig(a.rig)
    if a.cmd == "canvas":
        out.mkdir(parents=True, exist_ok=True)
        actions = [load_action(x) for x in a.action]
        for x, act in zip(a.action, actions):
            act.setdefault("name", Path(x).stem)
        pad, per = fit_canvas(master, rig, actions, a.edge_margin)
        pf.save_rgba(pf.pad_canvas(master, pad, pad), out / "master.png")
        moved = shift_rig(rig, pad, pad)
        (out / "rig.json").write_text(json.dumps(moved, indent=1))
        h, w = master.shape[:2]
        rep = {"pad": pad, "size": [w + 2 * pad, h + 2 * pad], "closestToEdgeBefore": per,
               "note": "use this master.png and rig.json for prep, render, convert and check of every action"}
        (out / "canvas.json").write_text(json.dumps(rep, indent=1))
        print(json.dumps(rep))
        return 0
    if a.cmd == "check":
        out.mkdir(parents=True, exist_ok=True)
        labels = label_pixels(master, rig)
        rig_sheet(master, rig, labels).save(out / "rig_sheet.png")
        counts = {b: int((labels == i).sum()) for i, b in enumerate(bones_of(rig))}
        empty = [b for b, c in counts.items() if c == 0 and b != "weapon"]
        rep = {"pixelsPerBone": counts, "emptyBones": empty, "pass": not empty}
        (out / "rig_check.json").write_text(json.dumps(rep, indent=1))
        print(json.dumps(rep))
        return 0 if rep["pass"] else 1
    action = load_action(a.action)
    meta = json.loads(Path(a.prep).read_text()) if a.prep else None
    clip = build_clip(master, rig, action, meta, a.margin)
    videos = {}
    for kind in ("rgb", "depth", "edges"):
        (out / kind).mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(clip[kind]):
            Image.fromarray(np.ascontiguousarray(f)).save(out / kind / f"{kind}_{i:03d}.png")
        if write_mp4(clip[kind], out / f"control_{kind}.mp4", a.fps):
            videos[kind] = f"control_{kind}.mp4"
    h, w = master.shape[:2]
    crop = [f[a.margin:a.margin + h, a.margin:a.margin + w] for f in clip["small"]]
    pf.contact_sheet(crop, 3, pf.foot_line(master), pf.bbox(master)[1], [1] * len(crop)).save(out / "puppet_sheet.png")
    step = max(1, len(clip["depth"]) // 8)
    strip = [clip[kind][i] for kind in ("rgb", "depth", "edges") for i in range(0, len(clip[kind]), step)][: 3 * 9]
    _strip_sheet(strip, cols=len(strip) // 3).save(out / "control_sheet.png")
    rep = {"action": action.get("name", Path(a.action).stem), "frames": len(clip["rgb"]), "loop": action["loop"],
           "videoSize": [clip["rgb"][0].shape[1], clip["rgb"][0].shape[0]], "videos": videos,
           "outsideCanvas": clip["spill"], "edgeGap": clip["edgeGap"],
           "pass": max(clip["spill"]) == 0 and min(clip["edgeGap"]) >= a.edge_margin,
           "note": "control clips only: the model redraws every frame; never ship these frames"}
    (out / "control.json").write_text(json.dumps(rep, indent=1))
    (out / "poses.json").write_text(json.dumps(clip["poses"]))
    if not rep["pass"]:
        rep["problem"] = (f"the action comes within {min(clip['edgeGap'])} px of the canvas edge (needs {a.edge_margin}): "
                          "it would clip out of frame. Run `pixel_puppet.py canvas` with every action and use its master and rig")
        (out / "control.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k not in ("outsideCanvas", "edgeGap")}
                     | {"maxOutside": max(clip["spill"]), "closestToEdge": min(clip["edgeGap"])}))
    return 0 if rep["pass"] else 1


def _strip_sheet(frames: list[np.ndarray], cols: int, thumb: int = 160) -> Image.Image:
    h, w = frames[0].shape[:2]
    tw, th = thumb, int(thumb * h / w)
    rows = (len(frames) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 4), rows * (th + 4)), (40, 40, 40))
    for i, f in enumerate(frames):
        im = Image.fromarray(np.ascontiguousarray(f)).resize((tw, th), Image.BOX)
        sheet.paste(im, ((i % cols) * (tw + 4), (i // cols) * (th + 4)))
    return sheet


if __name__ == "__main__":
    sys.exit(main())
