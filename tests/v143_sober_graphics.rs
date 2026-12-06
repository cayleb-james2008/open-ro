//! OpenRO v1.43.0 - confined Sober graphics backend unit tests.
//!
//! Pure and bounded: backend selection, structured diagnostics, mute policy and
//! the exact-PID teardown ledger. No live Sober launch, no owner display, no
//! compositor spawn, no pattern kills.

use openro_rs::sober_runner::{
    diagnose_host_compositor, flatpak_env_args, graphics_reason_codes,
    plan_sober_spawn_with_probes, select_sober_backend_with_present, pid_alive,
    HEADLESS_COMPOSITOR_CANDIDATES, SOBER_BLOCK_MISSING_COMPOSITOR,
    SOBER_COMPOSITOR_INSTALL_HINT, SOBER_ICD_AVAILABLE_IN_SANDBOX, SOBER_LAVAPIPE_ICD,
    SOBER_PROBE_BINARIES, SOBER_WAYLAND_PREFIX,
};
use std::collections::BTreeMap;
use std::process::{Command, Stdio};

/// Host facts verified live: these binaries exist. None is a headless compositor.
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

fn plan(present: &[&str], gpu_ok: bool, audio: &str, unmute: bool) -> openro_rs::sober_runner::SoberPlan {
    plan_sober_spawn_with_probes(&parent_env(), ":0", audio, unmute, gpu_ok, present)
}

// ------------------------------------------------------------- backend selection

#[test]
fn hyprland_is_detected_but_never_promoted_to_a_headless_backend() {
    // Detection must include the binary that is actually installed on this host.
    assert!(
        SOBER_PROBE_BINARIES.contains(&"hyprland"),
        "the host probe must report hyprland as observed"
    );
    assert!(
        !HEADLESS_COMPOSITOR_CANDIDATES.contains(&"hyprland"),
        "hyprland is the owner's live session compositor, not a private headless backend"
    );

    let diag = diagnose_host_compositor(&observed_present());
    assert!(diag.present.iter().any(|b| b == "hyprland"));
    assert!(diag.missing_headless_compositor);
    assert_eq!(diag.compositor_binary, None);

    // A genuinely installed headless compositor is promoted; hyprland alone is not.
    let mut present = observed_present();
    present.push("cage");
    let backend = select_sober_backend_with_present(true, &present, 4242);
    assert_eq!(backend.name, "headless-wayland");
    assert_eq!(backend.compositor_binary.as_deref(), Some("cage"));
    assert_eq!(backend.wayland_display.as_deref(), Some("openro-sober-4242"));
    assert!(!backend.live_proof, "selecting a backend is not a rendered frame");
}

#[test]
fn lavapipe_fallback_uses_the_sandbox_icd_and_reaches_flatpak() {
    let plan = plan(&observed_present(), false, "muted", false);
    assert_eq!(plan.backend, "xvfb-vulkan-lavapipe");
    assert_eq!(plan.vulkan_icd.as_deref(), Some(SOBER_LAVAPIPE_ICD));
    assert_eq!(
        plan.env.get("VK_ICD_FILENAMES").map(String::as_str),
        Some(SOBER_LAVAPIPE_ICD)
    );
    let args = flatpak_env_args(&plan);
    assert!(
        args.iter().any(|a| a == &format!("--env=VK_ICD_FILENAMES={SOBER_LAVAPIPE_ICD}")),
        "Flatpak strips inherited VK_ICD_FILENAMES: {args:?}"
    );

    // Planted bug: a GLX-only flag with no Vulkan ICD must not pass this check.
    let mut planted = plan.clone();
    planted.env.remove("VK_ICD_FILENAMES");
    planted.vulkan_icd = None;
    let planted_args = flatpak_env_args(&planted);
    assert!(!planted_args.iter().any(|a| a.starts_with("--env=VK_ICD_FILENAMES=")));
    assert!(args.iter().any(|a| a.starts_with("--env=VK_ICD_FILENAMES=")));
}

#[test]
fn no_host_display_or_wayland_socket_is_adopted() {
    let blocked = plan(&observed_present(), true, "muted", false);
    assert!(blocked.private_display);
    assert_ne!(blocked.display, ":0", "the owner X display is never adopted");
    assert!(blocked.removed_env.iter().any(|k| k == "WAYLAND_DISPLAY"));
    assert!(!blocked.env.contains_key("WAYLAND_DISPLAY"));
    assert_eq!(blocked.env.get("GDK_BACKEND").map(String::as_str), Some("x11"));
    assert_eq!(blocked.env.get("SDL_VIDEODRIVER").map(String::as_str), Some("x11"));

    // Even when a real headless compositor exists, the socket is private.
    let mut present = observed_present();
    present.push("cage");
    let headless = plan(&present, true, "muted", false);
    let socket = headless
        .env
        .get("WAYLAND_DISPLAY")
        .expect("private socket is set for the child");
    assert!(socket.starts_with(SOBER_WAYLAND_PREFIX), "{socket}");
    assert_ne!(socket, "wayland-1");
    assert_ne!(socket, "wayland-0");
}

