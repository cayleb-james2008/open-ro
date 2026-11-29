//! OpenRO v1.42.0 — blueprint-to-Blender assembly gates.
//!
//! Evidence-first checks for: SOTA-neural default backend, explicit opt-in for
//! the retired CPU TripoSR / naive mosaic extruder and blueprint blockout boxes,
//! named-meme fidelity locks,
//! sheet-region UV extraction, strict little-endian BIN\0 GLB validation with
//! embedded textures, and the two new forge actions.

use openro_rs::asset_forge::{
    blueprint_builder_args, default_backend, enforce_fidelity_lock, handle_forge_action,
    is_blockout_only_builder, is_experimental_backend, named_meme_lock, resolve_build_backend,
    sheet_region_uv, sheet_uv_regions, validate_embedded_texture_glb, ForgeManager, ForgeStage,
    CHARACTER_BLUEPRINT_BLENDER_MODE, DEFAULT_APPROVABLE_BUILDER, DEFAULT_BLENDER, DEFAULT_BUILDER,
    FORGE_REL, PROP_BLUEPRINT_BLENDER_MODE,
};
use openro_rs::config::scratch_root;
use openro_rs::png_io::encode_rgba;
use serde_json::json;
use std::path::{Path, PathBuf};

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root.join("v142-forge-blueprint").join(label);
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn write(path: &Path, bytes: &[u8]) {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).expect("parent");
    }
    std::fs::write(path, bytes).expect("write fixture");
}

// 1. Default backend is SOTA neural; blueprint/sticker boxes are opt-in blockouts.

#[test]
fn default_backend_is_sota3d_neural_and_legacy_builders_require_opt_in() {
    assert_eq!(default_backend(), DEFAULT_APPROVABLE_BUILDER);
    assert_eq!(default_backend(), "sota3d_neural");
    assert!(
        is_blockout_only_builder(DEFAULT_BUILDER),
        "blueprint_blender must be experimental_blockout_only, never default"
    );
    assert!(!is_blockout_only_builder(default_backend()));
    assert_eq!(CHARACTER_BLUEPRINT_BLENDER_MODE, "character_blueprint_blender");
    assert_eq!(PROP_BLUEPRINT_BLENDER_MODE, "prop_blueprint_blender");

    // Planted bug: the old v1.41 defaults must be rejected, not silently used.
    let old_tripo_default = "local_tripo_sr"; // former forge/mesh default
    let old_mosaic_default = "mosaic_rebuild"; // former forge/rebuild path
    assert!(is_experimental_backend(old_tripo_default));
    assert!(is_experimental_backend(old_mosaic_default));
    assert!(
        resolve_build_backend(old_tripo_default, &json!({})).is_err(),
        "CPU TripoSR must not be usable without an explicit experimental flag"
    );
    assert!(
        resolve_build_backend(old_mosaic_default, &json!({})).is_err(),
        "naive mosaic extrusion must not be usable without an explicit experimental flag"
    );
    // Explicit opt-in still works — we retire defaults, not the code paths.
    assert_eq!(
        resolve_build_backend(old_tripo_default, &json!({ "experimental": true })).unwrap(),
        old_tripo_default
    );
    assert!(
        resolve_build_backend(DEFAULT_BUILDER, &json!({})).is_err(),
        "sticker-on-box blueprint builder must require explicit experimental opt-in"
    );
    assert_eq!(
        resolve_build_backend(DEFAULT_BUILDER, &json!({ "experimental": true })).unwrap(),
        "blueprint_blender"
    );
}

// 2. Named-meme fidelity lock.

#[test]
fn named_memes_are_fidelity_locked_with_signature_features() {
    for name in [
        "giga_chad",
        "pepe",
        "jupiter",
        "are_ya_winning_son",
        "stonks_kiosk",
        "meme_pack_arch",
    ] {
        let lock = named_meme_lock(name)
            .unwrap_or_else(|| panic!("{name} must have a fidelity lock"));
        let sig = lock["signature"].as_array().expect("signature array");
        assert!(sig.len() >= 3, "{name} needs >=3 signature features");
        assert!(sig.iter().all(|v| v.as_str().is_some()));
    }
    assert!(named_meme_lock("generic_hero").is_none());
}

#[test]
fn fidelity_lock_rejects_missing_renamed_or_twisted_memes() {
    let lock = named_meme_lock("pepe").unwrap();
    let signature = lock["signature"].clone();
    let ok = json!({
        "meme": "pepe",
        "signature": signature,
        "twist_allowed": false,
    });
    assert!(enforce_fidelity_lock("pepe", &ok).is_ok());

    // Planted bug 1: drop a signature feature (bulbous eyes).
    let mut missing = ok.clone();
    missing["signature"] = json!(["frog_green", "wide_mouth", "hoodie"]);
    assert!(enforce_fidelity_lock("pepe", &missing).is_err());

    // Planted bug 2: rename the meme inside the blueprint.
    let mut renamed = ok.clone();
    renamed["meme"] = json!("pepe_but_different");
    assert!(enforce_fidelity_lock("pepe", &renamed).is_err());

    // Planted bug 3: allow an original twist on a named reference.
    let mut twisted = ok.clone();
    twisted["twist_allowed"] = json!(true);
    assert!(enforce_fidelity_lock("pepe", &twisted).is_err());
}

