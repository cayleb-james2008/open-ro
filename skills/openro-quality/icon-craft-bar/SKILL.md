---
name: icon-craft-bar
description: The measurable quality bar, per-kind recipes and generate-audit-critic-regenerate loop for Roblox simulator/anime game icons (currency, pets, eggs, potions, weapons, gamepasses, boosts). Use before generating, accepting or replacing any icon so results match Pet Simulator 99 / Blox Fruits / Anime Defenders class art instead of small, flat, samey placeholders.
---

# Icon craft bar

> Tool names here such as `studio_stage_content`, `asset_forge_*`, `terrain_sculpt`, `world_kit` or `/api/...` belong to the parked desktop app and are not available. Build with the current skills (`roblox-voxel-forge`, `object-modeling`, `roblox-cube`) and verify with `scripts/factory.py gate <game> --full`, `scripts/verify_captures.py check` and `scripts/player_panel.py run <game>`.

Principles distilled from top simulator and anime games, cross-checked against published guidance (see Sources; numeric targets marked own-heuristic are not source-backed). Follow the owner's chosen references and the active game preset.

## Always image-generated, always with references

Every shipped icon is made by an image model, never by code. Even small or cheap image models produce top-quality icons when given reference images (the method used for the anime card game): before generating, save the game's own style anchors (for a game based on a show, real screenshots of it) into `.openro/visual_refs/style/` and 3-4 real icon/UI images from popular Roblox games into `.openro/visual_refs/ui/` (`research_roblox_game`, `teardown_game`, `teardown_screenshot`), then run `ui_kit_generate` in `per_icon` mode. The tools attach those references to every icon and retry, and to every other UI asset (game pass art, thumbnails, buttons) made through `art_generate`, so nothing is generated from text alone. Procedural icons (`generate_glossy_icon`, `procedural_fallback`), Blender primitives and any icon with no image-generation record are placeholders: they are listed in `art/PLACEHOLDERS.md`, `icon_audit` fails, and the run cannot finish while any exist. If the image limit is hit, do not substitute them: say so plainly, wait for the reset and run `ui_kit_generate` per_icon again.

## Numeric bar (check at 256px master, then downscale)

