//! Native Tripo 3D client (Tripo Studio shared Camoufox default + Tripo OpenAPI v3)
//! and canonical R6 + Blender MCP reference context.
//!
//! Never echoes API keys in responses, manifests, or errors (`crate::secrets::scrub`).

use crate::opencloud::Multipart;
use crate::secrets::{self, SecretStore, TRIPO_KEY};
use serde_json::{json, Value};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

static DEFAULT_SECRETS_DIR: OnceLock<Mutex<Option<PathBuf>>> = OnceLock::new();

pub fn register_secrets_dir(dir: PathBuf) {
    let lock = DEFAULT_SECRETS_DIR.get_or_init(|| Mutex::new(None));
    if let Ok(mut guard) = lock.lock() {
        *guard = Some(dir);
    }
}

pub const TRIPO_V3_BASE: &str = "https://openapi.tripo3d.ai/v3";
pub const DEFAULT_TRIPO_MODEL: &str = "v3.1-20260211";
pub const DEFAULT_MODEL3D_PROVIDER: &str = "tripo_studio";
pub const VALID_MODEL3D_PROVIDERS: [&str; 3] = ["tripo_studio", "tripo_api", "blender_mcp"];
pub const VALID_TRIPO_MODELS: [&str; 4] = [
    "v3.1-20260211",
    "v3.0-20250812",
    "P2-20260801",
    "P1-20260311",
];

pub fn is_valid_provider(raw: &str) -> bool {
    VALID_MODEL3D_PROVIDERS.contains(&raw.trim())
}

pub fn normalize_model(raw: &str) -> String {
    let trimmed = raw.trim();
    if VALID_TRIPO_MODELS.contains(&trimmed) {
        trimmed.to_string()
    } else if trimmed.is_empty() {
        DEFAULT_TRIPO_MODEL.to_string()
    } else {
        DEFAULT_TRIPO_MODEL.to_string()
    }
}

/// Resolve Tripo API key: explicit `SecretStore`, registered/shared secrets dir, `OPENRO_TRIPO_API_KEY`, or `TRIPO_API_KEY`.
pub fn resolve_tripo_api_key(store: Option<&SecretStore>) -> Option<String> {
    if let Some(k) = store.and_then(|s| s.get(TRIPO_KEY)) {
        return Some(k);
    }
    if let Some(lock) = DEFAULT_SECRETS_DIR.get() {
        if let Ok(guard) = lock.lock() {
            if let Some(dir) = guard.as_ref() {
                if let Some(k) = SecretStore::at(dir.clone()).get(TRIPO_KEY) {
                    return Some(k);
                }
            }
        }
    }
    if let Ok(dir) = std::env::var("OPENRO_SECRETS_DIR") {
        let trimmed = dir.trim();
        if !trimmed.is_empty() {
            if let Some(k) = SecretStore::at(PathBuf::from(trimmed)).get(TRIPO_KEY) {
                return Some(k);
            }
        }
    }
    for env_key in ["OPENRO_TRIPO_API_KEY", "TRIPO_API_KEY"] {
        if let Ok(val) = std::env::var(env_key) {
            let trimmed = val.trim();
            if !trimmed.is_empty() {
                return Some(trimmed.to_string());
            }
        }
    }
    None
}

pub fn scrub_error(err: &str, api_key: &str) -> String {
    if api_key.trim().is_empty() {
        err.to_string()
    } else {
        secrets::scrub(err, &[api_key.trim()])
    }
}

/// Request payload for `POST /v3/generation/image-to-model`.
pub fn build_v3_image_payload(file_token: &str, model: &str, face_limit: u32) -> Value {
    let eff_model = normalize_model(model);
    let mut obj = json!({
        "input": { "file_token": file_token },
        "model": eff_model,
        "texture": true,
        "pbr": true,
        "texture_quality": "standard",
        "enable_image_autofix": false,
    });
    if face_limit > 0 {
        obj["face_limit"] = json!(face_limit);
    }
    obj
}

