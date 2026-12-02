//! Wave 12b: CC0 PolyHaven search & one-click import (`polyhaven_search`, `polyhaven_import`).

use serde_json::{json, Map, Value};
use std::io::Read;
use std::path::Path;
use std::process::Command;
use std::time::Duration;

const POLYHAVEN_UA: &str = "OpenRO/1.53";
const CACHE_TTL_SECS: u64 = 6 * 3600;

fn http_agent() -> ureq::Agent {
    ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(25))
        .user_agent(POLYHAVEN_UA)
        .build()
}

fn valid_asset_id(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty()
        || trimmed.len() > 96
        || !trimmed
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
    {
        return Err(format!("invalid PolyHaven asset_id '{raw}'"));
    }
    Ok(trimmed.to_string())
}

fn normalize_search_kind(raw: Option<&str>) -> Result<&'static str, String> {
    match raw.unwrap_or("textures").trim().to_ascii_lowercase().as_str() {
        "texture" | "textures" | "material" | "materials" => Ok("textures"),
        "model" | "models" | "3d" | "mesh" | "meshes" => Ok("models"),
        other => Err(format!("unknown polyhaven search kind '{other}'; expected models|textures")),
    }
}

fn normalize_import_kind(raw: Option<&str>) -> Result<&'static str, String> {
    match raw.unwrap_or("texture").trim().to_ascii_lowercase().as_str() {
        "texture" | "textures" | "material" | "materials" => Ok("texture"),
        "model" | "models" | "3d" | "mesh" | "meshes" => Ok("model"),
        other => Err(format!("unknown polyhaven import kind '{other}'; expected model|texture")),
    }
}

pub(crate) fn filter_polyhaven_assets(
    catalog: &Map<String, Value>,
    kind: &str,
    query: &str,
    limit: usize,
) -> Vec<Value> {
    let tokens: Vec<String> = query
        .split(|c: char| !c.is_ascii_alphanumeric())
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    let mut ranked: Vec<(i32, u64, String, Value)> = Vec::new();
    for (id, meta) in catalog {
        let name = meta.get("name").and_then(Value::as_str).unwrap_or(id.as_str());
        let cats: Vec<String> = meta
            .get("categories")
            .and_then(Value::as_array)
            .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
            .unwrap_or_default();
        let tags: Vec<String> = meta
            .get("tags")
            .and_then(Value::as_array)
            .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
            .unwrap_or_default();
        let dl = meta.get("download_count").and_then(Value::as_u64).unwrap_or(0);

        let haystack = format!(
            "{} {} {} {}",
            id.to_ascii_lowercase(),
            name.to_ascii_lowercase(),
            cats.join(" ").to_ascii_lowercase(),
            tags.join(" ").to_ascii_lowercase()
        );
        if !tokens.is_empty() && !tokens.iter().all(|t| haystack.contains(t.as_str())) {
            continue;
        }
        let mut score = 1i32;
        if !tokens.is_empty() {
            let id_low = id.to_ascii_lowercase();
            let name_low = name.to_ascii_lowercase();
            for t in &tokens {
                if id_low == *t || name_low == *t {
                    score += 20;
                } else if id_low.contains(t.as_str()) || name_low.contains(t.as_str()) {
                    score += 8;
                }
            }
        }
        let thumb_url = meta
            .get("thumbnail_url")
            .and_then(Value::as_str)
            .map(str::to_string)
            .unwrap_or_else(|| format!("https://cdn.polyhaven.com/asset_img/thumbs/{id}.png?width=512"));
        ranked.push((
            score,
            dl,
            id.clone(),
            json!({
                "asset_id": id,
                "kind": kind,
                "name": name,
                "categories": cats,
                "tags": tags,
                "download_count": dl,
                "thumb_url": thumb_url,
            }),
        ));
    }
    ranked.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| b.1.cmp(&a.1)).then_with(|| a.2.cmp(&b.2)));
    ranked.into_iter().take(limit).map(|(_, _, _, v)| v).collect()
}

