//! Style lock: every generated UI asset (icons, game passes, shop tiles, buttons, badges, panels)
//! must carry the game's style reference images, so nothing drifts off the look the icons set.
use serde_json::{json, Value};
use std::path::Path;

const LOCK: &str = ".openro/style_lock.json";
const STYLE_REF_DIR: &str = ".openro/visual_refs/style";
const UI_REF_DIR: &str = ".openro/visual_refs/ui";
const MAX_REFS: usize = 8;
pub const STYLE_INSTRUCTION: &str = "Study the attached reference images for the game's UI art style: outline weight, shading steps, colour saturation, glint placement and polish. Copy no objects, subjects, logos or layout from them; draw only the asset requested above.";
pub const STYLE_ANCHOR_ANTI_BLEED: &str = "STYLE ANCHOR RULE: From the attached style anchor image, copy ONLY pixel grid scale, outline weight, palette discipline, and shading style. NEVER copy the style anchor's pose, outfit, hair, accessories, weapon, or attack — take ALL character design, outfit, accessories, weapons, and canonical attack strictly from the character/attack reference images.";
pub const CHARACTER_VFX_SEPARATION_RULE: &str = "CHARACTER-VFX SEPARATION RULE: Draw CLEAN character body, outfit, held weapon, and combat pose ONLY — ZERO baked-in projectiles, flying beams, blasts, or wide shockwaves extending beyond the body/weapon stance. Generate projectiles, flying slashes, beams, and hit bursts as separate VFX assets spawned at release_anchor.";

const UI_KINDS: [&str; 18] = [
    "icon", "ui", "ui_icon", "ui_sheet", "frame", "button", "badge", "panel", "gamepass", "game_pass",
    "game_pass_badge", "store_gamepass", "pass", "shop", "shop_tile", "tile", "chrome", "hud",
];

const PIXEL_SPRITE_KINDS: [&str; 6] = [
    "pixel_sprite", "sprite", "sprite_sheet", "pixel_character", "pixel_icon", "pixel_prop",
];

const CHARACTER_REF_KINDS: [&str; 10] = [
    "pixel_sprite",
    "sprite",
    "sprite_sheet",
    "pixel_character",
    "character",
    "card",
    "portrait",
    "headshot",
    "bust",
    "avatar",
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

/// True for character, portrait, card, headshot, or pixel-sprite generations that MUST attach
/// at least one verified on-disk character reference image (`character_ref` or `reference_images[0]`).
pub fn is_character_ref_class(kind: &str, path: &str) -> bool {
    let k = kind.trim().to_ascii_lowercase();
    let p = path.replace('\\', "/");
    let is_milestone_art = p.starts_with("art/m")
        && p.as_bytes().get(5).is_some_and(u8::is_ascii_digit)
        && p.as_bytes().get(6) == Some(&b'_');
    CHARACTER_REF_KINDS.contains(&k.as_str())
        || p.starts_with("art/sprites/")
        || p.starts_with("assets/sprites/")
        || p.starts_with("art/cards/")
        || p.starts_with("assets/images/cards/")
        || p.starts_with("assets/cards/")
        || p.starts_with("art/characters/")
        || p.starts_with("assets/characters/")
        || p.starts_with("art/portraits/")
        || is_milestone_art
}

fn has_valid_image_magic(bytes: &[u8]) -> bool {
    (bytes.len() >= 8 && bytes.starts_with(&[0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A]))
        || (bytes.len() >= 3 && bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF)
        || (bytes.len() >= 12 && &bytes[0..4] == b"RIFF" && &bytes[8..12] == b"WEBP")
        || (bytes.len() >= 6 && (&bytes[0..6] == b"GIF87a" || &bytes[0..6] == b"GIF89a"))
}

fn complete_reference_image(bytes: &[u8]) -> bool {
    if bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        let mut pos = 8usize;
        let mut seen_header = false;
        let mut seen_data = false;
        while pos.checked_add(12).is_some_and(|end| end <= bytes.len()) {
            let len = u32::from_be_bytes(bytes[pos..pos + 4].try_into().unwrap()) as usize;
            let Some(end) = pos.checked_add(12).and_then(|n| n.checked_add(len)) else { return false };
            if end > bytes.len() { return false; }
            let kind = &bytes[pos + 4..pos + 8];
            let mut crc = flate2::Crc::new();
            crc.update(&bytes[pos + 4..pos + 8 + len]);
            let expected = u32::from_be_bytes(bytes[pos + 8 + len..end].try_into().unwrap());
            if crc.sum() != expected { return false; }
            if pos == 8 { seen_header = kind == b"IHDR" && len == 13; }
            if kind == b"IDAT" && len > 0 { seen_data = true; }
            if kind == b"IEND" { return len == 0 && end == bytes.len() && seen_header && seen_data; }
            pos = end;
        }
        return false;
    }
    if bytes.starts_with(&[0xff, 0xd8, 0xff]) {
        return bytes.len() > 4 && bytes.ends_with(&[0xff, 0xd9]);
    }
    if bytes.len() >= 12 && &bytes[..4] == b"RIFF" && &bytes[8..12] == b"WEBP" {
        return u32::from_le_bytes(bytes[4..8].try_into().unwrap()) as usize == bytes.len() - 8;
    }
    false
}

