//! v1.40.0 — cold verification of the pure end-to-end dashboard engine.
//! The module is included by path so this test compiles before the lead wires
//! the pub mod e2e_dashboard line into src/lib.rs.

#[path = "../src/e2e_dashboard.rs"]
mod e2e_dashboard;

use e2e_dashboard::{
    handle_dashboard_action, inputs_from_json, next_actions, product_consistency_checks,
    score_readiness, store_metadata_brief, CheckStatus, ReadinessInputs, DIMENSION_DENOMINATOR,
    DIMENSION_KEYS, TOTAL_DENOMINATOR,
};
use serde_json::{json, Value};

const UI: [&str; 5] = [
    "ui_copy_clear",
    "ui_hit_targets",
    "ui_taste_match",
    "ui_contrast",
    "ui_evidence",
];
const D3: [&str; 5] = ["mesh_audit", "turntable", "scene_lighting", "asset_ids", "visual_evidence"];
const PLAYTEST: [&str; 5] = [
    "luau_prover",
    "sandbox_journey",
    "live_studio",
    "receipt_idempotency",
    "log_health",
];
const MONEY: [&str; 5] = [
    "product_ids",
    "price_approval",
    "receipt_handler",
    "retention",
    "store_brief",
];
const MARKET: [&str; 5] = [
    "taste_dna",
    "market_research",
    "title_description",
    "asset_approval",
    "publish_channel",
];

fn ids_for(dim: &str) -> &'static [&'static str; 5] {
    match dim {
        "ui" => &UI,
        "3d" => &D3,
        "playtest" => &PLAYTEST,
        "monetization" => &MONEY,
        _ => &MARKET,
    }
}

fn all_checks(status: &str) -> Vec<Value> {
    let mut out = Vec::with_capacity(25);
    for dim in DIMENSION_KEYS {
        for id in ids_for(dim) {
            out.push(json!({
                "dimension": dim,
                "id": id,
                "status": status,
                "evidence": [format!("checked {dim}/{id}")],
            }));
        }
    }
    out
}

fn inputs_with(checks: Vec<Value>) -> ReadinessInputs {
    inputs_from_json(&json!({"project": "v140-fixture", "checks": checks})).unwrap()
}

fn eight_private_products() -> Vec<Value> {
    (1..=8)
        .map(|i| {
            json!({
                "key": format!("product_{i}"),
                "isForSale": false,
                "priceApproved": false,
            })
        })
        .collect()
}

#[test]
fn fixed_denominator_fewer_defects_cannot_lower_the_score() {
    let full = score_readiness(&inputs_with(all_checks("pass")));
    assert_eq!(full.score, 100);
    assert_eq!(full.earned, TOTAL_DENOMINATOR);
    assert_eq!(full.denominator, TOTAL_DENOMINATOR);
    assert!(full.dimensions.iter().all(|d| d.denominator == DIMENSION_DENOMINATOR));

    let mut fewer = all_checks("pass");
    fewer.pop();
    let missing_one = score_readiness(&inputs_with(fewer.clone()));
    assert_eq!(missing_one.score, 96);
    assert_eq!(missing_one.denominator, TOTAL_DENOMINATOR);
    assert_eq!(missing_one.dimensions.len(), 5);

    let mut extra = fewer.clone();
    extra.push(json!({"dimension": "ui", "id": "invented_extra", "status": "pass"}));
    let with_extra = score_readiness(&inputs_with(extra));
    assert_eq!(with_extra.score, missing_one.score);
    assert_eq!(with_extra.denominator, TOTAL_DENOMINATOR);
    assert_eq!(with_extra.unscored_checks.len(), 1);
}

