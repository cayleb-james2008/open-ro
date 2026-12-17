"""Unit and CLI tests for scripts/game_quality_audit.py (11-pillar quality rubric)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "game_quality_audit.py"
sys.path.insert(0, str(ROOT / "scripts"))

import game_quality_audit as gqa


def _write(base: Path, rel: str, text: str) -> None:
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _build_strong_sample_game(root: Path) -> None:
    _write(
        root,
        "src/shared/Config/Worlds.luau",
        """
        --!strict
        export type WorldSpec = { id: string, recommendedPower: number }
        return {
            { id = "W-1", stage = 1, Stage = 1, recommendedPower = 100, Wave = 1 },
            { id = "FrostGauntlet", mode = "Gauntlet", CashOut = true, Boon = true, TowerFloor = 10 },
        }
        """,
    )
    _write(
        root,
        "src/shared/Config/Packs.luau",
        """
        --!strict
        return {
            winter = {
                Rarity = "Celestial", Secret = true, pity = 50, Pity = 50, HardPity = 100,
                WinterEvent = "Winter", Events = true, UpdateLog = true, Daily = true,
            },
        }
        """,
    )
    _write(
        root,
        "src/shared/Config/Progression.luau",
        """
        --!strict
        return {
            Rebirth = true, Evolution = true, Relic = true, SkillTree = true,
            Milestone = true, Index = true, Codex = true, Mutation = true,
            DailyQuest = true, Playtime = true, StarterPack = true, Raid = true, Draft = true,
            AutoAdvance = true, QuickRoll = true, InstantSkip = true,
        }
        """,
    )
    _write(
        root,
        "src/shared/net/Packets.luau",
        """
        --!strict
        local Packets = { StartGauntlet = "StartGauntlet" }
        return Packets
        """,
    )
    _write(
        root,
        "src/ui/components/TactileButton.luau",
        """
        local TweenService = game:GetService("TweenService")
        local function animate(btn)
            btn.MouseEnter:Connect(function() end)
            btn.MouseButton1Down:Connect(function() local s = 0.94 end)
            local tokens = {
                "playClick", "SoundService", "AnimatedCounter", "countUp", "StatBar", "TactileButton",
                "ScreenHelpers", "UIStroke", "UIGradient", "UICorner", "CardArt",
                "AssetIds", "reducedMotion", "BarFill", "getDefeatNextStep",
                "FixNow", "ProximityPrompt", "844", "390", "isPhone", "44",
                "minButton", "UIAspectRatioConstraint", "popIn", "fadeOut",
                "UIPadding", "UIListLayout", "ViewportSize",
            }
            return TweenInfo.new(0.18, Enum.EasingStyle.Back, Enum.EasingDirection.Out), tokens
        end
        return animate
        """,
    )
    _write(
        root,
        "src/ui/screens/HudAndReveals.luau",
        """
        local cues = {
            "FTUE", "first_win", "autoFight", "CutIn", "reveal", "Mythic",
            "Secret", "Celestial", "ParticleEmitter", "confetti", "RimGlow",
            "summon_mythic", "summon_secret", "fanfare", "shake", "hitstop",
            "CinematicCutIn", "AnimatedCounter",
        }
        return cues
        """,
    )
    _write(
        root,
        "src/client/WorldMotion.client.luau",
        """
        local RunService = game:GetService("RunService")
        local props = {
            "Animator", "WorldAtmosphere", "Snow", "flakes", "ParticleEmitter",
            "ZoneLandmarks", "ProximityPrompt", "SanctumBackdrop", "Lighting",
            "LandmarkMotion", "idle",
        }
        RunService.Heartbeat:Connect(function() local breathe = 1; local sway = 2; return props end)
        """,
    )
    _write(
        root,
        "src/server/GameService.server.luau",
        """
        local cfg = {
            "GameService", "DataService", "RemoteEvent", "Packets",
            "Away", "Offline", "CatchUp", "Daily", "Playtime",
            "PromoCode", "RedeemCode", "Codes", "AdminSurge", "WorldBoss",
            "OrderedDataStore", "LeaderboardService", "GetSortedAsync",
        }
        local function broadcastRare(remote)
            remote:FireAllClients({ Announcement = "Secret", RarePull = cfg })
        end
        return broadcastRare
        """,
    )
    _write(root, "tools/verify.sh", "#!/usr/bin/env bash\nselene src/ && luau-lsp analyze src/ && stylua --check src/\n")
    _write(root, "tools/studio_verify.py", "# overlap 844x390 asset_lock hygiene frame_floor_gate safe_publish_gate 44 tap\n")
    _write(root, "tests/test_ui_navigation.luau", "-- verify overlap at 844x390 mobile\n")


def _build_missing_social_and_counters_game(root: Path) -> None:
    """Fixture matching real gaps: has core loop/UI, but lacks Social Flex, Animated Counters & Press-Squash + ignores vendor dirs."""
    _build_strong_sample_game(root)
    # Remove social flex & animated counters & press-squash
    _write(
        root,
        "src/server/GameService.server.luau",
        """
        local cfg = { "GameService", "DataService", "RemoteEvent", "Away", "Daily", "PromoCode", "Codes" }
        return cfg
        """,
    )
    _write(
        root,
        "src/ui/components/TactileButton.luau",
        """
        local TweenService = game:GetService("TweenService")
        local function animate(btn)
            btn.MouseEnter:Connect(function() end)
            btn.MouseButton1Down:Connect(function() local s = 1.0 end)
            local tokens = {
                "playClick", "StatBar", "UIPadding", "UIListLayout", "UIStroke",
                "CardArt", "AssetIds", "844", "390", "44", "minButton", "popIn",
            }
            return TweenInfo.new(0.18, Enum.EasingStyle.Back, Enum.EasingDirection.Out), tokens
        end
        return animate
        """,
    )
    _write(
        root,
        "src/ui/screens/HudAndReveals.luau",
        """
        local cues = { "Mythic", "Secret", "reveal", "CutIn", "ParticleEmitter", "RimGlow", "summon_mythic", "fanfare" }
        return cues
        """,
    )
    # Put decoy matches inside ServerPackages/ and docs/ to prove they are IGNORED
    _write(root, "ServerPackages/ProfileStore.luau", "FireAllClients OrderedDataStore AnimatedCounter 0.94\n")
    _write(root, "docs/archive/old.luau", "FireAllClients LeaderboardService AnimatedCounter\n")


def test_audit_passes_all_11_pillars_and_9_checks_on_complete_game(tmp_path: Path) -> None:
    game_dir = tmp_path / "strong-game"
    _build_strong_sample_game(game_dir)

    report = gqa.audit_game(game_dir)
    assert report["ok"] is True, report["missing_signals"]
    assert report["pillar_count"] == 11
    assert report["check_count"] == 9
    assert report["checks_passed"] == 9
    assert report["pillars_passed"] == 11
    assert report["overall_score"] == 10.0
    assert report["missing_signals"] == []
    assert "src/ui/components/TactileButton.luau" in report["matched_files"]

    md = gqa.render_markdown(report)
    assert "11-Pillar Scorecard" in md
    assert "Weak Prompt -> Measurable Requirement Checks" in md


def test_audit_discriminates_missing_social_counters_squash_and_ignores_vendor_dirs(tmp_path: Path) -> None:
    game_dir = tmp_path / "partial-game"
    _build_missing_social_and_counters_game(game_dir)

    report = gqa.audit_game(game_dir)
    assert report["ok"] is False
    assert report["overall_score"] < 10.0
    # Ensure vendor files were never scanned
    assert not any("ServerPackages" in f or "docs/" in f for f in report["matched_files"])

    by_pillar = {p["id"]: p for p in report["pillars"]}
    by_check = {c["id"]: c for c in report["measurable_checks"]}

    assert by_pillar["social_viral_mechanics"]["score"] == 0.0
    assert by_pillar["social_viral_mechanics"]["passed"] is False
    assert by_check["exciting_rewards"]["passed"] is False
    assert any("animated_counters" in m for m in by_check["exciting_rewards"]["missing_signals"])
    assert by_check["satisfying_ui"]["passed"] is False
    assert any("press_compression" in m for m in by_check["satisfying_ui"]["missing_signals"])


def test_audit_flags_missing_signals_on_stub_game(tmp_path: Path) -> None:
    stub = tmp_path / "stub-game"
    _write(stub, "src/Main.server.luau", "print('hello world')\n")

    report = gqa.audit_game(stub)
    assert report["ok"] is False
    assert report["overall_score"] < 3.0
    assert len(report["missing_signals"]) >= 18
    assert "tests" in report["missing_dirs"]


def test_cli_json_and_md_out_and_min_score_gate(tmp_path: Path) -> None:
    game_dir = tmp_path / "cli-game"
    _build_strong_sample_game(game_dir)
    md_out = tmp_path / "out" / "scorecard.md"

    res = subprocess.run(
        [sys.executable, str(SCRIPT), "--game-root", str(game_dir), "--json", "--md-out", str(md_out), "--min-score", "8.0"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    payload = json.loads(res.stdout)
    assert payload["ok"] is True
    assert payload["overall_score"] >= 8.0
    assert len(payload["pillars"]) == 11
    assert len(payload["measurable_checks"]) == 9
    assert md_out.is_file() and "1. Gameplay Pacing" in md_out.read_text(encoding="utf-8")

    bad = subprocess.run(
        [sys.executable, str(SCRIPT), "--game-root", str(tmp_path / "missing"), "--json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert bad.returncode == 1
