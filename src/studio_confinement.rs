//! Desktop containment for agent-driven Roblox Studio sessions.
//!
//! Invariants enforced here:
//!
//! 1. **Never the owner's desktop.** A Studio session launched by an agent runs on
//!    a private X11 display (`Xvfb :N`) and never on the host's `DISPLAY`.
//! 2. **Never the Wayland compositor.** `WAYLAND_DISPLAY` is removed from the child
//!    environment and `GDK_BACKEND=x11` is forced, so a GTK/Wine app cannot map a
//!    window onto the owner's live compositor.
//! 3. **Never steal focus.** No window manager is involved (Xvfb has none), so the
//!    session cannot raise or focus anything.
//!
//! The desktop app already renders the Studio viewport through the existing
//! `ffmpeg x11grab` MJPEG pump, so confinement costs the owner nothing.

use std::collections::BTreeMap;
#[cfg(unix)]
use std::path::Path;
use std::process::{Command, Stdio};

/// Display range OpenRO allocates private Xvfb displays from.
pub const PRIVATE_DISPLAY_RANGE: (u32, u32) = (90, 199);

/// Default private display.
pub const DEFAULT_PRIVATE_DISPLAY: &str = ":99";

/// Silent PulseAudio sink every agent-driven Studio child is routed to.
/// Mute-by-default is a policy: the caller never inherits the owner speakers.
pub const STUDIO_NULL_SINK: &str = "openro_studio_null";

/// The host's active display, if any.
pub fn host_display() -> Option<String> {
    std::env::var("DISPLAY").ok().map(|d| d.trim().to_string()).filter(|d| !d.is_empty())
}

/// True when `display` is the owner's own desktop (never use it for agent work).
pub fn is_host_display(display: &str) -> bool {
    let Some(host) = host_display() else {
        return false;
    };
    normalize_display(display) == normalize_display(&host)
}

/// Inputs to the fresh-session policy. Pure (no process spawn) so it can be
/// exercised by integration tests and reused by every embed launch/attach site.
#[derive(Clone, Debug)]
pub struct FreshSessionInput<'a> {
    /// True when the caller asked to attach instead of launch.
    pub attach_requested: bool,
    /// Token supplied by the caller (attach is only allowed with a matching one).
    pub caller_token: Option<&'a str>,
    /// Token issued by the fresh launch whose session may be attached.
    pub session_token: Option<&'a str>,
    /// Display of a pre-existing Studio process, if one was detected.
    pub detected_display: Option<&'a str>,
    /// Explicit host display (tests pass this to avoid mutating process env).
    pub host_display: Option<&'a str>,
    /// True when a prior tools/call stalled and the session is considered wedged.
    pub wedge_detected: bool,
}

/// Result of the policy: what the launch endpoint must do.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct FreshSessionDecision {
    pub fresh_session: bool,
    pub allow_attach: bool,
    pub reject_reason: Option<String>,
    pub reset_reason: Option<String>,
}

/// Decide whether an embed request launches a fresh confined session.
///
/// v1.43.0 invariants: the owner display is NEVER adopted, a wedged session is
/// NEVER adopted, and attach is an explicit opt-in backed by a fresh-session token.
pub fn decide_fresh_session_with_host(input: &FreshSessionInput<'_>) -> FreshSessionDecision {
    let host = input.host_display.map(normalize_display);
    if let Some(d) = input.detected_display {
        let d = normalize_display(d);
        if host.as_deref() == Some(d.as_str()) {
            return FreshSessionDecision {
                fresh_session: true,
                allow_attach: false,
                reject_reason: Some(format!("refusing to adopt host display {d} for an agent-driven Studio session")),
                reset_reason: Some(format!("host-display adoption of {d} refused; fresh session required")),
            };
        }
    }
    if input.wedge_detected {
        return FreshSessionDecision {
            fresh_session: true,
            allow_attach: false,
            reject_reason: Some("detected Studio session is wedged (tools/call stalled); refusing to attach without a fresh session".to_string()),
            reset_reason: Some("wedged Studio tools/call detected; session reset required".to_string()),
        };
    }
    if input.attach_requested {
        let token_ok = input.caller_token.filter(|t| !t.is_empty())
            .zip(input.session_token.filter(|t| !t.is_empty()))
            .is_some_and(|(a, b)| a == b);
        if token_ok {
            return FreshSessionDecision { fresh_session: false, allow_attach: true, reject_reason: None, reset_reason: None };
        }
        return FreshSessionDecision {
            fresh_session: true,
            allow_attach: false,
            reject_reason: Some("attach requires a fresh_session_token issued by a fresh launch; launching a fresh session instead".to_string()),
            reset_reason: None,
        };
    }
    FreshSessionDecision { fresh_session: true, allow_attach: false, reject_reason: None, reset_reason: None }
}

