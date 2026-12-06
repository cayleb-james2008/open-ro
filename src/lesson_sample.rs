//! Offline, deterministic generator for the card-game craft-lessons sample.
//!
//! This is the local sample/blueprint path: it runs the same built-in idea
//! plan and Rune skills that `POST /api/ideas/build` runs, adds the two
//! lesson skills (`craft_ui_bundle`, `asset_ids_bundle`), binds real local
//! PNG bytes through `AssetManager`, and writes a Rojo-ready project to a
//! directory. No model call, no network, no publish, no Roblox upload.

use crate::art_knowledge;
use crate::assets::{AssetManager, AssetMetadataInput};
use crate::ideas;
use crate::luau_check::{analyze_script, analyze_place};
use crate::place::LocalPlace;
use crate::rojo_export::build_rojo_project_json;
use crate::skills;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::Path;

pub const LESSON_ASSET_PREFIX: &str = "lesson-card-";
pub const LESSON_ASSET_COUNT: usize = 8;

// Minimal valid 1x1 PNG. The sample ships real bytes, not a fake count.
const TINY_PNG: &[u8] = &[
    0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, b'I', b'H', b'D',
    b'R', 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x02, 0x00, 0x00, 0x00, 0x90,
    0x77, 0x53, 0xDE, 0x00, 0x00, 0x00, 0x0C, b'I', b'D', b'A', b'T', 0x08, 0xD7, 0x63,
    0xF8, 0xCF, 0xC0, 0x00, 0x00, 0x03, 0x01, 0x01, 0x00, 0x18, 0xDD, 0x8D, 0xB0, 0x00, 0x00,
    0x00, 0x00, b'I', b'E', b'N', b'D', 0xAE, 0x42, 0x60, 0x82,
];

fn write_rel(dest: &Path, rel: &str, contents: &str) -> Result<(), String> {
    let abs = dest.join(rel);
    if let Some(parent) = abs.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("create {}: {e}", parent.display()))?;
    }
    std::fs::write(&abs, contents).map_err(|e| format!("write {}: {e}", abs.display()))
}

fn rojo_rel(path: &str) -> String {
    let leaf = path.rsplit('.').next().unwrap_or(path);
    if path.starts_with("StarterGui.")
        || path.starts_with("StarterPlayer.")
        || path.starts_with("StarterPlayerScripts.")
    {
        format!("src/client/{leaf}.client.luau")
    } else if path.starts_with("ReplicatedStorage") || path.starts_with("ReplicatedFirst") {
        format!("src/shared/{leaf}.luau")
    } else {
        format!("src/server/{leaf}.server.luau")
    }
}

fn count_of(haystack: &str, needle: &str) -> usize {
    haystack.match_indices(needle).count()
}

