#![recursion_limit = "512"]

//! OpenRO v1.47 — evidence tests for approach 2:
//! (a) DNA-driven skeletons contain zero literal colours/sizes/fonts,
//! (b) familiarity + novelty move when a signature move is removed,
//! (c) canonical DNA and existing screens are untouched,
//! (d/e) native QC flags >10k tris and metallic > 0,
//! (f) planted-bug negatives are detected,
//! (g) native QC never sets the parity gate result.

use openro_rs::server::{asset_forge_native_qc as native_qc, dna_generator as dna};
use openro_rs::taste::{write_dna, TasteDna};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::path::PathBuf;

const PARITY_SHA256: &str = "2306b3d06c587c865e2e38a54b518b30b938026e58c9501d3abf276a43311cd5";

fn scratch(label: &str) -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v147-dna-qc-tests").join(label);
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

/// Token fixture aligned with TasteDna::baseline role values.
fn canonical_tokens() -> Value {
    json!({
        "meta": { "font": "GothamBold" },
        "color.surface": "#171B24",
        "color.surface_alt": "#222836",
        "color.ink": "#F7F8FA",
        "color.ink_muted": "#A8B0C0",
        "color.accent": "#FFC24A",
        "color.danger": "#FF6B57",
        "color.depth": "#08080A",
        "color.header.inventory": ["#C7FF00", "#28CC00"],
        "color.rarity.legendary": "#FFC24A",
        "color.money": "#58F703",
        "color.button.cash": ["#66E702", "#99F301"],
        "radius.pill": 999,
        "radius.card": 10,
        "radius.panel": 16,
        "depth.button_px": 6.0,
        "depth.offset_y": 6.0,
        "stroke.ui_ring_px": 4.0,
        "dock.left.icon_px": 44,
        "dock.left.icon_overhang_px": 12,
        "dock.left.tile.w": 168,
        "dock.left.tile.h": 52,
        "dock.left.text_px": 24,
        "dock.right.badge_px": 26,
        "gradient.rotation_deg": 0,
        "pack.income_pop_px": 40,
        "layout.center_x": 0.5,
        "layout.center_y": 0.5,
        "layout.header_y": 0.2,
        "layout.dock_x": 0.1,
        "layout.dock_y": 0.8,
        "layout.left_edge": 0.02,
        "layout.right_edge": 0.98,
        "layout.top_edge": 0.02,
        "layout.income_y": 0.9,
        "ui.display_order": 10,
        "text.display_px": 44,
        "text.heading_px": 30,
        "text.body_px": 20,
        "text.caption_px": 16,
        "text.min_body_px": 16,
        "modal.w": 980,
        "modal.h": 620,
        "modal.header.h": 56,
        "modal.body_padding_px": 16,
        "modal.tag.h": 22,
        "modal.card.w": 160,
        "copy.inventory.1": "INVENTORY",
        "copy.inventory.2": "ITEMS",
        "copy.shop.restock.2": "Restocks every 10 min",
        "copy.pack.reveal.1": "UNCOMMON",
        "copy.pack.reveal.4": "+$51,5k",
        "copy.dock.left.1": "SHOP",
        "copy.shop.stock.1": "3/3 IN STOCK"
    })
}

fn generate(screen: &str, disabled: &[&str], tokens: &Value) -> Value {
    let dna = TasteDna::baseline("v147-demo");
    let disabled: Vec<String> = disabled.iter().map(|s| s.to_string()).collect();
    dna::generate(&dna::GenerateArgs {
        dna: &dna,
        tokens,
        screen,
        disabled_moves: &disabled,
        tokens_hash: "test-token-hash",
    })
    .expect("generator must accept a taxonomy screen")
}

fn luau(result: &Value) -> &str {
    result.get("luau").and_then(Value::as_str).unwrap()
}

fn score(result: &Value, key: &str) -> f64 {
    result.get(key).and_then(Value::as_f64).unwrap()
}

// ---------------------------------------------------------------------------
// Minimal GLB fixture builder (JSON + BIN chunks, no external crates).
// ---------------------------------------------------------------------------

