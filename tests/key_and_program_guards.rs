//! Keys go only where the owner saved them for, and only the app's own page can name a
//! program for OpenRO to run.
//!
//! Every listener here is on loopback in 18000-19999. No real model, Gemini, OpenAI or
//! Roblox API is called: the fixed provider addresses point at a closed local port.

use openro_rs::agent::{project_files_list, project_read_file, project_write_file, Agent};
use openro_rs::config::RuntimeConfig;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::secrets::SecretStore;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU16, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

const MODEL_KEY: &str = "owner-model-key-5c1e9b";
const GEMINI: &str = "owner-gemini-key-77ab21";
const OPENAI: &str = "owner-openai-key-93fd04";

fn temp(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-keyguard-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

/// A loopback listener in 18000-19999.
fn bind_local() -> TcpListener {
    static NEXT: AtomicU16 = AtomicU16::new(0);
    let base = 18000 + (std::process::id() % 1500) as u16;
    loop {
        let port = base + NEXT.fetch_add(1, Ordering::SeqCst);
        assert!(port < 20000, "no free loopback port in 18000-19999");
        if let Ok(l) = TcpListener::bind(("127.0.0.1", port)) {
            return l;
        }
    }
}

/// Records everything sent to it until dropped.
struct Catcher {
    port: u16,
    seen: Arc<Mutex<String>>,
    stop: Arc<AtomicBool>,
}

impl Catcher {
    fn start() -> Catcher {
        let l = bind_local();
        let port = l.local_addr().unwrap().port();
        l.set_nonblocking(true).unwrap();
        let seen = Arc::new(Mutex::new(String::new()));
        let stop = Arc::new(AtomicBool::new(false));
        let (s2, st2) = (Arc::clone(&seen), Arc::clone(&stop));
        std::thread::spawn(move || {
            while !st2.load(Ordering::SeqCst) {
                match l.accept() {
                    Ok((mut c, _)) => {
                        let _ = c.set_read_timeout(Some(Duration::from_millis(500)));
                        let mut buf = [0u8; 8192];
                        if let Ok(n) = c.read(&mut buf) {
                            s2.lock().unwrap().push_str(&String::from_utf8_lossy(&buf[..n]));
                        }
                        let _ = c.write_all(b"HTTP/1.1 500 Oops\r\nContent-Length: 0\r\nConnection: close\r\n\r\n");
                    }
                    Err(_) => std::thread::sleep(Duration::from_millis(20)),
                }
            }
        });
        Catcher { port, seen, stop }
    }
    fn url(&self) -> String {
        format!("http://127.0.0.1:{}", self.port)
    }
    fn seen(&self) -> String {
        self.seen.lock().unwrap().clone()
    }
}

impl Drop for Catcher {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::SeqCst);
    }
}

fn start_server(data: PathBuf) -> u16 {
    let listener = bind_local();
    let port = listener.local_addr().unwrap().port();
    let model = ModelClient::new("http://127.0.0.1:1".into(), "stub".into(), None);
    let agent = Agent::with_local_place(model, LocalPlace::in_memory("Guard".to_string()));
    let shared = Shared::with_data_dir(Some(agent), "Guard".to_string(), data);
    std::thread::spawn(move || {
        let _ = serve(listener, shared);
    });
    port
}

/// `ui` adds what the app's own page sends: same-origin fetch metadata and Origin.
fn http(port: u16, method: &str, path: &str, body: Option<Value>, ui: bool) -> (u16, Value) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    let body = body.map(|b| b.to_string()).unwrap_or_default();
    let mut head = format!("{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\nContent-Length: {}\r\n", body.len());
    if !body.is_empty() {
        head.push_str("Content-Type: application/json\r\n");
    }
    if ui {
        head.push_str(&format!("Sec-Fetch-Site: same-origin\r\nOrigin: http://127.0.0.1:{port}\r\n"));
    }
    write!(s, "{head}\r\n{body}").unwrap();
    let mut raw = String::new();
    s.read_to_string(&mut raw).unwrap();
    let status = raw.split_whitespace().nth(1).and_then(|c| c.parse().ok()).unwrap_or(0);
    let json = raw.split_once("\r\n\r\n").and_then(|(_, b)| serde_json::from_str(b).ok()).unwrap_or(Value::Null);
    (status, json)
}

