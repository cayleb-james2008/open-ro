//! Headless Blender UV-textured stylized mesh pipeline for Roblox (`POST /api/tools/blender/generate`).
//!
//! Accepts either:
//! - a structured description `{ name, parts: [{ shape, size, pos, rot, color, glow? }], ... }`, or
//! - an agent-written Python `bpy` `script` (or both).
//!
//! Pipeline inside headless Blender:
//! build -> smart UV unwrap + island pack -> Cycles bake of diffuse colour x ambient occlusion
//! (warm shadow tint) to PNG -> export Y-up OBJ in studs (+ separate `<name>_glow` OBJ/PNG when
//! glow parts exist) -> `<name>.manifest.json` + merged `manifest.json` -> 2-angle preview PNGs.
//! Meshes exceeding 20,000 triangles are hard-refused before unwrapping/baking.

use serde_json::{json, Map, Value};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use crate::library::{detect_blender, mesh_assets_dir};

/// Hard Roblox mesh triangle limit enforced by this pipeline.
pub const MAX_TRIS: u64 = 20_000;

/// Maximum execution time (seconds) for headless Blender runs and agent scripts.
pub const SCRIPT_TIMEOUT_SECS: u64 = 90;

/// Maximum byte length of an agent-supplied `bpy` script.
const MAX_SCRIPT_BYTES: usize = 256 * 1024;

/// Maximum number of structured parts accepted in a single request.
const MAX_PARTS: usize = 500;

/// Supported primitive shapes in structured `parts` descriptions.
pub const SUPPORTED_SHAPES: &[&str] = &["box", "cylinder", "cone", "sphere", "wedge", "torus"];

/// Best-effort denylist of tokens refused in agent-supplied `bpy` scripts.
/// Documented as best-effort defense-in-depth alongside the 90 s timeout and isolated scratch cwd.
pub const SCRIPT_DENYLIST: &[&str] = &[
    "os.system",
    "subprocess",
    "socket",
    "urllib",
    "shutil.rmtree",
    "__import__",
    "os.popen",
    "os.exec",
    "os.spawn",
    "importlib",
    "ctypes",
    "http.client",
];

pub(crate) const MESH_LIB_PY: &str = include_str!("mesh_lib.py");
const PNG_MAGIC: &[u8; 8] = b"\x89PNG\r\n\x1a\n";

static RUN_COUNTER: AtomicU64 = AtomicU64::new(1);
static MANIFEST_LOCK: Mutex<()> = Mutex::new(());

/// RAII cleanup guard for an isolated scratch directory.
struct ScratchGuard(PathBuf);

impl Drop for ScratchGuard {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Return Blender availability and mesh pipeline capabilities for `GET /api/tools/blender/status`.
pub fn blender_status(blender_override: Option<&str>) -> Value {
    let det = detect_blender(blender_override);
    json!({
        "ok": true,
        "available": det.detected,
        "blender_detected": det.detected,
        "blender_path": det.path,
        "blender_version": det.version,
        "max_tris": MAX_TRIS,
        "script_timeout_secs": SCRIPT_TIMEOUT_SECS,
        "supported_shapes": SUPPORTED_SHAPES,
        "modes": ["parts", "script", "forma", "preset"],
        "forma": crate::forma::status(),
        "units": "studs",
        "up_axis": "Y",
    })
}

/// Validate an agent-supplied `bpy` script against the best-effort safety denylist and size cap.
pub fn validate_script(script: &str) -> Result<(), String> {
    if script.trim().is_empty() {
        return Err("script must not be empty".to_string());
    }
    if script.len() > MAX_SCRIPT_BYTES {
        return Err(format!(
            "script is too large ({} bytes; maximum is {} bytes)",
            script.len(),
            MAX_SCRIPT_BYTES
        ));
    }
    for banned in SCRIPT_DENYLIST {
        if script.contains(banned) {
            return Err(format!(
                "script refused: '{banned}' is not allowed in Blender mesh scripts"
            ));
        }
    }
    Ok(())
}

/// Normalize a mesh name into a safe lowercase slug preserving underscores and hyphens.
pub fn slug_for_mesh_name(raw: Option<&str>) -> String {
    let base = raw.unwrap_or("mesh").trim();
    let stripped = base
        .strip_suffix(".obj")
        .or_else(|| base.strip_suffix(".OBJ"))
        .unwrap_or(base);
    let mut slug = String::new();
    let mut prev_sep = false;
    for ch in stripped.chars() {
        if ch.is_ascii_alphanumeric() {
            slug.push(ch.to_ascii_lowercase());
            prev_sep = false;
        } else if (ch == '_' || ch == '-' || ch.is_whitespace()) && !prev_sep && !slug.is_empty() {
            slug.push(if ch == '-' { '-' } else { '_' });
            prev_sep = true;
        }
        if slug.len() >= 64 {
            break;
        }
    }
    let clean = slug.trim_matches(|c| c == '_' || c == '-');
    if clean.is_empty() {
        "mesh".to_string()
    } else {
        clean.to_string()
    }
}

/// Validate a hex colour string (`#RGB`, `RGB`, `#RRGGBB`, or `RRGGBB`) and normalize to `#rrggbb`.
pub fn validate_hex_color(raw: &str) -> Result<String, String> {
    let trimmed = raw.trim().strip_prefix('#').unwrap_or(raw.trim());
    let expanded = if trimmed.len() == 3 {
        let mut s = String::with_capacity(6);
        for c in trimmed.chars() {
            s.push(c);
            s.push(c);
        }
        s
    } else if trimmed.len() == 6 {
        trimmed.to_string()
    } else {
        return Err(format!(
            "colour '{raw}' is not a valid hex colour (expected #RRGGBB or #RGB)"
        ));
    };
    if !expanded.chars().all(|c| c.is_ascii_hexdigit()) {
        return Err(format!(
            "colour '{raw}' is not a valid hex colour (expected #RRGGBB or #RGB)"
        ));
    }
    Ok(format!("#{}", expanded.to_ascii_lowercase()))
}

fn parse_vec3(val: &Value, field: &str, positive_only: bool) -> Result<[f64; 3], String> {
    let arr = val
        .as_array()
        .ok_or_else(|| format!("'{field}' must be an array of 3 numbers"))?;
    if arr.len() != 3 {
        return Err(format!(
            "'{field}' must have exactly 3 numbers, got {}",
            arr.len()
        ));
    }
    let mut out = [0.0_f64; 3];
    for (i, item) in arr.iter().enumerate() {
        let n = item
            .as_f64()
            .ok_or_else(|| format!("'{field}[{i}]' must be a number"))?;
        if !n.is_finite() {
            return Err(format!("'{field}[{i}]' must be a finite number"));
        }
        if positive_only {
            if n <= 0.0 || n > 10_000.0 {
                return Err(format!(
                    "'{field}[{i}]' must be greater than 0 and at most 10000 studs"
                ));
            }
        } else if !(-100_000.0..=100_000.0).contains(&n) {
            return Err(format!(
                "'{field}[{i}]' is out of range (-100000..=100000)"
            ));
        }
        out[i] = n;
    }
    Ok(out)
}

fn normalize_shape(raw: &str) -> Result<&'static str, String> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "box" | "cube" => Ok("box"),
        "cylinder" | "cyl" => Ok("cylinder"),
        "cone" => Ok("cone"),
        "sphere" => Ok("sphere"),
        "wedge" => Ok("wedge"),
        "torus" => Ok("torus"),
        other => Err(format!(
            "unknown part shape '{other}' (expected one of: box, cylinder, cone, sphere, wedge, torus)"
        )),
    }
}

fn parse_parts(val: &Value) -> Result<Vec<Value>, String> {
    let arr = val
        .as_array()
        .ok_or_else(|| "'parts' must be an array of part objects".to_string())?;
    if arr.len() > MAX_PARTS {
        return Err(format!(
            "too many parts ({}; maximum is {MAX_PARTS})",
            arr.len()
        ));
    }
    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        let obj = item
            .as_object()
            .ok_or_else(|| format!("parts[{idx}] must be an object"))?;
        let shape_raw = obj
            .get("shape")
            .and_then(|v| v.as_str())
            .ok_or_else(|| format!("parts[{idx}] is missing a 'shape' string"))?;
        let shape = normalize_shape(shape_raw)?;
        let size = match obj.get("size") {
            Some(v) => parse_vec3(v, &format!("parts[{idx}].size"), true)?,
            None => [1.0, 1.0, 1.0],
        };
        let pos = match obj.get("pos").or_else(|| obj.get("position")) {
            Some(v) => parse_vec3(v, &format!("parts[{idx}].pos"), false)?,
            None => [0.0, 0.0, 0.0],
        };
        let rot = match obj.get("rot").or_else(|| obj.get("rotation")) {
            Some(v) => parse_vec3(v, &format!("parts[{idx}].rot"), false)?,
            None => [0.0, 0.0, 0.0],
        };
        let color = match obj.get("color").or_else(|| obj.get("colour")) {
            Some(v) => {
                let s = v
                    .as_str()
                    .ok_or_else(|| format!("parts[{idx}].color must be a hex colour string"))?;
                validate_hex_color(s)?
            }
            None => "#b8b8c0".to_string(),
        };
        let glow = match obj.get("glow") {
            Some(v) => v
                .as_bool()
                .ok_or_else(|| format!("parts[{idx}].glow must be a boolean"))?,
            None => false,
        };
        let segments = match obj.get("segments") {
            Some(v) if !v.is_null() => {
                let n = v
                    .as_u64()
                    .ok_or_else(|| format!("parts[{idx}].segments must be a positive integer"))?;
                if !(3..=64).contains(&n) {
                    return Err(format!("parts[{idx}].segments must be between 3 and 64"));
                }
                Some(n)
            }
            _ => None,
        };
        let tube = match obj.get("tube") {
            Some(v) if !v.is_null() => {
                let t = v
                    .as_f64()
                    .ok_or_else(|| format!("parts[{idx}].tube must be a positive number"))?;
                if !t.is_finite() || t <= 0.0 {
                    return Err(format!("parts[{idx}].tube must be greater than 0"));
                }
                Some(t)
            }
            _ => None,
        };
        if shape == "torus" {
            let tube_d = tube.unwrap_or(size[1]);
            if size[0].min(size[2]) <= tube_d {
                return Err(format!(
                    "parts[{idx}] torus size [{}, {}, {}] is invalid: outer X and Z diameters must exceed tube thickness ({tube_d})",
                    size[0], size[1], size[2]
                ));
            }
        }
        out.push(json!({
            "shape": shape,
            "size": size,
            "pos": pos,
            "rot": rot,
            "color": color,
            "glow": glow,
            "segments": segments,
            "tube": tube,
        }));
    }
    Ok(out)
}

fn parse_anchors(val: Option<&Value>) -> Result<Vec<Value>, String> {
    let Some(v) = val else {
        return Ok(Vec::new());
    };
    if v.is_null() {
        return Ok(Vec::new());
    }
    let arr = v
        .as_array()
        .ok_or_else(|| "'anchors' must be an array of { name, pos } objects".to_string())?;
    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        let obj = item
            .as_object()
            .ok_or_else(|| format!("anchors[{idx}] must be an object"))?;
        let name = obj
            .get("name")
            .and_then(|s| s.as_str())
            .map(str::trim)
            .filter(|s| !s.is_empty() && s.len() <= 64)
            .ok_or_else(|| format!("anchors[{idx}].name must be a non-empty string (<=64 chars)"))?;
        let pos_v = obj
            .get("pos")
            .ok_or_else(|| format!("anchors[{idx}] is missing 'pos'"))?;
        let pos = parse_vec3(pos_v, &format!("anchors[{idx}].pos"), false)?;
        out.push(json!({ "name": name, "pos": pos }));
    }
    Ok(out)
}

fn validate_rel_segment(seg: &str) -> Result<(), String> {
    if seg.is_empty() || seg.len() > 64 {
        return Err("path segment must be 1..=64 characters".to_string());
    }
    if seg == "." || seg == ".." || seg.starts_with('.') {
        return Err(format!("invalid path segment '{seg}'"));
    }
    if !seg
        .chars()
        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '_'))
    {
        return Err(format!(
            "invalid path segment '{seg}': only ASCII letters, digits, '.', '-', '_' allowed"
        ));
    }
    Ok(())
}

/// Resolve an optional relative `out_dir` under `<data_dir>/meshes-out` (or the default
/// `<data_dir>/game-assets/meshes` when omitted).
fn resolve_out_dir(
    data_dir: &Path,
    out_dir_opt: Option<&str>,
) -> Result<(PathBuf, Option<String>), String> {
    let Some(raw) = out_dir_opt.map(str::trim).filter(|s| !s.is_empty()) else {
        let dir = mesh_assets_dir(data_dir);
        std::fs::create_dir_all(&dir).map_err(|e| format!("create mesh assets dir: {e}"))?;
        let canon = std::fs::canonicalize(&dir)
            .map_err(|e| format!("canonicalize mesh assets dir: {e}"))?;
        return Ok((canon, None));
    };
    if raw.len() > 160
        || raw.contains('\0')
        || raw.contains('\\')
        || raw.contains(':')
        || raw.starts_with('/')
    {
        return Err(format!(
            "invalid out_dir '{raw}': must be a relative path under meshes-out without traversal"
        ));
    }
    let mut clean_segs: Vec<&str> = Vec::new();
    for seg in raw.split('/') {
        if seg.is_empty() {
            continue;
        }
        validate_rel_segment(seg).map_err(|e| format!("invalid out_dir '{raw}': {e}"))?;
        clean_segs.push(seg);
    }
    if clean_segs.is_empty() || clean_segs.len() > 8 {
        return Err(format!(
            "invalid out_dir '{raw}': expected 1..=8 relative path segments"
        ));
    }
    let rel_norm = clean_segs.join("/");
    let base = data_dir.join("meshes-out");
    std::fs::create_dir_all(&base).map_err(|e| format!("create meshes-out dir: {e}"))?;
    let canon_base =
        std::fs::canonicalize(&base).map_err(|e| format!("canonicalize meshes-out dir: {e}"))?;
    let mut target = canon_base.clone();
    for seg in &clean_segs {
        target.push(seg);
    }
    std::fs::create_dir_all(&target).map_err(|e| format!("create out_dir '{rel_norm}': {e}"))?;
    let canon_target =
        std::fs::canonicalize(&target).map_err(|e| format!("canonicalize out_dir: {e}"))?;
    if !canon_target.starts_with(&canon_base) {
        return Err("out_dir escapes meshes-out directory".to_string());
    }
    Ok((canon_target, Some(rel_norm)))
}

fn mime_for_mesh_ext(filename: &str) -> Result<&'static str, String> {
    let lower = filename.to_ascii_lowercase();
    if lower.ends_with(".obj") {
        Ok("text/plain; charset=utf-8")
    } else if lower.ends_with(".mesh") {
        Ok("application/octet-stream")
    } else if lower.ends_with(".glb") {
        Ok("model/gltf-binary")
    } else if lower.ends_with(".png") {
        Ok("image/png")
    } else if lower.ends_with(".json") {
        Ok("application/json; charset=utf-8")
    } else {
        Err(format!(
            "mesh asset '{filename}' must end with .mesh, .obj, .glb, .png, or .json"
        ))
    }
}

/// Safely read a generated mesh asset (`.obj`, `.png`, or `.json`) for `GET /api/assets/meshes/:file`.
/// Supports flat files in `<data_dir>/game-assets/meshes/` as well as `out/<rel>/<file>` in
/// `<data_dir>/meshes-out/`.
pub fn read_mesh_asset(
    data_dir: &Path,
    raw_file: &str,
) -> Result<(Vec<u8>, &'static str), String> {
    let trimmed = raw_file.trim();
    if trimmed.is_empty() || trimmed.len() > 220 {
        return Err("mesh filename must be 1..=220 characters".to_string());
    }
    if trimmed.contains('\0') || trimmed.contains('\\') || trimmed.contains("..") {
        return Err(format!(
            "invalid mesh filename '{trimmed}': path traversal is forbidden"
        ));
    }

    let (base_dir, rel_path, leaf_name) = if let Some(rest) = trimmed.strip_prefix("out/") {
        let segs: Vec<&str> = rest.split('/').collect();
        if segs.is_empty() || segs.len() > 9 {
            return Err(format!("invalid mesh asset path '{trimmed}'"));
        }
        let mut rel = PathBuf::new();
        for seg in &segs {
            validate_rel_segment(seg)?;
            rel.push(seg);
        }
        let leaf = segs[segs.len() - 1].to_string();
        (data_dir.join("meshes-out"), rel, leaf)
    } else {
        if trimmed.contains('/') || trimmed.starts_with('.') {
            return Err(format!(
                "invalid mesh filename '{trimmed}': path separators or hidden files are forbidden"
            ));
        }
        if trimmed.len() > 96 {
            return Err("mesh filename must be 1..=96 characters".to_string());
        }
        if !trimmed
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '_'))
        {
            return Err(format!(
                "invalid mesh filename '{trimmed}': only ASCII letters, digits, '.', '-', '_' allowed"
            ));
        }
        (
            mesh_assets_dir(data_dir),
            PathBuf::from(trimmed),
            trimmed.to_string(),
        )
    };

    let mime = mime_for_mesh_ext(&leaf_name)?;
    let mut walk = base_dir.clone();
    for seg in rel_path.components() {
        walk.push(seg);
        if let Ok(meta) = std::fs::symlink_metadata(&walk) {
            if meta.file_type().is_symlink() {
                return Err(format!("mesh asset path '{trimmed}' is a symlink"));
            }
        }
    }
    let canon_dir = std::fs::canonicalize(&base_dir)
        .map_err(|_| format!("mesh asset '{trimmed}' not found"))?;
    let candidate = base_dir.join(&rel_path);
    let canon_file = std::fs::canonicalize(&candidate)
        .map_err(|_| format!("mesh asset '{trimmed}' not found"))?;
    if !canon_file.starts_with(&canon_dir) {
        return Err("mesh asset path escapes meshes directory".to_string());
    }
    if !canon_file.is_file() {
        return Err(format!("mesh asset '{trimmed}' not found"));
    }
    let bytes = std::fs::read(&canon_file).map_err(|e| format!("read mesh asset: {e}"))?;
    Ok((bytes, mime))
}

fn read_capped<R: Read>(mut reader: R, limit: usize) -> Vec<u8> {
    let mut out = Vec::new();
    let mut buf = [0_u8; 4096];
    while let Ok(n) = reader.read(&mut buf) {
        if n == 0 {
            break;
        }
        if out.len() < limit {
            let take = n.min(limit - out.len());
            out.extend_from_slice(&buf[..take]);
        }
    }
    out
}

fn make_absolute_path(p: &Path) -> PathBuf {
    if p.is_absolute() {
        p.to_path_buf()
    } else if let Ok(cwd) = std::env::current_dir() {
        cwd.join(p)
    } else {
        p.to_path_buf()
    }
}

fn run_blender_with_timeout(
    agent_code: bool,
    blender_exe: &str,
    script_path: &Path,
    spec_path: &Path,
    stage_dir: &Path,
    work_dir: &Path,
    timeout: Duration,
) -> Result<(std::process::ExitStatus, String, String), String> {
    let script_abs = make_absolute_path(script_path);
    let spec_abs = make_absolute_path(spec_path);
    let stage_abs = make_absolute_path(stage_dir);
    let work_abs = make_absolute_path(work_dir);
    // The spec can carry an agent-written script: Blender runs in the offline sandbox
    // with only this run's scratch folder writable.
    let scratch_abs = script_abs.parent().unwrap_or(&work_abs).to_path_buf();
    let mut child = crate::projects::guarded_script_command(
        Path::new(blender_exe),
        &scratch_abs,
        &work_abs,
        &[
            std::ffi::OsStr::new("--background"),
            std::ffi::OsStr::new("--factory-startup"),
            std::ffi::OsStr::new("--python-exit-code"),
            std::ffi::OsStr::new("1"),
            std::ffi::OsStr::new("--python"),
            script_abs.as_os_str(),
            std::ffi::OsStr::new("--"),
            spec_abs.as_os_str(),
            stage_abs.as_os_str(),
        ],
        agent_code,
    )?
        .current_dir(&work_abs)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("failed to start Blender ({blender_exe}): {e}"))?;

    let stdout_pipe = child.stdout.take();
    let stderr_pipe = child.stderr.take();
    let out_handle = std::thread::spawn(move || {
        stdout_pipe
            .map(|r| read_capped(r, 256 * 1024))
            .unwrap_or_default()
    });
    let err_handle = std::thread::spawn(move || {
        stderr_pipe
            .map(|r| read_capped(r, 256 * 1024))
            .unwrap_or_default()
    });

    let started = Instant::now();
    let mut timed_out = false;
    let status = loop {
        match child.try_wait() {
            Ok(Some(st)) => break st,
            Ok(None) => {
                if started.elapsed() >= timeout {
                    timed_out = true;
                    let _ = child.kill();
                    break child
                        .wait()
                        .map_err(|e| format!("waiting for timed-out Blender process: {e}"))?;
                }
                std::thread::sleep(Duration::from_millis(50));
            }
            Err(e) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(format!("monitoring Blender process: {e}"));
            }
        }
    };

    let stdout = String::from_utf8_lossy(&out_handle.join().unwrap_or_default()).into_owned();
    let stderr = String::from_utf8_lossy(&err_handle.join().unwrap_or_default()).into_owned();

    if timed_out {
        return Err(format!(
            "Blender timed out after {} seconds and was stopped",
            timeout.as_secs()
        ));
    }
    Ok((status, stdout, stderr))
}

fn move_file_overwrite(src: &Path, dst: &Path) -> Result<(), String> {
    if dst.exists() {
        let _ = std::fs::remove_file(dst);
    }
    if std::fs::rename(src, dst).is_err() {
        std::fs::copy(src, dst).map_err(|e| format!("copy {} to {}: {e}", src.display(), dst.display()))?;
        let _ = std::fs::remove_file(src);
    }
    Ok(())
}

