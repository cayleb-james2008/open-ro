//! Model client: OpenAI-shaped `POST {base}/chat/completions`.
//!
//! Loopback OpenAI-compatible gateways (`127.0.0.1`, `localhost`, `[::1]`) work
//! without a bearer API key. When `OPENRO_MODEL_BASE_URL` and
//! `OPENRO_MODEL_API_KEY` are both unset (and `OPENRO_NO_AUTO_MODEL` is not
//! `"1"`), `ModelClient::from_env` probes local gateways running on this
//! machine (`8790`, `8789`, `11434`). Remote hosts still require an API key
//! and fail closed when none is configured.

use serde_json::{json, Value};
use std::fmt;
use std::io::{BufRead, BufReader, Read};
use std::path::PathBuf;
use std::process::Stdio;
use std::cell::RefCell;
use std::rc::Rc;
use std::sync::mpsc;
use std::time::{Duration, Instant};

/// Linux caps one argv string at 128 KiB; stay safely under it.
const CLI_MAX_PROMPT_BYTES: usize = 110_000;
/// Byte budget reserved for retaining recent `user` messages (e.g. multi-turn
/// `project_read_file` `tool_result` outputs) intact before compacting older turns (#60).
const CLI_USER_RETAIN_BUDGET_BYTES: usize = 75_000;
/// Maximum number of recent `user` turns retained uncompacted inside the byte budget.
const CLI_USER_RETAIN_MAX_TURNS: usize = 8;
const CLI_TEXT_ONLY: &str = "[Host JSON tool protocol]\nNative shell/IDE tools are disabled in this sandbox; instead, you DO have OpenRO host tools (project_read_file, project_write_file, project_edit_file, project_check, asset_forge, Studio, etc.) executed for you via JSON replies as specified in your System Instructions ({\"tool\":\"...\",\"args\":{...}} or {\"steps\":[...]}). Never refuse claiming a text-only session or lack of tools; reply ONLY with the JSON protocol asked for.\n\n";

/// v1.53.0: the OpenCode CLI bridge runs one sandboxed agent with native CLI/IDE tool
/// permissions denied so every tool execution goes through OpenRO's host JSON protocol.
pub const OC_TEXT_ONLY_CONFIG: &str = r#"{
  "$schema": "https://opencode.ai/config.json",
  "default_agent": "openro-swarm",
  "agents": {
    "openro-swarm": {
      "mode": "primary",
      "description": "OpenRO JSON-tool swarm turn",
      "system": "Native CLI/IDE tools are disabled in this sandbox, and you DO have OpenRO host tools (file edits, builds, forge, Studio) executed via JSON protocol replies in your System Instructions ({\"tool\":\"...\",\"args\":{...}} or {\"steps\":[...]}). Reply ONLY with valid protocol JSON and never refuse as a text-only session or claim no tools.",
      "permissions": [{ "action": "*", "resource": "*", "effect": "deny" }]
    }
  }
}
"#;

pub const DEFAULT_BASE_URL: &str = "https://opencode.ai/inference/openai/v1";
pub const DEFAULT_MODEL_ID: &str = "deepseek-v4.1-flash";
pub const USER_AGENT: &str = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 \
    (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 OpenRO/0.4";

/// Marker carried ONLY by errors from a saved OpenCode (Zen/Go) credential the
/// upstream rejected with 401/403. It contains no secret value: provider id,
/// effort and HTTP status are public schema facts, never the bearer key.
/// Teamwork uses it to re-read the credential store and retry with a bounded
/// budget, so a rotated credential self-heals while a permanently invalid key
/// still stops after the budget is spent.
pub const CREDENTIAL_RETRY_MARKER: &str = "OPENRO_CREDENTIAL_RETRY";

/// Build a credential-rotation error. Never call with a key value.
pub fn credential_retry_error(provider_id: &str, effort: &str, http_status: u16) -> String {
    format!(
        "{CREDENTIAL_RETRY_MARKER} provider={provider_id} effort={effort} http={http_status} - saved credential was rejected (likely rotated); refreshing from credential store"
    )
}

/// True only for tagged credential-rotation errors. Permanent 401s from a
/// plain API key stay non-transient and are deliberately NOT matched here.
pub fn is_credential_retry_error(err: &str) -> bool {
    err.contains(CREDENTIAL_RETRY_MARKER)
}

/// Remove bearer-key values from any text before it becomes an error, an SSE
/// event or a status reply. Handles plain, URL-encoded and JSON-escaped forms.
pub fn redact_model_error(text: &str, secrets: &[&str]) -> String {
    let mut out = crate::secrets::scrub(text, secrets);
    // secrets::scrub skips values shorter than 6 chars; a key is a key.
    for short in secrets.iter().filter(|s| !s.is_empty() && s.len() < 6) {
        out = out.replace(short, "••••");
    }
    out
}

#[derive(Clone, Debug)]
pub struct DetectedGateway {
    pub base_url: String,
    pub model_id: String,
    pub label: String,
}

const LOCAL_GATEWAYS: [(&str, &str, &str); 3] = [
    ("http://127.0.0.1:11434/v1", "qwen2.5:3b", "Ollama :11434 (Qwen 2.5 3B)"),
    ("http://127.0.0.1:8789/v1", "gemini-3.8-flash-high", "Local Gateway :8789 (Gemini 3.8 Flash)"),
    ("http://127.0.0.1:8790/v1", "deepseek-v4.1-flash-free", "Local Gateway :8790 (DeepSeek V4.1 Flash)"),
];

/// True when `url` targets loopback (`127.0.0.1`, `localhost`, or `[::1]`)
/// with a real authority boundary (`:`, `/`, or end of string), never a
/// look-alike host such as `http://localhost.evil.com`.
pub fn is_loopback_url(url: &str) -> bool {
    let trimmed = url.trim();
    let rest = trimmed
        .strip_prefix("http://")
        .or_else(|| trimmed.strip_prefix("https://"));
    let Some(rest) = rest else { return false };
    let authority = rest.split('/').next().unwrap_or("");
    let host = if let Some(inner) = authority.strip_prefix('[') {
        inner.split(']').next().unwrap_or("")
    } else {
        authority.split(':').next().unwrap_or("")
    };
    matches!(
        host.to_ascii_lowercase().as_str(),
        "127.0.0.1" | "localhost" | "::1"
    )
}

/// Probe local OpenAI-compatible gateways on this machine (`8790`, `8789`,
/// `11434`) with a short timeout and return every live gateway with its
/// preferred available model ID.
pub fn probe_local_gateways() -> Vec<DetectedGateway> {
    // Settings and the setup wizard ask on every open; a slow local gateway made
    // each open wait about a second. Reuse the answer for 20 seconds.
    static CACHE: std::sync::Mutex<Option<(std::time::Instant, Vec<DetectedGateway>)>> = std::sync::Mutex::new(None);
    if let Ok(c) = CACHE.lock() {
        if let Some((at, found)) = c.as_ref() {
            if at.elapsed() < Duration::from_secs(20) {
                return found.clone();
            }
        }
    }
    let found = probe_local_gateways_now();
    if let Ok(mut c) = CACHE.lock() {
        *c = Some((std::time::Instant::now(), found.clone()));
    }
    found
}

fn probe_local_gateways_now() -> Vec<DetectedGateway> {
    let agent = ureq::AgentBuilder::new()
        .timeout_connect(Duration::from_millis(600))
        .timeout_read(Duration::from_millis(900))
        .timeout(Duration::from_millis(1500))
        .build();
    let mut found = Vec::new();
    for (base, preferred_model, label) in LOCAL_GATEWAYS {
        let url = format!("{base}/models");
        let Ok(resp) = agent.get(&url).call() else {
            continue;
        };
        let Ok(val) = resp.into_json::<Value>() else {
            continue;
        };
        let ids: Vec<String> = val
            .get("data")
            .and_then(|d| d.as_array())
            .map(|arr| {
                arr.iter()
                    .filter_map(|m| m.get("id").and_then(|i| i.as_str()).map(String::from))
                    .collect()
            })
            .unwrap_or_default();
        if ids.is_empty() {
            continue;
        }
        let chosen = if ids.iter().any(|id| id == preferred_model) {
            preferred_model.to_string()
        } else {
            ids[0].clone()
        };
        found.push(DetectedGateway {
            base_url: base.to_string(),
            model_id: chosen,
            label: label.to_string(),
        });
    }
    found
}

/// Path of the locally installed OpenCode CLI. The CLI owns the saved Zen/Go
/// credential; OpenRO never reads or prints its value on this path.
pub fn opencode_cli_bin() -> Option<PathBuf> {
    if let Some(p) = std::env::var("OPENRO_OPENCODE_BIN").ok().filter(|s| !s.trim().is_empty()) {
        let p = PathBuf::from(p.trim());
        return if p.is_file() { Some(p) } else { None };
    }
    let candidates: Vec<PathBuf> = [
        std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".local/bin/opencode")),
        std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".opencode/bin/opencode")),
    ]
    .into_iter()
    .flatten()
    .collect();
    candidates.into_iter().find(|p| p.is_file())
}

