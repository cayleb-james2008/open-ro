//! Deterministic, no-LLM game-UI screenshot analyzer. Scores a HUD/menu screenshot 0-10 from
//! colour harmony, depth, contrast, hierarchy, balance, alignment and saturation, and can be
//! compared against profiles taken from reference (top Roblox sim) screenshots.
use serde_json::{json, Value};
use std::path::Path;

const MAX_DIM: usize = 128; // analysis resolution (box-downsampled)
const PASS_SCORE: f64 = 8.0;
const TRANSPARENT_ALPHA: u8 = 10;
const CHROMA_SAT: f64 = 0.25; // saturation above this counts as "coloured"
const CHROMA_VAL: f64 = 0.2;
const FAMILY_SHARE: f64 = 0.06; // hue bin share (of chromatic) to count as a family
const MAX_FAMILIES: usize = 4;
const MIN_CHROMA_FRAC: f64 = 0.03; // below this the UI has no accent at all
const MAX_CHROMA_FRAC: f64 = 0.75; // above this nothing is neutral
const CTA_SHARE: f64 = 0.25; // dominant hue share needed for a clear primary CTA colour
const FLAT_GRAD: f64 = 0.002;
const SOFT_GRAD_MAX: f64 = 0.06;
const MIN_SOFT_FRAC: f64 = 0.10; // less soft gradient than this = flat slabs
const MAX_FLAT_FRAC: f64 = 0.90;
const EDGE_GRAD: f64 = 0.12;
const INK_GRAD: f64 = 0.02; // gradient above this is visible structure, not backdrop
const MIN_CONTRAST_SPREAD: f64 = 0.35; // p95 - p5 luminance
const MAX_MUSH_FRAC: f64 = 0.45; // unsaturated mid-grey share
const HIER_GRID: usize = 6;
const MIN_TOP2_SHARE: f64 = 0.14; // top two cells' share of saliency
const MAX_TOP2_SHARE: f64 = 0.75;
const EMPTY_CELL_INK: f64 = 0.01;
const CRAMMED_CELL_INK: f64 = 0.55;
const MAX_MEAN_INK: f64 = 0.42;
const MAX_EMPTY_CELLS: usize = 2;
const ALIGN_LINES: usize = 8;
const MIN_ALIGN_SHARE: f64 = 0.30;
const MIN_CHROMA_SAT_MEAN: f64 = 0.35; // washed out
const MAX_CLIPPED_FRAC: f64 = 0.30; // neon-clipped share of chromatic pixels
const MAX_VOID_FRAC: f64 = 0.35; // pure black / transparent
const MAX_DOMINANT_COLOUR: f64 = 0.92;
const REF_TOLERANCE: f64 = 0.25; // mean normalised metric distance mapped to score 0

struct Px { l: f64, s: f64, h: usize, v: f64, void: bool }

fn px(p: [u8; 4]) -> Px {
    let (r, g, b) = (p[0] as f64 / 255.0, p[1] as f64 / 255.0, p[2] as f64 / 255.0);
    let (mx, mn) = (r.max(g).max(b), r.min(g).min(b));
    let d = mx - mn;
    let s = if mx > 0.0 { d / mx } else { 0.0 };
    let hue = if d == 0.0 { 0.0 } else if mx == r { ((g - b) / d).rem_euclid(6.0) } else if mx == g { (b - r) / d + 2.0 } else { (r - g) / d + 4.0 };
    let void = p[3] < TRANSPARENT_ALPHA || (p[0] <= 3 && p[1] <= 3 && p[2] <= 3);
    Px { l: 0.2126 * r + 0.7152 * g + 0.0722 * b, s, h: ((hue * 2.0) as usize).min(11), v: mx, void }
}

