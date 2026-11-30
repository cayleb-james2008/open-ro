//! OpenRO v1.52.0 — Builder C: swarm restart persistence, one-click resume,
//! contract-first Director, swept Verifier and the bounded dissolve barrier.
//!
//! Every fixture is written under CARGO_MANIFEST_DIR's parent (scratch), never
//! the system temp directory. No secret, credential or real production id appears here.

use openro_rs::contract::{contract_get, contract_init, contract_verify_update};
use openro_rs::server::Shared;
use openro_rs::swarm_default::{
    apply_board_event, board_snapshot, list_saved_swarm_runs, load_swarm_run,
    mark_swarm_resumed, plan_from_chat, plan_to_state, safe_swarm_run_path, save_swarm_run,
    BoardEvent, SwarmState,
};
use openro_rs::teamwork::{
    begin_in_flight_mutation, director_contract_directive, dissolve_run_now,
    drain_in_flight_mutations, end_in_flight_mutation, resume_run_now, teamwork_role_prompt_preview,
    verifier_sweep_gate, ContractDirective, VerifierSweep,
};
use serde_json::{json, Value};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc;

static SEQ: AtomicU64 = AtomicU64::new(1);

fn scratch_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("manifest has a parent")
        .join("v152-swarm-tests")
}

fn scratch_dir(label: &str) -> PathBuf {
    let n = SEQ.fetch_add(1, Ordering::SeqCst);
    let dir = scratch_root().join(format!("{label}-{}-{n}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).expect("create scratch dir");
    dir
}

fn swarm(id: &str, goal: &str) -> SwarmState {
    let mut state = plan_to_state(plan_from_chat(goal)).expect("plan");
    state.id = Some(id.to_string());
    state.project_id = Some("v152-swarm-tests".to_string());
    state.saved_at_ms = 1_000;
    state
}

fn write_json(path: &PathBuf, value: &Value) {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).expect("create fixture parent");
    }
    std::fs::write(path, serde_json::to_string_pretty(value).unwrap()).expect("write fixture");
}

#[test]
fn swarm_run_survives_restart_load() {
    let project = scratch_dir("restart");
    let state = {
        let mut s = swarm("sw-restart-1", "fix src/client/Hud.luau");
        s.team_run_id = Some("tw-v152-restart-1".to_string());
        s
    };
    let path = save_swarm_run(&project, &state).expect("save run");
    assert_eq!(path, project.join(".openro/swarm/sw-restart-1/run.json"));

    let saved_len = state.log.len();
    let mut in_memory = state.clone();
    // A live board keeps changing; the persisted snapshot must stay as written.
    apply_board_event(
        &mut in_memory,
        BoardEvent::Post {
            author: "worker".to_string(),
            text: "post-save change".to_string(),
        },
    )
    .expect("post");
    assert_eq!(in_memory.log.len(), saved_len + 1);

    let restored = load_swarm_run(&project, "sw-restart-1").expect("load after restart");
    assert_eq!(restored.id.as_deref(), Some("sw-restart-1"));
    assert_eq!(restored.saved_at_ms, 1_000);
    assert_eq!(restored.team_run_id.as_deref(), Some("tw-v152-restart-1"));
    assert_eq!(restored.log.len(), saved_len);
    assert_eq!(board_snapshot(&restored).goal, restored.plan.goal);

    // v1.51.0 snapshots have no id / project_id / saved_at_ms fields.
    let mut legacy = serde_json::to_value(&state).unwrap();
    if let Some(obj) = legacy.as_object_mut() {
        obj.remove("id");
        obj.remove("project_id");
        obj.remove("saved_at_ms");
    }
    write_json(&path, &legacy);
    let legacy_loaded = load_swarm_run(&project, "sw-restart-1").expect("legacy snapshot loads");
    assert_eq!(legacy_loaded.id.as_deref(), Some("sw-restart-1"));
    assert_eq!(legacy_loaded.saved_at_ms, 0);

    // Restore the v1.52 snapshot and verify the one-click listing.
    save_swarm_run(&project, &state).expect("re-save run");
    let listed = list_saved_swarm_runs(&project);
    assert_eq!(listed.len(), 1, "one clean resume card: {listed:?}");
    assert_eq!(listed[0]["id"], "sw-restart-1");
    assert_eq!(listed[0]["resumable"], true);
    assert!(listed[0]["board"].is_object(), "board ready for one click");
    assert!(listed[0]["openBoard"]
        .as_str()
        .unwrap()
        .contains("sw-restart-1"));

    let mut restored = restored;
    let marked = mark_swarm_resumed(&mut restored, 5_000);
    assert_eq!(marked["ok"], true);
    assert_eq!(marked["resumed"], true);
    assert_eq!(marked["id"], "sw-restart-1");
    assert_eq!(marked["savedAtMs"], 5_000);
    assert_eq!(restored.saved_at_ms, 5_000);

    // A dissolved run is never offered as a resume button.
    restored.dissolved = true;
    save_swarm_run(&project, &restored).expect("save dissolved");
    assert!(list_saved_swarm_runs(&project).is_empty());

    // Traversal, absolute ids and separators are all refused.
    for bad in ["", "../escape", "a/b", "a\\b", "/abs", "..", "sw-01/../02"] {
        assert!(
            safe_swarm_run_path(&project, bad).is_err(),
            "unsafe id accepted: {bad}"
        );
    }
}

