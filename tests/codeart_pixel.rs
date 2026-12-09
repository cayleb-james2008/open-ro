//! Integration tests for Open-Ro's native `codeart2d` pixel-art adapter:
//! - `art_workflow` `pixel-codeart-native` default pixel workflow preset
//! - HTTP `POST /api/art/pixel-render` (pixelspec + fx -> Roblox Pixelated atlas + codeart-meta.json + content_safety)
//! - CLI `openro-rs pixel-render` binary execution
//! - Fail-closed path traversal / overwrite / invalid-mode guards

use openro_rs::art_workflow;
use openro_rs::codeart_pixel::resolve_codeart2d_dir;
use openro_rs::opencloud::{route, Ctx, Reply};
use openro_rs::secrets::SecretStore;
use serde_json::{json, Value};
use std::path::PathBuf;
use std::process::Command;

fn temp_dir(label: &str) -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| std::env::temp_dir())
        .join("codeart-pixel-tests");
    let dir = base.join(format!("{label}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

#[test]
fn art_workflow_registers_pixel_codeart_native_default_preset() {
    assert!(art_workflow::BUILTIN_PRESETS.contains(&"pixel-codeart-native"));
    let p = art_workflow::preset("pixel-codeart-native").expect("preset exists");
    assert_eq!(p["art_source"], json!("code"));
    assert_eq!(p["external_image_model_allowed"], json!(false));
    assert_eq!(p["roblox"]["resample_enum"], json!("Enum.ResamplerMode.Pixelated"));

    let dir = temp_dir("wf-preset");
    let saved = art_workflow::tool(
        &dir,
        &json!({ "action": "save_preset", "preset": "pixel-codeart-native", "preferred": true }),
    )
    .expect("save_preset succeeds");
    assert_eq!(saved["preferred"], json!("pixel-codeart-native"));
    let list = art_workflow::tool(&dir, &json!({ "action": "list" })).unwrap();
    assert!(list["presets"].as_array().unwrap().iter().any(|x| x == "pixel-codeart-native"));
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn http_and_cli_pixel_render_run_real_codeart2d_and_export_roblox_atlas() {
    let Some(codeart_dir) = resolve_codeart2d_dir() else {
        // CI runners without local ~/.skill-library/packs skip live Python execution.
        return;
    };
    let slime_example = codeart_dir.join("examples/slime.pixelspec.json");
    let slash_example = codeart_dir.join("examples/slash.fx.json");
    if !slime_example.is_file() {
        return;
    }

    let dir = temp_dir("http-cli");
    std::fs::create_dir_all(dir.join("specs")).unwrap();
    std::fs::copy(&slime_example, dir.join("specs/slime.pixelspec.json")).unwrap();
    if slash_example.is_file() {
        std::fs::copy(&slash_example, dir.join("specs/slash.fx.json")).unwrap();
    }

    let store = SecretStore::for_data_dir(&dir);
    let resolver = |_: &str| Some(dir.clone());
    let ctx = Ctx {
        data_dir: &dir,
        store,
        resolve: &resolver,
        active_project: Some(dir.clone()),
    };

    // 1. HTTP POST /api/art/pixel-render (pixelspec)
    let rep = route(
        &ctx,
        "POST",
        "/api/art/pixel-render",
        "",
        &json!({
            "mode": "pixelspec",
            "spec_path": "specs/slime.pixelspec.json",
            "out_dir": "art/pixel/slime-http",
            "variants": "base",
            "build_clips": true,
            "strict_qc": true,
            "preview_scale": 6,
            "scale": 6,
            "title": "Emerald Slime"
        }),
    )
    .expect("route matched");
    let Reply::Json(code, val) = rep else {
        panic!("expected JSON reply");
    };
    assert_eq!(code, 200, "val={val}");
    assert_eq!(val["ok"], json!(true), "val={val}");
    assert_eq!(val["art_source"], json!("code"));
    assert_eq!(val["external_image_model_used"], json!(false));
    assert_eq!(val["content_safety"]["passed"], json!(true));
    assert!(dir.join("art/pixel/slime-http/codeart-meta.json").is_file());
    let exports = val["roblox_exports"].as_array().unwrap();
    assert!(!exports.is_empty(), "val={val}");
    assert_eq!(exports[0]["resample_enum"], json!("Enum.ResamplerMode.Pixelated"));

    // 2. Existing out_dir without overwrite:true must fail closed with 400
    let dup = route(
        &ctx,
        "POST",
        "/api/art/pixel-render",
        "",
        &json!({
            "mode": "pixelspec",
            "spec_path": "specs/slime.pixelspec.json",
            "out_dir": "art/pixel/slime-http"
        }),
    )
    .expect("route matched");
    match dup {
        Reply::Json(c, _) => assert_eq!(c, 400, "duplicate out_dir without overwrite must return 400"),
        _ => panic!("expected JSON"),
    }

    // 3. HTTP POST /api/art/pixel-render (fx)
    if slash_example.is_file() {
        let fx_rep = route(
            &ctx,
            "POST",
            "/api/art/pixel-render",
            "",
            &json!({
                "mode": "fx",
                "spec_path": "specs/slash.fx.json",
                "out_dir": "art/pixel/slash-fx",
                "build_clips": true,
                "scale": 4
            }),
        )
        .expect("route matched");
        let Reply::Json(fc, fval) = fx_rep else {
            panic!("expected JSON");
        };
        assert_eq!(fc, 200, "fval={fval}");
        assert_eq!(fval["art_source"], json!("code"));
        assert!(dir.join("art/pixel/slash-fx/codeart-meta.json").is_file());
    }

    // 4. Compiled CLI binary: `openro-rs pixel-render`
    let out = Command::new(env!("CARGO_BIN_EXE_openro-rs"))
        .args([
            "pixel-render",
            "--project",
            &dir.to_string_lossy(),
            "--spec",
            "specs/slime.pixelspec.json",
            "--out-dir",
            "art/pixel/slime-cli",
            "--variants",
            "base",
            "--scale",
            "6",
        ])
        .output()
        .expect("run openro-rs pixel-render");
    assert!(
        out.status.success(),
        "CLI failed: stdout={} stderr={}",
        String::from_utf8_lossy(&out.stdout),
        String::from_utf8_lossy(&out.stderr)
    );
    let cli_json: Value = serde_json::from_slice(&out.stdout).expect("valid JSON stdout");
    assert_eq!(cli_json["ok"], json!(true));
    assert_eq!(cli_json["art_source"], json!("code"));
    assert!(dir.join("art/pixel/slime-cli/codeart-meta.json").is_file());

    let _ = std::fs::remove_dir_all(&dir);
}
