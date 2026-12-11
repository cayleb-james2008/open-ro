#!/usr/bin/env python3
"""Animated UI forge: turn a still UI piece (logo, card frame, banner, button, backdrop)
into a clean looping or one-shot flipbook that Roblox can play, and check that a screen
full of them stays inside a phone's budget.

Commands
  prep    master -> start_frame.png on a far key colour, fitted into the video size the
          video model draws at (any scale, painted art is fine). Feed it to the same
          ComfyUI graphs as pixel-animate-local (start = end = this image for a loop).
  build   master + clip -> cleaned frames. The key point is the MOTION LOCK: every pixel
          the clip barely changes is copied from the master exactly, so lettering, faces,
          borders and the owner's art stay pixel-identical and only the parts that really
          move (flames, glow, sparkles, cloth, water) come from the model. Optional
          --mask (white = may move) overrides the automatic lock. Frame 1 is the master.
          --palette-snap keeps pixel-art UI on the master's palette with hard alpha.
  pack    frames -> chained <=1024x1024 sheets (rect mode) AND single-frame PNGs (stack
          mode) + <name>_clip.json + <name>.clip.luau for UiFlipbook.luau.
  budget  a screen plan (JSON list of clips shown at once) -> texture memory, active
          players and video count against the phone budget; exit 1 when over.

Agents read the PNG contact sheets and JSON only. The GIF is for the owner.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pixel_frames as pf  # noqa: E402
import pixel_from_video as pv  # noqa: E402
from pixel_loop_forge import pack_chained_sheets  # noqa: E402

ROBLOX_MAX_TEX = 1024
# Open-Ro's own phone budget for animated UI textures on screen at once. Roblox publishes
# no number; low-memory phones drop texture mip levels (staff, DevForum, Jul 2025), so we
# stay well under what a 2-3 GB phone can hold next to the game itself.
DEFAULT_BUDGET_MB = 24.0
DEFAULT_MAX_PLAYERS = 16
MAX_VIDEOS = 2  # create.roblox.com/docs/ui/video-frames: at most two videos play at once


# ---------------------------------------------------------------- helpers
def _load(path: Path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"))


def _save(arr: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, "RGBA").save(path)


def _dilate(mask: np.ndarray, r: int) -> np.ndarray:
    out = mask.copy()
    for _ in range(max(0, r)):
        grown = out.copy()
        grown[1:, :] |= out[:-1, :]
        grown[:-1, :] |= out[1:, :]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def premul(arr: np.ndarray) -> np.ndarray:
    """RGB premultiplied by alpha, as ints: fully clear pixels compare equal whatever
    colour they carry (the key colour behind a logo is not a change)."""
    return arr[..., :3].astype(int) * arr[..., 3:4].astype(int) // 255


def _palette_of(master: np.ndarray, max_colours: int = 64) -> np.ndarray:
    return pf.extract_palette(master, max_colours=max_colours)


def pick_key_for(master: np.ndarray) -> str:
    opaque = master[master[..., 3] >= 128][:, :3]
    if len(opaque) == 0:
        return "magenta"
    step = max(1, len(opaque) // 20000)
    return pf.pick_key(np.unique(opaque[::step], axis=0))


# ---------------------------------------------------------------- prep
def prep(master: np.ndarray, video_w: int, video_h: int, margin: float = 0.06) -> tuple[Image.Image, dict]:
    """Fit the master inside the video frame (aspect kept, margin left for motion that
    spills past the edges, like flames above a logo) on the farthest key colour."""
    h, w = master.shape[:2]
    usable_w, usable_h = video_w * (1 - 2 * margin), video_h * (1 - 2 * margin)
    s = min(usable_w / w, usable_h / h)
    bw, bh = max(1, round(w * s)), max(1, round(h * s))
    ox, oy = (video_w - bw) // 2, (video_h - bh) // 2
    key_name = pick_key_for(master)
    canvas = Image.new("RGB", (video_w, video_h), pf.KEYS[key_name])
    big = Image.fromarray(master, "RGBA").resize((bw, bh), Image.LANCZOS)
    canvas.paste(big, (ox, oy), big)
    meta = {"box": [ox, oy, bw, bh], "masterSize": [w, h], "videoSize": [video_w, video_h],
            "key": key_name, "scale": round(s, 5)}
    return canvas, meta


# ---------------------------------------------------------------- build
def clip_to_master_space(frame: np.ndarray, meta: dict) -> np.ndarray:
    """Crop the master's box out of a clip frame and bring it back to master size."""
    vw, vh = meta["videoSize"]
    if frame.shape[1] != vw or frame.shape[0] != vh:
        frame = np.array(Image.fromarray(frame, "RGBA").resize((vw, vh), Image.LANCZOS))
    ox, oy, bw, bh = meta["box"]
    w, h = meta["masterSize"]
    crop = Image.fromarray(frame[oy:oy + bh, ox:ox + bw], "RGBA")
    return np.array(crop.resize((w, h), Image.LANCZOS))


