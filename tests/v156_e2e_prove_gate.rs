//! OpenRO v1.56.0 Planted-Bug Tests: Real Fail-Closed E2E Proof & Hard UI/World/Pixel Gates.

use openro_rs::e2e_prove::{
    audit_screenshot_file, audit_screenshot_pixels, evaluate_e2e_prove_bundle,
    evaluate_world_craft_audit, luau_for_functional_e2e_journey, luau_for_world_craft_audit,
    run_e2e_prove,
};
use openro_rs::playtest::{build_live_ui_craft_report, luau_for_verify_ui_craft};
use openro_rs::png_io::encode_rgba;
use openro_rs::projects::{ProjectRef, MANIFEST_FILE};
use openro_rs::server::Shared;
use openro_rs::studio_plugin::render_companion_lua;
use serde_json::{json, Value};
use std::path::PathBuf;

fn make_solid_png(w: u32, h: u32, px: [u8; 4]) -> Vec<u8> {
    encode_rgba(w, h, &vec![px; (w * h) as usize])
}

#[test]
fn pure_2d_projects_run_2d_e2e_proof_instead_of_422() {
    let dir = std::env::temp_dir().join(format!("openro-v156-pure-2d-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    let project = ProjectRef {
        id: "pure-2d".to_string(),
        dir: dir.clone(),
    };
    let shared = Shared::new(None, "Pure 2D test".to_string());
    // Missing screenshot stops both 2D and 3D paths with 400 (pure_2d no longer returns 422).
    let body = json!({"screenshot_paths": ["missing.png"]});
    std::fs::write(dir.join(MANIFEST_FILE), r#"{"pure_2d":true}"#).unwrap();
    let (status_2d, message_2d) = run_e2e_prove(&shared, &project, &body).unwrap_err();
    std::fs::write(dir.join(MANIFEST_FILE), r#"{"pure_2d":false}"#).unwrap();
    let (status_3d, _) = run_e2e_prove(&shared, &project, &body).unwrap_err();

    assert_eq!(status_2d, 400, "pure_2d should validate inputs and run 2D proof instead of 422: {message_2d}");
    assert_eq!(status_3d, 400);

    // Without live Studio attached, pure_2d fails closed with 503 (never 422).
    std::fs::write(dir.join(MANIFEST_FILE), r#"{"pure_2d":true}"#).unwrap();
    let (status_offline, msg_offline) = run_e2e_prove(&shared, &project, &json!({})).unwrap_err();
    assert_eq!(status_offline, 503, "{msg_offline}");

    std::fs::remove_dir_all(&dir).unwrap();
}

fn clean_ui_parsed() -> Value {
    json!({
        "ok": true,
        "screen_guis": ["MainHud"],
        "ui_images_bound": 12,
        "slice_chrome_active": 8,
        "opaque_parent_violations": 0,
        "image_backed_buttons": 8,
        "bare_buttons": 0,
        "blank_buttons": 0,
        "opaque_black_empty_boxes": 0,
        "coregui_playerlist_enabled": false,
        "coregui_playerlist_overlaps": 0,
        "low_contrast_texts": 0,
        "text_truncated": 0,
        "modal_hud_collisions": 0,
        "empty_viewports": 0,
        "edge_overflows": 0,
        "billboard_pixel_bloats": 0,
        "modal_highlight_bleeds": 0,
        "panel_candidates": 12,
        "panel_covered": 11,
    })
}

fn clean_world_parsed() -> Value {
    json!({
        "ok": true,
        "architectural_landmarks": 18,
        "unique_mesh_assets": 10,
        "horizon_enclosure": true,
        "quadrants_covered": 4,
        "global_shadows": true,
        "has_sky": true,
        "has_atmosphere": true,
        "has_color_correction": true,
        "has_bloom": true,
        "has_sun_rays": true,
        "undressed_npcs": [],
        "lollipop_trees": [],
    })
}

#[test]
fn screenshot_pixel_audit_rejects_glare_and_void_and_passes_achx_references() {
    let home = PathBuf::from(std::env::var("HOME").unwrap_or_default());
    let tapsim_plaza = home.join("Work/scratch/tapsim-studio-qa/01_hub_plaza.png");
    let acx_stage = home.join("Work/scratch/acx-studio-qa/stage.png");
    let achx_1 = home.join("Work/scratch/achx-references/achx_thumb_1.png");
    let achx_2 = home.join("Work/scratch/achx-references/achx_thumb_2.png");

    if tapsim_plaza.is_file() {
        let rep = audit_screenshot_file(&tapsim_plaza).expect("decode tapsim 01_hub_plaza.png");
        assert_eq!(rep["passed"], json!(false), "blown-out plaza must fail: {rep}");
        assert!(
            rep["fail_codes"].as_array().unwrap().contains(&json!("PIXEL.EXPOSURE_GLARE")),
            "{rep}"
        );
    }

    if acx_stage.is_file() {
        let rep = audit_screenshot_file(&acx_stage).expect("decode acx stage.png");
        assert_eq!(rep["passed"], json!(false), "dark void stage must fail: {rep}");
        assert!(
            rep["fail_codes"].as_array().unwrap().contains(&json!("PIXEL.BLACK_VOID")),
            "{rep}"
        );
    }

    if achx_1.is_file() && achx_2.is_file() {
        let r1 = audit_screenshot_file(&achx_1).expect("decode achx_thumb_1.png");
        let r2 = audit_screenshot_file(&achx_2).expect("decode achx_thumb_2.png");
        assert_eq!(r1["passed"], json!(true), "achx_thumb_1 must pass: {r1}");
        assert_eq!(r2["passed"], json!(true), "achx_thumb_2 must pass: {r2}");
    }

    // Synthetic deterministic planted-bug pixel checks (always run even without /scratch refs)
    let glare_png = make_solid_png(64, 64, [252, 252, 252, 255]);
    let glare_rep = audit_screenshot_pixels(&glare_png, &[]).unwrap();
    assert_eq!(glare_rep["passed"], json!(false), "{glare_rep}");
    assert!(glare_rep["fail_codes"].as_array().unwrap().contains(&json!("PIXEL.EXPOSURE_GLARE")));

    let void_png = make_solid_png(64, 64, [4, 4, 6, 255]);
    let void_rep = audit_screenshot_pixels(&void_png, &[]).unwrap();
    assert_eq!(void_rep["passed"], json!(false), "{void_rep}");
    assert!(void_rep["fail_codes"].as_array().unwrap().contains(&json!("PIXEL.BLACK_VOID")));

    let flat_png = make_solid_png(64, 64, [120, 128, 136, 255]);
    let flat_rep = audit_screenshot_pixels(&flat_png, &[]).unwrap();
    assert_eq!(flat_rep["passed"], json!(false), "{flat_rep}");
    assert!(flat_rep["fail_codes"].as_array().unwrap().contains(&json!("PIXEL.FLAT_OR_BLANK")));
}

#[test]
fn companion_plugin_cannot_fake_playtest_pass() {
    let lua = render_companion_lua(18837, "abcdef0123456789abcdef0123456789");
    assert!(
        lua.contains("RunService:IsRunning()"),
        "playtest command must require RunService:IsRunning()"
    );
    assert!(
        lua.contains("playtest_requires_live_play_solo"),
        "playtest command must return playtest_requires_live_play_solo when not running"
    );
    assert!(
        !lua.contains("status = \"passed\""),
        "companion plugin must NEVER fabricate status = \"passed\""
    );
}

#[test]
fn planted_ui_craft_fail_gates_block_truncation_collisions_empty_viewports_and_overflow() {
    let tmp = std::env::temp_dir().join(format!("openro-v156-ui-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(&tmp).unwrap();
    let proj = ProjectRef {
        id: "ui-planted-test".to_string(),
        dir: tmp.clone(),
    };

    let clean = build_live_ui_craft_report(&proj, &clean_ui_parsed());
    assert_eq!(clean["passed"], json!(true), "{clean}");

    for (field, path_field, expected_code) in [
        ("text_truncated", "text_truncated_paths", "UI.TEXT_TRUNCATED"),
        ("modal_hud_collisions", "modal_hud_collision_paths", "UI.MODAL_HUD_COLLISION"),
        ("empty_viewports", "empty_viewport_paths", "UI.EMPTY_VIEWPORT"),
        ("edge_overflows", "edge_overflow_paths", "UI.EDGE_OVERFLOW"),
        ("billboard_pixel_bloats", "billboard_pixel_bloat_paths", "UI.BILLBOARD_PIXEL_BLOAT"),
        ("modal_highlight_bleeds", "modal_highlight_bleed_paths", "UI.MODAL_HIGHLIGHT_BLEED"),
    ] {
        let mut bad = clean_ui_parsed();
        bad[field] = json!(1);
        bad[path_field] = json!(["PlayerGui.MainHud.PlantedBug"]);
        let rep = build_live_ui_craft_report(&proj, &bad);
        assert_eq!(rep["passed"], json!(false), "{field} must fail closed: {rep}");
        assert!(
            rep["fail_codes"].as_array().unwrap().contains(&json!(expected_code)),
            "expected {expected_code} in {rep}"
        );
    }

    let luau = luau_for_verify_ui_craft();
    for marker in [
        "TextFits",
        "modalHudCollisions",
        "emptyViewports",
        "edgeOverflows",
        "billboardPixelBloats",
        "modalHighlightBleeds",
        "AlwaysOnTop",
        "MaxDistance",
    ] {
        assert!(luau.contains(marker), "missing {marker} in luau_for_verify_ui_craft");
    }

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn planted_world_density_lighting_and_bundle_gates_fail_closed() {
    let tmp = std::env::temp_dir().join(format!("openro-v156-world-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(&tmp).unwrap();
    let proj = ProjectRef {
        id: "world-planted-test".to_string(),
        dir: tmp.clone(),
    };

    let good_world = evaluate_world_craft_audit(&clean_world_parsed());
    assert_eq!(good_world["passed"], json!(true), "{good_world}");

    let mut low_density = clean_world_parsed();
    low_density["architectural_landmarks"] = json!(5);
    low_density["unique_mesh_assets"] = json!(3);
    let rep_low = evaluate_world_craft_audit(&low_density);
    assert_eq!(rep_low["passed"], json!(false), "{rep_low}");
    assert!(rep_low["fail_codes"].as_array().unwrap().contains(&json!("WORLD.LOW_DENSITY")));

    let mut no_enclosure = clean_world_parsed();
    no_enclosure["horizon_enclosure"] = json!(false);
    let rep_enc = evaluate_world_craft_audit(&no_enclosure);
    assert_eq!(rep_enc["passed"], json!(false), "{rep_enc}");
    assert!(rep_enc["fail_codes"].as_array().unwrap().contains(&json!("WORLD.NO_HORIZON_ENCLOSURE")));

    let mut bad_light = clean_world_parsed();
    bad_light["has_sun_rays"] = json!(false);
    let rep_light = evaluate_world_craft_audit(&bad_light);
    assert_eq!(rep_light["passed"], json!(false), "{rep_light}");
    assert!(rep_light["fail_codes"].as_array().unwrap().contains(&json!("WORLD.LIGHTING_INCOMPLETE")));

    let mut lollipop = clean_world_parsed();
    lollipop["lollipop_trees"] = json!(["Tree1"]);
    let rep_lol = evaluate_world_craft_audit(&lollipop);
    assert_eq!(rep_lol["passed"], json!(false), "{rep_lol}");
    assert!(rep_lol["fail_codes"].as_array().unwrap().contains(&json!("WORLD.LOLLIPOP_TREE")));

    // Bundle gate: fails if console errors > 0 or pixel fails, passes only when all pass
    let ui_ok = build_live_ui_craft_report(&proj, &clean_ui_parsed());
    let px_ok = json!({ "ok": true, "passed": true, "fail_codes": [] });
    let j_bad = json!({ "ok": true, "console_error_count": 2, "failed_asset_load_count": 0 });
    let bundle_fail = evaluate_e2e_prove_bundle(&proj, &ui_ok, &good_world, &[px_ok.clone()], &j_bad);
    assert_eq!(bundle_fail["passed"], json!(false), "{bundle_fail}");
    assert!(bundle_fail["fail_codes"].as_array().unwrap().contains(&json!("CONSOLE.RUNTIME_ERRORS")));

    let j_ok = json!({ "ok": true, "console_error_count": 0, "failed_asset_load_count": 0 });
    let bundle_ok = evaluate_e2e_prove_bundle(&proj, &ui_ok, &good_world, &[px_ok.clone()], &j_ok);
    assert_eq!(bundle_ok["passed"], json!(true), "{bundle_ok}");

    // Bundle propagation checks for v1.56.1 UI gates
    for (field, code) in [
        ("billboard_pixel_bloats", "UI.BILLBOARD_PIXEL_BLOAT"),
        ("modal_highlight_bleeds", "UI.MODAL_HIGHLIGHT_BLEED"),
    ] {
        let mut bad_ui = clean_ui_parsed();
        bad_ui[field] = json!(1);
        let ui_bad = build_live_ui_craft_report(&proj, &bad_ui);
        let bundle_bad = evaluate_e2e_prove_bundle(&proj, &ui_bad, &good_world, &[px_ok.clone()], &j_ok);
        assert_eq!(bundle_bad["passed"], json!(false), "{bundle_bad}");
        assert!(bundle_bad["fail_codes"].as_array().unwrap().contains(&json!(code)), "{bundle_bad}");
    }

    assert!(luau_for_world_craft_audit().contains("OPENRO_V011:"));
    assert!(luau_for_functional_e2e_journey().contains("OPENRO_V011:"));
    assert!(luau_for_verify_ui_craft().contains("OPENRO_V011:"));

    let _ = std::fs::remove_dir_all(&tmp);
}
