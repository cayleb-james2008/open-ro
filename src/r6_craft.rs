//! Backend Modular Image-to-3D Roblox R6 Character Craft Engine.
//!
//! Keeps 3D R6 assembly, binary `.mesh` v2.00 export, cached Studio previews,
//! and headless visual auditing strictly in the Rust/Python backend while
//! emitting clean `generativeUi` (`character_showcase`) payloads for the UI.

use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

/// Locate Open-Ro's repository root containing `scripts/r6_craft` and `assets/r6_kits`.
pub fn resolve_repo_root() -> PathBuf {
    if let Some(env_root) = std::env::var_os("OPENRO_REPO_ROOT") {
        let p = PathBuf::from(env_root);
        if p.join("assets").join("r6_kits").is_dir() {
            return p;
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        for anc in exe.ancestors() {
            if anc.join("scripts").join("r6_craft").is_dir()
                && anc.join("assets").join("r6_reference").is_dir()
            {
                return anc.to_path_buf();
            }
        }
    }
    let manifest_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    if manifest_root.join("assets").join("r6_kits").is_dir() {
        return manifest_root;
    }
    std::env::current_dir().unwrap_or(manifest_root)
}

/// Strictly validate an alphanumeric/underscore/hyphen identifier (no traversal).
pub fn is_valid_slug(raw: &str) -> bool {
    let s = raw.trim();
    !s.is_empty()
        && s.len() <= 64
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

fn preview_filename_map(kit_id: &str) -> [(&'static str, String); 3] {
    [
        ("studioFrontBack", format!("{kit_id}_studio_front_back.png")),
        ("turnaround", format!("{kit_id}_turnaround_1536x512.png")),
        ("showcase", format!("{kit_id}_showcase_grade_5.png")),
    ]
}

/// List all installed modular R6 kits under `assets/r6_kits/*/parts.json`.
pub fn list_installed_r6_kits(repo_root: &Path) -> Result<Value, String> {
    let kits_dir = repo_root.join("assets").join("r6_kits");
    if !kits_dir.is_dir() {
        return Ok(json!({ "ok": true, "count": 0, "kits": [] }));
    }
    let mut entries: Vec<PathBuf> = fs::read_dir(&kits_dir)
        .map_err(|e| format!("read r6_kits dir: {e}"))?
        .filter_map(|e| e.ok().map(|x| x.path()))
        .filter(|p| p.is_dir() && p.join("parts.json").is_file())
        .collect();
    entries.sort();

    let mut kits = Vec::new();
    for dir in entries {
        let Some(kit_id) = dir.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        if !is_valid_slug(kit_id) {
            continue;
        }
        let raw_manifest = match fs::read_to_string(dir.join("parts.json")) {
            Ok(s) => s,
            Err(_) => continue,
        };
        let manifest: Value = match serde_json::from_str(&raw_manifest) {
            Ok(v) => v,
            Err(_) => continue,
        };
        let display_name = manifest
            .get("display_name")
            .and_then(Value::as_str)
            .unwrap_or(kit_id)
            .to_string();
        let parts_arr = manifest
            .get("parts")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default();
        let qa_dir = dir.join("qa");
        let mut previews = serde_json::Map::new();
        for (key, fname) in preview_filename_map(kit_id) {
            if qa_dir.join(&fname).is_file() {
                previews.insert(
                    key.to_string(),
                    json!(format!("/api/studio/r6-kits/{kit_id}/preview/{fname}")),
                );
            }
        }
        let slot_labels: Vec<Value> = parts_arr
            .iter()
            .filter_map(|p| p.get("id").and_then(Value::as_str))
            .map(|id| json!(id))
            .collect();
        let audit_json: Value = fs::read_to_string(dir.join("audit.json"))
            .ok()
            .and_then(|s| serde_json::from_str(&s).ok())
            .unwrap_or(Value::Null);
        let grade = audit_json
            .get("craft_grade")
            .and_then(Value::as_str)
            .map(ToString::to_string);
        let score = audit_json.get("craft_score").and_then(Value::as_u64);
        let defect_count = audit_json.get("defect_count").and_then(Value::as_u64);
        let total_tris = audit_json.get("total_tris").and_then(Value::as_u64);
        kits.push(json!({
            "id": kit_id,
            "displayName": display_name,
            "partCount": parts_arr.len(),
            "parts": slot_labels,
            "armStyle": manifest.get("arm_style").and_then(Value::as_str).unwrap_or("bare_skin"),
            "legStyle": manifest.get("leg_style").and_then(Value::as_str).unwrap_or("trousers"),
            "grade": grade,
            "score": score,
            "defectCount": defect_count,
            "tris": total_tris,
            "previews": Value::Object(previews),
        }));
    }

    Ok(json!({
        "ok": true,
        "count": kits.len(),
        "r6ReferenceSheet": repo_root.join("assets/r6_reference/r6_base_mannequin_ref.png").is_file(),
        "kits": kits,
    }))
}

/// Safely resolve a cached PNG preview path inside `assets/r6_kits/<kit_id>/qa/`.
pub fn resolve_r6_preview_path(repo_root: &Path, kit_id: &str, file: &str) -> Result<PathBuf, String> {
    if !is_valid_slug(kit_id) {
        return Err("invalid R6 kit identifier".to_string());
    }
    let clean_file = file.trim();
    if clean_file.is_empty()
        || clean_file.contains('/')
        || clean_file.contains('\\')
        || clean_file.contains("..")
        || !clean_file.ends_with(".png")
        || !clean_file
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-' || b == b'.')
    {
        return Err("invalid preview filename".to_string());
    }
    let path = repo_root
        .join("assets")
        .join("r6_kits")
        .join(kit_id)
        .join("qa")
        .join(clean_file);
    if !path.is_file() {
        return Err("R6 preview image not found".to_string());
    }
    Ok(path)
}

fn extract_trailing_json(stdout: &str) -> Result<Value, String> {
    let mut best: Option<Value> = None;
    for (idx, ch) in stdout.char_indices() {
        if ch == '{' {
            let slice = &stdout[idx..];
            if let Ok(val) = serde_json::from_str::<Value>(slice.trim()) {
                best = Some(val);
            }
        }
    }
    best.ok_or_else(|| {
        let tail: String = stdout
            .chars()
            .rev()
            .take(500)
            .collect::<String>()
            .chars()
            .rev()
            .collect();
        format!("Expected JSON output from R6 script, got:\n{tail}")
    })
}

/// Assemble a modular R6 kit with Blender, run visual QA, cache previews, and return manifest + Generative UI spec.
pub fn craft_r6_character(repo_root: &Path, kit_id: &str, out_dir: &Path) -> Result<Value, String> {
    if !is_valid_slug(kit_id) {
        return Err("invalid R6 kit identifier".to_string());
    }
    let kit_dir = repo_root.join("assets").join("r6_kits").join(kit_id);
    let parts_json = kit_dir.join("parts.json");
    if !parts_json.is_file() {
        return Err(format!("Modular R6 kit '{kit_id}' not found under assets/r6_kits"));
    }
    let char_script = repo_root.join("scripts").join("r6_craft").join("openro_r6_character.py");
    let audit_script = repo_root.join("scripts").join("r6_craft").join("openro_visual_audit.py");
    if !char_script.is_file() {
        return Err("Missing scripts/r6_craft/openro_r6_character.py".to_string());
    }

    fs::create_dir_all(out_dir).map_err(|e| format!("create output dir: {e}"))?;
    let out = Command::new("blender")
        .args(["--background", "--python-exit-code", "1", "--python"])
        .arg(&char_script)
        .arg("--")
        .args(["--char-id", kit_id, "--out-dir"])
        .arg(out_dir)
        .args(["--grade", "5", "--parts-json"])
        .arg(&parts_json)
        .output()
        .map_err(|e| format!("spawn blender: {e}"))?;

    let stdout = String::from_utf8_lossy(&out.stdout);
    let stderr = String::from_utf8_lossy(&out.stderr);
    if !out.status.success() {
        return Err(format!("Blender R6 assembly failed for {kit_id}: {stderr}\n{stdout}"));
    }
    let manifest = extract_trailing_json(&stdout)?;

    let mut audit = json!({});
    if audit_script.is_file() {
        if let Ok(aout) = Command::new("python3").arg(&audit_script).arg(out_dir).output() {
            let a_stdout = String::from_utf8_lossy(&aout.stdout);
            if !a_stdout.trim().is_empty() {
                if let Ok(parsed) = extract_trailing_json(&a_stdout) {
                    audit = parsed;
                }
            }
        }
    }

    let rendered_qa = out_dir.join("qa");
    let cached_qa = kit_dir.join("qa");
    let _ = fs::create_dir_all(&cached_qa);
    let mut preview_urls = serde_json::Map::new();
    for (key, fname) in preview_filename_map(kit_id) {
        let src = rendered_qa.join(&fname);
        if src.is_file() {
            let _ = fs::copy(&src, cached_qa.join(&fname));
        }
        if cached_qa.join(&fname).is_file() {
            preview_urls.insert(
                key.to_string(),
                json!(format!("/api/studio/r6-kits/{kit_id}/preview/{fname}")),
            );
        }
    }

    let display_name = manifest
        .get("display_name")
        .and_then(Value::as_str)
        .unwrap_or(kit_id);
    let total_tris = manifest.get("total_tris").and_then(Value::as_u64).unwrap_or(0);
    let max_tris = manifest.get("max_tris").and_then(Value::as_u64).unwrap_or(20000);
    let craft_score = audit.get("craft_score").and_then(Value::as_u64).unwrap_or(0);
    let craft_grade = audit
        .get("craft_grade")
        .and_then(Value::as_str)
        .unwrap_or("Unverified");
    let defect_count = audit.get("defect_count").and_then(Value::as_u64).unwrap_or(1);

    if audit.is_object() && audit.get("craft_grade").is_some() {
        let mut stored_audit = audit.clone();
        if let Some(obj) = stored_audit.as_object_mut() {
            obj.insert("total_tris".to_string(), json!(total_tris));
            obj.insert("max_tris".to_string(), json!(max_tris));
        }
        if let Ok(pretty) = serde_json::to_string_pretty(&stored_audit) {
            let _ = fs::write(kit_dir.join("audit.json"), pretty);
        }
    }

    let parts_raw: Value = fs::read_to_string(&parts_json)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_else(|| json!({}));
    let slots: Vec<Value> = parts_raw
        .get("parts")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .map(|p| {
                    json!({
                        "id": p.get("id").and_then(Value::as_str).unwrap_or("part"),
                        "attachTo": p.get("attach_to").and_then(Value::as_str).unwrap_or("Torso"),
                    })
                })
                .collect()
        })
        .unwrap_or_default();

    let generative_ui = json!({
        "type": "character_showcase",
        "kitId": kit_id,
        "title": display_name,
        "grade": craft_grade,
        "score": craft_score,
        "defectCount": defect_count,
        "tris": total_tris,
        "maxTris": max_tris,
        "previews": Value::Object(preview_urls.clone()),
        "slots": slots,
    });

    Ok(json!({
        "ok": true,
        "kitId": kit_id,
        "displayName": display_name,
        "outDir": out_dir,
        "manifest": manifest,
        "audit": audit,
        "previews": Value::Object(preview_urls),
        "generativeUi": generative_ui,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn lists_all_three_kits_and_blocks_traversal() {
        let root = resolve_repo_root();
        let listed = list_installed_r6_kits(&root).expect("list kits");
        assert_eq!(listed["ok"].as_bool(), Some(true));
        assert_eq!(listed["r6ReferenceSheet"].as_bool(), Some(true));
        let kits = listed["kits"].as_array().expect("kits array");
        for expected in ["shrine_sovereign", "volt_striker", "valkyrie_aegis"] {
            let entry = kits
                .iter()
                .find(|k| k["id"].as_str() == Some(expected))
                .unwrap_or_else(|| panic!("expected {expected} in {kits:?}"));
            assert!(
                entry["previews"]["studioFrontBack"].as_str().is_some(),
                "expected cached studioFrontBack preview for {expected}"
            );
            assert!(
                entry["previews"]["turnaround"].as_str().is_some(),
                "expected cached turnaround preview for {expected}"
            );
            assert!(
                entry["previews"]["showcase"].as_str().is_some(),
                "expected cached showcase preview for {expected}"
            );
        }
        assert!(resolve_r6_preview_path(&root, "../etc", "passwd.png").is_err());
        assert!(resolve_r6_preview_path(&root, "shrine_sovereign", "../parts.json").is_err());
    }
}
