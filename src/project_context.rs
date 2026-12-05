//! Read-only synthesized project context (`<project>/.openro/context/*.md`).
//!
//! Deterministically mines `scene/scene_graph.json`, `taste.dna.json`, workspace
//! Luau scripts, contracts, assets, and snapshots into five secret-scrubbed,
//! `0600`-permissioned Markdown files written atomically. Chat and swarm turns
//! read these files read-only and never mutate them mid-turn.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::BTreeSet;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

pub const CONTEXT_DIR_REL: &str = ".openro/context";
pub const DECISIONS_FILE_REL: &str = ".openro/decisions.json";

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct DesignPrecedent {
    pub id: String,
    pub category: String,
    pub title: String,
    pub rationale: String,
    #[serde(default)]
    pub rule: String,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub created_at_ms: u64,
}

pub const CONTEXT_FILES: &[&str] = &[
    "game-brief.md",
    "systems.md",
    "assets.md",
    "decisions.md",
    "craft-standards.md",
];

static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ContextFileEntry {
    pub name: String,
    pub uri: String,
    pub present: bool,
    pub bytes: usize,
    pub content: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ContextSnapshot {
    pub project_id: String,
    pub context_dir: String,
    pub read_only: bool,
    pub synthesized: bool,
    pub secret_findings: usize,
    pub files: Vec<ContextFileEntry>,
}

impl ContextSnapshot {
    pub fn to_json(&self) -> Value {
        json!({
            "ok": true,
            "project_id": self.project_id,
            "context_dir": self.context_dir,
            "read_only": self.read_only,
            "synthesized": self.synthesized,
            "secret_findings": self.secret_findings,
            "files": self.files,
        })
    }
}

/// Validate a context file name against the fixed allowlist (rejects traversal and symlinks).
pub fn is_valid_context_filename(name: &str) -> bool {
    !name.is_empty()
        && !name.contains('/')
        && !name.contains('\\')
        && !name.contains("..")
        && !name.contains('\0')
        && CONTEXT_FILES.contains(&name)
}

/// Canonical `openro://project/<id>/context/<file>` URI for a project context file.
pub fn context_resource_uri(project_id: &str, file_name: &str) -> String {
    format!("openro://project/{project_id}/context/{file_name}")
}

/// Scrub explicit secrets plus common token/cookie patterns from synthesized text.
pub fn scrub_context_text(text: &str, extra_secrets: &[&str]) -> String {
    let mut out = crate::secrets::scrub(text, extra_secrets);
    for prefix in [
        "sk-ant-",
        "sk-proj-",
        "sk-",
        "AIza",
        "ghp_",
        "gho_",
        "github_pat_",
        "xoxb-",
        "xoxp-",
        "rblx_oc_",
    ] {
        out = redact_prefixed_tokens(&out, prefix, 14);
    }
    for header in ["Bearer ", "bearer ", "Authorization: Bot ", ".ROBLOSECURITY=", "x-api-key="] {
        out = redact_after_marker(&out, header);
    }
    out
}

fn is_token_char(c: char) -> bool {
    c.is_ascii_alphanumeric() || matches!(c, '_' | '-' | '.' | '+' | '/' | '=')
}

fn redact_prefixed_tokens(text: &str, prefix: &str, min_len: usize) -> String {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(idx) = rest.find(prefix) {
        let before_ok = idx == 0
            || !rest[..idx]
                .chars()
                .next_back()
                .is_some_and(|c| c.is_ascii_alphanumeric() || c == '_');
        if !before_ok {
            let split = idx + prefix.len();
            out.push_str(&rest[..split]);
            rest = &rest[split..];
            continue;
        }
        let after = &rest[idx..];
        let tok_len = after
            .char_indices()
            .take_while(|(_, c)| is_token_char(*c))
            .last()
            .map(|(i, c)| i + c.len_utf8())
            .unwrap_or(0);
        if tok_len >= min_len {
            out.push_str(&rest[..idx]);
            out.push_str("••••");
            rest = &rest[idx + tok_len..];
        } else {
            let split = idx + prefix.len();
            out.push_str(&rest[..split]);
            rest = &rest[split..];
        }
    }
    out.push_str(rest);
    out
}

fn redact_after_marker(text: &str, marker: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(idx) = rest.find(marker) {
        let start = idx + marker.len();
        out.push_str(&rest[..start]);
        let after = &rest[start..];
        let tok_len = after
            .char_indices()
            .take_while(|(_, c)| is_token_char(*c))
            .last()
            .map(|(i, c)| i + c.len_utf8())
            .unwrap_or(0);
        if tok_len >= 8 {
            out.push_str("••••");
            rest = &rest[start + tok_len..];
        } else {
            rest = after;
        }
    }
    out.push_str(rest);
    out
}

fn has_remaining_secret(text: &str, extra_secrets: &[&str]) -> usize {
    let mut hits = 0usize;
    for s in extra_secrets.iter().filter(|s| s.len() >= 6) {
        if text.contains(s) {
            hits += 1;
        }
    }
    for marker in ["AIza", "ghp_", "github_pat_", ".ROBLOSECURITY="] {
        if text.contains(marker) {
            hits += 1;
        }
    }
    hits
}

fn ensure_private_dir(dir: &Path) -> Result<(), String> {
    if let Ok(meta) = std::fs::symlink_metadata(dir) {
        if meta.file_type().is_symlink() {
            return Err(format!("refusing symlink context directory {}", dir.display()));
        }
    }
    std::fs::create_dir_all(dir).map_err(|e| format!("create context dir: {e}"))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700))
            .map_err(|e| format!("chmod context dir: {e}"))?;
    }
    Ok(())
}

