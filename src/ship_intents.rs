//! v1.50.0 — agent-authored Ship proposals with owner approval.
//!
//! The user states an intent; the agent persists a PROPOSAL (no writes to
//! `ops/`). Only an explicit owner approval executes the dry-run artifact
//! export through [`crate::ship_artifacts::export_dry_run`]. All paths are
//! confined to the project root and every reply is fail-closed: spend and
//! public promotion are always false.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::hash_map::DefaultHasher;
use std::fs::{self, File, OpenOptions};
use std::hash::{Hash, Hasher};
use std::io::Write;
use std::path::{Path, PathBuf};

const INTENTS_DIR_REL: &str = ".openro/ship-intents";
const MAX_INTENT_BYTES: usize = 2000;

fn err(msg: impl Into<String>) -> String {
    msg.into()
}

fn safe_token(s: &str) -> bool {
    !s.is_empty()
        && s.len() <= 96
        && s.chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_'))
}

fn intent_path(root: &Path, id: &str) -> Result<PathBuf, String> {
    if !safe_token(id) {
        return Err(err("invalid proposal id"));
    }
    let dir = crate::ship_artifacts::safe_project_path(root, INTENTS_DIR_REL)
        .map_err(|e| e.to_string())?;
    Ok(dir.join(format!("{id}.json")))
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ShipIntent {
    pub id: String,
    pub intent: String,
    pub view: String,
    pub actor: String,
    pub at: String,
    pub title: String,
    pub summary: String,
    pub artifacts: Vec<String>,
    pub blockers: Vec<String>,
    pub evidence: Vec<String>,
    pub status: String,
}

fn planned_artifacts() -> Vec<String> {
    vec![
        "ops/liveops/release-manifest.vNNNN.json".to_string(),
        "ops/liveops/rollback-snapshot.vNNNN.json".to_string(),
        "ops/liveops/player-patch-notes.vNNNN.json".to_string(),
        "ops/ads/campaign-plan.vNNNN.json".to_string(),
        "ops/ads/cpi-roas-model.vNNNN.json".to_string(),
        "ops/ads/ab-creative-pack-draft.vNNNN.json".to_string(),
    ]
}

fn finite_text(value: Option<&str>, max: usize) -> String {
    value.unwrap_or("").chars().take(max).collect()
}

/// Draft a proposal. Writes ONLY `.openro/ship-intents/<id>.json`; never `ops/`.
pub fn propose(root: &Path, body: &Value) -> Result<Value, String> {
    let intent = finite_text(body.get("intent").and_then(Value::as_str), MAX_INTENT_BYTES);
    if intent.trim().is_empty() {
        return Err(err("describe the outcome you want first"));
    }
    let view = finite_text(body.get("view").and_then(Value::as_str), 24);
    if !matches!(view.as_str(), "publish" | "readiness" | "growth" | "") {
        return Err(err("unknown Ship view"));
    }
    let view = if view.is_empty() { "publish".to_string() } else { view };
    let actor = finite_text(body.get("actor").and_then(Value::as_str), 64);
    let actor = if actor.trim().is_empty() { "owner".to_string() } else { actor };
    let at = finite_text(body.get("at").and_then(Value::as_str), 40);
    if at.is_empty() {
        return Err(err("missing timestamp"));
    }

    let mut hasher = DefaultHasher::new();
    (intent.as_str(), view.as_str(), actor.as_str(), at.as_str()).hash(&mut hasher);
    let base = format!("si-{:016x}", hasher.finish());
    let dir = crate::ship_artifacts::safe_project_path(root, INTENTS_DIR_REL)
        .map_err(|e| e.to_string())?;
    if !dir.exists() {
        fs::create_dir_all(&dir).map_err(|e| format!("create Ship intent dir: {e}"))?;
    }
    let mut id = base.clone();
    let mut path = intent_path(root, &id)?;
    for n in 2..64u32 {
        match OpenOptions::new().write(true).create_new(true).open(&path) {
            Ok(_) => break,
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
                id = format!("{base}-{n}");
                path = intent_path(root, &id)?;
            }
            Err(e) => return Err(err(format!("store Ship proposal: {e}"))),
        }
    }

    let lower = intent.to_lowercase();
    let mut blockers = Vec::new();
    if lower.contains("publish") || lower.contains("go live") || lower.contains("public") {
        blockers.push("Public promotion is disabled in this build".to_string());
    }
    let summary = format!(
        "Local, reversible draft for: {}. No files under ops/ are written until you approve.",
        intent.chars().take(160).collect::<String>()
    );
    let proposal = ShipIntent {
        id: id.clone(),
        title: intent.chars().take(80).collect(),
        intent,
        view,
        actor: actor.clone(),
        at: at.clone(),
        summary: summary.clone(),
        artifacts: planned_artifacts(),
        blockers,
        evidence: vec![
            "All artifacts are local dry-run drafts".to_string(),
            "No spend will be approved".to_string(),
            "No public promotion".to_string(),
        ],
        status: "proposed".to_string(),
    };
    let bytes = serde_json::to_vec_pretty(&proposal).map_err(|e| e.to_string())?;
    let mut file = File::create(&path).map_err(|e| format!("store Ship proposal: {e}"))?;
    file.write_all(&bytes)
        .map_err(|e| format!("store Ship proposal: {e}"))?;

    Ok(json!({
        "ok": true,
        "id": proposal.id,
        "title": proposal.title,
        "summary": proposal.summary,
        "artifacts": proposal.artifacts,
        "blockers": proposal.blockers,
        "evidence": proposal.evidence,
    }))
}

