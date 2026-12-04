//! Open-Ro v1.54 Spatial World, Rig, Prompt & Silent-Swallow Auditor (`F1`).
//!
//! Deterministic static + live-Workspace-snapshot audit catching:
//! - `SPATIAL_OVERHANG`: props/landmarks overhanging off floor/deck surfaces into void
//! - `SPATIAL_FLOATING`: grounded props/NPCs floating above supporting floors
//! - `SPATIAL_OVERLAP`: distinct solid landmarks/models deeply interpenetrating
//! - `RIG_FAKE_PART_STACK`: hand-stacked limb `Part` humanoids instead of R15 `HumanoidDescription`
//! - `PROMPT_UNWIRED`: `ProximityPrompt` with zero `.Triggered` or `ProximityPromptService.PromptTriggered` handlers
//! - `SILENT_REQUIRE_SWALLOW`: `pcall(require, ...)` or `tryStartOptional` swallowing module failures without `warn`/`error`
//! - `CLIENT_PROCESS_RECEIPT`: `MarketplaceService.ProcessReceipt` assigned in a client-scoped script

pub use crate::luau_check::Severity;
use crate::projects;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::path::Path;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SpatialFinding {
    pub path: String,
    pub line: usize,
    pub severity: Severity,
    pub code: &'static str,
    pub message: String,
}

impl SpatialFinding {
    pub fn to_json(&self) -> Value {
        json!({
            "path": self.path,
            "line": self.line,
            "severity": self.severity.as_str(),
            "code": self.code,
            "message": self.message,
        })
    }
}

#[derive(Clone, Debug)]
pub struct SpatialAuditReport {
    pub passed: bool,
    pub error_count: usize,
    pub warning_count: usize,
    pub findings: Vec<SpatialFinding>,
    pub metrics: Value,
}

impl SpatialAuditReport {
    pub fn from_findings(findings: Vec<SpatialFinding>, metrics: Value) -> Self {
        let error_count = findings
            .iter()
            .filter(|f| f.severity == Severity::Error)
            .count();
        let warning_count = findings
            .iter()
            .filter(|f| f.severity == Severity::Warning)
            .count();
        Self {
            passed: error_count == 0,
            error_count,
            warning_count,
            findings,
            metrics,
        }
    }

    pub fn has_code(&self, code: &str) -> bool {
        self.findings.iter().any(|f| f.code == code)
    }

    pub fn to_json(&self) -> Value {
        json!({
            "passed": self.passed,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "findings": self.findings.iter().map(SpatialFinding::to_json).collect::<Vec<_>>(),
            "metrics": self.metrics,
        })
    }
}

// ---------------------------------------------------------------------------
// Line-preserving Luau comment stripper & parsing helpers
// ---------------------------------------------------------------------------

fn long_bracket_level(bytes: &[u8], start: usize) -> Option<(usize, usize)> {
    if start >= bytes.len() || bytes[start] != b'[' {
        return None;
    }
    let mut i = start + 1;
    while i < bytes.len() && bytes[i] == b'=' {
        i += 1;
    }
    if i < bytes.len() && bytes[i] == b'[' {
        Some((i - start - 1, i + 1))
    } else {
        None
    }
}

fn find_long_bracket_close(bytes: &[u8], start: usize, eqs: usize) -> usize {
    let mut i = start;
    while i < bytes.len() {
        if bytes[i] == b']' {
            let mut j = i + 1;
            let mut count = 0;
            while j < bytes.len() && bytes[j] == b'=' && count < eqs {
                j += 1;
                count += 1;
            }
            if count == eqs && j < bytes.len() && bytes[j] == b']' {
                return j + 1;
            }
        }
        i += 1;
    }
    bytes.len()
}

/// Strip `--` line comments and `--[=[ ... ]=]` block comments while preserving
/// exact line numbers and quoted string literals.
fn strip_luau_comments(src: &str) -> String {
    let bytes = src.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        let b = bytes[i];
        // Quoted strings
        if b == b'"' || b == b'\'' {
            let quote = b;
            out.push(b);
            i += 1;
            while i < bytes.len() {
                let c = bytes[i];
                out.push(c);
                i += 1;
                if c == b'\\' && i < bytes.len() {
                    out.push(bytes[i]);
                    i += 1;
                } else if c == quote || c == b'\n' {
                    break;
                }
            }
            continue;
        }
        // Long string literal [[ ... ]]
        if b == b'[' {
            if let Some((eqs, after)) = long_bracket_level(bytes, i) {
                let close = find_long_bracket_close(bytes, after, eqs);
                out.extend_from_slice(&bytes[i..close]);
                i = close;
                continue;
            }
        }
        // Comments
        if b == b'-' && i + 1 < bytes.len() && bytes[i + 1] == b'-' {
            if let Some((eqs, after)) = long_bracket_level(bytes, i + 2) {
                let close = find_long_bracket_close(bytes, after, eqs);
                for &c in &bytes[i..close] {
                    out.push(if c == b'\n' { b'\n' } else { b' ' });
                }
                i = close;
                continue;
            }
            while i < bytes.len() && bytes[i] != b'\n' {
                out.push(b' ');
                i += 1;
            }
            continue;
        }
        out.push(b);
        i += 1;
    }
    String::from_utf8(out).unwrap_or_else(|_| src.to_string())
}

fn is_ident_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}

fn contains_word(haystack: &str, word: &str) -> bool {
    let hb = haystack.as_bytes();
    let wb = word.as_bytes();
    if wb.is_empty() || hb.len() < wb.len() {
        return false;
    }
    let mut start = 0;
    while let Some(pos) = haystack[start..].find(word) {
        let abs = start + pos;
        let left_ok = abs == 0 || !is_ident_byte(hb[abs - 1]);
        let right_idx = abs + wb.len();
        let right_ok = right_idx >= hb.len() || !is_ident_byte(hb[right_idx]);
        if left_ok && right_ok {
            return true;
        }
        start = abs + 1;
    }
    false
}

fn is_client_script_path(path: &str) -> bool {
    let norm = path.replace('\\', "/");
    let low = norm.to_ascii_lowercase();
    norm.starts_with("StarterPlayer.")
        || norm.starts_with("StarterPlayer/")
        || norm.starts_with("StarterGui.")
        || norm.starts_with("StarterGui/")
        || norm.starts_with("StarterPack.")
        || norm.starts_with("StarterPack/")
        || norm.starts_with("ReplicatedFirst.")
        || norm.starts_with("ReplicatedFirst/")
        || low.contains("/client/")
        || low.contains(".client.")
        || low.ends_with(".client.luau")
        || low.ends_with(".client.lua")
        || low.ends_with(".client")
        || low.starts_with("client/")
        || low.starts_with("src/client/")
}

fn extract_quoted_strings(line: &str) -> Vec<String> {
    let bytes = line.as_bytes();
    let mut out = Vec::new();
    let mut i = 0;
    while i < bytes.len() {
        let b = bytes[i];
        if b == b'"' || b == b'\'' {
            let q = b;
            i += 1;
            let mut s = String::new();
            while i < bytes.len() {
                let c = bytes[i];
                i += 1;
                if c == b'\\' && i < bytes.len() {
                    s.push(bytes[i] as char);
                    i += 1;
                } else if c == q {
                    out.push(s);
                    break;
                } else {
                    s.push(c as char);
                }
            }
        } else {
            i += 1;
        }
    }
    out
}

fn parse_number_prefix(s: &str) -> Option<(f64, usize)> {
    let trimmed = s.trim_start();
    let lead = s.len() - trimmed.len();
    let bytes = trimmed.as_bytes();
    if bytes.is_empty() {
        return None;
    }
    let mut i = 0;
    if bytes[i] == b'-' || bytes[i] == b'+' {
        i += 1;
    }
    let start_digits = i;
    let mut saw_digit = false;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        saw_digit = true;
        i += 1;
    }
    if i < bytes.len() && bytes[i] == b'.' {
        i += 1;
        while i < bytes.len() && bytes[i].is_ascii_digit() {
            saw_digit = true;
            i += 1;
        }
    }
    if !saw_digit || i == start_digits {
        return None;
    }
    if i < bytes.len() && (bytes[i] == b'e' || bytes[i] == b'E') {
        let save = i;
        i += 1;
        if i < bytes.len() && (bytes[i] == b'+' || bytes[i] == b'-') {
            i += 1;
        }
        let exp_start = i;
        while i < bytes.len() && bytes[i].is_ascii_digit() {
            i += 1;
        }
        if i == exp_start {
            i = save;
        }
    }
    let val: f64 = trimmed[..i].parse().ok()?;
    if !val.is_finite() {
        return None;
    }
    Some((val, lead + i))
}

/// Extract all literal `Vector3.new(x, y, z)` triples from a text slice along
/// with byte offsets.
fn parse_vector3_literals(text: &str) -> Vec<(usize, [f64; 3])> {
    let mut out = Vec::new();
    let needle = "Vector3.new(";
    let mut search_from = 0;
    while let Some(pos) = text[search_from..].find(needle) {
        let abs = search_from + pos;
        let args_start = abs + needle.len();
        search_from = args_start;
        let rest = &text[args_start..];
        let Some((x, n1)) = parse_number_prefix(rest) else {
            continue;
        };
        let rest = rest[n1..].trim_start();
        let Some(rest) = rest.strip_prefix(',') else {
            continue;
        };
        let Some((y, n2)) = parse_number_prefix(rest) else {
            continue;
        };
        let rest = rest[n2..].trim_start();
        let Some(rest) = rest.strip_prefix(',') else {
            continue;
        };
        let Some((z, n3)) = parse_number_prefix(rest) else {
            continue;
        };
        let rest = rest[n3..].trim_start();
        if rest.starts_with(')') {
            out.push((abs, [x, y, z]));
        }
    }
    out
}

/// Extract a literal `CFrame.new(x, y, z)` or `CFrame.new(Vector3.new(x, y, z))`.
fn parse_cframe_pos(text: &str) -> Option<[f64; 3]> {
    let needle = "CFrame.new(";
    let pos = text.find(needle)?;
    let rest = text[pos + needle.len()..].trim_start();
    if rest.starts_with("Vector3.new(") {
        return parse_vector3_literals(rest).into_iter().next().map(|(_, v)| v);
    }
    let (x, n1) = parse_number_prefix(rest)?;
    let rest = rest[n1..].trim_start().strip_prefix(',')?;
    let (y, n2) = parse_number_prefix(rest)?;
    let rest = rest[n2..].trim_start().strip_prefix(',')?;
    let (z, n3) = parse_number_prefix(rest)?;
    let rest = rest[n3..].trim_start();
    if rest.starts_with(')') || rest.starts_with(',') {
        Some([x, y, z])
    } else {
        None
    }
}

fn line_number_at_offset(src: &str, offset: usize) -> usize {
    let clamped = offset.min(src.len());
    src[..clamped].bytes().filter(|&b| b == b'\n').count() + 1
}

