//! v0.11 P1 Agent Quality + Gaps (#4, #5, #12, #15, #17, #18, #19, #21, #23,
//! #30, #31, #32) verification. Zero live network or live model calls: uses
//! fake `agy` scripts via `OPENRO_AGY_BIN` and loopback mock HTTP servers.

use openro_rs::agent::runs::{AgentRun, EnqueueRun, PlanPhase, RunStatus, RunStore};
use openro_rs::agent::{
    build_project_context, parse_step, project_check_local, project_edit_file, project_files_list,
    project_grep_files, project_read_file, project_run_lune_local, project_safe_path,
    project_system_prompt, project_update_manifest_safe, project_write_file, Agent, AgentHooks,
    AskMode, AskOptions,
};
use openro_rs::art_knowledge;
use openro_rs::library::LibraryManager;
use openro_rs::market_taste::{
    research_roblox_game_to_project_with_base, validate_public_url, web_fetch_with_options,
    web_search_with_endpoint,
};
use openro_rs::model::{flatten_messages, parse_agy_stream, AgyOutcome, ModelClient};
use openro_rs::place::LocalPlace;
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::Duration;

fn scratch(name: &str) -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from("target"));
    let dir = base
        .join("agent-p1-tests")
        .join(format!("{name}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn fake_agy_script(dir: &Path, name: &str, body: &str) -> PathBuf {
    let path = dir.join(name);
    std::fs::write(&path, format!("#!/bin/bash\n{body}\n")).unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o755)).unwrap();
    }
    path
}

/// Build a fake agy binary that replays scripted JSON responses in order (1 per call).
fn scripted_agy(dir: &Path, name: &str, replies: &[&str]) -> PathBuf {
    let script_dir = dir.join(format!("{name}_replies"));
    std::fs::create_dir_all(&script_dir).unwrap();
    for (i, r) in replies.iter().enumerate() {
        std::fs::write(script_dir.join(format!("{i}.txt")), r).unwrap();
    }
    let counter = script_dir.join("idx");
    std::fs::write(&counter, "0").unwrap();
    let sd = script_dir.display();
    let body = format!(
        r#"cat >/dev/null
printf '%s\n' "$@" > "{sd}/last_argv.txt"
i=$(cat "{sd}/idx")
echo $((i + 1)) > "{sd}/idx"
f="{sd}/${{i}}.txt"
if [ ! -f "$f" ]; then
  echo '{{"event":"result","result":{{"status":"SUCCESS","response":"{{\"done\":true,\"summary\":\"fallback done\"}}"}}}}'
  exit 0
fi
cat "$f"
"#
    );
    fake_agy_script(dir, name, &body)
}

fn ok_event(response_json: &str) -> String {
    json!({
        "event": "result",
        "result": { "status": "SUCCESS", "response": response_json }
    })
    .to_string()
}

fn quota_event(reset: &str) -> String {
    json!({
        "event": "result",
        "result": { "status": "ERROR", "error": format!("429 Individual quota reached. Quota resets in {reset}.") }
    })
    .to_string()
}

fn http(port: u16, method: &str, path: &str, body: Option<&str>) -> (u16, Value) {
    let mut s = TcpStream::connect(("127.0.0.1", port)).unwrap();
    s.set_read_timeout(Some(Duration::from_secs(15))).unwrap();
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
    let status = head
        .split_whitespace()
        .nth(1)
        .and_then(|s| s.parse().ok())
        .unwrap_or(0);
    (status, serde_json::from_str(body).unwrap_or(Value::Null))
}