#[derive(Clone)]
struct MeshFixture {
    indices: Vec<u16>,
    vertices: usize,
    uvs: Option<Vec<f32>>,
    metallic: f64,
    roughness: f64,
}

fn pad4(mut bytes: Vec<u8>, pad: u8) -> Vec<u8> {
    while bytes.len() % 4 != 0 { bytes.push(pad); }
    bytes
}

fn encode_glb(fx: &MeshFixture) -> Vec<u8> {
    let idx_bytes = pad4(fx.indices.iter().flat_map(|i| i.to_le_bytes()).collect(), 0);
    let positions: Vec<f32> = (0..fx.vertices).flat_map(|i| [i as f32, 0.0, 0.0]).collect();
    let pos_bytes: Vec<u8> = positions.iter().flat_map(|f| f.to_le_bytes()).collect();
    let mut bin = Vec::new();
    bin.extend_from_slice(&idx_bytes);
    let pos_offset = bin.len();
    bin.extend_from_slice(&pos_bytes);
    let uv_offset = bin.len();
    if let Some(uvs) = &fx.uvs {
        for f in uvs { bin.extend_from_slice(&f.to_le_bytes()); }
        bin = pad4(bin, 0);
    }
    let mut attributes = json!({ "POSITION": 1 });
    let mut accessors = vec![
        json!({ "bufferView": 0, "componentType": 5123, "count": fx.indices.len(), "type": "SCALAR" }),
        json!({ "bufferView": 1, "componentType": 5126, "count": fx.vertices, "type": "VEC3" }),
    ];
    let mut views = vec![
        json!({ "buffer": 0, "byteOffset": 0, "byteLength": idx_bytes.len() }),
        json!({ "buffer": 0, "byteOffset": pos_offset, "byteLength": pos_bytes.len() }),
    ];
    if fx.uvs.is_some() {
        attributes["TEXCOORD_0"] = json!(2);
        accessors.push(json!({ "bufferView": 2, "componentType": 5126, "count": fx.vertices, "type": "VEC2" }));
        views.push(json!({ "buffer": 0, "byteOffset": uv_offset, "byteLength": fx.uvs.as_ref().unwrap().len() * 4 }));
    }
    let doc = json!({
        "asset": { "version": "2.0" },
        "buffers": [{ "byteLength": bin.len() }],
        "bufferViews": views,
        "accessors": accessors,
        "materials": [{
            "name": "fixture",
            "pbrMetallicRoughness": {
                "metallicFactor": fx.metallic,
                "roughnessFactor": fx.roughness,
                "baseColorFactor": [1.0, 1.0, 1.0, 1.0]
            }
        }],
        "meshes": [{
            "name": "fixture-mesh",
            "primitives": [{ "attributes": attributes, "indices": 0, "material": 0, "mode": 4 }]
        }]
    });
    let json_bytes = pad4(serde_json::to_vec(&doc).unwrap(), b' ');
    let mut out = Vec::new();
    out.extend_from_slice(&0x4654_6c67u32.to_le_bytes());
    out.extend_from_slice(&2u32.to_le_bytes());
    out.extend_from_slice(&((12 + 8 + json_bytes.len() + 8 + bin.len()) as u32).to_le_bytes());
    out.extend_from_slice(&(json_bytes.len() as u32).to_le_bytes());
    out.extend_from_slice(&(0x4e4f_534au32).to_le_bytes());
    out.extend_from_slice(&json_bytes);
    out.extend_from_slice(&(bin.len() as u32).to_le_bytes());
    out.extend_from_slice(&(0x004e_4942u32).to_le_bytes());
    out.extend_from_slice(&bin);
    out
}

fn write_mesh(dir: &PathBuf, name: &str, fx: &MeshFixture) -> PathBuf {
    let path = dir.join(name);
    std::fs::write(&path, encode_glb(fx)).unwrap();
    path
}

fn dna_for_qc() -> TasteDna {
    TasteDna::baseline("qc-demo")
}