/// Find the balanced call slice `fn_name(...)` starting at `open_paren_idx`.
fn extract_balanced_parens(src: &str, open_paren_idx: usize) -> Option<&str> {
    let bytes = src.as_bytes();
    if open_paren_idx >= bytes.len() || bytes[open_paren_idx] != b'(' {
        return None;
    }
    let mut depth = 0i32;
    let mut i = open_paren_idx;
    while i < bytes.len() {
        let b = bytes[i];
        if b == b'"' || b == b'\'' {
            let q = b;
            i += 1;
            while i < bytes.len() {
                let c = bytes[i];
                i += 1;
                if c == b'\\' && i < bytes.len() {
                    i += 1;
                } else if c == q {
                    break;
                }
            }
            continue;
        }
        if b == b'(' {
            depth += 1;
        } else if b == b')' {
            depth -= 1;
            if depth == 0 {
                return Some(&src[open_paren_idx + 1..i]);
            }
        }
        i += 1;
    }
    None
}

/// Split top-level comma-separated arguments (respecting nested parens, braces, and strings).
fn split_top_level_args(args: &str) -> Vec<&str> {
    let bytes = args.as_bytes();
    let mut out = Vec::new();
    let mut depth_paren = 0i32;
    let mut depth_brace = 0i32;
    let mut depth_bracket = 0i32;
    let mut start = 0usize;
    let mut i = 0usize;
    while i < bytes.len() {
        let b = bytes[i];
        if b == b'"' || b == b'\'' {
            let q = b;
            i += 1;
            while i < bytes.len() {
                let c = bytes[i];
                i += 1;
                if c == b'\\' && i < bytes.len() {
                    i += 1;
                } else if c == q {
                    break;
                }
            }
            continue;
        }
        match b {
            b'(' => depth_paren += 1,
            b')' => depth_paren -= 1,
            b'{' => depth_brace += 1,
            b'}' => depth_brace -= 1,
            b'[' => depth_bracket += 1,
            b']' => depth_bracket -= 1,
            b',' if depth_paren == 0 && depth_brace == 0 && depth_bracket == 0 => {
                out.push(args[start..i].trim());
                start = i + 1;
            }
            _ => {}
        }
        i += 1;
    }
    if start <= args.len() {
        let tail = args[start..].trim();
        if !tail.is_empty() {
            out.push(tail);
        }
    }
    out
}

fn unquote_literal(arg: &str) -> Option<String> {
    let t = arg.trim();
    if t.len() >= 2
        && ((t.starts_with('"') && t.ends_with('"')) || (t.starts_with('\'') && t.ends_with('\'')))
    {
        Some(t[1..t.len() - 1].to_string())
    } else {
        None
    }
}

// ---------------------------------------------------------------------------
// Geometry & Support Surface Math
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
struct SupportSurface {
    name: String,
    min_x: f64,
    max_x: f64,
    max_y: f64,
    min_z: f64,
    max_z: f64,
    /// If Some((cx, cz, radius)), this support is a circular disc in XZ.
    circle: Option<(f64, f64, f64)>,
}

impl SupportSurface {
    /// Shortest 2D horizontal distance from `(px, pz)` to the interior of this
    /// support footprint (0.0 if inside).
    fn overhang_dist_2d(&self, px: f64, pz: f64) -> f64 {
        if let Some((cx, cz, r)) = self.circle {
            let d = (px - cx).hypot(pz - cz);
            (d - r).max(0.0)
        } else {
            let dx = if px < self.min_x {
                self.min_x - px
            } else if px > self.max_x {
                px - self.max_x
            } else {
                0.0
            };
            let dz = if pz < self.min_z {
                self.min_z - pz
            } else if pz > self.max_z {
                pz - self.max_z
            } else {
                0.0
            };
            dx.hypot(dz)
        }
    }

    fn contains_2d(&self, px: f64, pz: f64, tol: f64) -> bool {
        self.overhang_dist_2d(px, pz) <= tol
    }
}

#[derive(Clone, Debug)]
struct StaticPropPlacement {
    path: String,
    line: usize,
    name: String,
    model_group: String,
    cx: f64,
    min_y: f64,
    max_y: f64,
    cz: f64,
    hx: f64,
    hz: f64,
    can_collide: bool,
    is_cylinder: bool,
    is_npc: bool,
    allow_floating: bool,
    allow_overhang: bool,
}

fn is_distant_or_vista_name(name: &str) -> bool {
    let low = name.to_ascii_lowercase();
    low.contains("vista")
        || low.contains("sky")
        || low.contains("cloud")
        || low.contains("horizon")
        || low.contains("background")
        || low.contains("citadel")
        || low.contains("backdrop")
        || low.contains("aurora")
}

fn is_connector_or_floor_name(name: &str) -> bool {
    let low = name.to_ascii_lowercase();
    low.contains("stair")
        || low.contains("step")
        || low.contains("bridge")
        || low.contains("ramp")
        || low.contains("walkway")
        || low.contains("deck")
        || low.contains("floor")
        || low.contains("baseplate")
        || low.contains("ground")
        || low.contains("courtyard")
        || low.contains("plaza")
        || low.contains("overlook")
        || low.contains("garden")
        || low.contains("platform")
        || low.contains("terrace")
        || low.contains("underbelly")
        || low.contains("coping")
        || low.contains("curb")
        || low.contains("road")
        || low.contains("lane")
        || low.contains("path")
        || low.contains("terrain")
        || low.contains("spawn")
}

fn is_vfx_or_helper_name(name: &str) -> bool {
    let low = name.to_ascii_lowercase();
    low.starts_with("anchor_")
        || low.contains("billboard")
        || low.contains("vfx")
        || low.contains("particle")
        || low.contains("beam")
        || low.contains("trail")
        || low.contains("aura")
        || low.contains("camera")
        || low.contains("trigger")
        || low.contains("hitbox")
        || low.contains("zoneheader")
        || low.contains("waypoint")
        || low.contains("rangeindicator")
        || low.contains("rangering")
        || low.contains("guidebeam")
        || low.contains("portalvfx")
        || low.contains("waterfall")
        || low.contains("crystalpool")
        || low.contains("shrinepad")
        || low.contains("bountyshrine")
}

fn is_ceiling_or_elevated_decorative_name(name: &str) -> bool {
    let low = name.to_ascii_lowercase();
    low.contains("ceiling")
        || low.contains("chandelier")
        || low.contains("roof")
        || low.contains("banner")
        || low.contains("header")
}

fn parse_vec3_json(val: Option<&Value>) -> Option<[f64; 3]> {
    let v = val?;
    if let Some(arr) = v.as_array() {
        if arr.len() >= 3 {
            let x = arr[0].as_f64()?;
            let y = arr[1].as_f64()?;
            let z = arr[2].as_f64()?;
            if x.is_finite() && y.is_finite() && z.is_finite() {
                return Some([x, y, z]);
            }
        }
    }
    if let Some(obj) = v.as_object() {
        let x = obj.get("X").or_else(|| obj.get("x")).and_then(Value::as_f64)?;
        let y = obj.get("Y").or_else(|| obj.get("y")).and_then(Value::as_f64)?;
        let z = obj.get("Z").or_else(|| obj.get("z")).and_then(Value::as_f64)?;
        if x.is_finite() && y.is_finite() && z.is_finite() {
            return Some([x, y, z]);
        }
        if let Some(v3) = obj.get("Vector3") {
            return parse_vec3_json(Some(v3));
        }
        if let Some(cf) = obj.get("CFrame").and_then(|c| c.get("position")) {
            return parse_vec3_json(Some(cf));
        }
    }
    None
}

// ---------------------------------------------------------------------------
// Static Script Detectors
// ---------------------------------------------------------------------------

const ANATOMICAL_LIMB_NAMES: &[&str] = &[
    "UpperTorso",
    "LowerTorso",
    "LeftUpperArm",
    "RightUpperArm",
    "LeftLowerArm",
    "RightLowerArm",
    "LeftHand",
    "RightHand",
    "LeftUpperLeg",
    "RightUpperLeg",
    "LeftLowerLeg",
    "RightLowerLeg",
    "LeftFoot",
    "RightFoot",
    "Torso",
    "Left Arm",
    "Right Arm",
    "Left Leg",
    "Right Leg",
];

const CRITICAL_UI_CONTROLLERS: &[&str] = &[
    "HudController",
    "ShopController",
    "SummonStoreController",
    "UiController",
    "ModalManager",
    "StoreController",
    "UnitsController",
    "TraitController",
    "InventoryController",
];

fn detect_fake_part_stack_rigs(
    path: &str,
    stripped: &str,
    findings: &mut Vec<SpatialFinding>,
) -> usize {
    // Authentic Roblox R15/R6 avatar construction passes cleanly.
    if stripped.contains("CreateHumanoidModelFromDescription")
        || stripped.contains("Instance.new(\"HumanoidDescription\")")
        || stripped.contains("Instance.new('HumanoidDescription')")
    {
        return 0;
    }

    let constructs_raw_parts = stripped.contains("Instance.new(\"Part\")")
        || stripped.contains("Instance.new('Part')")
        || contains_word(stripped, "makeRigPart")
        || contains_word(stripped, "makeLimb")
        || contains_word(stripped, "makePart");
    if !constructs_raw_parts {
        return 0;
    }

    let mut found_limbs: HashSet<&'static str> = HashSet::new();
    let mut first_line: usize = 0;

    for (idx, line) in stripped.lines().enumerate() {
        let strings = extract_quoted_strings(line);
        for s in strings {
            if let Some(&limb) = ANATOMICAL_LIMB_NAMES.iter().find(|&&l| l == s) {
                if found_limbs.insert(limb) && first_line == 0 {
                    first_line = idx + 1;
                }
            }
        }
    }

    if found_limbs.len() >= 4 {
        let mut sorted: Vec<&str> = found_limbs.into_iter().collect();
        sorted.sort_unstable();
        findings.push(SpatialFinding {
            path: path.to_string(),
            line: first_line.max(1),
            severity: Severity::Error,
            code: "RIG_FAKE_PART_STACK",
            message: format!(
                "{path}:{}: fake Part-stack humanoid rig constructs {} anatomical limb Parts ({}) instead of Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)",
                first_line.max(1),
                sorted.len(),
                sorted.iter().take(6).copied().collect::<Vec<_>>().join(", ")
            ),
        });
        1
    } else {
        0
    }
}

