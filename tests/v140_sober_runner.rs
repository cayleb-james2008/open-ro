//! OpenRO v1.40.0 — first-class headless/embedded **Sober** runner.
//!
//! Covers the four promises of the Sober runner:
//! - **Confinement**: the child env never sees `WAYLAND_DISPLAY`, the X11 path is
//!   forced, the run lands on a private Xvfb display (never the owner's desktop),
//!   and the owner's D-Bus session is preserved so Sober reuses the Roblox login.
//! - **Muted by default**: audio is routed into the `openro_studio_null` sink and an
//!   audible run needs an explicit unmute request.
//! - **Exact PID lifecycle**: every spawned PID is recorded, stopped by PID, and
//!   gone from `/proc` afterwards (zero orphans).
//! - **Routes**: `POST|GET /api/projects/:slug/playtest/sober/{start,stop,screenshot,logs,status}`.

use openro_rs::agent::Agent;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::server::{serve, Shared};
use openro_rs::sober_runner::{
    analyze_sober_log_text, plan_sober_spawn, plan_sober_spawn_with_env, SoberManager,
    SoberStartRequest, DEFAULT_SOBER_GEOMETRY, SOBER_FLATPAK_APP,
};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

static SEQ: AtomicU64 = AtomicU64::new(1);

/// Scratch space lives under the cargo target dir (never `/tmp`).
fn scratch_dir(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::SeqCst);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| std::env::temp_dir())
        .join("v140-sober-tests");
    let dir = base.join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn start_server(data_dir: PathBuf) -> (u16, std::sync::Arc<Shared>) {
    let listener = TcpListener::bind(("127.0.0.1", 0)).expect("bind loopback");
    let port = listener.local_addr().unwrap().port();
    let agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:9/v1".into(), "stub-model".into(), None),
        LocalPlace::in_memory("SoberTest".into()),
    );
    let shared = Shared::with_data_dir(Some(agent), "SoberTest".to_string(), data_dir);
    let s_clone = std::sync::Arc::clone(&shared);
    std::thread::spawn(move || {
        let _ = serve(listener, s_clone);
    });
    (port, shared)
}

fn api_json(port: u16, method: &str, path: &str, body: Option<Value>) -> (u16, Value) {
    let mut stream = std::net::TcpStream::connect(("127.0.0.1", port)).expect("connect");
    let payload = body.map(|v| v.to_string()).unwrap_or_default();
    let ct = if payload.is_empty() {
        ""
    } else {
        "Content-Type: application/json\r\n"
    };
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{ct}Content-Length: {}\r\nConnection: close\r\n\r\n{payload}",
        payload.len()
    );
    stream.write_all(req.as_bytes()).expect("write");
    stream.flush().ok();
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).expect("read");
    let split = raw
        .windows(4)
        .position(|w| w == b"\r\n\r\n")
        .expect("http header separator");
    let head = String::from_utf8_lossy(&raw[..split]).to_string();
    let status = head
        .lines()
        .next()
        .and_then(|l| l.split_whitespace().nth(1))
        .and_then(|s| s.parse::<u16>().ok())
        .unwrap_or(0);
    let val = serde_json::from_slice(&raw[split + 4..]).unwrap_or_else(|_| {
        json!({ "raw": String::from_utf8_lossy(&raw[split + 4..]).to_string() })
    });
    (status, val)
}

/// POST a raw (possibly malformed) body.
fn api_raw(port: u16, method: &str, path: &str, raw_body: &str) -> (u16, Value) {
    let mut stream = std::net::TcpStream::connect(("127.0.0.1", port)).expect("connect");
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{raw_body}",
        raw_body.len()
    );
    stream.write_all(req.as_bytes()).expect("write");
    stream.flush().ok();
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).expect("read");
    let split = raw
        .windows(4)
        .position(|w| w == b"\r\n\r\n")
        .expect("http header separator");
    let head = String::from_utf8_lossy(&raw[..split]).to_string();
    let status = head
        .lines()
        .next()
        .and_then(|l| l.split_whitespace().nth(1))
        .and_then(|s| s.parse::<u16>().ok())
        .unwrap_or(0);
    let val = serde_json::from_slice(&raw[split + 4..]).unwrap_or_else(|_| {
        json!({ "raw": String::from_utf8_lossy(&raw[split + 4..]).to_string() })
    });
    (status, val)
}

