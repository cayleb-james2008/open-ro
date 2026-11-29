//! OpenRO v1.47 — 3D-native QC DIAGNOSTIC for Asset Forge candidates.
//!
//! This module reads a GLB directly and reports structured evidence:
//! watertight/manifold estimate, triangle count against the 10k Roblox budget,
//! UV island count + minimum margin, PBR material defaults, and 8-angle
//! silhouette coverage from already-rendered turntable artifacts.
//!
//! It NEVER writes a parity verdict. The unmodified asset_forge_parity.py gate
//! remains the blocking 3D gate; this result is diagnostic-only.

use crate::taste::Model3d;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::path::{Path, PathBuf};

pub const QC_SCHEMA: &str = "openro-native-qc/v1";
pub const ROBLOX_TRIANGLE_BUDGET: u64 = 10_000;
pub const MIN_UV_MARGIN_PX: f64 = 2.0;
pub const MAX_INDEX_SAMPLES: usize = 3_000_000;
pub const PARITY_STATEMENT: &str =
    "DIAGNOSTIC ONLY: this result does NOT replace parity_gate; asset_forge_parity.py stays the blocking 3D gate.";

fn hash_bytes(bytes: &[u8]) -> String {
    use sha2::{Digest, Sha256};
    let mut h = Sha256::new();
    h.update(bytes);
    h.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

#[derive(Clone, Copy)]
enum DType {
    U8,
    U16,
    U32,
    F32,
}

impl DType {
    fn from_code(code: u64) -> Option<Self> {
        match code {
            5121 => Some(DType::U8),
            5123 => Some(DType::U16),
            5125 => Some(DType::U32),
            5126 => Some(DType::F32),
            _ => None,
        }
    }
    fn width(self) -> usize {
        match self { DType::U8 => 1, DType::U16 => 2, DType::U32 | DType::F32 => 4 }
    }
}

struct Glb<'a> {
    json: Value,
    bin: &'a [u8],
}

fn chunk(bytes: &[u8], at: usize) -> Result<(u32, &[u8], usize), String> {
    if at + 8 > bytes.len() { return Err("truncated GLB chunk header".to_string()); }
    let len = u32::from_le_bytes(bytes[at..at + 4].try_into().unwrap()) as usize;
    let kind = u32::from_le_bytes(bytes[at + 4..at + 8].try_into().unwrap());
    let end = at + 8 + len;
    if end > bytes.len() { return Err(format!("GLB chunk of {len} bytes exceeds file")); }
    Ok((kind, &bytes[at + 8..end], end))
}

/// Minimal GLB 2.0 reader: JSON chunk + BIN chunk, no external dependencies.
fn decode_glb(bytes: &[u8]) -> Result<Glb<'_>, String> {
    if bytes.len() < 20 { return Err("GLB is shorter than its 20-byte header".to_string()); }
    let magic = u32::from_le_bytes(bytes[0..4].try_into().unwrap());
    if magic != 0x4654_6c67 { return Err("not a GLB file (bad magic)".to_string()); }
    let version = u32::from_le_bytes(bytes[4..8].try_into().unwrap());
    if version != 2 { return Err(format!("unsupported GLB version {version}")); }
    let declared = u32::from_le_bytes(bytes[8..12].try_into().unwrap()) as usize;
    if declared != bytes.len() { return Err(format!("GLB header length {declared} != file length {}", bytes.len())); }
    let (kind, json_bytes, next) = chunk(bytes, 12)?;
    if kind != 0x4e4f_534a { return Err("first GLB chunk is not JSON".to_string()); }
    let json: Value = serde_json::from_slice(json_bytes).map_err(|e| format!("invalid GLB JSON: {e}"))?;
    let mut bin: &[u8] = &[];
    if next < bytes.len() {
        let (bkind, body, end) = chunk(bytes, next)?;
        if bkind == 0x004e_4942 { bin = body; }
        if end != bytes.len() && !bytes[end..].iter().all(|b| *b == 0) {
            return Err("unexpected trailing GLB bytes".to_string());
        }
    }
    if json.get("buffers").and_then(Value::as_array).is_some_and(|a| !a.is_empty()) && bin.is_empty() {
        return Err("GLB declares buffers but has no BIN chunk".to_string());
    }
    Ok(Glb { json, bin })
}