#[test]
fn added_passes_are_monotonic() {
    let mut checks = all_checks("block");
    let mut previous = score_readiness(&inputs_with(checks.clone())).score;
    assert_eq!(previous, 0);
    for i in 0..checks.len() {
        checks[i]["status"] = json!("pass");
        let now = score_readiness(&inputs_with(checks.clone())).score;
        assert!(now >= previous, "score dropped after pass {i}: {previous} -> {now}");
        previous = now;
    }
    assert_eq!(previous, 100);

    let mut duplicate = checks.clone();
    duplicate.push(checks[0].clone());
    assert_eq!(score_readiness(&inputs_with(duplicate)).score, 100);
}

#[test]
fn unknown_is_never_a_pass() {
    let report = score_readiness(&inputs_with(all_checks("unknown")));
    assert_eq!(report.score, 0);
    assert_eq!(report.earned, 0);
    assert_eq!(report.status, CheckStatus::Unknown);
    assert!(!report.ready);
    assert_eq!(report.grade, "F");
    for dim in &report.dimensions {
        assert_eq!(dim.status, CheckStatus::Unknown);
        assert_eq!(dim.passed, 0);
    }

    let mut mostly_passing = all_checks("pass");
    mostly_passing[0]["status"] = json!("unknown");
    let partial = score_readiness(&inputs_with(mostly_passing));
    assert_eq!(partial.dimensions[0].status, CheckStatus::Warn);
    assert_eq!(partial.dimensions[0].passed, 4);
    assert_eq!(partial.score, 96);
    assert!(!partial.ready, "one unknown must never make the project ship-ready");
}

#[test]
fn empty_input_reports_unknown_not_green() {
    let report = score_readiness(&ReadinessInputs::default());
    assert_eq!(report.score, 0);
    assert_eq!(report.grade, "F");
    assert!(!report.ready);
    assert_eq!(report.dimensions.len(), 5);
    assert!(report.dimensions.iter().all(|d| {
        d.status == CheckStatus::Unknown && d.evidence.is_empty() && d.checks.len() == 5
    }));
    assert_eq!(next_actions(&report).len(), 25);

    let status = handle_dashboard_action("status", &json!({})).unwrap();
    assert_eq!(status["ok"], true);
    assert_eq!(status["score"], 0);
    assert_eq!(status["consistency"].as_array().unwrap().len(), 6);
}

#[test]
fn all_blocked_input_scores_zero_and_ranks_every_blocker() {
    let report = score_readiness(&inputs_with(all_checks("block")));
    assert_eq!(report.score, 0);
    assert_eq!(report.status, CheckStatus::Block);
    assert_eq!(report.grade, "F");
    assert!(!report.ready);
    let actions = next_actions(&report);
    assert_eq!(actions.len(), 25);
    assert!(actions.iter().all(|a| a.priority == 3));
    assert_eq!(actions.first().unwrap().rank, 1);
    assert_eq!(actions.last().unwrap().rank, 25);
}

#[test]
fn planted_bug_unknown_counted_as_pass_is_caught() {
    // Deliberately buggy scorer from the regression: denominator = supplied checks,
    // Unknown treated as a pass. It must produce a false green that this suite rejects.
    fn buggy_unknown_as_pass(checks: &[Value]) -> u32 {
        let passed = checks
            .iter()
            .filter(|c| {
                matches!(c["status"].as_str(), Some("pass") | Some("unknown"))
            })
            .count();
        (passed as u32 * 100) / checks.len().max(1) as u32
    }

    let checks = all_checks("unknown");
    let buggy_score = buggy_unknown_as_pass(&checks);
    let report = score_readiness(&inputs_with(checks));
    assert_eq!(buggy_score, 100, "planted bug must produce a false green");
    assert_eq!(report.score, 0, "correct engine must score zero");
    assert_ne!(
        buggy_score, report.score,
        "invariant must fail when Unknown is counted as a pass"
    );
    assert!(!report.ready, "invariant must fail when Unknown counts toward ready");
}

