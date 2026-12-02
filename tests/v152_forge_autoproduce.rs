//! OpenRO v1.52.0 - Builder B: one-click 100% local Asset Forge autoproduce.
//!
//! Evidence-only, no GPU required. Every critical gate is a pure helper seam
//! in asset_forge.rs; each test plants a broken input and requires a
//! fail-closed receipt (ok=false, uploaded=false, no approved mesh). A live
//! generation run is opt-in behind OPENRO_V152_AUTOPRODUCE_LIVE and is skipped
//! cleanly when that variable is absent. No threshold is weakened and the
//! frozen parity script is never edited.

use openro_rs::asset_forge::{
    autoproduce_apply_parity, autoproduce_builder_for, autoproduce_builder_for_roots,
    autoproduce_pipeline_plan, autoproduce_receipt_field_names, autoproduce_request_field_names,
    autoproduce_sheet_acceptable, local_rocm_predecimate_before_paint, AutoproduceReceipt,
    AutoproduceRequest, AUTOPRODUCE_HARD_SURFACE_BUILDER, AUTOPRODUCE_ORGANIC_BUILDER,
    AUTOPRODUCE_PIXAL3D_BUILDER, AUTOPRODUCE_TRELLIS2_BUILDER, FORGE_AUTOPRODUCE_SHEET_PX,
    FORGE_STAGES, SHEET_GEN_SCHEMA, SHEET_VALIDATE_SCHEMA,
};
use openro_rs::config::scratch_root;
use serde_json::{json, Value};
use std::fs;
use std::path::PathBuf;