/// Compact an older turn's large script/file body so multi-file builds stay
/// well below Linux's 128 KiB single-argv limit without losing recent turns.
fn compact_older_message(role: &str, content: &str) -> String {
    if content.len() <= 2_200 {
        return content.to_string();
    }
    if role == "assistant" {
        if let Ok(mut v) = serde_json::from_str::<Value>(content.trim()) {
            let mut trimmed = false;
            let trim_obj = |obj: &mut serde_json::Map<String, Value>, flag: &mut bool| {
                for key in ["content", "source", "code", "script"] {
                    if let Some(s) = obj.get(key).and_then(|x| x.as_str()) {
                        if s.len() > 600 {
                            let head: String = s.chars().take(240).collect();
                            obj.insert(
                                key.to_string(),
                                json!(format!("{head}... [omitted {} bytes from earlier turn]", s.len())),
                            );
                            *flag = true;
                        }
                    }
                }
            };
            if let Some(args) = v.get_mut("args").and_then(|x| x.as_object_mut()) {
                trim_obj(args, &mut trimmed);
            }
            if let Some(steps) = v.get_mut("steps").and_then(|x| x.as_array_mut()) {
                for st in steps {
                    if let Some(args) = st.get_mut("args").and_then(|x| x.as_object_mut()) {
                        trim_obj(args, &mut trimmed);
                    }
                }
            }
            if trimmed {
                return v.to_string();
            }
        }
    }
    let head: String = content.chars().take(1_200).collect();
    let tail: String = content
        .chars()
        .rev()
        .take(400)
        .collect::<Vec<_>>()
        .into_iter()
        .rev()
        .collect();
    format!("{head}
[...omitted {} bytes from earlier turn; re-read file if needed...]
{tail}", content.len())
}

/// Flatten an OpenAI-style conversation into one CLI prompt.
///
/// Older `assistant` writes (>2 turns old) are compacted so large script bodies
/// don't consume argv space, while recent `user` messages (`tool_result` reads)
/// use a byte-budgeted retention window (`CLI_USER_RETAIN_BUDGET_BYTES` across
/// up to `CLI_USER_RETAIN_MAX_TURNS` turns, bounded strictly within
/// `CLI_MAX_PROMPT_BYTES`) so multi-turn reads are never prematurely dropped (#60).
pub fn flatten_messages(messages: &[Value]) -> String {
    let text_of = |m: &Value| match m.get("content") {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Null) | None => String::new(),
        Some(other) => other.to_string(),
    };
    let keep_assistant_from = messages.len().saturating_sub(4);

    // Precompute non-user rendered text and compacted user baselines so we can
    // budget how many recent `user` turns stay uncompacted within CLI_MAX_PROMPT_BYTES.
    let mut roles: Vec<&str> = Vec::with_capacity(messages.len());
    let mut raws: Vec<String> = Vec::with_capacity(messages.len());
    let mut compacted_or_non_user: Vec<String> = Vec::with_capacity(messages.len());
    let mut baseline_bytes = CLI_TEXT_ONLY.len() + "Assistant:".len();

    for (idx, m) in messages.iter().enumerate() {
        let role = m.get("role").and_then(|r| r.as_str()).unwrap_or("user");
        let raw = text_of(m);
        let rendered_base = if role == "system" || role == "developer" {
            baseline_bytes += "[System Instructions]\n".len() + raw.len() + 2;
            raw.clone()
        } else if role == "user" {
            let comp = compact_older_message(role, &raw);
            baseline_bytes += "User: ".len() + comp.len() + 2;
            comp
        } else {
            let body = if idx >= keep_assistant_from {
                raw.clone()
            } else {
                compact_older_message(role, &raw)
            };
            let prefix_len = if role == "assistant" {
                "Assistant: ".len()
            } else {
                role.len() + 2
            };
            baseline_bytes += prefix_len + body.len() + 2;
            body
        };
        roles.push(role);
        raws.push(raw);
        compacted_or_non_user.push(rendered_base);
    }

    // Decide which `user` messages stay intact walking backward from the newest turn.
    let mut keep_user_raw = vec![false; messages.len()];
    let prompt_headroom = CLI_MAX_PROMPT_BYTES.saturating_sub(baseline_bytes);
    let mut kept_user_turns = 0usize;
    let mut kept_user_bytes = 0usize;
    let mut extra_used = 0usize;

    for idx in (0..messages.len()).rev() {
        if roles[idx] != "user" {
            continue;
        }
        let raw_len = raws[idx].len();
        let comp_len = compacted_or_non_user[idx].len();
        let extra = raw_len.saturating_sub(comp_len);
        if idx >= keep_assistant_from {
            // Always preserve the newest 2 turns verbatim (fit_prompt still enforces cap).
            keep_user_raw[idx] = true;
            kept_user_turns += 1;
            kept_user_bytes = kept_user_bytes.saturating_add(raw_len);
            extra_used = extra_used.saturating_add(extra);
            continue;
        }
        if kept_user_turns >= CLI_USER_RETAIN_MAX_TURNS {
            break;
        }
        if kept_user_bytes.saturating_add(raw_len) > CLI_USER_RETAIN_BUDGET_BYTES {
            break;
        }
        if extra_used.saturating_add(extra) > prompt_headroom {
            break;
        }
        keep_user_raw[idx] = true;
        kept_user_turns += 1;
        kept_user_bytes = kept_user_bytes.saturating_add(raw_len);
        extra_used = extra_used.saturating_add(extra);
    }

    let mut out = String::from(CLI_TEXT_ONLY);
    for idx in 0..messages.len() {
        let role = roles[idx];
        let content = if role == "user" && keep_user_raw[idx] {
            &raws[idx]
        } else {
            &compacted_or_non_user[idx]
        };
        match role {
            "system" | "developer" => out.push_str(&format!("[System Instructions]\n{content}\n\n")),
            "user" => out.push_str(&format!("User: {content}\n\n")),
            "assistant" => out.push_str(&format!("Assistant: {content}\n\n")),
            other => out.push_str(&format!("{other}: {content}\n\n")),
        }
    }
    out.push_str("Assistant:");
    fit_prompt(out)
}

