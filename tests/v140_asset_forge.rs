//! OpenRO v1.40.0 — Asset Forge integration tests.
//!
//! Evidence-first checks for the five promises of the pipeline: secret-free
//! prompt assembly, provenance hashes, an explicit stage machine, no /tmp work
//! files, and real geometry validation. The planted-bug check mutates the
//! transition table in a local helper and proves the real validator rejects
//! that exact illegal jump.

use openro_rs::asset_forge::{
    audit_geometry, build_sheet_prompt, ensure_transition, handle_forge_action, hash_file,
    plan_stage, valid_transitions, ForgeManager, ForgeSession, ForgeStage,
    ImageTo3dProvider, FORGE_REL,
};
use openro_rs::config::scratch_root;
use openro_rs::taste::TasteDna;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

static SEQ: AtomicU64 = AtomicU64::new(1);

/// Every test file lives under config::scratch_root(), never /tmp.
fn scratch(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::SeqCst);
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"), "scratch root must not be under /tmp");
    let dir = root.join("v140-asset-forge-tests").join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn project(dir: &Path) -> PathBuf {
    let p = dir.join("project");
    std::fs::create_dir_all(&p).expect("create project dir");
    p
}

fn write(path: &Path, text: &str) {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).expect("create parent");
    }
    std::fs::write(path, text).expect("write file");
}

fn is_tmp(path: &Path) -> bool {
    let s = path.to_string_lossy();
    s == "/tmp" || s.starts_with("/tmp/")
}

#[test]
fn prompt_character_sheet_has_base_turnaround_and_is_secret_free() {
    let tokens = json!({
        "subject": "custodian bot",
        "meme": "grumpy cat",
        "rig": "R6",
        "base_sheet": "art/forge/base/r6-turnaround.png",
        "api_key": "sk-LEAK-ME-NEVER",
        "gemini_api_key": "AIzaLEAK"
    });
    let p = build_sheet_prompt("character_sheet", &tokens, Some("art/references/cat.png")).unwrap();
    assert!(p.contains("character_sheet"));
    assert!(p.contains("FRONT"));
    assert!(p.contains("SIDE"));
    assert!(p.contains("BACK"));
    assert!(p.contains("R6"));
    assert!(p.contains("r6-turnaround.png"));
    assert!(p.contains("neutral mid-grey"));
    assert!(p.contains("no copyrighted characters"));
    assert!(!p.contains("sk-LEAK"));
    assert!(!p.contains("AIzaLEAK"));
    assert!(!p.contains("api_key"));
}

#[test]
fn prompt_prop_sheet_uses_dimensions_and_dna_tokens() {
    let tokens = json!({
        "subject": "shark arch prop",
        "dimensions": { "width": 3.2, "depth": 1.5, "height": 4.0, "unit": "studs" },
        "dna": {
            "model3d": { "min_triangles": 96.0, "min_bevel_ratio": 0.05 },
            "color": { "palette": ["#22CCEE", "#FFAA22"] },
            "style_tokens": ["chunky", "arcade"],
            "openai_image_api_key": "sk-PROP-LEAK"
        }
    });
    let p = build_sheet_prompt("prop_tool_sheet", &tokens, Some("a chunky sneaker shark")).unwrap();
    assert!(p.contains("prop_tool_sheet"));
    assert!(p.contains("width 3.2 x depth 1.5 x height 4 studs"));
    assert!(p.contains("min_triangles=96"));
    assert!(p.contains("#22CCEE"));
    assert!(p.contains("image-to-3D"));
    assert!(!p.contains("sk-PROP-LEAK"));
}

#[test]
fn prompt_rejects_bad_mode_and_tmp_reference() {
    assert!(build_sheet_prompt("magic", &json!({}), None).is_err());
    assert!(build_sheet_prompt("character_sheet", &json!([]), None).is_err());
    assert!(build_sheet_prompt("character_sheet", &json!({}), Some("/tmp/leak.png")).is_err());
}