/// Approve or reject a stored proposal. Approval is the ONLY path that writes.
pub fn decide(root: &Path, id: &str, kind: &str, body: &Value) -> Result<Value, String> {
    if !matches!(kind, "approve" | "reject") {
        return Err(err("unknown decision"));
    }
    let path = intent_path(root, id)?;
    let bytes = fs::read(&path).map_err(|_| err("proposal not found"))?;
    let mut proposal: ShipIntent =
        serde_json::from_slice(&bytes).map_err(|_| err("proposal is unreadable"))?;
    if proposal.status != "proposed" {
        return Err(err("proposal was already decided"));
    }
    let actor = finite_text(body.get("actor").and_then(Value::as_str), 64);
    if actor.trim().is_empty() {
        return Err(err("missing actor"));
    }
    let at = finite_text(body.get("at").and_then(Value::as_str), 40);
    if at.is_empty() {
        return Err(err("missing timestamp"));
    }
    proposal.status = kind.to_string();
    let updated = serde_json::to_vec_pretty(&proposal).map_err(|e| e.to_string())?;
    fs::write(&path, &updated).map_err(|e| format!("record decision: {e}"))?;

    if kind == "reject" {
        return Ok(json!({
            "ok": true,
            "status": "rejected",
            "files": [],
            "evidence": ["Proposal rejected. No files were written."],
            "spend_approved": false,
            "promote_public": false,
        }));
    }

    let payload = json!({
        "version": "1.50.0",
        "at": at,
        "actor": actor,
        "notes": proposal.summary,
        "output_dir": "ops",
    });
    let receipt = crate::ship_artifacts::export_dry_run(root, &payload)
        .map_err(|e| format!("dry-run export refused: {e}"))?;
    let count = receipt.files.len();
    Ok(json!({
        "ok": true,
        "status": "approved",
        "files": receipt.to_json()["files"],
        "evidence": [
            format!("Wrote {count} local dry-run artifacts"),
            "Visibility PRIVATE / isForSale=false".to_string(),
            "spend_approved=false / public promotion disabled".to_string(),
        ],
        "spend_approved": false,
        "promote_public": false,
    }))
}
