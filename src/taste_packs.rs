//! OpenRO v1.47 — offline, per-axis taste-pack registry.
//!
//! A taste pack is a versioned bundle (taste-packs/<id>/pack.json) whose measured
//! sections are split into seven axes. Five axes are independently selectable
//! (ui, ux, animation, model3d, map); references and conformance are
//! carried by the ui pack and are never mixed field-by-field.
//!
//! Everything here is pure and offline: packs are embedded at compile time, hashes
//! are verified from the embedded JSON, and resolution never touches the network,
//! the filesystem or any crate beyond serde_json/sha2 (both already in Cargo.toml).

use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fmt;

pub const DEFAULT_PACK_ID: &str = "studio-default";
pub const SELECTABLE_AXES: [&str; 5] = ["ui", "ux", "animation", "model3d", "map"];
pub const ALL_AXES: [&str; 7] = [
    "ui",
    "ux",
    "animation",
    "model3d",
    "map",
    "references",
    "conformance",
];
pub const RESOLVER_VERSION: &str = "openro-taste-packs/1.0.0";

const STUDIO_DEFAULT_PACK_JSON: &str = include_str!("../taste-packs/studio-default/pack.json");
const EMBEDDED_PACKS: [(&str, &str); 1] = [(DEFAULT_PACK_ID, STUDIO_DEFAULT_PACK_JSON)];

fn canonical_pack_id(id: &str) -> &str {
    if id.eq_ignore_ascii_case("arcade-punch") || id.eq_ignore_ascii_case("kalos-prime") {
        DEFAULT_PACK_ID
    } else {
        id
    }
}

/// Canonical SHA-256 of a pack: all fields except sha256, serialized as compact
/// JSON with sorted keys (serde_json Value uses a Map of sorted keys).
/// This is the only hash rule used by the registry and by the conformance gate.
pub fn canonical_sha256(value: &Value) -> String {
    let mut value = value.clone();
    if let Some(obj) = value.as_object_mut() {
        obj.remove("sha256");
    }
    let canonical = serde_json::to_string(&value).unwrap_or_default();
    let digest = Sha256::digest(canonical.as_bytes());
    let mut hex = String::with_capacity(64);
    for byte in digest {
        hex.push_str(&format!("{byte:02x}"));
    }
    hex
}

/// One embedded, offline pack. verify() is mandatory before any use in resolution.
#[derive(Clone, Debug)]
pub struct Pack {
    json: Value,
}

impl Pack {
    /// Construct a pack from a value, stamping the canonical hash. Used for
    /// in-memory test fixtures; built-in packs keep their declared hash instead.
    pub fn from_value(mut value: Value) -> Self {
        let hash = canonical_sha256(&value);
        if let Some(obj) = value.as_object_mut() {
            obj.insert("sha256".to_string(), json!(hash));
        }
        Self { json: value }
    }

    /// Parse a pack from its JSON text, preserving the declared hash so drift can
    /// be detected by verify().
    pub fn parse(text: &str) -> Result<Self, String> {
        let value: Value = serde_json::from_str(text)
            .map_err(|e| format!("taste pack is not valid JSON: {e}"))?;
        if !value.is_object() {
            return Err("taste pack must be a JSON object".to_string());
        }
        Ok(Self { json: value })
    }

    pub fn json(&self) -> &Value {
        &self.json
    }

    pub fn field_str(&self, key: &str) -> &str {
        self.json
            .get(key)
            .and_then(Value::as_str)
            .unwrap_or("")
    }

    pub fn id(&self) -> &str {
        self.field_str("id")
    }

    pub fn name(&self) -> &str {
        self.field_str("name")
    }

    pub fn version(&self) -> &str {
        self.field_str("version")
    }

    pub fn declared_sha256(&self) -> &str {
        self.field_str("sha256")
    }

    pub fn compute_sha256(&self) -> String {
        canonical_sha256(&self.json)
    }

    pub fn axis(&self, axis: &str) -> Option<&Value> {
        self.json.get("axes")?.get(axis)
    }

