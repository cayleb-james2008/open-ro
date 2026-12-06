//! Verifiable Studio Goal Loops (`<project>/.openro/goals.json`).
//!
//! Tracks quantitative Roblox Studio finish lines (`luau_errors == 0`,
//! `sightline_studs >= 35`, `aabb_overlaps == 0`, `critic_score >= target`)
//! bounded by `max_cycles` and `max_cost_usd` with `0600` atomic persistence.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

pub const GOALS_FILE_REL: &str = ".openro/goals.json";
pub const MIN_SIGHTLINE_STUDS: f64 = 35.0;

static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct GoalMetrics {
    pub luau_errors: usize,
    pub sightline_studs: f64,
    pub aabb_overlaps: usize,
    pub critic_score: f64,
    pub critic_target: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct GoalChecks {
    pub luau_ok: bool,
    pub sightline_ok: bool,
    pub overlaps_ok: bool,
    pub critic_ok: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct StudioGoalCard {
    pub id: String,
    pub title: String,
    pub status: String,
    pub cycles: u32,
    pub max_cycles: u32,
    pub cost_usd: f64,
    pub max_cost_usd: f64,
    pub metrics: GoalMetrics,
    pub checks: GoalChecks,
    pub finish_line_passed: bool,
    pub created_at_ms: u64,
    pub updated_at_ms: u64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stop_reason: Option<String>,
}

fn now_ms() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn evaluate_checks(m: &GoalMetrics) -> (GoalChecks, bool) {
    let checks = GoalChecks {
        luau_ok: m.luau_errors == 0,
        sightline_ok: m.sightline_studs >= MIN_SIGHTLINE_STUDS,
        overlaps_ok: m.aabb_overlaps == 0,
        critic_ok: m.critic_score >= m.critic_target,
    };
    let passed = checks.luau_ok && checks.sightline_ok && checks.overlaps_ok && checks.critic_ok;
    (checks, passed)
}

fn scan_luau_errors(project_dir: &Path) -> usize {
    let mut stack = vec![project_dir.to_path_buf()];
    let mut visited = 0usize;
    let mut total_errors = 0usize;
    while let Some(dir) = stack.pop() {
        if visited >= 150 {
            break;
        }
        let Ok(rd) = std::fs::read_dir(&dir) else {
            continue;
        };
        let mut items: Vec<PathBuf> = rd.filter_map(Result::ok).map(|e| e.path()).collect();
        items.sort();
        for p in items {
            let Ok(meta) = std::fs::symlink_metadata(&p) else {
                continue;
            };
            if meta.file_type().is_symlink() {
                continue;
            }
            let name = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
            if meta.is_dir() {
                if !matches!(name, ".git" | ".openro" | "node_modules" | "target" | "build" | "Packages") {
                    stack.push(p);
                }
            } else if meta.is_file() {
                let low = name.to_ascii_lowercase();
                if low.ends_with(".luau") || low.ends_with(".lua") {
                    visited += 1;
                    if let Ok(src) = std::fs::read_to_string(&p) {
                        total_errors += crate::luau_check::analyze_source(name, &src).error_count();
                    }
                }
            }
        }
    }
    total_errors
}

fn scan_scene_metrics(project_dir: &Path) -> (f64, usize) {
    let scene_path = project_dir.join("scene/scene_graph.json");
    let Ok(raw) = std::fs::read_to_string(&scene_path) else {
        return (0.0, 0);
    };
    let Ok(doc) = serde_json::from_str::<crate::scene_graph::SceneGraphDoc>(&raw) else {
        return (0.0, 1);
    };
    let audit = crate::scene_graph::audit_scene_graph_doc(&doc);
    let sightline = audit
        .get("spawn_sightline_studs")
        .or_else(|| audit.get("sightline_studs"))
        .and_then(Value::as_f64)
        .unwrap_or_else(|| {
            if audit.get("passed").and_then(Value::as_bool) == Some(true) {
                40.0
            } else {
                0.0
            }
        });
    let overlaps = audit
        .get("aabb_overlap_count")
        .or_else(|| audit.get("overlap_count"))
        .and_then(Value::as_u64)
        .unwrap_or_else(|| {
            audit
                .get("overlaps")
                .and_then(Value::as_array)
                .map(|a| a.len() as u64)
                .unwrap_or(0)
        }) as usize;
    (sightline, overlaps)
}

fn load_goals_vec(project_dir: &Path) -> Vec<StudioGoalCard> {
    let path = project_dir.join(GOALS_FILE_REL);
    let Ok(meta) = std::fs::symlink_metadata(&path) else {
        return Vec::new();
    };
    if meta.file_type().is_symlink() || !meta.is_file() {
        return Vec::new();
    }
    let Ok(raw) = std::fs::read_to_string(&path) else {
        return Vec::new();
    };
    let Ok(val) = serde_json::from_str::<Value>(&raw) else {
        return Vec::new();
    };
    val.get("goals")
        .and_then(|g| serde_json::from_value::<Vec<StudioGoalCard>>(g.clone()).ok())
        .unwrap_or_default()
}

fn save_goals_vec(project_dir: &Path, goals: &[StudioGoalCard]) -> Result<(), String> {
    let path = project_dir.join(GOALS_FILE_REL);
    if let Ok(meta) = std::fs::symlink_metadata(&path) {
        if meta.file_type().is_symlink() {
            return Err("refusing symlink goals.json".to_string());
        }
    }
    let parent = path.parent().unwrap();
    if let Ok(meta) = std::fs::symlink_metadata(parent) {
        if meta.file_type().is_symlink() {
            return Err("refusing symlink .openro dir".to_string());
        }
    }
    std::fs::create_dir_all(parent).map_err(|e| format!("create .openro dir: {e}"))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(parent, std::fs::Permissions::from_mode(0o700));
    }
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".goals.tmp.{}.{seq}", std::process::id()));
    let body = serde_json::to_string_pretty(&json!({ "goals": goals }))
        .map_err(|e| format!("serialize goals: {e}"))?;
    #[cfg(unix)]
    let open_res = {
        use std::os::unix::fs::OpenOptionsExt;
        std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&tmp)
    };
    #[cfg(not(unix))]
    let open_res = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp);
    let mut f = open_res.map_err(|e| format!("create temp goals file: {e}"))?;
    if let Err(e) = f.write_all(body.as_bytes()).and_then(|_| f.flush()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("write temp goals file: {e}"));
    }
    drop(f);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
    }
    std::fs::rename(&tmp, &path).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("rename goals.json: {e}")
    })
}

