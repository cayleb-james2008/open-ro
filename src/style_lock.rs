//! Style lock: every generated UI asset (icons, game passes, shop tiles, buttons, badges, panels)
//! must carry the game's style reference images, so nothing drifts off the look the icons set.
use serde_json::{json, Value};
use std::path::Path;

const LOCK: &str = ".openro/style_lock.json";
const STYLE_REF_DIR: &str = ".openro/visual_refs/style";
const UI_REF_DIR: &str = ".openro/visual_refs/ui";
const MAX_REFS: usize = 8;
pub const STYLE_INSTRUCTION: &str = "Study the attached reference images for the game's UI art style: outline weight, shading steps, colour saturation, glint placement and polish. Copy no objects, subjects, logos or layout from them; draw only the asset requested above.";

const UI_KINDS: [&str; 18] = [
    "icon", "ui", "ui_icon", "ui_sheet", "frame", "button", "badge", "panel", "gamepass", "game_pass",
    "game_pass_badge", "store_gamepass", "pass", "shop", "shop_tile", "tile", "chrome", "hud",
];

const PIXEL_SPRITE_KINDS: [&str; 6] = [
    "pixel_sprite", "sprite", "sprite_sheet", "pixel_character", "pixel_icon", "pixel_prop",
];

/// True for any asset that is part of the game's UI (by kind, or by living under art/ or assets/ UI & GamePass dirs).
pub fn is_ui_class(kind: &str, path: &str) -> bool {
    let k = kind.trim().to_ascii_lowercase();
    let p = path.replace('\\', "/");
    UI_KINDS.contains(&k.as_str())
        || p.starts_with("art/ui/")
        || p.starts_with("art/frames/")
        || p.starts_with("art/store/gamepasses/")
        || p.starts_with("assets/ui/")
        || p.starts_with("assets/frames/")
        || p.starts_with("assets/store/gamepasses/")
}

/// True for pixel-art sprite/sheet assets that require an approved master/style anchor.
pub fn is_pixel_sprite_class(kind: &str, path: &str) -> bool {
    let k = kind.trim().to_ascii_lowercase();
    let p = path.replace('\\', "/");
    PIXEL_SPRITE_KINDS.contains(&k.as_str())
        || p.starts_with("art/sprites/")
        || p.starts_with("assets/sprites/")
}

fn is_image(n: &str) -> bool {
    matches!(n.rsplit('.').next().map(str::to_ascii_lowercase).as_deref(), Some("png" | "jpg" | "jpeg" | "webp"))
}

/// The game's style references: the lock file, else the images saved in `.openro/visual_refs/ui/`.
pub fn refs(root: &Path) -> Vec<String> {
    let locked: Vec<String> = std::fs::read_to_string(root.join(LOCK))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v["references"].as_array().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()))
        .unwrap_or_default();
    let mut out: Vec<String> = locked.into_iter().filter(|r| root.join(r).is_file()).collect();
    if out.is_empty() {
        for dir in [STYLE_REF_DIR, UI_REF_DIR] {
            let mut names: Vec<String> = std::fs::read_dir(root.join(dir))
                .into_iter()
                .flatten()
                .flatten()
                .filter_map(|e| e.file_name().into_string().ok())
                .filter(|n| is_image(n))
                .collect();
            names.sort();
            out.extend(names.into_iter().map(|n| format!("{dir}/{n}")));
        }
        if out.is_empty() {
            // Agents often save the game's UI references with the rest of the art references.
            out = ["art/references", "art/refs"]
                .iter()
                .flat_map(|dir| {
                    std::fs::read_dir(root.join(dir))
                        .into_iter()
                        .flatten()
                        .flatten()
                        .filter_map(|e| e.file_name().into_string().ok())
                        .filter(|n| n.starts_with("ui") && is_image(n))
                        .map(move |n| format!("{dir}/{n}"))
                })
                .collect();
            out.sort();
        }
        out.truncate(4);
    }
    out
}

