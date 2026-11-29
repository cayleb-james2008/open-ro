//! OpenRO v1.41.0 — deterministic Blender rebuild from an approved sheet.
//!
//! The old image-to-3D path makes unusable slabs. These checks cover the
//! preferred path: pure rectangle/heightmap helpers, rejection gates, named-IP
//! twist lock, and (when Blender is installed) real GLB exports.

use openro_rs::asset_forge::{
    handle_forge_action, is_foreground_pixel, rebuild_labels, rebuild_named_reference,
    rebuild_part_prompt, rebuild_part_qc, rebuild_twist, rebuild_twist_allowed,
    sample_terrain_heights, terrain_mesh_stats, ForgeManager, ForgeSession, RebuildRect,
    FORGE_REL, POLISH_SCRIPT,
};
use openro_rs::config::scratch_root;
use openro_rs::png_io::encode_rgba;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::SeqCst);
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"), "scratch root must not be under /tmp");
    let dir = root.join("v141-asset-forge-rebuild").join(format!("{label}-{}-{n}", std::process::id()));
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

fn hash_file(path: &Path) -> String {
    openro_rs::asset_forge::hash_file(path).expect("hash artifact")
}

fn windows_contains(haystack: &[u8], needle: &[u8]) -> bool {
    haystack.windows(needle.len()).any(|w| w == needle)
}

/// 64x64 sheet: red upper-left quadrant, blue lower-right, grey background.
fn two_colour_sheet() -> Vec<u8> {
    let (w, h) = (64u32, 64u32);
    let mut px = vec![[128u8, 128, 128, 255]; (w * h) as usize];
    for y in 0..32u32 {
        for x in 0..32u32 {
            px[(y * w + x) as usize] = [240, 30, 30, 255];
        }
    }
    for y in 32..64u32 {
        for x in 32..64u32 {
            px[(y * w + x) as usize] = [30, 30, 240, 255];
        }
    }
    encode_rgba(w, h, &px)
}

fn gradient_sheet() -> Vec<u8> {
    let (w, h) = (64u32, 64u32);
    let mut px = vec![[0u8, 0, 0, 255]; (w * h) as usize];
    for y in 0..h {
        for x in 0..w {
            let v = ((x + y) * 255 / (w + h)) as u8;
            px[(y * w + x) as usize] = [v, v, v, 255];
        }
    }
    encode_rgba(w, h, &px)
}

struct GlbInfo {
    triangles: usize,
    min_y: f64,
    max_y: f64,
    bytes: Vec<u8>,
}

fn glb_info(path: &Path) -> GlbInfo {
    let bytes = std::fs::read(path).expect("read GLB");
    assert_eq!(&bytes[..4], b"glTF", "not a GLB: {}", path.display());
    let json_len = u32::from_le_bytes(bytes[12..16].try_into().unwrap()) as usize;
    let json: Value = serde_json::from_slice(&bytes[20..20 + json_len]).expect("GLB JSON chunk");
    let prim = &json["meshes"][0]["primitives"][0];
    let accessors = json["accessors"].as_array().expect("accessors");
    let triangles = if let Some(idx) = prim["indices"].as_u64() {
        accessors[idx as usize]["count"].as_u64().unwrap() as usize / 3
    } else {
        let pos = prim["attributes"]["POSITION"].as_u64().unwrap() as usize;
        accessors[pos]["count"].as_u64().unwrap() as usize / 3
    };
    let pos = prim["attributes"]["POSITION"].as_u64().unwrap() as usize;
    let lo = accessors[pos]["min"][1].as_f64().expect("position min Y");
    let hi = accessors[pos]["max"][1].as_f64().expect("position max Y");
    GlbInfo { triangles, min_y: lo, max_y: hi, bytes }
}

// ---------------------------------------------------------------------------
// 1. Deterministic rectangle merging
// ---------------------------------------------------------------------------

