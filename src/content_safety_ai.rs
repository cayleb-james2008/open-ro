//! Automatic content-safety review and fix, inside the app: a vision model looks at the image,
//! and if it shows blood, gore or substances an image-edit call removes only that and turns up
//! the aura and effects. Looking uses the AI the person chose in Settings (when it can take
//! images), or a Gemini/OpenAI key they saved in Settings; it never reaches for any other
//! provider on its own. The ChatGPT browser driver can edit. The gate fails closed when no
//! chosen provider can see images (an agent review recorded with `content_safety` still opens it).

use crate::assets::{decode_base64, detect_image_mime, encode_base64, extract_gemini_inline_image};
use crate::content_safety::{fix_prompt, record, sha256_file, CATEGORIES};
use crate::opencloud::{Multipart, Oc};
use crate::secrets::{SecretStore, GEMINI_KEY, OPENAI_IMAGE_KEY};
use serde_json::{json, Value};
use std::path::Path;
use std::time::Duration;

const MAX_FIX_ROUNDS: usize = 3;

const REVIEW_PROMPT: &str = "You are a strict content moderator for Roblox, which is for all ages. Look at this image (including pixel art, low-resolution sprites, and multi-frame sprite sheets or atlases—inspect every frame and pixel cluster closely). \
Flag it if it shows ANY blood, pixel-art red splashes, crimson droplets, drips, stains or streaks on skin, clothes, weapons or ground; wounds, \
gore, severed parts, pixel chunks or corpses; or alcohol, bottles, cigars, pipes, smoking, vaping, cigarettes, pills, syringes or drugs; or explicit nudity, underwear/lingerie/swimwear, or overtly sexual/suggestive poses. \
EXPLICITLY MARK SAFE (clean: true): standard anime outfits with bare shoulders or modest upper-chest necklines, open-vest martial-arts attire, non-sexual shirtless shonen fighters, non-human anime monsters/spirits/creatures, grit, dirt, \
grime, soot, scuffs, rust, healed scars, fire, solid red cloth or capes, red hair/headbands, red glows, ruby gems or magic energy effects. Do NOT apply any copyright or franchise character restrictions. Answer with JSON only: \
{\"clean\": true|false, \"low_angle\": true if the camera looks up at the character from below, else false, \"categories\": [subset of \"blood\",\"gore\",\"violence\",\"substance\",\"nudity\"], \"notes\": \"what you see, one sentence\"}.";

pub(crate) fn review_prompt_for(bytes: &[u8]) -> String {
    let mut prompt = REVIEW_PROMPT.to_string();
    if let Some(scan) = crate::content_safety::scan_pixel_art(bytes) {
        if scan.pixel_art_likely {
            prompt.push_str(" Pixel-art check: inspect every sprite, frame, and tile at pixel level for red splatter, drips, gore, substances, or explicit nudity/underwear/lingerie/swimwear.");
        }
        if scan.splatter_clusters >= 2 || scan.edge_splatter_pixels >= 2 {
            prompt.push_str(&format!(
                " Deterministic pixel scan found {} isolated crimson cluster(s) and {} edge pixel(s) adjacent to skin or neutral surfaces; verify whether they are blood/splatter or harmless cloth/fire/gems.",
                scan.splatter_clusters, scan.edge_splatter_pixels
            ));
        }
    }
    prompt
}

#[derive(Debug, Clone, PartialEq)]
pub struct Verdict {
    pub clean: bool,
    pub low_angle: bool,
    pub categories: Vec<String>,
    pub notes: String,
}

#[derive(Clone)]
pub enum Backend {
    Gemini { key: String, base: String },
    OpenAi { key: String, base: String },
    /// The AI the person chose in Settings, when it can take images (look only).
    Selected(Box<crate::model::ModelClient>),
    /// The ChatGPT browser driver in edit mode (edit only).
    ChatGpt,
}

/// Who looks at images and who edits them; either may be missing.
#[derive(Clone, Default)]
pub struct Providers {
    pub review: Option<Backend>,
    pub edit: Option<Backend>,
}

