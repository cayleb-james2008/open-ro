import hashlib
import io
import json
import math
import os
import subprocess
import sys
from collections import deque
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


def fail(msg):
    print(json.dumps({"ok": False, "error": str(msg)}))
    sys.exit(1)


def parse_color(val, default=(0, 0, 0, 255)):
    if val is None:
        return default
    if isinstance(val, (list, tuple)) and len(val) in (3, 4):
        c = [int(max(0, min(255, x))) for x in val]
        return tuple(c) if len(c) == 4 else (c[0], c[1], c[2], 255)
    s = str(val).strip().lstrip("#")
    if len(s) == 6:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255)
    if len(s) == 8:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), int(s[6:8], 16))
    return default


def sample_bg_color(img):
    w, h = img.size
    px = img.load()
    corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
    avg_corner_a = sum(px[x, y][3] for x, y in corners) / 4.0
    if avg_corner_a <= 12:
        return (0, 0, 0, 0)
    pts = corners + [
        (w // 2, 0),
        (w // 2, h - 1),
        (0, h // 2),
        (w - 1, h // 2),
    ]
    samples = [px[x, y] for x, y in pts]
    rs = sorted(c[0] for c in samples)
    gs = sorted(c[1] for c in samples)
    bs = sorted(c[2] for c in samples)
    as_ = sorted(c[3] for c in samples)
    mid = len(samples) // 2
    if as_[mid] <= 12:
        return (0, 0, 0, 0)
    return (rs[mid], gs[mid], bs[mid], 255)


def color_dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2]))


def _is_pure_chroma(col):
    r, g, b = col[0], col[1], col[2]
    is_magenta = r >= 215 and b >= 215 and g <= 45
    is_green = g >= 215 and r <= 45 and b <= 45
    return is_magenta or is_green


def remove_bg_defringe(
    img,
    bg_color=None,
    method="auto",
    tol=42,
    cutout_interior=False,
    defringe=True,
    allow_interior_chroma_sweep=False,
):
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    if bg_color is None:
        bg_color = sample_bg_color(img)
    else:
        bg_color = parse_color(bg_color, (0, 255, 0, 255))

    # Native-alpha PNGs (e.g., SVG-rendered sheets) preserve crisp antialiased RGBA untouched.
    if bg_color[3] <= 12:
        return img

    mask = Image.new("L", (w, h), 255)
    mpx = mask.load()

    if method == "chroma":
        for y in range(h):
            for x in range(w):
                c = px[x, y]
                if c[3] <= 12 or color_dist(c, bg_color) <= tol:
                    mpx[x, y] = 0
    else:
        visited = bytearray(w * h)
        q = deque()
        border_seeds = []
        for x in range(w):
            border_seeds.append((x, 0))
            border_seeds.append((x, h - 1))
        for y in range(h):
            border_seeds.append((0, y))
            border_seeds.append((w - 1, y))
        for x, y in border_seeds:
            idx = y * w + x
            if not visited[idx]:
                c = px[x, y]
                if c[3] <= 12 or color_dist(c, bg_color) <= tol:
                    visited[idx] = 1
                    q.append((x, y))
        while q:
            x, y = q.popleft()
            mpx[x, y] = 0
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if 0 <= nx < w and 0 <= ny < h:
                    nidx = ny * w + nx
                    if not visited[nidx]:
                        c = px[nx, ny]
                        if c[3] <= 12 or color_dist(c, bg_color) <= tol:
                            visited[nidx] = 1
                            q.append((nx, ny))
        if cutout_interior:
            for y in range(h):
                for x in range(w):
                    if mpx[x, y] > 0:
                        c = px[x, y]
                        if c[3] <= 12 or color_dist(c, bg_color) <= tol:
                            mpx[x, y] = 0
        elif allow_interior_chroma_sweep and _is_pure_chroma(bg_color):
            # Sweep exact pure-chroma interior holes inside non-9-slice icons/crests.
            for y in range(h):
                for x in range(w):
                    if mpx[x, y] > 0:
                        c = px[x, y]
                        if c[3] <= 12 or color_dist(c, bg_color) <= 18:
                            mpx[x, y] = 0

    out = img.copy()
    orig_a = img.getchannel("A")
    final_a = ImageChops.darker(orig_a, mask)

    if defringe:
        opx = out.load()
        apx = final_a.load()
        halo_tol = tol + 48
        updates = []
        for y in range(h):
            for x in range(w):
                a = apx[x, y]
                if a == 0:
                    opx[x, y] = (0, 0, 0, 0)
                    continue
                c = opx[x, y]
                near_bg = False
                best_neighbor = None
                best_dist = -1
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        na = apx[nx, ny]
                        if na == 0:
                            near_bg = True
                        elif na >= 220:
                            nc = opx[nx, ny]
                            d = color_dist(nc, bg_color)
                            if d > best_dist:
                                best_dist = d
                                best_neighbor = nc
                if near_bg and color_dist(c, bg_color) <= halo_tol:
                    if color_dist(c, bg_color) <= tol + 16:
                        updates.append((x, y, (0, 0, 0, 0)))
                    elif best_neighbor is not None:
                        updates.append((x, y, (best_neighbor[0], best_neighbor[1], best_neighbor[2], min(a, 210))))
                else:
                    r, g, b = c[0], c[1], c[2]
                    bg_r, bg_g, bg_b = bg_color[0], bg_color[1], bg_color[2]
                    if bg_g > 200 and bg_r < 60 and bg_b < 60 and g > max(r, b) + 28 and near_bg:
                        g_new = max(r, b)
                        updates.append((x, y, (r, g_new, b, a)))
                    elif bg_r > 200 and bg_b > 200 and bg_g < 60 and min(r, b) > g + 28 and near_bg:
                        updates.append((x, y, (min(r, g + 16), g, min(b, g + 16), a)))
        for x, y, col in updates:
            opx[x, y] = col
            apx[x, y] = col[3]
    else:
        out.putalpha(final_a)
    return out


def connected_bbox(img, alpha_thresh=16):
    w, h = img.size
    apx = img.getchannel("A").load()
    visited = bytearray(w * h)
    comps = []
    for sy in range(h):
        for sx in range(w):
            idx = sy * w + sx
            if visited[idx] or apx[sx, sy] <= alpha_thresh:
                continue
            visited[idx] = 1
            q = deque([(sx, sy)])
            area = 0
            x0, y0, x1, y1 = sx, sy, sx, sy
            while q:
                x, y = q.popleft()
                area += 1
                if x < x0:
                    x0 = x
                if y < y0:
                    y0 = y
                if x > x1:
                    x1 = x
                if y > y1:
                    y1 = y
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < w and 0 <= ny < h:
                        nidx = ny * w + nx
                        if not visited[nidx] and apx[nx, ny] > alpha_thresh:
                            visited[nidx] = 1
                            q.append((nx, ny))
            comps.append((area, x0, y0, x1 + 1, y1 + 1))
    if not comps:
        return None
    max_area = max(c[0] for c in comps)
    min_keep = max(4, int(max_area * 0.005))
    kept = [c for c in comps if c[0] >= min_keep] or comps
    return (
        min(c[1] for c in kept),
        min(c[2] for c in kept),
        max(c[3] for c in kept),
        max(c[4] for c in kept),
    )


def compute_slice_center(img, cutout_interior=False):
    w, h = img.size
    apx = img.getchannel("A").load()
    if cutout_interior:
        mx, my = w // 2, h // 2
        if apx[mx, my] <= 24:
            lx = mx
            while lx > 2 and apx[lx, my] <= 24:
                lx -= 1
            rx = mx
            while rx < w - 3 and apx[rx, my] <= 24:
                rx += 1
            ty = my
            while ty > 2 and apx[mx, ty] <= 24:
                ty -= 1
            by = my
            while by < h - 3 and apx[mx, by] <= 24:
                by += 1
            l = max(8, min(w // 2 - 4, lx + 4))
            r = min(w - 8, max(w // 2 + 4, rx - 4))
            t = max(8, min(h // 2 - 4, ty + 4))
            b = min(h - 8, max(h // 2 + 4, by - 4))
            if 0 < l < r < w and 0 < t < b < h:
                return [int(l), int(t), int(r), int(b)]

    my = h // 2
    mx = w // 2
    left_edge = 0
    while left_edge < w // 2 and apx[left_edge, my] <= 16:
        left_edge += 1
    right_edge = w - 1
    while right_edge > w // 2 and apx[right_edge, my] <= 16:
        right_edge -= 1
    top_edge = 0
    while top_edge < h // 2 and apx[mx, top_edge] <= 16:
        top_edge += 1
    bot_edge = h - 1
    while bot_edge > h // 2 and apx[mx, bot_edge] <= 16:
        bot_edge -= 1

    bw = max(1, right_edge - left_edge + 1)
    bh = max(1, bot_edge - top_edge + 1)
    inset_x = max(12, min(bw // 3, int(round(bw * 0.24))))
    inset_y = max(12, min(bh // 3, int(round(bh * 0.24))))
    l = max(4, min(w // 2 - 2, left_edge + inset_x))
    r = min(w - 4, max(w // 2 + 2, right_edge - inset_x))
    t = max(4, min(h // 2 - 2, top_edge + inset_y))
    b = min(h - 4, max(h // 2 + 2, bot_edge - inset_y))
    return [int(l), int(t), int(r), int(b)]


def save_and_verify(img, out_abs, max_bytes):
    out_p = Path(out_abs)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_p.with_suffix(".png.tmp-openro")
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()
    if len(data) > max_bytes:
        q = img.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
        buf = io.BytesIO()
        q.save(buf, format="PNG", optimize=True)
        data = buf.getvalue()
    if len(data) > max_bytes:
        fail(f"Output PNG is {len(data)} bytes, exceeding limit {max_bytes} bytes.")
    tmp.write_bytes(data)
    os.replace(tmp, out_p)
    with Image.open(out_p) as check:
        check.load()
        cw, ch = check.size
        rgba = check.convert("RGBA")
        alpha = rgba.getchannel("A")
        hist = alpha.histogram()
        total = max(1, cw * ch)
        opaque = sum(hist[17:])
        has_alpha = any(hist[:255])
        opaque_ratio = round(opaque / total, 4)
    return {
        "width": cw,
        "height": ch,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "has_alpha": has_alpha,
        "opaque_ratio": opaque_ratio,
    }


def _fg_mask_bytes(src, bg_color, tol):
    sw, sh = src.size
    rgba = src.convert("RGBA")
    alpha = rgba.getchannel("A")
    if bg_color[3] <= 12:
        fg = alpha.point(lambda a: 255 if a > 16 else 0)
    else:
        diff_rgb = ImageChops.difference(rgba.convert("RGB"), Image.new("RGB", (sw, sh), bg_color[:3]))
        dr, dg, db = diff_rgb.split()
        max_diff = ImageChops.lighter(dr, ImageChops.lighter(dg, db))
        non_bg = max_diff.point(lambda d: 255 if d > tol else 0)
        non_tr = alpha.point(lambda a: 255 if a > 16 else 0)
        fg = ImageChops.darker(non_bg, non_tr)
    return fg.tobytes(), sw, sh


def _grid_seam_clashes(fg_bytes, sw, sh, rows, cols):
    for r in range(1, rows):
        yc = int(round(r * sh / rows))
        hits = 0
        samples = 0
        for y in range(max(0, yc - 1), min(sh, yc + 2)):
            row = fg_bytes[y * sw : (y + 1) * sw]
            hits += sum(1 for v in row if v)
            samples += sw
        if samples > 0 and (hits / samples) > 0.015:
            return True
    for c in range(1, cols):
        xc = int(round(c * sw / cols))
        hits = 0
        samples = 0
        for x in range(max(0, xc - 1), min(sw, xc + 2)):
            hits += sum(1 for y in range(sh) if fg_bytes[y * sw + x])
            samples += sh
        if samples > 0 and (hits / samples) > 0.015:
            return True
    return False


def _merge_runs(active_flags, max_gap, min_span):
    runs = []
    start = None
    gap = 0
    for i, on in enumerate(active_flags):
        if on:
            if start is None:
                start = i
            gap = 0
        elif start is not None:
            gap += 1
            if gap > max_gap:
                end = i - gap
                if (end - start + 1) >= min_span:
                    runs.append((start, end))
                start = None
                gap = 0
    if start is not None:
        end = len(active_flags) - 1 - gap
        if (end - start + 1) >= min_span:
            runs.append((start, end))
    return runs


def detect_sheet_boxes(src, bg_color, tol, expected_count, default_rows, default_cols):
    fg_bytes, sw, sh = _fg_mask_bytes(src, bg_color, tol)
    if not _grid_seam_clashes(fg_bytes, sw, sh, default_rows, default_cols):
        return None
    row_has = [any(fg_bytes[y * sw : (y + 1) * sw]) for y in range(sh)]
    ybands = _merge_runs(row_has, max_gap=max(6, sh // 120), min_span=16)
    min_area = max(256, int(sw * sh * 0.0015))
    boxes = []
    for by0, by1 in ybands:
        col_has = [any(fg_bytes[y * sw + x] for y in range(by0, by1 + 1)) for x in range(sw)]
        xbands = _merge_runs(col_has, max_gap=max(6, sw // 120), min_span=16)
        for bx0, bx1 in xbands:
            ys = [y for y in range(by0, by1 + 1) if any(fg_bytes[y * sw + bx0 : y * sw + bx1 + 1])]
            if not ys:
                continue
            sy0, sy1 = ys[0], ys[-1]
            if (bx1 - bx0 + 1) * (sy1 - sy0 + 1) < min_area:
                continue
            boxes.append([max(0, bx0 - 4), max(0, sy0 - 4), min(sw, bx1 + 5), min(sh, sy1 + 5)])
    if len(boxes) == expected_count:
        return boxes
    return None


def fit_to_target(cropped, target_size, pad_px=4, tight=False):
    cw, ch = cropped.size
    if target_size:
        max_tw, max_th = int(target_size[0]), int(target_size[1])
        if tight:
            inner_max_w = max(8, max_tw - pad_px * 2)
            inner_max_h = max(8, max_th - pad_px * 2)
            if cw > inner_max_w or ch > inner_max_h:
                fitted = ImageOps.contain(cropped, (inner_max_w, inner_max_h), Image.Resampling.LANCZOS)
            else:
                fitted = cropped
            tw = max(32, ((fitted.width + pad_px * 2 + 1) // 2) * 2)
            th = max(28, ((fitted.height + pad_px * 2 + 1) // 2) * 2)
        else:
            tw, th = max_tw, max_th
            inner_w = max(8, tw - pad_px * 2)
            inner_h = max(8, th - pad_px * 2)
            fitted = ImageOps.contain(cropped, (inner_w, inner_h), Image.Resampling.LANCZOS)
    else:
        tw = max(32, ((cw + pad_px * 2 + 1) // 2) * 2)
        th = max(28 if tight else 32, ((ch + pad_px * 2 + 1) // 2) * 2)
        inner_w = max(8, tw - pad_px * 2)
        inner_h = max(8, th - pad_px * 2)
        fitted = ImageOps.contain(cropped, (inner_w, inner_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    ox = (tw - fitted.width) // 2
    oy = (th - fitted.height) // 2
    canvas.paste(fitted, (ox, oy), fitted)
    return canvas


def do_slice_sheet(req):
    src = Image.open(req["input_abs"]).convert("RGBA")
    sw, sh = src.size
    bg_color = req.get("bg_color")
    if bg_color is None:
        bg_color = sample_bg_color(src)
    else:
        bg_color = parse_color(bg_color, (0, 255, 0, 255))
    tol = int(req.get("tolerance", 42))
    method = str(req.get("method") or "auto").lower()
    defringe = bool(req.get("defringe", True))
    max_bytes = int(req.get("max_bytes", 5 * 1024 * 1024))
    out_dir = Path(req["out_dir_abs"])
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dir_rel = req["out_dir_rel"].rstrip("/")

    items = req["items"]
    auto_boxes = None
    if items and not any(it.get("box") for it in items):
        default_rows = max(1, int(items[0].get("rows", req.get("rows", 2))))
        default_cols = max(1, int(items[0].get("cols", req.get("cols", 4))))
        auto_boxes = detect_sheet_boxes(src, bg_color, tol, len(items), default_rows, default_cols)

    results = []
    for idx, item in enumerate(items):
        name = item["name"]
        if item.get("box"):
            bx = item["box"]
            x0, y0, x1, y1 = int(bx[0]), int(bx[1]), int(bx[2]), int(bx[3])
        elif auto_boxes is not None:
            x0, y0, x1, y1 = auto_boxes[idx]
        else:
            rows = max(1, int(item.get("rows", req.get("rows", 2))))
            cols = max(1, int(item.get("cols", req.get("cols", 4))))
            r = int(item.get("row", 0))
            c = int(item.get("col", 0))
            cw_f = sw / cols
            ch_f = sh / rows
            gutter = int(item.get("gutter", 2))
            x0 = max(0, int(round(c * cw_f)) + gutter)
            y0 = max(0, int(round(r * ch_f)) + gutter)
            x1 = min(sw, int(round((c + 1) * cw_f)) - gutter)
            y1 = min(sh, int(round((r + 1) * ch_f)) - gutter)
        cell = src.crop((x0, y0, max(x0 + 4, x1), max(y0 + 4, y1)))
        cutout_interior = bool(item.get("cutout_interior", False))
        is_9slice = bool(item.get("is_9slice", False))
        cleaned = remove_bg_defringe(
            cell,
            bg_color=bg_color,
            method=method,
            tol=tol,
            cutout_interior=cutout_interior,
            defringe=defringe,
            allow_interior_chroma_sweep=(not is_9slice),
        )
        bbox = connected_bbox(cleaned)
        if bbox is None:
            fail(f"Sliced cell '{name}' contained no foreground pixels after background removal.")
        cropped = cleaned.crop(bbox)
        tight_fit = bool(item.get("tight_fit", is_9slice and not cutout_interior))
        target_size = item.get("target_size")
        default_pad = 2 if tight_fit else 4
        pad_px = int(item.get("pad_px", default_pad))
        final_img = fit_to_target(cropped, target_size, pad_px=pad_px, tight=tight_fit)
        slice_rect = item.get("slice_override")
        if is_9slice and not slice_rect:
            slice_rect = compute_slice_center(final_img, cutout_interior=cutout_interior)
        out_rel = f"{out_dir_rel}/{name}.png"
        out_abs = out_dir / f"{name}.png"
        info = save_and_verify(final_img, str(out_abs), max_bytes)
        results.append({
            "name": name,
            "path": out_rel,
            "is_9slice": is_9slice,
            "slice": slice_rect,
            **info,
        })
    print(json.dumps({"ok": True, "items": results}))


# ---------------------------------------------------------------- SVG Vector UI Sheet Renderer (rsvg-convert)

def render_svg_to_png(svg_str, width, height):
    try:
        res = subprocess.run(
            ["rsvg-convert", "-w", str(width), "-h", str(height), "-f", "png"],
            input=svg_str.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            timeout=30,
        )
        img = Image.open(io.BytesIO(res.stdout)).convert("RGBA")
        if img.size != (width, height):
            img = img.resize((width, height), Image.Resampling.LANCZOS)
        return img
    except Exception:
        return None


def _hex(col_rgba, fallback="#38BDF8"):
    if isinstance(col_rgba, str) and col_rgba.startswith("#"):
        return col_rgba[:7]
    return "#{:02X}{:02X}{:02X}".format(*col_rgba[:3]) if col_rgba else fallback


def _svg_chamfer_brackets(x, y, w, h, sz, fill, stroke):
    pts = [
        f"{x},{y} {x + sz},{y} {x},{y + sz}",
        f"{x + w},{y} {x + w - sz},{y} {x + w},{y + sz}",
        f"{x},{y + h} {x + sz},{y + h} {x},{y + h - sz}",
        f"{x + w},{y + h} {x + w - sz},{y + h} {x + w},{y + h - sz}",
    ]
    return "".join(
        f'<polygon points="{p}" fill="{fill}" stroke="{stroke}" stroke-width="2.5" stroke-linejoin="round"/>'
        for p in pts
    )


def _svg_panel(uid, x, y, w, h, rx, top_col, bot_col, rim_col, accent_col, ink, fill_op=0.92, rim_w=2.5, gloss=True, hairline=False):
    defs = [
        f'<linearGradient id="g_{uid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{top_col}" stop-opacity="{fill_op}"/>'
        f'<stop offset="100%" stop-color="{bot_col}" stop-opacity="{fill_op}"/></linearGradient>',
        f'<linearGradient id="rim_{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{rim_col}"/><stop offset="50%" stop-color="{accent_col}"/><stop offset="100%" stop-color="{rim_col}"/></linearGradient>',
        f'<clipPath id="clip_{uid}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}"/></clipPath>',
    ]
    body = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" fill="url(#g_{uid})"/>']
    inner = []
    if gloss:
        inner.append(
            f'<path d="M {x} {y} L {x + w * 0.78:.1f} {y} L {x + w * 0.44:.1f} {y + h * 0.44:.1f} L {x} {y + h * 0.44:.1f} Z" '
            f'fill="#FFFFFF" fill-opacity="0.16"/>'
        )
        inner.append(
            f'<rect x="{x + 12}" y="{y + 6}" width="{max(16, w - 24)}" height="{max(5, min(14, h * 0.14)):.1f}" '
            f'rx="{max(3, rx // 2)}" fill="#FFFFFF" fill-opacity="0.22"/>'
        )
    else:
        inner.append(
            f'<rect x="{x + 16}" y="{y + 6}" width="{max(20, w - 32)}" height="3" rx="1.5" fill="#E0F2FE" fill-opacity="0.24"/>'
        )
    body.append(f'<g clip-path="url(#clip_{uid})">{"".join(inner)}</g>')
    if hairline:
        body.append(
            f'<rect x="{x + 2}" y="{y + 2}" width="{w - 4}" height="{h - 4}" rx="{max(4, rx - 2)}" ry="{max(4, rx - 2)}" '
            f'fill="none" stroke="{rim_col}" stroke-width="1.6" stroke-opacity="0.52"/>'
        )
    else:
        body.append(
            f'<rect x="{x + 2}" y="{y + 2}" width="{w - 4}" height="{h - 4}" rx="{max(4, rx - 2)}" ry="{max(4, rx - 2)}" '
            f'fill="none" stroke="url(#rim_{uid})" stroke-width="{rim_w}"/>'
        )
    body.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" ry="{rx}" '
        f'fill="none" stroke="{ink}" stroke-width="2.2"/>'
    )
    return "".join(defs), "".join(body)


def _svg_winged_ribbon(uid, cx, cy, cw, ch, ink):
    """Sweeping diagonal winged crest banner (overhanging sharp left crest + tapering banner)."""
    mx, my = cx + cw / 2.0, cy + ch / 2.0
    x0, x1 = cx + 22, cx + cw - 22
    y0, y1 = my - 64, my + 64
    defs = [
        f'<linearGradient id="rb_{uid}" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="#FEF08A"/><stop offset="52%" stop-color="#FACC15"/><stop offset="100%" stop-color="#38BDF8"/></linearGradient>',
        f'<linearGradient id="cr_{uid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="#1E293B"/><stop offset="100%" stop-color="#05070B"/></linearGradient>',
    ]
    body = [
        # Sweeping wing-tail banner tapering slightly rightward
        f'<polygon points="{x0 + 58},{y0 + 18} {x1},{y0 + 6} {x1 - 24},{y1 - 8} {x0 + 46},{y1 - 12}" '
        f'fill="url(#rb_{uid})" stroke="{ink}" stroke-width="5" stroke-linejoin="round"/>',
        f'<polygon points="{x0 + 64},{y0 + 24} {x1 - 16},{y0 + 14} {x1 - 30},{my - 4} {x0 + 56},{my - 6}" '
        f'fill="#FFFFFF" fill-opacity="0.28"/>',
        # Left sharp diagonal wing crest finial + glowing diamond inlay
        f'<polygon points="{x0},{my + 4} {x0 + 46},{y0 - 16} {x0 + 82},{y0 + 16} {x0 + 96},{my + 4} {x0 + 68},{y1 + 14} {x0 + 28},{y1 - 6}" '
        f'fill="url(#cr_{uid})" stroke="#FACC15" stroke-width="3" stroke-linejoin="round"/>',
        f'<polygon points="{x0 + 46},{my - 28} {x0 + 70},{my} {x0 + 46},{my + 28} {x0 + 22},{my}" '
        f'fill="#38BDF8" stroke="{ink}" stroke-width="3"/>',
    ]
    return "".join(defs), "".join(body)


def _svg_spirit_flame_close_orb(uid, omx, omy, ink):
    """Glowing spirit-flame [X] orb with rising crimson-magenta & gold flame wisps."""
    defs = [
        f'<linearGradient id="fl_{uid}" x1="0" y1="1" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="#BE123C"/><stop offset="55%" stop-color="#F97316"/><stop offset="100%" stop-color="#FDE047"/></linearGradient>',
        f'<radialGradient id="ob_{uid}" cx="38%" cy="32%" r="68%">'
        f'<stop offset="0%" stop-color="#FB7185"/><stop offset="65%" stop-color="#E11D48"/><stop offset="100%" stop-color="#881337"/></radialGradient>',
    ]
    body = [
        # Outer rising spirit flames (top/right/left licks)
        f'<path d="M {omx - 122} {omy + 12} C {omx - 134} {omy - 64} {omx - 74} {omy - 140} {omx - 26} {omy - 154} '
        f'C {omx - 42} {omy - 110} {omx - 12} {omy - 124} {omx + 14} {omy - 166} '
        f'C {omx + 30} {omy - 116} {omx + 68} {omy - 142} {omx + 92} {omy - 160} '
        f'C {omx + 104} {omy - 96} {omx + 136} {omy - 54} {omx + 120} {omy + 16} '
        f'A 122 122 0 1 1 {omx - 122} {omy + 12} Z" fill="url(#fl_{uid})" fill-opacity="0.88" stroke="{ink}" stroke-width="6" stroke-linejoin="round"/>',
        # Inner bright orb
        f'<circle cx="{omx}" cy="{omy}" r="96" fill="url(#ob_{uid})" stroke="{ink}" stroke-width="6"/>',
        f'<circle cx="{omx}" cy="{omy}" r="86" fill="none" stroke="#FDE047" stroke-width="2.5" stroke-opacity="0.85"/>',
        f'<path d="M {omx - 66} {omy - 32} A 76 76 0 0 1 {omx + 66} {omy - 32} Z" fill="#FFFFFF" fill-opacity="0.34"/>',
        # Crisp bold [X] glyph
        f'<line x1="{omx - 36}" y1="{omy - 36}" x2="{omx + 36}" y2="{omy + 36}" stroke="{ink}" stroke-width="24" stroke-linecap="round"/>',
        f'<line x1="{omx + 36}" y1="{omy - 36}" x2="{omx - 36}" y2="{omy + 36}" stroke="{ink}" stroke-width="24" stroke-linecap="round"/>',
        f'<line x1="{omx - 36}" y1="{omy - 36}" x2="{omx + 36}" y2="{omy + 36}" stroke="#FFFFFF" stroke-width="14" stroke-linecap="round"/>',
        f'<line x1="{omx + 36}" y1="{omy - 36}" x2="{omx - 36}" y2="{omy + 36}" stroke="#FFFFFF" stroke-width="14" stroke-linecap="round"/>',
    ]
    return "".join(defs), "".join(body)


def _svg_anime_face_cell(idx, cx, cy, cw, ch):
    """Expressive cel-shaded Roblox anime Decal face on native transparent alpha (256x256 cell)."""
    mx, my = cx + cw / 2.0, cy + ch / 2.0
    ink = "#05070B"
    # (name_idx, iris_top, iris_bot, brow_tilt, pupil_scale, mouth_kind, mask_lower)
    specs = [
        ("#38BDF8", "#1D4ED8", -12, 1.0, "determined", False),  # 0: face_hero_determined
        ("#60A5FA", "#1E40AF", -8,  0.95, "smirk",     False),  # 1: face_hero_smirk
        ("#22D3EE", "#0E7490", -18, 0.80, "scowl",     False),  # 2: face_rival_fierce
        ("#FB7185", "#9F1239", -16, 0.85, "smirk",     False),  # 3: face_rival_crimson
        ("#34D399", "#047857", 8,   1.05, "cheerful",  False),  # 4: face_merchant_cheerful
        ("#C084FC", "#6B21A8", 4,   0.98, "serene",    False),  # 5: face_mage_calm
        ("#FDE047", "#B45309", -10, 0.90, "determined", False), # 6: face_crusader_gold
        ("#38BDF8", "#0284C7", -18, 0.72, "scowl",     True),   # 7: face_shadow_glow
    ]
    ir_hi, ir_lo, brow_tilt, p_sc, mouth_kind, mask_lower = specs[idx % len(specs)]
    defs = [
        f'<linearGradient id="fi_{idx}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{ir_lo}"/><stop offset="55%" stop-color="{ir_hi}"/><stop offset="100%" stop-color="#E0F2FE"/></linearGradient>',
    ]
    g = [f'<g transform="translate({mx:.1f},{my:.1f})">']
    for side in (-1, 1):
        ex = side * 46
        ey = -10
        # Eyebrow
        bx0, by0 = ex - side * 24, ey - 36 + (brow_tilt * 0.45 if side < 0 else brow_tilt * 0.45)
        bx1, by1 = ex + side * 24, ey - 36 - (brow_tilt * 0.45)
        g.append(f'<path d="M {bx0:.1f} {by0:.1f} Q {ex:.1f} {ey - 44:.1f} {bx1:.1f} {by1:.1f}" fill="none" stroke="{ink}" stroke-width="7.5" stroke-linecap="round"/>')
        # Eye sclera + upper shadow + thick anime upper lash
        g.append(f'<ellipse cx="{ex}" cy="{ey}" rx="23" ry="26" fill="#FFFFFF" stroke="{ink}" stroke-width="3"/>')
        g.append(f'<path d="M {ex - 23} {ey - 6} A 23 26 0 0 1 {ex + 23} {ey - 6} L {ex + 23} {ey - 2} L {ex - 23} {ey - 2} Z" fill="#CBD5E1" fill-opacity="0.55"/>')
        # Gradient iris + pupil + highlight catchlights
        g.append(f'<ellipse cx="{ex - side * 2}" cy="{ey + 2}" rx="15" ry="21" fill="url(#fi_{idx})" stroke="{ink}" stroke-width="2.6"/>')
        pr = 7.5 * p_sc
        g.append(f'<ellipse cx="{ex - side * 2}" cy="{ey + 3}" rx="{pr:.1f}" ry="{pr * 1.2:.1f}" fill="{ink}"/>')
        g.append(f'<circle cx="{ex - side * 2 - 6}" cy="{ey - 8}" r="5.5" fill="#FFFFFF"/>')
        g.append(f'<circle cx="{ex - side * 2 + 6}" cy="{ey + 10}" r="2.8" fill="#FFFFFF" fill-opacity="0.9"/>')
        # Thick upper eyelash sweep
        g.append(
            f'<path d="M {ex - side * 26} {ey - 6} Q {ex} {ey - 33} {ex + side * 27} {ey - 10}" '
            f'fill="none" stroke="{ink}" stroke-width="8.5" stroke-linecap="round"/>'
        )
    # Subtle anime nose shadow
    g.append(f'<polygon points="-2,26 5,32 -1,35" fill="#475569" fill-opacity="0.55"/>')
    if mask_lower:
        g.append(f'<path d="M -68 38 Q 0 26 68 38 L 58 88 Q 0 100 -58 88 Z" fill="#0F172A" stroke="{ink}" stroke-width="5" stroke-linejoin="round"/>')
        g.append('<path d="M -38 56 L 38 56" stroke="#38BDF8" stroke-width="3" stroke-opacity="0.65" stroke-linecap="round"/>')
    elif mouth_kind == "smirk":
        g.append(f'<path d="M -20 58 Q 4 64 26 48" fill="none" stroke="{ink}" stroke-width="5.5" stroke-linecap="round"/>')
    elif mouth_kind == "scowl":
        g.append(f'<path d="M -22 60 Q 0 48 22 60" fill="none" stroke="{ink}" stroke-width="5.5" stroke-linecap="round"/>')
    elif mouth_kind == "cheerful":
        g.append(f'<path d="M -24 50 Q 0 54 24 50 Q 18 76 0 76 Q -18 76 -24 50 Z" fill="#FB7185" stroke="{ink}" stroke-width="4.5" stroke-linejoin="round"/>')
        g.append('<path d="M -18 52 L 18 52 L 14 58 L -14 58 Z" fill="#FFFFFF"/>')
    elif mouth_kind == "serene":
        g.append(f'<path d="M -16 54 Q 0 62 16 54" fill="none" stroke="{ink}" stroke-width="4.5" stroke-linecap="round"/>')
    else:  # determined
        g.append(f'<path d="M -20 56 Q 0 52 20 56" fill="none" stroke="{ink}" stroke-width="5.5" stroke-linecap="round"/>')
        g.append('<line x1="-10" y1="64" x2="10" y2="64" stroke="#475569" stroke-width="2.5" stroke-linecap="round"/>')
    g.append("</g>")
    return "".join(defs), "".join(g)


def _svg_icon_cell(idx, cx, cy, cw, ch, variant="cartoon"):
    mx, my = cx + cw / 2.0, cy + ch / 2.0
    ink = "#05070B"
    defs = []
    # Keep all illustration coordinates cleanly inside +/-185 of cell center (512x512 cell)
    g = [f'<g transform="translate({mx:.1f},{my:.1f})">']
    g.append('<ellipse cx="0" cy="148" rx="126" ry="26" fill="#05070B" fill-opacity="0.22"/>')

    if variant == "cartoon":
        # 0: backpack, 1: summon, 2: swords, 3: shop, 4: coin, 5: gem, 6: clover, 7: potion, 8: crown, 9: scroll, 10: portal, 11: gear
        if idx == 0:  # icon_backpack
            defs.append('<linearGradient id="bp_b" x1="0" y1="-1" x2="0" y2="1"><stop offset="0%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#1D4ED8"/></linearGradient>')
            defs.append('<linearGradient id="bp_l" x1="0" y1="-1" x2="0" y2="1"><stop offset="0%" stop-color="#60A5FA"/><stop offset="100%" stop-color="#2563EB"/></linearGradient>')
            g.append(f'<path d="M -54 -130 C -54 -168 54 -168 54 -130" fill="none" stroke="{ink}" stroke-width="26" stroke-linecap="round"/>')
            g.append('<path d="M -54 -130 C -54 -168 54 -168 54 -130" fill="none" stroke="#FACC15" stroke-width="12" stroke-linecap="round"/>')
            g.append(f'<rect x="-126" y="-120" width="252" height="260" rx="52" fill="url(#bp_b)" stroke="{ink}" stroke-width="16"/>')
            g.append(f'<rect x="-134" y="-128" width="268" height="126" rx="44" fill="url(#bp_l)" stroke="{ink}" stroke-width="16"/>')
            g.append(f'<rect x="-86" y="24" width="172" height="92" rx="22" fill="#1E1B4B" stroke="{ink}" stroke-width="12"/>')
            g.append(f'<rect x="-34" y="-32" width="68" height="58" rx="14" fill="#FACC15" stroke="{ink}" stroke-width="12"/>')
            g.append('<path d="M -100 -104 L 40 -104 L 10 -72 L -100 -72 Z" fill="#E0F2FE" fill-opacity="0.55"/>')
        elif idx == 1:  # icon_summon: faceted amethyst-cyan summon crystal + golden arcane ring
            defs.append('<linearGradient id="sm_g" x1="0" y1="-1" x2="1" y2="1"><stop offset="0%" stop-color="#38BDF8"/><stop offset="55%" stop-color="#A855F7"/><stop offset="100%" stop-color="#4C1D95"/></linearGradient>')
            g.append(f'<ellipse cx="0" cy="0" rx="164" ry="56" transform="rotate(-22)" fill="none" stroke="{ink}" stroke-width="20"/>')
            g.append('<ellipse cx="0" cy="0" rx="164" ry="56" transform="rotate(-22)" fill="none" stroke="#FACC15" stroke-width="10"/>')
            g.append(f'<polygon points="0,-168 112,-14 0,164 -112,-14" fill="url(#sm_g)" stroke="{ink}" stroke-width="16" stroke-linejoin="round"/>')
            g.append('<polygon points="0,-168 112,-14 0,24 -42,-28" fill="#E0F2FE" fill-opacity="0.32"/>')
            g.append(f'<polygon points="-146,-46 -94,-24 -118,34" fill="#38BDF8" stroke="{ink}" stroke-width="10" stroke-linejoin="round"/>')
            g.append(f'<polygon points="146,-46 94,-24 118,34" fill="#FACC15" stroke="{ink}" stroke-width="10" stroke-linejoin="round"/>')
            g.append('<path d="M -118 -118 L -110 -142 L -102 -118 L -78 -110 L -102 -102 L -110 -78 L -118 -102 L -142 -110 Z" fill="#FACC15" stroke="#05070B" stroke-width="5"/>')
        elif idx == 2:  # icon_swords: crossed curved anime katanas + golden tsuba + cyan/gold slash arcs
            defs.append('<linearGradient id="sw_c" x1="-1" y1="1" x2="1" y2="-1"><stop offset="0%" stop-color="#2563EB"/><stop offset="60%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#E0F2FE"/></linearGradient>')
            defs.append('<linearGradient id="sw_g" x1="-1" y1="-1" x2="1" y2="1"><stop offset="0%" stop-color="#FEF08A"/><stop offset="60%" stop-color="#FACC15"/><stop offset="100%" stop-color="#B45309"/></linearGradient>')
            # Cyan slash swoosh behind
            g.append('<path d="M -154 -34 C -112 -152 46 -178 148 -98 C 52 -136 -74 -110 -124 -14 Z" fill="#38BDF8" fill-opacity="0.72" stroke="#05070B" stroke-width="7"/>')
            # Blade 1 (bottom-left to top-right)
            g.append(f'<path d="M -138 148 L -78 88 L 136 -142 L 154 -152 L 134 -102 L -56 108 Z" fill="url(#sw_c)" stroke="{ink}" stroke-width="14" stroke-linejoin="round"/>')
            g.append('<path d="M -62 92 L 138 -134" stroke="#FFFFFF" stroke-width="6" stroke-linecap="round"/>')
            g.append(f'<rect x="-108" y="64" width="66" height="22" rx="8" transform="rotate(45 -75 75)" fill="#FACC15" stroke="{ink}" stroke-width="10"/>')
            # Blade 2 (top-left to bottom-right)
            g.append(f'<path d="M 138 148 L 78 88 L -136 -142 L -154 -152 L -134 -102 L 56 108 Z" fill="url(#sw_g)" stroke="{ink}" stroke-width="14" stroke-linejoin="round"/>')
            g.append('<path d="M 62 92 L -138 -134" stroke="#FFFBEB" stroke-width="6" stroke-linecap="round"/>')
            g.append(f'<rect x="42" y="64" width="66" height="22" rx="8" transform="rotate(-45 75 75)" fill="#38BDF8" stroke="{ink}" stroke-width="10"/>')
            g.append(f'<circle cx="0" cy="-16" r="26" fill="#F43F5E" stroke="{ink}" stroke-width="11"/>')
            g.append('<circle cx="-6" cy="-22" r="9" fill="#FFFFFF" fill-opacity="0.75"/>')
        elif idx == 3:  # icon_shop: pink-crimson woven shopping basket w/ handles
            defs.append('<linearGradient id="sp_b" x1="0" y1="-1" x2="0" y2="1"><stop offset="0%" stop-color="#FB7185"/><stop offset="60%" stop-color="#E11D48"/><stop offset="100%" stop-color="#881337"/></linearGradient>')
            g.append(f'<path d="M -92 -38 L -42 -136 M 92 -38 L 42 -136" fill="none" stroke="{ink}" stroke-width="28" stroke-linecap="round"/>')
            g.append('<path d="M -92 -38 L -42 -136 M 92 -38 L 42 -136" fill="none" stroke="#F8FAFC" stroke-width="14" stroke-linecap="round"/>')
            g.append(f'<polygon points="-142,-36 142,-36 112,126 -112,126" fill="url(#sp_b)" stroke="{ink}" stroke-width="16" stroke-linejoin="round"/>')
            g.append(f'<rect x="-158" y="-56" width="316" height="44" rx="18" fill="#FDA4AF" stroke="{ink}" stroke-width="14"/>')
            for bx in (-66, 0, 66):
                g.append(f'<line x1="{bx}" y1="12" x2="{int(bx * 0.84)}" y2="96" stroke="#881337" stroke-width="16" stroke-linecap="round"/>')
            g.append('<rect x="-132" y="-46" width="164" height="14" rx="7" fill="#FFFFFF" fill-opacity="0.55"/>')
        elif idx == 4:  # icon_coin: stacked gleaming gold ingot bars
            defs.append('<linearGradient id="ig_t" x1="0" y1="-1" x2="1" y2="1"><stop offset="0%" stop-color="#FEF9C3"/><stop offset="55%" stop-color="#FACC15"/><stop offset="100%" stop-color="#CA8A04"/></linearGradient>')
            for gx, gy in [(-56, 36), (56, 36), (0, -34)]:
                g.append(f'<polygon points="{gx - 88},{gy + 42} {gx + 88},{gy + 42} {gx + 68},{gy - 22} {gx - 68},{gy - 22}" fill="url(#ig_t)" stroke="{ink}" stroke-width="14" stroke-linejoin="round"/>')
                g.append(f'<polygon points="{gx - 62},{gy - 16} {gx + 62},{gy - 16} {gx + 48},{gy - 48} {gx - 48},{gy - 48}" fill="#FEF08A" stroke="{ink}" stroke-width="12" stroke-linejoin="round"/>')
                g.append(f'<line x1="{gx - 40}" y1="{gy - 32}" x2="{gx + 40}" y2="{gy - 32}" stroke="#FFFFFF" stroke-width="7" stroke-linecap="round" stroke-opacity="0.75"/>')
        elif idx == 5:  # icon_gem: faceted amethyst-cyan-magenta star crystal gem
            defs.append('<linearGradient id="gm_g" x1="-1" y1="-1" x2="1" y2="1"><stop offset="0%" stop-color="#67E8F9"/><stop offset="50%" stop-color="#A855F7"/><stop offset="100%" stop-color="#EC4899"/></linearGradient>')
            g.append(f'<polygon points="-86,-134 86,-134 154,-24 0,152 -154,-24" fill="url(#gm_g)" stroke="{ink}" stroke-width="16" stroke-linejoin="round"/>')
            g.append(f'<polygon points="-86,-134 86,-134 110,-24 -110,-24" fill="#E0F2FE" fill-opacity="0.42" stroke="{ink}" stroke-width="8"/>')
            g.append('<polygon points="-64,-116 24,-116 8,-36 -80,-36" fill="#FFFFFF" fill-opacity="0.82"/>')
            g.append(f'<polygon points="-110,-24 110,-24 0,152" fill="#4C1D95" fill-opacity="0.42" stroke="{ink}" stroke-width="7"/>')
        elif idx == 6:  # icon_clover: faceted emerald-cyan lucky star-crest (no blob circles)
            defs.append('<linearGradient id="cl_g" x1="-1" y1="-1" x2="1" y2="1"><stop offset="0%" stop-color="#34D399"/><stop offset="60%" stop-color="#10B981"/><stop offset="100%" stop-color="#047857"/></linearGradient>')
            g.append(f'<path d="M 0 -158 L 44 -44 L 158 0 L 44 44 L 0 158 L -44 44 L -158 0 L -44 -44 Z" fill="url(#cl_g)" stroke="{ink}" stroke-width="16" stroke-linejoin="round"/>')
            g.append('<path d="M 0 -130 L 28 -28 L 130 0 L 0 0 Z" fill="#6EE7B7" fill-opacity="0.6"/>')
            g.append(f'<circle cx="0" cy="0" r="42" fill="#FACC15" stroke="{ink}" stroke-width="11"/>')
            g.append('<circle cx="-12" cy="-12" r="13" fill="#FEF9C3"/>')
        elif idx == 7:  # icon_potion: glass elixir bottle w/ glowing cyan wave
            defs.append('<linearGradient id="pt_g" x1="0" y1="-1" x2="0" y2="1"><stop offset="0%" stop-color="#38BDF8"/><stop offset="100%" stop-color="#1D4ED8"/></linearGradient>')
            g.append(f'<rect x="-48" y="-142" width="96" height="86" rx="18" fill="#FACC15" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<circle cx="0" cy="36" r="118" fill="#141933" stroke="{ink}" stroke-width="16"/>')
            g.append('<path d="M -98 22 C -46 -6 38 48 98 18 A 102 102 0 1 1 -98 22 Z" fill="url(#pt_g)" stroke="#05070B" stroke-width="9"/>')
            g.append('<ellipse cx="-44" cy="-24" rx="22" ry="38" transform="rotate(24 -44 -24)" fill="#FFFFFF" fill-opacity="0.72"/>')
        elif idx == 8:  # icon_crown: mythic royal gold crown w/ cyan/amethyst/crimson jewels
            defs.append('<linearGradient id="cr_g" x1="0" y1="-1" x2="0" y2="1"><stop offset="0%" stop-color="#FEF08A"/><stop offset="55%" stop-color="#FACC15"/><stop offset="100%" stop-color="#B45309"/></linearGradient>')
            g.append(f'<polygon points="-146,108 -162,-92 -72,4 0,-138 72,4 162,-92 146,108" fill="url(#cr_g)" stroke="{ink}" stroke-width="16" stroke-linejoin="round"/>')
            g.append(f'<rect x="-146" y="66" width="292" height="48" rx="14" fill="#B45309" stroke="{ink}" stroke-width="13"/>')
            g.append(f'<circle cx="0" cy="24" r="28" fill="#38BDF8" stroke="{ink}" stroke-width="10"/>')
            g.append(f'<circle cx="-86" cy="32" r="22" fill="#A855F7" stroke="{ink}" stroke-width="9"/>')
            g.append(f'<circle cx="86" cy="32" r="22" fill="#F43F5E" stroke="{ink}" stroke-width="9"/>')
        elif idx == 9:  # icon_scroll: rolled dojo scroll w/ royal blue caps & crimson wax seal
            g.append(f'<rect x="-124" y="-120" width="248" height="240" rx="28" fill="#FEF3C7" stroke="{ink}" stroke-width="15"/>')
            g.append(f'<rect x="-152" y="-142" width="304" height="52" rx="24" fill="#2563EB" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<line x1="-76" y1="-44" x2="76" y2="-44" stroke="{ink}" stroke-width="16" stroke-linecap="round"/>')
            g.append(f'<line x1="-76" y1="-2" x2="46" y2="-2" stroke="{ink}" stroke-width="16" stroke-linecap="round"/>')
            g.append(f'<circle cx="0" cy="64" r="44" fill="#F43F5E" stroke="{ink}" stroke-width="12"/>')
            g.append('<circle cx="-12" cy="52" r="13" fill="#FDA4AF"/>')
        elif idx == 10:  # icon_portal: swirling cyan/amethyst energy ring
            g.append(f'<circle cx="0" cy="0" r="144" fill="#1E1B4B" stroke="{ink}" stroke-width="16"/>')
            g.append(f'<circle cx="0" cy="0" r="112" fill="#2563EB" stroke="{ink}" stroke-width="11"/>')
            g.append(f'<circle cx="0" cy="0" r="78" fill="#A855F7" stroke="{ink}" stroke-width="10"/>')
            g.append(f'<circle cx="0" cy="0" r="46" fill="#38BDF8" stroke="{ink}" stroke-width="8"/>')
            g.append('<circle cx="-12" cy="-12" r="20" fill="#FFFFFF" fill-opacity="0.9"/>')
        else:  # icon_gear: chamfered slate-blue gear w/ glowing cyan core
            teeth = []
            for k in range(8):
                a = k * math.pi / 4.0
                tx, ty = math.cos(a) * 124, math.sin(a) * 124
                teeth.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="36" fill="#64748B" stroke="{ink}" stroke-width="13"/>')
            g.extend(teeth)
            g.append(f'<circle cx="0" cy="0" r="114" fill="#CBD5E1" stroke="{ink}" stroke-width="15"/>')
            g.append(f'<circle cx="0" cy="0" r="54" fill="#38BDF8" stroke="{ink}" stroke-width="12"/>')
            g.append('<circle cx="-16" cy="-16" r="16" fill="#FFFFFF" fill-opacity="0.85"/>')
    else:
        # icons_sheet (0..11): summon, deck, battle, codex, quest, shop, settings, rewards, coin, gem, spark, shield
        if idx == 0:  # summon
            g.append(f'<polygon points="0,-160 96,0 0,160 -96,0" fill="#38BDF8" stroke="{ink}" stroke-width="15" stroke-linejoin="round"/>')
            g.append(f'<polygon points="-152,-34 -96,-8 -114,52" fill="#FACC15" stroke="{ink}" stroke-width="12" stroke-linejoin="round"/>')
            g.append(f'<polygon points="152,-34 96,-8 114,52" fill="#FACC15" stroke="{ink}" stroke-width="12" stroke-linejoin="round"/>')
        elif idx == 1:  # deck
            g.append(f'<rect x="-122" y="-134" width="144" height="236" rx="22" fill="#141933" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<rect x="-22" y="-102" width="144" height="236" rx="22" fill="#38BDF8" stroke="{ink}" stroke-width="14"/>')
            g.append('<polygon points="50,-38 82,16 50,70 18,16" fill="#FEF08A" stroke="#05070B" stroke-width="8"/>')
        elif idx == 2:  # battle
            g.append(f'<line x1="-126" y1="126" x2="126" y2="-126" stroke="{ink}" stroke-width="44" stroke-linecap="round"/>')
            g.append('<line x1="-126" y1="126" x2="126" y2="-126" stroke="#38BDF8" stroke-width="24" stroke-linecap="round"/>')
            g.append(f'<line x1="-126" y1="-126" x2="126" y2="126" stroke="{ink}" stroke-width="44" stroke-linecap="round"/>')
            g.append('<line x1="-126" y1="-126" x2="126" y2="126" stroke="#FACC15" stroke-width="24" stroke-linecap="round"/>')
            g.append(f'<circle cx="0" cy="0" r="32" fill="#141933" stroke="{ink}" stroke-width="12"/>')
        elif idx == 3:  # codex
            g.append(f'<rect x="-148" y="-114" width="148" height="228" rx="18" fill="#141933" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<rect x="0" y="-114" width="148" height="228" rx="18" fill="#F8FAFC" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<rect x="44" y="-114" width="40" height="142" fill="#F43F5E" stroke="{ink}" stroke-width="10"/>')
        elif idx == 4:  # quest
            g.append(f'<rect x="-126" y="-122" width="252" height="244" rx="24" fill="#FEF3C7" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<circle cx="0" cy="60" r="42" fill="#F43F5E" stroke="{ink}" stroke-width="12"/>')
            g.append(f'<line x1="-76" y1="-54" x2="76" y2="-54" stroke="{ink}" stroke-width="16" stroke-linecap="round"/>')
        elif idx == 5:  # shop
            g.append(f'<rect x="-122" y="-32" width="244" height="162" rx="22" fill="#141933" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<polygon points="-148,-32 -100,-136 100,-136 148,-32" fill="#38BDF8" stroke="{ink}" stroke-width="14" stroke-linejoin="round"/>')
        elif idx == 6:  # settings
            for k in range(6):
                a = k * math.pi / 3.0
                g.append(f'<circle cx="{math.cos(a) * 116:.1f}" cy="{math.sin(a) * 116:.1f}" r="36" fill="#38BDF8" stroke="{ink}" stroke-width="12"/>')
            g.append(f'<circle cx="0" cy="0" r="108" fill="#141933" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<circle cx="0" cy="0" r="46" fill="#FACC15" stroke="{ink}" stroke-width="11"/>')
        elif idx == 7:  # rewards
            g.append(f'<rect x="-140" y="-102" width="280" height="224" rx="26" fill="#2563EB" stroke="{ink}" stroke-width="14"/>')
            g.append(f'<rect x="-140" y="-22" width="280" height="44" fill="#FACC15" stroke="{ink}" stroke-width="10"/>')
            g.append(f'<rect x="-32" y="-102" width="64" height="224" fill="#F43F5E" stroke="{ink}" stroke-width="10"/>')
        elif idx == 8:  # coin
            g.append(f'<circle cx="0" cy="0" r="138" fill="#FACC15" stroke="{ink}" stroke-width="15"/>')
            g.append(f'<circle cx="0" cy="0" r="88" fill="#FEF08A" stroke="{ink}" stroke-width="10"/>')
        elif idx == 9:  # gem
            g.append(f'<polygon points="-90,-118 90,-118 148,-18 0,146 -148,-18" fill="#38BDF8" stroke="{ink}" stroke-width="15" stroke-linejoin="round"/>')
            g.append('<polygon points="-58,-98 22,-98 4,-32 -70,-32" fill="#FFFFFF" fill-opacity="0.75"/>')
        elif idx == 10:  # spark
            g.append(f'<polygon points="24,-152 -98,16 10,16 -32,152 104,-16 -4,-16" fill="#FACC15" stroke="{ink}" stroke-width="14" stroke-linejoin="round"/>')
        else:  # shield
            g.append(f'<polygon points="-124,-134 124,-134 116,32 0,152 -116,32" fill="#2563EB" stroke="{ink}" stroke-width="15" stroke-linejoin="round"/>')
            g.append(f'<polygon points="-86,-96 86,-96 80,18 0,108 -80,18" fill="#38BDF8" stroke="{ink}" stroke-width="8" stroke-linejoin="round"/>')

    g.append("</g>")
    return "".join(defs), "".join(g)


def _svg_hollow_frame(idx, cx, cy, cw, ch, is_card_border=False):
    ink = "#05070B"
    tiers = [
        ("#CBD5E1", "#64748B", "#F8FAFC"),  # common steel-silver
        ("#4ADE80", "#16A34A", "#DCFCE7"),  # uncommon emerald
        ("#38BDF8", "#2563EB", "#E0F2FE"),  # rare sky-blue
        ("#C084FC", "#7E22CE", "#F3E8FF"),  # epic vivid-violet
        ("#FDE047", "#CA8A04", "#FEF9C3"),  # legendary radiant-gold
        ("#22D3EE", "#EC4899", "#FDE047"),  # mythic prismatic cyan-magenta-gold
        ("#FB7185", "#B45309", "#FEF08A"),  # legacy crimson-gold
    ]
    hi, lo, glint = tiers[idx % len(tiers)]
    pad_x = 24 if is_card_border else 42
    pad_y = 24 if is_card_border else 38
    fx0, fy0 = cx + pad_x, cy + pad_y
    fw, fh = cw - 2 * pad_x, ch - 2 * pad_y
    # Razor-thin luminous glowing border frames keeping >=89% transparent center for ViewportFrame cards
    sw = 8 if is_card_border else 12
    rx = 18 if is_card_border else 24
    ink_sw = sw + 4
    defs = [
        f'<linearGradient id="fr_{idx}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{hi}"/><stop offset="50%" stop-color="{lo}"/><stop offset="100%" stop-color="{glint}"/></linearGradient>',
    ]
    body = [
        f'<rect x="{fx0}" y="{fy0}" width="{fw}" height="{fh}" rx="{rx}" ry="{rx}" fill="none" stroke="{ink}" stroke-width="{ink_sw}"/>',
        f'<rect x="{fx0}" y="{fy0}" width="{fw}" height="{fh}" rx="{rx}" ry="{rx}" fill="none" stroke="url(#fr_{idx})" stroke-width="{sw}"/>',
        f'<rect x="{fx0 + 1.5}" y="{fy0 + 1.5}" width="{fw - 3}" height="{fh - 3}" rx="{max(6, rx - 2)}" ry="{max(6, rx - 2)}" fill="none" stroke="{glint}" stroke-width="1.8" stroke-opacity="0.9"/>',
    ]
    if idx >= 3:
        bsz = (14 + idx * 1.5) if is_card_border else (18 + idx * 2)
        body.append(_svg_chamfer_brackets(fx0 - 1, fy0 - 1, fw + 2, fh + 2, bsz, hi, ink))
    if idx >= 4:
        mx = cx + cw / 2.0
        cw_c = 22 if is_card_border else 32
        ch_c = 9 if is_card_border else 14
        body.append(
            f'<polygon points="{mx - cw_c},{fy0 + 1} {mx},{fy0 - ch_c} {mx + cw_c},{fy0 + 1} {mx},{fy0 + ch_c}" '
            f'fill="{glint}" stroke="{ink}" stroke-width="3" stroke-linejoin="round"/>'
        )
    return "".join(defs), "".join(body)


def build_svg_sheet(sheet, pal):
    ink = _hex(parse_color(pal.get("stroke_dark"), (5, 7, 11, 255)), "#05070B")
    accent = _hex(parse_color(pal.get("accent"), (56, 189, 248, 255)), "#38BDF8")
    rim = _hex(parse_color(pal.get("rim"), (37, 99, 235, 255)), "#2563EB")
    danger = _hex(parse_color(pal.get("danger"), (190, 18, 60, 255)), "#BE123C")
    all_defs, all_body = [], []

    if sheet == "panels_sheet":
        w, h, cols, rows = 2048, 1024, 4, 2
        cw, ch = w // cols, h // rows
        # (0,0) modal_glass: obsidian glass + razor-thin 2.5px luminous cyan-sapphire outer rim (zero dot-matrix)
        ds, bs = _svg_panel("p0", (cw - 456) // 2, (ch - 310) // 2, 456, 310, 22, "#07080D", "#0C0F1A", "#67E8F9", "#2563EB", ink, fill_op=0.92, rim_w=2.5, gloss=False)
        all_defs.append(ds); all_body.append(bs)
        # (1,0) title_ribbon: sweeping diagonal winged crest banner
        ds, bs = _svg_winged_ribbon("p1", cw, 0, cw, ch, ink)
        all_defs.append(ds); all_body.append(bs)
        # (2,0) tab_active, (3,0) tab_inactive, (0,1) btn_emerald, (1,1) btn_gold, (2,1) dock_tile, (3,1) inspector_card
        specs = [
            (2, 0, 432, 176, 20, "#60A5FA", "#2563EB", "#E0F2FE", "#38BDF8", 0.96, 2.4, True, False),
            (3, 0, 432, 176, 20, "#0E111B", "#090B12", "#E2E8F0", "#64748B", 0.90, 1.6, False, True),
            (0, 1, 444, 184, 24, "#4ADE80", "#16A34A", "#DCFCE7", "#22C55E", 0.98, 2.5, True, False),
            (1, 1, 444, 184, 24, "#FDE047", "#CA8A04", "#FEF9C3", "#FACC15", 0.98, 2.5, True, False),
            (2, 1, 384, 384, 26, "#0A0D16", "#070910", "#38BDF8", "#A855F7", 0.92, 2.5, False, False),
            (3, 1, 440, 344, 20, "#0F121D", "#090C14", "#94A3B8", "#38BDF8", 0.92, 1.6, False, True),
        ]
        for idx, (col, row, bw, bh, rx, top_c, bot_c, rim_c, acc_c, fop, rw, gl, hl) in enumerate(specs, start=2):
            px = col * cw + (cw - bw) // 2
            py = row * ch + (ch - bh) // 2
            d_s, b_s = _svg_panel(f"p{idx}", px, py, bw, bh, rx, top_c, bot_c, rim_c, acc_c, ink, fill_op=fop, rim_w=rw, gloss=gl, hairline=hl)
            all_defs.append(d_s)
            all_body.append(b_s)
    elif sheet == "chrome_sheet":
        w, h, cols, rows = 2048, 1024, 4, 2
        cw, ch = w // cols, h // rows
        # (0,0) modal_panel: sleek dark obsidian glass w/ razor-thin cyan-sapphire rim
        d_s, b_s = _svg_panel("c0", 30, 92, cw - 60, ch - 184, 22, "#07080D", "#0C0F1A", "#67E8F9", rim, ink, fill_op=0.92, rim_w=2.5, gloss=False)
        all_defs.append(d_s); all_body.append(b_s)
        # (1,0) header_crest
        ds, bs = _svg_winged_ribbon("c1", cw, 0, cw, ch, ink)
        all_defs.append(ds); all_body.append(bs)
        # (2,0) btn_primary, (3,0) btn_secondary, (0,1) btn_danger
        for idx, (col, row, bw, bh, t_c, b_c, r_c, a_c, gl, hl) in enumerate([
            (2, 0, 428, 176, "#4ADE80", "#16A34A", "#DCFCE7", "#22C55E", True, False),
            (3, 0, 428, 176, "#0E111B", "#080A10", "#CBD5E1", "#64748B", False, True),
            (0, 1, 428, 176, "#FB7185", danger, "#FECDD3", "#F43F5E", True, False),
        ]):
            px = col * cw + (cw - bw) // 2
            py = row * ch + (ch - bh) // 2
            ds, bs = _svg_panel(f"cb{idx}", px, py, bw, bh, 22, t_c, b_c, r_c, a_c, ink, fill_op=0.95, rim_w=2.4, gloss=gl, hairline=hl)
            all_defs.append(ds); all_body.append(bs)
        # (1,1) close_orb: glowing spirit-flame [X] orb
        omx, omy = cw + cw / 2.0, ch + ch / 2.0
        ds, bs = _svg_spirit_flame_close_orb("co0", omx, omy + 16, ink)
        all_defs.append(ds); all_body.append(bs)
        # (2,1) progress_track (razor-thin dark bar), (3,1) progress_fill (sleek emerald-to-cyan gradient)
        ds, bs = _svg_panel("pt0", 2 * cw + 34, ch + 214, cw - 68, 84, 16, "#070910", "#05070B", "#475569", "#38BDF8", ink, fill_op=0.94, rim_w=1.8, gloss=False, hairline=True)
        all_defs.append(ds); all_body.append(bs)
        ds, bs = _svg_panel("pf0", 3 * cw + 40, ch + 220, cw - 80, 72, 14, "#4ADE80", "#22D3EE", "#DCFCE7", "#38BDF8", ink, fill_op=0.98, rim_w=2.0, gloss=True)
        all_defs.append(ds); all_body.append(bs)
    elif sheet in ("cartoon_icons_sheet", "icons_sheet"):
        w, h, cols, rows = 2048, 1536, 4, 3
        cw, ch = w // cols, h // rows
        var = "cartoon" if sheet == "cartoon_icons_sheet" else "icons"
        for idx in range(12):
            r, c = divmod(idx, cols)
            ds, bs = _svg_icon_cell(idx, c * cw, r * ch, cw, ch, variant=var)
            all_defs.append(ds); all_body.append(bs)
    elif sheet in ("rarity_frames_sheet", "card_borders_sheet"):
        w, h, cols, rows = 2048, 1424, 4, 2
        cw, ch = w // cols, h // rows
        for idx in range(7):
            r, c = divmod(idx, cols)
            ds, bs = _svg_hollow_frame(idx, c * cw, r * ch, cw, ch, is_card_border=(sheet == "card_borders_sheet"))
            all_defs.append(ds); all_body.append(bs)
    elif sheet == "anime_faces_sheet":
        w, h, cols, rows = 1024, 512, 4, 2
        cw, ch = w // cols, h // rows
        for idx in range(8):
            r, c = divmod(idx, cols)
            ds, bs = _svg_anime_face_cell(idx, c * cw, r * ch, cw, ch)
            all_defs.append(ds); all_body.append(bs)
    else:
        return None, None, None

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
        f'<defs>{"".join(all_defs)}</defs>'
        f'{"".join(all_body)}'
        f'</svg>'
    )
    return svg, w, h


def lerp_col(c1, c2, t):
    return tuple(int(round(c1[k] + (c2[k] - c1[k]) * t)) for k in range(4))


def draw_bevel_panel(d, box, radius, fill_top, fill_bot, rim, stroke_dark, rim_w=4):
    x0, y0, x1, y1 = box
    d.rounded_rectangle((x0, y0, x1, y1), radius=radius, fill=fill_top, outline=stroke_dark, width=rim_w + 2)
    steps = max(8, min(64, (y1 - y0) // 4))
    for i in range(steps):
        t = i / max(1, steps - 1)
        iy0 = y0 + int((y1 - y0) * i / steps)
        iy1 = y0 + int((y1 - y0) * (i + 1) / steps)
        col = lerp_col(fill_top, fill_bot, t)
        pad = rim_w + 2
        if x1 - pad > x0 + pad and iy1 > iy0:
            d.rectangle((x0 + pad, iy0, x1 - pad, iy1), fill=col)
    d.rounded_rectangle((x0 + 3, y0 + 3, x1 - 3, y1 - 3), radius=max(4, radius - 3), outline=rim, width=rim_w)
    d.line([(x0 + radius, y0 + rim_w + 6), (x1 - radius, y0 + rim_w + 6)], fill=(255, 255, 255, 90), width=3)


def do_render_ui_sheet(req):
    sheet = req["sheet"]
    pal = req["palette"]
    max_bytes = int(req.get("max_bytes", 5 * 1024 * 1024))

    svg_str, sw, sh = build_svg_sheet(sheet, pal)
    if svg_str is not None:
        svg_img = render_svg_to_png(svg_str, sw, sh)
        if svg_img is not None:
            info = save_and_verify(svg_img, req["out_abs"], max_bytes)
            print(json.dumps({"ok": True, "renderer": "svg_rsvg", **info}))
            return

    # Deterministic Pillow fallback when rsvg-convert is absent
    chroma = parse_color(req.get("chroma", "#00FF00"))
    surface = parse_color(pal["surface"])
    elevated = parse_color(pal["surface_elevated"])
    accent = parse_color(pal["accent"])
    rim = parse_color(pal["rim"])
    danger = parse_color(pal["danger"])
    stroke = parse_color(pal["stroke_dark"])
    crest_fill = parse_color(pal["crest_fill"])
    crest_trim = parse_color(pal["crest_trim"])

    ss = 2
    if sheet == "chrome_sheet":
        w, h = 2048, 1024
        cols, rows = 4, 2
        cw, ch = (w * ss) // cols, (h * ss) // rows
        canvas = Image.new("RGBA", (w * ss, h * ss), chroma)
        d = ImageDraw.Draw(canvas)
        draw_bevel_panel(d, (80, 80, cw - 80, ch - 80), 40, elevated, surface, rim, stroke, rim_w=6)
        cx, cy = cw, 0
        mx, my = cx + cw // 2, cy + ch // 2
        kite = [(cx + 90, my + 24), (cx + 180, my - 90), (mx, my - 130), (cx + cw - 180, my - 90), (cx + cw - 90, my + 24), (cx + cw - 160, my + 100), (cx + 160, my + 100)]
        d.polygon(kite, fill=crest_fill, outline=stroke)
        d.polygon([(mx, my - 64), (mx + 44, my), (mx, my + 64), (mx - 44, my)], fill=accent, outline=stroke)
        draw_bevel_panel(d, (cw * 2 + 100, 250, cw * 3 - 100, ch - 250), 36, accent, lerp_col(accent, stroke, 0.25), crest_trim, stroke, rim_w=6)
        draw_bevel_panel(d, (cw * 3 + 100, 250, cw * 4 - 100, ch - 250), 36, elevated, surface, rim, stroke, rim_w=5)
        draw_bevel_panel(d, (100, ch + 250, cw - 100, ch * 2 - 250), 36, danger, lerp_col(danger, stroke, 0.28), (252, 165, 165, 255), stroke, rim_w=6)
        cx, cy = cw, ch
        mx, my = cx + cw // 2, cy + ch // 2
        r = 220
        d.ellipse((mx - r, my - r, mx + r, my + r), fill=(190, 18, 60, 255), outline=stroke, width=14)
        d.line([(mx - 76, my - 76), (mx + 76, my + 76)], fill=(248, 250, 252, 255), width=24)
        d.line([(mx + 76, my - 76), (mx - 76, my + 76)], fill=(248, 250, 252, 255), width=24)
        draw_bevel_panel(d, (cw * 2 + 80, ch + 360, cw * 3 - 80, ch * 2 - 360), 28, surface, lerp_col(surface, (0, 0, 0, 255), 0.3), rim, stroke, rim_w=4)
        draw_bevel_panel(d, (cw * 3 + 90, ch + 370, cw * 4 - 90, ch * 2 - 370), 24, accent, rim, (255, 255, 255, 180), stroke, rim_w=4)
        out_img = canvas.resize((w, h), Image.Resampling.LANCZOS)
    elif sheet in ("icons_sheet", "cartoon_icons_sheet"):
        w, h = 2048, 1536
        cols, rows = 4, 3
        cw, ch = (w * ss) // cols, (h * ss) // rows
        canvas = Image.new("RGBA", (w * ss, h * ss), chroma)
        d = ImageDraw.Draw(canvas)
        for idx in range(12):
            r, c = divmod(idx, cols)
            mx, my = c * cw + cw // 2, r * ch + ch // 2
            d.ellipse((mx - 160, my - 160, mx + 160, my + 160), fill=accent if idx % 2 == 0 else crest_trim, outline=stroke, width=18)
        out_img = canvas.resize((w, h), Image.Resampling.LANCZOS)
    elif sheet in ("rarity_frames_sheet", "card_borders_sheet"):
        w, h = 2048, 1424
        cols, rows = 4, 2
        cw, ch = (w * ss) // cols, (h * ss) // rows
        canvas = Image.new("RGBA", (w * ss, h * ss), chroma)
        d = ImageDraw.Draw(canvas)
        for idx in range(7):
            r, c = divmod(idx, cols)
            fx0, fy0, fx1, fy1 = c * cw + 80, r * ch + 70, (c + 1) * cw - 80, (r + 1) * ch - 70
            d.rounded_rectangle((fx0, fy0, fx1, fy1), radius=48, fill=rim, outline=stroke, width=14)
            d.rounded_rectangle((fx0 + 70, fy0 + 70, fx1 - 70, fy1 - 70), radius=26, fill=chroma, outline=accent, width=8)
        out_img = canvas.resize((w, h), Image.Resampling.LANCZOS)
    elif sheet == "panels_sheet":
        w, h = 2048, 1024
        cols, rows = 4, 2
        cw, ch = (w * ss) // cols, (h * ss) // rows
        canvas = Image.new("RGBA", (w * ss, h * ss), chroma)
        d = ImageDraw.Draw(canvas)
        for idx in range(8):
            r, c = divmod(idx, cols)
            draw_bevel_panel(d, (c * cw + 80, r * ch + 140, (c + 1) * cw - 80, (r + 1) * ch - 140), 40, elevated, surface, rim, stroke, rim_w=6)
        out_img = canvas.resize((w, h), Image.Resampling.LANCZOS)
    elif sheet == "anime_faces_sheet":
        w, h = 1024, 512
        cols, rows = 4, 2
        cw, ch = (w * ss) // cols, (h * ss) // rows
        canvas = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        for idx in range(8):
            r, c = divmod(idx, cols)
            mx, my = c * cw + cw // 2, r * ch + ch // 2
            for sx in (-88, 88):
                d.ellipse((mx + sx - 42, my - 64, mx + sx + 42, my + 24), fill=(255, 255, 255, 255), outline=stroke, width=8)
                d.ellipse((mx + sx - 24, my - 48, mx + sx + 24, my + 14), fill=accent, outline=stroke, width=6)
                d.ellipse((mx + sx - 10, my - 32, mx + sx + 10, my - 4), fill=stroke)
                d.ellipse((mx + sx - 18, my - 42, mx + sx - 4, my - 28), fill=(255, 255, 255, 255))
            d.arc((mx - 44, my + 56, mx + 44, my + 104), start=15, end=165, fill=stroke, width=10)
        out_img = canvas.resize((w, h), Image.Resampling.LANCZOS)
    else:
        fail(f"Unknown UI sheet recipe '{sheet}'.")

    info = save_and_verify(out_img, req["out_abs"], max_bytes)
    print(json.dumps({"ok": True, "renderer": "pillow_fallback", **info}))


FORBIDDEN_GENERIC_STYLE_WORDS = (
    "gouache",
    "impasto",
    "chiaroscuro",
    "cel shaded generic",
    "ai art",
)


def build_direct_style_prompt(
    subject: str,
    camera_angle: str,
    ref_images: list[str],
    kind: str = "card",
    extra_constraints: str = "",
) -> str:
    """Build a direct-style-transfer prompt free of generic AI style buzzwords."""
    if not ref_images:
        raise ValueError("Direct style transfer requires >= 1 verified human --ref-image path.")
    low_sub = subject.lower()
    for bad in FORBIDDEN_GENERIC_STYLE_WORDS:
        if bad in low_sub:
            raise ValueError(f"Remove generic style buzzword '{bad}' — transfer style directly from ref.")
    if kind == "store_poster":
        base = (
            f"Copy the exact art style, linework, palette, and single movie poster composition from the refs. "
            f"ONE poster only per image (R6 character likeness). Camera: {camera_angle}. Subject: {subject}."
        )
    elif kind == "card_border":
        base = (
            f"Copy the crisp ornate frame style from ref, hollow pure #00FF00 interior window (>=85% open), "
            f"edge-hugging border only. Subject: {subject}."
        )
    elif kind == "chained_12frame":
        base = (
            f"Copy the exact art style, linework, and palette from ref 1, and continue sequentially right after "
            f"Bottom-Right of ref 2 in an identical borderless 2x2 grid (TL -> TR -> BL -> BR), "
            f"flat solid #00FF00 chroma background, zero grid lines, zero text, strictly 2 arms and 2 hands total per panel. "
            f"Camera: {camera_angle}. Subject: {subject}."
        )
    else:
        base = (
            f"Copy the exact brushwork, lighting, palette, and simplified moody background directly from ref 1. "
            f"Camera angle: {camera_angle}. Strictly 2 arms and 2 hands, canonical weapon silhouette, "
            f"mature shonen action without graphic gore, zero text or borders. Subject: {subject}."
        )
    if extra_constraints:
        base += f" {extra_constraints.strip()}"
    return base


def build_chatgpt_imagegen_cmd(
    prompt: str,
    out_path: str,
    ref_images: list[str],
    character_art: bool = True,
    submit_method: str = "button",
) -> list[str]:
    """Assemble repeatable --ref-image CLI command with close-tabs-by-default (NEVER --keep-tab)."""
    if not ref_images:
        raise ValueError("build_chatgpt_imagegen_cmd requires at least one --ref-image.")
    cmd = ["chatgpt-imagegen", prompt, "--mode", "edit"]
    for ref in ref_images:
        cmd.extend(["--ref-image", str(ref)])
    if character_art:
        cmd.append("--character-art")
    cmd.extend(["--submit-method", submit_method, "-o", str(out_path), "--json"])
    return cmd


def do_prepare_imagegen_brief(req):
    kind = req.get("kind", "card")
    refs = list(req.get("ref_images") or [])
    prompt = build_direct_style_prompt(
        subject=req.get("subject", ""),
        camera_angle=req.get("camera_angle", "three-quarter dynamic angle"),
        ref_images=refs,
        kind=kind,
        extra_constraints=req.get("constraints", ""),
    )
    cmd = build_chatgpt_imagegen_cmd(
        prompt=prompt,
        out_path=req.get("out_abs", "out.png"),
        ref_images=refs,
        character_art=bool(req.get("character_art", True)),
        submit_method=req.get("submit_method", "button"),
    )
    print(json.dumps({"ok": True, "kind": kind, "prompt": prompt, "cmd": cmd}))


def main():
    req = json.loads(sys.stdin.read() or "{}")
    mode = req.get("mode", "")
    if mode == "slice_sheet":
        do_slice_sheet(req)
    elif mode == "render_ui_sheet":
        do_render_ui_sheet(req)
    elif mode == "prepare_imagegen_brief":
        do_prepare_imagegen_brief(req)
    else:
        fail(f"Unsupported ui_sheet_driver mode '{mode}'.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        fail(e)