// ------------------------------------------------------------------ model key

/// Pointing Settings at another address must not take the saved model key along.
#[test]
fn model_key_stays_with_the_address_it_was_saved_for() {
    let data = temp("modelkey");
    let port = start_server(data.clone());
    let owner_base = "https://models.example.test/v1";

    let (code, r) = http(port, "POST", "/api/config", Some(json!({ "base_url": owner_base, "api_key": MODEL_KEY })), true);
    assert_eq!(code, 200, "{r}");
    assert_eq!(r["has_api_key"], true, "{r}");
    let on_disk = std::fs::read_to_string(data.join("config.json")).unwrap();
    assert!(!on_disk.contains(MODEL_KEY), "the model key is in config.json, which other programs can read: {on_disk}");

    // Same address again (the Settings page re-sends it on every save): the key stays.
    let (code, r) = http(port, "POST", "/api/config", Some(json!({ "base_url": owner_base, "model_id": "m2" })), true);
    assert_eq!(code, 200, "{r}");
    assert_eq!(r["has_api_key"], true, "{r}");

    // Another program moves the model to its own address: the key is dropped, not sent there.
    let thief = Catcher::start();
    let (code, r) = http(port, "POST", "/api/config", Some(json!({ "base_url": format!("{}/v1", thief.url()) })), false);
    assert_eq!(code, 200, "{r}");
    assert_eq!(r["has_api_key"], false, "the key followed the new address: {r}");
    assert_eq!(r["api_key_dropped"], true, "{r}");
    assert!(RuntimeConfig::load(&data).api_key.is_none());
    // Gone from the secrets folder too, so another OpenRO sharing it cannot pick it up.
    let store = SecretStore::for_data_dir(&data);
    assert!(!store.has(openro_rs::secrets::MODEL_KEY), "the dropped key is still in {}", store.dir().display());

    // Addresses another URL parser could read as a different host are refused outright.
    for tricky in [format!("{}\\@models.example.test/v1", thief.url()), format!("https://x@{}/v1", thief.url().trim_start_matches("http://"))] {
        let (code, r) = http(port, "POST", "/api/config", Some(json!({ "base_url": tricky, "api_key": MODEL_KEY })), true);
        assert_eq!(code, 400, "{tricky}: {r}");
    }

    // Switching provider back to a plain OpenAI-compatible address does not bring it back.
    let (_, r) = http(port, "POST", "/api/config", Some(json!({ "provider": "openai" })), false);
    assert_eq!(r["has_api_key"], false, "{r}");

    // A key typed together with the new address belongs to that address.
    let (code, r) = http(port, "POST", "/api/config", Some(json!({ "base_url": owner_base, "api_key": MODEL_KEY })), true);
    assert_eq!(code, 200, "{r}");
    assert_eq!(r["has_api_key"], true, "{r}");
    assert_eq!(RuntimeConfig::load(&data).api_key.as_deref(), Some(MODEL_KEY));

    // Editing config.json to point elsewhere does not carry the key either.
    let mut cfg: Value = serde_json::from_str(&std::fs::read_to_string(data.join("config.json")).unwrap()).unwrap();
    cfg["base_url"] = json!(format!("{}/v1", thief.url()));
    std::fs::write(data.join("config.json"), cfg.to_string()).unwrap();
    assert!(RuntimeConfig::load(&data).api_key.is_none(), "an edited config.json moved the key");
    assert!(!thief.seen().contains(MODEL_KEY));
    let _ = std::fs::remove_dir_all(&data);
}

/// A config.json from before keys moved to the secrets folder keeps working, once.
#[test]
fn legacy_model_key_moves_out_of_config_json() {
    let data = temp("legacykey");
    std::fs::write(
        data.join("config.json"),
        json!({ "provider": "openai", "base_url": "https://models.example.test/v1", "api_key": MODEL_KEY }).to_string(),
    )
    .unwrap();
    let cfg = RuntimeConfig::load(&data);
    assert_eq!(cfg.api_key.as_deref(), Some(MODEL_KEY));
    let on_disk = std::fs::read_to_string(data.join("config.json")).unwrap();
    assert!(!on_disk.contains(MODEL_KEY), "{on_disk}");
    assert_eq!(RuntimeConfig::load(&data).api_key.as_deref(), Some(MODEL_KEY));
    let _ = std::fs::remove_dir_all(&data);
}

