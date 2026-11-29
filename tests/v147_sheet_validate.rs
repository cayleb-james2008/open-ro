//! OpenRO v1.47 - Stage 0/1 sheet validation, builder advice and cold-review plan.
//!
//! CPU-only evidence: no weights, no GPU, no mesh, no parity changes. Every
//! critical invariant is proven to FAIL on a planted bug before it is trusted.

use openro_rs::asset_forge::{
    cold_review_plan, cold_review_plan_ok, handle_forge_action, recommend_builder,
    require_sheet_validation, sheet_verdict_ok, ForgeManager, BUILDER_RECOMMENDATION_SCHEMA,
    COLD_REVIEW_MIN_PANEL_PX, COLD_REVIEW_SCHEMA, FORGE_ACTIONS,
    ORGANIC_NEURAL_RECOMMENDATION, PROP_BLUEPRINT_RECOMMENDATION, SHEET_CORNER_FRACTION_MAX,
    SHEET_VALIDATE_SCRIPT, SHEET_VALIDATE_SCHEMA,
};
use openro_rs::config::scratch_root;
use openro_rs::png_io::encode_rgba;
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root.join("v147-sheet-validate").join(label).join(std::process::id().to_string());
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

fn write(path: &Path, bytes: &[u8]) {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).expect("parent");
    }
    fs::write(path, bytes).expect("write fixture");
}

fn python() -> PathBuf {
    let candidate = openro_rs::asset_forge::sota3d_python_path();
    if candidate.is_file() { candidate } else { PathBuf::from("python3") }
}

fn run_validator(script: &Path, sheet: &Path) -> Value {
    let output = Command::new(python())
        .arg(script)
        .arg("--sheet")
        .arg(sheet)
        .current_dir(script.parent().unwrap_or(Path::new(".")))
        .output()
        .expect("run sheet validator");
    let text = String::from_utf8_lossy(&output.stdout);
    let line = text.lines().find(|l| l.starts_with("PYJSON:")).unwrap_or_else(|| {
        panic!("no PYJSON verdict; stderr={}", String::from_utf8_lossy(&output.stderr))
    });
    serde_json::from_str(line.trim_start_matches("PYJSON:")).expect("parse verdict")
}

// Three-cell turnaround fixture. frame paints a dark 3px ring around every
// cell (the pepe poisoning pattern); dividers paints opaque cell boundaries.
fn make_sheet(frame: bool, dividers: bool, semi_alpha: bool) -> Vec<u8> {
    let cell = 256u32;
    let w = cell * 3;
    let h = cell;
    let mut px = vec![[124u8, 123, 122, 255]; (w * h) as usize];
    for y in 0..h {
        for x in 0..w {
            let i = (y * w + x) as usize;
            let lx = x % cell;
            if frame && (lx < 3 || lx >= cell - 3 || y < 3 || y >= h - 3) {
                px[i] = [18, 18, 18, 255];
            }
            // Interior cell boundaries only: image corners stay grey so the
            // corner-sampled background estimate is not poisoned.
            if dividers && x > 0 && x < w - 1 && (lx == 0 || lx == cell - 1) {
                px[i] = [20, 20, 20, 255];
            }
            let dx = lx as i32 - 128;
            let dy = y as i32 - 160;
            if dx * dx + dy * dy < 34 * 34 {
                px[i] = [40, 180, 60, 255];
            }
        }
    }
    if semi_alpha {
        px[(10 * w + 10) as usize][3] = 128;
    }
    encode_rgba(w, h, &px)
}

fn validator_script(dir: &Path) -> PathBuf {
    let script = dir.join("asset_forge_sheet_validate.py");
    write(&script, SHEET_VALIDATE_SCRIPT.as_bytes());
    script
}

