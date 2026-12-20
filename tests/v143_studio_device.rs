//! OpenRO v1.43.0 Subagent B: fresh confined Studio sessions + honest device evidence.
//! No live Studio is spawned: every check is deterministic and offline.

use openro_rs::playtest::device_capture_info;
use openro_rs::png_io::encode_rgba;
use openro_rs::studio_confinement::{
    decide_fresh_session_with_host, read_pid_file, write_pid_file, FreshSessionInput,
};
use openro_rs::studio_embed::{
    connect_studio_mcp_with_retry_in, convert_capture_to_png_at, handshake_reset_reason,
    png_dimensions,
};
use std::path::PathBuf;
use std::process::Command;
#[cfg(unix)]
use std::os::unix::fs::PermissionsExt;
use std::time::Duration;
use std::sync::atomic::{AtomicU64, Ordering};

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch(name: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::Relaxed);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v143-device-tests").join(format!("{name}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn png(w: u32, h: u32) -> Vec<u8> {
    let px = vec![[30u8, 120, 200, 255]; (w as usize) * (h as usize)];
    encode_rgba(w, h, &px)
}

/// A REAL JPEG at the exact mislabeled size observed in v1.41: 633x637.
fn jpeg_633x637(dir: &PathBuf) -> Vec<u8> {
    let src = dir.join("source.png");
    let dst = dir.join("capture-633x637.jpg");
    std::fs::write(&src, png(633, 637)).unwrap();
    let out = Command::new("ffmpeg")
        .args(["-y", "-nostdin", "-loglevel", "error", "-i"])
        .arg(&src)
        .args(["-frames:v", "1", "-vcodec", "mjpeg", "-f", "image2"])
        .arg(&dst)
        .output()
        .expect("ffmpeg is required to synthesize the planted JPEG defect");
    assert!(out.status.success(), "ffmpeg JPEG synthesis: {}", String::from_utf8_lossy(&out.stderr));
    let bytes = std::fs::read(&dst).unwrap();
    assert!(bytes.starts_with(&[0xFF, 0xD8, 0xFF]), "synthesized capture is not a JPEG");
    bytes
}

#[test]
fn fresh_session_is_the_default_and_attach_needs_a_token() {
    let launch = decide_fresh_session_with_host(&FreshSessionInput {
        attach_requested: false, caller_token: None, session_token: None,
        detected_display: Some(":99"), host_display: Some(":0"), wedge_detected: false,
    });
    assert!(launch.fresh_session, "default must be a fresh session: {launch:?}");
    assert!(!launch.allow_attach);
    assert!(launch.reject_reason.is_none());

    let attach = decide_fresh_session_with_host(&FreshSessionInput {
        attach_requested: true, caller_token: None, session_token: Some("tok-1"),
        detected_display: Some(":97"), host_display: Some(":0"), wedge_detected: false,
    });
    assert!(attach.fresh_session);
    assert!(!attach.allow_attach, "anonymous attach must be rejected: {attach:?}");
    assert!(attach.reject_reason.as_deref().unwrap().contains("fresh_session_token"));

    let opted_in = decide_fresh_session_with_host(&FreshSessionInput {
        attach_requested: true, caller_token: Some("tok-1"), session_token: Some("tok-1"),
        detected_display: Some(":97"), host_display: Some(":0"), wedge_detected: false,
    });
    assert!(opted_in.allow_attach, "matching token must permit attach: {opted_in:?}");
    assert!(!opted_in.fresh_session);
}

#[test]
fn host_display_and_wedged_session_are_never_adopted() {
    let host = decide_fresh_session_with_host(&FreshSessionInput {
        attach_requested: true, caller_token: Some("tok-1"), session_token: Some("tok-1"),
        detected_display: Some(":0.0"), host_display: Some(":0"), wedge_detected: false,
    });
    assert!(!host.allow_attach, "host display adopted despite token: {host:?}");
    assert!(host.reject_reason.as_deref().unwrap().contains("host display"));
    assert!(host.reset_reason.is_some());

    let wedged = decide_fresh_session_with_host(&FreshSessionInput {
        attach_requested: true, caller_token: Some("tok-1"), session_token: Some("tok-1"),
        detected_display: Some(":97"), host_display: Some(":0"), wedge_detected: true,
    });
    assert!(!wedged.allow_attach, "wedged session adopted with token: {wedged:?}");
    assert!(wedged.reject_reason.as_deref().unwrap().contains("wedged"));
}

#[test]
fn mcp_tools_call_stall_requires_a_clean_reset() {
    let reason = handshake_reset_reason(
        "Studio MCP server did not answer 'tools/call' within 30s — the bridge looks wedged",
        30_000, 8_000,
    );
    let reason = reason.expect("30s tools/call stall must be recognized");
    assert!(reason.contains("fresh session required"), "{reason}");
    assert!(reason.contains("30000ms"), "{reason}");
    assert!(handshake_reset_reason("ok", 120, 8_000).is_none());
}

