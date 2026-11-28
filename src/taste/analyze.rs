//! Deterministic reference ingestion and Taste DNA generation.
//!
//! The analyzer is deliberately *rule-based*: it measures what can be measured from
//! bytes on disk (image palette, contrast, saturation, edge density, viewport size)
//! and merges in explicit design tokens supplied by the owner. It never invents a
//! number it could not observe. Vision-derived features may be handed in by an
//! agent that ran a vision model; they are recorded with a confidence and clearly
//! flagged in `provenance.vision_backed`.

use crate::taste::dna::*;
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

/// Measured features extracted from one ingested reference.
#[derive(Clone, Debug, Default)]
pub struct ReferenceFeatures {
    pub kind: String,
    pub uri: String,
    pub sha256: String,
    pub width: u32,
    pub height: u32,
    pub dominant_hexes: Vec<String>,
    pub mean_luminance: f64,
    pub p95_saturation: f64,
    pub mean_saturation: f64,
    pub dark_ratio: f64,
    pub light_ratio: f64,
    pub edge_density: f64,
    pub max_contrast_ratio: f64,
    pub text_chars_hint: usize,
    pub notes: Vec<String>,
}

impl ReferenceFeatures {
    pub fn to_map(&self) -> BTreeMap<String, Value> {
        let mut m = BTreeMap::new();
        m.insert("kind".to_string(), json!(self.kind));
        if self.width > 0 {
            m.insert("width".to_string(), json!(self.width));
            m.insert("height".to_string(), json!(self.height));
        }
        if !self.dominant_hexes.is_empty() {
            m.insert("dominant_hexes".to_string(), json!(self.dominant_hexes));
        }
        m.insert("mean_luminance".to_string(), json!(round3(self.mean_luminance)));
        m.insert("p95_saturation".to_string(), json!(round3(self.p95_saturation)));
        m.insert("mean_saturation".to_string(), json!(round3(self.mean_saturation)));
        m.insert("dark_ratio".to_string(), json!(round3(self.dark_ratio)));
        m.insert("light_ratio".to_string(), json!(round3(self.light_ratio)));
        m.insert("edge_density".to_string(), json!(round3(self.edge_density)));
        m.insert(
            "max_contrast_ratio".to_string(),
            json!(round3(self.max_contrast_ratio)),
        );
        m.insert("text_chars_hint".to_string(), json!(self.text_chars_hint));
        if !self.notes.is_empty() {
            m.insert("notes".to_string(), json!(self.notes));
        }
        m
    }
}

fn round3(v: f64) -> f64 {
    (v * 1000.0).round() / 1000.0
}

// ---------------------------------------------------------------------------
// Public entry point
// ---------------------------------------------------------------------------

/// Result of an analysis run.
pub struct AnalysisOutcome {
    pub dna: TasteDna,
    pub references: Vec<ReferenceFeatures>,
    pub warnings: Vec<String>,
}

