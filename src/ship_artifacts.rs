//! Standalone Ship dry-run artifact export (v1.50.1).
//!
//! Execution layer behind the Ship proposal/approval card: the agent drafts
//! the file plan, the user approves, then this module writes the versioned
//! files. It is never exposed as a manual setup form.
//! Writes real, versioned JSON files from dry-run inputs:
//! ops/liveops: release manifest, rollback snapshot, player patch notes
//! ops/ads: campaign plan, CPI/ROAS model, A/B creative pack draft
//!
//! Hard gates: a single recursive guard refuses any artifact with
//! spend_approved=true, public promotion enabled, or secret-like keys. Every
//! artifact is forced to spend_approved=false and promote_public=false. All
//! writes are confined to the project root: absolute paths, .. traversal,
//! symlinks and overwrites are rejected. Versions use an incrementing vNNNN
//! suffix, so repeated dry-runs never clobber an earlier file.

use serde::Serialize;
use serde_json::{json, Value};
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

pub const LIVEOPS_DIR_REL: &str = "ops/liveops";
pub const ADS_DIR_REL: &str = "ops/ads";
pub const MAX_INPUT_BYTES: usize = 64 * 1024;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ArtifactError(pub String);

impl fmt::Display for ArtifactError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for ArtifactError {}

impl From<std::io::Error> for ArtifactError {
    fn from(e: std::io::Error) -> Self {
        ArtifactError(format!("file operation failed: {}", e))
    }
}

impl From<serde_json::Error> for ArtifactError {
    fn from(e: serde_json::Error) -> Self {
        ArtifactError(format!("invalid JSON: {}", e))
    }
}

type Result<T> = std::result::Result<T, ArtifactError>;

fn err(msg: impl Into<String>) -> ArtifactError {
    ArtifactError(msg.into())
}

/// Resolve a project-relative path, refusing absolute paths, traversal,
/// unsafe characters and any symlink in the chain.
pub fn safe_project_path(root: &Path, rel: &str) -> Result<PathBuf> {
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

fn is_trueish(v: &Value) -> bool {
    match v {
        Value::Bool(true) => true,
        Value::String(s) => {
            let s = s.to_ascii_lowercase();
            matches!(s.as_str(), "true" | "yes" | "enabled" | "public" | "live")
        }
        _ => false,
    }
}

/// The single hard guard. Call this on a dry-run input AND on every artifact
/// before serialization. Any spend approval or public promotion fails closed.
pub fn guard_artifact(value: &Value) -> Result<()> {
    guard_value(value, "artifact")
}

fn guard_value(value: &Value, path: &str) -> Result<()> {
    match value {
        Value::Object(map) => {
            for (key, val) in map {
                let lower = key.to_ascii_lowercase();
                if matches!(
                    lower.as_str(),
                    "spend_approved"
                        | "promote_public"
                        | "public_promotion"
                        | "go_live"
                        | "live_submit"
                        | "publish_public"
                ) && is_trueish(val)
                {
                    return Err(err(format!("{}: {} must stay false in a dry run", path, key)));
                }
                if matches!(lower.as_str(), "visibility" | "visibility_default") && is_trueish(val) {
                    return Err(err(format!("{}: public visibility is not allowed in a dry run", path)));
                }
                if lower.contains("secret")
                    || lower.contains("token")
                    || lower.contains("password")
                    || lower.contains("credential")
                    || lower == "api_key"
                {
                    return Err(err(format!("{}: secret-like field {} is not allowed", path, key)));
                }
                guard_value(val, &format!("{}.{}", path, key))?;
            }
        }
        Value::Array(items) => {
            for (i, item) in items.iter().enumerate() {
                guard_value(item, &format!("{}[{}]", path, i))?;
            }
        }
        _ => {}
    }
    Ok(())
}

fn input_string(input: &Value, key: &str, default: &str, max: usize) -> Result<String> {
    match input.get(key) {
        None => Ok(default.to_string()),
        Some(Value::String(s)) if s.len() <= max && !s.chars().any(|c| c.is_control()) => Ok(s.clone()),
        Some(_) => Err(err(format!("{} must be a short plain string", key))),
    }
}

fn validate_version(version: &str) -> Result<()> {
    if version.is_empty()
        || version.len() > 32
        || version.contains("..")
        || !version
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err(err("version must be a short, safe identifier"));
    }
    Ok(())
}

#[derive(Clone, Debug, Serialize)]
pub struct ExportedFile {
    pub kind: String,
    pub path: String,
    pub version: u32,
    pub bytes: usize,
}

#[derive(Clone, Debug, Serialize)]
pub struct ExportReceipt {
    pub version: String,
    pub generated_at: String,
    pub actor: String,
    pub dry_run: bool,
    pub spend_approved: bool,
    pub promote_public: bool,
    pub files: Vec<ExportedFile>,
}

impl ExportReceipt {
    pub fn to_json(&self) -> Value {
        serde_json::to_value(self).unwrap_or_else(|_| json!({}))
    }
}

