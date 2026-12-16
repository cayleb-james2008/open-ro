"""Tests for scripts/audio_suite_audit.py."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_suite_audit as asa

SR = 48000


def _make_ogg(path: Path, dur: float, target_lufs: float, peak_db: float = -2.0) -> None:
    """Synthesize a clean stereo tone OGG calibrated to target_lufs (or clipping if peak_db > 0)."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    sig = 0.5 * np.sin(2.0 * math.pi * 220.0 * t) + 0.25 * np.sin(2.0 * math.pi * 330.0 * t)
    st = np.column_stack([sig, sig])
    wav_path = path.with_suffix(".wav")
    wavfile.write(wav_path, SR, (np.clip(st, -1.0, 1.0) * 32767.0).astype(np.int16))
    if peak_db > -0.5:
        af = "volume=18dB"
    else:
        # Calibrate exact gain: this stereo 220Hz+330Hz tone measures -3.4 LUFS natively
        gain = target_lufs - (-3.4)
        af = f"volume={gain:.2f}dB,alimiter=limit={peak_db}dB"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(wav_path),
            "-af", af, "-ar", str(SR), "-ac", "2", "-c:a", "libvorbis", "-q:a", "5",
            str(path),
        ],
        check=True,
    )
    wav_path.unlink(missing_ok=True)


def test_classify_and_copyright_detection() -> None:
    assert asa.classify_audio("bgm_house_jazz.ogg") == "bgm"
    assert asa.classify_audio("weather_rain_loop.ogg") == "weather_loop"
    assert asa.classify_audio("weather_thunder.ogg") == "weather_sfx"
    assert asa.classify_audio("ui_click.ogg") == "sfx"

    assert asa.check_copyright_name("ES_Cold, Whoosh 01 - Epidemic Sound.mp3") is not None
    assert asa.check_copyright_name("ES_Sci Fi Games.ogg") is not None
    assert asa.check_copyright_name("AudioJungle_click.ogg") is not None
    assert asa.check_copyright_name("ui_click.ogg") is None
    assert asa.check_copyright_name("bgm_jazz_rap.ogg") is None


def test_audit_passes_for_normalized_suite_and_wired_sound_manager(tmp_path: Path, capsys) -> None:
    audio_dir = tmp_path / "art" / "audio"
    audio_dir.mkdir(parents=True)
    _make_ogg(audio_dir / "bgm_house_jazz.ogg", 16.0, -20.0, -2.5)
    _make_ogg(audio_dir / "weather_rain_loop.ogg", 7.0, -24.0, -4.0)
    _make_ogg(audio_dir / "weather_thunder.ogg", 1.2, -16.0, -2.5)
    _make_ogg(audio_dir / "ui_click.ogg", 0.14, -14.0, -2.5)
    _make_ogg(audio_dir / "dice_mult_1.ogg", 0.6, -14.0, -2.5)

    client_dir = tmp_path / "game" / "src" / "Client"
    client_dir.mkdir(parents=True)
    (client_dir / "SoundManager.luau").write_text(
        """
        local SoundManager = {}
        local muted = false
        local bgmVolume = 0.26
        local SOUNDS = {
            bgm = "rbxasset://test/audio/bgm_house_jazz.ogg",
            click = "rbxasset://test/audio/ui_click.ogg",
            rain = "rbxasset://test/audio/weather_rain_loop.ogg",
            thunder = "rbxasset://test/audio/weather_thunder.ogg",
            mult1 = "rbxasset://test/audio/dice_mult_1.ogg",
        }
        function SoundManager.setMuted(v) muted = v end
        function SoundManager.isMuted() return muted end
        return SoundManager
        """,
        encoding="utf-8",
    )

    rc = asa.main(["audit", "--game-root", str(tmp_path), "--json"])
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert rep["total_files"] == 5
    assert rep["passing_files"] == 5
    assert rep["copyright_violations"] == []
    assert rep["wiring"]["ok"] is True
    assert rep["wiring"]["has_mute"] is True


def test_audit_fails_on_epidemic_filename_clipping_and_missing_ref(tmp_path: Path, capsys) -> None:
    audio_dir = tmp_path / "art" / "audio"
    audio_dir.mkdir(parents=True)
    _make_ogg(audio_dir / "ES_Cold_Whoosh_Epidemic_Sound.ogg", 0.6, -14.0, -2.5)
    _make_ogg(audio_dir / "ui_click.ogg", 0.6, -5.0, +2.0)

    client_dir = tmp_path / "game" / "src" / "Client"
    client_dir.mkdir(parents=True)
    (client_dir / "SoundManager.luau").write_text(
        """
        local SoundManager = {}
        local SOUNDS = {
            missing = "rbxasset://test/audio/does_not_exist.ogg",
        }
        return SoundManager
        """,
        encoding="utf-8",
    )

    rc = asa.main(["audit", "--game-root", str(tmp_path), "--json"])
    assert rc == 1
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is False
    assert len(rep["copyright_violations"]) == 1
    assert any("missing audio files" in e for e in rep["errors"])
    assert any("mute" in e.lower() for e in rep["errors"])
    assert any("true peak" in e.lower() or "lufs" in e.lower() for e in rep["errors"])