pub fn list_goals(project_id: &str, project_dir: &Path) -> Value {
    let goals = load_goals_vec(project_dir);
    json!({
        "ok": true,
        "project_id": project_id,
        "goals": goals,
    })
}

pub fn create_goal(project_dir: &Path, body: &Value) -> Result<StudioGoalCard, String> {
    let title = body
        .get("title")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "missing non-empty 'title'".to_string())?;
    let max_cycles = body
        .get("max_cycles")
        .and_then(Value::as_u64)
        .unwrap_or(10)
        .clamp(1, 100) as u32;
    let max_cost_usd = body
        .get("max_cost_usd")
        .and_then(Value::as_f64)
        .filter(|v| v.is_finite() && *v > 0.0)
        .unwrap_or(5.0)
        .clamp(0.01, 100.0);
    let critic_target = body
        .get("critic_target")
        .and_then(Value::as_f64)
        .filter(|v| v.is_finite())
        .unwrap_or(8.0)
        .clamp(1.0, 10.0);

    let (sightline_scan, overlaps_scan) = scan_scene_metrics(project_dir);
    let metrics = GoalMetrics {
        luau_errors: body
            .get("luau_errors")
            .and_then(Value::as_u64)
            .map(|n| n as usize)
            .unwrap_or_else(|| scan_luau_errors(project_dir)),
        sightline_studs: body
            .get("sightline_studs")
            .and_then(Value::as_f64)
            .unwrap_or(sightline_scan),
        aabb_overlaps: body
            .get("aabb_overlaps")
            .and_then(Value::as_u64)
            .map(|n| n as usize)
            .unwrap_or(overlaps_scan),
        critic_score: body
            .get("critic_score")
            .and_then(Value::as_f64)
            .unwrap_or(0.0),
        critic_target,
    };
    let (checks, finish_line_passed) = evaluate_checks(&metrics);
    let ts = now_ms();
    let mut goals = load_goals_vec(project_dir);
    let id = format!("goal-{}", goals.len() + 1);
    let card = StudioGoalCard {
        id,
        title: title.to_string(),
        status: if finish_line_passed {
            "achieved".to_string()
        } else {
            "running".to_string()
        },
        cycles: 0,
        max_cycles,
        cost_usd: 0.0,
        max_cost_usd,
        metrics,
        checks,
        finish_line_passed,
        created_at_ms: ts,
        updated_at_ms: ts,
        stop_reason: finish_line_passed.then(|| "Finish line already satisfied".to_string()),
    };
    goals.insert(0, card.clone());
    save_goals_vec(project_dir, &goals)?;
    Ok(card)
}

