//! Taste Compliance Auditor.
//!
//! Scores a project's client UI and 3D assets against a [`TasteDna`] document and
//! emits **file-level, actionable defects** (never generic praise). Every finding
//! names the rule, the file, the line, what was measured, what was expected and a
//! concrete fix.
//!
//! Rule namespace:
//! TXT.FIT TXT.LEGIBLE TXT.CONSTRAINT UI.STROKE UI.GRADIENT UI.RADIUS
//! UI.DEPTH UI.CONTRAST MOT.COVERAGE MOT.TWEEN LAY.ZINDEX LAY.INSET
//! MOD.SILHOUETTE MOD.BEVEL MOD.MATERIAL MOD.RESOLUTION
//! UI.TOKENIZED UI.SIGNATURE (v1.47; add-only)
//!
//! v1.47 exception syntax: a line (or the line above it) carrying
//! "-- openro-allow: UI.TOKENIZED" / "-- openro-allow: UI.SIGNATURE"
//! (or "all") opts that line/file out of the new consistency rules.

use crate::taste::dna::TasteDna;
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;

/// Severity of a finding.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Severity {
    Info,
    Warn,
    Block,
}

impl Severity {
    pub fn as_str(&self) -> &'static str {
        match self {
            Severity::Info => "info",
            Severity::Warn => "warn",
            Severity::Block => "block",
        }
    }
}

/// One concrete defect.
#[derive(Clone, Debug)]
pub struct Finding {
    pub rule_id: String,
    pub severity: Severity,
    pub file: String,
    pub line: usize,
    pub element: String,
    pub measured: String,
    pub expected: String,
    pub fix_hint: String,
}

impl Finding {
    pub fn to_json(&self) -> Value {
        json!({
            "rule_id": self.rule_id,
            "severity": self.severity.as_str(),
            "file": self.file,
            "line": self.line,
            "element": self.element,
            "measured": self.measured,
            "expected": self.expected,
            "fix_hint": self.fix_hint,
        })
    }
}

/// Aggregate audit report.
#[derive(Clone, Debug, Default)]
pub struct AuditReport {
    pub findings: Vec<Finding>,
    pub files_scanned: usize,
    pub instances_scanned: usize,
    pub buttons_scanned: usize,
    pub animated_files: usize,
    pub score: f64,
    pub by_category: BTreeMap<String, Value>,
}

impl AuditReport {
    pub fn blocks(&self) -> usize {
        self.findings.iter().filter(|f| f.severity == Severity::Block).count()
    }
    pub fn warnings(&self) -> usize {
        self.findings.iter().filter(|f| f.severity == Severity::Warn).count()
    }
    pub fn passed(&self) -> bool {
        self.blocks() == 0
    }
    pub fn to_json(&self) -> Value {
        json!({
            "ok": self.passed(),
            "passed": self.passed(),
            "score": self.score,
            "blocks": self.blocks(),
            "warnings": self.warnings(),
            "files_scanned": self.files_scanned,
            "instances_scanned": self.instances_scanned,
            "buttons_scanned": self.buttons_scanned,
            "animated_files": self.animated_files,
            "by_category": self.by_category,
            "findings": self.findings.iter().map(|f| f.to_json()).collect::<Vec<_>>(),
        })
    }
}

// ---------------------------------------------------------------------------
// Luau instance extraction
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
pub struct LuauInstance {
    pub var: String,
    pub kind: String,
    pub line: usize,
    pub props: BTreeMap<String, String>,
}

impl LuauInstance {
    pub fn prop(&self, key: &str) -> Option<&String> {
        self.props.get(key)
    }
    pub fn num(&self, key: &str) -> Option<f64> {
        self.props.get(key).and_then(|v| parse_number(v))
    }
    pub fn text(&self, key: &str) -> Option<String> {
        self.props.get(key).and_then(|v| parse_string(v))
    }
}

/// Extract `Instance.new(...)` records with their assigned properties.
pub fn extract_instances(source: &str) -> Vec<LuauInstance> {
    let lines: Vec<&str> = source.lines().collect();
    let mut locals: BTreeMap<String, String> = BTreeMap::new();
    for l in &lines {
        let t = l.trim();
        if let Some(rest) = t.strip_prefix("local ") {
            if let Some((name, expr)) = rest.split_once('=') {
                let name = name.trim();
                if !name.is_empty() && !name.contains(' ') && !name.contains(',') {
                    locals.insert(name.to_string(), expr.trim().to_string());
                }
            }
        }
    }

    // Factory-built widgets (e.g. `local b = UiKit.MakeButton("Buy", "BUY", size, ...)`)
    // are just as real as direct `Instance.new` calls. Collect them first so the
    // downstream sizing / text-fit / stroke / gradient / motion rules see them.
    let mut out: Vec<LuauInstance> = extract_factory_instances(source);
    let mut i = 0usize;
    while i < lines.len() {
        let t = lines[i].trim();
        if let Some((var, kind)) = parse_instance_new(t) {
            let mut inst = LuauInstance {
                var: var.clone(),
                kind: kind.clone(),
                line: i + 1,
                props: BTreeMap::new(),
            };
            let mut j = i + 1;
            while j < lines.len() {
                let l = lines[j].trim();
                if l.is_empty() {
                    j += 1;
                    continue;
                }
                if let Some((prop, value)) = parse_prop_assign(l, &var) {
                    let mut value = value;
                    // Multi-line table value: keep consuming until braces balance.
                    let mut depth = brace_depth(&value);
                    let mut k = j + 1;
                    while depth > 0 && k < lines.len() {
                        value.push(' ');
                        value.push_str(lines[k].trim());
                        depth += brace_depth(lines[k]);
                        k += 1;
                    }
                    // Resolve local identifier references inside the expression
                    // (e.g. `UDim2.new(0, w, 0, 44)` where `local w = 140`).
                    value = resolve_local_idents(&value, &locals);
                    inst.props.insert(prop.to_ascii_lowercase(), value);
                    j = k;
                    continue;
                }
                break;
            }
            out.push(inst);
            i = j.max(i + 1);
            continue;
        }
        i += 1;
    }
    out
}

/// Replace standalone identifiers in an expression with their local values.
fn resolve_local_idents(text: &str, locals: &BTreeMap<String, String>) -> String {
    if locals.is_empty() {
        return text.to_string();
    }
    let chars: Vec<char> = text.chars().collect();
    let mut out = String::with_capacity(text.len());
    let mut i = 0usize;
    while i < chars.len() {
        let c = chars[i];
        if c.is_ascii_alphabetic() || c == '_' {
            let start = i;
            while i < chars.len() && (chars[i].is_ascii_alphanumeric() || chars[i] == '_') {
                i += 1;
            }
            let word: String = chars[start..i].iter().collect();
            if let Some(v) = locals.get(&word) {
                out.push_str(v);
            } else {
                out.push_str(&word);
            }
        } else {
            out.push(c);
            i += 1;
        }
    }
    out
}

fn brace_depth(s: &str) -> i32 {
    let mut d = 0i32;
    for c in s.chars() {
        if c == '{' {
            d += 1;
        } else if c == '}' {
            d -= 1;
        }
    }
    d
}

fn parse_instance_new(line: &str) -> Option<(String, String)> {
    let idx = line.find("Instance.new(")?;
    let before = &line[..idx];
    let var = before
        .rsplit("local ")
        .next()
        .unwrap_or("")
        .split('=')
        .next()
        .unwrap_or("")
        .trim()
        .to_string();
    if var.is_empty() || var.contains(' ') {
        return None;
    }
    let after = &line[idx + "Instance.new(".len()..];
    let rest = after.strip_prefix('"')?;
    let end = rest.find('"')?;
    let kind = rest[..end].to_string();
    if kind.is_empty() {
        return None;
    }
    Some((var, kind))
}

