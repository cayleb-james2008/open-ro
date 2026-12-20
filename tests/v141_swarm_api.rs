//! OpenRO v1.41.0 — Swarm-by-default HTTP routes.
//!
//! Verifies that a plain chat task creates one public board, that the board is
//! the only channel, and that the full claim -> write -> verify -> dissolve
//! lifecycle is observable over REST. No private worker-to-worker channel exists.

use openro_rs::agent::Agent;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::PathBuf;

static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);

fn scratch_dir(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base.join("v141-swarm-tests").join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn start_server(data_dir: PathBuf) -> u16 {
    let listener = TcpListener::bind(("127.0.0.1", 0)).expect("bind loopback");
    let port = listener.local_addr().unwrap().port();
    let agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:9/v1".into(), "stub-model".into(), None),
        LocalPlace::in_memory("SwarmApiTest".into()),
    );
    // The AI is chosen in Settings (a local stub here); nothing is picked for the run.
    openro_rs::config::RuntimeConfig { base_url: Some("http://127.0.0.1:9/v1".into()), provider: Some("openai".into()), ..Default::default() }
        .save(&data_dir)
        .unwrap();
    let shared = Shared::with_data_dir(Some(agent), "SwarmApiTest".to_string(), data_dir);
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
    api(port, "POST", "/api/swarm/default/plan", Some(json!({ "task": task, "force": true })))
}

#[test]
fn small_chat_task_starts_no_swarm_unless_forced() {
    let port = start_server(scratch_dir("chat"));
    let (status, body) = api(
        port,
        "POST",
        "/api/swarm/default/plan",
        Some(json!({ "task": "fix the spawn point in the base manager" })),
    );
    assert_eq!((status, &body["swarm"]), (200, &json!(false)), "{body}");
    assert!(body.get("id").is_none(), "{body}");
}

#[test]
fn swarm_default_small_fix_has_director_worker_tester() {
    let port = start_server(scratch_dir("small"));
    let (status, body) = plan(port, "fix the spawn point in the base manager");
    assert_eq!(status, 200, "plan failed: {body}");
    assert_eq!(body["ok"], true);
    let id = body["id"].as_str().unwrap_or_else(|| panic!("no run id; body={body}"));
    assert!(id.starts_with("sw-"), "unexpected id: {id}");
    let board = &body["board"];
    assert_eq!(board["size"], "small_scoped_fix", "wrong team size: {board}");
    let roster = board["roster"].as_array().expect("roster");
    assert_eq!(
        roster.len(),
        4,
        "small fix bound to teamwork must have Coordinator + Worker + Tester + Verifier: {roster:?}"
    );
    let names: Vec<&str> = roster.iter().filter_map(|m| m["name"].as_str()).collect();
    assert!(
        names.contains(&"coordinator")
            && names.contains(&"worker")
            && names.contains(&"tester")
            && names.contains(&"verifier")
    );
    assert_eq!(board["briefs"].as_array().unwrap().len(), 1);
    assert!(board["posts"].as_array().unwrap().len() >= 1, "board must be seeded publicly");
}

#[test]
fn swarm_default_full_game_has_standing_roles_and_disjoint_briefs() {
    let port = start_server(scratch_dir("full"));
    let (status, body) = plan(
        port,
        "build a full steal game with UI, systems, monetization and store marketing",
    );
    assert_eq!(status, 200, "plan failed: {body}");
    let board = &body["board"];
    assert_eq!(board["size"], "full_studio", "wrong team size: {board}");
    let names: Vec<&str> = board["roster"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|m| m["name"].as_str())
        .collect();
    for role in ["director", "architect", "sculptor", "artisan", "lookdev", "engineer", "juice", "economist", "critic", "monitor"] {
        assert!(names.contains(&role), "missing standing role {role}: {names:?}");
    }
    let briefs = board["briefs"].as_array().unwrap();
    assert!(briefs.len() >= 4, "full studio needs several briefs: {briefs:?}");
    for b in briefs {
        let owner = b["owner"].as_str().unwrap();
        assert!(!matches!(owner, "director" | "tester" | "critic" | "critic_2" | "monitor"), "non-author owns brief: {b}");
        let owns = b["owns"].as_array().unwrap();
        assert!(!owns.is_empty(), "brief must own something: {b}");
    }
    let mut paths: Vec<String> = Vec::new();
    for b in briefs {
        for p in b["owns"].as_array().unwrap() {
            let path = p.as_str().unwrap().to_string();
            assert!(!paths.contains(&path), "overlapping ownership: {path}");
            paths.push(path);
        }
    }
}