pub fn tick_goal(project_dir: &Path, goal_id: &str, body: &Value) -> Result<StudioGoalCard, String> {
    let mut goals = load_goals_vec(project_dir);
    let pos = goals
        .iter()
        .position(|g| g.id == goal_id)
        .ok_or_else(|| format!("unknown goal '{goal_id}'"))?;

    if goals[pos].status != "running" {
        return Err(format!(
            "goal '{}' is '{}' and cannot tick",
            goal_id, goals[pos].status
        ));
    }

    let cost_delta = body
        .get("cost_delta_usd")
        .and_then(Value::as_f64)
        .filter(|v| v.is_finite() && *v >= 0.0)
        .unwrap_or(0.05);

    let (sightline_scan, overlaps_scan) = scan_scene_metrics(project_dir);
    let prev = goals[pos].metrics.clone();
    let next_metrics = GoalMetrics {
        luau_errors: body
            .get("luau_errors")
            .and_then(Value::as_u64)
            .map(|n| n as usize)
            .unwrap_or_else(|| scan_luau_errors(project_dir)),
        sightline_studs: body
            .get("sightline_studs")
            .and_then(Value::as_f64)
            .unwrap_or(sightline_scan.max(prev.sightline_studs)),
        aabb_overlaps: body
            .get("aabb_overlaps")
            .and_then(Value::as_u64)
            .map(|n| n as usize)
            .unwrap_or(overlaps_scan),
        critic_score: body
            .get("critic_score")
            .and_then(Value::as_f64)
            .unwrap_or(prev.critic_score),
        critic_target: prev.critic_target,
    };
    let (checks, passed) = evaluate_checks(&next_metrics);

    let g = &mut goals[pos];
    g.cycles = g.cycles.saturating_add(1);
    g.cost_usd = ((g.cost_usd + cost_delta) * 10_000.0).round() / 10_000.0;
    g.metrics = next_metrics;
    g.checks = checks;
    g.finish_line_passed = passed;
    g.updated_at_ms = now_ms();

    if passed {
        g.status = "achieved".to_string();
        g.stop_reason = Some("All Studio finish lines passed".to_string());
    } else if g.cycles >= g.max_cycles || g.cost_usd >= g.max_cost_usd {
        g.status = "stopped_budget".to_string();
        g.stop_reason = Some(if g.cost_usd >= g.max_cost_usd {
            format!("Reached cost cap (${:.2})", g.max_cost_usd)
        } else {
            format!("Reached cycle cap ({})", g.max_cycles)
        });
    }

    let updated = g.clone();
    save_goals_vec(project_dir, &goals)?;
    Ok(updated)
}

pub fn stop_goal(
    project_dir: &Path,
    goal_id: &str,
    reason: Option<&str>,
) -> Result<StudioGoalCard, String> {
    let mut goals = load_goals_vec(project_dir);
    let pos = goals
        .iter()
        .position(|g| g.id == goal_id)
        .ok_or_else(|| format!("unknown goal '{goal_id}'"))?;
    let g = &mut goals[pos];
    if g.status == "running" {
        g.status = "stopped".to_string();
        g.updated_at_ms = now_ms();
        g.stop_reason = Some(
            reason
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .unwrap_or("Stopped by studio operator")
                .to_string(),
        );
    }
    let out = g.clone();
    save_goals_vec(project_dir, &goals)?;
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn goal_loop_achieves_finish_lines_and_respects_budget_caps() {
        let root = crate::config::scratch_root().join(format!("openro-goals-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();

        let g1 = create_goal(
            &root,
            &json!({ "title": "Ship Combat Arena", "max_cycles": 3, "max_cost_usd": 1.0, "critic_target": 8.0 }),
        )
        .unwrap();
        assert_eq!(g1.status, "running");
        assert!(!g1.finish_line_passed);

        let t1 = tick_goal(
            &root,
            &g1.id,
            &json!({ "luau_errors": 0, "sightline_studs": 42.0, "aabb_overlaps": 0, "critic_score": 8.5, "cost_delta_usd": 0.12 }),
        )
        .unwrap();
        assert_eq!(t1.status, "achieved");
        assert!(t1.finish_line_passed);

        // Budget cap check
        let g2 = create_goal(
            &root,
            &json!({ "title": "Budget Cap Test", "max_cycles": 2, "max_cost_usd": 1.0 }),
        )
        .unwrap();
        let _ = tick_goal(&root, &g2.id, &json!({ "critic_score": 4.0 })).unwrap();
        let t2 = tick_goal(&root, &g2.id, &json!({ "critic_score": 5.0 })).unwrap();
        assert_eq!(t2.status, "stopped_budget");

        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(root.join(GOALS_FILE_REL))
                .unwrap()
                .permissions()
                .mode()
                & 0o777;
            assert_eq!(mode, 0o600);
        }
        let _ = std::fs::remove_dir_all(&root);
    }
}
