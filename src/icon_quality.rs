//! Deterministic, no-LLM icon-set analyzer: per-icon craft metrics plus set-level
//! "samey" detection (many icons that differ only by glyph or tint).

use serde_json::{json, Value};
use std::path::Path;

pub struct IconImg {
    pub name: String,
    pub w: u32,
    pub h: u32,
    pub rgba: Vec<[u8; 4]>,
}

const DARK: [f32; 3] = [0x10 as f32 / 255.0, 0x14 as f32 / 255.0, 0x1E as f32 / 255.0];
const LIGHT: [f32; 3] = [0.94, 0.94, 0.94];
const SAMEY_AT: f32 = 0.78;
/// Style-consistency: an icon whose RMS style distance to the set median (in units of STYLE_SCALE) exceeds this is an outlier.
const STYLE_OUTLIER_AT: f32 = 0.6;
const STYLE_MIN_ICONS: usize = 3;
/// Outlier share above which the set cannot pass (score capped at 6).
const STYLE_OUTLIER_FRAC: f32 = 0.25;
const OUTLINE_DARK_LUMA: f32 = 0.25;
/// Tolerance per style feature (see `style_vec` order and STYLE_NAMES).
const STYLE_SCALE: [f32; 8] = [0.35, 0.3, 0.25, 0.15, 0.3, 0.1, 0.05, 0.25];
const STYLE_NAMES: [(&str, &str); 8] = [
    ("outline too light", "outline much heavier"),
    ("outline too thin", "outline much thicker"),
    ("less saturated", "more saturated"),
    ("flatter colour variety", "more colour variety"),
    ("lower value contrast", "higher value contrast"),
    ("no specular highlights", "more glossy highlights"),
    ("less internal detail", "more internal detail"),
    ("flatter shading", "more shading steps"),
];

/// Load every PNG in a project-relative directory (sorted, max 200).
pub fn load_dir(project_dir: &Path, rel_dir: &str) -> Result<Vec<IconImg>, String> {
    let dir = crate::opencloud::safe_rel(project_dir, rel_dir).map_err(|e| e.msg)?;
    let mut paths: Vec<_> = std::fs::read_dir(&dir)
        .map_err(|e| format!("cannot read {rel_dir}: {e}"))?
        .filter_map(|e| e.ok().map(|e| e.path()))
        .filter(|p| p.extension().is_some_and(|x| x.eq_ignore_ascii_case("png")))
        .collect();
    paths.sort();
    paths.truncate(200);
    let mut out = Vec::new();
    for p in paths {
        let bytes = std::fs::read(&p).map_err(|e| format!("{}: {e}", p.display()))?;
        let (w, h, _, rgba) = crate::image_ops::decode_png_rgba_pure(&bytes)
            .map_err(|e| format!("{}: {e}", p.display()))?;
        let name = p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
        out.push(IconImg { name, w, h, rgba });
    }
    Ok(out)
}

/// Premultiplied float RGBA buffer.
struct Buf {
    w: usize,
    h: usize,
    p: Vec<[f32; 4]>,
}

impl Buf {
    fn from(i: &IconImg) -> Buf {
        let p = i
            .rgba
            .iter()
            .map(|c| {
                let a = c[3] as f32 / 255.0;
                [c[0] as f32 / 255.0 * a, c[1] as f32 / 255.0 * a, c[2] as f32 / 255.0 * a, a]
            })
            .collect();
        Buf { w: i.w as usize, h: i.h as usize, p }
    }
    /// Box-filter resample (nearest when enlarging).
    fn resize(&self, tw: usize, th: usize) -> Buf {
        let mut p = Vec::with_capacity(tw * th);
        for y in 0..th {
            let (y0, y1) = (y * self.h / th, ((y + 1) * self.h).div_ceil(th).max(y * self.h / th + 1));
            for x in 0..tw {
                let (x0, x1) = (x * self.w / tw, ((x + 1) * self.w).div_ceil(tw).max(x * self.w / tw + 1));
                let mut s = [0f32; 4];
                for yy in y0..y1.min(self.h) {
                    for xx in x0..x1.min(self.w) {
                        for k in 0..4 {
                            s[k] += self.p[yy * self.w + xx][k];
                        }
                    }
                }
                let n = ((y1.min(self.h) - y0) * (x1.min(self.w) - x0)).max(1) as f32;
                p.push(s.map(|v| v / n));
            }
        }
        Buf { w: tw, h: th, p }
    }
    fn over(&self, bg: [f32; 3]) -> Vec<[f32; 3]> {
        self.p.iter().map(|c| [0, 1, 2].map(|k| c[k] + bg[k] * (1.0 - c[3]))).collect()
    }
    fn luma_over(&self, bg: [f32; 3]) -> Vec<f32> {
        self.over(bg).iter().map(|c| 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]).collect()
    }
    fn solid(&self) -> Vec<bool> {
        self.p.iter().map(|c| c[3] >= 0.125).collect()
    }
}

/// Total variation per unit length (mean |gradient| * side) over a luma plane.
fn grad_mean(l: &[f32], w: usize, h: usize, mask: Option<&[bool]>) -> f32 {
    let (mut s, mut n) = (0f32, 0u32);
    for y in 0..h.saturating_sub(1) {
        for x in 0..w.saturating_sub(1) {
            let i = y * w + x;
            if mask.is_some_and(|m| !m[i]) {
                continue;
            }
            s += (l[i + 1] - l[i]).abs() + (l[i + w] - l[i]).abs();
            n += 1;
        }
    }
    if n == 0 { 0.0 } else { s / n as f32 / 2.0 }
}

