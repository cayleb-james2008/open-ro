---
type: workflow
status: active
updated: 2026-12-17
---

# UI taste and layout presets
Skills: `polished-hud`, `ui-critic-rubric`, `roblox-ui-kit-forge`, `studio-pipeline`.
Tools: `scripts/ui_readability_check.py`, `playbook/templates/ui-systems/verify_templates.luau`.
Reference pack & templates: [Anime Reborn 29-screen bar](../references/ui-bar-anime-reborn/INDEX.md) · [5-layout starter system](../templates/ui-systems/README.md).
Community defaults for packs, the stud UI skill and icons: `16-community-methods.md` (2026-12-12). Pick the preset and the canvas before building the HUD, write the numbers into `state/<game>.md`, then grade the result per the last section and `03-qa-and-playtest.md`. Numbers below come from the 2026-12-11 mobile UI research (Apple HIG, Android accessibility, WCAG 2.2, Epic mobile guidance, Roblox docs) and the Anime Card Legends audit at 844x390.

For **every UI rebuild or polish pass**, start with [52 mock-up-first UI rebuild](52-mock-up-first-ui-rebuild.md): mock-ups at 1920x1080 + 844x390 from real assets first, build to the mock-up geometry, capture every screen at both sizes, fresh image-capable reviewer verdict.

## Core Anime Reborn UI Principles & Per-Game Identity (Open-Ro Default)

owner(2026-12-17): *"I don't want those styles to stay the same for every single thing we do. I'd like to essentially have different top-left graphics generated for different games, and maybe buttons are made differently. Things should feel different for different UIs, but still have the same principles that Anime Reborn had with all of its UI. Dissect those principles and add those as Open-Ro defaults. Words — the words are the most important part."*

Every Open-Ro game inherits **Anime Reborn's UI principles** (`../references/ui-bar-anime-reborn/INDEX.md`) as non-negotiable engineering defaults while crafting its **own unmistakable visual skin** — never cloning the exact same plaques, buttons, textures, or layout theme from game to game:

1. **Words Are First-Class — Crisp Hierarchy & Outlined Legibility:**
   - **Header plaques (`1–2` nouns):** `Shop`, `Evolve`, `Quests`, `Trait Reroll` — never truncated, never touching corner emblems, mathematically centered inside `titleSafeRect`.
   - **Tabs & rail tiles (`1` clear word + icon):** `Story`, `Daily`, `Weekly`, `Binder`, `Upgrades` — scannable in under `0.5s`.
   - **Three-beat item/action cards:** Short item/quest name (`1–3` words) -> crisp state chip or `1`-line concrete subline (`"10/10 left"`, `"2x Luck"`, `"Fuses into rarer evolutions."`) -> verb/cost CTA (`Confirm`, `Redeem`, `Claim All`, `Buy · 600`, `Summon x50` with comma-formatted numerals `25,000`).
   - **High-contrast stroked typography:** Pair clean display headings and numerals with `1.4–2.6px` dark `UIStroke` over lit gradients and 3D lobbies; ban microscopic all-caps jargon (`COM 47%`) and walls of prose. Use brief diegetic flavor quotes where NPCs appear (`"NAH, I'D WIN."`).
2. **Bespoke Top-Left Header Plaque & Close Ornament Per Game (Inline Baked Text + Icon, Never Reused — `owner, 2026-12-18`):**
   - owner(2026-12-18): *"You should be generating them with the text inline as well as the icon that they're going to be working with ... aligned with the bubbly style of the rest of our UI"*.
   - For fixed modal names (`Shop`, `My Binder`, `Upgrades`, `Evolve`, `Rebirth`, `Rewards`, `Codes`, `Settings`, `Welcome Back!`), image-generate cohesive per-window transparent PNG header plaques WITH **both the matching icon AND bold black-outlined title text baked inline** (`ScaleType = Fit`, `AspectRatio` locked, **Roblox overlay `title.Visible = false`** so zero double text!). Reserve blank plaques + `titleSafeRect` strictly for dynamic/runtime titles (`Odds`, `Training`, seasonal events). `t1..t5_header_plaque.png` in `ui-systems` are starter exemplars only, never cross-game stamps.
