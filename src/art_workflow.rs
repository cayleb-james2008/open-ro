//! The owner's saved way of making a kind of art (thumbnails first). The agent follows a saved
//! workflow instead of free-prompting, so every new image comes from the recipe the owner likes.
//! Stored per owner in `<dir>/art-workflows.json`; nothing here generates or spends anything.

use serde_json::{json, Value};
use std::path::Path;
use std::sync::Mutex;

const FILE: &str = "art-workflows.json";
const MAX_WORKFLOWS: usize = 12;
const MAX_INPUTS: usize = 6;
static LOCK: Mutex<()> = Mutex::new(());

const SAFETY: &str = "No blood, gore or substances. No real franchise character or place names in any visible text. Run the content-safety check before upload.";
const ANCHORS: &str = "Also attach the earlier accepted images of this set as style anchors; a new image is based on them, never made from words alone.";

/// Recipes that ship with Open-Ro; the owner picks one with `save_preset`.
fn preset(name: &str) -> Option<Value> {
    match name {
        "poster-character-swap" => Some(json!({
            "name": "poster-character-swap",
            "applies_to": "thumbnail",
            "inputs": [
                { "role": "poster", "what": "a stylized poster (for example from Pinterest) used as the base composition" },
                { "role": "model_sheet", "what": "the 3D model sheet of the game's base Roblox character" },
                { "role": "character", "what": "the character's card art, used only for the character's design (face, hair, outfit, colours)" }
            ],
            "prompt": "The attached poster's style wins: keep its composition, lighting, colour grading, line and shading. Replace the poster's human figure with a Roblox-model version of the character: take the design (face, hair, outfit, colours) from the attached card art and the body, proportions and look from the attached Roblox model sheet. Do not carry over the card art's own rendering style. 16:9."
        })),
        _ => None,
    }
}

fn load(dir: &Path) -> Vec<Value> {
    std::fs::read_to_string(dir.join(FILE)).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default()
}

fn store(dir: &Path, all: &[Value]) -> Result<(), String> {
    std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let tmp = dir.join(format!(".{FILE}.tmp"));
    std::fs::write(&tmp, serde_json::to_vec_pretty(all).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, dir.join(FILE)).map_err(|e| e.to_string())
}

fn text(v: &Value, key: &str, max: usize) -> Result<String, String> {
    let t = v[key].as_str().unwrap_or("").trim();
    if t.is_empty() || t.chars().count() > max {
        return Err(format!("{key} is needed (up to {max} characters)"));
    }
    Ok(t.to_string())
}

fn put(dir: &Path, mut w: Value) -> Result<Value, String> {
    let name = text(&w, "name", 40)?;
    if !name.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
        return Err("name uses letters, digits, - and _ only".into());
    }
    text(&w, "applies_to", 30)?;
    text(&w, "prompt", 1_500)?;
    let inputs = w["inputs"].as_array().ok_or("inputs is a list of {role, what}")?;
    if inputs.is_empty() || inputs.len() > MAX_INPUTS {
        return Err(format!("give 1 to {MAX_INPUTS} inputs"));
    }
    for i in inputs {
        text(i, "role", 40)?;
        text(i, "what", 300)?;
    }
    w["rules"] = json!([SAFETY, ANCHORS]);
    let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let mut all = load(dir);
    all.retain(|x| x["name"] != w["name"]);
    if all.len() >= MAX_WORKFLOWS {
        return Err(format!("{MAX_WORKFLOWS} workflows are saved; remove one first"));
    }
    all.push(w.clone());
    store(dir, &all)?;
    Ok(w)
}

/// Saved workflows for one kind of art, e.g. `thumbnail`.
pub fn for_kind(dir: &Path, kind: &str) -> Vec<Value> {
    load(dir).into_iter().filter(|w| w["applies_to"] == kind).collect()
}

pub fn tool(dir: &Path, args: &Value) -> Result<Value, String> {
    match args["action"].as_str().unwrap_or("list") {
        "list" => Ok(json!({ "saved": load(dir), "presets": ["poster-character-swap"] })),
        "save_preset" => {
            let name = text(args, "preset", 40)?;
            let w = preset(&name).ok_or("no such preset; see `list`")?;
            put(dir, w).map(|w| json!({ "saved": w }))
        }
        "save" => put(dir, args["workflow"].clone()).map(|w| json!({ "saved": w })),
        "remove" => {
            let name = text(args, "name", 40)?;
            let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
            let mut all = load(dir);
            let before = all.len();
            all.retain(|x| x["name"] != name.as_str());
            store(dir, &all)?;
            Ok(json!({ "removed": before - all.len() }))
        }
        other => Err(format!("unknown action {other}; use list, save, save_preset or remove")),
    }
}

/// One system-prompt paragraph so every agent follows the owner's recipes.
pub fn brief(dir: &Path) -> String {
    let lines: Vec<String> = load(dir)
        .iter()
        .map(|w| {
            let roles: Vec<&str> = w["inputs"].as_array().into_iter().flatten().filter_map(|i| i["role"].as_str()).collect();
            format!("- {} for {}: attach {}. {}", w["name"].as_str().unwrap_or(""), w["applies_to"].as_str().unwrap_or(""), roles.join(", "), w["prompt"].as_str().unwrap_or(""))
        })
        .collect();
    if lines.is_empty() {
        return String::new();
    }
    format!("\n\nTHE OWNER'S SAVED ART WORKFLOWS (follow them for that kind of art instead of free-prompting; attach the earlier accepted images of the set as style anchors too; no blood, gore or substances):\n{}", lines.join("\n"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dir() -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("artwf-{}-{:?}", std::process::id(), std::thread::current().id()));
        let _ = std::fs::remove_dir_all(&d);
        d
    }

    #[test]
    fn the_poster_preset_saves_lists_briefs_and_removes() {
        let d = dir();
        tool(&d, &json!({ "action": "save_preset", "preset": "poster-character-swap" })).unwrap();
        assert_eq!(for_kind(&d, "thumbnail").len(), 1);
        assert!(brief(&d).contains("model_sheet"));
        assert!(for_kind(&d, "thumbnail")[0]["rules"].to_string().contains("No blood"));
        assert_eq!(tool(&d, &json!({ "action": "remove", "name": "poster-character-swap" })).unwrap()["removed"], 1);
        assert_eq!(brief(&d), "");
    }

    #[test]
    fn a_custom_workflow_is_validated() {
        let d = dir();
        let bad = json!({ "action": "save", "workflow": { "name": "a b", "applies_to": "icon", "prompt": "x", "inputs": [] } });
        assert!(tool(&d, &bad).is_err());
        let ok = json!({ "action": "save", "workflow": { "name": "mine", "applies_to": "icon", "prompt": "draw it", "inputs": [{ "role": "ref", "what": "a reference" }] } });
        assert!(tool(&d, &ok).is_ok());
        assert!(tool(&d, &json!({ "action": "save_preset", "preset": "nope" })).is_err());
    }
}