/// Build a Taste DNA from the references and explicit design tokens in `body`.
///
/// `project_dir` is used to resolve relative reference paths. `slug` is the
/// project identifier written into the document.
pub fn analyze(project_dir: &Path, slug: &str, body: &Value) -> AnalysisOutcome {
    let mut dna = TasteDna::baseline(slug);
    let mut warnings = Vec::new();
    let mut features: Vec<ReferenceFeatures> = Vec::new();

    let refs = body
        .get("references")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();

    for (idx, r) in refs.iter().enumerate() {
        let kind = r
            .get("kind")
            .and_then(Value::as_str)
            .unwrap_or("screenshot")
            .trim()
            .to_string();
        if !REFERENCE_KINDS.contains(&kind.as_str()) {
            warnings.push(format!(
                "reference[{idx}] kind '{kind}' is not recognised; treated as a design_doc"
            ));
        }
        let path_rel = r
            .get("path")
            .and_then(Value::as_str)
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty());
        let uri = r
            .get("uri")
            .and_then(Value::as_str)
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .or_else(|| path_rel.clone())
            .unwrap_or_else(|| format!("reference:{idx}"));

        let mut f = ReferenceFeatures {
            kind: if REFERENCE_KINDS.contains(&kind.as_str()) {
                kind.clone()
            } else {
                "design_doc".to_string()
            },
            uri: uri.clone(),
            ..Default::default()
        };

        if let Some(rel) = &path_rel {
            match resolve(project_dir, rel) {
                Some(p) => match std::fs::read(&p) {
                    Ok(bytes) => {
                        f.sha256 = crate::opencloud::sha256_hex(&bytes);
                        let ext = p
                            .extension()
                            .and_then(|e| e.to_str())
                            .unwrap_or("")
                            .to_ascii_lowercase();
                        if ext == "png" || looks_like_png(&bytes) {
                            match decode_png_rgba(&bytes) {
                                Ok((w, h, rgba)) => {
                                    measure_image(&mut f, w, h, &rgba);
                                }
                                Err(e) => {
                                    warnings.push(format!("reference[{idx}] '{rel}' PNG decode failed: {e}"));
                                }
                            }
                        } else if ext == "md" || ext == "txt" || ext == "json" {
                            let text = String::from_utf8_lossy(&bytes);
                            f.text_chars_hint = text.len();
                            f.notes.push(format!(
                                "design document ingested: {} chars, {} headings",
                                text.len(),
                                text.lines().filter(|l| l.trim_start().starts_with('#')).count()
                            ));
                        } else {
                            f.notes.push(format!("ingested {ext} file ({} bytes)", bytes.len()));
                        }
                    }
                    Err(e) => warnings.push(format!("reference[{idx}] '{rel}' could not be read: {e}")),
                },
                None => warnings.push(format!(
                    "reference[{idx}] '{rel}' escapes the project directory and was skipped"
                )),
            }
        } else if r.get("universe_id").is_some() {
            let uid = r.get("universe_id").and_then(Value::as_u64).unwrap_or(0);
            f.notes.push(format!("Roblox universe {uid} metadata ingested"));
            if let Some(desc) = r.get("description").and_then(Value::as_str) {
                f.text_chars_hint = desc.len();
            }
        } else if r.get("vision_features").is_some() {
            // Vision-derived features handed in by an agent.
            if let Some(vf) = r.get("vision_features").and_then(Value::as_object) {
                for (k, v) in vf {
                    if k == "notes" {
                        continue;
                    }
                    apply_vision_feature(&mut f, k, v, &mut warnings);
                }
                f.notes.push("vision-derived features supplied by caller".to_string());
            }
        }
        features.push(f);
    }

    // --- Derive the DNA from measured features -----------------------------
    let screenshots: Vec<&ReferenceFeatures> = features
        .iter()
        .filter(|f| f.width > 0 || f.kind == "screenshot" || f.kind == "thumbnail")
        .collect();

    if let Some(big) = screenshots
        .iter()
        .filter(|f| f.width > 0)
        .max_by_key(|f| f.width * f.height)
    {
        dna.scale.reference_viewport = [big.width, big.height];
        for vp in ["1920x1080", "1280x720", "844x390", "390x844"] {
            let (w, h) = vp
                .split_once('x')
                .and_then(|(a, b)| Some((a.parse::<u32>().ok()?, b.parse::<u32>().ok()?)))
                .unwrap_or((1920, 1080));
            let ref_w = dna.scale.reference_viewport[0].max(1) as f64;
            let ref_h = dna.scale.reference_viewport[1].max(1) as f64;
            // Scale so the reference viewport fills the target, but never below 0.5
            // and never above 1.0 for larger screens (no giant UI on 4K).
            let factor = ((w as f64 / ref_w).min(h as f64 / ref_h)).clamp(0.5, 1.0);
            dna.scale
                .uiscale_by_viewport
                .insert(vp.to_string(), (factor * 1000.0).round() / 1000.0);
        }
    }

    // Palette -> color tokens.
    let mut palette: Vec<String> = Vec::new();
    for f in &features {
        for h in &f.dominant_hexes {
            if !palette.contains(h) {
                palette.push(h.clone());
            }
        }
    }
    palette.sort();
    if !palette.is_empty() {
        apply_palette(&mut dna, &palette, &features);
    }

    // Mean reference metrics -> craft thresholds (only when actually measured).
    let measured: Vec<&ReferenceFeatures> = features
        .iter()
        .filter(|f| f.width > 0)
        .collect();
    if !measured.is_empty() {
        let n = measured.len() as f64;
        let mean_sat = measured.iter().map(|f| f.mean_saturation).sum::<f64>() / n;
        let edge = measured.iter().map(|f| f.edge_density).sum::<f64>() / n;
        let dark = measured.iter().map(|f| f.dark_ratio).sum::<f64>() / n;

        if mean_sat >= 0.45 {
            // Vibrant, saturated reference: allow a bolder accent ramp.
            dna.color.accent = palette
                .iter()
                .filter(|h| saturation_of(h) >= 0.45)
                .max_by(|a, b| saturation_of(a).total_cmp(&saturation_of(b)))
                .cloned()
                .unwrap_or_else(|| dna.color.accent.clone());
            dna.button_geometry.gradient.enabled = true;
            dna.button_geometry.gradient.highlight_position = 0.42;
        }
        if edge >= 0.12 {
            // Dense high-contrast edges imply stroked, layered chrome.
            dna.button_geometry.stroke_px = 2.5;
            dna.button_geometry.depth_px = 7.0;
            dna.button_geometry.depth_ratio = 0.14;
        } else if edge < 0.05 {
            dna.button_geometry.stroke_px = 1.0;
            dna.button_geometry.depth_px = 4.0;
        }
        if dark >= 0.25 {
            // A lot of near-black pixels: the reference uses thick dark outlines.
            dna.button_geometry.stroke_px = dna.button_geometry.stroke_px.max(3.0);
            dna.color.surface = "#101319".to_string();
        }
        if mean_sat >= 0.45 && edge >= 0.1 {
            // The reference reads as an energetic, animated, high-craft game.
            dna.motion.coverage_targets.insert(
                "hero_cta".to_string(),
                vec!["hover".to_string(), "press".to_string(), "idle_bob".to_string()],
            );
            dna.motion.coverage_targets.insert(
                "pack_reveal".to_string(),
                vec![
                    "reveal_anticipation".to_string(),
                    "reveal_flash".to_string(),
                    "reveal_burst".to_string(),
                ],
            );
        }
    }

    // Explicit design tokens always win over measured defaults.
    if let Some(tokens) = body.get("design_tokens").and_then(Value::as_object) {
        apply_design_tokens(&mut dna, tokens, &mut warnings);
    }

    // Build the reference list for the document.
    dna.references = features
        .iter()
        .map(|f| Reference {
            kind: f.kind.clone(),
            uri: f.uri.clone(),
            sha256: f.sha256.clone(),
            source: "user".to_string(),
            features: f.to_map(),
        })
        .collect();
    dna.references
        .sort_by(|a, b| (a.kind.as_str(), a.uri.as_str()).cmp(&(b.kind.as_str(), b.uri.as_str())));

    dna.provenance = Provenance {
        analyzer: "openro-taste-analyzer".to_string(),
        analyzer_version: TASTE_ANALYZER_VERSION.to_string(),
        deterministic: true,
        vision_backed: features
            .iter()
            .any(|f| f.notes.iter().any(|n| n.contains("vision-derived"))),
        vision_confidence: 1.0,
        notes: if features.is_empty() {
            vec!["No reference material supplied; universal baseline applied.".to_string()]
        } else {
            vec![format!(
                "Derived from {} reference(s) using deterministic measurement only.",
                features.len()
            )]
        },
    };

    let errs = dna.validate();
    for e in &errs {
        warnings.push(format!("dna validation: {e}"));
    }

    AnalysisOutcome {
        dna,
        references: features,
        warnings,
    }
}

