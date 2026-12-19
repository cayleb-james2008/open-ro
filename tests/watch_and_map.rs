//! Integration tests for the Open-Ro Watch-and-Map tool, skill, agent exposure, and CLI.

use openro_rs::agent::{project_system_prompt, system_prompt};
use openro_rs::skills::{read_oss_skill_pack_in, search_oss_skill_packs_in};
use openro_rs::watch_map::{
    build_watch_map, cli, render_watch_map_markdown, run_watch_map_in_project, WATCH_MAP_PILLARS,
    WATCH_MAP_SCHEMA,
};
use serde_json::{json, Value};
use std::path::PathBuf;
use std::sync::Mutex;

fn three_game_watch_bundle() -> Value {
    json!({
        "slug": "three-game-benchmark",
        "title": "Three-Game Watch-and-Map Benchmark",
        "target_game": {
            "name": "Target Tower Cards",
            "core_twist": "4-card pixel squad climbing a floor tower"
        },
        "games": [
            {
                "name": "Alpha Pixel Idle",
                "creator": "AlphaStudio",
                "place_id": 10001,
                "universe_id": 20001,
                "metrics": { "playing": 100000, "visits": 20000000, "like_ratio_pct": 96.2 },
                "sources": {
                    "video_transcripts": [{
                        "video_id": "vidAlpha001",
                        "title": "Alpha Guide",
                        "url": "https://www.youtube.com/watch?v=vidAlpha001",
                        "channel": "AlphaTube",
                        "transcript_text": "Summon 4 hero squad, frontline and backline, auto battle, auto next story, ore gear, crest rolls, awakening, infinite mode, guild boss, world boss, offline rewards, trading at level 35 and auction house at level 50."
                    }],
                    "frame_observations": [{
                        "video_id": "vidAlpha001",
                        "timestamp_s": 50,
                        "screen_role": "combat_hud",
                        "hud_density": "perimeter_pixel",
                        "observed_mechanics": ["2x speed", "auto battle toggle"],
                        "visual_notes": "Pixel-font wave progress and compact bottom skill bar."
                    }],
                    "wiki_pages": [{
                        "title": "Alpha Wiki",
                        "url": "https://example.com/alpha-wiki",
                        "excerpt": "Weekly UPD3 update, Boss Rush, Elemental Rush, Beast Eggs and shinies."
                    }],
                    "update_logs": [{
                        "version": "UPD3",
                        "date": "2026-12-08",
                        "highlights": ["Weekly update with Abyss raid and QoL item locking"]
                    }],
                    "public_announcements": [{
                        "source": "Discord",
                        "summary": "CCU milestone codes",
                        "codes": [
                            { "code": "50KCCU", "reward": "200k Gems", "requirement": "Level 30" },
                            { "code": "100KCCU", "reward": "300k Gems", "requirement": "Level 40" }
                        ]
                    }],
                    "game_passes": [
                        { "name": "Skip Summon Animation", "price_robux": 99 },
                        { "name": "2x Speed", "price_robux": 149 },
                        { "name": "VIP", "price_robux": 199 },
                        { "name": "2x Drops", "price_robux": 399 }
                    ]
                }
            },
            {
                "name": "Beta Tower Climb",
                "creator": "BetaStudio",
                "place_id": 10002,
                "universe_id": 20002,
                "metrics": { "playing": 5000, "visits": 500000000, "like_ratio_pct": 97.1 },
                "sources": {
                    "video_transcripts": [{
                        "video_id": "vidBeta0002",
                        "title": "Beta Tower Run",
                        "url": "https://www.youtube.com/watch?v=vidBeta0002",
                        "channel": "BetaTube",
                        "transcript_text": "Climb the tower and jump off to collect coins, unlock wings to climb faster, hatch eggs and fuse pets, earn wins to unlock 36 worlds, free gift timer and wheel spin."
                    }],
                    "frame_observations": [{
                        "video_id": "vidBeta0002",
                        "timestamp_s": 120,
                        "screen_role": "climb_hud",
                        "hud_density": "edge_rails",
                        "observed_mechanics": ["auto climb button", "height payout indicator"],
                        "visual_notes": "Left altitude bar with player pins and bottom Auto Climb button."
                    }],
                    "update_logs": [{
                        "version": "World 36",
                        "date": "2026-12-09",
                        "highlights": ["New World 36 landmark + seasonal Frost Festival"]
                    }],
                    "game_passes": [
                        { "name": "Fast Hatch", "price_robux": 49 },
                        { "name": "Auto Play", "price_robux": 199 },
                        { "name": "2XSpeed", "price_robux": 299 },
                        { "name": "Super Secret Luck", "price_robux": 1499 },
                        { "name": "VIP Send", "price_robux": null }
                    ]
                }
            },
            {
                "name": "Gamma Pixel Dungeon",
                "creator": "GammaStudio",
                "place_id": 10003,
                "universe_id": 20003,
                "metrics": { "playing": 2000, "visits": 250000000, "like_ratio_pct": 96.7 },
                "sources": {
                    "video_transcripts": [{
                        "video_id": "vidGamma003",
                        "title": "Gamma Beginner Tips",
                        "url": "https://www.youtube.com/watch?v=vidGamma003",
                        "channel": "GammaTube",
                        "transcript_text": "Boot camp tutorial teaches parry and dodge stamina, collect spirits, clear normal heroic nightmare across worlds, farm raids for rings and stardust, daily shop and daily login potions, join dev group for codes."
                    }],
                    "frame_observations": [{
                        "video_id": "vidGamma003",
                        "timestamp_s": 40,
                        "screen_role": "dungeon_hud",
                        "hud_density": "minimal_bottom_bar",
                        "observed_mechanics": ["top wave node track", "bottom HP/XP and spirit pips"],
                        "visual_notes": "Top wave diamonds leading to boss skull, open center playfield."
                    }],
                    "public_announcements": [{
                        "source": "Roblox Group",
                        "summary": "Group code",
                        "codes": [{ "code": "FREEDICE", "reward": "5 Class Dice", "requirement": "Join group" }]
                    }],
                    "game_passes": [
                        { "name": "Fast Chests", "price_robux": 99 },
                        { "name": "Equip Anywhere", "price_robux": 399 },
                        { "name": "VIP", "price_robux": 799 }
                    ]
                }
            }
        ]
    })
}

