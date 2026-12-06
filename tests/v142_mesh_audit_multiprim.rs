// Regression: multi-primitive GLBs must not panic the mesh audit.
// Old code used indices.len() as the per-primitive vertex offset, which is wrong
// as soon as one primitive is indexed and the next is not.
use std::path::PathBuf;

fn glb(json: &str, bin: &[u8]) -> Vec<u8> {
    let mut j = json.as_bytes().to_vec();
    while j.len() % 4 != 0 { j.push(b' '); }
    let mut b = bin.to_vec();
    while b.len() % 4 != 0 { b.push(0); }
    let total = 12 + 8 + j.len() + 8 + b.len();
    let mut out = Vec::with_capacity(total);
    out.extend_from_slice(&0x4654_6c67u32.to_le_bytes()); // glTF
    out.extend_from_slice(&2u32.to_le_bytes());
    out.extend_from_slice(&(total as u32).to_le_bytes());
    out.extend_from_slice(&(j.len() as u32).to_le_bytes());
    out.extend_from_slice(&0x4e4f_534au32.to_le_bytes()); // JSON
    out.extend_from_slice(&j);
    out.extend_from_slice(&(b.len() as u32).to_le_bytes());
    out.extend_from_slice(&0x004e_4942u32.to_le_bytes()); // BIN\0
    out.extend_from_slice(&b);
    out
}

#[test]
fn multiprimitive_glb_audit_does_not_panic() {
    let json = r#"{"asset":{"version":"2.0"},"bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":36},{"buffer":0,"byteOffset":24,"byteLength":12}],"accessors":[{"bufferView":0,"componentType":5126,"count":2,"type":"VEC3","byteOffset":0},{"bufferView":1,"componentType":5123,"count":6,"type":"SCALAR","byteOffset":0},{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","byteOffset":0}],"meshes":[{"primitives":[{"attributes":{"POSITION":0},"indices":1},{"attributes":{"POSITION":2}}]}]}"#;
    let mut bin = Vec::new();
    for xyz in [[0.0f32, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]] {
        for v in xyz { bin.extend_from_slice(&v.to_le_bytes()); }
    }
    for i in [0u16, 1, 0, 1, 0, 1] { bin.extend_from_slice(&i.to_le_bytes()); }
    let path = openro_rs::config::scratch_root()
        .join(format!("v142-multiprim-regression-{}.glb", std::process::id()));
    std::fs::write(&path, glb(json, &bin)).expect("write regression glb");
    let m = openro_rs::mesh_audit::glb_metrics(&path);
    assert!(m.is_some(), "multi-primitive GLB must still produce metrics");
    let m = m.unwrap();
    assert_eq!(m.triangles, 3, "2 indexed + 1 non-indexed triangles");
    assert_eq!(m.format, "glb");
    std::fs::remove_file(&path).ok();
}
