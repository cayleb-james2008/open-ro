#!/usr/bin/env python3
"""Procedural RGBA 4x4 VFX flipbook (1024x1024) and seamless 512x512 4-map PBR generator.

Zero external dependencies beyond stdlib + Pillow + numpy.
"""
import json
import math
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def hex_to_rgb(h: str, default=(56, 189, 248)):
    s = (h or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return default
    try:
        return tuple(int(s[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return default


def mix_rgb(c1, c2, t: float):
    t = max(0.0, min(1.0, float(t)))
    return tuple(int(round(c1[i] * (1.0 - t) + c2[i] * t)) for i in range(3))


def draw_star(draw, cx, cy, outer_r, inner_r, points, rot, fill):
    pts = []
    for k in range(points * 2):
        ang = rot + k * math.pi / points
        r = outer_r if (k % 2 == 0) else inner_r
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def render_vfx_cell(preset: str, frame_idx: int, cell: int, c1, c2) -> Image.Image:
    t = frame_idx / 15.0
    env = math.sin(math.pi * max(0.03, min(0.97, t))) ** 0.7
    glow_layer = Image.new("RGBA", (cell, cell), (0, 0, 0, 0))
    core_layer = Image.new("RGBA", (cell, cell), (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow_layer)
    dc = ImageDraw.Draw(core_layer)
    cx = cy = cell * 0.5
    white = (255, 255, 255)

    if preset == "slash_arc":
        # Sweeping crescent blade slash across cell with razor core + sparks
        sweep_start = -155 + t * 235
        sweep_span = 115 * (0.65 + 0.35 * env)
        r_outer = cell * (0.40 + 0.04 * t)
        steps = 28
        outer_pts = []
        inner_pts = []
        for i in range(steps + 1):
            u = i / steps
            ang = math.radians(sweep_start + u * sweep_span)
            width = math.sin(math.pi * u) * cell * (0.14 * env + 0.02)
            r_in = max(4.0, r_outer - width)
            outer_pts.append((cx + r_outer * math.cos(ang), cy + r_outer * math.sin(ang)))
            inner_pts.append((cx + r_in * math.cos(ang), cy + r_in * math.sin(ang)))
        poly = outer_pts + list(reversed(inner_pts))
        dg.polygon(poly, fill=(*c1, int(230 * env)))
        # Inner hot core streak
        core_outer = []
        core_inner = []
        for i in range(steps + 1):
            u = i / steps
            ang = math.radians(sweep_start + u * sweep_span)
            width = math.sin(math.pi * u) * cell * (0.055 * env)
            r_mid = r_outer - width * 0.4
            core_outer.append((cx + r_mid * math.cos(ang), cy + r_mid * math.sin(ang)))
            core_inner.append((cx + (r_mid - width) * math.cos(ang), cy + (r_mid - width) * math.sin(ang)))
        dc.polygon(core_outer + list(reversed(core_inner)), fill=(*mix_rgb(c2, white, 0.72), int(255 * env)))
        # Trailing kinetic sparks along tip
        tip_ang = math.radians(sweep_start + sweep_span * 0.85)
        for k in range(6):
            ka = tip_ang - k * 0.16
            kr = r_outer * (0.85 + 0.14 * ((k % 3) - 1) * 0.4)
            sx = cx + kr * math.cos(ka)
            sy = cy + kr * math.sin(ka)
            sr = max(2.0, (6.0 - k * 0.7) * env)
            dc.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(*c2, int(220 * env)))

    elif preset == "aura_flames":
        # Twisting rising spirit flame tongues + ember motes
        base_y = cell * 0.84
        for tongue, (dx_frac, h_scale, phase, col) in enumerate([
            (-0.14, 0.56, 0.0, c1),
            (0.14, 0.54, 2.1, c1),
            (0.0, 0.68, 1.05, c2),
        ]):
            pts_l = []
            pts_r = []
            h_tot = cell * h_scale * (0.65 + 0.35 * env)
            for i in range(18):
                u = i / 17.0
                sway = math.sin(u * 5.0 - t * math.tau * 2.0 + phase) * cell * 0.07 * u
                x = cx + cell * dx_frac * (1.0 - 0.55 * u) + sway
                y = base_y - h_tot * u
                w = cell * (0.14 if tongue == 2 else 0.11) * (1.0 - u) ** 0.75 * (0.5 + 0.5 * math.sin(u * math.pi + 0.3))
                pts_l.append((x - w, y))
                pts_r.append((x + w, y))
            dg.polygon(pts_l + list(reversed(pts_r)), fill=(*col, int(210 * env)))
        # White-hot inner flame core
        dc.ellipse((cx - cell * 0.11 * env, cell * 0.48, cx + cell * 0.11 * env, cell * 0.82), fill=(*mix_rgb(c2, white, 0.75), int(245 * env)))
        for k in range(5):
            ex = cx + math.sin(t * math.tau + k * 1.4) * cell * 0.22
            ey = cell * (0.72 - ((t + k * 0.19) % 1.0) * 0.58)
            er = 3.5 * env
            dc.ellipse((ex - er, ey - er, ex + er, ey + er), fill=(*c2, int(220 * env)))

    elif preset == "magic_circle":
        # Rotating arcane rune mandala with concentric rings & star lattice
        scale = 0.65 + 0.32 * math.sin(t * math.pi * 0.9)
        r1 = cell * 0.41 * scale
        r2 = cell * 0.33 * scale
        r3 = cell * 0.20 * scale
        rot = t * math.pi * 1.25
        dg.ellipse((cx - r1, cy - r1, cx + r1, cy + r1), outline=(*c1, int(235 * env)), width=7)
        dc.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=(*c2, int(240 * env)), width=3)
        # Dual rotated triangles (6-point seal)
        for s_rot in (rot, -rot + math.pi / 3.0):
            tri = [(cx + r2 * math.cos(s_rot + k * math.tau / 3.0), cy + r2 * math.sin(s_rot + k * math.tau / 3.0)) for k in range(3)]
            dg.polygon(tri, outline=(*c1, int(220 * env)), width=5)
            dc.polygon(tri, outline=(*white, int(230 * env)), width=2)
        # Orbital rune nodes
        for k in range(8):
            a = rot * 1.5 + k * math.tau / 8.0
            nx = cx + (r1 + r2) * 0.5 * math.cos(a)
            ny = cy + (r1 + r2) * 0.5 * math.sin(a)
            dc.ellipse((nx - 4, ny - 4, nx + 4, ny + 4), fill=(*c2, int(240 * env)))
        draw_star(dc, cx, cy, r3, r3 * 0.42, 4, -rot, (*mix_rgb(c1, white, 0.7), int(235 * env)))

    elif preset == "lightning_burst":
        # Branching jagged plasma bolts radiating from center
        rng_phase = frame_idx * 1.913
        bolts = 7
        for b in range(bolts):
            ang = b * math.tau / bolts + 0.25 * math.sin(rng_phase + b)
            pts = [(cx, cy)]
            r_max = cell * (0.28 + 0.16 * env)
            for s in range(1, 7):
                u = s / 6.0
                jitter = math.sin(rng_phase * 2.3 + b * 3.1 + s * 2.7) * cell * 0.075
                px = cx + r_max * u * math.cos(ang) - math.sin(ang) * jitter
                py = cy + r_max * u * math.sin(ang) + math.cos(ang) * jitter
                pts.append((px, py))
            dg.line(pts, fill=(*c1, int(235 * env)), width=8)
            dc.line(pts, fill=(*mix_rgb(c1, white, 0.8), int(255 * env)), width=3)
        cr = cell * 0.11 * env
        dg.ellipse((cx - cr * 1.7, cy - cr * 1.7, cx + cr * 1.7, cy + cr * 1.7), fill=(*c2, int(200 * env)))
        dc.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=(*white, int(250 * env)))

    elif preset == "impact_starburst":
        # Expanding anime shockwave ring + 8-ray tapered flash spikes
        ring_r = cell * (0.14 + 0.30 * t)
        dg.ellipse((cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r), outline=(*c1, int(230 * env)), width=max(3, int(12 * (1.0 - 0.65 * t))))
        spike_r = cell * (0.18 + 0.27 * math.sin(math.pi * min(1.0, t * 1.15)))
        draw_star(dg, cx, cy, spike_r, spike_r * 0.24, 8, t * 0.35, (*c1, int(235 * env)))
        draw_star(dc, cx, cy, spike_r * 0.72, spike_r * 0.14, 8, t * 0.35, (*mix_rgb(c2, white, 0.75), int(255 * env)))

    else:  # egg_hatch_burst
        # Radial light beams + golden celebration stars + halo wave
        beam_r = cell * (0.20 + 0.25 * t)
        for k in range(10):
            a = k * math.tau / 10.0 + t * 0.6
            da = 0.12 * (1.0 - 0.5 * t)
            pts = [
                (cx, cy),
                (cx + beam_r * math.cos(a - da), cy + beam_r * math.sin(a - da)),
                (cx + beam_r * math.cos(a + da), cy + beam_r * math.sin(a + da)),
            ]
            dg.polygon(pts, fill=(*(c2 if k % 2 == 0 else c1), int(210 * env)))
        halo_r = cell * (0.15 + 0.28 * t)
        dg.ellipse((cx - halo_r, cy - halo_r, cx + halo_r, cy + halo_r), outline=(*c1, int(230 * env)), width=6)
        core_r = cell * 0.13 * (1.0 - 0.35 * t)
        dc.ellipse((cx - core_r, cy - core_r, cx + core_r, cy + core_r), fill=(*white, int(250 * env)))
        for k in range(6):
            sa = k * math.tau / 6.0 + 0.5
            sr = cell * (0.16 + 0.26 * t)
            draw_star(dc, cx + sr * math.cos(sa), cy + sr * math.sin(sa), 11 * env, 4.5 * env, 4, t * 2.0 + k, (*c2, int(240 * env)))

    # Gaussian glow halo + crisp core composite
    bloom = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(3.0, cell * 0.025)))
    combined = Image.alpha_composite(bloom, glow_layer)
    combined = Image.alpha_composite(combined, core_layer)
    return combined


