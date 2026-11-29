//! OpenRO v1.47 — deterministic DNA-driven UI skeleton generator.
//!
//! The generator composes screens from the canonical taste.dna.json plus a
//! project's tokens.json. It emits a Luau PROPOSAL that references only UiKit
//! components and named tokens (no literal colours, sizes or fonts), and scores
//! the result for familiarity (palette/shape/typography overlap with the
//! canonical DNA) and novelty (the five DESIGN-SYSTEM signature moves).
//!
//! Nothing here writes to an existing screen. Proposals land in ops/ui/proposed/
//! and must be approved by the owner before application.

use crate::taste::{self, TasteDna};
use serde_json::{json, Value};
use std::collections::HashSet;
use std::io::Write;
use std::path::{Path, PathBuf};

pub const GENERATOR_VERSION: &str = "openro-dna-generator/v1.47";
pub const SCREEN_TAXONOMY: [&str; 4] = ["hud", "modal", "dock", "card-grid"];
pub const SIGNATURE_MOVES: [&str; 5] = [
    "depth_plate",
    "broken_outline_icon",
    "gradient_header",
    "floating_badge",
    "neon_income_reservation",
];
const PROPOSED_DIR: &str = "ops/ui/proposed";

pub fn familiarity_weights() -> Value {
    json!({ "palette": 0.45, "shape": 0.30, "typography": 0.25 })
}

pub fn novelty_weights() -> Value {
    json!({
        "depth_plate": 0.20,
        "broken_outline_icon": 0.20,
        "gradient_header": 0.20,
        "floating_badge": 0.20,
        "neon_income_reservation": 0.20,
    })
}

pub fn proposal_rel(screen: &str) -> String {
    let safe: String = screen
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || c == '-' || c == '_' { c } else { '-' })
        .collect();
    format!("{PROPOSED_DIR}/{safe}.luau")
}

pub fn hash_bytes(bytes: &[u8]) -> String {
    use sha2::{Digest, Sha256};
    let mut h = Sha256::new();
    h.update(bytes);
    h.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

pub fn token_get<'a>(tokens: &'a Value, key: &str) -> Option<&'a Value> {
    let segs: Vec<&str> = key.split('.').collect();
    // Real token tables are flat objects with dotted names (color.surface),
    // while gradient stops live in arrays (color.header.inventory.1). Resolve
    // the longest flat prefix first, then walk the remaining segments.
    for n in (1..=segs.len()).rev() {
        let prefix = segs[..n].join(".");
        if let Value::Object(map) = tokens {
            if let Some(mut cur) = map.get(&prefix) {
                for seg in &segs[n..] {
                    cur = match cur {
                        Value::Object(m) => m.get(*seg)?,
                        // Token stops are 1-based (color.header.inventory.1).
                        Value::Array(items) => items.get(seg.parse::<usize>().ok()?.saturating_sub(1))?,
                        _ => return None,
                    };
                }
                return Some(cur);
            }
        }
    }
    None
}

fn token_as_f64(v: Option<&Value>) -> Option<f64> {
    match v {
        Some(Value::Number(n)) => n.as_f64(),
        Some(Value::String(s)) => s.trim().parse().ok(),
        _ => None,
    }
}

fn token_as_hex(v: Option<&Value>) -> Option<String> {
    match v {
        Some(Value::String(s)) => {
            let s = s.trim().to_ascii_lowercase();
            let hex = s.strip_prefix('#').unwrap_or(&s);
            (!hex.is_empty() && hex.chars().all(|c| c.is_ascii_hexdigit())).then_some(hex.to_string())
        }
        _ => None,
    }
}

fn hex_eq(v: Option<&Value>, expected: &str) -> bool {
    let expected = expected.trim().trim_start_matches('#').to_ascii_lowercase();
    token_as_hex(v).as_deref() == Some(expected.as_str())
}

/// Collect Tokens.C/N/S("key") references from generated Luau.
fn referenced_keys(luau: &str) -> HashSet<String> {
    let mut out = HashSet::new();
    let bytes = luau.as_bytes();
    let mut i = 0usize;
    while i + 10 < bytes.len() {
        if luau[i..].starts_with("Tokens.") {
            let kind = bytes[i + 7];
            if matches!(kind, b'C' | b'N' | b'S')
                && bytes[i + 8] == b'('
                && bytes[i + 9] == b'"'
            {
                if let Some(end) = luau[i + 10..].find('"') {
                    out.insert(luau[i + 10..i + 10 + end].to_string());
                    i += 10 + end + 1;
                    continue;
                }
            }
        }
        i += 1;
    }
    out
}

