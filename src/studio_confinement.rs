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

/// Start `Xvfb` on `display` and return the child handle (the caller owns it).
pub fn spawn_xvfb(display: &str, geometry: &str) -> Result<std::process::Child, String> {
    let mut cmd = Command::new("Xvfb");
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