def generate_vfx_flipbook(preset: str, out_png: str, c1_hex: str, c2_hex: str):
    size = 1024
    cell = 256
    c1 = hex_to_rgb(c1_hex, (56, 189, 248))
    c2 = hex_to_rgb(c2_hex, (250, 204, 21))
    sheet = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    for idx in range(16):
        row = idx // 4
        col = idx % 4
        tile = render_vfx_cell(preset, idx, cell, c1, c2)
        sheet.paste(tile, (col * cell, row * cell))
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    sheet.save(out_png, "PNG", optimize=True)
    alpha_arr = np.array(sheet)[..., 3]
    transparent_pct = float((alpha_arr < 16).mean() * 100.0)
    print("VFX_JSON:" + json.dumps({
        "ok": True,
        "preset": preset,
        "width": size,
        "height": size,
        "transparent_pct": round(transparent_pct, 2),
    }))


def periodic_fbm(u, v, octaves=4, freq_x=2, freq_y=2, seed=7):
    """Strictly periodic 2*pi-tileable harmonic fBm on u,v in [0, 2*pi)."""
    acc = np.zeros_like(u, dtype=np.float32)
    amp = 1.0
    norm = 0.0
    for k in range(octaves):
        fx = freq_x * (1 << k)
        fy = freq_y * (1 << k)
        ph1 = seed * 1.37 + k * 2.13
        ph2 = seed * 2.91 + k * 1.17
        wave = (
            np.sin(fx * u + ph1) * np.cos(fy * v + ph2)
            + 0.5 * np.sin((fx + fy) * u - fy * v + ph1 * 0.7)
            + 0.5 * np.cos(fx * u + (fx + fy) * v - ph2 * 0.6)
        )
        acc += amp * (wave * 0.5)
        norm += amp
        amp *= 0.5
    return acc / max(norm, 1e-6)