#[test]
fn manifest_carries_input_and_output_hashes_and_stage_outcomes() {
    let dir = scratch("manifest");
    let proj = project(&dir);
    let sheet = proj.join("art/forge/default/sheet.png");
    write(&sheet, "not-a-real-png-but-stable-bytes");
    let sheet_hash = hash_file(&sheet).unwrap();
    assert_eq!(sheet_hash.len(), 64);

    let mesh = proj.join("art/forge/default/mesh/0/mesh.glb");
    write(&mesh, "meshbytes");
    let mesh_hash = hash_file(&mesh).unwrap();

    let mut mgr = ForgeManager::new();
    let r = handle_forge_action(
        &mut mgr,
        "forge/sheet",
        &json!({
            "mode": "prop_tool_sheet",
            "sheet_path": "art/forge/default/sheet.png",
            "subject": "tool",
            "api_key": "sk-MANIFEST-LEAK"
        }),
        &proj,
    )
    .unwrap();
    assert_eq!(r["stage"], "sheet");
    assert_eq!(r["sheet_sha256"], sheet_hash);

    // Advance the in-memory session to a mesh state without spawning a provider.
    {
        let s = mgr.session_mut("default").unwrap();
        s.mesh_path = Some("art/forge/default/mesh/0/mesh.glb".to_string());
        s.mesh_sha256 = Some(mesh_hash.clone());
        s.mesh_provider = Some("tripo-local-cpu".to_string());
        s.provider_version = Some("TripoSR-local-cpu-1".to_string());
    }
    // Disk is authoritative across requests; persist the mutated session first.
    let persisted = serde_json::to_string(mgr.get("default").unwrap()).unwrap();
    write(&proj.join(FORGE_REL).join("default").join("session.json"), &persisted);
    let m = handle_forge_action(&mut mgr, "forge/manifest", &json!({}), &proj).unwrap();
    let manifest = &m["manifest"];
    assert_eq!(manifest["schema"], "openro-asset-forge/v1");
    assert_eq!(manifest["inputs"][0]["sha256"], sheet_hash);
    assert_eq!(manifest["outputs"][0]["sha256"], mesh_hash);
    assert_eq!(manifest["provider"]["name"], "tripo-local-cpu");
    assert_eq!(manifest["provider"]["version"], "TripoSR-local-cpu-1");
    assert!(manifest["stages"].as_array().unwrap().len() >= 1);
    assert!(manifest["prompt"]["text"].is_string());
    assert!(manifest["timestamps"]["updated_at"].is_string());
    assert_eq!(manifest["secret_free"], true);
    let text = serde_json::to_string(manifest).unwrap();
    assert!(!text.contains("sk-MANIFEST-LEAK"));

    let saved = proj.join(FORGE_REL).join("default").join("manifest.json");
    assert!(saved.is_file(), "manifest must be written to disk");
    assert!(!is_tmp(&saved));
}

#[test]
fn every_valid_transition_is_allowed_and_terminal_is_rejected() {
    let all = [
        ForgeStage::Idle,
        ForgeStage::Sheet,
        ForgeStage::ImageTo3D,
        ForgeStage::BlenderPolish,
        ForgeStage::Qc,
        ForgeStage::Approved,
        ForgeStage::Rejected,
    ];
    let mut checked = 0;
    for from in all {
        for to in all {
            let legal = valid_transitions(from).contains(&to);
            let result = ensure_transition(from, to);
            assert_eq!(result.is_ok(), legal, "transition {from:?} -> {to:?}");
            checked += 1;
        }
    }
    assert_eq!(checked, 49, "all 49 stage pairs must be checked");
    assert!(valid_transitions(ForgeStage::Approved).is_empty());
    assert!(ensure_transition(ForgeStage::Approved, ForgeStage::Sheet).is_err());
    assert!(plan_stage(ForgeStage::Approved).is_err());
    assert_eq!(plan_stage(ForgeStage::Qc).unwrap(), ForgeStage::Approved);
}

#[test]
fn several_invalid_jumps_fail_without_silent_noop() {
    let bad = [
        (ForgeStage::Idle, ForgeStage::Qc),
        (ForgeStage::Sheet, ForgeStage::Approved),
        (ForgeStage::ImageTo3D, ForgeStage::Sheet),
        (ForgeStage::BlenderPolish, ForgeStage::Idle),
        (ForgeStage::Qc, ForgeStage::ImageTo3D),
        (ForgeStage::Approved, ForgeStage::Sheet),
    ];
    for (from, to) in bad {
        let err = ensure_transition(from, to).unwrap_err();
        assert!(err.contains("invalid forge transition"), "{err}");
    }
}

