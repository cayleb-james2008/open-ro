---
name: hermes-monetization-and-pages
description: Clean-room obsidian-glass HUD, multi-page Collection/Summon-Store/Battlepass UI flows, configurable MarketplaceService Robux monetization, multi-realm plaza architecture, and articulated R15 character systems. Read before building Roblox action, simulator, or collection hubs.
---

# Monetization, Multi-Page Modals & Production Plaza Bar

Read this alongside `polished-hud`, `olympus-craft-bar`, `olympus-studio-pipeline`, and `world-craft-bar` when architecting lobby HUDs, Store/Summon monetization flows, Collection grids, Battlepass/Quest pages, or enclosed hubs.

## Non-negotiable bar

- **Obsidian Glass & Razor-Thin Luminous Borders:** Every modal and dock tile uses smooth dark obsidian translucent glass (`#07080D` -> `#0C0F1A`, ZERO busy dot-matrix textures) framed by razor-thin `1.5–2.5px` luminous cyan/sapphire/rarity gradient borders (`modal_glass`, `dock_tile`, `inspector_card`), anchored by a sweeping overhanging winged crest header (`title_ribbon`) on the top-left and a glowing spirit-flame `[X]` orb (`close_orb`) on the top-right.
- **Lobby & Match HUD Composition:**
  - **Left Rail:** A wide horizontal `Store` pill (`[F]`, jewel-like shopping basket icon) sitting directly above a compact **2-column square icon grid** (`Units [H]`, `Items`, `Events`, `Play`, `Areas`, `Summon`, `Trade`, `Quests`) backed by obsidian `dock_tile` frames with thin colored glow rims, large centered `cartoon_icons_sheet` icons, and crisp outlined labels. On `844x390` phones, scale cleanly via `UIScale` so the center viewport stays completely clear.
  - **Right Context Rail:** Compact square tiles (`Battlepass`, `Guilds`, `Profile`, `Wiki`).
  - **Bottom Center Dock:** Frameless floating currency icons + tabular numbers (`icon_gem`, `icon_coin`, NO giant dark bounding box!) directly above **4–6 square full-bleed 3D `ViewportFrame` rarity cards** (`Lvl` badge, cost chip, name, `card_borders/*` glowing rarity rim) and a **razor-thin horizontal dark-track emerald-cyan XP/HP meter bar** (`progress_track` + `progress_fill` with crisp outlined level/stat text).
- **Multi-Page Monetizable Modals:**
  - **Collection / Arsenal Modal:** Dense 5-column `ViewportFrame` unit/weapon grid with rarity glow rims, `NEW!!` ribbons, search/filters, and **cleanly separated icon vs. label zones** (ZERO text overlapping miniature `ViewportFrame`/icon art, and `ScrollingFrame.CanvasSize` + `UIPadding` sized so bottom-row price/shard labels are never clipped), paired with a large right-hand 3D `ViewportFrame` Inspector whose camera is **tightly framed (`FieldOfView = 32–40°`, auto-distance from bounding box) so the 3D subject fills ~`60–75%` of the frame**, stat chips, bright lime-emerald `Equip` (`btn_emerald`), amethyst `Cosmetics`, and a sleek translucent obsidian-glass bottom footer strip (`Quick Lock`, `Quick Sell`, `Teams`, `Unequip All`).
  - **Summon / Store Page:** Featured Banner showcase with banner switcher tabs (`Global` / `Selection` / `Featured`), **tight `60–75%` `ViewportFrame` camera framing** on the featured hero/weapon with clean bottom padding above CTAs, live pity progress bars (`Legendary 0/50`, `Mythic 0/400`, `Secret 0/10,000`), `Summon 1x` & `Summon 10x` lime-emerald CTAs, alongside an inline **2x3 Robux Pack & Gamepass Store grid** defaulting to **Day-1 high-ARPPU consumable DevProducts** (`Luck Totem` 79 R$, `Instant Restock` 99 R$, `Keep-Loot Revive` 49 R$, `Raid Shield` 69 R$, plus Gem/Starter Packs with top-right `+20%..+90%` bonus badges) and **tiered GamePasses** (`VIP` 399 R$, `2x Currency` 249 R$, `Extra Slots` 199 R$). **Constrain every pack title width strictly clear of top-right corner bonus pills**, keep subtitle copy compact (`<= 2` lines with `UIPadding`) so zero text collides with corner badges or clips at the card bottom, and wire glossy lime-emerald Robux price pills to configurable `MarketplaceService:PromptProductPurchase` / `PromptGamePassPurchase` ID tables + idempotent `ProcessReceipt` (`MonetizationConfig.luau`, plus `LiveTelemetry` funnel hooks `LogFunnel`/`LogEconomy` and local/Studio test receipt fallback when `PlaceId == 0`, keeping `Private`/`forSale: false` until owner publish).
  - **Battlepass / Quests / Story Pages:** Winged crest tabs (`Story`, `Challenges`, `Daily`, `Weekly`), difficulty tags, clear reward icon tiles, and prominent `btn_emerald` primary CTA.
