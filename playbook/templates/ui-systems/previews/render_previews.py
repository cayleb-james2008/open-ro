#!/usr/bin/env python3
"""Offline rasterizer for flattened Roblox-GUI JSON -> PNG previews.

The Lune verifier flattens each template instance tree into one JSON per page
(absolute rects, clip rects, fills, strokes, text, art hints, in draw order).
This script paints them with Pillow, supersampled 2x, and can lay many pages
out as contact sheets or check every text node for overflow with real fonts.

    python3 render_previews.py render <page.json> <out.png>
    python3 render_previews.py sheet  <manifest.json> <outdir>
    python3 render_previews.py check  <page.json> [<page.json> ...]

Fonts (OFL, see fonts/OFL.txt): Fredoka stands in for Roblox FredokaOne,
Montserrat stands in for Gotham.

Pictures are never drawn here. `art.kind` loads ../assets/icons/<kind>.png
(variants <kind>_<n>.png picked by seed), kinds starting plaque_/header_ribbon
or close_badge load ../assets/ui/<kind>.png, `art.src` / `image.src` are
paths relative to ui-systems/. A missing PNG is a hard error (exit 3).
Provenance of every PNG: ../assets/PROVENANCE.md.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

SS = 2  # supersample factor
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")
FREDOKA = os.path.join(FONT_DIR, "Fredoka[wdth,wght].ttf")
MONTSERRAT = os.path.join(FONT_DIR, "Montserrat[wght].ttf")

# Roblox font name -> (file, variation axes in the file's axis order)
FONT_MAP = {
    "FredokaOne": (FREDOKA, [600, 100]),
    "Fredoka": (FREDOKA, [600, 100]),
    "GothamBlack": (MONTSERRAT, [900]),
    "GothamBold": (MONTSERRAT, [700]),
    "GothamSemibold": (MONTSERRAT, [600]),
    "GothamMedium": (MONTSERRAT, [500]),
    "Gotham": (MONTSERRAT, [400]),
}
DEFAULT_FONT = "GothamMedium"

RICH_TAG = re.compile(r"</?(?:b|i|u|s|font|stroke|uppercase|uc|smallcaps|sc|mark|br)\b[^>]*/?>", re.I)


# --------------------------------------------------------------------------
# fonts and text layout (shared by render and check)
# --------------------------------------------------------------------------

def _load_font(name: str, px: float) -> ImageFont.FreeTypeFont:
    path, axes = FONT_MAP.get(name, FONT_MAP[DEFAULT_FONT])
    f = ImageFont.truetype(path, max(1, int(round(px))))
    try:
        f.set_variation_by_axes(axes)
    except Exception:
        pass
    return f


@lru_cache(maxsize=None)
def _line_ratio(name: str) -> tuple[float, float]:
    """(em px per 1px of Roblox TextSize, ascent fraction of the line).

    Roblox TextSize is the height of one line of text, so the font is scaled
    until ascent+descent equals TextSize.
    """
    f = _load_font(name, 200)
    asc, desc = f.getmetrics()
    return 200.0 / (asc + desc), asc / (asc + desc)


@lru_cache(maxsize=4096)
def font_for(name: str, text_size: float, scale: int = 1) -> ImageFont.FreeTypeFont:
    ratio, _ = _line_ratio(name)
    return _load_font(name, text_size * ratio * scale)


def text_width(name: str, size: float, s: str) -> float:
    """Width in 1x px, measured at 4x for sub-pixel accuracy."""
    if not s:
        return 0.0
    return font_for(name, size, 4).getlength(s) / 4.0


def clean_text(s: str) -> str:
    return RICH_TAG.sub("", s or "")


def wrap_lines(name: str, size: float, s: str, width: float, wrapped: bool):
    """Return (lines, broken_word_width_or_0). Roblox-style word wrap."""
    out, broke = [], 0.0
    for para in s.split("\n"):
        if not wrapped:
            out.append(para)
            continue
        words = para.split(" ")
        cur = ""
        for w in words:
            trial = w if cur == "" else cur + " " + w
            if text_width(name, size, trial) <= width + 0.5 or cur == "" and text_width(name, size, w) <= width + 0.5:
                cur = trial
                continue
            if cur:
                out.append(cur)
                cur = ""
            ww = text_width(name, size, w)
            if ww > width + 0.5:  # word longer than the box: Roblox breaks it by character
                broke = max(broke, ww)
                piece = ""
                for ch in w:
                    if piece and text_width(name, size, piece + ch) > width + 0.5:
                        out.append(piece)
                        piece = ch
                    else:
                        piece += ch
                cur = piece
            else:
                cur = w
        out.append(cur)
    return out, broke


# --------------------------------------------------------------------------
# colour and mask helpers
# --------------------------------------------------------------------------

def clamp8(v):
    return max(0, min(255, int(round(v))))


def shade(c, f):
    return tuple(clamp8(x * f) for x in c[:3])


def mix(a, b, t):
    return tuple(clamp8(a[i] + (b[i] - a[i]) * t) for i in range(3))


def lighten(c, t):
    return mix(c, (255, 255, 255), t)


def rgba_of(c, a=255):
    return (c[0], c[1], c[2], a)


def rr_mask(size, box, radius):
    """L mask with an anti-alias-friendly rounded rect (box in mask px, float)."""
    m = Image.new("L", size, 0)
    x0, y0, x1, y1 = box
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return m
    r = max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    ImageDraw.Draw(m).rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=r, fill=255)
    return m


def apply_alpha(img: Image.Image, mask: Image.Image, mult: float = 1.0) -> Image.Image:
    a = np.asarray(img.getchannel("A"), dtype=np.float32)
    m = np.asarray(mask, dtype=np.float32) / 255.0
    out = img.copy()
    out.putalpha(Image.fromarray(np.clip(a * m * mult, 0, 255).astype(np.uint8)))
    return out


def solid_layer(size, rgba):
    c = [int(v) for v in rgba][:4]
    return Image.new("RGBA", size, tuple(c + [255] * (4 - len(c))))


def gradient_layer(size, origin, rect, rotation, stops):
    """Roblox UIGradient: rotation in degrees, evaluated in the node's UV space."""
    W, H = size
    ox, oy = origin
    x, y, w, h = rect
    xs = (np.arange(W, dtype=np.float32) + 0.5 + ox - x) / max(w, 1e-3)
    ys = (np.arange(H, dtype=np.float32) + 0.5 + oy - y) / max(h, 1e-3)
    u, v = np.meshgrid(xs, ys)
    th = math.radians(rotation or 0.0)
    t = 0.5 + (u - 0.5) * math.cos(th) + (v - 0.5) * math.sin(th)
    t = np.clip(t, 0.0, 1.0)
    st = sorted(stops, key=lambda s: s[0])
    pos = np.array([s[0] for s in st], dtype=np.float32)
    out = np.zeros((H, W, 4), dtype=np.float32)
    for ch in range(4):
        vals = np.array([float(s[1][ch]) if len(s[1]) > ch else 255.0 for s in st], dtype=np.float32)
        out[..., ch] = np.interp(t, pos, vals)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def vgrad(size, top, bottom, a=255):
    W, H = size
    t = np.linspace(0, 1, max(H, 1), dtype=np.float32)[:, None]
    arr = np.zeros((H, W, 4), dtype=np.float32)
    for i in range(3):
        arr[..., i] = top[i] + (bottom[i] - top[i]) * t
    arr[..., 3] = a
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


