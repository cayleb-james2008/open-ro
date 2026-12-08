//! The art check for uploads that carry pictures inside them: textures in 3D models and frames
//! of videos. Review only (never edits), and anything that cannot be read is refused.

use crate::assets::{decode_base64, detect_image_mime};
use crate::content_safety_ai::{check_only, Providers};
use crate::opencloud::Oc;
use crate::secrets::SecretStore;
use serde_json::Value;
use std::path::Path;

const FBX_MAGIC: &[u8] = b"Kaydara FBX Binary  \x00\x1a\x00";
/// Frames sampled per second, the longest video accepted, and the most frames reviewed.
const FPS: usize = 2;
const MAX_SECONDS: usize = 300;
const MAX_REVIEWED: usize = 24;

fn refuse(rel: &str, why: impl std::fmt::Display) -> Oc {
    Oc { status: 422, msg: format!("Blocked: {rel} {why}. Not uploaded.") }
}

/// Gate for the exact bytes about to be sent as a 3D model or video.
pub fn ensure_clean(data_dir: &Path, rel: &str, filename: &str, bytes: &[u8]) -> Result<(), Oc> {
    ensure_clean_with(data_dir, &Providers::resolve(&SecretStore::for_data_dir(data_dir)), rel, filename, bytes)
}

pub fn ensure_clean_with(data_dir: &Path, p: &Providers, rel: &str, filename: &str, bytes: &[u8]) -> Result<(), Oc> {
    let ext = filename.rsplit_once('.').map(|(_, e)| e.to_ascii_lowercase()).unwrap_or_default();
    let (what, pictures) = match ext.as_str() {
        "mp4" | "mov" => ("a moment in this video", video_frames(data_dir, bytes)),
        "glb" | "gltf" => ("a picture inside this model", gltf_images(bytes)),
        "fbx" => ("a picture inside this model", fbx_images(bytes)),
        // a picture relabelled as some other asset type
        "png" | "jpg" | "jpeg" | "bmp" | "tga" => ("this picture", picture(bytes.to_vec()).map(|b| vec![b])),
        // Roblox model files point at already uploaded pictures; they only need to be readable.
        "rbxm" => ("", crate::projects::parse_rbxm_binary(bytes, rel).map(|_| Vec::new())),
        "rbxmx" if bytes.trim_ascii_start().starts_with(b"<roblox") && bytes.trim_ascii_end().ends_with(b"</roblox>") => ("", Ok(Vec::new())),
        _ => ("", Err("this file type cannot be opened".to_string())),
    };
    let pictures = pictures.map_err(|e| refuse(rel, format!("could not be checked for blood, gore or substances: {e}")))?;
    for picture in &pictures {
        check_only(data_dir, p, picture).map_err(|why| refuse(rel, format!("did not pass the art check: {what} {why}")))?;
    }
    Ok(())
}

fn picture(bytes: Vec<u8>) -> Result<Vec<u8>, String> {
    detect_image_mime(&bytes).map_err(|_| "it holds a texture that is not PNG, JPEG or WebP; convert the texture and export again".to_string())?;
    Ok(bytes)
}

fn data_uri(uri: &str) -> Result<Vec<u8>, String> {
    match uri.strip_prefix("data:").and_then(|u| u.split_once(";base64,")) {
        Some((_, b64)) => decode_base64(b64),
        None => Err("it points at a separate texture file; export it as one .glb with textures inside".into()),
    }
}

fn gltf_images(bytes: &[u8]) -> Result<Vec<Vec<u8>>, String> {
    let bad = || "the model file is damaged or incomplete".to_string();
    let word = |at: usize| bytes.get(at..at + 4).map(|b| u32::from_le_bytes([b[0], b[1], b[2], b[3]]) as usize);
    let (mut json, mut bin) = (bytes, None);
    if bytes.starts_with(b"glTF") {
        if word(4) != Some(2) || word(8) != Some(bytes.len()) || word(16) != Some(0x4E4F_534A) {
            return Err(bad());
        }
        let end = 20 + word(12).ok_or_else(bad)?;
        json = bytes.get(20..end).ok_or_else(bad)?;
        if end < bytes.len() {
            bin = Some(bytes.get(end + 8..end + 8 + word(end).ok_or_else(bad)?).ok_or_else(bad)?);
        }
    }
    let doc: Value = serde_json::from_slice(json).map_err(|_| bad())?;
    if doc.get("asset").is_none() {
        return Err(bad());
    }
    let mut out = Vec::new();
    for image in doc["images"].as_array().into_iter().flatten() {
        let data = if let Some(uri) = image["uri"].as_str() {
            data_uri(uri)?
        } else {
            let view = &doc["bufferViews"][image["bufferView"].as_u64().ok_or_else(bad)? as usize];
            let index = view["buffer"].as_u64().ok_or_else(bad)? as usize;
            let owned;
            let buffer = match doc["buffers"][index]["uri"].as_str() {
                Some(uri) => {
                    owned = data_uri(uri)?;
                    &owned[..]
                }
                None => bin.filter(|_| index == 0).ok_or_else(bad)?,
            };
            let start = view["byteOffset"].as_u64().unwrap_or(0) as usize;
            let len = view["byteLength"].as_u64().ok_or_else(bad)? as usize;
            buffer.get(start..start.checked_add(len).ok_or_else(bad)?).ok_or_else(bad)?.to_vec()
        };
        out.push(picture(data)?);
    }
    Ok(out)
}

