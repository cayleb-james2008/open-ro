//! OpenRO v1.53.0 B5: exact Studio viewport capture gates.
//!
//! Five planted-bug gates (named v153_*) pin the byte-strict device evidence rules:
//! a viewport that is not the profile, a JPEG under a .png name, an IHDR mismatch, a
//! PlayPending frame, and a capture without the direct-X11 stamp. The remaining tests
//! cover the new X11 viewport location and crop. No live Studio, no secrets, no /tmp.

use openro_rs::playtest::{
    await_studio_verify_readiness, device_capture_info,
    device_profile_pass, device_viewport_matches_profile, parse_camera_viewport,
    readiness_before_verification, studio_verify_readiness, verify_device_png_evidence,
    viewport_evidence_verdict, StudioVerifyReadiness,
};
use openro_rs::png_io::{decode_rgba, encode_rgba};
use openro_rs::studio_embed::{
    device_xvfb_headroom, png_dimensions, stamp_device_png_provenance,
    top_level_size_for_viewport, validate_device_viewport_rect, DeviceViewportRect,
    DEVICE_XVFB_HEADROOM,
};
use serde_json::json;

const DESKTOP: [u32; 2] = [1920, 1080];
const PHONE: [u32; 2] = [844, 390];

/// A non-blank frame: two opaque colours in 64 px blocks.
fn frame_pixels(w: u32, h: u32) -> Vec<[u8; 4]> {
    let mut px = Vec::with_capacity(w as usize * h as usize);
    for y in 0..h {
        for x in 0..w {
            let on = ((x / 64) + (y / 64)) % 2 == 0;
            px.push(if on { [0xCD, 0xA2, 0x45, 0xFF] } else { [0x11, 0x22, 0x33, 0xFF] });
        }
    }
    px
}

/// A lossless PNG carrying the direct-X11 provenance chunk (what a genuine capture is).
fn direct_png(w: u32, h: u32) -> Vec<u8> {
    stamp_device_png_provenance(&encode_rgba(w, h, &frame_pixels(w, h))).expect("stamp provenance")
}

/// The same pixels with no provenance chunk (a re-encoded or hand-made PNG).
fn unstamped_png(w: u32, h: u32) -> Vec<u8> {
    encode_rgba(w, h, &frame_pixels(w, h))
}

/// JPEG SOI + JFIF APP0 + EOI. Only the magic has to be right for detection.
fn jpeg_bytes() -> Vec<u8> {
    vec![
        0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, b'J', b'F', b'I', b'F', 0x00, 0x01, 0x01, 0x00,
        0x00, 0x01, 0x00, 0x01, 0x00, 0x00, 0xFF, 0xD9,
    ]
}

/// A readiness verdict as produced by a genuinely satisfied live Play gate.
fn live_ready() -> StudioVerifyReadiness {
    StudioVerifyReadiness {
        satisfied: true,
        state: "Playing".to_string(),
        active_datamodel: Some("Client".to_string()),
        polls: 1,
        rendered_frame: true,
        error: None,
    }
}

/// Planted bug: viewport_evidence_verdict forces camera_matches = true.
#[test]
fn v153_917x616_viewport_is_rejected_for_1920x1080_profile() {
    let png = direct_png(1920, 1080);
    let verdict = viewport_evidence_verdict(Some([917, 616]), DESKTOP, &png);
    assert!(!verdict.camera_matches, "917x616 Camera.ViewportSize matched 1920x1080: {verdict:?}");
    assert!(!verdict.both_match, "{verdict:?}");
    assert!(verdict.png_evidence_ok, "the PNG itself is genuine; only the viewport is wrong");
    let err = readiness_before_verification(&live_ready(), false, &png, DESKTOP, Some([917, 616]))
        .expect_err("917x616 viewport accepted for the desktop profile");
    assert!(err.contains("Camera.ViewportSize"), "{err}");
    let wrong = json!({ "width": 917, "height": 616 });
    assert!(!device_viewport_matches_profile(&wrong, 1920, 1080));
    assert!(!device_profile_pass(true, true, true, None, device_viewport_matches_profile(&wrong, 1920, 1080)));
}

