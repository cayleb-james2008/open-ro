#!/usr/bin/env python3
"""Behavioral tests for scripts/verify_captures.py.

Standalone (no pytest needed):  python3 scripts/test_verify_captures.py
Under pytest:                   pytest scripts/test_verify_captures.py
Covers the failure modes a Studio capture really has: a renamed non-PNG,
a truncated file, a blank frame, a placeholder size and the wrong viewport.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "verify_captures.py"

_spec = importlib.util.spec_from_file_location("verify_captures", MODULE_PATH)
vc = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(vc)

from PIL import Image  # noqa: E402  (the pixel checks need it too)

DESKTOP = vc.VIEWPORTS["desktop"]
MOBILE = vc.VIEWPORTS["mobile"]


def _gradient(path: Path, size: tuple[int, int]) -> Path:
    im = Image.new("RGB", size)
    px = im.load()
    w, h = size
    for y in range(h):
        for x in range(w):
            px[x, y] = (x * 255 // max(1, w - 1), y * 255 // max(1, h - 1), (x + y) % 256)
    im.save(path)
    return path


def _blank(path: Path, size: tuple[int, int]) -> Path:
    Image.new("RGB", size, (0, 0, 0)).save(path)
    return path


def _one_px(path: Path) -> Path:
    Image.new("RGB", (1, 1), (0, 255, 0)).save(path)
    return path


def test_real_desktop_capture_passes() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        shot = _gradient(Path(td) / "desktop.png", (1920, 1080))
        result = vc.check_capture(shot, DESKTOP)
        assert result["ok"], result["problems"]
        assert result["meta"]["width"] == 1920 and result["meta"]["height"] == 1080


def test_mobile_viewports_pass() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        for size in MOBILE:
            shot = _gradient(Path(td) / f"mobile-{size[0]}x{size[1]}.png", size)
            result = vc.check_capture(shot, MOBILE)
            assert result["ok"], (size, result["problems"])


def test_wrong_viewport_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        shot = _gradient(Path(td) / "desktop.png", (1920, 1080))
        result = vc.check_capture(shot, MOBILE)
        assert not result["ok"]
        assert any("viewport" in p for p in result["problems"]), result["problems"]


def test_blank_frame_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        shot = _blank(Path(td) / "blank.png", (1920, 1080))
        result = vc.check_capture(shot, DESKTOP)
        assert not result["ok"]
        assert any("blank" in p or "flat" in p for p in result["problems"]), result["problems"]


def test_one_pixel_placeholder_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        shot = _one_px(Path(td) / "dot.png")
        result = vc.check_capture(shot, DESKTOP)
        assert not result["ok"]
        assert any("viewport" in p for p in result["problems"]), result["problems"]


def test_renamed_non_png_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        fake = Path(td) / "shot.png"
        fake.write_bytes(b"\xff\xd8\xff\xe0 not a png")
        result = vc.check_capture(fake, DESKTOP)
        assert not result["ok"]
        assert any("signature" in p for p in result["problems"]), result["problems"]


def test_truncated_png_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        shot = _gradient(Path(td) / "full.png", (1920, 1080))
        data = shot.read_bytes()
        cut = Path(td) / "cut.png"
        cut.write_bytes(data[: len(data) // 2])
        result = vc.check_capture(cut, None)
        assert not result["ok"], result["problems"]
        assert any("truncated" in p or "IEND" in p or "CRC" in p for p in result["problems"]), result["problems"]


def test_corrupt_chunk_fails() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        shot = _gradient(Path(td) / "full.png", (64, 64))
        data = bytearray(shot.read_bytes())
        data[-20] ^= 0xFF  # flip a byte inside the last IDAT payload
        bad = Path(td) / "bad.png"
        bad.write_bytes(bytes(data))
        result = vc.check_capture(bad, None)
        assert not result["ok"], result["problems"]
        assert any("CRC" in p for p in result["problems"]), result["problems"]


def test_missing_file_fails() -> None:
    result = vc.check_capture(Path("/nonexistent/shot.png"), DESKTOP)
    assert not result["ok"]
    assert any("does not exist" in p for p in result["problems"])


def test_the_viewport_must_be_named() -> None:
    with tempfile.TemporaryDirectory(prefix="vc-test-") as td:
        tiny = _gradient(Path(td) / "tiny.png", (64, 64))
        script = str(Path(__file__).with_name("verify_captures.py"))
        done = subprocess.run([sys.executable, script, "check", str(tiny)], capture_output=True, text=True)
        assert done.returncode != 0 and "--viewport" in done.stderr, done.stdout + done.stderr


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
        print(f"ok   {test.__name__}")
    print(f"\nall {len(tests)} capture-verification tests passed")