fn detect_silent_require_swallows(
    path: &str,
    stripped: &str,
    findings: &mut Vec<SpatialFinding>,
) -> usize {
    let lines: Vec<&str> = stripped.lines().collect();
    let mut flagged_lines: HashSet<usize> = HashSet::new();
    let mut count = 0usize;

    for (idx, line) in lines.iter().enumerate() {
        let line_no = idx + 1;
        let has_pcall_require = line.contains("pcall(require")
            || line.contains("xpcall(require")
            || ((line.contains("pcall(function") || line.contains("xpcall(function"))
                && (idx..lines.len().min(idx + 4)).any(|k| lines[k].contains("require(")));

        if has_pcall_require {
            // Exempt built-in generated `loadAssetIds` / `ASSET_ID_PATHS` probe used by legacy
            // `game_gui.rn` / `gui_designer.rs` when strictly probing optional `AssetIds`.
            let context_before: String = lines[idx.saturating_sub(12)..=idx].join("\n");
            let is_legacy_asset_ids_probe = (context_before.contains("ASSET_ID_PATHS")
                || context_before.contains("function loadAssetIds")
                || context_before.contains("function loadOptionalShared"))
                && !context_before.contains("tryStartOptional")
                && !CRITICAL_UI_CONTROLLERS
                    .iter()
                    .any(|c| stripped.contains(c) && context_before.contains(c));
            if is_legacy_asset_ids_probe {
                continue;
            }

            // Look ahead up to 14 lines (stopping if another top-level function begins) for warn/error.
            let mut has_error_report = false;
            let end_idx = lines.len().min(idx + 14);
            for k in idx..end_idx {
                if k > idx + 1 {
                    let t = lines[k].trim_start();
                    if t.starts_with("local function ") || t.starts_with("function ") {
                        break;
                    }
                }
                let l = lines[k];
                if contains_word(l, "warn")
                    || contains_word(l, "error")
                    || contains_word(l, "assert")
                    || contains_word(l, "pushError")
                {
                    // Make sure warn/error isn't only inside a *separate* mod.Start pcall block
                    // after an earlier silent `if not ok ... then return nil end`!
                    // Specifically: if a silent `return nil` or `return` already occurred right after
                    // `if not ok`, stop checking!
                    has_error_report = true;
                    break;
                }
                if k > idx {
                    let t = lines[k].trim();
                    if (t == "return nil" || t == "return" || t.starts_with("return nil "))
                        && lines[idx..k]
                            .iter()
                            .any(|prev| prev.contains("if not ") || prev.contains("if ok "))
                    {
                        break;
                    }
                }
            }

            if !has_error_report && flagged_lines.insert(line_no) {
                findings.push(SpatialFinding {
                    path: path.to_string(),
                    line: line_no,
                    severity: Severity::Error,
                    code: "SILENT_REQUIRE_SWALLOW",
                    message: format!(
                        "{path}:{line_no}: silent pcall(require) swallows module load failures without warn()/error(); use WaitForChild + explicit require or log failures loudly"
                    ),
                });
                count += 1;
            }
        }

        // Also catch `tryStartOptional` / `FindFirstChild` swallowing critical UI controllers
        if line.contains("tryStartOptional(") {
            let strings = extract_quoted_strings(line);
            if let Some(ctrl) = strings
                .iter()
                .find(|s| CRITICAL_UI_CONTROLLERS.contains(&s.as_str()))
            {
                if flagged_lines.insert(line_no) {
                    findings.push(SpatialFinding {
                        path: path.to_string(),
                        line: line_no,
                        severity: Severity::Error,
                        code: "SILENT_REQUIRE_SWALLOW",
                        message: format!(
                            "{path}:{line_no}: critical UI controller '{ctrl}' loaded via tryStartOptional/FindFirstChild instead of WaitForChild + loud error reporting"
                        ),
                    });
                    count += 1;
                }
            }
        }
    }

    count
}

fn detect_client_process_receipt(
    path: &str,
    stripped: &str,
    findings: &mut Vec<SpatialFinding>,
) -> usize {
    if !is_client_script_path(path) {
        return 0;
    }
    let mut count = 0usize;
    for (idx, line) in stripped.lines().enumerate() {
        if let Some(pos) = line.find("ProcessReceipt") {
            let after = line[pos + "ProcessReceipt".len()..].trim_start();
            if after.starts_with('=') && !after.starts_with("==") {
                let line_no = idx + 1;
                findings.push(SpatialFinding {
                    path: path.to_string(),
                    line: line_no,
                    severity: Severity::Error,
                    code: "CLIENT_PROCESS_RECEIPT",
                    message: format!(
                        "{path}:{line_no}: MarketplaceService.ProcessReceipt must NEVER be assigned in a client script (move ProcessReceipt strictly to ServerScriptService)"
                    ),
                });
                count += 1;
            }
        }
    }
    count
}

fn detect_unwired_prompts_static(
    stripped_scripts: &BTreeMap<String, String>,
    instances: &BTreeMap<String, Value>,
    findings: &mut Vec<SpatialFinding>,
) -> usize {
    let mut has_global_prompt_service_listener = false;
    let mut has_generic_descendant_prompt_binder = false;
    let mut triggered_scripts: Vec<(&str, &str)> = Vec::new();

    for (path, src) in stripped_scripts {
        if src.contains("PromptTriggered:Connect") || src.contains("PromptTriggered:Once") {
            has_global_prompt_service_listener = true;
        }
        let has_triggered =
            src.contains(".Triggered:Connect") || src.contains(".Triggered:Once");
        if has_triggered {
            triggered_scripts.push((path.as_str(), src.as_str()));
            if src.contains(":IsA(\"ProximityPrompt\")") || src.contains(":IsA('ProximityPrompt')") {
                has_generic_descendant_prompt_binder = true;
            }
        }
    }

    let mut count = 0usize;

    for (path, src) in stripped_scripts {
        let lines: Vec<&str> = src.lines().collect();
        for (idx, line) in lines.iter().enumerate() {
            if !line.contains("Instance.new(\"ProximityPrompt\")")
                && !line.contains("Instance.new('ProximityPrompt')")
            {
                continue;
            }
            let line_no = idx + 1;
            // Parse local variable name if present: `local prompt = Instance.new("ProximityPrompt")`
            let var_name: Option<String> = line
                .split('=')
                .next()
                .map(|lhs| lhs.trim().trim_start_matches("local").trim())
                .and_then(|lhs| lhs.split(':').next())
                .map(str::trim)
                .filter(|v| !v.is_empty() && v.bytes().all(is_ident_byte))
                .map(String::from);

            // Inspect following 16 lines for `.Name = "..."` or `.Triggered:Connect`
            let mut prompt_name: Option<String> = None;
            let mut local_wired = false;
            let end_idx = lines.len().min(idx + 36);
            for k in (idx + 1)..end_idx {
                let l = lines[k];
                if k > idx + 2 {
                    let t = l.trim_start();
                    if t.starts_with("local function ") || t.starts_with("function ") {
                        break;
                    }
                }
                if prompt_name.is_none() && l.contains(".Name") && l.contains('=') {
                    if let Some(ref v) = var_name {
                        if l.contains(&format!("{v}.Name")) {
                            prompt_name = extract_quoted_strings(l).into_iter().next();
                        }
                    } else {
                        prompt_name = extract_quoted_strings(l).into_iter().next();
                    }
                }
                if let Some(ref v) = var_name {
                    if l.contains(&format!("{v}.Triggered:Connect"))
                        || l.contains(&format!("{v}.Triggered:Once"))
                    {
                        local_wired = true;
                        break;
                    }
                } else if l.contains(".Triggered:Connect") || l.contains(".Triggered:Once") {
                    local_wired = true;
                    break;
                }
            }

            // Also check if the same file wires the prompt later via the same variable or prompt_name
            if !local_wired {
                if let Some(ref v) = var_name {
                    if src.contains(&format!("{v}.Triggered:Connect"))
                        || src.contains(&format!("{v}.Triggered:Once"))
                    {
                        local_wired = true;
                    }
                }
            }

            let cross_script_wired = has_global_prompt_service_listener
                || has_generic_descendant_prompt_binder
                || prompt_name.as_ref().is_some_and(|pname| {
                    let dq = format!("\"{pname}\"");
                    let sq = format!("'{pname}'");
                    triggered_scripts
                        .iter()
                        .any(|(_, s)| s.contains(&dq) || s.contains(&sq))
                });

            if !local_wired && !cross_script_wired {
                let label = prompt_name.as_deref().unwrap_or("ProximityPrompt");
                findings.push(SpatialFinding {
                    path: path.clone(),
                    line: line_no,
                    severity: Severity::Error,
                    code: "PROMPT_UNWIRED",
                    message: format!(
                        "{path}:{line_no}: ProximityPrompt '{label}' has no .Triggered:Connect(...) or ProximityPromptService.PromptTriggered:Connect(...) listener anywhere in the place"
                    ),
                });
                count += 1;
            }
        }
    }

    // Static ProximityPrompt instances in Place tree
    for (inst_path, rec) in instances {
        let cls = rec
            .get("class_name")
            .and_then(Value::as_str)
            .unwrap_or("");
        if cls != "ProximityPrompt" {
            continue;
        }
        let leaf = inst_path.rsplit('.').next().unwrap_or(inst_path);
        let dq = format!("\"{leaf}\"");
        let sq = format!("'{leaf}'");
        let wired = has_global_prompt_service_listener
            || has_generic_descendant_prompt_binder
            || triggered_scripts
                .iter()
                .any(|(_, s)| s.contains(&dq) || s.contains(&sq) || s.contains(leaf));
        if !wired {
            findings.push(SpatialFinding {
                path: inst_path.clone(),
                line: 1,
                severity: Severity::Error,
                code: "PROMPT_UNWIRED",
                message: format!(
                    "{inst_path}: static ProximityPrompt '{leaf}' has no .Triggered:Connect(...) or ProximityPromptService.PromptTriggered:Connect(...) listener"
                ),
            });
            count += 1;
        }
    }

    count
}

// ---------------------------------------------------------------------------
// Static Spatial Parsing (Decks, MESH_SPECS, Prop & NPC Placements, Instances)
// ---------------------------------------------------------------------------

fn parse_mesh_specs(stripped_scripts: &BTreeMap<String, String>) -> HashMap<String, [f64; 3]> {
    let mut specs = HashMap::new();
    for src in stripped_scripts.values() {
        for line in src.lines() {
            if !line.contains("size") || !line.contains("Vector3.new(") {
                continue;
            }
            let trimmed = line.trim();
            // Match `anime_pagoda_shrine = { size = Vector3.new(22.773, 22.958, 23.28), ... }`
            let Some(eq_idx) = trimmed.find('=') else {
                continue;
            };
            let raw_key = trimmed[..eq_idx].trim().trim_matches(|c| c == '[' || c == ']' || c == '"' || c == '\'');
            if raw_key.is_empty() || raw_key.contains(' ') {
                continue;
            }
            if let Some((_, vec)) = parse_vector3_literals(&trimmed[eq_idx..]).into_iter().next() {
                specs.insert(raw_key.to_string(), vec);
            }
        }
    }
    specs
}