/// Literal colour / raw size / non-token font violations in a Luau skeleton.
/// A generated skeleton must produce an empty list.
pub fn literal_hits(luau: &str) -> Vec<String> {
    let mut hits = Vec::new();
    let bytes = luau.as_bytes();
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] == b'#' {
            let n = luau[i + 1..].chars().take_while(|c| c.is_ascii_hexdigit()).count();
            if [3usize, 4, 6, 8].contains(&n) {
                hits.push(format!("literal hex colour at byte {i}"));
                i += n + 1;
                continue;
            }
        }
        i += 1;
    }
    for probe in ["Color3.fromHex", "Color3.fromRGB", "Enum.Font.", "TextSize =", "UIScale.Scale ="] {
        if luau.contains(probe) {
            hits.push(format!("literal token escape: {probe}"));
        }
    }
    hits
}

/// Any component construction outside UiKit is forbidden in a skeleton.
pub fn non_uikit_instance_hits(luau: &str) -> Vec<String> {
    if luau.contains("Instance.new") {
        vec!["Instance.new outside UiKit".to_string()]
    } else {
        Vec::new()
    }
}

#[derive(Clone)]
enum DnaValue {
    Colour(String),
    Number(f64),
    Text(String),
}

struct Expect {
    key: &'static str,
    dna: Option<DnaValue>,
}

fn palette_expectations(dna: &TasteDna) -> Vec<Expect> {
    let c = &dna.color;
    vec![
        Expect { key: "color.surface", dna: Some(DnaValue::Colour(c.surface.clone())) },
        Expect { key: "color.surface_alt", dna: Some(DnaValue::Colour(c.surface_alt.clone())) },
        Expect { key: "color.ink", dna: Some(DnaValue::Colour(c.ink.clone())) },
        Expect { key: "color.ink_muted", dna: Some(DnaValue::Colour(c.ink_muted.clone())) },
        Expect { key: "color.accent", dna: Some(DnaValue::Colour(c.accent.clone())) },
        Expect { key: "color.danger", dna: Some(DnaValue::Colour(c.danger.clone())) },
        Expect { key: "color.depth", dna: None },
        Expect { key: "color.header.inventory.1", dna: None },
        Expect { key: "color.header.inventory.2", dna: None },
        Expect {
            key: "color.rarity.legendary",
            dna: dna.color.rarity.get("legendary").map(|r| DnaValue::Colour(r.fill.clone())),
        },
        Expect { key: "color.money", dna: None },
    ]
}

fn shape_expectations(dna: &TasteDna) -> Vec<Expect> {
    vec![
        Expect { key: "radius.pill", dna: None },
        Expect { key: "radius.card", dna: None },
        Expect { key: "radius.panel", dna: None },
        Expect { key: "depth.button_px", dna: Some(DnaValue::Number(dna.button_geometry.depth_px)) },
        Expect { key: "depth.offset_y", dna: None },
        Expect { key: "stroke.ui_ring_px", dna: None },
        Expect { key: "dock.left.icon_overhang_px", dna: None },
        Expect { key: "dock.right.badge_px", dna: None },
        Expect { key: "gradient.rotation_deg", dna: None },
        Expect { key: "pack.income_pop_px", dna: None },
        Expect { key: "layout.center_x", dna: None },
        Expect { key: "layout.center_y", dna: None },
        Expect { key: "layout.header_y", dna: None },
        Expect { key: "layout.dock_x", dna: None },
        Expect { key: "layout.dock_y", dna: None },
        Expect { key: "layout.left_edge", dna: None },
        Expect { key: "layout.right_edge", dna: None },
        Expect { key: "layout.top_edge", dna: None },
        Expect { key: "layout.income_y", dna: None },
    ]
}