#[test]
fn planted_bug_check_proves_validator_rejects_the_mutant_edge() {
    // A mutant validator with one deliberately planted illegal edge: Qc -> Idle.
    fn mutant(from: ForgeStage, to: ForgeStage) -> bool {
        valid_transitions(from).contains(&to) || (from == ForgeStage::Qc && to == ForgeStage::Idle)
    }
    assert!(
        mutant(ForgeStage::Qc, ForgeStage::Idle),
        "the mutant must accept the planted bad jump"
    );
    assert!(
        ensure_transition(ForgeStage::Qc, ForgeStage::Idle).is_err(),
        "the real validator must reject exactly the jump the mutant accepts"
    );
    // A second mutant: allowing a rework skip straight from Sheet to Qc.
    fn mutant2(from: ForgeStage, to: ForgeStage) -> bool {
        valid_transitions(from).contains(&to) || (from == ForgeStage::Sheet && to == ForgeStage::Qc)
    }
    assert!(mutant2(ForgeStage::Sheet, ForgeStage::Qc));
    assert!(ensure_transition(ForgeStage::Sheet, ForgeStage::Qc).is_err());
}

#[test]
fn no_work_path_uses_tmp() {
    let dir = scratch("no-tmp");
    let proj = project(&dir);
    let mut mgr = ForgeManager::new();
    let r = handle_forge_action(&mut mgr, "forge/sheet", &json!({"mode":"character_sheet"}), &proj).unwrap();
    for key in ["prompt_path", "generate_request"] {
        assert!(r.get(key).is_some());
    }
    let text = serde_json::to_string(&r).unwrap();
    assert!(!text.contains("\"/tmp"), "no response path may be in /tmp: {text}");
    let session_file = proj.join(FORGE_REL).join("default").join("session.json");
    assert!(session_file.is_file());
    assert!(!is_tmp(&session_file));

    let tmp_project = PathBuf::from("/tmp/openro-forge-should-never-exist");
    assert!(handle_forge_action(&mut ForgeManager::new(), "forge/status", &json!({}), &tmp_project).is_err());

    assert!(ImageTo3dProvider::parse("hosted").is_ok());
    assert_eq!(ImageTo3dProvider::Hosted.as_str(), "hosted");
}

#[test]
fn geometry_validation_rejects_a_cube_and_measures_a_denser_mesh() {
    let dir = scratch("geometry");
    let dna = TasteDna::baseline("forge-test").model3d;
    let cube = dir.join("cube.obj");
    write(
        &cube,
        "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 0 0 1\nv 1 0 1\nv 1 1 1\nv 0 1 1\nf 1 3 2\nf 1 4 3\nf 5 6 7\nf 5 7 8\nf 1 2 6\nf 1 6 5\nf 3 4 8\nf 3 8 7\nf 2 3 7\nf 2 7 6\nf 1 5 8\nf 1 8 4\n",
    );
    let (metrics, passed, defects) = audit_geometry(&cube, &dna).unwrap();
    assert_eq!(metrics["triangles"], 12);
    assert_eq!(metrics["connected_components"], 1);
    assert!(!passed, "a primitive cube must fail the 3D gate");
    assert!(!defects.is_empty());

    // A denser OBJ ring: 16 distinct vertices, 16 triangles, many unique normals.
    let mut obj = String::new();
    for i in 0..16 {
        let a = (i as f64) * std::f64::consts::PI / 8.0;
        obj.push_str(&format!("v {} {} {}\n", a.cos(), a.sin() * 0.6, (i % 4) as f64 * 0.2));
    }
    for i in 0..16 {
        let j = (i + 1) % 16;
        obj.push_str(&format!("f {} {} {}\n", i + 1, j + 1, (i + 8) % 16 + 1));
    }
    let dense = dir.join("dense.obj");
    write(&dense, &obj);
    let (dmetrics, _, _) = audit_geometry(&dense, &dna).unwrap();
    assert!(dmetrics["triangles"].as_u64().unwrap() >= 16);
    assert!(dmetrics["vertices"].as_u64().unwrap() >= 16);
    assert!(!is_tmp(&cube));
    assert!(!is_tmp(&dense));
}