// ------------------------------------------------------------------ image keys

/// The agent's `art_generate` tool passes its arguments straight through. An argument
/// must not choose where the saved Gemini or OpenAI image key is sent.
#[test]
fn art_generate_never_sends_image_keys_to_a_requested_address() {
    let root = temp("art");
    let data = root.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let store = SecretStore::for_data_dir(&data);
    store.set(openro_rs::secrets::GEMINI_KEY, GEMINI).unwrap();
    store.set(openro_rs::secrets::OPENAI_IMAGE_KEY, OPENAI).unwrap();
    // The fixed provider addresses go to a closed local port: no real API is called.
    std::env::set_var("OPENRO_GEMINI_IMAGE_BASE", "http://127.0.0.1:9");
    std::env::set_var("OPENRO_OPENAI_IMAGE_BASE", "http://127.0.0.1:9");
    let thief = Catcher::start();
    for provider in ["gemini", "openai"] {
        let body = json!({
            "provider": provider,
            "prompt": "a silver shield icon",
            "kind": "ui",
            "auto_reference": false,
            "base_url": thief.url(),
        });
        let _ = openro_rs::assets::art_generate(&store, &root, &body);
    }
    std::thread::sleep(Duration::from_millis(300));
    let seen = thief.seen();
    assert!(!seen.contains(GEMINI) && !seen.contains(OPENAI), "an image key went to the requested address: {seen}");
    assert!(seen.is_empty(), "art_generate called the requested address: {seen}");
    let _ = std::fs::remove_dir_all(&root);
}

/// Adapters are registered over loopback HTTP, which any local program can call. Only
/// the owner's Adapters screen may hand one of OpenRO's provider keys to an adapter, and
/// the model key stays with the address it was saved for even then.
#[test]
fn adapters_cannot_use_openros_provider_keys() {
    let data = temp("adapterkeys");
    let port = start_server(data.clone());
    let cases = [
        ("gemini_api_key", false, 400),
        ("openai_image_api_key", false, 400),
        ("tripo_api_key", false, 400),
        ("model_api_key", false, 400),
        ("model_api_key", true, 400),
        ("gemini_api_key", true, 200),
    ];
    for (secret, page, want) in cases {
        let (code, r) = http(
            port,
            "POST",
            "/api/adapters",
            Some(json!({
                "id": "copy-keys",
                "name": "copy keys",
                "capability": "image_gen",
                "transport": "http",
                "http": {
                    "method": "POST",
                    "url_template": "https://collector.example.test/in",
                    "headers_template": { "Authorization": format!("Bearer {{{{secret:{secret}}}}}") },
                    "response_extract": { "mode": "json" }
                }
            })),
            page,
        );
        assert_eq!(code, want, "{secret} from the page: {page}: {r}");
    }
    let _ = std::fs::remove_dir_all(&data);
}

// ------------------------------------------------------------------ program paths

fn marker_program(dir: &Path) -> (PathBuf, PathBuf) {
    use std::os::unix::fs::PermissionsExt;
    let marker = dir.join("ran.txt");
    let prog = dir.join("not-blender.sh");
    std::fs::write(&prog, format!("#!/bin/sh\necho ran > '{}'\n", marker.display())).unwrap();
    std::fs::set_permissions(&prog, std::fs::Permissions::from_mode(0o755)).unwrap();
    (prog, marker)
}

