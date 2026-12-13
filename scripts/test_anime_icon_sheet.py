"""Tests for scripts/anime_icon_sheet.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anime_icon_sheet as ais


def _make_3x3_sheet(path: Path, bg: tuple[int, int, int]) -> Path:
    cell_sz = 180
    sheet = Image.new("RGB", (cell_sz * 3, cell_sz * 3), bg)
    draw = ImageDraw.Draw(sheet)
    palettes = [
        (235, 72, 72),
        (72, 188, 245),
        (248, 204, 62),
        (110, 224, 128),
        (188, 108, 248),
        (255, 138, 64),
        (240, 96, 178),
        (72, 224, 206),
        (236, 242, 252),
    ]
    for idx, accent in enumerate(palettes):
        r, c = divmod(idx, 3)
        ox, oy = c * cell_sz, r * cell_sz
        # Outer colored shape with bright highlights AND interior dark comic outlines!
        draw.ellipse((ox + 28, oy + 28, ox + 152, oy + 152), fill=accent, outline=(24, 24, 30), width=4)
        draw.ellipse((ox + 52, oy + 52, ox + 110, oy + 100), fill=(255, 250, 230))
        # Dark comic outline inside the icon that MUST be preserved by corner-seeded flood-fill
        draw.rectangle((ox + 68, oy + 76, ox + 114, oy + 122), fill=(255, 220, 120), outline=(0, 0, 0), width=5)
        draw.line((ox + 48, oy + 92, ox + 132, oy + 92), fill=(4, 4, 6), width=4)
    sheet.save(path, format="PNG")
    return path


def test_slice_black_bg_preserves_interior_dark_outlines_and_passes_check(tmp_path: Path) -> None:
    sheet = _make_3x3_sheet(tmp_path / "sheet_black.png", (0, 0, 0))
    out_dir = tmp_path / "icons_black"
    names = "sword,shield,potion,gem,scroll,coin,crown,orb,key"

    rc = ais.main([
        "slice",
        "--sheet", str(sheet),
        "--names", names,
        "--out-dir", str(out_dir),
        "--size", "256",
        "--grid", "3x3",
        "--prefix", "icon_",
    ])
    assert rc == 0
    assert (out_dir / "_preview.png").is_file()
    assert (out_dir / "_manifest.json").is_file()

    manifest = json.loads((out_dir / "_manifest.json").read_text(encoding="utf-8"))
    assert manifest["ok"] is True
    assert manifest["icon_count"] == 9

    sword = out_dir / "icon_sword.png"
    assert sword.is_file()
    with Image.open(sword) as im:
        assert im.mode == "RGBA"
        assert im.size == (256, 256)
        arr = np.asarray(im)
        # Corners are transparent
        assert arr[0, 0, 3] == 0 and arr[255, 255, 3] == 0
        # Center interior dark comic outline pixels are preserved opaque!
        center = arr[96:160, 96:160]
        dark_opaque = (center[:, :, 0] < 20) & (center[:, :, 1] < 20) & (center[:, :, 2] < 20) & (center[:, :, 3] > 200)
        assert dark_opaque.any(), "interior dark comic outline was erased"

    assert ais.main(["check", "--dir", str(out_dir), "--json"]) == 0


def test_slice_uniform_chroma_bg_works(tmp_path: Path) -> None:
    sheet = _make_3x3_sheet(tmp_path / "sheet_chroma.png", (20, 220, 40))
    out_dir = tmp_path / "icons_chroma"
    names = "a,b,c,d,e,f,g,h,i"
    rc = ais.main(["slice", "--sheet", str(sheet), "--names", names, "--out-dir", str(out_dir)])
    assert rc == 0
    assert ais.main(["check", "--dir", str(out_dir)]) == 0


def test_check_rejects_bad_icons(tmp_path: Path) -> None:
    d_rgb = tmp_path / "bad_rgb"
    d_rgb.mkdir()
    Image.new("RGB", (256, 256), (120, 40, 200)).save(d_rgb / "icon_flat.png")
    assert ais.main(["check", "--dir", str(d_rgb)]) == 1

    d_clip = tmp_path / "bad_clip"
    d_clip.mkdir()
    im = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    # Fill entire canvas including border -> fails transparency & border clip
    draw.rectangle((0, 0, 255, 255), fill=(255, 100, 50, 255))
    draw.ellipse((60, 60, 190, 190), fill=(40, 200, 255, 255))
    im.save(d_clip / "icon_clipped.png")
    assert ais.main(["check", "--dir", str(d_clip)]) == 1

    d_flat = tmp_path / "bad_flat_fg"
    d_flat.mkdir()
    im2 = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ImageDraw.Draw(im2).rectangle((40, 40, 216, 216), fill=(120, 120, 120, 255))
    im2.save(d_flat / "icon_monotone.png")
    assert ais.main(["check", "--dir", str(d_flat)]) == 1
