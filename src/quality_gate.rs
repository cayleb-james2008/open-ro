//! Quality scorecards: a critic scores finished work 0-10 against references, and a run
//! cannot be called finished while required subjects have no passing score.
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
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

fn dir_contains_screengui_luau(dir: &Path) -> bool {
    let mut stack = vec![dir.to_path_buf()];
    let mut visited = 0usize;
    while let Some(cur) = stack.pop() {
        if visited >= 80 {
            break;
        }
        let Ok(rd) = std::fs::read_dir(&cur) else {
            continue;
        };
        for entry in rd.flatten() {
            let p = entry.path();
            if p.is_dir() {
                stack.push(p);
            } else if p.is_file() {
                let ext = p.extension().and_then(|e| e.to_str()).unwrap_or("");
                if ext.eq_ignore_ascii_case("luau") || ext.eq_ignore_ascii_case("lua") {
                    visited += 1;
                    if let Ok(txt) = std::fs::read_to_string(&p) {
                        if txt.contains("ScreenGui") || txt.contains("PlayerGui") {
                            return true;
                        }
                    }
                }
            }
        }
    }
    false
}

/// Subjects a game run must have scored before it can finish.
fn required(project_dir: &Path) -> Vec<&'static str> {
    let has_spec = project_dir.join(".openro/game-spec.json").is_file();
    let is_rojo = project_dir.join("default.project.json").is_file();
    if !has_spec && !is_rojo {
        return vec![];
    }
    let mut r = Vec::new();
    let has_rojo_ui = has_files(&project_dir.join("src/ui"))
        || has_files(&project_dir.join("src/StarterGui"))
        || dir_contains_screengui_luau(&project_dir.join("src/client"));
    if has_spec || has_rojo_ui {
        r.push("ui");
    }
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
    // Machine gate: every generated UI asset must have been made with the game's style reference.
    let drift = crate::style_lock::audit(project_dir);
    if !drift.is_empty() {
        missing.push(format!("style: {}; regenerate those with the style reference attached", drift.iter().take(3).cloned().collect::<Vec<_>>().join("; ")));
    }
    // Placeholder gate: icons not made by an image model (fallback, Blender primitives) are never finished art.
    let ph = crate::placeholder_art::scan(project_dir);
    crate::placeholder_art::write_report(project_dir, &ph);
    if !ph.is_empty() {
        let list: Vec<&str> = ph.iter().take(4).map(|p| p.0.as_str()).collect();
        let msg = format!(
            "icons: {} placeholder icon(s) are NOT image-generated and not finished art ({}{}); regenerate them with ui_kit_generate per_icon and the style references, retrying after the image limit resets. Listed in art/PLACEHOLDERS.md",
            ph.len(), list.join(", "), if ph.len() > 4 { ", ..." } else { "" }
        );
        if allow_unpassed { unpassed.push(msg) } else { missing.push(msg) }
    }
    if missing.is_empty() { Ok(unpassed) } else {
        Err(format!("cannot finish: quality bar not met. {} After {ROUND_CAP} scored rounds you may finish with allow_unpassed_quality=true and an honest summary.", missing.join(" | ")))
    }
}

fn short_hash(hash: &str) -> &str {
    let end = hash.len().min(12);
    &hash[..end]
}

fn format_overlap_entry(shot: &str, entry: &Value) -> String {
    if let Some(s) = entry.as_str() {
        return format!("{shot}: overlapping/occluded text defect — {s}");
    }
    let kind = entry["kind"].as_str().unwrap_or("");
    if kind == "text_occluded" || (entry.get("textPath").is_some() && entry.get("by").is_some()) {
        let text_path = entry["textPath"].as_str().unwrap_or("<unknown text>");
        let text = entry["text"].as_str().unwrap_or("");
        let by = entry["by"].as_str().unwrap_or("<unknown overlay>");
        let pct = entry["pct"].as_u64().unwrap_or(0);
        return format!(
            "{shot}: occluded text ({pct}% covered) — '{text}' at {text_path} is covered by higher-Z {by}; adjust ZIndex, move the overlay, or hide fallback text once art loads"
        );
    }
    if kind == "text_overlap" || entry.get("aText").is_some() || entry.get("bText").is_some() {
        let a = entry["a"].as_str().unwrap_or("<unknown A>");
        let b = entry["b"].as_str().unwrap_or("<unknown B>");
        let a_text = entry["aText"].as_str().unwrap_or("");
        let b_text = entry["bText"].as_str().unwrap_or("");
        let ix = entry["ix"].as_i64().unwrap_or(0);
        let iy = entry["iy"].as_i64().unwrap_or(0);
        return format!(
            "{shot}: overlapping text ({ix}x{iy}px) — {a} ('{a_text}') collides with {b} ('{b_text}'); separate with UIListLayout/padding or widen container"
        );
    }
    let a = entry["a"].as_str().unwrap_or("<unknown A>");
    let b = entry["b"].as_str().unwrap_or("<unknown B>");
    let ix = entry["ix"].as_i64().unwrap_or(0);
    let iy = entry["iy"].as_i64().unwrap_or(0);
    format!(
        "{shot}: overlapping UI elements ({ix}x{iy}px) — {a} collides with {b}; separate sibling bounds or adjust layout padding"
    )
}

