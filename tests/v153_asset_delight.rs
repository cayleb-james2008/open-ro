//! v1.53.0 delight routing: soft-lit ChatGPT art must be de-lit before albedo is
//! baked; flat Blender sheets keep the identity path.

use openro_rs::asset_forge::{sheet_needs_delight, CHATGPT_ART_GENERATOR};
use serde_json::json;

#[test]
fn chatgpt_art_sheets_are_de_lit() {
    assert!(sheet_needs_delight(&json!({ "generator": CHATGPT_ART_GENERATOR })));
}

#[test]
fn flat_blender_sheets_keep_the_identity_path() {
    assert!(!sheet_needs_delight(&json!({ "generator": "local-blender-orthographic" })));
}

#[test]
fn missing_or_unknown_generator_does_not_de_light() {
    assert!(!sheet_needs_delight(&json!({})));
    assert!(!sheet_needs_delight(&json!({ "generator": "" })));
}