fn write_private_atomic(path: &Path, content: &[u8]) -> Result<(), String> {
    if let Ok(meta) = std::fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() {
            return Err(format!("refusing symlink context file {}", path.display()));
        }
    }
    let parent = path
        .parent()
        .ok_or_else(|| "context file missing parent".to_string())?;
    ensure_private_dir(parent)?;
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let fname = path
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("context");
    let tmp = parent.join(format!(".{fname}.tmp.{}.{seq}", std::process::id()));
    #[cfg(unix)]
    let open_res = {
        use std::os::unix::fs::OpenOptionsExt;
        std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&tmp)
    };
    #[cfg(not(unix))]
    let open_res = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp);
    let mut f = open_res.map_err(|e| format!("create temp context file: {e}"))?;
    if let Err(e) = f.write_all(content).and_then(|_| f.flush()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("write temp context file: {e}"));
    }
    drop(f);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
    }
    std::fs::rename(&tmp, path).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("rename context file: {e}")
    })
}

fn read_json_opt(path: &Path) -> Option<Value> {
    let raw = std::fs::read_to_string(path).ok()?;
    serde_json::from_str::<Value>(&raw).ok()
}

fn collect_files_with_ext(
    root: &Path,
    cur: &Path,
    exts: &[&str],
    out: &mut Vec<PathBuf>,
    limit: usize,
) {
    if out.len() >= limit {
        return;
    }
    let Ok(rd) = std::fs::read_dir(cur) else {
        return;
    };
    let mut entries: Vec<PathBuf> = rd.filter_map(Result::ok).map(|e| e.path()).collect();
    entries.sort();
    for p in entries {
        if out.len() >= limit {
            break;
        }
        let Ok(meta) = std::fs::symlink_metadata(&p) else {
            continue;
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        let name = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if meta.is_dir() {
            if matches!(
                name,
                ".git" | ".openro" | ".harness" | "node_modules" | "target" | "build" | "Packages" | "DevPackages"
            ) {
                continue;
            }
            collect_files_with_ext(root, &p, exts, out, limit);
        } else if meta.is_file() {
            let lower = name.to_ascii_lowercase();
            if exts.iter().any(|ext| lower.ends_with(ext)) {
                if let Ok(rel) = p.strip_prefix(root) {
                    out.push(rel.to_path_buf());
                }
            }
        }
    }
}

fn detect_luau_apis(src: &str) -> Vec<&'static str> {
    let checks = [
        ("DataStoreService", "DataStoreService"),
        ("RemoteEvent", "RemoteEvent"),
        ("RemoteFunction", "RemoteFunction"),
        ("CollectionService", "CollectionService"),
        ("MarketplaceService", "MarketplaceService"),
        ("RunService", "RunService"),
        ("TweenService", "TweenService"),
        ("UserInputService", "UserInputService"),
        ("BindToClose", "BindToClose"),
    ];
    let mut found = Vec::new();
    for (needle, label) in checks {
        if src.contains(needle) {
            found.push(label);
        }
    }
    found
}