/// Verify a project-relative reference path stays under `root`, exists on disk, and contains
/// valid PNG/JPEG/WebP/GIF image bytes before calling any image generator.
pub fn validate_ref_image_on_disk(root: &Path, rel: &str) -> Result<std::path::PathBuf, String> {
    let clean = rel.trim().replace('\\', "/");
    if clean.is_empty() {
        return Err("Reference image path cannot be empty.".into());
    }
    let p = Path::new(&clean);
    if p.is_absolute()
        || p.components()
            .any(|c| matches!(c, std::path::Component::ParentDir | std::path::Component::RootDir | std::path::Component::Prefix(_)))
    {
        return Err(format!("Reference image '{rel}' must be a relative path inside the project."));
    }
    let abs = root.join(p);
    if !abs.is_file() {
        return Err(format!(
            "Reference image '{rel}' does not exist on disk under project root (expected readable image file)."
        ));
    }
    let bytes = std::fs::read(&abs)
        .map_err(|e| format!("Reference image '{rel}' is unreadable on disk: {e}"))?;
    if !has_valid_image_magic(&bytes) {
        return Err(format!(
            "Reference image '{rel}' is not a valid readable image (expected PNG, JPEG, WebP, or GIF)."
        ));
    }
    Ok(abs)
}

fn collect_str_field(body: &Value, single: &str, multi: &str) -> Vec<String> {
    let mut out = Vec::new();
    if let Some(s) = body.get(single).and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
        out.push(s.to_string());
    }
    if let Some(arr) = body.get(multi).and_then(Value::as_array) {
        for v in arr {
            if let Some(s) = v.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                if !out.iter().any(|x| x == s) {
                    out.push(s.to_string());
                }
            }
        }
    }
    out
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

