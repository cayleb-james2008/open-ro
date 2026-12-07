//! OpenRO v2.2.0 Craft Overhaul Integration & Planted-Bug Gate Suite.
//!
//! Covers all 5 Pillars with positive + planted-bug negative tests + real Blender execution:
//! 1. UI Icon Studio (`blender_studio_3d` -> Cycles PBR PNGs, alpha, zero #FF00FF chroma leak),
//!    `build_single_icon_prompt` (`per_icon`), and fail-closed `422` rejection on
//!    `procedural_fallback: true` unless `allow_dev_placeholder: true`.
//! 2. `detect_procedural_ui_slop` + `taste::audit` `UI.PROCEDURAL_FALLBACK_SLOP` (`Block`),
//!    plus archetype-aware sleek `AnimeUiKit` obsidian-glass checks vs chunky comic legacy fixtures.
//! 3. `playtest` publish guard (`workspace_model_guard_issues` & `evaluate_publish_guard_with_scene`)
//!    blocking `ready_to_publish` when `guard:ui:procedural_fallback_slop` is detected.
//! 4. Luau kit scaffolding (`scaffold_anime_ui_kit`, `emit_material_variants_luau`,
//!    `init_wally_manifest("ui")` including `Fusion = "elttob/fusion@0.3.0"`).
//! 5. Honest split World/UI Visual Critic (`evaluate_visual_critic` 10-pt normalization + axis caps,
//!    3 new fail codes & bounces, `collect_split_visual_references`, `build_visual_compare_prompt_split`,
//!    and `evaluate_visual_critique_outcome` requiring `score_10 >= 8`).

use openro_rs::e2e_prove::{
    collect_split_visual_references, evaluate_e2e_prove_bundle, evaluate_visual_critic,
    map_fail_codes_to_bounces,
};
use openro_rs::playtest::{evaluate_publish_guard_with_scene, workspace_model_guard_issues};
use openro_rs::png_io::decode_rgba;
use openro_rs::projects::{init_wally_manifest, ProjectRef};
use openro_rs::secrets::SecretStore;
use openro_rs::taste::{audit::audit, dna::TasteDna, Severity};
use openro_rs::taste_packs::{builtin_pack, DEFAULT_PACK_ID};
use openro_rs::teamwork::{build_visual_compare_prompt_split, evaluate_visual_critique_outcome};
use openro_rs::ui_kit::{
    build_single_icon_prompt, detect_procedural_ui_slop, generate_ui_kit, scaffold_anime_ui_kit,
};
use openro_rs::world_kit::emit_material_variants_luau;
use serde_json::json;
use std::collections::BTreeMap;
use std::path::PathBuf;

