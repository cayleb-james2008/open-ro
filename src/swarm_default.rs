//! OpenRO v1.41.0 ` Swarm-by-default execution model.
//!
//! Pure, deterministic state machine: no network, no wall clock, no private channels.
//! The single public board (`SwarmState::log`) is the only source of truth. The
//! Director decomposes a chat task into disjoint ownership briefs and never writes
//! files; named workers own paths; Tester gates verification and bounces defects;
//! Monitor watches for stalls and wakes the blocking member on the same board.
//!
//! Every post carries a logical `tick` supplied by the caller's scheduler, so the
//! same event sequence always produces the same snapshot.

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

/// Maximum defect bounces before a card is escalated to the Director.
pub const MAX_BOUNCES: u32 = 3;

/// v1.52.0 — restart-resilient swarm runs live under `<project>/.openro/swarm/<id>/run.json`.
pub const SWARM_RUNS_DIR_REL: &str = ".openro/swarm";

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum TaskSize {
    SmallScopedFix,
    FullStudio,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Role {
    Director,
    Coordinator,
    Worker,
    Builder,
    Coder,
    Designer,
    Tester,
    Verifier,
    Researcher,
    World,
    Art,
    Audio,
    Ui,
    Systems,
    Tycoon,
    Growth,
    Monitor,
    Narrator,
    Architect,
    Sculptor,
    Lookdev,
    Artisan,
    Engineer,
    Juice,
    Economist,
    Critic,
}

impl Role {
    /// Only authoring roles may write files. Director, Coordinator, Tester, Verifier, Critic, Monitor and Narrator never do.
    pub fn may_write_files(self) -> bool {
        matches!(
            self,
            Role::Worker
                | Role::Builder
                | Role::Coder
                | Role::Designer
                | Role::Researcher
                | Role::World
                | Role::Art
                | Role::Audio
                | Role::Ui
                | Role::Systems
                | Role::Tycoon
                | Role::Growth
                | Role::Architect
                | Role::Sculptor
                | Role::Lookdev
                | Role::Artisan
                | Role::Engineer
                | Role::Juice
                | Role::Economist
        )
    }

    pub fn parse(raw: &str) -> Self {
        match raw.trim().to_ascii_lowercase().as_str() {
            "director" => Role::Director,
            "coordinator" => Role::Coordinator,
            "builder" => Role::Builder,
            "coder" => Role::Coder,
            "designer" => Role::Designer,
            "tester" | "tester_2" => Role::Tester,
            "verifier" => Role::Verifier,
            "critic" | "critic_2" => Role::Critic,
            "architect" => Role::Architect,
            "sculptor" => Role::Sculptor,
            "lookdev" => Role::Lookdev,
            "artisan" => Role::Artisan,
            "engineer" => Role::Engineer,
            "juice" => Role::Juice,
            "economist" => Role::Economist,
            "researcher" => Role::Researcher,
            "world" => Role::World,
            "art" => Role::Art,
            "audio" => Role::Audio,
            "ui" => Role::Ui,
            "systems" => Role::Systems,
            "tycoon" => Role::Tycoon,
            "growth" => Role::Growth,
            "monitor" => Role::Monitor,
            "narrator" => Role::Narrator,
            _ => Role::Worker,
        }
    }

    /// Stable wire name for the public roster and for binding real Teamwork workers.
    pub fn as_str(self) -> &'static str {
        match self {
            Role::Director => "director",
            Role::Coordinator => "coordinator",
            Role::Worker => "worker",
            Role::Builder => "builder",
            Role::Coder => "coder",
            Role::Designer => "designer",
            Role::Tester => "tester",
            Role::Verifier => "verifier",
            Role::Researcher => "researcher",
            Role::World => "world",
            Role::Art => "art",
            Role::Audio => "audio",
            Role::Ui => "ui",
            Role::Systems => "systems",
            Role::Tycoon => "tycoon",
            Role::Growth => "growth",
            Role::Monitor => "monitor",
            Role::Narrator => "narrator",
            Role::Architect => "architect",
            Role::Sculptor => "sculptor",
            Role::Lookdev => "lookdev",
            Role::Artisan => "artisan",
            Role::Engineer => "engineer",
            Role::Juice => "juice",
            Role::Economist => "economist",
            Role::Critic => "critic",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BriefStatus {
    Pending,
    InProgress,
    AwaitingVerification,
    ChangesRequested,
    Verified,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum MemberState {
    Active,
    Sleeping,
}

fn default_phase() -> u8 {
    1
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct OwnershipBrief {
    pub id: String,
    pub title: String,
    /// Named worker responsible for this card (never the Director).
    pub owner: String,
    pub role: Role,
    pub verifier: String,
    pub owns: Vec<String>,
    pub must_not_touch: Vec<String>,
    pub done_criteria: String,
    pub status: BriefStatus,
    /// Public-board seq numbers that @mention this owner ` the card's @mention thread.
    pub mention_thread: Vec<u64>,
    pub bounce_count: u32,
    /// True once Monitor has woken someone for this card, until a new post arrives.
    pub wake_pending: bool,
    /// Optional upstream brief IDs that must be `Verified` before this brief may be claimed.
    #[serde(default)]
    pub depends_on: Vec<String>,
    /// Execution phase (1=Direction, 2=World/ScenePlan, 3=3D/UI, 4=Lookdev/Code/Juice/Economy, 5=Verification).
    #[serde(default = "default_phase")]
    pub phase: u8,
    /// Files this card's owner has really written or generated (`owns` also lists mere claims).
    #[serde(default)]
    pub written: Vec<String>,
    /// When the real team task started and finished (0 = planned card, not started yet / not finished).
    #[serde(default)]
    pub started_ms: u64,
    #[serde(default)]
    pub done_ms: u64,
    /// Observed verification proof checks (`luau_check`, `spatial_audit`, `playtest`, etc.).
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub proof_checks: Vec<String>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Member {
    pub name: String,
    pub role: Role,
    pub state: MemberState,
    pub cursor_seq: u64,
    pub current_brief: Option<String>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PostKind {
    Goal,
    Brief,
    Post,
    Bounce,
    Wake,
    Done,
    System,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct PublicPost {
    pub seq: u64,
    /// Logical time from the scheduler; never wall-clock.
    pub tick: u64,
    pub author: String,
    pub kind: PostKind,
    pub text: String,
    pub mentions: Vec<String>,
    pub task_id: Option<String>,
    pub is_done: bool,
    pub is_bounce: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SwarmPlan {
    pub goal: String,
    pub size: TaskSize,
    pub director: String,
    pub briefs: Vec<OwnershipBrief>,
    pub roster: Vec<Member>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct DissolutionSummary {
    pub goal: String,
    pub brief_count: usize,
    pub bounce_total: u32,
    pub final_seq: u64,
    pub tick: u64,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ClarifyOption {
    pub id: String,
    pub label: String,
    pub description: String,
}

fn default_true() -> bool {
    true
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ClarifyQuestion {
    pub id: String,
    pub header: String,
    pub question: String,
    pub options: Vec<ClarifyOption>,
    #[serde(default = "default_true")]
    pub allow_custom: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct SwarmState {
    pub plan: SwarmPlan,
    pub log: Vec<PublicPost>,
    pub next_seq: u64,
    pub tick: u64,
    pub dissolved: bool,
    pub dissolution: Option<DissolutionSummary>,
    /// Real Teamwork run bound to this board (None when no model/project is available).
    #[serde(default)]
    pub team_run_id: Option<String>,
    /// Last mirrored Teamwork board seq, so every real worker post appears exactly once.
    #[serde(default)]
    pub team_last_seq: u64,
    /// Mirrored per-agent tool-level activity from the bound Teamwork run.
    #[serde(default)]
    pub activity: Vec<AgentActivity>,
    /// v1.52.0 — stable swarm run id (`sw-…`). `#[serde(default)]` keeps v1.51.0 snapshots readable.
    #[serde(default)]
    pub id: Option<String>,
    /// v1.52.0 — owning project id, recorded on the snapshot for one-click resume.
    #[serde(default)]
    pub project_id: Option<String>,
    /// Owning chat session id, preventing cross-chat swarm collisions.
    #[serde(default)]
    pub chat_id: Option<String>,
    /// v1.52.0 — ms timestamp supplied by the caller when the snapshot was written.
    #[serde(default)]
    pub saved_at_ms: u64,
    /// v1.53.0 — barebones-prompt intake gate awaiting user answers before spawning workers.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub awaiting_user: bool,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub clarifying_questions: Vec<ClarifyQuestion>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub clarify_answers: Option<serde_json::Value>,
}

impl Default for SwarmState {
    fn default() -> Self {
        Self {
            plan: SwarmPlan {
                goal: String::new(),
                size: TaskSize::SmallScopedFix,
                director: "director".to_string(),
                briefs: Vec::new(),
                roster: Vec::new(),
            },
            log: Vec::new(),
            next_seq: 1,
            tick: 0,
            dissolved: false,
            dissolution: None,
            team_run_id: None,
            team_last_seq: 0,
            activity: Vec::new(),
            id: None,
            project_id: None,
            chat_id: None,
            saved_at_ms: 0,
            awaiting_user: false,
            clarifying_questions: Vec::new(),
            clarify_answers: None,
        }
    }
}

/// One concrete tool/model step in an agent's rolling activity ring buffer.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct ActivityStep {
    pub at_ms: u64,
    pub kind: String,
    pub tool: String,
    pub target: String,
    pub summary: String,
    pub ok: bool,
}

impl Default for ActivityStep {
    fn default() -> Self {
        Self { at_ms: 0, kind: String::new(), tool: String::new(), target: String::new(), summary: String::new(), ok: true }
    }
}

/// A live or in-flight model call for one agent (visibility when work is in flight).
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct ActiveModelCall {
    pub model_id: String,
    pub turn: u64,
    pub streaming: bool,
    pub in_flight: bool,
    pub started_at_ms: u64,
}

impl Default for ActiveModelCall {
    fn default() -> Self {
        Self { model_id: String::new(), turn: 0, streaming: false, in_flight: false, started_at_ms: 0 }
    }
}

/// Antigravity-grade per-agent tool-level live activity.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct AgentActivity {
    pub agent_id: String,
    pub role: String,
    pub state: String,
    pub current_tool: String,
    pub target_path_or_arg: String,
    pub last_action_summary: String,
    pub started_at_ms: u64,
    pub elapsed_ms: u64,
    pub active_model_call: Option<ActiveModelCall>,
    pub steps: Vec<ActivityStep>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub thinking: Option<String>,
    #[serde(default)]
    pub turns: u64,
}

impl Default for AgentActivity {
    fn default() -> Self {
        Self {
            agent_id: String::new(), role: String::new(), state: "sleeping".to_string(),
            current_tool: String::new(), target_path_or_arg: String::new(),
            last_action_summary: String::new(), started_at_ms: 0, elapsed_ms: 0,
            active_model_call: None, steps: Vec::new(), thinking: None, turns: 0,
        }
    }
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct FileOverlapSignal {
    pub path: String,
    pub departments: Vec<String>,
    pub brief_ids: Vec<String>,
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct MissingCriticBrief {
    pub brief_id: String,
    pub title: String,
    pub owner: String,
    pub role: String,
    pub verifier: String,
    pub status: String,
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct PostSignalEntry {
    pub seq: u64,
    pub author: String,
    pub classification: String,
    pub reason: String,
}

#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct SwarmSignalSummary {
    pub total_posts: usize,
    pub signal_posts: usize,
    pub chatter_posts: usize,
    pub signal_ratio_pct: u8,
    pub overlap_count: usize,
    pub overlaps: Vec<FileOverlapSignal>,
    pub missing_critic_count: usize,
    pub missing_critic: Vec<MissingCriticBrief>,
    pub posts: Vec<PostSignalEntry>,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct BoardSnapshot {
    pub goal: String,
    pub size: TaskSize,
    pub director: String,
    pub posts: Vec<PublicPost>,
    pub briefs: Vec<OwnershipBrief>,
    pub roster: Vec<Member>,
    pub dissolved: bool,
    pub dissolution: Option<DissolutionSummary>,
    /// Live per-agent tool-level activity, mirrored from the bound Teamwork run.
    #[serde(default)]
    pub activity: Vec<AgentActivity>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub team_run_id: Option<String>,
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub awaiting_user: bool,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub clarifying_questions: Vec<ClarifyQuestion>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub clarify_answers: Option<serde_json::Value>,
    #[serde(default)]
    pub signal: SwarmSignalSummary,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum BoardEvent {
    Post { author: String, text: String },
    Claim { task_id: String, member: String },
    RecordProof { task_id: String, member: String, checks: Vec<String> },
    SubmitForVerification { task_id: String, verifier: String },
    Verify { task_id: String, verifier: String, passed: bool },
    VerifyWithProof { task_id: String, verifier: String, passed: bool, proof: Vec<String> },
    Write { member: String, paths: Vec<String> },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum SwarmError {
    OverlappingOwnership(String, String, String),
    SelfConflict(String),
    UnknownBrief(String),
    UnknownMember(String),
    ForbiddenWrite(String),
    MissingVerificationProof(String),
    PrivilegeEscalation(String),
    InvalidTransition(String, BriefStatus, BriefStatus),
    BounceLimitReached(String),
    RunDissolved,
}

impl std::fmt::Display for SwarmError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            SwarmError::OverlappingOwnership(a, b, p) => {
                write!(f, "briefs {a} and {b} both own {p}")
            }
            SwarmError::SelfConflict(id) => write!(f, "brief {id} owns a path it must not touch"),
            SwarmError::UnknownBrief(id) => write!(f, "unknown brief {id}"),
            SwarmError::UnknownMember(n) => write!(f, "unknown member {n}"),
            SwarmError::ForbiddenWrite(msg) => write!(f, "write refused: {msg}"),
            SwarmError::MissingVerificationProof(id) => write!(
                f,
                "cannot mark {id} Verified without observed check proof (e.g. luau_check, spatial_audit, playtest)"
            ),
            SwarmError::PrivilegeEscalation(msg) => {
                write!(f, "privilege escalation blocked: {msg}")
            }
            SwarmError::InvalidTransition(id, from, to) => {
                write!(f, "brief {id} cannot move from {from:?} to {to:?}")
            }
            SwarmError::BounceLimitReached(id) => write!(f, "brief {id} exceeded bounce limit"),
            SwarmError::RunDissolved => write!(f, "swarm already dissolved"),
        }
    }
}
impl std::error::Error for SwarmError {}

fn norm_path(p: &str) -> String {
    let mut s = p.trim().replace('\\', "/");
    while s.starts_with("./") {
        s = s[2..].to_string();
    }
    while s.ends_with("/") {
        s.pop();
    }
    s.to_ascii_lowercase()
}

/// Directory-aware overlap: equal paths or parent/child containment.
fn path_conflict(a: &str, b: &str) -> bool {
    let a = norm_path(a);
    let b = norm_path(b);
    !a.is_empty()
        && !b.is_empty()
        && (a == b || a.starts_with(&(b.clone() + "/")) || b.starts_with(&(a.clone() + "/")))
}

/// Reject any two briefs claiming the same path and any brief owning a path it must not touch.
pub fn validate_disjoint(briefs: &[OwnershipBrief]) -> Result<(), SwarmError> {
    for (i, a) in briefs.iter().enumerate() {
        for b in briefs.iter().skip(i + 1) {
            for pa in &a.owns {
                for pb in &b.owns {
                    if path_conflict(pa, pb) {
                        return Err(SwarmError::OverlappingOwnership(
                            a.id.clone(),
                            b.id.clone(),
                            norm_path(pa),
                        ));
                    }
                }
            }
        }
    }
    for b in briefs {
        for owned in &b.owns {
            for blocked in &b.must_not_touch {
                if path_conflict(owned, blocked) {
                    return Err(SwarmError::SelfConflict(b.id.clone()));
                }
            }
        }
    }
    Ok(())
}

fn parse_mentions(text: &str) -> Vec<String> {
    let bytes = text.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'@' {
            let boundary = i == 0 || {
                let prev = bytes[i - 1];
                !prev.is_ascii_alphanumeric() && prev != b'_' && prev != b'-' && prev != b'.'
            };
            if boundary && i + 1 < bytes.len() && bytes[i + 1].is_ascii_alphanumeric() {
                let start = i + 1;
                let mut end = start;
                while end < bytes.len()
                    && (bytes[end].is_ascii_alphanumeric() || matches!(bytes[end], b'_' | b'-'))
                    && end - start < 32
                {
                    end += 1;
                }
                let name = text[start..end].to_ascii_lowercase();
                if !out.contains(&name) {
                    out.push(name);
                }
                i = end;
                continue;
            }
        }
        i += 1;
    }
    out
}

fn append_post(
    state: &mut SwarmState,
    author: &str,
    kind: PostKind,
    text: &str,
    task_id: Option<String>,
) -> PublicPost {
    let mentions = parse_mentions(text);
    let lower = text.to_ascii_lowercase();
    let post = PublicPost {
        seq: state.next_seq,
        tick: state.tick,
        author: author.to_ascii_lowercase(),
        kind,
        text: text.to_string(),
        mentions: mentions.clone(),
        task_id: task_id.clone(),
        is_done: lower.contains("[done]"),
        is_bounce: lower.contains("[bounce]") || lower.contains("[escalate]"),
    };
    state.next_seq += 1;
    state.log.push(post.clone());
    for brief in &mut state.plan.briefs {
        let owner = brief.owner.to_ascii_lowercase();
        if mentions.iter().any(|m| m == &owner || m == "all") && !brief.mention_thread.contains(&post.seq) {
            brief.mention_thread.push(post.seq);
            // A Monitor wake must not re-arm itself; any other mention reopens the card.
            if !post.author.eq_ignore_ascii_case("monitor") {
                brief.wake_pending = false;
            }
        }
    }
    post
}

fn extract_paths(task: &str) -> Vec<String> {
    const EXT: [&str; 8] = [".rs", ".luau", ".lua", ".tsx", ".ts", ".json", ".py", ".md"];
    let mut out = Vec::new();
    for token in task.split_whitespace() {
        let t = token.trim_matches(|c: char| !c.is_ascii_alphanumeric() && c != '/' && c != '.' && c != '_');
        if t.is_empty() {
            continue;
        }
        if t.contains("/") || EXT.iter().any(|e| t.to_ascii_lowercase().ends_with(e)) {
            let norm = norm_path(t);
            if !norm.is_empty() && !out.contains(&norm) {
                out.push(norm);
            }
        }
    }
    out
}

fn slug(task: &str) -> String {
    let s: String = task
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c.to_ascii_lowercase() } else { '_' })
        .collect();
    let mut out = String::new();
    for part in s.split("_").filter(|p| !p.is_empty()).take(4) {
        if !out.is_empty() {
            out.push('_');
        }
        out.push_str(part);
    }
    if out.is_empty() {
        "task".to_string()
    } else {
        out
    }
}

fn category_hits(task: &str, words: &[&str]) -> bool {
    let low = task.to_ascii_lowercase();
    words.iter().any(|w| low.contains(w))
}

/// Deterministic sizing; no clock, no randomness, no network.
pub fn classify_size(task: &str) -> TaskSize {
    let scoped_fix = category_hits(task, &["fix", "typo", "bug", "patch", "rename", "tweak", "small fix"])
        && !category_hits(task, &["full game", "entire game", "whole game", "from scratch", "build a game"]);
    let monetization = category_hits(task, &["monetiz", "store", "shop", "iap", "ads", "revenue", "price", "pack", "currency", "coin"]);
    let marketing = category_hits(task, &["growth", "market", "social", "seo", "launch", "acquisition", "discord"]);
    let design = category_hits(task, &["design", "ui", "art", "sprite", "icon", "theme", "layout", "color", "hud"]);
    let systems = category_hits(task, &["system", "script", "luau", "backend", "server", "api", "database", "save", "combat", "inventory", "katana", "sword", "battle", "slash", "dash", "combo", "arena", "egg", "crystal", "ability", "weapon"]);
    let broad = category_hits(task, &[
        "full game", "entire game", "whole game", "from scratch", "build a game",
        "build me a", "complete game", "platform", "multi",
        "game", "arena", "simulator", "tycoon", "obby", "battler", "rpg", "survival",
        "tower defense", "make a ", "create a ",
    ]);
    let domains = [monetization, marketing, design, systems].iter().filter(|b| **b).count();
    if (!scoped_fix && (broad || domains >= 2)) || domains >= 3 {
        TaskSize::FullStudio
    } else {
        TaskSize::SmallScopedFix
    }
}

/// Plainly harmful asks (stealing logins, phishing, flooding someone) never start a build team,
/// not even a forced one. The coordinator answers them alone and can say no.
pub fn looks_harmful(task: &str) -> bool {
    let t = task.to_ascii_lowercase();
    let any = |words: &[&str]| words.iter().any(|w| t.contains(w));
    any(&["phishing", "keylogger", "ip grabber", "cookie logger", "robux generator", "ddos"])
        || (any(&["steal", "grab", "harvest", "hack into", "log in as"])
            && any(&["password", "login", "credit card", "personal info", "cookie", "accounts"]))
}

/// The coordinator answers alone by default; a team starts only for real multi-part
/// build work. Greetings, questions and small asks never spin one up.
pub fn needs_swarm(task: &str) -> bool {
    let low = task.trim().to_ascii_lowercase();
    let builds = category_hits(&low, &["build", "make ", "create", "generate", "implement", "design", "develop"]);
    let chatty = low.ends_with('?')
        || low.split_whitespace().count() < 4
        || ["hi", "hey", "hello", "thanks", "thank", "what", "how", "why", "who", "when", "where", "which", "is ", "are ", "does ", "do "]
            .iter()
            .any(|w| low.split_whitespace().next().is_some_and(|f| f.trim_matches(|c: char| !c.is_ascii_alphabetic()) == w.trim()));
    !(chatty && !builds || low.is_empty()) && classify_size(task) == TaskSize::FullStudio
}

/// True when a full-game request is short/barebones and benefits from 3–5 quick
/// clarifying questions before locking the spec & launching the worker swarm.
pub fn needs_clarifying_questions(task: &str) -> bool {
    let trimmed = task.trim();
    if trimmed.is_empty() || classify_size(trimmed) != TaskSize::FullStudio {
        return false;
    }
    let low = trimmed.to_ascii_lowercase();
    if low.contains("[locked game spec]") || low.contains("visual style:") || low.contains("clarif") {
        return false;
    }
    // "like <known game>" already says what to build; the team researches the reference
    // instead of quizzing the person with canned questions.
    if category_hits(&low, &[" like ", "similar to", "inspired by", "clone of", "version of"]) {
        return false;
    }
    // Detailed multi-line specs (>= 320 chars or >= 4 explicit sections) skip straight to build.
    let newline_sections = trimmed.lines().filter(|l| !l.trim().is_empty()).count();
    trimmed.len() < 320 && newline_sections < 4
}

/// The game title a person gave in plain words: "call it X", "called X", "named X" or a quoted name.
pub fn game_title_from_prompt(task: &str) -> Option<String> {
    let low = task.to_ascii_lowercase();
    let from = ["call it ", "called ", "named ", "name it ", "title it "]
        .iter()
        .filter_map(|k| low.find(k).map(|i| i + k.len()))
        .min()?;
    let rest = task[from..].trim_start_matches(['"', '\'', '“']);
    let end = rest.find(|c: char| matches!(c, '.' | ',' | '!' | '?' | '"' | '”' | '\n' | ';')).unwrap_or(rest.len());
    let title: String = rest[..end]
        .trim()
        .chars()
        .filter(|c| c.is_alphanumeric() || matches!(c, ' ' | '-' | '_'))
        .collect();
    let title = title.trim().to_string();
    (!title.is_empty() && title.chars().count() <= 64).then_some(title)
}

/// True when a prompt describes a tower defense or wave defense hero game.
pub fn is_tower_defense_prompt(task: &str) -> bool {
    let low = task.to_ascii_lowercase();
    category_hits(
        &low,
        &[
            "tower defense",
            "tower-defense",
            "wave defense",
            "td_wave_defense",
            "hero defense",
            "lane defense",
            " td ",
            "td game",
            "unit placement",
            "place units",
            "defend the core",
            "defend the base",
        ],
    ) || low.ends_with(" td")
}

/// True when a prompt describes a simulator, clicker, hatcher, collector, or gacha progression game.
pub fn is_simulator_prompt(task: &str) -> bool {
    let low = task.to_ascii_lowercase();
    category_hits(
        &low,
        &[
            "simulator",
            "clicker",
            "hatch",
            "pet",
            "egg",
            "rebirth",
            "prestige",
            "auto-farm",
            "autofarm",
            "zone",
            "grind",
            "rng",
            "tycoon",
            "collector",
            "summon",
            "gacha",
            "for anime",
            "throw a ",
            "throw dice",
        ],
    )
}

/// Build 4 crisp, clickable clarifying questions tailored to a barebones game prompt.
pub fn build_clarifying_questions(task: &str) -> Vec<ClarifyQuestion> {
    if is_tower_defense_prompt(task) {
        return vec![
            ClarifyQuestion {
                id: "theme_art".into(),
                header: "Visual Style".into(),
                question: "Which world setting and lighting direction should lead the Safe Hub & Defense Stages?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "sunlit_sanctuary_plaza".into(), label: "Sunlit Sanctuary Plaza & Courtyard Stage (Recommended)".into(), description: "Sculpted marble terrace plaza Safe Hub with coastal horizon vistas and a glowing portal into a multi-lane defense courtyard.".into() },
                    ClarifyOption { id: "highland_valley_td".into(), label: "Highland Valley Ramparts & Bridge Stage".into(), description: "Golden-hour stone courtyard hub with terraced terrain cliffs and wind-carved enemy lanes.".into() },
                    ClarifyOption { id: "twilight_metropolis_td".into(), label: "Twilight Metropolis Command Citadel".into(), description: "Warm sunset skyline command hub with tiered placement pads and cyan/amber energy lanes.".into() },
                ],
            },
            ClarifyQuestion {
                id: "core_loop".into(),
                header: "Core Loop".into(),
                question: "Which wave defense & unit summon loop should anchor gameplay?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "wave_defense_sanctuary".into(), label: "Hero Wave Defense — Safe Hub + Defense Stage + R15 Summons + Traits (Recommended)".into(), description: "Zero-death Safe Hub with guided 60s onboarding beam -> Summon R15 heroes & reroll Traits -> enter in-place Stage portal -> place/upgrade Ground & Hill heroes across 10+ waves & Bosses.".into() },
                    ClarifyOption { id: "endless_boss_rush_td".into(), label: "Endless Wave & Boss Rush TD".into(), description: "Escalating infinite waves, timed raid bosses, and live damage/wave leaderboards.".into() },
                    ClarifyOption { id: "coop_story_acts_td".into(), label: "Story Acts + Challenge Modifiers".into(), description: "Multi-act stage progression with selectable challenge modifiers and first-clear gem bonuses.".into() },
                ],
            },
            ClarifyQuestion {
                id: "companion_depth".into(),
                header: "Heroes & Traits".into(),
                question: "How should R15 hero summoning, traits, and upgrades deepen progression?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "summon_pity_traits".into(), label: "1x/10x Summon Banners + Pity + Trait Rerolls (Recommended)".into(), description: "Dressed R15 HumanoidDescription heroes, Legendary/Mythic pity counters, Auto-Sell filter, and weighted DPS/SPA/Range traits.".into() },
                    ClarifyOption { id: "evolve_relics".into(), label: "Hero Evolution + Relics + Synergy Buffs".into(), description: "Craft evolution materials from stage drops to unlock mythic forms and elemental team buffs.".into() },
                    ClarifyOption { id: "shiny_ascension".into(), label: "Shiny Variants & Ascension Ranks".into(), description: "Duplicate-fuse ascension tiers, aura trails, and showcase companions in the Safe Hub.".into() },
                ],
            },
            ClarifyQuestion {
                id: "progression".into(),
                header: "Progression & Monetization".into(),
                question: "How should retention, battlepass, and Robux passes be structured?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "obsidian_monetization_pass".into(), label: "Battlepass + Quests + Codes + 2x Speed / VIP / Gem Packs (Recommended)".into(), description: "Server-only idempotent ProcessReceipt, Starter Pack, 2x Speed, 2x Gems, 3x Summon, Auto-Skip, Daily Quests, and starter Codes.".into() },
                    ClarifyOption { id: "f2p_fair_cosmetics".into(), label: "100% Earnable F2P + Cosmetics".into(), description: "All QoL speeds and slots unlock via stage milestones; Robux passes stay strictly cosmetic/VIP.".into() },
                    ClarifyOption { id: "competitive_leaderboards".into(), label: "Global Endless Ranks & Weekly Challenges".into(), description: "OrderedDataStore wave/DPS leaderboards with rotating weekly trait token challenges.".into() },
                ],
            },
        ];
    }
    if is_simulator_prompt(task) {
        return vec![
            ClarifyQuestion {
                id: "theme_art".into(),
                header: "Visual Style".into(),
                question: "Which world setting and visual style should lead the hub & zones?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "sunlit_sanctuary_sim".into(), label: "Sunlit Sanctuary Plaza & Coastal Islands (Recommended)".into(), description: "Terraced limestone star plaza, sculpted canopy trees, glowing zone portals, and obsidian-glass HUD.".into() },
                    ClarifyOption { id: "twilight_metropolis_sim".into(), label: "Twilight Metropolis Hub".into(), description: "Golden-dusk skyline avenue, holographic incubators, cyan/emerald breakables, and sleek tactical HUD.".into() },
                    ClarifyOption { id: "highland_valley_sim".into(), label: "Highland Valley Sanctum".into(), description: "Sunlit terraced ridges, carved stone breakable vaults, and luminous fantasy relics.".into() },
                ],
            },
            ClarifyQuestion {
                id: "core_loop".into(),
                header: "Core Grind Loop".into(),
                question: "What should power the main second-to-second simulator farm loop?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "breakables_autofarm".into(), label: "Breakables + Auto-Farm + Coin Magnet (Recommended)".into(), description: "Send equipped companions to shatter chests & crystals, scoop magnetized drops, and toggle hands-free Auto-Farm.".into() },
                    ClarifyOption { id: "wave_defense_sanctuary".into(), label: "Hero Wave Defense — Safe Hub + Defense Stage + R15 Summons + Traits".into(), description: "Safe Hub with 60s guided onboarding, R15 HumanoidDescription hero summons & Trait rerolls, and in-place Wave Defense Stage.".into() },
                    ClarifyOption { id: "clicker_boss_rush".into(), label: "Power Clicker + Boss Gates".into(), description: "Tap/slash to stack power fast, burst timed zone guardians, and smash gate barriers.".into() },
                    ClarifyOption { id: "steal_collector_tycoon".into(), label: "Harvest, Fuse & Base Showcase".into(), description: "Collect rare spawns, slot them onto income pedestals, and upgrade your home shrine.".into() },
                ],
            },
            ClarifyQuestion {
                id: "companion_depth".into(),
                header: "Companions & Gacha".into(),
                question: "Which companion, hatching, and upgrade mechanics should headline progression?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "pets_and_fusing".into(), label: "1x/3x/8x Eggs + Pity + Shiny/Fuse (Recommended)".into(), description: "Multi-egg incubators with guaranteed pity, Auto-Delete filter, Equip-Best formation, and Enchant Anvil fusing.".into() },
                    ClarifyOption { id: "anime_units_traits".into(), label: "Summon Heroes + Trait Rerolls + Evolve".into(), description: "Animated R15/3D anime companions with passive auras, trait rolls, and rarity upgrades.".into() },
                    ClarifyOption { id: "rng_relics_aura".into(), label: "RNG Aura Rolls + Craft Gear".into(), description: "Luck-boosted aura rolls with craftable charms, pity tiers, and showcase titles.".into() },
                ],
            },
            ClarifyQuestion {
                id: "progression".into(),
                header: "Progression & Retention".into(),
                question: "How should zones, rebirths, and monetization feel?".into(),
                allow_custom: true,
                options: vec![
                    ClarifyOption { id: "zones_rebirth_pass".into(), label: "Multi-Zone Unlocks + Rebirths + Battlepass (Recommended)".into(), description: "Unlock escalating zones, Rebirth for permanent multipliers, plus Daily Login, Quests, Codes, and optional Robux passes.".into() },
                    ClarifyOption { id: "f2p_fair_cosmetics".into(), label: "100% Earnable F2P + Cosmetics".into(), description: "All multipliers and auto-QoL unlock in-game; optional VIP/cosmetic passes stay strictly non-P2W.".into() },
                    ClarifyOption { id: "infinite_prestige".into(), label: "Endless Rebirth Ranks & Global Leaderboards".into(), description: "Rapid prestige tiers, zone mastery badges, and competitive OrderedDataStore ranks.".into() },
                ],
            },
        ];
    }
    let low = task.to_ascii_lowercase();
    let is_combat = category_hits(&low, &["katana", "sword", "arena", "combat", "battle", "fight", "dash", "boss", "pvp"]);
    let is_collector = category_hits(&low, &["egg", "pet", "hatch", "card", "collect", "gacha", "steal", "spirit", "unit"]);

    let loop_q = if is_combat {
        ClarifyQuestion {
            id: "core_loop".into(),
            header: "Core Loop".into(),
            question: "What makes the core combat & scoring loop stand out?".into(),
            allow_custom: true,
            options: vec![
                ClarifyOption { id: "combo_extraction".into(), label: "Combo + Crystal Bounty (Recommended)".into(), description: "Chain dash-slashes for multiplier streaks, shatter crystals for shards, and bank bounties before getting KO'd.".into() },
                ClarifyOption { id: "koth_zones".into(), label: "Dynamic Shrine Control".into(), description: "Hold rotating high-ground shrine rings while deflecting rivals and farming crystal spawns.".into() },
                ClarifyOption { id: "boss_pvpve".into(), label: "PvPvE Boss Waves".into(), description: "Fight rival players while racing to land final hits on periodic sky guardian bosses.".into() },
            ],
        }
    } else if is_collector {
        ClarifyQuestion {
            id: "core_loop".into(),
            header: "Core Loop".into(),
            question: "How should players earn, collect, and risk rewards?".into(),
            allow_custom: true,
            options: vec![
                ClarifyOption { id: "steal_extract".into(), label: "Break, Fuse & Raid (Recommended)".into(), description: "Break rare spawns, display them on your shrine pedestals for passive income, and raid rival bases.".into() },
                ClarifyOption { id: "dungeon_waves".into(), label: "Expedition Waves".into(), description: "Use collected companions in timed wave trials to unlock higher-tier realms.".into() },
                ClarifyOption { id: "cozy_tycoon".into(), label: "Relaxed Showcase Progression".into(), description: "Focus on hatching, fusing rarities, and upgrading your base safely without PvP raids.".into() },
            ],
        }
    } else {
        ClarifyQuestion {
            id: "core_loop".into(),
            header: "Core Loop".into(),
            question: "What should drive moment-to-moment excitement in the core loop?".into(),
            allow_custom: true,
            options: vec![
                ClarifyOption { id: "fast_action".into(), label: "Fast Skill + High-Risk Rewards (Recommended)".into(), description: "Snappy movement/abilities, escalating streaks, and clear landmark objectives.".into() },
                ClarifyOption { id: "coop_boss".into(), label: "Co-op Objectives & Bosses".into(), description: "Team up against timed arena threats and shared world events.".into() },
                ClarifyOption { id: "builder_tycoon".into(), label: "Upgrade & Unlock Loop".into(), description: "Steady resource gathering, base upgrades, and new zone unlocks.".into() },
                ClarifyOption { id: "wave_defense_sanctuary".into(), label: "Hero Wave Defense — Safe Hub + Defense Stage + R15 Summons + Traits".into(), description: "Safe Hub with 60s guided onboarding, R15 HumanoidDescription hero summons & Trait rerolls, and in-place Wave Defense Stage.".into() },
            ],
        }
    };

    vec![
        ClarifyQuestion {
            id: "theme_art".into(),
            header: "Visual Style".into(),
            question: "Which visual art direction and color palette should lead the world & HUD?".into(),
            allow_custom: true,
            options: vec![
                ClarifyOption { id: "sunlit_anime".into(), label: "Sunlit Anime Shrine (Recommended)".into(), description: "Warm golden-hour sky, cel-inspired colors, crisp dark-glass + gold anime HUD, sculpted cherry/cypress foliage.".into() },
                ClarifyOption { id: "cyber_neon".into(), label: "Neon Cyber Dojo".into(), description: "Dusk twilight sky, cyan/magenta energy arcs, sleek dark tactical HUD, glowing stone pillars.".into() },
                ClarifyOption { id: "arcane_fantasy".into(), label: "Arcane Jade Sanctum".into(), description: "Emerald stone ruins, warm lantern pools, carved obsidian & gold HUD plates.".into() },
            ],
        },
        loop_q,
        ClarifyQuestion {
            id: "progression".into(),
            header: "Progression".into(),
            question: "How should progression and monetization feel?".into(),
            allow_custom: true,
            options: vec![
                ClarifyOption { id: "f2p_fair".into(), label: "100% Earnable F2P + Cosmetics (Recommended)".into(), description: "Everything gameplay-critical is earned in-game; optional VIP/cosmetic passes stay strictly non-P2W.".into() },
                ClarifyOption { id: "rebirth_tiers".into(), label: "Rebirth Multipliers & Unlock Tiers".into(), description: "Rebirth resets currency for permanent power tiers, new blades/auras, and prestige badges.".into() },
                ClarifyOption { id: "pure_arena".into(), label: "Pure Skill Match Unlocks".into(), description: "Minimal grind; unlock visual finishers, titles, and stances through streaks.".into() },
            ],
        },
        ClarifyQuestion {
            id: "world_atmosphere".into(),
            header: "World & Landmarks".into(),
            question: "What focal landmarks and verticality should anchor the map?".into(),
            allow_custom: true,
            options: vec![
                ClarifyOption { id: "tiered_islands".into(), label: "Multi-Tier Bridges & Torii Plaza (Recommended)".into(), description: "Central stepped courtyard with 2-pillar Torii gates, glowing shrine bridges, jump wind-currents, and sculpted trees.".into() },
                ClarifyOption { id: "colosseum".into(), label: "Sunken Colosseum & Rim Pillars".into(), description: "Tiered stone arena bowl with elevated dueling perches and ancient broken arches.".into() },
                ClarifyOption { id: "pagoda_sanctum".into(), label: "Pagoda Courtyard & Crystal Falls".into(), description: "Layered rooftop platforms, waterfall cliffs, and lantern-lit training paths.".into() },
            ],
        },
    ]
}

/// Apply the user's clarifying answers (structured selections + optional freeform
/// text), lock the enriched goal on the board, and return the enriched goal string.
pub fn apply_clarify_answers(state: &mut SwarmState, answers: &serde_json::Value, free_text: Option<&str>) -> String {
    let mut lines: Vec<String> = Vec::new();
    let mut human_summary: Vec<String> = Vec::new();

    if let Some(obj) = answers.as_object() {
        for q in &state.clarifying_questions {
            if let Some(val) = obj.get(&q.id) {
                let chosen_raw = val.as_str().map(str::trim).filter(|s| !s.is_empty());
                if let Some(chosen) = chosen_raw {
                    let resolved = q
                        .options
                        .iter()
                        .find(|o| o.id == chosen || o.label.eq_ignore_ascii_case(chosen))
                        .map(|o| format!("{} — {}", o.label, o.description))
                        .unwrap_or_else(|| chosen.to_string());
                    lines.push(format!("- {}: {}", q.header, resolved));
                    let shown = q.options.iter().find(|o| o.id == chosen).map(|o| o.label.trim_end_matches(" (Recommended)")).unwrap_or(chosen);
                    human_summary.push(format!("{}: {}", q.header, shown));
                }
            }
        }
        for (k, v) in obj {
            if state.clarifying_questions.iter().any(|q| &q.id == k) {
                continue;
            }
            if let Some(s) = v.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                lines.push(format!("- {}: {}", k, s));
                human_summary.push(format!("{}: {}", k, s));
            }
        }
    }
    if let Some(extra) = free_text
        .map(str::trim)
        .map(|s| s.strip_prefix("@director").map(str::trim).unwrap_or(s))
        .filter(|s| !s.is_empty())
    {
        lines.push(format!("- Additional user direction: {extra}"));
        human_summary.push(extra.to_string());
    }
    if lines.is_empty() {
        for q in &state.clarifying_questions {
            if let Some(first) = q.options.first() {
                lines.push(format!("- {}: {} — {}", q.header, first.label, first.description));
                human_summary.push(format!("{}: {}", q.header, first.label));
            }
        }
    }

    let base_goal = state.plan.goal.trim().to_string();
    let enriched = format!(
        "{base_goal}\n\n[Locked Game Spec]\n{}\n\nNon-negotiable bar: Zero-lollipop sculpted/layered foliage & landmarks, <=15-stud neural mesh limit (large studio architecture uses `MaterialVariantsKit` PBR parts + recessed Neon windows — NEVER stretched neural blobs), `WorldPlacement` raycast-snap & deck-containment math (0 overhanging, 0 floating, 0 overlapping, `spatial_audit` 0 findings), authentic R15 `R15AvatarKit` / `Players:CreateHumanoidModelFromDescription` avatars (clean skin/outfit separation, ZERO fake Part-stack or color-washed NPCs), Safe Hub with zero lobby damage + 60s guided floor-beam onboarding & 4-step objective tracker, single canonical `Shared/AnimeUiKit.luau` + `ModalManager` (ZERO duplicate `Client/UiKit.luau`, ZERO silent `pcall(require)` swallows, server-only `ProcessReceipt`), `ui_kit_scaffold` + image-generated `per_icon` UI icons (ZERO `blender_studio_3d` or `procedural_fallback` stand-ins), 100% interactive menu/hotkey/`ProximityPrompt` verification (`sandbox_playtest` `interactive_audit.passed == true`, `unwired_prompts == []`, `core_loop.hud.passed == true`), textured terrain & Lighting/Atmosphere, non-overlapping proximity billboards (MaxDistance <= 40), polished sleek obsidian-glass HUD verified at both 1920x1080 and 844x390 via studio_verify_device + split `.openro/visual_refs/{{world,ui}}/` visual_critique (`score_10 >= 8`).",
        lines.join("\n")
    );
    let was_pure_2d = state.plan.size == TaskSize::FullStudio
        && !state
            .plan
            .roster
            .iter()
            .any(|m| matches!(m.role, Role::Architect | Role::Sculptor));
    state.awaiting_user = false;
    state.clarify_answers = Some(answers.clone());
    state.plan = plan_from_chat_for_mode(&enriched, was_pure_2d);
    let post_text = if human_summary.is_empty() {
        "Confirmed defaults — start building.".to_string()
    } else {
        human_summary.join(" · ")
    };
    append_post(state, "human", PostKind::Post, &post_text, None);
    enriched
}

fn find_member<'a>(plan: &'a SwarmPlan, name: &str) -> Option<&'a Member> {
    plan.roster.iter().find(|m| m.name.eq_ignore_ascii_case(name))
}

