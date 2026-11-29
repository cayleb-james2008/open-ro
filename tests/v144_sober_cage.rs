//! OpenRO v1.44.0 - private headless cage launch, lossless frame capture and
//! exact-PID teardown. Default tests are pure or bounded: no compositor is
//! spawned and the owner's desktop is never touched. One explicitly ignored
//! live smoke exercises cage + grim with a private runtime dir and tracks PIDs.

use openro_rs::png_io::encode_rgba;
use openro_rs::sober_runner::{
    cage_headless_env, crash_marker_in_text, detect_crash_dialog, flatpak_env_args,
    flatpak_sandbox_args, gameplay_frame_guard, headless_compositor_launch,
    plan_sober_spawn_with_probes, png_has_visible_content, png_size, pid_alive,
    private_wayland_runtime_dir, select_sober_backend_with_present, sober_launch_args,
    valid_frame_dimensions, valid_private_socket, HEADLESS_COMPOSITOR_CANDIDATES,
    SOBER_FLATPAK_APP, SOBER_WAYLAND_PREFIX,
};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

const DBUS: &str = "unix:path=/run/user/1000/bus";

fn parent_env() -> BTreeMap<String, String> {
    BTreeMap::from([
        ("DISPLAY".to_string(), ":0".to_string()),
        ("WAYLAND_DISPLAY".to_string(), "wayland-1".to_string()),
        ("HOME".to_string(), "/home/cayleb".to_string()),
        ("PATH".to_string(), "/usr/bin".to_string()),
        ("XDG_RUNTIME_DIR".to_string(), "/run/user/1000".to_string()),
        ("DBUS_SESSION_BUS_ADDRESS".to_string(), DBUS.to_string()),
    ])
}

/// Cage plus two rival compositors: selection must still prefer cage.
fn present_with_cage() -> Vec<&'static str> {
    vec!["hyprland", "Xwayland", "Xvfb", "weston", "cage", "gamescope"]
}

fn cage_plan() -> openro_rs::sober_runner::SoberPlan {
    plan_sober_spawn_with_probes(&parent_env(), ":0", "muted", false, true, &present_with_cage())
}

// ------------------------------------------------------- backend selection

#[test]
fn cage_is_preferred_when_multiple_headless_compositors_exist() {
    assert_eq!(HEADLESS_COMPOSITOR_CANDIDATES[0], "cage");
    let backend = select_sober_backend_with_present(true, &present_with_cage(), 4242);
    assert_eq!(backend.name, "headless-wayland");
    assert_eq!(backend.compositor_binary.as_deref(), Some("cage"));
    assert_eq!(backend.wayland_display.as_deref(), Some("openro-sober-4242"));
    assert_eq!(backend.blocked, None);
    assert!(!backend.live_proof, "backend selection is never a frame proof");

    let plan = cage_plan();
    assert_eq!(plan.backend, "headless-wayland");
    assert_eq!(plan.compositor_binary.as_deref(), Some("cage"));
    let socket = plan.wayland_display.as_deref().expect("private socket");
    assert_eq!(
        plan.env.get("WAYLAND_DISPLAY").map(String::as_str),
        Some(socket)
    );
    assert!(valid_private_socket(socket), "{socket}");
    assert!(socket.starts_with(SOBER_WAYLAND_PREFIX));
    assert!(plan.removed_env.iter().any(|k| k == "WAYLAND_DISPLAY"));
    assert_ne!(socket, "wayland-1");
}

// ------------------------------------------------------- cage command/env

#[test]
fn cage_headless_env_has_the_exact_four_keys_and_values() {
    let dir = Path::new("/run/user/1000/openro-sober-4242");
    let env = cage_headless_env("openro-sober-4242", dir).expect("cage env");
    let expected = BTreeMap::from([
        ("WLR_BACKENDS".to_string(), "headless".to_string()),
        ("WLR_LIBINPUT_NO_DEVICES".to_string(), "1".to_string()),
        ("WAYLAND_DISPLAY".to_string(), "openro-sober-4242".to_string()),
        ("XDG_RUNTIME_DIR".to_string(), dir.display().to_string()),
    ]);
    assert_eq!(env, expected);
    assert_eq!(env.len(), 4, "no extra host compositor env is leaked");
    assert!(cage_headless_env("wayland-1", dir).is_err());
    assert!(cage_headless_env("openro-sober-nope", dir).is_err());
}

#[test]
fn cage_launch_uses_no_bogus_socket_flag_and_other_compositors_keep_theirs() {
    let dir = Path::new("/run/user/1000/openro-sober-4242");
    let cage = headless_compositor_launch("cage", "openro-sober-4242", dir).expect("cage launch");
    assert_eq!(cage.program, "cage");
    assert!(cage.args.is_empty(), "cage 0.3.1 rejects --socket: {cage:?}");
    assert_eq!(cage.env.get("WLR_BACKENDS").map(String::as_str), Some("headless"));

    let weston = headless_compositor_launch("weston", "openro-sober-4242", dir).unwrap();
    assert_eq!(
        weston.args,
        vec!["--backend=headless", "--socket", "openro-sober-4242"]
    );
    let gamescope = headless_compositor_launch("gamescope", "openro-sober-4242", dir).unwrap();
    assert_eq!(gamescope.args, vec!["--wayland-display", "openro-sober-4242"]);
    assert!(headless_compositor_launch("cage", "wayland-1", dir).is_err());
}

