# Open-Ro Default UI Complexity Bar — Anime Reborn 29-Screen Reference Pack

**Owner directives (2026-12-17):**
- Reference ALL 29 screenshots in this folder as the **default layout complexity and visual polish bar** for Open-Ro games and all future UI screens.
- Build **5 genuinely distinct visual style templates (`T1..T5`)** × **5 non-mirrored structural layout iterations (`L1..L5`)** per page in `playbook/templates/ui-systems/` (`LayoutCatalog.luau` + `TemplateKit.luau` + `themes/T1..T5*.luau` + all 16 `pages/*.luau` including dedicated `SellPage.luau`) — never same-layout color swaps and never left/right mirror copies: `T1_TacticalSniperCrest` + `L1` maps to **Snipe For Packs** (custom tactical crosshair top-left plaque) and `T2_ImperialForgeCrest` + `L2` maps to **Untitled Anime Card Game** (custom imperial gold-wing plaque).
- Keep clean panels, borders, tabs, grids, and meters as native Roblox `GuiObject` chrome, while **image-generating detailed icons and unique per-template decorative UI flourishes** (5 distinct blank top-left header plaques `t1..t5_header_plaque.png` + 5 distinct close badges `t1..t5_close_badge.png` in `playbook/templates/ui-systems/assets/ui/`) — never one shared tinted ribbon and never SVG/procedurally drawn icons.

