//! OpenRO v1.40.0 — Reference-Blended Sheet -> Image-to-3D -> Blender Polish.
//!
//! This module is the **pure core** of the Asset Forge. It owns an explicit
//! stage machine, prompt assembly, provider probing, tracked child processes,
//! provenance manifests and geometry QC. It does not know anything about HTTP;
//! the server wires it in with a thin wrapper (see `docs/ASSET-FORGE-v140.md`).
//!
//! Invariants enforced here:
//! * every illegal stage jump is an error, never a silent no-op;
//! * no work file is ever placed under `/tmp`;
//! * child processes are killed only by the exact PID this module spawned;
//! * prompts, manifests, logs and errors never carry provider credentials;
//! * the Blender pass uses the checked-in headless Python script, never a GUI.

use crate::opencloud::{now_iso, safe_rel, sha256_hex};
use crate::taste::Model3d;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::fs::File;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread::sleep;
use std::time::{Duration, Instant};

/// Schema tag written into every provenance manifest.
pub const FORGE_SCHEMA: &str = "openro-asset-forge/v1";
/// Project-relative root for all forge artifacts.
pub const FORGE_REL: &str = "art/forge";
/// Checked-in headless Blender polish script (embedded so the binary is standalone).
pub const POLISH_SCRIPT: &str = include_str!("bin/asset_forge_polish.py");
/// Default Blender executable. Override with `OPENRO_BLENDER_BIN`.
pub const DEFAULT_BLENDER: &str = "/usr/bin/blender";
/// Default local image-to-3D workspace. Override with `OPENRO_TRIPOSR_ROOT`.
pub fn default_triposr_root() -> PathBuf {
    crate::config::scratch_root().join("img2mesh")
}
/// Bounded timeout for the local image-to-3D process.
pub const MESH_TIMEOUT_SECS: u64 = 240;
/// Bounded timeout for one headless Blender polish run.
pub const POLISH_TIMEOUT_SECS: u64 = 300;
/// Default target span after scale normalisation (Roblox studs).
pub const DEFAULT_TARGET_SPAN: f64 = 2.0;
/// Default turntable angles.
pub const DEFAULT_ANGLES: [u32; 8] = [0, 45, 90, 135, 180, 225, 270, 315];
/// Provider identity recorded in the manifest.
pub const TRIPO_PROVIDER_VERSION: &str = "TripoSR-local-cpu-1";

// ---------------------------------------------------------------------------
// Stage machine
// ---------------------------------------------------------------------------

/// Explicit Asset Forge pipeline stages.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ForgeStage {
    Idle,
    Sheet,
    #[serde(rename = "image_to_3d")]
    ImageTo3D,
    #[serde(rename = "blender_polish")]
    BlenderPolish,
    Qc,
    Approved,
    Rejected,
}

impl ForgeStage {
    pub fn as_str(self) -> &'static str {
        match self {
            ForgeStage::Idle => "idle",
            ForgeStage::Sheet => "sheet",
            ForgeStage::ImageTo3D => "image_to_3d",
            ForgeStage::BlenderPolish => "blender_polish",
            ForgeStage::Qc => "qc",
            ForgeStage::Approved => "approved",
            ForgeStage::Rejected => "rejected",
        }
    }

    pub fn parse(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().replace('-', "_").as_str() {
            "idle" => Ok(ForgeStage::Idle),
            "sheet" => Ok(ForgeStage::Sheet),
            "image_to_3d" | "imagetoid3d" => Ok(ForgeStage::ImageTo3D),
            "blender_polish" | "polish" => Ok(ForgeStage::BlenderPolish),
            "qc" => Ok(ForgeStage::Qc),
            "approved" => Ok(ForgeStage::Approved),
            "rejected" => Ok(ForgeStage::Rejected),
            other => Err(format!("unknown forge stage '{other}'")),
        }
    }
}

/// The single source of truth for legal transitions. Both `plan_stage` and
/// `ensure_transition` read this table; a planted-bug check in the integration
/// test mutates a copy of it to prove the validator actually rejects bad jumps.
pub fn valid_transitions(from: ForgeStage) -> &'static [ForgeStage] {
    match from {
        ForgeStage::Idle => &[ForgeStage::Sheet],
        ForgeStage::Sheet => &[ForgeStage::ImageTo3D],
        ForgeStage::ImageTo3D => &[ForgeStage::BlenderPolish],
        ForgeStage::BlenderPolish => &[ForgeStage::Qc],
        ForgeStage::Qc => &[ForgeStage::Approved, ForgeStage::Rejected],
        ForgeStage::Rejected => &[ForgeStage::Sheet],
        ForgeStage::Approved => &[],
    }
}

/// Transition validator. Returns the natural next stage or a clear error.
///
/// `Approved` is terminal: a new asset must be started instead of reusing it.
pub fn plan_stage(stage: ForgeStage) -> Result<ForgeStage, String> {
    valid_transitions(stage).first().copied().ok_or_else(|| {
        format!(
            "stage {} is terminal; start a new asset instead",
            stage.as_str()
        )
    })
}

pub fn ensure_transition(from: ForgeStage, to: ForgeStage) -> Result<(), String> {
    if valid_transitions(from).contains(&to) {
        Ok(())
    } else {
        Err(format!(
            "invalid forge transition {} -> {}",
            from.as_str(),
            to.as_str()
        ))
    }
}

// ---------------------------------------------------------------------------
// Prompt assembly
// ---------------------------------------------------------------------------

fn redact_fragment(raw: &str, max_chars: usize) -> String {
    let mut clean = String::new();
    for ch in raw.chars() {
        if ch.is_control() && ch != '\n' && ch != '\t' {
            continue;
        }
        clean.push(ch);
    }
    let mut words: Vec<&str> = Vec::new();
    for word in clean.split_whitespace() {
        let lower = word.to_ascii_lowercase();
        let long_hex = word.len() >= 24 && word.chars().all(|c| c.is_ascii_hexdigit());
        let suspicious = lower.contains("api_key")
            || lower.contains("apikey")
            || lower.contains("secret")
            || lower.contains("password")
            || lower.contains("token=")
            || lower.contains("bearer ")
            || word.starts_with("sk-")
            || word.starts_with("aiza")
            || long_hex;
        words.push(if suspicious { "[redacted]" } else { word });
    }
    words.join(" ").chars().take(max_chars).collect()
}

