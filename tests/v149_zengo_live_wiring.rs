//! v1.49.0 — OpenCode Zen/Go live wiring, zero-leak redaction, planted-bug proof.
//!
//! Every key in this file is an obvious fake sentinel. No real auth-store value
//! is read here except in the single explicitly ignored live smoke test, which
//! prints only a status and a redacted outcome.

use openro_rs::model::{redact_model_error, ModelClient};
use openro_rs::swarm_default::Role;
use openro_rs::zengo::{
    base_url_for_provider, client_from_auth_text, client_from_store, config_for_role,
    discover_from_text, Effort, GO_BASE_URL, GO_PROVIDER_ID, TARGET_MODEL_ID, ZEN_BASE_URL,
    ZEN_PROVIDER_ID,
};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::{Arc, Mutex};
use std::time::Duration;

const SENTINEL: &str = "SENTINEL_NOT_A_REAL_KEY";

fn fake_auth(provider: &str) -> String {
    if provider == ZEN_PROVIDER_ID {
        format!(r#"{{"{provider}":{{"type":"api","key":"{SENTINEL}"}}}}"#)
    } else {
        format!(
            r#"{{"{provider}":{{"type":"oauth","access":"{SENTINEL}","refresh":"FAKE_REFRESH_NOT_REAL"}}}}"#
        )
    }
}

#[derive(Clone, Copy)]
enum ReplyMode {
    ToolStepThenDone,
    Status(u16, bool),
    MalformedJson,
    Slow,
}

struct Stub {
    base_url: String,
    requests: Arc<Mutex<Vec<(String, String)>>>,
}

fn read_request(stream: &mut TcpStream) -> (String, String) {
    let mut buf: Vec<u8> = Vec::new();
    let mut chunk = [0u8; 4096];
    let header_end = loop {
        let n = stream.read(&mut chunk).expect("read mock request");
        assert!(n > 0, "connection closed mid-request");
        buf.extend_from_slice(&chunk[..n]);
        if let Some(pos) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
            break pos + 4;
        }
    };
    let head = String::from_utf8_lossy(&buf[..header_end]).to_string();
    let content_length: usize = head
        .lines()
        .find_map(|l| {
            let (k, v) = l.split_once(':')?;
            if k.trim().eq_ignore_ascii_case("content-length") {
                v.trim().parse().ok()
            } else {
                None
            }
        })
        .unwrap_or(0);
    let mut body = buf[header_end..].to_vec();
    while body.len() < content_length {
        let n = stream.read(&mut chunk).expect("read mock body");
        if n == 0 {
            break;
        }
        body.extend_from_slice(&chunk[..n]);
    }
    (head, String::from_utf8_lossy(&body).to_string())
}