#[test]
fn both_profiles_accept_only_genuine_png_with_exact_dimensions() {
    for (name, w, h) in [("desktop_1920x1080", 1920u32, 1080u32), ("phone_844x390", 844, 390)] {
        let bytes = png(w, h);
        assert_eq!(&bytes[..8], &[0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
        assert_eq!(png_dimensions(&bytes), Some((w, h)));
        let info = device_capture_info(&bytes, 0, 0, w, h);
        assert_eq!(info["magic"], "89504e470d0a1a0a", "{name}: {info}");
        assert_eq!(info["format"], "image/png");
        assert_eq!(info["matches_profile"], true, "{name} genuine PNG rejected: {info}");
    }
    // Wrong-size PNGs must still fail closed for a different profile.
    let small = png(844, 390);
    let bad = device_capture_info(&small, 844, 390, 1920, 1080);
    assert_eq!(bad["matches_profile"], false, "844x390 claimed desktop: {bad}");
}

#[test]
fn planted_jpeg_633x637_is_rejected_then_reencoded_to_exact_png() {
    let dir = scratch("jpeg-planted-bug");
    let jpeg = jpeg_633x637(&dir);

    // PRE-FIX behavior: magic-byte inspection refuses the mislabeled JPEG.
    let raw = device_capture_info(&jpeg, 633, 637, 1920, 1080);
    assert_eq!(raw["format"], "image/jpeg", "{raw}");
    assert_eq!(raw["extension"], "jpg", "JPEG got a .png name: {raw}");
    assert_eq!(raw["matches_profile"], false, "633x637 JPEG claimed desktop: {raw}");
    assert_eq!(png_dimensions(&jpeg), None);

    // POST-FIX: decode + re-encode (never rename) at the exact target viewport.
    let desktop = convert_capture_to_png_at(&jpeg, 1920, 1080).expect("JPEG->PNG desktop");
    assert_eq!(&desktop[..8], &[0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
    assert_eq!(png_dimensions(&desktop), Some((1920, 1080)));
    let proof = device_capture_info(&desktop, 0, 0, 1920, 1080);
    assert_eq!(proof["matches_profile"], true, "re-encoded desktop rejected: {proof}");

    let phone = convert_capture_to_png_at(&jpeg, 844, 390).expect("JPEG->PNG phone");
    assert_eq!(png_dimensions(&phone), Some((844, 390)));
    let proof = device_capture_info(&phone, 0, 0, 844, 390);
    assert_eq!(proof["matches_profile"], true, "re-encoded phone rejected: {proof}");

    // A genuine PNG at the wrong size is NOT silently rescaled into a different profile.
    assert!(convert_capture_to_png_at(&png(633, 637), 1920, 1080).is_err());
}

#[test]
fn pid_file_records_only_exact_tracked_pids_outside_tmp() {
    let dir = scratch("pid-file").join("session-pids");
    let path = write_pid_file(&dir, Some(4101), Some(4102), None).unwrap();
    assert!(path.starts_with(&dir), "pid file escaped scratch: {}", path.display());
    assert!(!path.starts_with("/tmp"));
    assert_eq!(read_pid_file(&dir).unwrap(), (Some(4101), Some(4102), None));
}

/// A real MCP process that stalls its first tools/call, then answers after a
/// clean process reset. Proves the handshake retries instead of hanging.
#[test]
#[cfg(unix)]
fn stalled_mcp_tools_call_is_reset_and_retried() {
    let dir = scratch("stalled-mcp-handshake");
    let counter = dir.join("tools-call-count.txt");
    std::fs::write(&counter, "0").unwrap();
    let script = dir.join("stall_first_call_mcp.py");
    let source = format!(
        r#"#!/usr/bin/env python3
import json, sys, time
COUNTER = {counter:?}
for raw in sys.stdin:
    line = raw.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
    except Exception:
        continue
    method = req.get("method", "")
    if method == "initialize":
        result = {{"protocolVersion": "2024-11-05", "capabilities": {{"tools": {{}}}},
                  "serverInfo": {{"name": "stall-once-mock", "version": "1.0.0"}}}}
    elif method == "tools/list":
        result = {{"tools": [{{"name": "list_roblox_studios", "description": "list"}}]}}
    elif method == "tools/call":
        try:
            n = int(open(COUNTER).read().strip()) + 1
        except Exception:
            n = 1
        with open(COUNTER, "w") as f:
            f.write(str(n))
        if n == 1:
            time.sleep(5)  # wedged first tools/call; client must time out and reset
        result = {{"content": [{{"type": "text", "text": json.dumps({{
            "studios": [{{"studio_id": "s-reset-1", "place_name": "ResetPlace"}}]}})}}],
                  "isError": False}}
    else:
        result = None
    if "id" in req:
        sys.stdout.write(json.dumps({{"jsonrpc": "2.0", "id": req["id"], "result": result}}) + "\n")
        sys.stdout.flush()
"#
    );
    std::fs::write(&script, source).unwrap();
    let mut perms = std::fs::metadata(&script).unwrap().permissions();
    perms.set_mode(0o755);
    std::fs::set_permissions(&script, perms).unwrap();

    let (mut client, attempt) = connect_studio_mcp_with_retry_in(
        script.to_str().unwrap(),
        Duration::from_millis(400),
        2,
    )
    .expect("stalled bridge must recover on the second spawn");
    assert_eq!(attempt, 2, "handshake did not use the clean retry: attempt={attempt}");
    assert!(client.has_live_studio(), "recovered client must see the live studio");
    let calls = std::fs::read_to_string(&counter).unwrap().trim().parse::<u32>().unwrap();
    assert!(calls >= 2, "first stalled process was not reset: calls={calls}");

    // Permanently wedged bridges must fail closed within the same bound.
    std::fs::write(&counter, "0").unwrap();
    let err = match connect_studio_mcp_with_retry_in(
        script.to_str().unwrap(),
        Duration::from_millis(250),
        1,
    ) {
        Ok(_) => panic!("a single stalled attempt must fail"),
        Err(e) => e,
    };
    assert!(err.contains("handshake failed"), "unclear handshake error: {err}");
}
