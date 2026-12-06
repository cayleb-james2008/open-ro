//! Embedded shared headless Camoufox browser manager for Open-Ro.
//!
//! Shares a single persistent Camoufox profile across all Open-Ro sessions
//! (`~/.local/share/openro/camoufox-profile`, override via `OPENRO_CAMOUFOX_PROFILE_DIR`)
//! so the owner can sign in once (Tripo Studio, ChatGPT, Creator Hub, etc.)
//! and let headless automation reuse that session safely behind an advisory lock.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::{Child, Stdio};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

pub const CAMOUFOX_SCRIPT: &str = include_str!("camoufox_browser.py");
pub const DEFAULT_TRIPO_CANVAS_URL: &str = "https://studio.tripo3d.ai/canvas";

pub const LOGIN_PRESETS: [(&str, &str, &str); 3] = [
    ("tripo", "Tripo Agentic Canvas", DEFAULT_TRIPO_CANVAS_URL),
    ("chatgpt", "ChatGPT", "https://chatgpt.com"),
    ("roblox", "Roblox Creator Hub", "https://create.roblox.com/dashboard/creations"),
];

static LOGIN_CHILD: OnceLock<Mutex<Option<(Child, String)>>> = OnceLock::new();
static CONFIGURED_CANVAS_URL: OnceLock<Mutex<Option<String>>> = OnceLock::new();

fn login_lock() -> &'static Mutex<Option<(Child, String)>> {
    LOGIN_CHILD.get_or_init(|| Mutex::new(None))
}

fn canvas_url_lock() -> &'static Mutex<Option<String>> {
    CONFIGURED_CANVAS_URL.get_or_init(|| Mutex::new(None))
}

/// Validate a Tripo Agentic Canvas URL (must start with `https://studio.tripo3d.ai/`).
pub fn validate_tripo_canvas_url(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() || trimmed.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return Err("Tripo Canvas URL cannot be empty or contain whitespace.".to_string());
    }
    let low = trimmed.to_ascii_lowercase();
    if !low.starts_with("https://studio.tripo3d.ai/") && low != "https://studio.tripo3d.ai" {
        return Err("Tripo Agentic Canvas URL must start with https://studio.tripo3d.ai/".to_string());
    }
    if trimmed.contains('@') {
        return Err("Tripo Canvas URL must not embed credentials.".to_string());
    }
    Ok(trimmed.to_string())
}

pub fn set_tripo_canvas_url(url: Option<String>) {
    let mut guard = canvas_url_lock().lock().unwrap_or_else(|e| e.into_inner());
    *guard = url
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty());
}

pub fn active_tripo_canvas_url() -> String {
    if let Ok(guard) = canvas_url_lock().lock() {
        if let Some(u) = guard.as_ref() {
            if !u.trim().is_empty() {
                return u.clone();
            }
        }
    }
    if let Ok(env_url) = std::env::var("OPENRO_TRIPO_CANVAS_URL") {
        let trimmed = env_url.trim();
        if !trimmed.is_empty() {
            return trimmed.to_string();
        }
    }
    DEFAULT_TRIPO_CANVAS_URL.to_string()
}

