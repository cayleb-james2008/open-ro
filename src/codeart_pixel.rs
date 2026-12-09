//! Thin Open-Ro adapter over the installed `codeart2d` + `generate2dsprite` (`0x0funky/agent-sprite-forge`)
//! scripts for 100% zero-external-image-model in-game pixel art:
//!
//! 1. Runs the real `codeart2d` scripts (`render_pixelspec.py`, `rig_animate.py`, `fx_build.py`,
//!    `autotile_build.py`, `parallax_build.py`, `svg_render.py`, `layout_build.py`, `ambient_bake.py`,
//!    `pixel_qa.py`) from the installed skill pack.
//! 2. Verifies and preserves `codeart-meta.json` (`"art_source": "code"`) and its QA envelope verbatim.
//! 3. Pipes built `animation-clips.json` bundles through `generate2dsprite/scripts/export_engine.py`
//!    (`--target aseprite-json --sampling nearest --padding 0 --extrude 0`) -> Open-Ro's integer
//!    nearest-neighbor `pixel_scale` (`4x..=8x`, clamped `<= 1024px`) -> Open-Ro's Roblox
//!    `ImageRectOffset`/`ImageRectSize` + `Enum.ResamplerMode.Pixelated` `roblox_atlas` adapter.
//! 4. Automatically runs `crate::content_safety::scan_pixel_art` across all rendered PNGs (zero IP filters).

use crate::opencloud::safe_rel;
use serde_json::{json, Map, Value};
use std::path::{Path, PathBuf};
use std::process::Stdio;

const ROBLOX_MAX_DIM: u32 = 1024;
const ROBLOX_MIN_SCALE: u32 = 4;
const ROBLOX_MAX_SCALE: u32 = 8;

/// Locate the installed `codeart2d` skill directory (`0x0funky/agent-sprite-forge`).
pub fn resolve_codeart2d_dir() -> Option<PathBuf> {
    if let Ok(raw) = std::env::var("OPENRO_CODEART2D_DIR") {
        let p = PathBuf::from(raw.trim());
        if p.join("SKILL.md").is_file() && p.join("scripts/render_pixelspec.py").is_file() {
            return Some(p);
        }
        if p.join("skills/codeart2d/scripts/render_pixelspec.py").is_file() {
            return Some(p.join("skills/codeart2d"));
        }
        if p.join("codeart2d/scripts/render_pixelspec.py").is_file() {
            return Some(p.join("codeart2d"));
        }
    }
    if let Some(sprite_dir) = crate::art_workflow::resolve_generate2dsprite_dir() {
        if let Some(parent) = sprite_dir.parent() {
            let sibling = parent.join("codeart2d");
            if sibling.join("scripts/render_pixelspec.py").is_file() {
                return Some(sibling);
            }
        }
    }
    if let Some(home) = crate::tool_adapters::user_home_dir() {
        for cand in [
            home.join(".skill-library/packs/agent-sprite-forge/codeart2d"),
            home.join(".agents/skills/codeart2d"),
            home.join(".claude/skills/codeart2d"),
            home.join(".codex/skills/codeart2d"),
        ] {
            if cand.join("scripts/render_pixelspec.py").is_file() {
                return Some(cand);
            }
        }
    }
    None
}

fn resolve_export_engine_script(codeart_dir: &Path) -> Option<PathBuf> {
    if let Some(parent) = codeart_dir.parent() {
        let sib = parent.join("generate2dsprite/scripts/export_engine.py");
        if sib.is_file() {
            return Some(sib);
        }
    }
    crate::art_workflow::resolve_generate2dsprite_dir()
        .map(|d| d.join("scripts/export_engine.py"))
        .filter(|p| p.is_file())
}

fn run_python_script(cwd: &Path, script: &Path, args: &[String]) -> Result<(i32, String, String), String> {
    let mut cmd = crate::spawn::host("python3");
    cmd.current_dir(cwd)
        .env("PYTHONUTF8", "1")
        .arg(script)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    let output = cmd
        .output()
        .map_err(|e| format!("failed to run {}: {e}", script.display()))?;
    let code = output.status.code().unwrap_or(-1);
    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
    Ok((code, stdout, stderr))
}

fn parse_last_json_line(stdout: &str) -> Option<Value> {
    for line in stdout.lines().rev() {
        let t = line.trim();
        if t.starts_with('{') && t.ends_with('}') {
            if let Ok(v) = serde_json::from_str::<Value>(t) {
                return Some(v);
            }
        }
    }
    serde_json::from_str::<Value>(stdout.trim()).ok()
}

