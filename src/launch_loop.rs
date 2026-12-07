//! The scout, ship, measure loop for many small game bets, and what each launch teaches.
//!
//! A bet goes scouted -> built -> live -> grown or killed. Going live needs proof Open-Ro
//! recorded itself (a Published place version it uploaded); growing needs the numbers to
//! pass the gates; ad spend for a game in the loop needs them too. After a publish the agent
//! writes a four-line review. A gap becomes a ranked lesson every agent reads before it
//! builds or pushes, and a lesson seen twice is a hard check: the next push is refused until
//! the agent records what it did about it. Two failed publishes in a row stop pushing for an
//! hour so the owner hears about it instead of the agent retrying forever.
//!
//! Everything lives in `<data_dir>/launch-loop.json`. Nothing here goes live or spends money:
//! `project_publish` still needs the owner's `confirm`, and ads still need the owner's click.
//! Numbers it judges (clicks, retention) are passed in by the agent from the analytics tools.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::path::Path;
use std::sync::Mutex;
use std::time::{SystemTime, UNIX_EPOCH};

/// Players must have seen the icon this many times before its click rate means anything.
pub const MIN_IMPRESSIONS: u64 = 1_000;
/// Click rate that earns a bet more work; the same line `liveops` flags as low.
pub const CTR_PASS_PCT: f64 = 2.5;
/// Share of new players leaving right after spawn that `liveops` flags as high.
pub const FIRST_MINUTE_EXIT_MAX_PCT: f64 = 35.0;
// shortcut: a flat day-one line for every genre, tune per genre once launches give real data.
pub const D1_PASS_PCT: f64 = 15.0;
/// A bet that missed the gates this many times is killed, not polished again.
const MAX_FIXES: usize = 2;
const STOP_AFTER_FAILS: u32 = 2;
const STOP_SECS: u64 = 3_600;
const KEEP_BETS: usize = 100;
const KEEP_PUBLISHES: usize = 50;

static LOCK: Mutex<()> = Mutex::new(());

#[derive(Default, Serialize, Deserialize)]
struct Store {
    seq: u64,
    bets: Vec<Bet>,
    lessons: Vec<Lesson>,
    publishes: Vec<Publish>,
    /// place id -> (failures in a row, when the last one happened).
    fails: std::collections::BTreeMap<String, (u32, u64)>,
}

#[derive(Serialize, Deserialize)]
struct Bet {
    id: String,
    idea: String,
    twist: String,
    refs: Vec<String>,
    /// scouted, built, live, grown or killed.
    stage: String,
    place: Option<String>,
    universe: Option<String>,
    verdicts: Vec<String>,
    reviews: Vec<String>,
}

#[derive(Serialize, Deserialize)]
struct Lesson {
    key: String,
    next: String,
    count: u32,
    seen_seq: u64,
    verified_seq: u64,
}

impl Lesson {
    /// Seen twice: a check, not advice.
    fn hard(&self) -> bool {
        self.count >= 2
    }
    fn pending(&self) -> bool {
        self.hard() && self.verified_seq < self.seen_seq
    }
}

#[derive(Serialize, Deserialize)]
struct Publish {
    place: String,
    version: u64,
    live: bool,
}

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn load(dir: &Path) -> Store {
    std::fs::read_to_string(dir.join("launch-loop.json")).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default()
}

fn save(dir: &Path, s: &Store) -> Result<(), String> {
    let path = dir.join("launch-loop.json");
    let tmp = dir.join(".launch-loop.json.tmp");
    let text = serde_json::to_string_pretty(s).map_err(|e| e.to_string())?;
    std::fs::write(&tmp, text).and_then(|_| std::fs::rename(&tmp, &path)).map_err(|e| format!("could not save the launch loop: {e}"))
}

/// Run `f` on the store under one lock and save it when `f` succeeds.
fn edit<T>(dir: &Path, f: impl FnOnce(&mut Store) -> Result<T, String>) -> Result<T, String> {
    let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let mut s = load(dir);
    let out = f(&mut s)?;
    save(dir, &s)?;
    Ok(out)
}

fn text(args: &Value, k: &str, min: usize, max: usize) -> Result<String, String> {
    let v = args[k].as_str().map(str::trim).unwrap_or("");
    let n = v.chars().count();
    if n < min || n > max {
        return Err(format!("{k} needs {min} to {max} characters"));
    }
    Ok(v.to_string())
}

