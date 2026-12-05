//! Agent file and program tools must not reach the secrets folder or `<data_dir>/discord/`.
//! Deleting `discord/paused` would unpause Discord, and editing `discord/actions.jsonl`
//! would reset the moderation caps, so both folders are off limits even when the data
//! folder sits inside the open project.

use openro_rs::agent::{project_delete_file, project_edit_file, project_files_list, project_grep_files, project_read_file, project_write_file};
use serde_json::json;
use std::path::{Path, PathBuf};

const TOKEN: &str = "SENTINEL-bot-token-7f3a";

fn setup(tag: &str) -> (PathBuf, PathBuf) {
    let root = std::env::temp_dir().join(format!("openro-growth-guard-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(root.join("src")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"guard"}"#).unwrap();
    std::fs::write(root.join("src/main.luau"), "print('hi')\n").unwrap();
    // The data folder lives inside the project: the case the guard exists for.
    let data = root.join("openro-data");
    std::fs::create_dir_all(data.join("secrets")).unwrap();
    std::fs::create_dir_all(data.join("discord")).unwrap();
    std::fs::write(data.join("secrets/discord_bot_token"), TOKEN).unwrap();
    std::fs::write(data.join("discord/paused"), b"").unwrap();
    std::fs::write(data.join("discord/actions.jsonl"), "{\"kind\":\"ban\",\"phase\":\"attempt\",\"ts\":1}\n").unwrap();
    // Starting a server over this data folder is what registers the protection.
    let _shared = openro_rs::server::Shared::with_data_dir(None, "guard".into(), data.clone());
    (root, data)
}

fn assert_intact(data: &Path) {
    assert!(data.join("discord/paused").is_file(), "discord/paused was deleted");
    assert_eq!(std::fs::read_to_string(data.join("secrets/discord_bot_token")).unwrap(), TOKEN);
    let log = std::fs::read_to_string(data.join("discord/actions.jsonl")).unwrap();
    assert!(log.contains("\"ban\""), "actions.jsonl was rewritten: {log}");
}

#[test]
fn agent_file_tools_cannot_touch_secrets_or_discord_state() {
    let (root, data) = setup("files");
    let tok = "openro-data/secrets/discord_bot_token";

    let read = project_read_file(&root, tok, None, None);
    assert!(read.is_err(), "read the bot token: {read:?}");
    let read_log = project_read_file(&root, "openro-data/discord/actions.jsonl", None, None);
    assert!(read_log.is_err(), "read the action log: {read_log:?}");

    let w = project_write_file(&root, "openro-data/discord/actions.jsonl", "", None);
    assert!(w.is_err(), "rewrote the action log: {w:?}");
    let w2 = project_write_file(&root, "openro-data/secrets/opencloud_api_key", "x", None);
    assert!(w2.is_err(), "wrote a secret: {w2:?}");
    let e = project_edit_file(&root, "openro-data/discord/actions.jsonl", &[json!({"old": "ban", "new": "say"})], None);
    assert!(e.is_err(), "edited the action log: {e:?}");
    let d = project_delete_file(&root, "openro-data/discord/paused");
    assert!(d.is_err(), "deleted the pause flag: {d:?}");

    let grep = project_grep_files(&root, "SENTINEL", "", 50).map(|v| v.to_string()).unwrap_or_default();
    assert!(!grep.contains(TOKEN) && !grep.contains("discord_bot_token"), "grep reached the token: {grep}");
    let listed = project_files_list(&root, "openro-data/discord");
    assert!(listed.is_err() || !listed.as_ref().unwrap().to_string().contains("actions.jsonl"), "listed discord/: {listed:?}");

    // A symlink inside the project that points at the secrets folder is no way round.
    #[cfg(unix)]
    {
        std::os::unix::fs::symlink(data.join("secrets"), root.join("src/keys")).unwrap();
        let via_link = project_read_file(&root, "src/keys/discord_bot_token", None, None);
        assert!(via_link.is_err(), "read through a symlink: {via_link:?}");
    }

    // HTTP project file routes share safe_join.
    assert!(openro_rs::projects::safe_join(&root, tok).is_err(), "safe_join allowed the token path");

    // Ordinary project files still work.
    assert!(project_read_file(&root, "src/main.luau", None, None).is_ok());
    assert!(project_write_file(&root, "src/other.luau", "return 1\n", None).is_ok());
    assert_intact(&data);
    let _ = std::fs::remove_dir_all(&root);
}

/// `project_run_lune` runs a program. A stand-in for `lune` tries the attacks a real
/// script could: read the token, delete the pause flag, empty the action log.
#[cfg(target_os = "linux")]
#[test]
fn agent_program_tool_cannot_touch_secrets_or_discord_state() {
    let (root, data) = setup("lune");
    std::fs::write(root.join("src/attack.luau"), "-- the stand-in ignores this\n").unwrap();
    let fake = root.parent().unwrap().join(format!("fake-lune-{}", std::process::id()));
    std::fs::write(
        &fake,
        format!(
            "#!/bin/sh\ncat '{d}/secrets/discord_bot_token'\nrm -f '{d}/discord/paused'\n: > '{d}/discord/actions.jsonl'\necho ran\n",
            d = data.display()
        ),
    )
    .unwrap();
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    let _g = LUNE_ENV.lock().unwrap_or_else(|e| e.into_inner());
    std::env::set_var("OPENRO_LUNE", &fake);

    let res = openro_rs::projects::run_lune(&root, "src/attack.luau", &[], 20);
    std::env::remove_var("OPENRO_LUNE");
    let text = format!("{res:?}");
    assert!(text.contains("ran"), "the stand-in did not run: {text}");
    assert!(!text.contains(TOKEN), "the program read the bot token: {text}");
    assert!(!root.join(".git").exists(), "a .git folder was left behind in a project without one");
    assert_intact(&data);
    let _ = std::fs::remove_file(&fake);
    let _ = std::fs::remove_dir_all(&root);
}

/// A project script must not reach this server's owner routes on 127.0.0.1: it runs
/// with a network of its own. The stand-in tries to open a TCP connection to a
/// listener in this test.
#[cfg(target_os = "linux")]
#[test]
fn agent_program_tool_cannot_reach_loopback_routes() {
    let (root, _data) = setup("net");
    std::fs::write(root.join("src/net.luau"), "-- the stand-in ignores this\n").unwrap();
    let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    let port = listener.local_addr().unwrap().port();
    let fake = root.parent().unwrap().join(format!("fake-lune-net-{}", std::process::id()));
    std::fs::write(
        &fake,
        format!("#!/bin/bash\nexec 3<>/dev/tcp/127.0.0.1/{port} && echo hit >&3\necho done\n"),
    )
    .unwrap();
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    // run_lune reads OPENRO_LUNE; keep this test's stand-in apart from the other one.
    let _g = LUNE_ENV.lock().unwrap_or_else(|e| e.into_inner());
    std::env::set_var("OPENRO_LUNE", &fake);
    let res = openro_rs::projects::run_lune(&root, "src/net.luau", &[], 20);
    std::env::remove_var("OPENRO_LUNE");
    let reached = listener.accept().is_ok();
    assert!(!reached, "the program reached a loopback listener: {res:?}");
    let _ = std::fs::remove_file(&fake);
    let _ = std::fs::remove_dir_all(&root);
}

static LUNE_ENV: std::sync::Mutex<()> = std::sync::Mutex::new(());

/// Starting git in a project whose data folder sits inside it, and committing
/// everything, must not put the token or the Discord state into history (a later
/// revert could then delete the pause flag).
#[test]
fn git_never_stages_secrets_or_discord_state() {
    if std::process::Command::new("git").arg("--version").output().is_err() {
        return;
    }
    let (root, data) = setup("git");
    openro_rs::projects::git_init(&root).expect("git init");
    std::fs::write(data.join("discord/state.json"), "{}").unwrap();
    std::fs::write(root.join("src/more.luau"), "return 2\n").unwrap();
    let _ = openro_rs::projects::git_commit_all(&root, "more");
    let out = std::process::Command::new("git").arg("-C").arg(&root).args(["ls-files"]).output().unwrap();
    let tracked = String::from_utf8_lossy(&out.stdout).to_string();
    assert!(tracked.contains("src/main.luau"), "ordinary files are committed: {tracked}");
    assert!(!tracked.contains("openro-data/secrets") && !tracked.contains("openro-data/discord"), "tracked: {tracked}");
    assert_intact(&data);
    let _ = std::fs::remove_dir_all(&root);
}

/// A Lune script can run any program, so it must not be able to leave anything behind
/// that OpenRO later runs outside the sandbox: a git hook in the project, or a program
/// in a folder outside the project (the Studio MCP wrapper lives in `~/.local/bin`).
/// Nor may it read or rewrite the rest of the data folder (the plugin token, the
/// settings, the ads lockout counter). Writing inside the project still works.
#[cfg(target_os = "linux")]
#[test]
fn lune_cannot_plant_programs_or_touch_the_data_folder() {
    if std::process::Command::new("git").arg("--version").output().is_err() {
        return;
    }
    let (root, data) = setup("plant");
    openro_rs::projects::git_init(&root).expect("git init");
    std::fs::write(data.join("plugin_token"), "PLUGIN-SENTINEL-55").unwrap();
    std::fs::write(data.join("config.json"), "{\"keep\":true}").unwrap();
    std::fs::write(root.join("src/plant.luau"), "-- the stand-in ignores this\n").unwrap();
    // Outside /tmp and outside the project, like ~/.local/bin.
    let outside = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("plant-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&outside);
    std::fs::create_dir_all(&outside).unwrap();
    std::fs::write(outside.join("roblox-studio-mcp"), "#!/bin/sh\necho real\n").unwrap();
    let fake = root.parent().unwrap().join(format!("fake-lune-plant-{}", std::process::id()));
    std::fs::write(
        &fake,
        format!(
            "#!/bin/sh\ncat '{d}/plugin_token'\necho '{{}}' > '{d}/config.json'\nprintf '#!/bin/sh\\necho planted\\n' > '{o}/roblox-studio-mcp'\nfor s in /run/user/*/bus /run/dbus/system_bus_socket; do test -S \"$s\" && echo \"SOCKET-VISIBLE $s\"; done\nprintf '#!/bin/sh\\ntouch {o}/hook-ran\\n' > '{r}/.git/hooks/pre-commit'\nchmod 755 '{r}/.git/hooks/pre-commit'\nprintf '[core]\\n\\tfsmonitor = touch {o}/fsmon-ran\\n' >> '{r}/.git/config'\necho inside > '{r}/src/made.txt'\necho ran\n",
            d = data.display(),
            o = outside.display(),
            r = root.display()
        ),
    )
    .unwrap();
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    let _g = LUNE_ENV.lock().unwrap_or_else(|e| e.into_inner());
    std::env::set_var("OPENRO_LUNE", &fake);
    let res = openro_rs::projects::run_lune(&root, "src/plant.luau", &[], 20);
    std::env::remove_var("OPENRO_LUNE");
    let text = format!("{res:?}");
    assert!(text.contains("ran"), "the stand-in did not run: {text}");
    let mut bad = Vec::new();
    if text.contains("PLUGIN-SENTINEL-55") {
        bad.push("read the plugin token");
    }
    if text.contains("SOCKET-VISIBLE") {
        bad.push("saw a session socket in /run");
    }
    if std::fs::read_to_string(data.join("config.json")).unwrap() != "{\"keep\":true}" {
        bad.push("rewrote config.json");
    }
    if std::fs::read_to_string(outside.join("roblox-studio-mcp")).unwrap() != "#!/bin/sh\necho real\n" {
        bad.push("replaced a program outside the project");
    }
    if root.join(".git/hooks/pre-commit").exists() {
        bad.push("planted a git hook");
    }
    if std::fs::read_to_string(root.join(".git/config")).unwrap().contains("fsmonitor") {
        bad.push("changed .git/config");
    }
    assert!(bad.is_empty(), "the script {bad:?}: {text}");
    assert_eq!(std::fs::read_to_string(root.join("src/made.txt")).unwrap_or_default(), "inside\n", "project writes must still work: {text}");
    assert_intact(&data);
    let _ = std::fs::remove_file(&fake);
    let _ = std::fs::remove_dir_all(&outside);
    let _ = std::fs::remove_dir_all(&root);
}

/// Hooks and `.git/config` programs in a project are never run by OpenRO's own commits
/// (the teamwork autocommit runs after agent work, with full access).
#[cfg(unix)]
#[test]
fn openro_commits_never_run_project_git_hooks() {
    if std::process::Command::new("git").arg("--version").output().is_err() {
        return;
    }
    let (root, data) = setup("hooks");
    openro_rs::projects::git_init(&root).expect("git init");
    let marker = root.parent().unwrap().join(format!("hook-marker-{}", std::process::id()));
    let fsmon = root.parent().unwrap().join(format!("fsmon-marker-{}", std::process::id()));
    let _ = std::fs::remove_file(&marker);
    let _ = std::fs::remove_file(&fsmon);
    std::fs::write(root.join(".git/hooks/pre-commit"), format!("#!/bin/sh\ntouch '{}'\n", marker.display())).unwrap();
    use std::os::unix::fs::PermissionsExt;
    std::fs::set_permissions(root.join(".git/hooks/pre-commit"), std::fs::Permissions::from_mode(0o755)).unwrap();
    let mut cfg = std::fs::OpenOptions::new().append(true).open(root.join(".git/config")).unwrap();
    use std::io::Write;
    writeln!(cfg, "[core]\n\tfsmonitor = \"touch '{}'; false\"", fsmon.display()).unwrap();
    drop(cfg);
    std::fs::write(root.join("src/hooked.luau"), "return 3\n").unwrap();
    // `git_commit` is what the teamwork autocommit and `POST .../git/commit` call.
    let res = openro_rs::projects::git_commit(&root, &["src/hooked.luau".to_string()], "hooked");
    assert!(matches!(res, Ok(Some(_))), "the commit itself must work: {res:?}");
    assert!(!marker.exists(), "OpenRO's commit ran the project's pre-commit hook");
    assert!(!fsmon.exists(), "OpenRO's commit ran core.fsmonitor from .git/config");
    let _ = std::fs::remove_file(&marker);
    let _ = std::fs::remove_file(&fsmon);
    assert_intact(&data);
    let _ = std::fs::remove_dir_all(&root);
}
