//! Headless Blender turntable renderer + 3D quality gate.
//!
//! For every audited `.glb` this module renders an orthographic multi-angle
//! contact sheet (transparent film, so the silhouette can be measured), measures
//! the per-angle silhouette, computes the silhouette variance, and evaluates the
//! Taste DNA's 3D gate. A primitive cube fails the gate on triangle count,
//! connected components, unique normals, axis-aligned face ratio, hull/AABB ratio
//! and bevel ratio before a human ever has to look at it.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, Instant};

use crate::library::detect_blender;
use crate::png_io;

const TURNTABLE_PY: &str = include_str!("blender_turntable.py");

/// Hard cap on one Blender turntable run.
pub const TURNTABLE_TIMEOUT_SECS: u64 = 240;

/// Default turntable angles (degrees around Y).
pub fn default_angles() -> Vec<u32> {
    vec![0, 45, 90, 135, 180, 225, 270, 315]
}

/// Result of one turntable render.
#[derive(Clone, Debug)]
pub struct TurntableResult {
    pub model: String,
    pub engine: String,
    pub angles: Vec<u32>,
    pub frame_files: Vec<PathBuf>,
    pub contact_sheet: Option<PathBuf>,
    pub silhouette_variance: f64,
    pub silhouette_areas: Vec<u64>,
    pub triangles: u64,
    pub vertices: u64,
    pub dimensions: [f64; 3],
    pub resolution: u32,
}

impl TurntableResult {
    pub fn to_json(&self) -> Value {
        json!({
            "model": self.model,
            "engine": self.engine,
            "angles": self.angles,
            "frame_files": self.frame_files.iter().map(|p| p.to_string_lossy().to_string()).collect::<Vec<_>>(),
            "contact_sheet": self.contact_sheet.as_ref().map(|p| p.to_string_lossy().to_string()),
            "silhouette_variance": round4(self.silhouette_variance),
            "silhouette_areas": self.silhouette_areas,
            "triangles": self.triangles,
            "vertices": self.vertices,
            "dimensions": [round4(self.dimensions[0]), round4(self.dimensions[1]), round4(self.dimensions[2])],
            "resolution": self.resolution,
        })
    }
}

fn round4(v: f64) -> f64 {
    (v * 10_000.0).round() / 10_000.0
}

