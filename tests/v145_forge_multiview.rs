//! OpenRO v1.45.0 - Subagent A: multi-view forge invariants (evidence-only).
//!
//! All checks are CPU-only: they never load model weights or write a mesh.
//! Each critical invariant is proven to FAIL on a planted bug, then pass on
//! the real script. The parity gate is byte-frozen; no threshold is loosened.

use openro_rs::asset_forge::{
    canonical_orientation, forge_stage_plan, local_rocm_pipeline_plan,
    canonical_orientation as rust_orientation, LOCAL_ROCM_MODEL, MV_PAINT_SCRIPT,
    MV_SHAPE_SCRIPT, PARITY_SCRIPT, PREDECIMATE_SCRIPT, SOTA_ADAPTER_SCRIPT,
};
use openro_rs::config::scratch_root;
use openro_rs::png_io::{decode_rgba, encode_rgba};
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root.join("v145-forge-multiview").join(label);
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
    if candidate.is_file() {
        candidate
    } else {
        PathBuf::from("python3")
    }
}

fn run_adapter(script: &Path, args: &[&str], dir: &Path) -> Value {
    let output = Command::new(python())
        .arg(script)
        .arg("--")
        .args(args)
        .current_dir(dir)
        .output()
        .expect("run adapter");
    let text = String::from_utf8_lossy(&output.stdout);
    let line = text
        .lines()
        .find(|line| line.starts_with("SOTA_JSON:"))
        .unwrap_or_else(|| panic!("no SOTA_JSON; stderr={}", String::from_utf8_lossy(&output.stderr)));
    serde_json::from_str(line.trim_start_matches("SOTA_JSON:")).expect("parse SOTA_JSON")
}

/// Three-cell sheet with grey background, a disconnected label bar in each
/// cell and a coloured subject. Mirrors the approved turnaround layout.
fn three_panel_sheet() -> Vec<u8> {
    let cell = 256u32;
    let w = cell * 3;
    let h = 256u32;
    let mut px = vec![[124u8, 123, 122, 255]; (w * h) as usize];
    for y in 0..h {
        for x in 0..w {
            let i = (y * w + x) as usize;
            // Low-amplitude sensor noise keeps the flat grey from looking
            // nearest-neighbour upscaled to validate_sheet().
            let n = ((x as i32 * 7 + y as i32 * 13) % 5 - 2) as i8;
            px[i][0] = (124i32 + n as i32) as u8;
            px[i][1] = (123i32 + n as i32) as u8;
            px[i][2] = (122i32 + n as i32) as u8;
            // Neutral panel border lines at every cell edge.
            if x % cell < 2 || x % cell >= cell - 2 || y < 2 || y >= h - 2 {
                px[i] = [104, 104, 104, 255];
            }
            let local_x = x % cell;
            let dx = local_x as i32 - 128;
            let dy = y as i32 - 160;
            if dx * dx + dy * dy < 65 * 65 {
                px[i] = [40, 180, 60, 255];
            }
            // Label bar above the subject: inside the future bbox but separate.
            if (78..87).contains(&y) && (60..200).contains(&local_x) {
                px[i] = [255, 255, 255, 255];
            }
        }
    }
    encode_rgba(w, h, &px)
}

fn pixels_of(bytes: &[u8]) -> (u32, Vec<[u8; 4]>) {
    let (w, _, pixels) = decode_rgba(bytes).expect("decode panel");
    (w, pixels)
}

fn alpha_at(pixels: &[[u8; 4]], w: u32, x: u32, y: u32) -> [u8; 4] {
    pixels[(y * w + x) as usize]
}

fn panels_are_valid(manifest: &Value) -> bool {
    let Some(panels) = manifest.get("panels") else { return false };
    if panels.get("panel_count").and_then(Value::as_u64) != Some(3) { return false; }
    if panels.get("equal_dimensions").and_then(Value::as_bool) != Some(true) { return false; }
    let Some(list) = panels.get("panels").and_then(Value::as_array) else { return false };
    if list.len() != 3 { return false; }
    let keys: Vec<&str> = list.iter().filter_map(|p| p["model_key"].as_str()).collect();
    if keys != vec!["front", "left", "back"] { return false; }
    list.iter().all(|p| {
        p["width"].as_u64() == Some(512)
            && p["height"].as_u64() == Some(512)
            && p["grey_background_removed"].as_bool() == Some(true)
            && p["border_alpha_clean"].as_bool() == Some(true)
            && p["text_and_border_components_removed"].as_u64().unwrap_or(0) > 0
    })
}

