//! End-to-end HTTP tests for Open-Ro institutional studio workflows:
//! 1. Read-only synthesized project context (`GET /api/projects/:id/context`,
//!    `POST /api/projects/:id/context/refresh`, `POST /api/mcp` resources)
//! 2. Self-healing tool & Studio recovery (`GET /api/projects/:id/recovery`,
//!    `POST /api/projects/:id/recovery/check`)
//! 3. Reusable Studio playbooks (`GET /api/playbooks/recommended`,
//!    `POST /api/playbooks/publish`, `POST /api/playbooks/adopt`)
//! 4. Swarm institutional signal in `/api/swarm/default/board`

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
        .unwrap_or_else(|_| openro_rs::config::scratch_root());
    let dir = base
        .join("openro-studio-workflows-http")
        .join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn start_server_with_project(data_dir: PathBuf) -> (u16, PathBuf) {
    let proj_dir = data_dir.join("projects/sky-haven");
    std::fs::create_dir_all(proj_dir.join("src/server")).unwrap();
    std::fs::create_dir_all(proj_dir.join("scene")).unwrap();
    std::fs::create_dir_all(proj_dir.join(".openro")).unwrap();
    std::fs::write(
        proj_dir.join("openro.project.json"),
        r#"{"name":"Sky Haven","rojoProject":"default.project.json","version":1}"#,
    )
    .unwrap();
    std::fs::write(
        proj_dir.join("scene/scene_graph.json"),
        r#"{"realm":"skyisland","nodes":[{"id":"tower","role":"hero_focal_landmark"}]}"#,
    )
    .unwrap();
    std::fs::write(
        proj_dir.join(".openro/game-spec.json"),
        r#"{"genre":"combat","realm":"skyisland","summary":"Sky Haven arena with token sk-live-secret1234567890"}"#,
    )
    .unwrap();
    std::fs::write(
        proj_dir.join("src/server/Arena.luau"),
        "local RS = game:GetService('ReplicatedStorage')\nlocal DS = game:GetService('DataStoreService')\n",
    )
    .unwrap();
    std::fs::write(
        data_dir.join("projects.json"),
        json!({
            "active": "sky-haven",
            "roots": [data_dir.join("projects")],
            "opened": [proj_dir],
        })
        .to_string(),
    )
    .unwrap();

    let listener = TcpListener::bind(("127.0.0.1", 0)).expect("bind loopback");
    let port = listener.local_addr().unwrap().port();
    let agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:9/v1".into(), "stub-model".into(), None),
        LocalPlace::in_memory("Sky Haven".into()),
    );
    let shared = Shared::with_data_dir(Some(agent), "Sky Haven".to_string(), data_dir);
    std::thread::spawn(move || {
        let _ = serve(listener, shared);
    });
    (port, proj_dir)
}

