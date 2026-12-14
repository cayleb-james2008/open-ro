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
