//! OpenRO v2.1.0 Forensic Root-Cause Fix & Fail-Closed Gate Suite.

use openro_rs::e2e_prove::{
    evaluate_e2e_prove_bundle, evaluate_world_craft_audit, luau_for_world_craft_audit,
};
use openro_rs::luau_check;
use openro_rs::playtest::evaluate_publish_guard_with_scene;
use openro_rs::projects::{init_wally_manifest, ProjectRef};
use openro_rs::sandbox::normalize_sandbox_report;
use openro_rs::scene::bake_meshparts_into_scene_model;
use openro_rs::teamwork::build_pinned_project_contracts;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

fn scratch_dir(tag: &str) -> PathBuf {
    let dir = openro_rs::config::scratch_root()
        .join(format!("openro-v210-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn v210_pillar1_fail_closed_sandbox_and_luau_lsp_fallback() {
    // 1. Sandbox normalize_sandbox_report must override spoofed passed=true when core_loop.all_passed is false.
    let mut spoofed_auto = json!({
        "ok": true,
        "auto_journey": true,
        "passed": true,
        "core_loop": {
            "move": { "tested": true, "passed": false },
            "act": { "tested": true, "passed": true },
            "hud": { "tested": true, "passed": true },
            "all_passed": false
        },
        "console": { "lines": [], "errors": [], "warnings": [] }
    });
    normalize_sandbox_report(&mut spoofed_auto);
    assert_eq!(spoofed_auto["passed"], json!(false), "{spoofed_auto}");
    assert!(
        spoofed_auto["fail_reason"]
            .as_str()
            .is_some_and(|s| s.contains("core_loop.all_passed")),
        "{spoofed_auto}"
    );

    // Runtime Luau script enforces coreLoopAllPassed in passed calculation.
    let runtime_src = include_str!("../src/sandbox_runtime.luau");
    assert!(runtime_src.contains("local coreLoopAllPassed = movePassed and actPassed and hudPassed"));
    assert!(runtime_src.contains("if isAutoJourney or moveTested then coreLoopAllPassed else true"));

    // 2. luau-lsp analyze catches a planted strict syntax/type error when run via analyze_workspace_symbols.
    if let Some(luau_lsp) = openro_rs::projects::find_tool("luau-lsp", "OPENRO_LUAU_LSP") {
        assert!(luau_lsp.is_file());
        let dir = scratch_dir("luau-lsp");
        std::fs::create_dir_all(dir.join("src/server")).unwrap();
        std::fs::write(
            dir.join("default.project.json"),
            serde_json::to_string_pretty(&json!({
                "name": "LspTest",
                "tree": {
                    "$className": "DataModel",
                    "ServerScriptService": {
                        "$className": "ServerScriptService",
                        "Server": { "$path": "src/server" }
                    }
                }
            }))
            .unwrap(),
        )
        .unwrap();
        let bad_luau = "--!strict\nlocal x: number = \"wrong_type\"\nreturn x\n";
        std::fs::write(dir.join("src/server/Bad.server.luau"), bad_luau).unwrap();

        let mut scripts = BTreeMap::new();
        scripts.insert(
            "ServerScriptService.Server.Bad".to_string(),
            bad_luau.to_string(),
        );
        let mut s2f = BTreeMap::new();
        s2f.insert(
            "ServerScriptService.Server.Bad".to_string(),
            "src/server/Bad.server.luau".to_string(),
        );
        // Only assert if OPENRO_LUAU_ANALYZE isn't forcibly blanked by another in-process test
        if std::env::var("OPENRO_LUAU_ANALYZE").is_err() {
            let idx = luau_check::analyze_workspace_symbols(
                &scripts,
                &BTreeMap::new(),
                &s2f,
                Some(&dir),
                true,
            );
            assert!(!idx.ok, "expected luau-lsp analyze to catch strict type error");
            assert_eq!(idx.diagnostics_source, "luau-analyze+builtin");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
}

#[test]
fn v210_pillar2_pinned_contracts_and_raised_budgets() {
    let dir = scratch_dir("pinned-contracts");
    std::fs::create_dir_all(dir.join(".openro")).unwrap();
    std::fs::create_dir_all(dir.join("scene")).unwrap();
    std::fs::write(
        dir.join(".openro/game_contract.json"),
        "{\"title\":\"Sky Egg Arena\",\"win_loop\":true}",
    )
    .unwrap();
    std::fs::write(
        dir.join("wally.toml"),
        "[dependencies]\nTrove = \"sleitnick/trove@1.8.0\"\n",
    )
    .unwrap();
    std::fs::write(
        dir.join("scene/scene_graph.json"),
        "{\"hero_focal_landmark\":\"hero_pedestal\"}",
    )
    .unwrap();

    let pinned = build_pinned_project_contracts(&dir);
    assert!(pinned.contains("game_contract.json"), "{pinned}");
    assert!(pinned.contains("Sky Egg Arena"), "{pinned}");
    assert!(pinned.contains("wally.toml"), "{pinned}");
    assert!(pinned.contains("sleitnick/trove@1.8.0"), "{pinned}");
    assert!(pinned.contains("scene_graph.json"), "{pinned}");
    assert!(pinned.contains("hero_pedestal"), "{pinned}");

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn v210_pillar3_wally_manifest_and_static_guards() {
    let dir = scratch_dir("wally");
    std::fs::create_dir_all(dir.join("src/server")).unwrap();
    std::fs::write(
        dir.join("default.project.json"),
        serde_json::to_string_pretty(&json!({
            "name": "WallyDemo",
            "tree": {
                "$className": "DataModel",
                "ReplicatedStorage": {
                    "$className": "ReplicatedStorage",
                    "Shared": { "$path": "src/shared" }
                }
            }
        }))
        .unwrap(),
    )
    .unwrap();

    let init = init_wally_manifest(&dir, "fusion").expect("init_wally_manifest");
    assert_eq!(init["ok"], json!(true));
    assert_eq!(init["created_manifest"], json!(true));
    assert_eq!(init["packages_wired"], json!(true));

    let wally_toml = std::fs::read_to_string(dir.join("wally.toml")).unwrap();
    for dep in [
        "sleitnick/trove@1.8.0",
        "osyrisrblx/t@3.1.1",
        "sleitnick/signal@2.0.3",
        "lm-loleris/profilestore@1.0.3",
        "elttob/fusion@0.3.0",
    ] {
        assert!(wally_toml.contains(dep), "missing {dep} in wally.toml");
    }

    let rojo: Value =
        serde_json::from_str(&std::fs::read_to_string(dir.join("default.project.json")).unwrap())
            .unwrap();
    assert_eq!(rojo["tree"]["ReplicatedStorage"]["Packages"]["$path"], json!("Packages"));
    assert!(dir.join("Packages").is_dir());

    let selene = std::fs::read_to_string(dir.join("selene.toml")).unwrap();
    assert!(selene.contains("Packages/_Index/**"), "{selene}");
    let styluaignore = std::fs::read_to_string(dir.join(".styluaignore")).unwrap();
    assert!(styluaignore.contains("Packages/"), "{styluaignore}");

    // Static analyzer catches raw :SetAsync() AND unvalidated RemoteEvent, while accepting t.string() validation.
    let bad_server = r#"
local DataStoreService = game:GetService("DataStoreService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local store = DataStoreService:GetDataStore("Coins")
local Buy = Instance.new("RemoteEvent")
Buy.Name = "Buy"
Buy.Parent = ReplicatedStorage

Buy.OnServerEvent:Connect(function(player, amount)
    pcall(function()
        store:SetAsync("u_" .. tostring(player.UserId), amount)
    end)
end)
game:BindToClose(function() end)
"#;
    let rep_bad = luau_check::analyze_source("ServerScriptService.Main", bad_server);
    assert!(
        rep_bad.has_code("RAW_DATASTORE_SETASYNC"),
        "expected RAW_DATASTORE_SETASYNC diagnostic: {:?}",
        rep_bad.diagnostics
    );
    assert!(
        rep_bad.has_code("UNVALIDATED_REMOTE_ARG"),
        "expected UNVALIDATED_REMOTE_ARG diagnostic: {:?}",
        rep_bad.diagnostics
    );

    let t_validated = r#"
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local t = require(ReplicatedStorage.Packages.t)
local Buy = Instance.new("RemoteEvent")
Buy.Name = "Buy"
Buy.Parent = ReplicatedStorage

Buy.OnServerEvent:Connect(function(player, itemId)
    if not t.string(itemId) then
        return
    end
end)
"#;
    let rep_good = luau_check::analyze_source("ServerScriptService.Main", t_validated);
    assert!(
        !rep_good.has_code("UNVALIDATED_REMOTE_ARG"),
        "t.string() validation must satisfy UNVALIDATED_REMOTE_ARG: {:?}",
        rep_good.diagnostics
    );

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn publish_guard_reviews_custom_studio_content_without_flagging_builtin_paths() {
    let mut scripts = BTreeMap::new();
    scripts.insert(
        "src/shared/AssetIds.luau".to_string(),
        "return { builtin = \"rbxasset://textures/ui/icon.png\", localArt = \"rbxasset://uacg2/ui/portrait.png\" }".to_string(),
    );
    let report = evaluate_publish_guard_with_scene(&scripts, &json!({}), true, true, None, &[]);
    assert_eq!(report["ready_to_publish"], json!(false), "{report}");
    let issues = report["issues"].as_array().unwrap();
    let custom: Vec<_> = issues
        .iter()
        .filter(|issue| {
            issue["id"]
                .as_str()
                .unwrap_or("")
                .starts_with("guard:asset:unfamiliar_content:")
        })
        .collect();
    assert_eq!(custom.len(), 1, "{report}");
    assert!(custom[0]["title"].as_str().unwrap().contains("uacg2"));

    scripts.insert(
        "src/shared/AssetIds.luau".to_string(),
        "return { builtin = \"rbxasset://textures/ui/icon.png\" }".to_string(),
    );
    let builtin = evaluate_publish_guard_with_scene(&scripts, &json!({}), true, true, None, &[]);
    assert!(
        !builtin["issues"]
            .as_array()
            .unwrap()
            .iter()
            .any(|issue| issue["id"]
                .as_str()
                .unwrap_or("")
                .starts_with("guard:asset:unfamiliar_content:")),
        "{builtin}"
    );

    let dir = scratch_dir("custom-content-root");
    let scene = dir.join(openro_rs::scene::SCENE_MODEL_REL);
    std::fs::create_dir_all(scene.parent().unwrap()).unwrap();
    std::fs::write(
        &scene,
        json!({
            "name": "Workspace",
            "children": [{
                "name": "CardArt",
                "className": "ImageLabel",
                "properties": {"Image": "rbxasset://uacg2/ui/portrait.png"}
            }]
        })
        .to_string(),
    )
    .unwrap();
    let scene_issues = openro_rs::playtest::workspace_model_guard_issues(&dir);
    assert!(
        scene_issues
            .iter()
            .any(|issue| issue["title"].as_str().unwrap_or("").contains("uacg2")),
        "{scene_issues:?}"
    );
}

#[test]
fn v210_pillar4_baked_meshparts_and_fail_closed_publish_guard() {
    // 1. AssetIds.luau or SurfaceAppearance with rbxasset://openro/ must fail publish_guard.
    let mut scripts = BTreeMap::new();
    scripts.insert(
        "src/shared/AssetIds.luau".to_string(),
        "return {\n\tegg = \"rbxasset://openro/egg-game/assets/meshes/dragon_egg.mesh\",\n}\n"
            .to_string(),
    );
    let rep = evaluate_publish_guard_with_scene(&scripts, &json!({}), true, true, None, &[]);
    assert_eq!(rep["ready_to_publish"], json!(false), "{rep}");
    assert_eq!(rep["checks"]["assets"], json!(false), "{rep}");
    assert!(rep["blocker_count"].as_u64().unwrap_or(0) >= 1, "{rep}");

    // 2. bake_meshparts_into_scene_model creates real MeshPart + SurfaceAppearance nodes in scene/workspace.model.json.
    let dir = scratch_dir("bake-meshparts");
    std::fs::create_dir_all(dir.join("assets/meshes")).unwrap();
    std::fs::create_dir_all(dir.join("src/shared")).unwrap();
    std::fs::write(
        dir.join("openro.project.json"),
        serde_json::to_string_pretty(&json!({
            "version": 1,
            "name": "BakeDemo",
            "rojoProject": "default.project.json"
        }))
        .unwrap(),
    )
    .unwrap();
    std::fs::write(
        dir.join("default.project.json"),
        serde_json::to_string_pretty(&json!({
            "name": "BakeDemo",
            "tree": {
                "$className": "DataModel",
                "ReplicatedStorage": {
                    "$className": "ReplicatedStorage",
                    "Shared": { "$path": "src/shared" }
                }
            }
        }))
        .unwrap(),
    )
    .unwrap();
    std::fs::write(dir.join("assets/meshes/hero_pedestal.mesh"), b"version 2.00\n").unwrap();
    std::fs::write(dir.join("assets/meshes/hero_pedestal_albedo.png"), b"\x89PNG\r\n\x1a\n").unwrap();
    std::fs::write(dir.join("assets/meshes/hero_pedestal_normal.png"), b"\x89PNG\r\n\x1a\n").unwrap();
    std::fs::write(dir.join("assets/meshes/hero_pedestal_roughness.png"), b"\x89PNG\r\n\x1a\n").unwrap();
    std::fs::write(
        dir.join("assets/meshes/manifest.json"),
        serde_json::to_string_pretty(&json!({ "assets": [{ "name": "hero_pedestal" }] })).unwrap(),
    )
    .unwrap();

    let baked = bake_meshparts_into_scene_model(&dir).expect("bake_meshparts_into_scene_model");
    assert_eq!(baked["ok"], json!(true));
    assert_eq!(baked["baked_meshparts"], json!(1));

    let scene_text = std::fs::read_to_string(dir.join("scene/workspace.model.json")).unwrap();
    let scene_val: Value = serde_json::from_str(&scene_text).unwrap();
    let folder = scene_val["children"]
        .as_array()
        .unwrap()
        .iter()
        .find(|n| n["name"] == "WorldKitMeshes")
        .expect("WorldKitMeshes folder");
    let mp = &folder["children"][0];
    assert_eq!(mp["className"], json!("MeshPart"));
    assert_eq!(
        mp["properties"]["MeshId"],
        json!("rbxasset://openro/bakedemo/assets/meshes/hero_pedestal.mesh")
    );
    assert_eq!(mp["children"][0]["className"], json!("SurfaceAppearance"));
    assert_eq!(
        mp["children"][0]["properties"]["ColorMap"],
        json!("rbxasset://openro/bakedemo/assets/meshes/hero_pedestal_albedo.png")
    );

    // If rojo is installed, verify rojo build succeeds and produces a MeshPart in the .rbxlx XML!
    if let Some(rojo) = openro_rs::projects::find_rojo() {
        let out = std::process::Command::new(&rojo)
            .current_dir(&dir)
            .args(["build", "default.project.json", "--output", "out.rbxlx"])
            .output()
            .expect("rojo build");
        assert!(
            out.status.success(),
            "rojo build failed: {}\n{}",
            String::from_utf8_lossy(&out.stdout),
            String::from_utf8_lossy(&out.stderr)
        );
        let rbxlx = dir.join("out.rbxlx");
        let xml = std::fs::read_to_string(&rbxlx).unwrap();
        assert!(xml.contains("class=\"MeshPart\""), "expected MeshPart in compiled .rbxlx");
        assert!(xml.contains("class=\"SurfaceAppearance\""), "expected SurfaceAppearance in .rbxlx");
    }

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn v210_pillar5_world_craft_enforces_baked_meshparts_animations_and_pathfinding() {
    let luau = luau_for_world_craft_audit();
    assert!(luau.contains("baked_meshpart_count"));
    assert!(luau.contains("animator_count"));
    assert!(luau.contains("pathfinding_usage_count"));

    let proj = ProjectRef {
        id: "v210-craft".into(),
        dir: scratch_dir("craft-v210"),
    };

    let base_world = json!({
        "ok": true,
        "architectural_landmarks": 14,
        "unique_mesh_assets": 10,
        "baked_meshpart_count": 6,
        "npc_count": 3,
        "animator_count": 3,
        "animation_count": 3,
        "pathfinding_usage_count": 2,
        "arch_mesh_count": 10,
        "arch_pbr_count": 9,
        "pbr_fidelity_ratio": 0.9,
        "horizon_enclosure": true,
        "global_shadows": true,
        "has_sky": true,
        "has_atmosphere": true,
        "has_color_correction": true,
        "has_bloom": true,
        "has_sun_rays": true,
        "lollipop_trees": [],
        "undressed_npcs": [],
        "bald_mannequin_npcs": [],
        "spawn_obstructed": false,
        "flat_plastic_slab": false,
        "vfx_instance_count": 6,
        "sound_instance_count": 4,
    });
    let green_world = evaluate_world_craft_audit(&base_world);
    assert_eq!(green_world["passed"], json!(true), "{green_world}");

    for (key, zero_val, expected_code, expected_dept) in [
        ("baked_meshpart_count", 0, "WORLD.NO_BAKED_MESHPARTS", "sculptor"),
        ("animator_count", 0, "WORLD.NO_ANIMATIONS", "lookdev"),
        ("pathfinding_usage_count", 0, "WORLD.NO_PATHFINDING", "engineer"),
    ] {
        let mut raw = base_world.clone();
        raw[key] = json!(zero_val);
        let audited = evaluate_world_craft_audit(&raw);
        let bundle = evaluate_e2e_prove_bundle(
            &proj,
            &json!({ "passed": true, "fail_codes": [] }),
            &audited,
            &[json!({ "passed": true, "fail_codes": [], "craft_pixel_score": 88.0 })],
            &json!({ "ok": true, "console_error_count": 0, "failed_asset_load_count": 0, "ui_stale_or_empty": false }),
        );
        assert_eq!(bundle["passed"], json!(false), "{key}=0 must fail: {bundle}");
        assert!(
            bundle["fail_codes"].as_array().unwrap().iter().any(|c| c == expected_code),
            "missing {expected_code}: {}",
            bundle["fail_codes"]
        );
        assert!(
            bundle["critic_bounces"]
                .as_array()
                .unwrap()
                .iter()
                .any(|b| b["department"] == expected_dept && b["reason_code"] == expected_code),
            "missing bounce to {expected_dept}: {}",
            bundle["critic_bounces"]
        );
    }

    // Verify clean naming on v2.1.0 Cargo manifest & CHANGELOG
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    let cargo_toml = std::fs::read_to_string(manifest_dir.join("Cargo.toml")).unwrap();
    assert!(
        cargo_toml.contains("version = \"2.1.0\"")
            || cargo_toml.contains("version = \"2.2.0\"")
            || cargo_toml.contains("version = \"2.3.0\""),
        "{cargo_toml}"
    );

    let _ = std::fs::remove_dir_all(&proj.dir);
}