fn pid_alive(pid: u32) -> bool {
    std::path::Path::new(&format!("/proc/{pid}")).exists()
}

fn parent_env(extra: &[(&str, &str)]) -> BTreeMap<String, String> {
    let mut env: BTreeMap<String, String> = std::env::vars().collect();
    for (k, v) in extra {
        env.insert((*k).to_string(), (*v).to_string());
    }
    env
}

// ---------------------------------------------------------------- confinement

#[test]
fn sober_plan_strips_wayland_display_and_forces_the_x11_path() {
    // Deterministically inject an empty compositor list: with cage installed on
    // this host the default plan now correctly selects headless Wayland, while
    // this contract specifically covers the X11 fallback path.
    let plan = openro_rs::sober_runner::plan_sober_spawn_with_probes(
        &std::collections::BTreeMap::new(), ":99", "muted", false, true, &[],
    );
    let _ = plan;
    assert!(
        plan.removed_env.iter().any(|k| k == "WAYLAND_DISPLAY"),
        "WAYLAND_DISPLAY must be removed from the child env: {:?}",
        plan.removed_env
    );
    assert!(
        !plan.env.contains_key("WAYLAND_DISPLAY"),
        "WAYLAND_DISPLAY must never be mapped into the child env"
    );
    assert_eq!(plan.env.get("GDK_BACKEND").map(String::as_str), Some("x11"));
    assert_eq!(plan.env.get("SDL_VIDEODRIVER").map(String::as_str), Some("x11"));
    assert_eq!(plan.geometry, DEFAULT_SOBER_GEOMETRY);
}

#[test]
fn sober_plan_never_uses_the_host_display() {
    let plan = plan_sober_spawn(":99", "muted", false);
    assert!(plan.private_display, "the Sober run must be on a private display");
    let num: u32 = plan
        .display
        .trim_start_matches(':')
        .split('.')
        .next()
        .unwrap_or("0")
        .parse()
        .unwrap_or(0);
    assert!(
        (90..=199).contains(&num),
        "display {} is outside the private range 90-199",
        plan.display
    );
    if let Ok(host) = std::env::var("DISPLAY") {
        assert_ne!(
            plan.display,
            openro_rs::studio_confinement::normalize_display(&host),
            "the Sober run must never land on the owner's desktop"
        );
    }
}

#[test]
fn sober_plan_refuses_an_explicit_host_display_request() {
    let Ok(host) = std::env::var("DISPLAY") else {
        // No host display on this box: the request cannot be the host display.
        return;
    };
    let plan = plan_sober_spawn(&host, "muted", false);
    assert_ne!(
        plan.display,
        openro_rs::studio_confinement::normalize_display(&host),
        "a caller must not be able to force the host desktop display"
    );
    assert!(
        plan.notes.iter().any(|n| n.contains("refusing")),
        "the refusal must be recorded in the plan notes: {:?}",
        plan.notes
    );
}

#[test]
fn sober_plan_preserves_dbus_home_path_and_runtime_dir() {
    let env = parent_env(&[
        ("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus"),
        ("HOME", "/home/tester"),
        ("PATH", "/usr/bin:/bin"),
        ("XDG_RUNTIME_DIR", "/run/user/1000"),
    ]);
    let plan = plan_sober_spawn_with_env(&env, ":99", "muted", false, true);
    assert_eq!(
        plan.env.get("DBUS_SESSION_BUS_ADDRESS").map(String::as_str),
        Some("unix:path=/run/user/1000/bus"),
        "the owner's D-Bus session must survive so Sober reuses the Roblox login"
    );
    assert_eq!(plan.env.get("HOME").map(String::as_str), Some("/home/tester"));
    assert_eq!(plan.env.get("PATH").map(String::as_str), Some("/usr/bin:/bin"));
    assert_eq!(
        plan.env.get("XDG_RUNTIME_DIR").map(String::as_str),
        Some("/run/user/1000")
    );
    assert!(
        !plan.removed_env.iter().any(|k| k == "DBUS_SESSION_BUS_ADDRESS"),
        "D-Bus must never be stripped"
    );
}

// --------------------------------------------------------------------- audio

