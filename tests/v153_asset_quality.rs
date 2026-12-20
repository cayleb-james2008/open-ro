//! Blender polish quality checks.

#[test]
fn polish_script_cleans_bowtie_fin_debris_and_repairs_small_holes() {
    use openro_rs::asset_forge::POLISH_SCRIPT;
    assert!(POLISH_SCRIPT.contains("debris_faces"), "bowtie fin debris pruning missing");
    assert!(POLISH_SCRIPT.contains("v.link_edges"), "vertex-walk boundary loop finder missing");

    let blender = std::path::Path::new("/usr/bin/blender");
    if !blender.is_file() {
        return;
    }
    let dir = std::path::PathBuf::from(env!("CARGO_TARGET_TMPDIR"))
        .join(format!("v153-polish-bowtie-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    let script_path = dir.join("asset_forge_polish.py");
    std::fs::write(&script_path, POLISH_SCRIPT).unwrap();

    let obj_path = dir.join("bowtie_sphere.obj");
    let py_make = r#"import bpy, bmesh, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0)
obj = bpy.context.active_object
bm = bmesh.new()
bm.from_mesh(obj.data)
bm.edges.ensure_lookup_table()
e = bm.edges[0]
v_extra = bm.verts.new((e.verts[0].co + e.verts[1].co) * 0.5 + e.verts[0].normal * 0.05)
bm.faces.new((e.verts[0], e.verts[1], v_extra))
bm.to_mesh(obj.data)
bm.free()
bpy.ops.wm.obj_export(filepath=sys.argv[-1])
"#;
    let mk_status = std::process::Command::new(blender)
        .args(["--background", "--python-exit-code", "1", "--python-expr", py_make, "--", obj_path.to_str().unwrap()])
        .output()
        .expect("run blender to build bowtie test mesh");
    assert!(mk_status.status.success(), "make mesh failed: {}", String::from_utf8_lossy(&mk_status.stderr));

    let out_dir = dir.join("out");
    let run = std::process::Command::new(blender)
        .args([
            "--background",
            "--python-exit-code",
            "1",
            "--python",
            script_path.to_str().unwrap(),
            "--",
            obj_path.to_str().unwrap(),
            out_dir.to_str().unwrap(),
            "2.0",
            "128",
            "0,180",
            "--require-manifold",
            "--kind",
            "character",
        ])
        .output()
        .expect("run asset_forge_polish.py");
    let stdout = String::from_utf8_lossy(&run.stdout);
    assert!(run.status.success(), "polish failed:\n{stdout}\n{}", String::from_utf8_lossy(&run.stderr));
    assert!(stdout.contains("ASSET_FORGE_POLISH_OK"), "{stdout}");
    let audit: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(out_dir.join("polish-audit.json")).unwrap()).unwrap();
    assert_eq!(audit["non_manifold_edges_after"], serde_json::json!(0), "{audit}");
    let _ = std::fs::remove_dir_all(&dir);
}