fn downsample(w: usize, h: usize, rgba: &[[u8; 4]]) -> (usize, usize, Vec<Px>) {
    let f = (w.max(h) + MAX_DIM - 1) / MAX_DIM;
    let f = f.max(1);
    let (nw, nh) = ((w / f).max(1), (h / f).max(1));
    let mut out = Vec::with_capacity(nw * nh);
    for y in 0..nh {
        for x in 0..nw {
            let mut acc = [0u32; 4];
            let mut n = 0;
            for dy in 0..f {
                for dx in 0..f {
                    let (sx, sy) = ((x * f + dx).min(w - 1), (y * f + dy).min(h - 1));
                    let p = rgba[sy * w + sx];
                    for c in 0..4 { acc[c] += p[c] as u32; }
                    n += 1;
                }
            }
            out.push(px([(acc[0] / n) as u8, (acc[1] / n) as u8, (acc[2] / n) as u8, (acc[3] / n) as u8]));
        }
    }
    (nw, nh, out)
}

fn pct(sorted: &[f64], q: f64) -> f64 {
    if sorted.is_empty() { return 0.0; }
    sorted[((sorted.len() - 1) as f64 * q) as usize]
}

/// Compute the raw metric set for an RGBA image.
pub fn profile_rgba(w: u32, h: u32, rgba: &[[u8; 4]]) -> Value {
    let (w, h) = (w as usize, h as usize);
    if w == 0 || h == 0 || rgba.len() < w * h {
        return json!({"empty": true});
    }
    let (w, h, p) = downsample(w, h, rgba);
    let n = (w * h) as f64;
    let void_frac = p.iter().filter(|q| q.void).count() as f64 / n;
    let live: Vec<&Px> = p.iter().filter(|q| !q.void).collect();
    let ln = live.len().max(1) as f64;

    // colour harmony
    let chroma: Vec<&&Px> = live.iter().filter(|q| q.s > CHROMA_SAT && q.v > CHROMA_VAL).collect();
    let cn = chroma.len().max(1) as f64;
    let mut bins = [0usize; 12];
    for q in &chroma { bins[q.h] += 1; }
    let hue_families = bins.iter().filter(|&&b| b as f64 / cn >= FAMILY_SHARE).count();
    let cta_share = *bins.iter().max().unwrap() as f64 / cn;
    let chroma_frac = chroma.len() as f64 / ln;
    let sat_mean = chroma.iter().map(|q| q.s).sum::<f64>() / cn;
    let clipped = chroma.iter().filter(|q| q.s > 0.95 && q.v > 0.95).count() as f64 / cn;

    // luminance stats
    let mut ls: Vec<f64> = live.iter().map(|q| q.l).collect();
    ls.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let spread = pct(&ls, 0.95) - pct(&ls, 0.05);
    let mush = live.iter().filter(|q| q.s < 0.12 && q.l > 0.35 && q.l < 0.65).count() as f64 / ln;
    let qk = |q: &Px| (q.l * 8.0) as u32 * 1000 + (q.s * 4.0) as u32 * 100 + q.h as u32;
    let mut counts = std::collections::HashMap::new();
    for q in &p { *counts.entry(qk(q)).or_insert(0usize) += 1; }
    let dominant = *counts.values().max().unwrap() as f64 / n;

    // gradients, hierarchy grid, density grid, edge lines
    let (mut flat, mut soft) = (0usize, 0usize);
    let mut sal = vec![0.0f64; HIER_GRID * HIER_GRID];
    let mut ink = [0usize; 9];
    let mut cells = [0usize; 9];
    let (mut col_e, mut row_e) = (vec![0.0f64; w], vec![0.0f64; h]);
    for y in 0..h {
        for x in 0..w {
            let q = &p[y * w + x];
            let gx = if x + 1 < w { (p[y * w + x + 1].l - q.l).abs() } else { 0.0 };
            let gy = if y + 1 < h { (p[(y + 1) * w + x].l - q.l).abs() } else { 0.0 };
            let g = gx.max(gy);
            if g < FLAT_GRAD { flat += 1 } else if g < SOFT_GRAD_MAX { soft += 1 }
            if gx > EDGE_GRAD { col_e[x] += gx; }
            if gy > EDGE_GRAD { row_e[y] += gy; }
            let hc = (y * HIER_GRID / h) * HIER_GRID + x * HIER_GRID / w;
            sal[hc] += g * g + if q.void { 0.0 } else { (q.s * q.v).powi(2) * 0.02 };
            let c9 = (y * 3 / h) * 3 + x * 3 / w;
            cells[c9] += 1;
            if !q.void && g > INK_GRAD { ink[c9] += 1; }
        }
    }
    let st: f64 = sal.iter().sum::<f64>().max(1e-9);
    sal.sort_by(|a, b| b.partial_cmp(a).unwrap());
    let top2 = (sal[0] + sal[1]) / st;
    let ink_frac: Vec<f64> = (0..9).map(|i| ink[i] as f64 / cells[i].max(1) as f64).collect();
    let crammed_cells = ink_frac.iter().filter(|&&v| v > CRAMMED_CELL_INK).count();
    let mean_ink = ink_frac.iter().sum::<f64>() / ink_frac.len() as f64;
    let line_share = |e: &mut Vec<f64>| {
        let t: f64 = e.iter().sum();
        e.sort_by(|a, b| b.partial_cmp(a).unwrap());
        if t <= 0.0 { 0.0 } else { e.iter().take(ALIGN_LINES).sum::<f64>() / t }
    };
    let (ca, ra) = (line_share(&mut col_e), line_share(&mut row_e));
    json!({
        "hue_families": hue_families, "chroma_frac": chroma_frac, "cta_share": cta_share,
        "flat_frac": flat as f64 / n, "soft_frac": soft as f64 / n,
        "contrast_spread": spread, "mush_frac": mush, "top2_share": top2,
        "ink_grid": ink_frac, "crammed_cells": crammed_cells, "mean_ink": mean_ink,
        "edge_align": ca.max(ra), "sat_mean": sat_mean,
        "clipped_frac": clipped, "void_frac": void_frac, "dominant_colour": dominant,
    })
}

