//! v1.41.0 Swarm-by-default: typed state machine, disjoint ownership, public board only.
//! The module source is included by path so these tests compile without editing lib.rs;
//! lead can also add `pub mod swarm_default;` for REST/SSE wiring.

#[path = "../src/swarm_default.rs"]
mod swarm_default;

use serde_json::Value;
use swarm_default::*;

fn small() -> SwarmState {
    plan_to_state(plan_from_chat("fix a typo in src/client/Hud.luau")).unwrap()
}

fn full() -> SwarmState {
    plan_to_state(plan_from_chat(
        "Build a full game with combat systems, UI design, an in-game store and a marketing launch",
    ))
    .unwrap()
}

fn verify_all(state: &mut SwarmState) {
    let ids: Vec<String> = state.plan.briefs.iter().map(|b| b.id.clone()).collect();
    for id in ids {
        let owner = brief(&state.plan, &id).unwrap().owner.clone();
        let verifier = brief(&state.plan, &id).unwrap().verifier.clone();
        let owns = brief(&state.plan, &id).unwrap().owns.clone();
        apply_board_event(state, BoardEvent::Claim { task_id: id.clone(), member: owner.clone() }).unwrap();
        apply_board_event(state, BoardEvent::Write { member: owner.clone(), paths: owns }).unwrap();
        apply_board_event(state, BoardEvent::SubmitForVerification { task_id: id.clone(), verifier: verifier.clone() }).unwrap();
        apply_board_event(state, BoardEvent::VerifyWithProof { task_id: id, verifier, passed: true, proof: vec!["luau_check".into()] }).unwrap();
    }
}

#[test]
fn small_fix_is_director_worker_tester() {
    let state = small();
    assert_eq!(state.plan.size, TaskSize::SmallScopedFix);
    let roles: Vec<Role> = state.plan.roster.iter().map(|m| m.role).collect();
    assert_eq!(roles, vec![Role::Director, Role::Worker, Role::Tester]);
    assert_eq!(state.plan.briefs.len(), 1);
    assert_eq!(state.plan.briefs[0].owner, "worker");
    assert_eq!(state.plan.briefs[0].verifier, "tester");
    assert_eq!(state.plan.director, "director");
}

#[test]
fn full_game_is_full_studio_with_watchdog() {
    let state = full();
    assert_eq!(state.plan.size, TaskSize::FullStudio);
    let roles: Vec<Role> = state.plan.roster.iter().map(|m| m.role).collect();
    for expected in [
        Role::Director,
        Role::Architect,
        Role::Sculptor,
        Role::Artisan,
        Role::Lookdev,
        Role::Engineer,
        Role::Juice,
        Role::Economist,
        Role::Critic,
        Role::Monitor,
    ] {
        assert!(roles.contains(&expected), "missing {expected:?}");
    }
    assert!(roles.iter().filter(|r| **r == Role::Critic).count() >= 2, "critic ~1 per 2-4 workers");
    assert_eq!(state.plan.briefs.len(), 7);
    assert!(state.plan.roster.iter().any(|m| m.name == "monitor" && m.state == MemberState::Sleeping));
}

#[test]
fn full_studio_briefs_are_disjoint() {
    let state = full();
    assert!(validate_disjoint(&state.plan.briefs).is_ok());
    let b = state.plan.briefs.clone();
    for (i, a) in b.iter().enumerate() {
        for other in b.iter().skip(i + 1) {
            for pa in &a.owns {
                for pb in &other.owns {
                    assert_ne!(pa, pb, "{} and {} share {pa}", a.id, other.id);
                }
            }
        }
    }
}

/// Planted-bug/negative test: a broken validator that ignores overlap fails this test.
#[test]
fn overlapping_ownership_is_rejected() {
    let mut briefs = vec![
        new_brief("a", "server", "builder", Role::Builder, "tester", vec!["src/server/".into()], "done".into()),
        new_brief("b", "handler", "coder", Role::Coder, "tester", vec!["src/server/handler.luau".into()], "done".into()),
    ];
    fill_must_not_touch(&mut briefs);
    let err = validate_disjoint(&briefs).unwrap_err();
    assert_eq!(err, SwarmError::OverlappingOwnership("a".into(), "b".into(), "src/server".into()));
    briefs[1].owns = vec!["src/server/".into()];
    assert!(matches!(validate_disjoint(&briefs), Err(SwarmError::OverlappingOwnership(..))));
    let mut contradictory = vec![new_brief("b", "handler", "coder", Role::Coder, "tester", vec!["src/client/".into()], "done".into())];
    contradictory[0].must_not_touch.push("src/client/hud.luau".into());
    assert_eq!(validate_disjoint(&contradictory), Err(SwarmError::SelfConflict("b".into())));
    let mut plan = plan_from_chat("fix src/client/Hud.luau");
    plan.briefs.push(new_brief("x", "extra", "worker", Role::Worker, "tester", vec!["src/client/Hud.luau".into()], "done".into()));
    assert!(matches!(plan_to_state(plan), Err(SwarmError::OverlappingOwnership(..))));
}

