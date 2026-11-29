//! OpenRO v1.50.0 - single-action end-to-end Asset Forge UI pipeline (evidence-only).
//!
//! Invariants proven here, never assumed:
//!  * I1: forge/sota3d generate is refused until a fresh, schema-tagged,
//!        hash-pinned, passing Stage 0 verdict exists. Unmodified.
//!  * I2: the deterministic DRAFT sheet passes the unmodified strict validator,
//!        and a planted poisoned-corner sheet fails it.
//!  * I3: parity_gate writes and runs the UNMODIFIED asset_forge_parity.py and
//!        reports honest scores plus a real parity_compare.png path.
//!  * I4: stale or failing verdicts are rejected; no bypass is accepted.
//!
//! CPU/lightweight unless Blender is present for the real parity fixture; the
//! parity test skips (with a printed reason) when Blender is absent.

use openro_rs::asset_forge::{
    draft_turnaround_sheet, handle_forge_action, sheet_verdict_ok, DRAFT_SHEET_LABEL, FORGE_REL,
    ForgeManager, PARITY_SCRIPT, SHEET_VALIDATE_SCHEMA,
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
    let dir = root.join("v150-forge-e2e-ui").join(label);
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

fn project(dir: &Path, key: &str) -> PathBuf {
    let p = dir.join(key);
    fs::create_dir_all(&p).expect("project dir");
    p
}

fn write(path: &Path, bytes: &[u8]) {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).expect("parent");
    }
    fs::write(path, bytes).expect("write fixture");
}

/// Step 1 of the UI pipeline: the labelled deterministic draft sheet.
fn draft(project: &Path, key: &str, subject: &str) -> (String, Value) {
    let mut mgr = ForgeManager::new();
    let r = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({
            "asset": key,
            "mode": "prop_tool_sheet",
            "draft": true,
            "tokens": {
                "subject": subject,
                "dimensions": { "width": 2, "depth": 1, "height": 3, "unit": "studs" },
                "style_tokens": "chunky, arcade",
            },
        }),
        project,
    )
    .expect("draft sheet action");
    assert_eq!(r["draft"], json!(true), "draft must be labelled: {r}");
    assert_eq!(r["draft_label"], json!(DRAFT_SHEET_LABEL), "{r}");
    let sheet = r["sheet_path"].as_str().expect("sheet path").to_string();
    assert!(sheet.ends_with("draft-sheet.png"), "draft file name lost: {sheet}");
    assert!(project.join(&sheet).is_file(), "draft sheet not written: {sheet}");
    let (w, h, _) = decode_rgba(&fs::read(project.join(&sheet)).unwrap()).expect("draft PNG");
    assert_eq!((w, h), (768, 256), "FRONT/SIDE/BACK cells missing: {w}x{h}");
    (sheet, r)
}

/// Step 2 of the UI pipeline: the existing strict validator, unchanged.
fn validate(project: &Path, key: &str, sheet: &str) -> Value {
    let mut mgr = ForgeManager::new();
    handle_forge_action(
        &mut mgr,
        "sheet_validate",
        &json!({ "asset": key, "sheet_path": sheet }),
        project,
    )
    .expect("validator must run")
}

fn generate(project: &Path, key: &str, sheet: &str) -> Result<Value, String> {
    handle_forge_action(
        &mut ForgeManager::new(),
        "sota3d",
        &json!({ "asset": key, "generate": true, "sheet_path": sheet }),
        project,
    )
}