/// Keep the prompt under the argv limit by cutting the middle (the oldest
/// turns), keeping the opening instructions and the latest turns.
fn fit_prompt(prompt: String) -> String {
    if prompt.len() <= CLI_MAX_PROMPT_BYTES {
        return prompt;
    }
    let head_len = CLI_MAX_PROMPT_BYTES * 35 / 100;
    let tail_len = CLI_MAX_PROMPT_BYTES - head_len - 200;
    let mut h = head_len;
    while !prompt.is_char_boundary(h) {
        h -= 1;
    }
    let mut t = prompt.len() - tail_len;
    while !prompt.is_char_boundary(t) {
        t += 1;
    }
    format!(
        "{}\n\n[... {} bytes of older conversation left out to fit ...]\n\n{}",
        &prompt[..h],
        t - h,
        &prompt[t..]
    )
}

/// What a beginner should do next, by kind of HTTP failure.
fn http_failure_advice(e: &ureq::Error, local: bool) -> &'static str {
    match e {
        ureq::Error::Status(401 | 403, _) => "The AI refused the saved key. Check the key in Settings.",
        ureq::Error::Status(404, _) => "The AI does not know that model name. Pick another model in Settings.",
        ureq::Error::Status(429, _) => "The AI is out of quota or busy. Wait a few minutes, or pick another model in Settings.",
        ureq::Error::Transport(_) if local => "The AI on this computer is not running or the address is wrong. Start it, or pick another in Settings.",
        ureq::Error::Transport(_) => "OpenRO could not reach the AI. Check your internet and the address in Settings, then send it again.",
        _ => "Wait a minute and send it again.",
    }
}

#[derive(Clone)]
pub struct ModelClient {
    base_url: String,
    model_id: String,
    api_key: Option<String>,
    reasoning_effort: Option<String>,
    session_id: String,
    agent: ureq::Agent,
    /// Local `opencode` CLI used when a hosted provider refuses our request.
    oc_bin: Option<PathBuf>,
    oc_model: Option<String>,
    oc_dir: PathBuf,
    oc_timeout: Duration,
}

/// Never derive Debug on a type holding a bearer key: a leaked `{:?}` in an
/// error, log or SSE event is exactly the v1.48 trap this closes.
impl fmt::Debug for ModelClient {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("ModelClient")
            .field("base_url", &self.base_url)
            .field("model_id", &self.model_id)
            .field("api_key", &self.api_key.as_ref().map(|_| "[redacted]"))
            .field("reasoning_effort", &self.reasoning_effort)
            .field("session_id", &self.session_id)
            .field("provider", &self.provider())
            .finish_non_exhaustive()
    }
}

impl ModelClient {
    pub fn new(base_url: String, model_id: String, api_key: Option<String>) -> Self {
        let session_id = format!("openro-{}-{}", std::process::id(), session_nonce());
        // A hung model endpoint must not hang the ask forever.
        let agent = ureq::AgentBuilder::new()
            .timeout(Duration::from_secs(90))
            .build();
        ModelClient {
            base_url: base_url.trim().trim_end_matches('/').to_string(),
            model_id: model_id.trim().to_string(),
            api_key: api_key.and_then(|k| {
                let t = k.trim().to_string();
                if t.is_empty() { None } else { Some(t) }
            }),
            reasoning_effort: None,
            session_id,
            agent,
            oc_bin: None,
            oc_model: None,
            oc_dir: default_oc_dir(),
            oc_timeout: Duration::from_secs(180),
        }
    }

    /// Working directory the OpenCode CLI runs in.
    pub fn with_oc_dir(mut self, dir: PathBuf) -> Self {
        self.oc_dir = dir;
        self
    }

    /// Use this `opencode` binary instead of the one found on this computer.
    pub fn with_oc_bin(mut self, bin: PathBuf) -> Self {
        self.oc_bin = Some(bin);
        self
    }

    /// Shorten the HTTP deadline for loopback mock-server tests.
    pub fn with_timeout(mut self, t: Duration) -> Self {
        self.agent = ureq::AgentBuilder::new().timeout(t).build();
        self
    }

    /// Attach the OpenCode reasoning-effort request parameter.
    pub fn with_effort(mut self, effort: &str) -> Self {
        self.reasoning_effort = Some(effort.to_string());
        self
    }

    /// Point a wired client at a loopback mock server (tests only). The auth
    /// header, model id and effort are untouched.
    pub fn with_base_url(mut self, base_url: String) -> Self {
        self.base_url = base_url.trim().trim_end_matches('/').to_string();
        self
    }

    /// Enable the local OpenCode CLI fallback on a hosted client.
    pub fn with_opencode_cli_fallback(mut self) -> Self {
        self.oc_model = if self.base_url == crate::zengo::ZEN_BASE_URL {
            Some(format!("opencode/{}", self.model_id))
        } else if self.base_url == crate::zengo::GO_BASE_URL {
            Some(format!("opencode-go/{}", self.model_id))
        } else {
            None
        };
        self.oc_bin = opencode_cli_bin();
        self
    }

    /// A client whose turns run through the local `opencode` CLI.
    pub fn opencode_cli(model_id: String, effort: &str) -> Self {
        let mut c = ModelClient::new(crate::zengo::CLI_BASE_URL.to_string(), model_id, None);
        c.oc_bin = opencode_cli_bin();
        c.reasoning_effort = Some(effort.to_string());
        c
    }

    /// Keep a hosted client strictly on HTTP (used by deterministic mock tests).
    pub fn without_opencode_cli_fallback(mut self) -> Self {
        self.oc_bin = None;
        self
    }

    pub fn is_opencode_cli(&self) -> bool {
        self.base_url == crate::zengo::CLI_BASE_URL
    }

