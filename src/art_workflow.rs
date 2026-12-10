//! The owner's saved way of making a kind of art (thumbnails, pixel sprites, sprite sheets).
//! The agent follows a saved workflow instead of free-prompting, so every new image comes
//! from the recipe the owner likes. Stored per owner in `<dir>/art-workflows.json`; nothing
//! here generates or spends anything.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::Mutex;

const FILE: &str = "art-workflows.json";
const MAX_WORKFLOWS: usize = 12;
const MAX_INPUTS: usize = 6;
const ROBLOX_MAX_SHEET_DIM: u32 = 1024;
const ROBLOX_MIN_PIXEL_SCALE: u32 = 4;
const ROBLOX_MAX_PIXEL_SCALE: u32 = 8;
static LOCK: Mutex<()> = Mutex::new(());

const SAFETY: &str = "No blood, gore or substances. Run the content-safety check before upload.";
const ANCHORS: &str = "Also attach the earlier accepted images of this set as style anchors; a new image is based on them, never made from words alone.";

pub const BUILTIN_PRESETS: [&str; 4] = [
    "single-sheet-character",
    "pixel-codeart-native",
    "poster-character-swap",
    "pixel-sprite-forge",
];

#[derive(Clone, Debug, Default)]
struct WorkflowStore {
    preferred: Option<String>,
    workflows: Vec<Value>,
}