# --------------------------------------------------------------------------
# images: art icons and ImageLabel pictures come from image-generated PNGs
# --------------------------------------------------------------------------
# owner(2026-12-17): "Make sure you're generating icons by using image generation, don't try to SVG them to life."
# Nothing here draws an icon. Missing PNGs are a hard error.

UI_ROOT = os.path.dirname(HERE)  # playbook/templates/ui-systems
ASSETS = os.path.join(UI_ROOT, "assets")
UI_KINDS = ("plaque_", "close_badge", "header_ribbon")


class MissingAsset(Exception):
    pass


@lru_cache(maxsize=256)
def load_png(path: str) -> Image.Image:
    if not os.path.isfile(path):
        raise MissingAsset(f"missing image asset: {path}")
    return Image.open(path).convert("RGBA")


def resolve_src(src: str) -> str:
    return src if os.path.isabs(src) else os.path.join(UI_ROOT, src)


def resolve_art(art) -> tuple[str, bool]:
    """(absolute png path, is_ui_piece). Variants <kind>_<n>.png are picked by seed."""
    if art.get("src"):
        return resolve_src(art["src"]), False
    kind = art.get("kind") or "item"
    if kind.startswith(UI_KINDS):
        return os.path.join(ASSETS, "ui", kind + ".png"), True
    folder = os.path.join(ASSETS, "icons")
    choices = sorted(f for f in (os.listdir(folder) if os.path.isdir(folder) else [])
                     if f == kind + ".png" or re.fullmatch(re.escape(kind) + r"_\d+\.png", f))
    if not choices:
        raise MissingAsset(f"missing icon for art.kind={kind!r}: expected {folder}/{kind}.png")
    return os.path.join(folder, choices[int(art.get("seed", 0)) % len(choices)]), False


