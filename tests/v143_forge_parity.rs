//! OpenRO v1.43.0 — uncheatable reference-vs-3D parity gate.
//!
//! Evidence-only controls: a synthetic sticker-on-beveled-box GLB must fail,
//! a silhouette-matched sculpted mesh must pass, blueprint provenance can
//! never approve, and declared SOTA providers must report CapabilityRequired
//! instead of fabricating a mesh.

use openro_rs::agent::Agent;
use openro_rs::asset_forge::{
    ensure_transition, evaluate_parity, handle_forge_action, plan_stage, probe_capabilities,
    probe_provider, probe_sota_provider, AssetProvenance, ForgeManager, ForgeSession,
    ImageTo3dProvider, SotaProviderMetadata, SotaProviderKind, BLOCKOUT_ONLY_REASON,
    DEFAULT_BLENDER,
};
use openro_rs::config::scratch_root;
use openro_rs::model::ModelClient;
use openro_rs::place::LocalPlace;
use openro_rs::png_io::{decode_rgba, encode_rgba};
use openro_rs::server::{serve, Shared};
use serde_json::{json, Value};
use std::fs;
use std::io::{Read, Write};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root.join("v143-forge-parity").join(label);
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

const FIXTURE_SCRIPT: &str = r#"
import math, os, sys
import numpy as np
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asset_forge_parity import render_views, image_topdown, VIEWS

out = sys.argv[sys.argv.index('--') + 1]
os.makedirs(out, exist_ok=True)

def material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    return mat

# NEGATIVE CONTROL: plain axis-aligned box with a single sticker colour.
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=2.0)
box = bpy.context.object
box.name = 'StickerBox'
box.data.materials.append(material('StickerRed', (0.86, 0.18, 0.22)))
bpy.ops.export_scene.gltf(filepath=os.path.join(out, 'box.glb'))

# POSITIVE CONTROL: a genuinely sculpted, high-curvature silhouette.
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=1.0)
body = bpy.context.object
body.name = 'SculptedBody'
for v in body.data.vertices:
    r = 1.0 + 0.18 * math.sin(3.0 * v.co.x) * math.cos(4.0 * v.co.z) + 0.12 * math.sin(5.0 * v.co.y)
    v.co *= r
body.scale = (0.9, 0.65, 1.25)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
body.data.materials.append(material('ArcadeBlue', (0.14, 0.62, 0.84)))
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.45, radius2=0.05, depth=0.7, location=(0.0, 0.0, 1.35))
hat = bpy.context.object
hat.name = 'SculptedHat'
hat.data.materials.append(material('ArcadeGold', (0.97, 0.77, 0.17)))
bpy.ops.export_scene.gltf(filepath=os.path.join(out, 'sculpted.glb'))

# Ground-truth reference sheet rendered from that sculpted mesh. The parity
# gate never sees this script's internals: only the finished PNG and GLBs.
render_dir = os.path.join(out, 'reference_frames')
frames = render_views([body, hat], render_dir, 256)
cell = 256
sheet = np.tile(np.array([128.0 / 255.0] * 3, dtype=np.float32), (cell, cell * 3, 1))
alpha = np.ones((cell, cell * 3, 1), dtype=np.float32)
sheet = np.concatenate([sheet, alpha], axis=2)
for i, view in enumerate(VIEWS):
    sheet[:, i * cell:(i + 1) * cell, :] = image_topdown(frames[view])[:, :, :4]
image = bpy.data.images.new('ReferenceSheet', width=cell * 3, height=cell, alpha=True)
image.pixels.foreach_set(sheet[::-1].ravel())
image.filepath_raw = os.path.join(out, 'sheet.png')
image.file_format = 'PNG'
image.save()
print('FIXTURES_OK')
"#;