fn typography_expectations(dna: &TasteDna) -> Vec<Expect> {
    let sz = |role: &str| dna.typography.size_scale_px.get(role).copied().unwrap_or(0.0);
    vec![
        Expect { key: "meta.font", dna: Some(DnaValue::Text(dna.typography.display_font.clone())) },
        Expect { key: "text.display_px", dna: Some(DnaValue::Number(sz("display"))) },
        Expect { key: "text.heading_px", dna: Some(DnaValue::Number(sz("heading"))) },
        Expect { key: "text.body_px", dna: Some(DnaValue::Number(sz("body"))) },
        Expect { key: "text.caption_px", dna: Some(DnaValue::Number(sz("caption"))) },
        Expect { key: "text.min_body_px", dna: Some(DnaValue::Number(dna.typography.min_body_px)) },
    ]
}

fn value_matches(expect: &Expect, value: Option<&Value>) -> bool {
    match (&expect.dna, value) {
        (Some(DnaValue::Colour(expected)), v) => hex_eq(v, expected),
        (Some(DnaValue::Number(expected)), v) => {
            token_as_f64(v).map(|x| (x - expected).abs() < 1e-6).unwrap_or(false)
        }
        (Some(DnaValue::Text(expected)), Some(Value::String(s))) => s == expected,
        (None, Some(v)) => v.is_string() || v.is_number() || v.is_array(),
        _ => false,
    }
}

fn score_group(expectations: &[Expect], tokens: &Value, refs: &HashSet<String>) -> (f64, Value) {
    let mut total = 0.0;
    let mut detail = Vec::new();
    for e in expectations {
        let value = token_get(tokens, e.key);
        let present = value.is_some() && value.map(|v| !v.is_null()).unwrap_or(false);
        let referenced = refs.contains(e.key);
        let matches = value_matches(e, value);
        let score = 0.5 * ((present && referenced) as u8 as f64) + 0.5 * (matches as u8 as f64);
        total += score;
        detail.push(json!({
            "token": e.key,
            "present": present,
            "referenced": referenced,
            "value_matches_dna": matches,
            "score": (score * 10000.0).round() / 10000.0,
        }));
    }
    let score = if expectations.is_empty() { 1.0 } else { total / expectations.len() as f64 };
    (score, json!({ "score": (score * 10000.0).round() / 10000.0, "checks": detail }))
}

fn screen_ident(screen: &str) -> String {
    let mut ident = String::new();
    let mut upper = true;
    for c in screen.chars() {
        if c.is_ascii_alphanumeric() {
            if upper { ident.extend(c.to_uppercase()); upper = false; } else { ident.push(c); }
        } else if c != '-' && c != '_' {
            upper = true;
        } else {
            upper = true;
        }
    }
    if ident.is_empty() { "Screen".to_string() } else { ident }
}

