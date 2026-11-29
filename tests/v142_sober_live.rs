//! OpenRO v1.42.0 - confined Sober Vulkan backend regression tests.
//!
//! Offline by default. The single live test is opt-in via V142_LIVE_PLAYTEST=1 and
//! never runs in the normal suite. All assertions are evidence-only.

use openro_rs::png_io::encode_rgba;
use openro_rs::sober_runner::{
    analyze_sober_log_text, assert_live_target, crash_marker_in_text, detect_crash_dialog,
    flatpak_env_args, force_lavapipe_vulkan, graphics_crash_since, plan_sober_spawn_with_env,
    plan_sober_spawn_with_probes,
    png_has_visible_content, select_sober_backend, sober_log_baseline, sober_log_paths,
    LIVE_PROOF_PLACE_ID, SOBER_LAVAPIPE_ICD, SOBER_WAYLAND_PREFIX,
};
use openro_rs::sober_runner::{SoberManager, SoberStartRequest};
use std::collections::BTreeMap;
use std::path::PathBuf;

fn parent_env(extra: &[(&str, &str)]) -> BTreeMap<String, String> {
    let mut env: BTreeMap<String, String> = std::env::vars().collect();
    for (k, v) in extra {
        env.insert((*k).to_string(), (*v).to_string());
    }
    env
}

#[test]
fn software_backend_must_select_a_vulkan_icd_not_a_gl_only_fallback() {
    let env = parent_env(&[]);
    let plan = plan_sober_spawn_with_env(&env, ":99", "muted", false, false);

    assert_eq!(
        plan.env.get("VK_ICD_FILENAMES").map(String::as_str),
        Some(SOBER_LAVAPIPE_ICD),
        "Sober needs a Vulkan ICD; GL-only software rendering is insufficient"
    );
    assert_eq!(plan.backend, "xvfb-vulkan-lavapipe");
    assert!(
        plan.notes.iter().any(|n| n.to_ascii_lowercase().contains("vulkan")),
        "the renderer must be Vulkan, not a GL-only fallback"
    );
}

#[test]
fn the_plan_must_name_its_graphics_backend() {
    let env = parent_env(&[]);
    let software = plan_sober_spawn_with_env(&env, ":99", "muted", false, false);
    // Inject no headless compositor: this host now has cage, so the default
    // plan correctly selects headless Wayland instead of Xvfb hardware.
    let hardware = plan_sober_spawn_with_probes(&env, ":99", "muted", false, true, &[]);
    assert_eq!(
        software.to_json().get("backend").and_then(|v| v.as_str()),
        Some("xvfb-vulkan-lavapipe"),
        "the plan must record a Vulkan backend"
    );
    assert_eq!(
        hardware.to_json().get("backend").and_then(|v| v.as_str()),
        Some("xvfb-vulkan-hardware"),
        "a render node must select the hardware Vulkan backend"
    );
}

#[test]
fn flatpak_receives_the_icd_that_inherited_env_would_strip() {
    let plan = plan_sober_spawn_with_env(&parent_env(&[]), ":99", "muted", false, false);
    let args = flatpak_env_args(&plan);
    let icd_arg = format!("--env=VK_ICD_FILENAMES={SOBER_LAVAPIPE_ICD}");
    assert!(args.contains(&icd_arg), "flatpak needs an explicit ICD: {args:?}");
    let display_arg = format!("--env=DISPLAY={}", plan.display);
    assert!(args.contains(&display_arg), "private display arg missing: {args:?}");
    assert!(args.contains(&"--env=GDK_BACKEND=x11".to_string()));
    assert!(args.contains(&"--env=SDL_VIDEODRIVER=x11".to_string()));
    assert!(
        !args.iter().any(|a| a.contains("WAYLAND_DISPLAY=wayland-1")),
        "the owner's Wayland socket must never be passed: {args:?}"
    );

    // Planted bug: the old path relied on inherited env, which flatpak stripped.
    fn old_inherited_env_args() -> Vec<String> {
        Vec::new()
    }
    assert!(!old_inherited_env_args().contains(&icd_arg));
    assert!(flatpak_env_args(&plan).contains(&icd_arg));
}

#[test]
fn headless_compositor_backend_uses_a_private_socket_only() {
    let backend = select_sober_backend(true, Some("weston"), 4242);
    assert_eq!(backend.name, "headless-wayland");
    assert_eq!(
        backend.wayland_display.as_deref(),
        Some("openro-sober-4242")
    );
    assert!(backend
        .wayland_display
        .as_deref()
        .expect("socket")
        .starts_with(SOBER_WAYLAND_PREFIX));
    assert_ne!(backend.wayland_display.as_deref(), Some("wayland-1"));
    assert!(backend.notes.iter().any(|n| n.contains("renderD128")));
    // A compositor without a render node is not a GPU-backed path.
    assert_eq!(
        select_sober_backend(false, Some("weston"), 4242).name,
        "xvfb-vulkan-lavapipe"
    );
}