#[test]
fn coordinator_and_non_authors_never_write() {
    let mut state = full();
    for who in ["director", "critic", "critic_2", "monitor"] {
        let err = apply_board_event(&mut state, BoardEvent::Write { member: who.into(), paths: vec!["src/server/Main.luau".into()] }).unwrap_err();
        assert!(matches!(err, SwarmError::ForbiddenWrite(_)), "{who} wrote a file");
    }
    assert!(state.plan.briefs.iter().all(|b| b.role.may_write_files() && b.owner != state.plan.director));
    let err = apply_board_event(&mut state, BoardEvent::Write { member: "artisan".into(), paths: vec!["src/server/Main.luau".into()] }).unwrap_err();
    assert!(matches!(err, SwarmError::ForbiddenWrite(_)));
}

#[test]
fn no_private_channel_every_message_is_on_the_public_board() {
    let mut state = small();
    let before = state.log.len();
    let post = post_to_worker(&mut state, "director", "worker", "please narrow the fix to the HUD");
    assert_eq!(state.log.len(), before + 1);
    assert_eq!(post.seq, before as u64 + 1);
    assert!(post.mentions.contains(&"worker".to_string()));
    let snap = board_snapshot(&state);
    assert!(snap.posts.iter().any(|p| p.seq == post.seq && p.text.contains("narrow the fix")));
    assert!(snap.briefs[0].mention_thread.contains(&post.seq));
    let as_json = serde_json::to_value(&snap).unwrap();
    let mut keys: Vec<String> = as_json.as_object().unwrap().keys().cloned().collect();
    keys.sort();
    let mut expected: Vec<String> = ["activity", "briefs", "dissolution", "dissolved", "director", "goal", "posts", "roster", "signal", "size"].iter().map(|s| s.to_string()).collect();
    expected.sort();
    assert_eq!(keys, expected);
}

#[test]
fn verifier_bounce_then_reverify() {
    let mut state = small();
    apply_board_event(&mut state, BoardEvent::Claim { task_id: "t1".into(), member: "worker".into() }).unwrap();
    apply_board_event(&mut state, BoardEvent::SubmitForVerification { task_id: "t1".into(), verifier: "tester".into() }).unwrap();
    assert_eq!(state.plan.briefs[0].status, BriefStatus::AwaitingVerification);
    let bounce = bounce_to_author(&mut state, "t1", "diff touches src/shared by mistake").unwrap();
    assert!(bounce.is_bounce);
    assert_eq!(bounce.author, "tester");
    assert!(bounce.mentions.contains(&"worker".to_string()));
    assert_eq!(state.plan.briefs[0].status, BriefStatus::ChangesRequested);
    assert_eq!(state.plan.briefs[0].bounce_count, 1);
    apply_board_event(&mut state, BoardEvent::Claim { task_id: "t1".into(), member: "worker".into() }).unwrap();
    apply_board_event(&mut state, BoardEvent::SubmitForVerification { task_id: "t1".into(), verifier: "tester".into() }).unwrap();
    apply_board_event(&mut state, BoardEvent::VerifyWithProof { task_id: "t1".into(), verifier: "tester".into(), passed: true, proof: vec!["playtest".into()] }).unwrap();
    assert_eq!(state.plan.briefs[0].status, BriefStatus::Verified);
    let kinds: Vec<PostKind> = state.log.iter().map(|p| p.kind).collect();
    assert!(kinds.contains(&PostKind::Bounce));
    assert_eq!(kinds.last().copied(), Some(PostKind::Done));
}