/// Map a factory function name to the widget class it constructs.
fn factory_kind(factory: &str) -> Option<&'static str> {
    match factory {
        "MakeButton" | "MakeImageButton" | "MakePrimaryButton" | "MakeCTAButton"
        | "MakeDangerButton" => Some("TextButton"),
        "MakeText" | "MakeLabel" | "MakeTextLabel" => Some("TextLabel"),
        "MakePanel" | "MakeFrame" | "MakeCard" => Some("Frame"),
        "MakeScroll" | "MakeScrollingFrame" => Some("ScrollingFrame"),
        "MakeImage" => Some("ImageLabel"),
        _ if factory.starts_with("MakeButton") => Some("TextButton"),
        _ if factory.starts_with("MakePanel") => Some("Frame"),
        _ if factory.starts_with("MakeText") => Some("TextLabel"),
        _ => None,
    }
}

/// Depth of `(`, `[`, `{` in a string, quote-aware. Used to find the end of a
/// multi-line factory call argument list.
fn paren_depth(s: &str) -> i32 {
    let mut d = 0i32;
    let mut quote: Option<char> = None;
    let mut escaped = false;
    for c in s.chars() {
        if escaped {
            escaped = false;
            continue;
        }
        if let Some(q) = quote {
            if c == '\\' {
                escaped = true;
            } else if c == q {
                quote = None;
            }
            continue;
        }
        match c {
            '"' | '\'' => quote = Some(c),
            '(' | '[' | '{' => d += 1,
            ')' | ']' | '}' => d -= 1,
            _ => {}
        }
    }
    d
}

/// Split a call's argument list on top-level commas (quote- and nesting-aware).
/// Stops at the first top-level `)`, which closes the call.
fn split_top_level_args(s: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut cur = String::new();
    let mut depth = 0i32;
    let mut quote: Option<char> = None;
    let mut escaped = false;
    for c in s.chars() {
        if escaped {
            cur.push(c);
            escaped = false;
            continue;
        }
        if let Some(q) = quote {
            cur.push(c);
            if c == '\\' {
                escaped = true;
            } else if c == q {
                quote = None;
            }
            continue;
        }
        match c {
            '"' | '\'' => {
                quote = Some(c);
                cur.push(c);
            }
            '(' | '[' | '{' => {
                depth += 1;
                cur.push(c);
            }
            ')' if depth == 0 => break,
            ')' | ']' | '}' => {
                depth -= 1;
                cur.push(c);
            }
            ',' if depth == 0 => out.push(std::mem::take(&mut cur)),
            _ => cur.push(c),
        }
    }
    if !cur.trim().is_empty() {
        out.push(cur);
    }
    out
}

/// Recognise `<var> = Module.MakeX(` (or a bare `Module.MakeX(`) on one line.
/// Returns (var, factory name, text after the opening `(`).
fn factory_call_head(line: &str) -> Option<(String, String, String)> {
    let trimmed = line.trim();
    let (var, mut expr) = if let Some(rest) = trimmed.strip_prefix("local ") {
        let (name, rhs) = rest.split_once('=')?;
        (name.trim().to_string(), rhs.trim())
    } else {
        (String::new(), trimmed)
    };
    if let Some(r) = expr.strip_prefix("return ") {
        expr = r.trim();
    }
    let open = expr.find('(')?;
    let callee = expr[..open].trim();
    // A function *definition* (`function UiKit.MakeButton(`) is not a call site.
    if callee.chars().any(|c| c.is_whitespace()) {
        return None;
    }
    let (module, factory) = callee.rsplit_once('.')?;
    if module.is_empty()
        || !module.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
        || !factory.starts_with("Make")
    {
        return None;
    }
    Some((var, factory.to_string(), expr[open + 1..].to_string()))
}

/// Extract widgets built through factory helpers such as `UiKit.MakeButton`.
/// The name is arg 0; the size is the first `UDim2` argument and the label is the
/// first quoted string after the name, so this works regardless of arg order.
fn extract_factory_instances(source: &str) -> Vec<LuauInstance> {
    let lines: Vec<&str> = source.lines().collect();
    let mut out = Vec::new();
    for (i, line) in lines.iter().enumerate() {
        let Some((var, factory, first)) = factory_call_head(line) else {
            continue;
        };
        let Some(kind) = factory_kind(&factory) else {
            continue;
        };
        let mut args_text = first;
        // `first` is the text *after* the opening `(`, so start the depth at 1
        // for that call and consume subsequent lines until it closes.
        let mut depth = 1 + paren_depth(&args_text);
        let mut k = i + 1;
        while depth > 0 && k < lines.len() {
            args_text.push(' ');
            args_text.push_str(lines[k].trim());
            depth += paren_depth(lines[k]);
            k += 1;
        }
        let args = split_top_level_args(&args_text);
        let mut props: BTreeMap<String, String> = BTreeMap::new();
        for (idx, a) in args.iter().enumerate().skip(1) {
            if !props.contains_key("size") && parse_udim2(a).is_some() {
                props.insert("size".to_string(), a.trim().to_string());
            }
            // Only arg 1 is the label; later quoted args are slice/colour keys.
            if idx == 1 && parse_string(a).is_some() {
                // Keep the quoted literal, matching direct `Instance.new` props,
                // so `LuauInstance::text()` parses it the same way.
                props.insert("text".to_string(), a.trim().to_string());
            }
        }
        let var = if var.is_empty() {
            format!("__factory{}", i + 1)
        } else {
            var
        };
        // Mark factory-built instances so craft checks can attribute stroke,
        // corner radius and gradient to the factory DEFINITION rather than
        // faulting every call site for craft applied inside the helper.
        props.insert("__factory".to_string(), factory.clone());
        out.push(LuauInstance {
            var,
            kind: kind.to_string(),
            line: i + 1,
            props,
        });
    }
    out
}

fn parse_prop_assign(line: &str, var: &str) -> Option<(String, String)> {
    let prefix = format!("{var}.");
    if !line.starts_with(&prefix) {
        return None;
    }
    let rest = &line[prefix.len()..];
    let (prop, value) = rest.split_once('=')?;
    let prop = prop.trim();
    if prop.is_empty() || prop.contains(' ') {
        return None;
    }
    Some((prop.to_string(), value.trim().to_string()))
}

/// Parse a Lua number literal (possibly negative).
pub fn parse_number(text: &str) -> Option<f64> {
    let t = text.trim().trim_end_matches(',');
    let t = t.split_whitespace().next().unwrap_or(t);
    t.parse::<f64>().ok()
}

/// Parse a quoted Lua string literal.
pub fn parse_string(text: &str) -> Option<String> {
    let t = text.trim();
    if let Some(rest) = t.strip_prefix("[[") {
        return rest.split("]]").next().map(|s| s.to_string());
    }
    for q in ['"', '\''] {
        if t.starts_with(q) {
            if let Some(end) = t[1..].find(q) {
                return Some(t[1..1 + end].to_string());
            }
        }
    }
    None
}

/// Parse a `UDim2` into (scale_x, offset_x, scale_y, offset_y).
pub fn parse_udim2(text: &str) -> Option<(f64, f64, f64, f64)> {
    let t = text.trim();
    if let Some(inner) = between(t, "UDim2.new(", ")") {
        let nums: Vec<f64> = inner
            .split(',')
            .filter_map(|p| parse_number(p))
            .collect();
        if nums.len() >= 4 {
            return Some((nums[0], nums[1], nums[2], nums[3]));
        }
        return None;
    }
    if let Some(inner) = between(t, "UDim2.fromOffset(", ")") {
        let nums: Vec<f64> = inner.split(',').filter_map(|p| parse_number(p)).collect();
        if nums.len() >= 2 {
            return Some((0.0, nums[0], 0.0, nums[1]));
        }
        return None;
    }
    if let Some(inner) = between(t, "UDim2.fromScale(", ")") {
        let nums: Vec<f64> = inner.split(',').filter_map(|p| parse_number(p)).collect();
        if nums.len() >= 2 {
            return Some((nums[0], 0.0, nums[1], 0.0));
        }
    }
    None
}

fn between(s: &str, open: &str, close: &str) -> Option<String> {
    let i = s.find(open)? + open.len();
    let j = s[i..].find(close)? + i;
    Some(s[i..j].to_string())
}

// ---------------------------------------------------------------------------
// Viewport scale model
// ---------------------------------------------------------------------------

/// Viewports the auditor checks against.
pub const VIEWPORTS: [(&str, u32, u32); 4] = [
    ("1920x1080", 1920, 1080),
    ("1280x720", 1280, 720),
    ("844x390", 844, 390),
    ("390x844", 390, 844),
];