fn parse_decks_from_scripts(
    stripped_scripts: &BTreeMap<String, String>,
) -> Vec<SupportSurface> {
    let mut decks = Vec::new();
    let deck_fns = [
        "buildSandstoneDeck(",
        "buildDeck(",
        "makeDeck(",
        "createDeck(",
        "buildPlatform(",
        "makeFloor(",
        "buildPlazaDeck(",
    ];

    for (_path, src) in stripped_scripts {
        // 1. Named deck-builder function calls: fn(parent, "Name", centerVec3, sizeVec3, ...)
        for fn_pat in deck_fns {
            let mut search_from = 0;
            while let Some(pos) = src[search_from..].find(fn_pat) {
                let abs = search_from + pos;
                let open = abs + fn_pat.len() - 1;
                search_from = open + 1;
                // Skip function definitions (`local function buildSandstoneDeck(`)
                let prefix = &src[abs.saturating_sub(24)..abs];
                if prefix.contains("function ") {
                    continue;
                }
                let Some(args_str) = extract_balanced_parens(src, open) else {
                    continue;
                };
                let args = split_top_level_args(args_str);
                if args.len() < 4 {
                    continue;
                }
                let name = unquote_literal(args[1]).unwrap_or_else(|| "Deck".to_string());
                let center = parse_vector3_literals(args[2]).into_iter().next().map(|(_, v)| v);
                let size = parse_vector3_literals(args[3]).into_iter().next().map(|(_, v)| v);
                if let (Some(c), Some(s)) = (center, size) {
                    decks.push(SupportSurface {
                        name,
                        min_x: c[0] - s[0] * 0.5,
                        max_x: c[0] + s[0] * 0.5,
                        max_y: c[1] + s[1] * 0.5,
                        min_z: c[2] - s[2] * 0.5,
                        max_z: c[2] + s[2] * 0.5,
                        circle: None,
                    });
                }
            }
        }

        // 2. Direct `makePart(parent, "Name", Vector3.new(sx,sy,sz), CFrame.new(cx,cy,cz), ...)` floors
        let mut search_from = 0;
        while let Some(pos) = src[search_from..].find("makePart(") {
            let abs = search_from + pos;
            let open = abs + "makePart(".len() - 1;
            search_from = open + 1;
            let prefix = &src[abs.saturating_sub(24)..abs];
            if prefix.contains("function ") {
                continue;
            }
            let Some(args_str) = extract_balanced_parens(src, open) else {
                continue;
            };
            let args = split_top_level_args(args_str);
            if args.len() < 4 {
                continue;
            }
            let Some(name) = unquote_literal(args[1]) else {
                continue;
            };
            let collide_false = args.iter().skip(6).any(|a| a.trim() == "false");
            if collide_false {
                continue;
            }
            let Some((_, size)) = parse_vector3_literals(args[2]).into_iter().next() else {
                continue;
            };
            let Some(center) = parse_cframe_pos(args[3]) else {
                continue;
            };
            // Same rule as the instance-tree path: a broad shallow slab is ground
            // whatever it is called.
            let looks_like_floor = size[1] <= 12.0
                && ((size[0] >= 16.0 && size[2] >= 16.0)
                    || (size[0] >= 12.0 && size[2] >= 12.0 && is_connector_or_floor_name(&name)));
            if looks_like_floor {
                decks.push(SupportSurface {
                    name,
                    min_x: center[0] - size[0] * 0.5,
                    max_x: center[0] + size[0] * 0.5,
                    max_y: center[1] + size[1] * 0.5,
                    min_z: center[2] - size[2] * 0.5,
                    max_z: center[2] + size[2] * 0.5,
                    circle: None,
                });
            }
        }

        // 3. Direct circular decks via `makeCylinder(parent, "Name", height, diameter, CFrame.new(...), ...)`
        let mut search_from = 0;
        while let Some(pos) = src[search_from..].find("makeCylinder(") {
            let abs = search_from + pos;
            let open = abs + "makeCylinder(".len() - 1;
            search_from = open + 1;
            let prefix = &src[abs.saturating_sub(24)..abs];
            if prefix.contains("function ") {
                continue;
            }
            let Some(args_str) = extract_balanced_parens(src, open) else {
                continue;
            };
            let args = split_top_level_args(args_str);
            if args.len() < 5 {
                continue;
            }
            let Some(name) = unquote_literal(args[1]) else {
                continue;
            };
            let collide_false = args.get(7).is_some_and(|a| a.trim() == "false");
            if collide_false || is_vfx_or_helper_name(&name) {
                continue;
            }
            let Some((height, _)) = parse_number_prefix(args[2]) else {
                continue;
            };
            let Some((diameter, _)) = parse_number_prefix(args[3]) else {
                continue;
            };
            let Some(center) = parse_cframe_pos(args[4]) else {
                continue;
            };
            if diameter >= 20.0 && height <= 16.0 && is_connector_or_floor_name(&name) {
                let r = diameter * 0.5;
                decks.push(SupportSurface {
                    name,
                    min_x: center[0] - r,
                    max_x: center[0] + r,
                    max_y: center[1] + height * 0.5,
                    min_z: center[2] - r,
                    max_z: center[2] + r,
                    circle: Some((center[0], center[2], r)),
                });
            }
        }

        // 4. Inline `Instance.new("Part")` floor definitions (`Name`, `Size`, `Position`/`CFrame`)
        let lines: Vec<&str> = src.lines().collect();
        for (idx, line) in lines.iter().enumerate() {
            if !line.contains("Instance.new(\"Part\")") && !line.contains("Instance.new('Part')") {
                continue;
            }
            let Some(var) = line
                .split('=')
                .next()
                .map(|s| s.trim().trim_start_matches("local").trim())
                .and_then(|s| s.split(':').next())
                .map(str::trim)
                .filter(|v| !v.is_empty() && v.bytes().all(is_ident_byte))
            else {
                continue;
            };
            let end = lines.len().min(idx + 18);
            let mut name = String::new();
            let mut size: Option<[f64; 3]> = None;
            let mut pos: Option<[f64; 3]> = None;
            let mut collide = true;
            let mut is_cyl = false;
            for l in &lines[(idx + 1)..end] {
                if l.contains(&format!("{var}.Name")) && l.contains('=') {
                    if let Some(n) = extract_quoted_strings(l).into_iter().next() {
                        name = n;
                    }
                } else if l.contains(&format!("{var}.Size")) && l.contains('=') {
                    size = parse_vector3_literals(l).into_iter().next().map(|(_, v)| v);
                } else if l.contains(&format!("{var}.Position")) && l.contains('=') {
                    pos = parse_vector3_literals(l).into_iter().next().map(|(_, v)| v);
                } else if l.contains(&format!("{var}.CFrame")) && l.contains('=') {
                    pos = parse_cframe_pos(l).or(pos);
                } else if l.contains(&format!("{var}.CanCollide")) && l.contains("false") {
                    collide = false;
                } else if l.contains(&format!("{var}.Shape")) && l.contains("Cylinder") {
                    is_cyl = true;
                }
            }
            if collide && !name.is_empty() && is_connector_or_floor_name(&name) {
                if let (Some(s), Some(c)) = (size, pos) {
                    if is_cyl && s[1] >= 20.0 && s[0] <= 16.0 {
                        let r = s[1] * 0.5;
                        decks.push(SupportSurface {
                            name,
                            min_x: c[0] - r,
                            max_x: c[0] + r,
                            max_y: c[1] + s[0] * 0.5,
                            min_z: c[2] - r,
                            max_z: c[2] + r,
                            circle: Some((c[0], c[2], r)),
                        });
                    } else if s[0] >= 12.0 && s[2] >= 12.0 && s[1] <= 24.0 {
                        decks.push(SupportSurface {
                            name,
                            min_x: c[0] - s[0] * 0.5,
                            max_x: c[0] + s[0] * 0.5,
                            max_y: c[1] + s[1] * 0.5,
                            min_z: c[2] - s[2] * 0.5,
                            max_z: c[2] + s[2] * 0.5,
                            circle: None,
                        });
                    }
                }
            }
        }
    }

    decks
}

fn parse_decks_and_props_from_instances(
    instances: &BTreeMap<String, Value>,
    decks: &mut Vec<SupportSurface>,
    props: &mut Vec<StaticPropPlacement>,
) {
    for (inst_path, rec) in instances {
        if !inst_path.starts_with("Workspace.") {
            continue;
        }
        let cls = rec
            .get("class_name")
            .and_then(Value::as_str)
            .unwrap_or("");
        if !matches!(cls, "Part" | "MeshPart" | "WedgePart" | "CornerWedgePart") {
            continue;
        }
        let Some(pobj) = rec.get("properties").and_then(Value::as_object) else {
            continue;
        };
        let Some(size) = parse_vec3_json(pobj.get("Size")) else {
            continue;
        };
        let Some(pos) = parse_vec3_json(pobj.get("Position"))
            .or_else(|| parse_vec3_json(pobj.get("CFrame")))
        else {
            continue;
        };
        let can_collide = pobj
            .get("CanCollide")
            .and_then(Value::as_bool)
            .unwrap_or(true);
        let anchored = pobj
            .get("Anchored")
            .and_then(Value::as_bool)
            .unwrap_or(true);
        let allow_floating = pobj
            .get("AllowFloating")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let leaf = inst_path.rsplit('.').next().unwrap_or(inst_path);
        let is_floor = can_collide
            && anchored
            && ((size[0] >= 16.0 && size[2] >= 16.0 && size[1] <= 12.0)
                || (size[0] >= 12.0
                    && size[2] >= 12.0
                    && size[1] <= 24.0
                    && is_connector_or_floor_name(leaf)));
        if is_floor {
            decks.push(SupportSurface {
                name: leaf.to_string(),
                min_x: pos[0] - size[0] * 0.5,
                max_x: pos[0] + size[0] * 0.5,
                max_y: pos[1] + size[1] * 0.5,
                min_z: pos[2] - size[2] * 0.5,
                max_z: pos[2] + size[2] * 0.5,
                circle: None,
            });
        } else if anchored
            && can_collide
            && !is_connector_or_floor_name(leaf)
            && !is_vfx_or_helper_name(leaf)
        {
            let parent_group = inst_path
                .rsplit_once('.')
                .map(|(p, _)| p.to_string())
                .unwrap_or_else(|| inst_path.clone());
            props.push(StaticPropPlacement {
                path: inst_path.clone(),
                line: 1,
                name: leaf.to_string(),
                model_group: parent_group,
                cx: pos[0],
                min_y: pos[1] - size[1] * 0.5,
                max_y: pos[1] + size[1] * 0.5,
                cz: pos[2],
                hx: size[0] * 0.5,
                hz: size[2] * 0.5,
                can_collide,
                is_cylinder: false,
                is_npc: false,
                allow_floating,
                allow_overhang: false,
            });
        }
    }
}

