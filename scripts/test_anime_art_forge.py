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
STUDIO_MODULE_PATH = HERE.parent / "src" / "bin" / "ui_icon_studio.py"
SKILL_PATH = HERE.parent / "skills" / "openro-quality" / "anime-art-forge" / "SKILL.md"

_spec = importlib.util.spec_from_file_location("anime_art_forge", MODULE_PATH)
forge = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(forge)

_studio_spec = importlib.util.spec_from_file_location("ui_icon_studio", STUDIO_MODULE_PATH)
studio = importlib.util.module_from_spec(_studio_spec)
assert _studio_spec.loader is not None
_studio_spec.loader.exec_module(studio)

KINDS = [
    "card",
    "store-poster",
    "card-border",
    "icon-sheet",
    "style-locked-icon-sheet",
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


def test_game_pinterest_requires_actual_attached_image(tmp_path: Path) -> None:
    game = tmp_path / "anime-card-legends"
    game.mkdir()
    image = game / "ref.png"
    from PIL import Image
    Image.new("RGB", (2, 2), "red").save(image)
    try:
        forge.validate_game_pinterest(game, "", "", [])
        raise AssertionError("missing Pinterest reference was accepted")
    except ValueError:
        pass
    try:
        forge.validate_game_pinterest(game, "https://www.pinterest.com/pin/123/", str(image), [])
        raise AssertionError("unattached reference was accepted")
    except ValueError:
        pass
    forge.validate_game_pinterest(game, "https://www.pinterest.com/pin/123/", str(image), [str(image)])


def test_worktree_cannot_bypass_pinterest(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(forge.Path, 'home', lambda: tmp_path)
    common = tmp_path / 'Work/projects/anime-card-legends/.git'
    common.mkdir(parents=True)
    metadata = tmp_path / 'metadata'
    metadata.mkdir()
    (metadata / 'commondir').write_text(str(common))
    worker = tmp_path / 'worker'
    worker.mkdir()
    (worker / '.git').write_text('gitdir: ' + str(metadata))
    import pytest
    with pytest.raises(ValueError, match='Pinterest'):
        forge.validate_game_pinterest(worker, '', '', [])


def test_game_reference_paths_resolve_inside_project(tmp_path: Path, monkeypatch) -> None:
    game = tmp_path / "anime-card-legends"
    game.mkdir()
    from PIL import Image
    Image.new("RGB", (2, 2), "red").save(game / "ref.png")
    monkeypatch.chdir(tmp_path)
    forge.validate_game_pinterest(game, "https://www.pinterest.com/pin/123/", "ref.png", ["ref.png"])
    foreign = tmp_path / "other.png"
    Image.new("RGB", (2, 2), "blue").save(foreign)
    try:
        forge.validate_game_pinterest(game, "https://www.pinterest.com/pin/123/", "ref.png", ["ref.png", str(foreign)])
        raise AssertionError("cross-project reference was accepted")
    except ValueError:
        pass


def test_derived_art_keeps_reference_and_rejects_changed_source(tmp_path: Path) -> None:
    from PIL import Image
    game = tmp_path / 'anime-card-legends'
    game.mkdir()
    source, result, ref = (game / name for name in ('source.png', 'result.png', 'reference.png'))
    for path in (source, result, ref):
        Image.new('RGB', (2, 2), 'red').save(path)
    forge.record_art_manifest(game, source, pinterest_url='https://www.pinterest.com/pin/123/', pinterest_image=str(ref))
    forge.record_derived_art(game, source, result)
    manifest = json.loads((game / '.openro/art-manifest.json').read_text())['artifacts']
    assert manifest['result.png']['pinterest_image_sha256'] == forge._sha256_file(ref)
    assert manifest['result.png']['source_sha256'] == forge._sha256_file(source)
    Image.new('RGB', (2, 2), 'blue').save(source)
    try:
        forge.record_derived_art(game, source, result)
        raise AssertionError('changed source was accepted')
    except ValueError:
        pass


def test_openro_native_image_receipt_import_checks_reference_bytes(tmp_path: Path) -> None:
    from PIL import Image
    game = tmp_path / 'anime-card-legends'
    game.mkdir()
    art, ref = game / 'candidate.png', game / 'reference.png'
    for image in (art, ref):
        Image.new('RGB', (2, 2), 'red').save(image)
    meta = {'status': 'generated', 'path': 'candidate.png', 'sha256': forge._sha256_file(art),
            'reference_images': ['reference.png'], 'reference_hashes': [{'path': 'reference.png',
            'sha256': forge._sha256_file(ref), 'pinterest_source': 'https://www.pinterest.com/pin/123/'}]}
    (game / 'candidate.meta.json').write_text(json.dumps(meta))
    forge.import_openro_art(game, art)
    record = json.loads((game / '.openro/art-manifest.json').read_text())['artifacts']['candidate.png']
    assert record['pinterest_image_sha256'] == forge._sha256_file(ref)
    Image.new('RGB', (2, 2), 'blue').save(ref)
    try:
        forge.import_openro_art(game, art)
        raise AssertionError('changed reference was accepted')
    except ValueError:
        pass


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


def test_real_ip_names_are_allowed_by_default(tmp_path: Path) -> None:
    for subject in [
        "Sukuna slash on a rooftop",
        "a Goku cameo",
        "Six Eyes Sorcerer card",
        "Jujutsu Kaisen poster",
        "Roronoa Zoro duel",
        "Shadow Monarch portrait",
    ]:
        forge.validate_inputs(
            "card", subject, ["refs/original_ref.jpg"], True, "low three-quarter"
        )
        assert forge.find_real_ip_anchors(subject), subject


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


def test_prompts_keep_real_likeness_and_neutral_camera(tmp_path: Path) -> None:
    for kind in KINDS:
        prompt = forge.build_prompt(kind, "Astral Blade Empress", "top-down", sheet_idx=2)
        low = prompt.lower()
        assert "new in-game name and title" not in low, kind
        assert "verified human reference" in low, kind
        assert "zero text" in low, kind
        if kind in ("card", "store-poster", "chained-12f-cinematic", "chained-12f-stand"):
            assert "camera" in low, kind
        forge.validate_generated_prompt(kind, prompt)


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


def test_cli_dry_run_accepts_real_ip(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    exe = _make_exe(tmp_path / "bin" / "chatgpt-imagegen")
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
        env={"PATH": "", "HOME": str(home), forge.IMAGEGEN_ENV_VAR: str(exe)},
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True, payload
    assert "new in-game name and title" not in payload["prompt"], payload


def test_sloppy_speedlines_are_rejected_and_style_locked_sheet_is_valid(tmp_path: Path) -> None:
    try:
        forge.validate_inputs(
            "card",
            "Hero reveal with spinning radial speed lines overlay",
            ["refs/style_ref.jpg"],
            True,
            "low three-quarter",
        )
    except ValueError as err:
        assert "Sakuga Impact Frame" in str(err), str(err)
    else:
        raise AssertionError("sloppy radial speed lines must be rejected")

    prompt = forge.build_prompt(
        "style-locked-icon-sheet", "4 bespoke anime potion flasks", "front orthographic"
    )
    assert "#000000" in prompt and "single style-lock reference" in prompt.lower(), prompt
    forge.validate_generated_prompt("style-locked-icon-sheet", prompt)


def test_derive_day_icon_adds_crisp_contour_and_trims_night_bloom(tmp_path: Path) -> None:
    import numpy as np
    from PIL import Image

    arr = np.zeros((256, 256, 4), dtype=np.uint8)
    yy, xx = np.indices((256, 256))
    dist = np.hypot(xx - 128.0, yy - 128.0)
    # Soft dark night outer bloom (r in 74..100)
    bloom = (dist >= 74.0) & (dist <= 100.0)
    arr[bloom] = (14, 16, 22, 60)
    # Vivid bright core (r <= 68)
    core = dist <= 68.0
    arr[core] = (70, 215, 255, 255)
    # Internal dark manga ink stripe
    ink = core & (np.abs(xx - 128) <= 2) & (np.abs(yy - 128) <= 42)
    arr[ink] = (16, 18, 26, 255)

    night_path = tmp_path / "night_orb.png"
    Image.fromarray(arr, mode="RGBA").save(night_path)

    for label, mod in (("forge", forge), ("studio", studio)):
        day_path = tmp_path / f"day_orb_{label}.png"
        day_im = mod.derive_day_icon(night_path, day_path)
        assert day_path.is_file(), f"{label} did not write Day icon"
        da = np.array(day_im.convert("RGBA"))
        assert da.shape == (256, 256, 4), da.shape
        border_max = int(
            max(da[0, :, 3].max(), da[-1, :, 3].max(), da[:, 0, 3].max(), da[:, -1, 3].max())
        )
        assert border_max == 0, f"{label} Day icon border_max_alpha={border_max}"

        # Far outer dark night-bloom haze (r in 84..98) must be cleanly trimmed near 0 alpha.
        far_haze = (dist >= 84.0) & (dist <= 98.0)
        assert float(da[far_haze, 3].mean()) < 4.0, f"{label} failed to trim dark night bloom"

        # Immediate contour ring (r in 69..70) must have crisp dark charcoal ink outline.
        contour = (dist >= 68.8) & (dist <= 70.2)
        assert float(da[contour, 3].mean()) > 160.0, f"{label} missing outer Day contour"
        assert float(da[contour, :3].mean()) < 75.0, f"{label} contour not dark charcoal"

        # Bright interior must stay opaque and vivid.
        inner_core = (dist <= 50.0) & (np.abs(xx - 128) > 8)
        assert float(da[inner_core, 3].min()) >= 250
        assert float(da[inner_core, 2].mean()) > 220.0


def test_slice_style_locked_icon_grid_flood_fill_and_ink_preservation(tmp_path: Path) -> None:
    import numpy as np
    from PIL import Image

    sheet = np.zeros((512, 512, 3), dtype=np.uint8)

    def fill_cell(cx: int, cy: int) -> tuple[np.ndarray, np.ndarray]:
        yy, xx = np.indices((512, 512))
        return xx - cx, yy - cy

    # Cell TL (potion_luck_1): ring with enclosed pure-black hole (r<=26) + enclosed 3px internal dark ink crease
    dx, dy = fill_cell(128, 128)
    r = np.hypot(dx, dy)
    ring = (r >= 28.0) & (r <= 74.0)
    sheet[ring] = (46, 224, 130)
    thin_ink = (r >= 40.0) & (r <= 60.0) & (np.abs(dy) <= 1) & (dx > 0)
    sheet[thin_ink] = (4, 4, 6)

    # Cell TR (upg_rollspeed_t1): dark-cored orb protected by keep_interior_dark
    dx, dy = fill_cell(384, 128)
    r = np.hypot(dx, dy)
    sheet[(r >= 32.0) & (r <= 74.0)] = (58, 180, 255)
    sheet[r < 32.0] = (3, 3, 5)

    # Cell BL (upg_rollspeed_t2): vivid crimson diamond
    dx, dy = fill_cell(128, 384)
    diamond = (np.abs(dx) + np.abs(dy)) <= 72
    sheet[diamond] = (238, 66, 94)

    # Cell BR (skill_crimson_slash): golden cross emblem
    dx, dy = fill_cell(384, 384)
    cross = ((np.abs(dx) <= 22) & (np.abs(dy) <= 72)) | ((np.abs(dy) <= 22) & (np.abs(dx) <= 72))
    sheet[cross] = (250, 204, 21)

    sheet_path = tmp_path / "acx_sheet_2x2.png"
    Image.fromarray(sheet, mode="RGB").save(sheet_path)

    names = ["potion_luck_1", "upg_rollspeed_t1", "upg_rollspeed_t2", "skill_crimson_slash"]
    for label, mod in (("forge", forge), ("studio", studio)):
        night_dir = tmp_path / f"night_{label}"
        day_dir = tmp_path / f"day_{label}"
        out = mod.slice_style_locked_icon_grid(
            sheet_path,
            names,
            cols=2,
            rows=2,
            out_dir=night_dir,
            day_out_dir=day_dir,
            keep_interior_dark={"upg_rollspeed_t1"},
        )
        assert set(out.keys()) == set(names)
        for name in names:
            info = out[name]
            assert info["size"] == (256, 256)
            assert info["border_max_alpha"] == 0, (label, name, info["border_max_alpha"])
            assert info["day_border_max_alpha"] == 0, (label, name, info["day_border_max_alpha"])
            assert Path(info["path"]).is_file()
            assert Path(info["day_path"]).is_file()

        # Ring center of potion_luck_1 MUST be punched transparent, while thin 3px dark ink stays solid & dark!
        ring_arr = np.array(out["potion_luck_1"]["image"])
        assert int(ring_arr[128, 128, 3]) == 0, f"{label}: enclosed ring hole was not cleared"
        assert int(ring_arr[128, 200, 3]) > 200, f"{label}: thin dark ink outline was punched out"
        assert int(ring_arr[128, 200, :3].max()) < 45, f"{label}: internal ink pixel lost dark ink tone"

        # Dark interior of upg_rollspeed_t1 (in keep_interior_dark) MUST stay opaque!
        orb_arr = np.array(out["upg_rollspeed_t1"]["image"])
        assert int(orb_arr[128, 128, 3]) > 200, f"{label}: protected dark interior was cleared"

        # All 4 icons are unique!
        hashes = {out[n]["sha256"] for n in names}
        assert len(hashes) == 4, hashes


def test_extract_character_headshot_smart_upper_center_and_override(tmp_path: Path) -> None:
    import numpy as np
    from PIL import Image

    # 512x768 portrait card: dark bg, warm bright face in upper-center, cool blue torso below
    card = np.full((768, 512, 3), (12, 14, 22), dtype=np.uint8)
    yy, xx = np.indices((768, 512))
    face = np.hypot(xx - 260.0, yy - 205.0) <= 72.0
    card[face] = (242, 194, 152)
    # Eyes for high-contrast facial features
    card[(np.hypot(xx - 235.0, yy - 198.0) <= 10.0) | (np.hypot(xx - 285.0, yy - 198.0) <= 10.0)] = (
        28,
        36,
        64,
    )
    torso = (yy >= 440) & (yy <= 700) & (np.abs(xx - 256) <= 120)
    card[torso] = (28, 82, 232)

    card_path = tmp_path / "hero_card.png"
    Image.fromarray(card, mode="RGB").save(card_path)

    for label, mod in (("forge", forge), ("studio", studio)):
        out_path = tmp_path / f"headshot_{label}.png"
        head = mod.extract_character_headshot(card_path, out_path)
        assert out_path.is_file()
        assert head.size == (128, 128) and head.mode == "RGB"
        ha = np.array(head)
        center = ha[44:84, 44:84]
        assert float(center[:, :, 0].mean()) > float(center[:, :, 2].mean()) + 30.0, (
            f"{label}: expected warm upper-center face in headshot"
        )

        # Explicit override targeting lower blue torso
        torso_head = mod.extract_character_headshot(card_path, crop_override=(0.50, 0.75, 0.35))
        ta = np.array(torso_head)
        assert float(ta[44:84, 44:84, 2].mean()) > float(ta[44:84, 44:84, 0].mean()) + 80.0


def test_audit_icon_uniqueness_catches_duplicates_and_reused_hud_icons(tmp_path: Path) -> None:
    import shutil
    from PIL import Image

    icons_dir = tmp_path / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    palette = [
        ("luck", (40, 220, 120, 255)),
        ("yen", (250, 200, 40, 255)),
        ("potion_luck_1", (20, 200, 90, 255)),
        ("potion_luck_2", (30, 180, 245, 255)),
        ("potion_luck_3", (180, 70, 245, 255)),
        ("upg_rollspeed_t1", (190, 120, 50, 255)),
        ("upg_rollspeed_t2", (40, 210, 235, 255)),
        ("upg_rollspeed_t3", (255, 215, 70, 255)),
        ("skill_slash", (235, 45, 70, 255)),
        ("skill_void", (110, 40, 225, 255)),
    ]
    for name, rgba in palette:
        im = Image.new("RGBA", (64, 64), rgba)
        im.save(icons_dir / f"{name}.png")

    for label, mod in (("forge", forge), ("studio", studio)):
        clean = mod.audit_icon_uniqueness(icons_dir, require_upgrade_tiers=True)
        assert clean["ok"] is True, (label, clean)
        assert clean["checked_count"] == len(palette)
        assert clean["unique_hash_count"] == len(palette)
        assert clean["duplicate_groups"] == []
        assert clean["reused_hud_icons"] == []

    # Plant lazy HUD reuse (potion_luck_1 == luck) AND flat upgrade tier (t2 == t1)
    shutil.copyfile(icons_dir / "luck.png", icons_dir / "potion_luck_1.png")
    shutil.copyfile(icons_dir / "upg_rollspeed_t1.png", icons_dir / "upg_rollspeed_t2.png")

    for label, mod in (("forge", forge), ("studio", studio)):
        bad = mod.audit_icon_uniqueness(icons_dir, require_upgrade_tiers=True)
        assert bad["ok"] is False, (label, bad)
        assert any("potion_luck_1" in r["icons"] and "luck" in r["hud_icons"] for r in bad["reused_hud_icons"]), bad
        assert any(
            "upg_rollspeed_t1" in g["icons"] and "upg_rollspeed_t2" in g["icons"]
            for g in bad["duplicate_groups"]
        ), bad
        assert len(bad["violations"]) >= 3, bad

    # Missing upgrade tier T3 must be caught when require_upgrade_tiers=True
    (icons_dir / "upg_rollspeed_t3.png").unlink()
    tier_bad = forge.audit_icon_uniqueness(icons_dir, require_upgrade_tiers=True)
    assert tier_bad["ok"] is False
    assert any(
        item["upgrade"] == "rollspeed" and "t3" in item["missing_tiers"]
        for item in tier_bad["incomplete_upgrade_tiers"]
    ), tier_bad

    # Slot-map lazy reuse check (two logical potion slots pointing at the same file)
    slot_audit = forge.audit_icon_uniqueness(
        slot_map={
            "potion:luck_1": icons_dir / "potion_luck_2.png",
            "potion:luck_2": icons_dir / "potion_luck_2.png",
        },
        hud_dir=icons_dir,
    )
    assert slot_audit["ok"] is False
    assert len(slot_audit["duplicate_groups"]) == 1, slot_audit


def test_gamepass_icons_share_unified_acx_style_lock_template(tmp_path: Path) -> None:
    prompt = forge.build_prompt(
        "style-locked-icon-sheet",
        "2x2 GamePass icon sheet: sovereign gold VIP crown, emerald lucky clover, cosmic supernova star amulet, turbo orange comet orb",
        "front orthographic",
    )
    low = prompt.lower()
    assert "#000000" in prompt and "single style-lock reference" in low, prompt
    assert "gamepass" in low, prompt
    assert "bold black ink outlines" in low, prompt
    forge.validate_generated_prompt("style-locked-icon-sheet", prompt)

    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    assert "GamePass / Store Pass" in skill_text
    assert "style-locked-icon-sheet" in skill_text


def _project(root: Path, name: str = "game") -> Path:
    project = root / name
    project.mkdir(parents=True, exist_ok=True)
    marker = project / forge.PROJECT_MARKER_REL
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"name": name}), encoding="utf-8")
    return project


