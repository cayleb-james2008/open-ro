//! OpenRO v1.41.0 — per-part character blueprints and prop/terrain mesh splits.
//!
//! Characters stop after the approved 3-view sheet: a deterministic, secret-free
//! character blueprint is written with no image-to-3D or Blender call. Props and terrain
//! keep the full TripoSR -> Blender polish -> deterministic part split path.

use openro_rs::asset_forge::{
    auto_palette, blueprint_part_prompt, blueprint_shape, ensure_transition, handle_forge_action,
    name_part, nearest_palette_index, palette_from_pixels, palette_colour, parse_hex_colour,
    parse_palette, part_crop_region, part_prompt, part_qc, plan_stage, part_attachment,
    part_dimensions, rgb_to_hex, sheet_cell_regions, validate_parts_manifest, ForgeManager,
    ForgeStage, BLUEPRINT_SCHEMA, FORGE_REL, POLISH_SCRIPT,
};
use openro_rs::config::scratch_root;
use openro_rs::png_io::{decode_rgba, encode_rgba};
use serde_json::json;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::SeqCst);
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"), "scratch root must not be under /tmp");
    let dir = root.join("v141-asset-forge-parts").join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn project(dir: &Path) -> PathBuf {
    let p = dir.join("project");
    std::fs::create_dir_all(&p).expect("create project dir");
    p
}

fn write(path: &Path, bytes: &[u8]) {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).expect("create parent");
    }
    std::fs::write(path, bytes).expect("write fixture");
}

/// 1536x512 FRONT/SIDE/BACK sheet with a grey background and vibrant shapes.
fn character_sheet() -> Vec<u8> {
    let (w, h) = (1536u32, 512u32);
    let mut px = vec![[128u8, 128, 128, 255]; (w * h) as usize];
    let colours = [[230u8, 40, 40, 255], [40u8, 210, 70, 255], [40u8, 90, 240, 255]];
    for (cell, colour) in colours.iter().enumerate() {
        for y in 120..420u32 {
            for x in (cell as u32 * 512 + 160)..(cell as u32 * 512 + 352) {
                px[y as usize * w as usize + x as usize] = *colour;
            }
        }
    }
    encode_rgba(w, h, &px)
}

// ---------------------------------------------------------------------------
// 1. Nearest-colour palette assignment
// ---------------------------------------------------------------------------

#[test]
fn nearest_colour_assignment_uses_squared_distance_and_stable_ties() {
    let red = parse_hex_colour("#FF0000").unwrap();
    let green = parse_hex_colour("#00FF00").unwrap();
    let blue = palette_colour(&json!([0, 0, 255])).unwrap();
    assert_eq!(red, [1.0, 0.0, 0.0]);
    assert_eq!(blue, [0.0, 0.0, 1.0]);
    let palette = [red, green, blue];
    assert_eq!(nearest_palette_index([0.9, 0.1, 0.05], &palette), Some(0));
    assert_eq!(nearest_palette_index([0.05, 0.85, 0.1], &palette), Some(1));
    assert_eq!(nearest_palette_index([0.1, 0.05, 0.8], &palette), Some(2));
    // Exact midpoint: first of the tied pair wins, so output never flickers.
    assert_eq!(nearest_palette_index([0.5, 0.5, 0.0], &palette), Some(0));
    assert_eq!(nearest_palette_index([1.0, 1.0, 1.0], &[]), None);
    assert_eq!(rgb_to_hex(red), "#FF0000");
    assert!(parse_hex_colour("not-hex").is_err());
}

#[test]
fn supplied_palette_is_sorted_and_accepts_hex_and_rgb_triples() {
    let value = json!({ "shirt": "#00FF00", "hair": [0, 0, 0], "shoes": [255, 255, 255] });
    let parsed = parse_palette(&value).unwrap();
    let names: Vec<&str> = parsed.iter().map(|(name, _)| name.as_str()).collect();
    assert_eq!(names, vec!["hair", "shirt", "shoes"]);
    assert_eq!(parsed[0].1, [0.0, 0.0, 0.0]);
    assert_eq!(parsed[1].1, [0.0, 1.0, 0.0]);
    assert_eq!(parsed[2].1, [1.0, 1.0, 1.0]);
    assert!(parse_palette(&json!({"bad": "nope"})).is_err());
}