#[test]
fn sober_plan_defaults_to_muted_and_routes_into_the_null_sink() {
    let plan = plan_sober_spawn(":99", "muted", false);
    assert_eq!(plan.audio_mode, "muted");
    assert!(plan.muted, "agent runs are muted by default");
    assert_eq!(
        plan.env.get("PULSE_SINK").map(String::as_str),
        Some(openro_rs::studio_audio::NULL_SINK_NAME),
        "muted runs must route into the OpenRO null sink"
    );
    assert_eq!(openro_rs::studio_audio::NULL_SINK_NAME, "openro_studio_null");
}

#[test]
fn sober_plan_unmute_requires_an_explicit_request() {
    // Asking for "unmuted" without the explicit request flag stays muted.
    let asked = plan_sober_spawn(":99", "unmuted", false);
    assert!(asked.muted, "an unmuted run must not happen without the explicit request");
    assert_eq!(asked.audio_mode, "muted");
    assert_eq!(
        asked.env.get("PULSE_SINK").map(String::as_str),
        Some(openro_rs::studio_audio::NULL_SINK_NAME)
    );

    // With the explicit request flag the run is audible and no longer redirected.
    let granted = plan_sober_spawn(":99", "unmuted", true);
    assert!(!granted.muted, "an explicit unmute request must be honoured");
    assert_eq!(granted.audio_mode, "unmuted");
    assert!(
        !granted.env.contains_key("PULSE_SINK"),
        "an audible run must not be redirected to the null sink"
    );
    assert!(
        !granted
            .env
            .values()
            .any(|v| v.contains(openro_rs::studio_audio::NULL_SINK_NAME)),
        "an audible run must not mention the null sink"
    );
    assert!(
        granted
            .notes
            .iter()
            .any(|n| n.contains(openro_rs::studio_audio::NULL_SINK_NAME)),
        "the audible run must say in its notes that the null sink is not used: {:?}",
        granted.notes
    );

    // An unknown audio mode also falls back to muted.
    let bogus = plan_sober_spawn(":99", "loud", true);
    assert!(bogus.muted, "an unknown audio mode must fall back to muted");
}

#[test]
fn sober_plan_sets_the_software_fallback_only_when_the_gpu_probe_fails() {
    let env = parent_env(&[]);
    let with_gpu = plan_sober_spawn_with_env(&env, ":99", "muted", false, true);
    assert!(
        !with_gpu.env.contains_key("LIBGL_ALWAYS_SOFTWARE"),
        "a working GPU must not force software rendering"
    );
    assert!(!with_gpu.env.contains_key("GALLIUM_DRIVER"));

    let without_gpu = plan_sober_spawn_with_env(&env, ":99", "muted", false, false);
    assert_eq!(
        without_gpu.env.get("LIBGL_ALWAYS_SOFTWARE").map(String::as_str),
        Some("1")
    );
    assert_eq!(
        without_gpu.env.get("GALLIUM_DRIVER").map(String::as_str),
        Some("llvmpipe")
    );
    assert!(
        without_gpu
            .notes
            .iter()
            .any(|n| n.contains("llvmpipe") || n.to_lowercase().contains("software")),
        "the software fallback must be explained in the notes: {:?}",
        without_gpu.notes
    );
}

// ----------------------------------------------------------------- lifecycle

#[test]
fn sober_module_source_has_no_pattern_kills() {
    let src = include_str!("../src/sober_runner.rs");
    assert!(
        !src.contains("pkill"),
        "the Sober runner must never pattern-kill processes"
    );
    assert!(
        !src.contains("killall"),
        "the Sober runner must never pattern-kill processes"
    );
}

#[test]
fn sober_runner_stops_every_tracked_pid_without_orphans() {
    let mut mgr = SoberManager::new();
    // A harmless long-lived stand-in for the Sober process.
    mgr.set_command_override(Some(("sleep".to_string(), vec!["300".to_string()])));
    let req = SoberStartRequest {
        project: "lifecycle-demo".to_string(),
        display: Some(":190".to_string()),
        ..Default::default()
    };
    let session = mgr.start(&req).expect("start Sober run");
    let child = session.pids.child.expect("a spawned child PID must be recorded");
    let xvfb = session.pids.xvfb.expect("an Xvfb PID must be recorded");
    assert!(pid_alive(child), "the spawned child must be running");
    assert!(pid_alive(xvfb), "Xvfb must be running");

    let teardown = mgr.stop("lifecycle-demo").expect("stop Sober run");
    assert!(teardown.all_gone, "every recorded PID must be gone: {teardown:?}");
    for entry in &teardown.stopped {
        assert!(
            !pid_alive(entry.pid),
            "PID {} ({}) survived the teardown",
            entry.pid,
            entry.role
        );
    }
    assert!(!mgr.is_running("lifecycle-demo"));
}