struct Accessor<'a> {
    data: &'a [u8],
    offset: usize,
    stride: usize,
    dtype: DType,
    count: usize,
    components: usize,
}

fn accessor<'a>(g: &'a Glb<'a>, index: u64) -> Result<Accessor<'a>, String> {
    let a = g.json.get("accessors").and_then(Value::as_array)
        .and_then(|a| a.get(index as usize))
        .and_then(Value::as_object)
        .ok_or_else(|| format!("missing accessor {index}"))?;
    let bv_index = a.get("bufferView").and_then(Value::as_u64)
        .ok_or_else(|| format!("accessor {index} has no bufferView"))?;
    let view = g.json.get("bufferViews").and_then(Value::as_array)
        .and_then(|a| a.get(bv_index as usize))
        .and_then(Value::as_object)
        .ok_or_else(|| format!("missing bufferView {bv_index}"))?;
    let dtype = DType::from_code(a.get("componentType").and_then(Value::as_u64)
        .ok_or_else(|| format!("accessor {index} has no componentType"))?)
        .ok_or_else(|| format!("accessor {index} has unsupported componentType"))?;
    let components = match a.get("type").and_then(Value::as_str).unwrap_or("") {
        "SCALAR" => 1,
        "VEC2" => 2,
        "VEC3" => 3,
        other => return Err(format!("accessor {index} has unsupported type {other}")),
    };
    let count = a.get("count").and_then(Value::as_u64).ok_or_else(|| format!("accessor {index} has no count"))? as usize;
    let view_offset = view.get("byteOffset").and_then(Value::as_u64).unwrap_or(0) as usize;
    let view_len = view.get("byteLength").and_then(Value::as_u64).unwrap_or(0) as usize;
    let acc_offset = a.get("byteOffset").and_then(Value::as_u64).unwrap_or(0) as usize;
    let natural = dtype.width() * components;
    let stride = view.get("byteStride").and_then(Value::as_u64).unwrap_or(natural as u64) as usize;
    if stride < natural || view_offset + view_len > g.bin.len() {
        return Err(format!("accessor {index} bufferView is out of bounds"));
    }
    let start = view_offset + acc_offset;
    let needed = if count == 0 { 0 } else { (count - 1) * stride + natural };
    if start + needed > view_offset + view_len {
        return Err(format!("accessor {index} exceeds its bufferView"));
    }
    Ok(Accessor { data: &g.bin[start..], offset: 0, stride, dtype, count, components })
}

fn scalar_at(a: &Accessor<'_>, i: usize) -> u32 {
    let at = a.offset + i * a.stride;
    match a.dtype {
        DType::U8 => a.data[at] as u32,
        DType::U16 => u16::from_le_bytes(a.data[at..at + 2].try_into().unwrap()) as u32,
        DType::U32 => u32::from_le_bytes(a.data[at..at + 4].try_into().unwrap()),
        DType::F32 => u32::from_le_bytes(a.data[at..at + 4].try_into().unwrap()),
    }
}

fn float_at(a: &Accessor<'_>, i: usize, component: usize) -> f64 {
    let at = a.offset + i * a.stride + component * 4;
    f32::from_le_bytes(a.data[at..at + 4].try_into().unwrap()) as f64
}

fn index_triplets(indices: &[u32], vertex_base: u64) -> Vec<[(u64, u64); 3]> {
    let mut out = Vec::with_capacity(indices.len() / 3);
    for tri in indices.chunks_exact(3) {
        out.push([
            (vertex_base + tri[0] as u64, vertex_base + tri[1] as u64),
            (vertex_base + tri[1] as u64, vertex_base + tri[2] as u64),
            (vertex_base + tri[2] as u64, vertex_base + tri[0] as u64),
        ]);
    }
    out
}

