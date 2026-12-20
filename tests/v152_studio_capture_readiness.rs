//! OpenRO v1.52.0 Builder A: deterministic Studio capture-readiness gates.
//! Every input is an in-memory synthetic JSON state or a tiny hand-built valid
//! PNG; no live Studio, no production IDs, no secrets, no /tmp paths.

use openro_rs::playtest::{
    await_studio_verify_readiness, device_profile_pass, readiness_before_verification,
    studio_verify_readiness, verify_device_png_evidence, viewport_evidence_verdict,
    StudioVerifyReadiness,
};
use openro_rs::png_io::crc32;
use openro_rs::studio_embed::{
    exact_viewport_xvfb_screen, launch_private_xvfb_exact, png_dimensions,
    require_exact_xvfb_geometry, require_private_x11_display, xvfb_screen_spec,
};
use serde_json::{json, Value};
use std::io::Write as _;
use std::path::PathBuf;

const TARGET: [u32; 2] = [844, 390];

fn scratch_dir() -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v152-readiness-tests").join(format!("{}", std::process::id()));
    std::fs::create_dir_all(&dir).expect("scratch fixture dir");
    dir
}

fn chunk(kind: &[u8; 4], data: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(12 + data.len());
    out.extend_from_slice(&(data.len() as u32).to_be_bytes());
    out.extend_from_slice(kind);
    out.extend_from_slice(data);
    let mut crc_input = Vec::with_capacity(4 + data.len());
    crc_input.extend_from_slice(kind);
    crc_input.extend_from_slice(data);
    out.extend_from_slice(&crc32(&crc_input).to_be_bytes());
    out
}

/// Minimal hand-built 8-bit RGBA PNG. A deterministic two-axis pattern keeps
/// decoded pixels non-blank; the optional tEXt chunk carries ONLY real
/// provenance bytes with a valid CRC (no forged/missing-marker shortcuts).
fn png_bytes(w: u32, h: u32, provenance: bool) -> Vec<u8> {
    let mut raw = Vec::with_capacity(h as usize * (1 + w as usize * 4));
    for y in 0..h {
        raw.push(0u8); // filter type: none
        for x in 0..w {
            raw.push((x % 251) as u8);
            raw.push((y % 239) as u8);
            raw.push(((x.wrapping_mul(7).wrapping_add(y.wrapping_mul(13))) % 256) as u8);
            raw.push(255);
        }
    }
    let mut encoder = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::fast());
    encoder.write_all(&raw).expect("zlib encode");
    let idat = encoder.finish().expect("zlib finish");
    let mut ihdr = Vec::with_capacity(13);
    ihdr.extend_from_slice(&w.to_be_bytes());
    ihdr.extend_from_slice(&h.to_be_bytes());
    ihdr.extend_from_slice(&[8, 6, 0, 0, 0]); // 8-bit RGBA, no interlace
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    out.extend_from_slice(&chunk(b"IHDR", &ihdr));
    out.extend_from_slice(&chunk(b"IDAT", &idat));
    if provenance {
        let mut text = b"OpenRO-Device-Source".to_vec();
        text.push(0);
        text.extend_from_slice(b"direct-x11-framebuffer");
        out.extend_from_slice(&chunk(b"tEXt", &text));
    }
    out.extend_from_slice(&chunk(b"IEND", &[]));
    out
}

fn ready() -> StudioVerifyReadiness {
    StudioVerifyReadiness {
        satisfied: true,
        state: "play".to_string(),
        active_datamodel: Some("Client".to_string()),
        polls: 6,
        rendered_frame: true,
        error: None,
    }
}

fn live_frame_state() -> Value {
    json!({
        "playing": true,
        "mode": "play",
        "active_datamodel": "Client",
        "frame_seq": 1,
        "state": "play",
    })
}

