"""Tests for scripts/live_play_scout.py: display safety, account guard, escape reflex, ffmpeg cmd, moment slicing, dry-run."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import live_play_scout as lps  # noqa: E402


@pytest.mark.parametrize("bad", ["", "0", ":0", ":0.0", ":99", ":99.0"])
def test_assert_safe_display_rejects_desktop_and_studio(bad):
    with pytest.raises(RuntimeError):
        lps.assert_safe_display(bad)


def test_assert_safe_display_accepts_isolated():
    assert lps.assert_safe_display(":98") == ":98"
    assert lps.assert_safe_display(":1") == ":1"


def test_assert_no_personal_sober_refuses_when_running_without_isolation(tmp_path):
    def fake_pgrep(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, stdout="12345\n", stderr="")

    with pytest.raises(RuntimeError, match="Personal Sober process"):
        lps.assert_no_personal_sober(runner=fake_pgrep)

    # Passes when an isolated Flatpak data dir is supplied.
    lps.assert_no_personal_sober(isolated_data_dir=tmp_path, runner=fake_pgrep)


def test_sanitize_scout_reply_triggers_instant_escape_on_prize_or_guardian():
    reply = lps.sanitize_scout_reply(
        {
            "see": "Holding Rock Egg while giant duck wakes up",
            "currency": "$50",
            "upgrades": ["Basic Flame"],
            "unlocks": ["Rock Egg"],
            "moment_tag": "first_grab",
            "grabbed_prize": True,
            "guardian_alert": {
                "detected": True,
                "wake_delay_s": 0.7,
                "chase_speed_note": "slightly slower than starter sprint",
                "boot_threshold": "Speed x1 clears Zone 1",
            },
            "feel_note": "Must sprint immediately on pickup",
            "action": {"wait": 5.0},
        }
    )
    assert reply["grabbed_prize"] is True
    assert reply["moment_tag"] == "first_grab"
    assert reply["action"]["escape_base"] is True
    assert reply["action"]["sec"] == 3.0


def test_sanitize_scout_reply_clamps_hold_click_and_rejects_bad_tags():
    reply = lps.sanitize_scout_reply(
        {
            "moment_tag": "invalid_tag",
            "action": {"hold_click": [1.5, -0.2, 99]},
        }
    )
    assert reply["moment_tag"] == ""
    assert reply["action"] == {"hold_click": [1.0, 0.0, 6.0]}


def test_build_ffmpeg_command_uses_capped_and_pulse_when_present(tmp_path):
    cmd = lps.build_ffmpeg_command(tmp_path / "out.mp4", fps=15, audio_source="alsa_output.monitor", use_capped=True)
    if lps.CAPPED_BIN.is_file():
        assert cmd[0] == str(lps.CAPPED_BIN)
    assert "image2pipe" in cmd and "ppm" in cmd
    assert "alsa_output.monitor" in cmd
    assert str(tmp_path / "out.mp4") == cmd[-1]


def test_slice_moments_creates_bar_check_compatible_folders_and_sheets(tmp_path):
    video = tmp_path / "full_capture.mp4"
    video.write_bytes(b"fake-mp4")
    log = tmp_path / "session_log.jsonl"
    log.write_text(
        json.dumps({"turn": 1, "elapsed_s": 1.0, "moment_tag": "0s_spawn"})
        + "\n"
        + json.dumps({"turn": 2, "elapsed_s": 10.5, "moment_tag": "first_grab"})
        + "\n",
        encoding="utf-8",
    )

    def fake_ffmpeg(cmd, **kw):
        out = Path(cmd[-1])
        if out.name == "frame_%03d.png":
            for i in (1, 2, 3):
                Image.new("RGB", (160, 90), (20 * i, 60, 120)).save(out.parent / f"frame_{i:03d}.png")
        else:
            out.write_bytes(b"clip")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    manifest = lps.slice_moments(video, log, tmp_path / "moments", use_capped=False, runner=fake_ffmpeg)
    assert set(manifest) == {"0s_spawn", "first_grab"}
    assert manifest["0s_spawn"]["frame_count"] == 3
    assert Path(manifest["first_grab"]["sheet"]).is_file()
    assert json.loads((tmp_path / "moments" / "moments_manifest.json").read_text())["first_grab"]["start_s"] == 8.5


def test_cli_dry_run_end_to_end(tmp_path):
    out = tmp_path / "scout_out"
    rc = lps.main(["--place-id", "111605641107400", "--slug", "melt-steal-egg", "--out", str(out), "--dry-run"])
    assert rc == 0
    assert (out / "session_log.jsonl").is_file()
    assert (out / "breakdown.md").is_file()
    assert (out / "dry_run_plan.json").is_file()
    assert "Chase & Escape Telemetry" in (out / "breakdown.md").read_text()


def test_detect_twitch_chase_flags_youtube_beat_not_bug():
    entries = [
        {"turn": 1, "elapsed_s": 5.0, "grabbed_prize": True, "see": "Holding egg", "action": {"escape_base": True, "sec": 3.0}},
        {"turn": 2, "elapsed_s": 9.0, "grabbed_prize": False, "see": "Back at spawn pad Go to the egg", "unlocks": []},
        {"turn": 3, "elapsed_s": 14.0, "grabbed_prize": True, "see": "Holding egg #2", "action": {"escape_base": True, "sec": 3.0}},
        {"turn": 4, "elapsed_s": 18.0, "grabbed_prize": False, "see": "Respawned at home pad", "unlocks": []},
    ]
    res = lps.detect_twitch_chase(entries)
    assert res is not None
    assert res["classification"] == "twitch_chase_mechanic"
    assert res["needs_youtube_clip_ref"] is True
    assert res["youtube_clip_beat"] == "guardian_chase_escape"
    assert res["chase_reset_count"] == 2


def test_missing_coverage_empties_once_all_full_game_areas_seen():
    entries = [{"covered_areas": list(lps.COVERAGE_AREAS[:3])}, {"covered_areas": list(lps.COVERAGE_AREAS[3:])}]
    assert lps.missing_coverage(entries) == []


def test_merge_youtube_beat_writes_manifest_and_frames(tmp_path):
    clip = tmp_path / "yt_clip.mp4"
    clip.write_bytes(b"yt")

    def fake_ffmpeg(cmd, **kw):
        out = Path(cmd[-1])
        if out.name == "frame_%03d.png":
            for i in (1, 2):
                Image.new("RGB", (160, 90), (30 * i, 90, 150)).save(out.parent / f"frame_{i:03d}.png")
        else:
            out.write_bytes(b"beat-clip")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    res = lps.merge_youtube_beat(
        beat="guardian_chase_escape",
        moments_dir=tmp_path / "moments",
        clip_path=clip,
        start_s=12.0,
        dur_s=5.0,
        use_capped=False,
        runner=fake_ffmpeg,
    )
    assert res["source"] == "youtube_targeted_beat"
    assert res["frame_count"] == 2
    assert Path(res["sheet"]).is_file()
    assert json.loads((tmp_path / "moments" / "moments_manifest.json").read_text())["guardian_chase_escape"]["start_s"] == 12.0
