//! OpenRO v1.47 — reference-derived feel is the DEFAULT and BLOCKING gate.
//!
//! Every critical invariant is proven to FAIL on a planted bug before it is
//! trusted: missing reference, hash drift, protected-token conflicts, proposed
//! snapshots, missing screenshots and incomplete approval.

use openro_rs::config::scratch_root;
use openro_rs::png_io::encode_rgba;
use openro_rs::reference_search::{
    approve_reference_snapshot, ensure_reference_snapshot, extraction_hash,
    extract_reference_design_system, reference_conformance_gate, GateVerdict, SNAPSHOT_REL,
    STATUS_APPROVED, STATUS_PROPOSED,
};
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root
        .join("v147-reference-default")
        .join(label)
        .join(std::process::id().to_string());
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

fn write(path: &Path, bytes: &[u8]) {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).expect("parent dir");
    }
    fs::write(path, bytes).expect("write fixture");
}

fn write_json(path: &Path, v: &Value) {
    let text = serde_json::to_string_pretty(v).expect("encode json");
    write(path, format!("{text}\n").as_bytes());
}

fn read_json(path: &Path) -> Value {
    serde_json::from_slice(&fs::read(path).expect("read json")).expect("parse json")
}

fn write_json_rel(dir: &Path, rel: &str, v: &Value) {
    write_json(&dir.join(rel), v);
}

fn png(w: u32, h: u32, rgb: [u8; 3]) -> Vec<u8> {
    let px = vec![[rgb[0], rgb[1], rgb[2], 255]; (w * h) as usize];
    encode_rgba(w, h, &px)
}

const DESIGN_DOC: &str = "## Reference-derived feel

### Buttons / feel
- Heavy black ring, glossy gradient, deep plate.

### Sizing (reference at 1280 -> authored 1920 equivalent)
- Dock pills ~150x50 -> ~225x75.
- CTA Stop ~215x75 -> ~322x112.
- Level bar ~675x50 -> ~1012x75, magenta to violet.
- Hit floor stays 44px.

### Motion (matches taste.dna canonical; keep exactly)
- hover 0.12s Quad Out; press 0.10s Back Out 1.7; modal in 0.22s.
- reveal burst 0.55s Back overshoot 2.6.

### Map / 3D language
- Bright high-saturation low-poly world: green ground, cyan paths, magenta tiles, blue sky.
- Props are chunky silhouettes with strong dark outlines.
- Currency bursts are large additive yellow-white particles.

## Gate
- Blocking until approved.
";

fn canonical() -> Value {
    json!({
        "project_slug": "v147-fixture",
        "button_geometry": {
            "stroke_px": 4.0,
            "stroke_color": "#000000",
            "depth_px": 8.0,
            "depth_color": "#08080A",
            "corner_radius_ratio": 0.3,
            "corner_radius_px": 16.0,
            "min_width_px": 120.0,
            "min_height_px": 48.0,
            "gradient": {"enabled": true, "top": "#FFFFFF", "bottom": "#FFFFFF00", "highlight_position": 0.5},
        },
        "typography": {
            "body_font": "FredokaOne",
            "display_font": "FredokaOne",
            "outline_px": 3.0,
        },
        "color": {
            "accent": "#58F703",
            "accent_ink": "#0B1400",
            "ink": "#FFFFFF",
            "surface": "#0A0B10",
            "surface_alt": "#262C35",
            "danger": "#F90107",
            "rarity": {"common": {"fill": "#B9C0CC"}},
        },
        "motion": {"tween": {
            "hover": {"duration_s": 0.12},
            "press": {"duration_s": 0.10},
            "modal_in": {"duration_s": 0.22},
            "modal_out": {"duration_s": 0.15},
            "reveal_burst": {"duration_s": 0.55},
        }},
        "overrides": {"a11y": {"min_hit_px": 44.0}},
        "model3d": {"world_lighting": {"mood": "bright-cartoon"}},
    })
}