fn synthesize_game_brief(project_id: &str, project_dir: &Path, snapshots: &[Value]) -> String {
    let manifest = read_json_opt(&project_dir.join("openro.project.json"));
    let rojo = read_json_opt(&project_dir.join("default.project.json"));
    let spec = read_json_opt(&project_dir.join(".openro/game-spec.json"));
    let scene_doc = read_json_opt(&project_dir.join("scene/scene_graph.json"));

    let name = manifest
        .as_ref()
        .and_then(|v| v.get("name"))
        .and_then(Value::as_str)
        .or_else(|| rojo.as_ref().and_then(|v| v.get("name")).and_then(Value::as_str))
        .unwrap_or(project_id);

    let genre = spec
        .as_ref()
        .and_then(|v| v.get("genre"))
        .and_then(Value::as_str)
        .unwrap_or("unspecified");
    let realm = scene_doc
        .as_ref()
        .and_then(|v| v.get("realm"))
        .and_then(Value::as_str)
        .or_else(|| spec.as_ref().and_then(|v| v.get("realm")).and_then(Value::as_str))
        .unwrap_or("unspecified");
    let summary = spec
        .as_ref()
        .and_then(|v| v.get("summary").or_else(|| v.get("goal")))
        .and_then(Value::as_str)
        .unwrap_or("Roblox experience managed in Open-Ro Studio.");

    let mut lines = vec![
        format!("# Game Brief: {name}"),
        String::new(),
        format!("- **Project ID:** `{project_id}`"),
        format!("- **Genre:** `{genre}`"),
        format!("- **World Realm:** `{realm}`"),
        format!("- **Summary:** {summary}"),
        format!("- **Snapshot Count:** {}", snapshots.len()),
        String::new(),
    ];

    if let Some(scene) = &scene_doc {
        let nodes = scene.get("nodes").and_then(Value::as_array).map(|a| a.len()).unwrap_or(0);
        let landmark = scene
            .get("nodes")
            .and_then(Value::as_array)
            .and_then(|arr| {
                arr.iter().find(|n| {
                    n.get("role").and_then(Value::as_str) == Some("hero_focal_landmark")
                })
            })
            .and_then(|n| n.get("name").or_else(|| n.get("id")).and_then(Value::as_str))
            .unwrap_or("none");
        let spawn = scene
            .get("spawn_position")
            .or_else(|| scene.get("spawn"))
            .map(|v| v.to_string())
            .unwrap_or_else(|| "default".to_string());
        lines.push("## Scene Graph Overview".to_string());
        lines.push(format!("- Nodes: {nodes}"));
        lines.push(format!("- Hero Focal Landmark: `{landmark}`"));
        lines.push(format!("- Spawn Anchor: `{spawn}`"));
        lines.push(String::new());
    }

    if let Some(bars) = spec
        .as_ref()
        .and_then(|v| v.get("quality_bars"))
        .and_then(Value::as_array)
    {
        let items: Vec<&str> = bars.iter().filter_map(Value::as_str).collect();
        if !items.is_empty() {
            lines.push("## Quality Bars".to_string());
            for item in items {
                lines.push(format!("- {item}"));
            }
            lines.push(String::new());
        }
    }

    lines.join("\n")
}

