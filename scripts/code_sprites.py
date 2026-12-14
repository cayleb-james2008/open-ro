#!/usr/bin/env python3
"""Code-drawn pixel characters and their animations: no image model, no third-party renderer.

    python3 scripts/code_sprites.py character.json --out <new folder> [--clips idle,attack] [--scale 4]

A character is a small JSON file: a base body (bases/chibi.json) plus its own colours and parts. The
clips (clips.json) are shared by every character, so motion stays consistent. Writes per clip a sheet
at 1x, one atlas.json with frame rects and durations, preview GIFs, a contact sheet and check.json.
The file is data only: polygons, ellipses, lines and letter stamps. Nothing in it is executed.
"""
import argparse
import colorsys
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from pixel_keyframe import cover_check  # the content-safety bare-torso tripwire

SKILL = Path(__file__).resolve().parents[1] / "skills/openro-quality/code-sprites"
SS = 4  # supersample: a pixel is filled when at least half of its 4x4 samples are inside
MAX_PARTS, MAX_POINTS, MAX_REACH = 400, 200, 400
MAX_TOTAL_POINTS = 4000
MAX_CUTS = 32
FILE = re.compile(r"[A-Za-z0-9_-]{1,60}\.png")
NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")


def fail(msg):
    raise ValueError(msg)


def rgb(text):
    if not (isinstance(text, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", text)):
        fail(f"colour must be #rrggbb, got {str(text)[:20]!r}")
    return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))


def number(v, limit=MAX_REACH):
    if type(v) not in (int, float) or not math.isfinite(v) or abs(v) > limit:
        fail(f"bad number: {str(v)[:20]!r}")
    return float(v)


def mix(spec: dict) -> dict:
    """A new character from drawn pieces: one kit's body, any listed head, each moved to new colours."""
    kit_name, head = spec["kit"], spec.get("head")
    if not (isinstance(kit_name, str) and NAME.fullmatch(kit_name)):
        fail("kit must be a plain name")
    kit = json.loads((SKILL / "kits" / f"{kit_name}.json").read_text())
    colours = spec.get("recolor", {})
    parts = kit["parts"]
    if head:
        heads = json.loads((SKILL / "heads.json").read_text())
        if head not in heads:
            fail(f"unknown head: {str(head)[:40]!r}; one of {', '.join(sorted(heads))}")
        parts = [p for p in parts if p["bone"] != "head"]
        parts.append({"bone": "head", "group": "face", "z": 40, "cut": dict(heads[head])})
    for part in parts:
        part["cut"]["recolor"] = colours.get("head" if part["bone"] == "head" else "body", [])
    return {**kit, "name": spec.get("name", kit_name), "facing": spec.get("facing"), "parts": parts,
            **({"default": {"arm_n": "normal"}, "swaps": {**kit.get("swaps", {}), "hurt": "normal"}} if head else {})}


def load(path: Path) -> dict:
    """The character on top of its base: colours merge, `drop` removes base groups, parts are added."""
    if path.stat().st_size > 400_000:
        fail("character file too large")
    spec = json.loads(path.read_text())
    if not isinstance(spec, dict) or not all(isinstance(p, dict) for p in spec.get("parts", [])):
        fail("a character is an object, and so is every part")
    if "kit" in spec:
        spec = mix(spec)
    base_name = spec.get("base", "chibi")
    if not NAME.fullmatch(base_name):
        fail("base must be a plain name")
    base = json.loads((SKILL / "bases" / f"{base_name}.json").read_text())
    if spec.pop("bonesOnly", False):  # a cut character keeps the skeleton and brings every part itself
        base = {**base, "parts": []}
    drop = set(spec.get("drop", []))
    parts = [p for p in base["parts"] if p.get("group") not in drop] + spec.get("parts", [])
    if len(parts) > MAX_PARTS:
        fail(f"more than {MAX_PARTS} parts")
    if sum(len(p.get("line") or p.get("poly") or []) for p in parts) > MAX_TOTAL_POINTS:  # drawing time grows with points
        fail(f"more than {MAX_TOTAL_POINTS} points")
    bones = {**base["bones"], **spec.get("bones", {})}
    colors = {**base["colors"], **spec.get("colors", {})}
    for part in parts:
        if part.get("tone") not in (None, 0, 1, 2):
            fail("tone is 0, 1 or 2")
        if part.get("bone") not in bones:
            fail(f"unknown bone: {part.get('bone')!r}")
    for name, ramp in colors.items():
        if not isinstance(ramp, list) or len(ramp) != 3:
            fail(f"colour {name} wants [dark, mid, light]")
        colors[name] = [rgb(c) for c in ramp]
    return {**base, **spec, "bones": bones, "colors": colors, "parts": parts}