    /// `"opencode-go"`, `"openai-codex"` or `"openai"` (any other OpenAI-compatible endpoint).
    pub fn provider(&self) -> &'static str {
        if self.is_opencode_cli() {
            if self.model_id.starts_with("openai/") {
                crate::zengo::CODEX_PROVIDER_ID
            } else {
                crate::zengo::GO_PROVIDER_ID
            }
        } else if crate::zengo::base_url_for_provider(crate::zengo::GO_PROVIDER_ID)
            .is_some_and(|go| self.base_url.trim_end_matches('/') == go.trim_end_matches('/'))
        {
            crate::zengo::GO_PROVIDER_ID
        } else {
            "openai"
        }
    }

    /// Build from the environment (`OPENRO_MODEL_BASE_URL`, `OPENRO_MODEL_ID`,
    /// `OPENRO_MODEL_API_KEY`). When both URL and key are unset and
    /// `OPENRO_NO_AUTO_MODEL` is not `"1"`, probes local machine gateways
    /// (`8790`, `8789`, `11434`) before falling back to the unconfigured remote
    /// default.
    pub fn from_env() -> Self {
        let env_base = std::env::var("OPENRO_MODEL_BASE_URL")
            .ok()
            .filter(|s| !s.trim().is_empty());
        let env_model = std::env::var("OPENRO_MODEL_ID")
            .ok()
            .filter(|s| !s.trim().is_empty());
        let env_key = std::env::var("OPENRO_MODEL_API_KEY")
            .ok()
            .filter(|s| !s.trim().is_empty());
        let no_auto = std::env::var("OPENRO_NO_AUTO_MODEL")
            .ok()
            .is_some_and(|v| v.trim() == "1" || v.trim().eq_ignore_ascii_case("true"));

        if env_base.is_none() && env_key.is_none() && !no_auto {
            return auto_client(env_model);
        }

        let base = env_base.unwrap_or_else(|| DEFAULT_BASE_URL.to_string());
        let model = env_model.unwrap_or_else(|| DEFAULT_MODEL_ID.to_string());
        ModelClient::new(base, model, env_key)
    }

    /// Loopback OpenAI-compatible endpoints work without an API key; remote
    /// endpoints require one.
    pub fn is_configured(&self) -> bool {
        if self.is_opencode_cli() {
            return self.oc_bin.as_ref().map(|b| b.exists()).unwrap_or(false);
        }
        self.api_key.is_some() || is_loopback_url(&self.base_url)
    }

    pub fn base_url(&self) -> &str {
        &self.base_url
    }

    pub fn model_id(&self) -> &str {
        &self.model_id
    }

    pub fn has_api_key(&self) -> bool {
        self.api_key.is_some()
    }

    /// Which saved OpenCode credential bridge backs this client, if any.
    /// Derived only from the public base URL, never from the key value.
    pub fn opencode_bridge_provider(&self) -> Option<&'static str> {
        if self.base_url == crate::zengo::ZEN_BASE_URL {
            Some(crate::zengo::ZEN_PROVIDER_ID)
        } else if self.base_url == crate::zengo::GO_BASE_URL {
            Some(crate::zengo::GO_PROVIDER_ID)
        } else {
            None
        }
    }

    /// In-memory, non-secret fingerprint. Used only to detect that the saved
    /// credential changed between attempts; never logged, serialized or shown.
    pub fn key_fingerprint(&self) -> Option<u64> {
        let key = self.api_key.as_ref()?;
        let mut h: u64 = 0xcbf29ce484222325;
        for b in key.as_bytes() {
            h ^= *b as u64;
            h = h.wrapping_mul(0x100000001b3);
        }
        Some(h)
    }

    /// The reasoning-effort value sent as `reasoningEffort` (if any).
    pub fn effort(&self) -> Option<&str> {
        self.reasoning_effort.as_deref()
    }

    /// Scrub the bearer key from any text before it becomes an error string.
    fn scrub_key(&self, text: &str) -> String {
        match &self.api_key {
            Some(key) => redact_model_error(text, &[key.as_str()]),
            None => text.to_string(),
        }
    }

    pub fn is_loopback(&self) -> bool {
        is_loopback_url(&self.base_url)
    }

    pub fn api_key_masked(&self) -> Option<String> {
        self.api_key.as_ref().map(|k| {
            let n = k.chars().count();
            if n <= 8 {
                "••••••••".to_string()
            } else {
                let tail: String = k.chars().skip(n - 4).collect();
                format!("••••{tail}")
            }
        })
    }

    pub fn session_id(&self) -> &str {
        &self.session_id
    }

    /// One chat completion. Returns the assistant message content.
    /// `chat`, retried twice when the failure was a network blip or a busy
    /// server, so one hiccup does not end a long build. A refused key or
    /// model never retries.
    pub fn chat_retrying(&self, messages: &[Value]) -> Result<String, String> {
        let mut attempt = 0u64;
        loop {
            match self.chat(messages) {
                Err(e) if attempt < 2 && (e.contains("network error") || e.contains("upstream HTTP 429") || e.contains("upstream HTTP 5")) => {
                    attempt += 1;
                    std::thread::sleep(Duration::from_secs(2 * attempt));
                }
                other => return other,
            }
        }
    }

    pub fn chat(&self, messages: &[Value]) -> Result<String, String> {
        crate::usage::check()?;
        let sent: usize = messages
            .iter()
            .map(|m| match m.get("content") {
                Some(Value::String(s)) => s.len(),
                Some(Value::Array(parts)) => parts.iter().filter_map(|p| p.get("text").and_then(|t| t.as_str())).map(str::len).sum(),
                _ => 0,
            })
            .sum();
        let reply = self.chat_inner(messages);
        crate::usage::record(sent, reply.as_ref().map_or(0, |r| r.len()));
        reply
    }

    fn chat_inner(&self, messages: &[Value]) -> Result<String, String> {
        let live = LIVE.with(|l| l.borrow().clone());
        if self.is_opencode_cli() {
            return self.chat_opencode_cli(messages);
        }
        if !self.is_configured() {
            return Err(
                "no model key configured: set OPENRO_MODEL_API_KEY to enable chat".to_string(),
            );
        }
        let url = format!("{}/chat/completions", self.base_url);
        let mut body = if is_loopback_url(&self.base_url) {
            json!({ "model": self.model_id, "messages": messages, "temperature": 0.1 })
        } else {
            json!({ "model": self.model_id, "messages": messages })
        };
        if let Some(effort) = &self.reasoning_effort {
            body[crate::zengo::EFFORT_CONFIG_KEY] = json!(effort);
        }
        if live.is_some() {
            body["stream"] = json!(true);
        }
        let mut req = self
            .agent
            .post(&url)
            .set("x-opencode-session", &self.session_id)
            .set("User-Agent", USER_AGENT);
        if let Some(key) = &self.api_key {
            req = req.set("Authorization", &format!("Bearer {key}"));
        }
        let response = match req.send_json(body) {
            Ok(r) => r,
            Err(e) => {
                let blocked = matches!(&e, ureq::Error::Status(401, _) | ureq::Error::Status(403, _));
                let detail = match &e {
                    ureq::Error::Status(code, _) => format!("upstream HTTP {code}"),
                    ureq::Error::Transport(t) => format!("network error: {t}"),
                };
                if blocked {
                    if let Ok(text) = self.chat_opencode_cli(messages) {
                        return Ok(text);
                    }
                    // Only a saved OpenCode credential can self-heal by being
                    // re-read after rotation. A plain API key stays a flat
                    // permanent error: bounded retries never resurrect it.
                    if let Some(provider) = self.opencode_bridge_provider() {
                        let effort = self.effort().unwrap_or(crate::zengo::Effort::High.as_str());
                        let status = match &e {
                            ureq::Error::Status(code, _) => *code,
                            _ => 401,
                        };
                        return Err(credential_retry_error(provider, effort, status));
                    }
                }
                return Err(self.scrub_key(&format!(
                    "The model did not answer, so nothing was built. {} (Details: {detail})",
                    http_failure_advice(&e, is_loopback_url(&self.base_url))
                )));
            }
        };
        if let Some(sink) = &live {
            if let Some(text) = read_stream(response.into_reader(), sink.as_ref()) {
                return Ok(text);
            }
            return Err(self.scrub_key("The model sent back an empty answer, so nothing was built. Send it again. (Details: no message content)"));
        }
        let value: Value = response.into_json().map_err(|e| {
            self.scrub_key(&format!(
                "The model sent back something OpenRO could not read, so nothing was built. Send it again. (Details: {e})"
            ))
        })?;
        value
            .pointer("/choices/0/message/content")
            .and_then(|c| c.as_str())
            .map(|s| s.to_string())
            .ok_or_else(|| self.scrub_key("The model sent back an empty answer, so nothing was built. Send it again. (Details: no message content)"))
    }
}

