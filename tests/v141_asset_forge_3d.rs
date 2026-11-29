//! OpenRO v1.41.0 — Asset Forge 3D fixes, evidence-first tests.
//!
//! Covers the three real defects: a fused 3-view sheet fed to a single-image
//! model, no pixel rejection of flat slabs, and MOD.BEVEL false failures on
//! organically triangulated sculpts. Every gate is driven with synthetic PNGs
//! and metrics so it runs offline with no provider, GPU or Blender process.

use openro_rs::asset_forge::{
    build_hero_prompt, evaluate_turntable, isolate_hero_input, manifest_for, mesh_args,
    HERO_BG, HERO_FOREGROUND_RATIO, SLAB_MIN_THICKNESS_RATIO, TRIPO_MC_RESOLUTION,
    ForgeSession, ImageTo3dProvider, ProviderPlan,
};
use openro_rs::mesh_audit::{evaluate_gate, is_sharp_box_offender};
use openro_rs::png_io::{decode_rgba, encode_rgba};
use openro_rs::taste::TasteDna;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

/// A generated 1536x512 FRONT/SIDE/BACK turnaround on flat mid-grey: three
/// separated foreground blobs, exactly the image that broke image-to-3D.
fn turnaround_sheet() -> Vec<u8> {
    let (w, h) = (1536u32, 512u32);
    let bg = [HERO_BG[0], HERO_BG[1], HERO_BG[2], 255];
    let mut px = vec![bg; (w * h) as usize];
    let colors = [[88u8, 247, 3, 255], [255, 0, 200, 255], [20, 200, 255, 255]];
    for (cell, color) in colors.iter().enumerate() {
        let cx = (cell as u32) * 512 + 256;
        for y in 200..360u32 {
            for x in (cx - 60)..(cx + 60) {
                px[y as usize * w as usize + x as usize] = *color;
            }
        }
    }
    encode_rgba(w, h, &px)
}

/// Eight angle frames with a centred object of a chosen width. Background is
/// the same solid studio colour Blender writes.
fn angle_frames(object_w: u32, colors: &[[u8; 4]], alternate: bool) -> Vec<Vec<u8>> {
    let (w, h) = (256u32, 256u32);
    let bg = [90u8, 95, 100, 255];
    let object_h = 120u32;
    let mut frames = Vec::new();
    for i in 0..8 {
        let mut px = vec![bg; (w * h) as usize];
        let ow = if alternate && i % 2 == 1 { (object_w / 4).max(24) } else { object_w };
        let ox = (w - ow) / 2;
        let oy = (h - object_h) / 2;
        for y in 0..object_h {
            for x in 0..ow {
                px[(oy + y) as usize * w as usize + (ox + x) as usize] =
                    colors[(x as usize + y as usize + i) % colors.len()];
            }
        }
        frames.push(encode_rgba(w, h, &px));
    }
    frames
}

fn vibrant() -> [[u8; 4]; 3] {
    [[88, 247, 3, 255], [255, 0, 200, 255], [20, 200, 255, 255]]
}

fn good_geometry() -> Value {
    json!({
        "triangles": 320,
        "connected_components": 4,
        "unique_normals": 48,
        "axis_aligned_face_ratio": 0.42,
        "hull_aabb_ratio": 0.55,
        "aabb": [1.5, 1.8, 2.1],
    })
}

fn slab_geometry() -> Value {
    let mut g = good_geometry();
    g["aabb"] = json!([0.2, 2.0, 2.0]);
    g
}

// ---------------------------------------------------------------------------
// 1. Single-view hero input (the root cause of stonks_kiosk_v2)
// ---------------------------------------------------------------------------