fn scratch_dir(tag: &str) -> PathBuf {
    let dir = openro_rs::config::scratch_root()
        .join(format!("openro-v220-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn pillar1_procedural_fallback_is_rejected_422_and_prompts_are_clean() {
    let dir = scratch_dir("p1-reject");
    let store = SecretStore::for_data_dir(&dir);

    let err = generate_ui_kit(
        &dir,
        &store,
        None,
        &json!({
            "skin": "obsidian",
            "sheet": "cartoon_icons_sheet",
            "procedural_fallback": true,
        }),
    )
    .expect_err("procedural_fallback without allow_dev_placeholder must fail 422");
    assert_eq!(err.status, 422, "{err:?}");
    assert!(err.msg.contains("procedural_fallback"), "{}", err.msg);

    let err2 = generate_ui_kit(
        &dir,
        &store,
        None,
        &json!({
            "skin": "obsidian",
            "sheet": "panels_sheet",
            "provider": "procedural",
        }),
    )
    .expect_err("provider=procedural without allow_dev_placeholder must fail 422");
    assert_eq!(err2.status, 422, "{err2:?}");

    // Single icon prompt asks for a flat key background and no comic ink colour.
    let single = build_single_icon_prompt("obsidian", "swords", None).unwrap();
    assert!(!single.contains("#05070B"), "{single}");
    assert!(single.contains("512x512"), "{single}");
    assert!(single.contains("flat uniform pure"), "{single}"); // keyed out afterwards (#124)

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn pillar1_blender_studio_3d_renders_crisp_icons_and_clears_slop_gate() {
    let blender = std::env::var_os("OPENRO_BLENDER_BIN")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/usr/bin/blender"));
    if !blender.is_file() {
        eprintln!("skipping blender_studio_3d test: {} not present", blender.display());
        return;
    }

    let dir = scratch_dir("p1-blender");
    let store = SecretStore::for_data_dir(&dir);
    let out = generate_ui_kit(
        &dir,
        &store,
        Some("v220-test"),
        &json!({
            "skin": "obsidian",
            "provider": "blender_studio_3d",
            "icons": ["swords", "shop", "pets", "coin", "diamond", "crown"],
            "size": 256,
        }),
    )
    .expect("blender_studio_3d renders cleanly");

    assert_eq!(out["ok"], json!(true), "{out}");
    assert_eq!(out["provider"], json!("blender_studio_3d"), "{out}");
    assert_eq!(out["sheet_source"], json!("blender_studio_3d"), "{out}");
    assert_eq!(out["sliced_count"], json!(6), "{out}");

    for icon in ["icon_swords", "icon_shop", "icon_summon", "icon_coin", "icon_gem", "icon_crown"] {
        let png_path = dir.join(format!("art/ui/obsidian/{icon}.png"));
        assert!(png_path.is_file(), "missing {}", png_path.display());
        let bytes = std::fs::read(&png_path).unwrap();
        let (w, h, rgba) = decode_rgba(&bytes).expect(icon);
        assert_eq!((w, h), (256, 256), "{icon} size mismatch");
        assert!(rgba.iter().any(|px| px[3] < 20), "{icon} background is not transparent");
        let opaque = rgba.iter().filter(|px| px[3] > 20).count();
        assert!(opaque > 1_000, "{icon} unexpectedly blank ({opaque} opaque pixels)");
        let magenta = rgba
            .iter()
            .filter(|px| px[0] >= 220 && px[2] >= 220 && px[1] <= 35 && px[3] > 16)
            .count();
        assert_eq!(magenta, 0, "{icon} leaked #FF00FF chroma pixels");
    }

    // Must not trigger procedural UI slop detector or taste audit block.
    assert!(detect_procedural_ui_slop(&dir).is_empty(), "{:?}", detect_procedural_ui_slop(&dir));

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn pillar2_and_3_procedural_slop_blocks_taste_audit_and_publish_guard() {
    let dir = scratch_dir("p2-3-slop");
    std::fs::create_dir_all(dir.join("art/ui")).unwrap();
    std::fs::create_dir_all(dir.join("src/shared")).unwrap();
    std::fs::create_dir_all(dir.join("src/client")).unwrap();
    std::fs::write(
        dir.join("art/ui/slices.json"),
        serde_json::to_string_pretty(&json!({
            "sheet_source": "procedural_fallback",
            "obsidian/icon_swords": { "path": "art/ui/obsidian/icon_swords.png", "sheet_source": "rust_fallback" }
        }))
        .unwrap(),
    )
    .unwrap();

    // Scaffold AnimeUiKit (sleek obsidian glass) + Tokens so signature moves are present cleanly.
    scaffold_anime_ui_kit(&dir, true).unwrap();
    std::fs::write(
        dir.join("src/client/Hud.client.luau"),
        "--!strict\nlocal AnimeUiKit = require(game.ReplicatedStorage.Shared.AnimeUiKit)\nlocal title = Instance.new(\"TextLabel\")\ntitle.Font = Enum.Font.GothamBold\n",
    )
    .unwrap();

    let hits = detect_procedural_ui_slop(&dir);
    assert!(!hits.is_empty(), "expected procedural UI slop hits");

    // Verify packed studio-default resolves as sleek obsidian glass (1.5px stroke, GothamBold/SourceSans).
    let pack = builtin_pack(DEFAULT_PACK_ID).unwrap();
    assert_eq!(pack.verify(), Ok(()));
    let mut dna = TasteDna::baseline("v220-sleek");
    dna.typography.display_font = "GothamBold".to_string();
    dna.typography.body_font = "SourceSans".to_string();
    dna.typography.outline_px = 1.5;
    dna.button_geometry.stroke_px = 1.5;

    let report = audit(&dir, &dna);
    assert!(
        report
            .findings
            .iter()
            .any(|f| f.rule_id == "UI.PROCEDURAL_FALLBACK_SLOP" && f.severity == Severity::Block),
        "missing UI.PROCEDURAL_FALLBACK_SLOP Block finding: {:?}",
        report.findings
    );
    assert!(
        report.findings.iter().all(|f| f.rule_id != "UI.SIGNATURE"),
        "AnimeUiKit sleek moves should pass UI.SIGNATURE: {:?}",
        report.findings
    );

    // Pillar 3: playtest publish guard issues & evaluate_publish_guard_with_scene fail closed.
    let model_issues = workspace_model_guard_issues(&dir);
    assert!(
        model_issues
            .iter()
            .any(|i| i["id"].as_str().unwrap_or("").starts_with("guard:ui:procedural_fallback_slop:")),
        "expected guard:ui:procedural_fallback_slop issue: {model_issues:?}"
    );

    let mut scripts = BTreeMap::new();
    scripts.insert("src/server/Main.server.luau".to_string(), "--!strict\n".to_string());
    scripts.insert(
        "art/ui/slices.json".to_string(),
        r#"{"sheet_source":"procedural_fallback"}"#.to_string(),
    );
    let rep = evaluate_publish_guard_with_scene(&scripts, &json!({}), true, true, None, &model_issues);
    assert_eq!(rep["ready_to_publish"], json!(false), "{rep}");
    assert_eq!(rep["checks"]["assets"], json!(false), "{rep}");

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn pillar4_scaffolds_strict_luau_kits_and_wally_ui_fusion() {
    let dir = scratch_dir("p4-kits");
    let res = scaffold_anime_ui_kit(&dir, true).expect("scaffold succeeds");
    assert_eq!(res["ok"], json!(true), "{res}");
    assert!(dir.join("src/shared/AnimeUiKit.luau").is_file());
    assert!(dir.join("src/shared/R15AvatarKit.luau").is_file());
    assert!(dir.join("src/shared/MaterialVariantsKit.luau").is_file());

    let wally_toml = std::fs::read_to_string(dir.join("wally.toml")).unwrap();
    assert!(wally_toml.contains("Fusion = \"elttob/fusion@0.3.0\""), "{wally_toml}");
    assert!(wally_toml.contains("ProfileStore = \"lm-loleris/profilestore@1.0.3\""), "{wally_toml}");

    // Explicit "ui" profile test cleanly hits Fusion too.
    let dir2 = scratch_dir("p4-wally-ui");
    init_wally_manifest(&dir2, "ui").expect("init wally ui");
    let w2 = std::fs::read_to_string(dir2.join("wally.toml")).unwrap();
    assert!(w2.contains("Fusion = \"elttob/fusion@0.3.0\""), "{w2}");

    let dir3 = scratch_dir("p4-mat-kit");
    let mv = emit_material_variants_luau(&dir3, true).expect("emit MaterialVariantsKit");
    assert_eq!(mv["ok"], json!(true), "{mv}");
    assert!(dir3.join("src/shared/MaterialVariantsKit.luau").is_file());
    assert!(dir3.join("src/shared/R15AvatarKit.luau").is_file());

    let _ = std::fs::remove_dir_all(&dir);
    let _ = std::fs::remove_dir_all(&dir2);
    let _ = std::fs::remove_dir_all(&dir3);
}

#[test]
fn pillar5_critic_honest_scoring_new_fail_codes_and_split_refs() {
    // 1. 10-point craft_score normalization + axis capping + no fake 92/95 inflation when VLM scores low!
    let critic = evaluate_visual_critic(
        &json!({"passed": true, "ui_images_bound": 8, "slice_chrome_active": 4}),
        &json!({
            "architectural_landmarks": 10,
            "unique_mesh_assets": 8,
            "arch_mesh_count": 8,
            "arch_pbr_count": 7,
            "terrain_cells": 600,
            "material_count": 5,
            "has_lighting_fx": true,
            "dressed_npcs": 3,
            "total_npcs": 3,
            "vfx_count": 4,
            "light_count": 4
        }),
        &[],
        &json!({
            "hud": {"passed": true},
            "onboarding": {"passed": true},
            "combat": {"passed": true},
            "store": {"passed": true},
            "shop": {"passed": true},
            "rejoin": {"passed": true}
        }),
        &[],
        Some(&json!({"passed": false, "craft_score": 4, "score_10": 4})),
    );
    // 10-point score 4 -> normalized 40, and all axes capped at <= vlm_score_100 + 10.0 = 50.0!
    assert_eq!(critic["vlm_vision"]["craft_score"], json!(4), "{critic}");
    let axes = critic["axes"].as_object().unwrap();
    for (axis_name, val) in axes {
        let v = val.as_f64().unwrap();
        assert!(v <= 50.0, "axis {axis_name}={v} exceeded cap 50.0: {critic}");
    }

    // 2. Planted bug fail codes downgrade exact corresponding axes and trigger targeted bounces.
    let new_codes = vec![
        "UI.PROCEDURAL_FALLBACK_SLOP".to_string(),
        "WORLD.STRETCHED_NEURAL_ARCHITECTURE".to_string(),
        "WORLD.COLOR_WASHED_CHARACTER".to_string(),
    ];
    let critic_bad = evaluate_visual_critic(
        &json!({"passed": false}),
        &json!({}),
        &[],
        &json!({}),
        &new_codes,
        Some(&json!({"passed": false, "craft_score": 50})),
    );
    assert!(critic_bad["axes"]["ui_polish"].as_f64().unwrap() <= 35.0, "{critic_bad}");
    assert!(critic_bad["axes"]["geometry_fidelity"].as_f64().unwrap() <= 38.0, "{critic_bad}");
    assert!(critic_bad["axes"]["character_craft"].as_f64().unwrap() <= 38.0, "{critic_bad}");

    let bounces = map_fail_codes_to_bounces(&new_codes);
    assert_eq!(bounces.len(), 5, "{bounces:?}");
    let depts: Vec<&str> = bounces.iter().filter_map(|b| b["department"].as_str()).collect();
    assert!(depts.contains(&"artisan"), "{bounces:?}");
    assert!(depts.contains(&"architect"), "{bounces:?}");
    assert!(depts.contains(&"sculptor"), "{bounces:?}");
    assert!(depts.contains(&"lookdev"), "{bounces:?}");

    // 3. Score_10 < 8 fails VLM bar (`score_10 >= 8` required in v2.2.0).
    let (passed_7, s7, _, _, _) = evaluate_visual_critique_outcome(
        &[],
        Some(&json!({"passed": true, "score_10": 7, "defects": []})),
    );
    assert!(!passed_7, "score 7/10 must fail v2.2.0 bar");
    assert_eq!(s7, 7);

    let (passed_8, s8, _, _, _) = evaluate_visual_critique_outcome(
        &[],
        Some(&json!({"passed": true, "score_10": 8, "defects": []})),
    );
    assert!(passed_8, "score 8/10 with zero major defects passes");
    assert_eq!(s8, 8);

    // 4. Split visual_refs/{world,ui}/ collection + prompt formatting + e2e bundle UI.PROCEDURAL_FALLBACK_SLOP block.
    let dir = scratch_dir("p5-refs");
    std::fs::create_dir_all(dir.join(".openro/visual_refs/world")).unwrap();
    std::fs::create_dir_all(dir.join(".openro/visual_refs/ui")).unwrap();
    std::fs::create_dir_all(dir.join("art/ui")).unwrap();
    std::fs::write(dir.join(".openro/visual_refs/world/tower.png"), b"PNG").unwrap();
    std::fs::write(dir.join(".openro/visual_refs/ui/hud.png"), b"PNG").unwrap();
    std::fs::write(
        dir.join("art/ui/slices.json"),
        r#"{"sheet_source":"procedural_fallback"}"#,
    )
    .unwrap();

    let proj = ProjectRef { id: "v220-p5".into(), dir: dir.clone() };
    let (world_refs, ui_refs) = collect_split_visual_references(&proj, &json!({}));
    assert_eq!(world_refs.len(), 1);
    assert_eq!(ui_refs.len(), 1);

    let prompt = build_visual_compare_prompt_split(&[dir.join("shot.png")], &world_refs, &ui_refs);
    assert!(prompt.contains("WORLD vs WORLD"), "{prompt}");
    assert!(prompt.contains("UI vs UI"), "{prompt}");
    assert!(prompt.contains("WORLD.STRETCHED_NEURAL_ARCHITECTURE"), "{prompt}");
    assert!(prompt.contains("WORLD.COLOR_WASHED_CHARACTER"), "{prompt}");
    assert!(prompt.contains("UI.PROCEDURAL_FALLBACK_SLOP"), "{prompt}");
    assert!(prompt.contains("score_10 >= 8"), "{prompt}");

    let bundle = evaluate_e2e_prove_bundle(
        &proj,
        &json!({"passed": true}),
        &json!({"passed": true, "ok": true}),
        &[],
        &json!({"passed": true, "steps": [{"passed": true}]}),
    );
    assert_eq!(bundle["passed"], json!(false), "{bundle}");
    assert!(
        bundle["fail_codes"]
            .as_array()
            .unwrap()
            .iter()
            .any(|c| c == "UI.PROCEDURAL_FALLBACK_SLOP"),
        "{bundle}"
    );

    let _ = std::fs::remove_dir_all(&dir);
}