pub(crate) fn merge_dir_manifest(out_dir: &Path, slug: &str, entry: &Value) -> Result<PathBuf, String> {
    let _guard = MANIFEST_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let manifest_path = out_dir.join("manifest.json");
    let mut root: Map<String, Value> = if manifest_path.is_file() {
        std::fs::read_to_string(&manifest_path)
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
            .and_then(|v| v.as_object().cloned())
            .unwrap_or_default()
    } else {
        Map::new()
    };
    root.insert(slug.to_string(), entry.clone());
    let serialized = serde_json::to_string_pretty(&Value::Object(root))
        .map_err(|e| format!("serialize manifest.json: {e}"))?;
    let seq = RUN_COUNTER.fetch_add(1, Ordering::Relaxed);
    let tmp = out_dir.join(format!(".manifest.json.tmp.{seq}"));
    std::fs::write(&tmp, serialized).map_err(|e| format!("write temp manifest.json: {e}"))?;
    move_file_overwrite(&tmp, &manifest_path)?;
    Ok(manifest_path)
}

fn check_png_file(path: &Path, label: &str) -> Result<(), String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read {label}: {e}"))?;
    if bytes.len() < 64 || !bytes.starts_with(PNG_MAGIC) {
        return Err(format!("Blender produced an invalid PNG for {label}"));
    }
    Ok(())
}

fn check_obj_has_uvs(path: &Path, label: &str) -> Result<(), String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("read {label}: {e}"))?;
    let has_v = text.lines().any(|l| l.starts_with("v "));
    let has_vt = text.lines().any(|l| l.starts_with("vt "));
    if !has_v || !has_vt {
        return Err(format!(
            "exported OBJ for {label} is missing vertices or UV coordinates"
        ));
    }
    Ok(())
}

fn check_roblox_mesh_v2(path: &Path, label: &str) -> Result<(), String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read {label}: {e}"))?;
    if bytes.len() < 25 || !bytes.starts_with(b"version 2.00\n") {
        return Err(format!(
            "exported Roblox binary .mesh for {label} is invalid (missing version 2.00 header)"
        ));
    }
    Ok(())
}

fn check_glb_file(path: &Path, label: &str) -> Result<(), String> {
    let bytes = std::fs::read(path).map_err(|e| format!("read {label}: {e}"))?;
    if bytes.len() < 12 || !bytes.starts_with(b"glTF") {
        return Err(format!(
            "exported GLB for {label} is invalid (missing glTF magic header)"
        ));
    }
    Ok(())
}

/// Generate a UV-textured, Cycles-baked stylized mesh (plus optional glow mesh, manifest, and
/// 2-angle preview PNGs) via headless Blender.
pub fn generate(
    data_dir: &Path,
    req: &Value,
    blender_override: Option<&str>,
) -> Result<Value, String> {
    let started = Instant::now();
    let req_obj = req
        .as_object()
        .ok_or_else(|| "request body must be a JSON object".to_string())?;

    let parts_opt = match req_obj.get("parts") {
        Some(v) if !v.is_null() => Some(parse_parts(v)?),
        _ => None,
    };
    let script_opt = match req_obj.get("script") {
        Some(v) if !v.is_null() => {
            let s = v
                .as_str()
                .ok_or_else(|| "'script' must be a string".to_string())?;
            validate_script(s)?;
            Some(s.to_string())
        }
        _ => None,
    };

    let has_parts = parts_opt.as_ref().is_some_and(|p| !p.is_empty());
    let has_script = script_opt.is_some();
    if !has_parts && !has_script {
        return Err(
            "provide at least one item in 'parts', or a non-empty 'script' to build a mesh"
                .to_string(),
        );
    }
    let mode = match (has_parts, has_script) {
        (true, true) => "hybrid",
        (true, false) => "structured",
        (false, true) => "script",
        (false, false) => unreachable!(),
    };

    let slug = slug_for_mesh_name(req_obj.get("name").and_then(|v| v.as_str()));
    let anchors = parse_anchors(req_obj.get("anchors"))?;

    let bevel = match req_obj.get("bevel") {
        Some(v) if !v.is_null() => {
            let b = v
                .as_f64()
                .ok_or_else(|| "'bevel' must be a number".to_string())?;
            if !b.is_finite() || !(0.0..=2.0).contains(&b) {
                return Err("'bevel' must be between 0 and 2 studs".to_string());
            }
            b
        }
        _ => 0.03,
    };

    let texture_size = match req_obj.get("texture_size") {
        Some(v) if !v.is_null() => {
            let n = v
                .as_u64()
                .ok_or_else(|| "'texture_size' must be an integer".to_string())?;
            if !(64..=2048).contains(&n) {
                return Err("'texture_size' must be between 64 and 2048 pixels".to_string());
            }
            n
        }
        _ => 1024,
    };

    let ao_strength = match req_obj.get("ao_strength") {
        Some(v) if !v.is_null() => {
            let a = v
                .as_f64()
                .ok_or_else(|| "'ao_strength' must be a number".to_string())?;
            if !a.is_finite() || !(0.0..=1.0).contains(&a) {
                return Err("'ao_strength' must be between 0 and 1".to_string());
            }
            a
        }
        _ => 0.75,
    };

    let render_preview = req_obj
        .get("preview")
        .or_else(|| req_obj.get("render_preview"))
        .and_then(|v| v.as_bool())
        .unwrap_or(true);

    let preview_size = match req_obj.get("preview_size") {
        Some(v) if !v.is_null() => {
            let n = v
                .as_u64()
                .ok_or_else(|| "'preview_size' must be an integer".to_string())?;
            if !(64..=1024).contains(&n) {
                return Err("'preview_size' must be between 64 and 1024 pixels".to_string());
            }
            n
        }
        _ => 480,
    };

    let timeout_secs = match req_obj.get("timeout_secs") {
        Some(v) if !v.is_null() => {
            let n = v
                .as_u64()
                .ok_or_else(|| "'timeout_secs' must be an integer".to_string())?;
            if !(1..=SCRIPT_TIMEOUT_SECS).contains(&n) {
                return Err(format!(
                    "'timeout_secs' must be between 1 and {SCRIPT_TIMEOUT_SECS} seconds"
                ));
            }
            n
        }
        _ => SCRIPT_TIMEOUT_SECS,
    };

    let out_dir_str = match req_obj.get("out_dir") {
        Some(v) if !v.is_null() => Some(
            v.as_str()
                .ok_or_else(|| "'out_dir' must be a relative path string".to_string())?,
        ),
        _ => None,
    };
    let (out_dir, out_dir_rel) = resolve_out_dir(data_dir, out_dir_str)?;

    let det = detect_blender(blender_override);
    let blender_exe = det.path.as_deref().ok_or_else(|| {
        "Blender is not installed or could not be found; install Blender to build UV-textured meshes"
            .to_string()
    })?;

    let now_ms = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis();
    let seq = RUN_COUNTER.fetch_add(1, Ordering::Relaxed);
    let scratch_root = make_absolute_path(
        &data_dir
            .join("meshes-scratch")
            .join(format!("run-{now_ms}-{seq}")),
    );
    let stage_dir = scratch_root.join("stage");
    let work_dir = scratch_root.join("work");
    std::fs::create_dir_all(&stage_dir).map_err(|e| format!("create scratch stage dir: {e}"))?;
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("create scratch work dir: {e}"))?;
    let _guard = ScratchGuard(scratch_root.clone());

    let script_path = scratch_root.join("mesh_lib.py");
    let spec_path = scratch_root.join("spec.json");
    std::fs::write(&script_path, MESH_LIB_PY)
        .map_err(|e| format!("write Blender mesh helper: {e}"))?;

    let spec = json!({
        "slug": slug,
        "parts": parts_opt.unwrap_or_default(),
        "script": script_opt,
        "anchors": anchors,
        "bevel": bevel,
        "texture_size": texture_size,
        "ao_strength": ao_strength,
        "preview": render_preview,
        "preview_size": preview_size,
        "script_timeout_secs": timeout_secs,
    });
    let spec_bytes =
        serde_json::to_vec_pretty(&spec).map_err(|e| format!("serialize mesh spec: {e}"))?;
    std::fs::write(&spec_path, spec_bytes).map_err(|e| format!("write mesh spec: {e}"))?;

    let (status, stdout, stderr) = run_blender_with_timeout(
        spec.get("script").is_some_and(|v| !v.is_null()),
        blender_exe,
        &script_path,
        &spec_path,
        &stage_dir,
        &work_dir,
        Duration::from_secs(timeout_secs),
    )?;

    let error_file = stage_dir.join("error.txt");
    if error_file.is_file() {
        let msg = std::fs::read_to_string(&error_file)
            .unwrap_or_default()
            .trim()
            .to_string();
        if !msg.is_empty() {
            return Err(msg);
        }
    }

    if !status.success() {
        let detail = stderr
            .lines()
            .rev()
            .find(|l| {
                let t = l.trim();
                !t.is_empty() && !t.contains("DeprecationWarning")
            })
            .or_else(|| stdout.lines().rev().find(|l| !l.trim().is_empty()))
            .unwrap_or("Blender exited with an error");
        return Err(format!("Blender mesh pipeline failed: {detail}"));
    }

    let stage_manifest_path = stage_dir.join(format!("{slug}.manifest.json"));
    let manifest_raw = std::fs::read_to_string(&stage_manifest_path)
        .map_err(|_| "Blender finished without writing manifest.json".to_string())?;
    let manifest: Value = serde_json::from_str(&manifest_raw)
        .map_err(|e| format!("parse generated manifest: {e}"))?;

    let tris = manifest
        .get("tris")
        .and_then(|v| v.as_u64())
        .ok_or_else(|| "generated manifest is missing triangle count".to_string())?;
    if tris > MAX_TRIS {
        return Err(format!(
            "this mesh has {tris} triangles, over the {MAX_TRIS} triangle limit Roblox allows"
        ));
    }

    // Collect and verify every expected staged output file before moving into out_dir.
    let mut files_to_commit: Vec<String> = vec![format!("{slug}.manifest.json")];

    let obj_file = manifest
        .get("mesh")
        .and_then(|v| v.as_str())
        .map(String::from);
    let roblox_mesh_file = manifest
        .get("roblox_mesh")
        .and_then(|v| v.as_str())
        .map(String::from);
    let glb_file = manifest
        .get("glb")
        .and_then(|v| v.as_str())
        .map(String::from);
    let texture_file = manifest
        .get("texture")
        .and_then(|v| v.as_str())
        .map(String::from);
    if let Some(ref f) = obj_file {
        check_obj_has_uvs(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }
    if let Some(ref f) = roblox_mesh_file {
        check_roblox_mesh_v2(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }
    if let Some(ref f) = glb_file {
        check_glb_file(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }
    if let Some(ref f) = texture_file {
        check_png_file(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }

    let glow_obj_file = manifest
        .get("glow_mesh")
        .and_then(|v| v.as_str())
        .map(String::from);
    let glow_roblox_mesh_file = manifest
        .get("glow_roblox_mesh")
        .and_then(|v| v.as_str())
        .map(String::from);
    let glow_glb_file = manifest
        .get("glow_glb")
        .and_then(|v| v.as_str())
        .map(String::from);
    let glow_texture_file = manifest
        .get("glow_texture")
        .and_then(|v| v.as_str())
        .map(String::from);
    if let Some(ref f) = glow_obj_file {
        check_obj_has_uvs(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }
    if let Some(ref f) = glow_roblox_mesh_file {
        check_roblox_mesh_v2(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }
    if let Some(ref f) = glow_glb_file {
        check_glb_file(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }
    if let Some(ref f) = glow_texture_file {
        check_png_file(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }

    let preview_files: Vec<String> = manifest
        .get("previews")
        .and_then(|v| v.as_array())
        .map(|arr| {
            arr.iter()
                .filter_map(|x| x.as_str().map(String::from))
                .collect()
        })
        .unwrap_or_default();
    for f in &preview_files {
        check_png_file(&stage_dir.join(f), f)?;
        files_to_commit.push(f.clone());
    }

    for f in &files_to_commit {
        move_file_overwrite(&stage_dir.join(f), &out_dir.join(f))?;
    }

    let dir_manifest_path = merge_dir_manifest(&out_dir, &slug, &manifest)?;

    let url_prefix = match &out_dir_rel {
        Some(rel) => format!("/api/assets/meshes/out/{rel}"),
        None => "/api/assets/meshes".to_string(),
    };
    let mk_url = |opt: &Option<String>| opt.as_ref().map(|f| format!("{url_prefix}/{f}"));
    let mk_path = |opt: &Option<String>| {
        opt.as_ref()
            .map(|f| out_dir.join(f).to_string_lossy().into_owned())
    };

    let previews_json: Vec<Value> = preview_files
        .iter()
        .enumerate()
        .map(|(i, f)| {
            json!({
                "angle": i,
                "file": f,
                "path": out_dir.join(f).to_string_lossy().into_owned(),
                "url": format!("{url_prefix}/{f}"),
            })
        })
        .collect();
    let first_preview_url = preview_files.first().map(|f| format!("{url_prefix}/{f}"));
    let manifest_file = format!("{slug}.manifest.json");

    let mut out = json!({
        "ok": true,
        "mode": mode,
        "name": slug,
        "blender_used": true,
        "blender_version": det.version,
        "units": "studs",
        "up_axis": "Y",
        "out_dir": out_dir.to_string_lossy().into_owned(),
        "out_dir_rel": out_dir_rel,
        "tris": tris,
        "solid_tris": manifest.get("solid_tris").and_then(|v| v.as_u64()).unwrap_or(0),
        "glow_tris": manifest.get("glow_tris").and_then(|v| v.as_u64()).unwrap_or(0),
        "max_tris": MAX_TRIS,
        "size": manifest.get("size").cloned().unwrap_or(Value::Null),
        "bbox": manifest.get("bbox").cloned().unwrap_or(Value::Null),
        "anchors": manifest.get("anchors").cloned().unwrap_or(json!([])),
        "obj_file": obj_file,
        "obj_path": mk_path(&obj_file),
        "obj_url": mk_url(&obj_file),
        "texture_file": texture_file,
        "texture_path": mk_path(&texture_file),
        "texture_url": mk_url(&texture_file),
        "glow_obj_file": glow_obj_file,
        "glow_obj_path": mk_path(&glow_obj_file),
        "glow_obj_url": mk_url(&glow_obj_file),
        "glow_texture_file": glow_texture_file,
        "glow_texture_path": mk_path(&glow_texture_file),
        "glow_texture_url": mk_url(&glow_texture_file),
        "manifest_file": manifest_file,
        "manifest_path": out_dir.join(&manifest_file).to_string_lossy().into_owned(),
        "manifest_url": format!("{url_prefix}/{manifest_file}"),
        "dir_manifest_file": "manifest.json",
        "dir_manifest_path": dir_manifest_path.to_string_lossy().into_owned(),
        "dir_manifest_url": format!("{url_prefix}/manifest.json"),
        "previews": previews_json,
        "preview_url": first_preview_url,
        "manifest": manifest,
        "elapsed_ms": started.elapsed().as_millis() as u64,
    });
    if let Some(m) = out.as_object_mut() {
        m.insert("roblox_mesh_file".into(), json!(roblox_mesh_file));
        m.insert("roblox_mesh_path".into(), json!(mk_path(&roblox_mesh_file)));
        m.insert("roblox_mesh_url".into(), json!(mk_url(&roblox_mesh_file)));
        m.insert("glb_file".into(), json!(glb_file));
        m.insert("glb_path".into(), json!(mk_path(&glb_file)));
        m.insert("glb_url".into(), json!(mk_url(&glb_file)));
        m.insert("glow_roblox_mesh_file".into(), json!(glow_roblox_mesh_file));
        m.insert("glow_roblox_mesh_path".into(), json!(mk_path(&glow_roblox_mesh_file)));
        m.insert("glow_roblox_mesh_url".into(), json!(mk_url(&glow_roblox_mesh_file)));
        m.insert("glow_glb_file".into(), json!(glow_glb_file));
        m.insert("glow_glb_path".into(), json!(mk_path(&glow_glb_file)));
        m.insert("glow_glb_url".into(), json!(mk_url(&glow_glb_file)));
    }
    Ok(out)
}

/// Generate a Blender mesh via `generate(...)` and, when `project_root` is provided,
/// also copy outputs into `<project_root>/assets/meshes/`, update its merged `manifest.json`,
/// and regenerate `<project_root>/src/shared/AssetIds.luau` with stud bbox metadata.
pub fn generate_for_project(
    data_dir: &Path,
    project_root: Option<&Path>,
    req: &Value,
    blender_override: Option<&str>,
) -> Result<Value, String> {
    if req.get("forma").is_some_and(|v| !v.is_null()) {
        return crate::forma::generate_for_project(data_dir, project_root, req);
    }
    let mut res = generate(data_dir, req, blender_override)?;
    let Some(root) = project_root else {
        return Ok(res);
    };
    let proj_meshes = root.join("assets").join("meshes");
    std::fs::create_dir_all(&proj_meshes)
        .map_err(|e| format!("create project meshes dir: {e}"))?;
    let mut copied = Vec::new();
    for key in [
        "obj_path",
        "roblox_mesh_path",
        "glb_path",
        "texture_path",
        "glow_obj_path",
        "glow_roblox_mesh_path",
        "glow_glb_path",
        "glow_texture_path",
        "manifest_path",
    ] {
        if let Some(src_str) = res.get(key).and_then(Value::as_str) {
            let src = Path::new(src_str);
            if let Some(fname) = src.file_name() {
                if src.is_file() {
                    let dst = proj_meshes.join(fname);
                    std::fs::copy(src, &dst)
                        .map_err(|e| format!("copy mesh asset to project: {e}"))?;
                    copied.push(format!("assets/meshes/{}", fname.to_string_lossy()));
                }
            }
        }
    }
    if let (Some(slug), Some(manifest)) = (res.get("name").and_then(Value::as_str), res.get("manifest")) {
        let _ = merge_dir_manifest(&proj_meshes, slug, manifest);
    }
    let cg_args = if root.join("src/shared/content/AssetIds.luau").is_file() {
        json!({ "out": "src/shared/content/AssetIds.luau" })
    } else {
        json!({})
    };
    let codegen = crate::opencloud::assets_codegen(root, &cg_args).ok();
    if let Some(obj) = res.as_object_mut() {
        obj.insert("project_files".into(), json!(copied));
        obj.insert("project_manifest".into(), json!("assets/meshes/manifest.json"));
        if let Some(cg) = codegen {
            obj.insert("asset_ids_luau".into(), cg);
        }
    }
    Ok(res)
}

const ARENA_FLOOR_ARCANE_PY: &str = r##"import math, sys
from PIL import Image, ImageDraw

out_path = sys.argv[1]
size = 1024
img = Image.new("RGBA", (size, size), (14, 24, 68, 255))
d = ImageDraw.Draw(img)

tile = 128
for row in range(size // tile):
    for col in range(size // tile):
        alt = (row + col) % 2 == 0
        c = (18, 33, 92, 255) if alt else (11, 21, 64, 255)
        x0, y0 = col * tile, row * tile
        d.rectangle((x0, y0, x0 + tile - 1, y0 + tile - 1), fill=c)
        d.rectangle((x0 + 4, y0 + 4, x0 + tile - 5, y0 + tile - 5), outline=(34, 64, 148, 120), width=2)

# Geometric sapphire-cyan arcane compass & concentric rings (original geometric motifs, zero text)
cx = cy = size // 2
for r, col, w in [(470, (44, 118, 232, 200), 6), (446, (56, 189, 248, 220), 4), (310, (56, 189, 248, 235), 5), (170, (99, 230, 255, 240), 4)]:
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=w)

for idx in range(8):
    ang = idx * math.pi / 4.0
    x1 = cx + int(math.cos(ang) * 446)
    y1 = cy + int(math.sin(ang) * 446)
    x2 = cx + int(math.cos(ang) * 170)
    y2 = cy + int(math.sin(ang) * 170)
    d.line([(x2, y2), (x1, y1)], fill=(56, 189, 248, 165), width=3)

# Corner diamond studs on tile intersections
for k in range(0, size + 1, tile):
    for m in range(0, size + 1, tile):
        pts = [(k, m - 6), (k + 6, m), (k, m + 6), (k - 6, m)]
        d.polygon(pts, fill=(94, 214, 255, 190))

img.save(out_path, "PNG", optimize=True)
"##;

const ARENA_FLOOR_ANIME_SANCTUM_PY: &str = r##"import math, sys
from PIL import Image, ImageDraw

out_path = sys.argv[1]
size = 1024
img = Image.new("RGBA", (size, size), (232, 224, 208, 255))
d = ImageDraw.Draw(img)

tile = 128
palette = [
    (238, 231, 216, 255),  # warm limestone ivory
    (226, 219, 205, 255),  # pale travertine
    (214, 220, 230, 255),  # sunlit pale slate
    (231, 226, 213, 255),  # soft sandstone
]
for row in range(size // tile):
    for col in range(size // tile):
        c = palette[(row * 3 + col) % len(palette)]
        x0, y0 = col * tile, row * tile
        d.rectangle((x0, y0, x0 + tile - 1, y0 + tile - 1), fill=c)
        # Sunlit top-left bevel + subtle warm mortar shadow (no pitch-black or neon laser lines)
        d.line([(x0 + 3, y0 + 3), (x0 + tile - 4, y0 + 3)], fill=(250, 246, 238, 210), width=3)
        d.line([(x0 + 3, y0 + 3), (x0 + 3, y0 + tile - 4)], fill=(250, 246, 238, 210), width=3)
        d.rectangle((x0, y0, x0 + tile - 1, y0 + tile - 1), outline=(176, 168, 154, 220), width=3)

# Subtle carved golden-turquoise shrine compass inlays
cx = cy = size // 2
for r, col, w in [
    (460, (196, 158, 72, 185), 5),
    (440, (56, 168, 198, 175), 3),
    (296, (196, 158, 72, 195), 5),
    (168, (56, 168, 198, 185), 4),
]:
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=w)

for idx in range(8):
    ang = idx * math.pi / 4.0
    x1 = cx + int(math.cos(ang) * 440)
    y1 = cy + int(math.sin(ang) * 440)
    x2 = cx + int(math.cos(ang) * 168)
    y2 = cy + int(math.sin(ang) * 168)
    d.line([(x2, y2), (x1, y1)], fill=(196, 158, 72, 150), width=3)

for k in range(tile, size, tile):
    for m in range(tile, size, tile):
        pts = [(k, m - 6), (k + 6, m), (k, m + 6), (k - 6, m)]
        d.polygon(pts, fill=(196, 158, 72, 200))

img.save(out_path, "PNG", optimize=True)
"##;

pub fn map_kit_prop_specs(preset: &str) -> Result<Vec<(&'static str, &'static str, &'static str)>, String> {
    let norm = preset.trim().to_ascii_lowercase().replace('_', "-");
    if norm == "anime-simulator-world" || norm == "simulator-world" || norm == "anime-simulator-plaza" {
        let shared_plaza: Vec<(&'static str, &'static str, &'static str)> =
            map_kit_prop_specs("anime-crusader-sanctum")?
                .into_iter()
                .filter(|(name, _, _)| {
                    matches!(
                        *name,
                        "anime_star_plaza_center"
                            | "anime_colonnade_arch"
                            | "anime_sakura_tree"
                            | "anime_spirit_brazier"
                            | "anime_street_lamp"
                            | "anime_vista_island"
                    )
                })
                .collect();
        let mut props: Vec<(&'static str, &'static str, &'static str)> = vec![
            (
                "sim_egg_incubator",
                "Octagonal obsidian-and-gold celestial egg incubator cradle with 3 curved containment claws, twin glowing cyan energy rings, and floating rune chevrons",
                r##"
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.60)
sapphire = make_cel_material("sapphire", "#1D4ED8", "#0F172A", "#38BDF8", 0.45)
gold = make_cel_material("gold", "#FACC15", "#92400E", "#FEF08A", 0.44)
glow = make_glow_material("glow", "#38BDF8", 4.6)

# Stepped octagonal base plinth + gold collar
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=2.7, depth=0.45, location=(0, 0, 0.225))
b1 = bpy.context.active_object; bevel_obj(b1, 0.05, 1); assign_material(b1, stone)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=2.15, depth=0.55, location=(0, 0, 0.72))
b2 = bpy.context.active_object; bevel_obj(b2, 0.05, 1); assign_material(b2, sapphire)
bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=1.85, minor_radius=0.14, location=(0, 0, 1.04))
g_ring = bpy.context.active_object; smooth_obj(g_ring); assign_material(g_ring, gold)
bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=1.52, minor_radius=0.10, location=(0, 0, 1.12))
pad_glow = bpy.context.active_object; smooth_obj(pad_glow); pad_glow['glow'] = True; assign_material(pad_glow, glow)

# 3 curved containment cradle ribs wrapping the hatch bay
for k in range(3):
    a = k * (2.0 * math.pi / 3.0)
    bm = bmesh.new()
    rings = []
    for i in range(9):
        t = i / 8.0
        r = 1.95 - 0.55 * math.sin(t * math.pi * 0.72) + (0.28 if t > 0.78 else 0.0)
        z = 0.95 + t * 3.65
        w = 0.24 * (1.0 - 0.35 * t)
        d = 0.28 * (1.0 - 0.30 * t)
        pts = [(r - d, -w, z), (r + d, -w, z), (r + d, w, z), (r - d, w, z)]
        rings.append([bm.verts.new(p) for p in pts])
    for i in range(8):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(4):
            sn = (s + 1) % 4
            bm.faces.new([r0[s], r1[s], r1[sn], r0[sn]])
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    claw = bmesh_obj(f"inc_claw_{k}", bm, gold, smooth=False)
    claw.rotation_euler = (0, 0, a)

# Floating luminous top halo & capsule spire
bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=1.35, minor_radius=0.11, location=(0, 0, 4.45))
top_r = bpy.context.active_object; smooth_obj(top_r); top_r['glow'] = True; assign_material(top_r, glow)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.65, radius2=0.08, depth=0.9, location=(0, 0, 5.10))
spire = bpy.context.active_object; bevel_obj(spire, 0.03, 1); assign_material(spire, gold)
"##,
            ),
            (
                "sim_egg_capsule",
                "Sculpted cel-shaded anime gacha egg with golden crown chalice base, embossed equatorial belt, diamond rarity studs, and glowing cyan crest gem",
                r##"
shell = make_cel_material("shell", "#F8FAFC", "#94A3B8", "#FFFFFF", 0.52)
sapphire = make_cel_material("sapphire", "#2563EB", "#1E3A8A", "#60A5FA", 0.45)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.42)
glow = make_glow_material("glow", "#38BDF8", 4.8)

# Beveled golden egg cup base
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.05, depth=0.32, location=(0, 0, 0.16))
cup = bpy.context.active_object; bevel_obj(cup, 0.04, 1); assign_material(cup, gold)

# Sculpted lathe ovoid egg body (20 segs x 14 rings)
bm = bmesh.new()
segs = 20
rings = []
for i in range(15):
    t = i / 14.0
    ang = t * math.pi
    taper = 1.0 - 0.24 * t
    r = max(0.05, math.sin(ang) * 1.42 * taper)
    z = 0.28 + t * 3.10
    ring = []
    for s in range(segs):
        a = s * 2.0 * math.pi / segs
        ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
    rings.append(ring)
for i in range(14):
    r0, r1 = rings[i], rings[i + 1]
    for s in range(segs):
        sn = (s + 1) % segs
        bm.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
egg = bmesh_obj("egg_shell", bm, shell, smooth=True)

# Equatorial gilded trim belt + sapphire band + front crest gem
bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=1.28, minor_radius=0.14, location=(0, 0, 1.62))
belt = bpy.context.active_object; smooth_obj(belt); assign_material(belt, gold)
bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=1.22, minor_radius=0.09, location=(0, 0, 1.82))
band = bpy.context.active_object; smooth_obj(band); assign_material(band, sapphire)

for k in range(4):
    a = k * math.pi / 2.0
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.22, location=(1.36 * math.cos(a), 1.36 * math.sin(a), 1.62))
    gem = bpy.context.active_object
    gem.scale = (0.7, 0.7, 1.35); bpy.ops.object.transform_apply(scale=True)
    gem['glow'] = True; assign_material(gem, glow)
"##,
            ),
            (
                "sim_zone_portal_gate",
                "Monumental twin curved obsidian-and-gold anime zone unlock gate with top celestial spire crest and glowing cyan teleport vortex curtain",
                r##"
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.62)
sapphire = make_cel_material("sapphire", "#1D4ED8", "#0F172A", "#38BDF8", 0.45)
gold = make_cel_material("gold", "#FACC15", "#92400E", "#FEF08A", 0.44)
glow = make_glow_material("glow", "#22D3EE", 4.5)

# Grounded threshold dais
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.35))
base = bpy.context.active_object; base.scale = (11.6, 3.8, 0.7); bpy.ops.object.transform_apply(scale=True); bevel_obj(base, 0.06, 2); assign_material(base, stone)

