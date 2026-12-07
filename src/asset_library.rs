//! Unified Free Asset Library for OpenRO.
//!
//! Aggregates zero-cost, legal asset sources with graceful offline degradation:
//! - Local project & user `.rbxm` / `.rbxmx` / `.rbxlx` / `.glb` / `.obj` / art / audio indexer
//! - Polyfork (`https://polyfork.dev/api/assets`, 3,781+ CC BY 4.0 low-poly GLB kits)
//! - Roblox Creator Store (`https://apis.roblox.com/toolbox-service/v2/assets:search`, free models, scripts stripped on Studio import)
//! - Procedural Glossy Roblox UI Icons (20 game glyphs x 7 palettes -> 256x256 PNG under `art/ui/icons/`)
//! - Curated offline CC0 / CC-BY 3D & UI packs (Kenney, Quaternius, KayKit, Fonticons, Game-icons) + PolyHaven bridge

use crate::opencloud::sha256_hex;
use crate::png_io::encode_rgba;
use crate::projects::{parse_prefab_xml_items, parse_rbxm_binary, ImportedNode};
use crate::studio_plugin::StudioPluginBridge;
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, HashMap};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const MAX_REMOTE_BYTES: usize = 16 * 1024 * 1024;
const CACHE_TTL_SECS: u64 = 6 * 3600;
const USER_AGENT: &str = "OpenRO/1.53";

const ALLOWED_REMOTE_HOSTS: &[&str] = &[
    "polyfork.dev",
    "apis.roblox.com",
    "thumbnails.roblox.com",
    "api.polyhaven.com",
    "cdn.polyhaven.com",
    "kenney.nl",
    "raw.githubusercontent.com",
];

pub const GLOSSY_GLYPHS: &[&str] = &[
    "sword", "coin", "gem", "egg", "star", "crown", "shield", "heart", "trophy", "pet", "bolt",
    "lock", "chest", "bag", "shop", "potion", "wing", "fire", "skull", "gear", "scroll", "key",
    "clover", "moon",
];

pub const GLOSSY_PALETTES: &[&str] = &[
    "gold", "ruby", "emerald", "sapphire", "violet", "amber", "obsidian", "pink", "cyan", "lime",
    "steel", "bronze", "ice",
];

#[derive(Clone, Copy)]
struct Cc0PackEntry {
    id: &'static str,
    title: &'static str,
    creator: &'static str,
    license: &'static str,
    kind: &'static str,
    asset_count: u32,
    url: &'static str,
    tags: &'static [&'static str],
    summary: &'static str,
}

static CC0_PACK_CATALOG: &[Cc0PackEntry] = &[
    Cc0PackEntry {
        id: "kenney-nature-kit",
        title: "Kenney Nature Kit",
        creator: "Kenney",
        license: "CC0",
        kind: "3d",
        asset_count: 330,
        url: "https://kenney.nl/assets/nature-kit",
        tags: &["nature", "trees", "rocks", "grass", "environment", "lowpoly"],
        summary: "330 modular low-poly trees, rocks, cliffs, and foliage props.",
    },
    Cc0PackEntry {
        id: "kenney-city-kit-commercial",
        title: "Kenney City Kit (Commercial)",
        creator: "Kenney",
        license: "CC0",
        kind: "3d",
        asset_count: 110,
        url: "https://kenney.nl/assets/city-kit-commercial",
        tags: &["city", "buildings", "shops", "skyscrapers", "urban"],
        summary: "110 stylized city storefronts, office towers, and street props.",
    },
    Cc0PackEntry {
        id: "kenney-platformer-kit",
        title: "Kenney Platformer Kit",
        creator: "Kenney",
        license: "CC0",
        kind: "3d",
        asset_count: 140,
        url: "https://kenney.nl/assets/platformer-kit",
        tags: &["obby", "platformer", "coins", "crates", "flags", "obstacles"],
        summary: "140 obby and platformer blocks, hazards, coins, and checkpoints.",
    },
    Cc0PackEntry {
        id: "kenney-fantasy-town",
        title: "Kenney Fantasy Town Kit",
        creator: "Kenney",
        license: "CC0",
        kind: "3d",
        asset_count: 180,
        url: "https://kenney.nl/assets/fantasy-town-kit",
        tags: &["fantasy", "medieval", "houses", "tavern", "market", "rpg"],
        summary: "180 modular medieval village buildings, carts, and market stalls.",
    },
    Cc0PackEntry {
        id: "kenney-game-icons",
        title: "Kenney Game Icons",
        creator: "Kenney",
        license: "CC0",
        kind: "ui",
        asset_count: 100,
        url: "https://kenney.nl/assets/game-icons",
        tags: &["ui", "icons", "hud", "buttons", "badges"],
        summary: "100 clean vector/PNG HUD and menu icons for games.",
    },
    Cc0PackEntry {
        id: "kenney-particle-pack",
        title: "Kenney Particle Pack",
        creator: "Kenney",
        license: "CC0",
        kind: "vfx",
        asset_count: 80,
        url: "https://kenney.nl/assets/particle-pack",
        tags: &["vfx", "particles", "sparks", "smoke", "magic", "flipbook"],
        summary: "80 crisp sprite particle textures ready for ParticleEmitter.",
    },
    Cc0PackEntry {
        id: "quaternius-ultimate-animals",
        title: "Quaternius Ultimate Animated Animals",
        creator: "Quaternius",
        license: "CC0",
        kind: "3d",
        asset_count: 65,
        url: "https://quaternius.com/packs/ultimateanimatedanimals.html",
        tags: &["animals", "pets", "rigged", "animated", "zoo", "simulator"],
        summary: "Rigged & animated low-poly animals ideal for pets and wildlife.",
    },
    Cc0PackEntry {
        id: "quaternius-ultimate-monsters",
        title: "Quaternius Ultimate Monsters",
        creator: "Quaternius",
        license: "CC0",
        kind: "3d",
        asset_count: 48,
        url: "https://quaternius.com/packs/ultimatemonsters.html",
        tags: &["monsters", "bosses", "enemies", "rigged", "animated", "rpg"],
        summary: "Rigged fantasy monsters and bosses with idle/attack animations.",
    },
    Cc0PackEntry {
        id: "kaykit-dungeon-remastered",
        title: "KayKit Dungeon Remastered",
        creator: "Kay Lousberg",
        license: "CC0",
        kind: "3d",
        asset_count: 200,
        url: "https://kaylousberg.com/game-assets/dungeon",
        tags: &["dungeon", "chests", "weapons", "props", "stylized", "rpg"],
        summary: "200 stylized dungeon props, chests, torches, pillars, and crates.",
    },
    Cc0PackEntry {
        id: "kaykit-city-builder",
        title: "KayKit City Builder Bits",
        creator: "Kay Lousberg",
        license: "CC0",
        kind: "3d",
        asset_count: 90,
        url: "https://kaylousberg.com/game-assets/city-builder",
        tags: &["city", "tycoon", "roads", "buildings", "stylized"],
        summary: "90 stylized city-builder and tycoon map buildings and roads.",
    },
    Cc0PackEntry {
        id: "fonticons-free",
        title: "Fonticons / Font Awesome Free",
        creator: "Fonticons",
        license: "CC BY 4.0",
        kind: "ui",
        asset_count: 2050,
        url: "https://fontawesome.com/icons",
        tags: &["ui", "icons", "svg", "hud", "glossy"],
        summary: "2,050+ clean UI glyphs compatible with glossy simulator badges.",
    },
    Cc0PackEntry {
        id: "game-icons-net",
        title: "Game-icons.net RPG & Ability Icons",
        creator: "Game-icons contributors",
        license: "CC BY 3.0",
        kind: "ui",
        asset_count: 4100,
        url: "https://game-icons.net/",
        tags: &["ui", "icons", "abilities", "weapons", "potions", "rpg", "anime"],
        summary: "4,100+ crisp game skill, weapon, potion, and loot SVG icons.",
    },
];

// ---------------------------------------------------------------------------
// Validation, HTTP & Cache Helpers
// ---------------------------------------------------------------------------

pub fn valid_slug(raw: &str, max_len: usize) -> Result<String, String> {
    let trimmed = raw.trim();
    if trimmed.is_empty()
        || trimmed.len() > max_len
        || !trimmed
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
    {
        return Err(format!("invalid asset identifier '{raw}'"));
    }
    Ok(trimmed.to_string())
}

fn sanitize_file_stem(raw: &str, fallback: &str) -> String {
    let mut out = String::new();
    for ch in raw.trim().chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(ch.to_ascii_lowercase());
        } else if (ch == '_' || ch == '-' || ch == ' ') && !out.ends_with('_') {
            out.push('_');
        }
    }
    let trimmed = out.trim_matches('_').to_string();
    if trimmed.is_empty() {
        fallback.to_string()
    } else {
        trimmed.chars().take(64).collect()
    }
}

pub fn ensure_https_host(url: &str, allowed_hosts: &[&str]) -> Result<String, String> {
    let trimmed = url.trim();
    let rest = trimmed
        .strip_prefix("https://")
        .ok_or_else(|| format!("refused non-HTTPS URL '{trimmed}'"))?;
    let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
    if authority.is_empty() || authority.contains('@') {
        return Err(format!("invalid authority in URL '{trimmed}'"));
    }
    let host = authority
        .split(':')
        .next()
        .unwrap_or("")
        .trim_end_matches('.')
        .to_ascii_lowercase();
    if host.is_empty() || !allowed_hosts.iter().any(|h| h.eq_ignore_ascii_case(&host)) {
        return Err(format!("host '{host}' is not in the asset library HTTPS allowlist"));
    }
    Ok(host)
}

fn percent_encode(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~') {
            out.push(b as char);
        } else if b == b' ' {
            out.push_str("%20");
        } else {
            out.push_str(&format!("%{b:02X}"));
        }
    }
    out
}

fn http_agent() -> ureq::Agent {
    ureq::AgentBuilder::new()
        .timeout_connect(Duration::from_secs(10))
        .timeout(Duration::from_secs(20))
        .user_agent(USER_AGENT)
        .redirects(3)
        .build()
}

fn fetch_bytes_allowlisted(url: &str, allowed_hosts: &[&str]) -> Result<Vec<u8>, String> {
    ensure_https_host(url, allowed_hosts)?;
    let resp = http_agent()
        .get(url)
        .call()
        .map_err(|e| format!("HTTP request failed for {url}: {e}"))?;
    let final_url = resp.get_url().to_string();
    ensure_https_host(&final_url, allowed_hosts)?;
    let mut buf = Vec::new();
    resp.into_reader()
        .take((MAX_REMOTE_BYTES + 1) as u64)
        .read_to_end(&mut buf)
        .map_err(|e| format!("read response from {url}: {e}"))?;
    if buf.len() > MAX_REMOTE_BYTES {
        return Err(format!("remote payload from {url} exceeds 16 MiB cap"));
    }
    Ok(buf)
}

fn fetch_json_cached(
    data_dir: &Path,
    source: &str,
    url: &str,
    allowed_hosts: &[&str],
) -> Result<Value, String> {
    let key = sha256_hex(url.as_bytes());
    let cache_dir = data_dir.join("asset-library-cache").join(source);
    let cache_path = cache_dir.join(format!("{key}.json"));
    if let Ok(meta) = std::fs::metadata(&cache_path) {
        if let Ok(modified) = meta.modified() {
            if let Ok(age) = SystemTime::now().duration_since(modified) {
                if age.as_secs() <= CACHE_TTL_SECS {
                    if let Ok(raw) = std::fs::read_to_string(&cache_path) {
                        if let Ok(parsed) = serde_json::from_str::<Value>(&raw) {
                            return Ok(parsed);
                        }
                    }
                }
            }
        }
    }
    let bytes = fetch_bytes_allowlisted(url, allowed_hosts)?;
    let parsed: Value = serde_json::from_slice(&bytes)
        .map_err(|e| format!("invalid JSON from {source}: {e}"))?;
    if std::fs::create_dir_all(&cache_dir).is_ok() {
        let _ = write_json_atomic(&cache_path, &parsed);
    }
    Ok(parsed)
}

fn write_bytes_atomic(path: &Path, bytes: &[u8]) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create dir: {e}"))?;
    }
    let tmp = path.with_extension(format!(
        "tmp.{}.{}",
        std::process::id(),
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0)
    ));
    std::fs::write(&tmp, bytes).map_err(|e| format!("write temp file: {e}"))?;
    std::fs::rename(&tmp, path).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("rename file: {e}")
    })
}

