//! JSON Schema for `taste.dna.json`.
//!
//! The schema is published so external tools (agents, editors, CI) can validate a
//! document without the Rust crate. `validate_json` implements the subset the
//! engine enforces, so a document that passes `TasteDna::validate` also passes this
//! check and vice-versa for the structural parts.

use serde_json::{json, Value};

/// Top-level keys every taste document must contain.
pub const REQUIRED_KEYS: [&str; 13] = [
    "schema_version",
    "project_slug",
    "generated_at",
    "analyzer_version",
    "references",
    "provenance",
    "scale",
    "typography",
    "button_geometry",
    "color",
    "motion",
    "model3d",
    "layout",
];

/// The JSON Schema document for `taste.dna.json`.
pub fn json_schema() -> Value {
    json!({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://openro.dev/schemas/taste.dna.json",
        "title": "OpenRO Taste DNA",
        "description": "Game-agnostic visual, motion and 3D quality specification for a Roblox experience.",
        "type": "object",
        "required": REQUIRED_KEYS,
        "additionalProperties": false,
        "properties": {
            "schema_version": { "type": "string", "const": crate::taste::dna::TASTE_SCHEMA_VERSION },
            "project_slug": { "type": "string", "minLength": 1 },
            "generated_at": { "type": "string" },
            "analyzer_version": { "type": "string" },
            "references": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["kind", "uri", "source"],
                    "properties": {
                        "kind": { "type": "string", "enum": crate::taste::dna::REFERENCE_KINDS },
                        "uri": { "type": "string", "minLength": 1 },
                        "sha256": { "type": "string" },
                        "source": { "type": "string", "enum": ["user", "baseline"] },
                        "features": { "type": "object" }
                    }
                }
            },
            "provenance": {
                "type": "object",
                "required": ["analyzer", "deterministic", "vision_backed"],
                "properties": {
                    "analyzer": { "type": "string" },
                    "analyzer_version": { "type": "string" },
                    "deterministic": { "type": "boolean" },
                    "vision_backed": { "type": "boolean" },
                    "vision_confidence": { "type": "number", "minimum": 0, "maximum": 1 },
                    "notes": { "type": "array", "items": { "type": "string" } }
                }
            },
            "scale": {
                "type": "object",
                "required": ["reference_viewport", "uiscale_by_viewport", "min_hit_px", "min_visual_px"],
                "properties": {
                    "reference_viewport": {
                        "type": "array", "items": { "type": "integer", "minimum": 1 }, "minItems": 2, "maxItems": 2
                    },
                    "uiscale_by_viewport": {
                        "type": "object",
                        "additionalProperties": { "type": "number", "exclusiveMinimum": 0, "maximum": 4 }
                    },
                    "min_hit_px": { "type": "number", "minimum": 24 },
                    "min_visual_px": { "type": "number", "minimum": 8 },
                    "min_element_ratio": { "type": "number", "exclusiveMinimum": 0 },
                    "hud_min_px": { "type": "number", "minimum": 8 },
                    "ignore_gui_inset": { "type": "boolean" }
                }
            },
            "typography": {
                "type": "object",
                "required": ["display_font", "body_font", "size_scale_px", "min_body_px"],
                "properties": {
                    "display_font": { "type": "string" },
                    "body_font": { "type": "string" },
                    "weights": { "type": "object", "additionalProperties": { "type": "integer" } },
                    "size_scale_px": { "type": "object", "additionalProperties": { "type": "number" } },
                    "min_body_px": { "type": "number", "minimum": 12 },
                    "shadow": { "type": "object" },
                    "outline_px": { "type": "number", "minimum": 0 },
                    "uppercase": { "type": "boolean" },
                    "letter_spacing": { "type": "number" },
                    "max_line_chars": { "type": "integer", "minimum": 1 }
                }
            },
            "button_geometry": {
                "type": "object",
                "required": ["corner_radius_px", "corner_radius_ratio", "stroke_px", "padding", "text_slack_ratio", "min_height_px"],
                "properties": {
                    "corner_radius_px": { "type": "number", "minimum": 0 },
                    "corner_radius_ratio": { "type": "number", "exclusiveMinimum": 0 },
                    "stroke_px": { "type": "number", "minimum": 0 },
                    "stroke_color": { "type": "string" },
                    "depth_px": { "type": "number", "minimum": 0 },
                    "depth_ratio": { "type": "number", "minimum": 0 },
                    "depth_color": { "type": "string" },
                    "gradient": { "type": "object" },
                    "padding": {
                        "type": "object",
                        "required": ["left_ratio", "right_ratio", "top_ratio", "bottom_ratio"],
                        "properties": {
                            "left_ratio": { "type": "number", "minimum": 0 },
                            "right_ratio": { "type": "number", "minimum": 0 },
                            "top_ratio": { "type": "number", "minimum": 0 },
                            "bottom_ratio": { "type": "number", "minimum": 0 },
                            "min_px": { "type": "number", "minimum": 0 }
                        }
                    },
                    "text_slack_ratio": { "type": "number", "minimum": 0, "maximum": 1 },
                    "min_height_px": { "type": "number", "minimum": 32 },
                    "min_width_px": { "type": "number", "minimum": 0 },
                    "hover_lift_px": { "type": "number", "minimum": 0 }
                }
            },
            "color": {
                "type": "object",
                "required": ["surface", "ink", "accent", "rarity", "min_text_contrast"],
                "properties": {
                    "surface": { "type": "string" },
                    "surface_alt": { "type": "string" },
                    "ink": { "type": "string" },
                    "ink_muted": { "type": "string" },
                    "accent": { "type": "string" },
                    "accent_ink": { "type": "string" },
                    "danger": { "type": "string" },
                    "rarity": { "type": "object", "additionalProperties": { "type": "object" } },
                    "min_text_contrast": { "type": "number", "minimum": 3 }
                }
            },
            "motion": {
                "type": "object",
                "required": ["tween", "coverage_targets"],
                "properties": {
                    "tween": {
                        "type": "object",
                        "additionalProperties": {
                            "type": "object",
                            "required": ["style", "duration_s"],
                            "properties": {
                                "style": { "type": "string" },
                                "direction": { "type": "string" },
                                "duration_s": { "type": "number", "exclusiveMinimum": 0, "maximum": 5 },
                                "from_scale": { "type": "number", "exclusiveMinimum": 0 },
                                "to_scale": { "type": "number", "exclusiveMinimum": 0 },
                                "rotation_deg": { "type": "number" },
                                "to_transparency": { "type": "number", "minimum": 0, "maximum": 1 },
                                "position_delta_px": { "type": "number" },
                                "delay_s": { "type": "number", "minimum": 0 },
                                "overshoot": { "type": "number", "minimum": 0 }
                            }
                        }
                    },
                    "coverage_targets": { "type": "object", "additionalProperties": { "type": "array", "items": { "type": "string" } } },
                    "reduced_motion": { "type": "boolean" }
                }
            },
            "model3d": {
                "type": "object",
                "required": ["min_triangles", "min_connected_components", "min_hull_aabb_ratio", "turntable_angles"],
                "properties": {
                    "min_triangles": { "type": "integer", "minimum": 12 },
                    "min_vertices": { "type": "integer", "minimum": 0 },
                    "min_connected_components": { "type": "integer", "minimum": 2 },
                    "min_hull_aabb_ratio": { "type": "number", "minimum": 0 },
                    "max_hull_aabb_ratio": { "type": "number", "exclusiveMinimum": 0, "maximum": 1 },
                    "min_unique_normals": { "type": "integer", "minimum": 8 },
                    "max_axis_aligned_face_ratio": { "type": "number", "exclusiveMinimum": 0, "maximum": 1 },
                    "min_silhouette_variance": { "type": "number", "minimum": 0 },
                    "min_bevel_ratio": { "type": "number", "minimum": 0 },
                    "target_roughness": { "type": "number", "minimum": 0, "maximum": 1 },
                    "max_roughness": { "type": "number", "minimum": 0, "maximum": 1 },
                    "target_specular": { "type": "number", "minimum": 0, "maximum": 1 },
                    "min_specular": { "type": "number", "minimum": 0, "maximum": 1 },
                    "texels_per_unit": { "type": "number", "exclusiveMinimum": 0 },
                    "turntable_angles": { "type": "array", "items": { "type": "integer" }, "minItems": 4 },
                    "world_lighting": { "type": "object" }
                }
            },
            "layout": {
                "type": "object",
                "required": ["spacing_scale_px", "panel_padding_px", "zindex_behavior"],
                "properties": {
                    "spacing_scale_px": { "type": "array", "items": { "type": "number", "minimum": 0 } },
                    "panel_padding_px": { "type": "number", "minimum": 0 },
                    "hud_anchor": { "type": "string" },
                    "zindex_behavior": { "type": "string" },
                    "safe_margin_px": { "type": "number", "minimum": 0 },
                    "hud_scale": { "type": "number", "exclusiveMinimum": 0 }
                }
            },
            "overrides": {
                "type": "object",
                "properties": {
                    "motion_disabled": { "type": "boolean" },
                    "reduced_motion": { "type": "boolean" },
                    "a11y": {
                        "type": "object",
                        "properties": {
                            "min_contrast": { "type": "number", "minimum": 3 },
                            "min_hit_px": { "type": "number", "minimum": 24 },
                            "require_text_labels": { "type": "boolean" }
                        }
                    }
                }
            }
        }
    })
}

