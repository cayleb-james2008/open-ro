//! OpenRO v2.0.1 Studio World Kit, Sculpted Architecture, Hair & Face Decal Generators.
//!
//! - `world_kit_generate`: invokes headless Blender 5.x (`world_kit.py`)
//!   to build clean-room, UV-mapped Roblox FileMesh v2.00 (`.mesh`) +
//!   paired PBR maps (`_albedo.png`, `_normal.png`, `_roughness.png`) and diffuse
//!   (`.png`) packs into `assets/meshes/`.
//! - `anime_face_generate`: pure-Rust `512x512` cel-shaded expressive character
//!   face decal generator writing transparent RGBA PNGs into `art/ui/faces/`.

use crate::opencloud::safe_rel;
use crate::png_io::encode_rgba;
use crate::terrain::canonical_terrain_biome;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::Command;

pub const WORLD_KIT_SCRIPT: &str = include_str!("bin/world_kit.py");
pub const DEFAULT_REALM_PRESET: &str = "sanctuary";

pub const WORLD_KIT_THEMES: &[&str] = &[
    "sanctuary",
    "harbor",
    "metro",
    "citadel",
    "valley",
    "skyisland",
];

pub const SANCTUARY_ASSETS: &[&str] = &[
    "sanctuary_sanctum_hall",
    "sanctuary_marble_colonnade",
    "sanctuary_arched_bridge",
    "sanctuary_craggy_cliff",
    "sanctuary_cypress_cluster",
    "sanctuary_olive_tree",
    "sanctuary_summon_altar",
    "sanctuary_brazier_post",
    "sanctuary_amphora_cluster",
    "sanctuary_terrace_planter",
    "sanctuary_hero_crown_crest",
    "sanctuary_hero_swept_lock",
    "sanctuary_hero_laurel_braid",
];

pub const HARBOR_ASSETS: &[&str] = &[
    "harbor_timber_pier",
    "harbor_harbor_villa",
    "harbor_watchtower",
    "harbor_sea_cliff",
    "harbor_palm_groves",
    "harbor_ship_prow",
    "harbor_harbor_lantern",
    "harbor_cargo_barrels",
];

pub const METRO_ASSETS: &[&str] = &[
    "metro_citadel_tower",
    "metro_sun_archway",
    "metro_astral_kiosk",
    "metro_skywalk_span",
    "metro_torch_pylon",
    "metro_brass_orrery",
    "metro_court_planter",
    "metro_basalt_cliff",
];

pub const CITADEL_ASSETS: &[&str] = &[
    "citadel_obsidian_gate",
    "citadel_relic_plinth",
    "citadel_ward_arch",
    "citadel_bastion_wall",
    "citadel_gilded_coffer",
    "citadel_soul_beacon",
    "citadel_rune_pillar",
    "citadel_iron_crates",
];

pub const VALLEY_ASSETS: &[&str] = &[
    "valley_ruined_arch",
    "valley_mossy_pavilion",
    "valley_vine_oak",
    "valley_waterfall_cliff",
    "valley_stone_bridge",
    "valley_waystone_obelisk",
    "valley_flower_planter",
    "valley_shepherd_lantern",
];

pub const SKYISLAND_ASSETS: &[&str] = &[
    "skyisland_sky_spires",
    "skyisland_celestial_gate",
    "skyisland_floating_dais",
    "skyisland_star_bridge",
    "skyisland_crystal_pillar",
    "skyisland_cloud_cliff",
    "skyisland_astrarium_orb",
    "skyisland_lumina_brazier",
];

fn canonical_world_asset_name(raw: &str) -> String {
    let s = raw.trim().to_ascii_lowercase();
    if let Some(rest) = s.strip_prefix("olympus_") {
        return format!("sanctuary_{rest}");
    }
    if let Some(rest) = s.strip_prefix("aegean_") {
        return if rest == "trireme_prow" {
            "harbor_ship_prow".to_string()
        } else {
            format!("harbor_{rest}")
        };
    }
    if let Some(rest) = s.strip_prefix("helios_") {
        return format!("metro_{rest}");
    }
    if let Some(rest) = s.strip_prefix("tartarus_") {
        return format!("citadel_{rest}");
    }
    if let Some(rest) = s.strip_prefix("arcadia_") {
        return format!("valley_{rest}");
    }
    if let Some(rest) = s.strip_prefix("aether_") {
        return format!("skyisland_{rest}");
    }
    s
}

pub fn theme_assets(theme: &str) -> Option<&'static [&'static str]> {
    let canon = canonical_terrain_biome(theme);
    match canon.as_str() {
        "sanctuary" => Some(SANCTUARY_ASSETS),
        "harbor" => Some(HARBOR_ASSETS),
        "metro" => Some(METRO_ASSETS),
        "citadel" => Some(CITADEL_ASSETS),
        "valley" => Some(VALLEY_ASSETS),
        "skyisland" => Some(SKYISLAND_ASSETS),
        _ => None,
    }
}

pub fn realm_display_name(theme: &str) -> &'static str {
    let canon = canonical_terrain_biome(theme);
    match canon.as_str() {
        "sanctuary" => "Sunlit Sanctuary",
        "harbor" => "Coastal Harbor",
        "metro" => "Twilight Metropolis",
        "citadel" => "Obsidian Citadel",
        "valley" => "Highland Valley",
        "skyisland" => "Sky Islands",
        _ => "Sunlit Sanctuary",
    }
}

fn is_known_world_kit_asset(name: &str) -> bool {
    WORLD_KIT_THEMES
        .iter()
        .filter_map(|t| theme_assets(t))
        .any(|list| list.contains(&name))
}

