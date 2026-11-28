//! Universal Game Analyzer & Taste Capture.
//!
//! * [`dna`] — the `taste.dna.json` document (strict, versioned, game-agnostic).
//! * [`analyze`] — deterministic reference ingestion and DNA generation.
//! * [`audit`] — Taste Compliance Auditor producing file-level defects.
//! * [`schema`] — the published JSON Schema.
//!
//! Nothing here is hardcoded to one game: every threshold lives in the DNA, and the
//! DNA itself falls back to a documented universal baseline when a project supplies
//! no reference material.

pub mod analyze;
pub mod audit;
pub mod dna;
pub mod schema;

use serde_json::{json, Value};
use std::path::Path;

pub use audit::{AuditReport, Finding, Severity};
pub use dna::{
    A11y, ButtonGeometry, Color, Gradient, Layout, Model3d, Motion, MotionSpec, Overrides,
    Padding, Provenance, Reference, Rarity, Scale, Shadow, TasteDna, Typography, WorldLighting,
    TASTE_ANALYZER_VERSION, TASTE_DNA_FILENAME, TASTE_SCHEMA_VERSION,
};

/// Project-relative path of the taste artifact.
pub const TASTE_DNA_REL: &str = "taste.dna.json";

/// Write the DNA document into a project directory (atomic).
pub fn write_dna(project_dir: &Path, dna: &TasteDna) -> Result<(), String> {
    let path = project_dir.join(TASTE_DNA_REL);
    let tmp = project_dir.join(format!("{TASTE_DNA_REL}.tmp"));
    let body = format!("{}\n", dna.canonical_json());
    std::fs::write(&tmp, body).map_err(|e| format!("write {TASTE_DNA_REL}: {e}"))?;
    std::fs::rename(&tmp, &path).map_err(|e| format!("commit {TASTE_DNA_REL}: {e}"))?;
    Ok(())
}

/// Read the DNA document from a project directory.
pub fn read_dna(project_dir: &Path) -> Result<TasteDna, (u16, String)> {
    let path = project_dir.join(TASTE_DNA_REL);
    let text = std::fs::read_to_string(&path)
        .map_err(|_| (404, format!("no {TASTE_DNA_REL} in this project; run taste analyze first")))?;
    let v: Value = serde_json::from_str(&text)
        .map_err(|e| (400, format!("{TASTE_DNA_REL} is not valid JSON: {e}")))?;
    let errs = schema::validate_json(&v);
    if !errs.is_empty() {
        return Err((400, format!("{TASTE_DNA_REL} failed validation: {}", errs.join("; "))));
    }
    serde_json::from_value::<TasteDna>(v)
        .map_err(|e| (400, format!("{TASTE_DNA_REL} could not be decoded: {e}")))
}

/// Load the DNA for a project, falling back to the universal baseline.
pub fn load_or_baseline(project_dir: &Path, slug: &str) -> TasteDna {
    read_dna(project_dir).unwrap_or_else(|_| TasteDna::baseline(slug))
}

/// `POST /api/projects/:id/taste/analyze` — build (or refresh) the taste DNA.
pub fn analyze_route(project_dir: &Path, slug: &str, body: &Value) -> Value {
    let outcome = analyze::analyze(project_dir, slug, body);
    let mut dna = outcome.dna;
    // Merge with any existing document so repeated analysis accumulates references.
    let mut conflicts: Vec<String> = Vec::new();
    if let Ok(existing) = read_dna(project_dir) {
        if !existing.references.is_empty() || existing.provenance.analyzer != "baseline" {
            let mut merged = existing;
            conflicts = merged.merge_from(&dna);
            dna = merged;
        }
    }
    dna.generated_at = now_rfc3339();
    let errors = dna.validate();
    let written = write_dna(project_dir, &dna);
    json!({
        "ok": written.is_ok() && errors.is_empty(),
        "dna_path": TASTE_DNA_REL,
        "dna": dna,
        "dna_hash": dna.hash(),
        "schema_version": dna.schema_version,
        "analyzer_version": dna.analyzer_version,
        "references_ingested": outcome.references.len(),
        "reference_features": outcome.references.iter().map(|r| r.to_map()).collect::<Vec<_>>(),
        "merge_conflicts": conflicts,
        "warnings": outcome.warnings,
        "validation_errors": errors,
        "written": written.is_ok(),
        "write_error": written.err(),
    })
}

/// `GET /api/projects/:id/taste/dna` — return the current taste document.
pub fn dna_route(project_dir: &Path, slug: &str) -> Value {
    match read_dna(project_dir) {
        Ok(dna) => json!({
            "ok": true,
            "dna_path": TASTE_DNA_REL,
            "dna": dna,
            "dna_hash": dna.hash(),
            "schema_version": dna.schema_version,
        }),
        Err((code, msg)) => json!({
            "ok": false,
            "status": code,
            "error": msg,
            "fallback_baseline": TasteDna::baseline(slug),
        }),
    }
}

/// `POST /api/projects/:id/taste/audit` — score the project against its DNA.
pub fn audit_route(project_dir: &Path, slug: &str, body: &Value) -> Value {
    let dna = match body.get("dna") {
        Some(v) if v.is_object() => match serde_json::from_value::<TasteDna>(v.clone()) {
            Ok(d) => d,
            Err(e) => {
                return json!({
                    "ok": false,
                    "status": 400,
                    "error": format!("supplied dna could not be decoded: {e}"),
                })
            }
        },
        _ => load_or_baseline(project_dir, slug),
    };
    let report = audit::audit(project_dir, &dna);
    let mut out = report.to_json();
    if let Some(obj) = out.as_object_mut() {
        obj.insert("dna_hash".to_string(), json!(dna.hash()));
        obj.insert("dna_path".to_string(), json!(TASTE_DNA_REL));
        obj.insert("used_baseline".to_string(), json!(read_dna(project_dir).is_err()));
    }
    out
}

/// RFC3339-ish timestamp (UTC, second precision) without pulling in a date crate.
pub fn now_rfc3339() -> String {
    let secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    // Days since epoch -> civil date (Howard Hinnant's algorithm).
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    let (h, mi, s) = (rem / 3600, (rem % 3600) / 60, rem % 60);
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = if m <= 2 { y + 1 } else { y };
    format!("{y:04}-{m:02}-{d:02}T{h:02}:{mi:02}:{s:02}Z")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn timestamp_is_iso_like() {
        let t = now_rfc3339();
        assert_eq!(t.len(), 20, "{t}");
        assert!(t.ends_with('Z'));
        assert_eq!(&t[4..5], "-");
    }

    #[test]
    fn baseline_fallback_when_no_document() {
        let dir = std::env::temp_dir().join(format!("taste-mod-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let dna = load_or_baseline(&dir, "demo");
        assert_eq!(dna.provenance.analyzer, "baseline");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn round_trip_write_read() {
        let dir = std::env::temp_dir().join(format!("taste-mod2-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let dna = TasteDna::baseline("demo");
        write_dna(&dir, &dna).unwrap();
        let back = read_dna(&dir).unwrap();
        assert_eq!(back.hash(), dna.hash());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