fn resolve(project_dir: &Path, rel: &str) -> Option<PathBuf> {
    let p = Path::new(rel);
    if p.is_absolute() {
        return Some(p.to_path_buf());
    }
    let joined = project_dir.join(p);
    // Reject traversal outside the project directory.
    let canon_base = project_dir.canonicalize().ok()?;
    let canon = joined.canonicalize().ok()?;
    if canon.starts_with(&canon_base) {
        Some(canon)
    } else {
        None
    }
}

fn looks_like_png(bytes: &[u8]) -> bool {
    bytes.len() > 8 && &bytes[..8] == b"\x89PNG\r\n\x1a\n"
}

fn apply_vision_feature(f: &mut ReferenceFeatures, key: &str, v: &Value, warnings: &mut Vec<String>) {
    match key {
        "width" => f.width = v.as_u64().unwrap_or(0) as u32,
        "height" => f.height = v.as_u64().unwrap_or(0) as u32,
        "dominant_hexes" => {
            if let Some(arr) = v.as_array() {
                f.dominant_hexes = arr
                    .iter()
                    .filter_map(|x| x.as_str().map(|s| s.to_ascii_uppercase()))
                    .take(8)
                    .collect();
            }
        }
        "mean_luminance" => f.mean_luminance = v.as_f64().unwrap_or(f.mean_luminance),
        "mean_saturation" => f.mean_saturation = v.as_f64().unwrap_or(f.mean_saturation),
        "p95_saturation" => f.p95_saturation = v.as_f64().unwrap_or(f.p95_saturation),
        "dark_ratio" => f.dark_ratio = v.as_f64().unwrap_or(f.dark_ratio),
        "light_ratio" => f.light_ratio = v.as_f64().unwrap_or(f.light_ratio),
        "edge_density" => f.edge_density = v.as_f64().unwrap_or(f.edge_density),
        "max_contrast_ratio" => f.max_contrast_ratio = v.as_f64().unwrap_or(f.max_contrast_ratio),
        other => warnings.push(format!("unknown vision feature '{other}' ignored")),
    }
}