3. **Different Button Constructions Per Game (6-Layer Stud-Bevel Spine, Distinct Silhouette — `owner, 2026-12-18`):**
   - Archive reference: `../references/button-stud-bevel-bar.jpg` (`$40M` chunky pill). Every Open-Ro clickable action button uses the **6-layer stud-bevel anatomy** — (1) thick pure-black/dark outer `UIStroke` + darkened bottom `Lip` depth, (2) saturated vertical `UIGradient` face, (3) subtle tiled `64x64` transparent-white embossed square-stud `ImageLabel` (`StudPattern`, HarmonyGames `rbxassetid://93340976804262`, `ScaleType.Tile`, `ImageTransparency = 0.82–0.86`, matching `UICorner` so studs clip cleanly inside rounded corners), (4) lighter tinted `InnerBevel` rim stroke (brighter on top, fading down), (5) soft upper `Gloss` sheen fading vertically, (6) bold rounded white text with thick pure-black/dark contextual `UIStroke` — plus `1.04x hover / 0.95x press` scale only. Keep **per-game silhouette/shape diversity** (`tactical_chamfer`, `imperial_double_rim`, `cyber_slice`, `cel_comic_pill`, `arcane_rivet_plate`, or custom 9-slice plates), **1 dominant gold/emerald primary CTA per screen**, `>= 10px` neighbor spacing, and `>= 44 pt` drawn phone tap targets.
   - **Value-Translated Non-Annoying Monetization & Training UX (`owner, 2026-12-18`, ref `../references/snipe-for-animals-ui-monetization/INDEX.md`):**
     - **Translate raw boosts into milestones:** Paid boost/training cards (golden stud-textured starburst cards, `Good Value` / `Great Value` / `Most Value` pills, escalating icon silhouettes, green stud-bevel `[R$]` button) show the **unlocked Zone/tier milestone directly beside the stat gain** — never bare `+10K`/`x2` numbers alone.
     - **Contextual boost pill (non-blocking):** Tucked cleanly away from the center reticle/action area (`<NEXT ZONE> 2X FASTER` + `x2 STAT` + compact `[R$]` chip). Hides when owned or all zones unlocked; never intercepts clicks/shots.
     - **Coin-upgrade unlock toast:** Slide-in `NEW <TIER> UNLOCKED!` card (purple diagonal header + red `X`, icon tile, green price, green stud-bevel 1-tap `BUY`, bottom orange auto-dismiss bar). Fires **once per newly affordable tier**; zero nagging after dismiss.
     - **F2P-first `WELCOME BACK!` offline rewards:** Sky-blue stud-textured card celebrating return (`Away for Xh Ym`, green `+$X`), prominent 1-tap free **`Claim`** button, optional rainbow **`CLAIM x3!`** (`BEST VALUE!`, hidden cleanly when `id == 0`).
     - **Training & scope/hover typography:** Borderless top-center `[Icon] STAT: VALUE` headers (`STAT:` white, value colored), rising borderless `[Icon] +<exact_delta>` popups per shot/stride matching exact server-computed gain, chunky red stud-bevel `LEAVE` button, and thick-black-outlined `FredokaOne` vertical-gradient scope/hover/spawn text.
     - **Fairness hard line:** F2P progression is **never** paywalled, throttled, or interrupted by forced monetization popups.
   - **Glossy Textured Progress Bars (`owner, 2026-12-18`, ref `../references/progress-bar-capsule-breakout/INDEX.md`):**
     - Replace flat single-color bars with `Kit.progressBar` (or `Kit.progress`) using two seamless `64x64` transparent-white HarmonyGames (`Group 346985076`) tiles: **`bar_track_stripes.png`** (`rbxassetid://84455680842273`, `ScaleType.Tile`, `ImageTransparency = 0.88–0.91`) across dark recessed wells and **`bar_fill_diamond.png`** (`rbxassetid://77999204458491`, `ScaleType.Tile`, `ImageTransparency = 0.76–0.81` + matching `UICorner`) across glossy fills with a leading white specular flare that ramps into a full bright sheen at `>= 98%` fill. Pick from **4 templatized layout variants**: `capsule_breakout` (`T4`), `beveled_ribbon` (`T1`/`T2`), `segmented_milestone` (`T5`), and `compact_rail` (`T3`).
     - **Image-generated breakout gems with baked lettering (NEVER bare `UICorner` / rotated-frame badges or duplicate overlaid `TextLabel`s — `owner, 2026-12-18`):** *"image generating the XP gem, LV gem, or whate4ver peice goes at there is the real difference between mid tier and high quality"* + *"better, try Have the XP text also be generated with the peice"*. Always mount bespoke chroma-cut transparent `ImageLabel` (`ScaleType.Fit`) with baked lettering (zero duplicate `BadgeLabel` on baked gems): `bar_gem_xp` (`XP`, `rbxassetid://117648173481922`), `bar_gem_lv` (`LV`, `rbxassetid://132883311582347`), `bar_gem_boss` (`BP`, `rbxassetid://120268514469504`), and unbaked crosshair `bar_gem_range` (`rbxassetid://82172833858168`). Enforced in `verify_templates.luau`.
