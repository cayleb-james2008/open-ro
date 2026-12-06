//! Reusable Studio Playbooks & Context-Aware Recommendations (`<data_dir>/studio_playbooks.json`).
//!
//! Stores verified game systems and craft recipes in a shared `0600` store and
//! ranks recommendations for an active project by mining its biome/realm,
//! existing Luau scripts, and installed systems.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::BTreeSet;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

pub const PLAYBOOKS_FILE: &str = "studio_playbooks.json";
pub const ADOPTED_DIR_REL: &str = ".openro/adopted-playbooks";

static TMP_SEQ: AtomicU64 = AtomicU64::new(1);

fn default_lifecycle_stage() -> String {
    "prototype".to_string()
}

fn default_build_pattern() -> String {
    "automate".to_string()
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct StudioPlaybook {
    pub id: String,
    pub title: String,
    pub category: String,
    pub summary: String,
    #[serde(default)]
    pub biomes: Vec<String>,
    #[serde(default)]
    pub tags: Vec<String>,
    #[serde(default)]
    pub script_patterns: Vec<String>,
    #[serde(default)]
    pub systems: Vec<String>,
    pub recipe_prompt: String,
    #[serde(default)]
    pub source_project: Option<String>,
    #[serde(default)]
    pub verified: bool,
    #[serde(default)]
    pub adoptions: u64,
    #[serde(default)]
    pub published_at_ms: u64,
    #[serde(default = "default_lifecycle_stage")]
    pub lifecycle_stage: String,
    #[serde(default = "default_build_pattern")]
    pub build_pattern: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct PlaybookRecommendation {
    pub playbook: StudioPlaybook,
    pub score: i32,
    pub already_installed: bool,
    pub match_reasons: Vec<String>,
}

fn now_ms() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn slugify_playbook_id(raw: &str) -> String {
    let mut out = String::new();
    let mut prev_dash = false;
    for ch in raw.trim().to_ascii_lowercase().chars() {
        if ch.is_ascii_alphanumeric() {
            out.push(ch);
            prev_dash = false;
        } else if (ch == '-' || ch == '_' || ch == ' ') && !out.is_empty() && !prev_dash {
            out.push(if ch == '_' { '_' } else { '-' });
            prev_dash = true;
        }
    }
    let trimmed = out.trim_matches(|c| c == '-' || c == '_').to_string();
    if trimmed.is_empty() {
        "custom-playbook".to_string()
    } else {
        trimmed.chars().take(64).collect()
    }
}

fn is_safe_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 64
        && !id.contains('/')
        && !id.contains('\\')
        && !id.contains("..")
        && id.chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
}

fn default_verified_playbooks() -> Vec<StudioPlaybook> {
    vec![
        StudioPlaybook {
            id: "datastore_profile_vault".to_string(),
            title: "DataStore Profile Vault".to_string(),
            category: "Persistence".to_string(),
            summary: "Session-locked DataStoreService persistence with BindToClose safety and retry backoff.".to_string(),
            biomes: vec!["sanctuary".into(), "skyisland".into(), "harbor".into(), "metro".into(), "citadel".into(), "valley".into()],
            tags: vec!["DataStoreService".into(), "BindToClose".into(), "persistence".into()],
            script_patterns: vec!["DataStoreService".into(), "BindToClose".into()],
            systems: vec!["datastore_profiles".into()],
            recipe_prompt: "Add a session-safe DataStoreService profile vault with pcall retries and game:BindToClose flush.".to_string(),
            source_project: Some("openro-builtin".into()),
            verified: true,
            adoptions: 0,
            published_at_ms: 0,
            lifecycle_stage: "production_kit".to_string(),
            build_pattern: "automate".to_string(),
        },
        StudioPlaybook {
            id: "dash_combat_hitstop".to_string(),
            title: "Dash & Hitstop Combat Loop".to_string(),
            category: "Combat".to_string(),
            summary: "Server-validated dash impulse, directional parry window, and crisp 40ms hitstop feedback.".to_string(),
            biomes: vec!["skyisland".into(), "citadel".into(), "sanctuary".into()],
            tags: vec!["combat".into(), "dash".into(), "RemoteEvent".into()],
            script_patterns: vec!["RemoteEvent".into(), "TweenService".into(), "UserInputService".into()],
            systems: vec!["dash_movement".into(), "combat_melee".into()],
            recipe_prompt: "Add server-authoritative dash movement and melee combo combat with hitstop and parry validation.".to_string(),
            source_project: Some("openro-builtin".into()),
            verified: true,
            adoptions: 0,
            published_at_ms: 0,
            lifecycle_stage: "studio_verified".to_string(),
            build_pattern: "upgrade".to_string(),
        },
        StudioPlaybook {
            id: "guided_onboarding_beacon".to_string(),
            title: "60-Second Onboarding Path".to_string(),
            category: "World".to_string(),
            summary: "Diegetic floor beam and waypoint markers guiding new players from spawn to the hero landmark.".to_string(),
            biomes: vec!["sanctuary".into(), "harbor".into(), "valley".into(), "metro".into(), "skyisland".into()],
            tags: vec!["onboarding".into(), "sightline".into(), "spawn".into()],
            script_patterns: vec!["CollectionService".into(), "TweenService".into()],
            systems: vec!["quest_tracker".into(), "portal_teleporter".into()],
            recipe_prompt: "Add a diegetic floor-beam onboarding guide leading from SpawnLocation to the first interactive station.".to_string(),
            source_project: Some("openro-builtin".into()),
            verified: true,
            adoptions: 0,
            published_at_ms: 0,
            lifecycle_stage: "studio_verified".to_string(),
            build_pattern: "invent".to_string(),
        },
        StudioPlaybook {
            id: "shop_rebirth_economy".to_string(),
            title: "Shop & Rebirth Economy".to_string(),
            category: "Economy".to_string(),
            summary: "Server-validated coin shop, multiplier upgrades, and rebirth progression with receipt logging.".to_string(),
            biomes: vec!["metro".into(), "harbor".into(), "valley".into()],
            tags: vec!["economy".into(), "shop".into(), "MarketplaceService".into()],
            script_patterns: vec!["RemoteFunction".into(), "MarketplaceService".into()],
            systems: vec!["shop".into(), "currency_hud".into()],
            recipe_prompt: "Add a server-authoritative coin shop and rebirth upgrade loop with RemoteFunction validation.".to_string(),
            source_project: Some("openro-builtin".into()),
            verified: true,
            adoptions: 0,
            published_at_ms: 0,
            lifecycle_stage: "production_kit".to_string(),
            build_pattern: "automate".to_string(),
        },
        StudioPlaybook {
            id: "weather_ambience_cycle".to_string(),
            title: "Dynamic Biome Weather & Lighting".to_string(),
            category: "World".to_string(),
            summary: "Smooth TweenService Atmosphere and Lighting transitions tuned to the active world biome.".to_string(),
            biomes: vec!["valley".into(), "harbor".into(), "sanctuary".into(), "skyisland".into()],
            tags: vec!["weather".into(), "lighting".into(), "atmosphere".into()],
            script_patterns: vec!["TweenService".into(), "RunService".into()],
            systems: vec!["weather_cycle".into(), "potions_weather".into()],
            recipe_prompt: "Add a dynamic Lighting and Atmosphere weather cycle with smooth TweenService transitions.".to_string(),
            source_project: Some("openro-builtin".into()),
            verified: true,
            adoptions: 0,
            published_at_ms: 0,
            lifecycle_stage: "studio_verified".to_string(),
            build_pattern: "upgrade".to_string(),
        },
        StudioPlaybook {
            id: "hud_token_framework".to_string(),
            title: "Responsive Studio HUD Shell".to_string(),
            category: "UI".to_string(),
            summary: "Clean StarterGui HUD wired to taste.dna.json typography and UITextSizeConstraint rules.".to_string(),
            biomes: vec!["sanctuary".into(), "harbor".into(), "metro".into(), "citadel".into(), "valley".into(), "skyisland".into()],
            tags: vec!["ui".into(), "hud".into(), "StarterGui".into()],
            script_patterns: vec!["StarterGui".into(), "UITextSizeConstraint".into()],
            systems: vec!["currency_hud".into(), "inventory_backpack".into()],
            recipe_prompt: "Add a token-driven StarterGui HUD shell with UITextSizeConstraint and 44px minimum touch targets.".to_string(),
            source_project: Some("openro-builtin".into()),
            verified: true,
            adoptions: 0,
            published_at_ms: 0,
            lifecycle_stage: "production_kit".to_string(),
            build_pattern: "automate".to_string(),
        },
        StudioPlaybook {
            id: "anime_2d_card_stopmotion".to_string(),
            title: "Anime 2D Card & 24 FPS Stop-Motion Stack".to_string(),
            category: "UI".to_string(),
            summary: "Direct-style Pinterest/ref card art (diverse angles, 2-arm QA), 1-poster R6 store art, Dual Skill Trees, blurred SanctumBackdrop 90% glass, and 3-slot 24 FPS 12-frame Stand Attacks with FX: FULL/FAST/OFF zero-slowdown AFK bypass.".to_string(),
            biomes: vec!["sanctuary".into(), "citadel".into(), "metro".into()],
            tags: vec!["anime".into(), "cards".into(), "skill-tree".into(), "stop-motion".into(), "24fps".into()],
            script_patterns: vec!["StandAttackPlayerKit".into(), "SkillTreeKit".into(), "SanctumBackdropKit".into(), "CinematicCutInKit".into()],
            systems: vec!["card_gacha_roller".into(), "card_battle_arena".into(), "deck_builder".into()],
            recipe_prompt: "Apply Law 11 (openro-quality/anime-art-forge + scripts/anime_art_forge.py): forge direct-style cards from verified human refs, chain 3x(2x2) 24 FPS 12-frame Stand Attacks + Cinematics (never --keep-tab), mount blurred SanctumBackdropKit behind 90%-opacity AnimeUiKit glass, and wire SkillTreeKit + StandAttackPlayerKit.".to_string(),
            source_project: Some("openro-builtin".into()),
            verified: true,
            adoptions: 0,
            published_at_ms: 0,
            lifecycle_stage: "production_kit".to_string(),
            build_pattern: "automate".to_string(),
        },
    ]
}

fn write_json_0600_atomic(path: &Path, val: &Value) -> Result<(), String> {
    if let Ok(meta) = std::fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() {
            return Err(format!("refusing symlink file {}", path.display()));
        }
    }
    let parent = path
        .parent()
        .ok_or_else(|| "playbook store missing parent".to_string())?;
    std::fs::create_dir_all(parent).map_err(|e| format!("create playbook dir: {e}"))?;
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let fname = path
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("playbooks");
    let tmp = parent.join(format!(".{fname}.tmp.{}.{seq}", std::process::id()));
    let text = serde_json::to_string_pretty(val).map_err(|e| format!("serialize playbooks: {e}"))?;
    #[cfg(unix)]
    let open_res = {
        use std::os::unix::fs::OpenOptionsExt;
        std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&tmp)
    };
    #[cfg(not(unix))]
    let open_res = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp);
    let mut f = open_res.map_err(|e| format!("create temp playbook file: {e}"))?;
    if let Err(e) = f.write_all(text.as_bytes()).and_then(|_| f.flush()) {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("write temp playbook file: {e}"));
    }
    drop(f);
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o600));
    }
    std::fs::rename(&tmp, path).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("rename playbook file: {e}")
    })
}