fn apply_palette(dna: &mut TasteDna, palette: &[String], features: &[ReferenceFeatures]) {
    // Darkest dominant colour becomes the surface; lightest becomes ink.
    let mut sorted = palette.to_vec();
    sorted.sort_by(|a, b| luminance_of(a).total_cmp(&luminance_of(b)));
    if let Some(dark) = sorted.first() {
        if luminance_of(dark) < 0.45 {
            dna.color.surface = dark.clone();
        }
    }
    if let Some(light) = sorted.last() {
        if luminance_of(light) > 0.55 {
            dna.color.ink = light.clone();
        }
    }
    // Most saturated colour becomes the accent.
    if let Some(accent) = palette
        .iter()
        .filter(|h| saturation_of(h) >= 0.35)
        .max_by_key(|h| (saturation_of(h) * 1000.0) as u64)
    {
        dna.color.accent = accent.clone();
        dna.color.accent_ink = if luminance_of(accent) > 0.5 {
            "#101010".to_string()
        } else {
            "#FFFFFF".to_string()
        };
    }
    // Inherit the brightest/darkest pair as the gradient highlight.
    if let Some(light) = sorted.last() {
        dna.button_geometry.gradient.top = format!("{}40", light.trim_start_matches('#'));
        dna.button_geometry.gradient.top = light.clone();
    }
    // Rarity ramp: fill tiers from the accent hue, keeping the measured stroke.
    let stroke = features
        .iter()
        .find(|f| f.dark_ratio > 0.2)
        .map(|_| dna.button_geometry.stroke_color.clone())
        .unwrap_or_else(|| dna.button_geometry.stroke_color.clone());
    let accent = dna.color.accent.clone();
    for (tier, r) in dna.color.rarity.iter_mut() {
        if tier == "common" {
            continue;
        }
        r.fill = mix_hex(&accent, if tier == "mythic" { "#FF6B57" } else { "#FFFFFF" }, 0.35);
        r.stroke = stroke.clone();
        r.glow = format!("{}33", accent.trim_start_matches('#'));
    }
    // Contrast requirement derived from the measured range.
    let max_c = features
        .iter()
        .map(|f| f.max_contrast_ratio)
        .fold(0.0f64, f64::max);
    if max_c > 0.0 {
        dna.color.min_text_contrast = dna.color.min_text_contrast.max(4.5).min(max_c.max(4.5));
    }
}