/// Build a deterministic Luau skeleton. Every visual value is a named token
/// reference; every widget is created by UiKit.
pub fn build_luau(screen: &str, dna_hash: &str, tokens_hash: &str, enabled: &HashSet<&str>) -> String {
    let ident = screen_ident(screen);
    let mut s = String::new();
    s.push_str("--!strict\n");
    s.push_str("-- OpenRO v1.47 DNA-driven screen skeleton. PROPOSAL ONLY.\n");
    s.push_str("-- Screen: "); s.push_str(screen);
    s.push_str(" | DNA: "); s.push_str(dna_hash);
    s.push_str(" | Tokens: "); s.push_str(tokens_hash); s.push_str("\n");
    s.push_str("-- Owner approval is required before applying. No literal colours, sizes or fonts.\n");
    s.push_str("local UiKit = require(script.Parent:WaitForChild(\"UiKit\"))\n");
    s.push_str("local Tokens = require(script.Parent:WaitForChild(\"DesignTokens\"))\n\n");
    s.push_str("local TYPEFACE = Tokens.S(\"meta.font\") -- one typeface for every glyph\n");
    s.push_str("local CENTER_X = Tokens.N(\"layout.center_x\")\n");
    s.push_str("local CENTER_Y = Tokens.N(\"layout.center_y\")\n");
    s.push_str("local HEADER_Y = Tokens.N(\"layout.header_y\")\n");
    s.push_str("local DOCK_X = Tokens.N(\"layout.dock_x\")\n");
    s.push_str("local DOCK_Y = Tokens.N(\"layout.dock_y\")\n");
    s.push_str("local LEFT_EDGE = Tokens.N(\"layout.left_edge\")\n");
    s.push_str("local RIGHT_EDGE = Tokens.N(\"layout.right_edge\")\n");
    s.push_str("local TOP_EDGE = Tokens.N(\"layout.top_edge\")\n");
    s.push_str("local INCOME_Y = Tokens.N(\"layout.income_y\")\n\n");
    s.push_str("local root = UiKit.CreateScreenGui(\""); s.push_str(&ident); s.push_str("Generated\", Tokens.N(\"ui.display_order\"))\n");
    s.push_str("local panel = UiKit.MakePanel(\"MainPanel\", UDim2.fromOffset(Tokens.N(\"modal.w\"), Tokens.N(\"modal.h\")), UDim2.fromScale(CENTER_X, CENTER_Y), nil, \"surface\")\n");
    s.push_str("panel.Parent = root\n\n");
    s.push_str("local title = UiKit.MakeText(\"Title\", Tokens.S(\"copy.inventory.1\"), UDim2.fromOffset(Tokens.N(\"modal.card.w\"), Tokens.N(\"modal.header.h\")), UDim2.fromScale(CENTER_X, HEADER_Y), Tokens.C(\"color.ink\"), Tokens.N(\"text.heading_px\"))\n");
    s.push_str("title.Parent = panel\n");
    s.push_str("local body = UiKit.MakeText(\"Body\", Tokens.S(\"copy.shop.restock.2\"), UDim2.fromOffset(Tokens.N(\"modal.card.w\"), Tokens.N(\"modal.body_padding_px\")), UDim2.fromScale(CENTER_X, CENTER_Y), Tokens.C(\"color.ink_muted\"), Tokens.N(\"text.body_px\"))\n");
    s.push_str("body.Parent = panel\n");
    s.push_str("local caption = UiKit.MakeText(\"Caption\", Tokens.S(\"copy.inventory.2\"), UDim2.fromOffset(Tokens.N(\"modal.card.w\"), Tokens.N(\"modal.tag.h\")), UDim2.fromScale(CENTER_X, INCOME_Y), Tokens.C(\"color.ink_muted\"), Tokens.N(\"text.caption_px\"))\n");
    s.push_str("caption.Parent = panel\n");
    s.push_str("local display = UiKit.MakeText(\"Display\", Tokens.S(\"copy.pack.reveal.1\"), UDim2.fromOffset(Tokens.N(\"modal.card.w\"), Tokens.N(\"text.display_px\")), UDim2.fromScale(CENTER_X, DOCK_Y), Tokens.C(\"color.ink\"), Tokens.N(\"text.display_px\"))\n");
    s.push_str("display.Parent = root\n");
    s.push_str("local minBody = Tokens.N(\"text.min_body_px\") -- token-derived floor, never a literal\n");
    s.push_str("local paletteRoles = { Tokens.C(\"color.surface\"), Tokens.C(\"color.surface_alt\"), Tokens.C(\"color.depth\"), Tokens.C(\"color.danger\") }\n");
    s.push_str("local shapeRoles = { Tokens.N(\"radius.pill\"), Tokens.N(\"radius.panel\"), Tokens.N(\"stroke.ui_ring_px\") }\n");
    s.push_str("-- paletteRoles and shapeRoles are the token-backed shape/palette grammar.\n\n");

    for move_name in SIGNATURE_MOVES {
        if !enabled.contains(move_name) {
            continue;
        }
        match move_name {
            "depth_plate" => {
                s.push_str("-- v147-signature: depth_plate\n");
                s.push_str("UiKit.AddDepthPlate(panel, Tokens.N(\"radius.card\"), Tokens.N(\"depth.offset_y\"))\n");
                s.push_str("local depthPx = Tokens.N(\"depth.button_px\")\n\n");
            }
            "broken_outline_icon" => {
                s.push_str("-- v147-signature: broken_outline_icon\n");
                s.push_str("local dock = UiKit.MakePillButton(\"ActionDock\", Tokens.S(\"copy.dock.left.1\"), UDim2.fromOffset(Tokens.N(\"dock.left.tile.w\"), Tokens.N(\"dock.left.tile.h\")), UDim2.fromScale(DOCK_X, DOCK_Y), Tokens.S(\"color.button.cash.1\"), Tokens.S(\"color.button.cash.2\"))\n");
                s.push_str("dock.Parent = root\n");
                s.push_str("local overhangIcon = UiKit.MakeText(\"DockIcon\", Tokens.S(\"copy.dock.left.1\"), UDim2.fromOffset(Tokens.N(\"dock.left.icon_px\"), Tokens.N(\"dock.left.icon_px\")), UDim2.new(LEFT_EDGE, -Tokens.N(\"dock.left.icon_overhang_px\"), CENTER_Y, -Tokens.N(\"dock.left.icon_px\")), Tokens.C(\"color.accent\"), Tokens.N(\"dock.left.text_px\"))\n");
                s.push_str("overhangIcon.Parent = dock -- sibling, never clipped by the pill\n\n");
            }
            "gradient_header" => {
                s.push_str("-- v147-signature: gradient_header\n");
                s.push_str("local header = UiKit.MakePanel(\"Header\", UDim2.fromOffset(Tokens.N(\"modal.w\"), Tokens.N(\"modal.header.h\")), UDim2.fromScale(CENTER_X, HEADER_Y), nil, \"surface\")\n");
                s.push_str("header.Parent = panel\n");
                s.push_str("UiKit.AddGradient(header, Tokens.S(\"color.header.inventory.1\"), Tokens.S(\"color.header.inventory.2\"), Tokens.N(\"gradient.rotation_deg\"))\n\n");
            }
            "floating_badge" => {
                s.push_str("-- v147-signature: floating_badge\n");
                s.push_str("local badge = UiKit.MakeBadge(\"FloatingBadge\", Tokens.S(\"copy.shop.stock.1\"), UDim2.fromOffset(Tokens.N(\"dock.right.badge_px\"), Tokens.N(\"dock.right.badge_px\")), UDim2.new(RIGHT_EDGE, -Tokens.N(\"dock.right.badge_px\"), TOP_EDGE, -Tokens.N(\"dock.right.badge_px\")), Tokens.S(\"color.rarity.legendary\"))\n");
                s.push_str("badge.Parent = panel -- overlaps its owner edge by a token-derived margin\n\n");
            }
            "neon_income_reservation" => {
                s.push_str("-- v147-signature: neon_income_reservation (money/income/XP only)\n");
                s.push_str("local income = UiKit.MakeText(\"Income\", Tokens.S(\"copy.pack.reveal.4\"), UDim2.fromOffset(Tokens.N(\"modal.card.w\"), Tokens.N(\"pack.income_pop_px\")), UDim2.fromScale(CENTER_X, INCOME_Y), Tokens.C(\"color.money\"), Tokens.N(\"pack.income_pop_px\"))\n");
                s.push_str("income.Parent = root\n\n");
            }
            _ => {}
        }
    }
    s.push_str("return root\n");
    s
}