// ------------------------------------------------------- flatpak argv

#[test]
fn flatpak_launch_args_are_exact_for_a_headless_cage_run() {
    let plan = cage_plan();
    let socket = plan.wayland_display.as_deref().expect("socket");
    let args = sober_launch_args(Some("94903384555095"), &plan);
    assert_eq!(args[0], "run");
    assert!(args.contains(&"--socket=wayland".to_string()), "{args:?}");
    assert!(args.contains(&"--device=dri".to_string()), "{args:?}");
    assert!(
        args.contains(&format!("--env=WAYLAND_DISPLAY={socket}")),
        "{args:?}"
    );
    assert!(
        args.contains(&format!("--env=PULSE_SINK=openro_studio_null")),
        "{args:?}"
    );
    assert!(
        args.contains(&format!("--env=DBUS_SESSION_BUS_ADDRESS={DBUS}")),
        "{args:?}"
    );
    assert!(args.contains(&SOBER_FLATPAK_APP.to_string()));
    assert_eq!(
        args.last().map(String::as_str),
        Some("roblox://experiences/start?placeId=94903384555095")
    );

    // A non-headless run is never granted the Wayland socket or DRI device.
    let legacy = plan_sober_spawn_with_probes(
        &parent_env(),
        ":0",
        "muted",
        false,
        true,
        &["hyprland", "Xwayland", "Xvfb"],
    );
    assert!(flatpak_sandbox_args(&legacy).is_empty());
    assert_eq!(flatpak_sandbox_args(&plan), vec!["--socket=wayland", "--device=dri"]);
}

#[test]
fn dbus_session_bus_address_survives_plan_and_flatpak_env() {
    let plan = cage_plan();
    assert_eq!(
        plan.env.get("DBUS_SESSION_BUS_ADDRESS").map(String::as_str),
        Some(DBUS)
    );
    assert!(!plan.removed_env.iter().any(|k| k == "DBUS_SESSION_BUS_ADDRESS"));
    let args = flatpak_env_args(&plan);
    assert!(args.contains(&format!("--env=DBUS_SESSION_BUS_ADDRESS={DBUS}")));

    let planted = plan_sober_spawn_with_probes(
        &BTreeMap::new(),
        ":0",
        "muted",
        false,
        true,
        &present_with_cage(),
    );
    assert!(
        !flatpak_env_args(&planted)
            .iter()
            .any(|a| a.starts_with("--env=DBUS_SESSION_BUS_ADDRESS=")),
        "no bus address means no explicit leak"
    );
}

#[test]
fn private_runtime_dir_only_accepts_our_named_socket() {
    let base = Path::new("/run/user/1000");
    assert_eq!(
        private_wayland_runtime_dir(base, "openro-sober-4242").unwrap(),
        PathBuf::from("/run/user/1000/openro-sober-4242")
    );
    for bad in ["wayland-1", "wayland-0", "openro-sober-", "openro-sober-x", "hyprland-1"] {
        assert!(private_wayland_runtime_dir(base, bad).is_err(), "{bad}");
        assert!(!valid_private_socket(bad), "{bad}");
    }
}

// ------------------------------------------------------- PID ownership

#[test]
fn teardown_uses_only_exact_tracked_pids() {
    let src = include_str!("../src/sober_runner.rs");
    for field in [
        "pub child: Option<u32>",
        "pub xvfb: Option<u32>",
        "pub compositor: Option<u32>",
        "pub sober: Option<u32>",
    ] {
        assert!(src.contains(field), "missing PID ledger field {field}");
    }
    for signal in [
        "signal_pid(pid, \"sober\")",
        "signal_pid(pid, \"compositor\")",
        "signal_pid(pid, \"child\")",
        "signal_pid(pid, \"xvfb\")",
    ] {
        assert!(src.contains(signal), "missing exact-PID teardown {signal}");
    }
    assert!(src.contains("cleanup_wayland_runtime(dir, socket)"));
    assert!(!src.contains("pkill"), "no pattern kills");
    assert!(!src.contains("killall"), "no pattern kills");

    let mut sleep = Command::new("/bin/sleep")
        .arg("30")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn throwaway sleep");
    let pid = sleep.id();
    assert!(pid_alive(pid), "PID {pid} must be alive before teardown");
    assert_eq!(sleep.kill().ok(), Some(()));
    let _ = sleep.wait();
    assert!(!pid_alive(pid), "exact PID {pid} must be gone after teardown");
}

// ------------------------------------------------------- fail-closed frames

