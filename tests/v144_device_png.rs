//! v1.44.0 Subagent B: genuine direct-X11 device PNG evidence and owned-only
//! null-sink teardown. Every check here is against real bytes / real processes
//! or pure decisions used by production code (no mocked-away assertions).

use openro_rs::playtest::{
    capture_device_png_direct, device_capture_info, verify_device_png_evidence,
};
use openro_rs::png_io::{decode_rgba, encode_rgba};
use openro_rs::studio_audio::{
    null_sink_teardown_decision, parse_null_sink_module_index, parse_null_sink_present,
    NullSinkTeardown, NULL_SINK_NAME,
};
use openro_rs::studio_embed::{
    png_dimensions, stamp_device_png_provenance, DEFAULT_EMBED_HEIGHT, DEFAULT_EMBED_WIDTH,
};
use serde_json::json;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};

/// Persistent libX11 client: behaves like a live Studio window, so x11grab
/// sees real rendered pixels even after xrandr queries.
const PAINTER_PY: &str = r#"import ctypes, sys, time
x = ctypes.CDLL("libX11.so.6")
x.XOpenDisplay.restype = ctypes.c_void_p
x.XOpenDisplay.argtypes = [ctypes.c_char_p]
d = x.XOpenDisplay(sys.argv[1].encode())
if not d: sys.exit("no display")
x.XDefaultScreen.argtypes = [ctypes.c_void_p]
s = x.XDefaultScreen(d)
x.XRootWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
x.XRootWindow.restype = ctypes.c_ulong
r = x.XRootWindow(d, s)
x.XWhitePixel.argtypes = [ctypes.c_void_p, ctypes.c_int]
x.XBlackPixel.argtypes = [ctypes.c_void_p, ctypes.c_int]
white = x.XWhitePixel(d, s); black = x.XBlackPixel(d, s)
x.XCreateSimpleWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_ulong]
x.XCreateSimpleWindow.restype = ctypes.c_ulong
win = x.XCreateSimpleWindow(d, r, 0, 0, int(sys.argv[2]), int(sys.argv[3]), 0, white, black)
x.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x.XMapWindow(d, win)
x.XCreateGC.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
x.XCreateGC.restype = ctypes.c_void_p
gc = x.XCreateGC(d, win, 0, None)
x.XSetForeground.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
x.XFillRectangle.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
x.XFlush.argtypes = [ctypes.c_void_p]
x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
while True:
    x.XSetForeground(d, gc, white)
    x.XFillRectangle(d, win, gc, 10, 10, 300, 150)
    x.XSetForeground(d, gc, black)
    x.XFillRectangle(d, win, gc, 360, 30, 300, 200)
    x.XFlush(d); x.XSync(d, 0)
    time.sleep(0.05)