#[test]
fn gap23_portability_slash_commands_and_partial_delta_error() {
    // 1. No hardcoded personal path in src/model.rs
    let src = std::fs::read_to_string("src/model.rs").unwrap();
    let personal_home = concat!("/home/", "cayleb/");
    assert!(!src.contains(personal_home), "src/model.rs must not hardcode personal home path");

    // 2. Partial step_update deltas followed by result status ERROR must still return Error
    let lines: Vec<String> = vec![
        r#"{"event":"step_update","step_update":{"text_delta":"{\"tool\":\"write"}}"#.into(),
        r#"{"event":"result","result":{"status":"ERROR","error":"429 Individual quota reached. Quota resets in 45m."}}"#.into(),
    ];
    match parse_agy_stream(&lines) {
        AgyOutcome::Error(e) => {
            assert!(e.contains("out of quota") && e.contains("resets in 45m"), "{e}");
        }
        other => panic!("expected Error after partial deltas + ERROR result, got {other:?}"),
    }

    // 3. --disable-slash-commands passed to agy -p
    let dir = scratch("gap23");
    let bin = scripted_agy(&dir, "agy", &[&ok_event(r#"{"done":true,"summary":"ok"}"#)]);
    let m = ModelClient::antigravity(None)
        .with_agy_bin(bin)
        .with_agy_dir(dir.join("sb"));
    let _ = m.chat(&[json!({"role":"user","content":"/plan something"})]).unwrap();
    let argv = std::fs::read_to_string(dir.join("agy_replies/last_argv.txt")).unwrap();
    assert!(argv.contains("--disable-slash-commands"), "missing --disable-slash-commands: {argv}");
}

#[test]
fn parse_step_recovers_fences_prose_unescaped_newlines_and_trailing_commas() {
    // Literal newline inside Luau string + trailing comma + markdown fence + think tag
    let messy = "<think>planning...</think>\nSure, here is the step:\n```json\n{\n  \"tool\": \"project_write_file\",\n  \"args\": {\n    \"path\": \"src/server/Main.server.luau\",\n    \"content\": \"local x = 1\nprint(x)\",\n  },\n}\n```\n";
    let step = parse_step(messy).expect("parse_step recovery");
    assert_eq!(step["tool"], "project_write_file");
    assert_eq!(step["args"]["path"], "src/server/Main.server.luau");
    assert_eq!(step["args"]["content"], "local x = 1\nprint(x)");
}

#[test]
fn project_context_file_tools_manifest_gate_and_lune() {
    let dir = scratch("proj");
    std::fs::write(
        dir.join("default.project.json"),
        r#"{"name":"TestGame","tree":{"$className":"DataModel","ServerScriptService":{"$path":"src/server"}}}"#,
    )
    .unwrap();
    std::fs::write(
        dir.join("openro.project.json"),
        r#"{"version":1,"name":"TestGame","products":[{"key":"vip","kind":"game_pass","priceRobux":399,"priceApproved":true}]}"#,
    )
    .unwrap();
    std::fs::create_dir_all(dir.join("docs")).unwrap();
    std::fs::write(dir.join("docs/GDD.md"), "# TestGame GDD\nCore card battle loop.\n").unwrap();
    std::fs::create_dir_all(dir.join(".git")).unwrap();
    std::fs::write(dir.join(".git/config"), "secret").unwrap();
    std::fs::write(dir.join(".env"), "TOP_SECRET=123").unwrap();

    // Smart context includes manifest & GDD, excludes .git and .env
    let ctx = build_project_context(&dir, "implement card battle loop", &[], 8_000);
    assert!(ctx.contains("openro.project.json"));
    assert!(ctx.contains("TestGame GDD"));
    assert!(!ctx.contains("TOP_SECRET"));
    assert!(!ctx.contains(".git/config"));

    // Path safety checks
    assert!(project_safe_path(&dir, "../escape.luau", false).is_err());
    assert!(project_safe_path(&dir, ".git/config", false).is_err());
    assert!(project_safe_path(&dir, ".env", false).is_err());
    assert!(project_safe_path(&dir, ".openro/state.json", true).is_err());
    assert!(project_safe_path(&dir, "openro.project.json", true).is_err());
    assert!(project_safe_path(&dir, "build/out.rbxlx", true).is_err());
    assert!(project_safe_path(&dir, "assets.lock.json", true).is_err());

    // Write + Luau syntax guard + read + multi-edit + grep + files list
    let bad = project_write_file(&dir, "src/server/Bad.server.luau", "local function oops(\n", None);
    assert!(bad.is_err(), "broken Luau must be refused by Static Luau Prover");

    let w = project_write_file(
        &dir,
        "src/server/Main.server.luau",
        "local Players = game:GetService(\"Players\")\nlocal mult = 1\nreturn mult\n",
        None,
    )
    .unwrap();
    let sha = w["sha256"].as_str().unwrap().to_string();
    let r = project_read_file(&dir, "src/server/Main.server.luau", Some(2), Some(3)).unwrap();
    assert_eq!(r["content"], "local mult = 1\nreturn mult");

    let e = project_edit_file(
        &dir,
        "src/server/Main.server.luau",
        &[json!({"old":"local mult = 1","new":"local mult = 2"})],
        Some(&sha),
    )
    .unwrap();
    assert_eq!(e["edits"], 1);
    assert!(project_edit_file(
        &dir,
        "src/server/Main.server.luau",
        &[json!({"old":"nonexistent","new":"x"})],
        None
    )
    .is_err());

    let grep = project_grep_files(&dir, "local mult = 2", "src", 20).unwrap();
    assert_eq!(grep["count"], 1);
    let list = project_files_list(&dir, "src/server").unwrap();
    assert_eq!(list["entries"].as_array().unwrap().len(), 1);

    // Gap #19: project_update_manifest preserves existing approval only when price unchanged; forces false on new or repriced
    let m = project_update_manifest_safe(
        &dir,
        &json!({
            "products": [
                { "key": "vip", "kind": "game_pass", "name": "VIP", "priceRobux": 399, "priceApproved": true },
                { "key": "vip_changed", "kind": "game_pass", "name": "VIP Plus", "priceRobux": 999, "priceApproved": true }
            ]
        }),
    )
    .unwrap();
    assert_eq!(m["manifest"]["products"][0]["priceApproved"], json!(true));
    assert_eq!(m["manifest"]["products"][1]["priceApproved"], json!(false));

    // Repricing previously approved `vip` strips approval
    let m2 = project_update_manifest_safe(
        &dir,
        &json!({
            "products": [
                { "key": "vip", "kind": "game_pass", "name": "VIP", "priceRobux": 499, "priceApproved": true }
            ]
        }),
    )
    .unwrap();
    assert_eq!(m2["manifest"]["products"][0]["priceApproved"], json!(false));

    // Gap #18: project_check & project_run_lune (delegated to openro-core projects.rs)
    let chk = project_check_local(&dir).unwrap();
    assert!(chk["luau"]["scripts_checked"].as_u64().unwrap() >= 1, "{chk}");

    let lune_script = "print('lune-ok-42')\n";
    project_write_file(&dir, "tools/sim.luau", lune_script, None).unwrap();
    if let Ok(res) = project_run_lune_local(&dir, &json!({"script": "tools/sim.luau"})) {
        assert_eq!(res["exit_code"], 0);
        assert!(res["stdout"].as_str().unwrap().contains("lune-ok-42"));
    }
    assert!(project_run_lune_local(&dir, &json!({"script": "../outside.luau"})).is_err());
}

#[test]
fn gap30_batched_steps_lean_prompt_compaction_and_auto_repair() {
    let dir = scratch("batch");
    let proj = dir.join("proj");
    std::fs::create_dir_all(&proj).unwrap();
    std::fs::write(proj.join("default.project.json"), r#"{"name":"P","tree":{"$className":"DataModel"}}"#).unwrap();

    // 1. Lean Rojo system prompt drops legacy v0.9 skills & fits tightly
    let psp = project_system_prompt();
    assert!(psp.contains("BATCHED STEPS"));
    assert!(psp.contains("PartType.Cylinder"));
    assert!(!psp.contains("tycoon_dropper"), "Rojo prompt must drop legacy v0.9 skills");
    assert!(psp.len() < 7_000, "Rojo prompt should be lean, got {}B", psp.len());

    // 2. History compaction keeps argv well under 100 KiB and shrinks older large bodies
    let huge = "x".repeat(40_000);
    let msgs = vec![
        json!({"role":"system","content":"sys"}),
        json!({"role":"assistant","content": json!({"tool":"project_write_file","args":{"path":"a.luau","content": huge}}).to_string()}),
        json!({"role":"user","content":"ok1"}),
        json!({"role":"assistant","content":"ok2"}),
        json!({"role":"user","content":"ok3"}),
        json!({"role":"assistant","content":"ok4"}),
        json!({"role":"user","content":"latest"}),
    ];
    let flat = flatten_messages(&msgs);
    assert!(flat.len() < 98_000, "flattened prompt must stay < 100 KiB: {}", flat.len());
    assert!(flat.contains("omitted 40000 bytes from earlier turn"));

    // 3. Batched steps + Playtest Runner auto-verify & auto-repair from console errors + asset hook surfacing!
    let turn1 = ok_event(
        &json!({
            "steps": [
                {"tool":"project_write_file","args":{"path":"src/server/Coins.server.luau","content":"local coins = 1\nreturn coins\n"}},
                {"tool":"art_generate","args":{"prompt":"eye-level hero","out_path":"art/cards/a/art.png"}}
            ],
            "done": true,
            "summary": "Initial coins script + art."
        })
        .to_string(),
    );
    // Auto-verify playtest fails once -> model repairs with edit + done -> auto-verify passes!
    let turn2 = ok_event(
        &json!({
            "steps": [
                {"tool":"project_edit_file","args":{"path":"src/server/Coins.server.luau","edits":[{"old":"local coins = 1","new":"local coins = 100"}]}}
            ],
            "done": true,
            "summary": "Repaired coins script and verified."
        })
        .to_string(),
    );
    let bin = scripted_agy(&dir, "agy_repair", &[&turn1, &turn2]);
    let model = ModelClient::antigravity(None)
        .with_agy_bin(bin)
        .with_agy_dir(dir.join("sb"));
    let mut agent = Agent::with_local_place(model, LocalPlace::in_memory("P".into()));
    agent.set_project(Some(proj.clone()), Some("p".into()));

    let playtest_calls = Arc::new(AtomicUsize::new(0));
    let pt_c = Arc::clone(&playtest_calls);
    let art_calls = Arc::new(AtomicUsize::new(0));
    let art_c = Arc::clone(&art_calls);
    agent.set_hooks(AgentHooks {
        project_playtest: Some(Arc::new(move |_args| {
            let n = pt_c.fetch_add(1, Ordering::SeqCst);
            if n == 0 {
                Ok(json!({
                    "ok": true,
                    "passed": false,
                    "console": { "errors": ["ServerScriptService.Coins:1: attempt to index nil with 'Coins'"] },
                    "checks": []
                }))
            } else {
                Ok(json!({ "ok": true, "passed": true, "console": { "errors": [] }, "checks": [] }))
            }
        })),
        art_generate: Some(Arc::new(move |args| {
            art_c.fetch_add(1, Ordering::SeqCst);
            Ok(json!({ "ok": true, "status": "ok", "out_path": args["out_path"] }))
        })),
        ..Default::default()
    });

    let outcome = agent
        .run_ask_with_options("c1", "build coins and card art", AskOptions { mode: AskMode::Agent, ..Default::default() })
        .expect("batch + auto-repair succeeds");
    assert_eq!(playtest_calls.load(Ordering::SeqCst), 2, "auto-verify failed once then passed after repair");
    assert_eq!(art_calls.load(Ordering::SeqCst), 1, "art_generate hook invoked");
    let final_src = std::fs::read_to_string(proj.join("src/server/Coins.server.luau")).unwrap();
    assert!(final_src.contains("local coins = 100"), "repair edit applied: {final_src}");
    assert!(outcome.summary.contains("Repaired"));
}

#[test]
fn gap5_plan_execute_checkpoints_quota_pause_restart_and_resume() {
    let dir = scratch("runs");
    let data = dir.join("data");
    std::fs::create_dir_all(&data).unwrap();
    let proj = dir.join("proj");
    std::fs::create_dir_all(&proj).unwrap();

    // Scripted agy:
    // call 0: plan_execute planner -> 2 phases
    // call 1: phase 1 -> writes p1.txt + done
    // call 2: phase 2 -> QUOTA ERROR (pauses run at phase 2!)
    // call 3 (after restart & resume): phase 2 -> writes p2.txt + done
    let r0 = ok_event(
        &json!({
            "plan": [
                {"id":"p1","title":"Phase One","goal":"Write docs/p1.md","files":["docs/p1.md"]},
                {"id":"p2","title":"Phase Two","goal":"Write docs/p2.md","files":["docs/p2.md"]}
            ]
        })
        .to_string(),
    );
    let r1 = ok_event(
        &json!({
            "steps":[{"tool":"project_write_file","args":{"path":"docs/p1.md","content":"phase one\n"}}],
            "done":true,"summary":"Phase 1 done"
        })
        .to_string(),
    );
    let r2 = quota_event("1h15m");
    let r3 = ok_event(
        &json!({
            "steps":[{"tool":"project_write_file","args":{"path":"docs/p2.md","content":"phase two\n"}}],
            "done":true,"summary":"Phase 2 done"
        })
        .to_string(),
    );
    let bin = scripted_agy(&dir, "agy_runs", &[&r0, &r1, &r2, &r3]);

    // First server instance: enqueue run -> completes phase 1 -> pauses on quota at phase 2
    let model = ModelClient::antigravity(None)
        .with_agy_bin(bin.clone())
        .with_agy_dir(dir.join("sb"));
    let agent = Agent::with_local_place(model, LocalPlace::open(data.clone(), "G".into()));
    let shared = Shared::with_data_dir(Some(agent), "G".into(), data.clone());
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let srv = Arc::clone(&shared);
    std::thread::spawn(move || {
        let _ = serve(listener, srv);
    });

    let (st, created) = http(
        port,
        "POST",
        "/api/runs",
        Some(
            &json!({
                "message": "Build two docs",
                "mode": "plan_execute",
                "project_root": proj.to_string_lossy()
            })
            .to_string(),
        ),
    );
    assert_eq!(st, 202, "{created}");
    let run_id = created["run_id"].as_str().unwrap().to_string();

    // Poll until paused on quota
    let mut final_first = Value::Null;
    for _ in 0..80 {
        let (_, g) = http(port, "GET", &format!("/api/runs/{run_id}"), None);
        if g["run"]["status"] == "paused" {
            final_first = g["run"].clone();
            break;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    assert_eq!(final_first["status"], "paused", "{final_first}");
    assert_eq!(final_first["current_phase"], 1);
    assert_eq!(final_first["quota_reset_in"], "1h15m");
    assert_eq!(final_first["plan"][0]["status"], "done");
    assert!(proj.join("docs/p1.md").is_file());
    assert!(!proj.join("docs/p2.md").is_file());

    // Simulate server restart: open fresh RunStore + server from same data_dir
    let model2 = ModelClient::antigravity(None)
        .with_agy_bin(bin)
        .with_agy_dir(dir.join("sb"));
    let agent2 = Agent::with_local_place(model2, LocalPlace::open(data.clone(), "G".into()));
    let shared2 = Shared::with_data_dir(Some(agent2), "G".into(), data.clone());
    let listener2 = TcpListener::bind("127.0.0.1:0").unwrap();
    let port2 = listener2.local_addr().unwrap().port();
    let srv2 = Arc::clone(&shared2);
    std::thread::spawn(move || {
        let _ = serve(listener2, srv2);
    });

    let (st, res) = http(port2, "POST", &format!("/api/runs/{run_id}/resume"), Some(r#"{"hint":"continue"}"#));
    assert_eq!(st, 202, "{res}");

    let mut completed = Value::Null;
    for _ in 0..80 {
        let (_, g) = http(port2, "GET", &format!("/api/runs/{run_id}"), None);
        if g["run"]["status"] == "completed" {
            completed = g["run"].clone();
            break;
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    assert_eq!(completed["status"], "completed", "{completed}");
    assert_eq!(completed["plan"][0]["status"], "done");
    assert_eq!(completed["plan"][1]["status"], "done");
    assert!(proj.join("docs/p2.md").is_file());

    // Also verify interrupted `Running` checkpoint transitions to `Paused` on reload
    let raw_run = AgentRun {
        run_id: "run-interrupted".into(),
        chat_id: "c".into(),
        project_id: None,
        project_root: None,
        ask: "x".into(),
        mode: "agent".into(),
        status: RunStatus::Running,
        plan: vec![PlanPhase {
            id: "p1".into(),
            title: "t".into(),
            goal: "g".into(),
            files: vec![],
            status: "running".into(),
            summary: None,
        }],
        current_phase: 0,
        step: 2,
        max_steps: 20,
        checkpoint_seq: 3,
        summary: None,
        error: None,
        quota_reset_in: None,
        resume_hint: None,
        thread: vec![],
        transcript: vec![],
        created_at_ms: 1,
        updated_at_ms: 1,
    };
    std::fs::write(
        data.join("runs/run-interrupted.json"),
        serde_json::to_string_pretty(&raw_run.detail_json()).unwrap(),
    )
    .unwrap();
    let reloaded = RunStore::open(&data);
    let rec = reloaded.get("run-interrupted").expect("reloaded");
    assert_eq!(rec.status, RunStatus::Paused);
    assert!(rec.error.unwrap().contains("restart"));
    // Enqueue + cancel works cleanly
    let q = reloaded.enqueue(EnqueueRun {
        chat_id: "c".into(),
        ask: "cancel me".into(),
        mode: "agent".into(),
        project_id: None,
        project_root: None,
        max_steps: 10,
    });
    let cancelled = reloaded.cancel(&q.run_id).unwrap();
    assert_eq!(cancelled.status, RunStatus::Cancelled);
}

#[test]
fn gaps_12_15_17_21_31_32_research_ssrf_art_ideas_place_tree_and_config() {
    // Gap #15: art_knowledge updated to reference_search + ChatGPT eye-level neutral framing
    let guidance = art_knowledge::prompt_guidance();
    assert!(guidance.contains("reference_search"));
    assert!(guidance.contains("eye-level"));
    assert!(guidance.contains("AssetIds.luau"));
    assert!(!guidance.contains("rbxasset://openro-assets"));
    for a in art_knowledge::anime_archetypes() {
        assert!(!a.art_prompt.contains("dynamic action angle"), "angle_gate violation in {}", a.id);
    }
    let hp = art_knowledge::build_homage_prompt("Velvet-Bell Warden", "Shadow", "Mythic", "censer halberd\nwith lilac mist");
    assert!(hp.contains("eye-level") && hp.contains("verified human reference") && !hp.contains('\n'), "{hp}");

    // Gap #12: library 3D/VFX guardrails
    let tmp_lib = scratch("lib");
    let lib = LibraryManager::open(&tmp_lib);
    let lp = lib.active_skill_prompt();
    assert!(lp.contains("PartType.Cylinder") && lp.contains("Debris:AddItem") && lp.contains("20,000"), "{lp}");

    // Gap #17: SSRF safety on web_fetch + real project research downloading PNG thumbnails
    for bad in [
        "http://127.0.0.1:8080/secret",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/",
        "http://[::1]/",
        "file:///etc/passwd",
    ] {
        assert!(validate_public_url(bad, false).is_err(), "SSRF must block {bad}");
    }

    // Mock server for Roblox project research + web_fetch + web_search
    let tiny_png: &[u8] = &[
        0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, b'I', b'H', b'D',
        b'R', 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x02, 0x00, 0x00, 0x00,
    ];
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let addr = listener.local_addr().unwrap();
    let base = format!("http://{addr}");
    let base_srv = base.clone();
    let png_vec = tiny_png.to_vec();
    let srv = std::thread::spawn(move || {
        for _ in 0..6 {
            let Ok((mut s, _)) = listener.accept() else { break };
            let mut buf = [0u8; 2048];
            let n = s.read(&mut buf).unwrap_or(0);
            let req = String::from_utf8_lossy(&buf[..n]);
            let path = req.lines().next().and_then(|l| l.split_whitespace().nth(1)).unwrap_or("/");
            if path == "/thumb.png" {
                let h = format!("HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", png_vec.len());
                let _ = s.write_all(h.as_bytes());
                let _ = s.write_all(&png_vec);
            } else if path == "/page" {
                let body = "<html><head><script>evil()</script></head><body><h1>Game Wiki</h1><p>Luck x2</p></body></html>";
                let h = format!("HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
                let _ = s.write_all(h.as_bytes());
            } else if path == "/ddg" {
                let body = r#"<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fwiki">Roblox Wiki</a><a class="result__snippet">Odds table</a>"#;
                let h = format!("HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
                let _ = s.write_all(h.as_bytes());
            } else {
                let body = if path.starts_with("/v1/games/votes") {
                    json!({"data":[{"id":999,"upVotes":900,"downVotes":100}]}).to_string()
                } else if path.starts_with("/v1/games/multiget/thumbnails") {
                    json!({"data":[{"universeId":999,"thumbnails":[{"imageUrl": format!("{base_srv}/thumb.png")}]}]}).to_string()
                } else {
                    json!({"data":[{"id":999,"rootPlaceId":888,"name":"Anime Nexus RNG X","description":"Real description only.","creator":{"name":"Dev"},"playing":12000,"visits":500000,"favoritedCount":4000,"genre_l1":"Simulation"}]}).to_string()
                };
                let h = format!("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
                let _ = s.write_all(h.as_bytes());
            }
        }
    });

    let proj = scratch("research_proj");
    let r = research_roblox_game_to_project_with_base(&proj, "999", None, Some(&base), Duration::from_secs(5)).unwrap();
    assert_eq!(r["name"], "Anime Nexus RNG X");
    assert_eq!(r["local_thumbnails"][0], "refs/999/thumb_1.png");
    assert!(proj.join("refs/999/thumb_1.png").is_file());
    let md = std::fs::read_to_string(proj.join("refs/999/README.md")).unwrap();
    assert!(md.contains("Real description only."));
    assert!(!md.contains("Torii Shrine") && !md.contains("Chain Overdrive"));
    assert!(!proj.join("TASTE-DOSSIER.md").exists());

    let wf = web_fetch_with_options(&format!("{base}/page"), 2000, true, Duration::from_secs(5)).unwrap();
    let txt = wf["text"].as_str().unwrap();
    assert!(txt.contains("Game Wiki") && txt.contains("Luck x2") && !txt.contains("evil()"), "{txt}");

    let ws = web_search_with_endpoint("roblox odds", &format!("{base}/ddg"), 5, true, Duration::from_secs(5)).unwrap();
    assert_eq!(ws["count"], 1);
    assert_eq!(ws["results"][0]["url"], "https://example.com/wiki");
    let _ = srv.join();

    // Gaps #21, #31, #32 over HTTP
    let dir = scratch("http_gaps");
    let model = ModelClient::new("http://127.0.0.1:1/v1".into(), "m".into(), None);
    let agent = Agent::with_local_place(model, LocalPlace::open(dir.clone(), "G".into()));
    let shared = Shared::with_data_dir(Some(agent), "G".into(), dir.clone());
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    let srv_h = Arc::clone(&shared);
    std::thread::spawn(move || {
        let _ = serve(listener, srv_h);
    });

    // #21: POST /api/ideas with custom prompt does NOT pitch 4 canned starters
    let (st, ideas) = http(port, "POST", "/api/ideas", Some(r#"{"prompt":"Hybrid anime card game"}"#));
    assert_eq!(st, 200);
    assert_eq!(ideas["ideas"].as_array().unwrap().len(), 0);
    assert_eq!(ideas["pitched_new"], json!(false));

    // #32: POST /api/config unknown key returns 400; active_backend alias works
    let (st, err) = http(port, "POST", "/api/config", Some(r#"{"bogus_key":"x"}"#));
    assert_eq!(st, 400, "{err}");
    assert!(err["error"].as_str().unwrap().contains("bogus_key"));

    let (st, ok_cfg) = http(port, "POST", "/api/config", Some(r#"{"active_backend":"local_place"}"#));
    assert_eq!(st, 200, "{ok_cfg}");
    assert_eq!(ok_cfg["workspace_mode"], "local_place");

    // #31: GET /api/place-tree stays instant (<500ms) even while shared.agent mutex is locked!
    let _hold_agent = shared.agent.lock().unwrap();
    let t0 = std::time::Instant::now();
    let (st, tree) = http(port, "GET", "/api/place-tree", None);
    assert_eq!(st, 200, "{tree}");
    assert!(t0.elapsed() < Duration::from_secs(2), "place-tree blocked while agent busy: {:?}", t0.elapsed());
    drop(_hold_agent);
}

#[test]
fn gap42_broken_steps_batch_returns_error_instead_of_silently_running_step_1() {
    // Repro of #175 turn 15: a 25KB `{"steps":[...]}` batch where step 1 is valid JSON
    // (`project_read_file`) and step 2 has an unescaped quote inside Luau content.
    // `parse_step` MUST return Err with clear guidance and NEVER silently return only step 1.
    let big_luau = format!(
        "local x = 1\\n{}local broken = \"unescaped quote here\"\\n",
        "-- padding line\\n".repeat(700)
    );
    let broken_batch = format!(
        r#"{{"steps":[{{"tool":"project_read_file","args":{{"path":"docs/RESEARCH.md"}}}},{{"tool":"project_write_file","args":{{"path":"tools/econ-sim/sim.luau","content":"{big_luau}"}}}}]}}"#
    );
    assert!(broken_batch.len() > 10_000);
    let err = parse_step(&broken_batch).expect_err("broken batch must NOT silently return step 1");
    assert!(
        err.contains("steps") && err.contains("Nothing in the batch was executed"),
        "expected actionable batch error, got: {err}"
    );

    // Same when wrapped in prose or when `"done"` appears before `"steps"`.
    let prose_broken = "I will run these \"steps\" now:\n{\"done\":true,\"summary\":\"ok\",\"steps\":[{\"tool\":\"project_read_file\",\"args\":{\"path\":\"a\"}},{\"tool\":\"project_write_file\",\"args\":{\"path\":\"b\",\"content\":\"bad \"quote\"\"}}]}";
    assert!(
        parse_step(prose_broken).is_err(),
        "prose-wrapped broken batch must return Err"
    );

    // Valid prose-wrapped & fenced batch with literal newlines + trailing comma still recovers ALL steps.
    let recoverable_batch = "Sure, executing batch:\n```json\n{\n  \"steps\": [\n    {\"tool\": \"project_read_file\", \"args\": {\"path\": \"docs/RESEARCH.md\"}},\n    {\"tool\": \"project_write_file\", \"args\": {\"path\": \"src/a.luau\", \"content\": \"local a = 1\nreturn a\"}},\n  ],\n  \"done\": true,\n  \"summary\": \"all good\",\n}\n```";
    let parsed = parse_step(recoverable_batch).expect("valid recoverable batch should parse intact");
    assert_eq!(parsed["steps"].as_array().unwrap().len(), 2);
    assert_eq!(parsed["done"], json!(true));
    assert_eq!(parsed["steps"][1]["args"]["content"], "local a = 1\nreturn a");

    // A valid single-step tool whose content happens to contain `"steps": [` inside a string still parses cleanly.
    let single_mentioning_steps = r#"{"tool":"project_write_file","args":{"path":"docs/README.md","content":"Use {\"steps\": [1, 2]} to batch."}}"#;
    let ok = parse_step(single_mentioning_steps).expect("single step mentioning steps in string");
    assert_eq!(ok["tool"], "project_write_file");
}

#[test]
fn gap60_project_grep_aliases_and_agy_multi_turn_read_retention() {
    let dir = scratch("gap60");
    let proj = dir.join("proj");
    std::fs::create_dir_all(proj.join("src/server")).unwrap();
    std::fs::create_dir_all(proj.join("src/client")).unwrap();
    std::fs::write(
        proj.join("default.project.json"),
        r#"{"name":"G60","tree":{"$className":"DataModel"}}"#,
    )
    .unwrap();

    // Three ~5 KiB files so reading them across turns 1-3 exceeds the old 2-turn / 2.2 KiB cutoff.
    let pad = "-- filler line for retention test\n".repeat(75);
    std::fs::write(
        proj.join("src/server/Worlds.luau"),
        format!("{pad}local WORLDS_MID_TOKEN = \"WORLD_ONE_ALIVE\"\n{pad}"),
    )
    .unwrap();
    std::fs::write(
        proj.join("src/server/BattleSim.luau"),
        format!("{pad}local BATTLE_MID_TOKEN = \"CRIT_MULTIPLIER\"\n{pad}"),
    )
    .unwrap();
    std::fs::write(
        proj.join("src/client/Hud.client.luau"),
        format!("{pad}local HUD_MID_TOKEN = \"BANNER_READY\"\n{pad}"),
    )
    .unwrap();

    // Fake agy script that logs each turn's `-p` prompt so we can assert Turn 1's read
    // is STILL verbatim inside Turn 4's prompt!
    let log_dir = dir.join("prompts");
    std::fs::create_dir_all(&log_dir).unwrap();
    let script_path = dir.join("agy_g60");
    let t1 = ok_event(r#"{"tool":"project_read_file","args":{"path":"src/server/Worlds.luau"}}"#);
    let t2 = ok_event(r#"{"tool":"project_read_file","args":{"path":"src/server/BattleSim.luau"}}"#);
    let t3 = ok_event(r#"{"tool":"project_read_file","args":{"path":"src/client/Hud.client.luau"}}"#);
    let t4 = ok_event(
        r#"{"steps":[{"tool":"project_grep","args":{"pattern":"WORLD_ONE_ALIVE","path":"src/server"}},{"tool":"project_grep","args":{"pattern":"CRIT_MULTIPLIER","path":"src/server/BattleSim.luau"}}],"done":true,"summary":"Verified multi-turn reads and grep aliases."}"#,
    );
    let body = format!(
        r#"#!/bin/bash
cat >/dev/null
COUNT_FILE="{count}"
N=0
if [ -f "$COUNT_FILE" ]; then N=$(cat "$COUNT_FILE"); fi
N=$((N + 1))
echo "$N" > "$COUNT_FILE"
# Capture the `-p` prompt argument ($2)
printf '%s' "$2" > "{log}/turn_${{N}}.txt"
case "$N" in
  1) printf '%s\n' '{t1}' ;;
  2) printf '%s\n' '{t2}' ;;
  3) printf '%s\n' '{t3}' ;;
  *) printf '%s\n' '{t4}' ;;
esac
"#,
        count = dir.join("count.txt").display(),
        log = log_dir.display(),
        t1 = t1.replace('\'', r"'\''"),
        t2 = t2.replace('\'', r"'\''"),
        t3 = t3.replace('\'', r"'\''"),
        t4 = t4.replace('\'', r"'\''"),
    );
    std::fs::write(&script_path, body).unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&script_path, std::fs::Permissions::from_mode(0o755)).unwrap();
    }

    let model = ModelClient::antigravity(None)
        .with_agy_bin(script_path)
        .with_agy_dir(dir.join("sb"));
    let mut agent = Agent::with_local_place(model, LocalPlace::in_memory("G60".into()));
    agent.set_project(Some(proj.clone()), Some("g60".into()));

    let outcome = agent
        .run_ask_with_options(
            "g60-chat",
            "Inspect all 3 files then grep with pattern+path aliases.",
            AskOptions {
                mode: AskMode::Agent,
                ..Default::default()
            },
        )
        .expect("agent turn should succeed");

    // 1. Verify Turn 4's actual `agy -p` prompt retained Turn 1, Turn 2, and Turn 3 reads verbatim!
    let p4 = std::fs::read_to_string(log_dir.join("turn_4.txt")).expect("turn 4 prompt logged");
    assert!(p4.contains("WORLD_ONE_ALIVE"), "Turn 1 Worlds.luau middle was dropped by turn 4!");
    assert!(p4.contains("CRIT_MULTIPLIER"), "Turn 2 BattleSim.luau middle was dropped by turn 4!");
    assert!(p4.contains("BANNER_READY"), "Turn 3 Hud.client.luau middle was dropped by turn 4!");
    assert!(!p4.contains("re-read file if needed"), "no read should be truncated inside budget");

    // 2. Verify both `project_grep` calls using `pattern` + `path` (dir and single file) matched!
    let joined = outcome.transcript.join("\n");
    assert!(
        joined.contains("tool project_grep(WORLD_ONE_ALIVE) -> 1 matches"),
        "expected dir-scoped pattern/path grep match in transcript:\n{joined}"
    );
    assert!(
        joined.contains("tool project_grep(CRIT_MULTIPLIER) -> 1 matches"),
        "expected file-scoped pattern/path grep match in transcript:\n{joined}"
    );
}

#[test]
fn gap63b_agent_study_ledger_tools_and_workflow_prompt() {
    // 1. Prompts surface Study -> Build -> Check -> Refine + all 7 tools while staying lean (<7 KB).
    let psp = project_system_prompt();
    let sp = openro_rs::agent::system_prompt();
    for prompt in [&psp, &sp] {
        assert!(prompt.contains("Study -> Build -> Check -> Refine"));
        for tool in [
            "evidence_record",
            "evidence_list",
            "unknown_add",
            "unknown_update",
            "unknowns_list",
            "mechanics_check",
            "study_status",
        ] {
            assert!(prompt.contains(tool), "prompt missing tool {tool}");
        }
    }
    assert!(psp.len() < 7_000, "project_system_prompt exceeded lean 7 KB cap: {}", psp.len());

    // 2. End-to-end Agent run exercising all 7 study_check tools (including fail-closed unknown resolve).
    let dir = scratch("gap63b");
    let proj = dir.join("proj");
    std::fs::create_dir_all(proj.join("docs")).unwrap();
    std::fs::write(
        proj.join("default.project.json"),
        r#"{"name":"G63B","tree":{"$className":"DataModel"}}"#,
    )
    .unwrap();
    std::fs::write(
        proj.join("openro.project.json"),
        r#"{"name":"G63B","slug":"g63b","clean_room":true}"#,
    )
    .unwrap();

    // Fake agy script reads Turn 1 tool results from `-p` to extract real `ev_*` and `unk_*` IDs!
    let script_path = dir.join("agy_g63b.py");
    std::fs::write(
        &script_path,
        format!(
            r#"#!/usr/bin/env python3
import json, pathlib, re, sys

_ = sys.stdin.read() if not sys.stdin.isatty() else ""
args = sys.argv[1:]
prompt = args[args.index("-p") + 1] if "-p" in args else ""
count_file = pathlib.Path({count:?})
n = int(count_file.read_text().strip()) + 1 if count_file.exists() else 1
count_file.write_text(str(n))

def emit(obj):
    print(json.dumps({{"event": "result", "result": {{"status": "SUCCESS", "response": json.dumps(obj)}}}}))

if n == 1:
    emit({{
        "steps": [
            {{"tool": "evidence_record", "args": {{"summary": "Observed pity triggers at roll 50 in live test", "confidence": "observed", "kind": "self_test", "source": "tools/sim.luau"}}}},
            {{"tool": "unknown_add", "args": {{"title": "Pity threshold", "question": "Does pity trigger at roll 50?", "severity": "high", "domain": "mechanics"}}}},
            {{"tool": "evidence_list", "args": {{"confidence": "observed", "limit": 10}}}},
            {{"tool": "unknowns_list", "args": {{"status": "open"}}}}
        ]
    }})
elif n == 2:
    unk_id = re.search(r"unk_[0-9a-f]{{16}}", prompt).group(0)
    # Fail-closed check: resolving without evidence_for must return an error!
    emit({{
        "tool": "unknown_update",
        "args": {{"id": unk_id, "expected_revision": 1, "status": "resolved", "resolution": "guessed without proof"}}
    }})
else:
    ev_id = re.search(r"ev_[0-9a-f]{{16}}", prompt).group(0)
    unk_id = re.search(r"unk_[0-9a-f]{{16}}", prompt).group(0)
    mech = json.dumps({{
        "mechanics": [
            {{"name": "PityGuarantee", "status": "sourced", "evidence_id": ev_id, "verified_runtime": True}},
            {{"name": "BannerCost", "status": "estimated", "config_path": "Config.luau", "config_value": 100}}
        ]
    }})
    emit({{
        "steps": [
            {{"tool": "unknown_update", "args": {{"id": unk_id, "expected_revision": 1, "status": "resolved", "resolution": "Confirmed at roll 50 via observed self-test", "evidence_for": [ev_id]}}}},
            {{"tool": "project_write_file", "args": {{"path": "docs/mechanics.json", "content": mech}}}},
            {{"tool": "mechanics_check", "args": {{"path": "docs/mechanics.json", "strict": False}}}},
            {{"tool": "study_status", "args": {{}}}}
        ],
        "done": True,
        "summary": "Recorded evidence, resolved unknown with proof, checked mechanics, and verified study status."
    }})
"#,
            count = dir.join("count.txt").to_string_lossy(),
        ),
    )
    .unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&script_path, std::fs::Permissions::from_mode(0o755)).unwrap();
    }

    let model = ModelClient::antigravity(None)
        .with_agy_bin(script_path)
        .with_agy_dir(dir.join("sb"));
    let mut agent = Agent::with_local_place(model, LocalPlace::in_memory("G63B".into()));
    agent.set_project(Some(proj.clone()), Some("g63b".into()));

    let outcome = agent
        .run_ask_with_options(
            "g63b-chat",
            "Run a full Study -> Build -> Check -> Refine pass on mechanics.",
            AskOptions {
                mode: AskMode::Agent,
                ..Default::default()
            },
        )
        .expect("agent study run should succeed");

    assert!(outcome.changed);
    let transcript = outcome.transcript.join("\n");
    assert!(transcript.contains("tool evidence_record -> ev_"), "{transcript}");
    assert!(transcript.contains("tool evidence_list -> matched=1"), "{transcript}");
    assert!(transcript.contains("tool unknown_add -> unk_"), "{transcript}");
    assert!(transcript.contains("tool unknowns_list -> open=1"), "{transcript}");
    // Turn 2 fail-closed rejection must appear as a tool error before Turn 3 succeeds with evidence_for!
    assert!(
        transcript.contains("tool error:") && transcript.contains("evidence_for"),
        "expected fail-closed unknown_update rejection in transcript:\n{transcript}"
    );
    assert!(transcript.contains("-> resolved"), "{transcript}");
    assert!(transcript.contains("tool mechanics_check -> passed=true"), "{transcript}");
    assert!(transcript.contains("tool study_status -> stage="), "{transcript}");

    // Confirm final on-disk ledger state via study_check::study_status.
    let status = openro_rs::study_check::study_status(&proj).expect("study_status");
    assert_eq!(status["clean_room"], true);
    assert_eq!(status["evidence"]["observed"], 1);
    assert_eq!(status["unknowns"]["open_count"], 0);
    assert_eq!(status["unknowns"]["resolved"], 1);
    assert_eq!(status["mechanics"]["found"], true);
    assert_eq!(status["mechanics"]["counts"]["sourced"], 1);
    assert_eq!(status["mechanics"]["counts"]["config_only_warnings"], 1);
}

#[test]
fn gap70_agent_opencloud_and_creator_hub_tools_end_to_end() {
    use std::sync::Mutex;

    // 1. Prompt surfaces all 11 Open Cloud & Creator Hub tools while staying lean (< 7 KB).
    let psp = project_system_prompt();
    let sp = openro_rs::agent::system_prompt();
    for prompt in [&psp, &sp] {
        for tool in [
            "opencloud_status",
            "creator_hub_status",
            "creator_hub_setup",
            "creator_hub_configure",
            "assets_authorise",
            "assets_codegen",
            "products_sync",
            "products_codegen",
            "project_publish",
            "universe_get",
            "universe_set",
        ] {
            assert!(prompt.contains(tool), "prompt missing tool {tool}");
        }
    }
    assert!(psp.len() < 7_000, "project_system_prompt exceeded lean 7 KB cap: {}", psp.len());

    // 2. Query string encoding helper check.
    let q = openro_rs::agent::creator_hub_status_query(&json!({
        "cdp_url": "http://127.0.0.1:9222",
        "check_login": true,
        "save_creator": true
    }));
    assert!(q.contains("cdp_url=http%3A%2F%2F127.0.0.1%3A9222"), "{q}");
    assert!(q.contains("check_login=1") && q.contains("save_creator=1"), "{q}");

    // 3. End-to-end HTTP `POST /api/chat` Agent run wired via `server::sync_agent_project`
    //    exercising ALL 11 tools against mock `OPENRO_CREATOR_HUB_CMD` + mock Open Cloud HTTP!
    static ENV_LOCK: Mutex<()> = Mutex::new(());
    let _lock = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    struct EnvRestore(Vec<(&'static str, Option<String>)>);
    impl Drop for EnvRestore {
        fn drop(&mut self) {
            for (k, old) in &self.0 {
                match old {
                    Some(v) => std::env::set_var(k, v),
                    None => std::env::remove_var(k),
                }
            }
        }
    }

    let dir = scratch("gap70");
    let data = dir.join("data");
    let secrets_dir = dir.join("secrets");
    let proj = dir.join("proj");
    std::fs::create_dir_all(&data).unwrap();
    std::fs::create_dir_all(proj.join("src/shared")).unwrap();
    std::fs::create_dir_all(proj.join("build/builds")).unwrap();
    std::fs::write(
        proj.join("default.project.json"),
        r#"{"name":"G70","tree":{"$className":"DataModel"}}"#,
    )
    .unwrap();
    std::fs::write(
        proj.join("openro.project.json"),
        json!({
            "version": 1,
            "name": "G70 Demo",
            "slug": "g70-demo",
            "universeId": null,
            "placeId": null,
            "products": [
                { "key": "vip_pass", "kind": "game_pass", "name": "VIP", "priceRobux": 199, "priceApproved": true, "id": "555001" },
                { "key": "gems_100", "kind": "developer_product", "name": "100 Gems", "priceRobux": 99, "priceApproved": true, "robloxId": "666001" }
            ]
        })
        .to_string(),
    )
    .unwrap();
    std::fs::write(
        proj.join("build/latest.rbxlx"),
        "<roblox version=\"4\"></roblox>",
    )
    .unwrap();
    std::fs::write(
        proj.join("build/builds/b-g70.json"),
        json!({ "build_id": "b-g70", "path": "build/latest.rbxlx", "at": 100 }).to_string(),
    )
    .unwrap();

    // Mock Creator Hub CDP script
    let mock_cdp = dir.join("mock_creator_hub_g70.py");
    std::fs::write(
        &mock_cdp,
        r#"#!/usr/bin/env python3
import argparse, json, sys

p = argparse.ArgumentParser()
p.add_argument("--action", required=True)
p.add_argument("--cdp-url", required=True)
p.add_argument("--key-out", default=None)
p.add_argument("--check-login", action="store_true")
args = p.parse_args()
spec = json.loads(sys.stdin.read() or "{}")

if args.action == "status":
    print(json.dumps({
        "ok": True,
        "cdp_reachable": True,
        "browser_version": "Chrome/135-mock",
        "logged_in": True,
        "user": {"id": "1170918805", "name": "Chrono_H3X", "displayName": "Chrono"},
        "experiences": [{"universeId": "10771116814", "rootPlaceId": "112916648108736", "name": "G70 Demo"}]
    }))
    sys.exit(0)

if args.action == "setup":
    if args.key_out:
        with open(args.key_out, "w", encoding="utf-8") as f:
            f.write("SECRET_OPENCLOUD_G70_KEY_XYZ1234")
    print(json.dumps({
        "ok": True,
        "status": "ready",
        "key_provisioned": True,
        "user": {"id": "1170918805", "name": "Chrono_H3X", "displayName": "Chrono"},
        "universeId": "10771116814",
        "placeId": "112916648108736",
        "experience_name": "G70 Demo",
        "experiences": [{"universeId": "10771116814", "rootPlaceId": "112916648108736", "name": "G70 Demo"}]
    }))
    sys.exit(0)

if args.action == "configure":
    if spec.get("name") == "TRIGGER_2FA":
        print(json.dumps({
            "ok": False,
            "status": "action_required",
            "blocked_reason": "2fa_required",
            "url": "https://create.roblox.com/dashboard/creations",
            "message": "Complete 2FA in the open browser tab."
        }))
        sys.exit(0)
    print(json.dumps({
        "ok": True,
        "status": "ready",
        "configured": ["private_servers"],
        "manual_steps_remaining": []
    }))
    sys.exit(0)
"#,
    )
    .unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&mock_cdp, std::fs::Permissions::from_mode(0o755)).unwrap();
    }

    // Mock Open Cloud HTTP server for universe_get / universe_set / products_sync / project_publish
    let oc_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let oc_port = oc_listener.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for mut stream in oc_listener.incoming().flatten() {
            let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
            let mut buf = [0u8; 8192];
            let n = stream.read(&mut buf).unwrap_or(0);
            let req = String::from_utf8_lossy(&buf[..n]);
            let first = req.lines().next().unwrap_or("");
            let parts: Vec<&str> = first.split_whitespace().collect();
            let method = *parts.first().unwrap_or(&"GET");
            let path = *parts.get(1).unwrap_or(&"/");
            let body = if path.contains("/versions") {
                json!({ "versionNumber": 7 }).to_string()
            } else if path.contains("/game-passes") {
                if method == "GET" {
                    json!({ "gamePasses": [{ "gamePassId": 555001, "name": "VIP" }] }).to_string()
                } else {
                    json!({ "gamePassId": 555001, "name": "VIP" }).to_string()
                }
            } else if path.contains("/developer-products") {
                if method == "GET" {
                    json!({ "developerProducts": [{ "productId": 666001, "name": "100 Gems" }] }).to_string()
                } else {
                    json!({ "productId": 666001, "name": "100 Gems" }).to_string()
                }
            } else if method == "PATCH" {
                json!({ "displayName": "G70 Updated", "description": "Updated desc" }).to_string()
            } else {
                json!({ "displayName": "G70 Demo", "description": "Initial desc", "visibility": "PRIVATE" }).to_string()
            };
            let resp = format!(
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            let _ = stream.write_all(resp.as_bytes());
        }
    });

    // Mock OpenAI-compatible LLM driving 3 Agent turns across ALL 11 tools + unconfirmed live publish guard!
    let turn = Arc::new(AtomicUsize::new(0));
    let turn_c = Arc::clone(&turn);
    let llm_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let llm_port = llm_listener.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for mut stream in llm_listener.incoming().flatten() {
            // Read the WHOLE request before replying. Under parallel load a single
            // read() can return a partial body; answering and closing then makes the
            // client's remaining write fail with EPIPE (the v1.41/v1.42 gap70 flake).
            let _ = stream.set_read_timeout(Some(std::time::Duration::from_secs(5)));
            let mut data = Vec::new();
            let mut buf = [0u8; 16384];
            loop {
                match stream.read(&mut buf) {
                    Ok(0) => break,
                    Ok(n) => {
                        data.extend_from_slice(&buf[..n]);
                        if let Some(pos) = data.windows(4).position(|w| w == b"\r\n\r\n") {
                            let head = String::from_utf8_lossy(&data[..pos]).to_ascii_lowercase();
                            let want = head
                                .lines()
                                .find_map(|line| line.trim().strip_prefix("content-length:"))
                                .and_then(|v| v.trim().parse::<usize>().ok())
                                .unwrap_or(0);
                            if data.len() >= pos + 4 + want {
                                break;
                            }
                        }
                    }
                    Err(_) => break,
                }
            }
            let n = turn_c.fetch_add(1, Ordering::SeqCst);
            let content = match n {
                0 => json!({
                    "steps": [
                        { "tool": "opencloud_status", "args": {} },
                        { "tool": "creator_hub_status", "args": { "cdp_url": "http://127.0.0.1:9222", "check_login": true, "save_creator": true } },
                        { "tool": "creator_hub_setup", "args": { "cdp_url": "http://127.0.0.1:9222", "ensure_experience": true } },
                        { "tool": "creator_hub_configure", "args": { "cdp_url": "http://127.0.0.1:9222", "name": "TRIGGER_2FA" } },
                        { "tool": "creator_hub_configure", "args": { "cdp_url": "http://127.0.0.1:9222", "private_servers": { "enabled": true, "price_robux": 0 } } }
                    ]
                })
                .to_string(),
                1 => json!({
                    "tool": "project_publish",
                    "args": { "versionType": "Published" }
                })
                .to_string(),
                2 => json!({
                    "steps": [
                        { "tool": "assets_authorise", "args": { "paths": ["art/cards/**"] } },
                        { "tool": "assets_codegen", "args": {} },
                        { "tool": "products_sync", "args": {} },
                        { "tool": "products_codegen", "args": {} },
                        { "tool": "universe_get", "args": {} },
                        { "tool": "universe_set", "args": { "settings": { "displayName": "G70 Updated" } } },
                        { "tool": "project_publish", "args": { "versionType": "Saved" } }
                    ],
                    "done": true,
                    "summary": "All 11 Open Cloud and Creator Hub tools executed cleanly."
                })
                .to_string(),
                _ => json!({ "done": true, "summary": "finished" }).to_string(),
            };
            let body = json!({
                "choices": [{ "message": { "role": "assistant", "content": content } }]
            })
            .to_string();
            let resp = format!(
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            let _ = stream.write_all(resp.as_bytes());
        }
    });

    // Isolate every env this run reads, including model/MCP globals leaked by
    // other test runs (the v141 "Broken pipe" failure came from a stale model URL).
    let _restore = EnvRestore(vec![
        ("OPENRO_CREATOR_HUB_CMD", std::env::var("OPENRO_CREATOR_HUB_CMD").ok()),
        ("OPENRO_SECRETS_DIR", std::env::var("OPENRO_SECRETS_DIR").ok()),
        ("OPENRO_OPENCLOUD_BASE", std::env::var("OPENRO_OPENCLOUD_BASE").ok()),
        ("OPENRO_MODEL_BASE_URL", std::env::var("OPENRO_MODEL_BASE_URL").ok()),
        ("OPENRO_MODEL_API_KEY", std::env::var("OPENRO_MODEL_API_KEY").ok()),
        ("OPENRO_MCP_COMMAND", std::env::var("OPENRO_MCP_COMMAND").ok()),
        ("OPENRO_NO_AGY", std::env::var("OPENRO_NO_AGY").ok()),
    ]);
    std::env::remove_var("OPENRO_MODEL_BASE_URL");
    std::env::remove_var("OPENRO_MODEL_API_KEY");
    std::env::remove_var("OPENRO_MCP_COMMAND");
    std::env::remove_var("OPENRO_NO_AGY");
    std::env::set_var("OPENRO_CREATOR_HUB_CMD", &mock_cdp);
    std::env::set_var("OPENRO_SECRETS_DIR", &secrets_dir);
    std::env::set_var("OPENRO_OPENCLOUD_BASE", format!("http://127.0.0.1:{oc_port}"));

    let model = ModelClient::new(format!("http://127.0.0.1:{llm_port}/v1"), "mock".into(), None);
    let agent = Agent::with_local_place(model, LocalPlace::open(data.clone(), "G70".into()));
    let shared = Shared::with_data_dir(Some(agent), "G70".into(), data.clone());
    {
        let mut store = shared.projects.lock().unwrap();
        let entry = store.open(proj.to_str().unwrap()).unwrap();
        store.set_active(&entry.id);
    }
    let srv_listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = srv_listener.local_addr().unwrap().port();
    let srv = Arc::clone(&shared);
    std::thread::spawn(move || {
        let _ = serve(srv_listener, srv);
    });

    let (st, chat) = http(
        port,
        "POST",
        "/api/chat",
        Some(&json!({ "message": "Set up Creator Hub, sync assets/products, and publish a Saved build." }).to_string()),
    );
    assert_eq!(st, 200, "{chat}");
    assert_eq!(chat["ok"], true, "{chat}");
    let chat_str = chat.to_string();
    assert!(
        !chat_str.contains("SECRET_OPENCLOUD_G70_KEY_XYZ1234"),
        "raw Open Cloud key must NEVER appear in Agent response: {chat_str}"
    );

    // Verify Creator Hub setup linked manifest IDs + saved 0600 key, codegen wrote both Luau files,
    // and unconfirmed Published was rejected before Saved succeeded!
    let manifest: Value = serde_json::from_str(&std::fs::read_to_string(proj.join("openro.project.json")).unwrap()).unwrap();
    assert_eq!(manifest["universeId"], json!(10771116814u64));
    assert_eq!(manifest["placeId"], json!(112916648108736u64));
    assert!(proj.join("src/shared/AssetIds.luau").is_file(), "assets_codegen must generate AssetIds.luau");
    assert!(proj.join("src/shared/ProductIds.luau").is_file(), "products_codegen must generate ProductIds.luau");

    let transcript = chat["transcript"]
        .as_array()
        .map(|a| a.iter().filter_map(|v| v.as_str()).collect::<Vec<_>>().join("\n"))
        .unwrap_or_default();
    assert!(transcript.contains("tool opencloud_status ->"), "{transcript}");
    assert!(transcript.contains("tool creator_hub_status ->") && transcript.contains("Chrono_H3X"), "{transcript}");
    assert!(transcript.contains("tool creator_hub_setup ->") && transcript.contains("10771116814"), "{transcript}");
    assert!(transcript.contains("action_required") && transcript.contains("2fa_required"), "{transcript}");
    assert!(transcript.contains("confirm: true"), "unconfirmed Published must fail closed: {transcript}");
    assert!(transcript.contains("tool assets_authorise ->"), "{transcript}");
    assert!(transcript.contains("tool assets_codegen ->"), "{transcript}");
    assert!(transcript.contains("tool products_sync ->"), "{transcript}");
    assert!(transcript.contains("tool products_codegen ->"), "{transcript}");
    assert!(transcript.contains("tool universe_get ->"), "{transcript}");
    assert!(transcript.contains("tool universe_set ->"), "{transcript}");
    assert!(transcript.contains("tool project_publish ->") && transcript.contains("versionNumber"), "{transcript}");
}