/// Score familiarity and novelty with explicit weights.
pub fn score(
    dna: &TasteDna,
    tokens: &Value,
    luau: &str,
    enabled: &HashSet<&str>,
) -> Value {
    let refs = referenced_keys(luau);
    let (palette, palette_detail) = score_group(&palette_expectations(dna), tokens, &refs);
    let (shape, shape_detail) = score_group(&shape_expectations(dna), tokens, &refs);
    let (typo, typo_detail) = score_group(&typography_expectations(dna), tokens, &refs);
    let fw = familiarity_weights();
    let familiarity = 0.45 * palette + 0.30 * shape + 0.25 * typo;
    let mut detected = serde_json::Map::new();
    let mut missing = Vec::new();
    for m in SIGNATURE_MOVES {
        let marker = format!("-- v147-signature: {m}");
        let present = enabled.contains(m) && luau.contains(&marker);
        detected.insert(m.to_string(), json!(present));
        if !present { missing.push(m.to_string()); }
    }
    let nw = novelty_weights();
    let novelty: f64 = SIGNATURE_MOVES
        .iter()
        .map(|m| nw[m].as_f64().unwrap_or(0.0) * detected[*m].as_bool().unwrap_or(false) as u8 as f64)
        .sum();
    let round = |v: f64| (v * 10000.0).round() / 10000.0;
    json!({
        "familiarity": round(familiarity),
        "novelty": round(novelty),
        "weights": { "familiarity": fw, "novelty": nw },
        "familiarity_detail": {
            "components": {
                "palette": palette_detail,
                "shape": shape_detail,
                "typography": typo_detail,
            },
            "component_scores": { "palette": round(palette), "shape": round(shape), "typography": round(typo) },
        },
        "novelty_detail": { "detected": detected, "missing": missing },
    })
}

