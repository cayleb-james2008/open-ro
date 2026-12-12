"""Pack/check proof for scripts/cutscene_sheet.py (lane H2).

Makes synthetic mp4s with ffmpeg (moving gradient frames, plus a
red/green/blue band clip for the centre-crop check), packs sheets with
the real tool, and asserts the sheet PNG, its JSON record and the
`check` verifier. A tampered sheet or JSON must fail the check.
"""
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cutscene_sheet as cs


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _encode(frames_dir: Path, video: Path, fps: int = 30) -> Path:
    r = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(fps),
         "-i", str(frames_dir / "frame%03d.png"), "-c:v", "libx264",
         "-pix_fmt", "yuv420p", "-crf", "10", str(video)],
        capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    assert video.is_file() and video.stat().st_size > 0
    return video


def _gradient_video(path: Path, count: int = 42, size=(320, 180)) -> Path:
    frames = path.parent / "grad_frames"
    frames.mkdir(parents=True, exist_ok=True)
    w, h = size
    xs = np.linspace(0, 255, w).astype(np.uint8)[None, :]
    ys = np.linspace(0, 255, h).astype(np.uint8)[:, None]
    for i in range(count):
        arr = np.empty((h, w, 3), dtype=np.uint8)
        arr[..., 0] = (xs.astype(int) + i * 6) % 256
        arr[..., 1] = (ys.astype(int) + i * 3) % 256
        arr[..., 2] = ((xs.astype(int) + ys.astype(int)) // 2 + i * 4) % 256
        Image.fromarray(arr, "RGB").save(frames / f"frame{i:03d}.png")
    return _encode(frames, path)


def _band_video(path: Path, count: int = 30, size=(320, 240)) -> Path:
    frames = path.parent / "band_frames"
    frames.mkdir(parents=True, exist_ok=True)
    w, h = size
    for i in range(count):
        arr = np.zeros((h, w, 3), dtype=np.uint8)
        arr[:, :, 1] = 255          # green centre
        arr[:30, :, :] = (255, 0, 0)
        arr[-30:, :, :] = (0, 0, 255)
        Image.fromarray(arr, "RGB").save(frames / f"frame{i:03d}.png")
    return _encode(frames, path)


def _centre_crop(image, frame_size, ratio=16 / 9):
    w, h = image.size
    if w / h > ratio:
        cw, ch = int(h * ratio), h
    else:
        cw, ch = w, int(w / ratio)
    c = image.convert("RGB").crop(((w - cw) // 2, (h - ch) // 2,
                                    (w - cw) // 2 + cw, (h - ch) // 2 + ch))
    return c.resize(frame_size, Image.LANCZOS) if c.size != frame_size else c


def _reference_endpoints(video: Path, frame_size, tmp: Path):
    out = tmp / "ref_frames"
    out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", str(video),
         "-fps_mode", "passthrough", str(out / "frame_%04d.png")],
        capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    frames = sorted(out.glob("frame_*.png"))
    assert frames
    with Image.open(frames[0]) as im:
        first = _centre_crop(im.copy(), tuple(frame_size))
    with Image.open(frames[-1]) as im:
        last = _centre_crop(im.copy(), tuple(frame_size))
    return first, last


def _mean_abs_diff(a, b) -> float:
    hist = ImageChops.difference(a.convert("RGB"), b.convert("RGB")).histogram()
    return sum(i % 256 * n for i, n in enumerate(hist)) / sum(hist)


def test_pack_then_check_passes_and_steps_down(tmp_path):
    video = _gradient_video(tmp_path / "clip.mp4")
    sheet = tmp_path / "sheet.png"
    rec = cs.pack(video, 1.4, sheet, fps=20, frame_width=512, max_sheet_side=1024)
    # 28 frames at 512x288 cannot fit 1024px/side, so it steps down to 256x144.
    assert rec["assetName"] == "sheet.png"
    assert rec["frameSize"] == [256, 144]
    assert rec["columns"] == 4 and rec["frameCount"] == 28
    assert rec["fps"] == 20 and rec["seconds"] == 1.4
    assert rec["sourceSha256"] == _sha(video)
    sheet_json = tmp_path / "sheet.json"
    assert json.loads(sheet_json.read_text()) == rec
    with Image.open(sheet) as im:
        assert im.size == (4 * 256, math.ceil(28 / 4) * 144)
        assert im.size[0] <= 1024 and im.size[1] <= 1024
        fw, fh = rec["frameSize"]
        first_cell = im.crop((0, 0, fw, fh)).copy()
        li = rec["frameCount"] - 1
        last_cell = im.crop(((li % 4) * fw, (li // 4) * fh,
                             (li % 4) * fw + fw, (li // 4) * fh + fh)).copy()
    first_ref, last_ref = _reference_endpoints(video, rec["frameSize"], tmp_path)
    assert _mean_abs_diff(first_cell, first_ref) < 5.0
    assert _mean_abs_diff(last_cell, last_ref) < 5.0
    assert cs.check(sheet) == []
    assert cs.main(["check", str(sheet)]) == 0


def test_centre_crop_drops_bands_without_stretch(tmp_path):
    video = _band_video(tmp_path / "bands.mp4")
    sheet = tmp_path / "bands.png"
    rec = cs.pack(video, 1.4, sheet, fps=20, frame_width=512, max_sheet_side=1024)
    fw, fh = rec["frameSize"]
    with Image.open(sheet) as im:
        cell = im.crop((0, 0, fw, fh)).convert("RGB")
    mean = np.asarray(cell, dtype=float).reshape(-1, 3).mean(axis=0)
    assert mean[1] > 200 and mean[0] < 60 and mean[2] < 60, mean


def test_target_aspect_is_honoured(tmp_path):
    video = _gradient_video(tmp_path / "clip.mp4")
    sheet = tmp_path / "sq.png"
    rec = cs.pack(video, 0.5, sheet, fps=10, frame_width=320,
                  max_sheet_side=1024, aspect="4:3")
    assert rec["frameSize"] == [320, 240]
    assert rec["frameCount"] == 5
    assert cs.check(sheet) == []


def test_impact_is_recorded_and_validated(tmp_path):
    video = _gradient_video(tmp_path / "clip.mp4")
    rec = cs.pack(video, 1.4, tmp_path / "s.png", fps=20, impact=0.62)
    assert rec["impact"] == 0.62
    with pytest.raises(cs.ToolError):
        cs.pack(video, 1.4, tmp_path / "bad.png", fps=20, impact=1.5)


def test_check_refuses_tampered_json_and_sheet(tmp_path):
    video = _gradient_video(tmp_path / "clip.mp4")
    sheet = tmp_path / "sheet.png"
    rec = cs.pack(video, 1.4, sheet, fps=20)
    sheet_json = tmp_path / "sheet.json"

    bad = json.loads(sheet_json.read_text())
    bad["columns"] = 2
    sheet_json.write_text(json.dumps(bad))
    probs = cs.check(sheet)
    assert any("columns" in p or "width" in p for p in probs), probs

    bad = json.loads(sheet_json.read_text())
    bad["columns"] = rec["columns"]
    bad["seconds"] = 2.0
    sheet_json.write_text(json.dumps(bad))
    probs = cs.check(sheet)
    assert any("5%" in p or "duration" in p for p in probs), probs

    cs.pack(video, 1.4, sheet, fps=20)
    with Image.open(sheet) as im:
        im.resize((im.width // 2, im.height)).save(sheet)
    probs = cs.check(sheet)
    assert probs
    assert cs.main(["check", str(sheet)]) == 1


def test_check_cli_missing_sheet_fails(tmp_path):
    assert cs.main(["check", str(tmp_path / "nope.png")]) == 1