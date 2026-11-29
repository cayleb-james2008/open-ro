//! Pure-Rust GLB/OBJ mesh metrics and the 3D quality gate.
//!
//! The gate rejects the "it is just a cube" failure mode without needing a model:
//!
//! | metric | a raw cube | a sculpted stylized asset |
//! |---|---|---|
//! | `triangles` | 12 | 96+ |
//! | `connected_components` | 1 | 2+ |
//! | `unique_normals` | 6 | 14+ |
//! | `axis_aligned_face_ratio` | 1.0 | < 0.9 |
//! | `hull_aabb_ratio` | ~1.0 | < `max_hull_aabb_ratio` |
//! | `bevel_ratio` | 0.0 | >= `min_bevel_ratio` |

use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::Path;

/// Measured geometry metrics for one mesh.
#[derive(Clone, Debug, Default)]
pub struct MeshMetrics {
    pub file: String,
    pub format: String,
    pub triangles: u64,
    pub vertices: u64,
    pub connected_components: u32,
    pub unique_normals: u32,
    pub axis_aligned_face_ratio: f64,
    pub hull_aabb_ratio: f64,
    pub bevel_ratio: f64,
    pub aabb: [f64; 3],
    pub materials: u32,
}

/// Parse a GLB container and return its JSON chunk.
pub fn glb_json(bytes: &[u8]) -> Option<Value> {
    if bytes.len() < 20 || &bytes[0..4] != b"glTF" {
        return None;
    }
    let mut pos = 12usize;
    while pos + 8 <= bytes.len() {
        let len = u32::from_le_bytes([bytes[pos], bytes[pos + 1], bytes[pos + 2], bytes[pos + 3]]) as usize;
        let kind = &bytes[pos + 4..pos + 8];
        let start = pos + 8;
        if start + len > bytes.len() {
            return None;
        }
        if kind == b"JSON" {
            let text = std::str::from_utf8(&bytes[start..start + len]).ok()?;
            return serde_json::from_str(text).ok();
        }
        pos = start + len;
    }
    None
}

/// Return the BIN chunk of a GLB.
pub fn glb_bin(bytes: &[u8]) -> Option<&[u8]> {
    if bytes.len() < 20 || &bytes[0..4] != b"glTF" {
        return None;
    }
    let mut pos = 12usize;
    while pos + 8 <= bytes.len() {
        let len = u32::from_le_bytes([bytes[pos], bytes[pos + 1], bytes[pos + 2], bytes[pos + 3]]) as usize;
        let kind = &bytes[pos + 4..pos + 8];
        let start = pos + 8;
        if start + len > bytes.len() {
            return None;
        }
        if kind == b"BIN\0" || kind == b"BIN " || kind == b"BIN" {
            return Some(&bytes[start..start + len]);
        }
        pos = start + len;
    }
    None
}

/// Compute geometry metrics for a `.glb` file.
pub fn glb_metrics(path: &Path) -> Option<MeshMetrics> {
    let bytes = std::fs::read(path).ok()?;
    let json = glb_json(&bytes)?;
    let bin = glb_bin(&bytes).unwrap_or(&[]);
    let mut positions: Vec<[f64; 3]> = Vec::new();
    let mut indices: Vec<u32> = Vec::new();
    let mut materials = 0u32;

    let accessors = json.get("accessors").and_then(Value::as_array)?;
    let buffer_views = json.get("bufferViews").and_then(Value::as_array);
    let meshes = json.get("meshes").and_then(Value::as_array)?;

    for mesh in meshes {
        if let Some(prims) = mesh.get("primitives").and_then(Value::as_array) {
            for prim in prims {
                if let Some(m) = prim.get("material").and_then(Value::as_u64) {
                    materials = materials.max(m as u32 + 1);
                }
                let pos_accessor = prim
                    .get("attributes")
                    .and_then(|a| a.get("POSITION"))
                    .and_then(Value::as_u64)
                    .unwrap_or(0) as usize;
                let acc = accessors.get(pos_accessor)?;
                let base = accessor_vertices(acc, buffer_views, bin)?;
                // Each primitive's index space is local to its own POSITION accessor.
                // The base must be the number of vertices already collected, not the
                // number of indices (they diverge as soon as a primitive is indexed).
                let offset = positions.len() as u32;
                for p in &base {
                    positions.push(*p);
                }
                // Indices are optional (non-indexed meshes).
                if let Some(idx_accessor) = prim.get("indices").and_then(Value::as_u64) {
                    if let Some(ia) = accessors.get(idx_accessor as usize) {
                        if let Some(raw) = accessor_indices(ia, buffer_views, bin) {
                            for i in raw {
                                indices.push(offset + i);
                            }
                            continue;
                        }
                    }
                }
                for i in 0..base.len() as u32 {
                    indices.push(offset + i);
                }
            }
        }
    }
    if positions.is_empty() {
        return None;
    }
    Some(compute_metrics(path, &positions, &indices, materials, "glb"))
}

