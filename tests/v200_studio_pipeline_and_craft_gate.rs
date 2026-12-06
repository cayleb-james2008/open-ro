//! OpenRO v2.0.1 ("Studio Pipeline") Integration & Planted-Bug Gate Suite.

use openro_rs::e2e_prove::{
    collect_visual_reference_paths, evaluate_e2e_prove_bundle, evaluate_visual_critic,
    evaluate_world_craft_audit, luau_for_functional_e2e_journey, luau_for_world_craft_audit,
};
use openro_rs::luau_check;
use openro_rs::projects::ProjectRef;
use openro_rs::scene_graph::{scene_graph_audit, scene_graph_plan};
use openro_rs::swarm_default::{
    apply_board_event, plan_from_chat, plan_to_state, BoardEvent, Role, TaskSize,
};
use openro_rs::taste_packs::{builtin_pack_ids, DEFAULT_PACK_ID};
use openro_rs::terrain::{terrain_sculpt, TERRAIN_BIOMES};
use openro_rs::ui_kit::visual_skins;
use openro_rs::world_kit::{
    custom_characters_compile, realm_display_name, theme_assets, world_kit_generate, WORLD_KIT_THEMES,
};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

fn scratch_dir(tag: &str) -> PathBuf {
    let dir = openro_rs::config::scratch_root()
        .join(format!("openro-v201-{tag}-{}", std::process::id()));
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
        "craft_pixel_score": 88.0,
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
fn v201_craft_gate_catches_all_six_anti_primitive_planted_bugs_and_emits_targeted_bounces() {
    let luau_world = luau_for_world_craft_audit();
    assert!(luau_world.contains("openro:v200:world_craft_audit"));
    assert!(luau_world.contains("spawn_obstructed"));
    assert!(luau_world.contains("flat_plastic_slab"));
    assert!(luau_world.contains("pbr_fidelity_ratio"));
    assert!(luau_world.contains("bald_mannequin_npcs"));

    let luau_journey = luau_for_functional_e2e_journey();
    assert!(luau_journey.contains("ui_stale_or_empty"));

    let proj = ProjectRef {
        id: "craft-gate-test".into(),
        dir: scratch_dir("craft"),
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
    assert!(clean_bundle["craft_score"].as_u64().unwrap() >= 82, "{clean_bundle}");
    assert!(matches!(clean_bundle["craft_grade"].as_str(), Some("A" | "S")));
    assert_eq!(clean_bundle["critic_bounces"].as_array().unwrap().len(), 0);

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
            bundle["critic_bounces"]
                .as_array()
                .unwrap()
                .iter()
                .any(|b| b["department"] == expected_dept && b["reason_code"] == code),
            "{label} missing bounce to {expected_dept}: {}",
            bundle["critic_bounces"]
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
    assert!(ui_bundle["critic_bounces"].as_array().unwrap().iter().any(|b| b["department"] == "artisan"));

    // Side-by-side visual reference discovery (.openro/visual_refs/)
    std::fs::create_dir_all(proj.dir.join(".openro/visual_refs")).unwrap();
    std::fs::write(proj.dir.join(".openro/visual_refs/target_ref.png"), b"PNG").unwrap();
    let refs = collect_visual_reference_paths(&proj, &json!({}));
    assert_eq!(refs.len(), 1);
    let critic_with_vlm = evaluate_visual_critic(
        &green_ui_craft(),
        &clean_world,
        &green_pixel_audits(),
        &green_journey(),
        &["WORLD.VISUAL_COMPARE_FAILED".to_string()],
        Some(&json!({ "passed": false, "score_10": 4, "craft_score": 40 })),
    );
    assert!(critic_with_vlm["craft_score"].as_u64().unwrap() <= 68);
    assert_eq!(critic_with_vlm["craft_grade"], json!("C"));

    let _ = std::fs::remove_dir_all(&proj.dir);
}

#[test]
fn v201_terrain_sculpt_covers_all_six_studio_realms_and_passes_luau_check() {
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
fn v201_scene_graph_plan_and_audit_enforces_sightlines_overlaps_and_provenance() {
    let dir = scratch_dir("scene-graph");
    let planned = scene_graph_plan(&dir, &json!({ "realm": "harbor" })).expect("scene_graph_plan");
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
                "realm_preset": "sanctuary",
                "spawn_origin": [0.0, 4.0, 40.0],
                "spawn_look_dir": [0.0, 0.0, -1.0],
                "hero_focal_landmark": "hero_citadel",
                "nodes": [
                    { "id": "hero_citadel", "kind": "hero_landmark", "provenance": "primitive_cube", "position": [0.0, 12.0, -40.0], "size": [18.0, 36.0, 18.0], "pbr_required": false },
                    { "id": "spawn_blocker", "kind": "wall", "provenance": "world_kit", "position": [0.0, 6.0, 0.0], "size": [12.0, 14.0, 6.0], "pbr_required": true }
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
fn v201_studio_phased_dependencies_block_premature_claims() {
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
    apply_board_event(&mut st, BoardEvent::VerifyWithProof { task_id: "t1".into(), verifier: "critic".into(), passed: true, proof: vec!["scene_graph_audit".into()] }).unwrap();
    apply_board_event(&mut st, BoardEvent::Claim { task_id: "t2".into(), member: "sculptor".into() }).expect("t2 unlocks after t1 Verified");
}

#[test]
fn v201_clean_studio_naming_english_display_names_pbr_and_zero_codename_leaks() {
    assert_eq!(
        TERRAIN_BIOMES,
        &["sanctuary", "harbor", "metro", "citadel", "valley", "skyisland"]
    );
    assert_eq!(
        WORLD_KIT_THEMES,
        &["sanctuary", "harbor", "metro", "citadel", "valley", "skyisland"]
    );
    assert_eq!(DEFAULT_PACK_ID, "studio-default");
    assert_eq!(builtin_pack_ids(), &["studio-default"]);
    let skin_ids: Vec<&str> = visual_skins().into_iter().map(|s| s.id).collect();
    assert_eq!(skin_ids, vec!["obsidian", "daylight", "crimson", "steel", "minimal"]);

    assert_eq!(realm_display_name("sanctuary"), "Sunlit Sanctuary");
    assert_eq!(realm_display_name("harbor"), "Coastal Harbor");
    assert_eq!(realm_display_name("metro"), "Twilight Metropolis");
    assert_eq!(realm_display_name("citadel"), "Obsidian Citadel");
    assert_eq!(realm_display_name("valley"), "Highland Valley");
    assert_eq!(realm_display_name("skyisland"), "Sky Islands");

    // Verify Blender world_kit generates real PBR maps on sanctuary
    let dir = scratch_dir("pbr-sanctuary");
    let res = world_kit_generate(&dir, &json!({ "theme": "sanctuary", "tex_size": 256 })).expect("sanctuary kit");
    assert_eq!(res["ok"], json!(true));
    let first_asset = theme_assets("sanctuary").unwrap()[0];
    for suffix in [".mesh", ".png", "_albedo.png", "_normal.png", "_roughness.png"] {
        assert!(dir.join(format!("assets/meshes/{first_asset}{suffix}")).is_file(), "missing {first_asset}{suffix}");
    }
    let _ = std::fs::remove_dir_all(&dir);

    // Zero third-party / legacy game leaks AND zero Greek codename leaks across canonical files.
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR"));
    let forbidden_legacy = [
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
    let forbidden_greek = [
        "olympus",
        "aegean",
        "helios",
        "tartarus",
        "arcadia",
        "aether",
        "athena",
        "apollo",
        "hephaestus",
        "nyx",
        "kalos",
        "hermes-monetization",
    ];
    let files_no_legacy = [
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
        manifest.join("src/bin/world_kit.py"),
        manifest.join("taste-packs/studio-default/pack.json"),
        manifest.join("docs/v200-studio-architecture.md"),
        manifest.join("skills/openro-quality/roblox-craft-bar/SKILL.md"),
        manifest.join("skills/openro-quality/monetization-and-pages/SKILL.md"),
        manifest.join("skills/openro-quality/studio-pipeline/SKILL.md"),
    ];
    for p in &files_no_legacy {
        let low = std::fs::read_to_string(p)
            .unwrap_or_else(|e| panic!("read {}: {e}", p.display()))
            .to_ascii_lowercase();
        for pat in forbidden_legacy {
            assert!(!low.contains(pat), "{} leaked forbidden legacy token '{pat}'", p.display());
        }
    }

    // Strict zero Greek codenames in canonical outputs, skills, docs, taste-packs, and core generators.
    let files_no_greek = [
        manifest.join("src/swarm_default.rs"),
        manifest.join("src/teamwork.rs"),
        manifest.join("src/e2e_prove.rs"),
        manifest.join("src/server.rs"),
        manifest.join("src/agent.rs"),
        manifest.join("src/bin/world_kit.py"),
        manifest.join("taste-packs/studio-default/pack.json"),
        manifest.join("docs/v200-studio-architecture.md"),
        manifest.join("skills/openro-quality/roblox-craft-bar/SKILL.md"),
        manifest.join("skills/openro-quality/monetization-and-pages/SKILL.md"),
        manifest.join("skills/openro-quality/studio-pipeline/SKILL.md"),
        manifest.join("skills/openro-quality/hero-forge-quality/SKILL.md"),
        manifest.join("skills/openro-quality/polished-hud/SKILL.md"),
        manifest.join("skills/openro-quality/trending-simulator-systems/SKILL.md"),
        manifest.join("skills/openro-quality/world-craft-bar/SKILL.md"),
    ];
    for p in &files_no_greek {
        let low = std::fs::read_to_string(p)
            .unwrap_or_else(|e| panic!("read {}: {e}", p.display()))
            .to_ascii_lowercase();
        for pat in forbidden_greek {
            assert!(!low.contains(pat), "{} leaked Greek codename '{pat}'", p.display());
        }
    }

    let pipeline_skill = std::fs::read_to_string(
        manifest.join("skills/openro-quality/studio-pipeline/SKILL.md"),
    )
    .unwrap();
    assert!(pipeline_skill.contains("Hero Showcase Podium"));
    assert!(pipeline_skill.contains("custom_characters_compile"));
}

#[test]
fn v201_custom_characters_compile_converts_local_glb_and_writes_luau_registry() {
    let dir = scratch_dir("custom-chars");
    let char_dir = dir.join("art/custom-characters/solar_brawler");
    std::fs::create_dir_all(&char_dir).unwrap();

    // Minimal valid 64x64 sheet.png + real GLB generated by headless Blender
    let rgba = vec![[240u8, 180, 64, 255]; 64 * 64];
    let sheet_png = openro_rs::png_io::encode_rgba(64, 64, &rgba);
    std::fs::write(char_dir.join("sheet.png"), &sheet_png).unwrap();

    let glb_out = char_dir.join("model.glb");
    let blender_res = std::process::Command::new("/usr/bin/blender")
        .arg("--background")
        .arg("--python-expr")
        .arg(format!(
            "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2); bpy.ops.export_scene.gltf(filepath='{}', export_format='GLB')",
            glb_out.display()
        ))
        .output()
        .expect("spawn blender for test glb");
    assert!(
        blender_res.status.success(),
        "blender glb export failed: {}",
        String::from_utf8_lossy(&blender_res.stderr)
    );

    let out = custom_characters_compile(&dir, &json!({ "tex_size": 256 }))
        .expect("custom_characters_compile succeeds");
    assert_eq!(out["ok"], json!(true), "{out}");
    assert_eq!(out["compiled_count"], json!(1), "{out}");

    let entry = &out["characters"][0];
    assert_eq!(entry["slug"], json!("solar_brawler"));
    assert_eq!(entry["has_mesh"], json!(true));
    assert_eq!(entry["has_sheet"], json!(true));
    assert!(entry["tris"].as_u64().unwrap() > 0);

    let mesh_bytes = std::fs::read(dir.join("assets/meshes/solar_brawler.mesh")).unwrap();
    assert!(mesh_bytes.starts_with(b"version 2.00\n"));
    for suf in [".png", "_albedo.png", "_normal.png", "_roughness.png"] {
        assert!(dir.join(format!("assets/meshes/solar_brawler{suf}")).is_file());
    }
    assert!(dir.join("assets/images/solar_brawler_sheet.png").is_file());

    let luau_src = std::fs::read_to_string(dir.join("src/shared/CustomCharacters.luau")).unwrap();
    assert!(luau_src.contains("solar_brawler"));
    let check = luau_check::analyze_source("ReplicatedStorage.Shared.CustomCharacters", &luau_src);
    assert!(check.errors().is_empty(), "CustomCharacters.luau errors: {:?}", check.diagnostics);

    let _ = std::fs::remove_dir_all(&dir);
}
