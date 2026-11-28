//! v1.40.0 — unified, pure end-to-end readiness scoring and store brief generation.
//!
//! No file I/O, no clock, no network. Every value comes from the caller's JSON and
//! a fixed rubric. Missing evidence is Unknown and earns zero points; it is never
//! quietly treated as a pass. The HTTP layer only parses JSON and calls these
//! functions — see docs/E2E-AUTOPILOT-v140.md.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::BTreeMap;

pub const SCHEMA: &str = "openro.e2e_readiness.v1";
pub const DIMENSION_KEYS: [&str; 5] = ["ui", "3d", "playtest", "monetization", "marketing"];
pub const DIMENSION_NAMES: [&str; 5] = ["UI", "3D", "Playtest", "Monetization", "Marketing"];
pub const CRITERIA_PER_DIMENSION: u32 = 5;
pub const POINTS_PER_CRITERION: u32 = 20;
pub const DIMENSION_DENOMINATOR: u32 = CRITERIA_PER_DIMENSION * POINTS_PER_CRITERION;
pub const TOTAL_DENOMINATOR: u32 = DIMENSION_DENOMINATOR * 5;
const MAX_EVIDENCE_CHARS: usize = 240;
const MAX_EVIDENCE_ITEMS: usize = 8;

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum CheckStatus {
    #[serde(alias = "ok", alias = "passed", alias = "yes")]
    Pass,
    #[serde(alias = "warning")]
    Warn,
    #[serde(alias = "fail", alias = "failed", alias = "error")]
    Block,
    #[serde(alias = "missing", alias = "none", alias = "unverified")]
    Unknown,
}

impl CheckStatus {
    pub fn as_str(self) -> &'static str {
        match self {
            CheckStatus::Pass => "pass",
            CheckStatus::Warn => "warn",
            CheckStatus::Block => "block",
            CheckStatus::Unknown => "unknown",
        }
    }
    /// A blocker outranks an unknown, which outranks a warning, which outranks a pass.
    fn severity(self) -> u8 {
        match self {
            CheckStatus::Pass => 1,
            CheckStatus::Warn => 2,
            CheckStatus::Unknown => 3,
            CheckStatus::Block => 4,
        }
    }
    fn points(self) -> u32 {
        match self {
            CheckStatus::Pass => POINTS_PER_CRITERION,
            CheckStatus::Warn => POINTS_PER_CRITERION / 2,
            CheckStatus::Block | CheckStatus::Unknown => 0,
        }
    }
}

#[derive(Clone, Debug, Deserialize)]
pub struct CheckInput {
    #[serde(default)]
    pub dimension: String,
    pub id: String,
    #[serde(default)]
    pub label: Option<String>,
    pub status: CheckStatus,
    #[serde(default, deserialize_with = "deserialize_strings")]
    pub evidence: Vec<String>,
}

/// Everything the pure functions need. The same object also carries the optional
/// store-metadata inputs (tokens, taste DNA, approved assets, products), so the
/// HTTP wrapper has one JSON shape to parse.
#[derive(Clone, Debug, Default, Deserialize)]
pub struct ReadinessInputs {
    #[serde(default)]
    pub project: Option<String>,
    #[serde(default)]
    pub checks: Vec<CheckInput>,
    #[serde(default, deserialize_with = "deserialize_strings")]
    pub notes: Vec<String>,
    #[serde(default)]
    pub tokens: Value,
    #[serde(default)]
    pub taste_dna: Value,
    #[serde(default, deserialize_with = "deserialize_values")]
    pub approved_assets: Vec<Value>,
    #[serde(default, deserialize_with = "deserialize_values")]
    pub products: Vec<Value>,
    #[serde(default)]
    pub private_test: bool,
}

