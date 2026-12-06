//! v1.51.0 reliability contracts: bounded credential retry, cross-project ID
//! isolation, explicit-opt-in Studio re-attach, first-pass taste prompts, and
//! the live agent-activity JSON shape consumed by swarm_default.

use openro_rs::{model, projects, studio_embed, teamwork};
use serde_json::json;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch_dir(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::Relaxed);
    let dir = openro_rs::config::scratch_root()
        .join("openro-v151-tests")
        .join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir.canonicalize().unwrap()
}

fn write_project(dir: &Path, slug: &str, universe: Option<u64>, place: Option<u64>) {
    std::fs::create_dir_all(dir).unwrap();
    let m = json!({
        "version": 1, "name": slug, "rojoProject": "default.project.json",
        "universeId": universe, "placeId": place, "clean_room": true, "products": [],
    });
    std::fs::write(dir.join("openro.project.json"), serde_json::to_string(&m).unwrap()).unwrap();
}

#[test]
fn permanent_401_stays_non_transient_and_rotation_marker_is_distinct() {
    // The existing classifier must keep refusing a permanently invalid key.
    assert!(!teamwork::is_transient_model_error("401 unauthorized invalid api key"));
    assert!(!teamwork::is_transient_model_error("403 forbidden bad key"));
    // A tagged Go credential rejection is a *separate*, bounded class.
    let err = model::credential_retry_error("opencode-go", "high", 401);
    assert!(model::is_credential_retry_error(&err));
    assert!(err.contains("opencode-go") && err.contains("high") && err.contains("401"));
    assert!(!teamwork::is_transient_model_error(&err));
    // No secret value can be embedded: only public schema facts are accepted.
    assert!(!err.contains("sk-secret-should-never-appear"));
}

#[test]
fn cross_project_universe_and_place_ids_are_refused_unless_forced() {
    let root = scratch_dir("ids");
    let owner = root.join("owner-project");
    let other = root.join("other-project");
    // Neutral test IDs; off-limits production IDs are never written here.
    write_project(&owner, "owner-project", Some(9000000001), Some(9000000002));
    write_project(&other, "other-project", None, None);
    let store = projects::scan_root(&root);

    let blocked = projects::reject_duplicate_project_ids(
        &store, &other, Some(9000000001), Some(9000000002), false,
    );
    let msg = blocked.expect_err("an ID bound to another project must be refused");
    assert!(msg.contains("owner-project"), "{msg}");
    assert!(msg.contains("universeId") || msg.contains("placeId"), "{msg}");
    assert!(!msg.contains("sk-"), "{msg}");

    // The same project may keep its own IDs, and force overrides explicitly.
    assert!(projects::reject_duplicate_project_ids(
        &store, &owner, Some(9000000001), Some(9000000002), false,
    ).is_ok());
    assert!(projects::reject_duplicate_project_ids(
        &store, &other, Some(9000000001), Some(9000000002), true,
    ).is_ok());
    assert!(projects::reject_duplicate_project_ids(&store, &other, None, None, false).is_ok());
}

#[test]
fn studio_auto_attach_is_explicit_opt_in_only() {
    assert_eq!(
        studio_embed::explicit_attach_command(Some("  roblox-studio-mcp  "), None).as_deref(),
        Some("roblox-studio-mcp"),
    );
    assert_eq!(
        studio_embed::explicit_attach_command(None, Some(" env-mcp ")).as_deref(),
        Some("env-mcp"),
    );
    // No configured command => no implicit attach, no host-session adoption.
    assert_eq!(studio_embed::explicit_attach_command(None, None), None);
    assert_eq!(studio_embed::explicit_attach_command(Some("   "), Some("  ")), None);
}

