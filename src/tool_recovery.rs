//! Self-healing tool & Studio recovery diagnostics + bounded `0600` recovery log.
//!
//! Classifies Rojo/Studio sync disconnects, OpenCloud 401/429 responses,
//! Blender/Mesh timeouts, and Sober/adapter hiccups into plain-English
//! `{category, recoverable, message, next_step}` diagnostics and keeps at most
//! 100 events in `<project>/.openro/recovery-log.json` with `0600` permissions.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::io::Write;
use std::path::Path;
use std::sync::atomic::{AtomicU64, Ordering};

pub const RECOVERY_LOG_REL: &str = ".openro/recovery-log.json";
pub const MAX_RECOVERY_EVENTS: usize = 100;

static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct RecoveryDiagnostic {
    pub category: String,
    pub recoverable: bool,
    pub message: String,
    pub next_step: String,
    #[serde(default)]
    pub source: String,
    #[serde(default)]
    pub at_ms: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct HealthCheckItem {
    pub name: String,
    pub status: String,
    pub detail: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub diagnostic: Option<RecoveryDiagnostic>,
}

fn now_ms() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

/// Classify a raw tool/Studio/OpenCloud/Blender/Sober error into a plain-English diagnostic.
pub fn classify_tool_error(
    raw: &str,
    source: Option<&str>,
    secrets: &[&str],
) -> RecoveryDiagnostic {
    let scrubbed = crate::project_context::scrub_context_text(raw, secrets);
    let low = scrubbed.to_ascii_lowercase();
    let src = source.unwrap_or("studio").trim().to_string();
    let ts = now_ms();

    if low.contains("401")
        || low.contains("unauthorized")
        || low.contains("invalid api key")
        || low.contains("expired key")
        || low.contains("opencloud_api_key")
        || (low.contains("opencloud") && low.contains("403"))
    {
        return RecoveryDiagnostic {
            category: "opencloud_auth".to_string(),
            recoverable: true,
            message: "Roblox Open Cloud rejected the API key (401/403 authentication failure)."
                .to_string(),
            next_step: "Open Settings -> Roblox Open Cloud and save a fresh API key with Universe & Place write permissions."
                .to_string(),
            source: if src.is_empty() { "opencloud".to_string() } else { src },
            at_ms: ts,
        };
    }

    if low.contains("429")
        || low.contains("rate limit")
        || low.contains("too many requests")
        || low.contains("quota throttled")
    {
        return RecoveryDiagnostic {
            category: "opencloud_rate_limit".to_string(),
            recoverable: true,
            message: "Roblox Open Cloud rate-limited this request (HTTP 429).".to_string(),
            next_step: "Wait 30-60 seconds for the rate-limit window to reset, then retry publishing or DataStore sync."
                .to_string(),
            source: if src.is_empty() { "opencloud".to_string() } else { src },
            at_ms: ts,
        };
    }

    if low.contains("blender")
        || low.contains("retopo")
        || low.contains("script_timeout")
        || ((low.contains("mesh") || low.contains("glb") || low.contains("obj"))
            && (low.contains("timeout") || low.contains("timed out")))
    {
        return RecoveryDiagnostic {
            category: "blender_mesh_timeout".to_string(),
            recoverable: true,
            message: "Blender or 3D mesh generation timed out or could not complete.".to_string(),
            next_step: "Check Blender 4.x/5.x installation under Tools -> Adapters, simplify mesh poly budget, and retry."
                .to_string(),
            source: if src.is_empty() { "blender".to_string() } else { src },
            at_ms: ts,
        };
    }

    if low.contains("sober")
        || low.contains("flatpak")
        || low.contains("wayland")
        || low.contains("adapter")
        || low.contains("missing secret")
        || low.contains("xvfb")
    {
        return RecoveryDiagnostic {
            category: "sober_adapter_hiccup".to_string(),
            recoverable: true,
            message: "Sober runtime or a local tool adapter hit a temporary hiccup.".to_string(),
            next_step: "Run a health check in Tools -> Adapters or restart the confined preview session."
                .to_string(),
            source: if src.is_empty() { "adapter".to_string() } else { src },
            at_ms: ts,
        };
    }

    if low.contains("rojo")
        || low.contains("studio not connected")
        || low.contains("place is not open")
        || low.contains("mcp")
        || low.contains("companion plugin")
        || low.contains("sync conflict")
        || low.contains("connection reset")
        || low.contains("econnrefused")
        || low.contains("502")
        || low.contains("503")
        || low.contains("studio is busy")
        || low.contains("broken pipe")
    {
        return RecoveryDiagnostic {
            category: "rojo_studio_sync".to_string(),
            recoverable: true,
            message: "Roblox Studio or Rojo live sync disconnected or is not ready yet."
                .to_string(),
            next_step: "Ensure a place is open in Roblox Studio and click Connect Studio (or re-run Rojo sync)."
                .to_string(),
            source: if src.is_empty() { "studio_sync".to_string() } else { src },
            at_ms: ts,
        };
    }

    let short = scrubbed.trim();
    let msg = if short.is_empty() {
        "An unexpected tool error occurred.".to_string()
    } else {
        short.chars().take(200).collect()
    };
    RecoveryDiagnostic {
        category: "unknown".to_string(),
        recoverable: false,
        message: msg,
        next_step: "Inspect recent build logs or run a Studio health check before retrying."
            .to_string(),
        source: if src.is_empty() { "unknown".to_string() } else { src },
        at_ms: ts,
    }
}

fn ensure_private_parent(path: &Path) -> Result<(), String> {
    let parent = path
        .parent()
        .ok_or_else(|| "recovery log missing parent".to_string())?;
    if let Ok(meta) = std::fs::symlink_metadata(parent) {
        if meta.file_type().is_symlink() {
            return Err("refusing symlink .openro directory".to_string());
        }
    }
    std::fs::create_dir_all(parent).map_err(|e| format!("create .openro dir: {e}"))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(parent, std::fs::Permissions::from_mode(0o700));
    }
    Ok(())
}