fn accessor_vertices(
    acc: &Value,
    buffer_views: Option<&Vec<Value>>,
    bin: &[u8],
) -> Option<Vec<[f64; 3]>> {
    let count = acc.get("count").and_then(Value::as_u64)? as usize;
    let view_idx = acc.get("bufferView").and_then(Value::as_u64)? as usize;
    let views = buffer_views?;
    let view = views.get(view_idx)?;
    let view_off = view.get("byteOffset").and_then(Value::as_u64).unwrap_or(0) as usize;
    let acc_off = acc.get("byteOffset").and_then(Value::as_u64).unwrap_or(0) as usize;
    let base = view_off + acc_off;
    let mut out = Vec::with_capacity(count);
    for i in 0..count {
        let o = base + i * 12;
        if o + 12 > bin.len() {
            return None;
        }
        let x = f32::from_le_bytes([bin[o], bin[o + 1], bin[o + 2], bin[o + 3]]) as f64;
        let y = f32::from_le_bytes([bin[o + 4], bin[o + 5], bin[o + 6], bin[o + 7]]) as f64;
        let z = f32::from_le_bytes([bin[o + 8], bin[o + 9], bin[o + 10], bin[o + 11]]) as f64;
        out.push([x, y, z]);
    }
    Some(out)
}

fn accessor_indices(
    acc: &Value,
    buffer_views: Option<&Vec<Value>>,
    bin: &[u8],
) -> Option<Vec<u32>> {
    let count = acc.get("count").and_then(Value::as_u64)? as usize;
    let view_idx = acc.get("bufferView").and_then(Value::as_u64)? as usize;
    let views = buffer_views?;
    let view = views.get(view_idx)?;
    let view_off = view.get("byteOffset").and_then(Value::as_u64).unwrap_or(0) as usize;
    let acc_off = acc.get("byteOffset").and_then(Value::as_u64).unwrap_or(0) as usize;
    let base = view_off + acc_off;
    let comp = acc.get("componentType").and_then(Value::as_u64).unwrap_or(5123);
    let mut out = Vec::with_capacity(count);
    for i in 0..count {
        match comp {
            5123 => {
                let o = base + i * 2;
                if o + 2 > bin.len() {
                    return None;
                }
                out.push(u16::from_le_bytes([bin[o], bin[o + 1]]) as u32);
            }
            5125 => {
                let o = base + i * 4;
                if o + 4 > bin.len() {
                    return None;
                }
                out.push(u32::from_le_bytes([bin[o], bin[o + 1], bin[o + 2], bin[o + 3]]));
            }
            5121 => {
                let o = base + i;
                if o + 1 > bin.len() {
                    return None;
                }
                out.push(bin[o] as u32);
            }
            _ => return None,
        }
    }
    Some(out)
}

