---
name: code-sprites
description: Draw pixel-art characters and animate them entirely in code, with no image model, one cheap worker job per character. A shared chibi body and shared idle, attack, hit and death clips keep the cast consistent; a character is one small JSON file of shapes. Use when asked for many pixel characters or animations without image generation, or to scale a pixel cast with parallel agents.
---

# Code-drawn pixel characters

Status: available, not yet the default. ART-014 (his 4x4 sheet, frame by frame) stays the default for Anime Pixel X until Cayleb picks between them (ART-017).

## One character

```bash
python3 scripts/code_sprites.py skills/openro-quality/code-sprites/characters/cursed_vessel.json --out <new folder>
```

Out come `idle`, `attack`, `hit`, `death` as equal-frame sheets at 1x (feet on one line, frame bottom-centre is the ground point), `atlas.json`, `clips.luau` (frame rects and timings for the game's sprite config), preview GIFs, `key.png` and `check.json`. Exit 1 names what is wrong: feet off the ground, clipped, frozen, sheet over 1024 px, bare-skin torso. `"facing": "left"` for enemies. Same input, same pixels.

## A whole cast (coordinator)

1. One job per character in `batch.json`: `{"id", "type": "sprite", "ask", "refs": [one picture of the character]}`. The ask names hair, outfit colours, one signature detail and the attack (`punch`, `slash`, `cast`).
2. `python3 scripts/asset_fanout.py batch.json --out ~/Work/scratch/<batch>`: one DeepSeek V4.1 Flash worker per character on OpenCode Go (up to three rounds), then a separate fresh session scores it. Brief: [sprite job](../asset-jobs/jobs/sprite.md).
3. Open every `key.png` beside its reference. The score only sorts; your eyes decide. A weak one gets a new job whose ask names the gaps; two tries, then fix the JSON by hand.
4. Keep winners in the game's repo as their JSON (the source) plus the rendered sheets.

## Change the motion or the look of the whole cast

Edit `clips.json` (keys per frame, eased; timings match the game's clips) or `bases/chibi.json`, then re-render every character. Never tune motion per character.

## Limits

- Side view, humanoid chibi only. A monster or a beast needs its own base file in `bases/`.
- Flatter shading than the image-drawn sheets, and hits and punches have fewer drawn details.
- Attack effects, map assets, portraits and shiny swaps are not drawn here.
- Workers take 10 to 20 minutes per character on V4.1 Flash. In the first trial two of three ran out of time once; the scored ones got 6.0 and 6.5 out of 10.
- Not yet loaded in the game. `death` is an extra clip the game's `ClipName` does not have; set `"outlineWidth": 1` if a game wants a 1px outline.

## Researched, not adopted (2026-12-14)

Neither outside tool below was run (the session's permission check blocked running third-party code), so no comparison of output quality exists. This renderer is not shown to be better than them.

- agent-sprite-forge `codeart2d` (MIT, source read): SVG rigs with QA. Aimed at about 48 px and marked last resort by its author.
- SpriteKiln (MIT): YAML 3D models rendered to pixel art in 8 directions. The best candidate for a top-down or 8-direction game; source read, not run.
- MeshForge voxel and pixel features: 3D modelling, not 2D character animation.
