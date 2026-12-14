---
name: ui-style-recipes
description: Pick and build a Roblox UI style from the player's references, defaulting to the Dark ACX Obsidian toolset preset. Covers Progressive Disclosure & Anti-Cramming (1 primary job per screen, 1–2 resting actions + essential status, 1-tap popovers/drawers/toggles for secondary filters/rates/options/materials/weather breakdowns, zero HUD rail collisions or duplicated info on 844x390), Dark ACX Obsidian tokens, Icon Prominence (icons >= 1.5x adjacent text, 28–36px, tight 4–5px gap), Roblox Topbar-Lane Reclamation (IgnoreGuiInset = true, X >= 166px safe lane), Mobile-First Big Battle Stage & readable names with the owner-selected artwork, the Mandatory Layout-Twist rule, Zero-Lazy-Icons and tiered upgrade icon escalation, Zoom-In scrollable readability, native chunky-button fallback, shop layout order, scaling basics, motion recipes, and where text should live. Use before gui_compile or any button, shop, or HUD work.
---

# UI style recipes

For Untitled Anime Card Game and Anime Card Legends, the selected project preset takes precedence: every generated visual must attach an actual relevant Pinterest image and record its pin URL.

Read with `polished-hud` and `roblox-ui-kit-forge`. `polished-hud` owns the readability bar (contrast, safe areas, verification). `roblox-ui-kit-forge` (`scripts/ui_kit_forge.py`) owns replacing generic bare `UICorner`/`UIStroke` frames with a bespoke 8-Piece Pixel or Stepped-Voxel UI Kit (`ScaleType.Slice` vs fixed `ScaleType.Fit`). This skill owns how a style is chosen and built.

## Default UI toolset preset: Dark ACX Obsidian (honor explicit user references)