// 3. Sheet-region UV extraction.

#[test]
fn sheet_uv_regions_cover_front_side_back_without_overlap() {
    let regions = sheet_uv_regions(768, 256);
    let front = regions["front"]["normalised"].as_array().unwrap();
    let side = regions["side"]["normalised"].as_array().unwrap();
    let back = regions["back"]["normalised"].as_array().unwrap();
    assert_eq!(front[0].as_f64().unwrap(), 0.0);
    assert!((front[2].as_f64().unwrap() - 1.0 / 3.0).abs() < 1e-9);
    assert!((side[0].as_f64().unwrap() - 1.0 / 3.0).abs() < 1e-9);
    assert!((back[0].as_f64().unwrap() - 2.0 / 3.0).abs() < 1e-9);
    assert_eq!(back[2].as_f64().unwrap(), 1.0);
    for view in ["front", "side", "back"] {
        let r = sheet_region_uv(768, 256, view, "head").expect("region");
        let atlas = r["atlas"].as_array().expect("atlas rect");
        assert!(atlas[0].as_f64().unwrap() >= 0.0 && atlas[2].as_f64().unwrap() <= 1.0);
        assert!(atlas[1].as_f64().unwrap() < atlas[3].as_f64().unwrap());
    }
    assert!(sheet_region_uv(768, 256, "under", "head").is_err());
}

// 4. Strict GLB validation (little-endian lengths, BIN\0 chunk, embedded tex).

fn glb_bytes(bin_type: &[u8; 4], big_endian_lengths: bool) -> Vec<u8> {
    let json = json!({
        "asset": { "version": "2.0" },
        "buffers": [{ "byteLength": 4 }],
        "bufferViews": [
            { "buffer": 0, "byteOffset": 0, "byteLength": 4 },
            { "buffer": 0, "byteOffset": 0, "byteLength": 4 }
        ],
        "images": [{ "bufferView": 1, "mimeType": "image/png" }],
        "textures": [{ "source": 0, "sampler": 0 }],
        "samplers": [{ "magFilter": 9728, "minFilter": 9728 }],
        "materials": [{ "pbrMetallicRoughness": { "baseColorTexture": { "index": 0 } } }],
        "meshes": [{ "primitives": [{
            "attributes": { "POSITION": 0, "TEXCOORD_0": 1 },
            "material": 0
        }] }],
        "accessors": [
            { "bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3",
              "min": [0.0, 0.0, 0.0], "max": [1.0, 1.0, 1.0] },
            { "bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC2" }
        ],
    });
    let text = serde_json::to_vec(&json).unwrap();
    let pad = (4 - text.len() % 4) % 4;
    let mut json_chunk = text;
    json_chunk.extend(std::iter::repeat_n(b' ', pad));
    let bin_chunk = vec![0u8; 4];
    let total = 12 + 8 + json_chunk.len() + 8 + bin_chunk.len();
    let enc = |n: usize, big: bool| -> [u8; 4] {
        let v = n as u32;
        if big { v.to_be_bytes() } else { v.to_le_bytes() }
    };
    let mut out = Vec::new();
    out.extend_from_slice(b"glTF");
    out.extend_from_slice(&[2, 0, 0, 0]);
    out.extend_from_slice(&enc(total, big_endian_lengths));
    out.extend_from_slice(&enc(json_chunk.len(), big_endian_lengths));
    out.extend_from_slice(b"JSON");
    out.extend_from_slice(&json_chunk);
    out.extend_from_slice(&enc(bin_chunk.len(), big_endian_lengths));
    out.extend_from_slice(bin_type);
    out.extend_from_slice(&bin_chunk);
    out
}