4. **Master-Detail Zones & Full-Band Fill (Zero Empty Voids, Zero Cramped Boxes):**
   - Split dense pages into clear functional regions (`Filters + Grid + Inspector`, `NPC Showcase + Stock + Deal Rail`, `Hero Showcase + Horizontal Track`) tailored cleanly per game (`L1..L5` skeletons prevent samey layouts). Expand rows, reward tracks, and Daily Milestone cards smoothly to claim `>= 85%` of their band (`>= 8px` inner inset) — never leave compressed boxes dangling over dead bottom voids.
5. **Dark Layered Anchor Surfaces + Disciplined Color Restraint:**
   - Ground ~80% of modal area in deep obsidian/slate/theme dark surfaces with a subtle game-authentic texture (`bokeh`, `forged_filigree`, `cyber_grid`, `comic_halftone`, `stone_vignette`) and `1–1.5px` hairline borders. Spend bright saturated color and glowing sunbursts strictly on rarity frames, reward badges, progress fills, and the primary CTA.
6. **Illustrated Reward Sockets & Live 3D/Avatar Anchors:**
   - Render every material, potion, pass, gem bundle, and creature with borderless image-generated art (over true alpha radial glows) or clean `ViewportFrame` 3D renders — zero SVG icons or plain rectangles. Anchor shops and trainers with live stylized **Roblox Avatar NPCs** (`Switch` toggle + speech bubble) instead of blocky dummies.
7. **Contextual Companion Deal Rails & Live Progress Hooks:**
   - Keep monetized/luck boosts strictly contextual beside the active flow (`Trait Shards` beside Trait Reroll, `Super Lucky` beside Summon, `Gold Bundles` beside Merchant Stock) with clear reward math (`25% MORE!`, `Best Value!`), `x/N` pity meters, and live `Restock in` countdowns — separated cleanly from free Gift tracks.
8. **Flush Edge-to-Edge Connected Polygonal Skill Trees & Unique Custom Icon Per Node (`owner, 2026-12-17`):**
   - owner(2026-12-17): *"change the skill trees and how they're formatted, and change the template to making each one a hexagon that's connected to the other one. Making it like a hexagon-esque skill tree"* + *"They don't have to be hexagons, they could be like pentagons or whatever, you know, five, six-sided thing... however many sides are needed for that skill tree"* + *"having a custom icon generated for each skill tree button is important and an added piece of quality across the board."* + *"I was thinking they are connected like buttons, so don't have them with any spacing in between. Have all of the geometrical shapes connect to each other, however many sides or whatever. Just have them all connect to each other."*
   - Build skill trees as **edge-to-edge flush-connected polygonal buttons with zero spacing gaps** (`5`-sided pentagons, `6`-sided hexagons, `8`-sided octagons, or N-sided tight-cropped transparent polygon sockets `assets/ui/t1..t5_{hex,pentagon,octagon}_node.png` interlocked directly on adjacent axial lattice coordinates with lit energy seam glow behind kissing joints, `Kit.hexSkillTree` + `pages/SkillTreePage.luau`).
   - **Zero repeated icons & zero floating gaps inside a skill tree:** Every node displays its own unique bespoke image-generated transparent skill icon (`assets/icons/skill_*.png`), and every connected edge is enforced mechanically to abut flush (`axialDist == 1`, `boxGap <= 4px`) by `verify_templates.luau`.