#[test]
fn skeleton_has_zero_literal_colours_and_no_non_uikit_construction() {
    let tokens = canonical_tokens();
    for screen in dna::SCREEN_TAXONOMY {
        let out = generate(screen, &[], &tokens);
        assert!(dna::literal_hits(luau(&out)).is_empty(), "{screen}: {:?}", dna::literal_hits(luau(&out)));
        assert!(dna::non_uikit_instance_hits(luau(&out)).is_empty(), "{screen}");
        assert_eq!(out.get("applied").and_then(Value::as_bool), Some(false));
        assert_eq!(out.get("requires_owner_approval").and_then(Value::as_bool), Some(true));
        for m in dna::SIGNATURE_MOVES {
            assert!(luau(&out).contains(&format!("v147-signature: {m}")), "{screen} missing {m}");
        }
    }
    assert_eq!(score(&generate("hud", &[], &tokens), "novelty"), 1.0);
    let sample = generate("hud", &[], &tokens);
    assert!(
        score(&sample, "familiarity") > 0.95,
        "familiarity={} components={}",
        score(&sample, "familiarity"),
        sample["familiarity_detail"]["component_scores"]
    );
}

#[test]
fn signature_move_removal_changes_familiarity_and_novelty() {
    let tokens = canonical_tokens();
    let full = generate("modal", &[], &tokens);
    for m in dna::SIGNATURE_MOVES {
        let reduced = generate("modal", &[m], &tokens);
        assert!(
            score(&reduced, "novelty") < score(&full, "novelty"),
            "novelty did not drop when {m} was removed"
        );
        assert!(
            score(&reduced, "familiarity") < score(&full, "familiarity"),
            "familiarity did not drop when {m} was removed: {} vs {}",
            score(&reduced, "familiarity"), score(&full, "familiarity")
        );
        assert!(reduced["novelty_detail"]["missing"].as_array().unwrap()
            .iter().any(|v| v.as_str() == Some(m)));
    }
    let fw = &full["weights"]["familiarity"];
    assert_eq!(fw["palette"].as_f64().unwrap(), 0.45);
    assert_eq!(fw["shape"].as_f64().unwrap(), 0.30);
    assert_eq!(fw["typography"].as_f64().unwrap(), 0.25);
    let nw = &full["weights"]["novelty"];
    for m in dna::SIGNATURE_MOVES {
        assert_eq!(nw[m].as_f64().unwrap(), 0.20);
    }
}

#[test]
fn canonical_dna_is_not_modified_and_existing_screens_are_preserved() {
    let dir = scratch("route");
    let dna = TasteDna::baseline("v147-route");
    write_dna(&dir, &dna).unwrap();
    let dna_bytes_before = std::fs::read(dir.join("taste.dna.json")).unwrap();
    std::fs::create_dir_all(dir.join("src/client")).unwrap();
    std::fs::write(dir.join("src/client/Hud.luau"), "-- owner screen\nreturn nil\n").unwrap();
    let tokens = canonical_tokens().to_string();
    std::fs::write(dir.join("tokens.json"), format!("{tokens}\n")).unwrap();
    let body = json!({ "screen": "hud" });
    let out = dna::generate_route(&dir, "v147-route", &body);
    assert_eq!(out["ok"], json!(true), "{out}");
    assert_eq!(out["applied"], json!(false));
    assert_eq!(out["existing_screen_preserved"], json!(true));
    let proposal = dir.join("ops/ui/proposed/hud.luau");
    assert!(proposal.is_file());
    assert_eq!(dna_bytes_before, std::fs::read(dir.join("taste.dna.json")).unwrap());
    assert_eq!(
        std::fs::read_to_string(dir.join("src/client/Hud.luau")).unwrap(),
        "-- owner screen\nreturn nil\n"
    );
    let status = dna::status_route(&dir, "v147-route");
    assert_eq!(status["applied_by_status_route"], json!(false));
    assert!(status["proposals"].as_array().unwrap().iter().any(|p| p.as_str() == Some("ops/ui/proposed/hud.luau")));
}