fn collect_audit_overlap_defects(shot: &str, audit: &Value, defects: &mut Vec<String>) {
    if let Some(err) = audit["error"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        defects.push(format!("{shot}: layout audit error before overlap verification: {err}"));
    }
    for field in ["overlaps", "textOverlaps", "text_overlaps", "occludedText", "occluded_text"] {
        if let Some(items) = audit[field].as_array() {
            for item in items {
                defects.push(format_overlap_entry(shot, item));
            }
        }
    }
}

/// Validate a Studio verification report (or single capture / layout audit JSON) for overlapping
/// or higher-Z occluded text and UI elements (`overlaps`, `textOverlaps`, `occludedText`).
///
/// Returns `Ok(summary)` when every audited capture is overlap-free, or `Err(defects)` with
/// actionable defect messages ready to block signoff or attach to a quality scorecard.
pub fn check_text_overlap_report(report: &Value) -> Result<Value, Vec<String>> {
    if !report.is_object() {
        return Err(vec![
            "invalid Studio overlap report: expected a JSON object".into(),
        ]);
    }
    let mut defects = Vec::new();
    let mut checked_captures = 0usize;

    if let Some(captures) = report["captures"].as_array() {
        for (idx, cap) in captures.iter().enumerate() {
            checked_captures += 1;
            let shot = cap["file"]
                .as_str()
                .or_else(|| cap["shot"].as_str())
                .map(|p| Path::new(p).file_name().and_then(|n| n.to_str()).unwrap_or(p))
                .unwrap_or("capture");
            let label = if shot == "capture" {
                format!("capture#{idx}")
            } else {
                shot.to_string()
            };
            if let Some(audit) = cap.get("audit").filter(|v| v.is_object()) {
                collect_audit_overlap_defects(&label, audit, &mut defects);
            } else {
                collect_audit_overlap_defects(&label, cap, &mut defects);
            }
        }
    } else {
        checked_captures = 1;
        let shot = report["file"]
            .as_str()
            .or_else(|| report["shot"].as_str())
            .map(|p| Path::new(p).file_name().and_then(|n| n.to_str()).unwrap_or(p))
            .unwrap_or("capture");
        if let Some(audit) = report.get("audit").filter(|v| v.is_object()) {
            collect_audit_overlap_defects(shot, audit, &mut defects);
        } else {
            collect_audit_overlap_defects(shot, report, &mut defects);
        }
    }

    if defects.is_empty() {
        Ok(json!({
            "ok": true,
            "checked_captures": checked_captures,
            "overlap_count": 0,
        }))
    } else {
        Err(defects)
    }
}

fn classify_icon_category(name: &str) -> &'static str {
    let low = name.trim().to_ascii_lowercase();
    if low.starts_with("potion_") || low.starts_with("potion:") {
        "potion"
    } else if low.starts_with("upg_")
        || low.starts_with("upgrade_")
        || low.starts_with("upg:")
        || low.starts_with("upgrade:")
    {
        "upgrade"
    } else if low.starts_with("skill_") || low.starts_with("skill:") {
        "skill"
    } else if low.starts_with("stat_") || low.starts_with("stat:") {
        "stat"
    } else {
        "hud"
    }
}

fn parse_upgrade_tier(name: &str) -> Option<(String, &'static str)> {
    let low = name.trim().to_ascii_lowercase();
    let rest = low
        .strip_prefix("upg_")
        .or_else(|| low.strip_prefix("upgrade_"))
        .or_else(|| low.strip_prefix("upg:"))
        .or_else(|| low.strip_prefix("upgrade:"))?;
    for (suffix, tier) in [("_t1", "t1"), ("_t2", "t2"), ("_t3", "t3")] {
        if let Some(base) = rest.strip_suffix(suffix) {
            if !base.is_empty() {
                return Some((base.to_string(), tier));
            }
        }
    }
    None
}

