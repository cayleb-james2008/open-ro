//! Agent-written code runs inside the sandbox with a short, fixed environment and
//! without the owner's home folder: the server's environment may hold provider keys,
//! and the home folder holds SSH keys and model CLI sign-in files, either of which a
//! script could copy into the project for the agent to read back.
//! Kept in its own test binary: other tests register data folders process-wide and
//! remove them, and the sandbox would then try to mount over a folder that is gone.
//! Each test sets its own temporary HOME, so the real one is never written to.

#![cfg(unix)]

use std::path::{Path, PathBuf};

fn temp(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-envguard-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

/// Tests here change `HOME` and `OPENRO_LUNE`, which are process-wide.
static ENV: std::sync::Mutex<()> = std::sync::Mutex::new(());

/// A temporary HOME for one test; the previous value comes back on drop.
struct TempHome {
    path: PathBuf,
    old: Option<std::ffi::OsString>,
}

impl TempHome {
    fn new(tag: &str) -> Self {
        let path = temp(&format!("home-{tag}"));
        let old = std::env::var_os("HOME");
        std::env::set_var("HOME", &path);
        TempHome { path, old }
    }
}

impl Drop for TempHome {
    fn drop(&mut self) {
        match self.old.take() {
            Some(h) => std::env::set_var("HOME", h),
            None => std::env::remove_var("HOME"),
        }
        let _ = std::fs::remove_dir_all(&self.path);
    }
}

fn project(root: &Path, source: &str) {
    std::fs::create_dir_all(root.join("src")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"envguard"}"#).unwrap();
    std::fs::write(root.join("src/a.luau"), source).unwrap();
}

#[test]
fn agent_code_sees_neither_the_servers_environment_nor_the_home_folder() {
    use std::os::unix::fs::PermissionsExt;
    let _g = ENV.lock().unwrap_or_else(|e| e.into_inner());
    let home = TempHome::new("probe");
    // A running server registers its data folder; that is what turns the sandbox on.
    let data = temp("data");
    openro_rs::secrets::protect_data_dir(&data);

    let planted = home.path.join(".ssh/id_test");
    std::fs::create_dir_all(planted.parent().unwrap()).unwrap();
    std::fs::write(&planted, "home-secret-7d20e4\n").unwrap();

    let root = temp("agentenv");
    project(&root, "-- ignored\n");
    let fake = root.parent().unwrap().join(format!("fake-lune-env-{}", std::process::id()));
    std::fs::write(
        &fake,
        format!(
            "#!/bin/sh\nenv\necho \"pid1=$(cat /proc/1/comm)\"\ncat '{}' 2>&1\nfor a in \"$@\"; do cat \"$a\" 2>&1; ls \"$a\" 2>&1; done\necho ran\n",
            planted.display()
        ),
    )
    .unwrap();
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    std::env::set_var("OPENRO_LUNE", &fake);
    std::env::set_var("OPENRO_TEST_PROVIDER_KEY", "server-env-secret-41c2");
    // The script's own arguments name the home file and folder: they must not be shown either.
    let named = [planted.display().to_string(), home.path.join(".ssh").display().to_string()];
    let res = openro_rs::projects::run_lune(&root, "src/a.luau", &named, 20);
    std::env::remove_var("OPENRO_LUNE");
    std::env::remove_var("OPENRO_TEST_PROVIDER_KEY");
    let text = format!("{res:?}");
    assert!(text.contains("ran"), "the stand-in did not run: {text}");
    assert!(text.contains("pid1=bwrap"), "the run should be inside the sandbox: {text}");
    assert!(text.contains("PATH="), "PATH should be kept: {text}");
    assert!(!text.contains("server-env-secret-41c2"), "agent code saw the server's environment: {text}");
    assert!(!text.contains("home-secret-7d20e4"), "agent code read a file in the home folder: {text}");
    let stdout = res.as_ref().map(|v| v["stdout"].as_str().unwrap_or("").to_string()).unwrap_or_default();
    assert!(!stdout.lines().any(|l| l.trim() == "id_test"), "agent code could list the home folder: {stdout}");
    let _ = std::fs::remove_file(&fake);
    let _ = std::fs::remove_dir_all(&root);
    let _ = std::fs::remove_dir_all(&data);
}

/// The usual layout: Lune in `~/.local/bin`, the project somewhere under the home
/// folder. Hiding the home folder must not stop either from working. Uses the real
/// Lune from `OPENRO_TEST_REAL_LUNE` or PATH, copied into a temporary HOME; skipped
/// without one.
#[test]
fn a_real_lune_in_the_home_folder_still_runs_a_project_in_the_home_folder() {
    let _g = ENV.lock().unwrap_or_else(|e| e.into_inner());
    let real = std::env::var_os("OPENRO_TEST_REAL_LUNE")
        .map(PathBuf::from)
        .into_iter()
        .chain(std::env::split_paths(&std::env::var_os("PATH").unwrap_or_default()).map(|d| d.join("lune")))
        .find(|p| p.is_file());
    let Some(real) = real else {
        eprintln!("skipped: no lune found (set OPENRO_TEST_REAL_LUNE)");
        return;
    };
    let home = TempHome::new("lune");
    let data = temp("data2");
    openro_rs::secrets::protect_data_dir(&data);
    let bin = home.path.join(".local/bin");
    std::fs::create_dir_all(&bin).unwrap();
    let lune = bin.join("lune");
    std::fs::copy(&real, &lune).unwrap();
    let root = home.path.join("Work/envguard");
    project(&root, "print(\"lune-ran-\" .. tostring(1 + 1))\n");
    std::env::set_var("OPENRO_LUNE", &lune);
    let res = openro_rs::projects::run_lune(&root, "src/a.luau", &[], 30);
    std::env::remove_var("OPENRO_LUNE");
    let text = format!("{res:?}");
    assert!(text.contains("lune-ran-2"), "lune did not run the script: {text}");
    let _ = std::fs::remove_dir_all(&data);
}
