"""Tests for scripts/anim_filmstrip_check.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anim_filmstrip_check as afc


def _make_scene(path: Path, box_x: int, *, size: tuple[int, int] = (160, 120)) -> Path:
    w, h = size
    xs = np.linspace(20, 80, w, dtype=np.uint8)[None, :]
    ys = np.linspace(30, 100, h, dtype=np.uint8)[:, None]
    arr = np.empty((h, w, 3), dtype=np.uint8)
    arr[..., 0] = xs
    arr[..., 1] = ys
    arr[..., 2] = (xs + ys) // 2
    im = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(im)
    draw.rectangle((box_x, 30, box_x + 28, 86), fill=(245, 196, 64), outline=(12, 12, 18), width=2)
    im.save(path, format="PNG")
    return path


def test_moving_frames_pass_and_write_filmstrip_and_json(tmp_path: Path) -> None:
    f0 = _make_scene(tmp_path / "f0.png", 20)
    f1 = _make_scene(tmp_path / "f1.png", 44)
    f2 = _make_scene(tmp_path / "f2.png", 72)
    strip = tmp_path / "out" / "strip.png"
    rep = tmp_path / "out" / "report.json"

    rc = afc.main([
        "check",
        "--frames", str(f0), str(f1), str(f2),
        "--label", "HeroIdle",
        "--out", str(strip),
        "--json", str(rep),
    ])
    assert rc == 0
    assert strip.is_file()
    with Image.open(strip) as im:
        assert im.width > 300 and im.height > 80

    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["ok"] is True
    assert data["status"] == "PASS"
    assert data["frame_count"] == 3
    assert len(data["pairs"]) == 2
    assert data["max_motion_delta"] >= 0.35
    assert data["max_changed_pct"] > 0.0


def test_dir_and_glob_natural_order(tmp_path: Path, capsys) -> None:
    d = tmp_path / "frames"
    d.mkdir()
    _make_scene(d / "frame_1.png", 10)
    _make_scene(d / "frame_2.png", 35)
    _make_scene(d / "frame_10.png", 75)

    rc = afc.main(["check", "--dir", str(d), "--glob", "frame_*.png", "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    names = [Path(f["path"]).name for f in data["frames"]]
    assert names == ["frame_1.png", "frame_2.png", "frame_10.png"]


def test_static_animation_fails_non_zero(tmp_path: Path) -> None:
    f0 = _make_scene(tmp_path / "f0.png", 40)
    f1 = _make_scene(tmp_path / "f1.png", 40)
    rep = tmp_path / "static.json"

    rc = afc.main(["check", "--frames", str(f0), str(f1), "--json", str(rep)])
    assert rc == 1
    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["ok"] is False
    assert "STATIC_ANIMATION" in data["failure_codes"]


def test_roi_isolates_motion_check(tmp_path: Path) -> None:
    # Character box moves on the right (x=80..120), left region (x=0..40) is static
    f0 = _make_scene(tmp_path / "f0.png", 80)
    f1 = _make_scene(tmp_path / "f1.png", 105)

    rc_static_roi = afc.main(["check", "--frames", str(f0), str(f1), "--roi", "0,0,40,40"])
    assert rc_static_roi == 1

    rc_active_roi = afc.main(["check", "--frames", str(f0), str(f1), "--roi", "75,25,140,95"])
    assert rc_active_roi == 0


def test_blank_and_corrupt_frames_fail(tmp_path: Path) -> None:
    good = _make_scene(tmp_path / "good.png", 20)
    blank = tmp_path / "blank.png"
    Image.new("RGB", (160, 120), (18, 22, 30)).save(blank)

    rep_blank = tmp_path / "blank.json"
    assert afc.main(["check", "--frames", str(good), str(blank), "--json", str(rep_blank)]) == 1
    assert "BLANK_FRAME" in json.loads(rep_blank.read_text())["failure_codes"]

    fake = tmp_path / "fake.png"
    fake.write_bytes(b"not-a-real-png-header")
    rep_bad = tmp_path / "bad.json"
    assert afc.main(["check", "--frames", str(good), str(fake), "--json", str(rep_bad)]) == 1
    assert "BAD_FRAME" in json.loads(rep_bad.read_text())["failure_codes"]


def test_out_of_bounds_roi_fails_cleanly(tmp_path: Path) -> None:
    f0 = _make_scene(tmp_path / "f0.png", 10)
    f1 = _make_scene(tmp_path / "f1.png", 40)
    rep = tmp_path / "roi_bad.json"
    rc = afc.main(["check", "--frames", str(f0), str(f1), "--roi", "10,10,500,500", "--json", str(rep)])
    assert rc == 1
    assert "BAD_ROI" in json.loads(rep.read_text())["failure_codes"]
