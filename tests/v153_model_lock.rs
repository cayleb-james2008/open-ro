//! v1.53.0 model lock: the Swarm runs on OpenAI gpt-6-luna through the owner's
//! Codex account (local OpenCode CLI), high effort. Every Swarm turn is text-only,
//! and no Antigravity, Gemini or retired OpenCode Go (hy4-flash-free) fallback survives.

use openro_rs::model::OC_TEXT_ONLY_CONFIG;
use openro_rs::zengo::{self, Effort};

const TEAMWORK: &str = include_str!("../src/teamwork.rs");

#[test]
fn swarm_default_is_openai_gpt_6_luna_high() {
    assert_eq!(zengo::SWARM_DEFAULT_PROVIDER, "openai-codex");
    assert_eq!(zengo::SWARM_DEFAULT_MODEL_ID, "gpt-6-luna");
    assert_eq!(zengo::SWARM_DEFAULT_EFFORT, Effort::High);
    assert_eq!(zengo::SWARM_DEFAULT_EFFORT.as_str(), "high");
}

#[test]
fn swarm_client_routes_through_the_codex_cli_and_is_labelled_openai_codex() {
    let client = zengo::swarm_default_client();
    assert_eq!(client.provider(), "openai-codex");
    assert_eq!(client.model_id(), "openai/gpt-6-luna");
}

#[test]
fn legacy_records_migrate_to_the_swarm_default() {
    let codex = ("openai-codex".to_string(), "gpt-6-luna".to_string());
    assert_eq!(zengo::migrate_legacy_swarm_model("antigravity", "gemini-4-hydrogen-high"), codex);
    assert_eq!(zengo::migrate_legacy_swarm_model("antigravity", ""), codex);
    assert_eq!(zengo::migrate_legacy_swarm_model("", ""), codex);
    assert_eq!(zengo::migrate_legacy_swarm_model("opencode-go", "hy4-flash-free"), codex);
    assert_eq!(zengo::migrate_legacy_swarm_model("opencode", "hy4-flash-free"), codex);
    assert_eq!(zengo::migrate_legacy_swarm_model("opencode-go", "gemini-3.8-flash-high"), codex);
}

#[test]
fn explicit_non_legacy_choices_are_kept_as_saved() {
    assert_eq!(
        zengo::migrate_legacy_swarm_model("openai", "deepseek-v4.1-flash"),
        ("openai".to_string(), "deepseek-v4.1-flash".to_string())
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
    assert!(zengo::is_swarm_default_model_id("gpt-6-luna"));
    assert!(zengo::is_swarm_default_model_id("openai/gpt-6-luna"));
    assert!(zengo::is_swarm_default_model_id("openai/gpt-6-luna#high"));
    assert!(!zengo::is_swarm_default_model_id("gemini-4-hydrogen-high"));
    assert!(!zengo::is_swarm_default_model_id("deepseek-v4.1-flash"));
}

#[test]
fn teamwork_has_no_antigravity_or_gemini_fallback() {
    assert!(!TEAMWORK.contains("AGY_DEFAULT_MODEL"), "Swarm must not fall back to the Gemini default");
    assert!(!TEAMWORK.contains("unwrap_or(\"antigravity\")"), "Swarm must not default to the Antigravity provider");
}
