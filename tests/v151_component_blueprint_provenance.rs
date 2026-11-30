//! OpenRO v1.51 — clean-room component blueprint provenance gate.
//!
//! Every critical invariant is proven to FAIL on a planted bug before it is
//! trusted: ripped asset ids, ripped code flags, missing/ambiguous source,
//! deterministic output and a symlink escape out of the project folder.

use openro_rs::config::scratch_root;
use openro_rs::reference_search::{
    generate_blueprint, validate_blueprint, write_blueprint, BLUEPRINT_REL, BLUEPRINT_SCHEMA,
};
use serde_json::{json, Value};
use std::fs;
use std::os::unix::fs::symlink;
use std::path::{Path, PathBuf};

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root
        .join("v151-component-blueprint")
        .join(label)
        .join(std::process::id().to_string());
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

fn body() -> Value {
    json!({
        "place_id": "12345678",
        "notes": "Observed a short round-based arena; keep the pacing, change the setting.",
        "thumbnails": [{"label": "menu"}, {"label": "arena"}],
        "mechanics": {
            "core_loops": [
                "enter arena -> clear three waves -> results",
                "respawn with cooldown_s=2",
            ],
            "state_machines": ["menu -> playing -> results"],
            "ui_taxonomy": ["compact health bar", "wave counter"],
            "motion_vfx": ["hit flash duration_s=0.12", "ring burst"],
            "economy_curves": ["coins_per_wave=25"],
        },
    })
}

fn blueprint() -> Value {
    generate_blueprint(&body()).expect("positive control must generate")
}

fn reasons(v: &Value) -> String {
    validate_blueprint(v).join(" | ")
}

#[test]
fn generation_is_deterministic_and_clean() {
    let a = blueprint();
    let b = blueprint();
    assert_eq!(a, b, "identical input must produce identical JSON");
    assert_eq!(a["schema"], json!(BLUEPRINT_SCHEMA));
    assert_eq!(a["source"], json!("12345678"));
    assert_eq!(a["provenance"]["method"], json!("clean_room_observation"));
    assert_eq!(a["provenance"]["ripped_assets"], json!(0));
    assert_eq!(a["provenance"]["ripped_code"], json!(0));
    assert!(reasons(&a).is_empty(), "{}", reasons(&a));
    let text = serde_json::to_string(&a)
        .expect("encode")
        .to_ascii_lowercase();
    for token in ["rbxassetid://", ".rbxm", ".mesh"] {
        assert!(
            !text.contains(token),
            "generated blueprint contains {token}"
        );
    }
    for family in [
        "core_loops",
        "state_machines",
        "ui_taxonomy",
        "motion_vfx",
        "economy_curves",
    ] {
        let arr = a[family].as_array().expect("family is an array");
        let mut sorted = arr.clone();
        sorted.sort_by(|x, y| x.as_str().unwrap_or("").cmp(y.as_str().unwrap_or("")));
        assert_eq!(arr, &sorted, "{family} must be sorted");
    }
    let comps = a["components"].as_array().expect("components array");
    assert_eq!(
        comps.len(),
        8,
        "one original component per observed mechanic"
    );
    for c in comps {
        assert!(c["id"].as_str().is_some_and(|s| !s.is_empty()));
        assert!(c["kind"].as_str().is_some_and(|s| !s.is_empty()));
        assert!(c["parameters"].is_object());
        assert!(c["luau_spec"]
            .as_str()
            .is_some_and(|s| s.contains("new IP")));
        assert_eq!(c["new_ip"], json!(true));
    }
    let mut ids: Vec<&str> = comps.iter().map(|c| c["id"].as_str().unwrap()).collect();
    ids.sort();
    ids.dedup();
    assert_eq!(ids.len(), comps.len(), "component ids must be unique");
}