/// Parse a Wavefront OBJ (positions + faces) and compute metrics.
pub fn obj_metrics(path: &Path) -> Option<MeshMetrics> {
    let text = std::fs::read_to_string(path).ok()?;
    let mut positions: Vec<[f64; 3]> = Vec::new();
    let mut indices: Vec<u32> = Vec::new();
    for line in text.lines() {
        let t = line.trim();
        if let Some(rest) = t.strip_prefix("v ") {
            let nums: Vec<f64> = rest
                .split_whitespace()
                .filter_map(|p| p.parse::<f64>().ok())
                .collect();
            if nums.len() >= 3 {
                positions.push([nums[0], nums[1], nums[2]]);
            }
        } else if let Some(rest) = t.strip_prefix("f ") {
            let idx: Vec<u32> = rest
                .split_whitespace()
                .filter_map(|p| {
                    p.split('/').next()
                        .and_then(|n| n.parse::<i64>().ok())
                        .map(|n| if n < 0 { (positions.len() as i64 + n).max(0) as u32 } else { (n - 1) as u32 })
                })
                .collect();
            for k in 1..idx.len().saturating_sub(1) {
                indices.push(idx[0]);
                indices.push(idx[k]);
                indices.push(idx[k + 1]);
            }
        }
    }
    if positions.is_empty() {
        return None;
    }
    Some(compute_metrics(path, &positions, &indices, 0, "obj"))
}

fn compute_metrics(
    path: &Path,
    positions: &[[f64; 3]],
    indices: &[u32],
    materials: u32,
    format: &str,
) -> MeshMetrics {
    let mut min = [f64::INFINITY; 3];
    let mut max = [f64::NEG_INFINITY; 3];
    for p in positions {
        for k in 0..3 {
            min[k] = min[k].min(p[k]);
            max[k] = max[k].max(p[k]);
        }
    }
    let aabb = [max[0] - min[0], max[1] - min[1], max[2] - min[2]];

    let tri_count = (indices.len() / 3) as u64;
    let mut normals: Vec<[i64; 3]> = Vec::new();
    let mut axis_aligned = 0u64;
    let mut signed_volume = 0f64;
    let mut edge_faces: BTreeMap<(u32, u32), Vec<[f64; 3]>> = BTreeMap::new();

    let mut t = 0usize;
    while t + 2 < indices.len() {
        let ia = indices[t] as usize;
        let ib = indices[t + 1] as usize;
        let ic = indices[t + 2] as usize;
        if ia >= positions.len() || ib >= positions.len() || ic >= positions.len() {
            t += 3;
            continue;
        }
        let a = positions[ia];
        let b = positions[ib];
        let c = positions[ic];
        let u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        let v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
        let n = [
            u[1] * v[2] - u[2] * v[1],
            u[2] * v[0] - u[0] * v[2],
            u[0] * v[1] - u[1] * v[0],
        ];
        let len = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
        if len > 1e-12 {
            let q = [
                (n[0] / len * 12.0).round() as i64,
                (n[1] / len * 12.0).round() as i64,
                (n[2] / len * 12.0).round() as i64,
            ];
            normals.push(q);
            let ax = n[0].abs() / len;
            let ay = n[1].abs() / len;
            let az = n[2].abs() / len;
            if ax > 0.996 || ay > 0.996 || az > 0.996 {
                axis_aligned += 1;
            }
            // Signed volume via the divergence theorem (works for closed meshes).
            signed_volume += (a[0] * (b[1] * c[2] - b[2] * c[1])
                - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0]))
                / 6.0;
        }
        // Track edge dihedral angles for the bevel ratio.
        let tri = [indices[t], indices[t + 1], indices[t + 2]];
        for k in 0..3 {
            let e = (tri[k], tri[(k + 1) % 3]);
            let key = if e.0 <= e.1 { (e.0, e.1) } else { (e.1, e.0) };
            edge_faces.entry(key).or_default().push(n);
        }
        t += 3;
    }

    let mut unique: std::collections::BTreeSet<[i64; 3]> = std::collections::BTreeSet::new();
    for n in &normals {
        unique.insert(*n);
    }

    // Bevel ratio: fraction of edges whose adjacent face normals are not orthogonal.
    let mut non_orthogonal = 0u64;
    for (_k, faces) in &edge_faces {
        if faces.len() < 2 {
            continue;
        }
        let a = faces[0];
        let b = faces[1];
        let la = (a[0] * a[0] + a[1] * a[1] + a[2] * a[2]).sqrt();
        let lb = (b[0] * b[0] + b[1] * b[1] + b[2] * b[2]).sqrt();
        if la < 1e-12 || lb < 1e-12 {
            continue;
        }
        let dot = (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) / (la * lb);
        let adot = dot.abs();
        // Coplanar neighbours (dot ~= 1) are flat planes, not bevels.
        // Right-angle joins (dot ~= 0) are sharp primitive edges, not bevels.
        // A bevel/chamfer sits between the two.
        if adot > 0.087 && adot < 0.96 {
            non_orthogonal += 1;
        }
    }
    let bevel_ratio = if edge_faces.is_empty() {
        0.0
    } else {
        non_orthogonal as f64 / edge_faces.len() as f64
    };

    // Connected components over the vertex graph.
    let components = connected_components(positions.len(), indices);

    let aabb_volume = aabb[0] * aabb[1] * aabb[2];
    let hull_aabb_ratio = if aabb_volume > 1e-12 {
        (signed_volume.abs() / aabb_volume).clamp(0.0, 1.0)
    } else {
        0.0
    };

    MeshMetrics {
        file: path
            .file_name()
            .map(|s| s.to_string_lossy().to_string())
            .unwrap_or_default(),
        format: format.to_string(),
        triangles: tri_count,
        vertices: positions.len() as u64,
        connected_components: components,
        unique_normals: unique.len() as u32,
        axis_aligned_face_ratio: if tri_count > 0 {
            axis_aligned as f64 / tri_count as f64
        } else {
            0.0
        },
        hull_aabb_ratio,
        bevel_ratio,
        aabb,
        materials,
    }
}

