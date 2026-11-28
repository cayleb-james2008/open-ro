//! Muted-by-default audio policy for agent-driven Roblox Studio sessions.
//!
//! Rule: **an agent may never make noise on the owner's desktop.** When OpenRO
//! launches Studio (or any agent-driven Studio/Sober process) the audio path is
//! forced to a null sink and every sink input belonging to those processes is
//! muted. Sound is only restored when the owner explicitly starts a playtest from
//! the desktop app, or an agent explicitly requests a user-facing playtest.
//!
//! Implementation notes for this host (PipeWire + WirePlumber, PulseAudio compat):
//! * `pactl` is the portable control surface (PipeWire ships a PulseAudio shim).
//! * `pactl load-module module-null-sink sink_name=openro_studio_null` creates the
//!   silent sink; the Studio process is then pointed at it with `PULSE_SINK`.
//! * `pactl set-sink-input-mute <id> 1` mutes a live stream; `wpctl set-mute` is
//!   the fallback when `pactl` is unavailable.

use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::process::Command;

/// Name of the silent sink OpenRO creates for agent-driven Studio sessions.
pub const NULL_SINK_NAME: &str = "openro_studio_null";

/// Default audio mode. Agent automation is always muted.
pub const DEFAULT_AUDIO_MODE: &str = "muted";

/// Application names that count as "the Studio" for muting.
pub const STUDIO_PROCESS_NAMES: [&str; 6] = [
    "Roblox Studio",
    "RobloxStudioBeta",
    "roblox-studio-mcp",
    "Wine",
    "wine",
    "Sober",
];

/// Audio policy for an agent-driven Studio session.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AudioMode {
    Muted,
    Unmuted,
}

impl Default for AudioMode {
    fn default() -> Self {
        AudioMode::Muted
    }
}

impl AudioMode {
    pub fn parse(raw: &str) -> Option<AudioMode> {
        match raw.trim().to_ascii_lowercase().as_str() {
            "muted" | "mute" | "silent" => Some(AudioMode::Muted),
            "unmuted" | "unmute" | "audible" => Some(AudioMode::Unmuted),
            _ => None,
        }
    }

    pub fn as_str(&self) -> &'static str {
        match self {
            AudioMode::Muted => "muted",
            AudioMode::Unmuted => "unmuted",
        }
    }

    pub fn is_muted(&self) -> bool {
        matches!(self, AudioMode::Muted)
    }
}

/// A live audio stream.
#[derive(Clone, Debug)]
pub struct SinkInput {
    pub id: u32,
    pub application: String,
    pub process_id: Option<u32>,
    pub sink: Option<String>,
    pub muted: bool,
}

/// Outcome of applying the audio policy.
#[derive(Clone, Debug, Default)]
pub struct AudioPolicy {
    pub mode: AudioMode,
    pub applied: bool,
    pub tool: String,
    pub null_sink: Option<String>,
    pub null_sink_id: Option<String>,
    pub muted_sink_inputs: Vec<u32>,
    pub unmute_requests: u32,
    pub notes: Vec<String>,
}

impl AudioPolicy {
    pub fn to_json(&self) -> Value {
        json!({
            "mode": self.mode.as_str(),
            "applied": self.applied,
            "tool": self.tool,
            "null_sink": self.null_sink,
            "null_sink_id": self.null_sink_id,
            "muted_sink_inputs": self.muted_sink_inputs,
            "unmute_requests": self.unmute_requests,
            "notes": self.notes,
        })
    }
}

/// Which control surface is available on this host.
pub fn audio_tool() -> Option<&'static str> {
    if command_works("pactl", &["info"]) {
        Some("pactl")
    } else if command_works("wpctl", &["status"]) {
        Some("wpctl")
    } else {
        None
    }
}

fn command_works(bin: &str, args: &[&str]) -> bool {
    Command::new(bin)
        .args(args)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

/// Run a command and return its trimmed stdout.
fn run(bin: &str, args: &[&str]) -> Result<String, String> {
    let out = Command::new(bin)
        .args(args)
        .stdin(std::process::Stdio::null())
        .output()
        .map_err(|e| format!("{bin}: {e}"))?;
    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() {
            format!("{bin} exited with {}", out.status)
        } else {
            err
        });
    }
    Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
}

