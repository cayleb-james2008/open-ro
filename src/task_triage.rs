//! Fast calibrated Studio task triage (`POST /api/projects/:id/triage`).
//!
//! Routes incoming Studio requests into `fast_single_specialist`,
//! `full_9_dept_swarm`, or `visual_critic_only` with risk tier
//! (`auto_apply` vs `require_preview`) and calibrated confidence, abstaining
//! to a clarifying human prompt below the confidence threshold.

use serde::{Deserialize, Serialize};
use std::path::Path;

pub const DEFAULT_ABSTAIN_THRESHOLD: f64 = 0.65;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct TriageResult {
    pub route: String,
    pub risk_tier: String,
    pub confidence: f64,
    pub abstain: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub recommended_specialist: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub clarifying_prompt: Option<String>,
    pub reasons: Vec<String>,
}

pub fn triage_task(
    project_dir: Option<&Path>,
    task: &str,
    threshold_opt: Option<f64>,
) -> TriageResult {
    let threshold = threshold_opt
        .filter(|v| v.is_finite())
        .unwrap_or(DEFAULT_ABSTAIN_THRESHOLD)
        .clamp(0.3, 0.95);
    let clean = task.trim();
    let low = clean.to_ascii_lowercase();
    let words: Vec<&str> = clean.split_whitespace().collect();

    let high_risk = [
        "datastore",
        "processreceipt",
        "marketplaceservice",
        "publish",
        "opencloud",
        "delete",
        "wipe",
        "monetization",
        "robux",
        "gamepass",
    ]
    .iter()
    .any(|kw| low.contains(kw));
    let risk_tier = if high_risk {
        "require_preview"
    } else {
        "auto_apply"
    };

    // Ambiguous / underspecified prompt -> calibrate low confidence and abstain.
    let vague = words.len() < 3
        || matches!(
            low.as_str(),
            "fix it" | "make it better" | "improve game" | "update" | "do something" | "help"
        );
    if vague {
        return TriageResult {
            route: "fast_single_specialist".to_string(),
            risk_tier: "require_preview".to_string(),
            confidence: 0.42,
            abstain: 0.42 < threshold,
            recommended_specialist: None,
            clarifying_prompt: Some(
                "Please name the target system, script path, or visual area to change before dispatching Studio agents."
                    .to_string(),
            ),
            reasons: vec!["Prompt is too brief or ambiguous for confident routing.".to_string()],
        };
    }

    let is_visual_only = [
        "visual critique",
        "critic",
        "audit screenshot",
        "viewport",
        "sightline",
        "contrast",
        "check ui",
        "inspect scene",
        "visual audit",
    ]
    .iter()
    .any(|kw| low.contains(kw))
        && !["build", "create", "implement", "add ", "rewrite", "scaffold"]
            .iter()
            .any(|kw| low.contains(kw));

    if is_visual_only {
        let conf = 0.88;
        return TriageResult {
            route: "visual_critic_only".to_string(),
            risk_tier: risk_tier.to_string(),
            confidence: conf,
            abstain: conf < threshold,
            recommended_specialist: Some("critic".to_string()),
            clarifying_prompt: None,
            reasons: vec![
                "Read-only visual/spatial inspection request without code-authoring verbs."
                    .to_string(),
            ],
        };
    }

    let size = crate::swarm_default::classify_size(clean);
    let mut reasons = Vec::new();
    let has_scene = project_dir
        .map(|d| d.join("scene/scene_graph.json").is_file())
        .unwrap_or(false);
    if has_scene {
        reasons.push("Project already has scene/scene_graph.json baseline.".to_string());
    }

    if size == crate::swarm_default::TaskSize::FullStudio {
        let conf = if words.len() >= 6 { 0.90 } else { 0.79 };
        reasons.push("Multi-department game scope detected; dispatching 9-department swarm.".to_string());
        return TriageResult {
            route: "full_9_dept_swarm".to_string(),
            risk_tier: "require_preview".to_string(),
            confidence: conf,
            abstain: conf < threshold,
            recommended_specialist: Some("coordinator".to_string()),
            clarifying_prompt: (conf < threshold).then(|| {
                "Confirm the target genre and primary biome before starting full-studio production."
                    .to_string()
            }),
            reasons,
        };
    }

    let specialist = if low.contains("ui") || low.contains("hud") || low.contains("gui") {
        "ui"
    } else if low.contains("sound") || low.contains("sfx") || low.contains("music") {
        "audio"
    } else if low.contains("mesh") || low.contains("3d") || low.contains("model") {
        "sculptor"
    } else if low.contains("terrain") || low.contains("lighting") || low.contains("map") {
        "world"
    } else {
        "engineer"
    };

    let conf = if words.len() >= 5 { 0.86 } else { 0.74 };
    reasons.push(format!(
        "Scoped single-domain task; best handled directly by @{specialist}."
    ));
    TriageResult {
        route: "fast_single_specialist".to_string(),
        risk_tier: risk_tier.to_string(),
        confidence: conf,
        abstain: conf < threshold,
        recommended_specialist: Some(specialist.to_string()),
        clarifying_prompt: (conf < threshold).then(|| {
            "Confirm which Luau script or scene object should be updated.".to_string()
        }),
        reasons,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn calibrated_triage_routes_and_abstains_cleanly() {
        let vague = triage_task(None, "fix it", None);
        assert!(vague.abstain);
        assert!(vague.confidence < DEFAULT_ABSTAIN_THRESHOLD);
        assert!(vague.clarifying_prompt.is_some());

        let critic = triage_task(None, "Run visual critique on viewport sightline", None);
        assert_eq!(critic.route, "visual_critic_only");
        assert!(!critic.abstain);
        assert_eq!(critic.risk_tier, "auto_apply");

        let full = triage_task(
            None,
            "Build a full game with combat systems, UI design, and an in-game store",
            None,
        );
        assert_eq!(full.route, "full_9_dept_swarm");
        assert_eq!(full.risk_tier, "require_preview");

        let fast = triage_task(None, "Fix coin pickup debounce in ServerScriptService", None);
        assert_eq!(fast.route, "fast_single_specialist");
        assert_eq!(fast.recommended_specialist.as_deref(), Some("engineer"));
    }
}