# Twin swept inward arch pillars
for side in (-1.0, 1.0):
    bm = bmesh.new()
    rings = []
    for i in range(11):
        t = i / 10.0
        x = side * (4.6 - 3.9 * (t * t * 0.72))
        z = 0.65 + t * 9.4
        w = 0.85 * (1.0 - 0.32 * t)
        d = 0.95 * (1.0 - 0.25 * t)
        pts = [(x - w, -d, z), (x + w, -d, z), (x + w, d, z), (x - w, d, z)]
        rings.append([bm.verts.new(p) for p in pts])
    for i in range(10):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(4):
            sn = (s + 1) % 4
            bm.faces.new([r0[s], r1[s], r1[sn], r0[sn]])
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    pillar = bmesh_obj(f"gate_arch_{int(side)}", bm, sapphire, smooth=False)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.15, depth=1.1, location=(side * 4.6, 0, 0.9))
    foot = bpy.context.active_object; bevel_obj(foot, 0.05, 1); assign_material(foot, gold)

# Crown crest + glowing central portal curtain
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=1.45, radius2=0.12, depth=2.3, location=(0, 0, 10.9))
crest = bpy.context.active_object; bevel_obj(crest, 0.04, 1); assign_material(crest, gold)
bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=3.5, depth=0.18, location=(0, 0, 4.9), rotation=(math.pi / 2.0, 0, 0))
portal = bpy.context.active_object; portal.scale = (0.95, 1.0, 1.28); bpy.ops.object.transform_apply(scale=True)
portal['glow'] = True; assign_material(portal, glow)
"##,
            ),
            (
                "sim_breakable_chest",
                "Reinforced dark-sapphire and gilded-gold anime treasure chest with arched lid, winged lock clasp, and overflowing glowing emerald-cyan gem mound",
                r##"
wood = make_cel_material("wood", "#1E3A8A", "#0F172A", "#60A5FA", 0.52)
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.58)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.42)
glow = make_glow_material("glow", "#34D399", 4.6)

# Chest lower body + gold corner/strap framing
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.95))
body = bpy.context.active_object; body.scale = (4.2, 2.8, 1.9); bpy.ops.object.transform_apply(scale=True); bevel_obj(body, 0.07, 2); assign_material(body, wood)
for sx in (-1.65, 0.0, 1.65):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0, 0.98))
    strap = bpy.context.active_object; strap.scale = (0.34, 2.94, 1.96); bpy.ops.object.transform_apply(scale=True); bevel_obj(strap, 0.03, 1); assign_material(strap, gold)

# Sculpted arched lid tilted back cleanly to reveal glowing crystal hoard
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.42, depth=4.26, location=(0, 0.88, 2.38), rotation=(0, math.pi / 2.0, 0))
lid = bpy.context.active_object; lid.scale = (0.95, 1.0, 1.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(lid, 0.04, 1)
lid.rotation_euler = (-0.52, 0, 0); assign_material(lid, stone)

# Winged front clasp + glowing crystal treasure heap
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -1.48, 1.52))
clasp = bpy.context.active_object; clasp.scale = (0.78, 0.24, 0.85); bpy.ops.object.transform_apply(scale=True); bevel_obj(clasp, 0.04, 1); assign_material(clasp, gold)
for k, (cx, cy, cz, sc) in enumerate([(-1.05, -0.55, 2.04, 0.56), (0.0, -0.50, 2.20, 0.76), (1.05, -0.55, 2.02, 0.54), (-0.45, -0.10, 2.08, 0.50)]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=sc, location=(cx, cy, cz))
    gem = bpy.context.active_object; gem['glow'] = True; assign_material(gem, glow)
"##,
            ),
            (
                "sim_breakable_crystal",
                "Clustered hexagonal sapphire-and-emerald energy crystal cluster erupting from a jagged dark obsidian rock base for simulator farm zones",
                r##"
rock = make_cel_material("rock", "#1E293B", "#090D16", "#475569", 0.65)
sapphire = make_cel_material("sapphire", "#0284C7", "#0C4A6E", "#7DD3FC", 0.38)
glow = make_glow_material("glow", "#22D3EE", 4.8)

# Beveled rock crater base
bpy.ops.mesh.primitive_cylinder_add(vertices=9, radius=2.55, depth=0.85, location=(0, 0, 0.425))
base = bpy.context.active_object; bevel_obj(base, 0.08, 2); assign_material(base, rock)

# 7 angled faceted crystal spires (tallest central spire + 6 radial shards)
shards = [
    (0.0, 0.0, 0.6, 0.82, 5.1, (0.04, -0.06, 0.2), True),
    (1.15, 0.35, 0.5, 0.56, 3.6, (0.34, 0.28, 0.5), False),
    (-1.10, 0.55, 0.5, 0.54, 3.3, (0.28, -0.35, 1.1), False),
    (0.30, -1.15, 0.5, 0.52, 3.4, (-0.36, 0.14, 2.0), True),
    (-0.75, -0.95, 0.5, 0.46, 2.8, (-0.30, -0.26, 2.8), False),
    (1.05, -0.65, 0.45, 0.42, 2.5, (-0.22, 0.38, 3.6), False),
    (-0.35, 1.12, 0.45, 0.44, 2.7, (0.36, -0.10, 4.4), True),
]
for idx, (x, y, z, rad, h, rot, is_glow) in enumerate(shards):
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=rad, radius2=rad * 0.14, depth=h, location=(x, y, z + h * 0.45), rotation=rot)
    c = bpy.context.active_object; bevel_obj(c, 0.02, 1)
    if is_glow:
        c['glow'] = True; assign_material(c, glow)
    else:
        assign_material(c, sapphire)
"##,
            ),
            (
                "sim_rebirth_altar",
                "Tiered celestial rebirth altar with 4 inward-curving rune monoliths, interlocking gilded astrolabe rings, and radiant magenta-gold ascension core",
                r##"
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.60)
gold = make_cel_material("gold", "#FACC15", "#92400E", "#FEF08A", 0.42)
magenta_glow = make_glow_material("magenta_glow", "#E879F9", 4.6)

bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=4.6, depth=0.55, location=(0, 0, 0.275))
s1 = bpy.context.active_object; bevel_obj(s1, 0.06, 2); assign_material(s1, stone)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=3.3, depth=0.55, location=(0, 0, 0.82))
s2 = bpy.context.active_object; bevel_obj(s2, 0.05, 1); assign_material(s2, stone)
bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=3.15, minor_radius=0.14, location=(0, 0, 1.12))
trim = bpy.context.active_object; smooth_obj(trim); assign_material(trim, gold)

# 4 angled rune monoliths framing the floating astrolabe
for k in range(4):
    a = k * math.pi / 2.0 + math.pi / 4.0
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(2.95 * math.cos(a), 2.95 * math.sin(a), 2.85))
    ob = bpy.context.active_object; ob.scale = (0.72, 0.72, 3.9); bpy.ops.object.transform_apply(scale=True)
    ob.rotation_euler = (0.14 * math.sin(a), -0.14 * math.cos(a), a)
    bevel_obj(ob, 0.05, 1); assign_material(ob, stone)

# Interlocking golden astrolabe rings + floating magenta ascension core
for rx, ry, rad in [(0.55, 0.25, 1.55), (-0.65, 0.50, 1.22)]:
    bpy.ops.mesh.primitive_torus_add(major_segments=28, minor_segments=8, major_radius=rad, minor_radius=0.10, location=(0, 0, 3.65), rotation=(rx, ry, 0))
    ring = bpy.context.active_object; smooth_obj(ring); assign_material(ring, gold)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.72, location=(0, 0, 3.65))
core = bpy.context.active_object; smooth_obj(core); core['glow'] = True; assign_material(core, magenta_glow)
"##,
            ),
            (
                "sim_enchant_anvil",
                "Heroic anime fantasy forge anvil on a banded dark-iron pedestal with glowing cyan arcane rune veins and floating gilded crest hammer",
                r##"
iron = make_cel_material("iron", "#334155", "#0F172A", "#94A3B8", 0.44)
wood = make_wood_material("wood", "#451A03", "#1C0A00")
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.40)
glow = make_glow_material("glow", "#38BDF8", 4.6)

# Banded oak forge stump + gold rings
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.55, depth=1.35, location=(0, 0, 0.675))
stump = bpy.context.active_object; bevel_obj(stump, 0.05, 1); assign_material(stump, wood)
bpy.ops.mesh.primitive_torus_add(major_segments=20, minor_segments=6, major_radius=1.56, minor_radius=0.09, location=(0, 0, 1.18))
band = bpy.context.active_object; smooth_obj(band); assign_material(band, gold)

# Anvil foot, waist, top face, tapered horn & arcane glow inlay
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.56))
foot = bpy.context.active_object; foot.scale = (2.6, 1.45, 0.44); bpy.ops.object.transform_apply(scale=True); bevel_obj(foot, 0.05, 1); assign_material(foot, iron)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 2.02))
waist = bpy.context.active_object; waist.scale = (1.8, 1.05, 0.56); bpy.ops.object.transform_apply(scale=True); bevel_obj(waist, 0.04, 1); assign_material(waist, iron)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.25, 0, 2.48))
top = bpy.context.active_object; top.scale = (2.75, 1.38, 0.46); bpy.ops.object.transform_apply(scale=True); bevel_obj(top, 0.05, 2); assign_material(top, iron)
bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.58, radius2=0.10, depth=1.55, location=(-1.72, 0, 2.46), rotation=(0, -math.pi / 2.0, 0))
horn = bpy.context.active_object; bevel_obj(horn, 0.03, 1); assign_material(horn, iron)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.25, 0, 2.02))
rune = bpy.context.active_object; rune.scale = (1.88, 1.12, 0.16); bpy.ops.object.transform_apply(scale=True); rune['glow'] = True; assign_material(rune, glow)

# Floating gilded spirit hammer poised above the anvil face
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.09, depth=1.6, location=(0.45, 0, 3.65), rotation=(0, 0.55, 0))
haft = bpy.context.active_object; assign_material(haft, gold)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.05, 0, 4.18), rotation=(0, 0.55, 0))
head = bpy.context.active_object; head.scale = (0.72, 0.56, 1.15); bpy.ops.object.transform_apply(scale=True); bevel_obj(head, 0.05, 1); assign_material(head, gold)
"##,
            ),
            (
                "sim_leaderboard_monument",
                "Grand twilight obsidian-and-gold leaderboard monolith with winged crest crown, glowing rank display backboard, and tiered top-3 podium steps",
                r##"
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.62)
slate = make_cel_material("slate", "#0F172A", "#05070B", "#334155", 0.52)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.42)
glow = make_glow_material("glow", "#38BDF8", 4.2)

# Ground base + giant display monolith
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.35))
base = bpy.context.active_object; base.scale = (10.4, 4.4, 0.7); bpy.ops.object.transform_apply(scale=True); bevel_obj(base, 0.06, 2); assign_material(base, stone)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.9, 4.4))
board = bpy.context.active_object; board.scale = (8.8, 1.1, 7.6); bpy.ops.object.transform_apply(scale=True); bevel_obj(board, 0.08, 2); assign_material(board, slate)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.38, 4.4))
frame = bpy.context.active_object; frame.scale = (8.1, 0.16, 6.8); bpy.ops.object.transform_apply(scale=True); frame['glow'] = True; assign_material(frame, glow)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.85, 8.35))
crown = bpy.context.active_object; crown.scale = (5.4, 1.28, 0.72); bpy.ops.object.transform_apply(scale=True); bevel_obj(crown, 0.05, 1); assign_material(crown, gold)

# Front #1, #2, #3 winner podiums
for px, pz, h, mat in [(0.0, 1.35, 1.3, gold), (-2.6, 1.10, 0.85, stone), (2.6, 1.10, 0.70, stone)]:
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.05, depth=h, location=(px, -1.15, 0.65 + h * 0.5))
    pod = bpy.context.active_object; bevel_obj(pod, 0.04, 1); assign_material(pod, mat)
"##,
            ),
            (
                "sim_pet_spirit_orb",
                "Cute cel-shaded celestial fox-spirit companion orb with twin swept ears, gilded bell collar, luminous brow gem, and 3 floating aura tails",
                r##"
body_c = make_cel_material("body_c", "#38BDF8", "#1D4ED8", "#E0F2FE", 0.42)
belly = make_cel_material("belly", "#F8FAFC", "#CBD5E1", "#FFFFFF", 0.50)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.40)
glow = make_glow_material("glow", "#67E8F9", 4.8)

# Sculpted plump chibi spirit body + cream chest tuft
bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=1.12, location=(0, 0, 1.48))
torso = bpy.context.active_object; torso.scale = (1.05, 1.0, 0.96); bpy.ops.object.transform_apply(scale=True); smooth_obj(torso); assign_material(torso, body_c)
bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.68, location=(0, -0.58, 1.32))
chest = bpy.context.active_object; smooth_obj(chest); assign_material(chest, belly)

# Twin swept pointed fox ears + golden bell collar + forehead spirit gem
for side in (-1.0, 1.0):
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.42, radius2=0.04, depth=1.18, location=(side * 0.74, 0.08, 2.50), rotation=(-0.18, side * 0.42, 0))
    ear = bpy.context.active_object; bevel_obj(ear, 0.02, 1); assign_material(ear, body_c)
bpy.ops.mesh.primitive_torus_add(major_segments=20, minor_segments=6, major_radius=0.88, minor_radius=0.11, location=(0, 0, 0.68))
collar = bpy.context.active_object; smooth_obj(collar); assign_material(collar, gold)
bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.24, location=(0, -0.94, 0.58))
bell = bpy.context.active_object; smooth_obj(bell); assign_material(bell, gold)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.20, location=(0, -1.04, 1.82))
brow = bpy.context.active_object; brow['glow'] = True; assign_material(brow, glow)

# 3 fanned glowing spirit tail wisps
for k, (tx, tz, rot_y) in enumerate([(-0.65, 1.40, -0.45), (0.0, 1.74, 0.0), (0.65, 1.40, 0.45)]):
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.34, radius2=0.05, depth=1.25, location=(tx, 1.18, tz), rotation=(-0.95, rot_y, 0))
    tail = bpy.context.active_object; smooth_obj(tail); tail['glow'] = True; assign_material(tail, glow)
"##,
            ),
            (
                "sim_shop_kiosk",
                "Curved obsidian-and-emerald anime marketplace kiosk with gilded counter bar, twin lantern posts, scalloped canopy roof, and floating glowing star sign",
                r##"
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.60)
emerald = make_cel_material("emerald", "#10B981", "#065F46", "#6EE7B7", 0.44)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.42)
glow = make_glow_material("glow", "#34D399", 4.4)