/// The documented scale model:
/// * an explicit `UIScale.Scale` in the project multiplies everything;
/// * a project using `ScreenInsets.CoreUISafeInsets` / `IgnoreGuiInset = true`
///   gets no automatic engine scaling (authored px == screen px);
/// * otherwise Roblox's automatic scaling is approximated by
///   `min(1, viewport_short_edge / reference_short_edge)`.
#[derive(Clone, Copy, Debug)]
pub struct ScaleModel {
    pub project_uiscale: Option<f64>,
    pub no_auto_scale: bool,
    pub reference_short_edge: u32,
}

impl ScaleModel {
    pub fn effective(&self, w: u32, h: u32) -> f64 {
        if let Some(p) = self.project_uiscale {
            return p;
        }
        if self.no_auto_scale {
            return 1.0;
        }
        let short = w.min(h) as f64;
        let ref_short = self.reference_short_edge.max(1) as f64;
        (short / ref_short).min(1.0)
    }
}

// ---------------------------------------------------------------------------
// Auditor
// ---------------------------------------------------------------------------

/// Audit a project directory against a DNA document.
pub fn audit(project_dir: &Path, dna: &TasteDna) -> AuditReport {
    let mut report = AuditReport::default();
    let src_dir = project_dir.join("src");
    let mut files: Vec<std::path::PathBuf> = Vec::new();
    collect_luau(&src_dir, &mut files, 0);

    let mut file_texts: BTreeMap<String, String> = BTreeMap::new();
    for f in &files {
        if let Ok(t) = std::fs::read_to_string(f) {
            let rel = f
                .strip_prefix(project_dir)
                .unwrap_or(f)
                .to_string_lossy()
                .replace('\\', "/");
            file_texts.insert(rel, t);
        }
    }
    report.files_scanned = file_texts.len();

    // Project-level scale model.
    let (project_uiscale, no_auto_scale) = detect_scale_model(&file_texts);
    let model = ScaleModel {
        project_uiscale,
        no_auto_scale,
        reference_short_edge: dna.scale.reference_viewport[0].min(dna.scale.reference_viewport[1]),
    };

    // v1.39.1: motion is often centralised. A factory (`UiKit.MakeButton`)
    // wires hover/press through a shared helper (`UiMotion`), so the call-site
    // file legitimately has TweenService motion without spelling the token.
    // Only credit delegation when the project actually contains such a helper.
    let project_has_central_motion = file_texts
        .values()
        .any(|t| t.contains("TweenService") && t.contains("WireButton"));
    // Craft applied inside factory helpers lives in the definition file, not in
    // each call site. Keep that text so factory-built widgets are judged by it.
    let factory_def_text = file_texts
        .values()
        .filter(|t| t.contains("function ") && t.contains("MakeButton"))
        .cloned()
        .collect::<Vec<_>>()
        .join("\n");

    // --- Per-file, per-instance rules ---------------------------------------
    for (rel, text) in &file_texts {
        let instances = extract_instances(text);
        report.instances_scanned += instances.len();
        // Credit motion that is delegated to a real central helper/factory.
        let delegates_motion = project_has_central_motion
            && (text.contains("UiMotion.")
                || text.contains("MakeButton(")
                || text.contains("MakePanel(")
                || text.contains("MakeText("));
        let file_has_tween = text.contains("TweenService") || delegates_motion;
        let file_has_play = text.contains(":Play()") || text.contains(":Play(") || delegates_motion;
        let file_has_mouse = text.contains("MouseEnter")
            || text.contains("MouseButton1Down")
            || text.contains("MouseButton1Up")
            || text.contains("Activated")
            || delegates_motion;
        let mut file_findings: Vec<Finding> = Vec::new();

        for inst in &instances {
            if inst.kind == "TextButton" || inst.kind == "ImageButton" {
                report.buttons_scanned += 1;
            }
            let is_text = inst.kind == "TextButton" || inst.kind == "TextLabel";
            let is_button = inst.kind == "TextButton" || inst.kind == "ImageButton";

            // TXT.FIT — text must fit inside the padded interior.
            if is_text {
                if let Some((_sx, ox, sy, _oy)) = inst.prop("size").and_then(|v| parse_udim2(v)) {
                    let text = inst.text("text").unwrap_or_default();
                    let text_size = inst.num("textsize").unwrap_or(16.0);
                    let scaled = inst
                        .prop("textscaled")
                        .map(|v| v.eq_ignore_ascii_case("true"))
                        .unwrap_or(false);
                    let has_constraint = inst.prop("uipadding").is_some()
                        || text.contains("UITextSizeConstraint")
                        || file_texts
                            .get(rel)
                            .map(|t| t.contains("UITextSizeConstraint"))
                            .unwrap_or(false);
                    if scaled && !has_constraint {
                        file_findings.push(Finding {
                            rule_id: "TXT.CONSTRAINT".to_string(),
                            severity: Severity::Block,
                            file: rel.clone(),
                            line: inst.line,
                            element: format!("{}.{}", inst.var, inst.kind),
                            measured: "TextScaled = true without a UITextSizeConstraint".to_string(),
                            expected: "UITextSizeConstraint with MinTextSize >= 12".to_string(),
                            fix_hint: "Add a UITextSizeConstraint (MaxTextSize 36, MinTextSize 12) so the label shrinks instead of clipping.".to_string(),
                        });
                    }
                    if !text.trim().is_empty() && !scaled && ox > 0.0 && sy == 0.0 {
                        let pad_l = inst.num("uipadding_absoluteleft").unwrap_or(0.0);
                        let pad_r = inst.num("uipadding_absoluteright").unwrap_or(0.0);
                        let pad_l = if pad_l > 0.0 {
                            pad_l
                        } else {
                            ox * dna.button_geometry.padding.left_ratio
                        };
                        let pad_r = if pad_r > 0.0 {
                            pad_r
                        } else {
                            ox * dna.button_geometry.padding.right_ratio
                        };
                        let interior = (ox - pad_l - pad_r).max(0.0);
                        let factor = if text.chars().all(|c| !c.is_lowercase()) && text.chars().any(|c| c.is_alphabetic()) {
                            0.62
                        } else {
                            0.55
                        };
                        let est = text.chars().count() as f64 * text_size * factor;
                        let max_allowed = interior * (1.0 - dna.button_geometry.text_slack_ratio);
                        if interior <= 0.0 {
                            file_findings.push(Finding {
                                rule_id: "TXT.FIT".to_string(),
                                severity: Severity::Block,
                                file: rel.clone(),
                                line: inst.line,
                                element: format!("{}.{}", inst.var, inst.kind),
                                measured: format!("interior width {:.1}px after padding", interior),
                                expected: "interior width > 0".to_string(),
                                fix_hint: "The label's padding consumes its whole width; reduce UIPadding or widen the element.".to_string(),
                            });
                        } else if est > max_allowed {
                            let overflow = (est - max_allowed).max(0.0);
                            let ratio = est / interior.max(1.0);
                            file_findings.push(Finding {
                                rule_id: "TXT.FIT".to_string(),
                                severity: if ratio > 1.0 { Severity::Block } else { Severity::Warn },
                                file: rel.clone(),
                                line: inst.line,
                                element: format!("{}.{}", inst.var, inst.kind),
                                measured: format!(
                                    "text '{}' needs ~{:.0}px, interior is {:.0}px (overflow {:.0}px, {:.0}% of interior)",
                                    text, est, interior, overflow, ratio * 100.0
                                ),
                                expected: format!(
                                    "text <= {:.0}px (interior {:.0}px minus {:.0}% slack)",
                                    max_allowed,
                                    interior,
                                    dna.button_geometry.text_slack_ratio * 100.0
                                ),
                                fix_hint: format!(
                                    "Widen the element to >= {:.0}px, shorten the label to <= {} chars, or enable TextScaled with a UITextSizeConstraint.",
                                    est / (1.0 - dna.button_geometry.text_slack_ratio).max(0.05),
                                    ((interior * (1.0 - dna.button_geometry.text_slack_ratio)) / (text_size * factor)).floor().max(1.0) as usize
                                ),
                            });
                        }
                    }
                }
            }

            // TXT.LEGIBLE — on-screen size at each viewport.
            if is_button || is_text {
                if let Some((sx, ox, sy, oy)) = inst.prop("size").and_then(|v| parse_udim2(v)) {
                    let authored_h = oy;
                    let authored_w = ox;
                    let mut worst: Option<(String, f64, f64)> = None;
                    for (name, w, h) in VIEWPORTS.iter() {
                        let s = model.effective(*w, *h);
                        let oh = authored_h * s;
                        let ow = authored_w * s;
                        let floor = if is_button {
                            dna.scale.min_hit_px
                        } else {
                            dna.scale.min_visual_px
                        };
                        if oh < floor || ow < floor {
                            let deficit = floor - oh.min(ow);
                            if worst
                                .as_ref()
                                .map(|(_, _, d)| deficit > *d)
                                .unwrap_or(true)
                            {
                                worst = Some((name.to_string(), oh, ow));
                            }
                        }
                    }
                    // A scale-driven size has no authored pixel width/height to
                    // measure from source; only offset-based sizes are checkable.
                    if let Some((vp, oh, ow)) =
                        worst.filter(|_| sx.abs() < 1e-6 && sy.abs() < 1e-6)
                    {
                        let floor = if is_button {
                            dna.scale.min_hit_px
                        } else {
                            dna.scale.min_visual_px
                        };
                        file_findings.push(Finding {
                            rule_id: "TXT.LEGIBLE".to_string(),
                            severity: Severity::Warn,
                            file: rel.clone(),
                            line: inst.line,
                            element: format!("{}.{}", inst.var, inst.kind),
                            measured: format!(
                                "authored {:.0}x{:.0}px renders {:.0}x{:.0}px at {}",
                                authored_w, authored_h, ow, oh, vp
                            ),
                            expected: format!("on-screen size >= {:.0}px", floor),
                            fix_hint: format!(
                                "Author this control at >= {:.0}x{:.0}px, or set a UIScale of {:.2} for small viewports (recommended: {}).",
                                (floor / model.effective(1920, 1080).max(0.01)).ceil(),
                                (floor / model.effective(1920, 1080).max(0.01)).ceil(),
                                (floor / model.effective(844, 390).max(0.01)).min(4.0),
                                dna.scale
                                    .uiscale_by_viewport
                                    .get("844x390")
                                    .map(|v| format!("UIScale.Scale = {v}"))
                                    .unwrap_or_else(|| "UIScale.Scale = 1".to_string())
                            ),
                        });
                    }
                }
            }

            // UI.RADIUS — corner radius must be chunky, not square.
            if is_button {
                let radius = inst.num("uicorner").unwrap_or(0.0);
                let (_, _, _, oy) = inst
                    .prop("size")
                    .and_then(|v| parse_udim2(v))
                    .unwrap_or((0.0, 0.0, 0.0, 0.0));
                if oy > 0.0 {
                    let min_radius = dna.button_geometry.corner_radius_ratio * oy.min(120.0);
                    let factory_rounded = craft_has(inst, text, &factory_def_text, "AddCorner");
                    if !factory_rounded && radius + 0.5 < min_radius {
                        file_findings.push(Finding {
                            rule_id: "UI.RADIUS".to_string(),
                            severity: Severity::Warn,
                            file: rel.clone(),
                            line: inst.line,
                            element: format!("{}.{}", inst.var, inst.kind),
                            measured: format!("UICorner Radius = {radius}"),
                            expected: format!(">= {:.0}px (ratio {:.2} of height)", min_radius, dna.button_geometry.corner_radius_ratio),
                            fix_hint: "Chunky rounded corners are the reference signature: raise the UICorner radius.".to_string(),
                        });
                    }
                }
            }

            // UI.STROKE — crisp dark outline.
            if is_button && !craft_has(inst, text, &factory_def_text, "UIStroke") {
                file_findings.push(Finding {
                    rule_id: "UI.STROKE".to_string(),
                    severity: Severity::Warn,
                    file: rel.clone(),
                    line: inst.line,
                    element: format!("{}.{}", inst.var, inst.kind),
                    measured: "no UIStroke on this button".to_string(),
                    expected: format!("UIStroke thickness ~{:.1}px", dna.button_geometry.stroke_px),
                    fix_hint: "Add a UIStroke child with the DNA stroke colour and thickness.".to_string(),
                });
            }

            // UI.GRADIENT — glossy top-half highlight.
            if is_button && dna.button_geometry.gradient.enabled {
                let has_grad = craft_has(inst, text, &factory_def_text, "UIGradient");
                if !has_grad {
                    file_findings.push(Finding {
                        rule_id: "UI.GRADIENT".to_string(),
                        severity: Severity::Info,
                        file: rel.clone(),
                        line: inst.line,
                        element: format!("{}.{}", inst.var, inst.kind),
                        measured: "no UIGradient in this file".to_string(),
                        expected: "UIGradient top-highlight band".to_string(),
                        fix_hint: "Add a UIGradient with the DNA top/bottom stops at the DNA rotation.".to_string(),
                    });
                }
            }
        }

        // MOT.COVERAGE — file-level motion coverage.
        if has_ui_instances(&instances) && is_ui_craft_file(rel, text) {
            let class = classify_file(rel);
            let required: Vec<String> = dna
                .motion
                .coverage_targets
                .get(&class)
                .cloned()
                .unwrap_or_default();
            if !required.is_empty() {
                if !file_has_tween {
                    file_findings.push(Finding {
                        rule_id: "MOT.COVERAGE".to_string(),
                        severity: Severity::Block,
                        file: rel.clone(),
                        line: 1,
                        element: class.clone(),
                        measured: "no TweenService usage in this UI file".to_string(),
                        expected: format!("tweened {} interactions", required.join(", ")),
                        fix_hint: format!(
                            "Add a UiMotion helper and wire {} for this widget class.",
                            required.join(", ")
                        ),
                    });
                } else if !file_has_play {
                    file_findings.push(Finding {
                        rule_id: "MOT.TWEEN".to_string(),
                        severity: Severity::Block,
                        file: rel.clone(),
                        line: 1,
                        element: class.clone(),
                        measured: "TweenService:Create without :Play()".to_string(),
                        expected: "every created tween is played".to_string(),
                        fix_hint: "Play the tween (or schedule it with TweenService:Play) after creating it.".to_string(),
                    });
                } else if instances.iter().any(|i| matches!(i.kind.as_str(), "TextButton" | "ImageButton")) && !file_has_mouse {
                    file_findings.push(Finding {
                        rule_id: "MOT.COVERAGE".to_string(),
                        severity: Severity::Warn,
                        file: rel.clone(),
                        line: 1,
                        element: class.clone(),
                        measured: "buttons present but no MouseEnter/MouseButton1Down/Activated wiring".to_string(),
                        expected: "hover + press tween wiring".to_string(),
                        fix_hint: "Wire MouseEnter/MouseButton1Down to the hover and press tweens.".to_string(),
                    });
                } else {
                    report.animated_files += 1;
                }
            }
        }

        report.findings.extend(file_findings);
    }

    // --- Layout rules -------------------------------------------------------
    for (rel, text) in &file_texts {
        if text.contains("ScreenGui")
            && !text.contains("ScreenInsets")
            && !text.contains("IgnoreGuiInset")
        {
            report.findings.push(Finding {
                rule_id: "LAY.INSET".to_string(),
                severity: Severity::Info,
                file: rel.clone(),
                line: 1,
                element: "ScreenGui".to_string(),
                measured: "no ScreenInsets / IgnoreGuiInset setting".to_string(),
                expected: "explicit ScreenInsets + IgnoreGuiInset".to_string(),
                fix_hint: "Set ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets and IgnoreGuiInset = true for HUD roots.".to_string(),
            });
        }
        if text.contains("ScreenGui")
            && !text.contains("ZIndexBehavior")
            && text.contains("TextButton")
        {
            report.findings.push(Finding {
                rule_id: "LAY.ZINDEX".to_string(),
                severity: Severity::Info,
                file: rel.clone(),
                line: 1,
                element: "ScreenGui".to_string(),
                measured: "no ZIndexBehavior set".to_string(),
                expected: format!("ZIndexBehavior = Enum.ZIndexBehavior.{}", dna.layout.zindex_behavior),
                fix_hint: "Set ZIndexBehavior = Enum.ZIndexBehavior.Sibling so nested panels stack predictably.".to_string(),
            });
        }
    }

    // --- v1.47 UI token consistency + signature moves ----------------------
    v147_ui_consistency_rules(&mut report, &file_texts, dna);

    // --- v2.2.0 Block procedural UI fallback slop -------------------------
    for hit in crate::ui_kit::detect_procedural_ui_slop(project_dir) {
        report.findings.push(Finding {
            rule_id: "UI.PROCEDURAL_FALLBACK_SLOP".to_string(),
            severity: Severity::Block,
            file: "art/ui/slices.json".to_string(),
            line: 1,
            element: hit,
            measured: "procedural or rust_fallback placeholder UI sprites detected".to_string(),
            expected: "blender_studio_3d, per_icon AI, or real AI sheet PNGs".to_string(),
            fix_hint: "Regenerate UI icons via ui_kit_generate {\"provider\":\"blender_studio_3d\"} or mode=\"per_icon\" without procedural_fallback.".to_string(),
        });
    }

    // --- 3D asset rules -----------------------------------------------------
    for (file, m) in crate::mesh_audit::audit_project_meshes(project_dir) {
        let name = m.get("file").and_then(Value::as_str).unwrap_or("?").to_string();
        let tris = m.get("triangles").and_then(Value::as_u64).unwrap_or(0);
        let comps = m.get("connected_components").and_then(Value::as_u64).unwrap_or(0);
        let hull = m.get("hull_aabb_ratio").and_then(Value::as_f64).unwrap_or(0.0);
        let bev = m.get("bevel_ratio").and_then(Value::as_f64).unwrap_or(0.0);
        if tris < dna.model3d.min_triangles {
            report.findings.push(Finding {
                rule_id: "MOD.SILHOUETTE".to_string(),
                severity: Severity::Block,
                file: file.clone(),
                line: 0,
                element: name.clone(),
                measured: format!("{tris} triangles"),
                expected: format!(">= {} triangles", dna.model3d.min_triangles),
                fix_hint: "Rebuild this asset with beveled/sculpted geometry in the OpenRO Blender pipeline instead of a primitive.".to_string(),
            });
        }
        if comps < dna.model3d.min_connected_components as u64 {
            report.findings.push(Finding {
                rule_id: "MOD.SILHOUETTE".to_string(),
                severity: Severity::Block,
                file: file.clone(),
                line: 0,
                element: name.clone(),
                measured: format!("{comps} connected component(s)"),
                expected: format!(">= {}", dna.model3d.min_connected_components),
                fix_hint: "A single primitive box cannot pass; model the asset as multiple sculpted parts.".to_string(),
            });
        }
        if hull < dna.model3d.min_hull_aabb_ratio {
            report.findings.push(Finding {
                rule_id: "MOD.SILHOUETTE".to_string(),
                severity: Severity::Warn,
                file: file.clone(),
                line: 0,
                element: name.clone(),
                measured: format!("hull/AABB volume ratio {hull:.3}"),
                expected: format!(">= {:.3}", dna.model3d.min_hull_aabb_ratio),
                fix_hint: "The mesh fills its bounding box like a cube; carve the silhouette (taper, bevel, cutouts).".to_string(),
            });
        }
        if bev < dna.model3d.min_bevel_ratio {
            report.findings.push(Finding {
                rule_id: "MOD.BEVEL".to_string(),
                severity: Severity::Warn,
                file: file.clone(),
                line: 0,
                element: name.clone(),
                measured: format!("beveled edge ratio {bev:.3}"),
                expected: format!(">= {:.3}", dna.model3d.min_bevel_ratio),
                fix_hint: "Add a bevel modifier so edges catch light instead of reading as hard cubes.".to_string(),
            });
        }
    }

    report.findings.sort_by(|a, b| {
        (b.severity, a.rule_id.clone(), a.file.clone(), a.line)
            .cmp(&(a.severity, b.rule_id.clone(), b.file.clone(), b.line))
    });
    report.score = score_of(&report, dna);
    report.by_category = category_scores(&report);
    report
}

