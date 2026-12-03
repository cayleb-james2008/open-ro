//! v1.53.0 (V153-C1): the anime craft skill is clean-room, carries its bar, and is named by the
//! Director (coordinator), Designer (art) and Builder role prompts in src/teamwork.rs.
//! Planted bug (run in scratch, never in the repo): a copy of teamwork.rs with the Builder marker
//! removed must make the role test fail.

const SKILL: &str = include_str!("../skills/openro-quality/olympus-craft-bar/SKILL.md");
const TEAMWORK: &str = include_str!("../src/teamwork.rs");
const CRAFT_MARKER: &str = "olympus-craft-bar";

#[test]
fn skill_has_frontmatter_bar_and_clean_room_statement() {
    assert!(SKILL.starts_with("---\n"), "skill must open with YAML frontmatter");
    assert!(SKILL.contains("name: olympus-craft-bar"), "frontmatter must name the skill");
    assert!(SKILL.contains("description:"), "frontmatter must carry a description");
    assert!(SKILL.contains("Non-negotiable bar"), "missing the Non-negotiable bar section");
    assert!(SKILL.contains("Anti-goals"), "missing the Anti-goals section");
    assert!(SKILL.contains("clean-room"), "must state that the style is clean-room");
}

#[test]
fn skill_names_the_craft_markers() {
    let body = SKILL.to_lowercase();
    for marker in ["rarity", "beveled", "badge", "obsidian", "smoothvoxel", "world.low_pbr_fidelity"] {
        assert!(body.contains(marker), "skill is missing the craft marker `{marker}`");
    }
}

#[test]
fn skill_body_names_no_existing_game() {
    let body = SKILL.to_lowercase();
    assert!(!body.contains("anime crusaders"), "skill body must not name an existing game");
}

/// One role's prompt block in teamwork.rs: from its `"role" => concat!(` line up to the next role.
fn role_block<'a>(src: &'a str, start: &str, end: &str) -> &'a str {
    let from = src.find(start).unwrap_or_else(|| panic!("role marker not found: {start}"));
    let after = from + start.len();
    let to = src[after..]
        .find(end)
        .map(|i| after + i)
        .unwrap_or_else(|| panic!("end marker not found after {start}: {end}"));
    &src[from..to]
}

/// The craft roles whose prompt block does not name the craft skill.
fn roles_missing_craft_marker(src: &str) -> Vec<&'static str> {
    let roles: [(&'static str, &str); 3] = [
        ("coordinator (Director)", role_block(src, "\"coordinator\" | \"director\" => concat!(", "\"verifier\" | \"tester\" | \"tester_2\" | \"critic\" | \"critic_2\" => concat!(")),
        ("art (Designer)", role_block(src, "\"art\" => concat!(", "\"juice\" | \"audio\" => concat!(")),
        ("builder", role_block(src, "\"builder\" => concat!(", "_ => concat!(")),
    ];
    roles
        .iter()
        .filter(|(_, block)| !block.contains(CRAFT_MARKER))
        .map(|(name, _)| *name)
        .collect()
}

#[test]
fn director_designer_and_builder_prompts_name_the_craft_skill() {
    let missing = roles_missing_craft_marker(TEAMWORK);
    assert!(
        missing.is_empty(),
        "these role prompts in src/teamwork.rs do not name `{CRAFT_MARKER}`: {missing:?}"
    );
}

#[test]
fn quality_skills_resolve_in_arbitrary_project_dir_without_disk_packs() {
    use openro_rs::skills::{read_oss_skill_pack_in, search_oss_skill_packs_in};
    use serde_json::json;
    use std::path::PathBuf;
    use std::sync::Mutex;

    static ENV_GUARD: Mutex<()> = Mutex::new(());
    let _g = ENV_GUARD.lock().unwrap();

    let ext_project = PathBuf::from(env!("CARGO_TARGET_DIR"))
        .join(format!("v153-ext-proj-{}", std::process::id()));
    let empty_packs = ext_project.join("empty-packs");
    let _ = std::fs::remove_dir_all(&ext_project);
    std::fs::create_dir_all(&empty_packs).unwrap();

    let prev = std::env::var_os("OPENRO_SKILL_PACKS_DIR");
    std::env::set_var("OPENRO_SKILL_PACKS_DIR", &empty_packs);

    for (slug, marker) in [
        ("olympus-craft-bar", "card grids"),
        ("polished-hud", "844x390"),
        ("hero-forge-quality", "eyes with iris/pupil/catchlight"),
        ("trending-simulator-systems", "DataStoreService:UpdateAsync"),
        ("aaa-roblox-workflows", "CrowdNavService"),
    ] {
        let search = search_oss_skill_packs_in(slug, 10, Some(&ext_project));
        assert_eq!(search["count"], json!(1), "search missing {slug}: {search}");

        // Workers call skills_read with {"skill": "..."}, {"name": "..."}, {"path": "..."},
        // or the full "openro-quality/<slug>/SKILL.md".
        for req in [
            json!({ "skill": slug }),
            json!({ "name": slug }),
            json!({ "path": slug }),
            json!({ "path": format!("openro-quality/{slug}/SKILL.md") }),
        ] {
            let res = read_oss_skill_pack_in(&req, Some(&ext_project))
                .unwrap_or_else(|e| panic!("failed reading {slug} via {req}: {}", e.msg));
            assert!(
                res["content"]
                    .as_str()
                    .unwrap_or("")
                    .to_ascii_lowercase()
                    .contains(&marker.to_ascii_lowercase()),
                "unexpected content for {slug} via {req}: {res}"
            );
        }
    }

    // Security invariants must remain intact even with built-in fallback.
    assert!(read_oss_skill_pack_in(&json!({ "path": "../olympus-craft-bar" }), Some(&ext_project)).is_err());
    assert!(read_oss_skill_pack_in(&json!({ "path": "%2e%2e/olympus-craft-bar" }), Some(&ext_project)).is_err());

    match prev {
        Some(v) => std::env::set_var("OPENRO_SKILL_PACKS_DIR", v),
        None => std::env::remove_var("OPENRO_SKILL_PACKS_DIR"),
    }
    let _ = std::fs::remove_dir_all(&ext_project);
}
