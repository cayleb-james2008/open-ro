//! OpenRO v1.47 Stage 2 UI: real-size golden proof, explicit-diff tolerance,
//! large labelled cold-review artefact, and fail-closed writes.
//! No live Studio is spawned: mock-bridge and deterministic PNG checks only.

use openro_rs::agent::Agent;
use openro_rs::mcp::McpClient;
use openro_rs::model::ModelClient;
use openro_rs::place::{LocalPlace, PlaceBackend};
use openro_rs::playtest::{
    diff_ui_golden_bytes, parse_ui_golden_kind, parse_ui_golden_profile,
    parse_ui_golden_tolerance, sanitize_ui_golden_name, save_ui_golden_report,
    ui_golden_capture_gate, ui_golden_rel, ui_golden_sha256, verify_studio_ui_golden,
    UI_GOLDEN_ROUTE_ACTION,
};
use openro_rs::png_io::{decode_rgba, encode_rgba};
use openro_rs::projects::ProjectRef;
use openro_rs::server::Shared;
use openro_rs::studio_embed::{
    compose_ui_golden_grid, draw_text_5x7, png_dimensions, stamp_device_png_provenance,
    UiGoldenGridItem,
};
use serde_json::{json, Value};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Arc;

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch(name: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::Relaxed);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v147-ui-golden-tests").join(format!("{name}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

fn project(dir: &PathBuf) -> ProjectRef {
    std::fs::create_dir_all(dir.join("src/shared")).unwrap();
    std::fs::write(
        dir.join("openro.project.json"),
        json!({ "name": "UIGolden", "slug": "ui-golden" }).to_string(),
    )
    .unwrap();
    ProjectRef { id: "ui-golden".to_string(), dir: dir.clone() }
}

fn mock_runtime(dir: &PathBuf) -> (Arc<Shared>, ProjectRef) {
    let data = dir.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let cmd = env!("CARGO_BIN_EXE_mock_studio").to_string();
    let mcp = McpClient::spawn(&cmd).expect("mock studio MCP spawn");
    let mut agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:1/v1".into(), "m".into(), None),
        LocalPlace::open(data.clone(), "UIGolden".into()),
    );
    agent.studio = Some(PlaceBackend::Mcp(mcp));
    let shared = Shared::with_data_dir(Some(agent), "UIGolden".into(), data);
    (shared, project(&dir.join("proj")))
}

fn golden_request(profile: &str) -> Value {
    json!({
        "profile": profile,
        "kind": "screen",
        "name": "main_menu",
        "capture_screenshot": true,
        "settle_ms": 0,
    })
}

/// Deterministic multi-colour frame; every pixel differs from its neighbours,
/// so a planted one-pixel change and any resize are detectable.
fn frame(w: u32, h: u32) -> Vec<u8> {
    let mut px = vec![[0u8, 0, 0, 255]; (w as usize) * (h as usize)];
    for y in 0..h as usize {
        for x in 0..w as usize {
            px[y * w as usize + x] = [
                (x % 251) as u8,
                (y % 239) as u8,
                ((x * 3 + y * 7) % 257) as u8,
                255,
            ];
        }
    }
    encode_rgba(w, h, &px)
}

fn planted_pixel(png: &[u8], w: u32, x: u32, y: u32) -> Vec<u8> {
    let (pw, ph, mut px) = decode_rgba(png).expect("decodable PNG");
    assert_eq!(pw, w);
    let i = (y as usize * pw as usize) + x as usize;
    px[i][0] ^= 0xFF;
    encode_rgba(pw, ph, &px)
}