fn fixtures(dir: &Path) {
    if !Path::new(DEFAULT_BLENDER).is_file() {
        eprintln!("SKIP: Blender not installed at {DEFAULT_BLENDER}");
        return;
    }
    let script = dir.join("fixtures.py");
    write(&script, FIXTURE_SCRIPT.as_bytes());
    let parity = dir.join("asset_forge_parity.py");
    write(&parity, openro_rs::asset_forge::PARITY_SCRIPT.as_bytes());
    let output = std::process::Command::new(DEFAULT_BLENDER)
        .args([
            "--background", "--factory-startup", "--python-exit-code", "1",
            "--python", script.to_str().unwrap(), "--", dir.to_str().unwrap(),
        ])
        .current_dir(dir)
        .output()
        .expect("run Blender fixture builder");
    let stderr = String::from_utf8_lossy(&output.stderr);
    let log = String::from_utf8_lossy(&output.stdout) + stderr.as_ref();
    assert!(output.status.success(), "fixture builder failed: {log}");
    assert!(log.contains("FIXTURES_OK"), "fixture marker missing: {log}");
    for name in ["box.glb", "sculpted.glb", "sheet.png"] {
        assert!(dir.join(name).is_file(), "fixture {name} missing");
    }
}

fn project_with(dir: &Path, glb_name: &str) -> (PathBuf, String, String) {
    let project = dir.join("project");
    let rel_sheet = format!("{}/sheet.png", openro_rs::asset_forge::FORGE_REL);
    let rel_glb = format!("{}/candidate.glb", openro_rs::asset_forge::FORGE_REL);
    write(&project.join(&rel_sheet), &fs::read(dir.join("sheet.png")).unwrap());
    write(&project.join(&rel_glb), &fs::read(dir.join(glb_name)).unwrap());
    (project, rel_sheet, rel_glb)
}

fn write_qc_session(project: &Path, glb_rel: &str, sheet_rel: &str, parity: Option<Value>) {
    let mut s = ForgeSession::new("v143", "character_sheet");
    s.stage = openro_rs::asset_forge::ForgeStage::Qc;
    s.qc = Some(json!({ "passed": true }));
    s.parity = parity;
    s.sheet_path = Some(sheet_rel.to_string());
    s.polished_path = Some(glb_rel.to_string());
    write(
        &project.join(openro_rs::asset_forge::FORGE_REL).join("v143").join("session.json"),
        serde_json::to_string(&s).unwrap().as_bytes(),
    );
}

#[test]
fn sticker_box_fails_and_sculpted_mesh_passes_the_parity_gate() {
    let dir = scratch("silhouette-controls");
    fixtures(&dir);
    if !dir.join("box.glb").is_file() {
        return; // Blender absent: fixture builder already reported the skip.
    }
    let (project, sheet, glb) = project_with(&dir, "sculpted.glb");
    let good = evaluate_parity(&project, "v143", &sheet, &glb, "character")
        .expect("sculpted parity must run");
    assert_eq!(good["passed"], json!(true), "sculpted mesh must pass: {good}");
    assert!(good["measurements"]["front_iou"].as_f64().unwrap() >= 0.72, "{good}");
    assert!(good["measurements"]["side_iou"].as_f64().unwrap() >= 0.72, "{good}");
    assert!(good["compare_path"].is_string(), "side-by-side compare missing: {good}");
    assert!(project.join(good["compare_path"].as_str().unwrap()).is_file());

    let box_glb = format!("{}/box.glb", openro_rs::asset_forge::FORGE_REL);
    write(&project.join(&box_glb), &fs::read(dir.join("box.glb")).unwrap());
    let bad = evaluate_parity(&project, "v143", &sheet, &box_glb, "character")
        .expect("box parity must run");
    assert_eq!(bad["passed"], json!(false), "sticker box must fail: {bad}");
    let reasons = bad["reasons"].as_array().unwrap().iter()
        .filter_map(Value::as_str).collect::<Vec<_>>().join(" ");
    assert!(reasons.contains("AXIS_ALIGNED_STICKER_BOX") || reasons.contains("AXIS_ALIGNED_BOX_GEOMETRY"), "anti-sticker detector missing: {bad}");
    assert!(reasons.contains("SILHOUETTE_IOU"), "silhouette detector missing: {bad}");
    assert!(bad["measurements"]["curvature"]["axis_aligned_face_ratio"].as_f64().unwrap() > 0.65);
}

