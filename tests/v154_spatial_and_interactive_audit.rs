//! Open-Ro v1.54 Hardening Integration Tests (`F1` + `F2`):
//! - Planted-bug tests for all `spatial_audit` detectors (`SPATIAL_OVERHANG`, `SPATIAL_FLOATING`,
//!   `SPATIAL_OVERLAP`, `RIG_FAKE_PART_STACK`, `PROMPT_UNWIRED`, `SILENT_REQUIRE_SWALLOW`,
//!   `CLIENT_PROCESS_RECEIPT`) via both `spatial_audit` and `luau_check::analyze_place`.
//! - Real *Neon Dojo Shuriken Clash* project audit (when present on disk).
//! - Live `sandbox_playtest` tests proving:
//!   1. Clean ACX-compliant circular hub + R15 `CreateHumanoidModelFromDescription` + wired
//!      `ProximityPrompt` + interactive HUD buttons/hotkeys passes with 0 findings & 0 errors.
//!   2. Duplicate `Shared.UiKit` vs `Client.UiKit` do not collide in `moduleCache`.
//!   3. `rejoin` clears `:client:<uid>` module cache so guarded `HudController` rebuilds `PlayerGui`.
//!   4. Empty `PlayerGui` fails `sandbox_playtest` (`core_loop.hud.passed == false`).
//!   5. Unwired `ProximityPrompt` and crashing HUD button clicks fail `sandbox_playtest`.
//!   6. Runtime Workspace overhang, floating, overlap, and fake Part-stack rigs fail `sandbox_playtest`.

use openro_rs::luau_check::analyze_place;
use openro_rs::sandbox::{find_lune_binary, run_project_sandbox};
use openro_rs::spatial_audit::{audit_place_scripts, audit_project_dir};
use openro_rs::swarm_default::{build_clarifying_questions, is_tower_defense_prompt, plan_from_chat};
use serde_json::json;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

static DIR_SEQ: AtomicU64 = AtomicU64::new(1);

fn temp_project(label: &str) -> PathBuf {
    let n = DIR_SEQ.fetch_add(1, Ordering::Relaxed);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| openro_rs::config::scratch_root())
        .join("v154-spatial-interactive");
    let dir = base.join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create temp project dir");
    dir
}

fn write_file(path: &Path, content: &str) {
    if let Some(p) = path.parent() {
        std::fs::create_dir_all(p).unwrap();
    }
    std::fs::write(path, content).unwrap();
}

fn write_rojo_skeleton(dir: &Path, name: &str) {
    std::fs::create_dir_all(dir.join("src/shared")).unwrap();
    std::fs::create_dir_all(dir.join("src/server")).unwrap();
    std::fs::create_dir_all(dir.join("src/client")).unwrap();
    write_file(
        &dir.join("default.project.json"),
        &format!(
            r#"{{
  "name": "{name}",
  "tree": {{
    "$className": "DataModel",
    "ReplicatedStorage": {{
      "$className": "ReplicatedStorage",
      "Shared": {{ "$path": "src/shared" }}
    }},
    "ServerScriptService": {{
      "$className": "ServerScriptService",
      "Server": {{ "$path": "src/server" }}
    }},
    "StarterPlayer": {{
      "$className": "StarterPlayer",
      "StarterPlayerScripts": {{
        "$className": "StarterPlayerScripts",
        "Client": {{ "$path": "src/client" }}
      }}
    }}
  }}
}}"#
        ),
    );
    write_file(
        &dir.join("openro.project.json"),
        &format!(
            r#"{{
  "version": 1,
  "name": "{name}",
  "rojoProject": "default.project.json",
  "products": [
    {{ "key": "starter_gems", "kind": "dev_product", "robloxId": 99001122 }}
  ]
}}"#
        ),
    );
}

fn require_lune() {
    let (bin, searched) = find_lune_binary();
    assert!(
        bin.is_some(),
        "lune binary is required for v154 sandbox tests (searched: {searched:?})"
    );
}