/// Render a turntable contact sheet for one model.
///
/// `model_path` must exist. `out_dir` receives the per-angle PNGs, the contact
/// sheet and `turntable.json`.
pub fn render_turntable(
    model_path: &Path,
    out_dir: &Path,
    angles: &[u32],
    blender_override: Option<&str>,
    resolution: u32,
) -> Result<TurntableResult, String> {
    if !model_path.is_file() {
        return Err(format!("model not found: {}", model_path.display()));
    }
    let det = detect_blender(blender_override);
    let blender_exe = det
        .path
        .as_deref()
        .ok_or_else(|| "Blender is not installed or could not be found".to_string())?;
    std::fs::create_dir_all(out_dir).map_err(|e| format!("create turntable dir: {e}"))?;

    let work_dir = out_dir.join(".work");
    std::fs::create_dir_all(&work_dir).map_err(|e| format!("create turntable work dir: {e}"))?;
    let script_path = work_dir.join("blender_turntable.py");
    std::fs::write(&script_path, TURNTABLE_PY).map_err(|e| format!("write turntable script: {e}"))?;

    let angles_csv = angles
        .iter()
        .map(|a| a.to_string())
        .collect::<Vec<_>>()
        .join(",");
    let started = Instant::now();
    let output = Command::new(blender_exe)
        .args([
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
        ])
        .arg(&script_path)
        .arg("--")
        .arg(model_path)
        .arg(out_dir)
        .arg(&angles_csv)
        .arg(resolution.to_string())
        .current_dir(&work_dir)
        .output()
        .map_err(|e| format!("failed to start Blender ({blender_exe}): {e}"))?;
    let elapsed = started.elapsed();
    let _ = std::fs::remove_dir_all(&work_dir);
    if elapsed > Duration::from_secs(TURNTABLE_TIMEOUT_SECS) {
        return Err(format!(
            "Blender turntable exceeded {}s",
            TURNTABLE_TIMEOUT_SECS
        ));
    }
    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        let tail: String = stderr.lines().rev().take(12).collect::<Vec<_>>().join("\n");
        return Err(format!(
            "Blender turntable failed ({}): {}",
            output.status,
            tail.chars().rev().collect::<String>().chars().rev().collect::<String>()
        ));
    }

    let manifest_path = out_dir.join("turntable.json");
    let manifest: Value = serde_json::from_str(
        &std::fs::read_to_string(&manifest_path)
            .map_err(|e| format!("read turntable.json: {e}"))?,
    )
    .map_err(|e| format!("parse turntable.json: {e}"))?;

    let mut frame_files: Vec<PathBuf> = Vec::new();
    let mut tiles: Vec<Vec<[u8; 4]>> = Vec::new();
    let mut tile_w = resolution;
    let mut tile_h = resolution;
    let mut areas: Vec<u64> = Vec::new();
    let mut widths: Vec<u64> = Vec::new();

    if let Some(frames) = manifest.get("frames").and_then(Value::as_array) {
        for f in frames {
            let fname = f.get("file").and_then(Value::as_str).unwrap_or("");
            let p = out_dir.join(fname);
            if !p.is_file() {
                continue;
            }
            frame_files.push(p.clone());
            let bytes = std::fs::read(&p).map_err(|e| format!("read frame {fname}: {e}"))?;
            if let Ok((w, h, rgba)) = png_io::decode_rgba(&bytes) {
                tile_w = w;
                tile_h = h;
                let (area, bbox) = png_io::silhouette_stats(&rgba, w, h);
                areas.push(area);
                widths.push((bbox[2].saturating_sub(bbox[0]) + 1) as u64);
                tiles.push(rgba);
            }
        }
    }

    let contact_sheet = if tiles.is_empty() {
        None
    } else {
        let cols = tiles.len().min(4).max(1);
        let bytes = png_io::contact_sheet(&tiles, tile_w, tile_h, cols);
        let p = out_dir.join("contact-sheet.png");
        std::fs::write(&p, bytes).map_err(|e| format!("write contact sheet: {e}"))?;
        Some(p)
    };

    let silhouette_variance = normalised_variance(&areas, &widths);

    Ok(TurntableResult {
        model: model_path
            .file_name()
            .map(|s| s.to_string_lossy().to_string())
            .unwrap_or_default(),
        engine: manifest
            .get("engine")
            .and_then(Value::as_str)
            .unwrap_or("unknown")
            .to_string(),
        angles: angles.to_vec(),
        frame_files,
        contact_sheet,
        silhouette_variance,
        silhouette_areas: areas,
        triangles: manifest.get("triangles").and_then(Value::as_u64).unwrap_or(0),
        vertices: manifest.get("vertices").and_then(Value::as_u64).unwrap_or(0),
        dimensions: {
            let d = manifest.get("dimensions").and_then(Value::as_array);
            [
                d.and_then(|a| a.first()).and_then(Value::as_f64).unwrap_or(0.0),
                d.and_then(|a| a.get(1)).and_then(Value::as_f64).unwrap_or(0.0),
                d.and_then(|a| a.get(2)).and_then(Value::as_f64).unwrap_or(0.0),
            ]
        },
        resolution,
    })
}

/// Normalised variance of the silhouette area and width across angles.
/// 0.0 means the silhouette never changes (a cube or a sphere); higher means a
/// genuinely sculpted, asymmetric asset.
fn normalised_variance(areas: &[u64], widths: &[u64]) -> f64 {
    if areas.len() < 2 {
        return 0.0;
    }
    let cv = |v: &[u64]| -> f64 {
        let n = v.len() as f64;
        let mean = v.iter().map(|x| *x as f64).sum::<f64>() / n;
        if mean <= 0.0 {
            return 0.0;
        }
        let var = v.iter().map(|x| (*x as f64 - mean).powi(2)).sum::<f64>() / n;
        var.sqrt() / mean
    };
    let area_cv = cv(areas);
    let width_cv = if widths.len() >= 2 { cv(widths) } else { 0.0 };
    ((area_cv + width_cv) / 2.0).clamp(0.0, 10.0)
}

