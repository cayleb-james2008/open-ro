---
name: trending-simulator-systems
description: Production architecture bar for front-page 10k-100k CCU Roblox simulator, collector, and gacha games: session-locked DataStores, ProcessReceipt dedup, auto-farm + pooled drops, 1x/3x/8x egg/summon hatch + pity + fuse + traits, multi-zone progression, rebirths, retention liveops, and hub spawn safety.
---

# Trending Simulator Production Systems Bar (Clean-Room)

Read this alongside `monetization-and-pages`, `roblox-craft-bar`, `world-craft-bar`, and `polished-hud` before designing or writing server/client Luau modules for any simulator, clicker, pet/unit hatcher, RNG collector, or multi-zone progression game.

## Non-negotiable bar

- **Base-Speed Economy Calibration:** Ship zero free packs (start players with enough starter gold for ~3 pulls that clear early stages); calibrate earnings and boss/tower curves around base 1x speed so `2x`/Auto/Skip never blow up the economy in minutes.
- **Overnight AFK, Earnable GamePasses & Deep Relics:** Include a top-bar **AFK Anti-Kick + `TeleportService` Auto-Rejoin** toggle for infinite modes, a balanced 3rd currency (`Tickets`) letting active F2P players unlock GamePasses over multiple days of quests/logins, **bespoke Unit-Signature Relics/Accessories** (custom iconic weapon/accessory art + unit-specific bonus skill/passive, craftable/buyable from Story mats), **non-blocking talking-character multi-batch walkthrough tutorials** (clickable highlights that never block the target button), and **non-scrolling visible synergies + `ADV`/`WEAK` matchup badges + `Best vs Enemy` auto-equip**.

- **Session-Locked DataStore Persistence (`SaveService.luau`):**
  - Load/save via `DataStoreService:UpdateAsync` with versioned schema migration (`SchemaVersion`), bounded exponential backoff retries, session-lock ownership checks (`SessionJobId` + timestamp lease), and `game:BindToClose` flush that saves all active players cleanly before shutdown.
  - Never overwrite newer saves with stale cache (`UpdateAsync` compares `SaveId` / `SessionJobId`); dirty-flag periodic autosaves (`>= 60s`).
- **Idempotent Robux Monetization (`MonetizationConfig.luau` + `MonetizationService.server.luau` + `LiveTelemetry`):**
  - Default generated games to **Day-1 high-ARPPU consumable DevProducts** (`Luck Totem` server-wide 15m boost 79 R$, `Instant Restock` 99 R$, `Keep-Loot Revive` 49 R$, `Raid Shield` 10m 69 R$, `Starter Pack` 149 R$) + **tiered GamePasses** (`VIP` 399 R$, `2x Currency` 249 R$, `Extra Slots` 199 R$) in ONE configurable `MonetizationConfig.luau` / `ProductIds.luau` module (`0` placeholder IDs fall back gracefully in Studio test mode with explicit `[TestMode]` notices instead of failing silently).
  - `MarketplaceService.ProcessReceipt` MUST deduplicate `receiptInfo.PurchaseId` inside an atomic `DataStore` (`UpdateAsync`) / player `ProcessedReceipts` ring buffer BEFORE returning `Enum.ProductPurchaseDecision.PurchaseGranted`, flushing dirty data immediately and emitting `LiveTelemetry.LogFunnel` / `LiveTelemetry.LogEconomy` funnel events (`src/shared/LiveTelemetry.luau` via `liveops_telemetry_codegen`).
  - Cache `UserOwnsGamePassAsync` per player (`VIP`, `2x Currency`, `Extra Slots`, `x3 Hatch`, `Auto Hatch`, `Magnet`) AND listen to `MarketplaceService.PromptGamePassPurchaseFinished` so purchased passes unlock live without rejoining.
- **Breakables, Auto-Farm & Pooled Coin Magnet (`FarmService.luau` + `DropFXController.client.luau`):**
  - Zone breakables (chests, crystals, shrines) respawn on deterministic timers with weighted normal/gold/giant variants and server-authoritative HP + distance/cooldown validation.
  - Auto-Farm toggles clean target acquisition within the player's highest unlocked zone and dispatches equipped pets/units on fixed ticks (`>= 0.2s` server attack interval; zero uncapped per-frame `RemoteEvent` fire spam).
  - Spawn currency orbs/drops cleanly on the client from compact server reward packets, magnetize smoothly with quadratic easing into the player's torso, and reuse pooled floating damage/drop `TextLabel`s.