#[test]
fn dark_frame_sheet_is_rejected_with_explicit_reasons() {
    let dir = scratch("dark-frame");
    let script = validator_script(&dir);
    let sheet = dir.join("sheet.png");
    write(&sheet, &make_sheet(true, false, false));
    let verdict = run_validator(&script, &sheet);
    assert_eq!(verdict["schema"], json!(SHEET_VALIDATE_SCHEMA));
    assert_eq!(verdict["passed"], json!(false));
    let fraction = verdict["corner_foreground_fraction"].as_f64().unwrap();
    assert!(fraction >= SHEET_CORNER_FRACTION_MAX, "fraction={fraction}");
    assert_eq!(verdict["border_ring_detected"], json!(true));
    let reasons = verdict["reasons"].as_array().unwrap().iter()
        .filter_map(Value::as_str).collect::<Vec<_>>().join(" ");
    assert!(reasons.contains("corner_foreground_fraction"), "{reasons}");
    assert!(reasons.contains("ring"), "{reasons}");
    assert!(verdict["subject_bbox"].is_array());
}

#[test]
fn uniform_background_sheet_is_accepted() {
    let dir = scratch("uniform");
    let script = validator_script(&dir);
    let sheet = dir.join("sheet.png");
    write(&sheet, &make_sheet(false, true, false));
    let v = run_validator(&script, &sheet);
    assert_eq!(v["passed"], json!(true), "{v}");
    assert_eq!(v["background_uniform"], json!(true));
    assert_eq!(v["alpha_clean"], json!(true));
    assert_eq!(v["border_ring_detected"], json!(false));
    assert_eq!(v["has_panel_dividers"], json!(true));
    assert!(v["corner_foreground_fraction"].as_f64().unwrap() < SHEET_CORNER_FRACTION_MAX);
    assert!(v["reasons"].as_array().unwrap().is_empty(), "{v}");
    assert!(v["subject_bbox"].is_array());
    // Clean alpha is also required: a semi-transparent pixel is a fail.
    let bad = dir.join("semi-alpha.png");
    write(&bad, &make_sheet(false, true, true));
    let bad_v = run_validator(&script, &bad);
    assert_eq!(bad_v["alpha_clean"], json!(false));
    assert_eq!(bad_v["passed"], json!(false));
}

#[test]
fn opaque_panel_dividers_are_detected_without_border_ring_false_positive() {
    let dir = scratch("dividers");
    let script = validator_script(&dir);
    let sheet = dir.join("sheet.png");
    write(&sheet, &make_sheet(false, true, false));
    let with = run_validator(&script, &sheet);
    assert_eq!(with["has_panel_dividers"], json!(true));
    assert!(with["divider_x"].as_array().unwrap().contains(&json!(256)));
    assert_eq!(with["border_ring_detected"], json!(false));
    let plain = dir.join("plain.png");
    write(&plain, &make_sheet(false, false, false));
    let without = run_validator(&script, &plain);
    assert_eq!(without["has_panel_dividers"], json!(false));
    assert_ne!(with["divider_x"], without["divider_x"]);
}