#[test]
fn native_qc_flags_over_budget_triangles() {
    let dir = scratch("tris");
    let tris = 10_001usize;
    let mut indices = Vec::with_capacity(tris * 3);
    for i in 0..tris {
        let base = (i % 1024) as u16;
        indices.extend_from_slice(&[base, base.wrapping_add(1), base.wrapping_add(2)]);
    }
    let fx = MeshFixture { indices, vertices: 1026, uvs: None, metallic: 0.0, roughness: 0.5 };
    let path = write_mesh(&dir, "over.glb", &fx);
    let out = native_qc::diagnose(&path, &dna_for_qc().model3d, None).unwrap();
    assert_eq!(out["passed"], json!(false));
    assert_eq!(out["evidence"]["triangles"]["count"].as_u64().unwrap(), tris as u64);
    assert_eq!(out["evidence"]["triangles"]["budget"].as_u64().unwrap(), 10_000);
    assert!(out["reasons"].as_array().unwrap().iter().any(|r| r.as_str().unwrap().contains("budget exceeded")));
    assert!(out["reason_codes"].as_array().unwrap().iter().any(|r| r.as_str() == Some("TRIANGLE_BUDGET_EXCEEDED")));
}

#[test]
fn native_qc_flags_metallic_above_zero() {
    let dir = scratch("metal");
    let fx = MeshFixture {
        indices: vec![0, 1, 2],
        vertices: 3,
        uvs: None,
        metallic: 0.5,
        roughness: 0.4,
    };
    let path = write_mesh(&dir, "metal.glb", &fx);
    let out = native_qc::diagnose(&path, &dna_for_qc().model3d, None).unwrap();
    assert_eq!(out["passed"], json!(false));
    assert_eq!(out["evidence"]["materials"]["metallic_over_zero"], json!(true));
    assert!(out["reasons"].as_array().unwrap().iter().any(|r| r.as_str().unwrap().contains("metallic")));
    assert!(out["reason_codes"].as_array().unwrap().iter().any(|r| r.as_str() == Some("METALLIC_ABOVE_ZERO")));
    assert_eq!(out["evidence"]["materials"]["base_color_space"].as_str().unwrap(), "sRGB (glTF 2.0 specification; not re-encoded by this diagnostic)");
}

