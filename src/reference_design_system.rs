//! Reference-derived design system — deterministic, offline extraction from a
//! project that declares a reference game, plus the blocking conformance gate.
//!
//! Pure extraction never writes and never uses the network. The gate reads the
//! extracted system, the canonical DNA, the project's live tokens and the
//! approval snapshot, and fails closed on every protected-field conflict.

use crate::opencloud::{now_iso, safe_rel, sha256_hex};
use crate::png_io::decode_rgba;
use crate::reference_search::write_json_atomic;
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

pub const REFERENCE_DESIGN_SYSTEM_SCHEMA: &str = "openro-reference-design-system/v1";
pub const SNAPSHOT_SCHEMA: &str = "openro-reference-design-system-snapshot/v1";
pub const GATE_SCHEMA: &str = "openro-reference-conformance-gate/v1";
pub const SNAPSHOT_REL: &str = "ops/ui/reference-design-system.json";
pub const CANONICAL_DNA_REL: &str = "ops/ui/taste.dna.canonical.json";
pub const DESIGN_DOC_REL: &str = "ops/ui/DESIGN-SYSTEM.md";
pub const CONTRACT_REL: &str = ".harness/contract.json";
pub const TASTE_DNA_REL: &str = "taste.dna.json";
pub const STATUS_PROPOSED: &str = "proposed";
pub const STATUS_APPROVED: &str = "approved";

fn read_rel_bytes(project_dir: &Path, rel: &str) -> Option<Vec<u8>> {
    let path = safe_rel(project_dir, rel).ok()?;
    fs::read(path).ok()
}

fn read_rel_json(project_dir: &Path, rel: &str) -> Option<Value> {
    let bytes = read_rel_bytes(project_dir, rel)?;
    serde_json::from_slice(&bytes).ok()
}

fn jstr(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Number(n) => n.to_string(),
        _ => String::new(),
    }
}

fn round6(f: f64) -> f64 {
    (f * 1_000_000.0_f64).round() / 1_000_000.0_f64
}

/// Detect a declared reference game. Returns None when nothing declares one
/// so the gate can fail closed instead of guessing a default style.
pub fn detect_reference_declaration(project_dir: &Path) -> Option<Value> {
    let mut declared = false;
    let mut universe = String::new();
    let mut source = String::new();
    let mut required: Vec<String> = Vec::new();

    if let Some(contract) = read_rel_json(project_dir, CONTRACT_REL) {
        if contract.get("reference_game").is_some() || contract.get("reference").is_some() {
            declared = true;
        }
        if let Some(benchmark) = contract.get("benchmark") {
            if let Some(u) = benchmark.get("universe_id").or_else(|| benchmark.get("universeId")) {
                universe = jstr(u);
                source = format!("{CONTRACT_REL}:benchmark.universe_id");
                declared = true;
            }
            if benchmark.get("name").and_then(Value::as_str).is_some_and(|s| !s.is_empty()) {
                declared = true;
            }
        }
        if let Some(ui) = contract.get("ui_variant") {
            if ui.get("use_teardown_reference").and_then(Value::as_bool) == Some(true) {
                declared = true;
            }
            if let Some(arr) = ui.get("reference_screenshots").and_then(Value::as_array) {
                required = arr.iter().filter_map(Value::as_str).map(str::to_string).collect();
                if !required.is_empty() {
                    declared = true;
                }
            }
        }
    }

    if universe.is_empty() {
        if let Ok(entries) = fs::read_dir(project_dir.join("refs").join("teardowns")) {
            let mut dirs: Vec<String> = entries
                .filter_map(Result::ok)
                .filter(|e| e.file_type().map(|t| t.is_dir()).unwrap_or(false))
                .map(|e| e.file_name().to_string_lossy().into_owned())
                .filter(|n| !n.is_empty() && n.chars().all(|c| c.is_ascii_digit()))
                .collect();
            dirs.sort();
            if let Some(first) = dirs.first() {
                universe = first.clone();
                source = "refs/teardowns".to_string();
                declared = true;
            }
        }
    }

    if !declared {
        return None;
    }

    if let Some(bytes) = read_rel_bytes(project_dir, DESIGN_DOC_REL) {
        let doc = String::from_utf8_lossy(&bytes);
        let mut doc_rels = documented_screenshot_rels(&doc, &universe);
        required.append(&mut doc_rels);
    }
    required.sort();
    required.dedup();

    Some(json!({
        "declared": true,
        "universe": universe,
        "source": source,
        "required_screenshots": required,
        "design_doc_rel": DESIGN_DOC_REL,
    }))
}