fn string_field(tokens: &Value, keys: &[&str]) -> Option<String> {
    for k in keys {
        if let Some(s) = tokens.get(*k).and_then(Value::as_str) {
            let s = redact_fragment(s, 512);
            if !s.is_empty() {
                return Some(s);
            }
        }
    }
    None
}

fn list_field(tokens: &Value, key: &str) -> Vec<String> {
    let raw = match tokens.get(key) {
        Some(Value::Array(a)) => a
            .iter()
            .filter_map(Value::as_str)
            .map(|s| redact_fragment(s, 96))
            .collect::<Vec<_>>(),
        Some(Value::String(s)) => s
            .split([',', ';'])
            .map(|p| redact_fragment(p, 96))
            .collect(),
        _ => Vec::new(),
    };
    raw.into_iter().filter(|s| !s.is_empty()).take(12).collect()
}

fn validate_ref_path(raw: &str) -> Result<String, String> {
    if raw.starts_with('/') || raw.contains('\\') || raw.contains('\0') || raw.contains("..") {
        return Err(format!("invalid reference path '{raw}': use a project-relative path"));
    }
    if raw.starts_with("/tmp") || raw.starts_with("tmp/") {
        return Err("reference paths must not use /tmp".to_string());
    }
    Ok(redact_fragment(raw, 512))
}

fn dna_style_tokens(tokens: &Value) -> Vec<String> {
    let dna = tokens.get("dna").unwrap_or(tokens);
    let mut out = Vec::new();
    if let Some(mood) = string_field(dna, &["mood"]) {
        out.push(format!("lighting mood: {mood}"));
    }
    out.extend(list_field(dna, "style_tokens").into_iter().map(|s| format!("style: {s}")));
    if let Some(colors) = dna.get("color") {
        if let Some(palette) = colors.get("palette").and_then(Value::as_array) {
            let picked = palette
                .iter()
                .filter_map(Value::as_str)
                .take(8)
                .map(|s| redact_fragment(s, 16))
                .collect::<Vec<_>>();
            if !picked.is_empty() {
                out.push(format!("palette: {}", picked.join(", ")));
            }
        }
    }
    if let Some(m3) = dna.get("model3d") {
        for key in ["min_triangles", "min_bevel_ratio", "target_roughness"] {
            if let Some(v) = m3.get(key).and_then(Value::as_f64) {
                out.push(format!("{key}={v}"));
            }
        }
    }
    out.truncate(12);
    out
}

/// Assemble a precise, secret-free orthographic turnaround prompt.
///
/// `mode` is `character_sheet` or `prop_tool_sheet`. `tokens` may carry
/// `subject`, `meme`, `rig`, `base_sheet`, `dimensions`, `style_tokens`, and an
/// optional nested `dna` object (the project's `taste.dna.json` tokens).
/// `reference` is either a project-relative image path or a short text note.
pub fn build_sheet_prompt(
    mode: &str,
    tokens: &Value,
    reference: Option<&str>,
) -> Result<String, String> {
    let mode = mode.trim().to_ascii_lowercase();
    if mode != "character_sheet" && mode != "prop_tool_sheet" {
        return Err(format!(
            "unknown sheet mode '{mode}': expected character_sheet or prop_tool_sheet"
        ));
    }
    let tokens = if tokens.is_object() {
        tokens
    } else {
        return Err("sheet tokens must be a JSON object".to_string());
    };
    let ref_line = match reference.map(str::trim).filter(|s| !s.is_empty()) {
        Some(r) => {
            if r.ends_with(".png") || r.ends_with(".jpg") || r.ends_with(".jpeg") || r.contains('/') {
                format!("Reference image (project-relative): {}", validate_ref_path(r)?)
            } else {
                format!("Reference note: {}", redact_fragment(r, 512))
            }
        }
        None => "Reference: original design, no copyrighted source".to_string(),
    };

    let mut lines: Vec<String> = Vec::new();
    lines.push(format!("OpenRO Asset Forge — {mode} — orthographic turnaround sheet."));
    lines.push("Composition: one horizontal sheet with three equal cells, left FRONT, centre SIDE, right BACK. Identical scale, identical baseline, no perspective, no foreshortening.".to_string());
    lines.push("Background: clean neutral mid-grey (#808080), completely flat, no floor shadow, no gradient, no props, no text, no watermarks.".to_string());
    lines.push("Image-to-3D format: isolate a single object centred in each cell, keep silhouettes crisp and fully visible, keep the three views consistent so a single-image-to-3D generator can reconstruct it.".to_string());

    if mode == "character_sheet" {
        let rig = string_field(tokens, &["rig"]).unwrap_or_else(|| "R15".to_string());
        let rig = if rig.eq_ignore_ascii_case("r6") {
            "R6"
        } else {
            "R15"
        };
        let subject = string_field(tokens, &["subject", "character", "meme"])
            .unwrap_or_else(|| "an original stylized Roblox-safe character".to_string());
        lines.push(format!("Subject: {subject}. {ref_line}"));
        let base = string_field(tokens, &["base_sheet", "base_turnaround"])
            .map(|p| validate_ref_path(&p))
            .transpose()?;
        match base {
            Some(path) => lines.push(format!(
                "Base proportions: follow the bundled/project Roblox {rig} orthographic turnaround sheet at {path}; preserve front/side/back proportions and joint placement."
            )),
            None => lines.push(format!(
                "Base proportions: use the standard Roblox {rig} orthographic turnaround (front/side/back), blocky-but-sculpted limbs, 5-stud avatar height, consistent joint placement."
            )),
        }
        if let Some(meme) = string_field(tokens, &["meme"]) {
            lines.push(format!("Reference blending: keep the meme/character recognisable in silhouette only; translate it into an original toy-like design."));
            let _ = meme;
        }
        lines.push("Style: Roblox-safe stylized proportions, chunky toy forms, readable bevels, no realistic human anatomy, no photorealism, no gore, no logos, no copyrighted characters.".to_string());
    } else {
        let subject = string_field(tokens, &["subject", "prop", "tool", "map"])
            .unwrap_or_else(|| "an original stylized prop/tool".to_string());
        let dimensions = match tokens.get("dimensions") {
            Some(Value::Object(m)) => {
                let unit = string_field(tokens, &["unit"]).unwrap_or_else(|| "studs".to_string());
                let get = |k: &str| -> String {
                    m.get(k)
                        .and_then(|v| v.as_f64())
                        .map(|v| format!("{v}"))
                        .unwrap_or_else(|| "?".to_string())
                };
                let (w, d, h) = (get("width"), get("depth"), get("height"));
                format!(
                    "width {w} x depth {d} x height {h} {unit} ({w} x {d} x {h} {unit})"
                )
            }
            Some(Value::String(s)) => redact_fragment(s, 128),
            _ => "dimensions from taste.dna.json (Roblox studs, 1 stud = 1 unit)".to_string(),
        };
        lines.push(format!("Subject: {subject}. {ref_line}"));
        lines.push(format!("Target dimensions: {dimensions}. Keep the object axis-aligned and square to the frame."));
        let style = dna_style_tokens(tokens);
        if !style.is_empty() {
            lines.push(format!("Taste DNA tokens: {}.", style.join("; ")));
        }
        lines.push("Style: original chunky toy/tool design, clean bevels, arcade palette, no branded marks, no text decals, no copyrighted objects.".to_string());
    }

    lines.push("Output: one 1536x512 PNG, three cells exactly as described; no extra panels, no captions.".to_string());
    lines.push("Negative: realistic people, extra limbs, cropped silhouettes, perspective, coloured backgrounds, UI chrome, signature, watermark, API keys or other secret text.".to_string());
    Ok(lines.join("\n"))
}

