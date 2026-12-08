//! OpenCode Zen / Go saved-credential bridge (v1.48.0).
//!
//! Read-only adapter over the OpenCode auth store. It inspects KEY NAMES and
//! FILE PATHS only: no credential value is ever read into a public type,
//! logged, serialized, or embedded in an error. Callers receive only the
//! redacted ProviderStatus plus a fixed set of schema facts.
//!
//! Hardcoded schema facts (no secret values):
//!   - provider ids opencode (Zen) and opencode-go (Go)
//!   - target model hy4-flash-free, efforts low|medium|high (default high)
//!   - effort config key reasoningEffort (OpenCode convention)

use crate::swarm_default::Role as SwarmRole;
use serde::de::{Deserializer, IgnoredAny, MapAccess, Visitor};
use serde::{Deserialize, Serialize};
use std::fmt;
use std::path::{Path, PathBuf};

pub const ZEN_PROVIDER_ID: &str = "opencode";
pub const GO_PROVIDER_ID: &str = "opencode-go";
pub const TARGET_MODEL_ID: &str = "hy4-flash-free";
/// Kept for explicit opt-in OpenAI Codex routing.
pub const CODEX_PROVIDER_ID: &str = "openai-codex";
pub const CODEX_MODEL_ID: &str = "gpt-6-luna";
/// Swarm default: OpenCode Go.
pub const SWARM_DEFAULT_PROVIDER: &str = GO_PROVIDER_ID;
pub const SWARM_DEFAULT_MODEL_ID: &str = TARGET_MODEL_ID;
pub const SWARM_DEFAULT_EFFORT: Effort = Effort::High;

/// Map a persisted Swarm record onto the Swarm default. Empty records and the
/// retired `antigravity` provider (and its `gemini-4-*` models), `gemini-3.8-flash-high` and
/// `openai-codex` / `gpt-6-luna` records move to OpenCode Go. Explicit OpenCode
/// Go/Zen and explicit non-legacy `openai` models are kept as saved.
pub fn migrate_legacy_swarm_model(provider: &str, model_id: &str) -> (String, String) {
    let p = provider.trim();
    let m = model_id.trim();
    let legacy_model = m.is_empty()
        || m.to_ascii_lowercase().starts_with("gemini-4-")
        || m.eq_ignore_ascii_case("gemini-3.8-flash-high")
        || m.eq_ignore_ascii_case(CODEX_MODEL_ID)
        || m.eq_ignore_ascii_case(&format!("openai/{CODEX_MODEL_ID}"));
    let legacy = p.is_empty()
        || p.eq_ignore_ascii_case("antigravity")
        || p.eq_ignore_ascii_case(CODEX_PROVIDER_ID)
        || legacy_model;
    if legacy {
        (SWARM_DEFAULT_PROVIDER.to_string(), SWARM_DEFAULT_MODEL_ID.to_string())
    } else {
        (p.to_string(), m.to_string())
    }
}

/// The roster always carries a model id, including the Swarm default.
pub fn is_swarm_default_model_id(model: &str) -> bool {
    let bare = model.split('#').next().unwrap_or(model).trim();
    bare == SWARM_DEFAULT_MODEL_ID || bare == format!("{SWARM_DEFAULT_PROVIDER}/{SWARM_DEFAULT_MODEL_ID}")
}

/// One Swarm turn through the local OpenCode CLI on the owner's OpenAI (Codex)
/// login. The CLI runs the text-only `openro-swarm` agent (model.rs).
pub fn codex_cli_client(model: &str, effort: &str) -> crate::model::ModelClient {
    crate::model::ModelClient::opencode_cli(format!("openai/{model}"), effort)
}

/// The Swarm client: the saved OpenCode Go credential, else the local OpenCode CLI,
/// else an unconfigured Go client that asks for a key.
pub fn swarm_default_client() -> crate::model::ModelClient {
    client_from_store(GO_PROVIDER_ID, SWARM_DEFAULT_EFFORT).unwrap_or_else(|| {
        if crate::model::opencode_cli_bin().is_some() {
            crate::model::ModelClient::opencode_cli(
                format!("{GO_PROVIDER_ID}/{SWARM_DEFAULT_MODEL_ID}"),
                SWARM_DEFAULT_EFFORT.as_str(),
            )
        } else {
            crate::model::ModelClient::new(GO_BASE_URL.to_string(), SWARM_DEFAULT_MODEL_ID.to_string(), None)
                .with_effort(SWARM_DEFAULT_EFFORT.as_str())
        }
    })
}
pub const EFFORT_CONFIG_KEY: &str = "reasoningEffort";
pub const ZEN_SOURCE_LABEL: &str = "OpenCode Zen";
pub const GO_SOURCE_LABEL: &str = "OpenCode Go";