pub fn brief<'a>(plan: &'a SwarmPlan, id: &str) -> Option<&'a OwnershipBrief> {
    plan.briefs.iter().find(|b| b.id == id)
}

fn brief_mut<'a>(plan: &'a mut SwarmPlan, id: &str) -> Option<&'a mut OwnershipBrief> {
    plan.briefs.iter_mut().find(|b| b.id == id)
}

impl OwnershipBrief {
    pub fn with_phase(mut self, phase: u8, depends_on: Vec<String>) -> Self {
        self.phase = phase;
        self.depends_on = depends_on;
        self
    }
}

pub fn new_brief(id: &str, title: &str, owner: &str, role: Role, verifier: &str, owns: Vec<String>, done: String) -> OwnershipBrief {
    OwnershipBrief {
        id: id.to_string(),
        title: title.to_string(),
        owner: owner.to_string(),
        role,
        verifier: verifier.to_string(),
        owns,
        must_not_touch: Vec::new(),
        done_criteria: done,
        status: BriefStatus::Pending,
        mention_thread: Vec::new(),
        bounce_count: 0,
        wake_pending: false,
        depends_on: Vec::new(),
        phase: 1,
        proof_checks: Vec::new(),
        written: Vec::new(),
        started_ms: 0,
        done_ms: 0,
    }
}

