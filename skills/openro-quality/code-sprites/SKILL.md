---
name: code-sprites
description: Make and animate pixel-art characters entirely in code, with no image model. Cut body pieces from a game's own drawn art and mix and recolour them to match its style, or draw from shapes when there is no art. Shared idle, attack, hit and death clips. Use when asked for many pixel characters or animations without image generation, or to scale a pixel cast with parallel agents.
---

# Code-drawn pixel characters

Status: available, not yet the default. ART-014 (his 4x4 sheet, frame by frame) stays the default for Anime Pixel X until Cayleb picks between them (ART-017).

## A new hero, every pixel from code

`characters/brass_courier.json` is the worked example at the drawn cast's size and finish: no drawing and no image model anywhere.

```bash
python3 scripts/code_sprites.py skills/openro-quality/code-sprites/characters/brass_courier.json --out <new folder> --clips idle,walk,attack,attack_cast,hit,death
```

What closes the gap to drawn art: `bonesOnly` so every part is yours; near-black `outline`; extra ramps per material (`hair`, `hair_hi`, `hair_dk`) clipped onto the base shape as hand-placed shadow and streak shapes; many small clips (folds, seams, buckles, a band on a boot); a spiked silhouette with a different length on each spike. Edit a colour, drop a `group` or swap the hand parts to get a new variant.

## Steady an existing cast (same characters)

For a game that already has drawn characters. owner(2026-12-14): "stylization and keeping the characters likeness still arent nailed". This keeps every character's own drawings and only fixes the motion.

```bash
python3 scripts/sprite_steady.py --game <game repo> --out <new folder> [hero ...]
```

- Idle: one drawing, the body above the hips sinking a few pixels, feet and face never stretched, one blink. The drawn idles it replaces stretched the whole figure by about an eighth and reshaded every frame.
- Attack and hit: poses, flashes and effects stay as drawn; a held pose stays one drawing; standing frames are the idle drawing.
- Sheets keep the game's frame rectangles, so only the images change.
- `eyes.json` holds each character's eye box (from feet middle - 30, top of figure + 10). No box, no blink (masks, blindfolds, shut eyes, beasts). Zoom on every new box before shipping it.
- Cost: cloth and ribbons that fluttered in a drawn idle now hold still.

proposed(claude, 2026-12-14): do not mix one character's head onto another's body in an existing cast; it reads as a different character.

## Drawn pieces (a pose no drawing has)

When the game already has drawn characters, do not redraw with shapes. A kit (`kits/<name>.json`) lists which pixels of one drawing belong to which body part; the same skeleton and clips move them, so the style is the drawing's own. `heads.json` lists heads that fit that body.

```bash
python3 scripts/code_sprites.py new.json --art <game>/assets/ui/sprites --out <new folder>
```

`new.json` is all a new character needs: `{"name": "frost", "kit": "cursed_vessel", "head": "thunder_slayer", "recolor": {"head": [["#fbdd4a", "#8fd8ff"]], "body": [["#34274a", "#1f4a3c"]]}}`. Each recolour moves one colour family and keeps the drawn shading; pick `from` colours out of the source art. `head` and `recolor` are optional.

Recolour by colour family: `[from, to]`, or `[from, to, degrees]` to sweep up highlights and streaks. A kit piece can name `keep` polygons (bare fists) that no recolour touches.

First blind check (2026-12-14, a reviewer that did not make them): mixed characters scored 6.25 of 10 on average against 6.5 for drawn ones, and it could still pick them out because they share one body. More bodies is the next step.

A new body is a new kit: copy `kits/cursed_vessel.json` and redraw its polygons over the new drawing (coordinates are pixels inside `cell`). Art stays in the game's repo; kits hold coordinates only.

Limits of pieces: one body so far (human build), a swapped head does not grimace when hit, the far arm is only its fist, and a recolour can leave stray pixels of the old colour. Look at every `contact.png`.

## Shapes only (no art to copy: monsters, props)

Flatter and chunkier than drawn art; he rejected it as a stand-in for the game's style (2026-12-14: "the workflow to be better at copying the style and getting the same kind of feel").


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
