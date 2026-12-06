//! Every ads route that reaches Roblox wants the owner passphrase, not only the app
//! page's headers, which any program on this computer can forge. Open Cloud is a
//! loopback mock that counts requests; no real Roblox API is called. The only test in
//! this binary, because it sets `OPENRO_OPENCLOUD_BASE` for the in-process server.

use openro_rs::agent::Agent;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::secrets::SecretStore;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

const PASS: &str = "correct horse battery staple";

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
            let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{{}}");
        }
    });
    base
}

fn http(port: u16, method: &str, path: &str, body: Value) -> (u16, Value) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    let body = body.to_string();
    // Everything the app's page sends, forged the way any local program could.
    write!(
        s,
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Type: application/json\r\n\
         Sec-Fetch-Site: same-origin\r\nOrigin: http://127.0.0.1:{port}\r\nContent-Length: {}\r\n\r\n{body}",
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
fn ads_routes_that_reach_roblox_need_the_owner_passphrase() {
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

    // A program saves a key with forged page headers (allowed while no passphrase is
    // set, as before): it must still not be able to drive any ads call.
    let (code, r) = http(port, "POST", "/api/opencloud/key", json!({ "api_key": "fake-ads-gate-key-0001" }));
    assert_eq!(code, 200, "{r}");
    let campaign = json!({ "campaign_id": "123456" });
    let routes = |pass: Option<&str>| {
        let with = |mut v: Value| {
            if let Some(p) = pass {
                v["passphrase"] = json!(p);
            }
            v
        };
        vec![
            ("/api/ads/universes", with(json!({}))),
            ("/api/ads/billing-accounts", with(json!({}))),
            ("/api/ads/campaigns", with(json!({}))),
            ("/api/ads/campaign-options", with(json!({ "universe_id": "123456" }))),
            ("/api/ads/validate", with(json!({ "spec": {} }))),
            ("/api/ads/upload-creative", with(json!({ "project_id": "x", "path": "a.png", "universe_id": "123456" }))),
            ("/api/ads/propose", with(json!({ "request": {} }))),
            ("/api/ads/pause", with(campaign.clone())),
            ("/api/ads/lower-budget", with(json!({ "campaign_id": "123456", "micros": 1 }))),
        ]
    };
    for (path, body) in routes(None).into_iter().chain(routes(Some("anything at all"))) {
        let (code, r) = http(port, "POST", path, body);
        assert_eq!(code, 403, "{path} without a passphrase set answered {code}: {r}");
    }
    // The old GET reads are gone; they cannot carry a passphrase.
    for path in ["/api/ads/universes", "/api/ads/billing-accounts", "/api/ads/campaigns"] {
        let (code, r) = http(port, "GET", path, json!({}));
        assert_ne!(code, 200, "GET {path}: {r}");
    }
    assert_eq!(hits.load(Ordering::SeqCst), 0, "an ads call reached Roblox without the passphrase");

    openro_rs::roblox_ads::set_owner_passphrase(&SecretStore::for_data_dir(&data), PASS).unwrap();
    for (path, body) in routes(Some("wrong passphrase here")).into_iter().take(3) {
        let (code, r) = http(port, "POST", path, body);
        assert_eq!(code, 403, "{path} with a wrong passphrase answered {code}: {r}");
    }
    assert_eq!(hits.load(Ordering::SeqCst), 0, "an ads call reached Roblox with a wrong passphrase");

    // The right passphrase reaches Roblox (the mock), and the status needs none.
    let (code, r) = http(port, "POST", "/api/ads/campaigns", json!({ "passphrase": PASS }));
    assert_eq!(code, 200, "{r}");
    assert!(hits.load(Ordering::SeqCst) > 0);
    let (code, r) = http(port, "POST", "/api/ads/pause", json!({ "campaign_id": "123456", "passphrase": PASS }));
    assert_eq!(code, 200, "{r}");
    let (code, st) = http(port, "GET", "/api/ads/status", json!({}));
    assert_eq!(code, 200, "{st}");
    assert!(!st.to_string().contains(PASS));
    std::env::remove_var("OPENRO_OPENCLOUD_BASE");
    let _ = std::fs::remove_dir_all(&data);
}