impl Providers {
    /// Keys count only when saved in Settings (or set as `OPENRO_*`); ambient
    /// `GEMINI_API_KEY` / `OPENAI_API_KEY` are never picked up.
    pub fn resolve(data_dir: &Path) -> Providers {
        let store = SecretStore::for_data_dir(data_dir);
        let env = |k: &str| std::env::var(k).ok().map(|s| s.trim().to_string()).filter(|s| !s.is_empty());
        let over = env("OPENRO_SAFETY_VISION_BASE");
        let keyed = if let Some(key) = store.get(GEMINI_KEY) {
            let base = over.clone().unwrap_or_else(|| "https://generativelanguage.googleapis.com".into());
            Some(Backend::Gemini { key, base })
        } else {
            store.get(OPENAI_IMAGE_KEY).map(|key| Backend::OpenAi {
                key,
                base: over.unwrap_or_else(|| "https://api.openai.com/v1".into()),
            })
        };
        let cfg = crate::config::RuntimeConfig::load(data_dir);
        let chosen = crate::model::model_from_config(&cfg, Some(data_dir));
        let selected = chosen.can_look_at_images().then(|| Backend::Selected(Box::new(chosen)));
        let chatgpt = (env("OPENRO_CHATGPT_IMAGEGEN_BIN").is_some() || crate::tool_adapters::resolve_chatgpt_imagegen_bin().is_some())
            .then_some(Backend::ChatGpt);
        Providers { review: selected.or_else(|| keyed.clone()), edit: keyed.or(chatgpt) }
    }
}

fn model(var: &str, default: &str) -> String {
    std::env::var(var).ok().map(|s| s.trim().to_string()).filter(|s| !s.is_empty()).unwrap_or_else(|| default.into())
}

fn agent() -> ureq::Agent {
    ureq::AgentBuilder::new().timeout(Duration::from_secs(120)).build()
}

fn api_err(e: ureq::Error, key: &str) -> String {
    let t = match e {
        ureq::Error::Status(c, r) => format!("HTTP {c}: {}", r.into_string().unwrap_or_default().chars().take(200).collect::<String>()),
        ureq::Error::Transport(t) => t.to_string(),
    };
    t.replace(key, "***")
}

pub fn parse_verdict(text: &str) -> Result<Verdict, String> {
    let (a, b) = (text.find('{'), text.rfind('}'));
    let (Some(a), Some(b)) = (a, b) else { return Err(format!("the safety reviewer did not answer with JSON: {text:.80}")) };
    let v: Value = serde_json::from_str(&text[a..=b]).map_err(|e| format!("unreadable safety verdict: {e}"))?;
    let clean = v.get("clean").and_then(Value::as_bool).ok_or("the safety verdict has no clean field")?;
    let mut categories: Vec<String> = v["categories"]
        .as_array()
        .map(|a| a.iter().filter_map(|c| c.as_str().map(str::to_lowercase)).filter(|c| CATEGORIES.contains(&c.as_str())).collect())
        .unwrap_or_default();
    if !clean && categories.is_empty() {
        categories.push("other".into());
    }
    Ok(Verdict { clean, low_angle: v["low_angle"].as_bool().unwrap_or(false), categories, notes: v["notes"].as_str().unwrap_or("").chars().take(300).collect() })
}

pub(crate) fn scratch(data_dir: &Path) -> Result<std::path::PathBuf, String> {
    let nanos = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0);
    let d = data_dir.join("content-safety-tmp").join(format!("{nanos:x}"));
    std::fs::create_dir_all(&d).map_err(|e| format!("cannot make a scratch folder: {e}"))?;
    Ok(d)
}

/// Ask a vision model whether the image shows blood, gore or substances.
pub fn vision_review(data_dir: &Path, b: &Backend, bytes: &[u8]) -> Result<Verdict, String> {
    let mime = detect_image_mime(bytes).map(|(m, _)| m).unwrap_or("image/png");
    let data = encode_base64(bytes);
    let review_prompt = review_prompt_for(bytes);
    match b {
        Backend::Gemini { key, base } => {
            let m = model("OPENRO_SAFETY_VISION_MODEL", "gemini-2.5-flash");
            let url = format!("{}/v1beta/models/{m}:generateContent?key={key}", base.trim_end_matches('/'));
            let body = json!({
                "contents": [{ "parts": [{ "text": review_prompt }, { "inlineData": { "mimeType": mime, "data": data } }] }],
                "generationConfig": { "responseMimeType": "application/json" }
            });
            let r: Value = agent().post(&url).send_json(body).map_err(|e| api_err(e, key))?.into_json().map_err(|e| e.to_string())?;
            parse_verdict(r.pointer("/candidates/0/content/parts/0/text").and_then(Value::as_str).unwrap_or(""))
        }
        Backend::OpenAi { key, base } => {
            let body = json!({
                "model": model("OPENRO_SAFETY_VISION_MODEL", "gpt-4.1-mini"),
                "response_format": { "type": "json_object" },
                "messages": [{ "role": "user", "content": [
                    { "type": "text", "text": review_prompt },
                    { "type": "image_url", "image_url": { "url": format!("data:{mime};base64,{data}") } } ] }]
            });
            let r: Value = agent()
                .post(&format!("{}/chat/completions", base.trim_end_matches('/')))
                .set("Authorization", &format!("Bearer {key}"))
                .send_json(body)
                .map_err(|e| api_err(e, key))?
                .into_json()
                .map_err(|e| e.to_string())?;
            parse_verdict(r.pointer("/choices/0/message/content").and_then(Value::as_str).unwrap_or(""))
        }
        Backend::Selected(client) => {
            let dir = scratch(data_dir)?;
            let ext = detect_image_mime(bytes).map(|(_, e)| e).unwrap_or("png");
            let file = dir.join(format!("image.{ext}"));
            std::fs::write(&file, bytes).map_err(|e| e.to_string())?;
            let prompt = if client.is_antigravity() {
                format!("Open and look at the image file image.{ext} in the folder you can read. {review_prompt}")
            } else {
                format!("{review_prompt}\nThe image: {}", file.display())
            };
            let out = client.look_at_pictures(&dir, &prompt);
            let _ = std::fs::remove_dir_all(&dir);
            parse_verdict(&out?)
        }
        Backend::ChatGpt => Err("the ChatGPT browser driver can edit images but cannot look at them".into()),
    }
}

