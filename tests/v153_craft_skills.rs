//! v1.53.0 (V153-C1): the anime craft skill is clean-room, carries its bar, and is named by the
//! Director (coordinator), Designer (art) and Builder role prompts in src/teamwork.rs.
//! Planted bug (run in scratch, never in the repo): a copy of teamwork.rs with the Builder marker
//! removed must make the role test fail.

const SKILL: &str = include_str!("../skills/openro-quality/anime-craft-bar/SKILL.md");
const TEAMWORK: &str = include_str!("../src/teamwork.rs");
const CRAFT_MARKER: &str = "anime-craft-bar";

#[test]
fn skill_has_frontmatter_bar_and_clean_room_statement() {
    assert!(SKILL.starts_with("---\n"), "skill must open with YAML frontmatter");
    assert!(SKILL.contains("name: anime-craft-bar"), "frontmatter must name the skill");
    assert!(SKILL.contains("description:"), "frontmatter must carry a description");
    assert!(SKILL.contains("Non-negotiable bar"), "missing the Non-negotiable bar section");
    assert!(SKILL.contains("Anti-goals"), "missing the Anti-goals section");
    assert!(SKILL.contains("clean-room"), "must state that the style is clean-room");
}

#[test]
fn skill_names_the_craft_markers() {
    let body = SKILL.to_lowercase();
    for marker in ["rarity", "beveled", "embossed", "badge", "expressive", "trim"] {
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
        ("coordinator (Director)", role_block(src, "\"coordinator\" => concat!(", "\"verifier\" => concat!(")),
        ("art (Designer)", role_block(src, "\"art\" => concat!(", "\"audio\" => concat!(")),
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
