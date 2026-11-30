//! v1.52.0 — the original clean-room exemption must not weaken the reference gate.
//! Planted bugs: a declared reference, and a non-clean-room project, must still fail closed.

use openro_rs::reference_search::reference_conformance_gate;
use std::path::PathBuf;

fn scratch(label: &str) -> PathBuf {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("manifest parent")
        .join("v152-reference-gate-tests")
        .join(label);
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).expect("create scratch");
    root
}

#[test]
fn original_clean_room_design_is_exempt() {
    let dir = scratch("original");
    std::fs::write(
        dir.join("openro.project.json"),
        r#"{"name":"original-hero","clean_room":true,"universeId":null,"placeId":null}"#,
    )
    .unwrap();
    let verdict = reference_conformance_gate(&dir, "3d");
    assert!(verdict.passed, "original clean-room design must proceed: {verdict:?}");
    assert_eq!(verdict.checks["original_clean_room_design"], true);
}

#[test]
fn declared_reference_still_requires_an_approved_snapshot() {
    let dir = scratch("declared-reference");
    std::fs::write(
        dir.join("openro.project.json"),
        r#"{"name":"derived","clean_room":true}"#,
    )
    .unwrap();
    std::fs::create_dir_all(dir.join(".harness")).unwrap();
    std::fs::write(
        dir.join(".harness/contract.json"),
        r#"{"reference_game":{"universe":"10765288803"}}"#,
    )
    .unwrap();
    let verdict = reference_conformance_gate(&dir, "3d");
    assert!(!verdict.passed, "reference-derived generation must fail closed: {verdict:?}");
    assert!(
        verdict.reasons.iter().any(|r| r.contains("snapshot_missing")),
        "must name the missing approved snapshot: {:?}", verdict.reasons
    );
}

#[test]
fn non_clean_room_project_is_not_exempt() {
    let dir = scratch("not-clean-room");
    std::fs::write(
        dir.join("openro.project.json"),
        r#"{"name":"not-original","clean_room":false}"#,
    )
    .unwrap();
    let verdict = reference_conformance_gate(&dir, "3d");
    assert!(!verdict.passed, "no exemption without clean_room=true: {verdict:?}");
    assert!(
        verdict.reasons.iter().any(|r| r.contains("reference_not_declared")),
        "must keep the original fail-closed reason: {:?}", verdict.reasons
    );
}