# ---- posing -------------------------------------------------------------------------------------

def mat(rot=0.0, dx=0.0, dy=0.0, pivot=(0, 0), sx=1.0, sy=1.0):
    """Rotate (degrees, clockwise on screen) and scale about `pivot`, then move by (dx, dy)."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    px, py = pivot
    a = np.array([[c * sx, -s * sy, 0], [s * sx, c * sy, 0], [0, 0, 1]], float)
    a[0, 2] = px + dx - a[0, 0] * px - a[0, 1] * py
    a[1, 2] = py + dy - a[1, 0] * px - a[1, 1] * py
    return a


def apply(m, pts):
    p = np.asarray(pts, float)
    return p @ m[:2, :2].T + m[:2, 2]


def world(bones, pose):
    out = {}

    def of(name, seen=()):
        if name not in out:
            if name in seen:
                fail(f"bone loop at {name}")
            bone = bones[name]
            values = pose.get(name, {})
            local = mat(values.get("r", 0), values.get("x", 0), values.get("y", 0), bone["pivot"],
                        values.get("sx", 1), values.get("sy", 1))
            parent = bone.get("parent")
            out[name] = (of(parent, (*seen, name)) @ local) if parent else local
        return out[name]

    for name in bones:
        of(name)
    return out


def leg_ik(bones, pose, chain, target):
    """Set thigh and shin angles so the ankle reaches `target`, knee bending toward the front."""
    thigh, shin, foot = chain
    hip_rest, knee_rest, ankle_rest = (np.array(bones[n]["pivot"], float) for n in chain)
    parent = world(bones, pose)[bones[thigh]["parent"]]
    hip = apply(parent, [hip_rest])[0]
    a, b = np.linalg.norm(knee_rest - hip_rest), np.linalg.norm(ankle_rest - knee_rest)
    to = np.asarray(target, float) - hip
    dist = min(max(np.linalg.norm(to), abs(a - b) + 1e-3), a + b - 1e-3)
    aim = math.atan2(to[1], to[0])
    bend = math.acos(max(-1, min(1, (a * a + dist * dist - b * b) / (2 * a * dist))))
    thigh_angle = aim - bend  # screen y is down: subtracting puts the knee toward +x
    knee = hip + a * np.array([math.cos(thigh_angle), math.sin(thigh_angle)])
    shin_angle = math.atan2(*(hip + dist * np.array([math.cos(aim), math.sin(aim)]) - knee)[::-1])
    rest = lambda u, v: math.atan2(v[1] - u[1], v[0] - u[0])
    parent_angle = math.atan2(parent[1, 0], parent[0, 0])
    thigh_local = thigh_angle - rest(hip_rest, knee_rest) - parent_angle
    pose.setdefault(thigh, {})["r"] = math.degrees(thigh_local)
    pose.setdefault(shin, {})["r"] = math.degrees(shin_angle - rest(knee_rest, ankle_rest) - parent_angle - thigh_local)
    pose.setdefault(foot, {})["r"] = -math.degrees(shin_angle - rest(knee_rest, ankle_rest))  # sole stays flat


EASE = {"linear": lambda t: t, "in": lambda t: t * t, "out": lambda t: 1 - (1 - t) ** 2,
        "io": lambda t: t * t * (3 - 2 * t), "step": lambda t: 0.0}


def sample(clip, i):
    """The pose at frame i: numbers ease between keys, swaps hold from their key on."""
    keys = clip["keys"]
    before = [k for k in keys if k["f"] <= i] or keys[:1]
    after = [k for k in keys if k["f"] > i]
    a = before[-1]
    b = after[0] if after else (dict(keys[0], f=len(clip["ms"])) if clip.get("loop") else a)
    t = 0.0 if b["f"] <= a["f"] else EASE[b.get("ease", "io")]((i - a["f"]) / (b["f"] - a["f"]))
    pose, swap = {}, {}
    for k in before:
        swap.update(k.get("swap", {}))
    for bone in set(a.get("pose", {})) | set(b.get("pose", {})):
        va, vb = a.get("pose", {}).get(bone, {}), b.get("pose", {}).get(bone, {})
        for key in set(va) | set(vb):
            d = 1.0 if key in ("sx", "sy") else 0.0
            v = va.get(key, d) + (vb.get(key, d) - va.get(key, d)) * t
            pose.setdefault(bone, {})[key] = round(v) if key in ("x", "y") else v
    return pose, swap


# ---- drawing ------------------------------------------------------------------------------------

def scale2x(a):
    """Double a picture without blurring or new colours; corners stay sharp (the EPX rule)."""
    p = np.pad(a, ((1, 1), (1, 1), (0, 0)), mode="edge")
    same = lambda x, y: (x == y).all(axis=-1)
    up, down, left, right = p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]
    out = np.repeat(np.repeat(a, 2, axis=0), 2, axis=1)
    for row, col, v, h, not_v, not_h in ((0, 0, up, left, down, right), (0, 1, up, right, down, left),
                                         (1, 0, down, left, up, right), (1, 1, down, right, up, left)):
        take = same(v, h) & ~same(h, not_v) & ~same(v, not_h)
        out[row::2, col::2][take] = v[take]
    return out


def recolor(piece, swaps):
    """Move a whole colour family: each [from, to] takes every shade near `from`'s hue and strength to `to`,
    keeping how light or dark it was against `from`, so the drawn shading survives. A third number widens
    the family to that many degrees of hue, for highlights and streaks that would be left behind."""
    colours, index = np.unique(piece[..., :3].reshape(-1, 3), axis=0, return_inverse=True)
    out = colours.copy()
    for i, colour in enumerate(colours):
        h, sat, val = colorsys.rgb_to_hsv(*(colour / 255))
        for pair in swaps[:8]:
            src, dst = (colorsys.rgb_to_hsv(*(v / 255 for v in rgb(x))) for x in pair[:2])
            reach, strength = (number(pair[2], 60) / 360, 0.45) if len(pair) > 2 else (0.035, 0.22)
            turn = (h - src[0] + 0.5) % 1 - 0.5
            if abs(turn) <= reach and abs(sat - src[1]) <= strength and val > 0.12:  # near-black stays ink
                new = colorsys.hsv_to_rgb((dst[0] + turn) % 1, min(1, sat * dst[1] / max(src[1], 0.05)),
                                          min(1, val * dst[2] / max(src[2], 0.05)))
                out[i] = [round(v * 255) for v in new]
                break
    return np.dstack([out[index.ravel()].reshape(piece.shape[:2] + (3,)), piece[..., 3]]).astype(np.uint8)


def cut_piece(c, art_dir: Path):
    """One body part lifted from a drawing: the pixels inside `poly`, minus `not`, with `fill` painting the
    patch another part was covering from the nearest pixels. Returned 8x, ready to turn cleanly."""
    if not isinstance(c.get("file"), str) or not FILE.fullmatch(c["file"]):
        fail("cut.file is a plain .png name")
    x, y, w, h = (int(number(v, 4096)) for v in c["cell"])
    if not (0 < w <= 256 and 0 < h <= 256):
        fail("cut.cell is at most 256x256")
    with Image.open(art_dir / c["file"]) as im:
        art = np.array(im.convert("RGBA").crop((x, y, x + w, y + h)))

    def inside(polys):
        out = np.zeros((h, w), bool)
        for poly in polys:
            out |= raster(outline_points({"poly": poly}), np.eye(3), (w, h))
        return out

    solid = art[..., 3] > 127
    own = solid & inside([c["poly"]]) & ~inside(c.get("not", []))
    if c.get("skip"):  # colours that are not the body, such as an aura drawn around it
        for colour in c["skip"]:
            own &= ~(art[..., :3] == rgb(colour)).all(axis=-1)
    piece = np.where(own[..., None], art, 0).astype(np.uint8)
    hole = inside(c.get("fill", [])) & ~own
    for _ in range(64):
        if not hole.any() or not own.any():
            break
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            take = hole & shift(own, dx, dy)
            piece[take], own, hole = shift(piece, dx, dy)[take], own | take, hole & ~take
    piece[..., 3] = np.where(own, 255, 0)
    if c.get("recolor"):  # `keep` holds bare skin: a fist's pink shading must not follow a red outfit
        piece = np.where(inside(c.get("keep", []))[..., None], piece, recolor(piece, c["recolor"]))
    for _ in range(3):
        piece = scale2x(piece)
    return piece


def paste(canvas, piece, m):
    """Place an 8x piece through `m` (part pixels to canvas), sampling backwards so turns leave no holes."""
    h, w = piece.shape[0] // 8, piece.shape[1] // 8
    box = apply(m, [(0, 0), (w, 0), (0, h), (w, h)])
    x0, y0 = np.clip(np.floor(box.min(axis=0)).astype(int), 0, (canvas.shape[1], canvas.shape[0]))
    x1, y1 = np.clip(np.ceil(box.max(axis=0)).astype(int) + 1, 0, (canvas.shape[1], canvas.shape[0]))
    ys, xs = np.mgrid[y0:y1, x0:x1]
    uv = apply(np.linalg.inv(m), np.stack([xs + 0.5, ys + 0.5], axis=-1).reshape(-1, 2)) * 8
    u, v = (np.floor(uv[:, i]).astype(int) for i in (0, 1))
    ok = (u >= 0) & (v >= 0) & (u < piece.shape[1]) & (v < piece.shape[0])
    px = np.zeros((len(u), 4), np.uint8)
    px[ok] = piece[v[ok], u[ok]]
    px = px.reshape(y1 - y0, x1 - x0, 4)
    drawn = px[..., 3] > 0
    canvas[y0:y1, x0:x1][drawn] = px[drawn]
    mask = np.zeros(canvas.shape[:2], bool)
    mask[y0:y1, x0:x1] = drawn
    return mask



def outline_points(part):
    """A part's shape as polygons in design space."""
    if "poly" in part:
        pts = part["poly"]
        if not 3 <= len(pts) <= MAX_POINTS:
            fail("a poly wants 3 to 200 points")
        return [[(number(x), number(y)) for x, y in pts]]
    if "ellipse" in part:
        cx, cy, rx, ry = (number(v) for v in part["ellipse"])
        return [[(cx + rx * math.cos(t), cy + ry * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 40)[:-1]]]
    if "line" in part:  # [[x, y], ...] with a width: a limb, a strap, a blade
        pts = [np.array([number(x), number(y)]) for x, y in part["line"][:MAX_POINTS]]
        w = number(part.get("w", 2), 60)
        polys = [[tuple(p + w / 2 * np.array([math.cos(t), math.sin(t)])) for t in np.linspace(0, 2 * math.pi, 16)]
                 for p in (pts if part.get("round", True) else [])]
        for p, q in zip(pts, pts[1:]):
            n = np.array([p[1] - q[1], q[0] - p[0]])
            n = n / (np.linalg.norm(n) or 1) * w / 2
            polys.append([tuple(p + n), tuple(q + n), tuple(q - n), tuple(p - n)])
        return polys
    return []