#[test]
fn planted_bug_negatives_are_caught() {
    // (f1) literal escapes the generator must refuse.
    let planted = "--!strict\nlocal x = Color3.fromHex(\"#FF0000\")\nlocal y = Color3.fromRGB(1,2,3)\nlocal z = Enum.Font.Gotham\nlocal w = 20\n";
    assert!(dna::literal_hits(planted).len() >= 4, "{:?}", dna::literal_hits(planted));
    assert!(dna::non_uikit_instance_hits("local f = Instance.new(\"Frame\")").len() == 1);

    let tokens = canonical_tokens();
    // (f2) unknown taxonomy screen is refused.
    assert!(dna::generate(&dna::GenerateArgs {
        dna: &TasteDna::baseline("x"),
        tokens: &tokens,
        screen: "not-a-screen",
        disabled_moves: &[],
        tokens_hash: "h",
    }).is_err());

    // (f3) a canonical colour that disagrees with DNA lowers familiarity.
    let mut poisoned = tokens.clone();
    poisoned["color.surface"] = json!("#000000");
    assert!(score(&generate("hud", &[], &poisoned), "familiarity")
        < score(&generate("hud", &[], &tokens), "familiarity"));

    // (f4) disabling an unknown move is a no-op, not a silent score change.
    let baseline = generate("hud", &[], &tokens);
    let unknown = generate("hud", &["imaginary_move"], &tokens);
    assert_eq!(score(&baseline, "novelty"), score(&unknown, "novelty"));

    // (f5) proposal conflict never overwrites an owner-edited proposal.
    let dir = scratch("conflict");
    write_dna(&dir, &TasteDna::baseline("v147-conflict")).unwrap();
    std::fs::write(dir.join("tokens.json"), tokens.to_string()).unwrap();
    let first = dna::generate_route(&dir, "v147-conflict", &json!({ "screen": "dock" }));
    assert_eq!(first["ok"], json!(true));
    let proposal = dir.join("ops/ui/proposed/dock.luau");
    let bytes_before = std::fs::read(&proposal).unwrap();
    std::fs::write(&proposal, "-- owner edited\nreturn nil\n").unwrap();
    let again = dna::generate_route(&dir, "v147-conflict", &json!({
        "screen": "dock", "disabled_moves": ["depth_plate"]
    }));
    assert_eq!(again["ok"], json!(false));
    assert_eq!(again["status"], json!(409));
    assert_eq!(std::fs::read(&proposal).unwrap(), b"-- owner edited\nreturn nil\n");
    assert_eq!(bytes_before.len() > 0, true);

    // (f6) path traversal in the QC route is refused.
    let out = native_qc::route(&dir, &dna_for_qc().model3d, &json!({ "glb": "../escape.glb" }));
    assert!(out.is_err());

    // (f7) corrupt GLB magic and missing files are refused, not guessed.
    let bad = dir.join("bad.glb");
    std::fs::write(&bad, b"NOPE0000000000000000").unwrap();
    assert!(native_qc::diagnose(&bad, &dna_for_qc().model3d, None).is_err());
    assert!(native_qc::diagnose(&dir.join("missing.glb"), &dna_for_qc().model3d, None).is_err());

    // (f8) plant an open mesh and overlapping UV islands: both must be flagged.
    let fx = MeshFixture {
        indices: vec![0, 1, 2, 3, 4, 5],
        vertices: 6,
        uvs: Some(vec![
            0.0, 0.0, 0.2, 0.0, 0.0, 0.2,
            0.1, 0.1, 0.3, 0.1, 0.1, 0.3,
        ]),
        metallic: 0.0,
        roughness: 0.5,
    };
    let path = write_mesh(&dir, "open.glb", &fx);
    let out = native_qc::diagnose(&path, &dna_for_qc().model3d, None).unwrap();
    assert_eq!(out["evidence"]["watertight"]["estimate"], json!("open"));
    assert!(out["reason_codes"].as_array().unwrap().iter().any(|r| r.as_str() == Some("NOT_WATERTIGHT")));
    assert_eq!(out["evidence"]["uv"]["island_count"].as_u64().unwrap(), 2);
    assert_eq!(out["evidence"]["uv"]["min_margin_px"].as_f64().unwrap(), 0.0);
    assert!(out["reason_codes"].as_array().unwrap().iter().any(|r| r.as_str() == Some("UV_MARGIN_TOO_SMALL")));
}

#[test]
fn native_qc_never_sets_parity_gate() {
    let dir = scratch("parity");
    let fx = MeshFixture {
        indices: vec![0, 1, 2],
        vertices: 3,
        uvs: None,
        metallic: 0.0,
        roughness: 0.4,
    };
    write_mesh(&dir, "clean.glb", &fx);
    let out = native_qc::route(&dir, &dna_for_qc().model3d, &json!({ "glb": "clean.glb" })).unwrap();
    assert_eq!(out["kind"], json!("diagnostic"));
    assert_eq!(out["gate_kind"], json!("diagnostic_only"));
    assert_eq!(out["does_not_replace_parity_gate"], json!(true));
    assert_eq!(out["writes_parity_result"], json!(false));
    assert_eq!(out["parity_gate"]["result"], Value::Null);
    assert_eq!(out["parity_gate"]["set_by_this_diagnostic"], json!(false));
    assert!(out["parity_gate"]["statement"].as_str().unwrap().contains("does NOT replace parity_gate"));
    assert!(out.as_object().unwrap().keys().all(|k| k != "parity_gate_result"));
    assert!(!dir.join("parity").exists() && !dir.join("ops/parity").exists());

    // The blocking parity script itself is byte-identical to the trusted gate.
    let parity = include_bytes!("../src/bin/asset_forge_parity.py");
    let digest = Sha256::digest(parity).iter().map(|b| format!("{b:02x}")).collect::<String>();
    assert_eq!(digest, PARITY_SHA256, "asset_forge_parity.py was modified");
}