#[test]
fn rectangle_merge_is_deterministic_label_safe_and_maximal() {
    let labels = vec![
        vec![0, 0, 0, 0],
        vec![0, 1, 1, 0],
        vec![0, 1, 1, 0],
        vec![0, 0, 2, 2],
    ];
    let a = openro_rs::asset_forge::merge_rectangles(&labels);
    let b = openro_rs::asset_forge::merge_rectangles(&labels);
    assert_eq!(a, b, "same grid must merge identically every run");
    assert_eq!(a.len(), 2, "two colours must not merge into one rectangle: {a:?}");
    assert_eq!(a[0], RebuildRect { x: 1, y: 1, w: 2, h: 2, label: 1 });
    assert_eq!(a[1], RebuildRect { x: 2, y: 3, w: 2, h: 1, label: 2 });
    // An L-shape becomes two deterministic rectangles, never one mixed box.
    let l_shape = vec![vec![1, 1], vec![1, 0]];
    let parts = openro_rs::asset_forge::merge_rectangles(&l_shape);
    assert_eq!(parts.len(), 2);
    assert_eq!(parts[0], RebuildRect { x: 0, y: 0, w: 2, h: 1, label: 1 });
    assert_eq!(parts[1], RebuildRect { x: 0, y: 1, w: 1, h: 1, label: 1 });
}

// ---------------------------------------------------------------------------
// 2. Foreground vs neutral background
// ---------------------------------------------------------------------------

#[test]
fn foreground_labels_drop_neutral_background_and_assign_palette() {
    let png = two_colour_sheet();
    let (w, h, pixels) = openro_rs::png_io::decode_rgba(&png).expect("decode sheet");
    let palette = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]];
    let labels = rebuild_labels(&pixels, w as usize, h as usize, 8, &palette);
    assert_eq!(labels.len(), 8);
    assert_eq!(labels[0][0], 1, "top-left cell centre is inside the red quadrant");
    assert_eq!(labels[2][2], 1, "upper-left red quadrant");
    assert_eq!(labels[6][6], 2, "lower-right blue quadrant");
    assert_eq!(labels[0][7], 0, "upper-right grey background");
    assert!(is_foreground_pixel([1.0, 0.0, 0.0]));
    assert!(!is_foreground_pixel([0.5, 0.5, 0.5]));
    assert!(!is_foreground_pixel([0.99, 0.99, 0.99]));
}

// ---------------------------------------------------------------------------
// 3. Terrain solidity
// ---------------------------------------------------------------------------

#[test]
fn terrain_heightmap_and_mesh_are_a_closed_solid() {
    let png = gradient_sheet();
    let (w, h, mut pixels) = openro_rs::png_io::decode_rgba(&png).expect("decode gradient");
    pixels[(8 * w as usize) + 8] = [255, 255, 255, 255]; // top-left cell centre
    let heights = sample_terrain_heights(&pixels, w as usize, h as usize, 4, 1.0, 2.0);
    assert_eq!(heights.len(), 4);
    assert_eq!(heights[0].len(), 4);
    assert!((heights[0][0] - 0.7).abs() < 0.12, "luminance must drive height: {:?}", heights[0][0]);
    let stats = terrain_mesh_stats(9);
    assert_eq!(stats.top_triangles, 128);
    assert_eq!(stats.bottom_triangles, 128, "bottom cap must match the top");
    assert_eq!(stats.wall_triangles, 64, "four boundary walls");
    assert_eq!(stats.total_triangles, 320);
    assert!(stats.closed);
    assert!(!terrain_mesh_stats(1).closed, "a single sample is not a closed solid");
}

// ---------------------------------------------------------------------------
// 4. Part rejection and named-IP twist lock
// ---------------------------------------------------------------------------

#[test]
fn tiny_and_fragmented_parts_get_specific_regeneration_prompts() {
    let tiny = rebuild_part_qc(1, 1, 8).expect("tiny region rejected");
    assert!(tiny.contains("visually tiny"), "{tiny}");
    let fragmented = rebuild_part_qc(100, 3, 8).expect("fragmented region rejected");
    assert!(fragmented.contains("fragmented"), "{fragmented}");
    assert!(rebuild_part_qc(100, 1, 8).is_none());

    let original = rebuild_part_prompt("red", "#FF0000", "prop", Some("small raised panel"), false);
    assert!(original.contains("authored twist"));
    assert!(original.contains("eye-level"));
    let named = rebuild_part_prompt("Luffy", "#FF0000", "prop", Some("small raised panel"), true);
    assert!(!named.contains("authored twist"), "named IP must not be skewed");
    assert!(named.contains("Preserve the named reference exactly"));
    assert!(named.contains("Luffy"), "named identity must not be renamed");
}