# Stepped merchant counter + gold trim rail
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.75))
counter = bpy.context.active_object; counter.scale = (6.2, 2.4, 1.5); bpy.ops.object.transform_apply(scale=True); bevel_obj(counter, 0.06, 2); assign_material(counter, stone)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.58))
top = bpy.context.active_object; top.scale = (6.5, 2.7, 0.24); bpy.ops.object.transform_apply(scale=True); bevel_obj(top, 0.04, 1); assign_material(top, gold)

# Twin corner support columns + tilted scalloped awning canopy
for sx in (-2.75, 2.75):
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.22, depth=3.4, location=(sx, 0.85, 3.2))
    post = bpy.context.active_object; bevel_obj(post, 0.02, 1); assign_material(post, gold)

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.15, 4.95))
roof = bpy.context.active_object; roof.scale = (6.8, 3.5, 0.36); bpy.ops.object.transform_apply(scale=True); bevel_obj(roof, 0.05, 1)
roof.rotation_euler = (0.22, 0, 0); assign_material(roof, emerald)
for k in range(5):
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.52, depth=0.32, location=(-2.4 + k * 1.2, -1.50, 4.44), rotation=(math.pi / 2.0, 0, 0))
    scallop = bpy.context.active_object; assign_material(scallop, gold if k % 2 == 0 else emerald)

# Glowing emerald marquee crest atop the awning
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.55, location=(0, 0.25, 5.55))
crest = bpy.context.active_object; crest.scale = (1.5, 0.45, 0.9); bpy.ops.object.transform_apply(scale=True)
crest['glow'] = True; assign_material(crest, glow)
"##,
            ),
        ];
        props.extend(shared_plaza);
        return Ok(props);
    }
    if norm == "anime-crusader-sanctum" || norm == "anime-crusader-plaza" {
        return Ok(vec![
            (
                "anime_torii_portal",
                "Curved vermilion-crimson and gilded-gold anime Torii summon arch with stone kamebara footings, concave double-lintel kasagi eaves, hanging lanterns, gold crest plaque, and glowing cyan summon halo",
                r##"
stone = make_cel_material("stone", "#CBD5E1", "#64748B", "#F8FAFC", 0.68)
dark_wood = make_wood_material("dark_wood", "#334155", "#0F172A")
verm = make_cel_material("vermilion", "#EF4444", "#991B1B", "#FCA5A5", 0.50)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.50)
glow = make_glow_material("glow", "#38BDF8", 4.2)

for sx in (-6.2, 6.2):
    # Multi-tier octagonal kamebara stone pedestals + wedged base rings
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=1.75, depth=1.1, location=(sx, 0, 0.55))
    f1 = bpy.context.active_object; bevel_obj(f1, 0.06, 2); assign_material(f1, stone)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=1.42, depth=1.35, location=(sx, 0, 1.75))
    f2 = bpy.context.active_object; bevel_obj(f2, 0.06, 2); assign_material(f2, dark_wood)
    bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=1.02, depth=13.4, location=(sx * 0.96, 0, 8.6))
    col = bpy.context.active_object
    col.rotation_euler = (0, math.radians(-3.2 if sx < 0 else 3.2), 0)
    smooth_obj(col); assign_material(col, verm)
    # Kasagi wedge collars (kusabi) around nuki joint
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx * 0.94, 0, 11.4)); wed = bpy.context.active_object
    wed.scale = (2.5, 1.8, 0.72); bpy.ops.object.transform_apply(scale=True); bevel_obj(wed, 0.05, 1); assign_material(wed, dark_wood)

# Lower nuki crossbeam + central wooden/gold gakuzuka plaque + hanging lanterns
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 11.4)); nuki = bpy.context.active_object
nuki.scale = (16.6, 1.45, 1.18); bpy.ops.object.transform_apply(scale=True); bevel_obj(nuki, 0.06, 2); assign_material(nuki, verm)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 13.15)); plaque = bpy.context.active_object
plaque.scale = (2.5, 0.95, 2.75); bpy.ops.object.transform_apply(scale=True); bevel_obj(plaque, 0.06, 2); assign_material(plaque, dark_wood)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 13.15)); trim = bpy.context.active_object
trim.scale = (1.85, 1.08, 2.05); bpy.ops.object.transform_apply(scale=True); bevel_obj(trim, 0.05, 1); assign_material(trim, gold)

# Sweeping curved concave double-lintel kasagi + shimaki built via bmesh
def make_lintel(bm_name, z_base, height, half_span, half_depth, lift, mat):
    bm = bmesh.new()
    nx = 18
    rings = []
    for i in range(nx + 1):
        u = -1.0 + 2.0 * i / nx
        x = u * half_span
        zc = z_base + lift * (u * u) + 0.35 * (abs(u) ** 3)
        w = half_depth * (1.0 + 0.14 * (u * u))
        h = height * (1.0 + 0.18 * (u * u))
        pts = [(x, -w, zc), (x, w, zc), (x, w * 1.08, zc + h), (x, -w * 1.08, zc + h)]
        rings.append([bm.verts.new(p) for p in pts])
    for i in range(nx):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new([r0[k], r1[k], r1[kn], r0[kn]])
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh_obj(bm_name, bm, mat, smooth=False)

make_lintel("shimaki", 13.85, 0.85, 8.8, 1.05, 1.05, verm)
make_lintel("kasagi", 14.65, 1.05, 9.8, 1.45, 1.45, dark_wood)
make_lintel("kasagi_ridge", 15.65, 0.45, 10.0, 0.85, 1.50, gold)

for sx in (-9.9, 9.9):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0, 16.55)); cap = bpy.context.active_object
    cap.scale = (0.75, 2.75, 1.25); bpy.ops.object.transform_apply(scale=True)
    cap.rotation_euler = (0, math.radians(-18 if sx < 0 else 18), 0)
    bevel_obj(cap, 0.05, 1); assign_material(cap, gold)

for lx in (-4.4, 4.4):
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.14, depth=1.4, location=(lx, 0, 10.2))
    ch = bpy.context.active_object; assign_material(ch, dark_wood)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.68, depth=0.25, location=(lx, 0, 9.45))
    lt_top = bpy.context.active_object; assign_material(lt_top, gold)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.52, depth=1.05, location=(lx, 0, 8.8))
    lt_core = bpy.context.active_object; lt_core['glow'] = True; assign_material(lt_core, glow)

bpy.ops.mesh.primitive_torus_add(major_segments=28, minor_segments=8, major_radius=4.35, minor_radius=0.25, location=(0, 0, 6.2), rotation=(math.pi / 2, 0, 0))
halo = bpy.context.active_object; halo['glow'] = True; assign_material(halo, glow)
"##,
            ),
            (
                "anime_pagoda_shrine",
                "Multi-tiered sculpted anime sanctum pagoda with stepped stone plinth and stairs, shoji timber walls with golden lantern glow, crimson railings, true bmesh concave upturned roofs, corner bells, and multi-ring gilded sorin spire",
                r##"
stone = make_cel_material("stone", "#CBD5E1", "#64748B", "#F8FAFC", 0.68)
ivory = make_cel_material("ivory", "#FEFCE8", "#CBD5E1", "#FFFFFF", 0.62)
wood = make_wood_material("wood", "#78350F", "#3B1806")
roof_c = make_cel_material("roof", "#1E3A8A", "#0F172A", "#38BDF8", 0.44)
trim_r = make_cel_material("trim", "#DC2626", "#7F1D1D", "#F87171", 0.50)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.48)
glow = make_glow_material("glow", "#FDE047", 4.2)

# Stepped octagonal carved plinth + front (-Y) approach staircase
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=11.4, depth=1.1, location=(0, 0, 0.55))
p1 = bpy.context.active_object; bevel_obj(p1, 0.06, 2); assign_material(p1, stone)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=9.6, depth=1.0, location=(0, 0, 1.6))
p2 = bpy.context.active_object; bevel_obj(p2, 0.06, 2); assign_material(p2, stone)
for step_i in range(4):
    sy = -11.4 + step_i * 0.72
    sz = 0.25 + step_i * 0.48
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, sy, sz)); stp = bpy.context.active_object
    stp.scale = (4.8, 0.9, 0.50); bpy.ops.object.transform_apply(scale=True); bevel_obj(stp, 0.04, 1); assign_material(stp, stone)
for cx in (-2.6, 2.6):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, -10.3, 1.05)); rail = bpy.context.active_object
    rail.scale = (0.48, 3.2, 0.85); rail.rotation_euler = (math.radians(28), 0, 0)
    bpy.ops.object.transform_apply(scale=True); bevel_obj(rail, 0.04, 1); assign_material(rail, trim_r)

def build_curved_pagoda_roof(bm_name, z_eave, top_half, eave_half, roof_h, upturn, mat):
    bm = bmesh.new()
    segs = 4  # subdivs per side -> 16 verts per square ring
    def square_ring(half_sz, z_lvl, sag, hip_up):
        pts = []
        side_pts = [(-1.0 + 2.0 * k / segs) for k in range(segs)]
        edges = (
            [(s, -1.0) for s in side_pts]
            + [(1.0, s) for s in side_pts]
            + [(-s, 1.0) for s in side_pts]
            + [(-1.0, -s) for s in side_pts]
        )
        for u, v in edges:
            corner = max(abs(u), abs(v))
            diag = (abs(u) * abs(v))
            flare = 1.0 + 0.12 * diag
            z = z_lvl + sag + hip_up * diag
            pts.append(bm.verts.new((u * half_sz * flare, v * half_sz * flare, z)))
        return pts

    top_rings = []
    bot_rings = []
    n_levels = 5
    for lv in range(n_levels):
        t = lv / (n_levels - 1)
        hs = eave_half * (1.0 - t) + top_half * t
        z = z_eave + roof_h * (t ** 1.55)
        hip_up = upturn * ((1.0 - t) ** 1.9)
        top_rings.append(square_ring(hs, z, 0.0, hip_up))
        bot_rings.append(square_ring(hs * 0.98, z - 0.34, 0.0, hip_up * 0.92))

    m = len(top_rings[0])
    for lv in range(n_levels - 1):
        r0, r1 = top_rings[lv], top_rings[lv + 1]
        b0, b1 = bot_rings[lv], bot_rings[lv + 1]
        for k in range(m):
            kn = (k + 1) % m
            bm.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
            bm.faces.new([b0[kn], b0[k], b1[k], b1[kn]])
    # Eave outer rim + top cap + underside cap
    r_out, b_out = top_rings[0], bot_rings[0]
    for k in range(m):
        kn = (k + 1) % m
        bm.faces.new([b_out[k], b_out[kn], r_out[kn], r_out[k]])
    bm.faces.new(top_rings[-1])
    bm.faces.new(list(reversed(bot_rings[-1])))
    bmesh_obj(bm_name, bm, mat, smooth=True)

tiers = [(5.0, 4.8, 4.5, 8.2, 3.0, 1.15), (3.8, 3.9, 9.7, 6.5, 2.6, 1.0), (2.7, 3.1, 14.1, 4.9, 2.2, 0.85)]
for ti, (body_r, body_h, z0, roof_eave, roof_h, upturn) in enumerate(tiers):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z0))
    wall = bpy.context.active_object; wall.scale = (body_r * 2.0, body_r * 2.0, body_h)
    bpy.ops.object.transform_apply(scale=True); bevel_obj(wall, 0.05, 1); assign_material(wall, ivory)
    # Corner red pillars + crimson veranda rail + dark-wood underside eaves + warm glowing shoji windows
    for px in (-body_r, body_r):
        for py in (-body_r, body_r):
            bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.38, depth=body_h + 0.35, location=(px, py, z0))
            post = bpy.context.active_object; smooth_obj(post); assign_material(post, trim_r)
    if ti < 2:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z0 - body_h * 0.42)); rail = bpy.context.active_object
        rail.scale = (body_r * 2.38, body_r * 2.38, 0.48); bpy.ops.object.transform_apply(scale=True); bevel_obj(rail, 0.04, 1); assign_material(rail, trim_r)
    for ang_k in range(4):
        a = ang_k * math.pi / 2.0
        wx, wy = math.cos(a) * (body_r + 0.06), math.sin(a) * (body_r + 0.06)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(wx, wy, z0)); frm = bpy.context.active_object
        frm.scale = (0.28, body_r * 0.92, body_h * 0.56); frm.rotation_euler = (0, 0, a)
        bpy.ops.object.transform_apply(scale=True); assign_material(frm, wood)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(wx * 1.02, wy * 1.02, z0)); pane = bpy.context.active_object
        pane.scale = (0.16, body_r * 0.72, body_h * 0.42); pane.rotation_euler = (0, 0, a)
        bpy.ops.object.transform_apply(scale=True); pane['glow'] = True; assign_material(pane, glow)

    z_eave = z0 + body_h * 0.5 - 0.15
    top_half = tiers[ti + 1][0] * 1.04 if ti < 2 else 1.25
    build_curved_pagoda_roof(f"roof_{ti}", z_eave, top_half, roof_eave, roof_h, upturn, roof_c)

    # Dark wood under-eave collar + curved hip ridge crests + hanging corner bells
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z_eave - 0.18)); soff = bpy.context.active_object
    soff.scale = (body_r * 2.28, body_r * 2.28, 0.35); bpy.ops.object.transform_apply(scale=True); assign_material(soff, wood)
    for ang_deg in (45, 135, 225, 315):
        a = math.radians(ang_deg)
        tip_x, tip_y = math.cos(a) * roof_eave * 1.08, math.sin(a) * roof_eave * 1.08
        tip_z = z_eave + upturn
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.22, depth=0.65, location=(tip_x, tip_y, tip_z - 0.42))
        bell = bpy.context.active_object; assign_material(bell, gold)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.26, location=(tip_x, tip_y, tip_z + 0.12))
        cap_b = bpy.context.active_object; assign_material(cap_b, gold)

# Multi-ring gilded sorin spire atop top tier
z_spire = tiers[-1][2] + tiers[-1][1] * 0.5 + tiers[-1][4] - 0.15
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.35, depth=0.65, location=(0, 0, z_spire + 0.25))
roban = bpy.context.active_object; bevel_obj(roban, 0.04, 1); assign_material(roban, gold)
bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.24, depth=4.4, location=(0, 0, z_spire + 2.4))
pole = bpy.context.active_object; assign_material(pole, gold)
for ri in range(5):
    bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=6, major_radius=0.58 - ri * 0.06, minor_radius=0.10, location=(0, 0, z_spire + 1.15 + ri * 0.48))
    ring = bpy.context.active_object; assign_material(ring, gold)
bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.45, location=(0, 0, z_spire + 4.75))
orb = bpy.context.active_object; orb['glow'] = True; assign_material(orb, glow)
"##,
            ),
            (
                "anime_sakura_tree",
                "Organic S-curved gnarled bark sakura tree with flared roots, forked spreading boughs, and 24 lush vibrant pink cel-shaded smooth canopy puffs",
                r##"
bark = make_wood_material("bark", "#7C4A2D", "#3B1E10")
blossom_hi = make_foliage_material("blossom_hi", "#F9A8D4", "#F472B6", "#BE185D")
blossom_lo = make_foliage_material("blossom_lo", "#FDA4AF", "#FB7185", "#9F1239")

def sweep_branch(bm_name, pts_r, segs, mat):
    bm = bmesh.new()
    rings = []
    for idx, (px, py, pz, rad) in enumerate(pts_r):
        if idx < len(pts_r) - 1:
            dx, dy, dz = pts_r[idx + 1][0] - px, pts_r[idx + 1][1] - py, pts_r[idx + 1][2] - pz
        else:
            dx, dy, dz = px - pts_r[idx - 1][0], py - pts_r[idx - 1][1], pz - pts_r[idx - 1][2]
        tangent = Vector((dx, dy, dz)).normalized()
        up_ref = Vector((1, 0, 0)) if abs(tangent.x) < 0.8 else Vector((0, 1, 0))
        binorm = tangent.cross(up_ref).normalized()
        norm = binorm.cross(tangent).normalized()
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / segs
            p = Vector((px, py, pz)) + (binorm * math.cos(a) + norm * math.sin(a)) * rad
            ring.append(bm.verts.new(p))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh_obj(bm_name, bm, mat, smooth=True)

# S-curved organic tapered trunk + 4 root buttresses + 5 forked spreading boughs
sweep_branch("trunk", [
    (0.0, 0.0, 0.0, 1.55),
    (0.25, -0.15, 1.6, 1.12),
    (0.55, 0.18, 3.4, 0.94),
    (0.15, 0.35, 5.2, 0.82),
    (-0.22, 0.10, 7.0, 0.68),
], 10, bark)

for rx, ry in [(-1.35, -0.75), (1.45, -0.65), (-0.65, 1.35), (0.85, 1.25)]:
    sweep_branch(f"root_{rx}", [(rx * 1.15, ry * 1.15, 0.0, 0.42), (rx * 0.55, ry * 0.55, 1.0, 0.58), (0.1, 0.0, 2.0, 0.72)], 7, bark)

boughs = [
    [(-0.1, 0.15, 6.4, 0.56), (-1.6, 0.75, 8.1, 0.42), (-3.2, 1.35, 9.6, 0.24)],
    [(0.0, 0.12, 6.5, 0.56), (1.7, -0.65, 8.3, 0.42), (3.4, -1.25, 9.9, 0.24)],
    [(0.1, 0.22, 6.3, 0.52), (0.5, 1.95, 8.0, 0.38), (0.9, 3.35, 9.4, 0.22)],
    [(-0.05, 0.05, 6.2, 0.52), (-0.8, -1.85, 7.8, 0.36), (-1.5, -3.25, 9.1, 0.22)],
    [(-0.18, 0.12, 6.8, 0.48), (0.15, 0.35, 9.2, 0.32), (0.35, 0.45, 11.2, 0.18)],
]
for bi, pts in enumerate(boughs):
    sweep_branch(f"bough_{bi}", pts, 8, bark)

# 24 smooth-shaded varied overlapping sakura blossom cloud puffs
clouds = [
    (0.0, 0.2, 12.2, 3.1, True), (-2.6, 0.9, 10.7, 2.5, False), (2.9, -0.8, 10.9, 2.6, True),
    (0.6, 2.8, 10.4, 2.4, False), (-1.3, -2.7, 10.1, 2.4, True), (1.9, 2.2, 11.4, 2.2, True),
    (-2.3, -1.3, 11.5, 2.1, False), (2.2, -2.4, 9.9, 2.1, False), (-0.5, 0.4, 13.4, 2.2, True),
    (-4.2, 1.2, 9.6, 2.0, True), (4.3, -0.6, 9.8, 2.0, False), (0.8, 4.1, 9.4, 1.9, True),
    (-1.4, -3.9, 9.2, 1.9, False), (1.3, -0.6, 12.8, 2.0, False), (-1.9, 2.6, 10.6, 2.1, True),
    (2.9, 1.2, 10.2, 2.0, False), (-3.5, -0.4, 9.9, 1.8, False), (3.4, -2.1, 9.5, 1.8, True),
    (-0.2, -1.4, 11.8, 2.2, True), (-2.9, 2.1, 9.5, 1.7, False), (1.1, 3.4, 10.9, 1.8, True),
    (-0.8, 1.8, 12.5, 1.9, False), (2.4, 0.3, 11.8, 2.0, True), (-1.6, -0.1, 10.9, 2.3, True),
]
for idx, (cx, cy, cz, rad, hi) in enumerate(clouds):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rad, location=(cx, cy, cz))
    cl = bpy.context.active_object
    cl.scale = (1.18, 1.12, 0.66 + (idx % 4) * 0.06)
    bpy.ops.object.transform_apply(scale=True)
    smooth_obj(cl); assign_material(cl, blossom_hi if hi else blossom_lo)
"##,
            ),
            (
                "anime_pine_tree",
                "Gnarled warm timber trunk with flared roots and four sweeping emerald-jade cel-shaded bough tiers",
                r##"
bark = make_wood_material("bark", "#784C30", "#3B2010")
pine_hi = make_foliage_material("pine_hi", "#4ADE80", "#10B981", "#065F46")
pine_lo = make_foliage_material("pine_lo", "#34D399", "#059669", "#064E3B")

bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=1.35, radius2=0.45, depth=10.5, location=(0, 0, 5.25))
tr = bpy.context.active_object; smooth_obj(tr); assign_material(tr, bark)
for rx, ry in [(-1.0, -0.6), (1.0, -0.6), (0.0, 1.1)]:
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.62, radius2=0.2, depth=2.4, location=(rx * 0.7, ry * 0.7, 1.0))
    rt = bpy.context.active_object; rt.rotation_euler = (math.radians(-ry * 22), math.radians(rx * 22), 0); smooth_obj(rt); assign_material(rt, bark)
for tier_i, (r, h, z, ox, oy) in enumerate([
    (4.6, 3.2, 5.4, 0.15, -0.1),
    (3.8, 3.0, 7.8, -0.2, 0.18),
    (2.9, 2.8, 10.1, 0.12, 0.12),
    (1.9, 2.5, 12.1, 0.0, 0.0),
]):
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=r, radius2=r * 0.16, depth=h, location=(ox, oy, z))
    cn = bpy.context.active_object; smooth_obj(cn); assign_material(cn, pine_hi if tier_i % 2 == 0 else pine_lo)
"##,
            ),
            (
                "anime_summon_dais",
                "Monumental carved anime summoning sanctuary with stepped limestone-sapphire stairs, gilded bronze rune collar, 4 tapered stone-and-gold obelisk pillars with floating crystal finials, central pedestal chalice, and orbiting crystalline summon core",
                r##"
ivory = make_cel_material("ivory", "#E2E8F0", "#64748B", "#F8FAFC", 0.58)
sapphire = make_cel_material("sapphire", "#2563EB", "#1E1B4B", "#38BDF8", 0.44)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.48)
glow = make_glow_material("glow", "#38BDF8", 4.6)