    /// Fail closed on any content change, including metadata and references.
    pub fn verify(&self) -> Result<(), String> {
        if self.id().is_empty() {
            return Err("taste pack has no id".to_string());
        }
        if !self.json.get("axes").is_some_and(Value::is_object) {
            return Err(format!("taste pack '{}' has no axes object", self.id()));
        }
        let declared = self.declared_sha256();
        let actual = self.compute_sha256();
        if declared.is_empty() {
            return Err(format!("taste pack '{}' has no sha256", self.id()));
        }
        if declared != actual {
            return Err(format!(
                "taste pack '{}' sha256 drift: declared {declared}, computed {actual}",
                self.id()
            ));
        }
        Ok(())
    }
}

pub fn builtin_pack_ids() -> &'static [&'static str] {
    &[DEFAULT_PACK_ID]
}

pub fn builtin_pack(id: &str) -> Option<Pack> {
    let target = canonical_pack_id(id);
    EMBEDDED_PACKS
        .iter()
        .find(|(embedded_id, _)| *embedded_id == target)
        .and_then(|(_, text)| Pack::parse(text).ok())
        .filter(|pack| pack.id() == target)
}

pub fn builtin_packs() -> Vec<Pack> {
    EMBEDDED_PACKS
        .iter()
        .filter_map(|(id, _)| builtin_pack(id))
        .collect()
}

/// GET /api/taste/packs response body. No I/O, no network.
pub fn list_packs_json() -> Value {
    let packs: Vec<Value> = builtin_packs()
        .iter()
        .map(|p| {
            json!({
                "id": p.id(),
                "name": p.name(),
                "version": p.version(),
                "sha256": p.compute_sha256(),
                "verified": p.verify().is_ok(),
                "axes": SELECTABLE_AXES,
            })
        })
        .collect();
    json!({
        "ok": true,
        "default_selection": default_selection().to_json(),
        "packs": packs,
    })
}

/// A project's per-axis selection. Missing axes fall back to the default pack.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Selection {
    pub ui: String,
    pub ux: String,
    pub animation: String,
    pub model3d: String,
    pub map: String,
}

fn set_axis(selection: &mut Selection, axis: &str, id: &str) {
    match axis {
        "ui" => selection.ui = id.to_string(),
        "ux" => selection.ux = id.to_string(),
        "animation" => selection.animation = id.to_string(),
        "model3d" => selection.model3d = id.to_string(),
        "map" => selection.map = id.to_string(),
        _ => {}
    }
}

impl Selection {
    pub fn get(&self, axis: &str) -> Option<&str> {
        match axis {
            "ui" => Some(&self.ui),
            "ux" => Some(&self.ux),
            "animation" => Some(&self.animation),
            "model3d" => Some(&self.model3d),
            "map" => Some(&self.map),
            _ => None,
        }
    }

    pub fn from_json(value: &Value) -> Result<Self, String> {
        let mut selection = default_selection();
        for axis in SELECTABLE_AXES {
            let Some(entry) = value.get(axis) else { continue };
            if entry.is_null() {
                continue;
            }
            let id = entry
                .as_str()
                .ok_or_else(|| format!("selection.{axis} must be a pack id string"))?;
            if !id.is_empty() {
                set_axis(&mut selection, axis, canonical_pack_id(id));
            }
        }
        Ok(selection)
    }

    pub fn to_json(&self) -> Value {
        json!({
            "ui": self.ui,
            "ux": self.ux,
            "animation": self.animation,
            "model3d": self.model3d,
            "map": self.map,
        })
    }
}

pub fn default_selection() -> Selection {
    Selection {
        ui: DEFAULT_PACK_ID.to_string(),
        ux: DEFAULT_PACK_ID.to_string(),
        animation: DEFAULT_PACK_ID.to_string(),
        model3d: DEFAULT_PACK_ID.to_string(),
        map: DEFAULT_PACK_ID.to_string(),
    }
}

/// A cross-axis palette disagreement.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Conflict {
    pub axis_a: String,
    pub axis_b: String,
    pub key: String,
    pub value_a: String,
    pub value_b: String,
}

#[derive(Clone, Debug)]
pub struct ResolveError {
    pub message: String,
    pub conflicts: Vec<Conflict>,
}