def test_project_root_contains_generation_outputs(tmp_path: Path) -> None:
    project = _project(tmp_path, "uacg")
    other = _project(tmp_path, "legends")

    inside = forge.ensure_inside_project("art/cards/a.png", project)
    assert inside == (project / "art" / "cards" / "a.png").resolve(), inside

    for bad in (tmp_path / "outside.png", other / "art" / "uacg_expansion" / "a.png"):
        try:
            forge.ensure_inside_project(bad, project)
        except ValueError as err:
            assert "refusing" in str(err), str(err)
        else:
            raise AssertionError(f"{bad} should be refused for target project {project}")


def test_art_manifest_records_sha256_and_merges(tmp_path: Path) -> None:
    project = _project(tmp_path)
    art = project / "art" / "a.png"
    art.parent.mkdir(parents=True)
    art.write_bytes(b"png-bytes")
    manifest = forge.record_art_manifest(project, art, kind="card", prompt="copy ref")

    data = json.loads(manifest.read_text(encoding="utf-8"))
    entry = data["artifacts"]["art/a.png"]
    assert entry["sha256"] == forge._sha256_file(art), entry
    assert entry["kind"] == "card", entry
    assert entry["prompt_sha256"], entry

    art2 = project / "art" / "b.png"
    art2.write_bytes(b"other-bytes")
    forge.record_art_manifest(project, art2, kind="card")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert set(data["artifacts"]) == {"art/a.png", "art/b.png"}, data