#[test]
fn exact_xvfb_screen_spec_is_launched_not_shrunk() {
    // Exact geometry is a LAUNCH argument, never a RandR shrink of a live
    // connected output (observed squeeze: 633x616 / 917x616).
    assert_eq!(xvfb_screen_spec(844, 390, 24).unwrap(), "844x390x24");
    assert_eq!(xvfb_screen_spec(1920, 1080, 24).unwrap(), "1920x1080x24");
    assert!(exact_viewport_xvfb_screen(100, 100, 24).is_err());

    // Host :0 and out-of-range displays are refused before any geometry check.
    let host = require_exact_xvfb_geometry(":0", TARGET[0], TARGET[1]).unwrap_err();
    assert!(host.contains("host display"), "host display not refused: {host}");
    assert!(require_private_x11_display(":0").is_err());

    // The launch path spawns a fresh private Xvfb with the exact screen spec
    // and proves it with xrandr --current readback; no resize of a live output.
    let src = include_str!("../src/studio_embed.rs");
    let start = src.find("pub fn launch_private_xvfb_exact").expect("launch fn");
    let end = start + src[start..].find("/// Fresh-session viewport policy").expect("fn end");
    let body = &src[start..end];
    assert!(body.contains("spawn_xvfb"), "no private Xvfb spawn: {body}");
    assert!(body.contains("xvfb_screen_spec"), "exact -screen spec missing");
    assert!(body.contains("require_exact_xvfb_geometry"), "no readback proof");
    assert!(!body.contains("--fb"), "RandR framebuffer shrink found in launch path");
    assert!(!body.contains("size_private_display_to"), "resize path found in launch path");
    let _: fn(u32, u32) -> Result<(String, u32), String> = launch_private_xvfb_exact;
}

#[test]
fn play_pending_is_never_ready() {
    // A transfer/PlayPending frame with a frame counter is STILL not ready.
    let pending = json!({
        "playing": true, "mode": "play", "active_datamodel": "Client",
        "status": "transferring rax to Play DataModel", "state": "PlayPending",
        "frame_seq": 2,
    });
    let e = studio_verify_readiness(&pending).unwrap_err();
    assert!(e.contains("transfer"), "PlayPending passed readiness: {e}");
    let edit = json!({ "playing": false, "mode": "edit", "state": "PlayPending" });
    let e2 = studio_verify_readiness(&edit).unwrap_err();
    assert!(e2.contains("Play mode"), "edit mode passed readiness: {e2}");

    let mut polls = 0u32;
    let verdict = await_studio_verify_readiness(
        || {
            polls += 1;
            Ok(pending.clone())
        },
        6,
    )
    .expect("never-ready Studio must still return an honest verdict");
    assert!(!verdict.satisfied, "PlayPending verdict was satisfied: {verdict:?}");
    assert_eq!(verdict.polls, 6);
    assert!(verdict.error.as_deref().is_some_and(|s| s.contains("transfer")));
    assert!(
        readiness_before_verification(
            &verdict,
            false,
            &png_bytes(TARGET[0], TARGET[1], true),
            TARGET,
            Some(TARGET),
        )
        .is_err(),
        "PlayPending passed the pre-verification gate"
    );
    // A genuine frame alone cannot unlock a transfer/PlayPending state.
    assert!(studio_verify_readiness(&json!({
        "playing": true, "active_datamodel": "Client", "frame_seq": 9,
        "status": "Opening Place.rbxlx transfer",
    })).is_err());
}

#[test]
fn blocking_modal_is_never_ready() {
    for key in [
        "modal_open",
        "dialog_open",
        "loading",
        "initializing",
        "transferring",
        "blocking_overlay",
        "edit_mode_overlay",
    ] {
        let mut state = live_frame_state();
        state[key] = json!(true);
        let e = match studio_verify_readiness(&state) {
            Ok(()) => panic!("blocking '{key}' reported ready"),
            Err(e) => e,
        };
        assert!(e.contains(key), "unclear '{key}' rejection: {e}");
    }
    let mut stuck = live_frame_state();
    stuck["modal_open"] = json!(true);
    let verdict = await_studio_verify_readiness(|| Ok(stuck.clone()), 6).unwrap();
    assert!(!verdict.satisfied);
    assert_eq!(verdict.polls, 6);
    assert!(verdict.error.as_deref().is_some_and(|s| s.contains("modal_open")));
}