pub const ANIME_FACE_STYLES: &[&str] = &[
    "hero_determined",
    "rival_smirk",
    "cheerful_wink",
    "mystic_calm",
    "fierce_battle",
];

fn sanitize_slug(raw: &str, kind: &str) -> Result<String, String> {
    let clean = raw.trim().to_ascii_lowercase();
    if clean.is_empty()
        || clean.len() > 64
        || clean.contains("..")
        || clean.contains('/')
        || clean.contains('\\')
        || !clean.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
    {
        return Err(format!("invalid {kind} name '{raw}' (use [a-z0-9_-], <=64 chars)"));
    }
    Ok(clean)
}

fn parse_hex_rgb(raw: Option<&str>, fallback: [u8; 3]) -> [u8; 3] {
    let Some(s) = raw.map(str::trim).filter(|s| !s.is_empty()) else {
        return fallback;
    };
    let hex = s.strip_prefix('#').unwrap_or(s);
    if hex.len() != 6 || !hex.bytes().all(|b| b.is_ascii_hexdigit()) {
        return fallback;
    }
    let r = u8::from_str_radix(&hex[0..2], 16).unwrap_or(fallback[0]);
    let g = u8::from_str_radix(&hex[2..4], 16).unwrap_or(fallback[1]);
    let b = u8::from_str_radix(&hex[4..6], 16).unwrap_or(fallback[2]);
    [r, g, b]
}

fn blender_bin() -> PathBuf {
    std::env::var_os("OPENRO_BLENDER_BIN")
        .filter(|v| !v.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/usr/bin/blender"))
}

pub fn world_kit_generate(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let rel_out = args
        .get("out_dir")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("assets/meshes");
    let out_abs = safe_rel(project_dir, rel_out).map_err(|oc| oc.msg)?;
    std::fs::create_dir_all(&out_abs).map_err(|e| format!("create {rel_out}: {e}"))?;

    let tex_size = args
        .get("tex_size")
        .and_then(Value::as_u64)
        .unwrap_or(512)
        .clamp(128, 1024);

    let theme = match args.get("theme").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
        Some(raw) => {
            let slug = sanitize_slug(raw, "theme")?;
            let clean = canonical_terrain_biome(&slug);
            if !WORLD_KIT_THEMES.contains(&clean.as_str()) {
                return Err(format!(
                    "unknown world_kit theme '{clean}' (supported: {})",
                    WORLD_KIT_THEMES.join(", ")
                ));
            }
            clean
        }
        None => DEFAULT_REALM_PRESET.to_string(),
    };
    let default_assets = theme_assets(&theme).unwrap_or(SANCTUARY_ASSETS);

    let mut requested: Vec<String> = Vec::new();
    if let Some(arr) = args.get("assets").and_then(Value::as_array) {
        for item in arr {
            if let Some(s) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                let canon_asset = canonical_world_asset_name(s);
                if !is_known_world_kit_asset(&canon_asset) {
                    return Err(format!("unknown world_kit asset '{s}'"));
                }
                if !requested.iter().any(|x| x == &canon_asset) {
                    requested.push(canon_asset);
                }
            }
        }
    }

    let blender = blender_bin();
    if !blender.is_file() {
        return Err(format!("Blender executable not found at {}", blender.display()));
    }

    let scratch = crate::config::scratch_root();
    let _ = std::fs::create_dir_all(&scratch);
    let script_path = scratch.join(format!("world_kit_{}.py", std::process::id()));
    std::fs::write(&script_path, WORLD_KIT_SCRIPT)
        .map_err(|e| format!("write world_kit script: {e}"))?;

    let mut cmd = Command::new(&blender);
    cmd.arg("--background")
        .arg("--python")
        .arg(&script_path)
        .arg("--")
        .arg("--out-dir")
        .arg(&out_abs)
        .arg("--theme")
        .arg(&theme)
        .arg("--tex-size")
        .arg(tex_size.to_string());
    if !requested.is_empty() {
        cmd.arg("--assets").arg(requested.join(","));
    }

    let output = cmd
        .output()
        .map_err(|e| format!("failed to launch Blender ({}): {e}", blender.display()))?;
    let _ = std::fs::remove_file(&script_path);

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        let stdout = String::from_utf8_lossy(&output.stdout);
        return Err(format!(
            "olympus_world_kit.py failed (exit {:?}): {} {}",
            output.status.code(),
            stdout.trim(),
            stderr.trim()
        ));
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let parsed = stdout
        .lines()
        .rev()
        .find_map(|line| {
            let t = line.trim();
            if t.starts_with('{') && t.ends_with('}') {
                serde_json::from_str::<Value>(t).ok()
            } else {
                None
            }
        })
        .ok_or_else(|| format!("olympus_world_kit.py emitted no JSON payload: {stdout}"))?;

    if parsed.get("ok").and_then(Value::as_bool) != Some(true) {
        return Err(format!("olympus_world_kit.py returned failure: {parsed}"));
    }

    let expected: Vec<String> = if requested.is_empty() {
        default_assets.iter().map(|s| (*s).to_string()).collect()
    } else {
        requested
    };
    let mut verified_files = Vec::new();
    let rel_prefix = rel_out.trim_end_matches('/');
    let validate_png = |file_path: &Path| -> Result<(), String> {
        let png_bytes = std::fs::read(file_path)
            .map_err(|e| format!("missing generated texture {}: {e}", file_path.display()))?;
        if !png_bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
            return Err(format!("{} invalid PNG header", file_path.display()));
        }
        Ok(())
    };
    for name in &expected {
        let mesh_file = out_abs.join(format!("{name}.mesh"));
        let mesh_bytes = std::fs::read(&mesh_file)
            .map_err(|e| format!("missing generated mesh {}: {e}", mesh_file.display()))?;
        if !mesh_bytes.starts_with(b"version 2.00\n") {
            return Err(format!("{} missing Roblox version 2.00 header", mesh_file.display()));
        }
        verified_files.push(format!("{rel_prefix}/{name}.mesh"));
        for suffix in [".png", "_albedo.png", "_normal.png", "_roughness.png"] {
            let tex_file = out_abs.join(format!("{name}{suffix}"));
            validate_png(&tex_file)?;
            verified_files.push(format!("{rel_prefix}/{name}{suffix}"));
        }
    }

    let mut enriched_assets = parsed
        .get("assets")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    for entry in &mut enriched_assets {
        if let Some(obj) = entry.as_object_mut() {
            let name = obj
                .get("name")
                .and_then(Value::as_str)
                .unwrap_or("")
                .to_string();
            if !name.is_empty() {
                obj.insert("mesh_path".into(), json!(format!("{rel_prefix}/{name}.mesh")));
                obj.insert("texture_path".into(), json!(format!("{rel_prefix}/{name}.png")));
                obj.insert("albedo_path".into(), json!(format!("{rel_prefix}/{name}_albedo.png")));
                obj.insert("normal_path".into(), json!(format!("{rel_prefix}/{name}_normal.png")));
                obj.insert("roughness_path".into(), json!(format!("{rel_prefix}/{name}_roughness.png")));
            }
        }
    }

    let baked_scene = crate::scene::bake_meshparts_into_scene_model(project_dir).ok();

    Ok(json!({
        "ok": true,
        "theme": theme,
        "display_name": realm_display_name(&theme),
        "out_dir": rel_out,
        "count": expected.len(),
        "elapsed_ms": parsed.get("elapsed_ms").cloned().unwrap_or(json!(0)),
        "assets": enriched_assets,
        "files": verified_files,
        "baked_scene": baked_scene,
    }))
}