fn write_json_atomic(path: &Path, val: &Value) -> Result<(), String> {
    let text = serde_json::to_string_pretty(val).map_err(|e| format!("serialize JSON: {e}"))?;
    write_bytes_atomic(path, format!("{text}\n").as_bytes())
}

fn is_png_bytes(bytes: &[u8]) -> bool {
    bytes.len() >= 8 && &bytes[..8] == b"\x89PNG\r\n\x1a\n"
}

// ---------------------------------------------------------------------------
// Backend A: Polyfork (CC BY 4.0 low-poly kits)
// ---------------------------------------------------------------------------

pub(crate) fn normalize_polyfork_search_items(payload: &Value) -> Vec<Value> {
    let Some(arr) = payload.get("assets").and_then(Value::as_array) else {
        return Vec::new();
    };
    arr.iter()
        .filter(|item| {
            item.get("free").and_then(Value::as_bool).unwrap_or(false)
                || item.get("plan").and_then(Value::as_str) == Some("free")
        })
        .map(|item| {
            let id = item.get("id").and_then(Value::as_str).unwrap_or("").to_string();
            let title = item
                .get("title")
                .and_then(Value::as_str)
                .unwrap_or(&id)
                .to_string();
            let class = item.get("class").and_then(Value::as_str).unwrap_or("prop");
            let triangles = item.get("triangles").and_then(Value::as_u64).unwrap_or(0);
            let kit = item.get("kit").and_then(Value::as_str).unwrap_or("");
            let has_rig = item.get("has_rig").and_then(Value::as_bool).unwrap_or(false);
            let has_ik = item.get("has_ik").and_then(Value::as_bool).unwrap_or(false);
            let preview_url = item
                .get("thumbnail")
                .and_then(Value::as_str)
                .filter(|u| ensure_https_host(u, ALLOWED_REMOTE_HOSTS).is_ok())
                .map(str::to_string);
            let download_url = item
                .get("preview_glb")
                .and_then(Value::as_str)
                .filter(|u| ensure_https_host(u, ALLOWED_REMOTE_HOSTS).is_ok())
                .map(str::to_string)
                .unwrap_or_else(|| format!("https://polyfork.dev/cdn/{id}-preview.glb"));
            let mut tags = vec![class.to_string()];
            if !kit.is_empty() {
                tags.push(kit.to_string());
            }
            if has_rig {
                tags.push("rigged".to_string());
            }
            if has_ik {
                tags.push("ik".to_string());
            }
            json!({
                "id": id,
                "source": "polyfork",
                "title": title,
                "kind": "3d",
                "license": "CC BY 4.0",
                "attribution": "Polyfork (polyfork.dev)",
                "free": true,
                "triangles": triangles,
                "kit": kit,
                "has_rig": has_rig,
                "has_ik": has_ik,
                "preview_url": preview_url,
                "download_url": download_url,
                "page_url": item.get("page").and_then(Value::as_str),
                "tags": tags,
                "palette": [],
                "stud_bounds": Value::Null,
                "script_count": 0,
                "safe": true,
                "summary": format!("Low-poly {class} ({triangles} tris) from Polyfork kit '{kit}'."),
            })
        })
        .collect()
}

pub fn search_polyfork(
    data_dir: &Path,
    query: &str,
    kit: Option<&str>,
    class: Option<&str>,
    limit: usize,
) -> Result<Value, String> {
    let per_page = limit.clamp(1, 50);
    let mut url = format!(
        "https://polyfork.dev/api/assets?q={}&free=1&per_page={per_page}",
        percent_encode(query.trim())
    );
    if let Some(k) = kit.map(str::trim).filter(|s| !s.is_empty()) {
        url.push_str(&format!("&kit={}", percent_encode(k)));
    }
    if let Some(c) = class.map(str::trim).filter(|s| !s.is_empty()) {
        url.push_str(&format!("&class={}", percent_encode(c)));
    }
    let payload = fetch_json_cached(data_dir, "polyfork", &url, ALLOWED_REMOTE_HOSTS)?;
    let items = normalize_polyfork_search_items(&payload);
    Ok(json!({
        "ok": true,
        "source": "polyfork",
        "total": payload.get("total").and_then(Value::as_u64).unwrap_or(items.len() as u64),
        "items": items,
    }))
}

pub fn import_polyfork(
    data_dir: &Path,
    project_dir: &Path,
    asset_id: &str,
    name_opt: Option<&str>,
) -> Result<Value, String> {
    let id = valid_slug(asset_id, 96)?;
    let meta_url = format!("https://polyfork.dev/api/assets/{id}");
    let meta = fetch_json_cached(data_dir, "polyfork", &meta_url, ALLOWED_REMOTE_HOSTS)?;
    let is_free = meta.get("free").and_then(Value::as_bool).unwrap_or(false)
        || meta.get("plan").and_then(Value::as_str) == Some("free");
    if !is_free {
        return Err(format!("Polyfork asset '{id}' is not marked free."));
    }
    let glb_url = meta
        .get("preview_glb")
        .and_then(Value::as_str)
        .filter(|u| ensure_https_host(u, ALLOWED_REMOTE_HOSTS).is_ok())
        .map(str::to_string)
        .unwrap_or_else(|| format!("https://polyfork.dev/cdn/{id}-preview.glb"));

    let glb_bytes = fetch_bytes_allowlisted(&glb_url, ALLOWED_REMOTE_HOSTS)?;
    if glb_bytes.len() < 12 || &glb_bytes[..4] != b"glTF" {
        return Err(format!("Polyfork download for '{id}' is not a valid binary .glb"));
    }

    let slug = sanitize_file_stem(name_opt.unwrap_or(&id), &id);
    let mesh_rel = format!("assets/meshes/polyfork_{slug}.glb");
    let mesh_path = project_dir.join(&mesh_rel);
    write_bytes_atomic(&mesh_path, &glb_bytes)?;

    let mut preview_rel: Option<String> = None;
    if let Some(thumb) = meta.get("thumbnail").and_then(Value::as_str) {
        if ensure_https_host(thumb, ALLOWED_REMOTE_HOSTS).is_ok() {
            if let Ok(png_bytes) = fetch_bytes_allowlisted(thumb, ALLOWED_REMOTE_HOSTS) {
                if is_png_bytes(&png_bytes) {
                    let p_rel = format!("art/previews/polyfork_{slug}.png");
                    write_bytes_atomic(&project_dir.join(&p_rel), &png_bytes)?;
                    preview_rel = Some(p_rel);
                }
            }
        }
    }

    let attr_rel = format!("assets/meshes/polyfork_{slug}.attribution.json");
    let title = meta.get("title").and_then(Value::as_str).unwrap_or(&id);
    let inspected = inspect_glb_bytes(&glb_bytes, &mesh_rel);
    write_json_atomic(
        &project_dir.join(&attr_rel),
        &json!({
            "source": "polyfork",
            "asset_id": id,
            "title": title,
            "license": "CC BY 4.0",
            "attribution": "Polyfork (https://polyfork.dev)",
            "kit": meta.get("kit").and_then(Value::as_str),
            "mesh_path": mesh_rel,
            "metadata": inspected,
        }),
    )?;

    Ok(json!({
        "ok": true,
        "source": "polyfork",
        "asset_id": id,
        "title": title,
        "license": "CC BY 4.0",
        "mesh_path": mesh_rel,
        "preview_path": preview_rel,
        "attribution_path": attr_rel,
        "metadata": inspected,
    }))
}

// ---------------------------------------------------------------------------
// Backend B: Roblox Creator Store (free public search + Studio safe import)
// ---------------------------------------------------------------------------

pub(crate) fn normalize_creator_store_items(
    payload: &Value,
    thumbs: &HashMap<u64, String>,
    kind_label: &str,
) -> Vec<Value> {
    let Some(arr) = payload.get("creatorStoreAssets").and_then(Value::as_array) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for entry in arr {
        let price = entry
            .pointer("/creatorStoreProduct/purchasePrice/quantity/significand")
            .and_then(Value::as_i64)
            .unwrap_or(0);
        if price > 0 {
            continue;
        }
        let Some(asset) = entry.get("asset") else {
            continue;
        };
        let Some(id) = asset.get("id").and_then(Value::as_u64) else {
            continue;
        };
        let name = asset.get("name").and_then(Value::as_str).unwrap_or("Model");
        let creator_name = entry
            .pointer("/creator/name")
            .and_then(Value::as_str)
            .unwrap_or("Roblox Creator");
        let verified = entry
            .pointer("/creator/verified")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let triangles = asset
            .pointer("/objectMeshSummary/triangles")
            .and_then(Value::as_u64)
            .unwrap_or(0);
        let has_scripts = asset
            .get("hasScripts")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let script_count = asset
            .get("scriptCount")
            .and_then(Value::as_u64)
            .unwrap_or(0);
        let vote_pct = entry
            .pointer("/voting/upVotePercent")
            .and_then(Value::as_u64);
        let preview_url = thumbs.get(&id).cloned();
        let cat = asset
            .get("categoryPath")
            .and_then(Value::as_str)
            .unwrap_or("");
        let mut tags = vec!["roblox".to_string(), kind_label.to_string()];
        if !cat.is_empty() {
            tags.push(cat.to_string());
        }
        if has_scripts || script_count > 0 {
            tags.push("scripts-stripped".to_string());
        }
        out.push(json!({
            "id": id.to_string(),
            "asset_id_num": id,
            "source": "creator_store",
            "title": name,
            "kind": kind_label,
            "license": "Free on Roblox",
            "attribution": format!("By {creator_name}"),
            "creator_verified": verified,
            "free": true,
            "triangles": triangles,
            "vote_pct": vote_pct,
            "has_scripts": has_scripts,
            "script_count": script_count,
            "instance_counts": asset.get("instanceCounts").cloned().unwrap_or_else(|| json!({})),
            "preview_url": preview_url,
            "tags": tags,
            "palette": [],
            "stud_bounds": Value::Null,
            "safe": true,
            "safe_note": "Scripts are automatically stripped on Studio import.",
            "summary": format!(
                "{name} by {creator_name} ({triangles} tris; {script_count} script(s) stripped on import)."
            ),
        }));
    }
    out
}

pub fn search_creator_store(
    data_dir: &Path,
    query: &str,
    category: Option<&str>,
    limit: usize,
) -> Result<Value, String> {
    let page_size = limit.clamp(1, 30);
    let cat = match category.unwrap_or("Model").trim().to_ascii_lowercase().as_str() {
        "audio" => "Audio",
        "meshpart" | "mesh" => "MeshPart",
        "decal" | "image" => "Decal",
        _ => "Model",
    };
    let kind_label = match cat {
        "Audio" => "audio",
        "Decal" => "ui",
        _ => "3d",
    };
    let url = format!(
        "https://apis.roblox.com/toolbox-service/v2/assets:search?searchCategoryType={cat}&query={}&maxPageSize={page_size}",
        percent_encode(query.trim())
    );
    let payload = fetch_json_cached(data_dir, "creator_store", &url, ALLOWED_REMOTE_HOSTS)?;
    let ids: Vec<String> = payload
        .get("creatorStoreAssets")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(|e| e.pointer("/asset/id").and_then(Value::as_u64))
                .map(|id| id.to_string())
                .collect()
        })
        .unwrap_or_default();

    let mut thumb_map: HashMap<u64, String> = HashMap::new();
    if !ids.is_empty() {
        let thumb_url = format!(
            "https://thumbnails.roblox.com/v1/assets?assetIds={}&size=420x420&format=Png&isCircular=false",
            ids.join(",")
        );
        if let Ok(tjson) = fetch_json_cached(data_dir, "creator_store_thumbs", &thumb_url, ALLOWED_REMOTE_HOSTS) {
            if let Some(arr) = tjson.get("data").and_then(Value::as_array) {
                for row in arr {
                    if let (Some(tid), Some(img)) = (
                        row.get("targetId").and_then(Value::as_u64),
                        row.get("imageUrl").and_then(Value::as_str),
                    ) {
                        if !img.is_empty() {
                            thumb_map.insert(tid, img.to_string());
                        }
                    }
                }
            }
        }
    }

    let items = normalize_creator_store_items(&payload, &thumb_map, kind_label);
    Ok(json!({
        "ok": true,
        "source": "creator_store",
        "total": payload.get("totalResults").and_then(Value::as_u64).unwrap_or(items.len() as u64),
        "items": items,
    }))
}