/// Load custom playbooks from `<data_dir>/studio_playbooks.json` merged with verified built-ins.
pub fn load_playbooks(data_dir: &Path) -> Vec<StudioPlaybook> {
    let store_path = data_dir.join(PLAYBOOKS_FILE);
    let mut custom: Vec<StudioPlaybook> = Vec::new();
    if let Ok(meta) = std::fs::symlink_metadata(&store_path) {
        if !meta.file_type().is_symlink() && meta.is_file() {
            if let Ok(raw) = std::fs::read_to_string(&store_path) {
                if let Ok(v) = serde_json::from_str::<Value>(&raw) {
                    if let Some(arr) = v.get("playbooks").and_then(|p| serde_json::from_value::<Vec<StudioPlaybook>>(p.clone()).ok()) {
                        custom = arr;
                    }
                }
            }
        }
    }
    let mut merged = custom;
    for builtin in default_verified_playbooks() {
        if !merged.iter().any(|p| p.id == builtin.id) {
            merged.push(builtin);
        }
    }
    merged
}

fn save_playbooks(data_dir: &Path, playbooks: &[StudioPlaybook]) -> Result<(), String> {
    let store_path = data_dir.join(PLAYBOOKS_FILE);
    write_json_0600_atomic(&store_path, &json!({ "playbooks": playbooks }))
}

