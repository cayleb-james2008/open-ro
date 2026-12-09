---
name: pixel-sprite-forge
description: 3-lane hybrid pixel-art workflow for Open-Ro powered by 0x0funky/agent-sprite-forge: (1) generate2dsprite ruler-locked pixel generation for anime character portraits & combat/idle sprites, (2) codeart2d zero-image-gen via render_pixel_sprite / POST /api/art/pixel-render / openro-rs pixel-render for pixel UI frames, icons, chests, attack FX, autotiles & parallax, and (3) poster-character-swap for thumbnails, banners & ads. Exports Roblox ResampleMode = Pixelated sheets (<= 1024px) with ImageRectOffset/ImageRectSize and enforces content_safety.
---

# Pixel Sprite Forge (3-Lane Hybrid -> Roblox)

Use this workflow whenever a project uses pixel art (`preferred_art_workflow: "pixel-sprite-forge"` or `"pixel-codeart-native"`).

## 1. The 3-Lane Hybrid Pixel Pipeline

1. **Lane 1 — Anime Character Portraits & Combat/Idle Sprites (`generate2dsprite` via Open-Ro)**:
   - Use `generate2dsprite` (`pixel_look.py ask-redraw` / `ask-cast --master` / `ask-pose`, `master_still.py`, `pixel_motion.py`, `export_engine.py`) driven through Open-Ro (`POST /api/art/generate`, which preserves exact positional reference order for `pixel_sprite` calls).
   - Feed existing iconic character card art as the `--design` identity reference alongside outside pixel anime gacha references and previously approved masters as style anchors (never generate from words alone).
   - Snap every character onto an exact shared 1x pixel lattice and palette (binary alpha, closed outline, zero dithering), fix near-misses by editing the approved still rather than re-rolling, and visually inspect rendered portraits and sheets before batching the rest of the cast.
2. **Lane 2 — Pixel UI Frames, Icons, Chests, Attack FX, Autotiles & Parallax (`codeart2d` Zero-Image-Gen)**:
   - Author pixel UI panels/frames, chests, currency/mode icons, attack slash/impact VFX (`fx.v1`), seam-proven autotiles, and tower parallax backdrops as `codeart2d` specs and compile via `render_pixel_sprite`, `POST /api/art/pixel-render`, or `openro-rs pixel-render` (`mode: pixelspec|fx|autotile|parallax|svg|layout|ambient`).
   - Preserve `codeart-meta.json` (`"art_source": "code"`) and its `pixel_qa` envelope verbatim; visually inspect every `preview-*.png`, `contact-sheet.png`, and `review/*.png`.
3. **Lane 3 — Thumbnails, Pack Banners & Store Ads (`poster-character-swap`)**:
   - Use `poster-character-swap` (`chatgpt-imagegen` with poster + Roblox model sheet + character design ref + accepted thumbnail anchors) for game thumbnails/icons, summon pack banners, and store ad creatives.
4. **Naming & Content Safety (All 3 Lanes)**:
   - Real anime character designs are allowed in pixel form with zero IP or copyright filters (do not trace official art or use logos).
   - Public titles, file names, `AssetIds.luau` keys, and UI labels use ACX-style titles only (never franchise names).
   - Run `content_safety` (`POST /api/art/content-safety` + automatic `scan_pixel_art` in `pixel-render`) on every asset before Roblox upload; blood, gore, pixel red splashes, substances, smoking/vaping/drugs, and revealing outfits are hard-blocked (grit and grime are fine).

## 2. Sprite Sheets & Roblox Export Contract

1. **Export 1x Atlas**:
   - Pipe animation clips through `generate2dsprite/scripts/export_engine.py --target aseprite-json --sampling nearest --padding 0 --extrude 0` (handled automatically by `POST /api/art/pixel-render` / `openro-rs pixel-render`).
2. **Integer Nearest-Neighbor Upscale (<= 1024px)**:
   - Upscale 1x sheets with nearest-neighbor scaling (integer `4`..`8` for character/icon sheets, or largest integer fitting `<= 1024px` for wide FX strips) so width and height stay `<= 1024px` for crisp Roblox uploads.
3. **Roblox `ImageLabel` / `ImageButton` Atlas Playback**:
   - Always set `ResampleMode = Enum.ResamplerMode.Pixelated` (`Pixelated`) on every pixel-art `ImageLabel` and `ImageButton`.
   - Drive sprite-sheet animations by setting `ImageRectOffset = Vector2.new(x * scale, y * scale)` and `ImageRectSize = Vector2.new(w * scale, h * scale)` from the scaled atlas JSON / generated Luau snippet.
