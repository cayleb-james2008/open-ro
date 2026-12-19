//! No silent fallbacks: Open-Ro uses only the AI the person chose. Fake `agy` and
//! `opencode` scripts drop a marker file if they are ever started, so each test can
//! prove nothing else was tried. A backup AI is used only when the person picked one.

use openro_rs::config::RuntimeConfig;
use openro_rs::content_safety_ai::{Backend, Providers};
use openro_rs::model::{
    backup_last_used, model_from_config, ModelClient, AGY_BASE_URL,
};
use serde_json::json;
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::PathBuf;
use std::sync::{Mutex, MutexGuard};

static LOCK: Mutex<()> = Mutex::new(());

const ENV_KEYS: [&str; 7] = [
    "OPENRO_AGY_BIN",
    "OPENRO_OPENCODE_BIN",
    "OPENRO_MODEL_BASE_URL",
    "OPENRO_MODEL_API_KEY",
    "OPENRO_MODEL_ID",
    "OPENCODE_CONFIG_DIR",
    "GEMINI_API_KEY",
];

/// Fake agy + opencode on disk with marker files; clears every provider env var.
struct World {
    _g: MutexGuard<'static, ()>,
    dir: PathBuf,
}

impl World {
    fn new(name: &str) -> World {
        let g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let base = std::env::var("CARGO_TARGET_DIR").map(PathBuf::from).unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
        let dir = base.join("no-fallback-tests").join(format!("{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        for k in ENV_KEYS {
            std::env::remove_var(k);
        }
        std::env::set_var("OPENRO_DATA_DIR", dir.join("data"));
        std::env::set_var("OPENCODE_CONFIG_DIR", dir.join("no-opencode-login"));
        let w = World { _g: g, dir };
        w.fake("agy", "agy-started", OK_AGY);
        w.fake("opencode", "opencode-started", "echo '{\"type\":\"text\",\"part\":{\"text\":\"from opencode\"}}'");
        std::env::set_var("OPENRO_AGY_BIN", w.dir.join("agy"));
        std::env::set_var("OPENRO_OPENCODE_BIN", w.dir.join("opencode"));
        w
    }

    fn fake(&self, name: &str, marker: &str, body: &str) {
        let path = self.dir.join(name);
        std::fs::write(&path, format!("#!/bin/bash\ntouch \"{}\"\n{body}\n", self.dir.join(marker).display())).unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o755)).unwrap();
        }
    }

    fn started(&self, marker: &str) -> bool {
        self.dir.join(marker).exists()
    }
}

impl Drop for World {
    fn drop(&mut self) {
        for k in ENV_KEYS {
            std::env::remove_var(k);
        }
    }
}

const OK_AGY: &str = r#"cat >/dev/null
echo '{"event":"init","init":{"model":"x"}}'
echo '{"event":"result","result":{"status":"SUCCESS","response":"from antigravity"}}'"#;

/// A local server that answers every request with `status`.
fn http_status_server(status: u16) -> String {
    let l = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = l.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for s in l.incoming().flatten() {
            let mut s = s;
            let mut buf = [0u8; 8192];
            let _ = s.read(&mut buf);
            let body = "{\"error\":\"nope\"}";
            let _ = write!(s, "HTTP/1.1 {status} X\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
        }
    });
    format!("http://127.0.0.1:{port}/v1")
}

fn msgs() -> Vec<serde_json::Value> {
    vec![json!({"role":"user","content":"hi"})]
}

#[test]
fn a_failing_chosen_provider_is_an_error_and_never_tries_another() {
    let w = World::new("fail");
    for status in [401u16, 403, 429, 500] {
        let base = http_status_server(status);
        let model = ModelClient::new(base, "m".into(), Some("k".into()));
        let err = model.chat(&msgs()).unwrap_err();
        assert!(err.contains("did not answer") || err.contains("nothing was built"), "{err}");
    }
    assert!(!w.started("agy-started"), "Antigravity must never be started for a failed turn");
    assert!(!w.started("opencode-started"), "the OpenCode CLI must never be started for a failed turn");
}

#[test]
fn the_chosen_antigravity_failing_does_not_switch_to_opencode() {
    let w = World::new("agyfail");
    w.fake("agy", "agy-started", "echo 'boom' >&2\nexit 3");
    let model = ModelClient::antigravity(None).with_agy_dir(w.dir.join("sandbox"));
    let err = model.chat(&msgs()).unwrap_err();
    assert!(w.started("agy-started"), "{err}");
    assert!(!w.started("opencode-started"));
}