fn string_list(body: &Value, key: &str) -> Vec<String> {
    body.get(key)
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default()
}

/// Publish a verified game system or craft recipe into `<data_dir>/studio_playbooks.json` (`0600`).
pub fn publish_playbook(
    data_dir: &Path,
    body: &Value,
    secrets: &[&str],
) -> Result<StudioPlaybook, String> {
    if body.get("verified").and_then(Value::as_bool) == Some(false) {
        return Err("Only verified game systems or craft recipes can be published as a Studio Playbook.".to_string());
    }
    let title = body
        .get("title")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "missing non-empty 'title'".to_string())?;
    let summary = body
        .get("summary")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "missing non-empty 'summary'".to_string())?;
    let category = body
        .get("category")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("Systems");
    let recipe_prompt = body
        .get("recipe_prompt")
        .or_else(|| body.get("prompt"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or(summary);

    let id = body
        .get("id")
        .and_then(Value::as_str)
        .map(slugify_playbook_id)
        .unwrap_or_else(|| slugify_playbook_id(title));
    if !is_safe_id(&id) {
        return Err("invalid playbook id".to_string());
    }

    let clean_title = crate::project_context::scrub_context_text(title, secrets);
    let clean_summary = crate::project_context::scrub_context_text(summary, secrets);
    let clean_prompt = crate::project_context::scrub_context_text(recipe_prompt, secrets);

    let lifecycle_stage = parse_lifecycle_stage(
        body.get("lifecycle_stage")
            .and_then(Value::as_str)
            .unwrap_or("studio_verified"),
    )?;
    let build_pattern = parse_build_pattern(
        body.get("build_pattern")
            .and_then(Value::as_str)
            .unwrap_or("automate"),
    )?;

    let mut list = load_playbooks(data_dir);
    let existing_adoptions = list
        .iter()
        .find(|p| p.id == id)
        .map(|p| p.adoptions)
        .unwrap_or(0);
    validate_graduation(&lifecycle_stage, true, existing_adoptions, body)?;
    let pb = StudioPlaybook {
        id: id.clone(),
        title: clean_title,
        category: category.to_string(),
        summary: clean_summary,
        biomes: string_list(body, "biomes"),
        tags: string_list(body, "tags"),
        script_patterns: string_list(body, "script_patterns"),
        systems: string_list(body, "systems"),
        recipe_prompt: clean_prompt,
        source_project: body
            .get("source_project")
            .or_else(|| body.get("project_id"))
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(str::to_string),
        verified: true,
        adoptions: existing_adoptions,
        published_at_ms: now_ms(),
        lifecycle_stage,
        build_pattern,
    };

    if let Some(pos) = list.iter().position(|p| p.id == id) {
        list[pos] = pb.clone();
    } else {
        list.insert(0, pb.clone());
    }
    save_playbooks(data_dir, &list)?;
    Ok(pb)
}

fn parse_lifecycle_stage(raw: &str) -> Result<String, String> {
    let low = raw.trim().to_ascii_lowercase();
    match low.as_str() {
        "prototype" | "studio_verified" | "production_kit" => Ok(low),
        _ => Err("lifecycle_stage must be prototype, studio_verified, or production_kit".to_string()),
    }
}

fn parse_build_pattern(raw: &str) -> Result<String, String> {
    let low = raw.trim().to_ascii_lowercase();
    match low.as_str() {
        "automate" | "upgrade" | "invent" => Ok(low),
        _ => Err("build_pattern must be automate, upgrade, or invent".to_string()),
    }
}

fn validate_graduation(
    target_stage: &str,
    verified: bool,
    adoptions: u64,
    body: &Value,
) -> Result<(), String> {
    if target_stage == "studio_verified" && !verified {
        return Err("cannot graduate to studio_verified without verified=true".to_string());
    }
    if target_stage == "production_kit" {
        let has_proof = body
            .get("proof_checks")
            .and_then(Value::as_array)
            .is_some_and(|a| !a.is_empty());
        if !verified || (adoptions == 0 && !has_proof) {
            return Err("cannot graduate to production_kit without verified=true and at least 1 adoption or proof_checks".to_string());
        }
    }
    Ok(())
}

/// Graduate a playbook across `prototype` -> `studio_verified` -> `production_kit`.
pub fn graduate_playbook(data_dir: &Path, body: &Value) -> Result<StudioPlaybook, String> {
    let id = body
        .get("id")
        .or_else(|| body.get("playbook_id"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "missing non-empty 'id'".to_string())?;
    let target_stage = parse_lifecycle_stage(
        body.get("lifecycle_stage")
            .and_then(Value::as_str)
            .ok_or_else(|| "missing 'lifecycle_stage'".to_string())?,
    )?;
    let mut list = load_playbooks(data_dir);
    let pos = list
        .iter()
        .position(|p| p.id == id)
        .ok_or_else(|| format!("unknown playbook '{id}'"))?;
    validate_graduation(&target_stage, list[pos].verified, list[pos].adoptions, body)?;
    list[pos].lifecycle_stage = target_stage;
    if let Some(bp) = body.get("build_pattern").and_then(Value::as_str) {
        list[pos].build_pattern = parse_build_pattern(bp)?;
    }
    let updated = list[pos].clone();
    save_playbooks(data_dir, &list)?;
    Ok(updated)
}

struct ProjectSignals {
    biome: String,
    genre: String,
    script_corpus: String,
    installed_tokens: BTreeSet<String>,
    adopted_ids: BTreeSet<String>,
}

fn scan_project_signals(project_dir: &Path) -> ProjectSignals {
    let mut biome = String::new();
    let mut genre = String::new();
    if let Ok(raw) = std::fs::read_to_string(project_dir.join("scene/scene_graph.json")) {
        if let Ok(v) = serde_json::from_str::<Value>(&raw) {
            if let Some(r) = v.get("realm").and_then(Value::as_str) {
                biome = r.trim().to_ascii_lowercase();
            }
        }
    }
    if let Ok(raw) = std::fs::read_to_string(project_dir.join(".openro/game-spec.json")) {
        if let Ok(v) = serde_json::from_str::<Value>(&raw) {
            if biome.is_empty() {
                if let Some(r) = v.get("realm").and_then(Value::as_str) {
                    biome = r.trim().to_ascii_lowercase();
                }
            }
            if let Some(g) = v.get("genre").and_then(Value::as_str) {
                genre = g.trim().to_ascii_lowercase();
            }
        }
    }

    let mut script_corpus = String::new();
    let mut installed_tokens = BTreeSet::new();
    let mut stack = vec![project_dir.to_path_buf()];
    let mut visited = 0usize;
    while let Some(dir) = stack.pop() {
        if visited >= 120 {
            break;
        }
        let Ok(rd) = std::fs::read_dir(&dir) else {
            continue;
        };
        let mut items: Vec<PathBuf> = rd.filter_map(Result::ok).map(|e| e.path()).collect();
        items.sort();
        for p in items {
            let Ok(meta) = std::fs::symlink_metadata(&p) else {
                continue;
            };
            if meta.file_type().is_symlink() {
                continue;
            }
            let name = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
            if meta.is_dir() {
                if !matches!(name, ".git" | ".openro" | "node_modules" | "target" | "build" | "Packages") {
                    stack.push(p);
                }
            } else if meta.is_file() {
                let low = name.to_ascii_lowercase();
                if low.ends_with(".luau") || low.ends_with(".lua") {
                    visited += 1;
                    let stem = low.trim_end_matches(".luau").trim_end_matches(".lua");
                    installed_tokens.insert(stem.to_string());
                    if let Ok(src) = std::fs::read_to_string(&p) {
                        let snippet: String = src.chars().take(4096).collect();
                        script_corpus.push_str(&low);
                        script_corpus.push('\n');
                        script_corpus.push_str(&snippet.to_ascii_lowercase());
                        script_corpus.push('\n');
                    }
                }
            }
        }
    }

    let mut adopted_ids = BTreeSet::new();
    if let Ok(rd) = std::fs::read_dir(project_dir.join(ADOPTED_DIR_REL)) {
        for e in rd.flatten() {
            if let Some(stem) = e.path().file_stem().and_then(|s| s.to_str()) {
                adopted_ids.insert(stem.to_string());
            }
        }
    }

    ProjectSignals {
        biome,
        genre,
        script_corpus,
        installed_tokens,
        adopted_ids,
    }
}

/// Rank Studio Playbooks for a project based on biome, existing scripts, and installed systems.
pub fn recommend_playbooks(
    data_dir: &Path,
    project_id: Option<&str>,
    project_dir: Option<&Path>,
    limit: usize,
) -> Value {
    let playbooks = load_playbooks(data_dir);
    let signals = project_dir.map(scan_project_signals);
    let mut ranked: Vec<PlaybookRecommendation> = playbooks
        .into_iter()
        .filter(|pb| pb.verified)
        .map(|pb| {
            let mut score = 10i32;
            let mut reasons = Vec::new();
            let mut already_installed = false;

            if let Some(sig) = &signals {
                if sig.adopted_ids.contains(&pb.id) {
                    already_installed = true;
                    reasons.push("Already adopted in project".to_string());
                }
                if !sig.biome.is_empty()
                    && pb.biomes.iter().any(|b| b.eq_ignore_ascii_case(&sig.biome))
                {
                    score += if pb.biomes.len() <= 3 { 45 } else { 35 };
                    reasons.push(format!("Matches {} world biome", sig.biome));
                }
                if pb.source_project.as_deref() != Some("openro-builtin") {
                    score += 8;
                    reasons.push("Studio-published playbook".to_string());
                }
                if !sig.genre.is_empty()
                    && (pb.category.to_ascii_lowercase().contains(&sig.genre)
                        || pb.tags.iter().any(|t| t.eq_ignore_ascii_case(&sig.genre))
                        || pb.summary.to_ascii_lowercase().contains(&sig.genre))
                {
                    score += 25;
                    reasons.push(format!("Aligned with {} genre", sig.genre));
                }
                for pat in &pb.script_patterns {
                    if sig.script_corpus.contains(&pat.to_ascii_lowercase()) {
                        score += 12;
                        reasons.push(format!("Complements `{pat}` scripts"));
                    }
                }
                for sys in &pb.systems {
                    let norm = sys.replace('_', "").to_ascii_lowercase();
                    if sig
                        .installed_tokens
                        .iter()
                        .any(|tok| tok.replace('_', "").contains(&norm))
                    {
                        already_installed = true;
                    }
                }
                if already_installed {
                    score -= 30;
                } else {
                    score += 15;
                    reasons.push("Missing capability in workspace".to_string());
                }
            } else {
                reasons.push("Verified Studio Playbook".to_string());
            }

            score += (pb.adoptions.min(10) as i32) * 2;
            if reasons.is_empty() {
                reasons.push("Verified Studio recipe".to_string());
            }

            PlaybookRecommendation {
                playbook: pb,
                score,
                already_installed,
                match_reasons: reasons,
            }
        })
        .collect();

    ranked.sort_by(|a, b| {
        b.score
            .cmp(&a.score)
            .then_with(|| a.already_installed.cmp(&b.already_installed))
            .then_with(|| a.playbook.id.cmp(&b.playbook.id))
    });
    ranked.truncate(limit.clamp(1, 32));

    json!({
        "ok": true,
        "project_id": project_id,
        "biome": signals.as_ref().map(|s| s.biome.as_str()).filter(|s| !s.is_empty()),
        "genre": signals.as_ref().map(|s| s.genre.as_str()).filter(|s| !s.is_empty()),
        "recommendations": ranked,
    })
}

/// Record adoption of a verified Studio Playbook into `<project>/.openro/adopted-playbooks/<id>.json`.
pub fn adopt_playbook(
    data_dir: &Path,
    project_id: Option<&str>,
    project_dir: Option<&Path>,
    playbook_id: &str,
) -> Result<Value, String> {
    let clean_id = playbook_id.trim();
    if !is_safe_id(clean_id) {
        return Err("invalid playbook id".to_string());
    }
    let mut list = load_playbooks(data_dir);
    let Some(pos) = list.iter().position(|p| p.id == clean_id) else {
        return Err(format!("unknown playbook '{clean_id}'"));
    };
    list[pos].adoptions = list[pos].adoptions.saturating_add(1);
    let adopted = list[pos].clone();
    save_playbooks(data_dir, &list)?;

    let mut receipt_path: Option<PathBuf> = None;
    if let Some(dir) = project_dir {
        let target = dir.join(ADOPTED_DIR_REL).join(format!("{clean_id}.json"));
        let receipt = json!({
            "playbook_id": adopted.id,
            "title": adopted.title,
            "category": adopted.category,
            "recipe_prompt": adopted.recipe_prompt,
            "systems": adopted.systems,
            "adopted_at_ms": now_ms(),
        });
        write_json_0600_atomic(&target, &receipt)?;
        receipt_path = Some(target);
    }

    Ok(json!({
        "ok": true,
        "project_id": project_id,
        "playbook": adopted,
        "receipt_path": receipt_path.map(|p| p.to_string_lossy().into_owned()),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn publish_recommend_and_adopt_playbooks() {
        let root = crate::config::scratch_root().join(format!("openro-pb-unit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let data_dir = root.join("data");
        let proj = root.join("proj");
        std::fs::create_dir_all(proj.join("scene")).unwrap();
        std::fs::create_dir_all(proj.join("src/server")).unwrap();
        std::fs::write(proj.join("scene/scene_graph.json"), r#"{"realm":"skyisland"}"#).unwrap();
        std::fs::write(proj.join("src/server/Data.luau"), "local ds = game:GetService('DataStoreService')").unwrap();

        let err = publish_playbook(
            &data_dir,
            &json!({"title":"Unverified","summary":"test","verified":false}),
            &[],
        )
        .unwrap_err();
        assert!(err.contains("verified"));

        let pb = publish_playbook(
            &data_dir,
            &json!({
                "title": "Sky Island Grappling Hook",
                "category": "Movement",
                "summary": "Verified grappling hook for skyisland vertical traversal",
                "biomes": ["skyisland"],
                "script_patterns": ["DataStoreService"],
                "systems": ["grappling_hook"],
                "verified": true
            }),
            &[],
        )
        .unwrap();
        assert_eq!(pb.id, "sky-island-grappling-hook");

        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(data_dir.join(PLAYBOOKS_FILE))
                .unwrap()
                .permissions()
                .mode()
                & 0o777;
            assert_eq!(mode, 0o600);
        }

        let rec = recommend_playbooks(&data_dir, Some("proj"), Some(&proj), 5);
        let list = rec["recommendations"].as_array().unwrap();
        assert!(!list.is_empty());
        assert_eq!(list[0]["playbook"]["id"], "sky-island-grappling-hook");

        let adopted = adopt_playbook(&data_dir, Some("proj"), Some(&proj), "sky-island-grappling-hook").unwrap();
        assert_eq!(adopted["playbook"]["adoptions"], 1);
        assert!(proj.join(".openro/adopted-playbooks/sky-island-grappling-hook.json").is_file());

        let _ = std::fs::remove_dir_all(&root);
    }
}
