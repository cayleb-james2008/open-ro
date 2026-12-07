//! Quality scorecards: a critic scores finished work 0-10 against references, and a run
//! cannot be called finished while required subjects have no passing score.
use serde_json::{json, Value};
use std::io::Write;
use std::path::Path;

pub const PASS_SCORE: u64 = 8;
/// Failing scorecards per subject before the coordinator may hand in honestly as "not passed".
pub const ROUND_CAP: usize = 3;

fn log_path(project_dir: &Path) -> std::path::PathBuf {
    project_dir.join(".openro/quality/scorecards.jsonl")
}

fn read_all(project_dir: &Path, run_id: &str) -> Vec<Value> {
    std::fs::read_to_string(log_path(project_dir))
        .unwrap_or_default()
        .lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .filter(|v| v["run_id"] == run_id)
        .collect()
}

/// Save one scorecard. Needs at least one existing image or file as evidence, and concrete
/// defects whenever the score is below the bar.
pub fn record(project_dir: &Path, run_id: &str, who: &str, args: &Value) -> Result<Value, String> {
    let subject = args["subject"].as_str().unwrap_or("").trim().to_ascii_lowercase();
    if subject.is_empty() {
        return Err("subject is required (for example ui, art, vfx, world)".into());
    }
    let score = args["score_10"].as_u64().filter(|s| *s <= 10).ok_or("score_10 must be a whole number 0-10")?;
    let strs = |k: &str| -> Vec<String> {
        args[k].as_array().map(|a| a.iter().filter_map(|v| v.as_str()).map(|s| s.trim().to_string()).filter(|s| !s.is_empty()).collect()).unwrap_or_default()
    };
    let (evidence, defects) = (strs("evidence"), strs("defects"));
    if evidence.is_empty() {
        return Err("evidence is required: project-relative paths of the images you actually inspected".into());
    }
    for e in &evidence {
        let p = crate::opencloud::safe_rel(project_dir, e).map_err(|e| e.msg)?;
        if !p.is_file() {
            return Err(format!("evidence file not found: {e}"));
        }
    }
    if score < PASS_SCORE && defects.is_empty() {
        return Err(format!("a score under {PASS_SCORE} needs defects: say exactly what to fix"));
    }
    let rec = json!({"run_id": run_id, "subject": subject, "score_10": score, "defects": defects, "evidence": evidence, "by": who});
    let path = log_path(project_dir);
    std::fs::create_dir_all(path.parent().unwrap()).map_err(|e| e.to_string())?;
    let mut f = std::fs::OpenOptions::new().create(true).append(true).open(&path).map_err(|e| e.to_string())?;
    writeln!(f, "{rec}").map_err(|e| e.to_string())?;
    Ok(json!({"ok": true, "recorded": rec, "passed": score >= PASS_SCORE}))
}

fn has_files(dir: &Path) -> bool {
    std::fs::read_dir(dir).is_ok_and(|mut d| d.next().is_some())
}

/// Subjects a game run must have scored before it can finish.
fn required(project_dir: &Path) -> Vec<&'static str> {
    if !project_dir.join(".openro/game-spec.json").is_file() {
        return vec![];
    }
    let mut r = vec!["ui"];
    if has_files(&project_dir.join("art")) {
        r.push("art");
    }
    if has_files(&project_dir.join("art/vfx")) {
        r.push("vfx");
    }
    r
}

/// Ok(list of subjects handed in unpassed) or Err(what is still missing).
pub fn check_finish(project_dir: &Path, run_id: &str, allow_unpassed: bool) -> Result<Vec<String>, String> {
    let recs = read_all(project_dir, run_id);
    let (mut missing, mut unpassed) = (vec![], vec![]);
    for s in required(project_dir) {
        let mine: Vec<&Value> = recs.iter().filter(|r| r["subject"] == s).collect();
        match mine.last() {
            None => missing.push(format!("{s}: never scored; have the critic inspect it and call quality_scorecard")),
            Some(l) if l["score_10"].as_u64().unwrap_or(0) >= PASS_SCORE => {}
            Some(l) if allow_unpassed && mine.len() >= ROUND_CAP => unpassed.push(format!("{s} {}/10", l["score_10"])),
            Some(l) => missing.push(format!(
                "{s}: scored {}/10 (needs {PASS_SCORE}); fix: {}",
                l["score_10"],
                l["defects"].as_array().map(|d| d.iter().filter_map(Value::as_str).take(3).collect::<Vec<_>>().join("; ")).unwrap_or_default()
            )),
        }
    }
    // Machine gate: a game's icon set must pass the deterministic audit (samey, tiny, flat icons fail).
    if let Ok(icons) = crate::icon_quality::load_dir(project_dir, "art/ui/icons") {
        if !icons.is_empty() {
            let a = crate::icon_quality::audit(&icons);
            if a["passed"] != true {
                let fixes: Vec<&str> = a["defects"].as_array().map(|d| d.iter().filter_map(Value::as_str).take(3).collect()).unwrap_or_default();
                let msg = format!("icons: machine audit {}/10 (needs {PASS_SCORE}); run icon_audit and regenerate: {}", a["score_10"], fixes.join("; "));
                if allow_unpassed { unpassed.push(msg) } else { missing.push(msg) }
            }
        }
    }
    if missing.is_empty() { Ok(unpassed) } else {
        Err(format!("cannot finish: quality bar not met. {} After {ROUND_CAP} scored rounds you may finish with allow_unpassed_quality=true and an honest summary.", missing.join(" | ")))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn proj() -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("qg-{}-{:?}", std::process::id(), std::thread::current().id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join(".openro")).unwrap();
        std::fs::write(d.join(".openro/game-spec.json"), "{}").unwrap();
        std::fs::write(d.join("shot.png"), "x").unwrap();
        d
    }
    #[test]
    fn finish_needs_passing_scores_and_honest_cap() {
        let d = proj();
        assert!(check_finish(&d, "r1", false).unwrap_err().contains("never scored"));
        assert!(record(&d, "r1", "critic", &json!({"subject":"ui","score_10":5,"evidence":["shot.png"]})).is_err());
        let bad = json!({"subject":"ui","score_10":5,"evidence":["shot.png"],"defects":["flat buttons"]});
        record(&d, "r1", "critic", &bad).unwrap();
        assert!(check_finish(&d, "r1", true).unwrap_err().contains("flat buttons"));
        record(&d, "r1", "critic", &bad).unwrap();
        record(&d, "r1", "critic", &bad).unwrap();
        assert_eq!(check_finish(&d, "r1", true).unwrap(), vec!["ui 5/10".to_string()]);
        assert!(check_finish(&d, "r1", false).is_err());
        assert!(check_finish(&d, "r2", false).is_err(), "scores do not carry over between runs");
        record(&d, "r2", "critic", &json!({"subject":"ui","score_10":9,"evidence":["shot.png"]})).unwrap();
        assert!(check_finish(&d, "r2", false).unwrap().is_empty());
        assert!(record(&d, "r2", "critic", &json!({"subject":"ui","score_10":9,"evidence":["nope.png"]})).is_err());
    }
}