#[test]
fn sota3d_generate_refuses_without_a_fresh_passing_sheet_verdict() {
    let dir = scratch("gate-without-verdict");
    let key = "v150gate";
    let project = project(&dir, key);
    let (sheet, response) = draft(&project, key, "original stylized courier");
    assert!(response["sheet_sha256"].is_string(), "draft must be hash-pinned: {response}");

    // Planted bug guard: no GPU workspace may exist before Stage 0 passes.
    let err = generate(&project, key, &sheet).expect_err("generation must be refused");
    assert!(err.contains("forge/sheet_validate"), "gate message weakened: {err}");
    assert!(!project.join(FORGE_REL).join(key).join("local_rocm").exists(),
        "generation workspace written before validation: {err}");

    // A verdict that belongs to a different sheet hash is never accepted.
    let forged_sha = "0".repeat(64);
    let forged = json!({
        "schema": SHEET_VALIDATE_SCHEMA,
        "passed": true,
        "sheet_sha256": forged_sha,
        "analysis": {
            "passed": true,
            "corner_foreground_fraction": 0.01,
            "border_ring_detected": false,
            "alpha_clean": true,
            "background_uniform": true,
            "subject_bbox": [0, 0, 1, 1],
        },
    });
    assert!(!sheet_verdict_ok(&forged, "1".repeat(64).as_str()),
        "a hash-mismatched verdict must not unlock generation");
}

#[test]
fn certified_draft_sheet_passes_validator_and_fresh_verdict_unlocks_generation() {
    let dir = scratch("fresh-verdict-unlock");
    let key = "v150unlock";
    let project = project(&dir, key);
    let (sheet, _) = draft(&project, key, "original stylized courier");

    let verdict = validate(&project, key, &sheet);
    assert_eq!(verdict["passed"], json!(true), "draft must pass unmodified validator: {verdict}");
    assert_eq!(verdict["verdict"]["schema"], json!(SHEET_VALIDATE_SCHEMA));
    assert_eq!(verdict["verdict"]["sheet_sha256"], verdict["analysis"]["sheet_sha256"],
        "verdict must be pinned to the exact draft bytes");
    let sha = verdict["verdict"]["sheet_sha256"].as_str().unwrap();
    assert!(sheet_verdict_ok(&verdict["verdict"], sha));
    assert!(!sheet_verdict_ok(&verdict["verdict"], "0".repeat(64).as_str()),
        "planted hash drift must fail the verdict check");

    // The sheet gate is now open. The next fail-closed gate (reference snapshot
    // or verified local capability) may still refuse; that is honest, and it
    // must NOT be the Stage 0 refusal again.
    match generate(&project, key, &sheet) {
        Ok(value) => {
            assert_eq!(value["mesh_written"], json!(true), "successful generation must write a mesh: {value}");
            assert!(value["parity"].is_object(), "generation must return a parity verdict: {value}");
        }
        Err(err) => {
            assert!(!err.contains("forge/sheet_validate"), "sheet gate stayed closed: {err}");
            assert!(!err.contains("no sheet recorded"), "sheet was not carried through: {err}");
            assert!(err.contains("blocked") || err.contains("OPENRO_SOTA")
                || err.contains("capability") || err.contains("local generation failed"),
                "expected an honest next-gate refusal: {err}");
        }
    }
}

/// Real Blender fixtures, copied from the v1.43 parity control: a sculpted
/// positive and an axis-aligned sticker-box negative, plus its ground-truth
/// three-view sheet. The parity script itself is never edited or replaced.
const FIXTURE_SCRIPT: &str = r#"
import math, os, sys
import numpy as np
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asset_forge_parity import render_views, image_topdown, VIEWS

out = sys.argv[sys.argv.index('--') + 1]
os.makedirs(out, exist_ok=True)

def material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    return mat

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=2.0)
box = bpy.context.object
box.name = 'StickerBox'
box.data.materials.append(material('StickerRed', (0.86, 0.18, 0.22)))
bpy.ops.export_scene.gltf(filepath=os.path.join(out, 'box.glb'))

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=1.0)
body = bpy.context.object
body.name = 'SculptedBody'
for v in body.data.vertices:
    r = 1.0 + 0.18 * math.sin(3.0 * v.co.x) * math.cos(4.0 * v.co.z) + 0.12 * math.sin(5.0 * v.co.y)
    v.co *= r