/// Planted bug: the PNG magic check in verify_device_png_evidence is skipped.
#[test]
fn v153_jpeg_renamed_png_is_rejected() {
    let jpeg = jpeg_bytes();
    let (_mime, extension) = openro_rs::assets::detect_image_mime(&jpeg).expect("JPEG magic detected");
    assert_ne!(extension, "png", "a JPEG must never be classed as a PNG");
    let err = verify_device_png_evidence(&jpeg, 1920, 1080).expect_err("JPEG accepted as device PNG");
    assert!(err.contains("PNG magic"), "must fail on the magic check itself, not by accident: {err}");
    let info = device_capture_info(&jpeg, 1920, 1080, 1920, 1080);
    assert_eq!(info["matches_profile"], json!(false), "{info}");
    assert!(readiness_before_verification(&live_ready(), false, &jpeg, DESKTOP, Some(DESKTOP)).is_err());
}

/// Planted bug: the IHDR width/height comparison in verify_device_png_evidence is skipped.
#[test]
fn v153_ihdr_mismatch_is_rejected() {
    let png = direct_png(1920, 1080);
    assert_eq!(png_dimensions(&png), Some((1920, 1080)));
    let err = verify_device_png_evidence(&png, 844, 390).expect_err("1920x1080 PNG accepted for 844x390");
    assert!(err.contains("not the required 844x390"), "{err}");
    let verdict = viewport_evidence_verdict(Some(PHONE), PHONE, &png);
    assert!(!verdict.png_dimensions_match, "{verdict:?}");
    assert!(!verdict.png_evidence_ok, "{verdict:?}");
    assert!(readiness_before_verification(&live_ready(), false, &png, PHONE, Some(PHONE)).is_err());
}

/// Planted bug: studio_verify_readiness skips the rendered-frame requirement.
#[test]
fn v153_playpending_frame_is_rejected() {
    let play_pending = json!({ "playing": true, "mode": "play", "active_datamodel": "Client", "state": "PlayPending" });
    let err = studio_verify_readiness(&play_pending).expect_err("PlayPending without a frame signal passed");
    assert!(err.contains("rendered frame"), "{err}");
    let edit = json!({ "playing": false, "mode": "edit", "state": "PlayPending" });
    assert!(studio_verify_readiness(&edit).is_err(), "edit-mode PlayPending passed");
    let verdict = await_studio_verify_readiness(|| Ok(play_pending.clone()), 3).expect("bounded poll");
    assert!(!verdict.satisfied, "PlayPending was satisfied: {verdict:?}");
    assert_eq!(verdict.polls, 3);
    // Only an explicit rendered-frame signal unlocks the gate.
    let rendered = json!({ "playing": true, "mode": "play", "active_datamodel": "Client", "state": "Playing", "frame_seq": 7 });
    assert!(studio_verify_readiness(&rendered).is_ok());
}

/// Planted bug: the direct-X11 provenance check in verify_device_png_evidence is skipped.
#[test]
fn v153_capture_without_direct_x11_stamp_is_rejected() {
    let bare = unstamped_png(1920, 1080);
    assert_eq!(png_dimensions(&bare), Some((1920, 1080)));
    let err = verify_device_png_evidence(&bare, 1920, 1080).expect_err("unstamped PNG accepted as device proof");
    assert!(err.contains("provenance"), "{err}");
    let verdict = viewport_evidence_verdict(Some(DESKTOP), DESKTOP, &bare);
    assert!(!verdict.png_provenance_match, "{verdict:?}");
    assert!(!verdict.png_evidence_ok, "{verdict:?}");
    assert!(readiness_before_verification(&live_ready(), false, &bare, DESKTOP, Some(DESKTOP)).is_err());
    // The stamped twin of the same pixels is the only accepted form.
    assert!(verify_device_png_evidence(&direct_png(1920, 1080), 1920, 1080).is_ok());
}