# Stepped octagonal courtyard stairs + cardinal stair ramps + bronze rune collar
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=7.6, depth=0.85, location=(0, 0, 0.425))
d1 = bpy.context.active_object; bevel_obj(d1, 0.06, 2); assign_material(d1, ivory)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=6.0, depth=0.85, location=(0, 0, 1.275))
d2 = bpy.context.active_object; bevel_obj(d2, 0.06, 2); assign_material(d2, sapphire)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=4.6, depth=0.55, location=(0, 0, 1.95))
d3 = bpy.context.active_object; bevel_obj(d3, 0.05, 1); assign_material(d3, ivory)
bpy.ops.mesh.primitive_torus_add(major_segments=28, minor_segments=8, major_radius=4.35, minor_radius=0.22, location=(0, 0, 2.25))
collar = bpy.context.active_object; smooth_obj(collar); assign_material(collar, gold)

for ang_k in range(4):
    a = ang_k * math.pi / 2.0
    for si in range(2):
        rr = 7.7 - si * 1.15
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(math.cos(a) * rr, math.sin(a) * rr, 0.42 + si * 0.65))
        stp = bpy.context.active_object; stp.scale = (1.25, 2.6, 0.52); stp.rotation_euler = (0, 0, a)
        bpy.ops.object.transform_apply(scale=True); bevel_obj(stp, 0.04, 1); assign_material(stp, ivory)

# 4 tapered carved stone-and-gold obelisk pillars with ornate flared capitals & floating cyan crystal finials
for k in range(4):
    a = k * math.pi / 2.0 + math.pi / 4.0
    px, py = math.cos(a) * 5.65, math.sin(a) * 5.65
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.95, depth=0.95, location=(px, py, 1.85))
    pb = bpy.context.active_object; bevel_obj(pb, 0.05, 1); assign_material(pb, ivory)
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.68, radius2=0.44, depth=4.4, location=(px, py, 4.45))
    ob = bpy.context.active_object; bevel_obj(ob, 0.04, 1); assign_material(ob, ivory)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.78, depth=0.48, location=(px, py, 6.75))
    cap = bpy.context.active_object; bevel_obj(cap, 0.04, 1); assign_material(cap, gold)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.38, radius2=0.0, depth=0.95, location=(px, py, 8.2))
    ct = bpy.context.active_object; ct['glow'] = True; assign_material(ct, glow)
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.38, radius2=0.0, depth=0.72, location=(px, py, 7.4), rotation=(math.pi, 0, 0))
    cb = bpy.context.active_object; cb['glow'] = True; assign_material(cb, glow)

# Central sculpted chalice pedestal + orbiting multi-ring crystalline summon core
bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=1.45, radius2=0.62, depth=1.65, location=(0, 0, 2.95))
chal_stem = bpy.context.active_object; smooth_obj(chal_stem); assign_material(chal_stem, sapphire)
bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.65, radius2=1.65, depth=0.85, location=(0, 0, 4.1))
chal_cup = bpy.context.active_object; assign_material(chal_cup, gold)

bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=1.22, radius2=0.0, depth=2.3, location=(0, 0, 7.15))
c_top = bpy.context.active_object; c_top['glow'] = True; assign_material(c_top, glow)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=1.22, radius2=0.0, depth=1.75, location=(0, 0, 5.2), rotation=(math.pi, 0, 0))
c_bot = bpy.context.active_object; c_bot['glow'] = True; assign_material(c_bot, glow)
for tilt_x, tilt_y, rr in [(28, 16, 2.05), (-32, -24, 2.55)]:
    bpy.ops.mesh.primitive_torus_add(major_segments=26, minor_segments=6, major_radius=rr, minor_radius=0.12, location=(0, 0, 6.05), rotation=(math.radians(tilt_x), math.radians(tilt_y), 0))
    orb_r = bpy.context.active_object; orb_r['glow'] = True; assign_material(orb_r, glow)
"##,
            ),
            (
                "anime_shrine_lantern",
                "Carved limestone toro lantern with flared pedestal, chamfered shaft, gilded brackets, curved concave cap, and warm glowing core",
                r##"
stone = make_cel_material("stone", "#E2E8F0", "#64748B", "#FFFFFF", 0.65)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.50)
glow = make_glow_material("glow", "#FDE047", 4.5)

bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.55, depth=0.75, location=(0, 0, 0.375))
b1 = bpy.context.active_object; bevel_obj(b1, 0.05, 1); assign_material(b1, stone)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.58, depth=4.4, location=(0, 0, 2.95))
post = bpy.context.active_object; bevel_obj(post, 0.04, 1); assign_material(post, stone)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.25, depth=0.45, location=(0, 0, 5.35))
tray = bpy.context.active_object; bevel_obj(tray, 0.04, 1); assign_material(tray, gold)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 6.25)); core = bpy.context.active_object
core.scale = (1.15, 1.15, 1.35); bpy.ops.object.transform_apply(scale=True); core['glow'] = True; assign_material(core, glow)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=2.05, radius2=0.32, depth=1.35, location=(0, 0, 7.6))
cap = bpy.context.active_object; bevel_obj(cap, 0.05, 1); assign_material(cap, stone)
bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.36, location=(0, 0, 8.45))
fin = bpy.context.active_object; smooth_obj(fin); assign_material(fin, gold)
"##,
            ),
            (
                "anime_hero_samurai",
                "Grounded Anime Crusaders X cel-shaded samurai warrior (zero base plinth) in dynamic combat stance with layered crimson-gold sode pauldrons, contoured cobalt-ivory cuirass, draped haori scarf, curved kabuto with crescent maedate crest, framing anime hair locks, glowing cyan cel visor, and curved katana",
                r##"
cobalt = make_cel_material("cobalt", "#2563EB", "#1E1B4B", "#60A5FA", 0.46)
ivory = make_cel_material("ivory", "#F8FAFC", "#94A3B8", "#FFFFFF", 0.52)
crimson = make_cel_material("crimson", "#DC2626", "#7F1D1D", "#F87171", 0.48)
hair_c = make_cel_material("hair", "#1E293B", "#090D16", "#38BDF8", 0.42)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.46)
glow = make_glow_material("glow", "#38BDF8", 4.8)

# Grounded combat-stance feet (z = 0.0, NO wide plinth!), greaves & thigh armor
for lx, ly, lpitch in [(-0.56, -0.28, -8), (0.58, 0.24, 10)]:
    # Armored foot sabaton resting flush at z = 0
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(lx, ly - 0.14, 0.24)); foot = bpy.context.active_object
    foot.scale = (0.56, 0.96, 0.48); bpy.ops.object.transform_apply(scale=True); bevel_obj(foot, 0.08, 2); assign_material(foot, ivory)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.34, depth=1.95, location=(lx, ly, 1.32))
    leg = bpy.context.active_object; leg.rotation_euler = (math.radians(lpitch), 0, 0); smooth_obj(leg); assign_material(leg, cobalt)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(lx, ly - 0.30, 1.48)); knee = bpy.context.active_object
    knee.scale = (0.46, 0.24, 0.52); bpy.ops.object.transform_apply(scale=True); bevel_obj(knee, 0.05, 1); assign_material(knee, gold)

# Contoured hakama skirt + layered kusazuri armor tasset plates + obi sash
bpy.ops.mesh.primitive_cone_add(vertices=14, radius1=1.18, radius2=0.78, depth=1.55, location=(0, 0, 2.85))
hak = bpy.context.active_object; smooth_obj(hak); assign_material(hak, ivory)
for tx, ty, rot_x, rot_y in [(0, -0.88, -14, 0), (-0.88, 0, 0, 14), (0.88, 0, 0, -14)]:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(tx, ty, 2.95)); tass = bpy.context.active_object
    tass.scale = (0.85 if tx == 0 else 0.22, 0.22 if tx == 0 else 0.85, 1.15)
    tass.rotation_euler = (math.radians(rot_x), math.radians(rot_y), 0)
    bpy.ops.object.transform_apply(scale=True); bevel_obj(tass, 0.05, 1); assign_material(tass, cobalt)
bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.86, depth=0.38, location=(0, 0, 3.65))
obi = bpy.context.active_object; smooth_obj(obi); assign_material(obi, crimson)
bpy.ops.mesh.primitive_cylinder_add(vertices=14, radius=0.89, depth=0.16, location=(0, 0, 3.68))
belt_g = bpy.context.active_object; smooth_obj(belt_g); assign_material(belt_g, gold)

# Contoured cobalt do cuirass + sculpted ivory/gold breastplate + 5-panel haori coat & flowing scarf behind (+Y)
bpy.ops.mesh.primitive_cone_add(vertices=14, radius1=0.76, radius2=0.94, depth=1.95, location=(0, 0, 4.68))
tor = bpy.context.active_object; smooth_obj(tor); assign_material(tor, cobalt)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.74, 4.72)); chest = bpy.context.active_object
chest.scale = (1.26, 0.44, 1.32); bpy.ops.object.transform_apply(scale=True); bevel_obj(chest, 0.09, 2); assign_material(chest, ivory)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.94, 4.92)); emblem = bpy.context.active_object
emblem.scale = (0.68, 0.18, 0.54); emblem.rotation_euler = (0, 0, math.pi / 4); bpy.ops.object.transform_apply(scale=True)
bevel_obj(emblem, 0.03, 1); assign_material(emblem, gold)

# Multi-panel draped haori cloak behind (+Y) + swept anime scarf tail
for ci, (cx, yaw_c, tilt_c) in enumerate([(-0.78, -22, 16), (0.0, 0, 18), (0.78, 22, 16)]):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, 0.88 + (0.08 if ci == 1 else 0.0), 3.65)); panel = bpy.context.active_object
    panel.scale = (0.78, 0.16, 2.95); bpy.ops.object.transform_apply(scale=True)
    panel.rotation_euler = (math.radians(tilt_c), 0, math.radians(yaw_c))
    bevel_obj(panel, 0.04, 1); assign_material(panel, crimson)
bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=6, major_radius=0.82, minor_radius=0.22, location=(0, 0.02, 5.68))
collar_sc = bpy.context.active_object; smooth_obj(collar_sc); assign_material(collar_sc, crimson)

# Multi-tier 3-lame crimson/gold sode shoulder armor + forward-posed arms & fists
for sx in (-1.28, 1.28):
    sign = -1 if sx < 0 else 1
    for tier_i in range(3):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx + sign * tier_i * 0.12, 0, 5.56 - tier_i * 0.28))
        lame = bpy.context.active_object
        lame.scale = (0.76 + tier_i * 0.08, 1.05, 0.22); bpy.ops.object.transform_apply(scale=True)
        lame.rotation_euler = (0, math.radians(-sign * (22 + tier_i * 6)), 0)
        bevel_obj(lame, 0.04, 1); assign_material(lame, gold if tier_i == 0 else crimson)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.26, depth=1.55, location=(sx * 0.98, -0.22, 4.38))
    arm = bpy.context.active_object; arm.rotation_euler = (math.radians(-26), math.radians(-sign * 10), 0); smooth_obj(arm); assign_material(arm, ivory)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.28, location=(sx * 0.94, -0.58, 3.62))
    fist = bpy.context.active_object; smooth_obj(fist); assign_material(fist, gold)

# Sculpted curved katana slung behind back (+Y) + golden tsuba + curved glowing spirit edge
bm_k = bmesh.new()
k_theta = math.radians(36)
kx0, ky0, kz0 = 0.0, 0.74, 4.55
k_rings = []
for i in range(11):
    t = -1.0 + 2.0 * i / 10.0
    curve_bend = 0.22 * (t * t)
    s_ax = t * 2.55
    px = kx0 + s_ax * math.sin(k_theta) + curve_bend * math.cos(k_theta)
    pz = kz0 + s_ax * math.cos(k_theta) - curve_bend * math.sin(k_theta)
    w = 0.14 if i < 9 else 0.04
    pts = [(px - w * math.cos(k_theta), ky0 - 0.06, pz + w * math.sin(k_theta)),
           (px + w * math.cos(k_theta), ky0 - 0.06, pz - w * math.sin(k_theta)),
           (px + w * math.cos(k_theta), ky0 + 0.06, pz - w * math.sin(k_theta)),
           (px - w * math.cos(k_theta), ky0 + 0.06, pz + w * math.sin(k_theta))]
    k_rings.append([bm_k.verts.new(p) for p in pts])
for i in range(10):
    r0, r1 = k_rings[i], k_rings[i + 1]
    for k in range(4):
        kn = (k + 1) % 4
        bm_k.faces.new([r0[k], r1[k], r1[kn], r0[kn]])
bm_k.faces.new(list(reversed(k_rings[0])))
bm_k.faces.new(k_rings[-1])
bmesh_obj("katana_blade", bm_k, hair_c, smooth=False)

bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.26, depth=0.14, location=(kx0 + 1.85 * math.sin(k_theta), ky0, kz0 + 1.85 * math.cos(k_theta)))
tsuba = bpy.context.active_object; tsuba.rotation_euler = (0, k_theta, 0); assign_material(tsuba, gold)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.13, depth=1.15, location=(kx0 + 2.45 * math.sin(k_theta), ky0, kz0 + 2.45 * math.cos(k_theta)))
hilt = bpy.context.active_object; hilt.rotation_euler = (0, k_theta, 0); hilt['glow'] = True; assign_material(hilt, glow)

# Sculpted anime head, menpo half-mask, glowing cyan cel eye-visor, curved kabuto helmet + crescent-moon maedate crest + framing anime hair locks
bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.66, location=(0, -0.05, 6.38))
hd = bpy.context.active_object; smooth_obj(hd); assign_material(hd, ivory)
bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.58, radius2=0.40, depth=0.45, location=(0, -0.20, 6.08))
menpo = bpy.context.active_object; smooth_obj(menpo); assign_material(menpo, hair_c)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.64, 6.36)); visor = bpy.context.active_object
visor.scale = (0.94, 0.22, 0.24); bpy.ops.object.transform_apply(scale=True); visor['glow'] = True; assign_material(visor, glow)

# Curved kabuto bowl + flared shikoro neck guard
bm_h = bmesh.new()
h_rings = []
for rz, rrad in [(6.18, 0.96), (6.46, 0.86), (6.78, 0.84), (7.12, 0.58), (7.28, 0.18)]:
    ring = []
    for k in range(14):
        a = 2.0 * math.pi * k / 14.0
        # Open slightly in front (-Y) at lower rim so face/visor is crisp
        y_off = 0.08 if rz < 6.5 and math.sin(a) < -0.3 else 0.0
        ring.append(bm_h.verts.new((math.cos(a) * rrad, math.sin(a) * rrad + y_off, rz)))
    h_rings.append(ring)
for i in range(len(h_rings) - 1):
    r0, r1 = h_rings[i], h_rings[i + 1]
    for k in range(14):
        kn = (k + 1) % 14
        bm_h.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
bm_h.faces.new(h_rings[-1])
bmesh_obj("kabuto", bm_h, cobalt, smooth=True)

# Sweeping golden crescent-moon maedate samurai crest on brow (-Y)
bm_m = bmesh.new()
m_rings = []
for i in range(9):
    u = -1.0 + 2.0 * i / 8.0
    mx = u * 0.92
    mz = 7.05 + 0.72 * (u * u)
    w = 0.16 * (1.0 - 0.72 * abs(u))
    pts = [(mx, -0.82, mz - w), (mx, -0.72, mz - w), (mx, -0.72, mz + w), (mx, -0.82, mz + w)]
    m_rings.append([bm_m.verts.new(p) for p in pts])
for i in range(8):
    r0, r1 = m_rings[i], m_rings[i + 1]
    for k in range(4):
        kn = (k + 1) % 4
        bm_m.faces.new([r0[k], r1[k], r1[kn], r0[kn]])
bm_m.faces.new(list(reversed(m_rings[0])))
bm_m.faces.new(m_rings[-1])
bmesh_obj("maedate_crest", bm_m, gold, smooth=False)

# Framing spiky anime hair locks (sideburns framing temples + back mane spikes)
for hx, hy, hz, tx, tz in [
    (-0.62, -0.45, 6.26, 18, -22),
    (0.62, -0.45, 6.26, 18, 22),
    (-0.56, 0.52, 6.32, -26, -34),
    (0.0, 0.68, 6.36, -32, 0),
    (0.56, 0.52, 6.32, -26, 34),
]:
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.22, radius2=0.03, depth=0.98, location=(hx, hy, hz))
    lk = bpy.context.active_object; lk.rotation_euler = (math.radians(tx), 0, math.radians(tz)); smooth_obj(lk); assign_material(lk, hair_c)
"##,
            ),
            (
                "anime_tower_citadel",
                "Sunlit-ivory and royal-indigo anime sanctuary spire tower with concave curved bmesh tiered roofs, stone buttresses, recessed warm-glow arched windows, gilded balcony bands, and soaring sky-crystal finial",
                r##"
ivory = make_cel_material("ivory", "#F8FAFC", "#94A3B8", "#FFFFFF", 0.58)
indigo = make_cel_material("indigo", "#1E3A8A", "#0F172A", "#38BDF8", 0.45)
wood = make_wood_material("wood", "#78350F", "#3B1806")
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.48)
glow = make_glow_material("glow", "#38BDF8", 4.6)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=5.8, depth=1.8, location=(0, 0, 0.9))
base = bpy.context.active_object; bevel_obj(base, 0.06, 2); assign_material(base, ivory)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=3.85, depth=12.6, location=(0, 0, 8.1))
shaft = bpy.context.active_object; bevel_obj(shaft, 0.05, 1); assign_material(shaft, ivory)

for k in range(4):
    a = k * math.pi / 2.0 + math.pi / 4.0
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(math.cos(a) * 4.4, math.sin(a) * 4.4, 3.8))
    but = bpy.context.active_object; but.scale = (1.1, 0.85, 4.6); but.rotation_euler = (0, 0, a)
    bpy.ops.object.transform_apply(scale=True); bevel_obj(but, 0.05, 1); assign_material(but, ivory)

for bz in (6.4, 11.8):
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=4.45, depth=0.65, location=(0, 0, bz))
    band = bpy.context.active_object; bevel_obj(band, 0.04, 1); assign_material(band, gold)

for k in range(4):
    a = k * math.pi / 2.0
    wx, wy = math.cos(a) * 3.65, math.sin(a) * 3.65
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(wx, wy, 9.2))
    wfrm = bpy.context.active_object; wfrm.scale = (0.48, 1.75, 3.35); wfrm.rotation_euler = (0, 0, a)
    bpy.ops.object.transform_apply(scale=True); bevel_obj(wfrm, 0.04, 1); assign_material(wfrm, wood)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(wx * 1.03, wy * 1.03, 9.2))
    win = bpy.context.active_object; win.scale = (0.28, 1.32, 2.75); win.rotation_euler = (0, 0, a)
    bpy.ops.object.transform_apply(scale=True); win['glow'] = True; assign_material(win, glow)

def concave_oct_roof(bm_name, z0, r_bot, r_top, height, flare, mat):
    bm = bmesh.new()
    top_rings, bot_rings = [], []
    for lv in range(5):
        t = lv / 4.0
        r = r_bot * (1.0 - t) + r_top * t
        z = z0 + height * (t ** 1.65) + flare * ((1.0 - t) ** 2.0)
        top_rings.append([bm.verts.new((math.cos(k * math.pi / 4.0) * r, math.sin(k * math.pi / 4.0) * r, z)) for k in range(8)])
        bot_rings.append([bm.verts.new((math.cos(k * math.pi / 4.0) * r * 0.96, math.sin(k * math.pi / 4.0) * r * 0.96, z - 0.32)) for k in range(8)])
    for lv in range(4):
        r0, r1 = top_rings[lv], top_rings[lv + 1]
        b0, b1 = bot_rings[lv], bot_rings[lv + 1]
        for k in range(8):
            kn = (k + 1) % 8
            bm.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
            bm.faces.new([b0[kn], b0[k], b1[k], b1[kn]])
    for k in range(8):
        kn = (k + 1) % 8
        bm.faces.new([bot_rings[0][k], bot_rings[0][kn], top_rings[0][kn], top_rings[0][k]])
    bm.faces.new(top_rings[-1])
    bm.faces.new(list(reversed(bot_rings[-1])))
    bmesh_obj(bm_name, bm, mat, smooth=True)

