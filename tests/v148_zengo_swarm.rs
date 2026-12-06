//! v1.48.0 Zen/Go bridge tests. Every credential below is an obvious fake;
//! no real auth store is read. Compile-ready against Rust 2021.

use openro_rs::swarm_default::Role;
use openro_rs::zengo::*;
use std::path::{Path, PathBuf};

const FAKE_KEY: &str = "FAKE_KEY_DO_NOT_USE";
const FAKE_ACCESS: &str = "FAKE_ACCESS_DO_NOT_USE";
const FAKE_REFRESH: &str = "FAKE_REFRESH_DO_NOT_USE";
const SECRET_NAMES: [&str; 5] = ["key", "access", "refresh", "token", "cookie"];

const VALID_AUTH: &str = r#"{
  "opencode": { "type": "api", "key": "FAKE_KEY_DO_NOT_USE" },
  "opencode-go": {
    "type": "oauth",
    "access": "FAKE_ACCESS_DO_NOT_USE",
    "refresh": "FAKE_REFRESH_DO_NOT_USE",
    "expires": 4102444800
  }
}"#;

/// Planted-bug guard: if any public type ever gains a field named key,
/// access, refresh, token or cookie, its Debug text changes and this
/// assertion fails. Safe to print: the text under test is only Debug output.
fn assert_no_secret_names<T: std::fmt::Debug>(label: &str, value: &T) {
    let dbg = format!("{:?}", value).to_ascii_lowercase();
    for needle in SECRET_NAMES {
        assert!(
            !dbg.contains(needle),
            "{label} Debug exposed secret-like field name {needle:?}: {dbg}"
        );
    }
}

#[test]
fn debug_output_has_no_secret_field_names() {
    let found = discover_from_text(VALID_AUTH);
    assert_no_secret_names("ProviderStatus(zen)", &found[0]);
    assert_no_secret_names("ProviderStatus(go)", &found[1]);
    assert_no_secret_names("ZengoModelConfig", &ZengoModelConfig::zen_default());
    assert_no_secret_names("Effort", &Effort::High);
    assert_no_secret_names("ConfigError", &ConfigError::InvalidEffort);
}

#[test]
fn serde_output_has_no_secret_values_or_field_names() {
    let status = discover_from_text(VALID_AUTH).remove(0);
    assert!(status.connected);
    let json = serde_json::to_string(&status).expect("serialize ProviderStatus");
    for needle in [
        FAKE_KEY,
        FAKE_ACCESS,
        FAKE_REFRESH,
        "\"key\"",
        "\"access\"",
        "\"refresh\"",
        "\"token\"",
        "\"cookie\"",
    ] {
        assert!(
            !json.contains(needle),
            "serialized ProviderStatus leaked {needle:?}: {json}"
        );
    }
    let back: ProviderStatus = serde_json::from_str(&json).expect("roundtrip ProviderStatus");
    assert_eq!(back, status);
}

#[test]
fn redact_never_embeds_the_key() {
    let marker = redact(FAKE_KEY);
    assert_eq!(marker, "[redacted]");
    assert!(!marker.contains(FAKE_KEY));
    let status = status_from_key(ZEN_PROVIDER_ID, FAKE_KEY);
    assert!(status.connected);
    assert_no_secret_names("status_from_key", &status);
    let json = serde_json::to_string(&status).expect("serialize");
    assert!(!json.contains(FAKE_KEY));
}

#[test]
fn discover_missing_file_is_disconnected() {
    let missing: PathBuf = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("tests")
        .join("v148_definitely_missing_auth.json");
    assert!(!missing.exists(), "fixture path must not exist");
    let found = discover_from_path(&missing);
    assert_eq!(found.len(), 2);
    assert_eq!(found[0].provider, ZEN_PROVIDER_ID);
    assert_eq!(found[1].provider, GO_PROVIDER_ID);
    assert!(!found[0].connected);
    assert!(!found[1].connected);
    assert_eq!(found[0].models, vec![TARGET_MODEL_ID.to_string()]);
    assert_eq!(found[1].models, vec![TARGET_MODEL_ID.to_string()]);
}

#[test]
fn discover_malformed_json_is_disconnected() {
    for text in ["{ not json", "", "[]", "null", "42"] {
        let found = discover_from_text(text);
        assert!(found.iter().all(|s| !s.connected), "input {text:?}");
        assert_eq!(found.len(), 2);
    }
}