impl ResolveError {
    fn new(message: impl Into<String>) -> Self {
        Self { message: message.into(), conflicts: Vec::new() }
    }
}

impl fmt::Display for ResolveError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.message)?;
        for c in &self.conflicts {
            write!(
                f,
                "; palette '{}' disagrees: {}={} vs {}={}",
                c.key, c.axis_a, c.value_a, c.axis_b, c.value_b
            )?;
        }
        Ok(())
    }
}

impl std::error::Error for ResolveError {}

/// Resolved canonical design-system JSON plus the exact selection that produced it.
#[derive(Clone, Debug)]
pub struct Resolved {
    pub document: Value,
    pub selection: Selection,
    pub pack_sha256: BTreeMap<String, String>,
}

impl Resolved {
    pub fn document(&self) -> &Value {
        &self.document
    }

    pub fn into_json(self) -> Value {
        self.document
    }
}

fn record_palette(
    key: &str,
    value: &str,
    axis: &str,
    seen: &mut BTreeMap<String, (String, String)>,
    conflicts: &mut Vec<Conflict>,
) {
    if let Some((other_axis, other_value)) = seen.get(key) {
        if other_axis != axis && other_value != value {
            conflicts.push(Conflict {
                axis_a: other_axis.clone(),
                axis_b: axis.to_string(),
                key: key.to_string(),
                value_a: other_value.clone(),
                value_b: value.to_string(),
            });
        }
    } else {
        seen.insert(key.to_string(), (axis.to_string(), value.to_string()));
    }
}

/// Collect named palettes from palette, color and palette_family objects.
fn collect_palettes(
    value: &Value,
    axis: &str,
    seen: &mut BTreeMap<String, (String, String)>,
    conflicts: &mut Vec<Conflict>,
) {
    match value {
        Value::Object(obj) => {
            for (key, child) in obj {
                if (key == "palette" || key == "color" || key == "palette_family")
                    && child.is_object()
                {
                    for (palette_key, palette_value) in child.as_object().unwrap() {
                        if let Some(text) = palette_value.as_str() {
                            record_palette(palette_key, text, axis, seen, conflicts);
                        }
                    }
                }
                collect_palettes(child, axis, seen, conflicts);
            }
        }
        Value::Array(items) => {
            for item in items {
                collect_palettes(item, axis, seen, conflicts);
            }
        }
        _ => {}
    }
}

/// Resolve with the embedded built-in packs only.
pub fn resolve(selection: &Selection) -> Result<Resolved, ResolveError> {
    let packs = builtin_packs();
    resolve_with(selection, &packs)
}

/// Resolve using an explicit pack set. Every selected pack is hash-verified first;
/// a conflict or a hash drift aborts resolution with no partial document.
pub fn resolve_with(selection: &Selection, packs: &[Pack]) -> Result<Resolved, ResolveError> {
    let mut by_axis: BTreeMap<&str, &Pack> = BTreeMap::new();
    for axis in SELECTABLE_AXES {
        let id = selection.get(axis).unwrap_or_default();
        let pack = packs
            .iter()
            .find(|p| p.id() == id)
            .ok_or_else(|| ResolveError::new(format!("unknown taste pack '{id}' for axis '{axis}'")))?;
        pack.verify()
            .map_err(|e| ResolveError::new(format!("axis '{axis}': {e}")))?;
        by_axis.insert(axis, pack);
    }

    let mut seen: BTreeMap<String, (String, String)> = BTreeMap::new();
    let mut conflicts: Vec<Conflict> = Vec::new();
    for axis in SELECTABLE_AXES {
        if let Some(pack) = by_axis.get(axis) {
            if let Some(axis_json) = pack.axis(axis) {
                collect_palettes(axis_json, axis, &mut seen, &mut conflicts);
            }
        }
    }
    if !conflicts.is_empty() {
        let mut error = ResolveError::new(format!(
            "{} cross-axis palette conflict(s) detected",
            conflicts.len()
        ));
        error.conflicts = conflicts;
        return Err(error);
    }

    let mut document = Map::new();
    for axis in ALL_AXES {
        let owner = if SELECTABLE_AXES.contains(&axis) {
            by_axis.get(axis).copied()
        } else {
            by_axis.get("ui").copied()
        };
        let Some(pack) = owner else { continue };
        let Some(axis_obj) = pack.axis(axis).and_then(Value::as_object) else { continue };
        for (key, value) in axis_obj {
            if let Some(existing) = document.get(key) {
                if existing != value {
                    return Err(ResolveError::new(format!(
                        "axis '{axis}' would overwrite field '{key}' with a different value"
                    )));
                }
            } else {
                document.insert(key.clone(), value.clone());
            }
        }
    }

    let mut pack_ids = Map::new();
    let mut pack_hashes = BTreeMap::new();
    for axis in SELECTABLE_AXES {
        if let Some(pack) = by_axis.get(axis) {
            pack_ids.insert(axis.to_string(), json!(pack.id()));
            pack_hashes.insert(axis.to_string(), pack.compute_sha256());
        }
    }
    document.insert("selection".to_string(), selection.to_json());
    document.insert("packs".to_string(), Value::Object(pack_ids));
    document.insert("resolved_by".to_string(), json!(RESOLVER_VERSION));

    Ok(Resolved {
        document: Value::Object(document),
        selection: selection.clone(),
        pack_sha256: pack_hashes,
    })
}