concave_oct_roof("skirt_roof", 12.15, 5.85, 4.15, 1.65, 0.75, indigo)
concave_oct_roof("spire_roof", 14.35, 6.15, 0.95, 4.55, 0.95, indigo)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.18, depth=2.6, location=(0, 0, 20.1))
sp_pole = bpy.context.active_object; assign_material(sp_pole, gold)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.72, radius2=0.0, depth=2.2, location=(0, 0, 21.8))
fin = bpy.context.active_object; fin['glow'] = True; assign_material(fin, glow)
"##,
            ),
            (
                "anime_vista_island",
                "Sculpted jagged cel-shaded floating anime sky-island cliff crag with emerald cel-shaded grass crown, miniature stylized pines, stone shrine marker, and glowing cyan spirit-crystal underside veins",
                r##"
rock = make_cel_material("rock", "#94A3B8", "#334155", "#E2E8F0", 0.72)
grass = make_foliage_material("grass", "#4ADE80", "#16A34A", "#14532D")
bark = make_wood_material("bark", "#784C30", "#3B2010")
pine = make_foliage_material("pine", "#34D399", "#059669", "#064E3B")
stone = make_cel_material("stone", "#E2E8F0", "#64748B", "#FFFFFF", 0.62)
glow = make_glow_material("glow", "#38BDF8", 4.6)

# Faceted jagged floating rocky crag tapering to spire underside
bm_r = bmesh.new()
segs = 12
levels = [
    (-11.5, 0.45, 0.12),
    (-7.5, 2.9, 0.28),
    (-3.8, 6.2, 0.24),
    (-0.6, 8.8, 0.18),
    (0.8, 9.2, 0.10),
]
rings = []
for li, (rz, rrad, jag) in enumerate(levels):
    ring = []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        wobble = 1.0 + jag * math.sin(a * 3.0 + li * 1.4) + 0.12 * math.cos(a * 5.0 - li)
        ring.append(bm_r.verts.new((math.cos(a) * rrad * wobble, math.sin(a) * rrad * wobble, rz)))
    rings.append(ring)
for i in range(len(rings) - 1):
    r0, r1 = rings[i], rings[i + 1]
    for k in range(segs):
        kn = (k + 1) % segs
        bm_r.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
bm_r.faces.new(list(reversed(rings[0])))
bm_r.faces.new(rings[-1])
bmesh_obj("cliff_crag", bm_r, rock, smooth=False)

# Emerald cel-shaded grass crown draped over cliff rim
bm_g = bmesh.new()
g_rings = []
for gi, (gz, grad, jag) in enumerate([(0.35, 9.55, 0.10), (1.35, 9.45, 0.08), (2.25, 7.2, 0.05), (2.65, 2.8, 0.02)]):
    ring = []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        wobble = 1.0 + jag * math.sin(a * 3.0 + 4.2)
        ring.append(bm_g.verts.new((math.cos(a) * grad * wobble, math.sin(a) * grad * wobble, gz)))
    g_rings.append(ring)
for i in range(len(g_rings) - 1):
    r0, r1 = g_rings[i], g_rings[i + 1]
    for k in range(segs):
        kn = (k + 1) % segs
        bm_g.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
bm_g.faces.new(g_rings[-1])
bmesh_obj("grass_crown", bm_g, grass, smooth=True)

# 3 miniature stylized pines + miniature shrine stone marker atop island
for px, py, pz, sc in [(-3.4, 2.2, 2.3, 1.05), (3.8, -1.6, 2.2, 0.90), (-1.2, -3.5, 2.1, 0.80)]:
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.45 * sc, radius2=0.16 * sc, depth=3.0 * sc, location=(px, py, pz + 1.5 * sc))
    tr = bpy.context.active_object; smooth_obj(tr); assign_material(tr, bark)
    for ti_i, (cr, ch, cz) in enumerate([(1.9, 1.6, 1.9), (1.45, 1.4, 3.0), (0.95, 1.2, 4.0)]):
        bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=cr * sc, radius2=0.22 * sc, depth=ch * sc, location=(px, py, pz + cz * sc))
        cn = bpy.context.active_object; smooth_obj(cn); assign_material(cn, pine)

bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.05, depth=1.6, location=(1.4, 1.8, 2.8))
mk = bpy.context.active_object; assign_material(mk, stone)

# Glowing cyan spirit-crystal underside veins piercing crag underside
for vx, vy, vz, pitch, yaw in [(-3.2, -2.1, -5.8, 22, 35), (3.5, 1.8, -6.2, -20, -40), (0.4, 3.6, -7.2, 18, 95), (0.0, -0.4, -11.4, 4, 0)]:
    bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=0.82, radius2=0.05, depth=3.8, location=(vx, vy, vz))
    crys = bpy.context.active_object; crys.rotation_euler = (math.radians(180 + pitch), 0, math.radians(yaw))
    crys['glow'] = True; assign_material(crys, glow)
"##,
            ),
            (
                "anime_star_plaza_center",
                "Raised beveled gilded-gold and sapphire 8-point celestial star mosaic plaza centerpiece with glowing sapphire inlays and stepped twilight stone rim",
                r##"
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.62)
sapphire = make_cel_material("sapphire", "#1D4ED8", "#0F172A", "#38BDF8", 0.45)
gold = make_cel_material("gold", "#FACC15", "#92400E", "#FEF08A", 0.44)
glow = make_glow_material("glow", "#38BDF8", 4.4)

# Stepped twilight octagonal courtyard dais
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=14.0, depth=0.75, location=(0, 0, 0.375))
d1 = bpy.context.active_object; bevel_obj(d1, 0.06, 2); assign_material(d1, stone)
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=12.4, depth=0.55, location=(0, 0, 0.95))
d2 = bpy.context.active_object; bevel_obj(d2, 0.05, 1); assign_material(d2, sapphire)
bpy.ops.mesh.primitive_torus_add(major_segments=32, minor_segments=8, major_radius=12.2, minor_radius=0.22, location=(0, 0, 1.22))
rim_g = bpy.context.active_object; smooth_obj(rim_g); assign_material(rim_g, gold)

# 8-point raised gilded-gold star arms + luminous sapphire inlay chevrons
for k in range(8):
    a = k * math.pi / 4.0
    is_main = (k % 2 == 0)
    arm_len = 11.2 if is_main else 8.8
    arm_w = 2.1 if is_main else 1.5
    bm = bmesh.new()
    pts = [
        (0.0, 0.0, 1.48),
        (arm_len * 0.45, -arm_w, 1.46),
        (arm_len, 0.0, 1.32),
        (arm_len * 0.45, arm_w, 1.46),
    ]
    top_v = [bm.verts.new(p) for p in pts]
    bot_v = [bm.verts.new((p[0], p[1], 1.15)) for p in pts]
    bm.faces.new(top_v)
    bm.faces.new(list(reversed(bot_v)))
    for i in range(4):
        inext = (i + 1) % 4
        bm.faces.new([bot_v[i], bot_v[inext], top_v[inext], top_v[i]])
    ob_arm = bmesh_obj(f"star_arm_{k}", bm, gold, smooth=False)
    ob_arm.rotation_euler = (0, 0, a)

    # Recessed glowing sapphire crystal diamond inside each arm
    bm_g = bmesh.new()
    g_pts = [
        (arm_len * 0.22, 0.0, 1.54),
        (arm_len * 0.46, -arm_w * 0.52, 1.54),
        (arm_len * 0.80, 0.0, 1.44),
        (arm_len * 0.46, arm_w * 0.52, 1.54),
    ]
    gt = [bm_g.verts.new(p) for p in g_pts]
    gb = [bm_g.verts.new((p[0], p[1], 1.24)) for p in g_pts]
    bm_g.faces.new(gt); bm_g.faces.new(list(reversed(gb)))
    for i in range(4):
        inext = (i + 1) % 4
        bm_g.faces.new([gb[i], gb[inext], gt[inext], gt[i]])
    ob_g = bmesh_obj(f"star_inlay_{k}", bm_g, glow, smooth=False, glow=True)
    ob_g.rotation_euler = (0, 0, a)

# Central gilded solar hub medallion
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=3.1, depth=0.45, location=(0, 0, 1.48))
hub = bpy.context.active_object; bevel_obj(hub, 0.05, 1); assign_material(hub, gold)
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=2.1, depth=0.52, location=(0, 0, 1.52))
hub_glow = bpy.context.active_object; hub_glow['glow'] = True; assign_material(hub_glow, glow)
"##,
            ),
            (
                "anime_colonnade_arch",
                "Two-story fantasy-anime colonnade bay with carved stone balustrade, gold-trimmed columns, recessed glowing sapphire arched windows, and vaulted roof for enclosing twilight plazas",
                r##"
stone = make_cel_material("stone", "#1E293B", "#0B1120", "#475569", 0.65)
trim = make_cel_material("trim", "#334155", "#0F172A", "#64748B", 0.60)
indigo = make_cel_material("indigo", "#1E3A8A", "#090D16", "#38BDF8", 0.46)
gold = make_cel_material("gold", "#FACC15", "#92400E", "#FEF08A", 0.46)
glow = make_glow_material("glow", "#38BDF8", 4.2)

# Plinth & rear facade wall
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.9)); plinth = bpy.context.active_object
plinth.scale = (16.0, 5.6, 1.8); bpy.ops.object.transform_apply(scale=True); bevel_obj(plinth, 0.06, 2); assign_material(plinth, stone)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.5, 10.2)); wall = bpy.context.active_object
wall.scale = (15.4, 2.2, 16.8); bpy.ops.object.transform_apply(scale=True); bevel_obj(wall, 0.05, 1); assign_material(wall, stone)

# Gold-trimmed twin outer & center colonnade pillars + curved arch lintel + second-story balustrade
for px in (-6.6, 0.0, 6.6):
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.92, depth=1.1, location=(px, -1.65, 2.35))
    pb = bpy.context.active_object; bevel_obj(pb, 0.04, 1); assign_material(pb, trim)
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.66, depth=15.0, location=(px, -1.65, 10.2))
    col = bpy.context.active_object; smooth_obj(col); assign_material(col, trim)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.95, depth=0.55, location=(px, -1.65, 9.6))
    mid_g = bpy.context.active_object; bevel_obj(mid_g, 0.04, 1); assign_material(mid_g, gold)
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=1.02, depth=0.65, location=(px, -1.65, 17.8))
    cap_g = bpy.context.active_object; bevel_obj(cap_g, 0.04, 1); assign_material(cap_g, gold)

# Cornice + second-story balcony rail + vaulted royal-indigo roof
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.3, 9.6)); cornice = bpy.context.active_object
cornice.scale = (16.4, 5.2, 0.72); bpy.ops.object.transform_apply(scale=True); bevel_obj(cornice, 0.05, 1); assign_material(cornice, gold)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -1.9, 10.9)); bal = bpy.context.active_object
bal.scale = (15.6, 0.45, 1.6); bpy.ops.object.transform_apply(scale=True); bevel_obj(bal, 0.04, 1); assign_material(bal, trim)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.1, 18.6)); eave = bpy.context.active_object
eave.scale = (16.8, 6.2, 1.1); bpy.ops.object.transform_apply(scale=True); bevel_obj(eave, 0.06, 2); assign_material(eave, gold)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.2, 20.1)); roof = bpy.context.active_object
roof.scale = (16.2, 5.4, 2.2); bpy.ops.object.transform_apply(scale=True); bevel_obj(roof, 0.12, 2); assign_material(roof, indigo)

# 2 bays x 2 stories of recessed glowing sapphire arched windows
for wx in (-3.3, 3.3):
    for wz, wh in [(5.8, 4.6), (14.2, 3.8)]:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(wx, 0.32, wz)); frm = bpy.context.active_object
        frm.scale = (3.4, 0.45, wh + 0.6); bpy.ops.object.transform_apply(scale=True); bevel_obj(frm, 0.05, 1); assign_material(frm, gold)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(wx, 0.16, wz)); pane = bpy.context.active_object
        pane.scale = (2.7, 0.25, wh); bpy.ops.object.transform_apply(scale=True); pane['glow'] = True; assign_material(pane, glow)
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.35, depth=0.25, location=(wx, 0.16, wz + wh * 0.5), rotation=(math.pi / 2, 0, 0))
        arch = bpy.context.active_object; arch['glow'] = True; assign_material(arch, glow)
"##,
            ),
            (
                "anime_spirit_brazier",
                "Carved dark-stone and bronze pedestal brazier with blazing electric-cyan energy flame crystal",
                r##"
stone = make_cel_material("stone", "#1E293B", "#090D16", "#475569", 0.66)
bronze = make_cel_material("bronze", "#CA8A04", "#78350F", "#FDE047", 0.44)
glow = make_glow_material("glow", "#38BDF8", 4.8)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.95, depth=0.9, location=(0, 0, 0.45))
b1 = bpy.context.active_object; bevel_obj(b1, 0.06, 2); assign_material(b1, stone)
bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=1.45, radius2=0.88, depth=2.4, location=(0, 0, 2.1))
ped = bpy.context.active_object; bevel_obj(ped, 0.05, 1); assign_material(ped, stone)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.85, depth=0.45, location=(0, 0, 3.52))
bowl_rim = bpy.context.active_object; bevel_obj(bowl_rim, 0.05, 1); assign_material(bowl_rim, bronze)
bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=1.65, radius2=2.25, depth=1.05, location=(0, 0, 4.15))
bowl = bpy.context.active_object; bevel_obj(bowl, 0.05, 1); assign_material(bowl, stone)
bpy.ops.mesh.primitive_torus_add(major_segments=20, minor_segments=6, major_radius=2.2, minor_radius=0.18, location=(0, 0, 4.65))
col_g = bpy.context.active_object; smooth_obj(col_g); assign_material(col_g, bronze)

# Blazing sculpted spirit-flame crystal shards rising from the brazier
for fx, fy, fz, rad, h, rx, ry in [
    (0.0, 0.0, 6.25, 0.95, 3.3, 0, 0),
    (-0.72, 0.35, 5.75, 0.48, 2.3, 14, -18),
    (0.75, -0.32, 5.85, 0.50, 2.4, -12, 20),
    (0.15, 0.72, 5.65, 0.44, 2.1, -16, 8),
]:
    bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=rad, radius2=0.05, depth=h, location=(fx, fy, fz))
    fl = bpy.context.active_object; fl.rotation_euler = (math.radians(rx), math.radians(ry), 0)
    fl['glow'] = True; assign_material(fl, glow)
"##,
            ),
            (
                "anime_street_lamp",
                "Curved ornate dark-iron and gilded fantasy plaza streetlamp with suspended warm golden lantern",
                r##"
iron = make_cel_material("iron", "#1E293B", "#05070B", "#475569", 0.55)
gold = make_cel_material("gold", "#FACC15", "#92400E", "#FEF08A", 0.44)
glow = make_glow_material("glow", "#FDE047", 4.6)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.25, depth=1.1, location=(0, 0, 0.55))
b1 = bpy.context.active_object; bevel_obj(b1, 0.06, 2); assign_material(b1, iron)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.82, depth=0.65, location=(0, 0, 1.42))
b2 = bpy.context.active_object; bevel_obj(b2, 0.05, 1); assign_material(b2, gold)
bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=0.45, radius2=0.26, depth=10.2, location=(0, 0, 6.8))
pole = bpy.context.active_object; smooth_obj(pole); assign_material(pole, iron)

# Curved bmesh scroll bracket arm extending forward (-Y)
bm = bmesh.new()
arm_pts = [(0.0, 0.0, 11.4, 0.20), (0.0, -0.75, 12.25, 0.17), (0.0, -1.75, 12.55, 0.14), (0.0, -2.55, 11.85, 0.12)]
rings = []
for px, py, pz, r in arm_pts:
    ring = [bm.verts.new((px + math.cos(k * math.pi / 4) * r, py, pz + math.sin(k * math.pi / 4) * r)) for k in range(8)]
    rings.append(ring)
for i in range(len(rings) - 1):
    r0, r1 = rings[i], rings[i + 1]
    for k in range(8):
        kn = (k + 1) % 8
        bm.faces.new([r0[k], r1[k], r1[kn], r0[kn]])
bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
bmesh_obj("lamp_arm", bm, gold, smooth=True)

bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.35, location=(0, 0, 12.25))
fin = bpy.context.active_object; smooth_obj(fin); assign_material(fin, gold)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.95, radius2=0.16, depth=0.65, location=(0, -2.55, 11.4))
cap = bpy.context.active_object; assign_material(cap, iron)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.62, depth=1.35, location=(0, -2.55, 10.4))
core = bpy.context.active_object; core['glow'] = True; assign_material(core, glow)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.72, depth=0.22, location=(0, -2.55, 9.65))
bot = bpy.context.active_object; assign_material(bot, gold)
"##,
            ),
            (
                "anime_spiky_hair_hero",
                "R15 Head-scale sculpted anime hero spiky hair accessory in deep indigo with cyan cel highlights",
                r##"
hair = make_cel_material("hair", "#1E293B", "#05070B", "#38BDF8", 0.45)

bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.74, location=(0, 0.05, 0.08))
cap = bpy.context.active_object; cap.scale = (1.08, 1.10, 0.88); bpy.ops.object.transform_apply(scale=True)
smooth_obj(cap); assign_material(cap, hair)

# Sweeping forward bangs (-Y), temple sideburns, and dynamic spiky crown/back mane
spikes = [
    (-0.42, -0.72, -0.05, 22, -16, 1.05, 0.24),
    (0.0,   -0.78, -0.02, 18, 0,   1.12, 0.26),
    (0.42,  -0.72, -0.05, 22, 16,  1.05, 0.24),
    (-0.76, -0.26, -0.10, 14, -36, 1.08, 0.25),
    (0.76,  -0.26, -0.10, 14, 36,  1.08, 0.25),
    (-0.68,  0.52,  0.22, -28, -32, 1.35, 0.30),
    (0.0,    0.72,  0.34, -36, 0,   1.48, 0.34),
    (0.68,   0.52,  0.22, -28, 32,  1.35, 0.30),
    (-0.36,  0.64,  0.64, -52, -18, 1.32, 0.28),
    (0.36,   0.64,  0.64, -52, 18,  1.32, 0.28),
]
for sx, sy, sz, rx, rz, ln, rad in spikes:
    bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=rad, radius2=0.03, depth=ln, location=(sx, sy, sz))
    sp = bpy.context.active_object; sp.rotation_euler = (math.radians(rx), 0, math.radians(rz))
    smooth_obj(sp); assign_material(sp, hair)
"##,
            ),
            (
                "anime_samurai_kabuto",
                "R15 Head-scale sculpted cobalt samurai kabuto helmet with shikoro neck guard, golden crescent maedate crest, and cyan crest jewel",
                r##"
cobalt = make_cel_material("cobalt", "#2563EB", "#0F172A", "#60A5FA", 0.44)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.44)
glow = make_glow_material("glow", "#38BDF8", 4.6)

bm_h = bmesh.new()
h_rings = []
for rz, rrad in [(-0.22, 1.04), (0.04, 0.90), (0.36, 0.86), (0.68, 0.56), (0.82, 0.16)]:
    ring = []
    for k in range(14):
        a = 2.0 * math.pi * k / 14.0
        y_off = 0.10 if rz < 0.1 and math.sin(a) < -0.3 else 0.0
        ring.append(bm_h.verts.new((math.cos(a) * rrad, math.sin(a) * rrad + y_off, rz)))
    h_rings.append(ring)
for i in range(len(h_rings) - 1):
    r0, r1 = h_rings[i], h_rings[i + 1]
    for k in range(14):
        kn = (k + 1) % 14
        bm_h.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
bm_h.faces.new(h_rings[-1])
bmesh_obj("kabuto_bowl", bm_h, cobalt, smooth=True)

# Sweeping crescent maedate crest on brow (-Y) + cyan jewel
bm_m = bmesh.new()
m_rings = []
for i in range(9):
    u = -1.0 + 2.0 * i / 8.0
    mx = u * 1.02
    mz = 0.46 + 0.78 * (u * u)
    w = 0.18 * (1.0 - 0.72 * abs(u))
    pts = [(mx, -0.88, mz - w), (mx, -0.76, mz - w), (mx, -0.76, mz + w), (mx, -0.88, mz + w)]
    m_rings.append([bm_m.verts.new(p) for p in pts])
for i in range(8):
    r0, r1 = m_rings[i], m_rings[i + 1]
    for k in range(4):
        kn = (k + 1) % 4
        bm_m.faces.new([r0[k], r1[k], r1[kn], r0[kn]])
bm_m.faces.new(list(reversed(m_rings[0]))); bm_m.faces.new(m_rings[-1])
bmesh_obj("maedate", bm_m, gold, smooth=False)

bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.18, location=(0, -0.84, 0.46))
jewel = bpy.context.active_object; jewel['glow'] = True; assign_material(jewel, glow)
"##,
            ),
            (
                "anime_haori_cape",
                "R15 UpperTorso-scale sculpted multi-panel flared crimson and gold haori warrior cloak with scarf collar",
                r##"
crimson = make_cel_material("crimson", "#DC2626", "#7F1D1D", "#F87171", 0.48)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.46)
glow = make_glow_material("glow", "#38BDF8", 4.4)

bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=6, major_radius=0.86, minor_radius=0.22, location=(0, 0.05, 0.78))
collar = bpy.context.active_object; smooth_obj(collar); assign_material(collar, crimson)
for cx, yaw_c, tilt_c in [(-0.78, -22, 16), (0.0, 0, 18), (0.78, 22, 16)]:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, 0.62, -0.85)); panel = bpy.context.active_object
    panel.scale = (0.78, 0.14, 3.15); bpy.ops.object.transform_apply(scale=True)
    panel.rotation_euler = (math.radians(tilt_c), 0, math.radians(yaw_c))
    bevel_obj(panel, 0.04, 1); assign_material(panel, crimson)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.78, -0.45)); trim = bpy.context.active_object
trim.scale = (0.58, 0.18, 0.58); trim.rotation_euler = (math.radians(18), 0, math.pi / 4); bpy.ops.object.transform_apply(scale=True)
trim['glow'] = True; assign_material(trim, glow)
for sx in (-0.95, 0.95):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0.25, 0.62)); cl = bpy.context.active_object
    cl.scale = (0.35, 0.45, 0.22); bpy.ops.object.transform_apply(scale=True); bevel_obj(cl, 0.04, 1); assign_material(cl, gold)
"##,
            ),
            (
                "anime_spirit_katana",
                "R15 RightHand-scale sculpted curved spirit katana with wrapped hilt, golden tsuba handguard, and glowing cyan spirit blade edge",
                r##"
hilt_c = make_cel_material("hilt", "#1E293B", "#05070B", "#475569", 0.55)
gold = make_cel_material("gold", "#FACC15", "#B45309", "#FEF08A", 0.44)
steel = make_cel_material("steel", "#E2E8F0", "#64748B", "#FFFFFF", 0.35)
glow = make_glow_material("glow", "#38BDF8", 5.0)

# Grip centered at origin extending along -Y (Roblox forward)
bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.11, depth=1.25, location=(0, 0.0, 0.0), rotation=(math.pi / 2, 0, 0))
grip = bpy.context.active_object; smooth_obj(grip); assign_material(grip, hilt_c)
bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=0.14, depth=0.14, location=(0, 0.64, 0.0), rotation=(math.pi / 2, 0, 0))
pommel = bpy.context.active_object; assign_material(pommel, gold)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.28, depth=0.12, location=(0, -0.66, 0.0), rotation=(math.pi / 2, 0, 0))
tsuba = bpy.context.active_object; assign_material(tsuba, gold)

