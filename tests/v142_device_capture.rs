//! v1.42.0 Subagent C — device-capture honesty checks (no live Studio needed).
//! Planted defects: JPEG bytes saved as .png, 1x1 PNG claimed as 1920x1080,
//! and a requested-but-missing capture silently passing.

use openro_rs::mcp::McpClient;
use openro_rs::place::{LocalPlace, PlaceBackend};
use openro_rs::agent::Agent;
use openro_rs::model::ModelClient;
use openro_rs::playtest::{
    device_capture_info, verify_studio_audio, verify_studio_device, verify_studio_ui_craft,
};
use openro_rs::projects::ProjectRef;
use openro_rs::server::Shared;
use serde_json::json;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch(name: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::Relaxed);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v142-device-tests").join(format!("{name}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn project(dir: &PathBuf) -> ProjectRef {
    std::fs::create_dir_all(dir.join("src/shared")).unwrap();
    std::fs::write(dir.join("openro.project.json"), json!({ "name": "DeviceProof", "slug": "device-proof" }).to_string()).unwrap();
    ProjectRef { id: "device-proof".to_string(), dir: dir.clone() }
}

fn png(w: u32, h: u32) -> Vec<u8> {
    let px = vec![[40u8, 170, 90, 255]; (w as usize) * (h as usize)];
    openro_rs::png_io::encode_rgba(w, h, &px)
}

#[test]
fn jpeg_bytes_are_never_named_or_passed_as_png() {
    // Exactly the observed v1.41 defect: JPEG magic, 633x637 frame hint,
    // claiming the 1920x1080 desktop profile.
    let jpeg = vec![0xFF, 0xD8, 0xFF, 0xE0, 0, 16];
    let info = device_capture_info(&jpeg, 633, 637, 1920, 1080);
    assert_eq!(info["extension"], "jpg", "JPEG must never get a .png name: {info}");
    assert_eq!(info["format"], "image/jpeg");
    assert_eq!(info["matches_profile"], false, "JPEG accepted as desktop evidence: {info}");
    assert!(info["reason"].as_str().unwrap().contains("real PNG"));
    assert!(!png(1, 1).starts_with(&jpeg));
}

#[test]
fn tiny_png_cannot_pass_desktop_or_phone_profile() {
    let small = png(1, 1);
    let desktop = device_capture_info(&small, 1, 1, 1920, 1080);
    assert_eq!(desktop["extension"], "png");
    assert_eq!(desktop["matches_profile"], false, "1x1 claimed 1920x1080: {desktop}");
    let phone = device_capture_info(&small, 844, 390, 844, 390);
    assert_eq!(phone["width"], 1, "IHDR must beat frame metadata: {phone}");
    assert_eq!(phone["height"], 1);
    assert_eq!(phone["matches_profile"], false, "1x1 claimed 844x390: {phone}");
    // Genuine profile-sized PNGs still pass (the tightened gate is not a blanket refusal).
    let good = device_capture_info(&png(844, 390), 0, 0, 844, 390);
    assert_eq!(good["matches_profile"], true, "valid phone PNG rejected: {good}");
    let good_desktop = device_capture_info(&png(1920, 1080), 0, 0, 1920, 1080);
    assert_eq!(good_desktop["matches_profile"], true, "valid desktop PNG rejected: {good_desktop}");
}

#[test]
fn verify_device_disconnected_fails_closed_with_honest_fields() {
    let dir = scratch("disconnected");
    let data = dir.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let shared = Shared::with_data_dir(None, "DeviceProof".into(), data);
    let proj = project(&dir.join("proj"));
    let res = verify_studio_device(&shared, &proj, &json!({ "profile": "phone_844x390" })).unwrap();
    assert_eq!(res["mode"], "studio_disconnected", "{res}");
    assert_eq!(res["passed"], false);
    assert_eq!(res["live_studio_connected"], false);
    assert_eq!(res["screenshot_matches_profile"], false, "missing screenshot claimed a profile: {res}");
    assert!(res["screenshot_format"].is_null());
    assert_eq!(res["screenshot_width"], 0);
    assert_eq!(res["screenshot_height"], 0);
    let saved = proj.dir.join("build/reports/studio-device-phone_844x390.png");
    assert!(!saved.exists(), "offline run wrote device evidence: {}", saved.display());
}

