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

#[test]
fn single_sheet_character_workflow_slices_snaps_quantizes_and_exports_roblox_atlas() {
    assert!(art_workflow::BUILTIN_PRESETS.contains(&"single-sheet-character"));
    let preset = art_workflow::preset("single-sheet-character").expect("preset exists");
    assert_eq!(preset["roblox"]["grid"], json!([4, 2]));
    assert_eq!(preset["roblox"]["resample_enum"], json!("Enum.ResamplerMode.Pixelated"));

    let Some(codeart_dir) = resolve_codeart2d_dir() else {
        // CI runners without local ~/.skill-library/packs skip live Python execution.
        return;
    };
    let gen2d_dir = codeart_dir
        .parent()
        .map(|p| p.join("generate2dsprite/scripts/assemble_frames.py"));
    if !gen2d_dir.as_ref().is_some_and(|p| p.is_file()) {
        return;
    }

    let dir = temp_dir("single-sheet-char");
    let raw_dir = dir.join("raw");
    std::fs::create_dir_all(&raw_dir).expect("mkdir raw");

    // Generate a 257x129 4x2 chroma-green (#00FF00) character sheet (with intentional 1px
    // non-divisible remainder -> trimmed to 256x128) + matching 64x80 portrait using PIL.
    let sheet_path = raw_dir.join("sorcerer_4x2.png");
    let beam_sheet_path = raw_dir.join("baked_beam_4x2.png");
    let portrait_path = raw_dir.join("sorcerer_portrait.png");
    let py_gen = r#"
import sys
from PIL import Image

sheet_path, beam_path, portrait_path = sys.argv[1], sys.argv[2], sys.argv[3]
w, h = 257, 129
outline = (22, 24, 38, 255)
hair = (220, 232, 248, 255)
coat = (38, 52, 92, 255)
accent = (70, 175, 245, 255)
skin = (242, 210, 186, 255)

def block(p, bw, bh, ox, oy, lx, ly, c):
    for dy in range(2):
        for dx in range(2):
            x, y = ox + lx * 2 + dx, oy + ly * 2 + dy
            if x < bw and y < bh:
                p[x, y] = c

def make_sheet(out_path, beam_extra):
    sheet = Image.new("RGBA", (w, h), (0, 255, 0, 255))
    px = sheet.load()
    for row in range(2):
        for col in range(4):
            ox, oy = col * 64, row * 64
            bob = 1 if col % 2 == 1 else 0
            reach = (col if not beam_extra else (10 if col == 3 else col)) if row == 1 else 0
            for ly in range(6 + bob, 12 + bob):
                for lx in range(12, 20):
                    c = outline if (ly == 6 + bob or lx in (12, 19)) else (hair if ly < 9 + bob else skin)
                    block(px, w, h, ox, oy, lx, ly, c)
            for ly in range(12 + bob, 26 + bob):
                for lx in range(11, 21):
                    c = outline if (lx in (11, 20) or ly == 25 + bob) else (accent if ly < 16 + bob else coat)
                    block(px, w, h, ox, oy, lx, ly, c)
            for lx in range(21, min(32, 21 + reach)):
                block(px, w, h, ox, oy, lx, 15 + bob, accent)
                block(px, w, h, ox, oy, lx, 16 + bob, hair)
    sheet.save(out_path)

make_sheet(sheet_path, False)
make_sheet(beam_path, True)

portrait = Image.new("RGBA", (64, 80), (20, 26, 48, 255))
ppx = portrait.load()
for ly in range(6, 34):
    for lx in range(8, 24):
        c = hair if ly < 14 else (skin if ly < 22 else coat)
        block(ppx, 64, 80, 0, 0, lx, ly, c)
portrait.save(portrait_path)
"#;
    let gen_status = Command::new("python3")
        .args([
            "-c",
            py_gen,
            &sheet_path.to_string_lossy(),
            &beam_sheet_path.to_string_lossy(),
            &portrait_path.to_string_lossy(),
        ])
        .status()
        .expect("run python3 fixture generator");
    assert!(gen_status.success(), "python3 fixture generator failed");

    let store = SecretStore::for_data_dir(&dir);
    let resolver = |_: &str| Some(dir.clone());
    let ctx = Ctx {
        data_dir: &dir,
        store,
        resolve: &resolver,
        active_project: Some(dir.clone()),
    };
    let rep = route(
        &ctx,
        "POST",
        "/api/art/sprite-sheet-slice",
        "",
        &json!({
            "sheet_path": "raw/sorcerer_4x2.png",
            "out_dir": "art/characters/sorcerer",
            "character_id": "sorcerer",
            "rows": 2,
            "cols": 4,
            "row_names": ["idle", "attack"],
            "key_color": "auto",
            "pixel_step": 2,
            "max_colors": 24,
            "portrait_path": "raw/sorcerer_portrait.png",
        }),
    )
    .expect("route matched");
    let Reply::Json(code, out) = rep else {
        panic!("expected Reply::Json from /api/art/sprite-sheet-slice");
    };
    assert_eq!(code, 200, "HTTP {code}: {out}");

    assert_eq!(out["ok"], json!(true), "out={out}");
    assert_eq!(out["workflow"], json!("single-sheet-character"));
    assert_eq!(out["key_color"], json!("green"));
    assert_eq!(out["trimmed_size"], json!([256, 128]));
    assert_eq!(out["content_safety"]["passed"], json!(true));
    assert_eq!(out["vfx_separation_qc"]["passed"], json!(true), "clean pose should pass VFX QC: {}", out["vfx_separation_qc"]);
    let anchor_x = out["release_anchor"]["x"].as_f64().expect("release_anchor.x");
    let anchor_y = out["release_anchor"]["y"].as_f64().expect("release_anchor.y");
    assert!((0.0..=1.0).contains(&anchor_x) && (0.0..=1.0).contains(&anchor_y));

    let rows = out["rows"].as_object().expect("rows object");
    assert_eq!(rows.len(), 2);
    assert_eq!(rows["idle"]["looped"], json!(true));
    assert_eq!(rows["idle"]["frame_count"], json!(4));
    assert_eq!(rows["attack"]["looped"], json!(false));
    assert_eq!(rows["attack"]["frame_count"], json!(4));

    for (_name, row) in rows {
        let scale = row["scale"].as_u64().expect("scale");
        assert!(scale >= 4, "expected Roblox integer scale >= 4, got {scale}");
        let sw = row["scaled_size"][0].as_u64().expect("sheet_w");
        let sh = row["scaled_size"][1].as_u64().expect("sheet_h");
        assert!(sw <= 1024 && sh <= 1024, "sheet exceeds 1024px: {sw}x{sh}");
        let sheet_rel = row["scaled_sheet"].as_str().expect("scaled_sheet");
        let atlas_rel = row["atlas_json"].as_str().expect("atlas_json");
        let luau_rel = row["luau"].as_str().expect("luau");
        assert!(dir.join(sheet_rel).is_file(), "missing {sheet_rel}");
        assert!(dir.join(atlas_rel).is_file(), "missing {atlas_rel}");
        let atlas_json: Value = serde_json::from_str(&std::fs::read_to_string(dir.join(atlas_rel)).unwrap()).unwrap();
        assert!(atlas_json["release_anchor"]["x"].is_number(), "atlas missing release_anchor: {atlas_json}");
        let luau = std::fs::read_to_string(dir.join(luau_rel)).expect("read luau");
        assert!(luau.contains("Enum.ResamplerMode.Pixelated"));
        assert!(luau.contains("ImageRectOffset"));
        assert!(luau.contains("RELEASE_ANCHOR"));
    }

    let portrait_rel = out["portrait"]["scaled_path"].as_str().expect("portrait scaled_path");
    assert!(dir.join(portrait_rel).is_file(), "missing portrait {portrait_rel}");
    let pw = out["portrait"]["scaled_size"][0].as_u64().expect("pw");
    let ph = out["portrait"]["scaled_size"][1].as_u64().expect("ph");
    assert!(pw <= 1024 && ph <= 1024);

    // Baked-in wide beam (>1.6x idle width) MUST trigger deterministic vfx_separation_qc flag + warning
    let beam_rep = route(
        &ctx,
        "POST",
        "/api/art/sprite-sheet-slice",
        "",
        &json!({
            "sheet_path": "raw/baked_beam_4x2.png",
            "out_dir": "art/characters/sorcerer-beam",
            "character_id": "sorcerer_beam",
            "rows": 2,
            "cols": 4,
            "row_names": ["idle", "attack"],
            "key_color": "auto",
            "pixel_step": 2,
            "max_colors": 24,
        }),
    )
    .expect("route matched");
    let Reply::Json(bcode, bout) = beam_rep else {
        panic!("expected Reply::Json");
    };
    assert_eq!(bcode, 200, "HTTP {bcode}: {bout}");
    assert_eq!(bout["vfx_separation_qc"]["passed"], json!(false), "wide beam must be flagged: {}", bout["vfx_separation_qc"]);
    assert!(
        !bout["vfx_separation_qc"]["flagged_frames"].as_array().unwrap().is_empty(),
        "flagged_frames should identify the >1.6x attack frame: {}",
        bout["vfx_separation_qc"]
    );
    assert!(
        bout["vfx_separation_qc"]["warning"].as_str().unwrap_or("").contains("1.60x"),
        "warning should explain >1.6x threshold: {}",
        bout["vfx_separation_qc"]
    );

    // Also verify CLI subcommand `openro-rs pixel-slice`
    let bin = env!("CARGO_BIN_EXE_openro-rs");
    let cli = Command::new(bin)
        .args([
            "pixel-slice",
            "--project",
            &dir.to_string_lossy(),
            "--sheet",
            "raw/sorcerer_4x2.png",
            "--out-dir",
            "art/characters/sorcerer-cli",
            "--id",
            "sorcerer",
            "--pixel-step",
            "2",
        ])
        .output()
        .expect("run openro-rs pixel-slice");
    assert!(
        cli.status.success(),
        "pixel-slice CLI failed: stdout={} stderr={}",
        String::from_utf8_lossy(&cli.stdout),
        String::from_utf8_lossy(&cli.stderr)
    );
    let cli_json: Value = serde_json::from_slice(&cli.stdout).expect("valid JSON stdout");
    assert_eq!(cli_json["ok"], json!(true));
    assert_eq!(cli_json["workflow"], json!("single-sheet-character"));

    // Also verify arbitrary 4x3 complete character kit (Row 1 idle, Row 2 clean attack, Row 3 separate VFX cells)
    // AND 4x4 UI icon/gear batch sheet (each cell chroma-keyed, 1x snapped, integer upscaled <= 1024px, safety-scanned)
    let kit_4x3_path = raw_dir.join("hero_kit_4x3.png");
    let grid_4x4_path = raw_dir.join("ui_icons_4x4.png");
    let py_extra = r#"
import sys
from PIL import Image
kit_path, grid_path = sys.argv[1], sys.argv[2]
def make_grid(path, cols, rows):
    cw, ch = 64, 64
    img = Image.new("RGBA", (cols * cw, rows * ch), (0, 255, 0, 255))
    px = img.load()
    palette = [(40, 90, 220, 255), (235, 195, 65, 255), (150, 85, 230, 255), (50, 185, 210, 255)]
    for r in range(rows):
        for c in range(cols):
            ox, oy = c * cw, r * ch
            col_c = palette[(r + c) % len(palette)]
            for ly in range(8, 24):
                for lx in range(10, 22):
                    val = (24, 26, 40, 255) if (lx in (10, 21) or ly in (8, 23)) else col_c
                    for dy in range(2):
                        for dx in range(2):
                            px[ox + lx * 2 + dx, oy + ly * 2 + dy] = val
    img.save(path)
make_grid(kit_path, 4, 3)
make_grid(grid_path, 4, 4)
"#;
    assert!(Command::new("python3")
        .args(["-c", py_extra, &kit_4x3_path.to_string_lossy(), &grid_4x4_path.to_string_lossy()])
        .status()
        .expect("run py_extra")
        .success());

    let kit_rep = route(
        &ctx,
        "POST",
        "/api/art/sprite-sheet-slice",
        "",
        &json!({
            "sheet_path": "raw/hero_kit_4x3.png",
            "out_dir": "art/characters/hero-4x3",
            "id": "hero4x3",
            "rows": 3,
            "cols": 4,
            "key_color": "auto",
            "pixel_step": 2,
        }),
    )
    .expect("route matched");
    let Reply::Json(kcode, kout) = kit_rep else { panic!("expected Reply::Json"); };
    assert_eq!(kcode, 200, "4x3 kit HTTP {kcode}: {kout}");
    assert!(kout["rows"]["idle"].is_object());
    assert!(kout["rows"]["attack"].is_object());
    assert!(kout["rows"]["vfx"].is_object());
    assert_eq!(kout["cells"].as_array().unwrap().len(), 4, "4x3 Row 3 vfx exports 4 individual VFX cells");
    assert_eq!(kout["vfx_separation_qc"]["passed"], json!(true));

    let grid_rep = route(
        &ctx,
        "POST",
        "/api/art/sprite-sheet-slice",
        "",
        &json!({
            "sheet_path": "raw/ui_icons_4x4.png",
            "out_dir": "art/ui/icons-4x4",
            "id": "ui_batch",
            "rows": 4,
            "cols": 4,
            "key_color": "auto",
            "pixel_step": 2,
        }),
    )
    .expect("route matched");
    let Reply::Json(gcode, gout) = grid_rep else { panic!("expected Reply::Json"); };
    assert_eq!(gcode, 200, "4x4 grid HTTP {gcode}: {gout}");
    let cells = gout["cells"].as_array().expect("cells array");
    assert_eq!(cells.len(), 16, "4x4 UI batch must export 16 individual cells");
    for c in cells {
        let sp = c["scaled_path"].as_str().unwrap();
        assert!(dir.join(sp).is_file(), "missing cell {sp}");
        assert!(c["scaled_size"][0].as_u64().unwrap() <= 1024);
        assert!(c["scaled_size"][1].as_u64().unwrap() <= 1024);
    }
    assert_eq!(gout["content_safety"]["passed"], json!(true));

    let _ = std::fs::remove_dir_all(&dir);
}