def _local_min(a: np.ndarray, r: int) -> np.ndarray:
    pad = np.pad(a, r, mode="edge")
    h, w = a.shape
    out = a.copy()
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            out = np.minimum(out, pad[dy:dy + h, dx:dx + w])
    return out


def key_alpha(rgb: np.ndarray, key_name: str, lo: int = 40, hi: int = 110) -> np.ndarray:
    """Alpha against the key colour. For pure keys (each channel 0 or 255) this is the
    classic screen matte: keyness = min(key-on channels) - max(key-off channels), and a
    pixel's alpha is how far it sits from the key toward the nearest foreground colour
    (the most foreground-like pixel within 2 px). A 50/50 blend of key and orange comes
    out at alpha 0.5 instead of a solid teal fringe."""
    key = np.array(pf.KEYS[key_name])
    on, off = key == 255, key == 0
    if on.any() and off.any() and (on | off).all():
        c = rgb.astype(int)
        k = c[..., on].min(-1) - c[..., off].max(-1)
        kfg = np.minimum(_local_min(k, 2), 200)
        a = np.clip((255 - k) / np.maximum(1, 255 - kfg), 0, 1)
        a[k >= 235] = 0
        return (a * 255).astype(np.uint8)
    d = np.abs(rgb.astype(int) - key).sum(-1)
    a = np.clip((d - lo) / max(1, hi - lo), 0, 1)
    return (a * 255).astype(np.uint8)


def despill(rgb: np.ndarray, alpha: np.ndarray, key_name: str) -> np.ndarray:
    """Pull key colour out of half-transparent edge pixels so no coloured fringe shows."""
    key = np.array(pf.KEYS[key_name], dtype=float)
    a = alpha.astype(float)[..., None] / 255.0
    out = rgb.astype(float)
    edge = (a > 0.02) & (a < 0.98)
    unmixed = (out - (1 - a) * key) / np.maximum(a, 0.02)
    out = np.where(edge, unmixed, out)
    return np.clip(out, 0, 255).astype(np.uint8)


def motion_mask(master: np.ndarray, frames: list[np.ndarray], lock_tol: int, grow: int,
                min_island: int) -> np.ndarray:
    """True where the clip really moves. Everything else is locked to the master.

    The clip's first frame is the model's own redraw of the master (start = master), so
    its difference from the master is the model's redraw error: soft edges on lettering,
    noise. A pixel only counts as moving when a later frame differs by more than that
    error plus lock_tol."""
    m = premul(master)

    def dist(f):
        d = np.abs(premul(f) - m).sum(-1)
        da = np.abs(f[..., 3].astype(int) - master[..., 3].astype(int)) * 3
        return np.maximum(d, da)

    floor = dist(frames[0])
    peak = np.zeros(master.shape[:2], dtype=int)
    for f in frames[1:]:
        peak = np.maximum(peak, dist(f) - floor)
    moving = peak > lock_tol
    moving = pf._drop_specks(moving, min_island)
    return _dilate(moving, grow)