#[test]
fn embedded_texture_glb_parser_is_strict_about_le_and_bin_null() {
    let dir = scratch("glb-parse");
    let good = dir.join("good.glb");
    write(&good, &glb_bytes(b"BIN\0", false));
    let report = validate_embedded_texture_glb(&good).expect("valid GLB");
    assert_eq!(report["meshes"].as_u64().unwrap(), 1);
    assert_eq!(report["embedded_images"].as_u64().unwrap(), 1);
    assert_eq!(report["uv_primitives"].as_u64().unwrap(), 1);
    assert_eq!(report["ground_y"].as_f64().unwrap(), 0.0);

    // Planted bug A: big-endian chunk lengths must not be mistaken for valid.
    let be = dir.join("big-endian.glb");
    write(&be, &glb_bytes(b"BIN\0", true));
    assert!(validate_embedded_texture_glb(&be).is_err());

    // Planted bug B: "BIN" / "BIN " chunk type is not a glTF BIN chunk.
    for bad in [b"BIN ".as_slice(), b"BINX".as_slice()] {
        let p = dir.join(format!("bad-{}.glb", bad[3] as char));
        write(&p, &glb_bytes(bad.try_into().unwrap(), false));
        let err = validate_embedded_texture_glb(&p).unwrap_err();
        assert!(err.contains("BIN") && err.contains("0"), "{err}");
    }
}

#[test]
fn real_blender_glb_passes_embedded_texture_and_visual_gates_if_supplied() {
    let Ok(raw) = std::env::var("OPENRO_V142_GLB") else {
        eprintln!("SKIP: set OPENRO_V142_GLB to a built assembled.glb to run the real-asset gate");
        return;
    };
    let path = PathBuf::from(raw);
    assert!(path.is_file(), "missing GLB: {}", path.display());
    let report = validate_embedded_texture_glb(&path).expect("assembled GLB parses");
    assert!(report["meshes"].as_u64().unwrap() >= 6, "multi-part: {report}");
    assert!(report["embedded_images"].as_u64().unwrap() >= 1, "embedded diffuse atlas");
    assert!(report["uv_primitives"].as_u64().unwrap() >= 1, "UV-projected textures");

    // Single-primitive proxy is the safe input to the existing GLB gate.
    let proxy = path.parent().unwrap().join("audit-proxy.glb");
    assert!(proxy.is_file(), "missing audit proxy");
    let dna = openro_rs::taste::load_or_baseline(&scratch("dna"), "v142-hero").model3d;
    let (metrics, _ok, defects) = openro_rs::asset_forge::audit_geometry(&proxy, &dna)
        .expect("audit geometry");
    let blocks = defects.iter().filter(|d| {
        d["rule_id"] == "MOD.SILHOUETTE" && d["severity"] == "block"
    }).count();
    let bevel_warns = defects.iter().filter(|d| {
        d["rule_id"] == "MOD.BEVEL"
    }).count();
    assert_eq!(blocks, 0, "MOD.SILHOUETTE blocks: {defects:?}; metrics={metrics}");
    assert_eq!(bevel_warns, 0, "MOD.BEVEL warnings: {defects:?}");
}

// 5. Invocation + action wiring.

#[test]
fn blueprint_builder_args_are_explicit_and_hermetic() {
    let args = blueprint_builder_args(
        Path::new("/p/sheet.png"),
        Path::new("/p/out"),
        Path::new("/p/blueprint.json"),
        "prop",
        Some("stonks_kiosk"),
        "stonks",
        256,
        &[0, 45, 90, 135, 180, 225, 270, 315],
    );
    assert!(args.iter().any(|a| a == "--assemble-blueprint"));
    assert!(args.iter().any(|a| a == "--mode"));
    assert!(args.iter().any(|a| a == "prop"));
    assert!(args.iter().any(|a| a == "stonks_kiosk"));
    assert!(args.iter().any(|a| a.ends_with("blueprint.json")));
    assert!(args.iter().any(|a| a == "0,45,90,135,180,225,270,315"));
}

#[test]
fn both_blueprint_blender_actions_are_wired_and_sota3d_is_the_default() {
    let dir = scratch("actions");
    let project = dir.join("project");
    std::fs::create_dir_all(&project).unwrap();
    for mode in [CHARACTER_BLUEPRINT_BLENDER_MODE, PROP_BLUEPRINT_BLENDER_MODE] {
        let mut mgr = ForgeManager::new();
        let body = json!({ "asset": "hero", "sheet_path": "does/not/exist.png" });
        // status creates the session without changing stage; then stage it.
        let _ = handle_forge_action(&mut mgr, "status", &body, &project).unwrap();
        mgr.session_mut("hero").unwrap().stage = ForgeStage::Sheet;
        let err = handle_forge_action(&mut mgr, mode, &body, &project).unwrap_err();
        assert!(
            !err.contains("unknown forge action"),
            "{mode} must be wired: {err}"
        );
        assert!(err.contains("sheet") || err.contains("missing"), "{err}");
    }
    assert_eq!(default_backend(), "sota3d_neural");
    assert!(
        is_blockout_only_builder("blueprint_blender"),
        "blueprint boxes are diagnostics only, never the default"
    );
}