/// Shared persistent Camoufox profile directory (never in `/tmp`).
pub fn default_profile_dir() -> PathBuf {
    if let Ok(raw) = std::env::var("OPENRO_CAMOUFOX_PROFILE_DIR") {
        let p = PathBuf::from(raw.trim());
        if !p.as_os_str().is_empty() && p != Path::new("/tmp") && !p.starts_with("/tmp/") {
            return p;
        }
    }
    if let Ok(xdg) = std::env::var("XDG_DATA_HOME") {
        let p = PathBuf::from(xdg.trim());
        if !p.as_os_str().is_empty() && p != Path::new("/tmp") && !p.starts_with("/tmp/") {
            return p.join("openro").join("camoufox-profile");
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        let p = PathBuf::from(home.trim());
        if !p.as_os_str().is_empty() {
            return p.join(".local").join("share").join("openro").join("camoufox-profile");
        }
    }
    crate::config::scratch_root().join("camoufox-profile")
}

/// Validate a service shortcut or explicit `https://` login URL.
pub fn validate_login_url(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() || trimmed.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return Err("Login URL cannot be empty or contain whitespace.".to_string());
    }
    let low = trimmed.to_ascii_lowercase();
    if matches!(
        low.as_str(),
        "tripo" | "tripo_studio" | "tripo-studio" | "tripo_canvas" | "tripo-canvas" | "canvas"
    ) {
        return Ok(active_tripo_canvas_url());
    }
    for (id, _label, preset_url) in LOGIN_PRESETS {
        if low == id {
            return Ok(preset_url.to_string());
        }
    }
    if !low.starts_with("https://") {
        return Err("Shared Camoufox login URL must start with https:// or match a known service preset (tripo, chatgpt, roblox).".to_string());
    }
    let after_scheme = &trimmed["https://".len()..];
    let authority = after_scheme.split('/').next().unwrap_or("");
    if authority.is_empty() || authority.contains('@') {
        return Err("Login URL must include a valid hostname and must not embed credentials.".to_string());
    }
    Ok(trimmed.to_string())
}

fn python_has_camoufox(py: &Path) -> bool {
    crate::spawn::host(py)
        .args([
            "-c",
            "import camoufox.sync_api, playwright; from importlib.metadata import version; v = tuple(int(x) for x in version('playwright').split('.')[:2]); assert v < (1, 65)",
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .is_ok_and(|s| s.success())
}

fn python_has_camoufox_any(py: &Path) -> bool {
    crate::spawn::host(py)
        .args(["-c", "import camoufox.sync_api"])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .is_ok_and(|s| s.success())
}

/// Locate a Python 3 interpreter with a Camoufox-compatible Playwright build.
pub fn camoufox_python_bin() -> Option<PathBuf> {
    // The Settings screen asks on every open and the search starts up to six
    // Python processes, so reuse the answer for a minute.
    static CACHE: std::sync::Mutex<Option<(std::time::Instant, Option<PathBuf>)>> = std::sync::Mutex::new(None);
    if let Ok(c) = CACHE.lock() {
        if let Some((at, found)) = c.as_ref() {
            if at.elapsed() < std::time::Duration::from_secs(60) {
                return found.clone();
            }
        }
    }
    let found = camoufox_python_bin_now();
    if let Ok(mut c) = CACHE.lock() {
        *c = Some((std::time::Instant::now(), found.clone()));
    }
    found
}

fn camoufox_python_bin_now() -> Option<PathBuf> {
    for env_key in ["OPENRO_CAMOUFOX_PYTHON", "OPENRO_SHARED_BROWSER_PY"] {
        if let Ok(raw) = std::env::var(env_key) {
            let p = PathBuf::from(raw.trim());
            if p.is_file() && python_has_camoufox_any(&p) {
                return Some(p);
            }
        }
    }
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Ok(home) = std::env::var("HOME") {
        let h = PathBuf::from(home.trim());
        candidates.push(h.join("Work/services/shared-browser/.venv/bin/python"));
        candidates.push(h.join(".local/share/shared-browser/venv/bin/python"));
    }
    candidates.push(PathBuf::from("python3"));
    candidates.push(PathBuf::from("/usr/bin/python3"));
    candidates.push(PathBuf::from("python"));

    for p in &candidates {
        if (p.is_file() || p.components().count() == 1) && python_has_camoufox(p) {
            return Some(p.clone());
        }
    }
    for p in &candidates {
        if (p.is_file() || p.components().count() == 1) && python_has_camoufox_any(p) {
            return Some(p.clone());
        }
    }
    None
}

fn write_runtime_script() -> Result<PathBuf, String> {
    let dir = crate::config::scratch_root().join("camoufox-runtime");
    if dir == Path::new("/tmp") || dir.starts_with("/tmp/") {
        return Err("camoufox runtime path must not be inside /tmp".to_string());
    }
    std::fs::create_dir_all(&dir).map_err(|e| format!("create camoufox runtime dir: {e}"))?;
    let script = dir.join("camoufox_browser.py");
    std::fs::write(&script, CAMOUFOX_SCRIPT).map_err(|e| format!("write camoufox_browser.py: {e}"))?;
    Ok(script)
}

fn reap_or_active_login() -> Option<(u32, String)> {
    let mut guard = login_lock().lock().unwrap_or_else(|e| e.into_inner());
    if let Some((mut child, url)) = guard.take() {
        match child.try_wait() {
            Ok(Some(_)) => return None,
            Ok(None) => {
                let pid = child.id();
                *guard = Some((child, url.clone()));
                return Some((pid, url));
            }
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
    None
}

fn extract_last_json_line(stdout: &str) -> Option<Value> {
    for line in stdout.lines().rev() {
        let t = line.trim();
        if t.starts_with('{') {
            if let Ok(v) = serde_json::from_str::<Value>(t) {
                return Some(v);
            }
        }
    }
    None
}

fn run_camoufox_command(args: &[String], timeout_secs: u64) -> Result<Value, String> {
    let py = camoufox_python_bin().ok_or_else(|| {
        "Python Camoufox runtime is unavailable (install `camoufox` for python3 or set OPENRO_CAMOUFOX_PYTHON).".to_string()
    })?;
    let script = write_runtime_script()?;
    let mut child = crate::spawn::host(&py)
        .arg(&script)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("spawn Camoufox helper: {e}"))?;

    let deadline = Instant::now() + Duration::from_secs(timeout_secs.max(5));
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) => {
                if Instant::now() >= deadline {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err(format!("Shared Camoufox helper timed out after {timeout_secs}s"));
                }
                std::thread::sleep(Duration::from_millis(120));
            }
            Err(e) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(format!("wait Camoufox helper: {e}"));
            }
        }
    }
    let output = child
        .wait_with_output()
        .map_err(|e| format!("collect Camoufox output: {e}"))?;
    let stdout = String::from_utf8_lossy(&output.stdout);
    if let Some(val) = extract_last_json_line(&stdout) {
        return Ok(val);
    }
    let stderr = String::from_utf8_lossy(&output.stderr);
    Err(format!(
        "Shared Camoufox helper exited {} without JSON: {}",
        output.status,
        stderr.trim()
    ))
}

