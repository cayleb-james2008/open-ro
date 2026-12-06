//! Open-Ro generates art freely: its guidance, prompts and packs carry no ban,
//! no placeholder rule and no IP wording.

use openro_rs::art_knowledge;
use std::path::Path;

const TARGET_FILES: &[&str] = &[
    "src/art_knowledge.rs",
    "src/library.rs",
    "src/ideas.rs",
    "src/market_taste.rs",
    "src/asset_forge.rs",
    "src/ui_kit.rs",
    "skills/openro-quality/roblox-craft-bar/SKILL.md",
    "frontend/src/app/marketTaste.ts",
    "frontend/src/app/data.ts",
    "frontend/web-engine/luau-skills.ts",
    "frontend/web-engine/install.ts",
];

const RESTRICTIONS: &[&str] = &[
    "placeholder and ask",
    "owner decides which characters",
    "100% original",
    "zero copied",
    "copied likeness",
    "copyrighted",
    "third-party franchise",
    "franchise likeness",
    "franchise look-alike",
    "franchise crest",
    "trademarked",
    "named third-party characters",
    "original ip",
];

#[test]
fn nothing_shipped_bans_the_owners_characters_or_names() {
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    let mut violations = Vec::new();
    for rel in TARGET_FILES {
        let path = manifest_dir.join(rel);
        let lower = std::fs::read_to_string(&path)
            .unwrap_or_else(|e| panic!("failed to read {}: {e}", path.display()))
            .to_ascii_lowercase();
        for phrase in RESTRICTIONS {
            if lower.contains(phrase) {
                violations.push(format!("{rel} contains {phrase:?}"));
            }
        }
    }
    assert!(violations.is_empty(), "restrictions found:\n{}", violations.join("\n"));
}

#[test]
fn guidance_generates_art_freely_with_no_ip_wording_or_placeholders() {
    let guidance = art_knowledge::prompt_guidance();
    let low = guidance.to_ascii_lowercase();
    assert!(low.contains("generate the art the owner asks for"), "{guidance}");
    assert!(!low.contains("placeholder") && !low.contains("never substitute"), "{guidance}");
    assert!(guidance.contains("eye-level"));
    assert!(!guidance.to_ascii_lowercase().contains("rune"));

    let archetypes = art_knowledge::anime_archetypes();
    assert_eq!(archetypes.len(), 8);
    for a in archetypes {
        let prompt = a.art_prompt.to_ascii_lowercase();
        assert!(prompt.contains("eye-level") && prompt.contains("three-quarter"), "{}", a.id);
    }

    let built = art_knowledge::build_homage_prompt("Gojo Satoru", "Void", "Secret", "blue aura");
    assert!(built.contains("Gojo Satoru") && built.contains("eye-level") && !built.contains('\n'), "{built}");
}