// ---------------------------------------------------------------------------
// v1.47 UI consistency linter (token literals + shared UiKit signature)
// ---------------------------------------------------------------------------

const RULE_TOKENIZED: &str = "UI.TOKENIZED";
const RULE_SIGNATURE: &str = "UI.SIGNATURE";
const ALLOW_MARKER: &str = "-- openro-allow:";

fn is_client_luau(rel: &str) -> bool {
    let r = rel.replace('\\', "/");
    r.starts_with("src/client/") && (r.ends_with(".luau") || r.ends_with(".lua"))
}

fn is_token_table_file(rel: &str) -> bool {
    let name = rel.rsplit('/').next().unwrap_or(rel).to_ascii_lowercase();
    ["token", "palette", "theme"].iter().any(|h| name.contains(h))
}

/// A line (or the line immediately above it) may opt out of a new rule.
fn v147_allowed(text: &str, idx: usize, rule: &str) -> bool {
    let lines: Vec<&str> = text.lines().collect();
    for i in [idx.saturating_sub(1), idx] {
        let Some(line) = lines.get(i) else { continue };
        let lower = line.to_ascii_lowercase();
        if let Some(pos) = lower.find(ALLOW_MARKER) {
            let rest = &lower[pos + ALLOW_MARKER.len()..];
            if rest.contains("all") || rest.contains(&rule.to_ascii_lowercase()) {
                return true;
            }
        }
    }
    false
}