/// Request payload for `POST /v3/generation/multiview-to-model` (2–4 views).
pub fn build_v3_multiview_payload(tokens: &[String], model: &str, face_limit: u32) -> Value {
    let eff_model = normalize_model(model);
    let files: Vec<Value> = tokens
        .iter()
        .take(4)
        .map(|tok| json!({ "type": "image", "file_token": tok }))
        .collect();
    let mut obj = json!({
        "model": eff_model,
        "files": files,
        "texture": true,
        "pbr": true,
        "texture_quality": "standard",
    });
    if face_limit > 0 {
        obj["face_limit"] = json!(face_limit);
    }
    obj
}

/// Request payload for `POST /v3/generation/text-to-model`.
pub fn build_v3_text_payload(prompt: &str, model: &str, face_limit: u32) -> Value {
    let eff_model = normalize_model(model);
    let mut obj = json!({
        "prompt": prompt.trim(),
        "model": eff_model,
        "texture": true,
        "pbr": true,
        "texture_quality": "standard",
    });
    if face_limit > 0 {
        obj["face_limit"] = json!(face_limit);
    }
    obj
}

fn read_ureq_response(resp: ureq::Response, api_key: &str) -> Result<Value, String> {
    let text = resp
        .into_string()
        .map_err(|e| scrub_error(&format!("read Tripo response: {e}"), api_key))?;
    serde_json::from_str::<Value>(&text)
        .map_err(|e| scrub_error(&format!("parse Tripo JSON: {e} ({text})"), api_key))
}

fn format_ureq_err(err: ureq::Error, context: &str, api_key: &str) -> String {
    let raw = match err {
        ureq::Error::Status(code, resp) => {
            let body = resp.into_string().unwrap_or_default();
            format!("{context}: HTTP {code} {body}")
        }
        ureq::Error::Transport(t) => format!("{context}: transport error: {t}"),
    };
    scrub_error(&raw, api_key)
}

fn mime_for_image(path: &Path) -> &'static str {
    match path
        .extension()
        .and_then(|s| s.to_str())
        .map(|s| s.to_ascii_lowercase())
        .as_deref()
    {
        Some("jpg" | "jpeg") => "image/jpeg",
        Some("webp") => "image/webp",
        _ => "image/png",
    }
}

/// Upload an image via `POST /v3/files` -> returns `file_token`.
pub fn upload_image_v3(agent: &ureq::Agent, api_key: &str, path: &Path) -> Result<String, String> {
    let bytes = std::fs::read(path)
        .map_err(|e| format!("read image for Tripo upload {}: {e}", path.display()))?;
    let filename = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("concept.png");
    let mut mp = Multipart::new();
    mp.file("file", filename, mime_for_image(path), &bytes);
    let (ct, body) = mp.finish();

    let url = format!("{TRIPO_V3_BASE}/files");
    let resp = agent
        .post(&url)
        .set("Authorization", &format!("Bearer {}", api_key.trim()))
        .set("Content-Type", &ct)
        .send_bytes(&body)
        .map_err(|e| format_ureq_err(e, "Tripo v3 file upload", api_key))?;
    let val = read_ureq_response(resp, api_key)?;
    if let Some(code) = val.get("code").and_then(Value::as_i64) {
        if code != 0 {
            let msg = val.get("message").and_then(Value::as_str).unwrap_or("upload failed");
            return Err(scrub_error(&format!("Tripo v3 upload rejected (code {code}): {msg}"), api_key));
        }
    }
    let token = val["data"]["file_token"]
        .as_str()
        .or_else(|| val["data"]["image_token"].as_str())
        .or_else(|| val["file_token"].as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| scrub_error(&format!("Tripo v3 upload returned no file_token: {val}"), api_key))?;
    Ok(token.to_string())
}