def raster(polys, m, size):
    """A boolean mask of the whole canvas; only the shape's own box is drawn, so many small parts stay fast."""
    w, h = size
    out = np.zeros((h, w), bool)
    moved = [apply(m, p) for p in polys]
    if not moved:
        return out
    every = np.vstack(moved)
    x0, y0 = np.clip(np.floor(every.min(axis=0)).astype(int), 0, (w, h))
    x1, y1 = np.clip(np.ceil(every.max(axis=0)).astype(int) + 1, 0, (w, h))
    if x1 <= x0 or y1 <= y0:
        return out
    im = Image.new("1", (int(x1 - x0) * SS, int(y1 - y0) * SS))
    draw = ImageDraw.Draw(im)
    for poly in moved:
        draw.polygon([tuple(v) for v in (poly - (x0, y0)) * SS], fill=1)
    a = np.asarray(im, dtype=np.uint8).reshape(y1 - y0, SS, x1 - x0, SS)
    out[y0:y1, x0:x1] = a.sum(axis=(1, 3)) >= SS * SS // 2
    return out


def shift(mask, dx, dy):
    """mask[y + dy, x + dx], zero outside."""
    out = np.zeros_like(mask)
    h, w = mask.shape[:2]
    out[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)] = mask[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)]
    return out


