#!/usr/bin/env python3
"""Turn a byte-exact ChatGPT 3-view render into a validator-safe 1536x512 sheet.

Consistent layout: ONE shared scale and ONE shared ground line for all three
panels, so the same object height and base position appear in FRONT, SIDE and
BACK. Only background, cropping and scale change; every subject pixel comes from
the original generated PNG. The original is never overwritten. Writes a
<out>.reframe.json receipt that hashes the raw art.
"""
import hashlib, json, math, sys
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw

SHEET_SIZE = (1536, 512)
GROUND_Y = 0.90      # fraction of cell height where every base sits
MAX_FILL = 0.62      # tallest subject may occupy this fraction of the cell height
MAX_WIDTH = 0.84     # widest subject may occupy this fraction of the cell width
MAX_SHEET_FG = 0.215 # total sheet foreground ceiling (< 0.25 Stage-0 validator gate)

src = Path(sys.argv[1]); out = Path(sys.argv[2]); work = Path(sys.argv[3])
work.mkdir(parents=True, exist_ok=True)
im = Image.open(src).convert('RGB')
w, h = im.size
assert w == h * 3, f"expected 3:1 sheet, got {w}x{h}"
cell = h
out_cell = SHEET_SIZE[1]
BG_TOLERANCE = 18    # max per-channel distance still treated as studio background


def matte_flat_background(panel):
    """Cut the flat studio background by flood fill from the panel border.

    Flood fill (not a plain threshold) keeps grey that sits inside the subject.
    """
    w_, h_ = panel.size
    border = ([(x, y) for x in range(w_) for y in (0, h_ - 1)]
              + [(x, y) for y in range(h_) for x in (0, w_ - 1)])
    samples = [panel.getpixel(p) for p in border]
    bg = tuple(sorted(s[c] for s in samples)[len(samples) // 2] for c in range(3))
    r, g, b = ImageChops.difference(panel, Image.new('RGB', panel.size, bg)).split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(
        lambda d: 0 if d <= BG_TOLERANCE else 255)
    for point in border:
        if mask.getpixel(point) == 0:
            ImageDraw.floodfill(mask, point, 128)
    alpha = mask.point(lambda v: 0 if v == 128 else 255)
    if sum(alpha.histogram()[1:]) > 0.9 * w_ * h_:
        raise RuntimeError('background is not a flat studio colour; regenerate the turnaround')
    cut = panel.convert('RGBA')
    cut.putalpha(alpha)
    return cut


subjects = []
panel_boxes = {}
for i, name in enumerate(('front', 'side', 'back')):
    panel = im.crop((i * cell, 0, (i + 1) * cell, h))
    panel.save(work / f'panel_{name}.png')
    matte = matte_flat_background(panel)
    alpha = matte.getchannel('A')
    bbox = alpha.point(lambda p: 255 if p > 12 else 0).getbbox()
    if bbox is None:
        raise RuntimeError(f'no subject found in {name} panel')
    panel_boxes[name] = list(bbox)
    subjects.append((name, matte.crop(bbox)))

# One scale for all panels: the tallest / widest subject sets it.
tallest = max(s.height for _, s in subjects)
widest = max(s.width for _, s in subjects)
scale = min((MAX_FILL * out_cell) / tallest, (MAX_WIDTH * out_cell) / widest)
raw_fg_px = sum(sum(1 for a in s.getchannel('A').getdata() if a >= 128) for _, s in subjects)
est_fg_frac = (raw_fg_px * scale * scale) / float(SHEET_SIZE[0] * SHEET_SIZE[1])
if est_fg_frac > MAX_SHEET_FG:
    scale *= math.sqrt(MAX_SHEET_FG / est_fg_frac)

cells = []
layout = {}
for name, subject in subjects:
    nw = max(1, round(subject.width * scale))
    nh = max(1, round(subject.height * scale))
    resized = subject.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGBA', (out_cell, out_cell), (128, 128, 128, 255))
    x = (out_cell - nw) // 2
    y = round(GROUND_Y * out_cell) - nh          # base sits on the shared ground line
    canvas.paste(resized, (x, y), resized)
    cells.append(canvas.convert('RGB'))
    layout[name] = {'scale': round(scale, 6), 'x': x, 'y': y, 'w': nw, 'h': nh,
                    'groundY': round(GROUND_Y * out_cell)}

sheet = Image.new('RGB', SHEET_SIZE, (128, 128, 128))
for i, c in enumerate(cells):
    sheet.paste(c, (i * out_cell, 0))
sheet.save(out, format='PNG')

raw_sha = hashlib.sha256(src.read_bytes()).hexdigest()
out_sha = hashlib.sha256(out.read_bytes()).hexdigest()
receipt = {
    'schema': 'openro-art-reframe/v2',
    'sourceArt': str(src),
    'sourceArtSha256': raw_sha,
    'sheet': str(out),
    'sheetSha256': out_sha,
    'width': SHEET_SIZE[0], 'height': SHEET_SIZE[1],
    'background': '#808080',
    'panelBorder': False,
    'method': 'flat-background matte + one shared scale + shared ground line + flat #808080 compose',
    'layout': layout,
    'panelBBoxes': panel_boxes,
}
Path(str(out) + '.reframe.json').write_text(json.dumps(receipt, indent=2) + '\n')
print('wrote', out, SHEET_SIZE, 'scale', round(scale, 4), 'receipt', raw_sha[:12])