fn collect_files_matching(dir: &Path, pred: impl Fn(&Path) -> bool) -> Vec<PathBuf> {
    let mut out = Vec::new();
    let mut stack = vec![dir.to_path_buf()];
    while let Some(cur) = stack.pop() {
        let Ok(rd) = std::fs::read_dir(&cur) else {
            continue;
        };
        for entry in rd.flatten() {
            let p = entry.path();
            if p.is_dir() {
                stack.push(p);
            } else if p.is_file() && pred(&p) {
                out.push(p);
            }
        }
    }
    out.sort();
    out
}

fn rel_str(root: &Path, abs: &Path) -> String {
    abs.strip_prefix(root)
        .unwrap_or(abs)
        .to_string_lossy()
        .replace('\\', "/")
}

fn choose_roblox_scale(requested: Option<u32>, width: u32, height: u32) -> u32 {
    let max_fit = (ROBLOX_MAX_DIM / width.max(1))
        .min(ROBLOX_MAX_DIM / height.max(1))
        .max(1);
    match requested {
        Some(r) => r.clamp(1, 16).min(max_fit).max(1),
        None => max_fit.clamp(1, ROBLOX_MAX_SCALE),
    }
}

fn nearest_scale_png_file(src: &Path, dst: &Path, scale: u32) -> Result<(u32, u32), String> {
    let bytes = std::fs::read(src).map_err(|e| format!("read {}: {e}", src.display()))?;
    let (w, h, _, px) = crate::image_ops::decode_png_rgba_pure(&bytes)
        .map_err(|e| format!("decode {}: {e}", src.display()))?;
    let s = scale.max(1);
    let sw = w * s;
    let sh = h * s;
    let out_bytes = if s == 1 {
        bytes
    } else {
        let mut up = vec![[0u8; 4]; (sw * sh) as usize];
        for y in 0..h {
            for x in 0..w {
                let c = px[(y * w + x) as usize];
                if c[3] == 0 {
                    continue;
                }
                for dy in 0..s {
                    let row = ((y * s + dy) * sw + x * s) as usize;
                    for dx in 0..s {
                        up[row + dx as usize] = c;
                    }
                }
            }
        }
        crate::png_io::encode_rgba(sw, sh, &up)
    };
    std::fs::write(dst, out_bytes).map_err(|e| format!("write {}: {e}", dst.display()))?;
    Ok((sw, sh))
}

fn build_roblox_atlas_any_scale(
    ase_val: &Value,
    scale: u32,
    title: &str,
) -> Result<Value, String> {
    if (ROBLOX_MIN_SCALE..=ROBLOX_MAX_SCALE).contains(&scale) {
        return crate::art_workflow::build_roblox_atlas_from_aseprite_json(
            ase_val,
            Some(scale),
            Some(title),
        );
    }
    let meta = ase_val
        .get("meta")
        .and_then(Value::as_object)
        .ok_or("aseprite_json requires meta.size.{w,h}")?;
    let size = meta
        .get("size")
        .and_then(Value::as_object)
        .ok_or("aseprite_json requires meta.size.{w,h}")?;
    let src_w = size.get("w").and_then(Value::as_u64).unwrap_or(0) as u32;
    let src_h = size.get("h").and_then(Value::as_u64).unwrap_or(0) as u32;
    let mut scaled_frames = Vec::new();
    let mut luau_rows = Vec::new();
    if let Some(arr) = ase_val.get("frames").and_then(Value::as_array) {
        for (i, entry) in arr.iter().enumerate() {
            let name = entry
                .get("filename")
                .and_then(Value::as_str)
                .map(String::from)
                .unwrap_or_else(|| format!("frame_{i}"));
            let fr = entry.get("frame").and_then(Value::as_object);
            let x = fr.and_then(|f| f.get("x")).and_then(Value::as_u64).unwrap_or(0) as u32;
            let y = fr.and_then(|f| f.get("y")).and_then(Value::as_u64).unwrap_or(0) as u32;
            let w = fr.and_then(|f| f.get("w")).and_then(Value::as_u64).unwrap_or(0) as u32;
            let h = fr.and_then(|f| f.get("h")).and_then(Value::as_u64).unwrap_or(0) as u32;
            let dur = entry.get("duration").and_then(Value::as_u64).unwrap_or(100);
            let (ox, oy, sw, sh) = (x * scale, y * scale, w * scale, h * scale);
            scaled_frames.push(json!({
                "name": name,
                "image_rect_offset": [ox, oy],
                "image_rect_size": [sw, sh],
                "duration_ms": dur,
            }));
            let safe_name = name.replace('\\', "\\\\").replace('"', "\\\"");
            luau_rows.push(format!(
                "    {{ name = \"{safe_name}\", offset = Vector2.new({ox}, {oy}), size = Vector2.new({sw}, {sh}), duration = {:.4} }},",
                dur as f64 / 1000.0
            ));
        }
    }
    let luau_snippet = format!(
        "-- Apply to pixel-art ImageLabel / ImageButton\nimageLabel.ResampleMode = Enum.ResamplerMode.Pixelated\nlocal FRAMES = {{\n{}\n}}\n-- imageLabel.ImageRectOffset = frame.offset\n-- imageLabel.ImageRectSize = frame.size",
        luau_rows.join("\n")
    );
    Ok(json!({
        "resample_mode": "Pixelated",
        "resample_enum": "Enum.ResamplerMode.Pixelated",
        "integer_scale": scale,
        "max_dimension": ROBLOX_MAX_DIM,
        "source_size": [src_w, src_h],
        "sheet_size": [src_w * scale, src_h * scale],
        "frames": scaled_frames,
        "animations": meta.get("frameTags").cloned().unwrap_or_else(|| json!([])),
        "luau_snippet": luau_snippet,
    }))
}