#[test]
fn agent_activity_json_reaches_the_roster_contract() {
    let mut a = teamwork::AgentRecord {
        name: "builder".into(),
        role: "builder".into(),
        brief: None,
        model_id: "hy4-flash-free".into(),
        state: teamwork::AgentWorkState::Retrying,
        killed: false,
        chat_id: "team-1-builder".into(),
        cursor_seq: 0,
        turns: 1,
        trace_count: 2,
        last_post_seq: None,
        current_task_id: None,
        last_error: None,
        updated_at_ms: 42,
        generation: 1,
        parked_at_seq: None,
        messages: Vec::new(),
        current_tool: "project_write_file".into(),
        current_target: "src/client/UI.luau".into(),
        current_summary: "Writing ScreenGui".into(),
        current_thought: "Designing ScreenGui layout".into(),
        current_started_ms: 41,
        active_model_call: Some(json!({
            "model_id": "hy4-flash-free", "turn": 1,
            "streaming": true, "in_flight": true, "started_at_ms": 40,
        })),
        recent_steps: vec![json!({
            "at_ms": 40, "kind": "tool_call", "tool": "project_read_file",
            "target": "taste.dna.json", "summary": "Reading tokens", "ok": true,
        })],
        credential_resumes: 0,
    };
    assert_eq!(a.state.as_str(), "retrying");
    let v = a.to_json();
    for key in [
        "current_tool", "current_target", "current_summary", "current_thought",
        "current_started_ms", "active_model_call", "recent_steps",
    ] {
        assert!(v.get(key).is_some(), "roster is missing {key}: {v}");
    }
    assert_eq!(v["current_tool"], json!("project_write_file"));
    assert_eq!(v["current_target"], json!("src/client/UI.luau"));
    assert_eq!(v["current_started_ms"], json!(41));
    assert_eq!(v["state"], json!("retrying"));
    let call = v["active_model_call"].as_object().unwrap();
    assert_eq!(call["streaming"], json!(true));
    assert_eq!(call["in_flight"], json!(true));
    let step = &v["recent_steps"][0];
    for key in ["at_ms", "kind", "tool", "target", "summary", "ok"] {
        assert!(step.get(key).is_some(), "step is missing {key}: {step}");
    }
    // swarm_default reads detail["roster"], so the shape is what matters here.
    let detail = json!({ "roster": [v] });
    let activity = openro_rs::swarm_default::activity_from_teamwork_detail(&detail, 100);
    assert_eq!(activity.len(), 1);
    assert_eq!(activity[0].state, "retrying");
    assert_eq!(activity[0].target_path_or_arg, "src/client/UI.luau");
    assert_eq!(activity[0].last_action_summary, "Writing ScreenGui");
    assert_eq!(activity[0].steps.len(), 1);
    a.current_tool.clear();
    assert_eq!(a.to_json()["current_tool"], json!(""));
}

#[test]
fn first_pass_taste_brief_reaches_worker_and_role_prompts() {
    let dir = scratch_dir("taste");
    let dna = openro_rs::taste::TasteDna::baseline("brief-test");
    let face = dna.typography.display_font.clone();
    std::fs::write(dir.join("taste.dna.json"), dna.canonical_json()).unwrap();

    let brief = teamwork::taste_brief_for_project(&dir);
    for token in [
        "taste.dna.json", &face, "label_stroke_3px", "button_stroke_4px",
        "depth_plate", "single_font_face", "rbxassetid://0",
        "UITextSizeConstraint", "TextSize",
    ] {
        assert!(brief.contains(token), "brief missing {token}: {brief}");
    }

    let prompt = teamwork::teamwork_role_prompt_preview("builder", "build a UI", &dir);
    for token in [
        "label_stroke_3px", "button_stroke_4px", "depth_plate",
        "single_font_face", "rbxassetid://0", "UITextSizeConstraint",
    ] {
        assert!(prompt.contains(token), "worker prompt missing {token}");
    }
    let designer = teamwork::teamwork_role_prompt_preview("designer", "design", &dir);
    assert!(designer.contains("label_stroke_3px"));
}