/// List live sink inputs (PulseAudio compat API).
pub fn list_sink_inputs() -> Vec<SinkInput> {
    let mut out = Vec::new();
    let Ok(text) = run("pactl", &["list", "sink-inputs"]) else {
        return out;
    };
    let mut cur: Option<SinkInput> = None;
    for line in text.lines() {
        let t = line.trim();
        if let Some(rest) = t.strip_prefix("Sink Input #") {
            if let Some(s) = cur.take() {
                out.push(s);
            }
            cur = Some(SinkInput {
                id: rest.trim().parse().unwrap_or(0),
                application: String::new(),
                process_id: None,
                sink: None,
                muted: false,
            });
            continue;
        }
        let Some(s) = cur.as_mut() else { continue };
        if let Some(v) = t.strip_prefix("application.name = ") {
            s.application = v.trim().trim_matches('"').to_string();
        } else if let Some(v) = t.strip_prefix("application.process.id = ") {
            s.process_id = v.trim().trim_matches('"').parse().ok();
        } else if let Some(v) = t.strip_prefix("Sink: ") {
            s.sink = Some(v.trim().to_string());
        } else if t == "Mute: yes" {
            s.muted = true;
        }
    }
    if let Some(s) = cur.take() {
        out.push(s);
    }
    out
}

/// Ensure a silent sink exists, returning its name.
pub fn ensure_null_sink(name: &str) -> Result<Option<String>, String> {
    let Ok(sinks) = run("pactl", &["list", "short", "sinks"]) else {
        return Ok(None);
    };
    for line in sinks.lines() {
        let mut parts = line.split('\t');
        let _id = parts.next();
        if let Some(n) = parts.next() {
            if n.trim() == name {
                return Ok(Some(name.to_string()));
            }
        }
    }
    match run(
        "pactl",
        &["load-module", "module-null-sink", &format!("sink_name={name}")],
    ) {
        Ok(_) => Ok(Some(name.to_string())),
        Err(e) => Err(format!("could not create the silent sink '{name}': {e}")),
    }
}

/// Remove the silent sink (used when the session ends and nothing else uses it).
pub fn drop_null_sink(name: &str) -> bool {
    let Ok(sinks) = run("pactl", &["list", "short", "sinks"]) else {
        return false;
    };
    for line in sinks.lines() {
        let mut parts = line.split('\t');
        let Some(id) = parts.next() else { continue };
        if parts.next().map(|n| n.trim()) == Some(name) {
            return run("pactl", &["unload-module", id]).is_ok();
        }
    }
    false
}

/// Environment additions that route a child process to the silent sink.
pub fn muted_env(mode: AudioMode) -> BTreeMap<String, String> {
    let mut env = BTreeMap::new();
    if mode.is_muted() {
        env.insert("PULSE_SINK".to_string(), NULL_SINK_NAME.to_string());
    }
    env
}

/// Mute every sink input belonging to one of `process_names`.
pub fn mute_processes(process_names: &[&str]) -> Vec<u32> {
    let mut muted = Vec::new();
    for s in list_sink_inputs() {
        if s.muted {
            continue;
        }
        let matches = process_names
            .iter()
            .any(|n| !n.is_empty() && s.application.to_ascii_lowercase().contains(&n.to_ascii_lowercase()));
        if !matches {
            continue;
        }
        if set_mute(s.id, true) {
            muted.push(s.id);
        }
    }
    muted
}

/// Mute every sink input on the host (last-resort guard for agent sessions).
pub fn mute_all_sink_inputs() -> Vec<u32> {
    let mut muted = Vec::new();
    for s in list_sink_inputs() {
        if s.muted {
            continue;
        }
        if set_mute(s.id, true) {
            muted.push(s.id);
        }
    }
    muted
}

/// Unmute specific sink inputs.
pub fn unmute_sink_inputs(ids: &[u32]) -> usize {
    let mut n = 0;
    for id in ids {
        if set_mute(*id, false) {
            n += 1;
        }
    }
    n
}