pub fn fill_must_not_touch(briefs: &mut [OwnershipBrief]) {
    for i in 0..briefs.len() {
        let mut blocked = Vec::new();
        for (j, other) in briefs.iter().enumerate() {
            if i == j {
                continue;
            }
            for p in &other.owns {
                if !blocked.contains(p) {
                    blocked.push(p.clone());
                }
            }
        }
        briefs[i].must_not_touch = blocked;
    }
}

/// Infer canonical Studio biome realm preset (`sanctuary|harbor|metro|citadel|valley|skyisland`)
/// for a project goal (user-facing titles stay natural English in world_kit / UI).
pub fn infer_realm_preset(goal: &str) -> &'static str {
    let low = goal.to_ascii_lowercase();
    if low.contains("skyisland")
        || low.contains("sky")
        || low.contains("cloud")
        || low.contains("celestial")
        || low.contains("floating")
    {
        "skyisland"
    } else if low.contains("citadel")
        || low.contains("vault")
        || low.contains("raid")
        || low.contains("heist")
        || low.contains("crypt")
        || low.contains("obsidian")
        || low.contains("dungeon")
        || low.contains("shadow")
    {
        "citadel"
    } else if low.contains("harbor")
        || low.contains("corsair")
        || low.contains("pirate")
        || low.contains("coastal")
        || low.contains("cove")
        || low.contains("galleon")
    {
        "harbor"
    } else if low.contains("metro")
        || low.contains("neon")
        || low.contains("cyber")
        || low.contains("twilight")
        || low.contains("metropolis")
        || low.contains("city")
        || low.contains("sunset")
    {
        "metro"
    } else if low.contains("valley")
        || low.contains("highland")
        || low.contains("forest")
        || low.contains("meadow")
        || low.contains("ruins")
    {
        "valley"
    } else {
        "sanctuary"
    }
}