def grow(mask):
    return mask | shift(mask, 1, 0) | shift(mask, -1, 0) | shift(mask, 0, 1) | shift(mask, 0, -1)


def stamp(canvas, painted, part, colors, m):
    """Letter pixel art (eyes, mouths, badges), sampled backwards so a turned stamp has no holes."""
    s = part["stamp"]
    rows, key = s["rows"], {k: rgb(v) for k, v in s["key"].items()}
    if not rows or len(rows) > 64 or any(len(r) > 64 for r in rows):
        fail("a stamp is at most 64x64")
    x0, y0 = (number(v) for v in s["at"])
    corners = apply(m, [(x0, y0), (x0 + 64, y0), (x0, y0 + len(rows)), (x0 + max(map(len, rows)), y0 + len(rows))])
    inv = np.linalg.inv(m)
    h, w = painted.shape
    for y in range(max(0, int(corners[:, 1].min()) - 1), min(h, int(corners[:, 1].max()) + 2)):
        for x in range(max(0, int(corners[:, 0].min()) - 1), min(w, int(corners[:, 0].max()) + 2)):
            u, v = apply(inv, [(x + 0.5, y + 0.5)])[0]
            col, row = int(math.floor(u - x0)), int(math.floor(v - y0))
            if 0 <= row < len(rows) and 0 <= col < len(rows[row]) and rows[row][col] in key:
                canvas[y, x] = (*key[rows[row][col]], 255)
                painted[y, x] = True