def height_to_normal(height: np.ndarray, strength: float = 3.2) -> np.ndarray:
    """Periodic Sobel gradient -> tangent-space OpenGL normal map PNG."""
    gx = (
        np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
        + 0.5 * (np.roll(np.roll(height, -1, axis=0), -1, axis=1) - np.roll(np.roll(height, -1, axis=0), 1, axis=1))
        + 0.5 * (np.roll(np.roll(height, 1, axis=0), -1, axis=1) - np.roll(np.roll(height, 1, axis=0), 1, axis=1))
    ) * strength
    gy = (
        np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
        + 0.5 * (np.roll(np.roll(height, -1, axis=0), -1, axis=1) - np.roll(np.roll(height, 1, axis=0), -1, axis=1))
        + 0.5 * (np.roll(np.roll(height, -1, axis=0), 1, axis=1) - np.roll(np.roll(height, 1, axis=0), 1, axis=1))
    ) * strength
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(gx * gx + gy * gy + nz * nz)
    nx = (-gx * inv_len) * 0.5 + 0.5
    ny = (gy * inv_len) * 0.5 + 0.5
    nz = (nz * inv_len) * 0.5 + 0.5
    rgb = np.stack([nx, ny, nz], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def generate_pbr_maps(preset: str, out_dir: str):
    size = 512
    lin = np.linspace(0.0, math.tau, size, endpoint=False, dtype=np.float32)
    v, u = np.meshgrid(lin, lin, indexing="ij")
    noise = periodic_fbm(u, v, octaves=4, freq_x=2, freq_y=2, seed=11)

    albedo = np.zeros((size, size, 3), dtype=np.float32)
    height = np.zeros((size, size), dtype=np.float32)
    rough = np.full((size, size), 0.58, dtype=np.float32)
    metal = np.full((size, size), 0.05, dtype=np.float32)

    if preset == "celestial_star_tile":
        # Periodic 2x2 bevel tiles + inlaid golden compass star lines
        tu = np.mod(u * 2.0 / math.tau, 1.0)
        tv = np.mod(v * 2.0 / math.tau, 1.0)
        edge = np.minimum(np.minimum(tu, 1.0 - tu), np.minimum(tv, 1.0 - tv))
        seam = np.clip((0.045 - edge) / 0.045, 0.0, 1.0)
        bevel = np.clip((edge - 0.045) / 0.05, 0.0, 1.0)
        dx = tu - 0.5
        dy = tv - 0.5
        r = np.sqrt(dx * dx + dy * dy)
        star_arm = np.clip(1.0 - np.minimum(np.abs(dx), np.abs(dy)) / 0.025, 0.0, 1.0) * (r < 0.34)
        ring = np.clip(1.0 - np.abs(r - 0.24) / 0.022, 0.0, 1.0)
        gold_mask = np.maximum(star_arm, ring) * (1.0 - seam)

        stone_col = np.array([22.0, 32.0, 62.0], dtype=np.float32) + noise[..., None] * 14.0
        seam_col = np.array([10.0, 14.0, 28.0], dtype=np.float32)
        gold_col = np.array([245.0, 198.0, 52.0], dtype=np.float32)
        albedo = stone_col * (1.0 - seam[..., None]) + seam_col * seam[..., None]
        albedo = albedo * (1.0 - gold_mask[..., None]) + gold_col * gold_mask[..., None]
        height = 0.55 + 0.18 * bevel - 0.45 * seam + 0.14 * gold_mask + 0.06 * noise
        rough = 0.60 - 0.32 * gold_mask + 0.25 * seam + 0.06 * noise
        metal = 0.05 + 0.85 * gold_mask

    elif preset == "carved_gold_filigree":
        scroll = np.sin(u * 4.0) * np.cos(v * 4.0) + 0.5 * np.sin(u * 8.0 + v * 8.0)
        rib = np.clip(1.0 - np.abs(scroll) / 0.24, 0.0, 1.0)
        stud = np.clip(1.0 - np.sqrt((np.sin(u * 4.0)) ** 2 + (np.sin(v * 4.0)) ** 2) / 0.35, 0.0, 1.0)
        relief = np.maximum(rib, stud)
        dark_enamel = np.array([34.0, 26.0, 22.0], dtype=np.float32) + noise[..., None] * 10.0
        gold_col = np.array([248.0, 204.0, 74.0], dtype=np.float32) + noise[..., None] * 14.0
        albedo = dark_enamel * (1.0 - relief[..., None]) + gold_col * relief[..., None]
        height = 0.25 + 0.65 * relief + 0.04 * noise
        rough = 0.58 - 0.36 * relief + 0.04 * noise
        metal = 0.25 + 0.72 * relief

    elif preset == "obsidian_temple_stone":
        row = np.floor(v * 2.0 / math.tau)
        tu = np.mod(u * 2.0 / math.tau + 0.5 * np.mod(row, 2.0), 1.0)
        tv = np.mod(v * 2.0 / math.tau, 1.0)
        edge = np.minimum(np.minimum(tu, 1.0 - tu), np.minimum(tv, 1.0 - tv))
        seam = np.clip((0.04 - edge) / 0.04, 0.0, 1.0)
        fleck = np.clip((noise - 0.25) * 4.0, 0.0, 1.0)
        base = np.array([28.0, 34.0, 48.0], dtype=np.float32) + noise[..., None] * 18.0
        sapphire = np.array([56.0, 148.0, 214.0], dtype=np.float32)
        albedo = base * (1.0 - fleck[..., None] * 0.45) + sapphire * (fleck[..., None] * 0.45)
        albedo = albedo * (1.0 - seam[..., None] * 0.65)
        height = 0.60 - 0.48 * seam + 0.16 * noise
        rough = 0.74 - 0.20 * fleck + 0.14 * seam
        metal = 0.08 + 0.15 * fleck

    elif preset == "sakura_bark":
        ridge = np.sin(u * 6.0 + periodic_fbm(u, v, 3, 2, 2, 19) * 2.6)
        lenticel = np.exp(-((np.sin(v * 14.0 + u * 2.0)) ** 2) * 16.0)
        bark = np.array([68.0, 44.0, 46.0], dtype=np.float32)
        fissure = np.array([34.0, 21.0, 24.0], dtype=np.float32)
        band = np.array([108.0, 68.0, 74.0], dtype=np.float32)
        mix_r = np.clip((ridge + 1.0) * 0.5, 0.0, 1.0)
        albedo = fissure * (1.0 - mix_r[..., None]) + bark * mix_r[..., None]
        albedo = albedo * (1.0 - lenticel[..., None] * 0.45) + band * (lenticel[..., None] * 0.45)
        height = 0.30 + 0.45 * mix_r + 0.15 * lenticel + 0.10 * noise
        rough = 0.85 - 0.08 * lenticel + 0.05 * noise
        metal = np.zeros((size, size), dtype=np.float32)

    else:  # crystal_vein_rock
        vein_wave = np.abs(np.sin(u * 3.0 + v * 2.0 + noise * 3.4) * np.cos(u * 2.0 - v * 3.0 - noise * 2.6))
        vein = np.clip((0.18 - vein_wave) / 0.18, 0.0, 1.0)
        rock = np.array([26.0, 32.0, 46.0], dtype=np.float32) + noise[..., None] * 16.0
        crys = np.array([46.0, 212.0, 244.0], dtype=np.float32)
        albedo = rock * (1.0 - vein[..., None]) + crys * vein[..., None]
        height = 0.48 + 0.34 * vein + 0.18 * noise
        rough = 0.78 - 0.58 * vein
        metal = 0.04 + 0.30 * vein

    os.makedirs(out_dir, exist_ok=True)
    albedo_u8 = np.clip(albedo, 0, 255).astype(np.uint8)
    normal_u8 = height_to_normal(height, strength=5.0)
    rough_u8 = np.clip(rough * 255.0, 0, 255).astype(np.uint8)
    metal_u8 = np.clip(metal * 255.0, 0, 255).astype(np.uint8)

    Image.fromarray(albedo_u8, "RGB").save(os.path.join(out_dir, "albedo.png"), "PNG", optimize=True)
    Image.fromarray(normal_u8, "RGB").save(os.path.join(out_dir, "normal.png"), "PNG", optimize=True)
    Image.fromarray(rough_u8, "L").save(os.path.join(out_dir, "roughness.png"), "PNG", optimize=True)
    Image.fromarray(metal_u8, "L").save(os.path.join(out_dir, "metalness.png"), "PNG", optimize=True)

    seam_err_x = float(np.abs(albedo_u8[:, 0].astype(np.float32) - albedo_u8[:, -1].astype(np.float32)).mean())
    seam_err_y = float(np.abs(albedo_u8[0, :].astype(np.float32) - albedo_u8[-1, :].astype(np.float32)).mean())
    print("PBR_JSON:" + json.dumps({
        "ok": True,
        "preset": preset,
        "size": size,
        "seam_mean_delta": round(max(seam_err_x, seam_err_y), 3),
    }))


def slice_chained_2x2_sheets(sheet_paths, out_dir: str, prefix: str, target_size=(512, 512), chroma_tol: int = 58):
    """Slice 3 sequential 2x2 image-gen sheets (12 frames @ 24 FPS = 0.50s) into crisp RGBA or RGB frames."""
    from collections import deque

    os.makedirs(out_dir, exist_ok=True)
    saved = []
    frame_idx = 1
    for sheet_path in sheet_paths:
        im = Image.open(sheet_path).convert("RGBA")
        w, h = im.size
        cw, ch = w // 2, h // 2
        for r, c in ((0, 0), (0, 1), (1, 0), (1, 1)):
            cell = im.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch))
            cw_c, ch_c = cell.size
            px = cell.load()
            visited = bytearray(cw_c * ch_c)
            q = deque()
            for x in range(cw_c):
                for y in (0, ch_c - 1):
                    r0, g0, b0, _ = px[x, y]
                    if g0 >= 150 and (g0 - max(r0, b0)) >= 45:
                        visited[y * cw_c + x] = 1
                        q.append((x, y))
            for y in range(ch_c):
                for x in (0, cw_c - 1):
                    idx = y * cw_c + x
                    if not visited[idx]:
                        r0, g0, b0, _ = px[x, y]
                        if g0 >= 150 and (g0 - max(r0, b0)) >= 45:
                            visited[idx] = 1
                            q.append((x, y))
            while q:
                x, y = q.popleft()
                px[x, y] = (0, 0, 0, 0)
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if 0 <= nx < cw_c and 0 <= ny < ch_c:
                        nidx = ny * cw_c + nx
                        if not visited[nidx]:
                            rn, gn, bn, an = px[nx, ny]
                            if an <= 12 or (gn >= 135 and (gn - max(rn, bn)) >= max(24, 90 - chroma_tol)):
                                visited[nidx] = 1
                                q.append((nx, ny))
            out_cell = cell.resize(target_size, Image.Resampling.LANCZOS)
            out_path = os.path.join(out_dir, f"{prefix}_f{frame_idx}.png")
            out_cell.save(out_path, "PNG", optimize=True)
            saved.append(out_path)
            frame_idx += 1
    return saved


