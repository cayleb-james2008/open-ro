//! All-ages content-safety gate for generated and imported art.
//!
//! Roblox removes images with blood or gore ("Violent Content and Gore") and bans tobacco,
//! vaping, alcohol, drugs and their paraphernalia in anything uploaded. Three layers:
//! 1. `guard_prompt` scrubs risky words from every image prompt and adds nothing (prompts name no
//!    banned category, for or against; the check after generation does the catching).
//! 2. `review` records a vision critic's verdict per image (keyed by sha256, so any edit
//!    needs a fresh review); `scan_pixels` is only a cheap tripwire for large blood-red areas.
//! 3. `require_clean` is the pre-upload block: no recorded clean verdict, no upload.
//!
//! Sources: Roblox Community Standards (Violent Content and Gore; Illegal and Regulated
//! Goods and Activities) and the Creator Hub experience guidelines.

use crate::opencloud::{now_iso, Oc};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::path::Path;

pub const CATEGORIES: &[&str] = &["blood", "gore", "violence", "substance", "nudity", "other"];

/// Fraction of blood-red pixels above which a clean verdict must explain the red.
const RED_NOTE_AT: f32 = 0.003;

/// Words that never belong in an image prompt, with a safe replacement ("" drops the word).
const BANNED: &[(&str, &str)] = &[
    ("blood", "dust"), ("bloody", "dusty"), ("bloodied", "dusty"), ("bloodstained", "scuffed"),
    ("bloodshed", "battle"), ("bleeding", "glowing"), ("gore", ""),
    ("gory", "intense"), ("gruesome", "intense"), ("splatter", "sparks"), ("splattered", "sparkling"),
    ("gash", "scratch"), ("wound", "scratch"), ("wounds", "scratches"), ("wounded", "battle-worn"),
    ("entrails", ""), ("guts", ""), ("viscera", ""), ("corpse", "fallen foe"), ("corpses", "fallen foes"),
    ("severed", ""), ("decapitated", "defeated"), ("decapitation", "defeat"), ("dismembered", "defeated"),
    ("mutilated", "defeated"), ("slaughter", "battle"), ("carnage", "battle"),
    ("alcohol", "juice"), ("beer", "juice"), ("wine", "juice"), ("whiskey", "juice"), ("vodka", "juice"),
    ("liquor", "juice"), ("booze", "juice"), ("drunk", "dizzy"), ("cigarette", "wand"),
    ("cigarettes", "wands"), ("cigar", "wand"), ("smoking", "glowing"), ("tobacco", ""), ("vape", ""),
    ("vaping", ""), ("cocaine", ""), ("heroin", ""), ("meth", ""), ("weed", ""), ("marijuana", ""),
    ("cannabis", ""), ("drugs", "elixirs"), ("drug", "elixir"), ("pills", "gems"), ("syringe", "wand"),
    ("overdose", ""),
    ("nude", ""), ("naked", ""), ("nudity", ""), ("topless", ""), ("lingerie", ""), ("bikini", ""),
    ("skimpy", ""), ("busty", ""), ("sexy", ""), ("seductive", ""), ("provocative", ""), ("revealing", ""),
];

fn words(s: &str) -> Vec<(usize, usize)> {
    let mut out = Vec::new();
    let mut start = None;
    for (i, c) in s.char_indices() {
        if c.is_alphanumeric() {
            start.get_or_insert(i);
        } else if let Some(st) = start.take() {
            out.push((st, i));
        }
    }
    if let Some(st) = start {
        out.push((st, s.len()));
    }
    out
}

const NEGATIONS: &[&str] = &["no", "not", "zero", "without", "never", "free", "avoid", "remove", "removed", "non", "nothing"];

/// Banned words that are asked for (not negated like "no blood"): `(start, end, replacement)`.
fn risky(prompt: &str) -> Vec<(usize, usize, &'static str)> {
    let ws = words(prompt);
    let lower: Vec<String> = ws.iter().map(|&(a, b)| prompt[a..b].to_lowercase()).collect();
    let find = |w: &str| BANNED.iter().find(|(k, _)| *k == w).map(|(_, r)| *r);
    let mut out = Vec::new();
    for (i, w) in lower.iter().enumerate() {
        let Some(rep) = find(w) else { continue };
        // negated when a cue sits within the previous two words, skipping list glue and other banned words
        let (mut seen, mut j, mut negated) = (0, i, false);
        while j > 0 && seen < 2 {
            j -= 1;
            let p = lower[j].as_str();
            if NEGATIONS.contains(&p) {
                negated = true;
                break;
            }
            if p != "or" && p != "and" && find(p).is_none() {
                seen += 1;
            }
        }
        if !negated {
            out.push((ws[i].0, ws[i].1, rep));
        }
    }
    out
}