fn json_str_list(v: &Value) -> Vec<String> {
    v.as_array()
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect()
        })
        .unwrap_or_default()
}

/// Validate an icon-uniqueness audit report (from `anime_art_forge.audit_icon_uniqueness()`)
/// OR a raw icon SHA-256 manifest (`icons` + optional `hud_icons`), failing closed on any
/// duplicate potion/upgrade/skill icon hash, reused HUD icon hash, missing asset, or missing
/// `T1 -> T2 -> T3` upgrade evolution tier.
pub fn check_icon_uniqueness_report(report: &Value) -> Result<Value, Vec<String>> {
    if !report.is_object() {
        return Err(vec![
            "invalid icon uniqueness report: expected a JSON object".into(),
        ]);
    }
    let mut defects = Vec::new();
    let mut structured_found = false;

    // 1. Structured report format emitted by `audit_icon_uniqueness()`.
    if let Some(missing) = report["missing_files"].as_array() {
        for item in missing {
            if let Some(path) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                structured_found = true;
                defects.push(format!(
                    "missing icon asset in uniqueness audit: {path}; stage or generate the icon before signoff"
                ));
            }
        }
    }

    if let Some(reused) = report["reused_hud_icons"].as_array() {
        for item in reused {
            structured_found = true;
            let sha = short_hash(item["sha256"].as_str().unwrap_or("unknown"));
            let icons = {
                let list = json_str_list(&item["icons"]);
                if !list.is_empty() {
                    list.join(", ")
                } else {
                    item["icon"].as_str().unwrap_or("<unknown icon>").to_string()
                }
            };
            let hud = {
                let list = json_str_list(&item["hud_icons"]);
                if !list.is_empty() {
                    list.join(", ")
                } else {
                    item["hud_icon"].as_str().unwrap_or("<unknown HUD icon>").to_string()
                }
            };
            defects.push(format!(
                "reused HUD icon ({sha}): {icons} reuses HUD icon {hud}; generate bespoke style-locked potion/upgrade/skill art instead of recycling HUD icons"
            ));
        }
    }

    for dup_field in ["duplicate_groups", "duplicates"] {
        if let Some(groups) = report[dup_field].as_array() {
            for grp in groups {
                structured_found = true;
                let sha = short_hash(grp["sha256"].as_str().unwrap_or("unknown"));
                let icons = json_str_list(&grp["icons"]).join(", ");
                let cats = json_str_list(&grp["categories"]).join(", ");
                let cat_suffix = if cats.is_empty() {
                    String::new()
                } else {
                    format!(" [{cats}]")
                };
                defects.push(format!(
                    "lazy duplicate icons share identical SHA-256 ({sha}){cat_suffix}: {icons}; every potion bottle (Luck I != II != III), upgrade tier (T1 -> T2 -> T3), and skill must be visually unique"
                ));
            }
        }
    }

    if let Some(incomplete) = report["incomplete_upgrade_tiers"].as_array() {
        for item in incomplete {
            structured_found = true;
            let upg = item["upgrade"].as_str().unwrap_or("<unknown upgrade>");
            let missing_t = json_str_list(&item["missing_tiers"]).join(", ");
            defects.push(format!(
                "incomplete upgrade tier evolution for '{upg}': missing {missing_t}; generate distinct T1 -> T2 -> T3 icons for every upgrade"
            ));
        }
    }

    // 2. Raw hash manifest format (`icons`: map or list, optional `hud_icons`: map).
    let mut raw_checked = 0usize;
    let mut raw_unique = 0usize;
    let mut hash_to_entries: BTreeMap<String, Vec<(String, String)>> = BTreeMap::new();
    let mut hud_hashes: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    let mut upgrade_tiers: BTreeMap<String, BTreeSet<&'static str>> = BTreeMap::new();

    if let Some(hud_map) = report["hud_icons"].as_object() {
        for (name, hash_val) in hud_map {
            let hash = hash_val.as_str().unwrap_or("").trim();
            if hash.is_empty() {
                defects.push(format!(
                    "HUD icon '{name}' has empty SHA-256 hash; hash real PNG bytes before verification"
                ));
                continue;
            }
            hud_hashes.entry(hash.to_string()).or_default().insert(name.clone());
        }
    }

    if let Some(icon_map) = report["icons"].as_object() {
        for (name, hash_val) in icon_map {
            raw_checked += 1;
            let cat = classify_icon_category(name).to_string();
            if let Some((base, tier)) = parse_upgrade_tier(name) {
                upgrade_tiers.entry(base).or_default().insert(tier);
            }
            let hash = hash_val.as_str().unwrap_or("").trim();
            if hash.is_empty() {
                defects.push(format!(
                    "icon '{name}' ({cat}) has empty SHA-256 hash; hash real PNG bytes before verification"
                ));
                continue;
            }
            if cat == "hud" {
                hud_hashes.entry(hash.to_string()).or_default().insert(name.clone());
            }
            hash_to_entries
                .entry(hash.to_string())
                .or_default()
                .push((name.clone(), cat));
        }
    } else if let Some(icon_arr) = report["icons"].as_array() {
        for item in icon_arr {
            raw_checked += 1;
            let name = item["name"].as_str().unwrap_or("").trim().to_string();
            let cat = item["category"]
                .as_str()
                .map(|s| s.trim().to_ascii_lowercase())
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| classify_icon_category(&name).to_string());
            if let Some((base, tier)) = parse_upgrade_tier(&name) {
                upgrade_tiers.entry(base).or_default().insert(tier);
            }
            let hash = item["sha256"].as_str().unwrap_or("").trim();
            if name.is_empty() || hash.is_empty() {
                defects.push(format!(
                    "invalid icon entry in uniqueness report (missing name or sha256): {item}"
                ));
                continue;
            }
            if cat == "hud" {
                hud_hashes.entry(hash.to_string()).or_default().insert(name.clone());
            }
            hash_to_entries
                .entry(hash.to_string())
                .or_default()
                .push((name, cat));
        }
    }

    if raw_checked > 0 {
        raw_unique = hash_to_entries.len();
        for (hash, entries) in &hash_to_entries {
            let non_hud: Vec<&str> = entries
                .iter()
                .filter(|(_, c)| c != "hud")
                .map(|(n, _)| n.as_str())
                .collect();
            if !non_hud.is_empty() {
                if let Some(hud_names) = hud_hashes.get(hash) {
                    let hud_list: Vec<&str> = hud_names.iter().map(String::as_str).collect();
                    defects.push(format!(
                        "reused HUD icon ({}): {} reuses HUD icon {}; generate bespoke style-locked potion/upgrade/skill art instead of recycling HUD icons",
                        short_hash(hash),
                        non_hud.join(", "),
                        hud_list.join(", "),
                    ));
                }
            }
            if entries.len() > 1 {
                let mut names: Vec<&str> = entries.iter().map(|(n, _)| n.as_str()).collect();
                names.sort_unstable();
                let cats: BTreeSet<&str> = entries.iter().map(|(_, c)| c.as_str()).collect();
                let cat_list: Vec<&str> = cats.into_iter().collect();
                defects.push(format!(
                    "lazy duplicate icons share identical SHA-256 ({}) [{}]: {}; every potion bottle (Luck I != II != III), upgrade tier (T1 -> T2 -> T3), and skill must be visually unique",
                    short_hash(hash),
                    cat_list.join(", "),
                    names.join(", "),
                ));
            }
        }
        if report["require_upgrade_tiers"].as_bool().unwrap_or(false) {
            for (base, tiers) in &upgrade_tiers {
                let missing: Vec<&str> = ["t1", "t2", "t3"]
                    .into_iter()
                    .filter(|t| !tiers.contains(t))
                    .collect();
                if !missing.is_empty() {
                    defects.push(format!(
                        "incomplete upgrade tier evolution for '{base}': missing {}; generate distinct T1 -> T2 -> T3 icons for every upgrade",
                        missing.join(", "),
                    ));
                }
            }
        }
    }

    // 3. Fallback to string `violations` or explicit `ok == false` if structured fields didn't report them.
    if !structured_found {
        for v in json_str_list(&report["violations"]) {
            defects.push(v);
        }
    }
    if report["ok"].as_bool() == Some(false) && defects.is_empty() {
        defects.push(
            "icon uniqueness audit reported ok=false without defect details; inspect icon hashes and regenerate duplicates".into(),
        );
    }

    let checked_icons = report["checked_count"]
        .as_u64()
        .map(|n| n as usize)
        .unwrap_or(raw_checked);
    let unique_hashes = report["unique_hash_count"]
        .as_u64()
        .map(|n| n as usize)
        .unwrap_or(raw_unique);

    if defects.is_empty() {
        Ok(json!({
            "ok": true,
            "checked_icons": checked_icons,
            "unique_hashes": unique_hashes,
            "duplicate_count": 0,
            "reused_hud_count": 0,
        }))
    } else {
        Err(defects)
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

    #[test]
    fn check_text_overlap_report_blocks_overlapping_and_occluded_text() {
        // Clean single layout audit passes.
        let clean_single = json!({
            "file": "roll-1920x1080.png",
            "audit": { "overlaps": [], "textOverlaps": [] }
        });
        let ok = check_text_overlap_report(&clean_single).unwrap();
        assert_eq!(ok["ok"], true);
        assert_eq!(ok["checked_captures"], 1);
        assert_eq!(ok["overlap_count"], 0);

        // Clean multi-capture Studio report passes.
        let clean_multi = json!({
            "captures": [
                { "file": "verify/captures/roll-1920x1080.png", "audit": { "overlaps": [], "textOverlaps": [] } },
                { "file": "verify/captures/traits-844x390.png", "audit": { "overlaps": [], "textOverlaps": [] } }
            ]
        });
        let ok_multi = check_text_overlap_report(&clean_multi).unwrap();
        assert_eq!(ok_multi["checked_captures"], 2);

        // Overlapping text + occluded text in Studio report must fail with actionable defects.
        let bad_report = json!({
            "captures": [
                {
                    "file": "verify/captures/roll-1920x1080.png",
                    "audit": {
                        "overlaps": [
                            { "a": "Hud.Top.BtnA", "b": "Hud.Top.BtnB", "ix": 12, "iy": 18 }
                        ],
                        "textOverlaps": [
                            {
                                "kind": "text_overlap",
                                "a": "SquadHeadshot_2.EmptySlotMark",
                                "aText": "+",
                                "b": "SquadHeadshot_3.EmptySlotMark",
                                "bText": "+",
                                "ix": 11,
                                "iy": 14
                            },
                            {
                                "kind": "text_occluded",
                                "textPath": "CardArt.ArtFallbackName",
                                "text": "Void Sovereign",
                                "by": "CardArt.Portrait",
                                "pct": 88
                            }
                        ]
                    }
                }
            ]
        });
        let defects = check_text_overlap_report(&bad_report).unwrap_err();
        assert_eq!(defects.len(), 3, "{defects:?}");
        assert!(defects[0].contains("roll-1920x1080.png") && defects[0].contains("12x18px"));
        assert!(defects[1].contains("overlapping text") && defects[1].contains("SquadHeadshot_2"));
        assert!(defects[2].contains("occluded text (88% covered)") && defects[2].contains("CardArt.Portrait"));

        // Audit error and non-object inputs fail closed.
        let errored = json!({ "file": "broken.png", "audit": { "error": "timeout" } });
        assert!(check_text_overlap_report(&errored).unwrap_err()[0].contains("timeout"));
        assert!(check_text_overlap_report(&json!(["not-an-object"])).is_err());
    }

    #[test]
    fn check_icon_uniqueness_report_blocks_lazy_duplicates_and_reused_hud_icons() {
        // Clean structured output from `anime_art_forge.audit_icon_uniqueness()`.
        let clean_structured = json!({
            "ok": true,
            "checked_count": 10,
            "unique_hash_count": 10,
            "duplicate_groups": [],
            "reused_hud_icons": [],
            "incomplete_upgrade_tiers": [],
            "missing_files": [],
            "violations": []
        });
        let ok = check_icon_uniqueness_report(&clean_structured).unwrap();
        assert_eq!(ok["ok"], true);
        assert_eq!(ok["checked_icons"], 10);
        assert_eq!(ok["unique_hashes"], 10);

        // Failing structured output with HUD reuse, duplicate potions, and missing T3 tier.
        let bad_structured = json!({
            "ok": false,
            "checked_count": 8,
            "unique_hash_count": 6,
            "reused_hud_icons": [
                {
                    "sha256": "abcdef1234567890",
                    "icons": ["potion_luck_1"],
                    "hud_icons": ["luck"]
                }
            ],
            "duplicate_groups": [
                {
                    "sha256": "9988776655443322",
                    "icons": ["upg_rollspeed_t1", "upg_rollspeed_t2"],
                    "categories": ["upgrade"]
                }
            ],
            "incomplete_upgrade_tiers": [
                { "upgrade": "rollspeed", "missing_tiers": ["t3"] }
            ],
            "missing_files": ["potion_luck_3 -> assets/ui/icons/potion_luck_3.png"]
        });
        let defects = check_icon_uniqueness_report(&bad_structured).unwrap_err();
        assert_eq!(defects.len(), 4, "{defects:?}");
        assert!(defects.iter().any(|d| d.contains("missing icon asset") && d.contains("potion_luck_3")));
        assert!(defects.iter().any(|d| d.contains("reused HUD icon") && d.contains("potion_luck_1") && d.contains("luck")));
        assert!(defects.iter().any(|d| d.contains("lazy duplicate icons") && d.contains("upg_rollspeed_t1")));
        assert!(defects.iter().any(|d| d.contains("incomplete upgrade tier evolution") && d.contains("t3")));

        // Clean raw icon hash manifest passes.
        let clean_raw = json!({
            "require_upgrade_tiers": true,
            "hud_icons": { "luck": "hash_hud_luck", "yen": "hash_hud_yen" },
            "icons": {
                "potion_luck_1": "hash_p1",
                "potion_luck_2": "hash_p2",
                "potion_luck_3": "hash_p3",
                "upg_rollspeed_t1": "hash_u1",
                "upg_rollspeed_t2": "hash_u2",
                "upg_rollspeed_t3": "hash_u3",
                "skill_slash": "hash_s1"
            }
        });
        let ok_raw = check_icon_uniqueness_report(&clean_raw).unwrap();
        assert_eq!(ok_raw["checked_icons"], 7);
        assert_eq!(ok_raw["unique_hashes"], 7);

        // Raw hash manifest with reused HUD hash and flat upgrade tiers fails with actionable defects.
        let bad_raw = json!({
            "require_upgrade_tiers": true,
            "hud_icons": { "luck": "hash_hud_luck" },
            "icons": {
                "potion_luck_1": "hash_hud_luck",
                "potion_luck_2": "hash_p2",
                "upg_baseluck_t1": "hash_flat",
                "upg_baseluck_t2": "hash_flat"
            }
        });
        let raw_defects = check_icon_uniqueness_report(&bad_raw).unwrap_err();
        assert_eq!(raw_defects.len(), 3, "{raw_defects:?}");
        assert!(raw_defects.iter().any(|d| d.contains("reused HUD icon") && d.contains("potion_luck_1")));
        assert!(raw_defects.iter().any(|d| d.contains("lazy duplicate icons") && d.contains("upg_baseluck_t1")));
        assert!(raw_defects.iter().any(|d| d.contains("incomplete upgrade tier evolution") && d.contains("baseluck")));

        // Raw array format catches duplicate potions and non-object fails closed.
        let bad_arr = json!({
            "icons": [
                { "name": "potion_luck_1", "category": "potion", "sha256": "same_hash" },
                { "name": "potion_luck_2", "category": "potion", "sha256": "same_hash" }
            ]
        });
        assert!(check_icon_uniqueness_report(&bad_arr).unwrap_err()[0].contains("potion_luck_1"));
        assert!(check_icon_uniqueness_report(&json!({"ok": false})).is_err());
        assert!(check_icon_uniqueness_report(&json!(42)).is_err());
    }

    #[test]
    fn existing_rojo_repo_without_game_spec_still_enforces_ui_art_vfx_scorecards() {
        let d = std::env::temp_dir().join(format!("qg-rojo-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("src/client")).unwrap();
        std::fs::create_dir_all(d.join("art/vfx")).unwrap();
        std::fs::write(d.join("default.project.json"), r#"{"name":"AnimeCardLegends"}"#).unwrap();
        std::fs::write(
            d.join("src/client/MainHud.client.luau"),
            "local gui = Instance.new(\"ScreenGui\")\n",
        )
        .unwrap();
        std::fs::write(d.join("art/card.png"), "x").unwrap();
        std::fs::write(d.join("art/vfx/slash.png"), "x").unwrap();

        let err = check_finish(&d, "r-rojo", false).unwrap_err();
        assert!(err.contains("ui: never scored"), "{err}");
        assert!(err.contains("art: never scored"), "{err}");
        assert!(err.contains("vfx: never scored"), "{err}");
        let _ = std::fs::remove_dir_all(&d);
    }
}
