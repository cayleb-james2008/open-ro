//! OpenRO v1.41.0 - confined, muted Sober runner regression tests.
//!
//! All tests are offline and deterministic: launch plan, mute gate, exact-PID
//! teardown of a harmless stand-in, PNG content validation and log parsing.
//! No Roblox account, cloud place or owner display is contacted.

use openro_rs::png_io::encode_rgba;
use openro_rs::sober_runner::{
    analyze_sober_log_text, png_has_visible_content, png_size, roblox_game_url, valid_place_id,
    SoberManager, SoberStartRequest,
};
use std::collections::BTreeMap;
use std::path::PathBuf;

fn parent_env(extra: &[(&str, &str)]) -> BTreeMap<String, String> {
    let mut env: BTreeMap<String, String> = std::env::vars().collect();
    for (k, v) in extra {
        env.insert((*k).to_string(), (*v).to_string());
    }
    env
}

fn pid_alive(pid: u32) -> bool {
    std::path::Path::new(&format!("/proc/{pid}")).exists()
}

// ------------------------------------------------------------- confinement env

#[test]
fn plan_strips_wayland_and_pins_the_private_x11_display() {
    let env = parent_env(&[
        ("DISPLAY", ":0"),
        ("WAYLAND_DISPLAY", "wayland-1"),
        ("SDL_VIDEODRIVER", "wayland"),
    ]);
    // Force the X11 fallback deterministically: this host now has cage, whose
    // headless-Wayland backend correctly injects a PRIVATE WAYLAND_DISPLAY.
    let plan = openro_rs::sober_runner::plan_sober_spawn_with_probes(
        &env, ":0", "muted", false, true, &[],
    );
    assert!(
        plan.removed_env.iter().any(|k| k == "WAYLAND_DISPLAY"),
        "WAYLAND_DISPLAY must be removed: {:?}",
        plan.removed_env
    );
    assert!(!plan.env.contains_key("WAYLAND_DISPLAY"));
    assert_eq!(plan.env.get("SDL_VIDEODRIVER").map(String::as_str), Some("x11"));
    assert_eq!(plan.env.get("GDK_BACKEND").map(String::as_str), Some("x11"));
    assert!(plan.private_display, "the run must be private");
    let num: u32 = plan
        .display
        .trim_start_matches(':')
        .parse()
        .expect("numeric private display");
    assert!((90..=199).contains(&num), "display {} escaped the private range", plan.display);
    assert_ne!(plan.display, ":0", "the owner X display must never be selected");
    assert_eq!(plan.env.get("DISPLAY").map(String::as_str), Some(plan.display.as_str()));
}

#[test]
fn muted_by_default_gate_needs_an_explicit_request() {
    let env = parent_env(&[]);
    let silent =
        openro_rs::sober_runner::plan_sober_spawn_with_env(&env, ":99", "unmuted", false, true);
    assert!(silent.muted, "an audible run without an explicit request must stay muted");
    assert_eq!(silent.audio_mode, "muted");
    assert_eq!(
        silent.env.get("PULSE_SINK").map(String::as_str),
        Some(openro_rs::studio_audio::NULL_SINK_NAME)
    );

    let explicit =
        openro_rs::sober_runner::plan_sober_spawn_with_env(&env, ":99", "unmuted", true, true);
    assert!(!explicit.muted);
    assert!(!explicit.env.contains_key("PULSE_SINK"));

    let bogus = openro_rs::sober_runner::plan_sober_spawn_with_env(&env, ":99", "loud", true, true);
    assert!(bogus.muted, "unknown audio modes fall back to muted");
}

// ------------------------------------------------------------- target pinning

#[test]
fn deep_link_targets_only_the_numeric_place() {
    assert_eq!(
        roblox_game_url("94903384555095"),
        "roblox://experiences/start?placeId=94903384555095"
    );
    assert!(valid_place_id("94903384555095"));
    assert!(!valid_place_id("112916648108736x"));
    assert!(!valid_place_id(""));
    assert!(!valid_place_id("94903384555095&universeId=10771116814"));
    assert!(!roblox_game_url("94903384555095").contains("10771116814"));
}