fn parse_static_props_from_scripts(
    stripped_scripts: &BTreeMap<String, String>,
    mesh_specs: &HashMap<String, [f64; 3]>,
    decks: &[SupportSurface],
    findings: &mut Vec<SpatialFinding>,
    props: &mut Vec<StaticPropPlacement>,
) {
    let any_ground_snap_in_place = stripped_scripts.values().any(|s| {
        s.contains("WorldPlacement") || s.contains("SnapToGround") || s.contains(":Raycast(")
    });

    for (path, src) in stripped_scripts {
        let script_uses_snap = src.contains("WorldPlacement")
            || src.contains("SnapToGround")
            || src.contains(":Raycast(");
        let lines: Vec<&str> = src.lines().collect();

        // 1. Direct `spawnBlenderProp(parent, "Name", "assetKey", Vector3.new(x,y,z), yaw, scale, collide, ...)`
        let mut search_from = 0;
        while let Some(pos) = src[search_from..].find("spawnBlenderProp(") {
            let abs = search_from + pos;
            let open = abs + "spawnBlenderProp(".len() - 1;
            search_from = open + 1;
            let prefix = &src[abs.saturating_sub(24)..abs];
            if prefix.contains("function ") {
                continue;
            }
            let Some(args_str) = extract_balanced_parens(src, open) else {
                continue;
            };
            let args = split_top_level_args(args_str);
            if args.len() < 4 {
                continue;
            }
            let line_no = line_number_at_offset(src, abs);
            let name = unquote_literal(args[1]).unwrap_or_else(|| {
                extract_quoted_strings(args[1])
                    .into_iter()
                    .next()
                    .unwrap_or_else(|| "Prop".to_string())
            });
            let asset_key = unquote_literal(args[2]);
            let scale = args
                .get(5)
                .and_then(|a| parse_number_prefix(a))
                .map(|(v, _)| v)
                .unwrap_or(1.0);
            let collide = !args.iter().skip(6).any(|a| a.trim() == "false");

            if let Some((_, base_pos)) = parse_vector3_literals(args[3]).into_iter().next() {
                let raw_size = asset_key
                    .as_deref()
                    .and_then(|k| mesh_specs.get(k).copied())
                    .unwrap_or([4.0, 4.0, 4.0]);
                let sx = raw_size[0] * scale;
                let sy = raw_size[1] * scale;
                let sz = raw_size[2] * scale;
                let dist2d = base_pos[0].hypot(base_pos[2]);
                if !collide && (dist2d > 110.0 || is_distant_or_vista_name(&name)) {
                    continue;
                }
                props.push(StaticPropPlacement {
                    path: path.clone(),
                    line: line_no,
                    name: name.clone(),
                    model_group: format!("{path}:{name}:{line_no}"),
                    cx: base_pos[0],
                    min_y: base_pos[1],
                    max_y: base_pos[1] + sy,
                    cz: base_pos[2],
                    hx: sx * 0.5,
                    hz: sz * 0.5,
                    can_collide: collide,
                    is_cylinder: false,
                    is_npc: false,
                    allow_floating: script_uses_snap,
                    allow_overhang: false,
                });
            } else {
                // Check for ring-loop placement like:
                //   local bayRadius = 90
                //   local bx = math.cos(angle) * bayRadius
                //   local bz = math.sin(angle) * bayRadius
                //   spawnBlenderProp(..., "ColonnadeBay_" .. ..., "anime_colonnade_arch", Vector3.new(bx, -1.5, bz), ..., 1.55, true, ...)
                if collide && !decks.is_empty() && line_no > 2 {
                    let win_start = line_no.saturating_sub(18);
                    let window = lines[win_start..line_no].join("\n");
                    if window.contains("math.cos(") && window.contains("math.sin(") {
                        // Find `<var>Radius = <num>` in window
                        let mut ring_radius: Option<f64> = None;
                        let mut ring_count: usize = 16;
                        for wl in &lines[win_start..line_no] {
                            let wt = wl.trim();
                            if wt.to_ascii_lowercase().contains("radius") && wt.contains('=') {
                                if let Some(rhs) = wt.split('=').nth(1) {
                                    if let Some((r, _)) = parse_number_prefix(rhs) {
                                        if r > 5.0 {
                                            ring_radius = Some(r);
                                        }
                                    }
                                }
                            }
                            if wt.to_ascii_lowercase().contains("count") && wt.contains('=') {
                                if let Some(rhs) = wt.split('=').nth(1) {
                                    if let Some((c, _)) = parse_number_prefix(rhs) {
                                        if (4.0..=64.0).contains(&c) {
                                            ring_count = c as usize;
                                        }
                                    }
                                }
                            }
                        }
                        if let Some(radius) = ring_radius {
                            let raw_size = asset_key
                                .as_deref()
                                .and_then(|k| mesh_specs.get(k).copied())
                                .unwrap_or([6.0, 10.0, 6.0]);
                            let half_radial = raw_size[2].min(raw_size[0]) * scale * 0.5;
                            let mut overhanging_bays = 0usize;
                            let mut worst_overhang = 0.0f64;
                            for i in 0..ring_count {
                                let angle = (i as f64 / ring_count as f64) * std::f64::consts::TAU;
                                let bx = angle.cos() * radius;
                                let bz = angle.sin() * radius;
                                // Check outer rim point of the bay
                                let outer_x = angle.cos() * (radius + half_radial);
                                let outer_z = angle.sin() * (radius + half_radial);
                                let min_d_center = decks
                                    .iter()
                                    .map(|d| d.overhang_dist_2d(bx, bz))
                                    .fold(f64::INFINITY, f64::min);
                                let min_d_outer = decks
                                    .iter()
                                    .map(|d| d.overhang_dist_2d(outer_x, outer_z))
                                    .fold(f64::INFINITY, f64::min);
                                let d = min_d_center.max(min_d_outer);
                                if d > 1.5 {
                                    overhanging_bays += 1;
                                    worst_overhang = worst_overhang.max(d);
                                }
                            }
                            if overhanging_bays > 0 {
                                findings.push(SpatialFinding {
                                    path: path.clone(),
                                    line: line_no,
                                    severity: Severity::Error,
                                    code: "SPATIAL_OVERHANG",
                                    message: format!(
                                        "{path}:{line_no}: ring placement '{name}' at radius {radius:.1} overhangs supporting decks ({overhanging_bays}/{ring_count} bays extend up to {worst_overhang:.1} studs into void)"
                                    ),
                                });
                            }
                        }
                    }
                }
            }
        }

        // 2. Table-driven loops: `for idx, item in ipairs({ { pos = Vector3.new(...), ... }, ... }) do ... spawnBlenderProp(...)`
        for (idx, line) in lines.iter().enumerate() {
            if !line.contains("in ipairs({") {
                continue;
            }
            // Find matching `}) do`
            let mut end_tbl = None;
            for k in (idx + 1)..lines.len().min(idx + 40) {
                if lines[k].contains("}) do") {
                    end_tbl = Some(k);
                    break;
                }
            }
            let Some(tbl_end) = end_tbl else {
                continue;
            };
            // Inspect loop body (up to 25 lines after tbl_end) for `spawnBlenderProp(`
            let body_end = lines.len().min(tbl_end + 25);
            let body = lines[tbl_end..body_end].join("\n");
            let Some(sbp_rel) = body.find("spawnBlenderProp(") else {
                continue;
            };
            let Some(args_str) = extract_balanced_parens(&body, sbp_rel + "spawnBlenderProp(".len() - 1)
            else {
                continue;
            };
            let args = split_top_level_args(args_str);
            if args.len() < 7 {
                continue;
            }
            let prefix_name = extract_quoted_strings(args[1])
                .into_iter()
                .next()
                .unwrap_or_else(|| "Prop_".to_string());
            let default_key = unquote_literal(args[2]);
            let default_scale = parse_number_prefix(args[5]).map(|(v, _)| v).unwrap_or(1.0);
            let collide = args[6].trim() != "false";
            if !collide && is_distant_or_vista_name(&prefix_name) {
                continue;
            }

            let mut item_idx = 0usize;
            for k in (idx + 1)..tbl_end {
                let entry_line = lines[k];
                if !entry_line.contains("pos = Vector3.new(") {
                    continue;
                }
                let Some((_, base_pos)) = parse_vector3_literals(entry_line).into_iter().next()
                else {
                    continue;
                };
                item_idx += 1;
                let entry_key = if entry_line.contains("key =") {
                    extract_quoted_strings(entry_line).into_iter().next()
                } else {
                    default_key.clone()
                };
                let entry_scale = if let Some(sp) = entry_line.find("scale =") {
                    parse_number_prefix(&entry_line[sp + "scale =".len()..])
                        .map(|(v, _)| v)
                        .unwrap_or(default_scale)
                } else {
                    default_scale
                };
                let dist2d = base_pos[0].hypot(base_pos[2]);
                if !collide && dist2d > 110.0 {
                    continue;
                }
                let raw_size = entry_key
                    .as_deref()
                    .and_then(|key| mesh_specs.get(key).copied())
                    .unwrap_or([4.0, 4.0, 4.0]);
                let sx = raw_size[0] * entry_scale;
                let sy = raw_size[1] * entry_scale;
                let sz = raw_size[2] * entry_scale;
                let item_name = format!("{prefix_name}{item_idx}");
                props.push(StaticPropPlacement {
                    path: path.clone(),
                    line: k + 1,
                    name: item_name.clone(),
                    model_group: format!("{path}:{item_name}:{}", k + 1),
                    cx: base_pos[0],
                    min_y: base_pos[1],
                    max_y: base_pos[1] + sy,
                    cz: base_pos[2],
                    hx: sx * 0.5,
                    hz: sz * 0.5,
                    can_collide: collide,
                    is_cylinder: false,
                    is_npc: false,
                    allow_floating: script_uses_snap,
                    allow_overhang: false,
                });
            }
        }

        // 3. Literal solid landmark `makePart(parent, "Name", Vector3.new(sx,sy,sz), CFrame.new(cx,cy,cz), ..., collide)`
        let mut search_from = 0;
        while let Some(pos) = src[search_from..].find("makePart(") {
            let abs = search_from + pos;
            let open = abs + "makePart(".len() - 1;
            search_from = open + 1;
            let prefix = &src[abs.saturating_sub(24)..abs];
            if prefix.contains("function ") {
                continue;
            }
            let Some(args_str) = extract_balanced_parens(src, open) else {
                continue;
            };
            let args = split_top_level_args(args_str);
            if args.len() < 4 {
                continue;
            }
            let Some(name) = unquote_literal(args[1]) else {
                continue;
            };
            if is_connector_or_floor_name(&name)
                || is_vfx_or_helper_name(&name)
                || is_distant_or_vista_name(&name)
            {
                continue;
            }
            let collide = !args.iter().skip(6).any(|a| a.trim() == "false");
            if !collide {
                continue;
            }
            let Some((_, size)) = parse_vector3_literals(args[2]).into_iter().next() else {
                continue;
            };
            let Some(center) = parse_cframe_pos(args[3]) else {
                continue;
            };
            let line_no = line_number_at_offset(src, abs);
            let parent_var = args[0].trim();
            props.push(StaticPropPlacement {
                path: path.clone(),
                line: line_no,
                name: name.clone(),
                model_group: format!("{path}:{parent_var}"),
                cx: center[0],
                min_y: center[1] - size[1] * 0.5,
                max_y: center[1] + size[1] * 0.5,
                cz: center[2],
                hx: size[0] * 0.5,
                hz: size[2] * 0.5,
                can_collide: collide,
                is_cylinder: false,
                is_npc: false,
                allow_floating: script_uses_snap || is_ceiling_or_elevated_decorative_name(&name),
                allow_overhang: false,
            });
        }

        // 4. Hardcoded Hub NPC layout entries (e.g. `WorldLayout.HubNpcs = { { id = "...", position = Vector3.new(...) } }`)
        if src.contains("HubNpcs") {
            let mut in_hub_npcs = false;
            let mut brace_depth = 0i32;
            let mut cur_npc_name = String::from("HubNpc");
            for (idx, line) in lines.iter().enumerate() {
                if !in_hub_npcs && line.contains("HubNpcs") && line.contains('{') {
                    in_hub_npcs = true;
                }
                if in_hub_npcs {
                    for b in line.bytes() {
                        if b == b'{' {
                            brace_depth += 1;
                        } else if b == b'}' {
                            brace_depth -= 1;
                        }
                    }
                    if line.contains("name =") || line.contains("id =") {
                        if let Some(n) = extract_quoted_strings(line).into_iter().next() {
                            cur_npc_name = n;
                        }
                    }
                    if line.contains("position = Vector3.new(") {
                        if let Some((_, p)) = parse_vector3_literals(line).into_iter().next() {
                            props.push(StaticPropPlacement {
                                path: path.clone(),
                                line: idx + 1,
                                name: cur_npc_name.clone(),
                                model_group: format!("{path}:npc:{cur_npc_name}:{}", idx + 1),
                                cx: p[0],
                                min_y: p[1],
                                max_y: p[1] + 5.5,
                                cz: p[2],
                                hx: 1.5,
                                hz: 1.5,
                                can_collide: true,
                                is_cylinder: false,
                                is_npc: true,
                                allow_floating: any_ground_snap_in_place,
                                allow_overhang: false,
                            });
                        }
                    }
                    if brace_depth <= 0 {
                        in_hub_npcs = false;
                    }
                }
            }
        }
    }
}