#[test]
fn approval_is_hash_bound_and_requires_a_current_parity_verdict() {
    let dir = scratch("approve-hash-binding");
    fixtures(&dir);
    if !dir.join("sculpted.glb").is_file() {
        return;
    }
    let (project, sheet, glb) = project_with(&dir, "sculpted.glb");
    let good = evaluate_parity(&project, "v143", &sheet, &glb, "character").unwrap();
    assert_eq!(good["passed"], json!(true));
    write_qc_session(&project, &glb, &sheet, Some(good.clone()));
    let mut mgr = ForgeManager::new();
    let approved = handle_forge_action(&mut mgr, "approve", &json!({ "asset": "v143" }), &project)
        .expect("matching mesh + verdict must approve");
    assert_eq!(approved["stage"], json!("approved"));
    assert_eq!(approved["parity"]["passed"], json!(true));

    // Planted bug: swap the candidate bytes behind a stale passing verdict.
    // The approve path must re-run parity and refuse, never reuse the verdict.
    let box_glb = format!("{}/box.glb", openro_rs::asset_forge::FORGE_REL);
    write(&project.join(&box_glb), &fs::read(dir.join("box.glb")).unwrap());
    write_qc_session(&project, &box_glb, &sheet, Some(good));
    let mut mgr = ForgeManager::new();
    let err = handle_forge_action(&mut mgr, "approve", &json!({ "asset": "v143" }), &project)
        .expect_err("swapped candidate must not approve");
    assert!(err.contains("parity gate failed"), "hash binding failed: {err}");
}

#[test]
fn blueprint_provenance_cannot_reach_approved_even_with_passing_qc_and_parity() {
    let dir = scratch("blueprint-never-approved");
    fixtures(&dir);
    if !dir.join("sculpted.glb").is_file() {
        return;
    }
    let (project, sheet, glb) = project_with(&dir, "sculpted.glb");
    let good = evaluate_parity(&project, "v143", &sheet, &glb, "character").unwrap();
    write_qc_session(&project, &glb, &sheet, Some(good.clone()));

    let mut session = ForgeSession::new("v143", "character_sheet");
    session.stage = openro_rs::asset_forge::ForgeStage::Qc;
    session.qc = Some(json!({ "passed": true }));
    session.parity = Some(good);
    session.sheet_path = Some(sheet.clone());
    session.polished_path = Some(glb.clone());
    session.mesh_provider = Some("blueprint_blender".to_string());
    session.blueprint_data = Some(json!({ "schema": "openro-asset-forge-blueprint/v1" }));
    assert_eq!(openro_rs::asset_forge::provenance_of(&session), AssetProvenance::BlueprintStickerBox);
    write(
        &project.join(openro_rs::asset_forge::FORGE_REL).join("v143").join("session.json"),
        serde_json::to_string(&session).unwrap().as_bytes(),
    );
    let mut mgr = ForgeManager::new();
    let err = handle_forge_action(&mut mgr, "approve", &json!({ "asset": "v143" }), &project)
        .expect_err("blockout must never approve");
    assert!(err.contains("blockout_only"), "missing structured reason: {err}");
    assert!(err.contains(BLOCKOUT_ONLY_REASON), "{err}");
    assert_eq!(mgr.get("v143").unwrap().stage, openro_rs::asset_forge::ForgeStage::Qc);

    // Stage machine no longer exposes the blueprint -> approved shortcut.
    assert!(ensure_transition(openro_rs::asset_forge::ForgeStage::Blueprint,
        openro_rs::asset_forge::ForgeStage::Approved).is_err());
    assert_eq!(plan_stage(openro_rs::asset_forge::ForgeStage::Blueprint).unwrap(),
        openro_rs::asset_forge::ForgeStage::Parts);
}

