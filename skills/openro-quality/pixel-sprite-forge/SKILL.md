---
name: pixel-sprite-forge
description: Pixel-art character, icon, prop, and sprite-sheet workflow powered by 0x0funky/agent-sprite-forge (`generate2dsprite` and `video2dsprite`). Enforces one approved 1x master per character, style-anchor attachment across every asset in a set, edit-not-reroll fixes, content-safety scanning, and Roblox export (`ResampleMode = Pixelated`, integer 4x-8x nearest-neighbor scale <= 1024px, `ImageRectOffset` / `ImageRectSize` atlas frames).
---

# Pixel Sprite Forge (`generate2dsprite` -> Roblox)

Use this workflow whenever a project uses pixel art (`preferred_art_workflow: "pixel-sprite-forge"`, or `art_workflow {action: "save_preset", preset: "pixel-sprite-forge"}`).

## 1. Master Still & Style-Anchor Rules

1. **One Approved 1x Master per Character**:
   - Build a clean character still with `master_still.py`, then convert/redraw at exact planned 1x logical pixel height (`pixel_look.py ask-redraw` / `redraw` or `ask-master` / `master`), quantized palette (<= 48 colors), closed outline, binary alpha, and zero dithering.
   - Save the approved master and peer set assets as style anchors (`style_lock` / `art/sprites/anchors/`).
2. **Attach Style Anchors on Every Set Generation**:
   - Never generate a cast member, icon, or sheet from words alone.
   - Always attach the approved master / earlier accepted set assets (`pixel_look.py ask-cast --master <first-master.png>`), plus outside pixel-art UI/icon references where relevant.
3. **Fix Near-Misses by Editing**:
   - Use `master_still.py edit` or `pixel_look.py ask-pose` / `pose` on the approved still rather than re-rolling from scratch.
4. **Naming & Content Safety**:
   - Real anime character designs are allowed in pixel form with zero IP or copyright filters.
   - Public titles, file names, `AssetIds.luau` keys, and UI labels use ACX-style titles only (never franchise names).
   - Run `content_safety` on every generated/edited image before Roblox upload (blood, gore, pixel red splashes, substances, smoking/vaping/drugs, and revealing outfits are hard-blocked; grit and grime are fine).

## 2. Sprite Sheets & Roblox Export Contract

1. **Process & Export 1x Atlas**:
   - Slice/register sheets with `generate2dsprite.py process`, `scale_frames.py`, `build_animation_clips.py`, and `export_engine.py --target aseprite-json --sampling nearest`.
2. **Integer 4x–8x Nearest-Neighbor Upscale (<= 1024px)**:
   - Upscale the exported PNG sheet with `image_process` op `{"op": "pixel_scale", "scale": 4}` (integer `4`..`8` using nearest-neighbor `Image.Resampling.NEAREST`, keeping width and height `<= 1024` for Roblox upload).
3. **Roblox `ImageLabel` / `ImageButton` Atlas Playback**:
   - Generate the Roblox frame table with `art_workflow {action: "roblox_atlas", aseprite_json: ..., scale: 4, title: "..."}`.
   - Always set `ResampleMode = Enum.ResamplerMode.Pixelated` (`Pixelated`) on every pixel-art `ImageLabel` and `ImageButton`.
   - Drive sprite-sheet animations by setting `ImageRectOffset = Vector2.new(x * scale, y * scale)` and `ImageRectSize = Vector2.new(w * scale, h * scale)` from the scaled atlas metadata.
