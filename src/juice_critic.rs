//! Juice critic: deterministic frame-sequence analysis (flash, motion, shake, colour variety,
//! coverage) plus a vision-model prompt, so a flat game feel can never be signed off as done.
use serde_json::{json, Value};
use std::path::{Path, PathBuf};

pub const MOMENTS: [&str; 4] = ["hit", "reward", "capsule", "ui"];

pub fn report_rel(moment: &str) -> String {
    format!("build/reports/juice_critic_{moment}.json")
}
const GRID_W: usize = 128;
const MAX_SHIFT: i32 = 4;

struct Frame {
    w: usize,
    h: usize,
    luma: Vec<f32>,
    /// Fraction of pixels brighter than 0.92.
    bright: f32,
    sat: f32,
    hue_bins: [f32; 12],
}

#[derive(Debug, Clone, Default)]
pub struct Metrics {
    pub frames: usize,
    pub motion_energy: f32,
    pub peak_flash: f32,
    pub bloom_ratio: f32,
    pub saturation: f32,
    pub hue_layers: usize,
    pub shake_px: f32,
    pub coverage_peak: f32,
    pub coverage_active: f32,
}

#[derive(Debug, Clone)]
pub struct Report {
    pub metrics: Metrics,
    pub score: u32,
    pub fail_codes: Vec<&'static str>,
}

fn to_frame(w: u32, h: u32, px: &[[u8; 4]]) -> Frame {
    let step = ((w as usize) / GRID_W).max(1);
    let (gw, gh) = ((w as usize) / step, (h as usize) / step);
    let (mut luma, mut bright, mut sat, mut bins) = (Vec::with_capacity(gw * gh), 0f32, 0f32, [0f32; 12]);
    for y in 0..gh {
        for x in 0..gw {
            let p = px[(y * step) * w as usize + x * step];
            let (r, g, b) = (p[0] as f32 / 255.0, p[1] as f32 / 255.0, p[2] as f32 / 255.0);
            let l = 0.2126 * r + 0.7152 * g + 0.0722 * b;
            luma.push(l);
            if l > 0.92 {
                bright += 1.0;
            }
            let (mx, mn) = (r.max(g).max(b), r.min(g).min(b));
            let s = if mx > 0.0 { (mx - mn) / mx } else { 0.0 };
            sat += s;
            if s > 0.35 && mx > 0.25 {
                let d = mx - mn;
                let hue = if mx == r { ((g - b) / d).rem_euclid(6.0) } else if mx == g { (b - r) / d + 2.0 } else { (r - g) / d + 4.0 };
                bins[((hue / 6.0 * 12.0) as usize).min(11)] += 1.0;
            }
        }
    }
    let n = (gw * gh).max(1) as f32;
    for b in bins.iter_mut() {
        *b /= n;
    }
    Frame { w: gw, h: gh, luma, bright: bright / n, sat: sat / n, hue_bins: bins }
}

fn mean(v: &[f32]) -> f32 {
    v.iter().sum::<f32>() / v.len().max(1) as f32
}

fn median(mut v: Vec<f32>) -> f32 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    v.get(v.len() / 2).copied().unwrap_or(0.0)
}

/// Mean abs difference of mean-removed luma with frame `b` displaced by (dx, dy).
fn shifted_diff(a: &Frame, b: &Frame, dx: i32, dy: i32) -> f32 {
    let (ma, mb) = (mean(&a.luma), mean(&b.luma));
    let (mut sum, mut n) = (0f32, 0f32);
    for y in MAX_SHIFT..(a.h as i32 - MAX_SHIFT) {
        for x in MAX_SHIFT..(a.w as i32 - MAX_SHIFT) {
            let va = a.luma[y as usize * a.w + x as usize] - ma;
            let vb = b.luma[(y + dy) as usize * b.w + (x + dx) as usize] - mb;
            sum += (va - vb).abs();
            n += 1.0;
        }
    }
    sum / n.max(1.0)
}

