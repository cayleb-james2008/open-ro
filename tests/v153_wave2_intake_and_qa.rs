use openro_rs::audio_library::search_sfx_packs;
use openro_rs::skills::read_oss_skill_pack_in;
use openro_rs::swarm_default::{
    apply_clarify_answers, build_clarifying_questions, classify_size, needs_clarifying_questions,
    plan_from_chat, plan_to_state, TaskSize,
};
use serde_json::json;
use std::path::PathBuf;

fn scratch(name: &str) -> PathBuf {
    let dir = openro_rs::config::scratch_root().join(format!(
        "openro-test-wave2-{name}-{}",
        std::process::id()
    ));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn barebones_game_prompts_trigger_full_studio_and_clarifying_questions() {
    let prompt = "Make a sky island katana arena game where players slash floating crystals and battle each other with dash combos";
    assert_eq!(classify_size(prompt), TaskSize::FullStudio);
    assert!(needs_clarifying_questions(prompt));
    // A prompt that names a reference game goes straight to the team, with no quiz.
    assert!(!needs_clarifying_questions("I want to build a game like Throw a Devil Fruit for Anime but with a rock crusher"));

    // Scoped code fix must NOT trigger FullStudio or clarifying questions.
    let fix = "fix a typo in src/client/Hud.luau";
    assert_eq!(classify_size(fix), TaskSize::SmallScopedFix);
    assert!(!needs_clarifying_questions(fix));
    let fix_plan = plan_from_chat("fix the spawn point");
    assert_eq!(fix_plan.briefs[0].owns, vec!["src/".to_string()]);

    let qs = build_clarifying_questions(prompt);
    assert_eq!(qs.len(), 4);
    assert!(qs.iter().all(|q| !q.options.is_empty()));

    let mut state = plan_to_state(plan_from_chat(prompt)).unwrap();
    state.awaiting_user = true;
    state.clarifying_questions = qs;
    let enriched = apply_clarify_answers(
        &mut state,
        &json!({ "theme_art": "sunlit_anime", "core_loop": "combo_extraction" }),
        Some("@director add shrine jump pads"),
    );
    assert!(!state.awaiting_user);
    assert!(enriched.contains("[Locked Game Spec]"));
    assert!(enriched.contains("Sunlit Anime Shrine"));
    assert!(enriched.contains("add shrine jump pads"));
    assert!(!enriched.contains("@director add shrine jump pads"));
    assert!(!needs_clarifying_questions(&enriched));
}

#[test]
fn builtin_world_craft_bar_skill_loads_from_any_project_dir() {
    let proj = scratch("skills");
    let res = read_oss_skill_pack_in(&json!({ "name": "world-craft-bar" }), Some(&proj))
        .expect("world-craft-bar skill readable");
    let content = res["content"].as_str().unwrap_or("");
    assert!(content.contains("Zero Lollipop Trees"));
    assert!(content.contains("MaxDistance <= 40"));

    // Wave 3: path variants `<slug>/SKILL.md` and `skills/openro-quality/<slug>/SKILL.md` also resolve.
    let res_rel = read_oss_skill_pack_in(&json!({ "path": "world-craft-bar/SKILL.md" }), Some(&proj))
        .expect("world-craft-bar/SKILL.md readable");
    assert!(res_rel["content"].as_str().unwrap_or("").contains("Zero Lollipop Trees"));
    let res_prefixed = read_oss_skill_pack_in(
        &json!({ "path": "skills/openro-quality/world-craft-bar/SKILL.md" }),
        Some(&proj),
    )
    .expect("skills/openro-quality/world-craft-bar/SKILL.md readable");
    assert!(res_prefixed["content"].as_str().unwrap_or("").contains("Zero Lollipop Trees"));
}

#[test]
fn evidence_record_accepts_claim_alias() {
    let proj = scratch("evidence-claim");
    let ev = openro_rs::study_check::record_evidence(
        &proj,
        &json!({
            "claim": "Atmosphere and Lighting.ClockTime verified in WorldBuilder.luau",
            "confidence": "observed",
            "source": "src/server/WorldBuilder.luau"
        }),
    )
    .expect("record_evidence accepts claim alias");
    assert_eq!(
        ev["evidence"]["summary"],
        json!("Atmosphere and Lighting.ClockTime verified in WorldBuilder.luau")
    );
}

#[test]
fn sfx_search_matches_combat_and_crystal_synonyms() {
    let data = scratch("sfx");
    let pack = data.join("library/cc0-sfx/kenney-combat");
    std::fs::create_dir_all(&pack).unwrap();
    std::fs::write(
        pack.join("index.json"),
        json!({
            "name": "Kenney Combat",
            "license": "CC0-1.0",
            "clips": [
                { "rel_path": "sword_swing.wav", "filename": "sword_swing.wav", "ext": "wav", "bytes": 1200 },
                { "rel_path": "glass_chime.wav", "filename": "glass_chime.wav", "ext": "wav", "bytes": 1100 }
            ]
        })
        .to_string(),
    )
    .unwrap();

    let slash_hits = search_sfx_packs(&data, "slash", None, 10);
    assert_eq!(slash_hits["total"], json!(1), "{slash_hits}");
    let crystal_hits = search_sfx_packs(&data, "crystal", None, 10);
    assert_eq!(crystal_hits["total"], json!(1), "{crystal_hits}");
}

#[test]
fn visual_self_critique_flags_lollipop_trees_uncapped_billboards_and_missing_uiscale() {
    use openro_rs::png_io::encode_rgba;
    use openro_rs::server::Shared;
    use openro_rs::teamwork::run_visual_self_critique;

    let proj = scratch("vc-proj");
    std::fs::create_dir_all(proj.join("src/server")).unwrap();
    std::fs::create_dir_all(proj.join("src/client")).unwrap();
    std::fs::create_dir_all(proj.join("build/reports")).unwrap();

    // Minimal valid RGBA PNGs so pure-Rust image inspection succeeds while static defects fire.
    let png = encode_rgba(32, 32, &vec![[120u8; 4]; 32 * 32]);
    std::fs::write(proj.join("build/reports/studio-device-desktop_1920x1080.png"), &png).unwrap();
    std::fs::write(proj.join("build/reports/studio-device-phone_844x390.png"), &png).unwrap();

    // Planted visual defects: lollipop tree, uncapped billboard, no Lighting, no UIScale.
    std::fs::write(
        proj.join("src/server/World.luau"),
        "local w = workspace\nlocal function spawnTree()\n local t = Instance.new('Part') t.Shape = Enum.PartType.Cylinder\n local c = Instance.new('Part') c.Shape = Enum.PartType.Ball\nend\nlocal b = Instance.new('BillboardGui') b.MaxDistance = 150\n",
    ).unwrap();
    std::fs::write(
        proj.join("src/client/Hud.luau"),
        "local gui = Instance.new('ScreenGui')\n",
    ).unwrap();

    let shared = Shared::new(None, "wave2-test".to_string());
    let bad = run_visual_self_critique(&shared, &proj, &json!({ "vision": false }))
        .expect("critique bad");
    assert_eq!(bad["passed"], json!(false), "{bad}");
    let defects = bad["static_defects"].as_array().unwrap();
    assert!(defects.len() >= 3, "{bad}");

    // Fix all static visual defects cleanly.
    std::fs::write(
        proj.join("src/server/World.luau"),
        "local Lighting = game:GetService('Lighting')\nLighting.ClockTime = 15.5\nInstance.new('Atmosphere', Lighting)\nlocal function spawnTree()\n local trunk = Instance.new('Part') trunk.Shape = Enum.PartType.Cylinder\n for i = 1, 6 do local cluster = Instance.new('Part') cluster.Parent = workspace end\nend\nlocal b = Instance.new('BillboardGui') b.MaxDistance = 40\n",
    ).unwrap();
    std::fs::write(
        proj.join("src/client/Hud.luau"),
        "local gui = Instance.new('ScreenGui') local sc = Instance.new('UIScale', gui)\n",
    ).unwrap();

    // Captures older than the latest src/ edit must be flagged stale.
    std::thread::sleep(std::time::Duration::from_millis(15));
    std::fs::write(
        proj.join("src/client/Hud.luau"),
        "local gui = Instance.new('ScreenGui') local sc = Instance.new('UIScale', gui)\n",
    ).unwrap();
    let stale_res = run_visual_self_critique(&shared, &proj, &json!({ "vision": false }))
        .expect("critique stale");
    assert_eq!(stale_res["stale"], json!(true), "{stale_res}");
    assert_eq!(stale_res["passed"], json!(false), "{stale_res}");

    // Re-capturing fresh PNGs after the final edit clears both static and stale defects.
    std::thread::sleep(std::time::Duration::from_millis(15));
    std::fs::write(proj.join("build/reports/studio-device-desktop_1920x1080.png"), &png).unwrap();
    std::fs::write(proj.join("build/reports/studio-device-phone_844x390.png"), &png).unwrap();

    let ok = run_visual_self_critique(&shared, &proj, &json!({ "vision": false }))
        .expect("critique good");
    assert_eq!(ok["stale"], json!(false), "{ok}");
    assert!(ok["static_defects"].as_array().unwrap().is_empty(), "{ok}");

    // Top-right HUD without disabling CoreGui PlayerList must be flagged statically.
    std::thread::sleep(std::time::Duration::from_millis(15));
    std::fs::write(
        proj.join("src/client/Hud.luau"),
        "local gui = Instance.new('ScreenGui')\nlocal sc = Instance.new('UIScale', gui)\nlocal topRight = Instance.new('Frame', gui)\ntopRight.AnchorPoint = Vector2.new(1, 0)\ntopRight.Position = UDim2.new(1, -24, 0, 64)\n",
    ).unwrap();
    std::thread::sleep(std::time::Duration::from_millis(15));
    std::fs::write(proj.join("build/reports/studio-device-desktop_1920x1080.png"), &png).unwrap();
    std::fs::write(proj.join("build/reports/studio-device-phone_844x390.png"), &png).unwrap();
    let tr_bad = run_visual_self_critique(&shared, &proj, &json!({ "vision": false }))
        .expect("critique top-right overlap");
    assert_eq!(tr_bad["passed"], json!(false), "{tr_bad}");
    assert!(
        tr_bad["static_defects"]
            .as_array()
            .unwrap()
            .iter()
            .any(|d| d.as_str().unwrap_or("").contains("PlayerList")),
        "{tr_bad}"
    );

    // Disabling CoreGui.PlayerList clears the static overlap defect.
    std::thread::sleep(std::time::Duration::from_millis(15));
    std::fs::write(
        proj.join("src/client/Hud.luau"),
        "local StarterGui = game:GetService('StarterGui')\nStarterGui:SetCoreGuiEnabled(Enum.CoreGuiType.PlayerList, false)\nlocal gui = Instance.new('ScreenGui')\nlocal sc = Instance.new('UIScale', gui)\nlocal topRight = Instance.new('Frame', gui)\ntopRight.AnchorPoint = Vector2.new(1, 0)\ntopRight.Position = UDim2.new(1, -24, 0, 64)\n",
    ).unwrap();
    std::thread::sleep(std::time::Duration::from_millis(15));
    std::fs::write(proj.join("build/reports/studio-device-desktop_1920x1080.png"), &png).unwrap();
    std::fs::write(proj.join("build/reports/studio-device-phone_844x390.png"), &png).unwrap();
    let tr_ok = run_visual_self_critique(&shared, &proj, &json!({ "vision": false }))
        .expect("critique top-right suppressed");
    assert!(tr_ok["static_defects"].as_array().unwrap().is_empty(), "{tr_ok}");
}