/// Parse backticked screenshot names from the design-system doc. Handles a
/// full project-relative path, a bare filename, and the stem_01/03.png
/// shorthand used for the tier-board frame range.
fn documented_screenshot_rels(doc: &str, universe: &str) -> Vec<String> {
    let tick = char::from(96);
    let mut out = Vec::new();
    let mut rest = doc;
    while let Some(start) = rest.find(tick) {
        let after = &rest[start + 1..];
        let Some(end) = after.find(tick) else { break };
        let token = after[..end].trim();
        if token.ends_with(".png") && !token.contains("..") {
            if token.starts_with("refs/") {
                out.push(token.to_string());
            } else if let Some((base, tail)) = token.split_once('/') {
                let base_digits: String = base
                    .chars()
                    .rev()
                    .take_while(|c| c.is_ascii_digit())
                    .collect::<Vec<_>>()
                    .into_iter()
                    .rev()
                    .collect();
                let tail_digits: String = tail.chars().filter(|c| c.is_ascii_digit()).collect();
                if !base_digits.is_empty() && tail_digits.len() >= 2 {
                    let lo: u32 = base_digits.parse().unwrap_or(0);
                    let hi: u32 = tail_digits[..2].parse().unwrap_or(lo);
                    let stem = &base[..base.len() - base_digits.len()];
                    for n in lo..=hi {
                        out.push(format!(
                            "refs/teardowns/{universe}/screenshots/{stem}{n:02}.png"
                        ));
                    }
                }
            } else {
                out.push(format!("refs/teardowns/{universe}/screenshots/{token}"));
            }
        }
        rest = &after[end + 1..];
    }
    out.sort();
    out.dedup();
    out
}

fn scan_size_pairs(line: &str) -> Vec<(u32, u32)> {
    let bytes = line.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i].is_ascii_digit() {
            let s = i;
            while i < bytes.len() && bytes[i].is_ascii_digit() {
                i += 1;
            }
            if i < bytes.len() && bytes[i] == b'x' {
                if let Ok(w) = line[s..i].parse::<u32>() {
                    i += 1;
                    let s2 = i;
                    while i < bytes.len() && bytes[i].is_ascii_digit() {
                        i += 1;
                    }
                    if i > s2 {
                        if let Ok(h) = line[s2..i].parse::<u32>() {
                            out.push((w, h));
                            continue;
                        }
                    }
                }
            }
            continue;
        }
        i += 1;
    }
    out
}

fn parse_sizing(doc: &str) -> Vec<Value> {
    let mut section = false;
    let mut out = Vec::new();
    for line in doc.lines() {
        let t = line.trim();
        if t.starts_with("### Sizing") {
            section = true;
            continue;
        }
        if section && t.starts_with('#') {
            break;
        }
        if !section || !t.contains("->") {
            continue;
        }
        let mut label = t
            .split('~')
            .next()
            .unwrap_or("")
            .trim()
            .trim_start_matches('-')
            .trim()
            .to_string();
        if label.len() > 48 {
            label.truncate(48);
        }
        let pairs = scan_size_pairs(t);
        if pairs.len() >= 2 {
            let (rw, rh) = pairs[0];
            let (aw, ah) = pairs[1];
            out.push(json!({
                "label": label,
                "reference_w": rw,
                "reference_h": rh,
                "authored_w": aw,
                "authored_h": ah,
            }));
        }
    }
    out
}

fn parse_map_language(doc: &str) -> Vec<String> {
    let mut section = false;
    let mut out = Vec::new();
    for line in doc.lines() {
        let t = line.trim();
        if t.starts_with("### Map / 3D language") {
            section = true;
            continue;
        }
        if section && t.starts_with('#') {
            break;
        }
        if section && t.starts_with('-') {
            let s = t.trim_start_matches('-').trim();
            if !s.is_empty() {
                out.push(s.to_string());
            }
        }
    }
    out
}

