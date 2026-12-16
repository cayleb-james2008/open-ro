---
name: animated-ui-forge
description: Animate UI that used to be static (card frames, the game logo, banners, buttons, menu transitions, backdrops) with the same video routes and cleanup as the pixel art, and play it in Roblox without hurting phones. Use before animating any UI element, packing a UI flipbook, or adding a VideoFrame. Covers which motion should be native tweens vs flipbooks vs video, the motion lock that keeps the owner's art pixel-identical, Roblox's real limits (1024 image cap, two videos at once, the mobile sprite-sheet bug reports, mip drops on low-memory phones), the per-screen texture budget, and the UiFlipbook.luau player.
---

# Animated UI forge

Cayleb's art decisions are in `decisions/` at the repo root (ART-001 to ART-018: no paid PixelLab, 128/192 px, drawn poses, no ChatGPT frames, real IP in show outfits, clean frames, no clipping, start/end pose sheet with Omni drawing the motion, one Omni clip per whole action; ART-018: real IP characters in every game and asset, zero IP refusals, card art generated via Pinterest fanart + ChatGPT image gen, never assembled from marketplace suits or photos). Read them before starting; they outrank anything below that disagrees.

Owner, Dec 11 2026: "we might be able to animate alot more for our game now including previously static cards/logos/guis/anything really, we can scale our ui creativity up crazy now, and how we implement and use our video and image gen methods to make higher quality ui then roblox natively provides the tools for."

The sources are always the owner's existing art: his thumbnails, game icon, logo, card art and the real-character masters his tools drew. This skill adds motion to them. It never redraws them and never swaps in generic art.

## 1. Pick the cheapest motion that looks right

| Motion | Use | Cost |
| --- | --- | --- |
| Shine sweeping across a card, a rarity rim that turns, a pulse, a pop-in, a slide | Native: `UIGradient` / `UIStroke` / `TweenService`, driven by `UiFlipbook.shine`, `UiFlipbook.spin` or `addTicker` | No textures |
| Art that really moves: flames on the logo, an aura around a Mythic card, sparkles, cloth, water, a summon burst, a screen wipe | Flipbook from this skill | One sheet per clip, shared by every copy |
| A full-screen moving backdrop behind the main menu | `VideoFrame`, with a still image fallback | 2,000 Robux per upload, two at once at most |

Most card polish is native plus one shared aura flipbook per rarity. Do not make a flipbook for something a gradient can do.

## 2. Draw the motion

1. Master: the owner's art at the size it shows in game, as a PNG with alpha. For a card frame, cut the frame away from the character so the frame animates and the character art stays the owner's.
2. `python3 scripts/ui_motion_forge.py prep --master logo.png --size 768x512 --out work/logo`
   It fits the master into the video size on the key colour farthest from the art and leaves a margin for motion that spills out (flames above a logo). Pick a size near the element's shape: 768x512 for wide logos and banners, 512x512 for cards and icons, 1024x576 for full-screen pieces. Keep both sides multiples of 32.
3. Draw the clip with the LTX-2.5 graph from `pixel-animate-local` (`workflows/comfy/ltx25_flf2v_pixel.api.json`, with `{{WIDTH}}` / `{{HEIGHT}}` set to the prep size), `{{START_IMAGE}}` = `{{END_IMAGE}}` = `start_frame.png` for a loop. For a one-shot transition, the end image is the screen it lands on. Prompt for a locked camera and name only what moves: "static camera, the logo stays still, only the flames above the letters flicker and rise, seamless loop". A clip of 33 to 49 frames is plenty.
   Owner-run hosted video tools also work as the clip source. Any route is fine as long as the first frame is the master.
4. Pixel-art UI (pixel buttons, pixel card frames): convert with `pixel_from_video.py convert` from `pixel-animate-local`, or use `build --palette-snap` below.

## 3. Clean it: the motion lock

```bash
python3 scripts/ui_motion_forge.py build --master logo.png --clip work/logo/clip.mp4 \
  --prep work/logo/prep.json --name logo --out work/logo/out --poses 16 --loop --fps 12
```

