//! Placeholder art: an icon that was not made by an image model (Blender primitives, procedural
//! glyphs, anything with no image-generation record) is a placeholder, never finished art. It is
//! listed in `art/PLACEHOLDERS.md` and blocks the finish gate until it is regenerated.
use serde_json::Value;
use std::path::Path;

const MARKER: &str = "<!-- openro-placeholders -->";
const IMAGE_PROVIDERS: [&str; 3] = ["chatgpt", "gemini", "openai"];
const NOT_IMAGE: [&str; 7] = ["blender", "procedural", "placeholder", "primitive", "fallback", "mesh", "glossy"];

fn field<'a>(v: &'a Value, k: &str) -> &'a str {
    v[k].as_str().unwrap_or("")
}

/// Why this icon is a placeholder, or None when its record shows it was image-generated.
fn why(project_dir: &Path, rel: &str) -> Option<String> {
    let stem = rel.rsplit_once('.').map_or(rel, |(s, _)| s);
    let meta: Option<Value> = std::fs::read_to_string(project_dir.join(format!("{stem}.meta.json"))).ok().and_then(|s| serde_json::from_str(&s).ok());
    let Some(m) = meta else { return Some("no image-generation record (made by code or a 3D tool)".into()) };
    let src = format!("{} {}", field(&m, "provider"), field(&m, "source")).to_ascii_lowercase();
    if NOT_IMAGE.iter().any(|w| src.contains(w)) {
        return Some(format!("made by '{}', not an image model", src.trim()));
    }
    if !IMAGE_PROVIDERS.iter().any(|p| src.contains(p)) && m["reference_images"].as_array().is_none_or(|a| a.is_empty()) {
        return Some("no known image provider and no reference images".into());
    }
    None
}

/// Icon PNGs under art/ui/ (skin folders and art/ui/icons, not sheets) that are placeholders.
pub fn scan(project_dir: &Path) -> Vec<(String, String)> {
    let mut out = vec![];
    let Ok(skins) = std::fs::read_dir(project_dir.join("art/ui")) else { return out };
    for skin in skins.flatten() {
        let name = skin.file_name().to_string_lossy().to_string();
        if !skin.path().is_dir() || matches!(name.as_str(), "sheets" | "slices" | "chrome" | "panels") {
            continue;
        }
        for f in std::fs::read_dir(skin.path()).into_iter().flatten().flatten() {
            let fname = f.file_name().to_string_lossy().to_string();
            if !fname.to_ascii_lowercase().ends_with(".png") {
                continue;
            }
            let rel = format!("art/ui/{name}/{fname}");
            if let Some(reason) = why(project_dir, &rel) {
                out.push((rel, reason));
            }
        }
    }
    out.sort();
    out
}

/// Write art/PLACEHOLDERS.md for the current placeholders (or mark it clear if we wrote it before).
pub fn write_report(project_dir: &Path, items: &[(String, String)]) {
    let path = project_dir.join("art/PLACEHOLDERS.md");
    let old = std::fs::read_to_string(&path).unwrap_or_default();
    if items.is_empty() && !old.contains(MARKER) {
        return;
    }
    let mut body = format!("{MARKER}\n# Placeholder art\n\nNot finished art: regenerate each with the image model (ui_kit_generate per_icon, style references attached).\n\n| file | why | status |\n|---|---|---|\n");
    for (f, r) in items {
        body.push_str(&format!("| {f} | {r} | placeholder |\n"));
    }
    if items.is_empty() {
        body.push_str("| (none) | all icons are image-generated | clear |\n");
    }
    let _ = std::fs::create_dir_all(project_dir.join("art"));
    let _ = std::fs::write(path, body);
}

/// For icon_audit: add the placeholders to the audit result and fail it when there are any.
pub fn annotate(project_dir: &Path, audit: &mut Value) {
    let items = scan(project_dir);
    write_report(project_dir, &items);
    if items.is_empty() {
        return;
    }
    audit["placeholders"] = Value::Array(items.iter().map(|(f, r)| serde_json::json!({"file": f, "why": r})).collect());
    audit["passed"] = Value::Bool(false);
    if let Some(d) = audit["defects"].as_array_mut() {
        d.push(Value::String(format!("{} icon(s) are placeholders, not image-generated; regenerate them with the image model (retry after the image limit resets) - see art/PLACEHOLDERS.md", items.len())));
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_image_generated_icons_count_as_finished() {
        let d = std::env::temp_dir().join(format!("ph-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(d.join("art/ui/icons")).unwrap();
        let w = |f: &str, s: &str| std::fs::write(d.join(f), s).unwrap();
        w("art/ui/icons/coin.png", "x");
        w("art/ui/icons/coin.meta.json", r#"{"provider":"chatgpt","reference_images":["a.png"]}"#);
        w("art/ui/icons/rock.png", "x"); // no record at all: a Blender or code icon
        w("art/ui/icons/gem.png", "x");
        w("art/ui/icons/gem.meta.json", r#"{"source":"blender_studio_3d"}"#);
        let items = scan(&d);
        let names: Vec<&str> = items.iter().map(|i| i.0.as_str()).collect();
        assert_eq!(names, ["art/ui/icons/gem.png", "art/ui/icons/rock.png"]);
        write_report(&d, &items);
        let md = std::fs::read_to_string(d.join("art/PLACEHOLDERS.md")).unwrap();
        assert!(md.contains("rock.png") && md.contains("gem.png") && !md.contains("coin.png"));
        let mut a = serde_json::json!({"passed": true, "defects": []});
        annotate(&d, &mut a);
        assert_eq!(a["passed"], false);
        assert_eq!(a["placeholders"].as_array().unwrap().len(), 2);
        for f in ["rock", "gem"] {
            w(&format!("art/ui/icons/{f}.meta.json"), r#"{"provider":"chatgpt"}"#);
        }
        assert!(scan(&d).is_empty());
        write_report(&d, &[]);
        assert!(std::fs::read_to_string(d.join("art/PLACEHOLDERS.md")).unwrap().contains("clear"));
    }
}
