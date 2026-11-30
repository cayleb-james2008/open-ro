//! Clean-room reference to modular component blueprint engine.
//!
//! Pure, deterministic and offline. Observations are decomposed into behavioral
//! families and original parameterized Luau component stubs. Target code and
//! assets are never read, copied or emitted.

use crate::opencloud::{safe_rel, sha256_hex};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

pub const BLUEPRINT_SCHEMA: &str = "openro-component-blueprint/v1";
pub const BLUEPRINT_REL: &str = "ops/reference/component-blueprint.json";

const METHOD: &str = "clean_room_observation";
const FORBIDDEN: [&str; 3] = ["rbxassetid://", ".rbxm", ".mesh"];
const MAX_TEXT: usize = 160;
const MAX_ITEMS: usize = 16;
const MAX_PARAMS: usize = 8;
const FAMILIES: [(&str, &str); 5] = [
    ("core_loops", "loop_controller"),
    ("state_machines", "state_machine"),
    ("ui_taxonomy", "ui_screen"),
    ("motion_vfx", "motion_vfx"),
    ("economy_curves", "economy_rule"),
];

fn forbidden_hit(raw: &str) -> Option<&'static str> {
    let lower = raw.to_ascii_lowercase();
    FORBIDDEN
        .iter()
        .copied()
        .find(|token| lower.contains(token))
}

fn push_unique(out: &mut Vec<String>, item: String) {
    if !out.contains(&item) {
        out.push(item);
    }
}

/// Collapse an observation to plain text. Path-like and ripped-asset tokens are
/// dropped here so generated blueprints can never carry them.
fn clean_text(raw: &str) -> Option<String> {
    if raw.is_empty()
        || raw.chars().any(char::is_control)
        || raw.contains('\\')
        || raw.starts_with('/')
        || raw.contains("://")
        || forbidden_hit(raw).is_some()
    {
        return None;
    }
    let mut out = String::new();
    let mut pending_space = false;
    for ch in raw.chars() {
        if ch.is_whitespace() {
            if !pending_space && !out.is_empty() {
                out.push(' ');
            }
            pending_space = true;
        } else {
            out.push(ch);
            pending_space = false;
        }
    }
    let out = out.trim().to_string();
    Some(if out.chars().count() > MAX_TEXT {
        out.chars().take(MAX_TEXT).collect()
    } else {
        out
    })
}

fn valid_place(s: &str) -> Option<String> {
    if (6..=15).contains(&s.len()) && s.bytes().all(|b| b.is_ascii_digit()) {
        Some(s.to_string())
    } else {
        None
    }
}

fn parse_place(raw: &str) -> Option<String> {
    let s = raw.trim();
    if s.is_empty() || s.len() > 512 {
        return None;
    }
    if let Some(id) = valid_place(s) {
        return Some(id);
    }
    let lower = s.to_ascii_lowercase();
    if let Some(start) = lower.find("games/") {
        let digits: String = s[start + 6..]
            .bytes()
            .take_while(u8::is_ascii_digit)
            .map(char::from)
            .collect();
        if let Some(id) = valid_place(&digits) {
            return Some(id);
        }
    }
    let mut runs: Vec<String> = Vec::new();
    let mut cur = String::new();
    for ch in s.chars() {
        if ch.is_ascii_digit() {
            cur.push(ch);
        } else if !cur.is_empty() {
            if let Some(id) = valid_place(&cur) {
                push_unique(&mut runs, id);
            }
            cur.clear();
        }
    }
    if !cur.is_empty() {
        if let Some(id) = valid_place(&cur) {
            push_unique(&mut runs, id);
        }
    }
    if runs.len() == 1 {
        Some(runs.remove(0))
    } else {
        None
    }
}

fn source_id(body: &Value) -> Result<String, String> {
    let mut ids: Vec<String> = Vec::new();
    for key in ["place_id", "placeId", "url", "source", "reference"] {
        match body.get(key) {
            Some(Value::String(s)) => {
                let id = parse_place(s).ok_or_else(|| format!("invalid source in '{key}'"))?;
                push_unique(&mut ids, id);
            }
            Some(Value::Number(n)) if n.is_u64() => {
                let id = n.to_string();
                valid_place(&id).ok_or_else(|| format!("invalid source in '{key}'"))?;
                push_unique(&mut ids, id);
            }
            Some(Value::Null) | None => {}
            Some(_) => return Err(format!("invalid source in '{key}'")),
        }
    }
    match ids.len() {
        0 => Err("send a place id or a game URL".into()),
        1 => Ok(ids.remove(0)),
        _ => Err("ambiguous source: more than one place id".into()),
    }
}