body.scale = (0.9, 0.65, 1.25)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
body.data.materials.append(material('ArcadeBlue', (0.14, 0.62, 0.84)))
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.45, radius2=0.05, depth=0.7, location=(0.0, 0.0, 1.35))
hat = bpy.context.object
hat.name = 'SculptedHat'
hat.data.materials.append(material('ArcadeGold', (0.97, 0.77, 0.17)))
bpy.ops.export_scene.gltf(filepath=os.path.join(out, 'sculpted.glb'))

render_dir = os.path.join(out, 'reference_frames')
frames = render_views([body, hat], render_dir, 256)
cell = 256
sheet = np.tile(np.array([128.0 / 255.0] * 3, dtype=np.float32), (cell, cell * 3, 1))
alpha = np.ones((cell, cell * 3, 1), dtype=np.float32)
sheet = np.concatenate([sheet, alpha], axis=2)
for i, view in enumerate(VIEWS):
    sheet[:, i * cell:(i + 1) * cell, :] = image_topdown(frames[view])[:, :, :4]
image = bpy.data.images.new('ReferenceSheet', width=cell * 3, height=cell, alpha=True)
image.pixels.foreach_set(sheet[::-1].ravel())
image.filepath_raw = os.path.join(out, 'sheet.png')
image.file_format = 'PNG'
image.save()
print('FIXTURES_OK')
"#;

fn fixtures(dir: &Path) {
    if !Path::new(openro_rs::asset_forge::DEFAULT_BLENDER).is_file() {
        eprintln!("SKIP: Blender not installed at {}", openro_rs::asset_forge::DEFAULT_BLENDER);
        return;
    }
    write(&dir.join("fixtures.py"), FIXTURE_SCRIPT.as_bytes());
    write(&dir.join("asset_forge_parity.py"), PARITY_SCRIPT.as_bytes());
    let output = Command::new(openro_rs::asset_forge::DEFAULT_BLENDER)
        .args([
            "--background", "--factory-startup", "--python-exit-code", "1",
            "--python", dir.join("fixtures.py").to_str().unwrap(), "--", dir.to_str().unwrap(),
        ])
        .current_dir(dir)
        .output()
        .expect("run Blender fixture builder");
    let stderr = String::from_utf8_lossy(&output.stderr);
    let log = String::from_utf8_lossy(&output.stdout) + stderr.as_ref();
    assert!(output.status.success(), "fixture builder failed: {log}");
    assert!(log.contains("FIXTURES_OK"), "fixture marker missing: {log}");
    for name in ["box.glb", "sculpted.glb", "sheet.png"] {
        assert!(dir.join(name).is_file(), "fixture {name} missing");
    }
}