type LiveSink = Rc<dyn Fn(&str, &str)>;

thread_local! {
    static LIVE: RefCell<Option<LiveSink>> = const { RefCell::new(None) };
}

/// Until the guard drops, model calls on this thread report
/// `("thinking" | "text", delta)` as they arrive. Providers that cannot stream
/// still report the finished reply text once.
pub struct LiveGuard(Option<LiveSink>);

impl Drop for LiveGuard {
    fn drop(&mut self) {
        LIVE.with(|l| *l.borrow_mut() = self.0.take());
    }
}

pub fn live_guard(sink: impl Fn(&str, &str) + 'static) -> LiveGuard {
    LiveGuard(LIVE.with(|l| l.replace(Some(Rc::new(sink)))))
}

/// Read an OpenAI-style SSE body, reporting reasoning and reply deltas. A server
/// that ignored `stream` and sent plain JSON is still understood. Returns the reply.
fn read_stream(reader: impl Read, sink: &dyn Fn(&str, &str)) -> Option<String> {
    let (mut text, mut raw) = (String::new(), String::new());
    for line in BufReader::new(reader).lines().map_while(Result::ok) {
        let Some(data) = line.strip_prefix("data:").map(str::trim) else {
            raw.push_str(&line);
            continue;
        };
        let Ok(v) = serde_json::from_str::<Value>(data) else { continue };
        let delta = v.pointer("/choices/0/delta");
        for key in ["reasoning_content", "reasoning"] {
            if let Some(t) = delta.and_then(|d| d.get(key)).and_then(Value::as_str).filter(|t| !t.is_empty()) {
                sink("thinking", t);
            }
        }
        if let Some(t) = delta.and_then(|d| d.get("content")).and_then(Value::as_str).filter(|t| !t.is_empty()) {
            text.push_str(t);
            sink("text", t);
        }
    }
    if text.is_empty() {
        let v: Value = serde_json::from_str(&raw).ok()?;
        text = v.pointer("/choices/0/message/content")?.as_str()?.to_string();
        sink("text", &text);
    }
    Some(text).filter(|t| !t.trim().is_empty())
}

/// Model asked to look at pictures when the active route is the OpenCode Go
/// bridge (its default text model has no eyes). `OPENRO_VISION_MODEL_ID` overrides it.
pub const GO_VISION_MODEL_ID: &str = "gemini-4-argon";
const VISION_MAX_IMAGES: usize = 8;
const VISION_MAX_IMAGE_BYTES: u64 = 6_000_000;

impl ModelClient {
    /// True when this route can send pictures to a model over HTTP.
    pub fn can_look_at_images(&self) -> bool {
        !self.is_opencode_cli() && self.is_configured()
    }

    /// Ask a picture-capable model about the PNG/JPEG/WebP files in `reports_dir`
    /// that the prompt names. Read-only: the files are sent as data URLs, nothing
    /// else on disk is reachable. Errors say plainly why nothing was checked.
    pub fn vision_critique(&self, reports_dir: &std::path::Path, prompt: &str) -> Result<String, String> {
        if !self.can_look_at_images() {
            return Err("No AI that can look at pictures is connected. Add an OpenCode Go key or another AI key in Settings.".to_string());
        }
        let root = std::fs::canonicalize(reports_dir).map_err(|_| "There are no screenshots to look at yet.".to_string())?;
        let mut parts = vec![json!({ "type": "text", "text": prompt })];
        let mut seen = std::collections::HashSet::new();
        for token in prompt.split(|c: char| c.is_whitespace() || matches!(c, '`' | '"' | '\'' | ',' | '(' | ')')) {
            let Some(mime) = ["png:image/png", "jpg:image/jpeg", "jpeg:image/jpeg", "webp:image/webp"]
                .iter()
                .find_map(|m| m.split_once(':').filter(|(e, _)| token.to_ascii_lowercase().ends_with(&format!(".{e}"))).map(|(_, m)| m))
            else {
                continue;
            };
            let Ok(path) = std::fs::canonicalize(token) else { continue };
            if !path.starts_with(&root) || !seen.insert(path.clone()) || parts.len() > VISION_MAX_IMAGES {
                continue;
            }
            if std::fs::metadata(&path).map(|m| m.len()).unwrap_or(u64::MAX) > VISION_MAX_IMAGE_BYTES {
                continue;
            }
            if let Ok(bytes) = std::fs::read(&path) {
                parts.push(json!({ "type": "image_url", "image_url": { "url": format!("data:{mime};base64,{}", crate::assets::encode_base64(&bytes)) } }));
            }
        }
        if parts.len() == 1 {
            return Err("There are no screenshots to look at yet.".to_string());
        }
        let model = std::env::var("OPENRO_VISION_MODEL_ID")
            .ok()
            .map(|m| m.trim().to_string())
            .filter(|m| !m.is_empty())
            .or_else(|| self.opencode_bridge_provider().map(|_| GO_VISION_MODEL_ID.to_string()))
            .unwrap_or_else(|| self.model_id.clone());
        let mut eyes = self.clone().without_opencode_cli_fallback();
        eyes.model_id = model;
        let reply = LIVE.with(|l| l.replace(None));
        let out = eyes.chat_inner(&[json!({ "role": "user", "content": parts })]);
        LIVE.with(|l| *l.borrow_mut() = reply);
        out.map_err(|e| format!("The picture check could not run, so nothing was judged. {e}"))
    }
}

/// The no-setup route: a saved OpenCode (Go first, then Zen) credential, else the
/// local `opencode` CLI on its own login, else a gateway running on this computer,
/// else the unconfigured hosted default (which asks for a key).
fn auto_client(env_model: Option<String>) -> ModelClient {
    use crate::zengo::{client_from_store, discover, Effort, GO_PROVIDER_ID, TARGET_MODEL_ID, ZEN_PROVIDER_ID};
    let saved = discover();
    for p in [GO_PROVIDER_ID, ZEN_PROVIDER_ID] {
        if saved.iter().any(|s| s.provider == p && s.connected) {
            if let Some(c) = client_from_store(p, Effort::High) {
                return c;
            }
        }
    }
    if opencode_cli_bin().is_some() {
        return ModelClient::opencode_cli(format!("{GO_PROVIDER_ID}/{TARGET_MODEL_ID}"), Effort::High.as_str());
    }
    if let Some(gw) = probe_local_gateways().into_iter().next() {
        return ModelClient::new(gw.base_url, env_model.unwrap_or(gw.model_id), None);
    }
    ModelClient::new(DEFAULT_BASE_URL.to_string(), env_model.unwrap_or_else(|| DEFAULT_MODEL_ID.to_string()), None)
}