/// Pure analysis over equally-sized RGBA frames.
pub fn analyze_frames(frames: &[(u32, u32, Vec<[u8; 4]>)], moment: &str) -> Report {
    let fr: Vec<Frame> = frames
        .iter()
        .filter(|(w, h, _)| *w >= 16 && *h >= 16)
        .map(|(w, h, p)| to_frame(*w, *h, p))
        .filter(|f| f.w == frames_dim(frames).0 && f.h == frames_dim(frames).1)
        .collect();
    let mut m = Metrics { frames: fr.len(), ..Default::default() };
    if fr.len() < 2 {
        return Report { metrics: m, score: 0, fail_codes: vec!["VFX.STATIC_FRAMES"] };
    }
    let step_px = (frames[0].0 as usize / fr[0].w).max(1) as f32;
    let lumas: Vec<f32> = fr.iter().map(|f| mean(&f.luma)).collect();
    let brights: Vec<f32> = fr.iter().map(|f| f.bright).collect();
    m.peak_flash = lumas.iter().cloned().fold(0.0, f32::max) - median(lumas.clone());
    m.bloom_ratio = brights.iter().cloned().fold(0.0, f32::max) - median(brights.clone());
    m.saturation = mean(&fr.iter().map(|f| f.sat).collect::<Vec<_>>());
    let mut hue = [0f32; 12];
    for f in &fr {
        for (i, b) in f.hue_bins.iter().enumerate() {
            hue[i] = hue[i].max(*b);
        }
    }
    m.hue_layers = hue.iter().filter(|b| **b > 0.01).count();
    let (mut motion, mut shake) = (0f32, 0f32);
    for pair in fr.windows(2) {
        let (a, b) = (&pair[0], &pair[1]);
        motion += a.luma.iter().zip(&b.luma).map(|(x, y)| (x - y).abs()).sum::<f32>() / a.luma.len() as f32;
        let base = shifted_diff(a, b, 0, 0);
        let (mut best, mut bd) = (base, (0, 0));
        for dy in -MAX_SHIFT..=MAX_SHIFT {
            for dx in -MAX_SHIFT..=MAX_SHIFT {
                let d = shifted_diff(a, b, dx, dy);
                if d < best {
                    best = d;
                    bd = (dx, dy);
                }
            }
        }
        if best < base * 0.8 {
            shake = shake.max(((bd.0 * bd.0 + bd.1 * bd.1) as f32).sqrt() * step_px);
        }
    }
    m.motion_energy = motion / (fr.len() - 1) as f32;
    m.shake_px = shake;
    // Effect coverage: share of pixels that differ from the first frame (mean-removed).
    let first = &fr[0];
    let m0 = mean(&first.luma);
    let cov: Vec<f32> = fr[1..]
        .iter()
        .map(|f| {
            let mf = mean(&f.luma);
            first.luma.iter().zip(&f.luma).filter(|(a, b)| ((*a - m0) - (*b - mf)).abs() > 0.08).count() as f32
                / first.luma.len() as f32
        })
        .collect();
    m.coverage_peak = cov.iter().cloned().fold(0.0, f32::max);
    m.coverage_active = cov.iter().filter(|c| **c > 0.02).count() as f32 / cov.len() as f32;

    let mut codes: Vec<&'static str> = Vec::new();
    let strict = matches!(moment, "hit" | "reward" | "capsule");
    if m.motion_energy < 0.004 {
        codes.push("VFX.STATIC_FRAMES");
    }
    if strict && m.peak_flash < 0.04 && m.bloom_ratio < 0.01 {
        codes.push("VFX.FLAT_IMPACT");
    }
    if moment == "hit" && m.shake_px < 1.0 {
        codes.push("VFX.NO_SHAKE");
    }
    if strict && m.hue_layers < 3 {
        codes.push("VFX.SINGLE_LAYER");
    }
    if matches!(moment, "reward" | "capsule") && (m.coverage_peak < 0.05 || m.bloom_ratio < 0.01) {
        codes.push("VFX.WEAK_REWARD");
    }
    let c = |v: f32, full: f32| (v / full).clamp(0.0, 1.0);
    let mut score = 25.0 * c(m.peak_flash.max(m.bloom_ratio * 4.0), 0.08)
        + 20.0 * c(m.motion_energy, 0.03)
        + 20.0 * c(m.hue_layers as f32, 4.0)
        + 15.0 * if moment == "hit" { c(m.shake_px, 3.0) } else { 1.0 }
        + 20.0 * c(m.coverage_peak, 0.15);
    score = score.min(100.0 - 12.0 * codes.len() as f32).max(0.0);
    Report { metrics: m, score: score.round() as u32, fail_codes: codes }
}

fn frames_dim(frames: &[(u32, u32, Vec<[u8; 4]>)]) -> (usize, usize) {
    let (w, h, _) = &frames[0];
    let step = ((*w as usize) / GRID_W).max(1);
    ((*w as usize) / step, (*h as usize) / step)
}