def build(master: np.ndarray, clip: list[np.ndarray], meta: dict, poses: int, loop: bool,
          mask: np.ndarray | None = None, lock_tol: int = 36, grow: int = 2, min_island: int = 12,
          palette_snap: bool = False) -> tuple[list[np.ndarray], np.ndarray]:
    idx = pv.pick_poses(len(clip), poses, loop)
    raw = []
    for i in idx:
        f = clip_to_master_space(clip[i], meta)
        a = key_alpha(f[..., :3], meta["key"])
        rgb = despill(f[..., :3], a, meta["key"])
        rgb[a == 0] = 0
        raw.append(np.dstack([rgb, a]))
    if mask is None:
        mask = motion_mask(master, raw, lock_tol, grow, min_island)
    pal = _palette_of(master) if palette_snap else None
    out = [master.copy()]
    for f in raw[1:]:
        g = master.copy()
        if mask.any():
            moving = f[mask]
            if palette_snap:
                rgb = pf.snap(moving[:, :3][None], pal)[0]
                alpha = np.where(moving[:, 3] >= 128, 255, 0).astype(np.uint8)
                moving = np.column_stack([rgb, alpha])
            g[mask] = moving
        out.append(g)
    return out, mask


def start_drift(master: np.ndarray, clip: list[np.ndarray], meta: dict) -> float:
    """How far the model's first frame is from the master it was told to start on
    (mean premultiplied colour distance over the master's opaque pixels)."""
    f = clip_to_master_space(clip[0], meta)
    a = key_alpha(f[..., :3], meta["key"])
    f = np.dstack([despill(f[..., :3], a, meta["key"]), a])
    opaque = master[..., 3] >= 128
    d = np.abs(premul(f) - premul(master)).sum(-1)
    return float(d[opaque].mean()) if opaque.any() else 0.0


def edge_clip(frames: list[np.ndarray], master: np.ndarray, margin: int = 2) -> list[int]:
    """Per frame: opaque pixels within `margin` px of the canvas edge where the master itself
    is clear. A glow, spark or flame that reaches the edge is cut off in game; art the master
    already draws to the edge (a full-bleed backdrop) is not counted."""
    h, w = master.shape[:2]
    band = np.zeros((h, w), bool)
    band[:margin] = band[-margin:] = True
    band[:, :margin] = band[:, -margin:] = True
    clear = band & (master[..., 3] < 128)
    return [int(((f[..., 3] >= 128) & clear).sum()) for f in frames]


def build_stats(frames: list[np.ndarray], master: np.ndarray, mask: np.ndarray, loop: bool,
                drift: float | None = None, edge_margin: int = 2) -> dict:
    opaque = master[..., 3] >= 128
    locked_share = float((opaque & ~mask).sum() / max(1, opaque.sum()))

    def diff(a, b):
        return float(np.abs(premul(a) - premul(b)).sum(-1).mean())

    steps = [diff(frames[i], frames[i + 1]) for i in range(len(frames) - 1)]
    mean_step = float(np.mean(steps)) if steps else 0.0
    seam = diff(frames[-1], frames[0]) if loop and len(frames) > 1 else 0.0
    # flicker: a frame that differs from both neighbours far more than they differ
    # from each other is a pop, not motion
    flicker = []
    for i in range(1, len(frames) - 1):
        around = diff(frames[i - 1], frames[i + 1])
        if diff(frames[i - 1], frames[i]) > 2.5 * around + 1 and diff(frames[i], frames[i + 1]) > 2.5 * around + 1:
            flicker.append(i + 1)
    problems = []
    if locked_share < 0.5:
        problems.append(f"only {locked_share:.0%} of the art is locked; the model is redrawing the owner's art. "
                        "Draw a --mask or lower the motion in the prompt")
    if mean_step < 0.05:
        problems.append("nothing moves; raise the prompt's motion or the guide strength")
    if loop and mean_step > 0 and seam > 2.5 * mean_step + 1:
        problems.append(f"loop seam {seam:.1f} vs mean step {mean_step:.1f}: the last frame jumps back")
    if flicker:
        problems.append(f"single-frame pops at frames {flicker}")
    clipped = edge_clip(frames, master, edge_margin)
    hits = [i + 1 for i, n in enumerate(clipped) if n]
    if hits:
        problems.append(f"effects reach the canvas edge at frames {hits} (cut off in game). Give the master more "
                        "canvas first (pixel_frames.py pad), then prep and build again")
    if drift is not None and drift > 60:
        problems.append(f"the clip's first frame is {drift:.0f} away from the master: the model did not start "
                        "from it. Regenerate with a stronger first-frame guide")
    return {"frames": len(frames), "lockedShare": round(locked_share, 3), "movingPixels": int(mask.sum()),
            "edgeClip": clipped, "startDrift": None if drift is None else round(drift, 2), "meanStep": round(mean_step, 3), "loopSeam": round(seam, 3), "flickerFrames": flicker,
            "pass": not problems, "problems": problems}