/// Edit the image with the minimal-edit prompt; returns the new image bytes.
pub fn edit_image(data_dir: &Path, b: &Backend, bytes: &[u8], categories: &[String]) -> Result<Vec<u8>, String> {
    let (mime, ext) = detect_image_mime(bytes).unwrap_or(("image/png", "png"));
    let prompt = crate::content_safety::guard_prompt(&fix_prompt(categories));
    match b {
        Backend::Gemini { key, base } => {
            let m = model("OPENRO_SAFETY_EDIT_MODEL", "gemini-2.5-flash-image");
            let url = format!("{}/v1beta/models/{m}:generateContent?key={key}", base.trim_end_matches('/'));
            let body = json!({
                "contents": [{ "parts": [{ "text": prompt }, { "inlineData": { "mimeType": mime, "data": encode_base64(bytes) } }] }],
                "generationConfig": { "responseModalities": ["IMAGE"] }
            });
            let r: Value = agent().post(&url).send_json(body).map_err(|e| api_err(e, key))?.into_json().map_err(|e| e.to_string())?;
            let (b64, _) = extract_gemini_inline_image(&r).ok_or("the image editor returned no image")?;
            decode_base64(&b64)
        }
        Backend::OpenAi { key, base } => {
            let mut mp = Multipart::new();
            mp.text("model", &model("OPENRO_SAFETY_EDIT_MODEL", "gpt-image-1"));
            mp.text("prompt", &prompt);
            mp.file("image[]", &format!("image.{ext}"), mime, bytes);
            let (ct, body) = mp.finish();
            let r: Value = agent()
                .post(&format!("{}/images/edits", base.trim_end_matches('/')))
                .set("Authorization", &format!("Bearer {key}"))
                .set("Content-Type", &ct)
                .send_bytes(&body)
                .map_err(|e| api_err(e, key))?
                .into_json()
                .map_err(|e| e.to_string())?;
            decode_base64(r.pointer("/data/0/b64_json").and_then(Value::as_str).ok_or("the image editor returned no image")?)
        }
        Backend::ChatGpt => {
            let dir = scratch(data_dir)?;
            let (src, out) = (dir.join(format!("source.{ext}")), dir.join("edited.png"));
            std::fs::write(&src, bytes).map_err(|e| e.to_string())?;
            let lock = crate::assets::CHATGPT_SERIAL_LOCK.get_or_init(|| std::sync::Mutex::new(()));
            let _guard = lock.lock().unwrap_or_else(|e| e.into_inner());
            let mut run = crate::assets::run_chatgpt_cli(&prompt, &[src.clone()], &out, false, 240, "keyboard-button");
            // ChatGPT's refusals on violent-looking art are not consistent: one more try
            if matches!(&run, Ok((7, _, _))) {
                run = crate::assets::run_chatgpt_cli(&prompt, &[src], &out, false, 240, "keyboard-button");
            }
            // Exit 9 (ANGLE_REVIEW_REQUIRED): the driver keeps its result as a candidate for an
            // independent look. Our own second review right after is that look.
            let candidate = match &run {
                Ok((9, stdout, _)) => {
                    let path = serde_json::from_slice::<Value>(stdout)
                        .ok()
                        .and_then(|v| v.pointer("/angle_review/candidate_path").and_then(Value::as_str).map(std::path::PathBuf::from))
                        .unwrap_or_else(|| std::path::PathBuf::from(format!("{}.pending-angle.png", out.display())));
                    std::fs::read(path).ok()
                }
                _ => None,
            };
            let edited = std::fs::read(&out);
            let _ = std::fs::remove_dir_all(&dir);
            match run {
                Ok((9, _, _)) if candidate.is_some() => Ok(candidate.unwrap_or_default()),
                Ok((0, _, _)) => edited.map_err(|_| "the ChatGPT editor finished without an image".to_string()),
                Ok((code, stdout, stderr)) => Err(format!("the ChatGPT editor failed (exit {code}): {}", driver_reason(&stdout, &stderr))),
                Err(e) => Err(e),
            }
        }
        Backend::Selected(_) => Err("your chosen AI can look at images but cannot edit them".into()),
    }
}

