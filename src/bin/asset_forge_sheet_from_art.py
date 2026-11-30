#!/usr/bin/env python3
"""Turn a byte-exact ChatGPT 3-view render into a validator-safe 1536x512 sheet.
Only background/cropping/scale change; every subject pixel comes from the
original generated PNG. The original is never overwritten."""
import os, subprocess, sys
from pathlib import Path
from PIL import Image

src = Path(sys.argv[1]); out = Path(sys.argv[2]); work = Path(sys.argv[3])
work.mkdir(parents=True, exist_ok=True)
im = Image.open(src).convert('RGB')
w, h = im.size
assert w == h * 3, f"expected 3:1 sheet, got {w}x{h}"
cell = h
env = dict(os.environ)
env['LD_LIBRARY_PATH'] = '/home/cayleb/Work/scratch/trellis2-local/runtime:/opt/rocm/lib'
cli = '/home/cayleb/Work/scratch/trellis2-local/runtime/trellis-cli'
models = '/home/cayleb/Work/scratch/trellis2-local/models'
cells = []
for i, name in enumerate(('front', 'side', 'back')):
    panel = work / f'panel_{name}.png'
    im.crop((i * cell, 0, (i + 1) * cell, h)).save(panel)
    target = work / f'matte_{name}.glb'
    subprocess.run([cli, str(panel), str(target), '--models', models,
                    '--backend', 'ROCm', '--bg-only'], env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    matte = Image.open(work / f'matte_{name}_cutout.png').convert('RGBA')
    alpha = matte.getchannel('A')
    bbox = alpha.point(lambda p: 255 if p > 12 else 0).getbbox()
    if bbox is None:
        raise RuntimeError(f'no subject found in {name} panel')
    subject = matte.crop(bbox)
    max_side = int(512 * 0.62)
    subject.thumbnail((max_side, max_side), Image.LANCZOS)
    canvas = Image.new('RGB', (512, 512), (128, 128, 128))
    px = (512 - subject.width) // 2
    py = (512 - subject.height) // 2
    canvas.paste(subject, (px, py), subject)
    cells.append(canvas)
sheet = Image.new('RGB', (1536, 512), (128, 128, 128))
for i, c in enumerate(cells):
    sheet.paste(c, (i * 512, 0))
sheet.save(out, format='PNG')
print('wrote', out, sheet.size)
