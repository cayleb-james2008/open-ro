//! Integration tests for OpenRO v1.39.0:
//! 1. Universal Game Analyzer & Taste Capture (strict, deterministic, game-agnostic DNA)
//! 2. Elevated verify-ui-craft (text-fit, legible proportions, taste adherence, motion)
//! 3. Headless Blender turntable + non-blocky 3D quality gate
//! 4. Embedded + muted-by-default Studio containment

use openro_rs::mesh_audit::{audit_project_meshes, evaluate_gate, glb_json};
use openro_rs::png_io::encode_rgba;
use openro_rs::studio_audio::{muted_env, AudioMode};
use openro_rs::studio_confinement::{normalize_display, plan_studio_spawn};
use openro_rs::taste::audit::{audit, rule_ids};
use openro_rs::taste::dna::{TasteDna, TASTE_SCHEMA_VERSION};
use openro_rs::taste::schema::{json_schema, validate_json};
use openro_rs::taste::{analyze_route, audit_route, dna_route, load_or_baseline, write_dna};
use serde_json::json;
use std::path::PathBuf;
use std::sync::Mutex;

static SERIAL: Mutex<()> = Mutex::new(());

fn scratch(label: &str) -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base
        .join("v139-tests")
        .join(format!("{label}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn make_png(width: u32, height: u32) -> Vec<u8> {
    let mut px = Vec::new();
    for y in 0..height {
        for x in 0..width {
            if x < 2 || x + 2 >= width || y < 2 || y + 2 >= height {
                px.push([12, 16, 24, 255]);
            } else if (x / 8) % 2 == 0 {
                px.push([255, 194, 74, 255]);
            } else {
                px.push([38, 44, 58, 255]);
            }
        }
    }
    encode_rgba(width, height, &px)
}

/// Build a valid minimal GLB of a unit cube (12 triangles, one component, 6 normals).
fn make_cube_glb() -> Vec<u8> {
    let positions: [[f32; 3]; 8] = [
        [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0],
        [0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [1.0, 1.0, 1.0], [0.0, 1.0, 1.0],
    ];
    let indices: [u16; 36] = [
        0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7, 0, 1, 5, 0, 5, 4,
        2, 3, 7, 2, 7, 6, 1, 2, 6, 1, 6, 5, 0, 4, 7, 0, 7, 3,
    ];
    let mut bin = Vec::new();
    for p in positions {
        for c in p {
            bin.extend_from_slice(&c.to_le_bytes());
        }
    }
    for i in indices {
        bin.extend_from_slice(&i.to_le_bytes());
    }
    let doc = json!({
        "asset": { "version": "2.0" },
        "scene": 0,
        "scenes": [{ "nodes": [0] }],
        "nodes": [{ "mesh": 0 }],
        "meshes": [{ "primitives": [{
            "attributes": { "POSITION": 0 },
            "indices": 1
        }]}],
        "buffers": [{ "byteLength": bin.len() }],
        "bufferViews": [
            { "buffer": 0, "byteOffset": 0, "byteLength": 96, "target": 34962 },
            { "buffer": 0, "byteOffset": 96, "byteLength": 72, "target": 34963 }
        ],
        "accessors": [
            { "bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3" },
            { "bufferView": 1, "componentType": 5123, "count": 36, "type": "SCALAR" }
        ]
    });
    let mut json_bytes = serde_json::to_vec(&doc).unwrap();
    while json_bytes.len() % 4 != 0 {
        json_bytes.push(b' ');
    }
    while bin.len() % 4 != 0 {
        bin.push(0);
    }
    let total = 12 + 8 + json_bytes.len() + 8 + bin.len();
    let mut out = Vec::with_capacity(total);
    out.extend_from_slice(b"glTF");
    out.extend_from_slice(&2u32.to_le_bytes());
    out.extend_from_slice(&(total as u32).to_le_bytes());
    out.extend_from_slice(&(json_bytes.len() as u32).to_le_bytes());
    out.extend_from_slice(b"JSON");
    out.extend_from_slice(&json_bytes);
    out.extend_from_slice(&(bin.len() as u32).to_le_bytes());
    out.extend_from_slice(b"BIN\0");
    out.extend_from_slice(&bin);
    out
}

#[test]
fn t139_taste_dna_is_strict_versioned_and_deterministic() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dna = TasteDna::baseline("demo");
    assert!(dna.validate().is_empty(), "{:?}", dna.validate());
    assert_eq!(dna.schema_version, TASTE_SCHEMA_VERSION);
    let v = serde_json::to_value(&dna).unwrap();
    assert!(validate_json(&v).is_empty());
    let schema = json_schema();
    assert_eq!(schema["title"], "OpenRO Taste DNA");
    assert_eq!(dna.canonical_json(), TasteDna::baseline("demo").canonical_json());
    assert_eq!(dna.hash().len(), 64);
    assert!(rule_ids().len() >= 14);
}

#[test]
fn t139_taste_analyzer_ingests_a_real_png() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("analyze");
    std::fs::write(dir.join("ref.png"), make_png(192, 108)).unwrap();
    let out = analyze_route(
        &dir,
        "demo",
        &json!({
            "references": [{ "kind": "screenshot", "path": "ref.png" }],
            "design_tokens": { "button": { "corner_radius_px": 22.0, "min_height_px": 64.0 } }
        }),
    );
    assert_eq!(out["ok"], true, "{out}");
    assert_eq!(out["references_ingested"], 1);
    assert_eq!(out["dna"]["button_geometry"]["corner_radius_px"], 22.0);
    assert_eq!(out["dna"]["button_geometry"]["min_height_px"], 64.0);
    let dna = load_or_baseline(&dir, "demo");
    assert_eq!(dna.scale.reference_viewport, [192, 108]);
    assert!(dna.references[0].features.get("dominant_hexes").is_some());
    assert_eq!(dna_route(&dir, "demo")["ok"], true);
}