#[test]
fn declared_sota_providers_report_capability_required_without_a_mesh() {
    for kind in [
        SotaProviderKind::Hunyuan3d2Rocm,
        SotaProviderKind::TrellisRocm,
        SotaProviderKind::InstantMeshRocm,
        SotaProviderKind::TripoApi,
        SotaProviderKind::MeshyApi,
        SotaProviderKind::HunyuanSpace,
    ] {
        let err = probe_sota_provider(kind).expect_err("no backend is installed on this host");
        assert_eq!(err.provider, <SotaProviderKind as SotaProviderMetadata>::id(&kind));
        assert!(err.missing.iter().any(|m| m.contains("authorization")), "{err}");
        let json = err.to_json();
        assert_eq!(json["code"], json!("CapabilityRequired"));
        assert_eq!(json["mesh_written"], json!(false));
        assert!(err.unlock.contains("OPENRO_SOTA_OWNER_AUTHORIZED"), "{err}");
        assert!(err.to_string().starts_with("CapabilityRequired("));
        let via_legacy = probe_provider(ImageTo3dProvider::parse(kind.id()).unwrap())
            .expect_err("legacy probe must be honest too");
        assert!(via_legacy.contains("CapabilityRequired"), "{via_legacy}");
        assert!(via_legacy.contains(<SotaProviderKind as SotaProviderMetadata>::id(&kind)), "{via_legacy}");
    }
    let local = probe_sota_provider(SotaProviderKind::Hunyuan3d2Rocm).unwrap_err();
    assert!(local.missing.iter().any(|m| m.contains("ROCm PyTorch")), "{local}");
    assert!(local.missing.iter().any(|m| m.contains("stabilityai/TripoSR")), "{local}");
    assert_eq!(openro_rs::asset_forge::ImageTo3dProvider::Hunyuan3d2Rocm.as_str(), "hunyuan3d2-rocm");
}
// ---------------------------------------------------------------------------
// v1.43.0 subagent-A additions: real v1.42 planted bugs, structured probe,
// and the separate HTTP allowlist writer (see harness-squared EXPERIENCE.md).
// ---------------------------------------------------------------------------

fn build_turnaround_from_frames(source: &Path, out_dir: &Path) {
    let mut cells: Vec<(u32, u32, Vec<[u8; 4]>)> = Vec::new();
    for angle in ["000", "090", "180"] {
        let path = source.join("frames").join(format!("angle_{angle}.png"));
        let bytes = fs::read(&path).unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
        let (w, h, px) = decode_rgba(&bytes).expect("decode turntable frame");
        cells.push((w, h, px));
    }
    let height = cells.iter().map(|c| c.1).max().unwrap();
    let width: u32 = cells.iter().map(|c| c.0).sum();
    let mut sheet = vec![[128u8, 128, 128, 255]; (width * height) as usize];
    let mut x_offset = 0u32;
    for (w, h, px) in &cells {
        for y in 0..*h {
            for x in 0..*w {
                sheet[(y * width + x_offset + x) as usize] = px[(y * w + x) as usize];
            }
        }
        x_offset += *w;
    }
    write(&out_dir.join("sheet.png"), &encode_rgba(width, height, &sheet));
    // Isolated clean crop: key the neutral frame background to zero alpha and
    // clear the outer 2 px so no sheet border can leak into parity alignment.
    let (w, h, px) = &cells[0];
    let mut crop = px.clone();
    for p in &mut crop {
        if p[0].abs_diff(128) < 14 && p[1].abs_diff(128) < 14 && p[2].abs_diff(128) < 14 {
            p[3] = 0;
        }
    }
    for y in 0..*h {
        for x in 0..*w {
            if y < 2 || y >= h - 2 || x < 2 || x >= w - 2 {
                crop[(y * w + x) as usize][3] = 0;
            }
        }
    }
    write(&out_dir.join("crop.png"), &encode_rgba(*w, *h, &crop));
}