// --------------------------------------------------------------- teardown plan

#[test]
fn exact_pid_teardown_stops_the_stand_in_and_xvfb() {
    let src = include_str!("../src/sober_runner.rs");
    assert!(!src.contains("pkill"), "no pattern kills in the Sober runner");
    assert!(!src.contains("killall"), "no pattern kills in the Sober runner");

    let mut mgr = SoberManager::new();
    mgr.set_command_override(Some(("sleep".to_string(), vec!["300".to_string()])));
    let req = SoberStartRequest {
        project: "v141-teardown".to_string(),
        display: Some(":194".to_string()),
        ..Default::default()
    };
    let session = mgr.start(&req).expect("start stand-in run");
    let child = session.pids.child.expect("child PID recorded");
    let xvfb = session.pids.xvfb.expect("Xvfb PID recorded");
    assert!(pid_alive(child) && pid_alive(xvfb));

    let teardown = mgr.stop("v141-teardown").expect("stop stand-in run");
    assert!(teardown.all_gone, "every recorded PID must be gone: {teardown:?}");
    for entry in &teardown.stopped {
        assert!(!pid_alive(entry.pid), "PID {} survived", entry.pid);
    }
    assert!(!mgr.is_running("v141-teardown"));
}

// ------------------------------------------------------- screenshot validation

fn png_solid(w: u32, h: u32, px: [u8; 4]) -> Vec<u8> {
    encode_rgba(w, h, &vec![px; (w * h) as usize])
}

#[test]
fn blank_and_flat_frames_are_rejected_but_real_content_passes() {
    let black = png_solid(16, 16, [0, 0, 0, 255]);
    assert_eq!(png_size(&black), Some((16, 16)));
    assert!(!png_has_visible_content(&black), "an all-black frame must not be accepted");

    let flat = png_solid(16, 16, [128, 128, 128, 255]);
    assert!(!png_has_visible_content(&flat), "a single flat colour is not playtest content");

    let mut pixels = vec![[0u8, 0, 0, 255]; 16 * 16];
    for row in 6..10 {
        for col in 4..12 {
            pixels[row * 16 + col] = [255, 255, 255, 255];
        }
    }
    let content = encode_rgba(16, 16, &pixels);
    assert!(png_has_visible_content(&content), "a lit block on black is visible content");

    // The live 1.40.0 frame had 60 white cursor pixels among 921600 black ones:
    // two colours and a mean of 0.000065, but still no playtest content.
    let mut cursor_only = vec![[0u8, 0, 0, 255]; 1280 * 720];
    for i in 0..60 {
        cursor_only[i] = [255, 255, 255, 255];
    }
    assert!(
        !png_has_visible_content(&encode_rgba(1280, 720, &cursor_only)),
        "a cursor speck must not count as a non-black frame"
    );

    assert!(!png_has_visible_content(&black[..40]), "a truncated file is not a screenshot");
}

#[test]
fn planted_bug_negative_a_guard_that_accepts_everything_fails_on_black() {
    fn planted_bug_accept_any_png(bytes: &[u8]) -> bool {
        png_size(bytes).is_some()
    }
    let black = png_solid(8, 8, [0, 0, 0, 255]);
    assert!(planted_bug_accept_any_png(&black), "the planted bug accepts the black frame");
    assert!(
        !png_has_visible_content(&black),
        "the real guard must reject the exact input the planted bug accepts"
    );
    assert!(
        !png_has_visible_content(&encode_rgba(8, 8, &vec![[0, 0, 0, 0]; 64])),
        "fully transparent frames are blank too"
    );
}

// ------------------------------------------------------------------ log parsing