fn measure_png(bytes: &[u8]) -> Result<Value, String> {
    let (w, h, px) = decode_rgba(bytes)?;
    let total = px.len();
    if total == 0 {
        return Err("PNG has no pixels".to_string());
    }
    let step = std::cmp::max(1, total / 20_000);
    let mut lum_sum = 0.0_f64;
    let mut sat_sum = 0.0_f64;
    let mut counted = 0_u64;
    let mut buckets: BTreeMap<String, u64> = BTreeMap::new();
    for p in px.iter().step_by(step) {
        if p[3] < 32 {
            continue;
        }
        let r = p[0] as f64;
        let g = p[1] as f64;
        let b = p[2] as f64;
        let max = r.max(g).max(b);
        let min = r.min(g).min(b);
        lum_sum += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0;
        sat_sum += if max > 0.0 { (max - min) / max } else { 0.0 };
        counted += 1;
        let key = format!(
            "#{:02X}{:02X}{:02X}",
            (p[0] >> 4) * 17,
            (p[1] >> 4) * 17,
            (p[2] >> 4) * 17
        );
        *buckets.entry(key).or_insert(0) += 1;
    }
    let n = counted.max(1) as f64;
    let mut ranked: Vec<(u64, String)> = buckets
        .into_iter()
        .map(|(hex, count)| (count, hex))
        .collect();
    ranked.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    let dominant: Vec<String> = ranked.into_iter().take(6).map(|(_, h)| h).collect();

    let mut edges = 0_u64;
    let mut pairs = 0_u64;
    let w = w as usize;
    for y in (0..h as usize).step_by(2) {
        for x in 1..w {
            let a = px[y * w + x - 1];
            let b = px[y * w + x];
            if a[3] < 32 || b[3] < 32 {
                continue;
            }
            let la = (0.2126 * a[0] as f64 + 0.7152 * a[1] as f64 + 0.0722 * a[2] as f64) / 255.0;
            let lb = (0.2126 * b[0] as f64 + 0.7152 * b[1] as f64 + 0.0722 * b[2] as f64) / 255.0;
            if (la - lb).abs() > 0.22 {
                edges += 1;
            }
            pairs += 1;
        }
    }
    Ok(json!({
        "width": w,
        "height": h,
        "mean_luminance": round6(lum_sum / n),
        "mean_saturation": round6(sat_sum / n),
        "edge_density": round6(edges as f64 / pairs.max(1) as f64),
        "dominant_hexes": dominant,
    }))
}

fn discover_screenshots(project_dir: &Path, universe: &str) -> (Vec<Value>, Vec<String>) {
    let mut out = Vec::new();
    let mut missing = Vec::new();
    let rel_dir = format!("refs/teardowns/{universe}/screenshots");
    let Some(dir) = safe_rel(project_dir, &rel_dir).ok() else {
        return (out, missing);
    };
    let Ok(entries) = fs::read_dir(dir) else {
        return (out, missing);
    };
    let mut files: Vec<PathBuf> = entries
        .filter_map(Result::ok)
        .map(|e| e.path())
        .filter(|p| p.is_file() && p.extension().and_then(|e| e.to_str()) == Some("png"))
        .collect();
    files.sort();
    for path in files {
        let rel = path
            .strip_prefix(project_dir)
            .unwrap_or(path.as_path())
            .to_string_lossy()
            .into_owned();
        let Ok(bytes) = fs::read(&path) else {
            missing.push(rel);
            continue;
        };
        match measure_png(&bytes) {
            Ok(mut measured) => {
                measured["path"] = json!(rel);
                measured["sha256"] = json!(sha256_hex(&bytes));
                out.push(measured);
            }
            Err(_) => missing.push(rel),
        }
    }
    (out, missing)
}

/// Hash of a rendered system document. Stored in the snapshot so any source
/// drift (canonical DNA, screenshots, doc, sizing table) is detectable.
pub fn extraction_hash(system: &Value) -> String {
    let text = serde_json::to_string(system).unwrap_or_default();
    sha256_hex(text.as_bytes())
}