fn evaluate_static_props(
    decks: &[SupportSurface],
    props: &[StaticPropPlacement],
    findings: &mut Vec<SpatialFinding>,
) {
    if !decks.is_empty() {
        for prop in props {
            if !prop.can_collide && !prop.is_npc {
                continue;
            }
            if !prop.allow_overhang && !is_distant_or_vista_name(&prop.name) {
                let sample_points = if prop.is_cylinder {
                    vec![
                        (prop.cx, prop.cz),
                        (prop.cx - prop.hx, prop.cz),
                        (prop.cx + prop.hx, prop.cz),
                        (prop.cx, prop.cz - prop.hz),
                        (prop.cx, prop.cz + prop.hz),
                    ]
                } else {
                    vec![
                        (prop.cx - prop.hx, prop.cz - prop.hz),
                        (prop.cx + prop.hx, prop.cz - prop.hz),
                        (prop.cx - prop.hx, prop.cz + prop.hz),
                        (prop.cx + prop.hx, prop.cz + prop.hz),
                    ]
                };
                let mut unsupported = 0usize;
                let mut max_overhang = 0.0f64;
                for (px, pz) in &sample_points {
                    let d = decks
                        .iter()
                        .map(|deck| deck.overhang_dist_2d(*px, *pz))
                        .fold(f64::INFINITY, f64::min);
                    if d > 1.5 {
                        unsupported += 1;
                        max_overhang = max_overhang.max(d);
                    }
                }
                if unsupported > 0 && max_overhang > 1.5 {
                    findings.push(SpatialFinding {
                        path: prop.path.clone(),
                        line: prop.line,
                        severity: Severity::Error,
                        code: "SPATIAL_OVERHANG",
                        message: format!(
                            "{}:{}: '{}' overhangs supporting deck edges ({}/{} corners unsupported, max {:.2} studs outside decks)",
                            prop.path,
                            prop.line,
                            prop.name,
                            unsupported,
                            sample_points.len(),
                            max_overhang
                        ),
                    });
                }
            }

            if !prop.allow_floating {
                // Find highest deck covering the prop center `(cx, cz)` below or near `min_y`
                let best_deck = decks
                    .iter()
                    .filter(|d| d.contains_2d(prop.cx, prop.cz, 0.5) && d.max_y <= prop.min_y + 0.6)
                    .max_by(|a, b| a.max_y.total_cmp(&b.max_y));
                if let Some(deck) = best_deck {
                    // Also check whether a solid prop (same model or not) carries this one: it
                    // starts lower and reaches up to, or into, this prop's underside. The
                    // lowest part of a floating assembly has no such carrier and is flagged.
                    let best_under_prop = props
                        .iter()
                        .filter(|other| {
                            other.can_collide
                                && other.min_y < prop.min_y - 0.05
                                && (prop.cx - other.cx).abs() <= other.hx + 0.5
                                && (prop.cz - other.cz).abs() <= other.hz + 0.5
                        })
                        .map(|o| o.max_y.min(prop.min_y))
                        .fold(deck.max_y, f64::max);
                    let gap = prop.min_y - best_under_prop;
                    if gap > 0.75 {
                        findings.push(SpatialFinding {
                            path: prop.path.clone(),
                            line: prop.line,
                            severity: Severity::Error,
                            code: "SPATIAL_FLOATING",
                            message: format!(
                                "{}:{}: '{}' placed at Y={:.2} floats {:.2} studs above supporting deck '{}' (topY={:.2}) without raycast/WorldPlacement ground snapping",
                                prop.path,
                                prop.line,
                                prop.name,
                                prop.min_y,
                                gap,
                                deck.name,
                                best_under_prop
                            ),
                        });
                    }
                }
            }
        }
    }

    // Pairwise static solid overlap check (distinct model groups only)
    for i in 0..props.len() {
        let a = &props[i];
        if !a.can_collide {
            continue;
        }
        for j in (i + 1)..props.len() {
            let b = &props[j];
            if !b.can_collide || a.model_group == b.model_group {
                continue;
            }
            let dx = (a.cx + a.hx).min(b.cx + b.hx) - (a.cx - a.hx).max(b.cx - b.hx);
            let dy = a.max_y.min(b.max_y) - a.min_y.max(b.min_y);
            let dz = (a.cz + a.hz).min(b.cz + b.hz) - (a.cz - a.hz).max(b.cz - b.hz);
            if dx > 0.75 && dy > 0.75 && dz > 0.75 {
                findings.push(SpatialFinding {
                    path: a.path.clone(),
                    line: a.line,
                    severity: Severity::Error,
                    code: "SPATIAL_OVERLAP",
                    message: format!(
                        "{}:{}: solid prop '{}' overlaps '{}' by ({:.2}, {:.2}, {:.2}) studs",
                        a.path, a.line, a.name, b.name, dx, dy, dz
                    ),
                });
            }
        }
    }
}

/// Static spatial, rig, prompt, and silent-require audit across a Place's scripts and instances.
pub fn audit_place_scripts(
    scripts: &BTreeMap<String, String>,
    instances: &BTreeMap<String, Value>,
) -> SpatialAuditReport {
    let mut findings = Vec::new();
    let mut stripped_scripts: BTreeMap<String, String> = BTreeMap::new();
    for (path, src) in scripts {
        stripped_scripts.insert(path.clone(), strip_luau_comments(src));
    }

    let mut fake_rigs = 0usize;
    let mut silent_swallows = 0usize;
    let mut client_receipts = 0usize;

    for (path, stripped) in &stripped_scripts {
        fake_rigs += detect_fake_part_stack_rigs(path, stripped, &mut findings);
        silent_swallows += detect_silent_require_swallows(path, stripped, &mut findings);
        client_receipts += detect_client_process_receipt(path, stripped, &mut findings);
    }

    let unwired_prompts = detect_unwired_prompts_static(&stripped_scripts, instances, &mut findings);

    let mesh_specs = parse_mesh_specs(&stripped_scripts);
    let mut decks = parse_decks_from_scripts(&stripped_scripts);
    let mut static_props = Vec::new();
    parse_decks_and_props_from_instances(instances, &mut decks, &mut static_props);
    parse_static_props_from_scripts(
        &stripped_scripts,
        &mesh_specs,
        &decks,
        &mut findings,
        &mut static_props,
    );
    evaluate_static_props(&decks, &static_props, &mut findings);

    let metrics = json!({
        "scripts_audited": scripts.len(),
        "instances_audited": instances.len(),
        "decks_detected": decks.len(),
        "props_checked": static_props.len(),
        "fake_part_stack_rigs": fake_rigs,
        "unwired_prompts": unwired_prompts,
        "silent_require_swallows": silent_swallows,
        "client_process_receipts": client_receipts,
    });
    SpatialAuditReport::from_findings(findings, metrics)
}

// ---------------------------------------------------------------------------
// Runtime Workspace Snapshot Audit (`sandbox_runtime.luau` -> Rust)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
struct RuntimeSolid {
    name: String,
    path: String,
    class_name: String,
    min: [f64; 3],
    max: [f64; 3],
    center: [f64; 3],
    size: [f64; 3],
    is_cylinder: bool,
    can_collide: bool,
    allow_floating: bool,
    allow_overhang: bool,
    allow_overlap: bool,
    has_humanoid: bool,
}