"#;

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch() -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::Relaxed);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v144-device-tests").join(format!("{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn patterned_png(w: u32, h: u32) -> Vec<u8> {
    let mut px = vec![[12u8, 34, 56, 255]; (w as usize) * (h as usize)];
    for y in 0..h as usize {
        for x in 0..w as usize {
            if (x / 16 + y / 16) % 3 == 0 {
                px[y * w as usize + x] = [240, 190, 40, 255];
            } else if x > w as usize / 2 && y > h as usize / 2 {
                px[y * w as usize + x] = [30, 200, 120, 255];
            }
            // Fine gradient guarantees many distinct colors in every scanline,
            // so the non-blank gate is truly exercised (not just a flat fill).
            let c = &mut px[y * w as usize + x];
            c[1] = c[1].wrapping_add((x % 16) as u8 * 5);
        }
    }
    encode_rgba(w, h, &px)
}

fn run_capture(args: &[&str], stdin_bytes: Option<&[u8]>) -> Vec<u8> {
    let mut cmd = Command::new(args[0]);
    cmd.args(&args[1..])
        .stdin(if stdin_bytes.is_some() { Stdio::piped() } else { Stdio::null() })
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    let mut child = cmd.spawn().unwrap_or_else(|e| panic!("spawn {}: {e}", args[0]));
    if let (Some(bytes), Some(mut stdin)) = (stdin_bytes, child.stdin.take()) {
        use std::io::Write;
        stdin.write_all(bytes).expect("write stdin");
    }
    let out = child.wait_with_output().expect("wait for capture");
    assert!(out.status.success(), "{} failed: {}", args[0], String::from_utf8_lossy(&out.stderr));
    out.stdout
}

#[test]
fn direct_lossless_png_evidence_checks_magic_ihdr_provenance_and_content() {
    let raw = patterned_png(844, 390);
    let stamped = stamp_device_png_provenance(&raw).expect("stamp provenance");
    let evidence = verify_device_png_evidence(&stamped, 844, 390).expect("valid direct PNG");
    assert_eq!(evidence.magic, "89504e470d0a1a0a");
    assert_eq!((evidence.width, evidence.height), (844, 390));
    assert_eq!(evidence.provenance, "direct-x11-framebuffer");
    assert!(evidence.distinct_colors >= 3, "non-blank content not detected: {evidence:?}");
    assert_eq!(png_dimensions(&stamped), Some((844, 390)));
    let info = device_capture_info(&stamped, 0, 0, 844, 390);
    assert_eq!(info["format"], "image/png");
    assert_eq!(info["matches_profile"], true, "{info}");
    // Stamping is idempotent and never alters pixel dimensions.
    assert_eq!(stamp_device_png_provenance(&stamped).unwrap(), stamped);
    assert_eq!(decode_rgba(&stamped).unwrap().0, 844);
}

#[test]
fn blank_and_wrong_size_pngs_fail_the_device_gate() {
    let blank = encode_rgba(844, 390, &vec![[0u8, 0, 0, 255]; 844 * 390]);
    let stamped = stamp_device_png_provenance(&blank).unwrap();
    let err = verify_device_png_evidence(&stamped, 844, 390).unwrap_err();
    assert!(err.contains("blank"), "blank frame accepted: {err}");

    let wrong = stamp_device_png_provenance(&patterned_png(633, 637)).unwrap();
    let err = verify_device_png_evidence(&wrong, 844, 390).unwrap_err();
    assert!(err.contains("844x390"), "wrong dimensions accepted: {err}");

    // Raw JPEG bytes must fail on magic before any other check.
    let jpeg = run_capture(
        &["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi",
          "-i", "testsrc2=s=633x637", "-frames:v", "1",
          "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
        None,
    );
    assert!(jpeg.starts_with(&[0xFF, 0xD8, 0xFF]));
    assert_eq!(png_dimensions(&jpeg), None);
    let err = verify_device_png_evidence(&jpeg, 844, 390).unwrap_err();
    assert!(err.contains("PNG magic"), "JPEG accepted by device gate: {err}");
}

#[test]
fn planted_bug_guard_reencoded_jpeg_upscale_is_never_device_proof() {
    let dir = scratch();
    let jpeg_path = dir.join("633x637.jpg");
    let jpeg = run_capture(
        &["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi",
          "-i", "testsrc2=s=633x637", "-frames:v", "1",
          "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
        None,
    );
    std::fs::write(&jpeg_path, &jpeg).unwrap();
    let info = device_capture_info(&jpeg, 633, 637, 844, 390);
    assert_eq!(info["matches_profile"], false, "633x637 JPEG claimed a profile: {info}");

    // This is the exact trap: a lossy JPEG decoded + re-encoded to the exact
    // target size. Magic and IHDR are now perfect, but it is NOT device proof.
    let upscaled = openro_rs::studio_embed::convert_capture_to_png_at(&jpeg, 844, 390)
        .expect("JPEG->PNG upscale");
    assert_eq!(&upscaled[..8], &[0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
    assert_eq!(png_dimensions(&upscaled), Some((844, 390)));
    let plain_info = device_capture_info(&upscaled, 0, 0, 844, 390);
    assert_eq!(plain_info["matches_profile"], true, "container-level gate must still see a PNG");
    let err = verify_device_png_evidence(&upscaled, 844, 390)
        .expect_err("re-encoded/upscaled JPEG passed the device gate");
    assert!(err.contains("direct-X11 provenance"), "provenance gate missing: {err}");
    assert!(err.contains("re-encoded/upscaled JPEG"), "operator guidance missing: {err}");
}

#[test]
fn preexisting_null_sink_is_reused_not_unloaded() {
    let modules = "7\tmodule-null-sink\tsink_name=openro_studio_null sink_properties=device.description=OwnerOwned\n";
    let sinks = "3\topenro_studio_null\tmodule-null-sink\t44100\tsuspended\n";
    assert!(parse_null_sink_present(sinks, NULL_SINK_NAME));
    assert_eq!(parse_null_sink_module_index(modules, NULL_SINK_NAME).as_deref(), Some("7"));
    // OpenRO created nothing this run: teardown must never unload index 7.
    assert_eq!(
        null_sink_teardown_decision(NULL_SINK_NAME, None, Some("7")),
        NullSinkTeardown::ReusePreExisting("7".into())
    );
    // Reassigned / owner-owned index also stays untouched.
    assert_eq!(
        null_sink_teardown_decision(NULL_SINK_NAME, Some("12"), Some("7")),
        NullSinkTeardown::ReusePreExisting("7".into())
    );
}

#[test]
fn owned_null_sink_unloads_only_its_exact_module_index() {
    assert_eq!(
        null_sink_teardown_decision(NULL_SINK_NAME, Some("12"), Some("12")),
        NullSinkTeardown::UnloadOwnModule("12".into())
    );
    assert_eq!(
        null_sink_teardown_decision(NULL_SINK_NAME, Some("12"), None),
        NullSinkTeardown::Noop
    );
    assert_eq!(
        null_sink_teardown_decision(NULL_SINK_NAME, None, None),
        NullSinkTeardown::Noop
    );
    let modules = "9\tmodule-null-sink\tsink_name=other_sink\n12\tmodule-null-sink\tsink_name=openro_studio_null\n";
    assert_eq!(parse_null_sink_module_index(modules, NULL_SINK_NAME).as_deref(), Some("12"));
    assert_eq!(parse_null_sink_module_index(modules, "missing_sink"), None);
}

struct ChildGuard(Child);
impl Drop for ChildGuard {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

#[cfg(unix)]
fn wait_for_socket(display: &str) {
    for _ in 0..30 {
        if openro_rs::studio_confinement::x11_socket_exists(display) {
            return;
        }
        std::thread::sleep(std::time::Duration::from_millis(100));
    }
    panic!("Xvfb socket never appeared for {display}");
}

#[cfg(unix)]
#[test]
fn real_private_xvfb_direct_capture_sizes_and_validates_both_profiles() {
    assert_ne!((DEFAULT_EMBED_WIDTH, DEFAULT_EMBED_HEIGHT), (844, 390));
    for (display, target_w, target_h) in [
        (":151", 844u32, 390u32),
        (":152", 1920u32, 1080u32),
    ] {
        let display = openro_rs::studio_confinement::allocate_private_display(display);
        assert!(!openro_rs::studio_confinement::x11_socket_exists(&display), "display in use: {display}");
        let dir = scratch();
        let content = dir.join("content.png");
        std::fs::write(&content, patterned_png(target_w, target_h)).unwrap();
        // Xvfb RandR cannot shrink a CRTC below its initial screen, so the
        // confined Studio framebuffer is created at the EXACT profile geometry.
        let screen = format!("{target_w}x{target_h}x24");
        let xvfb = ChildGuard(
            Command::new("Xvfb")
                .args([&display, "-screen", "0", &screen, "-ac", "-nolisten", "tcp"])
                .env_remove("WAYLAND_DISPLAY")
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .expect("spawn private Xvfb"),
        );
        wait_for_socket(&display);
        // Paint non-blank content INSIDE the private Xvfb with a persistent
        // X11 client (like a live Studio window), then grab exactly one frame.
        let painter_script = dir.join("paint_x11.py");
        std::fs::write(&painter_script, PAINTER_PY).unwrap();
        let painter = ChildGuard(
            Command::new("python3")
                .arg(&painter_script)
                .args([&display, &target_w.to_string(), &target_h.to_string()])
                .env("DISPLAY", &display)
                .env_remove("WAYLAND_DISPLAY")
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::from(std::fs::File::create(dir.join("painter.err")).unwrap()))
                .spawn()
                .expect("spawn libX11 painter"),
        );
        std::thread::sleep(std::time::Duration::from_millis(500));
        let (bytes, evidence) = capture_device_png_direct(&display, target_w, target_h)
            .unwrap_or_else(|e| panic!("direct capture on {display} failed: {e}"));
        assert_eq!((evidence.width, evidence.height), (target_w, target_h), "{evidence:?}");
        assert_eq!(evidence.magic, "89504e470d0a1a0a");
        assert!(evidence.distinct_colors >= 2, "blank private frame: {evidence:?}");
        let (w, h, rgba) = decode_rgba(&bytes).expect("decode direct PNG");
        assert_eq!((w, h), (target_w, target_h));
        let step = std::cmp::max(1, rgba.len() / 4096);
        assert!(rgba.iter().step_by(step).any(|p| p[0] > 200 && p[1] > 100), "content missing");
        let info = device_capture_info(&bytes, 0, 0, target_w, target_h);
        assert_eq!(info["matches_profile"], true, "{info}");
        drop(painter);
        drop(xvfb);
    }
}

#[cfg(unix)]
#[test]
fn undersized_private_xvfb_fails_closed_instead_of_faking_a_profile() {
    let display = openro_rs::studio_confinement::allocate_private_display(":153");
    assert!(!openro_rs::studio_confinement::x11_socket_exists(&display));
    let xvfb = ChildGuard(
        Command::new("Xvfb")
            .args([&display, "-screen", "0", "800x600x24", "-ac", "-nolisten", "tcp"])
            .env("DISPLAY", &display)
            .env_remove("WAYLAND_DISPLAY")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .expect("spawn undersized private Xvfb"),
    );
    wait_for_socket(&display);
    let err = capture_device_png_direct(&display, 1920, 1080)
        .expect_err("800x600 Xvfb must not produce 1920x1080 device proof");
    assert!(
        err.contains("could not size private Xvfb") || err.contains("not the required"),
        "unclear fail-closed error: {err}"
    );
    drop(xvfb);
}

#[test]
#[cfg(unix)]
fn host_display_is_refused_for_device_capture() {
    let host = std::env::var("DISPLAY").unwrap_or_else(|_| ":0".into());
    let err = openro_rs::studio_embed::require_private_x11_display(&host).unwrap_err();
    assert!(err.contains("private Xvfb") || err.contains("host display"), "{err}");
    let err = capture_device_png_direct(":0", 1920, 1080).unwrap_err();
    assert!(!err.is_empty());
}

// Keep serde_json used in this test module for structured diagnostics.
#[allow(dead_code)]
fn diagnostic() -> serde_json::Value {
    json!({ "suite": "v1.44.0-device-png" })
}
