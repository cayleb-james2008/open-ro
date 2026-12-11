#!/usr/bin/env python3
"""Free local route: turn an open video model's clip of the master into clean pixel frames.

The open model (Wan 2.2 image-to-video or first-last-frame in ComfyUI, with an
Apache-2.0 pixel-art LoRA) draws the motion from the master sprite. This script never
draws. It maps every clip frame back onto the master's exact pixel grid and palette,
picks the poses, and runs the same look checks as the PixelLab route.

  prep     master (128 canvas) -> the image the video model starts from: blown up by a
           whole number with no smoothing, on a flat key colour far from the palette,
           plus prep.json so convert knows the exact grid
  convert  clip (mp4/webm/gif or a folder of PNG frames) -> N poses on the master grid:
           key out the background (blended edge pixels nearer the key than the palette
           go clear, so no green outlines), majority vote per grid cell after snapping to
           the master's palette, pose 1 = the master itself, single-frame flicker removed,
           feet on the master's ground line, then check + PNG sheet + grading GIF
  compare  two or more routes' frames for the same action vs the master: check results,
           identity (palette use vs the master), flicker, foot jitter, height spread, and
           one PNG sheet with a row per route

Agents read the PNG sheets and JSON reports only, never the clip or the GIF.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_frames as pf  # noqa: E402


# ---------------------------------------------------------------- prep
def prep(master: np.ndarray, video_w: int, video_h: int, palette: np.ndarray,
         scale: int | None = None, roomy: bool = False) -> tuple[Image.Image, dict]:
    """`scale` caps the blow-up so the character sits inside a margin of key colour: a swing
    that leaves the master's canvas is then visible to `convert` (reported as outside the
    window) instead of running off the edge of the video unseen."""
    h, w = master.shape[:2]
    k = min(video_w // w, video_h // h)
    if roomy and not scale and 2 * w <= video_w and 2 * h <= video_h:
        k = 2  # small in a much larger frame: attack/skill/ultimate effects get room around the key
    if scale:
        if scale > k:
            raise ValueError(f"scale {scale} does not fit a {w}x{h} master in {video_w}x{video_h}")
        k = scale
    if k < 2:
        raise ValueError(f"video size {video_w}x{video_h} is too small for a {w}x{h} master")
    key_name = pf.pick_key(palette)
    key = pf.KEYS[key_name]
    ox, oy = (video_w - w * k) // 2, (video_h - h * k) // 2
    if roomy:
        oy = video_h - h * k - max(0, (video_h - h * k) // 8)  # centered horizontally, low: headroom above for effects and jumps
    canvas = Image.new("RGB", (video_w, video_h), key)
    big = Image.fromarray(master, "RGBA").resize((w * k, h * k), Image.NEAREST)
    canvas.paste(big, (ox, oy), big)
    meta = {"scale": k, "offset": [ox, oy], "masterSize": [w, h], "videoSize": [video_w, video_h], "roomy": bool(roomy),
            "key": key_name, "groundLine": pf.foot_line(master), "masterArea": pf.area(master),
            "masterHeight": pf.sprite_height(master)}
    return canvas, meta


def sheet_prep(master: np.ndarray, template: list[np.ndarray], cols: int, rows: int, sheet_w: int, sheet_h: int,
               palette: np.ndarray) -> tuple[Image.Image, Image.Image, dict]:
    """Whole-sheet route (an image-edit model swaps the character into a pose sheet).
    The template is our OWN pose frames for one action (an earlier kit, the PixelLab goblin,
    an LTX clip already converted), each drawn at the master's size. Every cell gets one
    pose blown up by the same whole number on the key colour, so the model's sheet maps
    cell by cell back onto the master's grid exactly like a video frame does."""
    h, w = master.shape[:2]
    cw, ch = sheet_w // cols, sheet_h // rows
    k = min(cw // w, ch // h)
    if k < 2:
        raise ValueError(f"cells of {cw}x{ch} are too small for a {w}x{h} master; use a bigger sheet or fewer cells")
    if len(template) > cols * rows:
        raise ValueError(f"{len(template)} template poses do not fit a {cols}x{rows} sheet")
    key_name = pf.pick_key(palette)
    key = pf.KEYS[key_name]
    ox, oy = (cw - w * k) // 2, (ch - h * k) // 2
    sheet = Image.new("RGB", (sheet_w, sheet_h), key)
    for i, pose in enumerate(template):
        if pose.shape[:2] != (h, w):
            raise ValueError(f"template pose {i + 1} is {pose.shape[1]}x{pose.shape[0]}, the master is {w}x{h}")
        big = Image.fromarray(pose, "RGBA").resize((w * k, h * k), Image.NEAREST)
        sheet.paste(big, ((i % cols) * cw + ox, (i // cols) * ch + oy), big)
    ref = Image.new("RGB", (cw, ch), key)
    big = Image.fromarray(master, "RGBA").resize((w * k, h * k), Image.NEAREST)
    ref.paste(big, (ox, oy), big)
    meta = {"scale": k, "offset": [ox, oy], "masterSize": [w, h], "videoSize": [cw, ch],
            "key": key_name, "groundLine": pf.foot_line(master), "masterArea": pf.area(master),
            "masterHeight": pf.sprite_height(master), "grid": [cols, rows], "count": len(template),
            "sheetSize": [sheet_w, sheet_h]}
    return sheet, ref, meta


def sheet_cells(sheet: np.ndarray, meta: dict) -> list[np.ndarray]:
    """Cut the model's returned sheet back into cells (any returned size is scaled to the
    size the template was sent at first)."""
    sw, sh = meta["sheetSize"]
    if sheet.shape[1] != sw or sheet.shape[0] != sh:
        sheet = np.array(Image.fromarray(sheet, "RGBA").resize((sw, sh), Image.LANCZOS))
    cols, rows = meta["grid"]
    return pf.split_grid(sheet, cols, rows, meta["count"])


# ---------------------------------------------------------------- load clip
def load_clip(src: Path) -> list[np.ndarray]:
    if src.is_dir():
        return [np.array(Image.open(p).convert("RGBA")) for p in sorted(src.glob("*.png"))]
    with tempfile.TemporaryDirectory() as td:
        _extract_frames(src, td)
        return [np.array(Image.open(p).convert("RGBA")) for p in sorted(Path(td).glob("*.png"))]


# Keep every decoded frame as-is (no duplicates or drops). ffmpeg 5.1+ spells it
# -fps_mode passthrough; ffmpeg 7+ dropped -vsync, older builds only know -vsync 0.
_PASSTHROUGH_FLAGS = (["-fps_mode", "passthrough"], ["-vsync", "0"])


def _extract_frames(src: Path, out_dir: str) -> None:
    last = None
    for flags in _PASSTHROUGH_FLAGS:
        for old in Path(out_dir).glob("f_*.png"):
            old.unlink()
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), *flags, f"{out_dir}/f_%05d.png"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return
        last = r
    raise subprocess.CalledProcessError(last.returncode, last.args, last.stdout, last.stderr)


# ---------------------------------------------------------------- one frame -> grid
def _flood_from_border(bgish: np.ndarray) -> np.ndarray:
    """Background = bg-like cells connected to the canvas edge (interior colours that
    happen to look like the key stay part of the character)."""
    h, w = bgish.shape
    out = np.zeros_like(bgish)
    q = deque()
    for y in range(h):
        for x in (0, w - 1):
            if bgish[y, x] and not out[y, x]:
                out[y, x] = True
                q.append((y, x))
    for x in range(w):
        for y in (0, h - 1):
            if bgish[y, x] and not out[y, x]:
                out[y, x] = True
                q.append((y, x))
    while q:
        y, x = q.popleft()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < h and 0 <= nx < w and bgish[ny, nx] and not out[ny, nx]:
                out[ny, nx] = True
                q.append((ny, nx))
    return out


def outside_window(frame: np.ndarray, meta: dict, key_tol: int = 70) -> int:
    """Character pixels the model drew outside the master's window, in art pixels (video
    pixels / scale^2). These are cut off in game, so a swing that leaves the canvas shows up
    here even though the snapped frame itself looks clean."""
    k = meta["scale"]
    ox, oy = meta["offset"]
    w, h = meta["masterSize"]
    vw, vh = meta["videoSize"]
    if frame.shape[1] != vw or frame.shape[0] != vh:
        frame = np.array(Image.fromarray(frame, "RGBA").resize((vw, vh), Image.LANCZOS))
    if not meta.get("key"):
        return 0
    key = np.array(pf.KEYS[meta["key"]])
    rgb = frame[..., :3].astype(int)
    fg = np.sqrt(((rgb - key) ** 2).sum(-1)) >= key_tol
    if frame.shape[2] == 4:
        fg &= frame[..., 3] >= 128
    fg[oy:oy + h * k, ox:ox + w * k] = False
    # a 2-pixel band at the video's own border is codec/model edge noise, not character
    fg[:2] = fg[-2:] = False
    fg[:, :2] = fg[:, -2:] = False
    return int(fg.sum() // (k * k))


def frame_to_grid(frame: np.ndarray, meta: dict, palette: np.ndarray, key_tol: int = 70) -> np.ndarray:
    k = meta["scale"]
    ox, oy = meta["offset"]
    w, h = meta["masterSize"]
    vw, vh = meta["videoSize"]
    if frame.shape[1] != vw or frame.shape[0] != vh:
        frame = np.array(Image.fromarray(frame, "RGBA").resize((vw, vh), Image.LANCZOS))
    crop = frame[oy:oy + h * k, ox:ox + w * k]
    rgb = crop[..., :3].astype(int)
    pal = palette.astype(int)
    # nearest palette colour and its distance, per source pixel
    d = ((rgb.reshape(-1, 1, 3) - pal[None]) ** 2).sum(-1)
    idx = d.argmin(1)
    pal_d = np.sqrt(d.min(1))
    if meta.get("key"):
        key = np.array(pf.KEYS[meta["key"]])
        key_d = np.sqrt(((rgb.reshape(-1, 3) - key) ** 2).sum(-1))
        bg = (key_d < key_tol) | (key_d < pal_d)
    else:
        bg = np.zeros(len(idx), bool)
    if crop.shape[2] == 4:
        bg |= crop[..., 3].reshape(-1) < 128
    idx = idx.reshape(h, k, w, k).transpose(0, 2, 1, 3).reshape(h, w, k * k)
    bg = bg.reshape(h, k, w, k).transpose(0, 2, 1, 3).reshape(h, w, k * k)
    bg_cell = bg.mean(-1) > 0.5
    bg_cell = _flood_from_border(bg_cell) | (bg.mean(-1) > 0.85)
    # majority palette index over the cell's character pixels
    counts = np.zeros((h, w, len(pal)), np.int32)
    fg = ~bg
    for c in range(len(pal)):
        counts[..., c] = ((idx == c) & fg).sum(-1)
    best = counts.argmax(-1)
    out = np.zeros((h, w, 4), np.uint8)
    solid = ~bg_cell & (counts.sum(-1) > 0)
    out[..., :3] = palette[best]
    out[..., 3] = np.where(solid, 255, 0)
    out[~solid, :3] = 0
    keep = pf._drop_specks(out[..., 3] > 0, 3)
    out[~keep] = 0
    return out


# ---------------------------------------------------------------- camera lock (ART-010)
def _fg_mask(frame: np.ndarray, meta: dict, key_tol: int = 70) -> np.ndarray:
    """Character pixels in video coordinates: everything not near the key colour."""
    vw, vh = meta["videoSize"]
    if frame.shape[1] != vw or frame.shape[0] != vh:
        frame = np.array(Image.fromarray(frame, "RGBA").resize((vw, vh), Image.LANCZOS))
    if meta.get("key"):
        key = np.array(pf.KEYS[meta["key"]])
        fg = np.sqrt(((frame[..., :3].astype(int) - key) ** 2).sum(-1)) >= key_tol
    else:
        fg = np.ones(frame.shape[:2], bool)
    if frame.shape[2] == 4:
        fg &= frame[..., 3] >= 128
    fg[:2] = fg[-2:] = False
    fg[:, :2] = fg[:, -2:] = False
    return fg


def body_size(mask: np.ndarray, unit: int, ref: dict | None = None, near_x: float | None = None) -> dict | None:
    """Three measures of how big the body is drawn, each one fooled by a different pose:
    stance width (feet, a club touching the ground beside them is cut off), the height of
    the column above the feet (a club raised overhead fools it) and the area of the lower
    body (a club swung down through the legs fools it). With `ref` (the start frame's
    measures) `scale` is the median of the three ratios, so one fooled measure never moves it.
    `unit` is pixels per art pixel (the video's blow-up, or 1 on the art grid)."""
    ys = np.nonzero(mask.any(1))[0]
    if not len(ys):
        return None
    fy = int(ys.max())
    band = max(2, 3 * unit)
    rows = mask[max(0, fy - band + 1):fy + 1]
    xs = np.nonzero(rows.any(0))[0]
    if ref is not None and len(xs):
        half = ref["stance"] / 2 * 1.8
        cx = ref["footX"] if near_x is None else near_x
        xs = xs[(xs >= cx - half) & (xs <= cx + half)]
    if not len(xs):
        return None
    left, right = int(xs.min()), int(xs.max())
    stance = right - left + 1
    cols = rows[:, left:right + 1]
    fx = float(left + np.nonzero(cols)[1].mean())
    core_half = max(unit, int(round(stance * 0.15)))
    core = mask[:, max(0, int(fx) - core_half):int(fx) + core_half + 1]
    top = int(np.nonzero(core.any(1))[0].min()) if core.any() else fy
    core_h = fy - top + 1
    out = {"footY": fy, "footX": fx, "stance": stance, "coreH": core_h}
    if ref is None:
        out["lowArea"] = int(mask[max(0, fy - int(0.4 * core_h)):fy + 1].sum())
        return out
    s1 = stance / ref["stance"]
    s2 = core_h / ref["coreH"]
    guess = float(np.median([s1, s2]))
    low = int(mask[max(0, fy - int(0.4 * ref["coreH"] * guess)):fy + 1].sum())
    s3 = float(np.sqrt(low / ref["lowArea"])) if ref["lowArea"] else guess
    out.update({"lowArea": low, "ratios": [round(s1, 3), round(s2, 3), round(s3, 3)],
                "scale": float(np.median([s1, s2, s3]))})
    return out


MAX_BODY_SCALE = 1.1   # ART-010: every pose's body within 1.1x of the start key's, after the camera lock
MAX_FOOT_SLIDE = 2.0   # ART-010: planted feet within 2 art px of the start key's, after the camera lock


def body_scale_problems(frames: list[np.ndarray], master: np.ndarray, airborne: set[int] | None = None) -> list[str]:
    """Pass/fail on the finished poses: the body drawn bigger or smaller than the start key
    (a camera zoom the lock could not undo) fails, whatever the club or arm is doing."""
    airborne = airborne or set()
    ref = body_size(master[..., 3] > 127, 1)
    if ref is None:
        return []
    out = []
    for i, f in enumerate(frames[1:], start=2):
        if i in airborne:
            continue
        b = body_size(f[..., 3] > 127, 1, ref)
        if b is None:
            continue
        s = b["scale"]
        if not (1 / MAX_BODY_SCALE <= s <= MAX_BODY_SCALE):
            out.append(f"frame {i}: body {s:.2f}x the start key's size (camera zoom; ART-010 allows {MAX_BODY_SCALE}x)")
    return out


def lock_camera(clip: list[np.ndarray], meta: dict, key_tol: int = 70, planted: bool = False,
                window: int = 5, dead_band: float = 0.03) -> tuple[list[np.ndarray], list[float], list[float]]:
    """Undo a video model's camera zoom and drift (Omni pushes in mid-swing, then snaps back):
    each frame's body is measured against the start frame (body_size), the size is smoothed
    over `window` frames (a camera moves smoothly; a single fooled frame doesn't), and the raw
    frame is scaled back about its feet so the feet stay on the start frame's ground row. With
    `planted` the feet also go back under the start frame's feet. Pose 1 is never touched.
    Returns the fixed frames, each frame's measured size and each frame's foot shift (px)."""
    if not clip:
        return clip, [], []
    k = meta["scale"]
    masks = [_fg_mask(f, meta, key_tol) for f in clip]
    ref = body_size(masks[0], k)
    if ref is None:
        return clip, [1.0] * len(clip), [0.0] * len(clip)
    raw, anchors, near = [1.0], [(ref["footX"], ref["footY"])], ref["footX"]
    for m in masks[1:]:
        b = body_size(m, k, ref, near)
        if b is None:
            raw.append(raw[-1]); anchors.append(anchors[-1])
            continue
        raw.append(b["scale"]); anchors.append((b["footX"], b["footY"]))
        near = b["footX"]
    half = window // 2
    sizes = [1.0] + [float(np.median(raw[max(1, i - half):i + half + 1])) for i in range(1, len(raw))]
    sizes = [1.0 if abs(s - 1) < dead_band else min(2.0, max(0.5, s)) for s in sizes]
    vw, vh = meta["videoSize"]
    fill = tuple(pf.KEYS[meta["key"]]) + (255,) if meta.get("key") else (0, 0, 0, 0)
    out, shifts = [clip[0]], [0.0]
    for f, s, (ax, ay) in zip(clip[1:], sizes[1:], anchors[1:]):
        tx = ref["footX"] if planted else ax
        shifts.append(round((ax - tx) / k, 2))
        if s == 1.0 and abs(ax - tx) < 0.5 and ay == ref["footY"]:
            out.append(f)
            continue
        img = Image.fromarray(f, "RGBA")
        if img.size != (vw, vh):
            img = img.resize((vw, vh), Image.LANCZOS)
        # output (u, v) samples input (ax + (u - tx) * s, ay + (v - ref_y) * s)
        img = img.transform((vw, vh), Image.AFFINE, (s, 0, ax - tx * s, 0, s, ay - ref["footY"] * s),
                            resample=Image.BILINEAR, fillcolor=fill)
        out.append(np.array(img))
    return out, [round(r, 3) for r in raw], shifts


# ---------------------------------------------------------------- poses
def pick_poses(n_src: int, poses: int, loop: bool) -> list[int]:
    """Even spacing in time. A loop clip from first-last-frame ends on the master, so the
    last source frame is left out (it would repeat pose 1)."""
    usable = n_src - 1 if loop and n_src > 1 else n_src
    if poses >= usable:
        return list(range(usable))
    if loop:
        return [int(round(i * usable / poses)) for i in range(poses)]
    return [int(round(i * (usable - 1) / (poses - 1))) for i in range(poses)]


def deflicker(frames: list[np.ndarray], loop: bool, max_dist: int = 90) -> list[np.ndarray]:
    """A pixel that differs from BOTH neighbours, while the neighbours agree, and only by a
    near colour, is model noise: take the neighbours' colour. Shape changes stay."""
    n = len(frames)
    if n < 3:
        return frames
    out = [f.copy() for f in frames]
    rng = range(n) if loop else range(1, n - 1)
    for i in rng:
        if i == 0:
            continue  # pose 1 is the master, never touched
        a, b, c = frames[(i - 1) % n], frames[i], frames[(i + 1) % n]
        agree = (a == c).all(-1) & (a[..., 3] == 255) & (b[..., 3] == 255) & ~(b == a).all(-1)
        near = np.sqrt(((a[..., :3].astype(int) - b[..., :3].astype(int)) ** 2).sum(-1)) <= max_dist
        fix = agree & near
        out[i][fix] = a[fix]
    return out


def convert(clip: list[np.ndarray], master: np.ndarray, meta: dict, palette: np.ndarray, poses: int,
            loop: bool, keep_master_first: bool = True, key_tol: int = 70,
            every_frame: bool = False) -> list[np.ndarray]:
    picks = list(range(len(clip))) if every_frame else pick_poses(len(clip), poses, loop)
    frames = [frame_to_grid(clip[i], meta, palette, key_tol) for i in picks]
    if keep_master_first:
        frames[0] = pf.clean_frame(master, palette)
    frames = deflicker(frames, loop)
    gy = meta["groundLine"]
    return [pf.register_feet(f, gy) for f in frames]


# ---------------------------------------------------------------- clip vs its keys
def key_match(frame: np.ndarray, key: np.ndarray, meta: dict, palette: np.ndarray, key_tol: int = 70) -> dict:
    """How closely one raw video frame matches a key pose: shape overlap (opaque cells both have,
    over cells either has) and the share of shared cells whose colour is clearly different.
    A clip that Flow made without the key in its frame slot draws some other character or pose,
    which shows here even after the frames are snapped to the palette."""
    g = frame_to_grid(frame, meta, palette, key_tol)
    if g.shape[:2] != key.shape[:2]:
        raise ValueError(f"key is {key.shape[1]}x{key.shape[0]} but the prep is for {g.shape[1]}x{g.shape[0]}")
    b = key[..., 3] > 127
    best = None
    for dy in range(-3, 4):  # the model may sit the figure a pixel or two off; a different drawing stays off
        for dx in range(-3, 4):
            s_ = np.roll(g, (dy, dx), axis=(0, 1))
            a = s_[..., 3] > 127
            union = int((a | b).sum())
            both = a & b
            overlap = float(both.sum() / union) if union else 0.0
            diff = np.abs(s_[..., :3].astype(int) - key[..., :3].astype(int)).sum(-1) > 90
            off = float((diff & both).sum() / both.sum()) if both.any() else 1.0
            if best is None or (off - overlap) < (best[1] - best[0]):
                best = (overlap, off, dx, dy)
    return {"overlap": round(best[0], 3), "colourOff": round(best[1], 3), "shift": [best[2], best[3]]}


KEY_LIMITS = {"start": (0.85, 0.20), "end": (0.70, 0.30)}  # (least shape overlap, most colour-off share)


def _key_ok(which: str, m: dict) -> bool:
    least, most = KEY_LIMITS[which]
    return m["overlap"] >= least and m["colourOff"] <= most


def key_problems(which: str, m: dict) -> list[str]:
    """A clip must start on its start key: Flow without the key in its Start slot draws a character
    of its own, and that clip is thrown away. (Omni honours the Start slot; Dec 11 runs matched it
    at 99.6 to 99.7%.)"""
    least, most = KEY_LIMITS[which]
    if _key_ok(which, m):
        return []
    return [f"{which} key: The clip's {'first' if which == 'start' else 'last'} frame does not match the {which} key "
            f"(shape overlap {m['overlap']:.0%}, needs {least:.0%}; colours off on {m['colourOff']:.0%}, at most "
            f"{most:.0%}). Flow most likely ran without the key in its {which.capitalize()} frame slot, so it drew a "
            "character of its own. Don't keep this clip."]


def end_key_note(m: dict) -> str | None:
    """Where the clip ends is reported, never a reason to throw it away (ART-009: Omni ignores the End
    slot, and a whole action it draws on its own can be the better animation)."""
    if _key_ok("end", m):
        return None
    return (f"end key: the last frame is not the End key's pose (shape overlap {m['overlap']:.0%}). "
            "Fine for a whole action; look at the GIF.")


# ---------------------------------------------------------------- clip timing
def _changed(a: np.ndarray, b: np.ndarray) -> int:
    return int(((a[..., 3] > 127) != (b[..., 3] > 127)).sum() + ((a != b).any(-1) & (a[..., 3] > 127) & (b[..., 3] > 127)).sum())


def time_poses(frames: list[np.ndarray], max_poses: int, ticks_per_frame: int = 1, still_px: int | None = None,
               end_hold: int = 6, repeat_px: int = 2) -> tuple[list[int], list[int]]:
    """Turn every snapped frame of a clip into drawn poses that keep the clip's own timing.
    Still frames before the move starts and after it ends are trimmed (the end pose keeps a short
    hold); a frame no different from the one before is that pose held; then the two neighbouring
    poses that differ least are merged into one held pose, again and again, until `max_poses`
    remain. Returns (frame indices kept, ticks each pose is held)."""
    area = max(1, int(sum((f[..., 3] > 127).sum() for f in frames) / len(frames)))
    still = still_px if still_px is not None else max(6, area // 100)
    away = [i for i in range(len(frames)) if _changed(frames[i], frames[0]) > still]
    if not away:
        return [0], [end_hold]
    settled = [i for i in range(len(frames)) if _changed(frames[i], frames[-1]) > still]
    first = max(0, away[0] - 1)
    last = min(len(frames) - 1, settled[-1] + 1) if settled else len(frames) - 1
    idx = [0] + list(range(first + 1, last + 1))  # pose 1 stays frame 0, the start key itself
    holds = [ticks_per_frame] * len(idx)
    k = 0
    while k + 1 < len(idx):
        if _changed(frames[idx[k]], frames[idx[k + 1]]) <= repeat_px:
            holds[k] += holds[k + 1]
            del idx[k + 1], holds[k + 1]
        else:
            k += 1
    holds[-1] = max(holds[-1], end_hold)
    while len(idx) > max_poses:
        diffs = [_changed(frames[idx[k]], frames[idx[k + 1]]) for k in range(len(idx) - 1)]
        k = min(range(len(diffs)), key=lambda j: (diffs[j], -j))
        # merge pose k+1 into pose k: the earlier drawing is held for both stretches
        holds[k] += holds[k + 1]
        del idx[k + 1], holds[k + 1]
    return idx, holds


def clip_fps(src: Path, default: float = 24.0) -> float:
    if src.is_dir():
        return default
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate",
                        "-of", "default=nk=1:nw=1", str(src)], capture_output=True, text=True)
    try:
        n, d = r.stdout.strip().split("/")
        return float(n) / float(d) if float(d) else default
    except ValueError:
        return default


# ---------------------------------------------------------------- compare
def route_stats(frames: list[np.ndarray], master: np.ndarray, palette: np.ndarray, min_height: int | None) -> dict:
    gy = pf.foot_line(master)
    rep = pf.check_frames(frames, palette, ground_y=gy, master_area=pf.area(master), min_height=min_height,
                          master=master)
    mm = master[..., 3] > 127
    mcols, mcount = np.unique(master[mm][:, :3], axis=0, return_counts=True)
    mhist = {tuple(c): n / mcount.sum() for c, n in zip(map(tuple, mcols), mcount)}
    ident, flick, feet, heights, offpal = [], [], [], [], []
    pal = {tuple(int(v) for v in c) for c in palette}
    for i, f in enumerate(frames):
        m = f[..., 3] > 127
        cols, cnt = np.unique(f[m][:, :3], axis=0, return_counts=True) if m.any() else (np.zeros((0, 3)), np.zeros(0))
        hist = {tuple(c): n / max(1, cnt.sum()) for c, n in zip(map(tuple, cols), cnt)}
        keys = set(mhist) | set(hist)
        ident.append(1 - 0.5 * sum(abs(mhist.get(c, 0) - hist.get(c, 0)) for c in keys))
        offpal.append(sum(v for c, v in hist.items() if tuple(int(x) for x in c) not in pal))
        fy = pf.foot_line(f)
        if fy is not None:
            feet.append(fy)
        heights.append(pf.sprite_height(f))
        if i:
            p = frames[i - 1]
            both = (p[..., 3] > 127) | m
            flick.append(float(((p != f).any(-1) & both).sum() / max(1, both.sum())))
    return {"pass": rep["pass"], "problems": len(rep["problems"]), "firstProblems": rep["problems"][:6],
            "identity": round(float(np.mean(ident)), 3), "identityWorst": round(float(np.min(ident)), 3),
            "offPalette": round(float(np.mean(offpal)), 4), "changePerFrame": round(float(np.mean(flick)) if flick else 0.0, 3),
            "footJitter": round(float(np.std(feet)) if feet else 0.0, 2),
            "heightSpread": int(max(heights) - min(heights)) if heights else 0, "poses": len(frames)}


def compare_sheet(routes: dict[str, list[np.ndarray]], master: np.ndarray, scale: int = 3) -> Image.Image:
    h, w = master.shape[:2]
    cols = max(len(f) for f in routes.values()) + 1
    label_w, pad = 110, 4
    cell = (w * scale + pad, h * scale + pad)
    sheet = Image.new("RGB", (label_w + cols * cell[0], len(routes) * cell[1]), (236, 236, 240))
    d = ImageDraw.Draw(sheet)
    gy = pf.foot_line(master)
    for r, (name, frames) in enumerate(routes.items()):
        y0 = r * cell[1]
        d.text((6, y0 + 6), name, fill=(20, 20, 20))
        for c, f in enumerate([master] + frames):
            x0 = label_w + c * cell[0]
            tile = Image.new("RGB", (w * scale, h * scale), (255, 255, 255))
            big = Image.fromarray(f, "RGBA").resize((w * scale, h * scale), Image.NEAREST)
            tile.paste(big, (0, 0), big)
            sheet.paste(tile, (x0, y0))
            if gy is not None:
                d.line([(x0, y0 + (gy + 1) * scale), (x0 + w * scale, y0 + (gy + 1) * scale)], fill=(220, 30, 30))
            d.text((x0 + 2, y0 + 2), "M" if c == 0 else str(c), fill=(200, 0, 0) if c == 0 else (90, 90, 90))
    return sheet


# ---------------------------------------------------------------- cli
def _frames_in(folder: Path) -> list[np.ndarray]:
    return [pf.load_rgba(p) for p in pf.frame_paths(folder)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("master"); p.add_argument("-o", "--out", required=True)
    p.add_argument("--size", default="640x640", help="video size the model renders, WxH (multiples of 32 for LTX)")
    p.add_argument("--scale", type=int, help="cap the blow-up (e.g. 4 in 640x640 leaves a 16 art px margin for big swings)")
    p.add_argument("--roomy", action="store_true", help="place the key small and low on a much larger padded frame so attack/skill/ultimate effects have room (ART-012)")
    p.add_argument("--palette", help="palette.json shared by a character's key poses (from pixel_frames.py keysheet), "
                   "so every start and end frame gets the same background colour")
    p = sub.add_parser("sheet-prep", help="whole-sheet route: template pose sheet + character reference")
    p.add_argument("master"); p.add_argument("--template", required=True, help="folder of our own pose PNGs, master size")
    p.add_argument("--grid", default="4x4"); p.add_argument("--sheet", default="1536x1536", help="sheet size WxH")
    p.add_argument("-o", "--out", required=True)
    p = sub.add_parser("convert")
    p.add_argument("clip", help="mp4/webm/gif or a folder of PNG frames from the video model, "
                   "or the returned sheet PNG when --prep came from sheet-prep")
    p.add_argument("--master", required=True); p.add_argument("--prep", required=True, help="prep.json")
    p.add_argument("-o", "--out", required=True); p.add_argument("--name", required=True)
    p.add_argument("--poses", type=int, default=16); p.add_argument("--loop", action="store_true")
    p.add_argument("--holds", default="2", help="ticks at 24 fps per pose: one number or a comma list")
    p.add_argument("--min-height", type=int); p.add_argument("--key-tol", type=int, default=70)
    p.add_argument("--airborne", default="", help="pose numbers allowed off the ground, e.g. 7,8")
    p.add_argument("--planted", action="store_true", help="feet must not slide sideways (idles, attacks without a step)")
    p.add_argument("--start-key", help="key pose PNG the clip had to start from (Flow Frames Start slot); "
                   "the clip fails if its first frame doesn't match, and pose 1 is this key instead of the master")
    p.add_argument("--end-key", help="key pose PNG in the End slot, if one was used (idle loops); where the clip ends is "
                   "reported as a note, never a reason to throw it away")
    p.add_argument("--free-camera", action="store_true",
                   help="leave the clip's camera as it is; by default (ART-010) a video clip's zoom and drift are undone "
                        "against the start frame, feet held on the ground row (and under the start feet with --planted)")
    p.add_argument("--clip-timing", action="store_true",
                   help="keep the clip's own timing (Omni whole actions): every frame is snapped, still frames before "
                   "and after the move are trimmed, and the closest neighbouring poses merge into holds until --poses "
                   "drawings remain; holds come from the clip, not --holds")
    p = sub.add_parser("compare")
    p.add_argument("--master", required=True); p.add_argument("-o", "--out", required=True)
    p.add_argument("--route", action="append", required=True, help="name=folder of frames")
    p.add_argument("--min-height", type=int)
    a = ap.parse_args(argv)

    if a.cmd == "prep":
        master = pf.load_rgba(a.master)
        palette = (np.array(json.loads(Path(a.palette).read_text())["colours"], np.uint8) if a.palette
                   else pf.extract_palette(master))
        vw, vh = (int(v) for v in a.size.lower().split("x"))
        img, meta = prep(master, vw, vh, palette, a.scale, roomy=a.roomy)
        meta["palette"] = palette.tolist()
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        img.save(out / "start_frame.png")
        (out / "prep.json").write_text(json.dumps(meta, indent=1))
        print(json.dumps({k: v for k, v in meta.items() if k != "palette"}))
        return 0

    if a.cmd == "sheet-prep":
        master = pf.load_rgba(a.master)
        palette = pf.extract_palette(master)
        cols, rows = (int(v) for v in a.grid.lower().split("x"))
        sw, sh = (int(v) for v in a.sheet.lower().split("x"))
        template = _frames_in(Path(a.template))
        if not template:
            raise SystemExit("no template poses found")
        sheet, ref, meta = sheet_prep(master, template, cols, rows, sw, sh, palette)
        meta["palette"] = palette.tolist()
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        sheet.save(out / "template_sheet.png")
        ref.save(out / "character_ref.png")
        (out / "prep.json").write_text(json.dumps(meta, indent=1))
        print(json.dumps({k: v for k, v in meta.items() if k != "palette"}))
        return 0

    if a.cmd == "convert":
        master = pf.load_rgba(a.master)
        meta = json.loads(Path(a.prep).read_text())
        palette = np.array(meta["palette"], np.uint8)
        is_sheet = "grid" in meta
        if is_sheet:
            src = Path(a.clip)
            if src.is_dir():  # comfy_run's output folder: the one returned sheet in it
                pngs = sorted(src.glob("*.png"))
                if len(pngs) != 1:
                    raise SystemExit(f"expected one returned sheet PNG in {src}, found {len(pngs)}")
                src = pngs[0]
            clip = sheet_cells(pf.load_rgba(src), meta)
        else:
            clip = load_clip(Path(a.clip))
        if not clip:
            raise SystemExit("no frames in the clip")
        start_key = pf.load_rgba(a.start_key) if a.start_key else None
        end_key = pf.load_rgba(a.end_key) if a.end_key else None
        source_frames = len(clip)
        clip_holds = None
        camera = None
        if not is_sheet and not a.free_camera:
            clip, cam_sizes, cam_shifts = lock_camera(clip, meta, a.key_tol, planted=a.planted)
            camera = {"sizes": cam_sizes, "footShifts": cam_shifts}
        if a.clip_timing and not is_sheet:
            every = convert(clip, start_key if start_key is not None else master, meta, palette, a.poses, a.loop,
                            key_tol=a.key_tol, every_frame=True)
            tpf = max(1, round(24 / clip_fps(Path(a.clip))))
            picked, clip_holds = time_poses(every, a.poses, tpf)
            frames = [every[i] for i in picked]
        else:
            picked = list(range(len(clip))) if is_sheet else pick_poses(len(clip), a.poses, a.loop)
            frames = convert(clip, start_key if start_key is not None else master, meta, palette, a.poses, a.loop,
                             key_tol=a.key_tol, every_frame=is_sheet,
                             keep_master_first=not is_sheet)  # a sheet's cell 1 is the template's pose, not the master
        out = Path(a.out); (out / "frames").mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(frames):
            pf.save_rgba(f, out / "frames" / f"{a.name}_{i + 1:02d}.png")
        airborne = {int(x) for x in a.airborne.split(",") if x.strip()}
        rep = pf.check_frames(frames, palette, ground_y=meta["groundLine"], master_area=meta["masterArea"],
                              airborne=airborne, min_height=a.min_height, master=master, planted=a.planted,
                              max_slide=4.0 if camera is None else MAX_FOOT_SLIDE)
        if camera is not None:
            rep["camera"] = {"sizes": [camera["sizes"][i] for i in picked],
                             "footShifts": [camera["footShifts"][i] for i in picked]}
            rep["problems"] += body_scale_problems(frames, master, airborne)
        if not is_sheet:
            spill = [outside_window(clip[i], meta, a.key_tol) for i in picked]
            rep["outsideWindow"] = spill
            for i, n in enumerate(spill):
                if n > 4:  # the video's own 2 px border is already skipped; more than a few art px is a cut-off limb, weapon or effect
                    rep["problems"].append(f"frame {i + 1}: {n} px drawn outside the canvas (cut off in game)")
            rep["pass"] = not rep["problems"]
        keys = {}
        if start_key is not None:
            keys["start"] = key_match(clip[0], start_key, meta, palette, a.key_tol)
        notes = []
        if end_key is not None:
            keys["end"] = key_match(clip[picked[-1]], end_key, meta, palette, a.key_tol)
            note = end_key_note(keys["end"])
            if note:
                notes.append(note)
        if keys:
            rep["keyMatch"] = keys
            bad_keys = key_problems("start", keys["start"]) if "start" in keys else []
            rep["problems"] = bad_keys + rep["problems"]
            rep["pass"] = not rep["problems"]
        if clip_holds is not None:
            holds = clip_holds
            if len(frames) < 8:
                notes.append(f"{len(frames)} drawn poses after trimming; ART-003 asks 8 to 12 for an attack")
        else:
            holds = [int(a.holds)] * len(frames) if a.holds.strip().isdigit() else pf.parse_timing(a.holds, len(frames))
        rep["notes"] = notes
        flags = {int(s.split(":")[0].split()[1]) for s in rep["problems"] if s.startswith("frame ")}
        top = pf.bbox(master)[1]
        pf.contact_sheet(frames, 3, meta["groundLine"], top, holds, flags=flags).save(out / f"{a.name}_sheet.png")
        play = pf.write_play(frames, holds, out, a.name, 3)
        rep.update({"sourceFrames": source_frames, "picked": picked, "holds": holds, "play": play["gradingGif"]})
        (out / f"{a.name}_check.json").write_text(json.dumps(rep, indent=1))
        print(json.dumps({"pass": rep["pass"], "keyMatch": rep.get("keyMatch"), "camera": rep.get("camera"),
                          "poses": len(frames),
                          "picked": picked, "holds": holds, "notes": notes, "problems": rep["problems"][:8],
                          "sheet": f"{a.name}_sheet.png"}))
        return 3 if any(p.endswith("Don't keep this clip.") for p in rep["problems"]) else 0

    master = pf.load_rgba(a.master)
    palette = pf.extract_palette(master)
    routes = {}
    for spec in a.route:
        name, folder = spec.split("=", 1)
        routes[name] = _frames_in(Path(folder))
    stats = {n: route_stats(f, master, palette, a.min_height) for n, f in routes.items()}
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    compare_sheet(routes, master).save(out / "compare_sheet.png")
    (out / "compare.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