fn code_part(line: &str) -> &str {
    line.split("--").next().unwrap_or(line)
}

/// Literal #RGB / #RGBA / #RRGGBB / #RRGGBBAA colours on one source line.
fn hex_literals(line: &str) -> Vec<String> {
    let bytes = line.as_bytes();
    let mut out = Vec::new();
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] != b'#' {
            i += 1;
            continue;
        }
        let start = i + 1;
        let mut j = start;
        while j < bytes.len() && bytes[j].is_ascii_hexdigit() {
            j += 1;
        }
        let len = j - start;
        let boundary_ok = j >= bytes.len() || !bytes[j].is_ascii_alphanumeric();
        if matches!(len, 3 | 4 | 6 | 8) && boundary_ok {
            out.push(line[start..j].to_string());
        }
        i = j.max(i + 1);
    }
    out
}

/// A bare numeric TextSize assignment (token lookups are intentionally not numbers).
fn raw_text_size(line: &str) -> Option<String> {
    let lower = line.to_ascii_lowercase();
    let idx = lower.find("textsize")?;
    if idx > 0 {
        let prev = line.as_bytes()[idx - 1];
        if prev.is_ascii_alphanumeric() || prev == b'_' {
            return None;
        }
    }
    let after = &line[idx + "textsize".len()..];
    let eq = after.find('=')?;
    let value = after[eq + 1..].trim_start();
    let number: String = value
        .chars()
        .take_while(|c| c.is_ascii_digit() || *c == '.' || *c == '-')
        .collect();
    if number.is_empty() {
        return None;
    }
    parse_number(&number).map(|_| number)
}

/// Font face referenced on a line, from Enum.Font.X or Font.fromName/new.
fn font_name_in_line(line: &str) -> Option<String> {
    if let Some(idx) = line.find("Enum.Font.") {
        let rest = &line[idx + "Enum.Font.".len()..];
        let name: String = rest
            .chars()
            .take_while(|c| c.is_ascii_alphanumeric() || *c == '_')
            .collect();
        if !name.is_empty() {
            return Some(name);
        }
    }
    for marker in ["Font.fromName(", "Font.new("] {
        if let Some(idx) = line.find(marker) {
            if let Some(name) = parse_string(&line[idx + marker.len()..]) {
                return Some(name);
            }
        }
    }
    None
}

fn line_of(text: &str, needles: &[&str]) -> usize {
    for (i, line) in text.lines().enumerate() {
        let low = line.to_ascii_lowercase();
        if needles.iter().any(|n| low.contains(n)) {
            return i + 1;
        }
    }
    1
}