fn decode_indices(g: &Glb<'_>, prim: &Value) -> Result<Option<Vec<u32>>, String> {
    let Some(idx) = prim.get("indices").and_then(Value::as_u64) else { return Ok(None) };
    let a = accessor(g, idx)?;
    if a.components != 1 || matches!(a.dtype, DType::F32) {
        return Err("index accessor is not a scalar integer accessor".to_string());
    }
    let n = a.count.min(MAX_INDEX_SAMPLES);
    Ok(Some((0..n).map(|i| scalar_at(&a, i)).collect()))
}

fn triangle_evidence(g: &Glb<'_>) -> Result<(Value, Vec<Vec<[(u64, u64); 3]>>, usize), String> {
    let mut triangles = 0u64;
    let mut skipped_non_triangle_modes = 0usize;
    let mut per_prim: Vec<Vec<[(u64, u64); 3]>> = Vec::new();
    let mut vertex_base = 0u64;
    let meshes = g.json.get("meshes").and_then(Value::as_array).cloned().unwrap_or_default();
    for mesh in &meshes {
        let prims = mesh.get("primitives").and_then(Value::as_array).cloned().unwrap_or_default();
        for prim in &prims {
            let mode = prim.get("mode").and_then(Value::as_u64).unwrap_or(4);
            if mode != 4 { skipped_non_triangle_modes += 1; continue; }
            let indices = decode_indices(g, prim)?;
            let count = if let Some(ix) = &indices {
                ix.len() as u64 / 3
            } else if let Some(pos) = prim.get("attributes").and_then(|a| a.get("POSITION")).and_then(Value::as_u64) {
                accessor(g, pos)?.count as u64 / 3
            } else {
                return Err("triangle primitive has neither indices nor POSITION".to_string());
            };
            triangles += count;
            if let Some(ix) = &indices {
                per_prim.push(index_triplets(ix, vertex_base));
            }
            let verts = prim.get("attributes").and_then(|a| a.get("POSITION")).and_then(Value::as_u64)
                .and_then(|i| accessor(g, i).ok())
                .map(|a| a.count as u64)
                .unwrap_or(count * 3);
            vertex_base += verts.max(1) + 1;
        }
    }
    Ok((json!({
        "count": triangles,
        "budget": ROBLOX_TRIANGLE_BUDGET,
        "within_budget": triangles <= ROBLOX_TRIANGLE_BUDGET,
        "skipped_non_triangle_primitives": skipped_non_triangle_modes,
        "index_sample_cap": MAX_INDEX_SAMPLES,
    }), per_prim, skipped_non_triangle_modes))
}

fn manifold_evidence(tris: &[Vec<[(u64, u64); 3]>]) -> Value {
    let mut edges: HashMap<(u64, u64), u32> = HashMap::new();
    let mut edge_count = 0u64;
    for prim in tris {
        for tri in prim {
            for (a, b) in tri {
                let key = if a <= b { (*a, *b) } else { (*b, *a) };
                *edges.entry(key).or_insert(0) += 1;
                edge_count += 1;
            }
        }
    }
    if edge_count == 0 {
        return json!({
            "estimate": "unknown", "reason": "no indexed triangle soup available",
            "boundary_edges": 0, "non_manifold_edges": 0, "edge_references": 0,
            "manifold": false, "verified": false,
        });
    }
    let boundary = edges.values().filter(|n| **n == 1).count() as u64;
    let nonmanifold = edges.values().filter(|n| **n > 2).count() as u64;
    let estimate = if nonmanifold > 0 { "non-manifold" } else if boundary > 0 { "open" } else { "watertight" };
    json!({
        "estimate": estimate,
        "boundary_edges": boundary,
        "non_manifold_edges": nonmanifold,
        "edge_references": edge_count,
        "manifold": boundary == 0 && nonmanifold == 0,
        "verified": true,
        "method": "undirected edge incidence on indexed triangles (2 uses per closed edge)",
    })
}