/// Banned words a prompt asks for (lowercase, deduplicated).
pub fn scan_text(prompt: &str) -> Vec<String> {
    let mut hits: Vec<String> = Vec::new();
    for (a, b, _) in risky(prompt) {
        let w = prompt[a..b].to_lowercase();
        if !hits.contains(&w) {
            hits.push(w);
        }
    }
    hits
}

/// Make a prompt safe: replace banned words that were asked for, and add nothing. Prompts never
/// mention a banned category, for or against (naming one pulls the image model toward it); the
/// check after generation catches problems. Fix-up edit prompts (they start with `FIX_PREFIX`)
/// are already worded around it and pass through.
pub fn guard_prompt(prompt: &str) -> String {
    let body = prompt.trim_end();
    if body.starts_with(FIX_PREFIX) {
        return body.to_string();
    }
    let mut out = String::with_capacity(body.len() + 2);
    let mut last = 0;
    for (a, b, rep) in risky(body) {
        out.push_str(&body[last..a]);
        out.push_str(rep);
        last = b;
    }
    out.push_str(&body[last..]);
    out.trim_end().to_string()
}

/// Real anime characters and franchise places that must not appear in public text (asset
/// names, descriptions, Game Pass and product names, in-game text), each with a title to use.
const REAL_NAMES: &[(&str, &str)] = &[
    ("naruto", "Orange Shinobi"), ("uzumaki", "Orange Shinobi"), ("sasuke", "Avenger Heir"), ("kakashi", "Masked Copy Ninja"),
    ("itachi", "Crow Prodigy"), ("hinata", "Gentle Fist Heiress"), ("sakura", "Blossom Medic"), ("madara", "Ghost of the Clan"),
    ("obito", "Masked Wanderer"), ("minato", "Yellow Flash"), ("jiraiya", "Toad Sage"), ("tsunade", "Slug Princess"),
    ("gaara", "Sand Guardian"), ("goku", "Saiyan Hero"), ("vegeta", "Saiyan Prince"), ("gohan", "Half-Saiyan Scholar"),
    ("piccolo", "Green Warrior"), ("frieza", "Tyrant Emperor"), ("luffy", "Rubber Captain"), ("zoro", "Three-Sword Hunter"),
    ("sanji", "Flame-Kick Chef"), ("shanks", "Red-Hair Emperor"), ("gojo", "Limitless Sorcerer"), ("satoru", "Limitless Sorcerer"),
    ("sukuna", "King of Curses"), ("itadori", "Cursed Vessel"), ("yuji", "Cursed Vessel"), ("megumi", "Shadow Summoner"),
    ("toji", "Heavenly Assassin"), ("tanjiro", "Sun Breather"), ("nezuko", "Bamboo Demon Girl"), ("zenitsu", "Thunder Sleeper"),
    ("inosuke", "Boar Slayer"), ("rengoku", "Flame Pillar"), ("muzan", "Pale Demon King"), ("eren", "Titan Rebel"),
    ("mikasa", "Scarf Guardian"), ("ichigo", "Substitute Reaper"), ("rukia", "Ice Blade Reaper"), ("aizen", "Betrayer Captain"),
    ("deku", "Green Hero"), ("bakugo", "Explosive Rival"), ("todoroki", "Fire-Ice Hero"), ("saitama", "One-Punch Hero"),
    ("lelouch", "Exiled Prince"), ("killua", "Lightning Assassin"), ("hisoka", "Jester Magician"), ("jotaro", "Star Brawler"),
    ("giorno", "Golden Gangster"), ("denji", "Chainsaw Devil Hunter"), ("makima", "Control Devil"),
    ("light yagami", "Notebook Genius"), ("edward elric", "Alchemist Prodigy"), ("all might", "Symbol of Peace"),
    ("konoha", "Hidden Leaf Village"), ("hidden leaf", "Hidden Grove Village"), ("akatsuki", "Crimson Cloud Order"),
    ("soul society", "Spirit Realm"), ("hueco mundo", "Hollow Wastes"), ("namek", "Green Planet"),
    ("capsule corp", "Capsule Labs"), ("marineford", "War Harbor"), ("wano", "Blade Country"), ("grand line", "Great Sea Route"),
    ("jujutsu high", "Sorcery Academy"), ("wall maria", "Outer Wall"), ("shiganshina", "Wall Town"),
    ("karakura", "Spirit Town"), ("sunagakure", "Sand Village"), ("orario", "Dungeon City"),
    ("black flash", "Void Spark"), ("domain expansion", "Realm Unfold"), ("hollow purple", "Twin Void Blast"),
    ("infinite void", "Endless Expanse"), ("rasengan", "Spiral Orb"), ("rasen shuriken", "Spiral Star"),
    ("kamehameha", "Ki Wave"), ("spirit bomb", "Spirit Orb"), ("chidori", "Lightning Blade"),
    ("sharingan", "Spiral Eye"), ("byakugan", "Pale Eye"), ("bankai", "Final Release"),
    ("gear five", "Rubber Awakening"), ("breathing style", "Breath Form"),
];

