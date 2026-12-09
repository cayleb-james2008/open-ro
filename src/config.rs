//! Persistent runtime configuration (`data_dir/config.json`) for live Model
//! provider and Roblox Studio backend switching from the Settings UI.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};

/// Root directory for OpenRO's runtime scratch/work directories.
///
/// `/tmp` is **not** used: the only thing that belongs there is the X11 socket
/// directory (`/tmp/.X11-unix`), which the X11 specification requires. Work
/// directories (sandbox runs, proofs, baseplates, agent assets) live here instead:
/// `$TMPDIR/openro` when `TMPDIR` points somewhere other than `/tmp`, otherwise the
/// user's cache directory, otherwise `/var/tmp/oc-scratch`.
/// Tests that change process env vars (shared by every test thread) hold this.
#[cfg(test)]
pub(crate) static TEST_ENV_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

pub fn scratch_root() -> PathBuf {
    if let Some(dir) = std::env::var_os("TMPDIR") {
        let path = PathBuf::from(dir);
        if !path.as_os_str().is_empty() && path != Path::new("/tmp") {
            return path.join("openro");
        }
    }
    if let Some(dir) = std::env::var_os("XDG_CACHE_HOME") {
        let path = PathBuf::from(dir);
        if !path.as_os_str().is_empty() {
            return path.join("openro").join("scratch");
        }
    }
    if let Some(home) = std::env::var_os("HOME") {
        let path = PathBuf::from(home);
        if !path.as_os_str().is_empty() {
            return path.join(".cache").join("openro").join("scratch");
        }
    }
    PathBuf::from("/var/tmp/oc-scratch/openro")
}

#[derive(Clone, Debug, Default)]
pub struct RuntimeConfig {
    /// `"antigravity"` | `"openai"`
    pub provider: Option<String>,
    pub base_url: Option<String>,
    pub model_id: Option<String>,
    /// Optional "If my AI fails, try:" backup (`antigravity`, `opencode-go`, `opencode`,
    /// `openai-codex`). None unless the person picks one.
    pub backup_provider: Option<String>,
    /// The model key. Kept in the protected secrets folder (not `config.json`, which the
    /// programs OpenRO starts can read), together with the address it was saved for.
    pub api_key: Option<String>,
    /// [`url_origin`] of the address `api_key` belongs to. The key is used only there.
    pub api_key_origin: Option<String>,
    pub mcp_command: Option<String>,
    /// `"auto"` | `"local_place"` | `"studio_mcp"`
    pub workspace_mode: Option<String>,
    /// `"muted"` (default for all agent automation) | `"unmuted"` (explicit playtest only).
    pub studio_audio_mode: Option<String>,
    /// Optional Google Gemini / Nano Banana image generation key.
    pub gemini_api_key: Option<String>,
    /// Optional OpenAI image generation key.
    pub openai_image_api_key: Option<String>,
    /// `"auto"` | `"gemini"` | `"openai"`
    pub image_provider: Option<String>,
    /// `"tripo_studio"` (default shared Camoufox) | `"tripo_api"` (OpenAPI v3) | `"blender_mcp"` (free).
    pub model3d_provider: Option<String>,
    /// Tripo model version (`v3.1-20260211`, `v3.0-20250812`, `P2-20260801`, `P1-20260311`).
    pub tripo_model: Option<String>,
    /// Optional Tripo Agentic Canvas project URL (`https://studio.tripo3d.ai/canvas/projects/...`).
    pub tripo_canvas_url: Option<String>,
    /// Per-user saved preferred art workflow (`"pixel-sprite-forge"` | `"poster-character-swap"` | custom slug).
    pub preferred_art_workflow: Option<String>,
}

impl RuntimeConfig {
    pub fn load(dir: &Path) -> Self {
        let path = dir.join("config.json");
        let Ok(text) = std::fs::read_to_string(&path) else {
            return RuntimeConfig::default();
        };
        let Ok(v) = serde_json::from_str::<Value>(&text) else {
            return RuntimeConfig::default();
        };
        let str_opt = |k: &str| {
            v.get(k)
                .and_then(|x| x.as_str())
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
        };
        let base_url = str_opt("base_url");
        let (api_key, api_key_origin) = load_model_key(dir, &v, base_url.as_deref());
        RuntimeConfig {
            provider: str_opt("provider"),
            base_url,
            model_id: str_opt("model_id"),
            backup_provider: str_opt("backup_provider"),
            api_key,
            api_key_origin,
            mcp_command: str_opt("mcp_command"),
            workspace_mode: str_opt("workspace_mode"),
            studio_audio_mode: str_opt("studio_audio_mode"),
            gemini_api_key: str_opt("gemini_api_key"),
            openai_image_api_key: str_opt("openai_image_api_key"),
            image_provider: str_opt("image_provider"),
            model3d_provider: str_opt("model3d_provider"),
            tripo_model: str_opt("tripo_model"),
            tripo_canvas_url: str_opt("tripo_canvas_url"),
            preferred_art_workflow: str_opt("preferred_art_workflow"),
        }
    }