fn deserialize_strings<'de, D>(d: D) -> Result<Vec<String>, D::Error>
where
    D: serde::Deserializer<'de>,
{
    let v = Value::deserialize(d)?;
    let out = match v {
        Value::String(s) => vec![s],
        Value::Array(a) => a
            .into_iter()
            .filter_map(|x| match x {
                Value::String(s) => Some(s),
                Value::Number(n) => Some(n.to_string()),
                _ => None,
            })
            .collect(),
        _ => Vec::new(),
    };
    Ok(out)
}

fn deserialize_values<'de, D>(d: D) -> Result<Vec<Value>, D::Error>
where
    D: serde::Deserializer<'de>,
{
    let v = Value::deserialize(d)?;
    Ok(match v {
        Value::Array(a) => a,
        Value::Null => Vec::new(),
        other => vec![other],
    })
}

/// Accept either the inputs object itself or an object with an inputs property.
pub fn inputs_from_json(body: &Value) -> Result<ReadinessInputs, String> {
    let src = body.get("inputs").filter(|v| v.is_object()).unwrap_or(body);
    serde_json::from_value::<ReadinessInputs>(src.clone())
        .map_err(|e| format!("invalid dashboard input: {e}"))
}

/// Collapse whitespace, strip control characters, and redact anything that looks
/// like a credential before it can reach a report, a store brief, or the UI.
fn sanitize(raw: &str) -> String {
    let flat: String = raw
        .chars()
        .map(|c| {
            if c.is_control() {
                ' '
            } else {
                c
            }
        })
        .collect();
    let words: Vec<String> = flat
        .split_whitespace()
        .map(|word| {
            let low = word.to_ascii_lowercase();
            let named = [
                "api_key",
                "apikey",
                "api-key",
                "token",
                "secret",
                "password",
                "passwd",
                "bearer",
                "authorization",
                "credential",
                "private_key",
            ]
            .iter()
            .any(|k| low.contains(k));
            if named
                || low.starts_with("sk-")
                || low.starts_with("ghp_")
                || low.starts_with("akia")
            {
                return "[redacted]".to_string();
            }
            let opaque = word
                .chars()
                .filter(|c| c.is_ascii_alphanumeric() || matches!(c, '_' | '-' | '+' | '/' | '='))
                .count();
            if word.len() >= 24
                && opaque * 10 >= word.len() * 9
                && word.chars().any(|c| c.is_ascii_digit())
            {
                "[redacted]".to_string()
            } else {
                word.to_string()
            }
        })
        .collect();
    let joined = words.join(" ");
    let chars: Vec<char> = joined.chars().collect();
    if chars.len() <= MAX_EVIDENCE_CHARS {
        joined
    } else {
        format!("{}…", chars[..MAX_EVIDENCE_CHARS].iter().collect::<String>())
    }
}

fn has_secret_material(value: &Value) -> bool {
    match value {
        Value::String(s) => {
            let collapsed = s.split_whitespace().collect::<Vec<_>>().join(" ");
            sanitize(&collapsed) != collapsed
        }
        Value::Array(a) => a.iter().any(has_secret_material),
        Value::Object(m) => m.values().any(has_secret_material),
        _ => false,
    }
}

fn first_str<'a>(v: &'a Value, path: &[&str]) -> Option<&'a str> {
    let mut cur = v;
    for key in path {
        cur = cur.get(*key)?;
    }
    cur.as_str()
}

fn cap_words(s: &str, max: usize) -> String {
    let chars: Vec<char> = s.chars().collect();
    if chars.len() <= max {
        return s.to_string();
    }
    let cut = chars[..max]
        .iter()
        .rposition(|c| c.is_whitespace())
        .unwrap_or(max);
    format!("{}…", chars[..cut].iter().collect::<String>())
}

fn capitalize(s: &str) -> String {
    let mut chars = s.chars();
    match chars.next() {
        Some(c) => c.to_uppercase().collect::<String>() + chars.as_str(),
        None => String::new(),
    }
}

#[derive(Clone, Copy)]
struct Criterion {
    id: &'static str,
    label: &'static str,
    hint: &'static str,
}