## Screen Catalog
| # | File | Screen / Pattern | Key Structural & Visual Traits |
|---|---|---|---|
| 01 | `01_evolve_empty.jpg` | Evolve (Empty) | Skewed purple gradient ribbon header, red diamond `< X` close chrome, 3-column stage (`Your Unit` slot / dark center comparison box / `Evolves Into` slot), bottom `Requirements` strip + `Confirm`/`Cancel`. |
| 02 | `02_units_picker_hover.jpg` | Units Picker (Hover Tooltip) | Left selected pane (`Pick a unit`), right Search + Filters + `8/100` capacity pill + 5-col rarity square grid + dark floating stat/trait/value hover tooltip. |
| 03 | `03_units_picker_selected.jpg` | Units Picker (Selected) | Left large character showcase + trait chips + stat pills (`DMG`/`SPA`/`RNG`) + Lv XP bar + green/red bottom CTA bar. |
| 04 | `04_evolve_populated.jpg` | Evolve (Populated) | `Before >> After` 3-col stat diff, Passives comparison, horizontal illustrated material requirement tiles with counts, red `Missing Items` guard, glossy `Confirm`/`Cancel`. |
| 05 | `05_shop_bundles_tooltip.jpg` | Shop (Bundles + Tooltip) | Dark obsidian modal, top currency header, featured bundle cards, right 2-col illustrated item rail, floating rarity-coded item tooltip. |
| 06 | `06_shop_character_bundles.jpg` | Shop (Character Bundles) | 3D/2D hero bust anchored inside glowing green/blue bundle panels, key & crystal reward strip, discounted Robux CTA buttons. |
| 07 | `07_shop_gamepasses_gems.jpg` | Shop (Gamepasses & Currency) | 4-col sunburst Game Pass cards with diagonal/corner badges + 3-col Gem bundles with `Most Bought!`/`Best Value!` tags. |
| 08 | `08_battle_pass.jpg` | Battle Pass | Left hero 3D showcase + XP bar + `Buy Premium`/`Gift`/`Claim All`; right Free vs Premium horizontal milestone track (`Lv.1..N`). |
| 09 | `09_quests_master_detail.jpg` | Quests (Master-Detail) | 6 icon category tabs (Story/Daily/Weekly/Milestones/Progress/All), left selectable quest list with category badges, right detailed requirements + reward tiles + claim CTA. |
| 10 | `10_items_inventory.jpg` | Items Inventory | Left selected item card + `Use`/`Craft` action; right 5-col illustrated square grid + Search/Filters/`New Folder`/`Multi Delete`. |
| 11 | `11_unit_index.jpg` | Unit Index | Left rarity sidebar with `have/total` progress meters; right 6-col glossy unit/silhouette grid; bottom `Index Level` XP bar + Next Reward + `Claim All`. |
| 12 | `12_trait_reroll_deals.jpg` | Trait Reroll (+ Deal Rail) | Left 3-card **contextual deal rail**, center Crystal->Unit orb stage + `Stored`/`Active` trait swap + `Reroll`, right searchable `Trait Index` with % odds. |
| 13 | `13_summon_banner_deals.jpg` | Summon Banner (+ Deal Rail) | Left **contextual luck deals**, center 3D featured trio + `Secret Target` + dual Pity bars, right contextual gem packs. |
| 14 | `14_rank_reroll_deals.jpg` | Rank Reroll (+ Deal Rail) | Left **contextual key deals**, center Unit + `Worthiness` meter + `Reroll`, right colored stat bars (`Damage`/`SPA`/`Range`) with grade badges & lock toggles. |
| 15 | `15_lobby_landmarks_hud.jpg` | 3D Lobby & Landmarks | Clean open central sightlines, chunky neon monolith boards, Top-3 3D avatar podiums, crisp diegetic icon markers, uncluttered bottom hotbar. |
| 16 | `16_world_story_selector.jpg` | World / Story Selector | Full-bleed dark scene backdrop, horizontal act nodes `1..6` with stars, illustrated `Drops (First Clear)`, `Normal/Nightmare` toggle, large 3D Boss right, bottom numbered World carousel `06..12`. |
| 17 | `17_endless_tower.jpg` | Endless Tower | Pagoda atmospheric art, left Season rewards + Block Boss preview + modifier chips, right oversized Floor plaque + `Begin` + `Normal/Hardcore`. |
| 18 | `18_challenges_selector.jpg` | Challenges Selector | Top 5 challenge stage cards + Stage Effects + horizontal Rewards strip, large 3D Boss right, bottom `01/02/03` timed schedule cards. |
| 19 | `19_codes_modal.jpg` | Codes Modal | Skewed cyan `Codes` header ribbon, 4 glowing illustrated `Possible Rewards` tiles, dark rounded `Enter code...` input, glossy green `Redeem`. |
| 20 | `20_player_profile.jpg` | Player Profile | Avatar headshot + full anime banner header, Lv bar, custom status input, `Top Units` + `Favourite Units` 3-slots, 2-col `Lifetime Stats`, right action buttons (`Titles`/`Gifts`/`Customise`/`Profile: Visible`). |
| 21 | `21_merchant_shop_tooltip.jpg` | Merchant Shop (Hover Tooltip) | Search + category filter pills (`All`/`Misc`/`Food`...), 3-col item cards (`10/10 left` + green buy pill), floating detail tooltip, right **Roblox Avatar NPC** with stock countdown, far-right 4-card contextual currency deal rail. |
| 22 | `22_merchant_shop_npc.jpg` | Merchant Shop (NPC Showcase) | Clean view of real **Roblox Avatar NPC** behind counter with speech bubble (`"NAH, I'D WIN."`), `Switch` NPC toggle, and animated `Restock in` bar. |
| 23 | `23_wiki_tier_list.jpg` | Wiki: Tier List | Left collapsible tree nav (`Home`/`Tier List`/`Units`/`Unit Stats`/`Beasts`/`Battle`/`Items`/`Progression`/`Shops`), top global search, `Top/New/Yours` tabs, numbered community tier cards with unit thumbnails & upvote/downvote counts. |
| 24 | `24_wiki_summoning_odds.jpg` | Wiki: Summoning Odds | 3-col split (tree nav / banner & pity selector / `Odds per Summon` color bars + Mythics grid + `About`). |
| 25 | `25_wiki_evolutions.jpg` | Wiki: Evolutions Guide | 3-col master-detail showing scrollable evolution index left, before `>` after unit cards + `Items Needed` illustrated tiles right. |
| 26 | `26_wiki_traits_odds.jpg` | Wiki: Traits & Odds | Stacked rarity-bordered trait cards with circular emblems, multiplier pills, mechanical description, and right-aligned `CHANCE %` badge. |
| 27 | `27_wiki_stat_potentials.jpg` | Wiki: Stat Potentials | 3-col master-detail with highlight stat summary cards (`SSS Damage`/`SPA`/`Range`) above full `SSS..C` multi-column odds matrix. |
| 28 | `28_wiki_elements_grid.jpg` | Wiki: Elements & Units | Left damage-type & element filter cards with unit counts; right element header + dense 12-col rarity-bordered unit grid. |
| 29 | `29_wiki_souls_detail.jpg` | Wiki: Souls / Relics Detail | Left rarity-grouped list with element pill tags; right header + `Find in Caverns` CTA + `fits` unit preview + stacked passive/active effect cards + drop rates footer. |

## Non-Negotiable UI Rules Derived From This Reference Set
1. **Master-detail splits over vertical text dumps.**
2. **Dark obsidian `#0D1019`–`#161A26` layered surfaces + subtle bokeh dot pattern + crisp hairline strokes**, reserving saturated color for rarity borders, skewed header ribbons, progress fills, and glossy beveled CTA buttons.
3. **Every item, material, relic, and unit renders with illustrated artwork or crisp 3D ViewportFrame**, never bare text lists or crude rotated squares.
4. **Live Roblox Avatar NPCs** (with speech bubbles & `Switch`) anchor Shop & Upgrades interfaces and in-world stalls — zero blocky primitive dummies.
5. **Deals (`2x Training`, `Super Snipe`, currency packs) are strictly contextual** to the active screen/activity; Gifts sit cleanly on the opposite rail.
6. **Zero gimmicky hover animations** (no spinning Settings icon on hover, no nervous HUD icon bouncing/wobbling). Use crisp tactile `1.04x` hover glow + `0.95x` press dip only.
7. **Readable typography floor (`TextSize >= 12`) & image-generated flourishes:** Zero sub-12px text anywhere; detailed icons and top-left decorative header ribbons/close badges are image-generated transparent PNGs (`playbook/templates/ui-systems/assets/`), never SVG/code-drawn vectors.
