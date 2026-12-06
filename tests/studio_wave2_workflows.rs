//! Wave 2 Studio Workflow integration tests:
//! 1. Verifiable Studio Goal Loops (`GET/POST /api/projects/:id/goals`, `/tick`, `/stop`)
//! 2. Fast Calibrated Studio Task Triage (`POST /api/projects/:id/triage`)
//! 3. Structured Studio Design Precedents (`GET/POST /api/projects/:id/decisions` + `.openro/context/decisions.md`)
//! 4. Claim-Requires-Proof & Lifecycle Graduation (`BoardEvent::Verify` fail-closed + `/api/playbooks/graduate`)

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
        .join("openro-wave2-tests")
        .join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn start_server(data_dir: PathBuf) -> (u16, PathBuf) {
    let proj_dir = data_dir.join("projects/starfall-arena");
    std::fs::create_dir_all(proj_dir.join("src/server")).unwrap();
    std::fs::create_dir_all(proj_dir.join("scene")).unwrap();
    std::fs::create_dir_all(proj_dir.join(".openro")).unwrap();
    std::fs::write(
        proj_dir.join("openro.project.json"),
        r#"{"name":"Starfall Arena","rojoProject":"default.project.json","version":1}"#,
    )
    .unwrap();
    std::fs::write(
        proj_dir.join("src/server/Core.luau"),
        "local M = {}\nfunction M.ping() return true end\nreturn M\n",
    )
    .unwrap();
    std::fs::write(
        data_dir.join("projects.json"),
        json!({
            "active": "starfall-arena",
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
        LocalPlace::in_memory("Starfall Arena".into()),
    );
    let shared = Shared::with_data_dir(Some(agent), "Starfall Arena".to_string(), data_dir);
    std::thread::spawn(move || {
        let _ = serve(listener, shared);
    });
    (port, proj_dir)
}

fn api(port: u16, method: &str, path: &str, body: Option<Value>) -> (u16, Value) {
    let mut stream = std::net::TcpStream::connect(("127.0.0.1", port)).expect("connect");
    let payload = body.map(|v| v.to_string()).unwrap_or_default();
    let ct = if payload.is_empty() {
        ""
    } else {
        "Content-Type: application/json\r\n"
    };
    let req = format!(
        "{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n{ct}Content-Length: {}\r\nConnection: close\r\n\r\n{payload}",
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

#[test]
fn wave2_goals_triage_precedents_proof_gate_and_graduation_e2e() {
    let data_dir = scratch_dir("e2e");
    let (port, proj_dir) = start_server(data_dir.clone());

    // 1. Studio Goal Loops: create, tick to achieved, create & stop
    let (st, created) = api(
        port,
        "POST",
        "/api/projects/starfall-arena/goals",
        Some(json!({ "title": "Polish Combat & Sightlines", "max_cycles": 4, "max_cost_usd": 2.0, "critic_target": 8.0 })),
    );
    assert_eq!(st, 200);
    let gid = created["goal"]["id"].as_str().unwrap().to_string();
    assert_eq!(created["goal"]["status"], "running");

    let (st, ticked) = api(
        port,
        "POST",
        &format!("/api/projects/starfall-arena/goals/{gid}/tick"),
        Some(json!({ "luau_errors": 0, "sightline_studs": 40.0, "aabb_overlaps": 0, "critic_score": 8.6 })),
    );
    assert_eq!(st, 200);
    assert_eq!(ticked["goal"]["status"], "achieved");
    assert_eq!(ticked["goal"]["finish_line_passed"], true);

    let (st, created2) = api(
        port,
        "POST",
        "/api/projects/starfall-arena/goals",
        Some(json!({ "title": "Stoppable Goal", "max_cycles": 5 })),
    );
    assert_eq!(st, 200);
    let gid2 = created2["goal"]["id"].as_str().unwrap().to_string();
    let (st, stopped) = api(
        port,
        "POST",
        &format!("/api/projects/starfall-arena/goals/{gid2}/stop"),
        Some(json!({ "reason": "paused by operator" })),
    );
    assert_eq!(st, 200);
    assert_eq!(stopped["goal"]["status"], "stopped");

    let (st, listed) = api(port, "GET", "/api/projects/starfall-arena/goals", None);
    assert_eq!(st, 200);
    assert_eq!(listed["goals"].as_array().unwrap().len(), 2);

    // 2. Fast Calibrated Task Triage
    let (st, tr_vague) = api(
        port,
        "POST",
        "/api/projects/starfall-arena/triage",
        Some(json!({ "task": "fix it" })),
    );
    assert_eq!(st, 200);
    assert_eq!(tr_vague["triage"]["abstain"], true);

    let (st, tr_critic) = api(
        port,
        "POST",
        "/api/projects/starfall-arena/triage",
        Some(json!({ "task": "Run visual critique on viewport sightline and HUD contrast" })),
    );
    assert_eq!(st, 200);
    assert_eq!(tr_critic["triage"]["route"], "visual_critic_only");
    assert_eq!(tr_critic["triage"]["abstain"], false);

    // 3. Structured Studio Design Precedents -> folded into .openro/context/decisions.md
    let (st, dec_post) = api(
        port,
        "POST",
        "/api/projects/starfall-arena/decisions",
        Some(json!({
            "category": "art",
            "title": "Dusk Skybox & 44px Touch Targets",
            "rationale": "Keep HUD buttons legible at 844x390 and preserve key sk-secret-1234567890abcdef out",
            "rule": "Never use raw TextSize literals"
        })),
    );
    assert_eq!(st, 200);
    assert_eq!(dec_post["decision"]["category"], "art");
    assert!(!dec_post["decision"]["rationale"]
        .as_str()
        .unwrap()
        .contains("sk-secret-1234567890abcdef"));

    let (st, dec_get) = api(port, "GET", "/api/projects/starfall-arena/decisions", None);
    assert_eq!(st, 200);
    assert_eq!(dec_get["decisions"].as_array().unwrap().len(), 1);
    let decisions_md = std::fs::read_to_string(proj_dir.join(".openro/context/decisions.md")).unwrap();
    assert!(decisions_md.contains("Dusk Skybox & 44px Touch Targets"));

    // 4. Claim-Requires-Proof on Swarm Board HTTP + Playbook Lifecycle Graduation
    let (st, planned) = api(
        port,
        "POST",
        "/api/swarm/default/plan",
        Some(json!({ "task": "fix HUD padding in src/client/Hud.luau", "skip_clarify": true, "force": true })),
    );
    assert_eq!(st, 200);
    let sw_id = planned["id"].as_str().unwrap();
    let q = format!("?id={sw_id}");
    let brief = planned["board"]["briefs"][0].clone();
    let task_id = brief["id"].as_str().unwrap();
    let owner = brief["owner"].as_str().unwrap();
    let verifier = brief["verifier"].as_str().unwrap();

    assert_eq!(
        api(port, "POST", &format!("/api/swarm/default/event{q}"), Some(json!({"type":"claim","task_id":task_id,"member":owner}))).0,
        200
    );
    assert_eq!(
        api(port, "POST", &format!("/api/swarm/default/event{q}"), Some(json!({"type":"submit_for_verification","task_id":task_id,"verifier":verifier}))).0,
        200
    );
    // Verify WITHOUT proof fails closed (400)!
    let (bad_st, _) = api(
        port,
        "POST",
        &format!("/api/swarm/default/event{q}"),
        Some(json!({"type":"verify","task_id":task_id,"verifier":verifier,"passed":true})),
    );
    assert_eq!(bad_st, 400);
    // Verify WITH proof succeeds (200)!
    let (ok_st, _) = api(
        port,
        "POST",
        &format!("/api/swarm/default/event{q}"),
        Some(json!({"type":"verify_with_proof","task_id":task_id,"verifier":verifier,"passed":true,"proof":["luau_check"]})),
    );
    assert_eq!(ok_st, 200);

    // Playbook lifecycle graduation: prototype -> studio_verified -> production_kit (requires adoption or proof_checks)
    let (st, _) = api(
        port,
        "POST",
        "/api/playbooks/publish",
        Some(json!({
            "id": "starfall-dash",
            "title": "Starfall Dash",
            "category": "Movement",
            "summary": "Verified dash system",
            "lifecycle_stage": "prototype",
            "build_pattern": "invent",
            "verified": true
        })),
    );
    assert_eq!(st, 200);
    let (st_fail, _) = api(
        port,
        "POST",
        "/api/playbooks/graduate",
        Some(json!({ "id": "starfall-dash", "lifecycle_stage": "production_kit" })),
    );
    assert_eq!(st_fail, 400);
    let (st_ok, grad) = api(
        port,
        "POST",
        "/api/playbooks/graduate",
        Some(json!({ "id": "starfall-dash", "lifecycle_stage": "production_kit", "proof_checks": ["playtest", "luau_check"] })),
    );
    assert_eq!(st_ok, 200);
    assert_eq!(grad["playbook"]["lifecycle_stage"], "production_kit");

    let _ = std::fs::remove_dir_all(&data_dir);
}
