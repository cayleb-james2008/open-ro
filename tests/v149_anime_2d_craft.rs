//! Phase 3 integration tests verifying the backported Law 11 2D Anime Card, Skill Tree,
//! Sanctum Backdrop, 24 FPS Stop-Motion kits, forge drivers, and Rust craft detectors.

use openro_rs::luau_check::analyze_script;
use openro_rs::ui_kit::validate_imagegen_prompt_craft;
use std::path::PathBuf;
use std::process::Command;

fn repo_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

#[test]
fn vide_and_ui_craft_detectors_catch_bad_and_allow_good_luau() {
    let bad_derive = r#"
local Vide = require(ReplicatedStorage.Packages.Vide)
local derived = Vide.derive(function() return 1 end)
return derived
"#;
    let r1 = analyze_script("StarterPlayer.StarterPlayerScripts.BadDerive", bad_derive);
    assert!(r1.has_code("E_VIDE_TOPLEVEL_DERIVE"), "{:?}", r1.errors());

    let good_derive = r#"
local Vide = require(ReplicatedStorage.Packages.Vide)
local function mountUi()
    local d = Vide.derive(function() return 1 end)
    return d
end
return mountUi
"#;
    let g1 = analyze_script("StarterPlayer.StarterPlayerScripts.GoodDerive", good_derive);
    assert!(!g1.has_code("E_VIDE_TOPLEVEL_DERIVE"));

    let bad_show = r#"
local Vide = require(ReplicatedStorage.Packages.Vide)
return Vide.el("Frame", {}, {
    Vide.show(function() return activeTab() == "Roll" end, RollView),
    Vide.show(function() return activeTab() == "Cards" end, CardsView),
})
"#;
    let r2 = analyze_script("StarterPlayer.StarterPlayerScripts.BadShow", bad_show);
    assert!(r2.has_code("E_VIDE_MULTIBRANCH_SHOW"));

    let good_switch = r#"
local Vide = require(ReplicatedStorage.Packages.Vide)
return Vide.switch(activeTab)({
    Roll = RollView,
    Cards = CardsView,
})
"#;
    let g2 = analyze_script("StarterPlayer.StarterPlayerScripts.GoodSwitch", good_switch);
    assert!(!g2.has_code("E_VIDE_MULTIBRANCH_SHOW"));

    let bad_weak = r#"
local themeTargets = setmetatable({}, { __mode = "k" })
local function register(frame: GuiObject)
    themeTargets[frame] = true
end
return register
"#;
    let r3 = analyze_script("ReplicatedStorage.ThemeWeak", bad_weak);
    assert!(r3.has_code("E_WEAK_KEY_INSTANCE_CACHE"));

    let bad_cg = r#"
local cg = Instance.new("CanvasGroup")
cg.Name = "MainPanel"
return cg
"#;
    let r4 = analyze_script("ReplicatedStorage.PersistentCG", bad_cg);
    assert!(r4.has_code("E_PERSISTENT_CANVASGROUP"));

    let good_cg = r#"
local cg = Instance.new("CanvasGroup")
cg.Name = "CinematicCutInTransient"
task.delay(0.5, function() cg:Destroy() end)
return cg
"#;
    let g4 = analyze_script("ReplicatedStorage.TransientCG", good_cg);
    assert!(!g4.has_code("E_PERSISTENT_CANVASGROUP"));
}

#[test]
fn ungrounded_imagegen_prompt_detector_enforces_law_11() {
    let bad = validate_imagegen_prompt_craft(
        "Painterly gouache chiaroscuro warrior on street",
        &[],
        &["--character-art", "--keep-tab"],
    );
    assert!(bad.len() >= 3, "expected multiple Law 11 violations: {bad:?}");
    assert!(bad.iter().all(|(c, _)| *c == "E_UNGROUNDED_IMAGEGEN_PROMPT"));

    let good = validate_imagegen_prompt_craft(
        "Copy the exact brushwork, lighting, and palette from ref 1. Over-the-shoulder angle, strictly 2 arms and 2 hands.",
        &["refs/card_ref.jpg"],
        &["--character-art", "--submit-method", "button"],
    );
    assert!(good.is_empty(), "expected clean validation, got {good:?}");
}