struct FaceCanvas {
    size: usize,
    pixels: Vec<[u8; 4]>,
}

impl FaceCanvas {
    fn new(size: usize) -> Self {
        Self {
            size,
            pixels: vec![[0, 0, 0, 0]; size * size],
        }
    }

    fn blend_px(&mut self, x: i32, y: i32, col: [u8; 4]) {
        if x < 0 || y < 0 || x >= self.size as i32 || y >= self.size as i32 || col[3] == 0 {
            return;
        }
        let idx = y as usize * self.size + x as usize;
        if col[3] == 255 || self.pixels[idx][3] == 0 {
            self.pixels[idx] = col;
            return;
        }
        let a = col[3] as f32 / 255.0;
        let dst = self.pixels[idx];
        let mix = |s: u8, d: u8| ((s as f32 * a) + (d as f32 * (1.0 - a))).round().clamp(0.0, 255.0) as u8;
        self.pixels[idx] = [
            mix(col[0], dst[0]),
            mix(col[1], dst[1]),
            mix(col[2], dst[2]),
            col[3].max(dst[3]),
        ];
    }

    fn fill_ellipse(&mut self, cx: f32, cy: f32, rx: f32, ry: f32, col: [u8; 4]) {
        let x0 = (cx - rx - 1.0).floor() as i32;
        let x1 = (cx + rx + 1.0).ceil() as i32;
        let y0 = (cy - ry - 1.0).floor() as i32;
        let y1 = (cy + ry + 1.0).ceil() as i32;
        for y in y0..=y1 {
            for x in x0..=x1 {
                let dx = (x as f32 - cx) / rx.max(1.0);
                let dy = (y as f32 - cy) / ry.max(1.0);
                if dx * dx + dy * dy <= 1.0 {
                    self.blend_px(x, y, col);
                }
            }
        }
    }

    fn draw_thick_segment(&mut self, x0: f32, y0: f32, x1: f32, y1: f32, radius: f32, col: [u8; 4]) {
        let steps = ((x1 - x0).hypot(y1 - y0) * 2.0).ceil().max(1.0) as i32;
        for i in 0..=steps {
            let t = i as f32 / steps as f32;
            let px = x0 + (x1 - x0) * t;
            let py = y0 + (y1 - y0) * t;
            self.fill_ellipse(px, py, radius, radius, col);
        }
    }

    fn draw_eye(&mut self, cx: f32, cy: f32, iris: [u8; 3], wink: bool, intense: bool) {
        let ink = [16, 18, 28, 255];
        if wink {
            self.draw_thick_segment(cx - 46.0, cy + 12.0, cx - 6.0, cy - 12.0, 6.5, ink);
            self.draw_thick_segment(cx - 6.0, cy - 12.0, cx + 44.0, cy + 12.0, 6.5, ink);
            return;
        }
        // Sclera white with subtle upper eyelid shadow
        self.fill_ellipse(cx, cy, 46.0, 48.0, [252, 252, 255, 255]);
        self.fill_ellipse(cx, cy - 14.0, 44.0, 26.0, [226, 232, 246, 255]);

        // Iris outer outline + multi-tone cel shading
        self.fill_ellipse(cx, cy + 2.0, 31.0, 36.0, ink);
        let dark_iris = [
            (iris[0] as f32 * 0.45) as u8,
            (iris[1] as f32 * 0.45) as u8,
            (iris[2] as f32 * 0.45) as u8,
            255,
        ];
        let mid_iris = [iris[0], iris[1], iris[2], 255];
        let glow_iris = [
            iris[0].saturating_add(72),
            iris[1].saturating_add(72),
            iris[2].saturating_add(72),
            255,
        ];
        self.fill_ellipse(cx, cy + 2.0, 27.0, 32.0, mid_iris);
        self.fill_ellipse(cx, cy - 9.0, 25.0, 17.0, dark_iris);
        self.fill_ellipse(cx, cy + 16.0, 20.0, 11.0, glow_iris);

        // Crisp dark pupil
        let pup_r = if intense { 10.5 } else { 13.0 };
        self.fill_ellipse(cx, cy + 2.0, pup_r, pup_r * 1.18, ink);

        // Twin anime specular catchlights
        self.fill_ellipse(cx - 11.0, cy - 12.0, 8.5, 8.5, [255, 255, 255, 255]);
        self.fill_ellipse(cx + 12.0, cy + 13.0, 4.5, 4.5, [255, 255, 255, 255]);

        // Bold stylized upper eyelash arc + wing + subtle lower lash
        self.draw_thick_segment(cx - 50.0, cy - 22.0, cx - 18.0, cy - 42.0, 7.0, ink);
        self.draw_thick_segment(cx - 18.0, cy - 42.0, cx + 22.0, cy - 42.0, 7.5, ink);
        self.draw_thick_segment(cx + 22.0, cy - 42.0, cx + 52.0, cy - 20.0, 7.0, ink);
        self.draw_thick_segment(cx - 26.0, cy + 44.0, cx + 26.0, cy + 44.0, 2.5, ink);
    }
}