// --------------------------------------------------------------- diagnostics shape

#[test]
fn plan_json_carries_exact_diagnostic_keys() {
    let blocked = plan(&observed_present(), true, "muted", false);
    let json = blocked.to_json();
    assert_eq!(
        json.get("graphics_backend").and_then(|v| v.as_str()),
        Some("xvfb-vulkan-hardware")
    );
    assert_eq!(
        json.get("reason_codes").and_then(|v| v.as_array()).map(Vec::len),
        Some(1)
    );
    assert_eq!(
        json.get("reason_codes").and_then(|v| v[0].as_str()),
        Some(SOBER_BLOCK_MISSING_COMPOSITOR)
    );
    assert_eq!(
        json.get("owner_install_hint").and_then(|v| v.as_str()),
        Some(SOBER_COMPOSITOR_INSTALL_HINT)
    );
    assert_eq!(SOBER_COMPOSITOR_INSTALL_HINT, "sudo pacman -S cage");
    assert_eq!(json.get("live_proof").and_then(|v| v.as_bool()), Some(false));

    // The ICD was verified inside the Flatpak runtime, so it is not a missing capability.
    assert!(SOBER_ICD_AVAILABLE_IN_SANDBOX);
    assert_eq!(
        graphics_reason_codes(Some(SOBER_BLOCK_MISSING_COMPOSITOR), true),
        vec![SOBER_BLOCK_MISSING_COMPOSITOR.to_string()]
    );
    assert_eq!(
        graphics_reason_codes(Some(SOBER_BLOCK_MISSING_COMPOSITOR), false),
        vec![
            SOBER_BLOCK_MISSING_COMPOSITOR.to_string(),
            "vulkan_icd_unavailable_in_sandbox".to_string()
        ]
    );
    assert!(graphics_reason_codes(None, true).is_empty());

    // Planted bug: never emit a made-up install hint when no capability is missing.
    let mut present = observed_present();
    present.push("cage");
    let unblocked = plan(&present, true, "muted", false);
    let json = unblocked.to_json();
    assert_eq!(json.get("reason_codes").and_then(|v| v.as_array()).map(Vec::len), Some(0));
    assert!(json.get("owner_install_hint").unwrap().is_null());
}

// ------------------------------------------------------------------- mute policy

#[test]
fn runs_are_muted_unless_the_owner_explicitly_unmutes() {
    let default = plan(&observed_present(), true, "muted", false);
    assert!(default.muted);
    assert_eq!(default.audio_mode, "muted");
    assert_eq!(
        default.env.get("PULSE_SINK").map(String::as_str),
        Some(openro_rs::studio_audio::NULL_SINK_NAME)
    );

    // An audible request is still muted without the explicit owner gate.
    let gated = plan(&observed_present(), true, "unmuted", false);
    assert!(gated.muted, "audio_mode alone cannot unmute an agent run");
    let audible = plan(&observed_present(), true, "unmuted", true);
    assert!(!audible.muted);
    assert_eq!(audible.audio_mode, "unmuted");
    assert!(!audible.env.contains_key("PULSE_SINK"));
    assert!(audible.removed_env.iter().any(|k| k == "PULSE_SINK"));
}

// -------------------------------------------------------------- tracked PID ledger

#[test]
fn teardown_ledger_tracks_every_pid_without_pattern_kills() {
    let src = include_str!("../src/sober_runner.rs");
    for field in ["pub child: Option<u32>", "pub xvfb: Option<u32>", "pub compositor: Option<u32>", "pub sober: Option<u32>"] {
        assert!(src.contains(field), "missing tracked PID field: {field}");
    }
    for signal in ["signal_pid(pid, \"sober\")", "signal_pid(pid, \"compositor\")", "signal_pid(pid, \"child\")", "signal_pid(pid, \"xvfb\")"] {
        assert!(src.contains(signal), "missing exact-PID teardown: {signal}");
    }
    assert!(src.contains("child.wait()") && src.contains("xvfb.wait()") && src.contains("compositor.wait()"));
    assert!(!src.contains("pkill"), "no pattern kills");
    assert!(!src.contains("killall"), "no pattern kills");

    // Liveness helpers read /proc only; the runner's own PID must be alive.
    assert!(pid_alive(std::process::id()));
    assert!(!pid_alive(u32::MAX), "a never-used PID must be absent from /proc");

    // A throwaway child is killed and reaped by exact PID, the same mechanism the
    // ledger uses. No other process is touched.
    let mut child = Command::new("/bin/sleep")
        .arg("30")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn throwaway sleep");
    let pid = child.id();
    assert!(pid_alive(pid));
    assert_eq!(child.kill().ok(), Some(()));
    let _ = child.wait();
    assert!(!pid_alive(pid), "exact-PID teardown must leave /proc empty");
}