/// Every embedded file (`Content` node) of a binary FBX.
fn fbx_images(bytes: &[u8]) -> Result<Vec<Vec<u8>>, String> {
    if !bytes.starts_with(FBX_MAGIC) {
        return Err("only binary FBX can be read; export it again as binary FBX or .glb".into());
    }
    let wide = bytes.get(23..27).map(|b| u32::from_le_bytes([b[0], b[1], b[2], b[3]]) >= 7500);
    let mut out = Vec::new();
    wide.and_then(|wide| fbx_nodes(bytes, 27, bytes.len(), wide, 0, &mut out))
        .ok_or("the model file is damaged or incomplete")?;
    out.into_iter().map(picture).collect()
}

/// Walk one list of nodes up to its empty record; `None` on anything malformed.
fn fbx_nodes(b: &[u8], mut at: usize, end: usize, wide: bool, depth: usize, out: &mut Vec<Vec<u8>>) -> Option<()> {
    let w = if wide { 8 } else { 4 };
    let int = |at: usize, n: usize| -> Option<usize> {
        let mut le = [0u8; 8];
        le[..n].copy_from_slice(b.get(at..at.checked_add(n)?)?);
        usize::try_from(u64::from_le_bytes(le)).ok()
    };
    loop {
        let (node_end, props, props_len) = (int(at, w)?, int(at + w, w)?, int(at + 2 * w, w)?);
        let name_len = int(at + 3 * w, 1)?;
        if node_end == 0 {
            return Some(());
        }
        let name = b.get(at + 3 * w + 1..at + 3 * w + 1 + name_len)?;
        let mut p = at + 3 * w + 1 + name_len;
        let children = p.checked_add(props_len)?;
        if depth > 32 || node_end > end || children > node_end {
            return None;
        }
        if name == b"Content" {
            let mut file = Vec::new();
            for _ in 0..props {
                if *b.get(p)? != b'R' {
                    return None;
                }
                let len = int(p + 1, 4)?;
                file.extend_from_slice(b.get(p + 5..(p + 5).checked_add(len)?)?);
                p += 5 + len;
            }
            if !file.is_empty() {
                out.push(file);
            }
        }
        if children < node_end {
            fbx_nodes(b, children, node_end, wide, depth + 1, out)?;
        }
        at = node_end;
    }
}