fn item_text(v: &Value) -> Option<String> {
    match v {
        Value::String(s) => clean_text(s),
        Value::Object(o) => ["name", "label", "title", "description", "note"]
            .iter()
            .find_map(|k| o.get(*k).and_then(Value::as_str))
            .and_then(clean_text),
        _ => None,
    }
}

fn items_for(mech: Option<&Value>, family: &str) -> Vec<String> {
    let mut out = Vec::new();
    match mech {
        Some(Value::Array(arr)) if family == "core_loops" => {
            for v in arr {
                if let Some(t) = item_text(v) {
                    push_unique(&mut out, t);
                }
            }
        }
        Some(Value::Object(map)) => match map.get(family) {
            Some(Value::Array(arr)) => {
                for v in arr {
                    if let Some(t) = item_text(v) {
                        push_unique(&mut out, t);
                    }
                }
            }
            Some(other) => {
                if let Some(t) = item_text(other) {
                    push_unique(&mut out, t);
                }
            }
            None => {}
        },
        _ => {}
    }
    out.sort();
    out.truncate(MAX_ITEMS);
    out
}

fn default_params(kind: &str) -> BTreeMap<String, Value> {
    let mut m = BTreeMap::new();
    m.insert("tick_hz".to_string(), json!(60));
    match kind {
        "state_machine" => {
            m.insert("cooldown_s".to_string(), json!(0.5));
        }
        "ui_screen" => {
            m.insert("min_hit_px".to_string(), json!(44));
        }
        "motion_vfx" => {
            m.insert("duration_s".to_string(), json!(0.2));
        }
        "economy_rule" => {
            m.insert("cap".to_string(), json!(10));
        }
        _ => {}
    }
    m
}

fn parse_parameters(item: &str, kind: &str) -> BTreeMap<String, Value> {
    let mut m = default_params(kind);
    for token in item.split(|c: char| c.is_whitespace() || c == ',') {
        let Some((raw_key, raw_val)) = token.split_once('=') else {
            continue;
        };
        let key: String = raw_key
            .chars()
            .filter(|c| c.is_ascii_alphanumeric() || *c == '_')
            .flat_map(char::to_lowercase)
            .take(24)
            .collect();
        if key.is_empty() {
            continue;
        }
        let value = if let Ok(n) = raw_val.parse::<f64>() {
            if n.is_finite() {
                json!((n * 1_000_000.0).round() / 1_000_000.0)
            } else {
                continue;
            }
        } else if raw_val.eq_ignore_ascii_case("true") || raw_val.eq_ignore_ascii_case("false") {
            json!(raw_val.eq_ignore_ascii_case("true"))
        } else if let Some(text) = clean_text(raw_val) {
            json!(text.chars().take(80).collect::<String>())
        } else {
            continue;
        };
        m.insert(key, value);
        if m.len() >= MAX_PARAMS {
            break;
        }
    }
    m
}

fn luau_value(v: &Value) -> String {
    match v {
        Value::Bool(b) => b.to_string(),
        Value::Number(n) => n.to_string(),
        Value::String(s) => format!(
            "\"{}\"",
            s.replace('\\', "\\\\")
                .replace('"', "\\\"")
                .replace('\n', " ")
        ),
        _ => "nil".to_string(),
    }
}

fn luau_spec(kind: &str, params: &BTreeMap<String, Value>) -> String {
    let mut table = String::new();
    for (k, v) in params {
        table.push_str(&format!("  {k} = {},\n", luau_value(v)));
    }
    format!(
        "-- Original OpenRO component ({kind}). Same feel, new IP and assets.\nreturn {{\n{table}  step = function(self, dt)\n    return self\n  end,\n}}\n"
    )
}