/// Pure, deterministic, offline extraction of the reference-derived system.
pub fn extract_reference_design_system(project_dir: &Path) -> Result<Value, String> {
    let declaration = detect_reference_declaration(project_dir)
        .ok_or_else(|| "no reference game is declared for this project".to_string())?;
    let canonical_bytes = read_rel_bytes(project_dir, CANONICAL_DNA_REL)
        .ok_or_else(|| format!("canonical DNA missing: {CANONICAL_DNA_REL}"))?;
    let canonical: Value = serde_json::from_slice(&canonical_bytes)
        .map_err(|e| format!("canonical DNA is invalid JSON: {e}"))?;

    let required = declaration["required_screenshots"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    let (mut sources, unreadable) =
        discover_screenshots(project_dir, declaration["universe"].as_str().unwrap_or(""));
    sources.sort_by(|a, b| {
        a["path"]
            .as_str()
            .unwrap_or("")
            .cmp(b["path"].as_str().unwrap_or(""))
    });
    let mut missing: Vec<String> = required
        .iter()
        .filter_map(Value::as_str)
        .filter(|rel| {
            safe_rel(project_dir, rel)
                .ok()
                .and_then(|p| fs::metadata(p).ok())
                .is_none()
        })
        .map(str::to_string)
        .collect();
    missing.extend(unreadable);
    missing.sort();
    missing.dedup();

    let doc = read_rel_bytes(project_dir, DESIGN_DOC_REL)
        .map(|b| String::from_utf8_lossy(&b).into_owned())
        .unwrap_or_default();
    let sizing = parse_sizing(&doc);
    let language = parse_map_language(&doc);

    let bg = canonical.get("button_geometry").cloned().unwrap_or_else(|| json!({}));
    let color = canonical.get("color").cloned().unwrap_or_else(|| json!({}));
    let typography = canonical.get("typography").cloned().unwrap_or_else(|| json!({}));
    let motion = canonical.get("motion").cloned().unwrap_or_else(|| json!({}));
    let model3d = canonical.get("model3d").cloned().unwrap_or_else(|| json!({}));
    let a11y_min_hit = canonical
        .get("overrides")
        .and_then(|o| o.get("a11y"))
        .and_then(|a| a.get("min_hit_px"))
        .cloned()
        .unwrap_or_else(|| json!(44.0));

    let mut protected = Map::new();
    for path in protected_paths(&canonical) {
        if let Some(v) = get_path(&canonical, &path) {
            protected.insert(path, v.clone());
        }
    }

    let checks = vec![
        check("reference_declared", true, jstr(&declaration["universe"])),
        check("canonical_dna_present", true, CANONICAL_DNA_REL.to_string()),
        check("required_screenshots_present", missing.is_empty(), missing.join(", ")),
        check("screenshots_measured", !sources.is_empty(), format!("{} source frames", sources.len())),
        check("sizing_table_parsed", !sizing.is_empty(), format!("{} measured sizes", sizing.len())),
        check("motion_tokens_present", !protected.is_empty(), format!("{} protected fields", protected.len())),
        check("palette_present", color.get("accent").is_some(), jstr(&color["accent"])),
        check("map_language_present", !language.is_empty(), format!("{} observed rules", language.len())),
    ];
    let all_passed = checks.iter().all(|c| c["passed"].as_bool() == Some(true));

    Ok(json!({
        "schema": REFERENCE_DESIGN_SYSTEM_SCHEMA,
        "reference": declaration,
        "canonical": {
            "path": CANONICAL_DNA_REL,
            "sha256": sha256_hex(&canonical_bytes),
        },
        "sources": sources,
        "button_geometry": {
            "ring_px": bg.get("stroke_px").cloned().unwrap_or_else(|| json!(null)),
            "ring_color": bg.get("stroke_color").cloned().unwrap_or_else(|| json!(null)),
            "gradient": bg.get("gradient").cloned().unwrap_or_else(|| json!({})),
            "depth_px": bg.get("depth_px").cloned().unwrap_or_else(|| json!(null)),
            "depth_color": bg.get("depth_color").cloned().unwrap_or_else(|| json!(null)),
            "corner_radius_ratio": bg.get("corner_radius_ratio").cloned().unwrap_or_else(|| json!(null)),
            "corner_radius_px": bg.get("corner_radius_px").cloned().unwrap_or_else(|| json!(null)),
            "min_hit_px": a11y_min_hit,
            "min_width_px": bg.get("min_width_px").cloned().unwrap_or_else(|| json!(null)),
            "min_height_px": bg.get("min_height_px").cloned().unwrap_or_else(|| json!(null)),
            "source": CANONICAL_DNA_REL,
        },
        "sizing": sizing,
        "motion": {
            "protected": protected,
            "tweens": motion.get("tween").cloned().unwrap_or_else(|| json!({})),
        },
        "palette": color,
        "typography": typography,
        "map_3d": {
            "world_lighting": model3d.get("world_lighting").cloned().unwrap_or_else(|| json!({})),
            "model3d": model3d,
            "language": language,
            "measured_hexes": sources.iter().map(|s| s["dominant_hexes"].clone()).collect::<Vec<_>>(),
        },
        "conformance": {
            "checks": checks,
            "all_passed": all_passed,
        },
    }))
}

fn check(id: &str, passed: bool, detail: String) -> Value {
    json!({ "id": id, "passed": passed, "detail": detail })
}

pub fn get_path<'a>(v: &'a Value, path: &str) -> Option<&'a Value> {
    let mut cur = v;
    for seg in path.split('.') {
        cur = cur.get(seg)?;
    }
    Some(cur)
}

