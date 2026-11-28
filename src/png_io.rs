//! Minimal dependency-free PNG codec (8-bit RGB/RGBA, non-interlaced).
//!
//! Used by the taste analyzer (reference screenshots) and the Blender turntable
//! renderer (contact sheets). Only what this project needs is implemented; anything
//! unsupported returns a clear error rather than producing a wrong image.

use flate2::write::ZlibEncoder;
use flate2::Compression;
use std::io::Write;

/// Decode a non-interlaced 8-bit PNG into RGBA.
/// Supports colour types 0 (grey), 2 (RGB), 3 (palette), 4 (grey+alpha), 6 (RGBA).
pub fn decode_rgba(bytes: &[u8]) -> Result<(u32, u32, Vec<[u8; 4]>), String> {
    use flate2::read::ZlibDecoder;
    use std::io::Read;

    if bytes.len() < 8 || &bytes[..8] != b"\x89PNG\r\n\x1a\n" {
        return Err("invalid PNG signature".into());
    }
    let mut pos = 8usize;
    let mut width = 0u32;
    let mut height = 0u32;
    let mut bit_depth = 0u8;
    let mut color_type = 0u8;
    let mut interlace = 0u8;
    let mut idat: Vec<u8> = Vec::new();
    let mut palette: Vec<[u8; 3]> = Vec::new();
    let mut trns: Vec<u8> = Vec::new();

    while pos + 8 <= bytes.len() {
        let len = u32::from_be_bytes([bytes[pos], bytes[pos + 1], bytes[pos + 2], bytes[pos + 3]]) as usize;
        let ctype = &bytes[pos + 4..pos + 8];
        let data_start = pos + 8;
        let data_end = data_start
            .checked_add(len)
            .ok_or_else(|| "PNG chunk length overflow".to_string())?;
        if data_end + 4 > bytes.len() {
            return Err("truncated PNG chunk".into());
        }
        let data = &bytes[data_start..data_end];
        match ctype {
            b"IHDR" => {
                if len < 13 {
                    return Err("bad IHDR".into());
                }
                width = u32::from_be_bytes([data[0], data[1], data[2], data[3]]);
                height = u32::from_be_bytes([data[4], data[5], data[6], data[7]]);
                bit_depth = data[8];
                color_type = data[9];
                interlace = data[12];
            }
            b"PLTE" => palette = data.chunks_exact(3).map(|c| [c[0], c[1], c[2]]).collect(),
            b"tRNS" => trns = data.to_vec(),
            b"IDAT" => idat.extend_from_slice(data),
            b"IEND" => break,
            _ => {}
        }
        pos = data_end + 4;
    }

    if width == 0 || height == 0 {
        return Err("PNG has zero dimensions".into());
    }
    if bit_depth != 8 {
        return Err(format!("unsupported PNG bit depth {bit_depth}"));
    }
    if interlace != 0 {
        return Err("interlaced PNG is not supported".into());
    }
    let channels = match color_type {
        0 => 1usize,
        2 => 3,
        3 => 1,
        4 => 2,
        6 => 4,
        other => return Err(format!("unsupported PNG colour type {other}")),
    };

    let mut raw = Vec::new();
    ZlibDecoder::new(&idat[..])
        .read_to_end(&mut raw)
        .map_err(|e| format!("inflate failed: {e}"))?;

    let w = width as usize;
    let h = height as usize;
    let bpp = channels;
    let stride = w * bpp;
    let mut out = vec![0u8; stride * h];
    let mut prev = vec![0u8; stride];
    let mut p = 0usize;
    for y in 0..h {
        if p >= raw.len() {
            return Err("PNG data ended early".into());
        }
        let filter = raw[p];
        p += 1;
        if p + stride > raw.len() {
            return Err("PNG scanline truncated".into());
        }
        let mut line = raw[p..p + stride].to_vec();
        p += stride;
        for i in 0..stride {
            let a = if i >= bpp { line[i - bpp] } else { 0 };
            let b = prev[i];
            let c = if i >= bpp { prev[i - bpp] } else { 0 };
            line[i] = match filter {
                0 => line[i],
                1 => line[i].wrapping_add(a),
                2 => line[i].wrapping_add(b),
                3 => line[i].wrapping_add(((a as u16 + b as u16) / 2) as u8),
                4 => line[i].wrapping_add(paeth(a, b, c)),
                other => return Err(format!("unknown PNG filter {other}")),
            };
        }
        out[y * stride..(y + 1) * stride].copy_from_slice(&line);
        prev = line;
    }

    let mut rgba = Vec::with_capacity(w * h);
    for y in 0..h {
        let row = &out[y * stride..(y + 1) * stride];
        for x in 0..w {
            let px = &row[x * bpp..(x + 1) * bpp];
            let c: [u8; 4] = match color_type {
                0 => [px[0], px[0], px[0], 255],
                2 => [px[0], px[1], px[2], 255],
                3 => {
                    let idx = px[0] as usize;
                    let base = palette.get(idx).copied().unwrap_or([0, 0, 0]);
                    let alpha = trns.get(idx).copied().unwrap_or(255);
                    [base[0], base[1], base[2], alpha]
                }
                4 => [px[0], px[0], px[0], px[1]],
                _ => [px[0], px[1], px[2], px[3]],
            };
            rgba.push(c);
        }
    }
    Ok((width, height, rgba))
}