#[test]
fn planted_neon_dojo_defects_all_caught_by_spatial_audit_and_luau_check() {
    let mut scripts = BTreeMap::new();
    scripts.insert(
        "ServerScriptService.Server.WorldBuilder".to_string(),
        r#"
local Workspace = game:GetService("Workspace")
local MESH_SPECS = {
	anime_colonnade_arch = { size = Vector3.new(16.8, 21.2, 6.2), centreY = 10.6, hasGlow = true },
	anime_spirit_brazier = { size = Vector3.new(4.76, 7.9, 4.76), centreY = 3.95, hasGlow = true },
	anime_pagoda_shrine = { size = Vector3.new(16.0, 18.0, 16.0), centreY = 9.0, hasGlow = true },
}
local function makeRigPart(model, name, size)
	local p = Instance.new("Part")
	p.Name = name
	p.Size = size
	p.Parent = model
	return p
end
local function buildSandstoneDeck(parent, name, center, size)
	local p = Instance.new("Part")
	p.Name = name
	p.Anchored = true
	p.Size = size
	p.CFrame = CFrame.new(center)
	p.Parent = parent
end
local function spawnBlenderProp(parent, name, assetKey, basePos, yawDeg, scale, collide)
	local m = Instance.new("Model")
	m.Name = name
	m.Parent = parent
	return m
end
local function buildNpc(parent)
	local m = Instance.new("Model")
	makeRigPart(m, "LowerTorso", Vector3.new(1.9, 0.8, 1.0))
	local upperTorso = makeRigPart(m, "UpperTorso", Vector3.new(2.0, 1.4, 1.1))
	makeRigPart(m, "LeftUpperArm", Vector3.new(0.85, 1.0, 0.85))
	makeRigPart(m, "RightUpperArm", Vector3.new(0.85, 1.0, 0.85))
	makeRigPart(m, "LeftUpperLeg", Vector3.new(0.9, 1.1, 0.9))
	local prompt = Instance.new("ProximityPrompt")
	prompt.Name = "InteractPrompt"
	prompt.ActionText = "Interact"
	prompt.Parent = upperTorso
	return m
end
local world = Instance.new("Folder")
world.Name = "World"
world.Parent = Workspace
buildSandstoneDeck(world, "MainCourtyard", Vector3.new(0, -1.5, 0), Vector3.new(96, 5, 96))
local bayCount = 16
local bayRadius = 90
for i = 0, bayCount - 1 do
	local angle = (i / bayCount) * math.pi * 2
	local bx = math.cos(angle) * bayRadius
	local bz = math.sin(angle) * bayRadius
	spawnBlenderProp(world, "ColonnadeBay_" .. tostring(i + 1), "anime_colonnade_arch", Vector3.new(bx, -1.5, bz), 0, 1.55, true)
end
for idx, brazier in ipairs({
	{ pos = Vector3.new(-12, 3.6, -24), yaw = 0 },
	{ pos = Vector3.new(12, 3.6, -24), yaw = 0 },
}) do
	spawnBlenderProp(world, "SpiritBrazier_" .. tostring(idx), "anime_spirit_brazier", brazier.pos, brazier.yaw, 0.95, true)
end
spawnBlenderProp(world, "ShrineA", "anime_pagoda_shrine", Vector3.new(0, 1.0, 0), 0, 1.0, true)
spawnBlenderProp(world, "ShrineB", "anime_pagoda_shrine", Vector3.new(4, 1.0, 4), 0, 1.0, true)
buildNpc(world)
"#
        .to_string(),
    );
    scripts.insert(
        "StarterPlayer.StarterPlayerScripts.Client.Main".to_string(),
        r#"
local clientRoot = script.Parent
local function tryStartOptional(moduleName)
	local inst = clientRoot:FindFirstChild(moduleName)
	if not inst or not inst:IsA("ModuleScript") then
		return nil
	end
	local ok, mod = pcall(require, inst)
	if not ok or typeof(mod) ~= "table" then
		return nil
	end
	return mod
end
local _hud = tryStartOptional("HudController")
local _shop = tryStartOptional("ShopController")
"#
        .to_string(),
    );
    scripts.insert(
        "StarterPlayer.StarterPlayerScripts.Client.ShopController".to_string(),
        r#"
local MarketplaceService = game:GetService("MarketplaceService")
if game:GetService("RunService"):IsServer() then
	MarketplaceService.ProcessReceipt = function(receiptInfo)
		return Enum.ProductPurchaseDecision.PurchaseGranted
	end
end
return {}
"#
        .to_string(),
    );

    let report = audit_place_scripts(&scripts, &BTreeMap::new());
    assert!(!report.passed, "planted defects must fail audit");
    for code in [
        "SPATIAL_OVERHANG",
        "SPATIAL_FLOATING",
        "SPATIAL_OVERLAP",
        "RIG_FAKE_PART_STACK",
        "PROMPT_UNWIRED",
        "SILENT_REQUIRE_SWALLOW",
        "CLIENT_PROCESS_RECEIPT",
    ] {
        assert!(
            report.has_code(code),
            "expected spatial_audit to flag {code}, got findings: {:?}",
            report.findings
        );
    }

    // Verify luau_check::analyze_place surfaces the exact same spatial diagnostics automatically!
    let place_rep = analyze_place(&scripts, &BTreeMap::new());
    assert!(!place_rep.is_ok(), "analyze_place must fail on planted spatial defects");
    for code in [
        "SPATIAL_OVERHANG",
        "SPATIAL_FLOATING",
        "SPATIAL_OVERLAP",
        "RIG_FAKE_PART_STACK",
        "PROMPT_UNWIRED",
        "SILENT_REQUIRE_SWALLOW",
        "CLIENT_PROCESS_RECEIPT",
    ] {
        assert!(
            place_rep.has_code(code),
            "expected luau_check::analyze_place to surface {code}, got: {:?}",
            place_rep.diagnostics
        );
    }
}

#[test]
fn real_neon_dojo_project_flags_exact_recorded_defects() {
    let neon_dojo = PathBuf::from(std::env::var("HOME").unwrap_or_default())
        .join("openro-data/projects/neon-dojo-shuriken-clash");
    if !neon_dojo.is_dir() {
        return;
    }
    let rep = audit_project_dir(&neon_dojo).expect("audit neon-dojo-shuriken-clash");
    assert!(!rep.passed, "Neon Dojo must fail spatial_audit: {:?}", rep.findings);
    for expected in [
        "SPATIAL_OVERHANG",
        "SPATIAL_FLOATING",
        "RIG_FAKE_PART_STACK",
        "PROMPT_UNWIRED",
        "SILENT_REQUIRE_SWALLOW",
        "CLIENT_PROCESS_RECEIPT",
    ] {
        assert!(
            rep.has_code(expected),
            "Neon Dojo audit missed {expected}; got findings: {:?}",
            rep.findings
        );
    }
}