#[test]
fn v147_golden_requires_readiness_and_clean_play() {
    // Production gate refuses a modal/edit-mode state even when the display
    // and PNG would otherwise be available.
    let modal = json!({ "playing": true, "modal_open": true });
    assert!(openro_rs::playtest::studio_capture_readiness(&modal).is_err());
    // The observed live trap: an "Opening ...rbxlx" modal is NOT a ready frame.
    let opening = json!({ "playing": true, "status": "Opening place-v1.rbxlx" });
    assert!(openro_rs::playtest::studio_capture_readiness(&opening).is_err());
    assert!(!ui_golden_capture_gate(false, true, true));
    assert!(!ui_golden_capture_gate(true, false, true));
    assert!(!ui_golden_capture_gate(true, true, false));
    assert!(ui_golden_capture_gate(true, true, true));

    let dir = scratch("readiness");
    let (shared, proj) = mock_runtime(&dir);
    let res = verify_studio_ui_golden(&shared, &proj, &golden_request("phone_844x390"))
        .expect("mock bridge ui_golden response");
    assert_eq!(res["live_studio_connected"], true, "{res}");
    assert_eq!(res["passed"], false, "mock bridge must not yield a golden PASS: {res}");
    assert_eq!(res["wrote"], false, "a non-genuine capture wrote a golden: {res}");
    assert!(res["errors"].as_array().is_some_and(|a| !a.is_empty()), "{res}");
}

#[test]
fn v147_wrong_profile_kind_and_name_fail_closed() {
    assert_eq!(UI_GOLDEN_ROUTE_ACTION, "ui-golden");
    assert_eq!(parse_ui_golden_profile(Some("desktop_1920x1080")).unwrap(), ("desktop_1920x1080", 1920, 1080));
    assert_eq!(parse_ui_golden_profile(Some("phone_844x390")).unwrap(), ("phone_844x390", 844, 390));
    // 288x192 composite / tablet / arbitrary sizes are NOT golden profiles.
    for bad in ["tablet_1024x768", "composite_288x192", "1920x1080", ""] {
        assert!(parse_ui_golden_profile(Some(bad)).is_err(), "accepted bad profile {bad}");
    }
    assert!(parse_ui_golden_profile(None).is_err(), "missing profile became a default");
    assert!(parse_ui_golden_kind(Some("widget")).is_err());
    assert_eq!(parse_ui_golden_kind(Some("component")).unwrap(), "component");
    for bad in ["../escape", "a/b", "a.b", "", "x".repeat(65).as_str()] {
        assert!(sanitize_ui_golden_name(Some(bad)).is_err(), "accepted bad name {bad}");
    }
    assert_eq!(ui_golden_rel("phone_844x390", "screen", "main_menu"),
        "ops/ui/goldens/phone_844x390/screen-main_menu.png");

    let dir = scratch("wrong-profile");
    let (shared, proj) = mock_runtime(&dir);
    let mut req = golden_request("tablet_1024x768");
    let err = verify_studio_ui_golden(&shared, &proj, &req).unwrap_err();
    assert_eq!(err.0, 400, "{err:?}");
    req["name"] = Value::String("../escape".into());
    assert!(verify_studio_ui_golden(&shared, &proj, &req).is_err());
    assert!(!proj.dir.join("ops/ui/goldens").exists(), "bad profile wrote goldens");
}