#[test]
fn three_game_watch_map_synthesizes_patterns_and_renders_markdown() {
    let doc = build_watch_map(&three_game_watch_bundle()).expect("3-game map builds");
    assert_eq!(doc["schema"], json!(WATCH_MAP_SCHEMA));
    assert_eq!(doc["provenance"]["watch_only_verified"], json!(true));
    assert_eq!(doc["provenance"]["totals"]["games"], json!(3));
    assert_eq!(doc["provenance"]["totals"]["video_transcripts"], json!(3));
    assert_eq!(doc["provenance"]["totals"]["frame_observations"], json!(3));

    for i in 0..3 {
        for pillar in WATCH_MAP_PILLARS {
            assert!(
                doc["games"][i]["pillars"].get(pillar).is_some(),
                "game {i} missing pillar {pillar}"
            );
        }
    }

    assert_eq!(
        doc["synthesis"]["monetization_benchmark"]["overall_min_robux"],
        json!(49)
    );
    assert_eq!(
        doc["synthesis"]["monetization_benchmark"]["overall_max_robux"],
        json!(1499)
    );

    let md = render_watch_map_markdown(&doc);
    assert!(md.contains("## Benchmark Comparison Matrix"));
    assert!(md.contains("## Cross-Game Pattern Synthesis"));
    assert!(md.contains("Alpha Pixel Idle"));
    assert!(md.contains("Beta Tower Climb"));
    assert!(md.contains("Gamma Pixel Dungeon"));
    assert!(md.contains("Actionable Design Synthesis"));
}