struct Disjoint {
    parent: Vec<usize>,
}

impl Disjoint {
    fn new(n: usize) -> Self { Self { parent: (0..n).collect() } }
    fn find(&mut self, mut x: usize) -> usize {
        while self.parent[x] != x {
            self.parent[x] = self.parent[self.parent[x]];
            x = self.parent[x];
        }
        x
    }
    fn union(&mut self, a: usize, b: usize) {
        let ra = self.find(a); let rb = self.find(b);
        if ra != rb { self.parent[rb] = ra; }
    }
}

fn uv_evidence(g: &Glb<'_>, tris: &[Vec<[(u64, u64); 3]>], texels_per_unit: f64) -> Result<Value, String> {
    let mut islands: Vec<(f64, f64, f64, f64)> = Vec::new();
    let mut had_uv = false;
    let meshes = g.json.get("meshes").and_then(Value::as_array).cloned().unwrap_or_default();
    for (mesh_idx, mesh) in meshes.iter().enumerate() {
        let prims = mesh.get("primitives").and_then(Value::as_array).cloned().unwrap_or_default();
        for (prim_idx, prim) in prims.iter().enumerate() {
            let Some(uv_idx) = prim.get("attributes").and_then(|a| a.get("TEXCOORD_0")).and_then(Value::as_u64) else { continue };
            let a = accessor(g, uv_idx)?;
            if a.components != 2 || !matches!(a.dtype, DType::F32) {
                return Err("TEXCOORD_0 is not VEC2 float".to_string());
            }
            had_uv = true;
            let mut ids: HashMap<(i64, i64), usize> = HashMap::new();
            let mut uv: Vec<(f64, f64)> = Vec::with_capacity(a.count);
            for i in 0..a.count {
                let u = float_at(&a, i, 0);
                let v = float_at(&a, i, 1);
                let key = ((u * 100_000.0).round() as i64, (v * 100_000.0).round() as i64);
                let id = *ids.entry(key).or_insert_with(|| uv.len());
                if id == uv.len() { uv.push((u, v)); }
            }
            let mut dsu = Disjoint::new(uv.len());
            let seq: Vec<u32> = match decode_indices(g, prim)? {
                Some(ix) => ix,
                None => (0..uv.len() as u32).collect(),
            };
            for t in seq.chunks_exact(3) {
                if t.iter().all(|i| (*i as usize) < uv.len()) {
                    dsu.union(t[0] as usize, t[1] as usize);
                    dsu.union(t[1] as usize, t[2] as usize);
                }
            }
            let mut boxes: HashMap<usize, (f64, f64, f64, f64)> = HashMap::new();
            for i in 0..uv.len() {
                let root = dsu.find(i);
                let (u, v) = uv[i];
                let e = boxes.entry(root).or_insert((u, v, u, v));
                e.0 = e.0.min(u); e.1 = e.1.min(v); e.2 = e.2.max(u); e.3 = e.3.max(v);
            }
            let mut group: Vec<(f64, f64, f64, f64)> = boxes.into_values().collect();
            group.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.total_cmp(&b.1)));
            islands.extend(group);
            let _ = (mesh_idx, prim_idx, tris);
        }
    }
    if !had_uv {
        return Ok(json!({
            "has_uv": false, "island_count": 0,
            "min_margin_uv": 0.0, "min_margin_px": 0.0,
            "texels_per_unit": texels_per_unit, "verified": false,
            "note": "no TEXCOORD_0 accessor; UV packing cannot be measured",
        }));
    }
    let mut min_gap: Option<f64> = None;
    if islands.len() > 1 {
        for i in 0..islands.len() {
            for j in (i + 1)..islands.len() {
                let (a, b) = (islands[i], islands[j]);
                let dx = (a.0 - b.2).max(b.0 - a.2).max(0.0);
                let dy = (a.1 - b.3).max(b.1 - a.3).max(0.0);
                let gap = (dx * dx + dy * dy).sqrt();
                min_gap = Some(min_gap.map_or(gap, |m| m.min(gap)));
            }
        }
    }
    let gap = min_gap.unwrap_or(1.0); // one island cannot overlap another
    Ok(json!({
        "has_uv": true,
        "island_count": islands.len(),
        "min_margin_uv": (gap * 10000.0).round() / 10000.0,
        "min_margin_px": (gap * texels_per_unit * 10000.0).round() / 10000.0,
        "texels_per_unit": texels_per_unit,
        "verified": true,
        "method": "welded TEXCOORD_0 union-find; axis-aligned island bbox separation",
    }))
}