#[test]
fn prop_and_character_builder_recommendations_are_non_blocking() {
    let box_prop = json!({"box_like": true, "shape_class": "box_like", "passed": true});
    let organic = json!({"box_like": false, "shape_class": "organic", "passed": true});
    let prop = recommend_builder(&box_prop, "prop_tool_sheet");
    assert_eq!(prop["builder"], json!(PROP_BLUEPRINT_RECOMMENDATION));
    assert_eq!(prop["quality"], Value::Null);
    let character = recommend_builder(&organic, "character_sheet");
    assert_eq!(character["builder"], json!(ORGANIC_NEURAL_RECOMMENDATION));
    assert_eq!(character["quality"], json!("standard"));
    assert_eq!(prop["schema"], json!(BUILDER_RECOMMENDATION_SCHEMA));
    assert_eq!(prop["blocking"], json!(false));
    assert_eq!(prop["owner_approval_required"], json!(true));
    assert_eq!(character["blocking"], json!(false));
    assert_eq!(recommend_builder(&box_prop, "character_sheet")["builder"],
               json!(ORGANIC_NEURAL_RECOMMENDATION));

    // Exposed in the sota3d plan and status without changing the gate.
    let dir = scratch("recommendation");
    let project = dir.join("proj");
    fs::create_dir_all(&project).unwrap();
    let sheet_rel = "art/forge/default/sheet.png";
    write(&project.join(sheet_rel), &make_sheet(false, true, false));
    let mut mgr = ForgeManager::new();
    handle_forge_action(&mut mgr, "forge/sheet", &json!({"mode": "prop_tool_sheet", "sheet_path": sheet_rel}), &project).unwrap();
    let validated = handle_forge_action(&mut mgr, "forge/sheet_validate", &json!({}), &project).unwrap();
    assert_eq!(validated["passed"], json!(true));
    assert_eq!(validated["analysis"]["builder_recommendation"]["builder"], json!(PROP_BLUEPRINT_RECOMMENDATION));
    let status = handle_forge_action(&mut mgr, "forge/status", &json!({}), &project).unwrap();
    assert_eq!(status["builder_recommendation"]["builder"], json!(PROP_BLUEPRINT_RECOMMENDATION));
    assert_eq!(status["builder_recommendation"]["blocking"], json!(false));
    assert_eq!(status["stage"], json!("sheet"), "validation must not change the stage");
    let probe = handle_forge_action(&mut mgr, "forge/sota3d", &json!({}), &project).unwrap();
    assert_eq!(probe["builder_recommendation"]["blocking"], json!(false));
    assert!(FORGE_ACTIONS.contains(&"sheet_validate"));
    let plan = openro_rs::asset_forge::local_rocm_pipeline_plan(&project, "default", sheet_rel, "prop").unwrap();
    assert_eq!(plan["builder_recommendation"]["builder"], json!(PROP_BLUEPRINT_RECOMMENDATION));
    assert_eq!(plan["parity"]["unmodified"], json!(true));
    assert_eq!(plan["fail_closed"], json!(true));
}

#[test]
fn sota3d_generate_fails_closed_without_a_current_sheet_validation() {
    let dir = scratch("fail-closed");
    let project = dir.join("proj");
    fs::create_dir_all(&project).unwrap();
    let sheet_rel = "art/forge/default/sheet.png";
    write(&project.join(sheet_rel), &make_sheet(false, true, false));
    let mut mgr = ForgeManager::new();
    handle_forge_action(&mut mgr, "forge/sheet", &json!({"sheet_path": sheet_rel}), &project).unwrap();
    let err = handle_forge_action(&mut mgr, "forge/sota3d", &json!({"generate": true}), &project).unwrap_err();
    assert!(err.contains("sheet_validate"), "{err}");
    let validated = handle_forge_action(&mut mgr, "forge/sheet_validate", &json!({}), &project).unwrap();
    assert_eq!(validated["passed"], json!(true));
    let session = mgr.get("default").unwrap();
    assert!(require_sheet_validation(&project, session, sheet_rel).is_ok());

    // A different sheet must invalidate the hash-pinned verdict.
    write(&project.join(sheet_rel), &make_sheet(true, false, false));
    let stale = handle_forge_action(&mut mgr, "forge/sota3d", &json!({"generate": true}), &project).unwrap_err();
    assert!(stale.contains("sheet_validate"), "{stale}");
    assert!(stale.contains("stale") || stale.contains("rerun"), "{stale}");
    let session = mgr.get("default").unwrap();
    assert!(require_sheet_validation(&project, session, sheet_rel).is_err());

    // A failed Stage 0 verdict can never authorise generation either.
    write(&project.join(sheet_rel), &make_sheet(true, false, false));
    let rejected = handle_forge_action(&mut mgr, "forge/sheet_validate", &json!({}), &project).unwrap();
    assert_eq!(rejected["passed"], json!(false));
    assert!(handle_forge_action(&mut mgr, "forge/sota3d", &json!({"generate": true}), &project).is_err());
}