/// Signature moves that are defined in the shared UiKit by convention.
fn signature_moves(text: &str, dna: &TasteDna, expected_face: &str) -> Vec<&'static str> {
    let mut missing = Vec::new();
    let lines: Vec<&str> = text.lines().collect();
    let is_chunky_comic = dna.typography.outline_px >= 2.5 || dna.button_geometry.stroke_px >= 3.5;
    let has_stroke_px = |needles: &[&str], px: &str| -> bool {
        let mentions_px = |text: &str| {
            text.lines().any(|l| {
                let w = l.to_ascii_lowercase();
                w.contains(px)
                    && (w.contains("stroke") || w.contains("thickness"))
            })
        };
        for (i, line) in lines.iter().enumerate() {
            let low = line.to_ascii_lowercase();
            if !needles.iter().any(|n| low.contains(n)) {
                continue;
            }
            let end = (i + 5).min(lines.len());
            let window = lines[i.saturating_sub(4)..end].join("\n").to_ascii_lowercase();
            if window.contains("stroke") && mentions_px(&window) {
                return true;
            }
        }
        false
    };

    if is_chunky_comic {
        // Chunky cel-comic archetype: 3px text outline, 4px button stroke, black depth plate, single font face.
        if !has_stroke_px(&["addtextstroke", "textstroke", "contextual"], "3") {
            missing.push("label_stroke_3px");
        }
        if !has_stroke_px(&["addstroke", "border"], "4") {
            missing.push("button_stroke_4px");
        }
        let has_depth_plate = lines.iter().any(|line| {
            let low = line.to_ascii_lowercase();
            low.contains("depth")
                && (low.contains("plate") || low.contains("backgroundcolor3") || low.contains("adddepthplate"))
        });
        if !has_depth_plate {
            missing.push("depth_plate");
        }
        let faces: Vec<String> = lines.iter().filter_map(|l| font_name_in_line(l)).collect();
        if faces.is_empty() || faces.iter().any(|f| f != expected_face) {
            missing.push("single_font_face");
        }
    } else {
        // Sleek anime obsidian glass archetype: 1-1.5px hairline UIStroke, UIGradient, UICorner, paired typography.
        let low_all = text.to_ascii_lowercase();
        if !low_all.contains("uistroke") {
            missing.push("hairline_stroke");
        }
        if !low_all.contains("uigradient") {
            missing.push("glass_gradient");
        }
        if !low_all.contains("uicorner") {
            missing.push("corner_radius");
        }
    }
    missing
}

fn signature_line(text: &str, move_name: &str) -> usize {
    match move_name {
        "label_stroke_3px" => line_of(text, &["addtextstroke", "contextual", "textstroke"]),
        "button_stroke_4px" => line_of(text, &["addstroke", "uistroke", "border"]),
        "depth_plate" => line_of(text, &["depth", "plate"]),
        "hairline_stroke" => line_of(text, &["uistroke", "thickness"]),
        "glass_gradient" => line_of(text, &["uigradient"]),
        "corner_radius" => line_of(text, &["uicorner"]),
        _ => line_of(text, &["enum.font.", "font.fromname", "font.new"]),
    }
}

fn v147_ui_consistency_rules(report: &mut AuditReport, file_texts: &BTreeMap<String, String>, dna: &TasteDna) {
    let expected_face = if dna.typography.display_font.trim().is_empty() {
        "FredokaOne"
    } else {
        dna.typography.display_font.as_str()
    };
    let is_chunky_comic = dna.typography.outline_px >= 2.5 || dna.button_geometry.stroke_px >= 3.5;
    let allowed_faces: Vec<String> = [
        dna.typography.display_font.trim(),
        dna.typography.body_font.trim(),
        "RobotoMono",
    ]
    .into_iter()
    .filter(|f| !f.is_empty())
    .map(String::from)
    .collect();

    for (rel, text) in file_texts {
        if !is_client_luau(rel) || is_token_table_file(rel) {
            continue;
        }
        for (idx, full_line) in text.lines().enumerate() {
            if v147_allowed(text, idx, RULE_TOKENIZED) {
                continue;
            }
            let line = code_part(full_line);
            for hex in hex_literals(line) {
                report.findings.push(Finding {
                    rule_id: RULE_TOKENIZED.to_string(),
                    severity: Severity::Block,
                    file: rel.clone(),
                    line: idx + 1,
                    element: format!("#{hex}"),
                    measured: format!("literal colour #{hex} in {}", rel),
                    expected: "token lookup (Tokens.color.* / UiKit.DNA.*)".to_string(),
                    fix_hint: "Move the colour into the token table and reference it; never inline a hex in client code.".to_string(),
                });
            }
            if let Some(size) = raw_text_size(line) {
                report.findings.push(Finding {
                    rule_id: RULE_TOKENIZED.to_string(),
                    severity: Severity::Block,
                    file: rel.clone(),
                    line: idx + 1,
                    element: format!("TextSize = {size}"),
                    measured: format!("raw TextSize {size}px"),
                    expected: "token lookup (Tokens.text.*_px / UiKit.FontSize(role))".to_string(),
                    fix_hint: "Use a size_scale_px token so the screen follows the canonical type ramp.".to_string(),
                });
            }
            if let Some(font) = font_name_in_line(line) {
                let font_ok = if is_chunky_comic {
                    font == expected_face
                } else {
                    font == expected_face || allowed_faces.iter().any(|f| f == &font)
                };
                if !font_ok {
                    report.findings.push(Finding {
                        rule_id: RULE_TOKENIZED.to_string(),
                        severity: Severity::Block,
                        file: rel.clone(),
                        line: idx + 1,
                        element: font.clone(),
                        measured: format!("font face '{font}' bypasses the canonical face '{expected_face}'"),
                        expected: if is_chunky_comic {
                            format!("single project face '{expected_face}'")
                        } else {
                            format!("paired DNA fonts ({})", allowed_faces.join(", "))
                        },
                        fix_hint: "Use the shared UiKit text helper with Taste DNA paired fonts.".to_string(),
                    });
                }
            }
        }
    }

    // Shared UiKit signature moves: defined once in the factory, not per screen.
    let mut uikit: Option<(&String, &String)> = None;
    for (rel, text) in file_texts {
        let r = rel.replace('\\', "/");
        if !(is_client_luau(rel) || (r.starts_with("src/shared/") && (r.ends_with(".luau") || r.ends_with(".lua")))) {
            continue;
        }
        let name = rel.rsplit('/').next().unwrap_or(rel).to_ascii_lowercase();
        if name == "uikit.luau" || name == "animeuikit.luau" || text.contains("function UiKit.") || text.contains("function AnimeUiKit.") {
            uikit = Some((rel, text));
            break;
        }
    }
    let signature_exempt = |text: &str| {
        text.lines().any(|l| {
            l.contains(ALLOW_MARKER) && l.to_ascii_lowercase().contains(RULE_SIGNATURE.to_ascii_lowercase().as_str())
        })
    };
    match uikit {
        Some((rel, text)) if !signature_exempt(text) => {
            for move_name in signature_moves(text, dna, expected_face) {
                report.findings.push(Finding {
                    rule_id: RULE_SIGNATURE.to_string(),
                    severity: Severity::Block,
                    file: rel.clone(),
                    line: signature_line(text, move_name),
                    element: move_name.to_string(),
                    measured: format!("UiKit is missing the {move_name} signature move"),
                    expected: if is_chunky_comic {
                        "3px label stroke, 4px button stroke, black depth plate, one FredokaOne face".to_string()
                    } else {
                        "1.5px hairline UIStroke, UIGradient, UICorner, paired typography".to_string()
                    },
                    fix_hint: format!("Implement {move_name} inside UiKit so every composed screen inherits it."),
                });
            }
        }
        None => {
            report.findings.push(Finding {
                rule_id: RULE_SIGNATURE.to_string(),
                severity: Severity::Block,
                file: "src/client/UiKit.luau".to_string(),
                line: 0,
                element: "shared_uikit".to_string(),
                measured: "client sources exist but no shared UiKit module was found".to_string(),
                expected: "src/client/UiKit.luau with the four signature moves".to_string(),
                fix_hint: "Add the shared UiKit module and compose every screen from its factories.".to_string(),
            });
        }
        _ => {}
    }
}