/// Audit a live `Workspace` spatial snapshot exported by `sandbox_runtime.luau`
/// (`report["state_snapshot"]["workspace_spatial"]`).
pub fn audit_workspace_snapshot(workspace_parts: &[Value]) -> Vec<SpatialFinding> {
    let mut findings = Vec::new();
    let mut floors: Vec<SupportSurface> = Vec::new();
    let mut solids: Vec<RuntimeSolid> = Vec::new();

    for item in workspace_parts {
        let Some(obj) = item.as_object() else {
            continue;
        };
        let kind = obj.get("kind").and_then(Value::as_str).unwrap_or("");
        let name = obj.get("name").and_then(Value::as_str).unwrap_or("Unknown");
        let path = obj.get("path").and_then(Value::as_str).unwrap_or(name);
        let class_name = obj.get("class_name").and_then(Value::as_str).unwrap_or("");

        // 1. Live ProximityPrompt wiring check
        if kind == "prompt" || class_name == "ProximityPrompt" {
            let enabled = obj
                .get("prompt_enabled")
                .or_else(|| obj.get("enabled"))
                .and_then(Value::as_bool)
                .unwrap_or(true);
            let wired = obj
                .get("has_triggered_listener")
                .and_then(Value::as_bool)
                .unwrap_or(false);
            if enabled && !wired {
                findings.push(SpatialFinding {
                    path: path.to_string(),
                    line: 1,
                    severity: Severity::Error,
                    code: "PROMPT_UNWIRED",
                    message: format!(
                        "{path}: live Workspace ProximityPrompt '{name}' has 0 .Triggered and 0 ProximityPromptService.PromptTriggered listeners"
                    ),
                });
            }
            continue;
        }

        let Some(min) = parse_vec3_json(obj.get("min")) else {
            continue;
        };
        let Some(max) = parse_vec3_json(obj.get("max")) else {
            continue;
        };
        let center = parse_vec3_json(obj.get("center")).unwrap_or([
            (min[0] + max[0]) * 0.5,
            (min[1] + max[1]) * 0.5,
            (min[2] + max[2]) * 0.5,
        ]);
        let size = parse_vec3_json(obj.get("size")).unwrap_or([
            (max[0] - min[0]).abs(),
            (max[1] - min[1]).abs(),
            (max[2] - min[2]).abs(),
        ]);

        let anchored = obj
            .get("anchored")
            .and_then(Value::as_bool)
            .unwrap_or(true);
        let can_collide = obj
            .get("can_collide")
            .and_then(Value::as_bool)
            .unwrap_or(true);
        let transparency = obj
            .get("transparency")
            .and_then(Value::as_f64)
            .unwrap_or(0.0);
        let is_floor = obj
            .get("is_floor")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let is_cylinder_disc = obj
            .get("is_cylinder_disc")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let radius = obj.get("radius").and_then(Value::as_f64);
        let is_player_character = obj
            .get("is_player_character")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let has_humanoid = obj
            .get("has_humanoid")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let authentic_humanoid_rig = obj
            .get("authentic_humanoid_rig")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let has_humanoid_description = obj
            .get("has_humanoid_description")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let limb_part_count = obj
            .get("limb_part_count")
            .and_then(Value::as_u64)
            .unwrap_or(0) as usize;
        let allow_floating = obj
            .get("allow_floating")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let allow_overhang = obj
            .get("allow_overhang")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let allow_overlap = obj
            .get("allow_overlap")
            .and_then(Value::as_bool)
            .unwrap_or(false);
        let shape = obj.get("shape").and_then(Value::as_str).unwrap_or("Block");

        if kind == "floor" || is_floor || class_name == "Terrain" {
            let circle = if is_cylinder_disc {
                let r = radius.unwrap_or_else(|| size[0].max(size[2]) * 0.5);
                Some((center[0], center[2], r))
            } else {
                None
            };
            floors.push(SupportSurface {
                name: name.to_string(),
                min_x: min[0],
                max_x: max[0],
                max_y: max[1],
                min_z: min[2],
                max_z: max[2],
                circle,
            });
            continue;
        }

        // Skip SpawnLocation, player characters, tiny invisible anchors, and non-collidable distant vistas
        if class_name == "SpawnLocation" || is_player_character {
            continue;
        }
        let dist2d = center[0].hypot(center[2]);
        if !can_collide && !has_humanoid {
            if dist2d > 110.0 || is_distant_or_vista_name(name) || transparency >= 0.95 {
                continue;
            }
            if is_vfx_or_helper_name(name) {
                continue;
            }
        }

        // 2. Runtime fake Part-stack rig check
        if has_humanoid && !authentic_humanoid_rig && !has_humanoid_description && limb_part_count >= 4
        {
            findings.push(SpatialFinding {
                path: path.to_string(),
                line: 1,
                severity: Severity::Error,
                code: "RIG_FAKE_PART_STACK",
                message: format!(
                    "{path}: live Humanoid model '{name}' has {limb_part_count} raw limb Parts without HumanoidDescription / Players:CreateHumanoidModelFromDescription"
                ),
            });
        }

        if anchored || has_humanoid {
            solids.push(RuntimeSolid {
                name: name.to_string(),
                path: path.to_string(),
                class_name: class_name.to_string(),
                min,
                max,
                center,
                size,
                is_cylinder: shape.eq_ignore_ascii_case("Cylinder") || is_cylinder_disc,
                can_collide,
                allow_floating,
                allow_overhang,
                allow_overlap,
                has_humanoid,
            });
        }
    }

    // 3 & 4. Overhang & floating checks against supporting floors/surfaces
    if !floors.is_empty() {
        for solid in &solids {
            if !solid.can_collide && !solid.has_humanoid {
                continue;
            }
            if is_connector_or_floor_name(&solid.name)
                || is_vfx_or_helper_name(&solid.name)
                || is_distant_or_vista_name(&solid.name)
            {
                continue;
            }

            // Overhang check: 4 bottom footprint corners (or center + 4 cardinal rim points for cylinders)
            if !solid.allow_overhang && !solid.allow_floating {
                let sample_points: Vec<(f64, f64)> = if solid.is_cylinder {
                    let rx = solid.size[0] * 0.5;
                    let rz = solid.size[2] * 0.5;
                    vec![
                        (solid.center[0], solid.center[2]),
                        (solid.center[0] - rx, solid.center[2]),
                        (solid.center[0] + rx, solid.center[2]),
                        (solid.center[0], solid.center[2] - rz),
                        (solid.center[0], solid.center[2] + rz),
                    ]
                } else {
                    vec![
                        (solid.min[0], solid.min[2]),
                        (solid.max[0], solid.min[2]),
                        (solid.min[0], solid.max[2]),
                        (solid.max[0], solid.max[2]),
                    ]
                };

                let mut unsupported = 0usize;
                let mut worst_dist = 0.0f64;
                for &(px, pz) in &sample_points {
                    let mut best_d = f64::INFINITY;
                    for fl in &floors {
                        if fl.max_y <= solid.min[1] + 2.5 {
                            let d = fl.overhang_dist_2d(px, pz);
                            if d < best_d {
                                best_d = d;
                            }
                        }
                    }
                    // Also allow resting on another wider anchored solid surface below
                    for other in &solids {
                        if other.path == solid.path
                            || !other.can_collide
                            || other.max[1] > solid.min[1] + 0.6
                            || other.min[1] >= solid.min[1]
                        {
                            continue;
                        }
                        let dx = if px < other.min[0] {
                            other.min[0] - px
                        } else if px > other.max[0] {
                            px - other.max[0]
                        } else {
                            0.0
                        };
                        let dz = if pz < other.min[2] {
                            other.min[2] - pz
                        } else if pz > other.max[2] {
                            pz - other.max[2]
                        } else {
                            0.0
                        };
                        let d = dx.hypot(dz);
                        if d < best_d {
                            best_d = d;
                        }
                    }
                    if best_d > 0.6 {
                        unsupported += 1;
                        worst_dist = worst_dist.max(best_d);
                    }
                }
                let unsupported_ratio = unsupported as f64 / sample_points.len() as f64;
                if unsupported_ratio > 0.20 && worst_dist > 0.6 {
                    findings.push(SpatialFinding {
                        path: solid.path.clone(),
                        line: 1,
                        severity: Severity::Error,
                        code: "SPATIAL_OVERHANG",
                        message: format!(
                            "{}: live {} '{}' overhangs supporting floor surface ({}/{} footprint corners unsupported, max {:.2} studs over void)",
                            solid.path,
                            solid.class_name,
                            solid.name,
                            unsupported,
                            sample_points.len(),
                            worst_dist
                        ),
                    });
                }
            }

            // Floating check: minY must sit within 0.5 studs of highest supporting surface underneath
            if !solid.allow_floating && !is_ceiling_or_elevated_decorative_name(&solid.name) {
                let mut best_support_top = f64::NEG_INFINITY;
                let mut best_support_name = String::new();
                for fl in &floors {
                    if fl.contains_2d(solid.center[0], solid.center[2], 0.6)
                        && fl.max_y <= solid.min[1] + 0.6
                        && fl.max_y > best_support_top
                    {
                        best_support_top = fl.max_y;
                        best_support_name = fl.name.clone();
                    }
                }
                for other in &solids {
                    if other.path == solid.path
                        || !other.can_collide
                        || solid.path.starts_with(&format!("{}.", other.path))
                        || other.path.starts_with(&format!("{}.", solid.path))
                    {
                        continue;
                    }
                    if solid.center[0] >= other.min[0] - 0.6
                        && solid.center[0] <= other.max[0] + 0.6
                        && solid.center[2] >= other.min[2] - 0.6
                        && solid.center[2] <= other.max[2] + 0.6
                        && other.max[1] <= solid.min[1] + 0.6
                        && other.max[1] > best_support_top
                    {
                        best_support_top = other.max[1];
                        best_support_name = other.name.clone();
                    }
                }
                if best_support_top.is_finite() {
                    let gap = solid.min[1] - best_support_top;
                    if gap > 0.5 {
                        findings.push(SpatialFinding {
                            path: solid.path.clone(),
                            line: 1,
                            severity: Severity::Error,
                            code: "SPATIAL_FLOATING",
                            message: format!(
                                "{}: live {} '{}' floats {:.2} studs above supporting surface '{}' (minY={:.2}, surface topY={:.2})",
                                solid.path,
                                solid.class_name,
                                solid.name,
                                gap,
                                best_support_name,
                                solid.min[1],
                                best_support_top
                            ),
                        });
                    }
                }
            }
        }
    }

    // 5. Pairwise 3D AABB solid overlap check
    for i in 0..solids.len() {
        let a = &solids[i];
        if !a.can_collide
            || a.allow_overlap
            || is_connector_or_floor_name(&a.name)
            || is_distant_or_vista_name(&a.name)
            || is_vfx_or_helper_name(&a.name)
        {
            continue;
        }
        for j in (i + 1)..solids.len() {
            let b = &solids[j];
            if !b.can_collide
                || b.allow_overlap
                || is_connector_or_floor_name(&b.name)
                || is_distant_or_vista_name(&b.name)
                || is_vfx_or_helper_name(&b.name)
            {
                continue;
            }
            if a.path.starts_with(&format!("{}.", b.path))
                || b.path.starts_with(&format!("{}.", a.path))
            {
                continue;
            }
            let dx = a.max[0].min(b.max[0]) - a.min[0].max(b.min[0]);
            let dy = a.max[1].min(b.max[1]) - a.min[1].max(b.min[1]);
            let dz = a.max[2].min(b.max[2]) - a.min[2].max(b.min[2]);
            if dx > 0.75 && dy > 0.75 && dz > 0.75 {
                findings.push(SpatialFinding {
                    path: a.path.clone(),
                    line: 1,
                    severity: Severity::Error,
                    code: "SPATIAL_OVERLAP",
                    message: format!(
                        "{}: live solid '{}' overlaps '{}' with 3D penetration ({:.2}, {:.2}, {:.2}) studs",
                        a.path, a.name, b.name, dx, dy, dz
                    ),
                });
            }
        }
    }

    findings
}

// ---------------------------------------------------------------------------
// Project Directory Entry Point
// ---------------------------------------------------------------------------

fn collect_luau_files_fallback(
    base: &Path,
    dir: &Path,
    scripts: &mut BTreeMap<String, String>,
) {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    for entry in rd.flatten() {
        let path = entry.path();
        let Ok(meta) = std::fs::symlink_metadata(&path) else {
            continue;
        };
        if meta.file_type().is_symlink() {
            continue;
        }
        if meta.is_dir() {
            collect_luau_files_fallback(base, &path, scripts);
        } else if meta.is_file() {
            let ext = path.extension().and_then(|e| e.to_str()).unwrap_or("");
            if ext == "luau" || ext == "lua" {
                if let (Ok(rel), Ok(src)) = (path.strip_prefix(base), std::fs::read_to_string(&path))
                {
                    let key = rel.to_string_lossy().replace('\\', "/");
                    scripts.insert(key, src);
                }
            }
        }
    }
}