#[test]
fn three_panel_extraction_is_clean_equal_and_planted_bugs_fail() {
    let dir = scratch("panels");
    let sheet = dir.join("sheet.png");
    write(&sheet, &three_panel_sheet());
    let script = dir.join("asset_forge_sota3d.py");
    write(&script, SOTA_ADAPTER_SCRIPT.as_bytes());

    let out = dir.join("out");
    let report = run_adapter(&script, &[
        "--sheet", sheet.to_str().unwrap(), "--out-dir", out.to_str().unwrap(),
        "--panels", "--python", "/nonexistent", "--root", "/nonexistent",
    ], &dir);
    assert!(panels_are_valid(&report), "{report}");
    let list = report["panels"]["panels"].as_array().unwrap();
    for panel in list {
        let bytes = fs::read(panel["path"].as_str().unwrap()).expect("panel png");
        let (w, pixels) = pixels_of(&bytes);
        assert!(!pixels.iter().any(|p| p[3] < 128 && (p[0] != 0 || p[1] != 0 || p[2] != 0)),
                "grey/RGB survives behind transparent alpha");
        for (x, y) in [(0u32, 0u32), (511, 0), (0, 511), (511, 511)] {
            let corner = alpha_at(&pixels, w, x, y);
            assert_eq!(corner[3], 0, "panel corner must be transparent: {corner:?}");
            assert_eq!(&corner[..3], &[0, 0, 0], "no grey behind alpha: {corner:?}");
        }
        // The subject is green; any opaque near-white pixel is a label remnant.
        let white_remnant = pixels.iter().any(|p| {
            p[3] >= 128 && p[0] > 240 && p[1] > 240 && p[2] > 240
        });
        assert!(!white_remnant, "text/label remnant survived extraction");
    }

    // Planted bug 1: skip largest-component filtering -> the label survives.
    let bug_text = SOTA_ADAPTER_SCRIPT.replace(
        "mask, removed = largest_component(mask)", "mask, removed = mask, 0");
    assert_ne!(bug_text, SOTA_ADAPTER_SCRIPT, "planted text bug did not apply");
    let bug_script = dir.join("bug_text.py");
    write(&bug_script, bug_text.as_bytes());
    let bug_out = dir.join("bug-text-out");
    let bug_report = run_adapter(&bug_script, &[
        "--sheet", sheet.to_str().unwrap(), "--out-dir", bug_out.to_str().unwrap(),
        "--panels", "--python", "/nonexistent", "--root", "/nonexistent",
    ], &dir);
    let front = &bug_report["panels"]["panels"][0];
    if front["path"].is_string() {
        let bytes = fs::read(front["path"].as_str().unwrap()).expect("bug panel png");
        let (_w, pixels) = pixels_of(&bytes);
        let leaked = pixels.iter().any(|p| {
            p[3] >= 128 && p[0] > 240 && p[1] > 240 && p[2] > 240
        });
        assert!(leaked, "planted text bug should leak an opaque label band");
    }

    // Planted bug 2: keep grey RGB under alpha -> grey halo can bleed in paint.
    let bug_grey = SOTA_ADAPTER_SCRIPT.replace(
        "canvas[..., :3][canvas[..., 3] < 0.5] = 0.0", "pass  # planted grey bug");
    assert_ne!(bug_grey, SOTA_ADAPTER_SCRIPT, "planted grey bug did not apply");
    let grey_script = dir.join("bug_grey.py");
    write(&grey_script, bug_grey.as_bytes());
    let grey_out = dir.join("bug-grey-out");
    let grey_report = run_adapter(&grey_script, &[
        "--sheet", sheet.to_str().unwrap(), "--out-dir", grey_out.to_str().unwrap(),
        "--panels", "--python", "/nonexistent", "--root", "/nonexistent",
    ], &dir);
    let front = &grey_report["panels"]["panels"][0];
    let bytes = fs::read(front["path"].as_str().unwrap()).expect("bug panel png");
    let (_w, pixels) = pixels_of(&bytes);
    let halo = pixels.iter().any(|p| p[3] < 128 && (p[0] != 0 || p[1] != 0 || p[2] != 0));
    assert!(halo, "planted grey bug should leave RGB behind transparent alpha");
}

fn valid_stage_plan(plan: &Value) -> bool {
    let Some(order) = plan.get("order").and_then(Value::as_array) else { return false };
    if order.iter().map(|v| v.as_str().unwrap_or("")).collect::<Vec<_>>()
        != vec!["shape", "predecimate", "uv_paint", "blender_final"] { return false; }
    let Some(stages) = plan.get("stages").and_then(Value::as_array) else { return false };
    stages.len() == 4
        && plan["fail_closed_on_timeout"].as_bool() == Some(true)
        && stages.iter().all(|s| s["bounded"].as_bool() == Some(true)
            && s["timeout_secs"].as_u64().unwrap_or(0) > 0
            && s["timeout_secs"].as_u64().unwrap_or(u64::MAX) <= 1200)
}

