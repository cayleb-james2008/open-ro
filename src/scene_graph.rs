//! OpenRO v2.0.1 ("Studio Pipeline") — Structured 3D Scene Graph Planner & Auditor.
//!
//! Manages `scene/scene_graph.json` (`scene_graph_plan` & `scene_graph_audit`):
//! - Enforces valid canonical Studio `realm_preset`
//! - Enforces `tripo_*` / `polyhaven` / `blender_session` provenance on `hero_focal_landmark`
//!   (`hunyuan3d` stays accepted only so already-saved scene graphs keep passing)
//! - Enforces clear `>= 35`-stud unobstructed spawn sightline from `spawn_origin` to `hero_focal_landmark`
//! - Enforces zero pairwise AABB overlaps across scene nodes
//! - Enforces `pbr_required: true` on focal & architectural structures.

use crate::opencloud::safe_rel;
use crate::terrain::{canonical_terrain_biome, TERRAIN_BIOMES};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::path::Path;

pub const SCENE_GRAPH_REL: &str = "scene/scene_graph.json";
pub const MIN_HERO_SIGHTLINE_STUDS: f64 = 35.0;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SceneNode {
    pub id: String,
    pub kind: String,
    pub provenance: String,
    pub position: [f64; 3],
    pub size: [f64; 3],
    #[serde(default = "default_true")]
    pub pbr_required: bool,
    #[serde(default = "default_zone")]
    pub zone_id: String,
}

fn default_true() -> bool {
    true
}

fn default_zone() -> String {
    "sanctuary_hub".to_string()
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SceneGraphDoc {
    pub schema: String,
    pub realm_preset: String,
    pub spawn_origin: [f64; 3],
    pub spawn_look_dir: [f64; 3],
    pub hero_focal_landmark: String,
    pub nodes: Vec<SceneNode>,
}

fn is_valid_realm_preset(s: &str) -> bool {
    let canon = canonical_terrain_biome(s);
    TERRAIN_BIOMES.contains(&canon.as_str())
}

fn is_hero_provenance(prov: &str) -> bool {
    matches!(
        prov.trim().to_ascii_lowercase().as_str(),
        "tripo_studio" | "tripo_api" | "polyhaven" | "blender_session" | "hunyuan3d"
    )
}

fn is_allowed_provenance(prov: &str) -> bool {
    matches!(
        prov.trim().to_ascii_lowercase().as_str(),
        "tripo_studio" | "tripo_api" | "polyhaven" | "blender_session" | "hunyuan3d" | "world_kit" | "olympus_kit"
    )
}

fn vec3_sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

fn vec3_len(v: [f64; 3]) -> f64 {
    (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]).sqrt()
}

/// Segment intersection test against an axis-aligned box `[pos - size/2, pos + size/2]`.
fn segment_intersects_aabb(start: [f64; 3], end: [f64; 3], node: &SceneNode) -> bool {
    let dir = vec3_sub(end, start);
    let mut tmin = 0.0f64;
    let mut tmax = 1.0f64;
    for axis in 0..3 {
        let half = (node.size[axis].abs() * 0.5 - 0.1).max(0.05);
        let bmin = node.position[axis] - half;
        let bmax = node.position[axis] + half;
        if dir[axis].abs() < 1e-7 {
            if start[axis] < bmin || start[axis] > bmax {
                return false;
            }
        } else {
            let inv = 1.0 / dir[axis];
            let mut t1 = (bmin - start[axis]) * inv;
            let mut t2 = (bmax - start[axis]) * inv;
            if t1 > t2 {
                std::mem::swap(&mut t1, &mut t2);
            }
            tmin = tmin.max(t1);
            tmax = tmax.min(t2);
            if tmin > tmax {
                return false;
            }
        }
    }
    true
}

fn aabb_overlap(a: &SceneNode, b: &SceneNode) -> Option<[f64; 3]> {
    let mut ov = [0.0f64; 3];
    for i in 0..3 {
        let dist = (a.position[i] - b.position[i]).abs();
        let sum_half = (a.size[i].abs() + b.size[i].abs()) * 0.5;
        let pen = sum_half - dist;
        if pen <= 0.2 {
            return None;
        }
        ov[i] = pen;
    }
    Some(ov)
}