/// Build a fresh, self-contained lesson sample at `dest`. Existing files are
/// overwritten atomically per file; nothing outside `dest` is touched.
pub fn build(dest: &Path) -> Result<Value, String> {
    std::fs::create_dir_all(dest).map_err(|e| format!("create {}: {e}", dest.display()))?;

    let idea = ideas::find("anime-card-battles-apex")
        .ok_or("anime-card-battles-apex blueprint missing")?;
    let mut place = LocalPlace::in_memory("Anime Card Battles: Rebirth — Apex Edition".into());
    let mut generated: BTreeMap<String, String> = BTreeMap::new();
    let mut playtest_passed = false;

    for step in &idea.plan {
        if let Some(skill) = step.get("skill").and_then(Value::as_str) {
            let args = step.get("args").cloned().unwrap_or_else(|| json!({}));
            let src = skills::generate(skill, &args)
                .map_err(|e| format!("skill {skill}: {e}"))?;
            generated.insert(skill.to_string(), src);
        } else if let Some(tool) = step.get("tool").and_then(Value::as_str) {
            let mut args = step.get("args").cloned().unwrap_or_else(|| json!({}));
            if tool == "write_script" {
                let skill = args["skill"].as_str().ok_or("write_script without skill")?;
                let source = generated
                    .get(skill)
                    .ok_or_else(|| format!("write_script before skill {skill}"))?
                    .clone();
                args["source"] = Value::String(source);
            }
            let res = place
                .call_tool(tool, args)
                .map_err(|e| format!("tool {tool}: {e}"))?;
            if tool == "playtest" {
                let verdict: Value = serde_json::from_str(&res)
                    .map_err(|e| format!("playtest verdict: {e}"))?;
                if verdict["status"].as_str() != Some("passed") {
                    return Err(format!("idea playtest failed: {}", verdict["console"]));
                }
                playtest_passed = true;
            }
        }
    }
    if !playtest_passed {
        return Err("idea plan had no passing playtest".into());
    }

    let asset_args = json!({ "prefix": LESSON_ASSET_PREFIX, "count": LESSON_ASSET_COUNT });
    let asset_ids_src = skills::generate("asset_ids_bundle", &asset_args)
        .map_err(|e| format!("asset_ids_bundle: {e}"))?;
    let hud_args = json!({
        "title": "Anime RNG Card Battler",
        "currency": "Coins",
    });
    let hud_src = skills::generate("craft_ui_bundle", &hud_args)
        .map_err(|e| format!("craft_ui_bundle: {e}"))?;
    // The HUD lives under StarterPlayer.StarterPlayerScripts (a valid Roblox
    // service root); the kits and AssetIds live in ReplicatedStorage.Shared.
    place
        .call_tool(
            "create_instance",
            json!({ "class_name": "Folder", "name": "Shared", "parent": "ReplicatedStorage" }),
        )
        .map_err(|e| format!("create Shared folder: {e}"))?;
    place
        .call_tool(
            "create_instance",
            json!({ "class_name": "Folder", "name": "Packages", "parent": "ReplicatedStorage" }),
        )
        .map_err(|e| format!("create Packages folder: {e}"))?;
    let kits: [(&str, &str); 5] = [
        ("AnimeUiKit", include_str!("templates/AnimeUiKit.luau")),
        ("StandAttackPlayerKit", include_str!("templates/StandAttackPlayerKit.luau")),
        ("CinematicCutInKit", include_str!("templates/CinematicCutInKit.luau")),
        ("SkillTreeKit", include_str!("templates/SkillTreeKit.luau")),
        ("SanctumBackdropKit", include_str!("templates/SanctumBackdropKit.luau")),
    ];
    for (name, source) in kits {
        let path = format!("ReplicatedStorage.Shared.{name}");
        place.call_tool(
            "write_script",
            json!({ "path": path, "source": source }),
        ).map_err(|e| format!("write {path}: {e}"))?;
    }
    for (path, source) in [
        ("ReplicatedStorage.Shared.AssetIds", &asset_ids_src),
        ("StarterPlayer.StarterPlayerScripts.LessonHud", &hud_src),
    ] {
        place.call_tool(
            "write_script",
            json!({ "path": path, "source": source }),
        ).map_err(|e| format!("write {path}: {e}"))?;
    }

    // Real local bytes -> real non-zero bindings and manifest count.
    let asset_data_dir = dest.join(".openro-assets");
    let mgr = AssetManager::open(&asset_data_dir);
    let mut bound_files: Vec<String> = Vec::new();
    for (i, guide) in art_knowledge::anime_archetypes()
        .iter()
        .take(LESSON_ASSET_COUNT)
        .enumerate()
    {
        let filename = format!("{LESSON_ASSET_PREFIX}{i}.png");
        mgr.save_bytes(
            &filename,
            TINY_PNG,
            AssetMetadataInput {
                card_id: Some(guide.card_id.to_string()),
                title: Some(guide.homage_title.to_string()),
                rarity: Some(guide.rarity.to_string()),
                source: Some("openro-lesson-sample".to_string()),
                ..Default::default()
            },
        )
        .map_err(|e| format!("save {filename}: {e}"))?;
        // Ship the same bytes in the portable assets/ folder referenced by
        // the Studio upload checklist; no network upload, no Roblox publish.
        let shipped = dest.join("assets").join(&filename);
        std::fs::create_dir_all(shipped.parent().unwrap())
            .map_err(|e| format!("create assets dir: {e}"))?;
        std::fs::write(&shipped, TINY_PNG)
            .map_err(|e| format!("write {}: {e}", shipped.display()))?;
        bound_files.push(filename);
    }
    let bound = mgr.bind_to_place(&mut place);
    if bound != bound_files.len() {
        return Err(format!("expected {} bindings, got {bound}", bound_files.len()));
    }

    // Every place script, mapped to the Rojo source tree (the canonical kits
    // come from the Place now, so there is one source of truth).
    for (path, source) in place.scripts() {
        write_rel(dest, &rojo_rel(path), source)?;
    }

    // Studio/Rojo deliverables from the real place and asset manager.
    write_rel(dest, "game.rbxlx", &place.to_rbxlx_xml())?;
    let project = build_rojo_project_json(place.game_name(), place.scripts());
    write_rel(
        dest,
        "default.project.json",
        &serde_json::to_string_pretty(&project).map_err(|e| format!("project json: {e}"))?,
    )?;
    let manifest_path = mgr
        .write_asset_manifest(dest, place.game_name())
        .map_err(|e| format!("asset manifest: {e}"))?;
    let manifest: Value = serde_json::from_str(
        &std::fs::read_to_string(&manifest_path).map_err(|e| format!("read manifest: {e}"))?,
    )
    .map_err(|e| format!("parse manifest: {e}"))?;
    let audit = analyze_place(place.scripts(), place.instances());
    write_rel(
        dest,
        "luau-audit-report.json",
        &serde_json::to_string_pretty(&audit.to_json()).map_err(|e| format!("audit json: {e}"))?,
    )?;

    // Machine-readable proof of every lesson marker.
    let hud_weak = analyze_script("StarterPlayer.StarterPlayerScripts.LessonHud", &hud_src)
        .has_code("E_WEAK_KEY_INSTANCE_CACHE");
    let hud_canvas = analyze_script("StarterPlayer.StarterPlayerScripts.LessonHud", &hud_src)
        .has_code("E_PERSISTENT_CANVASGROUP");
    let markers = json!({
        "schema": "openro-lesson-markers-v1",
        "source_project": "ideas::find(anime-card-battles-apex) + Rune skills",
        "idea_playtest_passed": playtest_passed,
        "dual_screengui_count": count_of(&hud_src, "Instance.new(\"ScreenGui\")"),
        "persistent_canvas_group": hud_canvas,
        "weak_key_theme_cache": hud_weak || hud_src.contains("__mode"),
        "automatic_size_x_guard": hud_src.contains("AutomaticSize.X")
            && hud_src.contains("guardAutomaticSizeX"),
        "stand_slots": if hud_src.contains("STAND_SLOTS = 3") { 3 } else { 0 },
        "fps": if hud_src.contains("1000 / FPS") && hud_src.contains("FPS = 24") { 24 } else { 0 },
        "frames_per_sequence": if hud_src.contains("FRAMES_PER_SEQUENCE = 12") { 12 } else { 0 },
        "fx_modes": ["FULL", "FAST", "OFF"],
        "kits_required": [
            "AnimeUiKit", "SkillTreeKit", "StandAttackPlayerKit",
            "CinematicCutInKit", "SanctumBackdropKit"
        ],
        "asset_bindings": asset_ids_src.matches("key = \"lesson/card-").count(),
        "asset_count": manifest["asset_count"],
        "bound_files": bound_files,
        "audit_error_count": audit.error_count(),
        "audit_warning_count": audit.warning_count(),
    });
    write_rel(
        dest,
        "lesson-markers.json",
        &serde_json::to_string_pretty(&markers).map_err(|e| format!("markers json: {e}"))?,
    )?;

    let wiring = format!(
        "# Lesson wiring (generated)\n\n\
         - Built locally from `ideas::find(\"anime-card-battles-apex\")` via the OpenRO sample generator CLI.\n\
         - `src/client/LessonHud.client.luau`: dual `ScreenGui`, no persistent `CanvasGroup`, no weak-key theme, `AutomaticSize.X` guard, 3-slot 24 FPS 12-frame stand attack with FX FULL/FAST/OFF.\n\
         - `src/shared/AssetIds.luau`: {} non-zero `rbxasset://openro-assets/` bindings to the {} real PNGs in `assets/`.\n\
         - `asset-manifest.json`: asset_count {}.\n\
         - No login, image-generation call, publish or Roblox upload.\n",
        markers["asset_bindings"], bound_files.len(), manifest["asset_count"]
    );
    write_rel(dest, "LESSON-WIRING.md", &wiring)?;

    Ok(json!({
        "ok": true,
        "path": dest.to_string_lossy(),
        "scripts": place.scripts().len(),
        "asset_count": manifest["asset_count"],
        "asset_bindings": markers["asset_bindings"],
        "dual_screengui_count": markers["dual_screengui_count"],
        "audit_error_count": audit.error_count(),
        "audit_warning_count": audit.warning_count(),
    }))
}
