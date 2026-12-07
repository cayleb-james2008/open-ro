//! The scout, ship, measure loop: what it refuses, what it learns, what it gates.

use openro_rs::launch_loop::{ads_gate, brief, decide, push_gate, record_push, tool, Metrics};
use serde_json::{json, Value};
use std::path::PathBuf;

fn dir(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-loop-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

fn call(d: &PathBuf, v: Value) -> Result<Value, String> {
    tool(d, &v)
}

fn scout(d: &PathBuf) -> String {
    let r = call(d, json!({ "action": "scout", "idea": "rock crushing", "twist": "pets crush for you", "refs": ["A", "B", "C"] })).unwrap();
    r["bet"].as_str().unwrap().to_string()
}

#[test]
fn scout_needs_three_different_games() {
    let d = dir("scout");
    let e = call(&d, json!({ "action": "scout", "idea": "rocks", "twist": "pets", "refs": ["A", "A", "B"] })).unwrap_err();
    assert!(e.contains("3 different"), "{e}");
    assert!(!scout(&d).is_empty());
}

#[test]
fn live_needs_a_publish_open_ro_saw() {
    let d = dir("live");
    let b = scout(&d);
    let live = |version: u64| call(&d, json!({ "action": "advance", "bet": b, "stage": "live", "place": "55", "version": version, "playtest": "walked the loop, no errors" }));
    assert!(live(7).unwrap_err().contains("no Published version 7"));
    // A Saved draft is not live.
    record_push(&d, "55", Some(6), false, None);
    assert!(live(6).is_err());
    record_push(&d, "55", Some(7), true, None);
    assert_eq!(live(7).unwrap()["stage"], "live");
}

#[test]
fn verdicts_follow_the_gates() {
    let m = |impressions, clicks, exit, d1| Metrics { impressions, clicks, first_minute_exit_pct: exit, d1_retention_pct: d1 };
    assert_eq!(decide(&m(200, 50, Some(10.0), Some(30.0)), 0).0, "hold");
    assert_eq!(decide(&m(2000, 20, Some(10.0), Some(30.0)), 0).0, "fix");
    assert_eq!(decide(&m(2000, 100, Some(60.0), Some(30.0)), 0).0, "fix");
    assert_eq!(decide(&m(2000, 100, Some(10.0), None), 0).0, "hold");
    assert_eq!(decide(&m(2000, 100, Some(10.0), Some(30.0)), 0).0, "grow");
    assert_eq!(decide(&m(2000, 20, Some(10.0), Some(30.0)), 2).0, "kill");
}

#[test]
fn ads_wait_for_a_grown_bet() {
    let d = dir("ads");
    let b = scout(&d);
    record_push(&d, "55", Some(1), true, None);
    call(&d, json!({ "action": "advance", "bet": b, "stage": "live", "place": "55", "version": 1, "playtest": "passed the playtest", "universe_id": "99" })).unwrap();
    assert!(ads_gate(&d, "99").unwrap_err().contains("live bet"));
    assert!(ads_gate(&d, "12").is_ok(), "a game outside the loop is not touched");
    let r = call(&d, json!({ "action": "measure", "bet": b, "impressions": 5000, "clicks": 300, "first_minute_exit_pct": 12.0, "d1_retention_pct": 25.0 })).unwrap();
    assert_eq!(r["verdict"], "grow");
    assert!(ads_gate(&d, "99").is_ok());
}

#[test]
fn a_lesson_seen_twice_blocks_the_push_until_verified() {
    let d = dir("lesson");
    let b = scout(&d);
    let review = |lesson: &str| call(&d, json!({ "action": "review", "bet": b, "meant": "icons live", "actual": "grey placeholders live", "why": "uploaded before moderation passed", "next": "wait for moderation before publishing", "lesson": lesson })).unwrap();
    assert_eq!(call(&d, json!({ "action": "review", "bet": b, "meant": "same", "actual": "Same" })).unwrap()["review"], "no gap");
    assert_eq!(review("Icons Not Moderated")["hard_check"], false);
    assert!(push_gate(&d, "55").is_ok());
    assert_eq!(review("icons not moderated")["hard_check"], true);
    assert!(brief(&d).contains("HARD CHECK"));
    assert!(push_gate(&d, "55").unwrap_err().contains("icons-not-moderated"));
    assert!(call(&d, json!({ "action": "verify", "lesson": "icons not moderated", "evidence": "x" })).is_err());
    call(&d, json!({ "action": "verify", "lesson": "icons not moderated", "evidence": "polled moderation, all approved" })).unwrap();
    assert!(push_gate(&d, "55").is_ok());
    // Seen a third time: blocked again until re-verified.
    review("icons not moderated");
    assert!(push_gate(&d, "55").is_err());
}

#[test]
fn two_failed_publishes_stop_the_pushing() {
    let d = dir("fails");
    record_push(&d, "55", None, false, Some((0, "timeout")));
    assert!(push_gate(&d, "55").is_ok());
    record_push(&d, "55", None, false, Some((0, "timeout")));
    assert!(push_gate(&d, "55").unwrap_err().contains("tell the owner"));
    assert!(push_gate(&d, "56").is_ok(), "another place is unaffected");
    record_push(&d, "55", Some(3), true, None);
    assert!(push_gate(&d, "55").is_ok(), "a success clears it");
}

#[test]
fn roblox_refusing_the_file_becomes_a_lesson() {
    let d = dir("refused");
    record_push(&d, "55", None, false, Some((400, "bad place file")));
    assert!(brief(&d).contains("publish-refused-400"));
}
