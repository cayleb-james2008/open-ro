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

fn trim_sheet_to_divisible(
    src: &Path,
    dst: &Path,
    cols: u32,
    rows: u32,
) -> Result<(u32, u32, bool), String> {
    let bytes = std::fs::read(src).map_err(|e| format!("read {}: {e}", src.display()))?;
    let (w, h, _, px) = crate::image_ops::decode_png_rgba_pure(&bytes)
        .map_err(|e| format!("decode {}: {e}", src.display()))?;
    let tw = w - (w % cols.max(1));
    let th = h - (h % rows.max(1));
    if tw == 0 || th == 0 {
        return Err(format!("sheet {w}x{h} is smaller than grid {cols}x{rows}"));
    }
    if tw == w && th == h {
        return Ok((w, h, false));
    }
    let mut cropped = Vec::with_capacity((tw * th) as usize);
    for y in 0..th {
        let row_start = (y * w) as usize;
        cropped.extend_from_slice(&px[row_start..row_start + tw as usize]);
    }
    let encoded = crate::png_io::encode_rgba(tw, th, &cropped);
    if let Some(p) = dst.parent() {
        std::fs::create_dir_all(p).map_err(|e| format!("create dir: {e}"))?;
    }
    std::fs::write(dst, encoded).map_err(|e| format!("write trimmed sheet: {e}"))?;
    Ok((tw, th, true))
}

fn detect_corner_key_color(path: &Path) -> String {
    let Ok(bytes) = std::fs::read(path) else {
        return "auto".to_string();
    };
    let Ok((w, h, _, px)) = crate::image_ops::decode_png_rgba_pure(&bytes) else {
        return "auto".to_string();
    };
    if w == 0 || h == 0 {
        return "auto".to_string();
    }
    let corners = [
        px[0],
        px[(w - 1) as usize],
        px[((h - 1) * w) as usize],
        px[((h - 1) * w + (w - 1)) as usize],
    ];
    let avg_r = corners.iter().map(|c| c[0] as u32).sum::<u32>() / 4;
    let avg_g = corners.iter().map(|c| c[1] as u32).sum::<u32>() / 4;
    let avg_b = corners.iter().map(|c| c[2] as u32).sum::<u32>() / 4;
    if avg_g >= 180 && avg_r <= 110 && avg_b <= 110 {
        "green".to_string()
    } else if avg_r >= 180 && avg_b >= 180 && avg_g <= 110 {
        "magenta".to_string()
    } else if avg_b >= 180 && avg_r <= 110 && avg_g <= 110 {
        "blue".to_string()
    } else {
        format!("#{avg_r:02x}{avg_g:02x}{avg_b:02x}")
    }
}

fn opaque_bounds(w: u32, h: u32, px: &[[u8; 4]]) -> Option<(u32, u32, u32, u32)> {
    let (mut min_x, mut min_y) = (w, h);
    let (mut max_x, mut max_y) = (0u32, 0u32);
    let mut found = false;
    for y in 0..h {
        for x in 0..w {
            if px[(y * w + x) as usize][3] >= 128 {
                found = true;
                min_x = min_x.min(x);
                min_y = min_y.min(y);
                max_x = max_x.max(x);
                max_y = max_y.max(y);
            }
        }
    }
    found.then_some((min_x, min_y, max_x, max_y))
}

fn choose_best_pack_grid(
    frame_w: u32,
    frame_h: u32,
    frame_count: usize,
    requested_scale: Option<u32>,
) -> (u32, u32, u32) {
    let n = frame_count.max(1) as u32;
    let mut best = (n, 1u32, 1u32);
    for grid_cols in 1..=n {
        let grid_rows = n.div_ceil(grid_cols);
        let sheet_w = frame_w.saturating_mul(grid_cols);
        let sheet_h = frame_h.saturating_mul(grid_rows);
        let scale = choose_roblox_scale(requested_scale, sheet_w, sheet_h);
        if scale > best.2
            || (scale == best.2 && (sheet_w * sheet_h) < (frame_w * best.0 * frame_h * best.1))
        {
            best = (grid_cols, grid_rows, scale);
        }
    }
    best
}

fn count_partial_alpha_and_colors(px: &[[u8; 4]]) -> (usize, usize) {
    let mut partial = 0usize;
    let mut colors = std::collections::HashSet::new();
    for &c in px {
        if c[3] != 0 && c[3] != 255 {
            partial += 1;
        }
        if c[3] == 255 {
            colors.insert([c[0], c[1], c[2]]);
        }
    }
    (partial, colors.len())
}