#[test]
fn twist_is_deterministic_and_defaults_off_for_named_references() {
    let a = rebuild_twist("prop_kit", "red_1");
    let b = rebuild_twist("prop_kit", "red_1");
    assert_eq!(a, b, "twist must never be random per run");
    assert_eq!(a["seed"].as_str().unwrap().len(), 16);
    let kinds = ["asymmetric-panel", "signature-trim", "silhouette-accent", "emblem", "bevel-pattern"];
    assert!(kinds.contains(&a["kind"].as_str().unwrap()), "{a}");
    assert!(a["detail"].as_str().unwrap().len() > 10);
    let session = ForgeSession::new("prop_kit", "prop_tool_sheet");
    assert!(!rebuild_twist_allowed(&json!({}), &session), "default must be off");
    assert!(!rebuild_named_reference(&json!({}), &session));
    assert!(rebuild_twist_allowed(&json!({ "original": true }), &session));
    assert!(!rebuild_twist_allowed(
        &json!({ "original": true, "named_reference": true }), &session,
    ));
    assert!(rebuild_named_reference(&json!({ "reference_type": "named" }), &session));
}

// ---------------------------------------------------------------------------
// 5. Planted-bug negative case: the mutants must fail the real guards
// ---------------------------------------------------------------------------

#[test]
fn planted_bug_mutants_fail_the_real_guards() {
    let labels = vec![
        vec![1, 1, 1, 1],
        vec![1, 1, 1, 1],
        vec![2, 2, 2, 2],
    ];
    let real = openro_rs::asset_forge::merge_rectangles(&labels);
    // Mutant: merge foreground without checking the label, as image-to-3D slabs do.
    let flattened: Vec<Vec<u32>> = labels.iter().map(|row| row.iter().map(|v| (*v != 0) as u32).collect()).collect();
    let mutant = openro_rs::asset_forge::merge_rectangles(&flattened);
    assert_eq!(mutant.len(), 1, "label-blind mutant must fuse the two bands");
    assert_eq!(real.len(), 2, "planted bug collapses two colours into one box");
    for rect in &real {
        for y in rect.y..(rect.y + rect.h) {
            for x in rect.x..(rect.x + rect.w) {
                assert_eq!(labels[y][x], rect.label, "real merge must stay label-uniform");
            }
        }
    }
    // Mutant: hollow terrain (no bottom cap) must not pass the closed-solid check.
    let stats = terrain_mesh_stats(9);
    let mutant_triangles = stats.top_triangles + stats.wall_triangles;
    assert_ne!(mutant_triangles, stats.total_triangles);
    assert!(stats.closed && stats.bottom_triangles > 0, "real terrain closes the bottom");
}

// ---------------------------------------------------------------------------
// 6. Action validation without Blender
// ---------------------------------------------------------------------------

#[test]
fn rebuild_action_rejects_bad_mode_and_missing_sheet() {
    let dir = scratch("reject");
    let proj = project(&dir);
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "reject", "mode": "prop_tool_sheet", "subject": "original box" }),
        &proj,
    ).expect("sheet");
    let bad_mode = handle_forge_action(
        &mut mgr,
        "rebuild",
        &json!({ "asset": "reject", "mode": "sculpt" }),
        &proj,
    );
    assert!(bad_mode.is_err(), "unknown mode must fail: {bad_mode:?}");
    let missing = handle_forge_action(
        &mut mgr,
        "rebuild",
        &json!({ "asset": "reject", "mode": "prop", "sheet_path": "art/forge/reject/missing.png" }),
        &proj,
    );
    assert!(missing.is_err(), "missing sheet must fail: {missing:?}");
    let escaping = handle_forge_action(
        &mut mgr,
        "rebuild",
        &json!({ "asset": "reject", "mode": "prop", "sheet_path": "/tmp/evil.png" }),
        &proj,
    );
    assert!(escaping.is_err(), "absolute /tmp sheet must fail: {escaping:?}");
}

// ---------------------------------------------------------------------------
// 7. Real Blender exports (skipped only when Blender is absent)
// ---------------------------------------------------------------------------

fn blender_bin() -> Option<PathBuf> {
    let path = PathBuf::from(
        std::env::var("OPENRO_BLENDER_BIN").unwrap_or_else(|_| "/usr/bin/blender".to_string()),
    );
    if path.is_file() { Some(path) } else {
        eprintln!("SKIPPED real Blender rebuild: no binary at {}", path.display());
        None
    }
}