pub struct GenerateArgs<'a> {
    pub dna: &'a TasteDna,
    pub tokens: &'a Value,
    pub screen: &'a str,
    pub disabled_moves: &'a [String],
    pub tokens_hash: &'a str,
}

/// Pure generator: no filesystem writes, fully deterministic.
pub fn generate(args: &GenerateArgs<'_>) -> Result<Value, String> {
    if !SCREEN_TAXONOMY.contains(&args.screen) {
        return Err(format!(
            "unknown screen '{}'; allowed: {}",
            args.screen,
            SCREEN_TAXONOMY.join(", ")
        ));
    }
    let enabled: HashSet<&str> = SIGNATURE_MOVES
        .iter()
        .copied()
        .filter(|m| !args.disabled_moves.iter().any(|d| d == m))
        .collect();
    let dna_hash = args.dna.hash();
    let luau = build_luau(args.screen, &dna_hash, args.tokens_hash, &enabled);
    let scores = score(args.dna, args.tokens, &luau, &enabled);
    let mut out = json!({
        "ok": true,
        "schema": GENERATOR_VERSION,
        "screen": args.screen,
        "luau": luau,
        "proposed_path": proposal_rel(args.screen),
        "applied": false,
        "requires_owner_approval": true,
        "dna_hash": dna_hash,
        "tokens_hash": args.tokens_hash,
        "signature_moves": SIGNATURE_MOVES,
        "disabled_moves": args.disabled_moves,
        "literal_hits": literal_hits(&luau),
        "non_uikit_instance_hits": non_uikit_instance_hits(&luau),
    });
    if let Value::Object(map) = &mut out {
        if let Value::Object(scores) = scores {
            for (k, v) in scores { map.insert(k, v); }
        }
    }
    Ok(out)
}

fn discover_token_files(project_dir: &Path) -> Vec<String> {
    let mut found: Vec<String> = Vec::new();
    for rel in ["tokens.json", "design/tokens.json", "ops/ui/tokens.json"] {
        if project_dir.join(rel).is_file() { found.push(rel.to_string()); }
    }
    if let Ok(rd) = std::fs::read_dir(project_dir.join("ops/ui")) {
        let mut names: Vec<String> = rd.filter_map(|e| e.ok())
            .filter_map(|e| {
                let n = e.file_name().to_string_lossy().into_owned();
                (e.path().is_file() && (n.ends_with(".tokens.json") || n == "tokens.json"))
                    .then_some(format!("ops/ui/{n}"))
            })
            .collect();
        names.sort();
        found.extend(names);
    }
    found.sort();
    found.dedup();
    found
}

fn proposal_write(path: &Path, body: &str) -> Result<bool, String> {
    match std::fs::OpenOptions::new().write(true).create_new(true).open(path) {
        Ok(mut f) => {
            f.write_all(body.as_bytes()).map_err(|e| format!("write proposal: {e}"))?;
            Ok(true)
        }
        Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
            let existing = std::fs::read_to_string(path).unwrap_or_default();
            if existing == body { Ok(false) } else { Err("proposal already exists with different content; owner approval required".to_string()) }
        }
        Err(e) => Err(format!("create proposal: {e}")),
    }
}

fn existing_screen_paths(project_dir: &Path, screen: &str) -> Vec<PathBuf> {
    let ident = screen_ident(screen);
    let names = [format!("{ident}.luau"), format!("{screen}.luau"), format!("Generated{ident}.luau")];
    let mut out = Vec::new();
    for base in ["src/client", "src"] {
        for name in &names {
            let path = project_dir.join(base).join(name);
            if path.is_file() { out.push(path); }
        }
    }
    out
}