9. **Subtle Value-Pop & Tactile Micro-Motion Defaults (`owner, 2026-12-18`):**
   - owner(2026-12-18): *"theres a nice subtle pop everytime a value is added to smthn, for example when training your range, on every +__ range instead of your range stat just changing, it would pop to the new value, nice little animations like that across the game are important, not even just for this, theres def more places you could add subtle animations"*
   - Every stat, currency, range, speed, and XP readout pops subtly on increment (`1.14x–1.18x`, `~0.18–0.22s`, crisp elastic settle `1.0 -> 1.16 -> 0.985 -> 1.0` — never sluggish or bouncy-slop), paired with icon micro-nudge (`1.12x`) inside a layout-safe wrapper (`AutomaticSize` invisible sizer / fixed container so neighboring `UIListLayout` HUD elements never jitter).
   - Pair smooth progress-bar fill tweens (`~0.22s` ease-out) with subtle `1.06x–1.08x` gem/value pulses on increments or level-ups, crisp tab-switch punches (`1.07x`), badge-count pops, and gentle staggered card/row entrances (`<= 22ms` stagger).
   - Reuse `TemplateKit.luau` helpers (`Kit.valuePop`, `Kit.tweenBar`, `Kit.animateNumber`) — always cancel prior runs per `(target, channel)`, preserve `UIScale` `Base` attributes, and honor reduced-motion flags.
   - **5 Universal Micro-Juice Defaults (`owner, 2026-12-18`):** Reuse the matching `TemplateKit.luau` helpers across every new Open-Ro game (all verified in `verify_templates.luau`):
     1. **Layered Modal Entrance (`Kit.layeredModalEntrance`):** panel opens (`0.96 -> 1.0`), then corner title plaques & close `X` badges pop `~40ms` later (`0.90 -> 1.06 -> 1.0`).
     2. **Ghost-Drain Damage Bar (`Kit.ghostDrainBar`):** main fill snaps down immediately on hit while a trailing pale-red/gold ghost fill eases out over `0.35s` with subtle `2px` bar micro-shake.
     3. **Leading-Edge Progress Flare (`Kit.progressEdgeFlare`):** bright right-tip flare anchored inside bar fill that pulses when progress climbs.
     4. **Arrival Pop Arc (`Kit.arrivalPop`):** pooled/capped (`<= 12`) flying icon/spark arcing from source into its stat icon, firing `Kit.valuePop` on exact arrival.
     5. **Card Hover Tilt & Rarity Foil Glint (`Kit.cardHoverFoil`):** subtle `1.04x` lift + `2°` tilt + rarity-scaled diagonal sheen sweep (`Rare` silver, `Epic` violet, `Mythic`/`Legendary` gold, `Secret`/`Celestial` prismatic).