pub fn safe_creator_store_luau_snippet(asset_id: u64, parent_path: &str, strip_scripts: bool) -> String {
    let safe_parent = parent_path.trim();
    let parent_expr = if safe_parent.is_empty() || safe_parent.eq_ignore_ascii_case("Workspace") {
        "workspace".to_string()
    } else {
        format!("workspace:FindFirstChild({safe_parent:?}) or workspace")
    };
    let strip_block = if strip_scripts {
        "for _, d in ipairs(root:GetDescendants()) do\n\tif d:IsA(\"LuaSourceContainer\") then\n\t\td:Destroy()\n\telseif d:IsA(\"StringValue\") and (string.find(d.Value, \"getfenv\", 1, true) or string.find(d.Value, \"loadstring\", 1, true)) then\n\t\td:Destroy()\n\tend\nend\n"
    } else {
        ""
    };
    format!(
        "-- Safe Creator Store import for rbxassetid://{asset_id}\nlocal InsertService = game:GetService(\"InsertService\")\nlocal ok, loaded = pcall(function() return InsertService:LoadAsset({asset_id}) end)\nlocal root = if ok and loaded then loaded else game:GetObjects(\"rbxassetid://{asset_id}\")[1]\nif root then\n{strip_block}\troot.Parent = {parent_expr}\nend\n"
    )
}

pub fn import_creator_store(
    project_dir: &Path,
    bridge: Option<&Arc<StudioPluginBridge>>,
    asset_id_raw: &str,
    parent_path: &str,
    strip_scripts: bool,
) -> Result<Value, String> {
    let asset_id: u64 = asset_id_raw
        .trim()
        .parse()
        .map_err(|_| format!("Creator Store asset_id must be a positive integer, got '{asset_id_raw}'"))?;
    if asset_id == 0 {
        return Err("Creator Store asset_id must be greater than 0".to_string());
    }
    let clean_parent = if parent_path.trim().is_empty() {
        "Workspace"
    } else {
        parent_path.trim()
    };
    let snippet = safe_creator_store_luau_snippet(asset_id, clean_parent, strip_scripts);
    let receipt_rel = format!(".openro/library-imports/creator_store_{asset_id}.json");
    let receipt = json!({
        "source": "creator_store",
        "asset_id": asset_id,
        "parent": clean_parent,
        "strip_scripts": strip_scripts,
        "luau_snippet": snippet,
    });
    write_json_atomic(&project_dir.join(&receipt_rel), &receipt)?;

    if let Some(b) = bridge {
        if b.is_connected() {
            let res = b.execute_command(
                "insert_creator_store_model",
                json!({
                    "asset_id": asset_id,
                    "parent": clean_parent,
                    "strip_scripts": strip_scripts,
                }),
                Duration::from_secs(20),
            )?;
            return Ok(json!({
                "ok": true,
                "source": "creator_store",
                "status": "inserted_in_studio",
                "asset_id": asset_id,
                "receipt_path": receipt_rel,
                "studio_result": res,
                "luau_snippet": snippet,
            }));
        }
    }

    Ok(json!({
        "ok": true,
        "source": "creator_store",
        "status": "queued_for_studio",
        "asset_id": asset_id,
        "receipt_path": receipt_rel,
        "luau_snippet": snippet,
        "note": "Connect Roblox Studio plugin to auto-insert with scripts stripped, or run snippet in Studio.",
    }))
}

// ---------------------------------------------------------------------------
// Backend C: Curated CC0 Packs & Procedural Glossy Roblox UI Icons
// ---------------------------------------------------------------------------

pub fn list_cc0_packs() -> Vec<Value> {
    CC0_PACK_CATALOG
        .iter()
        .map(|p| {
            json!({
                "id": p.id,
                "source": "cc0_packs",
                "title": p.title,
                "kind": p.kind,
                "license": p.license,
                "attribution": format!("By {}", p.creator),
                "free": true,
                "asset_count": p.asset_count,
                "url": p.url,
                "tags": p.tags,
                "summary": p.summary,
                "safe": true,
            })
        })
        .collect()
}

pub fn search_cc0_packs(query: &str, limit: usize) -> Vec<Value> {
    let tokens: Vec<String> = query
        .split(|c: char| !c.is_ascii_alphanumeric())
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    list_cc0_packs()
        .into_iter()
        .filter(|p| {
            if tokens.is_empty() {
                return true;
            }
            let hay = format!(
                "{} {} {} {}",
                p["id"].as_str().unwrap_or("").to_ascii_lowercase(),
                p["title"].as_str().unwrap_or("").to_ascii_lowercase(),
                p["summary"].as_str().unwrap_or("").to_ascii_lowercase(),
                p["tags"]
                    .as_array()
                    .map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join(" "))
                    .unwrap_or_default()
            );
            tokens.iter().all(|t| hay.contains(t.as_str()))
        })
        .take(limit)
        .collect()
}

const PALETTES: &[(&str, [u8; 3], [u8; 3], [u8; 3])] = &[
    // (name, base, accent, ink)
    ("gold", [252, 192, 28], [214, 112, 20], [70, 30, 6]),
    ("ruby", [232, 36, 72], [255, 160, 176], [58, 6, 20]),
    ("emerald", [36, 200, 108], [196, 255, 120], [6, 50, 30]),
    ("sapphire", [48, 128, 252], [150, 232, 255], [10, 18, 72]),
    ("violet", [152, 78, 242], [255, 140, 226], [30, 10, 72]),
    ("amber", [255, 138, 28], [255, 232, 88], [72, 24, 4]),
    ("obsidian", [64, 66, 92], [168, 96, 255], [6, 6, 16]),
    ("pink", [255, 108, 190], [255, 232, 250], [84, 10, 52]),
    ("cyan", [32, 214, 232], [255, 255, 255], [6, 50, 72]),
    ("lime", [150, 230, 36], [255, 242, 80], [40, 62, 6]),
    ("steel", [176, 190, 210], [244, 184, 40], [28, 34, 52]),
    ("bronze", [196, 112, 60], [252, 214, 124], [54, 24, 10]),
    ("ice", [206, 236, 255], [70, 170, 255], [20, 50, 92]),
];

/// Per-kind default palette; hues and values differ strongly across kinds.
fn default_palette(glyph: &str) -> &'static str {
    match glyph {
        "sword" => "steel",
        "gem" => "cyan",
        "egg" => "ice",
        "star" => "amber",
        "crown" | "moon" | "potion" => "violet",
        "shield" => "sapphire",
        "heart" | "fire" => "ruby",
        "trophy" | "chest" | "gear" => "bronze",
        "pet" => "pink",
        "bolt" | "bag" => "lime",
        "lock" | "skull" => "obsidian",
        "shop" | "clover" => "emerald",
        "wing" => "ice",
        "scroll" => "amber",
        _ => "gold", // coin, key, unknown
    }
}

/// Resolves a palette name for a glyph; blank, "auto" and unknown names use the kind default.
fn resolve_palette(glyph: &str, palette: &str) -> &'static str {
    let p = palette.trim().to_ascii_lowercase();
    PALETTES
        .iter()
        .find(|e| e.0 == p)
        .map(|e| e.0)
        .unwrap_or_else(|| default_palette(glyph))
}

fn palette_colors(name: &str) -> ([u8; 3], [u8; 3], [u8; 3]) {
    let e = PALETTES.iter().find(|e| e.0 == name).unwrap_or(&PALETTES[0]);
    (e.1, e.2, e.3)
}

fn palette_hex_pair(name: &str) -> [String; 2] {
    let (base, _, ink) = palette_colors(name);
    let hex = |c: [u8; 3]| format!("#{:02X}{:02X}{:02X}", c[0], c[1], c[2]);
    [hex(base), hex(ink)]
}

fn blend_rgba(dst: [u8; 4], src: [u8; 4]) -> [u8; 4] {
    let sa = src[3] as f32 / 255.0;
    let da = dst[3] as f32 / 255.0;
    let out_a = sa + da * (1.0 - sa);
    if out_a <= 1e-5 {
        return [0, 0, 0, 0];
    }
    let blend_c = |dc: u8, sc: u8| -> u8 {
        ((sc as f32 * sa + dc as f32 * da * (1.0 - sa)) / out_a)
            .round()
            .clamp(0.0, 255.0) as u8
    };
    [
        blend_c(dst[0], src[0]),
        blend_c(dst[1], src[1]),
        blend_c(dst[2], src[2]),
        (out_a * 255.0).round().clamp(0.0, 255.0) as u8,
    ]
}

fn sdf_round_box(x: f32, y: f32, bx: f32, by: f32, r: f32) -> f32 {
    let qx = x.abs() - bx + r;
    let qy = y.abs() - by + r;
    let out = (qx.max(0.0).powi(2) + qy.max(0.0).powi(2)).sqrt();
    let inn = qx.max(qy).min(0.0);
    out + inn - r
}

fn sdf_segment(px: f32, py: f32, ax: f32, ay: f32, bx: f32, by: f32) -> f32 {
    let pax = px - ax;
    let pay = py - ay;
    let bax = bx - ax;
    let bay = by - ay;
    let denom = (bax * bax + bay * bay).max(1e-6);
    let h = ((pax * bax + pay * bay) / denom).clamp(0.0, 1.0);
    ((pax - bax * h).powi(2) + (pay - bay * h).powi(2)).sqrt()
}

type Pt = (f32, f32);

fn circ(x: f32, y: f32, cx: f32, cy: f32, r: f32) -> f32 {
    ((x - cx).powi(2) + (y - cy).powi(2)).sqrt() - r
}

fn rbox(x: f32, y: f32, cx: f32, cy: f32, hw: f32, hh: f32, r: f32) -> f32 {
    sdf_round_box(x - cx, y - cy, hw, hh, r)
}

fn cap(x: f32, y: f32, a: Pt, b: Pt, r: f32) -> f32 {
    sdf_segment(x, y, a.0, a.1, b.0, b.1) - r
}

/// Signed distance to a simple polygon (negative inside).
fn sdf_poly(x: f32, y: f32, pts: &[Pt]) -> f32 {
    let mut d = (x - pts[0].0).powi(2) + (y - pts[0].1).powi(2);
    let mut s = 1.0f32;
    let mut j = pts.len() - 1;
    for i in 0..pts.len() {
        let (vi, vj) = (pts[i], pts[j]);
        let (ex, ey) = (vj.0 - vi.0, vj.1 - vi.1);
        let (wx, wy) = (x - vi.0, y - vi.1);
        let h = ((wx * ex + wy * ey) / (ex * ex + ey * ey).max(1e-6)).clamp(0.0, 1.0);
        d = d.min((wx - ex * h).powi(2) + (wy - ey * h).powi(2));
        let c1 = y >= vi.1;
        let c2 = y < vj.1;
        let c3 = ex * wy > ey * wx;
        if (c1 && c2 && c3) || (!c1 && !c2 && !c3) {
            s = -s;
        }
        j = i;
    }
    s * d.sqrt()
}

/// Star with `n` points, tip pointing up; approximate distance.
fn sdf_star(x: f32, y: f32, cx: f32, cy: f32, n: f32, ro: f32, ri: f32) -> f32 {
    use std::f32::consts::{FRAC_PI_2, PI};
    let (dx, dy) = (x - cx, y - cy);
    let r = (dx * dx + dy * dy).sqrt();
    let h = PI / n;
    let a = (dy.atan2(dx) + FRAC_PI_2).rem_euclid(2.0 * h);
    let f = a.min(2.0 * h - a);
    let (qx, qy) = (ri * h.cos(), ri * h.sin());
    let den = f.cos() * qy - f.sin() * (qx - ro);
    (r - ro * qy / den) * 0.8
}

/// Glyph geometry in normalized coords (about [-0.9, 0.9]): silhouette plus optional
/// accent-colour, dark-ink and light detail regions (negative inside; 9.0 = absent).
struct Parts {
    body: f32,
    acc: f32,
    ink: f32,
    lite: f32,
}

const NONE: f32 = 9.0;

fn only(body: f32) -> Parts {
    Parts { body, acc: NONE, ink: NONE, lite: NONE }
}