/// Deterministic `single-sheet-character` pipeline (`POST /api/art/sprite-sheet-slice`,
/// CLI `openro-rs pixel-slice`, tool `pixel_slice_sheet`):
///
/// Takes a single 4x2 (or RxC) chroma-keyed character sprite sheet (e.g. Row 0 = 4-frame idle,
/// Row 1 = 4-frame signature attack) and:
/// 1. Slices & chroma-keys to binary alpha (`assemble_frames.py --key chroma --pixel-art --slice ownership`).
/// 2. Snaps all frames onto a shared 1x pixel lattice (`pixel_reduce.py`).
/// 3. Builds a shared OKLab palette (`palette_tool.py build`) and temporally quantizes each row
///    (`palette_tool.py quantize-seq`, zero dithering).
/// 4. Aligns every frame in each row to a locked foot baseline, packs into the optimal 2D grid
///    maximizing Roblox integer nearest-neighbor scale (`<= 1024px`), emits Roblox
///    `Enum.ResamplerMode.Pixelated` + `ImageRectOffset`/`ImageRectSize` atlas JSON + Luau snippet.
/// 5. Optionally snaps an accompanying portrait (`portrait_path`) to 1x + integer upscale `<= 1024px`.
/// 6. Runs automatic `scan_pixel_art` content-safety across all rendered PNGs (zero IP filters).
pub fn slice_single_sheet(project_root: &Path, body: &Value) -> Result<Value, String> {
    let sprite_dir = crate::art_workflow::resolve_generate2dsprite_dir().ok_or_else(|| {
        "generate2dsprite skill is not installed (expected ~/.skill-library/packs/agent-sprite-forge/generate2dsprite or OPENRO_SPRITE_FORGE_DIR)".to_string()
    })?;
    let scripts_dir = sprite_dir.join("scripts");
    let assemble_py = scripts_dir.join("assemble_frames.py");
    let reduce_py = scripts_dir.join("pixel_reduce.py");
    let palette_py = scripts_dir.join("palette_tool.py");
    for s in [&assemble_py, &reduce_py, &palette_py] {
        if !s.is_file() {
            return Err(format!("missing generate2dsprite script '{}'", s.display()));
        }
    }

    let sheet_rel = body
        .get("sheet_path")
        .or_else(|| body.get("sheet"))
        .or_else(|| body.get("input"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or("sheet_path (project-relative raw sprite sheet PNG) is required")?;
    let sheet_abs = safe_rel(project_root, sheet_rel).map_err(|oc| oc.msg)?;
    if !sheet_abs.is_file() {
        return Err(format!("sheet_path '{sheet_rel}' does not exist"));
    }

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
                "out_dir '{out_dir_rel}' already exists (pass overwrite:true or a new out_dir)"
            ));
        }
    }
    std::fs::create_dir_all(&out_dir_abs).map_err(|e| format!("create out_dir: {e}"))?;

    let raw_id = body
        .get("id")
        .or_else(|| body.get("character_id"))
        .or_else(|| body.get("slug"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| {
            sheet_abs
                .file_stem()
                .and_then(|s| s.to_str())
                .unwrap_or("character")
        });
    let id: String = raw_id
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || c == '_' || c == '-' { c } else { '_' })
        .collect();
    let title = body
        .get("title")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or(&id);
    if let Some(t) = body.get("title").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
        crate::content_safety::require_titles("single-sheet character title", t).map_err(|e| e.msg)?;
    }

    let rows = body.get("rows").and_then(Value::as_u64).unwrap_or(2).clamp(1, 8) as u32;
    let cols = body.get("cols").and_then(Value::as_u64).unwrap_or(4).clamp(1, 16) as u32;
    let row_names: Vec<String> = body
        .get("row_names")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty())
                .collect()
        })
        .filter(|v: &Vec<String>| v.len() == rows as usize)
        .unwrap_or_else(|| {
            if rows == 2 {
                vec!["idle".to_string(), "attack".to_string()]
            } else if rows == 3 {
                vec!["idle".to_string(), "attack".to_string(), "vfx".to_string()]
            } else {
                (0..rows).map(|r| format!("row_{r}")).collect()
            }
        });
    let sheet_mode = body
        .get("mode")
        .and_then(Value::as_str)
        .map(|s| s.trim().to_ascii_lowercase())
        .unwrap_or_else(|| {
            if rows >= 4 {
                "icon_grid".to_string()
            } else {
                "character_kit".to_string()
            }
        });
    let export_all_cells = body
        .get("export_cells")
        .and_then(Value::as_bool)
        .unwrap_or(sheet_mode == "icon_grid" || sheet_mode == "batch" || sheet_mode == "icons" || rows >= 4);
    let cell_names: Vec<String> = body
        .get("cell_names")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(|s| s.trim().to_string())
                .collect()
        })
        .unwrap_or_default();

    let key_color_raw = body
        .get("key_color")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("auto");
    let key_color = if key_color_raw.eq_ignore_ascii_case("auto") {
        detect_corner_key_color(&sheet_abs)
    } else {
        key_color_raw.to_string()
    };
    let key_quality = body
        .get("key_quality")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("dominance");
    let slice_mode = body
        .get("slice")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("ownership");
    let colors = body
        .get("colors")
        .or_else(|| body.get("max_colors"))
        .and_then(Value::as_u64)
        .unwrap_or(32)
        .clamp(8, 64) as u32;
    let requested_scale = body.get("scale").and_then(Value::as_u64).map(|n| n as u32);
    let requested_step = body
        .get("lattice_step")
        .or_else(|| body.get("pixel_step"))
        .or_else(|| body.get("period"))
        .and_then(Value::as_u64)
        .map(|n| n.clamp(1, 32) as u32);
    let max_attack_width_ratio = body
        .get("max_attack_width_ratio")
        .and_then(Value::as_f64)
        .unwrap_or(1.6)
        .clamp(1.05, 4.0);
    let strict_vfx_separation = body
        .get("strict_vfx_separation")
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let caller_release_anchor: Option<(f64, f64)> = body.get("release_anchor").and_then(|v| {
        let x = v.get("x").and_then(Value::as_f64)?;
        let y = v.get("y").and_then(Value::as_f64)?;
        Some((x.clamp(0.0, 1.0), y.clamp(0.0, 1.0)))
    });

    // 1. Trim remainder border pixels if needed so cols/rows divide the sheet cleanly.
    let trimmed_path = out_dir_abs.join("_trimmed_sheet.png");
    let (tw, th, was_trimmed) = trim_sheet_to_divisible(&sheet_abs, &trimmed_path, cols, rows)?;
    let assemble_input = if was_trimmed { &trimmed_path } else { &sheet_abs };

    // 2. Slice & chroma-key via generate2dsprite/scripts/assemble_frames.py.
    let assembled_dir = out_dir_abs.join("assembled");
    let assemble_args = vec![
        "--sheet".into(),
        assemble_input.to_string_lossy().into_owned(),
        "--rows".into(),
        rows.to_string(),
        "--cols".into(),
        cols.to_string(),
        "--key".into(),
        "chroma".into(),
        "--key-color".into(),
        key_color.clone(),
        "--key-quality".into(),
        key_quality.to_string(),
        "--pixel-art".into(),
        "--slice".into(),
        slice_mode.to_string(),
        "--output-dir".into(),
        assembled_dir.to_string_lossy().into_owned(),
    ];
    let (ac, ao, ae) = run_python_script(project_root, &assemble_py, &assemble_args)?;
    if ac != 0 {
        return Err(format!(
            "assemble_frames.py failed (exit {ac}): {}",
            if !ae.is_empty() { ae } else { ao }
        ));
    }
    let sliced_frames = collect_files_matching(&assembled_dir.join("frames"), |p| {
        p.extension()
            .and_then(|e| e.to_str())
            .is_some_and(|e| e.eq_ignore_ascii_case("png"))
    });
    let expected_total = (rows * cols) as usize;
    if sliced_frames.len() != expected_total {
        return Err(format!(
            "expected {expected_total} sliced frames ({rows}x{cols}), got {}",
            sliced_frames.len()
        ));
    }

    // 3. Snap all sliced frames onto one shared 1x pixel lattice via pixel_reduce.py.
    let reduced_dir = out_dir_abs.join("reduced");
    let cell_h = th / rows;
    let fallback_step = (cell_h / 64).clamp(2, 16);
    let mut effective_step = requested_step;
    let run_reduce = |step_opt: Option<u32>, force: bool| -> Result<(i32, String, String), String> {
        if reduced_dir.exists() {
            let _ = std::fs::remove_dir_all(&reduced_dir);
        }
        let mut rargs = vec![
            "--input".into(),
            assembled_dir.join("frames").to_string_lossy().into_owned(),
            "--output-dir".into(),
            reduced_dir.to_string_lossy().into_owned(),
            "--colors".into(),
            colors.to_string(),
            "--method".into(),
            "mode".into(),
        ];
        if let Some(st) = step_opt {
            rargs.push("--period".into());
            rargs.push(st.to_string());
        }
        if force {
            rargs.push("--force".into());
        }
        run_python_script(project_root, &reduce_py, &rargs)
    };
    let (rc, ro, re) = if let Some(st) = requested_step {
        run_reduce(Some(st), true)?
    } else {
        let first = run_reduce(None, false)?;
        if first.0 == 0 {
            first
        } else {
            effective_step = Some(fallback_step);
            run_reduce(Some(fallback_step), true)?
        }
    };
    if rc != 0 {
        return Err(format!(
            "pixel_reduce.py failed (exit {rc}): {}",
            if !re.is_empty() { re } else { ro }
        ));
    }
    let reduced_frames = collect_files_matching(&reduced_dir, |p| {
        p.parent() == Some(reduced_dir.as_path())
            && p.extension()
                .and_then(|e| e.to_str())
                .is_some_and(|e| e.eq_ignore_ascii_case("png"))
    });
    if reduced_frames.len() != expected_total {
        return Err(format!(
            "pixel_reduce.py produced {} frames, expected {expected_total}",
            reduced_frames.len()
        ));
    }

    // 4. Learn shared OKLab palette across all reduced frames via palette_tool.py build.
    let palette_dir = out_dir_abs.join("palette");
    let pal_build_args = vec![
        "build".into(),
        "--input".into(),
        reduced_dir.to_string_lossy().into_owned(),
        "--colors".into(),
        colors.to_string(),
        "--output-dir".into(),
        palette_dir.to_string_lossy().into_owned(),
    ];
    let (pc, po, pe) = run_python_script(project_root, &palette_py, &pal_build_args)?;
    if pc != 0 {
        return Err(format!(
            "palette_tool.py build failed (exit {pc}): {}",
            if !pe.is_empty() { pe } else { po }
        ));
    }
    let palette_json_path = palette_dir.join("palette.json");

    // 5. Per row: temporal OKLab quantization -> foot-anchor alignment -> tight 2D grid pack ->
    //    nearest-neighbor Roblox upscale (<= 1024px) -> Roblox Pixelated atlas + Luau snippet.
    let mut row_outputs = Map::new();
    let mut cells_out: Vec<Value> = Vec::new();
    let mut safety_results = Vec::new();
    let mut safety_passed = true;

    let mut scan_png = |path: &Path| {
        if let Ok(bytes) = std::fs::read(path) {
            if let Some(scan) = crate::content_safety::scan_pixel_art(&bytes) {
                if scan.needs_explanation {
                    safety_passed = false;
                }
                safety_results.push(json!({
                    "path": rel_str(project_root, path),
                    "clean": !scan.needs_explanation,
                    "pixel_art_likely": scan.pixel_art_likely,
                    "blood_red_pixels": scan.blood_red_pixels,
                    "blood_red_share": scan.blood_red_share,
                    "splatter_clusters": scan.splatter_clusters,
                }));
            }
        }
    };
    scan_png(&sheet_abs);

    for (row_idx, row_name) in row_names.iter().enumerate() {
        let start = row_idx * (cols as usize);
        let end = start + (cols as usize);
        let row_slice = &reduced_frames[start..end];
        let row_dir = out_dir_abs.join(format!("sheet_{row_name}"));
        std::fs::create_dir_all(&row_dir).map_err(|e| format!("create row dir: {e}"))?;

        let quant_dir = row_dir.join("quantized");
        let is_loop = row_name.eq_ignore_ascii_case("idle")
            || row_name.eq_ignore_ascii_case("walk")
            || row_name.eq_ignore_ascii_case("run");
        let mut qargs = vec![
            "quantize-seq".into(),
            "--output-dir".into(),
            quant_dir.to_string_lossy().into_owned(),
            "--palette".into(),
            palette_json_path.to_string_lossy().into_owned(),
            "--loop-policy".into(),
            if is_loop { "cycle" } else { "oneshot" }.into(),
            "--input".into(),
        ];
        for f in row_slice {
            qargs.push(f.to_string_lossy().into_owned());
        }
        let (qc, qo, qe) = run_python_script(project_root, &palette_py, &qargs)?;
        if qc != 0 {
            return Err(format!(
                "palette_tool.py quantize-seq failed for '{row_name}' (exit {qc}): {}",
                if !qe.is_empty() { qe } else { qo }
            ));
        }

        let q_frames = collect_files_matching(&quant_dir, |p| {
            p.parent() == Some(quant_dir.as_path())
                && p.extension()
                    .and_then(|e| e.to_str())
                    .is_some_and(|e| e.eq_ignore_ascii_case("png"))
        });
        if q_frames.len() != cols as usize {
            return Err(format!(
                "quantize-seq produced {} frames for '{row_name}', expected {cols}",
                q_frames.len()
            ));
        }

        // Decode quantized frames and compute unified foot-locked tight 1x frame box.
        let mut decoded = Vec::with_capacity(q_frames.len());
        let (mut max_bw, mut max_bh) = (1u32, 1u32);
        for qf in &q_frames {
            let bytes = std::fs::read(qf).map_err(|e| format!("read {}: {e}", qf.display()))?;
            let (w, h, _, px) = crate::image_ops::decode_png_rgba_pure(&bytes)
                .map_err(|e| format!("decode {}: {e}", qf.display()))?;
            let bounds = opaque_bounds(w, h, &px).unwrap_or((0, 0, w.saturating_sub(1), h.saturating_sub(1)));
            max_bw = max_bw.max(bounds.2 - bounds.0 + 1);
            max_bh = max_bh.max(bounds.3 - bounds.1 + 1);
            decoded.push((w, h, px, bounds));
        }
        let pad = 2u32;
        let frame_w = max_bw + pad * 2;
        let frame_h = max_bh + pad * 2;
        let foot_y_1x = frame_h - pad - 1;

        let mut aligned_frames = Vec::with_capacity(decoded.len());
        let mut frame_opaque_widths: Vec<u32> = Vec::with_capacity(decoded.len());
        for (w, _h, px, (min_x, min_y, max_x, max_y)) in &decoded {
            let bw = max_x - min_x + 1;
            let bh = max_y - min_y + 1;
            frame_opaque_widths.push(bw);
            let dx_off = (frame_w - bw) / 2;
            let dy_off = foot_y_1x + 1 - bh;
            let mut buf = vec![[0u8; 4]; (frame_w * frame_h) as usize];
            for sy in *min_y..=*max_y {
                for sx in *min_x..=*max_x {
                    let c = px[(sy * w + sx) as usize];
                    if c[3] >= 128 {
                        let tx = dx_off + (sx - min_x);
                        let ty = dy_off + (sy - min_y);
                        buf[(ty * frame_w + tx) as usize] = [c[0], c[1], c[2], 255];
                    }
                }
            }
            aligned_frames.push(buf);
        }

        // Compute normalized hand/weapon release_anchor (x, y in 0..=1) for spawning separate VFX.
        let (anchor_x, anchor_y) = if let Some((cx, cy)) = caller_release_anchor {
            (cx, cy)
        } else {
            let peak_idx = frame_opaque_widths
                .iter()
                .enumerate()
                .max_by_key(|(_, w)| **w)
                .map(|(i, _)| i)
                .unwrap_or(0);
            let fbuf = &aligned_frames[peak_idx];
            let y_lo = (frame_h as f64 * 0.25).floor() as u32;
            let y_hi = ((frame_h as f64 * 0.72).ceil() as u32).min(frame_h.saturating_sub(1));
            let mut max_rx = 0u32;
            let mut sum_ry = 0u64;
            let mut count_ry = 0u64;
            for y in y_lo..=y_hi {
                for x in 0..frame_w {
                    if fbuf[(y * frame_w + x) as usize][3] >= 128 {
                        if x > max_rx {
                            max_rx = x;
                            sum_ry = y as u64;
                            count_ry = 1;
                        } else if x == max_rx {
                            sum_ry += y as u64;
                            count_ry += 1;
                        }
                    }
                }
            }
            if count_ry > 0 && frame_w > 0 && frame_h > 0 {
                let rx = (((max_rx as f64 + 0.5) / frame_w as f64).clamp(0.0, 1.0) * 1000.0).round() / 1000.0;
                let ry = ((((sum_ry as f64 / count_ry as f64) + 0.5) / frame_h as f64).clamp(0.0, 1.0) * 1000.0).round() / 1000.0;
                (rx, ry)
            } else {
                (0.85, 0.45)
            }
        };
        let release_anchor_val = json!({ "x": anchor_x, "y": anchor_y });

        // Pack into optimal 2D grid (e.g. 2x2 for 4 frames) maximizing Roblox integer scale <= 1024px.
        let (pack_cols, pack_rows, eff_scale) =
            choose_best_pack_grid(frame_w, frame_h, aligned_frames.len(), requested_scale);
        let sheet_1x_w = frame_w * pack_cols;
        let sheet_1x_h = frame_h * pack_rows;
        let mut sheet_1x = vec![[0u8; 4]; (sheet_1x_w * sheet_1x_h) as usize];
        let mut ase_frames = Vec::with_capacity(aligned_frames.len());
        let dur_ms: u64 = if is_loop { 210 } else { 110 };

        for (fi, fbuf) in aligned_frames.iter().enumerate() {
            let gx = (fi as u32) % pack_cols;
            let gy = (fi as u32) / pack_cols;
            let ox = gx * frame_w;
            let oy = gy * frame_h;
            for y in 0..frame_h {
                for x in 0..frame_w {
                    sheet_1x[((oy + y) * sheet_1x_w + (ox + x)) as usize] =
                        fbuf[(y * frame_w + x) as usize];
                }
            }
            ase_frames.push(json!({
                "filename": format!("{id}_{row_name}_{fi}"),
                "frame": { "x": ox, "y": oy, "w": frame_w, "h": frame_h },
                "duration": dur_ms
            }));
        }

        let sheet_1x_path = row_dir.join(format!("{id}_{row_name}_1x.png"));
        std::fs::write(&sheet_1x_path, crate::png_io::encode_rgba(sheet_1x_w, sheet_1x_h, &sheet_1x))
            .map_err(|e| format!("write 1x sheet: {e}"))?;

        let scaled_path = row_dir.join(format!("{id}_{row_name}_sheet_{eff_scale}x.png"));
        let (sw, sh) = nearest_scale_png_file(&sheet_1x_path, &scaled_path, eff_scale)?;
        let (partial_alpha, unique_colors) = count_partial_alpha_and_colors(&sheet_1x);

        let ase_doc = json!({
            "frames": ase_frames,
            "meta": {
                "size": { "w": sheet_1x_w, "h": sheet_1x_h },
                "frameTags": [{
                    "name": row_name,
                    "from": 0,
                    "to": aligned_frames.len().saturating_sub(1),
                    "direction": "forward",
                    "repeat": if is_loop { "" } else { "1" }
                }]
            }
        });
        let mut roblox_atlas = build_roblox_atlas_any_scale(&ase_doc, eff_scale, title)?;
        roblox_atlas["sheet_1x"] = json!(rel_str(project_root, &sheet_1x_path));
        roblox_atlas["sheet_roblox"] = json!(rel_str(project_root, &scaled_path));
        roblox_atlas["foot_row_1x"] = json!(foot_y_1x);
        roblox_atlas["foot_row_scaled"] = json!((foot_y_1x + 1) * eff_scale - 1);
        roblox_atlas["release_anchor"] = release_anchor_val.clone();
        roblox_atlas["frame_opaque_widths_1x"] = json!(frame_opaque_widths);

        let atlas_path = row_dir.join(format!("{id}_{row_name}_roblox_atlas.json"));
        std::fs::write(
            &atlas_path,
            serde_json::to_vec_pretty(&roblox_atlas).map_err(|e| e.to_string())?,
        )
        .map_err(|e| format!("write roblox atlas: {e}"))?;
        let luau_path = row_dir.join(format!("{id}_{row_name}_roblox.luau"));
        if let Some(luau) = roblox_atlas.get("luau_snippet").and_then(Value::as_str) {
            let luau_with_anchor = format!(
                "{luau}\n-- Spawn separate VFX projectiles/slashes at normalized hand/weapon release_anchor:\nlocal RELEASE_ANCHOR = Vector2.new({anchor_x:.3}, {anchor_y:.3})\n"
            );
            std::fs::write(&luau_path, luau_with_anchor.as_bytes()).map_err(|e| format!("write luau: {e}"))?;
        }

        scan_png(&scaled_path);
        let row_lower = row_name.to_ascii_lowercase();
        let export_row_cells = export_all_cells
            || row_lower.contains("vfx")
            || row_lower.contains("weapon")
            || row_lower.contains("icon")
            || row_lower.contains("gear")
            || row_lower.contains("item");
        if export_row_cells {
            let cells_dir = out_dir_abs.join("cells");
            std::fs::create_dir_all(&cells_dir).map_err(|e| format!("create cells dir: {e}"))?;
            for (ci, fbuf) in aligned_frames.iter().enumerate() {
                let flat_idx = row_idx * (cols as usize) + ci;
                let cname = cell_names
                    .get(flat_idx)
                    .filter(|s| !s.is_empty())
                    .cloned()
                    .unwrap_or_else(|| format!("{id}_{row_name}_{ci}"));
                let safe_cname: String = cname
                    .chars()
                    .map(|c| if c.is_ascii_alphanumeric() || c == '_' || c == '-' { c } else { '_' })
                    .collect();
                let c1x_path = cells_dir.join(format!("{safe_cname}_1x.png"));
                std::fs::write(&c1x_path, crate::png_io::encode_rgba(frame_w, frame_h, fbuf))
                    .map_err(|e| format!("write cell 1x: {e}"))?;
                let cscale = choose_roblox_scale(requested_scale, frame_w, frame_h);
                let cscaled_path = cells_dir.join(format!("{safe_cname}_{cscale}x.png"));
                let (cw, ch) = nearest_scale_png_file(&c1x_path, &cscaled_path, cscale)?;
                scan_png(&cscaled_path);
                cells_out.push(json!({
                    "row": row_idx,
                    "col": ci,
                    "row_name": row_name,
                    "name": safe_cname,
                    "1x_path": rel_str(project_root, &c1x_path),
                    "scaled_path": rel_str(project_root, &cscaled_path),
                    "native_size": [frame_w, frame_h],
                    "scaled_size": [cw, ch],
                    "scale": cscale,
                    "resample_enum": "Enum.ResamplerMode.Pixelated",
                }));
            }
        }
        row_outputs.insert(
            row_name.clone(),
            json!({
                "animation": row_name,
                "looped": is_loop,
                "frame_count": aligned_frames.len(),
                "frame_opaque_widths_1x": frame_opaque_widths,
                "pack_grid": [pack_cols, pack_rows],
                "1x_frame_size": [frame_w, frame_h],
                "1x_sheet": rel_str(project_root, &sheet_1x_path),
                "scaled_sheet": rel_str(project_root, &scaled_path),
                "scaled_size": [sw, sh],
                "scale": eff_scale,
                "resample_mode": "Pixelated",
                "resample_enum": "Enum.ResamplerMode.Pixelated",
                "foot_row_1x": foot_y_1x,
                "foot_row_scaled": (foot_y_1x + 1) * eff_scale - 1,
                "release_anchor": release_anchor_val,
                "partial_alpha": partial_alpha,
                "colors": unique_colors,
                "atlas_json": rel_str(project_root, &atlas_path),
                "luau": rel_str(project_root, &luau_path),
                "atlas": roblox_atlas,
            }),
        );
    }

    // Deterministic character-vs-VFX separation QC: flag any attack frame whose opaque width
    // exceeds `max_attack_width_ratio` (default 1.6x) of the idle row's max opaque width.
    let idle_max_opaque_width: u32 = row_outputs
        .get("idle")
        .or_else(|| row_outputs.values().find(|v| v["looped"] == json!(true)))
        .and_then(|v| v["frame_opaque_widths_1x"].as_array())
        .map(|arr| arr.iter().filter_map(Value::as_u64).max().unwrap_or(0) as u32)
        .unwrap_or(0);
    let mut attack_max_opaque_width: u32 = 0;
    let mut max_observed_ratio: f64 = 0.0;
    let mut flagged_frames: Vec<Value> = Vec::new();
    for (rname, rval) in &row_outputs {
        let lower = rname.to_ascii_lowercase();
        let is_attack_row = lower.contains("attack")
            || lower.contains("strike")
            || lower.contains("cast")
            || lower.contains("skill");
        if !is_attack_row || idle_max_opaque_width == 0 {
            continue;
        }
        if let Some(arr) = rval["frame_opaque_widths_1x"].as_array() {
            for (fi, wv) in arr.iter().enumerate() {
                let fw = wv.as_u64().unwrap_or(0) as u32;
                attack_max_opaque_width = attack_max_opaque_width.max(fw);
                let ratio = fw as f64 / idle_max_opaque_width as f64;
                if ratio > max_observed_ratio {
                    max_observed_ratio = ratio;
                }
                if ratio > max_attack_width_ratio {
                    flagged_frames.push(json!({
                        "row": rname,
                        "frame": fi,
                        "opaque_width": fw,
                        "idle_max_opaque_width": idle_max_opaque_width,
                        "ratio": (ratio * 1000.0).round() / 1000.0,
                    }));
                }
            }
        }
    }
    let vfx_qc_passed = flagged_frames.is_empty();
    let vfx_separation_qc = json!({
        "passed": vfx_qc_passed,
        "threshold_ratio": max_attack_width_ratio,
        "idle_max_opaque_width": idle_max_opaque_width,
        "attack_max_opaque_width": attack_max_opaque_width,
        "max_ratio": (max_observed_ratio * 1000.0).round() / 1000.0,
        "flagged_frames": flagged_frames,
        "warning": if vfx_qc_passed {
            Value::Null
        } else {
            json!(format!(
                "Attack frame opaque width exceeds {:.2}x idle width ({:.2}x observed) — likely baked-in beam/projectile/shockwave; separate VFX into a standalone codeart2d/pixel VFX asset spawned at release_anchor.",
                max_attack_width_ratio, max_observed_ratio
            ))
        },
    });
    if !vfx_qc_passed && strict_vfx_separation {
        return Err(vfx_separation_qc["warning"]
            .as_str()
            .unwrap_or("Attack frame exceeds max_attack_width_ratio")
            .to_string());
    }
    let primary_release_anchor = row_outputs
        .get("attack")
        .or_else(|| row_outputs.values().next())
        .and_then(|v| v.get("release_anchor"))
        .cloned()
        .unwrap_or_else(|| json!({ "x": 0.85, "y": 0.45 }));

    // Optional portrait snap (`portrait_path`).
    let mut portrait_out: Option<Value> = None;
    if let Some(port_rel) = body
        .get("portrait_path")
        .or_else(|| body.get("portrait"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        let port_abs = safe_rel(project_root, port_rel).map_err(|oc| oc.msg)?;
        if !port_abs.is_file() {
            return Err(format!("portrait_path '{port_rel}' does not exist"));
        }
        let port_dir = out_dir_abs.join("portrait");
        let port_red = port_dir.join("reduced");
        std::fs::create_dir_all(&port_dir).map_err(|e| format!("create portrait dir: {e}"))?;
        let mut pargs = vec![
            "--input".into(),
            port_abs.to_string_lossy().into_owned(),
            "--output-dir".into(),
            port_red.to_string_lossy().into_owned(),
            "--colors".into(),
            colors.max(48).min(64).to_string(),
            "--method".into(),
            "mode".into(),
            "--force".into(),
        ];
        if let Some(st) = effective_step {
            pargs.push("--period".into());
            pargs.push(st.to_string());
        }
        let (prc, pro, pre) = run_python_script(project_root, &reduce_py, &pargs)?;
        if prc != 0 {
            return Err(format!(
                "portrait pixel_reduce.py failed (exit {prc}): {}",
                if !pre.is_empty() { pre } else { pro }
            ));
        }
        if let Some(p1x) = collect_files_matching(&port_red, |p| {
            p.parent() == Some(port_red.as_path())
                && p.extension()
                    .and_then(|e| e.to_str())
                    .is_some_and(|e| e.eq_ignore_ascii_case("png"))
        })
        .into_iter()
        .next()
        {
            let (pw, ph) = read_png_dims(&p1x).unwrap_or((128, 128));
            let pscale = choose_roblox_scale(requested_scale, pw, ph);
            let pscaled = port_dir.join(format!("{id}_portrait_{pscale}x.png"));
            let (psw, psh) = nearest_scale_png_file(&p1x, &pscaled, pscale)?;
            scan_png(&pscaled);
            portrait_out = Some(json!({
                "1x_path": rel_str(project_root, &p1x),
                "scaled_path": rel_str(project_root, &pscaled),
                "native_size": [pw, ph],
                "scaled_size": [psw, psh],
                "scale": pscale,
                "resample_enum": "Enum.ResamplerMode.Pixelated",
            }));
        }
    }

    if trimmed_path.exists() {
        let _ = std::fs::remove_file(&trimmed_path);
    }

    Ok(json!({
        "ok": safety_passed,
        "workflow": "single-sheet-character",
        "id": id,
        "title": title,
        "raw_sheet": sheet_rel,
        "trimmed_size": [tw, th],
        "grid": [cols, rows],
        "key_color": key_color,
        "lattice_step": effective_step,
        "palette_json": rel_str(project_root, &palette_json_path),
        "out_dir": out_dir_rel,
        "rows": row_outputs,
        "cells": cells_out,
        "release_anchor": primary_release_anchor,
        "vfx_separation_qc": vfx_separation_qc,
        "portrait": portrait_out,
        "roblox": {
            "resample_mode": "Pixelated",
            "resample_enum": "Enum.ResamplerMode.Pixelated",
            "max_dimension": ROBLOX_MAX_DIM,
        },
        "content_safety": {
            "passed": safety_passed,
            "checked": safety_results.len(),
            "results": safety_results,
        }
    }))
}