#[test]
fn clean_acx_project_passes_static_and_live_sandbox_interactive_audit() {
    require_lune();
    let dir = temp_project("clean-acx");
    write_rojo_skeleton(&dir, "CelestialCrusadersClean");

    write_file(
        &dir.join("src/shared/ProductIds.luau"),
        r#"return {
	DevProducts = {
		starter_gems = { robloxId = 99001122, gems = 500 },
	},
}
"#,
    );

    write_file(
        &dir.join("src/shared/UiKit.luau"),
        r#"local UiKit = {}
UiKit.Kind = "SharedCanonicalUiKit"
function UiKit.OpenModal(frame)
	frame.Visible = true
end
function UiKit.CloseModal(frame)
	frame.Visible = false
end
return UiKit
"#,
    );

    write_file(
        &dir.join("src/server/WorldAndNpc.server.luau"),
        r#"local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Workspace = game:GetService("Workspace")
local ProximityPromptService = game:GetService("ProximityPromptService")
local DataStoreService = game:GetService("DataStoreService")
local MarketplaceService = game:GetService("MarketplaceService")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local ProductIds = require(Shared:WaitForChild("ProductIds"))

local Net = Instance.new("Folder")
Net.Name = "Net"
Net.Parent = ReplicatedStorage

local OpenNpcModal = Instance.new("RemoteEvent")
OpenNpcModal.Name = "OpenNpcModal"
OpenNpcModal.Parent = Net

local WorldFolder = Instance.new("Folder")
WorldFolder.Name = "World"
WorldFolder.Parent = Workspace

-- Circular Safe Hub floor (radius 60, topY = 1.0)
local hubDeck = Instance.new("Part")
hubDeck.Name = "SafeHubDeck"
hubDeck.Anchored = true
hubDeck.CanCollide = true
hubDeck.Shape = Enum.PartType.Cylinder
hubDeck.Size = Vector3.new(4, 120, 120)
hubDeck.CFrame = CFrame.new(0, -1, 0) * CFrame.Angles(0, 0, math.rad(90))
hubDeck.Parent = WorldFolder

local function snapToGround(x, z, fallbackY)
	local hit = Workspace:Raycast(Vector3.new(x, 40, z), Vector3.new(0, -80, 0))
	if hit then
		return hit.Position.Y
	end
	return fallbackY
end

-- Two well-separated flush shrine landmarks strictly inside deck radius (dist + half < 58.5)
for _, spec in ipairs({
	{ name = "SummonStarAltar", x = -22, z = -18 },
	{ name = "TraitSanctumShrine", x = 22, z = -18 },
}) do
	local groundY = snapToGround(spec.x, spec.z, 1.0)
	local model = Instance.new("Model")
	model.Name = spec.name
	model.Parent = WorldFolder
	local base = Instance.new("Part")
	base.Name = "AltarBody"
	base.Anchored = true
	base.CanCollide = true
	base.Size = Vector3.new(8, 10, 8)
	base.CFrame = CFrame.new(spec.x, groundY + 5, spec.z)
	base.Parent = model
	model.PrimaryPart = base
end

-- Distant decorative VistaIsland (CanCollide = false, dist > 110) must NOT trigger overhang
local vista = Instance.new("Model")
vista.Name = "VistaIsland_1"
vista.Parent = WorldFolder
local vPart = Instance.new("Part")
vPart.Name = "VistaRock"
vPart.Anchored = true
vPart.CanCollide = false
vPart.Size = Vector3.new(24, 18, 24)
vPart.CFrame = CFrame.new(155, -8, -140)
vPart.Parent = vista

-- Authentic R15 NPC using Players:CreateHumanoidModelFromDescription
local desc = Instance.new("HumanoidDescription")
local npc = Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)
npc.Name = "SummonMasterNpc"
local npcY = snapToGround(0, -24, 1.0)
npc:PivotTo(CFrame.new(0, npcY + 3.0, -24))
npc.Parent = WorldFolder
local torso = npc:FindFirstChild("UpperTorso") or npc.PrimaryPart
local prompt = Instance.new("ProximityPrompt")
prompt.Name = "SummonMasterPrompt"
prompt.ActionText = "Summon Heroes"
prompt.ObjectText = "Summon Master"
prompt.Parent = torso

ProximityPromptService.PromptTriggered:Connect(function(triggeredPrompt, player)
	if triggeredPrompt == prompt then
		OpenNpcModal:FireClient(player, "SummonModal")
	end
end)

-- Session-locked DataStore + idempotent ProcessReceipt
local store = DataStoreService:GetDataStore("AcxProfiles_v1")
local profiles = {}

local function saveProfile(player)
	local prof = profiles[player.UserId]
	if not prof then return end
	store:UpdateAsync("u_" .. tostring(player.UserId), function()
		return prof
	end)
end

Players.PlayerAdded:Connect(function(player)
	local saved = store:GetAsync("u_" .. tostring(player.UserId))
	local prof = if type(saved) == "table" then saved else { gems = 500, receipts = {} }
	profiles[player.UserId] = prof
	local ls = Instance.new("Folder")
	ls.Name = "leaderstats"
	ls.Parent = player
	local gems = Instance.new("IntValue")
	gems.Name = "Gems"
	gems.Value = prof.gems
	gems.Parent = ls
end)

Players.PlayerRemoving:Connect(function(player)
	saveProfile(player)
	profiles[player.UserId] = nil
end)

game:BindToClose(function()
	for _, p in ipairs(Players:GetPlayers()) do
		saveProfile(p)
	end
end)