#[test]
fn jpeg_bytes_fail_provenance() {
    // Exactly the lossy label-swap this gate exists to stop: JPEG magic and a
    // plausible frame size are NOT a direct-framebuffer PNG.
    let jpeg = [0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, 0x4A, 0x46, 0x49, 0x46].to_vec();
    let verdict = viewport_evidence_verdict(Some(TARGET), TARGET, &jpeg);
    assert!(!verdict.png_magic_ok, "JPEG magic accepted as PNG");
    assert!(!verdict.png_provenance_match, "JPEG carried direct-X11 provenance");
    assert!(!verdict.both_match);
    let e = readiness_before_verification(&ready(), false, &jpeg, TARGET, Some(TARGET)).unwrap_err();
    assert!(e.contains("PNG magic") || e.contains("evidence"), "unclear JPEG rejection: {e}");
    assert!(verify_device_png_evidence(&jpeg, TARGET[0], TARGET[1]).is_err());
}

#[test]
fn undersized_ihdr_fails_even_with_matching_camera() {
    let small = png_bytes(1, 1, true);
    assert_eq!(png_dimensions(&small), Some((1, 1)));
    let verdict = viewport_evidence_verdict(Some(TARGET), TARGET, &small);
    assert!(verdict.camera_matches, "camera should match in this planted case");
    assert!(!verdict.png_dimensions_match, "1x1 IHDR claimed the profile");
    let e =
        readiness_before_verification(&ready(), false, &small, TARGET, Some(TARGET)).unwrap_err();
    assert!(e.contains("IHDR") || e.contains("dimensions"), "unclear IHDR rejection: {e}");
    // The untouched byte-level gate agrees; no threshold was weakened.
    assert!(verify_device_png_evidence(&small, TARGET[0], TARGET[1]).is_err());
}

#[test]
fn offline_fallback_true_fails() {
    let png = png_bytes(TARGET[0], TARGET[1], true);
    let e = readiness_before_verification(&ready(), true, &png, TARGET, Some(TARGET)).unwrap_err();
    assert!(e.contains("offline_fallback"), "offline fallback passed: {e}");
    readiness_before_verification(&ready(), false, &png, TARGET, Some(TARGET))
        .expect("genuine PNG with ready Studio must still be accepted");
}

#[test]
fn camera_viewport_mismatch_fails_closed() {
    let png = png_bytes(TARGET[0], TARGET[1], true);
    let wrong_camera = [1920u32, 1080u32];
    let e = readiness_before_verification(
        &ready(),
        false,
        &png,
        TARGET,
        Some(wrong_camera),
    )
    .unwrap_err();
    assert!(e.contains("Camera.ViewportSize"), "camera mismatch not refused: {e}");
    let missing = readiness_before_verification(&ready(), false, &png, TARGET, None).unwrap_err();
    assert!(missing.contains("Camera.ViewportSize"), "missing camera passed: {missing}");
    let verdict = viewport_evidence_verdict(Some(wrong_camera), TARGET, &png);
    assert!(!verdict.both_match);
    // Camera equality threshold is unchanged: all other facts passing must not help.
    assert!(!device_profile_pass(true, true, true, None, false));
    assert!(device_profile_pass(true, true, true, None, true));
}