#[test]
fn action_flow_reject_then_rework_and_approve_from_qc() {
    let dir = scratch("flow");
    let proj = project(&dir);
    let mut mgr = ForgeManager::new();

    // Illegal jump from Idle is an error, not a silent no-op.
    let err = handle_forge_action(&mut mgr, "forge/approve", &json!({}), &proj).unwrap_err();
    assert!(err.contains("invalid forge transition idle -> approved"));

    // Rejected -> Sheet is a valid rework.
    let mut s = ForgeSession::new("default", "character_sheet");
    s.stage = ForgeStage::Rejected;
    write(
        &proj.join(FORGE_REL).join("default").join("session.json"),
        &serde_json::to_string(&s).unwrap(),
    );
    let r = handle_forge_action(&mut mgr, "forge/sheet", &json!({"mode":"character_sheet"}), &proj).unwrap();
    assert_eq!(r["stage"], "sheet");

    // v1.43.0: QC alone is NOT enough. Approval requires a current,
    // hash-pinned Reference-vs-3D parity verdict on the exact sheet and mesh.
    let mut s2 = ForgeSession::new("default", "prop_tool_sheet");
    s2.stage = ForgeStage::Qc;
    s2.qc = Some(json!({"passed": true}));
    write(
        &proj.join(FORGE_REL).join("default").join("session.json"),
        &serde_json::to_string(&s2).unwrap(),
    );
    let err = handle_forge_action(&mut mgr, "forge/approve", &json!({}), &proj).unwrap_err();
    assert!(err.contains("parity"), "QC-only approval must be blocked: {err}");

    let sheet_rel = "art/forge/default/sheet.png";
    let mesh_rel = "art/forge/default/mesh.glb";
    let sheet = proj.join(sheet_rel);
    let mesh = proj.join(mesh_rel);
    write(&sheet, "hash-fixture-sheet");
    write(&mesh, "hash-fixture-mesh");
    s2.sheet_path = Some(sheet_rel.to_string());
    s2.mesh_path = Some(mesh_rel.to_string());
    s2.parity = Some(json!({
        "passed": true,
        "sheet_sha256": hash_file(&sheet).unwrap(),
        "glb_sha256": hash_file(&mesh).unwrap(),
    }));
    write(
        &proj.join(FORGE_REL).join("default").join("session.json"),
        &serde_json::to_string(&s2).unwrap(),
    );
    let r = handle_forge_action(&mut mgr, "forge/approve", &json!({}), &proj).unwrap();
    assert_eq!(r["stage"], "approved");
    let err = handle_forge_action(&mut mgr, "forge/approve", &json!({}), &proj).unwrap_err();
    assert!(err.contains("invalid forge transition approved -> approved"), "{err}");

    // A second asset can be rejected with a reason, then reworked.
    let mut s3 = ForgeSession::new("other", "character_sheet");
    s3.stage = ForgeStage::Qc;
    write(
        &proj.join(FORGE_REL).join("other").join("session.json"),
        &serde_json::to_string(&s3).unwrap(),
    );
    let r = handle_forge_action(
        &mut mgr,
        "forge/reject",
        &json!({"asset":"other", "reason":"silhouette reads as a person"}),
        &proj,
    )
    .unwrap();
    assert_eq!(r["stage"], "rejected");
    assert!(r["reason"].as_str().unwrap().contains("person"));
    let r = handle_forge_action(
        &mut mgr,
        "forge/sheet",
        &json!({"asset":"other", "mode":"character_sheet"}),
        &proj,
    )
    .unwrap();
    assert_eq!(r["stage"], "sheet");
}

#[test]
fn reference_upload_is_jailed_inside_the_project_and_hashed() {
    let dir = scratch("reference");
    let proj = project(&dir);
    // 1x1 PNG.
    const PNG_B64: &str = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==";
    let r = handle_forge_action(
        &mut ForgeManager::new(),
        "forge/reference",
        &json!({"filename": "cat-ref.png", "data_base64": PNG_B64}),
        &proj,
    )
    .unwrap();
    let path = r["path"].as_str().unwrap().to_string();
    assert!(path.starts_with("art/forge/default/refs/cat-ref.png"));
    assert_eq!(r["sha256"].as_str().unwrap().len(), 64);
    assert!(r["bytes"].as_u64().unwrap() > 30);
    let abs = proj.join(&path);
    assert!(abs.is_file());
    assert!(!is_tmp(&abs));
    assert_eq!(hash_file(&abs).unwrap(), r["sha256"].as_str().unwrap());

    // Traversal names are refused before any file is written.
    let err = handle_forge_action(
        &mut ForgeManager::new(),
        "forge/reference",
        &json!({"filename": "../escape.png", "data_base64": PNG_B64}),
        &proj,
    )
    .unwrap_err();
    assert!(!err.is_empty());
}

#[test]
fn status_and_manifest_are_pure_reads() {
    let dir = scratch("reads");
    let proj = project(&dir);
    let mut mgr = ForgeManager::new();
    let before = handle_forge_action(&mut mgr, "forge/status", &json!({}), &proj).unwrap();
    assert_eq!(before["stage"], "idle");
    assert_eq!(before["next"][0], "sheet");
    let after = handle_forge_action(&mut mgr, "forge/status", &json!({}), &proj).unwrap();
    assert_eq!(after, before);
    let m: Value = handle_forge_action(&mut mgr, "forge/manifest", &json!({}), &proj).unwrap();
    assert_eq!(m["manifest"]["stage"], "idle");
}