def draw_frame(spec, pose, swap, size, origin, flash=0.0):
    """One posed frame. Parts paint by z; each gets cel shading from its own edges and an inner line
    where it sits over another group; the whole figure gets the outline last."""
    w, h = size
    ink = rgb(spec.get("outline", "#14121d"))
    canvas = np.zeros((h, w, 4), np.uint8)
    group_at = np.full((h, w), "", dtype=object)
    bones = world(spec["bones"], pose)
    move = mat(dx=origin[0], dy=origin[1])
    part_masks = {}
    for part in sorted(spec["parts"], key=lambda p: p.get("z", 0)):
        slot = part.get("slot")
        if slot and part.get("variant") != swap.get(slot, spec.get("default", {}).get(slot)):
            continue
        m = move @ bones[part["bone"]]
        if "cut" in part:
            c = part["cut"]
            cache = spec["_pieces"]
            if id(part) not in cache:
                cache[id(part)] = cut_piece(c, spec["_art"])
            at = mat(dx=number(c["at"][0]), dy=number(c["at"][1]))
            if c.get("r"):  # a part drawn leaning (a recoiling head) is stood back up about `pivot`
                at = at @ mat(number(c["r"]), pivot=tuple(number(v) for v in c["pivot"]))
            group_at[paste(canvas, cache[id(part)], m @ at)] = part.get("group", part["bone"])
            continue
        if "stamp" in part:
            painted = canvas[..., 3] > 0
            stamp(canvas, painted, part, spec["colors"], m)
            continue
        mask = raster(outline_points(part), m, size)
        if part.get("clip"):  # a fold or highlight that stays inside its group's shape
            mask &= part_masks.get(part["clip"], np.zeros_like(mask))
        if not mask.any():
            continue
        group = part.get("group", part["bone"])
        part_masks[group] = part_masks.get(group, np.zeros_like(mask)) | mask
        ramp = spec["colors"].get(part.get("color")) or fail(f"unknown colour: {part.get('color')!r}")
        if part.get("line", True) and not part.get("clip"):
            edge = grow(mask) & ~mask & (canvas[..., 3] > 0) & (group_at != group)
            canvas[edge] = (*ink, 255)
        tone = part.get("tone")
        if tone is None:
            k = int(number(part.get("shade", 3), 12))
            canvas[mask] = (*ramp[1], 255)
            if k:  # light from the upper front: dark along the lower back edge, a 1 px light rim on top
                canvas[mask & ~shift(mask, -k, k)] = (*ramp[0], 255)
                canvas[mask & ~shift(mask, 1, -2) & shift(mask, -k, k)] = (*ramp[2], 255)
        else:
            canvas[mask] = (*ramp[int(tone)], 255)
        group_at[mask] = group
    body = canvas[..., 3] > 0
    line = grow(body)
    ring = (grow(line) if spec.get("outlineWidth", 2) > 1 else line) & ~body
    if spec.get("_art"):  # drawn pieces carry their own outline: only close the edges a turn or a cut opened
        ring = grow(body & (canvas[..., :3].sum(axis=-1, dtype=int) > 150)) & ~body
    canvas[ring] = (*ink, 255)
    if flash:
        lit = canvas[..., 3] > 0
        lit &= ~ring
        canvas[lit, :3] = (canvas[lit, :3] * (1 - flash) + 255 * flash).astype(np.uint8)
    return canvas