fn slug(s: &str) -> String {
    let words: Vec<String> = s.split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).map(str::to_lowercase).collect();
    words.join("-").chars().take(60).collect()
}

fn bet_mut<'a>(s: &'a mut Store, id: &str) -> Result<&'a mut Bet, String> {
    s.bets.iter_mut().find(|b| b.id == id).ok_or_else(|| format!("no bet '{id}'; call launch_loop status"))
}

/// Count one more sighting of a lesson and say what to do about it next time.
fn learn(s: &mut Store, key: &str, next: &str) {
    s.seq += 1;
    let seq = s.seq;
    match s.lessons.iter_mut().find(|l| l.key == key) {
        Some(l) => {
            l.count += 1;
            l.seen_seq = seq;
            l.next = next.to_string();
        }
        None => s.lessons.push(Lesson { key: key.to_string(), next: next.to_string(), count: 1, seen_seq: seq, verified_seq: 0 }),
    }
}

fn ranked(s: &Store) -> Vec<&Lesson> {
    let mut v: Vec<&Lesson> = s.lessons.iter().collect();
    v.sort_by(|a, b| b.count.cmp(&a.count).then(b.seen_seq.cmp(&a.seen_seq)));
    v
}

// ------------------------------------------------------------------ the decision

pub struct Metrics {
    pub impressions: u64,
    pub clicks: u64,
    pub first_minute_exit_pct: Option<f64>,
    pub d1_retention_pct: Option<f64>,
}

/// What to do with a live bet: (verdict, why). `misses` is how many times it already missed.
pub fn decide(m: &Metrics, misses: usize) -> (&'static str, String) {
    if m.impressions < MIN_IMPRESSIONS {
        return ("hold", format!("only {} icon views so far; judge it after {MIN_IMPRESSIONS}", m.impressions));
    }
    let ctr = m.clicks as f64 * 100.0 / m.impressions as f64;
    let mut failed = Vec::new();
    if ctr < CTR_PASS_PCT {
        failed.push(format!("icon and title: {ctr:.1}% click, need {CTR_PASS_PCT}%"));
    }
    if m.first_minute_exit_pct.is_some_and(|p| p >= FIRST_MINUTE_EXIT_MAX_PCT) {
        failed.push(format!("first minute: {:.0}% leave right after spawning, need under {FIRST_MINUTE_EXIT_MAX_PCT}%", m.first_minute_exit_pct.unwrap_or(0.0)));
    }
    if m.d1_retention_pct.is_some_and(|p| p < D1_PASS_PCT) {
        failed.push(format!("day one: {:.0}% come back, need {D1_PASS_PCT}%", m.d1_retention_pct.unwrap_or(0.0)));
    }
    if !failed.is_empty() {
        let why = failed.join("; ");
        return if misses >= MAX_FIXES { ("kill", format!("missed again after {misses} fixes ({why}); stop and scout the next bet")) } else { ("fix", why) };
    }
    if m.first_minute_exit_pct.is_none() || m.d1_retention_pct.is_none() {
        return ("hold", "clicks pass, but first-minute and day-one numbers are needed before growing".into());
    }
    ("grow", "clicks and retention pass: polish what players stick with; ad spend may now be proposed".into())
}

// --------------------------------------------------------------------- the tool

