//! Agent-written code runs inside the sandbox with a short, fixed environment and
//! without the owner's home folder: the server's environment may hold provider keys,
//! and the home folder holds SSH keys and model CLI sign-in files, either of which a
//! script could copy into the project for the agent to read back.
//! Kept in its own test binary: other tests register data folders process-wide and
//! remove them, and the sandbox would then try to mount over a folder that is gone.

#![cfg(unix)]

use std::path::PathBuf;

fn temp(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-envguard-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

/// Both tests set `OPENRO_LUNE`.
static LUNE: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[test]
fn agent_code_sees_neither_the_servers_environment_nor_the_home_folder() {
    use std::os::unix::fs::PermissionsExt;
    let _g = LUNE.lock().unwrap_or_else(|e| e.into_inner());
    // A running server registers its data folder; that is what turns the sandbox on.
    let data = temp("data");
    openro_rs::secrets::protect_data_dir(&data);

    let home = PathBuf::from(std::env::var_os("HOME").expect("HOME"));
    assert!(
        !home.as_os_str().is_empty() && home != std::path::Path::new("/"),
        "run with a temporary HOME"
    );
    let planted = home.join(".openro-envguard-home-file");
    std::fs::write(&planted, "home-secret-7d20e4\n").unwrap();

    let root = temp("agentenv");
    std::fs::create_dir_all(root.join("src")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"envguard"}"#).unwrap();
    std::fs::write(root.join("src/a.luau"), "-- ignored\n").unwrap();
    let fake = root.parent().unwrap().join(format!("fake-lune-env-{}", std::process::id()));
    std::fs::write(
        &fake,
        format!("#!/bin/sh\nenv\necho \"pid1=$(cat /proc/1/comm)\"\ncat '{}' 2>&1\necho ran\n", planted.display()),
    )
    .unwrap();
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    std::env::set_var("OPENRO_LUNE", &fake);
    std::env::set_var("OPENRO_TEST_PROVIDER_KEY", "server-env-secret-41c2");
    let res = openro_rs::projects::run_lune(&root, "src/a.luau", &[], 20);
    std::env::remove_var("OPENRO_LUNE");
    let _ = std::fs::remove_file(&planted);
    let text = format!("{res:?}");
    assert!(text.contains("ran"), "the stand-in did not run: {text}");
    assert!(text.contains("pid1=bwrap"), "the run should be inside the sandbox: {text}");
    assert!(text.contains("PATH="), "PATH should be kept: {text}");
    assert!(!text.contains("server-env-secret-41c2"), "agent code saw the server's environment: {text}");
    assert!(!text.contains("home-secret-7d20e4"), "agent code read a file in the home folder: {text}");
    let _ = std::fs::remove_file(&fake);
    let _ = std::fs::remove_dir_all(&root);
    let _ = std::fs::remove_dir_all(&data);
}

/// The usual layout: Lune in `~/.local/bin`, the project somewhere under the home
/// folder. Hiding the home folder must not stop either from working. Uses the real
/// Lune from `OPENRO_TEST_REAL_LUNE` or PATH (copied into the temporary HOME); skipped without one.
#[test]
fn a_real_lune_in_the_home_folder_still_runs_a_project_in_the_home_folder() {
    let _g = LUNE.lock().unwrap_or_else(|e| e.into_inner());
    let real = std::env::var_os("OPENRO_TEST_REAL_LUNE")
        .map(PathBuf::from)
        .into_iter()
        .chain(std::env::split_paths(&std::env::var_os("PATH").unwrap_or_default()).map(|d| d.join("lune")))
        .find(|p| p.is_file());
    let Some(real) = real else {
        eprintln!("skipped: no lune installed");
        return;
    };
    let data = temp("data2");
    openro_rs::secrets::protect_data_dir(&data);
    let home = PathBuf::from(std::env::var_os("HOME").expect("HOME"));
    let bin = home.join(".local/bin");
    std::fs::create_dir_all(&bin).unwrap();
    let lune = bin.join("lune");
    std::fs::copy(&real, &lune).unwrap();
    let root = home.join(format!("Work/envguard-{}", std::process::id()));
    std::fs::create_dir_all(root.join("src")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"envguard"}"#).unwrap();
    std::fs::write(root.join("src/a.luau"), "print(\"lune-ran-\" .. tostring(1 + 1))\n").unwrap();
    std::env::set_var("OPENRO_LUNE", &lune);
    let res = openro_rs::projects::run_lune(&root, "src/a.luau", &[], 30);
    std::env::remove_var("OPENRO_LUNE");
    let text = format!("{res:?}");
    assert!(text.contains("lune-ran-2"), "lune did not run the script: {text}");
    let _ = std::fs::remove_dir_all(&root);
    let _ = std::fs::remove_file(&lune);
    let _ = std::fs::remove_dir_all(&data);
}