/// Inspect embedded shared Camoufox status without modifying session files.
pub fn browser_status(check_tripo: bool) -> Value {
    let profile_dir = default_profile_dir();
    let profile_initialized = ["cookies.sqlite", "places.sqlite", "prefs.js"]
        .iter()
        .any(|f| profile_dir.join(f).is_file());
    let active_login = reap_or_active_login();
    let py = camoufox_python_bin();
    let mut tripo_studio = Value::Null;
    if check_tripo && py.is_some() && active_login.is_none() {
        let canvas_url = active_tripo_canvas_url();
        let args = vec![
            "status".to_string(),
            "--profile".to_string(),
            profile_dir.to_string_lossy().to_string(),
            "--canvas-url".to_string(),
            canvas_url,
            "--check-tripo".to_string(),
        ];
        if let Ok(v) = run_camoufox_command(&args, 60) {
            if !v["tripo_studio"].is_null() {
                tripo_studio = v["tripo_studio"].clone();
            }
        }
    }
    let canvas_url = active_tripo_canvas_url();
    let presets: Vec<Value> = LOGIN_PRESETS
        .iter()
        .map(|(id, label, url)| {
            let eff_url = if *id == "tripo" { canvas_url.as_str() } else { *url };
            json!({ "id": id, "label": label, "url": eff_url })
        })
        .collect();
    json!({
        "ok": true,
        "engine": "camoufox",
        "mode": "embedded_headless_shared",
        "tripo_canvas_url": canvas_url,
        "camoufox_installed": py.is_some(),
        "python_bin": py.map(|p| p.to_string_lossy().to_string()),
        "profile_dir": profile_dir.to_string_lossy().to_string(),
        "profile_initialized": profile_initialized,
        "login_window_open": active_login.is_some(),
        "login_window_pid": active_login.as_ref().map(|(pid, _)| *pid),
        "login_window_url": active_login.as_ref().map(|(_, u)| u.clone()),
        "tripo_studio": tripo_studio,
        "presets": presets,
    })
}