// ---------------------------------------------------------------------------
// Provider probing and tracked process execution
// ---------------------------------------------------------------------------

/// Pluggable image-to-3D provider selection.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ImageTo3dProvider {
    /// Proven local CPU TripoSR path from the img2mesh spike.
    LocalTripoSr,
    /// Hosted provider plug point. Never enabled implicitly: it would require
    /// credentials and send owner art off-machine.
    Hosted,
}

impl ImageTo3dProvider {
    pub fn parse(raw: &str) -> Result<Self, String> {
        match raw.trim().to_ascii_lowercase().replace('-', "_").as_str() {
            "" | "local" | "triposr" | "tripo_cpu" | "local_tripo_sr" => Ok(Self::LocalTripoSr),
            "hosted" | "external" => Ok(Self::Hosted),
            other => Err(format!("unknown image-to-3D provider '{other}'")),
        }
    }

    pub fn as_str(self) -> &'static str {
        match self {
            Self::LocalTripoSr => "tripo-local-cpu",
            Self::Hosted => "hosted",
        }
    }
}

/// A validated, ready-to-run provider command.
#[derive(Clone, Debug)]
pub struct ProviderPlan {
    pub name: String,
    pub version: String,
    pub python: PathBuf,
    pub runner: PathBuf,
    pub model: String,
    pub root: PathBuf,
}

fn env_path(name: &str) -> Option<PathBuf> {
    std::env::var_os(name)
        .map(PathBuf::from)
        .filter(|p| !p.as_os_str().is_empty())
}

fn reject_tmp(path: &Path) -> Result<(), String> {
    let text = path.to_string_lossy();
    if text == "/tmp" || text.starts_with("/tmp/") {
        return Err(format!("work paths must not be inside /tmp: {text}"));
    }
    Ok(())
}

/// Probe the provider without spawning it. Missing pieces produce an honest
/// "provider unavailable" error instead of a fake mesh.
pub fn probe_provider(provider: ImageTo3dProvider) -> Result<ProviderPlan, String> {
    match provider {
        ImageTo3dProvider::Hosted => Err(
            "image-to-3D provider unavailable: hosted generation is not configured; use the local CPU TripoSR provider"
                .to_string(),
        ),
        ImageTo3dProvider::LocalTripoSr => {
            let root = env_path("OPENRO_TRIPOSR_ROOT").unwrap_or_else(default_triposr_root);
            reject_tmp(&root)?;
            let python = env_path("OPENRO_TRIPOSR_PYTHON").unwrap_or_else(|| root.join("venv/bin/python"));
            let runner = env_path("OPENRO_TRIPOSR_RUNNER").unwrap_or_else(|| root.join("TripoSR/run.py"));
            reject_tmp(&python)?;
            reject_tmp(&runner)?;
            if !python.is_file() {
                return Err(format!(
                    "image-to-3D provider unavailable: TripoSR python not found at {}",
                    python.display()
                ));
            }
            if !runner.is_file() {
                return Err(format!(
                    "image-to-3D provider unavailable: TripoSR runner not found at {}",
                    runner.display()
                ));
            }
            let model = std::env::var("OPENRO_TRIPOSR_MODEL")
                .ok()
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| "stabilityai/TripoSR".to_string());
            if model == "stabilityai/TripoSR" {
                let hf_home = env_path("HF_HOME")
                    .or_else(|| env_path("HOME").map(|h| h.join(".cache/huggingface")))
                    .unwrap_or_else(|| PathBuf::from("/nonexistent-hf-cache"));
                let snapshot = hf_home.join("hub/models--stabilityai--TripoSR");
                if !snapshot.is_dir() {
                    return Err(format!(
                        "image-to-3D provider unavailable: TripoSR weights not cached at {} (set OPENRO_TRIPOSR_MODEL to a local model path)",
                        snapshot.display()
                    ));
                }
            }
            Ok(ProviderPlan {
                name: ImageTo3dProvider::LocalTripoSr.as_str().to_string(),
                version: TRIPO_PROVIDER_VERSION.to_string(),
                python,
                runner,
                model,
                root,
            })
        }
    }
}