// ---------------------------------------------------------------------------
// 2. Deterministic auto-palette + character sheet colours
// ---------------------------------------------------------------------------

#[test]
fn auto_palette_kmeans_is_deterministic_even_when_samples_are_reordered() {
    let mut samples = Vec::new();
    for i in 0..30 {
        samples.push([0.9, 0.05 + i as f32 * 0.001, 0.05]);
        samples.push([0.05, 0.8, 0.05 + i as f32 * 0.001]);
        samples.push([0.05, 0.05, 0.9 - i as f32 * 0.001]);
    }
    let mut shuffled = samples.clone();
    shuffled.reverse();
    let a = auto_palette(&samples, 3);
    let b = auto_palette(&shuffled, 3);
    assert_eq!(a, b, "k-means must not depend on triangle order");
    assert_eq!(a.len(), 3);
    assert_eq!(auto_palette(&samples, 99), auto_palette(&samples, 8));
    assert!(a.len() <= 8, "auto palette has at most eight colours");
    assert!(auto_palette(&[], 3).is_empty());
    for centre in &a {
        let distances = [
            nearest_palette_index(*centre, &a).unwrap(),
        ];
        assert_eq!(distances[0] < 3, true);
    }
}

#[test]
fn palette_from_pixels_drops_neutral_background_and_stays_deterministic() {
    let mut px: Vec<[u8; 4]> = vec![[128, 128, 128, 255]; 256 * 256];
    for i in 0..2000 {
        px[i] = [240, 30, 30, 255];
        px[256 * 256 - 1 - i] = [30, 30, 240, 255];
    }
    let a = palette_from_pixels(&px, 2);
    let b = palette_from_pixels(&px, 2);
    assert_eq!(a, b);
    assert_eq!(a.len(), 2, "grey sheet background must not become a part colour");
    assert!(a.iter().any(|c| c[0] > c[2]));
    assert!(a.iter().any(|c| c[2] > c[0]));
}

// ---------------------------------------------------------------------------
// 3. Plain naming, QC rejection and the planted-bug mutant
// ---------------------------------------------------------------------------

#[test]
fn part_names_follow_vertical_position_and_colour() {
    assert_eq!(name_part(0.9, [0.08, 0.05, 0.04], false, 0), "hair");
    assert_eq!(name_part(0.9, [0.95, 0.70, 0.55], false, 0), "head");
    assert_eq!(name_part(0.65, [0.2, 0.7, 0.9], false, 0), "shirt");
    assert_eq!(name_part(0.35, [0.1, 0.2, 0.6], false, 0), "pants");
    assert_eq!(name_part(0.05, [0.1, 0.1, 0.1], false, 0), "shoes");
    assert_eq!(name_part(0.9, [0.9, 0.7, 0.5], true, 7), "accessory_7");
}

#[test]
fn degenerate_fragmented_and_tiny_parts_are_rejected_with_agent_handoffs() {
    let reason = part_qc(4, 1, 0.5, 2.0).unwrap();
    assert!(reason.contains("degenerate"), "{reason}");
    let reason = part_qc(64, 7, 0.5, 2.0).unwrap();
    assert!(reason.contains("fragmented"), "{reason}");
    let reason = part_qc(64, 1, 0.001, 2.0).unwrap();
    assert!(reason.contains("tiny"), "{reason}");
    let reason = part_qc(5000, 1, 0.5, 2.0).unwrap();
    assert!(reason.contains("budget"), "{reason}");
    assert_eq!(part_qc(64, 1, 0.5, 2.0), None);
    let prompt = part_prompt("hair", "#101010");
    assert!(prompt.contains("hair"));
    assert!(prompt.contains("#101010"));
    assert!(prompt.to_ascii_lowercase().contains("one centred"));
    assert!(prompt.contains("no text"));
    assert!(!prompt.contains("Rune"));
}