1. Look at the references in `.openro/visual_refs/ui/`. When the player provides explicit visual references, pull design tokens directly from them (3 to 5 colors, corner radius, stroke width and color, font, shadow offset) and honor their requested aesthetic.
2. When no explicit reference overrides the aesthetic, default to **Dark ACX Obsidian**:
   - **Surfaces & Geometry:** Matte obsidian windows (`#0B0C11` primary window fill, `#07080C` backdrop, `#0C0E14` / `#12151D` / `#181C26` layered cards), crisp `10px` `UICorner` radius, **`lipPx = 0`** (no thick bottom lip clutter), and **`1.5px` cool-slate hairline borders (`#2D3240`)**.
   - **Floating `hudTile` Nav Buttons:** Smoked `#0B0D13` square tiles framed by a vibrant `2.5px` colored neon rim, oversized style-locked icon, compact top-left hotkey badge, and top-right alert/count badge.
   - **Matte ACX Windows:** `#0B0C11` window chassis crowned with an angled accent title ribbon and an inset glowing corner `[X]` button whose glow aura stays cleanly inside viewport bounds.
   - **CTAs & Palette Discipline:** Saturated deep emerald, royal violet, or crimson action buttons (`lipPx = 0`, `1.5px` stroke, optional embedded dark cost pill). **Zero yellow/pastel/bubble-gloss clutter** unless explicit player references ask for it.
   - **Icon Prominence & Tight Icon-to-Text Spacing:** Make icons visibly larger than adjacent text (`>= 1.5x` label `TextSize`, `1.75x` default: `28–36px` — `30px` standard `button_icon_px` / `36px` `hero_icon_px` `iconSlot`/`iconPopout`) and hug them tightly to the text with a **`4–5px` gap** (`icon_text_gap_px = 4` in `LabelRow` / pills / headers). Never pair tiny `16–20px` icons with wide `8–12px` dead gaps next to `14–16px` labels.
   - **Roblox Topbar-Lane Reclamation & Mobile-First Big Battle Stage:** Set `IgnoreGuiInset = true` and `ScreenInsets = Enum.ScreenInsets.None` on the HUD `ScreenGui` (`AnimeUiKit.CreateHudScreenGui`) and place desktop & mobile HUD / Battle headers inside the reclaimed topbar lane at **`X >= 166px`** (`AnimeUiKit.GetTopbarSafeInset`, keeping Roblox's top-left `0..160x54` CoreGui corner completely unobstructed). Reclaiming that 58px band keeps `844x390` mobile battle stages, summon banners, and fighter cards huge, clear, and unobstructed.
   - **Readable chosen names:** Preserve the owner-selected character artwork and display names. Fit card and combat labels at mobile `844x390` without truncating or renaming them.
3. Other style families (such as **chunky** saturated buttons for simulators, obbies, or pet games) remain available whenever player references explicitly call for them.

## Mandatory Layout-Twist Rule

Every game built with OpenRO shares the **Dark ACX Obsidian** component craft, 24 FPS animation bar, and style-locked Day+Night icon bar, **BUT MUST vary its HUD and screen layout geometry across games** rather than cloning one layout. Pick a layout twist that fits the genre and core loop:

- `floating_2col_left_stage` — compact 2-column floating `hudTile` rail on the left, open center stage, bottom action dock.
- `right_rail_dock_corner_hub` — vertical right-edge icon dock paired with a top-left compact status/currency hub.
- `bottom_arc_action_deck` — wide bottom-centered ability/card arc with minimal top-corner status chips.
- `split_corner_clusters` — four lightweight corner clusters leaving the central 3D arena/world wide open.
- `compact_drawer_wide_world` — collapsible utility drawer + persistent primary action cluster for exploration/world games.
- **Settings Icon Placement Flexibility:** Depending on the chosen layout twist, the icon-only Settings gear button (the single home of Light/Dark switching, #67) may live either in the **top-right corner** OR cleanly inside the **side HUD rail**.

## Zero-Lazy-Icons & Tiered Icon Escalation

- **NEVER reuse HUD icons across potions, items, or upgrades** (no borrowing the HUD luck clover, coin, or star for shop/upgrade items).
- **Distinct Potion Bottles:** Every potion MUST have its own distinct illustrated potion bottle/flask/decanter (`Luck I != Luck II != Luck III`, each visibly escalating in silhouette and ornate craft).
- **Tiered Upgrade Escalation (`T1 -> T2 -> T3`):** Every upgrade MUST have its own unique icon AND visual evolution tiers (`T1 -> T2 -> T3`) as the player levels it up.
- **Single Style-Lock Reference + Matched Day & Night Sets:** Generate ALL UI icons from **ONE single style-lock reference** over ChatGPT CDP `9222` (`Instant`, `power=0`, `--keep-cloud` to preserve cloud data; never `--keep-tab`) on pure `#000000` black sheets, slice cleanly preserving dark ink outlines (`border_max_alpha = 0`), and derive matched Day-mode twins (`derive_day_icon()`) for `#F4F7FB` light mode. Preserve the owner-selected names and artwork; keep labels crisp and uncut on mobile.

## Zoom-In & Scroll Readability, Progressive Disclosure, Zero-Empty-Space Showcase & Anti-Overlap

- **Progressive Disclosure & Anti-Cramming (Default Standard):** Stop trying to cram every widget and stat onto one screen (especially mobile `844x390`). Give each screen **1 primary job** with generous breathing room:
  - **At rest:** Show only the **1–2 primary actions & essential status** (`ROLL`, `AUTO`, `Rates`, or currency + primary stage CTA).
  - **1-Tap Disclosure:** Tuck secondary filters/presets (`Filters & Presets ▾`), rate sheets, secondary option rows (`Options ▾` for `MULTI`/`QUICK`/`SKIP`/potions), material ledgers (`Materials ▾`), weather breakdowns (tap compact weather pill for boosted-card popover), and detail panes behind clean 1-tap popovers, drawers, or collapsible headers.
  - **Compact Viewport Discipline (`844x390`):** Keep zero HUD rail collisions (group compact mobile currency pills into the top HUD bar clear of left-rail triggers) and zero duplicated widgets (hide on-banner rate boxes or mini squad previews that live one tap away).
- **Zoom-In & Scroll Readability Floor:** Maintain `min_body_px >= 14`, bold card titles (`18–22px`), and large **`52–58px` list icons** inside smooth `ScrollingFrame`s (`AutomaticCanvasSize = Y`, comfortable `120–158px` desktop card height). NEVER cram 10+ tiny rows unscrollably onto one screen.
- **Zero-Empty-Space Showcase Rule:** Never leave half-empty selector boxes or dead negative space on primary screens (such as Trait, Upgrade, or Inspector views). Pair active details with a tall dramatic portrait/3D showcase and an on-demand picker modal (`"Click to change unit"`).
- **Text-Overlap / Occlusion Zero-Tolerance:** Zero unrelated visible non-empty text intersections (`>= 6px x >= 6px`) and zero text occluded (`>= 25%` area) by higher-Z opaque panels or images.

## Visual-First, Glanceable UI & Mandatory Stage Preview Popup

- **Visual-First, Glanceable UI (<2s Comprehension).** owner(2026-12-10): "each screen should be built to be fully observable/understandable from a glance" - build every screen and modal to be fully observable and understandable in **under 2 seconds** at a glance. Lead with world/arena artwork banners, live unit/enemy sprites, rarity-framed drop tiles, star mastery pips, and crisp icon + number chips; never a paragraph/text wall or a plain dark rectangle. NEVER ship plain text-only boxes for modes, stages, bosses, rewards, upgrades, or shops when real game art or custom icons can show it visually.
- **Mandatory Stage / Boss Preview Popup.** owner(2026-12-10): "there could be a stage view popup that shows what enemies will be in the stage/gives more info and presents everything nicely with the drops also clearly shown" - selecting any Story stage, Boss Rush encounter, or Raid opens a clean **Stage Preview Popup** showing at a glance: (a) arena/world backdrop banner, (b) live portraits/sprites of the exact enemies & boss in that stage, (c) Recommended Power vs Player Power comparison badge, (d) visual Drop/Reward icon tiles with quantities (First-Clear Gems, Gold, Gear, XP/Ore), (e) 3-star mastery pips, and (f) a clear BATTLE / PLAY CTA.
- **Boss Rush / Gauntlet boss ladder.** owner(2026-12-10): "shows what enemies will be in the stage/gives more info and presents everything nicely" - Boss Rush and Gauntlet screens MUST display a visual boss ladder/grid using the actual boss sprites and reward icon chips - never a bulleted text list.

## Every element needs identity and depth

- **Identity** is color, shape, type and texture. Same family on every element.
- **Depth** comes from clean surface layering (`#07080C` -> `#0B0C11` -> `#12151D` -> `#181C26`), `1.5px` `#2D3240` slate borders, subtle shadows, and spring hover/press motion (or an explicit button lip when building a chunky reference style).

## Chunky button, built natively (for explicit chunky-style references)

Build it from instances so it scales cleanly. Bake a PNG only for what instances cannot draw (detailed icons, illustrated art).

1. Face: `TextButton`, `UICorner` (scale radius about 0.25), `UIGradient` (brightest color at the top, saturated, rotation 90).
2. Lip: a darker copy of the face, same size, shifted down about 8% of its height, ZIndex below the face. This is the depth trick for chunky styles (`lipPx = 0` stays default for Dark ACX Obsidian). Apply depth to text too (a darker duplicate label under the main one, or a thicker `UIStroke`).
3. Outline: `UIStroke` on the face, dark, `ApplyStrokeMode = Border`, thickness proportional to the button.
4. Shine: a white `Frame` strip near the top with a transparency gradient (0.7 to 1), clipped by the face (`ClipsDescendants = true`). Add small star or sparkle images the same way.
5. Edge highlight: a thin lighter inner stroke on the top edge.
6. Text: `FredokaOne` or the project font, white, with stroke, `TextScaled` plus `UITextSizeConstraint`.

The generated `game_gui` skill already does corner, gradient, scaling, text fitting and hover/press. Extend it, do not rebuild it.

## Shop and menu layout

- Open from a clear floating `hudTile` button or top/side rail trigger matching the game's chosen layout twist.
- Panel background: matte `#0B0C11` obsidian (Dark ACX default) or clean `#F4F7FB` light mode with matched Day icons when switched in Settings (#67).
- The featured item is larger and comes first. The rest live in roomy scrollable cards (`52–58px` unique icons, `>= 14px` body copy, zero empty dead boxes).
- Each item card has: bold title, clear one-line description (`>= 14px`), a large bespoke icon or showcase image (never a recycled HUD icon), and a high-contrast action/price button with embedded dark currency pill so it is obvious what is spent.

## Scaling basics

- Size and position in scale, never offset. Offset is only for tiny fixed gaps (such as `4–5px` icon-to-text spacing) and exact topbar safe insets (`X >= 166px` when `IgnoreGuiInset = true`).
- `AnchorPoint` 0.5, 0.5 with `Position` 0.5, 0.5 to center. Anchor to a corner when pinning to an edge.
- `UIAspectRatioConstraint` on anything that must keep its shape. `UIListLayout`/`UIGridLayout` for rows and grids.
- Icons sit above their label (ZIndex), stay larger than adjacent text (`>= 1.5x` label `TextSize`, `28–36px`) with a tight `4–5px` gap, and use `ScaleType.Fit`.
- Check 1920x1080 and 844x390 (see `polished-hud`), maximizing mobile battle stage and banner height via the reclaimed Roblox topbar lane.

## Motion recipes

Animate relative to the element's own size so it holds on any screen.

- Hover: `UIScale` to 1.08 to 1.15. Press: dip to about 0.94. Release: elastic back to hover scale.
- A second image for the hover state, set by script, or the button's built-in hover image.
- Panels open with a fade plus short slide (about 5% of screen height, ease out) in, the reverse out. A zoom from 0.9 to 1 is the alternative. One style per game.
- **Ban Sloppy Radial Speed Lines -> Standardize Custom Sakuga Impact Frame Animations:** NEVER overlay sloppy generic spinning `fx_speedlines` / radial speed-line wheels during summons, reveals, or combat cut-ins. Replace `CinematicSpeedlines` / generic speed-line layers with crisp **multi-frame Anime Sakuga Impact Frame sequences** (4–6 bespoke `16:9` frames generated via ChatGPT CDP `9222` — stark high-contrast black-and-white ink fracture, inverted whiteout shockwave, jagged calligraphy burst — stepped at `~45ms/frame` and synced with `HitStop` + `StageShake`).
- Let a button name the panel it opens through an attribute so one script drives every panel.
- Clean up connections and tweens when a panel closes.

## Where text lives

- Static and decorative (logo word, title with depth effects): bake into the image.
- Dynamic, large, interactive, or many variants (balances, timers, names, prices): real `TextLabel`.
- Simple styled text (a Roblox font with a stroke): real `TextLabel`.