/// Default clean-room structured scene graph for any Studio realm preset.
pub fn default_scene_graph(realm_preset: &str) -> SceneGraphDoc {
    let normalized = canonical_terrain_biome(realm_preset);
    let preset = if TERRAIN_BIOMES.contains(&normalized.as_str()) {
        normalized
    } else {
        "sanctuary".to_string()
    };
    SceneGraphDoc {
        schema: "openro.scene_graph.v1".to_string(),
        realm_preset: preset,
        spawn_origin: [0.0, 4.0, 28.0],
        spawn_look_dir: [0.0, 0.0, -1.0],
        hero_focal_landmark: "hero_sanctum_monument".to_string(),
        nodes: vec![
            SceneNode {
                id: "hero_sanctum_monument".to_string(),
                kind: "hero_landmark".to_string(),
                provenance: "tripo_studio".to_string(),
                position: [0.0, 14.0, -34.0],
                size: [20.0, 28.0, 20.0],
                pbr_required: true,
                zone_id: "sanctuary_hub".to_string(),
            },
            SceneNode {
                id: "west_artisan_hall".to_string(),
                kind: "architecture".to_string(),
                provenance: "world_kit".to_string(),
                position: [-34.0, 7.5, -8.0],
                size: [14.0, 15.0, 12.0],
                pbr_required: true,
                zone_id: "sanctuary_hub".to_string(),
            },
            SceneNode {
                id: "east_summon_shrine".to_string(),
                kind: "architecture".to_string(),
                provenance: "blender_session".to_string(),
                position: [34.0, 7.5, -8.0],
                size: [14.0, 15.0, 12.0],
                pbr_required: true,
                zone_id: "sanctuary_hub".to_string(),
            },
            SceneNode {
                id: "north_portal_arch".to_string(),
                kind: "portal".to_string(),
                provenance: "polyhaven".to_string(),
                position: [-26.0, 6.0, -44.0],
                size: [12.0, 12.0, 6.0],
                pbr_required: true,
                zone_id: "sanctuary_hub".to_string(),
            },
            SceneNode {
                id: "west_grove_foliage".to_string(),
                kind: "foliage".to_string(),
                provenance: "world_kit".to_string(),
                position: [-38.0, 5.0, 18.0],
                size: [10.0, 10.0, 10.0],
                pbr_required: true,
                zone_id: "sanctuary_hub".to_string(),
            },
            SceneNode {
                id: "east_grove_foliage".to_string(),
                kind: "foliage".to_string(),
                provenance: "world_kit".to_string(),
                position: [38.0, 5.0, 18.0],
                size: [10.0, 10.0, 10.0],
                pbr_required: true,
                zone_id: "sanctuary_hub".to_string(),
            },
        ],
    }
}