pub fn anime_face_generate(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let raw_name = args
        .get("name")
        .and_then(Value::as_str)
        .unwrap_or("hero_face");
    let name = sanitize_slug(raw_name, "anime face")?;
    let style = args
        .get("style")
        .and_then(Value::as_str)
        .unwrap_or("hero_determined")
        .trim()
        .to_ascii_lowercase();
    if !ANIME_FACE_STYLES.contains(&style.as_str()) {
        return Err(format!(
            "unknown anime face style '{style}' (expected one of: {})",
            ANIME_FACE_STYLES.join(", ")
        ));
    }

    let default_iris = match style.as_str() {
        "rival_smirk" => [186, 48, 72],
        "cheerful_wink" => [48, 186, 128],
        "mystic_calm" => [138, 92, 232],
        "fierce_battle" => [236, 152, 36],
        _ => [42, 148, 246],
    };
    let iris = parse_hex_rgb(args.get("eye_color").and_then(Value::as_str), default_iris);
    let blush = args
        .get("blush")
        .and_then(Value::as_bool)
        .unwrap_or(style == "cheerful_wink");

    let mut c = FaceCanvas::new(512);
    let ink = [18, 20, 32, 255];

    // Eyes
    let left_wink = false;
    let right_wink = style == "cheerful_wink";
    let intense = style == "fierce_battle" || style == "hero_determined";
    c.draw_eye(164.0, 236.0, iris, left_wink, intense);
    c.draw_eye(348.0, 236.0, iris, right_wink, intense);

    // Eyebrows
    match style.as_str() {
        "rival_smirk" => {
            c.draw_thick_segment(112.0, 158.0, 212.0, 174.0, 5.5, ink);
            c.draw_thick_segment(302.0, 168.0, 398.0, 146.0, 5.5, ink);
        }
        "mystic_calm" => {
            c.draw_thick_segment(114.0, 162.0, 206.0, 156.0, 4.5, ink);
            c.draw_thick_segment(306.0, 156.0, 398.0, 162.0, 4.5, ink);
        }
        "cheerful_wink" => {
            c.draw_thick_segment(114.0, 156.0, 208.0, 148.0, 5.0, ink);
            c.draw_thick_segment(304.0, 150.0, 398.0, 160.0, 5.0, ink);
        }
        _ => {
            // hero_determined / fierce_battle sharp angled brows
            c.draw_thick_segment(112.0, 152.0, 212.0, 176.0, 6.0, ink);
            c.draw_thick_segment(300.0, 176.0, 400.0, 152.0, 6.0, ink);
        }
    }

    // Optional soft cel blush marks
    if blush {
        let blush_col = [255, 118, 144, 150];
        c.fill_ellipse(140.0, 306.0, 28.0, 14.0, blush_col);
        c.fill_ellipse(372.0, 306.0, 28.0, 14.0, blush_col);
    }

    // Crisp anime nose shadow tick
    c.draw_thick_segment(254.0, 304.0, 260.0, 318.0, 3.0, [48, 36, 44, 210]);

    // Expressive mouth
    match style.as_str() {
        "rival_smirk" => {
            c.draw_thick_segment(220.0, 372.0, 274.0, 368.0, 4.5, ink);
            c.draw_thick_segment(274.0, 368.0, 304.0, 352.0, 4.5, ink);
        }
        "cheerful_wink" => {
            c.fill_ellipse(256.0, 372.0, 34.0, 22.0, ink);
            c.fill_ellipse(256.0, 378.0, 26.0, 13.0, [236, 102, 118, 255]);
            c.draw_thick_segment(222.0, 360.0, 290.0, 360.0, 4.0, [255, 255, 255, 255]);
        }
        "mystic_calm" => {
            c.draw_thick_segment(228.0, 370.0, 256.0, 374.0, 4.0, ink);
            c.draw_thick_segment(256.0, 374.0, 284.0, 370.0, 4.0, ink);
        }
        "fierce_battle" => {
            c.fill_ellipse(256.0, 374.0, 42.0, 19.0, ink);
            c.draw_thick_segment(222.0, 366.0, 290.0, 366.0, 4.5, [255, 255, 255, 255]);
            c.draw_thick_segment(224.0, 382.0, 288.0, 382.0, 4.0, [244, 246, 252, 255]);
        }
        _ => {
            // hero_determined confident grin
            c.draw_thick_segment(216.0, 366.0, 256.0, 378.0, 5.0, ink);
            c.draw_thick_segment(256.0, 378.0, 298.0, 360.0, 5.0, ink);
        }
    }

    let png_bytes = encode_rgba(512, 512, &c.pixels);
    let rel_path = format!("art/ui/faces/{name}.png");
    let abs_path = safe_rel(project_dir, &rel_path).map_err(|oc| oc.msg)?;
    if let Some(parent) = abs_path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create faces dir: {e}"))?;
    }
    let tmp = abs_path.with_extension("png.tmp-openro");
    std::fs::write(&tmp, &png_bytes)
        .and_then(|_| std::fs::rename(&tmp, &abs_path))
        .map_err(|e| format!("write {rel_path}: {e}"))?;

    Ok(json!({
        "ok": true,
        "name": name,
        "style": style,
        "path": rel_path,
        "width": 512,
        "height": 512,
        "bytes": png_bytes.len(),
    }))
}

