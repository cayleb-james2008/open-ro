---
name: pixel-sprite-forge
description: 3-lane hybrid pixel-art workflow for Open-Ro powered by 0x0funky/agent-sprite-forge: (1) generate2dsprite ruler-locked pixel generation for anime character portraits & combat/idle sprites, (2) codeart2d zero-image-gen via render_pixel_sprite / POST /api/art/pixel-render / openro-rs pixel-render for pixel UI frames, icons, chests, attack FX, autotiles & parallax, and (3) poster-character-swap for thumbnails, banners & ads. Exports Roblox ResampleMode = Pixelated sheets (<= 1024px) with ImageRectOffset/ImageRectSize and enforces content_safety.
---

# Pixel Sprite Forge (3-Lane Hybrid -> Roblox)

Use this workflow whenever a project uses pixel art (`preferred_art_workflow: "pixel-sprite-forge"` or `"pixel-codeart-native"`).

The selected game preset takes precedence. Anime Card Legends keeps its cast style lock from its preset and makes its frames with the base-first default below, not the old one-shot 4x3 kit. Its owner rejected toy-like minifigure rendering: preserve the established sprite proportions and visible pixel structure. Untitled Anime Card Game character cards use their illustrated workflow, not this skill. Both games require an actual relevant Pinterest image attached to every generated visual; use a generation route that supports that attachment.

## 1. The 3-Lane Hybrid Pixel Pipeline

1. **Lane 1 — Anime Character Portraits & Combat/Idle Sprites (base-first frames + `generate2dsprite`)**:
   - **Default (owner(2026-12-10): "have OpenRow default all of its pixel art workflows to using a baseline, ChatGPT image gen, but then iterating heavily on the effects to add all the frames that are missing"):** follow "Default for every pixel-art kit" in `playbook/workflows/02-art-pipeline.md`: one ChatGPT base still as the master, key poses by ChatGPT edit from it, in-betweens until each action meets its frame floor, and every effect as its own multi-frame sequence. The frames themselves are made with the `pixel-animate-from-chatgpt` skill (skills/openro-quality/pixel-animate-from-chatgpt), never with Google Flow or another video model. A one-shot 4x2 or 4x3 sheet is a sketch for prototyping only.
   - **Mandatory On-Disk Character Reference & Anti-Bleed Gate**: EVERY character, portrait, card, headshot, or pixel-sprite generation (`POST /api/art/generate`) MUST attach at least one existing, readable on-disk character reference (`character_ref` or `reference_images[0]`) — zero-ref or style-only calls fail closed (HTTP 400). Pass explicit roles in positional order `[character_ref, attack_ref?, style_ref?]`: `character_ref` supplies outfit, hair, accessories, and held weapons; optional `attack_ref` supplies canonical stance/weapon; optional `style_ref` (cast pixel-style anchor) injects `STYLE_ANCHOR_ANTI_BLEED` so ONLY pixel grid scale, outline weight, and shading style copy from the anchor — NEVER its pose, outfit, weapon, or attack. Every attached reference path and SHA-256 hash is recorded in `.meta.json` (`reference_hashes`).
   - **Strict Character-vs-VFX Separation**: Character sprite sheets MUST show **clean character body, outfit, held weapon, and combat pose ONLY** — ZERO baked-in projectiles, flying beams, blasts, or wide shockwaves extending past the character's body/weapon stance! Generate projectiles, flying slashes, beams, and hit bursts as **separate VFX assets** (`codeart2d` `fx_build.py` or standalone pixel VFX sprites) spawned at the atlas `release_anchor` and rotated/tweened dynamically across any arena distance or direction.
   - Prototype sketch only (`single-sheet-character` preset, never shipped as final): generate **1 evenly spaced 4x2 pixel-art sprite sheet** via Open-Ro `POST /api/art/generate` on a flat solid chroma-key backdrop (`#00FF00` green, or `#FF00FF` magenta for green characters; zero grid lines, zero text, zero drop shadows) with Row 1 = 4-frame clean idle stance (locked foot baseline) and Row 2 = 4-frame clean attack pose (windup -> lunge/aim -> strike/release pose -> recovery), plus **1 matching 3:4 pixel bust portrait**.
   - Process every frame (base-first or sketch) deterministically via `POST /api/art/sprite-sheet-slice`, `openro-rs pixel-slice`, or tool `pixel_slice_sheet`: trims non-divisible borders, slices (`assemble_frames.py --key chroma --pixel-art --slice ownership`), snaps to shared 1x pixel lattice (`pixel_reduce.py`), OKLab-quantizes (`palette_tool.py build` + `quantize-seq`, zero dithering), locks foot baseline, computes `release_anchor` (`{"x", "y"}`), runs deterministic `vfx_separation_qc` (flagging any attack frame wider than `1.6x` idle width), packs into the optimal `<= 1024px` Roblox `Enum.ResamplerMode.Pixelated` + `ImageRectOffset`/`ImageRectSize` sheet & atlas, and runs automatic `content_safety::scan_pixel_art` (plus `POST /api/art/content-safety`).
   - If a 4x2 sheet softens facial crispness or drifts proportions, fall back cleanly to 2x 4-frame strips or `generate2dsprite` `pixel_look.py` (`ask-redraw` / `ask-cast --master` / `ask-pose`, `master_still.py`, `pixel_motion.py`), editing near-misses rather than re-rolling.