fn material_evidence(g: &Glb<'_>, max_roughness: f64) -> Value {
    let mut metallic_over_zero = false;
    let mut roughness_over_limit = false;
    let mut entries = Vec::new();
    let materials = g.json.get("materials").and_then(Value::as_array).cloned().unwrap_or_default();
    if materials.is_empty() {
        // glTF's default material is fully metallic and fully rough.
        metallic_over_zero = true;
        roughness_over_limit = 1.0 > max_roughness;
        entries.push(json!({
            "name": "<glTF default material>",
            "metallic_factor": 1.0,
            "roughness_factor": 1.0,
            "base_color_factor": [1.0, 1.0, 1.0, 1.0],
            "base_color_texture": false,
        }));
    }
    for (i, mat) in materials.iter().enumerate() {
        let pbr = mat.get("pbrMetallicRoughness");
        let metallic = pbr.and_then(|p| p.get("metallicFactor")).and_then(Value::as_f64).unwrap_or(1.0);
        let roughness = pbr.and_then(|p| p.get("roughnessFactor")).and_then(Value::as_f64).unwrap_or(1.0);
        let factor = pbr.and_then(|p| p.get("baseColorFactor")).and_then(Value::as_array)
            .cloned().unwrap_or_else(|| vec![json!(1.0), json!(1.0), json!(1.0), json!(1.0)]);
        let has_texture = pbr.and_then(|p| p.get("baseColorTexture")).is_some();
        metallic_over_zero |= metallic > 0.0;
        roughness_over_limit |= roughness > max_roughness;
        entries.push(json!({
            "name": mat.get("name").and_then(Value::as_str).unwrap_or(""),
            "index": i,
            "metallic_factor": metallic,
            "roughness_factor": roughness,
            "base_color_factor": factor,
            "base_color_texture": has_texture,
        }));
    }
    json!({
        "count": materials.len(),
        "defaults": { "gltf_metallic_factor": 1.0, "gltf_roughness_factor": 1.0, "gltf_base_color_factor": [1.0, 1.0, 1.0, 1.0] },
        "base_color_space": "sRGB (glTF 2.0 specification; not re-encoded by this diagnostic)",
        "metallic_over_zero": metallic_over_zero,
        "roughness_over_limit": roughness_over_limit,
        "max_roughness": max_roughness,
        "entries": entries,
    })
}

fn angle_from_name(name: &str) -> Option<u32> {
    let stem = name.split('.').next().unwrap_or(name);
    let digits: String = stem.chars().filter(|c| c.is_ascii_digit()).collect();
    if digits.is_empty() { None } else { digits.parse().ok() }
}

