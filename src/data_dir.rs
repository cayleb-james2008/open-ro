//! Where OpenRO keeps your games when no folder is chosen.
//!
//! A per-user folder, so the games are still there however the app was started.
//! A `openro-data` folder next to where it is started keeps winning, so existing setups do not move.

use std::path::PathBuf;

/// The per-user folder for `os` (`std::env::consts::OS`), from `var` (an environment lookup).
pub fn user_data_dir(os: &str, var: impl Fn(&str) -> Option<String>) -> Option<PathBuf> {
    let get = |k: &str| var(k).filter(|v| !v.trim().is_empty()).map(PathBuf::from);
    match os {
        "windows" => get("APPDATA").map(|p| p.join("OpenRO")),
        "macos" => get("HOME").map(|p| p.join("Library/Application Support/OpenRO")),
        _ => get("XDG_DATA_HOME")
            .or_else(|| get("HOME").map(|p| p.join(".local/share")))
            .map(|p| p.join("openro")),
    }
}

/// `openro-data` if it already exists here, else the per-user folder, else `openro-data`.
pub fn default_data_dir() -> PathBuf {
    let legacy = PathBuf::from("openro-data");
    if legacy.is_dir() {
        return legacy;
    }
    user_data_dir(std::env::consts::OS, |k| std::env::var(k).ok()).unwrap_or(legacy)
}