pub fn analyze_paths(paths: &[PathBuf], moment: &str) -> Result<Report, String> {
    let mut frames = Vec::new();
    for p in paths {
        let bytes = std::fs::read(p).map_err(|e| format!("read {}: {e}", p.display()))?;
        frames.push(crate::png_io::decode_rgba(&bytes).map_err(|e| format!("decode {}: {e}", p.display()))?);
    }
    if let Some((w, h, _)) = frames.first() {
        if frames.iter().any(|(fw, fh, _)| fw != w || fh != h) {
            return Err("frames must all have the same dimensions".to_string());
        }
    }
    Ok(analyze_frames(&frames, moment))
}

pub fn metrics_json(r: &Report) -> Value {
    let m = &r.metrics;
    json!({
        "frames": m.frames, "motion_energy": m.motion_energy, "peak_flash": m.peak_flash,
        "bloom_ratio": m.bloom_ratio, "saturation": m.saturation, "hue_layers": m.hue_layers,
        "shake_px": m.shake_px, "coverage_peak": m.coverage_peak, "coverage_active": m.coverage_active,
        "score_100": r.score, "fail_codes": r.fail_codes,
    })
}

pub fn build_prompt(paths: &[PathBuf], moment: &str, r: &Report) -> String {
    let list: Vec<String> = paths.iter().map(|p| p.display().to_string()).collect();
    format!(
        "Read and visually inspect these ordered game-feel frames (moment: `{moment}`; earliest first):\n{}\n\n\
         Deterministic metrics (0-1 luma scale unless noted): {}\n\n\
         Compare against a top-grossing Roblox simulator reference: hits and crushes land with a bright flash/hitstop, camera shake, layered particles (spark + shockwave + debris), floating damage numbers; rewards burst with coin/gem showers, screen glow and a scale-pop on the HUD counter; capsule/egg opens with a charge-up shake, light burst, rarity-coloured rays and a reveal tween; UI uses eased tweens (no instant pops); every beat has a matching sound.\n\
         Judge strictly: flat, single-layer, static, or instant-pop feedback is a fail. Use fail codes from VFX.FLAT_IMPACT, VFX.NO_SHAKE, VFX.SINGLE_LAYER, VFX.STATIC_FRAMES, VFX.WEAK_REWARD.\n\
         Reply ONLY with compact JSON: {{\"score_10\":int,\"fail_codes\":[],\"fixes\":[\"concrete Luau/VFX fix\"]}}. Pass only at score_10 >= 8.",
        list.join("\n"),
        metrics_json(r)
    )
}

fn parse_json(raw: &str) -> Option<Value> {
    serde_json::from_str::<Value>(raw.trim()).ok().or_else(|| {
        let (s, e) = (raw.find('{')?, raw.rfind('}')?);
        (s < e).then(|| serde_json::from_str(&raw[s..=e]).ok()).flatten()
    })
}

/// Tool body. `vision` takes the prompt and returns raw model text (None when no vision model).
pub fn judge(
    root: &Path,
    args: &Value,
    vision: Option<&dyn Fn(&str) -> Option<String>>,
) -> Result<Value, String> {
    let moment = args.get("moment").and_then(Value::as_str).unwrap_or("hit");
    if !MOMENTS.contains(&moment) {
        return Err("moment must be hit|reward|capsule|ui".to_string());
    }
    let rels: Vec<&str> = args
        .get("frames")
        .and_then(Value::as_array)
        .map(|a| a.iter().filter_map(Value::as_str).collect())
        .unwrap_or_default();
    if rels.len() < 2 {
        return Err("`frames` needs at least 2 PNG paths (capture before/after the impact)".to_string());
    }
    let mut paths = Vec::new();
    for rel in rels {
        paths.push(crate::opencloud::safe_rel(root, rel).map_err(|e| e.msg)?);
    }
    let report = analyze_paths(&paths, moment)?;
    let vlm = vision.and_then(|v| v(&build_prompt(&paths, moment, &report))).and_then(|raw| parse_json(&raw));
    let mut codes: Vec<String> = report.fail_codes.iter().map(|c| c.to_string()).collect();
    let mut score_10 = (report.score as f64 / 10.0).round() as u64;
    let mut fixes: Vec<Value> = Vec::new();
    if let Some(v) = &vlm {
        if let Some(s) = v.get("score_10").and_then(Value::as_u64) {
            score_10 = score_10.min(s);
        }
        for c in v.get("fail_codes").and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str) {
            if c.starts_with("VFX.") && !codes.iter().any(|x| x == c) {
                codes.push(c.to_string());
            }
        }
        fixes = v.get("fixes").and_then(Value::as_array).cloned().unwrap_or_default();
    }
    let passed = score_10 >= 8 && codes.is_empty();
    let out = json!({
        "ok": true, "moment": moment, "passed": passed, "score_10": score_10,
        "fail_codes": codes, "fixes": fixes, "metrics": metrics_json(&report),
        "vision_ran": vlm.is_some(),
    });
    let dest = root.join(report_rel(moment));
    if let Some(dir) = dest.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let _ = std::fs::write(&dest, serde_json::to_vec_pretty(&out).unwrap_or_default());
    Ok(out)
}

