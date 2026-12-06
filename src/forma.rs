//! Forma lane for `mesh_generate {name, forma: "<Forma-Pipe script>"}`: a model written as code,
//! checked watertight by Forma's strict mode, saved as GLB + Y-up OBJ + a 4-view preview.
//! Forma is GPL-3.0, so it only ever runs as a separate process and is never bundled or linked.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use crate::library::find_on_path;
use crate::mesh::{merge_dir_manifest, slug_for_mesh_name, MAX_TRIS};

const MAX_SCRIPT_BYTES: usize = 64 * 1024;
const RUN_TIMEOUT: Duration = Duration::from_secs(90);
const PNG_MAGIC: &[u8; 8] = b"\x89PNG\r\n\x1a\n";

struct Scratch(PathBuf);
impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Local `forma-3d` binary if installed, else `npx -y forma-3d` (needs Node).
fn runner() -> Option<(PathBuf, Vec<&'static str>)> {
    ["forma-3d", "forma"]
        .iter()
        .find_map(|n| find_on_path(n))
        .map(|p| (p, vec![]))
        .or_else(|| {
            ["npx", "npx.cmd"]
                .iter()
                .find_map(|n| find_on_path(n))
                .map(|p| (p, vec!["-y", "forma-3d"]))
        })
}

pub fn status() -> Value {
    json!({ "available": runner().is_some(), "needs": "Node (npx) or a forma-3d binary on PATH" })
}

/// Runs Forma in `dir`; returns (exit code, its report text).
fn run(runner: &(PathBuf, Vec<&'static str>), dir: &Path, args: &[&str]) -> Result<(i32, String), String> {
    let log = dir.join("forma.log");
    let out = std::fs::File::create(&log).map_err(|e| format!("create forma log: {e}"))?;
    let err = out.try_clone().map_err(|e| format!("clone forma log: {e}"))?;
    let mut child = Command::new(&runner.0)
        .args(&runner.1)
        .args(args)
        .current_dir(dir)
        .stdin(Stdio::null())
        .stdout(out)
        .stderr(err)
        .spawn()
        .map_err(|e| format!("start Forma: {e}"))?;
    let started = Instant::now();
    let code = loop {
        match child.try_wait().map_err(|e| format!("wait for Forma: {e}"))? {
            Some(status) => break status.code().unwrap_or(-1),
            None if started.elapsed() > RUN_TIMEOUT => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(format!("Forma timed out after {}s", RUN_TIMEOUT.as_secs()));
            }
            None => std::thread::sleep(Duration::from_millis(50)),
        }
    };
    let text = std::fs::read_to_string(&log).unwrap_or_default();
    Ok((code, text.chars().take(4000).collect()))
}

/// Forma is Z-up like Blender; Roblox and the rest of Open-Ro are Y-up (GLB already is).
fn obj_to_y_up(obj: &str) -> String {
    let mut out = String::with_capacity(obj.len());
    for line in obj.lines() {
        let mut it = line.split_whitespace();
        let tag = it.next();
        let nums: Vec<f64> = it.filter_map(|s| s.parse().ok()).collect();
        match (tag, nums.as_slice()) {
            (Some(t @ ("v" | "vn")), [x, y, z]) => out.push_str(&format!("{t} {x} {z} {}", -y)),
            _ => out.push_str(line),
        }
        out.push('\n');
    }
    out
}