/// Generate a textured PBR `.glb` through Tripo OpenAPI v3 (`https://openapi.tripo3d.ai/v3`).
pub fn generate_via_tripo_api(
    api_key: &str,
    images: &[PathBuf],
    prompt: Option<&str>,
    model: &str,
    face_limit: u32,
    out_glb: &Path,
) -> Result<Value, String> {
    let key = api_key.trim();
    if key.is_empty() {
        return Err("Tripo OpenAPI v3 key is not configured.".to_string());
    }
    if images.is_empty() && prompt.map(str::trim).is_none_or(str::is_empty) {
        return Err("Tripo OpenAPI v3 requires at least one image or a text prompt.".to_string());
    }
    if let Some(parent) = out_glb.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create Tripo output dir: {e}"))?;
    }

    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(60))
        .build();
    let eff_model = normalize_model(model);

    let (endpoint, payload) = if images.len() >= 2 {
        let mut tokens = Vec::new();
        for img in images.iter().take(4) {
            tokens.push(upload_image_v3(&agent, key, img)?);
        }
        (
            format!("{TRIPO_V3_BASE}/generation/multiview-to-model"),
            build_v3_multiview_payload(&tokens, &eff_model, face_limit),
        )
    } else if images.len() == 1 {
        let tok = upload_image_v3(&agent, key, &images[0])?;
        (
            format!("{TRIPO_V3_BASE}/generation/image-to-model"),
            build_v3_image_payload(&tok, &eff_model, face_limit),
        )
    } else {
        (
            format!("{TRIPO_V3_BASE}/generation/text-to-model"),
            build_v3_text_payload(prompt.unwrap_or(""), &eff_model, face_limit),
        )
    };

    let submit_resp = agent
        .post(&endpoint)
        .set("Authorization", &format!("Bearer {key}"))
        .set("Content-Type", "application/json")
        .send_json(payload)
        .map_err(|e| format_ureq_err(e, "Tripo v3 task submit", key))?;
    let submit_val = read_ureq_response(submit_resp, key)?;
    if let Some(code) = submit_val.get("code").and_then(Value::as_i64) {
        if code != 0 {
            let msg = submit_val.get("message").and_then(Value::as_str).unwrap_or("submit failed");
            return Err(scrub_error(&format!("Tripo v3 submit error ({code}): {msg}"), key));
        }
    }
    let task_id = submit_val["data"]["task_id"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| scrub_error(&format!("Tripo v3 submit returned no task_id: {submit_val}"), key))?
        .to_string();

    let poll_url = format!("{TRIPO_V3_BASE}/tasks/{task_id}");
    let deadline = Instant::now() + Duration::from_secs(240);
    let model_url = loop {
        let poll_resp = agent
            .get(&poll_url)
            .set("Authorization", &format!("Bearer {key}"))
            .call()
            .map_err(|e| format_ureq_err(e, "Tripo v3 task poll", key))?;
        let poll_val = read_ureq_response(poll_resp, key)?;
        let data = &poll_val["data"];
        let status = data["status"].as_str().unwrap_or("");
        if status.eq_ignore_ascii_case("success") {
            let url = data["output"]["model_url"]
                .as_str()
                .or_else(|| data["output"]["pbr_model"].as_str())
                .or_else(|| data["output"]["model"].as_str())
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .ok_or_else(|| scrub_error(&format!("Tripo task {task_id} succeeded without model_url"), key))?;
            break url.to_string();
        }
        if matches!(
            status.to_ascii_lowercase().as_str(),
            "failed" | "cancelled" | "banned" | "expired"
        ) {
            let reason = data["message"]
                .as_str()
                .or_else(|| poll_val["message"].as_str())
                .unwrap_or("unknown failure");
            return Err(scrub_error(&format!("Tripo task {task_id} {status}: {reason}"), key));
        }
        if Instant::now() >= deadline {
            return Err(format!("Tripo task {task_id} timed out after 240s (status={status})"));
        }
        std::thread::sleep(Duration::from_secs(2));
    };

    let dl_resp = agent
        .get(&model_url)
        .call()
        .map_err(|e| format_ureq_err(e, "Tripo GLB download", key))?;
    let mut bytes = Vec::new();
    dl_resp
        .into_reader()
        .take(128 * 1024 * 1024)
        .read_to_end(&mut bytes)
        .map_err(|e| scrub_error(&format!("read downloaded GLB: {e}"), key))?;
    if bytes.len() < 16 {
        return Err("Tripo returned an empty GLB payload".to_string());
    }
    let tmp = out_glb.with_extension("glb.tmp");
    std::fs::write(&tmp, &bytes).map_err(|e| format!("write temp GLB: {e}"))?;
    std::fs::rename(&tmp, out_glb).map_err(|e| format!("commit Tripo GLB: {e}"))?;

    Ok(json!({
        "ok": true,
        "provider": "tripo_api",
        "model": eff_model,
        "task_id": task_id,
        "glb_path": out_glb.to_string_lossy().to_string(),
        "bytes": bytes.len(),
        "images_used": images.len(),
    }))
}