#[test]
fn planted_bug_mutant_accepts_the_fragmented_part_the_real_gate_rejects() {
    // Mutant: QC that forgot the disconnected-component check. It accepts the
    // exact 7-island piece the real gate refuses, so the check is not vacuous.
    fn mutant_qc(triangles: usize, components: usize, bbox_max: f64, span: f64) -> Option<String> {
        let _ = components;
        if triangles < 12 || bbox_max < (0.005f64.max(span * 0.01)) {
            Some("mutant still checks size".to_string())
        } else {
            None
        }
    }
    assert_eq!(mutant_qc(64, 7, 0.5, 2.0), None, "mutant must accept the fragment cloud");
    let real = part_qc(64, 7, 0.5, 2.0).unwrap();
    assert!(real.contains("fragmented"), "real gate must fail the mutant input: {real}");
}

// ---------------------------------------------------------------------------
// 4. Stage machine: blueprint for characters, parts for props/terrain
// ---------------------------------------------------------------------------

#[test]
fn stage_machine_keeps_old_edges_and_adds_blueprint_and_parts() {
    assert_eq!(plan_stage(ForgeStage::Sheet).unwrap(), ForgeStage::ImageTo3D);
    assert_eq!(plan_stage(ForgeStage::Qc).unwrap(), ForgeStage::Approved);
    assert!(plan_stage(ForgeStage::Approved).is_err());
    assert!(ensure_transition(ForgeStage::Sheet, ForgeStage::Blueprint).is_ok());
    assert!(ensure_transition(ForgeStage::Sheet, ForgeStage::ImageTo3D).is_ok());
    // v1.43.0: blueprint/sticker-blockout mode is experimental_blockout_only and
    // can NEVER reach APPROVED. Real approval requires a passing parity verdict
    // on a sculpted, silhouette-matched mesh.
    assert!(ensure_transition(ForgeStage::Blueprint, ForgeStage::Approved).is_err());
    assert!(ensure_transition(ForgeStage::Blueprint, ForgeStage::Qc).is_err());
    assert!(ensure_transition(ForgeStage::BlenderPolish, ForgeStage::Parts).is_ok());
    assert!(ensure_transition(ForgeStage::BlenderPolish, ForgeStage::Qc).is_ok());
    assert!(ensure_transition(ForgeStage::Parts, ForgeStage::Qc).is_ok());
}

// ---------------------------------------------------------------------------
// 5. Character blueprint: pure specs and offline action
// ---------------------------------------------------------------------------

#[test]
fn blueprint_specs_are_plain_and_style_locked() {
    assert_eq!(part_dimensions("head"), [1.0, 1.0, 1.0]);
    assert_eq!(part_dimensions("shoes"), [0.45, 0.8, 0.35]);
    assert_eq!(part_attachment("hair")["attachment"], "HatAttachment");
    assert_eq!(part_attachment("shirt")["base_limb"], "Torso");
    assert_eq!(part_attachment("shoes")["attachment"], "FootAttachment");
    let shape = blueprint_shape("shirt", &["#FF2200".to_string()]);
    assert!(shape.contains("slight bevel"));
    assert!(shape.contains("#FF2200"));
    assert!(shape.contains("no text or logos"));
    let prompt = blueprint_part_prompt("shirt", &shape, [1.2, 0.7, 1.4]);
    let low = prompt.to_ascii_lowercase();
    assert!(low.contains("one centred"));
    assert!(low.contains("eye-level"));
    assert!(low.contains("no text or logos"));
    assert!(low.contains("1.2 x 0.7 x 1.4 studs"));
    assert!(!low.contains("rune"));
}

