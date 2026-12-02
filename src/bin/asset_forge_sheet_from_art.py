#!/usr/bin/env python3
"""Turn a byte-exact ChatGPT 3-view render into a validator-safe 1536x512 sheet.

Consistent layout: ONE shared scale and ONE shared ground line for all three
panels, so the same object height and base position appear in FRONT, SIDE and
BACK. Only background, cropping and scale change; every subject pixel comes from
the original generated PNG. The original is never overwritten. Writes a
<out>.reframe.json receipt that hashes the raw art.
"""
import hashlib, json, math, os, subprocess, sys
from pathlib import Path
from PIL import Image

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
env = dict(os.environ)
env['LD_LIBRARY_PATH'] = '/home/cayleb/Work/scratch/trellis2-local/runtime:/opt/rocm/lib'
cli = '/home/cayleb/Work/scratch/trellis2-local/runtime/trellis-cli'
models = '/home/cayleb/Work/scratch/trellis2-local/models'

subjects = []
panel_boxes = {}
for i, name in enumerate(('front', 'side', 'back')):
    panel = work / f'panel_{name}.png'
    im.crop((i * cell, 0, (i + 1) * cell, h)).save(panel)
    subprocess.run([cli, str(panel), str(work / f'matte_{name}.glb'), '--models', models,
                    '--backend', 'ROCm', '--bg-only'], env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    matte = Image.open(work / f'matte_{name}_cutout.png').convert('RGBA')
    if matte.size != (cell, cell):
        matte = matte.resize((cell, cell), Image.LANCZOS)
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
    'method': 'birefnet-matte + one shared scale + shared ground line + flat #808080 compose',
    'layout': layout,
    'panelBBoxes': panel_boxes,
}
Path(str(out) + '.reframe.json').write_text(json.dumps(receipt, indent=2) + '\n')
print('wrote', out, SHEET_SIZE, 'scale', round(scale, 4), 'receipt', raw_sha[:12])