/// Union-find connected components over the triangle index graph.
fn connected_components(vertex_count: usize, indices: &[u32]) -> u32 {
    if vertex_count == 0 {
        return 0;
    }
    let mut parent: Vec<u32> = (0..vertex_count as u32).collect();
    fn find(parent: &mut Vec<u32>, mut x: u32) -> u32 {
        while parent[x as usize] != x {
            parent[x as usize] = parent[parent[x as usize] as usize];
            x = parent[x as usize];
        }
        x
    }
    let mut t = 0usize;
    while t + 2 < indices.len() {
        // Defensive: a malformed external GLB must not panic the audit.
        if indices[t] >= vertex_count as u32
            || indices[t + 1] >= vertex_count as u32
            || indices[t + 2] >= vertex_count as u32
        {
            t += 3;
            continue;
        }
        let a = find(&mut parent, indices[t]);
        let b = find(&mut parent, indices[t + 1]);
        let c = find(&mut parent, indices[t + 2]);
        let root = a.min(b).min(c);
        for r in [a, b, c] {
            if r != root {
                parent[r as usize] = root;
            }
        }
        t += 3;
    }
    let mut roots = std::collections::BTreeSet::new();
    for i in 0..vertex_count {
        roots.insert(find(&mut parent, i as u32));
    }
    roots.len() as u32
}

impl MeshMetrics {
    pub fn to_json(&self) -> Value {
        json!({
            "file": self.file,
            "format": self.format,
            "triangles": self.triangles,
            "vertices": self.vertices,
            "connected_components": self.connected_components,
            "unique_normals": self.unique_normals,
            "axis_aligned_face_ratio": round4(self.axis_aligned_face_ratio),
            "hull_aabb_ratio": round4(self.hull_aabb_ratio),
            "bevel_ratio": round4(self.bevel_ratio),
            "aabb": [round4(self.aabb[0]), round4(self.aabb[1]), round4(self.aabb[2])],
            "materials": self.materials,
        })
    }
}

fn round4(v: f64) -> f64 {
    (v * 10_000.0).round() / 10_000.0
}

