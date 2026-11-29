#!/usr/bin/env python3
"""OpenRO v1.47 Stage 0 sheet validator - pure, local, offline.

Decodes an 8-bit non-interlaced PNG with the standard library only (no PIL,
no numpy, no network) and reports whether a turnaround sheet is safe to spend
generation budget on. The decisive check mirrors parity's corner-sampled
foreground mask: a dark frame makes the corner colour disagree with almost the
whole cell, so the honest fraction is ~0.98, not a trim-recoverable 0.46 IoU.

Output: one line prefixed "PYJSON:" with a structured verdict. No image is
modified, no render is fabricated, and no threshold is weakened.
"""

import json
import struct
import sys
import zlib

SCHEMA = "openro-sheet-validate/v1"
# Mirrors asset_forge_parity.py's foreground_mask delta (> 0.06 of 255).
FOREGROUND_DELTA = 0.06
# Blocking criterion from the v1.47 contract.
MAX_CORNER_FOREGROUND = 0.25
# An opaque frame/divider ring must contrast strongly with the cell interior.
# Thin neutral panel guides do not trip this; a dark 2-3 px frame does.
RING_DELTA_MIN = 0.18
BACKGROUND_SPREAD_MAX = 18  # 0..255 per channel, measured inside the edge


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png(path):
    """Return (width, height, flat RGBA bytearray). No external dependency."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < 8 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("invalid PNG signature")
    pos = 8
    width = height = depth = ctype = interlace = 0
    idat = bytearray()
    palette = []
    trns = bytearray()
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        start = pos + 8
        end = start + length
        if end + 4 > len(data):
            raise ValueError("truncated PNG chunk")
        chunk = data[start:end]
        if kind == b"IHDR":
            if length < 13:
                raise ValueError("bad IHDR")
            width, height, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"PLTE":
            palette = [tuple(chunk[i:i + 3]) for i in range(0, len(chunk) - 2, 3)]
        elif kind == b"tRNS":
            trns = bytearray(chunk)
        elif kind == b"IDAT":
            idat.extend(chunk)
        elif kind == b"IEND":
            break
        pos = end + 4
    if width == 0 or height == 0:
        raise ValueError("PNG has zero dimensions")
    if depth != 8 or interlace != 0:
        raise ValueError("only 8-bit non-interlaced PNG is supported")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise ValueError("unsupported PNG colour type %d" % ctype)
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    prev = bytearray(stride)
    out = bytearray(width * height * 4)
    p = 0
    for y in range(height):
        if p >= len(raw):
            raise ValueError("PNG data ended early")
        flt = raw[p]
        p += 1
        if p + stride > len(raw):
            raise ValueError("PNG scanline truncated")
        line = bytearray(raw[p:p + stride])
        p += stride
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if flt == 1:
                line[i] = (line[i] + a) & 0xFF
            elif flt == 2:
                line[i] = (line[i] + b) & 0xFF
            elif flt == 3:
                line[i] = (line[i] + ((a + b) // 2)) & 0xFF
            elif flt == 4:
                line[i] = (line[i] + _paeth(a, b, c)) & 0xFF
            elif flt != 0:
                raise ValueError("unknown PNG filter %d" % flt)
        prev = line
        for x in range(width):
            src = x * channels
            px = line[src:src + channels]
            if ctype == 0:
                r = g = b = px[0]; a = 255
            elif ctype == 2:
                r, g, b = px; a = 255
            elif ctype == 3:
                idx = px[0]
                r, g, b = palette[idx] if idx < len(palette) else (0, 0, 0)
                a = trns[idx] if idx < len(trns) else 255
            elif ctype == 4:
                r = g = b = px[0]; a = px[1]
            else:
                r, g, b, a = px
            dst = (y * width + x) * 4
            out[dst:dst + 4] = bytes((r, g, b, a))
    return width, height, out


def _pixel(px, w, x, y):
    i = (y * w + x) * 4
    return px[i], px[i + 1], px[i + 2], px[i + 3]


def _delta(rgb, bg):
    return max(abs(rgb[0] - bg[0]), abs(rgb[1] - bg[1]), abs(rgb[2] - bg[2])) / 255.0


def _median(values):
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0
    return (ordered[n // 2] if n % 2 else (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0)


def _cell_bounds(width):
    if width >= 9:
        cell = width // 3
        return [(0, cell), (cell, 2 * cell), (2 * cell, width)]
    return [(0, width)]


def analyse(path):
    w, h, px = decode_png(path)
    corners = [_pixel(px, w, x, y) for x, y in
               ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    bg = [sum(c[i] for c in corners) / 4.0 for i in range(3)]

    foreground = 0
    opaque = 0
    alpha_clean = True
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            r, g, b, a = _pixel(px, w, x, y)
            if 0 < a < 255:
                alpha_clean = False
            if a == 0 and (r or g or b):
                alpha_clean = False
            if a < 128:
                continue
            opaque += 1
            if _delta((r, g, b), bg) > FOREGROUND_DELTA:
                foreground += 1
                min_x = min(min_x, x); max_x = max(max_x, x)
                min_y = min(min_y, y); max_y = max(max_y, y)
    corner_fraction = foreground / float(w * h)
    bbox = [min_x, min_y, max_x, max_y] if max_x >= 0 else None

    # Uniform background: sample just inside the perimeter (past any frame)
    # and compare against the per-channel median.
    inset = max(2, min(w, h) // 128)
    xs = list(range(inset, w - inset, max(1, w // 128)))
    ys = list(range(inset, h - inset, max(1, h // 128)))
    edge = []
    for x in xs:
        edge.append(_pixel(px, w, x, inset)[:3])
        edge.append(_pixel(px, w, x, h - 1 - inset)[:3])
    for y in ys:
        edge.append(_pixel(px, w, inset, y)[:3])
        edge.append(_pixel(px, w, w - 1 - inset, y)[:3])
    medians = [_median([p[i] for p in edge]) for i in range(3)]
    # 90th percentile: narrow panel guides must not poison the background
    # estimate, while a genuinely mottled/noisy background still fails.
    deviations = sorted(_delta(p, medians) * 255.0 for p in edge)
    spread = deviations[int(0.9 * (len(deviations) - 1))] if deviations else 0.0
    background_uniform = spread <= BACKGROUND_SPREAD_MAX

    # Thin vertical panel guides (3-view turnaround cells) are reported but
    # are not the same failure as an opaque ring around a cell interior.
    divider_x = []
    if w >= 9:
        step = max(1, h // 128)
        rows = range(0, h, step)
        for centre in (w // 3, (2 * w) // 3):
            hits = 0
            samples = 0
            for x in (max(0, centre - 1), centre, min(w - 1, centre + 1)):
                for y in rows:
                    r, g, b, a = _pixel(px, w, x, y)
                    samples += 1
                    if a >= 128 and _delta((r, g, b), bg) > FOREGROUND_DELTA:
                        hits += 1
            if samples and hits / float(samples) > 0.35:
                divider_x.append(centre)

    # Opaque ring: a high-contrast band around the interior of any cell.
    band = max(2, min(min(w, h) // 100, 4))
    border_ring = False
    ring_cells = []
    for (x0, x1) in _cell_bounds(w):
        cell_w, cell_h = x1 - x0, h
        if cell_w < 16 or h < 16:
            continue
        inner_x0, inner_x1 = x0 + max(band + 2, cell_w // 12), x1 - max(band + 2, cell_w // 12)
        inner_y0, inner_y1 = max(band + 2, h // 12), h - max(band + 2, h // 12)
        if inner_x1 <= inner_x0 or inner_y1 <= inner_y0:
            continue
        centre_rgb = [0.0, 0.0, 0.0]
        step = max(1, max(cell_w, h) // 64)
        coords = [(x, y) for y in range(inner_y0, inner_y1, step)
                  for x in range(inner_x0, inner_x1, step)]
        for x, y in coords:
            p = _pixel(px, w, x, y)
            for i in range(3):
                centre_rgb[i] += p[i]
        n = max(1, len(coords))
        centre_rgb = [v / n for v in centre_rgb]
        ring_hits = 0
        ring_total = 0
        for x in range(x0, x1, max(1, cell_w // 96)):
            for off in range(band + 1):
                for y in (off, h - 1 - off):
                    p = _pixel(px, w, x, y)
                    ring_total += 1
                    if p[3] >= 128 and _delta(p[:3], centre_rgb) > RING_DELTA_MIN:
                        ring_hits += 1
        for y in range(0, h, max(1, h // 96)):
            for off in range(band + 1):
                for x in (x0 + off, x1 - 1 - off):
                    p = _pixel(px, w, x, y)
                    ring_total += 1
                    if p[3] >= 128 and _delta(p[:3], centre_rgb) > RING_DELTA_MIN:
                        ring_hits += 1
        if ring_total and ring_hits / float(ring_total) > 0.5:
            border_ring = True
            ring_cells.append([x0, x1])

    reasons = []
    if corner_fraction >= MAX_CORNER_FOREGROUND:
        reasons.append("corner_foreground_fraction %.4f >= %.2f (poisoned frame/background)" %
                       (corner_fraction, MAX_CORNER_FOREGROUND))
    if border_ring:
        reasons.append("opaque border/divider ring detected around cell interior %s" % ring_cells)
    if not background_uniform:
        reasons.append("background is not uniform (edge spread %.1f > %.1f)" %
                       (spread, BACKGROUND_SPREAD_MAX))
    if not alpha_clean:
        reasons.append("alpha not clean (semi-transparent pixels or RGB behind transparent)")
    if bbox is None:
        reasons.append("no isolated opaque subject found in sheet")

    return {
        "schema": SCHEMA,
        "width": w,
        "height": h,
        "background_uniform": background_uniform,
        "has_panel_dividers": bool(divider_x),
        "divider_x": divider_x,
        "border_ring_detected": border_ring,
        "border_ring_cells": ring_cells,
        "alpha_clean": alpha_clean,
        "subject_bbox": bbox,
        "corner_foreground_fraction": round(corner_fraction, 6),
        "background_spread": round(spread, 3),
        "passed": not reasons,
        "reasons": reasons,
        "notes": ["thin panel dividers are reported, not a blocking ring" if divider_x else
                  "no panel dividers detected"],
        "thresholds": {
            "max_corner_foreground": MAX_CORNER_FOREGROUND,
            "foreground_delta": FOREGROUND_DELTA,
            "ring_delta_min": RING_DELTA_MIN,
            "background_spread_max": BACKGROUND_SPREAD_MAX,
        },
    }


def main(argv):
    sheet = None
    i = 1
    while i < len(argv):
        if argv[i] == "--sheet" and i + 1 < len(argv):
            sheet = argv[i + 1]
            i += 2
        elif not argv[i].startswith("--") and sheet is None:
            sheet = argv[i]
            i += 1
        else:
            i += 1
    if not sheet:
        sys.stderr.write("usage: asset_forge_sheet_validate.py --sheet <png>\n")
        return 2
    try:
        verdict = analyse(sheet)
    except Exception as exc:
        sys.stderr.write("sheet validation failed: %s\n" % exc)
        return 2
    print("PYJSON:" + json.dumps(verdict, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
