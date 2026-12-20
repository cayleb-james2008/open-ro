//! v1.47 UI half: immutable canonical tokens + UI consistency / signature linter.
//! Planted-bug integration tests following the v139 taste-audit patterns.

use openro_rs::taste::audit::{audit, rule_ids};
use openro_rs::taste::dna::TasteDna;
use openro_rs::taste::{analyze_route, load_or_baseline, token_sections_hash, write_dna, TOKEN_PIN_REL};
use serde_json::{json, Value};
use std::path::PathBuf;
use std::sync::Mutex;

static SERIAL: Mutex<()> = Mutex::new(());

fn scratch(label: &str) -> PathBuf {
    let base = std::env::var("CARGO_TARGET_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(env!("CARGO_TARGET_TMPDIR")));
    let dir = base
        .join("v147-ui-system-tests")
        .join(format!("{label}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn canonical() -> TasteDna {
    let mut dna = TasteDna::baseline("v147");
    dna.typography.display_font = "FredokaOne".to_string();
    dna.typography.body_font = "FredokaOne".to_string();
    dna.color.accent = "#58F703".to_string();
    dna.button_geometry.stroke_px = 4.0;
    dna.button_geometry.stroke_color = "#000000".to_string();
    dna
}

fn write_client(dir: &PathBuf, name: &str, body: &str) {
    let client = dir.join("src/client");
    std::fs::create_dir_all(&client).unwrap();
    std::fs::write(client.join(name), body).unwrap();
}

fn v147_ids<'a>(findings: &'a [openro_rs::taste::Finding]) -> Vec<&'a str> {
    findings
        .iter()
        .filter(|f| f.rule_id == "UI.TOKENIZED" || f.rule_id == "UI.SIGNATURE")
        .map(|f| f.rule_id.as_str())
        .collect()
}

#[test]
fn v147_analyzer_blocks_unauthorised_token_rewrite() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("blocked");
    let dna = canonical();
    let before = token_sections_hash(&dna);
    write_dna(&dir, &dna).unwrap();
    std::fs::write(dir.join("spec.md"), "# reference spec\n").unwrap();

    let out = analyze_route(
        &dir,
        "v147",
        &json!({
            "references": [{ "kind": "design_doc", "path": "spec.md" }],
            "design_tokens": {
                "color": { "accent": "#0A7600" },
                "typography": { "display_font": "Gotham" },
                "model3d": { "min_triangles": 8 }
            }
        }),
    );
    assert_eq!(out["ok"], true, "{out}");
    assert_eq!(out["references_ingested"], 1, "analysis must still run");
    assert_eq!(out["token_rewrite_blocked"]["blocked"], true, "{out}");
    assert_eq!(out["token_rewrite_blocked_bool"], true);
    assert_eq!(out["token_rewrite_blocked"]["reason"], "canonical_token_guard");
    assert_eq!(out["token_rewrite_blocked"]["drift_detected"], false);

    let after = load_or_baseline(&dir, "v147");
    assert_eq!(token_sections_hash(&after), before, "tokens must be restored byte-for-byte");
    assert_eq!(after.color.accent, "#58F703");
    assert_eq!(after.typography.display_font, "FredokaOne");
    assert_eq!(after.model3d.min_triangles, dna.model3d.min_triangles);
    assert_eq!(out["token_sections_hash"], before);

    let pin: Value = serde_json::from_str(
        &std::fs::read_to_string(dir.join(TOKEN_PIN_REL)).unwrap(),
    )
    .unwrap();
    assert_eq!(pin["hash"], before);

    // A source alone or a flag alone is never enough.
    let with_source_only = analyze_route(
        &dir,
        "v147",
        &json!({"canonical_source": {"color": serde_json::to_value(&dna.color).unwrap()}}),
    );
    assert_eq!(with_source_only["token_rewrite_blocked"]["blocked"], true);
    let with_flag_only = analyze_route(&dir, "v147", &json!({"allow_token_rewrite": true}));
    assert_eq!(with_flag_only["token_rewrite_blocked"]["blocked"], true);
    assert_eq!(token_sections_hash(&load_or_baseline(&dir, "v147")), before);
}

#[test]
fn v147_explicit_flag_and_canonical_source_allow_rewrite() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("allowed");
    let old = canonical();
    write_dna(&dir, &old).unwrap();
    let mut new = canonical();
    new.color.accent = "#123456".to_string();
    new.model3d.min_triangles = 200;
    let expected_hash = token_sections_hash(&new);
    let source = json!({
        "color": new.color,
        "model3d": new.model3d,
    });

    let out = analyze_route(
        &dir,
        "v147",
        &json!({
            "allow_token_rewrite": true,
            "canonical_source": source,
            "design_tokens": { "color": { "accent": "#0A7600" } }
        }),
    );
    assert_eq!(out["ok"], true, "{out}");
    assert_eq!(out["token_rewrite_blocked"]["blocked"], false, "{out}");
    assert_eq!(out["token_rewrite_blocked_bool"], false);
    assert_eq!(out["token_rewrite_blocked"]["flag_supplied"], true);
    assert_eq!(out["token_rewrite_blocked"]["canonical_source_supplied"], true);
    let after = load_or_baseline(&dir, "v147");
    assert_eq!(after.color.accent, "#123456");
    assert_eq!(after.model3d.min_triangles, 200);
    assert_eq!(token_sections_hash(&after), expected_hash);
    let pin: Value = serde_json::from_str(
        &std::fs::read_to_string(dir.join(TOKEN_PIN_REL)).unwrap(),
    )
    .unwrap();
    assert_eq!(pin["hash"], expected_hash);
    assert_eq!(pin["reapproved"], true);
}