def tint(img: Image.Image, rgba) -> Image.Image:
    """Roblox ImageColor3 (multiply) x (1 - ImageTransparency)."""
    if not rgba:
        return img
    r, g, b = (float(v) / 255.0 for v in rgba[:3])
    a = float(rgba[3]) / 255.0 if len(rgba) > 3 else 1.0
    if (r, g, b, a) == (1.0, 1.0, 1.0, 1.0):
        return img
    arr = np.asarray(img, dtype=np.float32) * np.array([r, g, b, a], dtype=np.float32)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def fit_size(sw, sh, w, h, cover=False):
    s = max(w / sw, h / sh) if cover else min(w / sw, h / sh)
    return max(1, int(round(sw * s))), max(1, int(round(sh * s)))


def nine_slice(img: Image.Image, w: int, h: int, center, scale: float) -> Image.Image:
    sw, sh = img.size
    x0, y0, x1, y1 = (int(v) for v in center)
    L, T, R, B = x0, y0, sw - x1, sh - y1
    dl, dt, dr, db = (max(0, int(round(v * scale))) for v in (L, T, R, B))
    k = min(1.0, w / max(1, dl + dr), h / max(1, dt + db))  # corners shrink if the box is too small
    dl, dr, dt, db = int(dl * k), int(dr * k), int(dt * k), int(db * k)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    xs_s, xs_d = [0, L, x1, sw], [0, dl, w - dr, w]
    ys_s, ys_d = [0, T, y1, sh], [0, dt, h - db, h]
    for i in range(3):
        for j in range(3):
            sbox = (xs_s[i], ys_s[j], xs_s[i + 1], ys_s[j + 1])
            dw, dh = xs_d[i + 1] - xs_d[i], ys_d[j + 1] - ys_d[j]
            if sbox[2] <= sbox[0] or sbox[3] <= sbox[1] or dw <= 0 or dh <= 0:
                continue
            out.alpha_composite(img.crop(sbox).resize((dw, dh), Image.LANCZOS), (xs_d[i], ys_d[j]))
    return out


def place_image(size, origin, rect, img, scale_type="Stretch", slice_center=None, slice_scale=1.0, tile_size=None):
    """Lay img out inside rect (SS px) per Roblox ScaleType; return a region-sized RGBA layer."""
    rx0, ry0 = origin
    x, y, w, h = rect
    W, H = max(1, int(round(w))), max(1, int(round(h)))
    st = (scale_type or "Stretch").capitalize()
    if st == "Slice" and slice_center:
        pic = nine_slice(img, W, H, slice_center, slice_scale * SS)
    elif st in ("Fit", "Crop"):
        tw, th = fit_size(img.width, img.height, W, H, cover=(st == "Crop"))
        pic = img.resize((tw, th), Image.LANCZOS)
        if st == "Crop":
            l, t = (tw - W) // 2, (th - H) // 2
            pic = pic.crop((l, t, l + W, t + H))
    elif st == "Tile":
        pic = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        tw = max(1, int(round((tile_size[0] if tile_size else img.width) * SS)))
        th = max(1, int(round((tile_size[1] if tile_size else img.height) * SS)))
        tiled = img.resize((tw, th), Image.LANCZOS)
        for ty in range(0, H, th):
            for tx in range(0, W, tw):
                pic.alpha_composite(tiled, (tx, ty))
    else:
        pic = img.resize((W, H), Image.LANCZOS)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    px = int(round(x + (w - pic.width) / 2 - rx0))
    py = int(round(y + (h - pic.height) / 2 - ry0))
    layer.alpha_composite(pic, (max(0, px), max(0, py)), (max(0, -px), max(0, -py)))
    return layer