/// Dispatch 3D generation to the selected Tripo lane (`tripo_studio` default via shared Camoufox, or `tripo_api`).
pub fn generate_to_glb(
    provider: &str,
    store: Option<&SecretStore>,
    images: &[PathBuf],
    prompt: Option<&str>,
    model: &str,
    face_limit: u32,
    out_glb: &Path,
) -> Result<Value, String> {
    match provider.trim() {
        "" | "tripo" | "tripo_studio" | "tripo-studio" => {
            crate::camoufox_browser::run_tripo_studio_generate(images, prompt, out_glb, 240)
        }
        "tripo_api" | "tripo-api" => {
            let key = resolve_tripo_api_key(store).ok_or_else(|| {
                "Tripo OpenAPI v3 selected, but no Tripo API key is configured (set one in Settings -> 3D Model Generation, or switch back to Tripo Studio shared browser).".to_string()
            })?;
            generate_via_tripo_api(&key, images, prompt, model, face_limit, out_glb)
        }
        other => Err(format!(
            "Unsupported Tripo 3D provider '{other}' (expected 'tripo_studio' or 'tripo_api')."
        )),
    }
}

fn probe_tripo_api_auth(api_key: &str) -> (bool, String) {
    let key = api_key.trim();
    if key.is_empty() {
        return (false, "No Tripo OpenAPI v3 key configured.".to_string());
    }
    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(12))
        .build();
    let balance_url = format!("{TRIPO_V3_BASE}/user/balance");
    match agent
        .get(&balance_url)
        .set("Authorization", &format!("Bearer {key}"))
        .call()
    {
        Ok(resp) => {
            let val = read_ureq_response(resp, key).unwrap_or_else(|_| json!({}));
            if let Some(bal) = val["data"]["balance"].as_f64().or_else(|| val["data"]["balance"].as_i64().map(|n| n as f64)) {
                (true, format!("Tripo OpenAPI v3 key verified (balance: {bal})."))
            } else {
                (true, "Tripo OpenAPI v3 key verified.".to_string())
            }
        }
        Err(ureq::Error::Status(401 | 403, _)) => (
            false,
            "Tripo OpenAPI v3 rejected the configured key (401/403).".to_string(),
        ),
        Err(ureq::Error::Status(404, _)) => {
            // Fallback probe: hitting an invalid task ID with a valid Bearer header returns 404/code!=auth rather than 401.
            let task_url = format!("{TRIPO_V3_BASE}/tasks/00000000-0000-0000-0000-000000000000");
            match agent
                .get(&task_url)
                .set("Authorization", &format!("Bearer {key}"))
                .call()
            {
                Ok(_) => (true, "Tripo OpenAPI v3 endpoint reachable and key accepted.".to_string()),
                Err(ureq::Error::Status(401 | 403, _)) => (
                    false,
                    "Tripo OpenAPI v3 rejected the configured key (401/403).".to_string(),
                ),
                Err(ureq::Error::Status(400 | 404, _)) => (
                    true,
                    "Tripo OpenAPI v3 key accepted cleanly by openapi.tripo3d.ai/v3.".to_string(),
                ),
                Err(e) => (false, format_ureq_err(e, "Tripo OpenAPI v3 check", key)),
            }
        }
        Err(e) => (false, format_ureq_err(e, "Tripo OpenAPI v3 check", key)),
    }
}