fn write_log_atomic(path: &Path, events: &[RecoveryDiagnostic]) -> Result<(), String> {
    if let Ok(meta) = std::fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() {
            return Err("refusing symlink recovery log".to_string());
        }
    }
    ensure_private_parent(path)?;
    let parent = path.parent().unwrap();
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".recovery-log.tmp.{}.{seq}", std::process::id()));
    let payload = serde_json::to_string_pretty(&json!({
        "max_events": MAX_RECOVERY_EVENTS,
        "events": events,
    }))
    .map_err(|e| format!("serialize recovery log: {e}"))?;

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

    let mut f = open_res.map_err(|e| format!("create temp recovery log: {e}"))?;
    if let Err(e) = f.write_all(payload.as_bytes()).and_then(|_| f.flush()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("write temp recovery log: {e}"));
    }
    drop(f);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
    }
    std::fs::rename(&tmp, path).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("rename recovery log: {e}")
    })
}

/// Load the bounded recovery event log read-only.
pub fn load_recovery_log(project_dir: &Path) -> Vec<RecoveryDiagnostic> {
    let path = project_dir.join(RECOVERY_LOG_REL);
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
    val.get("events")
        .and_then(|e| serde_json::from_value::<Vec<RecoveryDiagnostic>>(e.clone()).ok())
        .unwrap_or_default()
}