/// Craft tokens for factory-built widgets belong to the factory definition;
/// direct widgets are judged by their own file.
fn craft_has(inst: &LuauInstance, file_text: &str, factory_text: &str, token: &str) -> bool {
    if inst.props.contains_key("__factory") {
        factory_text.contains(token)
    } else {
        file_text.contains(token)
    }
}

/// v1.51.0: a server service may mention a generic Frame identifier without
/// being a UI file. Motion coverage only applies to real client/UI files or to
/// files that name an actual Roblox GUI container. This removes the four
/// MOT.COVERAGE false positives observed on src/server/* during the anime-egg
/// swarm without weakening the rule for any real UI file.
fn is_ui_craft_file(rel: &str, text: &str) -> bool {
    let lower = rel.to_ascii_lowercase();
    // Server scripts cannot host the PlayerGui HUD. A BillboardGui created in a
    // server service is world UI, not a ScreenGui craft target.
    if lower.contains("/server/") || lower.contains("serverscript") {
        return false;
    }
    let path_ui = lower.contains("/ui/")
        || lower.contains("/client/")
        || lower.contains("uikit")
        || lower.contains("gui")
        || lower.contains("hud")
        || lower.contains("screen");
    let container_ui = ["ScreenGui", "BillboardGui", "GuiObject", "GuiService"]
        .iter()
        .any(|t| text.contains(t));
    path_ui || container_ui
}

fn has_ui_instances(instances: &[LuauInstance]) -> bool {
    instances.iter().any(|i| {
        matches!(
            i.kind.as_str(),
            "TextButton" | "ImageButton" | "TextLabel" | "Frame" | "ScrollingFrame" | "CanvasGroup" | "ViewportFrame"
        )
    })
}

/// Map a client file to a widget class using the DNA coverage targets.
fn classify_file(rel: &str) -> String {
    let lower = rel.to_ascii_lowercase();
    if lower.contains("packreveal") || lower.contains("reveal") {
        "reward".to_string()
    } else if lower.contains("shop") || lower.contains("machine") || lower.contains("upgrade") || lower.contains("rebirth") {
        "modal".to_string()
    } else if lower.contains("inventory") || lower.contains("backpack") {
        "modal".to_string()
    } else if lower.contains("hud") {
        "button".to_string()
    } else if lower.contains("uikit") {
        "button".to_string()
    } else {
        "button".to_string()
    }
}

fn detect_scale_model(files: &BTreeMap<String, String>) -> (Option<f64>, bool) {
    let mut uiscale: Option<f64> = None;
    let mut no_auto = false;
    for text in files.values() {
        for line in text.lines() {
            let t = line.trim();
            if t.contains("UIScale") && t.contains(".Scale") {
                if let Some(v) = t.split(".Scale").nth(1).and_then(|r| parse_number(r.trim_start_matches('='))) {
                    uiscale = Some(v);
                }
            }
            if t.contains("ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets")
                || t.contains("IgnoreGuiInset = true")
            {
                no_auto = true;
            }
        }
    }
    (uiscale, no_auto)
}

/// Fixed weighted-penalty budget that maps to a score of 0.
///
/// This budget must NOT depend on the current findings. With a per-finding
/// denominator the ratio `penalty / (24 * weight_total)` was a weighted average
/// of severities, so *removing* a low-severity finding could raise that average
/// and LOWER the score — i.e. fixing defects was punished. A constant budget
/// makes the metric monotonic: deleting or downgrading any finding can only
/// reduce `penalty`, which can only raise the score.
const SCORE_PENALTY_BUDGET: f64 = 600.0;

/// Score 0..100 weighted by category; blocking findings cost the most.
fn score_of(report: &AuditReport, dna: &TasteDna) -> f64 {
    let mut penalty = 0f64;

    for f in &report.findings {
        let cat = f.rule_id.split('.').next().unwrap_or("OTHER");
        let w = match cat {
            "TXT" => 3.0,
            "MOT" => 2.5,
            "UI" => 1.5,
            "MOD" => 2.5,
            "LAY" => 0.5,
            _ => 1.0,
        };
        let p = match f.severity {
            Severity::Block => 12.0,
            Severity::Warn => 5.0,
            Severity::Info => 1.0,
        };
        penalty += w * p;
    }
    // Fixed denominator => strictly monotonic as findings are fixed/removed.
    let raw = 100.0 * (1.0 - (penalty / SCORE_PENALTY_BUDGET).min(1.0));
    // The DNA's own strictness scales the bar: a stricter DNA caps the score lower.
    // This is constant for a given DNA, so it preserves monotonicity.
    let strict = (dna.scale.min_hit_px / 44.0).clamp(0.5, 2.0);
    (raw * strict.clamp(0.8, 1.2)).clamp(0.0, 100.0)
}

fn category_scores(report: &AuditReport) -> BTreeMap<String, Value> {
    let mut cats: BTreeMap<String, (u64, u64, u64)> = BTreeMap::new();
    for f in &report.findings {
        let cat = f.rule_id.split('.').next().unwrap_or("OTHER").to_string();
        let e = cats.entry(cat).or_insert((0, 0, 0));
        match f.severity {
            Severity::Block => e.0 += 1,
            Severity::Warn => e.1 += 1,
            Severity::Info => e.2 += 1,
        }
    }
    cats.into_iter()
        .map(|(k, (b, w, i))| {
            (
                k,
                json!({ "blocks": b, "warnings": w, "infos": i }),
            )
        })
        .collect()
}

/// Rule ids the auditor can emit (used by tests and the CLI docs).
pub fn rule_ids() -> BTreeSet<String> {
    [
        "TXT.FIT",
        "TXT.LEGIBLE",
        "TXT.CONSTRAINT",
        "UI.STROKE",
        "UI.GRADIENT",
        "UI.RADIUS",
        "UI.DEPTH",
        "UI.CONTRAST",
        "MOT.COVERAGE",
        "MOT.TWEEN",
        "LAY.ZINDEX",
        "LAY.INSET",
        "MOD.SILHOUETTE",
        "MOD.BEVEL",
        "MOD.MATERIAL",
        "MOD.RESOLUTION",
        "UI.TOKENIZED",
        "UI.SIGNATURE",
        "UI.PROCEDURAL_FALLBACK_SLOP",
    ]
    .iter()
    .map(|s| s.to_string())
    .collect()
}

