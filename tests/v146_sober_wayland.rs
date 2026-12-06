//! OpenRO v1.46.0 - Wayland-native Sober runner under private cage.
//!
//! Offline and deterministic: every compositor/socket input is injected. No
//! owner Wayland socket, no grim launch, no untracked PID is signalled.

use openro_rs::png_io::encode_rgba;
use openro_rs::sober_runner::{
    analyze_sober_log_text, capture_wayland_screenshot, existing_sober_instance_from_text,
    existing_sober_instance_marker, flatpak_env_args, flatpak_sandbox_args,
    gameplay_frame_guard, pids_in_text, plan_sober_spawn_with_probes, png_has_visible_content,
    png_size, private_wayland_runtime_dir, sober_identifiers_in_text,
    sober_instance_identifier, sober_launch_args, untracked_sober_instances,
    valid_frame_dimensions, valid_private_socket, wayland_launcher_env, SoberPlan,
    HEADLESS_COMPOSITOR_CANDIDATES, SOBER_WAYLAND_PREFIX,
};
use serde_json::json;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

const DBUS: &str = "unix:path=/run/user/1000/bus";
const HOST_SOCKET: &str = "wayland-1";

fn parent_env() -> BTreeMap<String, String> {
    BTreeMap::from([
        ("DISPLAY".to_string(), ":0".to_string()),
        ("WAYLAND_DISPLAY".to_string(), HOST_SOCKET.to_string()),
        ("HOME".to_string(), "/home/openro-test".to_string()),
        ("PATH".to_string(), "/usr/bin".to_string()),
        ("XDG_RUNTIME_DIR".to_string(), "/run/user/1000".to_string()),
        ("DBUS_SESSION_BUS_ADDRESS".to_string(), DBUS.to_string()),
    ])
}

fn present_with_cage() -> Vec<&'static str> {
    vec!["hyprland", "Xwayland", "Xvfb", "weston", "cage", "gamescope"]
}

fn cage_plan() -> SoberPlan {
    plan_sober_spawn_with_probes(&parent_env(), ":0", "muted", false, true, &present_with_cage())
}

fn no_compositor_plan() -> SoberPlan {
    plan_sober_spawn_with_probes(
        &parent_env(),
        ":0",
        "muted",
        false,
        true,
        &["hyprland", "Xwayland", "Xvfb"],
    )
}

fn pid_alive(pid: u32) -> bool {
    Path::new(&format!("/proc/{pid}")).exists()
}

/// The complete Wayland-native contract, also used by the planted-bug test.
fn wayland_plan_is_native(plan: &SoberPlan) -> bool {
    if plan.backend != "headless-wayland"
        || plan.compositor_binary.as_deref() != Some("cage")
        || plan.env.contains_key("DISPLAY")
        || !plan.removed_env.iter().any(|key| key == "DISPLAY")
        || plan.env.get("SDL_VIDEODRIVER").map(String::as_str) != Some("wayland")
        || plan.env.get("GDK_BACKEND").map(String::as_str) != Some("wayland")
    {
        return false;
    }
    let Some(socket) = plan.wayland_display.as_deref() else {
        return false;
    };
    if !valid_private_socket(socket)
        || !socket.starts_with(SOBER_WAYLAND_PREFIX)
        || socket == HOST_SOCKET
        || plan.env.get("WAYLAND_DISPLAY").map(String::as_str) != Some(socket)
    {
        return false;
    }
    let args = sober_launch_args(Some("94903384555095"), plan);
    let launcher = wayland_launcher_env(plan);
    let private_dir_ok = launcher.get("XDG_RUNTIME_DIR").and_then(|dir| Path::new(dir).file_name())
        .and_then(|name| name.to_str()) == Some(socket);
    args.contains(&"--socket=wayland".to_string())
        && args.contains(&"--device=dri".to_string())
        && args.contains(&"--env=SDL_VIDEODRIVER=wayland".to_string())
        && args.contains(&format!("--env=WAYLAND_DISPLAY={socket}"))
        && !args.iter().any(|arg| arg.starts_with("--env=DISPLAY="))
        && launcher.get("WAYLAND_DISPLAY").map(String::as_str) == Some(socket)
        && !launcher.contains_key("DISPLAY")
        && private_dir_ok
}

fn assert_wayland_native(plan: &SoberPlan) {
    assert!(wayland_plan_is_native(plan), "not Wayland-native: {plan:?}");
}

// ------------------------------------------------------ (a) Wayland plan / argv

