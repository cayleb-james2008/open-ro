//! Agent-driven tool acquisition (v1.50.0).
//!
//! Execution layer behind the user's approval card: the agent proposes, the
//! user approves or rejects, and only then does this module record the
//! accepted decision. No setup form or user-supplied manifest editing.
//! Pure, route-free logic: a deterministic state machine
//! requested -> installing|building -> ready|rejected, an allow-listed
//! declarative manifest, versioned JSON records under
//! PROJECT/.openro/tool-acquire/, and an audit trail with timestamp,
//! actor and reason on every transition.
//!
//! Hard gates: no network, no subprocess, no script/code execution, no
//! absolute or traversal paths, no symlink following, no secret/token fields,
//! no empty IDs, and idempotent replay of a request ID. An unknown tool can
//! only produce a declarative draft and can never reach ready without an
//! explicit approval by a different actor.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

pub const ACQUIRE_DIR_REL: &str = ".openro/tool-acquire";
pub const MAX_MANIFEST_BYTES: u64 = 256 * 1024;
pub const MAX_RECORD_BYTES: u64 = 256 * 1024;
pub const MAX_ID_LEN: usize = 64;
pub const MAX_TEXT_LEN: usize = 240;
pub const MAX_TOOLS: usize = 500;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct AcquireError(pub String);

impl fmt::Display for AcquireError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for AcquireError {}

impl From<std::io::Error> for AcquireError {
    fn from(e: std::io::Error) -> Self {
        AcquireError(format!("file operation failed: {}", e))
    }
}

impl From<serde_json::Error> for AcquireError {
    fn from(e: serde_json::Error) -> Self {
        AcquireError(format!("invalid JSON: {}", e))
    }
}

type Result<T> = std::result::Result<T, AcquireError>;

fn err(msg: impl Into<String>) -> AcquireError {
    AcquireError(msg.into())
}

/// Strict ID charset: ASCII letters/digits with - or _ separators.
/// This rejects .., absolute paths, separators, and empty IDs.
pub fn is_safe_id(id: &str) -> bool {
    if id.is_empty() || id.len() > MAX_ID_LEN {
        return false;
    }
    let mut first = true;
    for c in id.chars() {
        if c.is_ascii_alphanumeric() {
            first = false;
        } else if (c == '-' || c == '_') && !first {
            // separators are allowed only after at least one alphanumeric
        } else {
            return false;
        }
    }
    !first && !id.ends_with('-') && !id.ends_with('_')
}

/// Timestamps are caller-supplied so transitions are deterministic and testable.
pub fn is_safe_at(at: &str) -> bool {
    if at.len() < 4 || at.len() > 40 {
        return false;
    }
    at.chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | ':' | '.' | '+' | 'Z' | 'T'))
}

fn safe_text(s: &str, max: usize) -> Result<&str> {
    if s.len() > max || s.chars().any(|c| c.is_control()) {
        return Err(err("text field is empty, too long, or contains control characters"));
    }
    Ok(s)
}

fn safe_actor(actor: &str) -> Result<&str> {
    let s = safe_text(actor, MAX_ID_LEN)?;
    if s.trim().is_empty() {
        return Err(err("actor must not be empty"));
    }
    Ok(s)
}

/// Resolve a project-relative path without ever following a symlink or leaving
/// the canonical project root. Only simple, safe filename characters accepted.
fn safe_project_path(root: &Path, rel: &str) -> Result<PathBuf> {
    if rel.is_empty() || rel.starts_with('/') || rel.contains('\\') || Path::new(rel).is_absolute() {
        return Err(err("absolute paths are not allowed"));
    }
    let canon = fs::canonicalize(root).map_err(|_| err("project root does not exist"))?;
    if !canon.is_dir() {
        return Err(err("project root is not a directory"));
    }
    let mut cur = canon.clone();
    for part in rel.split('/') {
        if part.is_empty() || part == "." || part == ".." {
            return Err(err("path traversal is not allowed"));
        }
        if !part
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
        {
            return Err(err("unsafe path component"));
        }
        cur.push(part);
        if let Ok(md) = fs::symlink_metadata(&cur) {
            if md.file_type().is_symlink() {
                return Err(err("symlinked paths are not allowed"));
            }
        }
    }
    if !cur.starts_with(&canon) {
        return Err(err("path escapes the project root"));
    }
    Ok(cur)
}

