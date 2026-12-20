//! Regression for the OSS skill-pack walker bound: SKILL.md files nested four or more
//! directories below the packs root must be discoverable through the public search API.
//! The fixture lives under CARGO_TARGET_DIR and the env var is guarded + restored.

use openro_rs::skills::search_oss_skill_packs_in;
use serde_json::json;
use std::path::PathBuf;
use std::sync::Mutex;

static ENV_GUARD: Mutex<()> = Mutex::new(());

/// Restores OPENRO_SKILL_PACKS_DIR and removes the fixture even if an assertion panics.
struct FixtureGuard {
    previous: Option<std::ffi::OsString>,
    root: PathBuf,
}

impl Drop for FixtureGuard {
    fn drop(&mut self) {
        match &self.previous {
            Some(v) => std::env::set_var("OPENRO_SKILL_PACKS_DIR", v),
            None => std::env::remove_var("OPENRO_SKILL_PACKS_DIR"),
        }
        let _ = std::fs::remove_dir_all(&self.root);
    }
}

#[test]
fn deep_skill_md_is_discovered_via_public_search_api() {
    let _env_lock = ENV_GUARD.lock().unwrap_or_else(|e| e.into_inner());

    let unique = format!(
        "skill-depth-regression-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    );
    let base = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(unique);
    let packs = base.join("packs");

    // Four real directory levels below the packs root: group/cat/pack/skilldepth-deep-fixture.
    let deep = packs.join("group/cat/pack/skilldepth-deep-fixture");
    std::fs::create_dir_all(&deep).unwrap();
    std::fs::write(
        deep.join("SKILL.md"),
        "---\nname: skilldepth-deep-fixture\ndescription: deep fixture for skill-depth regression\n---\n\n# Deep fixture\n",
    )
    .unwrap();

    let previous = std::env::var_os("OPENRO_SKILL_PACKS_DIR");
    std::env::set_var("OPENRO_SKILL_PACKS_DIR", &packs);
    let _cleanup = FixtureGuard { previous, root: base.clone() };

    let res = search_oss_skill_packs_in("skilldepth", 10, Some(&base));
    assert_eq!(res["count"], json!(1), "deep SKILL.md was not discovered: {res}");
    let skills = res["skills"].as_array().expect("skills field must be an array");
    let found = skills
        .iter()
        .find(|s| s["name"] == json!("skilldepth-deep-fixture"))
        .unwrap_or_else(|| panic!("deep fixture missing from search results: {res}"));
    assert_eq!(
        found["path"],
        json!("group/cat/pack/skilldepth-deep-fixture/SKILL.md")
    );
}