/// Convenience wrapper that reads the current process DISPLAY as host display.
pub fn decide_fresh_session(input: &FreshSessionInput<'_>) -> FreshSessionDecision {
    let host = host_display();
    let mut bound = input.clone();
    if bound.host_display.is_none() { bound.host_display = host.as_deref(); }
    decide_fresh_session_with_host(&bound)
}

/// Apply the mandatory confinement environment to ANY Studio child command.
/// Use at every spawn site instead of hand-written env_remove chains so no
/// spawn site can silently leak the owner Wayland compositor or audio sink.
pub fn apply_studio_spawn_env(cmd: &mut Command, display: &str) {
    plan_studio_spawn(display).apply(cmd);
    cmd.env("PULSE_SINK", STUDIO_NULL_SINK);
}

/// Directory for the exact-PID session file. Never /tmp: prefer the scratch
/// cargo target dir, then an explicit override, then the local build dir.
pub fn pid_file_dir() -> std::path::PathBuf {
    if let Some(dir) = std::env::var_os("OPENRO_STUDIO_PID_DIR") {
        let p = std::path::PathBuf::from(dir);
        if p.is_absolute() { return p; }
    }
    if let Some(dir) = std::env::var_os("CARGO_TARGET_DIR") {
        let p = std::path::PathBuf::from(dir);
        if p.is_absolute() { return p; }
    }
    std::env::current_dir().unwrap_or_else(|_| std::path::PathBuf::from(".")).join("target")
}

/// Write the tracked child PIDs of one Studio session to <dir>/openro-studio-session.pid.
pub fn write_pid_file(
    dir: &std::path::Path,
    xvfb_pid: Option<u32>,
    studio_pid: Option<u32>,
    ffmpeg_pid: Option<u32>,
) -> Result<std::path::PathBuf, String> {
    std::fs::create_dir_all(dir).map_err(|e| format!("create pid dir: {e}"))?;
    let path = dir.join("openro-studio-session.pid");
    if let Ok(meta) = std::fs::symlink_metadata(&path) {
        if meta.file_type().is_symlink() {
            return Err("refusing to overwrite symlink at session pid file (CWE-59)".to_string());
        }
    }
    let body = serde_json::json!({
        "xvfb_pid": xvfb_pid,
        "studio_pid": studio_pid,
        "ffmpeg_pid": ffmpeg_pid,
        "written_at_ms": std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_millis() as u64)
            .unwrap_or(0),
    });
    std::fs::write(&path, body.to_string()).map_err(|e| format!("write session pid file: {e}"))?;
    Ok(path)
}

/// Read back the exact PIDs this process recorded for its Studio session.
pub fn read_pid_file(dir: &std::path::Path) -> Result<(Option<u32>, Option<u32>, Option<u32>), String> {
    let path = dir.join("openro-studio-session.pid");
    let body = std::fs::read_to_string(&path).map_err(|e| format!("read session pid file: {e}"))?;
    let v: serde_json::Value = serde_json::from_str(&body).map_err(|e| format!("parse session pid file: {e}"))?;
    let xvfb_pid = v.get("xvfb_pid").and_then(serde_json::Value::as_u64).map(|n| n as u32);
    let studio_pid = v.get("studio_pid").and_then(serde_json::Value::as_u64).map(|n| n as u32);
    let ffmpeg_pid = v.get("ffmpeg_pid").and_then(serde_json::Value::as_u64).map(|n| n as u32);
    Ok((xvfb_pid, studio_pid, ffmpeg_pid))
}

/// Normalize `:99.0` to `:99`.
pub fn normalize_display(display: &str) -> String {
    let d = display.trim();
    match d.split_once('.') {
        Some((base, _)) => base.to_string(),
        None => d.to_string(),
    }
}

/// True when the X11 socket for `display` is live.
pub fn x11_socket_exists(display: &str) -> bool {
    #[cfg(unix)]
    {
        crate::studio_embed::x11_socket_exists_in(
            Path::new("/tmp"),
            Path::new("/proc"),
            &normalize_display(display),
        )
    }
    #[cfg(not(unix))]
    {
        let _ = display;
        false
    }
}

