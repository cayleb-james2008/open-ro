"""The reference-matched view gate must pass a screen against itself and fail a washed-out, empty one."""
import json
import random
import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("scipy")
from PIL import Image, ImageDraw  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bar_views  # noqa: E402

LIMITS = {"min_saturation": 0.5, "max_brightness": 0.8, "min_detail_ratio": 0.9}


def busy_world(path: Path) -> None:
    rng = random.Random(7)
    image = Image.new("RGB", (320, 180), (60, 160, 40))
    draw = ImageDraw.Draw(image)
    for x in range(0, 320, 10):
        for y in range(0, 180, 10):
            draw.rectangle([x, y, x + 8, y + 8], fill=(rng.randint(20, 110), rng.randint(90, 200), rng.randint(10, 60)))
    image.save(path)


def washed_out(path: Path) -> None:
    image = Image.new("RGB", (320, 180), (225, 232, 222))
    ImageDraw.Draw(image).rectangle([60, 60, 260, 120], fill=(232, 236, 228))
    image.save(path)


def manifest(tmp_path: Path, ours: str) -> Path:
    data = {"defaults": LIMITS, "views": [{"name": "hub", "ref": "ref.png", "ours": ours}]}
    path = tmp_path / "views.json"
    path.write_text(json.dumps(data))
    return path


def test_self_passes_and_washed_out_fails(tmp_path: Path) -> None:
    busy_world(tmp_path / "ref.png")
    washed_out(tmp_path / "flat.png")
    same = bar_views.run(manifest(tmp_path, "ref.png"), tmp_path, tmp_path / "a.jpg")
    flat = bar_views.run(manifest(tmp_path, "flat.png"), tmp_path, tmp_path / "b.jpg")
    assert same["passed"]
    assert not flat["passed"]
    reasons = " ".join(flat["views"][0]["failures"])
    assert "brightness" in reasons and "saturation" in reasons and "detail" in reasons
    assert (tmp_path / "b.jpg").is_file()


def test_missing_capture_fails(tmp_path: Path) -> None:
    busy_world(tmp_path / "ref.png")
    report = bar_views.run(manifest(tmp_path, "nothing.png"), tmp_path, tmp_path / "c.jpg")
    assert not report["passed"]
    assert report["views"][0]["failures"][0].startswith("missing capture")


def test_cli_exit_code(tmp_path: Path) -> None:
    busy_world(tmp_path / "ref.png")
    washed_out(tmp_path / "flat.png")
    argv = [str(manifest(tmp_path, "flat.png")), "--ours", str(tmp_path), "-o", str(tmp_path / "d.jpg")]
    assert bar_views.main(argv) == 1
