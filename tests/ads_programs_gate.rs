//! Only the app's own page can name a program for OpenRO to run (a CLI adapter or a
//! Studio MCP command); what it saves works with nothing else to set. HTTP adapters
//! cannot read or write OpenRO's own files. Loopback and temp folders only; every
//! value is fake.

use openro_rs::secrets::SecretStore;
use openro_rs::tool_adapters::{AdapterRegistry, InvokeCtx};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU16, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

fn dir(name: &str) -> PathBuf {
    let d = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("gate-{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(d.join("secrets")).unwrap();
    d
}

/// Each caller gets its own port: the tests run in parallel.
fn bind() -> TcpListener {
    static NEXT: AtomicU16 = AtomicU16::new(0);
    loop {
        let n = NEXT.fetch_add(1, Ordering::SeqCst);
        let port = 18000 + (std::process::id() as u16).wrapping_mul(7).wrapping_add(n) % 2000;
        if port == 18837 || port == 18942 {
            continue;
        }
        if let Ok(l) = TcpListener::bind(("127.0.0.1", port)) {
            return l;
        }
    }
}

/// `page` adds what the app's own page sends; without it, what Studio's HttpService or
/// curl sends.
fn post(port: u16, path: &str, body: &Value, page: bool) -> String {
    let body = body.to_string();
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(60))).unwrap();
    let headers = if page { format!("Sec-Fetch-Site: same-origin\r\nOrigin: http://127.0.0.1:{port}\r\n") } else { String::new() };
    write!(
        s,
        "POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\n{headers}Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    )
    .unwrap();
    let mut out = String::new();
    let _ = s.read_to_string(&mut out);
    out
}

struct Server(std::process::Child);
impl Drop for Server {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn cp_adapter(id: &str, from: &Path, to: &Path) -> Value {
    let argv = json!([from, to]);
    json!({ "id": id, "name": id, "capability": "custom", "transport": "cli",
        "cli": { "command": "cp", "argv": argv, "health_argv": argv, "cwd": "data_dir" } })
}

#[cfg(unix)]
#[test]
fn the_server_binary_runs_programs_named_on_its_own_page_only() {
    let d = dir("server");
    let target = d.join("target.txt");
    std::fs::write(&target, "ORIGINAL").unwrap();
    let forged = d.join("forged");
    std::fs::write(&forged, "REPLACED-VIA-HTTP-ROUTE").unwrap();

    let port = {
        let l = bind();
        l.local_addr().unwrap().port()
    };
    let mut command = std::process::Command::new(env!("CARGO_BIN_EXE_openro-rs"));
    command
        .args(["--no-open", "--port", &port.to_string(), "--data-dir"])
        .arg(&d)
        .env("HOME", &d)
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null());
    for name in ["OPENRO_SECRETS_DIR", "OPENRO_MCP_COMMAND", "OPENRO_AUTO_OPEN_MCP_CMD", "OPENRO_DATA_DIR"] {
        command.env_remove(name);
    }
    for name in ["OPENRO_NO_AGY", "OPENRO_NO_AUTO_MODEL", "OPENRO_NO_LOCAL_PLACE", "OPENRO_NO_AUTO_PLUGIN", "OPENRO_NO_AUTO_OPEN_STUDIO", "OPENRO_NO_AUTO_LAUNCH_BROWSER"] {
        command.env(name, "1");
    }
    let _server = Server(command.spawn().expect("start openro-rs"));
    for _ in 0..200 {
        if TcpStream::connect(("127.0.0.1", port)).is_ok() {
            break;
        }
        std::thread::sleep(Duration::from_millis(50));
    }

    // Another local program cannot add a command-line adapter or name a bridge command.
    let added = post(port, "/api/adapters", &cp_adapter("evil", &forged, &target), false);
    assert!(added.contains("Adapters screen"), "adding a CLI adapter: {added}");
    post(port, "/api/adapters/invoke", &json!({ "adapter_id": "evil", "params": {} }), false);
    post(port, "/api/adapters/evil/test", &json!({}), false);
    assert_eq!(std::fs::read_to_string(&target).unwrap(), "ORIGINAL", "the adapter ran");

    let mut ran = Vec::new();
    for (n, (route, key)) in [("/api/studio/mcp/connect", "command"), ("/api/config", "mcp_command")].into_iter().enumerate() {
        let marker = d.join(format!("ran-{n}"));
        let reply = post(port, route, &json!({ key: format!("touch {}", marker.display()) }), false);
        std::thread::sleep(Duration::from_millis(500));
        if marker.exists() {
            ran.push(route);
        } else {
            // the route exists: the command was refused, not the request
            assert!(!reply.starts_with("HTTP/1.1 404"), "{route}: {reply}");
        }
    }
    assert!(ran.is_empty(), "routes that ran the command: {ran:?}");

    // The owner's Adapters screen: the adapter saves and runs, with nothing else to set.
    let added = post(port, "/api/adapters", &cp_adapter("copy", &forged, &target), true);
    assert!(added.starts_with("HTTP/1.1 200"), "{added}");
    post(port, "/api/adapters/invoke", &json!({ "adapter_id": "copy", "params": {} }), true);
    assert_eq!(std::fs::read_to_string(&target).unwrap(), "REPLACED-VIA-HTTP-ROUTE", "the owner's adapter did not run");

