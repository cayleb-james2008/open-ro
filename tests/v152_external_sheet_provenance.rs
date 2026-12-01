//! v1.52 owner directive: a ChatGPT-art sheet may stand in for the Blender
//! sheet ONLY with a reframe receipt that hashes the raw art. Every other
//! gate (border, synthetic, dimensions, validator, hash pin) still applies.

use openro_rs::asset_forge::{autoproduce_sheet_acceptable, CHATGPT_ART_GENERATOR, FORGE_AUTOPRODUCE_SHEET_PX, SHEET_GEN_SCHEMA, SHEET_VALIDATE_SCHEMA};
use serde_json::{json, Value};

const SHA: &str = "3f9a1c2b4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8";
const ART_SHA: &str = "a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90";

fn external(art: Option<&str>) -> Value {
    let mut v = json!({
        "schema": SHEET_GEN_SCHEMA,
        "generator": CHATGPT_ART_GENERATOR,
        "modelId": "chatgpt-image-gen + reframe",
        "synthetic": false,
        "panelBorder": false,
        "width": FORGE_AUTOPRODUCE_SHEET_PX[0],
        "height": FORGE_AUTOPRODUCE_SHEET_PX[1],
        "panels": ["front", "side", "back"],
        "sha256": SHA,
    });
    if let Some(a) = art {
        v["artSourceSha256"] = json!(a);
    }
    v
}

fn verdict() -> Value {
    json!({
        "schema": SHEET_VALIDATE_SCHEMA,
        "passed": true,
        "sheet_sha256": SHA,
        "analysis": {"schema": "openro-sheet-validate/v1", "passed": true, "reasons": [], "corner_foreground_fraction": 0.17, "border_ring_detected": false, "alpha_clean": true, "background_uniform": true, "subject_bbox": [151, 97, 1384, 413]},
    })
}

#[test]
fn reframed_chatgpt_art_is_accepted_only_with_its_source_hash() {
    assert!(autoproduce_sheet_acceptable(&external(Some(ART_SHA)), &verdict(), SHA).is_ok());
}

#[test]
fn reframed_chatgpt_art_without_source_hash_is_refused() {
    let err = autoproduce_sheet_acceptable(&external(None), &verdict(), SHA).unwrap_err();
    assert!(err.contains("source art hash"), "{err}");
}

#[test]
fn reframed_chatgpt_art_with_a_malformed_source_hash_is_refused() {
    let err = autoproduce_sheet_acceptable(&external(Some("not-a-hash")), &verdict(), SHA).unwrap_err();
    assert!(err.contains("source art hash"), "{err}");
}

#[test]
fn reframed_chatgpt_art_still_needs_the_unmodified_validator_verdict() {
    let mut failing = verdict();
    failing["passed"] = json!(false);
    failing["analysis"]["passed"] = json!(false);
    assert!(autoproduce_sheet_acceptable(&external(Some(ART_SHA)), &failing, SHA).is_err());
}

#[test]
fn reframed_chatgpt_art_with_a_border_is_refused() {
    let mut bordered = external(Some(ART_SHA));
    bordered["panelBorder"] = json!(true);
    assert!(autoproduce_sheet_acceptable(&bordered, &verdict(), SHA).is_err());
}

#[test]
fn reframed_chatgpt_art_with_synthetic_pixels_is_refused() {
    let mut synthetic = external(Some(ART_SHA));
    synthetic["synthetic"] = json!(true);
    assert!(autoproduce_sheet_acceptable(&synthetic, &verdict(), SHA).is_err());
}

#[test]
fn unknown_generators_are_still_refused() {
    let mut other = external(Some(ART_SHA));
    other["generator"] = json!("hand-drawn-placeholder");
    let err = autoproduce_sheet_acceptable(&other, &verdict(), SHA).unwrap_err();
    assert!(err.contains("not produced by"), "{err}");
}