#[test]
fn sheet_cells_and_part_bands_are_deterministic() {
    let cells = sheet_cell_regions(1536, 512);
    assert_eq!(cells.len(), 3);
    assert_eq!(cells[0]["view"], "front");
    assert_eq!(cells[0]["width"], 512);
    assert_eq!(cells[2]["x"], 1024);
    assert_eq!(sheet_cell_regions(512, 512).len(), 1);
    let head = part_crop_region(&cells[0], "head");
    let shoes = part_crop_region(&cells[0], "shoes");
    assert_eq!(head["x"], 0);
    assert_eq!(head["y"], 0);
    assert!(head["height"].as_u64().unwrap() > 0);
    assert!(shoes["y"].as_u64().unwrap() > head["y"].as_u64().unwrap());
    assert_eq!(part_crop_region(&cells[0], "head"), head);
}

#[test]
fn character_blueprint_runs_offline_from_the_approved_sheet() {
    let dir = scratch("blueprint-offline");
    let proj = project(&dir);
    let sheet = proj.join(FORGE_REL).join("giga").join("sheet.png");
    write(&sheet, &character_sheet());
    let mut mgr = ForgeManager::new();
    let sheet_body = json!({
        "asset": "giga",
        "mode": "character_sheet",
        "sheet_path": "art/forge/giga/sheet.png",
        "subject": "chunky Giga Chad toy",
        "api_key": "sk-BLUEPRINT-LEAK"
    });
    let s = handle_forge_action(&mut mgr, "sheet", &sheet_body, &proj).unwrap();
    assert_eq!(s["stage"], "sheet");
    let out = handle_forge_action(&mut mgr, "blueprint", &json!({ "asset": "giga" }), &proj)
        .unwrap();
    assert_eq!(out["ok"], true, "blueprint failed: {out}");
    assert_eq!(out["stage"], "blueprint");
    assert!(out.get("pid").is_none(), "blueprint must not spawn Blender or TripoSR");
    let bp = &out["blueprint"];
    assert_eq!(bp["schema"], BLUEPRINT_SCHEMA);
    assert_eq!(bp["secret_free"], true);
    assert!(bp["style_lock"].as_str().unwrap().contains("no text or logos"));
    assert_eq!(bp["source_sheet"]["sha256"], s["sheet_sha256"]);
    let parts = bp["parts"].as_array().unwrap();
    let names: Vec<&str> = parts.iter().map(|p| p["name"].as_str().unwrap()).collect();
    assert_eq!(names, vec!["head", "hair", "shirt", "pants", "shoes", "accessory_1"]);
    let session = mgr.get("giga").unwrap();
    assert!(session.mesh_path.is_none() && session.polished_path.is_none());
    assert_eq!(out["needs_individual_regeneration"].as_array().unwrap().len(), 0);
    for part in parts {
        assert!(part["target_shape"].as_str().unwrap().contains("slight bevel"));
        assert!(part["colours"].as_array().unwrap().len() >= 1);
        assert!(part["dimensions_studs"]["height"].as_f64().unwrap() > 0.0);
        assert!(part["pivot"]["base_limb"].is_string());
        assert!(part["hero_prompt"].as_str().unwrap().contains("eye-level"));
        let rel = part["sheet_region"]["file"].as_str().unwrap();
        let crop = proj.join(rel);
        assert!(crop.is_file(), "missing visual reference crop: {rel}");
        let (w, h, _) = decode_rgba(&std::fs::read(&crop).unwrap()).unwrap();
        assert_eq!(w, part["sheet_region"]["width"].as_u64().unwrap() as u32);
        assert_eq!(h, part["sheet_region"]["height"].as_u64().unwrap() as u32);
    }
    let bp_path = proj.join(FORGE_REL).join("giga").join("blueprint.json");
    assert!(bp_path.is_file());
    let bp_text = std::fs::read_to_string(&bp_path).unwrap();
    assert!(!bp_text.contains("sk-BLUEPRINT-LEAK"));
    assert!(!bp_text.contains("api_key"));
    let manifest_text = std::fs::read_to_string(
        proj.join(FORGE_REL).join("giga").join("manifest.json"),
    ).unwrap();
    assert!(manifest_text.contains("character_blueprint"));
    assert!(!manifest_text.contains("sk-BLUEPRINT-LEAK"));
    assert!(!proj.join(FORGE_REL).join("giga").join("mesh").exists());
    assert!(!proj.join(FORGE_REL).join("giga").join("polish").exists());
}

