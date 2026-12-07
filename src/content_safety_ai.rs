//! Automatic content-safety review and fix, inside the app: a vision model looks at the image,
//! and if it shows blood, gore or substances an image-edit call removes only that and turns up
//! the aura and effects. Uses the owner's Gemini or OpenAI key; with neither, the gate stays
//! closed (an agent review recorded with `content_safety` still opens it).

use crate::assets::{decode_base64, detect_image_mime, encode_base64, extract_gemini_inline_image};
use crate::content_safety::{fix_prompt, record, sha256_file, CATEGORIES};
use crate::opencloud::{Multipart, Oc};
use crate::secrets::{SecretStore, GEMINI_KEY, OPENAI_IMAGE_KEY};
use serde_json::{json, Value};
use std::path::Path;
use std::time::Duration;

const MAX_FIX_ROUNDS: usize = 3;

const REVIEW_PROMPT: &str = "You are a strict content moderator for Roblox, which is for all ages. Look at this image. \
Flag it if it shows ANY blood or blood-like red splatter, stains or streaks on skin, clothes, weapons or ground; wounds, \
gore, severed parts or corpses; or alcohol, smoking, vaping, cigarettes, pills, syringes or drugs. Do NOT flag grit, dirt, \
grime, soot, scuffs, rust, scars on old armour, fire, red cloth, red glows, gems or magic effects. Answer with JSON only: \
{\"clean\": true|false, \"categories\": [subset of \"blood\",\"gore\",\"violence\",\"substance\"], \"notes\": \"what you see, one sentence\"}.";

#[derive(Debug, Clone, PartialEq)]
pub struct Verdict {
    pub clean: bool,
    pub categories: Vec<String>,
    pub notes: String,
}

#[derive(Clone)]
pub enum Backend {
    Gemini { key: String, base: String },
    OpenAi { key: String, base: String },
}

