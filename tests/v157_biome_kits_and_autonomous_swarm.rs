//! OpenRO v1.57.0 Integration Tests: Multi-Biome Blender World Kits,
//! Mobile Progressive JPEG E2E Previews, and Autonomous Swarm Prompt Discipline.

use openro_rs::e2e_prove::{emit_e2e_mobile_previews, save_mobile_jpeg_preview};
use openro_rs::png_io::encode_rgba;
use openro_rs::projects::ProjectRef;
use openro_rs::swarm_default::{infer_biome_theme, infer_realm_preset, plan_from_chat, TaskSize};
use openro_rs::world_kit::{theme_assets, world_kit_generate, WORLD_KIT_THEMES};
use serde_json::json;
use std::path::PathBuf;

fn scratch_dir(tag: &str) -> PathBuf {
    let dir = openro_rs::config::scratch_root()
        .join(format!("openro-v157-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn world_kit_generates_all_six_studio_realm_presets_with_pbr_maps() {
    assert_eq!(
        WORLD_KIT_THEMES,
        &["sanctuary", "harbor", "metro", "citadel", "valley", "skyisland"]
    );
    let root = scratch_dir("themes");

    for theme in WORLD_KIT_THEMES {
        let list = theme_assets(theme).expect("known theme");
        assert!(!list.is_empty(), "empty asset list for {theme}");
        let out_rel = format!("assets/meshes_{theme}");
        let res = world_kit_generate(
            &root,
            &json!({
                "theme": theme,
                "out_dir": out_rel,
                "tex_size": 256,
            }),
        )
        .unwrap_or_else(|e| panic!("theme {theme} failed: {e}"));

        assert_eq!(res["ok"], json!(true), "{res}");
        assert_eq!(res["theme"], json!(*theme), "{res}");
        assert_eq!(res["count"], json!(list.len()), "{res}");

        for asset in list {
            let mesh_p = root.join(&out_rel).join(format!("{asset}.mesh"));
            let png_p = root.join(&out_rel).join(format!("{asset}.png"));
            let albedo_p = root.join(&out_rel).join(format!("{asset}_albedo.png"));
            let normal_p = root.join(&out_rel).join(format!("{asset}_normal.png"));
            let rough_p = root.join(&out_rel).join(format!("{asset}_roughness.png"));
            let mbytes = std::fs::read(&mesh_p).unwrap_or_else(|e| panic!("read {}: {e}", mesh_p.display()));
            assert!(
                mbytes.starts_with(b"version 2.00\n"),
                "{} missing Roblox FileMesh v2.00 header",
                mesh_p.display()
            );
            assert!(mbytes.len() > 64, "{} too small", mesh_p.display());
            for p in [&png_p, &albedo_p, &normal_p, &rough_p] {
                let pbytes = std::fs::read(p).unwrap_or_else(|e| panic!("read {}: {e}", p.display()));
                assert!(pbytes.starts_with(b"\x89PNG\r\n\x1a\n"), "{} invalid PNG", p.display());
            }
        }
    }

    // Invalid theme rejected cleanly via sanitize_slug / allowlist
    assert!(world_kit_generate(&root, &json!({ "theme": "../escape" })).is_err());
    assert!(world_kit_generate(&root, &json!({ "theme": "unknown_biome" })).is_err());

    let _ = std::fs::remove_dir_all(&root);
}

#[test]
fn e2e_prove_mobile_jpeg_preview_is_bounded_and_progressive() {
    let root = scratch_dir("jpeg");
    let proj = ProjectRef {
        id: "v157-jpeg-test".to_string(),
        dir: root.clone(),
    };

    // Synthesize a high-detail 1920x1080 PNG (worst-case resize + compression test)
    let w = 1920usize;
    let h = 1080usize;
    let mut pixels = Vec::with_capacity(w * h);
    for y in 0..h {
        for x in 0..w {
            let r = ((x * 7 + y * 3) % 256) as u8;
            let g = ((x * 5 + y * 11) % 256) as u8;
            let b = ((x * 13 + y * 2) % 256) as u8;
            pixels.push([r, g, b, 255]);
        }
    }
    let png_bytes = encode_rgba(w as u32, h as u32, &pixels);
    let src_png = root.join("01_test_shot_1920x1080.png");
    std::fs::write(&src_png, &png_bytes).unwrap();

    let single_jpg = root.join("direct_preview.jpg");
    let meta = save_mobile_jpeg_preview(&png_bytes, &single_jpg).expect("encode preview jpeg");
    assert_eq!(meta["progressive"], json!(true), "{meta}");
    assert!(meta["width"].as_u64().unwrap() <= 800, "{meta}");
    let jpg_bytes = std::fs::read(&single_jpg).unwrap();
    assert!(jpg_bytes.starts_with(&[0xFF, 0xD8, 0xFF]), "invalid JPEG header");
    assert!(
        jpg_bytes.len() < 120 * 1024,
        "preview JPEG exceeded 120 KB cap: {} bytes",
        jpg_bytes.len()
    );

    let previews = emit_e2e_mobile_previews(&proj, &[src_png], Some(&png_bytes));
    assert_eq!(previews.len(), 2, "{previews:?}");
    for item in &previews {
        let rel = item["path"].as_str().unwrap();
        let abs = root.join(rel);
        assert!(abs.is_file(), "missing {}", abs.display());
        let len = std::fs::metadata(&abs).unwrap().len();
        assert!(len < 120 * 1024, "{} exceeded 120 KB ({len} B)", abs.display());
    }
    assert!(root.join("build/reports/e2e-prove-previews/live_play_solo.jpg").is_file());
    assert!(root.join("build/reports/e2e-prove-previews/01_test_shot_1920x1080.jpg").is_file());

    let _ = std::fs::remove_dir_all(&root);
}

#[test]
fn swarm_default_enforces_biome_world_kit_faces_clothing_billboards_and_e2e_prove() {
    assert_eq!(infer_realm_preset("Build a stealth vault relic raid game"), "citadel");
    assert_eq!(infer_realm_preset("Build a pirate corsair harbor simulator"), "harbor");
    assert_eq!(infer_realm_preset("Build a cyberpunk neon metropolis battler"), "metro");
    assert_eq!(infer_realm_preset("Build a highland meadow ruins simulator"), "valley");
    assert_eq!(infer_realm_preset("Build a floating sky citadel simulator"), "skyisland");
    assert_eq!(infer_biome_theme("Build a stylized tap simulator"), "sanctuary");

    let plan = plan_from_chat("build a full stylized vault relic raid simulator with UI, systems and monetization");
    assert_eq!(plan.size, TaskSize::FullStudio);

    let t1 = plan.briefs.iter().find(|b| b.id == "t1").expect("t1 brief");
    assert!(t1.done_criteria.contains("terrain_sculpt"), "{}", t1.done_criteria);
    assert!(t1.done_criteria.contains("scene_graph_plan"), "{}", t1.done_criteria);
    assert!(t1.done_criteria.contains("citadel"), "{}", t1.done_criteria);

    let t2 = plan.briefs.iter().find(|b| b.id == "t2").expect("t2 brief");
    assert!(t2.done_criteria.contains("world_kit_generate"), "{}", t2.done_criteria);
    assert!(t2.done_criteria.contains("citadel"), "{}", t2.done_criteria);
    assert!(t2.done_criteria.contains("r15_clothing_generate"), "{}", t2.done_criteria);

    let t3 = plan.briefs.iter().find(|b| b.id == "t3").expect("t3 brief");
    assert!(t3.done_criteria.contains("BillboardGui"), "{}", t3.done_criteria);
    assert!(t3.done_criteria.contains("UDim2.fromScale"), "{}", t3.done_criteria);
    assert!(t3.done_criteria.contains("MaxDistance <= 52"), "{}", t3.done_criteria);
    assert!(t3.done_criteria.contains("ModalManager"), "{}", t3.done_criteria);
    assert!(t3.done_criteria.contains("Highlight"), "{}", t3.done_criteria);

    let t4 = plan.briefs.iter().find(|b| b.id == "t4").expect("t4 brief");
    assert!(t4.done_criteria.contains("anime_face_generate"), "{}", t4.done_criteria);
}