/// Fixed rubrics. Five criteria per dimension, 20 points each: the denominator
/// can never shrink when evidence is removed, and a caller cannot inject weights.
const UI_CRITERIA: [Criterion; 5] = [
    Criterion { id: "ui_copy_clear", label: "No placeholder UI copy", hint: "Remove dev-spec/placeholder strings from the ScreenGui" },
    Criterion { id: "ui_hit_targets", label: "Touch targets >=44px", hint: "Run Stage + Verify Device at 844x390 in Ship > Playtests" },
    Criterion { id: "ui_taste_match", label: "Taste DNA audit clean", hint: "Run POST /api/projects/:id/taste/audit and fix its findings" },
    Criterion { id: "ui_contrast", label: "Contrast and theme tokens", hint: "Check text contrast and Light/Dark tokens in the GUI designer" },
    Criterion { id: "ui_evidence", label: "Visual proof attached", hint: "Capture a GUI screenshot and attach it as evidence" },
];
const D3_CRITERIA: [Criterion; 5] = [
    Criterion { id: "mesh_audit", label: "Mesh audit passes", hint: "Run /api/projects/:id/blender/audit and fix blocky meshes" },
    Criterion { id: "turntable", label: "Turntable reviewed", hint: "Review the turntable contact sheets under ops/3d/turntables" },
    Criterion { id: "scene_lighting", label: "Scene lighting verified", hint: "Inspect lighting and terrain in the WebGL2 viewport" },
    Criterion { id: "asset_ids", label: "AssetIds wired", hint: "Run /api/projects/:id/assets/codegen and lock the approved images" },
    Criterion { id: "visual_evidence", label: "3D proof attached", hint: "Capture a viewport screenshot and attach it as evidence" },
];
const PLAYTEST_CRITERIA: [Criterion; 5] = [
    Criterion { id: "luau_prover", label: "Luau prover clean", hint: "Run POST /api/projects/:id/luau/typecheck and fix errors" },
    Criterion { id: "sandbox_journey", label: "Headless journey passed", hint: "Run POST /api/projects/:id/sandbox/run with the core-loop journey" },
    Criterion { id: "live_studio", label: "Live Studio playtest", hint: "Run the MOVE / ACT / HUD playtest in Ship > Playtests" },
    Criterion { id: "receipt_idempotency", label: "Receipt idempotency", hint: "Verify ProcessReceipt PurchaseId ledger in the sandbox" },
    Criterion { id: "log_health", label: "No fatal console errors", hint: "Clear fatal Luau and asset-load errors from the last run" },
];
const MONETIZATION_CRITERIA: [Criterion; 5] = [
    Criterion { id: "product_ids", label: "ProductIds parity", hint: "Run /api/projects/:id/products/codegen to sync ProductIds.luau" },
    Criterion { id: "price_approval", label: "Prices owner-approved", hint: "Approve priceApproved on each product before a public publish" },
    Criterion { id: "receipt_handler", label: "Server purchase handler", hint: "Install the monetization pack and verify ProcessReceipt" },
    Criterion { id: "retention", label: "Retention hook wired", hint: "Install the daily reward / comeback retention script" },
    Criterion { id: "store_brief", label: "Store brief reviewed", hint: "Review the generated title, description, icon and thumbnail briefs" },
];
const MARKETING_CRITERIA: [Criterion; 5] = [
    Criterion { id: "taste_dna", label: "Taste DNA captured", hint: "Run POST /api/projects/:id/taste/analyze on reference art" },
    Criterion { id: "market_research", label: "Market dossier fetched", hint: "Fetch a niche dossier in Market Taste" },
    Criterion { id: "title_description", label: "Title and copy approved", hint: "Pick a title variant and approve the short description" },
    Criterion { id: "asset_approval", label: "Store art approved", hint: "Approve the icon and at least two thumbnails" },
    Criterion { id: "publish_channel", label: "Audience decided", hint: "Decide private test vs public audience in Publish settings" },
];

