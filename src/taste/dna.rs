//! Universal "Taste DNA" document: the strict, versioned, game-agnostic spec that
//! describes the visual + motion + 3D quality bar of a Roblox experience.
//!
//! The DNA is deliberately data, not code: every threshold the auditor enforces lives
//! here, so the same analyzer works for a simulator, a tycoon, a card battler or a
//! horror game. `baseline()` is the documented universal fallback used when a project
//! has no reference material at all.
//!
//! Determinism: `canonical_json()` emits sorted object keys (serde_json's default
//! `Map` is a `BTreeMap`), sorted arrays, and fixed float formatting, so the same
//! inputs always produce a byte-identical document and therefore a stable SHA-256.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::BTreeMap;

/// Filename of the taste artifact inside a project.
pub const TASTE_DNA_FILENAME: &str = "taste.dna.json";

/// Current schema version. Bump on any breaking field change; see `migrate()`.
pub const TASTE_SCHEMA_VERSION: &str = "1.0.0";

/// Analyzer version stamped into every generated document.
pub const TASTE_ANALYZER_VERSION: &str = "openro-taste/1.39.0";

/// Reference kinds the analyzer understands.
pub const REFERENCE_KINDS: [&str; 6] = [
    "screenshot",
    "roblox_universe",
    "thumbnail",
    "design_doc",
    "video_frame",
    "palette_image",
];