#[test]
fn plan_never_carries_the_owner_display_or_wayland_socket() {
    let env = parent_env(&[
        ("DISPLAY", ":0"),
        ("WAYLAND_DISPLAY", "wayland-1"),
        ("SDL_VIDEODRIVER", "wayland"),
    ]);
    for gpu_ok in [true, false] {
        let plan = plan_sober_spawn_with_env(&env, ":0", "muted", false, gpu_ok);
        assert!(plan.private_display);
        assert_ne!(plan.display, ":0");
        assert!(plan.removed_env.iter().any(|k| k == "WAYLAND_DISPLAY"));
        // v1.46.0: cage is Wayland-native; X11 remains only for non-cage plans.
        // The owner-display/socket invariant below is unchanged.
        let wayland = plan.backend == "headless-wayland";
        assert_eq!(
            plan.env.get("GDK_BACKEND").map(String::as_str),
            Some(if wayland { "wayland" } else { "x11" })
        );
        assert_eq!(
            plan.env.get("SDL_VIDEODRIVER").map(String::as_str),
            Some(if wayland { "wayland" } else { "x11" })
        );
        if wayland {
            assert!(plan
                .env
                .get("WAYLAND_DISPLAY")
                .map(String::as_str)
                .map(|s| s.starts_with(SOBER_WAYLAND_PREFIX))
                .unwrap_or(false));
            assert!(plan.removed_env.iter().any(|k| k == "DISPLAY"));
        }
        assert!(plan
            .env
            .values()
            .all(|v| v != "wayland-1" && v != ":0"));
    }
}

#[test]
fn force_software_gl_now_means_software_vulkan_not_gl_only() {
    let mut plan = plan_sober_spawn_with_env(&parent_env(&[]), ":99", "muted", false, true);
    // Reproduce the old path before calling the fix.
    plan.env.insert("LIBGL_ALWAYS_SOFTWARE".to_string(), "1".to_string());
    plan.env.insert("GALLIUM_DRIVER".to_string(), "llvmpipe".to_string());
    assert!(!plan.env.contains_key("VK_ICD_FILENAMES"));

    force_lavapipe_vulkan(&mut plan);
    assert!(!plan.env.contains_key("LIBGL_ALWAYS_SOFTWARE"));
    assert!(!plan.env.contains_key("GALLIUM_DRIVER"));
    assert_eq!(
        plan.env.get("VK_ICD_FILENAMES").map(String::as_str),
        Some(SOBER_LAVAPIPE_ICD)
    );
    assert_eq!(plan.backend, "xvfb-vulkan-lavapipe");
}

#[test]
fn a_sober_crash_dialog_is_never_a_gameplay_frame() {
    // Synthetic reproduction of the saved v1.41 crash frame: grey panel on the
    // left, black root, white text. The old visible-content guard accepts it.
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
    assert!(png_has_visible_content(&crash), "old guard would accept this");
    assert!(
        detect_crash_dialog(&crash).is_some(),
        "the new guard must reject the crash panel"
    );

    let mut game = vec![[0u8, 0u8, 0u8, 255u8]; 1280 * 720];
    for y in 120..600 {
        for x in 200..1100 {
            game[y * 1280 + x] = [(x % 256) as u8, (y % 256) as u8, 120, 255];
        }
    }
    let gameplay = encode_rgba(1280, 720, &game);
    assert!(png_has_visible_content(&gameplay));
    assert!(detect_crash_dialog(&gameplay).is_none());

    let blank = encode_rgba(1280, 720, &vec![[0, 0, 0, 255]; 1280 * 720]);
    assert!(detect_crash_dialog(&blank).is_none());
    assert!(!png_has_visible_content(&blank));

    let real = PathBuf::from(
        "/home/cayleb/Work/scratch/taste-audit/after/sober-v141-client-crash.png",
    );
    if let Ok(bytes) = std::fs::read(&real) {
        assert!(
            detect_crash_dialog(&bytes).is_some(),
            "the saved real crash dialog must be detected"
        );
    }
}