# Sweeping curved bmesh katana blade + luminous spirit edge
bm_b = bmesh.new()
b_rings = []
for i in range(11):
    t = i / 10.0
    y = -0.72 - t * 4.4
    z = 0.24 * (t * t)
    w = 0.14 if i < 9 else 0.03
    pts = [(-0.04, y, z - w * 0.4), (0.04, y, z - w * 0.4), (0.04, y, z + w), (-0.04, y, z + w)]
    b_rings.append([bm_b.verts.new(p) for p in pts])
for i in range(10):
    r0, r1 = b_rings[i], b_rings[i + 1]
    for k in range(4):
        kn = (k + 1) % 4
        bm_b.faces.new([r0[k], r1[k], r1[kn], r0[kn]])
bm_b.faces.new(list(reversed(b_rings[0]))); bm_b.faces.new(b_rings[-1])
bmesh_obj("katana_steel", bm_b, steel, smooth=False)

bm_e = bmesh.new()
e_rings = []
for i in range(11):
    t = i / 10.0
    y = -0.74 - t * 4.45
    z = 0.24 * (t * t) - 0.06
    w = 0.06 if i < 9 else 0.02
    pts = [(-0.025, y, z - w), (0.025, y, z - w), (0.025, y, z + 0.03), (-0.025, y, z + 0.03)]
    e_rings.append([bm_e.verts.new(p) for p in pts])
for i in range(10):
    r0, r1 = e_rings[i], e_rings[i + 1]
    for k in range(4):
        kn = (k + 1) % 4
        bm_e.faces.new([r0[k], r1[k], r1[kn], r0[kn]])
bm_e.faces.new(list(reversed(e_rings[0]))); bm_e.faces.new(e_rings[-1])
bmesh_obj("katana_spirit_edge", bm_e, glow, smooth=False, glow=True)
"##,
            ),
        ]);
    }
    if norm == "meme-arcade-plaza" {
        return Ok(vec![
            (
                "plaza_floor_tile",
                "Stylized chamfered meme-arcade plaza floor tile with dark slate slabs, crisp emerald-cyan neon inlay rim, and gold corner studs",
                r##"
slate_mat = make_stone_material("slate", "#1B2030", "#0F131E", noise_scale=4.0, roughness=0.55)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.28)
glow_mat = make_glow_material("glow", "#22C55E", 3.8)

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.35)); slab = bpy.context.active_object
slab.scale = (16.0, 16.0, 0.7); bpy.ops.object.transform_apply(scale=True); bevel_obj(slab, 0.08, 2); assign_material(slab, slate_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.72)); inlay = bpy.context.active_object
inlay.scale = (14.4, 14.4, 0.08); bpy.ops.object.transform_apply(scale=True); inlay['glow'] = True; assign_material(inlay, glow_mat)
for sx in (-7.1, 7.1):
    for sy in (-7.1, 7.1):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.42, depth=0.26, location=(sx, sy, 0.78))
        stud = bpy.context.active_object; bevel_obj(stud, 0.03, 1); assign_material(stud, gold_mat)
"##,
            ),
            (
                "meme_pedestal",
                "Chunky octagonal meme-arcade showcase pedestal with stepped obsidian plinth, gold trim collar, and glowing lime display pad",
                r##"
slate_mat = make_stone_material("slate", "#1B2030", "#0E121D", noise_scale=5.0, roughness=0.45)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.25)
glow_mat = make_glow_material("glow", "#22C55E", 4.5)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=3.4, depth=0.9, location=(0, 0, 0.45))
b1 = bpy.context.active_object; bevel_obj(b1, 0.06, 2); assign_material(b1, slate_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=2.6, depth=1.6, location=(0, 0, 1.7))
b2 = bpy.context.active_object; bevel_obj(b2, 0.06, 2); assign_material(b2, slate_mat)
bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=8, major_radius=2.55, minor_radius=0.2, location=(0, 0, 2.5))
ring = bpy.context.active_object; assign_material(ring, gold_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=2.15, depth=0.3, location=(0, 0, 2.6))
pad = bpy.context.active_object; pad['glow'] = True; assign_material(pad, glow_mat)
"##,
            ),
            (
                "speed_treadmill",
                "Stylized meme-arcade speed training treadmill with sloped deck, glowing cyan track bars, twin side rails, and overhead console bar",
                r##"
slate_mat = make_stone_material("slate", "#182032", "#0C101B", noise_scale=5.0, roughness=0.4)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.26)
glow_mat = make_glow_material("glow", "#38BDF8", 4.4)

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.45)); deck = bpy.context.active_object
deck.scale = (4.8, 9.2, 0.9); bpy.ops.object.transform_apply(scale=True); bevel_obj(deck, 0.07, 2); assign_material(deck, slate_mat)
for sy in (-3.0, -1.0, 1.0, 3.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, sy, 0.94)); bar = bpy.context.active_object
    bar.scale = (3.4, 0.45, 0.12); bpy.ops.object.transform_apply(scale=True); bar['glow'] = True; assign_material(bar, glow_mat)
for sx in (-2.2, 2.2):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 3.4, 2.4)); post = bpy.context.active_object
    post.scale = (0.55, 0.55, 3.4); bpy.ops.object.transform_apply(scale=True); bevel_obj(post, 0.04, 1); assign_material(post, gold_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 3.4, 4.1)); console = bpy.context.active_object
console.scale = (5.0, 1.2, 0.85); bpy.ops.object.transform_apply(scale=True); bevel_obj(console, 0.05, 2); assign_material(console, slate_mat)
"##,
            ),
            (
                "fuse_chamber",
                "Stylized unit fusion chamber pod with octagonal base plinth, four vertical buttress struts, gold containment rings, and glowing emerald core",
                r##"
slate_mat = make_stone_material("slate", "#1B2030", "#0D111C", noise_scale=5.5, roughness=0.42)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.25)
glow_mat = make_glow_material("glow", "#22C55E", 4.8)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=4.2, depth=1.0, location=(0, 0, 0.5))
base = bpy.context.active_object; bevel_obj(base, 0.07, 2); assign_material(base, slate_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.9, depth=6.4, location=(0, 0, 4.2))
core = bpy.context.active_object; core['glow'] = True; assign_material(core, glow_mat)
for ang_i in range(4):
    ang = ang_i * math.pi / 2.0 + math.pi / 4.0
    px, py = math.cos(ang) * 3.1, math.sin(ang) * 3.1
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, 4.2)); strut = bpy.context.active_object
    strut.scale = (0.85, 0.85, 6.8); bpy.ops.object.transform_apply(scale=True); bevel_obj(strut, 0.04, 1); assign_material(strut, slate_mat)
for z in (1.4, 7.4):
    bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=8, major_radius=3.2, minor_radius=0.28, location=(0, 0, z))
    ring = bpy.context.active_object; assign_material(ring, gold_mat)
"##,
            ),
            (
                "dungeon_portal_arch",
                "Vibrant meme-arcade dungeon raid portal arch with beveled cobalt piers, gold keystone cap, and glowing cyan vortex torus",
                r##"
slate_mat = make_stone_material("slate", "#1D2847", "#0C1224", noise_scale=5.0, roughness=0.5)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.26)
glow_mat = make_glow_material("glow", "#38BDF8", 4.8)

for sx in (-6.0, 6.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0, 6.0)); pier = bpy.context.active_object
    pier.scale = (2.8, 2.8, 12.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(pier, 0.07, 2); assign_material(pier, slate_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 12.6)); lintel = bpy.context.active_object
lintel.scale = (16.4, 3.4, 2.2); bpy.ops.object.transform_apply(scale=True); bevel_obj(lintel, 0.07, 2); assign_material(lintel, slate_mat)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=1.8, radius2=0.4, depth=2.2, location=(0, 0, 14.6))
crest = bpy.context.active_object; bevel_obj(crest, 0.04, 1); assign_material(crest, gold_mat)
bpy.ops.mesh.primitive_torus_add(major_segments=20, minor_segments=8, major_radius=4.5, minor_radius=0.35, location=(0, 0, 7.0), rotation=(math.pi / 2, 0, 0))
portal = bpy.context.active_object; portal['glow'] = True; assign_material(portal, glow_mat)
"##,
            ),
            (
                "domain_gate_arch",
                "Monumental gold-and-obsidian domain gate arch with twin stepped obelisk pylons, crown keystone, and glowing emerald threshold ring",
                r##"
slate_mat = make_stone_material("slate", "#141824", "#090B12", noise_scale=5.0, roughness=0.45)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.24)
glow_mat = make_glow_material("glow", "#22C55E", 4.8)

for sx in (-7.2, 7.2):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0, 1.0)); base = bpy.context.active_object
    base.scale = (4.2, 4.2, 2.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(base, 0.07, 2); assign_material(base, slate_mat)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0, 8.0)); col = bpy.context.active_object
    col.scale = (2.9, 2.9, 12.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(col, 0.06, 2); assign_material(col, slate_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 15.0)); beam = bpy.context.active_object
beam.scale = (19.0, 3.8, 2.4); bpy.ops.object.transform_apply(scale=True); bevel_obj(beam, 0.08, 2); assign_material(beam, gold_mat)
bpy.ops.mesh.primitive_torus_add(major_segments=20, minor_segments=8, major_radius=5.2, minor_radius=0.36, location=(0, 0, 8.2), rotation=(math.pi / 2, 0, 0))
ring = bpy.context.active_object; ring['glow'] = True; assign_material(ring, glow_mat)
"##,
            ),
            (
                "meme_pack_crate",
                "Stylized collectible meme pack crate with beveled dark-slate shell, crossed gold strapping bands, and glowing emerald front lock",
                r##"
slate_mat = make_stone_material("slate", "#1B2030", "#0E121C", noise_scale=4.5, roughness=0.42)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.26)
glow_mat = make_glow_material("glow", "#22C55E", 4.6)

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.6)); body = bpy.context.active_object
body.scale = (3.4, 3.4, 3.2); bpy.ops.object.transform_apply(scale=True); bevel_obj(body, 0.1, 2); assign_material(body, slate_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.6)); band1 = bpy.context.active_object
band1.scale = (3.6, 0.65, 3.35); bpy.ops.object.transform_apply(scale=True); bevel_obj(band1, 0.03, 1); assign_material(band1, gold_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.6)); band2 = bpy.context.active_object
band2.scale = (0.65, 3.6, 3.35); bpy.ops.object.transform_apply(scale=True); bevel_obj(band2, 0.03, 1); assign_material(band2, gold_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.78, 1.8)); lock = bpy.context.active_object
lock.scale = (0.9, 0.25, 0.9); bpy.ops.object.transform_apply(scale=True); lock['glow'] = True; assign_material(lock, glow_mat)
"##,
            ),
            (
                "trophy_crown_statue",
                "Tall meme-arcade victory trophy crown statue on stepped obsidian pedestal with fluted gold stem and glowing cyan crown gem",
                r##"
slate_mat = make_stone_material("slate", "#1B2030", "#0D111C", noise_scale=5.0, roughness=0.48)
gold_mat = make_metallic_material("gold", "#FACC15", "#713F12", roughness=0.22)
glow_mat = make_glow_material("glow", "#38BDF8", 4.8)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=3.0, depth=1.2, location=(0, 0, 0.6))
ped = bpy.context.active_object; bevel_obj(ped, 0.07, 2); assign_material(ped, slate_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.95, depth=3.4, location=(0, 0, 2.9))
stem = bpy.context.active_object; bevel_obj(stem, 0.04, 1); assign_material(stem, gold_mat)
bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=1.4, radius2=2.4, depth=2.0, location=(0, 0, 5.5))
crown = bpy.context.active_object; bevel_obj(crown, 0.06, 2); assign_material(crown, gold_mat)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.85, location=(0, 0, 6.7))
gem = bpy.context.active_object; gem['glow'] = True; assign_material(gem, glow_mat)
"##,
            ),
        ]);
    }
    if !matches!(norm.as_str(), "arcane-dungeon-sanctum" | "dungeon-sanctum" | "arcane-arena" | "default") {
        return Err(format!(
            "unknown Blender map kit preset '{preset}' (supported: arcane-dungeon-sanctum, meme-arcade-plaza)"
        ));
    }
    Ok(vec![
        (
            "dungeon_column",
            "Sculpted octagonal sapphire-slate dungeon column with stepped plinth, beveled stone rings, ornate capital, and glowing cyan sigil collar",
            r##"
stone_mat = make_stone_material("stone", "#1F2E56", "#0D1530")
gold_mat = make_metallic_material("gold", "#D4A43C", "#3A2A0D", roughness=0.28)
glow_mat = make_glow_material("glow", "#38BDF8", 4.5)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=3.2, depth=1.6, location=(0, 0, 0.8))
base1 = bpy.context.active_object; bevel_obj(base1, 0.08, 2); assign_material(base1, stone_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=2.65, depth=1.2, location=(0, 0, 2.2))
base2 = bpy.context.active_object; bevel_obj(base2, 0.07, 2); assign_material(base2, stone_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=1.95, depth=12.4, location=(0, 0, 9.0))
shaft = bpy.context.active_object; bevel_obj(shaft, 0.05, 1); assign_material(shaft, stone_mat)
for z in (3.2, 8.8, 14.2):
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=2.22, depth=0.65, location=(0, 0, z))
    ring = bpy.context.active_object; bevel_obj(ring, 0.04, 1); assign_material(ring, gold_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=3.15, depth=1.8, location=(0, 0, 16.1))
cap = bpy.context.active_object; bevel_obj(cap, 0.08, 2); assign_material(cap, stone_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=2.12, depth=0.75, location=(0, 0, 14.95))
gcol = bpy.context.active_object; gcol['glow'] = True; assign_material(gcol, glow_mat)
"##,
        ),
        (
            "soul_brazier",
            "Carved octagonal stone torch brazier with gilded bronze basin rim and glowing crystalline arcane flame core",
            r##"
stone_mat = make_stone_material("stone", "#1F2E56", "#0D1530")
gold_mat = make_metallic_material("gold", "#D4A43C", "#3A2A0D", roughness=0.25)
glow_mat = make_glow_material("glow", "#38BDF8", 5.0)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=2.1, depth=1.2, location=(0, 0, 0.6))
ped = bpy.context.active_object; bevel_obj(ped, 0.06, 2); assign_material(ped, stone_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.55, depth=2.0, location=(0, 0, 2.2))
stem = bpy.context.active_object; bevel_obj(stem, 0.05, 1); assign_material(stem, stone_mat)
bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=1.35, radius2=2.25, depth=1.5, location=(0, 0, 3.85))
bowl = bpy.context.active_object; bevel_obj(bowl, 0.06, 2); assign_material(bowl, stone_mat)
bpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=8, major_radius=2.15, minor_radius=0.24, location=(0, 0, 4.55))
rim = bpy.context.active_object; assign_material(rim, gold_mat)
bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=1.05, radius2=0.08, depth=2.3, location=(0, 0, 5.4))
flame = bpy.context.active_object; flame['glow'] = True; assign_material(flame, glow_mat)
"##,
        ),
        (
            "sanctum_arch_gate",
            "Monumental dungeon sanctum stone arch gate with stepped buttress piers, gilded keystone crest, and glowing portal arc",
            r##"
stone_mat = make_stone_material("stone", "#1B284C", "#0C1329")
gold_mat = make_metallic_material("gold", "#D4A43C", "#3A2A0D", roughness=0.27)
glow_mat = make_glow_material("glow", "#38BDF8", 4.5)

for sx in (-8.5, 8.5):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0, 1.0)); b = bpy.context.active_object
    b.scale = (5.2, 5.2, 2.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(b, 0.08, 2); assign_material(b, stone_mat)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, 0, 9.0)); p = bpy.context.active_object
    p.scale = (3.8, 3.8, 14.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(p, 0.07, 2); assign_material(p, stone_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 17.0)); lintel = bpy.context.active_object
lintel.scale = (23.0, 4.6, 3.2); bpy.ops.object.transform_apply(scale=True); bevel_obj(lintel, 0.09, 2); assign_material(lintel, stone_mat)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=2.2, radius2=0.5, depth=3.2, location=(0, 0, 19.6))
crest = bpy.context.active_object; bevel_obj(crest, 0.05, 1); assign_material(crest, gold_mat)
bpy.ops.mesh.primitive_torus_add(major_segments=20, minor_segments=8, major_radius=5.8, minor_radius=0.35, location=(0, 0, 11.2), rotation=(math.pi / 2, 0, 0))
portal = bpy.context.active_object; portal['glow'] = True; assign_material(portal, glow_mat)
"##,
        ),
        (
            "summon_altar",
            "Stepped octagonal summon dais with bronze sigil ring and luminous arcane core pad",
            r##"
stone_mat = make_stone_material("stone", "#1F2E56", "#0D1530")
gold_mat = make_metallic_material("gold", "#D4A43C", "#3A2A0D", roughness=0.28)
glow_mat = make_glow_material("glow", "#38BDF8", 4.6)

bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=6.4, depth=0.9, location=(0, 0, 0.45))
d1 = bpy.context.active_object; bevel_obj(d1, 0.07, 2); assign_material(d1, stone_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=4.8, depth=0.9, location=(0, 0, 1.35))
d2 = bpy.context.active_object; bevel_obj(d2, 0.06, 2); assign_material(d2, stone_mat)
bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=4.1, minor_radius=0.25, location=(0, 0, 1.85))
ring = bpy.context.active_object; assign_material(ring, gold_mat)
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=3.4, depth=0.35, location=(0, 0, 1.95))
core = bpy.context.active_object; core['glow'] = True; assign_material(core, glow_mat)
"##,
        ),
        (
            "relief_wall_panel",
            "Architectural fortress relief stone wall bay with twin buttress ribs, beveled cornice, and vertical arcane light conduits",
            r##"
stone_mat = make_stone_material("stone", "#192547", "#0B1226")
gold_mat = make_metallic_material("gold", "#D4A43C", "#3A2A0D", roughness=0.30)
glow_mat = make_glow_material("glow", "#38BDF8", 4.2)

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 7.0)); slab = bpy.context.active_object
slab.scale = (18.0, 2.2, 14.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(slab, 0.07, 2); assign_material(slab, stone_mat)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 14.4)); corn = bpy.context.active_object
corn.scale = (19.0, 3.0, 1.4); bpy.ops.object.transform_apply(scale=True); bevel_obj(corn, 0.07, 2); assign_material(corn, stone_mat)
for rx in (-6.5, 6.5):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(rx, 0.55, 7.0)); rib = bpy.context.active_object
    rib.scale = (1.6, 1.8, 13.0); bpy.ops.object.transform_apply(scale=True); bevel_obj(rib, 0.05, 1); assign_material(rib, gold_mat)
for gx in (-2.4, 2.4):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(gx, 1.05, 7.0)); strip = bpy.context.active_object
    strip.scale = (0.45, 0.35, 10.6); bpy.ops.object.transform_apply(scale=True); strip['glow'] = True; assign_material(strip, glow_mat)
"##,
        ),
    ])
}

/// Generate a complete Blender 3D Map & Architecture Kit (sculpted `.mesh`/`.obj`/`.glb` props,
/// baked AO PNGs, checkered arcane floor texture, `map_kit.json`, and regenerated `AssetIds.luau`).
pub fn build_map_kit(
    data_dir: &Path,
    project_root: Option<&Path>,
    req: &Value,
    blender_override: Option<&str>,
) -> Result<Value, String> {
    let started = Instant::now();
    let preset = req
        .get("preset")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("arcane-dungeon-sanctum");
    let specs = map_kit_prop_specs(preset)?;
    let filter_names: Vec<String> = req
        .get("props")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(|v| v.as_str().map(|s| slug_for_mesh_name(Some(s)))).collect())
        .unwrap_or_default();

    let mut props = Vec::new();
    let mut all_files = Vec::new();
    for (name, desc, script) in specs {
        if !filter_names.is_empty() && !filter_names.iter().any(|f| f == name) {
            continue;
        }
        let prop_req = json!({
            "name": name,
            "description": desc,
            "script": script,
            "bevel": 0.07,
            "texture_size": 512,
        });
        let res = generate_for_project(data_dir, project_root, &prop_req, blender_override)?;
        if let Some(arr) = res.get("project_files").and_then(Value::as_array) {
            for f in arr {
                if let Some(s) = f.as_str() {
                    all_files.push(s.to_string());
                }
            }
        }
        props.push(res);
    }

    let mut floor_texture: Option<String> = None;
    let norm_preset = preset.trim().to_ascii_lowercase().replace('_', "-");
    let (floor_name, floor_py) = if norm_preset == "anime-crusader-sanctum"
        || norm_preset == "anime-crusader-plaza"
        || norm_preset == "anime-simulator-world"
        || norm_preset == "simulator-world"
        || norm_preset == "anime-simulator-plaza"
    {
        ("arena_floor_anime_sanctum.png", ARENA_FLOOR_ANIME_SANCTUM_PY)
    } else {
        ("arena_floor_arcane.png", ARENA_FLOOR_ARCANE_PY)
    };
    let floor_dir = project_root
        .map(|r| r.join("assets").join("meshes"))
        .unwrap_or_else(|| data_dir.join("meshes"));
    if let Ok(()) = std::fs::create_dir_all(&floor_dir) {
        let floor_abs = floor_dir.join(floor_name);
        if let Some(py) = find_python() {
            let out = crate::spawn::host(&py)
                .arg("-c")
                .arg(floor_py)
                .arg(&floor_abs)
                .output();
            if out.is_ok_and(|o| o.status.success()) && check_png_file(&floor_abs, floor_name).is_ok() {
                let rel = format!("assets/meshes/{floor_name}");
                all_files.push(rel.clone());
                floor_texture = Some(rel);
            }
        }
    }

    let mut map_kit_manifest: Option<String> = None;
    let mut asset_ids_luau: Option<Value> = None;
    if let Some(root) = project_root {
        let proj_meshes = root.join("assets").join("meshes");
        std::fs::create_dir_all(&proj_meshes)
            .map_err(|e| format!("create project meshes dir: {e}"))?;
        let kit_json = json!({
            "schema": "openro.map_kit.v1",
            "preset": preset,
            "floor_texture": floor_texture,
            "props": props.iter().map(|p| json!({
                "name": p["name"],
                "tris": p["tris"],
                "size": p["size"],
                "roblox_mesh": p["roblox_mesh_file"],
                "obj": p["obj_file"],
                "glb": p["glb_file"],
                "texture": p["texture_file"],
                "glow_roblox_mesh": p["glow_roblox_mesh_file"],
                "glow_texture": p["glow_texture_file"],
            })).collect::<Vec<_>>(),
        });
        let kit_path = proj_meshes.join("map_kit.json");
        std::fs::write(
            &kit_path,
            serde_json::to_string_pretty(&kit_json).unwrap_or_else(|_| "{}".to_string()),
        )
        .map_err(|e| format!("write map_kit.json: {e}"))?;
        map_kit_manifest = Some("assets/meshes/map_kit.json".to_string());
        let cg_args = if root.join("src/shared/content/AssetIds.luau").is_file() {
            json!({ "out": "src/shared/content/AssetIds.luau" })
        } else {
            json!({})
        };
        asset_ids_luau = crate::opencloud::assets_codegen(root, &cg_args).ok();
    }

    Ok(json!({
        "ok": true,
        "schema": "openro.map_kit.v1",
        "preset": preset,
        "prop_count": props.len(),
        "props": props,
        "floor_texture": floor_texture,
        "map_kit_manifest": map_kit_manifest,
        "project_files": all_files,
        "asset_ids_luau": asset_ids_luau,
        "elapsed_ms": started.elapsed().as_millis() as u64,
    }))
}