#[test]
fn sober_runner_refuses_a_second_run_while_one_is_active() {
    let mut mgr = SoberManager::new();
    mgr.set_command_override(Some(("sleep".to_string(), vec!["300".to_string()])));
    let req = SoberStartRequest {
        project: "conflict-demo".to_string(),
        display: Some(":191".to_string()),
        ..Default::default()
    };
    let _ = mgr.start(&req).expect("start Sober run");
    let err = mgr
        .start(&req)
        .expect_err("a second start must be refused");
    assert!(
        err.to_lowercase().contains("already"),
        "the conflict error must say a run is already active: {err}"
    );
    let _ = mgr.stop("conflict-demo");
}

// --------------------------------------------------------------------- logs

#[test]
fn sober_log_analysis_is_structured_and_never_panics() {
    let text = "\
info: Roblox: starting up
ERROR: app: couldn't enter game from URI; will load into app instead
2026-11-28T00:00:00.000Z,0.0,abc,6,Error [DFLog::ScriptError] ScriptError: ReplicatedStorage.Shop:12 attempt to call a nil value
2026-11-28T00:00:01.000Z,0.0,abc,6,Warning [DFLog::AssetLoad] Failed to load asset rbxassetid://1234
2026-11-28T00:00:02.000Z,0.0,abc,6,Info [DFLog::AppShell] Hydration stats: props hydrated 42, placeholders kept 3
";
    let report = analyze_sober_log_text(text);
    assert_eq!(report.fatal_luau_errors.len(), 1, "{report:?}");
    assert!(report.fatal_luau_errors[0].contains("ScriptError"));
    assert_eq!(report.asset_load_errors.len(), 1, "{report:?}");
    assert!(report.asset_load_errors[0].contains("Failed to load asset"));
    assert_eq!(report.hydration.props_hydrated, 42, "{report:?}");
    assert_eq!(report.hydration.placeholder_kept, 3, "{report:?}");
    assert!(
        report.hydration.stats.contains("Hydration stats"),
        "{:?}",
        report.hydration.stats
    );
    assert!(report.client_errors.len() >= 1, "{report:?}");
    assert!(report.raw_tail.contains("Hydration stats"));

    // A missing log is a clean empty result, never a panic.
    let empty = analyze_sober_log_text("");
    assert!(empty.fatal_luau_errors.is_empty());
    assert!(empty.asset_load_errors.is_empty());
    assert!(empty.client_errors.is_empty());
    assert_eq!(empty.hydration.props_hydrated, 0);
    assert_eq!(empty.hydration.placeholder_kept, 0);
    assert!(empty.raw_tail.is_empty());
}

// -------------------------------------------------------------------- routes