/// Recipes that ship with Open-Ro; the owner picks one with `save_preset`.
pub fn preset(name: &str) -> Option<Value> {
    match name {
        "single-sheet-character" => Some(json!({
            "name": "single-sheet-character",
            "applies_to": "pixel_sprite",
            "pipeline": "agent-sprite-forge/single-sheet-4x2",
            "inputs": [
                { "role": "character_ref", "what": "REQUIRED on-disk character design reference art (fit, hair, accessories, held weapons; ACX-style public titles only)" },
                { "role": "attack_ref", "what": "optional on-disk canonical attack/weapon stance reference" },
                { "role": "style_ref", "what": "optional cast pixel-style anchor (copy ONLY pixel grid scale, outline weight, and shading style — NEVER pose, outfit, weapon, or attack)" }
            ],
            "prompt": "1-call 4x2 character sprite sheet workflow: generate ONE evenly spaced 4x2 pixel-art sprite sheet on a flat solid chroma-key backdrop (#00FF00 green, or #FF00FF magenta for green characters; zero grid lines, zero text, zero drop shadows) with CLEAN CHARACTER BODY, OUTFIT, HELD WEAPON, AND POSE ONLY — ZERO baked-in projectiles, flying beams, blasts, or wide shockwaves extending beyond the character's body/weapon stance. Row 1 = 4-frame idle stance (locked foot baseline) and Row 2 = 4-frame clean attack pose (windup -> lunge/aim -> strike/release pose -> recovery), plus 1 matching 3:4 pixel bust portrait. Generate projectiles, flying slashes, beams, and hit bursts as SEPARATE VFX assets (codeart2d fx_build.py or standalone pixel VFX sprites) spawned at the atlas release_anchor and rotated/tweened dynamically across any arena distance or direction. Then run POST /api/art/sprite-sheet-slice (or openro-rs pixel-slice / pixel_slice_sheet) to slice, chroma-key to binary alpha, snap to shared 1x lattice, OKLab-quantize, foot-lock, compute release_anchor, flag any attack frame wider than 1.6x idle width (baked-VFX QC), pack into <= 1024px Roblox Pixelated sheet + ImageRectOffset atlas, and verify content_safety.",
            "roblox": {
                "resample_mode": "Pixelated",
                "resample_enum": "Enum.ResamplerMode.Pixelated",
                "integer_scale_range": [ROBLOX_MIN_PIXEL_SCALE, ROBLOX_MAX_PIXEL_SCALE],
                "max_dimension": ROBLOX_MAX_SHEET_DIM,
                "sheet_properties": ["ImageRectOffset", "ImageRectSize"],
                "grid": [4, 2],
                "separate_vfx": true,
                "max_attack_width_ratio": 1.6
            }
        })),
        "pixel-codeart-native" => Some(json!({
            "name": "pixel-codeart-native",
            "applies_to": "pixel_sprite",
            "pipeline": "agent-sprite-forge/3-lane-hybrid",
            "art_source": "code",
            "external_image_model_allowed": false,
            "inputs": [
                { "role": "pixelspec_or_fx", "what": "Lane 2 (UI/FX/tiles/parallax): codeart2d PixelSpec, fx.v1, autotile, parallax, or crisp SVG rendered via render_pixel_sprite / POST /api/art/pixel-render / openro-rs pixel-render (zero image model, preserves codeart-meta.json)" },
                { "role": "character_style_anchor", "what": "Lane 1 (anime character portraits & combat/idle sprites): generate2dsprite (pixel_look.py + master_still.py + pixel_motion.py) with existing card design ref + pixel style anchors via POST /api/art/generate" }
            ],
            "prompt": "3-lane hybrid pixel workflow: (1) Anime character portraits & combat/idle sprites use generate2dsprite ruler-locked pixel gen (pixel_look.py ask-redraw/ask-cast/ask-pose + master_still.py + pixel_motion.py) via POST /api/art/generate with identity ref + style anchors; (2) Pixel UI frames, icons, chests, currency, attack slash/impact FX, autotiles, and tower parallax use codeart2d zero-image-gen via render_pixel_sprite / POST /api/art/pixel-render / openro-rs pixel-render preserving codeart-meta.json (art_source: \"code\") + pixel_qa; (3) Thumbnails, pack banners, and store ads use poster-character-swap. Export all pixel sheets nearest-neighbor (<= 1024px) with ResampleMode = Enum.ResamplerMode.Pixelated and ImageRectOffset/ImageRectSize, and pass content_safety.",
            "roblox": {
                "resample_mode": "Pixelated",
                "resample_enum": "Enum.ResamplerMode.Pixelated",
                "integer_scale_range": [ROBLOX_MIN_PIXEL_SCALE, ROBLOX_MAX_PIXEL_SCALE],
                "max_dimension": ROBLOX_MAX_SHEET_DIM,
                "sheet_properties": ["ImageRectOffset", "ImageRectSize"],
                "require_codeart_meta": true
            }
        })),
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
        "pixel-sprite-forge" => Some(json!({
            "name": "pixel-sprite-forge",
            "applies_to": "pixel_sprite",
            "pipeline": "agent-sprite-forge/generate2dsprite",
            "inputs": [
                { "role": "style_anchor", "what": "approved 1x master sprite or earlier accepted pixel-art set asset (required; never generate from words alone)" },
                { "role": "identity_ref", "what": "character or subject design reference (real anime designs allowed; public names use ACX-style titles only)" },
                { "role": "palette_ruler", "what": "shared set palette / height ruler from generate2dsprite (pixel_look.py / master_still.py)" }
            ],
            "prompt": "Use agent-sprite-forge (generate2dsprite): approve one real 1x master still per character (<= 48 colors, closed outline, binary alpha, zero dithering), attach the style_anchor and earlier accepted set assets on every subsequent generation (pixel_look.py ask-cast --master), and fix near-misses by editing the approved still instead of re-rolling. Export sheets via export_engine.py --target aseprite-json, upscale nearest-neighbor 4x-8x (<= 1024px), and render in Roblox with ResampleMode = Enum.ResamplerMode.Pixelated and ImageRectOffset/ImageRectSize.",
            "roblox": {
                "resample_mode": "Pixelated",
                "resample_enum": "Enum.ResamplerMode.Pixelated",
                "integer_scale_range": [ROBLOX_MIN_PIXEL_SCALE, ROBLOX_MAX_PIXEL_SCALE],
                "max_dimension": ROBLOX_MAX_SHEET_DIM,
                "sheet_properties": ["ImageRectOffset", "ImageRectSize"],
                "require_style_anchor": true
            }
        })),
        _ => None,
    }
}