#[test]
fn v142_sticker_box_glbs_fail_parity_with_concrete_iou_and_box_metrics() {
    let cases = [
        ("giga_chad_v3", "/home/cayleb/Work/projects/steal-a-meme-pack/art/forge/giga_chad_v3/blueprint-blender"),
        ("pepe_v1", "/home/cayleb/Work/projects/steal-a-meme-pack/art/forge/pepe_v1/blueprint-blender"),
    ];
    for (label, raw) in cases {
        let source = Path::new(raw);
        if !source.join("assembled.glb").is_file() {
            eprintln!("SKIP: read-only v1.42 fixture missing: {raw}");
            continue;
        }
        let dir = scratch(&format!("v142-{label}"));
        build_turnaround_from_frames(source, &dir);
        let project = dir.join("project");
        let sheet_rel = format!("{}/sheet.png", openro_rs::asset_forge::FORGE_REL);
        let crop_rel = format!("{}/crop.png", openro_rs::asset_forge::FORGE_REL);
        let glb_rel = format!("{}/assembled.glb", openro_rs::asset_forge::FORGE_REL);
        write(&project.join(&sheet_rel), &fs::read(dir.join("sheet.png")).unwrap());
        write(&project.join(&crop_rel), &fs::read(dir.join("crop.png")).unwrap());
        write(&project.join(&glb_rel), &fs::read(source.join("assembled.glb")).unwrap());
        // Sidecar travels with the candidate: parity must read the builder truth.
        write(
            &project.join(openro_rs::asset_forge::FORGE_REL).join("blueprint-audit.json"),
            &fs::read(source.join("blueprint-audit.json")).unwrap(),
        );
        let verdict = evaluate_parity(&project, label, &sheet_rel, &glb_rel, "character")
            .unwrap_or_else(|e| panic!("{label} parity errored: {e}"));
        let m = &verdict["measurements"];
        eprintln!(
            "V142_NEGATIVE {label}: passed={} front_iou={} side_iou={} axis_ratio={} curvature={} reasons={:?}",
            verdict["passed"], m["front_iou"], m["side_iou"],
            m["curvature"]["axis_aligned_face_ratio"], m["curvature_complexity"], verdict["reasons"],
        );
        assert_eq!(verdict["passed"], json!(false), "{label} sticker box must fail: {verdict}");
        let reasons = verdict["reasons"].as_array().unwrap()
            .iter().filter_map(Value::as_str).collect::<Vec<_>>().join(" | ");
        assert!(reasons.contains("BLOCKOUT_BUILDER_DETECTED"), "{label}: {reasons}");
        // The honest silhouette numbers are recorded even when the box rule fires.
        assert!(m["front_iou"].as_f64().unwrap() > 0.7, "{label}: {m}");
        assert!(m["curvature"]["axis_aligned_face_ratio"].is_number());
        assert!(project.join(verdict["compare_path"].as_str().unwrap()).is_file());
    }
}

#[test]
fn capability_probe_reports_usable_now_false_with_exact_unlock_hints() {
    let caps = probe_capabilities();
    assert_eq!(caps["schema"], json!("openro-sota3d-capability/v1"));
    let providers = caps["providers"].as_array().expect("provider array");
    assert_eq!(providers.len(), 3);
    for id in ["local_neural", "cloud_neural"] {
        let entry = providers.iter().find(|p| p["provider"] == id).unwrap_or_else(|| panic!("missing {id}"));
        assert_eq!(entry["usable_now"], json!(false), "{id} must fail closed on this host: {entry}");
        assert!(entry["unlock_hint"].as_str().unwrap().contains("OPENRO_SOTA_"), "{entry}");
        assert!(!entry["missing"].as_array().unwrap().is_empty(), "{entry}");
        assert_eq!(entry["mesh_written"], json!(false));
    }
    let blender = providers.iter().find(|p| p["provider"] == "hard_surface_blender").unwrap();
    assert!(blender["reason"].as_str().unwrap().contains("structured props only"));
    assert_eq!(caps["any_neural_usable_now"], json!(false));
    assert_eq!(caps["fail_closed"], json!(true));
    let text = caps.to_string();
    assert!(!text.contains("sk-") && !text.contains("AIza"), "credential leaked: {text}");

    let dir = scratch("sota-action");
    let mut mgr = ForgeManager::new();
    let probe = handle_forge_action(&mut mgr, "sota3d", &json!({ "asset": "probe" }), &dir)
        .expect("probe action must be callable");
    assert!(probe["capabilities"]["providers"].is_array(), "{probe}");
    assert_eq!(probe["mesh_written"], json!(false));
    let err = handle_forge_action(
        &mut mgr, "sota3d", &json!({ "asset": "probe", "provider": "local_neural" }), &dir,
    ).expect_err("generation must fail closed while capability is absent");
    assert!(err.contains("CapabilityRequired"), "{err}");
    assert!(err.contains("OPENRO_SOTA_TORCH_PYTHON"), "{err}");
}

static HTTP_SEQ: AtomicU64 = AtomicU64::new(1);

