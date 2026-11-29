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
pub mod place_analyzer;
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

/// POST /api/projects/:id/taste/analyze — build (or refresh) the taste DNA.
///
/// v1.47 token immutability guard: an existing canonical DNA is never rewritten by
/// reference-derived guesses. A rewrite requires BOTH allow_token_rewrite=true and a
/// canonical_source (an inline token object or a project-relative path to a canonical
/// DNA / tokens JSON). Analysis still runs and references still accumulate; only the
/// protected token sections are kept. The pinned hash makes drift visible.
pub fn analyze_route(project_dir: &Path, slug: &str, body: &Value) -> Value {
    let existing = read_dna(project_dir).ok();
    let pin = read_token_pin(project_dir);
    let pinned_hash = pin
        .as_ref()
        .and_then(|p| p.get("hash"))
        .and_then(Value::as_str)
        .map(str::to_string);
    let canonical_hash = existing.as_ref().map(token_sections_hash);
    let drift_detected = match (&pinned_hash, &canonical_hash) {
        (Some(p), Some(c)) => p != c,
        _ => false,
    };

    let flag = body.get("allow_token_rewrite").and_then(Value::as_bool) == Some(true);
    let source = canonical_source_sections(project_dir, slug, body);
    // The very first write bootstraps the canonical document; every later write
    // is guarded unless the owner explicitly re-approved a canonical source.
    let bootstrap = existing.is_none();
    let authorized = flag && source.is_some();
    let blocked = !bootstrap && !authorized;
    let source_hash = source.as_ref().map(|(_, h)| h.clone());

    let outcome = analyze::analyze(project_dir, slug, body);
    let mut dna = outcome.dna;
    // Merge with any existing document so repeated analysis accumulates references.
    let mut conflicts: Vec<String> = Vec::new();
    if let Some(existing) = &existing {
        let mut merged = existing.clone();
        conflicts = merged.merge_from(&dna);
        dna = merged;
    }
    if blocked {
        let canonical = existing.expect("blocked implies an existing canonical DNA");
        apply_token_sections(&mut dna, &token_sections(&canonical));
        // Conflicts on protected sections were rejected, not resolved.
        conflicts.retain(|c| !PROTECTED_TOKEN_SECTIONS.contains(&c.as_str()));
    } else if let Some((sections, _)) = &source {
        // Only the sections named by the owner's canonical source change;
        // every other protected section stays pinned to its canonical value.
        let base = existing
            .as_ref()
            .map(token_sections)
            .unwrap_or_else(|| token_sections(&dna));
        apply_token_sections(&mut dna, &merge_token_sections(&base, sections));
    }

    dna.generated_at = now_rfc3339();
    let errors = dna.validate();
    let written = write_dna(project_dir, &dna);
    let resulting_hash = token_sections_hash(&dna);

    // A blocked run must not silently fix a detected drift: keep the old pin.
    // Bootstrap, an explicit re-approval and a first-time pin on an existing
    // document are the only cases that advance the pin.
    if written.is_ok() && (!blocked || pin.is_none()) {
        let _ = write_token_pin(project_dir, &resulting_hash, authorized);
    }

    let guard = json!({
        "blocked": blocked,
        "reason": if blocked { "canonical_token_guard" } else { "allowed" },
        "required_flag": "allow_token_rewrite=true",
        "required_source": "canonical_source",
        "flag_supplied": flag,
        "canonical_source_supplied": source.is_some(),
        "protected_sections": PROTECTED_TOKEN_SECTIONS,
        "pinned_hash": pinned_hash,
        "canonical_hash": canonical_hash,
        "source_hash": source_hash,
        "resulting_hash": resulting_hash,
        "drift_detected": drift_detected,
        "pin_path": TOKEN_PIN_REL,
    });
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
        "token_rewrite_blocked": guard,
        "token_rewrite_blocked_bool": blocked,
        "token_pin_path": TOKEN_PIN_REL,
        "token_sections_hash": resulting_hash,
    })
}

// ---------------------------------------------------------------------------
// v1.47 canonical token immutability
// ---------------------------------------------------------------------------

/// Token-bearing DNA sections that analysis may not change without re-approval.
pub const PROTECTED_TOKEN_SECTIONS: [&str; 8] = [
    "scale",
    "typography",
    "button_geometry",
    "color",
    "motion",
    "model3d",
    "layout",
    "overrides",
];

/// Sidecar that pins the hash of the canonical token sections.
pub const TOKEN_PIN_REL: &str = "taste.dna.pin.json";