#[test]
fn hero_prompt_is_single_view_and_names_the_design_reference_rule() {
    let tokens = json!({
        "subject": "chunky neon kiosk",
        "dna": { "color": { "palette": ["#58F703", "#FF00C8"] } },
        "api_key": "sk-HERO-LEAK"
    });
    let p = build_hero_prompt("prop_tool_sheet", &tokens, Some("art/references/kiosk-sheet.png")).unwrap();
    assert!(p.contains("exactly ONE object"));
    assert!(p.contains("3/4-front"));
    assert!(p.contains("DESIGN REFERENCE ONLY"));
    assert!(p.contains("one centred object"));
    assert!(p.contains("#808080"));
    assert!(p.contains("SLIGHT bevel"));
    assert!(p.contains("zero featureless grey or white slabs"));
    assert!(p.contains("no text, no callouts"));
    assert!(p.contains("ONE 512x512 square PNG"));
    assert!(p.contains("#58F703"));
    assert!(!p.contains("sk-HERO-LEAK"));
    assert!(!p.contains("api_key"));
    assert!(build_hero_prompt("magic", &tokens, None).is_err());
}

#[test]
fn hero_input_from_triptych_is_one_centred_object_not_three_blobs() {
    // Broken behavior: the 1536x512 sheet went straight to TripoSR, producing
    // a fused flat slab. The fix must crop one cell and recompose to a square.
    let hero = isolate_hero_input(&turnaround_sheet(), 512).unwrap();
    assert_eq!(hero.cells_detected, 3, "a turnaround sheet has three cells");
    let (w, h, px) = decode_rgba(&hero.png).unwrap();
    assert_eq!((w, h), (512, 512), "hero must be square, never a 3:1 sheet");
    let is_foreground = |p: &[u8; 4]| -> bool {
        p[0].abs_diff(HERO_BG[0]).max(p[1].abs_diff(HERO_BG[1])).max(p[2].abs_diff(HERO_BG[2])) > 18
    };
    let mut total = 0u64;
    let mut columns = vec![false; w as usize];
    let mut min_x = w;
    let mut max_x = 0u32;
    let mut min_y = h;
    let mut max_y = 0u32;
    for (i, p) in px.iter().enumerate() {
        if !is_foreground(p) {
            continue;
        }
        total += 1;
        let x = (i as u32) % w;
        let y = (i as u32) / w;
        columns[x as usize] = true;
        min_x = min_x.min(x);
        max_x = max_x.max(x);
        min_y = min_y.min(y);
        max_y = max_y.max(y);
    }
    assert!(total > 1000, "the isolated front view must be visible");
    // A triptych would leave three separated column clusters; a single hero
    // leaves exactly one, even when it spans both halves of the square frame.
    let clusters = columns.iter().fold((0u32, false), |(n, inside), &filled| {
        if filled && !inside { (n + 1, true) } else { (n, filled) }
    }).0;
    assert_eq!(clusters, 1, "no side/back views may reach image-to-3D");
    assert!(((min_x + max_x) / 2).abs_diff(w / 2) < 8, "object must be centred");
    let object_span = (max_x - min_x + 1).max(max_y - min_y + 1) as f64 / h as f64;
    assert!((object_span - HERO_FOREGROUND_RATIO).abs() < 0.03, "span {object_span}");
    // Four corners are the exact neutral background.
    for p in [px[0], px[w as usize - 1], px[(h - 1) as usize * w as usize], px[px.len() - 1]] {
        assert_eq!(&p[0..3], &HERO_BG);
        assert_eq!(p[3], 255);
    }
}

#[test]
fn already_isolated_alpha_hero_is_kept_as_a_single_view() {
    let (w, h) = (256u32, 256u32);
    let mut px = vec![[0u8, 0, 0, 0]; (w * h) as usize];
    for y in 88..168u32 {
        for x in 88..168u32 {
            px[y as usize * w as usize + x as usize] = [255, 32, 32, 255];
        }
    }
    let hero = isolate_hero_input(&encode_rgba(w, h, &px), 256).unwrap();
    assert_eq!(hero.cells_detected, 1);
    let (dw, dh, out) = decode_rgba(&hero.png).unwrap();
    assert_eq!((dw, dh), (256, 256));
    assert_eq!(&out[0][0..3], &HERO_BG);
    assert_eq!(out[128 * dw as usize + 128][0], 255, "object stays centred");
}

