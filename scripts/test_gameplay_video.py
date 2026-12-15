#!/usr/bin/env python3
"""Behavioral tests for scripts/gameplay_video.py (fake ffmpeg/ffprobe).

Standalone (no pytest needed):  python3 scripts/test_gameplay_video.py
Under pytest:                   pytest scripts/test_gameplay_video.py
Covers the subprocess timeouts: a hung ffmpeg/ffprobe must fail fast with a
timeout message instead of hanging the calling agent forever.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import stat
import tempfile
import time
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "gameplay_video.py"

_spec = importlib.util.spec_from_file_location("gameplay_video", MODULE_PATH)
gv = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(gv)


def _make_exe(directory: Path, name: str, body: str) -> Path:
    exe = directory / name
    exe.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return exe


def _with_fake_tools(fake: dict[str, str], fn) -> None:
    with tempfile.TemporaryDirectory(prefix="gv-test-") as td:
        bindir = Path(td)
        for name, body in fake.items():
            _make_exe(bindir, name, body)
        env = dict(os.environ)
        env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
        with mock.patch.dict(os.environ, env, clear=True):
            fn(Path(td))


def _expect_timeout(fn, label: str, bound: float = 15.0) -> None:
    started = time.monotonic()
    try:
        fn()
    except SystemExit as exc:
        elapsed = time.monotonic() - started
        assert "timed out" in str(exc), f"{label}: expected timeout message, got: {exc}"
        assert elapsed < bound, f"{label}: took {elapsed:.1f}s, bound is {bound}s"
        return
    raise AssertionError(f"{label}: expected SystemExit timeout, call returned normally")


def test_cut_timeout() -> None:
    def run(work: Path) -> None:
        with mock.patch.object(gv, "CUT_TIMEOUT_SECS", 1):
            args = argparse.Namespace(input="in.mp4", segments="0-5", crf=20,
                                      out=str(work / "out.mp4"), dry_run=False)
            _expect_timeout(lambda: gv.cmd_cut(args), "cut")

    _with_fake_tools({"ffmpeg": "sleep 30"}, run)


def test_record_timeout() -> None:
    def run(work: Path) -> None:
        with mock.patch.object(gv, "RECORD_GRACE_SECS", 0):
            args = argparse.Namespace(out=str(work / "out.mp4"), fps=30, width=1920,
                                      height=1080, display=":99", seconds=1.0,
                                      crf=20, dry_run=False)
            _expect_timeout(lambda: gv.cmd_record(args), "record")

    _with_fake_tools({"ffmpeg": "sleep 30"}, run)


def test_probe_timeout() -> None:
    def run(work: Path) -> None:
        target = work / "clip.mp4"
        target.write_bytes(b"fake")
        with mock.patch.object(gv, "PROBE_TIMEOUT_SECS", 1):
            _expect_timeout(lambda: gv.probe(target), "probe")

    _with_fake_tools({"ffprobe": "sleep 30"}, run)


def test_check_passes_with_valid_probe() -> None:
    payload = {
        "format": {"name": "mov,mp4,m4a,3gp,3g2,mj2", "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
                   "size": "1000000", "duration": "30.0"},
        "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920,
                     "height": 1080, "avg_frame_rate": "30/1"}],
    }
    body = "cat <<'EOF'\n" + json.dumps(payload) + "\nEOF"
    ff_body = 'echo "frame=  900 fps=0.0 q=-0.0 Lsize=N/A time=00:00:30.00" >&2'

    def run(work: Path) -> None:
        target = work / "clip.mp4"
        target.write_bytes(b"fake")
        args = argparse.Namespace(input=str(target), min_unique_fps=18.0)
        assert gv.cmd_check(args) == 0

    _with_fake_tools({"ffprobe": body, "ffmpeg": ff_body}, run)


def test_check_rejects_low_unique_fps_padded_clip() -> None:
    """A 3-FPS recording padded into a 30fps container MUST fail cmd_check."""
    import subprocess

    with tempfile.TemporaryDirectory(prefix="gv-lowfps-") as td:
        clip = Path(td) / "stutter_30fps_container.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "testsrc2=s=320x180:r=3:d=7",
                "-vf", "fps=30", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip),
            ],
            check=True, capture_output=True,
        )
        args = argparse.Namespace(input=str(clip), min_unique_fps=18.0)
        assert gv.cmd_check(args) == 1


def test_segments_parser_rejects_bad_input() -> None:
    for raw in ("5-5", "abc", "1-2,9-4", ""):
        try:
            gv._parse_segments(raw)
        except SystemExit:
            continue
        raise AssertionError(f"_parse_segments({raw!r}) should have raised SystemExit")
    assert gv._parse_segments("0-5, 10-20") == [(0.0, 5.0), (10.0, 20.0)]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for test in tests:
        test()
        print(f"ok   {test.__name__}")
    print(f"\nall {len(tests)} gameplay-video tests passed")