/// Inspect Tripo + Free Blender MCP status (live connection check optional).
pub fn tripo_status(
    provider: &str,
    model: &str,
    store: Option<&SecretStore>,
    override_api_key: Option<&str>,
    run_live_probe: bool,
) -> Value {
    let eff_provider = if is_valid_provider(provider) {
        provider.trim()
    } else {
        DEFAULT_MODEL3D_PROVIDER
    };
    let eff_model = normalize_model(model);
    let saved_key = resolve_tripo_api_key(store);
    let probe_key = override_api_key
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(ToString::to_string)
        .or_else(|| saved_key.clone());

    let camoufox = crate::camoufox_browser::browser_status(
        run_live_probe && eff_provider == "tripo_studio",
    );
    let blender_mcp_available = crate::tool_adapters::resolve_cli_binary("blender-mcp").is_some();
    let blender_available = std::env::var_os("OPENRO_BLENDER_BIN")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/usr/bin/blender"))
        .is_file()
        || crate::tool_adapters::resolve_cli_binary("blender").is_some();

    let mut passed = false;
    let mut detail = String::new();

    if run_live_probe {
        match eff_provider {
            "tripo_studio" => {
                if camoufox["camoufox_installed"].as_bool() != Some(true) {
                    detail = "Embedded Camoufox Python runtime not found.".to_string();
                } else if camoufox["login_window_open"].as_bool() == Some(true) {
                    detail = "Sign-in window is currently open; close it once logged in to test headless session.".to_string();
                } else if camoufox["tripo_studio"]["authenticated"].as_bool() == Some(true) {
                    passed = true;
                    detail = camoufox["tripo_studio"]["message"]
                        .as_str()
                        .unwrap_or("Signed in to Tripo Studio on shared headless Camoufox.")
                        .to_string();
                } else {
                    detail = camoufox["tripo_studio"]["message"]
                        .as_str()
                        .unwrap_or("Not signed in to Tripo Studio yet. Click Shared Browser -> Tripo Studio to log in once.")
                        .to_string();
                }
            }
            "tripo_api" => {
                if let Some(k) = probe_key.as_deref() {
                    let (ok, msg) = probe_tripo_api_auth(k);
                    passed = ok;
                    detail = msg;
                } else {
                    detail = "No Tripo OpenAPI v3 key saved yet.".to_string();
                }
            }
            "blender_mcp" => {
                passed = blender_available && blender_mcp_available;
                detail = if passed {
                    "Free Blender MCP + headless Blender + canonical R6 references ready.".to_string()
                } else if blender_available {
                    "Blender installed; install `blender-mcp` (`uv tool install blender-mcp`) for MCP bridge, or use headless Blender skills directly.".to_string()
                } else {
                    "Blender binary not found on PATH.".to_string()
                };
            }
            _ => {}
        }
    }

    json!({
        "ok": true,
        "provider": eff_provider,
        "model": eff_model,
        "available_models": VALID_TRIPO_MODELS,
        "has_tripo_api_key": saved_key.is_some(),
        "tripo_api_key_masked": saved_key.as_deref().map(secrets::mask),
        "camoufox": camoufox,
        "blender_available": blender_available,
        "blender_mcp_available": blender_mcp_available,
        "passed": passed,
        "detail": detail,
    })
}