/// The protected part of a DNA document, as a stable JSON value.
pub fn token_sections(dna: &TasteDna) -> Value {
    let full = serde_json::to_value(dna).unwrap_or_else(|_| json!({}));
    let mut out = serde_json::Map::new();
    if let Some(map) = full.as_object() {
        for key in PROTECTED_TOKEN_SECTIONS {
            if let Some(v) = map.get(key) {
                out.insert(key.to_string(), v.clone());
            }
        }
    }
    Value::Object(out)
}

fn hash_value(v: &Value) -> String {
    use sha2::{Digest, Sha256};
    let text = serde_json::to_string(v).unwrap_or_default();
    let mut h = Sha256::new();
    h.update(text.as_bytes());
    h.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

/// SHA-256 of the canonical token sections (independent of generated_at/references).
pub fn token_sections_hash(dna: &TasteDna) -> String {
    hash_value(&token_sections(dna))
}

fn read_token_pin(project_dir: &Path) -> Option<Value> {
    let v: Value = serde_json::from_str(
        &std::fs::read_to_string(project_dir.join(TOKEN_PIN_REL)).ok()?,
    )
    .ok()?;
    let hash = v.get("hash")?.as_str()?;
    if hash.len() != 64 {
        return None;
    }
    Some(v)
}

fn write_token_pin(project_dir: &Path, hash: &str, reapproved: bool) -> Result<(), String> {
    let body = json!({
        "version": 1,
        "algorithm": "sha256",
        "sections": PROTECTED_TOKEN_SECTIONS,
        "hash": hash,
        "reapproved": reapproved,
        "updated_at": now_rfc3339(),
    });
    let tmp = project_dir.join(format!("{TOKEN_PIN_REL}.tmp"));
    std::fs::write(&tmp, format!("{body}\n")).map_err(|e| format!("write {TOKEN_PIN_REL}: {e}"))?;
    std::fs::rename(&tmp, project_dir.join(TOKEN_PIN_REL))
        .map_err(|e| format!("commit {TOKEN_PIN_REL}: {e}"))
}

fn resolve_project_file(project_dir: &Path, rel: &str) -> Option<std::path::PathBuf> {
    let p = Path::new(rel);
    let joined = if p.is_absolute() {
        p.to_path_buf()
    } else {
        project_dir.join(p)
    };
    let base = project_dir.canonicalize().ok()?;
    let canon = joined.canonicalize().ok()?;
    if canon.starts_with(&base) {
        Some(canon)
    } else {
        None
    }
}

/// Resolve canonical_source into complete token sections plus their hash.
/// Accepts an inline object or a project-relative path to a canonical DNA / tokens
/// JSON. Both full DNA sections and design_tokens-shaped (or flat) token tables
/// are understood. Returns None when no usable source was supplied.
fn canonical_source_sections(project_dir: &Path, slug: &str, body: &Value) -> Option<(Value, String)> {
    let src = body.get("canonical_source")?;
    let value = match src {
        Value::String(rel) => {
            let path = resolve_project_file(project_dir, rel.trim())?;
            let text = std::fs::read_to_string(path).ok()?;
            serde_json::from_str::<Value>(&text).ok()?
        }
        Value::Object(_) => src.clone(),
        _ => return None,
    };
    let inner = value
        .get("design_tokens")
        .or_else(|| value.get("tokens"))
        .unwrap_or(&value);
    let sections = if inner
        .as_object()
        .map(|m| PROTECTED_TOKEN_SECTIONS.iter().any(|k| m.contains_key(*k)))
        .unwrap_or(false)
    {
        let mut out = serde_json::Map::new();
        if let Some(map) = inner.as_object() {
            for k in PROTECTED_TOKEN_SECTIONS {
                if let Some(v) = map.get(k) {
                    out.insert(k.to_string(), v.clone());
                }
            }
        }
        Value::Object(out)
    } else {
        // Reuse the analyzer token application so the canonical source is
        // interpreted exactly like the documented design_tokens request shape.
        let tokens = if inner.as_object().map(|m| m.keys().any(|k| k.contains('.'))).unwrap_or(false) {
            flat_tokens_to_design_tokens(inner)
        } else {
            inner.clone()
        };
        if !tokens.is_object() {
            return None;
        }
        let derived = analyze::analyze(project_dir, slug, &json!({ "design_tokens": tokens }));
        token_sections(&derived.dna)
    };
    if sections.as_object().map(|m| m.is_empty()).unwrap_or(true) {
        return None;
    }
    Some((sections.clone(), hash_value(&sections)))
}

/// Minimal adapter for flat token tables (color.accent, text.body_px, ...).
fn flat_tokens_to_design_tokens(flat: &Value) -> Value {
    let mut dt = serde_json::Map::new();
    let Some(map) = flat.as_object() else {
        return Value::Object(dt);
    };
    fn obj<'a>(dt: &'a mut serde_json::Map<String, Value>, path: &[&str]) -> &'a mut serde_json::Map<String, Value> {
        let mut cur = dt;
        for key in path {
            let entry = cur
                .entry((*key).to_string())
                .or_insert_with(|| json!({}));
            if !entry.is_object() {
                *entry = json!({});
            }
            cur = entry.as_object_mut().expect("object entry");
        }
        cur
    }
    fn put(dt: &mut serde_json::Map<String, Value>, path: &[&str], name: &str, value: &Value) {
        obj(dt, path).insert(name.to_string(), value.clone());
    }
    for (key, value) in map {
        match key.as_str() {
            "meta.font" => {
                if let Some(font) = value.as_str() {
                    obj(&mut dt, &["typography"]).insert("display_font".into(), json!(font));
                    obj(&mut dt, &["typography"]).insert("body_font".into(), json!(font));
                }
            }
            "text.min_body_px" => put(&mut dt, &["typography"], "min_body_px", value),
            "text.max_line_chars" => put(&mut dt, &["typography"], "max_line_chars", value),
            "text.uppercase_chrome" => put(&mut dt, &["typography"], "uppercase", value),
            "text.outline_px" => put(&mut dt, &["typography"], "outline_px", value),
            "stroke.ui_ring_px" | "stroke.card_px" => put(&mut dt, &["button"], "stroke_px", value),
            "stroke.ui_ring_color" | "stroke.card_color" => put(&mut dt, &["button"], "stroke_color", value),
            "depth.button_px" => put(&mut dt, &["button"], "depth_px", value),
            "depth.button_color" => put(&mut dt, &["button"], "depth_color", value),
            "radius.button" => put(&mut dt, &["button"], "corner_radius_px", value),
            "size.min_hit_px" => put(&mut dt, &["scale"], "min_hit_px", value),
            "size.min_visual_px" => put(&mut dt, &["scale"], "min_visual_px", value),
            "size.hud_min_px" => put(&mut dt, &["scale"], "hud_min_px", value),
            "size.panel_padding_px" => put(&mut dt, &["layout"], "panel_padding_px", value),
            "size.safe_margin_px" => put(&mut dt, &["layout"], "safe_margin_px", value),
            "size.spacing_px" => put(&mut dt, &["layout"], "spacing_scale_px", value),
            _ => {
                if let Some((section, rest)) = key.split_once('.') {
                    match section {
                        "color" => {
                            if let Some(tier) = rest.strip_prefix("rarity.") {
                                obj(&mut dt, &["color", "rarity", tier]).insert("fill".into(), value.clone());
                            } else {
                                put(&mut dt, &["color"], rest, value);
                            }
                        }
                        "text" => {
                            if let Some(role) = rest.strip_suffix("_px") {
                                obj(&mut dt, &["typography", "size_scale_px"])
                                    .insert(role.to_string(), value.clone());
                            }
                        }
                        _ => {}
                    }
                }
            }
        }
    }
    Value::Object(dt)
}

fn merge_token_sections(base: &Value, source: &Value) -> Value {
    let mut out = base.clone();
    if let (Some(dst), Some(src)) = (out.as_object_mut(), source.as_object()) {
        for (key, value) in src {
            if PROTECTED_TOKEN_SECTIONS.contains(&key.as_str()) {
                dst.insert(key.clone(), value.clone());
            }
        }
    }
    out
}

fn apply_token_sections(dna: &mut TasteDna, sections: &Value) {
    let mut full = serde_json::to_value(dna.clone()).unwrap_or_else(|_| json!({}));
    if let (Some(dst), Some(src)) = (full.as_object_mut(), sections.as_object()) {
        for (key, value) in src {
            if PROTECTED_TOKEN_SECTIONS.contains(&key.as_str()) {
                dst.insert(key.clone(), value.clone());
            }
        }
    }
    if let Ok(restored) = serde_json::from_value::<TasteDna>(full) {
        *dna = restored;
    }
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