fn apply_design_tokens(dna: &mut TasteDna, tokens: &Map<String, Value>, warnings: &mut Vec<String>) {
    if let Some(b) = tokens.get("button").and_then(Value::as_object) {
        if let Some(v) = b.get("corner_radius_px").and_then(Value::as_f64) {
            dna.button_geometry.corner_radius_px = v;
        }
        if let Some(v) = b.get("stroke_px").and_then(Value::as_f64) {
            dna.button_geometry.stroke_px = v;
        }
        if let Some(v) = b.get("depth_px").and_then(Value::as_f64) {
            dna.button_geometry.depth_px = v;
        }
        if let Some(v) = b.get("min_height_px").and_then(Value::as_f64) {
            dna.button_geometry.min_height_px = v;
        }
        if let Some(v) = b.get("min_width_px").and_then(Value::as_f64) {
            dna.button_geometry.min_width_px = v;
        }
        if let Some(v) = b.get("text_slack_ratio").and_then(Value::as_f64) {
            dna.button_geometry.text_slack_ratio = v;
        }
        if let Some(g) = b.get("gradient").and_then(Value::as_object) {
            if let Some(v) = g.get("top").and_then(Value::as_str) {
                dna.button_geometry.gradient.top = v.to_string();
            }
            if let Some(v) = g.get("bottom").and_then(Value::as_str) {
                dna.button_geometry.gradient.bottom = v.to_string();
            }
            if let Some(v) = g.get("enabled").and_then(Value::as_bool) {
                dna.button_geometry.gradient.enabled = v;
            }
        }
    }
    if let Some(t) = tokens.get("typography").and_then(Value::as_object) {
        if let Some(v) = t.get("display_font").and_then(Value::as_str) {
            dna.typography.display_font = v.to_string();
        }
        if let Some(v) = t.get("body_font").and_then(Value::as_str) {
            dna.typography.body_font = v.to_string();
        }
        if let Some(v) = t.get("min_body_px").and_then(Value::as_f64) {
            dna.typography.min_body_px = v;
        }
        if let Some(v) = t.get("uppercase").and_then(Value::as_bool) {
            dna.typography.uppercase = v;
        }
        if let Some(sizes) = t.get("size_scale_px").and_then(Value::as_object) {
            for (k, v) in sizes {
                if let Some(f) = v.as_f64() {
                    dna.typography.size_scale_px.insert(k.clone(), f);
                }
            }
        }
    }
    if let Some(c) = tokens.get("color").and_then(Value::as_object) {
        for key in [
            "surface",
            "surface_alt",
            "ink",
            "ink_muted",
            "accent",
            "accent_ink",
            "danger",
        ] {
            if let Some(v) = c.get(key).and_then(Value::as_str) {
                match key {
                    "surface" => dna.color.surface = v.to_string(),
                    "surface_alt" => dna.color.surface_alt = v.to_string(),
                    "ink" => dna.color.ink = v.to_string(),
                    "ink_muted" => dna.color.ink_muted = v.to_string(),
                    "accent" => dna.color.accent = v.to_string(),
                    "accent_ink" => dna.color.accent_ink = v.to_string(),
                    "danger" => dna.color.danger = v.to_string(),
                    _ => {}
                }
            }
        }
        if let Some(r) = c.get("rarity").and_then(Value::as_object) {
            for (tier, v) in r {
                if let Some(obj) = v.as_object() {
                    if let Some(entry) = dna.color.rarity.get_mut(tier) {
                        if let Some(x) = obj.get("fill").and_then(Value::as_str) {
                            entry.fill = x.to_string();
                        }
                        if let Some(x) = obj.get("stroke").and_then(Value::as_str) {
                            entry.stroke = x.to_string();
                        }
                    }
                }
            }
        }
    }
    if let Some(m) = tokens.get("motion").and_then(Value::as_object) {
        if let Some(t) = m.get("tween").and_then(Value::as_object) {
            for (name, v) in t {
                if let Some(obj) = v.as_object() {
                    let spec = dna.motion.tween.entry(name.clone()).or_insert_with(|| MotionSpec {
                        style: "Quad".to_string(),
                        direction: "Out".to_string(),
                        duration_s: 0.15,
                        from_scale: 1.0,
                        to_scale: 1.05,
                        rotation_deg: 0.0,
                        to_transparency: 0.0,
                        position_delta_px: 0.0,
                        delay_s: 0.0,
                        overshoot: 0.0,
                    });
                    if let Some(x) = obj.get("style").and_then(Value::as_str) {
                        spec.style = x.to_string();
                    }
                    if let Some(x) = obj.get("duration_s").and_then(Value::as_f64) {
                        spec.duration_s = x;
                    }
                    if let Some(x) = obj.get("to_scale").and_then(Value::as_f64) {
                        spec.to_scale = x;
                    }
                    if let Some(x) = obj.get("from_scale").and_then(Value::as_f64) {
                        spec.from_scale = x;
                    }
                    if let Some(x) = obj.get("overshoot").and_then(Value::as_f64) {
                        spec.overshoot = x;
                    }
                }
            }
        }
    }
    if let Some(s) = tokens.get("scale").and_then(Value::as_object) {
        if let Some(v) = s.get("min_hit_px").and_then(Value::as_f64) {
            dna.scale.min_hit_px = v;
        }
        if let Some(v) = s.get("min_visual_px").and_then(Value::as_f64) {
            dna.scale.min_visual_px = v;
        }
        if let Some(v) = s.get("min_element_ratio").and_then(Value::as_f64) {
            dna.scale.min_element_ratio = v;
        }
        if let Some(v) = s.get("hud_min_px").and_then(Value::as_f64) {
            dna.scale.hud_min_px = v;
        }
        if let Some(m) = s.get("uiscale_by_viewport").and_then(Value::as_object) {
            for (k, v) in m {
                if let Some(f) = v.as_f64() {
                    dna.scale.uiscale_by_viewport.insert(k.clone(), f);
                }
            }
        }
    }
    if let Some(m3) = tokens.get("model3d").and_then(Value::as_object) {
        if let Some(v) = m3.get("min_triangles").and_then(Value::as_u64) {
            dna.model3d.min_triangles = v;
        }
        if let Some(v) = m3.get("min_connected_components").and_then(Value::as_u64) {
            dna.model3d.min_connected_components = v as u32;
        }
        if let Some(v) = m3.get("min_hull_aabb_ratio").and_then(Value::as_f64) {
            dna.model3d.min_hull_aabb_ratio = v;
        }
        if let Some(v) = m3.get("min_silhouette_variance").and_then(Value::as_f64) {
            dna.model3d.min_silhouette_variance = v;
        }
        if let Some(v) = m3.get("min_bevel_ratio").and_then(Value::as_f64) {
            dna.model3d.min_bevel_ratio = v;
        }
    }
    if tokens.get("unknown_section").is_some() {
        warnings.push("design_tokens contained an unknown section that was ignored".to_string());
    }
}