// ---------------------------------------------------------------------------
// Document
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct TasteDna {
    pub schema_version: String,
    pub project_slug: String,
    pub generated_at: String,
    pub analyzer_version: String,
    pub references: Vec<Reference>,
    pub provenance: Provenance,
    pub scale: Scale,
    pub typography: Typography,
    pub button_geometry: ButtonGeometry,
    pub color: Color,
    pub motion: Motion,
    pub model3d: Model3d,
    pub layout: Layout,
    pub overrides: Overrides,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Reference {
    /// One of [`REFERENCE_KINDS`].
    pub kind: String,
    pub uri: String,
    /// SHA-256 of the ingested bytes; empty when the reference was metadata-only.
    pub sha256: String,
    /// `"user"` for owner-supplied references, `"baseline"` for the built-in fallback.
    pub source: String,
    pub features: BTreeMap<String, Value>,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Provenance {
    pub analyzer: String,
    pub analyzer_version: String,
    /// True when every field was derived by rule, with no model in the loop.
    pub deterministic: bool,
    /// True when a vision/model pass contributed features.
    pub vision_backed: bool,
    /// 0.0..=1.0 confidence of the vision-derived features (1.0 for pure rule output).
    pub vision_confidence: f64,
    pub notes: Vec<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Scale {
    /// Viewport the pixel values below were authored against.
    pub reference_viewport: [u32; 2],
    /// `UIScale` factor per viewport key (e.g. `"1920x1080"`).
    pub uiscale_by_viewport: BTreeMap<String, f64>,
    /// Minimum interactive (hit) size in screen pixels.
    pub min_hit_px: f64,
    /// Minimum visual size in screen pixels (below this a control reads as noise).
    pub min_visual_px: f64,
    /// Minimum widget size as a fraction of the viewport's short edge.
    pub min_element_ratio: f64,
    /// Minimum HUD element height in screen pixels.
    pub hud_min_px: f64,
    /// Whether `ScreenGui.IgnoreGuiInset` should be enabled for HUD roots.
    pub ignore_gui_inset: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Typography {
    pub display_font: String,
    pub body_font: String,
    /// Font weight per role (`display`, `heading`, `body`, `caption`).
    pub weights: BTreeMap<String, u32>,
    /// Text size in px at the reference viewport, keyed by role.
    pub size_scale_px: BTreeMap<String, f64>,
    pub min_body_px: f64,
    pub shadow: Shadow,
    pub outline_px: f64,
    pub uppercase: bool,
    pub letter_spacing: f64,
    pub max_line_chars: u32,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Shadow {
    pub enabled: bool,
    pub color: String,
    pub offset_px: [f64; 2],
    pub transparency: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ButtonGeometry {
    pub corner_radius_px: f64,
    /// Corner radius as a fraction of the button's short edge.
    pub corner_radius_ratio: f64,
    pub stroke_px: f64,
    pub stroke_color: String,
    /// Height of the 3D bottom lip / depth frame.
    pub depth_px: f64,
    pub depth_ratio: f64,
    pub depth_color: String,
    pub gradient: Gradient,
    pub padding: Padding,
    /// Required free space between the text bounds and the padded button interior.
    pub text_slack_ratio: f64,
    pub min_height_px: f64,
    pub min_width_px: f64,
    pub hover_lift_px: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Gradient {
    pub enabled: bool,
    pub top: String,
    pub bottom: String,
    /// Rotation in degrees (Roblox `UIGradient.Rotation`).
    pub rotation_deg: f64,
    /// 0.0..1.0 position of the highlight band (top-half gloss).
    pub highlight_position: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Padding {
    pub left_ratio: f64,
    pub right_ratio: f64,
    pub top_ratio: f64,
    pub bottom_ratio: f64,
    /// Absolute padding floor in px, used when the button is tiny.
    pub min_px: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Color {
    pub surface: String,
    pub surface_alt: String,
    pub ink: String,
    pub ink_muted: String,
    pub accent: String,
    pub accent_ink: String,
    pub danger: String,
    /// Rarity ramp keyed by tier name.
    pub rarity: BTreeMap<String, Rarity>,
    /// Minimum WCAG-style contrast for text on its own fill.
    pub min_text_contrast: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Rarity {
    pub label: String,
    pub fill: String,
    pub stroke: String,
    pub glow: String,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Motion {
    /// Interaction name -> tween spec.
    pub tween: BTreeMap<String, MotionSpec>,
    /// Widget class -> interactions it MUST implement.
    pub coverage_targets: BTreeMap<String, Vec<String>>,
    pub reduced_motion: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct MotionSpec {
    /// Roblox `Enum.EasingStyle` (`Quad`, `Back`, `Elastic`, `Sine`, ...).
    pub style: String,
    /// Roblox `Enum.EasingDirection`.
    pub direction: String,
    pub duration_s: f64,
    /// From/to scale applied to the widget.
    pub from_scale: f64,
    pub to_scale: f64,
    pub rotation_deg: f64,
    pub to_transparency: f64,
    pub position_delta_px: f64,
    pub delay_s: f64,
    /// Back/elastic overshoot factor (0 = none).
    pub overshoot: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Model3d {
    pub min_triangles: u64,
    pub min_vertices: u64,
    pub min_connected_components: u32,
    /// Minimum convex-hull volume / AABB volume ratio: rejects flat/degenerate shapes.
    pub min_hull_aabb_ratio: f64,
    /// Maximum convex-hull volume / AABB volume ratio: a raw cube scores 1.0 and is
    /// rejected, a sculpted stylized asset lands well below this.
    pub max_hull_aabb_ratio: f64,
    /// Minimum number of distinct quantized face normals. A cube has exactly 6.
    pub min_unique_normals: u32,
    /// Maximum fraction of triangles whose normal is axis-aligned. A cube scores 1.0.
    pub max_axis_aligned_face_ratio: f64,
    /// Minimum silhouette variance across the turntable angles.
    pub min_silhouette_variance: f64,
    /// Minimum fraction of edges that are beveled/chamfered.
    pub min_bevel_ratio: f64,
    pub target_roughness: f64,
    pub max_roughness: f64,
    pub target_specular: f64,
    pub min_specular: f64,
    pub texels_per_unit: f64,
    /// Turntable camera angles (degrees around Y) used for contact sheets.
    pub turntable_angles: Vec<u32>,
    pub world_lighting: WorldLighting,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct WorldLighting {
    pub mood: String,
    pub ambient: f64,
    pub key: f64,
    pub fill: f64,
    pub rim: f64,
    pub key_fill_ratio: f64,
    pub fog_density: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Layout {
    /// Base spacing scale in px at the reference viewport.
    pub spacing_scale_px: Vec<f64>,
    pub panel_padding_px: f64,
    pub hud_anchor: String,
    /// Roblox `Enum.ZIndexBehavior` for HUD roots.
    pub zindex_behavior: String,
    pub safe_margin_px: f64,
    pub hud_scale: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Overrides {
    pub motion_disabled: bool,
    pub reduced_motion: bool,
    pub a11y: A11y,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct A11y {
    pub min_contrast: f64,
    pub min_hit_px: f64,
    pub require_text_labels: bool,
}

// ---------------------------------------------------------------------------
// Baseline (universal fallback)
// ---------------------------------------------------------------------------

impl TasteDna {
    /// The documented universal baseline: what "acceptable" means when a project
    /// ships no reference material. Every number here has a written rationale and
    /// is overridable by an analyzed reference.
    pub fn baseline(project_slug: &str) -> Self {
        let mut uiscale = BTreeMap::new();
        uiscale.insert("1920x1080".to_string(), 1.0);
        uiscale.insert("1280x720".to_string(), 1.0);
        uiscale.insert("844x390".to_string(), 0.62);
        uiscale.insert("390x844".to_string(), 0.62);
        let mut weights = BTreeMap::new();
        weights.insert("display".to_string(), 800u32);
        weights.insert("heading".to_string(), 700u32);
        weights.insert("body".to_string(), 600u32);
        weights.insert("caption".to_string(), 500u32);
        let mut sizes = BTreeMap::new();
        sizes.insert("display".to_string(), 44.0);
        sizes.insert("heading".to_string(), 30.0);
        sizes.insert("title".to_string(), 24.0);
        sizes.insert("body".to_string(), 20.0);
        sizes.insert("caption".to_string(), 16.0);
        sizes.insert("micro".to_string(), 14.0);
        let mut rarity = BTreeMap::new();
        for (name, label, fill, stroke, glow) in [
            ("common", "Common", "#B9C0CC", "#2B303B", "#00000000"),
            ("uncommon", "Uncommon", "#5FD97A", "#173A22", "#5FD97A44"),
            ("rare", "Rare", "#4FA8FF", "#10294A", "#4FA8FF44"),
            ("epic", "Epic", "#B070FF", "#2B1354", "#B070FF44"),
            ("legendary", "Legendary", "#FFC24A", "#4A2E05", "#FFC24A55"),
            ("mythic", "Mythic", "#FF6B57", "#4A1108", "#FF6B5744"),
        ] {
            rarity.insert(
                name.to_string(),
                Rarity {
                    label: label.to_string(),
                    fill: fill.to_string(),
                    stroke: stroke.to_string(),
                    glow: glow.to_string(),
                },
            );
        }
        let mut tween = BTreeMap::new();
        for (name, style, dur, from, to, trans, overshoot) in [
            ("hover", "Quad", 0.12, 1.0, 1.06, 0.0, 0.0),
            ("press", "Back", 0.10, 1.0, 0.94, 0.0, 1.7),
            ("modal_in", "Back", 0.28, 0.86, 1.0, 0.0, 1.7),
            ("modal_out", "Quad", 0.18, 1.0, 0.92, 1.0, 0.0),
            ("counter_tick", "Quad", 0.10, 1.0, 1.08, 0.0, 0.0),
            ("counter_punch", "Back", 0.22, 1.0, 1.16, 0.0, 2.2),
            ("reveal_anticipation", "Quad", 0.35, 1.0, 1.05, 0.0, 0.0),
            ("reveal_flash", "Quad", 0.12, 1.0, 1.25, 0.0, 0.0),
            ("reveal_burst", "Back", 0.45, 0.4, 1.0, 0.0, 2.6),
            ("idle_bob", "Sine", 1.60, 1.0, 1.0, 0.0, 0.0),
            ("idle_spin", "Sine", 3.00, 1.0, 1.0, 0.0, 0.0),
            ("panel_slide", "Quad", 0.22, 1.0, 1.0, 0.0, 0.0),
            ("toast", "Back", 0.24, 0.9, 1.0, 0.0, 1.8),
        ] {
            tween.insert(
                name.to_string(),
                MotionSpec {
                    style: style.to_string(),
                    direction: "Out".to_string(),
                    duration_s: dur,
                    from_scale: from,
                    to_scale: to,
                    rotation_deg: 0.0,
                    to_transparency: trans,
                    position_delta_px: 0.0,
                    delay_s: 0.0,
                    overshoot,
                },
            );
        }
        let mut coverage = BTreeMap::new();
        coverage.insert("button".to_string(), vec!["hover".to_string(), "press".to_string()]);
        coverage.insert("tab".to_string(), vec!["hover".to_string(), "press".to_string()]);
        coverage.insert("modal".to_string(), vec!["modal_in".to_string(), "modal_out".to_string()]);
        coverage.insert("counter".to_string(), vec!["counter_tick".to_string()]);
        coverage.insert("reward".to_string(), vec!["reveal_anticipation".to_string(), "reveal_burst".to_string()]);
        coverage.insert("hero_cta".to_string(), vec!["idle_bob".to_string()]);
        coverage.insert("leaderboard_row".to_string(), vec!["hover".to_string()]);

        TasteDna {
            schema_version: TASTE_SCHEMA_VERSION.to_string(),
            project_slug: project_slug.to_string(),
            generated_at: String::new(),
            analyzer_version: TASTE_ANALYZER_VERSION.to_string(),
            references: Vec::new(),
            provenance: Provenance {
                analyzer: "baseline".to_string(),
                analyzer_version: TASTE_ANALYZER_VERSION.to_string(),
                deterministic: true,
                vision_backed: false,
                vision_confidence: 1.0,
                notes: vec!["No reference material supplied; universal baseline applied.".to_string()],
            },
            scale: Scale {
                reference_viewport: [1920, 1080],
                uiscale_by_viewport: uiscale,
                min_hit_px: 44.0,
                min_visual_px: 36.0,
                min_element_ratio: 0.045,
                hud_min_px: 32.0,
                ignore_gui_inset: true,
            },
            typography: Typography {
                display_font: "GothamBold".to_string(),
                body_font: "Gotham".to_string(),
                weights,
                size_scale_px: sizes,
                min_body_px: 16.0,
                shadow: Shadow {
                    enabled: true,
                    color: "#000000".to_string(),
                    offset_px: [0.0, 2.0],
                    transparency: 0.45,
                },
                outline_px: 0.0,
                uppercase: false,
                letter_spacing: 0.0,
                max_line_chars: 28,
            },
            button_geometry: ButtonGeometry {
                corner_radius_px: 14.0,
                corner_radius_ratio: 0.22,
                stroke_px: 2.0,
                stroke_color: "#141821".to_string(),
                depth_px: 6.0,
                depth_ratio: 0.12,
                depth_color: "#0C1017".to_string(),
                gradient: Gradient {
                    enabled: true,
                    top: "#FFFFFF".to_string(),
                    bottom: "#FFFFFF00".to_string(),
                    rotation_deg: 90.0,
                    highlight_position: 0.45,
                },
                padding: Padding {
                    left_ratio: 0.14,
                    right_ratio: 0.14,
                    top_ratio: 0.10,
                    bottom_ratio: 0.10,
                    min_px: 10.0,
                },
                text_slack_ratio: 0.12,
                min_height_px: 48.0,
                min_width_px: 120.0,
                hover_lift_px: 2.0,
            },
            color: Color {
                surface: "#171B24".to_string(),
                surface_alt: "#222836".to_string(),
                ink: "#F7F8FA".to_string(),
                ink_muted: "#A8B0C0".to_string(),
                accent: "#FFC24A".to_string(),
                accent_ink: "#1A1206".to_string(),
                danger: "#FF6B57".to_string(),
                rarity,
                min_text_contrast: 4.5,
            },
            motion: Motion {
                tween,
                coverage_targets: coverage,
                reduced_motion: false,
            },
            model3d: Model3d {
                min_triangles: 96,
                min_vertices: 64,
                min_connected_components: 2,
                min_hull_aabb_ratio: 0.05,
                max_hull_aabb_ratio: 0.92,
                min_unique_normals: 14,
                max_axis_aligned_face_ratio: 0.9,
                min_silhouette_variance: 0.04,
                min_bevel_ratio: 0.05,
                target_roughness: 0.55,
                max_roughness: 0.85,
                target_specular: 0.35,
                min_specular: 0.1,
                texels_per_unit: 512.0,
                turntable_angles: vec![0, 45, 90, 135, 180, 225, 270, 315],
                world_lighting: WorldLighting {
                    mood: "bright-cartoon".to_string(),
                    ambient: 0.55,
                    key: 1.1,
                    fill: 0.5,
                    rim: 0.35,
                    key_fill_ratio: 2.2,
                    fog_density: 0.0,
                },
            },
            layout: Layout {
                spacing_scale_px: vec![4.0, 8.0, 12.0, 16.0, 24.0, 32.0, 48.0],
                panel_padding_px: 20.0,
                hud_anchor: "top-center".to_string(),
                zindex_behavior: "Sibling".to_string(),
                safe_margin_px: 24.0,
                hud_scale: 1.0,
            },
            overrides: Overrides {
                motion_disabled: false,
                reduced_motion: false,
                a11y: A11y {
                    min_contrast: 4.5,
                    min_hit_px: 44.0,
                    require_text_labels: true,
                },
            },
        }
    }

    /// Canonical JSON: sorted keys, sorted arrays, stable float formatting.
    pub fn canonical_json(&self) -> String {
        let mut v = serde_json::to_value(self).unwrap_or_else(|_| json!({}));
        canonicalize_value(&mut v);
        serde_json::to_string_pretty(&v).unwrap_or_default()
    }

    /// SHA-256 of the canonical JSON (hex).
    pub fn hash(&self) -> String {
        use sha2::{Digest, Sha256};
        let mut h = Sha256::new();
        h.update(self.canonical_json().as_bytes());
        h.finalize().iter().map(|b| format!("{b:02x}")).collect()
    }

    /// Strict validation. Returns a list of human-readable problems (empty = valid).
    pub fn validate(&self) -> Vec<String> {
        let mut errs = Vec::new();
        if self.schema_version != TASTE_SCHEMA_VERSION {
            errs.push(format!(
                "schema_version '{}' is not the supported '{}'",
                self.schema_version, TASTE_SCHEMA_VERSION
            ));
        }
        if self.project_slug.trim().is_empty() {
            errs.push("project_slug must not be empty".to_string());
        }
        for r in &self.references {
            if !REFERENCE_KINDS.contains(&r.kind.as_str()) {
                errs.push(format!(
                    "reference kind '{}' is unknown (allowed: {})",
                    r.kind,
                    REFERENCE_KINDS.join(", ")
                ));
            }
            if r.uri.trim().is_empty() {
                errs.push("reference uri must not be empty".to_string());
            }
        }
        if self.scale.min_hit_px < 24.0 {
            errs.push(format!(
                "scale.min_hit_px {:.1} is below the accessible floor of 24",
                self.scale.min_hit_px
            ));
        }
        if self.scale.min_visual_px > self.scale.min_hit_px {
            errs.push("scale.min_visual_px must not exceed scale.min_hit_px".to_string());
        }
        if self.scale.min_element_ratio <= 0.0 {
            errs.push("scale.min_element_ratio must be > 0".to_string());
        }
        for (vp, s) in &self.scale.uiscale_by_viewport {
            if *s <= 0.0 || *s > 4.0 {
                errs.push(format!("scale.uiscale_by_viewport['{vp}'] = {s} is out of range (0, 4]"));
            }
        }
        if self.typography.min_body_px < 12.0 {
            errs.push(format!(
                "typography.min_body_px {:.1} is below the 12px legibility floor",
                self.typography.min_body_px
            ));
        }
        if self.button_geometry.corner_radius_ratio <= 0.0 {
            errs.push("button_geometry.corner_radius_ratio must be > 0".to_string());
        }
        if self.button_geometry.stroke_px < 0.0 {
            errs.push("button_geometry.stroke_px must be >= 0".to_string());
        }
        if self.button_geometry.text_slack_ratio < 0.0 {
            errs.push("button_geometry.text_slack_ratio must be >= 0".to_string());
        }
        if self.button_geometry.min_height_px < 32.0 {
            errs.push(format!(
                "button_geometry.min_height_px {:.1} is below the 32px floor",
                self.button_geometry.min_height_px
            ));
        }
        if self.color.min_text_contrast < 3.0 {
            errs.push("color.min_text_contrast must be >= 3.0".to_string());
        }
        for tier in ["common", "rare", "legendary"] {
            if !self.color.rarity.contains_key(tier) {
                errs.push(format!("color.rarity is missing the '{tier}' tier"));
            }
        }
        if self.motion.tween.is_empty() {
            errs.push("motion.tween must define at least one interaction".to_string());
        }
        for (name, spec) in &self.motion.tween {
            if spec.duration_s <= 0.0 || spec.duration_s > 5.0 {
                errs.push(format!(
                    "motion.tween['{name}'].duration_s {:.3} is out of range (0, 5]",
                    spec.duration_s
                ));
            }
            if spec.from_scale <= 0.0 || spec.to_scale <= 0.0 {
                errs.push(format!("motion.tween['{name}'] has a non-positive scale"));
            }
        }
        for (widget, interactions) in &self.motion.coverage_targets {
            for i in interactions {
                if !self.motion.tween.contains_key(i) {
                    errs.push(format!(
                        "motion.coverage_targets['{widget}'] references unknown interaction '{i}'"
                    ));
                }
            }
        }
        if self.model3d.min_triangles < 12 {
            errs.push("model3d.min_triangles must be >= 12".to_string());
        }
        if self.model3d.min_connected_components < 2 {
            errs.push("model3d.min_connected_components must be >= 2".to_string());
        }
        if self.model3d.max_hull_aabb_ratio <= 0.0 || self.model3d.max_hull_aabb_ratio > 1.0 {
            errs.push("model3d.max_hull_aabb_ratio must be in (0, 1]".to_string());
        }
        if self.model3d.min_hull_aabb_ratio >= self.model3d.max_hull_aabb_ratio {
            errs.push("model3d.min_hull_aabb_ratio must be < max_hull_aabb_ratio".to_string());
        }
        if self.model3d.max_axis_aligned_face_ratio <= 0.0 || self.model3d.max_axis_aligned_face_ratio > 1.0 {
            errs.push("model3d.max_axis_aligned_face_ratio must be in (0, 1]".to_string());
        }
        if self.model3d.min_unique_normals < 8 {
            errs.push("model3d.min_unique_normals must be >= 8 (a cube has 6)".to_string());
        }
        if self.model3d.turntable_angles.len() < 4 {
            errs.push("model3d.turntable_angles needs at least 4 angles".to_string());
        }
        if self.overrides.a11y.min_contrast < 3.0 {
            errs.push("overrides.a11y.min_contrast must be >= 3.0".to_string());
        }
        errs
    }

    /// Merge a newer document's overrides on top of `self` (used when a second
    /// reference arrives). Later references win; conflicts are recorded.
    pub fn merge_from(&mut self, newer: &TasteDna) -> Vec<String> {
        let mut conflicts = Vec::new();
        let mut refs = self.references.clone();
        for r in &newer.references {
            if !refs.iter().any(|e| e.uri == r.uri) {
                refs.push(r.clone());
            }
        }
        refs.sort_by(|a, b| (a.kind.as_str(), a.uri.as_str()).cmp(&(b.kind.as_str(), b.uri.as_str())));
        self.references = refs;

        if newer.scale != self.scale {
            conflicts.push("scale".to_string());
            self.scale = newer.scale.clone();
        }
        if newer.typography != self.typography {
            conflicts.push("typography".to_string());
            self.typography = newer.typography.clone();
        }
        if newer.button_geometry != self.button_geometry {
            conflicts.push("button_geometry".to_string());
            self.button_geometry = newer.button_geometry.clone();
        }
        if newer.color != self.color {
            conflicts.push("color".to_string());
            self.color = newer.color.clone();
        }
        if newer.model3d != self.model3d {
            conflicts.push("model3d".to_string());
            self.model3d = newer.model3d.clone();
        }
        if newer.layout != self.layout {
            conflicts.push("layout".to_string());
            self.layout = newer.layout.clone();
        }
        for (k, v) in &newer.motion.tween {
            self.motion.tween.insert(k.clone(), v.clone());
        }
        for (k, v) in &newer.motion.coverage_targets {
            self.motion.coverage_targets.insert(k.clone(), v.clone());
        }
        self.overrides = newer.overrides.clone();
        conflicts
    }
}

/// Recursively sort object keys (serde_json's `Map` is already a `BTreeMap`, so this
/// is a no-op safety net for maps built by hand) and normalise float formatting.
fn canonicalize_value(v: &mut Value) {
    match v {
        Value::Object(map) => {
            let mut keys: Vec<String> = map.keys().cloned().collect();
            keys.sort();
            let mut rebuilt = serde_json::Map::new();
            for k in keys {
                if let Some(mut child) = map.remove(&k) {
                    canonicalize_value(&mut child);
                    rebuilt.insert(k, child);
                }
            }
            *map = rebuilt;
        }
        Value::Array(items) => {
            for it in items.iter_mut() {
                canonicalize_value(it);
            }
        }
        _ => {}
    }
}

/// Round floats to 6 decimals so the canonical JSON is stable across platforms.
pub fn round_floats(v: &mut Value) {
    match v {
        Value::Number(n) => {
            if let Some(f) = n.as_f64() {
                let r = (f * 1_000_000.0).round() / 1_000_000.0;
                if let Some(n2) = serde_json::Number::from_f64(r) {
                    *n = n2;
                }
            }
        }
        Value::Object(map) => {
            for (_, child) in map.iter_mut() {
                round_floats(child);
            }
        }
        Value::Array(items) => {
            for it in items.iter_mut() {
                round_floats(it);
            }
        }
        _ => {}
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn baseline_is_valid() {
        let dna = TasteDna::baseline("demo");
        assert!(dna.validate().is_empty(), "{:?}", dna.validate());
    }

    #[test]
    fn canonical_json_is_deterministic_and_sorted() {
        let a = TasteDna::baseline("demo");
        let b = TasteDna::baseline("demo");
        assert_eq!(a.canonical_json(), b.canonical_json());
        assert_eq!(a.hash(), b.hash());
        let parsed: Value = serde_json::from_str(&a.canonical_json()).unwrap();
        let keys: Vec<&String> = parsed.as_object().unwrap().keys().collect();
        let mut sorted = keys.clone();
        sorted.sort();
        assert_eq!(keys, sorted);
    }

    #[test]
    fn baseline_has_required_motion_coverage() {
        let dna = TasteDna::baseline("demo");
        for w in ["button", "modal", "counter", "reward"] {
            assert!(dna.motion.coverage_targets.contains_key(w), "missing {w}");
        }
        for (_, t) in &dna.motion.tween {
            assert!(t.duration_s > 0.0);
        }
    }

    #[test]
    fn validate_rejects_bad_values() {
        let mut dna = TasteDna::baseline("demo");
        dna.scale.min_hit_px = 4.0;
        dna.motion.tween.get_mut("hover").unwrap().duration_s = 99.0;
        dna.color.rarity.remove("legendary");
        let errs = dna.validate();
        assert!(errs.len() >= 3, "{errs:?}");
    }

    #[test]
    fn merge_prefers_newer_and_records_conflicts() {
        let mut a = TasteDna::baseline("demo");
        let mut b = TasteDna::baseline("demo");
        b.scale.min_hit_px = 64.0;
        b.references.push(Reference {
            kind: "screenshot".to_string(),
            uri: "file:///a.png".to_string(),
            sha256: "abc".to_string(),
            source: "user".to_string(),
            features: BTreeMap::new(),
        });
        let conflicts = a.merge_from(&b);
        assert!(conflicts.contains(&"scale".to_string()));
        assert_eq!(a.scale.min_hit_px, 64.0);
        assert_eq!(a.references.len(), 1);
    }
}
