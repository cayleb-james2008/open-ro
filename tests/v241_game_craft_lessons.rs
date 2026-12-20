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
                "Follow the target game's naming decisions",
                "12-frame",
                "24 FPS",
                "--keep-tab",
                "Reference likeness and project naming",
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
            vec!["clean-room", "#155"],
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

    let sloppy_lines = r#"
local fx = Instance.new("ImageLabel")
fx.Image = AssetIds.VFX.fx_speedlines
return fx
"#;
    assert!(
        analyze_script("StarterPlayer.StarterPlayerScripts.BadSpeedlines", sloppy_lines)
            .has_code("E_SLOPPY_SPEEDLINES")
    );

    let unguarded_pill = r#"
local btn = Instance.new("TextButton")
btn.AutomaticSize = Enum.AutomaticSize.X
local pad = Instance.new("UIPadding")
pad.Parent = btn
return btn
"#;
    assert!(
        analyze_script("StarterPlayer.StarterPlayerScripts.ClippedPill", unguarded_pill)
            .has_code("E_AUTOSIZE_TEXT_PADDING")
    );

    let measured_pill = r#"
local TextService = game:GetService("TextService")
local bounds = TextService:GetTextBoundsAsync(params)
local btn = Instance.new("TextButton")
btn.AutomaticSize = Enum.AutomaticSize.X
local pad = Instance.new("UIPadding")
pad.Parent = btn
return btn, bounds
"#;
    assert!(
        !analyze_script("StarterPlayer.StarterPlayerScripts.MeasuredPill", measured_pill)
            .has_code("E_AUTOSIZE_TEXT_PADDING")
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
fn forge_cli_enforces_real_ip_references_and_no_baked_ui_in_code() {
    let src = read("scripts/anime_art_forge.py");
    for marker in [
        "REAL_IP_ANCHORS",
        "validate_real_ip",
        "REFERENCE_FIDELITY_CLAUSE",
        "validate_generated_prompt",
        "zero baked text",
        "12 frames total at 24 FPS",
        "Camera-angle diversity",
        "never reuse the default framing",
        "follow the target project's naming decisions",
    ] {
        assert!(src.contains(marker), "anime_art_forge.py lost {marker:?}");
    }
    let test_src = read("scripts/test_anime_art_forge.py");
    for marker in [
        "test_real_ip_names_are_allowed_by_default",
        "test_generic_fantasy_names_are_allowed",
        "test_prompts_keep_real_likeness_and_neutral_camera",
        "test_chained_sheet_reference_carryover_and_frame_ranges",
    ] {
        assert!(
            test_src.contains(marker),
            "forge contract tests lost {marker:?}"
        );
    }
}

/// Fail-closed proof that a freshly generated OpenRO project — not just a
/// shipped skill doc or a kit template — carries every UI/animation lesson
/// into its Luau and JSON. Before the lesson skills were registered, this
/// generated project had one ScreenGui, no kits, and asset_count 0.
#[test]
fn generated_lesson_sample_project_carries_ui_and_animation_lessons() {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join("openro-v241-test")
        .join(format!("sample-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    let summary = openro_rs::lesson_sample::build(&dir)
        .unwrap_or_else(|e| panic!("lesson sample generation failed: {e}"));

    let read_gen = |rel: &str| -> String {
        std::fs::read_to_string(dir.join(rel))
            .unwrap_or_else(|e| panic!("{rel}: {e}"))
    };
    let hud = read_gen("src/client/LessonHud.client.luau");

    // Dual ScreenGui split; no persistent CanvasGroup anywhere in the HUD;
    // no weak-key theme cache; explicit AutomaticSize.X floor guard.
    assert_eq!(
        hud.matches("Instance.new(\"ScreenGui\")").count(),
        2,
        "generated HUD must have a dual ScreenGui split: {hud}"
    );
    assert!(
        hud.contains("ApexHudSplit") && hud.contains("ApexCutInOverlaySplit"),
        "generated HUD must name both split layers"
    );
    assert!(
        !hud.contains("Instance.new(\"CanvasGroup\")"),
        "generated HUD must own no persistent CanvasGroup"
    );
    assert!(
        !hud.contains("__mode"),
        "generated HUD must not use a weak-key instance cache"
    );
    let hud_audit = analyze_script("StarterPlayer.StarterPlayerScripts.LessonHud", &hud);
    assert!(
        !hud_audit.has_code("E_PERSISTENT_CANVASGROUP"),
        "detector must stay clean on generated HUD: {:?}",
        hud_audit.errors()
    );
    assert!(
        !hud_audit.has_code("E_WEAK_KEY_INSTANCE_CACHE"),
        "detector must stay clean on generated theme table: {:?}",
        hud_audit.errors()
    );
    assert!(
        hud.contains("AutomaticSize.X") && hud.contains("guardAutomaticSizeX"),
        "generated HUD must guard AutomaticSize.X against clipping"
    );

    // 3-slot, 24 FPS, 12-frame stand attack + cinematic with FX modes.
    for marker in [
        "3-slot",
        "STAND_SLOTS = 3",
        "24 FPS",
        "FPS = 24",
        "FRAMES_PER_SEQUENCE = 12",
        "FULL",
        "FAST",
        "OFF",
        "StandAttackPlayerKit",
        "CinematicCutInKit",
    ] {
        assert!(
            hud.contains(marker),
            "generated HUD lost animation marker {marker:?}"
        );
    }

    // The canonical kits are actually emitted into the project, and the
    // generated HUD requires each of them.
    for kit in [
        "AnimeUiKit",
        "StandAttackPlayerKit",
        "CinematicCutInKit",
        "SkillTreeKit",
        "SanctumBackdropKit",
    ] {
        let src = read_gen(&format!("src/shared/{kit}.luau"));
        assert!(
            hud.contains(&format!("require(Shared.{kit})")),
            "generated HUD does not require {kit}"
        );
        assert!(src.contains("--!strict"), "{kit} is not strict Luau");
    }

    // Non-zero asset bindings in both the module and the manifest.
    let asset_ids = read_gen("src/shared/AssetIds.luau");
    let bindings = asset_ids.matches("key = \"lesson/card-").count();
    assert!(
        bindings > 0,
        "generated AssetIds has zero non-zero asset bindings"
    );
    let manifest: serde_json::Value =
        serde_json::from_str(&read_gen("asset-manifest.json")).expect("asset manifest JSON");
    let asset_count = manifest["asset_count"].as_u64().unwrap_or(0);
    assert!(asset_count > 0, "generated asset-manifest.json has asset_count 0");
    assert_eq!(asset_count as usize, bindings, "manifest and module disagree");
    for entry in manifest["assets"].as_array().unwrap() {
        let file = entry["filename"].as_str().unwrap();
        let bytes = std::fs::read(dir.join("assets").join(file))
            .unwrap_or_else(|e| panic!("shipped asset {file}: {e}"));
        assert!(bytes.starts_with(&[0x89, b'P', b'N', b'G']), "{file} is not a real PNG");
    }

    let markers: serde_json::Value =
        serde_json::from_str(&read_gen("lesson-markers.json")).expect("lesson markers JSON");
    assert_eq!(markers["dual_screengui_count"], 2);
    assert_eq!(markers["persistent_canvas_group"], false);
    assert_eq!(markers["weak_key_theme_cache"], false);
    assert_eq!(markers["automatic_size_x_guard"], true);
    assert_eq!(markers["stand_slots"], 3);
    assert_eq!(markers["fps"], 24);
    assert_eq!(markers["frames_per_sequence"], 12);
    assert_eq!(markers["idea_playtest_passed"], true);
    assert_eq!(markers["audit_error_count"], 0, "generated sample has Luau audit errors");
    assert_eq!(markers["audit_warning_count"], 0, "generated sample has Luau audit warnings");
    assert_eq!(summary["asset_count"], asset_count);
}

#[test]
fn session_audio_and_systems_defaults_stay_encoded() {
    let constitution = read("docs/ROBLOX-CRAFT-CONSTITUTION.md");
    for marker in [
        "Base-Speed Economy & Deep Progression Defaults",
        "Anti-AFK",
        "Unit-Signature Relics",
        "Best vs Enemy",
        "Zero Barebones AI SFX Packs",
        "lo-fi jazz / jazz rap",
        "jazz house / jazz rap",
        "jazz-house",
        "energy_burst",
        "battle-cry",
        "bottom-centered title art",
    ] {
        assert!(
            constitution.contains(marker),
            "constitution missing lesson marker {marker:?}"
        );
    }

    let juice = read("skills/openro-quality/game-feel-juice/SKILL.md");
    for marker in [
        "Real studio SFX & chill copyright-free YouTube jazz BGM",
        "lo-fi jazz / jazz rap",
        "jazz house / jazz rap",
        "Contextual SFX matching",
        "Ability & character attack SFX",
        "energy_burst",
        "random metallic clanks",
    ] {
        assert!(
            juice.contains(marker),
            "game-feel-juice missing marker {marker:?}"
        );
    }

    let sim = read("skills/openro-quality/trending-simulator-systems/SKILL.md");
    for marker in [
        "Base-Speed Economy Calibration",
        "AFK Anti-Kick",
        "Tickets",
        "Unit-Signature Relics",
        "Best vs Enemy",
    ] {
        assert!(
            sim.contains(marker),
            "trending-simulator-systems missing marker {marker:?}"
        );
    }

    let forge = read("skills/openro-quality/anime-art-forge/SKILL.md");
    for marker in [
        "Zero Pinterest Roblox Slop",
        "unique fan-art",
        "Unit-Signature Relics",
    ] {
        assert!(
            forge.contains(marker),
            "anime-art-forge missing marker {marker:?}"
        );
    }

    let ads = read("skills/openro-quality/ads-optimizer/SKILL.md");
    for marker in [
        "Gameplay trailer and icon defaults",
        "centred at the bottom",
        "human-made music",
        "Videos page",
        "20 or more unique frames",
    ] {
        assert!(
            ads.contains(marker),
            "ads-optimizer missing marker {marker:?}"
        );
    }
}