fn glyph_parts(glyph: &str, x: f32, y: f32) -> Parts {
    match glyph {
        "coin" => Parts {
            body: circ(x, y, 0.0, 0.0, 0.9),
            acc: (circ(x, y, 0.0, 0.0, 0.66).abs() - 0.07).min(circ(x, y, 0.0, 0.0, 0.2)),
            ink: NONE,
            lite: sdf_star(x, y, 0.0, 0.0, 5.0, 0.46, 0.2),
        },
        "gem" => {
            let seg = |a: Pt, b: Pt| cap(x, y, a, b, 0.028);
            let ink = seg((-0.9, -0.12), (0.9, -0.12))
                .min(seg((-0.5, -0.55), (-0.3, -0.12)))
                .min(seg((0.5, -0.55), (0.3, -0.12)))
                .min(seg((-0.3, -0.12), (0.0, 0.9)))
                .min(seg((0.3, -0.12), (0.0, 0.9)));
            Parts {
                body: sdf_poly(x, y, &[(-0.5, -0.58), (0.5, -0.58), (0.92, -0.12), (0.0, 0.92), (-0.92, -0.12)]),
                acc: sdf_poly(x, y, &[(-0.92, -0.12), (-0.3, -0.12), (0.0, 0.92)]),
                ink,
                lite: sdf_poly(x, y, &[(-0.5, -0.58), (0.5, -0.58), (0.3, -0.12), (-0.3, -0.12)]),
            }
        }
        "egg" => {
            let wx = 0.62 + 0.17 * y;
            let body = (((x / wx).powi(2) + (y / 0.9).powi(2)).sqrt() - 1.0) * 0.7;
            Parts {
                body,
                acc: circ(x, y, -0.22, 0.12, 0.17)
                    .min(circ(x, y, 0.27, 0.4, 0.13))
                    .min(circ(x, y, 0.14, -0.3, 0.1)),
                ink: NONE,
                lite: NONE,
            }
        }
        "star" => Parts {
            body: sdf_star(x, y, 0.0, 0.05, 5.0, 0.95, 0.44),
            acc: NONE,
            ink: NONE,
            lite: sdf_star(x, y, 0.0, 0.08, 5.0, 0.5, 0.24),
        },
        "crown" => {
            let spikes = sdf_poly(
                x,
                y,
                &[(-0.85, 0.5), (-0.9, -0.5), (-0.4, 0.0), (0.0, -0.78), (0.4, 0.0), (0.9, -0.5), (0.85, 0.5)],
            );
            let body = spikes
                .min(rbox(x, y, 0.0, 0.62, 0.85, 0.2, 0.06))
                .min(circ(x, y, -0.9, -0.55, 0.12))
                .min(circ(x, y, 0.9, -0.55, 0.12))
                .min(circ(x, y, 0.0, -0.8, 0.13));
            Parts {
                body,
                acc: circ(x, y, -0.9, -0.55, 0.1)
                    .min(circ(x, y, 0.9, -0.55, 0.1))
                    .min(circ(x, y, 0.0, -0.8, 0.11))
                    .min(circ(x, y, -0.5, 0.62, 0.1))
                    .min(circ(x, y, 0.0, 0.62, 0.12))
                    .min(circ(x, y, 0.5, 0.62, 0.1)),
                ink: rbox(x, y, 0.0, 0.43, 0.85, 0.025, 0.0),
                lite: NONE,
            }
        }
        "shield" => {
            let body = sdf_poly(
                x,
                y,
                &[(-0.9, -0.86), (-0.32, -0.7), (0.0, -0.92), (0.32, -0.7), (0.9, -0.86), (0.84, 0.0), (0.5, 0.56), (0.0, 0.94), (-0.5, 0.56), (-0.84, 0.0)],
            );
            Parts {
                body,
                acc: sdf_poly(
                    x,
                    y,
                    &[(-0.56, -0.58), (0.56, -0.58), (0.58, -0.02), (0.33, 0.38), (0.0, 0.66), (-0.33, 0.38), (-0.58, -0.02)],
                ),
                ink: NONE,
                lite: sdf_star(x, y, 0.0, -0.02, 5.0, 0.32, 0.15),
            }
        }
        "heart" => {
            let body = circ(x, y, -0.4, -0.3, 0.5)
                .min(circ(x, y, 0.4, -0.3, 0.5))
                .min(sdf_poly(x, y, &[(-0.86, -0.1), (0.0, 0.93), (0.86, -0.1), (0.0, -0.3)]));
            Parts { body, acc: NONE, ink: NONE, lite: NONE }
        }
        "trophy" => {
            let cup = sdf_poly(x, y, &[(-0.6, -0.82), (0.6, -0.82), (0.52, -0.05), (0.26, 0.28), (-0.26, 0.28), (-0.52, -0.05)]);
            let handles = (circ(x, y, -0.66, -0.4, 0.28).abs() - 0.08).min(circ(x, y, 0.66, -0.4, 0.28).abs() - 0.08);
            let foot = rbox(x, y, 0.0, 0.42, 0.12, 0.16, 0.03).min(rbox(x, y, 0.0, 0.76, 0.5, 0.16, 0.06));
            Parts {
                body: cup.min(handles).min(foot),
                acc: foot.min(handles),
                ink: NONE,
                lite: sdf_star(x, y, 0.0, -0.3, 5.0, 0.3, 0.14),
            }
        }
        "pet" => {
            let toes = circ(x, y, -0.64, -0.08, 0.2)
                .min(circ(x, y, -0.26, -0.55, 0.22))
                .min(circ(x, y, 0.26, -0.55, 0.22))
                .min(circ(x, y, 0.64, -0.08, 0.2));
            let pad = circ(x, y, 0.0, 0.42, 0.46).min(circ(x, y, -0.3, 0.3, 0.38)).min(circ(x, y, 0.3, 0.3, 0.38));
            Parts { body: toes.min(pad), acc: circ(x, y, 0.0, 0.5, 0.26), ink: NONE, lite: NONE }
        }
        "bolt" => Parts {
            body: sdf_poly(x, y, &[(-0.2, -0.92), (0.58, -0.92), (0.14, -0.14), (0.66, -0.14), (-0.42, 0.94), (-0.04, 0.1), (-0.62, 0.1)]),
            acc: NONE,
            ink: NONE,
            lite: cap(x, y, (0.24, -0.78), (-0.4, 0.06), 0.035),
        },
        "lock" => {
            let shackle = (circ(x, y, 0.0, -0.3, 0.42).abs() - 0.13).max(y - 0.2);
            Parts {
                body: rbox(x, y, 0.0, 0.3, 0.7, 0.58, 0.12).min(shackle),
                acc: shackle,
                ink: circ(x, y, 0.0, 0.22, 0.12).min(rbox(x, y, 0.0, 0.46, 0.05, 0.16, 0.0)),
                lite: NONE,
            }
        }
        "chest" => {
            let lid = ((((x / 0.88).powi(2) + (y / 0.7).powi(2)).sqrt() - 1.0) * 0.7).max(y - 0.05);
            let straps = rbox(x, y, -0.55, 0.05, 0.08, 0.7, 0.02).min(rbox(x, y, 0.55, 0.05, 0.08, 0.7, 0.02));
            Parts {
                body: rbox(x, y, 0.0, 0.3, 0.88, 0.5, 0.1).min(lid),
                acc: straps.min(rbox(x, y, 0.0, 0.14, 0.13, 0.19, 0.04)),
                ink: rbox(x, y, 0.0, 0.06, 0.88, 0.025, 0.0),
                lite: NONE,
            }
        }
        "bag" => {
            let body = (((x / 0.86).powi(2) + ((y - 0.34) / 0.58).powi(2)).sqrt() - 1.0) * 0.55;
            let neck = sdf_poly(x, y, &[(-0.3, -0.62), (0.3, -0.62), (0.52, 0.1), (-0.52, 0.1)]);
            Parts {
                body: body.min(neck).min(rbox(x, y, 0.0, -0.66, 0.4, 0.12, 0.06)),
                acc: rbox(x, y, 0.0, -0.36, 0.36, 0.06, 0.03),
                ink: NONE,
                lite: circ(x, y, 0.0, 0.42, 0.28).abs() - 0.07,
            }
        }
        "shop" => {
            let scallops = circ(x, y, -0.6, -0.1, 0.2).min(circ(x, y, -0.2, -0.1, 0.2)).min(circ(x, y, 0.2, -0.1, 0.2)).min(circ(x, y, 0.6, -0.1, 0.2));
            let roof = sdf_poly(x, y, &[(-0.9, -0.12), (-0.7, -0.8), (0.7, -0.8), (0.9, -0.12)]).min(scallops);
            Parts {
                body: roof.min(rbox(x, y, 0.0, 0.5, 0.72, 0.4, 0.05)),
                acc: (-(x * 7.0).cos() * 0.1).max(roof).max(y - 0.0),
                ink: rbox(x, y, 0.0, 0.62, 0.2, 0.28, 0.05),
                lite: NONE,
            }
        }
        "potion" => {
            let flask = circ(x, y, 0.0, 0.3, 0.62);
            let cork = rbox(x, y, 0.0, -0.8, 0.17, 0.1, 0.03);
            Parts {
                body: flask
                    .min(rbox(x, y, 0.0, -0.4, 0.2, 0.32, 0.04))
                    .min(rbox(x, y, 0.0, -0.68, 0.3, 0.09, 0.04))
                    .min(cork),
                acc: cork.min(circ(x, y, 0.0, 0.3, 0.5).max(0.06 - y)),
                ink: NONE,
                lite: circ(x, y, -0.15, 0.5, 0.08).min(circ(x, y, 0.2, 0.34, 0.06)),
            }
        }
        "wing" => {
            let arm = cap(x, y, (-0.72, 0.62), (0.15, -0.5), 0.22);
            let f = |t: Pt, r: f32| cap(x, y, (-0.5, 0.45), t, r);
            Parts {
                body: arm.min(f((0.82, -0.7), 0.17)).min(f((0.88, -0.2), 0.17)).min(f((0.72, 0.28), 0.16)).min(f((0.42, 0.72), 0.15)),
                acc: cap(x, y, (-0.6, 0.5), (0.05, -0.4), 0.08),
                ink: cap(x, y, (-0.1, 0.1), (0.7, -0.02), 0.02).min(cap(x, y, (-0.2, 0.3), (0.5, 0.5), 0.02)),
                lite: NONE,
            }
        }
        "fire" => {
            let outer = sdf_poly(x, y, &[(-0.5, 0.3), (-0.4, -0.3), (-0.1, -0.5), (0.0, -0.94), (0.2, -0.5), (0.52, -0.62), (0.58, 0.3)]).min(circ(x, y, 0.0, 0.34, 0.58));
            Parts {
                body: outer,
                acc: circ(x, y, 0.0, 0.5, 0.34).min(sdf_poly(x, y, &[(-0.3, 0.5), (0.0, -0.28), (0.3, 0.5)])),
                ink: NONE,
                lite: circ(x, y, 0.0, 0.6, 0.16),
            }
        }
        "skull" => {
            let eyes = circ(x, y, -0.27, -0.1, 0.2).min(circ(x, y, 0.27, -0.1, 0.2));
            let nose = sdf_poly(x, y, &[(0.0, 0.12), (-0.09, 0.3), (0.09, 0.3)]);
            let teeth = rbox(x, y, -0.13, 0.6, 0.02, 0.2, 0.0).min(rbox(x, y, 0.13, 0.6, 0.02, 0.2, 0.0)).min(rbox(x, y, 0.0, 0.5, 0.4, 0.02, 0.0));
            Parts {
                body: circ(x, y, 0.0, -0.15, 0.7).min(rbox(x, y, 0.0, 0.5, 0.4, 0.32, 0.08)),
                acc: NONE,
                ink: eyes.min(nose).min(teeth),
                lite: NONE,
            }
        }
        "gear" => {
            let r = (x * x + y * y).sqrt();
            let a = y.atan2(x);
            let rr = 0.78 + 0.12 * (2.5 * (8.0 * a).cos()).clamp(-1.0, 1.0);
            Parts {
                body: (r - rr) * 0.9,
                acc: circ(x, y, 0.0, 0.0, 0.42).max(-circ(x, y, 0.0, 0.0, 0.24)),
                ink: circ(x, y, 0.0, 0.0, 0.22),
                lite: NONE,
            }
        }
        "scroll" => {
            let rolls = cap(x, y, (-0.7, -0.68), (0.7, -0.68), 0.2).min(cap(x, y, (-0.7, 0.68), (0.7, 0.68), 0.2));
            Parts {
                body: rbox(x, y, 0.0, 0.0, 0.64, 0.7, 0.04).min(rolls),
                acc: rolls,
                ink: rbox(x, y, 0.0, -0.3, 0.4, 0.03, 0.0).min(rbox(x, y, 0.0, -0.05, 0.4, 0.03, 0.0)).min(rbox(x, y, -0.1, 0.2, 0.3, 0.03, 0.0)),
                lite: circ(x, y, 0.34, 0.38, 0.12),
            }
        }
        "key" => {
            let head = circ(x, y, -0.45, -0.45, 0.42).max(-circ(x, y, -0.45, -0.45, 0.2));
            let shaft = cap(x, y, (-0.2, -0.2), (0.7, 0.7), 0.12);
            let teeth = cap(x, y, (0.42, 0.42), (0.72, 0.12), 0.09).min(cap(x, y, (0.62, 0.62), (0.9, 0.34), 0.09));
            Parts { body: head.min(shaft).min(teeth), acc: NONE, ink: NONE, lite: NONE }
        }
        "clover" => {
            let leaves = circ(x, y, -0.38, -0.38, 0.4).min(circ(x, y, 0.38, -0.38, 0.4)).min(circ(x, y, -0.38, 0.28, 0.4)).min(circ(x, y, 0.38, 0.28, 0.4));
            Parts {
                body: leaves.min(cap(x, y, (0.0, 0.1), (0.3, 0.9), 0.09)),
                acc: NONE,
                ink: cap(x, y, (-0.6, -0.6), (0.5, 0.45), 0.025).min(cap(x, y, (0.6, -0.6), (-0.5, 0.45), 0.025)),
                lite: NONE,
            }
        }
        "moon" => only(circ(x, y, 0.0, 0.0, 0.9).max(-circ(x, y, 0.38, -0.18, 0.7))),
        "sword" => {
            // Diagonal sword: t runs pommel -> tip, s is across the blade.
            let t = (x - y) * 0.7071 + 0.23;
            let s = (x + y) * 0.7071;
            let blade = sdf_poly(t, s, &[(0.1, -0.17), (0.95, -0.17), (1.25, 0.0), (0.95, 0.17), (0.1, 0.17)]);
            let hilt = rbox(t, s, 0.0, 0.0, 0.07, 0.42, 0.04).min(rbox(t, s, -0.3, 0.0, 0.2, 0.09, 0.03)).min(circ(t, s, -0.62, 0.0, 0.17));
            Parts {
                body: blade.min(hilt),
                acc: hilt,
                ink: rbox(t, s, 0.6, 0.0, 0.4, 0.025, 0.0),
                lite: rbox(t, s, 0.6, -0.1, 0.4, 0.035, 0.0),
            }
        }
        _ => only(circ(x, y, 0.0, 0.0, 0.8)),
    }
}