fn silhouette_evidence(glb_path: &Path, expected: &[u32], explicit: Option<&Path>) -> Value {
    let mut dirs: Vec<PathBuf> = Vec::new();
    if let Some(d) = explicit { dirs.push(d.to_path_buf()); }
    if let Some(parent) = glb_path.parent() {
        dirs.push(parent.join("turntables"));
        dirs.push(parent.join("turntable"));
    }
    for dir in &dirs {
        let manifest = dir.join("turntable.json");
        let mut observed: Vec<u32> = Vec::new();
        if let Ok(text) = std::fs::read_to_string(&manifest) {
            if let Ok(v) = serde_json::from_str::<Value>(&text) {
                if let Some(frames) = v.get("frames").and_then(Value::as_array) {
                    for f in frames {
                        let file = f.get("file").and_then(Value::as_str).unwrap_or("");
                        let angle = f.get("angle").and_then(Value::as_u64)
                            .and_then(|a| u32::try_from(a).ok())
                            .or_else(|| angle_from_name(file));
                        if let Some(a) = angle { observed.push(a); }
                    }
                }
            }
        }
        if observed.is_empty() {
            if let Ok(rd) = std::fs::read_dir(dir) {
                observed = rd.filter_map(|e| e.ok())
                    .filter(|e| e.path().extension().and_then(|x| x.to_str()) == Some("png"))
                    .filter_map(|e| angle_from_name(&e.file_name().to_string_lossy()))
                    .collect();
            }
        }
        observed.sort_unstable();
        observed.dedup();
        if !observed.is_empty() {
            let covered: Vec<u32> = expected.iter().copied().filter(|a| observed.contains(a)).collect();
            let coverage = (covered.len() as f64 / expected.len().max(1) as f64 * 10000.0).round() / 10000.0;
            return json!({
                "available": true,
                "source": "existing turntable artifacts produced by crate::mesh_turntable::render_turntable",
                "renderer_invoked_by_diagnostic": false,
                "expected_angles": expected,
                "observed_angles": observed,
                "covered_angles": covered,
                "coverage": coverage,
                "turntable_dir": dir.to_string_lossy().to_string(),
            });
        }
    }
    json!({
        "available": false,
        "source": "none (diagnostic never invokes Blender or the GPU)",
        "renderer_invoked_by_diagnostic": false,
        "expected_angles": expected,
        "observed_angles": [],
        "covered_angles": [],
        "coverage": 0.0,
        "note": "no turntable artifacts found; silhouette coverage is unverified",
    })
}