fn mesh_args(plan: &ProviderPlan, input: &Path, out_dir: &Path, remove_bg: bool) -> Vec<String> {
    let mut args = vec![
        plan.runner.to_string_lossy().to_string(),
        input.to_string_lossy().to_string(),
        "--device".to_string(),
        "cpu".to_string(),
        "--pretrained-model-name-or-path".to_string(),
        plan.model.clone(),
        "--mc-resolution".to_string(),
        "128".to_string(),
        // The local TripoSR venv pairs old trimesh with numpy 2.x; its GLB
        // exporter calls the removed ndarray.ptp(). OBJ export is stable and
        // the Blender polish stage consumes it directly.
        "--model-save-format".to_string(),
        "obj".to_string(),
        "--output-dir".to_string(),
        out_dir.to_string_lossy().to_string(),
    ];
    // rembg needs a downloadable model on this host; the forge sheet already
    // has a neutral grey background, so the deterministic path is the default.
    if !remove_bg {
        args.push("--no-remove-bg".to_string());
    }
    args
}

/// Outcome of one tracked child process.
#[derive(Clone, Debug)]
pub struct ProcessOutcome {
    pub pid: u32,
    pub success: bool,
    pub status: String,
    pub log_tail: String,
}

/// Spawn one child, poll by exact PID, and kill only that PID on timeout.
fn run_tracked(
    program: &Path,
    args: &[String],
    cwd: &Path,
    log_path: &Path,
    timeout_secs: u64,
) -> Result<ProcessOutcome, String> {
    reject_tmp(program)?;
    reject_tmp(cwd)?;
    reject_tmp(log_path)?;
    let stdout_file = File::create(log_path).map_err(|e| format!("create provider log: {e}"))?;
    let stderr_file = stdout_file
        .try_clone()
        .map_err(|e| format!("clone provider log: {e}"))?;
    let mut child = Command::new(program)
        .args(args)
        .current_dir(cwd)
        .stdin(Stdio::null())
        .stdout(Stdio::from(stdout_file))
        .stderr(Stdio::from(stderr_file))
        .spawn()
        .map_err(|e| format!("could not start {}: {e}", program.display()))?;
    let pid = child.id();
    let started = Instant::now();
    let cap = Duration::from_secs(timeout_secs);
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status,
            Ok(None) => {
                if started.elapsed() >= cap {
                    // Exact PID only: no process-name matching, no broad signals.
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(format!(
                        "process {pid} exceeded {}s and was stopped",
                        timeout_secs
                    ));
                }
                sleep(Duration::from_millis(100));
            }
            Err(e) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(format!("could not wait for process {pid}: {e}"));
            }
        }
    };
    let log = std::fs::read_to_string(log_path).unwrap_or_default();
    let tail = log
        .lines()
        .rev()
        .take(20)
        .collect::<Vec<_>>()
        .into_iter()
        .rev()
        .collect::<Vec<_>>()
        .join("\n");
    Ok(ProcessOutcome {
        pid,
        success: status.success(),
        status: status.to_string(),
        log_tail: tail,
    })
}

fn find_mesh(out_dir: &Path) -> Option<PathBuf> {
    for rel in ["0/mesh.obj", "0/mesh.glb", "mesh.obj", "mesh.glb"] {
        let p = out_dir.join(rel);
        if p.is_file() && std::fs::metadata(&p).map(|m| m.len() > 0).unwrap_or(false) {
            return Some(p);
        }
    }
    None
}

// ---------------------------------------------------------------------------
// Geometry QC
// ---------------------------------------------------------------------------

/// Parse a mesh and evaluate it against the project's taste DNA 3D gate.
pub fn audit_geometry(path: &Path, dna: &Model3d) -> Result<(Value, bool, Vec<Value>), String> {
    if !path.is_file() {
        return Err(format!("mesh not found: {}", path.display()));
    }
    let ext = path
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    let metrics = if ext == "obj" {
        crate::mesh_audit::obj_metrics(path)
    } else {
        crate::mesh_audit::glb_metrics(path)
    }
    .ok_or_else(|| format!("could not parse mesh: {}", path.display()))?;
    let (passed, defects) = crate::mesh_audit::evaluate_gate(&metrics.to_json(), dna);
    let mut value = metrics.to_json();
    value["path"] = json!(path.to_string_lossy().to_string());
    value["passed"] = json!(passed);
    Ok((value, passed, defects))
}

/// Recursively strip secret-looking keys and values from a token blob before
/// it is written to a session, manifest or prompt.
fn sanitize_value(v: &Value) -> Value {
    match v {
        Value::Object(map) => {
            let mut out = serde_json::Map::new();
            for (k, value) in map {
                let lower = k.to_ascii_lowercase();
                if lower.contains("key")
                    || lower.contains("secret")
                    || lower.contains("token")
                    || lower.contains("password")
                    || lower.contains("credential")
                {
                    out.insert(k.clone(), json!("[redacted]"));
                } else {
                    out.insert(k.clone(), sanitize_value(value));
                }
            }
            Value::Object(out)
        }
        Value::Array(a) => Value::Array(a.iter().map(sanitize_value).take(64).collect()),
        Value::String(s) => json!(redact_fragment(s, 1024)),
        other => other.clone(),
    }
}

/// SHA-256 of a file, lowercase hex.
pub fn hash_file(path: &Path) -> Result<String, String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read {}: {e}", path.display()))?;
    Ok(sha256_hex(&bytes))
}

// ---------------------------------------------------------------------------
// Session state and provenance
// ---------------------------------------------------------------------------

/// One immutable provenance event.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ForgeEvent {
    pub at: String,
    pub action: String,
    pub from: String,
    pub to: String,
    pub outcome: String,
    #[serde(default)]
    pub detail: Value,
}

/// Persisted state for one asset key.
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ForgeSession {
    pub key: String,
    pub stage: ForgeStage,
    #[serde(default = "default_mode")]
    pub mode: String,
    #[serde(default)]
    pub tokens: Value,
    #[serde(default)]
    pub reference: Option<String>,
    #[serde(default)]
    pub prompt: Option<String>,
    #[serde(default)]
    pub sheet_path: Option<String>,
    #[serde(default)]
    pub sheet_sha256: Option<String>,
    #[serde(default)]
    pub mesh_path: Option<String>,
    #[serde(default)]
    pub mesh_sha256: Option<String>,
    #[serde(default)]
    pub mesh_provider: Option<String>,
    #[serde(default)]
    pub provider_version: Option<String>,
    #[serde(default)]
    pub last_pid: Option<u32>,
    #[serde(default)]
    pub polished_path: Option<String>,
    #[serde(default)]
    pub polished_sha256: Option<String>,
    #[serde(default)]
    pub audit_path: Option<String>,
    #[serde(default)]
    pub contact_sheet: Option<String>,
    #[serde(default)]
    pub qc: Option<Value>,
    #[serde(default)]
    pub history: Vec<ForgeEvent>,
    #[serde(default)]
    pub updated_at: String,
}