fn fixture(label: &str) -> PathBuf {
    let dir = scratch(label);
    let shots = "refs/teardowns/10701622575/screenshots";
    write_json_rel(
        &dir,
        ".harness/contract.json",
        &json!({
            "benchmark": {"name": "Steal an Anime Pack", "universe_id": "10701622575"},
            "ui_variant": {
                "use_teardown_reference": true,
                "reference_screenshots": [
                    "refs/teardowns/10701622575/screenshots/first.png",
                    "refs/teardowns/10701622575/screenshots/second.png",
                ],
            },
        }),
    );
    write(&dir.join("ops/ui/taste.dna.canonical.json"), serde_json::to_string_pretty(&canonical()).unwrap().as_bytes());
    write_json_rel(&dir, "taste.dna.json", &canonical());
    write(&dir.join("ops/ui/DESIGN-SYSTEM.md"), DESIGN_DOC.as_bytes());
    write(&dir.join(format!("{shots}/first.png")), &png(24, 16, [247, 12, 152]));
    write(&dir.join(format!("{shots}/second.png")), &png(24, 16, [88, 247, 3]));
    dir
}

fn propose_and_approve(dir: &Path) {
    let (snapshot, created) = ensure_reference_snapshot(dir).expect("propose snapshot");
    assert!(created, "first call must create the proposal");
    assert_eq!(snapshot["status"], json!(STATUS_PROPOSED));
    assert!(dir.join(SNAPSHOT_REL).is_file());
    let approved = approve_reference_snapshot(dir, "owner").expect("owner approval");
    assert_eq!(approved["status"], json!(STATUS_APPROVED));
    assert_eq!(approved["approved_by"], json!("owner"));
}

fn reasons(v: &GateVerdict) -> String {
    v.reasons.join(" | ")
}

#[test]
fn extract_is_deterministic_and_structured() {
    let dir = fixture("deterministic");
    let a = extract_reference_design_system(&dir).expect("extract a");
    let b = extract_reference_design_system(&dir).expect("extract b");
    assert_eq!(a, b, "same bytes must yield the same JSON");
    assert_eq!(extraction_hash(&a), extraction_hash(&b));
    assert_eq!(extraction_hash(&a).len(), 64, "sha256 hex");
    assert_eq!(a["schema"], json!("openro-reference-design-system/v1"));
    assert_eq!(a["conformance"]["all_passed"], json!(true), "{}", a["conformance"]);
    assert_eq!(a["sources"].as_array().unwrap().len(), 2);
    assert!(a["sizing"].as_array().unwrap().len() >= 3);
    assert_eq!(a["button_geometry"]["ring_px"], json!(4.0));
    assert_eq!(a["button_geometry"]["depth_px"], json!(8.0));
    assert_eq!(a["button_geometry"]["min_hit_px"], json!(44.0));
    assert_eq!(a["map_3d"]["language"].as_array().unwrap().len(), 3);
    // A fresh timestamp-free extraction keeps the same hash across calls.
    assert_eq!(extraction_hash(&a), extraction_hash(&extract_reference_design_system(&dir).unwrap()));
}

#[test]
fn missing_reference_fails_closed() {
    let dir = scratch("no-reference");
    for stage in ["ui", "3d"] {
        let verdict = reference_conformance_gate(&dir, stage);
        assert!(!verdict.passed, "{stage} must fail closed");
        assert!(reasons(&verdict).contains("reference_not_declared"), "{}", reasons(&verdict));
    }
    assert!(extract_reference_design_system(&dir).is_err());
    assert!(ensure_reference_snapshot(&dir).is_err());
}

#[test]
fn canonical_hash_drift_fails_closed() {
    let dir = fixture("hash-drift");
    propose_and_approve(&dir);
    let mut dna = canonical();
    dna["color"]["accent"] = json!("#123456");
    write_json_rel(&dir, "ops/ui/taste.dna.canonical.json", &dna);
    let verdict = reference_conformance_gate(&dir, "ui");
    assert!(!verdict.passed);
    assert!(reasons(&verdict).contains("canonical_hash_drift"), "{}", reasons(&verdict));
    assert!(reasons(&verdict).contains("snapshot_extraction_hash_drift"), "{}", reasons(&verdict));
    assert!(!reference_conformance_gate(&dir, "3d").passed);
}

#[test]
fn stroke_px_token_conflict_fails_closed() {
    let dir = fixture("stroke-conflict");
    propose_and_approve(&dir);
    let mut dna = canonical();
    dna["button_geometry"]["stroke_px"] = json!(1.0);
    write_json_rel(&dir, "taste.dna.json", &dna);
    let verdict = reference_conformance_gate(&dir, "ui");
    assert!(!verdict.passed);
    let text = reasons(&verdict);
    assert!(text.contains("token_conflict:button_geometry.stroke_px"), "{text}");
    assert!(text.contains("taste.dna.json"), "{text}");
    assert!(!reference_conformance_gate(&dir, "3d").passed);
}