#[test]
fn bounce_limit_escalates_to_director() {
    let mut state = small();
    apply_board_event(&mut state, BoardEvent::Claim { task_id: "t1".into(), member: "worker".into() }).unwrap();
    apply_board_event(&mut state, BoardEvent::SubmitForVerification { task_id: "t1".into(), verifier: "tester".into() }).unwrap();
    for _ in 0..MAX_BOUNCES {
        bounce_to_author(&mut state, "t1", "still broken").unwrap();
        apply_board_event(&mut state, BoardEvent::Claim { task_id: "t1".into(), member: "worker".into() }).unwrap();
        apply_board_event(&mut state, BoardEvent::SubmitForVerification { task_id: "t1".into(), verifier: "tester".into() }).unwrap();
    }
    assert_eq!(state.plan.briefs[0].bounce_count, MAX_BOUNCES);
    let escalated = bounce_to_author(&mut state, "t1", "still broken").unwrap();
    assert!(escalated.is_bounce);
    assert!(escalated.mentions.contains(&"director".to_string()));
    assert!(escalated.text.contains("[escalate]"));
}

#[test]
fn monitor_wakes_stalled_member_once() {
    let mut state = full();
    let id = "t1".to_string();
    apply_board_event(&mut state, BoardEvent::Claim { task_id: id.clone(), member: "architect".into() }).unwrap();
    apply_board_event(&mut state, BoardEvent::SubmitForVerification { task_id: id.clone(), verifier: "critic".into() }).unwrap();
    let wakes = monitor_tick(&mut state);
    assert_eq!(wakes.len(), 1);
    assert_eq!(wakes[0].author, "monitor");
    assert!(wakes[0].mentions.contains(&"critic".to_string()));
    assert_eq!(state.tick, 1);
    assert!(state.plan.roster.iter().any(|m| m.name == "critic" && m.state == MemberState::Active));
    assert!(monitor_tick(&mut state).is_empty());
}

#[test]
fn idle_member_sleeps_then_wakes_on_mention() {
    let mut state = full();
    let m = state.plan.roster.iter_mut().find(|m| m.name == "engineer").unwrap();
    m.state = MemberState::Sleeping;
    assert!(monitor_tick(&mut state).is_empty());
    assert_eq!(state.plan.roster.iter().find(|m| m.name == "engineer").unwrap().state, MemberState::Sleeping);
    post_to_worker(&mut state, "monitor", "engineer", "client card needs a diff update");
    monitor_tick(&mut state);
    assert_eq!(state.plan.roster.iter().find(|m| m.name == "engineer").unwrap().state, MemberState::Active);
}

#[test]
fn clean_dissolution_only_when_all_cards_verified() {
    let mut state = small();
    assert!(dissolve_if_complete(&mut state).is_none());
    assert!(!state.dissolved);
    verify_all(&mut state);
    let summary = dissolve_if_complete(&mut state).expect("all cards verified");
    assert_eq!(summary.brief_count, 1);
    assert_eq!(summary.bounce_total, 0);
    assert_eq!(summary.final_seq, state.next_seq - 1);
    assert!(state.log.last().unwrap().is_done);
    assert!(dissolve_if_complete(&mut state).is_none());
    assert!(matches!(apply_board_event(&mut state, BoardEvent::Post { author: "worker".into(), text: "more work".into() }), Err(SwarmError::RunDissolved)));
    let mut full_state = full();
    verify_all(&mut full_state);
    let s = dissolve_if_complete(&mut full_state).unwrap();
    assert_eq!(s.brief_count, 7);
}

#[test]
fn deterministic_sequence_is_reproducible_without_clock() {
    fn run() -> Value {
        let mut s = full();
        apply_board_event(&mut s, BoardEvent::Claim { task_id: "t1".into(), member: "architect".into() }).unwrap();
        monitor_tick(&mut s);
        bounce_to_author(&mut s, "t1", "recheck").ok();
        monitor_tick(&mut s);
        serde_json::to_value(board_snapshot(&s)).unwrap()
    }
    assert_eq!(run(), run());
}

#[test]
fn board_sequence_is_strictly_monotonic() {
    let mut state = full();
    let start = state.log.len();
    for i in 0..40 {
        apply_board_event(&mut state, BoardEvent::Post { author: "architect".into(), text: format!("update {i}") }).unwrap();
    }
    let seqs: Vec<u64> = state.log.iter().map(|p| p.seq).collect();
    for (i, seq) in seqs.iter().enumerate() {
        assert_eq!(*seq, i as u64 + 1);
    }
    assert_eq!(state.log.len(), start + 40);
    assert_eq!(state.next_seq, state.log.len() as u64 + 1);
}
