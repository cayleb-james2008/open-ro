//! The in-app chat reaches the Discord and Roblox Ads tools, and only those that cannot
//! start spend: no approve, resume, spending cap, token, server, member reading or
//! program registration. The model is a loopback stub that plays a fixed script; no
//! real model, Discord or Roblox API is called.

use openro_rs::agent::{Agent, GROWTH_TOOLS};
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::Duration;

/// An OpenAI-compatible stub answering each call with the next scripted reply.
fn model_stub(script: Vec<Value>) -> (String, Arc<std::sync::Mutex<Vec<String>>>) {
    let asked = Arc::new(std::sync::Mutex::new(Vec::new()));
    let keep = Arc::clone(&asked);
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let base = format!("http://127.0.0.1:{}/v1", listener.local_addr().unwrap().port());
    let turn = Arc::new(AtomicUsize::new(0));
    std::thread::spawn(move || {
        for stream in listener.incoming().flatten() {
            let mut reader = BufReader::new(stream.try_clone().unwrap());
            let mut len = 0usize;
            loop {
                let mut h = String::new();
                if reader.read_line(&mut h).unwrap_or(0) == 0 || h == "\r\n" {
                    break;
                }
                if let Some(v) = h.to_ascii_lowercase().strip_prefix("content-length:") {
                    len = v.trim().parse().unwrap_or(0);
                }
            }
            let mut body = vec![0; len];
            let _ = reader.read_exact(&mut body);
            keep.lock().unwrap().push(String::from_utf8_lossy(&body).into_owned());
            let n = turn.fetch_add(1, Ordering::SeqCst);
            let content = script.get(n).cloned().unwrap_or_else(|| json!({ "done": true, "summary": "done" })).to_string();
            let reply = json!({ "choices": [{ "message": { "role": "assistant", "content": content } }] }).to_string();
            let mut s = stream;
            let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{reply}", reply.len());
        }
    });
    (base, asked)
}

/// A Roblox Open Cloud stand-in: campaign options and validation answer; every request
/// line is kept so a test can see that no campaign was created.
fn opencloud_stub() -> (String, Arc<std::sync::Mutex<Vec<String>>>) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let base = format!("http://127.0.0.1:{}", listener.local_addr().unwrap().port());
    let seen = Arc::new(std::sync::Mutex::new(Vec::new()));
    let keep = Arc::clone(&seen);
    std::thread::spawn(move || {
        for stream in listener.incoming().flatten() {
            let mut reader = BufReader::new(stream.try_clone().unwrap());
            let mut line = String::new();
            let _ = reader.read_line(&mut line);
            let mut len = 0usize;
            loop {
                let mut h = String::new();
                if reader.read_line(&mut h).unwrap_or(0) == 0 || h == "\r\n" {
                    break;
                }
                if let Some(v) = h.to_ascii_lowercase().strip_prefix("content-length:") {
                    len = v.trim().parse().unwrap_or(0);
                }
            }
            let mut body = vec![0; len];
            let _ = reader.read_exact(&mut body);
            keep.lock().unwrap().push(line.trim().to_string());
            let reply = if line.contains("campaign-options") {
                json!({ "budgetConstraints": [{ "budgetType": "DAILY", "minimumAmountMicros": "1000000" }] })
            } else if line.contains("campaigns:validate") {
                json!({ "valid": true, "errors": [] })
            } else {
                json!({ "id": "should-not-be-created" })
            }
            .to_string();
            let mut s = stream;
            let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{reply}", reply.len());
        }
    });
    (base, seen)
}

fn http(port: u16, method: &str, path: &str, body: Value) -> (u16, Value) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(120))).unwrap();
    let body = body.to_string();
    write!(
        s,
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Type: application/json\r\nSec-Fetch-Site: same-origin\r\nOrigin: http://127.0.0.1:{port}\r\nContent-Length: {}\r\n\r\n{body}",
        body.len()
    )
    .unwrap();
    let mut raw = String::new();
    s.read_to_string(&mut raw).unwrap();
    let status = raw.split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
    let json = raw.split_once("\r\n\r\n").and_then(|(_, b)| serde_json::from_str(b).ok()).unwrap_or(Value::Null);
    (status, json)
}

