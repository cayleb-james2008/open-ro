//! On a computer without bubblewrap (Windows, macOS, or Linux without it) agent scripts
//! run with no Settings switch to turn on first, as on main. They still get the short,
//! fixed environment, so the server's keys are not handed to them.
//! Its own test binary: it hides bubblewrap by emptying PATH before the first check,
//! and that answer is kept for the whole process.

#![cfg(unix)]

#[test]
fn lune_runs_without_a_sandbox_and_without_a_settings_step() {
    use std::os::unix::fs::PermissionsExt;
    let base = std::env::temp_dir().join(format!("openro-nosandbox-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&base);
    let (home, empty_path, data, root) = (base.join("home"), base.join("path"), base.join("data"), base.join("game"));
    for d in [&home, &empty_path, &data, &root.join("src")] {
        std::fs::create_dir_all(d).unwrap();
    }
    std::env::set_var("HOME", &home);
    std::env::set_var("PATH", &empty_path);
    // A running server registers its data folder; with no bubblewrap there is no sandbox.
    openro_rs::secrets::protect_data_dir(&data);
    assert!(!openro_rs::projects::program_sandbox_available(), "bubblewrap was still found");

    std::fs::write(root.join("openro.project.json"), r#"{"name":"nosandbox"}"#).unwrap();
    std::fs::write(root.join("src/a.luau"), "-- ignored\n").unwrap();
    let fake = base.join("fake-lune");
    std::fs::write(&fake, "#!/bin/sh\nenv\necho ran\n").unwrap();
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    std::env::set_var("OPENRO_LUNE", &fake);
    std::env::set_var("OPENRO_TEST_PROVIDER_KEY", "server-env-secret-9a31");
    let res = openro_rs::projects::run_lune(&root, "src/a.luau", &[], 20);
    let text = format!("{res:?}");
    assert!(res.is_ok() && text.contains("ran"), "the script did not run: {text}");
    assert!(!text.contains("server-env-secret-9a31"), "agent code saw the server's environment: {text}");
    let _ = std::fs::remove_dir_all(&base);
}
