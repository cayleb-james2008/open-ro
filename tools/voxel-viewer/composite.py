#!/usr/bin/env python3
"""Composite sheets from voxel-viewer captures, mirroring voxel_forge.cmd_sheet.

  composite.py --renders DIR --views DIR --out DIR

Writes into --out (default = --renders):
  turntable_sheet.png  8 turntable frames side by side with index numbers
                       (same layout as the forge sheet command)
  compare_front.png    sheet front view beside the model front render
  compare_views.png    front+side+back pairs in one row (forge pair() layout:
                       reference scaled to 80% of render height on white,
                       labels 'sheet <view>' / 'model <view>')
"""
from __future__ import annotations
import argparse, math
from pathlib import Path

def pair(ref_path, render_path, label):
    # copied layout from voxel_forge.py cmd_sheet.pair (Pillow)
    from PIL import Image, ImageDraw
    ref = Image.open(ref_path).convert("RGBA")
    ref = ref.crop(ref.getbbox())
    mine = Image.open(render_path).convert("RGB")
    h = mine.height
    bg = Image.new("RGBA", ref.size, (255, 255, 255, 255))
    bg.alpha_composite(ref)
    ref = bg.convert("RGB").resize((max(1, round(ref.width * h * 0.8 / ref.height)), round(h * 0.8)), Image.LANCZOS)
    both = Image.new("RGB", (ref.width + mine.width + 20, h), (255, 255, 255))
    both.paste(ref, (10, (h - ref.height) // 2))
    both.paste(mine, (ref.width + 20, 0))
    dr = ImageDraw.Draw(both)
    dr.text((10, 4), f"sheet {label}", fill=(90, 90, 90))
    dr.text((ref.width + 26, 4), f"model {label}", fill=(90, 90, 90))
    return both

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--renders", required=True)
    ap.add_argument("--views", required=False, default=None, help="dir with front.png/side.png/back.png (the cut sheet views)")
    ap.add_argument("--out", required=False, default=None)
    a = ap.parse_args()
    from PIL import Image, ImageDraw
    d = Path(a.renders)
    out = Path(a.out or d)
    out.mkdir(parents=True, exist_ok=True)
    made = []
    # turntable sheet (forge: cols=min(n,8), white bg, index at +6,+4 grey)
    frames = sorted(d.glob("turntable_[0-9][0-9].png"))
    if frames:
        ims = [Image.open(f).convert("RGB") for f in frames]
        w, h = ims[0].size
        cols = min(len(ims), 8)
        rows = math.ceil(len(ims) / cols)
        sheet = Image.new("RGB", (w * cols, h * rows), (255, 255, 255))
        dr = ImageDraw.Draw(sheet)
        for i, im in enumerate(ims):
            sheet.paste(im, ((i % cols) * w, (i // cols) * h))
            dr.text(((i % cols) * w + 6, (i // cols) * h + 4), str(i), fill=(90, 90, 90))
        sheet.save(out / "turntable_sheet.png")
        made.append("turntable_sheet.png")
    # compare views (needs the cut views dir, like forge --front)
    views = Path(a.views) if a.views else None
    if views and (d / "front_ortho.png").exists() and (views / "front.png").exists():
        pairs = [pair(views / "front.png", d / "front_ortho.png", "front")]
        pairs[0].save(out / "compare_front.png")
        made.append("compare_front.png")
        for v in ("side", "back"):
            ref = views / f"{v}.png"
            if ref.exists() and (d / f"{v}_ortho.png").exists():
                pairs.append(pair(ref, d / f"{v}_ortho.png", v))
        if len(pairs) > 1:
            row = Image.new("RGB", (sum(p.width for p in pairs) + 10 * (len(pairs) - 1), pairs[0].height), (255, 255, 255))
            x = 0
            for p_ in pairs:
                row.paste(p_, (x, 0))
                x += p_.width + 10
            row.save(out / "compare_views.png")
            made.append("compare_views.png")
    print("composite:", ", ".join(made) if made else "(nothing)")

if __name__ == "__main__":
    main()