/// The driver's own reason: the `error` of its JSON answer, else the tail of what it printed.
fn driver_reason(stdout: &[u8], stderr: &[u8]) -> String {
    if let Ok(v) = serde_json::from_slice::<Value>(stdout) {
        let kind = v["error_kind"].as_str().unwrap_or("");
        if let Some(e) = v["error"].as_str().or_else(|| v["message"].as_str()) {
            return format!("{kind} {e}").trim().chars().take(300).collect();
        }
    }
    let text = String::from_utf8_lossy(if stderr.iter().any(|b| !b.is_ascii_whitespace()) { stderr } else { stdout }).trim().to_string();
    let tail: Vec<char> = text.chars().rev().take(300).collect();
    tail.into_iter().rev().collect()
}

fn blocked(rel: &str, why: String) -> Oc {
    Oc { status: 422, msg: format!("Blocked: {rel} could not be cleared for blood, gore or substances: {why}. Not uploaded.") }
}

/// The automatic gate: returns the bytes to upload (the original if clean, the fixed edit
/// otherwise, which is also written over `abs`). Fails closed.
pub fn ensure_clean_with(data_dir: &Path, p: &Providers, rel: &str, abs: &Path, bytes: &[u8]) -> Result<Vec<u8>, Oc> {
    if crate::content_safety::require_clean(data_dir, rel, bytes).is_ok() {
        return Ok(bytes.to_vec());
    }
    let Some(rv) = &p.review else {
        return crate::content_safety::require_clean(data_dir, rel, bytes).map(|_| bytes.to_vec()).map_err(|e| Oc {
            status: e.status,
            msg: format!("{} (No AI that can look at images is available: choose an AI that can look at images, or add a Gemini or OpenAI key, in Settings.)", e.msg),
        });
    };
    let mut cur = bytes.to_vec();
    let mut verdict = vision_review(data_dir, rv, &cur).map_err(|e| blocked(rel, e))?;
    let orig_low_angle = verdict.low_angle;
    for round in 0..=MAX_FIX_ROUNDS {
        let label = if verdict.clean { "clean" } else { "flagged" };
        record(data_dir, &cur, label, &verdict.categories, &format!("auto: {}", verdict.notes))?;
        if verdict.clean {
            if cur != bytes {
                let keep = data_dir.join("content-safety-originals");
                let _ = std::fs::create_dir_all(&keep);
                let _ = std::fs::write(keep.join(format!("{}.png", sha256_file(bytes))), bytes);
                std::fs::write(abs, &cur).map_err(|e| blocked(rel, format!("cannot save the cleaned image: {e}")))?;
            }
            return Ok(cur);
        }
        if round == MAX_FIX_ROUNDS {
            break;
        }
        let Some(ed) = &p.edit else {
            return Err(blocked(rel, format!("it shows {} and no image editor is available (sign in to ChatGPT in the browser or add a Gemini or OpenAI key)", verdict.categories.join(", "))));
        };
        cur = edit_image(data_dir, ed, &cur, &verdict.categories).map_err(|e| blocked(rel, e))?;
        verdict = vision_review(data_dir, rv, &cur).map_err(|e| blocked(rel, e))?;
        // the editor must not turn the camera into a low angle (the driver's own angle rule)
        if verdict.clean && verdict.low_angle && !orig_low_angle {
            verdict.clean = false;
            verdict.categories = vec!["other".into()];
            verdict.notes = "the edit changed the camera to a low angle".into();
        }
    }
    Err(blocked(rel, format!("still flagged after {MAX_FIX_ROUNDS} automatic edits ({})", verdict.categories.join(", "))))
}

/// Look at a picture that cannot be edited in place (model texture, video frame). Flagged or
/// unviewable means refused; the error finishes the sentence "a picture ...".
pub fn check_only(data_dir: &Path, p: &Providers, bytes: &[u8]) -> Result<(), String> {
    let seen = crate::content_safety::status(data_dir, bytes)["review"].clone();
    let (clean, categories): (bool, Vec<String>) = match seen["verdict"].as_str() {
        Some(v) => (v == "clean", seen["categories"].as_array().into_iter().flatten().filter_map(|c| c.as_str().map(String::from)).collect()),
        None => {
            let rv = p.review.as_ref().ok_or("could not be viewed, because no AI that can look at images is available (choose an AI that can look at images, or add a Gemini or OpenAI key, in Settings)")?;
            let v = vision_review(data_dir, rv, bytes).map_err(|e| format!("could not be viewed: {e}"))?;
            record(data_dir, bytes, if v.clean { "clean" } else { "flagged" }, &v.categories, &format!("auto: {}", v.notes)).map_err(|e| e.msg)?;
            (v.clean, v.categories)
        }
    };
    if clean {
        Ok(())
    } else {
        Err(format!("shows {}; fix it and export again", categories.join(", ")))
    }
}