fn glyph_sdf(glyph: &str, nx: f32, ny: f32) -> f32 {
    glyph_parts(glyph, nx, ny).body
}

type Rgb = [f32; 3];

fn mix3(a: Rgb, b: Rgb, t: f32) -> Rgb {
    let t = t.clamp(0.0, 1.0);
    [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]
}

fn cover(d: f32) -> f32 {
    (0.5 - d).clamp(0.0, 1.0)
}

fn f3(c: [u8; 3]) -> Rgb {
    [c[0] as f32, c[1] as f32, c[2] as f32]
}

fn px4(c: Rgb, a: f32) -> [u8; 4] {
    [c[0].round().clamp(0.0, 255.0) as u8, c[1].round().clamp(0.0, 255.0) as u8, c[2].round().clamp(0.0, 255.0) as u8, (a * 255.0).round().clamp(0.0, 255.0) as u8]
}

/// Procedural Roblox-simulator style icon: per-kind silhouette, thick ink outline, coloured inner
/// outline, 3-tone cel shading, rim light, specular glint, drop shadow and sparkles.
pub fn render_glossy_icon_rgba(glyph: &str, palette: &str, size: u32) -> (u32, u32, Vec<[u8; 4]>) {
    const WHITE: Rgb = [255.0, 255.0, 255.0];
    let sz = size.clamp(64, 512);
    let glyph = if GLOSSY_GLYPHS.contains(&glyph) { glyph } else { "star" };
    let (base, accent, ink) = palette_colors(resolve_palette(glyph, palette));
    let (base, accent, ink) = (f3(base), f3(accent), f3(ink));
    let half = sz as f32 / 2.0;
    let s = half * 0.93;
    let ow = s * 0.06; // thick ink outline
    let iw = s * 0.035; // coloured inner outline
    let rim_c = mix3(base, ink, 0.4);
    let mut pixels = vec![[0u8, 0, 0, 0]; (sz as usize) * (sz as usize)];

    for y in 0..sz {
        for x in 0..sz {
            let nx = (x as f32 + 0.5 - half) / s;
            let ny = (y as f32 + 0.5 - half) / s;
            let mut col = [0u8, 0, 0, 0];

            let sh = glyph_sdf(glyph, nx, ny - 0.08) * s;
            if sh < 6.0 {
                col = px4(ink, (0.5 - sh / 8.0).clamp(0.0, 1.0) * 0.4);
            }

            let parts = glyph_parts(glyph, nx, ny);
            let d = parts.body * s;
            if d < 1.0 {
                let t = -d;
                let m_in = (t - ow + 0.5).clamp(0.0, 1.0); // past the ink outline
                let m_core = (t - ow - iw + 0.5).clamp(0.0, 1.0); // past the inner outline
                let edge = |dx: f32, dy: f32| glyph_sdf(glyph, nx + dx, ny + dy) > 0.0;
                // 3-tone cel shading: shadow away from the light, highlight towards it.
                let tone = if edge(0.1, 0.15) {
                    -1.0
                } else if edge(-0.07, -0.1) {
                    1.0
                } else {
                    0.0
                };
                let shade = |c: Rgb| match tone as i32 {
                    -1 => mix3(c, ink, 0.32),
                    1 => mix3(c, WHITE, 0.3),
                    _ => c,
                };
                let mut c = mix3(ink, rim_c, m_in);
                let mut fill = shade(base);
                if m_core > 0.0 && edge(-0.024, -0.032) {
                    fill = mix3(fill, WHITE, 0.55); // rim light
                }
                c = mix3(c, fill, m_core);

                let lw = s * 0.022;
                let ao = cover(parts.acc * s - lw);
                c = mix3(c, ink, ao * m_in);
                c = mix3(c, shade(accent), cover(parts.acc * s) * m_in);
                c = mix3(c, mix3(base, WHITE, 0.85), cover(parts.lite * s) * m_in);
                c = mix3(c, ink, cover(parts.ink * s) * m_in);

                // Specular glint: tilted ellipse plus a dot, upper-left.
                let (gx, gy) = (nx + 0.36, ny + 0.42);
                let (u, v) = ((gx + gy * 0.5) / 0.2, (gy - gx * 0.5) / 0.075);
                let g1 = (1.0 - (u * u + v * v).sqrt()).clamp(0.0, 1.0).min(0.35) / 0.35;
                let g2 = (1.0 - (((nx + 0.5).powi(2) + (ny + 0.2).powi(2)).sqrt() / 0.05)).clamp(0.0, 1.0).min(0.5) / 0.5;
                c = mix3(c, WHITE, g1.max(g2) * 0.85 * m_core);

                col = blend_rgba(col, px4(c, cover(d)));
            }

            // Sparkles: concave four-point stars.
            for &(cx, cy, r) in &[(0.66f32, -0.64f32, 0.2f32), (-0.68, 0.6, 0.11)] {
                let q = (nx - cx).abs().sqrt() + (ny - cy).abs().sqrt();
                let a = ((r.sqrt() - q) * 4.0).clamp(0.0, 1.0);
                if a > 0.0 {
                    col = blend_rgba(col, px4(WHITE, a));
                }
            }
            pixels[(y as usize) * (sz as usize) + (x as usize)] = col;
        }
    }
    (sz, sz, pixels)
}

/// Glyph for a UI sheet item name such as `icon_swords`, if a matching icon kind exists.
pub fn glossy_glyph_for_name(name: &str) -> Option<&'static str> {
    const ALIASES: &[(&str, &str)] = &[
        ("swords", "sword"), ("battle", "sword"), ("settings", "gear"), ("rewards", "chest"),
        ("spark", "bolt"), ("backpack", "bag"), ("summon", "gem"), ("deck", "star"),
        ("codex", "scroll"), ("quest", "scroll"), ("portal", "moon"),
    ];
    let key = name.strip_prefix("icon_")?;
    ALIASES
        .iter()
        .find(|a| a.0 == key)
        .map(|a| a.1)
        .or_else(|| GLOSSY_GLYPHS.iter().copied().find(|g| *g == key))
}

pub fn generate_glossy_icon(
    project_dir: &Path,
    icon_name: Option<&str>,
    glyph: &str,
    palette: &str,
    size: u32,
) -> Result<Value, String> {
    let clean_glyph = glyph.trim().to_ascii_lowercase();
    let g = if GLOSSY_GLYPHS.contains(&clean_glyph.as_str()) {
        clean_glyph
    } else {
        "star".to_string()
    };
    let p = resolve_palette(&g, palette).to_string();
    let default_stem = format!("{g}_{p}");
    let stem = sanitize_file_stem(icon_name.unwrap_or(&default_stem), &default_stem);
    let rel = format!("art/ui/icons/icon_{stem}.png");
    let full = project_dir.join(&rel);
    let (w, h, rgba) = render_glossy_icon_rgba(&g, &p, size);
    let png_bytes = encode_rgba(w, h, &rgba);
    write_bytes_atomic(&full, &png_bytes)?;

    let _ = crate::opencloud::assets_codegen(
        project_dir,
        &json!({ "out": "src/shared/AssetIds.luau" }),
    );

    Ok(json!({
        "ok": true,
        "source": "icons",
        "glyph": g,
        "palette": p,
        "width": w,
        "height": h,
        "bytes": png_bytes.len(),
        "path": rel,
        "license": "CC0 (Generated)",
    }))
}

pub fn search_glossy_icons(query: &str, limit: usize) -> Vec<Value> {
    let tokens: Vec<String> = query
        .split(|c: char| !c.is_ascii_alphanumeric())
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    let mut out = Vec::new();
    for g in GLOSSY_GLYPHS {
        for p in GLOSSY_PALETTES {
            let id = format!("{g}:{p}");
            let title = format!("Glossy {g} ({p})");
            let hay = format!("{g} {p} glossy icon ui badge hud");
            if !tokens.is_empty() && !tokens.iter().all(|t| hay.contains(t.as_str())) {
                continue;
            }
            let hexes = palette_hex_pair(p);
            out.push(json!({
                "id": id,
                "source": "icons",
                "title": title,
                "kind": "ui",
                "license": "CC0 (Procedural)",
                "attribution": "OpenRO Glossy Icon Generator",
                "free": true,
                "glyph": g,
                "palette_name": p,
                "palette": [hexes[0], hexes[1]],
                "tags": ["ui", "icon", "glossy", g, p],
                "safe": true,
                "summary": format!("256x256 glossy Roblox UI icon ({g} badge in {p})."),
            }));
            if out.len() >= limit {
                return out;
            }
        }
    }
    out
}

// ---------------------------------------------------------------------------
// Backend D: "Your Assets" Local Indexer (.rbxm / .rbxmx / .rbxlx / .glb / .obj / art / audio)
// ---------------------------------------------------------------------------

fn rgb_float_to_hex(r: f64, g: f64, b: f64) -> String {
    let clamp = |v: f64| (v.clamp(0.0, 1.0) * 255.0).round() as u8;
    format!("#{:02X}{:02X}{:02X}", clamp(r), clamp(g), clamp(b))
}

#[derive(Default)]
struct BoundsTracker {
    has_any: bool,
    min: [f64; 3],
    max: [f64; 3],
}

impl BoundsTracker {
    fn include_point(&mut self, p: [f64; 3]) {
        if !p.iter().all(|v| v.is_finite()) {
            return;
        }
        if !self.has_any {
            self.min = p;
            self.max = p;
            self.has_any = true;
        } else {
            for (i, &val) in p.iter().enumerate() {
                if val < self.min[i] {
                    self.min[i] = val;
                }
                if val > self.max[i] {
                    self.max[i] = val;
                }
            }
        }
    }