- **Single Canonical `Shared/UiKit.luau`, `ModalManager` & Interactive Signoff:**
  - Keep ONE canonical `src/shared/UiKit.luau` + `ModalManager` (`modalVersion` counter preventing `ModalOut` races); FORBID duplicate `src/client/UiKit.luau`, FORBID silent `pcall(require)` swallows or `tryStartOptional` on UI controllers, and keep `MarketplaceService.ProcessReceipt` strictly server-side (`ServerScriptService/MonetizationService.luau`, NEVER in `ShopController` or any client script!).
  - Wire EVERY Hub NPC `ProximityPrompt` end-to-end (zero `E`-key combat steals) and require `sandbox_playtest` `interactive_audit.passed == true` + `spatial_audit.passed == true` + `core_loop.hud.passed == true` before signoff.
- **60s Guided Floor-Beam Onboarding & Safe Hub Flow:**
  - Spawn every new player in the zero-death Safe Hub with a glowing cyan floor guide `Beam` + 4-step top objective pill (`1. Summon Starter Hero -> 2. Equip Unit [H] -> 3. Enter PLAY Portal -> 4. Deploy Hero [1] & Clear Wave 1`), warping into an in-place Stage without dying in the lobby.
- **PBR World Integration & Authentic R15 Character Rigs:**
  - Ground SmoothVoxel terrain (`terrain_sculpt`) and focal architectural/hero props (`asset_forge_autoproduce`, `polyhaven_import`, `olympus_world_kit` with PBR `SurfaceAppearance`) with unobstructed `>= 35`-stud spawn sightlines (`scene_graph_audit`).
  - Build ALL NPCs, heroes, and rivals using authentic **`Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)`** rigs fitted with sculpted `.mesh` hair/armor/weapon accessories, painted `Shirt`/`Pants` textures, expressive `anime_faces_sheet` face `Decal`s on `Head`, and subtle pulsing spirit `Highlight`/`ParticleEmitter` auras — STRICTLY ZERO fake hand-stacked `Part` rigs (`UpperTorso`/`LowerTorso` boxes), rigid static plinth statues, or bald mannequins (`WORLD.BALD_MANNEQUIN_NPC`).

## Anti-goals

- No chunky cartoon `5px` borders or noisy halftone dots on dark obsidian panels.
- No giant opaque rectangle boxes behind currency counters, and no thin hollow `HP 0/100` status bars.
- No duplicate `Client/UiKit.luau`, no `ModalOut` tween races, no silent `pcall(require)` swallows, no unwired `ProximityPrompt`s, and no client-side `ProcessReceipt`.
- No flat plastic ground slabs (`WORLD.FLAT_PLASTIC_SLAB`), spawn-blocking props (`WORLD.SPAWN_OBSTRUCTED`), bald mannequin NPCs (`WORLD.BALD_MANNEQUIN_NPC`), overhanging colonnade arches, or floating braziers.
- No text-only Shop/Collection cards lacking `ViewportFrame` 3D meshes or `ImageLabel` icons, no text overlapping miniature icons or corner bonus badges, and no washed-out white text on bright gold active tabs without a dark `#05070B` `UIStroke`.