#[test]
fn board_is_the_only_channel_through_full_lifecycle() {
    let port = start_server(scratch_dir("lifecycle"));
    let (_, plan_body) = plan(port, "fix the base manager spawn point");
    let id = plan_body["id"].as_str().unwrap();
    let q = format!("?id={id}");
    let brief = plan_body["board"]["briefs"][0].clone();
    let task_id = brief["id"].as_str().unwrap();
    let owner = brief["owner"].as_str().unwrap();
    let verifier = brief["verifier"].as_str().unwrap();

    let (s, post) = api(
        port,
        "POST",
        &format!("/api/swarm/default/event{q}"),
        Some(json!({"type": "post", "author": "human", "text": "please keep the fallback pad"})),
    );
    assert_eq!(s, 200, "post event failed: {post}");
    assert_eq!(post["post"]["kind"], "post");

    for ev in [
        json!({"type": "claim", "task_id": task_id, "member": owner}),
        json!({"type": "write", "member": owner, "paths": brief["owns"].clone()}),
        json!({"type": "submit_for_verification", "task_id": task_id, "verifier": verifier}),
        json!({"type": "verify_with_proof", "task_id": task_id, "verifier": verifier, "passed": true, "proof": ["luau_check", "playtest"]}),
    ] {
        let (s, v) = api(port, "POST", &format!("/api/swarm/default/event{q}"), Some(ev.clone()));
        assert_eq!(s, 200, "event {ev} failed: {v}");
    }

    let (s, tick) = api(port, "POST", &format!("/api/swarm/default/monitor-tick{q}"), Some(json!({})));
    assert_eq!(s, 200, "monitor tick failed: {tick}");
    assert!(tick["tick"].as_u64().unwrap() >= 1);

    let (s, dissolved) = api(port, "POST", &format!("/api/swarm/default/dissolve{q}"), Some(json!({})));
    assert_eq!(s, 200);
    assert!(dissolved["summary"].is_object(), "expected dissolution summary: {dissolved}");

    let (s, board_body) = api(port, "GET", &format!("/api/swarm/default/board{q}"), None);
    assert_eq!(s, 200);
    let board = &board_body["board"];
    assert_eq!(board["dissolved"], true);
    assert_eq!(board["briefs"][0]["status"], "verified");
    let posts = board["posts"].as_array().unwrap();
    let texts: Vec<&str> = posts.iter().filter_map(|p| p["text"].as_str()).collect();
    assert!(texts.iter().any(|t| t.contains("fallback pad")), "public post missing from board: {texts:?}");
    assert!(texts.iter().any(|t| t.contains("verified") || t.contains("verif")), "verifier post missing");

    // No further writes are allowed after dissolution; this is a public board error.
    let (s, err) = api(
        port,
        "POST",
        &format!("/api/swarm/default/event{q}"),
        Some(json!({"type": "post", "author": "worker", "text": "late"})),
    );
    assert_eq!(s, 400, "post-dissolution write must fail: {err}");
}

#[test]
fn verifier_bounce_is_public_and_limited() {
    let port = start_server(scratch_dir("bounce"));
    let (_, plan_body) = plan(port, "fix the spawn point");
    let id = plan_body["id"].as_str().unwrap();
    let q = format!("?id={id}");
    let task_id = plan_body["board"]["briefs"][0]["id"].as_str().unwrap();
    let owner = plan_body["board"]["briefs"][0]["owner"].as_str().unwrap();
    let verifier = plan_body["board"]["briefs"][0]["verifier"].as_str().unwrap();
    for ev in [
        json!({"type": "claim", "task_id": task_id, "member": owner}),
        json!({"type": "submit_for_verification", "task_id": task_id, "verifier": verifier}),
    ] {
        let (s, v) = api(port, "POST", &format!("/api/swarm/default/event{q}"), Some(ev.clone()));
        assert_eq!(s, 200, "setup event {ev} failed: {v}");
    }
    for reason in ["wrong path", "missing fallback", "still wrong"] {
        let (s, v) = api(
            port,
            "POST",
            &format!("/api/swarm/default/bounce{q}"),
            Some(json!({"task_id": task_id, "reason": reason})),
        );
        assert_eq!(s, 200, "bounce failed: {v}");
        assert_eq!(v["post"]["is_bounce"], true, "bounce must be marked on the public board: {v}");
    }
    let (s, v) = api(
        port,
        "POST",
        &format!("/api/swarm/default/bounce{q}"),
        Some(json!({"task_id": task_id, "reason": "one too many"})),
    );
    assert_eq!(s, 200, "bounce limit escalates publicly: {v}");
    let escalation = v["post"]["text"].as_str().unwrap();
    assert!(
        escalation.contains("[escalate]")
            && (escalation.contains("@coordinator") || escalation.contains("@director")),
        "missing escalation: {escalation}"
    );
    let (s, board_body) = api(port, "GET", &format!("/api/swarm/default/board{q}"), None);
    assert_eq!(s, 200);
    let bounces = board_body["board"]["posts"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|p| p["is_bounce"] == true)
        .count();
    assert_eq!(bounces, 4, "every bounce and escalation must be on the public board: {bounces}");
}

#[test]
fn swarm_routes_fail_closed_on_bad_input() {
    let port = start_server(scratch_dir("negative"));
    let (s, v) = api(port, "POST", "/api/swarm/default/plan", Some(json!({"task": ""})));
    assert_eq!(s, 400, "empty task must fail: {v}");
    let (s, v) = api(port, "GET", "/api/swarm/default/plan", None);
    assert_eq!(s, 405, "GET /plan must fail: {v}");
    let (s, v) = api(port, "GET", "/api/swarm/default/board?id=nope", None);
    assert_eq!(s, 404, "unknown run must fail: {v}");
    let (s, v) = api(
        port,
        "POST",
        "/api/swarm/default/event?id=nope",
        Some(json!({"type": "post", "author": "worker", "text": "x"})),
    );
    assert_eq!(s, 404, "unknown run event must fail: {v}");
}
