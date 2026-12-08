//! Swarm default model contract: OpenCode Go, text-only JSON tool protocol, and
//! Antigravity stays an optional pick; Codex records migrate.

use openro_rs::model::OC_TEXT_ONLY_CONFIG;
use openro_rs::zengo::{self, Effort};

#[test]
fn swarm_default_is_opencode_go() {
    assert_eq!(zengo::SWARM_DEFAULT_PROVIDER, "opencode-go");
    assert_eq!(zengo::SWARM_DEFAULT_MODEL_ID, zengo::TARGET_MODEL_ID);
    assert_eq!(zengo::SWARM_DEFAULT_EFFORT, Effort::High);
    assert_eq!(zengo::SWARM_DEFAULT_EFFORT.as_str(), "high");
}

#[test]
fn legacy_records_migrate_to_the_swarm_default() {
    let go = ("opencode-go".to_string(), "hy4-flash-free".to_string());
    assert_eq!(zengo::migrate_legacy_swarm_model("", ""), go);
    assert_eq!(zengo::migrate_legacy_swarm_model("opencode-go", "hy4-flash-free"), go);
    assert_eq!(zengo::migrate_legacy_swarm_model("opencode-go", "gemini-3.8-flash-high"), go);
    assert_eq!(zengo::migrate_legacy_swarm_model("openai-codex", "gpt-6-luna"), go);
}

#[test]
fn explicit_non_legacy_choices_are_kept_as_saved() {
    assert_eq!(
        zengo::migrate_legacy_swarm_model("openai", "deepseek-v4.1-flash"),
        ("openai".to_string(), "deepseek-v4.1-flash".to_string())
    );
    // Antigravity is an optional choice again: an explicit pick is kept.
    assert_eq!(
        zengo::migrate_legacy_swarm_model("antigravity", "gemini-4-hydrogen-xhigh"),
        ("antigravity".to_string(), "gemini-4-hydrogen-xhigh".to_string())
    );
    assert_eq!(
        zengo::migrate_legacy_swarm_model("antigravity", ""),
        ("antigravity".to_string(), "gemini-4-hydrogen-high".to_string())
    );
    assert_eq!(
        zengo::migrate_legacy_swarm_model("openai", "gemini-2.5-flash"),
        ("openai".to_string(), "gemini-2.5-flash".to_string())
    );
}

#[test]
fn swarm_turns_run_a_text_only_agent_with_every_permission_denied() {
    assert!(OC_TEXT_ONLY_CONFIG.contains("\"openro-swarm\""), "bridge agent must be named");
    assert!(
        OC_TEXT_ONLY_CONFIG.contains("{ \"action\": \"*\", \"resource\": \"*\", \"effect\": \"deny\" }"),
        "the bridge agent must deny every action"
    );
    assert!(!OC_TEXT_ONLY_CONFIG.contains("\"allow\""), "no allow rule may appear in the text-only config");
    assert!(
        OC_TEXT_ONLY_CONFIG.contains("OpenRO host tools") && OC_TEXT_ONLY_CONFIG.contains("JSON protocol"),
        "bridge config must affirm OpenRO host JSON tool protocol instead of telling the model it has no tools"
    );
    assert!(
        !OC_TEXT_ONLY_CONFIG.contains("You have no tools"),
        "bridge config must not tell the model it has no tools"
    );
}

#[test]
fn roster_carried_default_model_id_is_not_treated_as_an_override() {
    assert!(zengo::is_swarm_default_model_id("hy4-flash-free"));
    assert!(zengo::is_swarm_default_model_id("opencode-go/hy4-flash-free"));
    assert!(zengo::is_swarm_default_model_id("hy4-flash-free#high"));
    assert!(!zengo::is_swarm_default_model_id("deepseek-v4.1-flash"));
}