def contact(frames: list[np.ndarray], mask: np.ndarray | None, max_tile: int = 220, cols: int = 6) -> Image.Image:
    h, w = frames[0].shape[:2]
    s = min(1.0, max_tile / max(w, h))
    tw, th = max(1, round(w * s)), max(1, round(h * s))
    tiles = list(frames)
    pad, label = 6, 14
    n = len(tiles) + (1 if mask is not None else 0)
    cw, ch = tw + 2 * pad, th + 2 * pad + label
    rows = math.ceil(n / cols)
    sheet = Image.new("RGB", (cw * min(cols, n), ch * rows), (236, 236, 240))
    d = ImageDraw.Draw(sheet)
    checker = Image.new("RGB", (tw, th), (255, 255, 255))
    cd = ImageDraw.Draw(checker)
    for y in range(0, th, 8):
        for x in range(0, tw, 8):
            if (x // 8 + y // 8) % 2:
                cd.rectangle([x, y, x + 7, y + 7], fill=(214, 214, 220))
    for i in range(n):
        x0, y0 = (i % cols) * cw + pad, (i // cols) * ch + pad
        if i < len(tiles):
            t = checker.copy()
            im = Image.fromarray(tiles[i], "RGBA").resize((tw, th), Image.LANCZOS)
            t.paste(im, (0, 0), im)
            txt = f"{i + 1}" + (" master" if i == 0 else "")
        else:
            t = Image.fromarray(np.where(mask, 255, 40).astype(np.uint8)).convert("RGB").resize((tw, th))
            txt = "motion mask (white moves)"
        sheet.paste(t, (x0, y0))
        d.text((x0, y0 + th + 1), txt, fill=(20, 20, 20))
    return sheet


def write_gif(frames: list[np.ndarray], fps: float, path: Path, max_side: int = 480) -> None:
    h, w = frames[0].shape[:2]
    s = min(1.0, max_side / max(w, h))
    size = (max(1, round(w * s)), max(1, round(h * s)))
    ims = []
    for f in frames:
        bg = Image.new("RGBA", size, (24, 26, 34, 255))
        im = Image.fromarray(f, "RGBA").resize(size, Image.LANCZOS)
        bg.alpha_composite(im)
        ims.append(bg.convert("P", palette=Image.ADAPTIVE))
    ims[0].save(path, save_all=True, append_images=ims[1:], duration=round(1000 / fps), loop=0, disposal=2)


# ---------------------------------------------------------------- pack
def pack(frames: list[np.ndarray], out_dir: Path, name: str, fps: float, loop: bool, prescale: int = 1,
         pixel: bool = False, still: int = 1) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    singles_dir = out_dir / "singles"
    singles_dir.mkdir(exist_ok=True)
    h, w = frames[0].shape[:2]
    fw, fh = w * prescale, h * prescale
    if fw > ROBLOX_MAX_TEX or fh > ROBLOX_MAX_TEX:
        raise ValueError(f"one frame is {fw}x{fh}; Roblox caps an image at {ROBLOX_MAX_TEX}x{ROBLOX_MAX_TEX}. "
                         "Lower --prescale or shrink the master")
    resample = Image.NEAREST if pixel else Image.LANCZOS
    single_paths = []
    for i, f in enumerate(frames, 1):
        im = Image.fromarray(f, "RGBA")
        if prescale != 1:
            im = im.resize((fw, fh), resample)
        p = singles_dir / f"{name}_{i:02d}.png"
        im.save(p)
        single_paths.append(p)
    atlas = pack_chained_sheets(single_paths, out_dir, name, fps=fps)
    sheet_bytes = sum(s["sheetSize"][0] * s["sheetSize"][1] * 4 for s in atlas["sheets"])
    single_bytes = len(frames) * fw * fh * 4
    clip = {
        "schema": "openro.ui_clip.v1",
        "name": name,
        "fps": fps,
        "loop": loop,
        "still": still,
        "pixel": pixel,
        "frameSize": [fw, fh],
        "sheets": [{"file": s["file"], "size": s["sheetSize"], "asset": ""} for s in atlas["sheets"]],
        "frames": [{"sheet": e["sheetIndex"], "offset": e["offset"]} for e in atlas["frames"]],
        "singles": [{"file": f"singles/{p.name}", "asset": ""} for p in single_paths],
        "textureBytes": {"rect": sheet_bytes, "stack": single_bytes},
    }
    (out_dir / f"{name}_clip.json").write_text(json.dumps(clip, indent=2) + "\n")
    (out_dir / f"{name}.clip.luau").write_text(clip_luau(clip))
    return clip


def clip_luau(clip: dict) -> str:
    """Luau table for UiFlipbook. Asset ids stay "" until the upload step fills them in."""
    fw, fh = clip["frameSize"]
    lines = [
        "--!strict",
        f"-- Generated by open-ro scripts/ui_motion_forge.py pack ({clip['name']}). Fill the asset ids",
        "-- after the upload step; empty ids make UiFlipbook show nothing for that frame.",
        "return {",
        f'\tname = "{clip["name"]}",',
        f"\tfps = {clip['fps']},",
        f"\tloop = {'true' if clip['loop'] else 'false'},",
        f"\tstill = {clip['still']},",
        f"\tpixel = {'true' if clip['pixel'] else 'false'},",
        f"\tframeSize = Vector2.new({fw}, {fh}),",
        "\tsheets = {",
    ]
    lines += [f'\t\t"{s["asset"]}", -- {s["file"]}' for s in clip["sheets"]]
    lines += ["\t},", "\tframes = {"]
    lines += [f"\t\t{{ sheet = {f['sheet']}, offset = Vector2.new({f['offset'][0]}, {f['offset'][1]}) }},"
              for f in clip["frames"]]
    lines += ["\t},", "\tsingles = {"]
    lines += [f'\t\t"{s["asset"]}", -- {s["file"]}' for s in clip["singles"]]
    lines += ["\t},", "}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- budget
def budget(plan: dict, base: Path) -> dict:
    """plan = {"screen": "...", "mode": "rect"|"stack", "budgetMB": 24, "maxPlayers": 16,
               "clips": [{"clip": "path/x_clip.json", "count": 3}], "videos": 0}"""
    mode = plan.get("mode", "rect")
    limit = float(plan.get("budgetMB", DEFAULT_BUDGET_MB))
    max_players = int(plan.get("maxPlayers", DEFAULT_MAX_PLAYERS))
    total, players, rows, problems = 0, 0, [], []
    for entry in plan.get("clips", []):
        clip = json.loads((base / entry["clip"]).read_text())
        count = int(entry.get("count", 1))
        tex = clip["textureBytes"][mode]  # one texture set shared by every copy on screen
        total += tex
        players += count
        rows.append({"clip": clip["name"], "count": count, "MB": round(tex / 2**20, 2)})
        if max(clip["frameSize"]) > ROBLOX_MAX_TEX:
            problems.append(f"{clip['name']}: frame larger than {ROBLOX_MAX_TEX}")
    videos = int(plan.get("videos", 0))
    mb = total / 2**20
    if mb > limit:
        problems.append(f"{mb:.1f} MB of animated textures on screen; budget is {limit:.0f} MB. "
                        "Share sheets, drop frames, shrink frames or swap some to native tweens")
    if players > max_players:
        problems.append(f"{players} players running; UiFlipbook shows the extra ones as stills past {max_players}")
    if videos > MAX_VIDEOS:
        problems.append(f"{videos} VideoFrames; Roblox plays at most {MAX_VIDEOS} at once")
    return {"screen": plan.get("screen", ""), "mode": mode, "textureMB": round(mb, 2), "budgetMB": limit,
            "players": players, "videos": videos, "clips": rows, "pass": not problems, "problems": problems}


# ---------------------------------------------------------------- cli
def _frames_in(folder: Path) -> list[np.ndarray]:
    return [_load(p) for p in sorted(folder.glob("*.png"))]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("prep")
    p.add_argument("--master", required=True, type=Path)
    p.add_argument("--size", default="768x512", help="video size the model draws at, WxH")
    p.add_argument("--margin", type=float, default=0.06)
    p.add_argument("--out", required=True, type=Path)

    b = sub.add_parser("build")
    b.add_argument("--master", required=True, type=Path)
    b.add_argument("--clip", required=True, type=Path, help="video file or folder of PNG frames")
    b.add_argument("--prep", required=True, type=Path, help="prep.json written by prep")
    b.add_argument("--name", required=True)
    b.add_argument("--out", required=True, type=Path)
    b.add_argument("--poses", type=int, default=16)
    b.add_argument("--loop", action="store_true")
    b.add_argument("--fps", type=float, default=12)
    b.add_argument("--mask", type=Path, help="PNG, white = may move")
    b.add_argument("--lock-tol", type=int, default=36)
    b.add_argument("--grow", type=int, default=2)
    b.add_argument("--palette-snap", action="store_true", help="pixel-art UI: master palette, hard alpha")

    k = sub.add_parser("pack")
    k.add_argument("--frames", required=True, type=Path)
    k.add_argument("--name", required=True)
    k.add_argument("--out", required=True, type=Path)
    k.add_argument("--fps", type=float, default=12)
    k.add_argument("--loop", action="store_true")
    k.add_argument("--prescale", type=int, default=1,
                   help="pixel art: 2 or 4 so a phone that drops a mip level still keeps the pixel grid")
    k.add_argument("--pixel", action="store_true")
    k.add_argument("--still", type=int, default=1, help="frame shown when motion is off or over budget")

    g = sub.add_parser("budget")
    g.add_argument("--plan", required=True, type=Path)

    a = ap.parse_args(argv)
    if a.cmd == "prep":
        vw, vh = (int(v) for v in a.size.lower().split("x"))
        canvas, meta = prep(_load(a.master), vw, vh, a.margin)
        a.out.mkdir(parents=True, exist_ok=True)
        canvas.save(a.out / "start_frame.png")
        (a.out / "prep.json").write_text(json.dumps(meta, indent=2) + "\n")
        print(json.dumps(meta))
        return 0
    if a.cmd == "build":
        master = _load(a.master)
        meta = json.loads(a.prep.read_text())
        mask = None
        if a.mask:
            mimg = Image.open(a.mask).convert("L").resize(master.shape[1::-1], Image.NEAREST)
            mask = np.array(mimg) >= 128
        clip = pv.load_clip(a.clip)
        if len(clip) < 2:
            print("clip has fewer than 2 frames", file=sys.stderr)
            return 2
        frames, mask = build(master, clip, meta, a.poses, a.loop, mask, a.lock_tol, a.grow,
                             palette_snap=a.palette_snap)
        stats = build_stats(frames, master, mask, a.loop, start_drift(master, clip, meta))
        fdir = a.out / "frames"
        for i, f in enumerate(frames, 1):
            _save(f, fdir / f"{a.name}_{i:02d}.png")
        contact(frames, mask).save(a.out / f"{a.name}_sheet.png")
        write_gif(frames, a.fps, a.out / f"{a.name}_play.gif")
        (a.out / f"{a.name}_check.json").write_text(json.dumps(stats, indent=2) + "\n")
        print(json.dumps(stats))
        return 0 if stats["pass"] else 1
    if a.cmd == "pack":
        frames = _frames_in(a.frames)
        if not frames:
            print("no PNG frames found", file=sys.stderr)
            return 2
        clip = pack(frames, a.out, a.name, a.fps, a.loop, a.prescale, a.pixel, a.still)
        print(json.dumps({"name": clip["name"], "sheets": len(clip["sheets"]), "frames": len(clip["frames"]),
                          "MB": {m: round(v / 2**20, 2) for m, v in clip["textureBytes"].items()}}))
        return 0
    if a.cmd == "budget":
        plan = json.loads(a.plan.read_text())
        report = budget(plan, a.plan.parent)
        print(json.dumps(report, indent=2))
        return 0 if report["pass"] else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