#[test]
fn v147_pinned_hash_detects_canonical_drift() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("drift");
    write_dna(&dir, &canonical()).unwrap();
    let stale = "0".repeat(64);
    std::fs::write(
        dir.join(TOKEN_PIN_REL),
        json!({ "version": 1, "hash": stale }).to_string(),
    )
    .unwrap();

    let out = analyze_route(&dir, "v147", &json!({}));
    assert_eq!(out["token_rewrite_blocked"]["drift_detected"], true, "{out}");
    assert_eq!(out["token_rewrite_blocked"]["pinned_hash"], stale);
    assert_eq!(out["token_rewrite_blocked"]["blocked"], true);
    let pin: Value = serde_json::from_str(
        &std::fs::read_to_string(dir.join(TOKEN_PIN_REL)).unwrap(),
    )
    .unwrap();
    assert_eq!(pin["hash"], stale, "a blocked run must not erase drift evidence");
}

#[test]
fn v147_linter_flags_literal_colour_and_raw_text_size() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("literal");
    write_client(
        &dir,
        "Bad.luau",
        r##"local frame = Instance.new("Frame")
frame.BackgroundColor3 = Color3.fromHex("#FF0000")
local label = Instance.new("TextLabel")
label.Font = Enum.Font.FredokaOne
label.TextSize = 13
"##,
    );
    let report = audit(&dir, &canonical());
    let tokenized: Vec<_> = report
        .findings
        .iter()
        .filter(|f| f.rule_id == "UI.TOKENIZED")
        .collect();
    let hex = tokenized.iter().find(|f| f.element == "#FF0000").expect("literal hex");
    assert_eq!(hex.file, "src/client/Bad.luau");
    assert_eq!(hex.line, 2);
    assert!(tokenized.iter().any(|f| f.element == "TextSize = 13"));
    assert!(report.findings.iter().any(|f| f.rule_id == "MOT.COVERAGE"));
    assert!(rule_ids().contains("UI.TOKENIZED"));
}

#[test]
fn v147_linter_flags_off_token_font() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("font");
    write_client(
        &dir,
        "BadFont.luau",
        r##"local label = Instance.new("TextLabel")
label.Font = Enum.Font.Gotham
"##,
    );
    let report = audit(&dir, &canonical());
    let off_token = report
        .findings
        .iter()
        .find(|f| f.rule_id == "UI.TOKENIZED" && f.element == "Gotham")
        .expect("off-token font must be flagged");
    assert_eq!(off_token.file, "src/client/BadFont.luau");
    assert_eq!(off_token.line, 2);
    assert!(off_token.measured.contains("FredokaOne"));
}

#[test]
fn v147_linter_flags_missing_signature_move() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("signature");
    write_client(
        &dir,
        "UiKit.luau",
        r##"local Tokens = require(script.Parent.Tokens)

function UiKit.AddTextStroke(parent, thickness)
	local stroke = Instance.new("UIStroke")
	stroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Contextual
	stroke.Thickness = thickness or 3
end

function UiKit.StyleLabel(label)
	label.Font = Enum.Font.FredokaOne
	UiKit.AddTextStroke(label, 3)
end

function UiKit.AddDepthPlate(parent)
	local plate = Instance.new("Frame")
	plate.BackgroundColor3 = Tokens.depth
end
"##,
    );
    let report = audit(&dir, &canonical());
    let signatures: Vec<_> = report
        .findings
        .iter()
        .filter(|f| f.rule_id == "UI.SIGNATURE")
        .collect();
    let missing_button = signatures
        .iter()
        .find(|f| f.element == "button_stroke_4px")
        .expect("missing 4px button stroke must be flagged");
    assert_eq!(missing_button.file, "src/client/UiKit.luau");
    assert!(signatures.iter().all(|f| f.element != "label_stroke_3px"));
    assert!(signatures.iter().all(|f| f.element != "depth_plate"));
    assert!(signatures.iter().all(|f| f.element != "single_font_face"));
}

#[test]
fn v147_clean_project_passes() {
    let _g = SERIAL.lock().unwrap_or_else(|e| e.into_inner());
    let dir = scratch("clean");
    write_client(
        &dir,
        "Tokens.luau",
        r##"return {
	accent = "#58F703",
	ink = "#FFFFFF",
	depth = "#08080A",
	body_px = 20,
}
"##,
    );
    write_client(
        &dir,
        "UiKit.luau",
        r##"local TweenService = game:GetService("TweenService")
local Tokens = require(script.Parent.Tokens)

function UiKit.AddTextStroke(parent, thickness)
	local stroke = Instance.new("UIStroke")
	stroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Contextual
	stroke.Thickness = thickness or 3
	stroke.Color = Tokens.ink
end

function UiKit.AddStroke(parent, thickness)
	local stroke = Instance.new("UIStroke")
	stroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Border
	stroke.Thickness = thickness or 4
	stroke.Color = Tokens.ink
end

function UiKit.AddDepthPlate(parent)
	local plate = Instance.new("Frame")
	plate.BackgroundColor3 = Tokens.depth
end

function UiKit.StyleLabel(label)
	label.Font = Enum.Font.FredokaOne
	UiKit.AddTextStroke(label, 3)
	local tween = TweenService:Create(label, TweenInfo.new(0.12), {})
	tween:Play()
end
"##,
    );

    let report = audit(&dir, &canonical());
    assert!(v147_ids(&report.findings).is_empty(), "{:?}", report.findings);
    assert!(report.passed(), "{:?}", report.findings);
}