/// Protected fields the reference system owns. Any project token that
/// disagrees with these blocks generation.
pub fn protected_paths(canonical: &Value) -> Vec<String> {
    let mut out = vec![
        "button_geometry.stroke_px".to_string(),
        "button_geometry.depth_px".to_string(),
        "overrides.a11y.min_hit_px".to_string(),
        "typography.body_font".to_string(),
        "typography.display_font".to_string(),
        "color.accent".to_string(),
    ];
    if let Some(tweens) = canonical
        .get("motion")
        .and_then(|m| m.get("tween"))
        .and_then(Value::as_object)
    {
        let mut names: Vec<String> = tweens.keys().cloned().collect();
        names.sort();
        for name in names {
            out.push(format!("motion.tween.{name}.duration_s"));
        }
    }
    out
}

fn flatten(value: &Value, prefix: &str, out: &mut Map<String, Value>) {
    if let Value::Object(map) = value {
        for (key, val) in map {
            let full = if prefix.is_empty() {
                key.clone()
            } else {
                format!("{prefix}.{key}")
            };
            if val.is_object() {
                flatten(val, &full, out);
            } else {
                out.insert(full, val.clone());
            }
        }
    }
}

struct Observed {
    source: String,
    key: String,
    value: Value,
}

fn observed_values(project_dir: &Path) -> Vec<Observed> {
    let mut out = Vec::new();
    if let Some(bytes) = read_rel_bytes(project_dir, TASTE_DNA_REL) {
        if let Ok(v) = serde_json::from_slice::<Value>(&bytes) {
            let mut flat = Map::new();
            flatten(&v, "", &mut flat);
            for (key, value) in flat {
                out.push(Observed {
                    source: TASTE_DNA_REL.to_string(),
                    key,
                    value,
                });
            }
        }
    }
    let Some(dir) = safe_rel(project_dir, "ops/ui").ok() else {
        return out;
    };
    let Ok(entries) = fs::read_dir(dir) else {
        return out;
    };
    let mut files: Vec<PathBuf> = entries
        .filter_map(Result::ok)
        .map(|e| e.path())
        .filter(|p| {
            p.is_file()
                && p.file_name()
                    .and_then(|n| n.to_str())
                    .is_some_and(|n| n.ends_with(".tokens.json"))
        })
        .collect();
    files.sort();
    for path in files {
        let rel = path
            .strip_prefix(project_dir)
            .unwrap_or(path.as_path())
            .to_string_lossy()
            .into_owned();
        let Ok(bytes) = fs::read(&path) else { continue };
        let Ok(v) = serde_json::from_slice::<Value>(&bytes) else { continue };
        if let Some(map) = v.as_object() {
            for (key, value) in map {
                if key == "meta" {
                    continue;
                }
                out.push(Observed {
                    source: rel.clone(),
                    key: key.clone(),
                    value: value.clone(),
                });
            }
        }
        if let Some(font) = v
            .get("meta")
            .and_then(|m| m.get("font"))
            .and_then(Value::as_str)
        {
            out.push(Observed {
                source: rel.clone(),
                key: "meta.font".to_string(),
                value: json!(font),
            });
        }
    }
    out
}