fn criteria(dim: &str) -> Option<&'static [Criterion; 5]> {
    match dim {
        "ui" => Some(&UI_CRITERIA),
        "3d" => Some(&D3_CRITERIA),
        "playtest" => Some(&PLAYTEST_CRITERIA),
        "monetization" => Some(&MONETIZATION_CRITERIA),
        "marketing" => Some(&MARKETING_CRITERIA),
        _ => None,
    }
}

fn normalize_dim(raw: &str) -> Option<&'static str> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "ui" | "gui" => Some("ui"),
        "3d" | "3-d" | "three_d" | "three-d" | "mesh" | "model3d" => Some("3d"),
        "playtest" | "play" | "test" => Some("playtest"),
        "monetization" | "monetisation" | "revenue" | "shop" => Some("monetization"),
        "marketing" | "store" | "market" => Some("marketing"),
        _ => None,
    }
}

fn normalize_check_id(dim: &str, raw: &str) -> String {
    let mut key = raw.trim().to_ascii_lowercase().replace([' ', '-'], "_");
    while key.contains("__") {
        key = key.replace("__", "_");
    }
    let alias = match (dim, key.as_str()) {
        ("ui", "touch_targets") => "ui_hit_targets",
        ("ui", "placeholder" | "copy") => "ui_copy_clear",
        ("ui", "audit") => "ui_taste_match",
        ("3d", "mesh") | ("3d", "mesh_audit_report") => "mesh_audit",
        ("3d", "assets") => "asset_ids",
        ("playtest", "luau" | "typecheck") => "luau_prover",
        ("playtest", "sandbox") => "sandbox_journey",
        ("playtest", "core_loop") => "live_studio",
        ("playtest", "process_receipt") => "receipt_idempotency",
        ("playtest", "console" | "errors") => "log_health",
        ("monetization", "parity") => "product_ids",
        ("monetization", "pricing") => "price_approval",
        ("monetization", "monetization_pack") => "receipt_handler",
        ("monetization", "retention_curve") => "retention",
        ("marketing", "taste") => "taste_dna",
        ("marketing", "research") => "market_research",
        ("marketing", "description") => "title_description",
        ("marketing", "assets") => "asset_approval",
        ("marketing", "publish") | ("marketing", "audience") => "publish_channel",
        _ => return key,
    };
    alias.to_string()
}

fn aggregate<I: Iterator<Item = CheckStatus>>(statuses: I) -> CheckStatus {
    let mut pass = false;
    let mut warn = false;
    let mut block = false;
    let mut unknown = false;
    for s in statuses {
        match s {
            CheckStatus::Pass => pass = true,
            CheckStatus::Warn => warn = true,
            CheckStatus::Block => block = true,
            CheckStatus::Unknown => unknown = true,
        }
    }
    if block {
        CheckStatus::Block
    } else if warn || (pass && unknown) {
        CheckStatus::Warn
    } else if pass {
        CheckStatus::Pass
    } else {
        CheckStatus::Unknown
    }
}