#[test]
fn fatal_graphics_device_log_is_flagged_and_baselined() {
    let text = concat!(
        "info: Roblox: Error [FLog::SurfaceController] Mode 6 failed: Unable to load Vulkan API\n",
        "FATAL: Crash: Sober couldn't find a supported graphics device. You may need to install additional drivers.\n",
        "FATAL: Crash: Previous error is fatal, trying to show GUI error dialog...\n",
    );
    let report = analyze_sober_log_text(text);
    assert!(report.graphics_crash, "the fatal line must flag a crash: {report:?}");
    assert!(!report.crash_lines.is_empty());
    assert!(crash_marker_in_text(text).is_some());

    let clean = analyze_sober_log_text("info: Roblox: Vulkan Device: AMD Radeon 8060S Graphics\n");
    assert!(!clean.graphics_crash);

    // A baseline taken at run start must hide an older crash in latest.log.
    if !sober_log_paths().is_empty() {
        let baseline = sober_log_baseline();
        assert!(
            graphics_crash_since(&baseline).is_none(),
            "a baseline taken at run start must hide the older crash"
        );
    }
}

#[test]
fn live_target_is_pinned_before_any_launch() {
    assert_eq!(
        assert_live_target(LIVE_PROOF_PLACE_ID).expect("approved place"),
        LIVE_PROOF_PLACE_ID
    );
    for bad in [
        "10771116814",
        "112916648108736",
        "94903384555095&universeId=10771116814",
        "12345",
        "",
    ] {
        assert!(assert_live_target(bad).is_err(), "must refuse {bad}");
    }
}

#[test]
fn teardown_tracks_the_compositor_pid_without_pattern_kills() {
    let src = include_str!("../src/sober_runner.rs");
    assert!(src.contains("pub compositor: Option<u32>"));
    assert!(src.contains("signal_pid(pid, \"compositor\")"));
    assert!(src.contains("spawn_headless_compositor"));
    assert!(!src.contains("pkill"));
    assert!(!src.contains("killall"));
}

#[test]
fn live_vulkan_playtest_when_opted_in() {
    if std::env::var("V142_LIVE_PLAYTEST").ok().as_deref() != Some("1") {
        return;
    }
    let place = assert_live_target(
        &std::env::var("V142_PLACE_ID").unwrap_or_else(|_| LIVE_PROOF_PLACE_ID.to_string()),
    )
    .expect("live target");
    let out = PathBuf::from(std::env::var("V142_PROOF_PATH").expect("V142_PROOF_PATH"));
    let mut mgr = SoberManager::new();
    let req = SoberStartRequest {
        project: "v142-live".to_string(),
        display: Some(":196".to_string()),
        geometry: Some("1280x720x24".to_string()),
        place_id: Some(place),
        force_software_gl: std::env::var("V142_FORCE_LAVAPIPE").ok().as_deref() == Some("1"),
        ..Default::default()
    };
    let session = mgr.start(&req).expect("start live Sober");
    assert!(session.muted, "live agent runs stay muted");
    assert!(session.private_display);
    // Exact-PID ledger for the live run (no pattern kills, no /tmp).
    if let Some(pid) = session.pids.child {
        std::fs::write("/home/cayleb/Work/scratch/v142-sober-live.pid", pid.to_string())
            .expect("record launcher PID");
    }
    if let Some(pid) = session.pids.xvfb {
        std::fs::write(
            "/home/cayleb/Work/scratch/v142-sober-live-xvfb.pid",
            pid.to_string(),
        )
        .expect("record Xvfb PID");
    }
    if let Some(pid) = session.pids.compositor {
        std::fs::write(
            "/home/cayleb/Work/scratch/v142-sober-live-compositor.pid",
            pid.to_string(),
        )
        .expect("record compositor PID");
    }
    let shot = mgr
        .screenshot_with_timeout("v142-live", &out, std::time::Duration::from_secs(90))
        .expect("genuine gameplay frame");
    assert_eq!((shot.width, shot.height), (1280, 720));
    let bytes = std::fs::read(&out).expect("read proof PNG");
    assert!(png_has_visible_content(&bytes));
    assert!(
        detect_crash_dialog(&bytes).is_none(),
        "a crash dialog was saved as proof"
    );
    let teardown = mgr.stop("v142-live").expect("stop live Sober");
    assert!(teardown.all_gone, "exact-PID teardown failed: {teardown:?}");
    let _ = std::fs::remove_file("/home/cayleb/Work/scratch/v142-sober-live.pid");
    let _ = std::fs::remove_file("/home/cayleb/Work/scratch/v142-sober-live-xvfb.pid");
    let _ = std::fs::remove_file("/home/cayleb/Work/scratch/v142-sober-live-compositor.pid");
}
