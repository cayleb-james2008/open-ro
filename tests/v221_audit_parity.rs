//! Acceptance tests for Open-Ro vs Antigravity gap-audit fixes (PR-1..PR-5):
//! 1. Multimodal Visual Critic unlocked for non-Antigravity providers (OpenCode Go)
//!    with both `build/reports/*.png` AND `.openro/visual_refs/ui/*.png` attached as `image_url`,
//!    plus fail-closed behavior when vision returns `None` (no 8/10 rubber-stamp).
//! 2. `pure_2d: true` E2E proof via live mock Studio MCP (returns Ok with `mode: "pure_2d"`,
//!    skips 3D world audit, emits `critic_bounces` on UI defects, auto-ticks `goal_loops`).
//! 3. Autonomous multi-round visual polish loop in `Agent::run_ask_with_options`
//!    (bounces `done: true` at score 5/10 -> agent edits & re-verifies -> passes at 9/10).
//! 4. `ensure_agent_hooks` wires `project_playtest`, `visual_critique`, and `e2e_prove_game`;
//!    `studio_should_be_required` honors `OPENRO_REQUIRE_STUDIO` / `OPENRO_NO_STUDIO`.

use openro_rs::agent::{Agent, AskOptions};
use openro_rs::e2e_prove::run_e2e_prove;
use openro_rs::mcp::McpClient;
use openro_rs::model::ModelClient;
use openro_rs::place::{LocalPlace, PlaceBackend};
use openro_rs::png_io::encode_rgba;
use openro_rs::projects::ProjectRef;
use openro_rs::server::{ensure_agent_hooks, Shared};
use openro_rs::teamwork::{
    evaluate_visual_critique_outcome, run_visual_self_critique, studio_should_be_required,
};
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::TcpListener;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

fn temp_dir(label: &str) -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| std::env::temp_dir())
        .join("v221-audit-parity");
    let dir = base.join(format!("{label}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn make_rich_png(w: u32, h: u32) -> Vec<u8> {
    let mut px = Vec::with_capacity((w * h) as usize);
    for y in 0..h {
        for x in 0..w {
            let r = ((x * 255) / w.max(1)) as u8;
            let g = ((y * 255) / h.max(1)) as u8;
            let b = (((x + y) * 127) / (w + h).max(1)) as u8;
            px.push([r, g, b, 255]);
        }
    }
    encode_rgba(w, h, &px)
}

fn spawn_mock_openai_server(
    replies: Vec<String>,
) -> (String, Arc<Mutex<Vec<Value>>>, std::thread::JoinHandle<()>) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let captured = Arc::new(Mutex::new(Vec::new()));
    let cap_clone = Arc::clone(&captured);
    let handle = std::thread::spawn(move || {
        for reply in replies {
            let Ok((mut stream, _)) = listener.accept() else {
                break;
            };
            let mut reader = BufReader::new(stream.try_clone().unwrap());
            let mut content_len = 0usize;
            loop {
                let mut line = String::new();
                if reader.read_line(&mut line).unwrap_or(0) == 0 {
                    break;
                }
                let trimmed = line.trim();
                if trimmed.is_empty() {
                    break;
                }
                if let Some((k, v)) = trimmed.split_once(':') {
                    if k.eq_ignore_ascii_case("content-length") {
                        content_len = v.trim().parse().unwrap_or(0);
                    }
                }
            }
            let mut body = vec![0u8; content_len];
            if content_len > 0 {
                let _ = reader.read_exact(&mut body);
            }
            if let Ok(val) = serde_json::from_slice::<Value>(&body) {
                cap_clone.lock().unwrap().push(val);
            }
            let resp_body = json!({
                "choices": [{
                    "message": { "role": "assistant", "content": reply }
                }]
            })
            .to_string();
            let http = format!(
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                resp_body.len(),
                resp_body
            );
            let _ = stream.write_all(http.as_bytes());
        }
    });
    (format!("http://127.0.0.1:{port}/v1"), captured, handle)
}