## Hard rules (numbers first)
1. **Top bar: read it at runtime, never hard-code 36 or 58.** The reserved strip grew from 36 px to about 58 px and varies by device. Interactive UI gets a ScreenGui with `ScreenInsets = CoreUISafeInsets`; background art gets its own `ScreenInsets = None` ScreenGui; buttons that sit beside the top bar go in a `TopbarSafeInsets` ScreenGui and flex with it. `GuiService.TopbarInset` / `GetGuiInset()` is the live value. A hard-coded 36/58 is a bug even when it looks fine in Studio.
2. **Tap targets: at least 44 pt drawn, every persistent button.** 44x44 pt is the iOS floor; Android guidance is 48 dp with 8 dp gaps, so design to 44 drawn minimum and keep 8 dp-equivalent gaps. On the phone canvas below that is 68 canvas px tall. The primary CTA runs 64-80 drawn tall. Small icon buttons are not exempt: an icon button under 44 drawn is a missed tap waiting to happen.
3. **Text floors: 11 pt drawn is the floor, 14 pt drawn is the target for primary labels.** Nothing meant to be read draws under 11 pt on a phone. Primary action labels, currency and headers target 14 pt drawn. Roblox's own floor for auto-scaled text is `MinTextSize` 9 or more — pair any `TextScaled` with a `UITextSizeConstraint` at 9+.
4. **Canvas math: drawn = canvas TextSize x UIScale. Size FROM the floor, never from desktop intuition.** The phone canvas is the binding constraint: 1200x600 at UIScale 0.65 on 844x390, so the minimum canvas TextSize for the 11 pt floor is ceil(11 / 0.65) = 17 (draws 11.1), and the 14 pt primary target is canvas 22 (draws 14.3). Desktop runs a 1280x720 canvas at UIScale 1.5 on 1920x1080, where the same canvas numbers draw 1.5x — desktop looking fine proves nothing about the phone. Reference token module: Anime Card Legends `src/ui/components/UiTokens.luau` (type scale in canvas units; copy the shape, retune the paint in the game's palette).
5. **Contrast: 4.5:1 for normal text, 3:1 for large text** (large = 18 pt or more, or 14 pt bold). Text over the 3D world gets a 1-2 px dark `UIStroke`. Never carry state by color alone; pair color with an icon or a label.
6. **One primary action per surface.** Exactly one button is gold/larger: primary type size at deck height (canvas 22 text, 68 tall on the phone canvas). Every other action on that surface is the quiet style at caption size. Five equal buttons means the player has to read all five to find the one that matters.
7. **Currency: at most 3 pills**, icon + abbreviated number (1.2K / 3.4M / 5.6B) + a "+" that opens the shop, default TC/TL. The simulator and idle-garden presets stack theirs at BL instead — still 3 max. Never repeat the currency bar inside every panel header.
8. **Modals: the close X sits inside the modal's top-right corner, at least 44 pt drawn, never straddling the header edge** and never covered by the HUD bar. One popup size family (about 70% of safe-area height), dimmed backdrop (about 0.5 transparency), title top-left or top-center, one sentence and one CTA — no walls of text. Red dots only on something claimable right now, cleared when opened.
9. **The tutorial/help banner never renders under an open modal and never sits on the stage bar.** Hide it while a modal is open (or dock it clear of both); a banner poking out from under a modal reads as a bug, not a hint.
10. **Summon odds are one quiet line or list, never rainbow chips.** Put rates behind a rates control, computed from the live weighted config (see `01-economy-and-balance.md`), with pity as a quiet bar plus `x/N` text. Six saturated tier chips on every card is the slop tell this rule exists to kill; spend saturation on the top 2-3 tiers only.
11. **No stacking, no rainbow.** Border + glow + gradient on the same surface is banned; gradients only for depth, with stops within 15-20% brightness; glow only on the one thing that needs attention. One button construction everywhere (face + darker bevel or bottom shadow + stroke), at most 2 corner radii, one stroke weight (`BorderSizePixel = 0`; use `UIStroke`). Button paint does not change per screen: primary gold, secondary quiet, everywhere.
12. **No all-caps micro-label noise.** The display font is for numbers, titles and CTAs at 18 pt drawn or more; caps are allowed at primary-label size and up. Below that, use normal case with an icon + number chip — tiny caps labels (COM 47.0%, PITY 4/30M) read as noise at a glance. Emoji are not icons; use one icon family with the same stroke/fill rules.
13. **Zone budget.** 5-6 active controls visible at once, menus at most 1-2 levels deep. BL is the thumbstick zone and BR holds the phone jump button (70x70 near x 749-819, y 300-370 at 844x390): keep both clear unless the genre hides touch controls (idle, tycoon, obby where BR must stay empty for constant jumping). Custom buttons near the jump button sit relative to it (about 20 px clear), never at fixed coordinates. The center belongs to the world; rails anchor to edges. Usable phone box at 844x390 is roughly 750x311 after insets — an estimate; measure `AbsoluteSize` in the Device Emulator.
14. **8-Piece Bespoke Pixel/Voxel UI Kit (`roblox-ui-kit-forge`, 2026-12-13):** Replace generic bare `UICorner`/`UIStroke` frames everywhere with one matched kit built by `scripts/ui_kit_forge.py` (`--style voxel|pixel`). Never force a single large modal plate onto small buttons/pills/bars (it crushes corners): use the 6 aspect-matched `ScaleType.Slice` classes (`modal_frame`, `header_banner`, `card_frame`, `action_btn`, `hud_pill`, `bar_track`/`bar_fill`, pre-scaled `<= 1024px` before `SliceCenter`) and `ScaleType.Fit` for square `1:1` classes (`rail_tile`, `close_btn`, `dice_chip`). Set `BackgroundTransparency = 1` on outer wrappers and tint neutral white/silver bevel plates via `ImageColor3`.
15. **Layout trap: UIListLayout + AutomaticSize X sums full-width bevel children and runs off screen; lay out an inner row.** Check real Studio play for elements wider than the viewport (mockups miss it).
16. **Shop/Pass Icons & Currency Formatting Bar (owner, 2026-12-15):**
   - **Zero double-ring or baked circular frames on shop/pass icons:** Never trap icons inside nested circular borders (`INK` + outer stroke ring) or bake rings/octagons into the icon PNG itself. Stand-alone borderless icons must float large (`92–104px` on showcase cards) cleanly over the card.
   - **NEVER fake a radial glow with `Frame` + `UICorner(999)` + linear `UIGradient`:** Roblox's `UIGradient` is strictly 1D linear, so rounding a `Frame` leaves a muddy flat translucent disc (`v13/v14` failure). Always use a true radial alpha-feathered sunburst/glow `ImageLabel` PNG (`max_alpha=255` -> `0` at margin, tintable via `ImageColor3`, gently rotating) behind large borderless icons on vivid tier-colored vertical-gradient shop cards matched side-by-side against `~/Work/vault/references/roblox-icon-style/STYLE.jpg`.
   - **Currency icon + comma-formatted numbers (`15,000`):** Pair clean formatted numerals directly with the Gem / Coin / Robux icon on stylized pixel-beveled/gradient CTA buttons instead of raw `"15000 GEMS"` / `"BUY 180 R$"` text blocks, and avoid empty half-panel gaps.
   - **Interactive `GEMS` / `ROBUX` mode toggle:** Use a clean segmented currency toggle pill instead of awkward `"ROBUX PACKS LOCKED ->"` banner hints beside a standalone unlock button.
   - **Corner logos & Ult-ready shimmer:** Never clip/cramp a game title logo onto a modal border corner or cram an awkward subtitle underneath it. Give ready-action / Ult-ready hero cards (`TAP ULT!`) a sweeping shimmering `UIGradient` + glow pulse.

## Canvas and type scale (copy-ready)
Size every token from the drawn floor at the target scale: `min canvas = ceil(drawn floor / UIScale)`. Reference scale from the token module (canvas units):

| Token | Canvas | Drawn on phone (x0.65) | Drawn on desktop (x1.5) | Use |
|---|---|---|---|---|
| `caption` | 17 | 11.1 | 25.5 | the floor: any label meant to be read, quiet buttons |
| `body` | 19 | 12.4 | 28.5 | currencies, stage header, body copy |
| `primary` | 22 | 14.3 | 33 | the one primary action per surface |
| `title` | 24 | 15.6 | 36 | panel titles |
| `display` | 34 | 22.1 | 51 | big numbers, reveal name plates |

Buttons on the phone canvas: deck/icon height 68 (44.2 drawn, the tap floor), nav rail 76x68 (49.4x44.2 drawn). Spacing scale 4/8/12/16/24 canvas; radii: small 6, medium 10, pill full. Keep the scale, retune the numbers if your canvas/scale pair differs — and record your pair in `state/<game>.md` before building.

## Layout presets
Zones: **TL** top-left under the Roblox menu, **TC** top-center under the top bar, **TR** top-right under the experience controls, **L** left rail, **C** center, **R** right rail, **BL** bottom-left (thumbstick), **BC** bottom-center, **BR** bottom-right (jump). Pick one preset per game (per surface where noted), write it into `state/<game>.md`, and build to it. Every preset obeys the hard rules: max 3 currency pills, one primary action, BL/BR kept clear unless noted.

### Preset A — Anime collector / auto-battler
- **Lobby zones:** TL nothing critical (menu/chat live here) · TC currency x3 · TR nothing persistent · L nav rail of 4-6 square icon buttons with short labels underneath (Units, Summon, Quests, Shop, Daily) · C world portals (Summon, Story, Challenges, Evolve) — a portal and a button opening the same screen is fine, keep both · R idle/AFK reward collection with its timer · BL keep clear · BC Play · BR keep clear of the jump button (Play sits about 20 px clear, or hide jump in the lobby).
- **In-match zones:** TC wave counter + base HP · TR-inset or R auto / 2x speed toggles · C the battle · selected-unit panel as a side sheet on the side opposite the selected unit (upgrade, level, sell, targeting — never a centered modal over the board) · BC hotbar of 5-6 slots, each with its cost chip.
- **Summon zones:** C banner art fills the center · rates control + pity counter/bar quiet at TC · BR/BC corner rotation timer · BC two CTAs with costs showing: 1x quiet, 10x primary.
- **Button set:** rail icon buttons (Units/Summon/Quests/Shop/Daily), Play, hotbar slots, auto + speed toggles, 1x / 10x summon.
- **Primary action:** Play in the lobby; 10x summon on the summon screen. One per surface.
- **Type notes:** currency `body` bold with stroke; wave/HP `body`; pity bar + caption `x/N`; primary labels `primary`.

### Preset B — Simulator
- **Zones:** TL currency stack (max 3) · TC egg/world timer chips · TR boost + timer chips (small, quiet) · L rail of large square icon buttons (Pets, Shop, Teleport, Rebirth) · C the egg/world interaction · R alerts only when mutable-off in settings (pop-ups are a user setting, never forced) · BL currency variant lives here instead of TL (above the thumbstick zone) — pick one home, not both · BC hatch + auto toggles while at an egg · BR keep clear (jump) unless the genre hides it.
- **Button set:** L rail icons, hatch, auto-hatch toggle, keep-buttons-open/alert settings toggles.
- **Primary action:** Hatch (BC, gold) while at an egg; in the hub, the rail's current-goal button (for example Teleport to the next area).
- **Type notes:** one visual theme and same-size rail buttons across the game; rectangular buttons when they carry text, square for icons; `body` for currency numbers, `primary` only on Hatch.

### Preset C — Idle garden
- **Zones:** TL currency (max 3, BL variant below) · TC teleport row: SEEDS / GARDEN / SELL (large buttons) · TR restock countdown chip · L nothing persistent · C the garden · R daily-deals tab entry · BL currency variant (pick TL or BL, not both) · BC numbered hotbar of held items · BR keep clear (jump) unless hidden.
- **Shop modal:** header carries the restock countdown ("new seeds in 1m 52s") as the primary hook — a visible timer in the header, not a floating HUD element — plus an Odds control (quiet line, rule 10), Shop / Daily Deals tabs, close X per rule 8.
- **Button set:** teleport row (Seeds/Garden/Sell), hotbar slots, shop tabs, buy buttons.
- **Primary action:** Sell (gold, in the teleport row next to the hotbar); Buy inside the shop modal.
- **Type notes:** countdown `body` bold in the shop header; hotbar numbers `caption` minimum, `body` preferred; item prices red when unaffordable, never color-only (add the lock/price state in words or icon).

### Preset D — RNG roll
- **Zones:** TL nothing critical · TC last-roll rarity line (quiet) · TR menu bar (Storage, Collection, Shop, Settings) · L nothing persistent · C the roll stage / aura · R skip-rarity setting lives in Settings · BL pity/count (quiet, caption) · BC the Roll button with Auto Roll + Quick Roll toggles beside it · BR keep clear (jump) unless hidden.
- **Button set:** Roll, Auto Roll toggle, Quick Roll toggle, menu bar icons, post-roll Equip / Delete.
- **Primary action:** Roll (BC, the one dominant gold CTA; height at the top of the 64-80 drawn range).
- **Type notes:** rarity earns its size — `display` only for the rolled result name plate; everything else `body`/`caption`. The cutscene-skip threshold is a player setting; low tiers never block the next roll.

### Preset E — Obby
- **Zones:** TL nothing critical · TC stage/height counter + timer (the only persistent HUD text) · TR nothing persistent · L small rail (Shop, Settings, Skip Stage) · C the tower/world · R nothing · BL thumbstick (keep) · BC nothing persistent · BR nothing — players jump constantly; BR stays empty, always.
- **Button set:** shop, settings, skip-stage. Nothing else persistent.
- **Primary action:** Skip Stage (gold, end of the L rail) — the only gold element; it appears contextually (for example at a checkpoint) rather than sitting hot all run.
- **Type notes:** counter/timer `body` bold with stroke at TC; at most 5-6 controls on screen total; when in doubt, remove UI — the course is the screen.

### Preset F — Tycoon
- **Zones:** TL nothing critical · TC cash display (max 3 with any second currency) + rebirth progress bar directly under it · TR nothing persistent · L small rail (Shop, Rebirth, Settings) · C the base; purchases happen through in-world buttons/pads, not HUD buttons · R nothing persistent · BL keep clear · BC nothing persistent · BR keep clear — a tycoon does not need a jump button, so hide touch controls and reclaim the corners for the base view.
- **Button set:** L rail icons, in-world purchase pads, rebirth CTA (TC, under the cash bar).
- **Primary action:** Rebirth — quiet while unaffordable, gold the moment it is affordable. Shop stays quiet; the in-world pad under the player's feet is the moment-to-moment action.
- **Type notes:** cash `body` bold (abbreviated); rebirth progress as bar + caption percent; one panel theme across shop/rebirth/settings — mixed shapes and outlines in one HUD read as several UIs combined.

## Grading: before/after evidence
1. **Before counts.** Run the literal check on the game's UI tree and record the numbers in `state/<game>.md`: `python3 scripts/ui_readability_check.py --root <game-or-src-ui-tree> --phone-scale 0.65 --floor 11` (add `--json` for machine-readable output). It reports a TextSize literal histogram, per-file counts of literals drawing below the 11 pt floor at your phone scale, and warnings for hard-coded topbar 36/58 near GuiService/topbar code. Exit nonzero = at least one literal below floor. It checks literals only — token/variable TextSize is counted as non-literal, not judged, so a green run still needs the captures below.
2. **Real captures at both viewports.** Studio screenshots at 844x390 and 1920x1080, each passing `scripts/verify_captures.py check <png> --viewport mobile|desktop` (see `03-qa-and-playtest.md` items 1, 5, 17 and 19). Before/after pairs per key screen (HUD, battle, summon idle + results, modals, tutorial).
3. **Counts from the captures.** Record per screen: sub-floor texts (from the checker, plus token values read by hand), sub-44 pt tap targets (counted on the capture/token sizes — the checker cannot attribute `UDim2` sizes to buttons), covered currency/close/tutorial violations. Zero sub-floor texts and zero sub-floor tap targets is the ship bar; every remaining one is named in `state/<game>.md` with its file.
4. **Fresh grader, 8/10 per screen.** A reviewer who did not build it grades each screen against this file and the `ui-critic-rubric` skill, seeing the captures and the counts — not the builder's notes. A screen ships at 8/10 or better; below 8 it iterates. The suite staying green never substitutes for the grade.
5. **Record the delta.** Before/after checker counts, capture paths, grader scores and the one-line verdict per screen go in `state/<game>.md`, so the next UI pass starts from evidence instead of a fresh argument.

## Start from the niche leader, then twist it

owner(2026-12-14): "ooh we should also be sourcing the base game ui layout ideas from the top trending game in its niche, then putting a twist/rethought on it from that baseline."

1. Capture the HUD and menus of the top trending game in this game's niche, on phone and desktop.
2. Use its layout as the baseline: where each thing sits, how big, what is one tap away.
3. Rethink it with one clear idea of our own. Never copy it one to one, and never its art.
4. Show the leader, ours before and ours after side by side.
