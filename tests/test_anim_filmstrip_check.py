"""Tests for scripts/anim_filmstrip_check.py video-to-sheet pipeline."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import anim_filmstrip_check as afc  # noqa: E402


def _make_synthetic_mp4(out_mp4: Path, *, animated: bool = True, blank: bool = False) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "ffmpeg required for video-to-sheet tests"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if blank:
        vf = "color=c=0x181c24:s=320x180:d=1.2:r=24"
    elif animated:
        # testsrc2 has built-in scrolling pattern, counter, and oscillating color bars
        vf = "testsrc2=size=320x180:rate=24:duration=1.2"
    else:
        # Static non-blank pattern (same pixels across every frame)
        vf = "testsrc2=size=320x180:rate=24:duration=1.2,loop=loop=-1:size=1:start=0,trim=duration=1.2"
    res = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            vf,
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, f"ffmpeg synth failed: {res.stderr}"
    return out_mp4


def test_video_to_sheet_animated_mp4_passes_and_cleans_temp_dir(tmp_path: Path) -> None:
    vid = _make_synthetic_mp4(tmp_path / "run_cycle.mp4", animated=True)
    sheet = tmp_path / "out" / "run_sheet.png"
    rep = tmp_path / "out" / "run_report.json"

    rc = afc.main([
        "video-to-sheet",
        "--video", str(vid),
        "--out", str(sheet),
        "--frames", "6",
        "--label", "R15 Run Cycle",
        "--min-motion-delta", "0.35",
        "--json", str(rep),
    ])
    assert rc == 0
    assert sheet.is_file()
    assert not (tmp_path / "out" / ".tmp_run_sheet").exists()

    with Image.open(sheet) as im:
        assert im.width > 900 and im.height > 120

    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["ok"] is True
    assert data["status"] == "PASS"
    assert data["frame_count"] == 6
    assert len(data["pairs"]) == 5
    assert len(data["timestamps"]) == 6
    assert all(lbl.startswith("t=") and lbl.endswith("s") for lbl in data["frame_labels"])
    assert data["max_motion_delta"] >= 0.35
    assert data["max_changed_pct"] > 0.0


def test_video_to_sheet_static_mp4_fails_non_zero(tmp_path: Path) -> None:
    vid = _make_synthetic_mp4(tmp_path / "frozen.mp4", animated=False)
    sheet = tmp_path / "out" / "frozen_sheet.png"
    rep = tmp_path / "out" / "frozen_report.json"

    rc = afc.main([
        "video-to-sheet",
        "--video", str(vid),
        "--out", str(sheet),
        "--frames", "6",
        "--label", "Frozen Rig",
        "--min-motion-delta", "0.35",
        "--json", str(rep),
    ])
    assert rc == 1
    assert not (tmp_path / "out" / ".tmp_frozen_sheet").exists()
    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["ok"] is False
    assert "STATIC_ANIMATION" in data["failure_codes"]


def test_video_to_sheet_blank_and_corrupt_mp4_fail_cleanly(tmp_path: Path) -> None:
    blank_vid = _make_synthetic_mp4(tmp_path / "blank.mp4", blank=True)
    rep_blank = tmp_path / "blank.json"
    rc_blank = afc.main([
        "video-to-sheet",
        "--video", str(blank_vid),
        "--out", str(tmp_path / "blank_sheet.png"),
        "--frames", "4",
        "--json", str(rep_blank),
    ])
    assert rc_blank == 1
    assert "BLANK_FRAME" in json.loads(rep_blank.read_text(encoding="utf-8"))["failure_codes"]
    assert not (tmp_path / ".tmp_blank_sheet").exists()

    corrupt = tmp_path / "corrupt.mp4"
    corrupt.write_bytes(b"not-a-valid-mp4")
    rep_corrupt = tmp_path / "corrupt.json"
    rc_corrupt = afc.main([
        "video-to-sheet",
        "--video", str(corrupt),
        "--out", str(tmp_path / "corrupt_sheet.png"),
        "--json", str(rep_corrupt),
    ])
    assert rc_corrupt == 1
    assert "BAD_VIDEO" in json.loads(rep_corrupt.read_text(encoding="utf-8"))["failure_codes"]