fn paeth(a: u8, b: u8, c: u8) -> u8 {
    let p = a as i16 + b as i16 - c as i16;
    let pa = (p - a as i16).abs();
    let pb = (p - b as i16).abs();
    let pc = (p - c as i16).abs();
    if pa <= pb && pa <= pc {
        a
    } else if pb <= pc {
        b
    } else {
        c
    }
}

/// Encode RGBA pixels into a PNG byte stream (8-bit RGBA, filter 0).
pub fn encode_rgba(width: u32, height: u32, rgba: &[[u8; 4]]) -> Vec<u8> {
    let mut raw = Vec::with_capacity((width as usize) * (height as usize) * 4 + height as usize);
    for y in 0..height as usize {
        raw.push(0u8); // filter: none
        let start = y * width as usize;
        for x in 0..width as usize {
            if let Some(p) = rgba.get(start + x) {
                raw.extend_from_slice(p);
            } else {
                raw.extend_from_slice(&[0, 0, 0, 0]);
            }
        }
    }
    let mut enc = ZlibEncoder::new(Vec::new(), Compression::default());
    let _ = enc.write_all(&raw);
    let idat = enc.finish().unwrap_or_default();

    let mut out: Vec<u8> = Vec::with_capacity(idat.len() + 64);
    out.extend_from_slice(&[0x89, b'P', b'N', b'G', 0x0d, 0x0a, 0x1a, 0x0a]);
    let mut ihdr = Vec::with_capacity(13);
    ihdr.extend_from_slice(&width.to_be_bytes());
    ihdr.extend_from_slice(&height.to_be_bytes());
    ihdr.extend_from_slice(&[8, 6, 0, 0, 0]); // 8-bit, RGBA, no interlace
    push_chunk(&mut out, b"IHDR", &ihdr);
    push_chunk(&mut out, b"IDAT", &idat);
    push_chunk(&mut out, b"IEND", &[]);
    out
}

fn push_chunk(out: &mut Vec<u8>, kind: &[u8; 4], data: &[u8]) {
    out.extend_from_slice(&(data.len() as u32).to_be_bytes());
    out.extend_from_slice(kind);
    out.extend_from_slice(data);
    let mut crc_input = Vec::with_capacity(4 + data.len());
    crc_input.extend_from_slice(kind);
    crc_input.extend_from_slice(data);
    out.extend_from_slice(&crc32(&crc_input).to_be_bytes());
}