fn rel_lum(c: [f32; 3]) -> f32 {
    let f = |v: f32| if v <= 0.03928 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) };
    0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])
}

fn contrast(a: [f32; 3], b: [f32; 3]) -> f32 {
    let (x, y) = (rel_lum(a), rel_lum(b));
    (x.max(y) + 0.05) / (x.min(y) + 0.05)
}

/// (hue 0..1, saturation, value) of straight rgb.
fn hsv(c: [f32; 3]) -> (f32, f32, f32) {
    let (mx, mn) = (c[0].max(c[1]).max(c[2]), c[0].min(c[1]).min(c[2]));
    let d = mx - mn;
    let h = if d < 1e-6 {
        0.0
    } else if mx == c[0] {
        ((c[1] - c[2]) / d).rem_euclid(6.0)
    } else if mx == c[1] {
        (c[2] - c[0]) / d + 2.0
    } else {
        (c[0] - c[1]) / d + 4.0
    };
    (h / 6.0, if mx < 1e-6 { 0.0 } else { d / mx }, mx)
}

fn percentile(v: &mut [f32], q: f32) -> f32 {
    if v.is_empty() {
        return 0.0;
    }
    v.sort_by(|a, b| a.total_cmp(b));
    v[((v.len() - 1) as f32 * q) as usize]
}

struct Sig {
    dhash: Vec<bool>,
    colour: Vec<f32>,
    mask: Vec<bool>,
    hue: Option<usize>,
}

fn signature(b: &Buf) -> Sig {
    let g = b.resize(17, 16).luma_over(DARK);
    let dhash = (0..16).flat_map(|y| (0..16).map(move |x| (y, x))).map(|(y, x)| g[y * 17 + x] > g[y * 17 + x + 1]).collect();
    let small = b.resize(8, 8);
    let colour = small.p.iter().flat_map(|c| [c[0], c[1], c[2]]).collect();
    let mask = b.resize(16, 16).solid();
    Sig { dhash, colour, mask, hue: dominant_hue(b) }
}

fn dominant_hue(b: &Buf) -> Option<usize> {
    let mut hist = [0u32; 12];
    for c in b.p.iter().filter(|c| c[3] > 0.5) {
        let (h, s, v) = hsv([c[0] / c[3], c[1] / c[3], c[2] / c[3]]);
        if s > 0.3 && v > 0.25 {
            hist[((h * 12.0) as usize).min(11)] += 1;
        }
    }
    let (i, &n) = hist.iter().enumerate().max_by_key(|(_, n)| **n)?;
    (n > 0).then_some(i)
}

fn iou(a: &[bool], b: &[bool]) -> f32 {
    let i = a.iter().zip(b).filter(|(x, y)| **x && **y).count() as f32;
    let u = a.iter().zip(b).filter(|(x, y)| **x || **y).count() as f32;
    if u == 0.0 { 1.0 } else { i / u }
}

fn similarity(a: &Sig, b: &Sig) -> f32 {
    let ham = a.dhash.iter().zip(&b.dhash).filter(|(x, y)| x != y).count() as f32 / 256.0;
    let dh = (1.0 - 2.0 * ham).max(0.0);
    let cd = a.colour.iter().zip(&b.colour).map(|(x, y)| (x - y).abs()).sum::<f32>() / a.colour.len() as f32;
    let col = (1.0 - cd * 4.0).max(0.0);
    0.35 * dh + 0.2 * col + 0.45 * iou(&a.mask, &b.mask)
}

struct Metrics {
    score: u32,
    json: Value,
    defects: Vec<String>,
    primitive: bool,
}

/// Share of icons that may look like flat-shaded primitives before the set is capped at 6.
const PRIMITIVE_FRAC: f32 = 0.3;

/// "Toy block" look: flat tones (few colour levels, most neighbouring pixels identical) with no dark
/// outline and no specular glint. Only fires when all of these hold, so glossy, outlined or gradient icons pass.
fn primitive_look(i: &IconImg) -> bool {
    let (w, h) = (i.w as usize, i.h as usize);
    let mut cur: Vec<bool> = i.rgba.iter().map(|c| c[3] >= 128).collect();
    let mut band = vec![false; w * h];
    for _ in 0..(w.min(h) / 64).max(2) {
        let ring: Vec<usize> = (0..w * h)
            .filter(|&k| cur[k] && (k % w == 0 || k % w == w - 1 || k < w || k >= w * (h - 1) || !cur[k - 1] || !cur[k + 1] || !cur[k - w] || !cur[k + w]))
            .collect();
        for k in ring {
            (cur[k], band[k]) = (false, true);
        }
    }
    let luma = |c: &[u8; 4]| (0.299 * c[0] as f32 + 0.587 * c[1] as f32 + 0.114 * c[2] as f32) / 255.0;
    let inner: Vec<usize> = (0..w * h).filter(|&k| cur[k]).collect();
    if inner.len() < 64 {
        return false;
    }
    let n = inner.len() as f32;
    let med = percentile(&mut inner.iter().map(|&k| luma(&i.rgba[k])).collect::<Vec<_>>(), 0.5);
    let band_px: Vec<f32> = (0..w * h).filter(|&k| band[k]).map(|k| luma(&i.rgba[k])).collect();
    let outlined = band_px.iter().filter(|&&l| l < 0.2 || l < 0.6 * med).count() as f32 >= 0.6 * band_px.len() as f32;
    let (mut bins, mut flat, mut glint) = (std::collections::HashMap::new(), 0f32, 0f32);
    let same = |a: &[u8; 4], b: &[u8; 4]| (0..3).all(|c| a[c].abs_diff(b[c]) <= 3);
    for &k in &inner {
        let c = &i.rgba[k];
        *bins.entry([c[0] >> 4, c[1] >> 4, c[2] >> 4]).or_insert(0u32) += 1;
        flat += (cur[k + 1] && cur[k + w] && same(c, &i.rgba[k + 1]) && same(c, &i.rgba[k + w])) as u8 as f32;
        glint += (c[0].min(c[1]).min(c[2]) >= 225) as u8 as f32;
    }
    let levels = bins.values().filter(|&&b| b as f32 >= 0.02 * n).count();
    let specular = (0.002..0.3).contains(&(glint / n));
    flat / n >= 0.85 && levels <= 5 && !outlined && !specular
}