    fn include_box(&mut self, center: [f64; 3], size: [f64; 3]) {
        let hx = size[0].abs() * 0.5;
        let hy = size[1].abs() * 0.5;
        let hz = size[2].abs() * 0.5;
        self.include_point([center[0] - hx, center[1] - hy, center[2] - hz]);
        self.include_point([center[0] + hx, center[1] + hy, center[2] + hz]);
    }

    fn dimensions(&self) -> Option<[f64; 3]> {
        if !self.has_any {
            return None;
        }
        let r1 = |v: f64| (v * 10.0).round() / 10.0;
        Some([
            r1((self.max[0] - self.min[0]).max(0.0)),
            r1((self.max[1] - self.min[1]).max(0.0)),
            r1((self.max[2] - self.min[2]).max(0.0)),
        ])
    }
}

fn vec3_from_val(v: Option<&Value>) -> Option<[f64; 3]> {
    let arr = v?.as_array()?;
    if arr.len() < 3 {
        return None;
    }
    Some([
        arr[0].as_f64()?,
        arr[1].as_f64()?,
        arr[2].as_f64()?,
    ])
}

#[derive(Default)]
struct ImportedNodeStats {
    part_count: u64,
    mesh_count: u64,
    script_count: u64,
    has_rig: bool,
    has_vfx: bool,
    bounds: BoundsTracker,
    colors: BTreeMap<String, usize>,
}

fn walk_imported_nodes(nodes: &[ImportedNode], stats: &mut ImportedNodeStats) {
    for n in nodes {
        let cls = n.class_name.as_str();
        if matches!(
            cls,
            "Part" | "WedgePart" | "CornerWedgePart" | "TrussPart" | "SpawnLocation" | "VehicleSeat" | "Seat"
        ) {
            stats.part_count += 1;
        } else if matches!(cls, "MeshPart" | "UnionOperation" | "SpecialMesh") {
            stats.mesh_count += 1;
            stats.part_count += 1;
        } else if matches!(cls, "Script" | "LocalScript" | "ModuleScript") {
            stats.script_count += 1;
        } else if matches!(cls, "Motor6D" | "Bone" | "Humanoid" | "AnimationController" | "Animator") {
            stats.has_rig = true;
        } else if matches!(
            cls,
            "ParticleEmitter" | "Beam" | "Trail" | "Sparkles" | "Fire" | "Smoke" | "PointLight" | "SpotLight"
        ) {
            stats.has_vfx = true;
        }

        if let Some(sz) = vec3_from_val(n.properties.get("Size")) {
            let pos = n
                .properties
                .get("CFrame")
                .and_then(|cf| vec3_from_val(Some(cf)))
                .unwrap_or([0.0, 0.0, 0.0]);
            stats.bounds.include_box(pos, sz);
        }
        if let Some(c) = vec3_from_val(n.properties.get("Color")) {
            let hex = rgb_float_to_hex(c[0], c[1], c[2]);
            *stats.colors.entry(hex).or_insert(0) += 1;
        }

        walk_imported_nodes(&n.children, stats);
    }
}

pub fn inspect_rbx_bytes(bytes: &[u8], rel_path: &str) -> Result<Value, String> {
    let lower = rel_path.to_ascii_lowercase();
    let nodes = if lower.ends_with(".rbxm") {
        let (items, _) = parse_rbxm_binary(bytes, rel_path)?;
        items
    } else {
        parse_prefab_xml_items(bytes)?
    };

    let mut stats = ImportedNodeStats::default();
    walk_imported_nodes(&nodes, &mut stats);
    let ImportedNodeStats {
        part_count,
        mesh_count,
        script_count,
        has_rig,
        has_vfx,
        bounds,
        colors,
    } = stats;

    let mut color_vec: Vec<(String, usize)> = colors.into_iter().collect();
    color_vec.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
    let palette: Vec<String> = color_vec.into_iter().take(5).map(|(c, _)| c).collect();
    let stud_bounds = bounds.dimensions();
    let mut tags = vec!["roblox".to_string()];
    if has_rig {
        tags.push("rigged".to_string());
    }
    if has_vfx {
        tags.push("vfx".to_string());
    }
    if mesh_count > 0 {
        tags.push("mesh".to_string());
    }
    let dim_txt = stud_bounds
        .map(|d| format!("{:.1} x {:.1} x {:.1} studs", d[0], d[1], d[2]))
        .unwrap_or_else(|| "bounds unknown".to_string());

    Ok(json!({
        "part_count": part_count,
        "mesh_count": mesh_count,
        "script_count": script_count,
        "has_rig": has_rig,
        "has_vfx": has_vfx,
        "stud_bounds": stud_bounds,
        "palette": palette,
        "tags": tags,
        "summary": format!("{part_count} parts ({mesh_count} meshes), {dim_txt}, {script_count} scripts."),
    }))
}