fn observed_keys(path: &str) -> Vec<String> {
    let mut keys = vec![path.to_string()];
    match path {
        "button_geometry.stroke_px" => keys.push("stroke.ui_ring_px".to_string()),
        "overrides.a11y.min_hit_px" => keys.push("size.min_hit_px".to_string()),
        "button_geometry.depth_px" => keys.push("depth.button_px".to_string()),
        "typography.body_font" | "typography.display_font" => {
            keys.push("meta.font".to_string());
        }
        _ => {
            if let Some(rest) = path.strip_prefix("motion.tween.") {
                if let Some(name) = rest.strip_suffix(".duration_s") {
                    keys.push(format!("motion.{name}.duration_s"));
                }
            }
        }
    }
    keys
}

fn value_matches(expected: &Value, observed: &Observed) -> bool {
    if observed.key == "meta.font" {
        let want = expected.as_str().unwrap_or("");
        return !want.is_empty()
            && observed.value.as_str().is_some_and(|got| got.contains(want));
    }
    match (expected, &observed.value) {
        (Value::Number(a), Value::Number(b)) => {
            (a.as_f64().unwrap_or(f64::NAN) - b.as_f64().unwrap_or(f64::INFINITY)).abs() < 1e-9
        }
        (Value::String(a), Value::String(b)) => a == b,
        (Value::Bool(a), Value::Bool(b)) => a == b,
        _ => false,
    }
}

/// Result of the blocking reference conformance gate.
#[derive(Clone, Debug)]
pub struct GateVerdict {
    pub passed: bool,
    pub stage: String,
    pub reasons: Vec<String>,
    pub checks: Value,
}

impl GateVerdict {
    pub fn to_json(&self) -> Value {
        json!({
            "schema": GATE_SCHEMA,
            "stage": self.stage,
            "passed": self.passed,
            "verdict": if self.passed { "PASS" } else { "FAIL" },
            "reasons": self.reasons,
            "checks": self.checks,
        })
    }
}

fn fail(stage: &str, reasons: Vec<String>, checks: Value) -> GateVerdict {
    GateVerdict {
        passed: false,
        stage: stage.to_string(),
        reasons,
        checks,
    }
}