/// Locate the audited `generate2dsprite` skill directory (`0x0funky/agent-sprite-forge`) if installed.
pub fn resolve_generate2dsprite_dir() -> Option<PathBuf> {
    if let Ok(raw) = std::env::var("OPENRO_SPRITE_FORGE_DIR") {
        let p = PathBuf::from(raw.trim());
        if p.join("SKILL.md").is_file() {
            return Some(p);
        }
        if p.join("skills/generate2dsprite/SKILL.md").is_file() {
            return Some(p.join("skills/generate2dsprite"));
        }
        if p.join("generate2dsprite/SKILL.md").is_file() {
            return Some(p.join("generate2dsprite"));
        }
    }
    if let Some(home) = crate::tool_adapters::user_home_dir() {
        for cand in [
            home.join(".skill-library/packs/agent-sprite-forge/generate2dsprite"),
            home.join(".agents/skills/generate2dsprite"),
            home.join(".claude/skills/generate2dsprite"),
            home.join(".codex/skills/generate2dsprite"),
        ] {
            if cand.join("SKILL.md").is_file() {
                return Some(cand);
            }
        }
    }
    None
}

fn load_state(dir: &Path) -> WorkflowStore {
    let Ok(raw) = std::fs::read_to_string(dir.join(FILE)) else {
        return WorkflowStore::default();
    };
    let Ok(v) = serde_json::from_str::<Value>(&raw) else {
        return WorkflowStore::default();
    };
    match v {
        Value::Array(arr) => WorkflowStore { preferred: None, workflows: arr },
        Value::Object(obj) => WorkflowStore {
            preferred: obj
                .get("preferred")
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(String::from),
            workflows: obj
                .get("workflows")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default(),
        },
        _ => WorkflowStore::default(),
    }
}

fn load(dir: &Path) -> Vec<Value> {
    load_state(dir).workflows
}

fn store_state(dir: &Path, state: &WorkflowStore) -> Result<(), String> {
    std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let tmp = dir.join(format!(".{FILE}.tmp"));
    let val = json!({
        "preferred": state.preferred,
        "workflows": state.workflows,
    });
    std::fs::write(&tmp, serde_json::to_vec_pretty(&val).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, dir.join(FILE)).map_err(|e| e.to_string())
}

fn text(v: &Value, key: &str, max: usize) -> Result<String, String> {
    let t = v[key].as_str().unwrap_or("").trim();
    if t.is_empty() || t.chars().count() > max {
        return Err(format!("{key} is needed (up to {max} characters)"));
    }
    Ok(t.to_string())
}

fn valid_slug(name: &str) -> Result<String, String> {
    let t = name.trim();
    if t.is_empty() || t.chars().count() > 40 {
        return Err("name is needed (up to 40 characters)".into());
    }
    if !t.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
        return Err("name uses letters, digits, - and _ only".into());
    }
    Ok(t.to_string())
}

fn normalize_workflow(mut w: Value) -> Result<Value, String> {
    let name = text(&w, "name", 40)?;
    valid_slug(&name)?;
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
    Ok(w)
}

fn put(dir: &Path, w: Value, mark_preferred: bool) -> Result<Value, String> {
    let w = normalize_workflow(w)?;
    let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let mut state = load_state(dir);
    state.workflows.retain(|x| x["name"] != w["name"]);
    if state.workflows.len() >= MAX_WORKFLOWS {
        return Err(format!("{MAX_WORKFLOWS} workflows are saved; remove one first"));
    }
    if mark_preferred {
        state.preferred = w["name"].as_str().map(String::from);
    }
    state.workflows.push(w.clone());
    store_state(dir, &state)?;
    Ok(w)
}

/// Return the owner's saved preferred workflow slug, if any.
pub fn preferred(dir: &Path) -> Option<String> {
    load_state(dir).preferred
}

/// Save or clear the owner's preferred art workflow in `<dir>/art-workflows.json`.
/// If `name` matches a built-in preset that is not saved yet, it is automatically added.
pub fn set_preferred(dir: &Path, name: Option<&str>) -> Result<Option<String>, String> {
    let clean = name
        .map(str::trim)
        .filter(|s| !s.is_empty() && !matches!(s.to_ascii_lowercase().as_str(), "none" | "default"));
    let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let mut state = load_state(dir);
    let Some(target) = clean else {
        state.preferred = None;
        store_state(dir, &state)?;
        return Ok(None);
    };
    let slug = valid_slug(target)?;
    let exists = state.workflows.iter().any(|w| w["name"] == slug.as_str());
    if !exists {
        if let Some(p) = preset(&slug).map(normalize_workflow).transpose()? {
            if state.workflows.len() >= MAX_WORKFLOWS {
                return Err(format!("{MAX_WORKFLOWS} workflows are saved; remove one first"));
            }
            state.workflows.push(p);
        } else {
            return Err(format!("unknown art workflow '{slug}'; save it first or pick a built-in preset ({})", BUILTIN_PRESETS.join(", ")));
        }
    }
    state.preferred = Some(slug.clone());
    store_state(dir, &state)?;
    Ok(Some(slug))
}