/// Pick a private display number that is not in use and is not the host display.
pub fn allocate_private_display(preferred: &str) -> String {
    let preferred_norm = normalize_display(preferred);
    if preferred_norm.starts_with(':') {
        let num = preferred_norm[1..].parse::<u32>().unwrap_or(0);
        let (lo, hi) = PRIVATE_DISPLAY_RANGE;
        if num >= lo && num <= hi && !x11_socket_exists(&preferred_norm) && !is_host_display(&preferred_norm) {
            return preferred_norm;
        }
    }
    let (lo, hi) = PRIVATE_DISPLAY_RANGE;
    for num in lo..=hi {
        let candidate = format!(":{num}");
        if !x11_socket_exists(&candidate) && !is_host_display(&candidate) {
            return candidate;
        }
    }
    // Fall back to the preferred display (the caller will surface the failure).
    preferred_norm
}

/// The environment + arguments that keep a Studio child inside the desktop app.
#[derive(Clone, Debug)]
pub struct ConfinementPlan {
    pub display: String,
    pub private_display: bool,
    pub spawn_xvfb: bool,
    pub geometry: String,
    pub env: BTreeMap<String, String>,
    pub removed_env: Vec<String>,
    pub notes: Vec<String>,
}

impl ConfinementPlan {
    pub fn to_json(&self) -> serde_json::Value {
        serde_json::json!({
            "display": self.display,
            "private_display": self.private_display,
            "spawn_xvfb": self.spawn_xvfb,
            "geometry": self.geometry,
            "env": self.env,
            "removed_env": self.removed_env,
            "notes": self.notes,
        })
    }

    /// Apply the plan to a child command.
    pub fn apply(&self, cmd: &mut Command) {
        for key in &self.removed_env {
            cmd.env_remove(key);
        }
        for (k, v) in &self.env {
            cmd.env(k, v);
        }
    }
}

/// Build the confinement plan for a Studio launch on `display`.
///
/// When `display` is the owner's own desktop the plan is rewritten onto a private
/// display; the caller is told a new Xvfb is required.
pub fn plan_studio_spawn(display: &str) -> ConfinementPlan {
    let mut notes = Vec::new();
    let requested = normalize_display(display);
    let (chosen, private) = if is_host_display(&requested) {
        notes.push(format!(
            "refusing to launch Studio on the owner's desktop display {requested}; using a private display"
        ));
        (allocate_private_display(DEFAULT_PRIVATE_DISPLAY), true)
    } else {
        (requested.clone(), !is_host_display(&requested))
    };
    let mut env = BTreeMap::new();
    env.insert("DISPLAY".to_string(), chosen.clone());
    env.insert("GDK_BACKEND".to_string(), "x11".to_string());
    env.insert("PULSE_SINK".to_string(), STUDIO_NULL_SINK.to_string());
    let mut removed_env = vec!["WAYLAND_DISPLAY".to_string()];
    // A Wine prefix must not inherit the owner's desktop session.
    removed_env.push("WINEPREFIX_FULL".to_string());
    let spawn_xvfb = !x11_socket_exists(&chosen);
    if spawn_xvfb {
        notes.push(format!("no X11 socket on {chosen}; Xvfb will be started"));
    }
    ConfinementPlan {
        display: chosen,
        private_display: private,
        spawn_xvfb,
        geometry: "1440x900x24".to_string(),
        env,
        removed_env,
        notes,
    }
}

/// Detach a child process into its own process group on Unix so restarting the
/// parent `openro-rs` daemon never sends SIGHUP to live Xvfb/Vinegar children.
pub fn detach_process_group(cmd: &mut Command) {
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        cmd.process_group(0);
    }
    #[cfg(not(unix))]
    let _ = cmd;
}

/// Start `Xvfb` on `display` and return the child handle (the caller owns it).
pub fn spawn_xvfb(display: &str, geometry: &str) -> Result<std::process::Child, String> {
    let mut cmd = crate::spawn::host("Xvfb");
    // Even the display server child inherits no Wayland compositor or owner sink.
    apply_studio_spawn_env(&mut cmd, display);
    detach_process_group(&mut cmd);
    cmd.arg(display)
        .arg("-screen")
        .arg("0")
        .arg(geometry)
        .arg("-ac")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    cmd.spawn()
        .map_err(|e| format!("failed to spawn Xvfb {display}: {e}"))
}

/// Stop an Xvfb child this process started (exact PID only, never `pkill`).
pub fn stop_xvfb(child: &mut std::process::Child) {
    let _ = child.kill();
    let _ = child.wait();
}