/// Stable, content-derived request ID (no randomness, no clock).
pub fn derive_request_id(actor: &str, tool_id: &str, at: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(b"openro-tool-acquire-v1\0");
    hasher.update(actor.as_bytes());
    hasher.update(b"\0");
    hasher.update(tool_id.as_bytes());
    hasher.update(b"\0");
    hasher.update(at.as_bytes());
    let digest = hasher.finalize();
    let mut out = String::with_capacity(32);
    for b in digest.iter().take(16) {
        out.push_str(&format!("{:02x}", b));
    }
    out
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum AcquireState {
    Requested,
    Installing,
    Building,
    Ready,
    Rejected,
}

impl AcquireState {
    pub fn as_str(self) -> &'static str {
        match self {
            AcquireState::Requested => "requested",
            AcquireState::Installing => "installing",
            AcquireState::Building => "building",
            AcquireState::Ready => "ready",
            AcquireState::Rejected => "rejected",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Decision {
    Install,
    Build,
    Approve,
    Reject,
}

impl Decision {
    pub fn as_str(self) -> &'static str {
        match self {
            Decision::Install => "install",
            Decision::Build => "build",
            Decision::Approve => "approve",
            Decision::Reject => "reject",
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AuditEntry {
    pub at: String,
    pub actor: String,
    pub reason: String,
    pub decision: Option<Decision>,
    pub from: AcquireState,
    pub to: AcquireState,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AcquireRequest {
    pub tool_id: String,
    pub actor: String,
    pub at: String,
    /// Optional stable ID. When omitted it is derived from actor/tool/time.
    pub request_id: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AcquireRecord {
    pub request_id: String,
    pub tool_id: String,
    pub requested_by: String,
    pub requested_at: String,
    pub allow_listed: bool,
    pub tool_version: Option<String>,
    pub tool_summary: String,
    pub tool_category: String,
    pub state: AcquireState,
    pub require_approval: bool,
    pub approved_by: Option<String>,
    pub reject_reason: Option<String>,
    pub artifacts: Vec<String>,
    pub audit: Vec<AuditEntry>,
}

/// An allow-listed tool. Unknown fields (including token/secret/command) are
/// rejected at parse time: the manifest is declarative data only.
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ToolEntry {
    pub id: String,
    pub version: String,
    #[serde(default)]
    pub category: String,
    #[serde(default)]
    pub summary: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ToolManifest {
    pub version: u32,
    pub tools: Vec<ToolEntry>,
}

fn audit(actor: &str, at: &str, reason: &str, decision: Option<Decision>, from: AcquireState, to: AcquireState) -> AuditEntry {
    AuditEntry {
        at: at.to_string(),
        actor: actor.to_string(),
        reason: reason.to_string(),
        decision,
        from,
        to,
    }
}

pub fn record_path(root: &Path, request_id: &str) -> Result<PathBuf> {
    if !is_safe_id(request_id) {
        return Err(err("invalid request id"));
    }
    safe_project_path(root, &format!("{}/{}.json", ACQUIRE_DIR_REL, request_id))
}

/// Read a project-local library manifest. manifest_rel must be relative to
/// root; absolute paths, traversal, symlinks, unknown fields (secrets,
/// scripts, commands) and oversized files are rejected.
pub fn load_manifest(root: &Path, manifest_rel: &str) -> Result<ToolManifest> {
    let path = safe_project_path(root, manifest_rel)?;
    let md = fs::metadata(&path).map_err(|_| err("library manifest not found"))?;
    if md.len() > MAX_MANIFEST_BYTES {
        return Err(err("library manifest is too large"));
    }
    let bytes = fs::read(&path)?;
    let manifest: ToolManifest = serde_json::from_slice(&bytes)?;
    if manifest.tools.len() > MAX_TOOLS {
        return Err(err("library manifest has too many tools"));
    }
    let mut seen: Vec<&str> = Vec::new();
    for tool in &manifest.tools {
        if !is_safe_id(&tool.id) {
            return Err(err("manifest tool id is unsafe"));
        }
        if seen.contains(&tool.id.as_str()) {
            return Err(err("manifest has a duplicate tool id"));
        }
        seen.push(&tool.id);
        safe_text(&tool.version, 32)?;
        safe_text(&tool.category, MAX_TEXT_LEN)?;
        safe_text(&tool.summary, MAX_TEXT_LEN)?;
    }
    Ok(manifest)
}

fn write_record(root: &Path, rec: &AcquireRecord) -> Result<()> {
    let path = record_path(root, &rec.request_id)?;
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let bytes = serde_json::to_vec_pretty(rec)?;
    fs::write(path, bytes)?;
    Ok(())
}

pub fn load_record(root: &Path, request_id: &str) -> Result<AcquireRecord> {
    let path = record_path(root, request_id)?;
    let md = fs::metadata(&path).map_err(|_| err("tool request not found"))?;
    if md.len() > MAX_RECORD_BYTES {
        return Err(err("tool request record is too large"));
    }
    let rec: AcquireRecord = serde_json::from_slice(&fs::read(&path)?)?;
    if rec.request_id != request_id {
        return Err(err("tool request id mismatch"));
    }
    Ok(rec)
}

/// Open a request. Replaying the same request ID returns the stored record
/// unchanged, so no side effect is ever duplicated.
pub fn start(root: &Path, request: &AcquireRequest, manifest: &ToolManifest) -> Result<AcquireRecord> {
    let tool_id = request.tool_id.as_str();
    if !is_safe_id(tool_id) {
        return Err(err("tool id must be a short, safe identifier"));
    }
    let actor = safe_actor(&request.actor)?;
    if !is_safe_at(&request.at) {
        return Err(err("invalid timestamp"));
    }
    let request_id = match &request.request_id {
        Some(id) => {
            if !is_safe_id(id) {
                return Err(err("invalid request id"));
            }
            id.clone()
        }
        None => derive_request_id(actor, tool_id, &request.at),
    };
    if let Ok(existing) = load_record(root, &request_id) {
        return Ok(existing);
    }
    let found = manifest.tools.iter().find(|t| t.id == tool_id);
    let rec = AcquireRecord {
        request_id,
        tool_id: tool_id.to_string(),
        requested_by: actor.to_string(),
        requested_at: request.at.clone(),
        allow_listed: found.is_some(),
        tool_version: found.map(|t| t.version.clone()),
        tool_summary: found.map(|t| t.summary.clone()).unwrap_or_default(),
        tool_category: found.map(|t| t.category.clone()).unwrap_or_default(),
        state: AcquireState::Requested,
        require_approval: false,
        approved_by: None,
        reject_reason: None,
        artifacts: Vec::new(),
        audit: vec![audit(
            actor,
            &request.at,
            "tool request opened",
            None,
            AcquireState::Requested,
            AcquireState::Requested,
        )],
    };
    write_record(root, &rec)?;
    Ok(rec)
}

fn next_artifact(root: &Path, dir_rel: &str, stem: &str, kind: &str) -> Result<(String, PathBuf)> {
    let dir = safe_project_path(root, dir_rel)?;
    if !dir.exists() {
        fs::create_dir_all(&dir)?;
    }
    let prefix = format!("{}.{}.v", stem, kind);
    let mut max = 0u32;
    for entry in fs::read_dir(&dir)? {
        let entry = entry?;
        let name = entry.file_name().to_string_lossy().into_owned();
        if let Some(rest) = name.strip_prefix(&prefix).and_then(|r| r.strip_suffix(".json")) {
            if let Ok(n) = rest.parse::<u32>() {
                max = max.max(n);
            }
        }
    }
    let version = max + 1;
    let filename = format!("{}{:04}.json", prefix, version);
    let path = safe_project_path(root, &format!("{}/{}", dir_rel, filename))?;
    Ok((filename, path))
}

fn write_new_json(path: &Path, value: &Value) -> Result<()> {
    let mut file: File = OpenOptions::new().write(true).create_new(true).open(path)?;
    file.write_all(&serde_json::to_vec_pretty(value)?)?;
    Ok(())
}

fn install_record(rec: &AcquireRecord, actor: &str, at: &str, reason: &str) -> Value {
    json!({
        "schema_version": 1,
        "request_id": rec.request_id,
        "tool_id": rec.tool_id,
        "version": rec.tool_version,
        "route": "install",
        "source": "allow-listed library manifest",
        "network": false,
        "shell": false,
        "executed": false,
        "actor": actor,
        "at": at,
        "reason": reason,
    })
}

fn draft_record(rec: &AcquireRecord, actor: &str, at: &str, reason: &str) -> Value {
    json!({
        "schema_version": 1,
        "request_id": rec.request_id,
        "tool_id": rec.tool_id,
        "status": "draft",
        "route": "build",
        "spec": { "summary": rec.tool_summary, "category": rec.tool_category },
        "execute": false,
        "compile": false,
        "network": false,
        "shell": false,
        "needs_approval": true,
        "actor": actor,
        "at": at,
        "reason": reason,
    })
}

/// Apply one explicit decision. Every transition is recorded with actor,
/// timestamp and reason. Same (decision, actor, timestamp) replay is a no-op.
pub fn decide(root: &Path, request_id: &str, decision: Decision, actor: &str, at: &str, reason: &str) -> Result<AcquireRecord> {
    if !is_safe_id(request_id) {
        return Err(err("invalid request id"));
    }
    let actor = safe_actor(actor)?;
    if !is_safe_at(at) {
        return Err(err("invalid timestamp"));
    }
    let reason = safe_text(reason, MAX_TEXT_LEN)?;
    let mut rec = load_record(root, request_id)?;

    let replay = rec.audit.iter().any(|e| {
        e.actor == actor && e.at == at && e.decision == Some(decision)
    });
    if replay {
        return Ok(rec);
    }

    match (rec.state, decision) {
        (AcquireState::Requested, Decision::Install) => {
            if !rec.allow_listed {
                return Err(err("tool is not in the allow-listed library; build a draft instead"));
            }
            rec.state = AcquireState::Installing;
            rec.audit.push(audit(actor, at, reason, Some(decision), AcquireState::Requested, AcquireState::Installing));
            let (filename, path) = next_artifact(root, ACQUIRE_DIR_REL, request_id, "install")?;
            write_new_json(&path, &install_record(&rec, actor, at, reason))?;
            rec.artifacts.push(filename);
            rec.state = AcquireState::Ready;
            rec.audit.push(audit(actor, at, "allow-listed install record written", None, AcquireState::Installing, AcquireState::Ready));
        }
        (AcquireState::Requested, Decision::Build) => {
            if rec.allow_listed {
                return Err(err("allow-listed tools are installed, not drafted"));
            }
            let (filename, path) = next_artifact(root, ACQUIRE_DIR_REL, request_id, "draft")?;
            write_new_json(&path, &draft_record(&rec, actor, at, reason))?;
            rec.artifacts.push(filename);
            rec.state = AcquireState::Building;
            rec.require_approval = true;
            rec.audit.push(audit(actor, at, reason, Some(decision), AcquireState::Requested, AcquireState::Building));
        }
        (AcquireState::Building, Decision::Approve) => {
            if reason.trim().is_empty() {
                return Err(err("approval requires an explicit reason"));
            }
            if actor == rec.requested_by && rec.approved_by.is_none() {
                return Err(err("a different actor must approve this draft"));
            }
            rec.approved_by = Some(actor.to_string());
            rec.state = AcquireState::Ready;
            rec.require_approval = false;
            rec.audit.push(audit(actor, at, reason, Some(decision), AcquireState::Building, AcquireState::Ready));
        }
        (AcquireState::Requested, Decision::Reject)
        | (AcquireState::Installing, Decision::Reject)
        | (AcquireState::Building, Decision::Reject) => {
            let from = rec.state;
            rec.reject_reason = Some(reason.to_string());
            rec.state = AcquireState::Rejected;
            rec.require_approval = false;
            rec.audit.push(audit(actor, at, reason, Some(decision), from, AcquireState::Rejected));
        }
        (AcquireState::Ready, _) => return Err(err("request is already resolved; no further transitions")),
        (AcquireState::Rejected, _) => return Err(err("request is rejected and terminal")),
        _ => return Err(err("invalid transition for this state")),
    }

    write_record(root, &rec)?;
    Ok(rec)
}

/// Convenience: open a request and immediately apply a decision.
pub fn acquire(
    root: &Path,
    request: &AcquireRequest,
    manifest: &ToolManifest,
    decision: Decision,
    actor: &str,
    at: &str,
    reason: &str,
) -> Result<AcquireRecord> {
    let opened = start(root, request, manifest)?;
    decide(root, &opened.request_id, decision, actor, at, reason)
}