#[test]
fn missing_or_ambiguous_source_fails_closed() {
    assert!(generate_blueprint(&json!({})).is_err());
    assert!(generate_blueprint(&json!({"place_id": 123})).is_err());
    assert!(generate_blueprint(&json!({
        "place_id": "12345678",
        "url": "https://www.roblox.com/games/87654321/Example",
    }))
    .is_err());
    let from_url = generate_blueprint(&json!({
        "url": "https://www.roblox.com/games/12345678/Example",
    }))
    .expect("a single URL is enough");
    assert_eq!(from_url["source"], json!("12345678"));
}

#[test]
fn planted_bug_rbxassetid_is_rejected() {
    let ok = blueprint();
    assert!(
        reasons(&ok).is_empty(),
        "positive control: {}",
        reasons(&ok)
    );
    let mut bad = ok.clone();
    bad["components"][0]["parameters"]["asset"] = json!("rbxassetid://987654321");
    let errs = validate_blueprint(&bad);
    assert!(errs.iter().any(|e| e.contains("rbxassetid://")), "{errs:?}");
    let dir = scratch("bug-rbxassetid");
    assert!(
        write_blueprint(&dir, &bad).is_err(),
        "write must fail closed"
    );
    assert!(!dir.join(BLUEPRINT_REL).exists(), "no file may be written");
}

#[test]
fn planted_bug_ripped_code_is_rejected() {
    let ok = blueprint();
    assert!(
        reasons(&ok).is_empty(),
        "positive control: {}",
        reasons(&ok)
    );
    let mut bad = ok.clone();
    bad["provenance"]["ripped_code"] = json!(1);
    let errs = validate_blueprint(&bad);
    assert!(errs.iter().any(|e| e.contains("ripped_code")), "{errs:?}");
    let dir = scratch("bug-ripped-code");
    assert!(
        write_blueprint(&dir, &bad).is_err(),
        "write must fail closed"
    );
    assert!(!dir.join(BLUEPRINT_REL).exists(), "no file may be written");
}

#[test]
fn planted_bug_ripped_assets_and_nested_keys_are_rejected() {
    let mut bad = blueprint();
    bad["provenance"]["ripped_assets"] = json!(2);
    assert!(reasons(&bad).contains("ripped_assets"), "{}", reasons(&bad));
    let mut nested = blueprint();
    nested["components"][0]["parameters"]["a b.mesh"] = json!("safe value");
    assert!(reasons(&nested).contains(".mesh"), "{}", reasons(&nested));
}

#[test]
fn write_is_atomic_confined_and_validate_first() {
    let ok = blueprint();
    let dir = scratch("write");
    let path = write_blueprint(&dir, &ok).expect("write");
    assert_eq!(path, dir.join(BLUEPRINT_REL));
    let text = fs::read_to_string(&path).expect("read back");
    assert!(text.ends_with('\n'), "trailing newline required");
    let read: Value = serde_json::from_str(&text).expect("parse back");
    assert_eq!(read, ok);
    assert!(!dir
        .join("ops/reference/component-blueprint.json.tmp-openro")
        .exists());

    let mut changed = ok.clone();
    changed["provenance"]["notes"] = json!("Updated observation");
    write_blueprint(&dir, &changed).expect("overwrite");
    assert_eq!(
        serde_json::from_str::<Value>(&fs::read_to_string(&path).unwrap()).unwrap(),
        changed
    );
}

#[test]
fn symlink_escape_from_project_reference_dir_fails_closed() {
    let base = scratch("traversal");
    let dir = base.join("project");
    fs::create_dir_all(dir.join("ops")).expect("project ops dir");
    let outside = base.join("outside");
    fs::create_dir_all(&outside).expect("outside dir");
    symlink(&outside, dir.join("ops/reference")).expect("symlink");

    let err = write_blueprint(&dir, &blueprint()).expect_err("symlink escape must fail");
    assert!(
        err.contains("leaves the project folder") || err.contains("symlink"),
        "{err}"
    );
    assert!(
        !outside.join("component-blueprint.json").exists(),
        "nothing outside the project"
    );
    assert!(
        !dir.join(BLUEPRINT_REL).exists(),
        "no in-project file either"
    );
}