#[test]
fn provider_argv_uses_high_res_single_hero_and_no_rembg() {
    let plan = ProviderPlan {
        name: "tripo-local-cpu".to_string(),
        version: "test".to_string(),
        python: PathBuf::from("/opt/venv/bin/python"),
        runner: PathBuf::from("/opt/TripoSR/run.py"),
        model: "stabilityai/TripoSR".to_string(),
        root: PathBuf::from("/opt"),
    };
    let hero = Path::new("/opt/hero-input.png");
    let args = mesh_args(&plan, hero, Path::new("/opt/out"), false);
    assert_eq!(TRIPO_MC_RESOLUTION, 256, "the old forge forced 128");
    assert!(args.windows(2).any(|w| w[0] == "--mc-resolution" && w[1] == "256"));
    assert!(args.contains(&"--no-remove-bg".to_string()));
    assert_eq!(args.iter().filter(|a| a.ends_with(".png")).count(), 1, "one input image only");
    assert!(args.contains(&hero.to_string_lossy().to_string()));
    assert!(args.windows(2).any(|w| w[0] == "--model-save-format" && w[1] == "obj"));
    let hosted = ImageTo3dProvider::parse("hosted").unwrap();
    assert_ne!(hosted, ImageTo3dProvider::LocalTripoSr);
}

// ---------------------------------------------------------------------------
// 2. Turntable pixel rejection
// ---------------------------------------------------------------------------

#[test]
fn flat_slab_is_rejected_by_pixels_and_geometry() {
    let frames = angle_frames(160, &vibrant(), true);
    let verdict = evaluate_turntable(&frames, Some(&slab_geometry()));
    assert_eq!(verdict.measurements["view_width_ratio"], 0.25);
    assert_eq!(verdict.measurements["thin_aabb_ratio"], 0.1);
    assert!(!verdict.passed, "slab must not reach approval: {}", verdict.to_json());
    assert!(verdict.reasons.iter().any(|r| r.contains("pancake slab")), "{:?}", verdict.reasons);
    assert!(verdict.reasons.iter().any(|r| r.contains("silhouette")), "{:?}", verdict.reasons);
    assert!(SLAB_MIN_THICKNESS_RATIO > verdict.measurements["thin_aabb_ratio"].as_f64().unwrap());
}

#[test]
fn vibrant_chunky_turnaround_is_accepted() {
    let frames = angle_frames(120, &vibrant(), false);
    let verdict = evaluate_turntable(&frames, Some(&good_geometry()));
    assert!(verdict.passed, "a real chunky prop must pass: {}", verdict.to_json());
    assert!(verdict.reasons.is_empty());
    assert_eq!(verdict.measurements["view_width_ratio"], 1.0);
    assert!(verdict.measurements["mean_chroma"].as_f64().unwrap() > 10.0);
}

#[test]
fn monochrome_blob_is_rejected_even_with_good_geometry() {
    let frames = angle_frames(120, &[[70, 70, 70, 255]], false);
    let verdict = evaluate_turntable(&frames, Some(&good_geometry()));
    assert!(!verdict.passed);
    assert!(verdict.reasons.iter().any(|r| r.contains("monochrome blob")), "{:?}", verdict.reasons);
}

#[test]
fn fragmented_geometry_is_rejected() {
    let mut geometry = good_geometry();
    geometry["connected_components"] = json!(60);
    let verdict = evaluate_turntable(&angle_frames(120, &vibrant(), false), Some(&geometry));
    assert!(!verdict.passed);
    assert!(verdict.reasons.iter().any(|r| r.contains("fragmented")), "{:?}", verdict.reasons);
}

#[test]
fn degenerate_geometry_is_rejected() {
    let mut geometry = good_geometry();
    geometry["triangles"] = json!(8);
    let verdict = evaluate_turntable(&angle_frames(120, &vibrant(), false), Some(&geometry));
    assert!(!verdict.passed);
    assert!(verdict.reasons.iter().any(|r| r.contains("degenerate")), "{:?}", verdict.reasons);
}