/// Convert an `agent-sprite-forge` Aseprite JSON atlas (`export_engine.py --target aseprite-json`)
/// into Roblox-ready integer-scaled (4x-8x, <= 1024px) `ResampleMode = Pixelated`,
/// `ImageRectOffset`, and `ImageRectSize` metadata + Luau playback table.
pub fn build_roblox_atlas_from_aseprite_json(
    aseprite: &Value,
    requested_scale: Option<u32>,
    title: Option<&str>,
) -> Result<Value, String> {
    if let Some(t) = title.map(str::trim).filter(|s| !s.is_empty()) {
        crate::content_safety::require_titles("sprite atlas title", t).map_err(|e| e.msg)?;
    }
    let meta = aseprite.get("meta").and_then(Value::as_object).ok_or("aseprite_json requires meta.size.{w,h}")?;
    let size = meta.get("size").and_then(Value::as_object).ok_or("aseprite_json requires meta.size.{w,h}")?;
    let src_w = size.get("w").and_then(Value::as_u64).ok_or("meta.size.w is required")? as u32;
    let src_h = size.get("h").and_then(Value::as_u64).ok_or("meta.size.h is required")? as u32;
    if src_w == 0 || src_h == 0 {
        return Err("meta.size dimensions must be > 0".into());
    }

    let scale = match requested_scale {
        Some(s) => {
            if !(ROBLOX_MIN_PIXEL_SCALE..=ROBLOX_MAX_PIXEL_SCALE).contains(&s) {
                return Err(format!(
                    "Roblox pixel scale must be an integer between {ROBLOX_MIN_PIXEL_SCALE} and {ROBLOX_MAX_PIXEL_SCALE} (got {s})"
                ));
            }
            if src_w.saturating_mul(s) > ROBLOX_MAX_SHEET_DIM || src_h.saturating_mul(s) > ROBLOX_MAX_SHEET_DIM {
                return Err(format!(
                    "scaled sheet {}x{} at {s}x exceeds Roblox's {ROBLOX_MAX_SHEET_DIM}x{ROBLOX_MAX_SHEET_DIM} upload limit",
                    src_w * s,
                    src_h * s
                ));
            }
            s
        }
        None => (ROBLOX_MIN_PIXEL_SCALE..=ROBLOX_MAX_PIXEL_SCALE)
            .rev()
            .find(|&s| src_w.saturating_mul(s) <= ROBLOX_MAX_SHEET_DIM && src_h.saturating_mul(s) <= ROBLOX_MAX_SHEET_DIM)
            .ok_or_else(|| {
                format!(
                    "1x sheet {src_w}x{src_h} cannot fit in {ROBLOX_MAX_SHEET_DIM}x{ROBLOX_MAX_SHEET_DIM} at {ROBLOX_MIN_PIXEL_SCALE}x-{ROBLOX_MAX_PIXEL_SCALE}x; split frames across smaller sheets"
                )
            })?,
    };

    let raw_frames = aseprite
        .get("frames")
        .and_then(Value::as_array)
        .ok_or("aseprite_json requires a frames array")?;
    if raw_frames.is_empty() {
        return Err("aseprite_json.frames cannot be empty".into());
    }

    let mut scaled_frames = Vec::with_capacity(raw_frames.len());
    let mut luau_rows = Vec::with_capacity(raw_frames.len());
    for (idx, entry) in raw_frames.iter().enumerate() {
        let name = entry
            .get("filename")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(String::from)
            .unwrap_or_else(|| idx.to_string());
        crate::content_safety::require_titles(&format!("sprite frame '{name}'"), &name).map_err(|e| e.msg)?;
        let fr = entry
            .get("frame")
            .and_then(Value::as_object)
            .ok_or_else(|| format!("frame[{idx}] missing frame rect"))?;
        let x = fr.get("x").and_then(Value::as_u64).ok_or_else(|| format!("frame[{idx}].frame.x missing"))? as u32;
        let y = fr.get("y").and_then(Value::as_u64).ok_or_else(|| format!("frame[{idx}].frame.y missing"))? as u32;
        let w = fr.get("w").and_then(Value::as_u64).ok_or_else(|| format!("frame[{idx}].frame.w missing"))? as u32;
        let h = fr.get("h").and_then(Value::as_u64).ok_or_else(|| format!("frame[{idx}].frame.h missing"))? as u32;
        if w == 0 || h == 0 || x.saturating_add(w) > src_w || y.saturating_add(h) > src_h {
            return Err(format!("frame[{idx}] rect ({x},{y},{w},{h}) is out of bounds for {src_w}x{src_h}"));
        }
        let duration_ms = entry.get("duration").and_then(Value::as_u64).unwrap_or(100);
        let (ox, oy, sw, sh) = (x * scale, y * scale, w * scale, h * scale);
        scaled_frames.push(json!({
            "name": name,
            "image_rect_offset": [ox, oy],
            "image_rect_size": [sw, sh],
            "duration_ms": duration_ms,
        }));
        let safe_luau_name = name.replace('\\', "\\\\").replace('"', "\\\"");
        luau_rows.push(format!(
            "    {{ name = \"{safe_luau_name}\", offset = Vector2.new({ox}, {oy}), size = Vector2.new({sw}, {sh}), duration = {:.4} }},",
            duration_ms as f64 / 1000.0
        ));
    }

    let animations: Vec<Value> = meta
        .get("frameTags")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter_map(|tag| {
            let tname = tag.get("name")?.as_str()?;
            let from = tag.get("from")?.as_u64()?;
            let to = tag.get("to")?.as_u64()?;
            let looped = tag.get("repeat").and_then(Value::as_str) != Some("1");
            Some(json!({
                "name": tname,
                "from": from,
                "to": to,
                "looped": looped,
                "direction": tag.get("direction").and_then(Value::as_str).unwrap_or("forward"),
            }))
        })
        .collect();

    let sheet_w = src_w * scale;
    let sheet_h = src_h * scale;
    let luau_snippet = format!(
        "-- Apply to pixel-art ImageLabel / ImageButton\nimageLabel.ResampleMode = Enum.ResamplerMode.Pixelated\nlocal FRAMES = {{\n{}\n}}\n-- imageLabel.ImageRectOffset = frame.offset\n-- imageLabel.ImageRectSize = frame.size",
        luau_rows.join("\n")
    );

    Ok(json!({
        "resample_mode": "Pixelated",
        "resample_enum": "Enum.ResamplerMode.Pixelated",
        "integer_scale": scale,
        "max_dimension": ROBLOX_MAX_SHEET_DIM,
        "source_size": [src_w, src_h],
        "sheet_size": [sheet_w, sheet_h],
        "frames": scaled_frames,
        "animations": animations,
        "luau_snippet": luau_snippet,
    }))
}