/// Canonical R6 3D base meshes + 2D character/mannequin reference images shipped with Open-Ro.
pub fn r6_reference_context(repo_root: &Path) -> Value {
    let ref_dir = repo_root.join("assets").join("r6_reference");
    let mut base_meshes = Vec::new();
    for name in [
        "head.mesh",
        "torso.mesh",
        "leftarm.mesh",
        "rightarm.mesh",
        "leftleg.mesh",
        "rightleg.mesh",
    ] {
        let p = ref_dir.join(name);
        if p.is_file() {
            base_meshes.push(format!("assets/r6_reference/{name}"));
        }
    }
    let mannequin_image = ref_dir
        .join("r6_base_mannequin_ref.png")
        .is_file()
        .then(|| "assets/r6_reference/r6_base_mannequin_ref.png".to_string());

    let mut kit_reference_images = Vec::new();
    let kits_dir = repo_root.join("assets").join("r6_kits");
    if let Ok(entries) = std::fs::read_dir(&kits_dir) {
        let mut dirs: Vec<PathBuf> = entries
            .filter_map(|e| e.ok().map(|x| x.path()))
            .filter(|p| p.is_dir())
            .collect();
        dirs.sort();
        for kit in dirs {
            let Some(kit_id) = kit.file_name().and_then(|s| s.to_str()) else {
                continue;
            };
            let qa_dir = kit.join("qa");
            for suffix in [
                "studio_front_back.png",
                "turnaround_1536x512.png",
                "showcase_grade_5.png",
            ] {
                let fname = format!("{kit_id}_{suffix}");
                if qa_dir.join(&fname).is_file() {
                    kit_reference_images.push(json!({
                        "kitId": kit_id,
                        "path": format!("assets/r6_kits/{kit_id}/qa/{fname}"),
                        "previewUrl": format!("/api/studio/r6-kits/{kit_id}/preview/{fname}"),
                    }));
                }
            }
        }
    }

    json!({
        "ok": true,
        "robloxStylizationDefaults": {
            "scale": "1 Blender unit = 1 Roblox stud",
            "forwardAxis": "-Z",
            "upAxis": "+Y",
            "groundPivot": "min.Y == 0 for props/architecture",
            "materialProfile": "stylized satin/matte PBR roughness 0.62-0.85, zero foil blowout",
            "exportFormats": [".mesh v2.00", ".glb", "SurfaceAppearance"],
            "blenderMcp": "blender-mcp-oss"
        },
        "r6BaseMeshes": base_meshes,
        "r6MannequinImage": mannequin_image,
        "characterReferenceImages": kit_reference_images,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn v3_payload_builders_match_tripo_v3_contract() {
        let img = build_v3_image_payload("tok_123", "v3.1-20260211", 5000);
        assert_eq!(img["input"]["file_token"], json!("tok_123"));
        assert_eq!(img["model"], json!("v3.1-20260211"));
        assert_eq!(img["pbr"], json!(true));
        assert_eq!(img["face_limit"], json!(5000));

        let mv = build_v3_multiview_payload(
            &["f1".into(), "l1".into(), "b1".into()],
            "P2-20260801",
            4000,
        );
        assert_eq!(mv["model"], json!("P2-20260801"));
        assert_eq!(mv["files"].as_array().unwrap().len(), 3);
        assert_eq!(mv["files"][0]["file_token"], json!("f1"));

        let txt = build_v3_text_payload("stylized cyber katana", "", 3500);
        assert_eq!(txt["prompt"], json!("stylized cyber katana"));
        assert_eq!(txt["model"], json!(DEFAULT_TRIPO_MODEL));
    }

    #[test]
    fn scrub_error_hides_tripo_api_key() {
        let leaked = "Authorization Bearer tsk_super_secret_token_999 failed";
        let clean = scrub_error(leaked, "tsk_super_secret_token_999");
        assert!(!clean.contains("tsk_super_secret_token_999"), "{clean}");
        assert!(clean.contains("••••"), "{clean}");
    }

    #[test]
    fn valid_providers_and_r6_references_resolve() {
        assert!(is_valid_provider("tripo_studio"));
        assert!(is_valid_provider("tripo_api"));
        assert!(is_valid_provider("blender_mcp"));
        assert!(!is_valid_provider("hunyuan3d2_rocm"));

        let root = crate::r6_craft::resolve_repo_root();
        let refs = r6_reference_context(&root);
        assert_eq!(refs["ok"], json!(true));
        let meshes = refs["r6BaseMeshes"].as_array().unwrap();
        assert!(meshes.iter().any(|m| m.as_str() == Some("assets/r6_reference/torso.mesh")));
        assert_eq!(
            refs["r6MannequinImage"],
            json!("assets/r6_reference/r6_base_mannequin_ref.png")
        );
    }
}
