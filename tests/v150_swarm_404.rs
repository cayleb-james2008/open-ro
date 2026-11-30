//! OpenRO v1.50.0 — post-restart swarm reconciliation + chat-model contract.
//!
//! Invariants (defined before the fix):
//!   1. Unknown/stale run ids are a natural daemon-restart condition, not bad
//!      input: monitor-tick/board/event/bounce/dissolve answer 200 tombstones.
//!   2. Genuine invalid input (missing ?id, wrong method, non-loopback) still
//!      rejects with its original status; a live run is never marked absent.
//!   3. An empty/absent active id neither panics nor 404s.
//!   4. The frontend Model panel and composer label share one resolved choice
//!      defaulting to Go / opencode-go / hy4-flash-free / high.

use openro_rs::agent::Agent;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::PathBuf;

#[path = "../src/swarm_default.rs"]
mod swarm_default;

static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);

fn scratch_dir(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from("target"));
    let dir = base
        .join("v150-swarm-tests")
        .join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn start_server(data_dir: PathBuf) -> u16 {
    let listener = TcpListener::bind(("127.0.0.1", 0)).expect("bind loopback");
    let port = listener.local_addr().unwrap().port();
    let agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:9/v1".into(), "stub-model".into(), None),
        LocalPlace::in_memory("Swarm404Test".into()),
    );
    let shared = Shared::with_data_dir(Some(agent), "Swarm404Test".to_string(), data_dir);
    std::thread::spawn(move || {
        let _ = serve(listener, shared);
    });
    port
}

fn api(port: u16, method: &str, path: &str, body: Option<Value>) -> (u16, Value) {
    let mut stream = std::net::TcpStream::connect(("127.0.0.1", port)).expect("connect");
    let payload = body.map(|v| v.to_string()).unwrap_or_default();
    let ct = if payload.is_empty() { "" } else { "Content-Type: application/json\r\n" };
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{ct}Content-Length: {}\r\nConnection: close\r\n\r\n{payload}",
        payload.len()
    );
    stream.write_all(req.as_bytes()).expect("write");
    stream.flush().ok();
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).expect("read");
    let split = raw.windows(4).position(|w| w == b"\r\n\r\n").expect("header separator");
    let head = String::from_utf8_lossy(&raw[..split]).to_string();
    let status = head
        .lines()
        .next()
        .and_then(|l| l.split_whitespace().nth(1))
        .and_then(|s| s.parse::<u16>().ok())
        .unwrap_or(0);
    let val = serde_json::from_slice(&raw[split + 4..])
        .unwrap_or_else(|_| json!({ "raw": String::from_utf8_lossy(&raw[split + 4..]) }));
    (status, val)
}

fn plan(port: u16, task: &str) -> (u16, Value) {
    api(port, "POST", "/api/swarm/default/plan", Some(json!({ "task": task })))
}

/// Planted-bug check: reverting `swarm_absent_response` in server.rs back to
/// `respond_err(stream, "404 Not Found", "unknown swarm run")` makes the first
/// `assert_eq!(status, 200)` below fail on a fresh daemon with an empty registry.
#[test]
fn stale_swarm_id_returns_absent_tombstone_not_404() {
    let port = start_server(scratch_dir("stale"));
    let q = "?id=sw-stale-404";

    // A browser that survived a restart polls the same dead id forever. Three
    // consecutive ticks must all be clean 200 tombstones, never a 404.
    for _ in 0..3 {
        let (status, body) = api(
            port,
            "POST",
            &format!("/api/swarm/default/monitor-tick{q}"),
            Some(json!({})),
        );
        assert_eq!(status, 200, "stale monitor-tick must not 404: {body}");
        assert_eq!(body["ok"], true, "tombstone must be well-formed: {body}");
        assert_eq!(body["state"].as_str(), Some("absent"), "missing state marker: {body}");
        assert_eq!(body["posts"].as_array().map(Vec::len), Some(0), "tombstone posts: {body}");
        assert_eq!(body["tick"].as_u64(), Some(0), "tombstone tick: {body}");
    }

    // Related board/mutation endpoints reconcile the same way.
    let (status, board) = api(port, "GET", &format!("/api/swarm/default/board{q}"), None);
    assert_eq!(status, 200, "stale board must not 404: {board}");
    assert_eq!(board["ok"], true);
    assert_eq!(board["state"].as_str(), Some("absent"));
    assert!(board["board"].is_null(), "absent board must be null, not a fake snapshot: {board}");

    for (action, payload, key) in [
        ("event", json!({"type": "post", "author": "human", "text": "hello"}), "post"),
        ("bounce", json!({"task_id": "t1", "reason": "retry"}), "post"),
        ("dissolve", json!({}), "summary"),
    ] {
        let (status, body) = api(
            port,
            "POST",
            &format!("/api/swarm/default/{action}{q}"),
            Some(payload),
        );
        assert_eq!(status, 200, "stale {action} must not 404: {body}");
        assert_eq!(body["ok"], true, "stale {action} tombstone: {body}");
        assert_eq!(body["state"].as_str(), Some("absent"), "stale {action} state: {body}");
        assert!(body[key].is_null(), "stale {action} {key} must be null: {body}");
    }

    // Validation at the trust boundary is unchanged.
    let (status, body) = api(port, "POST", "/api/swarm/default/monitor-tick", Some(json!({})));
    assert_eq!(status, 400, "missing ?id must still be rejected: {body}");
    assert_eq!(body["ok"], false);
    let (status, body) = api(
        port,
        "GET",
        &format!("/api/swarm/default/monitor-tick{q}"),
        None,
    );
    assert_eq!(status, 405, "wrong method must still be rejected: {body}");
}

