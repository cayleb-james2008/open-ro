//! OpenRO v1.43.0 - deterministic Sober host diagnostics.
//!
//! No host probes, no live launch, no owner display. Every assertion uses an
//! injected binary list, so the "blocked on this host" conclusion is reproducible.

use openro_rs::png_io::encode_rgba;
use openro_rs::sober_runner::{
    detect_crash_dialog, diagnose_host_compositor, gameplay_frame_guard,
    plan_sober_spawn_with_probes, png_size, select_sober_backend_with_present,
    HEADLESS_COMPOSITOR_CANDIDATES, SOBER_BLOCK_MISSING_COMPOSITOR,
    SOBER_COMPOSITOR_INSTALL_HINT, SOBER_WAYLAND_PREFIX,
};
use std::collections::BTreeMap;

/// Exact audited host state: these binaries exist but none is a headless compositor.
fn observed_present() -> Vec<&'static str> {
    vec!["hyprland", "Xwayland", "Xvfb", "xvfb-run"]
}

fn parent_env() -> BTreeMap<String, String> {
    BTreeMap::from([
        ("DISPLAY".to_string(), ":0".to_string()),
        ("WAYLAND_DISPLAY".to_string(), "wayland-1".to_string()),
        ("HOME".to_string(), "/home/openro-test".to_string()),
    ])
}

fn blocked_plan() -> openro_rs::sober_runner::SoberPlan {
    plan_sober_spawn_with_probes(&parent_env(), ":0", "muted", false, true, &observed_present())
}

// ---------------------------------------------------------- structured diagnostic

#[test]
fn missing_compositor_diagnostic_matches_the_observed_host_evidence() {
    let diag = diagnose_host_compositor(&observed_present());
    assert!(diag.missing_headless_compositor);
    assert_eq!(diag.blocked.as_deref(), Some(SOBER_BLOCK_MISSING_COMPOSITOR));
    assert_eq!(diag.blocked.as_deref(), Some("missing_host_compositor"));
    assert!(!diag.live_proof, "a host probe is never a gameplay proof");

    for binary in ["hyprland", "Xwayland", "Xvfb"] {
        assert!(
            diag.present.iter().any(|p| p == binary),
            "{binary} was observed present and must be reported: {diag:?}"
        );
    }
    for binary in ["weston", "cage", "sway", "gamescope"] {
        assert!(
            diag.absent_compositors.iter().any(|p| p == binary),
            "{binary} was observed absent and must be reported: {diag:?}"
        );
    }
    assert_eq!(diag.compositor_binary, None);

    let evidence = diag.evidence.join(" | ");
    assert!(evidence.contains("hyprland"), "{evidence}");
    assert!(evidence.contains("Xwayland/Xvfb"), "{evidence}");
    assert!(evidence.contains("No DRI3 support detected"), "{evidence}");
    assert!(evidence.contains("no supported graphics device"), "{evidence}");
    assert!(evidence.contains("VK_ICD_FILENAMES"), "{evidence}");
    assert!(evidence.contains(SOBER_WAYLAND_PREFIX), "{evidence}");
    assert!(evidence.contains("missing_host_compositor"), "{evidence}");
}

#[test]
fn install_hint_names_a_headless_compositor_package() {
    let diag = diagnose_host_compositor(&observed_present());
    assert_eq!(diag.install_hint.as_deref(), Some("sudo pacman -S cage"));
    assert_eq!(SOBER_COMPOSITOR_INSTALL_HINT, "sudo pacman -S cage");
    let package = diag
        .install_hint
        .as_deref()
        .expect("install hint")
        .split_whitespace()
        .last()
        .expect("package name");
    assert!(
        HEADLESS_COMPOSITOR_CANDIDATES.contains(&package),
        "the hint must install a probed headless compositor, got {package}"
    );
    assert!(diag
        .evidence
        .iter()
        .any(|n| n.contains("private socket") && n.contains("wayland-1 is never adopted")));

    // A compositor that is actually installed needs no install hint.
    let unblocked = diagnose_host_compositor(&["hyprland", "cage"]);
    assert!(!unblocked.missing_headless_compositor);
    assert_eq!(unblocked.blocked, None);
    assert_eq!(unblocked.install_hint, None);
    assert_eq!(unblocked.compositor_binary.as_deref(), Some("cage"));
}

#[test]
fn planted_bug_hyprland_is_not_mistaken_for_a_headless_compositor() {
    fn planted_bug_any_compositor_like_binary(present: &[&str]) -> bool {
        present.iter().any(|b| b.contains("hyprland"))
    }
    assert!(planted_bug_any_compositor_like_binary(&observed_present()));
    assert!(
        diagnose_host_compositor(&observed_present()).missing_headless_compositor,
        "the real diagnostic must reject the planted bug"
    );
}

// -------------------------------------------------------------------- blocked plan