#[test]
fn nothing_chosen_means_nothing_is_started_or_picked() {
    let w = World::new("nothing");
    // A local server on a well-known gateway port must not be probed or picked either.
    let probe = TcpListener::bind("127.0.0.1:11434").ok();
    if let Some(p) = &probe {
        p.set_nonblocking(true).unwrap();
    }
    let data = w.dir.join("data");
    let from_cfg = model_from_config(&RuntimeConfig::default(), Some(&data));
    let from_env = ModelClient::from_env();
    for m in [&from_cfg, &from_env] {
        assert!(!m.is_configured(), "no AI chosen must show the choose-an-AI state");
        assert!(!m.is_antigravity() && !m.is_opencode_cli() && !m.is_loopback());
    }
    let err = from_cfg.chat(&msgs()).unwrap_err();
    assert!(err.contains("choose"), "{err}");
    assert!(!w.started("agy-started") && !w.started("opencode-started"));
    if let Some(p) = &probe {
        assert!(p.accept().is_err(), "nothing may connect to a local gateway on its own");
    }
}

#[test]
fn the_content_check_never_reaches_for_an_ai_nobody_chose() {
    let w = World::new("safety");
    std::env::set_var("GEMINI_API_KEY", "ambient-key");
    let p = Providers::resolve(&w.dir.join("data"));
    assert!(p.review.is_none(), "no chosen AI and no saved key: the image check fails closed");
    assert!(!w.started("agy-started") && !w.started("opencode-started"));
    let err = openro_rs::content_safety_ai::look_at(&w.dir.join("data"), &p, b"x").unwrap_err();
    assert!(err.contains("Settings"), "{err}");
}

#[test]
fn the_content_check_uses_the_chosen_ai_when_it_can_look() {
    let w = World::new("safety-chosen");
    let cfg = RuntimeConfig { provider: Some("antigravity".into()), base_url: Some(AGY_BASE_URL.into()), ..Default::default() };
    cfg.save(&w.dir.join("data")).unwrap();
    let p = Providers::resolve(&w.dir.join("data"));
    assert!(matches!(p.review, Some(Backend::Selected(_))));
}

#[test]
fn a_backup_is_used_only_when_the_person_picked_one() {
    let w = World::new("backup");
    let base = http_status_server(500);
    let data = w.dir.join("data");
    let hosted = |backup: Option<&str>| RuntimeConfig {
        provider: Some("openai".into()),
        base_url: Some(base.clone()),
        model_id: Some("m".into()),
        api_key: Some("k".into()),
        api_key_origin: openro_rs::config::url_origin(&base),
        backup_provider: backup.map(String::from),
        ..Default::default()
    };

    // Default: no backup. The failure is shown, and Antigravity is never started.
    let plain = model_from_config(&hosted(None), Some(&data));
    assert!(!plain.has_backup());
    assert!(plain.chat(&msgs()).is_err());
    assert!(!w.started("agy-started"));
    assert!(backup_last_used().is_none());

    // Picked Antigravity as the backup: the same failure now goes to it, and says so.
    let with = model_from_config(&hosted(Some("antigravity")), Some(&data));
    assert!(with.has_backup());
    assert_eq!(with.chat(&msgs()).unwrap(), "from antigravity");
    assert!(w.started("agy-started"));
    assert_eq!(backup_last_used().unwrap().label, "Antigravity");
    assert!(!w.started("opencode-started"));
}

#[test]
fn the_backup_choice_is_saved_and_defaults_to_none() {
    let w = World::new("backup-config");
    let data = w.dir.join("data");
    assert_eq!(RuntimeConfig::load(&data).backup_provider, None, "no backup unless picked");
    let cfg = RuntimeConfig { backup_provider: Some("opencode-go".into()), ..Default::default() };
    cfg.save(&data).unwrap();
    assert_eq!(RuntimeConfig::load(&data).backup_provider.as_deref(), Some("opencode-go"));
    // A backup that is the same as the main AI, or not installed, is simply not used.
    let same = RuntimeConfig { provider: Some("antigravity".into()), base_url: Some(AGY_BASE_URL.into()), backup_provider: Some("antigravity".into()), ..Default::default() };
    assert!(!model_from_config(&same, Some(&data)).has_backup());
    let unconnected = RuntimeConfig { backup_provider: Some("opencode-go".into()), ..Default::default() };
    assert!(!model_from_config(&unconnected, Some(&data)).has_backup());
}
