//! Handoff gate: the Roblox card-game craft lessons must stay executable in OpenRO.
//! Every lesson is mapped to a skill marker, a shipped Luau kit, a forge CLI
//! validator, or a live static-analysis detector — never prose alone.

use openro_rs::luau_check::analyze_script;
use std::path::PathBuf;

fn root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

fn read(rel: &str) -> String {
    std::fs::read_to_string(root().join(rel)).unwrap_or_else(|e| panic!("{rel}: {e}"))
}

#[test]
fn four_quality_skills_encode_the_game_lessons() {
    for (name, markers) in [
        (
            "anime-art-forge",
            vec![
                "--ref-image",
                "--camera-angle",
                "zero resemblance",
                "12-frame",
                "24 FPS",
                "--keep-tab",
                "Original IP Fail-Closed",
            ],
        ),
        (
            "polished-hud",
            vec![
                "Dual `ScreenGui` split",
                "CanvasGroup",
                "AutomaticSize.X",
                "90%-opacity",
                "Play Solo",
                "Vide.derive",
                "Vide.switch",
                "844x390",
            ],
        ),
        (
            "studio-pipeline",
            vec!["depends_on", "Play Solo", "critic", "visual_compare"],
        ),
        (
            "roblox-craft-bar",
            vec!["clean-room", "No named third-party characters", "#155"],
        ),
    ] {
        let doc = read(&format!("skills/openro-quality/{name}/SKILL.md"));
        assert!(doc.starts_with("---\n"), "{name} needs skill frontmatter");
        assert!(
            doc.contains(&format!("name: {name}")),
            "{name} frontmatter name"
        );
        for marker in markers {
            assert!(
                doc.contains(marker),
                "{name} skill lost lesson marker {marker:?}"
            );
        }
    }
}

#[test]
fn ui_pitfall_detectors_stay_live_for_the_hud_lessons() {
    let weak = r#"
local themeTargets = setmetatable({}, { __mode = "k" })
local function register(frame: GuiObject)
    themeTargets[frame] = true
end
return register
"#;
    assert!(
        analyze_script("ReplicatedStorage.WeakTheme", weak).has_code("E_WEAK_KEY_INSTANCE_CACHE")
    );

    let canvas = r#"
local cg = Instance.new("CanvasGroup")
cg.Name = "PersistentHudPanel"
return cg
"#;
    assert!(analyze_script("ReplicatedStorage.PersistentPanel", canvas)
        .has_code("E_PERSISTENT_CANVASGROUP"));

    let derive = r#"
local Vide = require(ReplicatedStorage.Packages.Vide)
local derived = Vide.derive(function() return 1 end)
return derived
"#;
    assert!(
        analyze_script("StarterPlayer.StarterPlayerScripts.TopDerive", derive)
            .has_code("E_VIDE_TOPLEVEL_DERIVE")
    );

    let show = r#"
local Vide = require(ReplicatedStorage.Packages.Vide)
return Vide.el("Frame", {}, {
    Vide.show(function() return tab() == "Roll" end, RollView),
    Vide.show(function() return tab() == "Cards" end, CardsView),
})
"#;
    assert!(
        analyze_script("StarterPlayer.StarterPlayerScripts.BranchShow", show)
            .has_code("E_VIDE_MULTIBRANCH_SHOW")
    );

    let transient = r#"
local cg = Instance.new("CanvasGroup")
cg.Name = "CinematicCutInTransient"
task.delay(0.5, function() cg:Destroy() end)
return cg
"#;
    assert!(
        !analyze_script("ReplicatedStorage.TransientCutIn", transient)
            .has_code("E_PERSISTENT_CANVASGROUP")
    );
}

#[test]
fn shipped_kits_keep_12f_24fps_fx_modes_and_90_percent_glass() {
    let stand = read("src/templates/StandAttackPlayerKit.luau");
    for marker in ["3-slot", "24 FPS", "12-frame", "FULL", "FAST", "OFF"] {
        assert!(
            stand.contains(marker),
            "StandAttackPlayerKit lost {marker:?}"
        );
    }
    let cutin = read("src/templates/CinematicCutInKit.luau");
    for marker in ["24 FPS", "12-frame", "transient CanvasGroup"] {
        assert!(cutin.contains(marker), "CinematicCutInKit lost {marker:?}");
    }
    let ui = read("src/templates/AnimeUiKit.luau");
    assert!(ui.contains("glassTransparency = 0.10"), "90% glass lost");
    let backdrop = read("src/templates/SanctumBackdropKit.luau");
    assert!(backdrop.contains("BlurEffect"), "blurred 3D backdrop lost");
    assert!(
        backdrop.contains("CharacterAutoLoads = false"),
        "pure-2D invariant lost"
    );
}

#[test]
fn forge_cli_enforces_original_ip_and_no_baked_ui_in_code() {
    let src = read("scripts/anime_art_forge.py");
    for marker in [
        "THIRD_PARTY_IP_NAMES",
        "validate_original_ip",
        "ORIGINAL_CHARACTER_CLAUSE",
        "validate_generated_prompt",
        "zero baked text",
        "12 frames total at 24 FPS",
        "Camera-angle diversity",
        "never reuse the default framing",
        "zero resemblance to any third-party franchise",
    ] {
        assert!(src.contains(marker), "anime_art_forge.py lost {marker:?}");
    }
    let test_src = read("scripts/test_anime_art_forge.py");
    for marker in [
        "test_third_party_ip_names_and_aliases_fail_closed",
        "test_generic_fantasy_names_are_allowed",
        "test_prompts_demand_original_no_resemblance_and_neutral_camera",
        "test_chained_sheet_reference_carryover_and_frame_ranges",
    ] {
        assert!(
            test_src.contains(marker),
            "forge contract tests lost {marker:?}"
        );
    }
}