#[test]
fn blueprint_refuses_props_and_missing_sheets_and_approve_refuses_rejections() {
    let dir = scratch("blueprint-gates");
    let proj = project(&dir);
    let mut mgr = ForgeManager::new();
    let prop = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "kiosk", "mode": "prop_tool_sheet", "subject": "neon kiosk" }),
        &proj,
    ).unwrap();
    assert_eq!(prop["stage"], "sheet");
    let err = handle_forge_action(&mut mgr, "blueprint", &json!({ "asset": "kiosk" }), &proj)
        .unwrap_err();
    assert!(err.contains("characters"), "{err}");

    let no_sheet = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "nosheet", "mode": "character_sheet", "subject": "toy" }),
        &proj,
    ).unwrap();
    assert_eq!(no_sheet["stage"], "sheet");
    let err = handle_forge_action(&mut mgr, "blueprint", &json!({ "asset": "nosheet" }), &proj)
        .unwrap_err();
    assert!(err.contains("sheet_path"), "{err}");

    // Planted bug: an approver ignoring unresolved blueprint rejections would
    // approve this session, while the real gate must refuse it.
    {
        let session = mgr.session_mut("nosheet").unwrap();
        session.stage = ForgeStage::Blueprint;
        session.blueprint_data = Some(json!({
            "schema": BLUEPRINT_SCHEMA,
            "needs_individual_regeneration": [{
                "name": "hair",
                "reason": "sheet crop is too small to use as a visual reference",
                "hero_prompt": "One centred hair piece only."
            }]
        }));
    }
    let persisted = serde_json::to_string(mgr.get("nosheet").unwrap()).unwrap();
    write(&proj.join(FORGE_REL).join("nosheet").join("session.json"), persisted.as_bytes());
    let mutant_approves = mgr.get("nosheet").unwrap().blueprint_data.is_some();
    assert!(mutant_approves, "mutant precondition: blueprint exists");
    let err = handle_forge_action(&mut mgr, "approve", &json!({ "asset": "nosheet" }), &proj)
        .unwrap_err();
    // v1.43.0: blueprint/sticker-blockout mode is experimental only and the
    // transition to APPROVED is refused outright — a stronger refusal than the
    // unresolved-rejections check. Both are acceptable proofs the gate holds.
    assert!(
        err.contains("unresolved rejections")
            || err.contains("invalid forge transition blueprint -> approved"),
        "{err}"
    );
}

#[test]
fn approve_refuses_a_part_set_with_unresolved_rejections() {
    let dir = scratch("parts-approve-gate");
    let proj = project(&dir);
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "rejected_parts", "mode": "prop_tool_sheet", "subject": "kiosk" }),
        &proj,
    ).unwrap();
    {
        let session = mgr.session_mut("rejected_parts").unwrap();
        session.stage = ForgeStage::Qc;
        session.qc = Some(json!({ "passed": true }));
        session.parts_data = Some(json!({
            "schema": "openro-asset-forge-parts/v1",
            "secret_free": true,
            "needs_individual_regeneration": [{
                "name": "accessory_1",
                "reason": "fragmented: 7 disconnected components, maximum 2",
                "hero_prompt": "One centred accessory_1 piece only."
            }]
        }));
    }
    let persisted = serde_json::to_string(mgr.get("rejected_parts").unwrap()).unwrap();
    write(&proj.join(FORGE_REL).join("rejected_parts").join("session.json"), persisted.as_bytes());
    // Mutant: a gate that only reads QC would approve this exact session.
    assert_eq!(mgr.get("rejected_parts").unwrap().qc.as_ref().unwrap()["passed"], true);
    let err = handle_forge_action(
        &mut mgr,
        "approve",
        &json!({ "asset": "rejected_parts" }),
        &proj,
    ).unwrap_err();
    assert!(err.contains("unresolved rejections"), "{err}");
}