#[test]
fn blocked_plan_carries_the_diagnostic_and_never_claims_live_proof() {
    let plan = blocked_plan();
    assert!(plan.missing_host_compositor);
    assert_eq!(plan.blocked.as_deref(), Some(SOBER_BLOCK_MISSING_COMPOSITOR));
    assert_eq!(plan.install_hint.as_deref(), Some(SOBER_COMPOSITOR_INSTALL_HINT));
    assert!(!plan.live_proof, "a blocked plan cannot claim a live proof");

    let json = plan.to_json();
    assert_eq!(json.get("missing_host_compositor").and_then(|v| v.as_bool()), Some(true));
    assert_eq!(json.get("blocked").and_then(|v| v.as_str()), Some("missing_host_compositor"));
    assert_eq!(json.get("install_hint").and_then(|v| v.as_str()), Some("sudo pacman -S cage"));
    assert_eq!(json.get("live_proof").and_then(|v| v.as_bool()), Some(false));
    assert!(json.get("host_compositor").expect("structured evidence").is_object());

    let notes = plan.notes.join(" | ");
    assert!(notes.contains("blocked: missing_host_compositor"), "{notes}");
    assert!(notes.contains("No DRI3 support detected"), "{notes}");
    assert!(notes.contains("lavapipe"), "{notes}");
    assert!(notes.contains("live_proof=false"), "{notes}");
    assert!(
        !notes.to_ascii_lowercase().contains("live proof proven"),
        "the plan must not claim a proven gameplay frame: {notes}"
    );
}

#[test]
fn planted_bug_claiming_live_proof_is_caught() {
    let plan = blocked_plan();
    let mut planted = plan.clone();
    planted.live_proof = true;
    assert!(planted.live_proof, "the planted bug claims a proof");
    assert!(!plan.live_proof, "the real plan must not");
}

#[test]
fn blocked_plan_preserves_private_display_and_muted_rules() {
    let plan = blocked_plan();
    assert!(plan.private_display);
    assert_ne!(plan.display, ":0", "the owner X display is never adopted");
    assert!(plan.removed_env.iter().any(|k| k == "WAYLAND_DISPLAY"));
    assert!(!plan.env.contains_key("WAYLAND_DISPLAY"));
    assert_eq!(plan.env.get("GDK_BACKEND").map(String::as_str), Some("x11"));
    assert_eq!(plan.env.get("SDL_VIDEODRIVER").map(String::as_str), Some("x11"));
    assert!(plan.muted);
    assert_eq!(plan.audio_mode, "muted");
    assert_eq!(
        plan.env.get("PULSE_SINK").map(String::as_str),
        Some(openro_rs::studio_audio::NULL_SINK_NAME)
    );
}

// ---------------------------------------------------------------- backend honesty

#[test]
fn available_compositor_backend_is_unblocked_but_still_never_proves_a_frame() {
    let mut present = observed_present();
    present.push("cage");
    let backend = select_sober_backend_with_present(true, &present, 4242);
    assert_eq!(backend.name, "headless-wayland");
    assert!(!backend.missing_host_compositor);
    assert_eq!(backend.blocked, None);
    assert_eq!(backend.install_hint, None);
    assert_eq!(backend.wayland_display.as_deref(), Some("openro-sober-4242"));
    assert_ne!(backend.wayland_display.as_deref(), Some("wayland-1"));
    assert!(!backend.live_proof);

    let plan = plan_sober_spawn_with_probes(&parent_env(), ":0", "muted", false, true, &present);
    assert_eq!(plan.backend, "headless-wayland");
    assert!(!plan.missing_host_compositor);
    assert!(!plan.live_proof);
    assert!(plan.notes.iter().any(|n| n.contains("live_proof=false")));
}

#[test]
fn no_pattern_kills_and_the_compositor_pid_ledger_are_preserved() {
    let src = include_str!("../src/sober_runner.rs");
    assert!(!src.contains("pkill"), "no pattern kills");
    assert!(!src.contains("killall"), "no pattern kills");
    assert!(src.contains("pub compositor: Option<u32>"));
    assert!(src.contains("signal_pid(pid, \"compositor\")"));
}

// ------------------------------------------------------------------- fail-closed

#[test]
fn crash_dialog_and_blank_frame_are_never_gameplay_proof() {
    let mut px = vec![[0u8, 0u8, 0u8, 255u8]; 1280 * 720];
    for y in 0..720 {
        for x in 0..760 {
            px[y * 1280 + x] = [54, 54, 58, 255];
        }
    }
    for y in 80..400 {
        for x in 100..650 {
            if (x / 8 + y / 8) % 3 == 0 {
                px[y * 1280 + x] = [255, 255, 255, 255];
            }
        }
    }
    let crash = encode_rgba(1280, 720, &px);
    assert!(detect_crash_dialog(&crash).is_some());
    let err = gameplay_frame_guard(&crash).expect_err("a crash dialog must never pass");
    assert!(err.contains("crash dialog"), "{err}");

    let blank = encode_rgba(1280, 720, &vec![[0, 0, 0, 255]; 1280 * 720]);
    let err = gameplay_frame_guard(&blank).expect_err("a blank frame must never pass");
    assert!(err.contains("blank"), "{err}");

    let mut game = vec![[0u8, 0, 0, 255]; 1280 * 720];
    for y in 120..600 {
        for x in 200..1100 {
            game[y * 1280 + x] = [(x % 256) as u8, (y % 256) as u8, 120, 255];
        }
    }
    assert!(gameplay_frame_guard(&encode_rgba(1280, 720, &game)).is_ok());

    // Planted bug: accepting any decodable PNG would save the crash dialog as proof.
    let planted_bug_accept_any_png = |bytes: &[u8]| png_size(bytes).is_some();
    assert!(planted_bug_accept_any_png(&crash));
    assert!(
        gameplay_frame_guard(&crash).is_err(),
        "the real gate must reject what the planted bug accepts"
    );
}