pub(crate) fn extract_polyhaven_download_urls(
    files_json: &Value,
    kind: &str,
    resolution: &str,
) -> Result<Map<String, Value>, String> {
    let res = if resolution.trim().is_empty() { "1k" } else { resolution.trim() };
    let mut out = Map::new();
    if kind == "texture" {
        let map_url = |candidates: &[&str]| -> Option<String> {
            for key in candidates {
                let Some(res_obj) = files_json.get(*key).and_then(|v| v.get(res)) else {
                    continue;
                };
                for fmt in ["png", "jpg"] {
                    if let Some(url) = res_obj
                        .get(fmt)
                        .and_then(|v| v.get("url"))
                        .and_then(Value::as_str)
                    {
                        return Some(url.to_string());
                    }
                }
            }
            None
        };
        let albedo = map_url(&["Diffuse", "col", "albedo", "BaseColor"])
            .ok_or_else(|| format!("PolyHaven asset lacks Diffuse/albedo map at {res}"))?;
        let normal = map_url(&["nor_gl", "nor_dx", "Normal"])
            .ok_or_else(|| format!("PolyHaven asset lacks nor_gl normal map at {res}"))?;
        let roughness = map_url(&["Rough", "roughness", "arm"])
            .ok_or_else(|| format!("PolyHaven asset lacks Rough roughness map at {res}"))?;
        out.insert("albedo".to_string(), json!(albedo));
        out.insert("normal".to_string(), json!(normal));
        out.insert("roughness".to_string(), json!(roughness));
        if let Some(metal) = map_url(&["Metal", "metalness", "Metallic"]) {
            out.insert("metalness".to_string(), json!(metal));
        }
        return Ok(out);
    }

    // Model import: prefer GLB, fallback to GLTF + include files.
    let gltf_res = files_json
        .get("gltf")
        .and_then(|g| g.get(res).or_else(|| g.get("1k")).or_else(|| g.get("2k")))
        .ok_or_else(|| format!("PolyHaven model lacks gltf/{res} bundle"))?;
    if let Some(glb_url) = gltf_res
        .get("glb")
        .and_then(|v| v.get("url"))
        .and_then(Value::as_str)
    {
        out.insert("format".to_string(), json!("glb"));
        out.insert("main_url".to_string(), json!(glb_url));
        return Ok(out);
    }
    if let Some(gltf_entry) = gltf_res.get("gltf") {
        let main_url = gltf_entry
            .get("url")
            .and_then(Value::as_str)
            .ok_or_else(|| "PolyHaven gltf entry missing main url".to_string())?;
        out.insert("format".to_string(), json!("gltf"));
        out.insert("main_url".to_string(), json!(main_url));
        if let Some(inc) = gltf_entry.get("include").and_then(Value::as_object) {
            let mut inc_map = Map::new();
            for (rel_path, meta) in inc {
                if let Some(u) = meta.get("url").and_then(Value::as_str) {
                    inc_map.insert(rel_path.clone(), json!(u));
                }
            }
            out.insert("include".to_string(), Value::Object(inc_map));
        }
        return Ok(out);
    }
    Err(format!("PolyHaven model had neither glb nor gltf under {res}"))
}

fn fetch_polyhaven_catalog(cache_root: &Path, kind: &str) -> Result<Map<String, Value>, String> {
    let cache_dir = cache_root.join("polyhaven-cache");
    std::fs::create_dir_all(&cache_dir).map_err(|e| format!("create polyhaven cache dir: {e}"))?;
    let cache_file = cache_dir.join(format!("assets_{kind}.json"));
    let fresh = std::fs::metadata(&cache_file)
        .and_then(|m| m.modified())
        .ok()
        .and_then(|t| t.elapsed().ok())
        .is_some_and(|age| age.as_secs() < CACHE_TTL_SECS);
    if fresh {
        if let Ok(raw) = std::fs::read_to_string(&cache_file) {
            if let Ok(Value::Object(map)) = serde_json::from_str::<Value>(&raw) {
                return Ok(map);
            }
        }
    }
    let url = format!("https://api.polyhaven.com/assets?t={kind}");
    let resp = http_agent()
        .get(&url)
        .call()
        .map_err(|e| format!("PolyHaven catalog fetch failed: {e}"))?;
    let mut body = String::new();
    let _ = resp.into_reader().take(32 * 1024 * 1024).read_to_string(&mut body);
    let parsed: Value =
        serde_json::from_str(&body).map_err(|e| format!("parse PolyHaven catalog JSON: {e}"))?;
    let map = parsed
        .as_object()
        .cloned()
        .ok_or_else(|| "PolyHaven catalog response was not a JSON object".to_string())?;
    let _ = std::fs::write(&cache_file, &body);
    Ok(map)
}