fn read_png_dims(path: &Path) -> Option<(u32, u32)> {
    let bytes = std::fs::read(path).ok()?;
    let (w, h, _, _) = crate::image_ops::decode_png_rgba_pure(&bytes).ok()?;
    Some((w, h))
}

fn resolve_input_file(
    project_root: &Path,
    body: &Value,
    path_keys: &[&str],
    inline_key: Option<&str>,
    fallback_rel: &str,
) -> Result<PathBuf, String> {
    for k in path_keys {
        if let Some(rel) = body
            .get(*k)
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
        {
            let abs = safe_rel(project_root, rel).map_err(|oc| oc.msg)?;
            if !abs.is_file() {
                return Err(format!("input file '{rel}' does not exist"));
            }
            return Ok(abs);
        }
    }
    if let Some(ik) = inline_key {
        if let Some(val) = body.get(ik).filter(|v| v.is_object()) {
            let abs = safe_rel(project_root, fallback_rel).map_err(|oc| oc.msg)?;
            if let Some(parent) = abs.parent() {
                std::fs::create_dir_all(parent).map_err(|e| format!("create spec dir: {e}"))?;
            }
            let bytes = serde_json::to_vec_pretty(val).map_err(|e| e.to_string())?;
            std::fs::write(&abs, bytes).map_err(|e| format!("write inline spec: {e}"))?;
            return Ok(abs);
        }
    }
    Err(format!(
        "missing required input (provide one of {:?}{})",
        path_keys,
        inline_key
            .map(|k| format!(" or inline '{k}' object"))
            .unwrap_or_default()
    ))
}