fn api_with_headers(
    port: u16,
    method: &str,
    path: &str,
    host: Option<&str>,
    origin: Option<&str>,
    body: Option<Value>,
) -> (u16, Value) {
    let mut stream = std::net::TcpStream::connect(("127.0.0.1", port)).expect("connect");
    let payload = body.map(|v| v.to_string()).unwrap_or_default();
    let ct = if payload.is_empty() {
        ""
    } else {
        "Content-Type: application/json\r\n"
    };
    let host_hdr = host.unwrap_or(&format!("127.0.0.1:{port}")).to_string();
    let origin_hdr = origin
        .map(|o| format!("Origin: {o}\r\n"))
        .unwrap_or_default();
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: {host_hdr}\r\n{origin_hdr}{ct}Content-Length: {}\r\nConnection: close\r\n\r\n{payload}",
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

fn api(port: u16, method: &str, path: &str, body: Option<Value>) -> (u16, Value) {
    api_with_headers(port, method, path, None, None, body)
}

#[test]
fn context_recovery_playbooks_mcp_and_swarm_signal_http_e2e() {
    let data_dir = scratch_dir("e2e");
    let (port, proj_dir) = start_server_with_project(data_dir.clone());

    // 1. Project Context: GET before refresh is read-only & non-synthesized
    let (st, ctx0) = api(port, "GET", "/api/projects/sky-haven/context", None);
    assert_eq!(st, 200);
    assert_eq!(ctx0["synthesized"], json!(false));
    assert_eq!(ctx0["read_only"], json!(true));

    // Refresh synthesizes 5 scrubbed 0600 files
    let (st, ctx1) = api(port, "POST", "/api/projects/sky-haven/context/refresh", Some(json!({})));
    assert_eq!(st, 200);
    assert_eq!(ctx1["synthesized"], json!(true));
    assert_eq!(ctx1["secret_findings"], json!(0));
    let files = ctx1["files"].as_array().unwrap();
    assert_eq!(files.len(), 5);
    let brief_text = files[0]["content"].as_str().unwrap();
    assert!(brief_text.contains("Sky Haven"));
    assert!(!brief_text.contains("sk-live-secret1234567890"));
    assert!(brief_text.contains("••••"));

    // Cross-origin CSRF rejected
    let (csrf_st, _) = api_with_headers(
        port,
        "POST",
        "/api/projects/sky-haven/context/refresh",
        None,
        Some("https://evil.example"),
        Some(json!({})),
    );
    assert_eq!(csrf_st, 403);

    // MCP resources/list + resources/read + traversal rejection
    let (st, mcp_list) = api(
        port,
        "POST",
        "/api/mcp",
        Some(json!({"jsonrpc":"2.0","id":1,"method":"resources/list"})),
    );
    assert_eq!(st, 200);
    assert_eq!(mcp_list["result"]["resources"].as_array().unwrap().len(), 5);

    let (st, mcp_read) = api(
        port,
        "POST",
        "/api/mcp",
        Some(json!({
            "jsonrpc":"2.0",
            "id":2,
            "method":"resources/read",
            "params":{"uri":"openro://project/sky-haven/context/systems.md"}
        })),
    );
    assert_eq!(st, 200);
    assert!(mcp_read["result"]["contents"][0]["text"]
        .as_str()
        .unwrap()
        .contains("Arena.luau"));

    let (st, mcp_trav) = api(
        port,
        "POST",
        "/api/mcp",
        Some(json!({
            "jsonrpc":"2.0",
            "id":3,
            "method":"resources/read",
            "params":{"uri":"openro://project/sky-haven/context/../secrets"}
        })),
    );
    assert_eq!(st, 200);
    assert!(mcp_trav.get("error").is_some());

    // 2. Tool Recovery Health + classification
    let (st, rec_get) = api(port, "GET", "/api/projects/sky-haven/recovery", None);
    assert_eq!(st, 200);
    assert_eq!(rec_get["max_events"], json!(100));

    let (st, rec_chk) = api(
        port,
        "POST",
        "/api/projects/sky-haven/recovery/check",
        Some(json!({"error":"OpenCloud HTTP 429 Too Many Requests","source":"opencloud"})),
    );
    assert_eq!(st, 200);
    let diags = rec_chk["diagnostics"].as_array().unwrap();
    assert!(diags.iter().any(|d| d["category"] == "opencloud_rate_limit" && d["recoverable"] == true));
    assert!(proj_dir.join(".openro/recovery-log.json").is_file());

    // 3. Studio Playbooks publish, recommend, adopt
    let (st, pb_pub) = api(
        port,
        "POST",
        "/api/playbooks/publish",
        Some(json!({
            "title": "Sky Island Wind Glider",
            "category": "Movement",
            "summary": "Verified wind glider for skyisland traversal",
            "biomes": ["skyisland"],
            "script_patterns": ["DataStoreService"],
            "systems": ["wind_glider"],
            "verified": true
        })),
    );
    assert_eq!(st, 200);
    assert_eq!(pb_pub["playbook"]["id"], "sky-island-wind-glider");

    let (st, pb_rec) = api(
        port,
        "GET",
        "/api/playbooks/recommended?project_id=sky-haven&limit=5",
        None,
    );
    assert_eq!(st, 200);
    let recs = pb_rec["recommendations"].as_array().unwrap();
    assert!(!recs.is_empty());
    assert!(
        recs.iter()
            .any(|r| r["playbook"]["id"] == "sky-island-wind-glider"),
        "expected published playbook in recommendations: {recs:?}"
    );
    assert!(
        recs[0]["score"].as_i64().unwrap() >= recs.last().unwrap()["score"].as_i64().unwrap(),
        "recommendations must be ranked descending by score"
    );

    let (st, pb_adopt) = api(
        port,
        "POST",
        "/api/playbooks/adopt",
        Some(json!({
            "playbook_id": "sky-island-wind-glider",
            "project_id": "sky-haven"
        })),
    );
    assert_eq!(st, 200);
    assert_eq!(pb_adopt["playbook"]["adoptions"], 1);
    assert!(proj_dir
        .join(".openro/adopted-playbooks/sky-island-wind-glider.json")
        .is_file());

    // 4. Swarm Institutional Signal on board snapshot
    let (st, planned) = api(
        port,
        "POST",
        "/api/swarm/default/plan",
        Some(json!({
            "task": "Build a sky island katana arena with combat and HUD",
            "project_id": "sky-haven",
            "skip_clarify": true
        })),
    );
    assert_eq!(st, 200);
    let run_id = planned["id"].as_str().unwrap();
    assert!(planned["board"]["signal"]["total_posts"].is_number());
    assert!(planned["board"]["signal"]["overlap_count"].is_number());
    assert!(planned["board"]["signal"]["missing_critic_count"].is_number());

    let (st, board) = api(
        port,
        "GET",
        &format!("/api/swarm/default/board?id={run_id}"),
        None,
    );
    assert_eq!(st, 200);
    assert!(board["board"]["signal"]["signal_ratio_pct"].is_number());

    let _ = std::fs::remove_dir_all(&data_dir);
}