/// Frames spread over the whole video, always including the first and last sampled.
fn video_frames(data_dir: &Path, bytes: &[u8]) -> Result<Vec<Vec<u8>>, String> {
    let dir = crate::content_safety_ai::scratch(data_dir)?;
    let frames = (|| {
        let src = dir.join("video");
        std::fs::write(&src, bytes).map_err(|e| e.to_string())?;
        let ffmpeg = crate::projects::find_tool("ffmpeg", "OPENRO_FFMPEG_BIN").unwrap_or_else(|| "ffmpeg".into());
        let max = MAX_SECONDS * FPS;
        let run = crate::spawn::host(&ffmpeg)
            .args(["-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-i"])
            .arg(&src)
            .args(["-vf", &format!("fps={FPS},scale='min(1024,iw)':-2"), "-frames:v", &(max + 1).to_string()])
            .arg(dir.join("f%05d.png"))
            .stdin(std::process::Stdio::null())
            .output()
            .map_err(|_| "ffmpeg, which reads videos, is not installed".to_string())?;
        let count = (1..=max + 1).take_while(|i| dir.join(format!("f{i:05}.png")).is_file()).count();
        if !run.status.success() || count == 0 {
            return Err("the video is damaged or in a format that cannot be read".to_string());
        }
        if count > max {
            return Err(format!("the video is longer than {} minutes", MAX_SECONDS / 60));
        }
        let n = count.min(MAX_REVIEWED);
        (0..n)
            .map(|i| 1 + i * (count - 1) / (n - 1).max(1))
            .map(|i| std::fs::read(dir.join(format!("f{i:05}.png"))).map_err(|e| e.to_string()))
            .collect()
    })();
    let _ = std::fs::remove_dir_all(&dir);
    frames
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::assets::encode_base64;
    use crate::content_safety::record;

    fn dir(tag: &str) -> std::path::PathBuf {
        let d = std::env::temp_dir().join(format!("openro-csm-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn png(shade: u8) -> Vec<u8> {
        crate::png_io::encode_rgba(8, 8, &[[shade, shade, shade, 255]; 64])
    }

    fn gltf(image: &str) -> Vec<u8> {
        format!(r#"{{"asset":{{"version":"2.0"}},"images":[{{"uri":"{image}"}}]}}"#).into_bytes()
    }

    fn glb(image: &[u8]) -> Vec<u8> {
        let mut json = format!(
            r#"{{"asset":{{"version":"2.0"}},"buffers":[{{"byteLength":{n}}}],"bufferViews":[{{"buffer":0,"byteLength":{n}}}],"images":[{{"bufferView":0}}]}}"#,
            n = image.len()
        )
        .into_bytes();
        json.resize(json.len().next_multiple_of(4), b' ');
        let mut out = b"glTF".to_vec();
        for v in [2, 28 + json.len() + image.len(), json.len(), 0x4E4F_534A] {
            out.extend((v as u32).to_le_bytes());
        }
        out.extend(&json);
        out.extend((image.len() as u32).to_le_bytes());
        out.extend(b"BIN\0");
        out.extend(image);
        out
    }

    fn fbx(content: &[u8]) -> Vec<u8> {
        let mut out = FBX_MAGIC.to_vec();
        out.extend(7400u32.to_le_bytes());
        let end = out.len() + 13 + 7 + 5 + content.len();
        for v in [end, 1, 5 + content.len()] {
            out.extend((v as u32).to_le_bytes());
        }
        out.push(7);
        out.extend(b"Content");
        out.push(b'R');
        out.extend((content.len() as u32).to_le_bytes());
        out.extend(content);
        out.extend([0u8; 13]);
        out
    }

    fn check(d: &Path, name: &str, bytes: &[u8]) -> Result<(), String> {
        // no reviewer at all: only a picture already on record can pass
        ensure_clean_with(d, &Providers::default(), name, name, bytes).map_err(|e| e.msg)
    }

    #[test]
    fn model_textures_must_be_reviewed_clean() {
        let d = dir("model");
        let img = png(10);
        let uri = format!("data:image/png;base64,{}", encode_base64(&img));
        let models = [("a.glb", glb(&img)), ("a.gltf", gltf(&uri)), ("a.fbx", fbx(&img))];
        for (name, bytes) in &models {
            let e = check(&d, name, bytes).unwrap_err();
            assert!(e.contains("art check") && e.contains("no AI that can look"), "{e}");
        }
        record(&d, &img, "flagged", &["blood".into()], "red").unwrap();
        for (name, bytes) in &models {
            assert!(check(&d, name, bytes).unwrap_err().contains("shows blood"));
        }
        record(&d, &img, "clean", &[], "grey").unwrap();
        for (name, bytes) in &models {
            check(&d, name, bytes).unwrap();
        }
        check(&d, "plain.gltf", br#"{"asset":{"version":"2.0"}}"#).unwrap();
        check(&d, "plain.fbx", &fbx(b"")).unwrap();
        record(&d, &img, "flagged", &["blood".into()], "red").unwrap();
        assert!(check(&d, "relabelled.png", &img).unwrap_err().contains("this picture shows blood"));
    }

    #[test]
    fn unreadable_models_and_videos_are_refused() {
        let d = dir("bad");
        let cut = glb(&png(1));
        for (name, bytes) in [
            ("a.glb", &cut[..cut.len() - 4]),
            ("a.gltf", &gltf("skin.png")[..]),
            ("a.gltf", b"not a model"),
            ("a.fbx", b"; FBX 7.4.0 project file"),
            ("a.fbx", &fbx(&png(1))[..40]),
            ("a.fbx", &fbx(b"DDS texture")),
            ("a.rbxm", b"junk"),
            ("a.rbxmx", b"junk"),
            ("a.obj", b"v 0 0 0"),
            ("a.mp4", b"not a video"),
        ] {
            let e = check(&d, name, bytes).unwrap_err();
            assert!(e.contains("could not be checked"), "{name}: {e}");
        }
    }

    #[test]
    fn every_part_of_a_video_is_looked_at() {
        let d = dir("video");
        let clip = d.join("clip.mp4");
        let made = std::process::Command::new("ffmpeg")
            .args(["-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=64x64:d=2", "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1"])
            .args(["-filter_complex", "concat=n=2", "-pix_fmt", "yuv420p"])
            .arg(&clip)
            .status();
        if !made.is_ok_and(|s| s.success()) {
            eprintln!("skipped: no ffmpeg here");
            return;
        }
        let bytes = std::fs::read(&clip).unwrap();
        let frames = video_frames(&d, &bytes).unwrap();
        assert_eq!(frames.len(), 6);
        for f in &frames {
            record(&d, f, "clean", &[], "flat colour").unwrap();
        }
        check(&d, "clip.mp4", &bytes).unwrap();
        // only the last second is bad: still refused
        record(&d, &frames[5], "flagged", &["gore".into()], "x").unwrap();
        assert!(check(&d, "clip.mp4", &bytes).unwrap_err().contains("moment in this video shows gore"));
    }
}