MarketplaceService.ProcessReceipt = function(receiptInfo)
	local player = Players:GetPlayerByUserId(receiptInfo.PlayerId)
	if not player then return Enum.ProductPurchaseDecision.NotProcessedYet end
	local prof = profiles[player.UserId]
	if not prof then return Enum.ProductPurchaseDecision.NotProcessedYet end
	local key = tostring(receiptInfo.PurchaseId)
	if prof.receipts[key] then
		return Enum.ProductPurchaseDecision.PurchaseGranted
	end
	if receiptInfo.ProductId == ProductIds.DevProducts.starter_gems.robloxId then
		prof.receipts[key] = true
		prof.gems += ProductIds.DevProducts.starter_gems.gems
		local ls = player:FindFirstChild("leaderstats")
		if ls and ls:FindFirstChild("Gems") then
			ls.Gems.Value = prof.gems
		end
		saveProfile(player)
		return Enum.ProductPurchaseDecision.PurchaseGranted
	end
	return Enum.ProductPurchaseDecision.NotProcessedYet
end
"#,
    );

    write_file(
        &dir.join("src/client/HudController.luau"),
        r#"local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local UserInputService = game:GetService("UserInputService")

local Shared = ReplicatedStorage:WaitForChild("Shared")
local UiKit = require(Shared:WaitForChild("UiKit"))
local Net = ReplicatedStorage:WaitForChild("Net")
local OpenNpcModal = Net:WaitForChild("OpenNpcModal")

local HudController = {}
local initialized = false

function HudController.Init()
	if initialized then
		return
	end
	initialized = true
	local player = Players.LocalPlayer
	local pg = player:WaitForChild("PlayerGui")

	local gui = Instance.new("ScreenGui")
	gui.Name = "AcxMainHud"
	gui.ResetOnSpawn = false
	gui.Parent = pg

	local function makeModal(name)
		local f = Instance.new("Frame")
		f.Name = name
		f.Visible = false
		f.Size = UDim2.fromOffset(480, 320)
		f.Parent = gui
		return f
	end

	local storeModal = makeModal("StoreModal")
	local summonModal = makeModal("SummonModal")
	local unitsModal = makeModal("UnitsModal")

	local function makeBtn(name, label, targetModal)
		local b = Instance.new("TextButton")
		b.Name = name
		b.Text = label
		b.Size = UDim2.fromOffset(120, 44)
		b.Parent = gui
		b.Activated:Connect(function()
			UiKit.OpenModal(targetModal)
		end)
		return b
	end

	makeBtn("StorePill", "Store [F]", storeModal)
	makeBtn("SummonTile", "Summon [U]", summonModal)
	makeBtn("UnitsTile", "Units [H]", unitsModal)

	UserInputService.InputBegan:Connect(function(input, gp)
		if gp then return end
		if input.KeyCode == Enum.KeyCode.F then
			UiKit.OpenModal(storeModal)
		elseif input.KeyCode == Enum.KeyCode.H then
			UiKit.OpenModal(unitsModal)
		elseif input.KeyCode == Enum.KeyCode.U then
			UiKit.OpenModal(summonModal)
		end
	end)

	OpenNpcModal.OnClientEvent:Connect(function(modalName)
		if modalName == "SummonModal" then
			UiKit.OpenModal(summonModal)
		end
	end)
end

return HudController
"#,
    );

    write_file(
        &dir.join("src/client/Main.client.luau"),
        r#"local HudController = require(script.Parent:WaitForChild("HudController"))
HudController.Init()
"#,
    );

    // 1. Static spatial audit must pass cleanly with 0 findings
    let static_rep = audit_project_dir(&dir).expect("audit clean project");
    assert!(
        static_rep.passed && static_rep.findings.is_empty(),
        "clean project must have 0 static findings: {:?}",
        static_rep.findings
    );

    // 2. Live sandbox playtest must pass with interactive buttons + hotkeys + prompt + rejoin HUD!
    let sb = run_project_sandbox(&dir, &json!({})).expect("sandbox clean project");
    assert_eq!(sb["ok"], json!(true), "sb={sb}");
    assert_eq!(sb["passed"], json!(true), "sb={sb}");
    assert_eq!(sb["error_count"], json!(0), "sb={sb}");
    assert_eq!(sb["spatial_audit"]["passed"], json!(true), "sb={sb}");
    assert_eq!(sb["spatial_audit"]["error_count"], json!(0), "sb={sb}");
    assert_eq!(sb["core_loop"]["hud"]["passed"], json!(true), "sb={sb}");
    assert_eq!(sb["interactive_audit"]["passed"], json!(true), "sb={sb}");
    assert_eq!(sb["interactive_audit"]["pre_rejoin_has_gui"], json!(true), "sb={sb}");
    assert_eq!(sb["interactive_audit"]["post_rejoin_has_gui"], json!(true), "sb={sb}");
    assert!(
        sb["interactive_audit"]["buttons_clicked"].as_u64().unwrap_or(0) >= 3,
        "expected >= 3 HUD buttons clicked: {sb}"
    );
    assert_eq!(sb["interactive_audit"]["prompts_found"], json!(1), "sb={sb}");
    assert_eq!(sb["interactive_audit"]["prompts_wired"], json!(1), "sb={sb}");
    assert!(
        sb["interactive_audit"]["unwired_prompts"].as_array().unwrap().is_empty(),
        "sb={sb}"
    );
    let modals: Vec<&str> = sb["interactive_audit"]["modals_opened"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|v| v.as_str())
        .collect();
    for expected_modal in ["StoreModal", "SummonModal", "UnitsModal"] {
        assert!(
            modals.contains(&expected_modal),
            "expected {expected_modal} in modals_opened, got {modals:?}"
        );
    }

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn sandbox_isolates_duplicate_uikit_module_cache_and_resets_cache_on_rejoin() {
    require_lune();
    let dir = temp_project("uikit-cache-rejoin");
    write_rojo_skeleton(&dir, "ModuleCacheIsolation");

    // Two distinct ModuleScripts both named `UiKit` (Shared.UiKit vs Client.UiKit)
    write_file(
        &dir.join("src/shared/UiKit.luau"),
        r#"return {
	Origin = "Shared",
	ModalIn = function(f) f.Visible = true end,
}
"#,
    );
    write_file(
        &dir.join("src/client/UiKit.luau"),
        r#"return {
	Origin = "Client",
	ModalOut = function(f) f.Visible = false end,
}
"#,
    );
    write_file(
        &dir.join("src/client/HudGuard.luau"),
        r#"local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local SharedUi = require(ReplicatedStorage:WaitForChild("Shared"):WaitForChild("UiKit"))
local ClientUi = require(script.Parent:WaitForChild("UiKit"))

local M = {}
local initialized = false
function M.Init()
	assert(SharedUi.Origin == "Shared" and type(SharedUi.ModalIn) == "function", "Shared.UiKit collided!")
	assert(ClientUi.Origin == "Client" and type(ClientUi.ModalOut) == "function", "Client.UiKit collided!")
	if initialized then
		return
	end
	initialized = true
	local gui = Instance.new("ScreenGui")
	gui.Name = "RejoinProofHud"
	gui.Parent = Players.LocalPlayer:WaitForChild("PlayerGui")
	local modal = Instance.new("Frame")
	modal.Name = "ProofModal"
	modal.Visible = false
	modal.Parent = gui
	local btn = Instance.new("TextButton")
	btn.Name = "StorePill"
	btn.Text = "Store"
	btn.Parent = gui
	btn.Activated:Connect(function()
		SharedUi.ModalIn(modal)
		ClientUi.ModalOut(modal)
		SharedUi.ModalIn(modal)
	end)
end
return M
"#,
    );
    write_file(
        &dir.join("src/client/Main.client.luau"),
        r#"local HudGuard = require(script.Parent:WaitForChild("HudGuard"))
HudGuard.Init()
"#,
    );
    write_file(
        &dir.join("src/server/Main.server.luau"),
        r#"-- clean minimal server
"#,
    );

    let sb = run_project_sandbox(&dir, &json!({})).expect("sandbox moduleCache test");
    assert_eq!(sb["passed"], json!(true), "sb={sb}");
    assert_eq!(sb["error_count"], json!(0), "sb={sb}");
    assert_eq!(sb["core_loop"]["hud"]["passed"], json!(true), "sb={sb}");
    assert_eq!(sb["interactive_audit"]["pre_rejoin_has_gui"], json!(true), "sb={sb}");
    assert_eq!(sb["interactive_audit"]["post_rejoin_has_gui"], json!(true), "sb={sb}");
    let trees = sb["state_snapshot"]["player_gui_tree"].as_array().unwrap();
    assert!(
        !trees.is_empty() && !trees[0]["children"].as_array().unwrap().is_empty(),
        "PlayerGui must be rebuilt after rejoin: {sb}"
    );

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn sandbox_fails_on_empty_playergui_unwired_prompt_and_crashing_hud_button() {
    require_lune();

    // Case A: Client UI script never populates PlayerGui -> MUST FAIL (no false pass!)
    let dir_empty = temp_project("empty-gui");
    write_rojo_skeleton(&dir_empty, "EmptyGuiFail");
    write_file(&dir_empty.join("src/server/Main.server.luau"), "-- server ok\n");
    write_file(
        &dir_empty.join("src/client/BrokenHud.client.luau"),
        r#"local Players = game:GetService("Players")
-- References PlayerGui/ScreenGui so it is recognized as a client UI script, but forgets to parent!
local _pg = Players.LocalPlayer:WaitForChild("PlayerGui")
local _orphan = Instance.new("ScreenGui")
"#,
    );
    let rep_empty = run_project_sandbox(&dir_empty, &json!({})).expect("run empty gui");
    assert_eq!(rep_empty["passed"], json!(false), "empty PlayerGui must fail: {rep_empty}");
    assert_eq!(rep_empty["core_loop"]["hud"]["passed"], json!(false), "{rep_empty}");
    assert_eq!(rep_empty["interactive_audit"]["passed"], json!(false), "{rep_empty}");
    let _ = std::fs::remove_dir_all(&dir_empty);

    // Case B: Unwired ProximityPrompt + crashing HUD button -> MUST FAIL!
    let dir_bad_ui = temp_project("unwired-prompt-bad-btn");
    write_rojo_skeleton(&dir_bad_ui, "BadInteractive");
    write_file(
        &dir_bad_ui.join("src/server/World.server.luau"),
        r#"local Workspace = game:GetService("Workspace")
local post = Instance.new("Part")
post.Name = "NpcPost"
post.Anchored = true
post.Position = Vector3.new(0, 2, 0)
post.Parent = Workspace
local p = Instance.new("ProximityPrompt")
p.Name = "InteractPrompt"
p.Parent = post
"#,
    );
    write_file(
        &dir_bad_ui.join("src/client/Hud.client.luau"),
        r#"local Players = game:GetService("Players")
local gui = Instance.new("ScreenGui")
gui.Name = "BrokenHud"
gui.Parent = Players.LocalPlayer:WaitForChild("PlayerGui")
local btn = Instance.new("TextButton")
btn.Name = "ShopButton"
btn.Text = "Shop"
btn.Parent = gui
btn.Activated:Connect(function()
	local nilKit = nil
	nilKit.ModalIn()
end)
"#,
    );
    let rep_bad = run_project_sandbox(&dir_bad_ui, &json!({})).expect("run bad interactive");
    assert_eq!(rep_bad["passed"], json!(false), "unwired prompt + crashing btn must fail: {rep_bad}");
    assert_eq!(rep_bad["spatial_audit"]["passed"], json!(false), "{rep_bad}");
    assert_eq!(rep_bad["interactive_audit"]["passed"], json!(false), "{rep_bad}");
    assert!(
        !rep_bad["interactive_audit"]["unwired_prompts"].as_array().unwrap().is_empty(),
        "expected unwired prompt recorded: {rep_bad}"
    );
    assert!(
        !rep_bad["interactive_audit"]["failed_buttons"].as_array().unwrap().is_empty(),
        "expected crashing ShopButton recorded in failed_buttons: {rep_bad}"
    );
    let _ = std::fs::remove_dir_all(&dir_bad_ui);
}