#[test]
fn law_11_templates_constitution_and_python_drivers_present_and_valid() {
    let root = repo_root();
    for rel in [
        "src/templates/AnimeUiKit.luau",
        "src/templates/SkillTreeKit.luau",
        "src/templates/SanctumBackdropKit.luau",
        "src/templates/StandAttackPlayerKit.luau",
        "src/templates/CinematicCutInKit.luau",
    ] {
        let content = std::fs::read_to_string(root.join(rel)).expect(rel);
        assert!(content.contains("--!strict"), "{rel} missing --!strict");
    }

    let constitution =
        std::fs::read_to_string(root.join("docs/ROBLOX-CRAFT-CONSTITUTION.md")).unwrap();
    assert!(constitution.contains("Law 11"));

    let skill_doc =
        std::fs::read_to_string(root.join("skills/openro-quality/polished-hud/SKILL.md")).unwrap();
    assert!(skill_doc.contains("Law 11"));

    for py in [
        "src/ui_sheet_driver.py",
        "src/vfx_flipbook_driver.py",
        "scripts/anime_art_forge.py",
    ] {
        let src = std::fs::read_to_string(root.join(py)).unwrap();
        assert!(!src.contains("\"--keep-tab\""), "{py} must never emit --keep-tab");
        let status = Command::new("python3")
            .args(["-m", "py_compile", py])
            .current_dir(&root)
            .status()
            .expect("py_compile");
        assert!(status.success(), "{py} failed py_compile");
    }

    // Verify anime-art-forge is built-in skill & default playbook exists
    let anime_skill =
        std::fs::read_to_string(root.join("skills/openro-quality/anime-art-forge/SKILL.md"))
            .unwrap();
    assert!(anime_skill.contains("anime-art-forge"));
    let pbs = openro_rs::game_playbooks::load_playbooks(&root);
    assert!(
        pbs.iter().any(|p| p.id == "anime_2d_card_stopmotion"),
        "expected default anime_2d_card_stopmotion playbook"
    );

    // Dry-run CLI contract checks on scripts/anime_art_forge.py
    let out = Command::new("python3")
        .args([
            "scripts/anime_art_forge.py",
            "--kind",
            "chained-12f-stand",
            "--ref-image",
            "/tmp/ref_a.jpg",
            "--ref-image",
            "/tmp/ref_s1.jpg",
            "--camera-angle",
            "dynamic side lunge",
            "--subject",
            "Crescent spirit blade slash with cyan arc",
            "--sheet-index",
            "2",
            "--out",
            "/tmp/out_s2.png",
            "--dry-run",
            "--json",
        ])
        .current_dir(&root)
        .output()
        .expect("anime_art_forge dry-run");
    assert!(out.status.success(), "dry-run failed: {}", String::from_utf8_lossy(&out.stderr));
    let parsed: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(parsed["ok"], true);
    assert_eq!(parsed["keep_tab"], false);

    // Reject generic buzzword + zero-ref prompts
    let bad = Command::new("python3")
        .args([
            "scripts/anime_art_forge.py",
            "--kind",
            "card",
            "--ref-image",
            "/tmp/ref_a.jpg",
            "--subject",
            "gouache portrait",
            "--out",
            "/tmp/bad.png",
            "--dry-run",
            "--json",
        ])
        .current_dir(&root)
        .output()
        .expect("anime_art_forge bad dry-run");
    assert!(!bad.status.success(), "expected buzzword rejection");
}

#[test]
fn anime_art_forge_resolver_contract_holds() {
    // scripts/anime_art_forge.py must resolve the chatgpt-imagegen executable
    // fail-closed instead of assuming a bare command name on PATH.
    let root = repo_root();
    let out = Command::new("python3")
        .args(["scripts/test_anime_art_forge.py"])
        .current_dir(&root)
        .output()
        .expect("run scripts/test_anime_art_forge.py");
    let stdout = String::from_utf8_lossy(&out.stdout);
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert!(
        out.status.success(),
        "anime-art-forge resolver contract failed:\n{stdout}\n{stderr}"
    );
    assert!(
        stdout.contains("contract tests passed"),
        "expected a pass summary: {stdout}"
    );
}