/// Put the style references on a generation request. Style refs go first, then the caller's own,
/// up to the provider cap. The first referenced UI generation becomes the lock. Fails when a UI
/// asset has no style reference at all.
pub fn attach(root: &Path, body: &mut Value) -> Result<(), String> {
    let kind = body["kind"].as_str().unwrap_or("").to_string();
    let out = body["out_path"].as_str().unwrap_or("").to_string();
    let ui_class = is_ui_class(&kind, &out);
    let pixel_sprite = is_pixel_sprite_class(&kind, &out);
    if !ui_class && !pixel_sprite {
        return Ok(());
    }
    let explicit: Vec<String> = ["reference_images", "ref_images", "references"]
        .iter()
        .filter_map(|k| body[*k].as_array())
        .flatten()
        .chain(["reference_image", "ref_image"].iter().filter_map(|k| body.get(*k)))
        .filter_map(|v| v.as_str().map(|s| s.trim().to_string()))
        .filter(|s| !s.is_empty())
        .collect();
    if pixel_sprite && !ui_class && !explicit.is_empty() {
        // Pixel-sprite workflows (e.g. `pixel_look.py` ask-cast/ask-pose/ask-redraw) rely on exact
        // positional reference indices ("FIRST image / SECOND image") and explicit pose/ruler copy
        // instructions. Preserve caller order, never pollute `.openro/style_lock.json`, and never
        // append the UI-only `STYLE_INSTRUCTION` ("Copy no objects, subjects, logos or layout").
        let mut ordered = Vec::new();
        for e in explicit {
            if !ordered.contains(&e) {
                ordered.push(e);
            }
        }
        ordered.truncate(MAX_REFS);
        body["reference_images"] = json!(ordered);
        for k in ["ref_images", "references", "reference_image", "ref_image"] {
            if let Some(o) = body.as_object_mut() {
                o.remove(k);
            }
        }
        return Ok(());
    }
    let mut all = refs(root);
    if all.is_empty() && !explicit.is_empty() {
        let first: Vec<&String> = explicit.iter().take(4).collect();
        if let Ok(()) = std::fs::create_dir_all(root.join(".openro")) {
            let _ = std::fs::write(root.join(LOCK), json!({"references": first}).to_string());
        }
    }
    for e in explicit {
        if !all.contains(&e) {
            all.push(e);
        }
    }
    if all.is_empty() {
        return Err(format!(
            "UI asset '{}' has no style reference. Save 2-4 images that show the game's look (its icons, or screenshots of the games it follows) in {UI_REF_DIR}/ or list them in {LOCK}, then generate again: every icon, game pass, shop tile, button and badge must carry them. If the game has none yet, make one first with art_generate {{\"out_path\":\"art/refs/ui_style.png\",\"prompt\":\"<this game's HUD and icon style>\"}} (that call needs no reference), then run this again. Do not use blender_studio_3d instead.",
            if out.is_empty() { &kind } else { &out }
        ));
    }
    all.truncate(MAX_REFS);
    body["reference_images"] = json!(all);
    for k in ["ref_images", "references", "reference_image", "ref_image"] {
        if let Some(o) = body.as_object_mut() {
            o.remove(k);
        }
    }
    let prompt = body["prompt"].as_str().unwrap_or("").to_string();
    if !prompt.contains("attached reference") {
        body["prompt"] = json!(format!("{prompt} {STYLE_INSTRUCTION}"));
    }
    Ok(())
}

/// Make the icons already made for this game part of the lock: the set anchor (first icon that
/// passed) plus the best others, kept after the outside references. Every later icon, retry,
/// game pass and UI asset then carries them. `anchors` are project-relative PNG paths.
pub fn set_anchors(root: &Path, anchors: &[String]) {
    let outside: Vec<String> = refs(root).into_iter().filter(|r| !r.starts_with("art/ui/")).collect();
    let mut all = outside;
    for a in anchors {
        if root.join(a).is_file() && !all.contains(a) {
            all.push(a.clone());
        }
    }
    all.truncate(MAX_REFS);
    if std::fs::create_dir_all(root.join(".openro")).is_ok() {
        let _ = std::fs::write(root.join(LOCK), json!({"references": all, "anchors": anchors}).to_string());
    }
}

