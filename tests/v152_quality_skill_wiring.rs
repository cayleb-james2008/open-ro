//! v1.52.0 — the quality bar must be encoded in swarm skills and in the
//! Director/Verifier prompts, not left to a high-intelligence model to infer.

use std::path::PathBuf;

const ROLE_RULES: &str = include_str!("../src/teamwork.rs");
const FORGE_SKILL: &str = include_str!("../skills/openro-quality/hero-forge-quality/SKILL.md");
const HUD_SKILL: &str = include_str!("../skills/openro-quality/polished-hud/SKILL.md");

#[test]
fn director_loads_quality_skills_before_asset_or_ui_work() {
    assert!(ROLE_RULES.contains("hero-forge-quality"), "Director must discover the hero forge bar");
    assert!(ROLE_RULES.contains("polished-hud"), "Director must discover the HUD bar");
    let coordinator_start = ROLE_RULES
        .find("\"coordinator\" | \"director\" => concat!")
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
    for (name, text, bar_heading) in [
        ("hero-forge-quality", FORGE_SKILL, "## The bar"),
        ("polished-hud", HUD_SKILL, "Non-negotiable bar"),
    ] {
        assert!(text.starts_with("---\n"), "{name} needs frontmatter");
        assert!(text.contains(&format!("name: {name}")), "{name} frontmatter name");
        assert!(text.contains("description:"), "{name} frontmatter description");
        assert!(text.contains(bar_heading), "{name} must state an explicit bar");
    }
    assert!(HUD_SKILL.contains("Anti-goals"), "polished-hud must state anti-goals");
    assert!(FORGE_SKILL.contains("eyes with pupils and highlights"), "anime detail must be explicit");
    assert!(FORGE_SKILL.contains("rim"), "layered ornament must be explicit");
    assert!(FORGE_SKILL.contains("Fix the design, never the check"), "gates must stay frozen");
    assert!(FORGE_SKILL.contains("No raw neon"), "anti-goals must stay explicit");
    assert!(FORGE_SKILL.contains("roblox-voxel-forge"), "voxel build route must be encoded");
    assert!(FORGE_SKILL.contains("forma-modeling"), "code-built route must be encoded");
    let art_reframe = std::fs::read_to_string(
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("src/bin/asset_forge_sheet_from_art.py"),
    ).expect("sheet reframe script must exist");
    assert!(art_reframe.contains("matte_flat_background"), "must matte real generated art");
    assert!(art_reframe.contains("(1536, 512)") || art_reframe.contains("1536, 512"), "must emit the frozen sheet size");
    assert!(HUD_SKILL.contains("glass plate"), "HUD must not be a bare wireframe");
    assert!(HUD_SKILL.contains("844x390"), "phone viewport must be checked");
}

#[test]
fn teamwork_wires_forge_autoproduce_sheet_from_art_and_sheet_validate() {
    for tool in ["asset_forge_autoproduce", "sheet_from_art", "sheet_validate"] {
        assert!(
            ROLE_RULES.contains(&format!("\"{tool}\" =>")),
            "src/teamwork.rs execute_tool missing `{tool}`"
        );
        assert!(
            ROLE_RULES.contains(&format!("`{tool}`")),
            "src/teamwork.rs worker prompt missing `{tool}`"
        );
    }

    let proj = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("v153-forge-tool-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&proj);
    std::fs::create_dir_all(&proj).unwrap();

    // Missing source & traversal must fail closed.
    assert!(openro_rs::asset_forge::reframe_sheet_from_art(
        &proj,
        &serde_json::json!({ "asset": "egg", "source": "../escape.png" }),
    )
    .is_err());
    assert!(openro_rs::asset_forge::reframe_sheet_from_art(
        &proj,
        &serde_json::json!({ "asset": "egg", "source": "art/missing.png" }),
    )
    .is_err());
    let _ = std::fs::remove_dir_all(&proj);
}
