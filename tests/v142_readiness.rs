//! v1.42.0 Subagent C — readiness / publish-gate must never call stale or
//! offline evidence a live Studio pass. Cold-Verifier D5 regression + planted bugs.

use openro_rs::playtest::latest_report_summary;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::Relaxed);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v142-readiness-tests").join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn now_ms() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_millis() as u64
}

fn write_file(path: &Path, text: &str) {
    if let Some(parent) = path.parent() { std::fs::create_dir_all(parent).unwrap(); }
    std::fs::write(path, text).unwrap();
}

fn write_report(pdir: &Path, patch: Value) {
    let fp = openro_rs::study_check::project_fingerprint(pdir).unwrap();
    let mut report = json!({
        "run_id": "p-live-1",
        "build_id": "b1",
        "project": "gate-game",
        "passed": true,
        "mode": "start_play",
        "at": now_ms(),
        "fingerprint": fp,
        "cached": false,
        "kept": false,
        "offline_fallback": false,
        "blank_screenshots": 0,
        "core_loop": {
            "all_passed": true, "all_core_passed": true,
            "move": { "status": "passed", "tested": true, "passed": true },
            "act": { "status": "passed", "tested": true, "passed": true },
            "hud": { "status": "passed", "tested": true, "passed": true }
        }
    });
    if let (Some(obj), Some(patch)) = (report.as_object_mut(), patch.as_object()) {
        for (k, v) in patch { obj.insert(k.clone(), v.clone()); }
    }
    let path = pdir.join("build/reports/b1/p-live-1/report.json");
    write_file(&path, &serde_json::to_string_pretty(&report).unwrap());
}

fn start_server(dir: &Path) -> u16 {
    let data = dir.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
    let port = listener.local_addr().unwrap().port();
    let shared = Shared::with_data_dir(None, "V142 Readiness".into(), data);
    std::thread::spawn(move || { let _ = serve(listener, shared); });
    port
}

fn api_json(port: u16, method: &str, path: &str, body: Option<Value>) -> (u16, Value) {
    let host = format!("127.0.0.1:{port}");
    let payload = body.as_ref().map(|v| v.to_string()).unwrap_or_default();
    let ct = if body.is_some() { "Content-Type: application/json\r\n" } else { "" };
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: {host}\r\n{ct}Content-Length: {}\r\nConnection: close\r\n\r\n{payload}",
        payload.len()
    );
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(30))).unwrap();
    s.write_all(req.as_bytes()).unwrap();
    let mut raw = Vec::new();
    s.read_to_end(&mut raw).unwrap();
    let split = raw.windows(4).position(|w| w == b"\r\n\r\n").unwrap();
    let head = String::from_utf8_lossy(&raw[..split]).to_string();
    let status = head.split_whitespace().nth(1).and_then(|s| s.parse().ok()).unwrap_or(0);
    let body: Value = serde_json::from_slice(&raw[split + 4..]).unwrap_or(Value::Null);
    (status, body)
}

fn tier(res: &Value) -> Value { res["verification_tier"].clone() }

fn gate_check<'a>(res: &'a Value, id: &str) -> &'a Value {
    res["checks"].as_array().unwrap().iter().find(|c| c["id"] == id).unwrap()
}