/// Finish-gate defects: UI generations recorded without style references, or UI art with none to follow.
pub fn audit(root: &Path) -> Vec<String> {
    let mut bad = vec![];
    let mut stack: Vec<_> = ["art", "assets"]
        .into_iter()
        .map(|sub| root.join(sub))
        .filter(|p| p.is_dir())
        .collect();
    let mut has_ui_art = false;
    while let Some(d) = stack.pop() {
        for e in std::fs::read_dir(&d).into_iter().flatten().flatten() {
            let p = e.path();
            if p.is_dir() {
                stack.push(p);
                continue;
            }
            let rel = p.strip_prefix(root).unwrap_or(&p).to_string_lossy().replace('\\', "/");
            if is_ui_class("", &rel) && is_image(&rel) {
                has_ui_art = true;
            }
            if !rel.ends_with(".meta.json") {
                continue;
            }
            let Some(m) = std::fs::read_to_string(&p).ok().and_then(|s| serde_json::from_str::<Value>(&s).ok()) else { continue };
            let target = m["requested_path"].as_str().or(m["candidate_path"].as_str()).unwrap_or(&rel);
            let none = m["reference_images"].as_array().is_none_or(|a| a.is_empty());
            let k = m["kind"].as_str().unwrap_or("");
            if none && (is_ui_class(k, target) || is_pixel_sprite_class(k, target)) {
                bad.push(format!("{target} was generated without the style reference"));
            }
        }
    }
    if has_ui_art && refs(root).is_empty() {
        bad.push(format!("UI art exists but the game has no style reference ({UI_REF_DIR}/ or {LOCK})"));
    }
    bad.sort();
    bad
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn set_anchors_follow_outside_refs_and_replace_old_anchors() {
        let d = std::env::temp_dir().join(format!("sl-anchor-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join(".openro/visual_refs/ui")).unwrap();
        std::fs::create_dir_all(d.join("art/ui/obsidian")).unwrap();
        for f in [".openro/visual_refs/ui/r.png", "art/ui/obsidian/coin.png", "art/ui/obsidian/gem.png"] {
            std::fs::write(d.join(f), b"x").unwrap();
        }
        set_anchors(&d, &["art/ui/obsidian/coin.png".into(), "art/ui/obsidian/gem.png".into()]);
        assert_eq!(refs(&d), [".openro/visual_refs/ui/r.png", "art/ui/obsidian/coin.png", "art/ui/obsidian/gem.png"]);
        set_anchors(&d, &["art/ui/obsidian/gem.png".into()]);
        assert_eq!(refs(&d), [".openro/visual_refs/ui/r.png", "art/ui/obsidian/gem.png"]);
    }

    fn proj(tag: &str) -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("sl-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join(".openro/visual_refs/ui")).unwrap();
        d
    }
    #[test]
    fn instruction_does_not_read_as_character_art() {
        // The ChatGPT driver refused every referenced game pass over this word.
        assert!(!STYLE_INSTRUCTION.contains("character"));
    }
    #[test]
    fn ui_assets_always_get_the_style_refs() {
        let d = proj("a");
        std::fs::write(d.join(".openro/visual_refs/ui/a.png"), "x").unwrap();
        let mut b = json!({"kind": "gamepass", "prompt": "vip crown pass", "reference_images": ["art/other.png"]});
        attach(&d, &mut b).unwrap();
        assert_eq!(b["reference_images"], json!([".openro/visual_refs/ui/a.png", "art/other.png"]));
        assert!(b["prompt"].as_str().unwrap().contains("attached reference"));
        let mut card = json!({"kind": "card", "prompt": "hero"});
        attach(&d, &mut card).unwrap();
        assert!(card.get("reference_images").is_none(), "card art keeps its own references");
    }
    #[test]
    fn source_game_style_refs_come_before_ui_refs() {
        let d = proj("s");
        std::fs::create_dir_all(d.join(".openro/visual_refs/style")).unwrap();
        std::fs::write(d.join(".openro/visual_refs/ui/b.png"), "x").unwrap();
        std::fs::write(d.join(".openro/visual_refs/style/a.png"), "x").unwrap();
        assert_eq!(refs(&d), vec![".openro/visual_refs/style/a.png", ".openro/visual_refs/ui/b.png"]);
    }
    #[test]
    fn ui_refs_saved_with_the_art_references_count() {
        let d = proj("art-refs");
        std::fs::create_dir_all(d.join("art/references")).unwrap();
        std::fs::write(d.join("art/references/ui_ref.jpg"), "x").unwrap();
        std::fs::write(d.join("art/references/turnaround.png"), "x").unwrap();
        assert_eq!(refs(&d), vec!["art/references/ui_ref.jpg"]);
    }
    #[test]
    fn ui_asset_without_any_style_ref_fails() {
        let d = proj("b");
        let mut b = json!({"kind": "shop_tile", "prompt": "gem pack"});
        assert!(attach(&d, &mut b).unwrap_err().contains("no style reference"));
        let mut b = json!({"kind": "icon", "prompt": "x", "out_path": "art/ui/x.png", "reference_images": ["art/ui/seed.png"]});
        attach(&d, &mut b).unwrap();
        assert!(std::fs::read_to_string(d.join(LOCK)).unwrap().contains("art/ui/seed.png"), "first referenced asset becomes the lock");
    }
    #[test]
    fn audit_flags_ui_generations_without_refs() {
        let d = proj("c");
        std::fs::create_dir_all(d.join("art/ui")).unwrap();
        std::fs::write(d.join("art/ui/pass.meta.json"), json!({"kind": "gamepass", "requested_path": "art/ui/pass.png", "reference_images": []}).to_string()).unwrap();
        std::fs::write(d.join("art/ui/ok.meta.json"), json!({"kind": "icon", "requested_path": "art/ui/ok.png", "reference_images": ["a.png"]}).to_string()).unwrap();
        std::fs::write(d.join("art/ui/pass.png"), "x").unwrap();
        let a = audit(&d);
        assert_eq!(a.len(), 2);
        assert!(a[0].contains("art/ui/pass.png") || a[1].contains("art/ui/pass.png"));
    }
    #[test]
    fn store_gamepasses_and_assets_ui_dirs_require_style_lock() {
        assert!(is_ui_class("game_pass_badge", "assets/store/gamepasses/VIP.png"));
        assert!(is_ui_class("store_gamepass", "art/store/gamepasses/VIP.png"));
        assert!(is_ui_class("", "assets/ui/icons/gp_vip.png"));
        let d = proj("gp-assets");
        std::fs::create_dir_all(d.join("assets/store/gamepasses")).unwrap();
        std::fs::write(d.join("assets/store/gamepasses/VIP.png"), "x").unwrap();
        std::fs::write(
            d.join("assets/store/gamepasses/VIP.meta.json"),
            json!({"kind": "store_gamepass", "requested_path": "assets/store/gamepasses/VIP.png", "reference_images": []}).to_string(),
        ).unwrap();
        let a = audit(&d);
        assert!(a.iter().any(|m| m.contains("assets/store/gamepasses/VIP.png")), "{a:?}");
        assert!(a.iter().any(|m| m.contains("no style reference")), "{a:?}");
    }

    #[test]
    fn pixel_sprites_enforce_style_anchor_references() {
        let d = proj("pixel-anchor");
        let mut missing = json!({"kind": "pixel_sprite", "out_path": "art/sprites/hero.png", "prompt": "pixel hero"});
        assert!(attach(&d, &mut missing).unwrap_err().contains("no style reference"));

        // Explicit pixel-sprite references must NOT pollute `.openro/style_lock.json`, must preserve
        // exact caller positional order (FIRST/SECOND image for pixel_look.py), and must NOT append
        // UI `STYLE_INSTRUCTION` ("Copy no objects, subjects, logos or layout").
        let mut first = json!({
            "kind": "pixel_sprite",
            "out_path": "art/sprites/hero.png",
            "prompt": "Reproduce the FIRST image ruler style with the SECOND image outfit",
            "reference_images": ["art/sprites/anchors/ruler.png", "art/refs/hero_design.png"]
        });
        attach(&d, &mut first).unwrap();
        assert!(!d.join(LOCK).exists(), "pixel_sprite must not pollute UI style_lock.json");
        assert_eq!(
            first["reference_images"],
            json!(["art/sprites/anchors/ruler.png", "art/refs/hero_design.png"])
        );
        assert!(
            !first["prompt"].as_str().unwrap().contains("Copy no objects"),
            "pixel_sprite must not get UI STYLE_INSTRUCTION appended: {}",
            first["prompt"]
        );

        // Even when a UI style lock exists, pixel_sprite with explicit refs preserves caller order first.
        std::fs::write(d.join(".openro/visual_refs/ui/ui_ref.png"), "x").unwrap();
        let mut second = json!({
            "kind": "pixel_sprite",
            "out_path": "art/sprites/hero_idle.png",
            "prompt": "Reproduce FIRST image pose",
            "reference_images": ["art/sprites/hero_master.png", "art/sprites/anchors/ruler.png"]
        });
        attach(&d, &mut second).unwrap();
        assert_eq!(
            second["reference_images"],
            json!(["art/sprites/hero_master.png", "art/sprites/anchors/ruler.png"])
        );
    }
}