/// Blocking precondition for UI generation (ui) and 3D generation (3d).
///
/// Fails closed when no reference is declared, canonical DNA is missing or
/// drifted, required screenshots are missing, tokens conflict on any protected
/// field, or the approved snapshot is absent/proposed/stale.
pub fn reference_conformance_gate(project_dir: &Path, stage: &str) -> GateVerdict {
    let stage = if stage.trim().is_empty() { "unspecified" } else { stage.trim() };
    let mut reasons = Vec::new();
    let mut checks = Map::new();

    let declaration = match detect_reference_declaration(project_dir) {
        Some(d) => d,
        None => {
            checks.insert("reference_declared".to_string(), json!(false));
            // v1.52.0: a genuinely original clean-room project has no reference
            // to conform to. Requiring an approved reference snapshot here
            // blocked the directed local forge of original hero assets; keep
            // the full gate for every project that DOES declare a reference.
            let original_clean_room = std::fs::read_to_string(project_dir.join("openro.project.json"))
                .ok()
                .and_then(|text| serde_json::from_str::<Value>(&text).ok())
                .and_then(|cfg| cfg.get("clean_room").and_then(Value::as_bool))
                .unwrap_or(false);
            if original_clean_room {
                checks.insert("original_clean_room_design".to_string(), json!(true));
                checks.insert("reference_conformance_not_applicable".to_string(), json!(true));
                return GateVerdict {
                    passed: true,
                    stage: stage.to_string(),
                    reasons: vec![format!(
                        "{stage}: no reference declared and clean_room=true; original design, no reference-derived snapshot required"
                    )],
                    checks: Value::Object(checks),
                };
            }
            return fail(
                stage,
                vec![format!(
                    "{stage} generation blocked: reference_not_declared: no reference game declared; a reference-derived snapshot cannot be proposed"
                )],
                Value::Object(checks),
            );
        }
    };
    checks.insert("reference_declared".to_string(), json!(true));
    checks.insert("universe".to_string(), declaration["universe"].clone());

    let snapshot_path = match safe_rel(project_dir, SNAPSHOT_REL) {
        Ok(p) => p,
        Err(e) => {
            return fail(stage, vec![format!("snapshot_path_invalid: {}", e.msg)], Value::Object(checks));
        }
    };
    let Some(snapshot_bytes) = fs::read(&snapshot_path).ok() else {
        checks.insert("snapshot_present".to_string(), json!(false));
        reasons.push(format!(
            "{stage} generation blocked: snapshot_missing: {SNAPSHOT_REL} (propose then approve a reference-derived snapshot)"
        ));
        return fail(stage, reasons, Value::Object(checks));
    };
    checks.insert("snapshot_present".to_string(), json!(true));
    let Ok(snapshot) = serde_json::from_slice::<Value>(&snapshot_bytes) else {
        reasons.push(format!("{stage} generation blocked: snapshot_invalid: {SNAPSHOT_REL} is not JSON"));
        return fail(stage, reasons, Value::Object(checks));
    };

    let status = snapshot.get("status").and_then(Value::as_str).unwrap_or("");
    checks.insert("snapshot_status".to_string(), json!(status));
    if status != STATUS_APPROVED {
        let reason = if status == STATUS_PROPOSED {
            format!(
                "{stage} generation blocked: snapshot_proposed_blocks_generation: {SNAPSHOT_REL} is proposed; an explicit owner approval is required"
            )
        } else {
            format!("{stage} generation blocked: snapshot_status_invalid: status='{status}'")
        };
        reasons.push(reason);
    } else if snapshot.get("approved_by").and_then(Value::as_str).unwrap_or("").is_empty()
        || snapshot.get("approved_at").is_none()
    {
        reasons.push(format!(
            "{stage} generation blocked: snapshot_approval_incomplete: approved snapshot lacks approved_by/approved_at"
        ));
    }

    let Some(canonical_bytes) = read_rel_bytes(project_dir, CANONICAL_DNA_REL) else {
        checks.insert("canonical_present".to_string(), json!(false));
        reasons.push(format!(
            "{stage} generation blocked: canonical_dna_missing: {CANONICAL_DNA_REL}"
        ));
        return fail(stage, reasons, Value::Object(checks));
    };
    checks.insert("canonical_present".to_string(), json!(true));
    let canonical_sha = sha256_hex(&canonical_bytes);
    let canonical: Value = match serde_json::from_slice(&canonical_bytes) {
        Ok(v) => v,
        Err(e) => {
            reasons.push(format!("{stage} generation blocked: canonical_dna_invalid: {e}"));
            return fail(stage, reasons, Value::Object(checks));
        }
    };

    let system = match extract_reference_design_system(project_dir) {
        Ok(s) => s,
        Err(e) => {
            reasons.push(format!("{stage} generation blocked: extraction_failed: {e}"));
            return fail(stage, reasons, Value::Object(checks));
        }
    };
    let pinned_canonical = jstr(&snapshot["system"]["canonical"]["sha256"]);
    checks.insert("canonical_sha256".to_string(), json!(canonical_sha));
    if !pinned_canonical.is_empty() && pinned_canonical != canonical_sha {
        reasons.push(format!(
            "{stage} generation blocked: canonical_hash_drift: snapshot pins {pinned_canonical}, current is {canonical_sha}"
        ));
    }
    let fresh_hash = extraction_hash(&system);
    let pinned_hash = jstr(&snapshot["extraction_sha256"]);
    checks.insert("extraction_sha256".to_string(), json!(fresh_hash));
    if !pinned_hash.is_empty() && pinned_hash != fresh_hash {
        reasons.push(format!(
            "{stage} generation blocked: snapshot_extraction_hash_drift: snapshot pins {pinned_hash}, extracted {fresh_hash}"
        ));
    }

    let missing_screenshots: Vec<String> = declaration["required_screenshots"]
        .as_array()
        .cloned()
        .unwrap_or_default()
        .iter()
        .filter_map(Value::as_str)
        .filter(|rel| {
            safe_rel(project_dir, rel)
                .ok()
                .and_then(|p| fs::metadata(p).ok())
                .is_none()
        })
        .map(str::to_string)
        .collect();
    if !missing_screenshots.is_empty() {
        checks.insert("missing_screenshots".to_string(), json!(missing_screenshots));
        reasons.push(format!(
            "{stage} generation blocked: required_screenshot_missing: {}",
            missing_screenshots.join(", ")
        ));
    }
    if system["conformance"]["all_passed"].as_bool() != Some(true) {
        reasons.push(format!(
            "{stage} generation blocked: reference_system_incomplete: {}",
            system["conformance"]["checks"].clone()
        ));
    }

    let observed = observed_values(project_dir);
    checks.insert("observed_token_sources".to_string(), json!(observed.len()));
    if observed.is_empty() {
        reasons.push(format!(
            "{stage} generation blocked: current_tokens_missing: no taste.dna.json or ops/ui/*.tokens.json to verify"
        ));
    }
    for path in protected_paths(&canonical) {
        let Some(expected) = get_path(&canonical, &path) else {
            reasons.push(format!(
                "{stage} generation blocked: canonical_protected_field_missing: {path}"
            ));
            continue;
        };
        for o in &observed {
            let keys = observed_keys(&path);
            if keys.iter().any(|k| k == &o.key) && !value_matches(expected, o) {
                reasons.push(format!(
                    "{stage} generation blocked: token_conflict:{path}: {}={}={} != reference {}",
                    o.source,
                    o.key,
                    o.value,
                    expected
                ));
            }
        }
    }

    GateVerdict {
        passed: reasons.is_empty(),
        stage: stage.to_string(),
        reasons,
        checks: Value::Object(checks),
    }
}