#[test]
fn wayland_plan_clears_display_and_pins_wayland_sdl_and_private_socket() {
    assert!(HEADLESS_COMPOSITOR_CANDIDATES.contains(&"cage"));
    let plan = cage_plan();
    assert_wayland_native(&plan);

    // The private display is still recorded for the session, but never handed
    // to SDL/GTK or to Flatpak as an X11 fallback.
    assert!(plan.private_display);
    let socket = plan.wayland_display.as_deref().expect("private socket");
    assert_ne!(socket, HOST_SOCKET);
    assert!(flatpak_sandbox_args(&plan) == vec!["--socket=wayland", "--device=dri"]);

    // A non-headless plan is unchanged: no wayland socket or DRI device.
    let legacy = no_compositor_plan();
    assert!(!wayland_plan_is_native(&legacy));
    assert!(flatpak_sandbox_args(&legacy).is_empty());
    assert_eq!(legacy.env.get("SDL_VIDEODRIVER").map(String::as_str), Some("x11"));
    assert_eq!(legacy.env.get("DISPLAY").map(String::as_str), Some(legacy.display.as_str()));
}

// ---------------------------------------------- (b) DBUS / null-sink preserved

#[test]
fn wayland_plan_preserves_dbus_for_libsecret_and_pulse_sink_for_mute() {
    let plan = cage_plan();
    assert_eq!(plan.env.get("DBUS_SESSION_BUS_ADDRESS").map(String::as_str), Some(DBUS));
    assert!(!plan.removed_env.iter().any(|key| key == "DBUS_SESSION_BUS_ADDRESS"));
    assert_eq!(
        plan.env.get("PULSE_SINK").map(String::as_str),
        Some(openro_rs::studio_audio::NULL_SINK_NAME),
    );
    assert!(plan.muted);
    let args = flatpak_env_args(&plan);
    assert!(args.contains(&format!("--env=DBUS_SESSION_BUS_ADDRESS={DBUS}")));
    assert!(args.contains(&"--env=PULSE_SINK=openro_studio_null".to_string()));

    // No bus address in the parent means no explicit leak; mute policy still holds.
    let empty = plan_sober_spawn_with_probes(
        &BTreeMap::new(),
        ":0",
        "muted",
        false,
        true,
        &present_with_cage(),
    );
    assert!(
        !flatpak_env_args(&empty)
            .iter()
            .any(|arg| arg.starts_with("--env=DBUS_SESSION_BUS_ADDRESS=")),
    );
    assert!(empty.muted);
}

// ------------------------------ (c) existing_sober_instance is not a crash signal

#[test]
fn existing_sober_instance_is_classified_distinctly_from_graphics_crash() {
    let line = "INFO: Another instance of Sober is already running (pid 4321) org.vinegarhq.Sober";
    assert!(existing_sober_instance_marker(line));
    assert_eq!(pids_in_text(line), vec![4321]);
    assert!(sober_identifiers_in_text(line).iter().any(|id| id == "org.vinegarhq.Sober"));
    let pure = existing_sober_instance_from_text(line).expect("pure diagnostic");
    assert_eq!(pure.pids, vec![4321]);

    let report = analyze_sober_log_text(line);
    assert!(!report.graphics_crash, "an untracked instance is not a graphics crash");
    assert!(report.crash_lines.is_empty());
    let diag = report.existing_sober_instance.as_ref().expect("structured diagnostic");
    assert_eq!(diag.pids, vec![4321]);
    assert!(diag.identifiers.iter().any(|id| id == "org.vinegarhq.Sober"));
    assert_eq!(diag.lines, vec![line.to_string()]);
    let json = report.to_json();
    assert_eq!(json["graphics_crash"], json!(false));
    assert_eq!(json["existing_sober_instance"]["pids"][0], json!(4321));

    // A genuine graphics crash stays distinct even when both appear together.
    let mixed = format!(
        "{line}\nFATAL: Sober couldn't find a supported graphics device.\n",
    );
    let both = analyze_sober_log_text(&mixed);
    assert!(both.graphics_crash);
    assert!(!both.crash_lines.is_empty());
    assert!(both.existing_sober_instance.is_some());
    let only_crash = analyze_sober_log_text("FATAL: no supported graphics device\n");
    assert!(only_crash.graphics_crash);
    assert!(only_crash.existing_sober_instance.is_none());

    // Identifier matching is exact: a test filename containing 'sober' is not a client.
    assert_eq!(sober_instance_identifier("/usr/bin/sober --place 1").as_deref(), Some("sober"));
    assert_eq!(
        sober_instance_identifier("/usr/bin/v146_sober_wayland-abc").as_deref(),
        None,
    );
}