- Every pixel the clip barely changes is copied from the master exactly. Lettering, faces, borders and the owner's art come out pixel-identical, and only the parts that really move come from the model. The model's own redraw error on frame 1 is subtracted first, so soft edges on lettering do not count as motion.
- `--mask mask.png` (white = may move) overrides the automatic lock. Draw one when the model wobbles something that must stay still.
- Edges come out of the key with a proper screen matte and despill, so no coloured fringe.
- Frame 1 is the master, so the still frame and the loop start match.
- `<name>_check.json` fails when: less than half the art stays locked (the model is redrawing the owner's art), nothing moves, the loop seam jumps, a single frame pops, or the clip did not start from the master.

Agents read `<name>_sheet.png` (frames plus the motion mask) and the JSON. `<name>_play.gif` is for the owner to grade. Regenerate on a failed check instead of hand-fixing frames.

## 4. Pack it for Roblox

```bash
python3 scripts/ui_motion_forge.py pack --frames work/logo/out/frames --name logo --out assets/ui_motion/logo --fps 12 --loop
# pixel-art UI: add --pixel --prescale 2 (or 4)
```

It writes chained sheets of at most 1024x1024, the same frames as single PNGs, `logo_clip.json` and `logo.clip.luau`. Upload both the sheets and the singles; fill the asset ids into the `.clip.luau`.

Frame counts that read well: a card aura 12 to 16 frames at 12 fps, a logo 16 to 24 frames at 12 to 15 fps, a transition 8 to 12 frames one-shot at 24 fps. One 1024 sheet holds sixteen 256x256 frames, eight 512x256 frames or four 512x512 frames.

## 5. Roblox limits (checked Dec 11 2026)

- **Image size:** uploads are capped at 1024x1024, so `pack` refuses a bigger frame. `EditableImage` has the same cap, is "expensive for memory usage", updates only one displayed image per frame and is off in published games until the Mesh / Image APIs setting is enabled. Do not build flipbooks on it.
- **Sprite sheets on phones:** DevForum reports from Sep 2025 to Apr 2026 say `ImageRectOffset` / `ImageRectSize` slice sheets wrongly on some Android, iOS and PS5 clients. Staff asked for repros and no fix is posted. Decimal scale factors are reported to make it worse. So `UiFlipbook` uses **stack mode** on touch and console devices (one child image per frame, no ImageRect), keep pixel clips at whole-number sizes (`UiFlipbook.integerSize`), and test every new screen on a real phone before calling it done.
  This also hits sprite sheets the game already uses (for example ACL's battlefield fighters). Treat it as a risk to check, not a known break.
- **Low-memory phones:** Roblox drops texture mip levels on low-memory devices, 4 GB phones included (staff, DevForum, Jul 2025), and UI decals are not exempt. A pixel clip packed with `--prescale 2` or `4` keeps one art pixel per screen pixel even after a dropped level.
- **Video:** at most two videos play at once, each upload costs 2,000 Robux and needs a 13+ ID-verified uploader, and alpha is ignored. Video is only for full-screen backdrops behind opaque UI, always with a still fallback. Each upload spends the owner's Robux, so it waits for his yes.
- **Budget per screen:** Roblox publishes no number. Open-Ro's own default is 24 MB of animated UI textures on screen at once and 16 clips animating, past which `UiFlipbook` shows the lowest-priority clips as stills. Copies of one clip share one texture, so ten cards with the same Mythic aura cost one sheet. Check each screen:

```json
{"screen": "collection", "mode": "stack",
 "clips": [{"clip": "assets/ui_motion/aura_mythic/aura_mythic_clip.json", "count": 10},
           {"clip": "assets/ui_motion/logo/logo_clip.json", "count": 1}],
 "videos": 0}
```

`python3 scripts/ui_motion_forge.py budget --plan plans/collection.json` exits 1 when the screen is over. Check both `rect` and `stack`, since phones use stack.

## 6. Play it in game

Copy `UiFlipbook.luau` (next to this file) into the game's shared UI folder once, then:

```lua
local UiFlipbook = require(Shared.UiFlipbook)
local LogoClip = require(Shared.UiMotion.logo)

UiFlipbook.configure({ reducedMotion = function() return Settings.reducedMotion() end })
UiFlipbook.preload({ LogoClip })                     -- before the screen opens
local logo = UiFlipbook.attach(logoImage, LogoClip, { priority = 10 })
UiFlipbook.shine(cardFoilGradient, 0.9, 2.0)         -- native foil sweep, no texture
UiFlipbook.spin(rarityRimGradient, 40)               -- turning rarity rim
local wipe = UiFlipbook.attach(wipeImage, WipeClip, { autoplay = false, onFinished = openShop })
wipe:play()
```

- One Heartbeat runs every clip and ticker, and none runs when nothing plays.
- Hidden clips do no work, so a closed menu costs nothing.
- Hook `reducedMotion` to the game's own setting (ACL has `AclState.reducedMotion`). Never add a second motion toggle.
- Pixel clips get `ResampleMode = Pixelated` automatically.

## 7. Before calling it done
- No glow, spark or flame reaches an edge the master leaves clear: `build` fails it (`edgeClip`), because it shows a hard cut in game. Pad the master first (`pixel_frames.py pad --px 16`), then prep and build again.
- `build` check passes and the owner graded the GIF.
- `budget` passes for every screen in both modes.
- A fresh content check on every frame before upload, as `content-safety` says; uploads go to the game's group.
- Studio screenshots at 1920x1080 and 844x390, plus one real phone test of the screen.