#[test]
fn multimodal_visual_critic_attaches_live_and_ref_images_and_fails_closed_on_none() {
    // 1. Fail-closed check when vision_json is None (never rubber-stamp 8/10).
    let (passed_none, score_none, vis_ok_none, all_none, blk_none) =
        evaluate_visual_critique_outcome(&[], None);
    assert!(!passed_none, "vision_json=None must fail closed");
    assert_eq!(score_none, 0);
    assert!(!vis_ok_none);
    assert!(!all_none.is_empty() && !blk_none.is_empty());

    // 2. Non-Antigravity OpenAI/OpenCode-Go vision route sends BOTH live capture AND visual ref.
    let dir = temp_dir("vision-refs");
    let reports = dir.join("build/reports");
    let ui_refs = dir.join(".openro/visual_refs/ui");
    std::fs::create_dir_all(&reports).unwrap();
    std::fs::create_dir_all(&ui_refs).unwrap();

    let shot_png = reports.join("studio-device-desktop_1920x1080.png");
    let ref_png = ui_refs.join("target-hud-ref.png");
    std::fs::write(&shot_png, make_rich_png(64, 64)).unwrap();
    std::fs::write(&ref_png, make_rich_png(64, 64)).unwrap();

    let critic_reply = json!({
        "passed": true,
        "score_10": 9,
        "craft_score": 90,
        "fail_codes": [],
        "defects": [],
        "hud_notes": "Crisp obsidian-glass layout matches reference"
    })
    .to_string();
    let (base_url, captured, _jh) = spawn_mock_openai_server(vec![critic_reply]);

    let data_dir = dir.join("openro-data");
    std::fs::create_dir_all(&data_dir).unwrap();
    let shared = Arc::new(Shared::with_data_dir(None, "VisionTest".into(), data_dir));
    {
        let mut cfg = shared.config.lock().unwrap();
        cfg.base_url = Some(base_url.clone());
        cfg.model_id = Some("hy4-flash".to_string());
        cfg.api_key = Some("test-opencode-go-key".to_string());
    }

    let res = run_visual_self_critique(
        &shared,
        &dir,
        &json!({ "vision": true }),
    )
    .expect("run_visual_self_critique succeeds");

    assert_eq!(res["passed"], json!(true), "res={res}");
    assert_eq!(res["score_10"], json!(9), "res={res}");
    assert_eq!(res["vision_passed"], json!(true), "res={res}");

    let reqs = captured.lock().unwrap();
    assert_eq!(reqs.len(), 1, "expected 1 multimodal request to non-AGY endpoint");
    let parts = reqs[0]
        .pointer("/messages/0/content")
        .and_then(Value::as_array)
        .expect("multipart content array");
    let image_parts: Vec<&Value> = parts
        .iter()
        .filter(|p| p.get("type").and_then(Value::as_str) == Some("image_url"))
        .collect();
    assert_eq!(
        image_parts.len(),
        2,
        "must attach BOTH live screenshot AND .openro/visual_refs/ui/ ref image: {parts:?}"
    );

    let _ = std::fs::remove_dir_all(&dir);
}