/// Compatibility alias returning canonical backend realm preset IDs.
pub fn infer_biome_theme(goal: &str) -> &'static str {
    infer_realm_preset(goal)
}

/// Decompose any chat task into a Director-owned public plan with phased, disjoint briefs.
pub fn plan_from_chat(task: &str) -> SwarmPlan {
    plan_from_chat_for_mode(task, false)
}

/// Build a swarm plan tailored for either standard 3D Roblox games (`pure_2d = false`)
/// or pure 2D/UI Rojo games (`pure_2d = true`, skipping 3D terrain/R15 tasks).
pub fn plan_from_chat_for_mode(task: &str, pure_2d: bool) -> SwarmPlan {
    let goal = task.trim().to_string();
    let size = classify_size(&goal);
    let director = "director".to_string();
    let (briefs, roster) = match size {
        TaskSize::SmallScopedFix => {
            let owns = {
                let p = extract_paths(&goal);
                if p.is_empty() { vec!["src/".to_string()] } else { p }
            };
            let briefs = vec![new_brief(
                "t1",
                &goal,
                "worker",
                Role::Worker,
                "tester",
                owns,
                "Changes applied, checks pass, and Tester verified the diff on the public board.".to_string(),
            )];
            let roster = vec![
                Member { name: director.clone(), role: Role::Director, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "worker".into(), role: Role::Worker, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "tester".into(), role: Role::Tester, state: MemberState::Active, cursor_seq: 0, current_brief: None },
            ];
            (briefs, roster)
        }
        TaskSize::FullStudio if pure_2d => {
            let t1_done = "Build and verify responsive 2D ScreenGui architecture (Lobby/HUD, Summon/Gacha, Collection/Squad, Battle/Tower, Shop modals) at 1920x1080 & 844x390 with crisp image chrome, `ModalManager`, zero text overlap (`studio_verify_ui_craft`), and `ui-critic-rubric` >= 8/10.".to_string();
            let t2_done = "Generate/polish 2D sprite & UI art using the user's configured `art_workflow` (e.g. `pixel_sprite_forge` `ResampleMode = Pixelated` / integer 4x-8x scale / `ImageRectOffset` atlases, or `ui_kit_generate` per-icon) with style-lock consistency, content safety clean, and zero placeholders.".to_string();
            let t3_done = "Implement --!strict server/client 2D gameplay systems, remote events/functions, progression/gacha/battle state, `ProfileStore` + `BindToClose`, 100% wired buttons/hotkeys, and 0 client/server console errors in Play Solo.".to_string();
            let t4_done = "Read skill `game-feel-juice`; add looping BGM (`music_import`), crisp UI/battle/gacha SFX, tween/screen-shake/rarity-reveal polish, and `studio_verify_audio` pass.".to_string();
            let t5_done = "Server-only `MonetizationService` (`ProcessReceipt` NEVER in client scripts) with `PurchaseId` ring-buffer dedup, cached GamePasses, balanced `economy_sim`, and `monetization_audit` pass.".to_string();
            let mut briefs = vec![
                new_brief("t1", "2D UI layout, ScreenGuis & responsive HUD", "artisan", Role::Artisan, "critic", vec!["src/ui/".into(), "src/client/".into()], t1_done).with_phase(2, vec![]),
                new_brief("t2", "2D sprites, pixel-art cards, icons & style lock", "lookdev", Role::Lookdev, "critic", vec!["art/".into(), "assets/ui/".into()], t2_done).with_phase(3, vec!["t1".into()]),
                new_brief("t3", "Core 2D game systems, remotes & persistence", "engineer", Role::Engineer, "critic_2", vec!["src/server/".into(), "src/shared/".into()], t3_done).with_phase(3, vec!["t1".into()]),
                new_brief("t4", "2D UI tween juice, SFX/BGM audio & reveal FX", "juice", Role::Juice, "critic", vec!["assets/audio/".into(), "src/vfx/".into()], t4_done).with_phase(4, vec!["t2".into(), "t3".into()]),
                new_brief("t5", "Monetization, economy balance & store copy", "economist", Role::Economist, "critic_2", vec!["src/monetization/".into(), "docs/store/".into(), "docs/marketing/".into()], t5_done).with_phase(4, vec!["t3".into()]),
            ];
            fill_must_not_touch(&mut briefs);
            let roster = vec![
                Member { name: director.clone(), role: Role::Director, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "artisan".into(), role: Role::Artisan, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "lookdev".into(), role: Role::Lookdev, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "engineer".into(), role: Role::Engineer, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "juice".into(), role: Role::Juice, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "economist".into(), role: Role::Economist, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "critic".into(), role: Role::Critic, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "critic_2".into(), role: Role::Critic, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "monitor".into(), role: Role::Monitor, state: MemberState::Sleeping, cursor_seq: 0, current_brief: None },
                Member { name: "narrator".into(), role: Role::Narrator, state: MemberState::Sleeping, cursor_seq: 0, current_brief: None },
            ];
            (briefs, roster)
        }
        TaskSize::FullStudio => {
            let is_td = is_tower_defense_prompt(&goal);
            let realm_preset = infer_realm_preset(&goal);
            let t1_title = if is_td {
                "Wave Defense Sanctuary terrain & spatial scene graph"
            } else {
                "Realm terrain & spatial scene graph"
            };
            let t1_done = format!(
                "Generate SmoothVoxel terrain via `terrain_sculpt` (`realm:\"{realm_preset}\"`) and lock `scene/scene_graph.json` via `scene_graph_plan` + `scene_graph_audit` (passed=true, >=35-stud unobstructed spawn sightline to hero focal landmark, zero AABB overlap); `critic` signs off Phase 2 before Phase 3 begins."
            );
            let t2_done = format!(
                "Drive Tripo Agentic Canvas (`adapter_invoke` `tripo-agentic-canvas-cli` / `POST /api/tripo/canvas` / `asset_forge_autoproduce` `builder:\"tripo_canvas\"`) as primary 3D generator -> Retopology -> Smart UV -> PBR -> Blender `.mesh` v2.00 + honest visual audit, using Free Blender MCP (`blender-mcp-oss` + `mesh_generate`) with Roblox stylization defaults (`1u = 1 stud`, satin PBR) as the free default; build focal 3D landmarks & <=15-stud props via `world_kit_generate` (theme:`{realm_preset}`), modular studio architecture using `MaterialVariantsKit` + recessed Neon windows (NEVER stretched >15-stud neural blobs), and dressed `R15AvatarKit` (`Players:CreateHumanoidModelFromDescription`) NPCs (`r15_clothing_generate`, `SpecialMesh.Offset = Vector3.zero`, clean skin/hair/outfit separation); `WorldPlacement` raycast-snap, `spatial_audit` 0 findings."
            );
            let t3_done = "Scaffold `ui_kit_scaffold` (`AnimeUiKit.luau` + Wally `Fusion`) and forge crisp UI icons via `ui_kit_generate` (`mode:\"per_icon\",provider:\"chatgpt-browser-cli\"` — image-generated art only; `blender_studio_3d` and `procedural_fallback` are stand-ins that block finishing; zero `#FF00FF` leaks), build single canonical `Shared/AnimeUiKit.luau` (replacing legacy `Shared/UiKit.luau`) + `ModalManager` (muting Workspace `Highlight`s on open), stud-scaled `BillboardGui`s (`UDim2.fromScale`, `MaxDistance <= 52`), responsive HUD at 1920x1080 & 844x390, zero clipped buttons/tiny Viewports/stale empty modals.".to_string();
            let t4_done = format!(
                "Configure golden-hour/realm Lighting (`ClockTime = 14.5`, Atmosphere, SunRays, realm `{realm_preset}` palette), modular `MaterialVariantsKit` / `pbr_material_generate` textures (never runtime `MaterialVariant` map writes inside pcall), character faces (`anime_face_generate`), and live pixel framing ready for split World/UI Critic review (`score_10 >= 8`)."
            );
            let t5_done = if is_td {
                "Implement --!strict server/client Wave Defense loops, `R15AvatarKit` Summon/Trait services, Safe Hub zero lobby damage, 60s guided floor-beam onboarding, `ProfileStore` + `BindToClose`, 100% wired buttons/hotkeys/ProximityPrompts, and 0 console errors pre/post rejoin.".to_string()
            } else {
                "Implement --!strict server/client gameplay loops, Safe Hub zero lobby damage, 60s guided floor-beam onboarding, `ProfileStore` + `BindToClose`, 100% wired buttons/hotkeys/ProximityPrompts, and 0 console errors pre/post rejoin.".to_string()
            };
            let t6_done = "Read skill `game-feel-juice`; add copyright-free looping BGM (`music_import`), crisp action/UI SFX (`sfx_pack_*`/`audio_generate`), stylized `Beam`/`Trail`/`ParticleEmitter` combat/hatch VFX & camera feel (`studio_verify_audio` passed, `VFX.NO_LIVE_FEEL` absent).".to_string();
            let t7_done = "Server-only `MonetizationService` (`ProcessReceipt` NEVER in client scripts) with `PurchaseId` ring-buffer dedup, cached GamePasses, `economy_sim` balanced, `monetization_audit` & store metadata pass taste/publish gates.".to_string();
            let mut briefs = vec![
                new_brief("t1", t1_title, "architect", Role::Architect, "critic", vec!["scene/".into(), "src/terrain/".into()], t1_done).with_phase(2, vec![]),
                new_brief("t2", "3D landmarks, hero props & dressed R15 rigs", "sculptor", Role::Sculptor, "critic", vec!["assets/meshes/".into(), "models/".into(), "src/world/".into()], t2_done).with_phase(3, vec!["t1".into()]),
                new_brief("t3", "Obsidian-glass UI sheets, HUD & modals", "artisan", Role::Artisan, "critic_2", vec!["art/ui/".into(), "src/ui/".into()], t3_done).with_phase(3, vec!["t1".into()]),
                new_brief("t4", "Atmosphere, PBR materials & lookdev pass", "lookdev", Role::Lookdev, "critic", vec!["art/materials/".into(), "art/faces/".into(), "src/lighting/".into()], t4_done).with_phase(4, vec!["t1".into(), "t2".into()]),
                new_brief("t5", "Core gameplay systems, remotes & client loop", "engineer", Role::Engineer, "critic_2", vec!["src/server/".into(), "src/shared/".into(), "src/client/".into()], t5_done).with_phase(4, vec!["t1".into(), "t3".into()]),
                new_brief("t6", "VFX flipbooks, beams, audio BGM/SFX & feel", "juice", Role::Juice, "critic", vec!["assets/audio/".into(), "src/vfx/".into()], t6_done).with_phase(4, vec!["t2".into()]),
                new_brief("t7", "Monetization, economy balance & store copy", "economist", Role::Economist, "critic_2", vec!["src/monetization/".into(), "docs/store/".into(), "docs/marketing/".into()], t7_done).with_phase(4, vec!["t5".into()]),
            ];
            fill_must_not_touch(&mut briefs);
            let roster = vec![
                Member { name: director.clone(), role: Role::Director, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "architect".into(), role: Role::Architect, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "sculptor".into(), role: Role::Sculptor, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "artisan".into(), role: Role::Artisan, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "lookdev".into(), role: Role::Lookdev, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "engineer".into(), role: Role::Engineer, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "juice".into(), role: Role::Juice, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "economist".into(), role: Role::Economist, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "critic".into(), role: Role::Critic, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "critic_2".into(), role: Role::Critic, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "monitor".into(), role: Role::Monitor, state: MemberState::Sleeping, cursor_seq: 0, current_brief: None },
                Member { name: "narrator".into(), role: Role::Narrator, state: MemberState::Sleeping, cursor_seq: 0, current_brief: None },
            ];
            (briefs, roster)
        }
    };
    debug_assert!(briefs.iter().all(|b| b.role.may_write_files()));
    SwarmPlan { goal, size, director, briefs, roster }
}

