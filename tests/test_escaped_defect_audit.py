"""Unit tests for scripts/escaped_defect_audit.py covering all 9 graduated live Studio & desktop defect classes."""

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


def test_check7_loading_screen_and_plot_sign_prompts(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Server" / "PlotBuilder.luau").write_text(
        'local function buildPlot(pm)\n'
        '    local fenceSign = makeWoodenSign(pm, "FenceSign")\n'
        '    makePrompt(fenceSign, "Upgrade Fence", "Fence")\n'
        '    local p = Instance.new("ProximityPrompt")\n'
        '    p.ActionText = "Train"\n'
        '    p.Parent = plotTrainerPad\n'
        'end\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert res["ok"] is False
    assert sum("PLOT_SIGN_PROXIMITY_PROMPT" in e for e in res["errors"]) == 2
    assert any("MISSING_LOADING_SCREEN" in w for w in res["warnings"])

    # Now replace prompts with clickable SurfaceGui TextButton + ClickDetector & add compliant LoadingScreen
    (root / "game" / "src" / "Server" / "PlotBuilder.luau").write_text(
        'local function buildPlot(pm)\n'
        '    local fenceSign = makeWoodenSign(pm, "FenceSign")\n'
        '    local btn = Instance.new("TextButton"); btn.Parent = fenceGui\n'
        '    local cd = Instance.new("ClickDetector"); cd.Parent = fenceSign\n'
        'end\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "LoadingScreen.client.luau").write_text(
        'local ContentProvider = game:GetService("ContentProvider")\n'
        'if workspace:GetAttribute("CaptureDebugHotkeys") then return end\n'
        'ContentProvider:PreloadAsync(assets)\n',
        encoding="utf-8",
    )
    res_clean = eda.audit_game_escaped_defects(root)
    assert res_clean["checks"]["loading_screen_and_plot_ux"]["ok"] is True
    assert res_clean["checks"]["loading_screen_and_plot_ux"]["has_loading_screen"] is True
    assert res_clean["checks"]["loading_screen_and_plot_ux"]["warnings"] == []


def test_check8_allows_fullsuit_catches_solid_aura_snow_blowout_and_stair_neon(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Shared" / "Units").mkdir(parents=True)
    (root / "game" / "src" / "Shared" / "Units" / "CatalogOutfits.luau").write_text(
        'local CatalogOutfits = {\n'
        '    HollowReaper = {\n'
        '        fullSuit = true,\n'
        '    },\n'
        '    SolarStriker = {\n'
        '        fullSuit = false,\n'
        '        backAccessory = "125333928414178",\n'
        '    },\n'
        '    FlameKnight = {\n'
        '        fullSuit = false,\n'
        '        backAccessory = "99999999999", -- flame aura backbling\n'
        '    },\n'
        '}\n'
        'return CatalogOutfits\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "WeatherManager.client.luau").write_text(
        'local SNOW_TURF_LIGHT = Color3.fromRGB(240, 248, 255)\n'
        'local SNOW_TURF_DARK = Color3.fromRGB(138, 156, 178)\n'
        'local PRESETS = {\n'
        '    Snow = {\n'
        '        bloomIntensity = 0.45,\n'
        '    },\n'
        '    Sunny = {\n'
        '        bloomIntensity = 0.50,\n'
        '    },\n'
        '}\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Server" / "HubStairs.luau").write_text(
        'local strip = Instance.new("Part")\n'
        'strip.Name = "StairGlow_East"\n'
        'strip.Material = Enum.Material.Neon\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert res["ok"] is False
    c8_errs = res["checks"]["character_aura_and_snow_safety"]["errors"]
    assert not any("FULLSUIT" in e for e in c8_errs)  # owner(2026-12-14): full-body suits are the default
    assert sum("SOLID_MESH_AURA_BACKBLING" in e for e in c8_errs) == 2
    assert sum("SNOW_ALBEDO_TOO_BRIGHT" in e for e in c8_errs) == 1
    assert sum("SNOW_BLOOM_TOO_HIGH" in e for e in c8_errs) == 1
    assert sum("ARCHITECTURAL_NEON_OUTLINE" in e for e in c8_errs) == 1

    # Now fix all four: accessory-based R15, real VFX aura, winter blue-grey snow <=195, bloom <=0.14, stone stairs
    (root / "game" / "src" / "Shared" / "Units" / "CatalogOutfits.luau").write_text(
        'local CatalogOutfits = {\n'
        '    HollowReaper = {\n'
        '        fullSuit = false,\n'
        '        hairAccessory = "13127999111",\n'
        '    },\n'
        '    SolarStriker = {\n'
        '        fullSuit = false,\n'
        '        backAccessory = "11223344556", -- solar cape\n'
        '    },\n'
        '}\n'
        'return CatalogOutfits\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "WeatherManager.client.luau").write_text(
        'local SNOW_TURF_LIGHT = Color3.fromRGB(162, 178, 198)\n'
        'local SNOW_TURF_DARK = Color3.fromRGB(138, 156, 178)\n'
        'local PRESETS = {\n'
        '    Snow = {\n'
        '        bloomIntensity = 0.14,\n'
        '    },\n'
        '    Sunny = {\n'
        '        bloomIntensity = 0.50,\n'
        '    },\n'
        '}\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Server" / "HubStairs.luau").write_text(
        'local step = Instance.new("Part")\n'
        'step.Name = "HubStairStep_East"\n'
        'step.Material = Enum.Material.SmoothPlastic\n',
        encoding="utf-8",
    )
    res_clean = eda.audit_game_escaped_defects(root)
    assert res_clean["checks"]["character_aura_and_snow_safety"]["ok"] is True
    assert res_clean["checks"]["character_aura_and_snow_safety"]["errors"] == []


def test_check7_and_check8_addendum_warnings_for_dojo_lighting_and_flight(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Server" / "WorldBuilder.luau").write_text(
        'local pad = Instance.new("Part"); pad.Name = "PlotTrainPad"\n'
        'local dojo = Instance.new("Part"); dojo.Name = "WeightDojoMat"\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "FlyClient.client.luau").write_text(
        'local function startFlight() end\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert any("REDUNDANT_GLOBAL_AFK_DOJO" in w for w in res["warnings"])
    assert any("FLAT_LIGHTING_MISSING_ATMOSPHERE_FX" in w for w in res["warnings"])
    assert any("FLIGHT_MISSING_PLATFORMSTAND" in w for w in res["warnings"])

    # Fix all three: remove global dojo, add ColorCorrection + SunRays, add PlatformStand = true
    (root / "game" / "src" / "Server" / "WorldBuilder.luau").write_text(
        'local pad = Instance.new("Part"); pad.Name = "PlotTrainPad"\n'
        'local cc = Instance.new("ColorCorrectionEffect")\n'
        'local sr = Instance.new("SunRaysEffect")\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "FlyClient.client.luau").write_text(
        'local function startFlight(hum)\n'
        '    hum.PlatformStand = true\n'
        'end\n',
        encoding="utf-8",
    )
    res_clean = eda.audit_game_escaped_defects(root)
    assert not any("REDUNDANT_GLOBAL_AFK_DOJO" in w for w in res_clean["warnings"])
    assert not any("FLAT_LIGHTING_MISSING_ATMOSPHERE_FX" in w for w in res_clean["warnings"])
    assert not any("FLIGHT_MISSING_PLATFORMSTAND" in w for w in res_clean["warnings"])


def test_check8f_bans_basic_official_roblox_anim_pack_ids(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Client" / "VoxelCharAnimator.luau").write_text(
        'local pack = { idle = "rbxassetid://10921155160", run = "rbxassetid://10921291831" }\n',
        encoding="utf-8",
    )
    res = eda.audit_game_escaped_defects(root)
    assert any("SLOP_OFFICIAL_ANIM_PACK" in e for e in res["errors"])

    (root / "game" / "src" / "Client" / "VoxelCharAnimator.luau").write_text(
        'local KeyframeRigPlayer = require(script.Parent.KeyframeRigPlayer)\n'
        'local clip = "R15_AnimeSprint"\n',
        encoding="utf-8",
    )
    res_clean = eda.audit_game_escaped_defects(root)
    assert not any("SLOP_OFFICIAL_ANIM_PACK" in e for e in res_clean["errors"])


def test_clean_repo_passes_cli_exit_zero(tmp_path: Path, capsys) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Client" / "LoadingScreen.client.luau").write_text(
        'local ContentProvider = game:GetService("ContentProvider")\n'
        'if workspace:GetAttribute("CaptureDebugHotkeys") then return end\n'
        'ContentProvider:PreloadAsync({ "rbxasset://demo/ui/icon_cash.png" })\n',
        encoding="utf-8",
    )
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


def test_check9_catches_runtime_anim_and_loop_antipatterns(tmp_path: Path) -> None:
    root = _make_minimal_game(tmp_path)
    (root / "game" / "src" / "Client" / "KeyframeRigPlayer.luau").write_text(
        'local KeyframeRigPlayer = {}\nreturn KeyframeRigPlayer\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "VoxelCharAnimator.luau").write_text(
        'local KeyframeRigPlayer = require(script.Parent.KeyframeRigPlayer)\n'
        'local function resolveClip(state)\n'
        '    if state == "train_lift" then\n'
        '        return "R15_AuraCharge", 1.0\n'
        '    end\n'
        'end\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Server" / "FlyGame.server.luau").write_text(
        'local penVisualFolder = Instance.new("Folder")\n'
        'penVisualFolder.Name = "PenUnits"\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "FlyClient.client.luau").write_text(
        'local function playWeightCurlAnimation(char)\n'
        '    rShoulder.Transform = CFrame.Angles(1, 0, 0)\n'
        '    RunService.Heartbeat:Wait()\n'
        'end\n'
        'local function enterFlightStage()\n'
        '    local function placePairAtY(curY)\n'
        '        local bankCF = CFrame.Angles(0, math.pi, steerBank)\n'
        '        hrp.CFrame = CFrame.new(0, curY, 16) * bankCF\n'
        '    end\n'
        'end\n'
        'local function stepPartner(dt)\n'
        '    local step = math.min(horizDist, followSpeed * dt)\n'
        '    hubPartnerModel:PivotTo(curCF:Lerp(desiredCF, math.clamp(dt * 12.0, 0, 1)))\n'
        'end\n',
        encoding="utf-8",
    )

    res = eda.audit_game_escaped_defects(root)
    assert res["ok"] is False
    c9_errs = res["checks"]["runtime_anim_and_loop_antipatterns"]["errors"]
    assert any("DOUBLE_DAMPED_FOLLOWER" in e for e in c9_errs)
    assert any("CONFLICTING_HEARTBEAT_MOTOR6D" in e for e in c9_errs)
    assert any("AURA_CHARGE_MISUSED_FOR_LIFT" in e for e in c9_errs)
    assert any("UNPITCHED_HORIZONTAL_FLIGHT" in e for e in c9_errs)
    assert any("STATIC_PEN_UNITS_NO_WANDER" in e for e in c9_errs)

    # Fix all five antipatterns
    (root / "game" / "src" / "Client" / "VoxelCharAnimator.luau").write_text(
        'local KeyframeRigPlayer = require(script.Parent.KeyframeRigPlayer)\n'
        'local function resolveClip(state)\n'
        '    if state == "train_lift" then\n'
        '        return "R15_WeightCurl", 1.15\n'
        '    end\n'
        'end\n',
        encoding="utf-8",
    )
    (root / "game" / "src" / "Client" / "FlyClient.client.luau").write_text(
        'local function stepPenWander()\n'
        '    local pu = workspace:FindFirstChild("PenUnits")\n'
        '    model:PivotTo(CFrame.new(nextPos) * rotCF)\n'
        'end\n'
        'local function enterFlightStage()\n'
        '    local function placePairAtY(curY)\n'
        '        local pitchRad = math.rad(52)\n'
        '        local flightCF = CFrame.Angles(0, math.pi, steerBank) * CFrame.Angles(pitchRad, 0, 0)\n'
        '        hrp.CFrame = CFrame.new(0, curY, 16) * flightCF\n'
        '    end\n'
        'end\n'
        'local function stepPartner(dt)\n'
        '    local step = math.min(horizDist, followSpeed * dt)\n'
        '    local moved = curPos + delta.Unit * step\n'
        '    local rotCF = curRot:Lerp(targetRot, math.clamp(dt * 14.0, 0, 1))\n'
        '    hubPartnerModel:PivotTo(CFrame.new(moved) * rotCF)\n'
        'end\n',
        encoding="utf-8",
    )
    res_clean = eda.audit_game_escaped_defects(root)
    assert res_clean["checks"]["runtime_anim_and_loop_antipatterns"]["ok"] is True
    assert res_clean["checks"]["runtime_anim_and_loop_antipatterns"]["errors"] == []