#[cfg(unix)]
#[test]
fn pure_2d_e2e_prove_runs_ui_proof_skips_3d_world_and_emits_bounces() {
    use std::os::unix::fs::PermissionsExt;

    let dir = temp_dir("pure2d-e2e");
    std::fs::create_dir_all(dir.join("build/reports")).unwrap();
    std::fs::write(dir.join("openro.project.json"), r#"{"name":"ACL","pure_2d":true}"#).unwrap();
    let shot_path = dir.join("build/reports/lobby.png");
    std::fs::write(&shot_path, make_rich_png(128, 128)).unwrap();

    // Mock Studio MCP that fails loudly if 3D world craft Luau is ever invoked!
    let bridge = dir.join("mock-pure2d-mcp.py");
    std::fs::write(
        &bridge,
        r#"#!/usr/bin/env python3
import json, sys

for line in sys.stdin:
    msg = json.loads(line)
    mid = msg.get("id")
    m = msg.get("method", "")
    if m == "initialize":
        print(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"protocolVersion":"2024-11-05","capabilities":{},"serverInfo":{"name":"pure2d","version":"1"}}}), flush=True)
    elif m == "tools/list":
        tools = [
            {"name": "list_roblox_studios"},
            {"name": "get_studio_state"},
            {"name": "start_stop_play"},
            {"name": "execute_luau"},
            {"name": "get_console_output"},
            {"name": "screen_capture"},
        ]
        print(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"tools": tools}}), flush=True)
    elif m == "tools/call":
        p = msg.get("params", {})
        name = p.get("name", "")
        args = p.get("arguments", {})
        if name == "list_roblox_studios":
            text = json.dumps({"studios": [{"studio_id": "s1", "name": "ACL", "place_open": True}]})
        elif name == "get_studio_state":
            text = json.dumps({"active_datamodel": "Edit", "is_playing": False, "place_open": True})
        elif name == "start_stop_play":
            text = json.dumps({"ok": True})
        elif name == "execute_luau":
            code = args.get("code", "") or args.get("script", "")
            if "architectural_landmarks" in code or "lollipop_trees" in code:
                text = "ERROR: 3D world audit must NOT run on pure_2d project"
            elif "ui_images_bound" in code or "opaque_black_empty_boxes" in code:
                # Plant a UI defect (`bare_buttons: 4`) so we verify critic_bounces -> artisan.
                text = "OPENRO_V011:" + json.dumps({
                    "ok": True,
                    "screen_guis": ["MainHud"],
                    "ui_images_bound": 6,
                    "slice_chrome_active": 4,
                    "opaque_parent_violations": 0,
                    "image_backed_buttons": 2,
                    "bare_buttons": 4,
                    "blank_buttons": 0,
                    "opaque_black_empty_boxes": 2,
                    "coregui_playerlist_enabled": False,
                    "coregui_playerlist_overlaps": 0,
                    "low_contrast_texts": 0,
                    "text_truncated": 0,
                    "modal_hud_collisions": 0,
                    "empty_viewports": 0,
                    "edge_overflows": 0,
                    "billboard_pixel_bloats": 0,
                    "modal_highlight_bleeds": 0,
                    "panel_candidates": 8,
                    "panel_covered": 6,
                })
            else:
                text = "OPENRO_V011:" + json.dumps({
                    "ok": True,
                    "mode": "pure_2d",
                    "screen_guis": ["MainHud"],
                    "visible_gui_nodes": 18,
                    "interactive_buttons": 6,
                    "ui_stale_or_empty": False,
                    "console_error_count": 0,
                    "failed_asset_load_count": 0,
                })
        else:
            text = json.dumps({"ok": True})
        print(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"content":[{"type":"text","text":text}]}}), flush=True)
