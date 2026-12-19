"""Unit and integration tests for scripts/video_ad_studio.py (Workflow 48)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "video_ad_studio.py"
sys.path.insert(0, str(ROOT / "scripts"))

import video_ad_studio as vas


def _make_synthetic_clip(path: Path, seconds: float = 2.0, width: int = 320, height: int = 180, fps: int = 10) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate={fps}:duration={seconds}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path),
        ],
        check=True,
        timeout=30,
    )


def test_default_config_and_validation(tmp_path: Path) -> None:
    cfg_path = tmp_path / "ads.json"
    rc = vas.main(["init-config", "--game", "anime-blade", "--title", "Anime Blade", "--update-tag", "Winter Update", "--out", str(cfg_path)])
    assert rc == 0
    cfg = vas.load_ads_config(cfg_path)
    assert cfg["game"] == "anime-blade"
    assert cfg["title"] == "Anime Blade"
    assert vas.validate_ads_config(cfg, check_files=False) == []
    # Check files fails closed when referenced captures/audio do not exist yet
    problems = vas.validate_ads_config(cfg, check_files=True)
    assert problems

    # Banned moderation terms fail closed
    bad_cfg = tmp_path / "bad_ads.json"
    bad = dict(cfg)
    bad["title"] = "Kill Bosses Simulator"
    bad_cfg.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="moderation-banned"):
        vas.load_ads_config(bad_cfg)


def test_ranking_order_must_count_down(tmp_path: Path) -> None:
    cfg = vas.build_default_config("demo-game", "Demo Game")
    cfg["_base_dir"] = str(tmp_path)
    cfg["ranking"]["order"] = [1, 2, 3, 4]
    probs = vas.validate_ads_config(cfg, check_files=False)
    assert any("count down" in p for p in probs)


def test_anchors_and_plan_operations(tmp_path: Path) -> None:
    job = tmp_path / "capture" / "job1"
    (job / "rec").mkdir(parents=True)
    (job / "rec" / "luck.log").write_text("Stream start: 1000.50\n", encoding="utf-8")
    (job / "events_luck.txt").write_text("1002.00 press_open\n1006.25 snipe_shot {\"faces\":6}\n", encoding="utf-8")
    anc = vas.anchors(job, "luck", "events_luck.txt")
    assert anc["press_open"] == pytest.approx(1.5)
    assert anc["snipe_shot"] == pytest.approx(5.75)

    plan = vas.Plan()
    plan.add("a", job / "rec" / "luck.mp4", 0.0, 1.2)
    plan.add("b", job / "rec" / "luck.mp4", 1.2, plan.until(2.5))
    assert plan.total == pytest.approx(2.5)
    beats_path = tmp_path / "beats.json"
    rows = plan.dump(beats_path)
    assert len(rows) == 2
    assert rows[1]["at"] == pytest.approx(1.2)


def test_compositor_and_audio_synthesis(tmp_path: Path) -> None:
    fnt = vas.load_font(None, 36)
    ov = vas.centered_overlay([("HELLO", (255, 255, 255)), (" WORLD", (255, 169, 69))], fnt, 540, 1000, 0.0, 1.0, pop=0.2)
    canvas = np.zeros((vas.H, vas.W, 3), dtype=np.uint8)
    vas.paste_overlay(canvas, ov, 0.1)
    assert canvas.max() > 0

    band = np.full((200, 300, 3), 180, dtype=np.uint8)
    bg = vas.band_background(band)
    assert bg.shape == (vas.H, vas.W, 3)

    aff = vas.affine_frame(np.full((120, 120, 3), 100, dtype=np.uint8), 1.1, 0.5, 0.5, dx=2.0, dy=-2.0)
    assert aff.shape == (120, 120, 3)

    voice_wav = tmp_path / "voice.wav"
    t = np.arange(int(vas.SR * 1.0), dtype=np.float32) / vas.SR
    tone = np.sin(2.0 * np.pi * 220.0 * t).astype(np.float32) * 0.3
    vas.write_wav_pcm16(voice_wav, np.stack([tone, tone], axis=1))
    loaded = vas.load_wav_stereo(voice_wav)
    assert loaded.shape[1] == 2

    mixed_story = tmp_path / "story_mix.wav"
    vas.story_mix(voice_wav, vas.town_bed(1.2), [(0.2, "whoosh"), (0.5, "door")], 1.0, mixed_story)
    assert mixed_story.is_file() and mixed_story.stat().st_size > 1000

    mixed_bed = tmp_path / "bed_mix.wav"
    vas.bed_mix(vas.phonk_bed(1.2, drop=0.3, calm=(0.6, 0.9)), [(0.1, "shot"), (0.4, "boom", 0.8)], 1.0, mixed_bed)
    assert mixed_bed.is_file() and mixed_bed.stat().st_size > 1000


def test_end_to_end_story_luck_ranking_and_silent_preview(tmp_path: Path) -> None:
    # Build minimal synthetic recordings + logs + voice tracks for a brand-new game (not SFP)
    job = tmp_path / "capture" / "run1"
    rec = job / "rec"
    rec.mkdir(parents=True)
    for clip_name in ("story_a", "luck", "chase_home", "rip", "village"):
        _make_synthetic_clip(rec / f"{clip_name}.mp4", seconds=2.0, width=320, height=180, fps=10)
        (rec / f"{clip_name}.log").write_text("start: 100.000\n", encoding="utf-8")

    (job / "events_story_a.txt").write_text("100.100 cue open_hook\n100.500 cue shadow\n", encoding="utf-8")
    (job / "framecheck_story_a.json").write_text(json.dumps({"code": "story_framecheck_v1", "findings": [], "ticks": 16, "shots": 2}), encoding="utf-8")
    (job / "events_luck.txt").write_text("100.050 press_open\n100.400 snipe_shot\n", encoding="utf-8")
    (job / "events_chase.txt").write_text("100.200 reveal\n", encoding="utf-8")
    (job / "events_village.txt").write_text("100.500 v_open\n100.600 v_scope\n100.700 snipe_gift\n", encoding="utf-8")

    audio_dir = tmp_path / "build" / "audio"
    story_dir = tmp_path / "build" / "story"
    audio_dir.mkdir(parents=True)
    story_dir.mkdir(parents=True)

    t = np.arange(int(vas.SR * 1.6), dtype=np.float32) / vas.SR
    wav = np.stack([np.sin(2 * np.pi * 240 * t) * 0.25] * 2, axis=1).astype(np.float32)
    vas.write_wav_pcm16(audio_dir / "story_a.wav", wav)
    vas.write_wav_pcm16(audio_dir / "ranking.wav", wav)

    (story_dir / "story_a.json").write_text(json.dumps({
        "shots": [
            {"cue": "open_hook", "at": 0.0, "dur": 0.4},
            {"cue": "shadow", "at": 0.4, "dur": 0.4},
        ],
        "sfx": [["open_hook", 0.0, "whoosh"], ["shadow", 0.1, "boom"]],
        "red": ["danger"],
        "yellow": ["now"],
        "total": 0.8,
    }), encoding="utf-8")
    (audio_dir / "story_a.words.json").write_text(json.dumps([
        {"word": "Watch", "start": 0.0, "end": 0.2},
        {"word": "danger", "start": 0.2, "end": 0.4},
        {"word": "now", "start": 0.4, "end": 0.7},
    ]), encoding="utf-8")

    (audio_dir / "ranking.lines.json").write_text(json.dumps([
        {"text": "Four", "start": 0.0, "end": 0.2},
        {"text": "Three", "start": 0.2, "end": 0.4},
        {"text": "Two", "start": 0.4, "end": 0.6},
        {"text": "One", "start": 0.6, "end": 0.8},
    ]), encoding="utf-8")
    (audio_dir / "ranking.words.json").write_text(json.dumps([
        {"word": "Four", "start": 0.0, "end": 0.2},
        {"word": "One", "start": 0.6, "end": 0.8},
    ]), encoding="utf-8")

    cfg = {
        "schema": 1,
        "game": "pixel-duel",
        "title": "Pixel Duel",
        "update_tag": "Season 2",
        "jobs": {
            "story": "capture/run1",
            "luck": "capture/run1",
            "chase": "capture/run1",
            "village": "capture/run1",
        },
        "stories": [
            {
                "id": "story_a",
                "story_json": "build/story/story_a.json",
                "words_json": "build/audio/story_a.words.json",
                "voice_wav": "build/audio/story_a.wav",
                "out": "out/story_a_9x16.mp4",
                "crop": [0, 0, 320, 180],
                "dim_cues": ["shadow"],
            }
        ],
        "luck": {
            "out": "out/luck_9x16.mp4",
            "preview_out": "out/preview_16x9.mp4",
            "beats_out": "build/beats_luck.json",
            "preview_beats_out": "build/beats_preview.json",
            "reveal_time": 9.0,
            "clips": {
                "luck": {"rec": "luck", "events": "events_luck.txt"},
                "chase": {"rec": "chase_home", "events": "events_chase.txt"},
                "rip": {"rec": "rip", "events": "events_chase.txt"},
                "village": {"rec": "village", "events": "events_village.txt"},
            },
            "cuts": [
                {"name": "toss", "clip": "luck", "t0": 0.0, "dur": 0.3, "punch": 0.05},
                {"name": "fire", "clip": "luck", "t0": 0.3, "dur": 0.3, "shake": 8.0},
                {"name": "end", "clip": "rip", "t0": 0.0, "dur": 0.4},
            ],
            "preview_cuts": [
                {"name": "p1", "clip": "village", "t0": 0.0, "dur": 0.4},
                {"name": "p2", "clip": "luck", "t0": 0.1, "dur": 0.4},
            ],
        },
        "ranking": {
            "out": "out/ranking_9x16.mp4",
            "beats_out": "build/beats_rank.json",
            "words_json": "build/audio/ranking.words.json",
            "lines_json": "build/audio/ranking.lines.json",
            "voice_wav": "build/audio/ranking.wav",
            "header_lines": [[["RANKING", [238, 22, 22]], [" PIXEL", [255, 255, 255]]], [["DUEL", [0, 245, 160]], [" MOMENTS", [255, 255, 255]]]],
            "labels": {
                "1": {"text": "Top Drop", "color": [255, 226, 0]},
                "2": {"text": "Lucky Roll", "color": [0, 213, 255]},
                "3": {"text": "Boss Clear", "color": [255, 128, 0]},
                "4": {"text": "First Win", "color": [255, 255, 255]},
            },
            "order": [4, 3, 2, 1],
            "cuts": [
                {"name": "m4", "clip": "village", "t0": 0.0, "dur": 0.25},
                {"name": "m3", "clip": "luck", "t0": 0.0, "dur": 0.25},
                {"name": "m2", "clip": "chase", "t0": 0.0, "dur": 0.25},
                {"name": "m1", "clip": "rip", "t0": 0.0, "dur": 0.25},
            ],
        },
    }
    cfg_path = tmp_path / "ads.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    res = subprocess.run(
        [sys.executable, str(SCRIPT), "render", "--config", str(cfg_path), "--fps", "10", "--json"],
        capture_output=True, text=True, timeout=60,
    )
    assert res.returncode == 0, res.stderr + "\n" + res.stdout
    payload = json.loads(res.stdout)
    assert payload["ok"] is True
    assert payload["game"] == "pixel-duel"

    story_out = tmp_path / "out/story_a_9x16.mp4"
    luck_out = tmp_path / "out/luck_9x16.mp4"
    rank_out = tmp_path / "out/ranking_9x16.mp4"
    wide_out = tmp_path / "out/preview_16x9.mp4"
    for p in (story_out, luck_out, rank_out, wide_out):
        assert p.is_file() and p.stat().st_size > 0, p

    # Verify 16:9 silent preview has 0 audio streams and 1920x1080
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(wide_out)],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    assert not any(s.get("codec_type") == "audio" for s in streams)
    v = next(s for s in streams if s.get("codec_type") == "video")
    assert (v["width"], v["height"]) == (1920, 1080)

    qc_res = subprocess.run(
        [sys.executable, str(SCRIPT), "qc", str(story_out), str(wide_out), "--json"],
        capture_output=True, text=True, check=True, timeout=30,
    )
    qc_data = json.loads(qc_res.stdout)
    assert qc_data["videos"][0]["width"] == 1080 and qc_data["videos"][0]["height"] == 1920
    assert qc_data["videos"][1]["lufs"] is None


def test_story_defaults_to_studio_r6_and_blocks_blender_cube_rigs(tmp_path: Path) -> None:
    cfg = vas.build_default_config("demo-cards", "Demo Cards")
    cfg["_base_dir"] = str(tmp_path)
    st = cfg["stories"][0]
    assert st["stage_engine"] == "roblox-studio-r6"
    assert st["textured_decals"] is True
    assert vas.validate_ads_config(cfg, check_files=False) == []

    for banned in ("blender", "blender-cube", "primitive_cube_rig", "cube-rig"):
        bad = json.loads(json.dumps(cfg))
        bad["stories"][0]["stage_engine"] = banned
        probs = vas.validate_ads_config(bad, check_files=False)
        assert any("banned crude Blender" in p for p in probs), (banned, probs)

    no_decals = json.loads(json.dumps(cfg))
    no_decals["stories"][0]["textured_decals"] = False
    probs = vas.validate_ads_config(no_decals, check_files=False)
    assert any("textured_decals" in p for p in probs)


def test_phonk_glide_and_hide_end_title() -> None:
    glide = vas._synth_sub808("Bb1", 0.3, glide_from="G1", drive=5.0)
    assert len(glide) > 1000 and float(np.max(np.abs(glide))) > 0.1
    bed = vas.phonk_bed(2.4, bpm=103.0, drop=0.0)
    assert bed.ndim == 2 and bed.shape[1] == 2 and float(np.sqrt(np.mean(bed ** 2))) > 0.05

    overlays = vas.build_story_overlays(
        [{"word": "Hi", "start": 0.0, "end": 0.3}],
        {"total": 1.0},
        title="Demo Game",
        update_tag="CODE: X",
        update_emoji="",
        fonts_cfg={},
        hide_end_title=True,
    )
    assert len(overlays) == 1  # No plain-text end title added when OpenMotion logo outro handles endcard


def test_story_per_shot_captions_and_framecheck_gate(tmp_path: Path) -> None:
    words = [{"word": "Hi", "start": 0.0, "end": 0.4}, {"word": "there", "start": 0.4, "end": 0.8}]
    story = {
        "total": 0.8,
        "shots": [
            {"cue": "a", "at": 0.0, "dur": 0.4, "caption": {"y": 300, "size": 84}},
            {"cue": "b", "at": 0.4, "dur": 0.4, "caption": {"y": 1722, "size": 102}},
        ],
    }
    overlays = vas.build_story_overlays(words, story, title="Demo", update_tag="", update_emoji="", fonts_cfg={}, hide_end_title=True)
    assert len(overlays) == 2
    assert overlays[0].y < overlays[1].y  # cue 1 caption at the top, cue 2 at the bottom
    assert overlays[0].img.height < overlays[1].img.height  # 84px vs 102px caption sizes

    story_cfg = {"id": "story_a"}
    cfg = {"_base_dir": str(tmp_path)}
    job = tmp_path / "job"
    job.mkdir()
    with pytest.raises(ValueError, match="missing in-Studio frame check"):
        vas.check_story_framecheck(cfg, story_cfg, job)
    fc = job / "framecheck_story_a.json"
    fc.write_text(json.dumps({"findings": ["t=0.25 a [overlap] actor x card"], "ticks": 4}), encoding="utf-8")
    with pytest.raises(ValueError, match="in-Studio frame check failed"):
        vas.check_story_framecheck(cfg, story_cfg, job)
    fc.write_text(json.dumps({"findings": [], "ticks": 0}), encoding="utf-8")
    with pytest.raises(ValueError, match="audited 0 ticks"):
        vas.check_story_framecheck(cfg, story_cfg, job)
    fc.write_text(json.dumps({"findings": [], "ticks": 4, "shots": 2}), encoding="utf-8")
    assert vas.check_story_framecheck(cfg, story_cfg, job)["ticks"] == 4


def test_write_contact_sheets_every_quarter_second(tmp_path: Path) -> None:
    clip = tmp_path / "clip.mp4"
    _make_synthetic_clip(clip, seconds=2.0, width=180, height=320, fps=10)
    man = vas.write_contact_sheets(clip, tmp_path / "sheets", width=90)
    assert man["step"] == 0.25
    assert (tmp_path / "sheets" / "manifest.json").is_file()
    assert len(man["sheets"]) == 1  # 8 frames fit one 6x4 sheet
    assert man["sheets"][0]["frames"] == 8
    assert Path(man["sheets"][0]["sheet"]).is_file()