#[test]
fn blender_rebuilds_a_two_colour_sheet_into_two_glbs() {
    let Some(_blender) = blender_bin() else { return };
    let dir = scratch("blender-prop");
    let proj = project(&dir);
    let sheet_rel = format!("{FORGE_REL}/rebuild_prop/sheet.png");
    write(&proj.join(&sheet_rel), &two_colour_sheet());
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "rebuild_prop", "mode": "prop_tool_sheet", "subject": "original two-block prop" }),
        &proj,
    ).expect("sheet");
    let out = handle_forge_action(
        &mut mgr,
        "rebuild",
        &json!({
            "asset": "rebuild_prop",
            "sheet_path": sheet_rel,
            "mode": "prop",
            "grid": 8,
            "palette": { "blue": "#0000FF", "red": "#FF0000" },
            "original": true,
            "target_span": 2.0,
            "bevel": 0.01
        }),
        &proj,
    ).unwrap_or_else(|e| panic!("forge/rebuild failed: {e}"));
    assert_eq!(out["ok"], true);
    assert_eq!(out["mode"], "prop");
    assert_eq!(out["twist_allowed"], true, "explicit original may take a twist: {out}");
    assert_eq!(out["needs_individual_regeneration"].as_array().unwrap().len(), 0);
    let manifest = &out["manifest"];
    assert_eq!(manifest["secret_free"], true);
    assert_eq!(manifest["twist_allowed"], true);
    let parts = manifest["parts"].as_array().unwrap();
    assert_eq!(parts.len(), 2, "two colours must yield two GLBs: {manifest}");
    let mut names = Vec::new();
    for part in parts {
        let slug = part["slug"].as_str().unwrap();
        names.push(part["name"].as_str().unwrap());
        let path = proj.join(FORGE_REL).join("rebuild_prop").join("rebuild").join("parts").join(format!("{slug}.glb"));
        assert!(path.is_file(), "missing rebuilt part: {}", path.display());
        assert_eq!(hash_file(&path), part["sha256"].as_str().unwrap());
        assert!(part["bbox"]["min"][1].as_f64().unwrap().abs() < 1e-4, "bottom Y=0: {part}");
        assert!(part["triangle_count"].as_u64().unwrap() >= 12);
        let info = glb_info(&path);
        assert_eq!(info.triangles, part["triangle_count"].as_u64().unwrap() as usize);
        assert!(windows_contains(&info.bytes, b"COLOR_0"), "vertex colours in GLB");
        let twist = part["twist"].as_object().expect("twist on each part");
        assert!(twist["kind"].as_str().unwrap().len() > 3);
        assert_eq!(twist["seed"].as_str().unwrap().len(), 16);
        eprintln!("REBUILT_PART {} {}", part["name"], path.display());
    }
    assert!(names.contains(&"red") && names.contains(&"blue"), "{names:?}");
    let log = std::fs::read_to_string(
        proj.join(FORGE_REL).join("rebuild_prop").join("rebuild-work").join("blender.log"),
    ).unwrap();
    assert!(log.contains("ASSET_FORGE_REBUILD_OK"), "Blender rebuild did not finish: {log}");
    eprintln!("REBUILD_MANIFEST {}", proj.join(FORGE_REL).join("rebuild_prop").join("rebuild").join("parts").join("manifest.json").display());
    let _ = POLISH_SCRIPT;
}

fn tiny_corner_sheet() -> Vec<u8> {
    let (w, h) = (64u32, 64u32);
    let mut px = vec![[30u8, 30, 240, 255]; (w * h) as usize];
    for y in 0..8u32 {
        for x in 0..8u32 {
            px[(y * w + x) as usize] = [240, 30, 30, 255];
        }
    }
    encode_rgba(w, h, &px)
}

#[test]
fn blender_rejects_a_tiny_region_with_a_regeneration_prompt() {
    let Some(_blender) = blender_bin() else { return };
    let dir = scratch("blender-reject");
    let proj = project(&dir);
    let sheet_rel = format!("{FORGE_REL}/rebuild_tiny/sheet.png");
    write(&proj.join(&sheet_rel), &tiny_corner_sheet());
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "rebuild_tiny", "mode": "prop_tool_sheet", "subject": "original two-block prop" }),
        &proj,
    ).expect("sheet");
    let out = handle_forge_action(
        &mut mgr,
        "rebuild",
        &json!({
            "asset": "rebuild_tiny",
            "sheet_path": sheet_rel,
            "mode": "prop",
            "grid": 8,
            "palette": { "blue": "#0000FF", "red": "#FF0000" },
            "original": true
        }),
        &proj,
    ).unwrap_or_else(|e| panic!("forge/rebuild tiny failed: {e}"));
    assert_eq!(out["ok"], true);
    let rejected = out["needs_individual_regeneration"].as_array().unwrap();
    assert_eq!(rejected.len(), 1, "one tiny red cell must be rejected: {out}");
    assert!(rejected[0]["reason"].as_str().unwrap().contains("visually tiny"));
    let prompt = rejected[0]["hero_prompt"].as_str().unwrap();
    assert!(prompt.contains("eye-level") && prompt.contains("#FF0000"));
    assert!(prompt.contains("authored twist") || rejected[0]["twist"].is_null());
    let parts = out["manifest"]["parts"].as_array().unwrap();
    assert_eq!(parts.len(), 2, "blue L-shape becomes two beveled solids: {out}");
    assert!(parts.iter().all(|p| p["name"].as_str().unwrap().starts_with("blue_")));
    eprintln!("REBUILD_REJECTION {} {}", rejected[0]["name"], prompt);
}

