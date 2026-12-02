---
name: acx-monetization-and-pages
description: Empirical obsidian-glass HUD, multi-page Collection/Summon-Store/Battlepass UI flows, configurable MarketplaceService Robux monetization, twilight celestial plaza world architecture, and articulated R15 anime characters. Read before building front-page Roblox anime action/collection hubs.
---

# Empirical Anime UI, Multi-Page Modals & Monetization Bar

Read this alongside `polished-hud`, `anime-craft-bar`, and `world-craft-bar` when architecting lobby HUDs, Store/Summon monetization flows, Collection grids, Battlepass/Quest pages, or enclosed twilight hubs.

## Non-negotiable bar

- **Obsidian Glass & Razor-Thin Luminous Borders:** Every modal and dock tile uses smooth dark obsidian translucent glass (`#07080D` -> `#0C0F1A`, ZERO busy dot-matrix textures) framed by razor-thin `1.5–2.5px` luminous cyan/sapphire/rarity gradient borders (`modal_glass`, `dock_tile`, `inspector_card`), anchored by a sweeping overhanging winged crest header (`title_ribbon`) on the top-left and a glowing spirit-flame `[X]` orb (`close_orb`) on the top-right.
- **Empirical Lobby & Match HUD Composition:**
  - **Left Rail:** A wide horizontal `Store` pill (`[F]`, jewel-like shopping basket icon) sitting directly above a compact **2-column square icon grid** (`Units [H]`, `Items`, `Events`, `Play`, `Areas`, `Summon`, `Trade`, `Quests`) backed by obsidian `dock_tile` frames with thin colored glow rims, large centered `cartoon_icons_sheet` icons, and crisp outlined labels. On `844x390` phones, scale cleanly via `UIScale` so the center viewport stays completely clear.
  - **Right Context Rail:** Compact square tiles (`Battlepass`, `Guilds`, `Profile`, `Wiki`).
  - **Bottom Center Dock:** Frameless floating currency icons + tabular numbers (`icon_gem`, `icon_coin`, NO giant dark bounding box!) directly above **4–6 square full-bleed 3D `ViewportFrame` rarity cards** (`Lvl` badge, cost chip, name, `card_borders/*` glowing rarity rim) and a **razor-thin horizontal dark-track emerald-cyan XP/HP meter bar** (`progress_track` + `progress_fill` with crisp outlined level/stat text).
- **Multi-Page Monetizable Modals:**
  - **Collection / Arsenal Modal:** Dense 5-column `ViewportFrame` unit/weapon grid with rarity glow rims, `NEW!!` ribbons, search/filters, and **cleanly separated icon vs. label zones** (ZERO text overlapping miniature `ViewportFrame`/icon art, and `ScrollingFrame.CanvasSize` + `UIPadding` sized so bottom-row price/shard labels are never clipped), paired with a large right-hand 3D `ViewportFrame` Inspector whose camera is **tightly framed (`FieldOfView = 32–40°`, auto-distance from bounding box) so the 3D subject fills ~`60–75%` of the frame**, stat chips, bright lime-emerald `Equip` (`btn_emerald`), amethyst `Cosmetics`, and a sleek translucent obsidian-glass bottom footer strip (`Quick Lock`, `Quick Sell`, `Teams`, `Unequip All`).
  - **Summon / Store Page:** Featured Banner showcase with banner switcher tabs (`Global` / `Selection` / `Anniversary`), **tight `60–75%` `ViewportFrame` camera framing** on the featured hero/weapon with clean bottom padding above CTAs, live pity progress bars (`Legendary 0/50`, `Mythic 0/400`, `Secret 0/10,000`), `Summon 1x` & `Summon 10x` lime-emerald CTAs, alongside an inline **2x3 Robux Pack & Gamepass Store grid** (Gem Packs with top-right `+20%..+90%` bonus badges, Lucky/VIP/Shiny Hunter passes). **Constrain every pack title width strictly clear of top-right corner bonus pills**, keep subtitle copy compact (`<= 2` lines with `UIPadding`) so zero text collides with corner badges or clips at the card bottom, and wire glossy lime-emerald Robux price pills to configurable `MarketplaceService:PromptProductPurchase` / `PromptGamePassPurchase` ID tables + `ProcessReceipt` idempotency (`ProductCatalog.luau`, plus local/Studio test receipt fallback when `PlaceId == 0`).
  - **Battlepass / Quests / Story Pages:** Winged crest tabs (`Story`, `Challenges`, `Daily`, `Weekly`), difficulty tags, clear reward icon tiles, and prominent `btn_emerald` primary CTA.
- **Enclosed Twilight Celestial Plaza, Safe-Zone & Articulated R15 Anime Rigs:**
  - Default hub lighting to crisp **Twilight Celestial Plaza** (`Lighting.ClockTime ~ 20.0`, `Brightness <= 2.2`, rich indigo-violet aurora sky, `Atmosphere`, subtle `BloomEffect`), enclosed 360° by **2-story `anime_colonnade_arch` bays** (ZERO empty floating void edges!), a raised gilded-gold & sapphire **`anime_star_plaza_center`** centerpiece, **`anime_street_lamp`** warm golden light pools, and blazing **`anime_spirit_brazier`** pedestals (plus `asset_forge_autoproduce` `hunyuan3d2_rocm` for custom hero/boss sculpts).
  - **Hub Plaza Safe-Zone While Browsing UI:** Enforce a spawn-plaza safe-zone radius (and modal-open invulnerability grace) on the server damage & rival aggro check so roaming enemies NEVER damage or kill an idle player (`HP 0/100`) standing on the central spawn dais or browsing Store/Summon/Collection modals!
  - Build NPCs and combat Rivals as **articulated R15 Humanoid rigs** fitted with sculpted Blender accessories (`anime_spiky_hair_hero`, `anime_samurai_kabuto`, `anime_haori_cape`, `anime_spirit_katana`), expressive `anime_faces_sheet` face `Decal`s on `Head`, and subtle pulsing spirit `Highlight`/`ParticleEmitter` auras — NOT rigid single-piece statues!

## Anti-goals

- No chunky cartoon `5px` borders or noisy halftone dots on dark obsidian panels.
- No giant opaque rectangle boxes behind currency counters, and no thin hollow `HP 0/100` status bars.
- No text-only Shop/Collection cards lacking `ViewportFrame` 3D meshes or `ImageLabel` icons, no text overlapping miniature icons or corner bonus badges, no clipped bottom-row grid prices or unframed tiny `ViewportFrame` previews (`< 50%` fill), and no washed-out white text on bright gold active tabs without a dark `#05070B` `UIStroke`.
- No rigid static pillar/plinth statues posing as walking combat NPCs when articulated R15 rigs + accessories belong, and no idle player deaths (`HP 0/100`) inside the central hub spawn plaza while browsing Store/Summon modals.