/// Structural validation of a raw taste document (no serde round-trip).
pub fn validate_json(v: &Value) -> Vec<String> {
    let mut errs = Vec::new();
    let Some(obj) = v.as_object() else {
        return vec!["taste document must be a JSON object".to_string()];
    };
    for k in REQUIRED_KEYS {
        if !obj.contains_key(k) {
            errs.push(format!("missing required key '{k}'"));
        }
    }
    for (k, expected) in [
        ("schema_version", "string"),
        ("project_slug", "string"),
        ("references", "array"),
        ("scale", "object"),
        ("typography", "object"),
        ("button_geometry", "object"),
        ("color", "object"),
        ("motion", "object"),
        ("model3d", "object"),
        ("layout", "object"),
    ] {
        if let Some(val) = obj.get(k) {
            let ok = match expected {
                "string" => val.is_string(),
                "array" => val.is_array(),
                "object" => val.is_object(),
                _ => true,
            };
            if !ok {
                errs.push(format!("key '{k}' must be a {expected}"));
            }
        }
    }
    if let Some(v) = obj.get("schema_version").and_then(Value::as_str) {
        if v != crate::taste::dna::TASTE_SCHEMA_VERSION {
            errs.push(format!(
                "schema_version '{v}' is not the supported '{}'",
                crate::taste::dna::TASTE_SCHEMA_VERSION
            ));
        }
    }
    errs
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::taste::dna::TasteDna;

    #[test]
    fn baseline_document_satisfies_the_schema() {
        let dna = TasteDna::baseline("demo");
        let v = serde_json::to_value(&dna).unwrap();
        assert!(validate_json(&v).is_empty(), "{:?}", validate_json(&v));
    }

    #[test]
    fn schema_requires_core_sections() {
        let errs = validate_json(&json!({}));
        assert!(errs.len() >= REQUIRED_KEYS.len());
    }
}