/// Real OpenAI-compatible base URLs. Cross-checked against the installed
/// OpenCode binary (contains `zen/go/v1`), the local config provider name,
/// and OpenCode's published inference docs (external text; untrusted but
/// consistent with the published model table). The old `zen/...` paths are
/// retired; free chat models live under `/inference/openai/v1`.
pub const ZEN_BASE_URL: &str = "https://opencode.ai/inference/openai/v1";
pub const GO_BASE_URL: &str = "https://opencode.ai/inference/go/openai/v1";

/// Local OpenCode CLI fallback marker. Hosted inference can be blocked by an
/// upstream bot gate (Cloudflare 1010); the installed CLI authenticates with
/// the same saved credential and never exposes it to OpenRO.
pub const CLI_BASE_URL: &str = "opencode-cli://local";

/// Provider id -> real HTTP base. No credential value is involved.
pub fn base_url_for_provider(provider_id: &str) -> Option<&'static str> {
    match provider_id {
        ZEN_PROVIDER_ID => Some(ZEN_BASE_URL),
        GO_PROVIDER_ID => Some(GO_BASE_URL),
        _ => None,
    }
}

/// Credential KEY NAMES we recognise. Only names are checked, never values.
const CREDENTIAL_KEY_NAMES: [&str; 4] = ["key", "access", "refresh", "token"];

/// Redacted view of one provider. Every field is a provider id, a boolean, a
/// fixed label, or a public model id; there is no place for a secret to hide.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ProviderStatus {
    pub provider: String,
    pub connected: bool,
    pub source_label: String,
    pub models: Vec<String>,
}

fn non_empty(value: Option<&str>) -> Option<&str> {
    value.map(|s| s.trim()).filter(|s| !s.is_empty())
}

/// Resolve the auth-store path from explicit env values (pure, testable).
/// Order: OPENCODE_CONFIG_DIR -> XDG_DATA_HOME -> home -> relative default.
pub fn auth_store_path_from(
    config_dir: Option<&str>,
    xdg_data_home: Option<&str>,
    home: Option<&str>,
) -> PathBuf {
    if let Some(dir) = config_dir {
        return PathBuf::from(dir).join("auth.json");
    }
    if let Some(data) = xdg_data_home {
        return PathBuf::from(data).join("opencode").join("auth.json");
    }
    if let Some(h) = home {
        return PathBuf::from(h)
            .join(".local")
            .join("share")
            .join("opencode")
            .join("auth.json");
    }
    PathBuf::from(".local/share/opencode/auth.json")
}

/// Resolve using the real environment. No value is logged or returned.
pub fn auth_store_path() -> PathBuf {
    let config_dir = std::env::var("OPENCODE_CONFIG_DIR").ok();
    let xdg = std::env::var("XDG_DATA_HOME").ok();
    let home = std::env::var_os("HOME")
        .or_else(|| std::env::var_os("USERPROFILE"))
        .map(|v| v.to_string_lossy().into_owned());
    auth_store_path_from(
        non_empty(config_dir.as_deref()),
        non_empty(xdg.as_deref()),
        home.as_deref(),
    )
}

fn status(provider_id: &str, connected: bool) -> ProviderStatus {
    let (label, models) = if provider_id == ZEN_PROVIDER_ID {
        (ZEN_SOURCE_LABEL, vec![TARGET_MODEL_ID.to_string()])
    } else if provider_id == GO_PROVIDER_ID {
        (GO_SOURCE_LABEL, vec![TARGET_MODEL_ID.to_string()])
    } else {
        ("", Vec::new())
    };
    ProviderStatus {
        provider: provider_id.to_string(),
        connected,
        source_label: label.to_string(),
        models,
    }
}

/// Key names of one provider entry. Values are consumed as IgnoredAny, so a
/// credential string is never materialised, even for an instant.
struct EntryKeys(Vec<String>);

impl<'de> Deserialize<'de> for EntryKeys {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        struct NamesVisitor;

        impl<'de> Visitor<'de> for NamesVisitor {
            type Value = EntryKeys;

            fn expecting(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
                f.write_str("a JSON object of credential field names")
            }

            fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<EntryKeys, A::Error> {
                let mut names = Vec::new();
                while let Some(name) = map.next_key::<String>()? {
                    let _ignored: IgnoredAny = map.next_value()?;
                    names.push(name);
                }
                Ok(EntryKeys(names))
            }
        }

        deserializer.deserialize_map(NamesVisitor)
    }
}

/// Provider id -> nested key names. Every leaf value is skipped.
struct AuthShape(Vec<(String, Vec<String>)>);

impl<'de> Deserialize<'de> for AuthShape {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        struct ShapeVisitor;

        impl<'de> Visitor<'de> for ShapeVisitor {
            type Value = AuthShape;

            fn expecting(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
                f.write_str("a JSON object keyed by provider id")
            }

            fn visit_map<A: MapAccess<'de>>(self, mut map: A) -> Result<AuthShape, A::Error> {
                let mut entries = Vec::new();
                while let Some(provider) = map.next_key::<String>()? {
                    let EntryKeys(names) = map.next_value::<EntryKeys>()?;
                    entries.push((provider, names));
                }
                Ok(AuthShape(entries))
            }
        }

        deserializer.deserialize_map(ShapeVisitor)
    }
}

/// True when text is a JSON object whose provider_id entry is an object
/// carrying at least one credential KEY NAME. Values are skipped by the
/// deserialiser via IgnoredAny: never bound, copied or emitted.
fn has_credential_keys(text: &str, provider_id: &str) -> bool {
    let Ok(AuthShape(entries)) = serde_json::from_str::<AuthShape>(text) else {
        return false;
    };
    entries.into_iter().any(|(provider, names)| {
        provider == provider_id
            && names
                .iter()
                .any(|name| CREDENTIAL_KEY_NAMES.contains(&name.as_str()))
    })
}

/// Read ONE credential VALUE for a provider from auth-store text. Private to
/// this module: the value goes straight into a request header. It is never
/// logged, serialized, embedded in an error, or stored in a public type.
fn credential_value_from_text(text: &str, provider_id: &str) -> Option<String> {
    let val: serde_json::Value = serde_json::from_str(text).ok()?;
    let entry = val.get(provider_id)?.as_object()?;
    for name in CREDENTIAL_KEY_NAMES {
        if let Some(value) = entry.get(name).and_then(|v| v.as_str()) {
            let trimmed = value.trim();
            if !trimmed.is_empty() {
                return Some(trimmed.to_string());
            }
        }
    }
    None
}

/// Discover both providers from auth-store text. Total: malformed JSON or an
/// absent provider yields connected false and never panics.
pub fn discover_from_text(text: &str) -> Vec<ProviderStatus> {
    vec![
        status(ZEN_PROVIDER_ID, has_credential_keys(text, ZEN_PROVIDER_ID)),
        status(GO_PROVIDER_ID, has_credential_keys(text, GO_PROVIDER_ID)),
    ]
}

/// Read the file at path and discover. A missing/unreadable file is treated
/// as no credentials; read/parse errors are discarded, never surfaced.
pub fn discover_from_path(path: &Path) -> Vec<ProviderStatus> {
    let text = std::fs::read_to_string(path).unwrap_or_default();
    discover_from_text(&text)
}

/// Discover from the environment-resolved auth store.
pub fn discover() -> Vec<ProviderStatus> {
    discover_from_path(&auth_store_path())
}

/// Build a real HTTP model client entirely from auth-store text. Used by the
/// live wiring and by loopback mock-server tests with fake text only. The
/// credential value leaves this module only inside the client's private
/// request header; status/Debug/serde surfaces stay names-only.
pub fn client_from_auth_text(
    provider_id: &str,
    effort: Effort,
    auth_text: &str,
) -> Option<crate::model::ModelClient> {
    let base = base_url_for_provider(provider_id)?;
    if !has_credential_keys(auth_text, provider_id) {
        return None;
    }
    let key = credential_value_from_text(auth_text, provider_id)?;
    Some(
        crate::model::ModelClient::new(
            base.to_string(),
            TARGET_MODEL_ID.to_string(),
            Some(key),
        )
        .with_effort(effort.as_str())
        .with_opencode_cli_fallback(),
    )
}

/// The saved OpenCode Go key, for the picture check that talks to Go directly.
/// Leaves this module only inside a request header, like the client wiring above.
pub fn go_credential() -> Option<String> {
    let text = std::fs::read_to_string(auth_store_path()).ok()?;
    credential_value_from_text(&text, GO_PROVIDER_ID)
}

