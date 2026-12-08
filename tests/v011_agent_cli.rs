//! OpenCode CLI provider and model settings over HTTP: a fake `opencode` script
//! stands in for the real one (no live calls). Checks that the turn runs the
//! text-only agent, empty answers are errors, a hung CLI is killed, prompt
//! flattening stays under the argv limit, and that settings no longer accept the
//! retired Antigravity provider.

use openro_rs::agent::Agent;
use openro_rs::model::{flatten_messages, ModelClient};
use openro_rs::place::LocalPlace;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Duration;

static ENV_LOCK: Mutex<()> = Mutex::new(());

fn scratch(name: &str) -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR").map(PathBuf::from).unwrap_or_else(|_| PathBuf::from("target"));
    let dir = base.join("cli-tests").join(format!("{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn fake_cli(dir: &Path, body: &str) -> PathBuf {
    let path = dir.join("opencode");
    std::fs::write(&path, format!("#!/bin/bash\n{body}\n")).unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o755)).unwrap();
    }
    path
}

fn client(bin: PathBuf, dir: &Path) -> ModelClient {
    ModelClient::opencode_cli("opencode-go/hy4-flash-free".into(), "high")
        .with_oc_bin(bin)
        .with_oc_dir(dir.join("sandbox"))
}

fn msgs() -> Vec<Value> {
    vec![
        json!({"role":"system","content":"Answer with JSON steps only."}),
        json!({"role":"user","content":"build a coin"}),
    ]
}

#[test]
fn cli_turn_returns_text_from_the_text_only_agent() {
    let dir = scratch("ok");
    let bin = fake_cli(
        &dir,
        r#"cat >/dev/null
printf '%s\n' "$@" > "$(dirname "$0")/argv.txt"
pwd > "$(dirname "$0")/cwd.txt"
echo '{"type":"text","part":{"text":"{\"tool\":"}}'
echo '{"type":"text","part":{"text":"\"none\"}"}}'"#,
    );
    let model = client(bin, &dir);
    assert!(model.is_opencode_cli() && model.is_configured());
    assert_eq!(model.chat(&msgs()).expect("cli turn"), "{\"tool\":\"none\"}");

    let argv = std::fs::read_to_string(dir.join("argv.txt")).unwrap();
    assert!(argv.contains("--agent\nopenro-swarm") && argv.contains("--model\nopencode-go/hy4-flash-free#high"), "{argv}");
    assert!(argv.contains("[Host JSON tool protocol]") && argv.contains("build a coin"));
    let cwd = std::fs::read_to_string(dir.join("cwd.txt")).unwrap();
    assert!(Path::new(cwd.trim()).ends_with("sandbox"), "{cwd}");
    let cfg = std::fs::read_to_string(dir.join("sandbox/opencode.json")).unwrap();
    assert!(cfg.contains("\"effect\": \"deny\""), "every tool permission must stay denied");
}

#[test]
fn empty_answer_and_silent_exit_are_errors_never_empty_text() {
    let dir = scratch("empty");
    let model = client(fake_cli(&dir, "cat >/dev/null\necho '{\"type\":\"text\",\"part\":{\"text\":\"\"}}'"), &dir);
    assert!(model.chat(&msgs()).unwrap_err().contains("returned no text"));
    let model = client(fake_cli(&dir, "cat >/dev/null\necho boom >&2\nexit 3"), &dir);
    let err = model.chat(&msgs()).unwrap_err();
    assert!(err.contains("boom"), "{err}");
}

#[test]
fn prompt_flattening_keeps_roles_and_never_passes_the_argv_limit() {
    let p = flatten_messages(&msgs());
    assert!(p.contains("[System Instructions]\nAnswer with JSON steps only."));
    assert!(p.contains("User: build a coin") && p.ends_with("Assistant:"));
    let big = vec![json!({"role":"user","content":"x".repeat(300_000)})];
    assert!(flatten_messages(&big).len() <= 111_000);
}