/// CLI entrypoint: `openro-rs pixel-slice --sheet <rel.png> --out-dir <rel> [--id <slug>] [--title <title>] [--rows 2] [--cols 4] [--key-color auto|green|magenta] [--lattice-step 6] [--colors 32] [--scale 4..8] [--portrait <rel.png>] [--project <dir>] [--overwrite]`
pub fn cli_slice(args: &[String]) -> Result<String, String> {
    let mut body = Map::new();
    let mut project_dir: Option<PathBuf> = None;

    let mut i = 0usize;
    while i < args.len() {
        match args[i].as_str() {
            "--help" | "-h" => {
                return Ok("Usage: openro-rs pixel-slice --sheet <raw-4x2.png> --out-dir <rel-dir> [--id <slug>] [--title <title>] [--rows 2] [--cols 4] [--key-color auto|green|magenta] [--key-quality dominance|hard|soft|auto] [--slice ownership|grid] [--lattice-step <N>] [--colors 32] [--scale <4..8>] [--portrait <rel.png>] [--project <dir>] [--overwrite]".to_string());
            }
            "--sheet" | "--input" | "-i" => {
                i += 1;
                body.insert("sheet_path".into(), json!(args.get(i).ok_or("--sheet requires a path")?));
            }
            "--out-dir" | "--output-dir" | "-o" => {
                i += 1;
                body.insert("out_dir".into(), json!(args.get(i).ok_or("--out-dir requires a path")?));
            }
            "--project" | "-p" => {
                i += 1;
                project_dir = Some(PathBuf::from(args.get(i).ok_or("--project requires a path")?));
            }
            "--id" | "--slug" => {
                i += 1;
                body.insert("id".into(), json!(args.get(i).ok_or("--id requires a value")?));
            }
            "--title" => {
                i += 1;
                body.insert("title".into(), json!(args.get(i).ok_or("--title requires a value")?));
            }
            "--rows" => {
                i += 1;
                let n: u32 = args.get(i).ok_or("--rows requires an integer")?.parse().map_err(|_| "invalid --rows")?;
                body.insert("rows".into(), json!(n));
            }
            "--cols" => {
                i += 1;
                let n: u32 = args.get(i).ok_or("--cols requires an integer")?.parse().map_err(|_| "invalid --cols")?;
                body.insert("cols".into(), json!(n));
            }
            "--key-color" => {
                i += 1;
                body.insert("key_color".into(), json!(args.get(i).ok_or("--key-color requires a value")?));
            }
            "--key-quality" => {
                i += 1;
                body.insert("key_quality".into(), json!(args.get(i).ok_or("--key-quality requires a value")?));
            }
            "--slice" => {
                i += 1;
                body.insert("slice".into(), json!(args.get(i).ok_or("--slice requires a value")?));
            }
            "--lattice-step" | "--pixel-step" | "--period" => {
                i += 1;
                let n: u32 = args.get(i).ok_or("--lattice-step requires an integer")?.parse().map_err(|_| "invalid --lattice-step")?;
                body.insert("lattice_step".into(), json!(n));
            }
            "--colors" => {
                i += 1;
                let n: u32 = args.get(i).ok_or("--colors requires an integer")?.parse().map_err(|_| "invalid --colors")?;
                body.insert("colors".into(), json!(n));
            }
            "--scale" | "-s" => {
                i += 1;
                let n: u32 = args.get(i).ok_or("--scale requires an integer")?.parse().map_err(|_| "invalid --scale")?;
                body.insert("scale".into(), json!(n));
            }
            "--portrait" => {
                i += 1;
                body.insert("portrait_path".into(), json!(args.get(i).ok_or("--portrait requires a path")?));
            }
            "--overwrite" => {
                body.insert("overwrite".into(), json!(true));
            }
            other => return Err(format!("unknown argument '{other}'")),
        }
        i += 1;
    }

    let root = match project_dir {
        Some(p) => p,
        None => std::env::current_dir().map_err(|e| format!("current_dir: {e}"))?,
    };
    let res = slice_single_sheet(&root, &Value::Object(body))?;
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