/// Set the mute state of one sink input.
pub fn set_mute(id: u32, muted: bool) -> bool {
    let flag = if muted { "1" } else { "0" };
    if run("pactl", &["set-sink-input-mute", &id.to_string(), flag]).is_ok() {
        return true;
    }
    // Fallback: PipeWire-native ids differ from the PulseAudio compat ids.
    run("wpctl", &["set-mute", &id.to_string(), flag]).is_ok()
}

/// Apply the audio policy for an agent-driven Studio session.
///
/// * `Muted` (default): create/verify the silent sink, mute every Studio stream,
///   and report the environment the child must use.
/// * `Unmuted`: only reached after an explicit owner playtest request; unmutes the
///   streams that were muted by the policy and drops the silent routing.
pub fn apply_mode(mode: AudioMode, process_names: &[&str]) -> AudioPolicy {
    let mut policy = AudioPolicy {
        mode,
        applied: false,
        tool: audio_tool().unwrap_or("none").to_string(),
        ..Default::default()
    };
    if policy.tool == "none" {
        policy
            .notes
            .push("no PulseAudio/PipeWire control surface found; audio could not be enforced".into());
        return policy;
    }
    let names: Vec<&str> = if process_names.is_empty() {
        STUDIO_PROCESS_NAMES.to_vec()
    } else {
        process_names.to_vec()
    };
    match mode {
        AudioMode::Muted => match ensure_null_sink(NULL_SINK_NAME) {
            Ok(Some(name)) => {
                policy.null_sink = Some(name);
                policy.null_sink_id = null_sink_id();
                policy.muted_sink_inputs = mute_processes(&names);
                policy.applied = true;
                policy.notes.push(format!(
                    "routed Studio audio to the silent sink '{NULL_SINK_NAME}' and muted {} live stream(s)",
                    policy.muted_sink_inputs.len()
                ));
            }
            Ok(None) => {
                policy.notes
                    .push("sink listing unavailable; could not create the silent sink".into());
            }
            Err(e) => policy.notes.push(e),
        },
        AudioMode::Unmuted => {
            policy.unmute_requests = 0;
            // Unmute every Studio-owned stream.
            let mut n = 0;
            for s in list_sink_inputs() {
                let matches = names
                    .iter()
                    .any(|x| !x.is_empty() && s.application.to_ascii_lowercase().contains(&x.to_ascii_lowercase()));
                if matches && s.muted && set_mute(s.id, false) {
                    n += 1;
                }
            }
            policy.unmute_requests += n;
            policy.applied = true;
            policy.notes.push(format!(
                "unmuted {n} Studio stream(s) for an explicit owner playtest"
            ));
        }
    }
    policy
}

fn null_sink_id() -> Option<String> {
    let sinks = run("pactl", &["list", "short", "sinks"]).ok()?;
    for line in sinks.lines() {
        let mut parts = line.split('\t');
        let id = parts.next()?.to_string();
        if parts.next().map(|n| n.trim()) == Some(NULL_SINK_NAME) {
            return Some(id);
        }
    }
    None
}

/// Re-assert the muted policy (call after launching Studio and before a playtest).
pub fn enforce_muted(process_names: &[&str]) -> Vec<u32> {
    let names: Vec<&str> = if process_names.is_empty() {
        STUDIO_PROCESS_NAMES.to_vec()
    } else {
        process_names.to_vec()
    };
    mute_processes(&names)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn audio_mode_parses_and_defaults_to_muted() {
        assert_eq!(AudioMode::parse("muted"), Some(AudioMode::Muted));
        assert_eq!(AudioMode::parse("UNMUTED"), Some(AudioMode::Unmuted));
        assert_eq!(AudioMode::parse("loud"), None);
        assert_eq!(AudioMode::default(), AudioMode::Muted);
        assert_eq!(AudioMode::default().as_str(), "muted");
    }

    #[test]
    fn muted_env_points_at_the_null_sink() {
        let env = muted_env(AudioMode::Muted);
        assert_eq!(env.get("PULSE_SINK").map(String::as_str), Some(NULL_SINK_NAME));
        let env = muted_env(AudioMode::Unmuted);
        assert!(!env.contains_key("PULSE_SINK"));
    }

    #[test]
    fn default_mode_is_muted() {
        assert_eq!(DEFAULT_AUDIO_MODE, "muted");
    }
}
