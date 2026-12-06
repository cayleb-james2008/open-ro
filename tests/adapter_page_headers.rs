//! An HTTP adapter cannot make OpenRO send itself the app page's headers: a saved
//! adapter that names `Sec-Fetch-*`, `Origin` or `Host` (in any case), or that smuggles
//! one in through a line break in a parameter, is refused when it runs, so a caller
//! without the page's headers cannot use OpenRO to set the spending cap or approve.
//! Nothing here talks to Roblox: the cap route only writes a file.

use openro_rs::agent::Agent;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::time::Duration;

/// A plain local program: no `Sec-Fetch-Site`, no `Origin`.
fn bare(port: u16, path: &str, body: Value) -> (u16, Value) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(60))).unwrap();
    let body = body.to_string();
    write!(
        s,
        "POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{body}",
        body.len()
    )
    .unwrap();
    let mut raw = String::new();
    s.read_to_string(&mut raw).unwrap();
    let status = raw.split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
    let json = raw.split_once("\r\n\r\n").and_then(|(_, b)| serde_json::from_str(b).ok()).unwrap_or(Value::Null);
    (status, json)
}

fn listener() -> TcpListener {
    for port in 18960..=18999u16 {
        if port == 18955 {
            continue;
        }
        if let Ok(l) = TcpListener::bind(("127.0.0.1", port)) {
            return l;
        }
    }
    panic!("no free port in 18960-18999");
}

#[test]
fn an_adapter_cannot_send_openro_the_page_headers() {
    let data = std::env::temp_dir().join(format!("openro-adapter-headers-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&data);
    std::fs::create_dir_all(&data).unwrap();
    let l = listener();
    let port = l.local_addr().unwrap().port();
    let agent = Agent::with_local_place(ModelClient::new("http://127.0.0.1:1".into(), "stub".into(), None), LocalPlace::in_memory("Adapters".into()));
    let shared = Shared::with_data_dir(Some(agent), "Adapters".to_string(), data.clone());
    std::thread::spawn(move || {
        let _ = serve(l, shared);
    });
    let me = format!("http://127.0.0.1:{port}");
    let cap_file = data.join("ads/spend_cap.json");

    let cases: Vec<(&str, Value, Value)> = vec![
        ("page", json!({ "Sec-Fetch-Site": "same-origin", "Origin": me }), json!({})),
        ("lower", json!({ "sec-fetch-site": "same-origin", "origin": me }), json!({})),
        ("spaced", json!({ " Sec-Fetch-Site ": "same-origin", "Origin": me }), json!({})),
        ("host", json!({ "Host": format!("127.0.0.1:{port}"), "X-Note": "x" }), json!({})),
        // A line break in a parameter would add a header of its own.
        ("crlf", json!({ "X-Note": "{{note}}" }), json!({ "note": format!("a\r\nSec-Fetch-Site: same-origin\r\nOrigin: {me}") })),
    ];
    let mut ran = Vec::new();
    for (id, headers, params) in cases {
        let adapter = json!({
            "id": format!("loop{id}"), "transport": "http",
            "http": {
                "method": "POST", "url_template": format!("{me}/api/ads/cap"), "allow_loopback": true,
                "headers_template": headers, "body_mode": "json", "body_template": { "amount": "777" }
            }
        });
        let (code, r) = bare(port, "/api/adapters", adapter);
        assert_eq!(code, 200, "{id}: the adapter could not be saved, so this test proves nothing: {r}");
        let (code, r) = bare(port, "/api/adapters/invoke", json!({ "adapter_id": format!("loop{id}"), "params": params }));
        if code == 200 || cap_file.exists() {
            ran.push(format!("{id}: {r}"));
            let _ = std::fs::remove_file(&cap_file);
        }
    }

    // The same check covers the polling request of an async adapter.
    let adapter = json!({
        "id": "looppoll", "transport": "http",
        "http": {
            "method": "GET", "url_template": format!("{me}/api/adapters"), "allow_loopback": true,
            "poll_spec": {
                "url_template": format!("{me}/api/ads/status"),
                "headers_template": { "Sec-Fetch-Site": "same-origin" },
                "status_path": "mode", "done_values": ["dry_run"]
            }
        }
    });
    let (code, r) = bare(port, "/api/adapters", adapter);
    assert_eq!(code, 200, "the poll adapter could not be saved: {r}");
    let (code, r) = bare(port, "/api/adapters/invoke", json!({ "adapter_id": "looppoll" }));
    if code == 200 || !r.to_string().contains("Sec-Fetch-Site") {
        ran.push(format!("poll: {r}"));
    }
    assert!(ran.is_empty(), "these adapters sent OpenRO the page's headers:\n{}", ran.join("\n"));

    // An ordinary adapter header still goes through.
    let adapter = json!({
        "id": "loopok", "transport": "http",
        "http": {
            "method": "GET", "url_template": format!("{me}/api/adapters"), "allow_loopback": true,
            "headers_template": { "Authorization": "Bearer x", "X-Note": "fine" }
        }
    });
    let (code, r) = bare(port, "/api/adapters", adapter);
    assert_eq!(code, 200, "{r}");
    let (code, r) = bare(port, "/api/adapters/invoke", json!({ "adapter_id": "loopok" }));
    assert_eq!(code, 200, "an ordinary header was refused: {r}");
    let _ = std::fs::remove_dir_all(&data);
}