#[test]
fn parity_gate_runs_unmodified_script_and_reports_honest_scores() {
    let dir = scratch("parity-unmodified");
    fixtures(&dir);
    if !dir.join("sculpted.glb").is_file() {
        return; // Blender absent: fixtures() already printed the skip reason.
    }
    let project = project(&dir, "v150parity");
    let sheet = format!("{FORGE_REL}/v150parity/sheet.png");
    let glb = format!("{FORGE_REL}/v150parity/candidate.glb");
    write(&project.join(&sheet), &fs::read(dir.join("sheet.png")).unwrap());
    write(&project.join(&glb), &fs::read(dir.join("sculpted.glb")).unwrap());

    let mut mgr = ForgeManager::new();
    let good = handle_forge_action(
        &mut mgr,
        "parity_gate",
        &json!({ "asset": "v150parity", "sheet_path": sheet, "glb_path": glb }),
        &project,
    )
    .expect("parity gate must run");
    let verdict = &good["parity"];
    assert_eq!(verdict["passed"], json!(true), "sculpted mesh must pass: {good}");
    let front = verdict["measurements"]["front_iou"].as_f64().unwrap_or(0.0);
    let side = verdict["measurements"]["side_iou"].as_f64().unwrap_or(0.0);
    assert!(front >= 0.72 && side >= 0.72, "honest IoU scores missing: {verdict}");
    let compare = verdict["compare_path"].as_str().expect("compare path");
    assert!(project.join(compare).is_file(), "parity_compare.png missing: {compare}");

    // The gate wrote byte-identical checked-in script: no relaxed threshold.
    let written = fs::read(project.join(FORGE_REL).join("v150parity").join("parity").join("asset_forge_parity.py")).unwrap();
    assert_eq!(written.as_slice(), PARITY_SCRIPT.as_bytes(), "parity script was modified at runtime");
    let disk = fs::read(Path::new(env!("CARGO_MANIFEST_DIR")).join("src/bin/asset_forge_parity.py")).unwrap();
    assert_eq!(disk.as_slice(), PARITY_SCRIPT.as_bytes(), "embedded parity script drifted from checked-in file");

    // Negative control: the same gate must reject a sticker-on-box candidate.
    let box_rel = format!("{FORGE_REL}/v150parity/box.glb");
    write(&project.join(&box_rel), &fs::read(dir.join("box.glb")).unwrap());
    let bad = handle_forge_action(
        &mut mgr,
        "parity_gate",
        &json!({ "asset": "v150parity", "sheet_path": sheet, "glb_path": box_rel }),
        &project,
    )
    .expect("box parity must run");
    assert_eq!(bad["parity"]["passed"], json!(false), "sticker box must fail: {bad}");
    assert!(bad["parity"]["reasons"].as_array().map(|a| !a.is_empty()).unwrap_or(false),
        "honest reasons missing: {bad}");
}

#[test]
fn planted_stale_or_failing_verdict_is_rejected() {
    let dir = scratch("stale-and-failing");

    // Planted bug A: sheet bytes change after a passing verdict.
    let key = "v150stale";
    let project1 = project(&dir, key);
    let (sheet, _) = draft(&project1, key, "first subject");
    assert_eq!(validate(&project1, key, &sheet)["passed"], json!(true));
    write(&project1.join(&sheet), &draft_turnaround_sheet("different subject"));
    let err = generate(&project1, key, &sheet).expect_err("stale verdict must refuse generation");
    assert!(err.contains("stale") || err.contains("rerun forge/sheet_validate"), "{err}");

    // Planted bug B: poison the four corners so the strict validator fails.
    let key2 = "v150failing";
    let project2 = project(&dir, key2);
    let (width, height, mut px) = decode_rgba(&draft_turnaround_sheet("poison")).unwrap();
    for (x, y) in [(0u32, 0u32), (width - 1, 0), (0, height - 1), (width - 1, height - 1)] {
        px[(y * width + x) as usize] = [0, 0, 0, 255];
    }
    let poison_rel = format!("{FORGE_REL}/{key2}/poison.png");
    write(&project2.join(&poison_rel), &encode_rgba(width, height, &px));
    let setup = handle_forge_action(
        &mut ForgeManager::new(),
        "sheet",
        &json!({ "asset": key2, "mode": "prop_tool_sheet", "sheet_path": poison_rel }),
        &project2,
    )
    .expect("sheet with supplied path");
    assert_eq!(setup["sheet_path"], json!(poison_rel));

    let failed = validate(&project2, key2, &poison_rel);
    assert_eq!(failed["passed"], json!(false), "planted corner bug must fail: {failed}");
    let reasons = failed["reasons"].as_array().unwrap().iter()
        .filter_map(Value::as_str).collect::<Vec<_>>().join(" ");
    assert!(reasons.contains("corner_foreground_fraction"), "{reasons}");
    let err2 = generate(&project2, key2, &poison_rel).expect_err("failing verdict must refuse generation");
    assert!(err2.contains("forge/sheet_validate"), "{err2}");
}