fn synthesize_systems(project_dir: &Path) -> String {
    let mut scripts = Vec::new();
    collect_files_with_ext(project_dir, project_dir, &[".luau", ".lua"], &mut scripts, 200);
    let contract = read_json_opt(&project_dir.join(".harness/contract.json"));

    let mut lines = vec![
        "# Workspace Systems & Luau Scripts".to_string(),
        String::new(),
        format!("- **Discovered Luau Scripts:** {}", scripts.len()),
        String::new(),
    ];

    let mut api_set = BTreeSet::new();
    if scripts.is_empty() {
        lines.push("No Luau scripts found in the project folder yet.".to_string());
    } else {
        lines.push("## Script Inventory".to_string());
        for rel in &scripts {
            let rel_str = rel.to_string_lossy().replace('\\', "/");
            let full = project_dir.join(rel);
            let src = std::fs::read_to_string(&full).unwrap_or_default();
            let line_count = src.lines().count();
            let apis = detect_luau_apis(&src);
            for a in &apis {
                api_set.insert(*a);
            }
            if apis.is_empty() {
                lines.push(format!("- `{rel_str}` ({line_count} lines)"));
            } else {
                lines.push(format!(
                    "- `{rel_str}` ({line_count} lines) — uses {}",
                    apis.join(", ")
                ));
            }
        }
    }
    lines.push(String::new());

    if !api_set.is_empty() {
        lines.push("## Roblox Services & Patterns Detected".to_string());
        for api in api_set {
            lines.push(format!("- `{api}`"));
        }
        lines.push(String::new());
    }

    if let Some(features) = contract
        .as_ref()
        .and_then(|c| c.get("features"))
        .and_then(Value::as_array)
    {
        lines.push("## Contract Features".to_string());
        for f in features {
            let id = f.get("id").and_then(Value::as_str).unwrap_or("feature");
            let title = f
                .get("title")
                .or_else(|| f.get("description"))
                .and_then(Value::as_str)
                .unwrap_or("");
            let status = f
                .get("status")
                .and_then(Value::as_str)
                .unwrap_or("pending");
            lines.push(format!("- `{id}` [{status}] {title}"));
        }
        lines.push(String::new());
    }

    lines.join("\n")
}

fn synthesize_assets(project_dir: &Path) -> String {
    let mut asset_files = Vec::new();
    collect_files_with_ext(
        project_dir,
        project_dir,
        &[".glb", ".gltf", ".obj", ".fbx", ".png", ".jpg", ".webp", ".wav", ".ogg", ".mp3"],
        &mut asset_files,
        200,
    );
    let mesh_manifest = read_json_opt(&project_dir.join("assets/meshes/manifest.json"));
    let assets_lock = read_json_opt(&project_dir.join("assets.lock.json"));
    let local_index = read_json_opt(&project_dir.join(".openro/local-asset-index.json"));

    let mut lines = vec![
        "# Project Assets & Provenance".to_string(),
        String::new(),
        format!("- **Asset Files Discovered:** {}", asset_files.len()),
        format!(
            "- **Mesh Manifest Present:** {}",
            if mesh_manifest.is_some() { "yes" } else { "no" }
        ),
        format!(
            "- **Assets Lock Present:** {}",
            if assets_lock.is_some() { "yes" } else { "no" }
        ),
        format!(
            "- **Local Asset Index Present:** {}",
            if local_index.is_some() { "yes" } else { "no" }
        ),
        String::new(),
    ];

    if let Some(entries) = mesh_manifest
        .as_ref()
        .and_then(|v| v.get("meshes").or_else(|| v.get("assets")))
        .and_then(Value::as_array)
    {
        lines.push("## Mesh Manifest Entries".to_string());
        for item in entries.iter().take(40) {
            let id = item
                .get("id")
                .or_else(|| item.get("name"))
                .and_then(Value::as_str)
                .unwrap_or("mesh");
            let path = item.get("path").and_then(Value::as_str).unwrap_or("");
            lines.push(format!("- `{id}` {path}"));
        }
        lines.push(String::new());
    }

    if !asset_files.is_empty() {
        lines.push("## Asset Inventory".to_string());
        for rel in asset_files.iter().take(60) {
            lines.push(format!("- `{}`", rel.to_string_lossy().replace('\\', "/")));
        }
        lines.push(String::new());
    }

    lines.join("\n")
}