# --------------------------------------------------------------------------
# page rendering
# --------------------------------------------------------------------------

def paint_backdrop(W, H, rgba, seed_str):
    c = np.array(rgba[:3], dtype=np.float32)
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = xs / W, ys / H
    base = c[None, None, :] * (1.15 - 0.65 * v)[..., None]
    d = np.sqrt(((u - 0.5) * 1.3) ** 2 + (v - 0.38) ** 2)
    glow = np.clip(1.0 - d / 0.75, 0, 1) ** 2
    hi = np.minimum(c * 2.2 + 25, 255)
    img = base + (hi - base) * (glow[..., None] * 0.35)
    vig = np.clip(1.0 - (np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) - 0.35) * 1.2, 0.35, 1.0)
    img = img * vig[..., None]
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    # soft out-of-focus scene shapes
    rng = random.Random(seed_str)
    blobs = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blobs)
    for _ in range(9):
        cx, cy, r = rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.04, 0.16) * W
        col = lighten(tuple(int(x) for x in c), rng.uniform(0.15, 0.45))
        bd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rgba_of(col, rng.randint(25, 60)))
    for _ in range(5):
        x0 = rng.uniform(-0.2, 1.0) * W
        bd.polygon([(x0, 0), (x0 + W * 0.05, 0), (x0 + W * 0.25, H), (x0 + W * 0.2, H)],
                   fill=(255, 255, 255, rng.randint(6, 14)))
    out.alpha_composite(blobs.filter(ImageFilter.GaussianBlur(W * 0.02)))
    return out