fn download_bytes(url: &str, max_bytes: u64) -> Result<Vec<u8>, String> {
    if !url.starts_with("https://") {
        return Err(format!("refusing non-https PolyHaven download URL: {url}"));
    }
    let resp = http_agent()
        .get(url)
        .call()
        .map_err(|e| format!("download {url} failed: {e}"))?;
    let mut buf = Vec::new();
    resp.into_reader()
        .take(max_bytes)
        .read_to_end(&mut buf)
        .map_err(|e| format!("read {url}: {e}"))?;
    if buf.is_empty() {
        return Err(format!("empty download from {url}"));
    }
    Ok(buf)
}

fn write_png_from_bytes(bytes: &[u8], out_png: &Path, grayscale: bool) -> Result<(), String> {
    if bytes.starts_with(b"\x89PNG\r\n\x1a\n") && !grayscale {
        std::fs::write(out_png, bytes).map_err(|e| format!("write PNG: {e}"))?;
        return Ok(());
    }
    let py = crate::vfx_forge::find_python()?;
    let tmp = out_png.with_extension("download.tmp");
    std::fs::write(&tmp, bytes).map_err(|e| format!("write temp image: {e}"))?;
    let mode = if grayscale { "L" } else { "RGB" };
    let script = "import sys; from PIL import Image; im = Image.open(sys.argv[1]).convert(sys.argv[3]); im.save(sys.argv[2], 'PNG', optimize=True)";
    let out = Command::new(&py)
        .args([
            "-c",
            script,
            tmp.to_string_lossy().as_ref(),
            out_png.to_string_lossy().as_ref(),
            mode,
        ])
        .output()
        .map_err(|e| format!("convert image to PNG: {e}"))?;
    let _ = std::fs::remove_file(&tmp);
    if !out.status.success() {
        return Err(format!(
            "PIL PNG conversion failed: {}",
            String::from_utf8_lossy(&out.stderr).trim()
        ));
    }
    Ok(())
}

/// Search PolyHaven's CC0 catalog (`models` | `textures`).
pub fn polyhaven_search(cache_root: &Path, args: &Value) -> Result<Value, String> {
    let kind = normalize_search_kind(args.get("kind").and_then(Value::as_str))?;
    let query = args.get("query").and_then(Value::as_str).unwrap_or("").trim();
    let limit = args
        .get("limit")
        .and_then(Value::as_u64)
        .unwrap_or(12)
        .clamp(1, 50) as usize;
    let catalog = fetch_polyhaven_catalog(cache_root, kind)?;
    let results = filter_polyhaven_assets(&catalog, kind, query, limit);
    Ok(json!({
        "ok": true,
        "kind": kind,
        "query": query,
        "count": results.len(),
        "results": results,
    }))
}

