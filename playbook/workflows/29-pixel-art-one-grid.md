---
type: workflow
status: active
updated: 2026-12-14
---
# Pixel games: one art pixel size everywhere

owner(2026-12-14, Anime Pixel X): "it feels very stapled together, and that's because pixels aren't matching from the background to the characters, like they're not the same pixel rate."

Use this on any 2D pixel game, before making or remaking art, and before calling it polished.

## 1. Measure the live screen first

Take a full-size capture from real play, name a few boxes (background, hero, enemy, menus) in a JSON file and probe it:

```bash
python3 scripts/pixel_screen_probe.py capture.png --regions boxes.json
```

`boxes.json` looks like `{"background": [90, 230, 440, 560], "hero": [625, 620, 765, 822]}`. It prints the screen pixels per art pixel for each box and says ONE or MIXED.

Anime Pixel X, 14 Dec 2026, 1920x1080: background 4.2 (a 1024x576 painting stretched to 112% of the view), heroes 2.1, enemies 2.2 with soft shading, smooth vector menus. That was the whole "stapled together" look.

## 2. Pick one art grid and hold everything to it

proposed(claude, 2026-12-14): decide the screen pixels per art pixel once (APX: 2 at 1920x1080, a 960x540 view) and draw heroes, enemies, backgrounds, effects, menus and fonts at that size.

- Ship files at 1x art pixels; let the engine scale them (Roblox: `ResampleMode = Enum.ResamplerMode.Pixelated`).
- No non-integer stretch, rotation or zoom on pixel art. Snap positions to the grid.
- One palette family, hard alpha edges, sheets 1024px or smaller.

## 3. Gate the files

```bash
python3 scripts/pixel_grid_gate.py --root <game repo> --manifest art_grid.json --glob 'assets/**/*.png' --list-failures
```

`art_grid.json` gives each folder its expected scale and colour limit; see the script's header. It fails mixed or fractional pixel sizes, soft edges, too many colours and oversized sheets. Regular patterns (checks, bricks) can look like a grid to it: open a flagged file before "fixing" it. It cannot catch soft 2x art that was already reduced to a small palette; step 1 does.

## 4. Fixing art that is already off grid

Tried 14 Dec 2026 on an arena painting, an enemy sheet and a card:

| Tool (MIT) | Result |
|---|---|
| [unfake.js](https://github.com/jenissimo/unfake.js) CLI (`crates/unfake-cli`, commit 6636868) | **Use it.** Rebuilt the card at 185x256 and the enemy at 164x156 exactly |
| [unfake.py](https://github.com/painebenjamin/unfake.py) | Same results on the clean files |
| [PixelRefiner](https://github.com/HappyOnigiri/PixelRefiner) detector | Best second opinion on soft files; browser app only |
| proper-pixel-art, Sprite Fusion Pixel Snapper | Turned sheets to mush |

```bash
unfake detect file.png
unfake downscale file.png -o out.png -s <scale> -m dominant
```

No tool recovers a grid from a painting that never had one. Redraw it at the target size.

## 5. What he judges: real Studio captures only

owner(2026-12-14): "yeesh we cant consider those screenshots from what doesnt even look like roblox studio. if anything you could make the characters pixel art and make the character pixel art as more robloxy esc characters"

- Never show him a flat-background render or a contact sheet as proof of art. Swap the art into the game (same file names and frame rects make it a drop-in), stage it locally, and capture it in Studio beside the current game.
- When attaching files in opencode-go, attach PNG/JPEG, not GIF ([400102] unsupported media format); the pixel-art grade gate writes a PNG contact sheet beside each GIF; read that.
- Keep the game's own drawn pixel style. A Roblox-blocky restyle was tried on 2026-12-14 and dropped by him the same day ("scratch the roblox esc characters").
- Pixel art is generated locally (owner 2026-12-14: "i dont want image gen involved unless its local"). Which model is the default is in the vault decisions.

## 6. One sheet per action, smooth

owner(2026-12-14): "letting each sheet belong to there characters individual action/dont cram everything into one image, and be sure these animations have enough frames and are smooth enough".

- One image and one game sheet per character per action (idle, attack, hit, each effect).
- Each animation gets its own 4x3 sheet: 12 frames the image model draws in order (owner 2026-12-14: "a 4x3 sheet for each animation"). No video model fills the in-betweens (owner 2026-12-14: "no video model doesnt fill every in between").
- Smooth it yourself after: align feet and body across frames, set holds and timing, fix single frames by whole pixels. Never cross-fade frames.

## 7. From a drawn sheet to a game clip

- Give the model the game's own sprite for the look, plus a picture of who the character is if the project requires one. Put both on a flat neutral grey: a green or magenta screen bleeds into the character.
- Cut frames by shape, shrink them onto the art grid with the cast palette (the MIT `pixel.py` in bunnyUFO/pixel-studio-comfyui does cutout, palette lock and outline).
- Stand every frame on the same ground row, then move it along a written travel path (lunge out, ease back). Do not take the model's placement in the cell as motion.
- First feed a shipped clip back through the step, upscaled on grey. It should come out on the same pixels. This caught a pin-the-feet rule that erased the lunge.

## 8. What the first full run taught

- Snap to the colors the shipped character already uses, counted from its sheets. A "shared cast palette" file matched none of them and dulled the art.
- A 16-frame sheet held one design across every frame, but the sword vanished or passed through the head in five. Ask for the held item in every frame, make two or three takes, and keep only good frames; a dropped frame's time goes to the one before it.
- Models draw a ground shadow and pale motion lines even when told not to. Remove both before shrinking.
- Lower rows can be drawn bigger. Compare a part that never changes size (the hair) and shrink only; something in front can hide hair, never add it.

## 9. The reference decides who shows up

owner(2026-12-14): "gojo is leaking out in those sheets, you gotta make and give it a better baseline reference to work with".

- A cast "style anchor" (another character's sheet) put that character's face and hair into three or four frames per sheet.
- Build one baseline per character from its own game art: two or three clean poses, no effects, one ground line. Attach it and the character's own reference picture, nothing else.
- Never name what you do not want. "No white hair, no blindfold" drew exactly that, with no picture of that character attached. Describe only what should appear.
- Check every cell for another character's features before using a sheet. This replaces the preset's cast anchor when sheets are drawn locally.

## Not yet settled

The way to make the art itself (rebuilt from drawn frames, or drawn by a model) is being compared on Anime Pixel X. Add the winner here.