#[test]
fn v153_probe_picks_exactly_one_viewport_and_fails_closed() {
    use openro_rs::studio_embed::parse_viewport_probe;
    let one = json!({ "root": 1, "windows": [
        { "id": 10, "x": 0, "y": 0, "w": 2560, "h": 1600, "map": 2, "top": 10 },
        { "id": 11, "x": 300, "y": 200, "w": 1920, "h": 1080, "map": 2, "top": 10 },
        { "id": 12, "x": 0, "y": 0, "w": 1920, "h": 1080, "map": 0, "top": 12 }
    ] })
    .to_string();
    let hit = parse_viewport_probe(&one, 1920, 1080).expect("one mapped viewport");
    assert_eq!(hit.window, 11);
    assert_eq!(hit.rect, DeviceViewportRect { x: 300, y: 200, width: 1920, height: 1080 });
    assert_eq!(hit.top_level, 10);
    assert_eq!(hit.top_level_size, (2560, 1600));
    // Two different rectangles of the same size: the crop would be a guess.
    let two = json!({ "windows": [
        { "id": 11, "x": 300, "y": 200, "w": 1920, "h": 1080, "map": 2, "top": 10 },
        { "id": 13, "x": 0, "y": 0, "w": 1920, "h": 1080, "map": 2, "top": 10 }
    ] })
    .to_string();
    assert!(parse_viewport_probe(&two, 1920, 1080).is_err(), "ambiguous viewport accepted");
    // No window of the requested size: fail closed and name the required profile.
    let err = parse_viewport_probe(&one, 844, 390).expect_err("no 844x390 viewport exists");
    assert!(err.contains("844x390"), "{err}");
}

#[test]
fn v153_top_level_resize_keeps_measured_chrome_inside_headroom() {
    assert_eq!(top_level_size_for_viewport((2300, 1300), (1900, 1000), (1920, 1080)), Ok((2320, 1380)));
    assert_eq!(top_level_size_for_viewport((2300, 1300), (1900, 1000), (844, 390)), Ok((1244, 690)));
    assert!(top_level_size_for_viewport((2300, 1300), (1900, 1000), (2500, 1500)).is_err(), "exceeded headroom");
    assert!(top_level_size_for_viewport((800, 600), (917, 616), (1920, 1080)).is_err(), "top smaller than viewport");
}

#[test]
fn v153_xvfb_headroom_holds_both_profiles_and_refuses_oversize() {
    assert_eq!(device_xvfb_headroom(1920, 1080), Ok(DEVICE_XVFB_HEADROOM));
    assert_eq!(device_xvfb_headroom(844, 390), Ok(DEVICE_XVFB_HEADROOM));
    assert!(device_xvfb_headroom(2600, 1080).is_err());
    assert!(device_xvfb_headroom(0, 390).is_err());
}

#[test]
fn v153_camera_viewport_parser_requires_integer_size() {
    assert_eq!(parse_camera_viewport(&json!({ "viewport": { "width": 1920, "height": 1080 } })), Some((1920, 1080)));
    assert_eq!(parse_camera_viewport(&json!({ "width": 844, "height": 390 })), Some((844, 390)));
    assert_eq!(parse_camera_viewport(&json!({ "viewport": { "width": 1920 } })), None);
    assert_eq!(parse_camera_viewport(&json!({ "viewport": { "width": -1, "height": 1080 } })), None);
}

#[test]
fn v153_rect_crop_must_be_exact_profile_inside_framebuffer() {
    let ok = DeviceViewportRect { x: 300, y: 200, width: 1920, height: 1080 };
    assert_eq!(validate_device_viewport_rect(2560, 1600, ok, 1920, 1080), Ok(ok));
    let small = DeviceViewportRect { x: 0, y: 0, width: 917, height: 616 };
    assert!(validate_device_viewport_rect(2560, 1600, small, 1920, 1080).is_err(), "917x616 stretched");
    let out = DeviceViewportRect { x: 700, y: 700, width: 1920, height: 1080 };
    assert!(validate_device_viewport_rect(2560, 1600, out, 1920, 1080).is_err(), "out of bounds");
}

// --- real private-Xvfb test: fake Studio, no real Studio, pixel-exact crop ---

#[cfg(unix)]
mod x11 {
    use super::*;
    use openro_rs::playtest::capture_device_png_direct;
    use openro_rs::studio_embed::{
        calibrate_studio_viewport, probe_viewport_window, DEVICE_CALIBRATION_STEPS,
    };
    use std::path::{Path, PathBuf};
    use std::process::{Child, Command, Stdio};
    use std::time::Duration;