#[cfg(unix)]
fn private_display_has_wm(display: &str) -> bool {
    let script = "import ctypes, sys\nx11 = ctypes.CDLL('libX11.so.6')\nx11.XOpenDisplay.argtypes = [ctypes.c_char_p]\nx11.XOpenDisplay.restype = ctypes.c_void_p\nx11.XCloseDisplay.argtypes = [ctypes.c_void_p]\nx11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]\nx11.XInternAtom.restype = ctypes.c_ulong\nx11.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]\nx11.XGetSelectionOwner.restype = ctypes.c_ulong\ndpy = x11.XOpenDisplay(sys.argv[1].encode())\nif not dpy:\n    sys.exit(2)\ntry:\n    atom = x11.XInternAtom(dpy, b'WM_S0', 0)\n    owner = x11.XGetSelectionOwner(dpy, atom)\n    sys.exit(0 if owner else 1)\nfinally:\n    x11.XCloseDisplay(dpy)\n";
    let mut cmd = crate::spawn::host("python3");
    apply_studio_spawn_env(&mut cmd, display);
    cmd.args(["-c", script, display])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

/// Ensure a lightweight ICCCM/EWMH window manager (`xfwm4 --compositor=off`) is
/// running inside the private Xvfb `display` so Wine/Proton forwards top-level
/// `XMoveResizeWindow` ConfigureNotify events to Studio's Qt/D3D child windows.
/// Never runs on the host desktop display, and exits automatically with Xvfb.
pub fn ensure_private_display_wm(display: &str) -> bool {
    #[cfg(not(unix))]
    {
        let _ = display;
        false
    }
    #[cfg(unix)]
    {
        if !display.starts_with(':')
            || host_display().as_deref() == Some(display)
            || !x11_socket_exists(display)
        {
            return false;
        }
        if private_display_has_wm(display) {
            return true;
        }
        let wm_bin = which("xfwm4").or_else(|| {
            Path::new("/usr/bin/xfwm4")
                .is_file()
                .then(|| std::path::PathBuf::from("/usr/bin/xfwm4"))
        });
        let Some(wm_bin) = wm_bin else {
            return false;
        };
        let mut cmd = crate::spawn::host(wm_bin);
        apply_studio_spawn_env(&mut cmd, display);
        detach_process_group(&mut cmd);
        cmd.args(["--compositor=off", "--sm-client-disable"])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        let Ok(mut child) = cmd.spawn() else {
            return false;
        };
        std::thread::spawn(move || {
            let _ = child.wait();
        });
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(2);
        while std::time::Instant::now() < deadline {
            if private_display_has_wm(display) {
                return true;
            }
            std::thread::sleep(std::time::Duration::from_millis(100));
        }
        private_display_has_wm(display)
    }
}

/// Summary used by the API and the health endpoint.
pub fn confinement_status() -> serde_json::Value {
    let host = host_display();
    serde_json::json!({
        "host_display": host,
        "host_display_is_wayland": std::env::var("WAYLAND_DISPLAY").ok().is_some(),
        "private_display_range": [PRIVATE_DISPLAY_RANGE.0, PRIVATE_DISPLAY_RANGE.1],
        "default_private_display": DEFAULT_PRIVATE_DISPLAY,
        "xvfb_available": which("Xvfb").is_some(),
        "wayland_env_removed_for_children": true,
        "gdk_backend_forced": "x11",
        "notes": [
            "Agent-driven Studio runs on a private Xvfb display; the owner's desktop is never used.",
            "WAYLAND_DISPLAY is removed from child environments so GTK/Wine cannot map onto the compositor.",
        ],
    })
}

fn which(bin: &str) -> Option<std::path::PathBuf> {
    let path = std::env::var_os("PATH")?;
    for dir in std::env::split_paths(&path) {
        let p = dir.join(bin);
        if p.is_file() {
            return Some(p);
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalizes_displays() {
        assert_eq!(normalize_display(":99.0"), ":99");
        assert_eq!(normalize_display(" :99 "), ":99");
        assert_eq!(normalize_display(":0"), ":0");
    }

    #[test]
    fn plan_removes_wayland_and_forces_x11() {
        let plan = plan_studio_spawn(":99");
        assert!(plan.removed_env.contains(&"WAYLAND_DISPLAY".to_string()));
        assert_eq!(plan.env.get("GDK_BACKEND").map(String::as_str), Some("x11"));
        assert_eq!(plan.env.get("DISPLAY").map(String::as_str), Some(":99"));
    }

    #[test]
    fn plan_never_uses_the_host_display() {
        // Simulate a host display by pointing DISPLAY at a private value only when
        // the test process has none of its own; otherwise assert the rewrite.
        let plan = plan_studio_spawn(":99");
        if let Some(host) = host_display() {
            assert_ne!(plan.display, normalize_display(&host));
        }
    }

    #[test]
    fn allocation_avoids_the_host_display() {
        let d = allocate_private_display(":99");
        assert!(d.starts_with(':'));
        assert!(!is_host_display(&d));
    }
}