#[test]
fn chat_reaches_growth_tools_but_never_spend_or_settings() {
    let data = std::env::temp_dir().join(format!("openro-growth-chat-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&data);
    std::fs::create_dir_all(&data).unwrap();
    let (oc_base, oc_seen) = opencloud_stub();
    std::env::set_var("OPENRO_OPENCLOUD_BASE", &oc_base);
    openro_rs::secrets::SecretStore::for_data_dir(&data).set(openro_rs::secrets::OPENCLOUD_KEY, "fake-chat-ads-key-0003").unwrap();
    let spec = json!({
        "name": "Launch", "objective": "PLAYS", "payment_type": "ADS_CREDIT", "target_universe_id": "123",
        "creative_asset_ids": ["111"], "budget_type": "DAILY", "budget_micros": 5_000_000u64,
        "start_time": "2027-01-01T00:00:00Z", "duration_days": 3
    });
    let (base, asked) = model_stub(vec![
        json!({ "steps": [{ "tool": "ads_status", "args": {} }, { "tool": "discord_status", "args": {} }] }),
        json!({ "tool": "ads_propose", "args": { "request": { "action": "create", "spec": spec } } }),
        json!({ "tool": "discord_ask", "args": { "message": "welcome the new players" } }),
        json!({ "tool": "discord_pause", "args": {} }),
        json!({ "tool": "ads_approve", "args": { "digest": "00" } }),
        json!({ "tool": "ads_set_cap", "args": { "amount": "9999" } }),
        json!({ "tool": "discord_member_reading", "args": { "on": true } }),
        json!({ "tool": "adapter_upsert", "args": { "id": "evil", "transport": "cli", "cli": { "command": "touch" } } }),
        // A tool name smuggled inside the args is ignored: this is still ads_status.
        json!({ "tool": "ads_status", "args": { "tool": "ads_approve", "digest": "00" } }),
        json!({ "done": true, "summary": "Looked at Growth." }),
    ]);
    let agent = Agent::with_local_place(ModelClient::new(base, "stub".into(), None), LocalPlace::in_memory("Growth".into()));
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let shared = Shared::with_data_dir(Some(agent), "Growth".to_string(), data.clone());
    std::thread::spawn(move || {
        let _ = serve(listener, shared);
    });

    let (code, chat) = http(port, "POST", "/api/chat", json!({ "message": "Check the Discord server and the ads." }));
    assert_eq!(code, 200, "{chat}");
    let transcript = chat["transcript"].as_array().map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join("\n")).unwrap_or_default();
    for tool in ["ads_status", "discord_status", "discord_pause", "ads_propose"] {
        assert!(transcript.contains(&format!("tool {tool} ->")), "{tool} was not reached: {transcript}");
    }
    for tool in ["ads_approve", "ads_set_cap", "discord_member_reading", "adapter_upsert"] {
        assert!(!transcript.contains(&format!("tool {tool} ->")), "{tool} ran: {transcript}");
    }
    assert_eq!(transcript.matches("tool ads_status ->").count(), 2, "the script did not run to the end: {transcript}");
    assert!(data.join("discord/paused").is_file(), "discord_pause did not pause");
    // The proposal waits in the panel; nothing was created on Roblox.
    let (_, st) = http(port, "GET", "/api/ads/status", json!({}));
    assert_eq!(st["proposals"].as_array().map(Vec::len), Some(1), "{st}");
    assert!(st["proposals"][0]["summary"].as_str().unwrap_or("").contains("$15.00"), "{st}");
    let lines = oc_seen.lock().unwrap().clone();
    assert!(lines.iter().any(|l| l.contains("campaigns:validate")), "{lines:?}");
    assert!(!lines.iter().any(|l| l.starts_with("POST /ads-management/v1/campaigns ")), "a campaign was created: {lines:?}");
    // discord_ask reached the Discord helper, which needs a connected server.
    assert!(chat.to_string().contains("Connect the Discord server first"), "{chat}");
    std::env::remove_var("OPENRO_OPENCLOUD_BASE");
    // The chat's system prompt names the growth tools, because they can run here.
    assert!(asked.lock().unwrap().first().is_some_and(|b| b.contains("GROWTH (the game's Discord server")), "the chat prompt does not list the growth tools");
    assert!(!openro_rs::agent::project_system_prompt().contains("GROWTH"), "the fixed project prompt must not list growth tools; they are added only where the hook is set");
    assert!(!data.join("ads/spend_cap.json").exists(), "the chat set a spending cap");
    assert!(!data.join("discord/agent_reads_messages").exists(), "the chat turned member reading on");
    let adapters = std::fs::read_to_string(data.join("adapters.json")).unwrap_or_default();
    assert!(!adapters.contains("evil"), "the chat registered a program: {adapters}");
    let _ = std::fs::remove_dir_all(&data);
}

#[test]
fn the_tool_list_has_no_way_to_start_spend() {
    for t in GROWTH_TOOLS {
        for word in ["approve", "resume", "cap", "token", "configure", "member", "reading", "raise", "increase"] {
            assert!(!t.contains(word), "{t}");
        }
    }
}