/// Append a recovery diagnostic to `<project>/.openro/recovery-log.json`, keeping max 100 events at `0600`.
pub fn record_recovery_event(
    project_dir: &Path,
    mut event: RecoveryDiagnostic,
    secrets: &[&str],
) -> Result<Vec<RecoveryDiagnostic>, String> {
    event.message = crate::project_context::scrub_context_text(&event.message, secrets);
    event.next_step = crate::project_context::scrub_context_text(&event.next_step, secrets);
    let mut events = load_recovery_log(project_dir);
    events.push(event);
    if events.len() > MAX_RECOVERY_EVENTS {
        let drop_n = events.len() - MAX_RECOVERY_EVENTS;
        events.drain(..drop_n);
    }
    write_log_atomic(&project_dir.join(RECOVERY_LOG_REL), &events)?;
    Ok(events)
}

pub struct RecoveryProbeInput<'a> {
    pub project_id: &'a str,
    pub project_dir: &'a Path,
    pub studio_connected: bool,
    pub place_open: bool,
    pub has_opencloud_key: bool,
    pub blender_detected: bool,
    pub adapter_issues: &'a [String],
    pub sample_error: Option<&'a str>,
    pub sample_source: Option<&'a str>,
    pub secrets: &'a [&'a str],
}

fn build_health_checks(input: &RecoveryProbeInput<'_>) -> (Vec<HealthCheckItem>, Vec<RecoveryDiagnostic>) {
    let mut checks = Vec::new();
    let mut diagnostics = Vec::new();

    if input.studio_connected && input.place_open {
        checks.push(HealthCheckItem {
            name: "Studio & Rojo Sync".to_string(),
            status: "healthy".to_string(),
            detail: "Roblox Studio bridge is connected with an active place.".to_string(),
            diagnostic: None,
        });
    } else if input.studio_connected {
        let diag = classify_tool_error("place is not open in Studio MCP", Some("studio_sync"), input.secrets);
        diagnostics.push(diag.clone());
        checks.push(HealthCheckItem {
            name: "Studio & Rojo Sync".to_string(),
            status: "attention".to_string(),
            detail: diag.message.clone(),
            diagnostic: Some(diag),
        });
    } else {
        checks.push(HealthCheckItem {
            name: "Studio & Rojo Sync".to_string(),
            status: "standby".to_string(),
            detail: "Local Place engine active; live Studio bridge is offline.".to_string(),
            diagnostic: None,
        });
    }

    if input.has_opencloud_key {
        checks.push(HealthCheckItem {
            name: "Roblox Open Cloud".to_string(),
            status: "healthy".to_string(),
            detail: "Open Cloud API key configured.".to_string(),
            diagnostic: None,
        });
    } else {
        checks.push(HealthCheckItem {
            name: "Roblox Open Cloud".to_string(),
            status: "standby".to_string(),
            detail: "No Open Cloud key saved yet (needed only for cloud publish/DataStore)."
                .to_string(),
            diagnostic: None,
        });
    }

    if input.blender_detected {
        checks.push(HealthCheckItem {
            name: "Blender & 3D Mesh".to_string(),
            status: "healthy".to_string(),
            detail: "Blender binary detected for headless mesh generation.".to_string(),
            diagnostic: None,
        });
    } else {
        let diag = classify_tool_error("blender binary timeout/unavailable", Some("blender"), input.secrets);
        diagnostics.push(diag.clone());
        checks.push(HealthCheckItem {
            name: "Blender & 3D Mesh".to_string(),
            status: "attention".to_string(),
            detail: diag.message.clone(),
            diagnostic: Some(diag),
        });
    }

    if input.adapter_issues.is_empty() {
        checks.push(HealthCheckItem {
            name: "Sober & Tool Adapters".to_string(),
            status: "healthy".to_string(),
            detail: "All enabled tool adapters have required configuration.".to_string(),
            diagnostic: None,
        });
    } else {
        let joined = input.adapter_issues.join("; ");
        let diag = classify_tool_error(&format!("adapter missing secret: {joined}"), Some("adapter"), input.secrets);
        diagnostics.push(diag.clone());
        checks.push(HealthCheckItem {
            name: "Sober & Tool Adapters".to_string(),
            status: "attention".to_string(),
            detail: diag.message.clone(),
            diagnostic: Some(diag),
        });
    }

    (checks, diagnostics)
}