#[test]
fn store_metadata_brief_is_deterministic_and_secret_free() {
    let body = json!({
        "project": "alpha",
        "checks": [{
            "dimension": "ui",
            "id": "ui_copy_clear",
            "status": "pass",
            "evidence": ["api_key=sk-LEAK123 Bearer eyJhbGciOiSECRET"]
        }],
        "tokens": {
            "title": "Neon Circuit",
            "niche": "racing",
            "api_key": "sk-SUPERSECRET987"
        },
        "taste_dna": {
            "color": {"accent": "#AABBCC", "ink": "#010203"},
            "typography": {"display_font": "Geist"}
        },
        "approved_assets": [
            {"name": "icon.png"},
            {"name": "thumb-1.png"},
            {"name": "thumb-2.png"}
        ],
        "products": eight_private_products(),
        "private_test": true
    });
    let inputs = inputs_from_json(&body).unwrap();
    let brief = store_metadata_brief(&inputs);
    assert_eq!(brief, store_metadata_brief(&inputs), "brief must be deterministic");

    let rendered = brief.to_string();
    for needle in ["sk-LEAK123", "sk-SUPERSECRET987", "eyJhbGciOiSECRET", "Bearer"] {
        assert!(!rendered.contains(needle), "brief leaked {needle}");
    }
    assert_eq!(brief["title_variants"].as_array().unwrap().len(), 3);
    assert!(brief["short_description"].as_str().unwrap().chars().count() <= 140);
    assert_eq!(brief["thumbnail_briefs"].as_array().unwrap().len(), 3);
    assert_eq!(brief["icon_brief"]["size"], "512x512");
    assert_eq!(brief["approved_asset_count"], 3);

    let report = score_readiness(&inputs);
    let report_text = serde_json::to_string(&report).unwrap();
    for needle in ["sk-LEAK123", "sk-SUPERSECRET987", "eyJhbGciOiSECRET"] {
        assert!(!report_text.contains(needle), "report leaked {needle}");
    }
    assert_eq!(report.dimensions[0].evidence.len(), 1);
    assert!(report.dimensions[0].evidence[0].contains("[redacted]"));
}

#[test]
fn product_consistency_guards_eight_private_products() {
    let mut inputs = inputs_from_json(&json!({
        "project": "private-test",
        "approved_assets": [{"name": "icon.png"}, {"name": "thumb.png"}],
        "taste_dna": {"color": {"accent": "#AABBCC"}},
        "products": eight_private_products(),
        "private_test": true
    }))
    .unwrap();

    let checks = product_consistency_checks(&inputs);
    assert_eq!(checks.len(), 6);
    assert!(checks.iter().all(|c| c.status == CheckStatus::Pass));

    inputs.products[3]["isForSale"] = json!(true);
    let checks = product_consistency_checks(&inputs);
    assert_eq!(checks[1].id, "private_test_off_sale");
    assert_eq!(checks[1].status, CheckStatus::Block);
    assert!(checks[1].evidence[0].contains("1 for sale"));
}

#[test]
fn action_router_exposes_status_grade_and_next_actions() {
    let body = json!({
        "project": "router",
        "checks": [
            {"dimension": "ui", "id": "ui_copy_clear", "status": "pass"},
            {"dimension": "playtest", "id": "luau_prover", "status": "block"},
            {"dimension": "marketing", "id": "market_research", "status": "warn"}
        ]
    });
    let status = handle_dashboard_action("status", &body).unwrap();
    assert_eq!(status["schema"], "openro.e2e_readiness.v1");
    assert_eq!(status["dimensions"].as_array().unwrap().len(), 5);
    assert!(status["store"].is_object());

    let grade = handle_dashboard_action("grade", &body).unwrap();
    assert_eq!(grade["score"], 6);
    assert_eq!(grade["status"], "block");

    let actions = handle_dashboard_action("next-actions", &body).unwrap();
    assert_eq!(actions["count"], 24);
    assert_eq!(actions["actions"][0]["priority"], 3);
    assert!(actions["actions"][0]["hint"].as_str().unwrap().len() > 10);

    assert!(handle_dashboard_action("publish", &body).is_err());
    assert!(handle_dashboard_action("grade", &json!({"checks": [{"dimension": "ui"}]})).is_err());
}