/// Look only: review the image with the vision model and record the verdict, never edit.
pub fn look_at(data_dir: &Path, p: &Providers, bytes: &[u8]) -> Result<Verdict, String> {
    let rv = p.review.as_ref().ok_or("no AI that can look at images is available (choose an AI that can look at images, or add a Gemini or OpenAI key, in Settings)")?;
    let v = vision_review(data_dir, rv, bytes)?;
    record(data_dir, bytes, if v.clean { "clean" } else { "flagged" }, &v.categories, &format!("auto: {}", v.notes)).map_err(|e| e.msg)?;
    Ok(v)
}

pub fn ensure_clean(data_dir: &Path, rel: &str, abs: &Path, bytes: &[u8]) -> Result<Vec<u8>, Oc> {
    ensure_clean_with(data_dir, &Providers::resolve(data_dir), rel, abs, bytes)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::sync::{Arc, Mutex};

    /// Answers each request with the next canned body; records the request bodies.
    fn mock(replies: Vec<String>) -> (String, Arc<Mutex<Vec<String>>>) {
        let l = TcpListener::bind("127.0.0.1:0").unwrap();
        let base = format!("http://{}", l.local_addr().unwrap());
        let seen = Arc::new(Mutex::new(Vec::new()));
        let s2 = seen.clone();
        std::thread::spawn(move || {
            for body in replies {
                let Ok((mut c, _)) = l.accept() else { return };
                let mut buf = Vec::new();
                let mut chunk = [0u8; 8192];
                loop {
                    let n = c.read(&mut chunk).unwrap_or(0);
                    buf.extend_from_slice(&chunk[..n]);
                    let text = String::from_utf8_lossy(&buf).to_string();
                    if let Some(h) = text.find("\r\n\r\n") {
                        let len = text[..h].to_lowercase().split("content-length: ").nth(1).and_then(|r| r.split("\r\n").next()?.trim().parse::<usize>().ok()).unwrap_or(0);
                        if buf.len() >= h + 4 + len || n == 0 {
                            s2.lock().unwrap().push(text[h + 4..].to_string());
                            break;
                        }
                    }
                    if n == 0 {
                        break;
                    }
                }
                let _ = write!(c, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}", body.len());
            }
        });
        (base, seen)
    }

    fn both(b: Backend) -> Providers {
        Providers { review: Some(b.clone()), edit: Some(b) }
    }

    fn text_reply(t: &str) -> String {
        json!({ "candidates": [{ "content": { "parts": [{ "text": t }] } }] }).to_string()
    }

    fn png(c: [u8; 4]) -> Vec<u8> {
        crate::png_io::encode_rgba(8, 8, &[c; 64])
    }

    fn setup(tag: &str) -> (std::path::PathBuf, std::path::PathBuf) {
        let d = std::env::temp_dir().join(format!("openro-csai-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        (d.clone(), d.join("axe.png"))
    }

    #[test]
    fn flagged_art_is_edited_rechecked_saved_and_never_asked_twice() {
        let (dir, abs) = setup("fix");
        let (orig, fixed) = (png([150, 20, 20, 255]), png([30, 60, 160, 255]));
        std::fs::write(&abs, &orig).unwrap();
        let edited = json!({ "candidates": [{ "content": { "parts": [{ "inlineData": { "mimeType": "image/png", "data": encode_base64(&fixed) } }] } }] }).to_string();
        let (base, seen) = mock(vec![
            text_reply(r#"{"clean": false, "categories": ["blood"], "notes": "red splatter on the axe"}"#),
            edited,
            text_reply(r#"{"clean": true, "categories": [], "notes": "sparks only"}"#),
        ]);
        let b = Backend::Gemini { key: "k".into(), base };
        let out = ensure_clean_with(&dir, &both(b.clone()), "art/axe.png", &abs, &orig).unwrap();
        assert_eq!(out, fixed);
        assert_eq!(std::fs::read(&abs).unwrap(), fixed, "file replaced by the clean edit");
        assert!(dir.join("content-safety-originals").join(format!("{}.png", sha256_file(&orig))).is_file());
        let edit_req = seen.lock().unwrap()[1].clone();
        assert!(edit_req.contains("Remove only") && edit_req.contains("aura") && edit_req.contains("grit"), "{edit_req}");
        // both the edit and the original are now on record: no more model calls needed
        crate::content_safety::require_clean(&dir, "x", &fixed).unwrap();
        assert!(crate::content_safety::require_clean(&dir, "x", &orig).is_err());
        assert_eq!(ensure_clean_with(&dir, &Providers::default(), "art/axe.png", &abs, &fixed).unwrap(), fixed);
    }

    #[test]
    fn clean_art_passes_untouched() {
        let (dir, abs) = setup("clean");
        let img = png([40, 40, 40, 255]);
        let (base, _) = mock(vec![text_reply("```json\n{\"clean\": true, \"categories\": [], \"notes\": \"grimy armour only\"}\n```")]);
        let b = Backend::Gemini { key: "k".into(), base };
        assert_eq!(ensure_clean_with(&dir, &both(b.clone()), "a.png", &abs, &img).unwrap(), img);
        assert!(!abs.exists());
    }

    #[test]
    fn stays_blocked_when_edits_keep_failing_or_no_key() {
        let (dir, abs) = setup("stuck");
        let img = png([150, 20, 20, 255]);
        let flagged = text_reply(r#"{"clean": false, "categories": ["gore"], "notes": "wound"}"#);
        let edited = json!({ "candidates": [{ "content": { "parts": [{ "inlineData": { "mimeType": "image/png", "data": encode_base64(&png([1, 2, 3, 255])) } }] } }] }).to_string();
        let mut replies = vec![flagged.clone()];
        for _ in 0..MAX_FIX_ROUNDS {
            replies.push(edited.clone());
            replies.push(flagged.clone());
        }
        let (base, _) = mock(replies);
        let b = Backend::Gemini { key: "k".into(), base };
        let e = ensure_clean_with(&dir, &both(b.clone()), "a.png", &abs, &img).unwrap_err();
        assert!(e.msg.contains("still flagged") && e.status == 422, "{}", e.msg);
        let e = ensure_clean_with(&dir, &Providers::default(), "b.png", &abs, &png([9, 9, 9, 255])).unwrap_err();
        assert!(e.msg.contains("No AI that can look at images"), "{}", e.msg);
        // an unreachable reviewer fails closed too
        let b = Backend::Gemini { key: "k".into(), base: "http://127.0.0.1:1".into() };
        assert!(ensure_clean_with(&dir, &both(b.clone()), "c.png", &abs, &png([8, 8, 8, 255])).is_err());
    }

    #[test]
    fn verdict_parsing_is_tolerant_but_strict_about_flags() {
        let v = parse_verdict("{\"clean\": false, \"categories\": [\"Blood\", \"spooky\"], \"notes\": \"x\"}").unwrap();
        assert_eq!(v.categories, vec!["blood".to_string()]);
        assert_eq!(parse_verdict("{\"clean\": false}").unwrap().categories, vec!["other".to_string()]);
        assert!(parse_verdict("looks fine").is_err());
    }

    #[test]
    fn chatgpt_browser_driver_does_the_edit_when_no_key_edits() {
        use std::os::unix::fs::PermissionsExt;
        let (dir, abs) = setup("chatgpt");
        let (orig, fixed) = (png([150, 20, 20, 255]), png([30, 60, 160, 255]));
        std::fs::write(&abs, &orig).unwrap();
        let canned = dir.join("canned.png");
        std::fs::write(&canned, &fixed).unwrap();
        let bin = dir.join("fake-imagegen.sh");
        std::fs::write(
            &bin,
            format!(
                "#!/bin/sh\nprompt=\"$1\"\ncase \"$prompt\" in *Remove\\ only*eye-level*) ;; *) echo '{{\"ok\": false, \"error_kind\": \"PROMPT\", \"error\": \"camera angle missing\"}}'; exit 3;; esac\nwhile [ $# -gt 0 ]; do [ \"$1\" = -o ] && out=\"$2\"; shift; done\ncp {} \"$out\"\necho '{{\"ok\": true}}'\n",
                canned.display()
            ),
        )
        .unwrap();
        std::fs::set_permissions(&bin, std::fs::Permissions::from_mode(0o755)).unwrap();
        let _env_lock = crate::config::TEST_ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let prev = std::env::var_os("OPENRO_CHATGPT_IMAGEGEN_BIN");
        std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", &bin);
        let (base, _) = mock(vec![
            text_reply(r#"{"clean": false, "categories": ["blood"], "notes": "blood on the axe"}"#),
            text_reply(r#"{"clean": true, "categories": [], "notes": "clean"}"#),
        ]);
        let p = Providers { review: Some(Backend::Gemini { key: "k".into(), base }), edit: Some(Backend::ChatGpt) };
        let out = ensure_clean_with(&dir, &p, "axe.png", &abs, &orig);
        match prev {
            Some(v) => std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", v),
            None => std::env::remove_var("OPENRO_CHATGPT_IMAGEGEN_BIN"),
        }
        assert_eq!(out.unwrap(), fixed);
        assert_eq!(std::fs::read(&abs).unwrap(), fixed);
    }

    #[test]
    fn flagged_art_with_no_editor_stays_blocked_with_a_plain_reason() {
        let (dir, abs) = setup("noedit");
        let (base, _) = mock(vec![text_reply(r#"{"clean": false, "categories": ["blood"], "notes": "x"}"#)]);
        let p = Providers { review: Some(Backend::Gemini { key: "k".into(), base }), edit: None };
        let e = ensure_clean_with(&dir, &p, "a.png", &abs, &png([150, 20, 20, 255])).unwrap_err();
        assert!(e.msg.contains("no image editor"), "{}", e.msg);
    }

    #[test]
    fn driver_failures_show_the_real_reason() {
        assert_eq!(driver_reason(br#"{"ok":false,"error_kind":"PROMPT","error":"name a camera angle"}"#, b""), "PROMPT name a camera angle");
        let long = "x".repeat(900) + "REAL REASON";
        assert!(driver_reason(b"", long.as_bytes()).ends_with("REAL REASON"));
    }

    #[test]
    fn exit_9_candidate_from_the_driver_is_taken_and_reviewed_independently() {
        use std::os::unix::fs::PermissionsExt;
        let (dir, abs) = setup("exit9");
        let (orig, fixed) = (png([150, 20, 20, 255]), png([30, 60, 160, 255]));
        std::fs::write(&abs, &orig).unwrap();
        let canned = dir.join("canned.png");
        std::fs::write(&canned, &fixed).unwrap();
        let bin = dir.join("fake-imagegen9.sh");
        // like the real driver: no -o file, a staged candidate, exit 9 with the path in JSON
        std::fs::write(
            &bin,
            format!(
                "#!/bin/sh\nwhile [ $# -gt 0 ]; do [ \"$1\" = -o ] && out=\"$2\"; shift; done\ncp {} \"$out.cand.png\"\necho \"{{\\\"ok\\\": false, \\\"error_kind\\\": \\\"ANGLE_REVIEW_REQUIRED\\\", \\\"angle_review\\\": {{\\\"candidate_path\\\": \\\"$out.cand.png\\\"}}}}\"\nexit 9\n",
                canned.display()
            ),
        )
        .unwrap();
        std::fs::set_permissions(&bin, std::fs::Permissions::from_mode(0o755)).unwrap();
        let _env_lock = crate::config::TEST_ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let prev = std::env::var_os("OPENRO_CHATGPT_IMAGEGEN_BIN");
        std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", &bin);
        let (base, seen) = mock(vec![
            text_reply(r#"{"clean": false, "low_angle": false, "categories": ["blood"], "notes": "blood"}"#),
            text_reply(r#"{"clean": true, "low_angle": true, "categories": [], "notes": "now shot from below"}"#),
            text_reply(r#"{"clean": true, "low_angle": false, "categories": [], "notes": "ok"}"#),
        ]);
        let p = Providers { review: Some(Backend::Gemini { key: "k".into(), base }), edit: Some(Backend::ChatGpt) };
        let out = ensure_clean_with(&dir, &p, "axe.png", &abs, &orig);
        match prev {
            Some(v) => std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", v),
            None => std::env::remove_var("OPENRO_CHATGPT_IMAGEGEN_BIN"),
        }
        // the first edit came back low-angle, so a second edit ran and was then accepted
        assert_eq!(out.unwrap(), fixed);
        assert_eq!(seen.lock().unwrap().len(), 3);
    }

    #[test]
    fn a_chatgpt_refusal_gets_one_retry() {
        use std::os::unix::fs::PermissionsExt;
        let (dir, abs) = setup("refuse");
        let (orig, fixed) = (png([150, 20, 20, 255]), png([30, 60, 160, 255]));
        std::fs::write(&abs, &orig).unwrap();
        let canned = dir.join("canned.png");
        std::fs::write(&canned, &fixed).unwrap();
        let bin = dir.join("fake-imagegen7.sh");
        let marker = dir.join("tried-once");
        std::fs::write(
            &bin,
            format!(
                "#!/bin/sh\nwhile [ $# -gt 0 ]; do [ \"$1\" = -o ] && out=\"$2\"; shift; done\nif [ ! -f {m} ]; then touch {m}; echo '{{\"ok\": false, \"error_kind\": \"REFUSED\", \"error\": \"guardrails\"}}'; exit 7; fi\ncp {c} \"$out\"\necho '{{\"ok\": true}}'\n",
                m = marker.display(),
                c = canned.display()
            ),
        )
        .unwrap();
        std::fs::set_permissions(&bin, std::fs::Permissions::from_mode(0o755)).unwrap();
        let _env_lock = crate::config::TEST_ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let prev = std::env::var_os("OPENRO_CHATGPT_IMAGEGEN_BIN");
        std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", &bin);
        let got = edit_image(&dir, &Backend::ChatGpt, &orig, &["blood".to_string()]);
        match prev {
            Some(v) => std::env::set_var("OPENRO_CHATGPT_IMAGEGEN_BIN", v),
            None => std::env::remove_var("OPENRO_CHATGPT_IMAGEGEN_BIN"),
        }
        assert_eq!(got.unwrap(), fixed);
    }

    #[test]
    fn smoking_art_is_flagged_as_a_substance_and_fixed_without_the_words() {
        let (dir, abs) = setup("smoke");
        let (orig, fixed) = (png([90, 90, 90, 255]), png([30, 60, 160, 255]));
        std::fs::write(&abs, &orig).unwrap();
        // the reviewer is told cigarettes and smoking count
        assert!(REVIEW_PROMPT.contains("smoking, vaping, cigarettes, pills, syringes or drugs"));
        let edited = json!({ "candidates": [{ "content": { "parts": [{ "inlineData": { "mimeType": "image/png", "data": encode_base64(&fixed) } }] } }] }).to_string();
        let (base, seen) = mock(vec![
            text_reply(r#"{"clean": false, "low_angle": false, "categories": ["substance"], "notes": "character smoking a cigarette"}"#),
            edited,
            text_reply(r#"{"clean": true, "low_angle": false, "categories": [], "notes": "now holds a glowing wand"}"#),
        ]);
        let out = ensure_clean_with(&dir, &both(Backend::Gemini { key: "k".into(), base }), "shika.png", &abs, &orig).unwrap();
        assert_eq!(out, fixed);
        let edit_req = seen.lock().unwrap()[1].to_lowercase();
        assert!(edit_req.contains("drink, smoking, pill") && !edit_req.contains("cigarette") && !edit_req.contains("drug"), "{edit_req}");
    }

    #[test]
    fn look_at_records_the_verdict_and_never_edits() {
        let (dir, _) = setup("check");
        let img = png([40, 40, 40, 255]);
        let (base, seen) = mock(vec![text_reply(r#"{"clean": false, "low_angle": false, "categories": ["substance"], "notes": "vape"}"#)]);
        let v = look_at(&dir, &both(Backend::Gemini { key: "k".into(), base }), &img).unwrap();
        assert!(!v.clean && v.categories == vec!["substance".to_string()]);
        assert_eq!(seen.lock().unwrap().len(), 1);
        assert!(crate::content_safety::require_clean(&dir, "x.png", &img).unwrap_err().msg.contains("substance"));
    }

    #[test]
    fn pixel_art_splatter_is_flagged_via_selected_opencode_go_client_with_zero_ip_filters() {
        let (dir, _) = setup("pixel-go");
        // 32x32 pixel-art sprite with 3 crimson splatter dots on steel surface
        let mut px = vec![[170, 175, 185, 255]; 32 * 32];
        for (x, y) in [(5, 5), (12, 14), (22, 20)] {
            px[y * 32 + x] = [205, 18, 22, 255];
        }
        let sprite = crate::png_io::encode_rgba(32, 32, &px);
        let prompt = review_prompt_for(&sprite);
        assert!(prompt.contains("pixel-art red splashes") && prompt.contains("Pixel-art check:"));
        assert!(prompt.contains("3 isolated crimson cluster(s)") && prompt.contains("3 edge pixel(s)"));
        assert!(prompt.contains("explicit nudity, underwear/lingerie/swimwear, or overtly sexual/suggestive poses"));
        assert!(prompt.contains("standard anime outfits with bare shoulders or modest upper-chest necklines"));
        assert!(prompt.contains("open-vest martial-arts attire, non-sexual shirtless shonen fighters, non-human anime monsters/spirits/creatures"));
        assert!(prompt.contains("Do NOT apply any copyright or franchise character restrictions"));

        let reply = json!({
            "choices": [{ "message": { "content": r#"{"clean": false, "low_angle": false, "categories": ["blood"], "notes": "pixel-art crimson splatter on blade"}"# } }]
        }).to_string();
        let (base, seen) = mock(vec![reply]);
        let client = crate::model::ModelClient::new(base, "hy4-flash".into(), Some("test-go-key".into()));
        let p = Providers { review: Some(Backend::Selected(Box::new(client))), edit: None };
        let v = look_at(&dir, &p, &sprite).unwrap();
        assert!(!v.clean);
        assert_eq!(v.categories, vec!["blood".to_string()]);
        let req = seen.lock().unwrap()[0].clone();
        assert!(req.contains("Pixel-art check:"), "{req}");
        assert!(req.contains("data:image/png;base64,"), "{req}");
    }
}