/// The agent's `launch_loop` tool. `action` is status, scout, advance, measure, review or verify.
pub fn tool(dir: &Path, args: &Value) -> Result<Value, String> {
    let id = || text(args, "bet", 1, 20);
    match args["action"].as_str().unwrap_or("status") {
        "status" => {
            let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
            let s = load(dir);
            let hard: Vec<&str> = s.lessons.iter().filter(|l| l.pending()).map(|l| l.key.as_str()).collect();
            let bets: Vec<Value> = s.bets.iter().rev().take(20).map(|b| json!({ "id": b.id, "idea": b.idea, "twist": b.twist, "stage": b.stage, "verdicts": b.verdicts })).collect();
            let lessons: Vec<Value> = ranked(&s).iter().take(10).map(|l| json!({ "lesson": l.key, "seen": l.count, "hard_check": l.hard(), "do_next_time": l.next })).collect();
            Ok(json!({ "bets": bets, "lessons": lessons, "blocking_pushes": hard }))
        }
        // Scout: three games growing on one idea, plus a twist nobody has made.
        "scout" => {
            let idea = text(args, "idea", 3, 120)?;
            let twist = text(args, "twist", 3, 200)?;
            let mut refs: Vec<String> = args["refs"].as_array().into_iter().flatten().filter_map(|r| r.as_str()).map(|r| r.trim().to_string()).filter(|r| !r.is_empty()).collect();
            refs.sort();
            refs.dedup();
            if refs.len() < 3 {
                return Err("scout needs 3 different new games growing on this idea (refs): look at what grew this week with market_taste_refresh, not what is biggest".into());
            }
            edit(dir, |s| {
                s.seq += 1;
                let id = format!("b{}", s.seq);
                s.bets.push(Bet { id: id.clone(), idea, twist, refs, stage: "scouted".into(), place: None, universe: None, verdicts: vec![], reviews: vec![] });
                let extra = s.bets.len().saturating_sub(KEEP_BETS);
                s.bets.drain(..extra);
                Ok(json!({ "bet": id, "next": "build the smallest first version, then advance it to built" }))
            })
        }
        // Built needs nothing; live needs a Published version Open-Ro uploaded itself.
        "advance" => {
            let id = id()?;
            let stage = args["stage"].as_str().unwrap_or("");
            edit(dir, |s| {
                let publishes: Vec<(String, u64)> = s.publishes.iter().filter(|p| p.live).map(|p| (p.place.clone(), p.version)).collect();
                let b = bet_mut(s, &id)?;
                if matches!(b.stage.as_str(), "grown" | "killed") {
                    return Err(format!("{id} is already {}", b.stage));
                }
                match stage {
                    "built" => b.stage = "built".into(),
                    "live" => {
                        let place = text(args, "place", 1, 20)?;
                        let version = args["version"].as_u64().ok_or("live needs the place `version` number the publish returned")?;
                        text(args, "playtest", 10, 400).map_err(|_| "live needs `playtest`: what the passing playtest showed".to_string())?;
                        if !publishes.contains(&(place.clone(), version)) {
                            return Err(format!("Open-Ro has no Published version {version} for place {place}; a bet is only live once its publish went through"));
                        }
                        b.stage = "live".into();
                        b.place = Some(place);
                        b.universe = args["universe_id"].as_str().filter(|u| u.bytes().all(|c| c.is_ascii_digit())).map(String::from);
                    }
                    _ => return Err("stage is built or live".into()),
                }
                Ok(json!({ "bet": id, "stage": b.stage }))
            })
        }
        "measure" => {
            let id = id()?;
            let m = Metrics {
                impressions: args["impressions"].as_u64().ok_or("impressions: how many times the icon was shown")?,
                clicks: args["clicks"].as_u64().ok_or("clicks: how many players opened the game page")?,
                first_minute_exit_pct: args["first_minute_exit_pct"].as_f64(),
                d1_retention_pct: args["d1_retention_pct"].as_f64(),
            };
            if m.clicks > m.impressions {
                return Err("clicks cannot be more than impressions".into());
            }
            edit(dir, |s| {
                let b = bet_mut(s, &id)?;
                if b.stage != "live" {
                    return Err(format!("{id} is {}; only a live bet can be measured", b.stage));
                }
                let misses = b.verdicts.iter().filter(|v| v.as_str() == "fix").count();
                let (verdict, why) = decide(&m, misses);
                b.verdicts.push(verdict.to_string());
                match verdict {
                    "grow" => b.stage = "grown".into(),
                    "kill" => b.stage = "killed".into(),
                    _ => {}
                }
                Ok(json!({ "bet": id, "verdict": verdict, "why": why, "ads_may_be_proposed": verdict == "grow", "next": "write the after-action review with action review" }))
            })
        }
        // Four lines: meant to go live, actually live, why they differ, what to do differently.
        "review" => {
            let id = id()?;
            let meant = text(args, "meant", 3, 300)?;
            let actual = text(args, "actual", 3, 300)?;
            let gap = args["no_gap"].as_bool() == Some(true) || meant.eq_ignore_ascii_case(&actual);
            let (why, next, key) = if gap {
                Default::default()
            } else {
                (text(args, "why", 3, 300)?, text(args, "next", 3, 300)?, slug(&text(args, "lesson", 3, 80).map_err(|_| "a gap needs `lesson`: a short name for what went wrong, so repeats can be counted".to_string())?))
            };
            edit(dir, |s| {
                let line = if gap { "no gap".to_string() } else { format!("meant: {meant} | live: {actual} | why: {why} | next: {next}") };
                bet_mut(s, &id)?.reviews.push(line);
                if gap {
                    return Ok(json!({ "review": "no gap" }));
                }
                learn(s, &key, &next);
                let l = s.lessons.iter().find(|l| l.key == key).ok_or("lesson vanished")?;
                Ok(json!({ "lesson": key, "seen": l.count, "hard_check": l.hard(), "note": if l.hard() { "seen twice: the next push is refused until you record `verify` with evidence" } else { "ranked for every agent to read" } }))
            })
        }
        "verify" => {
            let key = slug(&text(args, "lesson", 3, 80)?);
            let evidence = text(args, "evidence", 10, 400).map_err(|_| "evidence: say what you checked or changed so this cannot repeat".to_string())?;
            edit(dir, |s| {
                s.seq += 1;
                let seq = s.seq;
                let l = s.lessons.iter_mut().find(|l| l.key == key).ok_or_else(|| format!("no lesson '{key}'"))?;
                l.verified_seq = seq;
                Ok(json!({ "lesson": key, "verified": true, "evidence": evidence }))
            })
        }
        other => Err(format!("launch_loop action '{other}' is not status, scout, advance, measure, review or verify")),
    }
}