#[test]
fn crash_dialog_and_graphics_marker_are_hard_failures() {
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
    let err = gameplay_frame_guard(&crash).expect_err("crash dialog must fail");
    assert!(err.contains("crash dialog"), "{err}");

    for text in [
        "Couldn't find a supported graphics device",
        "no supported graphics device",
        "trying to show gui error dialog",
    ] {
        assert!(crash_marker_in_text(text).is_some(), "{text}");
    }
    assert!(crash_marker_in_text("everything rendered fine").is_none());
}

#[test]
fn frame_guards_reject_bad_png_blank_and_implausible_dimensions() {
    assert_eq!(png_size(&[0u8; 24]), None, "PNG magic must be checked");
    let blank = encode_rgba(1280, 720, &vec![[0u8, 0, 0, 255]; 1280 * 720]);
    assert!(!png_has_visible_content(&blank));
    let err = gameplay_frame_guard(&blank).expect_err("blank must fail");
    assert!(err.contains("blank"), "{err}");

    assert!(valid_frame_dimensions(1280, 720));
    assert!(!valid_frame_dimensions(0, 720));
    assert!(!valid_frame_dimensions(1, 1));
    assert!(!valid_frame_dimensions(20_000, 720));
}

// ------------------------------------------------------- planted bug case

#[test]
fn planted_bug_cage_must_never_receive_a_socket_flag() {
    // PLANTED BUG (first run): the legacy builder passed --socket to cage, which
    // cage 0.3.1 rejects as an invalid option. This assertion intentionally
    // expects the buggy value and must FAIL against the fixed code.
    let launch = headless_compositor_launch(
        "cage",
        "openro-sober-4242",
        Path::new("/run/user/1000/openro-sober-4242"),
    )
    .unwrap();
    assert!(
        !launch.args.iter().any(|arg| arg == "--socket"),
        "the fixed cage launch must not pass --socket (cage 0.3.1 rejects it)"
    );
    assert!(launch.args.is_empty(), "cage needs no extra flags: {launch:?}");
}

// ------------------------------------------------------- live smoke (opt-in)

#[test]
#[ignore = "live cage smoke: private runtime dir + grim + exact PID teardown"]
fn live_private_cage_grim_and_exact_pid_teardown() {
    let pid = std::process::id();
    let socket = format!("{SOBER_WAYLAND_PREFIX}{pid}");
    let base = PathBuf::from(
        std::env::var("CARGO_TARGET_DIR")
            .unwrap_or_else(|_| "/home/cayleb/Work/scratch/cargo-target-openro-1440".to_string()),
    );
    let runtime_dir = private_wayland_runtime_dir(&base, &socket).unwrap();
    let _ = std::fs::remove_dir_all(&runtime_dir);
    std::fs::create_dir_all(&runtime_dir).unwrap();
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&runtime_dir, std::fs::Permissions::from_mode(0o700)).unwrap();
    }
    std::os::unix::fs::symlink("wayland-0", runtime_dir.join(&socket)).unwrap();

    let launch = headless_compositor_launch("cage", &socket, &runtime_dir).unwrap();
    let mut cmd = Command::new(&launch.program);
    cmd.args(&launch.args);
    for (key, value) in &launch.env {
        cmd.env(key, value);
    }
    let mut child = cmd
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn private headless cage");
    let cage_pid = child.id();
    assert!(pid_alive(cage_pid));

    let deadline = Instant::now() + Duration::from_secs(6);
    while !runtime_dir.join("wayland-0").exists() && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(100));
    }
    assert!(
        runtime_dir.join("wayland-0").exists(),
        "the private cage socket never appeared"
    );

    let out = runtime_dir.join("grim-frame.png");
    let status = Command::new("grim")
        .arg(&out)
        .env("WAYLAND_DISPLAY", &socket)
        .env("XDG_RUNTIME_DIR", &runtime_dir)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .expect("run grim on the private socket");
    assert!(status.success(), "grim failed: {status}");
    let bytes = std::fs::read(&out).unwrap();
    let hex = bytes[0..8]
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect::<String>();
    assert_eq!(hex, "89504e470d0a1a0a", "grim must write a lossless PNG");
    let (width, height) = png_size(&bytes).expect("PNG header");
    assert_eq!((width, height), (1280, 720));
    assert!(valid_frame_dimensions(width, height));
    assert_eq!(detect_crash_dialog(&bytes), None);
    assert!(
        gameplay_frame_guard(&bytes).is_err(),
        "a blank headless root must fail closed, not count as gameplay"
    );

    // Exact-PID teardown of the only process this test spawned.
    assert_eq!(child.kill().ok(), Some(()));
    let _ = child.wait();
    assert!(!pid_alive(cage_pid), "cage PID {cage_pid} must be gone");
    let _ = std::fs::remove_file(runtime_dir.join(&socket));
    let _ = std::fs::remove_file(&out);
    assert_eq!(
        runtime_dir.file_name().and_then(|n| n.to_str()),
        Some(socket.as_str()),
        "only this run's private dir may be removed"
    );
    let _ = std::fs::remove_dir_all(&runtime_dir);
    eprintln!("live cage PID {cage_pid} torn down; private socket {socket}");
}
