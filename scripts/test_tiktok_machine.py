#!/usr/bin/env python3
"""Behavioral and safety tests for scripts/tiktok_machine.py and scripts/flow_omni_video.py.

Standalone:  python3 scripts/test_tiktok_machine.py
Pytest:      pytest -q scripts/test_tiktok_machine.py
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MACHINE_PATH = HERE / "tiktok_machine.py"
FLOW_PATH = HERE / "flow_omni_video.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None, f"missing {path}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_synth_clip(path: Path, *, duration: float = 2.0, color: str = "0x1a1f36", freq: int = 440) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=720x1280:r=30:d={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:sample_rate=48000:duration={duration}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_flow_omni_module_defaults_and_credit_parser() -> None:
    flow = _load(FLOW_PATH, "flow_omni_video")
    assert flow.DEFAULT_MODEL == "Omni 1.2 Flash"
    assert flow.MODEL_ALIASES["omni"] == "Omni 1.2 Flash"
    assert flow.parse_credit_cost("Generating will use 24 credits") == 24
    assert flow.parse_credit_cost("no notice") is None


def test_plan_generates_daily_batch_and_luau_codes() -> None:
    mod = _load(MACHINE_PATH, "tiktok_machine")
    with tempfile.TemporaryDirectory(prefix="tt-plan-") as td:
        root = Path(td)
        ref = root / "hero_ref.png"
        ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        out_dir = root / "batch"

        manifest = mod.create_daily_batch(
            game_name="Anime Card Legends",
            hero_name="Shadow Monarch",
            hero_ref=ref,
            out_dir=out_dir,
            count=5,
            code_prefix="SHADOW",
            expected_handle="@acl.roblox",
            reward_text="500 Coins + 1 Free Rare Summon",
            start_index=1,
        )

        assert manifest["game_name"] == "Anime Card Legends"
        assert manifest["expected_handle"] == "@acl.roblox"
        assert manifest["video_model"] == "Omni 1.2 Flash"
        assert manifest["image_engine"] == "chatgpt-imagegen"
        assert len(manifest["posts"]) == 5

        codes = [p["code"] for p in manifest["posts"]]
        assert len(set(codes)) == 5
        assert codes == ["SHADOW01", "SHADOW02", "SHADOW03", "SHADOW04", "SHADOW05"]

        for post in manifest["posts"]:
            assert len(post["beats"]) == 5
            assert [b["beat"] for b in post["beats"]] == [
                "hook",
                "weak_start",
                "conflict",
                "comeback",
                "payoff_cta",
            ]
            # Every clip must specify <= 3s cut pacing or multi-cut Omni guidance
            assert len(post["clips"]) in (3, 4)
            assert "Anime Card Legends" in post["caption"]
            assert post["code"] in post["caption"]
            assert post["code"] in post["pinned_comment"]
            assert "Anime Card Legends" in post["pinned_comment"]
            # ChatGPT prompts must be single-line (no blank-line breaks)
            for kf in post["keyframes"]:
                assert "\n" not in kf["prompt"]

        luau_path = out_dir / "attribution_codes.luau"
        assert luau_path.exists()
        luau_text = luau_path.read_text(encoding="utf-8")
        assert "SHADOW01" in luau_text
        assert "SHADOW05" in luau_text
        assert (out_dir / "batch.json").exists()


def test_credit_budget_enforced_fail_closed() -> None:
    mod = _load(MACHINE_PATH, "tiktok_machine")
    with tempfile.TemporaryDirectory(prefix="tt-budget-") as td:
        root = Path(td)
        ref = root / "hero_ref.png"
        ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        out_dir = root / "batch"
        mod.create_daily_batch(
            game_name="Anime Card Legends",
            hero_name="Shadow Monarch",
            hero_ref=ref,
            out_dir=out_dir,
            count=4,
            code_prefix="ACL",
            expected_handle="@acl.roblox",
        )
        # 4 posts x 3 clips x 24 credits = 288 credits > cap 100 -> must raise ValueError before launching anything
        try:
            mod.enforce_credit_budget(
                manifest_path=out_dir / "batch.json",
                max_credits=100,
                credits_per_clip=24,
            )
            raise AssertionError("expected ValueError when estimated credits exceed max_credits")
        except ValueError as exc:
            assert "exceeds" in str(exc).lower()


def test_account_handle_guard_fail_closed() -> None:
    mod = _load(MACHINE_PATH, "tiktok_machine")
    # Exact match (case-insensitive, with or without leading @) passes
    assert mod.verify_tiktok_handle("@ACL.Roblox", ["/@acl.roblox"]) == "@acl.roblox"
    # Mismatch (@apotheka.knight vs @acl.roblox) MUST raise RuntimeError
    try:
        mod.verify_tiktok_handle("@acl.roblox", ["/@apotheka.knight"])
        raise AssertionError("expected RuntimeError on wrong TikTok account")
    except RuntimeError as exc:
        assert "apotheka.knight" in str(exc)
        assert "acl.roblox" in str(exc)
    # Empty handle list MUST fail closed
    try:
        mod.verify_tiktok_handle("@acl.roblox", [])
        raise AssertionError("expected RuntimeError when no signed-in TikTok handle detected")
    except RuntimeError as exc:
        assert "signed-in" in str(exc).lower()


def test_assemble_post_produces_verified_vertical_mp4() -> None:
    mod = _load(MACHINE_PATH, "tiktok_machine")
    with tempfile.TemporaryDirectory(prefix="tt-asm-") as td:
        root = Path(td)
        c1 = root / "clip_1.mp4"
        c2 = root / "clip_2.mp4"
        c3 = root / "clip_3.mp4"
        _make_synth_clip(c1, duration=2.5, color="0x1d2b53", freq=330)
        _make_synth_clip(c2, duration=2.5, color="0x7e2553", freq=440)
        _make_synth_clip(c3, duration=2.5, color="0x008751", freq=550)

        out_mp4 = root / "out" / "post_01.mp4"
        receipt = mod.assemble_vertical_post(
            clip_paths=[c1, c2, c3],
            out_path=out_mp4,
            game_name="Anime Card Legends",
            code="SHADOW01",
            hook_text="I SPENT MY LAST COIN...",
            cta_subtitle="FREE RARE SUMMON",
            endcard_seconds=2.5,
        )

        assert receipt["ok"] is True
        assert out_mp4.exists()
        assert receipt["width"] == 1080
        assert receipt["height"] == 1920
        assert receipt["has_audio"] is True
        assert receipt["duration"] >= 9.0
        assert len(receipt["sha256"]) == 64


def test_cli_dry_run_plan_and_status() -> None:
    with tempfile.TemporaryDirectory(prefix="tt-cli-") as td:
        root = Path(td)
        ref = root / "hero.png"
        ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        out_dir = root / "daily"

        r_plan = subprocess.run(
            [
                sys.executable,
                str(MACHINE_PATH),
                "plan",
                "--game",
                "Anime Card Legends",
                "--hero",
                "Shadow Monarch",
                "--hero-ref",
                str(ref),
                "--out",
                str(out_dir),
                "--count",
                "4",
                "--code-prefix",
                "ACL",
                "--expected-handle",
                "@acl.roblox",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r_plan.returncode == 0, r_plan.stderr

        r_kf = subprocess.run(
            [sys.executable, str(MACHINE_PATH), "render-keyframes", "--batch", str(out_dir / "batch.json"), "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r_kf.returncode == 0, r_kf.stderr
        kf_data = json.loads(r_kf.stdout)
        assert kf_data["dry_run"] is True
        assert kf_data["planned_keyframes"] > 0

        r_clips = subprocess.run(
            [
                sys.executable,
                str(MACHINE_PATH),
                "render-clips",
                "--batch",
                str(out_dir / "batch.json"),
                "--max-credits",
                "300",
                "--dry-run",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r_clips.returncode == 0, r_clips.stderr
        clip_data = json.loads(r_clips.stdout)
        assert clip_data["dry_run"] is True
        assert clip_data["estimated_credits"] == 4 * 3 * 24

        r_status = subprocess.run(
            [sys.executable, str(MACHINE_PATH), "status", "--batch", str(out_dir / "batch.json"), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r_status.returncode == 0, r_status.stderr
        st = json.loads(r_status.stdout)
        assert st["total_posts"] == 4
        assert st["assembled_posts"] == 0
        assert st["uploaded_posts"] == 0


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
    print(f"test_tiktok_machine: {len(tests)} passed")