#[test]
fn v147_lossless_png_records_sha256_dimensions_and_provenance() {
    let dir = scratch("provenance");
    let proj = project(&dir.join("proj"));
    let raw = frame(844, 390);
    let stamped = stamp_device_png_provenance(&raw).expect("stamp genuine frame");
    assert_eq!(&stamped[..8], &[0x89u8, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
    assert_eq!(png_dimensions(&stamped), Some((844, 390)));
    let evidence = openro_rs::playtest::verify_device_png_evidence(&stamped, 844, 390)
        .expect("lossless direct-X11 proof");
    assert_eq!(evidence.provenance, "direct-x11-framebuffer");
    assert!(evidence.distinct_colors >= 2);
    let sha = ui_golden_sha256(&stamped);
    assert_eq!(sha.len(), 64);
    assert!(sha.chars().all(|c| c.is_ascii_hexdigit()));
    assert_eq!(sha, ui_golden_sha256(&stamped), "SHA-256 must be stable");
    assert_ne!(sha, ui_golden_sha256(&raw), "stamping must change bytes");

    let rel = "ops/ui/goldens/phone_844x390/screen-main_menu.png.manifest.json";
    let manifest = json!({
        "schema": "openro.v147.ui_golden",
        "width": 844, "height": 390, "sha256": sha,
        "provenance": evidence.provenance, "lossless": true,
    });
    save_ui_golden_report(&proj.dir, rel, &manifest).unwrap();
    let path = proj.dir.join(rel);
    let saved: Value = serde_json::from_slice(&std::fs::read(&path).unwrap()).unwrap();
    assert_eq!(saved, manifest, "structured provenance was not saved verbatim");
    // A JPEG-derived re-encode cannot carry the in-band provenance chunk.
    assert!(openro_rs::playtest::verify_device_png_evidence(&raw, 844, 390).is_err());
}

#[test]
fn v147_diff_catches_a_planted_pixel_change() {
    let golden = frame(1920, 1080);
    let changed = planted_pixel(&golden, 1920, 17, 9);
    let strict = diff_ui_golden_bytes(&golden, &changed, 0.0).expect("strict diff");
    assert_eq!(strict["width"], 1920);
    assert_eq!(strict["height"], 1080);
    assert_eq!(strict["passed"], false, "one planted pixel must fail at zero tolerance");
    assert_eq!(strict["different_pixels"], 1);
    let ratio = strict["difference_ratio"].as_f64().unwrap();
    assert!(ratio > 0.0 && ratio < 0.000001, "unexpected ratio {ratio}");
    assert_eq!(strict["tolerance"], 0.0, "tolerance must be recorded explicitly");
    assert_eq!(strict["golden_sha256"], ui_golden_sha256(&golden));

    // Exact identity passes at zero tolerance; a looser caller tolerance is
    // honoured, but only because the caller supplied it.
    let same = diff_ui_golden_bytes(&golden, &golden, 0.0).unwrap();
    assert_eq!(same["different_pixels"], 0);
    assert_eq!(same["passed"], true);
    let loose = diff_ui_golden_bytes(&golden, &changed, ratio).unwrap();
    assert_eq!(loose["passed"], true);
    assert_eq!(loose["tolerance"].as_f64().unwrap(), ratio);

    // Different profile sizes never get resized into a comparison.
    let small = frame(844, 390);
    assert!(diff_ui_golden_bytes(&golden, &small, 0.5).is_err());
}

#[test]
fn v147_diff_tolerance_is_explicit() {
    assert!(parse_ui_golden_tolerance(&json!({})).is_err());
    assert!(parse_ui_golden_tolerance(&json!({"diff": {}})).is_err());
    assert!(parse_ui_golden_tolerance(&json!({"diff": {"tolerance": "0"}})).is_err());
    for bad in [-0.1, 1.1, f64::NAN, f64::INFINITY] {
        assert!(parse_ui_golden_tolerance(&json!({"diff": {"tolerance": bad}})).is_err());
    }
    assert_eq!(parse_ui_golden_tolerance(&json!({"diff": {"tolerance": 0.0001}})).unwrap(), 0.0001);
    assert!(diff_ui_golden_bytes(&frame(4, 4), &frame(4, 4), f64::NAN).is_err());

    // The live action refuses a diff request without a tolerance BEFORE any
    // capture or write, even against the mock bridge.
    let dir = scratch("tolerance");
    let (shared, proj) = mock_runtime(&dir);
    let mut req = golden_request("desktop_1920x1080");
    req["diff"] = json!({});
    let err = verify_studio_ui_golden(&shared, &proj, &req).unwrap_err();
    assert_eq!(err.0, 400, "{err:?}");
    assert!(err.1.contains("tolerance"), "{err:?}");
    assert!(!proj.dir.join("ops/ui/goldens").exists(), "diff without tolerance wrote files");
}

#[test]
fn v147_no_file_is_written_on_failure() {
    let dir = scratch("no-write");
    let (shared, proj) = mock_runtime(&dir);
    let mut req = golden_request("phone_844x390");
    req["viewport_rect"] = json!({ "x": 0, "y": 0, "width": 917, "height": 637 });
    let res = verify_studio_ui_golden(&shared, &proj, &req).expect("mock response");
    assert_eq!(res["passed"], false, "{res}");
    assert_eq!(res["wrote"], false, "{res}");
    let golden_root = proj.dir.join("ops/ui/goldens");
    assert!(!golden_root.exists(), "a failed golden wrote to {}", golden_root.display());

    // Disconnected Studio also fails closed without creating a directory.
    let other = scratch("disconnected");
    let data = other.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let shared = Shared::with_data_dir(None, "UIGolden".into(), data);
    let proj = project(&other.join("proj"));
    let res = verify_studio_ui_golden(&shared, &proj, &golden_request("desktop_1920x1080")).unwrap();
    assert_eq!(res["mode"], "studio_disconnected");
    assert_eq!(res["passed"], false);
    assert_eq!(res["wrote"], false);
    assert!(!proj.dir.join("ops/ui/goldens").exists());
}

#[test]
fn v147_cold_review_grid_is_large_labelled_and_never_upscales() {
    let desktop = frame(1920, 1080);
    let phone = frame(844, 390);
    let items = vec![
        UiGoldenGridItem { label: "screen: main menu", png: &desktop },
        UiGoldenGridItem { label: "component: primary button", png: &phone },
    ];
    let (grid, report) = compose_ui_golden_grid(&items, 1024).expect("large grid");
    assert_eq!(report["review_only"], true);
    assert_eq!(report["integer_downscale"], 2, "1920 goldens must be downscaled, not upscaled");
    let (w, h, px) = decode_rgba(&grid).expect("grid PNG");
    assert!(w >= 1024 && h >= 1024, "cold-review grid is too small: {w}x{h}");
    assert_eq!((w, h), (report["width"].as_u64().unwrap() as u32, report["height"].as_u64().unwrap() as u32));
    assert_eq!(report["panels"].as_array().unwrap().len(), 2);
    // Label pixels exist above the first panel (background is 15,20,27).
    let label_pixels = px.iter().filter(|p| *p == &[228u8, 236, 246, 255]).count();
    assert!(label_pixels > 50, "grid has no visible labels ({label_pixels})");

    // Phone-only grid keeps native pixels (integer scale 1).
    let phone_items = [UiGoldenGridItem { label: "screen: inventory", png: &phone }];
    let (_pgrid, prep) = compose_ui_golden_grid(&phone_items, 1024).unwrap();
    assert_eq!(prep["integer_downscale"], 1);
    assert!(prep["panels"][0]["thumbnail_width"].as_u64().unwrap() <= 844);

    // Direct label rendering is deterministic and clipped to the canvas.
    let mut canvas = vec![[0u8, 0, 0, 255]; 8 * 8];
    draw_text_5x7(&mut canvas, 8, 8, 0, 0, "A", 1, [255, 255, 255, 255]);
    assert!(canvas.iter().any(|p| *p == [255, 255, 255, 255]));
    assert!(compose_ui_golden_grid(&[], 1024).is_err());
}

#[test]
fn v147_diff_report_is_structured_json_on_disk() {
    let dir = scratch("diff-report");
    let proj = project(&dir.join("proj"));
    let golden = frame(844, 390);
    let changed = planted_pixel(&golden, 844, 5, 2);
    let report = diff_ui_golden_bytes(&golden, &changed, 0.0).unwrap();
    let rel = "ops/ui/goldens/phone_844x390/screen-main_menu.diff.json";
    save_ui_golden_report(&proj.dir, rel, &report).unwrap();
    let read: Value = serde_json::from_slice(&std::fs::read(proj.dir.join(rel)).unwrap()).unwrap();
    assert_eq!(read, report);
    assert_eq!(read["schema"], "openro.v147.ui_golden_diff");
    assert_eq!(read["passed"], false);
    assert!(read["tolerance"].is_number());
    assert!(read["difference_ratio"].is_number());
}