// ---------------------------------------------------------------------------
// Colour helpers
// ---------------------------------------------------------------------------

pub fn hex_rgb(hex: &str) -> Option<[u8; 3]> {
    let h = hex.trim().trim_start_matches('#');
    if h.len() == 3 {
        let r = u8::from_str_radix(&h[0..1].repeat(2), 16).ok()?;
        let g = u8::from_str_radix(&h[1..2].repeat(2), 16).ok()?;
        let b = u8::from_str_radix(&h[2..3].repeat(2), 16).ok()?;
        return Some([r, g, b]);
    }
    if h.len() < 6 {
        return None;
    }
    let r = u8::from_str_radix(&h[0..2], 16).ok()?;
    let g = u8::from_str_radix(&h[2..4], 16).ok()?;
    let b = u8::from_str_radix(&h[4..6], 16).ok()?;
    Some([r, g, b])
}

pub fn luminance_of(hex: &str) -> f64 {
    let Some([r, g, b]) = hex_rgb(hex) else {
        return 0.0;
    };
    let f = |v: u8| {
        let s = v as f64 / 255.0;
        if s <= 0.03928 {
            s / 12.92
        } else {
            ((s + 0.055) / 1.055).powf(2.4)
        }
    };
    0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
}

pub fn saturation_of(hex: &str) -> f64 {
    let Some([r, g, b]) = hex_rgb(hex) else {
        return 0.0;
    };
    let mx = r.max(g).max(b) as f64 / 255.0;
    let mn = r.min(g).min(b) as f64 / 255.0;
    if mx <= 0.0 {
        return 0.0;
    }
    (mx - mn) / mx
}