fn collect_luau(dir: &Path, out: &mut Vec<std::path::PathBuf>, depth: usize) {
    if depth > 8 {
        return;
    }
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    let mut entries: Vec<_> = rd.filter_map(|e| e.ok()).collect();
    entries.sort_by_key(|e| e.file_name());
    for e in entries {
        let p = e.path();
        let name = e.file_name();
        let name = name.to_string_lossy();
        if name.starts_with('.') {
            continue;
        }
        if p.is_dir() {
            collect_luau(&p, out, depth + 1);
        } else if name.ends_with(".luau") || name.ends_with(".lua") {
            out.push(p);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extracts_instances_and_props() {
        let src = r#"
local button = Instance.new("TextButton")
button.Name = "Buy"
button.Size = UDim2.new(0, 120, 0, 40)
button.Text = "BUY"
button.TextSize = 18
button.Parent = frame
"#;
        let insts = extract_instances(src);
        assert_eq!(insts.len(), 1);
        assert_eq!(insts[0].kind, "TextButton");
        assert_eq!(insts[0].text("text").unwrap(), "BUY");
        assert_eq!(insts[0].num("textsize").unwrap(), 18.0);
        let (sx, ox, sy, oy) = insts[0].prop("size").and_then(|v| parse_udim2(v)).unwrap();
        assert_eq!((sx, ox, sy, oy), (0.0, 120.0, 0.0, 40.0));
    }

    #[test]
    fn score_is_monotonic_when_findings_are_fixed() {
        let finding = |severity| Finding {
            rule_id: "TXT.FIT".to_string(),
            severity,
            file: "HudController.luau".to_string(),
            line: 10,
            element: "b.TextButton".to_string(),
            measured: String::new(),
            expected: String::new(),
            fix_hint: String::new(),
        };
        let dna = TasteDna::baseline("demo");

        // Regression for the old per-finding denominator: a block + cheap LAY
        // info scored HIGHER than the block alone, so fixing the info LOWERED
        // the score. With a fixed budget this can no longer happen.
        let mut mixed = AuditReport::default();
        mixed.findings.push(finding(Severity::Block));
        mixed.findings.push(Finding {
            rule_id: "LAY.INSET".to_string(),
            ..finding(Severity::Info)
        });
        let mixed_score = score_of(&mixed, &dna);

        let mut block_only = AuditReport::default();
        block_only.findings.push(finding(Severity::Block));
        let block_score = score_of(&block_only, &dna);
        assert!(
            block_score >= mixed_score,
            "fixing an info finding lowered the score: {mixed_score} -> {block_score}"
        );

        let mut warn = AuditReport::default();
        warn.findings.push(finding(Severity::Warn));
        let mut info = AuditReport::default();
        info.findings.push(finding(Severity::Info));
        let clean = AuditReport::default();
        assert!(score_of(&warn, &dna) >= block_score);
        assert!(score_of(&info, &dna) >= score_of(&warn, &dna));
        assert!(score_of(&clean, &dna) >= score_of(&info, &dna));
        assert_eq!(score_of(&clean, &dna), 100.0);
    }

    #[test]
    fn factory_built_buttons_are_detected_and_audited() {
        let src = r#"
function UiKit.MakeButton(name, label, size, pos, bg)
	local btn = Instance.new("TextButton")
	btn.Size = size
	return btn
end
local b = UiKit.MakeButton(
	"BuyBtn",
	"BUY NOW",
	UDim2.fromOffset(160, 62),
	UDim2.new(),
	pal.accent
)
local p = UiKit.MakePanel("Card", UDim2.fromOffset(300, 200), UDim2.new())
"#;
        let insts = extract_instances(src);
        let btn = insts
            .iter()
            .find(|i| i.var == "b" && i.kind == "TextButton")
            .expect("factory-built TextButton must be extracted");
        assert_eq!(btn.text("text").as_deref(), Some("BUY NOW"));
        let (_, ox, _, oy) = btn.prop("size").and_then(|v| parse_udim2(v)).unwrap();
        assert_eq!((ox, oy), (160.0, 62.0));
        assert!(insts.iter().any(|i| i.kind == "Frame" && i.var == "p"));

        let dir = std::env::temp_dir().join(format!("taste-factory-{}", std::process::id()));
        let src_dir = dir.join("src");
        std::fs::create_dir_all(&src_dir).unwrap();
        std::fs::write(src_dir.join("HudController.luau"), src).unwrap();
        let dna = TasteDna::baseline("demo");
        let rep = audit(&dir, &dna);
        assert!(rep.buttons_scanned >= 2, "buttons_scanned={}", rep.buttons_scanned);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn resolves_local_value_references() {
        let src = r#"
local w = 140
local button = Instance.new("TextButton")
button.Size = UDim2.new(0, w, 0, 44)
"#;
        let insts = extract_instances(src);
        let (_, ox, _, oy) = insts[0].prop("size").and_then(|v| parse_udim2(v)).unwrap();
        assert_eq!(ox, 140.0);
        assert_eq!(oy, 44.0);
    }

    #[test]
    fn text_overflow_is_flagged() {
        let dir = std::env::temp_dir().join(format!("taste-aud-{}", std::process::id()));
        let src_dir = dir.join("src");
        std::fs::create_dir_all(&src_dir).unwrap();
        std::fs::write(
            src_dir.join("Bad.luau"),
            r#"local b = Instance.new("TextButton")
b.Size = UDim2.new(0, 90, 0, 40)
b.Text = "OPEN THE SHOP NOW"
b.TextSize = 20
"#,
        )
        .unwrap();
        let dna = TasteDna::baseline("demo");
        let rep = audit(&dir, &dna);
        assert!(rep.findings.iter().any(|f| f.rule_id == "TXT.FIT"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn missing_motion_is_flagged() {
        let dir = std::env::temp_dir().join(format!("taste-aud2-{}", std::process::id()));
        let src_dir = dir.join("src");
        std::fs::create_dir_all(&src_dir).unwrap();
        std::fs::write(
            src_dir.join("HudController.luau"),
            r#"local b = Instance.new("TextButton")
b.Size = UDim2.new(0, 200, 0, 60)
b.Text = "BUY"
b.TextSize = 20
"#,
        )
        .unwrap();
        let dna = TasteDna::baseline("demo");
        let rep = audit(&dir, &dna);
        assert!(rep.findings.iter().any(|f| f.rule_id == "MOT.COVERAGE"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn animated_file_is_not_flagged_for_motion() {
        let dir = std::env::temp_dir().join(format!("taste-aud3-{}", std::process::id()));
        let src_dir = dir.join("src");
        std::fs::create_dir_all(&src_dir).unwrap();
        std::fs::write(
            src_dir.join("HudController.luau"),
            r#"local b = Instance.new("TextButton")
b.Size = UDim2.new(0, 200, 0, 60)
b.Text = "BUY"
b.TextSize = 20
b.MouseEnter:Connect(function() end)
local t = TweenService:Create(b, TweenInfo.new(0.1), {Size = UDim2.new(0, 210, 0, 60)})
t:Play()
"#,
        )
        .unwrap();
        let dna = TasteDna::baseline("demo");
        let rep = audit(&dir, &dna);
        assert!(!rep.findings.iter().any(|f| f.rule_id == "MOT.COVERAGE" && f.severity == Severity::Block));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn v151_server_service_is_not_a_motion_target_but_ui_file_still_is() {
        let scratch = Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .unwrap_or_else(|| Path::new("."));
        let dir = scratch
            .join("taste-audit")
            .join(format!("v151-scope-{}", std::process::id()));
        let server = dir.join("src/server");
        let ui = dir.join("src/ui");
        std::fs::create_dir_all(&server).unwrap();
        std::fs::create_dir_all(&ui).unwrap();
        let generic = r#"local Frame = {}
local b = Instance.new("TextButton")
b.Text = "BUY"
"#;
        std::fs::write(server.join("EggSpawnerService.luau"), generic).unwrap();
        std::fs::write(ui.join("HudController.luau"), generic).unwrap();
        let rep = audit(&dir, &TasteDna::baseline("demo"));
        let blocks: Vec<_> = rep
            .findings
            .iter()
            .filter(|f| f.rule_id == "MOT.COVERAGE" && f.severity == Severity::Block)
            .collect();
        assert!(
            blocks.iter().all(|f| !f.file.contains("src/server")),
            "server services must not receive UI motion coverage"
        );
        assert!(
            blocks.iter().any(|f| f.file.contains("src/ui")),
            "planted-bug guard: a real UI file with a button and no tween must still block"
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn delegated_factory_motion_satisfies_coverage() {
        let dir = std::env::temp_dir().join(format!("taste-motion-{}", std::process::id()));
        let src_dir = dir.join("src");
        let client = src_dir.join("client");
        std::fs::create_dir_all(&client).unwrap();
        std::fs::write(
            client.join("UiMotion.luau"),
            r#"local TweenService = game:GetService("TweenService")
function UiMotion.WireButton(btn)
	local t = TweenService:Create(btn, TweenInfo.new(0.1), {})
	t:Play()
end
"#,
        )
        .unwrap();
        std::fs::write(
            client.join("HudController.luau"),
            r#"local b = UiKit.MakeButton("Buy", "BUY", UDim2.fromOffset(160, 62), UDim2.new(), pal.accent)
"#,
        )
        .unwrap();
        let dna = TasteDna::baseline("demo");
        let rep = audit(&dir, &dna);
        assert!(
            !rep.findings
                .iter()
                .any(|f| f.rule_id == "MOT.COVERAGE" && f.severity == Severity::Block),
            "factory delegation to a real UiMotion helper must satisfy motion coverage"
        );
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn rule_ids_are_namespaced() {
        for id in rule_ids() {
            assert!(id.contains('.'), "{id}");
        }
    }
}