/// Deterministic, offline decomposition of a reference observation.
/// Fails closed when the source is missing, malformed or ambiguous.
pub fn generate_blueprint(body: &Value) -> Result<Value, String> {
    if !body.is_object() {
        return Err("blueprint input must be an object".into());
    }
    let source = source_id(body)?;
    let notes_raw = match body.get("notes").or_else(|| body.get("user_notes")) {
        Some(Value::String(s)) => s.as_str(),
        Some(Value::Null) | None => "",
        Some(_) => return Err("notes must be text".into()),
    };
    if forbidden_hit(notes_raw).is_some() {
        return Err("notes contain a disallowed asset path".into());
    }
    let notes = clean_text(notes_raw).unwrap_or_default();
    match body.get("thumbnails") {
        Some(Value::Array(_)) | Some(Value::Null) | None => {}
        Some(_) => return Err("thumbnails must be a list".into()),
    }
    let observed = body
        .get("mechanics")
        .or_else(|| body.get("observed_mechanics"));
    let mech = match observed {
        Some(Value::Object(_) | Value::Array(_)) => observed,
        Some(Value::Null) | None => None,
        Some(_) => return Err("mechanics must be an object or list".into()),
    };

    let mut blueprint = json!({
        "schema": BLUEPRINT_SCHEMA,
        "source": source,
        "provenance": {
            "method": METHOD,
            "ripped_assets": 0,
            "ripped_code": 0,
            "notes": notes,
        },
    });
    let mut components: Vec<Value> = Vec::new();
    for (family, kind) in FAMILIES {
        let entries = items_for(mech, family);
        blueprint[family] = json!(entries.clone());
        for item in entries {
            let params = parse_parameters(&item, kind);
            let id = format!(
                "{kind}-{}",
                &sha256_hex(format!("{kind}:{item}").as_bytes())[..10]
            );
            components.push(json!({
                "id": id,
                "kind": kind,
                "parameters": json!(params),
                "luau_spec": luau_spec(kind, &params),
                "new_ip": true,
            }));
        }
    }
    components.sort_by(|a, b| {
        a["id"]
            .as_str()
            .unwrap_or("")
            .cmp(b["id"].as_str().unwrap_or(""))
    });
    components.dedup_by(|a, b| a["id"] == b["id"]);
    blueprint["components"] = json!(components);
    let errs = validate_blueprint(&blueprint);
    if !errs.is_empty() {
        return Err(format!("blueprint self-check failed: {}", errs.join("; ")));
    }
    Ok(blueprint)
}

fn scan_strings(v: &Value, at: &str, errs: &mut Vec<String>) {
    match v {
        Value::String(s) => {
            if let Some(token) = forbidden_hit(s) {
                errs.push(format!("forbidden ripped path {token} at {at}"));
            }
        }
        Value::Array(arr) => {
            for (i, item) in arr.iter().enumerate() {
                scan_strings(item, &format!("{at}[{i}]"), errs);
            }
        }
        Value::Object(map) => {
            for (k, item) in map.iter() {
                if let Some(token) = forbidden_hit(k) {
                    errs.push(format!("forbidden ripped path {token} at {at}.{k}"));
                }
                scan_strings(item, &format!("{at}.{k}"), errs);
            }
        }
        _ => {}
    }
}

/// Deterministic schema and provenance validation. Empty result means valid.
pub fn validate_blueprint(v: &Value) -> Vec<String> {
    let mut errs = Vec::new();
    if !v.is_object() {
        return vec!["blueprint must be an object".to_string()];
    }
    if v.get("schema").and_then(Value::as_str) != Some(BLUEPRINT_SCHEMA) {
        errs.push("schema must be openro-component-blueprint/v1".to_string());
    }
    match v.get("source").and_then(Value::as_str) {
        Some(s) if valid_place(s).is_some() => {}
        _ => errs.push("source must be a place id".to_string()),
    }
    match v.get("provenance") {
        Some(p @ Value::Object(_)) => {
            if p.get("method").and_then(Value::as_str) != Some(METHOD) {
                errs.push("provenance.method must be clean_room_observation".to_string());
            }
            for key in ["ripped_assets", "ripped_code"] {
                if p.get(key).and_then(Value::as_u64) != Some(0) {
                    errs.push(format!("provenance.{key} must be 0"));
                }
            }
            if p.get("notes").and_then(Value::as_str).is_none() {
                errs.push("provenance.notes must be text".to_string());
            }
        }
        _ => errs.push("provenance must be an object".to_string()),
    }
    for (family, _) in FAMILIES {
        match v.get(family) {
            Some(Value::Array(arr)) => {
                if arr.len() > MAX_ITEMS {
                    errs.push(format!("{family} has too many entries"));
                }
                for (i, item) in arr.iter().enumerate() {
                    if item.as_str().map_or(true, str::is_empty) {
                        errs.push(format!("{family}[{i}] must be non-empty text"));
                    }
                }
            }
            _ => errs.push(format!("{family} must be an array")),
        }
    }
    match v.get("components") {
        Some(Value::Array(arr)) => {
            let mut seen: BTreeMap<&str, ()> = BTreeMap::new();
            for (i, c) in arr.iter().enumerate() {
                if !c.is_object() {
                    errs.push(format!("components[{i}] must be an object"));
                    continue;
                }
                match c.get("id").and_then(Value::as_str) {
                    Some(id) if !id.is_empty() => {
                        if seen.insert(id, ()).is_some() {
                            errs.push(format!("duplicate component id: {id}"));
                        }
                    }
                    _ => errs.push(format!("components[{i}].id must be non-empty text")),
                }
                if c.get("kind")
                    .and_then(Value::as_str)
                    .map_or(true, str::is_empty)
                {
                    errs.push(format!("components[{i}].kind must be non-empty text"));
                }
                if !c.get("parameters").is_some_and(Value::is_object) {
                    errs.push(format!("components[{i}].parameters must be an object"));
                }
                if c.get("luau_spec")
                    .and_then(Value::as_str)
                    .map_or(true, str::is_empty)
                {
                    errs.push(format!("components[{i}].luau_spec must be non-empty text"));
                }
                if c.get("new_ip") != Some(&json!(true)) {
                    errs.push(format!("components[{i}].new_ip must be true"));
                }
            }
        }
        _ => errs.push("components must be an array".to_string()),
    }
    scan_strings(v, "$", &mut errs);
    errs.sort();
    errs.dedup();
    errs
}