#[test]
fn live_rendered_frame_required() {
    let mut playing = live_frame_state();
    playing.as_object_mut().unwrap().remove("frame_seq");
    let e = studio_verify_readiness(&playing).unwrap_err();
    assert!(e.contains("rendered frame"), "no-frame Play state was ready: {e}");
    let verdict = await_studio_verify_readiness(|| Ok(playing.clone()), 6).unwrap();
    assert!(!verdict.satisfied);
    assert!(!verdict.rendered_frame);
    for state in [
        json!({"playing": true, "active_datamodel": "Client", "frame_seq": 1}),
        json!({"playing": true, "active_datamodel": "Client", "rendered_frame": true}),
        json!({"playing": true, "active_datamodel": "Client", "screenshot_frame_count": 1}),
        json!({"playing": true, "active_datamodel": "Client", "frame_counter": 1}),
    ] {
        studio_verify_readiness(&state).expect("a genuine rendered-frame signal must pass");
    }
}

#[test]
fn bounded_readiness_poll_is_deterministic() {
    let pending = json!({
        "playing": true, "active_datamodel": "Client", "frame_seq": 0,
        "state": "PlayPending",
    });
    let ready_state = live_frame_state();
    let states = vec![pending.clone(), pending.clone(), ready_state.clone()];
    let mut i = 0usize;
    let verdict = await_studio_verify_readiness(
        || {
            let s = states[i.min(states.len() - 1)].clone();
            i += 1;
            Ok(s)
        },
        6,
    )
    .unwrap();
    assert!(verdict.satisfied);
    assert_eq!(verdict.polls, 3);
    assert_eq!(verdict.state, "play");
    assert_eq!(verdict.active_datamodel.as_deref(), Some("Client"));
    assert!(verdict.rendered_frame);
    assert!(verdict.error.is_none());

    // Never-ready Studio is bounded to the 20-poll cap; zero attempts clamps to 1.
    let mut never = 0u32;
    let capped = await_studio_verify_readiness(
        || {
            never += 1;
            Ok(pending.clone())
        },
        100,
    )
    .unwrap();
    assert!(!capped.satisfied);
    assert_eq!(capped.polls, 20);
    let mut once = 0u32;
    let min = await_studio_verify_readiness(
        || {
            once += 1;
            Ok(ready_state.clone())
        },
        0,
    )
    .unwrap();
    assert_eq!(min.polls, 1);
    assert!(min.satisfied);

    // A transport failure is an error, never a silent readiness pass.
    assert!(await_studio_verify_readiness(|| Err("bridge stalled".to_string()), 6).is_err());

    let evidence = json!({
        "ready_at_poll": verdict.polls,
        "never_ready_polls": capped.polls,
        "min_polls": min.polls,
        "transport_error_is_err": true,
    });
    let path = scratch_dir().join("readiness-evidence.json");
    std::fs::write(&path, evidence.to_string()).expect("write in-memory verdict summary");
    // CARGO_TARGET_TMPDIR lives under `<repo>/target/tmp`, so check the path prefix, not substring.
    assert!(
        !path.starts_with("/tmp") && !path.to_string_lossy().starts_with("/private/tmp"),
        "scratch dir must not live in system /tmp: {}",
        path.display()
    );
}

#[test]
fn text_studio_state_is_parsed_before_readiness() {
    // The real MCP tool returns a text block under "output". Edit must never
    // be treated as ready; Play with a real frame counter must be.
    let edit = json!({
        "ok": true,
        "output": "- Current Studio Mode: Edit
- Available DataModels: Edit
- Focused DataModel in the viewport: Edit"
    });
    let wait_edit = await_studio_verify_readiness(|| Ok(edit.clone()), 3).unwrap();
    assert!(!wait_edit.satisfied, "Edit-mode text must fail closed: {wait_edit:?}");
    assert_eq!(wait_edit.state, "edit");

    let play = json!({
        "ok": true,
        "frame_seq": 42,
        "output": "- Current Studio Mode: Play
- Available DataModels: Client
- Focused DataModel in the viewport: Client"
    });
    let wait_play = await_studio_verify_readiness(|| Ok(play.clone()), 3).unwrap();
    assert!(wait_play.satisfied, "Play-mode text with a frame must be ready: {wait_play:?}");
    assert_eq!(wait_play.active_datamodel.as_deref(), Some("Client"));
}