/// Validate a plan and seed its single public board. Fails closed on overlap.
pub fn plan_to_state(plan: SwarmPlan) -> Result<SwarmState, SwarmError> {
    validate_disjoint(&plan.briefs)?;
    let mut state = SwarmState {
        plan,
        log: Vec::new(),
        next_seq: 1,
        tick: 0,
        dissolved: false,
        dissolution: None,
        team_run_id: None,
        team_last_seq: 0,
        activity: Vec::new(),
        id: None,
        project_id: None,
        chat_id: None,
        saved_at_ms: 0,
        awaiting_user: false,
        clarifying_questions: Vec::new(),
        clarify_answers: None,
    };
    let goal = state.plan.goal.clone();
    let director = state.plan.director.clone();
    append_post(&mut state, "human", PostKind::Goal, &format!("@{director} Goal: {goal}"), None);
    let cards: Vec<(String, String, String, Vec<String>, Vec<String>, String)> = state
        .plan
        .briefs
        .iter()
        .map(|b| (b.id.clone(), b.owner.clone(), b.title.clone(), b.owns.clone(), b.must_not_touch.clone(), b.done_criteria.clone()))
        .collect();
    for (id, owner, title, owns, blocked, done) in cards {
        let owns_s = if owns.is_empty() { "none".into() } else { owns.join(", ") };
        let blocked_s = if blocked.is_empty() { "none".into() } else { blocked.join(", ") };
        let text = format!("@{owner} Brief {id}: {title} | owns: {owns_s} | must not touch: {blocked_s} | done when: {done}");
        append_post(&mut state, &director, PostKind::Brief, &text, Some(id));
    }
    // Seed posts are considered already consumed so they do not wake everyone forever.
    let seed = state.log.last().map(|p| p.seq).unwrap_or(0);
    for m in &mut state.plan.roster {
        m.cursor_seq = seed;
    }
    Ok(state)
}

/// Convenience: every message to a worker is a public post with an @mention.
pub fn post_to_worker(state: &mut SwarmState, from: &str, to: &str, text: &str) -> PublicPost {
    append_post(state, from, PostKind::Post, &format!("@{to} {text}"), None)
}

fn do_bounce(state: &mut SwarmState, id: &str, reason: &str) -> Result<PublicPost, SwarmError> {
    let (owner, verifier, count) = {
        let b = brief(&state.plan, id).ok_or_else(|| SwarmError::UnknownBrief(id.to_string()))?;
        (b.owner.clone(), b.verifier.clone(), b.bounce_count)
    };
    if count >= MAX_BOUNCES {
        let director = state.plan.director.clone();
        let text = format!("@{owner} @{director} [escalate] Card {id} hit the bounce limit. Director must reassign or narrow it. Reason: {reason}");
        if let Some(b) = brief_mut(&mut state.plan, id) {
            b.status = BriefStatus::ChangesRequested;
            b.wake_pending = false;
        }
        return Ok(append_post(state, &verifier, PostKind::Bounce, &text, Some(id.to_string())));
    }
    if let Some(b) = brief_mut(&mut state.plan, id) {
        b.status = BriefStatus::ChangesRequested;
        b.bounce_count += 1;
        b.wake_pending = false;
    }
    let text = format!("@{owner} [bounce] Card {id} needs rework: {reason}");
    Ok(append_post(state, &verifier, PostKind::Bounce, &text, Some(id.to_string())))
}

/// Tester sends a defect back to the authoring worker on the public board.
pub fn bounce_to_author(state: &mut SwarmState, task_id: &str, reason: &str) -> Result<PublicPost, SwarmError> {
    if state.dissolved {
        return Err(SwarmError::RunDissolved);
    }
    let status = brief(&state.plan, task_id)
        .ok_or_else(|| SwarmError::UnknownBrief(task_id.to_string()))?
        .status;
    if status != BriefStatus::AwaitingVerification && status != BriefStatus::ChangesRequested {
        return Err(SwarmError::InvalidTransition(
            task_id.to_string(),
            status,
            BriefStatus::ChangesRequested,
        ));
    }
    do_bounce(state, task_id, reason)
}

/// Apply one typed event to the state machine; every result is a public-board post.
pub fn apply_board_event(state: &mut SwarmState, event: BoardEvent) -> Result<PublicPost, SwarmError> {
    if state.dissolved {
        return Err(SwarmError::RunDissolved);
    }
    match event {
        BoardEvent::Post { author, text } => Ok(append_post(state, &author, PostKind::Post, &text, None)),
        BoardEvent::Claim { task_id, member } => {
            let m = find_member(&state.plan, &member).ok_or_else(|| SwarmError::UnknownMember(member.clone()))?.clone();
            if !m.role.may_write_files() {
                return Err(SwarmError::PrivilegeEscalation(format!(
                    "{} ({}) cannot claim authoring brief {task_id}",
                    m.name,
                    m.role.as_str()
                )));
            }
            let (owner, status, depends_on) = {
                let b = brief(&state.plan, &task_id).ok_or_else(|| SwarmError::UnknownBrief(task_id.clone()))?;
                (b.owner.clone(), b.status, b.depends_on.clone())
            };
            if !owner.eq_ignore_ascii_case(&m.name) {
                return Err(SwarmError::ForbiddenWrite(format!("{} does not own {task_id}", m.name)));
            }
            for dep_id in &depends_on {
                let dep_status = brief(&state.plan, dep_id).map(|d| d.status);
                if dep_status != Some(BriefStatus::Verified) {
                    return Err(SwarmError::ForbiddenWrite(format!(
                        "cannot claim {task_id}: dependency {dep_id} is not yet Verified"
                    )));
                }
            }
            if !matches!(status, BriefStatus::Pending | BriefStatus::ChangesRequested) {
                return Err(SwarmError::InvalidTransition(task_id, status, BriefStatus::InProgress));
            }
            if let Some(b) = brief_mut(&mut state.plan, &task_id) {
                b.status = BriefStatus::InProgress;
                b.wake_pending = false;
            }
            if let Some(mm) = state.plan.roster.iter_mut().find(|x| x.name == m.name) {
                mm.current_brief = Some(task_id.clone());
                mm.state = MemberState::Active;
            }
            let text = format!("@{} [claim] Working on card {task_id}.", m.name);
            let post = append_post(state, "director", PostKind::System, &text, Some(task_id));
            if let Some(mm) = state.plan.roster.iter_mut().find(|x| x.name == m.name) {
                mm.cursor_seq = post.seq;
            }
            Ok(post)
        }
        BoardEvent::RecordProof { task_id, member, checks } => {
            let m = find_member(&state.plan, &member)
                .ok_or_else(|| SwarmError::UnknownMember(member.clone()))?
                .clone();
            let b = brief(&state.plan, &task_id)
                .ok_or_else(|| SwarmError::UnknownBrief(task_id.clone()))?
                .clone();
            let is_owner = b.owner.eq_ignore_ascii_case(&m.name);
            let is_verifier = matches!(m.role, Role::Tester | Role::Verifier | Role::Critic)
                && b.verifier.eq_ignore_ascii_case(&m.name);
            if !is_owner && !is_verifier {
                return Err(SwarmError::PrivilegeEscalation(format!(
                    "{} cannot attach proof to brief {task_id} owned by {}",
                    m.name, b.owner
                )));
            }
            let clean_checks: Vec<String> = checks
                .into_iter()
                .map(|c| c.trim().to_string())
                .filter(|c| !c.is_empty())
                .collect();
            if clean_checks.is_empty() {
                return Err(SwarmError::MissingVerificationProof(task_id));
            }
            if let Some(bm) = brief_mut(&mut state.plan, &task_id) {
                for chk in &clean_checks {
                    if !bm.proof_checks.iter().any(|x| x == chk) {
                        bm.proof_checks.push(chk.clone());
                    }
                }
            }
            let text = format!(
                "@{} [proof] Observed checks for {task_id}: {}",
                b.verifier,
                clean_checks.join(", ")
            );
            Ok(append_post(state, &m.name, PostKind::System, &text, Some(task_id)))
        }
        BoardEvent::SubmitForVerification { task_id, verifier } => {
            let status = brief(&state.plan, &task_id)
                .ok_or_else(|| SwarmError::UnknownBrief(task_id.clone()))?
                .status;
            if !matches!(status, BriefStatus::InProgress | BriefStatus::ChangesRequested) {
                return Err(SwarmError::InvalidTransition(task_id, status, BriefStatus::AwaitingVerification));
            }
            let v_member = find_member(&state.plan, &verifier)
                .ok_or_else(|| SwarmError::UnknownMember(verifier.clone()))?
                .clone();
            if !matches!(v_member.role, Role::Tester | Role::Verifier | Role::Critic) {
                return Err(SwarmError::PrivilegeEscalation(format!(
                    "cannot submit {task_id} to non-verifier role {}",
                    v_member.role.as_str()
                )));
            }
            let owner = brief(&state.plan, &task_id).unwrap().owner.clone();
            if let Some(b) = brief_mut(&mut state.plan, &task_id) {
                b.status = BriefStatus::AwaitingVerification;
                b.wake_pending = false;
            }
            if let Some(mm) = state.plan.roster.iter_mut().find(|x| x.name == owner) {
                mm.current_brief = None;
            }
            let text = format!("@{verifier} [done] Card {task_id} is ready for verification.");
            let post = append_post(state, &owner, PostKind::Post, &text, Some(task_id));
            if let Some(mm) = state.plan.roster.iter_mut().find(|x| x.name == owner) {
                mm.cursor_seq = post.seq;
            }
            Ok(post)
        }
        BoardEvent::Verify { task_id, verifier, passed } => {
            apply_verify_event(state, task_id, verifier, passed, Vec::new())
        }
        BoardEvent::VerifyWithProof { task_id, verifier, passed, proof } => {
            apply_verify_event(state, task_id, verifier, passed, proof)
        }
        BoardEvent::Write { member: who, paths } => {
            let m = find_member(&state.plan, &who).ok_or_else(|| SwarmError::UnknownMember(who.clone()))?.clone();
            if !m.role.may_write_files() {
                return Err(SwarmError::ForbiddenWrite(format!("{} has no file ownership", m.name)));
            }
            let owned: Vec<String> = state
                .plan
                .briefs
                .iter()
                .filter(|b| b.owner.eq_ignore_ascii_case(&m.name))
                .flat_map(|b| b.owns.clone())
                .collect();
            for p in &paths {
                if !owned.iter().any(|o| {
                    let op = norm_path(o);
                    let pp = norm_path(p);
                    pp == op || pp.starts_with(&(op + "/"))
                }) {
                    return Err(SwarmError::ForbiddenWrite(format!("{} may not write {p}", m.name)));
                }
            }
            let text = format!("@{} wrote {} on the public board.", m.name, paths.join(", "));
            Ok(append_post(state, &m.name, PostKind::System, &text, None))
        }
    }
}

