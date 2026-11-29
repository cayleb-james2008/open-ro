//! OpenRO v1.44.0 - local ROCm Hunyuan3D-2 provider (Subagent A).
//!
//! Evidence-only checks: env discovery, isolated-crop preprocessing, provenance,
//! and unmodified parity-gate wiring. Missing venv / JPEG input must fail closed.

use openro_rs::asset_forge::{
    local_rocm_pipeline_plan, local_rocm_readiness_for, probe_capabilities,
    probe_local_rocm_fresh, sota3d_hf_home, sota3d_python_path, sota3d_root,
    DEFAULT_SOTA3D_PYTHON, DEFAULT_SOTA3D_ROOT, LOCAL_ROCM_MODEL,
    LOCAL_ROCM_PROVENANCE, PARITY_SCRIPT, SOTA_ADAPTER_SCRIPT, SOTA_CAPABILITY_SCHEMA,
};
use openro_rs::config::scratch_root;
use openro_rs::png_io::encode_rgba;
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::Mutex;

static ENV_LOCK: Mutex<()> = Mutex::new(());

fn scratch(label: &str) -> PathBuf {
    let root = scratch_root();
    assert_ne!(root, Path::new("/tmp"), "scratch root must not be /tmp");
    assert!(!root.starts_with("/tmp"));
    let dir = root.join("v144-local-rocm").join(label);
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

/// Deterministic, non-flat hero sheet with a grid and a label: exactly the
/// kind of panel the isolated crop must strip before image-to-3D.
fn hero_sheet(w: u32, h: u32) -> Vec<u8> {
    let mut px = vec![[128u8, 128, 128, 255]; (w * h) as usize];
    for y in 0..h {
        for x in 0..w {
            let n = ((x as i32 * 17 + y as i32 * 31) % 13 - 6) as i8;
            let i = (y * w + x) as usize;
            px[i][0] = (128i32 + n as i32) as u8;
            px[i][1] = (128i32 + n as i32) as u8;
            px[i][2] = (128i32 + n as i32) as u8;
            if x % 64 == 0 || y % 64 == 0 {
                px[i] = [150, 150, 150, 255];
            }
            let dx = x as f64 - w as f64 / 2.0;
            let dy = y as f64 - h as f64 * 0.54;
            if (dx / (w as f64 * 0.20)).powi(2) + (dy / (h as f64 * 0.30)).powi(2) < 1.0 {
                px[i] = [220, 60, 40, 255];
            }
        }
    }
    // A short label in the corner: must not survive the largest-component mask.
    for x in 10..56 {
        for y in 10..16 {
            px[(y * w + x) as usize] = [250, 250, 250, 255];
        }
    }
    encode_rgba(w, h, &px)
}

fn run_adapter(script: &Path, args: &[&str], dir: &Path) -> Value {
    let output = Command::new("python3")
        .arg(script)
        .arg("--")
        .args(args)
        .current_dir(dir)
        .output()
        .expect("run adapter with system python3");
    let text = String::from_utf8_lossy(&output.stdout);
    let line = text
        .lines()
        .find(|line| line.starts_with("SOTA_JSON:"))
        .unwrap_or_else(|| panic!("no SOTA_JSON line; stderr={}", String::from_utf8_lossy(&output.stderr)));
    serde_json::from_str(line.trim_start_matches("SOTA_JSON:")).expect("parse adapter JSON")
}

#[test]
fn rocm_discovery_honours_env_override_and_default() {
    let _guard = ENV_LOCK.lock().unwrap();
    let previous = std::env::var_os("OPENRO_SOTA3D_PYTHON");
    std::env::remove_var("OPENRO_SOTA3D_PYTHON");
    assert_eq!(sota3d_python_path(), PathBuf::from(DEFAULT_SOTA3D_PYTHON));
    assert_eq!(sota3d_root(), PathBuf::from(DEFAULT_SOTA3D_ROOT));
    assert!(!sota3d_hf_home().as_os_str().is_empty());

    let override_path = scratch("env-override").join("missing-python");
    std::env::set_var("OPENRO_SOTA3D_PYTHON", &override_path);
    assert_eq!(sota3d_python_path(), override_path);
    let report = probe_local_rocm_fresh();
    assert_eq!(report["ready"], json!(false), "{report}");
    assert!(report["missing"].as_array().unwrap().iter()
        .any(|m| m.as_str().unwrap_or("").contains("python not found")), "{report}");
    assert_eq!(report["mesh_written"], json!(false));
    match previous {
        Some(v) => std::env::set_var("OPENRO_SOTA3D_PYTHON", v),
        None => std::env::remove_var("OPENRO_SOTA3D_PYTHON"),
    }
}

#[test]
fn missing_venv_fails_closed_never_fabricates_device_or_mesh() {
    let dir = scratch("missing-venv");
    let missing = dir.join("no-such-venv").join("bin").join("python");
    let root = PathBuf::from(DEFAULT_SOTA3D_ROOT);
    let report = local_rocm_readiness_for(&missing, &root, &sota3d_hf_home());
    // Fixed after the planted-bug run proved a missing venv reports ready:false.
    assert_eq!(report["ready"], json!(false), "report={report}");
    assert_eq!(report["mesh_written"], json!(false));
    assert_eq!(report["device"], json!(Value::Null));
    assert_eq!(report["gcn_arch"], json!(Value::Null));
    assert_eq!(report["vram_mb"], json!(0));
    assert!(report["missing"].as_array().unwrap().iter()
        .any(|m| m.as_str().unwrap_or("").contains("python not found")), "{report}");
}

#[test]
fn isolated_front_crop_accepts_png_and_rejects_jpeg() {
    let dir = scratch("crop-contract");
    let script = dir.join("asset_forge_sota3d.py");
    write(&script, SOTA_ADAPTER_SCRIPT.as_bytes());
    let sheet = dir.join("sheet.png");
    write(&sheet, &hero_sheet(512, 512));
    let jpeg = dir.join("sheet.jpg");
    write(&jpeg, &[0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, b'J', b'F', b'I', b'F', 0xFF, 0xD9]);
    let out = dir.join("out");
    let forced_python = dir.join("no-python").to_string_lossy().to_string();
    let forced_root = dir.join("no-root").to_string_lossy().to_string();

    let bad = run_adapter(&script, &[
        "--sheet", jpeg.to_str().unwrap(),
        "--out-dir", out.join("bad").to_str().unwrap(),
        "--python", &forced_python, "--root", &forced_root,
    ], &dir);
    assert_eq!(bad["mesh_written"], json!(false), "{bad}");
    assert_eq!(bad["provenance"], json!(LOCAL_ROCM_PROVENANCE));
    assert!(bad["error"].as_str().unwrap_or("").contains("non-PNG"), "{bad}");

    let good = run_adapter(&script, &[
        "--sheet", sheet.to_str().unwrap(),
        "--out-dir", out.join("good").to_str().unwrap(),
        "--python", &forced_python, "--root", &forced_root,
    ], &dir);
    assert_eq!(good["mesh_written"], json!(false), "{good}");
    assert_eq!(good["textured"], json!(false));
    assert_eq!(good["provenance"], json!(LOCAL_ROCM_PROVENANCE));
    let crops = good["crops_accepted"].as_array().expect("crops accepted");
    assert_eq!(crops.len(), 1, "{good}");
    assert_eq!(crops[0]["file"], json!("front.png"));
    assert!(crops[0]["foreground_pixels"].as_u64().unwrap_or(0) >= 32, "{good}");
    assert!(crops[0]["fill_ratio"].as_f64().unwrap_or(0.0) > 0.12, "{good}");
    assert!(out.join("good").join("crops").join("front.png").is_file());
}

#[test]
fn provenance_and_unmodified_parity_gate_are_wired() {
    let dir = scratch("pipeline-plan");
    let sheet = dir.join("sheet.png");
    write(&sheet, &hero_sheet(256, 256));
    let plan = local_rocm_pipeline_plan(&dir, "hero", "sheet.png", "prop").expect("pipeline plan");
    assert_eq!(plan["provenance"], json!(LOCAL_ROCM_PROVENANCE));
    assert!(plan["adapter_script"].as_str().unwrap().contains(LOCAL_ROCM_PROVENANCE));
    assert_eq!(plan["parity"]["unmodified"], json!(true));
    assert_eq!(plan["parity"]["script"].as_str().unwrap(), PARITY_SCRIPT);
    assert_eq!(plan["parity"]["gate"], json!("evaluate_parity"));
    assert_eq!(plan["parity"]["compare_png"], json!("parity/parity_compare.png"));
    assert_eq!(plan["polish"]["max_triangles"], json!(10000));
    assert_eq!(plan["polish"]["ground"], json!("Y=0"));
    assert_eq!(plan["polish"]["forward"], json!("-Z"));
    let args_text = plan["adapter_args"].to_string();
    for flag in ["--sheet", "--out-dir", "--parity-script", "--polish-script", "--model"] {
        assert!(args_text.contains(flag), "missing {flag}: {args_text}");
    }
    assert!(plan["adapter_output_glb"].as_str().unwrap().ends_with("polished/polished.glb"));
    assert!(PARITY_SCRIPT.contains("PARITY_JSON:"), "parity script must stay unmodified");
}

#[test]
fn capability_report_exposes_live_rocm_readiness_shape() {
    let caps = probe_capabilities();
    assert_eq!(caps["schema"], json!(SOTA_CAPABILITY_SCHEMA));
    let rocm = &caps["local_rocm"];
    assert_eq!(rocm["schema"], json!("openro-local-rocm/v1"));
    assert_eq!(rocm["provider"], json!(LOCAL_ROCM_PROVENANCE));
    assert_eq!(rocm["model"], json!(LOCAL_ROCM_MODEL));
    assert_eq!(rocm["fail_closed"], json!(true));
    assert_eq!(rocm["mesh_written"], json!(false));
    assert!(rocm["missing"].is_array(), "{rocm}");
    assert!(rocm["ready"].is_boolean(), "{rocm}");
    if rocm["ready"].as_bool() == Some(true) {
        assert!(rocm["missing"].as_array().unwrap().is_empty(), "{rocm}");
    } else {
        assert!(!rocm["missing"].as_array().unwrap().is_empty(), "{rocm}");
    }
    // Live probe must expose real GPU facts even while failing closed.
    if sota3d_python_path().is_file() {
        assert!(!rocm["torch"].is_null(), "live probe never ran: {rocm}");
    }
    if !rocm["torch"].is_null() {
        assert_eq!(rocm["gcn_arch"], json!("gfx1151"), "{rocm}");
        assert!(rocm["vram_mb"].as_u64().unwrap_or(0) > 0, "{rocm}");
        assert!(rocm["device"].as_str().unwrap_or("").contains("Radeon"), "{rocm}");
        assert!(!rocm["torch"].as_str().unwrap_or("").is_empty(), "{rocm}");
    }
}
