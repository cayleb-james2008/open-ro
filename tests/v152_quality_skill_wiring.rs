//! v1.52.0 — the quality bar must be encoded in swarm skills and in the
//! Director/Verifier prompts, not left to a high-intelligence model to infer.

const ROLE_RULES: &str = include_str!("../src/teamwork.rs");
const FORGE_SKILL: &str = include_str!("../skills/openro-quality/hero-forge-quality/SKILL.md");
const HUD_SKILL: &str = include_str!("../skills/openro-quality/polished-hud/SKILL.md");

#[test]
fn director_loads_quality_skills_before_asset_or_ui_work() {
    assert!(ROLE_RULES.contains("hero-forge-quality"), "Director must discover the hero forge bar");
    assert!(ROLE_RULES.contains("polished-hud"), "Director must discover the HUD bar");
    let coordinator_start = ROLE_RULES
        .find("\"coordinator\" => concat!")
        .expect("coordinator role must exist");
    let coordinator = &ROLE_RULES[coordinator_start..];
    let position = coordinator
        .find("Quality skills first")
        .expect("Director must have a skills-first rule");
    let studio_position = coordinator
        .find("Studio-Native First")
        .expect("existing Studio-Native rule must remain");
    assert!(position < studio_position, "quality skills must be loaded before build work");
}

#[test]
fn verifier_judges_against_the_written_bar() {
    assert!(ROLE_RULES.contains("judge against its written bar"), "Verifier must use the skill bar");
    assert!(ROLE_RULES.contains("ONE complete sweep"), "sweep gate must remain");
}

#[test]
fn skill_files_declare_frontmatter_and_concrete_checklists() {
    for (name, text) in [
        ("hero-forge-quality", FORGE_SKILL),
        ("polished-hud", HUD_SKILL),
    ] {
        assert!(text.starts_with("---\n"), "{name} needs frontmatter");
        assert!(text.contains(&format!("name: {name}")), "{name} frontmatter name");
        assert!(text.contains("description:"), "{name} frontmatter description");
        assert!(text.contains("Non-negotiable bar"), "{name} must state an explicit bar");
        assert!(text.contains("Anti-goals"), "{name} must state anti-goals");
    }
    assert!(FORGE_SKILL.contains("eyes with iris/pupil/catchlight"), "anime detail must be explicit");
    assert!(FORGE_SKILL.contains("gold rim"), "layered ornament must be explicit");
    assert!(FORGE_SKILL.contains("unmodified"), "gates must stay frozen");
    assert!(HUD_SKILL.contains("glass plate"), "HUD must not be a bare wireframe");
    assert!(HUD_SKILL.contains("844x390"), "phone viewport must be checked");
}
