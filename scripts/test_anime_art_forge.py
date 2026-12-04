#!/usr/bin/env python3
"""Resolver + CLI contract tests for scripts/anime_art_forge.py.

Standalone (no pytest needed):  python3 scripts/test_anime_art_forge.py
Under pytest:                   pytest scripts/test_anime_art_forge.py
The Rust gate tests/v149_anime_2d_craft.rs shells out to this file, so the
contract is also covered by cargo test.
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "anime_art_forge.py"
SKILL_PATH = HERE.parent / "skills" / "openro-quality" / "anime-art-forge" / "SKILL.md"

_spec = importlib.util.spec_from_file_location("anime_art_forge", MODULE_PATH)
forge = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(forge)

KINDS = [
    "card",
    "store-poster",
    "card-border",
    "icon-sheet",
    "chained-12f-cinematic",
    "chained-12f-stand",
]
DOCUMENTED_FLAGS = [
    "--kind",
    "--ref-image",
    "--camera-angle",
    "--subject",
    "--out",
    "--dry-run",
    "--json",
]


def _scratch_root() -> Path:
    """Mirror openro_rs::config::scratch_root(): work dirs never land in /tmp."""
    tmpdir = os.environ.get("TMPDIR", "")
    if tmpdir and tmpdir != "/tmp":
        return Path(tmpdir) / "openro"
    xdg = os.environ.get("XDG_CACHE_HOME", "")
    if xdg:
        return Path(xdg) / "openro" / "scratch"
    home = os.environ.get("HOME", "")
    if home:
        return Path(home) / ".cache" / "openro" / "scratch"
    return Path("/var/tmp/oc-scratch/openro")


def _make_exe(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def test_env_var_wins(tmp_path: Path) -> None:
    env_exe = _make_exe(tmp_path / "env" / "chatgpt-imagegen")
    path_dir = tmp_path / "bin"
    _make_exe(path_dir / "chatgpt-imagegen")
    home = tmp_path / "home"
    _make_exe(home / forge.IMAGEGEN_HOME_REL)

    resolved = forge.resolve_imagegen_executable(
        env={forge.IMAGEGEN_ENV_VAR: str(env_exe), "PATH": str(path_dir)}, home=home
    )
    assert resolved == str(env_exe), resolved


def test_path_wins_over_home_fallback(tmp_path: Path) -> None:
    path_dir = tmp_path / "bin"
    path_exe = _make_exe(path_dir / "chatgpt-imagegen")
    home = tmp_path / "home"
    _make_exe(home / forge.IMAGEGEN_HOME_REL)

    resolved = forge.resolve_imagegen_executable(env={"PATH": str(path_dir)}, home=home)
    assert resolved == str(path_exe), resolved


def test_home_fallback_install_is_used(tmp_path: Path) -> None:
    home = tmp_path / "home"
    fallback = _make_exe(home / forge.IMAGEGEN_HOME_REL)

    resolved = forge.resolve_imagegen_executable(env={"PATH": ""}, home=home)
    assert resolved == str(fallback), resolved


def test_fail_closed_when_nothing_resolves(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    try:
        forge.resolve_imagegen_executable(env={"PATH": ""}, home=home)
    except FileNotFoundError as err:
        msg = str(err)
        assert forge.IMAGEGEN_ENV_VAR in msg, msg
        assert str(home / forge.IMAGEGEN_HOME_REL) in msg, msg
    else:
        raise AssertionError("resolver must fail closed when no executable exists")


def test_bogus_env_var_fails_closed_instead_of_falling_through(tmp_path: Path) -> None:
    path_dir = tmp_path / "bin"
    _make_exe(path_dir / "chatgpt-imagegen")
    try:
        forge.resolve_imagegen_executable(
            env={forge.IMAGEGEN_ENV_VAR: str(tmp_path / "missing"), "PATH": str(path_dir)},
            home=tmp_path / "home",
        )
    except FileNotFoundError as err:
        assert forge.IMAGEGEN_ENV_VAR in str(err), str(err)
    else:
        raise AssertionError("a bogus CHATGPT_IMAGEGEN must fail closed, never fall through")


def test_command_uses_resolved_executable_and_never_keeps_tab(tmp_path: Path) -> None:
    env_exe = _make_exe(tmp_path / "env" / "chatgpt-imagegen")
    with mock.patch.dict(
        os.environ, {forge.IMAGEGEN_ENV_VAR: str(env_exe), "PATH": ""}, clear=False
    ):
        cmd = forge.build_imagegen_cmd(
            "copy the exact brushwork from ref 1",
            ["refs/card_ref.jpg"],
            str(tmp_path / "out.png"),
            character_art=True,
        )
    assert cmd[0] == str(env_exe), cmd
    assert "--ref-image" in cmd and "refs/card_ref.jpg" in cmd, cmd
    assert "--character-art" in cmd, cmd
    assert "--keep-tab" not in cmd, cmd


def test_cli_fails_closed_end_to_end(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            sys.executable,
            str(MODULE_PATH),
            "--kind",
            "card",
            "--ref-image",
            "refs/card_ref.jpg",
            "--camera-angle",
            "low three-quarter portrait",
            "--subject",
            "katana duel on a shrine rooftop",
            "--out",
            str(tmp_path / "out.png"),
            "--dry-run",
            "--json",
        ],
        capture_output=True,
        text=True,
        env={"PATH": "", "HOME": str(home)},
    )
    assert proc.returncode != 0, proc.stdout
    payload = json.loads(proc.stderr)
    assert payload["ok"] is False, payload
    assert forge.IMAGEGEN_ENV_VAR in payload["error"], payload


def test_skill_doc_flags_still_match_the_cli(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(MODULE_PATH), "--help"], capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    help_text = proc.stdout
    skill = SKILL_PATH.read_text(encoding="utf-8")
    for flag in DOCUMENTED_FLAGS:
        assert flag in help_text, f"{flag} missing from CLI --help"
        assert flag in skill, f"{flag} missing from SKILL.md"
    for kind in KINDS:
        assert kind in help_text, f"{kind} missing from CLI --help"
        assert kind in skill, f"{kind} missing from SKILL.md"


def test_third_party_ip_names_and_aliases_fail_closed(tmp_path: Path) -> None:
    for subject in [
        "Sukuna slash on a rooftop",
        "a Goku cameo",
        "Six Eyes Sorcerer card",
        "Jujutsu Kaisen poster",
        "Roronoa Zoro duel",
        "Shadow Monarch portrait",
    ]:
        try:
            forge.validate_inputs(
                "card", subject, ["refs/original_ref.jpg"], True, "low three-quarter"
            )
        except ValueError as err:
            assert "Third-party IP" in str(err), str(err)
        else:
            raise AssertionError(f"third-party IP subject must fail closed: {subject}")


def test_generic_fantasy_names_are_allowed(tmp_path: Path) -> None:
    for subject in [
        "Astral Blade Empress",
        "Storm Herald",
        "Velvet Bell Warden",
        "Cinder Sail Navigator",
    ]:
        forge.validate_inputs(
            "card", subject, ["refs/original_ref.jpg"], True, "low three-quarter"
        )


def test_prompts_demand_original_no_resemblance_and_neutral_camera(tmp_path: Path) -> None:
    for kind in KINDS:
        prompt = forge.build_prompt(kind, "Astral Blade Empress", "top-down", sheet_idx=2)
        low = prompt.lower()
        assert "100% original character design" in low, kind
        assert "zero resemblance to any third-party franchise" in low, kind
        assert "zero text" in low, kind
        if kind in ("card", "store-poster", "chained-12f-cinematic", "chained-12f-stand"):
            assert "camera" in low, kind
        forge.validate_generated_prompt(kind, prompt)
        assert forge.find_third_party_ip(prompt) == []


def test_camera_angle_must_be_explicit_and_honored(tmp_path: Path) -> None:
    try:
        forge.validate_inputs(
            "card", "Original hero", ["refs/original_ref.jpg"], True, forge.DEFAULT_CAMERA_ANGLE
        )
    except ValueError as err:
        assert "Camera-angle diversity" in str(err), str(err)
    else:
        raise AssertionError("default camera angle must be rejected for card kinds")
    top = forge.build_prompt("card", "Original hero", "top-down diorama")
    side = forge.build_prompt("card", "Original hero", "side profile")
    assert top != side and "top-down diorama" in top and "side profile" in side


def test_chained_sheet_reference_carryover_and_frame_ranges(tmp_path: Path) -> None:
    p1 = forge.build_prompt("chained-12f-stand", "Original slash", "side lunge", 1)
    p2 = forge.build_prompt("chained-12f-stand", "Original slash", "side lunge", 2)
    p3 = forge.build_prompt("chained-12f-stand", "Original slash", "side lunge", 3)
    assert "Frames 1, 2, 3, 4" in p1 and "ref 2" not in p1.lower()
    assert "Frames 5, 6, 7, 8" in p2 and "ref 2" in p2.lower()
    assert "Frames 9, 10, 11, 12" in p3 and "ref 2" in p3.lower()
    for p in (p1, p2, p3):
        assert "12 frames total at 24 FPS" in p
        assert "2x2" in p


def test_cli_dry_run_rejects_third_party_ip(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            sys.executable,
            str(MODULE_PATH),
            "--kind",
            "card",
            "--ref-image",
            "refs/original_ref.jpg",
            "--camera-angle",
            "low three-quarter",
            "--subject",
            "Sukuna portrait",
            "--out",
            str(tmp_path / "out.png"),
            "--dry-run",
            "--json",
        ],
        capture_output=True,
        text=True,
        env={"PATH": "", "HOME": str(home)},
    )
    assert proc.returncode != 0, proc.stdout
    payload = json.loads(proc.stderr)
    assert payload["ok"] is False
    assert "Third-party IP" in payload["error"], payload


TESTS = [
    test_env_var_wins,
    test_path_wins_over_home_fallback,
    test_home_fallback_install_is_used,
    test_fail_closed_when_nothing_resolves,
    test_bogus_env_var_fails_closed_instead_of_falling_through,
    test_command_uses_resolved_executable_and_never_keeps_tab,
    test_cli_fails_closed_end_to_end,
    test_skill_doc_flags_still_match_the_cli,
    test_third_party_ip_names_and_aliases_fail_closed,
    test_generic_fantasy_names_are_allowed,
    test_prompts_demand_original_no_resemblance_and_neutral_camera,
    test_camera_angle_must_be_explicit_and_honored,
    test_chained_sheet_reference_carryover_and_frame_ranges,
    test_cli_dry_run_rejects_third_party_ip,
]


def main() -> int:
    root = _scratch_root()
    root.mkdir(parents=True, exist_ok=True)
    failures = []
    with tempfile.TemporaryDirectory(dir=str(root), prefix="anime-art-forge-tests-") as td:
        for fn in TESTS:
            case_dir = Path(td) / fn.__name__
            case_dir.mkdir(parents=True, exist_ok=True)
            try:
                fn(case_dir)
                print(f"ok   {fn.__name__}")
            except Exception as exc:  # noqa: BLE001 - report every failure
                failures.append((fn.__name__, exc))
                print(f"FAIL {fn.__name__}: {exc}")
    if failures:
        print(f"\n{len(failures)} failure(s)")
        return 1
    print(f"\nall {len(TESTS)} anime-art-forge resolver/CLI contract tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