fn write_versioned(root: &Path, dir_rel: &str, stem: &str, value: &Value) -> Result<ExportedFile> {
    let dir = safe_project_path(root, dir_rel)?;
    if !dir.exists() {
        fs::create_dir_all(&dir)?;
    }
    let prefix = format!("{}.v", stem);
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
    let rel = format!("{}/{}{:04}.json", dir_rel, prefix, version);
    let path = safe_project_path(root, &rel)?;
    let bytes = serde_json::to_vec_pretty(value)?;
    let mut file: File = OpenOptions::new().write(true).create_new(true).open(&path)?;
    file.write_all(&bytes)?;
    Ok(ExportedFile {
        kind: stem.to_string(),
        path: rel,
        version,
        bytes: bytes.len(),
    })
}

fn artifact_fields(version: &str, at: &str, actor: &str) -> Value {
    json!({
        "schema_version": 1,
        "version": version,
        "generated_at": at,
        "actor": actor,
        "dry_run": true,
        "spend_approved": false,
        "promote_public": false,
        "public_promotion": false,
    })
}

fn merge(mut base: serde_json::Map<String, Value>, extra: Value) -> Value {
    if let Value::Object(map) = extra {
        for (k, v) in map {
            base.insert(k, v);
        }
    }
    Value::Object(base)
}

/// Export all six standalone artifacts. The input JSON object is guarded
/// first: any spend approval, public promotion, or secret-like field set to
/// an enabling value is rejected before a single file is written.
pub fn export_dry_run(root: &Path, input: &Value) -> Result<ExportReceipt> {
    guard_artifact(input)?;
    if !input.is_object() {
        return Err(err("dry-run input must be a JSON object"));
    }
    let raw = serde_json::to_string(input)?;
    if raw.len() > MAX_INPUT_BYTES {
        return Err(err("dry-run input is too large"));
    }
    let version = input_string(input, "version", "1.50.1", 32)?;
    validate_version(&version)?;
    let at = input_string(input, "at", "2026-01-01T00:00:00Z", 40)?;
    let actor = input_string(input, "actor", "owner", 64)?;
    if actor.trim().is_empty() {
        return Err(err("actor must not be empty"));
    }
    let notes = input_string(input, "notes", "Dry run only. No spend, no public promotion.", 2048)?;
    let output_dir = input_string(input, "output_dir", "ops", 64)?;
    let liveops_dir = format!("{}/liveops", output_dir);
    let ads_dir = format!("{}/ads", output_dir);
    // Validate both relative dirs before any write happens.
    safe_project_path(root, &liveops_dir)?;
    safe_project_path(root, &ads_dir)?;

    let fields = match artifact_fields(&version, &at, &actor) {
        Value::Object(map) => map,
        _ => unreachable!(),
    };

    let artifacts = vec![
        (
            liveops_dir.as_str(),
            "release-manifest",
            merge(fields.clone(), json!({
                "kind": "release_manifest",
                "release_id": format!("dryrun-{}", version),
                "visibility_default": "private",
                "stages": ["private", "canary"],
                "notes": notes,
            })),
        ),
        (
            liveops_dir.as_str(),
            "rollback-snapshot",
            merge(fields.clone(), json!({
                "kind": "rollback_snapshot",
                "strategy": "restore-last-version",
                "auto_rollback": false,
                "public_promotion": false,
            })),
        ),
        (
            liveops_dir.as_str(),
            "player-patch-notes",
            merge(fields.clone(), json!({
                "kind": "player_patch_notes",
                "audience": "private_test",
                "sections": [{ "title": "Changes", "items": [] }],
                "notes": notes,
            })),
        ),
        (
            ads_dir.as_str(),
            "campaign-plan",
            merge(fields.clone(), json!({
                "kind": "campaign_plan",
                "status": "draft",
                "channel": "experimental",
                "budget_cents": 0,
                "live_submit": false,
            })),
        ),
        (
            ads_dir.as_str(),
            "cpi-roas-model",
            merge(fields.clone(), json!({
                "kind": "cpi_roas_model",
                "currency": "robux",
                "cpi_estimate_robux": 0,
                "roas_target": 0,
                "inputs": {},
            })),
        ),
        (
            ads_dir.as_str(),
            "ab-creative-pack-draft",
            merge(fields, json!({
                "kind": "ab_creative_pack_draft",
                "status": "draft",
                "variants": [{ "id": "a", "status": "draft" }, { "id": "b", "status": "draft" }],
                "public_promotion": false,
            })),
        ),
    ];

    for (_dir, _stem, artifact) in &artifacts {
        guard_artifact(artifact)?;
    }
    let mut files = Vec::with_capacity(artifacts.len());
    for (dir, stem, artifact) in artifacts {
        files.push(write_versioned(root, dir, stem, &artifact)?);
    }
    Ok(ExportReceipt {
        version,
        generated_at: at,
        actor,
        dry_run: true,
        spend_approved: false,
        promote_public: false,
        files,
    })
}