const BLENDER_SESSION_DRIVER_PY: &str = r##"import json, math, os, sys
import bpy, bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector

_sess_dir = os.path.dirname(os.path.abspath(__file__))
if _sess_dir not in sys.path:
    sys.path.insert(0, _sess_dir)
_CLI_ARGS = sys.argv[sys.argv.index("--") + 1:]
sys.argv = [sys.argv[0]]
import mesh_lib


def _user_ns():
    return {
        "bpy": bpy,
        "bmesh": bmesh,
        "math": math,
        "np": np,
        "Vector": Vector,
        "Matrix": Matrix,
        "Euler": Euler,
        "material_for": mesh_lib.material_for,
        "make_stone_material": mesh_lib.make_stone_material,
        "make_metallic_material": mesh_lib.make_metallic_material,
        "make_glow_material": mesh_lib.make_glow_material,
        "make_cel_material": mesh_lib.make_cel_material,
        "make_foliage_material": mesh_lib.make_foliage_material,
        "make_wood_material": mesh_lib.make_wood_material,
        "bevel_obj": mesh_lib.bevel_obj,
        "assign_material": mesh_lib.assign_material,
        "smooth_obj": mesh_lib.smooth_obj,
        "bmesh_obj": mesh_lib.bmesh_obj,
        "__name__": "openro_session",
    }


def _render_4views(obs, views_dir, res=384):
    os.makedirs(views_dir, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 16
    sc.cycles.use_denoising = False
    sc.render.resolution_x = sc.render.resolution_y = res
    if not sc.world:
        w = bpy.data.worlds.new("sess_world")
        wnt = mesh_lib.ensure_nodes(w)
        bg = next((n for n in wnt.nodes if n.type == "BACKGROUND"), None) or wnt.nodes.new("ShaderNodeBackground")
        wout = next((n for n in wnt.nodes if n.type == "OUTPUT_WORLD"), None) or wnt.nodes.new("ShaderNodeOutputWorld")
        wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])
        bg.inputs[0].default_value = (0.58, 0.72, 0.94, 1.0)
        bg.inputs[1].default_value = 1.0
        sc.world = w
    lo, hi = mesh_lib.bounds(obs)
    centre = (lo + hi) / 2.0
    size = max((hi - lo).length, 1.0)
    sun = bpy.data.objects.new("sess_sun", bpy.data.lights.new("sess_sun", "SUN"))
    sun.data.energy = 3.2
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-30))
    sc.collection.objects.link(sun)
    cam = bpy.data.objects.new("sess_cam", bpy.data.cameras.new("sess_cam"))
    cam.data.lens = 50
    sc.collection.objects.link(cam)
    sc.camera = cam
    out = {}
    for label, elev, yaw in [
        ("front", 12, 0),
        ("three_quarter", 28, 35),
        ("side", 15, 90),
        ("top", 82, 0),
    ]:
        d = size * 1.55
        cam.location = centre + Vector((
            d * math.cos(math.radians(elev)) * math.sin(math.radians(yaw)),
            -d * math.cos(math.radians(elev)) * math.cos(math.radians(yaw)),
            d * math.sin(math.radians(elev)),
        ))
        cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
        p = os.path.join(views_dir, f"{label}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        out[label] = p
    return out


def cmd_exec():
    blend_abs, script_path, views_dir, reset_flag = _CLI_ARGS[:4]
    reset = (reset_flag == "1") or (not os.path.isfile(blend_abs))
    if reset:
        mesh_lib.reset()
    else:
        bpy.ops.wm.open_mainfile(filepath=blend_abs)
    with open(script_path, encoding="utf-8") as fh:
        src = fh.read()
    mesh_lib.run_user_script(src, _user_ns(), 120)
    os.makedirs(os.path.dirname(os.path.abspath(blend_abs)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_abs)

    obs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.data and len(o.data.polygons) > 0]
    tris = sum(mesh_lib.tri_count(o.data) for o in obs)
    if obs:
        _render_4views(obs, views_dir, 384)
    print("SESSION_EXEC_JSON:" + json.dumps({
        "ok": True,
        "reset": reset,
        "object_count": len(obs),
        "tris": tris,
    }))


def cmd_export():
    blend_abs, out_dir, name, tex_size_s = _CLI_ARGS[:4]
    tex_size = int(tex_size_s)
    if not os.path.isfile(blend_abs):
        raise RuntimeError(f"Blender session file missing: {blend_abs}")
    bpy.ops.wm.open_mainfile(filepath=blend_abs)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    os.makedirs(out_dir, exist_ok=True)

    solid, glow, anchors = mesh_lib.collect(name)
    if solid is None and glow is None:
        raise RuntimeError("Blender session contains no meshes to export")
    obs = [o for o in (solid, glow) if o]
    for o in obs:
        mesh_lib.unwrap(o)
    tex = {}
    if solid:
        tex["solid"] = mesh_lib.bake(solid, os.path.join(out_dir, name + ".png"), tex_size, 0.75, 24)
        mesh_lib.export_obj(solid, os.path.join(out_dir, name + ".obj"))
        mesh_lib.export_roblox_mesh_v2(solid, os.path.join(out_dir, name + ".mesh"))
        mesh_lib.export_glb(solid, os.path.join(out_dir, name + ".glb"))
    if glow:
        tex["glow"] = mesh_lib.bake(glow, os.path.join(out_dir, name + "_glow.png"), min(tex_size, 512), 0.0, 16, with_ao=False)
        mesh_lib.export_obj(glow, os.path.join(out_dir, name + "_glow.obj"))
        mesh_lib.export_roblox_mesh_v2(glow, os.path.join(out_dir, name + "_glow.mesh"))
        mesh_lib.export_glb(glow, os.path.join(out_dir, name + "_glow.glb"))
    if solid:
        mesh_lib.preview_material(solid, os.path.join(out_dir, name + ".png"), False)
    if glow:
        mesh_lib.preview_material(glow, os.path.join(out_dir, name + "_glow.png"), True)
    previews = mesh_lib.render_previews(obs, os.path.join(out_dir, name + "_preview.png"), 512)
    lo, hi = mesh_lib.bounds(obs)
    tris = (mesh_lib.tri_count(solid.data) if solid else 0) + (mesh_lib.tri_count(glow.data) if glow else 0)
    manifest = {
        "schema": "openro-mesh/v1",
        "name": name,
        "provider": "blender_session_export",
        "tris": tris,
        "bounds": {
            "min": [mesh_lib.r3(lo.x), mesh_lib.r3(lo.z), mesh_lib.r3(-hi.y)],
            "max": [mesh_lib.r3(hi.x), mesh_lib.r3(hi.z), mesh_lib.r3(-lo.y)],
        },
        "files": {
            "roblox_mesh": f"{name}.mesh",
            "obj": f"{name}.obj",
            "glb": f"{name}.glb",
            "texture": f"{name}.png",
            "previews": previews,
        },
    }
    with open(os.path.join(out_dir, f"{name}.manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    print("SESSION_EXPORT_JSON:" + json.dumps(manifest))


if __name__ == "__main__":
    mode = _CLI_ARGS.pop(0)
    if mode == "exec":
        cmd_exec()
    elif mode == "export":
        cmd_export()
    else:
        raise SystemExit(f"unknown mode: {mode}")
"##;

fn valid_session_slug(raw: &str, fallback: &str) -> String {
    let s: String = raw
        .trim()
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c.to_ascii_lowercase() } else { '_' })
        .collect();
    let trimmed = s.trim_matches('_').to_string();
    if trimmed.is_empty() { fallback.to_string() } else { trimmed }
}

/// Execute a sandboxed Blender Python script inside a persistent `.openro/blender-sessions/<session>.blend`
/// scene and render 4-angle inspection PNGs (`front`, `three_quarter`, `side`, `top`).
pub fn blender_session_exec(
    project_root: &Path,
    args: &Value,
    blender_override: Option<&str>,
) -> Result<Value, String> {
    if project_root == Path::new("/tmp") || project_root.starts_with("/tmp") {
        return Err("project_root cannot live under /tmp".to_string());
    }
    let session = valid_session_slug(
        args.get("session").and_then(Value::as_str).unwrap_or("default"),
        "default",
    );
    let script = args
        .get("script")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| "blender_session_exec requires a non-empty 'script'".to_string())?;
    validate_script(script)?;
    let reset = args.get("reset").and_then(Value::as_bool).unwrap_or(false);

    let det = crate::library::detect_blender(blender_override);
    if !det.detected {
        return Err("Blender executable not found for blender_session_exec".to_string());
    }
    let sess_root = project_root.join(".openro/blender-sessions");
    let work_dir = sess_root.join(&session);
    let views_dir = work_dir.join("views");
    std::fs::create_dir_all(&views_dir).map_err(|e| format!("create session dir: {e}"))?;
    std::fs::write(work_dir.join("mesh_lib.py"), MESH_LIB_PY)
        .map_err(|e| format!("write mesh_lib.py: {e}"))?;
    let driver = work_dir.join("session_driver.py");
    std::fs::write(&driver, BLENDER_SESSION_DRIVER_PY)
        .map_err(|e| format!("write session_driver.py: {e}"))?;
    let user_script = work_dir.join("turn_script.py");
    std::fs::write(&user_script, script).map_err(|e| format!("write turn script: {e}"))?;
    let blend_abs = sess_root.join(format!("{session}.blend"));

    let blender_bin = det
        .path
        .as_deref()
        .ok_or_else(|| "Blender executable path missing for blender_session_exec".to_string())?;
    // The script is agent-written Python: the word denylist is easy to get round, so
    // Blender runs it in the offline sandbox with only the project writable.
    let had_git = project_root.join(".git").exists();
    let out = crate::projects::guarded_script_command(
        Path::new(blender_bin),
        project_root,
        project_root,
        &[
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            driver.to_string_lossy().as_ref(),
            "--",
            "exec",
            blend_abs.to_string_lossy().as_ref(),
            user_script.to_string_lossy().as_ref(),
            views_dir.to_string_lossy().as_ref(),
            if reset { "1" } else { "0" },
        ],
        true,
    )?
    .current_dir(project_root)
    .stdin(Stdio::null())
    .output();
    crate::projects::tidy_git_mountpoint(project_root, had_git);
    let out = out.map_err(|e| format!("launch Blender session exec: {e}"))?;
    if !out.status.success() {
        return Err(format!(
            "blender_session_exec failed: {}",
            String::from_utf8_lossy(&out.stderr).trim()
        ));
    }
    let stdout = String::from_utf8_lossy(&out.stdout);
    let meta: Value = stdout
        .lines()
        .rev()
        .find_map(|l| l.strip_prefix("SESSION_EXEC_JSON:"))
        .and_then(|s| serde_json::from_str(s).ok())
        .unwrap_or_else(|| json!({}));

    let mut views = Map::new();
    let mut project_files = vec![format!(".openro/blender-sessions/{session}.blend")];
    for label in ["front", "three_quarter", "side", "top"] {
        let rel = format!(".openro/blender-sessions/{session}/views/{label}.png");
        if project_root.join(&rel).is_file() {
            views.insert(label.to_string(), json!(rel));
            project_files.push(rel);
        }
    }

    Ok(json!({
        "ok": true,
        "session": session,
        "blend_path": format!(".openro/blender-sessions/{session}.blend"),
        "reset": meta.get("reset").cloned().unwrap_or(json!(reset)),
        "object_count": meta.get("object_count").cloned().unwrap_or(json!(0)),
        "tris": meta.get("tris").cloned().unwrap_or(json!(0)),
        "views": Value::Object(views),
        "project_files": project_files,
    }))
}

/// Bake and export a persistent `.blend` session into Roblox `.mesh v2.00` + `.glb` + `.obj` + `.png`
/// under `assets/meshes/`, merging `manifest.json` and regenerating `AssetIds.luau`.
pub fn blender_session_export(
    project_root: &Path,
    args: &Value,
    blender_override: Option<&str>,
) -> Result<Value, String> {
    if project_root == Path::new("/tmp") || project_root.starts_with("/tmp") {
        return Err("project_root cannot live under /tmp".to_string());
    }
    let session = valid_session_slug(
        args.get("session").and_then(Value::as_str).unwrap_or("default"),
        "default",
    );
    let name = valid_session_slug(
        args.get("name").and_then(Value::as_str).unwrap_or(&session),
        &session,
    );
    let tex_size = args
        .get("texture_size")
        .and_then(Value::as_u64)
        .unwrap_or(512)
        .clamp(256, 1024);

    let det = crate::library::detect_blender(blender_override);
    if !det.detected {
        return Err("Blender executable not found for blender_session_export".to_string());
    }
    let sess_root = project_root.join(".openro/blender-sessions");
    let blend_abs = sess_root.join(format!("{session}.blend"));
    if !blend_abs.is_file() {
        return Err(format!(
            "Blender session '{session}' does not exist yet; run blender_session_exec first"
        ));
    }
    let work_dir = sess_root.join(&session);
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("create session work dir: {e}"))?;
    std::fs::write(work_dir.join("mesh_lib.py"), MESH_LIB_PY)
        .map_err(|e| format!("write mesh_lib.py: {e}"))?;
    let driver = work_dir.join("session_driver.py");
    std::fs::write(&driver, BLENDER_SESSION_DRIVER_PY)
        .map_err(|e| format!("write session_driver.py: {e}"))?;

    let proj_meshes = project_root.join("assets/meshes");
    std::fs::create_dir_all(&proj_meshes).map_err(|e| format!("create assets/meshes dir: {e}"))?;

    let blender_bin = det
        .path
        .as_deref()
        .ok_or_else(|| "Blender executable path missing for blender_session_exec".to_string())?;
    // The `.blend` was built by agent scripts; open it in the same sandbox.
    let had_git = project_root.join(".git").exists();
    let out = crate::projects::guarded_script_command(
        Path::new(blender_bin),
        project_root,
        project_root,
        &[
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            driver.to_string_lossy().as_ref(),
            "--",
            "export",
            blend_abs.to_string_lossy().as_ref(),
            proj_meshes.to_string_lossy().as_ref(),
            &name,
            &tex_size.to_string(),
        ],
        false,
    )?
    .current_dir(project_root)
    .stdin(Stdio::null())
    .output();
    crate::projects::tidy_git_mountpoint(project_root, had_git);
    let out = out
        .map_err(|e| format!("launch Blender session export: {e}"))?;
    if !out.status.success() {
        return Err(format!(
            "blender_session_export failed: {}",
            String::from_utf8_lossy(&out.stderr).trim()
        ));
    }

    let mesh_rel = format!("assets/meshes/{name}.mesh");
    let obj_rel = format!("assets/meshes/{name}.obj");
    let glb_rel = format!("assets/meshes/{name}.glb");
    let tex_rel = format!("assets/meshes/{name}.png");
    let preview_rel = format!("assets/meshes/{name}_preview_0.png");
    let mesh_bytes = std::fs::read(project_root.join(&mesh_rel))
        .map_err(|e| format!("missing exported {mesh_rel}: {e}"))?;
    if !mesh_bytes.starts_with(b"version 2.00\n") {
        return Err(format!("{mesh_rel} is not valid Roblox FileMesh v2.00"));
    }

    let manifest_entry_path = proj_meshes.join(format!("{name}.manifest.json"));
    let entry: Value = std::fs::read_to_string(&manifest_entry_path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_else(|| json!({ "name": name }));
    let _ = merge_dir_manifest(&proj_meshes, &name, &entry);
    let asset_ids_luau = crate::vfx_forge::regenerate_asset_ids(project_root);

    let mut project_files = vec![
        mesh_rel.clone(),
        obj_rel.clone(),
        glb_rel.clone(),
        tex_rel.clone(),
        preview_rel.clone(),
        "assets/meshes/manifest.json".to_string(),
    ];
    if let Some(p) = asset_ids_luau
        .as_ref()
        .and_then(|v| v.get("path").and_then(Value::as_str))
    {
        project_files.push(p.to_string());
    }

    Ok(json!({
        "ok": true,
        "session": session,
        "name": name,
        "tris": entry.get("tris").cloned().unwrap_or(json!(0)),
        "roblox_mesh_path": mesh_rel,
        "obj_path": obj_rel,
        "glb_path": glb_rel,
        "texture_path": tex_rel,
        "preview_path": preview_rel,
        "project_manifest": "assets/meshes/manifest.json",
        "asset_ids_luau": asset_ids_luau,
        "project_files": project_files,
    }))
}

fn find_python() -> Option<String> {
    for cand in ["python3", "python"] {
        if crate::spawn::host(cand)
            .arg("-c")
            .arg("from PIL import Image")
            .output()
            .is_ok_and(|o| o.status.success())
        {
            return Some(cand.to_string());
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn make_absolute_path_resolves_relative_scratch_before_blender_chdir() {
        let rel = Path::new("openro-data/meshes-scratch/run-1/mesh_lib.py");
        let abs = make_absolute_path(rel);
        assert!(abs.is_absolute(), "expected absolute path, got {abs:?}");
        assert!(abs.ends_with("openro-data/meshes-scratch/run-1/mesh_lib.py"));
        let already = Path::new("/tmp/existing/mesh_lib.py");
        assert_eq!(make_absolute_path(already), already);
    }

    #[test]
    fn blender_session_exec_persists_across_turns_and_exports_roblox_v2() {
        if !crate::library::detect_blender(None).detected {
            return;
        }
        let proj = crate::config::scratch_root().join(format!("blender-session-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&proj);
        std::fs::create_dir_all(proj.join("src/shared/content")).unwrap();
        std::fs::write(
            proj.join("default.project.json"),
            json!({"name":"sess-test","tree":{"$className":"DataModel"}}).to_string(),
        )
        .unwrap();
        std::fs::write(proj.join("src/shared/content/AssetIds.luau"), "return {}\n").unwrap();

        // Turn 1: create base pillar cleanly
        let r1 = blender_session_exec(
            &proj,
            &json!({
                "session": "shrine_arch",
                "reset": true,
                "script": "stone = make_cel_material('stone', '#1E293B', '#0B1120', '#475569', 0.6)\nbpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1.2, depth=2.0, location=(0,0,1.0))\nassign_material(bpy.context.active_object, stone)"
            }),
            None,
        )
        .expect("turn 1 exec");
        assert_eq!(r1["object_count"], json!(1));
        assert!(proj.join(".openro/blender-sessions/shrine_arch.blend").is_file());
        for view in ["front", "three_quarter", "side", "top"] {
            assert!(proj.join(format!(".openro/blender-sessions/shrine_arch/views/{view}.png")).is_file());
        }

        // Turn 2: persist across turns (add golden crown WITHOUT reset)
        let r2 = blender_session_exec(
            &proj,
            &json!({
                "session": "shrine_arch",
                "reset": false,
                "script": "gold = make_cel_material('gold', '#FACC15', '#B45309', '#FEF08A', 0.45)\nbpy.ops.mesh.primitive_torus_add(major_segments=16, minor_segments=6, major_radius=1.35, minor_radius=0.18, location=(0,0,2.1))\nassign_material(bpy.context.active_object, gold)"
            }),
            None,
        )
        .expect("turn 2 exec");
        assert_eq!(r2["object_count"], json!(2));

        // Export to Roblox .mesh v2.00 + .png + AssetIds.luau
        let exp = blender_session_export(
            &proj,
            &json!({ "session": "shrine_arch", "name": "shrine_arch_final", "texture_size": 256 }),
            None,
        )
        .expect("blender_session_export");
        assert_eq!(exp["roblox_mesh_path"], json!("assets/meshes/shrine_arch_final.mesh"));
        let mesh_bytes = std::fs::read(proj.join("assets/meshes/shrine_arch_final.mesh")).unwrap();
        assert!(mesh_bytes.starts_with(b"version 2.00\n"));
        assert!(proj.join("assets/meshes/shrine_arch_final.png").is_file());
        assert!(proj.join("assets/meshes/shrine_arch_final_preview_0.png").is_file());
        let luau = std::fs::read_to_string(proj.join("src/shared/content/AssetIds.luau")).unwrap();
        assert!(luau.contains("shrine_arch_final.mesh"), "{luau}");

        let _ = std::fs::remove_dir_all(&proj);
    }
}