    pub fn save(&self, dir: &Path) -> Result<(), String> {
        std::fs::create_dir_all(dir).map_err(|e| format!("create config dir: {e}"))?;
        let path = dir.join("config.json");
        let tmp = dir.join("config.json.tmp");
        let val = json!({
            "provider": self.provider,
            "base_url": self.base_url,
            "model_id": self.model_id,
            "backup_provider": self.backup_provider,
            "mcp_command": self.mcp_command,
            "workspace_mode": self.workspace_mode,
            "studio_audio_mode": self.studio_audio_mode,
            "gemini_api_key": self.gemini_api_key,
            "openai_image_api_key": self.openai_image_api_key,
            "image_provider": self.image_provider,
            "model3d_provider": self.model3d_provider,
            "tripo_model": self.tripo_model,
            "tripo_canvas_url": self.tripo_canvas_url,
            "preferred_art_workflow": self.preferred_art_workflow,
        });
        let body = serde_json::to_string_pretty(&val)
            .map_err(|e| format!("serialize config: {e}"))?;
        std::fs::write(&tmp, body).map_err(|e| format!("write config: {e}"))?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
        }
        std::fs::rename(&tmp, &path).map_err(|e| format!("commit config: {e}"))?;
        let store = crate::secrets::SecretStore::for_data_dir(dir);
        // Only a key with its address is written. Clearing is explicit
        // ([`RuntimeConfig::clear_saved_model_key`]): a config without a usable key (say
        // another instance sharing `OPENRO_SECRETS_DIR` on another address) must not
        // wipe the stored one.
        if let (Some(k), Some(o)) = (&self.api_key, &self.api_key_origin) {
            store.set(crate::secrets::MODEL_KEY, k)?;
            store.set(crate::secrets::MODEL_KEY_ORIGIN, o)?;
        }
        Ok(())
    }

    /// Remove the stored model key and its address (Settings "clear", or a key dropped
    /// because the model moved to another address).
    pub fn clear_saved_model_key(dir: &Path) -> Result<(), String> {
        let store = crate::secrets::SecretStore::for_data_dir(dir);
        store.clear(crate::secrets::MODEL_KEY)?;
        store.clear(crate::secrets::MODEL_KEY_ORIGIN)
    }

    /// The saved model key, if it belongs to `base_url`.
    pub fn model_key_for(&self, base_url: &str) -> Option<String> {
        let origin = url_origin(base_url)?;
        (self.api_key_origin.as_deref() == Some(origin.as_str())).then(|| self.api_key.clone()).flatten()
    }
}

/// True for a local test server address: `http://127.0.0.1:<port>`, parsed, not
/// matched as text (`http://127.0.0.1:1@elsewhere` is elsewhere).
pub fn is_loopback_test_base(url: &str) -> bool {
    url_origin(url)
        .and_then(|o| o.strip_prefix("http://127.0.0.1:").map(|port| !port.is_empty() && port.bytes().all(|b| b.is_ascii_digit())))
        .unwrap_or(false)
}

/// `scheme://host:port`, lower-cased, with the default port filled in: the unit a key is
/// bound to. `None` for anything that is not an http(s) URL.
pub fn url_origin(url: &str) -> Option<String> {
    let url = url.trim();
    // Refuse anything a URL parser could read differently from this one: a backslash
    // (WHATWG treats it as `/` in http URLs, so `https://evil\\@good/` goes to `evil`),
    // credentials, whitespace, control characters and percent-escapes in the host.
    if url.chars().any(|c| c == '\\' || c.is_whitespace() || c.is_control()) {
        return None;
    }
    let (scheme, rest) = url.split_once("://")?;
    let scheme = scheme.to_ascii_lowercase();
    let default_port = match scheme.as_str() {
        "http" => 80,
        "https" => 443,
        _ => return None,
    };
    let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
    if authority.contains('@') {
        return None;
    }
    let host_port = authority.to_ascii_lowercase();
    if host_port.is_empty() || !host_port.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | ':' | '[' | ']')) {
        return None;
    }
    let (host, port) = if let Some(end) = host_port.strip_prefix('[').and_then(|h| h.find(']')) {
        let host = &host_port[..end + 2];
        let port = host_port[end + 2..].strip_prefix(':').map(str::to_string);
        (host.to_string(), port)
    } else {
        match host_port.rsplit_once(':') {
            Some((h, p)) => (h.to_string(), Some(p.to_string())),
            None => (host_port.clone(), None),
        }
    };
    let port: u16 = match port {
        Some(p) => p.parse().ok()?,
        None => default_port,
    };
    Some(format!("{scheme}://{host}:{port}"))
}