"#,
    )
    .unwrap();
    std::fs::set_permissions(&bridge, std::fs::Permissions::from_mode(0o755)).unwrap();

    let client = McpClient::spawn(&format!("python3 {}", bridge.display())).unwrap();
    let agent = Agent::with_backend(
        ModelClient::new("http://127.0.0.1:9/v1".into(), String::new(), Some("test".into())),
        Some(PlaceBackend::Mcp(client)),
    );
    let shared = Arc::new(Shared::new(Some(agent), "ACL".into()));
    let project = ProjectRef {
        id: "acl".to_string(),
        dir: dir.clone(),
    };

    let report = run_e2e_prove(
        &shared,
        &project,
        &json!({
            "settle_ms": 0,
            "vision": false,
            "screenshot_paths": ["build/reports/lobby.png"]
        }),
    )
    .expect("pure_2d e2e_prove must return 200 Ok, not 422");

    assert_eq!(report["mode"], json!("pure_2d"), "report={report}");
    assert_eq!(report["world_craft"]["skipped"], json!(true), "3D world audit must be skipped");
    assert_eq!(report["passed"], json!(false), "planted UI defects must fail proof");
    let bounces = report["critic_bounces"].as_array().expect("critic_bounces array");
    assert!(
        bounces.iter().any(|b| b["department"] == json!("artisan")),
        "UI defects must bounce to artisan: {bounces:?}"
    );
    assert!(dir.join("build/reports/e2e-prove-latest.json").is_file());
    assert!(dir.join("build/reports/e2e-prove-latest.html").is_file());

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn agent_autonomous_visual_polish_loop_bounces_defect_and_passes_round_two() {
    let dir = temp_dir("polish-loop");
    std::fs::create_dir_all(dir.join("src/ui")).unwrap();
    std::fs::write(dir.join("default.project.json"), r#"{"name":"ACL"}"#).unwrap();
    std::fs::write(dir.join("openro.project.json"), r#"{"name":"ACL","pure_2d":true}"#).unwrap();

    // Scripted LLM:
    // Step 1: Write initial HUD + attempt done:true -> visual polish round 1 bounces at 5/10!
    // Step 2: Fix HUD after receiving defect feedback + done:true -> visual polish round 2 passes at 9/10!
    let step1 = json!({
        "steps": [
            {
                "tool": "project_write_file",
                "args": {
                    "path": "src/ui/Hud.client.luau",
                    "content": "--!strict\nlocal g = Instance.new(\"ScreenGui\")\nreturn g\n"
                }
            }
        ],
        "done": true,
        "summary": "Added HUD."
    })
    .to_string();
    let step2 = json!({
        "steps": [
            {
                "tool": "project_write_file",
                "args": {
                    "path": "src/ui/Hud.client.luau",
                    "content": "--!strict\nlocal g = Instance.new(\"ScreenGui\")\ng.IgnoreGuiInset = false\nreturn g\n"
                }
            }
        ],
        "done": true,
        "summary": "Fixed mobile HUD safe area and re-verified visual layout."
    })
    .to_string();

    let (base_url, captured, _jh) = spawn_mock_openai_server(vec![step1, step2]);
    let mut agent = Agent::with_local_place(
        ModelClient::new(base_url, "test-key".into(), Some("test-model".into())),
        LocalPlace::in_memory("ACL".into()),
    );
    agent.set_project(Some(dir.clone()), Some("acl".into()));

    let playtest_calls = Arc::new(AtomicUsize::new(0));
    let pt_c = Arc::clone(&playtest_calls);
    agent.hooks.project_playtest = Some(Arc::new(move |_| {
        pt_c.fetch_add(1, Ordering::SeqCst);
        Ok(json!({ "passed": true, "console": { "errors": [] } }))
    }));

    let critique_calls = Arc::new(AtomicUsize::new(0));
    let vc_c = Arc::clone(&critique_calls);
    agent.hooks.visual_critique = Some(Arc::new(move |_| {
        let n = vc_c.fetch_add(1, Ordering::SeqCst) + 1;
        if n == 1 {
            Ok(json!({
                "ok": true,
                "passed": false,
                "score_10": 5,
                "blocking_defects": ["HUD button collides with 844x390 mobile safe area"],
                "defects": ["HUD button collides with 844x390 mobile safe area"],
                "inspected_images": ["build/reports/mobile-844x390.png"]
            }))
        } else {
            Ok(json!({
                "ok": true,
                "passed": true,
                "score_10": 9,
                "blocking_defects": [],
                "defects": [],
                "inspected_images": ["build/reports/mobile-844x390.png"]
            }))
        }
    }));

    let outcome = agent
        .run_ask_with_options("polish-chat", "Polish the HUD", AskOptions::default())
        .expect("autonomous polish loop should recover and finish cleanly on round 2");

    assert!(!outcome.refused);
    assert_eq!(critique_calls.load(Ordering::SeqCst), 2, "must run 2 visual critique rounds");
    assert_eq!(playtest_calls.load(Ordering::SeqCst), 2, "must re-run playtest after round-2 edit");
    let reqs = captured.lock().unwrap();
    assert_eq!(reqs.len(), 2, "LLM must receive bounced defect feedback and take round 2");
    let round2_msgs = reqs[1]["messages"].to_string();
    assert!(
        round2_msgs.contains("HUD button collides with 844x390 mobile safe area"),
        "bounced defect message must reach LLM: {round2_msgs}"
    );
    assert!(dir.join(".openro/goals.json").is_file(), "goal_loops should auto-record verification tick");

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn ensure_agent_hooks_wires_verification_hooks_and_studio_requirement_respects_flags() {
    let dir = temp_dir("hooks-check");
    let shared = Arc::new(Shared::with_data_dir(None, "HooksTest".into(), dir.clone()));
    let mut agent = Agent::new(
        ModelClient::new("http://127.0.0.1:9/v1".into(), String::new(), Some("test".into())),
        None,
    );
    ensure_agent_hooks(&shared, &mut agent);
    assert!(agent.hooks.project_playtest.is_some(), "project_playtest hook must be wired");
    assert!(agent.hooks.visual_critique.is_some(), "visual_critique hook must be wired");
    assert!(agent.hooks.e2e_prove_game.is_some(), "e2e_prove_game hook must be wired");

    let prev_no = std::env::var_os("OPENRO_NO_STUDIO");
    let prev_req = std::env::var_os("OPENRO_REQUIRE_STUDIO");
    std::env::set_var("OPENRO_NO_STUDIO", "1");
    std::env::remove_var("OPENRO_REQUIRE_STUDIO");
    assert!(!studio_should_be_required(&shared));
    std::env::remove_var("OPENRO_NO_STUDIO");
    std::env::set_var("OPENRO_REQUIRE_STUDIO", "1");
    assert!(studio_should_be_required(&shared));
    match prev_no {
        Some(v) => std::env::set_var("OPENRO_NO_STUDIO", v),
        None => std::env::remove_var("OPENRO_NO_STUDIO"),
    }
    match prev_req {
        Some(v) => std::env::set_var("OPENRO_REQUIRE_STUDIO", v),
        None => std::env::remove_var("OPENRO_REQUIRE_STUDIO"),
    }
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn art_workflow_and_content_safety_http_routes_work_directly() {
    let dir = temp_dir("art-http");
    std::fs::create_dir_all(dir.join("art")).unwrap();
    std::fs::write(dir.join("art/clean_sprite.png"), make_rich_png(32, 32)).unwrap();

    let store = openro_rs::secrets::SecretStore::for_data_dir(&dir);
    let resolver = |_: &str| Some(dir.clone());
    let ctx = openro_rs::opencloud::Ctx {
        data_dir: &dir,
        store,
        resolve: &resolver,
        active_project: Some(dir.clone()),
    };

    // 1. POST /api/art/workflow -> list works over HTTP.
    let wf_reply = openro_rs::opencloud::route(
        &ctx,
        "POST",
        "/api/art/workflow",
        "",
        &json!({ "action": "list" }),
    )
    .expect("route matched");
    match wf_reply {
        openro_rs::opencloud::Reply::Json(code, val) => {
            assert_eq!(code, 200, "val={val}");
            assert_eq!(val["ok"], json!(true));
        }
        _ => panic!("expected json"),
    }

    // 2. POST /api/art/content-safety -> deterministic pixel-art scan works over HTTP.
    let cs_reply = openro_rs::opencloud::route(
        &ctx,
        "POST",
        "/api/art/content-safety",
        "",
        &json!({ "path": "art/clean_sprite.png" }),
    )
    .expect("route matched");
    match cs_reply {
        openro_rs::opencloud::Reply::Json(code, val) => {
            assert_eq!(code, 200, "val={val}");
            assert_eq!(val["ok"], json!(true));
            assert!(val.get("pixel_art_scan").is_some(), "val={val}");
        }
        _ => panic!("expected json"),
    }

    // 3. POST /api/art/content-safety with text scan.
    let txt_reply = openro_rs::opencloud::route(
        &ctx,
        "POST",
        "/api/art/content-safety",
        "",
        &json!({ "text": "Crimson Blade Hero" }),
    )
    .expect("route matched");
    match txt_reply {
        openro_rs::opencloud::Reply::Json(code, val) => {
            assert_eq!(code, 200);
            assert_eq!(val["ok"], json!(true));
        }
        _ => panic!("expected json"),
    }

    let _ = std::fs::remove_dir_all(&dir);
}
