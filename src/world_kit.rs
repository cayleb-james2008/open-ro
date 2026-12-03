//! OpenRO v2.0.0 Olympus World Kit, Sculpted Architecture, Hair & Face Decal Generators.
//!
//! - `world_kit_generate`: invokes headless Blender 5.x (`olympus_world_kit.py`)
//!   to build clean-room, UV-mapped Roblox FileMesh v2.00 (`.mesh`) +
//!   paired PBR maps (`_albedo.png`, `_normal.png`, `_roughness.png`) and diffuse
//!   (`.png`) packs into `assets/meshes/`.
//! - `anime_face_generate`: pure-Rust `512x512` cel-shaded expressive character
//!   face decal generator writing transparent RGBA PNGs into `art/ui/faces/`.

use crate::opencloud::safe_rel;
use crate::png_io::encode_rgba;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::Command;

pub const OLYMPUS_WORLD_KIT_SCRIPT: &str = include_str!("bin/olympus_world_kit.py");
pub const DEFAULT_REALM_PRESET: &str = "olympus";

pub const WORLD_KIT_THEMES: &[&str] = &[
    "olympus",
    "aegean",
    "helios",
    "tartarus",
    "arcadia",
    "aether",
];

pub const OLYMPUS_ASSETS: &[&str] = &[
    "olympus_sanctum_hall",
    "olympus_marble_colonnade",
    "olympus_arched_bridge",
    "olympus_craggy_cliff",
    "olympus_cypress_cluster",
    "olympus_olive_tree",
    "olympus_summon_altar",
    "olympus_brazier_post",
    "olympus_amphora_cluster",
    "olympus_terrace_planter",
    "olympus_hero_crown_crest",
    "olympus_hero_swept_lock",
    "olympus_hero_laurel_braid",
];

pub const AEGEAN_ASSETS: &[&str] = &[
    "aegean_timber_pier",
    "aegean_harbor_villa",
    "aegean_watchtower",
    "aegean_sea_cliff",
    "aegean_palm_groves",
    "aegean_trireme_prow",
    "aegean_harbor_lantern",
    "aegean_cargo_barrels",
];

pub const HELIOS_ASSETS: &[&str] = &[
    "helios_citadel_tower",
    "helios_sun_archway",
    "helios_astral_kiosk",
    "helios_skywalk_span",
    "helios_torch_pylon",
    "helios_brass_orrery",
    "helios_court_planter",
    "helios_basalt_cliff",
];

pub const TARTARUS_ASSETS: &[&str] = &[
    "tartarus_obsidian_gate",
    "tartarus_relic_plinth",
    "tartarus_ward_arch",
    "tartarus_bastion_wall",
    "tartarus_gilded_coffer",
    "tartarus_soul_beacon",
    "tartarus_rune_pillar",
    "tartarus_iron_crates",
];

pub const ARCADIA_ASSETS: &[&str] = &[
    "arcadia_ruined_arch",
    "arcadia_mossy_pavilion",
    "arcadia_vine_oak",
    "arcadia_waterfall_cliff",
    "arcadia_stone_bridge",
    "arcadia_waystone_obelisk",
    "arcadia_flower_planter",
    "arcadia_shepherd_lantern",
];

pub const AETHER_ASSETS: &[&str] = &[
    "aether_sky_spires",
    "aether_celestial_gate",
    "aether_floating_dais",
    "aether_star_bridge",
    "aether_crystal_pillar",
    "aether_cloud_cliff",
    "aether_astrarium_orb",
    "aether_lumina_brazier",
];

pub fn theme_assets(theme: &str) -> Option<&'static [&'static str]> {
    match theme {
        "olympus" => Some(OLYMPUS_ASSETS),
        "aegean" => Some(AEGEAN_ASSETS),
        "helios" => Some(HELIOS_ASSETS),
        "tartarus" => Some(TARTARUS_ASSETS),
        "arcadia" => Some(ARCADIA_ASSETS),
        "aether" => Some(AETHER_ASSETS),
        _ => None,
    }
}

pub fn realm_display_name(theme: &str) -> &'static str {
    match theme {
        "olympus" => "Sunlit Sanctuary",
        "aegean" => "Coastal Harbor",
        "helios" => "Twilight Metropolis",
        "tartarus" => "Obsidian Vault",
        "arcadia" => "Highland Valley",
        "aether" => "Sky Citadel",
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
            let clean = sanitize_slug(raw, "theme")?;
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
    let default_assets = theme_assets(&theme).unwrap_or(OLYMPUS_ASSETS);

    let mut requested: Vec<String> = Vec::new();
    if let Some(arr) = args.get("assets").and_then(Value::as_array) {
        for item in arr {
            if let Some(s) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
                if !is_known_world_kit_asset(s) {
                    return Err(format!("unknown world_kit asset '{s}'"));
                }
                if !requested.iter().any(|x| x == s) {
                    requested.push(s.to_string());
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
    let script_path = scratch.join(format!("olympus_world_kit_{}.py", std::process::id()));
    std::fs::write(&script_path, OLYMPUS_WORLD_KIT_SCRIPT)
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

    Ok(json!({
        "ok": true,
        "theme": theme,
        "display_name": realm_display_name(&theme),
        "out_dir": rel_out,
        "count": expected.len(),
        "elapsed_ms": parsed.get("elapsed_ms").cloned().unwrap_or(json!(0)),
        "assets": enriched_assets,
        "files": verified_files,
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
            &json!({ "name": "olympus_hero", "style": "hero_determined", "eye_color": "#2A94F6" }),
        )
        .expect("face generation succeeds");
        assert_eq!(out["ok"], json!(true));
        assert_eq!(out["path"], json!("art/ui/faces/olympus_hero.png"));
        let bytes = std::fs::read(root.join("art/ui/faces/olympus_hero.png")).unwrap();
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
                "theme": "olympus",
                "assets": ["olympus_brazier_post", "olympus_terrace_planter", "olympus_hero_crown_crest"],
                "tex_size": 256
            }),
        )
        .expect("world kit generates cleanly");
        assert_eq!(out["ok"], json!(true));
        assert_eq!(out["count"], json!(3));
        assert_eq!(out["display_name"], json!("Sunlit Sanctuary"));
        for name in ["olympus_brazier_post", "olympus_terrace_planter", "olympus_hero_crown_crest"] {
            assert!(root.join(format!("assets/meshes/{name}.mesh")).is_file());
            assert!(root.join(format!("assets/meshes/{name}.png")).is_file());
            assert!(root.join(format!("assets/meshes/{name}_albedo.png")).is_file());
            assert!(root.join(format!("assets/meshes/{name}_normal.png")).is_file());
            assert!(root.join(format!("assets/meshes/{name}_roughness.png")).is_file());
        }
        let assets = out["assets"].as_array().unwrap();
        assert_eq!(assets[0]["albedo_path"], json!("assets/meshes/olympus_brazier_post_albedo.png"));
        assert_eq!(assets[0]["normal_path"], json!("assets/meshes/olympus_brazier_post_normal.png"));
        assert_eq!(assets[0]["roughness_path"], json!("assets/meshes/olympus_brazier_post_roughness.png"));
        let _ = std::fs::remove_dir_all(&root);
    }
}
