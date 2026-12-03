//! OpenRO v1.56.0 Stylized Anime World Kit, Hair & Face Decal Generators.
//!
//! - `world_kit_generate`: invokes headless Blender 5.x (`anime_world_kit.py`)
//!   to build clean-room, UV-mapped Roblox FileMesh v2.00 (`.mesh`) +
//!   cel-shaded diffuse (`.png`) packs into `assets/meshes/`.
//! - `anime_face_generate`: pure-Rust `512x512` cel-shaded expressive anime
//!   face decal generator writing transparent RGBA PNGs into `art/ui/faces/`.

use crate::opencloud::safe_rel;
use crate::png_io::encode_rgba;
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::Command;

pub const ANIME_WORLD_KIT_SCRIPT: &str = include_str!("bin/anime_world_kit.py");

pub const WORLD_KIT_THEMES: &[&str] = &[
    "sakura_sanctum",
    "vault_raid",
    "corsair_harbor",
    "neon_ward",
];

pub const WORLD_KIT_ASSETS: &[&str] = &[
    "village_house_timber",
    "grand_shrine_tower",
    "arched_village_bridge",
    "cliff_backdrop_segment",
    "layered_sakura_tree",
    "layered_pine_tree",
    "ornate_summon_shrine",
    "village_lantern_post",
    "crate_prop_cluster",
    "courtyard_planter_bed",
    "hair_spiky_shonen",
    "hair_swept_rival",
    "hair_ronin_tail",
];

pub const VAULT_RAID_ASSETS: &[&str] = &[
    "vault_obsidian_door",
    "vault_relic_pedestal",
    "vault_laser_arch",
    "vault_bunker_wall",
    "vault_gold_chest",
    "vault_extract_beacon",
    "vault_neon_pillar",
    "vault_tactical_crates",
];

pub const CORSAIR_HARBOR_ASSETS: &[&str] = &[
    "harbor_timber_pier",
    "harbor_tavern_house",
    "harbor_cannon_tower",
    "harbor_sea_cliff",
    "harbor_palm_cluster",
    "harbor_galleon_bow",
    "harbor_lantern_post",
    "harbor_barrel_stack",
];

pub const NEON_WARD_ASSETS: &[&str] = &[
    "neon_shophouse_tower",
    "neon_archway_gate",
    "neon_holo_kiosk",
    "neon_skywalk_bridge",
    "neon_streetlamp",
    "neon_rooftop_vents",
    "neon_cyber_planter",
    "neon_cliff_wall",
];

pub fn theme_assets(theme: &str) -> Option<&'static [&'static str]> {
    match theme {
        "sakura_sanctum" => Some(WORLD_KIT_ASSETS),
        "vault_raid" => Some(VAULT_RAID_ASSETS),
        "corsair_harbor" => Some(CORSAIR_HARBOR_ASSETS),
        "neon_ward" => Some(NEON_WARD_ASSETS),
        _ => None,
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
        None => "sakura_sanctum".to_string(),
    };
    let default_assets = theme_assets(&theme).unwrap_or(WORLD_KIT_ASSETS);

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
    let script_path = scratch.join(format!("openro_world_kit_{}.py", std::process::id()));
    std::fs::write(&script_path, ANIME_WORLD_KIT_SCRIPT)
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
            "anime_world_kit.py failed (exit {:?}): {} {}",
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
        .ok_or_else(|| format!("anime_world_kit.py emitted no JSON payload: {stdout}"))?;

    if parsed.get("ok").and_then(Value::as_bool) != Some(true) {
        return Err(format!("anime_world_kit.py returned failure: {parsed}"));
    }

    let expected: Vec<String> = if requested.is_empty() {
        default_assets.iter().map(|s| (*s).to_string()).collect()
    } else {
        requested
    };
    let mut verified_files = Vec::new();
    for name in &expected {
        let mesh_file = out_abs.join(format!("{name}.mesh"));
        let png_file = out_abs.join(format!("{name}.png"));
        let mesh_bytes = std::fs::read(&mesh_file)
            .map_err(|e| format!("missing generated mesh {}: {e}", mesh_file.display()))?;
        if !mesh_bytes.starts_with(b"version 2.00\n") {
            return Err(format!("{} missing Roblox version 2.00 header", mesh_file.display()));
        }
        let png_bytes = std::fs::read(&png_file)
            .map_err(|e| format!("missing generated texture {}: {e}", png_file.display()))?;
        if !png_bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
            return Err(format!("{} invalid PNG header", png_file.display()));
        }
        verified_files.push(format!("{rel_out}/{name}.mesh"));
        verified_files.push(format!("{rel_out}/{name}.png"));
    }

    Ok(json!({
        "ok": true,
        "theme": theme,
        "out_dir": rel_out,
        "count": expected.len(),
        "elapsed_ms": parsed.get("elapsed_ms").cloned().unwrap_or(json!(0)),
        "assets": parsed.get("assets").cloned().unwrap_or(json!([])),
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
            &json!({ "name": "shonen_hero", "style": "hero_determined", "eye_color": "#2A94F6" }),
        )
        .expect("face generation succeeds");
        assert_eq!(out["ok"], json!(true));
        assert_eq!(out["path"], json!("art/ui/faces/shonen_hero.png"));
        let bytes = std::fs::read(root.join("art/ui/faces/shonen_hero.png")).unwrap();
        let (w, h, px) = crate::png_io::decode_rgba(&bytes).unwrap();
        assert_eq!((w, h), (512, 512));
        let opaque = px.iter().filter(|p| p[3] > 200).count();
        assert!(opaque > 15_000, "expected detailed eyes/brows/mouth, got {opaque}");
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn world_kit_generate_builds_requested_blender_mesh_v2_and_png() {
        let root = std::env::temp_dir().join(format!("openro-wkit-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();

        let out = world_kit_generate(
            &root,
            &json!({ "assets": ["village_lantern_post", "courtyard_planter_bed", "hair_spiky_shonen"], "tex_size": 256 }),
        )
        .expect("world kit generates cleanly");
        assert_eq!(out["ok"], json!(true));
        assert_eq!(out["count"], json!(3));
        assert!(root.join("assets/meshes/village_lantern_post.mesh").is_file());
        assert!(root.join("assets/meshes/village_lantern_post.png").is_file());
        assert!(root.join("assets/meshes/courtyard_planter_bed.mesh").is_file());
        assert!(root.join("assets/meshes/courtyard_planter_bed.png").is_file());
        assert!(root.join("assets/meshes/hair_spiky_shonen.mesh").is_file());
        assert!(root.join("assets/meshes/hair_spiky_shonen.png").is_file());
        let _ = std::fs::remove_dir_all(&root);
    }
}
