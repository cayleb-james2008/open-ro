"""Tests for scripts/test_suite_meta_audit.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_suite_meta_audit as tsma


def _populate_rich_game(root: Path) -> None:
    (root / "scripts").mkdir(parents=True)
    (root / "tools").mkdir(parents=True)
    (root / "game" / "src" / "Client").mkdir(parents=True)
    (root / "game" / "src" / "Server").mkdir(parents=True)
    (root / "game" / "tests").mkdir(parents=True)
    (root / "art" / "audio").mkdir(parents=True)
    (root / "art" / "store" / "ads").mkdir(parents=True)
    (root / "docs" / "launch").mkdir(parents=True)
    (root / "verify" / "strips").mkdir(parents=True)

    (root / "scripts" / "sim_economy.py").write_text("# economy sim\n", encoding="utf-8")
    (root / "scripts" / "check_names.py").write_text("# copy hygiene\n", encoding="utf-8")
    (root / "tools" / "stage_studio_assets.py").write_text("# staging\n", encoding="utf-8")
    (root / "tools" / "game_studio_capture.py").write_text(
        'STEPS = "stylua selene LAYOUT_AUDIT anim_filmstrip_check map_quality_audit gameplay_video capture_filmstrip"\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Server" / "WorldBuilder.luau").write_text(
        "local SnowCap = true\nlocal Weather = 'Snowfall'\n", encoding="utf-8"
    )
    (root / "game" / "src" / "Client" / "GameUI.luau").write_text(
        "local icon = 'icon_launch.png'\nlocal ClipsDescendants = false\nlocal lastIndexRenderSig = ''\n",
        encoding="utf-8",
    )
    spec_checks = "\n".join(f"assert(true, 'check {i}')" for i in range(12))
    (root / "game" / "tests" / "core.spec.luau").write_text(
        f"local mod = require('Shared')\nlocal covers = 'Weather SnowCap Motor6D VoxelCharAnimator Dice Multiplier SoundManager mute Volume'\n{spec_checks}\n",
        encoding="utf-8",
    )
    (root / "art" / "audio" / "bgm_house_jazz.ogg").write_bytes(b"OggS")
    (root / "art" / "audio" / "ui_click.ogg").write_bytes(b"OggS")
    for i in range(1, 7):
        (root / "art" / "store" / "ads" / f"ad0{i}_concept.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (root / "art" / "store" / "preview.mp4").write_bytes(b"mp4")
    (root / "docs" / "launch" / "discord-server-blueprint.json").write_text("{}", encoding="utf-8")
    (root / "docs" / "launch" / "STORE-COPY.md").write_text("# Store\n", encoding="utf-8")


def test_audit_high_scoring_repo_passes(tmp_path: Path, capsys) -> None:
    _populate_rich_game(tmp_path)
    rc = tsma.main(["audit", "--game-root", str(tmp_path), "--json"])
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert rep["score"] == 100
    assert rep["grade"] == "A"
    assert rep["missing_test_classes"] == []


def test_audit_bare_repo_fails_and_lists_missing_classes(tmp_path: Path, capsys) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "Main.luau").write_text("print('hi')\n", encoding="utf-8")
    rc = tsma.main(["audit", "--game-root", str(tmp_path), "--json"])
    assert rc == 1
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is False
    assert rep["score"] < 30
    assert "dynamic_weather_transform_tests" in rep["missing_test_classes"]
    assert "six_ad_graphics_2_2_2" in rep["missing_test_classes"]


def test_audit_flags_copyrighted_epidemic_audio(tmp_path: Path, capsys) -> None:
    _populate_rich_game(tmp_path)
    (tmp_path / "art" / "audio" / "ES_Cold_Whoosh_Epidemic_Sound.mp3").write_bytes(b"ID3")
    rc = tsma.main(["audit", "--game-root", str(tmp_path), "--json"])
    assert rc == 1
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is False
    assert any("copyrighted audio" in p for p in rep["problems"])


def test_scaffold_generates_luau_meta_spec(tmp_path: Path, capsys) -> None:
    (tmp_path / "game" / "src").mkdir(parents=True)
    out = tmp_path / "game" / "tests" / "meta_quality_gates.spec.luau"
    rc = tsma.main([
        "scaffold",
        "--game-root", str(tmp_path),
        "--game-slug", "seal-an-anime",
        "--out", str(out),
        "--json",
    ])
    assert rc == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["ok"] is True
    assert out.is_file()
    txt = out.read_text(encoding="utf-8")
    assert "weather_physical_map_transform" in txt
    assert "sound_mute_toggle_present" in txt
    assert "character_animation_rig_present" in txt
    assert "dice_cascade_math_valid" in txt
    assert "viewport_budget_or_destroy_guard" in txt


def test_comments_and_empty_files_earn_nothing(tmp_path: Path, capsys) -> None:
    for folder in ("tests", "scripts", "ads"):
        (tmp_path / folder).mkdir()
    (tmp_path / "tests" / "core.spec.luau").write_text(
        "-- require(x) Weather SnowCap Dice Motor6D SoundManager stylua\n--[[ assert(1) check(2) ]]\n" * 12)
    (tmp_path / "tests" / "empty.spec.luau").write_text("")
    (tmp_path / "scripts" / "sim_economy.py").write_text("")
    (tmp_path / "scripts" / "tool.py").write_text("x = 1  # LAYOUT_AUDIT capture_filmstrip gameplay_video\n")
    for i in range(1, 7):
        (tmp_path / "ads" / f"ad0{i}.png").write_bytes(b"")
    tsma.main(["audit", "--game-root", str(tmp_path), "--json"])
    rep = json.loads(capsys.readouterr().out)
    assert rep["score"] == 0, (rep["score"], [layer["passed_checks"] for layer in rep["layers"]])