#[test]
fn discover_schema_fixture() {
    let both = discover_from_text(VALID_AUTH);
    assert_eq!(both[0].provider, ZEN_PROVIDER_ID);
    assert_eq!(both[0].source_label, ZEN_SOURCE_LABEL);
    assert!(both[0].connected);
    assert_eq!(both[1].provider, GO_PROVIDER_ID);
    assert_eq!(both[1].source_label, GO_SOURCE_LABEL);
    assert!(both[1].connected);

    let zen_only = discover_from_text(r#"{"opencode":{"type":"api","key":"FAKE_KEY_DO_NOT_USE"}}"#);
    assert!(zen_only[0].connected);
    assert!(!zen_only[1].connected);

    let empty_entry = discover_from_text(r#"{"opencode":{"type":"api"}}"#);
    assert!(!empty_entry[0].connected, "no credential key name -> disconnected");

    let wrong_shape = discover_from_text(r#"{"opencode":"FAKE_KEY_DO_NOT_USE"}"#);
    assert!(!wrong_shape[0].connected, "provider must be an object");
}

#[test]
fn auth_path_resolution_order() {
    assert_eq!(
        auth_store_path_from(Some("/custom/config"), Some("/xdg/data"), Some("/home/dev")),
        Path::new("/custom/config/auth.json")
    );
    assert_eq!(
        auth_store_path_from(None, Some("/xdg/data"), Some("/home/dev")),
        Path::new("/xdg/data/opencode/auth.json")
    );
    assert_eq!(
        auth_store_path_from(None, None, Some("/home/dev")),
        Path::new("/home/dev/.local/share/opencode/auth.json")
    );
    assert_eq!(
        auth_store_path_from(None, None, None),
        Path::new(".local/share/opencode/auth.json")
    );
}

#[test]
fn effort_parse_accepts_known_rejects_unknown() {
    assert_eq!(Effort::parse("low"), Some(Effort::Low));
    assert_eq!(Effort::parse("MEDIUM"), Some(Effort::Medium));
    assert_eq!(Effort::parse(" high "), Some(Effort::High));
    assert_eq!(Effort::parse("extreme"), None);
    assert_eq!(Effort::parse(""), None);
    assert_eq!(Effort::default(), Effort::High);
    assert_eq!(Effort::High.as_str(), "high");
    assert_eq!(Effort::Low.as_str(), "low");
    assert_eq!(Effort::Medium.as_str(), "medium");
    assert_eq!(EFFORT_CONFIG_KEY, "reasoningEffort");
}

#[test]
fn model_config_validation() {
    assert!(ZengoModelConfig::new(ZEN_PROVIDER_ID, TARGET_MODEL_ID, Effort::High).is_ok());
    assert!(ZengoModelConfig::new(GO_PROVIDER_ID, TARGET_MODEL_ID, Effort::Low).is_ok());
    assert_eq!(
        ZengoModelConfig::new("unknown-provider", TARGET_MODEL_ID, Effort::High),
        Err(ConfigError::UnknownProvider)
    );
    assert_eq!(
        ZengoModelConfig::new(ZEN_PROVIDER_ID, "other-model", Effort::High),
        Err(ConfigError::UnsupportedModel)
    );
    assert!(ZengoModelConfig::zen_default().is_valid());
    assert!(ZengoModelConfig::go_default().is_valid());
    assert_eq!(ZengoModelConfig::zen_default().effort, Effort::High);
    assert!(serde_json::from_str::<ZengoModelConfig>(
        r#"{"provider":"opencode","model":"hy4-flash-free","effort":"extreme"}"#
    )
    .is_err());
}

#[test]
fn role_config_coverage_all_eight() {
    let roles = [
        Role::Director,
        Role::Builder,
        Role::Coder,
        Role::Designer,
        Role::Tester,
        Role::Tycoon,
        Role::Growth,
        Role::Monitor,
    ];
    for role in roles {
        let config = config_for_role(role);
        assert_eq!(config.provider, ZEN_PROVIDER_ID);
        assert_eq!(config.model, TARGET_MODEL_ID);
        assert_eq!(config.effort, Effort::High);
        assert!(config.is_valid());
        assert_no_secret_names("role config", &config);
    }
    for role in [Role::Worker, Role::Narrator] {
        assert!(config_for_role(role).is_valid());
    }
}