/// Load persisted structured design precedents read-only from `<project>/.openro/decisions.json`.
pub fn list_design_precedents(project_dir: &Path) -> Vec<DesignPrecedent> {
    let path = project_dir.join(DECISIONS_FILE_REL);
    let Ok(meta) = std::fs::symlink_metadata(&path) else {
        return Vec::new();
    };
    if meta.file_type().is_symlink() || !meta.is_file() {
        return Vec::new();
    }
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return Vec::new();
    };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else {
        return Vec::new();
    };
    val.get("decisions")
        .and_then(|d| serde_json::from_value::<Vec<DesignPrecedent>>(d.clone()).ok())
        .unwrap_or_default()
}

/// Record a secret-scrubbed design/art/gameplay precedent into `0600` `.openro/decisions.json`
/// and fold updated decisions into read-only `.openro/context/decisions.md`.
pub fn record_design_precedent(
    project_dir: &Path,
    body: &Value,
    snapshots: &[Value],
    extra_secrets: &[&str],
) -> Result<DesignPrecedent, String> {
    let title = body
        .get("title")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "missing non-empty 'title'".to_string())?;
    let rationale = body
        .get("rationale")
        .or_else(|| body.get("summary"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "missing non-empty 'rationale'".to_string())?;
    let raw_cat = body
        .get("category")
        .and_then(Value::as_str)
        .map(str::trim)
        .unwrap_or("design")
        .to_ascii_lowercase();
    let category = match raw_cat.as_str() {
        "design" | "art" | "gameplay" | "architecture" => raw_cat,
        _ => return Err("category must be design, art, gameplay, or architecture".to_string()),
    };
    let rule = body
        .get("rule")
        .and_then(Value::as_str)
        .map(str::trim)
        .unwrap_or("");
    let tags: Vec<String> = body
        .get("tags")
        .and_then(Value::as_array)
        .map(|a| {
            a.iter()
                .filter_map(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(|s| scrub_context_text(s, extra_secrets))
                .collect()
        })
        .unwrap_or_default();

    let mut list = list_design_precedents(project_dir);
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64;
    let id = format!("dec-{}", list.len() + 1);
    let item = DesignPrecedent {
        id,
        category,
        title: scrub_context_text(title, extra_secrets),
        rationale: scrub_context_text(rationale, extra_secrets),
        rule: scrub_context_text(rule, extra_secrets),
        tags,
        created_at_ms: ts,
    };
    list.insert(0, item.clone());

    let decisions_path = project_dir.join(DECISIONS_FILE_REL);
    let payload = serde_json::to_string_pretty(&json!({ "decisions": list }))
        .map_err(|e| format!("serialize decisions: {e}"))?;
    write_private_atomic(&decisions_path, payload.as_bytes())?;

    // Fold immediately into `.openro/context/decisions.md` (0600, secret-scrubbed)
    let md = scrub_context_text(&synthesize_decisions(project_dir, snapshots), extra_secrets);
    let ctx_dir = project_dir.join(CONTEXT_DIR_REL);
    ensure_private_dir(&ctx_dir)?;
    write_private_atomic(&ctx_dir.join("decisions.md"), md.as_bytes())?;

    Ok(item)
}

fn synthesize_decisions(project_dir: &Path, snapshots: &[Value]) -> String {
    let game_contract = read_json_opt(&project_dir.join(".openro/game_contract.json"));
    let precedents = list_design_precedents(project_dir);
    let mut lines = vec![
        "# Architecture Decisions & Snapshots".to_string(),
        String::new(),
    ];

    if !precedents.is_empty() {
        lines.push("## Studio Design Precedents".to_string());
        for p in &precedents {
            if p.rule.is_empty() {
                lines.push(format!("- `{}` [{}] **{}**: {}", p.id, p.category, p.title, p.rationale));
            } else {
                lines.push(format!(
                    "- `{}` [{}] **{}**: {} (Rule: {})",
                    p.id, p.category, p.title, p.rationale, p.rule
                ));
            }
        }
        lines.push(String::new());
    }

    if let Some(contract) = &game_contract {
        lines.push("## Game Contract".to_string());
        if let Some(title) = contract.get("title").and_then(Value::as_str) {
            lines.push(format!("- **Title:** {title}"));
        }
        if let Some(loop_desc) = contract.get("core_loop").and_then(Value::as_str) {
            lines.push(format!("- **Core Loop:** {loop_desc}"));
        }
        lines.push(String::new());
    }

    lines.push("## Recorded Snapshots".to_string());
    if snapshots.is_empty() {
        lines.push("- No place snapshots recorded yet.".to_string());
    } else {
        for snap in snapshots.iter().rev().take(12) {
            let id = snap.get("id").and_then(Value::as_str).unwrap_or("snap");
            let label = snap
                .get("label")
                .and_then(Value::as_str)
                .unwrap_or("Snapshot");
            let kind = snap.get("kind").and_then(Value::as_str).unwrap_or("manual");
            lines.push(format!("- `{id}` [{kind}] {label}"));
        }
    }
    lines.push(String::new());

    let evidence_path = project_dir.join(".openro/investigation/evidence.jsonl");
    if let Ok(raw) = std::fs::read_to_string(&evidence_path) {
        let recent: Vec<&str> = raw.lines().filter(|l| !l.trim().is_empty()).collect();
        if !recent.is_empty() {
            lines.push("## Investigation Evidence".to_string());
            for line in recent.iter().rev().take(8) {
                if let Ok(v) = serde_json::from_str::<Value>(line) {
                    let conf = v
                        .get("confidence")
                        .and_then(Value::as_str)
                        .unwrap_or("observed");
                    let sum = v.get("summary").and_then(Value::as_str).unwrap_or("");
                    if !sum.is_empty() {
                        lines.push(format!("- [{conf}] {sum}"));
                    }
                }
            }
            lines.push(String::new());
        }
    }

    let mut doc_files = Vec::new();
    let docs_dir = project_dir.join("docs");
    if docs_dir.is_dir() {
        collect_files_with_ext(project_dir, &docs_dir, &[".md"], &mut doc_files, 20);
    }
    if !doc_files.is_empty() {
        lines.push("## Project Docs".to_string());
        for rel in doc_files {
            lines.push(format!("- `{}`", rel.to_string_lossy().replace('\\', "/")));
        }
        lines.push(String::new());
    }

    lines.join("\n")
}

fn synthesize_craft_standards(project_id: &str, project_dir: &Path) -> String {
    let dna = crate::taste::load_or_baseline(project_dir, project_id);
    let mut ramp: Vec<String> = dna
        .typography
        .size_scale_px
        .iter()
        .map(|(k, v)| format!("{k}={v}px"))
        .collect();
    ramp.sort();

    let scene_status = match std::fs::read_to_string(project_dir.join("scene/scene_graph.json")) {
        Ok(raw) => match serde_json::from_str::<crate::scene_graph::SceneGraphDoc>(&raw) {
            Ok(doc) => {
                let audit = crate::scene_graph::audit_scene_graph_doc(&doc);
                let passed = audit.get("passed").and_then(Value::as_bool).unwrap_or(false);
                format!("present (audit passed={passed})")
            }
            Err(_) => "present (unparsed)".to_string(),
        },
        Err(_) => "not yet authored".to_string(),
    };

    let lines = vec![
        "# Craft & Studio Standards".to_string(),
        String::new(),
        "## Typography & UI Tokens (`taste.dna.json`)".to_string(),
        format!("- **Display Font:** `{}`", dna.typography.display_font),
        format!("- **Body Font:** `{}`", dna.typography.body_font),
        format!("- **Minimum Body Size:** {}px", dna.typography.min_body_px),
        format!("- **Minimum Hit Target:** {}px", dna.scale.min_hit_px),
        format!("- **Outline Stroke:** {}px", dna.typography.outline_px),
        format!("- **Type Ramp:** {}", ramp.join(", ")),
        String::new(),
        "## World & Scene Standards".to_string(),
        format!("- **Scene Graph:** {scene_status}"),
        "- Enforce >=35-stud unobstructed spawn sightline to the hero focal landmark and zero AABB overlaps.".to_string(),
        "- Zero `rbxassetid://0` placeholders; zero raw `TextSize` literals in client Luau.".to_string(),
        "- Server-authoritative RemoteEvent/RemoteFunction validation, `pcall` around `DataStoreService`, and `BindToClose` save hooks.".to_string(),
        String::new(),
    ];

    lines.join("\n")
}

/// Deterministically synthesize the 5 read-only Markdown context files under
/// `<project_dir>/.openro/context/` with `0600` permissions and secret scrubbing.
pub fn synthesize_project_context(
    project_id: &str,
    project_dir: &Path,
    snapshots: &[Value],
    extra_secrets: &[&str],
) -> Result<ContextSnapshot, String> {
    let ctx_dir = project_dir.join(CONTEXT_DIR_REL);
    ensure_private_dir(&ctx_dir)?;

    let contents = [
        ("game-brief.md", synthesize_game_brief(project_id, project_dir, snapshots)),
        ("systems.md", synthesize_systems(project_dir)),
        ("assets.md", synthesize_assets(project_dir)),
        ("decisions.md", synthesize_decisions(project_dir, snapshots)),
        ("craft-standards.md", synthesize_craft_standards(project_id, project_dir)),
    ];

    let mut entries = Vec::with_capacity(contents.len());
    let mut secret_findings = 0usize;

    for (name, raw_md) in contents {
        let scrubbed = scrub_context_text(&raw_md, extra_secrets);
        secret_findings += has_remaining_secret(&scrubbed, extra_secrets);
        let path = ctx_dir.join(name);
        write_private_atomic(&path, scrubbed.as_bytes())?;
        entries.push(ContextFileEntry {
            name: name.to_string(),
            uri: context_resource_uri(project_id, name),
            present: true,
            bytes: scrubbed.len(),
            content: scrubbed,
        });
    }

    let meta = json!({
        "project_id": project_id,
        "read_only": true,
        "secret_findings": secret_findings,
        "files": entries.iter().map(|e| json!({
            "name": e.name,
            "uri": e.uri,
            "bytes": e.bytes,
        })).collect::<Vec<_>>(),
    });
    write_private_atomic(
        &ctx_dir.join("meta.json"),
        serde_json::to_string_pretty(&meta)
            .map_err(|e| format!("serialize context meta: {e}"))?
            .as_bytes(),
    )?;

    Ok(ContextSnapshot {
        project_id: project_id.to_string(),
        context_dir: ctx_dir.to_string_lossy().into_owned(),
        read_only: true,
        synthesized: true,
        secret_findings,
        files: entries,
    })
}

/// Read the existing context snapshot read-only (never creates or mutates files).
pub fn read_project_context(project_id: &str, project_dir: &Path) -> ContextSnapshot {
    let ctx_dir = project_dir.join(CONTEXT_DIR_REL);
    let mut entries = Vec::with_capacity(CONTEXT_FILES.len());
    let mut any_present = false;
    for &name in CONTEXT_FILES {
        let content = read_context_file(project_dir, name).unwrap_or_default();
        let present = !content.is_empty() || ctx_dir.join(name).is_file();
        if present {
            any_present = true;
        }
        entries.push(ContextFileEntry {
            name: name.to_string(),
            uri: context_resource_uri(project_id, name),
            present,
            bytes: content.len(),
            content,
        });
    }
    ContextSnapshot {
        project_id: project_id.to_string(),
        context_dir: ctx_dir.to_string_lossy().into_owned(),
        read_only: true,
        synthesized: any_present,
        secret_findings: 0,
        files: entries,
    }
}

/// Read a single allowlisted context file strictly read-only, rejecting traversal or symlinks.
pub fn read_context_file(project_dir: &Path, file_name: &str) -> Result<String, String> {
    if !is_valid_context_filename(file_name) {
        return Err(format!("invalid context file '{file_name}'"));
    }
    let ctx_dir = project_dir.join(CONTEXT_DIR_REL);
    if let Ok(meta) = std::fs::symlink_metadata(&ctx_dir) {
        if meta.file_type().is_symlink() {
            return Err("refusing symlink context directory".to_string());
        }
    }
    let path = ctx_dir.join(file_name);
    let meta = std::fs::symlink_metadata(&path)
        .map_err(|_| format!("context file '{file_name}' has not been synthesized yet"))?;
    if meta.file_type().is_symlink() || !meta.is_file() {
        return Err(format!("refusing non-regular context file '{file_name}'"));
    }
    std::fs::read_to_string(&path).map_err(|e| format!("read '{file_name}': {e}"))
}

/// Read-only prompt bundle for chat/swarm turns. Never creates or modifies context files.
pub fn read_context_prompt_bundle(project_dir: &Path, max_chars: usize) -> String {
    let mut out = String::new();
    for &name in CONTEXT_FILES {
        let Ok(content) = read_context_file(project_dir, name) else {
            continue;
        };
        let trimmed = content.trim();
        if trimmed.is_empty() {
            continue;
        }
        let header = format!("\n[Read-Only Context: {name}]\n");
        if out.len() + header.len() >= max_chars {
            break;
        }
        out.push_str(&header);
        let remaining = max_chars.saturating_sub(out.len());
        let snippet: String = trimmed.chars().take(remaining).collect();
        out.push_str(&snippet);
        out.push('\n');
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn synthesize_scrubs_secrets_sets_0600_and_reads_read_only() {
        let root = crate::config::scratch_root().join(format!("openro-ctx-unit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let proj = root.join("sky-arena");
        std::fs::create_dir_all(proj.join("src/server")).unwrap();
        std::fs::create_dir_all(proj.join("scene")).unwrap();
        std::fs::write(
            proj.join("openro.project.json"),
            r#"{"name":"Sky Arena","version":1}"#,
        )
        .unwrap();
        std::fs::create_dir_all(proj.join(".openro")).unwrap();
        std::fs::write(
            proj.join(".openro/game-spec.json"),
            r#"{"genre":"arena","realm":"skyisland","summary":"Uses key sk-secret-1234567890abcdef and AIzaSyDummySecretValue12345"}"#,
        )
        .unwrap();
        std::fs::write(
            proj.join("src/server/Combat.luau"),
            "local DS = game:GetService('DataStoreService')\nlocal rem = Instance.new('RemoteEvent')\n",
        )
        .unwrap();
        std::fs::write(
            proj.join("scene/scene_graph.json"),
            r#"{"realm":"skyisland","nodes":[{"id":"landmark","role":"hero_focal_landmark"}]}"#,
        )
        .unwrap();

        let snap = synthesize_project_context(
            "sky-arena",
            &proj,
            &[json!({"id":"snap-1","label":"Initial place","kind":"manual"})],
            &["my-custom-opencloud-secret-999"],
        )
        .unwrap();

        assert!(snap.synthesized);
        assert!(snap.read_only);
        assert_eq!(snap.secret_findings, 0);
        assert_eq!(snap.files.len(), 5);

        let brief = read_context_file(&proj, "game-brief.md").unwrap();
        assert!(brief.contains("Sky Arena"));
        assert!(!brief.contains("sk-secret-1234567890abcdef"));
        assert!(!brief.contains("AIzaSyDummySecretValue12345"));
        assert!(brief.contains("••••"));

        let systems = read_context_file(&proj, "systems.md").unwrap();
        assert!(systems.contains("src/server/Combat.luau"));
        assert!(systems.contains("DataStoreService"));

        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            for f in CONTEXT_FILES {
                let mode = std::fs::metadata(proj.join(CONTEXT_DIR_REL).join(f))
                    .unwrap()
                    .permissions()
                    .mode()
                    & 0o777;
                assert_eq!(mode, 0o600, "context file {f} must be 0600");
            }
        }

        // Traversal rejected
        assert!(read_context_file(&proj, "../secrets").is_err());
        assert!(read_context_file(&proj, "game-brief.md/../../etc/passwd").is_err());

        let bundle = read_context_prompt_bundle(&proj, 8000);
        assert!(bundle.contains("[Read-Only Context: game-brief.md]"));
        let _ = std::fs::remove_dir_all(&root);
    }
}