/// Execute `codeart2d` on a project spec, export Roblox integer-scaled sprite sheets &
/// `ImageRectOffset` / `ResamplerMode.Pixelated` atlases, verify `codeart-meta.json`
/// (`"art_source": "code"`) + QA envelope, and run `scan_pixel_art` content-safety.
pub fn render(project_root: &Path, body: &Value) -> Result<Value, String> {
    let codeart_dir = resolve_codeart2d_dir().ok_or_else(|| {
        "codeart2d skill is not installed (expected ~/.skill-library/packs/agent-sprite-forge/codeart2d or OPENRO_CODEART2D_DIR)".to_string()
    })?;
    let scripts_dir = codeart_dir.join("scripts");
    let mode = body
        .get("mode")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("pixelspec")
        .to_ascii_lowercase();

    let out_dir_rel = body
        .get("out_dir")
        .or_else(|| body.get("output_dir"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or("out_dir (project-relative output directory) is required")?
        .to_string();
    let out_dir_abs = safe_rel(project_root, &out_dir_rel).map_err(|oc| oc.msg)?;
    let overwrite = body.get("overwrite").and_then(Value::as_bool).unwrap_or(false);
    if out_dir_abs.exists() {
        if overwrite {
            std::fs::remove_dir_all(&out_dir_abs)
                .map_err(|e| format!("clear existing out_dir '{out_dir_rel}': {e}"))?;
        } else {
            return Err(format!(
                "out_dir '{out_dir_rel}' already exists (codeart2d publishes into a new directory; pass overwrite:true or a new out_dir)"
            ));
        }
    }
    if let Some(parent) = out_dir_abs.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("create parent dir: {e}"))?;
    }

    let strict_qc = body.get("strict_qc").and_then(Value::as_bool).unwrap_or(true);
    let build_clips = body.get("build_clips").and_then(Value::as_bool).unwrap_or(true);
    let preview_scale = body
        .get("preview_scale")
        .and_then(Value::as_u64)
        .unwrap_or(6)
        .clamp(1, 16) as u32;
    let requested_roblox_scale = body
        .get("scale")
        .and_then(Value::as_u64)
        .map(|n| n as u32);

    let inline_spec_rel = format!("{}.input.json", out_dir_rel.trim_end_matches('/'));
    let (script_name, mut cli_args): (&str, Vec<String>) = match mode.as_str() {
        "pixelspec" => {
            let spec_abs = resolve_input_file(
                project_root,
                body,
                &["spec_path", "spec_file", "input"],
                Some("spec"),
                &inline_spec_rel,
            )?;
            let mut a = vec![
                "--spec".into(),
                spec_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
                "--preview-scale".into(),
                preview_scale.to_string(),
            ];
            if let Some(v) = body
                .get("variants")
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
            {
                a.push("--variants".into());
                a.push(v.to_string());
            }
            if build_clips {
                a.push("--build-clips".into());
            }
            if strict_qc {
                a.push("--strict-qc".into());
            }
            if body
                .get("allow_duplicate_half_cycle")
                .and_then(Value::as_bool)
                == Some(true)
            {
                a.push("--allow-duplicate-half-cycle".into());
            }
            ("render_pixelspec.py", a)
        }
        "rig" => {
            let rig_abs = resolve_input_file(project_root, body, &["rig_path", "rig"], None, "")?;
            let anim_abs = resolve_input_file(
                project_root,
                body,
                &["anim_path", "anim"],
                Some("anim_spec"),
                &inline_spec_rel,
            )?;
            let mut a = vec![
                "--rig".into(),
                rig_abs.to_string_lossy().into_owned(),
                "--anim".into(),
                anim_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
            ];
            if build_clips {
                a.push("--build-clips".into());
            }
            if strict_qc {
                a.push("--strict-qc".into());
            }
            ("rig_animate.py", a)
        }
        "fx" => {
            let spec_abs = resolve_input_file(
                project_root,
                body,
                &["spec_path", "spec_file", "input"],
                Some("spec"),
                &inline_spec_rel,
            )?;
            let mut a = vec![
                "--spec".into(),
                spec_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
            ];
            if build_clips {
                a.push("--build-clips".into());
            }
            if body.get("export_runtime").and_then(Value::as_bool) == Some(true) {
                a.push("--export-runtime".into());
            }
            ("fx_build.py", a)
        }
        "autotile" => {
            let spec_abs = resolve_input_file(
                project_root,
                body,
                &["spec_path", "material_spec", "input"],
                Some("spec"),
                &inline_spec_rel,
            )?;
            let mut a = vec![
                "--material-spec".into(),
                spec_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
            ];
            if strict_qc {
                a.push("--strict-qc".into());
            }
            ("autotile_build.py", a)
        }
        "parallax" => {
            let spec_abs = resolve_input_file(
                project_root,
                body,
                &["spec_path", "spec_file", "input"],
                Some("spec"),
                &inline_spec_rel,
            )?;
            let sweep = body
                .get("sweep_frames")
                .and_then(Value::as_u64)
                .unwrap_or(25)
                .clamp(1, 120);
            let a = vec![
                "--spec".into(),
                spec_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
                "--validate".into(),
                "--sweep-frames".into(),
                sweep.to_string(),
            ];
            ("parallax_build.py", a)
        }
        "svg" => {
            let svg_abs = resolve_input_file(project_root, body, &["svg_path", "svg"], None, "")?;
            let mut a = vec![
                "render".into(),
                "--svg".into(),
                svg_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
            ];
            if let Some(pal_rel) = body
                .get("palette_path")
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
            {
                let pal_abs = safe_rel(project_root, pal_rel).map_err(|oc| oc.msg)?;
                a.push("--palette".into());
                a.push(pal_abs.to_string_lossy().into_owned());
            }
            if body.get("crisp").and_then(Value::as_bool).unwrap_or(true) {
                a.push("--crisp".into());
            }
            let zoom = body.get("zoom").and_then(Value::as_u64).unwrap_or(preview_scale as u64).clamp(1, 16);
            a.push("--zoom".into());
            a.push(zoom.to_string());
            if strict_qc {
                a.push("--strict-qc".into());
            }
            ("svg_render.py", a)
        }
        "layout" => {
            let spec_abs = resolve_input_file(
                project_root,
                body,
                &["spec_path", "spec_file", "input"],
                Some("spec"),
                &inline_spec_rel,
            )?;
            let mut a = vec![
                "--spec".into(),
                spec_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
                "--preview".into(),
            ];
            if strict_qc {
                a.push("--strict-qc".into());
            }
            ("layout_build.py", a)
        }
        "ambient" => {
            let plate_abs = resolve_input_file(project_root, body, &["plate_path", "plate"], None, "")?;
            let spec_abs = resolve_input_file(
                project_root,
                body,
                &["spec_path", "spec_file", "input"],
                Some("spec"),
                &inline_spec_rel,
            )?;
            let mut a = vec![
                "--plate".into(),
                plate_abs.to_string_lossy().into_owned(),
                "--spec".into(),
                spec_abs.to_string_lossy().into_owned(),
                "--output-dir".into(),
                out_dir_abs.to_string_lossy().into_owned(),
                "--preview".into(),
            ];
            if strict_qc {
                a.push("--strict-qc".into());
            }
            ("ambient_bake.py", a)
        }
        other => {
            return Err(format!(
                "unknown codeart2d mode '{other}'; expected pixelspec, rig, fx, autotile, parallax, svg, layout, or ambient"
            ));
        }
    };

    let script_path = scripts_dir.join(script_name);
    if !script_path.is_file() {
        return Err(format!("missing codeart2d script '{}'", script_path.display()));
    }
    let (exit_code, stdout, stderr) = run_python_script(project_root, &script_path, &cli_args)?;
    let tool_summary = parse_last_json_line(&stdout);
    // codeart2d exits 0 on pass/warn, 4 when published with QA fail (strict_qc=false), 1/2 on error.
    if exit_code != 0 && exit_code != 4 {
        let detail = if !stderr.is_empty() {
            stderr
        } else if !stdout.is_empty() {
            stdout
        } else {
            format!("exit code {exit_code}")
        };
        return Err(format!("{script_name} failed (exit {exit_code}): {detail}"));
    }

    // Read and verify codeart-meta.json (`art_source == "code"`).
    let meta_path = out_dir_abs.join("codeart-meta.json");
    let codeart_meta: Value = std::fs::read_to_string(&meta_path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .ok_or_else(|| {
            format!(
                "{script_name} did not publish codeart-meta.json under '{out_dir_rel}'"
            )
        })?;
    if codeart_meta.get("art_source").and_then(Value::as_str) != Some("code") {
        return Err("codeart-meta.json failed verification: expected art_source == \"code\"".to_string());
    }

    // Pipe any built animation-clips.json bundles through export_engine.py -> Roblox nearest scale + atlas.
    let mut roblox_exports: Vec<Value> = Vec::new();
    let clip_files = collect_files_matching(&out_dir_abs, |p| {
        p.file_name().and_then(|n| n.to_str()) == Some("animation-clips.json")
    });
    if !clip_files.is_empty() {
        let export_script = resolve_export_engine_script(&codeart_dir).ok_or_else(|| {
            "generate2dsprite/scripts/export_engine.py is required beside codeart2d for Roblox atlas export".to_string()
        })?;
        let roblox_root = out_dir_abs.join("roblox-export");
        std::fs::create_dir_all(&roblox_root)
            .map_err(|e| format!("create roblox-export dir: {e}"))?;

        for (idx, clip_json) in clip_files.iter().enumerate() {
            let label = clip_json
                .parent()
                .and_then(|b| b.parent())
                .and_then(|v| v.file_name())
                .and_then(|n| n.to_str())
                .filter(|s| !s.is_empty() && *s != out_dir_abs.file_name().and_then(|n| n.to_str()).unwrap_or(""))
                .map(String::from)
                .unwrap_or_else(|| format!("clip_{idx}"));
            let exp_dir = roblox_root.join(&label);
            let exp_args = vec![
                "--clips".into(),
                clip_json.to_string_lossy().into_owned(),
                "--target".into(),
                "aseprite-json".into(),
                "--sampling".into(),
                "nearest".into(),
                "--padding".into(),
                "0".into(),
                "--extrude".into(),
                "0".into(),
                "--name".into(),
                label.clone(),
                "--output-dir".into(),
                exp_dir.to_string_lossy().into_owned(),
            ];
            let (ec, eo, ee) = run_python_script(project_root, &export_script, &exp_args)?;
            if ec != 0 {
                return Err(format!(
                    "export_engine.py failed for '{label}' (exit {ec}): {}",
                    if !ee.is_empty() { ee } else { eo }
                ));
            }

            let ase_dir = exp_dir.join("aseprite");
            let ase_json = ase_dir.join(format!("{label}.json"));
            let ase_png = ase_dir.join(format!("{label}.png"));
            if ase_json.is_file() && ase_png.is_file() {
                let (w1, h1) = read_png_dims(&ase_png).unwrap_or((64, 64));
                let eff_scale = choose_roblox_scale(requested_roblox_scale, w1, h1);
                let scaled_png_abs = exp_dir.join(format!("{label}_roblox_x{eff_scale}.png"));
                let scaled_png_rel = rel_str(project_root, &scaled_png_abs);
                let src_png_rel = rel_str(project_root, &ase_png);
                if (ROBLOX_MIN_SCALE..=ROBLOX_MAX_SCALE).contains(&eff_scale) {
                    let _ = crate::image_ops::process(
                        project_root,
                        &json!({
                            "input": src_png_rel,
                            "output": scaled_png_rel,
                            "ops": [{ "op": "pixel_scale", "scale": eff_scale }]
                        }),
                    )
                    .map_err(|oc| oc.msg)?;
                } else {
                    nearest_scale_png_file(&ase_png, &scaled_png_abs, eff_scale)?;
                }

                let title = body
                    .get("title")
                    .and_then(Value::as_str)
                    .unwrap_or(&label);
                let ase_val: Value = std::fs::read_to_string(&ase_json)
                    .map_err(|e| format!("read aseprite json: {e}"))
                    .and_then(|raw| serde_json::from_str(&raw).map_err(|e| format!("parse aseprite json: {e}")))?;
                let mut roblox_atlas = build_roblox_atlas_any_scale(&ase_val, eff_scale, title)?;
                roblox_atlas["sheet_1x"] = json!(src_png_rel);
                roblox_atlas["sheet_roblox"] = json!(scaled_png_rel);
                roblox_atlas["art_source"] = json!("code");
                roblox_atlas["codeart_meta"] = json!(rel_str(project_root, &meta_path));
                let atlas_out = exp_dir.join(format!("{label}_roblox_atlas.json"));
                std::fs::write(
                    &atlas_out,
                    serde_json::to_vec_pretty(&roblox_atlas).map_err(|e| e.to_string())?,
                )
                .map_err(|e| format!("write roblox atlas: {e}"))?;
                let luau_out = exp_dir.join(format!("{label}_roblox.luau"));
                if let Some(luau) = roblox_atlas
                    .get("luau_snippet")
                    .or_else(|| roblox_atlas.get("luau"))
                    .and_then(Value::as_str)
                {
                    std::fs::write(&luau_out, luau.as_bytes())
                        .map_err(|e| format!("write roblox luau: {e}"))?;
                }
                roblox_exports.push(json!({
                    "variant": label,
                    "scale": eff_scale,
                    "native_size": [w1, h1],
                    "scaled_size": [w1 * eff_scale, h1 * eff_scale],
                    "resample_mode": "Pixelated",
                    "resample_enum": "Enum.ResamplerMode.Pixelated",
                    "sheet_1x": src_png_rel,
                    "sheet_roblox": scaled_png_rel,
                    "atlas_json": rel_str(project_root, &atlas_out),
                    "luau": rel_str(project_root, &luau_out),
                }));
            }
        }
    }

    // Automatic `scan_pixel_art` content safety across all rendered PNGs in out_dir (zero IP filters).
    let pngs = collect_files_matching(&out_dir_abs, |p| {
        p.extension()
            .and_then(|e| e.to_str())
            .is_some_and(|e| e.eq_ignore_ascii_case("png"))
    });
    let mut safety_results = Vec::new();
    let mut safety_passed = true;
    let mut preview_files = Vec::new();
    for p in &pngs {
        let rel = rel_str(project_root, p);
        let fname = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
        if fname.starts_with("preview-")
            || fname.contains("contact-sheet")
            || rel.contains("/review/")
            || fname == "sweep-sheet.png"
            || fname == "debug.png"
        {
            preview_files.push(rel.clone());
        }
        // Skip checking zoomed review/checkerboard previews for red splatter; scan actual rendered sprites/sheets.
        if fname.starts_with("preview-") || rel.contains("/review/") || fname.contains("contact-sheet") {
            continue;
        }
        if let Ok(bytes) = std::fs::read(p) {
            if let Some(scan) = crate::content_safety::scan_pixel_art(&bytes) {
                if scan.needs_explanation {
                    safety_passed = false;
                }
                safety_results.push(json!({
                    "path": rel,
                    "clean": !scan.needs_explanation,
                    "pixel_art_likely": scan.pixel_art_likely,
                    "blood_red_pixels": scan.blood_red_pixels,
                    "blood_red_share": scan.blood_red_share,
                    "splatter_clusters": scan.splatter_clusters,
                }));
            }
        }
    }

    let qa_status = tool_summary
        .as_ref()
        .and_then(|v| v.get("qa").or_else(|| v.get("status")).and_then(Value::as_str))
        .or_else(|| codeart_meta.pointer("/qa/status").and_then(Value::as_str))
        .unwrap_or(if exit_code == 0 { "pass" } else { "fail" });

    // Clean up unused mut warning on cli_args
    let _ = &mut cli_args;

    Ok(json!({
        "ok": exit_code == 0 && safety_passed,
        "mode": mode,
        "art_source": "code",
        "disclosure": "code-drawn, no image model",
        "external_image_model_used": false,
        "out_dir": out_dir_rel,
        "codeart_meta_path": rel_str(project_root, &meta_path),
        "codeart_meta": codeart_meta,
        "qa_status": qa_status,
        "codeart_summary": tool_summary,
        "preview_files": preview_files,
        "roblox_exports": roblox_exports,
        "roblox": {
            "resample_mode": "Pixelated",
            "resample_enum": "Enum.ResamplerMode.Pixelated",
            "integer_scale_range": [ROBLOX_MIN_SCALE, ROBLOX_MAX_SCALE],
            "max_dimension": ROBLOX_MAX_DIM,
        },
        "content_safety": {
            "passed": safety_passed,
            "checked": safety_results.len(),
            "results": safety_results,
        },
    }))
}

/// CLI entrypoint:
/// `openro-rs pixel-render --spec <file> --out-dir <rel> [--mode pixelspec|rig|fx|autotile|parallax|svg|layout|ambient] [--project <dir>] [--variants base|all] [--scale 4..8] [--preview-scale 6] [--no-build-clips] [--no-strict-qc] [--overwrite]`
pub fn cli(args: &[String]) -> Result<String, String> {
    let mut body = Map::new();
    let mut project_dir: Option<PathBuf> = None;

    let mut i = 0usize;
    while i < args.len() {
        match args[i].as_str() {
            "--help" | "-h" => {
                return Ok("Usage: openro-rs pixel-render --spec <spec.json> --out-dir <rel-dir> [--mode pixelspec|rig|fx|autotile|parallax|svg|layout|ambient] [--project <dir>] [--variants base|all] [--scale <4..8>] [--preview-scale <N>] [--rig <svg>] [--anim <json>] [--svg <svg>] [--palette <json>] [--plate <png>] [--no-build-clips] [--no-strict-qc] [--overwrite]".to_string());
            }
            "--mode" | "-m" => {
                i += 1;
                body.insert("mode".into(), json!(args.get(i).ok_or("--mode requires a value")?));
            }
            "--spec" | "--input" | "-i" => {
                i += 1;
                body.insert("spec_path".into(), json!(args.get(i).ok_or("--spec requires a path")?));
            }
            "--rig" => {
                i += 1;
                body.insert("rig_path".into(), json!(args.get(i).ok_or("--rig requires a path")?));
            }
            "--anim" => {
                i += 1;
                body.insert("anim_path".into(), json!(args.get(i).ok_or("--anim requires a path")?));
            }
            "--svg" => {
                i += 1;
                body.insert("svg_path".into(), json!(args.get(i).ok_or("--svg requires a path")?));
            }
            "--palette" => {
                i += 1;
                body.insert("palette_path".into(), json!(args.get(i).ok_or("--palette requires a path")?));
            }
            "--plate" => {
                i += 1;
                body.insert("plate_path".into(), json!(args.get(i).ok_or("--plate requires a path")?));
            }
            "--out-dir" | "--output-dir" | "-o" => {
                i += 1;
                body.insert("out_dir".into(), json!(args.get(i).ok_or("--out-dir requires a path")?));
            }
            "--project" | "-p" => {
                i += 1;
                project_dir = Some(PathBuf::from(args.get(i).ok_or("--project requires a path")?));
            }
            "--variants" => {
                i += 1;
                body.insert("variants".into(), json!(args.get(i).ok_or("--variants requires a value")?));
            }
            "--scale" | "-s" => {
                i += 1;
                let v = args.get(i).ok_or("--scale requires an integer")?;
                let n: u32 = v.parse().map_err(|_| format!("invalid --scale '{v}'"))?;
                body.insert("scale".into(), json!(n));
            }
            "--preview-scale" => {
                i += 1;
                let v = args.get(i).ok_or("--preview-scale requires an integer")?;
                let n: u32 = v.parse().map_err(|_| format!("invalid --preview-scale '{v}'"))?;
                body.insert("preview_scale".into(), json!(n));
            }
            "--build-clips" => {
                body.insert("build_clips".into(), json!(true));
            }
            "--no-build-clips" => {
                body.insert("build_clips".into(), json!(false));
            }
            "--strict-qc" => {
                body.insert("strict_qc".into(), json!(true));
            }
            "--no-strict-qc" => {
                body.insert("strict_qc".into(), json!(false));
            }
            "--overwrite" => {
                body.insert("overwrite".into(), json!(true));
            }
            "--title" => {
                i += 1;
                body.insert("title".into(), json!(args.get(i).ok_or("--title requires a value")?));
            }
            other => return Err(format!("unknown argument '{other}'")),
        }
        i += 1;
    }

    let root = match project_dir {
        Some(p) => p,
        None => std::env::current_dir().map_err(|e| format!("current_dir: {e}"))?,
    };
    let res = render(&root, &Value::Object(body))?;
    serde_json::to_string_pretty(&res).map_err(|e| e.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn renders_codeart2d_pixelspec_into_roblox_pixelated_atlas_with_code_meta() {
        let Some(codeart_dir) = resolve_codeart2d_dir() else {
            // CI runners without local ~/.skill-library/packs skip live Python execution.
            return;
        };
        let example = codeart_dir.join("examples/slime.pixelspec.json");
        if !example.is_file() {
            return;
        }
        let dir = std::env::temp_dir().join(format!("openro-codeart-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("specs")).unwrap();
        std::fs::copy(&example, dir.join("specs/slime.pixelspec.json")).unwrap();

        let res = render(
            &dir,
            &json!({
                "mode": "pixelspec",
                "spec_path": "specs/slime.pixelspec.json",
                "out_dir": "art/pixel/slime-v1",
                "variants": "base",
                "build_clips": true,
                "strict_qc": true,
                "preview_scale": 6,
                "scale": 6,
                "title": "Emerald Slime"
            }),
        )
        .expect("codeart2d render succeeds");

        assert_eq!(res["ok"], json!(true), "res={res}");
        assert_eq!(res["art_source"], json!("code"));
        assert_eq!(res["external_image_model_used"], json!(false));
        assert_eq!(res["qa_status"], json!("pass"));
        assert_eq!(res["content_safety"]["passed"], json!(true));
        assert!(dir.join("art/pixel/slime-v1/codeart-meta.json").is_file());

        let exports = res["roblox_exports"].as_array().expect("roblox_exports");
        assert!(!exports.is_empty(), "expected Roblox export from animation-clips.json");
        let exp = &exports[0];
        assert_eq!(exp["resample_enum"], json!("Enum.ResamplerMode.Pixelated"));
        let sheet_path = dir.join(exp["sheet_roblox"].as_str().unwrap());
        let atlas_path = dir.join(exp["atlas_json"].as_str().unwrap());
        let luau_path = dir.join(exp["luau"].as_str().unwrap());
        assert!(sheet_path.is_file());
        assert!(atlas_path.is_file());
        assert!(luau_path.is_file());
        let (sw, sh) = read_png_dims(&sheet_path).unwrap();
        assert!(sw <= 1024 && sh <= 1024);
        let luau = std::fs::read_to_string(&luau_path).unwrap();
        assert!(luau.contains("Enum.ResamplerMode.Pixelated"));
        assert!(luau.contains("ImageRectOffset"));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
