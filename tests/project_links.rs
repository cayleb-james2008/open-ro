//! A project can only pack files that are inside it. A link inside a `$path` folder,
//! or a nested `*.project.json` whose `$path` climbs out, must not pull in files from
//! elsewhere on the machine (for example a model CLI's sign-in file in the home folder).

#![cfg(unix)]

use std::path::{Path, PathBuf};

const OUTSIDE: &str = "outside-secret-9f31c7";

fn temp(tag: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-links-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

/// A project folder plus a sibling folder holding a file the project must never read.
fn project(tag: &str) -> (PathBuf, PathBuf) {
    let base = temp(tag);
    let outside = base.join("outside");
    std::fs::create_dir_all(&outside).unwrap();
    std::fs::write(outside.join("secret.luau"), format!("return \"{OUTSIDE}\"\n")).unwrap();
    let root = base.join("proj");
    std::fs::create_dir_all(root.join("src")).unwrap();
    std::fs::write(root.join("openro.project.json"), r#"{"name":"links"}"#).unwrap();
    std::fs::write(
        root.join("default.project.json"),
        r#"{"name":"links","tree":{"$className":"DataModel","ReplicatedStorage":{"$path":"src"}}}"#,
    )
    .unwrap();
    std::fs::write(root.join("src/a.luau"), "return 1\n").unwrap();
    (root, outside)
}

fn built_text(root: &Path, record: &serde_json::Value) -> String {
    let rel = record["output"].as_str().or_else(|| record["out"].as_str()).unwrap_or("build/links.rbxlx");
    std::fs::read_to_string(root.join(rel)).unwrap_or_default()
}

#[test]
fn a_link_inside_the_project_is_not_followed() {
    let (root, outside) = project("symlink");
    std::os::unix::fs::symlink(outside.join("secret.luau"), root.join("src/leak.luau")).unwrap();
    std::os::unix::fs::symlink(&outside, root.join("src/leakdir")).unwrap();
    // A folder whose init script and meta file are links.
    std::fs::create_dir_all(root.join("src/sub")).unwrap();
    std::os::unix::fs::symlink(outside.join("secret.luau"), root.join("src/sub/init.luau")).unwrap();
    std::fs::write(outside.join("init.meta.json"), format!(r#"{{"properties":{{"Name2":"{OUTSIDE}"}}}}"#)).unwrap();
    std::os::unix::fs::symlink(outside.join("init.meta.json"), root.join("src/sub/init.meta.json")).unwrap();

    let tree = openro_rs::projects::load_tree(&root, "default.project.json").unwrap();
    let names = format!("{:?}", tree.services);
    assert!(!names.contains(OUTSIDE), "the loader read a file through a link: {names}");

    let rec = openro_rs::projects::build(&root, "builtin", None).expect("build");
    let text = built_text(&root, &rec);
    assert!(text.contains("return 1"), "the real script should be built: {rec}");
    assert!(!text.contains(OUTSIDE), "the build packed a file from outside the project");
    let _ = std::fs::remove_dir_all(root.parent().unwrap());
}

fn fake_rojo(root: &Path) -> (PathBuf, PathBuf) {
    use std::os::unix::fs::PermissionsExt;
    let marker = root.join("rojo-ran");
    let fake = root.parent().unwrap().join("fake-rojo");
    std::fs::write(&fake, format!("#!/bin/sh\ntouch '{}'\n[ \"$3\" = -o ] && printf '<roblox version=\"4\"></roblox>' > \"$4\"\nexit 0\n", marker.display())).unwrap();
    std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
    (fake, marker)
}

/// The check must not refuse ordinary projects, including a Wally-style nested project.
#[test]
fn rojo_still_builds_a_project_that_stays_inside() {
    let (root, _outside) = project("inside");
    std::fs::create_dir_all(root.join("src/pkg/src")).unwrap();
    std::fs::write(root.join("src/pkg/default.project.json"), r#"{"name":"pkg","tree":{"$path":"src"}}"#).unwrap();
    std::fs::write(root.join("src/pkg/src/init.luau"), "return 2\n").unwrap();
    let (fake, marker) = fake_rojo(&root);
    let res = with_rojo(&fake, || openro_rs::projects::build(&root, "rojo", None));
    assert!(res.is_ok(), "a project inside its folder should build: {res:?}");
    assert!(marker.exists(), "rojo should have been started");
    let _ = std::fs::remove_dir_all(root.parent().unwrap());
}

/// Tests in this binary run in parallel and share `OPENRO_ROJO`.
fn with_rojo<T>(fake: &Path, f: impl FnOnce() -> T) -> T {
    static LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    std::env::set_var("OPENRO_ROJO", fake);
    let out = f();
    std::env::remove_var("OPENRO_ROJO");
    out
}

#[test]
fn rojo_is_not_started_on_a_project_that_reaches_outside() {
    let (root, _outside) = project("nested");
    // Rojo treats a folder holding default.project.json as a nested project and follows its $path.
    std::fs::create_dir_all(root.join("src/pkg")).unwrap();
    std::fs::write(root.join("src/pkg/default.project.json"), r#"{"name":"pkg","tree":{"$path":"../../../outside"}}"#).unwrap();
    let (fake, marker) = fake_rojo(&root);
    let res = with_rojo(&fake, || openro_rs::projects::build(&root, "rojo", None));
    assert!(res.is_err(), "the build should be refused: {res:?}");
    assert!(!marker.exists(), "rojo was started on a project that reaches outside its folder");
    let _ = std::fs::remove_dir_all(root.parent().unwrap());
}
