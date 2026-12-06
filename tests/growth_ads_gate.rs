//! The app's own page is the owner gate for Growth: a same-origin request from it loads
//! campaigns and saves the Discord token with nothing else to type, and a request
//! without those headers is refused before anything reaches Roblox or the secret store.
//! Open Cloud is a loopback mock that counts requests; no real Roblox API is called.
//! The only test in this binary, because it sets `OPENRO_OPENCLOUD_BASE` for the
//! in-process server.

use openro_rs::agent::Agent;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::secrets::{SecretStore, DISCORD_BOT_KEY};
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

fn opencloud_mock(hits: Arc<AtomicUsize>) -> String {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let base = format!("http://127.0.0.1:{}", listener.local_addr().unwrap().port());
    std::thread::spawn(move || {
        for stream in listener.incoming().flatten() {
            hits.fetch_add(1, Ordering::SeqCst);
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
            let mut s: TcpStream = stream;
            let reply = r#"{"campaigns":[{"id":"c1","name":"Launch","status":"ACTIVE"}]}"#;
            let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{reply}", reply.len());
        }
    });
    base
}

/// A Discord stand-in: the bot is an application with no servers yet.
fn discord_mock() -> String {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let base = format!("http://127.0.0.1:{}", listener.local_addr().unwrap().port());
    std::thread::spawn(move || {
        for stream in listener.incoming().flatten() {
            let mut reader = BufReader::new(stream.try_clone().unwrap());
            let mut line = String::new();
            let _ = reader.read_line(&mut line);
            let reply = if line.contains("/guilds") { "[]" } else { r#"{"id":"123456789012345678"}"# };
            let mut s: TcpStream = stream;
            let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{reply}", reply.len());
        }
    });
    base
}

/// `page` sends what the app's own page sends; without it, a plain local program.
fn http(port: u16, method: &str, path: &str, body: Value, page: bool) -> (u16, Value) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    let body = if method == "GET" { String::new() } else { body.to_string() };
    let headers = if page { format!("Sec-Fetch-Site: same-origin\r\nOrigin: http://127.0.0.1:{port}\r\n") } else { String::new() };
    write!(
        s,
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Type: application/json\r\n{headers}Content-Length: {}\r\n\r\n{body}",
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
fn the_app_page_needs_nothing_more_and_other_callers_are_refused() {
    let hits = Arc::new(AtomicUsize::new(0));
    std::env::set_var("OPENRO_OPENCLOUD_BASE", opencloud_mock(Arc::clone(&hits)));
    let data = std::env::temp_dir().join(format!("openro-ads-gate-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&data);
    std::fs::create_dir_all(&data).unwrap();
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let agent = Agent::with_local_place(ModelClient::new("http://127.0.0.1:1".into(), "stub".into(), None), LocalPlace::in_memory("Ads".into()));
    let shared = Shared::with_data_dir(Some(agent), "Ads".to_string(), data.clone());
    std::thread::spawn(move || {
        let _ = serve(listener, shared);
    });
    let store = SecretStore::for_data_dir(&data);

    // Without the page's headers: refused, nothing reaches Roblox, nothing is saved.
    let (code, r) = http(port, "POST", "/api/opencloud/key", json!({ "api_key": "fake-ads-gate-key-0001" }), false);
    assert_eq!(code, 403, "{r}");
    assert!(!store.has(openro_rs::secrets::OPENCLOUD_KEY));
    let (code, r) = http(port, "POST", "/api/discord/token", json!({ "token": &fake_token() }), false);
    assert_eq!(code, 403, "{r}");
    assert!(!store.has(DISCORD_BOT_KEY));
    for (method, path, body) in [
        ("GET", "/api/ads/campaigns", json!({})),
        ("GET", "/api/ads/universes", json!({})),
        ("POST", "/api/ads/pause", json!({ "campaign_id": "c1" })),
        ("POST", "/api/ads/approve", json!({ "digest": "00" })),
        ("POST", "/api/ads/cap", json!({ "amount": "500" })),
        ("POST", "/api/ads/release-unknown", json!({ "digest": "00" })),
    ] {
        let (code, r) = http(port, method, path, body, false);
        assert_eq!(code, 403, "{method} {path}: {r}");
    }
    assert_eq!(hits.load(Ordering::SeqCst), 0, "a request without the page's headers reached Roblox");
    assert!(!data.join("ads/spend_cap.json").exists(), "a request without the page's headers set the spending cap");

    // From the app's page: the key and token save, and campaigns load, with no passphrase.
    let (code, r) = http(port, "POST", "/api/opencloud/key", json!({ "api_key": "fake-ads-gate-key-0001" }), true);
    assert_eq!(code, 200, "{r}");
    // Saving the code asks Discord once; answer from a loopback stand-in.
    std::env::set_var("OPENRO_DISCORD_BASE", discord_mock());
    let (code, r) = http(port, "POST", "/api/discord/token", json!({ "token": &fake_token() }), true);
    assert_eq!(code, 200, "{r}");
    assert_eq!(r["has_token"], true, "{r}");
    assert_eq!(store.get(DISCORD_BOT_KEY).as_deref(), Some(fake_token().as_str()));
    let (code, r) = http(port, "GET", "/api/ads/campaigns", json!({}), true);
    assert_eq!(code, 200, "{r}");
    assert_eq!(r["campaigns"][0]["id"], "c1", "{r}");
    assert!(hits.load(Ordering::SeqCst) > 0);
    let (code, r) = http(port, "POST", "/api/ads/pause", json!({ "campaign_id": "c1" }), true);
    assert_eq!(code, 200, "{r}");
    let (code, st) = http(port, "GET", "/api/ads/status", json!({}), true);
    assert_eq!(code, 200, "{st}");
    assert!(st.get("passphrase_set").is_none(), "{st}");
    assert_eq!(st["cap_micros"], 0, "{st}");
    // The Spending cap field saves from the page.
    let (code, r) = http(port, "POST", "/api/ads/cap", json!({ "amount": "$25.50" }), true);
    assert_eq!(code, 200, "{r}");
    let (_, st) = http(port, "GET", "/api/ads/status", json!({}), true);
    assert_eq!(st["cap_micros"], 25_500_000, "{st}");
    assert_eq!(st["mode"], "live", "{st}");
    let (code, _) = http(port, "POST", "/api/ads/cap", json!({ "amount": "" }), true);
    assert_eq!(code, 200);
    let (_, st) = http(port, "GET", "/api/ads/status", json!({}), true);
    assert_eq!(st["mode"], "dry_run", "an empty cap is a dry run: {st}");
    std::env::remove_var("OPENRO_OPENCLOUD_BASE");
    let _ = std::fs::remove_dir_all(&data);
}

/// Shaped like a bot token (long, two dots) so the format check passes; not a real secret.
fn fake_token() -> String {
    ["fakefakefakefakefakefake", "fakefa", "fakefakefakefakefakefakefakefake"].join(".")
}