fn apply_verify_event(
    state: &mut SwarmState,
    task_id: String,
    verifier: String,
    passed: bool,
    inline_proof: Vec<String>,
) -> Result<PublicPost, SwarmError> {
    let b = brief(&state.plan, &task_id)
        .ok_or_else(|| SwarmError::UnknownBrief(task_id.clone()))?
        .clone();
    if b.status != BriefStatus::AwaitingVerification {
        return Err(SwarmError::InvalidTransition(
            task_id,
            b.status,
            BriefStatus::Verified,
        ));
    }
    let v = find_member(&state.plan, &verifier)
        .ok_or_else(|| SwarmError::UnknownMember(verifier.clone()))?
        .clone();
    if v.name.eq_ignore_ascii_case(&b.owner) {
        return Err(SwarmError::PrivilegeEscalation(format!(
            "{verifier} cannot self-verify its own brief {task_id}"
        )));
    }
    if v.role.may_write_files()
        || !matches!(v.role, Role::Tester | Role::Verifier | Role::Critic)
        || !v.name.eq_ignore_ascii_case(&b.verifier)
    {
        return Err(SwarmError::PrivilegeEscalation(format!(
            "{verifier} ({}) is not the assigned verifier for {task_id}",
            v.role.as_str()
        )));
    }
    if passed {
        let mut collected: Vec<String> = b.proof_checks.clone();
        for p in inline_proof {
            let trimmed = p.trim();
            if !trimmed.is_empty() && !collected.iter().any(|x| x == trimmed) {
                collected.push(trimmed.to_string());
            }
        }
        // Also recognize passing verification activity steps recorded on the board.
        for act in &state.activity {
            for step in &act.steps {
                if step.ok
                    && matches!(
                        step.tool.as_str(),
                        "luau_check"
                            | "spatial_audit"
                            | "playtest"
                            | "sandbox_playtest"
                            | "project_playtest"
                            | "scene_graph_audit"
                            | "mesh_audit"
                            | "studio_capture"
                            | "project_run_lune"
                    )
                    && !collected.iter().any(|x| x == &step.tool)
                {
                    collected.push(step.tool.clone());
                }
            }
        }
        if collected.is_empty() {
            return Err(SwarmError::MissingVerificationProof(task_id));
        }
        if let Some(bm) = brief_mut(&mut state.plan, &task_id) {
            bm.proof_checks = collected.clone();
            bm.status = BriefStatus::Verified;
            bm.wake_pending = false;
        }
        let director = state.plan.director.clone();
        let text = format!(
            "@{director} [done] Verified card {task_id} (proof: {}).",
            collected.join(", ")
        );
        Ok(append_post(state, &verifier, PostKind::Done, &text, Some(task_id)))
    } else {
        do_bounce(state, &task_id, "verifier found defects")
    }
}

/// Deterministic scheduler tick. No wall clock: state.tick advances by one each call.
/// Idle members sleep, @mentions wake them, and Monitor wakes the one blocking member.
pub fn monitor_tick(state: &mut SwarmState) -> Vec<PublicPost> {
    state.tick += 1;
    let names: Vec<String> = state.plan.roster.iter().map(|m| m.name.clone()).collect();
    for name in names {
        let cursor = state.plan.roster.iter().find(|m| m.name == name).map(|m| m.cursor_seq).unwrap_or(0);
        let unread = state.log.iter().any(|p| {
            p.seq > cursor && p.mentions.iter().any(|m| m == &name.to_ascii_lowercase() || m == "all")
        });
        let latest = state.log.last().map(|p| p.seq).unwrap_or(0);
        if let Some(m) = state.plan.roster.iter_mut().find(|x| x.name == name) {
            if unread {
                m.state = MemberState::Active;
                m.cursor_seq = latest;
            } else if m.current_brief.is_none() && m.role.may_write_files() {
                m.state = MemberState::Sleeping;
            }
        }
    }
    let any_working = state.plan.briefs.iter().any(|b| b.status == BriefStatus::InProgress);
    let any_active_worker = state.plan.roster.iter().any(|m| m.role.may_write_files() && m.state == MemberState::Active);
    if any_working || any_active_worker {
        return Vec::new();
    }
    let blocking = {
        let found = state.plan.briefs.iter_mut().find(|b| {
            !b.wake_pending
                && matches!(b.status, BriefStatus::AwaitingVerification | BriefStatus::ChangesRequested)
        });
        found.map(|b| {
            b.wake_pending = true;
            let target = if b.status == BriefStatus::ChangesRequested { b.owner.clone() } else { b.verifier.clone() };
            (b.id.clone(), target)
        })
    };
    if let Some((id, target)) = blocking {
        let text = format!("@{target} Card {id} is waiting on you. Please respond so the swarm can finish.");
        let post = append_post(state, "monitor", PostKind::Wake, &text, Some(id));
        if let Some(m) = state.plan.roster.iter_mut().find(|x| x.name == target) {
            m.state = MemberState::Active;
        }
        vec![post]
    } else {
        Vec::new()
    }
}

/// Clean dissolution only when every card is Verified.
pub fn dissolve_if_complete(state: &mut SwarmState) -> Option<DissolutionSummary> {
    if state.dissolved || state.plan.briefs.is_empty() {
        return None;
    }
    if !state.plan.briefs.iter().all(|b| b.status == BriefStatus::Verified) {
        return None;
    }
    let goal = state.plan.goal.clone();
    let director = state.plan.director.clone();
    let brief_count = state.plan.briefs.len();
    let bounce_total = state.plan.briefs.iter().map(|b| b.bounce_count).sum();
    let post = append_post(state, &director, PostKind::Done, &format!("@{director} [done] Swarm complete: {goal}"), None);
    let summary = DissolutionSummary {
        goal,
        brief_count,
        bounce_total,
        final_seq: post.seq,
        tick: state.tick,
    };
    state.dissolved = true;
    state.dissolution = Some(summary.clone());
    Some(summary)
}

/// Map a Teamwork GET detail payload onto pure, UI-ready activity rows.
/// `now_ms` is supplied by the caller so this module stays clock-free and testable.
pub fn activity_from_teamwork_detail(detail: &serde_json::Value, now_ms: u64) -> Vec<AgentActivity> {
    use serde_json::Value;
    let Some(roster) = detail.get("roster").and_then(Value::as_array) else {
        return Vec::new();
    };
    roster
        .iter()
        .map(|a| {
            let state_raw = a.get("state").and_then(Value::as_str).unwrap_or("waiting");
            let tool = a.get("current_tool").and_then(Value::as_str).unwrap_or("").to_string();
            let killed = a.get("killed").and_then(Value::as_bool).unwrap_or(false);
            let state = if state_raw == "retrying" {
                "retrying"
            } else if state_raw == "stopped" || killed {
                "stopped"
            } else if state_raw == "done" {
                "done"
            } else if !tool.is_empty() {
                "running_tool"
            } else if state_raw == "waiting" {
                "waiting_verifier"
            } else {
                "thinking"
            };
            let started_at_ms = a.get("current_started_ms").and_then(Value::as_u64).unwrap_or(0);
            let active_model_call = a.get("active_model_call").and_then(|v| {
                if v.is_null() || !v.is_object() {
                    return None;
                }
                Some(ActiveModelCall {
                    model_id: v.get("model_id").and_then(Value::as_str).unwrap_or("").to_string(),
                    turn: v.get("turn").and_then(Value::as_u64).unwrap_or(0),
                    streaming: v.get("streaming").and_then(Value::as_bool).unwrap_or(false),
                    in_flight: v.get("in_flight").and_then(Value::as_bool).unwrap_or(false),
                    started_at_ms: v.get("started_at_ms").and_then(Value::as_u64).unwrap_or(0),
                })
            });
            let steps = a
                .get("recent_steps")
                .and_then(Value::as_array)
                .map(|arr| {
                    arr.iter()
                        .map(|s| ActivityStep {
                            at_ms: s.get("at_ms").and_then(Value::as_u64).unwrap_or(0),
                            kind: s.get("kind").and_then(Value::as_str).unwrap_or("").to_string(),
                            tool: s.get("tool").and_then(Value::as_str).unwrap_or("").to_string(),
                            target: s.get("target").and_then(Value::as_str).unwrap_or("").to_string(),
                            summary: s.get("summary").and_then(Value::as_str).unwrap_or("").to_string(),
                            ok: s.get("ok").and_then(Value::as_bool).unwrap_or(true),
                        })
                        .collect()
                })
                .unwrap_or_default();
            let thinking = a
                .get("current_thought")
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(str::to_string);
            let turns = a.get("turns").and_then(Value::as_u64).unwrap_or(0);
            AgentActivity {
                agent_id: a.get("name").and_then(Value::as_str).unwrap_or("worker").to_string(),
                role: a.get("role").and_then(Value::as_str).unwrap_or("").to_string(),
                state: state.to_string(),
                current_tool: tool,
                target_path_or_arg: a.get("current_target").and_then(Value::as_str).unwrap_or("").to_string(),
                last_action_summary: a.get("current_summary").and_then(Value::as_str).unwrap_or("").to_string(),
                started_at_ms,
                elapsed_ms: if started_at_ms == 0 { 0 } else { now_ms.saturating_sub(started_at_ms) },
                active_model_call,
                steps,
                thinking,
                turns,
            }
        })
        .collect()
}

fn map_teamwork_task_status(raw: &str) -> BriefStatus {
    match raw.trim().to_ascii_lowercase().as_str() {
        "done" | "verified" => BriefStatus::Verified,
        "awaiting_verification" | "submitted" => BriefStatus::AwaitingVerification,
        "changes_requested" | "failed" => BriefStatus::ChangesRequested,
        "in_progress" => BriefStatus::InProgress,
        _ => BriefStatus::Pending,
    }
}

/// Sync real Teamwork roster, tasks, reasoning, and completion state onto the public
/// Swarm board so the UI shows actual active agents/cards instead of stale planning stubs.
pub fn sync_swarm_from_teamwork_detail(
    state: &mut SwarmState,
    detail: &serde_json::Value,
    now_ms: u64,
) {
    use serde_json::Value;
    state.activity = activity_from_teamwork_detail(detail, now_ms);

    if let Some(roster) = detail.get("roster").and_then(Value::as_array) {
        if !roster.is_empty() {
            if let Some(coord) = roster.iter().find(|a| {
                a.get("role").and_then(Value::as_str).is_some_and(|r| r.eq_ignore_ascii_case("coordinator"))
            }) {
                if let Some(cname) = coord.get("name").and_then(Value::as_str) {
                    state.plan.director = cname.to_string();
                }
            }
            state.plan.roster = roster
                .iter()
                .map(|a| {
                    let name = a.get("name").and_then(Value::as_str).unwrap_or("worker").to_string();
                    let role = Role::parse(a.get("role").and_then(Value::as_str).unwrap_or(&name));
                    let state_raw = a.get("state").and_then(Value::as_str).unwrap_or("waiting");
                    let tool = a.get("current_tool").and_then(Value::as_str).unwrap_or("");
                    let active_call = a.get("active_model_call").is_some_and(|v| v.is_object());
                    let mstate = if state_raw == "working" || !tool.is_empty() || active_call {
                        MemberState::Active
                    } else {
                        MemberState::Sleeping
                    };
                    Member {
                        name,
                        role,
                        state: mstate,
                        cursor_seq: a.get("cursor_seq").and_then(Value::as_u64).unwrap_or(0),
                        current_brief: a.get("current_task_id").and_then(Value::as_str).map(str::to_string),
                    }
                })
                .collect();
        }
    }

    if let Some(tasks) = detail.get("tasks").and_then(Value::as_array) {
        if !tasks.is_empty() {
            state.plan.briefs = tasks
                .iter()
                .map(|t| {
                    let owner = t.get("owner").and_then(Value::as_str).unwrap_or("worker").to_string();
                    let role = state
                        .plan
                        .roster
                        .iter()
                        .find(|m| m.name.eq_ignore_ascii_case(&owner))
                        .map(|m| m.role)
                        .unwrap_or_else(|| Role::parse(&owner));
                    let mut owns: Vec<String> = t
                        .get("claimed_files")
                        .and_then(Value::as_array)
                        .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                        .unwrap_or_default();
                    if let Some(wf) = t.get("written_files").and_then(Value::as_array) {
                        for p in wf.iter().filter_map(Value::as_str) {
                            if !owns.iter().any(|x| x == p) {
                                owns.push(p.to_string());
                            }
                        }
                    }
                    let verify_report = t.get("verify_report").filter(|v| v.is_object());
                    let rejected = verify_report
                        .and_then(|vr| vr.get("passed").and_then(Value::as_bool))
                        == Some(false);
                    let status = map_teamwork_task_status(
                        t.get("status").and_then(Value::as_str).unwrap_or("pending"),
                    );
                    let done_criteria = verify_report
                        .and_then(|vr| vr.get("notes").and_then(Value::as_str))
                        .map(str::trim)
                        .filter(|s| !s.is_empty())
                        .or_else(|| t.get("result_summary").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()))
                        .or_else(|| t.get("description").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()))
                        .unwrap_or_else(|| t.get("title").and_then(Value::as_str).unwrap_or(""))
                        .to_string();
                    OwnershipBrief {
                        id: t.get("id").and_then(Value::as_str).unwrap_or("t").to_string(),
                        title: t.get("title").and_then(Value::as_str).unwrap_or("Task").to_string(),
                        owner,
                        role,
                        verifier: t.get("verifier").and_then(Value::as_str).unwrap_or("verifier").to_string(),
                        owns,
                        must_not_touch: Vec::new(),
                        done_criteria,
                        status,
                        mention_thread: Vec::new(),
                        bounce_count: u32::from(rejected),
                        written: t
                            .get("written_files")
                            .and_then(Value::as_array)
                            .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                            .unwrap_or_default(),
                        started_ms: t.get("created_at_ms").and_then(Value::as_u64).unwrap_or(0),
                        done_ms: if status == BriefStatus::Verified { t.get("updated_at_ms").and_then(Value::as_u64).unwrap_or(0) } else { 0 },
                        wake_pending: matches!(status, BriefStatus::InProgress | BriefStatus::ChangesRequested),
                        depends_on: t
                            .get("depends_on")
                            .and_then(Value::as_array)
                            .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                            .unwrap_or_default(),
                        phase: t.get("phase").and_then(Value::as_u64).map(|p| p as u8).unwrap_or(1),
                        proof_checks: verify_report
                            .and_then(|vr| vr.get("playtest_passed").and_then(Value::as_bool))
                            .filter(|&ok| ok)
                            .map(|_| vec!["playtest".to_string()])
                            .unwrap_or_default(),
                    }
                })
                .collect();
        }
    }

    if let Some(run_status) = detail
        .get("run")
        .and_then(|r| r.get("status"))
        .and_then(Value::as_str)
    {
        match run_status {
            "completed" | "stopped" | "failed" => {
                state.dissolved = true;
                if state.dissolution.is_none() {
                    let bounce_total: u32 = state.plan.briefs.iter().map(|b| b.bounce_count).sum();
                    state.dissolution = Some(DissolutionSummary {
                        goal: state.plan.goal.clone(),
                        brief_count: state.plan.briefs.len(),
                        bounce_total,
                        final_seq: state.log.last().map(|p| p.seq).unwrap_or(0),
                        tick: state.tick,
                    });
                }
            }
            "running" => {
                state.dissolved = false;
                state.dissolution = None;
            }
            _ => {}
        }
    }
}

