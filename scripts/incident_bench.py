#!/usr/bin/env python3
"""Open-Ro Frozen Escaped-Defect Incident-Replay Benchmark.

Verifies a SHA-256 frozen corpus of sanitized historical escaped defects
(paired `bad.luau` vs `good.luau`) against the real static/safety gates:
  - `scripts/server_safety_audit.py`
  - `scripts/escaped_defect_audit.py`
  - `scripts/ui_readability_check.py`

Usage:
  python3 scripts/incident_bench.py --json
  python3 scripts/incident_bench.py --verify-manifest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent

GATE_COMMANDS = {
    "server_safety_audit": lambda game_root: [
        sys.executable,
        str(SCRIPTS_DIR / "server_safety_audit.py"),
        "audit",
        "--game-root",
        str(game_root),
        "--json",
    ],
    "escaped_defect_audit": lambda game_root: [
        sys.executable,
        str(SCRIPTS_DIR / "escaped_defect_audit.py"),
        "audit",
        "--game-root",
        str(game_root),
        "--json",
    ],
    "ui_readability_check": lambda game_root: [
        sys.executable,
        str(SCRIPTS_DIR / "ui_readability_check.py"),
        "--root",
        str(game_root),
        "--phone-scale",
        "0.65",
        "--floor",
        "11",
        "--json",
    ],
}

# Frozen sanitized historical escaped-defect corpus (>= 8 paired bad/good Luau fixtures).
CORPUS: tuple[dict[str, Any], ...] = (
    {
        "id": "client_sent_reward_amount",
        "gate": "server_safety_audit",
        "expected_codes": ["CLIENT_AMOUNT"],
        "rel_path": "src/Server/RewardHandler.server.luau",
        "description": "RemoteEvent trusts client-supplied coin reward amount without server lookup.",
        "extra_files": {},
        "bad": (
            'local ReplicatedStorage = game:GetService("ReplicatedStorage")\n'
            'local GrantReward = ReplicatedStorage:WaitForChild("GrantReward")\n'
            "local profiles = {}\n\n"
            "GrantReward.OnServerEvent:Connect(function(player, payload)\n"
            "    local data = profiles[player]\n"
            "    if data then\n"
            "        data.coins += payload.amount\n"
            "    end\n"
            "end)\n"
        ),
        "good": (
            'local ReplicatedStorage = game:GetService("ReplicatedStorage")\n'
            'local GrantReward = ReplicatedStorage:WaitForChild("GrantReward")\n'
            "local profiles = {}\n"
            "local QUEST_REWARDS = { daily_clear = 50, boss_clear = 200 }\n\n"
            "GrantReward.OnServerEvent:Connect(function(player, payload)\n"
            "    local data = profiles[player]\n"
            "    local reward = QUEST_REWARDS[payload.questId] or 0\n"
            "    if data and reward > 0 then\n"
            "        data.coins += reward\n"
            "    end\n"
            "end)\n"
        ),
    },
    {
        "id": "game_pass_free_trial_saved",
        "gate": "server_safety_audit",
        "expected_codes": ["PASS_OWNERSHIP"],
        "rel_path": "src/Server/GamePassHandler.server.luau",
        "description": "PromptGamePassPurchaseFinished saves permanent ownership without checking GetPassOwnershipAsync().Owned.",
        "extra_files": {},
        "bad": (
            'local MarketplaceService = game:GetService("MarketplaceService")\n'
            "local profiles = {}\n\n"
            "MarketplaceService.PromptGamePassPurchaseFinished:Connect(function(player, passId, wasPurchased)\n"
            "    if wasPurchased and profiles[player] then\n"
            "        profiles[player].ownedGamePasses[passId] = true\n"
            "    end\n"
            "end)\n"
        ),
        "good": (
            'local MarketplaceService = game:GetService("MarketplaceService")\n'
            "local profiles = {}\n\n"
            "MarketplaceService.PromptGamePassPurchaseFinished:Connect(function(player, passId, wasPurchased)\n"
            "    if not wasPurchased then\n"
            "        return\n"
            "    end\n"
            "    local ok, info = pcall(function()\n"
            "        return MarketplaceService:GetPassOwnershipAsync(player, passId)\n"
            "    end)\n"
            "    if ok and info and info.Owned and profiles[player] then\n"
            "        profiles[player].ownedGamePasses[passId] = true\n"
            "    end\n"
            "end)\n"
        ),
    },
    {
        "id": "dev_product_early_grant",
        "gate": "server_safety_audit",
        "expected_codes": ["EARLY_GRANT"],
        "rel_path": "src/Server/ReceiptHandler.server.luau",
        "description": "ProcessReceipt returns PurchaseGranted before a checked DataStore save.",
        "extra_files": {},
        "bad": (
            'local MarketplaceService = game:GetService("MarketplaceService")\n'
            "local profiles = {}\n\n"
            "MarketplaceService.ProcessReceipt = function(receipt)\n"
            "    local data = profiles[receipt.PlayerId]\n"
            "    if data then\n"
            "        data.gems += 100\n"
            "    end\n"
            "    return Enum.ProductPurchaseDecision.PurchaseGranted\n"
            "end\n"
        ),
        "good": (
            'local DataStoreService = game:GetService("DataStoreService")\n'
            'local MarketplaceService = game:GetService("MarketplaceService")\n'
            'local store = DataStoreService:GetDataStore("PlayerReceipts")\n'
            "local profiles = {}\n\n"
            "MarketplaceService.ProcessReceipt = function(receipt)\n"
            "    local ok = pcall(function()\n"
            '        store:UpdateAsync("player_" .. tostring(receipt.PlayerId), function(state)\n'
            "            state = state or { gems = 0, receipts = {} }\n"
            "            if not state.receipts[receipt.PurchaseId] then\n"
            "                state.gems += 100\n"
            "                state.receipts[receipt.PurchaseId] = true\n"
            "            end\n"
            "            return state\n"
            "        end)\n"
            "    end)\n"
            "    if not ok then\n"
            "        return Enum.ProductPurchaseDecision.NotProcessedYet\n"
            "    end\n"
            "    if profiles[receipt.PlayerId] then\n"
            "        profiles[receipt.PlayerId].gems += 100\n"
            "    end\n"
            "    return Enum.ProductPurchaseDecision.PurchaseGranted\n"
            "end\n"
        ),
    },
    {
        "id": "unprotected_datastore_setasync",
        "gate": "server_safety_audit",
        "expected_codes": ["UNSAFE_WRITE"],
        "rel_path": "src/Server/SaveService.server.luau",
        "description": "Direct store:SetAsync without pcall/xpcall protection.",
        "extra_files": {},
        "bad": (
            'local DataStoreService = game:GetService("DataStoreService")\n'
            'local store = DataStoreService:GetDataStore("PlayerProfiles")\n\n'
            "local function saveProfile(userId, payload)\n"
            '    store:SetAsync("u_" .. tostring(userId), payload)\n'
            "end\n\n"
            "saveProfile(1001, { coins = 10 })\n"
        ),
        "good": (
            'local DataStoreService = game:GetService("DataStoreService")\n'
            'local store = DataStoreService:GetDataStore("PlayerProfiles")\n\n'
            "local function saveProfile(userId, payload)\n"
            "    local ok, err = pcall(function()\n"
            '        store:SetAsync("u_" .. tostring(userId), payload)\n'
            "    end)\n"
            "    return ok, err\n"
            "end\n\n"
            "saveProfile(1001, { coins = 10 })\n"
        ),
    },
    {
        "id": "conflicting_heartbeat_motor6d_and_double_damp",
        "gate": "escaped_defect_audit",
        "expected_codes": ["CONFLICTING_HEARTBEAT_MOTOR6D", "DOUBLE_DAMPED_FOLLOWER"],
        "rel_path": "src/Client/PartnerFollow.client.luau",
        "description": "Heartbeat overrides Motor6D.Transform alongside KeyframeRigPlayer and double-damps follower CFrame.",
        "extra_files": {
            "src/Client/KeyframeRigPlayer.luau": "local KeyframeRigPlayer = {}\nreturn KeyframeRigPlayer\n",
        },
        "bad": (
            'local RunService = game:GetService("RunService")\n'
            "local KeyframeRigPlayer = require(script.Parent.KeyframeRigPlayer)\n\n"
            "local function playLiftPose(shoulder)\n"
            "    shoulder.Transform = CFrame.Angles(1.1, 0, 0)\n"
            "    RunService.Heartbeat:Wait()\n"
            "end\n\n"
            "local function stepFollower(model, curCF, desiredCF, horizDist, followSpeed, dt)\n"
            "    local step = math.min(horizDist, followSpeed * dt)\n"
            "    if step > 0 then\n"
            "        model:PivotTo(curCF:Lerp(desiredCF, math.clamp(dt * 12.0, 0, 1)))\n"
            "    end\n"
            "end\n"
        ),
        "good": (
            "local KeyframeRigPlayer = require(script.Parent.KeyframeRigPlayer)\n\n"
            "local function playLiftPose(char)\n"
            '    KeyframeRigPlayer.setAction(char, "R15_WeightCurl")\n'
            "end\n\n"
            "local function stepFollower(model, curPos, delta, curRot, targetRot, horizDist, followSpeed, dt)\n"
            "    local step = math.min(horizDist, followSpeed * dt)\n"
            "    local moved = curPos + delta.Unit * step\n"
            "    local rotCF = curRot:Lerp(targetRot, math.clamp(dt * 14.0, 0, 1))\n"
            "    model:PivotTo(CFrame.new(moved) * rotCF)\n"
            "end\n"
        ),
    },
    {
        "id": "unpitched_flight_missing_platformstand",
        "gate": "escaped_defect_audit",
        "expected_codes": ["UNPITCHED_HORIZONTAL_FLIGHT"],
        "rel_path": "src/Client/FlightController.client.luau",
        "description": "Custom flight omits Humanoid.PlatformStand = true and orients riders horizontally without skyward X pitch.",
        "extra_files": {},
        "bad": (
            "local function startFlight()\n"
            "    return true\n"
            "end\n\n"
            "local function enterFlightStage(hrp, steerBank)\n"
            "    local function placePairAtY(curY)\n"
            "        local bankCF = CFrame.Angles(0, math.pi, steerBank)\n"
            "        hrp.CFrame = CFrame.new(0, curY, 16) * bankCF\n"
            "    end\n"
            "    placePairAtY(24)\n"
            "end\n"
        ),
        "good": (
            "local function startFlight(humanoid)\n"
            "    humanoid.PlatformStand = true\n"
            "    return true\n"
            "end\n\n"
            "local function enterFlightStage(hrp, steerBank)\n"
            "    local function placePairAtY(curY)\n"
            "        local pitchRad = math.rad(52)\n"
            "        local flightCF = CFrame.Angles(0, math.pi, steerBank) * CFrame.Angles(pitchRad, 0, 0)\n"
            "        hrp.CFrame = CFrame.new(0, curY, 16) * flightCF\n"
            "    end\n"
            "    placePairAtY(24)\n"
            "end\n"
        ),
    },
    {
        "id": "static_pen_units_no_wander",
        "gate": "escaped_defect_audit",
        "expected_codes": ["STATIC_PEN_UNITS_NO_WANDER"],
        "rel_path": "src/Server/PenManager.server.luau",
        "description": "Spawns PenUnits folder with zero client/server PivotTo wander loop.",
        "extra_files": {},
        "bad": (
            "local function ensurePenFolder()\n"
            '    local folder = Instance.new("Folder")\n'
            '    folder.Name = "PenUnits"\n'
            "    folder.Parent = workspace\n"
            "    return folder\n"
            "end\n"
        ),
        "good": (
            "local function ensurePenFolder()\n"
            '    local folder = Instance.new("Folder")\n'
            '    folder.Name = "PenUnits"\n'
            "    folder.Parent = workspace\n"
            "    return folder\n"
            "end\n\n"
            "local function stepPenWander(unitModel, nextPos, rotCF)\n"
            '    local folder = workspace:FindFirstChild("PenUnits")\n'
            "    if folder and unitModel then\n"
            "        unitModel:PivotTo(CFrame.new(nextPos) * rotCF)\n"
            "    end\n"
            "end\n"
        ),
    },
    {
        "id": "phone_text_under_11pt_floor",
        "gate": "ui_readability_check",
        "expected_codes": ["BELOW_PHONE_TEXT_FLOOR"],
        "rel_path": "src/UI/ShopCard.luau",
        "description": "TextSize = 12 draws at 7.8pt under 0.65 phone UI scale (below 11pt floor).",
        "extra_files": {},
        "bad": (
            "local function makeCardLabel(parent)\n"
            '    local lbl = Instance.new("TextLabel")\n'
            "    lbl.TextSize = 12\n"
            '    lbl.Text = "Buy Pack"\n'
            "    lbl.Parent = parent\n"
            "    return lbl\n"
            "end\n"
        ),
        "good": (
            "local function makeCardLabel(parent)\n"
            '    local lbl = Instance.new("TextLabel")\n'
            "    lbl.TextSize = 18\n"
            '    lbl.Text = "Buy Pack"\n'
            "    lbl.Parent = parent\n"
            "    return lbl\n"
            "end\n"
        ),
    },
    {
        "id": "nil_text_and_single_sided_billboard",
        "gate": "escaped_defect_audit",
        "expected_codes": ["NIL_TEXT_ASSIGN", "SINGLE_SIDED_PLAZA_BILLBOARD"],
        "rel_path": "src/Server/WeatherBoard.server.luau",
        "description": "Assigns .Text = nil and renders single-sided plaza SurfaceGui without NormalId.Back.",
        "extra_files": {},
        "bad": (
            "local function buildWeatherPortal(part, label)\n"
            '    local gui = Instance.new("SurfaceGui")\n'
            "    gui.Face = Enum.NormalId.Front\n"
            "    gui.Parent = part\n"
            "    label.Text = nil\n"
            "end\n"
        ),
        "good": (
            "local function buildWeatherPortal(part, label, statusText)\n"
            '    local frontGui = Instance.new("SurfaceGui")\n'
            "    frontGui.Face = Enum.NormalId.Front\n"
            "    frontGui.Parent = part\n"
            '    local backGui = Instance.new("SurfaceGui")\n'
            "    backGui.Face = Enum.NormalId.Back\n"
            "    backGui.Parent = part\n"
            '    label.Text = tostring(statusText or "")\n'
            "end\n"
        ),
    },
    {
        "id": "topbar_overlap_and_modal_click_bleed",
        "gate": "escaped_defect_audit",
        "expected_codes": ["TOPBAR_CLICK_TRAP", "MODAL_CLICK_BLEED"],
        "rel_path": "src/Client/HudOverlay.client.luau",
        "description": "Top-right MuteBtn inside CoreGui TopBar strip (Y < 46) and modal overlay with Active = false.",
        "extra_files": {},
        "bad": (
            'local MuteBtn = Instance.new("TextButton")\n'
            "MuteBtn.Position = UDim2.new(1, -14, 0, 12)\n"
            'local ModalOverlay = Instance.new("Frame")\n'
            "ModalOverlay.Active = false\n"
        ),
        "good": (
            'local MuteBtn = Instance.new("TextButton")\n'
            "MuteBtn.Position = UDim2.new(1, -14, 0, 74)\n"
            'local ModalOverlay = Instance.new("Frame")\n'
            "ModalOverlay.Active = true\n"
        ),
    },
)

# Frozen manifest pinned to prevent silent corpus dilution or reward hacking.
# proposed(antigravity, 2026-12-17): SHA-256 verify frozen incident corpus before scoring.
FROZEN_MANIFEST: dict[str, Any] = {
    "schema": 1,
    "corpus_sha256": "082fcc762f2febebf0b2de3dc1f89d6194b4e2a75325f2754fde03b1027e16d6",
    "cases": {
        "client_sent_reward_amount": {
            "gate": "server_safety_audit",
            "rel_path": "src/Server/RewardHandler.server.luau",
            "expected_codes": ["CLIENT_AMOUNT"],
            "bad_sha256": "c0b4ca6726f9306a42c2eb165327f9125adfaa46e8809f2ae31e423bc6cbe0c5",
            "good_sha256": "cfed890067cbd39652db18bcc9c954f894cf83ea19428b9a154ef7c6678f67cf",
            "extra_sha256": {},
        },
        "game_pass_free_trial_saved": {
            "gate": "server_safety_audit",
            "rel_path": "src/Server/GamePassHandler.server.luau",
            "expected_codes": ["PASS_OWNERSHIP"],
            "bad_sha256": "51c5d9012d836de03c58987fe19aed5a2a91d4b2829fc9a70e855a279cef540a",
            "good_sha256": "993eb87e8db9816a97e4c062992c50bd6e53b656e85a7989e4fb9e40bb1c0ca5",
            "extra_sha256": {},
        },
        "dev_product_early_grant": {
            "gate": "server_safety_audit",
            "rel_path": "src/Server/ReceiptHandler.server.luau",
            "expected_codes": ["EARLY_GRANT"],
            "bad_sha256": "d44224ae9a89d864d29438c4163a98e0bc73f42bc20a261bfc7c29eeb111b401",
            "good_sha256": "d94912dfc12f899b03dbb6639f0e78315853f2dcbe6567f4ee6802b7551aab2f",
            "extra_sha256": {},
        },
        "unprotected_datastore_setasync": {
            "gate": "server_safety_audit",
            "rel_path": "src/Server/SaveService.server.luau",
            "expected_codes": ["UNSAFE_WRITE"],
            "bad_sha256": "a5242e9b55b02efd84455035d90101030451d6dbf9c527f7e987ff72713834f0",
            "good_sha256": "edeccef53396f58f6b69c48aff15271272a0acb100352cac8f2ffa2b2959fdd9",
            "extra_sha256": {},
        },
        "conflicting_heartbeat_motor6d_and_double_damp": {
            "gate": "escaped_defect_audit",
            "rel_path": "src/Client/PartnerFollow.client.luau",
            "expected_codes": ["CONFLICTING_HEARTBEAT_MOTOR6D", "DOUBLE_DAMPED_FOLLOWER"],
            "bad_sha256": "3fd62816b61a2dff199c3a6fbc3dd67c7ffd7895ba1e60384b5921b9aa8626d1",
            "good_sha256": "681b43d29774ee754c28acbdc523a262796eaed72c102c69d5aafbaf483ad4d7",
            "extra_sha256": {
                "src/Client/KeyframeRigPlayer.luau": "1bad88c95bcc2a85a52e38da1c693e79c4bcbab0da88c49a3c67ce2b22724e0e",
            },
        },
        "unpitched_flight_missing_platformstand": {
            "gate": "escaped_defect_audit",
            "rel_path": "src/Client/FlightController.client.luau",
            "expected_codes": ["UNPITCHED_HORIZONTAL_FLIGHT"],
            "bad_sha256": "90b6b36ebfed258640aa57eb474377783a874f97f8df90dca9749c0a73e3b8cc",
            "good_sha256": "af01700220778c8d63acaf5a1dc961e5e4625272503c0ce67b2d71269f1a8bce",
            "extra_sha256": {},
        },
        "static_pen_units_no_wander": {
            "gate": "escaped_defect_audit",
            "rel_path": "src/Server/PenManager.server.luau",
            "expected_codes": ["STATIC_PEN_UNITS_NO_WANDER"],
            "bad_sha256": "66a6168f8e51b07c8387620410b4aa336b7c0d7b9ea03bb3f7b61cd7c497b40d",
            "good_sha256": "73ac34c5c852792e4c7ac3fb23500dde5ff42b8848af5e42ecbb49cd24fbabed",
            "extra_sha256": {},
        },
        "phone_text_under_11pt_floor": {
            "gate": "ui_readability_check",
            "rel_path": "src/UI/ShopCard.luau",
            "expected_codes": ["BELOW_PHONE_TEXT_FLOOR"],
            "bad_sha256": "335439c13fac66eb6be9b9837bdbb7a525024ac3621fe80525dce53bc1f53c54",
            "good_sha256": "8e4bf897d04c712a36704d419506aba987c6abea79e4649fff3c550236ce276c",
            "extra_sha256": {},
        },
        "nil_text_and_single_sided_billboard": {
            "gate": "escaped_defect_audit",
            "rel_path": "src/Server/WeatherBoard.server.luau",
            "expected_codes": ["NIL_TEXT_ASSIGN", "SINGLE_SIDED_PLAZA_BILLBOARD"],
            "bad_sha256": "2905b5591c91e0b863fc1897b55a4321ca87a2fe948a27cd040725212455a171",
            "good_sha256": "02ef4e81882044b3371eeea3cab5f4f1be596faf38912189f47399b9178090e7",
            "extra_sha256": {},
        },
        "topbar_overlap_and_modal_click_bleed": {
            "gate": "escaped_defect_audit",
            "rel_path": "src/Client/HudOverlay.client.luau",
            "expected_codes": ["TOPBAR_CLICK_TRAP", "MODAL_CLICK_BLEED"],
            "bad_sha256": "c03dec1019891359b1559e6c738f462ac50a2f2648fbe56c3fdfaf2153176c8a",
            "good_sha256": "652a22460cba47832488eafe7de40f227a9cb74d35a2162e697ed7e3e7e7f414",
            "extra_sha256": {},
        },
    },
}


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_manifest(corpus: tuple[dict[str, Any], ...] | list[dict[str, Any]] = CORPUS) -> dict[str, Any]:
    """Compute deterministic SHA-256 manifest over every case in `corpus`."""
    cases: dict[str, dict[str, Any]] = {}
    for case in corpus:
        extra_hashes = {k: _sha256_text(v) for k, v in sorted(case.get("extra_files", {}).items())}
        cases[case["id"]] = {
            "gate": case["gate"],
            "rel_path": case["rel_path"],
            "expected_codes": list(case["expected_codes"]),
            "bad_sha256": _sha256_text(case["bad"]),
            "good_sha256": _sha256_text(case["good"]),
            "extra_sha256": extra_hashes,
        }
    canonical = json.dumps(cases, sort_keys=True, separators=(",", ":"))
    return {"schema": 1, "corpus_sha256": _sha256_text(canonical), "cases": cases}


def verify_manifest(
    corpus: tuple[dict[str, Any], ...] | list[dict[str, Any]] = CORPUS,
    manifest: dict[str, Any] = FROZEN_MANIFEST,
) -> dict[str, Any]:
    """Verify live corpus against the frozen SHA-256 manifest."""
    computed = compute_manifest(corpus)
    problems: list[str] = []
    if len(corpus) < 8:
        problems.append(f"corpus has only {len(corpus)} incidents (require >= 8)")
    if computed["corpus_sha256"] != manifest.get("corpus_sha256"):
        problems.append(
            f"corpus_sha256 mismatch: expected {manifest.get('corpus_sha256')}, got {computed['corpus_sha256']}"
        )
    expected_cases = manifest.get("cases", {})
    for cid, cdata in computed["cases"].items():
        if cid not in expected_cases:
            problems.append(f"unregistered incident {cid!r} not in frozen manifest")
        elif cdata != expected_cases[cid]:
            problems.append(f"incident {cid!r} hash/metadata differs from frozen manifest")
    for cid in expected_cases:
        if cid not in computed["cases"]:
            problems.append(f"frozen incident {cid!r} missing from corpus")
    return {
        "ok": len(problems) == 0,
        "corpus_sha256": computed["corpus_sha256"],
        "expected_sha256": manifest.get("corpus_sha256"),
        "case_count": len(corpus),
        "problems": problems,
    }


def _materialize_case(root: Path, case: dict[str, Any], variant: str) -> None:
    """Write one case (`bad` or `good`) and any extra supporting files into `root`."""
    target = root / case["rel_path"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(case[variant], encoding="utf-8")
    for rel, content in case.get("extra_files", {}).items():
        extra = root / rel
        extra.parent.mkdir(parents=True, exist_ok=True)
        extra.write_text(content, encoding="utf-8")


def _run_gate(gate: str, game_root: Path) -> dict[str, Any]:
    """Invoke the real audit script CLI with --json and normalize detected error codes."""
    cmd = GATE_COMMANDS[gate](game_root)
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "codes": [],
            "errors": [f"invalid JSON from {gate}: {exc}; stderr={proc.stderr.strip()[:200]}"],
            "exit_code": proc.returncode,
        }

    codes: list[str] = []
    if gate == "server_safety_audit":
        codes = [str(f.get("code", "")) for f in payload.get("findings", []) if f.get("code")]
        errors = list(payload.get("errors", []))
    elif gate == "escaped_defect_audit":
        errors = list(payload.get("errors", []))
        for err in errors:
            code = str(err).split(":", 1)[0].strip()
            if code:
                codes.append(code)
    elif gate == "ui_readability_check":
        errors = list(payload.get("problems", []))
        if payload.get("below_floor_count", 0) > 0:
            codes.append("BELOW_PHONE_TEXT_FLOOR")
    else:
        errors = list(payload.get("errors", []))

    return {
        "ok": bool(payload.get("ok")) and proc.returncode == 0,
        "codes": list(dict.fromkeys(codes)),
        "errors": errors,
        "exit_code": proc.returncode,
    }


def run_benchmark(
    corpus: tuple[dict[str, Any], ...] | list[dict[str, Any]] = CORPUS,
    manifest: dict[str, Any] = FROZEN_MANIFEST,
) -> dict[str, Any]:
    """Verify frozen manifest and replay all paired bad/good incidents against real gates."""
    manifest_res = verify_manifest(corpus, manifest)
    if not manifest_res["ok"]:
        return {
            "ok": False,
            "manifest_ok": False,
            "corpus_sha256": manifest_res["corpus_sha256"],
            "total_incidents": len(corpus),
            "caught": 0,
            "missed": len(corpus),
            "false_positives": 0,
            "catch_rate": 0.0,
            "false_positive_rate": 0.0,
            "per_gate": {},
            "cases": [],
            "errors": manifest_res["problems"],
            "error_count": len(manifest_res["problems"]),
        }

    per_gate: dict[str, dict[str, Any]] = {}
    case_results: list[dict[str, Any]] = []
    errors: list[str] = []
    caught = 0
    missed = 0
    false_positives = 0

    for case in corpus:
        cid = case["id"]
        gate = case["gate"]
        expected = set(case["expected_codes"])
        gstat = per_gate.setdefault(
            gate,
            {"total": 0, "caught": 0, "missed": 0, "false_positives": 0},
        )
        gstat["total"] += 1

        with tempfile.TemporaryDirectory(prefix=f"inc-{cid}-bad-") as td_bad:
            _materialize_case(Path(td_bad), case, "bad")
            bad_res = _run_gate(gate, Path(td_bad))

        with tempfile.TemporaryDirectory(prefix=f"inc-{cid}-good-") as td_good:
            _materialize_case(Path(td_good), case, "good")
            good_res = _run_gate(gate, Path(td_good))

        missing_codes = sorted(expected - set(bad_res["codes"]))
        bad_caught = (not bad_res["ok"]) and not missing_codes
        good_fp = (not good_res["ok"]) or bool(good_res["errors"])

        if bad_caught:
            caught += 1
            gstat["caught"] += 1
        else:
            missed += 1
            gstat["missed"] += 1
            errors.append(
                f"MISSED {cid} ({gate}): expected {sorted(expected)}, got codes={bad_res['codes']} ok={bad_res['ok']}"
            )

        if good_fp:
            false_positives += 1
            gstat["false_positives"] += 1
            errors.append(
                f"FALSE_POSITIVE {cid} ({gate}): clean fixture failed with errors={good_res['errors']}"
            )

        case_results.append(
            {
                "id": cid,
                "gate": gate,
                "expected_codes": sorted(expected),
                "bad_caught": bad_caught,
                "bad_codes": bad_res["codes"],
                "good_clean": not good_fp,
                "good_errors": good_res["errors"],
            }
        )

    total = len(corpus)
    for gstat in per_gate.values():
        gtot = gstat["total"] or 1
        gstat["catch_rate"] = round(gstat["caught"] / gtot, 4)
        gstat["false_positive_rate"] = round(gstat["false_positives"] / gtot, 4)

    catch_rate = round(caught / total, 4) if total else 0.0
    fp_rate = round(false_positives / total, 4) if total else 0.0
    ok = manifest_res["ok"] and missed == 0 and false_positives == 0

    return {
        "ok": ok,
        "manifest_ok": True,
        "corpus_sha256": manifest_res["corpus_sha256"],
        "total_incidents": total,
        "caught": caught,
        "missed": missed,
        "false_positives": false_positives,
        "catch_rate": catch_rate,
        "false_positive_rate": fp_rate,
        "per_gate": per_gate,
        "cases": case_results,
        "errors": errors,
        "error_count": len(errors),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="Emit structured JSON report.")
    ap.add_argument("--verify-manifest", action="store_true", help="Only verify the frozen SHA-256 corpus manifest.")
    args = ap.parse_args(argv)

    if args.verify_manifest:
        res = verify_manifest()
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"{'PASS' if res['ok'] else 'FAIL'} manifest ({res['case_count']} cases, sha256={res['corpus_sha256'][:12]})")
            for p in res["problems"]:
                print(f"  - {p}")
        return 0 if res["ok"] else 1

    report = run_benchmark()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        tag = "PASS" if report["ok"] else "FAIL"
        print(
            f"{tag} incident_bench: {report['caught']}/{report['total_incidents']} caught "
            f"(catch_rate={report['catch_rate']:.1%}, fp_rate={report['false_positive_rate']:.1%})"
        )
        for gate, gs in sorted(report["per_gate"].items()):
            print(f"  {gate}: caught {gs['caught']}/{gs['total']}, fp={gs['false_positives']}")
        for err in report["errors"]:
            print(f"  - {err}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