/// Audit a Rojo project directory on disk (loading via `default.project.json`
/// when present, or falling back to scanning `src/` `.luau` files).
pub fn audit_project_dir(dir: &Path) -> Result<SpatialAuditReport, String> {
    if !dir.is_dir() {
        return Err(format!("project directory does not exist: {}", dir.display()));
    }
    let rojo_file = projects::manifest(dir)
        .ok()
        .and_then(|m| m["rojoProject"].as_str().map(String::from))
        .unwrap_or_else(|| projects::DEFAULT_ROJO_FILE.to_string());

    let mut scripts: BTreeMap<String, String> = BTreeMap::new();
    let mut instances: BTreeMap<String, Value> = BTreeMap::new();

    if let Ok(tree) = projects::load_tree(dir, &rojo_file) {
        for f in tree.flatten() {
            let dot = f.path.replace('/', ".");
            if let Some(src) = f.source {
                scripts.insert(dot, src);
            } else if !f.service {
                instances.insert(
                    dot,
                    json!({ "class_name": f.class, "properties": f.props }),
                );
            }
        }
    } else {
        let src_dir = dir.join("src");
        if src_dir.is_dir() {
            collect_luau_files_fallback(dir, &src_dir, &mut scripts);
        } else {
            collect_luau_files_fallback(dir, dir, &mut scripts);
        }
    }

    Ok(audit_place_scripts(&scripts, &instances))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn catches_fake_part_stack_rig_and_passes_authentic_r15() {
        let mut bad = BTreeMap::new();
        bad.insert(
            "ServerScriptService.Server.NpcBuilder".to_string(),
            r#"
local function makeRigPart(model, name, size)
	local p = Instance.new("Part")
	p.Name = name
	p.Size = size
	p.Parent = model
	return p
end
local function buildNpc(model)
	makeRigPart(model, "LowerTorso", Vector3.new(2, 1, 1))
	makeRigPart(model, "UpperTorso", Vector3.new(2, 1.4, 1))
	makeRigPart(model, "LeftUpperArm", Vector3.new(0.8, 1, 0.8))
	makeRigPart(model, "RightUpperArm", Vector3.new(0.8, 1, 0.8))
	makeRigPart(model, "LeftUpperLeg", Vector3.new(0.9, 1.1, 0.9))
end
"#
            .to_string(),
        );
        let rep = audit_place_scripts(&bad, &BTreeMap::new());
        assert!(!rep.passed, "fake Part-stack rig must fail: {:?}", rep.findings);
        assert!(rep.has_code("RIG_FAKE_PART_STACK"));

        // Authentic R15 using Players:CreateHumanoidModelFromDescription must pass!
        let mut good = BTreeMap::new();
        good.insert(
            "ReplicatedStorage.Shared.AnimeRigBuilder".to_string(),
            r#"
local Players = game:GetService("Players")
local function buildHero()
	local desc = Instance.new("HumanoidDescription")
	local model = Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)
	local upper = model:FindFirstChild("UpperTorso")
	local lower = model:FindFirstChild("LowerTorso")
	local lArm = model:FindFirstChild("LeftUpperArm")
	local rArm = model:FindFirstChild("RightUpperArm")
	local rHand = model:FindFirstChild("RightHand")
	local glow = Instance.new("Part")
	glow.Parent = upper
	return model, lower, lArm, rArm, rHand
end
"#
            .to_string(),
        );
        let good_rep = audit_place_scripts(&good, &BTreeMap::new());
        assert!(
            !good_rep.has_code("RIG_FAKE_PART_STACK"),
            "authentic R15 builder must pass: {:?}",
            good_rep.findings
        );
    }

    #[test]
    fn catches_unwired_prompt_and_passes_wired_prompt() {
        let mut bad = BTreeMap::new();
        bad.insert(
            "ServerScriptService.Server.WorldBuilder".to_string(),
            r#"
local function attachNpcPrompt(upperTorso)
	local prompt = Instance.new("ProximityPrompt")
	prompt.Name = "InteractPrompt"
	prompt.ActionText = "Interact"
	prompt.Parent = upperTorso
end
"#
            .to_string(),
        );
        let rep = audit_place_scripts(&bad, &BTreeMap::new());
        assert!(rep.has_code("PROMPT_UNWIRED"), "{:?}", rep.findings);

        let mut good = bad.clone();
        good.insert(
            "ServerScriptService.Server.NpcService".to_string(),
            r#"
local ProximityPromptService = game:GetService("ProximityPromptService")
ProximityPromptService.PromptTriggered:Connect(function(prompt, player)
	print(prompt.Name, player.Name)
end)
"#
            .to_string(),
        );
        let good_rep = audit_place_scripts(&good, &BTreeMap::new());
        assert!(!good_rep.has_code("PROMPT_UNWIRED"), "{:?}", good_rep.findings);
    }

    #[test]
    fn catches_silent_pcall_require_and_passes_logged_require() {
        let mut bad = BTreeMap::new();
        bad.insert(
            "StarterPlayer.StarterPlayerScripts.Client.Main".to_string(),
            r#"
local function tryStartOptional(moduleName)
	local inst = script.Parent:FindFirstChild(moduleName)
	if not inst then return nil end
	local ok, mod = pcall(require, inst)
	if not ok then
		return nil
	end
	return mod
end
local hud = tryStartOptional("HudController")
"#
            .to_string(),
        );
        let rep = audit_place_scripts(&bad, &BTreeMap::new());
        assert!(rep.has_code("SILENT_REQUIRE_SWALLOW"), "{:?}", rep.findings);

        let mut good = BTreeMap::new();
        good.insert(
            "StarterPlayer.StarterPlayerScripts.Client.Main".to_string(),
            r#"
local hud = require(script.Parent:WaitForChild("HudController"))
local ok, extra = pcall(require, script.Parent:WaitForChild("AudioController"))
if not ok then
	warn("[Client] Failed to load AudioController:", extra)
end
return hud, extra
"#
            .to_string(),
        );
        let good_rep = audit_place_scripts(&good, &BTreeMap::new());
        assert!(
            !good_rep.has_code("SILENT_REQUIRE_SWALLOW"),
            "{:?}",
            good_rep.findings
        );
    }

    #[test]
    fn catches_client_process_receipt_only_in_client_scripts() {
        let mut bad = BTreeMap::new();
        bad.insert(
            "StarterPlayer.StarterPlayerScripts.Client.ShopController".to_string(),
            r#"
local MarketplaceService = game:GetService("MarketplaceService")
MarketplaceService.ProcessReceipt = function(info)
	return Enum.ProductPurchaseDecision.PurchaseGranted
end
"#
            .to_string(),
        );
        let rep = audit_place_scripts(&bad, &BTreeMap::new());
        assert!(rep.has_code("CLIENT_PROCESS_RECEIPT"), "{:?}", rep.findings);

        let mut good = BTreeMap::new();
        good.insert(
            "ServerScriptService.Server.MonetizationService".to_string(),
            r#"
local MarketplaceService = game:GetService("MarketplaceService")
MarketplaceService.ProcessReceipt = function(info)
	return Enum.ProductPurchaseDecision.PurchaseGranted
end
"#
            .to_string(),
        );
        let good_rep = audit_place_scripts(&good, &BTreeMap::new());
        assert!(
            !good_rep.has_code("CLIENT_PROCESS_RECEIPT"),
            "{:?}",
            good_rep.findings
        );
    }

    #[test]
    fn runtime_workspace_snapshot_catches_overhang_float_overlap_rig_prompt() {
        let parts = vec![
            json!({
                "kind": "floor",
                "name": "MainDeck",
                "path": "Workspace.World.MainDeck",
                "class_name": "Part",
                "min": [-40.0, -4.0, -40.0],
                "max": [40.0, 1.0, 40.0],
                "center": [0.0, -1.5, 0.0],
                "size": [80.0, 5.0, 80.0],
                "anchored": true,
                "can_collide": true,
                "is_floor": true
            }),
            json!({
                "kind": "model",
                "name": "ColonnadeBay_1",
                "path": "Workspace.World.ColonnadeBay_1",
                "class_name": "Model",
                "min": [45.0, 1.0, -8.0],
                "max": [60.0, 20.0, 8.0],
                "center": [52.5, 10.5, 0.0],
                "size": [15.0, 19.0, 16.0],
                "anchored": true,
                "can_collide": true,
                "is_floor": false
            }),
            json!({
                "kind": "model",
                "name": "FloatingBrazier",
                "path": "Workspace.World.FloatingBrazier",
                "class_name": "Model",
                "min": [-12.0, 3.6, -24.0],
                "max": [-8.0, 10.0, -20.0],
                "center": [-10.0, 6.8, -22.0],
                "size": [4.0, 6.4, 4.0],
                "anchored": true,
                "can_collide": true,
                "is_floor": false
            }),
            json!({
                "kind": "model",
                "name": "ShrineA",
                "path": "Workspace.World.ShrineA",
                "class_name": "Model",
                "min": [10.0, 1.0, 10.0],
                "max": [20.0, 12.0, 20.0],
                "center": [15.0, 6.5, 15.0],
                "size": [10.0, 11.0, 10.0],
                "anchored": true,
                "can_collide": true,
                "is_floor": false
            }),
            json!({
                "kind": "model",
                "name": "ShrineB",
                "path": "Workspace.World.ShrineB",
                "class_name": "Model",
                "min": [14.0, 1.0, 14.0],
                "max": [24.0, 12.0, 24.0],
                "center": [19.0, 6.5, 19.0],
                "size": [10.0, 11.0, 10.0],
                "anchored": true,
                "can_collide": true,
                "is_floor": false
            }),
            json!({
                "kind": "model",
                "name": "FakeNpc",
                "path": "Workspace.World.FakeNpc",
                "class_name": "Model",
                "min": [0.0, 1.0, 15.0],
                "max": [2.5, 6.5, 17.5],
                "center": [1.25, 3.75, 16.25],
                "size": [2.5, 5.5, 2.5],
                "anchored": true,
                "can_collide": true,
                "has_humanoid": true,
                "authentic_humanoid_rig": false,
                "has_humanoid_description": false,
                "limb_part_count": 12
            }),
            json!({
                "kind": "prompt",
                "name": "InteractPrompt",
                "path": "Workspace.World.FakeNpc.UpperTorso.InteractPrompt",
                "class_name": "ProximityPrompt",
                "prompt_enabled": true,
                "has_triggered_listener": false
            }),
        ];

        let findings = audit_workspace_snapshot(&parts);
        let codes: HashSet<&str> = findings.iter().map(|f| f.code).collect();
        assert!(codes.contains("SPATIAL_OVERHANG"), "{findings:?}");
        assert!(codes.contains("SPATIAL_FLOATING"), "{findings:?}");
        assert!(codes.contains("SPATIAL_OVERLAP"), "{findings:?}");
        assert!(codes.contains("RIG_FAKE_PART_STACK"), "{findings:?}");
        assert!(codes.contains("PROMPT_UNWIRED"), "{findings:?}");
    }
}