#[test]
fn t139_verify_ui_craft_flags_overflow_and_missing_motion() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("uicraft");
    let src = dir.join("src/client");
    std::fs::create_dir_all(&src).unwrap();
    std::fs::write(
        src.join("HudController.luau"),
        r#"local b = Instance.new("TextButton")
b.Size = UDim2.new(0, 90, 0, 36)
b.Text = "OPEN THE MYSTERY SHOP NOW"
b.TextSize = 20
"#,
    )
    .unwrap();
    let report = audit(&dir, &TasteDna::baseline("demo"));
    let ids: Vec<&str> = report.findings.iter().map(|f| f.rule_id.as_str()).collect();
    assert!(ids.contains(&"TXT.FIT"), "{ids:?}");
    assert!(ids.contains(&"TXT.LEGIBLE"), "{ids:?}");
    assert!(ids.contains(&"MOT.COVERAGE"), "{ids:?}");
    assert!(!report.passed());
    let route = audit_route(&dir, "demo", &json!({}));
    assert_eq!(route["ok"], false);
    assert!(route["findings"].as_array().unwrap().len() >= 3);
}

#[test]
fn t139_blender_gate_rejects_a_primitive_cube_glb() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("mesh");
    let meshes = dir.join("assets/meshes");
    std::fs::create_dir_all(&meshes).unwrap();
    let bytes = make_cube_glb();
    std::fs::write(meshes.join("block.glb"), &bytes).unwrap();
    assert!(glb_json(&bytes).is_some());
    let audited = audit_project_meshes(&dir);
    assert_eq!(audited.len(), 1);
    let metrics = &audited[0].1;
    assert_eq!(metrics["triangles"], 12);
    assert_eq!(metrics["connected_components"], 1);
    assert_eq!(metrics["unique_normals"], 6);
    assert!(metrics["axis_aligned_face_ratio"].as_f64().unwrap() > 0.99);
    let dna = TasteDna::baseline("demo").model3d;
    let (ok, defects) = evaluate_gate(metrics, &dna);
    assert!(!ok);
    assert!(defects.len() >= 4, "{defects:?}");
}

#[test]
fn t139_studio_is_muted_and_confined_by_default() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    assert_eq!(AudioMode::default(), AudioMode::Muted);
    assert_eq!(AudioMode::Muted.as_str(), "muted");
    assert_eq!(
        muted_env(AudioMode::Muted).get("PULSE_SINK").map(String::as_str),
        Some(openro_rs::studio_audio::NULL_SINK_NAME)
    );
    assert!(!muted_env(AudioMode::Unmuted).contains_key("PULSE_SINK"));

    let plan = plan_studio_spawn(":99");
    assert!(plan.removed_env.contains(&"WAYLAND_DISPLAY".to_string()));
    assert_eq!(plan.env.get("GDK_BACKEND").map(String::as_str), Some("x11"));
    assert_eq!(normalize_display(":99.0"), ":99");
    let json = plan.to_json();
    assert_eq!(json["env"]["DISPLAY"], ":99");

    // The public health surface must report the policy.
    let status = openro_rs::studio_confinement::confinement_status();
    assert_eq!(status["wayland_env_removed_for_children"], true);
}

#[test]
fn t139_written_dna_round_trips_and_is_enforced_by_verify() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("enforce");
    let dna = TasteDna::baseline("demo");
    write_dna(&dir, &dna).unwrap();
    let back = load_or_baseline(&dir, "demo");
    assert_eq!(back.hash(), dna.hash());
    let v = dna_route(&dir, "demo");
    assert_eq!(v["ok"], true);
    assert_eq!(v["dna_hash"], dna.hash());
}
