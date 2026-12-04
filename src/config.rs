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
    pub api_key: Option<String>,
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
        RuntimeConfig {
            provider: str_opt("provider"),
            base_url: str_opt("base_url"),
            model_id: str_opt("model_id"),
            api_key: str_opt("api_key"),
            mcp_command: str_opt("mcp_command"),
            workspace_mode: str_opt("workspace_mode"),
            studio_audio_mode: str_opt("studio_audio_mode"),
            gemini_api_key: str_opt("gemini_api_key"),
            openai_image_api_key: str_opt("openai_image_api_key"),
            image_provider: str_opt("image_provider"),
            model3d_provider: str_opt("model3d_provider"),
            tripo_model: str_opt("tripo_model"),
            tripo_canvas_url: str_opt("tripo_canvas_url"),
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
            "api_key": self.api_key,
            "mcp_command": self.mcp_command,
            "workspace_mode": self.workspace_mode,
            "studio_audio_mode": self.studio_audio_mode,
            "gemini_api_key": self.gemini_api_key,
            "openai_image_api_key": self.openai_image_api_key,
            "image_provider": self.image_provider,
            "model3d_provider": self.model3d_provider,
            "tripo_model": self.tripo_model,
            "tripo_canvas_url": self.tripo_canvas_url,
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
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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
}