/// Core diagnostic. Reads only the GLB and pre-existing turntable artifacts.
pub fn diagnose(glb_path: &Path, model: &Model3d, turntable_dir: Option<&Path>) -> Result<Value, String> {
    if !glb_path.is_file() { return Err(format!("GLB not found: {}", glb_path.display())); }
    let bytes = std::fs::read(glb_path).map_err(|e| format!("read GLB: {e}"))?;
    let glb = decode_glb(&bytes)?;
    let (triangles, tris, skipped_modes) = triangle_evidence(&glb)?;
    let manifold = manifold_evidence(&tris);
    let uv = uv_evidence(&glb, &tris, model.texels_per_unit)?;
    let materials = material_evidence(&glb, model.max_roughness);
    let expected: Vec<u32> = if model.turntable_angles.len() >= 4 {
        model.turntable_angles.clone()
    } else {
        crate::mesh_turntable::default_angles()
    };
    let silhouette = silhouette_evidence(glb_path, &expected, turntable_dir);
    let mut reasons: Vec<String> = Vec::new();
    let mut codes: Vec<String> = Vec::new();
    if triangles.get("within_budget").and_then(Value::as_bool) != Some(true) {
        reasons.push(format!(
            "triangle budget exceeded: {} > {} Roblox budget",
            triangles.get("count").and_then(Value::as_u64).unwrap_or(0),
            ROBLOX_TRIANGLE_BUDGET
        ));
        codes.push("TRIANGLE_BUDGET_EXCEEDED".to_string());
    }
    if manifold.get("manifold").and_then(Value::as_bool) != Some(true) {
        reasons.push(format!(
            "mesh is not watertight/manifold (estimate: {}, boundary edges: {}, non-manifold edges: {})",
            manifold.get("estimate").and_then(Value::as_str).unwrap_or("unknown"),
            manifold.get("boundary_edges").and_then(Value::as_u64).unwrap_or(0),
            manifold.get("non_manifold_edges").and_then(Value::as_u64).unwrap_or(0),
        ));
        codes.push("NOT_WATERTIGHT".to_string());
    }
    if uv.get("has_uv").and_then(Value::as_bool) == Some(true)
        && uv.get("island_count").and_then(Value::as_u64).unwrap_or(0) > 1
        && uv.get("min_margin_px").and_then(Value::as_f64).unwrap_or(0.0) < MIN_UV_MARGIN_PX
    {
        reasons.push(format!(
            "UV islands are too close: {} px minimum margin (islands: {})",
            uv.get("min_margin_px").and_then(Value::as_f64).unwrap_or(0.0),
            uv.get("island_count").and_then(Value::as_u64).unwrap_or(0),
        ));
        codes.push("UV_MARGIN_TOO_SMALL".to_string());
    }
    if materials.get("metallic_over_zero").and_then(Value::as_bool) == Some(true) {
        reasons.push("material metallic factor is above 0 (Roblox surfaces must be non-metallic)".to_string());
        codes.push("METALLIC_ABOVE_ZERO".to_string());
    }
    if materials.get("roughness_over_limit").and_then(Value::as_bool) == Some(true) {
        reasons.push(format!(
            "material roughness exceeds the DNA ceiling of {}",
            materials.get("max_roughness").and_then(Value::as_f64).unwrap_or(model.max_roughness)
        ));
        codes.push("ROUGHNESS_ABOVE_DNA_CEILING".to_string());
    }
    let passed = codes.is_empty();
    let mut notes: Vec<String> = Vec::new();
    if skipped_modes > 0 { notes.push(format!("{skipped_modes} non-triangle primitives skipped")); }
    if silhouette.get("coverage").and_then(Value::as_f64).unwrap_or(0.0) < 1.0 {
        notes.push("8-angle silhouette coverage incomplete; diagnostic evidence only".to_string());
    }
    Ok(json!({
        "ok": true,
        "schema": QC_SCHEMA,
        "kind": "diagnostic",
        "gate_kind": "diagnostic_only",
        "passed": passed,
        "reasons": reasons,
        "reason_codes": codes,
        "notes": notes,
        "does_not_replace_parity_gate": true,
        "writes_parity_result": false,
        "parity_gate": {
            "result": Value::Null,
            "set_by_this_diagnostic": false,
            "blocking_gate": "asset_forge_parity.py (unmodified)",
            "statement": PARITY_STATEMENT,
        },
        "evidence": {
            "triangles": triangles,
            "watertight": manifold,
            "uv": uv,
            "materials": materials,
            "silhouette": silhouette,
        },
        "glb_sha256": hash_bytes(&bytes),
    }))
}

/// POST /api/projects/:id/assets/forge/native_qc — loopback-only in server.rs.
pub fn route(project_dir: &Path, model: &Model3d, body: &Value) -> Result<Value, String> {
    let rel = body.get("glb").and_then(Value::as_str)
        .or_else(|| body.get("path").and_then(Value::as_str))
        .or_else(|| body.get("candidate").and_then(Value::as_str))
        .ok_or_else(|| "native_qc needs a project-relative glb path".to_string())?;
    let glb = crate::projects::safe_join(project_dir, rel)?;
    if glb.extension().and_then(|x| x.to_str()) != Some("glb") {
        return Err("native_qc expects a .glb file".to_string());
    }
    let turntable_dir = match body.get("turntable_dir").and_then(Value::as_str) {
        Some(d) => Some(crate::projects::safe_join(project_dir, d)?),
        None => None,
    };
    let mut out = diagnose(&glb, model, turntable_dir.as_deref())?;
    if let Value::Object(map) = &mut out {
        map.insert("glb".to_string(), json!(rel));
    }
    Ok(out)
}
