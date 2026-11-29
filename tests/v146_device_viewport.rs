//! OpenRO v1.46.0 Subagent B: clean full-viewport confined Studio device
//! capture. Deterministic and offline — pure crop math, readiness/modal
//! polling, Play-mode overlay suppression and provenance gates. No live Studio
//! is spawned; every assertion is against real PNG bytes or production-side
//! decisions.

use openro_rs::playtest::{
    device_capture_gate, device_capture_info, edit_mode_overlays_suppressed,
    parse_device_viewport_rect, poll_studio_capture_ready, studio_capture_readiness,
    verify_device_png_evidence,
};
use openro_rs::png_io::{decode_rgba, encode_rgba};
use openro_rs::studio_embed::{
    capture_exact_viewport_png, convert_capture_to_png_at, crop_device_viewport_png,
    framebuffer_geometry_for_rect, png_dimensions, stamp_device_png_provenance,
    validate_device_viewport_rect, DeviceViewportRect,
};
use serde_json::json;
#[cfg(unix)]
use std::process::{Child, Command, Stdio};

/// Deterministic patterned frame: every pixel is unique by (x,y), so any
/// scaling, padding or wrong-offset crop is detectable by comparing pixels.
fn frame(w: u32, h: u32) -> Vec<u8> {
    let mut px = vec![[0u8, 0, 0, 255]; (w as usize) * (h as usize)];
    for y in 0..h {
        for x in 0..w {
            px[y as usize * w as usize + x as usize] =
                [(x % 256) as u8, (y % 256) as u8, ((x + y) % 256) as u8, 255];
        }
    }
    encode_rgba(w, h, &px)
}

fn px_at(bytes: &[u8], w: u32, x: u32, y: u32) -> [u8; 4] {
    let (_, _, rgba) = decode_rgba(bytes).expect("decodable PNG");
    rgba[y as usize * w as usize + x as usize]
}

fn err_text<T>(res: Result<T, String>) -> String {
    match res {
        Ok(_) => panic!("expected rejection, got success"),
        Err(e) => e,
    }
}

#[test]
fn full_viewport_crop_is_exact_and_never_upscales() {
    let raw = frame(844, 390);
    let rect = DeviceViewportRect::full(844, 390);
    assert_eq!(validate_device_viewport_rect(844, 390, rect, 844, 390), Ok(rect));
    let cropped = crop_device_viewport_png(&raw, rect, 844, 390).expect("full crop");
    assert_eq!(png_dimensions(&cropped), Some((844, 390)));
    // 1:1 pixels: no resize filter, no padding, no upscale.
    let (w, h, src) = decode_rgba(&raw).unwrap();
    let (cw, ch, dst) = decode_rgba(&cropped).unwrap();
    assert_eq!((w, h, cw, ch), (844, 390, 844, 390));
    assert_eq!(src, dst, "full-viewport crop changed real framebuffer pixels");
}

#[test]
fn strict_crop_extracts_only_the_rendered_viewport_rectangle() {
    // Studio chrome offsets the rendered viewport inside a larger framebuffer.
    let raw = frame(900, 500);
    let rect = DeviceViewportRect { x: 28, y: 55, width: 844, height: 390 };
    assert_eq!(framebuffer_geometry_for_rect(rect), Ok((872, 445)));
    let cropped = crop_device_viewport_png(&raw, rect, 844, 390).expect("offset crop");
    assert_eq!(png_dimensions(&cropped), Some((844, 390)));
    assert_eq!(px_at(&cropped, 844, 0, 0), px_at(&raw, 900, 28, 55));
    assert_eq!(px_at(&cropped, 844, 10, 10), px_at(&raw, 900, 38, 65));
    assert_eq!(px_at(&cropped, 844, 843, 389), px_at(&raw, 900, 871, 444));
}

#[test]
fn wrong_rect_out_of_bounds_and_upscale_are_all_rejected() {
    // Wrong width: a 917x637 viewport must never become a 1920x1080 profile.
    let wrong = DeviceViewportRect { x: 0, y: 0, width: 917, height: 637 };
    let e = err_text(validate_device_viewport_rect(1920, 1080, wrong, 1920, 1080));
    assert!(e.contains("upscaling"), "wrong rect accepted: {e}");

    // Out-of-bounds: rect extends past the framebuffer; never pad with chrome.
    let oob = DeviceViewportRect { x: 100, y: 100, width: 844, height: 390 };
    let e = err_text(validate_device_viewport_rect(900, 500, oob, 844, 390));
    assert!(e.contains("exceeds framebuffer"), "out-of-bounds rect accepted: {e}");

    // A genuine PNG at the wrong size is never resized into a profile.
    let small = frame(917, 637);
    let e = convert_capture_to_png_at(&small, 1920, 1080).expect_err("upscale must fail");
    assert!(e.contains("917x637"), "unclear upscale rejection: {e}");

    // Coordinate overflow is refused, not wrapped.
    let overflow = DeviceViewportRect { x: u32::MAX, y: 0, width: 844, height: 390 };
    assert!(framebuffer_geometry_for_rect(overflow).is_err());

    // Crop itself applies the same strict validation.
    let raw = frame(844, 390);
    assert!(crop_device_viewport_png(&raw, wrong, 1920, 1080).is_err());
}