fn default_mode() -> String {
    "character_sheet".to_string()
}

impl ForgeSession {
    pub fn new(key: &str, mode: &str) -> Self {
        ForgeSession {
            key: key.to_string(),
            stage: ForgeStage::Idle,
            mode: mode.to_string(),
            tokens: json!({}),
            reference: None,
            prompt: None,
            sheet_path: None,
            sheet_sha256: None,
            mesh_path: None,
            mesh_sha256: None,
            mesh_provider: None,
            provider_version: None,
            last_pid: None,
            polished_path: None,
            polished_sha256: None,
            audit_path: None,
            contact_sheet: None,
            qc: None,
            history: Vec::new(),
            updated_at: now_iso(),
        }
    }

    fn record(&mut self, action: &str, from: ForgeStage, to: ForgeStage, outcome: &str, detail: Value) {
        self.stage = to;
        self.updated_at = now_iso();
        self.history.push(ForgeEvent {
            at: self.updated_at.clone(),
            action: action.to_string(),
            from: from.as_str().to_string(),
            to: to.as_str().to_string(),
            outcome: outcome.to_string(),
            detail,
        });
    }
}

/// In-memory session cache. The disk copy under `<project>/art/forge/<key>/`
/// remains authoritative across requests.
#[derive(Debug, Default)]
pub struct ForgeManager {
    sessions: BTreeMap<String, ForgeSession>,
}

impl ForgeManager {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn get(&self, key: &str) -> Option<&ForgeSession> {
        self.sessions.get(key)
    }

    pub fn session_mut(&mut self, key: &str) -> Option<&mut ForgeSession> {
        self.sessions.get_mut(key)
    }

    pub fn sessions(&self) -> &BTreeMap<String, ForgeSession> {
        &self.sessions
    }
}