def test_art_review_is_sha256_locked(tmp_path: Path) -> None:
    project = _project(tmp_path)
    art = project / "art" / "a.png"
    art.parent.mkdir(parents=True)
    art.write_bytes(b"v1")

    try:
        forge.check_art_review(art, project)
    except ValueError as err:
        assert "no recorded review" in str(err), str(err)
    else:
        raise AssertionError("an unreviewed file must be refused")

    forge.record_art_review(
        art, project, reviewer="grader", verdict="pass", full_size_review=True, content_safety="pass"
    )
    assert forge.check_art_review(art, project)["reviewer"] == "grader"

    art.write_bytes(b"v2")  # the file changed after the review
    try:
        forge.check_art_review(art, project)
    except ValueError as err:
        assert "no recorded review" in str(err), str(err)
    else:
        raise AssertionError("a changed file must lose its review")

    forge.record_art_review(
        art, project, reviewer="owner", verdict="override", full_size_review=True, content_safety="pass"
    )
    try:
        forge.check_art_review(art, project)
    except ValueError as err:
        assert "not a pass" in str(err), str(err)
    else:
        raise AssertionError("an owner override is recorded, never a pass")


def test_art_review_requires_full_size_and_content_safety(tmp_path: Path) -> None:
    project = _project(tmp_path)
    art = project / "art" / "a.png"
    art.parent.mkdir(parents=True)
    art.write_bytes(b"v1")

    forge.record_art_review(
        art, project, reviewer="x", verdict="pass", full_size_review=False, content_safety="pass"
    )
    try:
        forge.check_art_review(art, project)
    except ValueError as err:
        assert "full-size" in str(err), str(err)
    else:
        raise AssertionError("a thumbnail review must be refused")

    forge.record_art_review(
        art, project, reviewer="x", verdict="pass", full_size_review=True, content_safety="pending"
    )
    try:
        forge.check_art_review(art, project)
    except ValueError as err:
        assert "content-safety" in str(err), str(err)
    else:
        raise AssertionError("a pending content-safety check must be refused")


