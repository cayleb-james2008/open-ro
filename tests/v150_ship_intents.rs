//! v1.50.0 Ship intent approval regression tests.
//! Proposals must never touch `ops/`; only an explicit approval may write,
//! and every written artifact must be fail-closed on spend and public promotion.

#[path = "../src/ship_artifacts.rs"]
mod ship_artifacts;
#[path = "../src/ship_intents.rs"]
mod ship_intents;

use serde_json::json;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

static COUNTER: AtomicUsize = AtomicUsize::new(0);

struct DirCleanup(PathBuf);
impl DirCleanup {
    fn path(&self) -> &Path { &self.0 }
}
impl Drop for DirCleanup {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}

fn scratch(tag: &str) -> DirCleanup {
    let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
    let n = COUNTER.fetch_add(1, Ordering::Relaxed);
    let path = PathBuf::from("/home/cayleb/Work/scratch")
        .join(format!("openro-v150-intent-{tag}-{nanos}-{n}"));
    let _ = fs::create_dir_all(&path);
    DirCleanup(path)
}

fn proposal_input(intent: &str) -> serde_json::Value {
    json!({
        "intent": intent,
        "view": "publish",
        "actor": "owner",
        "at": "2026-11-29T20:00:00Z",
    })
}

fn liveops(root: &Path) -> PathBuf { root.join("ops/liveops") }
fn ads(root: &Path) -> PathBuf { root.join("ops/ads") }

#[test]
fn proposal_does_not_write_artifacts_until_approved() {
    let dir = scratch("propose");
    let reply = ship_intents::propose(dir.path(), &proposal_input("prepare a private staging release"))
        .expect("proposal created");
    assert_eq!(reply["ok"], json!(true));
    let id = reply["id"].as_str().unwrap().to_string();
    assert!(id.starts_with("si-"), "stable proposal id: {id}");
    assert!(!liveops(dir.path()).exists(), "proposal must not write ops/liveops");
    assert!(!ads(dir.path()).exists(), "proposal must not write ops/ads");
    assert!(dir.path().join(".openro/ship-intents").is_dir(), "proposal persisted locally");
    assert_eq!(reply["artifacts"].as_array().unwrap().len(), 6);

    let decision = json!({"actor": "owner", "at": "2026-11-29T20:01:00Z", "reason": "approved"});
    let receipt = ship_intents::decide(dir.path(), &id, "approve", &decision)
        .expect("approval writes artifacts");
    assert_eq!(receipt["status"], json!("approved"));
    assert_eq!(receipt["spend_approved"], json!(false));
    assert_eq!(receipt["promote_public"], json!(false));
    let files = receipt["files"].as_array().unwrap();
    assert_eq!(files.len(), 6, "six standalone artifacts written");
    for f in files {
        let rel = f["path"].as_str().unwrap();
        let full = dir.path().join(rel);
        assert!(full.is_file(), "artifact exists: {rel}");
        let value: serde_json::Value =
            serde_json::from_slice(&fs::read(&full).unwrap()).unwrap();
        assert_eq!(value["dry_run"], json!(true));
        assert_eq!(value["spend_approved"], json!(false));
        assert_eq!(value["promote_public"], json!(false));
    }
    assert_eq!(liveops(dir.path()).read_dir().unwrap().count(), 3);
    assert_eq!(ads(dir.path()).read_dir().unwrap().count(), 3);
}

#[test]
fn rejection_writes_nothing_and_is_terminal() {
    let dir = scratch("reject");
    let reply = ship_intents::propose(dir.path(), &proposal_input("draft a no-spend ads campaign"))
        .expect("proposal created");
    let id = reply["id"].as_str().unwrap();
    let decision = json!({"actor": "owner", "at": "2026-11-29T20:02:00Z", "reason": "no"});
    let rejected = ship_intents::decide(dir.path(), id, "reject", &decision).expect("rejected");
    assert_eq!(rejected["status"], json!("rejected"));
    assert_eq!(rejected["files"].as_array().unwrap().len(), 0);
    assert!(!liveops(dir.path()).exists());
    assert!(!ads(dir.path()).exists());
    // A later approval of the same proposal must fail closed.
    assert!(ship_intents::decide(dir.path(), id, "approve", &decision).is_err());
}

#[test]
fn unsafe_ids_and_empty_intents_are_rejected() {
    let dir = scratch("unsafe");
    assert!(ship_intents::propose(dir.path(), &proposal_input("   ")).is_err());
    assert!(ship_intents::propose(dir.path(), &json!({
        "intent": "ship it", "view": "admin", "actor": "owner", "at": "2026-11-29T20:03:00Z"
    })).is_err());
    let decision = json!({"actor": "owner", "at": "2026-11-29T20:03:00Z"});
    assert!(ship_intents::decide(dir.path(), "../../etc/passwd", "approve", &decision).is_err());
    assert!(ship_intents::decide(dir.path(), "si-1", "nuke", &decision).is_err());
}

#[test]
fn public_publish_intent_surfaces_an_explicit_blocker() {
    let dir = scratch("blocker");
    let reply = ship_intents::propose(
        dir.path(),
        &proposal_input("publish publicly to all players now"),
    ).expect("proposal created");
    let blockers = reply["blockers"].as_array().unwrap();
    assert!(blockers.iter().any(|b| b.as_str().unwrap_or("").contains("disabled")));
}