const CUSTOM_CHARACTER_GLB_COMPILER_PY: &str = r#"import argparse, json, math, os, struct, sys, zlib
import bpy, bmesh
import numpy as np

def write_png_rgb(path, rgb):
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)

def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--glb", required=True)
    ap.add_argument("--out-prefix", required=True)
    ap.add_argument("--sheet", default="")
    ap.add_argument("--max-tris", type=int, default=9500)
    ap.add_argument("--target-height", type=float, default=6.5)
    ap.add_argument("--tex-size", type=int, default=512)
    args = ap.parse_args(argv)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.glb)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError(f"no mesh nodes in {args.glb}")
    bpy.ops.object.select_all(action="DESELECT")
    for m in meshes:
        m.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.active_object
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    coords = np.empty(len(obj.data.vertices) * 3, dtype=np.float64)
    obj.data.vertices.foreach_get("co", coords)
    pts = coords.reshape((-1, 3))
    mn, mx = pts.min(axis=0), pts.max(axis=0)
    pts[:, 0] -= (mn[0] + mx[0]) * 0.5
    pts[:, 1] -= (mn[1] + mx[1]) * 0.5
    pts[:, 2] -= mn[2]
    span_z = float(mx[2] - mn[2])
    if args.target_height > 0.0 and span_z > 1e-5:
        pts *= (args.target_height / span_z)
    obj.data.vertices.foreach_set("co", pts.ravel().tolist())
    obj.data.update()
    fmin, fmax = pts.min(axis=0), pts.max(axis=0)
    bbox = [round(float(fmax[0] - fmin[0]), 3), round(float(fmax[2] - fmin[2]), 3), round(float(fmax[1] - fmin[1]), 3)]

    tri_mod = obj.modifiers.new(name="Triangulate", type="TRIANGULATE")
    bpy.ops.object.modifier_apply(modifier=tri_mod.name)
    cur_tris = len(obj.data.polygons)
    if cur_tris > args.max_tris:
        dec = obj.modifiers.new(name="Decimate", type="DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = args.max_tris / float(cur_tris)
        dec.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=dec.name)

    mesh = obj.data
    mesh.calc_loop_triangles()
    uv_layer = mesh.uv_layers.active.data if mesh.uv_layers.active else None
    cn = mesh.corner_normals
    vcache, vblob, fblob = {}, bytearray(), bytearray()
    vcnt, fcnt = 0, 0
    for tri in mesh.loop_triangles:
        f_idx = []
        for l_idx, v_idx in zip(tri.loops, tri.vertices):
            co = mesh.vertices[v_idx].co
            nrm = cn[l_idx].vector if l_idx < len(cn) else mesh.vertices[v_idx].normal
            uv = uv_layer[l_idx].uv if uv_layer is not None else (0.0, 0.0)
            u_v, v_v = float(uv[0]), float(uv[1])
            key = (v_idx, int(round(u_v * 2048.0)), int(round(v_v * 2048.0)))
            m_idx = vcache.get(key)
            if m_idx is None:
                m_idx = vcnt
                vcache[key] = m_idx
                vcnt += 1
                px, py, pz = float(co.x), float(co.z), float(-co.y)
                nx, ny, nz = float(nrm.x), float(nrm.z), float(-nrm.y)
                nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                vblob.extend(struct.pack("<8f4b", px, py, pz, nx / nl, ny / nl, nz / nl, u_v, 1.0 - v_v, 127, 0, 0, 127))
            f_idx.append(m_idx)
        fblob.extend(struct.pack("<3I", f_idx[0], f_idx[1], f_idx[2]))
        fcnt += 1

    mesh_path = f"{args.out_prefix}.mesh"
    os.makedirs(os.path.dirname(mesh_path), exist_ok=True)
    with open(mesh_path, "wb") as f:
        f.write(b"version 2.00\n" + struct.pack("<HBBII", 12, 36, 12, vcnt, fcnt) + bytes(vblob) + bytes(fblob))

    img = None
    for slot in obj.material_slots:
        mat = slot.material
        if mat and mat.node_tree:
            for node in mat.node_tree.nodes:
                if node.type == "TEX_IMAGE" and node.image is not None:
                    img = node.image
                    break
        if img is not None:
            break
    if img is None and args.sheet and os.path.isfile(args.sheet):
        img = bpy.data.images.load(args.sheet)

    ts = max(128, min(1024, args.tex_size))
    if img is not None:
        if img.size[0] != ts or img.size[1] != ts:
            img.scale(ts, ts)
        buf = np.empty(ts * ts * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        rgb = (np.flipud(buf.reshape((ts, ts, 4))[:, :, :3]).clip(0.0, 1.0) * 255.0).astype(np.uint8)
    else:
        rgb = np.full((ts, ts, 3), 210, dtype=np.uint8)

    write_png_rgb(f"{args.out_prefix}.png", rgb)
    write_png_rgb(f"{args.out_prefix}_albedo.png", rgb)
    rf = rgb.astype(np.float32) / 255.0
    lum = 0.299 * rf[:, :, 0] + 0.587 * rf[:, :, 1] + 0.114 * rf[:, :, 2]
    dx = (np.roll(lum, -1, axis=1) - np.roll(lum, 1, axis=1)) * 2.4
    dy = (np.roll(lum, -1, axis=0) - np.roll(lum, 1, axis=0)) * 2.4
    nx, ny, nz = -dx, dy, np.ones_like(lum)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nrgb = np.stack([(nx * inv * 0.5 + 0.5) * 255.0, (ny * inv * 0.5 + 0.5) * 255.0, (nz * inv * 0.5 + 0.5) * 255.0], axis=-1).clip(0, 255).astype(np.uint8)
    write_png_rgb(f"{args.out_prefix}_normal.png", nrgb)
    r_u8 = ((0.58 + (0.5 - lum) * 0.2).clip(0.2, 0.92) * 255.0).astype(np.uint8)
    write_png_rgb(f"{args.out_prefix}_roughness.png", np.stack([r_u8, r_u8, r_u8], axis=-1))
    print("COMPILED_CHAR:" + json.dumps({"verts": vcnt, "tris": fcnt, "bbox_studs": bbox}))

if __name__ == "__main__":
    main()
"#;

fn display_name_from_slug(slug: &str) -> String {
    slug.split(['_', '-'])
        .filter(|s| !s.is_empty())
        .map(|part| {
            let mut ch = part.chars();
            match ch.next() {
                None => String::new(),
                Some(first) => first.to_ascii_uppercase().to_string() + ch.as_str(),
            }
        })
        .collect::<Vec<_>>()
        .join(" ")
}

/// Scan `art/custom-characters/<slug>/` for local `sheet.png` or `.glb` models, compile local `.glb`
/// files to Roblox `.mesh` v2.00 + PBR PNGs via Blender (100% local, zero external upload), and
/// emit `--!strict` `src/shared/CustomCharacters.luau`.
pub fn custom_characters_compile(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let custom_dir = safe_rel(project_dir, "art/custom-characters").map_err(|oc| oc.msg)?;
    let meshes_dir = safe_rel(project_dir, "assets/meshes").map_err(|oc| oc.msg)?;
    let images_dir = safe_rel(project_dir, "assets/images").map_err(|oc| oc.msg)?;
    let studio_slug = crate::studio_embed::default_studio_project_slug(project_dir);

    let max_tris = args
        .get("max_tris")
        .and_then(Value::as_u64)
        .unwrap_or(9500)
        .clamp(500, 20_000);
    let target_height = args
        .get("target_height")
        .and_then(Value::as_f64)
        .unwrap_or(6.5)
        .clamp(1.0, 120.0);
    let tex_size = args
        .get("tex_size")
        .and_then(Value::as_u64)
        .unwrap_or(512)
        .clamp(128, 1024);

    let mut compiled: Vec<Value> = Vec::new();
    let mut written_files: Vec<String> = Vec::new();

    if custom_dir.is_dir() {
        let mut slug_dirs: Vec<(String, PathBuf)> = Vec::new();
        let rd = std::fs::read_dir(&custom_dir).map_err(|e| format!("read art/custom-characters: {e}"))?;
        for entry in rd.flatten() {
            let Ok(ft) = entry.file_type() else { continue };
            if ft.is_symlink() || !ft.is_dir() {
                continue;
            }
            let raw_name = entry.file_name().to_string_lossy().to_string();
            if raw_name.starts_with('.') {
                continue;
            }
            let slug = sanitize_slug(&raw_name, "custom character")?;
            slug_dirs.push((slug, entry.path()));
        }
        slug_dirs.sort_by(|a, b| a.0.cmp(&b.0));

        let scratch = crate::config::scratch_root();
        let _ = std::fs::create_dir_all(&scratch);
        let script_path = scratch.join(format!("openro_compile_char_{}.py", std::process::id()));

        for (slug, dir_path) in slug_dirs {
            let sheet_src = dir_path.join("sheet.png");
            let has_sheet = sheet_src.is_file();

            let mut glb_candidates: Vec<PathBuf> = std::fs::read_dir(&dir_path)
                .ok()
                .into_iter()
                .flatten()
                .flatten()
                .map(|e| e.path())
                .filter(|p| {
                    p.is_file()
                        && p.extension()
                            .and_then(|s| s.to_str())
                            .is_some_and(|ext| ext.eq_ignore_ascii_case("glb"))
                })
                .collect();
            glb_candidates.sort();

            if !has_sheet && glb_candidates.is_empty() {
                continue;
            }

            let mut sheet_uri = String::new();
            if has_sheet {
                std::fs::create_dir_all(&images_dir).map_err(|e| format!("create assets/images: {e}"))?;
                let img_rel = format!("assets/images/{slug}_sheet.png");
                let img_dst = images_dir.join(format!("{slug}_sheet.png"));
                std::fs::copy(&sheet_src, &img_dst)
                    .map_err(|e| format!("stage custom character sheet {}: {e}", sheet_src.display()))?;
                sheet_uri = format!("rbxasset://openro/{studio_slug}/{img_rel}");
                written_files.push(img_rel);
            }

            let mut has_mesh = false;
            let mut mesh_uri = String::new();
            let mut albedo_uri = String::new();
            let mut normal_uri = String::new();
            let mut roughness_uri = String::new();
            let mut tris = 0u64;
            let mut bbox_studs = vec![4.0, target_height, 4.0];

            if let Some(glb_path) = glb_candidates.first() {
                let blender = blender_bin();
                if !blender.is_file() {
                    return Err(format!("Blender executable not found at {}", blender.display()));
                }
                std::fs::create_dir_all(&meshes_dir).map_err(|e| format!("create assets/meshes: {e}"))?;
                std::fs::write(&script_path, CUSTOM_CHARACTER_GLB_COMPILER_PY)
                    .map_err(|e| format!("write character compiler script: {e}"))?;
                let out_prefix = meshes_dir.join(&slug);
                let mut cmd = Command::new(&blender);
                cmd.arg("--background")
                    .arg("--python")
                    .arg(&script_path)
                    .arg("--")
                    .arg("--glb")
                    .arg(glb_path)
                    .arg("--out-prefix")
                    .arg(&out_prefix)
                    .arg("--max-tris")
                    .arg(max_tris.to_string())
                    .arg("--target-height")
                    .arg(format!("{target_height:.2}"))
                    .arg("--tex-size")
                    .arg(tex_size.to_string());
                if has_sheet {
                    cmd.arg("--sheet").arg(&sheet_src);
                }
                let output = cmd.output().map_err(|e| format!("run Blender character compiler: {e}"))?;
                if !output.status.success() {
                    let stderr = String::from_utf8_lossy(&output.stderr);
                    let stdout = String::from_utf8_lossy(&output.stdout);
                    return Err(format!("Blender character compiler failed for {slug}: {stdout} {stderr}"));
                }
                let stdout = String::from_utf8_lossy(&output.stdout);
                if let Some(meta) = stdout
                    .lines()
                    .find_map(|l| l.trim().strip_prefix("COMPILED_CHAR:"))
                    .and_then(|j| serde_json::from_str::<Value>(j).ok())
                {
                    tris = meta.get("tris").and_then(Value::as_u64).unwrap_or(0);
                    if let Some(arr) = meta.get("bbox_studs").and_then(Value::as_array) {
                        bbox_studs = arr.iter().filter_map(Value::as_f64).collect();
                    }
                }
                has_mesh = true;
                for suf in [".mesh", ".png", "_albedo.png", "_normal.png", "_roughness.png"] {
                    written_files.push(format!("assets/meshes/{slug}{suf}"));
                }
                mesh_uri = format!("rbxasset://openro/{studio_slug}/assets/meshes/{slug}.mesh");
                albedo_uri = format!("rbxasset://openro/{studio_slug}/assets/meshes/{slug}_albedo.png");
                normal_uri = format!("rbxasset://openro/{studio_slug}/assets/meshes/{slug}_normal.png");
                roughness_uri = format!("rbxasset://openro/{studio_slug}/assets/meshes/{slug}_roughness.png");
            }

            compiled.push(json!({
                "slug": slug,
                "display_name": display_name_from_slug(&slug),
                "has_mesh": has_mesh,
                "has_sheet": has_sheet,
                "mesh_id": mesh_uri,
                "albedo_id": albedo_uri,
                "normal_id": normal_uri,
                "roughness_id": roughness_uri,
                "sheet_id": sheet_uri,
                "tris": tris,
                "bbox_studs": bbox_studs,
            }));
        }
        let _ = std::fs::remove_file(&script_path);
    }

    let script_rel = "src/shared/CustomCharacters.luau";
    let script_abs = safe_rel(project_dir, script_rel).map_err(|oc| oc.msg)?;
    if let Some(parent) = script_abs.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create src/shared dir: {e}"))?;
    }

    let mut entries_luau = String::new();
    let mut list_luau = String::new();
    for item in &compiled {
        let slug = item["slug"].as_str().unwrap_or("");
        let display_name = item["display_name"].as_str().unwrap_or(slug);
        let has_mesh = item["has_mesh"].as_bool().unwrap_or(false);
        let has_sheet = item["has_sheet"].as_bool().unwrap_or(false);
        let mesh_id = item["mesh_id"].as_str().unwrap_or("");
        let albedo_id = item["albedo_id"].as_str().unwrap_or("");
        let normal_id = item["normal_id"].as_str().unwrap_or("");
        let roughness_id = item["roughness_id"].as_str().unwrap_or("");
        let sheet_id = item["sheet_id"].as_str().unwrap_or("");
        let tris = item["tris"].as_u64().unwrap_or(0);
        let bbox = item["bbox_studs"].as_array();
        let bx = bbox.and_then(|a| a.first()).and_then(Value::as_f64).unwrap_or(4.0);
        let by = bbox.and_then(|a| a.get(1)).and_then(Value::as_f64).unwrap_or(target_height);
        let bz = bbox.and_then(|a| a.get(2)).and_then(Value::as_f64).unwrap_or(4.0);

        entries_luau.push_str(&format!(
            "\t[\"{slug}\"] = {{\n\
\t\tslug = \"{slug}\",\n\
\t\tdisplayName = \"{display_name}\",\n\
\t\thasMesh = {has_mesh},\n\
\t\thasSheet = {has_sheet},\n\
\t\tmeshId = \"{mesh_id}\",\n\
\t\talbedoId = \"{albedo_id}\",\n\
\t\tnormalId = \"{normal_id}\",\n\
\t\troughnessId = \"{roughness_id}\",\n\
\t\tsheetId = \"{sheet_id}\",\n\
\t\ttris = {tris},\n\
\t\tbboxStuds = Vector3.new({bx:.3}, {by:.3}, {bz:.3}),\n\
\t}},\n"
        ));
        list_luau.push_str(&format!("\t\"{slug}\",\n"));
    }

    let luau_body = format!(
        "--!strict\n\
-- Auto-generated by OpenRO `custom_characters_compile` from art/custom-characters/.\n\n\
export type CustomCharacterEntry = {{\n\
\tslug: string,\n\
\tdisplayName: string,\n\
\thasMesh: boolean,\n\
\thasSheet: boolean,\n\
\tmeshId: string,\n\
\talbedoId: string,\n\
\tnormalId: string,\n\
\troughnessId: string,\n\
\tsheetId: string,\n\
\ttris: number,\n\
\tbboxStuds: Vector3,\n\
}}\n\n\
local CustomCharacters = {{}}\n\n\
CustomCharacters.bySlug = {{\n\
{entries_luau}}} :: {{ [string]: CustomCharacterEntry }}\n\n\
CustomCharacters.list = {{\n\
{list_luau}}} :: {{ string }}\n\n\
function CustomCharacters.get(slug: string): CustomCharacterEntry?\n\
\treturn CustomCharacters.bySlug[slug]\n\
end\n\n\
return CustomCharacters\n"
    );

    let tmp = script_abs.with_extension("luau.tmp-openro");
    std::fs::write(&tmp, luau_body.as_bytes())
        .and_then(|_| std::fs::rename(&tmp, &script_abs))
        .map_err(|e| format!("write {script_rel}: {e}"))?;
    written_files.push(script_rel.to_string());

    Ok(json!({
        "ok": true,
        "compiled_count": compiled.len(),
        "script_path": script_rel,
        "studio_project_slug": studio_slug,
        "characters": compiled,
        "files": written_files,
    }))
}