def import_flipbook(src, dst):
    """Image-generated sheet on black -> 1024x1024 RGBA with luminance as alpha (additive-style glow)."""
    im = Image.open(src).convert("RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    alpha = np.clip(a.max(axis=2) * 1.15, 0, 255)
    rgb = np.where(alpha[..., None] > 0, a * 255.0 / np.maximum(alpha[..., None], 1.0), 0)
    out = np.dstack([np.clip(rgb, 0, 255), alpha]).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(dst, "PNG", optimize=True)


def feather_flipbook(path, width=12):
    """Fade each cell's border to clear: a glow that reaches it shows a straight line in Studio.
    Runs after the review, which has to see the sheet as drawn."""
    a = np.array(Image.open(path).convert("RGBA"))
    ramp = np.clip(np.minimum(np.arange(256), 255 - np.arange(256)) / width, 0, 1)
    a[..., 3] = (a[..., 3] * np.tile(np.minimum.outer(ramp, ramp), (4, 4))).astype(np.uint8)
    Image.fromarray(a, "RGBA").save(path, "PNG", optimize=True)


def audit_flipbook(path, loop=False):
    """Automatic reviewer: returns gaps a human art critic would flag in a 4x4 flipbook."""
    a = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
    cells = [a[r * 256:(r + 1) * 256, c * 256:(c + 1) * 256] for r in range(4) for c in range(4)]
    alpha = [c[..., 3] / 255.0 for c in cells]
    energy = [float((al * c[..., :3].max(axis=2) / 255.0).mean()) for al, c in zip(alpha, cells)]
    gaps = []
    if max(float((al > 0.1).mean()) for al in alpha) < 0.04:
        gaps.append("blank: effect covers under 4% of any frame")
    if max(float(c[..., :3].max()) for c in cells) < 220:
        gaps.append("no hot core: nothing near white, will look flat")
    diffs = [float(np.abs(alpha[i + 1] - alpha[i]).mean()) for i in range(15)]
    if sum(diffs) / 15 < 0.01:
        gaps.append("static: frames barely change, no animation")
    # Worst single side of any cell. Accepted game sheets reach 0.24; sheets that are
    # oversized, off-grid or not 4x4 start around 0.38.
    side = max(float(s.mean()) for al in alpha for s in (al[0], al[-1], al[:, 0], al[:, -1]))
    if side > 0.35:
        gaps.append("clipped: effect is cut off at a cell edge and will show hard seams")
    if not loop and energy[-1] > 0.6 * max(energy):
        gaps.append("no fade-out: last frame is still bright, effect will pop off")
    print("AUDIT_JSON:" + json.dumps({"ok": not gaps, "gaps": gaps}))


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "vfx":
        generate_vfx_flipbook(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
    elif mode == "audit":
        audit_flipbook(sys.argv[2], sys.argv[3:4] == ["Loop"])
    elif mode == "feather":
        feather_flipbook(sys.argv[2])
    elif mode == "import":
        import_flipbook(sys.argv[2], sys.argv[3])
    elif mode == "pbr":
        generate_pbr_maps(sys.argv[2], sys.argv[3])
    elif mode == "slice12":
        sheets = sys.argv[4].split(",")
        files = slice_chained_2x2_sheets(sheets, sys.argv[2], sys.argv[3])
        print("VFX12_JSON:" + json.dumps({"ok": True, "frames": len(files), "files": files}))
    else:
        raise SystemExit(f"unknown mode: {mode}")