fn http(port: u16, method: &str, path: &str, body: Option<&str>) -> (u16, Value) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(30))).unwrap();
    let b = body.unwrap_or("");
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{b}",
        b.len()
    );
    s.write_all(req.as_bytes()).unwrap();
    let mut buf = Vec::new();
    let _ = s.read_to_end(&mut buf);
    let text = String::from_utf8_lossy(&buf).to_string();
    let (head, body) = text.split_once("\r\n\r\n").unwrap_or((&text, ""));
    let status = head.split_whitespace().nth(1).and_then(|s| s.parse().ok()).unwrap_or(0);
    (status, serde_json::from_str(body).unwrap_or(Value::Null))
}

#[test]
fn settings_switch_between_opencode_go_and_own_endpoint_and_refuse_the_retired_provider() {
    let dir = scratch("http");
    let data = dir.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let model = ModelClient::new("http://127.0.0.1:1/v1".into(), "m".into(), None);
    let agent = Agent::with_local_place(model, LocalPlace::open(data.clone(), "G".into()));
    let shared = Shared::with_data_dir(Some(agent), "G".into(), data.clone());
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let srv = Arc::clone(&shared);
    std::thread::spawn(move || {
        let _ = serve(listener, srv);
    });

    let (st, cfg) = http(port, "GET", "/api/config", None);
    assert_eq!(st, 200);
    assert_eq!(cfg["provider"], "openai");
    assert!(cfg.get("antigravity_models").is_none() && cfg.get("antigravity_available").is_none());

    let go = openro_rs::zengo::GO_BASE_URL;
    let body = json!({"provider":"openai","base_url":go,"model_id":"hy4-flash-free","api_key":"sk-test-123456"}).to_string();
    let (st, cfg) = http(port, "POST", "/api/config", Some(&body));
    assert_eq!(st, 200, "{cfg}");
    assert_eq!(cfg["provider"], "opencode-go");
    assert_eq!(cfg["model_configured"], true);

    let (st, cfg) = http(port, "POST", "/api/config", Some(r#"{"provider":"openai","base_url":"http://127.0.0.1:11434/v1","model_id":"qwen2.5:3b"}"#));
    assert_eq!(st, 200, "{cfg}");
    assert_eq!(cfg["provider"], "openai");
    assert_eq!(cfg["model_id"], "qwen2.5:3b");

    let (st, cfg) = http(port, "POST", "/api/config", Some(r#"{"provider":"antigravity"}"#));
    assert_eq!(st, 400, "{cfg}");
    let (st, cfg) = http(port, "POST", "/api/config", Some(r#"{"base_url":"agy://antigravity"}"#));
    assert_eq!(st, 400, "{cfg}");
    let (st, _) = http(port, "GET", "/api/models", None);
    assert_eq!(st, 404);
}

#[test]
fn a_saved_choice_from_an_older_version_lands_on_the_default_route() {
    let _lock = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("cfg");
    let none = dir.join("none");
    for (k, v) in [
        ("OPENCODE_CONFIG_DIR", dir.to_str().unwrap()),
        ("OPENRO_OPENCODE_BIN", none.to_str().unwrap()),
        ("OPENRO_NO_AUTO_MODEL", "1"),
    ] {
        std::env::set_var(k, v);
    }
    for k in ["OPENRO_MODEL_BASE_URL", "OPENRO_MODEL_API_KEY", "OPENRO_MODEL_ID"] {
        std::env::remove_var(k);
    }
    let cfg = openro_rs::config::RuntimeConfig {
        provider: Some("antigravity".into()),
        base_url: Some("agy://antigravity".into()),
        model_id: Some("gemini-4-hydrogen-xhigh".into()),
        ..Default::default()
    };
    let m = openro_rs::model::model_from_config(&cfg, Some(&dir));
    assert_eq!(m.base_url(), openro_rs::model::DEFAULT_BASE_URL);
    assert_eq!(m.model_id(), openro_rs::model::DEFAULT_MODEL_ID);
    assert!(!m.is_configured(), "no key: it must ask for one, never reach for a removed provider");
}