fn analyze(i: &IconImg) -> Metrics {
    let b = Buf::from(i);
    let mut d: Vec<(u32, String)> = Vec::new();
    let (w, h) = (b.w, b.h);
    let solid = b.solid();
    let n_solid = solid.iter().filter(|s| **s).count();
    if n_solid == 0 || w * h == 0 {
        return Metrics { score: 0, json: json!({}), defects: vec![format!("{}: icon is blank/transparent; regenerate it.", i.name)], primitive: false };
    }
    let (mut x0, mut y0, mut x1, mut y1) = (w, h, 0, 0);
    let (mut cx, mut cy) = (0f32, 0f32);
    for (k, s) in solid.iter().enumerate() {
        if *s {
            let (x, y) = (k % w, k / w);
            (x0, y0, x1, y1) = (x0.min(x), y0.min(y), x1.max(x), y1.max(y));
            cx += x as f32;
            cy += y as f32;
        }
    }
    let bw = x1 - x0 + 1;
    let bh = y1 - y0 + 1;
    let fill = n_solid as f32 / (bw * bh) as f32;
    let canvas_frac = (bw.max(bh)) as f32 / w.max(h) as f32;
    let touches = [x0 == 0, y0 == 0, x1 == w - 1, y1 == h - 1].iter().filter(|t| **t).count();
    let off = (((cx / n_solid as f32 + 0.5) / w as f32 - 0.5).powi(2) + ((cy / n_solid as f32 + 0.5) / h as f32 - 0.5).powi(2)).sqrt();

    if w.min(h) < 64 {
        d.push((2, format!("is only {w}x{h}; generate at 128px or larger (target 256-512px)")));
    }
    if fill < 0.35 {
        d.push((2, format!("subject fills only {:.0}% of its bounding box (thin or sparse); make the shape bolder and chunkier", fill * 100.0)));
    }
    if canvas_frac < 0.5 {
        d.push((2, "subject is tiny inside the canvas; scale the subject up to fill ~80% of the frame".into()));
    }
    if touches >= 2 {
        d.push((2, "subject is clipped by the canvas edge; leave an 8-10% transparent margin".into()));
    }
    let key = i.rgba.iter().filter(|p| p[3] >= 128 && ((p[1] > 200 && p[0] < 70 && p[2] < 70) || (p[0] > 200 && p[2] > 200 && p[1] < 70))).count();
    if key as f32 > n_solid as f32 * 0.004 {
        d.push((2, "leftover pure green/magenta key background inside the shape; remove the key colour fully (regenerate with a cleaner background)".into()));
    }
    if off > 0.12 {
        d.push((1, format!("subject is off-centre by {:.0}% of the canvas; centre it", off * 100.0)));
    }

    // Value range over the subject.
    let over = b.over([0.5; 3]);
    let mut lv: Vec<f32> = over.iter().zip(&solid).filter(|(_, s)| **s).map(|(c, _)| 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]).collect();
    let range = percentile(&mut lv.clone(), 0.95) - percentile(&mut lv, 0.05);
    if range < 0.2 {
        d.push((2, format!("flat, low-contrast values (range {range:.2}); add a strong highlight and a deep shadow so it reads as 3D")));
    }

    // Colour richness.
    let (mut sat, mut buckets, mut cnt) = (0f32, [0u32; 12], 0u32);
    for c in b.p.iter().filter(|c| c[3] > 0.5) {
        let (hh, s, v) = hsv([c[0] / c[3], c[1] / c[3], c[2] / c[3]]);
        sat += s;
        cnt += 1;
        if s > 0.25 && v > 0.2 {
            buckets[((hh * 12.0) as usize).min(11)] += 1;
        }
    }
    let sat = sat / cnt.max(1) as f32;
    let hues = buckets.iter().filter(|n| **n as f32 >= 0.03 * cnt as f32).count();
    if sat < 0.15 {
        d.push((2, "colour is grey/desaturated; use a vivid saturated palette".into()));
    } else if sat < 0.3 && hues <= 1 {
        d.push((1, "colours look muddy; raise saturation and add a second accent hue".into()));
    }

    // Detail / edge density.
    let luma = b.luma_over([0.5; 3]);
    let edge = grad_mean(&luma, w, h, Some(&solid));
    let grad_full = grad_mean(&luma, w, h, None) * w as f32;
    if edge < 0.004 {
        d.push((2, "almost no internal detail (blank blob); add shading, a rim light and 2-3 distinct features".into()));
    } else if edge > 0.2 {
        d.push((1, "noisy/over-busy texture; simplify into bold shapes".into()));
    }

    // Readability at 32px / 48px.
    let mut read = 1f32;
    for t in [32usize, 48] {
        if w.max(h) <= t {
            continue;
        }
        let s = b.resize(t, t);
        let tv = grad_mean(&s.luma_over([0.5; 3]), t, t, None) * t as f32;
        let ratio = if grad_full > 1e-6 { (tv / grad_full).min(1.0) } else { 1.0 };
        let up = {
            let sm = s.solid();
            (0..w * h).map(|k| sm[(k / w * t / h) * t + (k % w * t / w)]).collect::<Vec<_>>()
        };
        read = read.min(0.5 * ratio + 0.5 * iou(&up, &solid));
    }
    if read < 0.6 {
        d.push((2, format!("does not survive downscaling to 32-48px (readability {read:.2}); use fewer, bolder shapes with a clear silhouette")));
    }

    // Silhouette contrast against dark and light backgrounds.
    let mean_rgb = {
        let mut m = [0f32; 3];
        for c in b.p.iter().filter(|c| c[3] > 0.5) {
            for k in 0..3 {
                m[k] += c[k] / c[3] / cnt.max(1) as f32;
            }
        }
        m
    };
    let mut edge_rgb = [0f32; 3];
    let mut ne = 0f32;
    for k in 0..w * h {
        if solid[k] && (k % w == 0 || k % w == w - 1 || k < w || k >= w * (h - 1) || !solid[k - 1] || !solid[k + 1] || !solid[k - w] || !solid[k + w]) {
            let c = b.p[k];
            for j in 0..3 {
                edge_rgb[j] += c[j] / c[3].max(1e-3);
            }
            ne += 1.0;
        }
    }
    let edge_rgb = edge_rgb.map(|v| v / ne.max(1.0));
    let cd = contrast(mean_rgb, DARK).max(contrast(edge_rgb, DARK));
    let cl = contrast(mean_rgb, LIGHT).max(contrast(edge_rgb, LIGHT));
    if cd.min(cl) < 1.5 {
        d.push((2, format!("silhouette disappears on {} backgrounds; add a dark outline and a light rim", if cd < cl { "dark" } else { "light" })));
    }

    let primitive = primitive_look(i);
    if primitive {
        d.push((3, "looks like a flat-shaded primitive / toy block (no outline, no highlight, flat tones); regenerate it with the image model and the style references".into()));
    }
    let score = 10u32.saturating_sub(d.iter().map(|x| x.0).sum());
    Metrics {
        score,
        json: json!({
            "fill": fill, "canvas_frac": canvas_frac, "edge_touching_sides": touches, "off_centre": off,
            "value_range": range, "saturation": sat, "hue_buckets": hues, "edge_density": edge,
            "readability_32_48": read, "contrast_dark": cd, "contrast_light": cl, "size": [w, h]
        }),
        defects: d.into_iter().map(|x| format!("{}: {}", i.name, x.1)).collect(),
        primitive,
    }
}