#[test]
fn sober_routes_validate_slug_body_double_start_and_unknown_action() {
    let data_dir = scratch_dir("routes");
    std::fs::create_dir_all(data_dir.join("projects").join("demo")).expect("make project dir");
    let (port, shared) = start_server(data_dir);

    // Unknown project slug -> 404.
    let (code, body) = api_json(port, "POST", "/api/projects/nope/playtest/sober/start", Some(json!({})));
    assert_eq!(code, 404, "{body}");

    // Malformed body -> 400.
    let (code, body) = api_raw(port, "POST", "/api/projects/demo/playtest/sober/start", "{not json");
    assert_eq!(code, 400, "{body}");

    // Unknown action -> 404.
    let (code, body) = api_json(port, "POST", "/api/projects/demo/playtest/sober/teleport", Some(json!({})));
    assert_eq!(code, 404, "{body}");

    // Status works before any run and reports a muted, private display.
    let (code, body) = api_json(port, "GET", "/api/projects/demo/playtest/sober/status", None);
    assert_eq!(code, 200, "{body}");
    assert_eq!(body.get("running").and_then(Value::as_bool), Some(false));
    assert_eq!(body.get("muted").and_then(Value::as_bool), Some(true));
    assert_eq!(body.get("audio_mode").and_then(Value::as_str), Some("muted"));
    assert_eq!(body.get("private_display").and_then(Value::as_bool), Some(true));

    // Logs are always structured, even with no Sober log on this box.
    let (code, body) = api_json(port, "GET", "/api/projects/demo/playtest/sober/logs", None);
    assert_eq!(code, 200, "{body}");
    assert!(body.get("fatal_luau_errors").unwrap().is_array(), "{body}");
    assert!(body.get("asset_load_errors").unwrap().is_array(), "{body}");
    assert!(body.get("client_errors").unwrap().is_array(), "{body}");
    assert!(body.get("raw_tail").is_some(), "{body}");
    let hydration = body.get("hydration").expect("hydration report");
    assert!(hydration.get("stats").is_some(), "{body}");
    assert!(hydration.get("props_hydrated").is_some(), "{body}");
    assert!(hydration.get("placeholder_kept").is_some(), "{body}");

    // Start a run (harmless stand-in), then a second start must conflict.
    shared
        .sober
        .lock()
        .unwrap()
        .set_command_override(Some(("sleep".to_string(), vec!["300".to_string()])));
    let (code, body) = api_json(
        port,
        "POST",
        "/api/projects/demo/playtest/sober/start",
        Some(json!({ "display": ":192", "geometry": "1280x720x24" })),
    );
    assert_eq!(code, 200, "{body}");
    assert_eq!(body.get("audio_mode").and_then(Value::as_str), Some("muted"));
    assert_eq!(body.get("muted").and_then(Value::as_bool), Some(true));
    let pids = body.get("pids").expect("tracked pids");
    assert!(pids.get("child").and_then(Value::as_u64).is_some(), "{body}");
    assert!(pids.get("xvfb").and_then(Value::as_u64).is_some(), "{body}");
    let display = body.get("display").and_then(Value::as_str).unwrap_or_default();
    assert!(display.starts_with(':'), "{body}");

    let (code, body) = api_json(
        port,
        "POST",
        "/api/projects/demo/playtest/sober/start",
        Some(json!({ "display": ":192" })),
    );
    assert_eq!(code, 409, "a second start must conflict: {body}");

    // The status route reports the live run.
    let (code, body) = api_json(port, "GET", "/api/projects/demo/playtest/sober/status", None);
    assert_eq!(code, 200, "{body}");
    assert_eq!(body.get("running").and_then(Value::as_bool), Some(true));
    assert!(body.get("started_at").is_some(), "{body}");

    // Stop tears every recorded PID down and says so.
    let (code, body) = api_json(port, "POST", "/api/projects/demo/playtest/sober/stop", Some(json!({})));
    assert_eq!(code, 200, "{body}");
    let stopped = body.get("stopped").expect("stopped pids");
    let list = stopped.as_array().expect("stopped pid list");
    assert!(!list.is_empty(), "{body}");
    for entry in list {
        assert_eq!(entry.get("gone").and_then(Value::as_bool), Some(true), "{body}");
        let pid = entry.get("pid").and_then(Value::as_u64).expect("pid") as u32;
        assert!(!pid_alive(pid), "PID {pid} survived the stop route");
    }
    assert_eq!(body.get("all_gone").and_then(Value::as_bool), Some(true), "{body}");

    // Stopping twice is a clean error, not a panic.
    let (code, body) = api_json(port, "POST", "/api/projects/demo/playtest/sober/stop", Some(json!({})));
    assert_eq!(code, 400, "{body}");
}

#[test]
fn sober_start_route_rejects_an_audible_run_without_an_explicit_request() {
    let data_dir = scratch_dir("routes-audio");
    std::fs::create_dir_all(data_dir.join("projects").join("demo")).expect("make project dir");
    let (port, shared) = start_server(data_dir);
    shared
        .sober
        .lock()
        .unwrap()
        .set_command_override(Some(("sleep".to_string(), vec!["300".to_string()])));

    let (code, body) = api_json(
        port,
        "POST",
        "/api/projects/demo/playtest/sober/start",
        Some(json!({ "audio_mode": "unmuted" })),
    );
    assert_eq!(code, 200, "{body}");
    assert_eq!(
        body.get("muted").and_then(Value::as_bool),
        Some(true),
        "audio_mode 'unmuted' without an explicit unmute request must stay muted: {body}"
    );
    let _ = api_json(port, "POST", "/api/projects/demo/playtest/sober/stop", Some(json!({})));
}

#[test]
fn sober_plan_and_app_constants_are_stable() {
    assert_eq!(SOBER_FLATPAK_APP, "org.vinegarhq.Sober");
    assert_eq!(DEFAULT_SOBER_GEOMETRY, "1280x720x24");
}