const REF_KEYS: [&str; 7] = ["chroma_frac", "soft_frac", "contrast_spread", "mush_frac", "top2_share", "edge_align", "sat_mean"];

/// 0-10 similarity of `m` to the closest reference profile (None when no refs).
pub fn score_vs_reference(m: &Value, refs: &[Value]) -> Option<f64> {
    refs.iter().filter(|r| r.get("empty").is_none()).map(|r| {
        let d = REF_KEYS.iter().map(|k| (m[k].as_f64().unwrap_or(0.0) - r[k].as_f64().unwrap_or(0.0)).abs()).sum::<f64>() / REF_KEYS.len() as f64;
        (10.0 * (1.0 - d / REF_TOLERANCE)).clamp(0.0, 10.0)
    }).fold(None, |a: Option<f64>, s| Some(a.map_or(s, |x| x.max(s))))
}

/// Metrics-only reference profiles (numbers, no images). PROVISIONAL: measured from Open-Ro's own
/// polished HUD mockups because real Roblox screenshots could not be downloaded; replace with
/// profiles of real top-game screenshots via `profile_rgba` when available.
const REFERENCE_PROFILES: &str = r#"[
 {"name":"openro-polished-tv","chroma_frac":0.66,"soft_frac":0.53,"contrast_spread":0.40,"mush_frac":0.001,"top2_share":0.46,"edge_align":1.0,"sat_mean":0.35},
 {"name":"openro-polished-phone","chroma_frac":0.65,"soft_frac":0.70,"contrast_spread":0.63,"mush_frac":0.002,"top2_share":0.48,"edge_align":1.0,"sat_mean":0.35}
]"#;

pub fn reference_profiles() -> Vec<Value> {
    serde_json::from_str(REFERENCE_PROFILES).unwrap_or_default()
}