/// Put the style and character references on a generation request:
/// - Character, portrait, card, headshot, and pixel-sprite generations (`is_character_ref_class`)
///   MUST attach at least one existing, readable on-disk character reference (`character_ref` or
///   `reference_images[0]`). Passing only `style_ref` or zero refs fails closed.
/// - Structured role fields (`character_ref`, `attack_ref`, `style_ref`) preserve exact positional
///   order `[character_ref, attack_ref?, ..., style_ref?]`, and when a style anchor is attached
///   inject `STYLE_ANCHOR_ANTI_BLEED` so pose, outfit, weapon, and attack never bleed from the anchor.
/// - Every referenced file path is verified to exist and be a valid readable image on disk before
///   any image generator runs.
/// - UI assets (`is_ui_class`) keep the game's UI style-lock refs first and carry `STYLE_INSTRUCTION`.
pub fn attach(root: &Path, body: &mut Value) -> Result<(), String> {
    // owner(2026-12-09): "REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED";
    // clarified by owner: every generated visual in these two games.
    let game = crate::agent::game_project(root);
    let pinterest = if matches!(game, Some("untitled-anime-card-game-v2" | "anime-card-legends")) {
        let pin = &body["pinterest_ref"];
        let url = pin["source_url"].as_str().unwrap_or("").trim();
        let rest = url.strip_prefix("https://").unwrap_or("");
        let (host, path) = rest.split_once('/').unwrap_or(("", ""));
        let id = path.strip_prefix("pin/").unwrap_or("").split(['/', '?', '#']).next().unwrap_or("");
        if !matches!(host, "pinterest.com" | "www.pinterest.com") || id.is_empty() || !id.bytes().all(|b| b.is_ascii_digit()) {
            return Err("Pinterest reference needs a full https://www.pinterest.com/pin/<id>/ source URL.".into());
        }
        let image = pin["image"].as_str().unwrap_or("").trim();
        let canonical_root = std::fs::canonicalize(root).map_err(|e| format!("Cannot resolve game root: {e}"))?;
        let relative = Path::new(image);
        if relative.is_absolute() || relative.components().any(|part| matches!(part, std::path::Component::ParentDir | std::path::Component::RootDir | std::path::Component::Prefix(_))) {
            return Err("Pinterest image must be a relative path inside the target game.".into());
        }
        let canonical_image = std::fs::canonicalize(root.join(relative)).map_err(|e| format!("Cannot resolve Pinterest image: {e}"))?;
        if !canonical_image.starts_with(canonical_root) {
            return Err("Pinterest image must stay inside the target game, including symlinks.".into());
        }
        validate_ref_image_on_disk(root, image)?;
        let bytes = std::fs::read(&canonical_image).map_err(|e| format!("Cannot read Pinterest image: {e}"))?;
        if !complete_reference_image(&bytes) || !crate::assets::image_dimensions(&bytes).is_some_and(|(w, h)| w > 0 && h > 0) {
            return Err("Pinterest reference must be a readable image with nonzero dimensions.".into());
        }
        let attached = ["character_ref", "attack_ref", "style_ref", "reference_image", "ref_image"]
            .iter().any(|k| body[*k].as_str() == Some(image))
            || ["character_refs", "attack_refs", "style_refs", "reference_images", "ref_images", "references"]
                .iter().any(|k| body[*k].as_array().is_some_and(|a| a.iter().any(|v| v.as_str() == Some(image))));
        if !attached {
            return Err("Pinterest image must be attached as a generation reference, not just recorded.".into());
        }
        Some(image.to_string())
    } else { None };
    attach_inner(root, body)?;
    if let Some(image) = pinterest {
        if !body["reference_images"].as_array().is_some_and(|a| a.iter().any(|v| v.as_str() == Some(image.as_str()))) {
            return Err("Pinterest image was not retained in the attached reference list; reduce the number of references.".into());
        }
        if game == Some("untitled-anime-card-game-v2") && is_character_ref_class(
            body["kind"].as_str().unwrap_or(""), body["out_path"].as_str().unwrap_or(""),
        ) && !is_ui_class(body["kind"].as_str().unwrap_or(""), body["out_path"].as_str().unwrap_or("")) {
            // owner(2026-12-09): original UACG cards use the special ChatGPT/Pinterest
            // method, not the accidental pixel-art workflow.
            if is_pixel_sprite_class(body["kind"].as_str().unwrap_or(""), body["out_path"].as_str().unwrap_or("")) {
                return Err("Untitled Anime Card Game character cards use illustrated Pinterest edits, not pixel_sprite.".into());
            }
            for field in ["provider", "adapter_id"] {
                if let Some(value) = body[field].as_str().map(str::trim).filter(|v| !v.is_empty()) {
                    if !matches!(value.to_ascii_lowercase().as_str(), "chatgpt" | "chatgpt-browser-cli") {
                        return Err("Untitled Anime Card Game character cards use the ChatGPT Pinterest edit workflow.".into());
                    }
                }
            }
            if body["reference_images"].as_array().is_none_or(|a| a.len() != 1) {
                return Err("Untitled Anime Card Game character cards use exactly one Pinterest character reference.".into());
            }
            body["character_art"] = json!(true);
        }
    }
    Ok(())
}