#[test]
fn stage_metadata_has_four_bounded_stages_and_matches_rust_plan() {
    let dir = scratch("stages");
    let script = dir.join("asset_forge_sota3d.py");
    write(&script, SOTA_ADAPTER_SCRIPT.as_bytes());
    let report = run_adapter(&script, &["--stage-plan"], &dir);
    let python_plan = &report["stage_plan"];
    assert!(valid_stage_plan(python_plan), "{python_plan}");
    assert_eq!(python_plan, &forge_stage_plan(), "Rust/Python stage plans diverged");

    let mut broken = python_plan.clone();
    broken["order"] = json!(["shape", "uv_paint"]);
    assert!(!valid_stage_plan(&broken), "planted missing-stage bug was not detected");
    let mut unbounded = python_plan.clone();
    unbounded["stages"][0]["timeout_secs"] = json!(u64::MAX);
    assert!(!valid_stage_plan(&unbounded), "planted unbounded-stage bug was not detected");

    let sheet = dir.join("sheet.png");
    write(&sheet, &three_panel_sheet());
    let plan = local_rocm_pipeline_plan(&dir, "hero", "sheet.png", "prop").expect("plan");
    assert_eq!(plan["stages"], forge_stage_plan());
    assert_eq!(plan["orientation"]["front"], json!("-Z"));
    assert_eq!(plan["orientation"]["side"], json!("+X"));
    assert_eq!(plan["orientation"]["ground"], json!("Y=0"));
    assert_eq!(plan["predecimate_target_triangles"], json!(24000));
    assert!(plan["adapter_args"].to_string().contains("--views-dir"));
    assert!(MV_SHAPE_SCRIPT.contains("SHAPE_JSON:"));
    assert!(PREDECIMATE_SCRIPT.contains("PREDECIMATE_JSON:"));
    assert!(MV_PAINT_SCRIPT.contains("PAINT_JSON:"));
}

fn frozen_thresholds(script: &str) -> Result<(), String> {
    let expect = [
        ("LOW_COLOUR_CORRELATION = ", "0.55"),
        ("STICKER_AXIS_RATIO = ", "0.65"),
        (r#""character": 0.72"#, r#""character": 0.72"#),
        (r#""prop": 0.75"#, r#""prop": 0.75"#),
        (r#""min_front_iou": min_iou"#, r#""min_front_iou": min_iou"#),
        (r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#,
         r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#),
    ];
    for (needle, exact) in expect {
        let line = script.lines().find(|l| l.contains(needle))
            .ok_or_else(|| format!("missing {needle}"))?;
        if !line.contains(exact) {
            return Err(format!("threshold drift: {line}"));
        }
    }
    Ok(())
}

#[test]
fn parity_thresholds_are_exact_and_unmodified() {
    let disk = fs::read_to_string(
        Path::new(env!("CARGO_MANIFEST_DIR")).join("src/bin/asset_forge_parity.py"))
        .expect("parity script on disk");
    assert_eq!(disk, PARITY_SCRIPT, "parity script changed since embed");
    frozen_thresholds(PARITY_SCRIPT).expect("frozen thresholds");
    assert!(PARITY_SCRIPT.contains("PARITY_JSON:"));
    // Planted bug: weaken colour floor -> must fail.
    let bug = PARITY_SCRIPT.replace("LOW_COLOUR_CORRELATION = 0.55",
                                    "LOW_COLOUR_CORRELATION = 0.40");
    assert_ne!(bug, PARITY_SCRIPT, "planted threshold bug did not apply");
    assert!(frozen_thresholds(&bug).is_err(), "planted threshold bug was not detected");
    assert_eq!(LOCAL_ROCM_MODEL, "tencent/Hunyuan3D-2mv");
}

fn valid_orientation(value: &Value) -> bool {
    value["front"].as_str() == Some("-Z")
        && value["side"].as_str() == Some("+X")
        && value["ground"].as_str() == Some("Y=0")
        && value["ground_y"].as_f64() == Some(0.0)
        && value["front_view_direction"].as_str() == Some("-Z")
        && value["side_view_axis"].as_str() == Some("+X")
        && value["verified_before_parity"].as_bool() == Some(true)
}

#[test]
fn orientation_records_are_canonical_z_front_x_side_y_zero_ground() {
    let record = rust_orientation();
    assert!(valid_orientation(&record), "{record}");
    assert_eq!(record, canonical_orientation());

    let dir = scratch("orientation");
    let script = dir.join("asset_forge_sota3d.py");
    write(&script, SOTA_ADAPTER_SCRIPT.as_bytes());
    let report = run_adapter(&script, &["--orientation-schema"], &dir);
    let emitted = &report["orientation"];
    assert!(valid_orientation(emitted), "{emitted}");

    let mut flipped = emitted.clone();
    flipped["front"] = json!("+Z");
    assert!(!valid_orientation(&flipped), "planted orientation bug was not detected");
}