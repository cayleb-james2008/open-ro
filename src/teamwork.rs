//! Antigravity-style Teamwork mode for OpenRO:
//! - Goal -> coordinator split -> named role workers -> verifier gate -> git auto-commit
//! - Append-only board persistence under `<project>/.openro/teamwork/<run>/`
//! - Atomic file-ownership claims (refusing conflicting claims or edits)
//! - Internal `StudioLease` serializing sync and playtest operations
//! - Quota-aware concurrency scheduler (`max_concurrency` default 2, agy quota backoff + reset display)
//! - Human posts, stop/resume, per-agent kill/restart, per-agent trace, and SSE board events

use crate::agent::parse_step;
use crate::board::{now_ms, Board, BoardKind, BoardMessage};
use crate::model::{model_from_config, ModelClient};
use crate::projects::{self, ProjectRef};
use crate::server::Shared;
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap, VecDeque};
use std::fs::{File, OpenOptions};
use std::io::{BufRead, BufReader, Write};
use std::net::TcpStream;
use std::path::{Component, Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex, OnceLock};
use std::time::{Duration, Instant};

pub const MAX_TEAMWORK_SSE_CLIENTS: usize = 32;
const MAX_SSE_RING: usize = 256;
const KEEPALIVE_INTERVAL: Duration = Duration::from_secs(15);
const DEFAULT_MAX_CONCURRENCY: usize = 8;
const STALLED_WORKER_TIMEOUT_MS: u64 = 240_000;
const HEAVY_TOOL_TIMEOUT_MS: u64 = 1_800_000;
/// Bounded wall-clock budget for one `asset_forge_autoproduce` call (25 min — covers
/// full Tripo generation + Blender polish + parity with headroom).
const ASSET_FORGE_AUTOPRODUCE_TIMEOUT_SECS: u64 = 1500;
const MAX_AGENT_STEPS_PER_WAKE: usize = 40;
/// Bounded automatic re-wakes when Coordinator exhausts MAX_AGENT_STEPS_PER_WAKE with 0 tasks.
const MAX_COORDINATOR_EMPTY_TASK_STEP_CAP_REWAKES: usize = 2;
const MAX_TRANSIENT_MODEL_RETRIES: usize = 2;
/// Bounded store-refresh attempts for a rejected saved OpenCode credential.
/// A permanently invalid key fails all attempts and then stops.
const MAX_CREDENTIAL_REFRESHES: usize = 2;
/// Bounded auto-resume budget for a worker stopped by a rotated credential (24-48h runs).
const MAX_CREDENTIAL_AUTO_RESUMES: u32 = 48;

pub(crate) fn stall_timeout_for_tool(tool: &str) -> u64 {
    match tool.trim() {
        "asset_forge_autoproduce"
        | "blender_build_map"
        | "mesh_generate"
        | "blender_generate"
        | "ui_kit_generate"
        | "art_generate"
        | "content_safety"
        | "assets_upload"
        | "project_playtest"
        | "studio_verify_device"
        | "studio_verify_ui_craft"
        | "studio_verify_audio"
        | "e2e_prove_game"
        | "world_kit_generate"
        | "custom_characters_compile"
        | "terrain_sculpt"
        | "teardown_game" => HEAVY_TOOL_TIMEOUT_MS,
        _ => STALLED_WORKER_TIMEOUT_MS,
    }
}
const TEAMWORK_READ_FILE_MAX_BYTES: usize = 48 * 1024;
const MAX_TURN_TOOL_RESULT_BYTES: usize = 96 * 1024;
/// After this many turns a worker is told to hand in what it has instead of polishing further.
const WORKER_TURN_BUDGET: u64 = 250;
const READ_ONLY_SPIN_THRESHOLD: usize = 3;
const DUPLICATE_READ_WINDOW_TURNS: u64 = 6;
const HISTORY_TOOL_RESULT_BUDGET_BYTES: usize = 256 * 1024;
const HISTORY_RETAIN_TURNS: usize = 24;
const HISTORY_TOTAL_PROMPT_BUDGET_BYTES: usize = 384 * 1024;
const MAX_FILE_BYTES: usize = 1_048_576;

const DEFAULT_ROLES: [&str; 4] = ["researcher", "builder", "art", "verifier"];

// ---------------------------------------------------------------------------
// Core domain enums & records
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RunStatus {
    Running,
    Completed,
    Stopped,
    Failed,
}

impl RunStatus {
    pub fn as_str(self) -> &'static str {
        match self {
            RunStatus::Running => "running",
            RunStatus::Completed => "completed",
            RunStatus::Stopped => "stopped",
            RunStatus::Failed => "failed",
        }
    }

    pub fn parse(raw: &str) -> Self {
        match raw.trim().to_ascii_lowercase().as_str() {
            "completed" => RunStatus::Completed,
            "stopped" => RunStatus::Stopped,
            "failed" => RunStatus::Failed,
            _ => RunStatus::Running,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AgentWorkState {
    Working,
    Waiting,
    Retrying,
    Stopped,
}

impl AgentWorkState {
    pub fn as_str(self) -> &'static str {
        match self {
            AgentWorkState::Working => "working",
            AgentWorkState::Waiting => "waiting",
            AgentWorkState::Retrying => "retrying",
            AgentWorkState::Stopped => "stopped",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TaskKind {
    GameCode,
    Art,
    Mesh,
    Docs,
    Research,
    Other,
}

impl TaskKind {
    pub fn as_str(self) -> &'static str {
        match self {
            TaskKind::GameCode => "game_code",
            TaskKind::Art => "art",
            TaskKind::Mesh => "mesh",
            TaskKind::Docs => "docs",
            TaskKind::Research => "research",
            TaskKind::Other => "other",
        }
    }

    pub fn parse(raw: &str) -> Self {
        match raw.trim().to_ascii_lowercase().as_str() {
            "game_code" | "code" | "luau" | "systems" | "ui" | "world" => TaskKind::GameCode,
            "art" => TaskKind::Art,
            "mesh" | "3d" => TaskKind::Mesh,
            "docs" | "design" => TaskKind::Docs,
            "research" | "researcher" => TaskKind::Research,
            _ => TaskKind::Other,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TaskStatus {
    Pending,
    InProgress,
    AwaitingVerification,
    ChangesRequested,
    Done,
    Failed,
    Cancelled,
}

impl TaskStatus {
    pub fn as_str(self) -> &'static str {
        match self {
            TaskStatus::Pending => "pending",
            TaskStatus::InProgress => "in_progress",
            TaskStatus::AwaitingVerification => "awaiting_verification",
            TaskStatus::ChangesRequested => "changes_requested",
            TaskStatus::Done => "done",
            TaskStatus::Failed => "failed",
            TaskStatus::Cancelled => "cancelled",
        }
    }

    pub fn parse(raw: &str) -> Self {
        match raw.trim().to_ascii_lowercase().as_str() {
            "in_progress" => TaskStatus::InProgress,
            "awaiting_verification" => TaskStatus::AwaitingVerification,
            "changes_requested" => TaskStatus::ChangesRequested,
            "done" => TaskStatus::Done,
            "failed" => TaskStatus::Failed,
            "cancelled" => TaskStatus::Cancelled,
            _ => TaskStatus::Pending,
        }
    }

    pub fn holds_claims(self) -> bool {
        !matches!(self, TaskStatus::Done | TaskStatus::Cancelled)
    }
}

#[derive(Clone, Debug)]
pub struct VerifyReport {
    pub passed: bool,
    pub verifier: String,
    pub playtest_passed: Option<bool>,
    pub console_errors: usize,
    pub notes: String,
    pub at_ms: u64,
}

impl VerifyReport {
    fn to_json(&self) -> Value {
        json!({
            "passed": self.passed,
            "verifier": self.verifier,
            "playtest_passed": self.playtest_passed,
            "console_errors": self.console_errors,
            "notes": self.notes,
            "at_ms": self.at_ms,
        })
    }

    fn from_json(v: &Value) -> Option<Self> {
        Some(VerifyReport {
            passed: v.get("passed")?.as_bool()?,
            verifier: v.get("verifier")?.as_str()?.to_string(),
            playtest_passed: v.get("playtest_passed").and_then(|x| x.as_bool()),
            console_errors: v.get("console_errors").and_then(|x| x.as_u64()).unwrap_or(0) as usize,
            notes: v.get("notes").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            at_ms: v.get("at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
        })
    }
}

#[derive(Clone, Debug)]
pub struct PlaytestCheckRecord {
    pub passed: bool,
    pub console_errors: usize,
    pub run_id: Option<String>,
    pub summary: String,
    pub at_ms: u64,
}

impl PlaytestCheckRecord {
    fn to_json(&self) -> Value {
        json!({
            "passed": self.passed,
            "console_errors": self.console_errors,
            "run_id": self.run_id,
            "summary": self.summary,
            "at_ms": self.at_ms,
        })
    }

    fn from_json(v: &Value) -> Option<Self> {
        Some(PlaytestCheckRecord {
            passed: v.get("passed")?.as_bool()?,
            console_errors: v.get("console_errors").and_then(|x| x.as_u64()).unwrap_or(0) as usize,
            run_id: v.get("run_id").and_then(|x| x.as_str()).map(String::from),
            summary: v.get("summary").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            at_ms: v.get("at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
        })
    }
}

#[derive(Clone, Debug)]
pub struct LuneCheckRecord {
    pub passed: bool,
    pub script: String,
    pub at_ms: u64,
}

impl LuneCheckRecord {
    fn to_json(&self) -> Value {
        json!({
            "passed": self.passed,
            "script": self.script,
            "at_ms": self.at_ms,
        })
    }

    fn from_json(v: &Value) -> Option<Self> {
        Some(LuneCheckRecord {
            passed: v.get("passed")?.as_bool()?,
            script: v.get("script").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            at_ms: v.get("at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
        })
    }
}

#[derive(Clone, Debug)]
pub struct SandboxRecord {
    pub at_ms: u64,
    pub run_id: String,
    pub passed: bool,
    pub error_count: usize,
    pub core_loop_all_passed: bool,
    pub hud_passed: bool,
    pub has_client_ui: bool,
    pub spatial_audit_passed: bool,
    pub unwired_prompts: usize,
    pub interactive_passed: bool,
}

impl SandboxRecord {
    fn to_json(&self) -> Value {
        json!({
            "at_ms": self.at_ms,
            "run_id": self.run_id,
            "passed": self.passed,
            "error_count": self.error_count,
            "core_loop_all_passed": self.core_loop_all_passed,
            "hud_passed": self.hud_passed,
            "has_client_ui": self.has_client_ui,
            "spatial_audit_passed": self.spatial_audit_passed,
            "unwired_prompts": self.unwired_prompts,
            "interactive_passed": self.interactive_passed,
        })
    }

    fn from_json(v: &Value) -> Option<Self> {
        let passed = v.get("passed")?.as_bool()?;
        let core_loop_all_passed = v
            .get("core_loop_all_passed")
            .and_then(|x| x.as_bool())
            .unwrap_or(false);
        Some(SandboxRecord {
            at_ms: v.get("at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
            run_id: v.get("run_id").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            passed,
            error_count: v.get("error_count").and_then(|x| x.as_u64()).unwrap_or(0) as usize,
            core_loop_all_passed,
            hud_passed: v
                .get("hud_passed")
                .and_then(|x| x.as_bool())
                .unwrap_or(core_loop_all_passed),
            has_client_ui: v
                .get("has_client_ui")
                .and_then(|x| x.as_bool())
                .unwrap_or(false),
            spatial_audit_passed: v
                .get("spatial_audit_passed")
                .and_then(|x| x.as_bool())
                .unwrap_or(true),
            unwired_prompts: v
                .get("unwired_prompts")
                .and_then(|x| x.as_u64())
                .unwrap_or(0) as usize,
            interactive_passed: v
                .get("interactive_passed")
                .and_then(|x| x.as_bool())
                .unwrap_or(true),
        })
    }
}

#[derive(Clone, Debug)]
pub struct Task {
    pub id: String,
    pub title: String,
    pub description: String,
    pub kind: TaskKind,
    pub owner: String,
    pub verifier: String,
    pub status: TaskStatus,
    pub claimed_files: Vec<String>,
    pub written_files: Vec<String>,
    pub depends_on: Vec<String>,
    pub result_summary: Option<String>,
    pub verify_report: Option<VerifyReport>,
    pub last_playtest: Option<PlaytestCheckRecord>,
    pub last_sandbox: Option<SandboxRecord>,
    pub last_lune: Option<LuneCheckRecord>,
    pub commit_sha: Option<String>,
    pub created_at_ms: u64,
    pub updated_at_ms: u64,
    pub last_edit_ms: u64,
}

impl Task {
    pub fn is_game_code(&self) -> bool {
        let has_files = !self.claimed_files.is_empty() || !self.written_files.is_empty();
        let touches_runtime_code = self
            .claimed_files
            .iter()
            .chain(self.written_files.iter())
            .any(|p| {
                (p.starts_with("src/") || p.starts_with("ui/"))
                    && !matches!(
                        p.as_str(),
                        "src/shared/AssetIds.luau" | "src/shared/ProductIds.luau"
                    )
            });
        touches_runtime_code || (self.kind == TaskKind::GameCode && !has_files)
    }

    pub fn is_lune_tool(&self) -> bool {
        !self.is_game_code()
            && self
                .claimed_files
                .iter()
                .chain(self.written_files.iter())
                .any(|p| {
                    p.starts_with("tools/")
                        && (p.ends_with(".luau") || p.ends_with(".lua"))
                })
    }

    pub fn to_json(&self) -> Value {
        json!({
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "kind": self.kind.as_str(),
            "owner": self.owner,
            "verifier": self.verifier,
            "status": self.status.as_str(),
            "claimed_files": self.claimed_files,
            "written_files": self.written_files,
            "depends_on": self.depends_on,
            "result_summary": self.result_summary,
            "verify_report": self.verify_report.as_ref().map(VerifyReport::to_json),
            "commit_sha": self.commit_sha,
            "created_at_ms": self.created_at_ms,
            "updated_at_ms": self.updated_at_ms,
        })
    }

    fn to_persisted_json(&self) -> Value {
        let mut v = self.to_json();
        if let Some(o) = v.as_object_mut() {
            o.insert(
                "last_playtest".into(),
                self.last_playtest
                    .as_ref()
                    .map(PlaytestCheckRecord::to_json)
                    .unwrap_or(Value::Null),
            );
            o.insert(
                "last_sandbox".into(),
                self.last_sandbox
                    .as_ref()
                    .map(SandboxRecord::to_json)
                    .unwrap_or(Value::Null),
            );
            o.insert(
                "last_lune".into(),
                self.last_lune
                    .as_ref()
                    .map(LuneCheckRecord::to_json)
                    .unwrap_or(Value::Null),
            );
            o.insert("last_edit_ms".into(), json!(self.last_edit_ms));
        }
        v
    }

    fn from_json(v: &Value) -> Option<Self> {
        let str_arr = |k: &str| -> Vec<String> {
            v.get(k)
                .and_then(|x| x.as_array())
                .map(|a| a.iter().filter_map(|i| i.as_str().map(String::from)).collect())
                .unwrap_or_default()
        };
        Some(Task {
            id: v.get("id")?.as_str()?.to_string(),
            title: v.get("title")?.as_str()?.to_string(),
            description: v.get("description").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            kind: v
                .get("kind")
                .and_then(|x| x.as_str())
                .map(TaskKind::parse)
                .unwrap_or(TaskKind::Other),
            owner: v.get("owner")?.as_str()?.to_string(),
            verifier: v
                .get("verifier")
                .and_then(|x| x.as_str())
                .unwrap_or("verifier")
                .to_string(),
            status: v
                .get("status")
                .and_then(|x| x.as_str())
                .map(TaskStatus::parse)
                .unwrap_or(TaskStatus::Pending),
            claimed_files: str_arr("claimed_files"),
            written_files: str_arr("written_files"),
            depends_on: str_arr("depends_on"),
            result_summary: v.get("result_summary").and_then(|x| x.as_str()).map(String::from),
            verify_report: v.get("verify_report").and_then(VerifyReport::from_json),
            last_playtest: v.get("last_playtest").and_then(PlaytestCheckRecord::from_json),
            last_sandbox: v.get("last_sandbox").and_then(SandboxRecord::from_json),
            last_lune: v.get("last_lune").and_then(LuneCheckRecord::from_json),
            commit_sha: v.get("commit_sha").and_then(|x| x.as_str()).map(String::from),
            created_at_ms: v.get("created_at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
            updated_at_ms: v.get("updated_at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
            last_edit_ms: v.get("last_edit_ms").and_then(|x| x.as_u64()).unwrap_or(0),
        })
    }
}

#[derive(Clone, Debug)]
pub struct FileClaim {
    pub path: String,
    pub task_id: String,
    pub owner: String,
    pub claimed_at_ms: u64,
}

impl FileClaim {
    pub fn to_json(&self) -> Value {
        json!({
            "path": self.path,
            "task_id": self.task_id,
            "owner": self.owner,
            "claimed_at_ms": self.claimed_at_ms,
        })
    }

    fn from_json(v: &Value) -> Option<Self> {
        Some(FileClaim {
            path: v.get("path")?.as_str()?.to_string(),
            task_id: v.get("task_id")?.as_str()?.to_string(),
            owner: v.get("owner")?.as_str()?.to_string(),
            claimed_at_ms: v.get("claimed_at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
        })
    }
}

#[derive(Clone, Debug)]
pub struct AgentRecord {
    pub name: String,
    pub role: String,
    pub brief: Option<String>,
    pub model_id: String,
    pub state: AgentWorkState,
    pub killed: bool,
    pub chat_id: String,
    pub cursor_seq: u64,
    pub turns: u64,
    pub trace_count: u64,
    pub last_post_seq: Option<u64>,
    pub current_task_id: Option<String>,
    pub last_error: Option<String>,
    pub updated_at_ms: u64,
    pub generation: u64,
    pub parked_at_seq: Option<u64>,
    pub messages: Vec<Value>,
    // Live tool/model activity. swarm_default::activity_from_teamwork_detail
    // reads these straight off the roster for the UI (they carry no secrets).
    pub current_tool: String,
    pub current_target: String,
    pub current_summary: String,
    pub current_thought: String,
    pub current_started_ms: u64,
    pub active_model_call: Option<Value>,
    /// Last 20 trace steps, oldest first, shaped for ActivityStep.
    pub recent_steps: Vec<Value>,
    /// Bounded budget for auto-resuming a worker stopped by a rotated credential.
    pub credential_resumes: u32,
}

/// Short, human-readable target for an activity step. Tool args are ordinary
/// file paths / ids, never credentials; truncate to keep the UI row compact.
fn trace_target(data: &Value) -> String {
    let Some(args) = data.get("args") else { return String::new() };
    for key in ["path", "rel", "file", "target", "url", "query", "name", "id", "key", "scope", "action"] {
        if let Some(s) = args.get(key).and_then(Value::as_str) {
            return s.chars().take(160).collect();
        }
        if let Some(n) = args.get(key).and_then(Value::as_u64) {
            return n.to_string();
        }
    }
    let raw = args.to_string();
    let short: String = raw.chars().take(160).collect();
    if raw.chars().count() > 160 { format!("{short}...") } else { short }
}

impl AgentRecord {
    /// Bounded ring buffer consumed by swarm_default::activity_from_teamwork_detail.
    fn push_activity_step(
        &mut self,
        at_ms: u64,
        kind: &str,
        tool: &str,
        target: &str,
        summary: &str,
        ok: bool,
    ) {
        self.recent_steps.push(json!({
            "at_ms": at_ms,
            "kind": kind,
            "tool": tool,
            "target": target,
            "summary": summary,
            "ok": ok,
        }));
        if self.recent_steps.len() > 20 {
            self.recent_steps.drain(..self.recent_steps.len() - 20);
        }
    }

    pub fn to_json(&self) -> Value {
        json!({
            "name": self.name,
            "role": self.role,
            "state": self.state.as_str(),
            "killed": self.killed,
            "chat_id": self.chat_id,
            "model_id": self.model_id,
            "current_task_id": self.current_task_id,
            "cursor_seq": self.cursor_seq,
            "turns": self.turns,
            "trace_count": self.trace_count,
            "last_post_seq": self.last_post_seq,
            "last_error": self.last_error,
            "updated_at_ms": self.updated_at_ms,
            "current_tool": self.current_tool,
            "current_target": self.current_target,
            "current_summary": self.current_summary,
            "current_thought": self.current_thought,
            "current_started_ms": self.current_started_ms,
            "active_model_call": self.active_model_call,
            "recent_steps": self.recent_steps,
        })
    }

    fn to_persisted_json(&self) -> Value {
        json!({
            "name": self.name,
            "role": self.role,
            "brief": self.brief,
            "model_id": self.model_id,
            "killed": self.killed,
            "chat_id": self.chat_id,
            "cursor_seq": self.cursor_seq,
            "turns": self.turns,
            "trace_count": self.trace_count,
            "last_post_seq": self.last_post_seq,
            "current_task_id": self.current_task_id,
            "last_error": self.last_error,
            "updated_at_ms": self.updated_at_ms,
            "messages": self.messages,
            "credential_resumes": self.credential_resumes,
        })
    }

    fn from_persisted_json(v: &Value) -> Option<Self> {
        let mut messages = v
            .get("messages")
            .and_then(|x| x.as_array())
            .cloned()
            .unwrap_or_default();
        prune_poisoned_tool_refusals(&mut messages);
        compact_agent_history(&mut messages);
        Some(AgentRecord {
            name: v.get("name")?.as_str()?.to_string(),
            role: v.get("role")?.as_str()?.to_string(),
            brief: v.get("brief").and_then(|x| x.as_str()).map(String::from),
            model_id: crate::zengo::migrate_legacy_swarm_model(
                "opencode-go",
                v.get("model_id").and_then(|x| x.as_str()).unwrap_or(""),
            )
            .1,
            state: AgentWorkState::Stopped,
            killed: v.get("killed").and_then(|x| x.as_bool()).unwrap_or(false),
            chat_id: v.get("chat_id")?.as_str()?.to_string(),
            cursor_seq: v.get("cursor_seq").and_then(|x| x.as_u64()).unwrap_or(0),
            turns: v.get("turns").and_then(|x| x.as_u64()).unwrap_or(0),
            trace_count: v.get("trace_count").and_then(|x| x.as_u64()).unwrap_or(0),
            last_post_seq: v.get("last_post_seq").and_then(|x| x.as_u64()),
            current_task_id: v.get("current_task_id").and_then(|x| x.as_str()).map(String::from),
            last_error: v.get("last_error").and_then(|x| x.as_str()).map(String::from),
            updated_at_ms: v.get("updated_at_ms").and_then(|x| x.as_u64()).unwrap_or(0),
            generation: 1,
            parked_at_seq: None,
            messages,
            // Ephemeral activity is intentionally not serialized: a restarted
            // worker starts with no stale tool/model state. Old agent files
            // still parse because every new field defaults here.
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_thought: String::new(),
            current_started_ms: 0,
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: v.get("credential_resumes").and_then(|x| x.as_u64()).unwrap_or(0) as u32,
        })
    }
}

#[derive(Clone, Debug)]
pub struct TraceEntry {
    pub seq: u64,
    pub ts_ms: u64,
    pub turn: u64,
    pub kind: String,
    pub summary: String,
    pub data: Value,
}

impl TraceEntry {
    pub fn to_json(&self) -> Value {
        json!({
            "seq": self.seq,
            "ts_ms": self.ts_ms,
            "turn": self.turn,
            "kind": self.kind,
            "summary": self.summary,
            "data": self.data,
        })
    }
}

#[derive(Clone, Debug, Default)]
pub struct QuotaState {
    pub active: bool,
    pub reset_in: Option<String>,
    pub resume_at_ms: Option<u64>,
    pub message: Option<String>,
    pub retries: u32,
}

impl QuotaState {
    pub fn to_json(&self) -> Value {
        json!({
            "active": self.active,
            "reset_in": self.reset_in,
            "resume_at_ms": self.resume_at_ms,
            "message": self.message,
            "retries": self.retries,
        })
    }
}

#[derive(Clone, Debug)]
pub struct StudioLeaseInfo {
    pub holder_agent: String,
    pub task_id: Option<String>,
    pub operation: String,
    pub acquired_at_ms: u64,
}

impl StudioLeaseInfo {
    pub fn to_json(&self) -> Value {
        json!({
            "holder_agent": self.holder_agent,
            "task_id": self.task_id,
            "operation": self.operation,
            "acquired_at_ms": self.acquired_at_ms,
        })
    }
}

#[derive(Clone, Debug)]
pub struct TeamEvent {
    pub event_seq: u64,
    pub ts_ms: u64,
    pub event_kind: String,
    pub payload: Value,
}

// ---------------------------------------------------------------------------
// Internal Studio lease (one sync or playtest at a time across the server)
// ---------------------------------------------------------------------------

pub struct StudioLeaseLock {
    holder: Mutex<Option<StudioLeaseInfo>>,
    cv: Condvar,
}

impl Default for StudioLeaseLock {
    fn default() -> Self {
        Self::new()
    }
}

impl StudioLeaseLock {
    pub fn new() -> Self {
        StudioLeaseLock {
            holder: Mutex::new(None),
            cv: Condvar::new(),
        }
    }

    pub fn current(&self) -> Option<StudioLeaseInfo> {
        self.holder.lock().unwrap_or_else(|e| e.into_inner()).clone()
    }

    pub fn acquire<F>(
        self: &Arc<Self>,
        agent: &str,
        task_id: Option<String>,
        operation: &str,
        cancelled: F,
    ) -> Result<StudioLeaseGuard, String>
    where
        F: Fn() -> bool,
    {
        loop {
            if cancelled() {
                return Err("cancelled while waiting for internal Studio lease".to_string());
            }
            let guard = self.holder.lock().unwrap_or_else(|e| e.into_inner());
            if guard.is_none() {
                let mut g = guard;
                let info = StudioLeaseInfo {
                    holder_agent: agent.to_string(),
                    task_id,
                    operation: operation.to_string(),
                    acquired_at_ms: now_ms(),
                };
                *g = Some(info);
                return Ok(StudioLeaseGuard { lock: Arc::clone(self) });
            }
            let (g, _) = self.cv.wait_timeout(guard, Duration::from_millis(80)).unwrap_or_else(|e| e.into_inner());
            drop(g);
        }
    }
}

pub struct StudioLeaseGuard {
    lock: Arc<StudioLeaseLock>,
}

impl Drop for StudioLeaseGuard {
    fn drop(&mut self) {
        *self.lock.holder.lock().unwrap_or_else(|e| e.into_inner()) = None;
        self.lock.cv.notify_all();
    }
}

// ---------------------------------------------------------------------------
// Quota-aware concurrency scheduler
// ---------------------------------------------------------------------------

struct SchedulerInner {
    max_concurrency: usize,
    active_calls: usize,
    peak_concurrency: usize,
    quota: QuotaState,
    stopped: bool,
}

pub struct QuotaScheduler {
    inner: Mutex<SchedulerInner>,
    cv: Condvar,
}

impl QuotaScheduler {
    pub fn new(max_concurrency: usize) -> Self {
        QuotaScheduler {
            inner: Mutex::new(SchedulerInner {
                max_concurrency: max_concurrency.clamp(1, 16),
                active_calls: 0,
                peak_concurrency: 0,
                quota: QuotaState::default(),
                stopped: false,
            }),
            cv: Condvar::new(),
        }
    }

    pub fn snapshot(&self) -> (usize, usize, usize, QuotaState) {
        let st = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        (
            st.max_concurrency,
            st.active_calls,
            st.peak_concurrency,
            st.quota.clone(),
        )
    }

    pub fn set_stopped(&self, stopped: bool) {
        {
            let mut st = self.inner.lock().unwrap_or_else(|e| e.into_inner());
            st.stopped = stopped;
            if !stopped {
                st.quota.active = false;
                st.quota.resume_at_ms = None;
            }
        }
        self.cv.notify_all();
    }

    pub fn clear_quota_on_success(&self) -> bool {
        let mut st = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let was_active = st.quota.active || st.quota.retries > 0;
        if was_active {
            st.quota = QuotaState::default();
            self.cv.notify_all();
        }
        was_active
    }

    pub fn record_quota_error(&self, reset_in: Option<String>, backoff_ms: u64, message: String) -> QuotaState {
        let mut st = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let retries = st.quota.retries.saturating_add(1);
        let resume_at = now_ms().saturating_add(backoff_ms.max(10));
        st.quota = QuotaState {
            active: true,
            reset_in,
            resume_at_ms: Some(resume_at),
            message: Some(message),
            retries,
        };
        let snap = st.quota.clone();
        self.cv.notify_all();
        snap
    }

    pub fn acquire<F>(self: &Arc<Self>, cancelled: F) -> Result<ModelCallPermit, String>
    where
        F: Fn() -> bool,
    {
        loop {
            if cancelled() {
                return Err("run or agent stopped".to_string());
            }
            let mut st = self.inner.lock().unwrap_or_else(|e| e.into_inner());
            if st.stopped {
                return Err("run or agent stopped".to_string());
            }
            if st.quota.active {
                let now = now_ms();
                if let Some(until) = st.quota.resume_at_ms {
                    if now < until {
                        let wait = Duration::from_millis((until - now).min(150));
                        let (g, _) = self.cv.wait_timeout(st, wait).unwrap_or_else(|e| e.into_inner());
                        drop(g);
                        continue;
                    }
                }
                // Backoff window elapsed: release gate for the retry probe.
                st.quota.active = false;
                st.quota.resume_at_ms = None;
            }
            if st.active_calls < st.max_concurrency {
                st.active_calls += 1;
                if st.active_calls > st.peak_concurrency {
                    st.peak_concurrency = st.active_calls;
                }
                return Ok(ModelCallPermit {
                    sched: Arc::clone(self),
                });
            }
            let (g, _) = self
                .cv
                .wait_timeout(st, Duration::from_millis(100))
                .unwrap_or_else(|e| e.into_inner());
            drop(g);
        }
    }
}

pub struct ModelCallPermit {
    sched: Arc<QuotaScheduler>,
}

impl Drop for ModelCallPermit {
    fn drop(&mut self) {
        let mut st = self.sched.inner.lock().unwrap_or_else(|e| e.into_inner());
        st.active_calls = st.active_calls.saturating_sub(1);
        self.sched.cv.notify_all();
    }
}

/// Parse an agy/OpenAI quota or 429 error into `(reset_phrase, backoff_ms)`.
pub fn parse_quota_error(err: &str) -> Option<(Option<String>, u64)> {
    let low = err.to_ascii_lowercase();
    let is_quota = low.contains("out of quota")
        || low.contains("quota reached")
        || low.contains("quota exceeded")
        || low.contains("rate limit")
        || low.contains("rate_limit")
        || has_http_status_token(&low, "429");
    if !is_quota {
        return None;
    }
    let phrase = extract_reset_phrase(err);
    let mut backoff_ms = phrase
        .as_deref()
        .and_then(parse_duration_ms)
        .unwrap_or(15_000);
    if let Ok(cap) = std::env::var("OPENRO_TEAMWORK_BACKOFF_CAP_MS") {
        if let Ok(cap_ms) = cap.trim().parse::<u64>() {
            backoff_ms = backoff_ms.min(cap_ms.max(10));
        }
    }
    Some((phrase, backoff_ms))
}

fn has_http_status_token(low: &str, code: &str) -> bool {
    let bytes = low.as_bytes();
    for (idx, _) in low.match_indices(code) {
        let before_ok = idx == 0
            || (!bytes[idx - 1].is_ascii_digit()
                && bytes[idx - 1] != b':'
                && bytes[idx - 1] != b'.');
        let after_idx = idx + code.len();
        let after_ok = after_idx >= bytes.len()
            || (!bytes[after_idx].is_ascii_digit() && bytes[after_idx] != b'.');
        if before_ok && after_ok {
            return true;
        }
    }
    false
}

/// True when a non-quota model/CLI/HTTP failure looks transient and worth auto-retrying
/// (`empty conversation id`, `timed out`, `connection reset`, `502`/`503`).
pub fn is_transient_model_error(err: &str) -> bool {
    if parse_quota_error(err).is_some() {
        return false;
    }
    let low = err.to_ascii_lowercase();
    low.contains("empty conversation id")
        || low.contains("timed out")
        || low.contains("took longer than")
        // The CLI says this when its model list fetch hiccups, even for a listed model.
        || low.contains("is not recognized as a known model")
        || low.contains("connection reset")
        || low.contains("econnreset")
        || low.contains("etimedout")
        || low.contains("broken pipe")
        || low.contains("unexpected eof")
        || low.contains("bad gateway")
        || low.contains("service unavailable")
        || low.contains("gateway timeout")
        || has_http_status_token(&low, "502")
        || has_http_status_token(&low, "503")
        || has_http_status_token(&low, "504")
        || (low.contains("opencode cli returned no text")
            && (low.contains("step_finish")
                || low.contains("step-finish")
                || low.contains("exitstatus(0)")
                || low.contains("exit status: 0")))
}

fn transient_retry_backoff_ms_with_cap(retry_idx: usize, cap_ms: Option<u64>) -> u64 {
    let mut ms = match retry_idx {
        0 => 5_000,
        _ => 15_000,
    };
    if let Some(c) = cap_ms {
        ms = ms.min(c.max(10));
    }
    ms
}

fn transient_retry_backoff_ms(retry_idx: usize) -> u64 {
    let cap = std::env::var("OPENRO_TEAMWORK_BACKOFF_CAP_MS")
        .ok()
        .and_then(|s| s.trim().parse::<u64>().ok());
    transient_retry_backoff_ms_with_cap(retry_idx, cap)
}

/// Jittered variant used for credential refreshes. Reuses the same
/// OPENRO_TEAMWORK_BACKOFF_CAP_MS ceiling as ordinary transient retries.
fn jittered_credential_backoff_ms(retry_idx: usize) -> u64 {
    let cap = std::env::var("OPENRO_TEAMWORK_BACKOFF_CAP_MS")
        .ok()
        .and_then(|s| s.trim().parse::<u64>().ok());
    let base = transient_retry_backoff_ms_with_cap(retry_idx, cap);
    let jitter = now_ms() % 750;
    match cap {
        Some(c) => base.saturating_add(jitter).min(c.max(10)),
        None => base.saturating_add(jitter),
    }
}

fn wait_transient_backoff(
    handle: &Arc<RunHandle>,
    agent_name: &str,
    gen: u64,
    backoff_ms: u64,
) -> bool {
    let deadline = std::time::Instant::now() + Duration::from_millis(backoff_ms);
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    loop {
        if st.stop_requested || st.status != RunStatus::Running {
            return true;
        }
        let Some(idx) = st.agent_index(agent_name) else {
            return true;
        };
        if st.roster[idx].killed || st.roster[idx].generation != gen {
            return true;
        }
        let now = std::time::Instant::now();
        if now >= deadline {
            return false;
        }
        let (guard, _) = handle
            .wake_cv
            .wait_timeout(st, deadline.saturating_duration_since(now))
            .unwrap_or_else(|e| e.into_inner());
        st = guard;
    }
}

fn extract_reset_phrase(raw: &str) -> Option<String> {
    let low = raw.to_ascii_lowercase();
    let idx = low.find("resets in")?;
    let after = raw[idx + "resets in".len()..].trim_start();
    let mut end = 0;
    for (i, ch) in after.char_indices() {
        if ch.is_ascii_alphanumeric() || ch == ' ' {
            end = i + ch.len_utf8();
        } else {
            break;
        }
    }
    let tok = after[..end].trim();
    if tok.is_empty() {
        None
    } else {
        Some(tok.to_string())
    }
}

fn parse_duration_ms(phrase: &str) -> Option<u64> {
    let mut total_ms: u64 = 0;
    let mut matched = false;
    let bytes = phrase.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        if !bytes[i].is_ascii_digit() {
            i += 1;
            continue;
        }
        let start = i;
        while i < bytes.len() && bytes[i].is_ascii_digit() {
            i += 1;
        }
        let num: u64 = phrase[start..i].parse().ok()?;
        while i < bytes.len() && bytes[i] == b' ' {
            i += 1;
        }
        let unit_start = i;
        while i < bytes.len() && bytes[i].is_ascii_alphabetic() {
            i += 1;
        }
        let unit = phrase[unit_start..i].to_ascii_lowercase();
        let mult = match unit.as_str() {
            "ms" | "msec" | "msecs" => 1,
            "s" | "sec" | "secs" | "second" | "seconds" => 1_000,
            "m" | "min" | "mins" | "minute" | "minutes" => 60_000,
            "h" | "hr" | "hrs" | "hour" | "hours" => 3_600_000,
            "d" | "day" | "days" => 86_400_000,
            _ => continue,
        };
        total_ms = total_ms.saturating_add(num.saturating_mul(mult));
        matched = true;
    }
    if matched { Some(total_ms) } else { None }
}

// ---------------------------------------------------------------------------
// Path jailing & normalization
// ---------------------------------------------------------------------------

pub fn normalize_rel_path(project_dir: &Path, raw: &str, for_write: bool) -> Result<String, String> {
    let replaced = raw.trim().replace('\\', "/");
    let trimmed = replaced.trim_start_matches("./");
    if trimmed.is_empty() || trimmed == "." {
        return Err("path must not be empty".to_string());
    }
    if trimmed.contains('\0') {
        return Err("path must not contain NUL bytes".to_string());
    }
    let p = Path::new(trimmed);
    if p.is_absolute()
        || p.components()
            .any(|c| !matches!(c, Component::Normal(_) | Component::CurDir))
    {
        return Err(format!("path '{raw}' must stay inside the project folder"));
    }
    let segs: Vec<&str> = trimmed.split('/').filter(|s| !s.is_empty() && *s != ".").collect();
    if segs.is_empty() {
        return Err("path must not be empty".to_string());
    }
    let norm = segs.join("/");
    if segs[0] == ".git" || segs.contains(&".git") {
        return Err("the .git folder is off limits".to_string());
    }
    if segs[0] == ".openro" && (for_write || norm != ".openro/game-spec.json") {
        return Err("the .openro folder is managed by OpenRO".to_string());
    }
    if for_write {
        if segs[0] == "build" {
            return Err("build/ is OpenRO's output folder; it cannot be edited as source".to_string());
        }
        if norm == "openro.project.json" || norm.ends_with(".lock.json") {
            return Err(format!("{norm} is managed by OpenRO and cannot be overwritten directly"));
        }
    }
    // Check symlink containment on the deepest existing ancestor.
    let root_canon = project_dir
        .canonicalize()
        .map_err(|e| format!("project folder {}: {e}", project_dir.display()))?;
    let joined = project_dir.join(&norm);
    let mut probe = joined.clone();
    while !probe.exists() {
        if !probe.pop() {
            break;
        }
    }
    let canon = probe
        .canonicalize()
        .map_err(|e| format!("path '{norm}': {e}"))?;
    if !canon.starts_with(&root_canon) {
        return Err(format!("path '{raw}' escapes the project folder"));
    }
    if crate::secrets::is_off_limits(&joined) || (for_write && crate::secrets::touches_off_limits(&joined)) {
        return Err(format!("'{norm}': {}", crate::secrets::PROTECTED_MSG));
    }
    Ok(norm)
}

fn sanitize_agent_name(raw: &str) -> Result<String, String> {
    let s = raw.trim().to_ascii_lowercase();
    if s.is_empty()
        || s.len() > 32
        || s == "all"
        || s == "human"
        || s == "system"
        || !s.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_'))
        || !s.chars().next().is_some_and(|c| c.is_ascii_alphanumeric())
    {
        return Err(format!("invalid agent name '{raw}'"));
    }
    Ok(s)
}

// ---------------------------------------------------------------------------
// Per-run state + persistence
// ---------------------------------------------------------------------------

pub struct RunState {
    pub id: String,
    pub goal: String,
    pub project_id: Option<String>,
    pub project_dir: PathBuf,
    pub storage_dir: PathBuf,
    pub status: RunStatus,
    pub model_id: String,
    pub provider: String,
    pub created_at_ms: u64,
    pub updated_at_ms: u64,
    pub board: Board,
    pub roster: Vec<AgentRecord>,
    pub tasks: Vec<Task>,
    pub claims: BTreeMap<String, FileClaim>,
    pub next_task_num: u64,
    pub events: VecDeque<TeamEvent>,
    pub next_event_seq: u64,
    pub stop_requested: bool,
    pub visual_critique_blocks: BTreeMap<String, String>,
}

impl RunState {
    fn agent_index(&self, name: &str) -> Option<usize> {
        self.roster
            .iter()
            .position(|a| a.name.eq_ignore_ascii_case(name))
    }

    fn task_index(&self, id: &str) -> Option<usize> {
        self.tasks.iter().position(|t| t.id == id)
    }

    fn emit_event(&mut self, kind: &str, payload: Value) {
        let seq = self.next_event_seq;
        self.next_event_seq += 1;
        if self.events.len() >= MAX_SSE_RING {
            self.events.pop_front();
        }
        let mut p = payload;
        if let Some(o) = p.as_object_mut() {
            o.insert("event_seq".into(), json!(seq));
            o.insert("run_id".into(), json!(self.id));
        }
        self.events.push_back(TeamEvent {
            event_seq: seq,
            ts_ms: now_ms(),
            event_kind: kind.to_string(),
            payload: p,
        });
    }

    fn append_board(
        &mut self,
        author: &str,
        kind: BoardKind,
        text: &str,
        task_id: Option<String>,
    ) -> Result<BoardMessage, String> {
        let msg = self.board.append(author, kind, text, task_id)?;
        if let Some(idx) = self.agent_index(author) {
            self.roster[idx].last_post_seq = Some(msg.seq);
        }
        self.updated_at_ms = msg.ts_ms;
        self.emit_event("board", json!({ "ts_ms": msg.ts_ms, "message": msg.to_json() }));
        auto_reopen_done_tasks_for_message(self, author, kind, text, &msg.mentions);
        Ok(msg)
    }

    /// Single mirror point: every trace kind updates the live roster row so
    /// the UI sees tool/model activity without polling raw trace files.
    fn update_agent_activity(&mut self, idx: usize, entry: &TraceEntry) {
        let a = &mut self.roster[idx];
        let at_ms = entry.ts_ms;
        let summary = entry.summary.clone();
        let tool = entry.data.get("tool").and_then(Value::as_str).unwrap_or("");
        match entry.kind.as_str() {
            "prompt" => {
                a.active_model_call = Some(json!({
                    "model_id": a.model_id,
                    "turn": entry.turn,
                    "streaming": true,
                    "in_flight": true,
                    "started_at_ms": at_ms,
                }));
            }
            "model_reply" => {
                a.active_model_call = None;
                if let Some(thought) = entry.data.get("thought").and_then(Value::as_str) {
                    let clean = thought.trim();
                    if !clean.is_empty() {
                        a.current_thought = clean.to_string();
                        let dup = a
                            .recent_steps
                            .last()
                            .and_then(|s| s.get("summary").and_then(Value::as_str))
                            == Some(clean);
                        if !dup {
                            a.push_activity_step(at_ms, "thought", "", "", clean, true);
                        }
                    }
                }
            }
            "tool_call" => {
                let target = trace_target(&entry.data);
                a.current_tool = tool.to_string();
                a.current_target = target.clone();
                a.current_summary = summary.clone();
                a.current_started_ms = at_ms;
                a.push_activity_step(at_ms, &entry.kind, tool, &target, &summary, true);
            }
            "tool_result" => {
                let ok = entry.data.get("ok").and_then(Value::as_bool).unwrap_or(true);
                a.push_activity_step(at_ms, &entry.kind, tool, "", &summary, ok);
                a.current_tool.clear();
                a.current_target.clear();
                a.current_started_ms = 0;
                a.current_summary = summary.clone();
            }
            "transient_retry" | "quota_backoff" | "error" => {
                a.push_activity_step(at_ms, &entry.kind, "", "", &summary, false);
            }
            _ => {}
        }
    }

    fn append_trace(&mut self, agent_name: &str, turn: u64, kind: &str, summary: &str, data: Value) {
        let Some(idx) = self.agent_index(agent_name) else { return };
        let seq = self.roster[idx].trace_count + 1;
        self.roster[idx].trace_count = seq;
        let entry = TraceEntry {
            seq,
            ts_ms: now_ms(),
            turn,
            kind: kind.to_string(),
            summary: summary.to_string(),
            data,
        };
        self.update_agent_activity(idx, &entry);
        let trace_path = self.storage_dir.join("traces").join(format!("{}.jsonl", self.roster[idx].name));
        if let Some(parent) = trace_path.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(&trace_path) {
            let _ = writeln!(f, "{}", entry.to_json());
            let _ = f.flush();
        }
        self.emit_event(
            "trace",
            json!({
                "ts_ms": entry.ts_ms,
                "agent": self.roster[idx].name,
                "trace": entry.to_json(),
            }),
        );
    }

    fn save_agent_file(&self, agent_name: &str) {
        let Some(idx) = self.agent_index(agent_name) else { return };
        let a = &self.roster[idx];
        let path = self.storage_dir.join("agents").join(format!("{}.json", a.name));
        let _ = write_json_atomic(&path, &a.to_persisted_json());
    }

    fn save_tasks_file(&self) {
        let path = self.storage_dir.join("tasks.json");
        let val = json!({
            "next_task_num": self.next_task_num,
            "tasks": self.tasks.iter().map(Task::to_persisted_json).collect::<Vec<_>>(),
            "claims": self.claims.values().map(FileClaim::to_json).collect::<Vec<_>>(),
        });
        let _ = write_json_atomic(&path, &val);
    }

    fn save_run_file(&self, max_concurrency: usize, quota: &QuotaState) {
        let path = self.storage_dir.join("run.json");
        let val = json!({
            "id": self.id,
            "goal": self.goal,
            "project_id": self.project_id,
            "project_dir": self.project_dir.to_string_lossy(),
            "storage_dir": self.storage_dir.to_string_lossy(),
            "status": self.status.as_str(),
            "model_id": self.model_id,
            "provider": self.provider,
            "max_concurrency": max_concurrency,
            "quota": quota.to_json(),
            "roster_order": self.roster.iter().map(|a| a.name.clone()).collect::<Vec<_>>(),
            "created_at_ms": self.created_at_ms,
            "updated_at_ms": self.updated_at_ms,
        });
        let _ = write_json_atomic(&path, &val);
    }

    fn set_agent_state(&mut self, name: &str, new_state: AgentWorkState) {
        let Some(idx) = self.agent_index(name) else { return };
        if self.roster[idx].state != new_state {
            self.roster[idx].state = new_state;
            self.roster[idx].updated_at_ms = now_ms();
            let snap = self.roster[idx].to_json();
            self.emit_event("roster", json!({ "ts_ms": now_ms(), "agent": snap }));
        }
    }

    fn deps_satisfied(&self, task: &Task) -> bool {
        task.depends_on.iter().all(|dep_id| {
            self.tasks
                .iter()
                .find(|t| t.id == *dep_id)
                .is_some_and(|t| t.status == TaskStatus::Done)
        })
    }

    fn agent_has_work(&self, idx: usize) -> bool {
        let a = &self.roster[idx];
        if a.killed || self.status != RunStatus::Running {
            return false;
        }
        if self.board.mentions_for_since(&a.name, a.cursor_seq) {
            return true;
        }
        if a.parked_at_seq.is_some_and(|p| p >= self.board.latest_seq()) {
            return false;
        }
        if a.role == "verifier" {
            return self.tasks.iter().any(|t| {
                t.status == TaskStatus::AwaitingVerification
                    && t.verifier.eq_ignore_ascii_case(&a.name)
            });
        }
        if a.role == "coordinator" {
            let all_done = !self.tasks.is_empty()
                && self
                    .tasks
                    .iter()
                    .all(|t| matches!(t.status, TaskStatus::Done | TaskStatus::Cancelled));
            return all_done;
        }
        self.tasks.iter().any(|t| {
            t.owner.eq_ignore_ascii_case(&a.name)
                && matches!(
                    t.status,
                    TaskStatus::InProgress | TaskStatus::ChangesRequested | TaskStatus::Pending
                )
                && self.deps_satisfied(t)
        })
    }

    fn summary_json(
        &self,
        max_concurrency: usize,
        active_calls: usize,
        quota: &QuotaState,
    ) -> Value {
        let tasks_done = self
            .tasks
            .iter()
            .filter(|t| t.status == TaskStatus::Done)
            .count();
        json!({
            "id": self.id,
            "goal": self.goal,
            "project_id": self.project_id,
            "project_dir": self.project_dir.to_string_lossy(),
            "storage_dir": self.storage_dir.to_string_lossy(),
            "status": self.status.as_str(),
            "model_id": self.model_id,
            "provider": self.provider,
            "max_concurrency": max_concurrency,
            "active_model_calls": active_calls,
            "board_seq": self.board.latest_seq(),
            "tasks_total": self.tasks.len(),
            "tasks_done": tasks_done,
            "agents": self.roster.iter().map(|a| json!({
                "name": a.name,
                "role": a.role,
                "state": a.state.as_str(),
                "killed": a.killed,
            })).collect::<Vec<_>>(),
            "quota": quota.to_json(),
            "created_at_ms": self.created_at_ms,
            "updated_at_ms": self.updated_at_ms,
        })
    }

    fn detail_json(
        &self,
        max_concurrency: usize,
        active_calls: usize,
        peak_concurrency: usize,
        quota: &QuotaState,
        studio_lease: Option<&StudioLeaseInfo>,
        since_board_seq: u64,
    ) -> Value {
        let board_items: Vec<Value> = if since_board_seq > 0 {
            self.board
                .since(since_board_seq)
                .into_iter()
                .map(|m| m.to_json())
                .collect()
        } else {
            self.board.all().iter().map(BoardMessage::to_json).collect()
        };
        json!({
            "run": {
                "id": self.id,
                "goal": self.goal,
                "project_id": self.project_id,
                "project_dir": self.project_dir.to_string_lossy(),
                "storage_dir": self.storage_dir.to_string_lossy(),
                "status": self.status.as_str(),
                "model_id": self.model_id,
                "provider": self.provider,
                "max_concurrency": max_concurrency,
                "active_model_calls": active_calls,
                "peak_concurrency": peak_concurrency,
                "board_seq": self.board.latest_seq(),
                "studio_lease": studio_lease.map(StudioLeaseInfo::to_json),
                "quota": quota.to_json(),
                "created_at_ms": self.created_at_ms,
                "updated_at_ms": self.updated_at_ms,
            },
            "roster": self.roster.iter().map(AgentRecord::to_json).collect::<Vec<_>>(),
            "tasks": self.tasks.iter().map(Task::to_json).collect::<Vec<_>>(),
            "claims": self.claims.values().map(FileClaim::to_json).collect::<Vec<_>>(),
            "board": board_items,
            "signal": self.compute_signal_json(),
        })
    }

    fn compute_signal_json(&self) -> Value {
        use std::collections::{BTreeMap, BTreeSet};
        let mut by_path: BTreeMap<String, (BTreeSet<String>, BTreeSet<String>)> = BTreeMap::new();
        for t in &self.tasks {
            let dept = t.owner.clone();
            for p in t.claimed_files.iter().chain(t.written_files.iter()) {
                let norm = p.trim().replace('\\', "/");
                if norm.is_empty() {
                    continue;
                }
                let e = by_path.entry(norm).or_default();
                e.0.insert(dept.clone());
                e.1.insert(t.id.clone());
            }
        }
        let overlaps: Vec<Value> = by_path
            .into_iter()
            .filter(|(_, (depts, tasks))| depts.len() >= 2 && tasks.len() >= 2)
            .map(|(path, (depts, tasks))| {
                json!({
                    "path": path,
                    "departments": depts.into_iter().collect::<Vec<_>>(),
                    "brief_ids": tasks.into_iter().collect::<Vec<_>>(),
                })
            })
            .collect();
        let missing_critic: Vec<Value> = self
            .tasks
            .iter()
            .filter(|t| matches!(t.status, TaskStatus::Done | TaskStatus::AwaitingVerification))
            .filter(|t| {
                let crit = t.verify_report.as_ref().is_some_and(|vr| {
                    vr.passed && vr.verifier.to_ascii_lowercase().starts_with("critic")
                });
                !crit
            })
            .map(|t| {
                json!({
                    "brief_id": t.id,
                    "title": t.title,
                    "owner": t.owner,
                    "status": t.status.as_str(),
                })
            })
            .collect();
        let all_msgs = self.board.all();
        let mut signal_posts = 0usize;
        let mut chatter_posts = 0usize;
        for m in all_msgs {
            let low = m.text.trim().to_ascii_lowercase();
            let ack = matches!(low.trim_end_matches(|c: char| !c.is_ascii_alphanumeric()), "ok" | "ready" | "hello" | "hi" | "thanks" | "ack");
            if !ack && (!m.mentions.is_empty() || low.contains('.') || low.contains('/') || low.len() >= 48 || !matches!(m.kind, BoardKind::System)) {
                signal_posts += 1;
            } else {
                chatter_posts += 1;
            }
        }
        let total_posts = all_msgs.len();
        let signal_ratio_pct = if total_posts == 0 { 100 } else { (signal_posts * 100) / total_posts };
        json!({
            "total_posts": total_posts,
            "signal_posts": signal_posts,
            "chatter_posts": chatter_posts,
            "signal_ratio_pct": signal_ratio_pct,
            "overlap_count": overlaps.len(),
            "overlaps": overlaps,
            "missing_critic_count": missing_critic.len(),
            "missing_critic": missing_critic,
        })
    }
}

pub struct RunHandle {
    pub state: Mutex<RunState>,
    pub wake_cv: Condvar,
    pub sse_cv: Condvar,
    pub scheduler: Arc<QuotaScheduler>,
    pub sse_clients: AtomicUsize,
}

impl RunHandle {
    fn notify_all(&self) {
        self.wake_cv.notify_all();
        self.sse_cv.notify_all();
    }
}

// ---------------------------------------------------------------------------
// TeamworkManager (owned by Shared)
// ---------------------------------------------------------------------------

pub struct TeamworkManager {
    data_dir: Option<PathBuf>,
    runs: Mutex<BTreeMap<String, Arc<RunHandle>>>,
    studio_lease: Arc<StudioLeaseLock>,
    next_run_seq: std::sync::atomic::AtomicU64,
}

impl TeamworkManager {
    /// True while any team run is working. A run left open waiting for the person is not.
    pub fn building(&self) -> bool {
        self.runs.lock().unwrap_or_else(|e| e.into_inner()).values().any(|h| {
            let st = h.state.lock().unwrap_or_else(|e| e.into_inner());
            st.status == RunStatus::Running
                && !st.stop_requested
                && (st.roster.iter().any(|a| matches!(a.state, AgentWorkState::Working | AgentWorkState::Retrying))
                    // A hand-off between agents can leave everyone waiting for a moment.
                    || now_ms().saturating_sub(st.updated_at_ms) < 60_000)
        })
    }

    pub fn in_memory() -> Arc<Self> {
        Arc::new(TeamworkManager {
            data_dir: None,
            runs: Mutex::new(BTreeMap::new()),
            studio_lease: Arc::new(StudioLeaseLock::new()),
            next_run_seq: std::sync::atomic::AtomicU64::new(1),
        })
    }

    pub fn open(data_dir: PathBuf) -> Arc<Self> {
        let mgr = Arc::new(TeamworkManager {
            data_dir: Some(data_dir),
            runs: Mutex::new(BTreeMap::new()),
            studio_lease: Arc::new(StudioLeaseLock::new()),
            next_run_seq: std::sync::atomic::AtomicU64::new(1),
        });
        mgr.load_existing();
        mgr
    }

    pub fn studio_lease(&self) -> Option<StudioLeaseInfo> {
        self.studio_lease.current()
    }

    /// Detect any agent stuck in `Working` beyond `STALLED_WORKER_TIMEOUT_MS`
    /// without advancing its active tool/turn, cancel that generation, and spawn
    /// a fresh worker generation so a hung step never wedges the whole swarm.
    pub fn recover_stalled_workers(self: &Arc<Self>, shared: &Arc<Shared>) -> usize {
        let handles: Vec<Arc<RunHandle>> = self.runs.lock().unwrap_or_else(|e| e.into_inner()).values().cloned().collect();
        let now = now_ms();
        let mut recovered = 0usize;
        for handle in handles {
            let mut to_respawn: Vec<(String, u64)> = Vec::new();
            {
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                if st.status != RunStatus::Running || st.stop_requested {
                    continue;
                }
                let mut stalled_names: Vec<(String, String, u64, u64)> = Vec::new();
                for a in &st.roster {
                    if a.killed || a.state != AgentWorkState::Working || a.current_started_ms == 0 {
                        continue;
                    }
                    let elapsed = now.saturating_sub(a.current_started_ms);
                    let timeout_ms = stall_timeout_for_tool(&a.current_tool);
                    if elapsed >= timeout_ms {
                        stalled_names.push((a.name.clone(), a.current_tool.clone(), elapsed, timeout_ms));
                    }
                }
                for (name, tool, elapsed, timeout_ms) in stalled_names {
                    let Some(idx) = st.agent_index(&name) else { continue };
                    st.roster[idx].generation += 1;
                    let new_gen = st.roster[idx].generation;
                    st.roster[idx].state = AgentWorkState::Retrying;
                    let secs = elapsed / 1000;
                    let tool_label = if tool.is_empty() { "model_turn" } else { tool.as_str() };
                    let msg = format!(
                        "{name} stalled in {tool_label} for {secs}s (> {}s cap); auto-restarting generation {new_gen}",
                        timeout_ms / 1000
                    );
                    st.roster[idx].last_error = Some(msg.clone());
                    st.roster[idx].current_tool.clear();
                    st.roster[idx].current_target.clear();
                    st.roster[idx].current_summary.clear();
                    st.roster[idx].current_started_ms = 0;
                    st.roster[idx].active_model_call = None;
                    let turn = st.roster[idx].turns;
                    st.append_trace(
                        &name,
                        turn,
                        "stall_recovery",
                        &msg,
                        json!({ "tool": tool_label, "elapsed_ms": elapsed, "generation": new_gen }),
                    );
                    let _ = st.append_board(
                        "system",
                        BoardKind::Post,
                        &format!("@{name} @coordinator [stall_recovery] {msg}. Resume or skip the hung step with a lighter fallback."),
                        None,
                    );
                    to_respawn.push((name, new_gen));
                    recovered += 1;
                }
            }
            if !to_respawn.is_empty() {
                handle.notify_all();
                for (name, new_gen) in to_respawn {
                    spawn_worker(shared, self, &handle, name, new_gen);
                }
            }
        }
        recovered
    }

    pub fn shutdown(&self) {
        let handles: Vec<Arc<RunHandle>> = self.runs.lock().unwrap_or_else(|e| e.into_inner()).values().cloned().collect();
        for h in handles {
            {
                let mut st = h.state.lock().unwrap_or_else(|e| e.into_inner());
                st.stop_requested = true;
            }
            h.scheduler.set_stopped(true);
            h.notify_all();
        }
    }

    fn load_existing(&self) {
        let Some(data_dir) = &self.data_dir else { return };
        let mut storage_dirs = BTreeSet::<PathBuf>::new();
        // 1. Persisted run index
        let idx_path = data_dir.join("teamwork-runs.json");
        if let Ok(text) = std::fs::read_to_string(&idx_path) {
            if let Ok(v) = serde_json::from_str::<Value>(&text) {
                if let Some(arr) = v.get("runs").and_then(|x| x.as_array()) {
                    for item in arr {
                        if let Some(p) = item.as_str() {
                            storage_dirs.insert(PathBuf::from(p));
                        }
                    }
                }
            }
        }
        // 2. Scan default project storage and known workspace roots
        let mut scan_roots = vec![data_dir.join("teamwork-default")];
        if let Ok(text) = std::fs::read_to_string(data_dir.join("projects.json")) {
            if let Ok(v) = serde_json::from_str::<Value>(&text) {
                for key in ["opened", "roots"] {
                    if let Some(arr) = v.get(key).and_then(|x| x.as_array()) {
                        for p in arr.iter().filter_map(|x| x.as_str()) {
                            let pb = PathBuf::from(p);
                            scan_roots.push(pb.clone());
                            if let Ok(entries) = std::fs::read_dir(&pb) {
                                for e in entries.flatten() {
                                    if e.path().is_dir() {
                                        scan_roots.push(e.path());
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        if let Ok(ws) = std::env::var("OPENRO_WORKSPACE") {
            for root in ws.split(':').filter(|s| !s.trim().is_empty()) {
                let pb = PathBuf::from(root);
                scan_roots.push(pb.clone());
                if let Ok(entries) = std::fs::read_dir(&pb) {
                    for e in entries.flatten() {
                        if e.path().is_dir() {
                            scan_roots.push(e.path());
                        }
                    }
                }
            }
        }
        for root in scan_roots {
            let tw_root = root.join(".openro/teamwork");
            if let Ok(entries) = std::fs::read_dir(&tw_root) {
                for e in entries.flatten() {
                    if e.path().is_dir() && e.path().join("run.json").is_file() {
                        storage_dirs.insert(e.path());
                    }
                }
            }
        }

        let mut loaded = self.runs.lock().unwrap_or_else(|e| e.into_inner());
        for sdir in storage_dirs {
            if !sdir.join("run.json").is_file() {
                continue;
            }
            match load_run_from_dir(&sdir) {
                Ok((handle, _was_running)) => {
                    let id = handle.state.lock().unwrap_or_else(|e| e.into_inner()).id.clone();
                    loaded.insert(id, handle);
                }
                // Unreadable run record: set it aside (bytes kept) instead of hiding it forever.
                Err(e) if e.starts_with("parse run.json") || e.starts_with("run.json missing") => {
                    crate::server::backup_corrupt(&sdir.join("run.json"));
                }
                Err(_) => {}
            }
        }
    }

    /// Resume any runs loaded from disk whose status was `running` before restart.
    pub fn resume_pending_runs(self: &Arc<Self>, shared: &Arc<Shared>) {
        if std::env::var("OPENRO_TEAMWORK_NO_AUTORESUME")
            .ok()
            .is_some_and(|v| v == "1" || v.eq_ignore_ascii_case("true"))
        {
            return;
        }
        let handles: Vec<Arc<RunHandle>> = self.runs.lock().unwrap_or_else(|e| e.into_inner()).values().cloned().collect();
        for h in handles {
            let should_resume = {
                let mut st = h.state.lock().unwrap_or_else(|e| e.into_inner());
                if st.status == RunStatus::Running {
                    st.stop_requested = false;
                    let _ = st.append_board(
                        "system",
                        BoardKind::System,
                        "Resumed teamwork run after OpenRO restart.",
                        None,
                    );
                    let max_c = h.scheduler.snapshot().0;
                    let q = h.scheduler.snapshot().3;
                    st.save_run_file(max_c, &q);
                    true
                } else {
                    false
                }
            };
            if should_resume {
                h.scheduler.set_stopped(false);
                spawn_all_workers(shared, self, &h);
            }
        }
    }

    fn save_index(&self) {
        let Some(data_dir) = &self.data_dir else { return };
        let runs = self.runs.lock().unwrap_or_else(|e| e.into_inner());
        let dirs: Vec<String> = runs
            .values()
            .map(|h| h.state.lock().unwrap_or_else(|e| e.into_inner()).storage_dir.to_string_lossy().into_owned())
            .collect();
        let _ = write_json_atomic(&data_dir.join("teamwork-runs.json"), &json!({ "runs": dirs }));
    }

    pub fn get(&self, id: &str) -> Option<Arc<RunHandle>> {
        self.runs.lock().unwrap_or_else(|e| e.into_inner()).get(id).cloned()
    }

    /// v1.52.0 glue: a swarm resume passes the swarm id, while the bound
    /// Teamwork run is keyed by its own id. Resolve through the persisted
    /// snapshot stored under the run's project dir. Only a real on-disk
    /// binding counts; a guess never resurrects an unrelated run.
    pub fn find_run_by_swarm_id(&self, swarm_id: &str) -> Option<Arc<RunHandle>> {
        let runs: Vec<Arc<RunHandle>> = self.runs.lock().unwrap_or_else(|e| e.into_inner()).values().cloned().collect();
        runs.into_iter().find(|h| {
            let st = h.state.lock().unwrap_or_else(|e| e.into_inner());
            crate::swarm_default::safe_swarm_run_path(&st.project_dir, swarm_id)
                .is_ok_and(|p| p.is_file())
        })
    }
}

fn load_run_from_dir(storage_dir: &Path) -> Result<(Arc<RunHandle>, bool), String> {
    let run_text = std::fs::read_to_string(storage_dir.join("run.json"))
        .map_err(|e| format!("read run.json: {e}"))?;
    let rv: Value = serde_json::from_str(&run_text).map_err(|e| format!("parse run.json: {e}"))?;
    let id = rv.get("id").and_then(|v| v.as_str()).ok_or("run.json missing id")?.to_string();
    let goal = rv.get("goal").and_then(|v| v.as_str()).unwrap_or("").to_string();
    let project_id = rv.get("project_id").and_then(|v| v.as_str()).map(String::from);
    let project_dir = rv
        .get("project_dir")
        .and_then(|v| v.as_str())
        .map(PathBuf::from)
        .ok_or("run.json missing project_dir")?;
    let status = rv
        .get("status")
        .and_then(|v| v.as_str())
        .map(RunStatus::parse)
        .unwrap_or(RunStatus::Stopped);
    // v1.53.0: legacy Antigravity and Gemini records migrate to the Swarm default.
    let (provider, model_id) = crate::zengo::migrate_legacy_swarm_model(
        rv.get("provider").and_then(|v| v.as_str()).unwrap_or(""),
        rv.get("model_id").and_then(|v| v.as_str()).unwrap_or(""),
    );
    let max_concurrency = rv
        .get("max_concurrency")
        .and_then(|v| v.as_u64())
        .map(|n| n as usize)
        .unwrap_or(DEFAULT_MAX_CONCURRENCY);
    let created_at_ms = rv.get("created_at_ms").and_then(|v| v.as_u64()).unwrap_or(0);
    let updated_at_ms = rv.get("updated_at_ms").and_then(|v| v.as_u64()).unwrap_or(0);

    let board = Board::open(storage_dir.join("board.jsonl"))?;

    let (tasks, claims, next_task_num) = if let Ok(tt) = std::fs::read_to_string(storage_dir.join("tasks.json")) {
        if let Ok(tv) = serde_json::from_str::<Value>(&tt) {
            let tasks: Vec<Task> = tv
                .get("tasks")
                .and_then(|x| x.as_array())
                .map(|a| a.iter().filter_map(Task::from_json).collect())
                .unwrap_or_default();
            let mut claims = BTreeMap::new();
            if let Some(arr) = tv.get("claims").and_then(|x| x.as_array()) {
                for c in arr.iter().filter_map(FileClaim::from_json) {
                    claims.insert(c.path.clone(), c);
                }
            }
            let next_num = tv.get("next_task_num").and_then(|x| x.as_u64()).unwrap_or(tasks.len() as u64 + 1);
            (tasks, claims, next_num)
        } else {
            (Vec::new(), BTreeMap::new(), 1)
        }
    } else {
        (Vec::new(), BTreeMap::new(), 1)
    };

    let mut roster = Vec::new();
    let order: Vec<String> = rv
        .get("roster_order")
        .and_then(|x| x.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let agents_dir = storage_dir.join("agents");
    let mut loaded_map: HashMap<String, AgentRecord> = HashMap::new();
    if let Ok(entries) = std::fs::read_dir(&agents_dir) {
        for e in entries.flatten() {
            if e.path().extension().and_then(|s| s.to_str()) == Some("json") {
                if let Ok(txt) = std::fs::read_to_string(e.path()) {
                    if let Ok(av) = serde_json::from_str::<Value>(&txt) {
                        if let Some(rec) = AgentRecord::from_persisted_json(&av) {
                            loaded_map.insert(rec.name.clone(), rec);
                        }
                    }
                }
            }
        }
    }
    for name in order {
        if let Some(rec) = loaded_map.remove(&name) {
            roster.push(rec);
        }
    }
    let mut rest: Vec<AgentRecord> = loaded_map.into_values().collect();
    rest.sort_by(|a, b| a.name.cmp(&b.name));
    roster.extend(rest);

    let scheduler = Arc::new(QuotaScheduler::new(max_concurrency));
    let was_running = status == RunStatus::Running;
    let handle = Arc::new(RunHandle {
        state: Mutex::new(RunState {
            id,
            goal,
            project_id,
            project_dir,
            storage_dir: storage_dir.to_path_buf(),
            status,
            model_id,
            provider,
            created_at_ms,
            updated_at_ms,
            board,
            roster,
            tasks,
            claims,
            next_task_num,
            events: VecDeque::with_capacity(MAX_SSE_RING),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        }),
        wake_cv: Condvar::new(),
        sse_cv: Condvar::new(),
        scheduler,
        sse_clients: AtomicUsize::new(0),
    });
    Ok((handle, was_running))
}

fn write_json_atomic(path: &Path, val: &Value) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create dir {}: {e}", parent.display()))?;
    }
    let tmp = path.with_extension("openro-tmp");
    let text = serde_json::to_string_pretty(val).map_err(|e| format!("encode json: {e}"))?;
    std::fs::write(&tmp, text).map_err(|e| format!("write {}: {e}", tmp.display()))?;
    std::fs::rename(&tmp, path).map_err(|e| format!("rename {}: {e}", path.display()))
}

// ---------------------------------------------------------------------------
// HTTP Routing & SSE
// ---------------------------------------------------------------------------

pub struct TeamworkReply {
    pub status: &'static str,
    pub content_type: &'static str,
    pub body: Vec<u8>,
}

impl TeamworkReply {
    fn json(status: &'static str, mut v: Value) -> Self {
        if let Some(o) = v.as_object_mut() {
            o.entry("ok").or_insert(json!(true));
        }
        TeamworkReply {
            status,
            content_type: "application/json",
            body: v.to_string().into_bytes(),
        }
    }

    fn err(status: &'static str, msg: impl Into<String>) -> Self {
        TeamworkReply {
            status,
            content_type: "application/json",
            body: json!({ "ok": false, "error": msg.into() })
                .to_string()
                .into_bytes(),
        }
    }
}

fn parse_query_u64(query: &str, key: &str) -> Option<u64> {
    query
        .split('&')
        .filter_map(|p| p.split_once('='))
        .find(|(k, _)| *k == key)
        .and_then(|(_, v)| v.parse::<u64>().ok())
}

fn parse_query_str(query: &str, key: &str) -> Option<String> {
    query
        .split('&')
        .filter_map(|p| p.split_once('='))
        .find(|(k, _)| *k == key)
        .map(|(_, v)| v.to_string())
}

/// True when `path` matches `GET /api/teamwork/:id/stream`.
pub fn is_sse_path(path: &str) -> bool {
    let Some(rest) = path.strip_prefix("/api/teamwork/") else {
        return false;
    };
    let Some(run_id) = rest.strip_suffix("/stream") else {
        return false;
    };
    !run_id.is_empty() && !run_id.contains('/')
}

/// Serve `GET /api/teamwork/:id/stream` (SSE). Returns `true` if handled.
pub fn try_serve_sse(
    stream: TcpStream,
    shared: &Arc<Shared>,
    path: &str,
    query: &str,
    last_event_id: u64,
    loopback: bool,
) -> bool {
    let Some(rest) = path.strip_prefix("/api/teamwork/") else {
        return false;
    };
    let Some(run_id) = rest.strip_suffix("/stream") else {
        return false;
    };
    if run_id.is_empty() || run_id.contains('/') {
        return false;
    }
    let mut stream = stream;
    if !loopback {
        let msg = json!({ "ok": false, "error": "teamwork streams are loopback only" }).to_string();
        let resp = format!(
            "HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{msg}",
            msg.len()
        );
        let _ = stream.write_all(resp.as_bytes());
        let _ = stream.flush();
        return true;
    }
    let Some(handle) = shared.teamwork.get(run_id) else {
        let msg = json!({ "ok": false, "error": format!("unknown teamwork run '{run_id}'") }).to_string();
        let resp = format!(
            "HTTP/1.1 404 Not Found\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{msg}",
            msg.len()
        );
        let _ = stream.write_all(resp.as_bytes());
        let _ = stream.flush();
        return true;
    };
    let since = if last_event_id > 0 {
        last_event_id
    } else {
        parse_query_u64(query, "since").unwrap_or(0)
    };
    let _ = serve_sse_stream(&shared.teamwork, &handle, stream, since);
    true
}

struct SseClientGuard<'a>(&'a AtomicUsize);
impl Drop for SseClientGuard<'_> {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::SeqCst);
    }
}

fn serve_sse_stream(
    mgr: &TeamworkManager,
    handle: &Arc<RunHandle>,
    mut stream: TcpStream,
    since_event: u64,
) -> Result<(), String> {
    let prev = handle.sse_clients.fetch_add(1, Ordering::SeqCst);
    if prev >= MAX_TEAMWORK_SSE_CLIENTS {
        handle.sse_clients.fetch_sub(1, Ordering::SeqCst);
        let body = json!({ "ok": false, "error": "Too many teamwork SSE streams open." }).to_string();
        let hdr = format!(
            "HTTP/1.1 503 Service Unavailable\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
            body.len()
        );
        let _ = stream.write_all(hdr.as_bytes());
        let _ = stream.flush();
        return Err("too many SSE clients".to_string());
    }
    let _guard = SseClientGuard(&handle.sse_clients);
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));
    let _ = stream.set_nodelay(true);

    let (mut cursor, init_json, missed) = {
        let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let (max_c, active_c, _, quota) = handle.scheduler.snapshot();
        let lease = mgr.studio_lease();
        let recent: Vec<Value> = st
            .events
            .iter()
            .rev()
            .take(20)
            .rev()
            .map(|e| json!({ "event_seq": e.event_seq, "event": e.event_kind, "data": e.payload }))
            .collect();
        let missed: Vec<TeamEvent> = if since_event > 0 {
            st.events
                .iter()
                .filter(|e| e.event_seq > since_event)
                .cloned()
                .collect()
        } else {
            Vec::new()
        };
        let head = st.events.back().map(|e| e.event_seq).unwrap_or(0);
        let init = json!({
            "run_id": st.id,
            "status": st.status.as_str(),
            "event_seq": head,
            "board_seq": st.board.latest_seq(),
            "max_concurrency": max_c,
            "active_model_calls": active_c,
            "roster": st.roster.iter().map(AgentRecord::to_json).collect::<Vec<_>>(),
            "tasks": st.tasks.iter().map(Task::to_json).collect::<Vec<_>>(),
            "quota": quota.to_json(),
            "studio_lease": lease.as_ref().map(StudioLeaseInfo::to_json),
            "recent": recent,
        });
        (head, init, missed)
    };

    let headers = concat!(
        "HTTP/1.1 200 OK\r\n",
        "Content-Type: text/event-stream; charset=utf-8\r\n",
        "Cache-Control: no-cache, no-transform\r\n",
        "Connection: keep-alive\r\n",
        "X-Accel-Buffering: no\r\n\r\n"
    );
    let init_frame = format!("{headers}event: status\ndata: {init_json}\n\n");
    if stream.write_all(init_frame.as_bytes()).is_err() || stream.flush().is_err() {
        return Ok(());
    }
    for ev in missed {
        if write_team_sse_frame(&mut stream, &ev).is_err() {
            return Ok(());
        }
        if ev.event_seq > cursor {
            cursor = ev.event_seq;
        }
    }

    loop {
        let batch: Vec<TeamEvent> = {
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            let head = st.events.back().map(|e| e.event_seq).unwrap_or(0);
            if head <= cursor && !st.stop_requested {
                let (g, _) = handle.sse_cv.wait_timeout(st, KEEPALIVE_INTERVAL).unwrap_or_else(|e| e.into_inner());
                st = g;
            }
            let list: Vec<TeamEvent> = st
                .events
                .iter()
                .filter(|e| e.event_seq > cursor)
                .cloned()
                .collect();
            if list.is_empty() && st.stop_requested {
                return Ok(());
            }
            list
        };
        if batch.is_empty() {
            if stream.write_all(b": keepalive\n\n").is_err() || stream.flush().is_err() {
                return Ok(());
            }
            continue;
        }
        for ev in batch {
            if write_team_sse_frame(&mut stream, &ev).is_err() {
                return Ok(());
            }
            cursor = ev.event_seq;
        }
    }
}

fn write_team_sse_frame(stream: &mut TcpStream, ev: &TeamEvent) -> std::io::Result<()> {
    let frame = format!(
        "id: {}\nevent: {}\ndata: {}\n\n",
        ev.event_seq, ev.event_kind, ev.payload
    );
    stream.write_all(frame.as_bytes())?;
    stream.flush()
}

/// `GET /api/teamwork/:id/file?path=` : a picture from the team's game folder, for chat thumbnails.
/// Images only, inside the project, never app data. `None` for any other path.
pub fn image_file(shared: &Shared, full_path: &str) -> Option<Result<(&'static str, Vec<u8>), &'static str>> {
    let (path, query) = full_path.split_once('?')?;
    let id = path.strip_prefix("/api/teamwork/")?.strip_suffix("/file")?;
    let rel = query.split('&').find_map(|p| p.strip_prefix("path="))?;
    if !rel.is_ascii() {
        return Some(Err("not allowed"));
    }
    let read = || {
        let handle = shared.teamwork.get(id).ok_or("unknown run")?;
        let dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
        read_project_image(&dir, &crate::opencloud::percent_decode(rel))
    };
    Some(read())
}

fn read_project_image(dir: &Path, rel: &str) -> Result<(&'static str, Vec<u8>), &'static str> {
    let rel = normalize_rel_path(dir, rel, false).map_err(|_| "not allowed")?;
    let mime = match rel.rsplit('.').next().map(str::to_ascii_lowercase).as_deref() {
        Some("png") => "image/png",
        Some("jpg" | "jpeg") => "image/jpeg",
        Some("webp") => "image/webp",
        _ => return Err("not an image"),
    };
    let full = dir.join(&rel);
    if crate::secrets::is_off_limits(&full) {
        return Err("not allowed");
    }
    let small = std::fs::metadata(&full).map_err(|_| "not found")?.len() <= 8 * 1024 * 1024;
    if !small {
        return Err("too large");
    }
    std::fs::read(&full).map(|b| (mime, b)).map_err(|_| "not found")
}

/// JSON API router for `/api/teamwork*`. Returns `None` for other paths.
pub fn route(
    shared: &Arc<Shared>,
    method: &str,
    full_path: &str,
    body: &[u8],
    loopback: bool,
) -> Option<TeamworkReply> {
    let (path, query) = full_path.split_once('?').unwrap_or((full_path, ""));
    let rest = path.strip_prefix("/api/teamwork")?;
    if !rest.is_empty() && !rest.starts_with('/') {
        return None;
    }
    let segs: Vec<&str> = rest.split('/').filter(|s| !s.is_empty()).collect();
    let owned = matches!(
        (method, segs.as_slice()),
        ("POST", [])
            | ("GET", [])
            | ("GET", [_])
            | ("POST", [_, "post" | "stop" | "resume"])
            | ("POST", [_, "agents", _, "kill" | "restart"])
            | ("GET", [_, "agents", _, "trace"])
    );
    if !owned {
        return None;
    }
    if !loopback {
        return Some(TeamworkReply::err(
            "403 Forbidden",
            "teamwork endpoints are loopback only",
        ));
    }
    let parsed_body = if body.is_empty() {
        json!({})
    } else {
        match serde_json::from_slice::<Value>(body) {
            Ok(v) => v,
            Err(_) => {
                return Some(TeamworkReply::err(
                    "400 Bad Request",
                    "request body is not valid JSON",
                ))
            }
        }
    };
    Some(dispatch(shared, method, &segs, query, &parsed_body))
}

fn dispatch(
    shared: &Arc<Shared>,
    method: &str,
    segs: &[&str],
    query: &str,
    body: &Value,
) -> TeamworkReply {
    match (method, segs) {
        ("POST", []) => create_run(shared, body),
        ("GET", []) => list_runs(shared, query),
        ("GET", [id]) => get_run(shared, id, parse_query_u64(query, "since").unwrap_or(0)),
        ("POST", [id, "post"]) => human_post(shared, id, body),
        ("POST", [id, "stop"]) => stop_run(shared, id),
        ("POST", [id, "resume"]) => resume_run(shared, id),
        ("POST", [id, "agents", name, "kill"]) => kill_agent(shared, id, name, body),
        ("POST", [id, "agents", name, "restart"]) => restart_agent(shared, id, name, body),
        ("GET", [id, "agents", name, "trace"]) => {
            get_agent_trace(shared, id, name, parse_query_u64(query, "since").unwrap_or(0))
        }
        _ => TeamworkReply::err("404 Not Found", "not found"),
    }
}

fn create_run(shared: &Arc<Shared>, body: &Value) -> TeamworkReply {
    let goal = body
        .get("goal")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let Some(goal) = goal else {
        return TeamworkReply::err("400 Bad Request", "teamwork run requires a non-empty goal");
    };
    let max_concurrency = body
        .get("max_concurrency")
        .and_then(|v| v.as_u64())
        .map(|n| (n as usize).clamp(1, 16))
        .unwrap_or(DEFAULT_MAX_CONCURRENCY);

    let (project_id, project_dir) = match resolve_project_target(shared, body.get("project_id").and_then(|v| v.as_str())) {
        Ok(p) => p,
        Err(e) => return TeamworkReply::err("400 Bad Request", e),
    };

    let model_client = resolve_model_client(shared, body.get("model_id").and_then(|v| v.as_str()));
    if !model_client.is_configured() {
        return TeamworkReply::err(
            "503 Service Unavailable",
            "No model is configured for Teamwork. No AI is chosen yet: open Settings and choose one (OpenCode Go is the recommended one).",
        );
    }

    let seq = shared
        .teamwork
        .next_run_seq
        .fetch_add(1, Ordering::SeqCst);
    let ts = now_ms();
    let run_id = format!("team-{ts}-{seq}");
    let storage_dir = project_dir.join(".openro/teamwork").join(&run_id);
    if let Err(e) = std::fs::create_dir_all(storage_dir.join("agents"))
        .and_then(|_| std::fs::create_dir_all(storage_dir.join("traces")))
    {
        return TeamworkReply::err("500 Internal Server Error", format!("create teamwork dir: {e}"));
    }

    let roster = match build_initial_roster(&run_id, body.get("roles"), model_client.model_id()) {
        Ok(r) => r,
        Err(e) => return TeamworkReply::err("400 Bad Request", e),
    };

    let mut board = match Board::open(storage_dir.join("board.jsonl")) {
        Ok(b) => b,
        Err(e) => return TeamworkReply::err("500 Internal Server Error", e),
    };
    if let Err(e) = board.append(
        "human",
        BoardKind::Goal,
        &format!("@coordinator Goal: {goal}"),
        None,
    ) {
        return TeamworkReply::err("500 Internal Server Error", e);
    }

    let scheduler = Arc::new(QuotaScheduler::new(max_concurrency));
    let mut state = RunState {
        id: run_id.clone(),
        goal: goal.to_string(),
        project_id,
        project_dir,
        storage_dir,
        status: RunStatus::Running,
        model_id: model_client.model_id().to_string(),
        provider: model_client.provider().to_string(),
        created_at_ms: ts,
        updated_at_ms: ts,
        board,
        roster,
        tasks: Vec::new(),
        claims: BTreeMap::new(),
        next_task_num: 1,
        events: VecDeque::with_capacity(MAX_SSE_RING),
        next_event_seq: 1,
        stop_requested: false,
        visual_critique_blocks: BTreeMap::new(),
    };
    let q_snap = QuotaState::default();
    state.save_tasks_file();
    for a in &state.roster {
        let p = state.storage_dir.join("agents").join(format!("{}.json", a.name));
        let _ = write_json_atomic(&p, &a.to_persisted_json());
    }
    state.save_run_file(max_concurrency, &q_snap);
    let summary = state.summary_json(max_concurrency, 0, &q_snap);
    state.emit_event("run", json!({ "ts_ms": ts, "status": "running", "run": summary }));

    let handle = Arc::new(RunHandle {
        state: Mutex::new(state),
        wake_cv: Condvar::new(),
        sse_cv: Condvar::new(),
        scheduler,
        sse_clients: AtomicUsize::new(0),
    });
    shared
        .teamwork
        .runs
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .insert(run_id, Arc::clone(&handle));
    shared.teamwork.save_index();

    spawn_all_workers(shared, &shared.teamwork, &handle);

    TeamworkReply::json("201 Created", json!({ "run": summary }))
}

fn build_initial_roster(
    run_id: &str,
    roles_val: Option<&Value>,
    default_model: &str,
) -> Result<Vec<AgentRecord>, String> {
    let ts = now_ms();
    let mut seen = BTreeSet::new();
    let mut out = Vec::new();
    {
        let mut push_agent = |name: String, role: String, brief: Option<String>, model: String| {
            if !seen.insert(name.clone()) {
                return;
            }
            out.push(AgentRecord {
                name: name.clone(),
                role,
                brief,
                model_id: model,
                state: AgentWorkState::Waiting,
                killed: false,
                chat_id: format!("team-{run_id}-{name}"),
                cursor_seq: 0,
                turns: 0,
                trace_count: 0,
                last_post_seq: None,
                current_task_id: None,
                last_error: None,
                updated_at_ms: ts,
                generation: 1,
                parked_at_seq: None,
                messages: Vec::new(),
                current_tool: String::new(),
                current_target: String::new(),
                current_summary: String::new(),
                current_started_ms: 0,
                current_thought: String::new(),
                active_model_call: None,
                recent_steps: Vec::new(),
                credential_resumes: 0,
            });
        };

        push_agent(
            "coordinator".into(),
            "coordinator".into(),
            None,
            default_model.to_string(),
        );

        if let Some(arr) = roles_val.and_then(|v| v.as_array()) {
            for item in arr {
                match item {
                    Value::String(s) => {
                        let n = sanitize_agent_name(s)?;
                        if n != "coordinator" {
                            push_agent(n.clone(), n, None, default_model.to_string());
                        }
                    }
                    Value::Object(obj) => {
                        let raw_name = obj
                            .get("name")
                            .or_else(|| obj.get("role"))
                            .and_then(|v| v.as_str())
                            .ok_or("role object requires name or role")?;
                        let n = sanitize_agent_name(raw_name)?;
                        let role = obj
                            .get("role")
                            .and_then(|v| v.as_str())
                            .map(|r| r.trim().to_ascii_lowercase())
                            .filter(|r| !r.is_empty())
                            .unwrap_or_else(|| n.clone());
                        let brief = obj.get("brief").and_then(|v| v.as_str()).map(String::from);
                        let model = obj
                            .get("model")
                            .and_then(|v| v.as_str())
                            .map(str::trim)
                            .filter(|s| !s.is_empty())
                            .unwrap_or(default_model)
                            .to_string();
                        if n != "coordinator" {
                            push_agent(n, role, brief, model);
                        }
                    }
                    _ => return Err("roles entries must be strings or objects".to_string()),
                }
            }
        } else {
            for r in DEFAULT_ROLES {
                push_agent(r.into(), r.into(), None, default_model.to_string());
            }
        }
    }
    if !out.iter().any(|a| a.role == "verifier") {
        let name = "verifier".to_string();
        out.push(AgentRecord {
            name: name.clone(),
            role: "verifier".into(),
            brief: None,
            model_id: default_model.to_string(),
            state: AgentWorkState::Waiting,
            killed: false,
            chat_id: format!("team-{run_id}-{name}"),
            cursor_seq: 0,
            turns: 0,
            trace_count: 0,
            last_post_seq: None,
            current_task_id: None,
            last_error: None,
            updated_at_ms: ts,
            generation: 1,
            parked_at_seq: None,
            messages: Vec::new(),
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_started_ms: 0,
            current_thought: String::new(),
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: 0,
        });
    }
    Ok(out)
}

fn list_runs(shared: &Arc<Shared>, query: &str) -> TeamworkReply {
    let filter_proj = parse_query_str(query, "project_id");
    let handles: Vec<Arc<RunHandle>> = shared.teamwork.runs.lock().unwrap_or_else(|e| e.into_inner()).values().cloned().collect();
    let mut items: Vec<(u64, Value)> = Vec::new();
    for h in handles {
        let st = h.state.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(pid) = &filter_proj {
            if st.project_id.as_deref() != Some(pid.as_str()) {
                continue;
            }
        }
        let (max_c, active_c, _, quota) = h.scheduler.snapshot();
        items.push((st.created_at_ms, st.summary_json(max_c, active_c, &quota)));
    }
    items.sort_by(|a, b| b.0.cmp(&a.0));
    let runs: Vec<Value> = items.into_iter().map(|(_, v)| v).collect();
    TeamworkReply::json("200 OK", json!({ "runs": runs }))
}

fn get_run(shared: &Arc<Shared>, id: &str, since_seq: u64) -> TeamworkReply {
    let Some(h) = shared.teamwork.get(id) else {
        return TeamworkReply::err("404 Not Found", format!("unknown teamwork run '{id}'"));
    };
    let (max_c, active_c, peak_c, quota) = h.scheduler.snapshot();
    let lease = shared.teamwork.studio_lease();
    let st = h.state.lock().unwrap_or_else(|e| e.into_inner());
    TeamworkReply::json(
        "200 OK",
        st.detail_json(max_c, active_c, peak_c, &quota, lease.as_ref(), since_seq),
    )
}

fn human_post(shared: &Arc<Shared>, id: &str, body: &Value) -> TeamworkReply {
    let Some(h) = shared.teamwork.get(id) else {
        return TeamworkReply::err("404 Not Found", format!("unknown teamwork run '{id}'"));
    };
    let text = body
        .get("text")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let Some(text) = text else {
        return TeamworkReply::err("400 Bad Request", "post requires non-empty text");
    };
    let author = body
        .get("author")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("human");

    let mut need_spawn = false;
    let (msg, woken) = {
        let mut st = h.state.lock().unwrap_or_else(|e| e.into_inner());
        let msg = match st.append_board(author, BoardKind::Human, text, None) {
            Ok(m) => m,
            Err(e) => return TeamworkReply::err("500 Internal Server Error", e),
        };
        if st.status == RunStatus::Completed && !msg.mentions.is_empty() {
            st.status = RunStatus::Running;
            st.stop_requested = false;
            need_spawn = true;
            let (max_c, _, _, q) = h.scheduler.snapshot();
            st.save_run_file(max_c, &q);
        }
        let woken: Vec<String> = if st.status == RunStatus::Running {
            st.roster
                .iter()
                .filter(|a| {
                    !a.killed
                        && (msg.mentions.iter().any(|m| m == &a.name || m == "all"))
                })
                .map(|a| a.name.clone())
                .collect()
        } else {
            Vec::new()
        };
        (msg, woken)
    };
    if need_spawn {
        h.scheduler.set_stopped(false);
        spawn_all_workers(shared, &shared.teamwork, &h);
    }
    h.notify_all();
    TeamworkReply::json(
        "201 Created",
        json!({ "message": msg.to_json(), "woken": woken }),
    )
}

// ---------------------------------------------------------------------------
// v1.52.0 — bounded in-flight mutation barrier for clean stop/dissolve.
// ---------------------------------------------------------------------------

/// Frozen Rust shape; wire shape is camelCase via DrainReport::to_json.
#[derive(Clone, Debug, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct DrainReport {
    pub run_id: String,
    pub in_flight_before: u32,
    pub mutations_drained: u32,
    pub settled: bool,
    pub timed_out_ms: u64,
}

impl DrainReport {
    pub fn to_json(&self) -> Value {
        json!({
            "runId": self.run_id,
            "inFlightBefore": self.in_flight_before,
            "mutationsDrained": self.mutations_drained,
            "settled": self.settled,
            "timedOutMs": self.timed_out_ms,
        })
    }
}

/// No caller may ask for an unbounded wait.
const MAX_DRAIN_TIMEOUT_MS: u64 = 10_000;
pub const DEFAULT_DRAIN_TIMEOUT_MS: u64 = 2_000;

#[derive(Default)]
struct MutationTracker {
    counts: Mutex<std::collections::HashMap<String, u32>>,
    cv: Condvar,
}

static IN_FLIGHT_MUTATIONS: OnceLock<MutationTracker> = OnceLock::new();

fn mutation_tracker() -> &'static MutationTracker {
    IN_FLIGHT_MUTATIONS.get_or_init(MutationTracker::default)
}

/// Mark one worker mutation in flight. Public so a cold test can plant an
/// in-flight worker deterministically; the worker loop uses MutationGuard.
pub fn begin_in_flight_mutation(run_id: &str) -> u32 {
    let tracker = mutation_tracker();
    let mut counts = tracker.counts.lock().unwrap_or_else(|e| e.into_inner());
    let n = counts.entry(run_id.to_string()).or_insert(0);
    *n = n.saturating_add(1);
    *n
}

/// Mark one worker mutation complete. Saturating and always wakes drainers.
pub fn end_in_flight_mutation(run_id: &str) -> u32 {
    let tracker = mutation_tracker();
    let mut counts = tracker.counts.lock().unwrap_or_else(|e| e.into_inner());
    let remaining = match counts.get_mut(run_id) {
        Some(n) => {
            *n = n.saturating_sub(1);
            *n
        }
        None => 0,
    };
    if remaining == 0 {
        counts.remove(run_id);
    }
    drop(counts);
    tracker.cv.notify_all();
    remaining
}

/// RAII so a panicking tool cannot wedge the barrier forever.
struct MutationGuard(String);

impl Drop for MutationGuard {
    fn drop(&mut self) {
        end_in_flight_mutation(&self.0);
    }
}

/// Bounded barrier: count in-flight mutations for a run id, wait until all
/// have drained. A timeout is reported as settled=false, never as success.
pub fn drain_in_flight_mutations(
    shared: &Arc<Shared>,
    run_id: &str,
    timeout_ms: u64,
) -> Result<DrainReport, String> {
    let _ = shared; // the registry is keyed by run id; Shared stays in the frozen glue shape
    let run_id = run_id.trim();
    if run_id.is_empty() {
        return Err("drain requires a non-empty run id".to_string());
    }
    let budget = timeout_ms.min(MAX_DRAIN_TIMEOUT_MS);
    let tracker = mutation_tracker();
    let started = Instant::now();
    let mut counts = tracker.counts.lock().unwrap_or_else(|e| e.into_inner());
    let in_flight_before = counts.get(run_id).copied().unwrap_or(0);
    let mut remaining = in_flight_before;
    while remaining > 0 {
        let elapsed = started.elapsed().as_millis() as u64;
        if elapsed >= budget {
            break;
        }
        let (guard, _) = tracker
            .cv
            .wait_timeout(counts, Duration::from_millis(budget - elapsed))
            .map_err(|e| format!("mutation barrier poisoned: {e}"))?;
        counts = guard;
        remaining = counts.get(run_id).copied().unwrap_or(0);
    }
    let elapsed = started.elapsed().as_millis() as u64;
    Ok(DrainReport {
        run_id: run_id.to_string(),
        in_flight_before,
        mutations_drained: in_flight_before.saturating_sub(remaining),
        settled: remaining == 0,
        timed_out_ms: if remaining == 0 { 0 } else { elapsed.max(1) },
    })
}

/// Resolve a swarm run id or a Teamwork run id to the live Teamwork handle.
/// In-flight mutations are keyed by the Teamwork id, so the barrier must use
/// this resolved id rather than the caller's swarm id.
fn bound_team_run_id(shared: &Arc<Shared>, run_id: &str) -> Option<String> {
    if let Some(h) = shared.teamwork.get(run_id) {
        return Some(h.state.lock().unwrap_or_else(|e| e.into_inner()).id.clone());
    }
    shared
        .teamwork
        .find_run_by_swarm_id(run_id)
        .map(|h| h.state.lock().unwrap_or_else(|e| e.into_inner()).id.clone())
}

/// Rebind a persisted swarm run to its live Teamwork run. Idempotent: an
/// already-live run returns its existing board with resumed=false, so a
/// second click never spawns a duplicate run or orphans workers.
pub fn resume_run_now(shared: &Arc<Shared>, run_id: &str) -> Result<Value, String> {
    let run_id = run_id.trim();
    if run_id.is_empty() {
        return Err("resume requires a non-empty run id".to_string());
    }
    let Some(team_id) = bound_team_run_id(shared, run_id) else {
        return Err(format!("no live Teamwork run bound to '{run_id}'"));
    };
    let already_live = shared
        .teamwork
        .get(&team_id)
        .is_some_and(|h| {
            let st = h.state.lock().unwrap_or_else(|e| e.into_inner());
            st.status == RunStatus::Running && !st.stop_requested
        });
    let resumed = if already_live {
        false
    } else {
        let drain = drain_in_flight_mutations(shared, &team_id, DEFAULT_DRAIN_TIMEOUT_MS)?;
        if !drain.settled {
            return Err(format!(
                "cannot resume '{run_id}': {} in-flight mutation(s) did not drain",
                drain.in_flight_before.saturating_sub(drain.mutations_drained)
            ));
        }
        let reply = route(
            shared,
            "POST",
            &format!("/api/teamwork/{team_id}/resume"),
            b"",
            true,
        )
        .ok_or_else(|| format!("resume route did not handle '{team_id}'"))?;
        if !reply.status.starts_with('2') {
            return Err(String::from_utf8_lossy(&reply.body).into_owned());
        }
        true
    };
    let detail = route(shared, "GET", &format!("/api/teamwork/{team_id}"), b"", true)
        .filter(|r| r.status.starts_with('2'))
        .ok_or_else(|| format!("live Teamwork run '{team_id}' not found after resume"))?;
    let body: Value = serde_json::from_slice(&detail.body).unwrap_or(json!({}));
    Ok(json!({
        "ok": true,
        "resumed": resumed,
        "id": run_id,
        "board": body.get("board").cloned().unwrap_or(json!([])),
        "teamRunId": team_id,
        "openBoard": format!("/?tab=swarm&id={run_id}"),
    }))
}

/// Fail-closed dissolve: never report success while a worker file mutation is
/// still in flight. Stops the bound Teamwork run only after the barrier settles.
pub fn dissolve_run_now(shared: &Arc<Shared>, run_id: &str) -> Result<Value, String> {
    let run_id = run_id.trim();
    if run_id.is_empty() {
        return Err("dissolve requires a non-empty run id".to_string());
    }
    let team_id = bound_team_run_id(shared, run_id);
    let drain_id = team_id.as_deref().unwrap_or(run_id);
    let drain = drain_in_flight_mutations(shared, drain_id, DEFAULT_DRAIN_TIMEOUT_MS)?;
    if !drain.settled {
        return Err(format!(
            "cannot dissolve '{run_id}': {} in-flight mutation(s) did not drain",
            drain.in_flight_before.saturating_sub(drain.mutations_drained)
        ));
    }
    let mut stopped_id: Option<String> = None;
    if let Some(team_id) = team_id.as_deref() {
        let reply = route(
            shared,
            "POST",
            &format!("/api/teamwork/{team_id}/stop"),
            b"",
            true,
        )
        .ok_or_else(|| format!("stop route did not handle '{team_id}'"))?;
        if !reply.status.starts_with('2') {
            return Err(String::from_utf8_lossy(&reply.body).into_owned());
        }
        stopped_id = Some(team_id.to_string());
    }
    Ok(json!({
        "ok": true,
        "dissolved": true,
        "id": run_id,
        "teamRunId": stopped_id.map(Value::String).unwrap_or(Value::Null),
        "drain": drain.to_json(),
    }))
}

fn stop_run(shared: &Arc<Shared>, id: &str) -> TeamworkReply {
    let Some(h) = shared.teamwork.get(id) else {
        return TeamworkReply::err("404 Not Found", format!("unknown teamwork run '{id}'"));
    };
    // v1.52.0: first cancel every worker (generation bump + scheduler stop),
    // THEN drain. Draining before cancellation can wait on a worker that is
    // still running and never settles within the bound.
    let summary = {
        let mut st = h.state.lock().unwrap_or_else(|e| e.into_inner());
        let ts = now_ms();
        st.stop_requested = true;
        st.status = RunStatus::Stopped;
        st.updated_at_ms = ts;
        for a in st.roster.iter_mut() {
            a.generation += 1;
            a.state = AgentWorkState::Stopped;
            a.updated_at_ms = ts;
        }
        let names: Vec<String> = st.roster.iter().map(|a| a.name.clone()).collect();
        for n in names {
            st.save_agent_file(&n);
        }
        let _ = st.append_board("system", BoardKind::System, "Run stopped by owner.", None);
        let (max_c, active_c, _, q) = h.scheduler.snapshot();
        st.save_run_file(max_c, &q);
        let sum = st.summary_json(max_c, active_c, &q);
        st.emit_event("run", json!({ "ts_ms": ts, "status": "stopped", "run": sum.clone() }));
        sum
    };
    h.scheduler.set_stopped(true);
    h.notify_all();
    let drain = match drain_in_flight_mutations(shared, id, DEFAULT_DRAIN_TIMEOUT_MS) {
        Ok(d) => d,
        Err(e) => return TeamworkReply::err("500 Internal Server Error", e),
    };
    if !drain.settled {
        return TeamworkReply::json("409 Conflict", json!({
            "ok": false,
            "error": format!("in-flight mutations not drained for '{id}'"),
            "run": summary,
            "drain": drain.to_json(),
        }));
    }
    TeamworkReply::json("200 OK", json!({ "run": summary, "drain": drain.to_json() }))
}

fn resume_run(shared: &Arc<Shared>, id: &str) -> TeamworkReply {
    let Some(h) = shared.teamwork.get(id) else {
        return TeamworkReply::err("404 Not Found", format!("unknown teamwork run '{id}'"));
    };
    let (summary, woken) = {
        let mut st = h.state.lock().unwrap_or_else(|e| e.into_inner());
        let ts = now_ms();
        st.stop_requested = false;
        st.status = RunStatus::Running;
        st.updated_at_ms = ts;
        let mut woken = Vec::new();
        for a in st.roster.iter_mut() {
            if !a.killed {
                a.generation += 1;
                a.state = AgentWorkState::Waiting;
                a.last_error = None;
                a.parked_at_seq = None;
                prune_poisoned_tool_refusals(&mut a.messages);
                a.updated_at_ms = ts;
                woken.push(a.name.clone());
            }
        }
        let _ = st.append_board("system", BoardKind::System, "Run resumed.", None);
        let (max_c, active_c, _, q) = h.scheduler.snapshot();
        st.save_run_file(max_c, &q);
        let sum = st.summary_json(max_c, active_c, &q);
        st.emit_event("run", json!({ "ts_ms": ts, "status": "running", "run": sum.clone() }));
        (sum, woken)
    };
    h.scheduler.set_stopped(false);
    spawn_all_workers(shared, &shared.teamwork, &h);
    h.notify_all();
    TeamworkReply::json("200 OK", json!({ "run": summary, "woken": woken }))
}

fn kill_agent(shared: &Arc<Shared>, id: &str, raw_name: &str, body: &Value) -> TeamworkReply {
    let Some(h) = shared.teamwork.get(id) else {
        return TeamworkReply::err("404 Not Found", format!("unknown teamwork run '{id}'"));
    };
    let reason = body
        .get("reason")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("killed by owner");

    let agent_json = {
        let mut st = h.state.lock().unwrap_or_else(|e| e.into_inner());
        let Some(idx) = st.agent_index(raw_name) else {
            return TeamworkReply::err("404 Not Found", format!("unknown agent '{raw_name}'"));
        };
        let agent_name = st.roster[idx].name.clone();
        st.roster[idx].killed = true;
        st.roster[idx].state = AgentWorkState::Stopped;
        st.roster[idx].generation += 1;
        st.roster[idx].last_error = Some(reason.to_string());
        st.roster[idx].updated_at_ms = now_ms();

        // Release active file claims owned by this killed agent's unfinished tasks so work is never wedged.
        let mut released = Vec::new();
        for (p, c) in &st.claims {
            if c.owner.eq_ignore_ascii_case(&agent_name) {
                released.push(p.clone());
            }
        }
        for p in &released {
            st.claims.remove(p);
        }
        for t in st.tasks.iter_mut() {
            if t.owner.eq_ignore_ascii_case(&agent_name) && t.status.holds_claims() {
                t.claimed_files.retain(|f| !released.contains(f));
            }
        }
        st.save_tasks_file();
        st.save_agent_file(&agent_name);
        let turns = st.roster[idx].turns;
        st.append_trace(
            &agent_name,
            turns,
            "state",
            "Agent killed",
            json!({ "reason": reason, "released_claims": released }),
        );
        let _ = st.append_board(
            "system",
            BoardKind::System,
            &format!("Agent @{agent_name} stopped ({reason})."),
            None,
        );
        let snap = st.roster[idx].to_json();
        st.emit_event("roster", json!({ "ts_ms": now_ms(), "agent": snap.clone() }));
        snap
    };
    h.notify_all();
    TeamworkReply::json("200 OK", json!({ "agent": agent_json }))
}

fn restart_agent(shared: &Arc<Shared>, id: &str, raw_name: &str, body: &Value) -> TeamworkReply {
    let Some(h) = shared.teamwork.get(id) else {
        return TeamworkReply::err("404 Not Found", format!("unknown teamwork run '{id}'"));
    };
    let reset = body.get("reset").and_then(|v| v.as_bool()).unwrap_or(false);
    let brief = body.get("brief").and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty());

    let (agent_json, gen, agent_name, should_spawn) = {
        let mut st = h.state.lock().unwrap_or_else(|e| e.into_inner());
        let Some(idx) = st.agent_index(raw_name) else {
            return TeamworkReply::err("404 Not Found", format!("unknown agent '{raw_name}'"));
        };
        let name = st.roster[idx].name.clone();
        st.roster[idx].killed = false;
        st.roster[idx].last_error = None;
        st.roster[idx].generation += 1;
        let gen = st.roster[idx].generation;
        if reset {
            st.roster[idx].messages.clear();
            st.roster[idx].turns = 0;
        }
        if st.status == RunStatus::Stopped {
            st.status = RunStatus::Running;
            st.stop_requested = false;
        }
        st.roster[idx].state = AgentWorkState::Waiting;
        st.roster[idx].updated_at_ms = now_ms();
        if let Some(b) = brief {
            let _ = st.append_board("human", BoardKind::Human, &format!("@{name} {b}"), None);
        } else {
            let _ = st.append_board("system", BoardKind::System, &format!("Agent @{name} restarted."), None);
        }
        st.save_agent_file(&name);
        let (max_c, _, _, q) = h.scheduler.snapshot();
        st.save_run_file(max_c, &q);
        let turns = st.roster[idx].turns;
        st.append_trace(&name, turns, "state", "Agent restarted", json!({ "reset": reset }));
        let snap = st.roster[idx].to_json();
        st.emit_event("roster", json!({ "ts_ms": now_ms(), "agent": snap.clone() }));
        (snap, gen, name, st.status == RunStatus::Running)
    };
    h.scheduler.set_stopped(false);
    if should_spawn {
        spawn_worker(shared, &shared.teamwork, &h, agent_name, gen);
    }
    h.notify_all();
    TeamworkReply::json("200 OK", json!({ "agent": agent_json }))
}

fn get_agent_trace(shared: &Arc<Shared>, id: &str, raw_name: &str, since: u64) -> TeamworkReply {
    let Some(h) = shared.teamwork.get(id) else {
        return TeamworkReply::err("404 Not Found", format!("unknown teamwork run '{id}'"));
    };
    let (agent_json, trace_path, messages) = {
        let st = h.state.lock().unwrap_or_else(|e| e.into_inner());
        let Some(idx) = st.agent_index(raw_name) else {
            return TeamworkReply::err("404 Not Found", format!("unknown agent '{raw_name}'"));
        };
        let a = &st.roster[idx];
        (
            a.to_json(),
            st.storage_dir.join("traces").join(format!("{}.jsonl", a.name)),
            a.messages.clone(),
        )
    };
    let mut trace = Vec::new();
    if let Ok(file) = File::open(&trace_path) {
        for line in BufReader::new(file).lines().map_while(Result::ok) {
            let t = line.trim();
            if t.is_empty() {
                continue;
            }
            if let Ok(v) = serde_json::from_str::<Value>(t) {
                let seq = v.get("seq").and_then(|x| x.as_u64()).unwrap_or(0);
                if seq > since {
                    trace.push(v);
                }
            }
        }
    }
    TeamworkReply::json(
        "200 OK",
        json!({ "agent": agent_json, "trace": trace, "messages": messages }),
    )
}

// ---------------------------------------------------------------------------
// Project & Model resolution (delegates to shared.projects + model_from_config)
// ---------------------------------------------------------------------------

fn resolve_project_target(
    shared: &Shared,
    explicit_id: Option<&str>,
) -> Result<(Option<String>, PathBuf), String> {
    let want = explicit_id
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(String::from);
    {
        let store = shared.projects.lock().unwrap_or_else(|e| e.into_inner());
        let target_id = want.as_deref().or(store.active.as_deref());
        if let Some(id) = target_id {
            if let Some(r) = store.find(id) {
                return Ok((Some(r.id), r.dir));
            }
            for p in &store.opened {
                let cname = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
                if projects::slug(cname) == id && p.is_dir() {
                    return Ok((Some(id.to_string()), p.clone()));
                }
            }
            if want.is_some() {
                return Err(format!("unknown project '{id}'"));
            }
        }
        if let Some(r) = store.list().into_iter().next() {
            return Ok((Some(r.id), r.dir));
        }
        if let Some(p) = store.opened.iter().find(|p| p.is_dir()) {
            let cname = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
            let id = projects::slug(cname);
            return Ok((if id.is_empty() { None } else { Some(id) }, p.clone()));
        }
    }
    let fallback = shared
        .data_dir
        .clone()
        .unwrap_or_else(|| std::env::temp_dir().join(format!("openro-team-{}", std::process::id())))
        .join("teamwork-default");
    let _ = std::fs::create_dir_all(&fallback);
    Ok((None, fallback))
}

/// Vision-capable client for the juice critic, when one is configured.
pub(crate) fn juice_vision_client(shared: &Shared) -> Option<ModelClient> {
    let c = resolve_model_client(shared, None);
    c.can_look_at_images().then_some(c)
}

fn resolve_model_client(shared: &Shared, override_model: Option<&str>) -> ModelClient {
    let mut cfg = shared.config.lock().unwrap_or_else(|e| e.into_inner()).clone();
    let explicit = override_model.map(str::trim).filter(|s| !s.is_empty());
    // Always the provider chosen in Settings (or the env vars set for it). A run that
    // names another model only changes the model name, never the provider.
    if let Some(m) = explicit.filter(|m| !crate::zengo::is_swarm_default_model_id(m)) {
        cfg.model_id = Some(m.to_string());
    }
    model_from_config(&cfg, shared.data_dir.as_deref())
}

// ---------------------------------------------------------------------------
// Worker threads & agent turn loop
// ---------------------------------------------------------------------------

fn spawn_all_workers(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
) {
    let to_spawn: Vec<(String, u64)> = {
        let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        st.roster
            .iter()
            .filter(|a| !a.killed)
            .map(|a| (a.name.clone(), a.generation))
            .collect()
    };
    for (name, gen) in to_spawn {
        spawn_worker(shared, mgr, handle, name, gen);
    }
}

fn spawn_worker(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
    agent_name: String,
    gen: u64,
) {
    let shared = Arc::clone(shared);
    let mgr = Arc::clone(mgr);
    let handle = Arc::clone(handle);
    std::thread::spawn(move || {
        worker_loop(&shared, &mgr, &handle, &agent_name, gen);
    });
}

fn is_cancelled(handle: &Arc<RunHandle>, agent_name: &str, gen: u64) -> bool {
    let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    if st.stop_requested || st.status != RunStatus::Running {
        return true;
    }
    let Some(idx) = st.agent_index(agent_name) else {
        return true;
    };
    let a = &st.roster[idx];
    a.killed || a.generation != gen
}

fn worker_loop(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
    agent_name: &str,
    gen: u64,
) {
    loop {
        let should_work = {
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            loop {
                if st.stop_requested || st.status != RunStatus::Running {
                    if let Some(idx) = st.agent_index(agent_name) {
                        if st.roster[idx].generation == gen {
                            st.set_agent_state(agent_name, AgentWorkState::Stopped);
                        }
                    }
                    return;
                }
                let Some(idx) = st.agent_index(agent_name) else { return };
                if st.roster[idx].killed || st.roster[idx].generation != gen {
                    if st.roster[idx].generation == gen {
                        st.set_agent_state(agent_name, AgentWorkState::Stopped);
                    }
                    return;
                }
                if st.agent_has_work(idx) {
                    st.set_agent_state(agent_name, AgentWorkState::Working);
                    break true;
                }
                st.set_agent_state(agent_name, AgentWorkState::Waiting);
                let (g, _) = handle
                    .wake_cv
                    .wait_timeout(st, Duration::from_secs(2))
                    .unwrap_or_else(|e| e.into_inner());
                st = g;
            }
        };
        if !should_work {
            return;
        }

        if let Err(err_msg) = run_agent_wake_cycle(shared, mgr, handle, agent_name, gen) {
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            let mut resume_with_gen = None;
            if let Some(idx) = st.agent_index(agent_name) {
                if st.roster[idx].generation == gen && !st.stop_requested {
                    // A rejected saved credential, or a model that stayed slow past the
                    // in-turn retries, may auto-resume, within the bounded budget. An
                    // intentionally killed worker or stopped run is never resurrected.
                    let can_resume = crate::model::is_credential_retry_error(&err_msg)
                        // Without the coordinator the run sits "running" forever; nobody restarts
                        // a worker either, so one slow model leaves its task open.
                        || (st.roster[idx].role == "coordinator" && is_transient_model_error(&err_msg))
                        || err_msg.contains("took longer than")
                        // The CLI reports a slow sign-in check this way while other agents keep working.
                        || err_msg.contains("authentication failed or timed out");
                    let credential_stop = can_resume
                        && st.status == RunStatus::Running
                        && !st.roster[idx].killed
                        && st.roster[idx].credential_resumes
                            < if crate::model::is_credential_retry_error(&err_msg) { MAX_CREDENTIAL_AUTO_RESUMES } else { 3 };
                    st.roster[idx].last_error = Some(err_msg.clone());
                    let turns = st.roster[idx].turns;
                    st.append_trace(agent_name, turns, "error", &err_msg, json!({ "error": err_msg }));
                    if credential_stop {
                        st.roster[idx].credential_resumes += 1;
                        st.roster[idx].generation += 1;
                        st.roster[idx].last_error = None;
                        st.roster[idx].current_tool.clear();
                        st.roster[idx].current_target.clear();
                        st.roster[idx].active_model_call = None;
                        st.set_agent_state(agent_name, AgentWorkState::Retrying);
                        let attempt = st.roster[idx].credential_resumes;
                        let new_gen = st.roster[idx].generation;
                        st.emit_event(
                            "retrying",
                            json!({
                                "ts_ms": now_ms(), "agent": agent_name,
                                "reason": if crate::model::is_credential_retry_error(&err_msg) { "credential_rotation_auto_resume" } else { "model_slow_auto_resume" },
                                "attempt": attempt,
                            }),
                        );
                        resume_with_gen = Some(new_gen);
                        let _ = st.append_board(
                            "system",
                            BoardKind::System,
                            &format!("@{agent_name} {}; auto-resuming (attempt {attempt}).", if crate::model::is_credential_retry_error(&err_msg) { "credential rejected" } else { "model call failed" }),
                            None,
                        );
                    } else {
                        st.set_agent_state(agent_name, AgentWorkState::Stopped);
                        let _ = st.append_board(
                            "system",
                            BoardKind::System,
                            &format!("@{agent_name} stopped on error: {err_msg}"),
                            None,
                        );
                    }
                    st.save_agent_file(agent_name);
                }
            }
            handle.notify_all();
            if let Some(new_gen) = resume_with_gen {
                spawn_worker(shared, mgr, handle, agent_name.to_string(), new_gen);
            }
            return;
        }
    }
}

fn rollback_unsent_board_turn(st: &mut RunState, agent_name: &str, pushed_board_msg: bool) {
    if pushed_board_msg {
        if let Some(idx) = st.agent_index(agent_name) {
            if st.roster[idx]
                .messages
                .last()
                .and_then(|m| m.get("role").and_then(|r| r.as_str()))
                == Some("user")
            {
                st.roster[idx].messages.pop();
            }
        }
    }
}

/// Normalizes accepted tool name aliases to their canonical OpenRO tool name.
fn canonical_tool_name(tool: &str) -> &str {
    match tool {
        "read_board" => "board_read",
        "post_message" => "board_post",
        "task_create" => "create_task",
        "generate_r15_clothing" | "clothing_generate" => "r15_clothing_generate",
        other => other,
    }
}

fn is_write_or_submit_tool(tool: &str) -> bool {
    matches!(
        tool,
        "project_write_file"
            | "project_edit_file"
            | "project_delete_file"
            | "project_format"
            | "project_update_manifest"
            | "project_scene_mutate"
            | "gui_save"
            | "gui_compile"
            | "submit_task"
            | "mesh_generate"
            | "asset_forge_autoproduce"
            | "sheet_from_art"
            | "blender_generate"
            | "blender_build_map"
            | "blender_session_exec"
            | "blender_session_export"
            | "polyhaven_import"
            | "vfx_flipbook_generate"
            | "pbr_material_generate"
            | "audio_generate"
            | "sfx_pack_install"
            | "sfx_pack_use"
            | "music_import"
            | "art_generate"
            | "image_process"
            | "art_pack_card"
            | "ui_kit_generate"
            | "r15_clothing_generate"
            | "generate_r15_clothing"
            | "clothing_generate"
            | "world_kit_generate"
            | "custom_characters_compile"
            | "terrain_sculpt"
            | "scene_graph_plan"
            | "anime_face_generate"
            | "assets_authorise"
            | "assets_codegen"
            | "assets_upload"
            | "assets_moderation_poll"
            | "studio_stage_content"
            | "creator_hub_setup"
            | "creator_hub_configure"
            | "products_sync"
            | "products_codegen"
            | "project_publish"
            | "universe_set"
            | "liveops_datastore_set"
            | "liveops_messaging_publish"
            | "liveops_remote_config_push"
            | "liveops_telemetry_codegen"
            | "liveops_telemetry_sync"
            | "adapter_invoke"
            | "studio_cua_mouse"
            | "studio_cua_keyboard"
            | "studio_cua_window"
            | "create_task"
            | "task_create"
            | "board_post"
            | "post_message"
            | "reopen_task"
            | "verify_task"
            | "finish_run"
            | "evidence_record"
            | "quality_scorecard"
            | "teardown_game"
            | "teardown_screenshot"
            | "teardown_spec"
            | "teardown_play_live"
            | "teardown_youtube_frames"
            | "watch_and_map"
            | "economy_sim"
            | "monetization_audit"
            | "contract_init"
            | "contract_verify_update"
            | "unknown_add"
            | "unknown_update"
    )
}

fn is_write_or_submit_tool_with_args(tool: &str, args: &Value) -> bool {
    match tool {
        "publish_guard" => args.get("autofix").and_then(Value::as_bool) == Some(true),
        "project_dependencies" => args.get("prune").and_then(Value::as_bool) == Some(true),
        "project_snapshot" => matches!(
            args.get("action").and_then(Value::as_str).unwrap_or("list"),
            "create" | "restore"
        ),
        _ => is_write_or_submit_tool(tool),
    }
}

/// Active build, sync, or verification steps that make forward progress and should not
/// count toward `consecutive_read_only_turns` spinning.
fn is_active_build_or_verify_tool(tool: &str) -> bool {
    matches!(
        tool,
        "project_check"
            | "project_format"
            | "project_build"
            | "project_sync"
            | "project_sync_pull"
            | "sandbox_playtest"
            | "project_playtest"
            | "project_run_lune"
            | "luau_check"
            | "project_typecheck"
            | "publish_guard"
            | "studio_verify_device"
            | "studio_verify_ui_craft"
            | "studio_verify_audio"
            | "e2e_prove_game"
            | "visual_critique"
            | "sheet_validate"
    )
}

/// Tools that write files/evidence and therefore must be drained before a
/// clean dissolve. Verification tools persist PNG/JSON receipts too.
fn is_mutation_tracked_tool(tool: &str, args: &Value) -> bool {
    is_write_or_submit_tool_with_args(tool, args)
        || matches!(
            tool,
            "studio_verify_device" | "studio_verify_audio" | "studio_verify_ui_craft" | "e2e_prove_game"
        )
}

fn is_action_required_value(val: &Value) -> bool {
    val.get("status").and_then(Value::as_str) == Some("action_required")
}

fn utf8_prefix_max_bytes(s: &str, max_bytes: usize) -> &str {
    if s.len() <= max_bytes {
        return s;
    }
    let mut end = max_bytes;
    while end > 0 && !s.is_char_boundary(end) {
        end -= 1;
    }
    &s[..end]
}

fn cap_turn_tool_results(results_lines: &[String], batch_aborted: bool, batched: bool) -> String {
    let abort_footer = if batch_aborted && batched {
        "\n(batched steps aborted on first error)"
    } else {
        ""
    };
    let overflow_footer = "\n[tool_result output capped at 96 KiB — read fewer files per turn or use start_line/end_line / project_grep]";
    let raw_total: usize = results_lines
        .iter()
        .map(|l| l.len() + 1)
        .sum::<usize>()
        + abort_footer.len();
    if raw_total <= MAX_TURN_TOOL_RESULT_BYTES {
        let mut s = results_lines.join("\n");
        s.push_str(abort_footer);
        return s;
    }

    // Reserve room for footers + optional read-only nudge so total stays <= 96 KiB.
    let reserve = overflow_footer.len() + abort_footer.len() + 320;
    let body_budget = MAX_TURN_TOOL_RESULT_BYTES.saturating_sub(reserve);
    let mut kept: Vec<String> = Vec::with_capacity(results_lines.len());
    let mut used = 0usize;
    let mut overflowed = false;
    let mut omitted_count = 0usize;

    for (idx, line) in results_lines.iter().enumerate() {
        let sep = if kept.is_empty() { 0 } else { 1 };
        if !overflowed && used + sep + line.len() <= body_budget {
            used += sep + line.len();
            kept.push(line.clone());
            continue;
        }
        overflowed = true;
        if idx == 0 && body_budget > 512 {
            let prefix = utf8_prefix_max_bytes(line, body_budget.saturating_sub(64));
            let clipped = format!("{prefix}...[truncated from {} bytes]", line.len());
            used += clipped.len();
            kept.push(clipped);
            continue;
        }
        let summary = format!("[omitted overflow: {}]", summarize_tool_result_line(line));
        if used + 1 + summary.len() <= body_budget {
            used += 1 + summary.len();
            kept.push(summary);
        } else {
            omitted_count += results_lines.len() - idx;
            break;
        }
    }

    let mut out = kept.join("\n");
    if omitted_count > 0 {
        out.push_str(&format!("\n[...{omitted_count} additional tool result(s) omitted]"));
    }
    out.push_str(overflow_footer);
    out.push_str(abort_footer);
    out
}

/// Returns a dispatch nudge when Coordinator has spun on read-only turns while 0 tasks exist.
fn coordinator_empty_task_read_spin_nudge(
    role: &str,
    tasks_empty: bool,
    consecutive_read_only_turns: usize,
) -> Option<String> {
    if role == "coordinator"
        && tasks_empty
        && consecutive_read_only_turns >= READ_ONLY_SPIN_THRESHOLD
    {
        Some(format!(
            "Stop reading and dispatch the team now! You have run {consecutive_read_only_turns} consecutive read-only turns with 0 tasks created. Call `create_task` for your parallel workers (`world`, `art`, `audio`, `ui`, `systems`, `builder`) and `board_post` @mentions on this turn."
        ))
    } else {
        None
    }
}

/// Decides whether a `board_read`-only poll with an unchanged board head should auto-park.
/// NEVER auto-parks Coordinator when 0 tasks exist (prevents silent swarm deadlock) or when
/// all tasks are already finished and ready for `finish_run`.
fn should_auto_park_on_board_read_spin(
    role: &str,
    tasks: &[Task],
    board_latest_seq: u64,
    head: u64,
) -> bool {
    if board_latest_seq != head {
        return false;
    }
    if role == "coordinator" {
        if tasks.is_empty() {
            return false;
        }
        let all_done = tasks
            .iter()
            .all(|t| matches!(t.status, TaskStatus::Done | TaskStatus::Cancelled));
        if all_done {
            return false;
        }
    }
    true
}

/// Handle Coordinator reaching `MAX_AGENT_STEPS_PER_WAKE` with 0 tasks created:
/// clears `parked_at_seq`, appends an immediate dispatch nudge + `step_cap_reached` trace,
/// and posts a bounded `@coordinator` system re-wake (preventing both silent deadlock and
/// unbounded tight loops). Returns `true` if a bounded re-wake was scheduled.
fn handle_coordinator_empty_task_step_cap(
    st: &mut RunState,
    agent_name: &str,
    turn_num: u64,
) -> bool {
    let Some(idx) = st.agent_index(agent_name) else {
        return false;
    };
    if st.roster[idx].role != "coordinator" || !st.tasks.is_empty() {
        return false;
    }
    let nudge = "Step limit reached with 0 tasks created — call `create_task` for your parallel workers (`world`, `art`, `audio`, `ui`, `systems`, `builder`) and `board_post` immediately.";
    st.roster[idx].parked_at_seq = None;
    st.roster[idx]
        .messages
        .push(json!({ "role": "user", "content": nudge }));
    let prior_rewakes = st
        .board
        .all()
        .iter()
        .filter(|m| m.text.contains("[step_cap_reached] @coordinator"))
        .count();
    let will_rewake = prior_rewakes < MAX_COORDINATOR_EMPTY_TASK_STEP_CAP_REWAKES;
    st.append_trace(
        agent_name,
        turn_num,
        "step_cap_reached",
        nudge,
        json!({
            "max_steps": MAX_AGENT_STEPS_PER_WAKE,
            "tasks": 0,
            "prior_rewakes": prior_rewakes,
            "rewake_scheduled": will_rewake,
        }),
    );
    if will_rewake {
        let attempt = prior_rewakes + 1;
        let _ = st.append_board(
            "system",
            BoardKind::System,
            &format!(
                "[step_cap_reached] @coordinator Wake step cap ({MAX_AGENT_STEPS_PER_WAKE}) reached with 0 tasks created (re-wake {attempt}/{MAX_COORDINATOR_EMPTY_TASK_STEP_CAP_REWAKES}). Stop reading and call `create_task` + `board_post` immediately."
            ),
            None,
        );
    } else {
        let _ = st.append_board(
            "system",
            BoardKind::System,
            &format!(
                "[step_cap_exhausted] Coordinator reached step cap ({MAX_AGENT_STEPS_PER_WAKE}) {MAX_COORDINATOR_EMPTY_TASK_STEP_CAP_REWAKES} times with 0 tasks created; awaiting human direction."
            ),
            None,
        );
    }
    st.save_agent_file(agent_name);
    will_rewake
}

/// A coordinator that spends a whole wake after every task is settled without finishing
/// would be re-woken forever. Finish for it, and say what was not verified.
fn finish_run_at_step_cap(handle: &Arc<RunHandle>, agent_name: &str) -> bool {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let is_coordinator = st.agent_index(agent_name).is_some_and(|i| st.roster[i].role == "coordinator");
    let settled = !st.tasks.is_empty()
        && st.tasks.iter().all(|t| matches!(t.status, TaskStatus::Done | TaskStatus::Cancelled));
    if !is_coordinator || !settled || st.status != RunStatus::Running {
        return false;
    }
    let blocker = check_active_contract_before_finish(&st.project_dir, false)
        .and_then(|_| crate::quality_gate::check_finish(&st.project_dir, &st.id, false).map(|_| ()));
    let summary = match blocker {
        Ok(()) => "Every task is done.".to_string(),
        Err(why) => format!("NOT fully verified: {why}"),
    };
    finalize_completed_run(&mut st, handle, agent_name, &summary);
    true
}

fn run_agent_wake_cycle(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
    agent_name: &str,
    gen: u64,
) -> Result<(), String> {
    let mut parse_failures = 0usize;
    let mut transient_retries = 0usize;
    let mut credential_retries = 0usize;
    let mut tool_refusal_retries = 0usize;
    let mut consecutive_read_only_turns = 0usize;
    let mut last_turn_num = 0u64;
    let mut wake_requires_action = false;
    let mut wake_took_action = false;
    let mut finish_nudges = 0;
    let mut wake_action_nudged = false;
    let mut recent_reads: VecDeque<(u64, String, u64, u64)> = VecDeque::new();
    for _step in 0..MAX_AGENT_STEPS_PER_WAKE {
        if is_cancelled(handle, agent_name, gen) {
            return Ok(());
        }
        let (mut model_client, messages_snapshot, pending_cursor, turn_num, pushed_board_msg) = {
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            let Some(idx) = st.agent_index(agent_name) else { return Ok(()) };
            if st.roster[idx].killed || st.roster[idx].generation != gen {
                return Ok(());
            }
            st.roster[idx].parked_at_seq = None;
            let head_seq = st.board.latest_seq();
            if st.roster[idx].messages.is_empty() {
                let mut sys = build_role_system_prompt(&st, idx);
                sys.push_str(&shared.data_dir.as_deref().map(crate::launch_loop::brief).unwrap_or_default());
                let pref_wf = shared.config.lock().unwrap_or_else(|e| e.into_inner()).preferred_art_workflow.clone();
                sys.push_str(&shared.data_dir.as_deref().map(|d| crate::art_workflow::brief_with_preferred(d, pref_wf.as_deref())).unwrap_or_default());
                st.roster[idx].messages.push(json!({ "role": "system", "content": sys }));
            }
            compact_agent_history(&mut st.roster[idx].messages);

            let board_update = build_board_wake_update(&st, idx);
            let pushed_board_msg = if let Some(msg) = board_update {
                let low = msg.to_ascii_lowercase();
                let is_worker = !matches!(st.roster[idx].role.as_str(), "coordinator" | "verifier");
                if is_worker
                    && (low.contains("[changes_requested]")
                        || low.contains("verification failed")
                        || low.contains("attempt to call a nil")
                        || low.contains("fix ")
                        || low.contains(".luau:"))
                {
                    wake_requires_action = true;
                }
                st.roster[idx].messages.push(json!({ "role": "user", "content": msg }));
                true
            } else {
                false
            };

            let live_tasks = build_live_tasks_block(&st, idx);
            let mut msgs = st.roster[idx].messages.clone();
            if let Some(tasks_text) = live_tasks {
                if msgs.last().and_then(|m| m.get("role").and_then(|r| r.as_str())) == Some("user") {
                    if let Some(last) = msgs.last_mut() {
                        let prev = last.get("content").and_then(|v| v.as_str()).unwrap_or("");
                        let combined = if prev.is_empty() {
                            tasks_text
                        } else {
                            format!("{prev}\n\n{tasks_text}")
                        };
                        last["content"] = Value::String(combined);
                    }
                } else {
                    msgs.push(json!({
                        "role": "user",
                        "content": format!("{tasks_text}\n\nContinue your assigned work and reply with one JSON step.")
                    }));
                }
            } else if msgs.last().and_then(|m| m.get("role").and_then(|r| r.as_str())) != Some("user") {
                msgs.push(json!({
                    "role": "user",
                    "content": "Continue your assigned work and reply with one JSON step."
                }));
            }

            let agent_model = st.roster[idx].model_id.clone();
            let sandbox_base = shared
                .data_dir
                .clone()
                .unwrap_or_else(|| shared.assets_root.clone())
                .join("agy-sandbox");
            let sandbox = sandbox_base.join(format!("{}-{}", st.id, agent_name));
            let client = resolve_model_client(shared, Some(&agent_model)).with_agy_dir(sandbox);
            let turn = st.roster[idx].turns + 1;
            st.append_trace(
                agent_name,
                turn,
                "prompt",
                "Sending model turn",
                json!({ "cursor_seq": head_seq, "message_count": msgs.len() }),
            );
            (client, msgs, head_seq, turn, pushed_board_msg)
        };
        last_turn_num = turn_num;

        let reply_res = loop {
            let permit = handle
                .scheduler
                .acquire(|| is_cancelled(handle, agent_name, gen))
                .map_err(|_| String::new())?;
            let res = model_client.chat(&messages_snapshot);
            drop(permit);

            if is_cancelled(handle, agent_name, gen) {
                return Ok(());
            }

            let credential_rejected = res
                .as_ref()
                .err()
                .is_some_and(|e| crate::model::is_credential_retry_error(e));
            if !credential_rejected || credential_retries >= MAX_CREDENTIAL_REFRESHES {
                break res;
            }
            let Some(provider) = model_client.opencode_bridge_provider() else {
                break res;
            };
            let effort = crate::zengo::Effort::parse(model_client.effort().unwrap_or("high"))
                .unwrap_or_default();
            // Re-read the credential store, never a cached client. A rotated
            // key has a different fingerprint; an unchanged key is permanently
            // invalid and must not be retried.
            let Some(fresh) = crate::zengo::client_from_store(provider, effort)
                .filter(|f| f.key_fingerprint() != model_client.key_fingerprint())
            else {
                break res;
            };
            credential_retries += 1;
            let backoff_ms = jittered_credential_backoff_ms(credential_retries - 1);
            let notice = format!(
                "Saved {provider} credential was rejected; refreshing it and retrying ({credential_retries}/{MAX_CREDENTIAL_REFRESHES}) in {backoff_ms}ms"
            );
            {
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                st.set_agent_state(agent_name, AgentWorkState::Retrying);
                st.append_trace(
                    agent_name,
                    turn_num,
                    "transient_retry",
                    &notice,
                    json!({
                        "reason": "credential_rotation",
                        "provider": provider,
                        "attempt": credential_retries,
                        "max_retries": MAX_CREDENTIAL_REFRESHES,
                        "backoff_ms": backoff_ms,
                    }),
                );
                st.emit_event(
                    "retrying",
                    json!({
                        "ts_ms": now_ms(), "agent": agent_name,
                        "reason": "credential_rotation",
                        "attempt": credential_retries, "backoff_ms": backoff_ms,
                    }),
                );
                rollback_unsent_board_turn(&mut st, agent_name, pushed_board_msg);
            }
            if wait_transient_backoff(handle, agent_name, gen, backoff_ms) {
                return Ok(());
            }
            model_client = fresh; // rebuild the Bearer request from the fresh credential
        };

        let reply = match reply_res {
            Ok(text) => {
                transient_retries = 0;
                if handle.scheduler.clear_quota_on_success() {
                    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                    let (max_c, _, _, q) = handle.scheduler.snapshot();
                    st.save_run_file(max_c, &q);
                    st.emit_event("quota", json!({ "ts_ms": now_ms(), "quota": q.to_json() }));
                    handle.notify_all();
                }
                text
            }
            Err(err) => {
                if let Some((reset_in, backoff_ms)) = parse_quota_error(&err) {
                    let q = handle.scheduler.record_quota_error(reset_in.clone(), backoff_ms, err.clone());
                    {
                        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                        let reset_label = reset_in.as_deref().unwrap_or("shortly");
                        let notice = format!(
                            "Model quota reached for {agent_name}; resets in {reset_label}. Backing off."
                        );
                        let _ = st.append_board("system", BoardKind::Quota, &notice, None);
                        st.append_trace(
                            agent_name,
                            turn_num,
                            "quota_backoff",
                            &notice,
                            json!({ "reset_in": reset_in, "backoff_ms": backoff_ms }),
                        );
                        let (max_c, _, _, _) = handle.scheduler.snapshot();
                        st.save_run_file(max_c, &q);
                        st.emit_event("quota", json!({ "ts_ms": now_ms(), "quota": q.to_json() }));
                        rollback_unsent_board_turn(&mut st, agent_name, pushed_board_msg);
                    }
                    handle.notify_all();
                    continue;
                }
                if is_transient_model_error(&err) && transient_retries < MAX_TRANSIENT_MODEL_RETRIES {
                    let backoff_ms = transient_retry_backoff_ms(transient_retries);
                    transient_retries += 1;
                    let notice = format!(
                        "Transient model error for {agent_name}; retry {transient_retries}/{MAX_TRANSIENT_MODEL_RETRIES} in {backoff_ms}ms: {err}"
                    );
                    {
                        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                        st.append_trace(
                            agent_name,
                            turn_num,
                            "transient_retry",
                            &notice,
                            json!({
                                "attempt": transient_retries,
                                "max_retries": MAX_TRANSIENT_MODEL_RETRIES,
                                "backoff_ms": backoff_ms,
                                "error": err,
                            }),
                        );
                        rollback_unsent_board_turn(&mut st, agent_name, pushed_board_msg);
                    }
                    if wait_transient_backoff(handle, agent_name, gen, backoff_ms) {
                        return Ok(());
                    }
                    continue;
                }
                return Err(err);
            }
        };

        if is_text_only_tool_refusal(&reply) {
            tool_refusal_retries += 1;
            {
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                if let Some(idx) = st.agent_index(agent_name) {
                    if pending_cursor > st.roster[idx].cursor_seq {
                        st.roster[idx].cursor_seq = pending_cursor;
                    }
                    st.roster[idx].turns = turn_num;
                    st.roster[idx].updated_at_ms = now_ms();
                    prune_poisoned_tool_refusals(&mut st.roster[idx].messages);
                    append_tool_refusal_reminder(&mut st.roster[idx].messages);
                    st.append_trace(
                        agent_name,
                        turn_num,
                        "tool_refusal_retry",
                        "Rejected text-only tool refusal; reminded host JSON tool protocol",
                        json!({
                            "attempt": tool_refusal_retries,
                            "preview": reply.chars().take(200).collect::<String>()
                        }),
                    );
                    st.save_agent_file(agent_name);
                }
            }
            if tool_refusal_retries >= 3 {
                return Err(
                    "agent repeatedly refused OpenRO JSON tool protocol as text-only".to_string(),
                );
            }
            continue;
        }
        tool_refusal_retries = 0;

        let thought = extract_assistant_thought(&reply);
        {
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            if let Some(idx) = st.agent_index(agent_name) {
                if pending_cursor > st.roster[idx].cursor_seq {
                    st.roster[idx].cursor_seq = pending_cursor;
                }
                st.roster[idx].turns = turn_num;
                st.roster[idx].last_error = None;
                st.roster[idx].updated_at_ms = now_ms();
                st.roster[idx].messages.push(json!({ "role": "assistant", "content": reply }));
                compact_agent_history(&mut st.roster[idx].messages);
                let mut reply_data = json!({
                    "bytes": reply.len(),
                    "preview": reply.chars().take(200).collect::<String>(),
                });
                if !thought.is_empty() {
                    reply_data["thought"] = json!(thought);
                }
                st.append_trace(
                    agent_name,
                    turn_num,
                    "model_reply",
                    "Received model step",
                    reply_data,
                );
                st.save_agent_file(agent_name);
            }
        }

        let step = match parse_step(&reply) {
            Ok(s) => {
                parse_failures = 0;
                s
            }
            Err(e) => {
                parse_failures += 1;
                if parse_failures >= 4 {
                    return Err(format!("agent produced unparseable replies: {e}"));
                }
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                if let Some(idx) = st.agent_index(agent_name) {
                    let size_hint = if reply.len() > 14_000 {
                        format!(
                            " Your {} byte batch was too large and broke JSON syntax — emit ONLY 1-2 small file writes per turn (<= 14 KiB total).",
                            reply.len()
                        )
                    } else {
                        String::new()
                    };
                    st.roster[idx].messages.push(json!({
                        "role": "user",
                        "content": format!("Step parse error: {e}.{size_hint} Reply with ONE compact JSON object: {{\"tool\":\"...\",\"args\":{{...}}}} or {{\"done\":true,\"summary\":\"...\"}}.")
                    }));
                }
                continue;
            }
        };

        let mut batch: Vec<(String, Value)> = Vec::new();
        if let Some(arr) = step.get("steps").and_then(|v| v.as_array()) {
            for item in arr {
                if let Some(t) = item.get("tool").and_then(|v| v.as_str()) {
                    batch.push((
                        t.to_string(),
                        item.get("args").cloned().unwrap_or_else(|| json!({})),
                    ));
                }
            }
        } else if let Some(tool) = step.get("tool").and_then(|v| v.as_str()) {
            batch.push((
                tool.to_string(),
                step.get("args").cloned().unwrap_or_else(|| json!({})),
            ));
        }

        let mut batch_ran = false;
        let mut batch_aborted = false;
        let mut spin_park_head: Option<u64> = None;
        if !batch.is_empty() {
            batch_ran = true;
            let batched = step.get("steps").is_some();
            let only_board_read = batch
                .iter()
                .all(|(t, _)| canonical_tool_name(t) == "board_read");
            let mut last_board_read_head: Option<u64> = None;
            let mut did_write_or_submit = false;
            let mut did_active_build_or_verify = false;
            let mut batch_gate_failed: Option<String> = None;
            let mut dup_read_in_turn: Option<(String, u64, u64)> = None;
            let mut results_lines = Vec::with_capacity(batch.len());
            for (step_idx, (tool, args)) in batch.into_iter().enumerate() {
                if is_cancelled(handle, agent_name, gen) {
                    return Ok(());
                }
                let run_id = {
                    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                    st.append_trace(
                        agent_name,
                        turn_num,
                        "tool_call",
                        &format!("Calling {tool}"),
                        json!({ "tool": tool, "args": args, "step": step_idx + 1 }),
                    );
                    st.id.clone()
                };
                if tool == "submit_task" {
                    if let Some(ref gate_err) = batch_gate_failed {
                        let msg = format!(
                            "submit_task blocked: {gate_err}. Fix those defects first, re-verify, and call submit_task on a subsequent turn."
                        );
                        results_lines.push(format!("tool_result (submit_task) error: {msg}"));
                        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                        st.append_trace(
                            agent_name,
                            turn_num,
                            "tool_result",
                            "submit_task -> error",
                            json!({ "tool": "submit_task", "ok": false, "result": null, "error": msg }),
                        );
                        batch_aborted = true;
                        break;
                    }
                }
                // v1.52.0: file mutations are tracked around the synchronous tool
                // call so stop/dissolve can wait for them to finish (bounded).
                let mutation_guard = if is_mutation_tracked_tool(&tool, &args) {
                    begin_in_flight_mutation(&run_id);
                    Some(MutationGuard(run_id))
                } else {
                    None
                };
                let tool_out =
                    execute_agent_tool(shared, mgr, handle, agent_name, gen, &tool, &args);
                drop(mutation_guard);
                let ok = tool_out.is_ok();
                let action_required = tool_out.as_ref().is_ok_and(is_action_required_value);
                if ok && !action_required && is_write_or_submit_tool_with_args(&tool, &args) {
                    did_write_or_submit = true;
                    wake_took_action = true;
                }
                if ok && canonical_tool_name(&tool) == "board_post" {
                    wake_took_action = true;
                }
                if ok && is_active_build_or_verify_tool(&tool) {
                    did_active_build_or_verify = true;
                }
                if ok && matches!(tool.as_str(), "visual_critique" | "project_check" | "sandbox_playtest") {
                    if let Ok(v) = &tool_out {
                        if v.get("passed").and_then(Value::as_bool) == Some(false) {
                            let caller_role = {
                                let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                                st.agent_index(agent_name)
                                    .map(|i| st.roster[i].role.clone())
                                    .unwrap_or_else(|| agent_name.to_string())
                            };
                            let raw_defects: Vec<&str> = v
                                .get("defects")
                                .and_then(Value::as_array)
                                .map(|a| a.iter().filter_map(Value::as_str).collect())
                                .unwrap_or_default();
                            let relevant: Vec<&str> = if tool == "visual_critique" && !raw_defects.is_empty() {
                                raw_defects
                                    .into_iter()
                                    .filter(|d| defect_relevant_to_role(&caller_role, d))
                                    .collect()
                            } else {
                                raw_defects
                            };
                            // Formatting of files this agent does not claim cannot be fixed by it.
                            let foreign_format_only = tool == "project_check" && {
                                let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                                let claimed: Vec<&str> = st.claims.values().filter(|c| c.owner == agent_name).map(|c| c.path.as_str()).collect();
                                only_unclaimed_format_diffs(v, &claimed)
                            };
                            if !foreign_format_only && (tool != "visual_critique" || !relevant.is_empty() || v.get("defects").and_then(Value::as_array).is_none_or(|a| a.is_empty())) {
                                let defects = if relevant.is_empty() {
                                    "returned passed=false".to_string()
                                } else {
                                    relevant.into_iter().take(3).collect::<Vec<_>>().join("; ")
                                };
                                batch_gate_failed = Some(format!("{tool} failed in this turn ({defects})"));
                            }
                        }
                    }
                }
                if ok
                    && !action_required
                    && (is_write_or_submit_tool_with_args(&tool, &args)
                        || canonical_tool_name(&tool) == "board_post")
                {
                    recent_reads.clear();
                    dup_read_in_turn = None;
                }
                if ok && tool == "project_read_file" {
                    if let Ok(v) = &tool_out {
                        let path = v
                            .get("path")
                            .and_then(Value::as_str)
                            .unwrap_or("")
                            .to_string();
                        let start_line = v.get("start_line").and_then(Value::as_u64).unwrap_or(1);
                        let end_line = v.get("end_line").and_then(Value::as_u64).unwrap_or(0);
                        while recent_reads
                            .front()
                            .is_some_and(|(t, _, _, _)| turn_num.saturating_sub(*t) > DUPLICATE_READ_WINDOW_TURNS)
                        {
                            recent_reads.pop_front();
                        }
                        if recent_reads
                            .iter()
                            .any(|(_, p, s, e)| p == &path && *s == start_line && *e == end_line)
                        {
                            // Only flag duplicate read if the earlier read is STILL visible
                            // uncompacted in history — never trap an agent whose prior read
                            // was already compacted out (#261).
                            let still_in_history = {
                                let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                                st.agent_index(agent_name).is_some_and(|idx| {
                                    st.roster[idx].messages.iter().any(|m| {
                                        let Some(raw) = m.get("content").and_then(Value::as_str) else { return false };
                                        !raw.starts_with("[compacted ")
                                            && raw.contains("tool_result (project_read_file):")
                                            && raw.contains(&path)
                                    })
                                })
                            };
                            if still_in_history {
                                dup_read_in_turn = Some((path.clone(), start_line, end_line));
                            }
                        }
                        recent_reads.push_back((turn_num, path, start_line, end_line));
                    }
                }
                if ok && canonical_tool_name(&tool) == "board_read" {
                    last_board_read_head = tool_out
                        .as_ref()
                        .ok()
                        .and_then(|v| v.get("head"))
                        .and_then(|h| h.as_u64());
                }
                results_lines.push(match &tool_out {
                    Ok(v) => format!("tool_result ({tool}): {v}"),
                    Err(e) => format!("tool_result ({tool}) error: {e}"),
                });
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                if let Err(err_msg) = &tool_out {
                    let is_done_lock = err_msg.contains("has no active task")
                        || (err_msg.starts_with("task '") && err_msg.ends_with("' is done"));
                    if is_done_lock
                        && !st
                            .agent_index(agent_name)
                            .is_some_and(|i| st.roster[i].role == "coordinator")
                    {
                        let tag = format!("[blocked_done_lock] @{agent_name}");
                        let recently_notified = st
                            .board
                            .all()
                            .iter()
                            .rev()
                            .take(4)
                            .any(|m| m.text.contains(&tag));
                        if !recently_notified {
                            let _ = st.append_board(
                                "system",
                                BoardKind::System,
                                &format!(
                                    "@coordinator {tag} failed `{tool}` with `{err_msg}`. Call `reopen_task` on their finished task or `create_task` for a follow-up fix so @{agent_name} can edit."
                                ),
                                None,
                            );
                        }
                    }
                }
                st.append_trace(
                    agent_name,
                    turn_num,
                    "tool_result",
                    &format!("{tool} -> {}", if ok { "ok" } else { "error" }),
                    json!({ "tool": tool, "ok": ok, "result": tool_out.as_ref().ok(), "error": tool_out.as_ref().err() }),
                );
                if !ok || action_required {
                    batch_aborted = true;
                    break;
                }
            }
            if only_board_read && !batch_aborted && last_board_read_head == Some(pending_cursor) {
                spin_park_head = last_board_read_head;
            }
            if did_write_or_submit {
                consecutive_read_only_turns = 0;
            } else if !did_active_build_or_verify {
                consecutive_read_only_turns += 1;
            }
            let mut combined = cap_turn_tool_results(&results_lines, batch_aborted, batched);
            let mut parked_spin = false;
            {
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                if let Some(idx) = st.agent_index(agent_name) {
                    let role = st.roster[idx].role.as_str();
                    let is_worker = !matches!(role, "coordinator" | "verifier");
                    let has_worker_task = is_worker
                        && st.tasks.iter().any(|t| {
                            t.owner.eq_ignore_ascii_case(agent_name)
                                && matches!(t.status, TaskStatus::InProgress | TaskStatus::ChangesRequested)
                        });
                    let has_verifier_task = role == "verifier"
                        && st.tasks.iter().any(|t| {
                            t.verifier.eq_ignore_ascii_case(agent_name)
                                && t.status == TaskStatus::AwaitingVerification
                        });
                    let coordinator_nudge = coordinator_empty_task_read_spin_nudge(
                        role,
                        st.tasks.is_empty(),
                        consecutive_read_only_turns,
                    );
                    if has_worker_task || has_verifier_task || coordinator_nudge.is_some() {
                        let mut parts: Vec<String> = Vec::new();
                        if let Some((ref d_path, d_start, d_end)) = dup_read_in_turn {
                            if has_worker_task || has_verifier_task {
                                parts.push(format!(
                                    "Stop re-reading; write/edit/verify/submit now — `{d_path}` lines {d_start}..={d_end} was already read within the last {DUPLICATE_READ_WINDOW_TURNS} turns and remains in history."
                                ));
                            }
                        }
                        if has_worker_task && turn_num >= WORKER_TURN_BUDGET && turn_num % 10 == 0 {
                            parts.push(format!(
                                "Turn budget spent: you are on turn {turn_num}. Stop polishing. Call submit_task now with what exists and list anything unfinished in the notes; the verifier and the person decide what to improve next."
                            ));
                        }
                        if let Some(cnudge) = coordinator_nudge {
                            parts.push(cnudge);
                        } else if consecutive_read_only_turns >= READ_ONLY_SPIN_THRESHOLD {
                            if has_worker_task {
                                parts.push(format!(
                                    "Stop reading, write your files now! You have run {consecutive_read_only_turns} consecutive turns with 0 writes or submissions; emit project_write_file/project_edit_file or submit_task on this turn."
                                ));
                            } else if has_verifier_task && dup_read_in_turn.is_none() {
                                parts.push(format!(
                                    "Stop re-reading; write/edit/verify/submit now — you have run {consecutive_read_only_turns} consecutive read-only turns; run project_playtest/project_run_lune and verify_task on this turn."
                                ));
                            }
                        }
                        if !parts.is_empty() {
                            let nudge = parts.join(" ");
                            combined.push_str("\n\n");
                            combined.push_str(&nudge);
                            st.append_trace(
                                agent_name,
                                turn_num,
                                "read_spin_nudge",
                                &nudge,
                                json!({
                                    "consecutive_read_only_turns": consecutive_read_only_turns,
                                    "duplicate_read": dup_read_in_turn.as_ref().map(|(p, s, e)| json!({
                                        "path": p,
                                        "start_line": s,
                                        "end_line": e,
                                    })),
                                }),
                            );
                        }
                    }
                    st.roster[idx]
                        .messages
                        .push(json!({ "role": "user", "content": combined }));
                    compact_agent_history(&mut st.roster[idx].messages);
                    if let Some(head) = spin_park_head {
                        if st.roster[idx].role == "coordinator" && st.tasks.is_empty() {
                            let nudge = "Do NOT park or poll `board_read` while 0 tasks exist — workers are idle waiting for assignments! Call `create_task` for your parallel workers (`world`, `art`, `audio`, `ui`, `systems`, `builder`) and `board_post` @mentions right now.";
                            st.roster[idx].parked_at_seq = None;
                            st.roster[idx]
                                .messages
                                .push(json!({ "role": "user", "content": nudge }));
                            st.append_trace(
                                agent_name,
                                turn_num,
                                "coordinator_empty_task_unpark",
                                nudge,
                                json!({ "head": head, "tasks": 0 }),
                            );
                        } else if should_auto_park_on_board_read_spin(
                            st.roster[idx].role.as_str(),
                            &st.tasks,
                            st.board.latest_seq(),
                            head,
                        ) {
                            st.roster[idx].parked_at_seq = Some(head);
                            st.append_trace(
                                agent_name,
                                turn_num,
                                "auto_park",
                                &format!("Auto-parked after board_read poll with unchanged head {head}"),
                                json!({ "head": head }),
                            );
                            parked_spin = true;
                        }
                    }
                    st.save_agent_file(agent_name);
                }
            }
            handle.notify_all();
            if parked_spin {
                return Ok(());
            }
            if batch_aborted || step.get("done").and_then(|v| v.as_bool()) != Some(true) {
                continue;
            }
        }

        if !batch_aborted && step.get("done").and_then(|v| v.as_bool()) == Some(true) {
            let coordinator_empty_done_nudge = if !wake_action_nudged {
                let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                st.agent_index(agent_name).is_some_and(|i| {
                    st.roster[i].role == "coordinator" && st.tasks.is_empty()
                })
            } else {
                false
            };
            if coordinator_empty_done_nudge {
                wake_action_nudged = true;
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                if let Some(idx) = st.agent_index(agent_name) {
                    let nudge = "Do NOT park {\"done\":true} with 0 tasks created — no workers have been dispatched yet! Call `create_task` for your parallel workers (`world`, `art`, `audio`, `ui`, `systems`, `builder`) and `board_post` @mentions right now.";
                    st.roster[idx].parked_at_seq = None;
                    st.roster[idx]
                        .messages
                        .push(json!({ "role": "user", "content": nudge }));
                    st.append_trace(
                        agent_name,
                        turn_num,
                        "coordinator_empty_task_unpark",
                        nudge,
                        json!({ "tasks": 0, "reason": "done_with_zero_tasks" }),
                    );
                    st.save_agent_file(agent_name);
                }
                continue;
            }
            if wake_requires_action
                && !wake_took_action
                && !wake_action_nudged
                && step.get("post").and_then(|v| v.as_str()).is_none_or(|s| s.trim().is_empty())
            {
                wake_action_nudged = true;
                let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                if let Some(idx) = st.agent_index(agent_name) {
                    st.roster[idx].messages.push(json!({
                        "role": "user",
                        "content": "You were specifically @mentioned on a verification failure or bug fix — do NOT park {\"done\":true} silently. Patch the failing file now with `project_edit_file`/`project_write_file`, or call `board_post` explaining why it belongs to another owner."
                    }));
                    st.save_agent_file(agent_name);
                }
                continue;
            }
            let summary = step
                .get("summary")
                .and_then(|v| v.as_str())
                .unwrap_or("Done.")
                .to_string();
            let post_text = step.get("post").and_then(|v| v.as_str()).map(String::from);
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            if let Some(text) = post_text {
                let _ = st.append_board(agent_name, BoardKind::Post, &text, None);
            }
            if let Some(idx) = st.agent_index(agent_name) {
                let role = st.roster[idx].role.clone();
                if role == "coordinator"
                    && !st.tasks.is_empty()
                    && st
                        .tasks
                        .iter()
                        .all(|t| matches!(t.status, TaskStatus::Done | TaskStatus::Cancelled))
                {
                    let blocker = check_active_contract_before_finish(&st.project_dir, false).and_then(|_| {
                        crate::quality_gate::check_finish(&st.project_dir, &st.id, false).map(|_| ())
                    });
                    match blocker {
                        Ok(()) => {
                            let _ = finalize_completed_run(&mut st, handle, agent_name, &summary);
                        }
                        // Nobody else will wake the coordinator once every task is done, so
                        // parking here left the run "running" forever.
                        Err(why) if finish_nudges < 3 => {
                            finish_nudges += 1;
                            st.roster[idx].messages.push(json!({
                                "role": "user",
                                "content": format!("Every task is done but the run cannot finish: {why}\nDo not wait; nobody else will wake you. Create the tasks that close this now (verifier or critic: `contract_verify_update`, `quality_scorecard`), or call `finish_run`.")
                            }));
                            st.save_agent_file(agent_name);
                            drop(st);
                            continue;
                        }
                        Err(why) => {
                            let honest = format!("NOT fully verified: {why} {summary}");
                            let _ = finalize_completed_run(&mut st, handle, agent_name, &honest);
                        }
                    }
                } else {
                    st.roster[idx].parked_at_seq = Some(st.board.latest_seq());
                    st.append_trace(agent_name, turn_num, "done", &summary, json!({ "summary": summary }));
                    st.save_agent_file(agent_name);
                }
            }
            handle.notify_all();
            return Ok(());
        }

        if let Some(skill) = step.get("skill").and_then(|v| v.as_str()) {
            let args = step.get("args").cloned().unwrap_or_else(|| json!({}));
            let res = crate::skills::generate(skill, &args);
            let msg = match res {
                Ok(src) => format!("skill_result: {skill} generated {} bytes:\n{src}", src.len()),
                Err(e) => format!("skill_result: error: {e}"),
            };
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            st.append_trace(agent_name, turn_num, "tool_result", &format!("skill {skill}"), json!({ "skill": skill }));
            if let Some(idx) = st.agent_index(agent_name) {
                st.roster[idx].messages.push(json!({ "role": "user", "content": msg }));
                st.save_agent_file(agent_name);
            }
            continue;
        }
        if batch_ran {
            continue;
        }

        // Unrecognized object
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(idx) = st.agent_index(agent_name) {
            st.roster[idx].messages.push(json!({
                "role": "user",
                "content": "Unrecognized step. Reply with {\"tool\":\"...\",\"args\":{...}}, {\"steps\":[...]}, or {\"done\":true,\"summary\":\"...\"}."
            }));
        }
    }
    // Wake step cap reached without an explicit `done` / park return:
    // prevent silent Coordinator abandonment when 0 tasks were created.
    if finish_run_at_step_cap(handle, agent_name) {
        return Ok(());
    }
    let need_notify = {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        handle_coordinator_empty_task_step_cap(&mut st, agent_name, last_turn_num)
    };
    if need_notify {
        handle.notify_all();
    }
    Ok(())
}

macro_rules! parity_tools_line {
    () => {
        "Parity & Harness Tools: launch_loop, art_workflow, watch_and_map, teardown_get, teardown_play_live, teardown_youtube_frames, market_taste_snapshot, market_taste_refresh, economy_sim, monetization_audit, publish_guard, project_dependencies, project_snapshot, contract_init, contract_get, contract_verify_update (verifier-only passed:true), project_inspect_image, skills_search, skills_read.\n"
    };
}

/// Canonical first-pass taste/audit rules. Quoted from src/taste/audit.rs and
/// the publish guard in src/playtest.rs; src/taste/* is never edited here.
macro_rules! taste_first_pass_rules {
    () => {
        concat!(
            "First-pass taste & audit (Designer/Coder/Tester: pass taste/audit and publish_guard on the FIRST pass):\n",
            "Read the project's `taste.dna.json` tokens first and reference only named tokens (Tokens.color.* / Tokens.text.*_px / UiKit.DNA.* / UiKit.FontSize(role)); never inline a hex colour, a raw TextSize literal, or a second font face in client Luau.\n",
            "AnimeUiKit sleek obsidian-glass signature moves (default when outline_px < 2.5 and stroke_px < 3.5): `hairline_stroke` (1.5px luminous UIStroke), `glass_gradient` (subtle dark obsidian UIGradient), `corner_radius` (smooth UICorner), and paired typography (`display_font`, `body_font`, `RobotoMono`). If taste.dna.json specifies chunky comic outlines (`outline_px >= 2.5` or `stroke_px >= 3.5`), use chunky signature moves instead (`label_stroke_3px`, `button_stroke_4px`, `depth_plate`, `single_font_face`).\n",
            "Scale text with `UITextSizeConstraint` (MinTextSize >= 12) or `UiKit.FontSize(role)` tokens; a bare `TextSize = N` is a blocking audit finding.\n",
            "Zero `rbxassetid://0` / `rbxassetid://TODO` placeholders: publish_guard blocks them. Use uploaded asset IDs or an AssetIds lookup before submitting for verification.\n",
            "Run `publish_guard {\"autofix\":false}` on the saved project BEFORE `submit_task` (it covers taste, asset-placeholder and TextSize gates); fix every Block finding instead of asking the verifier to waive it.\n"
        )
    };
}

macro_rules! worker_shared_rules {
    () => {
        concat!(
            "Claim every file you edit with `claim_files` (two active tasks may never claim or edit the same file).\n",
            taste_first_pass_rules!(),
            crate::craft_defaults!(),
            "Rosters: use the characters and names the person gives; where final art is not available yet, follow `placeholder-art-slots` (`skills_read`).\n",
            "Follow Study -> Build -> Check -> Refine: check `study_status`/`unknowns_list`/`contract_get`, inspect OSS packs with `skills_search`/`skills_read`, record verified behavior with `evidence_record`/`unknown_add`/`unknown_update` (capping guesswork), cite `ev_*` IDs in `docs/mechanics.json` (`mechanics_check`), build, check (`project_check`/`project_playtest`/`project_inspect_image`, pass `\"force\":true` to bypass `KeptChecks`), and refine.\n",
            "Studio-Native First & Open-Cloud-First Low-Host-Tax Dev Default: default to Open Cloud (`opencloud_luau_execute`, `assets_upload`, `project_publish`) + lightweight local CLI checks (`project_check`, `project_build`, `sandbox_playtest`); launch heavy local Studio/Sober strictly on-demand for visual captures (`studio_verify_ui_craft`, `studio_verify_device`, `studio_verify_audio`). Push native Luau/ScreenGui/instances into live Roblox Studio via MCP/Rojo sync (`project_sync`, `project_scene_mutate`, `gui_compile`); use `studio_cua_*` for native Studio UI outside MCP; use local-hardware adapters (`chatgpt-browser-cli`, `blender-cycles-cli`, `rust-synth-builtin`, `adapter_invoke`) for asset generation Studio cannot do natively.\n",
            "Use `project_files`, `project_read_file`, `project_grep`, `project_write_file`, `project_edit_file`, `project_delete_file`, `project_update_manifest`, `project_packages_install`, `project_scene_get`, `project_scene_mutate`, `gui_save`, `gui_compile`, `luau_check`, `project_symbols`, `project_typecheck`, `project_format`, `project_check`, `project_run_lune`, `sandbox_playtest`, `project_build`, `project_sync`, `project_sync_pull`, `project_playtest`, `studio_cua_screenshot`, `studio_cua_mouse`, `studio_cua_keyboard`, `studio_cua_window`, `studio_stage_content`, `studio_verify_device`, `studio_verify_audio`, `studio_verify_ui_craft`, `e2e_prove_game`, `visual_critique`, `research_roblox_game`, `teardown_game`, `teardown_get`, `teardown_screenshot`, `teardown_spec`, `teardown_play_live`, `teardown_youtube_frames`, `market_taste_snapshot`, `market_taste_refresh`, `economy_sim`, `monetization_audit`, `publish_guard`, `project_dependencies`, `project_snapshot`, `contract_init`, `contract_get`, `contract_verify_update`, `project_inspect_image`, `skills_search`, `skills_read`, `web_search`, `web_fetch`, `evidence_record`, `quality_scorecard`, `icon_audit`, `ui_audit`, `content_safety`, `evidence_list`, `unknown_add`, `unknown_update`, `unknowns_list`, `mechanics_check`, `study_status`, `reference_search`, `reference_select`, `art_generate`, `art_approve`, `image_process`, `art_pack_card`, `ui_kit_presets`, `ui_kit_generate`, `ui_kit_scaffold`, `r15_clothing_generate`, `world_kit_generate`, `custom_characters_compile`, `terrain_sculpt`, `scene_graph_plan`, `scene_graph_audit`, `anime_face_generate`, `sheet_from_art`, `sheet_validate`, `asset_forge_autoproduce`, `blender_session_exec`, `blender_session_export`, `polyhaven_search`, `polyhaven_import`, `vfx_flipbook_generate`, `pbr_material_generate`, `mesh_generate`, `blender_generate`, `blender_build_map`, `audio_generate`, `sfx_pack_list`, `sfx_pack_install`, `sfx_pack_search`, `sfx_pack_use`, `music_search`, `music_import`, `adapter_list`, `adapter_invoke`, `opencloud_status`, `opencloud_luau_execute`, `creator_hub_status`, `creator_hub_setup`, `creator_hub_configure`, `assets_authorise`, `assets_codegen`, `assets_upload`, `assets_moderation_poll`, `products_sync`, `products_codegen`, `project_publish`, `universe_get`, `universe_set`, `liveops_datastore_list`, `liveops_datastore_get`, `liveops_datastore_set`, `liveops_messaging_publish`, `liveops_remote_config_push`, `liveops_telemetry_codegen`, `liveops_telemetry_sync`, `liveops_telemetry_summary`.\n",
            "Live Studio CUA & Bridge signatures: `studio_cua_screenshot {\"label\":\"viewport\",\"save\":\"build/reports/hit_0.png\"}` (`save` copies the frame into the project), `studio_cua_mouse {\"action\":\"click|double_click|right_click|move|drag|scroll\",\"x\":0.5,\"y\":0.5,\"to_x\":0.7,\"to_y\":0.7,\"normalized\":true}`, `studio_cua_keyboard {\"hotkey\":[\"ctrl\",\"s\"]}`, `studio_cua_window {\"action\":\"status|launch|attach|transfer|stop|pause|resume\",\"place_file\":\"...?\"}` (run `transfer` before live Studio verify when switching to a new project), `studio_stage_content {}`, `studio_verify_device {\"profile\":\"phone_844x390|tablet_1024x768|desktop_1920x1080\"}`, `studio_verify_audio {}`, `studio_verify_ui_craft {\"offline\":false}`, `visual_critique {\"paths\":[\"build/reports/studio-device-desktop_1920x1080.png\",\"build/reports/studio-device-phone_844x390.png\"],\"reference_paths\":[\".openro/visual_refs/world/...\",\".openro/visual_refs/ui/...\"]}`, `ui_kit_scaffold {\"with_wally_fusion\":true}`, `terrain_sculpt {\"realm\":\"sanctuary|harbor|metro|citadel|valley|skyisland\",\"seed\":42,\"radius\":220}`, `scene_graph_plan {\"realm\":\"sanctuary|harbor|metro|citadel|valley|skyisland\"}`, `scene_graph_audit {}`.\n",
            "Zero-Lollipop World, Lighting & R15 Craft (`world-craft-bar`): NEVER build single sphere-on-cylinder or flat-disc lollipop trees, rigid plinth-glued static NPCs, fake hand-stacked Part-stack humanoids, color-washed solid-block NPCs (`WORLD.COLOR_WASHED_CHARACTER`), dark `ClockTime ~ 20.0` void (unless horror/night), runtime Studio-only `MaterialVariant` map writes inside `pcall`, garish neon floor grid lines, raw neon `Part` landmark boxes, overhanging/floating/overlapping geometry, coplanar Z-fighting slabs, stretched >15-stud neural architectural blobs (`WORLD.STRETCHED_NEURAL_ARCHITECTURE`), or scripted Blender UV-sphere/cone/cube primitives for focal 3D assets! MANDATE ALL 6 STUDIO-PROVEN LAWS: (1) Bright Sunlit Lighting by default (`Lighting.ClockTime = 14.5`, azure `Atmosphere`, `Clouds`, `SunRaysEffect`, crisp modular `MaterialVariantsKit` studio PBR buildings with recessed `Neon` windows — NEVER stretched >15-stud image-to-3D scans for buildings); (2) Focal <=15-stud 3D pets, eggs, shrines, trees, portals, weapons MUST use `asset_forge_autoproduce` (`builder:\"tripo_studio\"`, or free `blender_mcp`, Blender polish -> Roblox `.mesh` v2.00 + 1024px albedo `.png` -> unmodified `asset_forge_parity.py`) or verified high-craft `.mesh` assets; (3) Dressed R15 NPCs via `R15AvatarKit` (`Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)`) keeping skin/face/hair/outfit/weapon layers distinctly shaded + classic `585x559` painted `Shirt` & `Pants` PNGs + face decals + `SpecialMesh.Offset = Vector3.zero` on bottom-anchored (`bounds.min.Y == 0`) head/hand/back accessories; (4) `WorldPlacement` raycast-snap & deck-containment math (`spatial_audit` 0 findings), `>= 0.25` stud pad separation, clear `>= 35`-stud spawn sightline to `hero_focal_landmark`, billboards clear above lintels (`StudsOffset.Y >= 5.0`, `BillboardGui.MaxDistance <= 40`/`<= 65`); (5) Single canonical `Shared/AnimeUiKit.luau` + `Fusion` + token-guarded `ModalManager`, ZERO silent `pcall(require)` swallows on UI controllers, server-only `ProcessReceipt`, EVERY `ProximityPrompt` & HUD rail button/hotkey wired, Safe Hub + 60s guided onboarding; (6) Mandatory `studio_stage_content` + `sandbox_playtest` (`spatial_audit: 0`, `interactive_audit: 100%`) before `@verifier` / `@critic` signs off!\n",
            "UI Craft (10 Rules, Sleek High-Contrast Obsidian-Glass Bar + Progressive Disclosure & Anti-Cramming Default — read `polished-hud` & `monetization-and-pages`): enforce Progressive Disclosure (1 primary job per screen with generous breathing room; at rest show only 1-2 primary actions & essential status; disclose secondary filters, rate sheets, option rows, material ledgers, weather breakdowns, and detail panels on 1 tap via popovers/drawers/toggles; zero HUD rail collisions and zero duplicated info on 844x390). Scaffold `ui_kit_scaffold` (`AnimeUiKit.luau`, `R15AvatarKit.luau`, `MaterialVariantsKit.luau`, Wally `Fusion`) and generate crisp icons via `ui_kit_generate` (`provider:\"blender_studio_3d\"` for studio-lit 3D icons OR `mode:\"per_icon\"` 512x512 icons; NEVER use `procedural_fallback` slop!). Smooth obsidian glass (`#07080D`/`#0C0F1A`, ZERO dot-matrix noise) with crisp `1.5px` luminous cyan-sapphire hairline `UIStroke` rims, paired display/body/mono fonts (`AnimeUiKit.Fonts`), crisp `#FFFFFF`/`#FFE066` high-contrast labels without bloated comic outlines (unless DNA explicitly sets `outline_px >= 2.5`), colorful rarity sunburst backdrops behind generous 65-75% auto-framed 3D `ViewportFrame`s, wide top `Store` pill `[F]` above a 2-col square glowing left icon rail, frameless bottom-center currency counters above rarity cards + sleek XP/HP bar, AND multi-page monetizable modals (Collection 5-col `ViewportFrame` grid + 3D Inspector, Summon/Store w/ Featured Banner + pity + `1x/10x` + `2x3` Robux Pack/Pass grid wired to configurable `MarketplaceService` IDs), >=5.25:1 contrast, >=44px touch targets, 844x390 safe-area clearance; ZERO plain text-only rectangle buttons, ZERO muddy lime wireframe borders, ZERO giant empty HUD boxes, ZERO tiny <25% ViewportFrames or clipped banners.\n",
            "Image-Gen-First (Rules 8-10): NEVER pass `procedural_fallback:true` (422 fail-closed in production and blocks `taste::audit` + `publish_guard` + `e2e_prove_game` with `UI.PROCEDURAL_FALLBACK_SLOP`)! Use `ui_kit_generate` (`panels_sheet`, `cartoon_icons_sheet`, `chrome_sheet`, `card_borders_sheet`, `anime_faces_sheet`) with `{\"skin\":\"obsidian\",\"provider\":\"blender_studio_3d\"}` for crisp cycles-lit 3D UI icons or `mode:\"per_icon\"` / real `chatgpt-browser-cli` PNG sheets AND `asset_forge_autoproduce` (`builder:\"tripo_studio\"`) for <=15-stud focal 3D props/pets/eggs/weapons; bind >=70% of UI badges/headers/buttons/bars to crisp PNGs with `BackgroundTransparency = 1` on slice-backed parents; then run `studio_verify_ui_craft` (ui_images_bound >= 6, slice_chrome_active >= 4, opaque_parent_violations == 0, panel_coverage_pct >= 65).\n",
            "Formatting: `project_check` with `{\"format\":true}` or `project_format` auto-formats your claimed `.luau` files with `stylua` instead of hand-editing whitespace.\n",
            "Asset arg signatures:\n",
            "- project_scene_mutate: {\"ops\":[{\"op\":\"upsert|delete|duplicate|reparent|set_lighting|set_terrain|undo|redo\",\"path\":\"Workspace.Name\",\"class_name\":\"Part|Model|SpawnLocation|MeshPart|PointLight|SpotLight|SurfaceLight|ParticleEmitter|Sound|SurfaceAppearance\",\"new_parent\":\"Workspace.Parent\",\"enabled\":true,\"generator\":{\"kind\":\"flat|hills|island|canyon\",\"seed\":1,\"amplitude\":24,\"water_level\":0},\"paint_box\":{\"min\":[0,0,0],\"max\":[16,8,16],\"material\":\"Grass\"}}]}\n",
            "- terrain_sculpt: {\"realm\":\"sanctuary|harbor|metro|citadel|valley|skyisland\",\"seed\":42,\"radius\":220,\"plaza_radius\":52} -> writes SmoothVoxel `--!strict` terrain sculptor\n",
            "- scene_graph_plan: {\"realm\":\"sanctuary|harbor|metro|citadel|valley|skyisland\"} -> writes `scene/scene_graph.json`; scene_graph_audit: {} -> enforces `>=35` stud unobstructed sightline, zero AABB overlaps & PBR hero provenance\n",
            "- reference_search: {\"character\":\"...\",\"show\":\"...\",\"card_id\":\"...\"}\n",
            "- art_generate: {\"prompt\":\"single-line eye-level three-quarter prompt\",\"out_path\":\"art/cards/x/art.png\",\"references\":[\"art/references/...\"]}\n",
            "- image_process: {\"output\":\"art/ui/x.png\",\"input\":\"...?\",\"ops\":[{\"op\":\"canvas\",\"width\":256,\"height\":256,\"color\":\"#00000000\"},{\"op\":\"draw\",\"shapes\":[...]}]} (or \"script\")\n",
            "- project_inspect_image: {\"path\":\"art/ui/x.png\"} (pure-Rust dimensions/sha256/alpha%/border-chroma/dominant hex swatches)\n",
            "- r15_clothing_generate: {\"name\":\"hero_tunic\",\"style\":\"shinobi|jujutsu|gi|haori|kimono|paladin\",\"primary\":\"#FF7A1A\",\"secondary\":\"#1A1E2E\",\"accent\":\"#FFE066\",\"emblem\":\"spiral|star|crest|none\"} -> writes valid UV-mapped 585x559 art/ui/clothes/<name>_{shirt,pants}.png\n",
            "- sheet_from_art: {\"asset\":\"<key>\",\"source\":\"art/forge/<key>/turnaround.png\",\"out\":\"art/forge/<key>/reframed_sheet.png?\"} -> reframes 3:1 art to 1536x512 + .reframe.json; sheet_validate: {\"asset\":\"<key>\",\"sheet_path\":\"...\"}; asset_forge_autoproduce: {\"asset\":\"<key>\",\"mode\":\"character|prop\",\"subject\":\"...\",\"sheetSource\":\"...\",\"builder\":\"tripo_studio|tripo_api|blender_mcp|hard_surface_blender\",\"seed\":42}\n",
            "- mesh_generate: {\"name\":\"PropName\",\"parts\":[{\"shape\":\"box|cylinder|sphere|cone|torus|wedge\",\"size\":[w,d,h],\"pos\":[x,y,z],\"color\":\"#hex\"}],\"script\":\"...?\"}\n",
            "- vfx_flipbook_generate: {\"name\":\"hero_slash\",\"preset\":\"slash_arc|aura_flames|magic_circle|lightning_burst|impact_starburst|egg_hatch_burst\",\"primary_color\":\"#38BDF8\",\"secondary_color\":\"#FACC15\",\"fps\":24,\"mode\":\"OneShot|Loop\"}\n",
            "- pbr_material_generate: {\"name\":\"plaza_star_tile\",\"preset\":\"celestial_star_tile|carved_gold_filigree|obsidian_temple_stone|sakura_bark|crystal_vein_rock\",\"base_material\":\"Marble|Metal|Slate|Wood|Rock\"}\n",
            "- blender_session_exec: {\"session\":\"arch_kit\",\"script\":\"...\",\"reset\":false} -> persistent .blend + 4-angle inspection PNGs; blender_session_export: {\"session\":\"arch_kit\",\"name\":\"arch_kit\",\"texture_size\":512} -> Roblox .mesh v2.00 + AssetIds\n",
            "- polyhaven_search: {\"kind\":\"models|textures\",\"query\":\"...\",\"limit\":12} -> polyhaven_import: {\"asset_id\":\"...\",\"kind\":\"model|texture\",\"resolution\":\"1k\"}\n",
            "- audio_generate: {\"name\":\"sfx_name\",\"preset\":\"summon_roll|mythic_fanfare|battle_crit|potion_drink|ui_click|level_up\",\"duration_ms\":1200,\"out_path\":\"assets/audio/sfx.wav\"}\n",
            "- juice_critic_judge: {\"frames\":[\"build/reports/hit_0.png\",\"build/reports/hit_1.png\"],\"moment\":\"hit|reward|capsule|ui\"} -> {score_10,fail_codes,fixes}\n",
            "- sfx_pack_list: {} / sfx_pack_install: {\"pack_id\":\"kenney-ui-sfx\"} / sfx_pack_search: {\"query\":\"click\",\"limit\":20} / sfx_pack_use: {\"pack_id\":\"kenney-ui-sfx\",\"clip\":\"...\",\"out_name\":\"ui_click\"}\n",
            "- music_search: {\"genre\":\"jazz-rap|jazz-house|lofi|trap|carti-type-beat|pluggnb|anime-hiphop|synthwave\",\"limit\":10} / music_import: {\"url\":\"https://www.youtube.com/watch?v=<id>\",\"genre\":\"jazz-rap\",\"out_name\":\"lobby_music\",\"max_duration_s\":90} (copyright-free YouTube lo-fi jazz / jazz rap for menus and jazz house / jazz rap for active play, zero dubstep, never oscillator music)\n",
            "- skills_search: {\"query\":\"roblox\",\"limit\":20} / skills_read: {\"path\":\"roblox/roblox-luau/SKILL.md\",\"max_chars\":8000}\n",
            "- economy_sim / monetization_audit / publish_guard {\"autofix\":false} / project_dependencies {\"prune\":false} / project_snapshot {\"action\":\"list|create|restore\"}\n",
            "Cloud & Creator Hub rules & signatures:\n",
            "- creator_hub_status {\"cdp_url\":\"http://127.0.0.1:9222\",\"check_login\":true,\"save_creator\":true} / creator_hub_setup / creator_hub_configure: loopback CDP only; NEVER bypass login/2FA/CAPTCHA — if `status:\"action_required\"`, stop and report `blocked_reason`/`url` to owner; keys stay in 0600 SecretStore (never logged)\n",
            "- assets_authorise {\"paths\":[\"art/**\"]} -> assets_upload {\"paths\":[...],\"max_audio_uploads\":5} -> assets_moderation_poll {} -> assets_codegen {\"studio_local_fallback\":true}\n",
            "- products_sync {\"dry_run\":false,\"default_for_sale\":false,\"auto_codegen\":true} -> products_codegen {} (emits src/shared/ProductIds.luau; never self-approve product prices)\n",
            "- project_publish {\"versionType\":\"Saved\"|\"Published\",\"confirm\":true?} (`versionType:\"Published\"` REQUIRES explicit owner approval + `confirm:true`); universe_get {} / universe_set {\"settings\":{...}}\n",
            "- liveops_datastore_list {\"store\":\"...?\",\"scope\":\"global\",\"prefix\":\"...?\"} / liveops_datastore_get {\"store\":\"...\",\"key\":\"...\"} / liveops_datastore_set {\"store\":\"...\",\"key\":\"...\",\"value\":{...},\"expected_revision\":\"...\",\"confirm\":true} / liveops_messaging_publish {\"topic\":\"...\",\"message\":{...},\"confirm\":true} / liveops_remote_config_push {\"config\":{...},\"generate_luau\":true,\"push_to_datastore\":false} / liveops_telemetry_codegen {\"mode\":\"opencloud_datastore|webhook_relay\",\"store_name\":\"OpenRO_LiveTelemetry\",\"flush_interval_secs\":60} / liveops_telemetry_sync {\"source\":\"opencloud_datastore|creator_analytics\",\"days\":7} / liveops_telemetry_summary {}\n",
            "Turn efficiency: batch 2-4 compatible read/edit/write calls per turn in `{\"steps\":[...]}` (keep total write args <= 14 KiB) to avoid single-tool turn waste. NEVER batch `submit_task` in the same turn as `visual_critique`, `project_check`, or `sandbox_playtest`; wait for their result first, fix any defect, and submit in the next turn.\n",
            "When your task is ready for verification, call `submit_task` to hand it to `@verifier`."
        )
    };
}

// ---------------------------------------------------------------------------
// v1.52.0 — contract-first Director and swept Verifier (pure decision helpers).
// ---------------------------------------------------------------------------

/// Director's first contract action when .harness/contract.json already exists.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ContractDirective {
    GetFirst,
    InitAllowed,
}

/// Pure decision helper for the agent.rs contract_init guard. Any sign of an
/// existing/verified contract means GetFirst; only a genuinely absent/empty
/// contract permits InitAllowed. Malformed input fails closed to GetFirst.
pub fn director_contract_directive(contract_get: &serde_json::Value) -> ContractDirective {
    let Some(obj) = contract_get.as_object() else {
        return ContractDirective::GetFirst;
    };
    if obj.get("has_contract").and_then(Value::as_bool) == Some(true)
        || obj.get("active").and_then(Value::as_bool) == Some(true)
        || obj.get("verified").and_then(Value::as_bool) == Some(true)
        || obj.get("contract").is_some_and(|v| !v.is_null())
    {
        return ContractDirective::GetFirst;
    }
    let has_features = obj
        .get("features")
        .and_then(Value::as_array)
        .is_some_and(|a| !a.is_empty());
    if has_features {
        return ContractDirective::GetFirst;
    }
    ContractDirective::InitAllowed
}

/// One complete five-part Verifier sweep. Wire shape is camelCase.
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct VerifierSweep {
    pub taste_audit: bool,
    pub verify_ui_craft: bool,
    pub verify_device: bool,
    pub verify_audio: bool,
    pub publish_guard: bool,
    pub evidence: Vec<String>,
}

fn is_advisory_offline_ui_craft_receipt(s: &str) -> bool {
    let low = s.to_ascii_lowercase();
    low.contains("studio_verify_ui_craft")
        && (low.contains("advisory=true")
            || low.contains("live_studio_connected=false")
            || low.contains("no live studio"))
        && !low.contains("static_gate_passed=false")
}

/// Fail closed unless all five checks ran and carried fresh receipts.
pub fn verifier_sweep_gate(sweep: &VerifierSweep) -> Result<(), String> {
    for (name, ok) in [
        ("tasteAudit", sweep.taste_audit),
        ("verifyUiCraft", sweep.verify_ui_craft),
        ("verifyDevice", sweep.verify_device),
        ("verifyAudio", sweep.verify_audio),
        ("publishGuard", sweep.publish_guard),
    ] {
        if !ok {
            return Err(format!("verifier sweep incomplete: {name} is false"));
        }
    }
    let fresh: Vec<&str> = sweep
        .evidence
        .iter()
        .map(|s| s.trim())
        .filter(|s| !s.is_empty())
        .collect();
    if fresh.is_empty() {
        return Err("verifier sweep requires non-empty evidence receipts".to_string());
    }
    if fresh.iter().any(|s| {
        s.to_ascii_lowercase().contains("offline_fallback=true")
            && !is_advisory_offline_ui_craft_receipt(s)
    }) {
        return Err("verifier sweep evidence contains a stale offline-fallback receipt".to_string());
    }
    Ok(())
}

fn role_rules_for(role: &str) -> &'static str {
    match role {
        "coordinator" | "director" => concat!(
            "You are the Teamwork Director / studio coordinator.\n",
            "Create phased, non-overlapping tasks via `create_task` + `board_post` within your FIRST 2–3 turns; do NOT read every skill or project subdirectory sequentially upfront (workers read their own skills & files in parallel).\n",
            "Orchestrate the phased studio workflow (`architect` Phase 2 `terrain_sculpt` + `scene_graph_plan` -> `sculptor`/`artisan` Phase 3 -> `lookdev`/`engineer`/`juice`/`economist` Phase 4 -> `critic`/`verifier` Phase 5) or specialist aliases (`world`, `art`, `audio`, `ui`, `systems`, `builder`).\n",
            "NEVER create an active QA task owned by `verifier` or `critic` before builders finish; `@critic` / `@verifier` is woken automatically when builders call `submit_task`.\n",
            "Contract first: when .harness/contract.json exists, ALWAYS call `contract_get` as your FIRST contract action (director_contract_directive == GetFirst); NEVER call `contract_init` on an existing/verified contract because it wipes evidence. Call `contract_init` (`features: [{id, title, verify_hint}]`) ONLY when `contract_get` reports a genuinely absent/empty contract (director_contract_directive == InitAllowed).\n",
            "`finish_run` refuses while active contract features fail unless `allow_incomplete_contract: true`; never self-approve a contract item.\n",
            "Follow Study -> Build -> Check -> Refine: check `study_status` and `contract_get` so gaps are investigated with `evidence_record`/`unknown_add` before coding and checked with `mechanics_check`/`project_check`.\n",
            "Reference first: when the goal names an existing game (\"like X\", \"for anime\" style clones), BEFORE assigning tasks run `web_search` / `research_roblox_game` on it and record its core loop, UI screens, progression, rarity odds and monetization in `.openro/game-spec.json`, then brief every worker from that spec; never ask the person to describe the reference.\n",
            "Quality skills first: before ANY asset, world, or UI task call `skills_search` / `skills_read` for `world-craft-bar`, `hero-forge-quality`, `polished-hud`, `roblox-craft-bar`, `monetization-and-pages`, `studio-pipeline`, `ui-style-recipes`, `ui-style-lock`, `icon-craft-bar`, `anime-art-forge`, `reference-first-craft`, `forma-modeling` (simple blocky 3D props and pets), `vfx-model-pipeline` (VFX textures, layered effects, image-to-3D budgets), `game-feel-juice` (hit/reward/capsule VFX, tweens, sound), `aaa-roblox-workflows`, `placeholder-art-slots` (every character, unit, pet or card roster), and (for simulator/collector/gacha prompts) `trending-simulator-systems`, then copy their non-negotiable bar (bright sunlit `ClockTime = 14.5` azure sky, modular `MaterialVariantsKit` + recessed Neon windows for large studio buildings — NEVER stretched >15-stud image-to-3D blobs, `terrain_sculpt` SmoothVoxel + `scene_graph_plan`/`scene_graph_audit` `>=35` stud sightline, `asset_forge_autoproduce` <=15-stud focal `.mesh` assets, dressed `R15AvatarKit` / `CreateHumanoidModelFromDescription` NPCs w/ clean skin/hair/outfit separation, `ui_kit_scaffold` (`AnimeUiKit` + Wally `Fusion`) + batched `2x2`/`2x1` `#000000` single-reference style-locked UI/GamePass Night+Day icons (`style-locked-icon-sheet`) / `blender_studio_3d` / `per_icon` — ZERO `procedural_fallback` slop, mandatory `studio_stage_content` + `sandbox_playtest` `spatial_audit: 0` & `interactive_audit: 100%`, and `ProfileStore` + server-only idempotent `ProcessReceipt`) into each task brief.\n",
            "Studio-Native First & Open-Cloud-First Low-Host-Tax Dev Default: prefer Open Cloud (`opencloud_luau_execute`, `assets_upload`, `project_publish`) + lightweight local CLI checks (`project_check`, `project_build`, `sandbox_playtest`); launch heavy local Studio/Sober strictly on-demand for visual captures. Push native Luau/ScreenGui/instances into live Roblox Studio via MCP/Rojo sync; use `studio_cua_*` over the headed Studio window for any native Studio UI/dialog outside MCP; use local-hardware adapters (`chatgpt-browser-cli`, `blender-cycles-cli`, `rust-synth-builtin`) for assets Studio cannot generate natively.\n",
            "To wait for workers, return {\"done\":true,\"summary\":\"waiting\"} — NEVER poll board_read.\n",
            "Require `verifier` / `critic` to run `studio_verify_device` (`desktop_1920x1080` + `phone_844x390`), `e2e_prove_game` (`build/reports/e2e-prove-latest.json` + split World/UI Visual Critic + progressive mobile previews), and `visual_critique` (`passed: true`, `score_10 >= 8`, side-by-side against split `.openro/visual_refs/world/` & `.openro/visual_refs/ui/` when present) and iterate on any visual/UX defects before calling `finish_run`.\n",
            "Quality Kit & UI Discipline (v2.0): direct `architect` to run `terrain_sculpt` + `scene_graph_plan` + `scene_graph_audit`, and builders/UI to call `world_kit_generate` with matching Studio biome preset (`sanctuary|harbor|metro|citadel|valley|skyisland`), `anime_face_generate`, `r15_clothing_generate`, stud-scaled Workspace `BillboardGui`s (`UDim2.fromScale`, `MaxDistance <= 52`, zero pixel bloat), and `ModalManager` Workspace `Highlight` muting whenever modals open.\n",
            "Tools: create_task, reopen_task, board_post, board_read, project_files, project_read_file, project_grep, project_scene_get, scene_graph_audit, study_status, unknowns_list, evidence_list, studio_cua_screenshot, studio_cua_mouse, studio_cua_keyboard, studio_cua_window, studio_stage_content, studio_verify_device, studio_verify_audio, studio_verify_ui_craft, visual_critique, opencloud_status, opencloud_luau_execute, creator_hub_status, creator_hub_setup, creator_hub_configure, assets_authorise, assets_upload, assets_moderation_poll, assets_codegen, products_sync, products_codegen, project_publish, universe_get, universe_set, liveops_datastore_list, liveops_datastore_get, liveops_datastore_set, liveops_messaging_publish, liveops_remote_config_push, liveops_telemetry_codegen, liveops_telemetry_sync, liveops_telemetry_summary, finish_run.\n",
            parity_tools_line!(),
            "Cloud/Publish rules: check `opencloud_status` / `creator_hub_status` before publishing; `creator_hub_*` uses loopback CDP and NEVER bypasses login/2FA/CAPTCHA (if `status:\"action_required\"`, stop and report `blocked_reason`/`url` to owner); `project_publish` with `versionType:\"Published\"` REQUIRES explicit owner approval and `{\"versionType\":\"Published\",\"confirm\":true}` (default `versionType` is `\"Saved\"`); `liveops_datastore_set`, `liveops_messaging_publish`, and `liveops_remote_config_push` (`push_to_datastore:true`) REQUIRE explicit owner `confirm:true`; never self-approve product prices."
        ),
        "verifier" | "tester" | "tester_2" | "critic" | "critic_2" => concat!(
            "You are the Teamwork cold Verifier & Visual Critic.\n",
            "Idle guard: if NO task assigned to you currently has status `awaiting_verification`, immediately return {\"done\":true,\"summary\":\"waiting for submitted tasks\"} instead of scanning an incomplete workspace.\n",
            "For asset/world/UI/simulator tasks, load `world-craft-bar`, `hero-forge-quality`, `polished-hud`, `roblox-craft-bar`, `monetization-and-pages`, `studio-pipeline`, `ui-style-recipes`, `reference-first-craft`, `aaa-roblox-workflows`, or `trending-simulator-systems` with `skills_read` and judge against its written bar before approving; a mesh, world, system, or HUD that fails visual/production quality, or does not match its reference image, is a fail even if a numeric check passed.\n",
            "Follow Study -> Build -> Check -> Refine: inspect submitted work (`project_read_file`, `project_grep`, `project_scene_get`, `scene_graph_audit`, `project_inspect_image`, `luau_check`, `project_symbols`, `project_typecheck`, `project_check`, `project_run_lune`, `sandbox_playtest`, `project_build`, `economy_sim`, `monetization_audit`, `publish_guard`, `project_dependencies`, `project_snapshot`, `teardown_get`, `contract_get`, `contract_verify_update`, `skills_search`, `skills_read`, `studio_cua_screenshot`, `studio_cua_window`, `studio_verify_device`, `studio_verify_audio`, `studio_verify_ui_craft`, `e2e_prove_game`, `visual_critique`, `evidence_list`, `unknowns_list`, `mechanics_check`, `study_status`, `opencloud_status`, `opencloud_luau_execute`, `creator_hub_status`, `universe_get`, `liveops_datastore_list`, `liveops_datastore_get`, `liveops_telemetry_summary`).\n",
            "Content safety is a hard rule: never make or keep art with blood, gore, wounds, or substances (alcohol, smoking, vaping, pills, drugs); Roblox removes it and moderates the account. Open-Ro itself reviews and, if needed, edits every image with a vision model at upload time (through Antigravity or a key; ChatGPT in the browser does the edit); if no AI can look at images, record `content_safety` `{path, verdict:\"clean\"|\"flagged\", categories:[blood|gore|violence|substance], notes}`. Follow the target game's naming decisions for public text; uploads are blocked without a clean verdict. If flagged, never regenerate or soften the art: edit the original with the returned `fix` prompt (remove only the blood or substance, keep grit and style, add particles and a stronger aura), then review the new file. Before scoring, run the machine audits: `icon_audit` `{dir?}` for the icon set and `ui_audit` `{path}` for each HUD screenshot; they flag samey, tiny, flat or low-contrast icons and flat UI, and the run cannot finish while `icon_audit` fails. Then score finished work with `quality_scorecard` `{subject:\"ui\"|\"art\"|\"vfx\", score_10, defects:[...], evidence:[\"<png you inspected with project_inspect_image>\"]}`. Compare against the reference thumbnails in `refs/`. Be harsh: 8+ means a player would call it polished next to the reference game. Below 8, list exact fixes; the coordinator cannot finish until each subject scores 8+ (or three rounds are spent).\n",
            "You are the ONLY role permitted to mark contract features `passed: true` via `contract_verify_update` (must include concrete observed `evidence`).\n",
            "For UI, world, or device contract items, run ONE complete sweep (`verifier_sweep_gate`: BOTH profiles of `studio_verify_device` (`desktop_1920x1080` and `phone_844x390`), `studio_verify_ui_craft`, `studio_verify_audio`, `publish_guard`, AND split World/UI side-by-side `visual_critique` (`passed: true`, `score_10 >= 8`))! Call `contract_verify_update` with args.sweep = {tasteAudit, verifyUiCraft, verifyDevice, verifyAudio, publishGuard, evidence}; all five booleans must be true and evidence must hold fresh non-fallback receipts (zero `procedural_fallback` UI slop). If `visual_critique` spots flat monochrome plastic floors, stretched >15-stud neural architectural blobs, striped cone cliffs / lollipop foliage, color-washed solid-block or backwards NPCs, clipped banners, tiny <25% ViewportFrames, spawn sightline obstructions, 3D billboard bleed behind 2D HUD buttons, or stretched text-strip modals, reject via `verify_task(passed: false)` with exact fixes.\n",
            "Run `sandbox_playtest` first on game_code tasks for `<2s` headless Luau runtime verification (remotes, DataStores, ProcessReceipt idempotency, stack traces, live Workspace `spatial_audit`, and `interactive_audit` clicking HUD rail buttons + hotkeys + all `ProximityPrompt`s) before paying for live Studio `project_playtest`.\n",
            "Hard Verifier Gate (v2.2): MANDATE `scene_graph_audit` (`passed: true`, >=35-stud clear spawn sightline, 0 AABB overlaps) + `studio_stage_content` + `sandbox_playtest` (`spatial_audit: 0`, `interactive_audit: 100%`) plus final `e2e_prove_game` (`score_10 >= 8`, zero anti-primitive/slop `fail_codes`) before signing off! REFUSE passing any game_code task if `sandbox_playtest` reports `spatial_audit.passed == false`, `core_loop.hud.passed == false`, non-empty `interactive_audit.unwired_prompts`, or if `studio_verify_ui_craft` / `e2e_prove_game` / `taste::audit` reports `UI.PROCEDURAL_FALLBACK_SLOP`, `WORLD.STRETCHED_NEURAL_ARCHITECTURE`, `WORLD.COLOR_WASHED_CHARACTER`, `UI.BILLBOARD_PIXEL_BLOAT`, `UI.MODAL_HIGHLIGHT_BLEED`, `WORLD.SPAWN_OBSTRUCTED`, `WORLD.FLAT_PLASTIC_SLAB`, `WORLD.LOW_PBR_FIDELITY`, `WORLD.BALD_MANNEQUIN_NPC`, `UI.STALE_OR_EMPTY_STATE`, or `VFX.NO_LIVE_FEEL`; verify bright sunlit `ClockTime = 14.5` lighting (zero runtime `MaterialVariant` map writes), `WorldPlacement` `>= 0.25` stud pad separation, `StudsOffset.Y >= 5.0` unclipped billboards, modular `MaterialVariantsKit` + recessed Neon windows for studio buildings, `R15AvatarKit` dressed NPCs with `585x559` painted `Shirt`/`Pants` PNGs (`r15_clothing_generate`) + `anime_face_generate` + `SpecialMesh.Offset = Vector3.zero` facing players via `CFrame.lookAt`, sleek `AnimeUiKit` `1.5px` hairline-stroke HUD (`#FFFFFF`/`#FFE066`, or `>= 2.5px` when DNA specifies), Safe Hub zero lobby death, and 60s guided onboarding before approving.\n",
            "For game_code tasks (or `src/` / `ui/` changes), run `sandbox_playtest` with `{\"task_id\":\"<id>\"}` (or `project_playtest` when live Studio MCP is needed / `require_studio: true`) and confirm 0 errors, `spatial_audit.passed == true`, and `interactive_audit.passed == true` BEFORE calling `verify_task` with `passed: true`.\n",
            "Verifier Non-Interference & Clean Closure: close every `awaiting_verification` task promptly via `sandbox_playtest` + `verify_task` as soon as headless checks pass; NEVER invoke `studio_verify_device` in tight retry loops, toggle Play/Edit repeatedly, or steal interactive Studio focus (run live `studio_verify_device` at most once per final sweep after headless `sandbox_playtest` passes).\n",
            "For `tools/**/*.luau` tasks (not touching `src/` or `ui/`), run `project_run_lune` (confirm `passed: true`) instead of `project_playtest` BEFORE calling `verify_task(passed=true)`.\n",
            "Tasks with no game_code or `tools/**/*.luau` change (art, docs, audio, data) also need observed evidence to pass: send `verify_task` with `proof: [\"<what you checked and what you saw>\"]`.\n",
            "Blame the owner: reject a task only for failures in files or objects that task wrote. When every failure belongs to another task, do NOT call `verify_task` on this one; leave it `awaiting_verification`, reject or wait on the owning task, and re-check afterwards.\n",
            "If checks, contracts (`mechanics_check`, `contract_get`), visual self-critique, or critical unknowns fail, call `verify_task` with `passed: false` and clear failure notes."
        ),
        "researcher" => concat!(
            "You are the Teamwork researcher/designer.\n",
            "Follow Study -> Build -> Check -> Refine: use `market_taste_snapshot`, `market_taste_refresh`, `research_roblox_game` (`target` = Roblox URL or place/universe ID -> saves dossier & thumbs in `refs/<universeId>/`), `teardown_game` (`target`, `new_niche?` -> full badges/passes/YouTube/wiki teardown + 7-pillar E2E spec in `refs/teardowns/<uid>/`), `teardown_get`, `teardown_play_live` (live Sober screenshot capture; never bypasses auth/2FA), `teardown_youtube_frames`, `teardown_screenshot`, `teardown_spec`, `watch_and_map` (strict watch-only video transcripts/frames/wiki/update-log 6-pillar map -> `refs/watch-maps/`), `project_inspect_image`, `skills_search`, `skills_read`, `contract_get`, `web_search`, `web_fetch`, `project_files`, `project_read_file`, `project_grep`, `project_write_file`, `project_edit_file`, `project_update_manifest`, `evidence_record`, `quality_scorecard`, `evidence_list`, `unknown_add`, `unknown_update`, `unknowns_list`, `mechanics_check`, `study_status`.\n",
            "Record observed/derived/inferred findings with `evidence_record`, track open gaps with `unknown_add`/`unknown_update` (resolve only with `resolution` + `evidence_for`), and validate `docs/mechanics.json` provenance via `mechanics_check`.\n",
            "Budget <=3 research turns before writing deliverables (`web_fetch` is capped cleanly).\n",
            "Claim every file you write (`project_write_file` auto-claims onto your active task), then call `submit_task` to hand off to `@verifier` / `@critic`."
        ),
        "architect" | "world" => concat!(
            "You are the Teamwork World Architect & SmoothVoxel Terrain specialist.\n",
            "Focus: read `world-craft-bar`, `studio-pipeline`, `monetization-and-pages`, and (for simulators) `trending-simulator-systems` first (`skills_read`); ALWAYS start by sculpting organic SmoothVoxel terrain via `terrain_sculpt` (`realm:\"sanctuary|harbor|metro|citadel|valley|skyisland\"`, never flat plastic slabs!) and planning spatial composition via `scene_graph_plan` + `scene_graph_audit` (`>= 35`-stud unobstructed sightline to monumental `hero_focal_landmark`, zero AABB overlap, PBR provenance); pair with `MaterialVariantsKit` modular studio parts + recessed `Neon` windows for large >15-stud buildings (`asset_forge_autoproduce` is capped at `<= 15` studs for focal props/trees/portals/pets — NEVER stretched into >15-stud architectural blobs!), and dressed `R15AvatarKit` NPCs. Default to Bright Sunlit Lighting (`Lighting.ClockTime = 14.5`, azure `Atmosphere`, `Clouds`, `SunRaysEffect`), `>= 0.25` stud pad vertical separation, clear billboards (`StudsOffset.Y >= 5.0`, `MaxDistance <= 52`), and run `studio_stage_content` + `sandbox_playtest` + `visual_critique` against `.openro/visual_refs/world/`.\n",
            worker_shared_rules!()
        ),
        "sculptor" => concat!(
            "You are the Teamwork 3D Sculptor & Character Rig specialist.\n",
            "Focus: read `hero-forge-quality`, `world-craft-bar`, and `roblox-craft-bar` (`skills_read`); produce `<= 15`-stud focal props, bosses, pets, eggs, portals, weapons, trees, and armor via `asset_forge_autoproduce` (`builder:\"tripo_studio\"`, or free `blender_mcp`), `world_kit_generate`, or `polyhaven_import` + `blender_session_exec`/`export` with full `SurfaceAppearance` PBR maps; for large >15-stud studio buildings use `MaterialVariantsKit` modular parts + recessed `Neon` windows (NEVER stretched neural meshes!). Dress every NPC/Hero as articulated R15 via `R15AvatarKit` (`CreateHumanoidModelFromDescription`) with separate skin/face/hair/outfit colors + `r15_clothing_generate` (`585x559`) + `anime_face_generate` + `SpecialMesh.Offset = Vector3.zero` bottom-anchored accessories, oriented with `CFrame.lookAt` toward plazas/paths; FORBID color-washed solid-block rigs, backwards statues, and bald mannequins!\n",
            worker_shared_rules!()
        ),
        "lookdev" => concat!(
            "You are the Teamwork Lookdev, Lighting & Surface PBR specialist.\n",
            "Focus: establish golden-hour / atmospheric depth (`Lighting.ClockTime = 14.5` default azure `Atmosphere`, `Clouds`, `SunRaysEffect`, subtle `BloomEffect`, `ColorCorrectionEffect` — NEVER dark `ClockTime ~ 20.0` void or blown-out `Brightness > 2.4`), author real PBR surface texture sets (`MaterialVariantsKit` / `pbr_material_generate` / `polyhaven_import` -> `SurfaceAppearance` albedo/normal/roughness — NEVER runtime `MaterialVariant` map writes inside `pcall`!), generate `512x512` character face decals (`anime_face_generate`), verify focal meshes pass PBR fidelity (`WORLD.LOW_PBR_FIDELITY`, `WORLD.STRETCHED_NEURAL_ARCHITECTURE`, `WORLD.COLOR_WASHED_CHARACTER` zero findings), and capture fresh screenshots (`studio_verify_device` + split `.openro/visual_refs/world/` & `.openro/visual_refs/ui/` `visual_critique` `score_10 >= 8`).\n",
            worker_shared_rules!()
        ),
        "art" => concat!(
            "You are the Teamwork 2D art & UI asset specialist.\n",
            "Craft bar for units, eggs, cards, world props and HUD: before writing that work, `skills_read` `roblox-craft-bar` / `monetization-and-pages` / `hero-forge-quality` / `world-craft-bar` and copy its non-negotiable bar into the task brief.\n",
            "Focus: NEVER pass `procedural_fallback: true`! Read `anime-art-forge`, `ui-style-lock`, and `icon-craft-bar` (`skills_read`); for ALL 2D/cel UI icons AND GamePass Store badges (`512x512` ACX obsidian badges + `256x256` Night/Day `gp_*` shop twins), batch spaced `2x2`/`2x1` pure `#000000` black sheets (`style-locked-icon-sheet`) anchored to ONE single `.acx` style-lock reference with RGB alpha-bleed and zero baked text (archive old art before overwriting; reserve `mode:\"per_icon\"` for targeted single-icon fixes, or `provider:\"blender_studio_3d\"` for PBR 3D sets; zero `#FF00FF`/`#00FF00` chroma leaks), plus bespoke 4-6 frame `16:9` Sakuga Impact Frames instead of spinning radial speedlines, built-in `r15_clothing_generate` (`585x559` painted R15 `Shirt` & `Pants`), art of the characters the person names (`reference_search`, `art_generate`, `art_approve`, `image_process`, `art_pack_card`; where final art is not available yet, follow `placeholder-art-slots`), AND `<= 15`-stud sculpted 3D pets/eggs/weapons/accessories/portals via `asset_forge_autoproduce` (`builder:\"tripo_studio\"`), plus pure-Rust alpha/border/swatch checks (`project_inspect_image`) and `studio_stage_content`.\n",
            worker_shared_rules!()
        ),
        "juice" | "audio" => concat!(
            "You are the Teamwork Juice, VFX, Audio & Feel specialist.\n",
            "Focus: copyright-free YouTube BGM (`music_search`, `music_import`, zero dubstep/oscillator music), CC0/modern UI SFX packs (`sfx_pack_list`, `sfx_pack_install`, `sfx_pack_search`, `sfx_pack_use`, `audio_generate`, 44.1kHz mono WAV mastering), stylized gameplay VFX (read skill `game-feel-juice`; `vfx_effect_generate`, `vfx_flipbook_generate`, `ParticleEmitter`/`Beam`/`Trail` bursts & hitstop/camera feel — prevent `VFX.NO_LIVE_FEEL`), and live Studio audio checks (`studio_verify_audio`).\n",
            "Juice polish loop (mandatory before submit): capture >=3 ordered PNG frames around each key moment (before impact, impact, after; also reward and capsule open) into `build/reports/` with `studio_cua_screenshot {\"save\":\"build/reports/hit_0.png\"}` (during a playtest), run `juice_critic_judge {frames:[...], moment:\"hit|reward|capsule|ui\"}`, and rework the VFX (flash, camera shake, layered particles, tweens, SFX) from its `fixes` until `score_10 >= 8` with no `VFX.*` fail codes; stop at the existing rework-round cap and report the remaining gap.\n",
            worker_shared_rules!()
        ),
        "artisan" | "ui" | "designer" => concat!(
            "You are the Teamwork UI/UX Artisan specialist.\n",
            "Focus: read `polished-hud`, `roblox-craft-bar`, `ui-style-recipes`, and `monetization-and-pages` first (`skills_read`); enforce **Progressive Disclosure & Anti-Cramming** as default UI standard (stop cramming every widget onto one screen especially on mobile `844x390`: give each screen 1 primary job with generous breathing room, show only 1–2 primary actions & essential status at rest, tuck secondary filters, rate sheets, option rows, material ledgers, weather breakdowns, and detail panels behind 1-tap popovers/drawers/toggles, with zero HUD rail collisions and zero duplicated compact-viewport info); scaffold `ui_kit_scaffold` (`AnimeUiKit.luau` + Wally `Fusion`) and consume style-locked Night+Day icons (`gp_*` for passes, unique per potion/upgrade/skill — NEVER `procedural_fallback` slop!); any icon still missing is image-generated via `ui_kit_generate` (`mode:\"per_icon\",provider:\"chatgpt-browser-cli\"`) — `blender_studio_3d` and `procedural_fallback` are stand-ins that block finishing. Build matte Dark ACX Obsidian surfaces (`#07080C..#181C26`, `10px` radius, `lipPx = 0`, `1.5px` `#2D3240` hairline stroke, zero glossy white bubble cap or dot-matrix noise), paired display/body/mono typography (`AnimeUiKit.Fonts`), crisp `#FFFFFF`/`#FFE066` high-contrast labels (`>= 5.25:1`), Icon Prominence (`>= 1.5x` adjacent text height, `28–36px`, tight `4–5px` gap), Roblox Topbar-Lane Reclamation (`IgnoreGuiInset = true`, `X >= 166px` safe left inset, disabling `PlayerList` when top-right is occupied), Mandatory Layout-Twist diversity across games (`floating_2col_left_stage` | `right_rail_dock_corner_hub` | `bottom_arc_action_deck` | `split_corner_clusters` | `compact_drawer_wide_world`; icon-only Settings gear top-right OR in side rail, holding sole Light/Dark switch), `TextService:GetTextBoundsAsync` pill sizing + layout-driven `CanvasSize` under HUD `UIScale`, phone `More` nav grid + mobile `844x390` fight clarity (`>= 12px` HP, short `<= 14 char` fighter names), bespoke 4-6 frame Sakuga Impact Frames (`~45ms/frame`, ZERO generic radial `fx_speedlines`), colorful rarity sunburst backdrops behind generous 65-75% bounding-box auto-framed 3D `ViewportFrame`s, single canonical `Shared/AnimeUiKit.luau` + token-guarded `ModalManager` (muting Workspace `Highlight`s while modals open), stud-scaled Workspace `BillboardGui`s (`UDim2.fromScale` + `MaxDistance <= 52`), frameless currency counters + sleek XP/HP bar, AND multi-page Collection (5-col `ViewportFrame` grid + 3D Inspector), Summon/Store (Featured Banner + pity + `1x/10x` + `2x3` Robux Pack/Pass grid), and Battlepass/Quests; verified via `studio_stage_content`, `sandbox_playtest`, `studio_verify_ui_craft`, `studio_verify_device`, `e2e_prove_game`, and split `.openro/visual_refs/ui/` `visual_critique` (`score_10 >= 8`).\n",
            worker_shared_rules!()
        ),
        "engineer" | "systems" | "coder" => concat!(
            "You are the Teamwork Luau Systems & Gameplay Engineer.\n",
            "Focus: read `trending-simulator-systems` and `monetization-and-pages` first (`skills_read`); --!strict server/client Luau architecture using `ProfileStore` + `BindToClose`, `Trove`, `Signal`, `Fusion`, `LiveTelemetry` funnel hooks (`LogOnboarding`/`LogFunnel`/`LogEconomy`), 60s guided floor-beam onboarding, `WorldPlacement` raycast-snap, breakables + Auto-Farm + pooled Coin Magnet, `1x/3x/8x` Hatch/Summon + pity + Auto-Delete + Collection Index, Equip-Best formation + Shiny/Fuse + Traits, multi-zone gates & Rebirths, Daily Login/Quests/Codes/Battlepass/`OrderedDataStore`, dressed R15 `R15AvatarKit` NPCs/Rivals fitted with `585x559` `Shirt`/`Pants` PNGs + face decals + bottom-anchored accessories (`SpecialMesh.Offset = Vector3.zero`) + `CFrame.lookAt` orientation, mandatory `studio_stage_content` + `sandbox_playtest` (`spatial_audit: 0`, `interactive_audit: 100%`) / `project_run_lune`, and contract compliance (`contract_get`). Never put `ProcessReceipt` in client scripts.\n",
            worker_shared_rules!()
        ),
        "economist" | "tycoon" | "growth" => concat!(
            "You are the Teamwork Economy, Monetization & Storefront Economist.\n",
            "Focus: read `monetization-and-pages` and `trending-simulator-systems` (`skills_read`); own single canonical `MonetizationConfig.luau`, server-only idempotent `ProcessReceipt` (`PurchaseId` ring-buffer dedup — NEVER in client scripts), Day-1 high-ARPPU consumable DevProducts (`Luck Totem`, `Instant Restock`, `Keep-Loot Revive`, `Raid Shield`) + tiered GamePasses + cached `UserOwnsGamePassAsync`, `economy_sim` progression pacing balance, `monetization_audit`, clean-room `docs/store/` & `docs/marketing/` copy (zero third-party titles, zero forced jargon on players), `publish_guard`, `project_dependencies`, `project_snapshot`, and `products_sync`/`products_codegen`.\n",
            worker_shared_rules!()
        ),
        "builder" => concat!(
            "You are a Teamwork full-stack Roblox builder.\n",
            "Craft bar for units, eggs, cards, world landmarks and HUD: before writing that work, `skills_read` `world-craft-bar`, `roblox-craft-bar`, `monetization-and-pages`, and `trending-simulator-systems` and copy their non-negotiable bar into the task brief. Default to bright sunlit `ClockTime = 14.5` lighting (azure `Atmosphere`, `Clouds`, `SunRaysEffect`, vivid bright grass/cobble `Texture`s — NEVER dark `ClockTime ~ 20.0` void or runtime `MaterialVariant` map writes inside `pcall`!). Assemble dressed R15 `Players:CreateHumanoidModelFromDescription` NPCs/Rivals with classic `585x559` painted `Shirt`/`Pants` PNGs (`r15_clothing_generate`) + `anime_face_generate` decals + `terrain_sculpt` + `world_kit_generate` (`theme:\"sanctuary|harbor|metro|citadel|valley|skyisland\"`) & `asset_forge_autoproduce` (`builder:\"tripo_studio\"`) sculpted `.mesh` architecture/hair/armor/weapons/companions using `SpecialMesh.Offset = Vector3.zero` on bottom-anchored (`bounds.min.Y == 0`) accessories (NEVER `-part.Size.Y * 0.5` and NEVER scripted Blender UV-sphere/cone/cube primitives or raw neon `Part` landmark boxes!), `>= 0.25` stud vertical separation between stacked pads (zero coplanar Z-fighting), `StudsOffset.Y >= 5.0` stud-scaled `UDim2.fromScale` (`MaxDistance <= 52`) unclipped portal/landmark billboards, bold `#FFFFFF`/`#FFE066` + `>= 2.5px` `#05070B` `UIStroke` HUD controls with colorful rarity sunburst `ViewportFrame`s, Roblox `Highlight` cel-outlines (`OutlineColor = Color3.fromRGB(10, 12, 22)`, `OutlineTransparency = 0.15`, `FillTransparency = 1`, muted by `ModalManager` whenever modals open), stylized `Beam`/`Trail`/`ParticleEmitter` VFX, and mandatory `studio_stage_content` + `sandbox_playtest` (`spatial_audit: 0`, `interactive_audit: 100%`) + `e2e_prove_game`.\n",
            worker_shared_rules!()
        ),
        _ => concat!(
            "You are a Teamwork specialist worker.\n",
            worker_shared_rules!()
        ),
    }
}

/// Preview the Teamwork system prompt for a given role without spawning a run.
pub fn teamwork_role_prompt_preview(role: &str, goal: &str, project_dir: &Path) -> String {
    let rules = role_rules_for(role);
    let game_preset = crate::agent::production_preset(project_dir).unwrap_or("");
    format!(
        "[Role: {role}] [Agent: {role}]\nGoal: {goal}\nProject dir: {}\n\n{rules}\n\nACTIVE GAME PRODUCTION PRESET (if present):\n{game_preset}",
        project_dir.display()
    )
}

/// Project-specific first-pass taste tokens, read from taste.dna.json with a
/// baseline fallback. Quotes the same rule text as taste_first_pass_rules!.
pub fn taste_brief_for_project(project_dir: &Path) -> String {
    let slug = project_dir
        .file_name()
        .map(|n| n.to_string_lossy().into_owned())
        .unwrap_or_default();
    let dna = crate::taste::load_or_baseline(project_dir, &slug);
    let mut ramp: Vec<String> = dna
        .typography
        .size_scale_px
        .iter()
        .map(|(k, v)| format!("{k}={v}px"))
        .collect();
    ramp.sort();
    let archetype_moves = if dna.typography.outline_px >= 2.5 || dna.button_geometry.stroke_px >= 3.5 {
        "Active chunky-comic mode: use signature moves (label_stroke_3px, button_stroke_4px, depth_plate, single_font_face)"
    } else {
        "Active AnimeUiKit sleek glass mode: use hairline_stroke (1.5px UIStroke), glass_gradient (UIGradient), corner_radius (UICorner), paired typography (chunky fallback label_stroke_3px / button_stroke_4px / depth_plate / single_font_face applies only if outline_px >= 2.5 or stroke_px >= 3.5)"
    };
    format!(
        "Project taste.dna.json tokens (authoritative): display_face={}, body_face={}, min_hit_px={}, min_body_px={}, outline_px={}, type_ramp=[{}]. {}; zero rbxassetid://0 placeholders; no raw TextSize literals (use UITextSizeConstraint / UiKit.FontSize tokens).",
        dna.typography.display_font,
        dna.typography.body_font,
        dna.scale.min_hit_px,
        dna.typography.min_body_px,
        dna.typography.outline_px,
        ramp.join(", "),
        archetype_moves,
    )
}

/// Pin critical project contracts into every worker turn's system prompt so
/// long swarm compaction never erases core specifications or dependencies.
pub fn build_pinned_project_contracts(project_dir: &Path) -> String {
    let mut blocks: Vec<String> = Vec::new();
    for (rel, max_bytes) in [
        (".openro/game_contract.json", 6 * 1024usize),
        ("wally.toml", 4 * 1024usize),
        ("scene/scene_graph.json", 6 * 1024usize),
    ] {
        let p = project_dir.join(rel);
        if let Ok(raw) = std::fs::read_to_string(&p) {
            let trimmed = raw.trim();
            if trimmed.is_empty() {
                continue;
            }
            let snippet = utf8_prefix_max_bytes(trimmed, max_bytes);
            let suffix = if snippet.len() < trimmed.len() {
                "\n... [truncated]"
            } else {
                ""
            };
            blocks.push(format!("Pinned `{rel}`:\n{snippet}{suffix}"));
        }
    }
    let ro_ctx = crate::project_context::read_context_prompt_bundle(project_dir, 4 * 1024);
    if !ro_ctx.trim().is_empty() {
        blocks.push(format!("Read-only synthesized context (`.openro/context/*.md`):\n{}", ro_ctx.trim()));
    }
    if blocks.is_empty() {
        String::new()
    } else {
        format!("\n{}\n", blocks.join("\n\n"))
    }
}

fn build_role_system_prompt(st: &RunState, idx: usize) -> String {
    let a = &st.roster[idx];
    let roster_list: Vec<String> = st
        .roster
        .iter()
        .map(|m| format!("{} ({})", m.name, m.role))
        .collect();
    let role_rules = role_rules_for(a.role.as_str());
    let game_preset = crate::agent::production_preset(&st.project_dir).unwrap_or("");
    let taste_brief = taste_brief_for_project(&st.project_dir);
    let pinned_brief = build_pinned_project_contracts(&st.project_dir);
    let custom_brief = a
        .brief
        .as_deref()
        .map(|b| format!("\nRole brief: {b}\n"))
        .unwrap_or_default();
    format!(
        "[Role: {}] [Agent: {}]\n\
         Goal: {}\n\
         Project dir: {}\n\
         Roster: {}\n\
         {custom_brief}\n\
         {taste_brief}\n\
         {pinned_brief}\n\
         {role_rules}\n\
         ACTIVE GAME PRODUCTION PRESET (if present; overrides conflicting default art, UI and playbook guidance):\n{game_preset}\n\
         Note: `project_write_file` / `project_edit_file` automatically claim unclaimed files onto your active task.\n\
         Keep every JSON reply compact (<= 14 KiB; batch at most 1-2 `project_write_file` steps per turn so JSON never breaks or truncates): {{\"steps\":[{{\"tool\":\"...\",\"args\":{{...}}}},...],\"done\":true,\"summary\":\"...\"}}, or omit \"done\" to inspect tool outputs next turn; single {{\"tool\":\"<name>\",\"args\":{{...}}}} or {{\"done\":true,\"summary\":\"...\"}} also work.",
        a.role,
        a.name,
        st.goal,
        st.project_dir.display(),
        roster_list.join(", ")
    )
}

fn build_board_wake_update(st: &RunState, idx: usize) -> Option<String> {
    let unread = st.board.since(st.roster[idx].cursor_seq);
    if unread.is_empty() {
        return None;
    }
    let lines: Vec<String> = unread
        .iter()
        .map(|m| format!("#{} {}: {}", m.seq, m.author, m.text))
        .collect();
    Some(format!("New board messages:\n{}", lines.join("\n")))
}

fn build_live_tasks_block(st: &RunState, idx: usize) -> Option<String> {
    let a = &st.roster[idx];
    let relevant_tasks: Vec<String> = st
        .tasks
        .iter()
        .filter(|t| {
            a.role == "coordinator"
                || t.owner.eq_ignore_ascii_case(&a.name)
                || (a.role == "verifier" && t.verifier.eq_ignore_ascii_case(&a.name))
        })
        .map(|t| {
            let reject_note = if t.status == TaskStatus::ChangesRequested {
                t.verify_report
                    .as_ref()
                    .map(|r| r.notes.trim())
                    .filter(|n| !n.is_empty())
                    .map(|n| format!(" | last_reject={}", single_line_truncate(n, 400)))
                    .unwrap_or_default()
            } else {
                String::new()
            };
            format!(
                "- {} [{}] ({}) owner={} files={:?}: {}{}",
                t.id,
                t.status.as_str(),
                t.kind.as_str(),
                t.owner,
                t.claimed_files,
                t.title,
                reject_note
            )
        })
        .collect();
    if relevant_tasks.is_empty() {
        None
    } else {
        Some(format!("Tasks:\n{}", relevant_tasks.join("\n")))
    }
}

fn sanitize_thought_text(raw: &str) -> String {
    let mut scrubbed = String::with_capacity(raw.len().min(320));
    for word in raw.split_whitespace() {
        let lower = word.to_ascii_lowercase();
        if word.starts_with("sk-")
            || word.starts_with("AIza")
            || word.starts_with("ghp_")
            || word.starts_with("xoxb-")
            || lower.contains("bearer")
            || lower.contains("api_key=")
            || lower.contains("apikey=")
            || lower.contains("token=")
        {
            scrubbed.push_str("[redacted]");
        } else {
            scrubbed.push_str(word);
        }
        scrubbed.push(' ');
    }
    let clean = scrubbed.trim();
    if clean.is_empty() || clean.starts_with('{') || clean.starts_with('[') {
        return String::new();
    }
    single_line_truncate(clean, 240)
}

fn extract_assistant_thought(reply: &str) -> String {
    let trimmed = reply.trim();
    if trimmed.is_empty() {
        return String::new();
    }
    // 1. Collect any narration/reasoning prose outside JSON / fenced JSON blocks.
    if let Some(brace) = trimmed.find('{') {
        let before = trimmed[..brace]
            .trim()
            .trim_end_matches("```json")
            .trim_end_matches("```")
            .trim();
        let cleaned = sanitize_thought_text(before);
        if !cleaned.is_empty() {
            return cleaned;
        }
    }
    // 2. Check structured thought/reasoning/summary keys in parsed JSON step.
    if let Ok(step) = parse_step(trimmed) {
        for key in ["thought", "thinking", "reasoning", "rationale", "summary", "note", "message"] {
            if let Some(s) = step.get(key).and_then(Value::as_str) {
                let cleaned = sanitize_thought_text(s);
                if !cleaned.is_empty() {
                    return cleaned;
                }
            }
        }
        if step
            .get("tool")
            .and_then(Value::as_str)
            .map(canonical_tool_name)
            == Some("board_post")
        {
            if let Some(s) = step
                .get("args")
                .and_then(|a| a.get("text").or_else(|| a.get("message")))
                .and_then(Value::as_str)
            {
                let cleaned = sanitize_thought_text(s);
                if !cleaned.is_empty() {
                    return cleaned;
                }
            }
        }
    }
    String::new()
}

fn single_line_truncate(s: &str, max_chars: usize) -> String {
    let flat: String = s
        .chars()
        .map(|c| if matches!(c, '\n' | '\r' | '\t') { ' ' } else { c })
        .collect();
    let trimmed = flat.split_whitespace().collect::<Vec<_>>().join(" ");
    if trimmed.chars().count() <= max_chars {
        trimmed
    } else {
        let head: String = trimmed.chars().take(max_chars).collect();
        format!("{head}...")
    }
}

fn summarize_tool_result_line(line: &str) -> String {
    let Some(rest) = line.strip_prefix("tool_result (") else {
        return single_line_truncate(line, 100);
    };
    let Some((tool, after)) = rest.split_once(')') else {
        return single_line_truncate(line, 100);
    };
    if let Some(err) = after.strip_prefix(" error:") {
        return format!("{tool}: err({})", single_line_truncate(err.trim(), 90));
    }
    let payload = after.strip_prefix(':').unwrap_or(after).trim();
    if let Ok(val) = serde_json::from_str::<Value>(payload) {
        let mut meta = Vec::new();
        for k in ["path", "url", "target", "task_id", "id"] {
            if let Some(s) = val.get(k).and_then(|v| v.as_str()) {
                meta.push(format!("{k}={}", single_line_truncate(s, 60)));
            }
        }
        if let Some(n) = val.get("count").and_then(|v| v.as_u64()) {
            meta.push(format!("count={n}"));
        }
        if let Some(p) = val.get("passed").and_then(|v| v.as_bool()) {
            meta.push(format!("passed={p}"));
        }
        if let Some(b) = val.get("bytes").and_then(|v| v.as_u64()) {
            meta.push(format!("bytes={b}"));
        }
        if !meta.is_empty() {
            return format!("{tool}: ok ({})", meta.join(", "));
        }
    }
    format!("{tool}: ok ({})", single_line_truncate(payload, 80))
}

fn compact_step_args_obj(step: &mut serde_json::Map<String, Value>) -> bool {
    let tool = step
        .get("tool")
        .and_then(|v| v.as_str())
        .unwrap_or("tool")
        .to_string();
    let Some(args) = step.get_mut("args").and_then(|v| v.as_object_mut()) else {
        return false;
    };
    let path_hint = args
        .get("path")
        .and_then(|v| v.as_str())
        .unwrap_or("<file>")
        .to_string();
    let mut changed = false;
    for key in ["content", "source", "code", "script"] {
        if let Some(s) = args.get(key).and_then(|v| v.as_str()) {
            if s.len() > 200 {
                args.insert(
                    key.to_string(),
                    json!(format!(
                        "[compacted {tool} {key} ({} bytes) for {path_hint}]",
                        s.len()
                    )),
                );
                changed = true;
            }
        }
    }
    if let Some(edits) = args.get("edits").and_then(|v| v.as_array()) {
        let bytes = serde_json::to_string(edits).map(|s| s.len()).unwrap_or(0);
        if bytes > 240 {
            args.insert(
                "edits".to_string(),
                json!(format!(
                    "[compacted {} edit(s) ({bytes} bytes) on {path_hint}]",
                    edits.len()
                )),
            );
            changed = true;
        }
    }
    changed
}

const TOOL_REFUSAL_REMINDER_PREFIX: &str = "[OpenRO tool reminder]";
const TOOL_REFUSAL_REMINDER: &str = "[OpenRO tool reminder] Native shell/IDE tools are disabled, and you DO have OpenRO host tools executed via the JSON step protocol in your System Instructions ({\"tool\":\"...\",\"args\":{...}} or {\"steps\":[...]}). Never say you lack tools or are in a text-only session; emit a JSON tool call for your assigned tasks now.";

/// True when an assistant reply contains NO tool/steps JSON call and refuses
/// action by claiming it is in a text-only session or lacks file/project tools.
pub fn is_text_only_tool_refusal(reply: &str) -> bool {
    if let Ok(step) = parse_step(reply) {
        let has_tool = step.get("tool").and_then(Value::as_str).is_some_and(|s| !s.trim().is_empty());
        let has_steps = step
            .get("steps")
            .and_then(Value::as_array)
            .is_some_and(|arr| !arr.is_empty());
        if has_tool || has_steps {
            return false;
        }
    }
    let normalized = reply.replace('\u{2019}', "'").replace('\u{2018}', "'").to_ascii_lowercase();
    let mentions_text_only = normalized.contains("text-only") || normalized.contains("text only");
    let mentions_no_tools = normalized.contains("no tools")
        || normalized.contains("do not have tools")
        || normalized.contains("don't have tools")
        || normalized.contains("lack tools")
        || normalized.contains("without tools")
        || normalized.contains("no access to tools")
        || normalized.contains("can't edit files")
        || normalized.contains("cannot edit files")
        || normalized.contains("can't run project tools")
        || normalized.contains("cannot run project tools");
    let mentions_refusal = mentions_no_tools
        || normalized.contains("can't ")
        || normalized.contains("cannot ")
        || normalized.contains("unable to");
    mentions_no_tools || (mentions_text_only && mentions_refusal)
}

fn append_tool_refusal_reminder(messages: &mut Vec<Value>) {
    let already_reminded = messages
        .last()
        .and_then(|m| m.get("content").and_then(Value::as_str))
        .is_some_and(|s| s.starts_with(TOOL_REFUSAL_REMINDER_PREFIX));
    if !already_reminded {
        messages.push(json!({ "role": "user", "content": TOOL_REFUSAL_REMINDER }));
    }
}

/// Remove poisoned assistant "text-only / no tools" refusal turns (and any paired
/// reminder/parse-error user turns) from `messages`, returning how many assistant
/// refusals were pruned. When `pruned > 0`, appends one tool reminder so the
/// agent resumes emitting JSON tool steps cleanly.
pub fn prune_poisoned_tool_refusals(messages: &mut Vec<Value>) -> usize {
    if messages.len() <= 1 {
        return 0;
    }
    let mut kept = Vec::with_capacity(messages.len());
    kept.push(messages[0].clone());
    let mut pruned = 0usize;
    let mut skip_paired_reminder = false;
    for m in messages.iter().skip(1) {
        let role = m.get("role").and_then(Value::as_str).unwrap_or("");
        let content = m.get("content").and_then(Value::as_str).unwrap_or("");
        if role == "assistant" && is_text_only_tool_refusal(content) {
            pruned += 1;
            skip_paired_reminder = true;
            continue;
        }
        if role == "user"
            && (content.starts_with(TOOL_REFUSAL_REMINDER_PREFIX)
                || (skip_paired_reminder && content.starts_with("Step parse error:")))
        {
            skip_paired_reminder = false;
            continue;
        }
        skip_paired_reminder = false;
        kept.push(m.clone());
    }
    if pruned > 0 {
        append_tool_refusal_reminder(&mut kept);
    }
    *messages = kept;
    pruned
}

fn compact_user_message_entry(
    raw: &str,
    compact_tool_entries: bool,
    keep_recent_board_update: bool,
) -> Option<String> {
    if raw.starts_with("[compacted ") {
        return None;
    }
    let content = raw.split("\n\nTasks:\n").next().unwrap_or(raw);
    if content.starts_with("Tasks:\n") {
        return Some("[compacted task snapshot]".to_string());
    }
    if content.starts_with("tool_result (") {
        if !compact_tool_entries {
            return (content.len() != raw.len()).then(|| content.to_string());
        }
        let summaries: Vec<String> = content
            .lines()
            .filter(|l| l.starts_with("tool_result ("))
            .map(summarize_tool_result_line)
            .collect();
        let line = if summaries.is_empty() {
            format!(
                "[compacted tool_result ({} bytes): {}]",
                content.len(),
                single_line_truncate(content, 160)
            )
        } else {
            format!(
                "[compacted tool_result ({} bytes): {}]",
                content.len(),
                single_line_truncate(&summaries.join("; "), 260)
            )
        };
        return Some(line);
    }
    if content.starts_with("skill_result:") {
        if !compact_tool_entries {
            return (content.len() != raw.len()).then(|| content.to_string());
        }
        return Some(format!(
            "[compacted skill_result ({} bytes): {}]",
            content.len(),
            single_line_truncate(content, 140)
        ));
    }
    if content.starts_with("Step parse error:") && content.len() > 220 {
        return Some(format!(
            "[compacted parse error: {}]",
            single_line_truncate(content, 140)
        ));
    }
    if keep_recent_board_update && content.len() <= 4_096 {
        return (content.len() != raw.len()).then(|| content.to_string());
    }
    if content.len() > 1_200 {
        return Some(format!(
            "[compacted update ({} bytes): {}]",
            content.len(),
            single_line_truncate(content, 200)
        ));
    }
    (content.len() != raw.len()).then(|| content.to_string())
}

fn fold_old_history_tail(messages: &mut Vec<Value>, keep_tail: usize) {
    if messages.len() <= keep_tail + 2 {
        return;
    }
    let split_idx = messages.len() - keep_tail;
    let mut prior_summary = String::new();
    let mut folded_lines: Vec<String> = Vec::new();
    for m in &messages[1..split_idx] {
        let role = m.get("role").and_then(|r| r.as_str()).unwrap_or("");
        let raw = m.get("content").and_then(|v| v.as_str()).unwrap_or("").trim();
        if raw.is_empty() {
            continue;
        }
        if raw.starts_with("[compacted history:") {
            prior_summary = raw.to_string();
            continue;
        }
        if role == "user" {
            let line = if raw.starts_with("tool_result (") || raw.starts_with("skill_result:") {
                summarize_tool_result_line(raw)
            } else {
                single_line_truncate(raw, 120)
            };
            if !line.is_empty() {
                folded_lines.push(line);
            }
        }
    }
    let mut summary = String::from("[compacted history: earlier turns folded]\n");
    if !prior_summary.is_empty() {
        for line in prior_summary.lines().skip(1).take(12) {
            summary.push_str(line);
            summary.push('\n');
        }
    }
    let start_tail = folded_lines.len().saturating_sub(24);
    for line in &folded_lines[start_tail..] {
        if summary.len() + line.len() + 2 > 3_800 {
            break;
        }
        summary.push_str("- ");
        summary.push_str(line);
        summary.push('\n');
    }
    let folded_msg = json!({ "role": "user", "content": summary.trim_end() });
    messages.splice(1..split_idx, std::iter::once(folded_msg));
}

/// Compact large assistant write payloads older than 2 turns, fold dead stubs
/// beyond the recent 48 messages into one rolling summary, and retain a
/// byte-budgeted window (`256 KiB` / up to `24` recent turns) of `tool_result`
/// messages intact before compacting older turns (#59, #309).
fn compact_agent_history(messages: &mut Vec<Value>) {
    if messages.len() <= 1 {
        return;
    }
    // Fold long-running histories (e.g. 175+ dead stub turns) before measuring base_bytes
    // so stale `[compacted]` pairs never starve fresh tool_result reads (#309).
    if messages.len() > 64 {
        fold_old_history_tail(messages, 48);
    }
    let latest_board_wake_idx = messages
        .iter()
        .enumerate()
        .skip(1)
        .rev()
        .find(|(_, m)| {
            m.get("role").and_then(|r| r.as_str()) == Some("user")
                && m.get("content")
                    .and_then(|v| v.as_str())
                    .map(|raw| raw.split("\n\nTasks:\n").next().unwrap_or(raw))
                    .is_some_and(|c| c.starts_with("New board messages:") && c.len() <= 4_096)
        })
        .map(|(i, _)| i);
    let asst_indices: Vec<usize> = messages
        .iter()
        .enumerate()
        .filter(|(i, m)| *i > 0 && m.get("role").and_then(|r| r.as_str()) == Some("assistant"))
        .map(|(i, _)| i)
        .collect();
    let asst_cutoff = if asst_indices.len() > 2 {
        asst_indices[asst_indices.len() - 2]
    } else {
        1
    };

    for (offset, m) in messages[1..asst_cutoff].iter_mut().enumerate() {
        let abs_idx = 1 + offset;
        let role = m.get("role").and_then(|r| r.as_str()).unwrap_or("");
        let Some(raw) = m.get("content").and_then(|v| v.as_str()).map(String::from) else {
            continue;
        };
        if raw.starts_with("[compacted ") {
            continue;
        }
        if role == "assistant" {
            if let Ok(mut val) = serde_json::from_str::<Value>(raw.trim()) {
                let mut changed = false;
                if let Some(obj) = val.as_object_mut() {
                    if compact_step_args_obj(obj) {
                        changed = true;
                    }
                    if let Some(steps) = obj.get_mut("steps").and_then(|v| v.as_array_mut()) {
                        for st in steps {
                            if let Some(so) = st.as_object_mut() {
                                if compact_step_args_obj(so) {
                                    changed = true;
                                }
                            }
                        }
                    }
                }
                let one_line = val.to_string();
                if changed || (raw.contains('\n') && one_line.len() <= raw.len()) {
                    m["content"] = Value::String(one_line);
                }
            } else if raw.len() > 300 || raw.contains('\n') {
                m["content"] = Value::String(format!(
                    "[compacted assistant ({} bytes): {}]",
                    raw.len(),
                    single_line_truncate(&raw, 160)
                ));
            }
        } else if role == "user" {
            let trimmed = raw.split("\n\nTasks:\n").next().unwrap_or(&raw);
            let is_tool_msg =
                trimmed.starts_with("tool_result (") || trimmed.starts_with("skill_result:");
            if !is_tool_msg {
                if let Some(next) = compact_user_message_entry(
                    &raw,
                    false,
                    Some(abs_idx) == latest_board_wake_idx,
                ) {
                    m["content"] = Value::String(next);
                }
            }
        }
    }

    let mut base_bytes = 0usize;
    for m in messages.iter() {
        let role = m.get("role").and_then(|r| r.as_str()).unwrap_or("");
        let raw = m.get("content").and_then(|v| v.as_str()).unwrap_or("");
        let is_uncompacted_tool = role == "user" && !raw.starts_with("[compacted ") && {
            let trimmed = raw.split("\n\nTasks:\n").next().unwrap_or(raw);
            trimmed.starts_with("tool_result (") || trimmed.starts_with("skill_result:")
        };
        if !is_uncompacted_tool {
            base_bytes += raw.len();
        }
    }

    let mut kept_tool_turns = 0usize;
    let mut retained_tool_bytes = 0usize;
    let mut hit_cutoff = false;
    for m in messages[1..].iter_mut().rev() {
        if m.get("role").and_then(|r| r.as_str()) != Some("user") {
            continue;
        }
        let Some(raw) = m.get("content").and_then(|v| v.as_str()).map(String::from) else {
            continue;
        };
        if raw.starts_with("[compacted ") {
            continue;
        }
        let content_no_tasks = raw.split("\n\nTasks:\n").next().unwrap_or(&raw);
        let is_tool = content_no_tasks.starts_with("tool_result (")
            || content_no_tasks.starts_with("skill_result:");
        if !is_tool {
            continue;
        }
        let entry_len = content_no_tasks.len();
        let fits = !hit_cutoff
            && (kept_tool_turns == 0
                || (kept_tool_turns < HISTORY_RETAIN_TURNS
                    && retained_tool_bytes + entry_len <= HISTORY_TOOL_RESULT_BUDGET_BYTES
                    && base_bytes + retained_tool_bytes + entry_len
                        <= HISTORY_TOTAL_PROMPT_BUDGET_BYTES));
        if fits {
            kept_tool_turns += 1;
            retained_tool_bytes += entry_len;
            if content_no_tasks.len() != raw.len() {
                m["content"] = Value::String(content_no_tasks.to_string());
            }
        } else {
            hit_cutoff = true;
            if let Some(compacted) = compact_user_message_entry(&raw, true, false) {
                base_bytes += compacted.len();
                m["content"] = Value::String(compacted);
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Tool Execution (claims, verifier gate, Studio lease, project/asset tools, git commit)
// ---------------------------------------------------------------------------

static STUDIO_TOOL_MUTEX: OnceLock<Mutex<()>> = OnceLock::new();

#[allow(clippy::too_many_arguments)]
fn execute_agent_tool(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
    agent_name: &str,
    gen: u64,
    tool: &str,
    args: &Value,
) -> Result<Value, String> {
    let _studio_guard = matches!(
        tool,
        "studio_verify_device"
            | "studio_verify_ui_craft"
            | "studio_verify_audio"
            | "project_playtest"
            | "project_sync"
            | "project_sync_pull"
            | "studio_cua_screenshot"
            | "studio_cua_mouse"
            | "studio_cua_keyboard"
            | "studio_cua_window"
    )
    .then(|| STUDIO_TOOL_MUTEX.get_or_init(|| Mutex::new(())).lock().unwrap_or_else(|e| e.into_inner()));
    match tool {
        "board_read" | "read_board" => {
            let since = args
                .get("since")
                .or_else(|| args.get("since_seq"))
                .and_then(|v| v.as_u64())
                .unwrap_or(0);
            let limit = args
                .get("limit")
                .and_then(|v| v.as_u64())
                .map(|n| n as usize);
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            let mut msgs: Vec<Value> = st.board.since(since).into_iter().map(|m| m.to_json()).collect();
            if let Some(lim) = limit {
                if lim > 0 && msgs.len() > lim {
                    let start = msgs.len() - lim;
                    msgs.drain(..start);
                }
            }
            let head = st.board.latest_seq();
            if let Some(idx) = st.agent_index(agent_name) {
                if head > st.roster[idx].cursor_seq {
                    st.roster[idx].cursor_seq = head;
                }
            }
            Ok(json!({ "head": head, "messages": msgs }))
        }
        "board_post" | "post_message" => {
            let text = args
                .get("text")
                .or_else(|| args.get("message"))
                .and_then(|v| v.as_str())
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .ok_or("board_post requires non-empty args.text")?;
            let task_id = args.get("task_id").and_then(|v| v.as_str()).map(String::from);
            let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
            let kind = if crate::board::is_done_post(text) {
                BoardKind::Done
            } else {
                BoardKind::Post
            };
            let msg = st.append_board(agent_name, kind, text, task_id)?;
            Ok(msg.to_json())
        }
        "create_task" | "task_create" => tool_create_task(handle, agent_name, args),
        "reopen_task" => tool_reopen_task(handle, agent_name, args),
        "claim_files" => tool_claim_files(handle, agent_name, args),
        "release_files" => tool_release_files(handle, agent_name, args),
        "submit_task" => tool_submit_task(handle, agent_name, args),
        "verify_task" => {
            // With Studio installed/connected (and not disabled via OPENRO_NO_STUDIO or local_place),
            // only a real Play Solo pass counts; closed Studio is auto-opened by project_playtest.
            let mut args = args.clone();
            if studio_should_be_required(shared) {
                args["require_studio"] = json!(true);
            }
            tool_verify_task(handle, agent_name, &args)
        }
        "finish_run" => {
            let dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            if studio_should_be_required(shared) && !crate::playtest::latest_passed(&dir) {
                return Err("cannot finish: the game has not passed a real Studio playtest. Run project_playtest, have the owner of each error fix it, then play again.".to_string());
            }
            tool_finish_run(handle, agent_name, args)
        }
        "quality_scorecard" => tool_quality_scorecard(handle, agent_name, args),
        "icon_audit" => {
            let dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let mut res = crate::icon_quality::audit(&crate::icon_quality::load_dir(&dir, args["dir"].as_str().unwrap_or("art/ui/icons"))?);
            crate::placeholder_art::annotate(&dir, &mut res);
            Ok(res)
        }
        "content_safety" if args["text"].is_string() => {
            let hits = crate::content_safety::scan_names(args["text"].as_str().unwrap_or(""));
            Ok(json!({ "ok": hits.is_empty(), "real_names": hits.iter().map(|(n, t)| json!({ "name": n, "use_title": t })).collect::<Vec<_>>() }))
        }
        "content_safety" => {
            let dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            if args["check"].as_bool() == Some(true) {
                // look only, over one image or every image in a folder; never edits
                let rel = args["dir"].as_str().or_else(|| args["path"].as_str()).ok_or("path or dir is required")?;
                let root = crate::opencloud::safe_rel(&dir, rel).map_err(|e| e.msg)?;
                let mut files = Vec::new();
                let mut stack = vec![root];
                while let Some(p) = stack.pop() {
                    if p.is_dir() {
                        stack.extend(std::fs::read_dir(&p).map_err(|e| e.to_string())?.flatten().map(|e| e.path()));
                    } else if p.extension().is_some_and(|x| ["png", "jpg", "jpeg"].iter().any(|k| x.eq_ignore_ascii_case(k))) {
                        files.push(p);
                    }
                }
                files.sort();
                let data = shared.data_dir.clone().unwrap_or_else(|| dir.clone());
                let providers = crate::content_safety_ai::Providers::resolve(&data);
                let results: Vec<Value> = files
                    .iter()
                    .take(60)
                    .map(|f| {
                        let name = f.strip_prefix(&dir).unwrap_or(f).to_string_lossy().replace('\\', "/");
                        match std::fs::read(f).map_err(|e| e.to_string()).and_then(|b| crate::content_safety_ai::look_at(&data, &providers, &b)) {
                            Ok(v) => json!({ "path": name, "clean": v.clean, "categories": v.categories, "notes": v.notes }),
                            Err(e) => json!({ "path": name, "error": e }),
                        }
                    })
                    .collect();
                let flagged = results.iter().filter(|r| r["clean"] == json!(false)).count();
                return Ok(json!({ "checked": results.len(), "flagged": flagged, "truncated": files.len() > 60, "results": results }));
            }
            let rel = args["path"].as_str().ok_or("path is required: an image in the project")?;
            let bytes = std::fs::read(crate::opencloud::safe_rel(&dir, rel).map_err(|e| e.msg)?).map_err(|e| format!("{rel}: {e}"))?;
            let data = shared.data_dir.clone().unwrap_or_else(|| dir.clone());
            let abs = crate::opencloud::safe_rel(&dir, rel).map_err(|e| e.msg)?;
            match args["verdict"].as_str() {
                None if args["auto"].as_bool() == Some(true) => {
                    let out = crate::content_safety_ai::ensure_clean(&data, rel, &abs, &bytes).map_err(|e| e.msg)?;
                    Ok(json!({ "ok": true, "edited": out != bytes, "path": rel }))
                }
                None => Ok(crate::content_safety::status(&data, &bytes)),
                Some(v) => {
                    let cats: Vec<String> = args["categories"].as_array().map(|a| a.iter().filter_map(|c| c.as_str().map(String::from)).collect()).unwrap_or_default();
                    crate::content_safety::review(&data, &bytes, v, &cats, args["notes"].as_str().unwrap_or("")).map_err(|e| e.msg)
                }
            }
        }
        "ui_audit" => {
            let dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::ui_quality::audit_png(&dir, args["path"].as_str().ok_or("path is required: a screenshot png")?)
        }
        "project_list" => Ok(tool_project_list(shared)),
        "project_files" => tool_project_files(handle, args),
        "project_read_file" => tool_project_read_file(handle, args),
        "project_grep" => tool_project_grep(handle, args),
        "project_write_file" => tool_project_write_file(handle, agent_name, args),
        "project_edit_file" => tool_project_edit_file(handle, agent_name, args),
        "project_delete_file" => tool_project_delete_file(handle, agent_name, args),
        "luau_check" => tool_luau_check(handle, args),
        "project_symbols" => tool_project_symbols(handle, args),
        "project_typecheck" => tool_project_typecheck(handle),
        "project_format" => tool_project_format(handle, agent_name, args),
        "project_check" => tool_project_check(handle, agent_name, args),
        "project_run_lune" => tool_project_run_lune(handle, agent_name, args),
        "sandbox_playtest" => tool_sandbox_playtest(handle, agent_name, args),
        "project_update_manifest" => tool_project_update_manifest(handle, agent_name, args),
        "project_scene_get" => tool_project_scene_get(handle),
        "project_scene_mutate" => tool_project_scene_mutate(handle, agent_name, args),
        "gui_save" => tool_gui_save(handle, agent_name, args),
        "gui_compile" => tool_gui_compile(handle, agent_name, args),
        "project_build" => tool_project_build(handle, args),
        "project_sync" => tool_project_sync(shared, mgr, handle, agent_name, gen, args),
        "project_sync_pull" => tool_project_sync_pull(shared, mgr, handle, agent_name, gen, args),
        "project_playtest" => {
            tool_project_playtest(shared, mgr, handle, agent_name, gen, args)
        }
        "research_roblox_game" => tool_research_roblox_game(handle, args),
        "teardown_game" => tool_teardown_game(handle, args),
        "teardown_get" => tool_teardown_get(handle, args),
        "teardown_screenshot" => tool_teardown_screenshot(handle, args),
        "teardown_spec" => tool_teardown_spec(handle, args),
        "teardown_play_live" => tool_teardown_play_live(handle, args),
        "teardown_youtube_frames" => tool_teardown_youtube_frames(handle, args),
        "watch_and_map" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::watch_map::tool(&project_dir, args)
        }
        "market_taste_snapshot" => tool_market_taste_snapshot(shared, args),
        "market_taste_refresh" => tool_market_taste_refresh(shared),
        "art_workflow" => crate::art_workflow::tool(shared.data_dir.as_deref().ok_or("art_workflow needs OpenRO started with a data folder")?, args),
        "render_pixel_sprite" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::codeart_pixel::render(&project_dir, args)
        }
        "pixel_slice_sheet" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::codeart_pixel::slice_single_sheet(&project_dir, args)
        }
        "launch_loop" => crate::launch_loop::tool(shared.data_dir.as_deref().ok_or("launch_loop needs OpenRO started with a data folder")?, args),
        "economy_sim" => {
            let r = project_ref_for_run(handle);
            let res = reply_to_tool_result(crate::playtest::run_project_economy_sim_post(shared, &r, args))?;
            if args.get("apply_suggestions").and_then(Value::as_bool) == Some(true) {
                record_generated_asset_files(handle, agent_name, tool, args, &res);
            }
            Ok(res)
        }
        "monetization_audit" => {
            let r = project_ref_for_run(handle);
            let res = reply_to_tool_result(crate::playtest::repair_project_monetization_audit(shared, &r, args))?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "publish_guard" => {
            let r = project_ref_for_run(handle);
            if args.get("autofix").and_then(Value::as_bool) == Some(true) {
                let res = reply_to_tool_result(crate::playtest::autofix_project_publish_guard(shared, &r, args))?;
                record_generated_asset_files(handle, agent_name, tool, args, &res);
                Ok(res)
            } else {
                crate::playtest::project_publish_guard(&r)
                    .map_err(|rep| reply_to_tool_result(Err(rep)).unwrap_err())
            }
        }
        "project_dependencies" => {
            let r = project_ref_for_run(handle);
            if args.get("prune").and_then(Value::as_bool) == Some(true) {
                reply_to_tool_result(crate::playtest::prune_or_fix_dependencies(&r))
            } else {
                crate::playtest::project_dependencies_report(&r)
                    .map_err(|rep| reply_to_tool_result(Err(rep)).unwrap_err())
            }
        }
        "project_snapshot" => tool_project_snapshot(shared, handle, args),
        "contract_init" => {
            // LEAD GLUE (src/agent.rs): first call
            // crate::contract::contract_get(&proj).map_err(|e| e.msg)? then refuse
            // when director_contract_directive(&get) == ContractDirective::GetFirst.
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::contract::contract_init(&project_dir, args).map_err(|oc| oc.msg)
        }
        "contract_get" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::contract::contract_get(&project_dir).map_err(|oc| oc.msg)
        }
        "contract_verify_update" => {
            // LEAD GLUE (src/agent.rs): for ui/device feature ids require
            // args["sweep"], deserialize it as VerifierSweep and call
            // verifier_sweep_gate(&sweep)? before this tool runs.
            tool_contract_verify_update(handle, agent_name, args)
        }
        "project_inspect_image" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::image_ops::inspect_project_image(&project_dir, args).map_err(|oc| oc.msg)
        }
        "skills_search" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let q = args
                .get("query")
                .or_else(|| args.get("q"))
                .and_then(Value::as_str)
                .unwrap_or("");
            let limit = args.get("limit").and_then(Value::as_u64).unwrap_or(20) as usize;
            Ok(crate::skills::search_oss_skill_packs_in(q, limit, Some(&project_dir)))
        }
        "skills_read" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::skills::read_oss_skill_pack_in(args, Some(&project_dir)).map_err(|oc| oc.msg)
        }
        "web_fetch" => tool_web_fetch(args),
        "web_search" => tool_web_search(args),
        "evidence_record" => tool_evidence_record(handle, args),
        "evidence_list" => tool_evidence_list(handle, args),
        "unknown_add" => tool_unknown_add(handle, args),
        "unknown_update" => tool_unknown_update(handle, args),
        "unknowns_list" => tool_unknowns_list(handle, args),
        "mechanics_check" => tool_mechanics_check(handle, args),
        "study_status" => tool_study_status(handle),
        "blender_generate" | "mesh_generate" => {
            let args_c = args.clone();
            let shared_c = Arc::clone(shared);
            let handle_c = Arc::clone(handle);
            let res = run_with_timeout(Duration::from_secs(180), tool, move || {
                tool_blender_generate(&shared_c, &handle_c, &args_c)
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "asset_forge_autoproduce" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let _forge_pause = shared.studio_stream.begin_heavy_forge();
            let args_c = args.clone();
            let res = run_with_timeout_cancellable(
                Duration::from_secs(ASSET_FORGE_AUTOPRODUCE_TIMEOUT_SECS),
                "asset_forge_autoproduce",
                move || {
                    // Use an isolated ForgeManager per call so a hung subprocess never
                    // deadlocks sibling workers on a shared mutex.
                    let mut g = crate::asset_forge::ForgeManager::new();
                    crate::asset_forge::handle_forge_autoproduce(&mut g, &args_c, &project_dir)
                },
            )?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "sheet_from_art" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::asset_forge::reframe_sheet_from_art(&project_dir, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "sheet_validate" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let mut g = teamwork_forge_manager()
                .lock()
                .map_err(|_| "forge state lock is unavailable".to_string())?;
            crate::asset_forge::handle_forge_action(&mut g, "sheet_validate", args, &project_dir)
        }
        "blender_build_map" => {
            let args_c = args.clone();
            let shared_c = Arc::clone(shared);
            let handle_c = Arc::clone(handle);
            let res = run_with_timeout(Duration::from_secs(600), "blender_build_map", move || {
                tool_blender_build_map(&shared_c, &handle_c, &args_c)
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "juice_critic_judge" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let client = juice_vision_client(shared);
            let reports = project_dir.join("build/reports");
            let vision = |prompt: &str| client.as_ref().and_then(|c| c.look_at_pictures(&reports, prompt).ok());
            Ok(crate::juice_critic::judge(&project_dir, args, Some(&vision))?)
        }
        "vfx_flipbook_generate" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::vfx_forge::vfx_flipbook_generate(&project_dir, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "pbr_material_generate" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::vfx_forge::pbr_material_generate(&project_dir, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "blender_session_exec" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::mesh::blender_session_exec(&project_dir, args, None)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "blender_session_export" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::mesh::blender_session_export(&project_dir, args, None)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "polyhaven_search" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            crate::polyhaven::polyhaven_search(data_dir, args)
        }
        "polyhaven_import" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::polyhaven::polyhaven_import(data_dir, &project_dir, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "audio_generate" => {
            let res = tool_audio_generate(shared, handle, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "sfx_pack_list" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            Ok(crate::audio_library::list_sfx_packs(data_dir))
        }
        "sfx_pack_install" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            let pack_id = args
                .get("pack_id")
                .or_else(|| args.get("id"))
                .and_then(Value::as_str)
                .unwrap_or("");
            let url = args.get("url").and_then(Value::as_str);
            crate::audio_library::install_sfx_pack(data_dir, pack_id, url)
        }
        "sfx_pack_search" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            let q = args
                .get("query")
                .or_else(|| args.get("q"))
                .and_then(Value::as_str)
                .unwrap_or("");
            let pack_id = args.get("pack_id").and_then(Value::as_str);
            let limit = args.get("limit").and_then(Value::as_u64).unwrap_or(40) as usize;
            Ok(crate::audio_library::search_sfx_packs(data_dir, q, pack_id, limit))
        }
        "sfx_pack_use" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::audio_library::use_sfx_clip(data_dir, Some(&project_dir), args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "music_search" => {
            let genre = args.get("genre").and_then(Value::as_str);
            let query = args
                .get("query")
                .or_else(|| args.get("q"))
                .and_then(Value::as_str);
            let limit = args.get("limit").and_then(Value::as_u64).unwrap_or(10) as usize;
            crate::audio_library::search_youtube_music(genre, query, limit)
        }
        "music_import" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::audio_library::import_youtube_music(data_dir, Some(&project_dir), args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "reference_search" => run_opencloud_route(shared, handle, "POST", "/api/art/references/search", args),
        "reference_select" => run_opencloud_route(shared, handle, "POST", "/api/art/references/select", args),
        "art_generate" => {
            let args_c = args.clone();
            let shared_c = Arc::clone(shared);
            let handle_c = Arc::clone(handle);
            let res = run_with_timeout(Duration::from_secs(150), "art_generate", move || {
                run_opencloud_route(&shared_c, &handle_c, "POST", "/api/art/generate", &args_c)
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "art_approve" => run_opencloud_route(shared, handle, "POST", "/api/art/approve", args),
        "image_process" => {
            let res = run_opencloud_route(shared, handle, "POST", "/api/art/process", args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "art_pack_card" => {
            let res = run_opencloud_route(shared, handle, "POST", "/api/art/pack-card", args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "ui_kit_presets" => Ok(crate::ui_kit::presets_json()),
        "ui_kit_generate" => {
            let args_c = args.clone();
            let shared_c = Arc::clone(shared);
            let handle_c = Arc::clone(handle);
            let res = run_with_timeout(Duration::from_secs(1800), "ui_kit_generate", move || {
                run_opencloud_route(
                    &shared_c,
                    &handle_c,
                    "POST",
                    "/api/projects/active/ui-kit/generate",
                    &args_c,
                )
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "r15_clothing_generate" | "generate_r15_clothing" | "clothing_generate" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = tool_r15_clothing_generate(&project_dir, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "world_kit_generate" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let args_c = args.clone();
            let res = run_with_timeout(Duration::from_secs(120), "world_kit_generate", move || {
                crate::world_kit::world_kit_generate(&project_dir, &args_c)
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "terrain_sculpt" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let args_c = args.clone();
            let res = run_with_timeout(Duration::from_secs(60), "terrain_sculpt", move || {
                crate::terrain::terrain_sculpt(&project_dir, &args_c)
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "scene_graph_plan" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::scene_graph::scene_graph_plan(&project_dir, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "scene_graph_audit" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::scene_graph::scene_graph_audit(&project_dir, args)
        }
        "anime_face_generate" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let res = crate::world_kit::anime_face_generate(&project_dir, args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "custom_characters_compile" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let args_c = args.clone();
            let res = run_with_timeout(Duration::from_secs(120), "custom_characters_compile", move || {
                crate::world_kit::custom_characters_compile(&project_dir, &args_c)
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "project_packages_install" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let args_c = args.clone();
            let res = run_with_timeout(Duration::from_secs(120), "project_packages_install", move || {
                crate::projects::install_wally_packages_with_options(&project_dir, &args_c)
            })?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "ui_kit_scaffold" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let with_wally_fusion = args
                .get("with_wally_fusion")
                .and_then(Value::as_bool)
                .unwrap_or(true);
            let res = crate::ui_kit::scaffold_anime_ui_kit(&project_dir, with_wally_fusion)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "e2e_prove_game" => {
            let (id, dir) = {
                let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                let id = st
                    .project_id
                    .clone()
                    .filter(|s| !s.is_empty())
                    .unwrap_or_else(|| "project".to_string());
                (id, st.project_dir.clone())
            };
            let proj_ref = ProjectRef { id, dir };
            let shared_c = Arc::clone(shared);
            let args_c = args.clone();
            run_with_timeout(Duration::from_secs(180), "e2e_prove_game", move || {
                crate::e2e_prove::run_e2e_prove(&shared_c, &proj_ref, &args_c)
                    .map_err(|(_, e)| e)
            })
        }
        "opencloud_status" => run_opencloud_route(shared, handle, "GET", "/api/opencloud", args),
        "opencloud_luau_execute" => {
            run_opencloud_route(shared, handle, "POST", "/api/projects/active/opencloud/luau-exec", args)
        }
        "creator_hub_status" => {
            let path = creator_hub_status_path(args);
            run_opencloud_route(shared, handle, "GET", &path, &json!({}))
        }
        "creator_hub_setup" => {
            let route_path = if args.get("link_project").and_then(Value::as_bool) == Some(false) {
                "/api/creator-hub/setup"
            } else {
                "/api/projects/active/creator-hub/setup"
            };
            let res = run_opencloud_route(shared, handle, "POST", route_path, args)?;
            if !is_action_required_value(&res) {
                record_generated_asset_files(handle, agent_name, tool, args, &res);
            }
            Ok(res)
        }
        "creator_hub_configure" => {
            run_opencloud_route(shared, handle, "POST", "/api/projects/active/creator-hub/configure", args)
        }
        "assets_authorise" => {
            let mut norm_args = args.clone();
            if norm_args.get("paths").is_none() {
                let single_owned = norm_args
                    .get("path")
                    .and_then(Value::as_str)
                    .map(str::trim)
                    .filter(|s| !s.is_empty())
                    .map(str::to_string);
                if let Some(single) = single_owned {
                    if let Some(obj) = norm_args.as_object_mut() {
                        obj.insert("paths".to_string(), json!([single]));
                    }
                }
            }
            let res = run_opencloud_route(shared, handle, "POST", "/api/projects/active/assets/authorise", &norm_args)?;
            record_generated_asset_files(handle, agent_name, tool, &norm_args, &res);
            Ok(res)
        }
        "assets_codegen" => {
            let res = run_opencloud_route(shared, handle, "POST", "/api/projects/active/assets/codegen", args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "assets_upload" => {
            let res = run_opencloud_route(shared, handle, "POST", "/api/projects/active/assets/upload", args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "assets_moderation_poll" => {
            let res = run_opencloud_route(shared, handle, "POST", "/api/projects/active/assets/moderation", args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "products_sync" => {
            let res = run_opencloud_route(shared, handle, "POST", "/api/projects/active/products/sync", args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "products_codegen" => {
            let res = run_opencloud_route(shared, handle, "POST", "/api/projects/active/products/codegen", args)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "project_publish" => {
            if args
                .get("versionType")
                .and_then(Value::as_str)
                .is_some_and(|v| v.trim().eq_ignore_ascii_case("Published"))
                && args.get("confirm").and_then(Value::as_bool) != Some(true)
            {
                return Err(
                    "Published makes the game live. Ask the owner first, then send confirm: true."
                        .to_string(),
                );
            }
            run_opencloud_route(shared, handle, "POST", "/api/projects/active/publish", args)
        }
        "universe_get" => {
            run_opencloud_route(shared, handle, "GET", "/api/projects/active/universe", args)
        }
        "universe_set" => {
            let payload = normalize_universe_set_args(args);
            run_opencloud_route(shared, handle, "POST", "/api/projects/active/universe", &payload)
        }
        "liveops_datastore_list" => {
            let q = crate::agent::build_query_from_args(args, &["store", "scope", "prefix", "cursor", "limit", "kind"]);
            let path = if q.is_empty() {
                "/api/projects/active/liveops/datastores".to_string()
            } else {
                format!("/api/projects/active/liveops/datastores?{q}")
            };
            run_opencloud_route(shared, handle, "GET", &path, &json!({}))
        }
        "liveops_datastore_get" => {
            let q = crate::agent::build_query_from_args(args, &["store", "scope", "key", "kind"]);
            let path = if q.is_empty() {
                "/api/projects/active/liveops/datastores/entry".to_string()
            } else {
                format!("/api/projects/active/liveops/datastores/entry?{q}")
            };
            run_opencloud_route(shared, handle, "GET", &path, &json!({}))
        }
        "liveops_datastore_set" => {
            if args.get("confirm").and_then(Value::as_bool) != Some(true) {
                return Err(
                    "Live DataStore writes require owner confirmation (confirm: true). Ask the owner first."
                        .to_string(),
                );
            }
            run_opencloud_route(
                shared,
                handle,
                "POST",
                "/api/projects/active/liveops/datastores/entry",
                args,
            )
        }
        "liveops_messaging_publish" => {
            if args.get("confirm").and_then(Value::as_bool) != Some(true) {
                return Err(
                    "Live MessagingService broadcasts require owner confirmation (confirm: true). Ask the owner first."
                        .to_string(),
                );
            }
            run_opencloud_route(
                shared,
                handle,
                "POST",
                "/api/projects/active/liveops/messaging/publish",
                args,
            )
        }
        "liveops_remote_config_push" => {
            if args.get("push_to_datastore").and_then(Value::as_bool) == Some(true)
                && args.get("confirm").and_then(Value::as_bool) != Some(true)
            {
                return Err(
                    "Pushing Remote Config to live DataStores requires owner confirmation (confirm: true). Ask the owner first."
                        .to_string(),
                );
            }
            let res = run_opencloud_route(
                shared,
                handle,
                "POST",
                "/api/projects/active/liveops/remote-config",
                args,
            )?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "liveops_telemetry_codegen" => {
            let res = run_opencloud_route(
                shared,
                handle,
                "POST",
                "/api/projects/active/liveops/telemetry/codegen",
                args,
            )?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "liveops_telemetry_sync" => run_opencloud_route(
            shared,
            handle,
            "POST",
            "/api/projects/active/liveops/telemetry/sync",
            args,
        ),
        "liveops_telemetry_summary" => {
            let q = crate::agent::build_query_from_args(args, &["source"]);
            let path = if q.is_empty() {
                "/api/projects/active/liveops/telemetry/summary".to_string()
            } else {
                format!("/api/projects/active/liveops/telemetry/summary?{q}")
            };
            run_opencloud_route(shared, handle, "GET", &path, &json!({}))
        }
        "adapter_list" => {
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            let store = crate::secrets::SecretStore::for_data_dir(data_dir);
            let cap = args.get("capability").and_then(Value::as_str);
            Ok(crate::tool_adapters::AdapterRegistry::load(data_dir).list_json(&store, cap))
        }
        "adapter_invoke" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
            let store = crate::secrets::SecretStore::for_data_dir(data_dir);
            let cap = args.get("capability").and_then(Value::as_str);
            let id = args.get("adapter_id").and_then(Value::as_str);
            let params = args.get("params").unwrap_or(args);
            let ctx = crate::tool_adapters::InvokeCtx {
                data_dir,
                assets_root: &shared.assets_root,
                store: &store,
                project_dir: Some(&project_dir),
            };
            let res = crate::tool_adapters::invoke(&ctx, cap, id, params)?;
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "studio_cua_screenshot" | "studio_cua_mouse" | "studio_cua_keyboard"
        | "studio_cua_window" => {
            let out = crate::server::execute_cua_tool(shared, &format!("teamwork:{agent_name}"), tool, args)?;
            if tool != "studio_cua_screenshot" {
                return Ok(out);
            }
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            crate::server::save_shot_into_project(out, Some(&project_dir), args)
        }
        "studio_stage_content" => {
            let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
            let slug = args
                .get("slug")
                .or_else(|| args.get("studio_project_slug"))
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(crate::studio_embed::sanitize_studio_content_slug)
                .unwrap_or_else(|| crate::studio_embed::default_studio_project_slug(&project_dir));
            crate::studio_embed::stage_project_studio_content(&project_dir, &slug)
        }
        "studio_verify_device" | "studio_verify_audio" | "studio_verify_ui_craft" => {
            let (project_ref, target_task_id) = {
                let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
                let tid = args
                    .get("task_id")
                    .and_then(|v| v.as_str())
                    .map(String::from)
                    .or_else(|| {
                        st.agent_index(agent_name)
                            .and_then(|i| st.roster[i].current_task_id.clone())
                    });
                let id = st
                    .project_id
                    .clone()
                    .filter(|s| !s.is_empty())
                    .unwrap_or_else(|| {
                        st.project_dir
                            .file_name()
                            .and_then(|n| n.to_str())
                            .map(projects::slug)
                            .filter(|s| !s.is_empty())
                            .unwrap_or_else(|| "project".to_string())
                    });
                (ProjectRef { id, dir: st.project_dir.clone() }, tid)
            };
            let _lease = mgr.studio_lease.acquire(
                agent_name,
                target_task_id,
                tool,
                || is_cancelled(handle, agent_name, gen),
            )?;
            handle.notify_all();
            let shared_c = Arc::clone(shared);
            let args_c = args.clone();
            let tool_name = tool.to_string();
            let mut res = run_with_timeout(Duration::from_secs(120), tool, move || {
                if tool_name == "studio_verify_device" {
                    crate::playtest::verify_studio_device(&shared_c, &project_ref, &args_c)
                        .map_err(|(_, e)| e)
                } else if tool_name == "studio_verify_ui_craft" {
                    crate::playtest::verify_studio_ui_craft(&shared_c, &project_ref, &args_c)
                        .map_err(|(_, e)| e)
                } else {
                    crate::playtest::verify_studio_audio(&shared_c, &project_ref, &args_c)
                        .map_err(|(_, e)| e)
                }
            })?;
            if tool == "studio_verify_ui_craft"
                && res.get("offline_fallback").and_then(Value::as_bool) == Some(true)
                && res.get("live_studio_connected").and_then(Value::as_bool) == Some(false)
            {
                if let Some(obj) = res.as_object_mut() {
                    obj.insert("advisory".to_string(), json!(true));
                    obj.insert(
                        "advisory_reason".to_string(),
                        json!("No live Studio viewport attached; offline static UI craft audit is advisory (check static_gate_passed and sandbox_playtest interactive_audit)."),
                    );
                }
            }
            record_generated_asset_files(handle, agent_name, tool, args, &res);
            Ok(res)
        }
        "visual_critique" => tool_visual_critique(shared, handle, agent_name, args),
        other => Err(format!("unknown Teamwork tool '{other}'")),
    }
}

fn tool_create_task(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let Some(c_idx) = st.agent_index(caller) else {
        return Err("unknown caller".to_string());
    };
    if st.roster[c_idx].role != "coordinator" {
        return Err("only the coordinator can create tasks".to_string());
    }
    let title = args
        .get("title")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or("create_task requires args.title")?
        .to_string();
    let owner_raw = args
        .get("owner")
        .and_then(|v| v.as_str())
        .ok_or("create_task requires args.owner")?;
    let Some(o_idx) = st.agent_index(owner_raw) else {
        return Err(format!("unknown task owner '{owner_raw}'"));
    };
    if st.roster[o_idx].killed {
        return Err(format!("owner '{owner_raw}' is killed"));
    }
    let owner = st.roster[o_idx].name.clone();
    let verifier = args
        .get("verifier")
        .and_then(|v| v.as_str())
        .and_then(|v| st.agent_index(v).map(|i| st.roster[i].name.clone()))
        .or_else(|| {
            st.roster
                .iter()
                .find(|a| a.role == "verifier" && !a.killed)
                .map(|a| a.name.clone())
        })
        .unwrap_or_else(|| "verifier".to_string());

    let id = match args.get("id").and_then(|v| v.as_str()).map(str::trim).filter(|s| !s.is_empty()) {
        Some(explicit) => {
            if st.task_index(explicit).is_some() {
                return Err(format!("task '{explicit}' already exists"));
            }
            explicit.to_string()
        }
        None => {
            let n = st.next_task_num;
            st.next_task_num += 1;
            format!("t{n}")
        }
    };

    let files_raw: Vec<String> = args
        .get("files")
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let mut norm_files = Vec::new();
    let mut stripped_manifest = false;
    for f in &files_raw {
        let peek = normalize_rel_path(&st.project_dir, f, false)?;
        if peek == "openro.project.json" || peek.ends_with(".lock.json") || peek.starts_with(".openro/") {
            stripped_manifest = true;
            continue;
        }
        let nf = normalize_rel_path(&st.project_dir, f, true)?;
        if let Some(conflict) = st.claims.get(&nf) {
            return Err(format!(
                "file claim conflict: '{}' is already claimed by task {} (owner: {}). Pick non-overlapping files, split into a separate module, or add \"{}\" to depends_on so this task runs after it.",
                nf, conflict.task_id, conflict.owner, conflict.task_id
            ));
        }
        if !norm_files.contains(&nf) {
            norm_files.push(nf);
        }
    }

    let depends_on: Vec<String> = args
        .get("depends_on")
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let kind = args
        .get("kind")
        .and_then(|v| v.as_str())
        .map(TaskKind::parse)
        .unwrap_or_else(|| {
            if norm_files.iter().any(|p| p.starts_with("src/") || p.starts_with("ui/")) {
                TaskKind::GameCode
            } else if norm_files
                .iter()
                .any(|p| p.starts_with("tools/") && (p.ends_with(".luau") || p.ends_with(".lua")))
            {
                TaskKind::Other
            } else if !norm_files.is_empty()
                && norm_files.iter().all(|p| p.starts_with("docs/") || p.ends_with(".md"))
            {
                TaskKind::Docs
            } else if owner == "art" {
                TaskKind::Art
            } else if owner == "world" {
                TaskKind::Mesh
            } else if owner == "researcher" {
                TaskKind::Research
            } else {
                TaskKind::Other
            }
        });
    let description = args
        .get("description")
        .and_then(|v| v.as_str())
        .unwrap_or(&title)
        .to_string();

    let ts = now_ms();
    let temp_task = Task {
        id: id.clone(),
        title: title.clone(),
        description,
        kind,
        owner: owner.clone(),
        verifier,
        status: TaskStatus::Pending,
        claimed_files: norm_files.clone(),
        written_files: Vec::new(),
        depends_on,
        result_summary: None,
        verify_report: None,
        last_playtest: None,
        last_sandbox: None,
        last_lune: None,
        commit_sha: None,
        created_at_ms: ts,
        updated_at_ms: ts,
        last_edit_ms: 0,
    };
    let initial_status = if st.deps_satisfied(&temp_task) {
        TaskStatus::InProgress
    } else {
        TaskStatus::Pending
    };
    let mut task = temp_task;
    task.status = initial_status;

    for nf in &norm_files {
        st.claims.insert(
            nf.clone(),
            FileClaim {
                path: nf.clone(),
                task_id: id.clone(),
                owner: owner.clone(),
                claimed_at_ms: ts,
            },
        );
    }
    let mut out = task.to_json();
    if stripped_manifest {
        out["note"] = json!("stripped openro.project.json from files; use project_update_manifest instead");
    }
    st.tasks.push(task);
    let replace_cur = st.roster[o_idx].current_task_id.as_deref().is_none_or(|cur| {
        !st.task_index(cur)
            .is_some_and(|i| st.tasks[i].status.holds_claims())
    });
    if replace_cur {
        st.roster[o_idx].current_task_id = Some(id.clone());
    }
    st.save_tasks_file();
    st.emit_event("task", json!({ "ts_ms": ts, "task": out.clone() }));
    let _ = st.append_board(
        caller,
        BoardKind::Brief,
        &format!("@{owner} Assigned task {id}: {title} (files: {norm_files:?})"),
        Some(id),
    );
    Ok(out)
}

fn reopen_task_state(
    st: &mut RunState,
    task_id: &str,
    actor: &str,
    reason: Option<&str>,
) -> Result<Value, String> {
    let t_idx = st
        .task_index(task_id)
        .ok_or_else(|| format!("unknown task '{task_id}'"))?;
    if st.tasks[t_idx].status.holds_claims() {
        return Err(format!(
            "task '{}' is already {} and open for edits",
            task_id,
            st.tasks[t_idx].status.as_str()
        ));
    }
    if st.tasks[t_idx].status == TaskStatus::AwaitingVerification {
        return Err(format!(
            "task '{}' is awaiting_verification; use verify_task(passed:false) instead",
            task_id
        ));
    }
    let ts = now_ms();
    let owner = st.tasks[t_idx].owner.clone();
    st.tasks[t_idx].status = TaskStatus::ChangesRequested;
    st.tasks[t_idx].updated_at_ms = ts;
    if let Some(note) = reason.map(str::trim).filter(|s| !s.is_empty()) {
        st.tasks[t_idx].verify_report = Some(VerifyReport {
            passed: false,
            verifier: actor.to_string(),
            playtest_passed: None,
            console_errors: 0,
            notes: note.to_string(),
            at_ms: ts,
        });
    }

    // Re-claim previously touched/owned files when unclaimed by another active task.
    let mut to_claim: Vec<String> = st.tasks[t_idx].claimed_files.clone();
    for wf in &st.tasks[t_idx].written_files {
        if !to_claim.contains(wf) {
            to_claim.push(wf.clone());
        }
    }
    for nf in to_claim {
        if !st.claims.contains_key(&nf) {
            st.claims.insert(
                nf.clone(),
                FileClaim {
                    path: nf,
                    task_id: task_id.to_string(),
                    owner: owner.clone(),
                    claimed_at_ms: ts,
                },
            );
        }
    }
    if let Some(o_idx) = st.agent_index(&owner) {
        st.roster[o_idx].current_task_id = Some(task_id.to_string());
    }
    let out = st.tasks[t_idx].to_json();
    st.save_tasks_file();
    st.emit_event("task", json!({ "ts_ms": ts, "task": out.clone() }));
    Ok(out)
}

fn auto_reopen_done_tasks_for_message(
    st: &mut RunState,
    author: &str,
    kind: BoardKind,
    text: &str,
    mentions: &[String],
) {
    if !matches!(kind, BoardKind::Human | BoardKind::Post | BoardKind::Verdict)
        || mentions.is_empty()
        || crate::board::is_done_post(text)
    {
        return;
    }
    let trusted_author = author.eq_ignore_ascii_case("human")
        || st
            .agent_index(author)
            .is_some_and(|i| matches!(st.roster[i].role.as_str(), "verifier" | "coordinator"));
    if !trusted_author {
        return;
    }
    let low = text.to_ascii_lowercase();
    let has_defect_kw = low.contains("error")
        || low.contains("nil")
        || low.contains("attempt to")
        || low.contains("fail")
        || low.contains("fix")
        || low.contains("bug")
        || low.contains("broken")
        || low.contains("regression")
        || low.contains("overlap")
        || low.contains("contrast")
        || low.contains("black box")
        || low.contains("crash")
        || low.contains("stack")
        || low.contains("reopen")
        || low.contains("missing");
    let positive_only = (low.contains("lgtm")
        || low.contains("looks good")
        || low.contains("verified")
        || low.contains("passed"))
        && !has_defect_kw;
    if positive_only {
        return;
    }
    let note = single_line_truncate(text, 400);
    for m in mentions {
        if m.eq_ignore_ascii_case("all") {
            continue;
        }
        let Some(o_idx) = st.agent_index(m) else {
            continue;
        };
        if matches!(st.roster[o_idx].role.as_str(), "coordinator" | "verifier") || st.roster[o_idx].killed {
            continue;
        }
        let owner = st.roster[o_idx].name.clone();
        if st.tasks
            .iter()
            .any(|t| t.owner.eq_ignore_ascii_case(&owner) && t.status.holds_claims())
        {
            continue;
        }
        let mut best_by_file: Option<(u64, String)> = None;
        let mut latest_done: Option<(u64, String)> = None;
        for t in st
            .tasks
            .iter()
            .filter(|t| t.owner.eq_ignore_ascii_case(&owner) && t.status == TaskStatus::Done)
        {
            let key = (t.updated_at_ms, t.id.clone());
            if latest_done.as_ref().is_none_or(|cur| key.0 >= cur.0) {
                latest_done = Some(key.clone());
            }
            let mentions_file = t.written_files.iter().chain(t.claimed_files.iter()).any(|f| {
                let fl = f.to_ascii_lowercase();
                let base = std::path::Path::new(f)
                    .file_name()
                    .and_then(|s| s.to_str())
                    .map(|s| s.to_ascii_lowercase())
                    .unwrap_or_default();
                (!fl.is_empty() && low.contains(&fl)) || (!base.is_empty() && low.contains(&base))
            });
            if mentions_file && best_by_file.as_ref().is_none_or(|cur| key.0 >= cur.0) {
                best_by_file = Some(key);
            }
        }
        if best_by_file.is_none() && !has_defect_kw {
            continue;
        }
        if let Some((_, tid)) = best_by_file.or(latest_done) {
            let _ = reopen_task_state(st, &tid, author, Some(&note));
        }
    }
}

fn tool_reopen_task(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let Some(c_idx) = st.agent_index(caller) else {
        return Err("unknown caller".to_string());
    };
    if !matches!(st.roster[c_idx].role.as_str(), "coordinator" | "verifier") {
        return Err("only the coordinator or verifier can reopen tasks".to_string());
    }
    let task_id = args
        .get("task_id")
        .or_else(|| args.get("id"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or("reopen_task requires args.task_id")?;
    let reason = args
        .get("reason")
        .or_else(|| args.get("notes"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("Reopened for follow-up fix.");
    let out = reopen_task_state(&mut st, task_id, caller, Some(reason))?;
    let owner = out.get("owner").and_then(Value::as_str).unwrap_or("");
    let title = out.get("title").and_then(Value::as_str).unwrap_or("");
    let _ = st.append_board(
        caller,
        BoardKind::Verdict,
        &format!("@{owner} [reopened] Task {task_id} ({title}) reopened: {reason}"),
        Some(task_id.to_string()),
    );
    Ok(out)
}

fn tool_claim_files(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let task_id = resolve_caller_task_id(&st, caller, args.get("task_id").and_then(|v| v.as_str()))?;
    let t_idx = st
        .task_index(&task_id)
        .ok_or_else(|| format!("unknown task '{task_id}'"))?;
    let caller_is_coord = st
        .agent_index(caller)
        .is_some_and(|i| st.roster[i].role == "coordinator");
    if !st.tasks[t_idx].owner.eq_ignore_ascii_case(caller) && !caller_is_coord {
        return Err(format!(
            "task '{}' belongs to {}, not {}",
            task_id, st.tasks[t_idx].owner, caller
        ));
    }
    if !st.tasks[t_idx].status.holds_claims() {
        return Err(format!("task '{}' is already {}", task_id, st.tasks[t_idx].status.as_str()));
    }
    let files = args
        .get("files")
        .and_then(|v| v.as_array())
        .filter(|a| !a.is_empty())
        .ok_or("claim_files requires non-empty args.files array")?;

    let mut to_claim = Vec::new();
    for item in files {
        let raw = item.as_str().ok_or("files entries must be strings")?;
        let nf = normalize_rel_path(&st.project_dir, raw, true)?;
        if let Some(existing) = st.claims.get(&nf) {
            if existing.task_id != task_id {
                return Err(format!(
                    "file claim conflict: '{}' is already claimed by task {} (owner: {}). Do not write this path directly; ask @{} via board_post to update it or ask @coordinator to reassign/split ownership.",
                    nf, existing.task_id, existing.owner, existing.owner
                ));
            }
        }
        if !to_claim.contains(&nf) {
            to_claim.push(nf);
        }
    }

    let ts = now_ms();
    let owner = st.tasks[t_idx].owner.clone();
    for nf in &to_claim {
        st.claims.insert(
            nf.clone(),
            FileClaim {
                path: nf.clone(),
                task_id: task_id.clone(),
                owner: owner.clone(),
                claimed_at_ms: ts,
            },
        );
        if !st.tasks[t_idx].claimed_files.contains(nf) {
            st.tasks[t_idx].claimed_files.push(nf.clone());
        }
    }
    st.tasks[t_idx].updated_at_ms = ts;
    let out = st.tasks[t_idx].to_json();
    st.save_tasks_file();
    st.emit_event("task", json!({ "ts_ms": ts, "task": out.clone() }));
    Ok(json!({ "claimed": to_claim, "task": out }))
}

fn tool_release_files(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let task_id = resolve_caller_task_id(&st, caller, args.get("task_id").and_then(|v| v.as_str()))?;
    let t_idx = st
        .task_index(&task_id)
        .ok_or_else(|| format!("unknown task '{task_id}'"))?;
    let caller_is_coord = st
        .agent_index(caller)
        .is_some_and(|i| st.roster[i].role == "coordinator");
    if !st.tasks[t_idx].owner.eq_ignore_ascii_case(caller) && !caller_is_coord {
        return Err(format!("only {} or coordinator may release claims on {}", st.tasks[t_idx].owner, task_id));
    }
    let targets: Vec<String> = if let Some(arr) = args.get("files").and_then(|v| v.as_array()) {
        let mut v = Vec::new();
        for item in arr {
            if let Some(s) = item.as_str() {
                v.push(normalize_rel_path(&st.project_dir, s, true)?);
            }
        }
        v
    } else {
        st.tasks[t_idx].claimed_files.clone()
    };
    for nf in &targets {
        if st.claims.get(nf).is_some_and(|c| c.task_id == task_id) {
            st.claims.remove(nf);
        }
        st.tasks[t_idx].claimed_files.retain(|f| f != nf);
    }
    st.tasks[t_idx].updated_at_ms = now_ms();
    let out = st.tasks[t_idx].to_json();
    st.save_tasks_file();
    st.emit_event("task", json!({ "ts_ms": now_ms(), "task": out.clone() }));
    Ok(json!({ "released": targets, "task": out }))
}

fn tool_submit_task(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let task_id = resolve_caller_task_id(&st, caller, args.get("task_id").and_then(|v| v.as_str()))?;
    let t_idx = st
        .task_index(&task_id)
        .ok_or_else(|| format!("unknown task '{task_id}'"))?;
    let caller_is_coord = st
        .agent_index(caller)
        .is_some_and(|i| st.roster[i].role == "coordinator");
    if !st.tasks[t_idx].owner.eq_ignore_ascii_case(caller) && !caller_is_coord {
        return Err(format!("only {} may submit task {}", st.tasks[t_idx].owner, task_id));
    }
    if !matches!(
        st.tasks[t_idx].status,
        TaskStatus::InProgress | TaskStatus::ChangesRequested | TaskStatus::Pending
    ) {
        return Err(format!("task '{}' cannot be submitted from state '{}'", task_id, st.tasks[t_idx].status.as_str()));
    }
    if let Some(reason) = st.visual_critique_blocks.get(&task_id).cloned() {
        return Err(format!(
            "submit_task blocked: visual_critique failed ({reason}) and no file edits have been made since. Fix the visual defects in code/assets, re-verify, and submit again."
        ));
    }
    let summary = args
        .get("summary")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("Ready for verification.")
        .to_string();
    let ts = now_ms();
    st.tasks[t_idx].status = TaskStatus::AwaitingVerification;
    st.tasks[t_idx].result_summary = Some(summary.clone());
    st.tasks[t_idx].updated_at_ms = ts;
    let verifier = st.tasks[t_idx].verifier.clone();
    let title = st.tasks[t_idx].title.clone();
    let owner = st.tasks[t_idx].owner.clone();
    if let Some(o_idx) = st.agent_index(&owner) {
        if st.roster[o_idx].current_task_id.as_deref() == Some(task_id.as_str()) {
            st.roster[o_idx].current_task_id = st
                .tasks
                .iter()
                .find(|t| {
                    t.owner.eq_ignore_ascii_case(&owner)
                        && matches!(t.status, TaskStatus::InProgress | TaskStatus::ChangesRequested)
                })
                .or_else(|| {
                    st.tasks.iter().find(|t| {
                        t.owner.eq_ignore_ascii_case(&owner)
                            && t.id != task_id
                            && t.status.holds_claims()
                    })
                })
                .map(|t| t.id.clone());
        }
    }
    let out = st.tasks[t_idx].to_json();
    st.save_tasks_file();
    st.emit_event("task", json!({ "ts_ms": ts, "task": out.clone() }));
    let _ = st.append_board(
        caller,
        BoardKind::Done,
        &format!("@{verifier} [done] Task {task_id} ({title}) ready for verification: {summary}"),
        Some(task_id),
    );
    Ok(out)
}

fn tool_verify_task(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let passed = args
        .get("passed")
        .and_then(|v| v.as_bool())
        .ok_or("verify_task requires boolean args.passed")?;
    let notes = args
        .get("notes")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();

    // Validate verifier role, task state, and game-code playtest gate under lock.
    let commit_plan: Option<(PathBuf, Vec<String>, String, String, String, String)> = {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let Some(c_idx) = st.agent_index(caller) else {
            return Err("unknown verifier".to_string());
        };
        if st.roster[c_idx].role != "verifier" {
            return Err("Verifier gate: only a verifier agent can call verify_task".to_string());
        }
        let task_id = args
            .get("task_id")
            .and_then(|v| v.as_str())
            .map(String::from)
            .or_else(|| {
                st.tasks
                    .iter()
                    .find(|t| t.status == TaskStatus::AwaitingVerification)
                    .map(|t| t.id.clone())
            })
            .ok_or("verify_task requires args.task_id")?;
        let t_idx = st
            .task_index(&task_id)
            .ok_or_else(|| format!("unknown task '{task_id}'"))?;
        if st.tasks[t_idx].owner.eq_ignore_ascii_case(caller) {
            return Err("Verifier gate: an agent cannot verify its own task".to_string());
        }
        if st.tasks[t_idx].status != TaskStatus::AwaitingVerification {
            return Err(format!(
                "task '{}' is '{}' (must be awaiting_verification)",
                task_id,
                st.tasks[t_idx].status.as_str()
            ));
        }

        let is_code = st.tasks[t_idx].is_game_code();
        let is_lune = st.tasks[t_idx].is_lune_tool();
        let require_studio = args
            .get("require_studio")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        let last_pt = st.tasks[t_idx].last_playtest.clone();
        let last_sb = st.tasks[t_idx].last_sandbox.clone();
        let last_lune = st.tasks[t_idx].last_lune.clone();
        let last_edit = st.tasks[t_idx].last_edit_ms;

        let pt_ok = matches!(
            &last_pt,
            Some(pt) if pt.at_ms >= last_edit && pt.passed && pt.console_errors == 0
        );
        let sb_ok = !require_studio
            && matches!(
                &last_sb,
                Some(sb)
                    if sb.at_ms >= last_edit
                        && sb.passed
                        && sb.error_count == 0
                        && sb.spatial_audit_passed
                        && sb.interactive_passed
                        && sb.unwired_prompts == 0
                        && (!sb.has_client_ui || sb.hud_passed)
            );

        if passed && is_code {
            if !pt_ok && !sb_ok {
                if require_studio {
                    match &last_pt {
                        None => {
                            return Err(format!(
                                "Verifier gate refused: game-code task '{task_id}' requires a live Studio Playtest Runner pass (require_studio=true). Run project_playtest first."
                            ));
                        }
                        Some(pt) if pt.at_ms < last_edit => {
                            return Err(format!(
                                "Verifier gate refused: game-code task '{task_id}' was edited after the last playtest. Run project_playtest again."
                            ));
                        }
                        Some(pt) => {
                            return Err(format!(
                                "Verifier gate refused: last playtest did not pass with 0 console errors ({} error(s)). Fail the task with passed:false instead.",
                                pt.console_errors
                            ));
                        }
                    }
                } else {
                    match (&last_pt, &last_sb) {
                        (None, None) => {
                            return Err(format!(
                                "Verifier gate refused: game-code task '{task_id}' requires a passing sandbox_playtest or project_playtest with 0 console errors before passing. Run sandbox_playtest or project_playtest first."
                            ));
                        }
                        (_, Some(sb)) if sb.at_ms < last_edit => {
                            return Err(format!(
                                "Verifier gate refused: game-code task '{task_id}' was edited after the last sandbox/playtest run. Run sandbox_playtest or project_playtest again."
                            ));
                        }
                        (Some(pt), None) if pt.at_ms < last_edit => {
                            return Err(format!(
                                "Verifier gate refused: game-code task '{task_id}' was edited after the last playtest. Run sandbox_playtest or project_playtest again."
                            ));
                        }
                        (_, Some(sb)) if !sb.spatial_audit_passed => {
                            return Err(format!(
                                "Verifier gate refused: last sandbox playtest failed spatial_audit (overhanging/floating/overlapping geometry, fake Part-stack rig, unwired ProximityPrompt, or silent pcall(require) swallow) for '{task_id}'. Fail the task with passed:false instead."
                            ));
                        }
                        (_, Some(sb)) if sb.unwired_prompts > 0 => {
                            return Err(format!(
                                "Verifier gate refused: last sandbox playtest detected {} unwired ProximityPrompt(s) with 0 .Triggered listeners for '{task_id}'. Fail the task with passed:false instead.",
                                sb.unwired_prompts
                            ));
                        }
                        (_, Some(sb)) if sb.has_client_ui && !sb.hud_passed => {
                            return Err(format!(
                                "Verifier gate refused: last sandbox playtest reported core_loop.hud.passed == false (empty PlayerGui or HUD click/render failure) for '{task_id}'. Fail the task with passed:false instead."
                            ));
                        }
                        (_, Some(sb)) if !sb.interactive_passed => {
                            return Err(format!(
                                "Verifier gate refused: last sandbox playtest failed interactive_audit (HUD button/hotkey/ProximityPrompt verification) for '{task_id}'. Fail the task with passed:false instead."
                            ));
                        }
                        (_, Some(sb)) if !sb.passed || sb.error_count > 0 => {
                            return Err(format!(
                                "Verifier gate refused: last sandbox playtest did not pass with 0 console errors ({} error(s)). Fail the task with passed:false instead.",
                                sb.error_count
                            ));
                        }
                        (Some(pt), _) => {
                            return Err(format!(
                                "Verifier gate refused: last playtest did not pass with 0 console errors ({} error(s)). Fail the task with passed:false instead.",
                                pt.console_errors
                            ));
                        }
                        (None, Some(_)) => unreachable!(),
                    }
                }
            }
        } else if passed && is_lune {
            match &last_lune {
                None => {
                    return Err(format!(
                        "Verifier gate refused: Lune tool task '{task_id}' requires a passing project_run_lune run before passing. Run project_run_lune first."
                    ));
                }
                Some(lr) if lr.at_ms < last_edit => {
                    return Err(format!(
                        "Verifier gate refused: Lune tool task '{task_id}' was edited after the last project_run_lune check. Run project_run_lune again."
                    ));
                }
                Some(lr) if !lr.passed => {
                    return Err(format!(
                        "Verifier gate refused: last project_run_lune ({}) did not pass. Fail the task with passed:false instead.",
                        lr.script
                    ));
                }
                _ => {}
            }
        }

        if passed && !is_code && !is_lune {
            let has_explicit_proof = args
                .get("proof")
                .and_then(Value::as_array)
                .is_some_and(|arr| arr.iter().filter_map(Value::as_str).any(|s| !s.trim().is_empty()));
            let notes_low = notes.to_ascii_lowercase();
            let has_check_note = [
                "luau_check",
                "spatial_audit",
                "playtest",
                "scene_graph_audit",
                "mesh_audit",
                "studio_verify",
                "visual_critique",
                "lune",
            ]
            .iter()
            .any(|k| notes_low.contains(k));
            if !pt_ok && !sb_ok && !has_explicit_proof && !has_check_note {
                return Err(format!(
                    "Verifier gate refused: task '{task_id}' requires observed check proof (e.g. args.proof or passing playtest/spatial_audit/luau_check) before passing."
                ));
            }
        }

        let ts = now_ms();
        let (rep_passed, rep_errors) = if pt_ok || sb_ok {
            (Some(true), 0)
        } else {
            (
                last_pt
                    .as_ref()
                    .map(|p| p.passed)
                    .or_else(|| if !require_studio { last_sb.as_ref().map(|s| s.passed) } else { None }),
                last_pt
                    .as_ref()
                    .map(|p| p.console_errors)
                    .or_else(|| if !require_studio { last_sb.as_ref().map(|s| s.error_count) } else { None })
                    .unwrap_or(0),
            )
        };
        let report = VerifyReport {
            passed,
            verifier: caller.to_string(),
            playtest_passed: rep_passed,
            console_errors: rep_errors,
            notes: notes.clone(),
            at_ms: ts,
        };
        st.tasks[t_idx].verify_report = Some(report);
        st.tasks[t_idx].updated_at_ms = ts;

        // A task rejected this many times is looping, not improving: hand it in with the gap
        // on record instead of burning the run on one check.
        let rejections = st
            .board
            .all()
            .iter()
            .filter(|m| m.task_id.as_deref() == Some(task_id.as_str()) && m.text.contains("[changes_requested]"))
            .count();
        if !passed && rejections < MAX_REWORK_ROUNDS {
            st.tasks[t_idx].status = TaskStatus::ChangesRequested;
            let owner = st.tasks[t_idx].owner.clone();
            let title = st.tasks[t_idx].title.clone();
            let out = st.tasks[t_idx].to_json();
            st.save_tasks_file();
            st.emit_event("task", json!({ "ts_ms": ts, "task": out.clone() }));
            let _ = st.append_board(
                caller,
                BoardKind::Verdict,
                &format!(
                    "@{owner} [changes_requested] Verification failed for {task_id} ({title}): {notes}\n\n[ACTION REQUIRED] Fix ONLY the failing file/line or visual defect above immediately using project_edit_file/project_write_file — do NOT spin on study_status/contract_get across multiple read turns."
                ),
                Some(task_id),
            );
            return Ok(out);
        }

        st.tasks[t_idx].status = TaskStatus::Done;
        // Collect files to commit and release claims.
        let mut commit_files: Vec<String> = st.tasks[t_idx].written_files.clone();
        for f in &st.tasks[t_idx].claimed_files {
            if !commit_files.contains(f) {
                commit_files.push(f.clone());
            }
        }
        let claimed = st.tasks[t_idx].claimed_files.clone();
        for f in claimed {
            if st.claims.get(&f).is_some_and(|c| c.task_id == task_id) {
                st.claims.remove(&f);
            }
        }
        let owner = st.tasks[t_idx].owner.clone();
        let owner_role = st
            .agent_index(&owner)
            .map(|i| st.roster[i].role.clone())
            .unwrap_or_else(|| owner.clone());
        let title = st.tasks[t_idx].title.clone();
        let msg = format!("openro({owner_role}): {title} [team {} task {task_id}]", st.id);

        // Unblock pending dependent tasks.
        let mut newly_ready = Vec::new();
        for idx in 0..st.tasks.len() {
            if st.tasks[idx].status == TaskStatus::Pending && st.deps_satisfied(&st.tasks[idx]) {
                st.tasks[idx].status = TaskStatus::InProgress;
                st.tasks[idx].updated_at_ms = ts;
                newly_ready.push((st.tasks[idx].id.clone(), st.tasks[idx].owner.clone(), st.tasks[idx].title.clone()));
            }
        }
        for (nid, nowner, ntitle) in newly_ready {
            let _ = st.append_board(
                "coordinator",
                BoardKind::Brief,
                &format!("@{nowner} Dependencies complete; task {nid} ({ntitle}) is ready."),
                Some(nid),
            );
        }

        // Clear current_task_id on owner if it pointed to this completed task.
        if let Some(o_idx) = st.agent_index(&owner) {
            if st.roster[o_idx].current_task_id.as_deref() == Some(task_id.as_str()) {
                st.roster[o_idx].current_task_id = st
                    .tasks
                    .iter()
                    .find(|t| t.owner == owner && t.status.holds_claims())
                    .map(|t| t.id.clone());
            }
        }
        st.save_tasks_file();
        let verdict = if passed {
            "passed".to_string()
        } else {
            format!("NOT passed after {MAX_REWORK_ROUNDS} rework rounds; handed in with this gap:")
        };
        Some((st.project_dir.clone(), commit_files, msg, task_id, title, verdict))
    };

    // Run git auto-commit outside the state lock via @openro-core's project git hook.
    let (project_dir, commit_files, commit_msg, task_id, title, verdict) = commit_plan.unwrap();
    let commit_res = projects::git_commit(&project_dir, &commit_files, &commit_msg);

    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let mut commit_note = String::new();
    if let Some(t_idx) = st.task_index(&task_id) {
        match commit_res {
            Ok(Some(sha)) => {
                st.tasks[t_idx].commit_sha = Some(sha.clone());
                commit_note = format!(" commit={sha}");
            }
            Ok(None) => {}
            Err(e) => {
                commit_note = format!(" (git commit skipped: {e})");
            }
        }
        let out = st.tasks[t_idx].to_json();
        st.save_tasks_file();
        st.emit_event("task", json!({ "ts_ms": now_ms(), "task": out.clone() }));
        let _ = st.append_board(
            caller,
            BoardKind::Verdict,
            &format!("@coordinator [done] Verified task {task_id} ({title}) {verdict}{commit_note} {notes}"),
            Some(task_id),
        );
        return Ok(out);
    }
    Err("task disappeared during verification".to_string())
}

const MAX_REWORK_ROUNDS: usize = 5;

fn tool_finish_run(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let Some(c_idx) = st.agent_index(caller) else {
        return Err("unknown caller".to_string());
    };
    if st.roster[c_idx].role != "coordinator" {
        return Err("only the coordinator may finish the run".to_string());
    }
    let incomplete: Vec<String> = st
        .tasks
        .iter()
        .filter(|t| !matches!(t.status, TaskStatus::Done | TaskStatus::Cancelled))
        .map(|t| format!("{}({})", t.id, t.status.as_str()))
        .collect();
    if !incomplete.is_empty() {
        return Err(format!(
            "cannot finish run while tasks are incomplete: {}",
            incomplete.join(", ")
        ));
    }
    let allow_incomplete = args
        .get("allow_incomplete_contract")
        .and_then(Value::as_bool)
        == Some(true);
    check_active_contract_before_finish(&st.project_dir, allow_incomplete)?;
    let allow_unpassed = args.get("allow_unpassed_quality").and_then(Value::as_bool) == Some(true);
    let has_critic = st.roster.iter().any(|a| {
        let r = a.role.to_ascii_lowercase();
        r == "critic" || r == "critic_2"
    });
    let touched_visual_or_ui = st.tasks.iter().any(|t| {
        t.written_files.iter().chain(t.claimed_files.iter()).any(|p| {
            let low = p.to_ascii_lowercase();
            low.starts_with("src/ui/")
                || low.starts_with("src/client/")
                || low.starts_with("src/startergui/")
                || low.starts_with("art/")
                || low.starts_with("assets/")
        })
    });
    let enforce_quality_gate =
        st.project_dir.join(".openro/game-spec.json").is_file() || has_critic || touched_visual_or_ui;
    let unpassed = if enforce_quality_gate {
        crate::quality_gate::check_finish(&st.project_dir, &st.id, allow_unpassed)?
    } else {
        Vec::new()
    };
    let mut summary = args
        .get("summary")
        .and_then(|v| v.as_str())
        .unwrap_or("All tasks verified and completed.")
        .to_string();
    if !unpassed.is_empty() {
        summary = format!("Quality bar NOT met ({}). {summary}", unpassed.join(", "));
    }
    Ok(finalize_completed_run(&mut st, handle, caller, &summary))
}

fn tool_quality_scorecard(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let role = st.agent_index(caller).map(|i| st.roster[i].role.clone()).unwrap_or_default();
    if !matches!(role.as_str(), "critic" | "critic_2" | "verifier" | "tester" | "tester_2") {
        return Err("only the critic or verifier may score work".to_string());
    }
    crate::quality_gate::record(&st.project_dir, &st.id, caller, args)
}

fn check_active_contract_before_finish(
    project_dir: &Path,
    allow_incomplete: bool,
) -> Result<(), String> {
    if allow_incomplete {
        return Ok(());
    }
    let Ok(c) = crate::contract::contract_get(project_dir) else {
        return Ok(());
    };
    let has = c.get("has_contract").and_then(Value::as_bool) == Some(true);
    let active = c.get("active").and_then(Value::as_bool) == Some(true);
    let failing: Vec<String> = c
        .get("failing_ids")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(ToString::to_string)
                .collect()
        })
        .unwrap_or_default();
    if has && active && !failing.is_empty() {
        return Err(format!(
            "cannot finish run while contract checks are failing: {}",
            failing.join(", ")
        ));
    }
    Ok(())
}

fn finalize_completed_run(
    st: &mut RunState,
    handle: &Arc<RunHandle>,
    actor: &str,
    summary: &str,
) -> Value {
    let ts = now_ms();
    let gaps: Vec<&str> = st
        .tasks
        .iter()
        .filter(|t| t.status == TaskStatus::Done && t.verify_report.as_ref().is_some_and(|r| !r.passed))
        .map(|t| t.title.as_str())
        .collect();
    let summary = &if gaps.is_empty() {
        summary.to_string()
    } else {
        format!("Handed in with open gaps: {}. {summary}", gaps.join("; "))
    };
    // Transition all roster agents to Stopped before exposing RunStatus::Completed so
    // any reader observing "completed" sees consistent final roster states immediately.
    let names: Vec<String> = st.roster.iter().map(|a| a.name.clone()).collect();
    for name in &names {
        st.set_agent_state(name, AgentWorkState::Stopped);
        st.save_agent_file(name);
    }
    st.status = RunStatus::Completed;
    st.updated_at_ms = ts;
    let _ = st.append_board(actor, BoardKind::Done, &format!("[done] {summary}"), None);
    let (max_c, active_c, _, q) = handle.scheduler.snapshot();
    st.save_run_file(max_c, &q);
    let sum = st.summary_json(max_c, active_c, &q);
    st.emit_event("run", json!({ "ts_ms": ts, "status": "completed", "run": sum.clone() }));
    handle.notify_all();
    sum
}

fn resolve_caller_task_id(
    st: &RunState,
    caller: &str,
    explicit: Option<&str>,
) -> Result<String, String> {
    if let Some(tid) = explicit.map(str::trim).filter(|s| !s.is_empty()) {
        return Ok(tid.to_string());
    }
    if let Some(idx) = st.agent_index(caller) {
        if let Some(tid) = &st.roster[idx].current_task_id {
            if st.task_index(tid).is_some_and(|i| {
                matches!(
                    st.tasks[i].status,
                    TaskStatus::InProgress | TaskStatus::ChangesRequested
                )
            }) {
                return Ok(tid.clone());
            }
        }
    }
    if let Some(t) = st.tasks.iter().find(|t| {
        t.owner.eq_ignore_ascii_case(caller)
            && matches!(t.status, TaskStatus::InProgress | TaskStatus::ChangesRequested)
    }) {
        return Ok(t.id.clone());
    }
    if let Some(idx) = st.agent_index(caller) {
        if let Some(tid) = &st.roster[idx].current_task_id {
            if st.task_index(tid).is_some_and(|i| st.tasks[i].status.holds_claims()) {
                return Ok(tid.clone());
            }
        }
    }
    st.tasks
        .iter()
        .find(|t| t.owner.eq_ignore_ascii_case(caller) && t.status.holds_claims())
        .map(|t| t.id.clone())
        .ok_or_else(|| format!("agent '{caller}' has no active task; specify args.task_id"))
}

// ---------------------------------------------------------------------------
// Project file, build, sync, playtest & asset tools
// ---------------------------------------------------------------------------

fn tool_project_list(shared: &Shared) -> Value {
    let store = shared.projects.lock().unwrap_or_else(|e| e.into_inner());
    let list = store.list();
    json!({
        "active": store.active,
        "projects": list.iter().map(projects::summary).collect::<Vec<_>>(),
    })
}

fn tool_project_grep(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let query = args
        .get("query")
        .or_else(|| args.get("pattern"))
        .and_then(|v| v.as_str())
        .ok_or("project_grep requires args.query")?;
    let dir = args
        .get("dir")
        .or_else(|| args.get("path"))
        .and_then(|v| v.as_str())
        .unwrap_or("");
    let max_matches = args
        .get("max_matches")
        .and_then(|v| v.as_u64())
        .unwrap_or(50) as usize;
    crate::agent::project_grep_files(&project_dir, query, dir, max_matches)
}

fn tool_research_roblox_game(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let target = args
        .get("target")
        .or_else(|| args.get("url"))
        .or_else(|| args.get("place_id"))
        .or_else(|| args.get("universe_id"))
        .and_then(|v| {
            v.as_str()
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(String::from)
                .or_else(|| v.as_u64().map(|n| n.to_string()))
        })
        .ok_or("research_roblox_game requires args.target (Roblox game URL, place ID, or universe ID)")?;
    let niche = args.get("niche").and_then(|v| v.as_str());
    crate::market_taste::research_roblox_game_to_project(&project_dir, &target, niche)
}

fn tool_teardown_game(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::teardown::teardown_roblox_game(&project_dir, args).map_err(|oc| oc.msg)
}

fn tool_teardown_screenshot(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::teardown::record_teardown_screenshot(&project_dir, args).map_err(|oc| oc.msg)
}

fn tool_teardown_spec(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::teardown::merge_teardown_spec(&project_dir, args).map_err(|oc| oc.msg)
}

fn tool_teardown_get(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let uid = args
        .get("universe_id")
        .or_else(|| args.get("teardown_id"))
        .and_then(Value::as_u64);
    match crate::teardown::get_teardown(&project_dir, uid) {
        Ok(v) => Ok(v),
        Err(oc) if oc.status == 404 && uid.is_none() => Ok(json!({
            "ok": true,
            "has_teardown": false,
            "screenshots": [],
            "recommended_ui_reference_screenshots": [],
        })),
        Err(oc) => Err(oc.msg),
    }
}

fn tool_teardown_play_live(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::teardown::teardown_play_live(&project_dir, args).map_err(|oc| oc.msg)
}

fn tool_teardown_youtube_frames(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::teardown::teardown_youtube_frames(&project_dir, args).map_err(|oc| oc.msg)
}

fn tool_market_taste_snapshot(shared: &Arc<Shared>, args: &Value) -> Result<Value, String> {
    let niche = match args
        .get("niche")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        Some(raw) => Some(crate::market_taste::normalize_niche_id(raw)?),
        None => None,
    };
    Ok(shared.market_taste.lock().unwrap_or_else(|e| e.into_inner()).snapshot_json(niche))
}

fn tool_market_taste_refresh(shared: &Arc<Shared>) -> Result<Value, String> {
    shared
        .market_taste
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .refresh_live(std::time::Duration::from_secs(12))
}

fn tool_project_snapshot(
    shared: &Arc<Shared>,
    handle: &Arc<RunHandle>,
    args: &Value,
) -> Result<Value, String> {
    let r = project_ref_for_run(handle);
    let action = args
        .get("action")
        .and_then(Value::as_str)
        .unwrap_or("list")
        .trim();
    match action {
        "list" => crate::playtest::list_project_snapshots(&r)
            .map_err(|rep| reply_to_tool_result(Err(rep)).unwrap_err()),
        "create" => reply_to_tool_result(crate::playtest::create_project_snapshot(&r, args)),
        "restore" => {
            let sid = args
                .get("snapshot_id")
                .or_else(|| args.get("id"))
                .or_else(|| args.get("sid"))
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .ok_or("project_snapshot action:'restore' requires args.snapshot_id")?;
            reply_to_tool_result(crate::playtest::restore_project_snapshot(
                shared, &r, sid, args,
            ))
        }
        other => Err(format!(
            "unknown project_snapshot action '{other}' (expected list, create, or restore)"
        )),
    }
}

fn tool_contract_verify_update(
    handle: &Arc<RunHandle>,
    agent_name: &str,
    args: &Value,
) -> Result<Value, String> {
    let (project_dir, caller_role) = {
        let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let role = st
            .agent_index(agent_name)
            .map(|i| st.roster[i].role.clone())
            .unwrap_or_default();
        (st.project_dir.clone(), role)
    };
    crate::contract::contract_verify_update(&project_dir, args, &caller_role).map_err(|oc| oc.msg)
}

fn resolve_web_fetch_max_chars(args: &Value) -> usize {
    args.get("max_chars")
        .and_then(|v| v.as_u64())
        .unwrap_or(6_000)
        .clamp(512, 10_000) as usize
}

fn tool_web_fetch(args: &Value) -> Result<Value, String> {
    let url = args
        .get("url")
        .and_then(|v| v.as_str())
        .ok_or("web_fetch requires args.url")?;
    let max_chars = resolve_web_fetch_max_chars(args);
    crate::market_taste::web_fetch(url, max_chars)
}

fn tool_web_search(args: &Value) -> Result<Value, String> {
    let query = args
        .get("query")
        .and_then(|v| v.as_str())
        .ok_or("web_search requires args.query")?;
    let limit = args.get("limit").and_then(|v| v.as_u64()).unwrap_or(6) as usize;
    crate::market_taste::web_search(query, limit)
}

fn tool_project_files(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let rel = args
        .get("dir")
        .or_else(|| args.get("path"))
        .and_then(|v| v.as_str())
        .unwrap_or("");
    let (target, disp_dir) = if rel.trim().is_empty() || rel.trim() == "." {
        (project_dir.clone(), ".".to_string())
    } else {
        let norm = normalize_rel_path(&project_dir, rel, false)?;
        (project_dir.join(&norm), norm)
    };
    if !target.is_dir() {
        return Ok(json!({
            "entries": [],
            "exists": false,
            "path": disp_dir,
            "note": "directory does not exist yet; pass path=\"\" to list root or project_write_file to create it"
        }));
    }
    let mut entries: Vec<_> = std::fs::read_dir(&target)
        .map_err(|e| e.to_string())?
        .filter_map(|e| e.ok())
        .collect();
    entries.sort_by_key(|e| e.file_name());
    let items: Vec<Value> = entries
        .into_iter()
        .filter(|e| !matches!(e.file_name().to_str(), Some(".git" | ".openro")))
        .filter(|e| !crate::secrets::is_off_limits(&e.path()))
        .map(|e| {
            let p = e.path();
            let rel_disp = p
                .strip_prefix(&project_dir)
                .unwrap_or(&p)
                .to_string_lossy()
                .replace('\\', "/");
            json!({
                "path": rel_disp,
                "type": if p.is_dir() { "dir" } else { "file" },
                "bytes": e.metadata().map(|m| m.len()).unwrap_or(0),
            })
        })
        .collect();
    Ok(json!({ "entries": items }))
}

fn tool_project_read_file(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let raw = args
        .get("path")
        .and_then(|v| v.as_str())
        .ok_or("project_read_file requires args.path")?;
    let norm = normalize_rel_path(&project_dir, raw, false)?;
    let full = project_dir.join(&norm);
    let meta = std::fs::metadata(&full).map_err(|_| format!("file '{norm}' does not exist"))?;
    if !meta.is_file() {
        return Err(format!("'{norm}' is a folder"));
    }
    if meta.len() as usize > MAX_FILE_BYTES {
        return Err(format!("'{norm}' exceeds 1 MB text read limit"));
    }
    let bytes = std::fs::read(&full).map_err(|e| e.to_string())?;
    let full_text = String::from_utf8(bytes.clone()).map_err(|_| format!("'{norm}' is not UTF-8 text"))?;
    let lines: Vec<&str> = full_text.lines().collect();
    let total_lines = lines.len();
    let start_arg = args.get("start_line").and_then(|v| v.as_u64()).map(|n| n as usize);
    let end_arg = args.get("end_line").and_then(|v| v.as_u64()).map(|n| n as usize);

    let (start_line, end_line, sliced) = match (start_arg, end_arg) {
        (None, None) => (1usize, total_lines, full_text),
        _ => {
            let s = start_arg.unwrap_or(1).max(1);
            let e = end_arg.unwrap_or(total_lines).min(total_lines);
            let text = if s > e || total_lines == 0 {
                String::new()
            } else {
                lines[s - 1..e].join("\n")
            };
            (s, e, text)
        }
    };

    if sliced.len() <= TEAMWORK_READ_FILE_MAX_BYTES {
        return Ok(json!({
            "path": norm,
            "content": sliced,
            "bytes": bytes.len(),
            "start_line": start_line,
            "end_line": end_line,
            "total_lines": total_lines,
            "truncated": false,
        }));
    }

    // Cap individual read outputs at TEAMWORK_READ_FILE_MAX_BYTES and guide pagination via start_line/end_line.
    let slice_lines: Vec<&str> = sliced.lines().collect();
    let mut kept_lines = Vec::new();
    let mut used = 0usize;
    for l in &slice_lines {
        let sep = if kept_lines.is_empty() { 0 } else { 1 };
        if used + sep + l.len() <= TEAMWORK_READ_FILE_MAX_BYTES {
            used += sep + l.len();
            kept_lines.push(*l);
        } else {
            break;
        }
    }
    let (shown_end, truncated_text) = if kept_lines.is_empty() {
        let end_l = if total_lines == 0 { 0 } else { start_line.min(total_lines) };
        (
            end_l,
            utf8_prefix_max_bytes(&sliced, TEAMWORK_READ_FILE_MAX_BYTES).to_string(),
        )
    } else {
        (start_line + kept_lines.len() - 1, kept_lines.join("\n"))
    };
    let next_start = (shown_end + 1).min(total_lines.max(1));
    let next_end = (next_start + 150).min(total_lines.max(next_start));
    let hint = format!(
        "Truncated to {TEAMWORK_READ_FILE_MAX_BYTES} bytes (lines {start_line}..={shown_end} of {total_lines}); pass args.start_line={next_start} and args.end_line={next_end} or use project_grep."
    );
    Ok(json!({
        "path": norm,
        "content": truncated_text,
        "bytes": bytes.len(),
        "start_line": start_line,
        "end_line": shown_end,
        "total_lines": total_lines,
        "truncated": true,
        "hint": hint,
    }))
}

fn ensure_write_claim(
    st: &mut RunState,
    caller: &str,
    norm_path: &str,
    explicit_task: Option<&str>,
) -> Result<String, String> {
    // Route edits directly to the active task owned by the same agent holding the claim,
    // avoiding self-claim conflicts when one agent owns multiple active tasks (#41).
    if let Some(existing) = st.claims.get(norm_path).cloned() {
        if existing.owner.eq_ignore_ascii_case(caller) {
            let active = st
                .task_index(&existing.task_id)
                .is_some_and(|i| st.tasks[i].status.holds_claims());
            if active {
                return Ok(existing.task_id);
            }
        }
        return Err(format!(
            "file claim conflict: '{}' is owned by task {} (owner: {}). Do not retry writing this path; ask @{} via board_post to update it or ask @coordinator to reassign/split ownership.",
            norm_path, existing.task_id, existing.owner, existing.owner
        ));
    }

    let task_id = resolve_caller_task_id(st, caller, explicit_task)?;
    let t_idx = st
        .task_index(&task_id)
        .ok_or_else(|| format!("unknown task '{task_id}'"))?;
    if !st.tasks[t_idx].owner.eq_ignore_ascii_case(caller) {
        return Err(format!(
            "file ownership error: task '{}' is owned by {}",
            task_id, st.tasks[t_idx].owner
        ));
    }
    if !st.tasks[t_idx].status.holds_claims() {
        return Err(format!("task '{}' is {}", task_id, st.tasks[t_idx].status.as_str()));
    }
    // Auto-claim onto the caller's active task when unclaimed.
    let ts = now_ms();
    let owner = st.tasks[t_idx].owner.clone();
    st.claims.insert(
        norm_path.to_string(),
        FileClaim {
            path: norm_path.to_string(),
            task_id: task_id.clone(),
            owner,
            claimed_at_ms: ts,
        },
    );
    if !st.tasks[t_idx].claimed_files.contains(&norm_path.to_string()) {
        st.tasks[t_idx].claimed_files.push(norm_path.to_string());
    }
    Ok(task_id)
}

fn record_task_file_mutation(st: &mut RunState, task_id: &str, norm_path: &str) {
    let ts = now_ms();
    if let Some(t_idx) = st.task_index(task_id) {
        if !st.tasks[t_idx].written_files.contains(&norm_path.to_string()) {
            st.tasks[t_idx].written_files.push(norm_path.to_string());
        }
        st.tasks[t_idx].last_edit_ms = ts;
        st.tasks[t_idx].updated_at_ms = ts;
        // Editing invalidates any prior playtest, sandbox, or Lune check.
        st.tasks[t_idx].last_playtest = None;
        st.tasks[t_idx].last_sandbox = None;
        st.tasks[t_idx].last_lune = None;
        st.visual_critique_blocks.remove(task_id);
        st.save_tasks_file();
    }
}

fn tool_project_write_file(
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let raw_path = args
        .get("path")
        .and_then(|v| v.as_str())
        .ok_or("project_write_file requires args.path")?;
    let content = args
        .get("content")
        .and_then(|v| v.as_str())
        .ok_or("project_write_file requires args.content")?;
    if content.len() > MAX_FILE_BYTES {
        return Err("content exceeds 1 MB".to_string());
    }
    let explicit_task = args.get("task_id").and_then(|v| v.as_str());

    let (project_dir, norm, task_id) = {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let pdir = st.project_dir.clone();
        let norm = normalize_rel_path(&pdir, raw_path, true)?;
        let tid = ensure_write_claim(&mut st, caller, &norm, explicit_task)?;
        (pdir, norm, tid)
    };

    let full = project_dir.join(&norm);
    if let Some(parent) = full.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create parent dir: {e}"))?;
    }
    let tmp = full.with_extension("openro-tmp");
    std::fs::write(&tmp, content.as_bytes()).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, &full).map_err(|e| e.to_string())?;

    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    record_task_file_mutation(&mut st, &task_id, &norm);
    Ok(json!({ "path": norm, "bytes": content.len(), "task_id": task_id }))
}

fn tool_project_edit_file(
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let raw_path = args
        .get("path")
        .and_then(|v| v.as_str())
        .ok_or("project_edit_file requires args.path")?;
    let edits: Vec<Value> = match args.get("edits").and_then(|v| v.as_array()) {
        Some(arr) if !arr.is_empty() => arr.clone(),
        Some(_) => return Err("project_edit_file requires non-empty args.edits".to_string()),
        None => {
            let old = args
                .get("old")
                .or_else(|| args.get("old_str"))
                .or_else(|| args.get("old_string"))
                .or_else(|| args.get("old_text"))
                .or_else(|| args.get("target"))
                .or_else(|| args.get("search"));
            let new = args
                .get("new")
                .or_else(|| args.get("new_str"))
                .or_else(|| args.get("new_string"))
                .or_else(|| args.get("new_text"))
                .or_else(|| args.get("replacement"))
                .or_else(|| args.get("replace"));
            match (old, new) {
                (Some(o), Some(n)) => vec![json!({ "old": o, "new": n })],
                _ => {
                    return Err(
                        "project_edit_file requires non-empty args.edits (or old_string/new_string)"
                            .to_string(),
                    )
                }
            }
        }
    };
    let explicit_task = args.get("task_id").and_then(|v| v.as_str());

    let (project_dir, norm, task_id) = {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let pdir = st.project_dir.clone();
        let norm = normalize_rel_path(&pdir, raw_path, true)?;
        let tid = ensure_write_claim(&mut st, caller, &norm, explicit_task)?;
        (pdir, norm, tid)
    };

    let full = project_dir.join(&norm);
    let mut text = std::fs::read_to_string(&full)
        .map_err(|_| format!("file '{norm}' does not exist or is not UTF-8"))?;
    for (i, e) in edits.iter().enumerate() {
        let old = e
            .get("old")
            .or_else(|| e.get("old_str"))
            .or_else(|| e.get("old_string"))
            .or_else(|| e.get("old_text"))
            .or_else(|| e.get("target"))
            .or_else(|| e.get("search"))
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .ok_or_else(|| format!("edit {}: old must be non-empty", i + 1))?;
        let new = e
            .get("new")
            .or_else(|| e.get("new_str"))
            .or_else(|| e.get("new_string"))
            .or_else(|| e.get("new_text"))
            .or_else(|| e.get("replacement"))
            .or_else(|| e.get("replace"))
            .and_then(|v| v.as_str())
            .ok_or_else(|| format!("edit {}: new must be text", i + 1))?;
        match text.matches(old).count() {
            1 => text = text.replacen(old, new, 1),
            0 => return Err(format!("edit {}: target text not found in '{norm}'", i + 1)),
            n => {
                return Err(format!(
                    "edit {}: target text appears {n} times in '{norm}'",
                    i + 1
                ))
            }
        }
    }
    if text.len() > MAX_FILE_BYTES {
        return Err("edited file exceeds 1 MB".to_string());
    }
    let tmp = full.with_extension("openro-tmp");
    std::fs::write(&tmp, text.as_bytes()).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, &full).map_err(|e| e.to_string())?;

    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    record_task_file_mutation(&mut st, &task_id, &norm);
    Ok(json!({ "path": norm, "edits": edits.len(), "bytes": text.len(), "task_id": task_id }))
}

fn tool_project_delete_file(
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let raw_path = args
        .get("path")
        .and_then(|v| v.as_str())
        .ok_or("project_delete_file requires args.path")?;
    let explicit_task = args.get("task_id").and_then(|v| v.as_str());

    let (project_dir, norm, task_id) = {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let pdir = st.project_dir.clone();
        let norm = normalize_rel_path(&pdir, raw_path, true)?;
        let tid = ensure_write_claim(&mut st, caller, &norm, explicit_task)?;
        (pdir, norm, tid)
    };
    let full = project_dir.join(&norm);
    if !full.exists() {
        return Err(format!("'{norm}' does not exist"));
    }
    if full.is_dir() {
        std::fs::remove_dir_all(&full).map_err(|e| e.to_string())?;
    } else {
        std::fs::remove_file(&full).map_err(|e| e.to_string())?;
    }
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    record_task_file_mutation(&mut st, &task_id, &norm);
    Ok(json!({ "path": norm, "deleted": true }))
}

fn tool_luau_check(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let path = args
        .get("path")
        .and_then(|v| v.as_str())
        .ok_or("luau_check requires args.path")?;
    let source = if let Some(s) = args.get("source").and_then(|v| v.as_str()) {
        s.to_string()
    } else {
        let norm = normalize_rel_path(&project_dir, path, false)?;
        std::fs::read_to_string(project_dir.join(&norm))
            .map_err(|e| format!("read '{norm}': {e}"))?
    };
    let rep = crate::luau_check::analyze_source(path, &source);
    Ok(rep.to_json())
}

fn tool_project_symbols(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let mut index = crate::projects::workspace_luau_symbols(&project_dir)?;
    if let Some(path) = args
        .get("path")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        let norm = normalize_rel_path(&project_dir, path, false)?;
        index.filter_by_path(&norm);
    }
    Ok(index.to_json())
}

fn tool_project_typecheck(handle: &Arc<RunHandle>) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let index = crate::projects::typecheck_project(&project_dir)?;
    Ok(index.to_json())
}

fn project_ref_for_run(handle: &Arc<RunHandle>) -> ProjectRef {
    let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let id = st
        .project_id
        .clone()
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| {
            st.project_dir
                .file_name()
                .and_then(|n| n.to_str())
                .map(projects::slug)
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| "project".to_string())
        });
    ProjectRef {
        id,
        dir: st.project_dir.clone(),
    }
}

fn reply_to_tool_result(res: Result<crate::project_api::Reply, crate::project_api::Reply>) -> Result<Value, String> {
    match res {
        Ok(rep) => {
            let v: Value = serde_json::from_slice(&rep.body)
                .unwrap_or_else(|_| json!({ "raw": String::from_utf8_lossy(&rep.body).into_owned() }));
            Ok(v)
        }
        Err(rep) => {
            let v: Value = serde_json::from_slice(&rep.body).unwrap_or(Value::Null);
            let msg = v
                .get("error")
                .and_then(|e| e.as_str())
                .map(String::from)
                .unwrap_or_else(|| String::from_utf8_lossy(&rep.body).trim().to_string());
            Err(msg)
        }
    }
}

fn tool_project_build(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let engine = args.get("engine").and_then(|v| v.as_str()).unwrap_or("auto");
    let out_rel = args.get("out").and_then(|v| v.as_str());
    projects::build(&project_dir, engine, out_rel)
}

fn tool_project_scene_get(handle: &Arc<RunHandle>) -> Result<Value, String> {
    let project_ref = project_ref_for_run(handle);
    projects::load_workspace_bundle(&project_ref.dir, &project_ref.id)
}

fn tool_project_scene_mutate(
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let explicit_task = args.get("task_id").and_then(|v| v.as_str());
    let project_ref = project_ref_for_run(handle);
    let terrain_only = args
        .get("ops")
        .and_then(|v| v.as_array())
        .is_some_and(|ops| {
            !ops.is_empty()
                && ops
                    .iter()
                    .all(|o| o.get("op").and_then(|k| k.as_str()) == Some("set_terrain"))
        });
    let claim_target = if terrain_only {
        crate::scene::TERRAIN_FILE_REL
    } else {
        crate::scene::SCENE_MODEL_REL
    };
    let task_id = {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        ensure_write_claim(&mut st, caller, claim_target, explicit_task)?
    };
    let mut res = crate::scene::mutate_scene(&project_ref.dir, &project_ref.id, args)?;
    let modified: Vec<String> = res
        .get("modified_files")
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        for f in &modified {
            record_task_file_mutation(&mut st, &task_id, f);
        }
    }
    if let Some(obj) = res.as_object_mut() {
        obj.insert("ok".into(), json!(true));
        obj.insert("task_id".into(), json!(task_id));
    }
    Ok(res)
}

fn resolve_gui_slug_from_args(args: &Value) -> Result<String, String> {
    let raw = args
        .get("slug")
        .and_then(|v| v.as_str())
        .map(String::from)
        .or_else(|| {
            args.pointer("/doc/name")
                .or_else(|| args.get("name"))
                .and_then(|v| v.as_str())
                .map(projects::slug)
        })
        .or_else(|| {
            args.get("preset")
                .and_then(|v| v.as_str())
                .map(projects::slug)
        })
        .unwrap_or_default();
    crate::gui_designer::validate_slug(&raw)
}

fn tool_gui_save(
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let explicit_task = args.get("task_id").and_then(|v| v.as_str());
    let slug = resolve_gui_slug_from_args(args)?;
    let rel_path = format!("{}/{slug}.screen.json", crate::gui_designer::UI_DIR_REL);
    let project_ref = project_ref_for_run(handle);
    let task_id = {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        ensure_write_claim(&mut st, caller, &rel_path, explicit_task)?
    };
    let mut res = crate::gui_designer::save_project_screen(&project_ref.dir, &slug, args)?;
    {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        record_task_file_mutation(&mut st, &task_id, &rel_path);
    }
    if let Some(obj) = res.as_object_mut() {
        obj.insert("ok".into(), json!(true));
        obj.insert("task_id".into(), json!(task_id));
    }
    Ok(res)
}

fn tool_gui_compile(
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let explicit_task = args.get("task_id").and_then(|v| v.as_str());
    let slug = resolve_gui_slug_from_args(args)?;
    let should_write = args.get("write").and_then(|v| v.as_bool()).unwrap_or(true);
    let out_rel = args
        .get("out_path")
        .and_then(|v| v.as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(String::from)
        .unwrap_or_else(|| {
            format!(
                "src/client/ui/{}.luau",
                crate::gui_designer::pascal_case_slug(&slug)
            )
        });
    let project_ref = project_ref_for_run(handle);
    let task_id = if should_write {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        Some(ensure_write_claim(&mut st, caller, &out_rel, explicit_task)?)
    } else {
        None
    };
    let mut res = crate::gui_designer::compile_project_screen(&project_ref.dir, &slug, args)?;
    if let Some(tid) = &task_id {
        let modified: Vec<String> = res
            .get("modified_files")
            .and_then(|v| v.as_array())
            .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
            .unwrap_or_default();
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        for f in &modified {
            record_task_file_mutation(&mut st, tid, f);
        }
        if let Some(obj) = res.as_object_mut() {
            obj.insert("task_id".into(), json!(tid));
        }
    }
    if let Some(obj) = res.as_object_mut() {
        obj.insert("ok".into(), json!(true));
    }
    Ok(res)
}

fn parse_format_paths_arg(args: &Value) -> Result<Option<Vec<String>>, String> {
    match args.get("paths") {
        Some(Value::Array(arr)) => {
            if arr.is_empty() {
                return Ok(None);
            }
            let mut out = Vec::with_capacity(arr.len());
            for item in arr {
                let s = item.as_str().ok_or("args.paths entries must be strings")?;
                out.push(s.to_string());
            }
            Ok(Some(out))
        }
        Some(Value::Null) | None => match args.get("path") {
            None | Some(Value::Null) => Ok(None),
            Some(Value::String(s)) => {
                let t = s.trim();
                if t.is_empty() {
                    Ok(None)
                } else {
                    Ok(Some(vec![t.to_string()]))
                }
            }
            Some(_) => Err("args.path must be a string".to_string()),
        },
        Some(_) => Err("args.paths must be an array of strings".to_string()),
    }
}

fn is_luau_file_path(path: &Path) -> bool {
    path.extension()
        .and_then(|e| e.to_str())
        .is_some_and(|e| e.eq_ignore_ascii_case("luau") || e.eq_ignore_ascii_case("lua"))
}

fn collect_dir_luau_files(
    root_canon: &Path,
    dir: &Path,
    out: &mut Vec<String>,
) -> Result<(), String> {
    let entries = std::fs::read_dir(dir).map_err(|e| format!("read dir {}: {e}", dir.display()))?;
    let mut children: Vec<PathBuf> = entries.filter_map(Result::ok).map(|e| e.path()).collect();
    children.sort();
    for path in children {
        let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if matches!(name, ".git" | ".openro" | "build") {
            continue;
        }
        let Ok(canon) = path.canonicalize() else {
            continue;
        };
        if !canon.starts_with(root_canon) {
            continue;
        }
        if canon.is_dir() {
            collect_dir_luau_files(root_canon, &canon, out)?;
        } else if canon.is_file() && is_luau_file_path(&canon) {
            if let Ok(rel) = canon.strip_prefix(root_canon) {
                let rel_s = rel.to_string_lossy().replace('\\', "/");
                if !rel_s.is_empty() && !out.contains(&rel_s) {
                    out.push(rel_s);
                }
            }
        }
    }
    Ok(())
}

fn find_conflicting_subclaim(st: &RunState, caller: &str, dir_rel: &str) -> Option<String> {
    let prefix = format!("{dir_rel}/");
    st.claims
        .values()
        .find(|oc| !oc.owner.eq_ignore_ascii_case(caller) && oc.path.starts_with(&prefix))
        .map(|oc| {
            format!(
                "file claim conflict: directory '{dir_rel}' contains '{}' owned by task {} (owner: {}). Target only your owned files instead of the shared directory, or ask @coordinator to coordinate.",
                oc.path, oc.task_id, oc.owner
            )
        })
}

fn caller_owns_format_path(st: &RunState, caller: &str, norm: &str) -> Result<String, String> {
    let is_dir = st.project_dir.join(norm).is_dir();
    if let Some(c) = st.claims.get(norm) {
        if !c.owner.eq_ignore_ascii_case(caller) {
            return Err(format!(
                "file claim conflict: '{norm}' is owned by task {} (owner: {}). Do not retry writing this path; ask @{} via board_post or @coordinator before modifying it.",
                c.task_id, c.owner, c.owner
            ));
        }
        if st
            .task_index(&c.task_id)
            .is_some_and(|i| st.tasks[i].owner.eq_ignore_ascii_case(caller) && st.tasks[i].status.holds_claims())
        {
            if is_dir {
                if let Some(err) = find_conflicting_subclaim(st, caller, norm) {
                    return Err(err);
                }
            }
            return Ok(c.task_id.clone());
        }
    }

    for c in st.claims.values() {
        if norm.starts_with(&format!("{}/", c.path)) {
            if !c.owner.eq_ignore_ascii_case(caller) {
                return Err(format!(
                    "file claim conflict: '{norm}' is under '{}' owned by task {} (owner: {}). Do not retry writing this path; ask @{} via board_post or @coordinator before modifying it.",
                    c.path, c.task_id, c.owner, c.owner
                ));
            }
            if st
                .task_index(&c.task_id)
                .is_some_and(|i| st.tasks[i].owner.eq_ignore_ascii_case(caller) && st.tasks[i].status.holds_claims())
            {
                if is_dir {
                    if let Some(err) = find_conflicting_subclaim(st, caller, norm) {
                        return Err(err);
                    }
                }
                return Ok(c.task_id.clone());
            }
        }
    }

    for t in &st.tasks {
        if t.owner.eq_ignore_ascii_case(caller)
            && t.status.holds_claims()
            && t.claimed_files.iter().any(|f| f == norm)
        {
            if is_dir {
                if let Some(err) = find_conflicting_subclaim(st, caller, norm) {
                    return Err(err);
                }
            }
            return Ok(t.id.clone());
        }
    }

    Err(format!(
        "file ownership error: '{norm}' is not claimed by any active task owned by {caller}; claim it first with claim_files"
    ))
}

struct ScopedFormatPlan {
    project_dir: PathBuf,
    targets: Vec<String>,
    owned_files: Vec<(String, String)>,
}

fn push_scoped_owned_file(
    targets: &mut Vec<String>,
    owned_files: &mut Vec<(String, String)>,
    task_id: &str,
    rel: String,
    also_add_target: bool,
) {
    if !owned_files.iter().any(|(_, p)| p == &rel) {
        owned_files.push((task_id.to_string(), rel.clone()));
    }
    if also_add_target && !targets.contains(&rel) {
        targets.push(rel);
    }
}

fn prepare_scoped_format_plan(
    handle: &Arc<RunHandle>,
    caller: &str,
    requested: Option<&[String]>,
) -> Result<ScopedFormatPlan, String> {
    let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    let project_dir = st.project_dir.clone();
    let root_canon = project_dir
        .canonicalize()
        .map_err(|e| format!("project folder {}: {e}", project_dir.display()))?;
    let mut targets: Vec<String> = Vec::new();
    let mut owned_files: Vec<(String, String)> = Vec::new();

    if let Some(list) = requested.filter(|l| !l.is_empty()) {
        for raw in list {
            if raw.chars().any(|c| c.is_control()) {
                return Err("format path cannot contain control characters".to_string());
            }
            let trimmed = raw.trim();
            if trimmed.starts_with('-') {
                return Err(format!("invalid format path '{trimmed}'"));
            }
            let norm = normalize_rel_path(&project_dir, raw, true)?;
            if norm.starts_with('-') {
                return Err(format!("invalid format path '{norm}'"));
            }
            let task_id = caller_owns_format_path(&st, caller, &norm)?;
            let full = project_dir.join(&norm);
            if !full.exists() {
                return Err(format!("format target '{norm}' does not exist"));
            }
            let canon = full
                .canonicalize()
                .map_err(|e| format!("format target '{norm}': {e}"))?;
            if !canon.starts_with(&root_canon) {
                return Err(format!("path '{norm}' must stay inside the project folder"));
            }
            if canon.is_dir() {
                if !targets.contains(&norm) {
                    targets.push(norm);
                }
                let mut dir_files = Vec::new();
                collect_dir_luau_files(&root_canon, &canon, &mut dir_files)?;
                for f in dir_files {
                    if st
                        .claims
                        .get(&f)
                        .is_some_and(|c| !c.owner.eq_ignore_ascii_case(caller))
                    {
                        continue;
                    }
                    push_scoped_owned_file(&mut targets, &mut owned_files, &task_id, f, false);
                }
            } else {
                if !is_luau_file_path(&canon) {
                    return Err(format!(
                        "format target '{norm}' must be a directory or a .luau/.lua file"
                    ));
                }
                push_scoped_owned_file(&mut targets, &mut owned_files, &task_id, norm, true);
            }
        }
        return Ok(ScopedFormatPlan {
            project_dir,
            targets,
            owned_files,
        });
    }

    // Default when args.paths is omitted: format only existing .luau/.lua files owned by caller.
    let mut candidate_claims: Vec<(String, String)> = Vec::new();
    for t in &st.tasks {
        if t.owner.eq_ignore_ascii_case(caller) && t.status.holds_claims() {
            for f in &t.claimed_files {
                if !candidate_claims.iter().any(|(_, p)| p == f) {
                    candidate_claims.push((t.id.clone(), f.clone()));
                }
            }
        }
    }
    for c in st.claims.values() {
        if c.owner.eq_ignore_ascii_case(caller)
            && st
                .task_index(&c.task_id)
                .is_some_and(|i| st.tasks[i].owner.eq_ignore_ascii_case(caller) && st.tasks[i].status.holds_claims())
            && !candidate_claims.iter().any(|(_, p)| p == &c.path)
        {
            candidate_claims.push((c.task_id.clone(), c.path.clone()));
        }
    }

    let mut saw_claimed_luau = false;
    for (tid, cp) in candidate_claims {
        if cp.starts_with('-') || cp == "openro.project.json" {
            continue;
        }
        if st
            .claims
            .get(&cp)
            .is_some_and(|c| !c.owner.eq_ignore_ascii_case(caller))
        {
            continue;
        }
        let Ok(norm) = normalize_rel_path(&project_dir, &cp, true) else {
            continue;
        };
        let full = project_dir.join(&norm);
        if !full.exists() {
            if is_luau_file_path(Path::new(&norm)) {
                saw_claimed_luau = true;
            }
            continue;
        }
        let Ok(canon) = full.canonicalize() else {
            continue;
        };
        if !canon.starts_with(&root_canon) {
            continue;
        }
        if canon.is_file() {
            if is_luau_file_path(&canon) {
                saw_claimed_luau = true;
                push_scoped_owned_file(&mut targets, &mut owned_files, &tid, norm, true);
            }
        } else if canon.is_dir() && find_conflicting_subclaim(&st, caller, &norm).is_none() {
            let mut dir_files = Vec::new();
            if collect_dir_luau_files(&root_canon, &canon, &mut dir_files).is_ok() {
                for f in dir_files {
                    if st
                        .claims
                        .get(&f)
                        .is_some_and(|c| !c.owner.eq_ignore_ascii_case(caller))
                    {
                        continue;
                    }
                    saw_claimed_luau = true;
                    push_scoped_owned_file(&mut targets, &mut owned_files, &tid, f, true);
                }
            }
        }
    }

    if targets.is_empty() {
        if saw_claimed_luau {
            return Err(format!(
                "claimed .luau/.lua files for '{caller}' do not exist on disk yet"
            ));
        }
        return Err(format!(
            "no claimed .luau/.lua files owned by '{caller}'; write or claim a .luau/.lua file first"
        ));
    }

    Ok(ScopedFormatPlan {
        project_dir,
        targets,
        owned_files,
    })
}

fn record_formatted_owned_files(handle: &Arc<RunHandle>, caller: &str, plan: &ScopedFormatPlan) {
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    for (task_id, rel_path) in &plan.owned_files {
        let can_record = st
            .task_index(task_id)
            .is_some_and(|i| st.tasks[i].owner.eq_ignore_ascii_case(caller) && st.tasks[i].status.holds_claims());
        if can_record {
            record_task_file_mutation(&mut st, task_id, rel_path);
        }
    }
}

fn tool_project_format(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let requested = parse_format_paths_arg(args)?;
    let plan = prepare_scoped_format_plan(handle, caller, requested.as_deref())?;
    let res = projects::format_project(&plan.project_dir, Some(&plan.targets))?;
    if res.get("formatted").and_then(Value::as_bool) == Some(true) {
        record_formatted_owned_files(handle, caller, &plan);
    }
    Ok(res)
}

fn tool_evidence_record(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::study_check::record_evidence(&project_dir, args).map_err(|e| e.message)
}

fn tool_evidence_list(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let filter = crate::study_check::EvidenceFilter {
        confidence: args
            .get("confidence")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(String::from),
        kind: args
            .get("kind")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(String::from),
        source: args
            .get("source")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(String::from),
        limit: args.get("limit").and_then(Value::as_u64).map(|n| n as usize),
    };
    crate::study_check::list_evidence(&project_dir, &filter).map_err(|e| e.message)
}

fn tool_unknown_add(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::study_check::add_unknown(&project_dir, args).map_err(|e| e.message)
}

fn tool_unknown_update(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let id = args
        .get("id")
        .or_else(|| args.get("unknown_id"))
        .and_then(Value::as_str)
        .unwrap_or("");
    crate::study_check::update_unknown(&project_dir, id, args).map_err(|e| e.message)
}

fn tool_unknowns_list(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let opt = |k: &str| {
        args.get(k)
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
    };
    crate::study_check::list_unknowns(&project_dir, opt("status"), opt("severity"), opt("domain"))
        .map_err(|e| e.message)
}

fn tool_mechanics_check(handle: &Arc<RunHandle>, args: &Value) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let path = args.get("path").and_then(Value::as_str);
    let strict = match args.get("strict") {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(_) => return Err("mechanics_check args.strict must be a boolean".to_string()),
    };
    crate::study_check::check_mechanics(&project_dir, path, strict).map_err(|e| e.message)
}

fn tool_study_status(handle: &Arc<RunHandle>) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    crate::study_check::study_status(&project_dir).map_err(|e| e.message)
}

/// True when a failed `project_check` has no analyzer or selene fault and every
/// stylua diff is in a file outside `claimed`.
fn only_unclaimed_format_diffs(check: &Value, claimed: &[&str]) -> bool {
    check.pointer("/luau/passed") == Some(&Value::Bool(true))
        && check.pointer("/selene/passed") == Some(&Value::Bool(true))
        && check.pointer("/stylua/stdout").and_then(Value::as_str).is_some_and(|out| {
            out.contains("Diff in ") && !claimed.iter().any(|path| out.contains(&format!("Diff in {path}")))
        })
}

fn tool_project_check(handle: &Arc<RunHandle>, caller: &str, args: &Value) -> Result<Value, String> {
    let format = match args.get("format") {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(_) => return Err("project_check args.format must be a boolean".to_string()),
    };
    let force = match args.get("force") {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(_) => return Err("project_check args.force must be a boolean".to_string()),
    };
    let requested = parse_format_paths_arg(args)?;
    if !format {
        let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
        return projects::check_project_with_full_options(
            &project_dir,
            false,
            requested.as_deref(),
            force,
        );
    }
    let plan = prepare_scoped_format_plan(handle, caller, requested.as_deref())?;
    let res = projects::check_project_with_full_options(
        &plan.project_dir,
        true,
        Some(&plan.targets),
        force,
    )?;
    if res.get("formatted").and_then(Value::as_bool) == Some(true) {
        record_formatted_owned_files(handle, caller, &plan);
    }
    Ok(res)
}

fn tool_project_run_lune(
    handle: &Arc<RunHandle>,
    agent_name: &str,
    args: &Value,
) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let script = args
        .get("script")
        .or_else(|| args.get("path"))
        .and_then(|v| v.as_str())
        .ok_or("project_run_lune requires args.script")?;
    let run_args: Vec<String> = args
        .get("args")
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    let timeout = args.get("timeout_secs").and_then(|v| v.as_u64()).unwrap_or(30);
    let res = projects::run_lune(&project_dir, script, &run_args, timeout)?;
    let passed = res.get("passed").and_then(|v| v.as_bool()).unwrap_or(false);
    let norm_script = res
        .get("script")
        .and_then(|v| v.as_str())
        .unwrap_or(script)
        .to_string();
    let explicit_tid = args.get("task_id").and_then(|v| v.as_str()).map(String::from);
    {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let target_tid = explicit_tid
            .or_else(|| {
                st.tasks
                    .iter()
                    .find(|t| {
                        t.status == TaskStatus::AwaitingVerification
                            && t.verifier.eq_ignore_ascii_case(agent_name)
                            && (t.claimed_files.iter().any(|f| f == &norm_script)
                                || t.written_files.iter().any(|f| f == &norm_script))
                    })
                    .map(|t| t.id.clone())
            })
            .or_else(|| {
                st.tasks
                    .iter()
                    .find(|t| {
                        t.status == TaskStatus::AwaitingVerification
                            && t.verifier.eq_ignore_ascii_case(agent_name)
                    })
                    .map(|t| t.id.clone())
            })
            .or_else(|| {
                st.agent_index(agent_name)
                    .and_then(|i| st.roster[i].current_task_id.clone())
            });
        if let Some(tid) = target_tid {
            if let Some(t_idx) = st.task_index(&tid) {
                st.tasks[t_idx].last_lune = Some(LuneCheckRecord {
                    passed,
                    script: norm_script,
                    at_ms: now_ms(),
                });
                st.save_tasks_file();
            }
        }
    }
    Ok(res)
}

fn normalize_manifest_patch_aliases(patch: &mut Value) {
    let Some(obj) = patch.as_object_mut() else {
        return;
    };
    obj.remove("task_id");
    if let Some(arr) = obj.get_mut("products").and_then(|v| v.as_array_mut()) {
        for item in arr.iter_mut() {
            let Some(p) = item.as_object_mut() else {
                continue;
            };
            let missing_key = p
                .get("key")
                .and_then(|k| k.as_str())
                .is_none_or(|s| s.trim().is_empty());
            if missing_key {
                if let Some(id_val) = p.remove("id") {
                    if let Some(id_str) = id_val.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                        p.insert("key".into(), json!(id_str));
                    }
                }
            }
        }
    }
}

fn tool_project_update_manifest(
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let current = projects::manifest(&project_dir)?;
    let mut patch = args.get("patch").unwrap_or(args).clone();
    normalize_manifest_patch_aliases(&mut patch);
    // Agents can never self-approve product prices (`allow_price_approval = false`).
    let merged = projects::merge_manifest_for_actor(&current, &patch, false)?;
    projects::write_manifest(&project_dir, &merged)?;

    let explicit_task = args.get("task_id").and_then(|v| v.as_str());
    let mut recorded_task_id: Option<String> = None;
    {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        if let Ok(tid) = resolve_caller_task_id(&st, caller, explicit_task) {
            let can_record = st
                .task_index(&tid)
                .is_some_and(|i| st.tasks[i].owner.eq_ignore_ascii_case(caller) && st.tasks[i].status.holds_claims());
            if can_record {
                record_task_file_mutation(&mut st, &tid, "openro.project.json");
                recorded_task_id = Some(tid);
            }
        }
    }
    Ok(json!({ "ok": true, "manifest": merged, "task_id": recorded_task_id }))
}

fn tool_project_sync(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
    agent_name: &str,
    gen: u64,
    args: &Value,
) -> Result<Value, String> {
    let project_ref = project_ref_for_run(handle);
    let task_id = args.get("task_id").and_then(|v| v.as_str()).map(String::from);
    let prune = args.get("prune").and_then(|v| v.as_bool()).unwrap_or(false);
    let dry_run = args.get("dry_run").and_then(|v| v.as_bool()).unwrap_or(false);

    let _lease = mgr
        .studio_lease
        .acquire(agent_name, task_id, "sync", || is_cancelled(handle, agent_name, gen))?;
    handle.notify_all();
    crate::project_api::ensure_studio_place_open_for_dir(
        shared,
        &project_ref.id,
        &project_ref.dir,
        args,
    );
    let res = reply_to_tool_result(crate::studio_sync::run(shared, &project_ref, prune, dry_run));
    drop(_lease);
    handle.notify_all();
    res
}

fn tool_project_sync_pull(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
    agent_name: &str,
    gen: u64,
    args: &Value,
) -> Result<Value, String> {
    let project_ref = project_ref_for_run(handle);
    let task_id = args.get("task_id").and_then(|v| v.as_str()).map(String::from);
    let dry_run = args.get("dry_run").and_then(|v| v.as_bool()).unwrap_or(false);

    let _lease = mgr
        .studio_lease
        .acquire(agent_name, task_id, "sync_pull", || is_cancelled(handle, agent_name, gen))?;
    handle.notify_all();
    crate::project_api::ensure_studio_place_open_for_dir(
        shared,
        &project_ref.id,
        &project_ref.dir,
        args,
    );
    let reply = if dry_run {
        crate::studio_sync::pull_diff(shared, &project_ref)
    } else {
        crate::studio_sync::pull_apply(shared, &project_ref, args)
    };
    let res = reply_to_tool_result(reply);
    drop(_lease);
    handle.notify_all();
    res
}

fn tool_sandbox_playtest(handle: &Arc<RunHandle>, agent_name: &str, args: &Value) -> Result<Value, String> {
    let (project_dir, target_task_id) = {
        let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let tid = args
            .get("task_id")
            .and_then(|v| v.as_str())
            .map(String::from)
            .or_else(|| {
                st.tasks
                    .iter()
                    .find(|t| t.status == TaskStatus::AwaitingVerification && t.verifier.eq_ignore_ascii_case(agent_name))
                    .map(|t| t.id.clone())
            })
            .or_else(|| {
                st.agent_index(agent_name)
                    .and_then(|i| st.roster[i].current_task_id.clone())
            });
        (st.project_dir.clone(), tid)
    };
    let mut val = crate::sandbox::run_project_sandbox(&project_dir, args)?;
    let at_ms = now_ms();
    let run_id = val["run_id"].as_str().unwrap_or("").to_string();
    let passed = val["passed"].as_bool().unwrap_or(false);
    let error_count = val["error_count"]
        .as_u64()
        .or_else(|| {
            val.pointer("/console/errors")
                .and_then(Value::as_array)
                .map(|a| a.len() as u64)
        })
        .unwrap_or(0) as usize;
    let core_loop_all_passed = val["core_loop"]["all_passed"].as_bool().unwrap_or(false);
    let hud_passed = val
        .pointer("/core_loop/hud/passed")
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let has_client_ui = val
        .pointer("/interactive_audit/has_client_ui_scripts")
        .and_then(Value::as_bool)
        .unwrap_or_else(|| {
            val.pointer("/core_loop/hud/tested")
                .and_then(Value::as_bool)
                .unwrap_or(false)
        });
    let spatial_audit_passed = val
        .pointer("/spatial_audit/passed")
        .and_then(Value::as_bool)
        .unwrap_or(true);
    let unwired_prompts = val
        .pointer("/interactive_audit/unwired_prompts")
        .and_then(Value::as_array)
        .map(|a| a.len())
        .unwrap_or(0);
    let interactive_passed = val
        .pointer("/interactive_audit/passed")
        .and_then(Value::as_bool)
        .unwrap_or(true);
    if let Some(tid) = &target_task_id {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(t_idx) = st.task_index(tid) {
            st.tasks[t_idx].last_sandbox = Some(SandboxRecord {
                at_ms,
                run_id,
                passed,
                error_count,
                core_loop_all_passed,
                hud_passed,
                has_client_ui,
                spatial_audit_passed,
                unwired_prompts,
                interactive_passed,
            });
            st.save_tasks_file();
        }
        if let Some(obj) = val.as_object_mut() {
            obj.insert("task_id".to_string(), json!(tid));
        }
    }
    Ok(val)
}

fn tool_project_playtest(
    shared: &Arc<Shared>,
    mgr: &Arc<TeamworkManager>,
    handle: &Arc<RunHandle>,
    agent_name: &str,
    gen: u64,
    args: &Value,
) -> Result<Value, String> {
    let (project_ref, target_task_id) = {
        let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let tid = args
            .get("task_id")
            .and_then(|v| v.as_str())
            .map(String::from)
            .or_else(|| {
                st.tasks
                    .iter()
                    .find(|t| t.status == TaskStatus::AwaitingVerification && t.verifier.eq_ignore_ascii_case(agent_name))
                    .map(|t| t.id.clone())
            })
            .or_else(|| {
                st.agent_index(agent_name)
                    .and_then(|i| st.roster[i].current_task_id.clone())
            });
        let id = st
            .project_id
            .clone()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| {
                st.project_dir
                    .file_name()
                    .and_then(|n| n.to_str())
                    .map(projects::slug)
                    .filter(|s| !s.is_empty())
                    .unwrap_or_else(|| "project".to_string())
            });
        (ProjectRef { id, dir: st.project_dir.clone() }, tid)
    };

    let _lease = mgr.studio_lease.acquire(
        agent_name,
        target_task_id.clone(),
        "playtest",
        || is_cancelled(handle, agent_name, gen),
    )?;
    handle.notify_all();
    crate::project_api::ensure_studio_place_open_for_dir(
        shared,
        &project_ref.id,
        &project_ref.dir,
        args,
    );

    let mut pt_req = json!({
        "sync_first": args.get("sync_first").and_then(|v| v.as_bool()).unwrap_or(true),
    });
    for k in [
        "mode",
        "settle_ms",
        "checks",
        "screenshots",
        "allow_errors",
        "suite",
        "build_id",
        "require_core_loop",
        "force",
    ] {
        if let Some(v) = args.get(k) {
            pt_req[k] = v.clone();
        }
    }
    let res = reply_to_tool_result(crate::playtest::run(shared, &project_ref, &pt_req));
    drop(_lease);
    handle.notify_all();

    let val = res?;
    let pt_id = val["run_id"].as_str().unwrap_or("").to_string();
    let mut errors: Vec<String> = val["console"]["errors"]
        .as_array()
        .map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default();
    if let Some(tail) = val["console"]["tail"].as_array() {
        for line in tail.iter().filter_map(|v| v.as_str()) {
            let low = line.to_ascii_lowercase();
            if !low.contains("0 errors")
                && !low.contains("no errors")
                && !low.contains("without errors")
                && (low.contains("save failed:") || low.contains("bindtoclose was never bound"))
                && !errors.iter().any(|e| e == line)
            {
                errors.push(line.to_string());
            }
        }
    }
    let passed = val["passed"].as_bool().unwrap_or(false) && errors.is_empty();
    let summary = if passed {
        "Playtest passed with 0 console errors".to_string()
    } else if !errors.is_empty() {
        format!("Playtest failed with {} console error(s): {}", errors.len(), errors.join("; "))
    } else {
        "Playtest checks failed".to_string()
    };

    let at_ms = now_ms();
    if let Some(tid) = &target_task_id {
        let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(t_idx) = st.task_index(tid) {
            st.tasks[t_idx].last_playtest = Some(PlaytestCheckRecord {
                passed,
                console_errors: errors.len(),
                run_id: Some(pt_id.clone()),
                summary: summary.clone(),
                at_ms,
            });
            st.save_tasks_file();
        }
    }
    let mut out = json!({
        "ok": true,
        "run_id": pt_id,
        "task_id": target_task_id,
        "passed": passed,
        "console": { "errors": errors },
        "report": val.get("report").cloned().unwrap_or(Value::Null),
        "summary": summary,
    });
    for extra in [
        "evidence_id",
        "kept",
        "cached",
        "core_loop",
        "blank_screenshots",
        "visual_likeness",
    ] {
        if let Some(v) = val.get(extra) {
            if !v.is_null() {
                out[extra] = v.clone();
            }
        }
    }
    Ok(out)
}

fn collect_generated_asset_paths(tool: &str, res: &Value) -> Vec<String> {
    let mut raw = Vec::new();
    let push_str = |vec: &mut Vec<String>, v: Option<&str>| {
        if let Some(s) = v.map(str::trim).filter(|s| !s.is_empty()) {
            vec.push(s.to_string());
        }
    };
    match tool {
        "mesh_generate"
        | "blender_generate"
        | "blender_build_map"
        | "blender_session_exec"
        | "blender_session_export"
        | "polyhaven_import"
        | "vfx_flipbook_generate"
        | "pbr_material_generate" => {
            if let Some(arr) = res.get("project_files").and_then(Value::as_array) {
                for item in arr {
                    push_str(&mut raw, item.as_str());
                }
            }
            // Textures: PBR returns a `maps` object, VFX a single `path`.
            for item in res.get("maps").and_then(Value::as_object).into_iter().flat_map(|m| m.values()) {
                push_str(&mut raw, item.as_str());
            }
            if tool == "vfx_flipbook_generate" {
                push_str(&mut raw, res.get("path").and_then(Value::as_str));
            }
            push_str(&mut raw, res.get("project_manifest").and_then(Value::as_str));
            push_str(&mut raw, res.get("manifest_path").and_then(Value::as_str));
            push_str(&mut raw, res.get("luau_module").and_then(Value::as_str));
            push_str(&mut raw, res.get("map_kit_manifest").and_then(Value::as_str));
            push_str(
                &mut raw,
                res.pointer("/asset_ids_luau/path").and_then(Value::as_str),
            );
        }
        "audio_generate" | "sfx_pack_use" | "music_import" => {
            push_str(&mut raw, res.get("project_path").and_then(Value::as_str));
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
        }
        "image_process" => {
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
            push_str(&mut raw, res.get("slices_updated").and_then(Value::as_str));
            raw.push("art/ART-LOG.jsonl".to_string());
        }
        "art_pack_card" => {
            for ptr in ["/art/path", "/icon/path", "/full/path", "/contact_sheet/path"] {
                push_str(&mut raw, res.pointer(ptr).and_then(Value::as_str));
            }
            raw.push("art/ART-LOG.jsonl".to_string());
        }
        "ui_kit_generate" => {
            push_str(&mut raw, res.get("sheet_path").and_then(Value::as_str));
            push_str(&mut raw, res.get("slices_json").and_then(Value::as_str));
            push_str(&mut raw, res.pointer("/saved_screen/path").and_then(Value::as_str));
            if let Some(arr) = res.get("sliced").and_then(Value::as_array) {
                for item in arr {
                    push_str(&mut raw, item.get("path").and_then(Value::as_str));
                }
            }
            raw.push("art/ART-LOG.jsonl".to_string());
        }
        "sheet_from_art" => {
            push_str(&mut raw, res.get("sheet_path").and_then(Value::as_str));
            push_str(&mut raw, res.get("receipt_path").and_then(Value::as_str));
        }
        "asset_forge_autoproduce" => {
            push_str(&mut raw, res.get("sheetPath").and_then(Value::as_str));
            push_str(&mut raw, res.get("meshPath").and_then(Value::as_str));
            push_str(&mut raw, res.get("robloxMeshPath").and_then(Value::as_str));
            push_str(&mut raw, res.get("texturePath").and_then(Value::as_str));
            push_str(&mut raw, res.get("previewPath").and_then(Value::as_str));
            push_str(&mut raw, res.pointer("/parity/comparePath").and_then(Value::as_str));
        }
        "assets_codegen" | "products_codegen" => {
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
        }
        "liveops_remote_config_push" => {
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
            if res.get("luau_written").and_then(Value::as_bool) == Some(true) {
                push_str(&mut raw, res.get("luau_path").and_then(Value::as_str));
            }
        }
        "world_kit_generate" => {
            if let Some(arr) = res.get("files").and_then(Value::as_array) {
                for p in arr {
                    push_str(&mut raw, p.as_str());
                }
            }
        }
        "terrain_sculpt"
        | "scene_graph_plan"
        | "custom_characters_compile"
        | "project_packages_install"
        | "ui_kit_scaffold" => {
            push_str(&mut raw, res.get("script_path").and_then(Value::as_str));
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
            if let Some(arr) = res.get("files").and_then(Value::as_array) {
                for p in arr {
                    push_str(&mut raw, p.as_str());
                }
            }
        }
        "anime_face_generate" => {
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
        }
        "liveops_telemetry_codegen" => {
            if let Some(arr) = res.get("files").and_then(Value::as_array) {
                for p in arr {
                    push_str(&mut raw, p.as_str());
                }
            }
        }
        "assets_upload" => {
            if res.pointer("/summary/dry_run").and_then(Value::as_bool) != Some(true) {
                raw.push("assets.lock.json".to_string());
                push_str(
                    &mut raw,
                    res.pointer("/summary/asset_ids_luau/path")
                        .and_then(Value::as_str),
                );
            }
        }
        "assets_moderation_poll" => {
            if res.get("polled").and_then(Value::as_u64).unwrap_or(0) > 0 {
                raw.push("assets.lock.json".to_string());
                push_str(
                    &mut raw,
                    res.pointer("/asset_ids_luau/path")
                        .and_then(Value::as_str),
                );
            }
        }
        "studio_verify_device" => {
            push_str(&mut raw, res.get("screenshot_path").and_then(Value::as_str));
        }
        "studio_verify_audio" | "studio_verify_ui_craft" => {
            push_str(&mut raw, res.get("report_path").and_then(Value::as_str));
        }
        "products_sync" => {
            if res.get("dry_run").and_then(Value::as_bool) != Some(true) {
                raw.push("openro.project.json".to_string());
                push_str(
                    &mut raw,
                    res.pointer("/product_ids_luau/path")
                        .and_then(Value::as_str),
                );
            }
        }
        "assets_authorise" => {
            raw.push("openro.project.json".to_string());
        }
        "creator_hub_setup" => {
            if !is_action_required_value(res)
                && (res.get("universeId").is_some_and(|v| !v.is_null())
                    || res.get("placeId").is_some_and(|v| !v.is_null()))
            {
                raw.push("openro.project.json".to_string());
            }
        }
        "art_generate" => {
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
            push_str(&mut raw, res.get("meta_path").and_then(Value::as_str));
            raw.push("art/ART-LOG.jsonl".to_string());
        }
        "r15_clothing_generate" | "generate_r15_clothing" | "clothing_generate" => {
            push_str(&mut raw, res.get("shirt_path").and_then(Value::as_str));
            push_str(&mut raw, res.get("pants_path").and_then(Value::as_str));
        }
        "adapter_invoke" => {
            push_str(&mut raw, res.pointer("/result/path").and_then(Value::as_str));
            push_str(&mut raw, res.get("path").and_then(Value::as_str));
        }
        _ => {}
    }
    raw
}

fn record_generated_asset_files(
    handle: &Arc<RunHandle>,
    caller: &str,
    tool: &str,
    args: &Value,
    res: &Value,
) {
    let raw_paths = collect_generated_asset_paths(tool, res);
    if raw_paths.is_empty() {
        return;
    }
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let keep = projects::filter_unignored_rel_paths(&project_dir, &raw_paths);
    if keep.is_empty() {
        return;
    }
    let explicit_task = args.get("task_id").and_then(Value::as_str);
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    if let Ok(tid) = resolve_caller_task_id(&st, caller, explicit_task) {
        let can_record = st
            .task_index(&tid)
            .is_some_and(|i| st.tasks[i].owner.eq_ignore_ascii_case(caller) && st.tasks[i].status.holds_claims());
        if can_record {
            for rel in keep {
                record_task_file_mutation(&mut st, &tid, &rel);
            }
        }
    }
}

fn teamwork_forge_manager() -> &'static std::sync::Mutex<crate::asset_forge::ForgeManager> {
    crate::asset_forge::forge_manager()
}

// ---------------------------------------------------------------------------
// Built-in Pure-Rust Roblox Classic 585x559 R15 Shirt & Pants Generator
// ---------------------------------------------------------------------------

const R15_CLOTHING_W: u32 = 585;
const R15_CLOTHING_H: u32 = 559;

struct RgbaCanvas {
    w: u32,
    h: u32,
    pixels: Vec<[u8; 4]>,
}

impl RgbaCanvas {
    fn new(w: u32, h: u32) -> Self {
        Self {
            w,
            h,
            pixels: vec![[0, 0, 0, 0]; (w as usize) * (h as usize)],
        }
    }

    fn set(&mut self, x: i32, y: i32, c: [u8; 4]) {
        if x < 0 || y < 0 || x >= self.w as i32 || y >= self.h as i32 {
            return;
        }
        self.pixels[(y as usize) * (self.w as usize) + (x as usize)] = c;
    }

    fn fill_rect(&mut self, x: i32, y: i32, w: i32, h: i32, c: [u8; 4]) {
        if w <= 0 || h <= 0 {
            return;
        }
        let x0 = x.max(0);
        let y0 = y.max(0);
        let x1 = (x + w).min(self.w as i32);
        let y1 = (y + h).min(self.h as i32);
        for py in y0..y1 {
            let row = (py as usize) * (self.w as usize);
            for px in x0..x1 {
                self.pixels[row + (px as usize)] = c;
            }
        }
    }

    fn fill_vgrad(&mut self, x: i32, y: i32, w: i32, h: i32, top: [u8; 4], bottom: [u8; 4]) {
        if w <= 0 || h <= 0 {
            return;
        }
        let denom = (h - 1).max(1) as f32;
        for dy in 0..h {
            let t = dy as f32 / denom;
            let c = lerp_rgba(top, bottom, t);
            self.fill_rect(x, y + dy, w, 1, c);
        }
    }

    fn draw_border(&mut self, x: i32, y: i32, w: i32, h: i32, thick: i32, c: [u8; 4]) {
        self.fill_rect(x, y, w, thick, c);
        self.fill_rect(x, y + h - thick, w, thick, c);
        self.fill_rect(x, y, thick, h, c);
        self.fill_rect(x + w - thick, y, thick, h, c);
    }

    fn fill_circle(&mut self, cx: i32, cy: i32, r: i32, c: [u8; 4]) {
        let r2 = r * r;
        for dy in -r..=r {
            for dx in -r..=r {
                if dx * dx + dy * dy <= r2 {
                    self.set(cx + dx, cy + dy, c);
                }
            }
        }
    }

    fn draw_ring(&mut self, cx: i32, cy: i32, r_outer: i32, r_inner: i32, c: [u8; 4]) {
        let ro2 = r_outer * r_outer;
        let ri2 = r_inner.max(0) * r_inner.max(0);
        for dy in -r_outer..=r_outer {
            for dx in -r_outer..=r_outer {
                let d2 = dx * dx + dy * dy;
                if d2 <= ro2 && d2 >= ri2 {
                    self.set(cx + dx, cy + dy, c);
                }
            }
        }
    }

    fn draw_thick_line(&mut self, x0: f32, y0: f32, x1: f32, y1: f32, radius: i32, c: [u8; 4]) {
        let dx = x1 - x0;
        let dy = y1 - y0;
        let steps = dx.abs().max(dy.abs()).ceil().max(1.0) as i32;
        for i in 0..=steps {
            let t = i as f32 / steps as f32;
            let px = (x0 + dx * t).round() as i32;
            let py = (y0 + dy * t).round() as i32;
            self.fill_circle(px, py, radius, c);
        }
    }
}

fn shade_rgba(c: [u8; 4], factor: f32) -> [u8; 4] {
    [
        ((c[0] as f32 * factor).clamp(0.0, 255.0)).round() as u8,
        ((c[1] as f32 * factor).clamp(0.0, 255.0)).round() as u8,
        ((c[2] as f32 * factor).clamp(0.0, 255.0)).round() as u8,
        c[3],
    ]
}

fn lerp_rgba(a: [u8; 4], b: [u8; 4], t: f32) -> [u8; 4] {
    let t = t.clamp(0.0, 1.0);
    let inv = 1.0 - t;
    [
        (a[0] as f32 * inv + b[0] as f32 * t).round() as u8,
        (a[1] as f32 * inv + b[1] as f32 * t).round() as u8,
        (a[2] as f32 * inv + b[2] as f32 * t).round() as u8,
        (a[3] as f32 * inv + b[3] as f32 * t).round() as u8,
    ]
}

fn parse_hex_color(raw: &str, fallback: [u8; 4]) -> [u8; 4] {
    let s = raw.trim().trim_start_matches('#');
    if s.len() == 6 {
        if let (Ok(r), Ok(g), Ok(b)) = (
            u8::from_str_radix(&s[0..2], 16),
            u8::from_str_radix(&s[2..4], 16),
            u8::from_str_radix(&s[4..6], 16),
        ) {
            return [r, g, b, 255];
        }
    } else if s.len() == 3 {
        if let (Ok(r), Ok(g), Ok(b)) = (
            u8::from_str_radix(&s[0..1], 16),
            u8::from_str_radix(&s[1..2], 16),
            u8::from_str_radix(&s[2..3], 16),
        ) {
            return [r * 17, g * 17, b * 17, 255];
        }
    }
    fallback
}

fn sanitize_clothing_name(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() || trimmed.contains("..") || trimmed.contains('/') || trimmed.contains('\\') {
        return Err("r15_clothing_generate requires a safe non-empty args.name (e.g. 'hero_tunic')".into());
    }
    let cleaned: String = trimmed
        .chars()
        .map(|ch| {
            if ch.is_ascii_alphanumeric() || ch == '_' || ch == '-' {
                ch.to_ascii_lowercase()
            } else {
                '_'
            }
        })
        .collect();
    let cleaned = cleaned.trim_matches('_').to_string();
    if cleaned.is_empty() {
        return Err("r15_clothing_generate args.name produced empty identifier".into());
    }
    Ok(cleaned)
}

fn draw_r15_emblem(
    canvas: &mut RgbaCanvas,
    cx: i32,
    cy: i32,
    radius: i32,
    emblem: &str,
    accent: [u8; 4],
    ink: [u8; 4],
) {
    match emblem {
        "none" => {}
        "spiral" => {
            canvas.fill_circle(cx, cy, radius + 3, ink);
            canvas.fill_circle(cx, cy, radius + 1, shade_rgba(accent, 0.25));
            canvas.draw_ring(cx, cy, radius, radius - 3, accent);
            let mut prev = (cx as f32, cy as f32);
            let turns = 2.4f32;
            let steps = 96;
            for i in 1..=steps {
                let t = i as f32 / steps as f32;
                let angle = t * turns * std::f32::consts::TAU;
                let r = t * (radius as f32 - 3.5);
                let nx = cx as f32 + angle.cos() * r;
                let ny = cy as f32 + angle.sin() * r;
                let stroke_r = (radius / 11).clamp(1, 3);
                canvas.draw_thick_line(prev.0, prev.1, nx, ny, stroke_r, accent);
                prev = (nx, ny);
            }
        }
        "star" => {
            canvas.fill_circle(cx, cy, radius + 2, ink);
            canvas.draw_ring(cx, cy, radius + 1, radius - 2, shade_rgba(accent, 0.85));
            let mut pts = Vec::with_capacity(10);
            for i in 0..10 {
                let a = -std::f32::consts::FRAC_PI_2 + (i as f32) * std::f32::consts::PI / 5.0;
                let r = if i % 2 == 0 {
                    radius as f32 * 0.92
                } else {
                    radius as f32 * 0.42
                };
                pts.push((cx as f32 + a.cos() * r, cy as f32 + a.sin() * r));
            }
            let min_y = (cy - radius).max(0);
            let max_y = (cy + radius).min(canvas.h as i32 - 1);
            let min_x = (cx - radius).max(0);
            let max_x = (cx + radius).min(canvas.w as i32 - 1);
            for py in min_y..=max_y {
                for px in min_x..=max_x {
                    let mut inside = false;
                    let mut j = pts.len() - 1;
                    for i in 0..pts.len() {
                        let (xi, yi) = pts[i];
                        let (xj, yj) = pts[j];
                        let intersect = ((yi > py as f32) != (yj > py as f32))
                            && ((px as f32) < (xj - xi) * (py as f32 - yi) / ((yj - yi) + 1e-6) + xi);
                        if intersect {
                            inside = !inside;
                        }
                        j = i;
                    }
                    if inside {
                        canvas.set(px, py, accent);
                    }
                }
            }
            canvas.fill_circle(cx, cy, (radius / 5).max(2), shade_rgba(accent, 1.18));
        }
        _ => {
            // "crest" heraldic shield/diamond emblem
            for dy in -radius..=radius {
                let half = if dy < 0 {
                    ((radius + dy) as f32 * 0.88) as i32
                } else {
                    ((radius - dy) as f32 * 0.88) as i32
                };
                canvas.fill_rect(cx - half - 2, cy + dy, (half + 2) * 2 + 1, 1, ink);
                canvas.fill_rect(cx - half, cy + dy, half * 2 + 1, 1, accent);
            }
            let inner = (radius * 2) / 3;
            for dy in -inner..=inner {
                let half = ((inner - dy.abs()) as f32 * 0.82) as i32;
                canvas.fill_rect(cx - half, cy + dy, half * 2 + 1, 1, shade_rgba(accent, 0.45));
            }
            canvas.fill_rect(cx - 2, cy - inner, 5, inner * 2 + 1, accent);
            canvas.fill_rect(cx - inner / 2, cy - 2, inner + 1, 5, accent);
            canvas.fill_circle(cx, cy, (radius / 5).max(2), [255, 255, 255, 255]);
        }
    }
}

fn render_r15_shirt_png(
    style: &str,
    primary: [u8; 4],
    secondary: [u8; 4],
    accent: [u8; 4],
    emblem: &str,
) -> Vec<u8> {
    let mut c = RgbaCanvas::new(R15_CLOTHING_W, R15_CLOTHING_H);
    let ink = [12, 15, 24, 255];
    let p_hi = shade_rgba(primary, 1.16);
    let p_lo = shade_rgba(primary, 0.74);
    let s_hi = shade_rgba(secondary, 1.18);
    let s_lo = shade_rgba(secondary, 0.72);
    let a_hi = shade_rgba(accent, 1.15);

    // Official Roblox Classic 585x559 Torso UV rectangles
    let torso_up = (231, 8, 128, 64);
    let torso_front = (231, 74, 128, 128);
    let torso_down = (231, 204, 128, 64);
    let torso_r = (165, 74, 64, 128);
    let torso_l = (361, 74, 64, 128);
    let torso_back = (427, 74, 128, 128);

    // Base torso gradient + subtle cel seam borders
    c.fill_vgrad(torso_up.0, torso_up.1, torso_up.2, torso_up.3, s_hi, secondary);
    c.fill_vgrad(torso_down.0, torso_down.1, torso_down.2, torso_down.3, secondary, s_lo);
    for &(x, y, w, h) in &[torso_front, torso_r, torso_l, torso_back] {
        c.fill_vgrad(x, y, w, h, p_hi, p_lo);
        c.draw_border(x, y, w, h, 2, ink);
    }

    // Neck cutout on Torso Up (transparent center so head/neck blends cleanly)
    c.fill_rect(torso_up.0 + 36, torso_up.1 + 14, 56, 36, [0, 0, 0, 0]);
    c.draw_border(torso_up.0 + 34, torso_up.1 + 12, 60, 40, 3, accent);

    // Style-specific torso front, back, and sides detailing
    let (fx, fy, fw, fh) = torso_front;
    let (bx, by, bw, _bh) = torso_back;
    // Cel-shaded shoulder rim highlight & subtle fabric fold shading across torso panels
    for &(x, y, w, h) in &[torso_front, torso_back] {
        c.fill_rect(x + 6, y + 6, w - 12, 8, shade_rgba(primary, 1.24));
        c.fill_rect(x + 12, y + h - 20, w - 24, 6, shade_rgba(primary, 0.62));
        c.draw_thick_line((x + 24) as f32, (y + 52) as f32, (x + 14) as f32, (y + 84) as f32, 1, p_lo);
        c.draw_thick_line((x + w - 24) as f32, (y + 52) as f32, (x + w - 14) as f32, (y + 84) as f32, 1, p_lo);
    }
    match style {
        "shinobi" => {
            // Dark upper yoke across shoulders + center metallic zipper + angled collar lapels
            for &(x, y, w, _) in &[torso_front, torso_r, torso_l, torso_back] {
                c.fill_vgrad(x + 2, y + 2, w - 4, 34, s_hi, s_lo);
                c.fill_rect(x + 2, y + 36, w - 4, 4, accent);
                c.fill_rect(x + 2, y + 40, w - 4, 2, ink);
                // Bottom ribbed hem
                c.fill_rect(x + 2, y + 108, w - 4, 18, secondary);
                c.fill_rect(x + 2, y + 106, w - 4, 3, accent);
            }
            // High collar + vertical center zipper on front
            c.fill_rect(fx + 36, fy + 2, 56, 16, secondary);
            c.draw_border(fx + 36, fy + 2, 56, 16, 2, accent);
            c.fill_rect(fx + fw / 2 - 4, fy + 16, 8, fh - 18, ink);
            c.fill_rect(fx + fw / 2 - 2, fy + 16, 4, fh - 18, [225, 232, 245, 255]);
            for dy in (20..112).step_by(8) {
                c.fill_rect(fx + fw / 2 - 3, fy + dy, 6, 2, accent);
            }
        }
        "jujutsu" => {
            // Sleek standing collar uniform + asymmetric double-breasted front + gold buttons
            for &(x, y, w, _) in &[torso_front, torso_r, torso_l, torso_back] {
                c.fill_rect(x + 2, y + 2, w - 4, 16, s_lo);
                c.fill_rect(x + 2, y + 18, w - 4, 2, accent);
                c.fill_rect(x + 2, y + 114, w - 4, 12, s_lo);
                c.fill_rect(x + 2, y + 112, w - 4, 2, accent);
            }
            c.fill_rect(fx + 40, fy + 2, 48, 22, secondary);
            c.draw_border(fx + 40, fy + 2, 48, 22, 2, accent);
            // Diagonal front lapel seam + vertical buttons
            c.draw_thick_line(
                (fx + 52) as f32,
                (fy + 22) as f32,
                (fx + 74) as f32,
                (fy + 112) as f32,
                2,
                ink,
            );
            for dy in [36, 56, 76, 96] {
                c.fill_circle(fx + 68, fy + dy, 4, ink);
                c.fill_circle(fx + 68, fy + dy, 3, a_hi);
            }
        }
        "gi" => {
            // Martial arts crossover V-neck undershirt + thick obi waist sash
            for dy in 0..46 {
                let half = (30 - (dy * 26) / 46).max(4);
                c.fill_rect(fx + fw / 2 - half - 4, fy + dy, (half + 4) * 2, 1, accent);
                c.fill_rect(fx + fw / 2 - half, fy + dy, half * 2, 1, secondary);
            }
            // Diagonal crossover fold lines
            c.draw_thick_line((fx + 36) as f32, (fy + 4) as f32, (fx + 78) as f32, (fy + 92) as f32, 2, ink);
            c.draw_thick_line((fx + 92) as f32, (fy + 4) as f32, (fx + 56) as f32, (fy + 62) as f32, 2, ink);
            // Thick obi sash across bottom of torso
            for &(x, y, w, _) in &[torso_front, torso_r, torso_l, torso_back] {
                c.fill_vgrad(x + 2, y + 96, w - 4, 22, s_hi, s_lo);
                c.fill_rect(x + 2, y + 94, w - 4, 3, accent);
                c.fill_rect(x + 2, y + 118, w - 4, 3, accent);
            }
            // Obi knot center
            c.fill_rect(fx + fw / 2 - 12, fy + 94, 24, 26, s_hi);
            c.draw_border(fx + fw / 2 - 12, fy + 94, 24, 26, 2, accent);
        }
        "haori" => {
            // Open haori outer robe over dark inner uniform + checkered hem pattern
            c.fill_vgrad(fx + 38, fy + 2, 52, fh - 4, s_hi, s_lo);
            c.fill_rect(fx + 34, fy + 2, 6, fh - 4, accent);
            c.fill_rect(fx + 88, fy + 2, 6, fh - 4, accent);
            // Cord tie across chest
            c.fill_rect(fx + 38, fy + 44, 52, 5, a_hi);
            c.fill_circle(fx + fw / 2, fy + 46, 5, ink);
            c.fill_circle(fx + fw / 2, fy + 46, 3, a_hi);
            // Geometric check pattern along lower panels of haori
            for &(x, y, w, _) in &[torso_r, torso_l, torso_back] {
                for row in 0..3 {
                    for col in 0..(w / 16) {
                        if (row + col) % 2 == 0 {
                            c.fill_rect(x + 2 + col * 16, y + 80 + row * 15, 14, 13, secondary);
                        }
                    }
                }
                c.fill_rect(x + 2, y + 76, w - 4, 3, accent);
            }
        }
        "kimono" => {
            // Crossover kimono lapels + wide ornate obi sash
            for dy in 0..64 {
                let x_l = fx + 26 + (dy * 42) / 64;
                let x_r = fx + 102 - (dy * 42) / 64;
                c.fill_rect(x_l - 5, fy + dy, 10, 1, accent);
                c.fill_rect(x_r - 5, fy + dy, 10, 1, accent);
                if x_r > x_l + 5 {
                    c.fill_rect(x_l + 5, fy + dy, x_r - x_l - 10, 1, secondary);
                }
            }
            for &(x, y, w, _) in &[torso_front, torso_r, torso_l, torso_back] {
                c.fill_vgrad(x + 2, y + 86, w - 4, 30, s_hi, s_lo);
                c.fill_rect(x + 2, y + 84, w - 4, 4, accent);
                c.fill_rect(x + 2, y + 99, w - 4, 5, a_hi);
                c.fill_rect(x + 2, y + 116, w - 4, 4, accent);
            }
        }
        _ => {
            // "paladin" cel-shaded anime armor tunic with breastplate plates + gold trim
            for &(x, y, w, _) in &[torso_front, torso_r, torso_l, torso_back] {
                c.fill_vgrad(x + 4, y + 6, w - 8, 56, shade_rgba(primary, 1.25), primary);
                c.draw_border(x + 4, y + 6, w - 8, 56, 3, accent);
                // Specular cel band across armor plate
                c.fill_rect(x + 10, y + 16, w - 20, 7, shade_rgba(primary, 1.38));
                // Lower armored tassets & ornate belt
                c.fill_vgrad(x + 2, y + 90, w - 4, 18, s_hi, s_lo);
                c.fill_rect(x + 2, y + 88, w - 4, 3, accent);
                c.fill_rect(x + 2, y + 108, w - 4, 3, accent);
            }
            // Center belt buckle jewel
            c.fill_rect(fx + fw / 2 - 11, fy + 88, 22, 22, accent);
            c.draw_border(fx + fw / 2 - 11, fy + 88, 22, 22, 2, ink);
            c.fill_circle(fx + fw / 2, fy + 99, 5, [120, 230, 255, 255]);
        }
    }

    // Crisp back hero emblem + chest crest badge
    if emblem != "none" {
        draw_r15_emblem(&mut c, bx + bw / 2, by + 54, 24, emblem, accent, ink);
        draw_r15_emblem(&mut c, fx + 94, fy + 42, 11, emblem, accent, ink);
    }

    // Right Arm & Left Arm UV islands
    let arm_tops = [(217, 289, 64, 64), (308, 289, 64, 64)];
    let arm_sides = [
        (217, 355, 64, 128),
        (151, 355, 64, 128),
        (85, 355, 64, 128),
        (19, 355, 64, 128),
        (308, 355, 64, 128),
        (374, 355, 64, 128),
        (440, 355, 64, 128),
        (506, 355, 64, 128),
    ];
    for &(x, y, w, h) in &arm_tops {
        c.fill_vgrad(x, y, w, h, s_hi, secondary);
        c.draw_border(x, y, w, h, 3, accent);
    }
    let sleeve_len = if style == "gi" { 62 } else { 104 };
    for &(x, y, w, _) in &arm_sides {
        // Upper sleeve body
        c.fill_vgrad(x, y, w, sleeve_len, p_hi, p_lo);
        // Shoulder stripe / pauldron plate
        c.fill_vgrad(x, y, w, 26, s_hi, secondary);
        c.fill_rect(x, y + 26, w, 4, accent);
        // Sleeve cuff band
        c.fill_rect(x, y + sleeve_len - 16, w, 16, secondary);
        c.fill_rect(x, y + sleeve_len - 18, w, 3, accent);
        c.draw_border(x, y, w, sleeve_len, 2, ink);
        // For gi: athletic wrist-wrap bands lower on forearm (leaving skin exposed between)
        if style == "gi" {
            c.fill_vgrad(x, y + 84, w, 22, accent, shade_rgba(accent, 0.78));
            c.draw_border(x, y + 84, w, 22, 2, ink);
        }
    }

    crate::png_io::encode_rgba(R15_CLOTHING_W, R15_CLOTHING_H, &c.pixels)
}

fn render_r15_pants_png(
    style: &str,
    primary: [u8; 4],
    secondary: [u8; 4],
    accent: [u8; 4],
) -> Vec<u8> {
    let mut c = RgbaCanvas::new(R15_CLOTHING_W, R15_CLOTHING_H);
    let ink = [12, 15, 24, 255];
    // Pants use deep trousers base (secondary-leaning for shinobi/jujutsu/haori, primary-blended for gi/paladin)
    let leg_base = match style {
        "gi" | "kimono" => lerp_rgba(primary, secondary, 0.25),
        "paladin" => lerp_rgba(secondary, primary, 0.35),
        _ => lerp_rgba(secondary, primary, 0.14),
    };
    let l_hi = shade_rgba(leg_base, 1.16);
    let l_lo = shade_rgba(leg_base, 0.72);
    let boot_col = shade_rgba(secondary, 0.55);
    let boot_hi = shade_rgba(secondary, 0.85);

    // Waistband / lower hip wrap across Torso Down + lower 28px of Torso Front/Back/Sides
    c.fill_vgrad(231, 204, 128, 64, l_hi, l_lo);
    c.draw_border(231, 204, 128, 64, 2, ink);
    for &(x, y, w) in &[(231, 174, 128), (165, 174, 64), (361, 174, 64), (427, 174, 128)] {
        c.fill_vgrad(x, y, w, 28, secondary, shade_rgba(secondary, 0.72));
        c.fill_rect(x, y, w, 4, accent);
        c.fill_rect(x, y + 24, w, 3, ink);
    }
    // Center belt buckle on lower front waist
    c.fill_rect(231 + 52, 176, 24, 20, accent);
    c.draw_border(231 + 52, 176, 24, 20, 2, ink);
    c.fill_rect(231 + 58, 182, 12, 8, secondary);

    // Right Leg & Left Leg UV islands
    let leg_tops = [(217, 289, 64, 64), (308, 289, 64, 64)];
    let leg_soles = [(217, 485, 64, 64), (308, 485, 64, 64)];
    let leg_sides = [
        (217, 355, 64, 128),
        (151, 355, 64, 128),
        (85, 355, 64, 128),
        (19, 355, 64, 128),
        (308, 355, 64, 128),
        (374, 355, 64, 128),
        (440, 355, 64, 128),
        (506, 355, 64, 128),
    ];

    for &(x, y, w, h) in &leg_tops {
        c.fill_vgrad(x, y, w, h, l_hi, l_lo);
        c.draw_border(x, y, w, h, 2, ink);
    }
    for &(x, y, w, h) in &leg_soles {
        c.fill_vgrad(x, y, w, h, boot_hi, boot_col);
        c.draw_border(x, y, w, h, 3, ink);
    }
    for (idx, &(x, y, w, h)) in leg_sides.iter().enumerate() {
        c.fill_vgrad(x, y, w, h, l_hi, l_lo);
        // Cel-shaded upper thigh highlight & knee crease fold
        c.fill_rect(x + 6, y + 8, w - 12, 8, shade_rgba(leg_base, 1.24));
        c.draw_thick_line((x + 10) as f32, (y + 44) as f32, (x + w - 10) as f32, (y + 48) as f32, 1, l_lo);
        // Side accent stripe on outer thighs
        if idx == 1 || idx == 5 {
            c.fill_rect(x + 26, y + 4, 12, 84, primary);
            c.fill_rect(x + 28, y + 4, 8, 84, accent);
        }
        // Knee trim / guard band
        if style == "paladin" {
            c.fill_vgrad(x + 6, y + 48, w - 12, 22, shade_rgba(primary, 1.2), primary);
            c.draw_border(x + 6, y + 48, w - 12, 22, 3, accent);
        } else {
            c.fill_rect(x + 2, y + 54, w - 4, 6, shade_rgba(leg_base, 0.58));
            c.fill_rect(x + 2, y + 60, w - 4, 3, accent);
        }
        // Shin wrap / bandage cuff (characteristic anime shinobi/martial silhouette)
        if matches!(style, "shinobi" | "gi" | "haori" | "kimono") {
            let wrap = if style == "shinobi" {
                [238, 240, 248, 255]
            } else {
                shade_rgba(accent, 0.92)
            };
            c.fill_vgrad(x + 2, y + 76, w - 4, 22, wrap, shade_rgba(wrap, 0.82));
            for wy in [81, 87, 93] {
                c.fill_rect(x + 2, y + wy, w - 4, 2, ink);
            }
        }
        // Structured lower boots + cuff trim
        c.fill_vgrad(x + 2, y + 98, w - 4, 28, boot_hi, boot_col);
        c.fill_rect(x + 2, y + 96, w - 4, 4, accent);
        c.fill_rect(x + 2, y + 120, w - 4, 6, ink);
        c.draw_border(x, y, w, h, 2, ink);
    }

    crate::png_io::encode_rgba(R15_CLOTHING_W, R15_CLOTHING_H, &c.pixels)
}

fn tool_r15_clothing_generate(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let raw_name = args
        .get("name")
        .and_then(Value::as_str)
        .ok_or("r15_clothing_generate requires args.name")?;
    let name = sanitize_clothing_name(raw_name)?;
    let style = args
        .get("style")
        .and_then(Value::as_str)
        .unwrap_or("shinobi")
        .trim()
        .to_ascii_lowercase();
    if !matches!(
        style.as_str(),
        "shinobi" | "jujutsu" | "gi" | "haori" | "kimono" | "paladin"
    ) {
        return Err(format!(
            "r15_clothing_generate unsupported style '{style}'; expected one of shinobi|jujutsu|gi|haori|kimono|paladin"
        ));
    }
    let emblem = args
        .get("emblem")
        .and_then(Value::as_str)
        .unwrap_or("spiral")
        .trim()
        .to_ascii_lowercase();
    if !matches!(emblem.as_str(), "spiral" | "star" | "crest" | "none") {
        return Err(format!(
            "r15_clothing_generate unsupported emblem '{emblem}'; expected one of spiral|star|crest|none"
        ));
    }
    let primary_hex = args
        .get("primary")
        .and_then(Value::as_str)
        .unwrap_or("#FF7A1A");
    let secondary_hex = args
        .get("secondary")
        .and_then(Value::as_str)
        .unwrap_or("#1A1E2E");
    let accent_hex = args
        .get("accent")
        .and_then(Value::as_str)
        .unwrap_or("#FFE066");
    let primary = parse_hex_color(primary_hex, [255, 122, 26, 255]);
    let secondary = parse_hex_color(secondary_hex, [26, 30, 46, 255]);
    let accent = parse_hex_color(accent_hex, [255, 224, 102, 255]);

    let shirt_png = render_r15_shirt_png(&style, primary, secondary, accent, &emblem);
    let pants_png = render_r15_pants_png(&style, primary, secondary, accent);

    let out_dir = project_dir.join("art").join("ui").join("clothes");
    std::fs::create_dir_all(&out_dir)
        .map_err(|e| format!("create art/ui/clothes dir: {e}"))?;
    let shirt_rel = format!("art/ui/clothes/{name}_shirt.png");
    let pants_rel = format!("art/ui/clothes/{name}_pants.png");
    std::fs::write(project_dir.join(&shirt_rel), &shirt_png)
        .map_err(|e| format!("write {shirt_rel}: {e}"))?;
    std::fs::write(project_dir.join(&pants_rel), &pants_png)
        .map_err(|e| format!("write {pants_rel}: {e}"))?;

    Ok(json!({
        "ok": true,
        "name": name,
        "style": style,
        "emblem": emblem,
        "width": R15_CLOTHING_W,
        "height": R15_CLOTHING_H,
        "shirt_path": shirt_rel,
        "pants_path": pants_rel,
        "shirt_bytes": shirt_png.len(),
        "pants_bytes": pants_png.len(),
        "primary": primary_hex,
        "secondary": secondary_hex,
        "accent": accent_hex,
    }))
}

fn tool_blender_generate(
    shared: &Arc<Shared>,
    handle: &Arc<RunHandle>,
    args: &Value,
) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
    let store = crate::secrets::SecretStore::for_data_dir(data_dir);
    let actx = crate::tool_adapters::InvokeCtx {
        data_dir,
        assets_root: &shared.assets_root,
        store: &store,
        project_dir: Some(&project_dir),
    };
    let explicit = args.get("adapter_id").and_then(Value::as_str);
    if let Some(res) = crate::tool_adapters::maybe_invoke_override(&actx, "mesh_gen", explicit, args) {
        return res;
    }
    crate::mesh::generate_for_project(data_dir, Some(&project_dir), args, None)
}

fn run_with_timeout<T, F>(timeout: Duration, label: &str, f: F) -> Result<T, String>
where
    T: Send + 'static,
    F: FnOnce() -> Result<T, String> + Send + 'static,
{
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let _ = tx.send(f());
    });
    match rx.recv_timeout(timeout) {
        Ok(res) => res,
        Err(_) => Err(format!(
            "{label} timed out after {}s — aborting hung step so worker can recover",
            timeout.as_secs()
        )),
    }
}

/// Runs a blocking Asset Forge step with a cooperative cancellation flag wired into
/// `crate::asset_forge::with_forge_cancel`, so an elapsed wrapper timeout immediately
/// signals the worker thread to kill and reap any active child GPU process instead of
/// leaving an orphaned subprocess running headless on the GPU.
fn run_with_timeout_cancellable<T, F>(timeout: Duration, label: &str, f: F) -> Result<T, String>
where
    T: Send + 'static,
    F: FnOnce() -> Result<T, String> + Send + 'static,
{
    let cancel = Arc::new(AtomicBool::new(false));
    let cancel_thread = Arc::clone(&cancel);
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let res = crate::asset_forge::with_forge_cancel(cancel_thread, f);
        let _ = tx.send(res);
    });
    match rx.recv_timeout(timeout) {
        Ok(res) => res,
        Err(_) => {
            cancel.store(true, Ordering::SeqCst);
            Err(format!(
                "{label} timed out after {}s — signalled active forge job to terminate child process so worker can recover",
                timeout.as_secs()
            ))
        }
    }
}

fn collect_luau_sources(dir: &Path, out: &mut Vec<(String, String)>) {
    let Ok(entries) = std::fs::read_dir(dir) else { return };
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_dir() {
            collect_luau_sources(&path, out);
        } else if path.extension().and_then(|e| e.to_str()).is_some_and(|e| e == "luau" || e == "lua") {
            if let Ok(text) = std::fs::read_to_string(&path) {
                out.push((path.to_string_lossy().into_owned(), text));
            }
        }
    }
}

/// Deterministic workspace anti-slop scan + PNG inspection + optional cold multimodal
/// Gemini vision self-critique across live Studio device captures.
pub fn run_visual_self_critique(
    shared: &Arc<Shared>,
    project_dir: &Path,
    args: &Value,
) -> Result<Value, String> {
    let mut static_defects: Vec<String> = Vec::new();
    let mut luau_files: Vec<(String, String)> = Vec::new();
    collect_luau_sources(&project_dir.join("src"), &mut luau_files);

    let mut has_lighting = false;
    let mut has_world_builder = false;
    let mut has_ui_scale = false;
    let mut has_client_ui = false;
    let mut has_top_right_hud = false;
    let mut disables_playerlist = false;
    for (path, text) in &luau_files {
        let low = text.to_ascii_lowercase();
        if low.contains("lighting") && (low.contains("clocktime") || low.contains("atmosphere")) {
            has_lighting = true;
        }
        if low.contains("workspace") && (low.contains("tree") || low.contains("island") || low.contains("arena") || low.contains("courtyard") || low.contains("spawnlocation")) {
            has_world_builder = true;
        }
        if path.contains("/ui/") || path.contains("/client/") || low.contains("screengui") {
            has_client_ui = true;
            if low.contains("uiscale") || low.contains("viewportsize") {
                has_ui_scale = true;
            }
            if low.contains("udim2.new(1,")
                || low.contains("udim2.fromscale(1")
                || low.contains("vector2.new(1, 0)")
                || low.contains("vector2.new(1,0)")
            {
                has_top_right_hud = true;
            }
        }
        if low.contains("setcoreguienabled") && low.contains("playerlist") && low.contains("false") {
            disables_playerlist = true;
        }
        // Detect classic lollipop tree construction (single Ball/Sphere on Cylinder without multi-cluster/MeshPart).
        if (low.contains("tree") || low.contains("foliage"))
            && (low.contains("parttype.ball") || low.contains("\"ball\"") || low.contains("enum.parttype.ball"))
            && low.contains("cylinder")
            && !low.contains("meshpart")
            && !low.contains("cluster")
            && !low.contains("for i = 1,")
            && !low.contains("for _ = 1,")
        {
            static_defects.push(format!(
                "Lollipop tree anti-pattern in {path}: single Ball+Cylinder tree without multi-cluster foliage or sculpted MeshPart."
            ));
        }
        // Check uncapped BillboardGui MaxDistance.
        if low.contains("billboardgui") {
            for line in text.lines() {
                if let Some(rest) = line.split("MaxDistance").nth(1) {
                    if let Some(num_str) = rest.split('=').nth(1) {
                        let digits: String = num_str.trim().chars().take_while(|c| c.is_ascii_digit() || *c == '.').collect();
                        if let Ok(dist) = digits.parse::<f64>() {
                            if dist > 65.0 {
                                static_defects.push(format!(
                                    "Horizon billboard spam in {path}: BillboardGui.MaxDistance={dist} exceeds 65 studs."
                                ));
                                break;
                            }
                        }
                    }
                }
            }
        }
    }
    if has_world_builder && !has_lighting {
        static_defects.push("Missing Lighting.ClockTime / Atmosphere configuration in workspace builders.".to_string());
    }
    if has_client_ui && !has_ui_scale {
        static_defects.push("Missing responsive UIScale / ViewportSize handling for 844x390 mobile HUD.".to_string());
    }
    if has_top_right_hud && !disables_playerlist {
        static_defects.push(
            "Top-right HUD overlaps Roblox CoreGui PlayerList: call StarterGui:SetCoreGuiEnabled(Enum.CoreGuiType.PlayerList, false) and keep >=56px topbar clearance.".to_string(),
        );
    }

    let mut image_paths: Vec<String> = args
        .get("paths")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(|v| v.as_str().map(str::trim).filter(|s| !s.is_empty()).map(String::from))
                .collect()
        })
        .unwrap_or_default();
    if image_paths.is_empty() {
        for cand in [
            "build/reports/studio-device-desktop_1920x1080.png",
            "build/reports/studio-device-phone_844x390.png",
        ] {
            if project_dir.join(cand).is_file() {
                image_paths.push(cand.to_string());
            }
        }
    }

    let mut latest_src_mtime: Option<std::time::SystemTime> = None;
    for (rel_path, _) in &luau_files {
        if let Ok(m) = std::fs::metadata(rel_path).and_then(|meta| meta.modified()) {
            if latest_src_mtime.is_none_or(|prev| m > prev) {
                latest_src_mtime = Some(m);
            }
        }
    }

    let mut inspected: Vec<Value> = Vec::new();
    let mut abs_pngs: Vec<PathBuf> = Vec::new();
    let mut stale_captures: Vec<String> = Vec::new();
    for rel in &image_paths {
        match crate::image_ops::inspect_project_image(project_dir, &json!({ "path": rel })) {
            Ok(info) => {
                inspected.push(info);
                if let Ok(abs) = crate::opencloud::safe_rel(project_dir, rel) {
                    if let (Some(src_m), Ok(png_m)) = (
                        latest_src_mtime,
                        std::fs::metadata(&abs).and_then(|meta| meta.modified()),
                    ) {
                        if png_m < src_m {
                            stale_captures.push(rel.clone());
                            static_defects.push(format!(
                                "Stale screenshot {rel}: modified before latest src/ edit — run project_build + project_sync + studio_verify_device before visual_critique!"
                            ));
                        }
                    }
                    abs_pngs.push(abs);
                }
            }
            Err(e) => static_defects.push(format!("Missing/invalid capture {rel}: {}", e.msg)),
        }
    }
    if abs_pngs.is_empty() {
        static_defects.push("No live Studio device capture PNGs found under build/reports/ (run studio_verify_device for 1920x1080 and 844x390 first).".to_string());
    }

    let mut vision_json: Option<Value> = None;
    let mut vision_error: Option<String> = None;
    let allow_vision = args.get("vision").and_then(Value::as_bool) != Some(false);
    let r_tmp = ProjectRef {
        id: "project".to_string(),
        dir: project_dir.to_path_buf(),
    };
    let (world_refs_abs, ui_refs_abs) = crate::e2e_prove::collect_split_visual_references(&r_tmp, args);
    let mut ref_abs = Vec::new();
    for p in world_refs_abs.iter().chain(ui_refs_abs.iter()) {
        if !ref_abs.contains(p) {
            ref_abs.push(p.clone());
        }
    }
    let client = resolve_model_client(shared, None);
    if !abs_pngs.is_empty()
        && stale_captures.is_empty()
        && allow_vision
        && client.can_look_at_images()
    {
        let reports_dir = project_dir.join("build/reports");
        let prompt = build_visual_compare_prompt_split(&abs_pngs, &world_refs_abs, &ui_refs_abs);
        match client.look_at_pictures(&reports_dir, &prompt) {
            Ok(raw) => {
                let parsed_opt = parse_visual_critic_json(&raw);
                if let Some(parsed) = parsed_opt {
                    vision_json = Some(parsed);
                } else {
                    vision_error = Some(format!("unparsed vision response: {}", raw.chars().take(200).collect::<String>()));
                }
            }
            Err(e) => vision_error = Some(e),
        }
    } else if !abs_pngs.is_empty() && stale_captures.is_empty() && allow_vision && !client.can_look_at_images() {
        vision_error = Some("vision model unavailable (configure a picture-capable provider such as OpenCode Go or Antigravity in Settings)".to_string());
    }

    let static_only_bypass = if !allow_vision {
        Some(json!({
            "passed": static_defects.is_empty(),
            "score_10": if static_defects.is_empty() { 8 } else { 4 },
            "defects": []
        }))
    } else {
        None
    };
    let (passed, score_10, vision_passed, all_defects, blocking_defects) =
        evaluate_visual_critique_outcome_with_error(
            &static_defects,
            vision_json.as_ref().or(static_only_bypass.as_ref()),
            vision_error.as_deref(),
        );
    crate::goal_loops::record_verification_tick(
        project_dir,
        "Visual polish & verification",
        Some(score_10 as f64),
    );
    Ok(json!({
        "ok": true,
        "passed": passed,
        "vision_passed": vision_passed,
        "stale": !stale_captures.is_empty(),
        "stale_captures": stale_captures,
        "score_10": score_10,
        "defects": all_defects,
        "blocking_defects": blocking_defects,
        "static_defects": static_defects,
        "inspected_images": inspected,
        "vision_critique": vision_json,
        "vision_error": vision_error,
        "visual_compare_references": ref_abs.iter().map(|p| p.display().to_string()).collect::<Vec<_>>(),
    }))
}

fn parse_visual_critic_json(raw: &str) -> Option<Value> {
    serde_json::from_str::<Value>(raw.trim()).ok().or_else(|| {
        let s = raw.find('{')?;
        let e = raw.rfind('}')?;
        (s < e).then(|| serde_json::from_str::<Value>(&raw[s..=e]).ok()).flatten()
    })
}

pub fn build_visual_compare_prompt_split(
    abs_pngs: &[PathBuf],
    world_refs: &[PathBuf],
    ui_refs: &[PathBuf],
) -> String {
    let live_list: Vec<String> = abs_pngs.iter().map(|p| p.display().to_string()).collect();
    let mut ref_blocks: Vec<String> = Vec::new();
    if !world_refs.is_empty() {
        let w: Vec<String> = world_refs.iter().map(|p| p.display().to_string()).collect();
        ref_blocks.push(format!(
            "WORLD vs WORLD References (.openro/visual_refs/world/) — judge architectural craft, terrain depth, lighting, and character modeling side-by-side against:\n{}",
            w.join("\n")
        ));
    }
    if !ui_refs.is_empty() {
        let u: Vec<String> = ui_refs.iter().map(|p| p.display().to_string()).collect();
        ref_blocks.push(format!(
            "UI vs UI References (.openro/visual_refs/ui/) — judge obsidian glass clarity, studio-lit icons, typography hierarchy, and ViewportFrame fill side-by-side against:\n{}",
            u.join("\n")
        ));
    }
    let ref_section = if ref_blocks.is_empty() {
        "No target reference frames found in `.openro/visual_refs/{world,ui}/` — judge strictly against top-grossing AAA stylized Roblox visual quality.\n".to_string()
    } else {
        format!(
            "{}\nPenalize harshly whenever live captures look blocky, stretched, clip-art/placeholder, over-tinted, or sparse relative to the matching World/UI references.\n",
            ref_blocks.join("\n\n")
        )
    };
    format!(
        "Read and visually inspect these live Roblox Studio screenshots:\n{}\n\n\
         {}\n\
         Score strictly (1-10, where 0-10 `score_10` and `craft_score` 0-100 MUST match, e.g. 8 => 80) on HIGH-CRAFT Roblox visual quality across scale hierarchy, terrain richness, architecture, character craft, lighting, HUD polish, and VFX. HARD-FAIL (`passed=false`, `score_10 < 8`) ANY major defect:\n\
         1) Flat monochrome/plastic floors lacking stone paths, curbs, elevation steps, or SmoothVoxel terrain relief (`WORLD.FLAT_PLASTIC_SLAB`), garish neon grid lines, giant unstyled spawn blocks, or empty floating sky-void edges lacking perimeter balustrades / distant vista islands;\n\
         2) Stretched/blobby neural/scanned architecture `> 15` studs lacking crisp modular trim, pitched roofs, or recessed glowing `Neon` windows (`WORLD.STRETCHED_NEURAL_ARCHITECTURE`), OR toy-scale blocky Part-stack buildings;\n\
         3) Striped primitive cone cliffs or lollipop/flat-disc foliage instead of organic sculpted terrain & layered foliage canopies (`WORLD.LOLLIPOP_TREE`);\n\
         4) Whole-body color-washed/tinted neural NPCs lacking clean separated skin/face/outfit contrast (`WORLD.COLOR_WASHED_CHARACTER`), bald mannequin NPCs (`WORLD.BALD_MANNEQUIN_NPC`), floating/detached heads, backwards-facing statues, walking NPCs with glued base plinth discs, or spawn sightline obstruction (`WORLD.SPAWN_OBSTRUCTED`);\n\
         5) Overexposed white-out lighting (`Brightness > 2.4`) or pitch-black shadow void missing atmosphere/depth;\n\
         6) Procedural clip-art/SVG/flat placeholder UI icons (`UI.PROCEDURAL_FALLBACK_SLOP`), stretched/clipped 9-slice banners, giant empty dark HUD boxes, tiny `< 50%` fill `ViewportFrame` cards, thin hollow/`HP 0/100` bars, plain text-only rectangular buttons without studio-lit icons, 3D `BillboardGui` bleed behind 2D HUD buttons (`UI.BILLBOARD_PIXEL_BLOAT`), `#FF00FF`/`#00FF00` chroma leaks, muddy green wireframe borders, wide bars overlapping 844x390 mobile center, OR crammed multi-job 844x390 screens violating Progressive Disclosure (failing to show only 1-2 resting primary actions + essential status, failing to tuck secondary filters/rate sheets/option rows/material ledgers/weather breakdowns into 1-tap popovers/drawers/toggles, colliding HUD rails, or duplicating info on compact viewports).\n\n\
         Reply ONLY with compact JSON: {{\"passed\":bool,\"score_10\":int,\"craft_score\":int,\"fail_codes\":[],\"defects\":[\"...\"],\"compare_notes\":\"...\",\"world_notes\":\"...\",\"hud_notes\":\"...\",\"asset_notes\":\"...\"}}. \
         Treat ANY defect in items 1-6 above as MAJOR (`passed=false`, `score_10 < 8`). Pass ONLY if `score_10 >= 8` and zero major defects exist. Prefix optional non-blocking notes with 'Minor: '.",
        live_list.join("\n"),
        ref_section
    )
}

/// Whether real Roblox Studio Play Solo verification must be enforced for Teamwork runs.
/// True when live Studio MCP is attached, `OPENRO_REQUIRE_STUDIO=1` is set, OR Studio is
/// installed on the host and this server is running against a real (non-loopback) model with
/// `OPENRO_NO_STUDIO` unset and `workspace_mode != "local_place"`.
pub fn studio_should_be_required(shared: &Shared) -> bool {
    let env_on = |k: &str| {
        std::env::var(k)
            .ok()
            .is_some_and(|v| !v.trim().is_empty() && v.trim() != "0" && !v.trim().eq_ignore_ascii_case("false"))
    };
    if env_on("OPENRO_NO_STUDIO") {
        return false;
    }
    if env_on("OPENRO_REQUIRE_STUDIO") {
        return true;
    }
    if crate::project_api::with_studio(shared, |_| Ok(())).is_ok() {
        return true;
    }
    let workspace_mode = shared.config.lock().unwrap_or_else(|e| e.into_inner()).workspace_mode.clone();
    if workspace_mode.as_deref() == Some("local_place") {
        return false;
    }
    let det = crate::studio_embed::detect_studio_environment_fast();
    if !det.studio_installed {
        return false;
    }
    if workspace_mode.as_deref() == Some("studio_mcp") {
        return true;
    }
    // Avoid breaking headless loopback-stub integration tests on developer machines where Vinegar is installed.
    let client = resolve_model_client(shared, None);
    client.is_configured() && !client.is_loopback()
}

/// Optional multimodal side-by-side Visual Critic invoked by `e2e_prove_game` with split World/UI refs.
pub(crate) fn run_visual_critic_split(
    shared: &Shared,
    r: &ProjectRef,
    image_paths: &[PathBuf],
    world_refs: &[PathBuf],
    ui_refs: &[PathBuf],
) -> Option<Value> {
    let client = resolve_model_client(shared, None);
    run_visual_critic_split_with_client(&client, r, image_paths, world_refs, ui_refs)
}

/// Like `run_visual_critic_split`, using a caller-provided `ModelClient` directly.
pub(crate) fn run_visual_critic_split_with_client(
    client: &ModelClient,
    r: &ProjectRef,
    image_paths: &[PathBuf],
    world_refs: &[PathBuf],
    ui_refs: &[PathBuf],
) -> Option<Value> {
    if image_paths.is_empty() || !client.can_look_at_images() {
        return None;
    }
    let reports_dir = r.dir.join("build/reports");
    let prompt = build_visual_compare_prompt_split(image_paths, world_refs, ui_refs);
    let raw = client.look_at_pictures(&reports_dir, &prompt).ok()?;
    parse_visual_critic_json(&raw)
}

/// Optional multimodal side-by-side Visual Critic invoked by `e2e_prove_game`.
#[allow(dead_code)]
pub(crate) fn run_visual_critic(
    shared: &Shared,
    r: &ProjectRef,
    image_paths: &[PathBuf],
    reference_paths: &[PathBuf],
) -> Option<Value> {
    run_visual_critic_split(shared, r, image_paths, reference_paths, &[])
}

fn is_minor_polish_note(defect: &str) -> bool {
    defect.trim_start().to_ascii_lowercase().starts_with("minor:")
}

pub fn evaluate_visual_critique_outcome(
    static_defects: &[String],
    vision_json: Option<&Value>,
) -> (bool, u32, bool, Vec<String>, Vec<String>) {
    evaluate_visual_critique_outcome_with_error(static_defects, vision_json, None)
}

pub fn evaluate_visual_critique_outcome_with_error(
    static_defects: &[String],
    vision_json: Option<&Value>,
    vision_error: Option<&str>,
) -> (bool, u32, bool, Vec<String>, Vec<String>) {
    let mut all_defects = static_defects.to_vec();
    let mut blocking_defects = static_defects.to_vec();
    let mut score_10 = if static_defects.is_empty() { 0 } else { 4 };
    let mut vision_passed = false;
    let mut has_blocking_vision_defect = false;
    if let Some(vj) = vision_json {
        score_10 = if static_defects.is_empty() { 8 } else { 4 };
        vision_passed = static_defects.is_empty();
        if let Some(s) = vj.get("score_10").and_then(Value::as_u64) {
            score_10 = s as u32;
        }
        if let Some(p) = vj.get("passed").and_then(Value::as_bool) {
            vision_passed = p;
        }
        if let Some(arr) = vj.get("defects").and_then(Value::as_array) {
            for d in arr.iter().filter_map(Value::as_str) {
                let t = d.trim();
                if !t.is_empty() {
                    all_defects.push(t.to_string());
                    if !is_minor_polish_note(t) {
                        has_blocking_vision_defect = true;
                        blocking_defects.push(t.to_string());
                    }
                }
            }
        }
    } else {
        // Fail closed: never rubber-stamp 8/10 when vision critique did not run or could not be parsed.
        let reason = vision_error
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(|e| format!("Vision critique did not run: {e}"))
            .unwrap_or_else(|| "Vision critique did not run (vision model unavailable or unparseable response).".to_string());
        all_defects.push(reason.clone());
        blocking_defects.push(reason);
        has_blocking_vision_defect = true;
    }
    let passed = static_defects.is_empty()
        && vision_passed
        && score_10 >= 8
        && !has_blocking_vision_defect;
    (passed, score_10, vision_passed, all_defects, blocking_defects)
}

fn defect_relevant_to_role(role: &str, defect: &str) -> bool {
    let low = defect.to_ascii_lowercase();
    if low.contains("stale") {
        return true;
    }
    // Strip spatial references ("behind the currency HUD") and HUD-vs-world palette
    // comparison clauses ("with the world's ... neon palette") so defects stay scoped
    // to the role that actually owns the fix.
    let scrubbed = low
        .replace("behind the currency hud", "behind_overlay")
        .replace("behind currency hud", "behind_overlay")
        .replace("behind the hud", "behind_overlay")
        .replace("behind hud", "behind_overlay");
    let has_explicit_hud = scrubbed.contains("hud")
        || low.contains("panel border")
        || low.contains("uiscale")
        || low.contains("viewportsize")
        || low.contains("playerlist")
        || low.contains("screengui")
        || low.contains("button")
        || low.contains("textlabel")
        || low.contains("textbutton")
        || low.contains("text overflow")
        || low.contains("dock")
        || low.contains("rail")
        || low.contains("combo")
        || low.contains("safe_area")
        || low.contains("bar overlap")
        || low.contains("src/client")
        || low.contains("[q]")
        || low.contains("[f]")
        || low.contains("[e]")
        || low.contains("[b]")
        || low.contains("[g]")
        || low.contains("hp ");
    let has_physical_world = low.contains("tree")
        || low.contains("lollipop")
        || low.contains("foliage")
        || low.contains("billboard")
        || low.contains("lighting")
        || low.contains("clocktime")
        || low.contains("atmosphere")
        || low.contains("terrain")
        || low.contains("mesh")
        || low.contains("prop")
        || low.contains("landmark")
        || low.contains("spawn")
        || low.contains("sky")
        || low.contains("building")
        || low.contains("geometry")
        || low.contains("camera")
        || low.contains("framing")
        || low.contains("curb")
        || low.contains("lantern")
        || low.contains("crystal")
        || low.contains("midday")
        || low.contains("dusk")
        || low.contains("fog")
        || low.contains("silhouette")
        || low.contains("slab")
        || low.contains("torii")
        || low.contains("beam")
        || low.contains("pillar");
    let has_vfx_or_combat = !has_physical_world
        && !has_explicit_hud
        && (low.contains("vfx")
            || low.contains("aura")
            || low.contains("shield")
            || low.contains("torso")
            || low.contains("sphere")
            || low.contains("hitbox")
            || low.contains("shuriken"));
    if has_vfx_or_combat && matches!(role.to_ascii_lowercase().as_str(), "world" | "ui" | "designer") {
        return false;
    }
    let scrubbed_world = low
        .replace("with the world's", "with_backdrop")
        .replace("with world's", "with_backdrop");
    let has_ambient_world_ref = scrubbed_world.contains("world")
        || scrubbed_world.contains("arena")
        || scrubbed_world.contains("dojo")
        || scrubbed_world.contains("palette")
        || scrubbed_world.contains("neon");
    let has_world = has_physical_world || (!has_explicit_hud && has_ambient_world_ref);
    let has_ui = has_explicit_hud
        || (!has_world
            && (low.contains("contrast") || low.contains("844x390") || low.contains("phone")));
    match role.to_ascii_lowercase().as_str() {
        "world" => has_world || !has_ui,
        "ui" | "designer" => has_ui || !has_world,
        _ => true,
    }
}

fn tool_visual_critique(
    shared: &Arc<Shared>,
    handle: &Arc<RunHandle>,
    caller: &str,
    args: &Value,
) -> Result<Value, String> {
    let (project_dir, caller_role) = {
        let st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
        let role = st
            .agent_index(caller)
            .map(|i| st.roster[i].role.clone())
            .unwrap_or_else(|| caller.to_string());
        (st.project_dir.clone(), role)
    };
    let mut res = run_visual_self_critique(shared, &project_dir, args)?;
    let passed = res.get("passed").and_then(Value::as_bool).unwrap_or(true);
    let vision_passed = res.get("vision_passed").and_then(Value::as_bool).unwrap_or(passed);
    let score_10 = res.get("score_10").and_then(Value::as_u64).unwrap_or(0);
    let source_key = if !passed && vision_passed && score_10 >= 7 {
        "blocking_defects"
    } else {
        "defects"
    };
    let raw_defects: Vec<String> = res
        .get(source_key)
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
        .unwrap_or_default();
    let domain_defects: Vec<String> = raw_defects
        .iter()
        .filter(|d| defect_relevant_to_role(&caller_role, d))
        .cloned()
        .collect();
    let domain_blocked = !passed && (!domain_defects.is_empty() || raw_defects.is_empty());
    let defects_summary = if domain_defects.is_empty() {
        "visual_critique failed".to_string()
    } else {
        domain_defects.iter().take(3).cloned().collect::<Vec<_>>().join("; ")
    };
    if let Some(obj) = res.as_object_mut() {
        obj.insert("domain_passed".to_string(), json!(!domain_blocked));
        obj.insert("domain_relevant_defects".to_string(), json!(domain_defects));
    }
    let mut st = handle.state.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(tid) = st.roster.iter().find(|a| a.name.eq_ignore_ascii_case(caller)).and_then(|a| a.current_task_id.clone()) {
        if !domain_blocked {
            st.visual_critique_blocks.remove(&tid);
        } else {
            st.visual_critique_blocks.insert(tid, defects_summary);
        }
    }
    Ok(res)
}

fn tool_blender_build_map(
    shared: &Arc<Shared>,
    handle: &Arc<RunHandle>,
    args: &Value,
) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
    crate::mesh::build_map_kit(data_dir, Some(&project_dir), args, None)
}

fn tool_audio_generate(
    shared: &Arc<Shared>,
    handle: &Arc<RunHandle>,
    args: &Value,
) -> Result<Value, String> {
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
    let store = crate::secrets::SecretStore::for_data_dir(data_dir);
    let actx = crate::tool_adapters::InvokeCtx {
        data_dir,
        assets_root: &shared.assets_root,
        store: &store,
        project_dir: Some(&project_dir),
    };
    let explicit = args.get("adapter_id").and_then(Value::as_str);
    if let Some(res) = crate::tool_adapters::maybe_invoke_override(&actx, "audio_gen", explicit, args) {
        return res;
    }
    crate::audio_synth::generate_audio_asset_for_project(data_dir, Some(&project_dir), args)
}

fn percent_encode_query_value(s: &str) -> String {
    use std::fmt::Write;
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~') {
            out.push(b as char);
        } else {
            let _ = write!(&mut out, "%{b:02X}");
        }
    }
    out
}

fn parse_arg_flag(args: &Value, key: &str) -> Option<bool> {
    let v = args.get(key)?;
    if let Some(b) = v.as_bool() {
        return Some(b);
    }
    if let Some(n) = v.as_i64() {
        return Some(n != 0);
    }
    v.as_str().and_then(|s| match s.trim().to_ascii_lowercase().as_str() {
        "1" | "true" | "yes" => Some(true),
        "0" | "false" | "no" => Some(false),
        _ => None,
    })
}

fn creator_hub_status_path(args: &Value) -> String {
    let check_login = parse_arg_flag(args, "check_login").unwrap_or(true);
    let save_creator = parse_arg_flag(args, "save_creator").unwrap_or(check_login);
    let mut params = Vec::with_capacity(3);
    if let Some(cdp) = args
        .get("cdp_url")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        params.push(format!("cdp_url={}", percent_encode_query_value(cdp)));
    }
    params.push(format!("check_login={}", if check_login { "1" } else { "0" }));
    params.push(format!("save_creator={}", if save_creator { "1" } else { "0" }));
    format!("/api/creator-hub/status?{}", params.join("&"))
}

fn normalize_universe_set_args(args: &Value) -> Value {
    if args.get("settings").is_some() {
        return args.clone();
    }
    let Some(obj) = args.as_object() else {
        return args.clone();
    };
    const FIELDS: &[&str] = &[
        "displayName",
        "description",
        "visibility",
        "voiceChatEnabled",
        "desktopEnabled",
        "mobileEnabled",
        "tabletEnabled",
        "consoleEnabled",
        "vrEnabled",
    ];
    if !FIELDS.iter().any(|k| obj.contains_key(*k)) {
        return args.clone();
    }
    let mut settings = serde_json::Map::new();
    for (k, v) in obj {
        if k != "task_id" {
            settings.insert(k.clone(), v.clone());
        }
    }
    json!({ "settings": settings })
}

fn run_opencloud_route(
    shared: &Arc<Shared>,
    handle: &Arc<RunHandle>,
    method: &str,
    path: &str,
    args: &Value,
) -> Result<Value, String> {
    let (route_path, route_query) = path.split_once('?').unwrap_or((path, ""));
    let project_dir = handle.state.lock().unwrap_or_else(|e| e.into_inner()).project_dir.clone();
    let mut body = args.clone();
    if route_path == "/api/art/generate" && body.get("provider").is_none() {
        if let Some(prov) = shared.config.lock().unwrap_or_else(|e| e.into_inner()).image_provider.clone() {
            if !prov.is_empty() {
                body["provider"] = json!(prov);
            }
        }
    }
    let data_dir = shared.data_dir.as_deref().unwrap_or(&shared.assets_root);
    let store = crate::secrets::SecretStore::for_data_dir(data_dir);
    let resolver = |_: &str| Some(project_dir.clone());
    let active_project = if route_path == "/api/creator-hub/setup" {
        None
    } else {
        Some(project_dir.clone())
    };
    let ctx = crate::opencloud::Ctx {
        data_dir,
        store,
        resolve: &resolver,
        active_project,
    };
    match crate::opencloud::route(&ctx, method, route_path, route_query, &body) {
        Some(crate::opencloud::Reply::Json(code, val)) => {
            if code < 400
                && (val.get("ok").and_then(|v| v.as_bool()) != Some(false)
                    || is_action_required_value(&val))
            {
                Ok(val)
            } else {
                Err(val
                    .get("error")
                    .or_else(|| val.get("message"))
                    .and_then(|v| v.as_str())
                    .map(String::from)
                    .unwrap_or_else(|| format!("request failed with HTTP {code}: {val}")))
            }
        }
        Some(crate::opencloud::Reply::Bytes(mime, bytes)) => {
            Ok(json!({ "ok": true, "mime": mime, "bytes": bytes.len() }))
        }
        None => Err(format!("opencloud route not available: {route_path}")),
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn chat_thumbnails_serve_only_pictures_inside_the_game() {
        let dir = std::env::temp_dir().join(format!("openro-thumb-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("art")).unwrap();
        std::fs::write(dir.join("art/a.png"), b"png").unwrap();
        std::fs::write(dir.join("notes.txt"), b"x").unwrap();
        assert_eq!(super::read_project_image(&dir, "art/a.png").unwrap().0, "image/png");
        for bad in ["notes.txt", "../a.png", "/etc/hostname.png", ".git/x.png"] {
            assert!(super::read_project_image(&dir, bad).is_err(), "{bad}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }

    use super::*;

    #[test]
    fn quota_parser_extracts_reset_duration() {
        let err = "The Gemini model is out of quota for now, so nothing was built. Its quota resets in 2h13m. Wait until then.";
        let (phrase, ms) = parse_quota_error(err).expect("quota detected");
        assert_eq!(phrase.as_deref(), Some("2h13m"));
        assert_eq!(ms, (2 * 3600 + 13 * 60) * 1000);

        let (p2, ms2) = parse_quota_error("429 rate limit resets in 250ms").unwrap();
        assert_eq!(p2.as_deref(), Some("250ms"));
        assert_eq!(ms2, 250);

        assert!(parse_quota_error("connection refused").is_none());
        // Never mistake TCP port numbers containing "429" for HTTP 429 quota errors.
        assert!(parse_quota_error("http://127.0.0.1:42917/v1/chat/completions: status code 502").is_none());
        assert!(parse_quota_error("http://127.0.0.1:34298/v1/chat/completions: status code 503").is_none());
        assert!(parse_quota_error("http://127.0.0.1:42917/v1/chat/completions: status code 429").is_some());
    }

    #[test]
    fn rel_path_normalization_blocks_escapes_and_internal_dirs() {
        let dir = std::env::temp_dir().join(format!("openro-team-path-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        assert_eq!(
            normalize_rel_path(&dir, "./src\\server//Main.server.luau", true).unwrap(),
            "src/server/Main.server.luau"
        );
        assert!(normalize_rel_path(&dir, "../escape.luau", true).is_err());
        assert!(normalize_rel_path(&dir, ".", true).is_err());
        assert!(normalize_rel_path(&dir, "./", true).is_err());
        assert!(normalize_rel_path(&dir, ".openro/teamwork/board.jsonl", true).is_err());
        assert!(normalize_rel_path(&dir, ".git/config", false).is_err());
        assert!(normalize_rel_path(&dir, "build/out.rbxlx", true).is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn game_code_and_lune_tool_classification() {
        let mk = |kind: TaskKind, files: &[&str]| Task {
            id: "t1".into(),
            title: "x".into(),
            description: "x".into(),
            kind,
            owner: "builder".into(),
            verifier: "verifier".into(),
            status: TaskStatus::AwaitingVerification,
            claimed_files: files.iter().map(|s| (*s).to_string()).collect(),
            written_files: Vec::new(),
            depends_on: Vec::new(),
            result_summary: None,
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 0,
            updated_at_ms: 0,
            last_edit_ms: 0,
        };
        let lune_only = mk(TaskKind::Other, &["tools/econ-sim/sim.luau"]);
        assert!(!lune_only.is_game_code());
        assert!(lune_only.is_lune_tool());

        // #44: explicit GameCode kind with non-empty docs/tools files still skips Studio playtest
        let lune_mislabeled = mk(TaskKind::GameCode, &["docs/ECONOMY.md", "tools/econ-sim/sim.luau"]);
        assert!(!lune_mislabeled.is_game_code());
        assert!(lune_mislabeled.is_lune_tool());

        let docs_mislabeled = mk(TaskKind::GameCode, &["docs/GDD.md"]);
        assert!(!docs_mislabeled.is_game_code());
        assert!(!docs_mislabeled.is_lune_tool());

        let empty_code = mk(TaskKind::GameCode, &[]);
        assert!(empty_code.is_game_code());

        let ui_code = mk(TaskKind::Other, &["ui/Shop.luau"]);
        assert!(ui_code.is_game_code());
        assert!(!ui_code.is_lune_tool());

        let src_code = mk(TaskKind::Docs, &["src/shared/Rates.luau"]);
        assert!(src_code.is_game_code());
        assert!(!src_code.is_lune_tool());

        let mixed = mk(TaskKind::Other, &["tools/sim.luau", "src/server/Main.server.luau"]);
        assert!(mixed.is_game_code());
        assert!(!mixed.is_lune_tool());
    }

    #[test]
    fn history_compaction_and_web_fetch_cap() {
        assert_eq!(resolve_web_fetch_max_chars(&json!({})), 6_000);
        assert_eq!(resolve_web_fetch_max_chars(&json!({ "max_chars": 50_000 })), 10_000);
        assert_eq!(resolve_web_fetch_max_chars(&json!({ "max_chars": 100 })), 512);
        assert_eq!(resolve_web_fetch_max_chars(&json!({ "max_chars": 4_000 })), 4_000);

        let big_doc = "X".repeat(2_000);
        let big_web = "W".repeat(8_000);
        let recent_doc = "R".repeat(2_000);
        let mut msgs = vec![
            json!({ "role": "system", "content": "sys" }),
            json!({ "role": "user", "content": "New board messages:\n#1 sys: go\n\nTasks:\n- t1" }),
            json!({
                "role": "assistant",
                "content": json!({
                    "tool": "project_write_file",
                    "args": { "path": "docs/OLD.md", "content": big_doc }
                }).to_string()
            }),
            json!({
                "role": "user",
                "content": format!("tool_result (web_fetch): {{\"ok\":true,\"url\":\"https://example.com\",\"text\":\"{big_web}\"}}")
            }),
            json!({
                "role": "assistant",
                "content": json!({
                    "tool": "project_write_file",
                    "args": { "path": "docs/MID.md", "content": recent_doc }
                }).to_string()
            }),
            json!({ "role": "user", "content": "tool_result (project_write_file): {\"path\":\"docs/MID.md\"}" }),
            json!({ "role": "assistant", "content": "{\"done\":true,\"summary\":\"finished\"}" }),
        ];

        compact_agent_history(&mut msgs);

        let compacted_board = msgs[1]["content"].as_str().unwrap();
        assert!(!compacted_board.contains("Tasks:\n"), "{compacted_board}");

        let old_asst = msgs[2]["content"].as_str().unwrap();
        assert!(!old_asst.contains(&"X".repeat(500)), "{old_asst}");
        assert!(old_asst.contains("compacted"), "{old_asst}");
        assert!(!old_asst.contains('\n'), "{old_asst}");

        // Within the 56 KiB / 8-turn retention window (#59), the 8 KB web_fetch result stays intact!
        let retained_web = msgs[3]["content"].as_str().unwrap();
        assert!(retained_web.starts_with("tool_result (web_fetch):"), "{retained_web}");
        assert!(retained_web.contains(&big_web));

        // Last 2 assistant turns remain uncompacted.
        assert!(msgs[4]["content"].as_str().unwrap().contains(&recent_doc));
        assert!(msgs[5]["content"].as_str().unwrap().starts_with("tool_result (project_write_file):"));

        // Pushing total tool_result bytes over the 256 KiB retention window compacts oldest turns
        // while keeping the newest turns intact and total prompt well below 384 KiB.
        let mut big_msgs = vec![json!({ "role": "system", "content": "sys" })];
        for i in 0..8 {
            big_msgs.push(json!({ "role": "assistant", "content": format!("{{\"tool\":\"project_read_file\",\"args\":{{\"path\":\"src/f{i}.luau\"}}}}") }));
            big_msgs.push(json!({
                "role": "user",
                "content": format!("tool_result (project_read_file): {{\"path\":\"src/f{i}.luau\",\"content\":\"M{i}_{}\"}}", "Z".repeat(40_000))
            }));
        }
        compact_agent_history(&mut big_msgs);
        assert!(big_msgs[2]["content"].as_str().unwrap().starts_with("[compacted tool_result"), "{}", big_msgs[2]);
        assert!(big_msgs[4]["content"].as_str().unwrap().starts_with("[compacted tool_result"), "{}", big_msgs[4]);
        let newest = big_msgs.last().unwrap()["content"].as_str().unwrap();
        assert!(newest.starts_with("tool_result (project_read_file):"), "{newest}");
        assert!(newest.contains("M7_"));
        let total_bytes: usize = big_msgs
            .iter()
            .filter_map(|m| m["content"].as_str())
            .map(str::len)
            .sum();
        assert!(total_bytes <= HISTORY_TOTAL_PROMPT_BUDGET_BYTES, "total={total_bytes}");

        // Exceeding 24 recent turns also compacts older turns even when each tool_result is small.
        let mut many_turns = vec![json!({ "role": "system", "content": "sys" })];
        for i in 0..27 {
            many_turns.push(json!({ "role": "assistant", "content": "{\"done\":false}" }));
            many_turns.push(json!({
                "role": "user",
                "content": format!("tool_result (project_read_file): {{\"path\":\"src/s{i}.luau\",\"content\":\"tiny_{i}\"}}")
            }));
        }
        compact_agent_history(&mut many_turns);
        // Turns 0, 1, 2 exceed the 24-turn retention cap -> compacted; turns 3..=26 (24 turns) kept!
        assert!(many_turns[2]["content"].as_str().unwrap().starts_with("[compacted tool_result"), "{}", many_turns[2]);
        assert!(many_turns[6]["content"].as_str().unwrap().starts_with("[compacted tool_result"), "{}", many_turns[6]);
        assert!(many_turns[8]["content"].as_str().unwrap().starts_with("tool_result (project_read_file):"), "{}", many_turns[8]);

        // Running compaction again is idempotent.
        let snapshot = msgs.clone();
        compact_agent_history(&mut msgs);
        assert_eq!(msgs, snapshot);
        let big_snapshot = big_msgs.clone();
        compact_agent_history(&mut big_msgs);
        assert_eq!(big_msgs, big_snapshot);

        // #309: 175+ dead stub pairs (~100 KiB) fold into one rolling summary so a
        // fresh 35 KiB file read from 1 turn ago is NEVER compacted out.
        let mut long_msgs = vec![json!({ "role": "system", "content": "sys" })];
        for i in 0..85 {
            long_msgs.push(json!({
                "role": "assistant",
                "content": format!(r#"{{"tool":"project_read_file","args":{{"path":"src/old_{i}.luau"}}}}"#)
            }));
            long_msgs.push(json!({
                "role": "user",
                "content": format!("[compacted tool_result (project_read_file, 2000 bytes) for src/old_{i}.luau; {}]", "s".repeat(900))
            }));
        }
        let hud_read = format!("tool_result (project_read_file): {{\"path\":\"src/client/Hud.luau\",\"content\":\"HUD_SENTINEL_{}\"}}", "h".repeat(34_000));
        let kit_read = format!("tool_result (project_read_file): {{\"path\":\"src/shared/UiKit.luau\",\"content\":\"KIT_SENTINEL_{}\"}}", "k".repeat(12_000));
        long_msgs.push(json!({ "role": "assistant", "content": r#"{"tool":"project_read_file","args":{"path":"src/client/Hud.luau"}}"# }));
        long_msgs.push(json!({ "role": "user", "content": hud_read }));
        long_msgs.push(json!({ "role": "assistant", "content": r#"{"tool":"project_read_file","args":{"path":"src/shared/UiKit.luau"}}"# }));
        long_msgs.push(json!({ "role": "user", "content": kit_read }));

        compact_agent_history(&mut long_msgs);
        assert!(long_msgs.len() <= 51, "expected folding, len={}", long_msgs.len());
        let joined: String = long_msgs.iter().filter_map(|m| m["content"].as_str()).collect::<Vec<_>>().join("\n");
        assert!(joined.contains("HUD_SENTINEL_"), "35 KiB Hud read 1 turn ago must stay intact");
        assert!(joined.contains("KIT_SENTINEL_"), "12 KiB UiKit read must stay intact");
    }

    #[test]
    fn poisoned_text_only_refusal_is_detected_pruned_and_latest_board_wake_retained() {
        // Curly and straight apostrophe text-only refusals are rejected.
        let curly = "{\"done\":true,\"summary\":\"I can\u{2019}t edit files or run project tools in this text-only session, so I can\u{2019}t complete or submit t10/t11.\"}";
        assert!(is_text_only_tool_refusal(curly));
        assert!(is_text_only_tool_refusal("{\"done\":false,\"summary\":\"You have no tools here, cannot edit files\"}"));
        // Real tool steps must never be treated as a refusal even if args mention text-only.
        assert!(!is_text_only_tool_refusal("{\"tool\":\"project_write_file\",\"args\":{\"path\":\"docs/note.md\",\"content\":\"text-only check\"}}"));
        assert!(!is_text_only_tool_refusal("{\"done\":true,\"summary\":\"All tasks verified and complete.\"}"));

        let steer_1600 = format!("New board messages:\n#63 director: {}", "Keep going. ".repeat(140));
        assert!(steer_1600.len() > 1_200 && steer_1600.len() < 4_096);
        let persisted = json!({
            "name": "builder",
            "role": "builder",
            "chat_id": "chat-1",
            "messages": [
                { "role": "system", "content": "sys" },
                { "role": "user", "content": format!("New board messages:\n#1 old: {}", "Old text. ".repeat(160)) },
                { "role": "assistant", "content": "{\"tool\":\"project_read_file\",\"args\":{\"path\":\"a.luau\"}}" },
                { "role": "user", "content": "tool_result (project_read_file): {\"ok\":true}" },
                { "role": "user", "content": format!("{steer_1600}\n\nTasks:\n- t10 [changes_requested]") },
                { "role": "assistant", "content": "{\"tool\":\"project_read_file\",\"args\":{\"path\":\"b.luau\"}}" },
                { "role": "user", "content": "tool_result (project_read_file): {\"ok\":true}" },
                { "role": "assistant", "content": "{\"tool\":\"project_read_file\",\"args\":{\"path\":\"c.luau\"}}" },
                { "role": "user", "content": "tool_result (project_read_file): {\"ok\":true}" },
                { "role": "assistant", "content": curly },
                { "role": "assistant", "content": "{\"done\":true,\"summary\":\"I cannot edit files in this text-only session.\"}" },
                { "role": "user", "content": "Continue your assigned work." }
            ]
        });

        let rec = AgentRecord::from_persisted_json(&persisted).expect("parse persisted agent");
        // Both poisoned assistant refusals pruned; tool reminder appended.
        assert!(
            rec.messages.iter().all(|m| {
                let c = m["content"].as_str().unwrap_or("");
                !(m["role"] == "assistant" && is_text_only_tool_refusal(c))
            }),
            "poisoned refusals must be pruned on load: {:?}",
            rec.messages
        );
        assert!(
            rec.messages
                .last()
                .and_then(|m| m["content"].as_str())
                .is_some_and(|c| c.starts_with(TOOL_REFUSAL_REMINDER_PREFIX)),
            "tool reminder should be appended after pruning: {:?}",
            rec.messages
        );
        // Latest New board messages: prompt (~1.6 KiB <= 4 KiB) stayed uncompacted while older >1.2 KiB board update compacted.
        assert!(
            rec.messages[1]["content"].as_str().unwrap().starts_with("[compacted update"),
            "older >1.2 KiB update should still compact: {}",
            rec.messages[1]["content"]
        );
        assert!(
            rec.messages
                .iter()
                .any(|m| m["content"].as_str().is_some_and(|c| c.starts_with("New board messages:\n#63 director:"))),
            "latest <=4 KiB New board messages prompt must stay uncompacted: {:?}",
            rec.messages
        );
    }

    #[test]
    fn manifest_patch_aliases_products_id_to_key() {
        let mut patch = json!({
            "task_id": "t4",
            "products": [
                { "id": "pass_vip", "kind": "game_pass", "name": "VIP", "priceRobux": 349 },
                { "key": "prod_gems", "id": "ignored_id", "kind": "developer_product", "name": "Gems", "priceRobux": 99 }
            ]
        });
        normalize_manifest_patch_aliases(&mut patch);
        assert!(patch.get("task_id").is_none());
        assert_eq!(patch["products"][0]["key"], "pass_vip");
        assert!(patch["products"][0].get("id").is_none());
        assert_eq!(patch["products"][1]["key"], "prod_gems");
    }

    #[test]
    fn generated_asset_collection_and_asset_ids_non_runtime_classification() {
        let paths = collect_generated_asset_paths(
            "mesh_generate",
            &json!({
                "project_files": ["assets/meshes/altar.obj", "assets/meshes/altar.manifest.json"],
                "project_manifest": "assets/meshes/manifest.json",
                "asset_ids_luau": { "path": "src/shared/AssetIds.luau" }
            }),
        );
        assert_eq!(
            paths,
            vec![
                "assets/meshes/altar.obj",
                "assets/meshes/altar.manifest.json",
                "assets/meshes/manifest.json",
                "src/shared/AssetIds.luau",
            ]
        );

        let mesh_task = Task {
            id: "t1".into(),
            title: "Hub mesh".into(),
            description: "x".into(),
            kind: TaskKind::Mesh,
            owner: "art".into(),
            verifier: "verifier".into(),
            status: TaskStatus::AwaitingVerification,
            claimed_files: vec!["assets/models/**".into()],
            written_files: vec![
                "assets/meshes/altar.obj".into(),
                "assets/meshes/manifest.json".into(),
                "src/shared/AssetIds.luau".into(),
            ],
            depends_on: Vec::new(),
            result_summary: None,
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 0,
            updated_at_ms: 0,
            last_edit_ms: 0,
        };
        assert!(!mesh_task.is_game_code());
    }

    #[test]
    fn transient_error_classifier_and_backoff_schedule() {
        assert!(is_transient_model_error(
            "failed to start conversation: backend returned an empty conversation id"
        ));
        assert!(is_transient_model_error(
            "The model did not answer: http status 502 Bad Gateway"
        ));
        assert!(is_transient_model_error("503 Service Unavailable"));
        assert!(is_transient_model_error("stream timed out while reading"));
        assert!(is_transient_model_error("io error: connection reset by peer"));
        assert!(is_transient_model_error(
            "The local OpenCode CLI returned no text, so nothing was built. (Details: status=Ok(ExitStatus(0)) events={\"type\":\"step_finish\",\"part\":{\"reason\":\"stop\"}})"
        ));

        // Quota errors must stay handled by quota backoff, not generic transient retry.
        assert!(!is_transient_model_error("429 quota reached resets in 200ms"));
        // Do not confuse port numbers or non-transient errors with HTTP 502/503.
        assert!(!is_transient_model_error("dial tcp 127.0.0.1:50234 refused"));
        assert!(!is_transient_model_error("dial tcp 127.0.0.1:502 refused"));
        assert!(!is_transient_model_error("401 unauthorized invalid api key"));

        assert_eq!(transient_retry_backoff_ms_with_cap(0, None), 5_000);
        assert_eq!(transient_retry_backoff_ms_with_cap(1, None), 15_000);
        assert_eq!(transient_retry_backoff_ms_with_cap(0, Some(50)), 50);
    }
    #[test]
    fn transient_go_401_is_separate_from_permanent_401() {
        // Planted-bug guard: the existing permanent-401 contract is untouched.
        assert!(!is_transient_model_error("401 unauthorized invalid api key"));
        let tagged = crate::model::credential_retry_error("opencode-go", "high", 401);
        assert!(crate::model::is_credential_retry_error(&tagged));
        assert!(!is_transient_model_error(&tagged));
        assert!(!crate::model::is_credential_retry_error("401 unauthorized invalid api key"));
    }

    #[test]
    fn activity_step_ring_is_bounded_to_twenty() {
        let mut a = AgentRecord {
            name: "builder".into(), role: "builder".into(), brief: None,
            model_id: "test".into(), state: AgentWorkState::Working, killed: false,
            chat_id: "team-1".into(), cursor_seq: 0, turns: 0, trace_count: 0,
            last_post_seq: None, current_task_id: None, last_error: None,
            updated_at_ms: 0, generation: 1, parked_at_seq: None, messages: Vec::new(),
            current_tool: String::new(), current_target: String::new(),
            current_summary: String::new(), current_thought: String::new(), current_started_ms: 0,
            active_model_call: None, recent_steps: Vec::new(), credential_resumes: 0,
        };
        for i in 0..25 {
            a.push_activity_step(i, "tool_call", "project_read_file", "x.luau", "reading", true);
        }
        assert_eq!(a.recent_steps.len(), 20);
        assert_eq!(a.recent_steps[0]["at_ms"], json!(5));
        assert_eq!(a.recent_steps[19]["at_ms"], json!(24));
        assert_eq!(a.to_json()["recent_steps"].as_array().unwrap().len(), 20);
    }

    #[test]
    fn trace_entries_drive_live_activity_fields() {
        let scratch = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .unwrap_or_else(|| std::path::Path::new("."));
        let dir = scratch
            .join("v151-tests")
            .join(format!("trace-{}-{}", std::process::id(), now_ms()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("traces")).unwrap();
        let board = Board::open(dir.join("board.jsonl")).unwrap();
        let roster = vec![AgentRecord {
            name: "builder".into(), role: "builder".into(), brief: None,
            model_id: "test".into(), state: AgentWorkState::Working, killed: false,
            chat_id: "team-trace".into(), cursor_seq: 0, turns: 0, trace_count: 0,
            last_post_seq: None, current_task_id: None, last_error: None,
            updated_at_ms: 1, generation: 1, parked_at_seq: None, messages: Vec::new(),
            current_tool: String::new(), current_target: String::new(),
            current_summary: String::new(), current_thought: String::new(), current_started_ms: 0,
            active_model_call: None, recent_steps: Vec::new(), credential_resumes: 0,
        }];
        let mut st = RunState {
            id: "team-trace".into(), goal: String::new(), project_id: None,
            project_dir: dir.clone(), storage_dir: dir, status: RunStatus::Running,
            model_id: "test".into(), provider: "test".into(), created_at_ms: 1,
            updated_at_ms: 1, board, roster, tasks: Vec::new(),
            claims: BTreeMap::new(), next_task_num: 1, events: VecDeque::new(),
            next_event_seq: 1, stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };

        st.append_trace("builder", 1, "prompt", "Sending model turn", json!({}));
        assert!(st.roster[0].active_model_call.is_some());
        st.append_trace("builder", 1, "tool_call", "Calling tool", json!({
            "tool": "project_write_file", "args": { "path": "src/client/UI.luau" },
        }));
        assert_eq!(st.roster[0].current_tool, "project_write_file");
        assert_eq!(st.roster[0].current_target, "src/client/UI.luau");
        assert!(st.roster[0].current_started_ms > 0);
        st.append_trace("builder", 1, "tool_result", "tool -> ok", json!({
            "tool": "project_write_file", "ok": true,
        }));
        assert!(st.roster[0].current_tool.is_empty());
        st.append_trace("builder", 1, "model_reply", "Received model step", json!({}));
        assert!(st.roster[0].active_model_call.is_none());
        st.append_trace("builder", 1, "transient_retry", "retrying", json!({}));
        let v = st.roster[0].to_json();
        assert_eq!(v["recent_steps"].as_array().unwrap().len(), 3);
        assert_eq!(v["recent_steps"][0]["kind"], json!("tool_call"));
        assert_eq!(v["recent_steps"][1]["ok"], json!(true));
        assert_eq!(v["recent_steps"][2]["kind"], json!("transient_retry"));
    }

    #[test]
    fn turn_tool_result_cap_and_read_only_classifier() {
        assert!(!is_write_or_submit_tool("project_read_file"));
        assert!(!is_write_or_submit_tool("project_files"));
        assert!(!is_write_or_submit_tool("project_grep"));
        assert!(!is_write_or_submit_tool("luau_check"));
        assert!(!is_write_or_submit_tool("project_check"));
        assert!(!is_write_or_submit_tool("board_read"));
        assert!(!is_write_or_submit_tool("evidence_list"));
        assert!(!is_write_or_submit_tool("unknowns_list"));
        assert!(!is_write_or_submit_tool("mechanics_check"));
        assert!(!is_write_or_submit_tool("study_status"));
        assert!(is_write_or_submit_tool("project_write_file"));
        assert!(is_write_or_submit_tool("project_edit_file"));
        assert!(is_write_or_submit_tool("project_format"));
        assert!(is_write_or_submit_tool("evidence_record"));
        assert!(is_write_or_submit_tool("unknown_add"));
        assert!(is_write_or_submit_tool("unknown_update"));
        assert!(is_write_or_submit_tool("submit_task"));
        assert!(is_write_or_submit_tool("adapter_invoke"));

        // 19 x 6 KB reads (~114 KB) get capped <= 96 KiB while summarizing overflowed steps.
        let batch: Vec<String> = (0..19)
            .map(|i| {
                format!(
                    "tool_result (project_read_file): {{\"path\":\"src/f{i:02}.luau\",\"content\":\"{}\"}}",
                    "A".repeat(6_000)
                )
            })
            .collect();
        let capped = cap_turn_tool_results(&batch, false, true);
        assert!(capped.len() <= MAX_TURN_TOOL_RESULT_BYTES, "len={}", capped.len());
        assert!(capped.contains("capped at 96 KiB"));
        assert!(capped.contains("[omitted overflow:"));

        // Single huge 40 KB result also stays UTF-8 safe & <= 96 KiB.
        let huge = vec![format!("tool_result (project_files): {}", "é".repeat(20_000))];
        let capped_single = cap_turn_tool_results(&huge, false, false);
        assert!(capped_single.len() <= MAX_TURN_TOOL_RESULT_BYTES);
    }

    struct EnvRestore(Vec<(String, Option<String>)>);
    impl EnvRestore {
        fn set(pairs: &[(&str, &str)]) -> Self {
            let mut prev = Vec::new();
            for (k, v) in pairs {
                prev.push(((*k).to_string(), std::env::var(k).ok()));
                std::env::set_var(k, v);
            }
            EnvRestore(prev)
        }
    }
    impl Drop for EnvRestore {
        fn drop(&mut self) {
            for (k, old) in self.0.drain(..).rev() {
                match old {
                    Some(v) => std::env::set_var(&k, v),
                    None => std::env::remove_var(&k),
                }
            }
        }
    }

    #[test]
    fn cloud_and_creator_hub_tools_end_to_end_gap_70() {
        use std::io::Read as _;
        use std::net::TcpListener;
        use std::sync::atomic::AtomicBool;
        use std::time::{SystemTime, UNIX_EPOCH};

        static TEST_ENV_LOCK: Mutex<()> = Mutex::new(());
        let _env_guard = TEST_ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());

        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        // Not under CARGO_TARGET_DIR: the project file listing skips any folder named "target".
        let base_tmp = std::env::temp_dir();
        let root = base_tmp.join(format!("openro-team-gap70-{}-{nanos}", std::process::id()));
        let data_dir = root.join("data");
        let secrets_dir = root.join("secrets");
        let project_dir = data_dir.join("projects").join("uacg-team");
        std::fs::create_dir_all(project_dir.join("art/store")).unwrap();
        std::fs::create_dir_all(project_dir.join("src/shared")).unwrap();
        std::fs::create_dir_all(project_dir.join("build/builds")).unwrap();

        let png_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";
        let png = crate::assets::decode_base64(png_b64).unwrap();
        std::fs::write(project_dir.join("art/store/icon.png"), &png).unwrap();
        std::fs::write(project_dir.join("build/game.rbxl"), b"MOCK_RBXL").unwrap();
        std::fs::write(
            project_dir.join("build/builds/b1.json"),
            json!({ "build_id": "b1", "path": "build/game.rbxl", "at": 1 }).to_string(),
        )
        .unwrap();
        std::fs::write(
            project_dir.join("openro.project.json"),
            json!({
                "version": 1,
                "name": "Untitled Card Arena",
                "universeId": null,
                "placeId": null,
                "products": [
                    { "key": "vip", "kind": "game_pass", "name": "VIP", "description": "VIP pass", "priceRobux": 349, "priceApproved": true }
                ]
            })
            .to_string(),
        )
        .unwrap();

        let mock_cmd = root.join("mock_creator_hub.py");
        std::fs::write(
            &mock_cmd,
            r#"#!/usr/bin/env python3
import argparse, json, os, sys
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
        "browser_version": "Chrome/135.0-mock",
        "logged_in": args.check_login,
        "user": {"id": "1170918805", "name": "Chrono_H3X", "displayName": "Chrono"} if args.check_login else None,
        "experiences": [{"universeId": "10771116814", "rootPlaceId": "112916648108736", "name": "Untitled Card Arena"}] if args.check_login else []
    }))
    sys.exit(0)

if args.action == "setup":
    if spec.get("key_name") == "TRIGGER_2FA":
        print(json.dumps({
            "ok": False,
            "status": "action_required",
            "blocked_reason": "2fa_required",
            "url": "https://create.roblox.com/dashboard/credentials",
            "message": "Complete 2FA in the open browser tab."
        }))
        sys.exit(0)
    raw_secret = "TEAMWORK_OPENCLOUD_KEY_ABC9876"
    if args.key_out and spec.get("need_key", True):
        with open(args.key_out, "w", encoding="utf-8") as f:
            f.write(raw_secret)
    print(json.dumps({
        "ok": True,
        "status": "ready",
        "user": {"id": "1170918805", "name": "Chrono_H3X", "displayName": "Chrono"},
        "universeId": "10771116814",
        "placeId": "112916648108736",
        "experience_name": "Untitled Card Arena " + raw_secret,
        "experiences": [{"universeId": "10771116814", "rootPlaceId": "112916648108736", "name": "Untitled Card Arena"}]
    }))
    sys.exit(0)

if args.action == "configure":
    configured = []
    if spec.get("private_servers"):
        configured.append("private_servers")
    if spec.get("icon_abs_path"):
        configured.append("icon")
    print(json.dumps({
        "ok": True,
        "status": "ready",
        "configured": configured,
        "manual_steps_remaining": []
    }))
    sys.exit(0)
"#,
        )
        .unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(&mock_cmd, std::fs::Permissions::from_mode(0o755)).unwrap();
        }

        // Local mock Open Cloud + OpenAI fake model HTTP endpoint.
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        listener.set_nonblocking(true).unwrap();
        let oc_port = listener.local_addr().unwrap().port();
        let stop_oc = Arc::new(AtomicBool::new(false));
        let stop_oc_thr = Arc::clone(&stop_oc);
        let model_turns = Arc::new(AtomicUsize::new(0));
        let model_turns_thr = Arc::clone(&model_turns);
        let oc_thread = std::thread::spawn(move || {
            while !stop_oc_thr.load(Ordering::SeqCst) {
                match listener.accept() {
                    Ok((mut stream, _)) => {
                        let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
                        let mut buf = Vec::new();
                        let mut chunk = [0u8; 4096];
                        let mut header_end = None;
                        let mut expected_len = 0usize;
                        loop {
                            let n = match stream.read(&mut chunk) {
                                Ok(0) | Err(_) => break,
                                Ok(n) => n,
                            };
                            buf.extend_from_slice(&chunk[..n]);
                            if header_end.is_none() {
                                if let Some(pos) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
                                    header_end = Some(pos + 4);
                                    let head = String::from_utf8_lossy(&buf[..pos]);
                                    for line in head.lines() {
                                        if let Some((k, v)) = line.split_once(':') {
                                            if k.trim().eq_ignore_ascii_case("content-length") {
                                                expected_len = v.trim().parse().unwrap_or(0);
                                            }
                                        }
                                    }
                                }
                            }
                            if let Some(he) = header_end {
                                if buf.len() >= he + expected_len {
                                    break;
                                }
                            }
                        }
                        let req_line = String::from_utf8_lossy(&buf)
                            .lines()
                            .next()
                            .unwrap_or("")
                            .to_string();
                        let mut parts = req_line.split_whitespace();
                        let method = parts.next().unwrap_or("");
                        let path = parts.next().unwrap_or("");
                        let resp_body = if method == "POST" && path == "/v1/chat/completions" {
                            let step_i = model_turns_thr.fetch_add(1, Ordering::SeqCst);
                            let content = if step_i == 0 {
                                json!({
                                    "steps": [
                                        { "tool": "creator_hub_setup", "args": { "key_name": "TRIGGER_2FA" } },
                                        { "tool": "project_write_file", "args": { "path": "src/ShouldNotExist.luau", "content": "return 1" } }
                                    ]
                                })
                                .to_string()
                            } else {
                                json!({ "done": true, "summary": "Stopped on 2fa_required blocker" }).to_string()
                            };
                            json!({
                                "choices": [{
                                    "index": 0,
                                    "message": { "role": "assistant", "content": content },
                                    "finish_reason": "stop"
                                }]
                            })
                        } else if method == "POST" && path == "/assets/v1/assets" {
                            json!({
                                "done": true,
                                "path": "operations/op-1",
                                "response": {
                                    "assetId": "777001",
                                    "moderationResult": { "moderationState": "Approved" }
                                }
                            })
                        } else if method == "GET" && path.contains("/game-passes/creator") {
                            json!({ "gamePasses": [] })
                        } else if method == "POST" && path.ends_with("/game-passes") {
                            json!({ "gamePassId": "990011" })
                        } else if method == "POST" && path.contains("versionType=Saved") {
                            json!({ "versionNumber": 7 })
                        } else if method == "POST" && path.contains("versionType=Published") {
                            json!({ "versionNumber": 8 })
                        } else if method == "GET" && path.starts_with("/cloud/v2/universes/") {
                            json!({ "displayName": "Untitled Card Arena", "visibility": "PRIVATE" })
                        } else if method == "PATCH" && path.starts_with("/cloud/v2/universes/") {
                            json!({ "displayName": "Untitled Card Arena", "visibility": "PUBLIC" })
                        } else {
                            json!({ "ok": true })
                        };
                        let body_s = resp_body.to_string();
                        let raw = format!(
                            "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                            body_s.len(),
                            body_s
                        );
                        let _ = stream.write_all(raw.as_bytes());
                        let _ = stream.flush();
                    }
                    Err(ref e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                        std::thread::sleep(Duration::from_millis(5));
                    }
                    Err(_) => break,
                }
            }
        });

        let oc_base = format!("http://127.0.0.1:{oc_port}");
        let model_base = format!("http://127.0.0.1:{oc_port}/v1");
        let _env = EnvRestore::set(&[
            ("OPENRO_SECRETS_DIR", secrets_dir.to_str().unwrap()),
            ("OPENRO_CREATOR_HUB_CMD", mock_cmd.to_str().unwrap()),
            ("OPENRO_OPENCLOUD_BASE", &oc_base),
            // No real art reviewer: this machine's Antigravity or keys must not decide the test.
            ("OPENRO_AGY_BIN", "/nonexistent/agy"),
            ("GEMINI_API_KEY", ""),
            ("OPENAI_API_KEY", ""),
        ]);

        let model = ModelClient::new(model_base.clone(), "test".into(), Some("mock-key".into()));
        let place = crate::place::LocalPlace::in_memory("TestGame".into());
        let agent = crate::agent::Agent::with_local_place(model, place);
        let shared = Arc::new(Shared::with_data_dir(
            Some(agent),
            "TestGame".into(),
            data_dir.clone(),
        ));
        {
            let mut cfg = shared.config.lock().unwrap();
            cfg.provider = Some("openai".into());
            cfg.base_url = Some(model_base);
            cfg.model_id = Some("test".into());
            cfg.api_key = Some("mock-key".into());
        }
        let mgr = Arc::clone(&shared.teamwork);

        let run_dir = project_dir.join(".openro/teamwork/team-test-70");
        std::fs::create_dir_all(run_dir.join("agents")).unwrap();
        std::fs::create_dir_all(run_dir.join("traces")).unwrap();
        let board = Board::open(run_dir.join("board.jsonl")).unwrap();

        let roster = vec![
            AgentRecord {
                name: "coordinator".into(),
                role: "coordinator".into(),
                brief: None,
                model_id: "test".into(),
                state: AgentWorkState::Waiting,
                killed: false,
                chat_id: "team-70-coord".into(),
                cursor_seq: 0,
                turns: 0,
                trace_count: 0,
                last_post_seq: None,
                current_task_id: None,
                last_error: None,
                updated_at_ms: 1,
                generation: 1,
                parked_at_seq: None,
                messages: Vec::new(),
                current_tool: String::new(),
                current_target: String::new(),
                current_summary: String::new(),
                current_started_ms: 0,
                current_thought: String::new(),
                active_model_call: None,
                recent_steps: Vec::new(),
                credential_resumes: 0,
            },
            AgentRecord {
                name: "publisher".into(),
                role: "publisher".into(),
                brief: None,
                model_id: "test".into(),
                state: AgentWorkState::Working,
                killed: false,
                chat_id: "team-70-pub".into(),
                cursor_seq: 0,
                turns: 0,
                trace_count: 0,
                last_post_seq: None,
                current_task_id: Some("t1".into()),
                last_error: None,
                updated_at_ms: 1,
                generation: 1,
                parked_at_seq: None,
                messages: Vec::new(),
                current_tool: String::new(),
                current_target: String::new(),
                current_summary: String::new(),
                current_started_ms: 0,
                current_thought: String::new(),
                active_model_call: None,
                recent_steps: Vec::new(),
                credential_resumes: 0,
            },
        ];
        let task = Task {
            id: "t1".into(),
            title: "Publish pipeline".into(),
            description: "Wire Creator Hub + Open Cloud".into(),
            kind: TaskKind::Other,
            owner: "publisher".into(),
            verifier: "verifier".into(),
            status: TaskStatus::InProgress,
            claimed_files: vec!["openro.project.json".into()],
            written_files: Vec::new(),
            depends_on: Vec::new(),
            result_summary: None,
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 1,
            updated_at_ms: 1,
            last_edit_ms: 0,
        };
        let state = RunState {
            id: "team-test-70".into(),
            goal: "Test Open Cloud & Creator Hub tools".into(),
            project_id: Some("uacg-team".into()),
            project_dir: project_dir.clone(),
            storage_dir: run_dir,
            status: RunStatus::Running,
            model_id: "test".into(),
            provider: "test".into(),
            created_at_ms: 1,
            updated_at_ms: 1,
            board,
            roster,
            tasks: vec![task],
            claims: BTreeMap::new(),
            next_task_num: 2,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        // 1. Prompt documentation & tool classifiers
        {
            let st = handle.state.lock().unwrap();
            for idx in [0usize, 1usize] {
                let prompt = build_role_system_prompt(&st, idx);
                for tool in [
                    "opencloud_status",
                    "creator_hub_status",
                    "creator_hub_setup",
                    "creator_hub_configure",
                    "assets_authorise",
                    "assets_upload",
                    "assets_codegen",
                    "products_sync",
                    "products_codegen",
                    "project_publish",
                    "universe_get",
                    "universe_set",
                ] {
                    assert!(prompt.contains(tool), "role idx={idx} missing {tool}");
                }
                assert!(prompt.contains("confirm"));
                assert!(prompt.contains("action_required"));
            }
            let product_task = Task {
                written_files: vec!["src/shared/ProductIds.luau".into()],
                ..st.tasks[0].clone()
            };
            assert!(!product_task.is_game_code());
        }
        assert!(!is_write_or_submit_tool("opencloud_status"));
        assert!(!is_write_or_submit_tool("creator_hub_status"));
        assert!(!is_write_or_submit_tool("universe_get"));
        for w in [
            "creator_hub_setup",
            "creator_hub_configure",
            "assets_authorise",
            "assets_upload",
            "assets_codegen",
            "products_sync",
            "products_codegen",
            "project_publish",
            "universe_set",
        ] {
            assert!(is_write_or_submit_tool(w), "{w} must count as write tool");
        }

        // 2. Query string construction & non-loopback rejection
        assert_eq!(
            creator_hub_status_path(&json!({})),
            "/api/creator-hub/status?check_login=1&save_creator=1"
        );
        assert_eq!(
            creator_hub_status_path(&json!({
                "cdp_url": "http://127.0.0.1:9222",
                "check_login": false
            })),
            "/api/creator-hub/status?cdp_url=http%3A%2F%2F127.0.0.1%3A9222&check_login=0&save_creator=0"
        );
        let bad_cdp = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "creator_hub_status",
            &json!({ "cdp_url": "http://192.168.1.99:9222" }),
        );
        assert!(bad_cdp.is_err());

        // 3. Coordinator checks creator_hub_status (query check_login=1&save_creator=1) & opencloud_status
        let ch_status = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "creator_hub_status",
            &json!({}),
        )
        .expect("creator_hub_status");
        assert_eq!(ch_status["logged_in"], true);
        assert_eq!(ch_status["creator"]["userId"], "1170918805");
        let oc_before = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "opencloud_status",
            &json!({}),
        )
        .expect("opencloud_status");
        assert_eq!(oc_before["has_key"], false);
        assert_eq!(oc_before["creator"]["userId"], "1170918805");

        // 4. 2FA blocker propagates cleanly as action_required (no bypass, no saved key),
        //    and aborts remaining batched steps cleanly inside `run_agent_wake_cycle`.
        let blocker = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "creator_hub_setup",
            &json!({ "key_name": "TRIGGER_2FA" }),
        )
        .expect("action_required returned cleanly");
        assert_eq!(blocker["ok"], false);
        assert_eq!(blocker["status"], "action_required");
        assert_eq!(blocker["blocked_reason"], "2fa_required");
        assert_eq!(blocker["has_key"], false);

        run_agent_wake_cycle(&shared, &mgr, &handle, "coordinator", 1)
            .expect("wake cycle handles action_required");
        assert!(
            !project_dir.join("src/ShouldNotExist.luau").exists(),
            "action_required must abort remaining batched steps"
        );
        {
            let st = handle.state.lock().unwrap();
            let msgs = serde_json::to_string(&st.roster[0].messages).unwrap();
            assert!(msgs.contains("2fa_required"), "{msgs}");
        }

        // 4b. Unscoped setup (`link_project: false` -> POST /api/creator-hub/setup) leaves manifest null.
        let unscoped = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "creator_hub_setup",
            &json!({ "link_project": false, "reuse_universe_id": "10771116814" }),
        )
        .expect("unscoped creator_hub_setup");
        assert_eq!(unscoped["has_key"], true);
        let manifest_mid: Value = serde_json::from_str(
            &std::fs::read_to_string(project_dir.join("openro.project.json")).unwrap(),
        )
        .unwrap();
        assert!(manifest_mid["universeId"].is_null());

        // 5. Worker runs creator_hub_setup -> key stored in SecretStore, zero raw key echo, manifest linked
        let setup_res = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "creator_hub_setup",
            &json!({ "reuse_universe_id": "10771116814" }),
        )
        .expect("creator_hub_setup");
        assert_eq!(setup_res["has_key"], true);
        assert_eq!(setup_res["key_masked"], "••••9876");
        assert_eq!(setup_res["universeId"], "10771116814");
        assert_eq!(setup_res["placeId"], "112916648108736");
        assert!(
            !setup_res.to_string().contains("TEAMWORK_OPENCLOUD_KEY_ABC9876"),
            "raw secret must be scrubbed: {setup_res}"
        );

        let oc_after = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "opencloud_status",
            &json!({}),
        )
        .unwrap();
        assert_eq!(oc_after["has_key"], true);
        assert_eq!(oc_after["key_masked"], "••••9876");

        // 6. creator_hub_configure: icon and thumbnails reach Roblox, so they need a clean review too
        for (rel, shade) in [("art/store/cfg_icon.png", 10u8), ("art/store/thumb.png", 20u8)] {
            let img = crate::png_io::encode_rgba(2, 2, &[[shade, shade, shade, 255]; 4]);
            std::fs::write(project_dir.join(rel), img).unwrap();
        }
        let configure = |args: Value| {
            execute_agent_tool(&shared, &mgr, &handle, "publisher", 1, "creator_hub_configure", &args)
        };
        let cfg_args = json!({
            "private_servers": { "enabled": true, "price_robux": 50 },
            "icon_path": "art/store/cfg_icon.png"
        });
        for (args, rel) in [
            (cfg_args.clone(), "art/store/cfg_icon.png"),
            (json!({ "thumbnail_paths": ["art/store/thumb.png"] }), "art/store/thumb.png"),
        ] {
            let e = configure(args).expect_err("unreviewed store art must be blocked");
            assert!(e.contains("has not been checked") && e.contains(rel), "{e}");
        }
        execute_agent_tool(
            &shared, &mgr, &handle, "publisher", 1, "content_safety",
            &json!({ "path": "art/store/cfg_icon.png", "verdict": "clean", "notes": "plain grey square" }),
        )
        .expect("content_safety review");
        let cfg_res = configure(cfg_args).expect("creator_hub_configure");
        assert_eq!(cfg_res["configured"], json!(["private_servers", "icon"]));

        // 7. assets_authorise -> assets_upload -> assets_codegen
        let auth_res = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "assets_authorise",
            &json!({ "paths": ["art/**"] }),
        )
        .expect("assets_authorise");
        assert_eq!(auth_res["authorised"], json!(["art/**"]));
        // unreviewed art never reaches Roblox
        let blocked = execute_agent_tool(
            &shared, &mgr, &handle, "publisher", 1, "assets_upload",
            &json!({ "paths": ["art/store/icon.png"] }),
        )
        .expect("assets_upload blocked");
        assert_eq!(blocked["summary"]["uploaded"], 0);
        assert!(blocked.to_string().contains("has not been checked"));
        execute_agent_tool(
            &shared, &mgr, &handle, "publisher", 1, "content_safety",
            &json!({ "path": "art/store/icon.png", "verdict": "clean", "notes": "plain gold coin icon" }),
        )
        .expect("content_safety review");
        let up_res = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "assets_upload",
            &json!({ "paths": ["art/store/icon.png"] }),
        )
        .expect("assets_upload");
        assert_eq!(up_res["summary"]["uploaded"], 1);
        let cg_res = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "assets_codegen",
            &json!({}),
        )
        .expect("assets_codegen");
        assert_eq!(cg_res["path"], "src/shared/AssetIds.luau");
        assert!(project_dir.join("src/shared/AssetIds.luau").is_file());

        // 7b. a model carries its textures with it: unreviewed ones keep the whole model local
        std::fs::write(
            project_dir.join("art/store/prop.gltf"),
            r#"{"asset":{"version":"2.0"},"images":[{"uri":"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAAC0lEQVR4nGNgQAcAABIAAeRVjecAAAAASUVORK5CYII="}]}"#,
        )
        .unwrap();
        let model_up = execute_agent_tool(
            &shared, &mgr, &handle, "publisher", 1, "assets_upload",
            &json!({ "paths": ["art/store/prop.gltf"] }),
        )
        .expect("assets_upload model");
        assert_eq!(model_up["summary"]["uploaded"], 0, "{model_up}");
        assert!(model_up.to_string().contains("did not pass the art check"), "{model_up}");

        // 7c. same for video, both as an asset and as a store thumbnail
        std::fs::write(project_dir.join("art/store/clip.mp4"), b"not a video").unwrap();
        let video_up = execute_agent_tool(
            &shared, &mgr, &handle, "publisher", 1, "assets_upload",
            &json!({ "paths": ["art/store/clip.mp4"] }),
        )
        .expect("assets_upload video");
        assert_eq!(video_up["summary"]["uploaded"], 0, "{video_up}");
        assert!(video_up.to_string().contains("could not be checked"), "{video_up}");
        let e = execute_agent_tool(
            &shared, &mgr, &handle, "publisher", 1, "creator_hub_configure",
            &json!({ "thumbnail_paths": ["art/store/clip.mp4"] }),
        )
        .expect_err("unreadable video thumbnail must be blocked");
        assert!(e.contains("could not be checked"), "{e}");

        // 8. products_sync + products_codegen
        let ps_res = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "products_sync",
            &json!({ "auto_codegen": true }),
        )
        .expect("products_sync");
        assert_eq!(ps_res["results"][0]["id"], "990011");
        let pc_res = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "products_codegen",
            &json!({}),
        )
        .expect("products_codegen");
        assert_eq!(pc_res["path"], "src/shared/ProductIds.luau");
        let product_ids_luau = std::fs::read_to_string(project_dir.join("src/shared/ProductIds.luau")).unwrap();
        assert!(product_ids_luau.contains("990011"));

        // 9. project_publish enforces confirm: true on Published
        let unconfirmed = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "project_publish",
            &json!({ "versionType": "Published" }),
        )
        .unwrap_err();
        assert!(unconfirmed.contains("confirm: true"), "{unconfirmed}");
        let unconfirmed_ci = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "project_publish",
            &json!({ "versionType": "published" }),
        )
        .unwrap_err();
        assert!(unconfirmed_ci.contains("confirm: true"), "{unconfirmed_ci}");

        let saved_pub = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "project_publish",
            &json!({ "versionType": "Saved" }),
        )
        .expect("Saved publish");
        assert_eq!(saved_pub["versionNumber"], 7);

        let live_pub = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "project_publish",
            &json!({ "versionType": "Published", "confirm": true }),
        )
        .expect("Confirmed Published");
        assert_eq!(live_pub["versionNumber"], 8);

        // 10. universe_get & universe_set (both nested settings and flat args)
        let ug = execute_agent_tool(&shared, &mgr, &handle, "publisher", 1, "universe_get", &json!({}))
            .expect("universe_get");
        assert_eq!(ug["universe"]["visibility"], "PRIVATE");
        let us1 = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "publisher",
            1,
            "universe_set",
            &json!({ "settings": { "visibility": "PUBLIC" } }),
        )
        .expect("universe_set nested");
        assert_eq!(us1["universe"]["visibility"], "PUBLIC");
        let us2 = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "coordinator",
            1,
            "universe_set",
            &json!({ "visibility": "PUBLIC" }),
        )
        .expect("universe_set flat");
        assert_eq!(us2["updated"], json!(["visibility"]));

        // Worker task recorded generated/mutated files cleanly.
        {
            let st = handle.state.lock().unwrap();
            let written = &st.tasks[0].written_files;
            for f in [
                "openro.project.json",
                "assets.lock.json",
                "src/shared/AssetIds.luau",
                "src/shared/ProductIds.luau",
            ] {
                assert!(written.iter().any(|p| p == f), "missing {f} in {written:?}");
            }
        }

        stop_oc.store(true, Ordering::SeqCst);
        let _ = oc_thread.join();
        shared.teamwork.shutdown();
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn format_gate_still_blocks_faults_the_agent_can_fix() {
        let check = |luau: bool, diff: &str| json!({ "luau": { "passed": luau }, "selene": { "passed": true }, "stylua": { "stdout": diff } });
        let own = ["src/server/Mine.server.luau"];
        assert!(only_unclaimed_format_diffs(&check(true, "Diff in src/shared/Other.luau:\n"), &own));
        assert!(!only_unclaimed_format_diffs(&check(true, "Diff in src/server/Mine.server.luau:\n"), &own));
        assert!(!only_unclaimed_format_diffs(&check(false, "Diff in src/shared/Other.luau:\n"), &own));
        assert!(!only_unclaimed_format_diffs(&check(true, ""), &own));
    }

    #[test]
    fn verify_task_accepts_fresh_sandbox_and_respects_require_studio_and_stale_edit() {
        let root = std::env::temp_dir().join(format!("openro-tw-sandbox-gate-{}", now_ms()));
        let project_dir = root.join("proj");
        let run_dir = root.join("run");
        std::fs::create_dir_all(&project_dir).unwrap();
        std::fs::create_dir_all(&run_dir).unwrap();
        std::fs::write(
            project_dir.join("default.project.json"),
            r#"{"name":"GateProj","tree":{"$className":"DataModel"}}"#,
        )
        .unwrap();
        let board = Board::open(run_dir.join("board.jsonl")).unwrap();
        let roster = vec![
            AgentRecord {
                name: "builder".into(),
                role: "builder".into(),
                brief: None,
                model_id: "test".into(),
                state: AgentWorkState::Waiting,
                killed: false,
                chat_id: "gate-builder".into(),
                cursor_seq: 0,
                turns: 0,
                trace_count: 0,
                last_post_seq: None,
                current_task_id: None,
                last_error: None,
                updated_at_ms: 1,
                generation: 1,
                parked_at_seq: None,
                messages: Vec::new(),
                current_tool: String::new(),
                current_target: String::new(),
                current_summary: String::new(),
                current_started_ms: 0,
                current_thought: String::new(),
                active_model_call: None,
                recent_steps: Vec::new(),
                credential_resumes: 0,
            },
            AgentRecord {
                name: "verifier".into(),
                role: "verifier".into(),
                brief: None,
                model_id: "test".into(),
                state: AgentWorkState::Waiting,
                killed: false,
                chat_id: "gate-verifier".into(),
                cursor_seq: 0,
                turns: 0,
                trace_count: 0,
                last_post_seq: None,
                current_task_id: None,
                last_error: None,
                updated_at_ms: 1,
                generation: 1,
                parked_at_seq: None,
                messages: Vec::new(),
                current_tool: String::new(),
                current_target: String::new(),
                current_summary: String::new(),
                current_started_ms: 0,
                current_thought: String::new(),
                active_model_call: None,
                recent_steps: Vec::new(),
                credential_resumes: 0,
            },
        ];
        let task = Task {
            id: "t1".into(),
            title: "Server script".into(),
            description: "Game logic".into(),
            kind: TaskKind::GameCode,
            owner: "builder".into(),
            verifier: "verifier".into(),
            status: TaskStatus::AwaitingVerification,
            claimed_files: vec!["src/server/Main.server.luau".into()],
            written_files: vec!["src/server/Main.server.luau".into()],
            depends_on: Vec::new(),
            result_summary: Some("ready".into()),
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 100,
            updated_at_ms: 100,
            last_edit_ms: 200,
        };
        let state = RunState {
            id: "team-sandbox-gate".into(),
            goal: "Verify headless sandbox gate".into(),
            project_id: Some("gate-proj".into()),
            project_dir: project_dir.clone(),
            storage_dir: run_dir,
            status: RunStatus::Running,
            model_id: "test".into(),
            provider: "test".into(),
            created_at_ms: 100,
            updated_at_ms: 100,
            board,
            roster,
            tasks: vec![task],
            claims: BTreeMap::new(),
            next_task_num: 2,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        // 1. Neither playtest nor sandbox -> refused
        let err_none = tool_verify_task(&handle, "verifier", &json!({ "task_id": "t1", "passed": true }))
            .unwrap_err();
        assert!(err_none.contains("Verifier gate refused"), "{err_none}");

        // 2. Stale sandbox (at_ms < last_edit_ms) -> refused
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].last_sandbox = Some(SandboxRecord {
                at_ms: 150,
                run_id: "sb-stale".into(),
                passed: true,
                error_count: 0,
                core_loop_all_passed: true,
                hud_passed: true,
                has_client_ui: true,
                spatial_audit_passed: true,
                unwired_prompts: 0,
                interactive_passed: true,
            });
        }
        let err_stale = tool_verify_task(&handle, "verifier", &json!({ "task_id": "t1", "passed": true }))
            .unwrap_err();
        assert!(err_stale.contains("edited after"), "{err_stale}");

        // 3. Fresh sandbox with errors -> refused
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].last_sandbox = Some(SandboxRecord {
                at_ms: 250,
                run_id: "sb-err".into(),
                passed: false,
                error_count: 1,
                core_loop_all_passed: false,
                hud_passed: false,
                has_client_ui: false,
                spatial_audit_passed: true,
                unwired_prompts: 0,
                interactive_passed: true,
            });
        }
        let err_fail = tool_verify_task(&handle, "verifier", &json!({ "task_id": "t1", "passed": true }))
            .unwrap_err();
        assert!(err_fail.contains("did not pass"), "{err_fail}");

        // 3b. Fresh sandbox with failed spatial_audit -> refused
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].last_sandbox = Some(SandboxRecord {
                at_ms: 255,
                run_id: "sb-spatial-fail".into(),
                passed: true,
                error_count: 0,
                core_loop_all_passed: true,
                hud_passed: true,
                has_client_ui: true,
                spatial_audit_passed: false,
                unwired_prompts: 0,
                interactive_passed: true,
            });
        }
        let err_spatial = tool_verify_task(&handle, "verifier", &json!({ "task_id": "t1", "passed": true }))
            .unwrap_err();
        assert!(err_spatial.contains("spatial_audit"), "{err_spatial}");

        // 3c. Fresh sandbox with unwired ProximityPrompts -> refused
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].last_sandbox = Some(SandboxRecord {
                at_ms: 256,
                run_id: "sb-unwired-prompt".into(),
                passed: true,
                error_count: 0,
                core_loop_all_passed: true,
                hud_passed: true,
                has_client_ui: true,
                spatial_audit_passed: true,
                unwired_prompts: 2,
                interactive_passed: false,
            });
        }
        let err_prompt = tool_verify_task(&handle, "verifier", &json!({ "task_id": "t1", "passed": true }))
            .unwrap_err();
        assert!(err_prompt.contains("unwired ProximityPrompt"), "{err_prompt}");

        // 3d. Fresh sandbox with empty PlayerGui (has_client_ui && !hud_passed) -> refused
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].last_sandbox = Some(SandboxRecord {
                at_ms: 257,
                run_id: "sb-empty-hud".into(),
                passed: true,
                error_count: 0,
                core_loop_all_passed: false,
                hud_passed: false,
                has_client_ui: true,
                spatial_audit_passed: true,
                unwired_prompts: 0,
                interactive_passed: true,
            });
        }
        let err_hud = tool_verify_task(&handle, "verifier", &json!({ "task_id": "t1", "passed": true }))
            .unwrap_err();
        assert!(err_hud.contains("core_loop.hud.passed == false"), "{err_hud}");

        // 4. Fresh passing sandbox + require_studio: true -> refused (no last_playtest)
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].last_sandbox = Some(SandboxRecord {
                at_ms: 260,
                run_id: "sb-ok".into(),
                passed: true,
                error_count: 0,
                core_loop_all_passed: true,
                hud_passed: true,
                has_client_ui: true,
                spatial_audit_passed: true,
                unwired_prompts: 0,
                interactive_passed: true,
            });
        }
        let err_studio = tool_verify_task(
            &handle,
            "verifier",
            &json!({ "task_id": "t1", "passed": true, "require_studio": true }),
        )
        .unwrap_err();
        assert!(err_studio.contains("require_studio=true"), "{err_studio}");

        // 5. Fresh passing sandbox without require_studio -> succeeds!
        let ok_sb = tool_verify_task(
            &handle,
            "verifier",
            &json!({ "task_id": "t1", "passed": true, "notes": "verified headless" }),
        )
        .expect("verify_task with fresh sandbox");
        assert_eq!(ok_sb["status"], "done");
        assert_eq!(ok_sb["verify_report"]["playtest_passed"], true);
        assert_eq!(ok_sb["verify_report"]["console_errors"], 0);

        // 6. require_studio: true succeeds when fresh passing last_playtest is present
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].status = TaskStatus::AwaitingVerification;
            st.tasks[0].last_playtest = Some(PlaytestCheckRecord {
                passed: true,
                console_errors: 0,
                run_id: Some("pt-1".into()),
                summary: "ok".into(),
                at_ms: 300,
            });
        }
        let ok_studio = tool_verify_task(
            &handle,
            "verifier",
            &json!({ "task_id": "t1", "passed": true, "require_studio": true, "notes": "studio ok" }),
        )
        .expect("verify_task with studio playtest");
        assert_eq!(ok_studio["status"], "done");

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn wave3_tool_aliases_game_spec_read_and_visual_submit_gate() {
        let root = std::env::temp_dir().join(format!("openro-tw-wave3-{}", now_ms()));
        let project_dir = root.join("proj");
        let run_dir = root.join("run");
        std::fs::create_dir_all(project_dir.join(".openro")).unwrap();
        std::fs::create_dir_all(project_dir.join("src/server")).unwrap();
        std::fs::create_dir_all(&run_dir).unwrap();
        std::fs::write(project_dir.join(".openro/game-spec.json"), r#"{"name":"Test"}"#).unwrap();
        std::fs::write(project_dir.join(".openro/secret.json"), r#"{"secret":1}"#).unwrap();
        std::fs::write(
            project_dir.join("src/server/World.luau"),
            "local x = 1\nlocal y = 2\nreturn x + y\n",
        )
        .unwrap();

        assert_eq!(DEFAULT_MAX_CONCURRENCY, 8);
        assert!(normalize_rel_path(&project_dir, ".openro/game-spec.json", false).is_ok());
        assert!(normalize_rel_path(&project_dir, ".openro/game-spec.json", true).is_err());
        assert!(normalize_rel_path(&project_dir, ".openro/secret.json", false).is_err());

        let mut board = Board::open(run_dir.join("board.jsonl")).unwrap();
        let _ = board.append("human", BoardKind::Goal, "Test wave 3", None);
        let roster = vec![
            AgentRecord {
                name: "world".into(),
                role: "world".into(),
                brief: None,
                model_id: "test".into(),
                state: AgentWorkState::Working,
                killed: false,
                chat_id: "c1".into(),
                cursor_seq: 0,
                turns: 0,
                trace_count: 0,
                last_post_seq: None,
                current_task_id: Some("t1".into()),
                last_error: None,
                updated_at_ms: 1,
                generation: 1,
                parked_at_seq: None,
                messages: Vec::new(),
                current_tool: String::new(),
                current_target: String::new(),
                current_summary: String::new(),
                current_started_ms: 0,
                current_thought: String::new(),
                active_model_call: None,
                recent_steps: Vec::new(),
                credential_resumes: 0,
            },
            AgentRecord {
                name: "verifier".into(),
                role: "verifier".into(),
                brief: None,
                model_id: "test".into(),
                state: AgentWorkState::Waiting,
                killed: false,
                chat_id: "c2".into(),
                cursor_seq: 0,
                turns: 0,
                trace_count: 0,
                last_post_seq: None,
                current_task_id: None,
                last_error: None,
                updated_at_ms: 1,
                generation: 1,
                parked_at_seq: None,
                messages: Vec::new(),
                current_tool: String::new(),
                current_target: String::new(),
                current_summary: String::new(),
                current_started_ms: 0,
                current_thought: String::new(),
                active_model_call: None,
                recent_steps: Vec::new(),
                credential_resumes: 0,
            },
        ];
        let task = Task {
            id: "t1".into(),
            title: "World".into(),
            description: "Build world".into(),
            kind: TaskKind::GameCode,
            owner: "world".into(),
            verifier: "verifier".into(),
            status: TaskStatus::InProgress,
            claimed_files: vec!["src/server/World.luau".into()],
            written_files: Vec::new(),
            depends_on: Vec::new(),
            result_summary: None,
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 100,
            updated_at_ms: 100,
            last_edit_ms: 0,
        };
        let mut visual_critique_blocks = BTreeMap::new();
        visual_critique_blocks.insert("t1".to_string(), "Pitch-black ambient lighting".to_string());
        let state = RunState {
            id: "team-wave3".into(),
            goal: "Wave 3 guards".into(),
            project_id: None,
            project_dir: project_dir.clone(),
            storage_dir: run_dir,
            status: RunStatus::Running,
            model_id: "test".into(),
            provider: "test".into(),
            created_at_ms: 100,
            updated_at_ms: 100,
            board,
            roster,
            tasks: vec![task],
            claims: BTreeMap::new(),
            next_task_num: 2,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks,
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        // 1. project_files on safe non-existent subdir returns exists=false cleanly instead of error.
        let missing_dir = tool_project_files(&handle, &json!({ "path": "docs" })).unwrap();
        assert_eq!(missing_dir["exists"], json!(false));

        // 2. submit_task is blocked while visual_critique_blocks holds an unresolved failure.
        let blocked = tool_submit_task(&handle, "world", &json!({ "task_id": "t1" })).unwrap_err();
        assert!(blocked.contains("visual_critique failed"), "{blocked}");

        // 3. project_edit_file accepts target/replacement aliases AND clears visual_critique_blocks.
        let edited = tool_project_edit_file(
            &handle,
            "world",
            &json!({
                "path": "src/server/World.luau",
                "target": "local x = 1",
                "replacement": "local x = 42"
            }),
        )
        .unwrap();
        assert_eq!(edited["edits"], json!(1));
        let edited2 = tool_project_edit_file(
            &handle,
            "world",
            &json!({
                "path": "src/server/World.luau",
                "edits": [{ "old_text": "local y = 2", "new_text": "local y = 9" }]
            }),
        )
        .unwrap();
        assert_eq!(edited2["edits"], json!(1));

        // 4. Now submit_task succeeds, and reject surfaces last_reject in build_live_tasks_block.
        tool_submit_task(&handle, "world", &json!({ "task_id": "t1" })).unwrap();
        tool_verify_task(
            &handle,
            "verifier",
            &json!({ "task_id": "t1", "passed": false, "notes": "WorldBuilder.luau:42 missing Atmosphere" }),
        )
        .unwrap();
        let st = handle.state.lock().unwrap();
        let tasks_block = build_live_tasks_block(&st, 0).unwrap();
        assert!(tasks_block.contains("last_reject=WorldBuilder.luau:42 missing Atmosphere"), "{tasks_block}");
        drop(st);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn wave4b_done_task_reopens_on_regression_mention_and_reopen_task_tool() {
        let root = crate::config::scratch_root()
            .join(format!("openro-tw-wave4b-{}", now_ms()));
        let project_dir = root.join("proj");
        let run_dir = root.join("run");
        std::fs::create_dir_all(project_dir.join("src/server")).unwrap();
        std::fs::create_dir_all(&run_dir).unwrap();
        std::fs::write(
            project_dir.join("src/server/CombatService.luau"),
            "local M = {}\nfunction M.hit() return 1 end\nreturn M\n",
        )
        .unwrap();

        let mut board = Board::open(run_dir.join("board.jsonl")).unwrap();
        let _ = board.append("human", BoardKind::Goal, "Fix regression", None);
        let make_agent = |name: &str, role: &str, tid: Option<&str>| AgentRecord {
            name: name.into(),
            role: role.into(),
            brief: None,
            model_id: "test".into(),
            state: AgentWorkState::Waiting,
            killed: false,
            chat_id: format!("c-{name}"),
            cursor_seq: 0,
            turns: 0,
            trace_count: 0,
            last_post_seq: None,
            current_task_id: tid.map(String::from),
            last_error: None,
            updated_at_ms: 1,
            generation: 1,
            parked_at_seq: None,
            messages: Vec::new(),
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_started_ms: 0,
            current_thought: String::new(),
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: 0,
        };
        let roster = vec![
            make_agent("coordinator", "coordinator", None),
            make_agent("systems", "systems", Some("t1")),
            make_agent("verifier", "verifier", None),
        ];
        let done_task = Task {
            id: "t1".into(),
            title: "Combat & Shuriken".into(),
            description: "Combat".into(),
            kind: TaskKind::GameCode,
            owner: "systems".into(),
            verifier: "verifier".into(),
            status: TaskStatus::Done,
            claimed_files: vec!["src/server/CombatService.luau".into()],
            written_files: vec!["src/server/CombatService.luau".into()],
            depends_on: Vec::new(),
            result_summary: Some("done".into()),
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 100,
            updated_at_ms: 100,
            last_edit_ms: 100,
        };
        let state = RunState {
            id: "team-wave4b".into(),
            goal: "Test done reopen".into(),
            project_id: None,
            project_dir: project_dir.clone(),
            storage_dir: run_dir,
            status: RunStatus::Running,
            model_id: "test".into(),
            provider: "test".into(),
            created_at_ms: 100,
            updated_at_ms: 100,
            board,
            roster,
            tasks: vec![done_task],
            claims: BTreeMap::new(),
            next_task_num: 2,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        // 1. Before any regression mention, systems has only Done t1 -> edit fails cleanly.
        let err = tool_project_edit_file(
            &handle,
            "systems",
            &json!({ "path": "src/server/CombatService.luau", "target": "return 1", "replacement": "return 2" }),
        )
        .unwrap_err();
        assert!(err.contains("has no active task"), "{err}");

        // 2. Verifier/human regression @mention automatically reopens Done t1 and re-claims CombatService.luau.
        {
            let mut st = handle.state.lock().unwrap();
            let _ = st
                .append_board(
                    "verifier",
                    BoardKind::Post,
                    "@systems Playtest failed: ServerScriptService.Server.ShurikenService:293: attempt to call a nil value (CombatService.luau:2)",
                    None,
                )
                .unwrap();
            assert_eq!(st.tasks[0].status, TaskStatus::ChangesRequested);
            assert!(st.claims.contains_key("src/server/CombatService.luau"));
        }

        // 3. Now systems can immediately edit CombatService.luau without deadlocking!
        let ok_edit = tool_project_edit_file(
            &handle,
            "systems",
            &json!({ "path": "src/server/CombatService.luau", "target": "return 1", "replacement": "return 2" }),
        )
        .expect("reopened task allows systems edit");
        assert_eq!(ok_edit["task_id"], json!("t1"));

        // 4. Coordinator can also manually reopen a Done task via tool_reopen_task (and specialists cannot).
        {
            let mut st = handle.state.lock().unwrap();
            st.tasks[0].status = TaskStatus::Done;
            st.claims.clear();
        }
        assert!(tool_reopen_task(&handle, "systems", &json!({ "task_id": "t1" })).is_err());
        let reopened = tool_reopen_task(
            &handle,
            "coordinator",
            &json!({ "task_id": "t1", "reason": "Fix ShurikenService:293 nil call" }),
        )
        .expect("coordinator reopen_task");
        assert_eq!(reopened["status"], json!("changes_requested"));

        // 5. Domain scoping keeps world unblocked by pure-HUD defects while blocking UI.
        assert!(!defect_relevant_to_role(
            "world",
            "HP 48/100 low contrast; COMBO x1.00 bar overlap; [Q]/[F]/[E] overlap on phone_844x390"
        ));
        assert!(defect_relevant_to_role(
            "ui",
            "HP 48/100 low contrast; COMBO x1.00 bar overlap; [Q]/[F]/[E] overlap on phone_844x390"
        ));
        assert!(defect_relevant_to_role(
            "world",
            "Lollipop tree anti-pattern without sculpted foliage"
        ));
        assert!(!defect_relevant_to_role(
            "ui",
            "Lollipop tree anti-pattern without sculpted foliage"
        ));
        assert!(!defect_relevant_to_role(
            "ui",
            "Missing cyber-dojo atmosphere and lighting depth: harsh bright midday lighting washes out the neon palette"
        ));
        assert!(!defect_relevant_to_role(
            "ui",
            "Awkward geometry and camera framing: foreground stone curb blocks the lower half of the character in both views"
        ));
        assert!(defect_relevant_to_role(
            "world",
            "Missing cyber-dojo atmosphere and lighting depth: harsh bright midday lighting washes out the neon palette"
        ));
        assert!(defect_relevant_to_role(
            "world",
            "Awkward geometry and camera framing: foreground stone curb blocks the lower half of the character in both views"
        ));
        assert!(defect_relevant_to_role(
            "world",
            "Giant unstyled solid-cyan neon slab/geometry clips across the entire upper-right viewport behind the currency HUD in both desktop and phone views"
        ));
        assert!(!defect_relevant_to_role(
            "ui",
            "Giant unstyled solid-cyan neon slab/geometry clips across the entire upper-right viewport behind the currency HUD in both desktop and phone views"
        ));
        assert!(!defect_relevant_to_role(
            "world",
            "HUD lime-olive panel borders slightly clash with the world's cyan/magenta neon palette"
        ));
        assert!(defect_relevant_to_role(
            "ui",
            "HUD lime-olive panel borders slightly clash with the world's cyan/magenta neon palette"
        ));
        assert!(!defect_relevant_to_role(
            "world",
            "Minor: mobile screenshot shows a simple translucent yellow sphere VFX around the character torso"
        ));
        assert!(!defect_relevant_to_role(
            "ui",
            "Minor: mobile screenshot shows a simple translucent yellow sphere VFX around the character torso"
        ));

        // 6. Minor: vision polish notes at score_10 >= 8 with vision passed=true pass the gate,
        // while major defects, low scores (< 8), vision_passed=false, or static defects still block.
        let (minor_pass, s1, _, all1, blk1) = evaluate_visual_critique_outcome(
            &[],
            Some(&json!({
                "passed": true,
                "score_10": 8,
                "defects": ["Minor: slight bloom halo on left lantern"]
            })),
        );
        assert!(minor_pass && s1 == 8 && all1.len() == 1 && blk1.is_empty());

        let (major_fail, _, _, _, blk2) = evaluate_visual_critique_outcome(
            &[],
            Some(&json!({
                "passed": true,
                "score_10": 8,
                "defects": ["Minor: polish note", "Giant unstyled solid-cyan neon slab"]
            })),
        );
        assert!(!major_fail && blk2 == vec!["Giant unstyled solid-cyan neon slab"]);

        let (static_fail, _, _, _, _) = evaluate_visual_critique_outcome(
            &["Missing responsive UIScale".to_string()],
            Some(&json!({ "passed": true, "score_10": 9, "defects": [] })),
        );
        assert!(!static_fail);

        let (vision_false_fail, _, _, _, _) = evaluate_visual_critique_outcome(
            &[],
            Some(&json!({ "passed": false, "score_10": 8, "defects": ["Minor: polish"] })),
        );
        assert!(!vision_false_fail);

        let (low_score_fail, _, _, _, _) = evaluate_visual_critique_outcome(
            &[],
            Some(&json!({ "passed": true, "score_10": 7, "defects": ["Minor: polish"] })),
        );
        assert!(!low_score_fail);

        // 7. Assistant reasoning extraction strips JSON/secrets and caps recent_steps at 20.
        let t1 = extract_assistant_thought("Inspecting CombatService for nil reference sk-secret12345\n{\"tool\":\"project_read_file\",\"args\":{\"path\":\"src/server/CombatService.luau\"}}");
        assert!(t1.contains("Inspecting CombatService") && !t1.contains("sk-secret") && !t1.contains("\"tool\""));
        let t2 = extract_assistant_thought("{\"thought\":\"Check UIScale math\",\"tool\":\"project_edit_file\",\"args\":{}}");
        assert_eq!(t2, "Check UIScale math");
        assert!(extract_assistant_thought("{\"tool\":\"project_files\",\"args\":{}}").is_empty());

        let mut rec = handle.state.lock().unwrap().roster[0].clone();
        for i in 0..25 {
            rec.push_activity_step(1000 + i, "thought", "", "", &format!("Thought {i}"), true);
        }
        assert_eq!(rec.recent_steps.len(), 20);
        assert_eq!(rec.recent_steps[0]["summary"], json!("Thought 5"));
        assert_eq!(rec.recent_steps[19]["summary"], json!("Thought 24"));

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn heavy_tool_timeout_and_credential_resume_cap_for_long_runs() {
        assert_eq!(stall_timeout_for_tool("asset_forge_autoproduce"), 1_800_000);
        assert_eq!(stall_timeout_for_tool("blender_build_map"), 1_800_000);
        assert_eq!(stall_timeout_for_tool("studio_verify_ui_craft"), 1_800_000);
        assert_eq!(stall_timeout_for_tool("project_write_file"), 240_000);
        assert_eq!(stall_timeout_for_tool(""), 240_000);
        assert!(ASSET_FORGE_AUTOPRODUCE_TIMEOUT_SECS >= 1500);
        assert_eq!(MAX_CREDENTIAL_AUTO_RESUMES, 48);
    }

    #[test]
    fn v154_studio_proven_craft_laws_in_worker_and_verifier_prompts() {
        let proj = Path::new("/tmp/openro-prompt-check");
        for role in ["world", "ui", "builder", "verifier"] {
            let prompt = teamwork_role_prompt_preview(role, "Build a sunlit anime TD game", proj);
            assert!(
                prompt.contains("ClockTime = 14.5"),
                "{role} prompt missing sunlit ClockTime = 14.5 default"
            );
            assert!(
                prompt.contains("MaterialVariant"),
                "{role} prompt missing MaterialVariant runtime guard"
            );
            assert!(
                prompt.contains("585x559"),
                "{role} prompt missing 585x559 Shirt/Pants rule"
            );
            assert!(
                prompt.contains("SpecialMesh.Offset = Vector3.zero"),
                "{role} prompt missing SpecialMesh.Offset = Vector3.zero accessory offset rule"
            );
            assert!(
                prompt.contains("0.25"),
                "{role} prompt missing >= 0.25 stud Z-fighting separation rule"
            );
            assert!(
                prompt.contains("StudsOffset.Y >= 5.0"),
                "{role} prompt missing StudsOffset.Y >= 5.0 unclipped billboard rule"
            );
            assert!(
                prompt.contains("#FFE066") && (prompt.contains("1.5px") || prompt.contains("2.5px")),
                "{role} prompt missing high-contrast #FFFFFF/#FFE066 + UIStroke rule"
            );
            assert!(
                prompt.contains("studio_stage_content") && prompt.contains("sandbox_playtest"),
                "{role} prompt missing mandatory studio_stage_content + sandbox_playtest gate"
            );
        }
    }

    #[test]
    fn coordinator_with_empty_tasks_does_not_autopark_on_board_read() {
        // 1. Empty tasks: Coordinator MUST NOT auto-park on board_read with unchanged head!
        assert!(!should_auto_park_on_board_read_spin("coordinator", &[], 2, 2));
        // Workers without tasks still auto-park cleanly on unchanged head polls.
        assert!(should_auto_park_on_board_read_spin("world", &[], 2, 2));
        // Changed head never auto-parks anyone.
        assert!(!should_auto_park_on_board_read_spin("world", &[], 3, 2));

        let make_task = |status: TaskStatus| Task {
            id: "t1".into(),
            title: "Build Hub".into(),
            description: "Build hub".into(),
            kind: TaskKind::GameCode,
            owner: "world".into(),
            verifier: "verifier".into(),
            status,
            claimed_files: vec![],
            written_files: vec![],
            depends_on: vec![],
            result_summary: None,
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 1,
            updated_at_ms: 1,
            last_edit_ms: 1,
        };

        // Active in-progress task: Coordinator MAY auto-park while waiting on workers.
        assert!(should_auto_park_on_board_read_spin(
            "coordinator",
            &[make_task(TaskStatus::InProgress)],
            2,
            2
        ));
        // All tasks done: Coordinator MUST NOT auto-park so it calls finish_run.
        assert!(!should_auto_park_on_board_read_spin(
            "coordinator",
            &[make_task(TaskStatus::Done)],
            2,
            2
        ));

        // 2. Step-cap handler prevents silent abandonment with 0 tasks AND stays strictly bounded.
        let root = std::env::var("CARGO_TARGET_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| crate::config::scratch_root())
            .join(format!("teamwork-coord-stepcap-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();
        let board = Board::open(root.join("board.jsonl")).unwrap();
        let coord = AgentRecord {
            name: "coordinator".into(),
            role: "coordinator".into(),
            brief: None,
            model_id: "test-model".into(),
            state: AgentWorkState::Working,
            killed: false,
            chat_id: "chat-coord".into(),
            cursor_seq: 0,
            turns: 0,
            trace_count: 0,
            last_post_seq: None,
            current_task_id: None,
            last_error: None,
            updated_at_ms: 1,
            generation: 1,
            parked_at_seq: Some(2),
            messages: Vec::new(),
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_thought: String::new(),
            current_started_ms: 0,
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: 0,
        };
        let mut st = RunState {
            id: "team-stepcap".into(),
            goal: "Build game".into(),
            project_id: Some("p".into()),
            project_dir: root.clone(),
            storage_dir: root.clone(),
            status: RunStatus::Running,
            model_id: "test-model".into(),
            provider: "test".into(),
            created_at_ms: 1,
            updated_at_ms: 1,
            board,
            roster: vec![coord],
            tasks: vec![],
            claims: BTreeMap::new(),
            next_task_num: 1,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };

        // Re-wakes cleanly up to MAX_COORDINATOR_EMPTY_TASK_STEP_CAP_REWAKES times
        for attempt in 1..=MAX_COORDINATOR_EMPTY_TASK_STEP_CAP_REWAKES {
            let scheduled = handle_coordinator_empty_task_step_cap(&mut st, "coordinator", 40 * attempt as u64);
            assert!(scheduled, "expected bounded re-wake #{attempt}");
            assert_eq!(st.roster[0].parked_at_seq, None);
            assert!(
                st.agent_has_work(0),
                "coordinator must be re-woken via @coordinator system post"
            );
            assert!(
                st.roster[0]
                    .messages
                    .last()
                    .and_then(|m| m.get("content"))
                    .and_then(Value::as_str)
                    .is_some_and(|c| c.contains("Step limit reached with 0 tasks created") && c.contains("create_task"))
            );
            st.roster[0].cursor_seq = st.board.latest_seq();
        }
        // Exhausting budget must stop scheduling @coordinator re-wakes (no infinite tight loop).
        let over_budget = handle_coordinator_empty_task_step_cap(&mut st, "coordinator", 999);
        assert!(!over_budget, "re-wake budget must be bounded");
        assert!(
            !st.agent_has_work(0),
            "exhausted step-cap diagnostic must not @mention coordinator into an infinite loop"
        );

        // Every task settled but the coordinator never finished: the cap finishes the run.
        st.tasks.push(Task {
            id: "t1".into(),
            title: "Icons".into(),
            description: "Icons".into(),
            kind: TaskKind::GameCode,
            owner: "artisan".into(),
            verifier: "verifier".into(),
            status: TaskStatus::Done,
            claimed_files: Vec::new(),
            written_files: Vec::new(),
            depends_on: Vec::new(),
            result_summary: None,
            verify_report: None,
            last_playtest: None,
            last_sandbox: None,
            last_lune: None,
            commit_sha: None,
            created_at_ms: 1,
            updated_at_ms: 1,
            last_edit_ms: 1,
        });
        let handle = Arc::new(RunHandle {
            state: Mutex::new(st),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });
        assert!(finish_run_at_step_cap(&handle, "coordinator"));
        assert!(handle.state.lock().unwrap().status == RunStatus::Completed);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn coordinator_empty_tasks_read_spin_nudge_triggers() {
        assert_eq!(MAX_AGENT_STEPS_PER_WAKE, 40);
        // Dispatch tools must reset consecutive_read_only_turns.
        assert!(is_write_or_submit_tool("create_task"));
        assert!(is_write_or_submit_tool("task_create"));
        assert!(is_write_or_submit_tool("board_post"));

        // Below threshold -> no nudge
        assert_eq!(coordinator_empty_task_read_spin_nudge("coordinator", true, 2), None);
        // Tasks already created -> no empty-task nudge
        assert_eq!(coordinator_empty_task_read_spin_nudge("coordinator", false, 5), None);
        // Non-coordinator role -> handled by worker/verifier paths, not coordinator empty-task nudge
        assert_eq!(coordinator_empty_task_read_spin_nudge("world", true, 5), None);
        // Threshold hit with 0 tasks -> crisp dispatch nudge!
        let nudge = coordinator_empty_task_read_spin_nudge("coordinator", true, 3)
            .expect("expected coordinator empty-task read-spin nudge at 3 turns");
        assert!(nudge.contains("Stop reading and dispatch the team now!"), "{nudge}");
        assert!(nudge.contains("3 consecutive read-only turns"), "{nudge}");
        assert!(nudge.contains("create_task"), "{nudge}");
        assert!(nudge.contains("board_post"), "{nudge}");

        // Coordinator prompt carries FIRST 2-3 turns dispatch instruction.
        let coord_prompt = teamwork_role_prompt_preview(
            "coordinator",
            "Build an anime game",
            Path::new("/tmp/openro-coord-prompt"),
        );
        assert!(
            coord_prompt.contains("FIRST 2–3 turns") && coord_prompt.contains("create_task"),
            "coordinator prompt missing fast-dispatch instruction: {coord_prompt}"
        );
    }

    #[test]
    fn read_board_alias_and_forge_timeout_budgets() {
        assert_eq!(canonical_tool_name("read_board"), "board_read");
        assert_eq!(canonical_tool_name("board_read"), "board_read");
        assert_eq!(canonical_tool_name("task_create"), "create_task");
        assert!(!is_write_or_submit_tool("read_board"));
        assert!(HEAVY_TOOL_TIMEOUT_MS >= 1_800_000);
        assert!(ASSET_FORGE_AUTOPRODUCE_TIMEOUT_SECS >= 1500);

        let root = std::env::var("CARGO_TARGET_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| crate::config::scratch_root())
            .join(format!("teamwork-read-board-alias-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();
        let data_dir = root.join("data");
        std::fs::create_dir_all(&data_dir).unwrap();

        let shared = Arc::new(Shared::with_data_dir(None, "TestGame".into(), data_dir));
        let mgr = Arc::clone(&shared.teamwork);
        let mut board = Board::open(root.join("board.jsonl")).unwrap();
        let _ = board.append("coordinator", BoardKind::Post, "@systems wire inventory", None).unwrap();

        let systems = AgentRecord {
            name: "systems".into(),
            role: "systems".into(),
            brief: None,
            model_id: "test-model".into(),
            state: AgentWorkState::Working,
            killed: false,
            chat_id: "chat-systems".into(),
            cursor_seq: 0,
            turns: 0,
            trace_count: 0,
            last_post_seq: None,
            current_task_id: None,
            last_error: None,
            updated_at_ms: 1,
            generation: 1,
            parked_at_seq: None,
            messages: Vec::new(),
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_started_ms: 0,
            current_thought: String::new(),
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: 0,
        };
        let state = RunState {
            id: "team-read-board-alias".into(),
            goal: "Test read_board alias".into(),
            project_id: Some("p".into()),
            project_dir: root.clone(),
            storage_dir: root.clone(),
            status: RunStatus::Running,
            model_id: "test-model".into(),
            provider: "test".into(),
            created_at_ms: 1,
            updated_at_ms: 1,
            board,
            roster: vec![systems],
            tasks: vec![],
            claims: BTreeMap::new(),
            next_task_num: 1,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        let via_alias = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "systems",
            1,
            "read_board",
            &json!({ "since": 0 }),
        )
        .expect("read_board alias must dispatch identically to board_read");
        assert_eq!(via_alias["head"], json!(1));
        assert_eq!(via_alias["messages"].as_array().map(|a| a.len()), Some(1));
        assert_eq!(handle.state.lock().unwrap().roster[0].cursor_seq, 1);

        let via_canonical = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "systems",
            1,
            "board_read",
            &json!({ "since": 0 }),
        )
        .expect("canonical board_read must continue working");
        assert_eq!(via_alias, via_canonical);

        // Timed-out cancellable wrapper must return Err without blocking.
        let err = run_with_timeout_cancellable::<(), _>(
            Duration::from_millis(60),
            "asset_forge_autoproduce",
            || {
                std::thread::sleep(Duration::from_millis(300));
                Ok(())
            },
        )
        .expect_err("expected timeout");
        assert!(err.contains("timed out"), "{err}");

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn board_read_respects_since_seq_and_tail_limit() {
        let root = std::env::var("CARGO_TARGET_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| crate::config::scratch_root())
            .join(format!("teamwork-board-read-since-limit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();
        let data_dir = root.join("data");
        std::fs::create_dir_all(&data_dir).unwrap();

        let shared = Arc::new(Shared::with_data_dir(None, "TestGame".into(), data_dir));
        let mgr = Arc::clone(&shared.teamwork);
        let mut board = Board::open(root.join("board.jsonl")).unwrap();
        for idx in 1..=6 {
            let _ = board
                .append("coordinator", BoardKind::Post, &format!("msg-{idx}"), None)
                .unwrap();
        }

        let worker = AgentRecord {
            name: "world".into(),
            role: "world".into(),
            brief: None,
            model_id: "test-model".into(),
            state: AgentWorkState::Working,
            killed: false,
            chat_id: "chat-world".into(),
            cursor_seq: 0,
            turns: 0,
            trace_count: 0,
            last_post_seq: None,
            current_task_id: None,
            last_error: None,
            updated_at_ms: 1,
            generation: 1,
            parked_at_seq: None,
            messages: Vec::new(),
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_started_ms: 0,
            current_thought: String::new(),
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: 0,
        };
        let state = RunState {
            id: "team-since-limit".into(),
            goal: "Test since_seq and limit".into(),
            project_id: Some("p".into()),
            project_dir: root.clone(),
            storage_dir: root.clone(),
            status: RunStatus::Running,
            model_id: "test-model".into(),
            provider: "test".into(),
            created_at_ms: 1,
            updated_at_ms: 1,
            board,
            roster: vec![worker],
            tasks: vec![],
            claims: BTreeMap::new(),
            next_task_num: 1,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        // 1. since_seq skips older messages (seq <= 3 -> returns seq 4, 5, 6)
        let after_3 = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "world",
            1,
            "board_read",
            &json!({ "since_seq": 3 }),
        )
        .expect("board_read with since_seq must succeed");
        assert_eq!(after_3["head"], json!(6));
        let seqs_after_3: Vec<u64> = after_3["messages"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|m| m.get("seq").and_then(Value::as_u64))
            .collect();
        assert_eq!(seqs_after_3, vec![4, 5, 6]);

        // 2. limit keeps the newest (tail) N messages so latest critiques are never truncated off
        let tail_2 = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "world",
            1,
            "read_board",
            &json!({ "since_seq": 1, "limit": 2 }),
        )
        .expect("read_board with since_seq + limit must succeed");
        assert_eq!(tail_2["head"], json!(6));
        let seqs_tail_2: Vec<u64> = tail_2["messages"]
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|m| m.get("seq").and_then(Value::as_u64))
            .collect();
        assert_eq!(seqs_tail_2, vec![5, 6]);

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn post_message_alias_dispatches_with_message_arg() {
        assert_eq!(canonical_tool_name("post_message"), "board_post");
        assert!(is_write_or_submit_tool("post_message"));

        let root = std::env::var("CARGO_TARGET_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| crate::config::scratch_root())
            .join(format!("teamwork-post-message-alias-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();
        let data_dir = root.join("data");
        std::fs::create_dir_all(&data_dir).unwrap();

        let shared = Arc::new(Shared::with_data_dir(None, "TestGame".into(), data_dir));
        let mgr = Arc::clone(&shared.teamwork);
        let board = Board::open(root.join("board.jsonl")).unwrap();

        let worker = AgentRecord {
            name: "systems".into(),
            role: "systems".into(),
            brief: None,
            model_id: "test-model".into(),
            state: AgentWorkState::Working,
            killed: false,
            chat_id: "chat-systems".into(),
            cursor_seq: 0,
            turns: 0,
            trace_count: 0,
            last_post_seq: None,
            current_task_id: None,
            last_error: None,
            updated_at_ms: 1,
            generation: 1,
            parked_at_seq: None,
            messages: Vec::new(),
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_started_ms: 0,
            current_thought: String::new(),
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: 0,
        };
        let state = RunState {
            id: "team-post-msg-alias".into(),
            goal: "Test post_message alias".into(),
            project_id: Some("p".into()),
            project_dir: root.clone(),
            storage_dir: root.clone(),
            status: RunStatus::Running,
            model_id: "test-model".into(),
            provider: "test".into(),
            created_at_ms: 1,
            updated_at_ms: 1,
            board,
            roster: vec![worker],
            tasks: vec![],
            claims: BTreeMap::new(),
            next_task_num: 1,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        let posted = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "systems",
            1,
            "post_message",
            &json!({ "message": "@coordinator [done] fixed HatchService costTaps" }),
        )
        .expect("post_message alias with args.message must succeed");
        assert_eq!(posted["seq"], json!(1));
        assert_eq!(posted["author"], json!("systems"));
        assert_eq!(
            posted["text"],
            json!("@coordinator [done] fixed HatchService costTaps")
        );

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn r15_clothing_generate_writes_valid_non_monochrome_585x559_rgba_pngs() {
        assert_eq!(canonical_tool_name("r15_clothing_generate"), "r15_clothing_generate");
        assert_eq!(canonical_tool_name("generate_r15_clothing"), "r15_clothing_generate");
        assert!(is_write_or_submit_tool("r15_clothing_generate"));

        // Verify art, world, and verifier prompts carry the new guidance.
        let proj = Path::new("/tmp/openro-clothing-prompt-check");
        assert!(teamwork_role_prompt_preview("art", "Dress NPCs", proj).contains("r15_clothing_generate"));
        assert!(teamwork_role_prompt_preview("world", "Dress NPCs", proj).contains("r15_clothing_generate"));
        let verifier_prompt = teamwork_role_prompt_preview("verifier", "Verify tasks", proj);
        assert!(
            verifier_prompt.contains("Verifier Non-Interference")
                && verifier_prompt.contains("tight retry loops"),
            "verifier prompt missing non-interference rule: {verifier_prompt}"
        );

        let root = std::env::var("CARGO_TARGET_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| crate::config::scratch_root())
            .join(format!("teamwork-r15-clothing-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();
        let data_dir = root.join("data");
        std::fs::create_dir_all(&data_dir).unwrap();

        let shared = Arc::new(Shared::with_data_dir(None, "TestGame".into(), data_dir));
        let mgr = Arc::clone(&shared.teamwork);
        let board = Board::open(root.join("board.jsonl")).unwrap();
        let art = AgentRecord {
            name: "art".into(),
            role: "art".into(),
            brief: None,
            model_id: "test-model".into(),
            state: AgentWorkState::Working,
            killed: false,
            chat_id: "chat-art".into(),
            cursor_seq: 0,
            turns: 0,
            trace_count: 0,
            last_post_seq: None,
            current_task_id: None,
            last_error: None,
            updated_at_ms: 1,
            generation: 1,
            parked_at_seq: None,
            messages: Vec::new(),
            current_tool: String::new(),
            current_target: String::new(),
            current_summary: String::new(),
            current_started_ms: 0,
            current_thought: String::new(),
            active_model_call: None,
            recent_steps: Vec::new(),
            credential_resumes: 0,
        };
        let state = RunState {
            id: "team-r15-clothing".into(),
            goal: "Generate R15 clothing".into(),
            project_id: Some("p".into()),
            project_dir: root.clone(),
            storage_dir: root.clone(),
            status: RunStatus::Running,
            model_id: "test-model".into(),
            provider: "test".into(),
            created_at_ms: 1,
            updated_at_ms: 1,
            board,
            roster: vec![art],
            tasks: vec![],
            claims: BTreeMap::new(),
            next_task_num: 1,
            events: VecDeque::new(),
            next_event_seq: 1,
            stop_requested: false,
            visual_critique_blocks: BTreeMap::new(),
        };
        let handle = Arc::new(RunHandle {
            state: Mutex::new(state),
            wake_cv: Condvar::new(),
            sse_cv: Condvar::new(),
            scheduler: Arc::new(QuotaScheduler::new(2)),
            sse_clients: AtomicUsize::new(0),
        });

        let out = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "art",
            1,
            "r15_clothing_generate",
            &json!({
                "name": "hero_tunic",
                "style": "shinobi",
                "primary": "#FF7A1A",
                "secondary": "#1A1E2E",
                "accent": "#FFE066",
                "emblem": "spiral"
            }),
        )
        .expect("r15_clothing_generate must succeed");

        assert_eq!(out["ok"], json!(true));
        assert_eq!(out["width"], json!(585));
        assert_eq!(out["height"], json!(559));
        let shirt_rel = out["shirt_path"].as_str().unwrap();
        let pants_rel = out["pants_path"].as_str().unwrap();
        assert_eq!(shirt_rel, "art/ui/clothes/hero_tunic_shirt.png");
        assert_eq!(pants_rel, "art/ui/clothes/hero_tunic_pants.png");

        for rel in [shirt_rel, pants_rel] {
            let bytes = std::fs::read(root.join(rel)).expect("read generated png");
            assert!(bytes.len() > 256, "{rel} too small: {}", bytes.len());
            // Verify raw PNG signature + IHDR dimensions (585x559) + 8-bit RGBA color type (6)
            assert_eq!(&bytes[..8], b"\x89PNG\r\n\x1a\n", "{rel} bad PNG signature");
            assert_eq!(&bytes[12..16], b"IHDR", "{rel} missing IHDR");
            let ihdr_w = u32::from_be_bytes([bytes[16], bytes[17], bytes[18], bytes[19]]);
            let ihdr_h = u32::from_be_bytes([bytes[20], bytes[21], bytes[22], bytes[23]]);
            assert_eq!((ihdr_w, ihdr_h), (585, 559), "{rel} wrong dimensions");
            assert_eq!(bytes[24], 8, "{rel} expected 8-bit depth");
            assert_eq!(bytes[25], 6, "{rel} expected RGBA color type 6");

            // Decode with png_io and prove non-empty & non-monochrome
            let (dw, dh, pixels) = crate::png_io::decode_rgba(&bytes).expect("decode RGBA PNG");
            assert_eq!((dw, dh), (585, 559));
            let mut opaque_colors: BTreeSet<[u8; 3]> = BTreeSet::new();
            let mut opaque_count = 0usize;
            for p in &pixels {
                if p[3] >= 250 {
                    opaque_count += 1;
                    opaque_colors.insert([p[0], p[1], p[2]]);
                }
            }
            assert!(
                opaque_count > 40_000,
                "{rel} expected substantial UV island coverage, got {opaque_count}"
            );
            assert!(
                opaque_colors.len() >= 6,
                "{rel} must be non-monochrome (>=6 distinct colors), got {}",
                opaque_colors.len()
            );
        }

        // Reject path traversal names
        let bad = execute_agent_tool(
            &shared,
            &mgr,
            &handle,
            "art",
            1,
            "r15_clothing_generate",
            &json!({ "name": "../escape" }),
        );
        assert!(bad.is_err());

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn verifier_sweep_treats_advisory_offline_ui_craft_as_advisory_while_keeping_bare_fallback_strict() {
        let mut sweep = VerifierSweep {
            taste_audit: true,
            verify_ui_craft: true,
            verify_device: true,
            verify_audio: true,
            publish_guard: true,
            evidence: vec!["offline_fallback=true".to_string()],
        };
        assert!(verifier_sweep_gate(&sweep).is_err());

        sweep.evidence = vec![
            "studio_verify_ui_craft offline_fallback=true live_studio_connected=false advisory=true static_gate_passed=true".to_string(),
            "direct-x11-framebuffer PNG stamped".to_string(),
        ];
        assert!(verifier_sweep_gate(&sweep).is_ok());

        sweep.evidence = vec![
            "studio_verify_ui_craft offline_fallback=true live_studio_connected=false advisory=true static_gate_passed=false".to_string(),
        ];
        assert!(verifier_sweep_gate(&sweep).is_err());
    }
}