/// Open a headed Camoufox window attached to the shared profile so the user can sign in once.
pub fn open_login_window(url_or_service: &str) -> Result<Value, String> {
    let url = validate_login_url(url_or_service)?;
    if let Some((pid, existing_url)) = reap_or_active_login() {
        return Ok(json!({
            "ok": true,
            "already_open": true,
            "pid": pid,
            "url": existing_url,
            "login_window_open": true,
            "profile_dir": default_profile_dir().to_string_lossy().to_string(),
            "message": "Shared Camoufox login window is already open.",
        }));
    }
    let py = camoufox_python_bin().ok_or_else(|| {
        "Python Camoufox runtime is unavailable (install `camoufox` for python3 or set OPENRO_CAMOUFOX_PYTHON).".to_string()
    })?;
    let script = write_runtime_script()?;
    let profile_dir = default_profile_dir();
    std::fs::create_dir_all(&profile_dir)
        .map_err(|e| format!("create shared Camoufox profile dir: {e}"))?;

    let mut child = crate::spawn::host(&py)
        .arg(&script)
        .args([
            "login",
            "--url",
            &url,
            "--profile",
            &profile_dir.to_string_lossy(),
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("spawn Camoufox login window: {e}"))?;

    std::thread::sleep(Duration::from_millis(200));
    if let Ok(Some(status)) = child.try_wait() {
        let mut msg = format!("Camoufox login window exited immediately ({status})");
        if let Some(mut err_pipe) = child.stderr.take() {
            let mut buf = String::new();
            let _ = std::io::Read::read_to_string(&mut err_pipe, &mut buf);
            if !buf.trim().is_empty() {
                msg.push_str(&format!(": {}", buf.trim()));
            }
        }
        return Err(msg);
    }

    let pid = child.id();
    let mut guard = login_lock().lock().unwrap_or_else(|e| e.into_inner());
    *guard = Some((child, url.clone()));

    Ok(json!({
        "ok": true,
        "pid": pid,
        "url": url,
        "login_window_open": true,
        "profile_dir": profile_dir.to_string_lossy().to_string(),
        "message": "Opened shared Camoufox login window. Sign in, then close the window to save cookies for headless runs.",
    }))
}

/// Terminate and reap ONLY the tracked shared Camoufox login child process.
pub fn close_login_window() -> Result<Value, String> {
    let mut guard = login_lock().lock().unwrap_or_else(|e| e.into_inner());
    let Some((mut child, url)) = guard.take() else {
        return Ok(json!({
            "ok": true,
            "closed": false,
            "login_window_open": false,
            "message": "No shared Camoufox login window is open.",
        }));
    };
    let pid = child.id();
    let _ = child.kill();
    let _ = child.wait();
    Ok(json!({
        "ok": true,
        "closed": true,
        "pid": pid,
        "url": url,
        "login_window_open": false,
        "message": "Closed shared Camoufox login window.",
    }))
}

/// Drive Tripo Agentic Canvas (`plan` or `run`) via shared headless Camoufox.
pub fn run_tripo_canvas_action(
    action: &str,
    prompt: Option<&str>,
    images: &[PathBuf],
    out_glb: Option<&Path>,
    retopo_tris: Option<u32>,
    preset: Option<&str>,
    canvas_url_override: Option<&str>,
    timeout_secs: u64,
) -> Result<Value, String> {
    if reap_or_active_login().is_some() {
        return Err(
            "Shared Camoufox login window is still open; close it after signing in before running headless Tripo Agentic Canvas."
                .to_string(),
        );
    }
    let profile_dir = default_profile_dir();
    let canvas_url = match canvas_url_override.map(str::trim).filter(|s| !s.is_empty()) {
        Some(u) => validate_tripo_canvas_url(u)?,
        None => active_tripo_canvas_url(),
    };
    let eff_action = action.trim().to_ascii_lowercase();
    let subcmd = if eff_action == "plan" {
        "canvas-plan"
    } else {
        "canvas-run"
    };
    let mut args = vec![
        subcmd.to_string(),
        "--profile".to_string(),
        profile_dir.to_string_lossy().to_string(),
        "--canvas-url".to_string(),
        canvas_url,
        "--timeout".to_string(),
        timeout_secs.max(30).to_string(),
    ];
    if subcmd == "canvas-run" {
        let glb = out_glb.ok_or_else(|| "canvas-run requires out_glb path".to_string())?;
        args.push("--out".to_string());
        args.push(glb.to_string_lossy().to_string());
        args.push("--pbr".to_string());
        if let Some(tris) = retopo_tris.filter(|t| *t > 0) {
            args.push("--retopo-tris".to_string());
            args.push(tris.to_string());
        }
    }
    if let Some(pre) = preset.map(str::trim).filter(|s| !s.is_empty()) {
        args.push("--preset".to_string());
        args.push(pre.to_string());
    }
    for img in images {
        args.push("--image".to_string());
        args.push(img.to_string_lossy().to_string());
    }
    if let Some(p) = prompt.map(str::trim).filter(|s| !s.is_empty()) {
        args.push("--prompt".to_string());
        args.push(p.to_string());
    }
    let res = run_camoufox_command(&args, timeout_secs.saturating_add(30))?;
    if res.get("ok").and_then(Value::as_bool) != Some(true) {
        let msg = res
            .get("message")
            .or_else(|| res.get("error"))
            .and_then(Value::as_str)
            .unwrap_or("Tripo Agentic Canvas run did not complete");
        return Err(msg.to_string());
    }
    if subcmd == "canvas-run" {
        if let Some(glb) = out_glb {
            if !glb.is_file() {
                return Err(format!(
                    "Tripo Agentic Canvas reported success but GLB is missing at {}",
                    glb.display()
                ));
            }
        }
    }
    Ok(res)
}

/// Run headless Tripo Agentic Canvas 3D generation using the shared persistent Camoufox profile.
pub fn run_tripo_studio_generate(
    images: &[PathBuf],
    prompt: Option<&str>,
    out_glb: &Path,
    timeout_secs: u64,
) -> Result<Value, String> {
    run_tripo_canvas_action(
        "run",
        prompt,
        images,
        Some(out_glb),
        Some(6500),
        Some("roblox_prop"),
        None,
        timeout_secs,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_profile_dir_is_never_tmp() {
        let dir = default_profile_dir();
        assert_ne!(dir, Path::new("/tmp"));
        assert!(
            !dir.starts_with("/tmp/"),
            "Camoufox profile directory must stay off /tmp: {}",
            dir.display()
        );
        assert!(dir.to_string_lossy().contains("camoufox-profile"));
    }

    #[test]
    fn validate_login_url_presets_and_scheme_safety() {
        assert_eq!(validate_login_url("tripo").unwrap(), active_tripo_canvas_url());
        assert_eq!(validate_login_url("tripo_canvas").unwrap(), active_tripo_canvas_url());
        assert_eq!(validate_login_url("chatgpt").unwrap(), "https://chatgpt.com");
        assert_eq!(
            validate_login_url("roblox").unwrap(),
            "https://create.roblox.com/dashboard/creations"
        );
        assert_eq!(
            validate_tripo_canvas_url("https://studio.tripo3d.ai/canvas/projects/01a241cf-965a-73ab-b978-a086fe6fcbc8").unwrap(),
            "https://studio.tripo3d.ai/canvas/projects/01a241cf-965a-73ab-b978-a086fe6fcbc8"
        );
        assert!(validate_tripo_canvas_url("https://evil.example.com/canvas").is_err());
        assert!(validate_login_url("http://studio.tripo3d.ai").is_err());
        assert!(validate_login_url("file:///etc/passwd").is_err());
        assert!(validate_login_url("javascript:alert(1)").is_err());
        assert!(validate_login_url("https://user:pass@studio.tripo3d.ai").is_err());
    }

    #[test]
    fn browser_status_returns_structured_fields() {
        let snap = browser_status(false);
        assert_eq!(snap["ok"], json!(true));
        assert_eq!(snap["engine"], json!("camoufox"));
        assert_eq!(snap["mode"], json!("embedded_headless_shared"));
        assert!(snap["profile_dir"].as_str().unwrap_or("").contains("camoufox-profile"));
        assert!(snap["presets"].as_array().is_some_and(|a| a.len() == 3));
    }
}