fn start_stub(mode: ReplyMode) -> Stub {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind loopback mock");
    let port = listener.local_addr().unwrap().port();
    let requests = Arc::new(Mutex::new(Vec::new()));
    let recorded = Arc::clone(&requests);
    std::thread::spawn(move || {
        let mut turn = 0usize;
        for stream in listener.incoming() {
            let Ok(mut stream) = stream else { continue };
            let (head, body) = read_request(&mut stream);
            recorded.lock().unwrap().push((head, body));
            let (status, payload) = match mode {
                ReplyMode::ToolStepThenDone => {
                    let step = json!({"tool":"project_write_file","args":{"path":"proof.luau"}}).to_string();
                    let content = if turn == 0 { step } else { "DONE".to_string() };
                    (
                        "HTTP/1.1 200 OK",
                        json!({"choices":[{"message":{"role":"assistant","content":content}}]}).to_string(),
                    )
                }
                ReplyMode::Status(code, echo_key) => {
                    let body = if echo_key {
                        format!(r#"{{"error":"bad bearer {SENTINEL}"}}"#)
                    } else {
                        "{}".to_string()
                    };
                    (if code == 401 { "HTTP/1.1 401 Unauthorized" } else { "HTTP/1.1 500 Internal Server Error" }, body)
                }
                ReplyMode::MalformedJson => ("HTTP/1.1 200 OK", "{not json".to_string()),
                ReplyMode::Slow => {
                    std::thread::sleep(Duration::from_millis(2_000));
                    ("HTTP/1.1 200 OK", "{}".to_string())
                }
            };
            turn += 1;
            let response = format!(
                "{status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{payload}",
                payload.len()
            );
            let _ = stream.write_all(response.as_bytes());
            let _ = stream.flush();
        }
    });
    Stub { base_url: format!("http://127.0.0.1:{port}"), requests }
}

fn wired_client(provider: &str, stub: &Stub) -> ModelClient {
    client_from_auth_text(provider, Effort::High, &fake_auth(provider))
        .expect("fake auth text must wire a real client")
        .with_base_url(stub.base_url.clone())
        
}

fn user(content: &str) -> Value {
    json!({ "role": "user", "content": content })
}

#[test]
fn real_provider_bases_model_and_effort_are_wired() {
    assert_eq!(ZEN_BASE_URL, "https://opencode.ai/inference/openai/v1");
    assert_eq!(GO_BASE_URL, "https://opencode.ai/inference/go/openai/v1");
    assert_eq!(base_url_for_provider(ZEN_PROVIDER_ID), Some(ZEN_BASE_URL));
    assert_eq!(base_url_for_provider(GO_PROVIDER_ID), Some(GO_BASE_URL));
    assert_eq!(base_url_for_provider("unknown"), None);
    for provider in [ZEN_PROVIDER_ID, GO_PROVIDER_ID] {
        let client = client_from_auth_text(provider, Effort::High, &fake_auth(provider)).unwrap();
        assert_eq!(client.base_url(), base_url_for_provider(provider).unwrap());
        // OpenCode Go uses `hy4-flash` (Zen serves `hy4-flash-free`; see PR #202).
        let expected_model = if provider == GO_PROVIDER_ID {
            "hy4-flash"
        } else {
            TARGET_MODEL_ID
        };
        assert_eq!(client.model_id(), expected_model);
        if provider == ZEN_PROVIDER_ID {
            assert_eq!(client.model_id(), "hy4-flash-free");
        }
        assert_eq!(client.effort(), Some("high"));
        assert!(client.has_api_key());
        let dbg = format!("{client:?}");
        assert!(!dbg.contains(SENTINEL), "Debug leaked the fake key: {dbg}");
        assert!(dbg.contains("[redacted]"), "Debug must show a redaction marker");
    }
    let statuses = discover_from_text(&fake_auth(ZEN_PROVIDER_ID));
    assert_eq!(statuses[0].provider, ZEN_PROVIDER_ID);
    assert!(statuses[0].connected);
    let json = serde_json::to_string(&statuses[0]).unwrap();
    assert!(!json.contains(SENTINEL), "status JSON leaked: {json}");
}

#[test]
fn every_swarm_role_resolves_through_the_saved_credential_path() {
    let roles = [
        Role::Director,
        Role::Builder,
        Role::Coder,
        Role::Designer,
        Role::Tester,
        Role::Tycoon,
        Role::Growth,
        Role::Monitor,
    ];
    for role in roles {
        let config = config_for_role(role);
        assert_eq!(config.provider, ZEN_PROVIDER_ID);
        assert_eq!(config.model, TARGET_MODEL_ID);
        assert_eq!(config.effort, Effort::High);
        let client = client_from_auth_text(&config.provider, config.effort, &fake_auth(&config.provider))
            .expect("role config must resolve through the bridge");
        assert_eq!(client.base_url(), ZEN_BASE_URL);
        assert_eq!(client.model_id(), "hy4-flash-free");
        assert_eq!(client.effort(), Some("high"));
    }
    let teamwork = include_str!("../src/teamwork.rs");
    assert!(teamwork.contains("fn resolve_model_client("));
    assert!(teamwork.contains("model_from_config(&cfg, shared.data_dir.as_deref())"));
    assert!(teamwork.contains("resolve_model_client(shared, Some(&agent_model))"));
    let swarm = include_str!("../src/swarm_default.rs");
    assert!(swarm.contains("pub enum Role"));
}

#[test]
fn mock_server_asserts_exact_path_auth_header_model_and_effort() {
    let stub = start_stub(ReplyMode::ToolStepThenDone);
    let client = wired_client(ZEN_PROVIDER_ID, &stub);
    let answer = client.chat(&[user("hello")]).expect("chat over loopback");
    assert!(answer.contains("project_write_file"), "{answer}");
    let requests = stub.requests.lock().unwrap();
    assert_eq!(requests.len(), 1);
    let (head, body) = &requests[0];
    assert!(head.starts_with("POST /chat/completions HTTP/1.1"), "request line: {head}");
    assert!(
        head.contains(&format!("Authorization: Bearer {SENTINEL}")),
        "fake bearer header must be present: {head}"
    );
    assert!(head.to_lowercase().contains("x-opencode-session:"), "{head}");
    let value: Value = serde_json::from_str(body).expect("JSON body");
    assert_eq!(value["model"], json!("hy4-flash-free"));
    assert_eq!(value["reasoningEffort"], json!("high"));
    assert_eq!(value["messages"][0]["content"], json!("hello"));
}

#[test]
fn tool_call_loop_executes_over_the_wired_client() {
    let stub = start_stub(ReplyMode::ToolStepThenDone);
    let client = wired_client(GO_PROVIDER_ID, &stub);
    let mut messages = vec![user("build the proof")];
    let mut executed: Vec<String> = Vec::new();
    for _ in 0..4 {
        let reply = client.chat(&messages).expect("tool loop chat");
        messages.push(json!({ "role": "assistant", "content": reply }));
        let step: Value = serde_json::from_str(&reply).unwrap_or(json!({}));
        if let Some(tool) = step.get("tool").and_then(|t| t.as_str()) {
            let path = step["args"]["path"].as_str().unwrap_or("").to_string();
            executed.push(tool.to_string());
            messages.push(json!({
                "role": "user",
                "content": format!("tool_result: project_write_file {path} ok")
            }));
            continue;
        }
        assert_eq!(reply, "DONE");
        break;
    }
    assert_eq!(executed, vec!["project_write_file".to_string()]);
    let requests = stub.requests.lock().unwrap();
    assert_eq!(requests.len(), 2, "tool loop must issue two real HTTP turns");
    let followup: Value = serde_json::from_str(&requests[1].1).unwrap();
    assert!(
        followup["messages"]
            .as_array()
            .unwrap()
            .iter()
            .any(|m| m.get("content").and_then(|c| c.as_str()).is_some_and(|s| s.contains("tool_result"))),
        "second turn must carry the tool result"
    );
    for (head, body) in requests.iter() {
        assert!(head.contains(&format!("Authorization: Bearer {SENTINEL}")));
        let v: Value = serde_json::from_str(body).unwrap();
        assert_eq!(v["reasoningEffort"], json!("high"));
    }
}

#[test]
fn every_error_path_redacts_the_bearer_key() {
    for code in [401u16, 500u16] {
        let stub = start_stub(ReplyMode::Status(code, true));
        let client = wired_client(ZEN_PROVIDER_ID, &stub);
        let err = client.chat(&[user("hi")]).unwrap_err();
        assert!(!err.contains(SENTINEL), "HTTP {code} error leaked: {err}");
        assert!(err.contains(&format!("upstream HTTP {code}")), "{err}");
    }
    let stub = start_stub(ReplyMode::MalformedJson);
    let client = wired_client(ZEN_PROVIDER_ID, &stub);
    let err = client.chat(&[user("hi")]).unwrap_err();
    assert!(!err.contains(SENTINEL), "malformed JSON error leaked: {err}");
    assert!(err.contains("could not read"), "{err}");

    let stub = start_stub(ReplyMode::Slow);
    let client = wired_client(ZEN_PROVIDER_ID, &stub).with_timeout(Duration::from_millis(300));
    let err = client.chat(&[user("hi")]).unwrap_err();
    assert!(!err.contains(SENTINEL), "timeout error leaked: {err}");
    assert!(err.contains("network error"), "{err}");
}

#[test]
fn planted_bug_redaction_assertion_fails_when_disabled_then_passes() {
    let injected = format!("500 Internal Server Error: bearer {SENTINEL} echoed back");
    let assert_redacted = |text: &str, redaction_on: bool| {
        let shown = if redaction_on {
            redact_model_error(text, &[SENTINEL])
        } else {
            text.to_string()
        };
        assert!(!shown.contains(SENTINEL), "credential value leaked: {shown}");
    };
    let off = std::panic::catch_unwind(|| assert_redacted(&injected, false));
    assert!(off.is_err(), "planted bug: with redaction off the assertion MUST fail");
    let on = std::panic::catch_unwind(|| assert_redacted(&injected, true));
    assert!(on.is_ok(), "with redaction on the assertion MUST pass");
    assert!(!redact_model_error("key=abc", &["abc"]).contains("abc"), "short keys redact too");
}

#[test]
#[ignore = "one owner-authorized live network smoke call; not part of normal gates"]
fn live_smoke_zen_high_once() {
    let requested = std::env::var("OPENRO_ZENGO_SMOKE_PROVIDER").unwrap_or_default();
    let provider = if requested == GO_PROVIDER_ID { GO_PROVIDER_ID } else { ZEN_PROVIDER_ID };
    let Some(client) = client_from_store(provider, Effort::High) else {
        panic!("BLOCKED: saved bridge reports disconnected for {provider}; no credential was read");
    };
    assert_eq!(client.base_url(), base_url_for_provider(provider).unwrap());
    assert_eq!(client.model_id(), "hy4-flash-free");
    assert_eq!(client.effort(), Some("high"));
    match client.chat(&[user("Reply with exactly: OK")]) {
        Ok(text) => println!("LIVE_SMOKE provider={provider} status=200 outcome=ok response_bytes={}", text.len()),
        Err(err) => println!("LIVE_SMOKE provider={provider} status=error outcome={err}"),
    }
}