impl Backend {
    pub fn resolve(store: &SecretStore) -> Option<Backend> {
        let env = |k: &str| std::env::var(k).ok().map(|s| s.trim().to_string()).filter(|s| !s.is_empty());
        let over = env("OPENRO_SAFETY_VISION_BASE");
        if let Some(key) = store.get(GEMINI_KEY).or_else(|| env("GEMINI_API_KEY")) {
            let base = over.clone().unwrap_or_else(|| "https://generativelanguage.googleapis.com".into());
            return Some(Backend::Gemini { key, base });
        }
        let key = store.get(OPENAI_IMAGE_KEY).or_else(|| env("OPENAI_API_KEY"))?;
        let base = over.unwrap_or_else(|| "https://api.openai.com/v1".into());
        Some(Backend::OpenAi { key, base })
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
    Ok(Verdict { clean, categories, notes: v["notes"].as_str().unwrap_or("").chars().take(300).collect() })
}

/// Ask the vision model whether the image shows blood, gore or substances.
pub fn vision_review(b: &Backend, bytes: &[u8]) -> Result<Verdict, String> {
    let mime = detect_image_mime(bytes).map(|(m, _)| m).unwrap_or("image/png");
    let data = encode_base64(bytes);
    match b {
        Backend::Gemini { key, base } => {
            let m = model("OPENRO_SAFETY_VISION_MODEL", "gemini-2.5-flash");
            let url = format!("{}/v1beta/models/{m}:generateContent?key={key}", base.trim_end_matches('/'));
            let body = json!({
                "contents": [{ "parts": [{ "text": REVIEW_PROMPT }, { "inlineData": { "mimeType": mime, "data": data } }] }],
                "generationConfig": { "responseMimeType": "application/json" }
            });
            let r: Value = agent().post(&url).send_json(body).map_err(|e| api_err(e, key))?.into_json().map_err(|e| e.to_string())?;
            let text = r.pointer("/candidates/0/content/parts/0/text").and_then(Value::as_str).unwrap_or("");
            parse_verdict(text)
        }
        Backend::OpenAi { key, base } => {
            let m = model("OPENRO_SAFETY_VISION_MODEL", "gpt-4.1-mini");
            let body = json!({
                "model": m,
                "response_format": { "type": "json_object" },
                "messages": [{ "role": "user", "content": [
                    { "type": "text", "text": REVIEW_PROMPT },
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
    }
}

/// Edit the image with the minimal-edit prompt; returns the new image bytes.
pub fn edit_image(b: &Backend, bytes: &[u8], categories: &[String]) -> Result<Vec<u8>, String> {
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
            let b64 = r.pointer("/data/0/b64_json").and_then(Value::as_str).ok_or("the image editor returned no image")?;
            decode_base64(b64)
        }
    }
}

fn blocked(rel: &str, why: String) -> Oc {
    Oc { status: 422, msg: format!("Blocked: {rel} could not be cleared for blood, gore or substances: {why}. Not uploaded.") }
}

/// The automatic gate: returns the bytes to upload (the original if clean, the fixed edit
/// otherwise, which is also written over `abs`). Fails closed.
pub fn ensure_clean_with(data_dir: &Path, backend: Option<&Backend>, rel: &str, abs: &Path, bytes: &[u8]) -> Result<Vec<u8>, Oc> {
    if crate::content_safety::require_clean(data_dir, rel, bytes).is_ok() {
        return Ok(bytes.to_vec());
    }
    let Some(b) = backend else {
        return crate::content_safety::require_clean(data_dir, rel, bytes)
            .map(|_| bytes.to_vec())
            .map_err(|e| Oc { status: e.status, msg: format!("{} (No Gemini or OpenAI key is set, so Open-Ro cannot check it by itself.)", e.msg) });
    };
    let mut cur = bytes.to_vec();
    let mut verdict = vision_review(b, &cur).map_err(|e| blocked(rel, e))?;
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
        cur = edit_image(b, &cur, &verdict.categories).map_err(|e| blocked(rel, e))?;
        verdict = vision_review(b, &cur).map_err(|e| blocked(rel, e))?;
    }
    Err(blocked(rel, format!("still flagged after {MAX_FIX_ROUNDS} automatic edits ({})", verdict.categories.join(", "))))
}

pub fn ensure_clean(data_dir: &Path, rel: &str, abs: &Path, bytes: &[u8]) -> Result<Vec<u8>, Oc> {
    let backend = Backend::resolve(&SecretStore::for_data_dir(data_dir));
    ensure_clean_with(data_dir, backend.as_ref(), rel, abs, bytes)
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
        let out = ensure_clean_with(&dir, Some(&b), "art/axe.png", &abs, &orig).unwrap();
        assert_eq!(out, fixed);
        assert_eq!(std::fs::read(&abs).unwrap(), fixed, "file replaced by the clean edit");
        assert!(dir.join("content-safety-originals").join(format!("{}.png", sha256_file(&orig))).is_file());
        let edit_req = seen.lock().unwrap()[1].clone();
        assert!(edit_req.contains("Remove only") && edit_req.contains("aura") && edit_req.contains("grit"), "{edit_req}");
        // both the edit and the original are now on record: no more model calls needed
        crate::content_safety::require_clean(&dir, "x", &fixed).unwrap();
        assert!(crate::content_safety::require_clean(&dir, "x", &orig).is_err());
        assert_eq!(ensure_clean_with(&dir, None, "art/axe.png", &abs, &fixed).unwrap(), fixed);
    }

    #[test]
    fn clean_art_passes_untouched() {
        let (dir, abs) = setup("clean");
        let img = png([40, 40, 40, 255]);
        let (base, _) = mock(vec![text_reply("```json\n{\"clean\": true, \"categories\": [], \"notes\": \"grimy armour only\"}\n```")]);
        let b = Backend::Gemini { key: "k".into(), base };
        assert_eq!(ensure_clean_with(&dir, Some(&b), "a.png", &abs, &img).unwrap(), img);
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
        let e = ensure_clean_with(&dir, Some(&b), "a.png", &abs, &img).unwrap_err();
        assert!(e.msg.contains("still flagged") && e.status == 422, "{}", e.msg);
        let e = ensure_clean_with(&dir, None, "b.png", &abs, &png([9, 9, 9, 255])).unwrap_err();
        assert!(e.msg.contains("No Gemini or OpenAI key"), "{}", e.msg);
        // an unreachable reviewer fails closed too
        let b = Backend::Gemini { key: "k".into(), base: "http://127.0.0.1:1".into() };
        assert!(ensure_clean_with(&dir, Some(&b), "c.png", &abs, &png([8, 8, 8, 255])).is_err());
    }

    #[test]
    fn verdict_parsing_is_tolerant_but_strict_about_flags() {
        let v = parse_verdict("{\"clean\": false, \"categories\": [\"Blood\", \"spooky\"], \"notes\": \"x\"}").unwrap();
        assert_eq!(v.categories, vec!["blood".to_string()]);
        assert_eq!(parse_verdict("{\"clean\": false}").unwrap().categories, vec!["other".to_string()]);
        assert!(parse_verdict("looks fine").is_err());
    }
}