#[test]
fn parts_manifest_validator_refuses_stale_and_unsafe_manifests() {
    let good = json!({
        "schema": "openro-asset-forge-parts/v1",
        "source_mesh_sha256": "abc",
        "secret_free": true,
        "parts": [{
            "slug": "hair",
            "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            "triangle_count": 24
        }]
    });
    assert!(validate_parts_manifest(&good, Some("abc")).is_ok());
    assert!(validate_parts_manifest(&good, Some("stale")).is_err());
    let mut unsafe_manifest = good.clone();
    unsafe_manifest["parts"][0]["slug"] = json!("../escape");
    assert!(validate_parts_manifest(&unsafe_manifest, Some("abc")).is_err());
    let mut secret = good.clone();
    secret["secret_free"] = json!(false);
    assert!(validate_parts_manifest(&secret, Some("abc")).is_err());
}

// ---------------------------------------------------------------------------
// 6. Real Blender split of a synthetic two-colour mesh (prop path)
// ---------------------------------------------------------------------------

fn cube(triangles: &mut Vec<([f32; 3], [f32; 3])>, y0: f32, y1: f32, colour: [f32; 3]) {
    let x0 = -0.3f32;
    let x1 = 0.3f32;
    let z0 = -0.3f32;
    let z1 = 0.3f32;
    let faces: [[[f32; 3]; 4]; 6] = [
        [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]],
        [[x1, y0, z1], [x0, y0, z1], [x0, y1, z1], [x1, y1, z1]],
        [[x0, y0, z1], [x0, y0, z0], [x0, y1, z0], [x0, y1, z1]],
        [[x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0]],
        [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]],
        [[x0, y0, z1], [x1, y0, z1], [x1, y0, z0], [x0, y0, z0]],
    ];
    for face in faces {
        for tri in [[0usize, 1, 2], [0, 2, 3]] {
            for idx in tri {
                triangles.push((face[idx], colour));
            }
        }
    }
}

fn two_colour_glb() -> Vec<u8> {
    let mut tris: Vec<([f32; 3], [f32; 3])> = Vec::new();
    cube(&mut tris, 0.0, 0.5, [1.0, 0.0, 0.0]);
    cube(&mut tris, 0.5, 1.0, [0.0, 0.0, 1.0]);
    let mut pos = Vec::new();
    let mut col = Vec::new();
    for (p, c) in &tris {
        for value in p {
            pos.extend_from_slice(&value.to_le_bytes());
        }
        for value in [c[0], c[1], c[2], 1.0] {
            col.extend_from_slice(&value.to_le_bytes());
        }
    }
    let pos_len = pos.len() as u64;
    let col_len = col.len() as u64;
    let json = json!({
        "asset": { "version": "2.0", "generator": "openro-v141-test" },
        "scene": 0,
        "scenes": [{ "nodes": [0] }],
        "nodes": [{ "mesh": 0 }],
        "meshes": [{ "primitives": [{ "attributes": { "POSITION": 0, "COLOR_0": 1 } }] }],
        "buffers": [{ "byteLength": pos_len + col_len }],
        "bufferViews": [
            { "buffer": 0, "byteOffset": 0, "byteLength": pos_len },
            { "buffer": 0, "byteOffset": pos_len, "byteLength": col_len },
        ],
        "accessors": [
            { "bufferView": 0, "componentType": 5126, "count": tris.len(),
              "type": "VEC3", "min": [-0.3, 0.0, -0.3], "max": [0.3, 1.0, 0.3] },
            { "bufferView": 1, "componentType": 5126, "count": tris.len(), "type": "VEC4" },
        ],
    });
    let mut text = serde_json::to_string(&json).unwrap().into_bytes();
    while text.len() % 4 != 0 {
        text.push(b' ');
    }
    let mut bin = pos;
    bin.extend_from_slice(&col);
    while bin.len() % 4 != 0 {
        bin.push(0);
    }
    let total = 12 + 8 + text.len() + 8 + bin.len();
    let mut out = Vec::with_capacity(total);
    out.extend_from_slice(&0x46546c67u32.to_le_bytes());
    out.extend_from_slice(&2u32.to_le_bytes());
    out.extend_from_slice(&(total as u32).to_le_bytes());
    out.extend_from_slice(&(text.len() as u32).to_le_bytes());
    out.extend_from_slice(&0x4e4f534au32.to_le_bytes());
    out.extend_from_slice(&text);
    out.extend_from_slice(&(bin.len() as u32).to_le_bytes());
    out.extend_from_slice(&0x004e4942u32.to_le_bytes());
    out.extend_from_slice(&bin);
    out
}