def test_normalize_writes_corrected_copies_without_touching_sources(tmp_path: Path, monkeypatch) -> None:
    src = tmp_path / "src"
    src.mkdir()
    _make_ogg(src / "ui_click.ogg", 0.14, -30.0)
    _make_ogg(src / "hit.ogg", 0.8, -5.0, +2.0)
    _make_ogg(src / "bgm_loop.ogg", 16.0, -20.0, -2.5)
    t = np.arange(int(SR * 0.6)) / SR
    wavfile.write(src / "hot.wav", SR, (np.sin(2 * math.pi * 440 * t) * 32767).astype(np.int16))
    original = {p.name: p.read_bytes() for p in src.iterdir()}

    real_run, commands = subprocess.run, []

    def spy(cmd, *args, **kwargs):
        commands.append(cmd)
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(asa.subprocess, "run", spy)
    out = tmp_path / "out"
    rep = asa.normalize_suite(src, out)

    assert {p.name: p.read_bytes() for p in src.iterdir()} == original
    assert rep["ok"] is True, rep["errors"]
    assert (rep["before_passing"], rep["after_passing"], rep["total_files"]) == (1, 4, 4)
    assert (out / "bgm_loop.ogg").read_bytes() == original["bgm_loop.ogg"]
    for f in rep["files"]:
        lo, hi, max_peak = asa.CATEGORY_TARGETS[f["category"]][1:4]
        assert lo <= f["measured_lufs"] <= hi and f["true_peak_dbtp"] <= max_peak, f
        source = asa.probe_audio(src / f["file"])
        assert abs(f["duration_s"] - source["duration_s"]) <= 0.005
        assert (f["sample_rate"], f["channels"]) == (source["sample_rate"], source["channels"])
    # Offline: only local ffmpeg/ffprobe, no URLs.
    assert commands
    assert all(c[0] in ("ffmpeg", "ffprobe") and not any("://" in a for a in c) for c in commands)


def test_normalize_refuses_existing_or_overlapping_output(tmp_path: Path, capsys) -> None:
    game = tmp_path / "game"
    src = game / "assets" / "audio"
    src.mkdir(parents=True)
    _make_ogg(src / "ui_click.ogg", 0.6, -30.0)
    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "ui_click.ogg").write_bytes(b"keep me")

    for target in (existing, src, src / "fixed", game / "fixed", tmp_path):
        assert asa.main(["normalize", "--game-root", str(game), "--out-dir", str(target)]) == 1
    assert (existing / "ui_click.ogg").read_bytes() == b"keep me"
    assert sorted(p.name for p in existing.iterdir()) == ["ui_click.ogg"]
    assert not (src / "fixed").exists() and not (game / "fixed").exists()
    capsys.readouterr()


def test_normalize_leaves_clip_failing_rather_than_crushing_it(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    clip = np.zeros(SR, dtype=np.int16)
    clip[1000:1048] = 16000  # 1 ms tick in a second of silence: needs far more than 12 dB of limiting
    wavfile.write(src / "tick.wav", SR, clip)

    rep = asa.normalize_suite(src, tmp_path / "out")

    assert rep["ok"] is False and rep["after_passing"] == 0
    assert rep["changes"][0]["limiting_db"] <= asa.MAX_LIMITING_DB

def test_music_and_audio_director(tmp_path):
    assert asa.classify_audio("battle_music.wav") == "bgm"
    assert asa.classify_audio("menu_music.wav") == "bgm"
    (tmp_path / "AudioDirector.luau").write_text("if UiState.muted() then return end")
    assert asa.audit_sound_wiring(tmp_path, set())["ok"]


def test_only_level_problems_are_marked_loudness_only(tmp_path: Path) -> None:
    audio = tmp_path / "assets" / "audio"
    audio.mkdir(parents=True)
    _make_ogg(audio / "ui_click.ogg", 0.5, target_lufs=-30.0)
    quiet = asa.audit_audio_suite(audio, skip_wiring=True)
    assert not quiet["ok"] and quiet["loudness_only"], quiet["errors"]
    wired = asa.audit_audio_suite(audio, game_root=tmp_path)  # no SoundManager: a wiring problem
    assert not wired["ok"] and not wired["loudness_only"], wired["errors"]