/// Style vector: outline darkness, outline thickness, mean sat, sat spread, value range,
/// highlight share, edge density, shading steps (all from opaque pixels).
fn style_vec(i: &IconImg) -> [f32; 8] {
    let (w, h) = (i.w as usize, i.h as usize);
    let op: Vec<bool> = i.rgba.iter().map(|c| c[3] >= 128).collect();
    let n_op = op.iter().filter(|o| **o).count().max(1) as f32;
    let (mut luma, mut sats, mut lv) = (vec![0.5f32; w * h], Vec::new(), Vec::new());
    let (mut hi, mut bins) = (0f32, [0u32; 16]);
    for (k, c) in i.rgba.iter().enumerate().filter(|(k, _)| op[*k]) {
        let (_, s, v) = hsv([c[0] as f32 / 255.0, c[1] as f32 / 255.0, c[2] as f32 / 255.0]);
        let l = (0.299 * c[0] as f32 + 0.587 * c[1] as f32 + 0.114 * c[2] as f32) / 255.0;
        luma[k] = l;
        (sats.push(s), lv.push(l));
        bins[((l * 16.0) as usize).min(15)] += 1;
        hi += (v > 0.92 && s < 0.2) as u8 as f32;
    }
    // Peel boundary rings: ring 0 is the outline edge, up to `depth` rings form the outline band.
    let depth = (w.min(h) / 20).max(2);
    let (mut cur, mut dark0, mut n0, mut dark_all, mut n_all) = (op.clone(), 0f32, 0f32, 0f32, 0f32);
    for lvl in 0..depth {
        let ring: Vec<usize> = (0..w * h)
            .filter(|&k| cur[k] && (k % w == 0 || k % w == w - 1 || k < w || k >= w * (h - 1) || !cur[k - 1] || !cur[k + 1] || !cur[k - w] || !cur[k + w]))
            .collect();
        for &k in &ring {
            let d = (luma[k] < OUTLINE_DARK_LUMA) as u8 as f32;
            (dark_all, n_all) = (dark_all + d, n_all + 1.0);
            if lvl == 0 {
                (dark0, n0) = (dark0 + d, n0 + 1.0);
            }
            cur[k] = false;
        }
    }
    let mean = sats.iter().sum::<f32>() / n_op;
    let sd = (sats.iter().map(|s| (s - mean).powi(2)).sum::<f32>() / n_op).sqrt();
    let range = percentile(&mut lv.clone(), 0.95) - percentile(&mut lv, 0.05);
    let steps = bins.iter().filter(|b| **b as f32 >= 0.01 * n_op).count() as f32 / 16.0;
    [dark0 / n0.max(1.0), dark_all / n_all.max(1.0), mean, sd, range, hi / n_op, grad_mean(&luma, w, h, Some(&op)), steps]
}