/// Real character or place names in public text: `(name found, title to use instead)`.
pub fn scan_names(text: &str) -> Vec<(String, &'static str)> {
    let toks: Vec<String> = words(text).iter().map(|&(a, b)| text[a..b].to_lowercase()).collect();
    let mut hits: Vec<(String, &'static str)> = Vec::new();
    for (name, title) in REAL_NAMES {
        let parts: Vec<&str> = name.split(' ').collect();
        if toks.windows(parts.len()).any(|w| w.iter().zip(&parts).all(|(a, b)| a == b)) {
            hits.push((name.to_string(), title));
        }
    }
    hits
}

/// The public-text block: asset names, descriptions, Game Pass and product names, in-game text.
pub fn require_titles(label: &str, text: &str) -> Result<(), Oc> {
    let hits = scan_names(text);
    if hits.is_empty() {
        return Ok(());
    }
    let list: Vec<String> = hits.iter().map(|(n, t)| format!("\"{n}\" (use a title like \"{t}\")")).collect();
    Err(Oc {
        status: 422,
        msg: format!("Blocked: {label} uses real character or place names: {}. Public text uses titles, never the original names. Not uploaded.", list.join(", ")),
    })
}

/// Real names inside string literals of a script (in-game text): `(line, name, title)`.
/// Comments and identifiers are ignored; only quoted text players can read counts.
pub fn scan_script_strings(src: &str) -> Vec<(usize, String, &'static str)> {
    let mut out = Vec::new();
    for (i, line) in src.lines().enumerate() {
        let code = line.split("--").next().unwrap_or(line);
        let mut parts = code.split(|c| c == '"' || c == '\'');
        parts.next();
        for lit in parts.step_by(2) {
            for (n, t) in scan_names(lit) {
                out.push((i + 1, n, t));
            }
        }
    }
    out
}

const FIX_PREFIX: &str = "Edit this exact image.";

/// The minimal-edit instruction for an image that was flagged: remove only the offending
/// part, keep everything else, fill the gap with particles, sparks and a bigger aura.
/// It never uses the flagged words themselves: ChatGPT refuses prompts that mention
/// blood or gore even when asked to remove them.
pub fn fix_prompt(categories: &[String]) -> String {
    let mut parts: Vec<&str> = Vec::new();
    let mut cover = false;
    for c in categories {
        cover |= c == "nudity";
        let p = match c.as_str() {
            "blood" => "red stains, red streaks and red splatter on the weapons, skin, clothes and ground",
            "gore" | "violence" => "any graphic injury marks and harsh damage details",
            "substance" => "any drink, smoking, pill or similar props",
            "nudity" => "",
            _ => "any red marks or unsafe props",
        };
        if !p.is_empty() && !parts.contains(&p) {
            parts.push(p);
        }
    }
    if parts.is_empty() && !cover {
        parts.push("any red marks or unsafe props");
    }
    let mut what = parts.join(", and ");
    if cover {
        let adjust = "Adjust the clothing so it fully covers the character, keeping the same design, colours and style";
        what = if what.is_empty() { format!("nothing else. {adjust}") } else { format!("{what}. {adjust}") };
    }
    format!(
        "{FIX_PREFIX} Remove only {what}. \
Keep the character, pose, composition, colours, lighting, overall brightness, colour temperature, mood, background elements, detail level and art style exactly the same, including any grit, \
grime, dirt and rough battle-worn look, and keep the exact same camera angle and framing (eye-level camera, neutral three-quarter view if it already is); \
do not soften, simplify, clean up or cartoonify anything. Where they were, add glowing particles and sparks, and make the character's aura \
and energy effects bigger and more intense so the image looks even cooler than before."
    )
}

pub fn sha256_file(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

/// Deterministic pixel-art and red-splatter scan result for a decoded PNG.
#[derive(Debug, Clone, PartialEq)]
pub struct PixelArtScan {
    pub width: u32,
    pub height: u32,
    pub pixel_art_likely: bool,
    pub blood_red_share: f32,
    pub blood_red_pixels: usize,
    pub splatter_clusters: usize,
    pub edge_splatter_pixels: usize,
    pub needs_explanation: bool,
}

fn is_blood_red_pixel([r, g, b, a]: [u8; 4]) -> bool {
    if a < 128 {
        return false;
    }
    let (r, g, b) = (r as f32 / 255.0, g as f32 / 255.0, b as f32 / 255.0);
    let max = r.max(g).max(b);
    let min = r.min(g).min(b);
    if max != r || !(0.2..=0.90).contains(&max) || (max - min) / max < 0.58 {
        return false;
    }
    let hue = if max == min { 0.0 } else { (g - b) / (max - min) };
    hue.abs() <= 0.35 && g <= r * 0.42
}

fn is_skin_or_neutral_surface([r, g, b, a]: [u8; 4]) -> bool {
    if a < 128 || is_blood_red_pixel([r, g, b, a]) {
        return false;
    }
    let (r, g, b) = (r as f32 / 255.0, g as f32 / 255.0, b as f32 / 255.0);
    let max = r.max(g).max(b);
    let min = r.min(g).min(b);
    let luma = 0.299 * r + 0.587 * g + 0.114 * b;
    let neutral_or_steel = luma >= 0.42 && (max - min) <= 0.28;
    let skin = r >= 0.52 && g >= 0.34 && b >= 0.24 && r >= g && g >= b * 0.85 && (r - b) <= 0.45;
    neutral_or_steel || skin
}

/// Deterministic pixel-art content-safety heuristic: catches blood-toned red pixels,
/// vivid crimson pixel droplets, scattered splatter clusters, and red-on-skin/steel edges
/// even on small or integer-upscaled pixel-art sprites and sprite sheets.
pub fn scan_pixel_art(bytes: &[u8]) -> Option<PixelArtScan> {
    let (width, height, _, px) = crate::image_ops::decode_png_rgba_pure(bytes).ok()?;
    let w = width as usize;
    let h = height as usize;
    if w == 0 || h == 0 || px.len() != w * h {
        return None;
    }
    let mut seen = 0usize;
    let mut blood_mask = vec![false; px.len()];
    let mut blood_red_pixels = 0usize;
    let mut palette = std::collections::HashSet::with_capacity(65);
    let mut palette_capped = false;

    for (idx, &p) in px.iter().enumerate() {
        if p[3] < 128 {
            continue;
        }
        seen += 1;
        if !palette_capped {
            let key = ((p[0] as u32) << 16) | ((p[1] as u32) << 8) | (p[2] as u32);
            palette.insert(key);
            if palette.len() > 64 {
                palette_capped = true;
            }
        }
        if is_blood_red_pixel(p) {
            blood_mask[idx] = true;
            blood_red_pixels += 1;
        }
    }
    if seen == 0 {
        return None;
    }
    let blood_red_share = blood_red_pixels as f32 / seen as f32;
    let pixel_art_likely = (width <= 256 && height <= 256) || !palette_capped;

    let mut edge_splatter_pixels = 0usize;
    if blood_red_pixels > 0 {
        for y in 0..h {
            for x in 0..w {
                let idx = y * w + x;
                if !blood_mask[idx] {
                    continue;
                }
                let neighbors = [
                    x.checked_sub(1).map(|nx| y * w + nx),
                    (x + 1 < w).then(|| y * w + x + 1),
                    y.checked_sub(1).map(|ny| ny * w + x),
                    (y + 1 < h).then(|| (y + 1) * w + x),
                ];
                if neighbors.into_iter().flatten().any(|n| is_skin_or_neutral_surface(px[n])) {
                    edge_splatter_pixels += 1;
                }
            }
        }
    }

    let mut splatter_clusters = 0usize;
    let max_cluster_area = (seen / 16).max(300);
    if blood_red_pixels > 0 {
        let mut visited = vec![false; px.len()];
        let mut stack = Vec::new();
        for start in 0..px.len() {
            if !blood_mask[start] || visited[start] {
                continue;
            }
            visited[start] = true;
            stack.push(start);
            let mut area = 0usize;
            while let Some(cur) = stack.pop() {
                area += 1;
                let cx = cur % w;
                let cy = cur / w;
                for dy in -1isize..=1 {
                    for dx in -1isize..=1 {
                        if dx == 0 && dy == 0 {
                            continue;
                        }
                        let (nx, ny) = (cx as isize + dx, cy as isize + dy);
                        if nx >= 0 && ny >= 0 && (nx as usize) < w && (ny as usize) < h {
                            let nidx = (ny as usize) * w + (nx as usize);
                            if blood_mask[nidx] && !visited[nidx] {
                                visited[nidx] = true;
                                stack.push(nidx);
                            }
                        }
                    }
                }
            }
            if area <= max_cluster_area {
                splatter_clusters += 1;
            }
        }
    }

    let needs_explanation = blood_red_share >= RED_NOTE_AT
        || (pixel_art_likely && (splatter_clusters >= 3 || (blood_red_pixels >= 4 && edge_splatter_pixels >= 2)));

    Some(PixelArtScan {
        width,
        height,
        pixel_art_likely,
        blood_red_share,
        blood_red_pixels,
        splatter_clusters,
        edge_splatter_pixels,
        needs_explanation,
    })
}

/// Cheap tripwire: share of saturated dark-red pixels (blood tones) in a PNG. `None` if not a PNG.
pub fn scan_pixels(bytes: &[u8]) -> Option<f32> {
    scan_pixel_art(bytes).map(|s| s.blood_red_share)
}

fn store_path(data_dir: &Path) -> std::path::PathBuf {
    data_dir.join("content-safety.json")
}

fn load(data_dir: &Path) -> Value {
    std::fs::read(store_path(data_dir))
        .ok()
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or_else(|| json!({}))
}

fn bad<T>(msg: impl Into<String>) -> Result<T, Oc> {
    Err(Oc { status: 400, msg: msg.into() })
}

/// Status of an image's review: what is recorded and what the tripwire says.
pub fn status(data_dir: &Path, bytes: &[u8]) -> Value {
    let hash = sha256_file(bytes);
    let scan = scan_pixel_art(bytes);
    let red = scan.as_ref().map(|s| s.blood_red_share);
    let needs_explanation = scan.as_ref().is_some_and(|s| s.needs_explanation);
    let pixel_art = scan.as_ref().map(|s| {
        json!({
            "width": s.width,
            "height": s.height,
            "pixel_art_likely": s.pixel_art_likely,
            "blood_red_pixels": s.blood_red_pixels,
            "splatter_clusters": s.splatter_clusters,
            "edge_splatter_pixels": s.edge_splatter_pixels,
        })
    });
    json!({
        "sha256": hash,
        "blood_red_share": red,
        "needs_explanation": needs_explanation,
        "pixel_art": pixel_art,
        "review": load(data_dir).get(&hash).cloned().unwrap_or(Value::Null),
    })
}

/// Write a verdict for these exact bytes (no input checks).
pub fn record(data_dir: &Path, bytes: &[u8], verdict: &str, categories: &[String], notes: &str) -> Result<(), Oc> {
    let mut db = load(data_dir);
    db[&sha256_file(bytes)] = json!({ "verdict": verdict, "categories": categories, "notes": notes.trim(), "at": now_iso() });
    std::fs::write(store_path(data_dir), serde_json::to_vec_pretty(&db).unwrap_or_default())
        .map_err(|e| Oc { status: 500, msg: format!("cannot save the content review: {e}") })
}

/// Record a vision critic's verdict for an image. `clean` must come from actually looking at it.
pub fn review(data_dir: &Path, bytes: &[u8], verdict: &str, categories: &[String], notes: &str) -> Result<Value, Oc> {
    let hash = sha256_file(bytes);
    if !matches!(verdict, "clean" | "flagged") {
        return bad("verdict must be \"clean\" or \"flagged\".");
    }
    if verdict == "flagged" && categories.is_empty() {
        return bad(format!("a flagged verdict needs categories from: {}.", CATEGORIES.join(", ")));
    }
    if let Some(c) = categories.iter().find(|c| !CATEGORIES.contains(&c.as_str())) {
        return bad(format!("unknown category '{c}'; use: {}.", CATEGORIES.join(", ")));
    }
    let scan = scan_pixel_art(bytes);
    if verdict == "clean" && scan.as_ref().is_some_and(|s| s.needs_explanation) && notes.trim().len() < 12 {
        let s = scan.as_ref().unwrap();
        return bad(format!(
            "{:.1}% of this image is blood-toned red ({} splatter cluster(s), {} edge pixel(s)); a clean verdict must say in notes what that red is (fire, cloth, glow...).",
            s.blood_red_share * 100.0,
            s.splatter_clusters,
            s.edge_splatter_pixels,
        ));
    }
    record(data_dir, bytes, verdict, categories, notes)?;
    let mut out = json!({ "sha256": hash, "verdict": verdict });
    if verdict == "flagged" {
        out["fix"] = json!(fix_prompt(categories));
        out["next"] = json!("Edit the ORIGINAL with `fix`, save the result, inspect it, then review the new file.");
    }
    Ok(out)
}

/// The pre-upload block. Every image that goes to Roblox must have a recorded clean verdict.
pub fn require_clean(data_dir: &Path, rel: &str, bytes: &[u8]) -> Result<(), Oc> {
    let hash = sha256_file(bytes);
    let db = load(data_dir);
    let rec = db.get(&hash);
    match rec.and_then(|r| r.get("verdict")).and_then(Value::as_str) {
        Some("clean") => Ok(()),
        Some(_) => {
            let cats: Vec<String> = rec
                .and_then(|r| r["categories"].as_array())
                .map(|a| a.iter().filter_map(|c| c.as_str().map(String::from)).collect())
                .unwrap_or_default();
            Err(Oc {
                status: 422,
                msg: format!(
                    "Blocked: {rel} was flagged for {} and Roblox removes blood, gore and substances. Not uploaded. \
Fix: {}",
                    cats.join(", "),
                    fix_prompt(&cats)
                ),
            })
        }
        None => Err(Oc {
            status: 422,
            msg: format!(
                "Blocked: {rel} has not been checked for blood, gore or substances. Not uploaded. Open-Ro checks it itself when an AI that can look at images is available (the AI you chose in Settings, or a Gemini or OpenAI key saved there); otherwise have a reviewer who can see the image record the result with content_safety {{path, verdict:\"clean\"|\"flagged\", categories, notes}}."
            ),
        }),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp(tag: &str) -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("openro-cs-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn gory_requests_are_scrubbed() {
        let asks = [
            "axe warrior covered in blood with blood splatter and a gory wound",
            "decapitated knight, severed head, entrails, corpse on the ground",
            "hero drinking beer and smoking a cigarette, vape cloud, pills and a syringe",
            "Bloody-stained axe, BLOOD everywhere, cocaine and weed",
        ];
        for a in asks {
            assert!(!scan_text(a).is_empty(), "should flag: {a}");
            let g = guard_prompt(a);
            assert!(scan_text(&g).is_empty(), "left risky words in: {g}");
        }
    }

    #[test]
    fn smoking_and_drug_requests_are_scrubbed_before_generation() {
        let g = guard_prompt("Shikamaru lazily smoking a cigarette, vape cloud, cigar, tobacco pipe smoke, a joint of weed, pills");
        let body = g.to_lowercase();
        for w in ["smoking", "cigarette", "vape", "cigar", "tobacco", "weed", "pills"] {
            assert!(!body.contains(w), "{w} left in {body}");
        }
    }

    #[test]
    fn existing_no_blood_wording_is_left_alone() {
        let p = "strictly zero blood, zero gore, zero open wounds; no alcohol, drugs or smoking, without any cigarettes";
        assert!(scan_text(p).is_empty());
        assert!(guard_prompt(p).starts_with(p));
        assert!(!scan_text("hero, no weapons, but gore everywhere").is_empty());
    }

    #[test]
    fn the_fix_prompt_never_says_the_flagged_words() {
        let all: Vec<String> = ["blood", "gore", "violence", "substance", "other"].iter().map(|c| c.to_string()).collect();
        for cats in [vec![], all] {
            let g = guard_prompt(&fix_prompt(&cats)).to_lowercase();
            for w in ["blood", "gore", "wound", "violen", "alcohol", "drug", "corpse", "gory"] {
                assert!(!g.contains(w), "{w} in {g}");
            }
            assert!(g.contains("remove only") && g.contains("aura") && g.contains("grit"));
        }
    }

    #[test]
    fn the_fix_prompt_passes_the_chatgpt_drivers_camera_check() {
        let p = fix_prompt(&["blood".to_string()]);
        assert_eq!(crate::assets::prepare_character_prompt(&p).unwrap(), crate::assets::collapse_one_line(&p));
        let g = guard_prompt(&p);
        assert!(!g.contains('\n') && g.to_lowercase().contains("eye-level"));
    }

    #[test]
    fn grit_is_not_touched_and_the_fix_keeps_it() {
        let p = "grimy battle-worn warrior, dirt, soot, mud, scuffed armour, rough scars";
        assert!(scan_text(p).is_empty());
        assert!(guard_prompt(p).starts_with(p));
        assert!(fix_prompt(&[]).contains("grit"));
    }

    #[test]
    fn real_names_are_blocked_in_public_text_with_a_title_suggestion() {
        let e = require_titles("asset name", "naruto_card_v2").unwrap_err();
        assert!(e.msg.contains("Orange Shinobi") && e.status == 422);
        assert!(require_titles("pass", "Gojo VIP & Soul Society Pass").unwrap_err().msg.contains("Limitless Sorcerer"));
        assert_eq!(scan_names("Light Yagami in Konoha").len(), 2);
        let m = scan_names("Black Flash combo and Domain Expansion");
        assert_eq!(m.iter().map(|(n, t)| (n.as_str(), *t)).collect::<Vec<_>>(), vec![("black flash", "Void Spark"), ("domain expansion", "Realm Unfold")]);
        require_titles("pass", "Cursed Vessel Boost, Hidden Grove Map").unwrap();
        // whole words only
        assert!(scan_names("Narutomaki ramen").is_empty());
    }

    #[test]
    fn in_game_text_is_scanned_but_code_and_comments_are_not() {
        let src = "local naruto = 1 -- naruto fan\nlabel.Text = \"Naruto Boost\"\nprint('Welcome to Konoha')\n";
        let hits = scan_script_strings(src);
        assert_eq!(hits.iter().map(|h| (h.0, h.1.as_str())).collect::<Vec<_>>(), vec![(2, "naruto"), (3, "konoha")]);
    }

    #[test]
    fn harmless_words_survive_and_guard_is_idempotent() {
        let p = "pillar of fire, bloom, smoke and sparks, health potion, bleed-free aura";
        assert!(scan_text(p).is_empty());
        let g = guard_prompt(p);
        assert!(g.starts_with(p));
        assert_eq!(guard_prompt(&g), g);
    }

    #[test]
    fn upload_is_blocked_until_a_clean_review_exists() {
        let d = tmp("gate");
        let img = b"fake image bytes";
        let e = require_clean(&d, "art/axe.png", img).unwrap_err();
        assert!(e.msg.contains("has not been checked"));
        review(&d, img, "flagged", &["blood".into()], "red splatter on the axe").unwrap();
        let e = require_clean(&d, "art/axe.png", img).unwrap_err();
        assert!(e.msg.contains("flagged for blood") && e.msg.contains("sparks"));
        assert_eq!(e.status, 422);
        // the edited image has new bytes, so it needs its own review
        let edited = b"edited bytes";
        assert!(require_clean(&d, "art/axe.png", edited).is_err());
        review(&d, edited, "clean", &[], "").unwrap();
        require_clean(&d, "art/axe.png", edited).unwrap();
    }

    #[test]
    fn review_rejects_bad_input() {
        let d = tmp("bad");
        assert!(review(&d, b"x", "maybe", &[], "").is_err());
        assert!(review(&d, b"x", "flagged", &[], "").is_err());
        assert!(review(&d, b"x", "flagged", &["spooky".into()], "").is_err());
    }

    #[test]
    fn flagged_review_hands_back_the_minimal_edit_instruction() {
        let d = tmp("fix");
        let out = review(&d, b"y", "flagged", &["blood".into()], "").unwrap();
        let fix = out["fix"].as_str().unwrap();
        assert!(fix.contains("Remove only") && fix.contains("particles") && fix.contains("do not soften") && fix.contains("aura"));
    }

    #[test]
    fn red_tripwire_demands_an_explanation() {
        let px: Vec<[u8; 4]> = (0..32 * 32).map(|i| if i < 512 { [140, 10, 12, 255] } else { [40, 80, 200, 255] }).collect();
        let png = crate::png_io::encode_rgba(32, 32, &px);
        let share = scan_pixels(&png).expect("decodes");
        assert!(share > 0.4, "share {share}");
        let d = tmp("red");
        assert!(review(&d, &png, "clean", &[], "").is_err());
        review(&d, &png, "clean", &[], "red dragon scales, no blood").unwrap();
        require_clean(&d, "dragon.png", &png).unwrap();
    }

    #[test]
    fn pixel_art_splatter_clusters_and_vivid_crimson_are_caught_even_when_sparse() {
        // 64x64 sprite with steel sword + skin + 4 small vivid-crimson droplets (< 0.3% area)
        let mut px = vec![[0, 0, 0, 0]; 64 * 64];
        for y in 10..50 {
            for x in 10..50 {
                px[y * 64 + x] = [180, 185, 195, 255]; // steel/neutral background
            }
        }
        // 4 separate 1-pixel crimson droplets (#d41414) -> 4/1600 = 0.25% (< RED_NOTE_AT 0.3%)
        for (x, y) in [(14, 14), (20, 18), (28, 25), (36, 30)] {
            px[y * 64 + x] = [212, 20, 20, 255];
        }
        let png = crate::png_io::encode_rgba(64, 64, &px);
        let scan = scan_pixel_art(&png).expect("decodes");
        assert!(scan.pixel_art_likely);
        assert!(scan.blood_red_share < RED_NOTE_AT);
        assert_eq!(scan.splatter_clusters, 4);
        assert_eq!(scan.edge_splatter_pixels, 4);
        assert!(scan.needs_explanation);

        let d = tmp("pixel-splatter");
        assert!(review(&d, &png, "clean", &[], "").is_err());
        assert!(status(&d, &png)["needs_explanation"] == json!(true));
        assert_eq!(status(&d, &png)["pixel_art"]["splatter_clusters"], json!(4));
    }

    #[test]
    fn pixel_art_fire_and_solid_red_cape_do_not_trigger_splatter_clusters() {
        // 32x32 sprite with transparent bg, orange fire and 1 solid red cape block
        let mut px = vec![[0, 0, 0, 0]; 32 * 32];
        for y in 4..20 {
            for x in 4..20 {
                px[y * 32 + x] = [255, 130, 15, 255]; // bright orange fire
            }
        }
        for y in 20..28 {
            for x in 10..18 {
                px[y * 32 + x] = [190, 20, 25, 255]; // solid red cape surrounded by transparency/orange
            }
        }
        let png = crate::png_io::encode_rgba(32, 32, &px);
        let scan = scan_pixel_art(&png).expect("decodes");
        assert!(scan.pixel_art_likely);
        assert_eq!(scan.splatter_clusters, 1);
        assert_eq!(scan.edge_splatter_pixels, 0);
    }
}

#[cfg(test)]
mod prompts_name_no_category {
    use super::*;

    /// Naming a banned category in an image prompt, for or against, pulls the model toward it
    /// (and the ChatGPT driver refused prompts carrying a safety clause). Prompts get nothing added.
    #[test]
    fn clean_prompts_pass_through_untouched_and_outfits_are_never_mentioned() {
        let p = "heroic anime warrior with glowing aura, eye-level camera";
        assert_eq!(guard_prompt(p), p);
        let g = guard_prompt("busty nude girl in a skimpy bikini with a sword, lingerie, topless").to_lowercase();
        for w in ["nude", "bikini", "lingerie", "topless", "skimpy", "busty"] {
            assert!(!g.contains(w), "{w} left in {g}");
        }
        for rule in [crate::ui_kit::SAFE_ART_RULE, crate::assets::ensure_roblox_safe_prompt("a gold coin icon").as_str()] {
            let low = rule.to_lowercase();
            for w in ["blood", "gore", "smok", "drug", "alcohol", "outfit", "nude", "revealing"] {
                assert!(!low.contains(w), "{w} in {rule}");
            }
        }
    }
}