2. **Lane 2 — Pixel UI Frames, Icons, Chests, Attack FX, Autotiles & Parallax (`codeart2d` Zero-Image-Gen)**:
   - Author pixel UI panels/frames, chests, currency/mode icons, attack slash/impact VFX (`fx.v1`), seam-proven autotiles, and tower parallax backdrops as `codeart2d` specs and compile via `render_pixel_sprite`, `POST /api/art/pixel-render`, or `openro-rs pixel-render` (`mode: pixelspec|fx|autotile|parallax|svg|layout|ambient`).
   - Preserve `codeart-meta.json` (`"art_source": "code"`) and its `pixel_qa` envelope verbatim; visually inspect every `preview-*.png`, `contact-sheet.png`, and `review/*.png`.
3. **Lane 3 — Thumbnails, Pack Banners & Store Ads (`poster-character-swap`)**:
   - Use `poster-character-swap` (`chatgpt-imagegen` with poster + Roblox model sheet + character design ref + accepted thumbnail anchors) for game thumbnails/icons, summon pack banners, and store ad creatives.
4. **Naming & Content Safety (All 3 Lanes)**:
   - Follow the target game's character and naming decisions; preserve existing internal IDs and user-selected names.
   - Run `content_safety` (`POST /api/art/content-safety` + automatic `scan_pixel_art` in `pixel-render`) on every asset before Roblox upload; blood, gore, pixel red splashes, substances, smoking/vaping/drugs, and revealing outfits are hard-blocked (grit and grime are fine).

## 2. Sprite Sheets & Roblox Export Contract

1. **Export 1x Atlas**:
   - Pipe animation clips through `generate2dsprite/scripts/export_engine.py --target aseprite-json --sampling nearest --padding 0 --extrude 0` (handled automatically by `POST /api/art/pixel-render` / `openro-rs pixel-render`).
2. **Integer Nearest-Neighbor Upscale (<= 1024px)**:
   - Upscale 1x sheets with nearest-neighbor scaling (integer `4`..`8` for character/icon sheets, or largest integer fitting `<= 1024px` for wide FX strips) so width and height stay `<= 1024px` for crisp Roblox uploads.
3. **Roblox `ImageLabel` / `ImageButton` Atlas Playback**:
   - Always set `ResampleMode = Enum.ResamplerMode.Pixelated` (`Pixelated`) on every pixel-art `ImageLabel` and `ImageButton`.
   - Drive sprite-sheet animations by setting `ImageRectOffset = Vector2.new(x * scale, y * scale)` and `ImageRectSize = Vector2.new(w * scale, h * scale)` from the scaled atlas JSON / generated Luau snippet.
