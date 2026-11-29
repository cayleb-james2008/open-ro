//! v1.50.0 focused gap tests: agent-driven tool acquisition and standalone
//! Ship dry-run artifact export. These include the source modules by path so
//! they exercise the exact logic the lead wires into lib.rs / server.rs.
//!
//! Invariants proven here: full state loop + audit, approval gate, terminal
//! rejection, idempotent replay, traversal/absolute/secret rejection, real
//! versioned files, no-overwrite versions, hard spend/public lock, symlink
//! containment.

#[path = "../src/tool_acquire.rs"]
mod tool_acquire;
#[path = "../src/ship_artifacts.rs"]
mod ship_artifacts;

use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

static COUNTER: AtomicUsize = AtomicUsize::new(0);

struct DirCleanup(PathBuf);

impl DirCleanup {
    fn path(&self) -> &Path {
        &self.0
    }
}

impl Drop for DirCleanup {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn scratch(tag: &str) -> DirCleanup {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let n = COUNTER.fetch_add(1, Ordering::Relaxed);
    let path = PathBuf::from("/home/cayleb/Work/scratch").join(format!(
        "openro-v150-{}-{}-{}",
        tag,
        nanos,
        n
    ));
    let _ = fs::create_dir_all(&path);
    DirCleanup(path)
}

fn sample_manifest() -> tool_acquire::ToolManifest {
    tool_acquire::ToolManifest {
        version: 1,
        tools: vec![tool_acquire::ToolEntry {
            id: "safe-kit".to_string(),
            version: "1.2.3".to_string(),
            category: "utility".to_string(),
            summary: "local read-only helper kit".to_string(),
        }],
    }
}

fn write_sample_manifest(root: &Path) {
    let bytes = serde_json::to_vec_pretty(&sample_manifest()).unwrap();
    fs::write(root.join("library.json"), bytes).unwrap();
}

#[test]
fn tool_acquire_install_loop_has_states_audit_and_a_real_record() {
    let tmp = scratch("tool-install");
    let root = tmp.path();
    write_sample_manifest(root);
    let manifest = tool_acquire::load_manifest(root, "library.json").unwrap();
    let request = tool_acquire::AcquireRequest {
        tool_id: "safe-kit".to_string(),
        actor: "builder".to_string(),
        at: "2026-11-29T00:00:00Z".to_string(),
        request_id: Some("req-install".to_string()),
    };

    let opened = tool_acquire::start(root, &request, &manifest).unwrap();
    assert_eq!(opened.state, tool_acquire::AcquireState::Requested);
    assert_eq!(opened.request_id, "req-install");
    assert_eq!(opened.audit.len(), 1);
    assert_eq!(opened.audit[0].actor, "builder");
    assert_eq!(opened.audit[0].at, "2026-11-29T00:00:00Z");
    assert!(tool_acquire::record_path(root, "req-install").unwrap().is_file());

    let done = tool_acquire::decide(
        root,
        "req-install",
        tool_acquire::Decision::Install,
        "owner",
        "2026-11-29T00:01:00Z",
        "owner approved install from allow-list",
    )
    .unwrap();
    assert_eq!(done.state, tool_acquire::AcquireState::Ready);
    assert!(done.allow_listed);
    assert!(done.audit.iter().any(|e| e.to == tool_acquire::AcquireState::Installing));
    assert!(done.audit.iter().any(|e| {
        e.to == tool_acquire::AcquireState::Ready
            && e.actor == "owner"
            && e.at == "2026-11-29T00:01:00Z"
            && e.reason.contains("allow-listed install")
    }));
    assert_eq!(done.artifacts.len(), 1);

    let artifact = root.join(".openro/tool-acquire").join(&done.artifacts[0]);
    assert!(artifact.is_file());
    let value: Value = serde_json::from_slice(&fs::read(&artifact).unwrap()).unwrap();
    assert_eq!(value["route"], "install");
    assert_eq!(value["tool_id"], "safe-kit");
    assert_eq!(value["version"], "1.2.3");
    assert_eq!(value["executed"], false);
    assert_eq!(value["shell"], false);
    assert_eq!(value["network"], false);

    let persisted = tool_acquire::load_record(root, "req-install").unwrap();
    assert_eq!(persisted.state, tool_acquire::AcquireState::Ready);
    assert_eq!(persisted.audit.len(), done.audit.len());
}

#[test]
fn tool_acquire_unknown_tool_builds_a_draft_that_needs_approval() {
    let tmp = scratch("tool-draft");
    let root = tmp.path();
    write_sample_manifest(root);
    let manifest = tool_acquire::load_manifest(root, "library.json").unwrap();
    let request = tool_acquire::AcquireRequest {
        tool_id: "unknown-pack".to_string(),
        actor: "builder".to_string(),
        at: "2026-11-29T00:10:00Z".to_string(),
        request_id: Some("req-draft".to_string()),
    };
    tool_acquire::start(root, &request, &manifest).unwrap();

    let built = tool_acquire::decide(
        root,
        "req-draft",
        tool_acquire::Decision::Build,
        "builder",
        "2026-11-29T00:11:00Z",
        "no allow-listed match; declarative draft only",
    )
    .unwrap();
    assert_eq!(built.state, tool_acquire::AcquireState::Building);
    assert!(built.require_approval);
    assert_ne!(built.state, tool_acquire::AcquireState::Ready);

    let draft_path = root.join(".openro/tool-acquire").join(&built.artifacts[0]);
    let draft: Value = serde_json::from_slice(&fs::read(&draft_path).unwrap()).unwrap();
    assert_eq!(draft["status"], "draft");
    assert_eq!(draft["needs_approval"], true);
    assert_eq!(draft["execute"], false);
    assert_eq!(draft["compile"], false);
    assert_eq!(draft["shell"], false);
    assert!(draft.get("code").is_none());

    let approved = tool_acquire::decide(
        root,
        "req-draft",
        tool_acquire::Decision::Approve,
        "owner",
        "2026-11-29T00:12:00Z",
        "owner reviewed the declarative draft",
    )
    .unwrap();
    assert_eq!(approved.state, tool_acquire::AcquireState::Ready);
    assert_eq!(approved.approved_by.as_deref(), Some("owner"));
    assert!(!approved.require_approval);
    assert!(approved.audit.iter().any(|e| {
        e.to == tool_acquire::AcquireState::Ready
            && e.decision == Some(tool_acquire::Decision::Approve)
    }));
}

#[test]
fn tool_acquire_self_approval_is_blocked() {
    let tmp = scratch("tool-self-approve");
    let root = tmp.path();
    write_sample_manifest(root);
    let manifest = tool_acquire::load_manifest(root, "library.json").unwrap();
    let request = tool_acquire::AcquireRequest {
        tool_id: "unknown-pack".to_string(),
        actor: "builder".to_string(),
        at: "2026-11-29T00:20:00Z".to_string(),
        request_id: Some("req-self".to_string()),
    };
    tool_acquire::start(root, &request, &manifest).unwrap();
    tool_acquire::decide(
        root,
        "req-self",
        tool_acquire::Decision::Build,
        "builder",
        "2026-11-29T00:21:00Z",
        "draft requested",
    )
    .unwrap();

    let blocked = tool_acquire::decide(
        root,
        "req-self",
        tool_acquire::Decision::Approve,
        "builder",
        "2026-11-29T00:22:00Z",
        "self approval",
    );
    assert!(blocked.is_err());
    assert!(blocked.unwrap_err().to_string().contains("different actor"));
    let still_building = tool_acquire::load_record(root, "req-self").unwrap();
    assert_eq!(still_building.state, tool_acquire::AcquireState::Building);
    assert!(still_building.require_approval);
}

#[test]
fn tool_acquire_missing_tool_cannot_install_and_rejection_is_terminal() {
    let tmp = scratch("tool-reject");
    let root = tmp.path();
    write_sample_manifest(root);
    let manifest = tool_acquire::load_manifest(root, "library.json").unwrap();
    let request = tool_acquire::AcquireRequest {
        tool_id: "unknown-pack".to_string(),
        actor: "builder".to_string(),
        at: "2026-11-29T00:30:00Z".to_string(),
        request_id: Some("req-reject".to_string()),
    };
    tool_acquire::start(root, &request, &manifest).unwrap();

    let blocked = tool_acquire::decide(
        root,
        "req-reject",
        tool_acquire::Decision::Install,
        "owner",
        "2026-11-29T00:31:00Z",
        "attempted install",
    );
    assert!(blocked.is_err());
    assert!(blocked.unwrap_err().to_string().contains("not in the allow-listed"));
    assert_eq!(
        tool_acquire::load_record(root, "req-reject").unwrap().state,
        tool_acquire::AcquireState::Requested
    );

    let rejected = tool_acquire::decide(
        root,
        "req-reject",
        tool_acquire::Decision::Reject,
        "owner",
        "2026-11-29T00:32:00Z",
        "owner declined this tool request",
    )
    .unwrap();
    assert_eq!(rejected.state, tool_acquire::AcquireState::Rejected);
    assert_eq!(rejected.reject_reason.as_deref(), Some("owner declined this tool request"));
    let after = tool_acquire::decide(
        root,
        "req-reject",
        tool_acquire::Decision::Approve,
        "owner",
        "2026-11-29T00:33:00Z",
        "late approval attempt",
    );
    assert!(after.is_err());
    assert!(after.unwrap_err().to_string().contains("terminal"));
}

#[test]
fn tool_acquire_replay_is_idempotent_and_ids_are_stable() {
    let tmp = scratch("tool-replay");
    let root = tmp.path();
    write_sample_manifest(root);
    let manifest = tool_acquire::load_manifest(root, "library.json").unwrap();
    let request = tool_acquire::AcquireRequest {
        tool_id: "safe-kit".to_string(),
        actor: "builder".to_string(),
        at: "2026-11-29T00:40:00Z".to_string(),
        request_id: None,
    };
    let expected_id = tool_acquire::derive_request_id("builder", "safe-kit", "2026-11-29T00:40:00Z");
    assert!(tool_acquire::is_safe_id(&expected_id));

    let first = tool_acquire::start(root, &request, &manifest).unwrap();
    let replay_start = tool_acquire::start(root, &request, &manifest).unwrap();
    assert_eq!(first.request_id, expected_id);
    assert_eq!(replay_start.request_id, expected_id);
    assert_eq!(replay_start.audit.len(), 1);

    let done = tool_acquire::decide(
        root,
        &expected_id,
        tool_acquire::Decision::Install,
        "owner",
        "2026-11-29T00:41:00Z",
        "approved",
    )
    .unwrap();
    let replay = tool_acquire::decide(
        root,
        &expected_id,
        tool_acquire::Decision::Install,
        "owner",
        "2026-11-29T00:41:00Z",
        "approved",
    )
    .unwrap();
    assert_eq!(done.audit.len(), replay.audit.len());
    assert_eq!(done.artifacts, replay.artifacts);

    let dir = root.join(".openro/tool-acquire");
    let files: Vec<_> = fs::read_dir(&dir).unwrap().map(|e| e.unwrap().path()).collect();
    assert_eq!(files.len(), 2, "record + one install artifact, no duplicates");
}

#[test]
fn tool_acquire_rejects_traversal_absolute_paths_and_secret_or_script_manifest() {
    assert!(!tool_acquire::is_safe_id(""));
    assert!(!tool_acquire::is_safe_id("../escape"));
    assert!(!tool_acquire::is_safe_id("/etc/passwd"));
    assert!(!tool_acquire::is_safe_id("a/b"));

    let tmp = scratch("tool-guard");
    let root = tmp.path();
    write_sample_manifest(root);
    assert!(tool_acquire::load_manifest(root, "/etc/passwd").is_err());
    assert!(tool_acquire::load_manifest(root, "../library.json").is_err());
    assert!(tool_acquire::record_path(root, "../escape").is_err());
    assert!(tool_acquire::record_path(root, "").is_err());

    let bad_secret = json!({
        "version": 1,
        "tools": [{ "id": "safe-kit", "version": "1", "token": "do-not-store" }]
    });
    fs::write(root.join("bad-secret.json"), serde_json::to_vec(&bad_secret).unwrap()).unwrap();
    let e = tool_acquire::load_manifest(root, "bad-secret.json").unwrap_err();
    assert!(e.to_string().contains("invalid JSON"), "{}", e);

    let bad_script = json!({
        "version": 1,
        "tools": [{ "id": "safe-kit", "version": "1", "command": "sh -c danger" }]
    });
    fs::write(root.join("bad-script.json"), serde_json::to_vec(&bad_script).unwrap()).unwrap();
    assert!(tool_acquire::load_manifest(root, "bad-script.json").is_err());

    let bad_traversal = json!({
        "version": 1,
        "tools": [{ "id": "../escape", "version": "1" }]
    });
    fs::write(root.join("bad-id.json"), serde_json::to_vec(&bad_traversal).unwrap()).unwrap();
    assert!(tool_acquire::load_manifest(root, "bad-id.json").is_err());

    let real_manifest = root.join("real-library.json");
    fs::write(&real_manifest, serde_json::to_vec(&sample_manifest()).unwrap()).unwrap();
    #[cfg(unix)]
    {
        std::os::unix::fs::symlink(&real_manifest, root.join("linked-library.json")).unwrap();
        let e = tool_acquire::load_manifest(root, "linked-library.json").unwrap_err();
        assert!(e.to_string().contains("symlink"), "{}", e);
    }
}

#[test]
fn ship_artifacts_writes_real_files_with_spend_and_public_locked_off() {
    let tmp = scratch("ship-export");
    let root = tmp.path();
    let receipt = ship_artifacts::export_dry_run(
        root,
        &json!({
            "version": "1.50.0",
            "at": "2026-11-29T00:00:00Z",
            "actor": "owner"
        }),
    )
    .unwrap();
    assert_eq!(receipt.files.len(), 6);
    assert!(receipt.dry_run);
    assert!(!receipt.spend_approved);
    assert!(!receipt.promote_public);

    let expected = [
        ("ops/liveops", "release-manifest"),
        ("ops/liveops", "rollback-snapshot"),
        ("ops/liveops", "player-patch-notes"),
        ("ops/ads", "campaign-plan"),
        ("ops/ads", "cpi-roas-model"),
        ("ops/ads", "ab-creative-pack-draft"),
    ];
    for (dir, stem) in expected {
        let path = root.join(dir).join(format!("{}.v0001.json", stem));
        assert!(path.is_file(), "missing {}", path.display());
        let value: Value = serde_json::from_slice(&fs::read(&path).unwrap()).unwrap();
        assert_eq!(value["dry_run"], true);
        assert_eq!(value["spend_approved"], false);
        assert_eq!(value["promote_public"], false);
        assert_eq!(value["public_promotion"], false);
        assert_eq!(value["version"], "1.50.0");
    }
    assert_eq!(receipt.to_json()["files"].as_array().unwrap().len(), 6);
}

#[test]
fn ship_artifacts_repeat_export_creates_new_versions_without_overwriting() {
    let tmp = scratch("ship-versions");
    let root = tmp.path();
    let input = json!({ "version": "1.50.0", "at": "2026-11-29T01:00:00Z", "actor": "owner" });
    let first = ship_artifacts::export_dry_run(root, &input).unwrap();
    let second = ship_artifacts::export_dry_run(root, &input).unwrap();
    assert_eq!(first.files.len(), second.files.len());
    for (a, b) in first.files.iter().zip(second.files.iter()) {
        assert_eq!(a.version, 1);
        assert_eq!(b.version, 2);
        assert_ne!(a.path, b.path);
        assert!(root.join(&a.path).is_file());
        assert!(root.join(&b.path).is_file());
    }
    let count = fs::read_dir(root.join("ops/ads")).unwrap().count();
    assert_eq!(count, 6, "three ads artifacts x two versions");
}

#[test]
fn ship_artifacts_guard_rejects_planted_spend_and_public_promotion() {
    assert!(ship_artifacts::guard_artifact(&json!({ "nested": { "spend_approved": true } })).is_err());
    assert!(ship_artifacts::guard_artifact(&json!({ "campaign": { "promote_public": true } })).is_err());
    assert!(ship_artifacts::guard_artifact(&json!({ "visibility": "public" })).is_err());
    assert!(ship_artifacts::guard_artifact(&json!({ "api_key": "nope" })).is_err());
    assert!(ship_artifacts::guard_artifact(&json!({
        "spend_approved": false,
        "promote_public": false,
        "visibility": "private"
    }))
    .is_ok());

    let tmp = scratch("ship-guard");
    let root = tmp.path();
    let planted = json!({
        "version": "1.50.0",
        "at": "2026-11-29T02:00:00Z",
        "actor": "owner",
        "spend_approved": true
    });
    let e = ship_artifacts::export_dry_run(root, &planted).unwrap_err();
    assert!(e.to_string().contains("spend_approved"), "{}", e);
    assert!(!root.join("ops").exists(), "no files may be written after a guard failure");
}

#[test]
fn ship_artifacts_rejects_traversal_and_symlinks() {
    let tmp = scratch("ship-paths");
    let root = tmp.path();
    assert!(ship_artifacts::safe_project_path(root, "../escape").is_err());
    assert!(ship_artifacts::safe_project_path(root, "/etc/passwd").is_err());
    let e = ship_artifacts::export_dry_run(root, &json!({ "output_dir": "../escape" })).unwrap_err();
    assert!(e.to_string().contains("traversal"), "{}", e);
    assert!(!root.parent().unwrap().join("escape").exists());

    let outside = root.join("outside-ads");
    fs::create_dir_all(&outside).unwrap();
    fs::create_dir_all(root.join("ops")).unwrap();
    #[cfg(unix)]
    {
        std::os::unix::fs::symlink(&outside, root.join("ops/ads")).unwrap();
        let e = ship_artifacts::export_dry_run(root, &json!({})).unwrap_err();
        assert!(e.to_string().contains("symlink"), "{}", e);
        assert_eq!(fs::read_dir(&outside).unwrap().count(), 0, "nothing written through symlink");
    }
}