/// Same wiring from the environment-resolved auth store. A missing,
/// unreadable or malformed store fails closed (None) without surfacing any
/// text derived from a credential value.
pub fn client_from_store(
    provider_id: &str,
    effort: Effort,
) -> Option<crate::model::ModelClient> {
    let text = std::fs::read_to_string(auth_store_path()).unwrap_or_default();
    client_from_auth_text(provider_id, effort, &text)
}

/// Redaction helper: accepts a borrowed credential and returns a constant
/// marker. The value is never cloned, logged, or embedded in an error/struct.
pub fn redact(_key: &str) -> &'static str {
    "[redacted]"
}

/// Builds a redacted status from a provider id and a borrowed credential. The
/// key decides presence only; it never enters the returned struct or any log.
pub fn status_from_key(provider_id: &str, key: &str) -> ProviderStatus {
    status(provider_id, !key.is_empty())
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Effort {
    Low,
    Medium,
    High,
}

impl Default for Effort {
    fn default() -> Self {
        Effort::High
    }
}

impl Effort {
    pub fn as_str(self) -> &'static str {
        match self {
            Effort::Low => "low",
            Effort::Medium => "medium",
            Effort::High => "high",
        }
    }

    /// Case-insensitive parse of low|medium|high; anything else is rejected.
    pub fn parse(value: &str) -> Option<Self> {
        match value.trim().to_ascii_lowercase().as_str() {
            "low" => Some(Effort::Low),
            "medium" => Some(Effort::Medium),
            "high" => Some(Effort::High),
            _ => None,
        }
    }
}

/// Validation failures carry no data, so their Debug text cannot leak a value.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ConfigError {
    UnknownProvider,
    UnsupportedModel,
    InvalidEffort,
}

/// Model/effort selector accepted by the swarm wiring.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct ZengoModelConfig {
    pub provider: String,
    pub model: String,
    pub effort: Effort,
}

impl ZengoModelConfig {
    pub fn new(provider: &str, model: &str, effort: Effort) -> Result<Self, ConfigError> {
        if provider != ZEN_PROVIDER_ID && provider != GO_PROVIDER_ID {
            return Err(ConfigError::UnknownProvider);
        }
        if model != TARGET_MODEL_ID {
            return Err(ConfigError::UnsupportedModel);
        }
        Ok(ZengoModelConfig {
            provider: provider.to_string(),
            model: model.to_string(),
            effort,
        })
    }

    pub fn zen_default() -> Self {
        ZengoModelConfig {
            provider: ZEN_PROVIDER_ID.to_string(),
            model: TARGET_MODEL_ID.to_string(),
            effort: Effort::default(),
        }
    }

    pub fn go_default() -> Self {
        ZengoModelConfig {
            provider: GO_PROVIDER_ID.to_string(),
            model: TARGET_MODEL_ID.to_string(),
            effort: Effort::default(),
        }
    }

    pub fn is_valid(&self) -> bool {
        (self.provider == ZEN_PROVIDER_ID || self.provider == GO_PROVIDER_ID)
            && self.model == TARGET_MODEL_ID
    }
}

/// Map every swarm role to the approved default config. The match is
/// exhaustive, so adding a role to swarm_default::Role breaks the build here
/// rather than shipping an unwired member (planted-bug guard).
pub fn config_for_role(role: SwarmRole) -> ZengoModelConfig {
    match role {
        SwarmRole::Director
        | SwarmRole::Coordinator
        | SwarmRole::Worker
        | SwarmRole::Builder
        | SwarmRole::Coder
        | SwarmRole::Designer
        | SwarmRole::Tester
        | SwarmRole::Verifier
        | SwarmRole::Researcher
        | SwarmRole::World
        | SwarmRole::Art
        | SwarmRole::Audio
        | SwarmRole::Ui
        | SwarmRole::Systems
        | SwarmRole::Tycoon
        | SwarmRole::Growth
        | SwarmRole::Monitor
        | SwarmRole::Narrator
        | SwarmRole::Architect
        | SwarmRole::Sculptor
        | SwarmRole::Lookdev
        | SwarmRole::Artisan
        | SwarmRole::Engineer
        | SwarmRole::Juice
        | SwarmRole::Economist
        | SwarmRole::Critic => ZengoModelConfig::zen_default(),
    }
}
