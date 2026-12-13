"""Unit tests for scripts/escaped_defect_audit.py covering all 6 graduated live Studio defect classes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import escaped_defect_audit as eda  # noqa: E402


def _make_minimal_game(tmp_path: Path) -> Path:
    (tmp_path / "art" / "ui").mkdir(parents=True)
    (tmp_path / "game" / "src" / "Client").mkdir(parents=True)
    (tmp_path / "game" / "src" / "Server").mkdir(parents=True)
    (tmp_path / "art" / "ui" / "kit_modal_frame.png").write_bytes(b"PNG")
    (tmp_path / "art" / "ui" / "icon_cash.png").write_bytes(b"PNG")

    (tmp_path / "game" / "src" / "Client" / "UiKitSlices.luau").write_text(
        'local UiKitSlices = {\n'
        '    modal_frame = { asset = "rbxasset://demo/ui/kit_modal_frame.png" },\n'
        '    hud_pill = { asset = "rbxasset://demo/ui/kit_modal_frame.png" },\n'
        '}\n'
        'return UiKitSlices\n',
        encoding="utf-8",
    )
    return tmp_path


def test_check1_catches_misspelled_slice_key_and_missing_ui_png(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Client" / "MainUI.luau").write_text(
        'local function open()\n'
        '    applyKitPlate(modal, "modal_panel")\n'
        '    img.Image = "rbxasset://demo/ui/missing_deal_icon.png"\n'
        'end\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert res["ok"] is False
    assert any("MISSING_UI_KIT_SLICE" in e and "modal_panel" in e for e in res["errors"])
    assert any("MISSING_UI_ASSET" in e and "missing_deal_icon.png" in e for e in res["errors"])


def test_check2_catches_nil_text_and_single_sided_plaza_billboard(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Server" / "WorldBuilder.luau").write_text(
        'local function buildWeatherPortal()\n'
        '    local gui = Instance.new("SurfaceGui")\n'
        '    gui.Face = Enum.NormalId.Front\n'
        '    label.Text = nil\n'
        'end\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert res["ok"] is False
    assert any("NIL_TEXT_ASSIGN" in e for e in res["errors"])
    assert any("SINGLE_SIDED_PLAZA_BILLBOARD" in e for e in res["errors"])


def test_check3_and_check4_catch_scroll_cull_topbar_trap_and_backdrop_bleed(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Client" / "BadUI.luau").write_text(
        'local function syncIndexViewports()\n'
        '    if scroll.CanvasPosition.Y > (zoneIdx - 1) * 370 then\n'
        '        vp:Destroy()\n'
        '    end\n'
        'end\n'
        'local MuteBtn = Instance.new("TextButton")\n'
        'MuteBtn.Position = UDim2.new(1, -14, 0, 12)\n'
        'local ModalBackdrop = Instance.new("Frame")\n'
        'ModalBackdrop.Active = false\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert res["ok"] is False
    assert any("UISCALE_BROKEN_SCROLL_CULL" in e for e in res["errors"])
    assert any("TOPBAR_CLICK_TRAP" in e for e in res["errors"])
    assert any("MODAL_CLICK_BLEED" in e for e in res["errors"])


def test_check5_catches_banned_rune_stale_dice_tofu_and_sprite_parity(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Client" / "CopyUI.luau").write_text(
        'local cardArt = "card_silver_front.png"\n'
        'local title = "Astral Rune Monolith"\n'
        'local subtitle = "2X DICE LUCK"\n'
        'local broken = "Broken glyph \ufffd"\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert res["ok"] is False
    assert any("BANNED_RUNE_COPY" in e for e in res["errors"])
    assert any("STALE_DICE_COPY" in e for e in res["errors"])
    assert any("TOFU_REPLACEMENT_CHAR" in e for e in res["errors"])

    # Card-vs-Battlefield sprite parity check (Killua/Naruto swap catch)
    parity_bad = eda.check_sprite_parity([
        {"id": "killua", "card": "card_killua.png", "idle": "hero_naruto_idle.png", "cast": "hero_killua_cast.png"},
    ])
    assert parity_bad["ok"] is False
    assert any("SPRITE_PARITY_MISMATCH" in e for e in parity_bad["errors"])

    parity_good = eda.check_sprite_parity([
        {"id": "killua", "card": "card_killua.png", "idle": "hero_killua_idle.png", "cast": "hero_killua_cast.png"},
    ])
    assert parity_good["ok"] is True


def test_check6_symmetric_stair_exit_clearance() -> None:
    exits = [
        {"name": "CanyonReturnStairs_West", "x": -40.2, "z": 0.0, "w": 8.4, "d": 4.0},
        {"name": "CanyonReturnStairs_East", "x": 40.2, "z": 0.0, "w": 8.4, "d": 4.0},
    ]
    blocked_obstacles = [
        {"name": "RISK_RUN_GATE", "x": 41.0, "z": -1.5, "w": 10.0, "d": 4.0, "can_collide": True},
    ]
    res_bad = eda.check_symmetric_exit_clearance(exits, blocked_obstacles, min_clearance=4.0)
    assert res_bad["ok"] is False
    assert any("CanyonReturnStairs_East" in e for e in res_bad["errors"])

    clear_obstacles = [
        {"name": "RISK_RUN_GATE", "x": 56.0, "z": -12.0, "w": 10.0, "d": 4.0, "can_collide": True},
        {"name": "WeatherEventPortal", "x": -56.0, "z": -12.0, "w": 10.0, "d": 4.0, "can_collide": True},
        {"name": "SealLineLedge", "x": 0.0, "z": 0.0, "w": 68.0, "d": 2.0, "can_collide": True},
        {"name": "DecorRail", "x": 40.0, "z": 0.0, "w": 2.0, "d": 2.0, "can_collide": False},
    ]
    res_good = eda.check_symmetric_exit_clearance(exits, clear_obstacles, min_clearance=1.5)
    assert res_good["ok"] is True


def test_clean_repo_passes_cli_exit_zero(tmp_path: Path, capsys) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Client" / "CleanUI.luau").write_text(
        'local ContentProvider = game:GetService("ContentProvider")\n'
        'ContentProvider:PreloadAsync({ "rbxasset://demo/ui/icon_cash.png" })\n'
        'local ModalSolidBacking = Instance.new("Frame")\n'
        'ModalSolidBacking.BackgroundTransparency = 0.04\n'
        'applyKitPlate(modal, "modal_frame")\n'
        'local muteBtn = makeBevelButton(gui, "MuteBtn", UDim2.fromOffset(104, 34), UDim2.new(1, -14, 0, 74))\n'
        'muteBtn.Activated:Connect(function() muteBtn.Text = "SFX: OFF" end)\n'
        'local partnerLbl = Instance.new("TextLabel")\n'
        'partnerLbl.Size = UDim2.new(1, -54, 0, 24)\n'
        'local vp = Instance.new("ViewportFrame")\n'
        'local wm = Instance.new("WorldModel")\n'
        'local title = "Astral Star Monolith"\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Server" / "WorldBuilder.luau").write_text(
        'local function buildWeatherPortal()\n'
        '    local f = Instance.new("SurfaceGui"); f.Face = Enum.NormalId.Front\n'
        '    local b = Instance.new("SurfaceGui"); b.Face = Enum.NormalId.Back\n'
        '    label.Text = tostring(weather or "SUNNY")\n'
        'end\n',
        encoding="utf-8",
    )
    rc = eda.main(["audit", "--game-root", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["error_count"] == 0