- **Egg / Summon Gacha & Companion Depth (`HatchService.luau` + `PetService.luau`):**
  - Support `1x`, `3x`, `8x` (GamePass-gated) multi-hatch, `Auto-Hatch`, `Skip Animation` toggle, guaranteed mythic/secret **Pity Counter**, **Auto-Delete** rarity filter (converts unwanted hatches cleanly or skips adding to bag), and **Collection Index** milestones granting permanent account-wide multipliers.
  - Equip-Best algorithm sorts by effective power (`BasePower * RarityMult * VariantMult * TraitMult`); pets/units follow in an arc/grid `CFrame` or `AlignPosition` formation behind the player with subtle bobbing and zero collision lag (`CanCollide = false`, `Massless = true`).
  - Support Shiny / Golden / Rainbow **Fuse & Upgrade** machines (`EnchantAnvil` / `RebirthAltar`) plus **Trait Reroll** tokens.
- **Multi-Zone Gates & Rebirth Curves (`ZoneService.luau` + `RebirthService.luau`):**
  - World progression gates (`ZonePortalGate`) check currency thresholds server-side, persist `UnlockedZones`, and stream/teleport cleanly between Hub Plaza and Zone 2..N.
  - Rebirth resets temporary grind currencies for permanent multiplier scaling (`1 + Rebirths * Step`), unlocks higher-tier bonuses/auras, and preserves Robux GamePasses, Collection Index, and Codes.
- **Retention & LiveOps (`RetentionService.luau` + `LeaderboardService.luau`):**
  - Daily Login 7-day reward streak, Daily/Weekly Quests (`Breakables`, `Hatches`, `Rebirths`), server-validated one-time Redeemable Codes, multi-tier Free + Premium Battlepass tracks, and `OrderedDataStore` global leaderboards synced periodically to world `LeaderboardMonument` displays.
- **Security, Mobile Perf & Hub Spawn Safe-Zone:**
  - Server validates every claim/hatch/buy/damage request against player position, cooldowns, zone unlocks, and balance (`>= 0`, finite integer checks — never `NaN` or negative quantities).
  - Respect `StreamingEnabled` and mobile frame budgets (`<= 20,000` tris/mesh, `<= 12` non-shadow `PointLight`s, `<= 40` active `ParticleEmitter`s, pooled VFX).
  - Keep a **12–16 stud Spawn-Plaza Safe-Zone** completely unobstructed around `SpawnLocation` with Egg Incubators, Kiosks, Enchant Anvil, Rebirth Altar, Leaderboard Monument, and Zone Portal facing inward along the plaza perimeter (`BillboardGui.MaxDistance <= 40` / `<= 65`).