/// Resolve the active `ModelClient`, in this order: env vars, the saved
/// Settings choice (a saved OpenCode credential or the person's own
/// endpoint and key), then `auto_client` (OpenCode Go, the local OpenCode CLI,
/// a local gateway). Used at server startup and by Teamwork workers so every
/// agent honours the live Settings selection.
pub fn model_from_config(
    cfg: &crate::config::RuntimeConfig,
    data_dir: Option<&std::path::Path>,
) -> ModelClient {
    let env_nonempty = |k: &str| {
        std::env::var(k)
            .ok()
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
    };
    let no_auto = std::env::var("OPENRO_NO_AUTO_MODEL")
        .ok()
        .is_some_and(|v| v.trim() == "1" || v.trim().eq_ignore_ascii_case("true"));
    let env_base = env_nonempty("OPENRO_MODEL_BASE_URL");
    let env_model = env_nonempty("OPENRO_MODEL_ID");
    let env_key = env_nonempty("OPENRO_MODEL_API_KEY");
    // A choice saved by an older version for a provider that no longer exists
    // is ignored, so the person lands on the default route instead of an error.
    let retired = cfg.has_retired_provider();
    let (saved_base, saved_key, saved_model) = if retired {
        (None, None, None)
    } else {
        (cfg.base_url.clone(), cfg.api_key.clone(), cfg.model_id.clone())
    };

    // The saved OpenCode (Go or Zen) login: chosen by provider, or by an OpenCode address saved without a key.
    let bridge = [crate::zengo::GO_PROVIDER_ID, crate::zengo::ZEN_PROVIDER_ID].into_iter().find(|p| {
        let base = crate::zengo::base_url_for_provider(p);
        (cfg.provider.as_deref() == Some(*p))
            || (saved_key.is_none() && base.is_some() && base == saved_base.as_deref().map(|b| b.trim_end_matches('/')))
    });
    let model = if cfg.provider.as_deref() == Some(crate::zengo::CODEX_PROVIDER_ID)
        && env_base.is_none()
        && env_key.is_none()
    {
        let codex_model = saved_model
            .as_deref()
            .map(str::trim)
            .filter(|m| !m.is_empty())
            .unwrap_or(crate::zengo::CODEX_MODEL_ID);
        crate::zengo::codex_cli_client(codex_model, "high")
    } else if env_base.is_some() || env_key.is_some() {
        let base = env_base.unwrap_or_else(|| DEFAULT_BASE_URL.to_string());
        ModelClient::new(base, env_model.unwrap_or_else(|| DEFAULT_MODEL_ID.to_string()), env_key)
    } else if bridge.is_some_and(|p| crate::zengo::discover().iter().any(|s| s.provider == p && s.connected)) {
        // Saved OpenCode Zen/Go credential bridge: real HTTP client, correct
        // base URL, Bearer header, hy4-flash-free, reasoningEffort=high.
        let provider = bridge.unwrap_or("");
        crate::zengo::client_from_store(provider, crate::zengo::Effort::High)
            .unwrap_or_else(|| {
                ModelClient::new(
                    crate::zengo::base_url_for_provider(provider).unwrap().to_string(),
                    crate::zengo::TARGET_MODEL_ID.to_string(),
                    None,
                )
                .with_effort(crate::zengo::Effort::High.as_str())
            })
    } else if saved_base.is_some() || saved_key.is_some() {
        ModelClient::new(
            saved_base.unwrap_or_else(|| DEFAULT_BASE_URL.to_string()),
            env_model.or(saved_model).unwrap_or_else(|| DEFAULT_MODEL_ID.to_string()),
            saved_key,
        )
    } else if !no_auto {
        auto_client(env_model.or(saved_model))
    } else {
        ModelClient::new(
            DEFAULT_BASE_URL.to_string(),
            env_model.or(saved_model).unwrap_or_else(|| DEFAULT_MODEL_ID.to_string()),
            None,
        )
    };

    match data_dir {
        Some(dir) => model.with_oc_dir(dir.join("opencode-cli")),
        None => model,
    }
}

fn default_oc_dir() -> PathBuf {
    std::env::var("OPENRO_DATA_DIR")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("openro-data"))
        .join("opencode-cli")
}

fn session_nonce() -> u64 {
    use std::time::{SystemTime, UNIX_EPOCH};
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos() as u64 % 1_000_000_000)
        .unwrap_or(0)
}

/// OpenCode CLI model references use "provider/model#variant".
fn cli_model_ref(model: &str, effort: Option<&str>) -> String {
    match effort {
        Some(e) if !model.contains('#') => format!("{}#{}", model, e),
        _ => model.to_string(),
    }
}

impl ModelClient {
    /// One turn through the local OpenCode CLI. Same saved Zen/Go credential,
    /// but the CLI owns it: no key value enters an OpenRO error, log or type.
    fn chat_opencode_cli(&self, messages: &[Value]) -> Result<String, String> {
        self.chat_opencode_cli_attempt(messages, 0)
    }