#[test]
fn blender_splits_a_synthetic_two_colour_mesh_into_separate_parts() {
    let blender = PathBuf::from(
        std::env::var("OPENRO_BLENDER_BIN").unwrap_or_else(|_| "/usr/bin/blender".to_string()),
    );
    if !blender.is_file() {
        eprintln!("SKIPPED real Blender split: no Blender binary at {}", blender.display());
        return;
    }
    let dir = scratch("blender-split");
    let proj = project(&dir);
    let glb = two_colour_glb();
    let mesh = proj.join(FORGE_REL).join("two_tone").join("polished.glb");
    write(&mesh, &glb);
    use openro_rs::asset_forge::hash_file;
    let sha = hash_file(&mesh).unwrap();
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "two_tone", "mode": "prop_tool_sheet", "subject": "two tone block" }),
        &proj,
    ).unwrap();
    {
        let session = mgr.session_mut("two_tone").unwrap();
        session.stage = ForgeStage::BlenderPolish;
        session.polished_path = Some("art/forge/two_tone/polished.glb".to_string());
        session.polished_sha256 = Some(sha.clone());
    }
    let persisted = serde_json::to_string(mgr.get("two_tone").unwrap()).unwrap();
    write(&proj.join(FORGE_REL).join("two_tone").join("session.json"), persisted.as_bytes());
    let out = handle_forge_action(
        &mut mgr,
        "parts",
        &json!({
            "asset": "two_tone",
            "palette": { "bottom": "#FF0000", "top": "#0000FF" }
        }),
        &proj,
    ).unwrap_or_else(|e| panic!("forge/parts failed: {e}"));
    assert_eq!(out["ok"], true);
    assert_eq!(out["stage"], "parts");
    assert_eq!(out["needs_individual_regeneration"].as_array().unwrap().len(), 0);
    let manifest = &out["manifest"];
    assert_eq!(manifest["source_mesh_sha256"], sha);
    assert_eq!(manifest["secret_free"], true);
    let parts = manifest["parts"].as_array().unwrap();
    assert_eq!(parts.len(), 2, "two colours must yield two MeshParts: {manifest}");
    for part in parts {
        let slug = part["slug"].as_str().unwrap();
        let path = proj.join(FORGE_REL).join("two_tone").join("parts").join(format!("{slug}.glb"));
        assert!(path.is_file(), "missing part GLB: {}", path.display());
        assert_eq!(hash_file(&path).unwrap(), part["sha256"]);
        assert_eq!(part["triangle_count"], 12);
        assert!(part["bbox"]["min"][1].as_f64().unwrap().abs() < 1e-4,
            "pivot must be at the bottom (Y=0): {part}");
        let bytes = std::fs::read(&path).unwrap();
        assert!(windows_contains(&bytes, b"COLOR_0"), "vertex colours must survive export");
    }
    let names: Vec<&str> = parts.iter().map(|p| p["name"].as_str().unwrap()).collect();
    assert!(names.contains(&"bottom") && names.contains(&"top"), "{names:?}");
    let log = std::fs::read_to_string(
        proj.join(FORGE_REL).join("two_tone").join("parts-work").join("blender.log"),
    ).unwrap();
    assert!(log.contains("ASSET_FORGE_PARTS_OK"), "Blender did not complete the split: {log}");
    let _ = POLISH_SCRIPT;
}

fn windows_contains(haystack: &[u8], needle: &[u8]) -> bool {
    haystack.windows(needle.len()).any(|w| w == needle)
}