#[test]
fn summary_refuses_offline_cached_deterministic_and_stale_receipts() {
    let dir = scratch("summary");
    let proj = dir.join("proj");
    write_file(&proj.join("openro.project.json"), &json!({ "name": "GateGame" }).to_string());

    write_report(&proj, json!({}));
    let fresh = latest_report_summary(&proj).unwrap();
    assert_eq!(fresh["passed"], true, "genuine live receipt rejected: {fresh}");
    assert_eq!(fresh["live_studio"], true);
    assert_eq!(fresh["offline_fallback"], false);

    write_report(&proj, json!({ "offline_fallback": true }));
    let offline = latest_report_summary(&proj).unwrap();
    assert_eq!(offline["passed"], false, "offline fallback claimed live: {offline}");
    assert_eq!(offline["live_studio"], false);

    write_report(&proj, json!({ "mode": "deterministic_suite" }));
    let offline_suite = latest_report_summary(&proj).unwrap();
    assert_eq!(offline_suite["passed"], false, "offline suite claimed live: {offline_suite}");

    write_report(&proj, json!({ "cached": true, "kept": true }));
    let cached = latest_report_summary(&proj).unwrap();
    assert_eq!(cached["passed"], false, "cached replay claimed live: {cached}");

    write_report(&proj, json!({ "fingerprint": "0000000000000000000000000000000000000000000000000000000000000000" }));
    let stale_fp = latest_report_summary(&proj).unwrap();
    assert_eq!(stale_fp["passed"], false, "stale fingerprint claimed live: {stale_fp}");

    write_report(&proj, json!({ "at": 1 }));
    let old = latest_report_summary(&proj).unwrap();
    assert_eq!(old["passed"], false, "pre-edit timestamp claimed live: {old}");

    write_report(&proj, json!({ "at": now_ms() + 600_000 }));
    let future = latest_report_summary(&proj).unwrap();
    assert_eq!(future["passed"], false, "future receipt claimed live: {future}");

    // A file modified after the report was stamped invalidates the receipt.
    write_report(&proj, json!({ "at": now_ms().saturating_sub(120_000) }));
    write_file(&proj.join("src/client/Hud.client.luau"), "local x = 1\n");
    let edited = latest_report_summary(&proj).unwrap();
    assert_eq!(edited["passed"], false, "edited tree kept a live claim: {edited}");
}

#[test]
fn readiness_and_publish_gate_fail_closed_on_stale_evidence() {
    let dir = scratch("endpoints");
    let port = start_server(&dir);
    let (st, created) = api_json(port, "POST", "/api/projects/create", Some(json!({
        "name": "GateGame", "universeId": 123456, "placeId": 654321
    })));
    assert_eq!(st, 201, "{created}");
    let pid = created["project"]["id"].as_str().unwrap().to_string();
    let pdir = PathBuf::from(created["project"]["path"].as_str().unwrap());

    // 1. Honest fresh live receipt -> known-good tier.
    write_report(&pdir, json!({}));
    let (st, ready) = api_json(port, "GET", &format!("/api/projects/{pid}/readiness"), None);
    assert_eq!(st, 200, "{ready}");
    assert_eq!(tier(&ready), json!("live_studio"), "fresh live receipt rejected: {ready}");
    assert_eq!(ready["playtest_summary"]["passed"], true, "{ready}");
    let (st, gate) = api_json(port, "POST", &format!("/api/projects/{pid}/publish-gate"), Some(json!({})));
    assert_eq!(st, 200, "{gate}");
    assert_eq!(tier(&gate), json!("live_studio"));
    assert_eq!(gate_check(&gate, "playtest_gate")["ok"], true, "{gate}");

    // 2. Edit a fingerprint-relevant file: both endpoints must drop the live claim.
    write_file(&pdir.join("src/client/Hud.client.luau"), "local status = \"Updated\"\n");
    let (_, ready2) = api_json(port, "GET", &format!("/api/projects/{pid}/readiness"), None);
    assert!(tier(&ready2).is_null(), "stale live claim survived edit: {ready2}");
    assert_eq!(ready2["playtest_summary"]["passed"], false, "{ready2}");
    let (_, gate2) = api_json(port, "POST", &format!("/api/projects/{pid}/publish-gate"), Some(json!({})));
    assert_eq!(gate_check(&gate2, "playtest_gate")["ok"], false, "{gate2}");

    // 3. Offline/fallback evidence can never resurrect it.
    for patch in [
        json!({ "offline_fallback": true }),
        json!({ "mode": "deterministic_suite" }),
        json!({ "cached": true }),
        json!({ "passed": false }),
    ] {
        write_report(&pdir, patch.clone());
        let (_, r) = api_json(port, "GET", &format!("/api/projects/{pid}/readiness"), None);
        assert!(tier(&r).is_null(), "fallback evidence claimed live: patch={patch} r={r}");
        let (_, g) = api_json(port, "POST", &format!("/api/projects/{pid}/publish-gate"), Some(json!({})));
        assert_eq!(gate_check(&g, "playtest_gate")["ok"], false, "patch={patch} g={g}");
    }
}