def render_clip(spec, clip, size, origin):
    frames = []
    for i in range(len(clip["ms"])):
        pose, swap = sample(clip, i)
        swap = {k: spec.get("swaps", {}).get(v, v) for k, v in swap.items()}
        chains = spec.get("legs", [])
        if chains and not clip.get("airborne"):
            feet = pose.pop("feet", {})
            for n, chain in enumerate(chains):
                rest = spec["bones"][chain[2]]["pivot"]
                off = (feet.get("x0" if n == 0 else "x1", 0), feet.get("y0" if n == 0 else "y1", 0))
                leg_ik(spec["bones"], pose, chain, (rest[0] + off[0], rest[1] + off[1]))
        pose.pop("feet", None)
        flash = pose.pop("fx", {}).get("flash", 0)
        up = 70 if clip.get("settle") else 0  # room for a body that turns below the ground before it is rested
        frame = draw_frame(spec, pose, swap, size, (origin[0], origin[1] - up), flash)
        if clip.get("settle"):  # a fall or a jump landing: rest the lowest pixel on the ground
            low = np.nonzero(frame[..., 3])[0].max() + 1
            frame = shift(frame, 0, low + clip.get("lift", [0] * 99)[i] - origin[1] - spec["anchor"][1] - 1 - int(spec.get("outlineWidth", 2) > 1))
        frames.append(frame)
    return frames


# ---- packing and checks -------------------------------------------------------------------------