/// Per-icon normalised distance to the set median style, plus the most-deviating feature as a reason.
fn style_distances(icons: &[IconImg]) -> Vec<(f32, String)> {
    let vs: Vec<[f32; 8]> = icons.iter().map(style_vec).collect();
    let med: Vec<f32> = (0..8).map(|f| percentile(&mut vs.iter().map(|v| v[f]).collect::<Vec<_>>(), 0.5)).collect();
    vs.iter()
        .map(|v| {
            let dev: Vec<f32> = (0..8).map(|f| (v[f] - med[f]) / STYLE_SCALE[f]).collect();
            let worst = (0..8).max_by(|a, b| dev[*a].abs().total_cmp(&dev[*b].abs())).unwrap_or(0);
            let (lo, hi) = STYLE_NAMES[worst];
            ((dev.iter().map(|d| d * d).sum::<f32>() / 8.0).sqrt(), (if dev[worst] < 0.0 { lo } else { hi }).to_string())
        })
        .collect()
}

/// Audit an icon set. Returns score_10, passed, per_icon, set, samey_pairs, regenerate, defects.
pub fn audit(icons: &[IconImg]) -> Value {
    if icons.is_empty() {
        return json!({"score_10": 0, "passed": false, "per_icon": [], "set": {}, "samey_pairs": [],
            "regenerate": [], "defects": ["no icons found; generate the icon set first"]});
    }
    let ms: Vec<Metrics> = icons.iter().map(analyze).collect();
    let bufs: Vec<Buf> = icons.iter().map(Buf::from).collect();
    let sigs: Vec<Sig> = bufs.iter().map(signature).collect();
    let n = icons.len();

    let mut pairs = Vec::new();
    let mut samey = vec![false; n];
    let (mut iou_sum, mut iou_n) = (0f32, 0u32);
    for a in 0..n {
        for b in a + 1..n {
            let s = similarity(&sigs[a], &sigs[b]);
            iou_sum += iou(&sigs[a].mask, &sigs[b].mask);
            iou_n += 1;
            if s >= SAMEY_AT {
                pairs.push(json!([icons[a].name, icons[b].name, (s * 100.0).round() / 100.0]));
                samey[a] = true;
                samey[b] = true;
            }
        }
    }
    let samey_frac = samey.iter().filter(|s| **s).count() as f32 / n as f32;
    let mean_iou = if iou_n > 0 { iou_sum / iou_n as f32 } else { 0.0 };
    let hues: std::collections::BTreeSet<usize> = sigs.iter().filter_map(|s| s.hue).collect();
    let palette_spread = (hues.len() as f32 / (n.min(8) as f32)).min(1.0);
    let shared_backing = n >= 4 && mean_iou > 0.85;

    let mean_icon = ms.iter().map(|m| m.score as f32).sum::<f32>() / n as f32;
    let mut score = mean_icon;
    let mut defects: Vec<String> = Vec::new();
    if samey_frac > 0.0 {
        score -= 10.0 * samey_frac;
        defects.push(format!(
            "{:.0}% of icons look alike (same silhouette/shading, only glyph or tint differs); give each icon a distinct silhouette and colour story",
            samey_frac * 100.0
        ));
    }
    if n >= 4 && palette_spread < 0.4 {
        score -= 1.5;
        defects.push("icons share too few dominant hues; spread the set across the colour wheel".into());
    }
    if shared_backing {
        score -= 2.0;
        defects.push("every icon sits on the same backing shape so silhouettes do not differ; vary shapes (gem, potion, shield, egg) or drop the shared plate".into());
    }
    if samey_frac > 0.3 {
        score = score.min(6.0);
    }
    let sd = if n >= STYLE_MIN_ICONS { style_distances(icons) } else { vec![(0.0, String::new()); n] };
    let outliers: Vec<usize> = (0..n).filter(|&i| sd[i].0 > STYLE_OUTLIER_AT).collect();
    let style_frac = outliers.len() as f32 / n as f32;
    score -= outliers.len() as f32;
    if style_frac > STYLE_OUTLIER_FRAC {
        score = score.min(6.0);
    }
    let prim: Vec<usize> = (0..n).filter(|&k| ms[k].primitive).collect();
    if prim.len() as f32 / n as f32 >= PRIMITIVE_FRAC {
        score = score.min(6.0);
    }
    let score_10 = score.round().clamp(0.0, 10.0) as u32;
    let passed = score_10 >= 8 && samey_frac <= 0.3 && style_frac <= STYLE_OUTLIER_FRAC;

    let mut regenerate: Vec<String> = Vec::new();
    for p in &pairs {
        let (a, b) = (p[0].as_str().unwrap_or(""), p[1].as_str().unwrap_or(""));
        if !regenerate.iter().any(|r| r == a || r == b) {
            regenerate.push(b.to_string());
        }
    }
    for &i in &outliers {
        defects.push(format!("{}: art style does not match the rest of the set ({}) - regenerate with the set anchor attached", icons[i].name, sd[i].1));
        if !regenerate.contains(&icons[i].name) {
            regenerate.push(icons[i].name.clone());
        }
    }
    for (i, m) in ms.iter().enumerate() {
        if (m.score < 6 || m.primitive) && !regenerate.contains(&icons[i].name) {
            regenerate.push(icons[i].name.clone());
        }
        defects.extend(m.defects.iter().cloned());
    }
    json!({
        "score_10": score_10, "passed": passed,
        "per_icon": ms.iter().zip(icons).enumerate().map(|(k, (m, i))| json!({"name": i.name, "score": m.score, "style_distance": sd[k].0, "metrics": m.json, "defects": m.defects})).collect::<Vec<_>>(),
        "set": {"distinctness": 1.0 - samey_frac, "samey_fraction": samey_frac, "palette_spread": palette_spread,
                "distinct_hues": hues.len(), "mean_silhouette_iou": mean_iou, "shared_backing_shape": shared_backing,
                "style_consistency": 1.0 - style_frac, "style_outliers": outliers.iter().map(|&i| icons[i].name.clone()).collect::<Vec<_>>(),
                "primitive_icons": prim.iter().map(|&i| icons[i].name.clone()).collect::<Vec<_>>()},
        "samey_pairs": pairs, "regenerate": regenerate, "defects": defects,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Render an icon: shape(x,y in -1..1) -> Option<[r,g,b]> (None = transparent), lit with a vertical gradient + rim.
    fn icon(name: &str, size: u32, f: impl Fn(f32, f32) -> Option<[f32; 3]>) -> IconImg {
        let mut rgba = Vec::new();
        for y in 0..size {
            for x in 0..size {
                let (u, v) = ((x as f32 + 0.5) / size as f32 * 2.0 - 1.0, (y as f32 + 0.5) / size as f32 * 2.0 - 1.0);
                rgba.push(match f(u, v) {
                    Some(c) => {
                        let l = 1.15 - 0.5 * (v * 0.5 + 0.5) + 0.25 * ((u * 9.0).sin() * (v * 7.0).cos());
                        [0, 1, 2].map(|k| ((c[k] * l).clamp(0.0, 1.0) * 255.0) as u8).into_iter().chain([255]).collect::<Vec<_>>().try_into().unwrap()
                    }
                    None => [0, 0, 0, 0],
                });
            }
        }
        IconImg { name: name.into(), w: size, h: size, rgba }
    }
    fn circle(c: [f32; 3]) -> impl Fn(f32, f32) -> Option<[f32; 3]> {
        move |u, v| (u * u + v * v < 0.64).then_some(c)
    }
    fn star(c: [f32; 3]) -> impl Fn(f32, f32) -> Option<[f32; 3]> {
        move |u, v| {
            let (r, a) = ((u * u + v * v).sqrt(), v.atan2(u));
            (r < 0.85 * (0.62 + 0.38 * (5.0 * a).cos().abs().powf(1.5))).then_some(c)
        }
    }
    fn square(c: [f32; 3]) -> impl Fn(f32, f32) -> Option<[f32; 3]> {
        move |u, v| (u.abs() < 0.7 && v.abs() < 0.7).then_some(c)
    }
    fn blob(c: [f32; 3]) -> impl Fn(f32, f32) -> Option<[f32; 3]> {
        move |u, v| {
            let r = (u * u + v * v).sqrt();
            (r < 0.7 + 0.15 * (3.0 * v.atan2(u)).sin()).then_some(c)
        }
    }
    fn has(a: &Value, needle: &str) -> bool {
        a["defects"].as_array().unwrap().iter().any(|d| d.as_str().unwrap().contains(needle))
    }

    const RED: [f32; 3] = [0.9, 0.15, 0.1];
    const BLUE: [f32; 3] = [0.15, 0.4, 0.95];
    const GREEN: [f32; 3] = [0.2, 0.8, 0.25];
    const GOLD: [f32; 3] = [0.98, 0.75, 0.1];
    const PURPLE: [f32; 3] = [0.65, 0.2, 0.85];

    fn good_set() -> Vec<IconImg> {
        vec![
            icon("ball", 128, circle(RED)),
            icon("star", 128, star(GOLD)),
            icon("box", 128, square(BLUE)),
            icon("blob", 128, blob(GREEN)),
            icon("gem", 128, |u, v| (u.abs() + v.abs() < 0.9).then_some(PURPLE)),
            icon("bar", 128, |u, v| (u.abs() < 0.8 && v.abs() < 0.25).then_some([0.95, 0.5, 0.1])),
        ]
    }

    #[test]
    fn varied_set_passes() {
        let a = audit(&good_set());
        assert!(a["passed"].as_bool().unwrap(), "{a:#}");
        assert!(a["score_10"].as_u64().unwrap() >= 8);
        assert!(a["samey_pairs"].as_array().unwrap().is_empty(), "{}", a["samey_pairs"]);
    }

    /// Same shapes, rendered flat with no outline (`heavy` = false) or glossy with a thick dark outline.
    fn styled(name: &str, heavy: bool, f: impl Fn(f32, f32) -> Option<[f32; 3]> + Copy) -> IconImg {
        let mut im = icon(name, 128, f);
        let inside = |u: f32, v: f32, e: f32| f(u / (1.0 - e), v / (1.0 - e)).is_some();
        for (k, px) in im.rgba.iter_mut().enumerate() {
            let (u, v) = (((k % 128) as f32 + 0.5) / 64.0 - 1.0, ((k / 128) as f32 + 0.5) / 64.0 - 1.0);
            if px[3] == 0 {
                continue;
            }
            *px = if !heavy {
                let c = f(u, v).unwrap();
                [0, 1, 2].map(|j| (c[j] * 0.85 * 255.0) as u8).into_iter().chain([255]).collect::<Vec<_>>().try_into().unwrap()
            } else if !inside(u, v, 0.12) {
                [10, 10, 20, 255]
            } else if (u + 0.35).powi(2) + (v + 0.4).powi(2) < 0.03 {
                [255, 255, 255, 255]
            } else {
                *px
            };
        }
        im
    }

    fn mixed() -> Vec<IconImg> {
        (0..6)
            .map(|i| {
                let c = [RED, BLUE, GREEN, GOLD, PURPLE, [0.1, 0.8, 0.8]][i];
                styled(&format!("m{i}"), i % 2 == 1, move |u, v| (u * u + v * v < 0.5 + 0.05 * i as f32).then_some(c))
            })
            .collect()
    }

    #[test]
    fn style_mismatch_flagged_and_matching_style_passes() {
        let mixed = mixed();
        let a = audit(&mixed);
        assert!(!a["passed"].as_bool().unwrap(), "{a:#}");
        assert!(a["set"]["style_outliers"].as_array().unwrap().len() >= 3, "{a:#}");
        assert!(a["set"]["style_consistency"].as_f64().unwrap() < 0.75);
        assert!(has(&a, "art style does not match"));
        assert!(a["score_10"].as_u64().unwrap() <= 6);
        assert!(!a["regenerate"].as_array().unwrap().is_empty());
        let heavy: Vec<_> = (0..6).map(|i| styled(&format!("h{i}"), true, move |u, v| (u * u + v * v < 0.5 + 0.05 * i as f32).then_some(GOLD))).collect();
        assert!(audit(&heavy)["set"]["style_outliers"].as_array().unwrap().is_empty());
        assert!(audit(&good_set())["set"]["style_outliers"].as_array().unwrap().is_empty());
    }

    /// Flat-toned shape (no outline, no glint): `tones` picks a colour from (u, v).
    fn toy(name: &str, f: impl Fn(f32, f32) -> Option<[f32; 3]>) -> IconImg {
        let mut im = icon(name, 128, |_, _| None);
        for (k, px) in im.rgba.iter_mut().enumerate() {
            let (u, v) = (((k % 128) as f32 + 0.5) / 64.0 - 1.0, ((k / 128) as f32 + 0.5) / 64.0 - 1.0);
            if let Some(c) = f(u, v) {
                *px = [0, 1, 2].map(|j| (c[j] * 255.0) as u8).into_iter().chain([255]).collect::<Vec<_>>().try_into().unwrap();
            }
        }
        im
    }
    fn is_prim(im: IconImg) -> bool {
        let n = im.name.clone();
        audit(&[im])["set"]["primitive_icons"].as_array().unwrap().iter().any(|x| *x == n.as_str())
    }

    #[test]
    fn toy_blocks_are_flagged_and_polished_icons_pass() {
        let cube = toy("cube", |u, v| {
            if u.abs() > 0.6 || v.abs() > 0.6 { None } else if v < -0.2 { Some([0.9, 0.3, 0.3]) } else if u < 0.1 { Some([0.7, 0.2, 0.2]) } else { Some([0.5, 0.1, 0.1]) }
        });
        let cyl = toy("cyl", |u, v| (u.abs() < 0.5 && v.abs() < 0.7).then_some(if u < 0.0 { [0.3, 0.6, 0.9] } else { [0.2, 0.4, 0.7] }));
        let ball = toy("ball", |u, v| (u * u + v * v < 0.6).then_some(if u + v < 0.0 { [0.9, 0.8, 0.2] } else { [0.8, 0.6, 0.1] }));
        for im in [cube, cyl, ball] {
            let name = im.name.clone();
            let r = audit(&[im]);
            assert!(has(&r, &format!("{name}: looks like a flat-shaded primitive")), "{r:#}");
            assert!(r["regenerate"].as_array().unwrap().iter().any(|x| *x == name.as_str()), "{r:#}");
        }
        // outlined, gradient-shaded, glinting icons and a polished coin are not primitives
        assert!(!is_prim(styled("outlined", true, |u, v| (u * u + v * v < 0.64).then_some(GOLD))));
        assert!(!is_prim(icon("grad", 128, square(BLUE))));
        let coin = |outline: bool, glint: bool| {
            toy("coin", move |u, v| {
                let r2 = u * u + v * v;
                if r2 > 0.64 { None } else if outline && r2 > 0.55 { Some([0.25, 0.12, 0.02]) }
                else if glint && (u + 0.3).powi(2) + (v + 0.3).powi(2) < 0.02 { Some([1.0, 1.0, 0.95]) }
                else { Some(if r2 > 0.3 { [0.95, 0.7, 0.1] } else { [1.0, 0.8, 0.2] }) }
            })
        };
        assert!(!is_prim(coin(true, true)));
        assert!(!is_prim(coin(false, true)));
        assert!(!is_prim(coin(true, false)));
        assert!(is_prim(coin(false, false)));
    }

    #[test]
    fn mostly_primitive_set_is_capped() {
        let set: Vec<_> = (0..4).map(|k| toy(&format!("p{k}"), move |u, v| (u * u + v * v < 0.3 + 0.1 * k as f32).then_some(if u < 0.0 { [0.9, 0.3, 0.2] } else { [0.6, 0.2, 0.1] }))).collect();
        let a = audit(&set);
        assert_eq!(a["set"]["primitive_icons"].as_array().unwrap().len(), 4);
        assert!(a["score_10"].as_u64().unwrap() <= 6 && !a["passed"].as_bool().unwrap(), "{a:#}");
    }

    #[test]
    fn tinted_copies_fail() {
        let tints = [RED, BLUE, GREEN, GOLD, PURPLE, [0.1, 0.8, 0.8]];
        let set: Vec<_> = tints.iter().enumerate().map(|(i, t)| icon(&format!("t{i}"), 128, circle(*t))).collect();
        let a = audit(&set);
        assert!(!a["passed"].as_bool().unwrap(), "{a:#}");
        assert!(!a["samey_pairs"].as_array().unwrap().is_empty());
        assert!(!a["regenerate"].as_array().unwrap().is_empty());
        assert!(has(&a, "look alike"));
    }

    #[test]
    fn same_plate_different_glyph_is_samey() {
        let plate = |glyph: fn(f32, f32) -> bool, c: [f32; 3]| {
            move |u: f32, v: f32| {
                if u.abs() > 0.85 || v.abs() > 0.85 { None } else if glyph(u, v) { Some([1.0, 1.0, 1.0]) } else { Some(c) }
            }
        };
        let set = vec![
            icon("a", 128, plate(|u, v| u * u + v * v < 0.1, BLUE)),
            icon("b", 128, plate(|u, _| u.abs() < 0.12, BLUE)),
            icon("c", 128, plate(|_, v| v.abs() < 0.12, BLUE)),
            icon("d", 128, plate(|u, v| (u - v).abs() < 0.12, BLUE)),
        ];
        let a = audit(&set);
        assert!(!a["passed"].as_bool().unwrap(), "{a:#}");
        assert!(a["set"]["shared_backing_shape"].as_bool().unwrap());
    }

    #[test]
    fn flat_grey_flagged() {
        let a = audit(&[icon("g", 128, |u, v| (u * u + v * v < 0.64).then_some([0.5; 3])).tap_flat()]);
        assert!(has(&a, "grey"), "{a:#}");
        assert!(has(&a, "flat"), "{a:#}");
        assert!(a["per_icon"][0]["score"].as_u64().unwrap() < 8);
    }

    #[test]
    fn clipped_off_centre_and_small_subject() {
        let clipped = audit(&[icon("c", 128, |u, v| (u * u + v * v < 2.5).then_some(RED))]);
        assert!(has(&clipped, "clipped"), "{clipped:#}");
        let off = audit(&[icon("o", 128, |u, v| ((u - 0.5).powi(2) + (v - 0.4).powi(2) < 0.25).then_some(RED))]);
        assert!(has(&off, "off-centre"), "{off:#}");
        let tiny_subject = audit(&[icon("s", 128, |u, v| (u * u + v * v < 0.1).then_some(RED))]);
        assert!(has(&tiny_subject, "tiny inside"), "{tiny_subject:#}");
    }

    #[test]
    fn key_colour_residue_is_flagged() {
        let r = audit(&[icon("k", 128, |u, v| (u * u + v * v < 0.4).then_some(if u > 0.1 && v > 0.1 { [0.0, 1.0, 0.0] } else { RED }))]);
        assert!(has(&r, "leftover pure green"), "{r:#}");
    }

    #[test]
    fn tiny_and_sparse_and_blank() {
        assert!(has(&audit(&[icon("t", 32, circle(RED))]), "only 32x32"));
        let thin = audit(&[icon("thin", 128, |u, v| ((u - v).abs() < 0.04 && u.abs() < 0.8).then_some(RED))]);
        assert!(has(&thin, "bounding box"), "{thin:#}");
        let blank = audit(&[icon("b", 128, |_, _| None)]);
        assert_eq!(blank["score_10"], 0);
        assert!(has(&blank, "blank"));
    }

    #[test]
    fn invisible_on_dark_background() {
        let a = audit(&[icon("d", 128, |u, v| (u * u + v * v < 0.64).then_some([0.06, 0.08, 0.12]))]);
        assert!(has(&a, "dark backgrounds") || has(&a, "flat"), "{a:#}");
        assert!(has(&a, "dark backgrounds"), "{a:#}");
    }

    #[test]
    fn noisy_icon_flagged_unreadable_or_busy() {
        let a = audit(&[icon("n", 128, |u, v| {
            let h = ((u * 64.0).floor() as i32 * 7919 + (v * 64.0).floor() as i32 * 104729).rem_euclid(255) as f32 / 255.0;
            (u * u + v * v < 0.8).then_some([h, 1.0 - h, 0.5])
        })]);
        assert!(has(&a, "noisy") || has(&a, "downscaling"), "{a:#}");
    }

    #[test]
    fn empty_set_scores_zero() {
        assert_eq!(audit(&[])["score_10"], 0);
    }

    #[test]
    fn load_dir_rejects_escape() {
        assert!(load_dir(Path::new("/tmp"), "../etc").is_err());
    }

    /// Calibration harness: `CALIB_DIR=/tmp/calib-refs cargo test calib_icons -- --ignored --nocapture`.
    #[test]
    #[ignore]
    fn calib_icons() {
        let Ok(root) = std::env::var("CALIB_DIR") else { return };
        for set in ["icons_good", "icons_bad", "icons_slabs"] {
            let r = audit(&load_dir(Path::new(&root), set).unwrap());
            println!("{set}: score {} passed {} set {}", r["score_10"], r["passed"], r["set"]);
            for d in r["defects"].as_array().unwrap().iter().take(6) { println!("   {d}"); }
        }
    }

    trait Flat {
        fn tap_flat(self) -> Self;
    }
    impl Flat for IconImg {
        /// Remove the shading so the icon is truly flat.
        fn tap_flat(mut self) -> Self {
            for p in self.rgba.iter_mut().filter(|p| p[3] > 0) {
                *p = [128, 128, 128, 255];
            }
            self
        }
    }
}
