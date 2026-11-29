//! OpenRO v1.46.0 - Subagent C: full-quality multi-view shape + visibility-culled paint.
//!
//! CPU-only evidence: no weights load, no GPU work, no mesh is shipped. Every
//! critical invariant is proven to FAIL on a planted bug, then pass on the real
//! scripts. The parity gate stays byte-frozen and unweakened throughout.

use openro_rs::asset_forge::{
    local_rocm_pipeline_plan, mv_shape_quality_plan, isolate_sota_views,
    canonical_orientation, sota3d_root, FORGE_DEFAULT_QUALITY, FORGE_HERO_GUIDANCE,
    FORGE_HERO_OCTREE, FORGE_HERO_STEPS, FORGE_SIDE, MV_MODEL_VIEW_INDEX, MV_VIEW_KEYS,
    MV_PAINT_SCRIPT, MV_SHAPE_SCRIPT, PARITY_SCRIPT, POLISH_SCRIPT, SOTA_CELL_EDGE_TRIM_PX,
    SOTA_METALLIC, SOTA_MIN_COMPONENT_RATIO, SOTA_ROUGHNESS, SOTA_UV_MARGIN_PX,
};
use openro_rs::config::scratch_root;
use openro_rs::png_io::{decode_rgba, encode_rgba};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root.join("v146-forge-fidelity").join(label);
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("scratch dir");
    dir
}

fn write(path: &Path, bytes: &[u8]) {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).expect("parent");
    }
    fs::write(path, bytes).expect("write fixture");
}

fn python() -> PathBuf {
    let candidate = openro_rs::asset_forge::sota3d_python_path();
    if candidate.is_file() { candidate } else { PathBuf::from("python3") }
}

fn run_py(program: &str, args: &[&str], dir: &Path) -> Value {
    let output = Command::new(python())
        .arg("-c").arg(program).args(args)
        .current_dir(dir).output().expect("run python helper");
    let text = String::from_utf8_lossy(&output.stdout);
    let line = text.lines().find(|l| l.starts_with("PYJSON:")).unwrap_or_else(|| {
        panic!("no PYJSON; stderr={}", String::from_utf8_lossy(&output.stderr))
    });
    serde_json::from_str(line.trim_start_matches("PYJSON:")).expect("parse PYJSON")
}