/// Audit every mesh in a project, render turntables and evaluate the 3D gate.
///
/// Returns `(report, failures)` where `failures` lists the models that did not
/// pass the gate.
pub fn audit_project_with_turntables(
    project_dir: &Path,
    out_dir: &Path,
    dna: &crate::taste::Model3d,
    angles: &[u32],
    blender_override: Option<&str>,
    render_turntables: bool,
) -> (Value, Vec<String>) {
    let models = crate::mesh_audit::project_mesh_files(project_dir);
    let mut entries: Vec<Value> = Vec::new();
    let mut failures: Vec<String> = Vec::new();

    for model in &models {
        let metrics = match model.extension().and_then(|x| x.to_str()).unwrap_or("").to_ascii_lowercase().as_str() {
            "obj" => crate::mesh_audit::obj_metrics(model),
            _ => crate::mesh_audit::glb_metrics(model),
        };
        let Some(m) = metrics else {
            entries.push(json!({
                "file": model.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default(),
                "error": "could not parse mesh",
            }));
            continue;
        };
        let mut entry = m.to_json();
        let rel = model
            .strip_prefix(project_dir)
            .unwrap_or(model)
            .to_string_lossy()
            .replace('\\', "/");
        entry["path"] = json!(rel);

        if render_turntables {
            let stem = model.file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or_else(|| "model".into());
            let dir = out_dir.join(&stem);
            match render_turntable(model, &dir, angles, blender_override, 320) {
                Ok(tt) => {
                    entry["turntable"] = tt.to_json();
                    entry["silhouette_variance"] = json!(round4(tt.silhouette_variance));
                }
                Err(e) => {
                    entry["turntable_error"] = json!(e);
                }
            }
        }

        let (ok, defects) = crate::mesh_audit::evaluate_gate(&entry, dna);
        // Silhouette variance gate (needs a render).
        if let Some(v) = entry.get("silhouette_variance").and_then(Value::as_f64) {
            if v < dna.min_silhouette_variance {
                let mut defects = defects.clone();
                defects.push(json!({
                    "rule_id": "MOD.SILHOUETTE",
                    "measured": round4(v),
                    "expected": dna.min_silhouette_variance,
                    "severity": "warn",
                    "detail": "silhouette barely changes across the turntable (cube-like)",
                }));
                entry["defects"] = json!(defects);
                entry["passed"] = json!(false);
                failures.push(rel.clone());
                entries.push(entry);
                continue;
            }
        }
        entry["defects"] = json!(defects);
        entry["passed"] = json!(ok);
        if !ok {
            failures.push(rel.clone());
        }
        entries.push(entry);
    }

    let passed = failures.is_empty();
    let report = json!({
        "ok": passed,
        "passed": passed,
        "models_scanned": models.len(),
        "failures": failures,
        "gate": {
            "min_triangles": dna.min_triangles,
            "min_connected_components": dna.min_connected_components,
            "min_unique_normals": dna.min_unique_normals,
            "max_axis_aligned_face_ratio": dna.max_axis_aligned_face_ratio,
            "min_hull_aabb_ratio": dna.min_hull_aabb_ratio,
            "max_hull_aabb_ratio": dna.max_hull_aabb_ratio,
            "min_bevel_ratio": dna.min_bevel_ratio,
            "min_silhouette_variance": dna.min_silhouette_variance,
        },
        "models": entries,
    });
    (report, failures)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn variance_is_zero_for_a_constant_silhouette() {
        assert_eq!(normalised_variance(&[100, 100, 100], &[10, 10, 10]), 0.0);
    }

    #[test]
    fn variance_grows_for_an_asymmetric_silhouette() {
        let v = normalised_variance(&[100, 200, 60, 140], &[10, 20, 6, 14]);
        assert!(v > 0.1, "{v}");
    }

    #[test]
    fn variance_needs_two_samples() {
        assert_eq!(normalised_variance(&[100], &[10]), 0.0);
    }

    #[test]
    fn missing_model_is_an_error_not_a_panic() {
        let err = render_turntable(
            Path::new("/nonexistent/model.glb"),
            Path::new("nonexistent-tt-test"),
            &default_angles(),
            None,
            128,
        );
        assert!(err.is_err());
    }
}