/// Locate every mesh asset under a project directory (`assets/meshes`, `assets/models`).
pub fn project_mesh_files(project_dir: &Path) -> Vec<std::path::PathBuf> {
    let mut out: Vec<std::path::PathBuf> = Vec::new();
    for sub in ["assets/meshes", "assets/models", "assets/3d"] {
        let dir = project_dir.join(sub);
        if !dir.is_dir() {
            continue;
        }
        let mut entries: Vec<_> = match std::fs::read_dir(&dir) {
            Ok(rd) => rd.filter_map(|e| e.ok()).collect(),
            Err(_) => continue,
        };
        entries.sort_by_key(|e| e.file_name());
        for e in entries {
            let p = e.path();
            if p.is_file() {
                let ext = p
                    .extension()
                    .and_then(|x| x.to_str())
                    .unwrap_or("")
                    .to_ascii_lowercase();
                if ext == "glb" || ext == "gltf" || ext == "obj" {
                    out.push(p);
                }
            }
        }
    }
    out
}

/// Audit every mesh in a project, returning `(relative path, metrics)` pairs.
pub fn audit_project_meshes(project_dir: &Path) -> Vec<(String, Value)> {
    let mut out = Vec::new();
    for p in project_mesh_files(project_dir) {
        let metrics = match p.extension().and_then(|x| x.to_str()).unwrap_or("").to_ascii_lowercase().as_str() {
            "obj" => obj_metrics(&p),
            _ => glb_metrics(&p),
        };
        let Some(m) = metrics else { continue };
        let rel = p
            .strip_prefix(project_dir)
            .unwrap_or(&p)
            .to_string_lossy()
            .replace('\\', "/");
        out.push((rel, m.to_json()));
    }
    out
}

/// Only crude sharp-box primitives deserve a MOD.BEVEL warning.
///
/// Raw/image-to-3D sculpts are organically triangulated: most edges join at
/// right angles or are nearly coplanar, so their bevel_ratio is low even when
/// the silhouette is richly detailed. Gating on bevel alone produced false
/// failures on exactly those meshes. A high axis-aligned face ratio together
/// with low normal diversity is the fingerprint of a primitive box/slab.
pub fn is_sharp_box_offender(metrics: &Value, dna: &crate::taste::Model3d) -> bool {
    let axis = metrics.get("axis_aligned_face_ratio").and_then(Value::as_f64).unwrap_or(0.0);
    let normals = metrics.get("unique_normals").and_then(Value::as_u64).unwrap_or(0);
    let threshold = (dna.max_axis_aligned_face_ratio * 0.9).max(0.75).min(0.98);
    axis >= threshold && normals < (dna.min_unique_normals as u64).max(1)
}