/// Write bundled `MaterialVariantsKit.luau` (and optionally `R15AvatarKit.luau`)
/// into `src/shared/` so large studio architecture uses crisp modular PBR
/// `MaterialVariant` parts + recessed `Neon` windows instead of stretched >15-stud meshes.
pub fn emit_material_variants_luau(
    project_dir: &Path,
    include_avatar_kit: bool,
) -> Result<Value, String> {
    let shared_dir = project_dir.join("src/shared");
    std::fs::create_dir_all(&shared_dir).map_err(|e| format!("create src/shared: {e}"))?;
    let mut files: Vec<String> = Vec::new();

    let mat_rel = "src/shared/MaterialVariantsKit.luau";
    let mat_abs = project_dir.join(mat_rel);
    let mat_tmp = mat_abs.with_extension("luau.tmp-openro");
    std::fs::write(&mat_tmp, include_str!("templates/MaterialVariantsKit.luau").as_bytes())
        .and_then(|_| std::fs::rename(&mat_tmp, &mat_abs))
        .map_err(|e| format!("write {mat_rel}: {e}"))?;
    files.push(mat_rel.to_string());

    if include_avatar_kit {
        let av_rel = "src/shared/R15AvatarKit.luau";
        let av_abs = project_dir.join(av_rel);
        let av_tmp = av_abs.with_extension("luau.tmp-openro");
        std::fs::write(&av_tmp, include_str!("templates/R15AvatarKit.luau").as_bytes())
            .and_then(|_| std::fs::rename(&av_tmp, &av_abs))
            .map_err(|e| format!("write {av_rel}: {e}"))?;
        files.push(av_rel.to_string());
    }

    Ok(json!({
        "ok": true,
        "path": mat_rel,
        "files": files,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn anime_face_generate_produces_valid_512_rgba_png() {
        let root = std::env::temp_dir().join(format!("openro-face-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();

        let out = anime_face_generate(
            &root,
            &json!({ "name": "studio_hero", "style": "hero_determined", "eye_color": "#2A94F6" }),
        )
        .expect("face generation succeeds");
        assert_eq!(out["ok"], json!(true));
        assert_eq!(out["path"], json!("art/ui/faces/studio_hero.png"));
        let bytes = std::fs::read(root.join("art/ui/faces/studio_hero.png")).unwrap();
        let (w, h, px) = crate::png_io::decode_rgba(&bytes).unwrap();
        assert_eq!((w, h), (512, 512));
        let opaque = px.iter().filter(|p| p[3] > 200).count();
        assert!(opaque > 15_000, "expected detailed eyes/brows/mouth, got {opaque}");
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn world_kit_generate_builds_requested_blender_mesh_v2_and_pbr_maps() {
        let root = std::env::temp_dir().join(format!("openro-wkit-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();

        let out = world_kit_generate(
            &root,
            &json!({
                "theme": "sanctuary",
                "assets": ["sanctuary_brazier_post", "sanctuary_terrace_planter", "sanctuary_hero_crown_crest"],
                "tex_size": 256
            }),
        )
        .expect("world kit generates cleanly");
        assert_eq!(out["ok"], json!(true));
        assert_eq!(out["count"], json!(3));
        assert_eq!(out["display_name"], json!("Sunlit Sanctuary"));
        for name in ["sanctuary_brazier_post", "sanctuary_terrace_planter", "sanctuary_hero_crown_crest"] {
            assert!(root.join(format!("assets/meshes/{name}.mesh")).is_file());
            assert!(root.join(format!("assets/meshes/{name}.png")).is_file());
            assert!(root.join(format!("assets/meshes/{name}_albedo.png")).is_file());
            assert!(root.join(format!("assets/meshes/{name}_normal.png")).is_file());
            assert!(root.join(format!("assets/meshes/{name}_roughness.png")).is_file());
        }
        let assets = out["assets"].as_array().unwrap();
        assert_eq!(assets[0]["albedo_path"], json!("assets/meshes/sanctuary_brazier_post_albedo.png"));
        assert_eq!(assets[0]["normal_path"], json!("assets/meshes/sanctuary_brazier_post_normal.png"));
        assert_eq!(assets[0]["roughness_path"], json!("assets/meshes/sanctuary_brazier_post_roughness.png"));
        let _ = std::fs::remove_dir_all(&root);
    }
}