/// Saved workflows for one kind of art, e.g. `thumbnail` or `pixel_sprite`.
pub fn for_kind(dir: &Path, kind: &str) -> Vec<Value> {
    let norm = kind.trim().to_ascii_lowercase();
    load(dir)
        .into_iter()
        .filter(|w| {
            let applies = w["applies_to"].as_str().unwrap_or("").to_ascii_lowercase();
            applies == norm
                || (applies == "pixel_sprite"
                    && matches!(norm.as_str(), "sprite" | "pixel" | "sprite_sheet" | "pixel_character" | "pixel_icon"))
        })
        .collect()
}

pub fn tool(dir: &Path, args: &Value) -> Result<Value, String> {
    let mut result: Value = match args["action"].as_str().unwrap_or("list") {
        "list" => {
            let state = load_state(dir);
            Ok(json!({
                "saved": state.workflows,
                "preferred": state.preferred,
                "presets": BUILTIN_PRESETS,
                "generate2dsprite_dir": resolve_generate2dsprite_dir().map(|p| p.to_string_lossy().to_string()),
                "codeart2d_dir": crate::codeart_pixel::resolve_codeart2d_dir().map(|p| p.to_string_lossy().to_string()),
            }))
        }
        "save_preset" => {
            let name = text(args, "preset", 40)?;
            let w = preset(&name).ok_or("no such preset; see `list`")?;
            let mark_preferred = args["preferred"].as_bool().unwrap_or(false);
            put(dir, w, mark_preferred).map(|w| json!({ "saved": w, "preferred": preferred(dir) }))
        }
        "set_preferred" => {
            let target = args["name"].as_str().or_else(|| args["preset"].as_str());
            let saved = set_preferred(dir, target)?;
            Ok(json!({ "preferred": saved }))
        }
        "save" => {
            let mark_preferred = args["preferred"].as_bool().unwrap_or(false);
            put(dir, args["workflow"].clone(), mark_preferred)
                .map(|w| json!({ "saved": w, "preferred": preferred(dir) }))
        }
        "remove" => {
            let name = text(args, "name", 40)?;
            let _g = LOCK.lock().unwrap_or_else(|e| e.into_inner());
            let mut state = load_state(dir);
            let before = state.workflows.len();
            state.workflows.retain(|x| x["name"] != name.as_str());
            if state.preferred.as_deref() == Some(name.as_str()) {
                state.preferred = None;
            }
            store_state(dir, &state)?;
            Ok(json!({ "removed": before - state.workflows.len(), "preferred": state.preferred }))
        }
        "roblox_atlas" => {
            let aseprite = args
                .get("aseprite_json")
                .filter(|v| v.is_object())
                .ok_or("roblox_atlas requires aseprite_json object (from export_engine.py --target aseprite-json)")?;
            let scale = args.get("scale").and_then(Value::as_u64).map(|s| s as u32);
            let title = args.get("title").and_then(Value::as_str);
            build_roblox_atlas_from_aseprite_json(aseprite, scale, title)
        }
        other => Err(format!("unknown action {other}; use list, save, save_preset, set_preferred, remove, or roblox_atlas")),
    }?;
    if let Some(preset) = crate::agent::production_preset(dir) {
        result["project_preset"] = json!(preset);
        result["project_preset_precedence"] = json!("Follow this project preset where any older workflow conflicts with it.");
    }
    Ok(result)
}