#[test]
fn readiness_polling_waits_past_transfer_and_modal_states() {
    let initializing = json!({ "playing": false, "status": "Initializing .rbxlx transfer" });
    let modal = json!({ "playing": true, "modal_open": true });
    let clean_play = json!({ "playing": true, "active_datamodel": "Client" });
    assert!(studio_capture_readiness(&initializing).is_err());
    assert!(studio_capture_readiness(&modal).is_err());
    assert!(studio_capture_readiness(&clean_play).is_ok());

    let states = vec![initializing, modal, clean_play];
    let mut i = 0usize;
    let attempts = poll_studio_capture_ready(
        || {
            let s = states[i].clone();
            i += 1;
            Ok(s)
        },
        3,
    )
    .expect("must become ready once Play is clean");
    assert_eq!(attempts, 3, " capture must wait for the third, modal-free state");
}

#[test]
fn modal_left_open_frame_is_never_captured() {
    let stuck = json!({ "playing": true, "modal_open": true });
    let mut polls = 0u32;
    let e = poll_studio_capture_ready(
        || {
            polls += 1;
            Ok(stuck.clone())
        },
        4,
    )
    .expect_err("a modal-left-open state must never be ready");
    assert!(e.contains("after 4 polls"), "unclear polling failure: {e}");
    assert!(!edit_mode_overlays_suppressed(&stuck));

    // The production gate couples readiness to the direct-capture decision.
    assert_eq!(device_capture_gate(true, Some(":100"), false), false);
    assert_eq!(device_capture_gate(true, Some(":100"), true), true);
    assert_eq!(device_capture_gate(true, None, true), false);
    assert_eq!(device_capture_gate(false, Some(":100"), true), false);
}

#[test]
fn play_mode_overlay_suppression_requires_clean_play() {
    let edit = json!({ "playing": false, "mode": "edit" });
    let brush = json!({
        "playing": true,
        "status": "Brushtool only runs in edit mode :'(",
    });
    let edit_overlay = json!({ "playing": true, "edit_mode_overlay": true });
    let clean = json!({ "mode": "start_play", "active_datamodel": "Client" });
    assert!(!edit_mode_overlays_suppressed(&edit), "edit mode not suppressed");
    assert!(!edit_mode_overlays_suppressed(&brush), "Brushtool overlay not suppressed");
    assert!(!edit_mode_overlays_suppressed(&edit_overlay));
    assert!(edit_mode_overlays_suppressed(&clean), "clean Play state rejected");
}

#[test]
fn strict_crop_keeps_provenance_and_dimension_gates_intact() {
    let raw = frame(900, 500);
    let rect = DeviceViewportRect { x: 28, y: 55, width: 844, height: 390 };
    let cropped = crop_device_viewport_png(&raw, rect, 844, 390).unwrap();

    // An unstamped crop is NOT device proof: no gate was relaxed.
    let e = verify_device_png_evidence(&cropped, 844, 390).unwrap_err();
    assert!(e.contains("provenance"), "unstamped crop passed device gate: {e}");

    let stamped = stamp_device_png_provenance(&cropped).expect("stamp cropped frame");
    let proof = verify_device_png_evidence(&stamped, 844, 390).expect("genuine cropped proof");
    assert_eq!((proof.width, proof.height), (844, 390));
    assert_eq!(proof.provenance, "direct-x11-framebuffer");
    assert_eq!(png_dimensions(&stamped), Some((844, 390)));
    let info = device_capture_info(&stamped, 0, 0, 844, 390);
    assert_eq!(info["matches_profile"], true, "{info}");
    // Stamping stays idempotent and pixel-preserving.
    assert_eq!(stamp_device_png_provenance(&stamped).unwrap(), stamped);
    let (_, _, a) = decode_rgba(&cropped).unwrap();
    let (_, _, b) = decode_rgba(&stamped).unwrap();
    assert_eq!(a, b, "provenance stamping altered crop pixels");
}

#[test]
fn viewport_rect_json_parsing_is_strict() {
    let good = json!({ "x": 28, "y": 55, "width": 844, "height": 390 });
    assert_eq!(
        parse_device_viewport_rect(&good).unwrap(),
        DeviceViewportRect { x: 28, y: 55, width: 844, height: 390 }
    );
    let negative = json!({ "x": -1, "y": 0, "width": 844, "height": 390 });
    assert!(parse_device_viewport_rect(&negative).is_err());
    let missing = json!({ "x": 0, "y": 0, "width": 844 });
    assert!(parse_device_viewport_rect(&missing).is_err());
    let huge = json!({ "x": 0, "y": 0, "width": 4294967296u64, "height": 390 });
    assert!(parse_device_viewport_rect(&huge).is_err());
}