fn start_forge_server(data_dir: PathBuf) -> u16 {
    let listener = TcpListener::bind(("127.0.0.1", 0)).expect("bind loopback");
    let port = listener.local_addr().unwrap().port();
    let agent = Agent::with_local_place(
        ModelClient::new("http://127.0.0.1:9/v1".into(), "stub-model".into(), None),
        LocalPlace::in_memory("V143ForgeAllowlist".into()),
    );
    let shared = Shared::with_data_dir(Some(agent), "V143ForgeAllowlist".to_string(), data_dir);
    std::thread::spawn(move || {
        let _ = serve(listener, shared);
    });
    port
}

fn forge_api(port: u16, path: &str, body: Value) -> (u16, Value) {
    let mut stream = std::net::TcpStream::connect(("127.0.0.1", port)).expect("connect");
    let payload = body.to_string();
    let req = format!(
        "POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{payload}",
        payload.len()
    );
    stream.write_all(req.as_bytes()).expect("write request");
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).expect("read response");
    let split = raw.windows(4).position(|w| w == b"\r\n\r\n").expect("header separator");
    let status = String::from_utf8_lossy(&raw[..split])
        .lines().next().and_then(|l| l.split_whitespace().nth(1))
        .and_then(|s| s.parse::<u16>().ok()).unwrap_or(0);
    let value = serde_json::from_slice(&raw[split + 4..])
        .unwrap_or_else(|_| json!({ "raw": String::from_utf8_lossy(&raw[split + 4..]) }));
    (status, value)
}

#[test]
fn http_allowlist_reaches_parity_gate_and_sota3d_actions() {
    let n = HTTP_SEQ.fetch_add(1, Ordering::SeqCst);
    let data = scratch_root().join("v143-allowlist").join(format!("{}-{}", std::process::id(), n));
    let _ = fs::remove_dir_all(&data);
    fs::create_dir_all(data.join("projects/v143probe")).expect("project dir");
    let port = start_forge_server(data);
    let base = "/api/projects/v143probe/assets/forge";

    let (status, body) = forge_api(port, &format!("{base}/sota3d"), json!({ "asset": "probe" }));
    assert_eq!(status, 200, "forge/sota3d must not 404: {body}");
    assert_eq!(body["ok"], json!(true));
    assert!(body["capabilities"]["providers"].is_array(), "{body}");

    let (status, body) = forge_api(port, &format!("{base}/parity_gate"), json!({ "asset": "probe" }));
    assert_eq!(status, 400, "parity gate must report a concrete precondition: {body}");
    let error = body["error"].as_str().unwrap_or_default();
    assert!(!error.contains("not found"), "route fell through: {error}");
    assert!(error.contains("parity gate needs"), "{error}");

    let (status, _) = forge_api(port, &format!("{base}/not_an_action"), json!({}));
    assert_eq!(status, 404, "unknown action must still be rejected by the route");
}
#[test]
fn approve_refuses_explicit_blockout_marker_and_blueprint_is_never_default() {
    use openro_rs::asset_forge::{
        default_backend, is_blockout_only_builder, is_experimental_backend, ForgeStage,
    };
    assert_eq!(default_backend(), "sota3d_neural");
    for builder in ["blueprint_blender", "character_blueprint_blender", "prop_blueprint_blender"] {
        assert!(is_blockout_only_builder(builder));
        assert!(is_experimental_backend(builder));
    }
    let project = scratch("approve-blockout-marker");
    let dir = project.join(openro_rs::asset_forge::FORGE_REL).join("blockout");
    std::fs::create_dir_all(&dir).expect("forge dir");
    let mut session = ForgeSession::new("blockout", "character_sheet");
    session.stage = ForgeStage::Qc;
    session.qc = Some(json!({ "passed": true }));
    session.parts_data = Some(json!({ "blockout_only": true, "builder": "blueprint_blender" }));
    write(
        &dir.join("session.json"),
        serde_json::to_string(&session).unwrap().as_bytes(),
    );
    let mut mgr = ForgeManager::new();
    let err = handle_forge_action(&mut mgr, "approve", &json!({ "asset": "blockout" }), &project)
        .expect_err("explicit blockout marker must block approval");
    assert!(err.contains("blockout_only"), "{err}");
    assert_eq!(mgr.get("blockout").unwrap().stage, ForgeStage::Qc);
}