fn resolve_project_id(path: &str) -> Option<&str> {
    let rest = path.strip_prefix("/api/projects/")?;
    let segs: Vec<&str> = rest.split('/').collect();
    if segs.len() == 4
        && !segs[0].is_empty()
        && segs[1] == "taste"
        && segs[2] == "packs"
        && segs[3] == "resolve"
    {
        Some(segs[0])
    } else {
        None
    }
}

/// Pure route matcher for the two v1.47 pack endpoints. Returns a ready status
/// line and JSON body; the server only has to call respond_json. Loopback is
/// supplied by the caller (host_allowed(&req.host, &[])).
pub fn route(method: &str, path: &str, body: &[u8], loopback: bool) -> Option<(String, Value)> {
    let known = path == "/api/taste/packs" || resolve_project_id(path).is_some();
    if !known {
        return None;
    }
    if !loopback {
        return Some((
            "403 Forbidden".to_string(),
            json!({"ok": false, "error": "taste pack routes are loopback only"}),
        ));
    }
    if path == "/api/taste/packs" {
        if method != "GET" {
            return Some((
                "405 Method Not Allowed".to_string(),
                json!({"ok": false, "error": "use GET for this endpoint"}),
            ));
        }
        return Some(("200 OK".to_string(), list_packs_json()));
    }
    let project = resolve_project_id(path).unwrap_or("");
    if method != "POST" {
        return Some((
            "405 Method Not Allowed".to_string(),
            json!({"ok": false, "error": "use POST for this endpoint"}),
        ));
    }
    let request: Value = if body.is_empty() {
        json!({})
    } else {
        match serde_json::from_slice(body) {
            Ok(value) => value,
            Err(e) => {
                return Some((
                    "400 Bad Request".to_string(),
                    json!({"ok": false, "error": format!("invalid JSON body: {e}")}),
                ));
            }
        }
    };
    let selection = match Selection::from_json(&request) {
        Ok(s) => s,
        Err(e) => {
            return Some((
                "400 Bad Request".to_string(),
                json!({"ok": false, "error": e}),
            ));
        }
    };
    match resolve(&selection) {
        Ok(resolved) => Some((
            "200 OK".to_string(),
            json!({"ok": true, "project": project, "resolved": resolved.document}),
        )),
        Err(e) => {
            let conflicts: Vec<Value> = e
                .conflicts
                .iter()
                .map(|c| {
                    json!({
                        "axis_a": c.axis_a,
                        "axis_b": c.axis_b,
                        "key": c.key,
                        "value_a": c.value_a,
                        "value_b": c.value_b,
                    })
                })
                .collect();
            Some((
                "422 Unprocessable Entity".to_string(),
                json!({"ok": false, "error": e.to_string(), "conflicts": conflicts}),
            ))
        }
    }
}