def test_cli_review_mode_roundtrip(tmp_path: Path) -> None:
    project = _project(tmp_path)
    art = project / "art" / "a.png"
    art.parent.mkdir(parents=True)
    art.write_bytes(b"v1")
    base = [sys.executable, str(MODULE_PATH), "--project-root", str(project), "--out", str(art), "--json"]

    proc = subprocess.run([*base, "--mode", "check-review"], capture_output=True, text=True)
    assert proc.returncode == 2, proc.stdout

    proc = subprocess.run(
        [*base, "--mode", "record-review", "--reviewer", "grader", "--content-safety", "pass"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["ok"] is True

    proc = subprocess.run([*base, "--mode", "check-review"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["review"]["verdict"] == "pass"


TESTS = [
    test_env_var_wins,
    test_path_wins_over_home_fallback,
    test_home_fallback_install_is_used,
    test_fail_closed_when_nothing_resolves,
    test_bogus_env_var_fails_closed_instead_of_falling_through,
    test_command_uses_resolved_executable_and_never_keeps_tab,
    test_cli_fails_closed_end_to_end,
    test_skill_doc_flags_still_match_the_cli,
    test_real_ip_names_are_allowed_by_default,
    test_generic_fantasy_names_are_allowed,
    test_prompts_keep_real_likeness_and_neutral_camera,
    test_camera_angle_must_be_explicit_and_honored,
    test_chained_sheet_reference_carryover_and_frame_ranges,
    test_cli_dry_run_accepts_real_ip,
    test_sloppy_speedlines_are_rejected_and_style_locked_sheet_is_valid,
    test_derive_day_icon_adds_crisp_contour_and_trims_night_bloom,
    test_slice_style_locked_icon_grid_flood_fill_and_ink_preservation,
    test_extract_character_headshot_smart_upper_center_and_override,
    test_audit_icon_uniqueness_catches_duplicates_and_reused_hud_icons,
    test_gamepass_icons_share_unified_acx_style_lock_template,
    test_project_root_contains_generation_outputs,
    test_art_manifest_records_sha256_and_merges,
    test_art_review_is_sha256_locked,
    test_art_review_requires_full_size_and_content_safety,
    test_cli_review_mode_roundtrip,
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


def test_forge_preserves_owner_names_and_does_not_purge_cloud_data(tmp_path: Path) -> None:
    prompt = forge.build_prompt('card', 'Sukuna portrait', 'eye-level')
    assert 'new in-game name and title' not in prompt.lower()
    forge.validate_generated_prompt('card', prompt)
    cmd = forge.build_imagegen_cmd(prompt, ['ref.png'], str(tmp_path / 'out.png'), True, executable='/bin/true')
    assert '--keep-cloud' in cmd
    assert '--keep-tab' not in cmd