#[test]
fn planted_bug_mutant_gate_accepts_the_slab_the_real_gate_rejects() {
    // The broken gate looked only at pixel widths and ignored geometry: a 0.25
    // ratio sat above its pixel-only floor, so this exact slab was approved.
    let frames = angle_frames(160, &vibrant(), true);
    let mutant_accepts = evaluate_turntable(&frames, None).passed;
    assert!(mutant_accepts, "the planted mutant must accept the slab");
    let real = evaluate_turntable(&frames, Some(&slab_geometry()));
    assert!(!real.passed, "the real gate must fail where the mutant passes");
    // A second mutant: a crude axis-aligned box with no colour must be refused.
    let mut boxy = slab_geometry();
    boxy["axis_aligned_face_ratio"] = json!(1.0);
    boxy["unique_normals"] = json!(6);
    let verdict = evaluate_turntable(&angle_frames(120, &[[70, 70, 70, 255]], false), Some(&boxy));
    assert!(!verdict.passed);
    assert!(verdict.reasons.iter().any(|r| r.contains("box or slab")));
}

#[test]
fn undecodeable_frames_cannot_silently_pass_the_gate() {
    let verdict = evaluate_turntable(&[b"not a png".to_vec()], Some(&good_geometry()));
    assert!(!verdict.passed);
    assert!(verdict.reasons.iter().any(|r| r.contains("could not be decoded")));
}

// ---------------------------------------------------------------------------
// 3. MOD.BEVEL sculpted-vs-box discrimination
// ---------------------------------------------------------------------------

#[test]
fn organic_sculptured_mesh_with_low_bevel_ratio_passes() {
    let dna = TasteDna::baseline("v141-organic").model3d;
    let sculpted = json!({
        "triangles": 320,
        "connected_components": 4,
        "unique_normals": 48,
        "axis_aligned_face_ratio": 0.42,
        "hull_aabb_ratio": 0.55,
        "bevel_ratio": 0.01,
    });
    assert!(!is_sharp_box_offender(&sculpted, &dna));
    let (passed, defects) = evaluate_gate(&sculpted, &dna);
    assert!(passed, "organic triangulated surface must not fail: {defects:?}");
    assert!(!defects.iter().any(|d| d["rule_id"] == "MOD.BEVEL"), "{defects:?}");
}

#[test]
fn crude_box_still_fails_with_mod_bevel() {
    let dna = TasteDna::baseline("v141-box").model3d;
    let cube = json!({
        "triangles": 12,
        "connected_components": 1,
        "unique_normals": 6,
        "axis_aligned_face_ratio": 1.0,
        "hull_aabb_ratio": 1.0,
        "bevel_ratio": 0.0,
    });
    assert!(is_sharp_box_offender(&cube, &dna));
    let (passed, defects) = evaluate_gate(&cube, &dna);
    assert!(!passed);
    assert!(defects.iter().any(|d| d["rule_id"] == "MOD.BEVEL"), "{defects:?}");
    // A flat slab with many triangles but no normal diversity is also a box offender.
    let slab = json!({
        "triangles": 320,
        "connected_components": 1,
        "unique_normals": 6,
        "axis_aligned_face_ratio": 0.98,
        "hull_aabb_ratio": 0.2,
        "bevel_ratio": 0.0,
    });
    assert!(is_sharp_box_offender(&slab, &dna));
}

// ---------------------------------------------------------------------------
// 4. Provenance records the hero input
// ---------------------------------------------------------------------------

#[test]
fn manifest_distinguishes_reference_sheet_from_hero_input() {
    let mut session = ForgeSession::new("kiosk", "prop_tool_sheet");
    session.sheet_path = Some("art/forge/kiosk/sheet.png".to_string());
    session.sheet_sha256 = Some("sheet-hash".to_string());
    session.hero_input_path = Some("art/forge/kiosk/hero-input.png".to_string());
    session.hero_input_sha256 = Some("hero-hash".to_string());
    session.hero_source_path = Some("art/forge/kiosk/sheet.png".to_string());
    let manifest = manifest_for(&session);
    let inputs = manifest["inputs"].as_array().unwrap();
    assert_eq!(inputs[0]["role"], "reference_sheet");
    let hero = inputs.iter().find(|i| i["role"] == "image_to_3d_hero_input").unwrap();
    assert_eq!(hero["sha256"], "hero-hash");
    assert_eq!(hero["source"], "art/forge/kiosk/sheet.png");
}