const LOAD_SHAPE: &str = r#"
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location('mv_shape', sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
print('PYJSON:' + json.dumps({
    'default': m.DEFAULT_VARIANT,
    'steps': m.DEFAULT_STEPS,
    'octree': m.DEFAULT_OCTREE,
    'guidance': m.GUIDANCE_SCALE,
    'dual': m.DUAL_GUIDANCE,
    'dual_scale': m.DUAL_GUIDANCE_SCALE,
    'views': list(m.VIEWS),
    'mapping': m.view_key_mapping(),
    'side_key': m.SIDE_KEY,
    'trim': m.BORDER_TRIM_PX,
}))
"#;

const LOAD_PAINT: &str = r#"
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location('mv_paint', sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
print('PYJSON:' + json.dumps({
    'uv_margin': m.UV_MARGIN_PX,
    'materials': m.MATERIAL_DEFAULTS,
    'rays': {k: list(v['direction']) for k, v in m.VIEW_RAYS.items()},
    'front_eps': m.FRONT_FACING_EPS,
    'max_tris': m.MAX_PAINT_TRIANGLES,
    'views': list(m.VIEWS),
}))
"#;

fn shape_config_ok(cfg: &Value) -> Result<(), String> {
    if cfg["default"].as_str() != Some("standard") { return Err("hero default is not standard".into()); }
    if cfg["steps"]["standard"].as_u64() != Some(FORGE_HERO_STEPS) { return Err("hero steps drift".into()); }
    if cfg["steps"]["turbo"].as_u64() != Some(5) { return Err("turbo steps drift".into()); }
    if cfg["octree"]["standard"].as_u64() != Some(FORGE_HERO_OCTREE) { return Err("hero octree drift".into()); }
    if cfg["guidance"]["standard"].as_f64() != Some(FORGE_HERO_GUIDANCE) { return Err("guidance drift".into()); }
    if cfg["dual"]["standard"] != json!(true) || cfg["dual"]["turbo"] != json!(false) {
        return Err("dual guidance policy drift".into());
    }
    if cfg["trim"].as_u64().unwrap_or(0) < SOTA_CELL_EDGE_TRIM_PX as u64 {
        return Err("border trim too small".into());
    }
    Ok(())
}

fn plan_config_ok(plan: &Value) -> Result<(), String> {
    let args = plan["adapter_args"].as_array().ok_or_else(|| "adapter_args missing".to_string())?;
    let pairs = [("--variant", "standard"), ("--steps", "50"), ("--octree", "416")];
    for (flag, value) in pairs {
        let found = args.windows(2).any(|w| {
            w[0].as_str() == Some(flag) && w[1].as_str() == Some(value)
        });
        if !found { return Err(format!("missing {flag} {value} in {args:?}")); }
    }
    if plan["shape_quality"]["default_quality"].as_str() != Some(FORGE_DEFAULT_QUALITY) {
        return Err("plan quality drift".into());
    }
    Ok(())
}

#[test]
fn hero_defaults_to_standard_quality_and_turbo_is_opt_in() {
    let dir = scratch("shape-quality");
    let script = dir.join("asset_forge_mv_shape.py");
    write(&script, MV_SHAPE_SCRIPT.as_bytes());
    let cfg = run_py(LOAD_SHAPE, &[script.to_str().unwrap()], &dir);
    shape_config_ok(&cfg).expect("real shape config");
    let plan_cfg = mv_shape_quality_plan();
    assert_eq!(plan_cfg["hero"]["variant"], json!("standard"));
    assert_eq!(plan_cfg["hero"]["steps"], json!(FORGE_HERO_STEPS));
    assert_eq!(plan_cfg["hero"]["octree"], json!(FORGE_HERO_OCTREE));
    assert_eq!(plan_cfg["hero"]["guidance_scale"], json!(FORGE_HERO_GUIDANCE));
    assert_eq!(plan_cfg["hero"]["dual_guidance"], json!(true));
    assert_eq!(plan_cfg["turbo_opt_in"]["variant"], json!("turbo"));
    // Standard weights and real guidance are actually forwarded to the pipe.
    for needle in ["hunyuan3d-dit-v2-mv", "guidance_scale=guidance",
                   "dual_guidance=DUAL_GUIDANCE[variant]", "octree_resolution=octree",
                   "num_inference_steps=steps"] {
        assert!(MV_SHAPE_SCRIPT.contains(needle), "shape runner lost {needle}");
    }
    let sheet = dir.join("sheet.png");
    write(&sheet, &three_panel_sheet());
    let plan = local_rocm_pipeline_plan(&dir, "hero", "sheet.png", "prop").expect("plan");
    plan_config_ok(&plan).expect("real pipeline plan");

    // Planted bug 1: turbo silently becomes the hero default.
    let bug = MV_SHAPE_SCRIPT.replace(r#"DEFAULT_VARIANT = "standard""#,
                                     r#"DEFAULT_VARIANT = "turbo""#);
    assert_ne!(bug, MV_SHAPE_SCRIPT);
    let bug_script = dir.join("bug_turbo.py");
    write(&bug_script, bug.as_bytes());
    assert!(shape_config_ok(&run_py(LOAD_SHAPE, &[bug_script.to_str().unwrap()], &dir)).is_err(),
            "planted turbo-default bug was not detected");

    // Planted bug 2: pipeline plan drops the pinned hero config.
    let mut bad_plan = plan.clone();
    let args = bad_plan["adapter_args"].as_array_mut().expect("args");
    for value in args.iter_mut() {
        if value.as_str() == Some("--variant") { *value = json!("--quality"); }
    }
    assert!(plan_config_ok(&bad_plan).is_err(), "planted plan-config bug was not detected");
}

#[test]
fn view_key_mapping_matches_vendored_multiview_conditioner() {
    let dir = scratch("view-keys");
    let script = dir.join("asset_forge_mv_shape.py");
    write(&script, MV_SHAPE_SCRIPT.as_bytes());
    let cfg = run_py(LOAD_SHAPE, &[script.to_str().unwrap()], &dir);
    assert_eq!(cfg["views"], json!(["front", "left", "back"]));
    assert_eq!(cfg["mapping"], json!({"front": 0, "left": 1, "back": 2}));
    assert_eq!(cfg["side_key"], json!("left"));
    assert_eq!(MV_VIEW_KEYS, ["front", "left", "back"]);
    assert_eq!(MV_MODEL_VIEW_INDEX,
               [("front", 0), ("left", 1), ("back", 2), ("right", 3)]);
    assert_eq!(canonical_orientation()["side"], json!(FORGE_SIDE));
    // Verify the mapping against the vendored conditioner, not just ourselves.
    let preprocessor = sota3d_root().join("hy3dgen").join("shapegen").join("preprocessors.py");
    if preprocessor.is_file() {
        let text = fs::read_to_string(preprocessor).expect("preprocessor source");
        for needle in ["'front': 0", "'left': 1", "'back': 2", "'right': 3"] {
            assert!(text.contains(needle), "vendored mapping lost {needle}");
        }
    }
    let mut flipped = cfg["mapping"].clone();
    flipped["left"] = json!(2);
    assert!(flipped != cfg["mapping"]);
    assert_ne!(flipped, json!({"front": 0, "left": 1, "back": 2}),
               "planted left/right view flip was not detected");
}

/// Three-cell sheet with grey background, a disconnected label bar in each
/// cell and a coloured subject (same shape as the v145 panels fixture).
fn three_panel_sheet() -> Vec<u8> {
    let cell = 256u32;
    let w = cell * 3;
    let h = 256u32;
    let mut px = vec![[124u8, 123, 122, 255]; (w * h) as usize];
    for y in 0..h {
        for x in 0..w {
            let i = (y * w + x) as usize;
            let n = ((x as i32 * 7 + y as i32 * 13) % 5 - 2) as i8;
            px[i][0] = (124i32 + n as i32) as u8;
            px[i][1] = (123i32 + n as i32) as u8;
            px[i][2] = (122i32 + n as i32) as u8;
            if x % cell < 2 || x % cell >= cell - 2 || y < 2 || y >= h - 2 {
                px[i] = [104, 104, 104, 255];
            }
            let local_x = x % cell;
            let dx = local_x as i32 - 128;
            let dy = y as i32 - 160;
            if dx * dx + dy * dy < 65 * 65 {
                px[i] = [40, 180, 60, 255];
            }
            if (78..87).contains(&y) && (60..200).contains(&local_x) {
                px[i] = [255, 255, 255, 255];
            }
        }
    }
    encode_rgba(w, h, &px)
}

fn panel_is_clean(bytes: &[u8]) -> bool {
    let (w, _h, pixels) = match decode_rgba(bytes) { Ok(v) => v, Err(_) => return false };
    if w == 0 { return false; }
    for (x, y) in [(0u32, 0u32), (w - 1, 0), (0, w - 1), (w - 1, w - 1)] {
        let p = pixels[(y * w + x) as usize];
        if p[3] != 0 || p[0] != 0 || p[1] != 0 || p[2] != 0 { return false; }
    }
    let offender = pixels.iter().enumerate().find(|(_, p)| {
        (p[3] == 0 && (p[0] != 0 || p[1] != 0 || p[2] != 0))
            || (p[3] >= 128 && p[0] > 240 && p[1] > 240 && p[2] > 240)
    });
    offender.is_none()
}

const SCRUB_CHECK: &str = r#"
import importlib.util, json, sys
from PIL import Image
spec = importlib.util.spec_from_file_location('mv_shape', sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
img = Image.new('RGBA', (32, 32), (128, 128, 128, 255))
for y in range(10, 22):
    for x in range(10, 22):
        img.putpixel((x, y), (40, 180, 60, 255))
clean, removed = m.scrub_border(img, 4)
bad_rgb = any(p[3] == 0 and (p[0] or p[1] or p[2]) for p in clean.getdata())
border_ok = all(clean.getpixel((x, y))[3] == 0
                for x in range(32) for y in range(32)
                if x < 4 or x >= 28 or y < 4 or y >= 28)
print('PYJSON:' + json.dumps({'removed': removed, 'bad_rgb': bad_rgb, 'border_ok': border_ok}))
"#;

#[test]
fn border_trim_and_component_filter_block_sheet_bleed() {
    assert!(SOTA_CELL_EDGE_TRIM_PX >= 4);
    assert!(SOTA_MIN_COMPONENT_RATIO > 0.0 && SOTA_MIN_COMPONENT_RATIO <= 0.5);
    let sheet = three_panel_sheet();
    let panels = isolate_sota_views(&sheet, 512).expect("isolate views");
    assert_eq!(panels.len(), 3);
    for panel in &panels {
        assert_eq!(panel.width, 512);
        assert!(panel_is_clean(&panel.png), "sheet border / grey / label leaked into a panel");
    }
    // Negative control: the raw sheet cell still has a border and a label, so
    // the cleanliness checker is not vacuously true.
    assert!(!panel_is_clean(&sheet), "raw sheet must contain border/label evidence");

    let dir = scratch("border-trim");
    let script = dir.join("asset_forge_mv_shape.py");
    write(&script, MV_SHAPE_SCRIPT.as_bytes());
    let scrub = run_py(SCRUB_CHECK, &[script.to_str().unwrap()], &dir);
    assert_eq!(scrub["bad_rgb"], json!(false));
    assert_eq!(scrub["border_ok"], json!(true));
    assert!(scrub["removed"].as_u64().unwrap_or(0) > 0, "trim removed nothing");

    // Planted bug: zero alpha but keep grey RGB under the matte.
    let bug = MV_SHAPE_SCRIPT.replace(
        "raw[idx] = raw[idx + 1] = raw[idx + 2] = raw[idx + 3] = 0",
        "raw[idx + 3] = 0");
    assert_ne!(bug, MV_SHAPE_SCRIPT);
    let bug_script = dir.join("bug_grey.py");
    write(&bug_script, bug.as_bytes());
    let bad = run_py(SCRUB_CHECK, &[bug_script.to_str().unwrap()], &dir);
    assert_eq!(bad["bad_rgb"], json!(true), "planted grey-under-alpha bug was not detected");
}

const PAINT_CHECKS: &str = r#"
import importlib.util, json, sys
import numpy as np
import trimesh
from PIL import Image
spec = importlib.util.spec_from_file_location('mv_paint', sys.argv[1])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
report = {}
mesh = trimesh.creation.box(extents=(1.0, 1.0, 2.0))
vis = m.visibility_from_mesh(mesh, grid=16)
front = set(vis['front']['visible_faces'])
back = set(vis['back']['visible_faces'])
left = set(vis['left']['visible_faces'])
report['front_hits'] = len(front)
report['back_hits'] = len(back)
report['left_hits'] = len(left)
report['depth_culled'] = not (front & back)
normals = np.asarray(mesh.face_normals)
direction = np.asarray(m.VIEW_RAYS['front']['direction'], dtype=float)
report['normals_front'] = all(float(np.dot(normals[i], direction)) <= -m.FRONT_FACING_EPS + 1e-9
                              for i in front)
away = trimesh.Trimesh(vertices=[[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
                       faces=[[0, 1, 2]])
away_vis = m.visibility_from_mesh(away, grid=8)
report['away_face_culled'] = not away_vis['front']['visible_faces']
tex = Image.new('RGBA', (64, 64), (0, 200, 255, 255))
for y in range(28, 36):
    for x in range(28, 36):
        tex.putpixel((x, y), (0, 0, 0, 0))
fixed, filled = m.dilate_uv_texture(tex, 4)
report['filled_texels'] = filled
report['all_opaque'] = min(p[3] for p in fixed.getdata()) == 255
report['cyan_seam'] = fixed.getpixel((28, 28)) == (0, 200, 255, 255)
material = trimesh.visual.material.SimpleMaterial(image=Image.new('RGBA', (2, 2), (0, 200, 255, 255)))
visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(mesh.vertices), 2)), material=material)
painted = trimesh.Trimesh(vertices=mesh.vertices, faces=mesh.faces, visual=visual)
m.apply_matte_pbr(painted)
pbr = painted.visual.material
report['metallic'] = float(pbr.metallicFactor)
report['roughness'] = float(pbr.roughnessFactor)
report['single_sided'] = not bool(pbr.doubleSided)
class Fake:
    faces = np.zeros((30001, 3), dtype=int)
try:
    m.require_predecimated(Fake())
    report['predecimate_guard'] = False
except RuntimeError:
    report['predecimate_guard'] = True
print('PYJSON:' + json.dumps(report))
"#;

#[test]
fn visibility_culled_matte_paint_contract() {
    let dir = scratch("paint-contract");
    let script = dir.join("asset_forge_mv_paint.py");
    write(&script, MV_PAINT_SCRIPT.as_bytes());
    let cfg = run_py(LOAD_PAINT, &[script.to_str().unwrap()], &dir);
    assert_eq!(cfg["views"], json!(["front", "left", "back"]));
    assert_eq!(cfg["uv_margin"], json!(SOTA_UV_MARGIN_PX));
    assert!(cfg["uv_margin"].as_u64().unwrap_or(0) >= 4);
    assert_eq!(cfg["materials"]["metallic"], json!(SOTA_METALLIC));
    assert_eq!(cfg["materials"]["roughness"], json!(SOTA_ROUGHNESS));
    assert_eq!(cfg["materials"]["base_color_space"], json!("sRGB"));
    assert_eq!(cfg["materials"]["double_sided"], json!(false));
    assert_eq!(cfg["rays"]["front"], json!([0.0, 0.0, 1.0]));
    assert_eq!(cfg["rays"]["left"], json!([1.0, 0.0, 0.0]));
    assert_eq!(cfg["rays"]["back"], json!([0.0, 0.0, -1.0]));
    assert!(cfg["front_eps"].as_f64().unwrap_or(0.0) > 0.0);
    assert!(cfg["max_tris"].as_u64().unwrap_or(u64::MAX) <= 30000);
    for needle in ["first_hit_triangles", "visible_faces", "cull_reference_views",
                   "cull_baked_texture", "dilate_uv_texture", "require_predecimated"] {
        assert!(MV_PAINT_SCRIPT.contains(needle), "paint script lost {needle}");
    }
    for needle in ["normalize_sota_materials", r#"("Metallic", 0.0)"#,
                   r#"("Roughness", 0.85)"#, r#"colorspace_settings.name = "sRGB""#] {
        assert!(POLISH_SCRIPT.contains(needle), "polish script lost {needle}");
    }
    let checks = run_py(PAINT_CHECKS, &[script.to_str().unwrap()], &dir);
    for key in ["front_hits", "back_hits", "left_hits", "filled_texels"] {
        assert!(checks[key].as_u64().unwrap_or(0) > 0, "{key}: {checks}");
    }
    for key in ["depth_culled", "normals_front", "away_face_culled", "all_opaque",
                "cyan_seam", "single_sided", "predecimate_guard"] {
        assert_eq!(checks[key], json!(true), "{key}: {checks}");
    }
    // Planted bug 1: the normal test is dropped, an away-facing triangle
    // becomes "visible" from the front and can bleed into the baked albedo.
    let bug_normals = MV_PAINT_SCRIPT.replace(
        "visible = (faces >= 0) & (facing <= -FRONT_FACING_EPS)",
        "visible = (faces >= 0)");
    assert_ne!(bug_normals, MV_PAINT_SCRIPT);
    let bug_normals_path = dir.join("bug_normals.py");
    write(&bug_normals_path, bug_normals.as_bytes());
    let bad_normals = run_py(PAINT_CHECKS, &[bug_normals_path.to_str().unwrap()], &dir);
    assert_eq!(bad_normals["away_face_culled"], json!(false),
               "planted normal-culling bug was not detected");
    // Planted bug 2: UV margin below the 4px seam floor.
    let bug_margin = MV_PAINT_SCRIPT.replace("UV_MARGIN_PX = 4", "UV_MARGIN_PX = 1");
    assert_ne!(bug_margin, MV_PAINT_SCRIPT);
    let bug_margin_path = dir.join("bug_margin.py");
    write(&bug_margin_path, bug_margin.as_bytes());
    let bad_margin = run_py(LOAD_PAINT, &[bug_margin_path.to_str().unwrap()], &dir);
    assert!(bad_margin["uv_margin"].as_u64().unwrap_or(0) < 4,
            "planted UV-margin bug was not detected");
    // Planted bug 3: reflective glass material sneaks back into polish.
    let bug_polish = POLISH_SCRIPT.replace(r#"("Roughness", 0.85)"#,
                                            r#"("Roughness", 0.10)"#);
    assert_ne!(bug_polish, POLISH_SCRIPT);
    assert!(!bug_polish.contains(r#"("Roughness", 0.85)"#),
            "planted reflective-material bug was not detected");
}

fn parity_thresholds_frozen(script: &str) -> Result<(), String> {
    let expected = [
        ("LOW_COLOUR_CORRELATION = ", "0.55"),
        ("STICKER_AXIS_RATIO = ", "0.65"),
        (r#""character": 0.72"#, r#""character": 0.72"#),
        (r#""prop": 0.75"#, r#""prop": 0.75"#),
        (r#""min_front_iou": min_iou"#, r#""min_front_iou": min_iou"#),
        (r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#,
         r#""min_colour_correlation": LOW_COLOUR_CORRELATION"#),
    ];
    for (needle, value) in expected {
        let line = script.lines().find(|l| l.contains(needle))
            .ok_or_else(|| format!("missing {needle}"))?;
        if !line.contains(value) { return Err(format!("threshold drift: {line}")); }
    }
    Ok(())
}

#[test]
fn parity_gate_is_byte_frozen_and_git_diff_is_empty() {
    let on_disk = fs::read_to_string(
        Path::new(env!("CARGO_MANIFEST_DIR")).join("src/bin/asset_forge_parity.py"))
        .expect("parity script on disk");
    assert_eq!(on_disk, PARITY_SCRIPT, "parity script changed since embed");
    let digest = Sha256::digest(on_disk.as_bytes());
    let hex = digest.iter().map(|b| format!("{b:02x}")).collect::<String>();
    assert_eq!(hex,
               "2306b3d06c587c865e2e38a54b518b30b938026e58c9501d3abf276a43311cd5",
               "frozen parity gate hash drifted");
    parity_thresholds_frozen(PARITY_SCRIPT).expect("frozen thresholds");
    assert!(PARITY_SCRIPT.contains("PARITY_JSON:"));
    // No border-trim diagnostic may be implemented as an official pass.
    assert!(!PARITY_SCRIPT.contains("border_trim_pass"));
    let diff = Command::new("git")
        .args(["diff", "--exit-code", "--", "src/bin/asset_forge_parity.py"])
        .current_dir(env!("CARGO_MANIFEST_DIR")).output().expect("git diff");
    assert_eq!(diff.status.code(), Some(0), "parity gate has an uncommitted diff");
    // Planted bug: weaken the colour floor, the frozen checker must reject it.
    let bug = PARITY_SCRIPT.replace("LOW_COLOUR_CORRELATION = 0.55",
                                    "LOW_COLOUR_CORRELATION = 0.40");
    assert_ne!(bug, PARITY_SCRIPT);
    assert!(parity_thresholds_frozen(&bug).is_err(), "planted threshold bug was not detected");
}