#[test]
fn log_parser_counts_numbers_on_both_sides_of_the_marker() {
    let text = concat!(
        "Hydration stats: 42 props hydrated, 3 placeholders kept
",
        "Hydration stats: props hydrated: 7, placeholder kept: 2
",
        "ERROR: app: couldn't enter game from URI; will load into app instead
",
        "ERROR: app: fatal error in Luau script
",
        "Warning: failed to load asset rbxassetid://1234
",
    );
    let report = analyze_sober_log_text(text);
    assert_eq!(report.hydration.props_hydrated, 49, "{report:?}");
    assert_eq!(report.hydration.placeholder_kept, 5, "{report:?}");
    assert_eq!(report.fatal_luau_errors.len(), 1, "{report:?}");
    assert_eq!(report.asset_load_errors.len(), 1, "{report:?}");
    assert_eq!(report.client_errors.len(), 1, "{report:?}");
    assert!(report.raw_tail.contains("Hydration stats"));
}

#[test]
fn planted_bug_negative_old_count_logic_misses_a_number_before_the_marker() {
    fn planted_bug_count(line: &str, marker: &str) -> Option<u32> {
        let idx = line.to_ascii_lowercase().find(marker)?;
        let before: String = line[..idx]
            .chars()
            .rev()
            .take_while(|c| c.is_ascii_digit())
            .collect();
        if before.is_empty() {
            None
        } else {
            before.chars().rev().collect::<String>().parse().ok()
        }
    }
    let line = "Hydration stats: 42 props hydrated";
    assert_eq!(planted_bug_count(line, "props hydrated"), None);
    assert_eq!(
        analyze_sober_log_text(line).hydration.props_hydrated,
        42,
        "the fixed parser must count the number before the marker"
    );
}

#[test]
fn local_headless_capture_when_requested() {
    // Opt-in live local path: no cloud place, no owner display. Set
    // V141_LOCAL_CAPTURE=1 and V141_CAPTURE_PATH to exercise the real Xvfb ->
    // ffmpeg -> non-black PNG path with a harmless stand-in client.
    if std::env::var("V141_LOCAL_CAPTURE").ok().as_deref() != Some("1") {
        return;
    }
    let out = PathBuf::from(std::env::var("V141_CAPTURE_PATH").expect("V141_CAPTURE_PATH"));
    let standin = std::env::var("V141_STANDIN").unwrap_or_else(|_| "xsetroot".to_string());
    let args = if standin == "xsetroot" {
        vec!["-solid".to_string(), "#3366CC".to_string()]
    } else {
        Vec::new()
    };
    let mut mgr = SoberManager::new();
    mgr.set_command_override(Some((standin, args)));
    let req = SoberStartRequest {
        project: "v141-local".to_string(),
        display: Some(":195".to_string()),
        geometry: Some("1280x720x24".to_string()),
        ..Default::default()
    };
    let session = mgr.start(&req).expect("start local stand-in");
    assert!(session.muted, "local agent runs stay muted");
    assert!(session.private_display);
    let shot = mgr.screenshot("v141-local", &out).expect("non-black local capture");
    assert_eq!((shot.width, shot.height), (1280, 720));
    assert!(png_has_visible_content(&std::fs::read(&out).expect("read capture")));
    let teardown = mgr.stop("v141-local").expect("stop local stand-in");
    assert!(teardown.all_gone, "{teardown:?}");
}

#[test]
fn sink_unload_uses_module_arguments_not_a_sink_index() {
    // v1.45.0: the module-argument teardown now lives in the ownership-checked
    // studio_audio::drop_null_sink helper (sober_runner::unload_null_sink
    // delegates to it). Follow the implementation: same protocol, no sink id.
    let src = format!(
        "{}{}",
        include_str!("../src/sober_runner.rs"),
        include_str!("../src/studio_audio.rs")
    );
    assert!(
        src.contains("list short modules") || src.contains("\"list\", \"short\", \"modules\"")
    );
    assert!(src.contains("module-null-sink"));
    assert!(src.contains("unload-module"));
    assert!(
        !src.contains("pactl unload-module id"),
        "never unload by the sink id from list short sinks"
    );
    assert!(
        src.contains("drop_null_sink"),
        "teardown must stay ownership-checked"
    );
}

#[test]
fn force_software_gl_is_opt_in_and_never_implicit() {
    let req = SoberStartRequest::new("steal-a-meme-pack");
    assert!(
        !req.force_software_gl,
        "software GL must be an explicit confined-session request: {req:?}"
    );
}
