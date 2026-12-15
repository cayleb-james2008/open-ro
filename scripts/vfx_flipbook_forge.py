#!/usr/bin/env python3
"""ChatGPT Sakuga black-to-alpha 4x4 VFX flipbook & single particle packer for Open-Ro games.

Converts black-background 2D anime sakuga sprite sheets generated via `chatgpt-imagegen`
into transparent white RGBA masks (`luma = max(R, G, B)` with noise-floor cleanup) so
Roblox `ParticleEmitter.Color` tints them cleanly without halo fringes.

4x4 sheets preserve uniform frame-to-frame scale (`_pack_cell_uniform`) inside each
256x256 cell with an 8px transparent gutter to eliminate mipmap edge bleeding.

Usage:
  python3 ~/Work/projects/open-ro/scripts/vfx_flipbook_forge.py --print-prompts
  python3 ~/Work/projects/open-ro/scripts/vfx_flipbook_forge.py --raw-dir /path/to/raw --out-dir assets/meshes/vfx_tex --preview preview.png
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

CELL = 256
GUTTER = 8
SHEET = CELL * 4  # 1024x1024 for Enum.ParticleFlipbookLayout.Grid4x4

PROMPTS: dict[str, str] = {
    "raw_slash_4x4.png": (
        "Scene: pitch-black void. Subject: 4x4 sprite sheet grid of 16 sequential looping 2D anime sakuga "
        "sword slash crescent arc animation frames flowing left-to-right top-to-bottom. Important Details: "
        "bold hand-painted white and silver ink brushwork sweeping clockwise, sharp tapered ends and speed "
        "splatter droplets across the 16 frames. Use Case: Roblox 4x4 VFX flipbook texture. Constraints: pure "
        "#000000 black background, no visible grid lines, no numbers, no text, well-contained in each equal 4x4 cell."
    ),
    "raw_ring_4x4.png": (
        "Scene: pitch-black void. Subject: 4x4 sprite sheet grid of 16 sequential 2D anime impact shockwave "
        "ring animation frames flowing left-to-right top-to-bottom. Important Details: frame 1 starts as a tiny "
        "impact spark, expanding smoothly into a jagged spiky sakuga shockwave ring and dissolving wisps by "
        "frame 16, painted in luminous white ink brushwork. Use Case: Roblox 4x4 VFX flipbook texture. Constraints: "
        "pure #000000 black background, no visible grid lines, no numbers, no text, centered in each equal 4x4 cell."
    ),
    "raw_flame_4x4.png": (
        "Scene: pitch-black void. Subject: 4x4 sprite sheet grid of 16 sequential looping 2D anime sakuga flame "
        "aura wisp animation frames flowing left-to-right top-to-bottom. Important Details: rising stylized anime "
        "flame tongues with sharp curved sakuga ink tips and curling wisps across all 16 frames, painted in "
        "luminous white and silver brushwork. Use Case: Roblox 4x4 VFX flipbook texture. Constraints: pure #000000 "
        "black background, no visible grid lines, no numbers, no text, centered in each equal 4x4 cell."
    ),
    "raw_lightning_4x4.png": (
        "Scene: pitch-black void. Subject: 4x4 sprite sheet grid of 16 sequential 2D anime sakuga lightning bolt "
        "animation frames flowing left-to-right top-to-bottom. Important Details: crisp jagged branching anime "
        "electric bolts, sharp angular zig-zags and energy sparks painted in glowing pure white and bright silver. "
        "Use Case: Roblox 4x4 VFX flipbook texture. Constraints: pure #000000 black background, no visible grid "
        "lines, no numbers, no text, well centered in each equal 4x4 cell."
    ),
    "raw_singles_2x2.png": (
        "Scene: pitch-black void. Subject: 2x2 grid of 4 isolated 2D anime VFX particle textures. Top-left: sharp "
        "tapered white motion spark needle pointing diagonally top-right. Top-right: crisp 4-point sakuga hit-flash "
        "star flare with slender rays in pure white. Bottom-left: billowing cel-shaded anime impact smoke puff "
        "cloud in white and light grey. Bottom-right: soft glowing circular bokeh dust mote orb in pure white. "
        "Use Case: Roblox ParticleEmitter single textures. Constraints: pure #000000 black background, generous "
        "padding around each of the 4 items, no dividing lines, no labels."
    ),
    "raw_water_splash_4x4.png": (
        "Scene: pitch-black void. Subject: 4x4 sprite sheet grid of 16 sequential 2D anime sakuga crashing wave "
        "water splash animation frames flowing left-to-right top-to-bottom. Important Details: curling wave crest "
        "erupting into frothy droplets and sea spray arcs, painted in crisp luminous white and silver ink brushwork. "
        "Use Case: Roblox 4x4 VFX flipbook texture. Constraints: pure #000000 black background, no visible grid "
        "lines, no numbers, no text, centered in each equal 4x4 cell."
    ),
    "raw_void_vortex_4x4.png": (
        "Scene: pitch-black void. Subject: 4x4 sprite sheet grid of 16 sequential 2D anime sakuga swirling cosmic "
        "void vortex rift animation frames flowing left-to-right top-to-bottom. Important Details: spiraling curved "
        "ink ribbons and orbital energy arcs expanding and dissipating smoothly, painted in glowing pure white and "
        "silver brushwork. Use Case: Roblox 4x4 VFX flipbook texture. Constraints: pure #000000 black background, "
        "no visible grid lines, no numbers, no text, centered in each equal 4x4 cell."
    ),
    "raw_torch_flame_4x4.png": (
        "Scene: pitch-black void. Subject: 4x4 sprite sheet grid of 16 sequential looping 2D anime tall slender "
        "torch brazier flame animation frames flowing left-to-right top-to-bottom. Important Details: compact licking "
        "campfire/torch flame tongue with gentle sway and tiny rising ember specks, painted in pure white and "
        "silver ink. Use Case: Roblox 4x4 VFX flipbook texture. Constraints: pure #000000 black background, no "
        "visible grid lines, no numbers, no text, centered in each equal 4x4 cell."
    ),
    "raw_elemental_singles_2x2.png": (
        "Scene: pitch-black void. Subject: 2x2 grid of 4 isolated 2D anime biome VFX single particle textures in pure "
        "white and silver cel-shaded ink. Top-left: stylized sakura wind leaf petal with subtle vein detail. "
        "Top-right: faceted sharp crystal prism shard. Bottom-left: crisp geometric 6-arm crystalline frost "
        "snowflake. Bottom-right: radiant anime solar halo ring with cross-star rays. Use Case: Roblox "
        "ParticleEmitter single textures. Constraints: pure #000000 black background, generous padding around each "
        "item, no dividing lines, no labels."
    ),
    "raw_craft_combat_2x2.png": (
        "Scene: pitch-black void. Subject: 2x2 grid of 4 isolated 2D anime crafting and combat VFX single particle "
        "textures in pure white and silver ink. Top-left: radial cluster of angular shattered rock ore debris shards. "
        "Top-right: explosive starburst ring of radial anvil spark needles and glowing droplets. Bottom-left: jagged "
        "top-down ground impact fracture crater web. Bottom-right: ornate 4-point celestial enchant glint diamond "
        "with tiny satellite sparkles. Use Case: Roblox ParticleEmitter single textures. Constraints: pure #000000 "
        "black background, generous padding around each item, no dividing lines, no labels."
    ),
}

GRID_4X4_MAP = {
    "raw_slash_4x4.png": "vfx_slash_4x4",
    "raw_ring_4x4.png": "vfx_ring_4x4",
    "raw_flame_4x4.png": "vfx_flame_wisp_4x4",
    "raw_lightning_4x4.png": "vfx_lightning_4x4",
    "raw_water_splash_4x4.png": "vfx_water_splash_4x4",
    "raw_void_vortex_4x4.png": "vfx_void_rift_4x4",
    "raw_torch_flame_4x4.png": "vfx_torch_flame_4x4",
}

SINGLES_2X2_GROUPS: dict[str, tuple[str, str, str, str]] = {
    "raw_singles_2x2.png": (
        "vfx_spark_streak",
        "vfx_star_flare",
        "vfx_smoke_puff",
        "vfx_dust_mote",
    ),
    "raw_elemental_singles_2x2.png": (
        "vfx_leaf_petal",
        "vfx_crystal_shard",
        "vfx_frost_flake",
        "vfx_solar_halo",
    ),
    "raw_craft_combat_2x2.png": (
        "vfx_rock_debris",
        "vfx_anvil_spark_burst",
        "vfx_ground_crack",
        "vfx_arcane_glint",
    ),
}


def black_to_white_alpha(im: Image.Image, noise_floor: int = 20) -> Image.Image:
    """Extract clean pure-white RGBA mask using max(R, G, B) luminance above noise_floor."""
    rgb = im.convert("RGB")
    w, h = rgb.size
    src = rgb.load()
    out = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    dst = out.load()
    span = max(1, 255 - noise_floor)
    for y in range(h):
        for x in range(w):
            r, g, b = src[x, y]
            luma = r if r >= g and r >= b else (g if g >= b else b)
            if luma <= noise_floor:
                continue
            norm = (luma - noise_floor) / span
            alpha = int(min(255.0, (norm ** 0.85) * 255.0))
            if alpha > 0:
                dst[x, y] = (255, 255, 255, alpha)
    return out


def _pack_cell_uniform(cell_rgba: Image.Image, target_size: int = CELL, gutter: int = GUTTER) -> Image.Image:
    """Keep uniform relative frame scale across a 4x4 grid while enforcing an 8px transparent gutter."""
    w, h = cell_rgba.size
    m = max(3, min(w, h) // 40)
    inner = cell_rgba.crop((m, m, w - m, h - m))
    usable = target_size - 2 * gutter
    iw, ih = inner.size
    scale = min(usable / max(1, iw), usable / max(1, ih))
    nw = max(1, int(round(iw * scale)))
    nh = max(1, int(round(ih * scale)))
    resized = inner.resize((nw, nh), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (target_size, target_size), (255, 255, 255, 0))
    ox = (target_size - nw) // 2
    oy = (target_size - nh) // 2
    out.paste(resized, (ox, oy), resized)
    return out


def _trim_gutter_box(cell_rgba: Image.Image, target_size: int = CELL, gutter: int = GUTTER) -> Image.Image:
    """Tight-crop and center an isolated single particle inside (target_size - 2*gutter)^2."""
    w, h = cell_rgba.size
    m = max(2, min(w, h) // 32)
    cropped = cell_rgba.crop((m, m, w - m, h - m))
    bbox = cropped.getbbox()
    out = Image.new("RGBA", (target_size, target_size), (255, 255, 255, 0))
    if not bbox:
        return out
    sprite = cropped.crop(bbox)
    sw, sh = sprite.size
    usable = target_size - 2 * gutter
    scale = min(usable / max(1, sw), usable / max(1, sh))
    nw = max(1, int(round(sw * scale)))
    nh = max(1, int(round(sh * scale)))
    resized = sprite.resize((nw, nh), Image.Resampling.LANCZOS)
    ox = (target_size - nw) // 2
    oy = (target_size - nh) // 2
    out.paste(resized, (ox, oy), resized)
    return out


def pack_grid_4x4(raw_path: Path, out_path: Path, noise_floor: int = 20) -> Image.Image:
    """Pack a 4x4 raw sakuga sheet into a 1024x1024 transparent Grid4x4 PNG."""
    im = Image.open(raw_path)
    rgba = black_to_white_alpha(im, noise_floor=noise_floor)
    w, h = rgba.size
    cw, ch = w / 4.0, h / 4.0
    sheet = Image.new("RGBA", (SHEET, SHEET), (255, 255, 255, 0))
    for r in range(4):
        for c in range(4):
            box = (int(round(c * cw)), int(round(r * ch)), int(round((c + 1) * cw)), int(round((r + 1) * ch)))
            cell = _pack_cell_uniform(rgba.crop(box), CELL, GUTTER)
            sheet.paste(cell, (c * CELL, r * CELL), cell)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return sheet


def pack_singles_2x2(
    raw_path: Path,
    out_dir: Path,
    names: tuple[str, str, str, str],
    noise_floor: int = 20,
) -> list[tuple[str, Image.Image]]:
    """Extract and center 4 single particle PNGs from a 2x2 raw sakuga grid."""
    im = Image.open(raw_path)
    rgba = black_to_white_alpha(im, noise_floor=noise_floor)
    w, h = rgba.size
    hw, hh = w // 2, h // 2
    boxes = [(0, 0, hw, hh), (hw, 0, w, hh), (0, hh, hw, h), (hw, hh, w, h)]
    out_dir.mkdir(parents=True, exist_ok=True)
    res: list[tuple[str, Image.Image]] = []
    for name, box in zip(names, boxes):
        cell = _trim_gutter_box(rgba.crop(box), CELL, GUTTER)
        cell.save(out_dir / f"{name}.png")
        res.append((name, cell))
    return res


def render_preview(items: list[tuple[str, Image.Image]], preview_path: Path) -> None:
    """Save a labeled contact sheet showing every extracted RGBA texture on dark backing."""
    cols, cell, pad = 4, 240, 16
    rows = max(1, (len(items) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * (cell + pad) + pad, rows * (cell + 34) + 52), (16, 20, 28))
    d = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    d.text((pad, 14), f"Open-Ro Sakuga ChatGPT VFX Flipbooks & Singles ({len(items)} masks)", fill=(240, 246, 255), font=font)
    for idx, (label, img) in enumerate(items):
        r, c = divmod(idx, cols)
        x, y = pad + c * (cell + pad), 44 + r * (cell + 34)
        card = Image.new("RGB", (cell, cell), (22, 26, 38))
        thumb = img.resize((cell, cell), Image.Resampling.LANCZOS)
        card.paste(thumb, (0, 0), thumb)
        sheet.paste(card, (x, y))
        d.rectangle((x, y, x + cell - 1, y + cell - 1), outline=(56, 68, 92))
        d.text((x, y + cell + 5), label, fill=(210, 224, 245), font=font)
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(preview_path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw-dir", type=Path, help="Directory containing raw ChatGPT black-bg PNGs")
    ap.add_argument("--out-dir", type=Path, help="Destination assets/meshes/vfx_tex directory")
    ap.add_argument("--preview", type=Path, default=None, help="Optional contact sheet PNG path")
    ap.add_argument("--noise-floor", type=int, default=20, help="Luminance cutoff [0..255] removing dark haze")
    ap.add_argument("--print-prompts", action="store_true", help="Print all 10 ChatGPT sakuga sheet prompts as JSON")
    args = ap.parse_args()

    if args.print_prompts:
        print(json.dumps(PROMPTS, indent=2))
        if not (args.raw_dir and args.out_dir):
            return 0

    if not args.raw_dir or not args.out_dir:
        ap.error("--raw-dir and --out-dir are required unless --print-prompts is set alone")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    previews: list[tuple[str, Image.Image]] = []
    for raw_name, out_stem in GRID_4X4_MAP.items():
        rp = args.raw_dir / raw_name
        if rp.is_file():
            img = pack_grid_4x4(rp, args.out_dir / f"{out_stem}.png", noise_floor=args.noise_floor)
            previews.append((out_stem, img))

    for raw_name, names in SINGLES_2X2_GROUPS.items():
        sp = args.raw_dir / raw_name
        if sp.is_file():
            previews.extend(pack_singles_2x2(sp, args.out_dir, names, noise_floor=args.noise_floor))

    if not previews:
        raise FileNotFoundError(f"No matching sakuga raw sheets found in: {args.raw_dir}")

    if args.preview:
        render_preview(previews, args.preview)

    print(f"Packed {len(previews)} Sakuga VFX assets -> {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