/// Create the proposed snapshot when a declared reference has none. The
/// proposal is never usable for generation until explicitly approved.
pub fn ensure_reference_snapshot(project_dir: &Path) -> Result<(Value, bool), String> {
    if detect_reference_declaration(project_dir).is_none() {
        return Err("cannot propose a design system: no reference game declared".to_string());
    }
    let path = safe_rel(project_dir, SNAPSHOT_REL).map_err(|e| e.msg)?;
    if path.is_file() {
        let bytes = fs::read(&path).map_err(|e| format!("read snapshot: {e}"))?;
        let v: Value = serde_json::from_slice(&bytes)
            .map_err(|e| format!("snapshot is invalid JSON: {e}"))?;
        return Ok((v, false));
    }
    let system = extract_reference_design_system(project_dir)?;
    let snapshot = json!({
        "schema": SNAPSHOT_SCHEMA,
        "status": STATUS_PROPOSED,
        "stage": "all",
        "snapshot_rel": SNAPSHOT_REL,
        "extraction_sha256": extraction_hash(&system),
        "proposed_by": "reference_design_system::ensure_reference_snapshot",
        "system": system,
    });
    write_json_atomic(&path, &snapshot).map_err(|e| e.msg)?;
    Ok((snapshot, true))
}

/// Explicit owner approval. Agents, auto and system actors are rejected so a
/// proposal can never approve itself.
pub fn approve_reference_snapshot(project_dir: &Path, actor: &str) -> Result<Value, String> {
    let actor = actor.trim();
    if actor.is_empty()
        || ["agent", "auto", "system"].contains(&actor.to_ascii_lowercase().as_str())
    {
        return Err("snapshot approval requires an explicit owner actor".to_string());
    }
    let path = safe_rel(project_dir, SNAPSHOT_REL).map_err(|e| e.msg)?;
    let bytes = fs::read(&path).map_err(|e| format!("read snapshot: {e}"))?;
    let mut snapshot: Value = serde_json::from_slice(&bytes)
        .map_err(|e| format!("snapshot is invalid JSON: {e}"))?;
    let fresh = extract_reference_design_system(project_dir)?;
    let pinned = jstr(&snapshot["extraction_sha256"]);
    if pinned != extraction_hash(&fresh) {
        return Err(format!(
            "snapshot is stale (pins {pinned}); re-propose before approval"
        ));
    }
    if let Some(obj) = snapshot.as_object_mut() {
        obj.insert("status".to_string(), json!(STATUS_APPROVED));
        obj.insert("approved_by".to_string(), json!(actor));
        obj.insert("approved_at".to_string(), json!(now_iso()));
        obj.insert("approved_extraction_sha256".to_string(), json!(pinned));
    }
    write_json_atomic(&path, &snapshot).map_err(|e| e.msg)?;
    Ok(snapshot)
}