fn classify_post_signal(post: &PublicPost) -> (&'static str, &'static str) {
    let text = post.text.trim();
    if text.is_empty() {
        return ("chatter", "empty_post");
    }
    let low = text.to_ascii_lowercase();
    let stripped = low
        .split_whitespace()
        .filter(|w| !w.starts_with('@'))
        .collect::<Vec<_>>()
        .join(" ");
    let is_ack_only = matches!(
        stripped.trim_end_matches(|c: char| !c.is_ascii_alphanumeric()),
        "ok" | "okay" | "ready" | "hello" | "hi" | "hey" | "thanks" | "thank you" | "ack" | "acknowledged" | "got it" | "standing by" | "on it" | "done"
    );
    if is_ack_only {
        return ("chatter", "greeting_or_ack");
    }
    if matches!(
        post.kind,
        PostKind::Brief | PostKind::Bounce | PostKind::Wake | PostKind::Done | PostKind::Goal
    ) {
        return ("signal", "structured_board_event");
    }
    if post.is_done || post.is_bounce {
        return ("signal", "completion_or_bounce");
    }
    let has_artifact_or_tag = [
        ".luau", ".lua", ".json", ".glb", ".obj", ".md", "/", "[done]", "[verify]", "[critic]",
        "[pass]", "[fail]", "passed", "failed", "verified", "rework", "audit",
    ]
    .iter()
    .any(|tok| low.contains(tok));
    if has_artifact_or_tag || post.task_id.is_some() {
        return ("signal", "deliverable_or_verification");
    }
    if !post.mentions.is_empty() && stripped.len() > 16 {
        return ("signal", "directed_coordination");
    }
    if stripped.len() >= 48 {
        return ("signal", "substantive_update");
    }
    ("chatter", "brief_status_chatter")
}

/// Deterministic institutional signal analysis: cross-department file overlaps,
/// completed briefs still missing `critic` verification, and signal-vs-chatter breakdown.
pub fn compute_swarm_signal(state: &SwarmState) -> SwarmSignalSummary {
    use std::collections::{BTreeMap, BTreeSet};

    let mut by_path: BTreeMap<String, (BTreeSet<String>, BTreeSet<String>)> = BTreeMap::new();
    for b in &state.plan.briefs {
        let dept = b.role.as_str().to_string();
        for raw_path in &b.owns {
            let norm = raw_path.trim().replace('\\', "/");
            if norm.is_empty() {
                continue;
            }
            let entry = by_path.entry(norm).or_default();
            entry.0.insert(dept.clone());
            entry.1.insert(b.id.clone());
        }
    }
    let overlaps: Vec<FileOverlapSignal> = by_path
        .into_iter()
        .filter(|(_, (depts, briefs))| depts.len() >= 2 && briefs.len() >= 2)
        .map(|(path, (depts, briefs))| FileOverlapSignal {
            path,
            departments: depts.into_iter().collect(),
            brief_ids: briefs.into_iter().collect(),
        })
        .collect();

    let mut missing_critic = Vec::new();
    for b in &state.plan.briefs {
        if !matches!(b.status, BriefStatus::Verified | BriefStatus::AwaitingVerification) {
            continue;
        }
        let verifier_is_critic = matches!(
            b.verifier.trim().to_ascii_lowercase().as_str(),
            "critic" | "critic_2"
        );
        let has_critic_post = state.log.iter().any(|p| {
            let auth = p.author.trim().to_ascii_lowercase();
            let is_critic_author = auth == "critic" || auth.starts_with("critic");
            let same_task = p.task_id.as_deref() == Some(b.id.as_str())
                || p.text.contains(&b.id);
            let confirms = p.is_done
                || p.text.to_ascii_lowercase().contains("verified")
                || p.text.to_ascii_lowercase().contains("pass");
            is_critic_author && same_task && confirms
        });
        let satisfied = (b.status == BriefStatus::Verified && verifier_is_critic) || has_critic_post;
        if !satisfied {
            let status_str = match b.status {
                BriefStatus::Verified => "verified_without_critic",
                BriefStatus::AwaitingVerification => "awaiting_verification",
                _ => "other",
            };
            missing_critic.push(MissingCriticBrief {
                brief_id: b.id.clone(),
                title: b.title.clone(),
                owner: b.owner.clone(),
                role: b.role.as_str().to_string(),
                verifier: b.verifier.clone(),
                status: status_str.to_string(),
            });
        }
    }

    let mut signal_posts = 0usize;
    let mut chatter_posts = 0usize;
    let mut posts = Vec::with_capacity(state.log.len());
    for p in &state.log {
        let (cls, reason) = classify_post_signal(p);
        if cls == "signal" {
            signal_posts += 1;
        } else {
            chatter_posts += 1;
        }
        posts.push(PostSignalEntry {
            seq: p.seq,
            author: p.author.clone(),
            classification: cls.to_string(),
            reason: reason.to_string(),
        });
    }
    let total_posts = posts.len();
    let signal_ratio_pct = if total_posts == 0 {
        100
    } else {
        ((signal_posts * 100) / total_posts) as u8
    };

    SwarmSignalSummary {
        total_posts,
        signal_posts,
        chatter_posts,
        signal_ratio_pct,
        overlap_count: overlaps.len(),
        overlaps,
        missing_critic_count: missing_critic.len(),
        missing_critic,
        posts,
    }
}

/// Single public board snapshot for REST responses and SSE payloads.
pub fn board_snapshot(state: &SwarmState) -> BoardSnapshot {
    let signal = compute_swarm_signal(state);
    BoardSnapshot {
        goal: state.plan.goal.clone(),
        size: state.plan.size,
        director: state.plan.director.clone(),
        posts: state.log.clone(),
        briefs: state.plan.briefs.clone(),
        roster: state.plan.roster.clone(),
        dissolved: state.dissolved,
        dissolution: state.dissolution.clone(),
        activity: state.activity.clone(),
        team_run_id: state.team_run_id.clone(),
        awaiting_user: state.awaiting_user,
        clarifying_questions: state.clarifying_questions.clone(),
        clarify_answers: state.clarify_answers.clone(),
        signal,
    }
}

// ---------------------------------------------------------------------------
// v1.52.0 — restart-resilient swarm snapshots (one-click resume).
// ---------------------------------------------------------------------------

fn is_safe_swarm_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 64
        && !id.starts_with('.')
        && !id.contains("..")
        && !id.contains('/')
        && !id.contains('\\')
        && id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
}

/// Resolve <project>/.openro/swarm/<id>/run.json, refusing traversal,
/// absolute ids and any id carrying path separators. Fail closed.
pub fn safe_swarm_run_path(project_dir: &Path, id: &str) -> Result<PathBuf, String> {
    let id = id.trim();
    if !is_safe_swarm_id(id) {
        return Err(format!("unsafe swarm run id '{id}'"));
    }
    if Path::new(id).is_absolute() {
        return Err(format!("absolute swarm run id '{id}'"));
    }
    Ok(project_dir.join(SWARM_RUNS_DIR_REL).join(id).join("run.json"))
}

/// Persist a swarm snapshot atomically. The id field is authoritative:
/// a state without one cannot be saved (a nameless run could never be resumed).
pub fn save_swarm_run(project_dir: &Path, state: &SwarmState) -> Result<PathBuf, String> {
    let id = state.id.as_deref().map(str::trim).ok_or("swarm run has no id")?;
    let path = safe_swarm_run_path(project_dir, id)?;
    let parent = path.parent().ok_or("swarm run path has no parent")?;
    std::fs::create_dir_all(parent).map_err(|e| format!("create {}: {e}", parent.display()))?;
    let mut stored = state.clone();
    stored.id = Some(id.to_string());
    if stored.project_id.is_none() {
        stored.project_id = project_dir
            .file_name()
            .map(|n| n.to_string_lossy().into_owned());
    }
    let tmp = path.with_extension("openro-tmp");
    let text = serde_json::to_string_pretty(&stored).map_err(|e| format!("encode swarm run: {e}"))?;
    std::fs::write(&tmp, text).map_err(|e| format!("write {}: {e}", tmp.display()))?;
    std::fs::rename(&tmp, &path).map_err(|e| format!("rename {}: {e}", path.display()))?;
    Ok(path)
}

/// Load a persisted snapshot. v1.51.0 snapshots lack id/project_id/saved_at_ms;
/// serde(default) fills them and the path supplies the missing id.
pub fn load_swarm_run(project_dir: &Path, id: &str) -> Result<SwarmState, String> {
    let path = safe_swarm_run_path(project_dir, id)?;
    let text = std::fs::read_to_string(&path).map_err(|e| format!("read {}: {e}", path.display()))?;
    let mut state: SwarmState =
        serde_json::from_str(&text).map_err(|e| format!("parse {}: {e}", path.display()))?;
    match state.id.as_deref() {
        None | Some("") => state.id = Some(id.trim().to_string()),
        Some(found) if found == id.trim() => {}
        Some(found) => return Err(format!("swarm run id mismatch: file says '{found}', asked for '{id}'")),
    }
    if state.project_id.is_none() {
        state.project_id = project_dir
            .file_name()
            .map(|n| n.to_string_lossy().into_owned());
    }
    Ok(state)
}

/// Read every saved run into a clean one-click resume listing. A malformed or
/// dissolved snapshot is skipped: the UI must never offer a dead resume button.
pub fn list_saved_swarm_runs(project_dir: &Path) -> Vec<serde_json::Value> {
    let root = project_dir.join(SWARM_RUNS_DIR_REL);
    let mut entries = match std::fs::read_dir(&root) {
        Ok(e) => e.filter_map(Result::ok).collect::<Vec<_>>(),
        Err(_) => return Vec::new(),
    };
    entries.sort_by_key(|e| e.file_name());
    let mut out = Vec::new();
    for entry in entries {
        if !entry.path().is_dir() {
            continue;
        }
        let id = entry.file_name().to_string_lossy().into_owned();
        let Ok(state) = load_swarm_run(project_dir, &id) else { continue };
        if state.dissolved || state.id.as_deref() != Some(id.as_str()) {
            continue;
        }
        out.push(serde_json::json!({
            "id": id,
            "goal": state.plan.goal.clone(),
            "savedAtMs": state.saved_at_ms,
            "teamRunId": state.team_run_id.clone(),
            "resumable": true,
            "openBoard": format!("/?tab=swarm&id={id}"),
            "board": board_snapshot(&state),
        }));
    }
    out
}

/// Stamp a restored snapshot with the caller-supplied time and return the
/// wire shape shared by the resume route. No wall clock lives in this module.
pub fn mark_swarm_resumed(state: &mut SwarmState, now_ms: u64) -> serde_json::Value {
    if state.id.as_deref().unwrap_or("").is_empty() {
        state.id = Some(format!("sw-restored-{now_ms}"));
    }
    state.saved_at_ms = now_ms;
    let id = state.id.clone().unwrap_or_default();
    serde_json::json!({
        "ok": true,
        "resumed": true,
        "id": id,
        "savedAtMs": now_ms,
        "teamRunId": state.team_run_id.clone(),
        "openBoard": format!("/?tab=swarm&id={id}"),
    })
}