| Property | Target |
|---|---|
| Canvas / master | 512 or 256 square, transparent bg, subject centred on its visual mass |
| Fill ratio | Subject bbox covers 78-92% of the canvas on the long side (never < 70%: tiny-in-frame is the #1 defect). Padding >= 4% for glow/outline |
| Silhouette | One dominant shape, readable as solid black fill at 32px. No thin spikes < 3px at 256 |
| Outline | Dark, hue-shifted (not pure black) 6-10px at 256 (2-4% of canvas), uniform weight across the whole set |
| Value steps | >= 3 tones per material (shadow / base / light) plus 1 specular accent; luminance range of subject >= 60 (0-255) |
| Light | One light direction for the whole set: top-left, ~45deg. Highlights top-left, core shadow bottom-right, rim light bottom-right 10-15% |
| Saturation | Mid-high, 60-90% on the hero hue; one accent complement <= 15% of area |
| Glint | 1 hard star/diamond glint (>= 6% of canvas) on shiny kinds, plus 2-4 small sparkles; max 2 glints per icon |
| Readability | Roblox shows experience icons at ~150px and says to preview small. Check 150 (full read), 64 (inner detail: face, facet), 32 (kind identifiable, outline visible, no mush) |
| Detail budget | <= 5 distinct internal shapes (own heuristic; sources only say fewer elements = faster read). Detail adds only if it survives 64px |
| Background | Transparent, or a soft rarity glow/sunburst behind (never a flat opaque square unless a card tile) |
| Edge quality | Anti-aliased, no halo of white/black fringe, no clipped edges at canvas border |

## Rarity colour language

Common grey-white/`#B8C0CC`, Uncommon green `#4ADE80`, Rare blue `#3B82F6`, Epic purple `#A855F7`, Legendary gold/orange `#FBBF24`, Mythic red-pink or rainbow `#F43F5E`, Secret/Exclusive cyan-black or animated shimmer. Rarity shows via rim colour, backdrop glow and sparkle count, never by changing the subject's silhouette rules. Currency convention: coin = warm gold, gem = cyan/magenta crystal, premium (Robux-like) = green/teal, event token = themed hue. Do not reuse one hue for two currencies.

## Per-kind recipes

| Kind | Shape | Palette | Glint / extra | Mistakes |
|---|---|---|---|---|
| Coin | Thick disc seen 3/4 or front, raised rim, embossed emblem | Gold ramp (dark `#B45309`, base `#F59E0B`, light `#FDE68A`) | Diagonal sweep + star glint top-left, 1 edge thickness visible | Flat yellow circle, text on coin, no thickness |
| Gem | Faceted cut (hex/diamond), 5-7 facets with distinct tones | Single hue + lighter facet + white top facet | 2 glints, inner refraction line | All facets same tone, pastel mush, too round |
| Egg | Tall oval 1.25:1, spots/patterns specific to biome/rarity | Base hue + 2 pattern hues + rarity glow | Top-left highlight band, optional crack/glow seam | Plain white ovals, identical eggs differing only in hue |
| Pet | Chibi, head ~60% of body, big eyes with 2 highlights, simple ears/tail as silhouette hook | 2-3 body colours + belly lighter tone + blush accent | Eye shine, cheek sparkle, small ground shadow | Realistic proportions, tiny eyes, species only distinguished by colour |
| Potion | Rounded flask, cork/stopper, liquid with meniscus line | Liquid hue saturated, glass pale blue-white | Bubbles, rim highlight, liquid glow | Opaque bottle, no liquid level, cloudy glass |
| Sword/Weapon | Strong diagonal 45deg, oversized blade+guard vs hilt | Steel ramp + one accent hue on guard/gem | Edge gleam streak, gem glint | Horizontal/vertical stiff pose, thin blade lost at 32px |
| Crown | Wide base band, 3-5 points, jewels | Gold ramp + 1-3 jewel hues | Jewel glints, top highlight | Points too thin, too many tiny jewels |
| Gamepass | Iconic pass silhouette (sovereign crown, clover, supernova star, turbo comet, twin currency+shard, slotted squad cards) matching the game's ONE single style-lock reference (same `.acx` ink weight, shading & glints as all HUD icons); composited at ~77% fill onto `512x512` `#0B0C11` with subtle semantic radial glow for Roblox Store circular crop, plus matched `256x256` Night/Day `gp_*` shop icons | `badgeColorHex` semantic glow over `#0B0C11` + hero pass hue | Sharp cel specular glints, sparkles; **strictly zero baked text or numbers** (no `"2x"`, `"x10"`, `"+1"`, `"VIP"` inside art — Roblox Store & in-game titles carry the text) | Separate glossy mobile-game style drifting from HUD icons, generic reused star/crown, or text baked inside the badge |
| Boost | Perk object (lightning, arrow-up, clover) inside a rounded orb/badge | Energetic saturated single hue per boost type | Motion lines or aura | Same lightning for luck/speed/damage |
| Gift / Chest | Box with ribbon/bow or banded chest, lid slightly open | Warm accent + contrast ribbon | Light spilling from opening, sparkles | Closed brown box, no reward cue |
| Key/Ticket/Token | Bold simple outline, ring/notch distinctive | Metal ramp + hue accent | Single glint | Thin details disappear at 32px |
| Currency pile/Bag | Pile of 3-5 units overlapping, or sack with symbol | Same ramp as the single currency | Top coin glint | Sack unrelated to currency colour |
| Rebirth/Prestige/Stat | Symbolic emblem (cycle arrows, wings, flame) in badge | Cool or hot single hue + gold rim | Aura/glow | Stock UI arrow glyph, flat vector |

## Full Custom Icon Vocabulary (Icons Over Text)

- **Complete style-locked vocabulary, generated before the screen is wired.** owner(2026-12-10): "making icons instead of including so much text" - every launch build MUST ship a complete style-locked custom icon set (same ink weight, light direction and Day+Night twins as the rest of the set) covering: currencies, elements/factions, drops/loot (gear, ore, XP, chests), star pips (filled/empty), combat states (auto/manual/strike/pause/speed/ult), mode badges, power flame, and audio toggle. Missing vocabulary is a placeholder gap: list it in art/PLACEHOLDERS.md and generate it first - never substitute a generic stand-in.
- **One single reference image style across ALL icons & large button-filling sizing.** owner(2026-12-10): "Change up these icons too across the whole game to follow one style/1 reference image attached when generating the icon sheets/icons need to be larger, to fit there buttons/fill there space better." — EVERY icon sheet in a game MUST be generated from the EXACT SAME single Pinterest style reference image (never mix two different icon sets from different prompts/days), trimmed tightly to its bounding box (fill >= 86% of canvas), AND rendered large inside buttons (~60–72% of button height: e.g. 32px icons inside 54px menu tiles, 40–44px on primary Summon CTA, 24–28px on 36–42px action buttons) so icons fill their button space boldly instead of floating like tiny dots.
- **Icons over text.** owner(2026-12-10): "making icons instead of including so much text" - NEVER reuse 1 generic icon across unrelated actions, and NEVER write 4-word labels where a crisp icon + number is faster to scan (gem icon + number, star pip, power flame + number). Keep text to short supporting names and numbers only.
- **Stage-preview drop tiles use this vocabulary.** owner(2026-12-10): "the drops also clearly shown" - First-Clear Gems, Gold, Gear, and XP/Ore in the Stage Preview Popup and Boss Rush ladder MUST be rarity-framed icon tiles with quantities drawn from this set, never text-only reward lines.

## Samey-set checklist (fail the set if any box is unchecked)

- [ ] Same fill ratio (+-6%), outline weight, light direction and rendering style across all icons.
- [ ] Every icon is identifiable by shape alone (colour supports, never carries; also colourblind-safe). Every icon has a unique silhouette: blur all icons to 16px and black-fill; no two should be confusable.
- [ ] Every icon has a unique dominant hue OR unique shape (ideally both) within its category; hue-only differences between two icons are a failure.
- [ ] Rarity differences are visible at 32px (rim/glow colour), not only in detail.
- [ ] Pairwise perceptual similarity (colour histogram + shape hash) below the audit threshold; at most 2 icons share any dominant hue family per 12.
- [ ] No near-duplicate generated twice under different names; no placeholder/procedural fallback left.
- [ ] Set looks cohesive on a shared contact sheet at 64px over the actual HUD background.

## Polish loop

0. One function per icon; do not reuse a glyph for two meanings, reuse genre-familiar symbols (coin, gem, heart) over invention.
1. Generate: either **batched spaced `2x2` / `2x1` pure `#000000` black style-locked sheets** (`build_style_locked_icon_sheet_prompt` — 4x faster for bulk coherent icon sets across HUD, potions, upgrades, skills, AND GamePasses while locking identical ink weight and lighting across all slots; follow with ink-safe slicing, RGB alpha-bleed, and `derive_day_icon()` for Night+Day parity) OR `per_icon` for targeted single-icon repairs/reruns (`build_single_icon_prompt_for` with `has_refs=true`, NEVER forcing `"3D"` over 2D anime ink references). Never mix two art directions across HUD icons and Store GamePasses.
2. Machine audit (cheap, deterministic): fill ratio, alpha fringe/clipping, outline presence, luminance range, value-step count, 32px downscale contrast, set similarity matrix. Any hard fail skips the critic and goes to step 4 with the defect list.
3. Critic (vision): score with `ui-critic-rubric` icon criteria at 256 AND 32px, comparing against reference icons from `.openro/visual_refs/ui/`. Accept at >= 8/10 with no hard defect. Must name exact defects ("fill 61% < 78%", "gem facets same tone", "sword vertical").
4. Targeted regenerate: feed back only the listed defects as concrete prompt edits ("enlarge to 85% fill", "add 3rd mid-tone facet"), keep what passed. Never regenerate with an unchanged prompt.
5. Keep regenerating with the references attached (the tool runs 4 rounds on its own). If an icon still fails, change the references or the prompt and run again; never swap in a procedural icon and never silently ship a < 6 icon.
6. Finally audit the whole set against the samey checklist; regenerate only the offenders.

## Sources
- Roblox experience icons (512x512 template, shown ~150px, preview small, avoid ambiguous small corner symbols, keep square): https://create.roblox.com/docs/production/publishing/experience-icons
- Game Developer, icon design rules (shape-only recognition, colour supports, fewer elements = faster read, one style per set, check side by side, no text inside, one function each): https://gamedeveloper.com/design/icon-design-rules-you-should-know
- MobileGamer.biz, Flarup/Rublev (unique silhouette, readable at 32px and fine at 1024px, avoid thin lines and low contrast, test on busy backgrounds, small details become clutter, text unreadable): https://mobilegamer.biz/how-to-make-an-iconic-icon/
- Roblox art-style tutorial (limited palette, simple icons at small size, do not rely on colour alone): https://create.roblox.com/docs/en-us/tutorials/curriculums/user-interface-design/choose-an-art-style

## Verified vs assumed
- Verified: 512 master; ~150px display size; silhouette-first; 32px readability; one style across a set; avoid text in icons; clutter hurts small-size reads; shape over colour.
- Assumed (from memory/experience, no source found; treat as tunable): fill 78-92%, outline 2-4%, light top-left 45deg, 3 value steps, luminance range >= 60, saturation 60-90%, glint counts, rarity hex colours, per-kind recipes, 5-detail cap, 3-round loop. Game-specific claims (Pet Sim 99, Blox Fruits, Anime Defenders, Bee Swarm) could not be verified: searches returned no analysis of those games' UI. Validate by eyeballing live references in `.openro/visual_refs/ui/`.