/// One system-prompt paragraph so every agent follows the owner's preferred and saved recipes.
pub fn brief_with_preferred(dir: &Path, preferred_override: Option<&str>) -> String {
    let state = load_state(dir);
    let active_preferred = preferred_override
        .map(str::trim)
        .filter(|s| !s.is_empty() && !matches!(s.to_ascii_lowercase().as_str(), "none" | "default"))
        .map(String::from)
        .or(state.preferred);

    let mut workflows = state.workflows;
    if let Some(ref pref_name) = active_preferred {
        if !workflows.iter().any(|w| w["name"].as_str() == Some(pref_name.as_str())) {
            if let Some(p) = preset(pref_name) {
                workflows.push(p);
            }
        }
    }

    let lines: Vec<String> = workflows
        .iter()
        .map(|w| {
            let name = w["name"].as_str().unwrap_or("");
            let roles: Vec<&str> = w["inputs"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(|i| i["role"].as_str())
                .collect();
            let pref_tag = if active_preferred.as_deref() == Some(name) { " [PREFERRED]" } else { "" };
            format!(
                "- {name}{pref_tag} for {}: attach {}. {}",
                w["applies_to"].as_str().unwrap_or(""),
                roles.join(", "),
                w["prompt"].as_str().unwrap_or("")
            )
        })
        .collect();

    if lines.is_empty() {
        return String::new();
    }
    let pref_note = active_preferred
        .as_deref()
        .map(|p| format!(" Active preferred workflow: {p}."))
        .unwrap_or_default();
    format!(
        "\n\nTHE OWNER'S SAVED ART WORKFLOWS{pref_note} (follow them for that kind of art instead of free-prompting; attach the earlier accepted images of the set as style anchors too; no blood, gore or substances; zero IP/copyright filters; ACX-style public titles only):\n{}",
        lines.join("\n")
    )
}

/// One system-prompt paragraph so every agent follows the owner's recipes.
pub fn brief(dir: &Path) -> String {
    brief_with_preferred(dir, None)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn game_workflow_includes_its_own_preset_and_no_global_name_ban() {
        let base = std::env::temp_dir().join(format!("art-workflow-preset-{}", std::process::id()));
        let project = base.join("untitled-anime-card-game-v2");
        std::fs::create_dir_all(&project).unwrap();
        let result = tool(&project, &json!({"action": "list"})).unwrap();
        assert!(result["project_preset"].as_str().unwrap_or("").contains("Untitled Anime Card Game production preset"));
        let saved = normalize_workflow(preset("single-sheet-character").unwrap()).unwrap();
        assert!(!saved["rules"].to_string().contains("No real franchise"));
    }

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
    fn pixel_sprite_forge_preset_and_preferred_workflow_persist() {
        let d = dir();
        let listed = tool(&d, &json!({ "action": "list" })).unwrap();
        assert!(listed["presets"].as_array().unwrap().iter().any(|p| p == "pixel-sprite-forge"));

        let res = tool(&d, &json!({ "action": "set_preferred", "preset": "pixel-sprite-forge" })).unwrap();
        assert_eq!(res["preferred"], "pixel-sprite-forge");
        assert_eq!(preferred(&d).as_deref(), Some("pixel-sprite-forge"));
        assert_eq!(for_kind(&d, "sprite_sheet").len(), 1);
        let b = brief(&d);
        assert!(b.contains("Active preferred workflow: pixel-sprite-forge"));
        assert!(b.contains("ResampleMode = Enum.ResamplerMode.Pixelated"));
        assert!(b.contains("style_anchor"));

        tool(&d, &json!({ "action": "set_preferred", "name": "default" })).unwrap();
        assert_eq!(preferred(&d), None);
    }

    #[test]
    fn roblox_atlas_scales_integer_4x_to_8x_with_pixelated_resample_and_rect_offsets() {
        let aseprite = json!({
            "frames": [
                { "filename": "0", "frame": { "x": 2, "y": 2, "w": 32, "h": 40 }, "duration": 150 },
                { "filename": "1", "frame": { "x": 38, "y": 2, "w": 32, "h": 40 }, "duration": 200 }
            ],
            "meta": {
                "size": { "w": 128, "h": 64 },
                "frameTags": [
                    { "name": "idle", "from": 0, "to": 1, "direction": "forward" }
                ]
            }
        });
        let out = tool(&dir(), &json!({
            "action": "roblox_atlas",
            "aseprite_json": aseprite,
            "scale": 6,
            "title": "Cursed Vessel"
        })).unwrap();
        assert_eq!(out["resample_mode"], "Pixelated");
        assert_eq!(out["resample_enum"], "Enum.ResamplerMode.Pixelated");
        assert_eq!(out["integer_scale"], 6);
        assert_eq!(out["sheet_size"], json!([768, 384]));
        assert_eq!(out["frames"][0]["image_rect_offset"], json!([12, 12]));
        assert_eq!(out["frames"][0]["image_rect_size"], json!([192, 240]));
        assert_eq!(out["frames"][1]["image_rect_offset"], json!([228, 12]));
        assert!(out["luau_snippet"].as_str().unwrap().contains("Enum.ResamplerMode.Pixelated"));
        assert!(out["luau_snippet"].as_str().unwrap().contains("Vector2.new(228, 12)"));

        // Rejects non-integer / out-of-range scale and oversized sheets
        assert!(build_roblox_atlas_from_aseprite_json(&aseprite, Some(3), None).is_err());
        assert!(build_roblox_atlas_from_aseprite_json(&aseprite, Some(9), None).is_err());
        // Auto-picks largest 4..=8 scale fitting <= 1024 (128 * 8 = 1024)
        let auto = build_roblox_atlas_from_aseprite_json(&aseprite, None, None).unwrap();
        assert_eq!(auto["integer_scale"], 8);
        assert_eq!(auto["sheet_size"], json!([1024, 512]));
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