#[test]
fn live_mock_capture_at_wrong_resolution_is_rejected() {
    // The mock bridge emits a real PNG at 320x200. It must not become 844x390
    // evidence just because the profile asked for it.
    let dir = scratch("live-wrong-size");
    let data = dir.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let cmd = env!("CARGO_BIN_EXE_mock_studio").to_string();
    let mut mcp = McpClient::spawn(&cmd).expect("mock studio MCP spawn");
    assert!(mcp.has_live_studio(), "mock studio must advertise a live place");
    let mut agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:1/v1".into(), "m".into(), None),
        LocalPlace::open(data.clone(), "DeviceProof".into()),
    );
    agent.studio = Some(PlaceBackend::Mcp(mcp));
    let shared = Shared::with_data_dir(Some(agent), "DeviceProof".into(), data);
    let proj = project(&dir.join("proj"));
    let res = verify_studio_device(&shared, &proj, &json!({
        "profile": "phone_844x390", "capture_screenshot": true, "settle_ms": 0
    })).unwrap();
    assert_eq!(res["mode"], "live_studio", "{res}");
    // v1.44.0: a 320x200 embedded frame cannot be stretched into 844x390
    // proof. The direct-X11 path fails closed, saves NO screenshot, and the
    // whole verification fails rather than accepting the wrong resolution.
    assert_eq!(res["screenshot_matches_profile"], false, "320x200 claimed 844x390: {res}");
    assert_eq!(res["screenshot_format"], serde_json::Value::Null, "{res}");
    assert!(res["screenshot_path"].is_null(), "no capture may be saved: {res}");
    assert_eq!(res["screenshot_direct_x11"], false, "{res}");
    let err = res["screenshot_direct_x11_error"].as_str().unwrap_or_default();
    assert!(!err.is_empty(), "missing fail-closed reason: {res}");
    // Both reasons are honest fail-closed outcomes: the guard may refuse a host
    // display before a private Xvfb exists, or sizing may fail once one does.
    assert!(err.contains("could not size private Xvfb")
                || err.contains("not the required")
                || err.contains("refusing device capture on host display"),
            "unexpected fail-closed reason: {err}");
    assert_eq!(res["passed"], false, "wrong-resolution capture passed: {res}");
}
#[test]
fn mock_bridge_health_and_verify_endpoints_execute_with_no_live_claim() {
    // This is a MOCK bridge, not a live Studio session: it proves the code path
    // (MCP health -> verify-audio / verify-ui-craft) runs and stays honest.
    let dir = scratch("mock-health");
    let data = dir.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let cmd = env!("CARGO_BIN_EXE_mock_studio").to_string();
    let mut mcp = McpClient::spawn(&cmd).expect("mock studio MCP spawn");
    assert!(mcp.has_live_studio(), "mock bridge health must report connected");
    let mut agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:1/v1".into(), "m".into(), None),
        LocalPlace::open(data.clone(), "DeviceProof".into()),
    );
    agent.studio = Some(PlaceBackend::Mcp(mcp));
    let shared = Shared::with_data_dir(Some(agent), "DeviceProof".into(), data);
    let proj = project(&dir.join("proj"));

    let audio = verify_studio_audio(&shared, &proj, &json!({ "settle_ms": 0 })).unwrap();
    assert_eq!(audio["mode"], "live_studio", "mock bridge audio probe failed: {audio}");
    assert_eq!(audio["live_studio_connected"], true);
    assert_eq!(audio["offline_fallback"], false);
    assert!(audio["passed"].is_boolean());

    let craft = verify_studio_ui_craft(&shared, &proj, &json!({ "settle_ms": 0 })).unwrap();
    assert!(matches!(craft["mode"].as_str(), Some("live_studio" | "offline_fallback")), "{craft}");
    if craft["mode"] == "offline_fallback" {
        assert_eq!(craft["offline_fallback"], true);
        assert_eq!(craft["passed"], false, "offline UI craft must not pass: {craft}");
    } else {
        assert_eq!(craft["offline_fallback"], false);
        assert_eq!(craft["live_studio_connected"], true);
    }
}
