"""Tests for scripts/character_verify_sheet.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import character_verify_sheet as cvs


def _draw_slot(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, *, populated: bool) -> None:
    # Draw thick rounded corner border/stroke that should be skipped by inner 70% core sampling
    draw.rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=14, fill=(24, 28, 38), outline=(245, 200, 64), width=5)
    if populated:
        cx, cy = x + w // 2, y + h // 2
        draw.ellipse((cx - 22, cy - 28, cx + 22, cy + 16), fill=(255, 204, 170), outline=(10, 12, 18), width=2)
        draw.rectangle((cx - 18, cy + 10, cx + 18, cy + 40), fill=(64, 148, 255), outline=(10, 12, 18), width=2)
        draw.polygon([(cx - 24, cy - 22), (cx, cy - 40), (cx + 24, cy - 22)], fill=(210, 62, 74))


def test_check_viewports_grid_passes_and_catches_empty_slots(tmp_path: Path, capsys) -> None:
    img_path = tmp_path / "index.png"
    im = Image.new("RGB", (600, 420), (14, 16, 22))
    draw = ImageDraw.Draw(im)

    # 3x2 grid: x0=30, y0=30, w=150, h=160, gap_x=20, gap_y=20
    # Leave slot 1 and slot 4 empty (only outer rounded stroke, solid interior!)
    for idx in range(6):
        r, c = divmod(idx, 3)
        x = 30 + c * (150 + 20)
        y = 30 + r * (160 + 20)
        _draw_slot(draw, x, y, 150, 160, populated=(idx not in (1, 4)))
    im.save(img_path, format="PNG")

    rc = cvs.main([
        "check-viewports",
        "--image", str(img_path),
        "--grid", "3,2,30,30,150,160,20,20",
        "--min-stddev", "6.0",
        "--json",
    ])
    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    # Inner 70% core skips outer stroke so empty slots 1 and 4 are reliably caught
    assert out["failed_slots"] == [1, 4]


def test_check_viewports_all_populated_passes_with_rois_json(tmp_path: Path) -> None:
    img_path = tmp_path / "drawer.png"
    im = Image.new("RGB", (400, 220), (14, 16, 22))
    draw = ImageDraw.Draw(im)
    rois = [
        {"name": "Gojo", "x": 20, "y": 20, "w": 160, "h": 170},
        {"name": "Nami", "x": 210, "y": 20, "w": 160, "h": 170},
    ]
    for r in rois:
        _draw_slot(draw, r["x"], r["y"], r["w"], r["h"], populated=True)
    im.save(img_path, format="PNG")

    rois_json = tmp_path / "rois.json"
    rois_json.write_text(json.dumps({"rois": rois}), encoding="utf-8")
    out_dbg = tmp_path / "debug.png"
    rep_json = tmp_path / "vp_report.json"

    rc = cvs.main([
        "check-viewports",
        "--image", str(img_path),
        "--rois-json", str(rois_json),
        "--out", str(out_dbg),
        "--json", str(rep_json),
    ])
    assert rc == 0
    assert out_dbg.is_file()
    data = json.loads(rep_json.read_text())
    assert data["ok"] is True
    assert data["failed_slots"] == []


def test_compare_dirs_and_pairs_json(tmp_path: Path) -> None:
    refs = tmp_path / "refs"
    renders = tmp_path / "renders"
    refs.mkdir()
    renders.mkdir()

    for name, color in (("Gojo", (90, 170, 255)), ("Sukuna", (235, 72, 92))):
        r_im = Image.new("RGB", (180, 220), color)
        ImageDraw.Draw(r_im).ellipse((40, 40, 140, 180), fill=(255, 240, 220))
        r_im.save(refs / f"{name}.png")

        g_im = Image.new("RGB", (200, 200), (20, 24, 34))
        ImageDraw.Draw(g_im).rectangle((50, 30, 150, 170), fill=color)
        g_im.save(renders / f"{name}_render.png")

    sheet_dirs = tmp_path / "compare_dirs.png"
    rc1 = cvs.main([
        "compare",
        "--refs-dir", str(refs),
        "--renders-dir", str(renders),
        "--out", str(sheet_dirs),
    ])
    assert rc1 == 0
    assert sheet_dirs.is_file()

    pairs_json = tmp_path / "pairs.json"
    pairs_json.write_text(
        json.dumps([
            {"name": "Gojo", "ref": str(refs / "Gojo.png"), "render": str(renders / "Gojo_render.png")},
            {"name": "MissingChar", "ref": str(refs / "Sukuna.png"), "render": str(renders / "DoesNotExist.png")},
        ]),
        encoding="utf-8",
    )
    sheet_bad = tmp_path / "compare_bad.png"
    rc2 = cvs.main(["compare", "--pairs-json", str(pairs_json), "--out", str(sheet_bad)])
    assert rc2 == 1
    assert sheet_bad.is_file()