    /// Fake Studio on a private Xvfb. A 2000x1200 top-level (colour 112233) holds the 3D
    /// viewport child at (40,60). Studio's chrome takes 80x120, so the viewport is always the
    /// top-level minus that chrome, and it is re-laid out whenever the top-level changes. The
    /// viewport is painted in two colours (top half CDA245, bottom half 3366AA). Every change
    /// of its Camera.ViewportSize is written to the report file, the only thing the test reads.
    const FAKE_STUDIO_PY: &str = r#"import ctypes, os, sys, time
x = ctypes.CDLL("libX11.so.6")
VP = ctypes.c_void_p
UL = ctypes.c_ulong
U = ctypes.c_uint
I = ctypes.c_int
x.XOpenDisplay.argtypes = [ctypes.c_char_p]
x.XOpenDisplay.restype = VP
x.XDefaultScreen.argtypes = [VP]
x.XDefaultScreen.restype = I
x.XRootWindow.argtypes = [VP, I]
x.XRootWindow.restype = UL
x.XCreateSimpleWindow.argtypes = [VP, UL, I, I, U, U, U, UL, UL]
x.XCreateSimpleWindow.restype = UL
x.XMapWindow.argtypes = [VP, UL]
x.XCreateGC.argtypes = [VP, UL, ctypes.c_ulong, VP]
x.XCreateGC.restype = VP
x.XSetForeground.argtypes = [VP, VP, UL]
x.XFillRectangle.argtypes = [VP, UL, VP, I, I, U, U]
x.XMoveResizeWindow.argtypes = [VP, UL, I, I, U, U]
x.XGetGeometry.argtypes = [VP, UL, ctypes.POINTER(UL), ctypes.POINTER(I), ctypes.POINTER(I), ctypes.POINTER(U), ctypes.POINTER(U), ctypes.POINTER(U), ctypes.POINTER(U)]
x.XGetGeometry.restype = I
x.XFlush.argtypes = [VP]
x.XSync.argtypes = [VP, I]
display_name = sys.argv[1].encode()
report = sys.argv[2]
CHROME_W, CHROME_H, VIEW_X, VIEW_Y = 80, 120, 40, 60
dpy = x.XOpenDisplay(display_name)
if not dpy:
    sys.exit("no display")
root = x.XRootWindow(dpy, x.XDefaultScreen(dpy))
top = x.XCreateSimpleWindow(dpy, root, 0, 0, 2000, 1200, 0, 0x112233, 0x112233)
view = x.XCreateSimpleWindow(dpy, top, VIEW_X, VIEW_Y, 2000 - CHROME_W, 1200 - CHROME_H, 0, 0xCDA245, 0xCDA245)
x.XMapWindow(dpy, top)
x.XMapWindow(dpy, view)
gc = x.XCreateGC(dpy, view, 0, None)
x.XSync(dpy, 0)
last = None
while True:
    rt = UL(0)
    tx, ty, tw, th, bw, dp = I(0), I(0), U(0), U(0), U(0), U(0)
    x.XGetGeometry(dpy, top, ctypes.byref(rt), ctypes.byref(tx), ctypes.byref(ty), ctypes.byref(tw), ctypes.byref(th), ctypes.byref(bw), ctypes.byref(dp))
    vw = max(1, tw.value - CHROME_W)
    vh = max(1, th.value - CHROME_H)
    x.XMoveResizeWindow(dpy, view, VIEW_X, VIEW_Y, vw, vh)
    x.XSetForeground(dpy, gc, 0xCDA245)
    x.XFillRectangle(dpy, view, gc, 0, 0, vw, vh // 2)
    x.XSetForeground(dpy, gc, 0x3366AA)
    x.XFillRectangle(dpy, view, gc, 0, vh // 2, vw, vh - vh // 2)
    x.XFlush(dpy)
    x.XSync(dpy, 0)
    now = "%d %d\n" % (vw, vh)
    if now != last:
        tmp = report + ".tmp"
        with open(tmp, "w") as f:
            f.write(now)
        os.replace(tmp, report)
        last = now
    time.sleep(0.05)
"#;

    struct Owned(Child);
    impl Drop for Owned {
        fn drop(&mut self) {
            let _ = self.0.kill();
            let _ = self.0.wait();
        }
    }

    fn scratch(tag: &str) -> PathBuf {
        let base = std::env::var("CARGO_TARGET_DIR").map(PathBuf::from).unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
        let dir = base.join("v153-viewport-tests").join(format!("{tag}-{}", std::process::id()));
        std::fs::create_dir_all(&dir).expect("scratch dir");
        dir
    }

    /// Camera.ViewportSize as fake Studio reports it.
    fn read_viewport_file(path: &Path) -> Result<(u32, u32), String> {
        let text = std::fs::read_to_string(path).map_err(|e| format!("viewport report unreadable: {e}"))?;
        let mut nums = text.split_whitespace().map(|n| n.parse::<u32>());
        match (nums.next(), nums.next()) {
            (Some(Ok(w)), Some(Ok(h))) => Ok((w, h)),
            _ => Err(format!("viewport report malformed: {text:?}")),
        }
    }

    fn wait_for_report(path: &Path) -> (u32, u32) {
        for _ in 0..100 {
            if let Ok(v) = read_viewport_file(path) {
                return v;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        panic!("fake Studio never reported its viewport");
    }

    /// The crop must start on the viewport, split at height/2, and never show chrome.
    fn assert_two_colour_viewport(rgba: &[[u8; 4]], w: u32, h: u32) {
        let top: &[u8] = &[0xCD, 0xA2, 0x45];
        let bottom: &[u8] = &[0x33, 0x66, 0xAA];
        let row = |y: u32| rgba[y as usize * w as usize][..3].to_vec();
        let split = h / 2;
        assert_eq!(row(0), top, "row 0 is not the viewport's first colour");
        assert_eq!(row(split - 1), top, "last top-half row is wrong");
        assert_eq!(row(split), bottom, "first bottom-half row is wrong");
        assert_eq!(row(h - 1), bottom, "last row is wrong");
        assert_ne!(row(0), vec![0x11, 0x22, 0x33], "crop picked up the Studio top-level chrome");
    }

    #[test]
    fn v153_private_xvfb_calibration_probe_and_crop_are_pixel_exact() {
        let display = openro_rs::studio_confinement::allocate_private_display(":160");
        assert!(!openro_rs::studio_confinement::x11_socket_exists(&display), "display in use: {display}");
        let _xvfb = Owned(
            Command::new("Xvfb")
                .args([&display, "-screen", "0", "2560x1600x24", "-ac", "-nolisten", "tcp"])
                .env_remove("WAYLAND_DISPLAY")
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .expect("spawn private Xvfb"),
        );
        for _ in 0..50 {
            if openro_rs::studio_confinement::x11_socket_exists(&display) {
                break;
            }
            std::thread::sleep(Duration::from_millis(100));
        }
        let dir = scratch("studio");
        let script = dir.join("fake_studio.py");
        let report = dir.join("camera-viewport.txt");
        std::fs::write(&script, FAKE_STUDIO_PY).expect("write fake Studio");
        let _studio = Owned(
            Command::new("python3")
                .arg(&script)
                .arg(&display)
                .arg(&report)
                .env_remove("WAYLAND_DISPLAY")
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .expect("spawn fake Studio"),
        );
        // Fake Studio starts with a 1920x1080 viewport inside its 2000x1200 window.
        assert_eq!(wait_for_report(&report), (1920, 1080));
        let read = || read_viewport_file(&report);

        // Desktop profile as it stands: located by geometry, cropped 1:1.
        let desktop = probe_viewport_window(&display, 1920, 1080).expect("desktop viewport located");
        assert_eq!(desktop.rect, DeviceViewportRect { x: 40, y: 60, width: 1920, height: 1080 });
        assert_eq!(desktop.top_level_size, (2000, 1200));
        let (png, ev) = capture_device_png_direct(&display, 1920, 1080).expect("desktop crop");
        assert_eq!((ev.width, ev.height), (1920, 1080));
        assert_eq!(ev.provenance, "direct-x11-framebuffer");
        let (w, h, rgba) = decode_rgba(&png).expect("decode desktop crop");
        assert_eq!((w, h), (1920, 1080));
        assert_two_colour_viewport(&rgba, w, h);

        // Calibration runs the real loop: read, locate by geometry, resize by the measured
        // chrome, wait for Studio to re-lay out, read again. 1920x1080 must become 844x390.
        let resized = calibrate_studio_viewport(&display, (844, 390), read, DEVICE_CALIBRATION_STEPS)
            .expect("calibrated to 844x390");
        assert!(resized, "a resize was required to move 1920x1080 to 844x390");
        assert_eq!(read_viewport_file(&report), Ok((844, 390)));
        let phone = probe_viewport_window(&display, 844, 390).expect("phone viewport located");
        assert_eq!(phone.rect, DeviceViewportRect { x: 40, y: 60, width: 844, height: 390 });
        assert_eq!(phone.top_level_size, (924, 510), "top-level must keep the measured 80x120 chrome");

        // Fail closed: a target the headroom cannot hold is refused before any resize.
        let err = calibrate_studio_viewport(&display, (2850, 1750), read, DEVICE_CALIBRATION_STEPS)
            .expect_err("oversize target accepted");
        assert!(err.contains("does not fit"), "{err}");
        assert_eq!(read_viewport_file(&report), Ok((844, 390)), "a refused target must not resize");

        // Fail closed: a reading that no window matches is refused.
        let err = calibrate_studio_viewport(&display, (844, 390), || Ok((500, 300)), DEVICE_CALIBRATION_STEPS)
            .expect_err("unmatched reading accepted");
        assert!(err.contains("500x300"), "{err}");

        // Genuine capture of the calibrated phone viewport: 844x390, cropped 1:1.
        let (png, ev) = capture_device_png_direct(&display, 844, 390).expect("phone crop");
        assert_eq!((ev.width, ev.height), (844, 390));
        assert_eq!(ev.provenance, "direct-x11-framebuffer");
        let (w, h, rgba) = decode_rgba(&png).expect("decode phone crop");
        assert_eq!((w, h), (844, 390));
        assert_two_colour_viewport(&rgba, w, h);
    }
}

#[test]
fn v153_probe_resolves_wine_override_proxy_to_real_roblox_studio_window() {
    use openro_rs::studio_embed::{parse_viewport_probe, TransferOptions};

    // Exact Wine/Vinegar window topology observed on private Xvfb :111:
    // viewport window 14680708 (917x616 at 3,182) sits under a 1x1 override_redirect=1
    // Wine proxy parent (14680101), while the real resizable Studio frame is mapped
    // top-level window 16777221 (1280x870 at 77,30, override=0, transient=0).
    let wine_probe = json!({
        "root": 100,
        "windows": [
            { "id": 14680101, "x": 0, "y": 0, "w": 1, "h": 1, "map": 2, "override": 1, "transient": 0, "name": "", "top": 14680101 },
            { "id": 14680708, "x": 3, "y": 182, "w": 917, "h": 616, "map": 2, "override": 0, "transient": 0, "name": "", "top": 14680101 },
            { "id": 16777220, "x": 0, "y": 0, "w": 1024, "h": 768, "map": 2, "override": 0, "transient": 16777221, "name": "Roblox Studio Dialog", "top": 16777220 },
            { "id": 16777221, "x": 77, "y": 30, "w": 1280, "h": 870, "map": 2, "override": 0, "transient": 0, "name": "break-and-steal-an-anime-egg.rbxlx - Roblox Studio", "top": 16777221 },
            { "id": 16777222, "x": 0, "y": 0, "w": 1400, "h": 950, "map": 2, "override": 0, "transient": 0, "name": "Other Window", "top": 16777222 }
        ]
    })
    .to_string();

    let hit = parse_viewport_probe(&wine_probe, 917, 616).expect("Wine proxy resolved to real Studio top-level");
    assert_eq!(hit.window, 14680708);
    assert_eq!(hit.rect, DeviceViewportRect { x: 3, y: 182, width: 917, height: 616 });
    assert_eq!(hit.top_level, 16777221);
    assert_eq!(hit.top_level_size, (1280, 870));

    // Measured chrome (363x254) added to 1920x1080 must fit inside 2880x1800 headroom.
    assert_eq!(DEVICE_XVFB_HEADROOM, (2880, 1800));
    assert_eq!(
        top_level_size_for_viewport(hit.top_level_size, (917, 616), (1920, 1080)),
        Ok((2283, 1334))
    );
    // Live Edit mode with Asset Manager + Explorer open (647x254 chrome) also fits 2880x1800!
    assert_eq!(
        top_level_size_for_viewport((1280, 891), (633, 637), (1920, 1080)),
        Ok((2567, 1334))
    );
    assert_eq!(
        top_level_size_for_viewport((1280, 891), (633, 637), (844, 390)),
        Ok((1491, 644))
    );
    let defaults = TransferOptions::default();
    assert_eq!((defaults.width, defaults.height), DEVICE_XVFB_HEADROOM);
}

#[test]
fn v153_probe_resolves_reparented_studio_window_and_wm_guard_refuses_invalid_display() {
    use openro_rs::studio_confinement::ensure_private_display_wm;
    use openro_rs::studio_embed::parse_viewport_probe;

    let reparented_probe = json!({
        "root": 100,
        "windows": [
            { "id": 14680101, "x": 0, "y": 0, "w": 1, "h": 1, "map": 2, "override": 1, "transient": 0, "name": "", "top": 14680101 },
            { "id": 14680663, "x": 286, "y": 182, "w": 633, "h": 637, "map": 2, "override": 0, "transient": 0, "name": "", "top": 14680101 },
            { "id": 9000001, "x": 0, "y": 0, "w": 1296, "h": 920, "map": 2, "override": 0, "transient": 0, "name": "", "top": 9000001 },
            { "id": 18874373, "x": 8, "y": 24, "w": 1280, "h": 891, "map": 2, "override": 0, "transient": 0, "name": "C:\\users\\cayleb\\Documents\\OpenRO\\break-and-steal-an-anime-egg.rbxlx - Roblox Studio", "top": 9000001 }
        ]
    })
    .to_string();

    let hit = parse_viewport_probe(&reparented_probe, 633, 637).expect("WM-reparented Studio window resolved");
    assert_eq!(hit.top_level, 18874373);
    assert_eq!(hit.top_level_size, (1280, 891));
    assert_eq!(hit.rect, DeviceViewportRect { x: 294, y: 206, width: 633, height: 637 });

    // Exact :113 xfwm4 58px titlebar offset case: proxy 16777253 at (0,0), viewport
    // 16777788 at (3,182), real Studio 20971525 reparented inside frame 2097696 at (0,58).
    let xfwm4_113 = json!({
        "root": 100,
        "windows": [
            { "id": 16777253, "x": 0, "y": 0, "w": 1, "h": 1, "map": 2, "override": 1, "transient": 0, "name": "", "top": 16777253 },
            { "id": 16777788, "x": 3, "y": 182, "w": 1920, "h": 1080, "map": 2, "override": 0, "transient": 0, "name": "", "top": 16777253 },
            { "id": 2097696, "x": 0, "y": 0, "w": 2283, "h": 1392, "map": 2, "override": 0, "transient": 0, "name": "", "top": 2097696 },
            { "id": 20971525, "x": 0, "y": 58, "w": 2283, "h": 1334, "map": 2, "override": 0, "transient": 0, "name": "C:\\users\\cayleb\\Documents\\OpenRO\\break-and-steal-an-anime-egg.rbxlx - Roblox Studio", "top": 2097696 }
        ]
    })
    .to_string();
    let hit_113 = parse_viewport_probe(&xfwm4_113, 1920, 1080).expect("xfwm4 titlebar offset applied");
    assert_eq!(hit_113.top_level, 20971525);
    assert_eq!(hit_113.rect, DeviceViewportRect { x: 3, y: 240, width: 1920, height: 1080 });
    assert!(!ensure_private_display_wm("not-a-display"));
    if let Ok(host) = std::env::var("DISPLAY") {
        if !host.trim().is_empty() {
            assert!(!ensure_private_display_wm(host.trim()));
        }
    }
}