def pack(frames, anchor_x, ground, columns=6, pad=3):
    """Equal frames, anchor at the bottom centre of each (the game pins bottom-centre to the ground)."""
    union = np.any([f[..., 3] > 0 for f in frames], axis=0)
    ys, xs = np.nonzero(union)
    half = max(anchor_x - xs.min(), xs.max() + 1 - anchor_x) + pad
    top, bottom = ys.min() - pad, max(ground, ys.max() + 1)  # no padding under the feet
    fw, fh = int(half * 2), int(bottom - top)
    cells = []
    for f in frames:
        cell = Image.new("RGBA", (fw, fh))
        cell.paste(Image.fromarray(f), (int(half - anchor_x), int(-top)))
        cells.append(cell)
    cols = min(columns, len(cells), max(1, 1024 // fw))
    sheet = Image.new("RGBA", (fw * cols, fh * math.ceil(len(cells) / cols)))
    rects = []
    for i, cell in enumerate(cells):
        x, y = (i % cols) * fw, (i // cols) * fh
        sheet.paste(cell, (x, y))
        rects.append([x, y, fw, fh])
    return sheet, cells, rects


def preview(cells, ms, path, scale):
    big = []
    for c in cells:
        bg = Image.new("RGBA", c.size, (58, 56, 72, 255))
        bg.alpha_composite(c)
        big.append(bg.resize((c.width * scale, c.height * scale), Image.NEAREST).convert("P", dither=Image.Dither.NONE))
    big[0].save(path, save_all=True, append_images=big[1:], duration=ms, loop=0, disposal=2)


def contact(rows, path, scale=3):
    w = max(sum(c.width for c in cells) for cells in rows) * scale
    h = sum(cells[0].height for cells in rows) * scale
    out = Image.new("RGBA", (w, h), (58, 56, 72, 255))
    y = 0
    for cells in rows:
        for i, c in enumerate(cells):
            out.alpha_composite(c.resize((c.width * scale, c.height * scale), Image.NEAREST), (i * c.width * scale, y))
        y += cells[0].height * scale
    out.save(path)


def check(spec, name, frames, clip, ground):
    """What a picture review misses: feet off the ground, frozen frames, a figure touching the canvas."""
    problems = []
    for i, f in enumerate(frames):
        ys, xs = np.nonzero(f[..., 3])
        if not len(ys):
            problems.append(f"{name} frame {i}: empty")
            continue
        if not clip.get("airborne") and abs(int(ys.max()) + 1 - ground) > 1:
            problems.append(f"{name} frame {i}: lowest pixel is {int(ys.max()) + 1 - ground:+d} px from the ground")
        if xs.min() == 0 or ys.min() == 0 or xs.max() == f.shape[1] - 1 or ys.max() == f.shape[0] - 1:
            problems.append(f"{name} frame {i}: cut off at the canvas edge")
    if len({f.tobytes() for f in frames}) < max(2, len(frames) // 3):
        problems.append(f"{name}: the animation barely moves")
    return problems


def luau(atlas, name):
    """The clips as a Luau table in the frame-rect shape a Roblox ImageLabel player reads."""
    out = [f"-- {name}: upload each sheet, then set its assetId", "return {"]
    for clip, c in atlas.items():
        out += [f"\t{clip} = {{", '\t\tassetId = "",', f"\t\tsheetSize = Vector2.new({c['size'][0]}, {c['size'][1]}),",
                f"\t\tlooped = {str(c['loop']).lower()},"]
        if c["hitFrame"] is not None:
            out.append(f"\t\thitFrame = {c['hitFrame']},")
        out.append("\t\tframes = {")
        out += [f"\t\t\t{{ name = \"{clip}_{i + 1}\", offset = Vector2.new({x}, {y}), size = Vector2.new({w}, {h}), "
                f"duration = {f['duration']:.4f} }}," for i, f in enumerate(c["frames"]) for x, y, w, h in [f["rect"]]]
        out += ["\t\t},", "\t},"]
    return "\n".join(out + ["}", ""])


def render(path: Path, out: Path, names=None, scale=4, art: Path | None = None) -> dict:
    spec = load(path)
    cuts = sum("cut" in p for p in spec["parts"])
    if cuts > MAX_CUTS:  # each piece is held at 8x in memory
        fail(f"more than {MAX_CUTS} cut parts")
    spec["_art"], spec["_pieces"] = (art or path.parent) if cuts else None, {}
    clips = json.loads((SKILL / "clips.json").read_text())
    wanted = names or ["idle", "attack", "hit", "death"]
    out.mkdir(parents=True)
    ax, ay = spec["anchor"]
    size, origin = (360, 260), (180 - ax, 220 - ay)  # room for a long blade lying down
    ground = 220 + int(spec.get("outlineWidth", 2) > 1) + 1  # outline rows under the sole
    atlas, rows, problems = {}, [], []
    for name in wanted:
        clip = clips[name]
        if name == "attack":
            clip = clips[f"attack_{spec.get('attack', 'punch')}"]
        frames = render_clip(spec, clip, size, origin)
        problems += check(spec, name, frames, clip, ground)
        anchor = 180
        if spec.get("facing") == "left":  # enemies face the heroes
            frames, anchor = [f[:, ::-1] for f in frames], size[0] - 180
        sheet, cells, rects = pack(frames, anchor, ground)
        if name == "idle" and cover_check(np.array(cells[0]))["bare"]:
            problems.append("idle: the torso reads as bare skin; dress the character (content-safety)")
        sheet.save(out / f"{name}.png")
        preview(cells, clip["ms"], out / f"{name}.gif", scale)
        rows.append(cells)
        atlas[name] = {"sheet": f"{name}.png", "size": list(sheet.size), "loop": bool(clip.get("loop")),
                       "hitFrame": clip.get("hitFrame"), "frames": [{"rect": r, "duration": d / 1000}
                                                                    for r, d in zip(rects, clip["ms"])]}
        if max(sheet.size) > 1024:
            problems.append(f"{name}: sheet {sheet.size} is over Roblox's 1024 px")
    contact(rows, out / "contact.png")
    poses = {"idle": (0,), "attack": (3, 6), "hit": (1,), "death": (-1,)}  # one picture a reviewer can read
    keys = [c[i] for n, c in zip(wanted, rows) for i in poses.get(n, (0,))]
    strip = Image.new("RGBA", (sum(c.width for c in keys), max(c.height for c in keys)), (58, 56, 72, 255))
    x = 0
    for c in keys:
        strip.alpha_composite(c, (x, strip.height - c.height))
        x += c.width
    strip.resize((strip.width * 3, strip.height * 3), Image.NEAREST).save(out / "key.png")
    report = {"character": spec.get("name", path.stem), "problems": problems}
    (out / "atlas.json").write_text(json.dumps(atlas, indent=1))
    (out / "clips.luau").write_text(luau(atlas, re.sub(r"[^A-Za-z0-9_ -]", "", str(report["character"]))[:60]))
    (out / "check.json").write_text(json.dumps(report, indent=1))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("character", type=Path)
    p.add_argument("--out", type=Path, required=True, help="a new folder")
    p.add_argument("--clips", help="comma list; default all")
    p.add_argument("--scale", type=int, default=4, help="preview GIF scale")
    p.add_argument("--art", type=Path, help="folder of the drawings a cut character takes its parts from")
    a = p.parse_args()
    try:
        report = render(a.character, a.out, a.clips.split(",") if a.clips else None, a.scale, a.art)
    except Exception as error:  # the file is written by an agent: any fault in it is a plain message
        sys.exit(f"error: {type(error).__name__}: {error}")
    print(json.dumps(report))
    sys.exit(1 if report["problems"] else 0)


if __name__ == "__main__":
    main()