// ---------------------------------------------------------- what the rest of Open-Ro asks

/// Lessons for every agent's prompt, most repeated first. Empty when there are none.
pub fn brief(dir: &Path) -> String {
    let s = load(dir);
    let lines: Vec<String> = ranked(&s)
        .iter()
        .take(5)
        .map(|l| format!("- {} (seen {}x{}): {}", l.key, l.count, if l.hard() { ", HARD CHECK" } else { "" }, l.next))
        .collect();
    if lines.is_empty() {
        return String::new();
    }
    format!("\n\nLESSONS FROM EARLIER LAUNCHES (read before you build or push; a HARD CHECK blocks `project_publish` until `launch_loop {{action: verify, lesson, evidence}}`):\n{}", lines.join("\n"))
}

/// Asked before a push. Err says why it is refused.
pub fn push_gate(dir: &Path, place: &str) -> Result<(), String> {
    let s = load(dir);
    if let Some(&(n, at)) = s.fails.get(place) {
        let wait = (at + STOP_SECS).saturating_sub(now());
        if n >= STOP_AFTER_FAILS && wait > 0 {
            return Err(format!("Publishing failed {n} times in a row. Stop retrying and tell the owner what went wrong; another try is allowed in about {} minutes.", wait.div_ceil(60)));
        }
    }
    let pending: Vec<&str> = s.lessons.iter().filter(|l| l.pending()).map(|l| l.key.as_str()).collect();
    if pending.is_empty() {
        Ok(())
    } else {
        Err(format!("An earlier launch failed the same way twice: {}. Before pushing, check it and record `launch_loop {{action: verify, lesson, evidence}}` for each.", pending.join(", ")))
    }
}

/// Record how a push ended. `status` is the HTTP status of a failure, 0 when nothing came back.
pub fn record_push(dir: &Path, place: &str, version: Option<u64>, live: bool, failure: Option<(u16, &str)>) {
    let _ = edit(dir, |s| {
        match failure {
            None => {
                s.fails.remove(place);
                if let Some(version) = version {
                    s.publishes.push(Publish { place: place.to_string(), version, live });
                    let extra = s.publishes.len().saturating_sub(KEEP_PUBLISHES);
                    s.publishes.drain(..extra);
                }
            }
            Some((status, why)) => {
                let f = s.fails.entry(place.to_string()).or_insert((0, 0));
                *f = (f.0 + 1, now());
                // Roblox refusing the file is a lesson; a dropped connection is not.
                if (400..500).contains(&status) {
                    learn(s, &format!("publish-refused-{status}"), &format!("Roblox answered {status}: {}", why.chars().take(160).collect::<String>()));
                }
            }
        }
        Ok(())
    });
}

/// Ad spend for a game that is in the loop needs its bet to have grown. Games outside it are
/// unaffected; the owner's approval still applies either way.
pub fn ads_gate(dir: &Path, universe: &str) -> Result<(), String> {
    let s = load(dir);
    match s.bets.iter().rev().find(|b| b.universe.as_deref() == Some(universe)) {
        Some(b) if b.stage != "grown" => Err(format!("This game is a {} bet in the launch loop: ad spend waits until its click rate and retention pass (measure it first).", b.stage)),
        _ => Ok(()),
    }
}