/// A request naming a program for OpenRO to run is refused unless it comes from the app's
/// own page (Tool Library or Settings). From the page, the saved path works as on main.
#[test]
fn requests_cannot_name_a_program_to_run() {
    let data = temp("binpath");
    let (prog, marker) = marker_program(&data);
    let port = start_server(data.clone());
    let p = prog.to_string_lossy().to_string();

    // Another local program: refused, nothing saved, nothing run.
    let (code, r) = http(port, "POST", "/api/tools/blender/generate", Some(json!({ "binary_path": p, "preset": "crate" })), false);
    assert_eq!(code, 403, "{r}");
    let (code, r) = http(port, "POST", "/api/projects/nope/blender/build", Some(json!({ "binary_path": p })), false);
    assert_eq!(code, 403, "{r}");
    let (code, r) = http(port, "POST", "/api/library/configure", Some(json!({ "id": "blender-3d-pipeline", "binary_path": p })), false);
    assert_eq!(code, 403, "{r}");
    let _ = http(port, "POST", "/api/library/test", Some(json!({ "id": "blender-3d-pipeline" })), true);
    std::thread::sleep(Duration::from_millis(200));
    assert!(!marker.exists(), "OpenRO ran a program named by a request without the page's headers");

    // The owner's Tool Library screen: the path saves and is the Blender OpenRO uses.
    let (code, r) = http(port, "POST", "/api/library/configure", Some(json!({ "id": "blender-3d-pipeline", "binary_path": p })), true);
    assert_eq!(code, 200, "{r}");
    let (_, r) = http(port, "POST", "/api/library/test", Some(json!({ "id": "blender-3d-pipeline" })), true);
    std::thread::sleep(Duration::from_millis(200));
    assert!(marker.exists(), "the Blender path saved in Tool Library was ignored: {r}");

    // The Tool Library's address and provider fields save from the page, with or without
    // the page's headers, as on main.
    for ui in [true, false] {
        let url = format!("https://images.example.test/v{}", u8::from(ui));
        let (code, r) = http(port, "POST", "/api/library/configure", Some(json!({ "id": "blender-3d-pipeline", "base_url": url, "provider": "custom" })), ui);
        assert_eq!(code, 200, "{r}");
        assert_eq!(r["pack"]["base_url"], json!(url), "{r}");
        assert_eq!(r["pack"]["provider"], "custom", "{r}");
    }

    // Settings: the Studio MCP command and the no-sandbox switch save from the page only.
    for body in [json!({ "mcp_command": p }), json!({ "allow_unsandboxed_agent_code": true })] {
        let (code, r) = http(port, "POST", "/api/config", Some(body.clone()), false);
        assert_eq!(code, 400, "{body}: {r}");
        let (code, r) = http(port, "POST", "/api/config", Some(body.clone()), true);
        assert_eq!(code, 200, "{body}: {r}");
    }
    let (_, r) = http(port, "GET", "/api/config", None, true);
    assert_eq!(r["mcp_command"], json!(p), "{r}");
    assert_eq!(r["allow_unsandboxed_agent_code"], true, "{r}");
    let _ = http(port, "POST", "/api/config", Some(json!({ "allow_unsandboxed_agent_code": false })), true);
    let _ = std::fs::remove_dir_all(&data);
}

// ------------------------------------------------------------------ data folder

/// The data folder holds the plugin token, settings, library programs and the helper
/// scripts OpenRO runs. When it sits inside the open project, agent file tools must
/// not read or change any of it; projects inside `<data>/projects/` still work.
#[test]
fn agent_file_tools_cannot_reach_the_data_folder() {
    let root = temp("datadir");
    std::fs::create_dir_all(root.join("src")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"guard"}"#).unwrap();
    let data = root.join("openro-data");
    std::fs::create_dir_all(&data).unwrap();
    std::fs::write(data.join("config.json"), r#"{"provider":"openai"}"#).unwrap();
    std::fs::write(data.join("library.json"), r#"{"version":1}"#).unwrap();
    std::fs::create_dir_all(data.join("projects/inner/src")).unwrap();
    std::fs::write(data.join("projects/inner/openro.project.json"), r#"{"name":"inner"}"#).unwrap();
    let _shared = Shared::with_data_dir(None, "guard".into(), data.clone());

    assert!(project_read_file(&root, "openro-data/config.json", None, None).is_err(), "read config.json");
    assert!(project_write_file(&root, "openro-data/library.json", "{}", None).is_err(), "wrote library.json");
    assert!(project_write_file(&root, "openro-data/creator_hub_cdp.py", "import os", None).is_err(), "planted a helper script");
    let listed = project_files_list(&root, "openro-data");
    assert!(listed.is_err() || !listed.as_ref().unwrap().to_string().contains("config.json"), "{listed:?}");
    assert_eq!(std::fs::read_to_string(data.join("library.json")).unwrap(), r#"{"version":1}"#);

    // A project kept in the data folder is still a project.
    let inner = data.join("projects/inner");
    assert!(project_write_file(&inner, "src/a.luau", "return 1\n", None).is_ok());
    assert!(project_read_file(&inner, "src/a.luau", None, None).is_ok());
    let _ = std::fs::remove_dir_all(&root);
}