/// Fail-closed structural & aesthetic audit on a `SceneGraphDoc`.
pub fn audit_scene_graph_doc(doc: &SceneGraphDoc) -> Value {
    let mut fail_codes: Vec<&'static str> = Vec::new();
    let mut findings: Vec<Value> = Vec::new();

        if !is_valid_realm_preset(&doc.realm_preset) {
            fail_codes.push("SCENE.INVALID_REALM_PRESET");
            findings.push(json!({
                "code": "SCENE.INVALID_REALM_PRESET",
                "message": format!("realm_preset '{}' is not a valid Studio biome preset", doc.realm_preset),
            }));
        }

    if doc.nodes.is_empty() {
        fail_codes.push("SCENE.EMPTY");
        findings.push(json!({
            "code": "SCENE.EMPTY",
            "message": "scene graph has 0 nodes",
        }));
    }

    let hero = doc.nodes.iter().find(|n| n.id == doc.hero_focal_landmark);
    let mut sightline_dist = 0.0f64;
    match hero {
        None => {
            fail_codes.push("SCENE.MISSING_HERO_LANDMARK");
            findings.push(json!({
                "code": "SCENE.MISSING_HERO_LANDMARK",
                "message": format!("hero_focal_landmark '{}' not found in nodes[]", doc.hero_focal_landmark),
            }));
        }
        Some(h) => {
            if !is_hero_provenance(&h.provenance) {
                fail_codes.push("SCENE.HERO_PROVENANCE");
                findings.push(json!({
                    "code": "SCENE.HERO_PROVENANCE",
                    "node": h.id,
                    "provenance": h.provenance,
                    "message": "hero_focal_landmark requires tripo_studio, tripo_api, polyhaven, or blender_session provenance",
                }));
            }
            let eye = [doc.spawn_origin[0], doc.spawn_origin[1] + 4.0, doc.spawn_origin[2]];
            let target = [h.position[0], h.position[1].max(eye[1]), h.position[2]];
            sightline_dist = vec3_len(vec3_sub(target, eye));
            if sightline_dist < MIN_HERO_SIGHTLINE_STUDS {
                fail_codes.push("SCENE.SPAWN_SIGHTLINE_BLOCKED");
                findings.push(json!({
                    "code": "SCENE.SPAWN_SIGHTLINE_BLOCKED",
                    "distance": sightline_dist,
                    "message": format!("hero_focal_landmark is only {sightline_dist:.1} studs from spawn (< {MIN_HERO_SIGHTLINE_STUDS:.0})"),
                }));
            }
            for other in &doc.nodes {
                if other.id == h.id {
                    continue;
                }
                if segment_intersects_aabb(eye, target, other) {
                    if !fail_codes.contains(&"SCENE.SPAWN_SIGHTLINE_BLOCKED") {
                        fail_codes.push("SCENE.SPAWN_SIGHTLINE_BLOCKED");
                    }
                    findings.push(json!({
                        "code": "SCENE.SPAWN_SIGHTLINE_BLOCKED",
                        "blocker": other.id,
                        "message": format!("node '{}' blocks spawn sightline to hero_focal_landmark '{}'", other.id, h.id),
                    }));
                }
            }
        }
    }

    for n in &doc.nodes {
        if !is_allowed_provenance(&n.provenance) {
            if !fail_codes.contains(&"SCENE.INVALID_PROVENANCE") {
                fail_codes.push("SCENE.INVALID_PROVENANCE");
            }
            findings.push(json!({
                "code": "SCENE.INVALID_PROVENANCE",
                "node": n.id,
                "provenance": n.provenance,
            }));
        }
        if matches!(n.kind.as_str(), "hero_landmark" | "architecture" | "portal") && !n.pbr_required {
            if !fail_codes.contains(&"SCENE.PBR_REQUIRED") {
                fail_codes.push("SCENE.PBR_REQUIRED");
            }
            findings.push(json!({
                "code": "SCENE.PBR_REQUIRED",
                "node": n.id,
                "message": "architectural/hero node must require PBR SurfaceAppearance/textures",
            }));
        }
    }

    for i in 0..doc.nodes.len() {
        for j in (i + 1)..doc.nodes.len() {
            if let Some(ov) = aabb_overlap(&doc.nodes[i], &doc.nodes[j]) {
                if !fail_codes.contains(&"SCENE.AABB_OVERLAP") {
                    fail_codes.push("SCENE.AABB_OVERLAP");
                }
                findings.push(json!({
                    "code": "SCENE.AABB_OVERLAP",
                    "a": doc.nodes[i].id,
                    "b": doc.nodes[j].id,
                    "overlap": ov,
                }));
            }
        }
    }

    let passed = fail_codes.is_empty();
    json!({
        "ok": true,
        "passed": passed,
        "status": if passed { "PASS" } else { "FAIL" },
        "realm_preset": doc.realm_preset,
        "hero_focal_landmark": doc.hero_focal_landmark,
        "sightline_distance": (sightline_dist * 10.0).round() / 10.0,
        "node_count": doc.nodes.len(),
        "fail_codes": fail_codes,
        "findings": findings,
    })
}

