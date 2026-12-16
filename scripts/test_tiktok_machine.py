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
            f"testsrc2=s=720x1280:r=30:d={duration}",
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


def _make_synth_logo(path: Path) -> Path:
    from PIL import Image, ImageDraw

    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGBA", (320, 180), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([12, 12, 308, 168], radius=24, fill=(56, 189, 248, 255), outline=(255, 255, 255, 255), width=6)
    im.save(path)
    return path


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
        enemy_ref = root / "enemy_ref.png"
        enemy_ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        gp_clip = root / "gameplay.mp4"
        _make_synth_clip(gp_clip, duration=1.5, color="0x224488", freq=480)
        logo = _make_synth_logo(root / "game_logo.png")
        out_dir = root / "batch"

        manifest = mod.create_daily_batch(
            game_name="Anime Card Legends",
            hero_name="Shadow Monarch",
            hero_ref=ref,
            enemy_name="Ant King",
            enemy_ref=enemy_ref,
            raid_or_event="Jeju Ant Cave Raid",
            gameplay_clip=gp_clip,
            game_logo=logo,
            out_dir=out_dir,
            count=5,
            code_prefix="SHADOW",
            expected_handle="@acl.roblox",
            reward_text="500 Coins + 1 Free Rare Summon",
            start_index=1,
        )

        assert manifest["game_name"] == "Anime Card Legends"
        assert manifest["enemy_name"] == "Ant King"
        assert manifest["raid_or_event"] == "Jeju Ant Cave Raid"
        assert manifest["composition_engine"] == "openmotion"
        assert manifest["gameplay_clip"] == str(gp_clip)
        assert manifest["game_logo"] == str(logo)
        assert manifest["expected_handle"] == "@acl.roblox"
        assert manifest["video_model"] == "Omni 1.2 Flash"
        assert manifest["image_engine"] == "chatgpt-imagegen"
        assert len(manifest["posts"]) == 5

        codes = [p["code"] for p in manifest["posts"]]
        assert len(set(codes)) == 5
        assert codes == ["SHADOW01", "SHADOW02", "SHADOW03", "SHADOW04", "SHADOW05"]

        assert manifest["story_format"] == "in-this-town"
        for post in manifest["posts"]:
            beat_names = [b["beat"] for b in post["beats"]]
            assert "rule" in beat_names and "trouble" in beat_names and "idea" in beat_names and "twist_payoff" in beat_names
            assert "gameplay_cut" in beat_names and "logo_wrapup" in beat_names
            assert len(post["clips"]) == 6
            assert (out_dir / post["id"] / "narration_script.txt").is_file()
            brief_path = out_dir / post["openmotion_brief"]
            assert brief_path.is_file()
            brief_text = brief_path.read_text(encoding="utf-8")
            assert "REAL IN-GAME FOOTAGE" not in brief_text
            assert "REAL GAMEPLAY" not in brief_text
            brief = json.loads(brief_text)
            assert brief["schema"] == "openmotion_brief_v2"
            assert brief["composition_engine"] == "openmotion"
            assert brief["captions"]["border_box"] is False
            assert [s["kind"] for s in brief["scenes"][-2:]] == ["real_gameplay_cut", "centered_logo_wrapup"]
            assert "Anime Card Legends" in post["caption"]
            assert post["code"] in post["caption"]
            assert post["code"] in post["pinned_comment"]
            assert "Anime Card Legends" in post["pinned_comment"]
            assert "Ant King" in post["pinned_comment"]
            for kf in post["keyframes"]:
                assert "\n" not in kf["prompt"]
                assert "Ant King" in kf["prompt"]
                assert len(kf["refs"]) == 2
            assert "1x2x1 beveled rectangular block hands" in post["keyframes"][0]["prompt"]
            assert "SmoothPlastic" not in post["keyframes"][0]["prompt"]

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
        enemy_ref = root / "enemy_ref.png"
        enemy_ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        gp_clip = root / "gameplay.mp4"
        _make_synth_clip(gp_clip, duration=1.5)
        logo = _make_synth_logo(root / "logo.png")
        out_dir = root / "batch"
        mod.create_daily_batch(
            game_name="Anime Card Legends",
            hero_name="Shadow Monarch",
            hero_ref=ref,
            enemy_name="Ant King",
            enemy_ref=enemy_ref,
            raid_or_event="Jeju Ant Cave Raid",
            gameplay_clip=gp_clip,
            game_logo=logo,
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
        gp = root / "real_gameplay.mp4"
        logo = _make_synth_logo(root / "logo.png")
        _make_synth_clip(c1, duration=2.5, color="0x1d2b53", freq=330)
        _make_synth_clip(c2, duration=2.5, color="0x7e2553", freq=440)
        _make_synth_clip(c3, duration=2.5, color="0x008751", freq=550)
        _make_synth_clip(gp, duration=2.0, color="0xffa300", freq=660)

        out_mp4 = root / "out" / "post_01.mp4"
        receipt = mod.assemble_vertical_post(
            clip_paths=[c1, c2, c3],
            gameplay_clip=gp,
            game_logo=logo,
            out_path=out_mp4,
            game_name="Anime Card Legends",
            code="SHADOW01",
            hook_text="I SPENT MY LAST COIN...",
            cta_subtitle="FREE RARE SUMMON",
            gameplay_seconds=2.0,
            endcard_seconds=2.5,
        )

        assert receipt["ok"] is True
        assert out_mp4.exists()
        assert receipt["width"] == 1080
        assert receipt["height"] == 1920
        assert receipt["has_audio"] is True
        assert receipt["duration"] >= 11.5
        assert receipt["gameplay_clip"] == str(gp)
        assert receipt["game_logo"] == str(logo)
        assert receipt["composition_engine"] == "openmotion"
        assert len(receipt["sha256"]) == 64


def test_cli_dry_run_plan_and_status() -> None:
    with tempfile.TemporaryDirectory(prefix="tt-cli-") as td:
        root = Path(td)
        ref = root / "hero.png"
        ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        enemy_ref = root / "enemy.png"
        enemy_ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        gp = root / "gameplay.mp4"
        _make_synth_clip(gp, duration=1.5)
        logo = _make_synth_logo(root / "logo.png")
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
                "--enemy",
                "Ant King",
                "--enemy-ref",
                str(enemy_ref),
                "--raid-or-event",
                "Jeju Ant Cave Raid",
                "--gameplay-clip",
                str(gp),
                "--game-logo",
                str(logo),
                "--out",
                str(out_dir),
                "--count",
                "4",
                "--story-format",
                "sanji-30s",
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

        r_chk = subprocess.run(
            [sys.executable, str(MACHINE_PATH), "check-grounding", "--batch", str(out_dir / "batch.json")],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r_chk.returncode == 0, r_chk.stderr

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
        assert str(enemy_ref) in kf_data["items"][0]["cmd"]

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


def test_generic_slop_and_missing_enemy_ref_fail_closed() -> None:
    mod = _load(MACHINE_PATH, "tiktok_machine")
    with tempfile.TemporaryDirectory(prefix="tt-ground-") as td:
        root = Path(td)
        hero = root / "hero.png"
        hero.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        enemy = root / "enemy.png"
        enemy.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        gp = root / "gameplay.mp4"
        _make_synth_clip(gp, duration=1.5)
        logo = _make_synth_logo(root / "logo.png")
        # Generic enemy must fail
        try:
            mod.create_daily_batch(
                game_name="Anime Pixel X",
                hero_name="Shadow Monarch",
                hero_ref=hero,
                enemy_name="Generic Demon Boss",
                enemy_ref=enemy,
                raid_or_event="Jeju Ant Cave Raid",
                gameplay_clip=gp,
                game_logo=logo,
                out_dir=root / "b1",
            )
            raise AssertionError("expected ValueError for generic enemy")
        except ValueError as exc:
            assert "generic" in str(exc).lower()
        # Missing real gameplay clip or game logo must fail closed
        try:
            mod.create_daily_batch(
                game_name="Anime Pixel X",
                hero_name="Shadow Monarch",
                hero_ref=hero,
                enemy_name="Ant King",
                enemy_ref=enemy,
                raid_or_event="Jeju Ant Cave Raid",
                gameplay_clip=root / "missing.mp4",
                game_logo=logo,
                out_dir=root / "b_missing_gp",
            )
            raise AssertionError("expected FileNotFoundError for missing gameplay clip")
        except FileNotFoundError:
            pass
        # Tampered ungrounded batch.json or non-OpenMotion engine must block before Flow credits
        mod.create_daily_batch(
            game_name="Anime Pixel X",
            hero_name="Shadow Monarch",
            hero_ref=hero,
            enemy_name="Ant King",
            enemy_ref=enemy,
            raid_or_event="Jeju Ant Cave Raid",
            gameplay_clip=gp,
            game_logo=logo,
            out_dir=root / "b2",
            count=1,
        )
        bp = root / "b2/batch.json"
        data = json.loads(bp.read_text())
        data["composition_engine"] = "ffmpeg-raw"
        try:
            mod.validate_game_grounding(data)
            raise AssertionError("expected ValueError when composition_engine != openmotion")
        except ValueError as exc:
            assert "openmotion" in str(exc).lower()
        data["composition_engine"] = "openmotion"
        data["posts"][0]["keyframes"][0]["prompt"] = "giant rival shadows chasing hero"
        bp.write_text(json.dumps(data))
        try:
            mod.validate_game_grounding(data)
            raise AssertionError("expected ValueError for generic slop prompt")
        except ValueError as exc:
            assert "ant king" in str(exc).lower() or "generic" in str(exc).lower()


def test_stage1_previz_ass_captions_and_low_fps_gate() -> None:
    mod = _load(MACHINE_PATH, "tiktok_machine")
    with tempfile.TemporaryDirectory(prefix="tt-s1-") as td:
        root = Path(td)
        hero = root / "hero.png"
        hero.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        enemy = root / "enemy.png"
        enemy.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        gp_ok = root / "gp_30fps.mp4"
        _make_synth_clip(gp_ok, duration=2.0)
        logo = _make_synth_logo(root / "logo.png")
        out_dir = root / "batch"
        mod.create_daily_batch(
            game_name="Anime Pixel X",
            hero_name="Shadow Monarch",
            hero_ref=hero,
            enemy_name="Ant King",
            enemy_ref=enemy,
            raid_or_event="Jeju Ant Cave Raid",
            gameplay_clip=gp_ok,
            game_logo=logo,
            out_dir=out_dir,
            count=1,
            story_format="sanji-30s",
        )
        # Stage 1 default is town-story-engine. The engine is an external checkout, so a stand-in folder
        # takes its place: a dry run writes its plan there, and CI has no real one.
        fake_engine = root / "tse"
        (fake_engine / "bounce" / "clips").mkdir(parents=True)
        (fake_engine / "make_video.py").write_text("# mock\n")
        res_tse_dry = mod.render_previz(batch_path=out_dir / "batch.json", dry_run=True, engine_dir=fake_engine)
        assert res_tse_dry["previz_engine"] == "town-story-engine"
        plan_path = Path(res_tse_dry["posts"][0]["plan_json"])
        assert plan_path.is_file()
        plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
        assert plan_data["cast"] == {"hero": "red", "rival": "kai", "boss": "fogg"}
        assert plan_data["beats"][0]["do"][0]["do"] == "run"

        # Pillow fallback still testable explicitly when requested
        res_p = mod.render_previz(batch_path=out_dir / "batch.json", previz_engine="pillow-fallback")
        assert res_p["ok"] is True
        assert res_p["previz_engine"] == "pillow-fallback"
        ass_path = Path(res_p["posts"][0]["captions_ass"])
        assert ass_path.is_file()
        ass_txt = ass_path.read_text(encoding="utf-8")
        assert "Fredoka" in ass_txt and "BorderStyle" in ass_txt
        assert "REAL IN-GAME FOOTAGE" not in ass_txt

        # Verify town-story-engine subprocess orchestration writes story_video + captions_burned=True

        def fake_tse_runner(cmd, **kw):
            if "check" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout="0 problem(s)\n", stderr="")
            if "preview" in cmd or "final" in cmd:
                slug = cmd[-1]
                out_vid = fake_engine / "bounce" / "clips" / slug / "out.mp4"
                _make_synth_clip(out_vid, duration=2.0)
                return subprocess.CompletedProcess(cmd, 0, stdout="done", stderr="")
            if "ffmpeg" in cmd[0] or (len(cmd) > 1 and "ffmpeg" in cmd[1]):
                dest = Path(cmd[-1])
                if dest.suffix == ".mp4":
                    _make_synth_clip(dest, duration=1.0)
                else:
                    dest.write_bytes(b"\x89PNG\r\n\x1a\nfake")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        res_tse = mod.render_previz(
            batch_path=out_dir / "batch.json",
            previz_engine="town-story-engine",
            engine_dir=fake_engine,
            engine_python=Path(sys.executable),
            runner=fake_tse_runner,
        )
        assert res_tse["posts"][0]["captions_burned"] is True
        assert Path(res_tse["posts"][0]["story_video"]).is_file()

        # Stage 2 dry-run sees Stage-1 previz and routes through video-ref enhancement
        rc_res = mod.render_clips(
            batch_path=out_dir / "batch.json",
            max_credits=300,
            project_url=None,
            cdp_url="http://127.0.0.1:9222",
            dry_run=True,
        )
        assert rc_res["items"][0]["stage2_mode"] == "video-ref"

        # 3-FPS duplicated clip inside 30fps container MUST fail both check-grounding and assemble
        gp_bad = root / "stutter_3fps.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi",
                "-i", "testsrc2=s=320x180:r=3:d=4",
                "-vf", "fps=30", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(gp_bad),
            ],
            check=True, capture_output=True,
        )
        try:
            mod.verify_gameplay_unique_fps(gp_bad, min_unique_fps=18.0)
            raise AssertionError("expected ValueError on 3-FPS clip")
        except ValueError as exc:
            assert "unique fps" in str(exc).lower()
        try:
            mod.assemble_vertical_post(
                clip_paths=[Path(res_p["posts"][0]["previz_clips"][0])],
                gameplay_clip=gp_bad,
                game_logo=logo,
                out_path=root / "bad.mp4",
                game_name="Anime Pixel X",
                code="APX01",
                hook_text="HOOK",
            )
            raise AssertionError("expected ValueError in assemble on 3-FPS gameplay clip")
        except ValueError as exc:
            assert "unique fps" in str(exc).lower()


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
    print(f"test_tiktok_machine: {len(tests)} passed")