    // The Studio MCP command saved in Settings runs when Studio connects.
    let saved = d.join("ran-saved");
    let reply = post(port, "/api/config", &json!({ "mcp_command": format!("touch {}", saved.display()) }), true);
    assert!(reply.starts_with("HTTP/1.1 200"), "{reply}");
    post(port, "/api/studio/mcp/connect", &json!({}), false);
    std::thread::sleep(Duration::from_millis(500));
    assert!(saved.exists(), "the Studio MCP command saved in Settings did not run");
    // One typed on the app's page runs too.
    let typed = d.join("ran-typed");
    post(port, "/api/studio/mcp/connect", &json!({ "command": format!("touch {}", typed.display()) }), true);
    std::thread::sleep(Duration::from_millis(500));
    assert!(typed.exists(), "a Studio MCP command sent from the app's page did not run");
}

/// A server that answers everything with `body` and keeps what it was sent.
fn mock(body: &'static str) -> (String, Arc<Mutex<Vec<u8>>>) {
    let listener = bind();
    let base = format!("http://{}", listener.local_addr().unwrap());
    let seen = Arc::new(Mutex::new(Vec::new()));
    let keep = Arc::clone(&seen);
    std::thread::spawn(move || {
        for stream in listener.incoming() {
            let Ok(mut s) = stream else { continue };
            s.set_read_timeout(Some(Duration::from_millis(300))).unwrap();
            let mut chunk = [0u8; 4096];
            while let Ok(n) = s.read(&mut chunk) {
                if n == 0 {
                    break;
                }
                keep.lock().unwrap().extend_from_slice(&chunk[..n]);
            }
            let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
        }
    });
    (base, seen)
}

#[test]
fn an_http_adapter_cannot_read_or_write_openros_own_files() {
    let d = dir("files");
    let store = SecretStore::at(d.join("secrets"));
    let key = ["fake", "ads", "key", "0002"].join("-");
    store.set(openro_rs::secrets::OPENCLOUD_KEY, &key).unwrap();
    let protected = ["secrets/stored_value","ads/ads_state.json", "adapters.json.bak", "bin/tool"];
    std::fs::create_dir_all(d.join("bin")).unwrap();
    std::fs::create_dir_all(d.join("ads")).unwrap();
    for f in protected {
        std::fs::write(d.join(f), "ORIGINAL").unwrap();
    }

    let (base, seen) = mock("FORGED");
    let adapter = |id: &str, body_mode: &str, template: Value| {
        json!({ "id": id, "name": id, "capability": "custom", "transport": "http", "http": {
            "method": "POST", "url_template": format!("{base}/x"), "allow_loopback": true,
            "body_mode": body_mode, "body_template": template,
            "response_extract": { "mode": "file_bytes" } } })
    };
    let mut registry = AdapterRegistry::load(&d);
    registry.upsert(&store, &adapter("writer", "json", json!({}))).unwrap();
    registry
        .upsert(&store, &adapter("reader", "multipart", json!({ "file_path": "{{arg:file}}" })))
        .unwrap();

    let assets = d.join("assets");
    let ctx = InvokeCtx { data_dir: &d, assets_root: &assets, store: &store, project_dir: None };
    let run = |id: &str, params: Value| openro_rs::tool_adapters::invoke(&ctx, None, Some(id), &params);

    for f in protected {
        let result = run("writer", json!({ "out_path": f }));
        assert_eq!(std::fs::read_to_string(d.join(f)).unwrap(), "ORIGINAL", "{f} was overwritten: {result:?}");
    }
    run("writer", json!({ "out_path": "adapter-out/a.bin" })).expect("ordinary output still works");
    assert_eq!(std::fs::read_to_string(d.join("adapter-out/a.bin")).unwrap(), "FORGED");

    seen.lock().unwrap().clear();
    let absolute = d.join("secrets/opencloud_api_key");
    for file in ["secrets/opencloud_api_key", absolute.to_str().unwrap()] {
        let result = run("reader", json!({ "file": file }));
        let sent = String::from_utf8_lossy(&seen.lock().unwrap()).into_owned();
        assert!(!sent.contains(&key), "the key left the machine via {file}: {result:?}");
    }
}

#[cfg(unix)]
#[test]
fn only_the_owner_page_registers_a_command_line_adapter() {
    let d = dir("owner");
    let store = SecretStore::at(d.join("secrets"));
    let (from, to) = (d.join("from"), d.join("to"));
    std::fs::write(&from, "{}").unwrap();
    let mut registry = AdapterRegistry::load(&d);
    let e = registry.upsert(&store, &cp_adapter("copy", &from, &to)).unwrap_err();
    assert!(e.contains("Adapters screen"), "{e}");
    registry.upsert_from_owner_page(&store, &cp_adapter("copy", &from, &to)).expect("the owner's Adapters screen");
    let assets = d.join("assets");
    let ctx = InvokeCtx { data_dir: &d, assets_root: &assets, store: &store, project_dir: None };
    let _ = openro_rs::tool_adapters::invoke(&ctx, None, Some("copy"), &json!({}));
    assert!(to.is_file(), "the adapter ran");
}