/// Create or update `scene/scene_graph.json` and audit it immediately.
pub fn scene_graph_plan(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let preset_raw = args
        .get("realm_preset")
        .or_else(|| args.get("realm"))
        .or_else(|| args.get("preset"))
        .or_else(|| args.get("theme"))
        .and_then(Value::as_str)
        .map(canonical_terrain_biome)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "sanctuary".to_string());
    if !TERRAIN_BIOMES.contains(&preset_raw.as_str()) {
        return Err(format!(
            "invalid realm_preset '{preset_raw}' (supported: {})",
            TERRAIN_BIOMES.join(", ")
        ));
    }

    let doc: SceneGraphDoc = if let Some(nodes_val) = args.get("nodes").filter(|v| v.is_array()) {
        let nodes: Vec<SceneNode> = serde_json::from_value(nodes_val.clone())
            .map_err(|e| format!("invalid scene_graph nodes[]: {e}"))?;
        let hero_landmark = args
            .get("hero_focal_landmark")
            .and_then(Value::as_str)
            .map(String::from)
            .or_else(|| nodes.first().map(|n| n.id.clone()))
            .unwrap_or_else(|| "hero_sanctum_monument".to_string());
        let spawn_origin: [f64; 3] = args
            .get("spawn_origin")
            .and_then(|v| serde_json::from_value(v.clone()).ok())
            .unwrap_or([0.0, 4.0, 28.0]);
        let spawn_look_dir: [f64; 3] = args
            .get("spawn_look_dir")
            .and_then(|v| serde_json::from_value(v.clone()).ok())
            .unwrap_or([0.0, 0.0, -1.0]);
        SceneGraphDoc {
            schema: "openro.scene_graph.v1".to_string(),
            realm_preset: preset_raw,
            spawn_origin,
            spawn_look_dir,
            hero_focal_landmark: hero_landmark,
            nodes,
        }
    } else {
        default_scene_graph(&preset_raw)
    };

    let audit = audit_scene_graph_doc(&doc);
    let abs = safe_rel(project_dir, SCENE_GRAPH_REL).map_err(|oc| oc.msg)?;
    if let Some(parent) = abs.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create scene dir: {e}"))?;
    }
    let body = serde_json::to_string_pretty(&doc).map_err(|e| e.to_string())?;
    let tmp = abs.with_extension("json.tmp-openro");
    std::fs::write(&tmp, body.as_bytes())
        .and_then(|_| std::fs::rename(&tmp, &abs))
        .map_err(|e| format!("write {SCENE_GRAPH_REL}: {e}"))?;

    Ok(json!({
        "ok": true,
        "path": SCENE_GRAPH_REL,
        "graph": doc,
        "audit": audit,
    }))
}

/// Audit `scene/scene_graph.json` (or inline `args.graph`).
pub fn scene_graph_audit(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let doc: SceneGraphDoc = if let Some(inline) = args.get("graph").filter(|v| v.is_object()) {
        serde_json::from_value(inline.clone())
            .map_err(|e| format!("invalid inline scene_graph: {e}"))?
    } else {
        let rel = args
            .get("path")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or(SCENE_GRAPH_REL);
        let abs = safe_rel(project_dir, rel).map_err(|oc| oc.msg)?;
        let raw = std::fs::read_to_string(&abs)
            .map_err(|e| format!("read {rel}: {e}"))?;
        serde_json::from_str(&raw).map_err(|e| format!("parse {rel}: {e}"))?
    };
    Ok(audit_scene_graph_doc(&doc))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scene_graph_plan_and_audit_enforce_sightline_overlap_and_provenance() {
        let root = crate::config::scratch_root()
            .join(format!("openro-sg-unit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(&root).unwrap();

        let planned = scene_graph_plan(&root, &json!({ "realm_preset": "harbor" })).unwrap();
        assert_eq!(planned["audit"]["passed"], json!(true), "{planned}");
        assert!(root.join(SCENE_GRAPH_REL).is_file());

        let audited = scene_graph_audit(&root, &json!({})).unwrap();
        assert_eq!(audited["passed"], json!(true));
        assert!(audited["sightline_distance"].as_f64().unwrap() >= 35.0);

        // Planted blocker in spawn sightline + overlap + weak provenance
        let mut bad = default_scene_graph("sanctuary");
        bad.nodes[0].provenance = "world_kit".to_string();
        bad.nodes.push(SceneNode {
            id: "blocker_wall".to_string(),
            kind: "architecture".to_string(),
            provenance: "world_kit".to_string(),
            position: [0.0, 8.0, 6.0],
            size: [14.0, 16.0, 4.0],
            pbr_required: true,
            zone_id: "sanctuary_hub".to_string(),
        });
        bad.nodes.push(SceneNode {
            id: "overlapping_hall".to_string(),
            kind: "architecture".to_string(),
            provenance: "polyhaven".to_string(),
            position: [-33.0, 7.5, -8.0],
            size: [14.0, 15.0, 12.0],
            pbr_required: true,
            zone_id: "sanctuary_hub".to_string(),
        });
        let rep = audit_scene_graph_doc(&bad);
        assert_eq!(rep["passed"], json!(false), "{rep}");
        let codes = rep["fail_codes"].as_array().unwrap();
        assert!(codes.contains(&json!("SCENE.HERO_PROVENANCE")), "{rep}");
        assert!(codes.contains(&json!("SCENE.SPAWN_SIGHTLINE_BLOCKED")), "{rep}");
        assert!(codes.contains(&json!("SCENE.AABB_OVERLAP")), "{rep}");

        let _ = std::fs::remove_dir_all(&root);
    }
}