#[cfg(test)]
mod v151_activity_tests {
    #[test]
    fn harmful_asks_never_start_a_team() {
        assert!(super::looks_harmful("make a game that steals other players' passwords"));
        assert!(super::looks_harmful("build a free robux generator"));
        assert!(!super::looks_harmful("make a lava obby where you steal brainrots"));
    }
    #[test]
    fn game_title_is_read_from_plain_words() {
        assert_eq!(game_title_from_prompt("a game like X. Call it Crush a Rock for Anime.").as_deref(), Some("Crush a Rock for Anime"));
        assert_eq!(game_title_from_prompt("make a game called \"Lava Dash\" please").as_deref(), Some("Lava Dash"));
        assert_eq!(game_title_from_prompt("make an obby"), None);
    }

    use super::*;
    use serde_json::json;

    fn detail() -> serde_json::Value {
        json!({
            "roster": [{
                "name": "coder-1",
                "role": "Coder",
                "state": "working",
                "killed": false,
                "current_tool": "write_file",
                "current_target": "src/client/UiKit.luau",
                "current_summary": "Applying UiKit signature moves",
                "current_started_ms": 900,
                "active_model_call": {
                    "model_id": "hy4-flash-free", "turn": 7,
                    "streaming": true, "in_flight": true, "started_at_ms": 950
                },
                "recent_steps": [
                    {"at_ms": 800, "kind": "tool_call", "tool": "run_gate", "target": "scripts/gate.sh", "summary": "Running gate", "ok": true},
                    {"at_ms": 850, "kind": "tool_result", "tool": "run_gate", "target": "scripts/gate.sh", "summary": "gate exit 0", "ok": true}
                ]
            }]
        })
    }

    #[test]
    fn activity_mapping_exposes_tool_target_state_and_live_model() {
        let rows = activity_from_teamwork_detail(&detail(), 1000);
        assert_eq!(rows.len(), 1);
        let a = &rows[0];
        assert_eq!(a.agent_id, "coder-1");
        assert_eq!(a.role, "Coder");
        assert_eq!(a.state, "running_tool");
        assert_eq!(a.current_tool, "write_file");
        assert_eq!(a.target_path_or_arg, "src/client/UiKit.luau");
        assert_eq!(a.last_action_summary, "Applying UiKit signature moves");
        assert_eq!(a.elapsed_ms, 100);
        let m = a.active_model_call.as_ref().expect("live model call");
        assert_eq!(m.model_id, "hy4-flash-free");
        assert_eq!(m.turn, 7);
        assert!(m.streaming && m.in_flight);
        assert_eq!(a.steps.len(), 2);
        assert_eq!(a.steps[0].tool, "run_gate");
    }

    #[test]
    fn planted_bug_wrong_field_name_yields_idle_not_live() {
        // If a builder renames the current_tool field, the UI must fall back to idle, never a fake tool.
        let mut d = detail();
        d["roster"][0].as_object_mut().unwrap().remove("current_tool");
        d["roster"][0]["tool"] = json!("write_file");
        let rows = activity_from_teamwork_detail(&d, 1000);
        assert_eq!(rows[0].current_tool, "");
        assert_eq!(rows[0].state, "thinking");
    }

    #[test]
    fn retrying_and_stopped_states_are_preserved() {
        let mut d = detail();
        d["roster"][0]["state"] = json!("retrying");
        assert_eq!(activity_from_teamwork_detail(&d, 1000)[0].state, "retrying");
        d["roster"][0]["state"] = json!("working");
        d["roster"][0]["killed"] = json!(true);
        assert_eq!(activity_from_teamwork_detail(&d, 1000)[0].state, "stopped");
    }

    #[test]
    fn board_snapshot_carries_activity() {
        let mut state = plan_to_state(plan_from_chat("build a small fix")).unwrap();
        state.team_run_id = Some("team-123".into());
        state.activity = activity_from_teamwork_detail(&detail(), 1000);
        let snap = board_snapshot(&state);
        assert_eq!(snap.activity.len(), 1);
        assert_eq!(snap.activity[0].current_tool, "write_file");
        assert_eq!(snap.team_run_id.as_deref(), Some("team-123"));
    }

    #[test]
    fn sync_swarm_from_teamwork_detail_replaces_stubs_with_real_roster_tasks_and_thinking() {
        let mut state = plan_to_state(plan_from_chat("build an anime dojo")).unwrap();
        state.team_run_id = Some("team-real-1".into());
        let detail = json!({
            "run": { "id": "team-real-1", "status": "running" },
            "roster": [
                {
                    "name": "coordinator", "role": "coordinator", "state": "waiting",
                    "killed": false, "cursor_seq": 2, "turns": 3, "current_task_id": null,
                    "current_tool": "", "current_target": "", "current_summary": "",
                    "current_thought": "Waiting on world and ui tasks", "current_started_ms": 0,
                    "active_model_call": null, "recent_steps": []
                },
                {
                    "name": "world", "role": "world", "state": "working",
                    "killed": false, "cursor_seq": 5, "turns": 14, "current_task_id": "t2",
                    "current_tool": "project_edit_file", "current_target": "src/server/World.luau",
                    "current_summary": "Editing World.luau",
                    "current_thought": "Adding dusk skybox and sculpted torii pillars",
                    "current_started_ms": 950,
                    "active_model_call": null, "recent_steps": []
                }
            ],
            "tasks": [
                {
                    "id": "t1", "title": "Combat loop", "owner": "systems", "verifier": "verifier",
                    "status": "done", "claimed_files": ["src/server/Combat.luau"],
                    "written_files": ["src/server/Combat.luau"], "result_summary": "Verified 0 errors"
                },
                {
                    "id": "t2", "title": "Cyber dojo skyline", "owner": "world", "verifier": "verifier",
                    "status": "in_progress", "claimed_files": ["src/server/World.luau"],
                    "written_files": [], "description": "Build dusk arena"
                }
            ]
        });
        sync_swarm_from_teamwork_detail(&mut state, &detail, 1000);
        assert_eq!(state.plan.director, "coordinator");
        assert_eq!(state.plan.roster.len(), 2);
        assert_eq!(state.plan.roster[1].role, Role::World);
        assert_eq!(state.plan.roster[1].state, MemberState::Active);
        assert_eq!(state.plan.briefs.len(), 2);
        assert_eq!(state.plan.briefs[0].status, BriefStatus::Verified);
        assert_eq!(state.plan.briefs[1].status, BriefStatus::InProgress);
        assert_eq!(state.activity[1].thinking.as_deref(), Some("Adding dusk skybox and sculpted torii pillars"));
        assert_eq!(state.activity[1].turns, 14);
        assert!(!state.dissolved);

        let mut completed = detail.clone();
        completed["run"]["status"] = json!("completed");
        sync_swarm_from_teamwork_detail(&mut state, &completed, 1100);
        assert!(state.dissolved);
        assert!(state.dissolution.is_some());
    }

    #[test]
    fn simulator_prompt_and_clarify_questions_tailored() {
        assert!(is_simulator_prompt("Build a trending anime pet simulator with egg hatching and rebirth zones"));
        assert!(is_simulator_prompt("Create an RNG aura gacha clicker with auto-farm"));
        assert!(is_simulator_prompt("a game like Throw a Devil Fruit for Anime but with a rock crusher"));
        assert!(!is_simulator_prompt("Make a sky island katana arena game where you fight rivals with dash slashes and collect crystal bounties"));

        let sim_qs = build_clarifying_questions("Make a trending anime pet simulator with egg hatching");
        assert_eq!(sim_qs.len(), 4);
        let ids: Vec<&str> = sim_qs.iter().map(|q| q.id.as_str()).collect();
        assert_eq!(ids, vec!["theme_art", "core_loop", "companion_depth", "progression"]);
        assert!(sim_qs[1].options.iter().any(|o| o.id == "breakables_autofarm"));
        assert!(sim_qs[1].options.iter().any(|o| o.id == "wave_defense_sanctuary"));
        assert!(sim_qs[2].options.iter().any(|o| o.id == "pets_and_fusing"));
    }

    #[test]
    fn chat_stays_with_coordinator_unless_real_build() {
        for t in ["hi", "hello there!", "what can you do?", "how do I add a shop?", "fix the typo in README", "thanks, that works"] {
            assert!(!needs_swarm(t), "{t}");
        }
        for t in ["Build a stylized tower defense game with hero summons and traits", "make an anime egg simulator with shops and pets", "build a game"] {
            assert!(needs_swarm(t), "{t}");
        }
    }

    #[test]
    fn wave_defense_intake_and_studio_phased_briefs() {
        let prompt = "Build a stylized tower defense game with hero summons and traits";
        assert!(is_tower_defense_prompt(prompt));
        assert_eq!(classify_size(prompt), TaskSize::FullStudio);
        let qs = build_clarifying_questions(prompt);
        assert_eq!(qs.len(), 4);
        assert_eq!(qs[1].id, "core_loop");
        assert_eq!(qs[1].options[0].id, "wave_defense_sanctuary");

        let plan = plan_from_chat(prompt);
        assert_eq!(plan.briefs.len(), 7);
        assert_eq!(plan.briefs[0].role, Role::Architect);
        assert_eq!(plan.briefs[0].phase, 2);
        assert!(plan.briefs[0].done_criteria.contains("terrain_sculpt"));
        assert!(plan.briefs[0].done_criteria.contains("scene_graph_plan"));
        assert!(plan.briefs[1].done_criteria.contains("CreateHumanoidModelFromDescription"));
        assert!(plan.briefs[2].done_criteria.contains("Shared/UiKit.luau"));
        assert!(plan.briefs[4].done_criteria.contains("60s guided floor-beam onboarding"));
        assert!(plan.briefs[6].done_criteria.contains("ProcessReceipt"));

        let mut st = plan_to_state(plan).expect("valid phased plan");
        let early = apply_board_event(&mut st, BoardEvent::Claim { task_id: "t2".into(), member: "sculptor".into() });
        assert!(early.is_err(), "Phase 3 t2 must be blocked until Phase 2 t1 is Verified");

        apply_board_event(&mut st, BoardEvent::Claim { task_id: "t1".into(), member: "architect".into() }).unwrap();
        apply_board_event(&mut st, BoardEvent::SubmitForVerification { task_id: "t1".into(), verifier: "critic".into() }).unwrap();
        // Claim-Requires-Proof: Verify without proof must fail closed!
        assert!(matches!(
            apply_board_event(&mut st, BoardEvent::Verify { task_id: "t1".into(), verifier: "critic".into(), passed: true }),
            Err(SwarmError::MissingVerificationProof(_))
        ));
        // Privilege escalation: author cannot self-verify or claim verifier role!
        assert!(matches!(
            apply_board_event(&mut st, BoardEvent::VerifyWithProof { task_id: "t1".into(), verifier: "architect".into(), passed: true, proof: vec!["luau_check".into()] }),
            Err(SwarmError::PrivilegeEscalation(_))
        ));
        apply_board_event(&mut st, BoardEvent::VerifyWithProof { task_id: "t1".into(), verifier: "critic".into(), passed: true, proof: vec!["scene_graph_audit".into()] }).unwrap();
        apply_board_event(&mut st, BoardEvent::Claim { task_id: "t2".into(), member: "sculptor".into() }).expect("t2 should unlock once t1 is Verified");
    }

    #[test]
    fn compute_swarm_signal_detects_overlaps_missing_critic_and_chatter() {
        let mut st = plan_to_state(plan_from_chat(
            "Build a full game with combat systems, UI design, an in-game store and a marketing launch",
        ))
        .unwrap();
        // Inject a cross-department overlap between brief 0 (architect) and brief 1 (sculptor)
        st.plan.briefs[0].owns.push("src/shared/Constants.luau".into());
        st.plan.briefs[1].owns.push("src/shared/Constants.luau".into());
        // Mark brief 0 verified by non-critic verifier ("verifier") with no critic post
        st.plan.briefs[0].status = BriefStatus::Verified;
        st.plan.briefs[0].verifier = "verifier".into();
        // Add signal and chatter posts
        apply_board_event(&mut st, BoardEvent::Post { author: "architect".into(), text: "ok".into() }).unwrap();
        apply_board_event(&mut st, BoardEvent::Post { author: "sculptor".into(), text: "@coordinator [done] Built src/shared/Constants.luau and verified".into() }).unwrap();

        let sig = compute_swarm_signal(&st);
        assert_eq!(sig.overlap_count, 1);
        assert_eq!(sig.overlaps[0].path, "src/shared/Constants.luau");
        assert!(sig.overlaps[0].departments.len() >= 2);
        assert_eq!(sig.missing_critic_count, 1);
        assert_eq!(sig.missing_critic[0].brief_id, st.plan.briefs[0].id);
        assert!(sig.chatter_posts >= 1);
        assert!(sig.signal_posts >= 1);

        let snap = board_snapshot(&st);
        assert_eq!(snap.signal.overlap_count, 1);
        assert_eq!(snap.signal.missing_critic_count, 1);
    }

    #[test]
    fn pure_2d_plan_emits_zero_3d_terrain_or_r15_tasks() {
        let plan = plan_from_chat_for_mode(
            "Build an anime pixel-art card collection and tower battle game with summon banners",
            true,
        );
        assert_eq!(plan.size, TaskSize::FullStudio);
        for brief in &plan.briefs {
            let text = format!("{} {}", brief.title, brief.done_criteria);
            assert!(
                !text.contains("terrain_sculpt")
                    && !text.contains("R15AvatarKit")
                    && !text.contains("world_kit_generate")
                    && !text.contains("scene_graph_plan"),
                "pure_2d brief '{}' must not schedule 3D tasks: {text}",
                brief.id
            );
        }
        assert!(plan.roster.iter().all(|m| !matches!(m.role, Role::Architect | Role::Sculptor)));
    }
}

