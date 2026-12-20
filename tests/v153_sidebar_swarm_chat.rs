//! OpenRO v1.53.0 — Sidebar swarm chat persistence & auto-titling tests.
//!
//! Verifies that creating a sidebar chat, starting a swarm run from it
//! (`POST /api/swarm/default/plan`), and sending follow-up user messages
//! (`POST /api/swarm/default/event`) bind `swarm_run_id` onto the chat,
//! auto-title `"New chat"` from the task, record user lines in `/api/thread`,
//! survive server restarts (`chats.json`), and stay backward-compatible with
//! legacy `chats.json` entries that lack `swarm_run_id`.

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
    let dir = base
        .join("v153-sidebar-swarm-tests")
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
        LocalPlace::in_memory("SidebarSwarmTest".into()),
    );
    let shared = Shared::with_data_dir(Some(agent), "SidebarSwarmTest".to_string(), data_dir);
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
    let split = raw
        .windows(4)
        .position(|w| w == b"\r\n\r\n")
        .expect("header separator");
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

#[test]
fn swarm_plan_and_event_persist_chat_binding_title_and_lines_across_restart() {
    let data_dir = scratch_dir("persist");
    let port1 = start_server(data_dir.clone());

    let (st, created) = api(port1, "POST", "/api/chats", Some(json!({})));
    assert_eq!(st, 201, "create chat failed: {created}");
    let chat_id = created["id"].as_str().expect("chat id").to_string();
    assert_eq!(created["title"], "New chat");
    assert!(created["swarm_run_id"].is_null());

    let goal = "Build an anime egg steal game with rare pedestal hatches and crispy forge polish";
    let (st, planned) = api(
        port1,
        "POST",
        "/api/swarm/default/plan",
        Some(json!({ "task": goal, "chat_id": chat_id })),
    );
    assert_eq!(st, 200, "plan failed: {planned}");
    let run_id = planned["id"].as_str().expect("swarm run id").to_string();

    let (st, chats) = api(port1, "GET", "/api/chats", None);
    assert_eq!(st, 200);
    let chat_entry = chats["chats"]
        .as_array()
        .unwrap()
        .iter()
        .find(|c| c["id"] == chat_id)
        .expect("created chat in list");
    assert_eq!(chat_entry["swarm_run_id"], run_id);
    let title = chat_entry["title"].as_str().expect("title");
    assert_ne!(title, "New chat");
    assert!(title.chars().count() <= 48, "title exceeded 48 chars: {title}");
    assert!(title.starts_with("Build an anime egg steal game"), "unexpected title: {title}");

    let (st, thread) = api(port1, "GET", "/api/thread", None);
    assert_eq!(st, 200);
    let lines: Vec<&str> = thread["thread"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|v| v.as_str())
        .collect();
    assert!(lines.contains(&format!("You: {goal}").as_str()), "missing initial goal line: {lines:?}");

    // Switch away to a second chat, then post a human message to the first swarm;
    // it must still file into the first chat rather than leaking into the second.
    let (st, second) = api(port1, "POST", "/api/chats", Some(json!({})));
    assert_eq!(st, 201);
    let second_id = second["id"].as_str().unwrap().to_string();

    let (st, ev_res) = api(
        port1,
        "POST",
        &format!("/api/swarm/default/event?id={run_id}"),
        Some(json!({ "type": "post", "author": "human", "text": "@director Add rare dragon aura egg pedestal" })),
    );
    assert_eq!(st, 200, "event post failed: {ev_res}");

    let (_, thread2) = api(port1, "GET", "/api/thread", None);
    assert_eq!(thread2["thread"].as_array().unwrap().len(), 0, "second chat should stay clean");

    // Simulate daemon restart against the same data_dir.
    let port2 = start_server(data_dir);
    let (st, chats2) = api(port2, "GET", "/api/chats", None);
    assert_eq!(st, 200);
    let reloaded = chats2["chats"]
        .as_array()
        .unwrap()
        .iter()
        .find(|c| c["id"] == chat_id)
        .expect("chat persisted across restart");
    assert_eq!(reloaded["swarm_run_id"], run_id);
    assert_eq!(reloaded["title"], title);
    let reloaded_second = chats2["chats"]
        .as_array()
        .unwrap()
        .iter()
        .find(|c| c["id"] == second_id)
        .expect("second chat persisted");
    assert!(reloaded_second["swarm_run_id"].is_null());

    let (st, _) = api(port2, "POST", "/api/chats/select", Some(json!({ "id": chat_id })));
    assert_eq!(st, 200);
    let (st, thread_after) = api(port2, "GET", "/api/thread", None);
    assert_eq!(st, 200);
    let after_lines: Vec<&str> = thread_after["thread"]
        .as_array()
        .unwrap()
        .iter()
        .filter_map(|v| v.as_str())
        .collect();
    assert!(after_lines.contains(&format!("You: {goal}").as_str()));
    assert!(after_lines.contains(&"You: Add rare dragon aura egg pedestal"));
}

#[test]
fn legacy_chats_json_without_swarm_run_id_loads_cleanly() {
    let data_dir = scratch_dir("legacy");
    std::fs::write(
        data_dir.join("chats.json"),
        json!({
            "chats": [
                { "id": "legacy-1", "title": "Old chat", "lines": ["You: hello"] }
            ],
            "active": "legacy-1"
        })
        .to_string(),
    )
    .expect("write legacy chats.json");

    let port = start_server(data_dir);
    let (st, chats) = api(port, "GET", "/api/chats", None);
    assert_eq!(st, 200, "GET /api/chats failed: {chats}");
    assert_eq!(chats["active"], "legacy-1");
    assert_eq!(chats["chats"][0]["title"], "Old chat");
    assert!(chats["chats"][0]["swarm_run_id"].is_null());
}