/// Read current recovery status & log without mutating disk.
pub fn get_recovery_status(input: &RecoveryProbeInput<'_>) -> Value {
    let (checks, diagnostics) = build_health_checks(input);
    let events = load_recovery_log(input.project_dir);
    let healthy = diagnostics.is_empty();
    json!({
        "ok": true,
        "project_id": input.project_id,
        "healthy": healthy,
        "max_events": MAX_RECOVERY_EVENTS,
        "total_events": events.len(),
        "checks": checks,
        "diagnostics": diagnostics,
        "events": events,
    })
}

/// Run a live recovery check, classify any reported or detected error, and append to the `0600` log.
pub fn run_recovery_check(input: &RecoveryProbeInput<'_>) -> Result<Value, String> {
    let (checks, mut diagnostics) = build_health_checks(input);
    if let Some(raw) = input.sample_error.map(str::trim).filter(|s| !s.is_empty()) {
        diagnostics.push(classify_tool_error(raw, input.sample_source, input.secrets));
    }
    let mut events = load_recovery_log(input.project_dir);
    if !diagnostics.is_empty() {
        for d in &diagnostics {
            events = record_recovery_event(input.project_dir, d.clone(), input.secrets)?;
        }
    } else if !input.project_dir.join(RECOVERY_LOG_REL).is_file() {
        write_log_atomic(&input.project_dir.join(RECOVERY_LOG_REL), &events)?;
    }
    let healthy = diagnostics.is_empty();
    Ok(json!({
        "ok": true,
        "project_id": input.project_id,
        "healthy": healthy,
        "checked_at_ms": now_ms(),
        "max_events": MAX_RECOVERY_EVENTS,
        "total_events": events.len(),
        "checks": checks,
        "diagnostics": diagnostics,
        "events": events,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn classifies_all_required_error_categories() {
        let rojo = classify_tool_error("Rojo sync ECONNREFUSED on 127.0.0.1:34872", None, &[]);
        assert_eq!(rojo.category, "rojo_studio_sync");
        assert!(rojo.recoverable);

        let oc_401 = classify_tool_error("OpenCloud HTTP 401 Unauthorized for key rblx_oc_secret999", None, &["rblx_oc_secret999"]);
        assert_eq!(oc_401.category, "opencloud_auth");
        assert!(oc_401.recoverable);
        assert!(!oc_401.message.contains("rblx_oc_secret999"));

        let oc_429 = classify_tool_error("OpenCloud returned HTTP 429 Too Many Requests", None, &[]);
        assert_eq!(oc_429.category, "opencloud_rate_limit");
        assert!(oc_429.recoverable);

        let blender = classify_tool_error("Blender mesh generation timed out after 90s", None, &[]);
        assert_eq!(blender.category, "blender_mesh_timeout");
        assert!(blender.recoverable);

        let sober = classify_tool_error("Sober flatpak wayland socket disconnect", None, &[]);
        assert_eq!(sober.category, "sober_adapter_hiccup");
        assert!(sober.recoverable);
    }

    #[test]
    fn recovery_log_bounds_at_100_and_sets_0600() {
        let root = crate::config::scratch_root().join(format!("openro-rec-unit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();

        for i in 0..115 {
            let d = classify_tool_error(&format!("Rojo sync disconnect #{i}"), Some("rojo"), &[]);
            record_recovery_event(&root, d, &[]).unwrap();
        }
        let events = load_recovery_log(&root);
        assert_eq!(events.len(), MAX_RECOVERY_EVENTS);
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(root.join(RECOVERY_LOG_REL))
                .unwrap()
                .permissions()
                .mode()
                & 0o777;
            assert_eq!(mode, 0o600);
        }
        let _ = std::fs::remove_dir_all(&root);
    }
}