/// The model key and its address from the secrets folder. A key still in an older
/// `config.json` moves there once, bound to the address saved beside it. A key whose
/// address is not `base_url` (say `config.json` was edited to point elsewhere) is not
/// returned.
fn load_model_key(dir: &Path, json: &Value, base_url: Option<&str>) -> (Option<String>, Option<String>) {
    let store = crate::secrets::SecretStore::for_data_dir(dir);
    let effective = base_url.unwrap_or(crate::model::DEFAULT_BASE_URL);
    let legacy = json.get("api_key").and_then(Value::as_str).map(str::trim).filter(|k| !k.is_empty());
    if let Some(k) = legacy {
        if store.get(crate::secrets::MODEL_KEY).is_none() {
            if let Some(origin) = url_origin(effective) {
                if store.set(crate::secrets::MODEL_KEY, k).is_ok() && store.set(crate::secrets::MODEL_KEY_ORIGIN, &origin).is_ok() {
                    remove_legacy_key(dir, json);
                }
            }
        } else {
            remove_legacy_key(dir, json);
        }
    }
    let key = store.get(crate::secrets::MODEL_KEY);
    let origin = store.get(crate::secrets::MODEL_KEY_ORIGIN);
    match (key, origin) {
        (Some(k), Some(o)) if url_origin(effective).as_deref() == Some(o.as_str()) => (Some(k), Some(o)),
        (Some(_), Some(o)) => {
            eprintln!("openro: the saved model key belongs to {o}, not the model address in config.json, so it is not used");
            (None, None)
        }
        _ => (None, None),
    }
}

fn remove_legacy_key(dir: &Path, json: &Value) {
    let mut v = json.clone();
    if let Some(obj) = v.as_object_mut() {
        obj.remove("api_key");
    }
    if let Ok(body) = serde_json::to_string_pretty(&v) {
        let tmp = dir.join("config.json.tmp");
        if std::fs::write(&tmp, body).is_ok() {
            let _ = std::fs::rename(&tmp, dir.join("config.json"));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn origins_compare_where_a_request_goes() {
        assert_eq!(url_origin("https://API.example.com/v1").as_deref(), Some("https://api.example.com:443"));
        assert_eq!(url_origin("https://api.example.com:443/x"), url_origin("https://api.example.com"));
        assert_ne!(url_origin("https://api.example.com"), url_origin("http://api.example.com"));
        assert_ne!(url_origin("https://api.example.com"), url_origin("https://api.example.com.evil.test"));
        assert_eq!(url_origin("https://user@evil.test/v1"), None);
        assert_eq!(url_origin("https://evil.test\\@models.example.test/v1"), None);
        assert_eq!(url_origin("https://evil.test%2f@models.example.test/v1"), None);
        assert_eq!(url_origin("https://models.example.test /v1"), None);
        assert_eq!(url_origin("http://[::1]:8080/v1").as_deref(), Some("http://[::1]:8080"));
        assert_eq!(url_origin("agy://antigravity"), None);
    }

    #[test]
    fn scratch_root_is_never_tmp() {
        let root = scratch_root();
        assert_ne!(root, Path::new("/tmp"));
        assert!(
            !root.starts_with("/tmp/"),
            "work directories must not land in /tmp: {}",
            root.display()
        );
        assert!(!root.as_os_str().is_empty());
    }

    #[test]
    fn preferred_art_workflow_persists_in_runtime_config() {
        let d = scratch_root().join(format!("cfg-wf-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        let cfg = RuntimeConfig {
            preferred_art_workflow: Some("pixel-sprite-forge".into()),
            ..Default::default()
        };
        cfg.save(&d).unwrap();
        let loaded = RuntimeConfig::load(&d);
        assert_eq!(loaded.preferred_art_workflow.as_deref(), Some("pixel-sprite-forge"));
        let _ = std::fs::remove_dir_all(&d);
    }
}