#[test]
fn approved_snapshot_passes_both_stages() {
    let dir = fixture("approved-passes");
    propose_and_approve(&dir);
    for stage in ["ui", "3d"] {
        let verdict = reference_conformance_gate(&dir, stage);
        assert!(verdict.passed, "{stage} failed: {}", reasons(&verdict));
        assert_eq!(verdict.to_json()["verdict"], json!("PASS"));
        assert_eq!(verdict.stage, stage);
        assert!(verdict.reasons.is_empty());
    }
}

#[test]
fn proposed_snapshot_blocks_generation() {
    let dir = fixture("proposed-blocks");
    let (snapshot, created) = ensure_reference_snapshot(&dir).expect("propose");
    assert!(created);
    assert_eq!(snapshot["status"], json!(STATUS_PROPOSED));
    for stage in ["ui", "3d"] {
        let verdict = reference_conformance_gate(&dir, stage);
        assert!(!verdict.passed);
        let text = reasons(&verdict);
        assert!(text.contains("snapshot_proposed_blocks_generation"), "{text}");
        assert!(text.contains(stage), "{text}");
    }
}

#[test]
fn planted_bug_negatives_fail_closed() {
    // Positive control: approval must be able to produce a PASS at all.
    let ok = fixture("planted-control");
    propose_and_approve(&ok);
    assert!(reference_conformance_gate(&ok, "ui").passed);

    let cases: Vec<(&str, Box<dyn Fn(&Path)>, &str)> = vec![
        ("min-hit", Box::new(|d| {
            let mut v = canonical();
            v["overrides"]["a11y"]["min_hit_px"] = json!(20.0);
            write_json_rel(d, "taste.dna.json", &v);
        }), "min_hit_px"),
        ("depth", Box::new(|d| {
            let mut v = canonical();
            v["button_geometry"]["depth_px"] = json!(2.0);
            write_json_rel(d, "taste.dna.json", &v);
        }), "depth_px"),
        ("font", Box::new(|d| {
            let mut v = canonical();
            v["typography"]["body_font"] = json!("Arial");
            write_json_rel(d, "taste.dna.json", &v);
        }), "body_font"),
        ("motion", Box::new(|d| {
            let mut v = canonical();
            v["motion"]["tween"]["hover"]["duration_s"] = json!(0.5);
            write_json_rel(d, "taste.dna.json", &v);
        }), "hover.duration_s"),
        ("accent", Box::new(|d| {
            let mut v = canonical();
            v["color"]["accent"] = json!("#123456");
            write_json_rel(d, "taste.dna.json", &v);
        }), "color.accent"),
        ("flat-token-file", Box::new(|d| {
            write_json_rel(d, "ops/ui/alt.tokens.json", &json!({"stroke.ui_ring_px": 1}));
        }), "stroke.ui_ring_px"),
        ("missing-screenshot", Box::new(|d| {
            let p = d.join("refs/teardowns/10701622575/screenshots/first.png");
            fs::remove_file(p).expect("remove screenshot");
        }), "required_screenshot_missing"),
        ("missing-canonical", Box::new(|d| {
            fs::remove_file(d.join("ops/ui/taste.dna.canonical.json")).expect("remove canonical");
        }), "canonical_dna_missing"),
        ("fake-approval", Box::new(|d| {
            let path = d.join(SNAPSHOT_REL);
            let mut snap = read_json(&path);
            snap.as_object_mut().unwrap().remove("approved_by");
            write_json(&path, &snap);
        }), "snapshot_approval_incomplete"),
    ];

    for (name, mutate, expected) in cases {
        let dir = fixture(&format!("bug-{name}"));
        propose_and_approve(&dir);
        mutate(&dir);
        for stage in ["ui", "3d"] {
            let verdict = reference_conformance_gate(&dir, stage);
            assert!(!verdict.passed, "planted bug {name} passed {stage}");
            let text = reasons(&verdict);
            assert!(text.contains(expected), "planted bug {name}: expected {expected}, got {text}");
        }
    }

    let agent_dir = fixture("agent-approval");
    ensure_reference_snapshot(&agent_dir).expect("propose");
    assert!(approve_reference_snapshot(&agent_dir, "agent").is_err());
    assert!(approve_reference_snapshot(&agent_dir, "").is_err());
}