#[cfg(unix)]
struct ChildGuard(Child);
#[cfg(unix)]
impl Drop for ChildGuard {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

/// Real framebuffer proof: a private Xvfb larger than the device profile (as
/// Studio chrome makes it), a persistent X11 client painting a viewport-shaped
/// rectangle at a chrome offset, and a genuine x11grab PNG cropped 1:1 to that
/// exact rectangle before provenance stamping. No Studio, no upscale.
#[cfg(unix)]
#[test]
fn real_framebuffer_crop_yields_exact_profile_without_upscaling() {
    let display = openro_rs::studio_confinement::allocate_private_display(":154");
    assert!(!openro_rs::studio_confinement::x11_socket_exists(&display), "display busy: {display}");
    let scratch = {
        let base = std::env::var("CARGO_TARGET_DIR")
            .map(std::path::PathBuf::from)
            .unwrap_or_else(|_| std::path::PathBuf::from("target"));
        let d = base.join("v146-device-tests").join(format!("{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    };
    let xvfb = ChildGuard(
        Command::new("Xvfb")
            .args([&display, "-screen", "0", "900x500x24", "-ac", "-nolisten", "tcp"])
            .env_remove("WAYLAND_DISPLAY")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .expect("spawn private Xvfb"),
    );
    for _ in 0..30 {
        if openro_rs::studio_confinement::x11_socket_exists(&display) {
            break;
        }
        std::thread::sleep(std::time::Duration::from_millis(100));
    }
    assert!(openro_rs::studio_confinement::x11_socket_exists(&display), "Xvfb socket missing");
    let _ = &xvfb;

    let script = scratch.join("paint_viewport.py");
    let painter_source = r#"import ctypes, sys, time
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
x.XCreateSimpleWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_ulong]
x.XCreateSimpleWindow.restype = ctypes.c_ulong
win = x.XCreateSimpleWindow(d, r, 0, 0, 900, 500, 0, 0x112233, 0x112233)
x.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x.XMapWindow(d, win)
x.XCreateGC.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
x.XCreateGC.restype = ctypes.c_void_p
gc = x.XCreateGC(d, win, 0, None)
x.XSetForeground.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
x.XFillRectangle.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
x.XFlush.argtypes = [ctypes.c_void_p]
x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
x.XSetForeground(d, gc, 0x112233)
x.XFillRectangle(d, win, gc, 0, 0, 900, 500)
x.XSetForeground(d, gc, 0xCDA245)
x.XFillRectangle(d, win, gc, 28, 55, 844, 390)
x.XFlush(d)
x.XSync(d, 0)
while True:
    x.XFlush(d)
    x.XSync(d, 0)
    time.sleep(0.05)
"#;
    std::fs::write(&script, painter_source).unwrap();
    let painter = ChildGuard(
        Command::new("python3")
            .arg(&script)
            .arg(&display)
            .env_remove("WAYLAND_DISPLAY")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .expect("spawn libX11 painter"),
    );
    let _ = &painter;
    std::thread::sleep(std::time::Duration::from_millis(600));

    let raw = capture_exact_viewport_png(&display, 900, 500).expect("real x11grab frame");
    assert_eq!(png_dimensions(&raw), Some((900, 500)));
    let rect = DeviceViewportRect { x: 28, y: 55, width: 844, height: 390 };
    let cropped = crop_device_viewport_png(&raw, rect, 844, 390).expect("strict crop");
    assert_eq!(png_dimensions(&cropped), Some((844, 390)));
    let stamped = stamp_device_png_provenance(&cropped).expect("stamp real crop");
    let proof = verify_device_png_evidence(&stamped, 844, 390).expect("real cropped proof");
    assert_eq!(proof.provenance, "direct-x11-framebuffer");
    // Every cropped pixel must be the exact framebuffer pixel at its rect
    // offset — proof of a 1:1 copy from real x11grab bytes, not a rescale.
    let (_, _, raw_rgba) = decode_rgba(&raw).unwrap();
    let (_, _, cropped_rgba) = decode_rgba(&cropped).unwrap();
    for (i, pixel) in cropped_rgba.iter().enumerate() {
        let x = i % 844;
        let y = i / 844;
        let expected = raw_rgba[(55 + y) * 900 + 28 + x];
        assert_eq!(*pixel, expected, "crop altered real framebuffer pixel ({x},{y})");
    }
    assert_eq!(cropped_rgba[0], [0xCD, 0xA2, 0x45, 255], "wrong viewport rectangle");
    assert_eq!(px_at(&raw, 900, 0, 0), [0x11, 0x22, 0x33, 255], "background outside rect");
}