pub fn audit_rgba(w: u32, h: u32, rgba: &[[u8; 4]]) -> Value {
    audit_rgba_with_refs(w, h, rgba, &[])
}

pub fn audit_rgba_with_refs(w: u32, h: u32, rgba: &[[u8; 4]], reference_profiles: &[Value]) -> Value {
    let m = profile_rgba(w, h, rgba);
    if m.get("empty").is_some() {
        return json!({"score_10": 0.0, "passed": false, "metrics": m, "defects": ["Screenshot is empty or unreadable."]});
    }
    let f = |k: &str| m[k].as_f64().unwrap_or(0.0);
    let mut score = 10.0f64;
    let mut defects: Vec<String> = Vec::new();
    let mut hit = |pen: f64, msg: &str| { score -= pen; defects.push(msg.to_string()); };
    let fams = m["hue_families"].as_u64().unwrap_or(0) as usize;
    if f("dominant_colour") > MAX_DOMINANT_COLOUR { hit(6.0, "The screen is one flat colour; add panels, borders, a button and text in distinct tones."); }
    if f("void_frac") > MAX_VOID_FRAC { hit(3.0, "Large pure-black or transparent empty areas; fill them with a styled panel or background."); }
    if fams > MAX_FAMILIES { hit(1.5, "Too many hue families; limit the palette to one primary, one accent and neutrals."); }
    if f("chroma_frac") < MIN_CHROMA_FRAC { hit(1.5, "No accent colour; give the primary button a saturated brand colour."); }
    if f("chroma_frac") > MAX_CHROMA_FRAC { hit(1.0, "Everything is coloured; keep most surfaces neutral so the accent stands out."); }
    if f("chroma_frac") >= MIN_CHROMA_FRAC && f("cta_share") < CTA_SHARE { hit(1.0, "No clear primary call-to-action colour; make one hue dominate the accents."); }
    if f("soft_frac") < MIN_SOFT_FRAC || f("flat_frac") > MAX_FLAT_FRAC { hit(2.5, "Flat slabs with no depth; add gradients, inner highlights and soft drop shadows."); }
    if f("contrast_spread") < MIN_CONTRAST_SPREAD { hit(1.5, "Low light/dark contrast; separate foreground from background by a wider luminance gap."); }
    if f("mush_frac") > MAX_MUSH_FRAC { hit(1.5, "Too much unsaturated mid-grey; tint surfaces and push them darker or lighter."); }
    let t2 = f("top2_share");
    if t2 < MIN_TOP2_SHARE { hit(1.5, "Everything has equal weight; enlarge and brighten one or two focal elements."); }
    if t2 > MAX_TOP2_SHARE { hit(1.0, "A single spot dominates; give secondary elements some weight."); }
    let ink: Vec<f64> = m["ink_grid"].as_array().map(|a| a.iter().filter_map(Value::as_f64).collect()).unwrap_or_default();
    if ink.iter().filter(|&&v| v < EMPTY_CELL_INK).count() > MAX_EMPTY_CELLS { hit(1.5, "Empty regions in the 3x3 layout; redistribute elements or fill dead zones."); }
    let crammed_cells = ink.iter().filter(|&&v| v > CRAMMED_CELL_INK).count();
    let mean_ink = if ink.is_empty() { 0.0 } else { ink.iter().sum::<f64>() / ink.len() as f64 };
    if crammed_cells >= 2 || mean_ink > MAX_MEAN_INK {
        hit(1.5, "Screen is crammed across multiple regions; enforce Progressive Disclosure (1 primary job, 1-2 resting actions, tuck secondary filters/rates/ledgers into 1-tap drawers).");
    } else if crammed_cells == 1 {
        hit(1.0, "A region is crammed; add spacing or move elements out.");
    }
    if f("edge_align") < MIN_ALIGN_SHARE { hit(1.0, "Edges do not sit on a consistent grid; snap panels and buttons to shared alignment lines."); }
    if f("clipped_frac") > MAX_CLIPPED_FRAC { hit(1.5, "Neon-clipped colours; reduce saturation or brightness on large areas."); }
    if f("chroma_frac") >= MIN_CHROMA_FRAC && f("sat_mean") < MIN_CHROMA_SAT_MEAN { hit(1.0, "Colours look washed out; increase saturation on accents."); }
    let mut out = json!({"metrics": m, "defects": defects});
    if let Some(r) = score_vs_reference(&m, reference_profiles) {
        out["score_vs_reference"] = json!(r);
    }
    let score = score.clamp(0.0, 10.0);
    out["score_10"] = json!(score);
    out["passed"] = json!(score >= PASS_SCORE);
    out
}