/// Atomic pretty-JSON write confined to the project reference folder.
pub fn write_blueprint(project_dir: &Path, v: &Value) -> Result<PathBuf, String> {
    let errs = validate_blueprint(v);
    if !errs.is_empty() {
        return Err(format!("invalid blueprint: {}", errs.join("; ")));
    }
    let path = safe_rel(project_dir, BLUEPRINT_REL).map_err(|e| e.msg)?;
    let root =
        fs::canonicalize(project_dir).map_err(|e| format!("project root unavailable: {e}"))?;
    let parent = path
        .parent()
        .ok_or_else(|| "blueprint has no parent directory".to_string())?;
    fs::create_dir_all(parent).map_err(|e| format!("create {}: {e}", parent.display()))?;
    let canon_parent =
        fs::canonicalize(parent).map_err(|e| format!("blueprint parent unavailable: {e}"))?;
    if !canon_parent.starts_with(&root) {
        return Err("blueprint path leaves the project folder".into());
    }
    let text = serde_json::to_string_pretty(v).map_err(|e| format!("encode json: {e}"))?;
    let tmp = path.with_extension("json.tmp-openro");
    if let Err(e) = fs::write(&tmp, format!("{text}\n")).and_then(|_| fs::rename(&tmp, &path)) {
        let _ = fs::remove_file(&tmp);
        return Err(format!("write {}: {e}", path.display()));
    }
    Ok(path)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn body() -> Value {
        json!({
            "place_id": "12345678",
            "notes": "Observed a short round-based arena.",
            "mechanics": {
                "core_loops": ["enter arena -> clear three waves -> results"],
                "ui_taxonomy": ["compact health bar"],
            },
        })
    }

    #[test]
    fn generation_is_deterministic_and_valid() {
        let a = generate_blueprint(&body()).expect("generate a");
        let b = generate_blueprint(&body()).expect("generate b");
        assert_eq!(a, b);
        assert!(validate_blueprint(&a).is_empty());
        assert_eq!(a["source"], json!("12345678"));
        assert_eq!(a["provenance"]["method"], json!(METHOD));
        assert_eq!(a["components"].as_array().map_or(0, Vec::len), 2);
    }

    #[test]
    fn forbidden_paths_are_detected_recursively() {
        let mut v = generate_blueprint(&body()).expect("generate");
        v["components"][0]["parameters"]["asset"] = json!("rbxassetid://42");
        let errs = validate_blueprint(&v);
        assert!(errs.iter().any(|e| e.contains("rbxassetid://")), "{errs:?}");
    }

    #[test]
    fn source_fails_closed() {
        assert!(generate_blueprint(&json!({})).is_err());
        assert!(generate_blueprint(&json!({
            "place_id": "12345678",
            "url": "https://roblox.com/games/87654321",
        }))
        .is_err());
    }
}