#[test]
fn planted_bug_negatives_are_detected() {
    let dir = scratch("planted-bugs");
    let script = validator_script(&dir);
    let dark = dir.join("dark.png");
    write(&dark, &make_sheet(true, false, false));
    let good = dir.join("good.png");
    write(&good, &make_sheet(false, true, false));
    let clean = run_validator(&script, &dark);

    // Bug 1: neutralise both blocking checks -> the poisoned frame passes.
    let loose = SHEET_VALIDATE_SCRIPT
        .replace("MAX_CORNER_FOREGROUND = 0.25", "MAX_CORNER_FOREGROUND = 0.99")
        .replace("border_ring = True", "border_ring = False");
    assert_ne!(loose, SHEET_VALIDATE_SCRIPT);
    let loose_script = dir.join("bug_threshold.py");
    write(&loose_script, loose.as_bytes());
    assert_eq!(run_validator(&loose_script, &dark)["passed"], json!(true));
    assert_eq!(clean["passed"], json!(false));

    // Bug 2: suppress ring detection only -> the corner check still fails,
    // but the dark frame is no longer named as a ring.
    let no_ring = SHEET_VALIDATE_SCRIPT.replace("border_ring = True", "border_ring = False");
    assert_ne!(no_ring, SHEET_VALIDATE_SCRIPT);
    let no_ring_script = dir.join("bug_ring.py");
    write(&no_ring_script, no_ring.as_bytes());
    let bug = run_validator(&no_ring_script, &dark);
    assert_eq!(bug["border_ring_detected"], json!(false));
    let bug_reasons = bug["reasons"].as_array().unwrap().iter()
        .filter_map(Value::as_str).collect::<Vec<_>>().join(" ");
    assert!(!bug_reasons.contains("ring"), "{bug_reasons}");

    // Bug 3: Rust verdict checker must reject tampered or incomplete verdicts.
    let analysis = run_validator(&script, &good);
    let verdict = json!({
        "schema": SHEET_VALIDATE_SCHEMA, "passed": true,
        "sheet_sha256": "abc", "analysis": analysis,
    });
    assert!(sheet_verdict_ok(&verdict, "abc"));
    assert!(!sheet_verdict_ok(&verdict, "different-hash"), "stale hash accepted");
    let mut inflated = verdict.clone();
    inflated["analysis"]["corner_foreground_fraction"] = json!(0.99);
    assert!(!sheet_verdict_ok(&inflated, "abc"));
    let mut ring = verdict.clone();
    ring["analysis"]["border_ring_detected"] = json!(true);
    assert!(!sheet_verdict_ok(&ring, "abc"));
    let mut missing = verdict.clone();
    missing["analysis"].as_object_mut().unwrap().remove("subject_bbox");
    assert!(!sheet_verdict_ok(&missing, "abc"));

    // Bug 4: cold-review plan must refuse 288px, upscaled or fabricated evidence.
    let plan = cold_review_plan(&dir, "case", "art/forge/case/mesh.glb", "art/forge/case/sheet.png").unwrap();
    let mut small = plan.clone();
    small["panel_px"] = json!(288);
    assert!(!cold_review_plan_ok(&small));
    let mut upscaled = plan.clone();
    upscaled["upscale"] = json!(true);
    assert!(!cold_review_plan_ok(&upscaled));
    let mut fabricated = plan.clone();
    fabricated["fabricated"] = json!(true);
    assert!(!cold_review_plan_ok(&fabricated));
}

#[test]
fn cold_review_plan_targets_real_size_artifacts_under_ops() {
    let dir = scratch("cold-review-plan");
    let plan = cold_review_plan(&dir, "pepe", "art/forge/pepe/mesh.glb", "art/forge/pepe/sheet.png").unwrap();
    assert!(cold_review_plan_ok(&plan));
    assert_eq!(plan["schema"], json!(COLD_REVIEW_SCHEMA));
    assert_eq!(plan["angles"].as_array().unwrap().len(), 8);
    assert!(plan["panel_px"].as_u64().unwrap() >= COLD_REVIEW_MIN_PANEL_PX as u64);
    assert_eq!(plan["out_dir"], json!("ops/forge/pepe/review"));
    assert_eq!(plan["upscale"], json!(false));
    assert_eq!(plan["fabricated"], json!(false));
    assert_eq!(plan["sheet_crops"].as_array().unwrap().len(), 3);
    assert!(plan["composite"].as_str().unwrap().ends_with("turntable-1024-composite.png"));
}
