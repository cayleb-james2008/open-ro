//! Agent-written code runs with a short, fixed environment, never the server's.
//! Kept in its own test binary: other tests register data folders process-wide and
//! remove them, and the sandbox would then try to mount over a folder that is gone.

use std::path::PathBuf;

fn temp(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-envguard-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

/// Agent-written code (here a stand-in for `lune`) does not inherit the server's
/// environment, where provider keys such as `OPENRO_MODEL_API_KEY` may live.
#[cfg(unix)]
#[test]
fn agent_code_does_not_inherit_the_servers_environment() {
    use std::os::unix::fs::PermissionsExt;
    let root = temp("agentenv");
    std::fs::create_dir_all(root.join("src")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"envguard"}"#).unwrap();
    std::fs::write(root.join("src/a.luau"), "-- ignored\n").unwrap();
    let fake = root.parent().unwrap().join(format!("fake-lune-env-{}", std::process::id()));
    std::fs::write(&fake, "#!/bin/sh\nenv\necho ran\n").unwrap();
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    std::env::set_var("OPENRO_LUNE", &fake);
    std::env::set_var("OPENRO_TEST_PROVIDER_KEY", "server-env-secret-41c2");
    let res = openro_rs::projects::run_lune(&root, "src/a.luau", &[], 20);
    std::env::remove_var("OPENRO_LUNE");
    let text = format!("{res:?}");
    assert!(text.contains("ran"), "the stand-in did not run: {text}");
    assert!(text.contains("PATH="), "PATH should be kept: {text}");
    assert!(!text.contains("server-env-secret-41c2"), "agent code saw the server's environment: {text}");
    let _ = std::fs::remove_file(&fake);
    let _ = std::fs::remove_dir_all(&root);
}