pub fn generate_for_project(
    data_dir: &Path,
    project_root: Option<&Path>,
    req: &Value,
) -> Result<Value, String> {
    let script = req
        .get("forma")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or("'forma' must be a non-empty Forma-Pipe script")?;
    if script.len() > MAX_SCRIPT_BYTES {
        return Err(format!("'forma' script is over {MAX_SCRIPT_BYTES} bytes"));
    }
    if script.contains("load(") {
        return Err("load() is not allowed: build the model from primitives".into());
    }
    let slug = slug_for_mesh_name(req.get("name").and_then(Value::as_str));
    let runner = runner().ok_or("Forma needs Node (npx) or a forma-3d binary on PATH")?;

    let scratch = Scratch(std::env::temp_dir().join(format!(
        "openro-forma-{}-{}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos())
    )));
    std::fs::create_dir_all(&scratch.0).map_err(|e| format!("create scratch dir: {e}"))?;
    std::fs::write(scratch.0.join("model.forma"), script).map_err(|e| format!("write script: {e}"))?;

    let (glb, obj, png) = (format!("{slug}.glb"), format!("{slug}.obj"), format!("{slug}.png"));
    let mut report = String::new();
    for args in [
        vec!["eval", "--strict", "--out", &glb, "--render", &png, "model.forma"],
        vec!["eval", "--strict", "--out", &obj, "model.forma"],
    ] {
        let (code, text) = run(&runner, &scratch.0, &args)?;
        match code {
            0 => report = text,
            3 => return Err(format!("Forma rejected the model (not watertight): fix the script.\n{text}")),
            _ => return Err(format!("Forma failed (exit {code}): fix the script.\n{text}")),
        }
    }

    let glb_path = scratch.0.join(&glb);
    let metrics = crate::mesh_audit::glb_metrics(&glb_path).ok_or("Forma wrote an unreadable GLB")?;
    if metrics.triangles > MAX_TRIS {
        return Err(format!(
            "model has {} triangles, over the {MAX_TRIS} limit: use decimate() or fewer details",
            metrics.triangles
        ));
    }
    let png_bytes = std::fs::read(scratch.0.join(&png)).map_err(|e| format!("read preview: {e}"))?;
    if !png_bytes.starts_with(PNG_MAGIC) {
        return Err("Forma wrote an invalid preview PNG".into());
    }
    let obj_text = std::fs::read_to_string(scratch.0.join(&obj)).map_err(|e| format!("read OBJ: {e}"))?;

    let out_dir = match project_root {
        Some(root) => root.join("assets").join("meshes"),
        None => crate::library::mesh_assets_dir(data_dir),
    };
    std::fs::create_dir_all(&out_dir).map_err(|e| format!("create meshes dir: {e}"))?;
    std::fs::copy(&glb_path, out_dir.join(&glb)).map_err(|e| format!("save GLB: {e}"))?;
    std::fs::write(out_dir.join(&obj), obj_to_y_up(&obj_text)).map_err(|e| format!("save OBJ: {e}"))?;
    std::fs::write(out_dir.join(&png), png_bytes).map_err(|e| format!("save preview: {e}"))?;

    let manifest = json!({
        "name": slug, "source": "forma", "units": "studs", "up_axis": "Y",
        "tris": metrics.triangles, "size": metrics.aabb,
        "obj_file": obj, "glb_file": glb, "preview_file": png,
    });
    merge_dir_manifest(&out_dir, &slug, &manifest)?;

    Ok(json!({
        "ok": true, "mode": "forma", "name": slug, "units": "studs", "up_axis": "Y",
        "tris": metrics.triangles, "max_tris": MAX_TRIS, "size": metrics.aabb,
        "glb_path": out_dir.join(&glb), "obj_path": out_dir.join(&obj),
        "preview_path": out_dir.join(&png),
        "project_files": [
            format!("assets/meshes/{glb}"), format!("assets/meshes/{obj}"), format!("assets/meshes/{png}"),
        ],
        "forma_report": report,
        "manifest": manifest,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn obj_axes_become_y_up() {
        assert_eq!(obj_to_y_up("v 1 2 3\nvn 0 0 1\nf 1 2 3"), "v 1 3 -2\nvn 0 1 -0\nf 1 2 3\n");
    }

    #[test]
    fn refuses_file_imports_and_empty_scripts() {
        let d = std::env::temp_dir();
        assert!(generate_for_project(&d, None, &json!({ "forma": "  " })).is_err());
        let e = generate_for_project(&d, None, &json!({ "forma": "x = load(\"/etc/passwd\")" })).unwrap_err();
        assert!(e.contains("load()"));
    }

    /// Needs Node and network (`npx forma-3d`): run with `cargo test forma -- --ignored`.
    #[test]
    #[ignore]
    fn builds_a_real_model_end_to_end() {
        let d = std::env::temp_dir().join("openro-forma-e2e");
        let script = "body = box(1.6,1,1) | bevel(vertical, 0.08)\nhead = box(0.8,0.8,0.8) | move(1.1,0,0.4)\nbody | add(head)";
        let res = generate_for_project(&d, None, &json!({ "name": "e2e pet", "forma": script })).unwrap();
        assert_eq!(res["ok"], true);
        assert!(res["tris"].as_u64().unwrap() > 0);
        let bad = generate_for_project(&d, None, &json!({ "name": "bad", "forma": "oops(" }));
        assert!(bad.is_err());
        let _ = std::fs::remove_dir_all(d);
    }
}