fn grade_of(score: u32, status: CheckStatus) -> &'static str {
    match status {
        CheckStatus::Pass => "A",
        CheckStatus::Warn if score >= 80 => "B",
        CheckStatus::Warn if score >= 60 => "C",
        CheckStatus::Warn => "D",
        CheckStatus::Block | CheckStatus::Unknown => "F",
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct Check {
    pub id: String,
    pub label: String,
    pub status: CheckStatus,
    pub evidence: Vec<String>,
}

impl Check {
    fn new(id: &str, label: &str, status: CheckStatus, evidence: Vec<String>) -> Self {
        Check {
            id: id.to_string(),
            label: label.to_string(),
            status,
            evidence: evidence
                .into_iter()
                .map(|e| sanitize(&e))
                .filter(|e| !e.is_empty())
                .take(MAX_EVIDENCE_ITEMS)
                .collect(),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct DimensionReport {
    pub key: String,
    pub name: String,
    pub score: u32,
    pub status: CheckStatus,
    pub earned: u32,
    pub denominator: u32,
    pub passed: usize,
    pub evidence: Vec<String>,
    pub checks: Vec<Check>,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct ReadinessReport {
    pub schema: String,
    pub project: String,
    pub score: u32,
    pub grade: String,
    pub status: CheckStatus,
    pub ready: bool,
    pub earned: u32,
    pub denominator: u32,
    pub dimensions: Vec<DimensionReport>,
    pub unscored_checks: Vec<String>,
}

/// Score against the fixed 25-criterion / 500-point rubric. Adding evidence can
/// only raise a score; omitting evidence lowers it and marks it Unknown.
pub fn score_readiness(inputs: &ReadinessInputs) -> ReadinessReport {
    let mut by_dim: BTreeMap<String, BTreeMap<String, (Option<CheckStatus>, Vec<String>, Option<String>)>> =
        BTreeMap::new();
    for key in DIMENSION_KEYS {
        by_dim.insert(key.to_string(), BTreeMap::new());
    }
    let mut unscored_checks = Vec::new();
    for c in &inputs.checks {
        let Some(dim) = normalize_dim(&c.dimension) else {
            unscored_checks.push(sanitize(&format!("{}:{}", c.dimension, c.id)));
            continue;
        };
        let id = normalize_check_id(dim, &c.id);
        if !criteria(dim).is_some_and(|list| list.iter().any(|x| x.id == id)) {
            unscored_checks.push(sanitize(&format!("{dim}:{}", c.id)));
            continue;
        }
        let entry = by_dim
            .get_mut(dim)
            .expect("registry-initialized dimension map")
            .entry(id)
            .or_insert((None, Vec::new(), None));
        entry.0 = Some(match entry.0 {
            Some(prev) if prev.severity() > c.status.severity() => prev,
            _ => c.status,
        });
        if entry.2.is_none() {
            entry.2 = c.label.as_deref().map(sanitize);
        }
        for raw in &c.evidence {
            let e = sanitize(raw);
            if !e.is_empty() && !entry.1.contains(&e) && entry.1.len() < MAX_EVIDENCE_ITEMS {
                entry.1.push(e);
            }
        }
    }

    let notes: Vec<String> = inputs
        .notes
        .iter()
        .map(|n| sanitize(n))
        .filter(|n| !n.is_empty())
        .take(MAX_EVIDENCE_ITEMS)
        .collect();

    let mut dimensions: Vec<DimensionReport> = Vec::with_capacity(5);
    for (idx, key) in DIMENSION_KEYS.iter().enumerate() {
        let mut checks = Vec::with_capacity(CRITERIA_PER_DIMENSION as usize);
        let mut earned = 0u32;
        for criterion in criteria(key).expect("fixed dimension registry") {
            let (status, evidence, label) = by_dim
                .get(*key)
                .and_then(|m| m.get(criterion.id))
                .cloned()
                .map(|(status, evidence, label)| {
                    (status.unwrap_or(CheckStatus::Unknown), evidence, label)
                })
                .unwrap_or((CheckStatus::Unknown, Vec::new(), None));
            earned += status.points();
            let label_text = label.unwrap_or_else(|| criterion.label.to_string());
            checks.push(Check::new(criterion.id, &label_text, status, evidence));
        }
        let status = aggregate(checks.iter().map(|c| c.status));
        let mut evidence: Vec<String> = checks
            .iter()
            .flat_map(|c| {
                c.evidence
                    .iter()
                    .map(move |e| format!("{}: {}", c.id, e))
            })
            .collect();
        if evidence.is_empty() {
            evidence.extend(notes.iter().cloned());
        }
        dimensions.push(DimensionReport {
            key: key.to_string(),
            name: DIMENSION_NAMES[idx].to_string(),
            score: earned * 100 / DIMENSION_DENOMINATOR,
            status,
            earned,
            denominator: DIMENSION_DENOMINATOR,
            passed: checks
                .iter()
                .filter(|c| c.status == CheckStatus::Pass)
                .count(),
            evidence,
            checks,
        });
    }

    let total_earned: u32 = dimensions.iter().map(|d| d.earned).sum();
    let score = total_earned * 100 / TOTAL_DENOMINATOR;
    let status = aggregate(dimensions.iter().map(|d| d.status));
    ReadinessReport {
        schema: SCHEMA.to_string(),
        project: inputs.project.as_deref().map(sanitize).unwrap_or_default(),
        score,
        grade: grade_of(score, status).to_string(),
        status,
        ready: status == CheckStatus::Pass,
        earned: total_earned,
        denominator: TOTAL_DENOMINATOR,
        dimensions,
        unscored_checks,
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct NextAction {
    pub rank: u32,
    pub dimension: String,
    pub action_id: String,
    pub title: String,
    pub reason: String,
    pub hint: String,
    pub priority: u32,
}

/// Rank by severity (Block > Unknown > Warn), then by fixed dimension/criterion
/// order so the output is stable across runs and JSON key orders.
pub fn next_actions(report: &ReadinessReport) -> Vec<NextAction> {
    let mut rows: Vec<(u32, usize, usize, NextAction)> = Vec::new();
    for (di, d) in report.dimensions.iter().enumerate() {
        if d.status == CheckStatus::Pass {
            continue;
        }
        let list = criteria(&d.key).expect("report dimensions come from the registry");
        for (ci, c) in d.checks.iter().enumerate() {
            if c.status == CheckStatus::Pass {
                continue;
            }
            let priority = match c.status {
                CheckStatus::Block => 3,
                CheckStatus::Unknown => 2,
                CheckStatus::Warn => 1,
                CheckStatus::Pass => 0,
            };
            let criterion = &list[ci];
            rows.push((
                priority,
                di,
                ci,
                NextAction {
                    rank: 0,
                    dimension: d.name.clone(),
                    action_id: format!("{}:{}", d.key, c.id),
                    title: format!("{} — {}", d.name, criterion.label),
                    reason: format!("{} is {} ({} points earned)", c.id, c.status.as_str(), c.status.points()),
                    hint: criterion.hint.to_string(),
                    priority,
                },
            ));
        }
    }
    rows.sort_by_key(|(p, di, ci, _)| (std::cmp::Reverse(*p), *di, *ci));
    rows.into_iter()
        .enumerate()
        .map(|(i, (_, _, _, mut action))| {
            action.rank = (i + 1) as u32;
            action
        })
        .collect()
}

fn valid_hex(s: &str) -> Option<String> {
    let t = s.trim();
    if t.len() == 7
        && t.starts_with('#')
        && t[1..].chars().all(|c| c.is_ascii_hexdigit())
    {
        Some(t.to_ascii_lowercase())
    } else {
        None
    }
}

fn make_check(id: &str, label: &str, status: CheckStatus, evidence: Vec<String>) -> Check {
    Check::new(id, label, status, evidence)
}

/// Product/store consistency facts the dashboard shows as chips. A private test
/// publish requires all eight products to be off sale; anything else is a block.
pub fn product_consistency_checks(inputs: &ReadinessInputs) -> Vec<Check> {
    let products = &inputs.products;
    let count = products.len();
    let public = products
        .iter()
        .filter(|p| p.get("isForSale").and_then(Value::as_bool) == Some(true))
        .count();
    let missing_sale_state = products
        .iter()
        .filter(|p| p.get("isForSale").and_then(Value::as_bool).is_none())
        .count();
    let sale_status = if !inputs.private_test {
        CheckStatus::Unknown
    } else if public > 0 {
        CheckStatus::Block
    } else if missing_sale_state > 0 || count != 8 {
        CheckStatus::Warn
    } else {
        CheckStatus::Pass
    };

    let assets = inputs.approved_assets.len();
    let asset_status = match assets {
        0 => CheckStatus::Block,
        1 => CheckStatus::Warn,
        _ => CheckStatus::Pass,
    };
    let dna_ok = first_str(&inputs.taste_dna, &["color", "accent"]).is_some();
    let unapproved = products
        .iter()
        .filter(|p| p.get("priceApproved").and_then(Value::as_bool) != Some(true))
        .count();
    let price_status = if count == 0 {
        CheckStatus::Unknown
    } else if inputs.private_test || unapproved == 0 {
        CheckStatus::Pass
    } else {
        CheckStatus::Block
    };
    let secret_material = has_secret_material(&json!({
        "tokens": inputs.tokens,
        "dna": inputs.taste_dna,
        "products": inputs.products,
        "assets": inputs.approved_assets,
    }));

    vec![
        make_check(
            "product_count_eight",
            "8 products declared",
            if count == 8 {
                CheckStatus::Pass
            } else if count == 0 {
                CheckStatus::Block
            } else {
                CheckStatus::Warn
            },
            vec![format!("{count} product(s) in manifest")],
        ),
        make_check(
            "private_test_off_sale",
            "Private test products off sale",
            sale_status,
            vec![format!(
                "{count} product(s): {public} for sale, {missing_sale_state} unknown sale state, private_test={}",
                inputs.private_test
            )],
        ),
        make_check(
            "store_art_approved",
            "Icon + thumbnails approved",
            asset_status,
            vec![format!("{assets} approved asset(s)")],
        ),
        make_check(
            "dna_palette_present",
            "Taste DNA palette present",
            if dna_ok {
                CheckStatus::Pass
            } else {
                CheckStatus::Warn
            },
            vec![if dna_ok {
                "color.accent found in taste DNA"
            } else {
                "color.accent missing from taste DNA"
            }
            .to_string()],
        ),
        make_check(
            "prices_owner_approved",
            "Prices approved for public sale",
            price_status,
            vec![if inputs.private_test {
                format!("private test: {unapproved} unapproved price(s) do not block")
            } else {
                format!("{unapproved} product(s) awaiting priceApproved")
            }],
        ),
        make_check(
            "no_secret_material",
            "No secret in brief inputs",
            if secret_material {
                CheckStatus::Block
            } else {
                CheckStatus::Pass
            },
            vec![if secret_material {
                "redacted credential-like material in inputs"
            } else {
                "no credential-like material found"
            }
            .to_string()],
        ),
    ]
}

/// Deterministic, offline store briefs. This writes nothing, uploads nothing, and
/// never publishes — the Creator Dashboard steps remain manual.
pub fn store_metadata_brief(inputs: &ReadinessInputs) -> Value {
    let project = inputs
        .project
        .as_deref()
        .map(sanitize)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "OpenRO Game".to_string());
    let title = first_str(&inputs.tokens, &["title", "game_name", "name"])
        .map(sanitize)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| project.clone());
    let niche = first_str(&inputs.tokens, &["niche", "genre_l1", "genre"])
        .map(sanitize)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "adventure".to_string());
    let hook = first_str(&inputs.tokens, &["hook", "tagline"])
        .map(sanitize)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| format!("{niche} adventure"));
    let accent = first_str(&inputs.taste_dna, &["color", "accent"])
        .and_then(valid_hex)
        .unwrap_or_else(|| "#5b8def".to_string());
    let ink = first_str(&inputs.taste_dna, &["color", "ink"])
        .and_then(valid_hex)
        .unwrap_or_else(|| "#111318".to_string());
    let display_font = first_str(&inputs.taste_dna, &["typography", "display_font"])
        .map(sanitize)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "Geist".to_string());

    let mut title_variants: Vec<String> = Vec::new();
    for candidate in [
        title.clone(),
        format!("{}: {}", title, capitalize(&niche)),
        format!("{} — {}", title, capitalize(&hook)),
    ] {
        let v = cap_words(&candidate, 60);
        if !title_variants.contains(&v) {
            title_variants.push(v);
        }
    }
    let description_source = first_str(&inputs.tokens, &["description", "short_description"])
        .map(sanitize)
        .filter(|s| !s.is_empty());
    let short_description = cap_words(
        &description_source.unwrap_or_else(|| {
            format!(
                "{title} is a {niche} game. Learn the loop, beat the boss, and climb the leaderboard."
            )
        }),
        140,
    );

    let asset_name = |idx: usize| {
        inputs
            .approved_assets
            .get(idx)
            .and_then(|a| {
                a.get("name")
                    .or_else(|| a.get("filename"))
                    .or_else(|| a.get("path"))
            })
            .and_then(Value::as_str)
            .map(sanitize)
            .unwrap_or_default()
    };
    let thumbnails: Vec<Value> = (0..3)
        .map(|i| {
            json!({
                "slot": i + 1,
                "size": "1920x1080",
                "scene": format!("{title}: {} moment {}", capitalize(&niche), i + 1),
                "readable_at_px": 320,
                "source_asset": asset_name(i),
            })
        })
        .collect();

    json!({
        "schema": "openro.store_brief.v1",
        "project": project,
        "private_test": inputs.private_test,
        "title_variants": title_variants,
        "short_description": short_description,
        "icon_brief": {
            "size": "512x512",
            "subject": format!("single readable {niche} hero silhouette"),
            "palette": [accent, ink],
            "typeface": display_font,
            "avoid": ["small text", "busy background", "real brand logos"],
        },
        "thumbnail_briefs": thumbnails,
        "approved_asset_count": inputs.approved_assets.len(),
        "consistency": product_consistency_checks(inputs),
        "manual_steps": [
            "Upload the game icon and store thumbnails in Roblox Creator Dashboard.",
            "Confirm monetisation policy and regional pricing in Creator Dashboard.",
            "Complete the Age & Experience Guidelines questionnaire in Creator Dashboard."
        ],
    })
}

/// The only three actions the HTTP layer needs. All work happens in pure functions.
pub fn handle_dashboard_action(action: &str, body: &Value) -> Result<Value, String> {
    let inputs = inputs_from_json(body)?;
    match action.trim().to_ascii_lowercase().as_str() {
        "status" => {
            let report = score_readiness(&inputs);
            let mut out = serde_json::to_value(report).map_err(|e| e.to_string())?;
            if let Some(obj) = out.as_object_mut() {
                obj.insert("ok".into(), json!(true));
                obj.insert(
                    "consistency".into(),
                    serde_json::to_value(product_consistency_checks(&inputs))
                        .map_err(|e| e.to_string())?,
                );
                obj.insert("store".into(), store_metadata_brief(&inputs));
            }
            Ok(out)
        }
        "grade" => {
            let report = score_readiness(&inputs);
            Ok(json!({
                "ok": true,
                "schema": SCHEMA,
                "project": report.project,
                "score": report.score,
                "grade": report.grade,
                "status": report.status,
                "ready": report.ready,
                "earned": report.earned,
                "denominator": report.denominator,
                "dimensions": report.dimensions.iter().map(|d| json!({
                    "key": d.key,
                    "name": d.name,
                    "score": d.score,
                    "status": d.status,
                })).collect::<Vec<_>>(),
            }))
        }
        "next-actions" => {
            let report = score_readiness(&inputs);
            let actions = next_actions(&report);
            Ok(json!({
                "ok": true,
                "schema": SCHEMA,
                "count": actions.len(),
                "actions": actions,
                "consistency": product_consistency_checks(&inputs),
            }))
        }
        other => Err(format!(
            "unknown dashboard action '{}'; expected status, grade, or next-actions",
            sanitize(other)
        )),
    }
}
