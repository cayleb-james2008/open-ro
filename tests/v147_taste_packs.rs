//! OpenRO v1.47 — evidence tests for the offline taste-pack registry.
//! (a) default selection is arcade-punch on all five selectable axes,
//! (b) the embedded pack hash verifies,
//! (c) tampered content fails closed,
//! (d) per-axis mix-and-match resolves,
//! (e) cross-axis palette conflicts are detected,
//! (f) measured motion durations are exactly the canonical values,
//! (g) planted-bug negatives and route smoke checks.

use openro_rs::taste_packs::*;
use serde_json::{json, Value};

const EXPECTED_SHA256: &str = "2c9f1f42790bb66a3cfc2a78314325c9ecfb29cc0cd1a0b0d557f0809342bec9";

fn builtin() -> Pack {
    builtin_pack(DEFAULT_PACK_ID).expect("studio-default is embedded")
}

fn duration(doc: &Value, name: &str) -> f64 {
    doc["motion"]["tween"][name]["duration_s"].as_f64().unwrap_or(-1.0)
}

#[test]
fn default_is_arcade_punch_on_all_axes() {
    let selection = default_selection();
    for axis in SELECTABLE_AXES {
        assert_eq!(selection.get(axis), Some(DEFAULT_PACK_ID), "axis {axis}");
    }
    assert_eq!(selection, Selection::from_json(&json!({})).unwrap());
    let partial = Selection::from_json(&json!({"animation": "quiet-glide"})).unwrap();
    assert_eq!(partial.animation, "quiet-glide");
    assert_eq!(partial.ui, DEFAULT_PACK_ID);
    assert_eq!(selection.get("references"), None);
    assert!(resolve(&selection).is_ok());
}

#[test]
fn pack_hash_verifies() {
    let pack = builtin();
    assert_eq!(pack.name(), "Studio Default");
    assert_eq!(pack.id(), "studio-default");
    assert_eq!(pack.declared_sha256(), EXPECTED_SHA256);
    assert_eq!(pack.compute_sha256(), EXPECTED_SHA256);
    assert_eq!(pack.verify(), Ok(()));
    assert_eq!(builtin_pack_ids(), &["studio-default"]);
    assert_eq!(builtin_packs().len(), 1);
    let list = list_packs_json();
    assert_eq!(list["packs"][0]["verified"], json!(true));
    assert_eq!(list["packs"][0]["sha256"], json!(EXPECTED_SHA256));
}

#[test]
fn tampered_pack_fails_closed() {
    let original = builtin();
    let mut changed = original.json().clone();
    changed["axes"]["animation"]["motion"]["tween"]["hover"]["duration_s"] = json!(0.2);
    let tampered = Pack::parse(&changed.to_string()).unwrap();
    assert_ne!(tampered.compute_sha256(), original.compute_sha256());
    let err = tampered.verify().unwrap_err();
    assert!(err.contains("drift"), "{err}");
    let err = resolve_with(&default_selection(), &[tampered]).unwrap_err();
    assert!(err.to_string().contains("drift"), "{err}");

    let mut missing_hash = original.json().clone();
    missing_hash.as_object_mut().unwrap().remove("sha256");
    let missing_hash = Pack::parse(&missing_hash.to_string()).unwrap();
    assert!(missing_hash.verify().is_err());
    assert!(resolve_with(&default_selection(), &[missing_hash]).is_err());

    assert!(resolve_with(&default_selection(), &[]).is_err());
}

#[test]
fn mix_and_match_resolves() {
    let arcade = builtin();
    let quiet = Pack::from_value(json!({
        "id": "quiet-glide",
        "name": "Quiet Glide",
        "version": "1.0.0",
        "axes": {
            "ui": {"button_geometry": {"stroke_px": 4.0}},
            "ux": {"layout": {"safe_margin_px": 20.0}},
            "animation": {"motion": {"tween": {"hover": {"duration_s": 0.3, "style": "Sine"}}}},
            "model3d": {"model3d": {"target_roughness": 0.55}},
            "map": {"map": {"palette_family": {"ground": "green"}}}
        }
    }));
    let mut selection = default_selection();
    selection.animation = "quiet-glide".to_string();
    let resolved = resolve_with(&selection, &[arcade, quiet.clone()]).unwrap();
    assert_eq!(resolved.selection.animation, "quiet-glide");
    assert_eq!(resolved.document["button_geometry"]["stroke_px"], json!(1.5));
    assert_eq!(resolved.document["color"]["accent"], json!("#58F703"));
    assert_eq!(resolved.document["packs"]["ui"], json!("studio-default"));
    assert_eq!(resolved.document["packs"]["animation"], json!("quiet-glide"));
    assert_eq!(duration(resolved.document(), "hover"), 0.3);
    assert_eq!(
        resolved.pack_sha256["animation"],
        quiet.compute_sha256()
    );
}

