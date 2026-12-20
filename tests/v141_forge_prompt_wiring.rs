//! v1.41.0 lead integration: the forge's image-generation handoff must pass
//! the character-art angle gate and name the real OpenRO project, not the
//! forge asset key. Both were observed broken on 2026-11-28.

use openro_rs::asset_forge::{
    build_hero_prompt, build_sheet_prompt, handle_forge_action, ForgeManager,
};
use serde_json::{json, Value};
use std::path::PathBuf;

static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);

fn scratch_project() -> PathBuf {
    let n = SEQ.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base
        .join("v141-forge-prompt-tests")
        .join(format!("{}-{n}", std::process::id()))
        .join("steal-a-meme-pack");
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch project");
    dir
}

#[test]
fn sheet_prompt_has_positive_camera_language() {
    let tokens = json!({ "subject": "Giga Chad meme translated into a chunky Roblox toy" });
    let prompt = build_sheet_prompt("character_sheet", &tokens, None).expect("sheet prompt");
    let low = prompt.to_ascii_lowercase();
    assert!(low.contains("eye-level"), "missing eye-level camera: {prompt}");
    assert!(low.contains("chest-height"), "missing chest-height framing: {prompt}");
    assert!(low.contains("neutral three-quarter"), "missing neutral three-quarter: {prompt}");
    for bad in ["worm's-eye", "low-angle", "floor-up", "upshot"] {
        assert!(!low.contains(bad), "disallowed low-angle phrase {bad}: {prompt}");
    }
}

#[test]
fn hero_prompt_keeps_single_view_and_positive_camera() {
    let tokens = json!({ "subject": "a chunky Giga Chad vinyl toy" });
    let prompt = build_hero_prompt("character_sheet", &tokens, None).expect("hero prompt");
    let low = prompt.to_ascii_lowercase();
    assert!(low.contains("eye-level"), "hero needs positive camera language: {prompt}");
    assert!(low.contains("exactly one object"), "hero must stay single-view: {prompt}");
    assert!(low.contains("never send the sheet"), "hero must not ingest the triptych: {prompt}");
}

#[test]
fn generate_handoff_names_the_project_not_the_asset_key() {
    let dir = scratch_project();
    let mut mgr = ForgeManager::new();
    let body: Value = json!({
        "asset": "giga_chad_v3",
        "mode": "character_sheet",
        "subject": "Giga Chad meme, squared jaw, plain white tank top, chunky Roblox toy body"
    });
    let out = handle_forge_action(&mut mgr, "sheet", &body, &dir).expect("forge sheet");
    assert_eq!(out["ok"], true, "forge sheet failed: {out}");
    let req = &out["generate_request"];
    assert_eq!(req["path"], "/api/art/generate");
    assert_eq!(req["body"]["project"], "steal-a-meme-pack", "wrong image-gen project: {req}");
    assert_eq!(
        req["body"]["out_path"],
        "art/forge/giga_chad_v3/sheet.png",
        "wrong output path: {req}"
    );
    let prompt = req["body"]["prompt"].as_str().unwrap().to_ascii_lowercase();
    assert!(prompt.contains("eye-level"), "image-gen prompt would be rejected: {prompt}");
}