pub fn audit_png(project_dir: &Path, rel_png: &str) -> Result<Value, String> {
    let bytes = std::fs::read(project_dir.join(rel_png)).map_err(|e| format!("read {rel_png}: {e}"))?;
    let (w, h, _, px) = crate::image_ops::decode_png_rgba_pure(&bytes)?;
    Ok(audit_rgba(w, h, &px))
}

#[cfg(test)]
mod tests {
    use super::*;
    const N: usize = 256;
    fn make(f: impl Fn(usize, usize) -> [u8; 4]) -> Vec<[u8; 4]> {
        (0..N * N).map(|i| f(i % N, i / N)).collect()
    }
    fn rect(x: usize, y: usize, x0: usize, y0: usize, x1: usize, y1: usize) -> bool { x >= x0 && x < x1 && y >= y0 && y < y1 }
    fn audit(img: &[[u8; 4]]) -> Value { audit_rgba(N as u32, N as u32, img) }
    fn has(v: &Value, word: &str) -> bool { v["defects"].as_array().unwrap().iter().any(|d| d.as_str().unwrap().contains(word)) }

    /// Varied, deep UI: gradient backdrop, shadowed panels, one orange CTA, a blue accent, aligned edges.
    fn good(x: usize, y: usize) -> [u8; 4] {
        let bg = |x: usize, y: usize| { let t = y as f64 / N as f64; [(26.0 + 30.0 * t) as u8, (28.0 + 30.0 * t) as u8, (40.0 + 40.0 * t) as u8, 255] };
        let mut p = bg(x, y);
        for &(x0, y0, x1, y1) in &[(16usize, 16usize, 112usize, 96usize), (144, 16, 240, 96), (16, 120, 112, 200)] {
            if rect(x, y, x0 + 3, y0 + 4, x1 + 10, y1 + 12) && !rect(x, y, x0, y0, x1, y1) {
                let d = (x1 + 10).saturating_sub(x).min((y1 + 12).saturating_sub(y)).min(10) as f64 / 10.0;
                for c in 0..3 { p[c] = (p[c] as f64 * (0.55 + 0.45 * (1.0 - d))) as u8; }
            }
            if rect(x, y, x0, y0, x1, y1) {
                let t = (y - y0) as f64 / (y1 - y0) as f64;
                p = [(80.0 - 40.0 * t) as u8, (110.0 - 40.0 * t) as u8, (170.0 - 50.0 * t) as u8, 255];
            }
        }
        if rect(x, y, 144, 120, 240, 160) {
            let t = (y - 120) as f64 / 40.0;
            p = [255, (190.0 - 90.0 * t) as u8, (40.0 - 20.0 * t) as u8, 255];
        }
        if rect(x, y, 144, 176, 240, 188) { p = [240, 240, 255, 255]; }
        p
    }
    #[test] fn good_ui_passes() {
        let r = audit(&make(good));
        assert!(r["passed"].as_bool().unwrap(), "{r}");
    }
    #[test] fn flat_slab_fails() {
        let img = make(|x, y| if rect(x, y, 32, 32, 224, 224) { [120, 120, 120, 255] } else { [60, 60, 60, 255] });
        let r = audit(&img);
        assert!(!r["passed"].as_bool().unwrap());
        assert!(has(&r, "Flat slabs"), "{r}");
        assert!(has(&r, "mid-grey") || has(&r, "No accent"), "{r}");
    }
    #[test] fn single_colour_fails() {
        let r = audit(&make(|_, _| [30, 90, 200, 255]));
        assert!(has(&r, "one flat colour"));
        assert!(r["score_10"].as_f64().unwrap() < 5.0);
    }
    #[test] fn empty_quadrants_flagged() {
        let img = make(|x, y| if y < 128 { good(x, y) } else { [0, 0, 0, 0] });
        let r = audit(&img);
        assert!(has(&r, "Empty regions") && has(&r, "empty areas"), "{r}");
    }
    #[test] fn mush_grey_flagged() {
        let img = make(|x, y| { let v = 118 + ((x * 7 + y * 13) % 20) as u8; [v, v, v, 255] });
        let r = audit(&img);
        assert!(has(&r, "mid-grey"), "{r}");
        assert!(!r["passed"].as_bool().unwrap());
    }
    #[test] fn neon_flagged() {
        let img = make(|x, y| if (x / 16 + y / 16) % 2 == 0 { [255, 0, 255, 255] } else { [0, 255, 255, 255] });
        assert!(has(&audit(&img), "Neon-clipped"));
    }
    #[test] fn rich_beats_flat() {
        let rich = audit(&make(good))["score_10"].as_f64().unwrap();
        let flat = audit(&make(|x, y| if rect(x, y, 32, 32, 224, 224) { [200, 90, 30, 255] } else { [20, 20, 40, 255] }))["score_10"].as_f64().unwrap();
        assert!(rich > flat);
    }
    #[test] fn reference_profile_self_scores_high() {
        let img = make(good);
        let prof = profile_rgba(N as u32, N as u32, &img);
        let r = audit_rgba_with_refs(N as u32, N as u32, &img, &[prof]);
        assert!(r["score_vs_reference"].as_f64().unwrap() > 9.9);
        let flat = make(|_, _| [90, 90, 90, 255]);
        let r2 = audit_rgba_with_refs(N as u32, N as u32, &flat, &[profile_rgba(N as u32, N as u32, &img)]);
        assert!(r2["score_vs_reference"].as_f64().unwrap() < 6.0);
    }
    #[test] fn default_reference_profiles_load() {
        assert_eq!(reference_profiles().len(), 2); // provisional, off by default
    }
    #[test] fn bad_input_is_safe() {
        assert!(!audit_rgba(0, 0, &[])["passed"].as_bool().unwrap());
        assert!(audit_png(Path::new("/nonexistent"), "x.png").is_err());
    }
    #[test] fn crammed_screen_flagged_for_progressive_disclosure() {
        let img = make(|x, y| {
            if (x / 2 + y / 2) % 2 == 0 { [28, 36, 58, 255] } else { [215, 224, 240, 255] }
        });
        let r = audit(&img);
        assert!(!r["passed"].as_bool().unwrap(), "{r}");
        assert!(has(&r, "Progressive Disclosure"), "{r}");
    }
    /// Calibration harness: `CALIB_DIR=/tmp/calib-refs cargo test calib_ui -- --ignored --nocapture`.
    #[test]
    #[ignore]
    fn calib_ui() {
        let Ok(root) = std::env::var("CALIB_DIR") else { return };
        let mut v: Vec<_> = std::fs::read_dir(format!("{root}/ui")).unwrap().filter_map(|e| e.ok()).map(|e| e.path()).collect();
        v.sort();
        for p in v {
            let r = audit_png(Path::new("/"), p.to_str().unwrap()).unwrap();
            println!("{:<22} {:.1} {:?}\n   {}", p.file_name().unwrap().to_string_lossy(), r["score_10"].as_f64().unwrap(), r["defects"], r["metrics"]);
        }
    }
}