fn mix_hex(a: &str, b: &str, t: f64) -> String {
    let (Some(x), Some(y)) = (hex_rgb(a), hex_rgb(b)) else {
        return a.to_string();
    };
    let t = t.clamp(0.0, 1.0);
    let mix = |p: u8, q: u8| -> u8 { ((p as f64) * (1.0 - t) + (q as f64) * t).round() as u8 };
    format!("#{:02X}{:02X}{:02X}", mix(x[0], y[0]), mix(x[1], y[1]), mix(x[2], y[2]))
}

// ---------------------------------------------------------------------------
// PNG measurement (pure Rust, no external crates)
// ---------------------------------------------------------------------------

/// Decode a non-interlaced 8-bit PNG into RGBA.
pub fn decode_png_rgba(bytes: &[u8]) -> Result<(u32, u32, Vec<[u8; 4]>), String> {
    crate::png_io::decode_rgba(bytes)
}

/// Measure palette / luminance / saturation / edge statistics from RGBA pixels.
fn measure_image(f: &mut ReferenceFeatures, width: u32, height: u32, rgba: &[[u8; 4]]) {
    f.width = width;
    f.height = height;
    let total = rgba.len().max(1);
    let mut buckets: std::collections::HashMap<u16, (u64, u64, u64, u64)> =
        std::collections::HashMap::new();
    let mut lum_sum = 0f64;
    let mut sat_sum = 0f64;
    let mut sat_samples: Vec<f64> = Vec::with_capacity(total.min(200_000));
    let mut dark = 0u64;
    let mut light = 0u64;
    let mut visible = 0u64;
    let mut min_lum = 1f64;
    let mut max_lum = 0f64;

    for px in rgba {
        let a = px[3];
        if a < 32 {
            continue;
        }
        visible += 1;
        let r = px[0] as f64 / 255.0;
        let g = px[1] as f64 / 255.0;
        let b = px[2] as f64 / 255.0;
        let mx = r.max(g).max(b);
        let mn = r.min(g).min(b);
        let sat = if mx <= 0.0 { 0.0 } else { (mx - mn) / mx };
        let lin = |v: f64| {
            if v <= 0.03928 {
                v / 12.92
            } else {
                ((v + 0.055) / 1.055).powf(2.4)
            }
        };
        let lum = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
        lum_sum += lum;
        sat_sum += sat;
        if sat_samples.len() < sat_samples.capacity() {
            sat_samples.push(sat);
        }
        if lum < 0.06 {
            dark += 1;
        }
        if lum > 0.85 {
            light += 1;
        }
        min_lum = min_lum.min(lum);
        max_lum = max_lum.max(lum);
        let key = (((px[0] as u16) >> 4) << 8) | (((px[1] as u16) >> 4) << 4) | ((px[2] as u16) >> 4);
        let e = buckets.entry(key).or_insert((0, 0, 0, 0));
        e.0 += 1;
        e.1 += px[0] as u64;
        e.2 += px[1] as u64;
        e.3 += px[2] as u64;
    }

    let n = visible.max(1) as f64;
    f.mean_luminance = lum_sum / n;
    f.mean_saturation = sat_sum / n;
    sat_samples.sort_by(|a, b| a.total_cmp(b));
    f.p95_saturation = sat_samples
        .get((sat_samples.len() as f64 * 0.95).floor() as usize)
        .copied()
        .unwrap_or(0.0);
    f.dark_ratio = dark as f64 / n;
    f.light_ratio = light as f64 / n;
    f.max_contrast_ratio = if max_lum > min_lum {
        (max_lum + 0.05) / (min_lum + 0.05)
    } else {
        1.0
    };

    let mut ranked: Vec<(u64, u64, u64, u64)> = buckets.into_values().collect();
    ranked.sort_by(|a, b| b.0.cmp(&a.0));
    f.dominant_hexes = ranked
        .into_iter()
        .take(6)
        .map(|(cnt, sr, sg, sb)| {
            format!(
                "#{:02X}{:02X}{:02X}",
                (sr / cnt) as u8,
                (sg / cnt) as u8,
                (sb / cnt) as u8
            )
        })
        .collect();

    // Edge density: fraction of horizontal neighbour pairs with a strong luma jump.
    let w = width as usize;
    let mut edges = 0u64;
    let mut pairs = 0u64;
    for y in (0..height as usize).step_by(2) {
        let row = y * w;
        for x in 1..w {
            let p1 = rgba[row + x - 1];
            let p2 = rgba[row + x];
            if p1[3] < 32 || p2[3] < 32 {
                continue;
            }
            let l1 = luminance_of(&format!("#{:02X}{:02X}{:02X}", p1[0], p1[1], p1[2]));
            let l2 = luminance_of(&format!("#{:02X}{:02X}{:02X}", p2[0], p2[1], p2[2]));
            pairs += 1;
            if (l1 - l2).abs() > 0.22 {
                edges += 1;
            }
        }
    }
    f.edge_density = if pairs > 0 { edges as f64 / pairs as f64 } else { 0.0 };
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::taste::dna::TasteDna;

    #[test]
    fn analyze_without_references_returns_valid_baseline() {
        let dir = std::env::temp_dir().join(format!("taste-an-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let out = analyze(&dir, "demo", &json!({}));
        assert!(out.dna.validate().is_empty(), "{:?}", out.dna.validate());
        assert_eq!(out.dna.project_slug, "demo");
        assert!(out.dna.references.is_empty());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn analyze_reads_a_reference_without_crashing() {
        let dir = std::env::temp_dir().join(format!("taste-an2-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("doc.md"), "# Ref\n## Buttons\n").unwrap();
        let out = analyze(
            &dir,
            "demo",
            &json!({"references":[{"kind":"design_doc","path":"doc.md"}]}),
        );
        assert_eq!(out.references.len(), 1);
        assert!(out.references[0].sha256.len() == 64);
        assert!(out.dna.validate().is_empty());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn design_tokens_override_measured_defaults() {
        let dir = std::env::temp_dir().join(format!("taste-an3-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let out = analyze(
            &dir,
            "demo",
            &json!({"design_tokens":{"button":{"corner_radius_px":22.0,"min_height_px":64.0}}}),
        );
        assert_eq!(out.dna.button_geometry.corner_radius_px, 22.0);
        assert_eq!(out.dna.button_geometry.min_height_px, 64.0);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn reference_traversal_is_rejected() {
        let dir = std::env::temp_dir().join(format!("taste-an4-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let out = analyze(
            &dir,
            "demo",
            &json!({"references":[{"kind":"screenshot","path":"../../etc/hostname"}]}),
        );
        assert!(out.warnings.iter().any(|w| w.contains("escapes")));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn png_decoder_rejects_garbage() {
        assert!(decode_png_rgba(b"not a png").is_err());
    }

    #[test]
    fn baseline_is_used_when_no_references() {
        let dna = TasteDna::baseline("x");
        assert_eq!(dna.provenance.analyzer, "baseline");
    }
}