#[test]
fn conflicting_palettes_detected() {
    let a = Pack::from_value(json!({
        "id": "pack-a",
        "axes": {
            "ui": {"color": {"accent": "#58F703"}},
            "ux": {}, "animation": {}, "model3d": {}, "map": {}
        }
    }));
    let b = Pack::from_value(json!({
        "id": "pack-b",
        "axes": {
            "ui": {"color": {"accent": "#58F703"}},
            "ux": {}, "animation": {}, "model3d": {},
            "map": {"map": {"palette_family": {"accent": "#FF0000"}}}
        }
    }));
    let selection = Selection {
        ui: "pack-a".to_string(),
        ux: "pack-a".to_string(),
        animation: "pack-a".to_string(),
        model3d: "pack-a".to_string(),
        map: "pack-b".to_string(),
    };
    let err = resolve_with(&selection, &[a, b]).unwrap_err();
    assert_eq!(err.conflicts.len(), 1, "{err}");
    let conflict = &err.conflicts[0];
    assert_eq!(conflict.key, "accent");
    assert_eq!(conflict.axis_a, "ui");
    assert_eq!(conflict.axis_b, "map");
    assert_eq!(conflict.value_a, "#58F703");
    assert_eq!(conflict.value_b, "#FF0000");
    assert!(err.to_string().contains("cross-axis palette conflict"));

    let same = Pack::from_value(json!({
        "id": "pack-c",
        "axes": {
            "ui": {"color": {"accent": "#58F703"}},
            "ux": {}, "animation": {}, "model3d": {},
            "map": {"map": {"palette_family": {"accent": "#58F703"}}}
        }
    }));
    let matching_selection = Selection {
        ui: DEFAULT_PACK_ID.to_string(),
        ux: DEFAULT_PACK_ID.to_string(),
        animation: DEFAULT_PACK_ID.to_string(),
        model3d: DEFAULT_PACK_ID.to_string(),
        map: "pack-c".to_string(),
    };
    assert!(resolve_with(&matching_selection, &[builtin(), same]).is_ok());
}

#[test]
fn measured_motion_durations_are_exact() {
    let resolved = resolve(&default_selection()).unwrap();
    let doc = resolved.document();
    assert_eq!(duration(doc, "hover"), 0.12);
    assert_eq!(duration(doc, "press"), 0.10);
    assert_eq!(duration(doc, "modal_in"), 0.22);
    assert_eq!(duration(doc, "reveal_burst"), 0.55);
    assert_eq!(duration(doc, "idle_bob"), 1.6);
    assert_eq!(doc["motion"]["tween"]["hover"]["style"], json!("Quad"));
    assert_eq!(doc["motion"]["tween"]["press"]["style"], json!("Back"));
    assert_eq!(doc["motion"]["tween"]["press"]["overshoot"], json!(1.7));
    assert_eq!(doc["motion"]["tween"]["modal_in"]["overshoot"], json!(1.7));
    assert_eq!(doc["motion"]["tween"]["reveal_burst"]["overshoot"], json!(2.6));
    assert_eq!(doc["motion"]["tween"]["idle_bob"]["style"], json!("Sine"));
    assert_eq!(doc["motion"]["coverage_targets"]["reward"][2], json!("reveal_burst"));
}

#[test]
fn planted_bug_negatives_and_canonical_sections() {
    let resolved = resolve(&default_selection()).unwrap();
    let doc = resolved.document();
    assert_ne!(doc["button_geometry"]["stroke_px"], json!(3.0));
    assert_ne!(doc["button_geometry"]["depth_px"], json!(6.0));
    assert_ne!(doc["button_geometry"]["corner_radius_ratio"], json!(0.22));
    assert_ne!(doc["color"]["accent"], json!("#FACC15"));
    assert_ne!(doc["typography"]["outline_px"], json!(0.0));
    assert_ne!(doc["scale"]["min_hit_px"], json!(40.0));
    assert_ne!(duration(doc, "hover"), 0.2);
    assert_ne!(duration(doc, "press"), 0.28);
    assert_ne!(duration(doc, "modal_in"), 0.28);
    assert_ne!(duration(doc, "reveal_burst"), 0.45);

    assert_eq!(doc["button_geometry"]["stroke_px"], json!(1.5));
    assert_eq!(doc["button_geometry"]["depth_px"], json!(8.0));
    assert_eq!(doc["button_geometry"]["corner_radius_ratio"], json!(0.3));
    assert_eq!(doc["typography"]["outline_px"], json!(1.5));
    assert_eq!(doc["typography"]["body_font"], json!("SourceSans"));
    assert_eq!(doc["typography"]["display_font"], json!("GothamBold"));
    assert_eq!(doc["color"]["accent"], json!("#58F703"));
    assert_eq!(doc["layout"]["safe_margin_px"], json!(20.0));
    assert_eq!(doc["layout"]["zindex_behavior"], json!("Sibling"));
    assert_eq!(doc["scale"]["min_hit_px"], json!(44.0));
    assert_eq!(doc["model3d"]["target_roughness"], json!(0.55));
    assert_eq!(doc["model3d"]["world_lighting"]["mood"], json!("bright-cartoon"));
    assert_eq!(doc["model3d"]["turntable_angles"].as_array().unwrap().len(), 8);
    assert_eq!(doc["references"].as_array().unwrap().len(), 29);
    assert_eq!(doc["conformance"]["thresholds"]["stroke_px"], json!(1.5));
    assert_eq!(doc["conformance"]["reference_count"], json!(29));
}

#[test]
fn route_matchers_are_pure_and_offline() {
    let (status, body) = route("GET", "/api/taste/packs", b"", true).unwrap();
    assert_eq!(status, "200 OK");
    assert_eq!(body["packs"][0]["id"], json!("studio-default"));

    let (status, body) = route(
        "POST",
        "/api/projects/demo/taste/packs/resolve",
        br#"{"ui":"studio-default"}"#,
        true,
    )
    .unwrap();
    assert_eq!(status, "200 OK");
    assert_eq!(body["resolved"]["button_geometry"]["stroke_px"], json!(1.5));

    assert_eq!(route("GET", "/api/taste/packs", b"", false).unwrap().0, "403 Forbidden");
    assert!(route("GET", "/api/unknown", b"", true).is_none());
    assert_eq!(
        route("GET", "/api/projects/demo/taste/packs/resolve", b"", true)
            .unwrap()
            .0,
        "405 Method Not Allowed"
    );
    assert!(route("GET", "/api/taste/packs/resolve", b"", true).is_none());
}
