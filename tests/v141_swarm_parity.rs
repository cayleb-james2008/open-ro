//! OpenRO v1.41.0 Antigravity /swarm parity invariants.

use openro_rs::swarm_default::{classify_size, plan_from_chat, plan_to_state, Role, TaskSize};

#[test]
fn full_studio_includes_the_narrator_overview_role() {
    let plan = plan_from_chat(
        "build a full steal game with systems, UI, monetization and store marketing",
    );
    assert_eq!(classify_size(&plan.goal), TaskSize::FullStudio);
    let narrator = plan
        .roster
        .iter()
        .find(|m| m.role == Role::Narrator)
        .expect("full studio needs a narrator");
    assert_eq!(narrator.name, "narrator");
    assert!(!narrator.role.may_write_files(), "narrator must not edit files");
    let monitor = plan.roster.iter().find(|m| m.role == Role::Monitor).unwrap();
    assert!(!monitor.role.may_write_files(), "monitor must not edit files");
}

#[test]
fn role_wire_names_match_the_antigravity_board_vocabulary() {
    let pairs = [
        (Role::Director, "director"),
        (Role::Worker, "worker"),
        (Role::Builder, "builder"),
        (Role::Coder, "coder"),
        (Role::Designer, "designer"),
        (Role::Tester, "tester"),
        (Role::Tycoon, "tycoon"),
        (Role::Growth, "growth"),
        (Role::Monitor, "monitor"),
        (Role::Narrator, "narrator"),
    ];
    for (role, name) in pairs {
        assert_eq!(role.as_str(), name);
    }
}

#[test]
fn plan_seed_still_fails_closed_with_real_agent_binding_fields() {
    let mut state = plan_to_state(plan_from_chat("fix the spawn point")).expect("valid plan");
    assert_eq!(state.team_run_id, None, "no real run exists before binding");
    assert_eq!(state.team_last_seq, 0);
    state.team_run_id = Some("team-parity-test".into());
    state.team_last_seq = 7;
    let snapshot = openro_rs::swarm_default::board_snapshot(&state);
    // The public snapshot stays stable: real-run bookkeeping is server-side only.
    let value = serde_json::to_value(snapshot).unwrap();
    let mut keys: Vec<String> = value.as_object().unwrap().keys().cloned().collect();
    keys.sort();
    assert_eq!(
        keys,
        vec![
            "activity",
            "briefs",
            "director",
            "dissolution",
            "dissolved",
            "goal",
            "posts",
            "roster",
            "signal",
            "size",
            "team_run_id"
        ]
    );
}