#[test]
fn one_click_resume_rebinds_teamwork_run() {
    let data = scratch_dir("resume-data");
    let team_id = "tw-v152-resume-1";
    let storage = data.join("teamwork-default/.openro/teamwork").join(team_id);
    std::fs::create_dir_all(&storage).expect("create persisted run dir");
    write_json(
        &storage.join("run.json"),
        &json!({
            "id": team_id,
            "goal": "v152 resume fixture",
            "project_id": "v152-swarm-tests",
            "project_dir": data.join("project").to_string_lossy(),
            "storage_dir": storage.to_string_lossy(),
            "status": "stopped",
            "model_id": "stub-model",
            "provider": "test",
            "max_concurrency": 1,
            "roster_order": [],
            "created_at_ms": 10,
            "updated_at_ms": 10,
        }),
    );

    // The lead's resume route passes the swarm id and has the persisted
    // snapshot on disk; the rebind must resolve to the Teamwork run id.
    let project = data.join("project");
    let mut saved = swarm("sw-v152-resume-1", "v152 resume fixture");
    saved.team_run_id = Some(team_id.to_string());
    save_swarm_run(&project, &saved).expect("persist swarm snapshot");

    let shared = Shared::with_data_dir(None, "V152SwarmTest".to_string(), data);
    assert!(
        shared.teamwork.get(team_id).is_some(),
        "persisted Teamwork run must be discoverable after restart"
    );

    let first = resume_run_now(&shared, "sw-v152-resume-1").expect("one-click resume");
    assert_eq!(first["ok"], true);
    assert_eq!(first["resumed"], true, "first click must actually rebind");
    assert_eq!(first["id"], "sw-v152-resume-1");
    assert_eq!(first["teamRunId"], team_id, "must rebind the real Teamwork run");
    assert!(first["board"].is_array(), "board restored: {first}");
    assert_eq!(
        first["openBoard"].as_str().unwrap(),
        "/?tab=swarm&id=sw-v152-resume-1"
    );

    let second = resume_run_now(&shared, team_id).expect("idempotent resume");
    assert_eq!(second["ok"], true);
    assert_eq!(second["resumed"], false, "already live is not a duplicate");
    assert_eq!(second["board"], first["board"]);
    assert_eq!(second["teamRunId"], team_id);

    let runs = openro_rs::teamwork::route(&shared, "GET", "/api/teamwork", b"", true)
        .expect("list runs route");
    let body: Value = serde_json::from_slice(&runs.body).unwrap();
    assert_eq!(
        body["runs"].as_array().map(Vec::len),
        Some(1),
        "resume must not create a second run: {body}"
    );
}

#[test]
fn verified_contract_never_reinitialized() {
    let project = scratch_dir("contract");
    // Plant a genuinely verified contract in this scratch project.
    contract_init(
        &project,
        &json!({
            "goal": "v152 contract hygiene fixture",
            "features": [
                {"id": "ui-craft", "title": "UI craft"},
                {"id": "device", "title": "Device capture"}
            ]
        }),
    )
    .expect("init fixture contract");
    contract_verify_update(
        &project,
        &json!({"id": "ui-craft", "passed": true, "evidence": "cold craft audit receipt"}),
        "verifier",
    )
    .expect("verifier approves one item");

    let current = contract_get(&project).expect("contract_get");
    assert_eq!(current["has_contract"], true);
    assert_eq!(current["passed_count"], 1);
    assert_eq!(
        director_contract_directive(&current),
        ContractDirective::GetFirst,
        "existing verified contract must never be initialized first"
    );
    // Even with a different feature list, a second init is refused by the
    // existing default-FAIL guard; evidence survives.
    assert!(contract_init(
        &project,
        &json!({"features": [{"id": "reset", "title": "Would wipe evidence"}]})
    )
    .is_err());
    let after = contract_get(&project).expect("contract_get after refused init");
    assert_eq!(after["passed_count"], 1);
    assert!(after["contract"]["features"].to_string().contains("cold craft audit receipt"));

    // A genuinely absent contract is the only InitAllowed case.
    let empty = contract_get(&scratch_dir("contract-empty")).expect("absent contract");
    assert_eq!(empty["has_contract"], false);
    assert_eq!(
        director_contract_directive(&empty),
        ContractDirective::InitAllowed
    );
    assert_eq!(
        director_contract_directive(&json!({"features": [{"id": "f1"}]})),
        ContractDirective::GetFirst
    );

    let prompt = teamwork_role_prompt_preview("coordinator", "contract fixture", &project);
    assert!(prompt.contains("as your FIRST contract action"), "coordinator prompt: {prompt}");
    assert!(prompt.contains("on an existing/verified contract"), "coordinator prompt: {prompt}");

    // An in-flight worker mutation cannot make a verified contract reinitializable.
    begin_in_flight_mutation("sw-v152-contract");
    assert_eq!(
        director_contract_directive(&current),
        ContractDirective::GetFirst,
        "in-flight worker must not change the contract decision"
    );
    end_in_flight_mutation("sw-v152-contract");
}