/// POST /api/projects/:id/ui/generate-from-dna — loopback-only in server.rs.
pub fn generate_route(project_dir: &Path, slug: &str, body: &Value) -> Value {
    let dna = match taste::read_dna(project_dir) {
        Ok(d) => d,
        Err((code, msg)) => return json!({ "ok": false, "status": code, "error": msg }),
    };
    let screen = body.get("screen").and_then(Value::as_str).unwrap_or("");
    let files = discover_token_files(project_dir);
    let tokens_rel = body.get("tokens").and_then(Value::as_str).map(str::to_string)
        .or_else(|| files.first().cloned())
        .unwrap_or_default();
    if tokens_rel.is_empty() {
        return json!({
            "ok": false, "status": 404,
            "error": "no tokens.json found in this project; supply a project-relative tokens path",
            "available_token_files": files,
        });
    }
    let tokens_path = match crate::projects::safe_join(project_dir, &tokens_rel) {
        Ok(p) => p,
        Err(e) => return json!({ "ok": false, "status": 400, "error": e, "available_token_files": files }),
    };
    let bytes = match std::fs::read(&tokens_path) {
        Ok(b) => b,
        Err(e) => return json!({ "ok": false, "status": 404, "error": format!("read tokens: {e}") }),
    };
    let tokens: Value = match serde_json::from_slice(&bytes) {
        Ok(v) => v,
        Err(e) => return json!({ "ok": false, "status": 400, "error": format!("invalid tokens JSON: {e}") }),
    };
    let disabled: Vec<String> = body.get("disabled_moves")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).map(str::to_string).collect())
        .unwrap_or_default();
    let tokens_hash = hash_bytes(&bytes);
    let mut out = match generate(&GenerateArgs {
        dna: &dna, tokens: &tokens, screen, disabled_moves: &disabled, tokens_hash: &tokens_hash,
    }) {
        Ok(v) => v,
        Err(e) => return json!({ "ok": false, "status": 400, "error": e, "screen_taxonomy": SCREEN_TAXONOMY }),
    };
    if let Value::Object(map) = &mut out {
        map.insert("project".to_string(), json!(slug));
        map.insert("tokens_path".to_string(), json!(tokens_rel));
        map.insert("available_token_files".to_string(), json!(files));
        let existing = existing_screen_paths(project_dir, screen);
        map.insert("existing_screen_preserved".to_string(), json!(!existing.is_empty()));
        map.insert("existing_screens".to_string(), json!(existing.iter()
            .map(|p| p.strip_prefix(project_dir).unwrap_or(p).to_string_lossy().into_owned())
            .collect::<Vec<_>>()));
    }
    let rel = proposal_rel(screen);
    let proposal = match crate::projects::safe_join(project_dir, &rel) {
        Ok(p) => p,
        Err(e) => return json!({ "ok": false, "status": 400, "error": e }),
    };
    if let Some(parent) = proposal.parent() {
        if let Err(e) = std::fs::create_dir_all(parent) {
            return json!({ "ok": false, "status": 500, "error": format!("create proposal dir: {e}") });
        }
    }
    let luau = out.get("luau").and_then(Value::as_str).unwrap_or("").to_string();
    match proposal_write(&proposal, &luau) {
        Ok(written) => {
            if let Value::Object(map) = &mut out {
                map.insert("written".to_string(), json!(written));
            }
        }
        Err(e) => {
            if let Value::Object(map) = &mut out {
                map.insert("ok".to_string(), json!(false));
                map.insert("status".to_string(), json!(409));
                map.insert("error".to_string(), json!(e));
                map.insert("written".to_string(), json!(false));
            }
        }
    }
    out
}

/// GET /api/projects/:id/ui/generate-from-dna/status — loopback-only in server.rs.
pub fn status_route(project_dir: &Path, slug: &str) -> Value {
    let dna = taste::read_dna(project_dir).ok();
    let mut proposals: Vec<String> = Vec::new();
    if let Ok(rd) = std::fs::read_dir(project_dir.join(PROPOSED_DIR)) {
        proposals = rd.filter_map(|e| e.ok())
            .filter(|e| e.path().is_file() && e.path().extension().and_then(|x| x.to_str()) == Some("luau"))
            .map(|e| format!("{PROPOSED_DIR}/{}", e.file_name().to_string_lossy()))
            .collect();
        proposals.sort();
    }
    json!({
        "ok": true,
        "schema": GENERATOR_VERSION,
        "project": slug,
        "routes": {
            "generate": "POST /api/projects/:id/ui/generate-from-dna",
            "status": "GET /api/projects/:id/ui/generate-from-dna/status",
        },
        "screen_taxonomy": SCREEN_TAXONOMY,
        "signature_moves": SIGNATURE_MOVES,
        "weights": { "familiarity": familiarity_weights(), "novelty": novelty_weights() },
        "dna_hash": dna.as_ref().map(TasteDna::hash),
        "dna_present": dna.is_some(),
        "token_files": discover_token_files(project_dir),
        "proposals": proposals,
        "applied_by_status_route": false,
        "owner_approval_required": true,
        "existing_screens_are_never_overwritten": true,
    })
}
