"""2027 Roblox API deadline audit (O1): static Luau gate for the three
deprecations tracked in SCOPE.md - GetProductInfoAsync ProductId (2027-01-21),
client cross-player PlayerOwnsBundleAsync (2027-01-15), and client
Character:Destroy under RejectCharacterDeletions (2027-01-12).
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "roblox_deadline_audit.py"
sys.path.insert(0, str(ROOT / "scripts"))

import roblox_deadline_audit as rda

SERVER = "src/server/Store.luau"
CLIENT = "src/client/Shop.client.luau"


def rules(findings):
    return [f["rule"] for f in findings]


def test_direct_get_product_info_product_id_flagged():
    dot = "local pid = MarketplaceService:GetProductInfoAsync(123).ProductId\n"
    findings = rda.audit_source(SERVER, dot)
    assert rules(findings) == ["GET_PRODUCT_INFO_PRODUCT_ID"]
    assert findings[0]["deadline"] == "2027-01-21"
    assert findings[0]["severity"] == "error"
    assert findings[0]["line"] == 1
    assert findings[0]["file"] == SERVER

    bracket = 'local pid = MarketplaceService:GetProductInfoAsync(123)["ProductId"]\n'
    assert rules(rda.audit_source(SERVER, bracket)) == ["GET_PRODUCT_INFO_PRODUCT_ID"]

    non_async = "local pid = MarketplaceService:GetProductInfo(123).ProductId\n"
    assert rules(rda.audit_source(SERVER, non_async)) == ["GET_PRODUCT_INFO_PRODUCT_ID"]


def test_pcall_bound_variable_product_id_flagged():
    src = (
        "local ok, info = pcall(function() return MarketplaceService:GetProductInfoAsync(123) end)\n"
        "print(info.ProductId)\n"
        'print(info["ProductId"])\n'
    )
    findings = rda.audit_source(SERVER, src)
    assert rules(findings) == ["GET_PRODUCT_INFO_PRODUCT_ID", "GET_PRODUCT_INFO_PRODUCT_ID"]
    assert [f["line"] for f in findings] == [2, 3]

    direct_bound = (
        "local info = MarketplaceService:GetProductInfoAsync(123)\n"
        "print(info.ProductId)\n"
    )
    assert rules(rda.audit_source(SERVER, direct_bound)) == ["GET_PRODUCT_INFO_PRODUCT_ID"]

    reassigned = direct_bound + "info = {}\nprint(info.ProductId)\n"
    assert [f["line"] for f in rda.audit_source(SERVER, reassigned)] == [2]


def test_price_only_and_process_receipt_pass():
    src = (
        "local info = MarketplaceService:GetProductInfoAsync(123)\n"
        "print(info.PriceInRobux)\n"
        "local function ProcessReceipt(receiptInfo)\n"
        "    return receiptInfo.ProductId\n"
        "end\n"
        "MarketplaceService.ProcessReceipt = function(info)\n"
        "    return info.ProductId\n"
        "end\n"
    )
    assert rda.audit_source(SERVER, src) == []


def test_client_cross_player_bundle_check():
    flagged = "MarketplaceService:PlayerOwnsBundleAsync(otherPlayer, 7)\n"
    findings = rda.audit_source(CLIENT, flagged)
    assert rules(findings) == ["CLIENT_CROSS_PLAYER_BUNDLE_CHECK"]
    assert findings[0]["deadline"] == "2027-01-15"

    clean_forms = [
        "MarketplaceService:PlayerOwnsBundleAsync(Players.LocalPlayer, 7)\n",
        "local LocalPlayer = Players.LocalPlayer\n"
        "MarketplaceService:PlayerOwnsBundleAsync(LocalPlayer, 7)\n",
        "local me = Players.LocalPlayer\n"
        "MarketplaceService:PlayerOwnsBundleAsync(me, 7)\n",
        "MarketplaceService:PlayerOwnsBundleAsync(localPlayer, 7)\n",
    ]
    for src in clean_forms:
        assert rda.audit_source(CLIENT, src) == [], src

    assert rda.audit_source(SERVER, flagged) == []


def test_client_character_destroy():
    flagged_forms = [
        "player.Character:Destroy()\n",
        "local c = player.Character\nc:Destroy()\n",
        "player.CharacterAdded:Connect(function(c)\n    c:Destroy()\nend)\n",
        'player.Character:FindFirstChild("Humanoid"):Destroy()\n',
    ]
    for src in flagged_forms:
        findings = rda.audit_source(CLIENT, src)
        assert rules(findings) == ["CLIENT_CHARACTER_DESTROY"], src
        assert findings[0]["deadline"] == "2027-01-12"

    clean_forms = [
        (SERVER, "character:Destroy()\n"),
        (CLIENT, "local c = player.Character:Clone()\nc:Destroy()\n"),
        (CLIENT, "popup:Destroy()\n"),
    ]
    for rel, src in clean_forms:
        assert rda.audit_source(rel, src) == [], src


def test_comments_and_strings_ignored():
    src = (
        "-- player.Character:Destroy()\n"
        'local a = "player.Character:Destroy()"\n'
        "--[[\ninfo.ProductId\nplayer.Character:Destroy()\n]]\n"
        "local b = 'PlayerOwnsBundleAsync(otherPlayer, 7)'\n"
        'local c = "MarketplaceService:GetProductInfoAsync(1).ProductId"\n'
    )
    assert rda.audit_source(CLIENT, src) == []


def test_cli_multi_game_aggregates_and_exit_codes(tmp_path):
    clean = tmp_path / "clean"
    (clean / "src/server").mkdir(parents=True)
    (clean / "src/server/Ok.luau").write_text("print(1)\n", encoding="utf-8")
    bad = tmp_path / "bad"
    (bad / "src/client").mkdir(parents=True)
    (bad / "src/client/Main.client.luau").write_text(
        "player.Character:Destroy()\n", encoding="utf-8")

    out = subprocess.run(
        [sys.executable, str(SCRIPT), "audit", "--game-root", str(clean),
         "--game-root", str(bad), "--json"],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 1, out.stdout + out.stderr
    report = json.loads(out.stdout)
    assert report["ok"] is False
    assert report["error_count"] >= 1
    assert report["total_files"] >= 2
    assert len(report["games"]) == 2
    assert report["errors"]
    assert report["findings"][0]["rule"] == "CLIENT_CHARACTER_DESTROY"

    out = subprocess.run(
        [sys.executable, str(SCRIPT), "audit", "--game-root", str(clean), "--json"],
        capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stdout + out.stderr
    assert json.loads(out.stdout)["error_count"] == 0

    missing = subprocess.run(
        [sys.executable, str(SCRIPT), "audit", "--game-root", str(tmp_path / "nope"), "--json"],
        capture_output=True, text=True, timeout=60)
    assert missing.returncode == 2


def test_active_game_roots_expands_user(tmp_path):
    games = tmp_path / "games.json"
    games.write_text(json.dumps({
        "on": {"active": True, "dir": "~/some-game-checkout"},
        "off": {"active": False, "dir": "~/parked-game"},
    }), encoding="utf-8")
    assert rda.active_game_roots(games) == [Path.home() / "some-game-checkout"]


def test_missing_game_root_fails_closed(tmp_path):
    missing = tmp_path / "does-not-exist"
    report = rda.audit_game_root(missing)
    assert report["ok"] is False
    assert report["error_count"] == 1
    assert report["games"][0]["missing"] is True
    assert any("GAME_ROOT_MISSING" in err for err in report["errors"])


def test_smoke_real_active_games_clean():
    roots = [p for p in rda.active_game_roots(ROOT / "playbook" / "games.json") if p.is_dir()]
    if not roots:
        pytest.skip("no active game checkouts on disk")
    report = rda.audit_roots(roots)
    assert report["error_count"] == 0, report["errors"][:5]