#[test]
fn verifier_sweep_gates_ui_and_device_items() {
    let sweep = VerifierSweep {
        taste_audit: true,
        verify_ui_craft: true,
        verify_device: true,
        verify_audio: true,
        publish_guard: true,
        evidence: vec![
            "taste dna tokens checked".to_string(),
            "direct-x11-framebuffer PNG stamped".to_string(),
        ],
    };
    verifier_sweep_gate(&sweep).expect("complete sweep passes");

    let wire = serde_json::to_value(&sweep).unwrap();
    let mut keys: Vec<String> = wire.as_object().unwrap().keys().cloned().collect();
    keys.sort();
    assert_eq!(
        keys,
        vec![
            "evidence",
            "publishGuard",
            "tasteAudit",
            "verifyAudio",
            "verifyDevice",
            "verifyUiCraft",
        ]
    );

    let mut partial = sweep.clone();
    partial.verify_device = false;
    let err = verifier_sweep_gate(&partial).unwrap_err();
    assert!(err.contains("verifyDevice"), "partial sweep: {err}");

    let mut no_evidence = sweep.clone();
    no_evidence.evidence = vec![String::new(), "  ".to_string()];
    assert!(verifier_sweep_gate(&no_evidence).is_err());

    let mut fallback = sweep.clone();
    fallback.evidence = vec!["offline_fallback=true".to_string()];
    assert!(verifier_sweep_gate(&fallback).is_err());

    let prompt = teamwork_role_prompt_preview("verifier", "device fixture", &scratch_root());
    assert!(prompt.contains("ONE complete sweep"), "verifier prompt: {prompt}");
    assert!(prompt.contains("verifier_sweep_gate"), "verifier prompt: {prompt}");
}

#[test]
fn dissolve_drains_in_flight_mutations() {
    let data = scratch_dir("drain");
    let shared = Shared::with_data_dir(None, "V152DrainTest".to_string(), data.clone());
    let run_id = "tw-v152-drain-1";
    let marker = data.join("mutation-finished.txt");

    let (started_tx, started_rx) = mpsc::channel();
    let (release_tx, release_rx) = mpsc::channel();
    let worker = {
        let run_id = run_id.to_string();
        let marker = marker.clone();
        std::thread::spawn(move || {
            begin_in_flight_mutation(&run_id);
            started_tx.send(()).expect("announce in-flight worker");
            release_rx.recv().expect("release worker");
            std::fs::write(&marker, b"written").expect("worker file mutation");
            end_in_flight_mutation(&run_id);
        })
    };
    started_rx.recv().expect("worker started");

    let pending = drain_in_flight_mutations(&shared, run_id, 60).expect("bounded drain");
    assert_eq!(pending.run_id, run_id);
    assert!(pending.in_flight_before >= 1);
    assert_eq!(pending.settled, false, "worker still writing");
    assert!(dissolve_run_now(&shared, run_id).is_err(), "dissolve must fail closed");
    assert!(!marker.exists(), "premature success before mutation drained");

    release_tx.send(()).expect("release");
    worker.join().expect("worker finished");
    assert!(marker.exists());

    let drained = drain_in_flight_mutations(&shared, run_id, 1_000).expect("settled drain");
    assert_eq!(drained.settled, true);
    assert_eq!(drained.timed_out_ms, 0);
    assert_eq!(drained.mutations_drained, drained.in_flight_before);

    let wire = drained.to_json();
    for key in [
        "runId",
        "inFlightBefore",
        "mutationsDrained",
        "settled",
        "timedOutMs",
    ] {
        assert!(wire.get(key).is_some(), "drain wire missing {key}: {wire}");
    }
    let dissolved = dissolve_run_now(&shared, run_id).expect("dissolve after drain");
    assert_eq!(dissolved["ok"], true);
    assert_eq!(dissolved["dissolved"], true);
    assert_eq!(dissolved["drain"]["settled"], true);
    assert_eq!(dissolved["drain"]["runId"], run_id);

    // No in-flight mutations means an idempotent, settled drain.
    let idle = drain_in_flight_mutations(&shared, "tw-v152-unused", 1).expect("idle drain");
    assert_eq!(idle.in_flight_before, 0);
    assert_eq!(idle.settled, true);
}