pub fn inspect_glb_bytes(bytes: &[u8], rel_path: &str) -> Value {
    if bytes.len() < 20 || &bytes[..4] != b"glTF" {
        return json!({
            "triangles": 0,
            "has_rig": false,
            "palette": [],
            "stud_bounds": Value::Null,
            "tags": ["glb"],
            "summary": format!("GLB file {rel_path}"),
        });
    }
    let chunk0_len = u32::from_le_bytes([bytes[12], bytes[13], bytes[14], bytes[15]]) as usize;
    let chunk0_type = &bytes[16..20];
    if chunk0_type != b"JSON" || 20 + chunk0_len > bytes.len() {
        return json!({
            "triangles": 0,
            "has_rig": false,
            "palette": [],
            "stud_bounds": Value::Null,
            "tags": ["glb"],
            "summary": format!("GLB file {rel_path}"),
        });
    }
    let Ok(gltf) = serde_json::from_slice::<Value>(&bytes[20..20 + chunk0_len]) else {
        return json!({
            "triangles": 0,
            "has_rig": false,
            "palette": [],
            "stud_bounds": Value::Null,
            "tags": ["glb"],
            "summary": format!("GLB file {rel_path}"),
        });
    };

    let accessors = gltf.get("accessors").and_then(Value::as_array);
    let mut triangles = 0u64;
    let mut bounds = BoundsTracker::default();
    if let Some(meshes) = gltf.get("meshes").and_then(Value::as_array) {
        for mesh in meshes {
            if let Some(prims) = mesh.get("primitives").and_then(Value::as_array) {
                for prim in prims {
                    if let Some(accs) = accessors {
                        if let Some(idx_i) = prim.get("indices").and_then(Value::as_u64) {
                            if let Some(cnt) = accs.get(idx_i as usize).and_then(|a| a.get("count")).and_then(Value::as_u64) {
                                triangles += cnt / 3;
                            }
                        } else if let Some(pos_i) = prim.pointer("/attributes/POSITION").and_then(Value::as_u64) {
                            if let Some(cnt) = accs.get(pos_i as usize).and_then(|a| a.get("count")).and_then(Value::as_u64) {
                                triangles += cnt / 3;
                            }
                        }
                        if let Some(pos_i) = prim.pointer("/attributes/POSITION").and_then(Value::as_u64) {
                            if let Some(pos_acc) = accs.get(pos_i as usize) {
                                if let Some(pmin) = vec3_from_val(pos_acc.get("min")) {
                                    bounds.include_point(pmin);
                                }
                                if let Some(pmax) = vec3_from_val(pos_acc.get("max")) {
                                    bounds.include_point(pmax);
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    let mut palette: Vec<String> = Vec::new();
    if let Some(mats) = gltf.get("materials").and_then(Value::as_array) {
        for m in mats {
            if let Some(cf) = m.pointer("/pbrMetallicRoughness/baseColorFactor").and_then(Value::as_array) {
                if cf.len() >= 3 {
                    let hex = rgb_float_to_hex(
                        cf[0].as_f64().unwrap_or(1.0),
                        cf[1].as_f64().unwrap_or(1.0),
                        cf[2].as_f64().unwrap_or(1.0),
                    );
                    if !palette.contains(&hex) {
                        palette.push(hex);
                        if palette.len() >= 5 {
                            break;
                        }
                    }
                }
            }
        }
    }

    let has_rig = gltf
        .get("skins")
        .and_then(Value::as_array)
        .is_some_and(|a| !a.is_empty());
    let anim_count = gltf
        .get("animations")
        .and_then(Value::as_array)
        .map(|a| a.len())
        .unwrap_or(0);
    let stud_bounds = bounds.dimensions();
    let mut tags = vec!["glb".to_string()];
    if has_rig {
        tags.push("rigged".to_string());
    }
    if anim_count > 0 {
        tags.push("animated".to_string());
    }
    json!({
        "triangles": triangles,
        "has_rig": has_rig,
        "animation_count": anim_count,
        "palette": palette,
        "stud_bounds": stud_bounds,
        "tags": tags,
        "summary": format!("GLB mesh ({triangles} tris, {anim_count} animations)."),
    })
}

pub fn inspect_obj_bytes(bytes: &[u8], rel_path: &str) -> Value {
    let text = String::from_utf8_lossy(bytes);
    let mut bounds = BoundsTracker::default();
    let mut triangles = 0u64;
    for line in text.lines() {
        let trimmed = line.trim();
        if let Some(rest) = trimmed.strip_prefix("v ") {
            let nums: Vec<f64> = rest
                .split_whitespace()
                .filter_map(|t| t.parse::<f64>().ok())
                .collect();
            if nums.len() >= 3 {
                bounds.include_point([nums[0], nums[1], nums[2]]);
            }
        } else if let Some(rest) = trimmed.strip_prefix("f ") {
            let verts = rest.split_whitespace().count();
            if verts >= 3 {
                triangles += (verts as u64) - 2;
            }
        }
    }
    json!({
        "triangles": triangles,
        "has_rig": false,
        "palette": [],
        "stud_bounds": bounds.dimensions(),
        "tags": ["obj"],
        "summary": format!("OBJ mesh {rel_path} ({triangles} tris)."),
    })
}

fn should_skip_dir(name: &str) -> bool {
    matches!(
        name,
        ".git" | ".openro" | "node_modules" | "target" | "dist" | "__pycache__" | "chunks"
    )
}

fn collect_local_files(base: &Path, cur: &Path, out: &mut Vec<(PathBuf, String)>) {
    if out.len() >= 1500 {
        return;
    }
    let Ok(rd) = std::fs::read_dir(cur) else {
        return;
    };
    for ent in rd.flatten() {
        if out.len() >= 1500 {
            break;
        }
        let path = ent.path();
        let Ok(meta) = std::fs::symlink_metadata(&path) else {
            continue;
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        let name = ent.file_name().to_string_lossy().to_string();
        if meta.is_dir() {
            if !should_skip_dir(&name) {
                collect_local_files(base, &path, out);
            }
            continue;
        }
        if !meta.is_file() || meta.len() > MAX_REMOTE_BYTES as u64 {
            continue;
        }
        let Ok(rel) = path.strip_prefix(base) else {
            continue;
        };
        let rel_str = rel.to_string_lossy().replace('\\', "/");
        let low = rel_str.to_ascii_lowercase();
        if low.ends_with(".rbxm")
            || low.ends_with(".rbxmx")
            || low.ends_with(".rbxlx")
            || low.ends_with(".glb")
            || low.ends_with(".obj")
            || low.ends_with(".png")
            || low.ends_with(".jpg")
            || low.ends_with(".jpeg")
            || low.ends_with(".webp")
            || low.ends_with(".wav")
            || low.ends_with(".ogg")
        {
            out.push((path, rel_str));
        }
    }
}

pub fn index_local_assets(data_dir: &Path, project_dir: &Path) -> Result<Value, String> {
    let mut candidates: Vec<(PathBuf, String)> = Vec::new();
    collect_local_files(project_dir, project_dir, &mut candidates);

    let extra_packs = data_dir.join("local-packs");
    if extra_packs.is_dir() {
        let mut pack_files = Vec::new();
        collect_local_files(&extra_packs, &extra_packs, &mut pack_files);
        for (abs, rel) in pack_files {
            candidates.push((abs, format!("local-packs/{rel}")));
        }
    }

    let mut items = Vec::with_capacity(candidates.len());
    for (abs, rel) in candidates {
        let low = rel.to_ascii_lowercase();
        let bytes_len = std::fs::metadata(&abs).map(|m| m.len()).unwrap_or(0);
        let file_name = abs
            .file_name()
            .and_then(|s| s.to_str())
            .unwrap_or(&rel)
            .to_string();
        let kind;
        let mut triangles = 0u64;
        let mut has_rig = false;
        let mut has_vfx = false;
        let mut script_count = 0u64;
        let mut stud_bounds = Value::Null;
        let mut palette: Vec<String> = Vec::new();
        let mut tags: Vec<String> = Vec::new();
        let mut summary = format!("Project file {rel}");
        let mut preview_url: Option<String> = None;

        if low.ends_with(".rbxm") || low.ends_with(".rbxmx") || low.ends_with(".rbxlx") {
            kind = "3d";
            if let Ok(raw) = std::fs::read(&abs) {
                if let Ok(meta) = inspect_rbx_bytes(&raw, &rel) {
                    has_rig = meta["has_rig"].as_bool().unwrap_or(false);
                    has_vfx = meta["has_vfx"].as_bool().unwrap_or(false);
                    script_count = meta["script_count"].as_u64().unwrap_or(0);
                    stud_bounds = meta["stud_bounds"].clone();
                    palette = meta["palette"]
                        .as_array()
                        .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                        .unwrap_or_default();
                    tags = meta["tags"]
                        .as_array()
                        .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                        .unwrap_or_default();
                    summary = meta["summary"].as_str().unwrap_or(&summary).to_string();
                }
            }
        } else if low.ends_with(".glb") {
            kind = "3d";
            if let Ok(raw) = std::fs::read(&abs) {
                let meta = inspect_glb_bytes(&raw, &rel);
                triangles = meta["triangles"].as_u64().unwrap_or(0);
                has_rig = meta["has_rig"].as_bool().unwrap_or(false);
                stud_bounds = meta["stud_bounds"].clone();
                palette = meta["palette"]
                    .as_array()
                    .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                    .unwrap_or_default();
                tags = meta["tags"]
                    .as_array()
                    .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
                    .unwrap_or_default();
                summary = meta["summary"].as_str().unwrap_or(&summary).to_string();
            }
        } else if low.ends_with(".obj") {
            kind = "3d";
            if let Ok(raw) = std::fs::read(&abs) {
                let meta = inspect_obj_bytes(&raw, &rel);
                triangles = meta["triangles"].as_u64().unwrap_or(0);
                stud_bounds = meta["stud_bounds"].clone();
                tags = vec!["obj".to_string()];
                summary = meta["summary"].as_str().unwrap_or(&summary).to_string();
            }
        } else if low.ends_with(".wav") || low.ends_with(".ogg") {
            kind = "audio";
            tags = vec!["audio".to_string()];
        } else {
            kind = if low.contains("/ui/") || low.contains("icon") {
                "ui"
            } else {
                "art"
            };
            tags = vec![kind.to_string()];
            if !rel.starts_with("local-packs/") {
                preview_url = Some(format!("preview?path={}", percent_encode(&rel)));
            }
        }

        items.push(json!({
            "id": rel,
            "source": "local",
            "title": file_name,
            "path": rel,
            "kind": kind,
            "license": "Local Project Asset",
            "attribution": "Your workspace",
            "free": true,
            "bytes": bytes_len,
            "triangles": triangles,
            "has_rig": has_rig,
            "has_vfx": has_vfx,
            "script_count": script_count,
            "stud_bounds": stud_bounds,
            "palette": palette,
            "preview_url": preview_url,
            "tags": tags,
            "safe": true,
            "summary": summary,
        }));
    }

    let index_rel = ".openro/local-asset-index.json";
    let payload = json!({
        "ok": true,
        "count": items.len(),
        "items": items,
        "index_path": index_rel,
    });
    write_json_atomic(&project_dir.join(index_rel), &payload)?;
    Ok(payload)
}

pub fn search_local_assets(
    data_dir: &Path,
    project_dir: &Path,
    query: &str,
    limit: usize,
) -> Result<Value, String> {
    let index_path = project_dir.join(".openro/local-asset-index.json");
    let indexed = if let Ok(raw) = std::fs::read_to_string(&index_path) {
        serde_json::from_str::<Value>(&raw).ok()
    } else {
        None
    };
    let index_val = match indexed {
        Some(v) if v.get("items").and_then(Value::as_array).is_some() => v,
        _ => index_local_assets(data_dir, project_dir)?,
    };
    let tokens: Vec<String> = query
        .split(|c: char| !c.is_ascii_alphanumeric())
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
        .collect();
    let items: Vec<Value> = index_val
        .get("items")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default()
        .into_iter()
        .filter(|item| {
            if tokens.is_empty() {
                return true;
            }
            let hay = format!(
                "{} {} {} {}",
                item["title"].as_str().unwrap_or("").to_ascii_lowercase(),
                item["path"].as_str().unwrap_or("").to_ascii_lowercase(),
                item["summary"].as_str().unwrap_or("").to_ascii_lowercase(),
                item["tags"]
                    .as_array()
                    .map(|a| a.iter().filter_map(Value::as_str).collect::<Vec<_>>().join(" "))
                    .unwrap_or_default()
                    .to_ascii_lowercase()
            );
            tokens.iter().all(|t| hay.contains(t.as_str()))
        })
        .take(limit)
        .collect();
    Ok(json!({
        "ok": true,
        "source": "local",
        "count": items.len(),
        "items": items,
    }))
}

// ---------------------------------------------------------------------------
// Unified Facade (Search / Import / Packs)
// ---------------------------------------------------------------------------

pub fn library_search(data_dir: &Path, project_dir: &Path, args: &Value) -> Result<Value, String> {
    let query = args.get("query").and_then(Value::as_str).unwrap_or("").trim();
    let limit = args
        .get("limit")
        .and_then(Value::as_u64)
        .unwrap_or(18)
        .clamp(1, 60) as usize;
    let kind_filter = args
        .get("kind")
        .and_then(Value::as_str)
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty() && s != "all");

    let sources: Vec<String> = args
        .get("sources")
        .and_then(Value::as_array)
        .map(|a| {
            a.iter()
                .filter_map(Value::as_str)
                .map(|s| s.trim().to_ascii_lowercase())
                .filter(|s| !s.is_empty())
                .collect()
        })
        .filter(|v: &Vec<String>| !v.is_empty())
        .unwrap_or_else(|| {
            vec![
                "local".to_string(),
                "polyfork".to_string(),
                "creator_store".to_string(),
                "icons".to_string(),
                "cc0_packs".to_string(),
            ]
        });

    let mut items: Vec<Value> = Vec::new();
    let mut warnings: Vec<Value> = Vec::new();
    let mut counts: Map<String, Value> = Map::new();

    for src in &sources {
        match src.as_str() {
            "local" => match search_local_assets(data_dir, project_dir, query, limit) {
                Ok(v) => {
                    let list = v["items"].as_array().cloned().unwrap_or_default();
                    counts.insert("local".into(), json!(list.len()));
                    items.extend(list);
                }
                Err(e) => warnings.push(json!({ "source": "local", "warning": e })),
            },
            "polyfork" => {
                if kind_filter.as_deref().is_some_and(|k| k != "3d") {
                    counts.insert("polyfork".into(), json!(0));
                    continue;
                }
                let kit = args.get("kit").and_then(Value::as_str);
                let class = args.get("class").and_then(Value::as_str);
                match search_polyfork(data_dir, query, kit, class, limit) {
                    Ok(v) => {
                        let list = v["items"].as_array().cloned().unwrap_or_default();
                        counts.insert("polyfork".into(), json!(v["total"].as_u64().unwrap_or(list.len() as u64)));
                        items.extend(list);
                    }
                    Err(e) => warnings.push(json!({ "source": "polyfork", "warning": e })),
                }
            }
            "creator_store" => {
                let cs_cat = match kind_filter.as_deref() {
                    Some("audio") => Some("Audio"),
                    Some("ui") => Some("Decal"),
                    _ => args.get("category").and_then(Value::as_str),
                };
                match search_creator_store(data_dir, query, cs_cat, limit) {
                    Ok(v) => {
                        let list = v["items"].as_array().cloned().unwrap_or_default();
                        counts.insert("creator_store".into(), json!(v["total"].as_u64().unwrap_or(list.len() as u64)));
                        items.extend(list);
                    }
                    Err(e) => warnings.push(json!({ "source": "creator_store", "warning": e })),
                }
            }
            "icons" => {
                if kind_filter.as_deref().is_some_and(|k| k != "ui") {
                    counts.insert("icons".into(), json!(0));
                    continue;
                }
                let list = search_glossy_icons(query, limit);
                counts.insert("icons".into(), json!(list.len()));
                items.extend(list);
            }
            "cc0_packs" => {
                let list = search_cc0_packs(query, limit);
                counts.insert("cc0_packs".into(), json!(list.len()));
                items.extend(list);
            }
            "polyhaven" => {
                let ph_kind = if kind_filter.as_deref() == Some("3d") {
                    "models"
                } else {
                    "textures"
                };
                match crate::polyhaven::polyhaven_search(
                    data_dir,
                    &json!({ "kind": ph_kind, "query": query, "limit": limit }),
                ) {
                    Ok(v) => {
                        let raw = v["results"].as_array().cloned().unwrap_or_default();
                        let mapped: Vec<Value> = raw
                            .into_iter()
                            .map(|r| {
                                let id = r["asset_id"].as_str().unwrap_or("").to_string();
                                let name = r["name"].as_str().unwrap_or(&id).to_string();
                                json!({
                                    "id": id,
                                    "source": "polyhaven",
                                    "title": name,
                                    "kind": if ph_kind == "models" { "3d" } else { "art" },
                                    "license": "CC0",
                                    "attribution": "PolyHaven (polyhaven.com)",
                                    "free": true,
                                    "preview_url": r.get("thumb_url").cloned().unwrap_or(Value::Null),
                                    "tags": r.get("tags").cloned().unwrap_or_else(|| json!([])),
                                    "safe": true,
                                })
                            })
                            .collect();
                        counts.insert("polyhaven".into(), json!(mapped.len()));
                        items.extend(mapped);
                    }
                    Err(e) => warnings.push(json!({ "source": "polyhaven", "warning": e })),
                }
            }
            other => {
                warnings.push(json!({ "source": other, "warning": format!("unknown library source '{other}'") }));
            }
        }
    }

    if let Some(ref kf) = kind_filter {
        items.retain(|it| it["kind"].as_str().unwrap_or("") == kf);
    }

    Ok(json!({
        "ok": true,
        "query": query,
        "count": items.len(),
        "counts": counts,
        "items": items,
        "warnings": warnings,
    }))
}

pub fn library_import(
    data_dir: &Path,
    project_dir: &Path,
    bridge: Option<&Arc<StudioPluginBridge>>,
    args: &Value,
) -> Result<Value, String> {
    let source = args
        .get("source")
        .and_then(Value::as_str)
        .unwrap_or("")
        .trim()
        .to_ascii_lowercase();
    let asset_id = args
        .get("asset_id")
        .and_then(|v| v.as_str().map(String::from).or_else(|| v.as_u64().map(|n| n.to_string())))
        .unwrap_or_default();
    let name_opt = args.get("name").and_then(Value::as_str);

    match source.as_str() {
        "polyfork" => import_polyfork(data_dir, project_dir, &asset_id, name_opt),
        "creator_store" => {
            let parent = args.get("parent").and_then(Value::as_str).unwrap_or("Workspace");
            let strip = args.get("strip_scripts").and_then(Value::as_bool).unwrap_or(true);
            import_creator_store(project_dir, bridge, &asset_id, parent, strip)
        }
        "polyhaven" => {
            let kind = args.get("kind").and_then(Value::as_str).unwrap_or("model");
            let res = args.get("resolution").and_then(Value::as_str).unwrap_or("1k");
            crate::polyhaven::polyhaven_import(
                data_dir,
                project_dir,
                &json!({ "asset_id": asset_id, "kind": kind, "resolution": res }),
            )
        }
        "icons" => {
            let (glyph_from_id, pal_from_id) = asset_id
                .split_once(':')
                .unwrap_or(("star", "gold"));
            let glyph = args.get("glyph").and_then(Value::as_str).unwrap_or(glyph_from_id);
            let palette = args.get("palette").and_then(Value::as_str).unwrap_or(pal_from_id);
            let size = args.get("size").and_then(Value::as_u64).unwrap_or(256) as u32;
            generate_glossy_icon(project_dir, name_opt, glyph, palette, size)
        }
        "local" => {
            let clean = asset_id.trim();
            if clean.is_empty() || clean.contains("..") || clean.contains('\0') {
                return Err("invalid local asset path".to_string());
            }
            let full = project_dir.join(clean);
            if !full.is_file() {
                return Err(format!("local asset '{clean}' not found in project"));
            }
            Ok(json!({
                "ok": true,
                "source": "local",
                "path": clean,
                "note": "Asset is already present inside this project workspace.",
            }))
        }
        _ => Err(format!(
            "unsupported library source '{source}'; expected local|polyfork|creator_store|icons|polyhaven"
        )),
    }
}

pub fn library_packs(data_dir: &Path, project_dir: &Path) -> Value {
    let local_count = search_local_assets(data_dir, project_dir, "", 1500)
        .ok()
        .and_then(|v| v["count"].as_u64())
        .unwrap_or(0);
    let cc0 = list_cc0_packs();
    let cc0_total: u64 = cc0
        .iter()
        .filter_map(|p| p["asset_count"].as_u64())
        .sum();
    json!({
        "ok": true,
        "local_count": local_count,
        "polyfork_models": 3781,
        "polyfork_kits": 39,
        "glossy_icons": (GLOSSY_GLYPHS.len() * GLOSSY_PALETTES.len()),
        "cc0_pack_count": cc0.len(),
        "cc0_asset_count": cc0_total,
        "packs": cc0,
        "glyphs": GLOSSY_GLYPHS,
        "palettes": GLOSSY_PALETTES,
    })
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use crate::png_io::decode_rgba;

    fn temp_dir(tag: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let dir = crate::config::scratch_root()
            .join(format!("openro-lib-test-{tag}-{}-{nanos}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn https_allowlist_blocks_ssrf_and_http() {
        assert!(ensure_https_host("https://polyfork.dev/api/assets", ALLOWED_REMOTE_HOSTS).is_ok());
        assert!(ensure_https_host("https://apis.roblox.com/toolbox-service/v2/assets:search", ALLOWED_REMOTE_HOSTS).is_ok());
        assert!(ensure_https_host("http://polyfork.dev/api/assets", ALLOWED_REMOTE_HOSTS).is_err());
        assert!(ensure_https_host("https://127.0.0.1:8080/evil", ALLOWED_REMOTE_HOSTS).is_err());
        assert!(ensure_https_host("https://user:pass@polyfork.dev/x", ALLOWED_REMOTE_HOSTS).is_err());
        assert!(ensure_https_host("https://evil.example.com/x", ALLOWED_REMOTE_HOSTS).is_err());
    }

    #[test]
    fn polyfork_normalization_keeps_only_free_assets() {
        let payload = json!({
            "assets": [
                {
                    "id": "camp-water-jug-1aba54",
                    "title": "Camp Water Jug",
                    "class": "prop",
                    "triangles": 694,
                    "kit": "campground-lake-ad32b0",
                    "free": true,
                    "plan": "free",
                    "thumbnail": "https://polyfork.dev/files/camp-water-jug-1aba54/renders/hero.png",
                    "preview_glb": "https://polyfork.dev/cdn/camp-water-jug-1aba54-preview.glb",
                    "has_rig": true,
                    "has_ik": false
                },
                {
                    "id": "pro-only-asset",
                    "title": "Paid Asset",
                    "free": false,
                    "plan": "pro"
                }
            ]
        });
        let items = normalize_polyfork_search_items(&payload);
        assert_eq!(items.len(), 1);
        assert_eq!(items[0]["id"], "camp-water-jug-1aba54");
        assert_eq!(items[0]["license"], "CC BY 4.0");
        assert_eq!(items[0]["triangles"], 694);
        assert_eq!(items[0]["has_rig"], true);
    }

    #[test]
    fn creator_store_normalization_filters_paid_and_keeps_script_counts() {
        let payload = json!({
            "creatorStoreAssets": [
                {
                    "voting": { "upVotePercent": 93 },
                    "creator": { "name": "Owl4110", "verified": true },
                    "creatorStoreProduct": { "purchasePrice": { "quantity": { "significand": 0 } } },
                    "asset": {
                        "id": 1436053479u64,
                        "name": "One Gallon Water Jug",
                        "hasScripts": true,
                        "scriptCount": 2,
                        "objectMeshSummary": { "triangles": 2334 },
                        "categoryPath": "3d__props-and-decor"
                    }
                },
                {
                    "creator": { "name": "PaidDev" },
                    "creatorStoreProduct": { "purchasePrice": { "quantity": { "significand": 499 } } },
                    "asset": { "id": 999u64, "name": "Paid Pack" }
                }
            ]
        });
        let mut thumbs = HashMap::new();
        thumbs.insert(1436053479u64, "https://tr.rbxcdn.com/thumb.png".to_string());
        let items = normalize_creator_store_items(&payload, &thumbs, "3d");
        assert_eq!(items.len(), 1);
        assert_eq!(items[0]["id"], "1436053479");
        assert_eq!(items[0]["script_count"], 2);
        assert_eq!(items[0]["triangles"], 2334);
        assert_eq!(items[0]["preview_url"], "https://tr.rbxcdn.com/thumb.png");
    }

    #[test]
    fn glossy_icon_generator_writes_valid_256px_png() {
        let dir = temp_dir("icon");
        let res = generate_glossy_icon(&dir, Some("coin_badge"), "coin", "gold", 256).unwrap();
        assert_eq!(res["ok"], true);
        let rel = res["path"].as_str().unwrap();
        let bytes = std::fs::read(dir.join(rel)).unwrap();
        assert!(is_png_bytes(&bytes));
        let (w, h, rgba) = decode_rgba(&bytes).unwrap();
        assert_eq!((w, h), (256, 256));
        assert!(rgba.iter().any(|p| p[3] > 200));
        let _ = std::fs::remove_dir_all(&dir);
    }

    fn icon_hash(px: &[[u8; 4]], sz: usize, alpha_only: bool) -> Vec<bool> {
        let cell = sz / 16;
        let mut v = Vec::with_capacity(256);
        for cy in 0..16 {
            for cx in 0..16 {
                let mut sum = 0.0f32;
                for y in 0..cell {
                    for x in 0..cell {
                        let p = px[(cy * cell + y) * sz + cx * cell + x];
                        let a = p[3] as f32 / 255.0;
                        sum += if alpha_only { a } else { a * (0.3 * p[0] as f32 + 0.59 * p[1] as f32 + 0.11 * p[2] as f32) };
                    }
                }
                v.push(sum / (cell * cell) as f32);
            }
        }
        let mean = v.iter().sum::<f32>() / 256.0;
        v.into_iter().map(|x| x > mean).collect()
    }

    fn hamming(a: &[bool], b: &[bool]) -> usize {
        a.iter().zip(b).filter(|(x, y)| x != y).count()
    }

    #[test]
    fn glossy_default_icons_are_distinct_full_and_valid() {
        let mut full = Vec::new();
        let mut sil = Vec::new();
        for g in GLOSSY_GLYPHS {
            let (w, h, px) = render_glossy_icon_rgba(g, "auto", 256);
            let bytes = encode_rgba(w, h, &px);
            assert!(is_png_bytes(&bytes), "{g} png");
            let (mut x0, mut x1, mut y0, mut y1) = (w, 0, h, 0);
            for (i, p) in px.iter().enumerate() {
                if p[3] > 128 {
                    let (x, y) = (i as u32 % w, i as u32 / w);
                    x0 = x0.min(x);
                    x1 = x1.max(x);
                    y0 = y0.min(y);
                    y1 = y1.max(y);
                }
            }
            let ratio = ((x1 - x0 + 1).max(y1 - y0 + 1)) as f32 / w as f32;
            assert!((0.55..=0.95).contains(&ratio), "{g} fill ratio {ratio}");
            full.push((g, icon_hash(&px, 256, false)));
            sil.push((g, icon_hash(&px, 256, true)));
        }
        for i in 0..full.len() {
            for j in (i + 1)..full.len() {
                let dh = hamming(&full[i].1, &full[j].1);
                let ds = hamming(&sil[i].1, &sil[j].1);
                assert!(dh >= 12, "{} vs {} hash distance {dh}", full[i].0, full[j].0);
                assert!(ds >= 16, "{} vs {} silhouette distance {ds}", sil[i].0, sil[j].0);
            }
        }
    }

    #[test]
    fn glossy_unknown_inputs_fall_back_and_palettes_apply() {
        let a = render_glossy_icon_rgba("nonsense", "nonsense", 128);
        let b = render_glossy_icon_rgba("star", "auto", 128);
        assert_eq!(a.2, b.2);
        let ruby = render_glossy_icon_rgba("coin", "ruby", 128);
        let gold = render_glossy_icon_rgba("coin", "gold", 128);
        assert_ne!(ruby.2, gold.2);
        assert_eq!(glossy_glyph_for_name("icon_swords"), Some("sword"));
        assert_eq!(glossy_glyph_for_name("icon_nothing"), None);
        let t = std::time::Instant::now();
        let _ = render_glossy_icon_rgba("gear", "auto", 256);
        if !cfg!(debug_assertions) {
            assert!(t.elapsed().as_millis() < 30);
        }
    }

    #[test]
    fn local_indexer_inspects_rbxmx_glb_and_obj() {
        let dir = temp_dir("local");
        let data_dir = dir.join("data");
        std::fs::create_dir_all(dir.join("assets/meshes")).unwrap();
        let rbxmx = r#"<roblox version="4">
  <Item class="Model" referent="RBX0">
    <Properties><string name="Name">DragonEgg</string></Properties>
    <Item class="MeshPart" referent="RBX1">
      <Properties>
        <string name="Name">Shell</string>
        <Vector3 name="Size"><X>4</X><Y>6</Y><Z>4</Z></Vector3>
        <Color3 name="Color3"><R>0.9</R><G>0.2</G><B>0.2</B></Color3>
      </Properties>
      <Item class="ParticleEmitter" referent="RBX2"><Properties><string name="Name">Sparkles</string></Properties></Item>
    </Item>
  </Item>
</roblox>"#;
        std::fs::write(dir.join("assets/meshes/dragon_egg.rbxmx"), rbxmx).unwrap();
        std::fs::write(
            dir.join("assets/meshes/crate.obj"),
            "v 0 0 0\nv 2 0 0\nv 2 3 0\nv 0 3 4\nf 1 2 3\nf 1 3 4\n",
        )
        .unwrap();

        let gltf_json = br#"{"asset":{"version":"2.0"},"accessors":[{"count":6,"min":[0,0,0],"max":[2,4,2]}],"meshes":[{"primitives":[{"indices":0,"attributes":{"POSITION":0}}]}],"materials":[{"pbrMetallicRoughness":{"baseColorFactor":[0.1,0.6,0.9,1.0]}}],"skins":[{"joints":[0]}]}"#;
        let pad = (4 - (gltf_json.len() % 4)) % 4;
        let mut json_padded = gltf_json.to_vec();
        json_padded.resize(json_padded.len() + pad, b' ');
        let total_len = 12 + 8 + json_padded.len() as u32;
        let mut glb = Vec::new();
        glb.extend_from_slice(b"glTF");
        glb.extend_from_slice(&2u32.to_le_bytes());
        glb.extend_from_slice(&total_len.to_le_bytes());
        glb.extend_from_slice(&(json_padded.len() as u32).to_le_bytes());
        glb.extend_from_slice(b"JSON");
        glb.extend_from_slice(&json_padded);
        std::fs::write(dir.join("assets/meshes/pet.glb"), &glb).unwrap();

        let idx = index_local_assets(&data_dir, &dir).unwrap();
        assert_eq!(idx["count"], 3);
        let items = idx["items"].as_array().unwrap();

        let rbx = items.iter().find(|i| i["title"] == "dragon_egg.rbxmx").unwrap();
        assert_eq!(rbx["has_vfx"], true);
        assert_eq!(rbx["stud_bounds"], json!([4.0, 6.0, 4.0]));
        assert!(!rbx["palette"].as_array().unwrap().is_empty());

        let glb_item = items.iter().find(|i| i["title"] == "pet.glb").unwrap();
        assert_eq!(glb_item["triangles"], 2);
        assert_eq!(glb_item["has_rig"], true);
        assert_eq!(glb_item["stud_bounds"], json!([2.0, 4.0, 2.0]));

        let obj_item = items.iter().find(|i| i["title"] == "crate.obj").unwrap();
        assert_eq!(obj_item["triangles"], 2);
        assert_eq!(obj_item["stud_bounds"], json!([2.0, 3.0, 4.0]));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