- **Wave Defense Gameplay, Sunlit Safe Hub & Dressed R15 Architecture:**
  - Default hub and stage worlds to **bright sunlit daytime lighting** (`Lighting.ClockTime = 14.5`, azure `Atmosphere`, `Clouds`, `SunRaysEffect`, vivid bright grass/cobble `Texture`s — NEVER dark `ClockTime ~ 20.0` void or pitch-black floors unless horror/night is explicitly requested, and NEVER write Studio-only `MaterialVariant` map properties at runtime inside `pcall`!).
  - Separate the **Safe Lobby Hub** (zero combat/damage/deaths while summoning, browsing modals, or talking to NPCs!) from the **Wave Defense Stage** placed cleanly in-place (e.g. offset at `(600, 0, 0)`) so stepping into the `PLAY` portal warps cleanly with zero `TeleportService` failures. Enforce **`>= 0.25` stud vertical separation** between stacked horizontal pads/trims (zero coplanar Z-fighting) and mount portal/landmark billboards clear above lintels (**`StudsOffset.Y >= 5.0`**).
  - Server-authoritative `SummonService.luau` (`1x` / `10x`, Legendary/Mythic pity counters, Auto-Sell), `TraitService.luau` (weighted DPS/SPA/Range traits), and `StageDefenseService.luau` (Ground/Hill placement pads, smooth enemy wave + Boss pathing toward Core Crystal HP, `First`/`Strongest`/`Closest`/`Last` targeting, Upgrade/Sell, `1x`/`2x` speed, Auto-Skip, Victory/Defeat rewards).
  - Build ALL NPCs, heroes, and enemies using authentic **`Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)`** rigs dressed in classic **`585x559` painted `Shirt` & `Pants` PNGs** (`art/ui/clothes/` / `art/clothes/` / `assets/clothes/`) + `anime_faces_sheet` decals + bottom-anchored (`bounds.min.Y == 0`) head/hand/back accessories mounted with **`SpecialMesh.Offset = Vector3.zero`** (NEVER `-part.Size.Y * 0.5` which sinks hair & crowns into the head, and NEVER hand-stacked raw `Part` boxes for `UpperTorso`/`LowerTorso`/`LeftUpperArm`!).
  - Wire EVERY Hub NPC `ProximityPrompt` through a real `.Triggered` or `ProximityPromptService.PromptTriggered` listener opening its real client modal via `RemoteEvent` (and NEVER steal `Enum.KeyCode.E` for unrelated combat actions!). Pair with high-contrast glossy UI (every button/tab/toggle using bold `#FFFFFF` or `#FFE066` text + `>= 2.5px` `#05070B` `UIStroke`, colorful rarity sunburst backdrops behind unclipped bounding-box-framed 3D `ViewportFrame`s, single `Shared/UiKit.luau`, token-guarded `ModalManager`, 0 silent `pcall(require)`).
  - Ship a **60s guided onboarding** flow: glowing cyan floor guide `Beam` + 4-step top objective pill (`Summon -> Equip -> Enter PLAY Portal -> Deploy & Clear Wave 1`) with starter free Gems + starter Redeemable Codes.
  - Keep `MarketplaceService.ProcessReceipt` strictly inside `ServerScriptService` (`MonetizationService.luau`) — NEVER assign `ProcessReceipt` in any client script!
  - Verify EVERY system with **`studio_stage_content` + `project_check` + `sandbox_playtest`** (`spatial_audit: 0`, `interactive_audit: 100%`, `unwired_prompts == []`, `core_loop.hud.passed == true`) before `@verifier` signs off.
- **Focal 3D Assets (`asset_forge_autoproduce` `tripo_studio` / `tripo_api`; free: `blender_mcp`):**
  - Generate ALL focal simulator 3D models (pets, eggs, incubators, shrines, trees, portals, breakable chests/crystals, rebirth altars, enchant anvils, kiosks, weapons, bosses) with `asset_forge_autoproduce` (`builder:"tripo_studio"`, ChatGPT 3:1 turnaround -> 3D mesh reconstruction -> Blender polish -> Roblox `.mesh` v2.00 + 1024px albedo `.png` -> unmodified `asset_forge_parity.py`) or verified high-craft `.mesh` assets using chunky clean mid-poly Roblox stylized silhouettes & bold hand-painted color blocks (zero hyper-realistic grimdark grit, zero scripted Blender UV-sphere/cone/cube primitive meshes, zero raw neon `Part` landmark boxes!). Reserve `SmoothVoxel` `Terrain` + PBR `SurfaceAppearance` + `ParticleEmitter`/`Beam`/`Trail` for rolling landscapes, water basins, and atmospheric VFX.

## Anti-goals

- NEVER default to dark `ClockTime ~ 20.0` void on sunlit worlds or write Studio-only `MaterialVariant` map properties at runtime inside `pcall`.
- NEVER use scripted Blender UV-sphere/cone/cube primitive meshes or raw neon `Part` landmark boxes for focal 3D props/landmarks.
- NEVER ship undressed R15 mannequins lacking `585x559` painted `Shirt`/`Pants` PNGs, sunken accessories (`SpecialMesh.Offset = -part.Size.Y * 0.5`), coplanar Z-fighting pads (`< 0.25` stud gap), or lintel-clipped billboards (`StudsOffset.Y < 5.0`).
- NEVER store player data with unguarded `SetAsync` or omit `BindToClose` / `UpdateAsync` session locking.
- NEVER grant Robux DevProducts without persisting `PurchaseId` deduplication first, and NEVER place `ProcessReceipt` in any client script.
- NEVER build fake Part-stack humanoid rigs (`UpperTorso`/`LowerTorso` boxes), unwired `ProximityPrompt`s, or silent `pcall(require)` swallows.
- NEVER allow enemies or combat damage inside the Safe Lobby Hub.
- NEVER trust client-reported damage, coin amounts, pet IDs, or hatch results on the server.
- NEVER fire uncapped per-frame `RemoteEvent`s for coin pickups, damage ticks, or pet `CFrame` updates.
- NEVER block `SpawnLocation` with oversized plinths, stacked NPCs, or overlapping `BillboardGui` horizon spam.