/// An empty/absent active id must not panic or 404, and the guard must not
/// swallow live runs: a real id still reports a real tick with no absent marker.
#[test]
fn absent_active_id_is_safe_and_live_runs_are_unchanged() {
    let port = start_server(scratch_dir("absent-id"));
    let (status, body) = api(
        port,
        "POST",
        "/api/swarm/default/monitor-tick?id=",
        Some(json!({})),
    );
    assert_eq!(status, 200, "empty active id must not 404: {body}");
    assert_eq!(body["ok"], true);
    assert_eq!(body["state"].as_str(), Some("absent"));
    assert_eq!(body["posts"].as_array().map(Vec::len), Some(0));

    let (status, created) = plan(port, "fix the spawn point in the base manager");
    assert_eq!(status, 200, "plan failed: {created}");
    let id = created["id"].as_str().expect("run id");
    let (status, tick) = api(
        port,
        "POST",
        &format!("/api/swarm/default/monitor-tick?id={id}"),
        Some(json!({})),
    );
    assert_eq!(status, 200, "live tick failed: {tick}");
    assert_eq!(tick["ok"], true);
    assert_eq!(tick["state"].as_str(), None, "a live run must not be marked absent: {tick}");
    assert!(tick["tick"].as_u64().unwrap_or(0) >= 1, "live tick must advance: {tick}");
}

/// The state machine itself must tolerate an empty (absent) board: no roster,
/// no briefs, no posts. A planted `.unwrap()` on an empty roster fails here.
#[test]
fn monitor_tick_on_empty_state_does_not_panic() {
    use swarm_default::{SwarmPlan, SwarmState, TaskSize};
    let mut state = SwarmState {
        plan: SwarmPlan {
            goal: String::new(),
            size: TaskSize::SmallScopedFix,
            director: String::new(),
            briefs: Vec::new(),
            roster: Vec::new(),
        },
        log: Vec::new(),
        next_seq: 1,
        tick: 0,
        dissolved: false,
        dissolution: None,
        team_run_id: None,
        team_last_seq: 0,
        activity: Vec::new(),
        id: None,
        project_id: None,
        saved_at_ms: 0,
    };
    let posts = swarm_default::monitor_tick(&mut state);
    assert!(posts.is_empty(), "empty board must not wake anyone: {posts:?}");
    assert_eq!(state.tick, 1, "tick must still advance exactly once");
}

/// Cross-language source contract. Rust cannot execute TS, so this pins the
/// single source of truth in App.tsx: default Go/opencode-go/hy4-flash-free/high,
/// panel and composer both derived from it, and a fixed 429 fallback notice.
/// A planted mismatch (Zen default, hardcoded Hydrogen label, or a hardcoded
/// model string in the composer) fails this test.
#[test]
fn chat_model_default_and_composer_label_are_consistent() {
    const APP: &str = include_str!("../frontend/src/App.tsx");
    assert!(
        APP.contains("const DEFAULT_CHAT_MODEL: ChatModelChoice = { provider: \"opencode-go\", model: \"hy4-flash-free\", effort: \"high\" };"),
        "resolved default must be Go / hy4-flash-free / high"
    );
    assert!(APP.contains("{chatModel.model}"), "composer label must render the resolved model");
    assert!(APP.contains("{chatModel.effort}"), "composer label must render the resolved effort");
    assert!(APP.contains("provider={chatModel.provider}"), "model panel must share the resolved provider");
    assert!(APP.contains("effort={chatModel.effort}"), "model panel must share the resolved effort");
    assert!(
        !APP.contains("useState<ZengoProviderId>(\"opencode\")"),
        "Zen must not be the default provider"
    );
    assert!(!APP.contains("gemini-4-hydrogen-high"), "Hydrogen must not be the chat default");
    assert!(APP.contains("degradeToGo(chatModel.effort)"), "Zen 429 must degrade to Go/CLI");
    assert!(APP.contains("GO_FALLBACK_NOTICE"), "fallback must use a fixed plain-text notice");
}