#[test]
fn sandbox_runtime_spatial_audit_catches_dynamic_overhang_float_overlap_and_fake_rig() {
    require_lune();
    let dir = temp_project("runtime-spatial-bugs");
    write_rojo_skeleton(&dir, "RuntimeSpatialBugs");
    write_file(
        &dir.join("src/server/DynamicWorld.server.luau"),
        r#"local Workspace = game:GetService("Workspace")
local world = Instance.new("Folder")
world.Name = "World"
world.Parent = Workspace

-- Deck at [-30..30, -30..30], topY = 1.0
local floor = Instance.new("Part")
floor.Name = "PlazaFloor"
floor.Anchored = true
floor.Size = Vector3.new(60, 4, 60)
floor.Position = Vector3.new(0, -1, 0)
floor.Parent = world

-- 1. Runtime overhanging prop at X = 42
local hang = Instance.new("Model")
hang.Name = "OverhangArch"
hang.Parent = world
local hp = Instance.new("Part")
hp.Name = "Body"
hp.Anchored = true
hp.Size = Vector3.new(10, 12, 10)
hp.Position = Vector3.new(42, 7, 0)
hp.Parent = hang

-- 2. Runtime floating brazier at minY = 4.0 above topY = 1.0
local flt = Instance.new("Model")
flt.Name = "BrazierFloat"
flt.Parent = world
local fp = Instance.new("Part")
fp.Name = "Body"
fp.Anchored = true
fp.Size = Vector3.new(4, 6, 4)
fp.Position = Vector3.new(-10, 7, -10)
fp.Parent = flt

-- 3. Two overlapping solid landmarks
for idx, pos in ipairs({ Vector3.new(10, 5, 10), Vector3.new(12, 5, 12) }) do
	local m = Instance.new("Model")
	m.Name = "OverlapShrine_" .. tostring(idx)
	m.Parent = world
	local p = Instance.new("Part")
	p.Name = "Body"
	p.Anchored = true
	p.Size = Vector3.new(8, 8, 8)
	p.Position = pos
	p.Parent = m
end

-- 4. Runtime fake Part-stack NPC without HumanoidDescription
local npc = Instance.new("Model")
npc.Name = "BlockyNpc"
npc.Parent = world
for i, limb in ipairs({ "UpperTorso", "LowerTorso", "LeftUpperArm", "RightUpperArm", "LeftUpperLeg" }) do
	local lp = Instance.new("Part")
	lp.Name = limb
	lp.Anchored = true
	lp.Size = Vector3.new(1.5, 1.5, 1.0)
	lp.Position = Vector3.new(-12, 1.75 + i * 0.5, 12)
	lp.Parent = npc
end
local hum = Instance.new("Humanoid")
hum.Parent = npc
"#,
    );

    let rep = run_project_sandbox(&dir, &json!({})).expect("run runtime spatial bugs");
    assert_eq!(rep["passed"], json!(false), "runtime spatial defects must fail: {rep}");
    assert_eq!(rep["spatial_audit"]["passed"], json!(false), "{rep}");
    let codes: Vec<&str> = rep["spatial_audit"]["findings"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|f| f["code"].as_str())
        .collect();
    for expected in [
        "SPATIAL_OVERHANG",
        "SPATIAL_FLOATING",
        "SPATIAL_OVERLAP",
        "RIG_FAKE_PART_STACK",
    ] {
        assert!(
            codes.contains(&expected),
            "expected runtime spatial_audit to catch {expected}, got codes={codes:?}, full={rep}"
        );
    }

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn swarm_intake_and_quality_skills_enforce_v154_hardening_standards() {
    assert!(is_tower_defense_prompt("Make a hero summon tower defense game"));
    let qs = build_clarifying_questions("Make a tower defense anime summon game");
    assert_eq!(qs.len(), 4);
    assert!(qs[1].options.iter().any(|o| o.id == "wave_defense_sanctuary"));

    let plan = plan_from_chat("Make a hero summon tower defense game");
    assert!(plan.briefs[1].done_criteria.contains("CreateHumanoidModelFromDescription"));
    assert!(plan.briefs[1].done_criteria.contains("WorldPlacement"));
    assert!(plan.briefs[2].done_criteria.contains("Shared/UiKit.luau"));

    let root = Path::new(env!("CARGO_MANIFEST_DIR")).join("skills/openro-quality");
    let craft = std::fs::read_to_string(root.join("roblox-craft-bar/SKILL.md")).unwrap();
    assert!(craft.contains("CreateHumanoidModelFromDescription"));
    assert!(!craft.to_ascii_lowercase().contains("anime crusaders"));

    let hud = std::fs::read_to_string(root.join("polished-hud/SKILL.md")).unwrap();
    assert!(hud.contains("Shared/UiKit.luau"));
    assert!(hud.contains("factory.py gate"));
    assert!(hud.contains("player_panel.py run"));

    let sim = std::fs::read_to_string(root.join("trending-simulator-systems/SKILL.md")).unwrap();
    assert!(sim.contains("CreateHumanoidModelFromDescription"));
    assert!(sim.contains("Safe Lobby Hub"));

    let monetization = std::fs::read_to_string(root.join("monetization-and-pages/SKILL.md")).unwrap();
    assert!(monetization.contains("ProcessReceipt"));
    assert!(monetization.contains("ModalManager"));

    let world = std::fs::read_to_string(root.join("world-craft-bar/SKILL.md")).unwrap();
    assert!(world.contains("WorldPlacement.SnapToGround"));
    assert!(world.contains("dist2D + propRadius <= deckRadius - 1.5"));
}

#[test]
fn sky_island_model_extracts_cylinder_deck_floors_while_catching_overhanging_shop_model() {
    require_lune();

    // Case A: Circular rotated Cylinder deck + plaza inside a Model (`Island_1_hub_island`)
    // plus elevated stepping-stone Folder and cleanly snapped props -> 0 SPATIAL_OVERHANG!
    let dir_clean = temp_project("sky-island-model-clean");
    write_rojo_skeleton(&dir_clean, "SkyIslandModelClean");
    write_file(
        &dir_clean.join("src/server/SkyIsland.server.luau"),
        r#"local Workspace = game:GetService("Workspace")

local root = Instance.new("Folder")
root.Name = "WorldRoot"
root.Parent = Workspace

local island = Instance.new("Model")
island.Name = "Island_1_hub_island"
island.Parent = root

-- Rotated Cylinder deck (radius 60, topY = 0)
local mainDeck = Instance.new("Part")
mainDeck.Name = "MainDeck"
mainDeck.Shape = Enum.PartType.Cylinder
mainDeck.Anchored = true
mainDeck.CanCollide = true
mainDeck.Size = Vector3.new(4, 120, 120)
mainDeck.CFrame = CFrame.new(0, -2, 0) * CFrame.Angles(0, 0, math.rad(90))
mainDeck.Parent = island

-- Central plaza disc (radius 26, topY = 0.4)
local plaza = Instance.new("Part")
plaza.Name = "CentralPlaza"
plaza.Shape = Enum.PartType.Cylinder
plaza.Anchored = true
plaza.CanCollide = true
plaza.Size = Vector3.new(0.4, 52, 52)
plaza.CFrame = CFrame.new(0, 0.2, 0) * CFrame.Angles(0, 0, math.rad(90))
plaza.Parent = island

-- Elevated cloud stepping-stone in a sibling Folder (like CloudBridge_1_to_2)
local bridge = Instance.new("Folder")
bridge.Name = "CloudBridge_1_to_2"
bridge.Parent = root
local cloudStep = Instance.new("Part")
cloudStep.Name = "CloudStep_1"
cloudStep.Shape = Enum.PartType.Cylinder
cloudStep.Anchored = true
cloudStep.CanCollide = true
cloudStep.Size = Vector3.new(1.8, 12, 12)
cloudStep.CFrame = CFrame.new(75, 14, 0) * CFrame.Angles(0, 0, math.rad(90))
cloudStep.Parent = bridge

-- Props snapped cleanly inside Island_1_hub_island (one inside the Model, one in sibling Folder)
local stand = Instance.new("Model")
stand.Name = "SakuraEggStand"
stand.Parent = island
local standPart = Instance.new("Part")
standPart.Name = "MeshBody"
standPart.Anchored = true
standPart.CanCollide = true
standPart.Size = Vector3.new(6, 6, 6)
standPart.CFrame = CFrame.new(-16, 3.4, -12)
standPart.Parent = stand

local props = Instance.new("Folder")
props.Name = "IslandProps"
props.Parent = root
local tree = Instance.new("Model")
tree.Name = "SakuraTree_1"
tree.Parent = props
local treePart = Instance.new("Part")
treePart.Name = "MeshBody"
treePart.Anchored = true
treePart.CanCollide = true
treePart.Size = Vector3.new(6, 12, 6)
treePart.CFrame = CFrame.new(35, 6, -20)
treePart.Parent = tree
"#,
    );

    let rep_clean = run_project_sandbox(&dir_clean, &json!({})).expect("run clean sky island");
    let ws_items = rep_clean["state_snapshot"]["workspace_spatial"]
        .as_array()
        .expect("workspace_spatial array");
    let main_deck_floor = ws_items.iter().find(|it| {
        it["kind"] == json!("floor")
            && it["name"] == json!("MainDeck")
            && it["is_cylinder_disc"] == json!(true)
    });
    assert!(
        main_deck_floor.is_some(),
        "MainDeck inside Island_1_hub_island Model must register in floors as cylinder disc: {ws_items:?}"
    );
    assert!(
        (main_deck_floor.unwrap()["radius"].as_f64().unwrap_or(0.0) - 60.0).abs() < 0.01,
        "MainDeck radius must be 60: {:?}",
        main_deck_floor
    );
    let overhang_clean: Vec<&serde_json::Value> = rep_clean["spatial_audit"]["findings"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|f| f["code"] == json!("SPATIAL_OVERHANG"))
        .collect();
    assert!(
        overhang_clean.is_empty(),
        "props snapped onto Island_1_hub_island deck must have 0 SPATIAL_OVERHANG findings, got {overhang_clean:?}"
    );
    assert_eq!(rep_clean["spatial_audit"]["passed"], json!(true), "{rep_clean}");

    // Case B: Adding a genuine overhanging shop Model (even with a 14x1x14 ShopFloor slab)
    // MUST still trigger SPATIAL_OVERHANG!
    let dir_overhang = temp_project("sky-island-model-overhang-shop");
    write_rojo_skeleton(&dir_overhang, "SkyIslandModelOverhangShop");
    write_file(
        &dir_overhang.join("src/server/SkyIslandOverhang.server.luau"),
        r#"local Workspace = game:GetService("Workspace")

local island = Instance.new("Model")
island.Name = "Island_1_hub_island"
island.Parent = Workspace

local mainDeck = Instance.new("Part")
mainDeck.Name = "MainDeck"
mainDeck.Shape = Enum.PartType.Cylinder
mainDeck.Anchored = true
mainDeck.CanCollide = true
mainDeck.Size = Vector3.new(4, 120, 120)
mainDeck.CFrame = CFrame.new(0, -2, 0) * CFrame.Angles(0, 0, math.rad(90))
mainDeck.Parent = island

-- Genuine overhanging shop Model jutting off the radius-60 deck rim at X = 64
local shop = Instance.new("Model")
shop.Name = "OverhangShop"
shop.Parent = island
local shopFloor = Instance.new("Part")
shopFloor.Name = "ShopFloor"
shopFloor.Anchored = true
shopFloor.CanCollide = true
shopFloor.Size = Vector3.new(14, 1, 14)
shopFloor.CFrame = CFrame.new(64, 0.5, 0)
shopFloor.Parent = shop
local shopWall = Instance.new("Part")
shopWall.Name = "BackWall"
shopWall.Anchored = true
shopWall.CanCollide = true
shopWall.Size = Vector3.new(14, 10, 1)
shopWall.CFrame = CFrame.new(64, 6, -6.5)
shopWall.Parent = shop
"#,
    );

    let rep_bad = run_project_sandbox(&dir_overhang, &json!({})).expect("run overhanging shop");
    assert_eq!(rep_bad["spatial_audit"]["passed"], json!(false), "{rep_bad}");
    let bad_overhangs: Vec<&str> = rep_bad["spatial_audit"]["findings"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|f| f["code"] == json!("SPATIAL_OVERHANG"))
        .filter_map(|f| f["message"].as_str())
        .collect();
    assert!(
        bad_overhangs.iter().any(|m| m.contains("OverhangShop")),
        "expected OverhangShop to trigger SPATIAL_OVERHANG, got {bad_overhangs:?} (full={rep_bad})"
    );

    let _ = std::fs::remove_dir_all(&dir_clean);
    let _ = std::fs::remove_dir_all(&dir_overhang);
}

#[test]
fn sandbox_sound_ended_once_and_connect_run_with_zero_errors() {
    require_lune();
    let dir = temp_project("sound-ended-signal");
    write_rojo_skeleton(&dir, "SoundEndedSignal");

    write_file(
        &dir.join("src/server/Main.server.luau"),
        r#"local Workspace = game:GetService("Workspace")
local floor = Instance.new("Part")
floor.Name = "HubDeck"
floor.Anchored = true
floor.CanCollide = true
floor.Size = Vector3.new(60, 4, 60)
floor.Position = Vector3.new(0, -2, 0)
floor.Parent = Workspace
"#,
    );

    write_file(
        &dir.join("src/client/AudioClient.client.luau"),
        r#"local Players = game:GetService("Players")
local SoundService = game:GetService("SoundService")

local template = Instance.new("Sound")
template.Name = "TapClick"
template.SoundId = "rbxasset://openro/test/tap.wav"
template.Volume = 0.75
template.Parent = SoundService

local onceFired = 0
local connectFired = 0

local clone = template:Clone()
clone.Parent = SoundService
clone.Ended:Once(function()
	onceFired += 1
	clone:Destroy()
end)
clone:Play()

local s2 = Instance.new("Sound")
s2.Name = "LevelUpSfx"
s2.SoundId = "rbxasset://openro/test/levelup.wav"
s2.Parent = SoundService
s2.Ended:Connect(function()
	connectFired += 1
end)
SoundService:PlayLocalSound(s2)

-- Looped BGM should remain Playing without firing Ended prematurely
local bgm = Instance.new("Sound")
bgm.Name = "HubBgm"
bgm.Looped = true
bgm.Parent = SoundService
bgm:Play()

local pg = Players.LocalPlayer:WaitForChild("PlayerGui")
local gui = Instance.new("ScreenGui")
gui.Name = "AudioTestHud"
gui.Parent = pg
local lbl = Instance.new("TextLabel")
lbl.Name = "AudioStatus"
lbl.Text = "ok"
lbl.Parent = gui

task.defer(function()
	task.defer(function()
		lbl:SetAttribute("OnceFired", onceFired)
		lbl:SetAttribute("ConnectFired", connectFired)
		lbl:SetAttribute("BgmPlaying", bgm.Playing)
	end)
end)
"#,
    );

    let rep = run_project_sandbox(&dir, &json!({})).expect("run sandbox sound ended test");
    assert_eq!(rep["error_count"], json!(0), "Sound.Ended:Once/Connect must run with 0 Lua errors: {rep}");
    assert_eq!(rep["passed"], json!(true), "sandbox should pass cleanly: {rep}");

    let _ = std::fs::remove_dir_all(&dir);
}