/// Fail codes the sign-off gate must add for a saved juice report (empty when passing).
pub fn gate_codes(report: &Value) -> Vec<String> {
    if report.get("score_10").and_then(Value::as_u64).unwrap_or(10) >= 8
        && report.get("fail_codes").and_then(Value::as_array).map_or(true, |a| a.is_empty())
    {
        return Vec::new();
    }
    let mut codes: Vec<String> = report
        .get("fail_codes")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
        .map(String::from)
        .collect();
    if codes.is_empty() {
        codes.push("VFX.FLAT_IMPACT".to_string());
    }
    codes
}

#[cfg(test)]
mod tests {
    use super::*;

    type Fr = (u32, u32, Vec<[u8; 4]>);
    const N: u32 = 96;

    fn bg(x: i32, y: i32) -> u8 {
        // Deterministic texture so global shifts are detectable.
        (((x * 31 + y * 17) ^ (x * y)).rem_euclid(64) + 60) as u8
    }

    fn frame(dx: i32, dy: i32, flash: f32, blobs: &[[u8; 3]]) -> Fr {
        let mut px = Vec::new();
        for y in 0..N as i32 {
            for x in 0..N as i32 {
                let g = bg(x + dx, y + dy) as f32;
                let mut p = [g, g, g];
                for (i, c) in blobs.iter().enumerate() {
                    let (cx, cy) = (20 + 18 * i as i32, 48);
                    if (x + dx - cx).pow(2) + (y + dy - cy).pow(2) < 100 {
                        p = [c[0] as f32, c[1] as f32, c[2] as f32];
                    }
                }
                px.push([0, 1, 2].map(|i| (p[i] + (255.0 - p[i]) * flash) as u8).into_iter().chain([255]).collect::<Vec<_>>().try_into().unwrap());
            }
        }
        (N, N, px)
    }

    #[test]
    fn flat_sequence_fails() {
        let f: Vec<Fr> = (0..5).map(|_| frame(0, 0, 0.0, &[])).collect();
        let r = analyze_frames(&f, "hit");
        assert!(r.fail_codes.contains(&"VFX.STATIC_FRAMES"), "{:?}", r.fail_codes);
        assert!(r.fail_codes.contains(&"VFX.FLAT_IMPACT"));
        assert!(r.score < 40);
    }

    #[test]
    fn flash_shake_colour_sequence_passes() {
        let cols = [[255, 40, 40], [40, 255, 60], [60, 80, 255], [255, 220, 40]];
        let f = vec![
            frame(0, 0, 0.0, &[]),
            frame(0, 0, 0.7, &cols),
            frame(3, 0, 0.3, &cols),
            frame(-3, 2, 0.1, &cols[..3]),
            frame(0, 0, 0.0, &cols[..2]),
        ];
        let r = analyze_frames(&f, "hit");
        assert!(r.fail_codes.is_empty(), "{:?} {:?}", r.fail_codes, r.metrics);
        assert!(r.score >= 70, "{} {:?}", r.score, r.metrics);
    }

    #[test]
    fn gate_and_prompt() {
        assert!(gate_codes(&json!({"score_10": 9, "fail_codes": []})).is_empty());
        assert_eq!(gate_codes(&json!({"score_10": 5, "fail_codes": []})), vec!["VFX.FLAT_IMPACT"]);
        let r = analyze_frames(&[frame(0, 0, 0.0, &[]), frame(0, 0, 0.0, &[])], "hit");
        assert!(build_prompt(&[], "hit", &r).contains("score_10"));
    }
}
