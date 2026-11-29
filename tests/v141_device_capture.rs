//! v1.41.0 lead integration: device verification evidence must be a real PNG
//! at the exact profile resolution. Observed defect: JPEG bytes with 633x637 /
//! 917x637 pixels were stored as `studio-device-*.png` and reported as PASS.

use openro_rs::playtest::device_capture_info;
use openro_rs::png_io::encode_rgba;

fn png(w: u32, h: u32) -> Vec<u8> {
    let px = vec![[40u8, 170, 90, 255]; (w as usize) * (h as usize)];
    encode_rgba(w, h, &px)
}

#[test]
fn real_png_at_exact_profile_is_accepted() {
    let info = device_capture_info(&png(844, 390), 844, 390, 844, 390);
    assert_eq!(info["format"], "image/png");
    assert_eq!(info["extension"], "png");
    assert_eq!(info["width"], 844);
    assert_eq!(info["height"], 390);
    assert_eq!(info["matches_profile"], true, "valid capture rejected: {info}");
}

#[test]
fn jpeg_bytes_can_never_claim_a_png_profile() {
    // A three-byte JPEG magic is enough for the mime gate; frame metadata lies
    // about the size, which is exactly how the old evidence looked.
    let jpeg = vec![0xFF, 0xD8, 0xFF];
    let info = device_capture_info(&jpeg, 844, 390, 844, 390);
    assert_eq!(info["extension"], "jpg");
    assert_eq!(info["matches_profile"], false, "JPEG accepted as PNG: {info}");
    assert!(info["reason"].as_str().unwrap().contains("real PNG"));
}

#[test]
fn wrong_resolution_png_is_rejected() {
    let info = device_capture_info(&png(1, 1), 1, 1, 1920, 1080);
    assert_eq!(info["extension"], "png");
    assert_eq!(info["matches_profile"], false, "1x1 accepted as 1920x1080: {info}");
    assert!(info["reason"].as_str().unwrap().contains("1920x1080"));
}

#[test]
fn ihdr_is_authoritative_over_frame_hints() {
    // The frame struct claims the target size but the real payload is tiny:
    // parsing IHDR must catch the lie instead of trusting metadata.
    let info = device_capture_info(&png(32, 32), 1920, 1080, 1920, 1080);
    assert_eq!(info["width"], 32);
    assert_eq!(info["height"], 32);
    assert_eq!(info["matches_profile"], false, "metadata lie accepted: {info}");
}
