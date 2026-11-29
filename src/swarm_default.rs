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

/// Maximum defect bounces before a card is escalated to the Director.
pub const MAX_BOUNCES: u32 = 3;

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
    Worker,
    Builder,
    Coder,
    Designer,
    Tester,
    Tycoon,
    Growth,
    Monitor,
    Narrator,
}

impl Role {
    /// Only authoring roles may write files. Director, Tester, Monitor and Narrator never do.
    pub fn may_write_files(self) -> bool {
        matches!(
            self,
            Role::Worker | Role::Builder | Role::Coder | Role::Designer | Role::Tycoon | Role::Growth
        )
    }

    /// Stable wire name for the public roster and for binding real Teamwork workers.
    pub fn as_str(self) -> &'static str {
        match self {
            Role::Director => "director",
            Role::Worker => "worker",
            Role::Builder => "builder",
            Role::Coder => "coder",
            Role::Designer => "designer",
            Role::Tester => "tester",
            Role::Tycoon => "tycoon",
            Role::Growth => "growth",
            Role::Monitor => "monitor",
            Role::Narrator => "narrator",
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
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum BoardEvent {
    Post { author: String, text: String },
    Claim { task_id: String, member: String },
    SubmitForVerification { task_id: String, verifier: String },
    Verify { task_id: String, verifier: String, passed: bool },
    Write { member: String, paths: Vec<String> },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub enum SwarmError {
    OverlappingOwnership(String, String, String),
    SelfConflict(String),
    UnknownBrief(String),
    UnknownMember(String),
    ForbiddenWrite(String),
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
    let monetization = category_hits(task, &["monetiz", "store", "shop", "iap", "ads", "revenue", "price", "pack", "currency", "coin"]);
    let marketing = category_hits(task, &["growth", "market", "social", "seo", "launch", "acquisition", "discord"]);
    let design = category_hits(task, &["design", "ui", "art", "sprite", "icon", "theme", "layout", "color"]);
    let systems = category_hits(task, &["system", "script", "luau", "backend", "server", "api", "database", "save", "combat", "inventory"]);
    let broad = category_hits(task, &["full game", "entire game", "whole game", "from scratch", "build a game", "build me a", "complete game", "platform", "multi"]);
    let domains = [monetization, marketing, design, systems].iter().filter(|b| **b).count();
    if broad || domains >= 2 {
        TaskSize::FullStudio
    } else {
        TaskSize::SmallScopedFix
    }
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

/// Decompose any chat task into a Director-owned public plan with disjoint briefs.
pub fn plan_from_chat(task: &str) -> SwarmPlan {
    let goal = task.trim().to_string();
    let size = classify_size(&goal);
    let director = "director".to_string();
    let (briefs, roster) = match size {
        TaskSize::SmallScopedFix => {
            let owns = {
                let p = extract_paths(&goal);
                if p.is_empty() { vec![slug(&goal)] } else { p }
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
        TaskSize::FullStudio => {
            let mut briefs = vec![
                new_brief("t1", "Systems and server code", "builder", Role::Builder, "tester", vec!["src/server/".into(), "src/shared/".into()], "Systems build and project checks pass; Tester verified with a confined playtest.".to_string()),
                new_brief("t2", "Client scripts and gameplay", "coder", Role::Coder, "tester_2", vec!["src/client/".into()], "Client scripts run with 0 console errors and Tester signed off.".to_string()),
                new_brief("t3", "UI and art", "designer", Role::Designer, "tester", vec!["art/ui/".into(), "src/ui/".into()], "UI craft audit passes and visual diff is on the board.".to_string()),
                new_brief("t4", "Monetization", "tycoon", Role::Tycoon, "tester_2", vec!["src/monetization/".into()], "Economy and offer checks pass with no live spend.".to_string()),
                new_brief("t5", "Store and marketing", "growth", Role::Growth, "tester", vec!["docs/store/".into(), "docs/marketing/".into()], "Store copy and launch notes pass the taste audit.".to_string()),
                new_brief("t6", "Integration and scaffolding", "builder", Role::Builder, "tester_2", vec!["src/integration/".into()], "All other cards merge cleanly and full gate passes.".to_string()),
            ];
            fill_must_not_touch(&mut briefs);
            let roster = vec![
                Member { name: director.clone(), role: Role::Director, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "builder".into(), role: Role::Builder, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "coder".into(), role: Role::Coder, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "designer".into(), role: Role::Designer, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "tycoon".into(), role: Role::Tycoon, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "growth".into(), role: Role::Growth, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "tester".into(), role: Role::Tester, state: MemberState::Active, cursor_seq: 0, current_brief: None },
                Member { name: "tester_2".into(), role: Role::Tester, state: MemberState::Active, cursor_seq: 0, current_brief: None },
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
                return Err(SwarmError::ForbiddenWrite(format!("{} cannot claim work", m.name)));
            }
            let (owner, status) = {
                let b = brief(&state.plan, &task_id).ok_or_else(|| SwarmError::UnknownBrief(task_id.clone()))?;
                (b.owner.clone(), b.status)
            };
            if !owner.eq_ignore_ascii_case(&m.name) {
                return Err(SwarmError::ForbiddenWrite(format!("{} does not own {task_id}", m.name)));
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
        BoardEvent::SubmitForVerification { task_id, verifier } => {
            let status = brief(&state.plan, &task_id)
                .ok_or_else(|| SwarmError::UnknownBrief(task_id.clone()))?
                .status;
            if !matches!(status, BriefStatus::InProgress | BriefStatus::ChangesRequested) {
                return Err(SwarmError::InvalidTransition(task_id, status, BriefStatus::AwaitingVerification));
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
            let b = brief(&state.plan, &task_id).ok_or_else(|| SwarmError::UnknownBrief(task_id.clone()))?;
            let (expected, status) = (b.verifier.clone(), b.status);
            if status != BriefStatus::AwaitingVerification {
                return Err(SwarmError::InvalidTransition(task_id, status, BriefStatus::Verified));
            }
            let v = find_member(&state.plan, &verifier).ok_or_else(|| SwarmError::UnknownMember(verifier.clone()))?.clone();
            if v.role != Role::Tester || !v.name.eq_ignore_ascii_case(&expected) {
                return Err(SwarmError::ForbiddenWrite(format!("{verifier} is not the assigned Tester for {task_id}")));
            }
            if passed {
                if let Some(b) = brief_mut(&mut state.plan, &task_id) {
                    b.status = BriefStatus::Verified;
                    b.wake_pending = false;
                }
                let director = state.plan.director.clone();
                let text = format!("@{director} [done] Verified card {task_id}.");
                Ok(append_post(state, &verifier, PostKind::Done, &text, Some(task_id)))
            } else {
                do_bounce(state, &task_id, "verifier found defects")
            }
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

/// Single public board snapshot for REST responses and SSE payloads.
pub fn board_snapshot(state: &SwarmState) -> BoardSnapshot {
    BoardSnapshot {
        goal: state.plan.goal.clone(),
        size: state.plan.size,
        director: state.plan.director.clone(),
        posts: state.log.clone(),
        briefs: state.plan.briefs.clone(),
        roster: state.plan.roster.clone(),
        dissolved: state.dissolved,
        dissolution: state.dissolution.clone(),
    }
}