/// Evaluate a metrics object against the taste DNA's 3D gate.
pub fn evaluate_gate(metrics: &Value, dna: &crate::taste::Model3d) -> (bool, Vec<Value>) {
    let mut defects = Vec::new();
    let tris = metrics.get("triangles").and_then(Value::as_u64).unwrap_or(0);
    let comps = metrics.get("connected_components").and_then(Value::as_u64).unwrap_or(0);
    let normals = metrics.get("unique_normals").and_then(Value::as_u64).unwrap_or(0);
    let axis = metrics.get("axis_aligned_face_ratio").and_then(Value::as_f64).unwrap_or(0.0);
    let hull = metrics.get("hull_aabb_ratio").and_then(Value::as_f64).unwrap_or(0.0);
    let bevel = metrics.get("bevel_ratio").and_then(Value::as_f64).unwrap_or(0.0);

    if tris < dna.min_triangles {
        defects.push(json!({ "rule_id": "MOD.SILHOUETTE", "measured": tris, "expected": dna.min_triangles, "severity": "block" }));
    }
    if comps < dna.min_connected_components as u64 {
        defects.push(json!({ "rule_id": "MOD.SILHOUETTE", "measured": comps, "expected": dna.min_connected_components, "severity": "block" }));
    }
    if normals < dna.min_unique_normals as u64 {
        defects.push(json!({ "rule_id": "MOD.SILHOUETTE", "measured": normals, "expected": dna.min_unique_normals, "severity": "block" }));
    }
    if axis > dna.max_axis_aligned_face_ratio {
        defects.push(json!({ "rule_id": "MOD.SILHOUETTE", "measured": round4(axis), "expected": dna.max_axis_aligned_face_ratio, "severity": "block" }));
    }
    if hull > dna.max_hull_aabb_ratio {
        defects.push(json!({ "rule_id": "MOD.SILHOUETTE", "measured": round4(hull), "expected": dna.max_hull_aabb_ratio, "severity": "block" }));
    }
    if hull < dna.min_hull_aabb_ratio {
        defects.push(json!({ "rule_id": "MOD.SILHOUETTE", "measured": round4(hull), "expected": dna.min_hull_aabb_ratio, "severity": "warn" }));
    }
    if bevel < dna.min_bevel_ratio && is_sharp_box_offender(metrics, dna) {
        defects.push(json!({ "rule_id": "MOD.BEVEL", "measured": round4(bevel), "expected": dna.min_bevel_ratio, "severity": "warn" }));
    }
    (defects.is_empty(), defects)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn glb_json_rejects_garbage() {
        assert!(glb_json(b"not a glb").is_none());
    }

    #[test]
    fn connected_components_counts_islands() {
        // Two disjoint triangles.
        let positions = vec![
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [5.0, 5.0, 5.0],
            [6.0, 5.0, 5.0],
            [5.0, 6.0, 5.0],
        ];
        let indices = vec![0, 1, 2, 3, 4, 5];
        assert_eq!(connected_components(6, &indices), 2);
    }

    #[test]
    fn cube_like_mesh_is_detected() {
        // A unit cube: 12 triangles, 6 axis-aligned normals, ratio 1.0.
        let positions = vec![
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [1.0, 1.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 1.0],
            [1.0, 1.0, 1.0],
            [0.0, 1.0, 1.0],
        ];
        let indices = vec![
            0, 2, 1, 0, 3, 2, // bottom
            4, 5, 6, 4, 6, 7, // top
            0, 1, 5, 0, 5, 4, // front
            2, 3, 7, 2, 7, 6, // back
            1, 2, 6, 1, 6, 5, // right
            0, 4, 7, 0, 7, 3, // left
        ];
        let m = compute_metrics(Path::new("cube.glb"), &positions, &indices, 0, "glb");
        assert_eq!(m.triangles, 12);
        assert_eq!(m.connected_components, 1);
        assert_eq!(m.unique_normals, 6);
        assert!(m.axis_aligned_face_ratio > 0.99);
        assert!(m.hull_aabb_ratio > 0.95);
        assert_eq!(m.bevel_ratio, 0.0);
    }

    #[test]
    fn gate_rejects_a_cube_and_accepts_a_sculpted_shape() {
        let dna = crate::taste::Model3d {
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
            world_lighting: crate::taste::WorldLighting {
                mood: "bright-cartoon".to_string(),
                ambient: 0.55,
                key: 1.1,
                fill: 0.5,
                rim: 0.35,
                key_fill_ratio: 2.2,
                fog_density: 0.0,
            },
        };
        let cube = json!({
            "triangles": 12, "connected_components": 1, "unique_normals": 6,
            "axis_aligned_face_ratio": 1.0, "hull_aabb_ratio": 1.0, "bevel_ratio": 0.0
        });
        let (ok, defects) = evaluate_gate(&cube, &dna);
        assert!(!ok);
        assert!(!defects.is_empty());

        let sculpted = json!({
            "triangles": 320, "connected_components": 4, "unique_normals": 48,
            "axis_aligned_face_ratio": 0.42, "hull_aabb_ratio": 0.55, "bevel_ratio": 0.31
        });
        let (ok2, defects2) = evaluate_gate(&sculpted, &dna);
        assert!(ok2, "{defects2:?}");
    }
}
