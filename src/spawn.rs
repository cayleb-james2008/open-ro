//! The one place OpenRO builds a process command.
//!
//! [`host`] starts a program with the server's own rights: no sandbox. Use it only for
//! programs OpenRO picks itself (a fixed name on `PATH`, an owner-set environment
//! variable, a bundled script) run on arguments OpenRO builds. Agent-written code, and
//! programs that would execute code from a project, go through the sandboxed helpers in
//! `projects.rs` (`guarded_command`, `guarded_script_command`), which build on [`host`].
//! `tests/spawn_inventory.rs` counts every use per file; the table of what each one runs
//! and who can reach it is kept beside it.
//!
//! Two hardenings apply to every start, whatever the caller's working folder:
//! - Python never puts the working folder or the script's folder first on `sys.path`
//!   (`PYTHONSAFEPATH`), so a `json.py` or `PIL/` planted in a project or data folder is
//!   not imported by OpenRO's helpers.
//! - Blender never runs Python stored inside a `.blend` (`--disable-autoexec`), even when
//!   the owner's preferences allow it.
//! - yt-dlp reads no configuration file (`--ignore-config`): it would otherwise load a
//!   `yt-dlp.conf` from the current folder, and `--exec` there runs a command.

use std::ffi::OsStr;
use std::path::Path;
use std::process::Command;

fn program_stem(program: &OsStr) -> String {
    Path::new(program)
        .file_name()
        .map(|n| n.to_string_lossy().to_ascii_lowercase())
        .unwrap_or_default()
        .trim_end_matches(".exe")
        .to_string()
}

/// True for `python`, `python3`, `python3.12`, `pythonw` and so on.
pub fn is_python(program: &OsStr) -> bool {
    let stem = program_stem(program);
    stem.strip_prefix("python")
        .is_some_and(|rest| rest.is_empty() || rest == "w" || rest.chars().all(|c| c.is_ascii_digit() || c == '.'))
}

/// True for the Blender executable itself.
pub fn is_blender(program: &OsStr) -> bool {
    program_stem(program) == "blender"
}

/// A command for a program run with the server's own rights. See the module notes.
pub fn host<S: AsRef<OsStr>>(program: S) -> Command {
    let program = program.as_ref();
    let mut cmd = Command::new(program);
    if is_python(program) {
        cmd.env("PYTHONSAFEPATH", "1");
    }
    if is_blender(program) {
        cmd.arg("--disable-autoexec");
    }
    if is_yt_dlp(program) {
        cmd.arg("--ignore-config");
    }
    cmd
}

/// True for `yt-dlp` (and its `yt-dlp_linux` style release names).
pub fn is_yt_dlp(program: &OsStr) -> bool {
    program_stem(program).starts_with("yt-dlp")
}

/// Whether a program path that arrived in a request or a saved setting may be run.
/// Loopback HTTP is open to every program on this computer, so a path from there is
/// honoured only with the owner's `OPENRO_ALLOW_LOCAL_PROGRAMS=1` switch (the same one
/// CLI adapters and custom Studio MCP commands need), or when it is the program the
/// owner already named in `owner_env`.
pub fn requested_program_allowed(path: &str, owner_env: &str) -> bool {
    let path = path.trim();
    path.is_empty()
        || crate::tool_adapters::local_programs_allowed()
        || (!owner_env.is_empty() && std::env::var(owner_env).is_ok_and(|v| v.trim() == path))
}

/// The refusal for [`requested_program_allowed`].
pub fn requested_program_refused(what: &str, owner_env: &str) -> String {
    format!(
        "OpenRO will not run a {what} named in a request. Set {owner_env} before starting OpenRO, or start it with {}=1",
        crate::tool_adapters::ALLOW_LOCAL_PROGRAMS_ENV
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn recognises_python_and_blender() {
        for p in ["python3", "/usr/bin/python3.12", "python", "C:/Python/python.exe", "pythonw"] {
            assert!(is_python(OsStr::new(p)), "{p}");
        }
        for p in ["python-config", "pythonista", "not-python", "blender"] {
            assert!(!is_python(OsStr::new(p)), "{p}");
        }
        assert!(is_blender(OsStr::new("/opt/blender/blender")));
        assert!(!is_blender(OsStr::new("fake-blender.sh")));
    }

    #[test]
    fn python_and_blender_get_their_hardening() {
        let py = host("python3");
        assert!(py.get_envs().any(|(k, v)| k == "PYTHONSAFEPATH" && v == Some(OsStr::new("1"))));
        let b = host("/usr/bin/blender");
        assert_eq!(b.get_args().next(), Some(OsStr::new("--disable-autoexec")));
        let y = host("/usr/bin/yt-dlp");
        assert_eq!(y.get_args().next(), Some(OsStr::new("--ignore-config")));
        let other = host("ffmpeg");
        assert_eq!(other.get_args().count(), 0);
        assert_eq!(other.get_envs().count(), 0);
    }

    /// A module planted in the working folder is not imported by a helper's `-c` script.
    #[test]
    fn python_ignores_modules_in_the_working_folder() {
        let Some(py) = ["python3", "python"].into_iter().find(|p| Command::new(p).arg("--version").output().is_ok()) else {
            return;
        };
        let dir = std::env::temp_dir().join(format!("openro-spawn-py-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("openro_planted.py"), "print('planted')\n").unwrap();
        let out = host(py).args(["-c", "import openro_planted"]).current_dir(&dir).output().unwrap();
        let _ = std::fs::remove_dir_all(&dir);
        assert!(!out.status.success(), "the planted module was imported: {}", String::from_utf8_lossy(&out.stdout));
    }
}