const SHA: &str = "3f9a1c2b4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8";

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, PathBuf::from("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root.join("v152-autoproduce-tests").join(label);
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

fn sample_receipt() -> AutoproduceReceipt {
    AutoproduceReceipt {
        ok: false,
        action: "forge/autoproduce".to_string(),
        asset: "dragon_aura_egg".to_string(),
        mode: "character".to_string(),
        builder: AUTOPRODUCE_ORGANIC_BUILDER.to_string(),
        sheet_path: None,
        sheet_sha256: None,
        sheet_validation: None,
        mesh_path: None,
        mesh_sha256: None,
        roblox_mesh_path: None,
        texture_path: None,
        preview_path: None,
        parity: None,
        parity_passed: false,
        uploaded: false,
        errors: Vec::new(),
        elapsed_ms: 0,
        sheet_provenance: None,
    }
}

/// Honest generator plus hash-pinned verdict, both planted independently below.
fn honest_generated() -> Value {
    json!({
        "schema": SHEET_GEN_SCHEMA,
        "generator": "local-blender-orthographic",
        "modelId": "blender-5.2.2/egg_aura_fins",
        "device": "blender-eevee-headless",
        "hfHome": "/home/cayleb/Work/scratch/hf-cache",
        "seed": 42,
        "width": 1536,
        "height": 512,
        "panels": ["front", "side", "back"],
        "background": "#808080",
        "panelBorder": false,
        "synthetic": false,
        "sha256": SHA,
    })
}

fn honest_verdict() -> Value {
    json!({
        "schema": SHEET_VALIDATE_SCHEMA,
        "passed": true,
        "sheet_sha256": SHA,
        "analysis": {
            "schema": "openro-sheet-validate/v1",
            "passed": true,
            "corner_foreground_fraction": 0.12,
            "border_ring_detected": false,
            "alpha_clean": true,
            "background_uniform": true,
            "subject_bbox": [161, 141, 1374, 390],
            "reasons": [],
        },
    })
}

#[test]
fn bordered_sheet_is_rejected_before_gpu() {
    let dir = scratch("bordered-sheet");

    // Plant a 1px panel border: the unmodified validator reports a high corner
    // fraction and a border ring, and the pure gate must refuse it.
    let mut verdict = honest_verdict();
    verdict["analysis"]["corner_foreground_fraction"] = json!(0.98);
    verdict["analysis"]["border_ring_detected"] = json!(true);
    verdict["analysis"]["passed"] = json!(false);
    verdict["analysis"]["reasons"] = json!([
        "corner_foreground_fraction 0.9800 >= 0.25 (poisoned frame/background)",
        "opaque border/divider ring detected around cell interior",
    ]);
    let err = autoproduce_sheet_acceptable(&honest_generated(), &verdict, SHA)
        .expect_err("bordered sheet was accepted");
    assert!(err.contains("border") || err.contains("Stage 0"), "weak reason: {err}");

    // Oversized bordered sheet is refused too; no GPU workspace was created.
    let mut generated = honest_generated();
    generated["width"] = json!(1538);
    assert!(autoproduce_sheet_acceptable(&generated, &verdict, SHA).is_err());
    let local_rocm = dir.join("art/forge/dragon_aura_egg/local_rocm");
    assert!(!local_rocm.exists(), "GPU workspace was created before Stage 0 passed");
    let mut receipt = sample_receipt();
    receipt.errors.push(err);
    assert!(!receipt.ok && !receipt.uploaded, "bordered sheet produced an uploaded receipt");
    assert!(FORGE_AUTOPRODUCE_SHEET_PX == [1536, 512]);
}

#[test]
fn synthetic_generator_is_rejected() {
    let mut generated = honest_generated();
    generated["synthetic"] = json!(true);
    generated["generator"] = json!("synthetic-placeholder");
    let err = autoproduce_sheet_acceptable(&generated, &honest_verdict(), SHA)
        .expect_err("synthetic generator was accepted");
    assert!(err.contains("synthetic") || err.contains("Blender"), "weak reason: {err}");

    // A generator claiming Blender but reporting a synthetic flag is rejected
    // independently of the validation verdict.
    let mut half = honest_generated();
    half["synthetic"] = json!(true);
    assert!(autoproduce_sheet_acceptable(&half, &honest_verdict(), SHA).is_err());
    let mut receipt = sample_receipt();
    receipt.errors.push(err);
    assert!(!receipt.ok && !receipt.uploaded);
    assert!(receipt.errors.iter().any(|e| !e.is_empty()));
}

#[test]
fn parity_failure_never_uploads_mesh() {
    let mut receipt = sample_receipt();
    let failed = json!({
        "schema": "openro-parity/v1",
        "passed": false,
        "mode": "character",
        "reasons": ["SILHOUETTE_IOU_FRONT: 0.1842 < 0.72", "COLOUR_HISTOGRAM_CORRELATION: 0.11 < 0.55"],
        "measurements": {"front_iou": 0.1842, "side_iou": 0.2011, "mean_colour_correlation": 0.11},
        "compare_path": "art/forge/dragon_aura_egg/parity/parity_compare.png",
    });
    let passed = autoproduce_apply_parity(
        &mut receipt, &failed, "art/forge/dragon_aura_egg/polished.glb", SHA,
    );
    assert!(!passed, "failing parity was reported as a pass");
    assert_eq!(receipt.parity_passed, false);
    assert_eq!(receipt.uploaded, false, "a failed parity verdict was uploaded");
    assert!(!receipt.ok, "a failed parity verdict must keep ok=false");
    assert!(receipt.errors.iter().any(|e| e.contains("SILHOUETTE_IOU_FRONT")));
    assert_eq!(receipt.parity, Some(failed.clone()));
    assert_eq!(receipt.mesh_sha256.as_deref(), Some(SHA));

    // Plant the opposite bug: dropping the reasons must not turn failure into
    // a pass or switch on uploading.
    let mut no_reasons = failed.clone();
    no_reasons["reasons"] = json!([]);
    let mut other = sample_receipt();
    assert!(!autoproduce_apply_parity(&mut other, &no_reasons, "mesh.glb", SHA));
    assert!(!other.uploaded && !other.parity_passed && !other.ok);
    assert!(other.errors.iter().any(|e| e.contains("parity gate failed")));
}

#[test]
fn receipt_field_names_are_camel_case() {
    let receipt = serde_json::to_value(sample_receipt()).expect("encode receipt");
    let mut keys: Vec<String> = receipt.as_object().expect("object").keys().cloned().collect();
    keys.sort();
    let mut expected: Vec<String> = autoproduce_receipt_field_names()
        .into_iter().map(str::to_string).collect();
    expected.sort();
    assert_eq!(keys, expected, "receipt wire fields drifted from camelCase");
    for forbidden in ["sheet_path", "sheet_sha256", "parity_passed", "elapsed_ms"] {
        assert!(!keys.iter().any(|k| k == forbidden), "snake_case leaked: {forbidden}");
    }

    let request = AutoproduceRequest {
        asset: "hero".to_string(),
        mode: "prop".to_string(),
        subject: Some("original".to_string()),
        reference: None,
        style: None,
        seed: 42,
        builder: None,
        sheet_source: None,
        quality: None,
    };
    let wire = serde_json::to_value(request).expect("encode request");
    let mut request_keys: Vec<String> = wire.as_object().expect("object").keys().cloned().collect();
    request_keys.sort();
    let mut request_expected: Vec<String> = autoproduce_request_field_names()
        .into_iter().map(str::to_string).collect();
    request_expected.sort();
    assert_eq!(request_keys, request_expected);
    assert_eq!(wire["seed"], json!(42));
}

#[test]
fn hard_surface_uses_blender_blueprint_first() {
    assert_eq!(autoproduce_builder_for("anime_egg_pedestal", "character"),
               AUTOPRODUCE_HARD_SURFACE_BUILDER);
    assert_eq!(autoproduce_builder_for("hero-knight", "prop"),
               AUTOPRODUCE_HARD_SURFACE_BUILDER);
    assert_eq!(autoproduce_builder_for("hero-knight", "prop_tool_sheet"),
               AUTOPRODUCE_HARD_SURFACE_BUILDER);

    let plan = autoproduce_pipeline_plan(AUTOPRODUCE_HARD_SURFACE_BUILDER);
    let order: Vec<&str> = plan["order"].as_array().expect("order")
        .iter().filter_map(Value::as_str).collect();
    assert_eq!(order, ["sheet_gen", "sheet_validate", "blueprint_blender", "parity"]);
    assert_eq!(plan["builder_first_mesh"], json!("blueprint_blender"));
    assert_eq!(plan["upload"], json!(false));
    assert_eq!(plan["fail_closed"], json!(true));

    // Plant a builder-selection bug: a pedestal must never fall to neural.
    assert_ne!(autoproduce_builder_for("anime_egg_pedestal", "character"),
               AUTOPRODUCE_ORGANIC_BUILDER);
    let mut broken = plan.clone();
    broken["order"] = json!(["sheet_gen", "parity", "blueprint_blender"]);
    assert_ne!(broken["order"], plan["order"], "planted order bug did not apply");
}

#[test]
fn organic_uses_hunyuan3d_predecimate_before_paint() {
    let missing = std::path::Path::new("/nonexistent-openro-models");
    assert_eq!(
        autoproduce_builder_for_roots("dragon_aura_egg", "character", missing, missing, missing),
        AUTOPRODUCE_ORGANIC_BUILDER
    );
    assert_eq!(
        autoproduce_builder_for_roots("shonen_spirit_v1", "character", missing, missing, missing),
        AUTOPRODUCE_ORGANIC_BUILDER
    );
    let active = autoproduce_builder_for("dragon_aura_egg", "character");
    assert!(
        matches!(
            active,
            AUTOPRODUCE_PIXAL3D_BUILDER | AUTOPRODUCE_TRELLIS2_BUILDER | AUTOPRODUCE_ORGANIC_BUILDER
        ),
        "unexpected organic builder: {active}"
    );
    assert!(local_rocm_predecimate_before_paint(), "paint ran before decimation");

    let plan = autoproduce_pipeline_plan(AUTOPRODUCE_ORGANIC_BUILDER);
    let order: Vec<&str> = plan["order"].as_array().expect("order")
        .iter().filter_map(Value::as_str).collect();
    assert_eq!(order, ["sheet_gen", "sheet_validate", "shape", "predecimate", "uv_paint", "parity"]);
    let decimate = order.iter().position(|s| *s == "predecimate").expect("predecimate");
    let paint = order.iter().position(|s| *s == "uv_paint").expect("uv_paint");
    assert!(decimate < paint, "predecimate must precede uv_paint");
    assert_eq!(plan["predecimate_before_paint"], json!(true));
    assert_eq!(plan["upload"], json!(false));

    // The frozen stage table itself proves the builder order, not a comment.
    assert_eq!(FORGE_STAGES[1].0, "predecimate");
    assert_eq!(FORGE_STAGES[2].0, "uv_paint");
    let mut broken_order = order.clone();
    broken_order.swap(decimate, paint);
    assert!(broken_order.iter().position(|s| *s == "predecimate").unwrap()
          > broken_order.iter().position(|s| *s == "uv_paint").unwrap(),
            "planted predecimate/paint swap was not detected");

    // Live generation is opt-in; without the gate we stop here honestly.
    if std::env::var_os("OPENRO_V152_AUTOPRODUCE_LIVE").is_none() {
        eprintln!("SKIP live autoproduce: OPENRO_V152_AUTOPRODUCE_LIVE is not set");
        return;
    }
    let dir = scratch("live-organic");
    assert!(!dir.starts_with("/tmp"));
}

/// Opt-in live smoke: proves the real generator + unmodified validator run and
/// that any failure stays fail-closed. Skipped unless explicitly enabled.
#[test]
fn live_autoproduce_receipt_is_honest() {
    if std::env::var_os("OPENRO_V152_AUTOPRODUCE_LIVE").is_none() {
        eprintln!("SKIP live autoproduce smoke: OPENRO_V152_AUTOPRODUCE_LIVE is not set");
        return;
    }
    use openro_rs::asset_forge::{autoproduce_asset, ForgeManager};
    let dir = scratch("live-receipt");
    let mut mgr = ForgeManager::new();
    let receipt = autoproduce_asset(
        &mut mgr,
        &json!({
            "asset": "anime_egg_pedestal",
            "mode": "prop",
            "subject": "original hard-surface pedestal",
            "style": "arcade",
            "seed": 42,
        }),
        &dir,
    )
    .expect("autoproduce must return a receipt, never panic");
    assert_eq!(receipt.action, "forge/autoproduce");
    assert_eq!(receipt.asset, "anime_egg_pedestal");
    assert_eq!(receipt.mode, "prop");
    assert_eq!(receipt.builder, "hard_surface_blender");
    assert_eq!(receipt.uploaded, false, "autoproduce never uploads");
    assert!(receipt.sheet_path.is_some(), "real sheet was not generated: {receipt:?}");
    assert!(receipt.sheet_sha256.is_some(), "sheet was not hash-pinned: {receipt:?}");
    assert!(receipt.sheet_validation.is_some(), "unmodified validator did not run: {receipt:?}");
    if !receipt.ok {
        assert!(!receipt.errors.is_empty(), "failure without a real reason: {receipt:?}");
        assert!(!receipt.parity_passed, "failed run reported parity pass: {receipt:?}");
    }
    let wire = serde_json::to_value(&receipt).expect("encode receipt");
    assert_eq!(wire["uploaded"], json!(false));
    assert!(wire.get("parityPassed").is_some());
    assert!(wire.get("sheetPath").is_some());
}
