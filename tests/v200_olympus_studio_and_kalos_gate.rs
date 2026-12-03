//! OpenRO v2.0.0 ("Olympus Studio Architecture") Integration & Planted-Bug Suite.

use openro_rs::e2e_prove::{
    collect_visual_reference_paths, evaluate_e2e_prove_bundle, evaluate_kalos_critic,
    evaluate_world_craft_audit, luau_for_functional_e2e_journey, luau_for_world_craft_audit,
};
use openro_rs::luau_check;
use openro_rs::projects::ProjectRef;
use openro_rs::scene_graph::{scene_graph_audit, scene_graph_plan};
use openro_rs::swarm_default::{
    apply_board_event, plan_from_chat, plan_to_state, BoardEvent, Role, TaskSize,
};
use openro_rs::terrain::{terrain_sculpt, TERRAIN_BIOMES};
use openro_rs::world_kit::{realm_display_name, theme_assets, world_kit_generate};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

fn scratch_dir(tag: &str) -> PathBuf {
    let dir = openro_rs::config::scratch_root()
        .join(format!("openro-v200-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn green_ui_craft() -> Value {
    json!({
        "passed": true,
        "fail_codes": [],
        "ui_images_bound": 12,
        "slice_chrome_active": 8,
    })
}

fn green_world_parsed() -> Value {
    json!({
        "ok": true,
        "architectural_landmarks": 14,
        "unique_mesh_assets": 10,
        "arch_mesh_count": 10,
        "arch_pbr_count": 9,
        "pbr_fidelity_ratio": 0.90,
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
    })
}

fn green_pixel_audits() -> Vec<Value> {
    vec![json!({
        "passed": true,
        "fail_codes": [],
        "kalos_pixel_score": 88.0,
    })]
}

fn green_journey() -> Value {
    json!({
        "ok": true,
        "console_error_count": 0,
        "failed_asset_load_count": 0,
        "ui_stale_or_empty": false,
    })
}

#[test]
fn v200_kalos_gate_catches_all_six_anti_primitive_planted_bugs_and_emits_targeted_bounces() {
    let luau_world = luau_for_world_craft_audit();
    assert!(luau_world.contains("openro:v200:world_craft_audit"));
    assert!(luau_world.contains("spawn_obstructed"));
    assert!(luau_world.contains("flat_plastic_slab"));
    assert!(luau_world.contains("pbr_fidelity_ratio"));
    assert!(luau_world.contains("bald_mannequin_npcs"));

    let luau_journey = luau_for_functional_e2e_journey();
    assert!(luau_journey.contains("ui_stale_or_empty"));

    let proj = ProjectRef {
        id: "kalos-gate-test".into(),
        dir: scratch_dir("kalos"),
    };

    // Baseline clean bundle passes with A/S grade and zero bounces.
    let clean_world = evaluate_world_craft_audit(&green_world_parsed());
    assert_eq!(clean_world["passed"], json!(true), "{clean_world}");
    let clean_bundle = evaluate_e2e_prove_bundle(
        &proj,
        &green_ui_craft(),
        &clean_world,
        &green_pixel_audits(),
        &green_journey(),
    );
    assert_eq!(clean_bundle["schema"], json!("openro.e2e_prove.v2"));
    assert_eq!(clean_bundle["passed"], json!(true), "{clean_bundle}");
    assert!(clean_bundle["kalos_score"].as_u64().unwrap() >= 82, "{clean_bundle}");
    assert!(matches!(clean_bundle["kalos_grade"].as_str(), Some("A" | "S")));
    assert_eq!(clean_bundle["kalos_bounces"].as_array().unwrap().len(), 0);

    // Each of the 6 planted bugs must fail closed and bounce to the owning department.
    let cases = [
        ("spawn_obstructed", "WORLD.SPAWN_OBSTRUCTED", "architect", json!({ "spawn_obstructed": true })),
        ("flat_plastic_slab", "WORLD.FLAT_PLASTIC_SLAB", "architect", json!({ "flat_plastic_slab": true })),
        (
            "low_pbr_fidelity",
            "WORLD.LOW_PBR_FIDELITY",
            "sculptor",
            json!({ "arch_mesh_count": 8, "arch_pbr_count": 1, "pbr_fidelity_ratio": 0.125 }),
        ),
        (
            "bald_mannequin_npcs",
            "WORLD.BALD_MANNEQUIN_NPC",
            "lookdev",
            json!({ "bald_mannequin_npcs": ["NPC_Guide"] }),
        ),
        ("no_live_feel", "VFX.NO_LIVE_FEEL", "juice", json!({ "vfx_instance_count": 0, "sound_instance_count": 0 })),
    ];

    for (label, code, expected_dept, patch) in cases {
        let mut raw = green_world_parsed();
        for (k, v) in patch.as_object().unwrap() {
            raw[k] = v.clone();
        }
        let audited = evaluate_world_craft_audit(&raw);
        let bundle = evaluate_e2e_prove_bundle(
            &proj,
            &green_ui_craft(),
            &audited,
            &green_pixel_audits(),
            &green_journey(),
        );
        assert_eq!(bundle["passed"], json!(false), "{label} must fail: {bundle}");
        assert!(
            bundle["fail_codes"].as_array().unwrap().iter().any(|c| c == code),
            "{label} missing {code}: {}",
            bundle["fail_codes"]
        );
        assert!(
            bundle["kalos_bounces"]
                .as_array()
                .unwrap()
                .iter()
                .any(|b| b["department"] == expected_dept && b["reason_code"] == code),
            "{label} missing bounce to {expected_dept}: {}",
            bundle["kalos_bounces"]
        );
    }

    // 6th planted bug: UI.STALE_OR_EMPTY_STATE via journey
    let mut bad_journey = green_journey();
    bad_journey["ui_stale_or_empty"] = json!(true);
    let ui_bundle = evaluate_e2e_prove_bundle(
        &proj,
        &green_ui_craft(),
        &clean_world,
        &green_pixel_audits(),
        &bad_journey,
    );
    assert_eq!(ui_bundle["passed"], json!(false));
    assert!(ui_bundle["fail_codes"].as_array().unwrap().iter().any(|c| c == "UI.STALE_OR_EMPTY_STATE"));
    assert!(ui_bundle["kalos_bounces"].as_array().unwrap().iter().any(|b| b["department"] == "artisan"));

    // Side-by-side visual reference discovery (.openro/visual_refs/)
    std::fs::create_dir_all(proj.dir.join(".openro/visual_refs")).unwrap();
    std::fs::write(proj.dir.join(".openro/visual_refs/target_ref.png"), b"PNG").unwrap();
    let refs = collect_visual_reference_paths(&proj, &json!({}));
    assert_eq!(refs.len(), 1);
    let critic_with_vlm = evaluate_kalos_critic(
        &green_ui_craft(),
        &clean_world,
        &green_pixel_audits(),
        &green_journey(),
        &["WORLD.VISUAL_COMPARE_FAILED".to_string()],
        Some(&json!({ "passed": false, "score_10": 4, "kalos_score": 40 })),
    );
    assert!(critic_with_vlm["kalos_score"].as_u64().unwrap() <= 68);
    assert_eq!(critic_with_vlm["kalos_grade"], json!("C"));

    let _ = std::fs::remove_dir_all(&proj.dir);
}

#[test]
fn v200_terrain_sculpt_covers_all_six_greek_realms_and_passes_luau_check() {
    let dir = scratch_dir("terrain");
    for biome in TERRAIN_BIOMES {
        let script_rel = format!("src/server/Terrain_{biome}.server.luau");
        let res = terrain_sculpt(
            &dir,
            &json!({
                "realm": biome,
                "seed": 77,
                "radius": 240,
                "script_path": script_rel,
            }),
        )
        .unwrap_or_else(|e| panic!("terrain_sculpt({biome}) failed: {e}"));
        assert_eq!(res["ok"], json!(true));
        assert_eq!(res["preset"], json!(*biome));
        let src = std::fs::read_to_string(dir.join(&script_rel)).unwrap();
        assert!(src.starts_with("--!strict"));
        assert!(src.contains("WriteVoxels"));
        let check = luau_check::analyze_source(&format!("ServerScriptService.Terrain_{biome}"), &src);
        assert!(check.errors().is_empty(), "{biome} luau diagnostics: {:?}", check.diagnostics);
    }
    assert!(terrain_sculpt(&dir, &json!({ "realm": "../bad" })).is_err());
    assert!(terrain_sculpt(&dir, &json!({ "realm": "nonexistent_biome" })).is_err());
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn v200_scene_graph_plan_and_audit_enforces_sightlines_overlaps_and_provenance() {
    let dir = scratch_dir("scene-graph");
    let planned = scene_graph_plan(&dir, &json!({ "realm": "aegean" })).expect("scene_graph_plan");
    assert_eq!(planned["ok"], json!(true));
    assert_eq!(planned["audit"]["passed"], json!(true), "{planned}");
    assert!(planned["audit"]["sightline_distance"].as_f64().unwrap() >= 35.0);

    let reaudited = scene_graph_audit(&dir, &json!({})).expect("scene_graph_audit");
    assert_eq!(reaudited["passed"], json!(true));

    // Planted bug: blocked spawn sightline + forbidden primitive provenance
    let blocked = scene_graph_audit(
        &dir,
        &json!({
            "graph": {
                "schema": "openro.scene_graph.v1",
                "realm_preset": "olympus",
                "spawn_origin": [0.0, 4.0, 40.0],
                "spawn_look_dir": [0.0, 0.0, -1.0],
                "hero_focal_landmark": "hero_citadel",
                "nodes": [
                    { "id": "hero_citadel", "kind": "hero_landmark", "provenance": "primitive_cube", "position": [0.0, 12.0, -40.0], "size": [18.0, 36.0, 18.0], "pbr_required": false },
                    { "id": "spawn_blocker", "kind": "wall", "provenance": "olympus_kit", "position": [0.0, 6.0, 0.0], "size": [12.0, 14.0, 6.0], "pbr_required": true }
                ]
            }
        }),
    )
    .expect("inline scene_graph_audit");
    assert_eq!(blocked["passed"], json!(false), "{blocked}");
    let codes: Vec<&str> = blocked["fail_codes"].as_array().unwrap().iter().filter_map(Value::as_str).collect();
    assert!(codes.contains(&"SCENE.HERO_PROVENANCE"), "{codes:?}");
    assert!(codes.contains(&"SCENE.INVALID_PROVENANCE"), "{codes:?}");
    assert!(codes.contains(&"SCENE.PBR_REQUIRED"), "{codes:?}");
    assert!(codes.contains(&"SCENE.SPAWN_SIGHTLINE_BLOCKED"), "{codes:?}");

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn v200_olympus_phased_dependencies_block_premature_claims() {
    let plan = plan_from_chat("Build a full stylized wave defense RPG with hero summons and monetization");
    assert_eq!(plan.size, TaskSize::FullStudio);
    assert_eq!(plan.briefs.len(), 7);
    assert_eq!(plan.briefs[0].role, Role::Architect);
    assert_eq!(plan.briefs[1].role, Role::Sculptor);

    let mut st = plan_to_state(plan).expect("valid plan");
    assert!(
        apply_board_event(&mut st, BoardEvent::Claim { task_id: "t2".into(), member: "sculptor".into() }).is_err(),
        "Phase 3 card must not be claimed before Phase 2 architect brief t1 is Verified"
    );

    apply_board_event(&mut st, BoardEvent::Claim { task_id: "t1".into(), member: "architect".into() }).unwrap();
    apply_board_event(&mut st, BoardEvent::SubmitForVerification { task_id: "t1".into(), verifier: "critic".into() }).unwrap();
    apply_board_event(&mut st, BoardEvent::Verify { task_id: "t1".into(), verifier: "critic".into(), passed: true }).unwrap();
    apply_board_event(&mut st, BoardEvent::Claim { task_id: "t2".into(), member: "sculptor".into() }).expect("t2 unlocks after t1 Verified");
}

#[test]
fn v200_world_kit_english_display_names_pbr_and_zero_legacy_leaks() {
    assert_eq!(realm_display_name("olympus"), "Sunlit Sanctuary");
    assert_eq!(realm_display_name("aegean"), "Coastal Harbor");
    assert_eq!(realm_display_name("helios"), "Twilight Metropolis");
    assert_eq!(realm_display_name("tartarus"), "Obsidian Vault");
    assert_eq!(realm_display_name("arcadia"), "Highland Valley");
    assert_eq!(realm_display_name("aether"), "Sky Citadel");

    // Verify Blender olympus_world_kit generates real PBR maps on olympus
    let dir = scratch_dir("pbr-olympus");
    let res = world_kit_generate(&dir, &json!({ "theme": "olympus", "tex_size": 256 })).expect("olympus kit");
    assert_eq!(res["ok"], json!(true));
    let first_asset = theme_assets("olympus").unwrap()[0];
    for suffix in [".mesh", ".png", "_albedo.png", "_normal.png", "_roughness.png"] {
        assert!(dir.join(format!("assets/meshes/{first_asset}{suffix}")).is_file(), "missing {first_asset}{suffix}");
    }
    let _ = std::fs::remove_dir_all(&dir);

    // Zero third-party / legacy game leaks across v2.00 core source, skills, and taste-packs.
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR"));
    let forbidden = [
        "anime crusaders",
        "acx-",
        "achx",
        "sakura_sanctum",
        "corsair_harbor",
        "neon_ward",
        "vault_raid",
        "anime-crusader-cel",
        "anime-craft-bar",
        "naruto",
    ];
    let files_to_scan = [
        manifest.join("src/terrain.rs"),
        manifest.join("src/scene_graph.rs"),
        manifest.join("src/swarm_default.rs"),
        manifest.join("src/teamwork.rs"),
        manifest.join("src/e2e_prove.rs"),
        manifest.join("src/server.rs"),
        manifest.join("src/agent.rs"),
        manifest.join("src/world_kit.rs"),
        manifest.join("src/ui_kit.rs"),
        manifest.join("src/skills.rs"),
        manifest.join("src/taste_packs.rs"),
        manifest.join("taste-packs/kalos-prime/pack.json"),
        manifest.join("skills/openro-quality/olympus-craft-bar/SKILL.md"),
        manifest.join("skills/openro-quality/hermes-monetization-and-pages/SKILL.md"),
        manifest.join("skills/openro-quality/olympus-studio-pipeline/SKILL.md"),
    ];
    for p in files_to_scan {
        let low = std::fs::read_to_string(&p)
            .unwrap_or_else(|e| panic!("read {}: {e}", p.display()))
            .to_ascii_lowercase();
        for pat in forbidden {
            assert!(!low.contains(pat), "{} leaked forbidden legacy token '{pat}'", p.display());
        }
    }
}