/// CRC-32 (IEEE) used by PNG.
pub fn crc32(data: &[u8]) -> u32 {
    let mut table = [0u32; 256];
    for (i, entry) in table.iter_mut().enumerate() {
        let mut c = i as u32;
        for _ in 0..8 {
            c = if c & 1 != 0 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 };
        }
        *entry = c;
    }
    let mut crc = 0xFFFF_FFFFu32;
    for &b in data {
        crc = table[((crc ^ b as u32) & 0xFF) as usize] ^ (crc >> 8);
    }
    crc ^ 0xFFFF_FFFF
}

/// Compose a contact sheet from equally sized RGBA tiles, `cols` per row.
pub fn contact_sheet(tiles: &[Vec<[u8; 4]>], tile_w: u32, tile_h: u32, cols: usize) -> Vec<u8> {
    if tiles.is_empty() {
        return Vec::new();
    }
    let cols = cols.max(1).min(tiles.len());
    let rows = tiles.len().div_ceil(cols);
    let sheet_w = tile_w * cols as u32;
    let sheet_h = tile_h * rows as u32;
    let mut sheet = vec![[0u8, 0, 0, 0]; (sheet_w as usize) * (sheet_h as usize)];
    for (i, tile) in tiles.iter().enumerate() {
        let cx = (i % cols) as u32;
        let cy = (i / cols) as u32;
        for y in 0..tile_h as usize {
            for x in 0..tile_w as usize {
                let src = y * tile_w as usize + x;
                let Some(p) = tile.get(src) else { continue };
                let dx = cx * tile_w + x as u32;
                let dy = cy * tile_h + y as u32;
                let dst = (dy as usize) * (sheet_w as usize) + dx as usize;
                if dst < sheet.len() {
                    sheet[dst] = *p;
                }
            }
        }
    }
    encode_rgba(sheet_w, sheet_h, &sheet)
}

/// Silhouette statistics of an RGBA image: opaque-pixel count and bounding box.
pub fn silhouette_stats(rgba: &[[u8; 4]], width: u32, height: u32) -> (u64, [u32; 4]) {
    let mut count = 0u64;
    let mut min_x = width;
    let mut min_y = height;
    let mut max_x = 0u32;
    let mut max_y = 0u32;
    for (i, p) in rgba.iter().enumerate() {
        if p[3] >= 32 {
            count += 1;
            let x = (i as u32) % width;
            let y = (i as u32) / width;
            if x < min_x {
                min_x = x;
            }
            if y < min_y {
                min_y = y;
            }
            if x > max_x {
                max_x = x;
            }
            if y > max_y {
                max_y = y;
            }
        }
    }
    if count == 0 {
        return (0, [0, 0, 0, 0]);
    }
    (count, [min_x, min_y, max_x, max_y])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn encode_then_decode_round_trips() {
        let w = 4u32;
        let h = 3u32;
        let mut pixels = Vec::new();
        for y in 0..h {
            for x in 0..w {
                pixels.push([(x * 40) as u8, (y * 60) as u8, 12, 255]);
            }
        }
        let bytes = encode_rgba(w, h, &pixels);
        let (dw, dh, back) = decode_rgba(&bytes).unwrap();
        assert_eq!((dw, dh), (w, h));
        assert_eq!(back.len(), pixels.len());
        assert_eq!(back[5], pixels[5]);
    }

    #[test]
    fn decode_rejects_garbage() {
        assert!(decode_rgba(b"nope").is_err());
    }

    #[test]
    fn contact_sheet_produces_expected_size() {
        let tile = vec![[10u8, 20, 30, 255]; 8 * 8];
        let sheet = contact_sheet(&[tile.clone(), tile.clone()], 8, 8, 2);
        let (w, h, _) = decode_rgba(&sheet).unwrap();
        assert_eq!((w, h), (16, 8));
    }

    #[test]
    fn silhouette_stats_counts_opaque_pixels() {
        let px = vec![[0, 0, 0, 0], [1, 1, 1, 255], [2, 2, 2, 255]];
        let (count, bbox) = silhouette_stats(&px, 3, 1);
        assert_eq!(count, 2);
        assert_eq!(bbox, [1, 0, 2, 0]);
    }
}