fn attach_inner(root: &Path, body: &mut Value) -> Result<(), String> {
    let kind = body["kind"].as_str().unwrap_or("").to_string();
    let out = body["out_path"].as_str().unwrap_or("").to_string();
    let ui_class = is_ui_class(&kind, &out);
    let pixel_sprite = is_pixel_sprite_class(&kind, &out);
    let char_class = is_character_ref_class(&kind, &out);

    let char_refs = collect_str_field(body, "character_ref", "character_refs");
    let attack_refs = collect_str_field(body, "attack_ref", "attack_refs");
    let style_refs = collect_str_field(body, "style_ref", "style_refs");
    let explicit: Vec<String> = ["reference_images", "ref_images", "references"]
        .iter()
        .filter_map(|k| body[*k].as_array())
        .flatten()
        .chain(["reference_image", "ref_image"].iter().filter_map(|k| body.get(*k)))
        .filter_map(|v| v.as_str().map(|s| s.trim().to_string()))
        .filter(|s| !s.is_empty())
        .collect();

    // Build exact positional order: [character_ref..., attack_ref..., remaining explicit..., style_ref...].
    let mut ordered: Vec<String> = Vec::new();
    let mut push_unique = |s: &str| {
        if !s.is_empty() && !ordered.iter().any(|x| x == s) {
            ordered.push(s.to_string());
        }
    };
    for r in &char_refs {
        push_unique(r);
    }
    for r in &attack_refs {
        push_unique(r);
    }
    for r in &explicit {
        if !style_refs.iter().any(|s| s == r) {
            push_unique(r);
        }
    }
    for r in &style_refs {
        push_unique(r);
    }

    // Validate every explicitly referenced file exists and is a valid image on disk.
    for r in &ordered {
        validate_ref_image_on_disk(root, r)?;
    }

    // Character, portrait, card, headshot, and character pixel-sprite generations:
    // require at least one verified on-disk character reference (`character_ref` or non-style `reference_images[0]`).
    if char_class && !ui_class {
        let has_character_ref = !char_refs.is_empty()
            || explicit.iter().any(|r| !style_refs.iter().any(|s| s == r));
        if !has_character_ref {
            return Err(format!(
                "Character/sprite/card/portrait asset '{}' requires at least one existing, readable on-disk character reference image (`character_ref` or `reference_images[0]`). Provide a verified character reference (plus optional `attack_ref` and `style_ref`) before generating.",
                if out.is_empty() { &kind } else { &out }
            ));
        }
        ordered.truncate(MAX_REFS);
        body["reference_images"] = json!(ordered);
        for k in ["ref_images", "references", "reference_image", "ref_image"] {
            if let Some(o) = body.as_object_mut() {
                o.remove(k);
            }
        }
        let has_style_anchor = !style_refs.is_empty() || (pixel_sprite && ordered.len() >= 2);
        if has_style_anchor {
            let prompt = body["prompt"].as_str().unwrap_or("").to_string();
            if !prompt.contains("STYLE ANCHOR RULE") {
                body["prompt"] = json!(if prompt.is_empty() {
                    STYLE_ANCHOR_ANTI_BLEED.to_string()
                } else {
                    format!("{prompt} {STYLE_ANCHOR_ANTI_BLEED}")
                });
            }
        }
        if pixel_sprite {
            let prompt = body["prompt"].as_str().unwrap_or("").to_string();
            if !prompt.contains("CHARACTER-VFX SEPARATION RULE") {
                body["prompt"] = json!(if prompt.is_empty() {
                    CHARACTER_VFX_SEPARATION_RULE.to_string()
                } else {
                    format!("{prompt} {CHARACTER_VFX_SEPARATION_RULE}")
                });
            }
        }
        return Ok(());
    }

    if !ui_class && !pixel_sprite {
        if !ordered.is_empty() {
            ordered.truncate(MAX_REFS);
            body["reference_images"] = json!(ordered);
            for k in ["ref_images", "references", "reference_image", "ref_image"] {
                if let Some(o) = body.as_object_mut() {
                    o.remove(k);
                }
            }
            if !style_refs.is_empty() {
                let prompt = body["prompt"].as_str().unwrap_or("").to_string();
                if !prompt.contains("STYLE ANCHOR RULE") {
                    body["prompt"] = json!(format!("{prompt} {STYLE_ANCHOR_ANTI_BLEED}"));
                }
            }
        }
        return Ok(());
    }

    if pixel_sprite && !ui_class && !ordered.is_empty() {
        // Non-character pixel props/icons (e.g. `pixel_prop`, `pixel_icon`) with explicit refs:
        // preserve caller order, never pollute `.openro/style_lock.json`, never append UI `STYLE_INSTRUCTION`.
        ordered.truncate(MAX_REFS);
        body["reference_images"] = json!(ordered);
        for k in ["ref_images", "references", "reference_image", "ref_image"] {
            if let Some(o) = body.as_object_mut() {
                o.remove(k);
            }
        }
        if !style_refs.is_empty() {
            let prompt = body["prompt"].as_str().unwrap_or("").to_string();
            if !prompt.contains("STYLE ANCHOR RULE") {
                body["prompt"] = json!(format!("{prompt} {STYLE_ANCHOR_ANTI_BLEED}"));
            }
        }
        return Ok(());
    }

    let mut all = refs(root);
    if all.is_empty() && !ordered.is_empty() {
        let first: Vec<&String> = ordered.iter().take(4).collect();
        if let Ok(()) = std::fs::create_dir_all(root.join(".openro")) {
            let _ = std::fs::write(root.join(LOCK), json!({"references": first}).to_string());
        }
    }
    for e in ordered {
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
            if none && is_character_ref_class(k, target) {
                bad.push(format!("{target} was generated without a verified character reference"));
            } else if none && (is_ui_class(k, target) || is_pixel_sprite_class(k, target)) {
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
    fn game_visual_requires_attached_pinterest_pin() {
        let base = proj("pinterest");
        let d = base.join("anime-card-legends");
        std::fs::create_dir_all(&d).unwrap();
        write_tiny_png(&d, "art/refs/pin.png");
        let mut req = json!({"kind":"poster", "prompt":"poster"});
        assert!(attach(&d, &mut req).unwrap_err().contains("Pinterest"));
        req["pinterest_ref"] = json!({"source_url":"https://example.com/pin/123", "image":"art/refs/pin.png"});
        assert!(attach(&d, &mut req).unwrap_err().contains("Pinterest"));
        req["pinterest_ref"]["source_url"] = json!("https://www.pinterest.com/pin/123/");
        assert!(attach(&d, &mut req).unwrap_err().contains("attach"));
        req["reference_images"] = json!(["art/refs/pin.png"]);
        assert!(attach(&d, &mut req).is_ok());
        assert_eq!(req["reference_images"][0], "art/refs/pin.png");
    }
    #[test]
    fn uacg_cards_use_one_illustrated_character_reference() {
        let base = proj("uacg-ref");
        let d = base.join("untitled-anime-card-game-v2");
        std::fs::create_dir_all(&d).unwrap();
        write_tiny_png(&d, "art/refs/pin.png");
        write_tiny_png(&d, "art/refs/second.png");
        let pin = json!({"source_url":"https://www.pinterest.com/pin/123/", "image":"art/refs/pin.png"});
        let mut pixel = json!({"kind":"pixel_sprite", "prompt":"hero", "character_ref":"art/refs/pin.png", "pinterest_ref":pin});
        assert!(attach(&d, &mut pixel).unwrap_err().contains("not pixel_sprite"));
        let mut two = json!({"kind":"card", "prompt":"hero", "character_ref":"art/refs/pin.png", "style_ref":"art/refs/second.png", "pinterest_ref":pin});
        assert!(attach(&d, &mut two).unwrap_err().contains("exactly one"));
        let mut card = json!({"kind":"card", "prompt":"hero", "character_ref":"art/refs/pin.png", "pinterest_ref":pin});
        assert!(attach(&d, &mut card).is_ok());
        let mut wrong_provider = json!({"kind":"card", "provider":"gemini", "prompt":"hero", "character_ref":"art/refs/pin.png", "pinterest_ref":pin});
        assert!(attach(&d, &mut wrong_provider).unwrap_err().contains("ChatGPT"));
    }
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

    fn write_tiny_png(root: &Path, rel: &str) {
        let p = root.join(rel);
        if let Some(parent) = p.parent() {
            std::fs::create_dir_all(parent).unwrap();
        }
        // Minimal valid 1x1 RGBA PNG bytes
        const TINY_PNG: &[u8] = &[
            0x89, b'P', b'N', b'G', 0x0D, 0x0A, 0x1A, 0x0A,
            0x00, 0x00, 0x00, 0x0D, b'I', b'H', b'D', b'R',
            0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
            0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4,
            0x89, 0x00, 0x00, 0x00, 0x0A, b'I', b'D', b'A',
            b'T', 0x78, 0x9C, 0x63, 0x00, 0x01, 0x00, 0x00,
            0x05, 0x00, 0x01, 0x0D, 0x0A, 0x2D, 0xB4, 0x00,
            0x00, 0x00, 0x00, b'I', b'E', b'N', b'D', 0xAE,
            0x42, 0x60, 0x82,
        ];
        std::fs::write(&p, TINY_PNG).unwrap();
    }

    #[test]
    fn instruction_does_not_read_as_character_art() {
        // The ChatGPT driver refused every referenced game pass over this word.
        assert!(!STYLE_INSTRUCTION.contains("character"));
    }
    #[test]
    fn ui_assets_always_get_the_style_refs() {
        let d = proj("a");
        write_tiny_png(&d, ".openro/visual_refs/ui/a.png");
        write_tiny_png(&d, "art/other.png");
        let mut b = json!({"kind": "gamepass", "prompt": "vip crown pass", "reference_images": ["art/other.png"]});
        attach(&d, &mut b).unwrap();
        assert_eq!(b["reference_images"], json!([".openro/visual_refs/ui/a.png", "art/other.png"]));
        assert!(b["prompt"].as_str().unwrap().contains("attached reference"));
        // Cards are character-class and must NOT silently accept 0 refs; with a real character_ref they keep their own refs.
        let mut missing_card = json!({"kind": "card", "prompt": "hero"});
        assert!(attach(&d, &mut missing_card).unwrap_err().contains("character reference"));
        write_tiny_png(&d, "art/refs/hero.png");
        let mut card = json!({"kind": "card", "prompt": "hero", "character_ref": "art/refs/hero.png"});
        attach(&d, &mut card).unwrap();
        assert_eq!(card["reference_images"], json!(["art/refs/hero.png"]));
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
        write_tiny_png(&d, "art/ui/seed.png");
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
        assert!(attach(&d, &mut missing).unwrap_err().contains("character reference"));

        // Explicit pixel-sprite references must NOT pollute `.openro/style_lock.json`, must preserve
        // exact caller positional order (FIRST/SECOND image for pixel_look.py), and must NOT append
        // UI `STYLE_INSTRUCTION` ("Copy no objects, subjects, logos or layout").
        write_tiny_png(&d, "art/sprites/anchors/ruler.png");
        write_tiny_png(&d, "art/refs/hero_design.png");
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
        assert!(
            first["prompt"].as_str().unwrap().contains("STYLE ANCHOR RULE"),
            "pixel_sprite with style anchor should carry anti-bleed guard: {}",
            first["prompt"]
        );

        // Even when a UI style lock exists, pixel_sprite with explicit refs preserves caller order first.
        write_tiny_png(&d, ".openro/visual_refs/ui/ui_ref.png");
        write_tiny_png(&d, "art/sprites/hero_master.png");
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

    #[test]
    fn mandatory_character_refs_validate_disk_preserve_role_order_and_block_bleed() {
        let d = proj("char-ref-gate");
        write_tiny_png(&d, "art/refs/hero_char.png");
        write_tiny_png(&d, "art/refs/hero_attack.png");
        write_tiny_png(&d, "art/refs/cast_anchor.png");
        std::fs::write(d.join("art/refs/not_an_image.png"), b"plain text not png").unwrap();

        // 1. Zero refs rejected for character/card/portrait/headshot/m2_* paths
        for (kind, out) in [
            ("character", "art/characters/a.png"),
            ("portrait", "art/portraits/a.png"),
            ("headshot", "art/cards/a.png"),
            ("sprite_sheet", "art/m2_pilot/a.png"),
            ("", "assets/images/cards/a.png"),
        ] {
            let mut req = json!({"kind": kind, "out_path": out, "prompt": "anime fighter"});
            let err = attach(&d, &mut req).unwrap_err();
            assert!(err.contains("character reference"), "kind={kind} out={out} err={err}");
        }

        // 2. Missing file on disk rejected
        let mut missing_file = json!({
            "kind": "pixel_sprite",
            "out_path": "art/m2_pilot/hero.png",
            "prompt": "4x2 sheet",
            "character_ref": "art/refs/does_not_exist.png"
        });
        assert!(attach(&d, &mut missing_file).unwrap_err().contains("does not exist on disk"));

        // 3. Invalid / non-image file on disk rejected
        let mut corrupt_file = json!({
            "kind": "pixel_sprite",
            "out_path": "art/m2_pilot/hero.png",
            "prompt": "4x2 sheet",
            "character_ref": "art/refs/not_an_image.png"
        });
        assert!(attach(&d, &mut corrupt_file).unwrap_err().contains("not a valid readable image"));

        // 4. Character-class with ONLY style_ref (no character_ref) rejected
        let mut style_only = json!({
            "kind": "sprite_sheet",
            "out_path": "art/m2_pilot/hero.png",
            "prompt": "4x2 sheet",
            "style_ref": "art/refs/cast_anchor.png"
        });
        assert!(attach(&d, &mut style_only).unwrap_err().contains("character reference"));

        // 5. Valid character_ref + attack_ref + style_ref preserves exact positional order and adds anti-bleed guard
        let mut valid = json!({
            "kind": "sprite_sheet",
            "out_path": "art/m2_pilot/king_of_curses_4x2.png",
            "prompt": "4x2 sprite sheet on #00FF00",
            "style_ref": "art/refs/cast_anchor.png",
            "attack_ref": "art/refs/hero_attack.png",
            "character_ref": "art/refs/hero_char.png"
        });
        attach(&d, &mut valid).unwrap();
        assert_eq!(
            valid["reference_images"],
            json!([
                "art/refs/hero_char.png",
                "art/refs/hero_attack.png",
                "art/refs/cast_anchor.png"
            ])
        );
        let p = valid["prompt"].as_str().unwrap();
        assert!(p.contains("STYLE ANCHOR RULE"), "missing anti-bleed rule: {p}");
        assert!(p.contains("NEVER copy the style anchor's pose"), "missing pose anti-bleed: {p}");
        assert!(p.contains("CHARACTER-VFX SEPARATION RULE"), "missing VFX separation rule: {p}");
        assert!(!d.join(LOCK).exists(), "character gen must not pollute UI style_lock.json");
    }
}