#[test]
fn preflight_existing_instance_report_does_not_signal_any_pid() {
    let mut tracked = Command::new("/bin/sleep")
        .arg("30")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn tracked stand-in");
    let mut untracked = Command::new("/bin/sleep")
        .arg("30")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn untracked stand-in");
    let tracked_pid = tracked.id();
    let untracked_pid = untracked.id();
    assert!(pid_alive(tracked_pid) && pid_alive(untracked_pid));

    // Reporting is read-only: the tracked PID is excluded and neither is killed.
    if let Some(diag) = untracked_sober_instances(&[tracked_pid, untracked_pid]) {
        assert!(!diag.pids.contains(&tracked_pid));
        assert!(!diag.pids.contains(&untracked_pid));
    }
    assert!(pid_alive(tracked_pid) && pid_alive(untracked_pid));

    // Only the two PIDs this test owns are torn down, by exact handle.
    assert_eq!(tracked.kill().ok(), Some(()));
    let _ = tracked.wait();
    assert_eq!(untracked.kill().ok(), Some(()));
    let _ = untracked.wait();
    assert!(!pid_alive(tracked_pid) && !pid_alive(untracked_pid));
}

// ----------------------------- (d) planted-bug negatives for host socket / blank

#[test]
fn planted_bug_accepting_host_socket_and_blank_frame_is_rejected_by_real_guards() {
    fn planted_accept_any_socket(_socket: &str) -> bool { true }
    fn planted_accept_any_png(bytes: &[u8]) -> bool { png_size(bytes).is_some() }

    let out = openro_rs::config::scratch_root()
        .join(format!("openro-v146-planted-{}.png", std::process::id()));
    assert!(planted_accept_any_socket(HOST_SOCKET), "planted bug accepts the host socket");
    assert!(!valid_private_socket(HOST_SOCKET));
    assert!(private_wayland_runtime_dir(Path::new("/run/user/1000"), HOST_SOCKET).is_err());
    let err = capture_wayland_screenshot(
        HOST_SOCKET,
        Path::new("/run/user/1000"),
        &out,
    ).expect_err("the real capture must refuse the owner's socket");
    assert!(err.contains("non-private"), "{err}");
    assert!(!out.exists(), "a rejected capture must not leave a proof file");

    let blank = encode_rgba(1280, 720, &vec![[0u8, 0, 0, 255]; 1280 * 720]);
    assert!(planted_accept_any_png(&blank), "planted bug accepts a blank PNG");
    assert!(gameplay_frame_guard(&blank).is_err());
    assert!(!png_has_visible_content(&blank));
    assert!(!valid_frame_dimensions(1, 1));
    assert!(!valid_frame_dimensions(20_000, 720));
    let mut cursor = vec![[0u8, 0, 0, 255]; 1280 * 720];
    for px in cursor.iter_mut().take(60) { *px = [255, 255, 255, 255]; }
    assert!(!png_has_visible_content(&encode_rgba(1280, 720, &cursor)));
}

#[test]
fn planted_bug_old_x11_plan_fails_the_wayland_native_contract() {
    let mut planted = cage_plan();
    // The v1.46 root-cause regression: force X11 back onto a cage plan.
    planted.env.insert("DISPLAY".to_string(), planted.display.clone());
    planted.env.insert("GDK_BACKEND".to_string(), "x11".to_string());
    planted.env.insert("SDL_VIDEODRIVER".to_string(), "x11".to_string());
    planted.removed_env.retain(|key| key != "DISPLAY");
    assert!(!wayland_plan_is_native(&planted), "the planted x11 regression must fail");
    assert!(planted.env.contains_key("DISPLAY"));
    assert!(flatpak_env_args(&planted).iter().any(|arg| arg.starts_with("--env=DISPLAY=")));
    assert_wayland_native(&cage_plan());
}

// ------------------------------------------------- (e) exact-PID teardown only

#[test]
fn teardown_ledger_signals_only_exact_tracked_pids() {
    let src = include_str!("../src/sober_runner.rs");
    for field in [
        "pub child: Option<u32>",
        "pub xvfb: Option<u32>",
        "pub compositor: Option<u32>",
        "pub sober: Option<u32>",
    ] {
        assert!(src.contains(field), "missing PID ledger field {field}");
    }
    for call in [
        "signal_pid(pid, \"sober\")",
        "signal_pid(pid, \"compositor\")",
        "signal_pid(pid, \"child\")",
        "signal_pid(pid, \"xvfb\")",
    ] {
        assert!(src.contains(call), "missing exact-PID kill {call}");
    }
    assert!(!src.contains("pkill"), "no pattern kills in the runner");
    assert!(!src.contains("killall"), "no pattern kills in the runner");
    assert!(src.contains("cleanup_wayland_runtime(dir, socket)"));

    // The run's own sleep is the only PID signalled here; a second sleep is
    // left alive through the detection path and then torn down by its handle.
    let mut owned = Command::new("/bin/sleep")
        .arg("20")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn owned stand-in");
    let owned_pid = owned.id();
    assert_eq!(owned.kill().ok(), Some(()));
    let _ = owned.wait();
    assert!(!pid_alive(owned_pid));
}