#[test]
fn blender_keeps_a_named_reference_untouched() {
    let Some(_blender) = blender_bin() else { return };
    let dir = scratch("blender-named");
    let proj = project(&dir);
    let sheet_rel = format!("{FORGE_REL}/rebuild_named/sheet.png");
    write(&proj.join(&sheet_rel), &two_colour_sheet());
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "rebuild_named", "mode": "character_sheet", "subject": "Luffy" }),
        &proj,
    ).expect("sheet");
    let out = handle_forge_action(
        &mut mgr,
        "rebuild",
        &json!({
            "asset": "rebuild_named",
            "sheet_path": sheet_rel,
            "mode": "prop",
            "grid": 8,
            "palette": { "blue": "#0000FF", "red": "#FF0000" },
            "original": true,
            "named_reference": true
        }),
        &proj,
    ).unwrap_or_else(|e| panic!("forge/rebuild named failed: {e}"));
    assert_eq!(out["ok"], true);
    assert_eq!(out["twist_allowed"], false, "named IP never takes a twist");
    assert_eq!(out["named_reference"], true);
    assert_eq!(out["manifest"]["twist_allowed"], false);
    assert_eq!(out["manifest"]["twist"], Value::Null);
    for part in out["manifest"]["parts"].as_array().unwrap() {
        assert_eq!(part["twist"], Value::Null, "no twist geometry on a named reference: {part}");
    }
    eprintln!("REBUILD_NAMED_OK {}", out["manifest"]["parts"]);
}

#[test]
fn blender_rebuilds_a_terrain_as_one_closed_solid() {
    let Some(_blender) = blender_bin() else { return };
    let dir = scratch("blender-terrain");
    let proj = project(&dir);
    let sheet_rel = format!("{FORGE_REL}/rebuild_terrain/sheet.png");
    write(&proj.join(&sheet_rel), &gradient_sheet());
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(
        &mut mgr,
        "sheet",
        &json!({ "asset": "rebuild_terrain", "mode": "prop_tool_sheet", "subject": "original terrain" }),
        &proj,
    ).expect("sheet");
    let out = handle_forge_action(
        &mut mgr,
        "rebuild",
        &json!({
            "asset": "rebuild_terrain",
            "sheet_path": sheet_rel,
            "mode": "terrain",
            "grid": 8,
            "palette": { "stone": "#808080" },
            "target_span": 2.0
        }),
        &proj,
    ).unwrap_or_else(|e| panic!("forge/rebuild terrain failed: {e}"));
    assert_eq!(out["ok"], true);
    assert_eq!(out["mode"], "terrain");
    assert_eq!(out["twist_allowed"], false, "unmarked assets get no twist: {out}");
    let parts = out["manifest"]["parts"].as_array().unwrap();
    assert_eq!(parts.len(), 1);
    let part = &parts[0];
    assert_eq!(part["name"], "terrain");
    assert_eq!(part["twist"], Value::Null);
    let expected = terrain_mesh_stats(8).total_triangles;
    assert_eq!(part["triangle_count"].as_u64().unwrap() as usize, expected);
    let path = proj.join(FORGE_REL).join("rebuild_terrain").join("rebuild").join("parts").join("terrain.glb");
    let info = glb_info(&path);
    assert_eq!(info.triangles, expected, "GLB must contain the closed solid");
    assert!(info.min_y.abs() < 1e-4, "closed bottom sits at Y=0: {}", info.min_y);
    assert!(info.max_y > 0.01, "heightmap must rise above the bottom: {}", info.max_y);
    assert_eq!(hash_file(&path), part["sha256"].as_str().unwrap());
    eprintln!("REBUILT_TERRAIN {} triangles={} minY={} maxY={}", path.display(), info.triangles, info.min_y, info.max_y);
}