#[test]
fn character_blueprint_blender_action_builds_gates_and_writes_turntable() {
    if !Path::new(DEFAULT_BLENDER).is_file() {
        eprintln!("SKIP: Blender not installed at {DEFAULT_BLENDER}");
        return;
    }
    let dir = scratch("action-e2e");
    let project = dir.join("project");
    std::fs::create_dir_all(&project).unwrap();
    let (w, h) = (768u32, 256u32);
    let mut px = vec![[128u8, 128, 128, 255]; (w * h) as usize];
    for y in 0..h {
        for x in 0..w {
            let rgb = if x < 256 { [222, 46, 58, 255] }
                      else if x < 512 { [36, 160, 214, 255] }
                      else { [248, 196, 44, 255] };
            px[(y * w + x) as usize] = rgb;
        }
    }
    let rel = format!("{FORGE_REL}/hero/sheet.png");
    let abs = project.join(&rel);
    std::fs::create_dir_all(abs.parent().unwrap()).unwrap();
    std::fs::write(&abs, encode_rgba(w, h, &px)).unwrap();
    let body = json!({
        "asset": "hero",
        "sheet_path": rel,
        "meme": "giga_chad",
        "resolution": 128,
        "angles": [0, 45, 90, 135, 180, 225, 270, 315],
    });
    let mut mgr = ForgeManager::new();
    let _ = handle_forge_action(&mut mgr, "status", &body, &project).unwrap();
    mgr.session_mut("hero").unwrap().stage = ForgeStage::Sheet;
    let resp = handle_forge_action(&mut mgr, CHARACTER_BLUEPRINT_BLENDER_MODE, &body, &project)
        .unwrap();
    assert_eq!(resp["ok"], json!(true), "{resp}");
    assert_eq!(resp["builder"], json!("blueprint_blender"));
    assert_eq!(resp["qc"]["passed"], json!(true), "{resp}");
    let mesh = project.join(resp["mesh"].as_str().unwrap());
    assert!(mesh.is_file());
    let report = validate_embedded_texture_glb(&mesh).expect("embedded-texture GLB");
    assert!(report["meshes"].as_u64().unwrap() >= 6, "{report}");
    let contact = project.join(resp["contact_sheet"].as_str().unwrap());
    assert!(contact.is_file(), "turntable contact sheet missing");
    let qc_resp = handle_forge_action(&mut mgr, "qc", &body, &project).unwrap();
    assert_eq!(qc_resp["qc"]["passed"], json!(true), "{qc_resp}");
    let defects = qc_resp["qc"]["defects"].as_array().unwrap();
    assert_eq!(defects.iter().filter(|d| d["rule_id"] == "MOD.SILHOUETTE" && d["severity"] == "block").count(), 0);
    assert_eq!(defects.iter().filter(|d| d["rule_id"] == "MOD.BEVEL").count(), 0);
}

#[test]
fn prop_blueprint_blender_action_builds_named_props() {
    if !Path::new(DEFAULT_BLENDER).is_file() {
        eprintln!("SKIP: Blender not installed at {DEFAULT_BLENDER}");
        return;
    }
    for meme in ["stonks_kiosk", "meme_pack_arch"] {
        let dir = scratch(&format!("prop-{meme}"));
        let project = dir.join("project");
        std::fs::create_dir_all(&project).unwrap();
        let (w, h) = (768u32, 256u32);
        let mut px = vec![[128u8, 128, 128, 255]; (w * h) as usize];
        for y in 0..h {
            for x in 0..w {
                px[(y * w + x) as usize] = if x < 256 { [222, 46, 58, 255] }
                    else if x < 512 { [36, 160, 214, 255] } else { [248, 196, 44, 255] };
            }
        }
        let rel = format!("{FORGE_REL}/prop/sheet.png");
        let abs = project.join(&rel);
        std::fs::create_dir_all(abs.parent().unwrap()).unwrap();
        std::fs::write(&abs, encode_rgba(w, h, &px)).unwrap();
        let body = json!({
            "asset": "prop", "sheet_path": rel, "meme": meme,
            "resolution": 96, "angles": [0, 45, 90, 135, 180, 225, 270, 315],
        });
        let mut mgr = ForgeManager::new();
        let _ = handle_forge_action(&mut mgr, "status", &body, &project).unwrap();
        mgr.session_mut("prop").unwrap().stage = ForgeStage::Sheet;
        let resp = handle_forge_action(&mut mgr, PROP_BLUEPRINT_BLENDER_MODE, &body, &project)
            .unwrap_or_else(|e| panic!("{meme} prop build failed: {e}"));
        assert_eq!(resp["qc"]["passed"], json!(true), "{meme}: {resp}");
        let mesh = project.join(resp["mesh"].as_str().unwrap());
        let report = validate_embedded_texture_glb(&mesh).expect("prop GLB");
        assert!(report["meshes"].as_u64().unwrap() >= 6, "{meme}: {report}");
        assert!(project.join(resp["contact_sheet"].as_str().unwrap()).is_file());
    }
}