def _isect(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None


def layout_text(node):
    """Return (font name, size, lines[(str, x, baseline, width)], placeholder alpha mult)."""
    t = node["text"]
    s = clean_text(t.get("value", ""))
    name = t.get("font") or DEFAULT_FONT
    size = float(t.get("size") or 14)
    x, y, w, h = node["x"], node["y"], node["w"], node["h"]
    wrapped = bool(t.get("wrapped"))
    if t.get("scaled"):
        size = min(size if t.get("size") else 100, h)
        while size > 6:
            lines, _ = wrap_lines(name, size, s, w, wrapped)
            if len(lines) * size <= h and max((text_width(name, size, l) for l in lines), default=0) <= w:
                break
            size -= 1
    lines, _ = wrap_lines(name, size, s, w, wrapped)
    _, asc = _line_ratio(name)
    total = len(lines) * size
    ya = t.get("yAlign", "Center")
    y0 = y if ya == "Top" else (y + h - total if ya == "Bottom" else y + (h - total) / 2)
    xa = t.get("xAlign", "Center")
    out = []
    for i, ln in enumerate(lines):
        lw = text_width(name, size, ln)
        lx = x if xa == "Left" else (x + w - lw if xa == "Right" else x + (w - lw) / 2)
        out.append((ln, lx, y0 + i * size + asc * size, lw))
    return name, size, out


def paint_node(canvas: Image.Image, node, W, H):
    S = SS
    x, y, w, h = (float(node.get(k, 0)) for k in ("x", "y", "w", "h"))
    fill, stroke, text, art = node.get("fill"), node.get("stroke"), node.get("text"), node.get("art")
    image = node.get("image")
    if image is not None and not image.get("src"):
        image = None
    if text is not None and not clean_text(text.get("value", "")).strip():
        text = None
    if not (fill or stroke or text or art or image):
        return
    rot = float(node.get("rotation") or 0.0)
    if abs(rot) > 0.01:
        # Rotated GuiObject (e.g. 60/-60 deg hex skill-tree connectors): render upright, rotate CW, clip & composite
        pw, ph = max(1, int(math.ceil(w * S))), max(1, int(math.ceil(h * S)))
        spad = int(math.ceil(((stroke or {}).get("thickness", 0) + 2) * S))
        lw, lh = pw + spad * 2, ph + spad * 2
        local = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        lbx = (spad, spad, spad + pw, spad + ph)
        lr = float(node.get("corner") or 0) * S
        lbody = rr_mask((lw, lh), lbx, lr)
        if fill:
            if fill.get("type") == "linear" and fill.get("stops"):
                lsrc = gradient_layer((lw, lh), (0, 0), (spad, spad, pw, ph), fill.get("rotation", 0), fill["stops"])
            else:
                lsrc = solid_layer((lw, lh), fill.get("rgba", [255, 255, 255, 255]))
            local.alpha_composite(apply_alpha(lsrc, lbody))
        if stroke and stroke.get("thickness", 0) > 0:
            t = float(stroke["thickness"]) * S
            outer = rr_mask((lw, lh), (lbx[0] - t / 2, lbx[1] - t / 2, lbx[2] + t / 2, lbx[3] + t / 2), lr + t / 2)
            inner = rr_mask((lw, lh), (lbx[0] + t / 2, lbx[1] + t / 2, lbx[2] - t / 2, lbx[3] - t / 2), max(0.0, lr - t / 2))
            local.alpha_composite(apply_alpha(solid_layer((lw, lh), stroke["rgba"]), ImageChops.subtract(outer, inner)))
        rotated = local.rotate(-rot, resample=Image.BICUBIC, expand=True)
        cx, cy = (x + w / 2.0) * S, (y + h / 2.0) * S
        dx = int(round(cx - rotated.width / 2.0))
        dy = int(round(cy - rotated.height / 2.0))
        clip = node.get("clip")
        clip_box = (0, 0, W * S, H * S)
        if clip:
            clip_box = (
                max(0, int(math.floor(clip[0] * S))),
                max(0, int(math.floor(clip[1] * S))),
                min(W * S, int(math.ceil((clip[0] + clip[2]) * S))),
                min(H * S, int(math.ceil((clip[1] + clip[3]) * S))),
            )
        ix0, iy0 = max(dx, clip_box[0]), max(dy, clip_box[1])
        ix1, iy1 = min(dx + rotated.width, clip_box[2]), min(dy + rotated.height, clip_box[3])
        if ix1 > ix0 and iy1 > iy0:
            canvas.alpha_composite(rotated.crop((ix0 - dx, iy0 - dy, ix1 - dx, iy1 - dy)), (ix0, iy0))
        return

    pad = (stroke or {}).get("thickness", 0) + 2
    ext = [x - pad, y - pad, x + w + pad, y + h + pad]
    tl = None
    if text:
        tl = layout_text(node)
        tpad = ((text.get("stroke") or {}).get("thickness", 0)) + tl[1] * 0.4 + 2
        for ln, lx, base, lw in tl[2]:
            ext = [min(ext[0], lx - tpad), min(ext[1], base - tl[1] - tpad),
                   max(ext[2], lx + lw + tpad), max(ext[3], base + tl[1] * 0.4 + tpad)]
    region = _isect(ext, (0, 0, W, H))
    clip = node.get("clip")
    if region and clip:
        region = _isect(region, (clip[0], clip[1], clip[0] + clip[2], clip[1] + clip[3]))
    if not region:
        return
    rx0, ry0 = int(math.floor(region[0] * S)), int(math.floor(region[1] * S))
    rx1, ry1 = int(math.ceil(region[2] * S)), int(math.ceil(region[3] * S))
    size = (rx1 - rx0, ry1 - ry0)
    if size[0] <= 0 or size[1] <= 0:
        return
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    bx = (x * S - rx0, y * S - ry0, (x + w) * S - rx0, (y + h) * S - ry0)
    r = float(node.get("corner") or 0) * S
    body = rr_mask(size, bx, r) if (fill or art or image) else None

    if fill:
        if fill.get("type") == "linear" and fill.get("stops"):
            src = gradient_layer(size, (rx0, ry0), (x * S, y * S, w * S, h * S), fill.get("rotation", 0),
                                 fill["stops"])
        else:
            src = solid_layer(size, fill.get("rgba", [255, 255, 255, 255]))
        layer.alpha_composite(apply_alpha(src, body))

    if image:  # ImageLabel/ImageButton picture: ScaleType + ImageColor3 tint, clipped by UICorner
        pic = tint(load_png(resolve_src(image["src"])), image.get("rgba"))
        lay = place_image(size, (rx0, ry0), (x * S, y * S, w * S, h * S), pic, image.get("scaleType", "Stretch"),
                          image.get("sliceCenter"), float(image.get("sliceScale", 1.0)), image.get("tileSize"))
        layer.alpha_composite(apply_alpha(lay, body))

    if art:  # stand-in content picture: image-generated PNG, fit + 10% inset (UI pieces stretch to the rect)
        path, ui_piece = resolve_art(art)
        pic = load_png(path)
        if ui_piece:
            lay = place_image(size, (rx0, ry0), (x * S, y * S, w * S, h * S), pic, "Stretch")
        else:
            lay = place_image(size, (rx0, ry0), ((x + w * 0.1) * S, (y + h * 0.1) * S, w * 0.8 * S, h * 0.8 * S),
                              pic, "Fit")
        layer.alpha_composite(apply_alpha(lay, body))

    if stroke and stroke.get("thickness", 0) > 0:
        t = float(stroke["thickness"]) * S
        outer = rr_mask(size, (bx[0] - t / 2, bx[1] - t / 2, bx[2] + t / 2, bx[3] + t / 2), r + t / 2)
        inner = rr_mask(size, (bx[0] + t / 2, bx[1] + t / 2, bx[2] - t / 2, bx[3] - t / 2), max(0.0, r - t / 2))
        layer.alpha_composite(apply_alpha(solid_layer(size, stroke["rgba"]), ImageChops.subtract(outer, inner)))

    if text and tl:
        name, tsize, lines = tl
        font = font_for(name, tsize, S)
        mult = 0.55 if text.get("placeholder") else 1.0
        ts = text.get("stroke")
        sw = int(round(float(ts["thickness"]) * S)) if ts and ts.get("thickness", 0) > 0 else 0
        fm = Image.new("L", size, 0)
        fd = ImageDraw.Draw(fm)
        sm = Image.new("L", size, 0) if sw else None
        sd = ImageDraw.Draw(sm) if sw else None
        for ln, lx, base, lw in lines:
            pos = (lx * S - rx0, base * S - ry0)
            fd.text(pos, ln, fill=255, font=font, anchor="ls")
            if sw:
                sd.text(pos, ln, fill=255, font=font, anchor="ls", stroke_width=sw, stroke_fill=255)
        if sw:
            layer.alpha_composite(apply_alpha(solid_layer(size, ts["rgba"]), sm, mult))
        layer.alpha_composite(apply_alpha(solid_layer(size, text.get("rgba", [255, 255, 255, 255])), fm, mult))

    canvas.alpha_composite(layer, (rx0, ry0))


def render_page(page) -> Image.Image:
    cw, ch = int(page["canvas"]["w"]), int(page["canvas"]["h"])
    bg = (page.get("backdrop") or {}).get("rgba", [24, 20, 36, 255])
    seed = f'{page.get("page")}/{page.get("layout")}/{page.get("theme")}'
    canvas = paint_backdrop(cw * SS, ch * SS, bg, seed)
    for node in page.get("nodes", []):
        paint_node(canvas, node, cw, ch)
    return canvas.resize((cw, ch), Image.LANCZOS)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# --------------------------------------------------------------------------
# contact sheets
# --------------------------------------------------------------------------

def make_sheet(spec, base_dir) -> Image.Image:
    cells = spec.get("cells", [])
    cols = max(1, int(spec.get("columns", 2)))
    pages = []
    for cell in cells:
        p = cell["json"]
        if not os.path.isabs(p):
            p = os.path.join(base_dir, p)
        pages.append(render_page(load(p)))
    cw = max((p.width for p in pages), default=800)
    chh = max((p.height for p in pages), default=500)
    G, CAP, TITLE = 24, 64, 128
    rows = max(1, math.ceil(len(cells) / cols))
    W = G + cols * (cw + G)
    H = TITLE + G + rows * (CAP + chh + G)
    sheet = vgrad((W, H), (20, 21, 32), (9, 9, 15)).convert("RGB")
    d = ImageDraw.Draw(sheet, "RGBA")  # RGBA draw on an RGB image blends correctly
    for i in range(0, W + H, 22):  # faint diagonal texture
        d.line([(i, 0), (i - H, H)], fill=(255, 255, 255, 5), width=1)
    sheet.paste(vgrad((W, TITLE), (34, 30, 56), (18, 17, 30)).convert("RGB"), (0, 0))
    d.rectangle([0, TITLE - 3, W, TITLE], fill=(255, 196, 60, 255))
    title_f = font_for("FredokaOne", 54)
    sub_f = font_for("GothamMedium", 22)
    d.text((G + 2, 66), spec.get("title", ""), font=title_f, fill=(255, 255, 255, 255), anchor="ls",
           stroke_width=3, stroke_fill=(10, 8, 18, 255))
    d.text((G + 4, 104), spec.get("subtitle", ""), font=sub_f, fill=(178, 176, 200, 255), anchor="ls")
    cap_f, capsub_f = font_for("FredokaOne", 30), font_for("GothamMedium", 17)
    for i, (cell, img) in enumerate(zip(cells, pages)):
        cx = G + (i % cols) * (cw + G)
        cy = TITLE + G + (i // cols) * (CAP + chh + G)
        d.rounded_rectangle([cx - 6, cy - 6, cx + cw + 5, cy + CAP + chh + 5], radius=14,
                            fill=(26, 26, 40, 255), outline=(60, 58, 86, 255), width=2)
        d.text((cx + 8, cy + 30), cell.get("caption", ""), font=cap_f, fill=(255, 255, 255, 255), anchor="ls")
        d.text((cx + 9, cy + 54), cell.get("sub", ""), font=capsub_f, fill=(150, 148, 176, 255), anchor="ls")
        mask = rr_mask(img.size, (0, 0, img.width, img.height), 10)
        sheet.paste(img.convert("RGB"), (cx + (cw - img.width) // 2, cy + CAP), mask)
    return sheet.convert("RGB")


# --------------------------------------------------------------------------
# text-fit check
# --------------------------------------------------------------------------

def check_page(page, report):
    tag = f'{page.get("page")}/{page.get("layout")}/{page.get("theme")}'
    n = m = 0
    for node in page.get("nodes", []):
        t = node.get("text")
        if not t:
            continue
        s = clean_text(t.get("value", ""))
        if not s.strip() or t.get("scaled"):
            n += 1 if s.strip() else 0
            continue
        n += 1
        name = t.get("font") or DEFAULT_FONT
        size = float(t.get("size") or 14)
        w, h = float(node["w"]), float(node["h"])
        wrapped = bool(t.get("wrapped"))
        lines, broke = wrap_lines(name, size, s, w, wrapped)
        need_h = len(lines) * size
        shown = s.replace("\n", "\\n")
        if not wrapped:
            need_w = max(text_width(name, size, ln) for ln in lines)
            if need_w > w - 2:
                m += 1
                report(f'OVERFLOW {tag} {node.get("path")} "{shown}" need={need_w:.0f} have={w:.0f}')
                continue
        elif broke:
            m += 1
            report(f'OVERFLOW {tag} {node.get("path")} "{shown}" need={broke:.0f} have={w:.0f}')
            continue
        if need_h > h + 2:
            m += 1
            report(f'OVERFLOW {tag} {node.get("path")} "{shown}" need={need_h:.0f} have={h:.0f}')
    return n, m


def main(argv):
    if len(argv) < 2 or argv[1] not in ("render", "sheet", "check"):
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "render":
        if len(argv) != 4:
            print("usage: render_previews.py render <page.json> <out.png>")
            return 2
        img = render_page(load(argv[2]))
        os.makedirs(os.path.dirname(os.path.abspath(argv[3])), exist_ok=True)
        img.convert("RGB").save(argv[3], optimize=True)
        print(f"wrote {argv[3]} {img.width}x{img.height}")
        return 0
    if cmd == "sheet":
        if len(argv) != 4:
            print("usage: render_previews.py sheet <manifest.json> <outdir>")
            return 2
        man = load(argv[2])
        os.makedirs(argv[3], exist_ok=True)
        base = os.path.dirname(os.path.abspath(argv[2]))
        for spec in man.get("sheets", []):
            img = make_sheet(spec, base)
            out = os.path.join(argv[3], spec.get("file", "sheet.png"))
            img.save(out, optimize=True)
            print(f"wrote {out} {img.width}x{img.height} ({len(spec.get('cells', []))} cells)")
        return 0
    total_n = total_m = 0
    for p in argv[2:]:
        n, m = check_page(load(p), print)
        total_n += n
        total_m += m
    print(f"TEXT-FIT: {total_n} nodes checked, {total_m} overflows")
    return 1 if total_m else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except MissingAsset as e:
        print(f"ERROR {e}", file=sys.stderr)
        sys.exit(3)