/// Import a CC0 PolyHaven model or PBR texture set into the active Roblox project.
pub fn polyhaven_import(
    _cache_root: &Path,
    project_root: &Path,
    args: &Value,
) -> Result<Value, String> {
    if project_root == Path::new("/tmp") || project_root.starts_with("/tmp") {
        return Err("project_root cannot live under /tmp".to_string());
    }
    let asset_id = valid_asset_id(
        args.get("asset_id")
            .or_else(|| args.get("id"))
            .and_then(Value::as_str)
            .unwrap_or(""),
    )?;
    let kind = normalize_import_kind(args.get("kind").and_then(Value::as_str))?;
    let res = args
        .get("resolution")
        .and_then(Value::as_str)
        .unwrap_or("1k")
        .trim();

    let url = format!("https://api.polyhaven.com/files/{asset_id}");
    let resp = http_agent()
        .get(&url)
        .call()
        .map_err(|e| format!("PolyHaven files fetch failed for {asset_id}: {e}"))?;
    let mut body = String::new();
    let _ = resp.into_reader().take(8 * 1024 * 1024).read_to_string(&mut body);
    let files_json: Value =
        serde_json::from_str(&body).map_err(|e| format!("parse PolyHaven files JSON: {e}"))?;
    let plan = extract_polyhaven_download_urls(&files_json, kind, res)?;

    if kind == "texture" {
        let out_dir_rel = format!("assets/materials/{asset_id}");
        let out_dir = project_root.join(&out_dir_rel);
        std::fs::create_dir_all(&out_dir).map_err(|e| format!("create material dir: {e}"))?;
        let mut maps = Map::new();
        let mut project_files = Vec::new();
        for (key, gray) in [("albedo", false), ("normal", false), ("roughness", true)] {
            let map_url = plan
                .get(key)
                .and_then(Value::as_str)
                .ok_or_else(|| format!("missing {key} URL"))?;
            let bytes = download_bytes(map_url, 64 * 1024 * 1024)?;
            let out_png = out_dir.join(format!("{key}.png"));
            write_png_from_bytes(&bytes, &out_png, gray)?;
            let rel = format!("{out_dir_rel}/{key}.png");
            maps.insert(key.to_string(), json!(rel));
            project_files.push(rel);
        }
        let metal_out = out_dir.join("metalness.png");
        if let Some(metal_url) = plan.get("metalness").and_then(Value::as_str) {
            let bytes = download_bytes(metal_url, 64 * 1024 * 1024)?;
            write_png_from_bytes(&bytes, &metal_out, true)?;
        } else {
            let py = crate::vfx_forge::find_python()?;
            let _ = Command::new(&py)
                .args([
                    "-c",
                    "import sys; from PIL import Image; Image.new('L', (64, 64), 0).save(sys.argv[1], 'PNG')",
                    metal_out.to_string_lossy().as_ref(),
                ])
                .output();
        }
        let metal_rel = format!("{out_dir_rel}/metalness.png");
        maps.insert("metalness".to_string(), json!(metal_rel));
        project_files.push(metal_rel);

        let manifest_rel = "assets/materials/manifest.json".to_string();
        let entry = json!({
            "name": asset_id,
            "preset": format!("polyhaven:{asset_id}"),
            "size": 1024,
            "base_material": "Slate",
            "maps": Value::Object(maps.clone()),
        });
        let all_entries =
            crate::vfx_forge::save_manifest_entry(&project_root.join(&manifest_rel), &asset_id, &entry)?;
        let luau_rel = crate::vfx_forge::sync_material_packs_luau(project_root, &all_entries)?;
        let asset_ids_luau = crate::vfx_forge::regenerate_asset_ids(project_root);
        project_files.push(manifest_rel.clone());
        project_files.push(luau_rel.clone());
        if let Some(p) = asset_ids_luau
            .as_ref()
            .and_then(|v| v.get("path").and_then(Value::as_str))
        {
            project_files.push(p.to_string());
        }
        return Ok(json!({
            "ok": true,
            "asset_id": asset_id,
            "kind": "texture",
            "resolution": res,
            "out_dir": out_dir_rel,
            "maps": Value::Object(maps),
            "manifest_path": manifest_rel,
            "luau_module": luau_rel,
            "asset_ids_luau": asset_ids_luau,
            "project_files": project_files,
        }));
    }

    // Model import: stage into .openro/polyhaven-stage/<asset_id>/ and convert to Roblox .mesh v2.00 + .png
    let stage_rel_dir = format!(".openro/polyhaven-stage/{asset_id}");
    let stage_abs_dir = project_root.join(&stage_rel_dir);
    std::fs::create_dir_all(&stage_abs_dir).map_err(|e| format!("create polyhaven stage dir: {e}"))?;
    let fmt = plan.get("format").and_then(Value::as_str).unwrap_or("glb");
    let main_url = plan
        .get("main_url")
        .and_then(Value::as_str)
        .ok_or_else(|| "missing main_url".to_string())?;
    let main_rel = format!("{stage_rel_dir}/{asset_id}.{fmt}");
    let main_abs = project_root.join(&main_rel);
    let main_bytes = download_bytes(main_url, 96 * 1024 * 1024)?;
    std::fs::write(&main_abs, &main_bytes).map_err(|e| format!("write staged model: {e}"))?;

    if let Some(inc) = plan.get("include").and_then(Value::as_object) {
        for (rel_inc, u_val) in inc {
            let clean_rel = rel_inc.trim_start_matches('/');
            if clean_rel.contains("..") {
                continue;
            }
            if let Some(u) = u_val.as_str() {
                let target = stage_abs_dir.join(clean_rel);
                if let Some(p) = target.parent() {
                    let _ = std::fs::create_dir_all(p);
                }
                let inc_bytes = download_bytes(u, 64 * 1024 * 1024)?;
                std::fs::write(&target, &inc_bytes)
                    .map_err(|e| format!("write include {clean_rel}: {e}"))?;
            }
        }
    }

    let exported =
        crate::asset_forge::export_polished_glb_to_project_meshes(project_root, &asset_id, &main_rel)?;
    let mut project_files = Vec::new();
    for key in ["roblox_mesh_path", "texture_path", "preview_path"] {
        if let Some(s) = exported.get(key).and_then(Value::as_str) {
            project_files.push(s.to_string());
        }
    }
    project_files.push("assets/meshes/manifest.json".to_string());
    project_files.push("src/shared/AssetIds.luau".to_string());
    Ok(json!({
        "ok": true,
        "asset_id": asset_id,
        "kind": "model",
        "resolution": res,
        "roblox_mesh_path": exported["roblox_mesh_path"],
        "texture_path": exported["texture_path"],
        "preview_path": exported["preview_path"],
        "project_manifest": "assets/meshes/manifest.json",
        "project_files": project_files,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn polyhaven_filtering_and_url_extraction_work_offline() {
        let catalog: Map<String, Value> = serde_json::from_value(json!({
            "stone_lantern_01": {
                "name": "Japanese Stone Lantern",
                "categories": ["architecture", "props"],
                "tags": ["shrine", "stone", "lantern"],
                "download_count": 4200
            },
            "wooden_barrel": {
                "name": "Oak Barrel",
                "categories": ["props"],
                "tags": ["wood"],
                "download_count": 9000
            }
        }))
        .unwrap();
        let hits = filter_polyhaven_assets(&catalog, "models", "shrine lantern", 12);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0]["asset_id"], json!("stone_lantern_01"));

        let tex_files = json!({
            "Diffuse": { "1k": { "png": { "url": "https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/cobble/cobble_diff_1k.png" } } },
            "nor_gl": { "1k": { "png": { "url": "https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/cobble/cobble_nor_gl_1k.png" } } },
            "Rough": { "1k": { "png": { "url": "https://dl.polyhaven.org/file/ph-assets/Textures/png/1k/cobble/cobble_rough_1k.png" } } }
        });
        let tex_urls = extract_polyhaven_download_urls(&tex_files, "texture", "1k").unwrap();
        assert!(tex_urls["albedo"].as_str().unwrap().ends_with("cobble_diff_1k.png"));
        assert!(tex_urls["normal"].as_str().unwrap().ends_with("cobble_nor_gl_1k.png"));
        assert!(tex_urls["roughness"].as_str().unwrap().ends_with("cobble_rough_1k.png"));

        let model_files = json!({
            "gltf": { "1k": { "glb": { "url": "https://dl.polyhaven.org/file/ph-assets/Models/glb/1k/stone_lantern.glb" } } }
        });
        let model_urls = extract_polyhaven_download_urls(&model_files, "model", "1k").unwrap();
        assert_eq!(model_urls["format"], json!("glb"));
        assert!(model_urls["main_url"].as_str().unwrap().ends_with("stone_lantern.glb"));

        assert!(valid_asset_id("../etc/passwd").is_err());
        assert!(valid_asset_id("foo/bar").is_err());
    }
}