fn valid_key(key: &str) -> bool {
    !key.is_empty()
        && key.len() <= 64
        && key
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

fn forge_dir(project_dir: &Path, key: &str) -> Result<PathBuf, String> {
    reject_tmp(project_dir)?;
    let rel = format!("{FORGE_REL}/{key}");
    let dir = safe_rel(project_dir, &rel).map_err(|e| e.msg)?;
    std::fs::create_dir_all(&dir).map_err(|e| format!("create forge dir: {e}"))?;
    Ok(dir)
}

fn session_path(project_dir: &Path, key: &str) -> Result<PathBuf, String> {
    let dir = forge_dir(project_dir, key)?;
    Ok(dir.join("session.json"))
}

fn load_session(project_dir: &Path, key: &str) -> Result<Option<ForgeSession>, String> {
    let path = session_path(project_dir, key)?;
    let text = match std::fs::read_to_string(&path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(format!("read forge session: {e}")),
    };
    let session: ForgeSession =
        serde_json::from_str(&text).map_err(|e| format!("parse forge session: {e}"))?;
    Ok(Some(session))
}

fn save_session(project_dir: &Path, session: &ForgeSession) -> Result<(), String> {
    let path = session_path(project_dir, &session.key)?;
    let text = serde_json::to_string_pretty(session).map_err(|e| format!("encode session: {e}"))?;
    let tmp = path.with_extension("json.tmp");
    std::fs::write(&tmp, text).map_err(|e| format!("write forge session: {e}"))?;
    std::fs::rename(&tmp, &path).map_err(|e| format!("commit forge session: {e}"))?;
    Ok(())
}

/// Build the provenance manifest for one session. Pure: no disk access.
pub fn manifest_for(session: &ForgeSession) -> Value {
    let mut inputs: Vec<Value> = Vec::new();
    if let Some(path) = &session.sheet_path {
        inputs.push(json!({
            "role": "reference_sheet",
            "path": path,
            "sha256": session.sheet_sha256,
        }));
    }
    let mut outputs: Vec<Value> = Vec::new();
    if let Some(path) = &session.mesh_path {
        outputs.push(json!({
            "role": "raw_mesh",
            "path": path,
            "sha256": session.mesh_sha256,
        }));
    }
    if let Some(path) = &session.polished_path {
        outputs.push(json!({
            "role": "polished_mesh",
            "path": path,
            "sha256": session.polished_sha256,
        }));
    }
    if let Some(path) = &session.audit_path {
        outputs.push(json!({ "role": "polish_audit", "path": path }));
    }
    if let Some(path) = &session.contact_sheet {
        outputs.push(json!({ "role": "turntable_contact_sheet", "path": path }));
    }
    json!({
        "schema": FORGE_SCHEMA,
        "key": session.key,
        "mode": session.mode,
        "stage": session.stage.as_str(),
        "prompt": {
            "text": session.prompt,
            "reference": session.reference,
            "tokens": sanitize_value(&session.tokens),
        },
        "provider": {
            "name": session.mesh_provider,
            "version": session.provider_version,
        },
        "inputs": inputs,
        "outputs": outputs,
        "timestamps": {
            "updated_at": session.updated_at,
            "created_at": session.history.first().map(|e| e.at.clone()).unwrap_or_else(|| session.updated_at.clone()),
        },
        "stages": session.history.iter().map(|e| json!({
            "at": e.at,
            "action": e.action,
            "from": e.from,
            "to": e.to,
            "outcome": e.outcome,
            "detail": e.detail,
        })).collect::<Vec<_>>(),
        "qc": session.qc,
        "secret_free": true,
    })
}

fn write_manifest(project_dir: &Path, session: &ForgeSession) -> Result<PathBuf, String> {
    let dir = forge_dir(project_dir, &session.key)?;
    let path = dir.join("manifest.json");
    let tmp = dir.join("manifest.json.tmp");
    let text = serde_json::to_string_pretty(&manifest_for(session))
        .map_err(|e| format!("encode manifest: {e}"))?;
    std::fs::write(&tmp, text).map_err(|e| format!("write manifest: {e}"))?;
    std::fs::rename(&tmp, &path).map_err(|e| format!("commit manifest: {e}"))?;
    Ok(path)
}

fn rel_to(project_dir: &Path, path: &Path) -> String {
    path.strip_prefix(project_dir)
        .unwrap_or(path)
        .to_string_lossy()
        .replace('\\', "/")
}

fn collect_tokens(body: &Value) -> Value {
    if let Some(t) = body.get("tokens").and_then(Value::as_object) {
        return Value::Object(t.clone());
    }
    let mut map = body.as_object().cloned().unwrap_or_default();
    for key in [
        "action", "asset", "key", "mode", "reference", "sheet_path", "generate",
        "provider", "remove_background", "target_span", "resolution", "reason",
    ] {
        map.remove(key);
    }
    Value::Object(map)
}

fn status_json(session: &ForgeSession) -> Value {
    json!({
        "ok": true,
        "key": session.key,
        "stage": session.stage.as_str(),
        "mode": session.mode,
        "next": valid_transitions(session.stage)
            .iter()
            .map(|s| s.as_str())
            .collect::<Vec<_>>(),
        "sheet": session.sheet_path,
        "mesh": session.mesh_path,
        "polished": session.polished_path,
        "qc": session.qc,
        "updated_at": session.updated_at,
    })
}

// ---------------------------------------------------------------------------
// Pure action dispatcher
// ---------------------------------------------------------------------------

/// Handle one Asset Forge action. No HTTP, no secrets, no GUI.
///
/// Supported actions: `reference`, `sheet`, `mesh`, `polish`, `qc`, `status`,
/// `approve`, `reject`, `manifest` (each optionally prefixed with `forge/`).
pub fn handle_forge_action(
    mgr: &mut ForgeManager,
    action: &str,
    body: &Value,
    project_dir: &Path,
) -> Result<Value, String> {
    reject_tmp(project_dir)?;
    if !project_dir.is_dir() {
        return Err(format!("project directory not found: {}", project_dir.display()));
    }
    let action = action.trim().strip_prefix("forge/").unwrap_or(action.trim());
    let key = body
        .get("asset")
        .or_else(|| body.get("key"))
        .and_then(Value::as_str)
        .unwrap_or("default")
        .to_string();
    if !valid_key(&key) {
        return Err(format!("invalid forge asset key '{key}'"));
    }
    if !body.is_object() {
        return Err("forge request body must be a JSON object".to_string());
    }

    let loaded = load_session(project_dir, &key)?;
    let session = mgr
        .sessions
        .entry(key.clone())
        .or_insert_with(|| ForgeSession::new(&key, "character_sheet"));
    if let Some(disk) = loaded {
        *session = disk;
    }
    let before = session.stage;
    let mut manifest_written = false;

    let response = match action {
        "reference" => {
            // Owner-supplied reference image: decoded and jailed inside the project.
            let filename = body
                .get("filename")
                .and_then(Value::as_str)
                .ok_or_else(|| "reference upload needs a filename".to_string())?;
            let clean = crate::assets::sanitize_filename(filename)?;
            let b64 = body
                .get("data_base64")
                .or_else(|| body.get("base64"))
                .and_then(Value::as_str)
                .ok_or_else(|| "reference upload needs data_base64".to_string())?;
            let bytes = crate::assets::decode_base64(b64)?;
            let _ = crate::assets::detect_image_mime(&bytes)?;
            let dir = forge_dir(project_dir, &key)?.join("refs");
            std::fs::create_dir_all(&dir).map_err(|e| format!("create reference dir: {e}"))?;
            let path = dir.join(&clean);
            std::fs::write(&path, &bytes).map_err(|e| format!("write reference: {e}"))?;
            let sha = sha256_hex(&bytes);
            json!({
                "ok": true,
                "action": "forge/reference",
                "stage": session.stage.as_str(),
                "path": rel_to(project_dir, &path),
                "sha256": sha,
                "bytes": bytes.len(),
            })
        }
        "status" => status_json(session),
        "manifest" => {
            let path = write_manifest(project_dir, session)?;
            json!({
                "ok": true,
                "manifest": manifest_for(session),
                "path": rel_to(project_dir, &path),
            })
        }
        "sheet" => {
            let mode = body
                .get("mode")
                .and_then(Value::as_str)
                .unwrap_or(&session.mode)
                .to_string();
            let tokens = collect_tokens(body);
            let reference_raw = body
                .get("reference")
                .and_then(Value::as_str)
                .or(session.reference.as_deref())
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(|s| {
                    if s.ends_with(".png")
                        || s.ends_with(".jpg")
                        || s.ends_with(".jpeg")
                        || s.contains('/')
                    {
                        validate_ref_path(s).unwrap_or_else(|_| redact_fragment(s, 512))
                    } else {
                        redact_fragment(s, 512)
                    }
                });
            let prompt = build_sheet_prompt(&mode, &tokens, reference_raw.as_deref())?;
            ensure_transition(before, ForgeStage::Sheet)?;

            let dir = forge_dir(project_dir, &key)?;
            let prompt_path = dir.join("sheet-prompt.txt");
            std::fs::write(&prompt_path, &prompt)
                .map_err(|e| format!("write sheet prompt: {e}"))?;

            let mut sha = None;
            let mut sheet_rel = None;
            if let Some(raw) = body.get("sheet_path").and_then(Value::as_str) {
                let abs = safe_rel(project_dir, raw).map_err(|e| e.msg)?;
                if !abs.is_file() {
                    return Err(format!("sheet not found: {raw}"));
                }
                sha = Some(hash_file(&abs)?);
                sheet_rel = Some(rel_to(project_dir, &abs));
            }

            session.mode = mode.clone();
            session.tokens = sanitize_value(&tokens);
            session.reference = reference_raw;
            session.prompt = Some(prompt.clone());
            session.sheet_path = sheet_rel.clone();
            session.sheet_sha256 = sha.clone();
            session.record(
                "forge/sheet",
                before,
                ForgeStage::Sheet,
                if sheet_rel.is_some() { "sheet_supplied" } else { "prompt_ready" },
                json!({ "mode": mode, "path": sheet_rel, "sha256": sha }),
            );
            let kind = if mode == "prop_tool_sheet" { "prop_sheet" } else { "character_sheet" };
            json!({
                "ok": true,
                "action": "forge/sheet",
                "stage": session.stage.as_str(),
                "prompt": prompt,
                "sheet_path": sheet_rel,
                "sheet_sha256": sha,
                "prompt_path": rel_to(project_dir, &prompt_path),
                "generate_request": {
                    "path": "/api/art/generate",
                    "body": {
                        "provider": "chatgpt",
                        "kind": kind,
                        "prompt": prompt,
                        "out_path": format!("{FORGE_REL}/{key}/sheet.png"),
                        "project": key,
                    }
                },
            })
        }
        "mesh" => {
            ensure_transition(before, ForgeStage::ImageTo3D)?;
            let sheet_rel = session
                .sheet_path
                .clone()
                .ok_or_else(|| "no sheet recorded: run forge/sheet with a sheet_path first".to_string())?;
            let sheet = safe_rel(project_dir, &sheet_rel).map_err(|e| e.msg)?;
            if !sheet.is_file() {
                return Err(format!("recorded sheet is missing: {sheet_rel}"));
            }
            let provider = ImageTo3dProvider::parse(
                body.get("provider")
                    .and_then(Value::as_str)
                    .unwrap_or("local_tripo_sr"),
            )?;
            let plan = probe_provider(provider)?;
            let dir = forge_dir(project_dir, &key)?;
            let out_dir = dir.join("mesh");
            std::fs::create_dir_all(&out_dir).map_err(|e| format!("create mesh dir: {e}"))?;
            // TripoSR writes each image into <output-dir>/<index>/mesh.glb.
            std::fs::create_dir_all(out_dir.join("0")).map_err(|e| format!("create mesh output dir: {e}"))?;
            let remove_bg = body.get("remove_background").and_then(Value::as_bool).unwrap_or(false);
            let args = mesh_args(&plan, &sheet, &out_dir, remove_bg);
            let log_path = out_dir.join("provider.log");
            let outcome = run_tracked(&plan.python, &args, &plan.root, &log_path, MESH_TIMEOUT_SECS)?;
            session.last_pid = Some(outcome.pid);
            if !outcome.success {
                return Err(format!(
                    "image-to-3D provider {} failed ({}): {}",
                    plan.name, outcome.status, outcome.log_tail
                ));
            }
            let mesh = find_mesh(&out_dir).ok_or_else(|| {
                format!(
                    "image-to-3D provider {} produced no mesh.glb/mesh.obj: {}",
                    plan.name, outcome.log_tail
                )
            })?;
            let sha = hash_file(&mesh)?;
            let mesh_rel = rel_to(project_dir, &mesh);
            session.mesh_path = Some(mesh_rel.clone());
            session.mesh_sha256 = Some(sha.clone());
            session.mesh_provider = Some(plan.name.clone());
            session.provider_version = Some(plan.version.clone());
            session.record(
                "forge/mesh",
                before,
                ForgeStage::ImageTo3D,
                "mesh_generated",
                json!({
                    "provider": plan.name,
                    "version": plan.version,
                    "pid": outcome.pid,
                    "path": mesh_rel,
                    "sha256": sha,
                }),
            );
            json!({
                "ok": true,
                "action": "forge/mesh",
                "stage": session.stage.as_str(),
                "provider": plan.name,
                "provider_version": plan.version,
                "pid": outcome.pid,
                "mesh": mesh_rel,
                "sha256": sha,
                "log": rel_to(project_dir, &log_path),
            })
        }
        "polish" => {
            ensure_transition(before, ForgeStage::BlenderPolish)?;
            let mesh_rel = session
                .mesh_path
                .clone()
                .ok_or_else(|| "no mesh recorded: run forge/mesh first".to_string())?;
            let mesh = safe_rel(project_dir, &mesh_rel).map_err(|e| e.msg)?;
            let dir = forge_dir(project_dir, &key)?;
            let work = dir.join("polish");
            std::fs::create_dir_all(&work).map_err(|e| format!("create polish dir: {e}"))?;
            let script = work.join("asset_forge_polish.py");
            std::fs::write(&script, POLISH_SCRIPT)
                .map_err(|e| format!("write polish script: {e}"))?;
            let out = work.join("out");
            std::fs::create_dir_all(&out).map_err(|e| format!("create polish out: {e}"))?;
            let blender = env_path("OPENRO_BLENDER_BIN")
                .unwrap_or_else(|| PathBuf::from(DEFAULT_BLENDER));
            reject_tmp(&blender)?;
            let target_span = body
                .get("target_span")
                .and_then(Value::as_f64)
                .unwrap_or(DEFAULT_TARGET_SPAN);
            let resolution = body.get("resolution").and_then(Value::as_u64).unwrap_or(256).clamp(64, 1024);
            let angles = body.get("angles").and_then(Value::as_array).map(|a| {
                a.iter()
                    .filter_map(Value::as_u64)
                    .map(|v| (v % 360).to_string())
                    .collect::<Vec<_>>()
            }).filter(|a| !a.is_empty()).unwrap_or_else(|| {
                DEFAULT_ANGLES.iter().map(|a| a.to_string()).collect()
            });
            let args = vec![
                "--background".to_string(),
                "--factory-startup".to_string(),
                "--python-exit-code".to_string(),
                "1".to_string(),
                "--python".to_string(),
                script.to_string_lossy().to_string(),
                "--".to_string(),
                mesh.to_string_lossy().to_string(),
                out.to_string_lossy().to_string(),
                format!("{target_span}"),
                resolution.to_string(),
                angles.join(","),
            ];
            let log_path = work.join("blender.log");
            let outcome = run_tracked(&blender, &args, &work, &log_path, POLISH_TIMEOUT_SECS)?;
            session.last_pid = Some(outcome.pid);
            if !outcome.success {
                return Err(format!(
                    "Blender polish failed ({}): {}",
                    outcome.status, outcome.log_tail
                ));
            }
            let polished = out.join("polished.glb");
            if !polished.is_file() {
                return Err(format!("Blender polish produced no polished.glb: {}", outcome.log_tail));
            }
            let audit_path = out.join("polish-audit.json");
            let audit: Value = serde_json::from_str(
                &std::fs::read_to_string(&audit_path)
                    .map_err(|e| format!("read polish audit: {e}"))?,
            )
            .map_err(|e| format!("parse polish audit: {e}"))?;

            // Reuse the repo's PNG decoder/contact-sheet helper for the viewer.
            let mut tiles: Vec<Vec<[u8; 4]>> = Vec::new();
            let mut tw = resolution as u32;
            let mut th = resolution as u32;
            if let Some(frames) = audit.get("frames").and_then(Value::as_array) {
                for frame in frames {
                    let name = frame.get("file").and_then(Value::as_str).unwrap_or("");
                    let p = out.join(name);
                    let Ok(bytes) = std::fs::read(&p) else { continue };
                    if let Ok((w, h, rgba)) = crate::png_io::decode_rgba(&bytes) {
                        tw = w;
                        th = h;
                        tiles.push(rgba);
                    }
                }
            }
            let contact_rel = if tiles.is_empty() {
                None
            } else {
                let bytes = crate::png_io::contact_sheet(&tiles, tw, th, 4);
                let p = out.join("contact-sheet.png");
                std::fs::write(&p, bytes).map_err(|e| format!("write contact sheet: {e}"))?;
                Some(rel_to(project_dir, &p))
            };

            let sha = hash_file(&polished)?;
            session.polished_path = Some(rel_to(project_dir, &polished));
            session.polished_sha256 = Some(sha.clone());
            session.audit_path = Some(rel_to(project_dir, &audit_path));
            session.contact_sheet = contact_rel.clone();
            session.record(
                "forge/polish",
                before,
                ForgeStage::BlenderPolish,
                "polished",
                json!({
                    "pid": outcome.pid,
                    "sha256": sha,
                    "contact_sheet": contact_rel,
                    "triangles": audit.get("triangles_after"),
                }),
            );
            json!({
                "ok": true,
                "action": "forge/polish",
                "stage": session.stage.as_str(),
                "pid": outcome.pid,
                "polished": session.polished_path,
                "sha256": sha,
                "audit": session.audit_path,
                "contact_sheet": contact_rel,
                "audit_data": audit,
            })
        }
        "qc" => {
            ensure_transition(before, ForgeStage::Qc)?;
            let polished = session
                .polished_path
                .clone()
                .or_else(|| session.mesh_path.clone())
                .ok_or_else(|| "no mesh to audit: run forge/polish first".to_string())?;
            let path = safe_rel(project_dir, &polished).map_err(|e| e.msg)?;
            let slug = body
                .get("slug")
                .and_then(Value::as_str)
                .filter(|s| valid_key(s))
                .unwrap_or(&session.key)
                .to_string();
            let dna = crate::taste::load_or_baseline(project_dir, &slug).model3d;
            let (metrics, passed, defects) = audit_geometry(&path, &dna)?;
            let qc = json!({
                "ok": passed,
                "passed": passed,
                "model": metrics,
                "defects": defects,
                "gate": {
                    "min_triangles": dna.min_triangles,
                    "min_bevel_ratio": dna.min_bevel_ratio,
                    "max_axis_aligned_face_ratio": dna.max_axis_aligned_face_ratio,
                },
            });
            session.qc = Some(qc.clone());
            session.record(
                "forge/qc",
                before,
                ForgeStage::Qc,
                if passed { "qc_passed" } else { "qc_failed" },
                json!({ "passed": passed, "defects": defects.len() }),
            );
            json!({
                "ok": true,
                "action": "forge/qc",
                "stage": session.stage.as_str(),
                "qc": qc,
            })
        }
        "approve" => {
            ensure_transition(before, ForgeStage::Approved)?;
            let qc_passed = session
                .qc
                .as_ref()
                .and_then(|q| q.get("passed"))
                .and_then(Value::as_bool)
                .unwrap_or(false);
            if !qc_passed {
                return Err("QC has not passed; fix the mesh or run forge/qc again".to_string());
            }
            session.record(
                "forge/approve",
                before,
                ForgeStage::Approved,
                "approved",
                json!({ "by": "owner" }),
            );
            json!({ "ok": true, "action": "forge/approve", "stage": "approved" })
        }
        "reject" => {
            ensure_transition(before, ForgeStage::Rejected)?;
            let reason = body
                .get("reason")
                .and_then(Value::as_str)
                .map(|s| redact_fragment(s, 512))
                .unwrap_or_else(|| "no reason supplied".to_string());
            session.record(
                "forge/reject",
                before,
                ForgeStage::Rejected,
                "rejected",
                json!({ "reason": reason }),
            );
            json!({
                "ok": true,
                "action": "forge/reject",
                "stage": "rejected",
                "reason": reason,
            })
        }
        other => return Err(format!("unknown forge action '{other}'")),
    };

    if before != session.stage {
        save_session(project_dir, session)?;
        manifest_written = write_manifest(project_dir, session)?.is_file();
    }
    let mut response = response;
    if manifest_written {
        response["manifest"] = json!(rel_to(
            project_dir,
            &forge_dir(project_dir, &key)?.join("manifest.json")
        ));
    }
    Ok(response)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plan_stage_rejects_terminal_and_returns_first_legal_edge() {
        assert_eq!(plan_stage(ForgeStage::Idle).unwrap(), ForgeStage::Sheet);
        assert_eq!(plan_stage(ForgeStage::Rejected).unwrap(), ForgeStage::Sheet);
        assert!(plan_stage(ForgeStage::Approved).is_err());
    }

    #[test]
    fn prompt_never_contains_a_key() {
        let tokens = json!({
            "subject": "robot custodian",
            "dimensions": { "width": 2.0, "depth": 1.0, "height": 3.5 },
            "api_key": "sk-SUPER-SECRET-DO-NOT-LEAK"
        });
        let p = build_sheet_prompt("prop_tool_sheet", &tokens, Some("AIzaSECRETreference")).unwrap();
        assert!(!p.contains("SUPER-SECRET"));
        assert!(!p.contains("AIzaSECRET"));
        assert!(p.contains("orthographic"));
        assert!(p.contains("2 x 1 x 3.5 studs"));
    }
}
