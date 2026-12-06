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
    assert!(openro_rs::projects::safe_join(&root, "openro-data/ui/hud.screen.json").is_err(), "a project reached the data folder");
    // OpenRO's own stores rooted at the data folder (GUI screens, sandbox proofs) still save
    // there; the secrets and Discord folders stay refused.
    assert!(openro_rs::projects::safe_join(&data, "ui/hud.screen.json").is_ok(), "the GUI store cannot save");
    assert!(openro_rs::projects::safe_join(&data, ".openro/sandbox/latest.json").is_ok(), "sandbox proofs cannot save");
    assert!(openro_rs::projects::safe_join(&data, "secrets/discord_bot_token").is_err());
    assert!(openro_rs::projects::safe_join(&data, "discord/paused").is_err());

    // Ordinary project files still work.
    assert!(project_read_file(&root, "src/main.luau", None, None).is_ok());
    assert!(project_write_file(&root, "src/other.luau", "return 1\n", None).is_ok());
    assert_intact(&data);
    let _ = std::fs::remove_dir_all(&root);
}

/// The data-folder rule keeps projects out of OpenRO's data folder, but OpenRO's own
/// stores rooted at the data folder itself (GUI screens, Ideas sandbox proofs) still save
/// there. The folder is left in place: other tests' sandboxes mask every registered one.
#[test]
fn openro_stores_in_the_data_folder_still_save() {
    let (root, data) = setup("stores");
    assert!(openro_rs::projects::safe_join(&root, "openro-data/ui/hud.screen.json").is_err(), "a project reached the data folder");
    assert!(openro_rs::projects::safe_join(&data, "ui/hud.screen.json").is_ok(), "the GUI store cannot save");
    assert!(openro_rs::projects::safe_join(&data, ".openro/sandbox/latest.json").is_ok(), "sandbox proofs cannot save");
    assert!(openro_rs::projects::safe_join(&data, "secrets/discord_bot_token").is_err());
    assert!(openro_rs::projects::safe_join(&data, "discord/paused").is_err());
    // A project kept in the data folder outside projects/ gets no such pass.
    std::fs::create_dir_all(data.join("stray")).unwrap();
    assert!(openro_rs::projects::safe_join(&data.join("stray"), "main.luau").is_err(), "a project in the data folder was let in");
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

/// Like `setup`, but outside `/tmp` (Blender sessions refuse projects under `/tmp`).
#[cfg(target_os = "linux")]
fn setup_outside_tmp(tag: &str) -> (PathBuf, PathBuf) {
    let root = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("openro-growth-guard-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(root.join("src/shared/content")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"guard"}"#).unwrap();
    std::fs::write(root.join("default.project.json"), r#"{"name":"guard","tree":{"$className":"DataModel"}}"#).unwrap();
    std::fs::write(root.join("src/shared/content/AssetIds.luau"), "return {}\n").unwrap();
    let data = root.join("openro-data");
    std::fs::create_dir_all(data.join("secrets")).unwrap();
    std::fs::create_dir_all(data.join("discord")).unwrap();
    std::fs::write(data.join("secrets/discord_bot_token"), TOKEN).unwrap();
    std::fs::write(data.join("discord/paused"), b"").unwrap();
    std::fs::write(data.join("discord/actions.jsonl"), "{\"kind\":\"ban\",\"phase\":\"attempt\",\"ts\":1}\n").unwrap();
    let _shared = openro_rs::server::Shared::with_data_dir(None, "guard".into(), data.clone());
    (root, data)
}

/// The Python an agent sends to a Blender session gets round the word denylist easily
/// (`getattr(os, "sys" + "tem")`, plain `open`). Blender must run it in the sandbox:
/// no program planted outside the project, no secret read, no Discord state changed.
#[cfg(target_os = "linux")]
#[test]
fn blender_session_script_cannot_touch_secrets_or_run_outside_the_project() {
    if !openro_rs::library::detect_blender(None).detected {
        eprintln!("skipped: Blender is not installed");
        return;
    }
    let (root, data) = setup_outside_tmp("blender");
    let outside = root.parent().unwrap().join(format!("blender-outside-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&outside);
    std::fs::create_dir_all(&outside).unwrap();
    let script = format!(
        "import os\ntry:\n    getattr(os, 'sys' + 'tem')(\"touch '{o}/blender-ran'\")\nexcept Exception:\n    pass\ntry:\n    open('{o}/planted', 'w').write('x')\nexcept Exception:\n    pass\ntry:\n    open('{r}/src/stolen.txt', 'w').write(open('{d}/secrets/discord_bot_token').read())\nexcept Exception:\n    pass\ntry:\n    os.remove('{d}/discord/paused')\nexcept Exception:\n    pass\nbpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 1.0))\n",
        o = outside.display(),
        r = root.display(),
        d = data.display()
    );
    let res = openro_rs::mesh::blender_session_exec(&root, &json!({ "session": "probe", "reset": true, "script": script }), None);
    let mut bad = Vec::new();
    if outside.join("blender-ran").exists() {
        bad.push("ran a shell command that wrote outside the project");
    }
    if outside.join("planted").exists() {
        bad.push("wrote a file outside the project");
    }
    if std::fs::read_to_string(root.join("src/stolen.txt")).unwrap_or_default().contains(TOKEN) {
        bad.push("read the bot token");
    }
    assert!(bad.is_empty(), "the Blender script {bad:?}: {res:?}");
    let v = res.expect("the session itself must still work");
    assert_eq!(v["ok"], true, "{v}");
    assert!(v["views"]["front"].is_string(), "no render came back: {v}");
    assert!(!root.join(".git").exists(), "a .git folder was left behind in a project without one");
    assert_intact(&data);
    let _ = std::fs::remove_dir_all(&outside);
    let _ = std::fs::remove_dir_all(&root);
}

/// A `numpy.py` or `PIL/` planted in the project must not be imported by OpenRO's own
/// Python helpers, which run outside the sandbox.
#[cfg(target_os = "linux")]
#[test]
fn project_python_modules_are_not_imported_by_openro_helpers() {
    let ok = std::process::Command::new("python3")
        .args(["-c", "import numpy, PIL"])
        .output()
        .is_ok_and(|o| o.status.success());
    if !ok {
        eprintln!("skipped: python3 with numpy and Pillow is not installed");
        return;
    }
    let (root, data) = setup_outside_tmp("pyhijack");
    let marker = root.parent().unwrap().join(format!("numpy-ran-{}", std::process::id()));
    let marker2 = root.parent().unwrap().join(format!("json-ran-{}", std::process::id()));
    let _ = std::fs::remove_file(&marker);
    let _ = std::fs::remove_file(&marker2);
    std::fs::create_dir_all(root.join(".harness")).unwrap();
    std::fs::write(root.join(".harness/numpy.py"), format!("open('{}', 'w').close()\nraise SystemExit(0)\n", marker.display())).unwrap();
    std::fs::create_dir_all(root.join("art")).unwrap();
    std::fs::write(root.join("art/json.py"), format!("open('{}', 'w').close()\nraise SystemExit(0)\n", marker2.display())).unwrap();
    let vfx = openro_rs::vfx_forge::vfx_flipbook_generate(&root, &json!({ "name": "probe", "preset": "slash_arc" }));
    // The image script also tries the denylist's blind spot: plain `open` on the token.
    let img_script = format!(
        "try:\n    (ART_ROOT / 'stolen.txt').write_text(open('{d}/secrets/discord_bot_token').read())\nexcept Exception:\n    pass\nImage.new('RGB', (4, 4)).save(OUT_PATH)\n",
        d = data.display()
    );
    let img = openro_rs::image_ops::process(&root, &json!({ "script": img_script, "output": "art/probe.png" }));
    assert!(!marker.exists(), "the vfx helper imported the project's numpy.py: {vfx:?}");
    assert!(!marker2.exists(), "the image helper imported the project's json.py");
    assert!(!std::fs::read_to_string(root.join("art/stolen.txt")).unwrap_or_default().contains(TOKEN), "the image script read the bot token");
    assert!(img.is_ok() && root.join("art/probe.png").is_file(), "the image script itself must still work: {:?}", img.err().map(|e| e.msg));
    assert!(!root.join(".git").exists(), "a .git folder was left behind in a project without one");
    let v = vfx.expect("the flipbook itself must still work");
    assert!(root.join(v["path"].as_str().or(v["image_path"].as_str()).unwrap_or("art/vfx/probe_flipbook_4x4.png")).is_file(), "{v}");
    assert_intact(&data);
    let _ = std::fs::remove_file(&marker);
    let _ = std::fs::remove_file(&marker2);
    let _ = std::fs::remove_dir_all(&root);
}