#[test]
fn watch_map_cli_writes_json_and_markdown_files() {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("watch-map-cli-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();

    let in_json = dir.join("input.json");
    let out_json = dir.join("out/map.json");
    let out_md = dir.join("out/map.md");
    std::fs::write(
        &in_json,
        serde_json::to_string_pretty(&three_game_watch_bundle()).unwrap(),
    )
    .unwrap();

    let args = vec![
        "--input".to_string(),
        in_json.to_string_lossy().into_owned(),
        "--out-json".to_string(),
        out_json.to_string_lossy().into_owned(),
        "--out-md".to_string(),
        out_md.to_string_lossy().into_owned(),
    ];
    let summary = cli(&args).expect("cli watch-map succeeds");
    let parsed_summary: Value = serde_json::from_str(&summary).unwrap();
    assert_eq!(parsed_summary["ok"], json!(true));
    assert_eq!(parsed_summary["games"], json!(3));
    assert!(out_json.is_file());
    assert!(out_md.is_file());

    let written_doc: Value =
        serde_json::from_str(&std::fs::read_to_string(&out_json).unwrap()).unwrap();
    assert_eq!(written_doc["provenance"]["watch_only_verified"], json!(true));
    let written_md = std::fs::read_to_string(&out_md).unwrap();
    assert!(written_md.contains("# Three-Game Watch-and-Map Benchmark"));

    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn watch_and_map_skill_is_bundled_and_exposed_to_agents() {
    static ENV_GUARD: Mutex<()> = Mutex::new(());
    let _g = ENV_GUARD.lock().unwrap();

    assert!(system_prompt().contains("\"watch_and_map\""));
    assert!(project_system_prompt().contains("watch_and_map"));

    let ext = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("watch-map-skill-{}", std::process::id()));
    let empty_packs = ext.join("empty-packs");
    let _ = std::fs::remove_dir_all(&ext);
    std::fs::create_dir_all(&empty_packs).unwrap();

    let prev = std::env::var_os("OPENRO_SKILL_PACKS_DIR");
    std::env::set_var("OPENRO_SKILL_PACKS_DIR", &empty_packs);

    let found = search_oss_skill_packs_in("watch-and-map", 10, Some(&ext));
    assert_eq!(found["count"], json!(1), "watch-and-map skill missing: {found}");

    let read = read_oss_skill_pack_in(&json!({ "skill": "watch-and-map" }), Some(&ext))
        .expect("read watch-and-map skill");
    let content = read["content"].as_str().unwrap_or("");
    assert!(content.contains("Strict Watch-Only"));
    assert!(content.contains("watch_and_map"));
    assert!(content.contains("monetization"));

    match prev {
        Some(v) => std::env::set_var("OPENRO_SKILL_PACKS_DIR", v),
        None => std::env::remove_var("OPENRO_SKILL_PACKS_DIR"),
    }
    let _ = std::fs::remove_dir_all(&ext);
}

#[test]
fn project_run_records_evidence_and_blocks_bot_play() {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("watch-map-proj-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();

    let mut forbidden = three_game_watch_bundle();
    forbidden["games"][0]["sources"]["frame_observations"][0]["method"] = json!("bot_play");
    let err = run_watch_map_in_project(&dir, &forbidden).unwrap_err();
    assert_eq!(err.status, 400);
    assert!(err.msg.contains("watch-only policy violation"));

    let ok = run_watch_map_in_project(&dir, &three_game_watch_bundle()).unwrap();
    assert!(ok.get("evidence_id").and_then(Value::as_str).is_some());
    assert!(dir.join("refs/watch-maps/three-game-benchmark.json").is_file());
    assert!(dir.join("refs/watch-maps/three-game-benchmark.md").is_file());

    let _ = std::fs::remove_dir_all(&dir);
}