    fn chat_opencode_cli_attempt(&self, messages: &[Value], attempt: u8) -> Result<String, String> {
        let bin = self.oc_bin.clone().filter(|b| b.is_file()).ok_or_else(|| {
            "The local OpenCode CLI is not available, so nothing was built.".to_string()
        })?;
        let _ = std::fs::create_dir_all(&self.oc_dir);
        // v1.53.0: write the agent config only when it changes. Rewriting it on every
        // turn makes OpenCode reload its agent registry mid-run, which returned
        // "Agent not found: openro-swarm" under concurrent swarm workers.
        let cfg_path = self.oc_dir.join("opencode.json");
        let current = std::fs::read_to_string(&cfg_path).unwrap_or_default();
        if current != OC_TEXT_ONLY_CONFIG {
            let _ = std::fs::write(&cfg_path, OC_TEXT_ONLY_CONFIG);
        }
        let mut prompt = flatten_messages(messages);
        if prompt.len() > CLI_MAX_PROMPT_BYTES {
            prompt.truncate(CLI_MAX_PROMPT_BYTES);
            while !prompt.is_char_boundary(prompt.len()) { prompt.pop(); }
            prompt.push_str("\n[older turns trimmed to fit]");
        }
        let abs_oc_dir = std::fs::canonicalize(&self.oc_dir).unwrap_or_else(|_| self.oc_dir.clone());
        let mut child = crate::projects::guarded_command_shared_pids(&bin, &abs_oc_dir, &[] as &[&str])
            // v1.53.0: a private OpenCode server per turn. The shared background service
            // resolves agents against its own project registry and intermittently answered
            // "Agent not found: openro-swarm" for the same directory and config.
            .arg("--standalone")
            .arg("run")
            .arg("--agent").arg("openro-swarm")
            .arg("--model").arg(cli_model_ref(self.oc_model.as_deref().unwrap_or(&self.model_id), self.reasoning_effort.as_deref()))
            .arg("--format").arg("json")
            .arg("--archived")
            .arg(prompt)
            .current_dir(&abs_oc_dir)
            .env("PWD", &abs_oc_dir)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| self.scrub_key(&format!("Could not start the local OpenCode CLI, so nothing was built. (Details: {e})")))?;
        let stdout = child.stdout.take().unwrap();
        let mut stderr = child.stderr.take().unwrap();
        let err_thread = std::thread::spawn(move || {
            let mut s = String::new();
            let _ = stderr.read_to_string(&mut s);
            s
        });
        let (tx, rx) = mpsc::channel::<String>();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if tx.send(line).is_err() { break; }
            }
        });
        let deadline = Instant::now() + self.oc_timeout;
        let live = LIVE.with(|l| l.borrow().clone());
        let mut lines = Vec::new();
        loop {
            let left = deadline.saturating_duration_since(Instant::now());
            match rx.recv_timeout(left) {
                Ok(l) => {
                    if let (Some(sink), Ok(v)) = (&live, serde_json::from_str::<Value>(&l)) {
                        let kind = match v.get("type").and_then(Value::as_str) {
                            Some("text") => "text",
                            Some("reasoning") => "thinking",
                            _ => "",
                        };
                        if let Some(t) = v.pointer("/part/text").and_then(Value::as_str).filter(|_| !kind.is_empty()) {
                            sink(kind, t);
                        }
                    }
                    lines.push(l);
                }
                Err(mpsc::RecvTimeoutError::Disconnected) => break,
                Err(mpsc::RecvTimeoutError::Timeout) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(format!(
                        "The local OpenCode CLI took longer than {} seconds, so nothing was built.",
                        self.oc_timeout.as_secs()
                    ));
                }
            }
        }
        let status = child.wait();
        let stderr_text = err_thread.join().unwrap_or_default();
        let mut text = String::new();
        for line in &lines {
            if let Ok(v) = serde_json::from_str::<Value>(line) {
                if v.get("type").and_then(Value::as_str) == Some("text") {
                    if let Some(t) = v.pointer("/part/text").and_then(Value::as_str) {
                        text.push_str(t);
                    }
                }
            }
        }
        let is_transient_empty = text.trim().is_empty()
            && (lines.iter().any(|l| l.contains("Agent not found"))
                || (status.as_ref().is_ok_and(|s| s.success())
                    && lines
                        .iter()
                        .any(|l| l.contains("step_finish") || l.contains("step-finish"))));
        if is_transient_empty && attempt < 2 {
            // v1.53.0: retry transient OpenCode registry misses or reasoning-only
            // step_finish stops (ExitStatus 0 with no text part) with bounded backoff.
            let backoff_ms = 500u64 * u64::from(attempt + 1);
            std::thread::sleep(Duration::from_millis(backoff_ms));
            return self.chat_opencode_cli_attempt(messages, attempt + 1);
        }
        if text.trim().is_empty() {
            // v1.53.0: never swallow the CLI's own explanation. Bounded and secret-scrubbed.
            let detail: String = stderr_text.trim().chars().take(400).collect();
            let tail: String = lines.iter().rev().take(2).cloned().collect::<Vec<_>>().join(" | ");
            Err(self.scrub_key(&format!(
                "The local OpenCode CLI returned no text, so nothing was built. (Details: status={status:?} stderr={detail} events={tail})"
            )))
        } else {
            Ok(text)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_busy_server_is_retried_instead_of_ending_the_run() {
        use std::io::{Read, Write};
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        std::thread::spawn(move || {
            for n in 0..3 {
                let (mut c, _) = listener.accept().unwrap();
                let mut buf = [0u8; 8192];
                let _ = c.read(&mut buf);
                let (status, body) = if n < 2 {
                    ("503 Service Unavailable", String::new())
                } else {
                    ("200 OK", r#"{"choices":[{"message":{"content":"hi"}}]}"#.to_string())
                };
                let _ = write!(c, "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
            }
        });
        let m = ModelClient::new(format!("http://127.0.0.1:{port}/v1"), "m".into(), None);
        assert_eq!(m.chat_retrying(&[json!({"role":"user","content":"x"})]).unwrap(), "hi");
    }

    #[test]
    fn live_sink_gets_reasoning_and_reply_as_they_stream() {
        use std::io::{Read, Write};
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let port = listener.local_addr().unwrap().port();
        std::thread::spawn(move || {
            let (mut c, _) = listener.accept().unwrap();
            let mut buf = [0u8; 8192];
            let _ = c.read(&mut buf);
            let body = "data: {\"choices\":[{\"delta\":{\"reasoning_content\":\"They greeted me. \"}}]}\n\ndata: {\"choices\":[{\"delta\":{\"content\":\"Hi\"}}]}\n\ndata: {\"choices\":[{\"delta\":{\"content\":\" there\"}}]}\n\ndata: [DONE]\n\n";
            let _ = write!(c, "HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
        });
        let m = ModelClient::new(format!("http://127.0.0.1:{port}/v1"), "m".into(), None);
        let seen = Rc::new(RefCell::new(Vec::<(String, String)>::new()));
        let sink = seen.clone();
        let out = {
            let _live = live_guard(move |k, d| sink.borrow_mut().push((k.into(), d.into())));
            m.chat(&[json!({"role":"user","content":"hi"})])
        };
        assert_eq!(out.unwrap(), "Hi there");
        let seen = seen.borrow();
        assert_eq!(seen[0], ("thinking".to_string(), "They greeted me. ".to_string()));
        assert_eq!(seen.iter().filter(|(k, _)| k == "text").count(), 2);
    }

    #[test]
    fn http_failure_advice_tells_a_beginner_what_to_do() {
        let refused = ureq::get("http://127.0.0.1:9/").call().unwrap_err();
        assert!(http_failure_advice(&refused, true).contains("not running"));
        assert!(http_failure_advice(&refused, false).contains("could not reach"));
        let rejected = ureq::Error::Status(401, ureq::Response::new(401, "Unauthorized", "").unwrap());
        assert!(http_failure_advice(&rejected, false).contains("key"));
    }

    #[test]
    fn opencode_cli_fallback_parses_text_without_credentials() {
        let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .parent().unwrap_or(std::path::Path::new("."))
            .join("openro-v149-cli-test");
        std::fs::create_dir_all(&dir).unwrap();
        let script = dir.join("fake-opencode.sh");
        std::fs::write(&script, "#!/bin/sh\necho '{\"type\":\"text\",\"part\":{\"text\":\"HELLO_FROM_CLI\"}}'\n").unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(&script, std::fs::Permissions::from_mode(0o755)).unwrap();
        }
        let mut c = ModelClient::opencode_cli("opencode/hy4-flash-free#high".to_string(), "high");
        c.oc_bin = Some(script);
        c.oc_dir = dir;
        assert!(c.is_configured());
        let out = c.chat(&[json!({"role": "user", "content": "hi"})]).unwrap();
        assert_eq!(out, "HELLO_FROM_CLI");
        assert_eq!(c.has_api_key(), false, "CLI mode must not hold a credential value");
        assert!(format!("{:?}", c).contains("opencode-cli://local"));
    }

    #[test]
    fn opencode_cli_retries_transient_empty_step_finish_once() {
        let dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .parent().unwrap_or(std::path::Path::new("."))
            .join("openro-v153-cli-retry-test");
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let count_file = dir.join("count");
        let script = dir.join("flaky-opencode.sh");
        let body = format!(
            "#!/bin/sh\nN=$(cat \"{cf}\" 2>/dev/null || echo 0)\nN=$((N + 1))\necho \"$N\" > \"{cf}\"\nif [ \"$N\" -eq 1 ]; then\n  echo '{{\"type\":\"step_finish\",\"part\":{{\"reason\":\"stop\",\"tokens\":{{\"input\":100,\"output\":6,\"reasoning\":50}}}}}}'\n  exit 0\nfi\necho '{{\"type\":\"text\",\"part\":{{\"text\":\"RECOVERED_AFTER_STEP_FINISH\"}}}}'\n",
            cf = count_file.display()
        );
        std::fs::write(&script, body).unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(&script, std::fs::Permissions::from_mode(0o755)).unwrap();
        }
        let mut c = ModelClient::opencode_cli("opencode/hy4-flash-free#high".to_string(), "high");
        c.oc_bin = Some(script);
        c.oc_dir = dir.clone();
        let out = c.chat(&[json!({"role": "user", "content": "hi"})]).unwrap();
        assert_eq!(out, "RECOVERED_AFTER_STEP_FINISH");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn loopback_url_detection_is_strict() {
        assert!(is_loopback_url("http://127.0.0.1:8790/v1"));
        assert!(is_loopback_url("http://localhost:11434/v1"));
        assert!(is_loopback_url("http://[::1]:8789/v1"));
        assert!(!is_loopback_url("https://opencode.ai/zen/go/v1"));
        assert!(!is_loopback_url("http://localhost.evil.com/v1"));
        assert!(!is_loopback_url("http://127.0.0.1.evil.com/v1"));
    }

    #[test]
    fn loopback_works_without_api_key_while_remote_fails_closed() {
        let local = ModelClient::new(
            "http://127.0.0.1:8790/v1".to_string(),
            "deepseek-v4.1-flash-free".to_string(),
            None,
        );
        assert!(local.is_configured());
        assert!(local.is_loopback());
        assert!(!local.has_api_key());

        let remote = ModelClient::new(
            DEFAULT_BASE_URL.to_string(),
            DEFAULT_MODEL_ID.to_string(),
            None,
        );
        assert!(!remote.is_configured());
        let err = remote.chat(&[]).unwrap_err();
        assert!(err.contains("no model key configured"), "{err}");
    }

    #[test]
    fn flatten_messages_retains_multi_turn_user_reads_within_budget() {
        let mut msgs = vec![json!({"role": "system", "content": "sys instructions"})];
        // Older assistant turn (>2 turns ago) writing a huge 40 KiB script: must still compact!
        let huge_write = "w".repeat(40_000);
        msgs.push(json!({
            "role": "assistant",
            "content": json!({"tool": "project_write_file", "args": {"path": "old.luau", "content": huge_write}}).to_string()
        }));
        msgs.push(json!({"role": "user", "content": "tool_result: project_write_file: ok"}));

        // 6 subsequent turns of ~6.5 KiB `project_read_file` outputs (~39 KiB total <= 60 KiB budget).
        for turn in 1..=6 {
            msgs.push(json!({
                "role": "assistant",
                "content": format!(r#"{{"tool":"project_read_file","args":{{"path":"src/file{turn}.luau"}}}}"#)
            }));
            let pad = "a".repeat(3_000);
            let sentinel = format!("MIDDLE_SENTINEL_FILE_{turn}");
            msgs.push(json!({
                "role": "user",
                "content": format!("tool_result: project_read_file: {pad}{sentinel}{pad}")
            }));
        }

        let flat = flatten_messages(&msgs);
        assert!(
            flat.len() <= CLI_MAX_PROMPT_BYTES,
            "flattened prompt must stay <= {CLI_MAX_PROMPT_BYTES}, got {}",
            flat.len()
        );
        // Older assistant 40 KiB write is still compacted (preserving v011_agent_p1:289).
        assert!(
            flat.contains("omitted 40000 bytes from earlier turn"),
            "older assistant write must stay compacted"
        );
        // ALL 6 multi-turn user read outputs stay 100% intact with zero truncation!
        for turn in 1..=6 {
            let sentinel = format!("MIDDLE_SENTINEL_FILE_{turn}");
            assert!(
                flat.contains(&sentinel),
                "expected turn {turn} read sentinel to survive compaction"
            );
        }
        assert!(
            !flat.contains("re-read file if needed"),
            "multi-turn reads inside 60 KiB budget must not be truncated"
        );
    }

    #[test]
    fn flatten_messages_compacts_oldest_user_reads_beyond_budget_and_turn_cap() {
        // Case A: byte budget exceeded (10 turns x 9 KiB = 90 KiB > 60 KiB).
        let mut msgs = vec![json!({"role": "system", "content": "sys"})];
        for turn in 1..=10 {
            msgs.push(json!({"role": "assistant", "content": format!(r#"{{"tool":"project_read_file","args":{{"path":"f{turn:02}.luau"}}}}"#)}));
            let pad = "b".repeat(4_400);
            msgs.push(json!({
                "role": "user",
                "content": format!("tool_result: {pad}BUDGET_MARK_{turn:02}{pad}")
            }));
        }
        let flat = flatten_messages(&msgs);
        assert!(flat.len() <= CLI_MAX_PROMPT_BYTES, "got {}", flat.len());
        // Newest 6 turns (~54 KiB <= 60 KiB) stay verbatim intact.
        for turn in 5..=10 {
            assert!(flat.contains(&format!("BUDGET_MARK_{turn:02}")), "missing turn {turn}");
        }
        // Oldest turn exceeded budget and was compacted cleanly without fit_prompt chopping recent turns.
        assert!(!flat.contains("BUDGET_MARK_01"), "oldest turn should be compacted");
        assert!(flat.contains("re-read file if needed"));
        assert!(!flat.contains("of older conversation left out to fit"));

        // Case B: turn cap exceeded (10 turns x 3.5 KiB = 35 KiB <= 60 KiB, > 8 turns).
        let mut msgs_cap = vec![json!({"role": "system", "content": "sys"})];
        for turn in 1..=10 {
            msgs_cap.push(json!({"role": "assistant", "content": format!(r#"{{"tool":"project_read_file","args":{{"path":"c{turn:02}.luau"}}}}"#)}));
            let pad = "c".repeat(1_700);
            msgs_cap.push(json!({
                "role": "user",
                "content": format!("tool_result: {pad}CAP_MARK_{turn:02}{pad}")
            }));
        }
        let flat_cap = flatten_messages(&msgs_cap);
        assert!(flat_cap.len() <= CLI_MAX_PROMPT_BYTES);
        for turn in 3..=10 {
            assert!(flat_cap.contains(&format!("CAP_MARK_{turn:02}")), "missing turn {turn}");
        }
        assert!(!flat_cap.contains("CAP_MARK_01"), "turn 1 (>8 turns old) should compact");
        assert!(!flat_cap.contains("CAP_MARK_02"), "turn 2 (>8 turns old) should compact");
    }

    #[cfg(unix)]
    #[test]
    fn opencode_cli_sets_child_pwd_to_canonical_oc_dir() {
        use std::os::unix::fs::PermissionsExt;
        let nonce = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let root = std::env::temp_dir().join(format!("openro-oc-pwd-{nonce}"));
        let oc_dir = root.join("opencode-cli");
        std::fs::create_dir_all(&oc_dir).unwrap();
        let bin = root.join("fake-opencode.sh");
        std::fs::write(
            &bin,
            "#!/bin/sh\nprintf '{\"type\":\"text\",\"part\":{\"text\":\"PWD=%s\"}}\\n' \"$PWD\"\n",
        )
        .unwrap();
        let mut perms = std::fs::metadata(&bin).unwrap().permissions();
        perms.set_mode(0o755);
        std::fs::set_permissions(&bin, perms).unwrap();

        let mut client = ModelClient::opencode_cli("openai/gpt-5".to_string(), "high");
        client.oc_bin = Some(bin);
        client.oc_dir = oc_dir.clone();
        let reply = client
            .chat_opencode_cli(&[json!({"role": "user", "content": "hi"})])
            .expect("fake opencode reply");
        let expected = std::fs::canonicalize(&oc_dir).unwrap_or(oc_dir);
        assert_eq!(reply, format!("PWD={}", expected.display()));
        let _ = std::fs::remove_dir_all(&root);
    }
}