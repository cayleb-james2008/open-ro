---
name: studio-pipeline
description: Phased 9-department AAA Roblox production workflow (Director, Architect, Sculptor, Artisan, Lookdev, Engineer, Juice, Economist, Critic) enforcing scene-graph sightlines, SmoothVoxel terrain, PBR SurfaceAppearance, and anti-primitive bounces.
---

# Studio Production Pipeline (Phased Departments & Visual Critique)

> Tool names here such as `studio_stage_content`, `asset_forge_*`, `terrain_sculpt`, `world_kit` or `/api/...` belong to the parked desktop app and are not available. Build with the current skills (`roblox-voxel-forge`, `object-modeling`, `roblox-cube`) and verify with `scripts/factory.py gate <game> --full`, `scripts/verify_captures.py check` and `scripts/player_panel.py run <game>`.

Read this before launching or executing a full multi-department Roblox game build.

## Phased Department Execution (`depends_on` Enforced)

1. **Phase 1 — `director` (Creative & Contract Lock):**
   - Inspects market/style baselines cleanly, generates `.harness/contract.json` (default `FAIL`), and sets clean-room visual/gameplay milestones with natural English user-facing copy (`Private`, `forSale: false`).
2. **Phase 2 — `architect` (Macro Terrain & Scene Graph — `depends_on: director`):**
   - Runs `terrain_sculpt` (`sanctuary|harbor|metro|citadel|valley|skyisland`) to generate SmoothVoxel `Terrain` heightfields, rock cliffs, water basins, paved spawn plaza, and biome `MaterialColors` (never flat plastic slabs).
   - Plans & validates `scene/scene_graph.json` via `scene_graph_plan` + `scene_graph_audit`, enforcing a clear `>= 35`-stud spawn sightline to `hero_focal_landmark`, zero AABB overlaps, and sculpted/PBR provenance for hero structures.
3. **Phase 3 — `sculptor` & `artisan` (3D Assets & UI Architecture — `depends_on: architect`):**
   - `sculptor`: Forges compact focal hero/pet/weapon props (`<= 15`-stud cap on neural architectural scans via `asset_forge_autoproduce` — NEVER emit oversized `> 15`-stud blobby neural architecture scans; build modular buildings/monuments from `MaterialVariantsKit` / tiled PBR `MaterialVariant` masonry + recessed `Neon` windows!), plus `polyhaven_import`, `blender_session_exec` / `blender_studio_3d` + `mesh_turntable`, `custom_characters_compile` (scanning `art/custom-characters/<slug>/` for local `sheet.png` / `.glb` -> `.mesh` v2.00 + PBR maps + `CustomCharacters.luau`, zero cloud upload), and `world_kit` (paired `_albedo.png`, `_normal.png`, `_roughness.png` PBR maps).
   - **Frame-1 Hero Showcase Podium Standard:** Right in front of `SpawnLocation` (flanking the central walkway 14–24 studs ahead WITHOUT blocking the `>= 35`-stud unobstructed sightline to `hero_focal_landmark`), display a gleaming trimmed **Hero Showcase Podium** of **5 sculpted anime-archetype showcase heroes** (`R15AvatarKit` / `Players:CreateHumanoidModelFromDescription`, sculpted 3D hair meshes, expressive face decals, crisp PBR apparel — **STRICTLY ZERO full-texture character tint washes**, and ZERO bald mannequins) plus local `art/custom-characters/` drop-in slots bound via `Shared/CustomCharacters.luau`.
   - `artisan`: Generates **matte Dark ACX Obsidian UI** via **`AnimeUiKit.luau`** (`#07080C..#181C26`, `10px` radius, `1.5px` `#2D3240` hairline `UIStroke`, `lipPx = 0`, paired `GothamBold` + `SourceSans` + `RobotoMono` typography, **Progressive Disclosure & Anti-Cramming** default: 1 primary job per screen with generous breathing room, 1–2 primary actions & essential status at rest, 1-tap popovers/drawers/toggles for secondary filters/rates/options/materials/weather breakdowns, zero HUD rail collisions or duplicated widgets on `844x390`, reclaimed topbar `IgnoreGuiInset = true` / `X >= 166px`, `Icons >= 1.5x` text with `4–5px` gap, `TextService:GetTextBoundsAsync` pill sizing, `TweenService` hover/press spring feedback, `Trove` cleanup, auto-bounding-box `65–75%` studio-lit `ViewportFrame`s w/ rarity sunburst), **`style-locked-icon-sheet` (`2x2`/`2x1` `#000000` batches w/ RGB alpha-bleed -> `256x256` Night/Day icons + `512x512` ACX Store GamePass badges), `per_icon` 512px AI icons, or `blender_studio_3d` renders** (ZERO `procedural_fallback` icons, archiving any overwritten store art first), Mandatory Layout-Twist diversity across games, single canonical `Shared/AnimeUiKit.luau` / `Shared/UiKit.luau` + token-guarded `ModalManager` (`1920x1080` and `844x390` verified).
4. **Phase 4 — `lookdev`, `engineer`, `juice`, `economist` (Assembly, Systems, Feel, Economy — `depends_on: sculptor, artisan`):**
   - `lookdev`: Binds `SurfaceAppearance` / `MaterialVariant` PBR textures, `Future` 6/6 sky/lighting/atmosphere, and dressed `R15AvatarKit` `HumanoidDescription` NPCs (3D hair, expressive faces — zero bald mannequins and zero full-texture character tint washes).
   - `engineer`: `--!strict` server/client gameplay loops, `DataStoreService:UpdateAsync` session locking, `BindToClose`, wired `ProximityPrompt`s, zero silent `pcall` swallows.
   - `juice`: `vfx_flipbook_generate` / `vfx_effect_generate` (`ParticleEmitter`, `Beam`, `Trail`) + `sfx_pack_install` / `audio_generate` + hit-stop / spring HUD polish.
   - `economist`: Server-authoritative `ProcessReceipt` (`MonetizationConfig.luau`), `economy_sim` balancing, strictly `Private` & `forSale: false`.
5. **Phase 5 — `critic` & Playtest Verification (`depends_on: lookdev, engineer, juice, economist`):**
   - Stages assets (`studio_stage_content` `force: true`), boots live Roblox Studio Play Solo, and runs `e2e_prove_game` with **split `visual_compare` references** (`.openro/visual_refs/world/` for world/hub/terrain frames, `.openro/visual_refs/ui/` for HUD/modal frames), the 6 hard anti-primitive checks (`WORLD.SPAWN_OBSTRUCTED`, `WORLD.FLAT_PLASTIC_SLAB`, `WORLD.LOW_PBR_FIDELITY`, `WORLD.BALD_MANNEQUIN_NPC`, `UI.STALE_OR_EMPTY_STATE`, `VFX.NO_LIVE_FEEL`), and `visual_critic` targeted bounces back to the exact responsible department (`architect`, `sculptor`, `lookdev`, `artisan`, `engineer`, `juice`) until `craft_score` and every functional gate PASS.

## Executable sample gate (do not sign off on prose alone)

The UI/animation lessons are only "done" when a freshly generated project contains their markers in Luau and JSON. Build one locally with the offline CLI, which runs the same `ideas::find("anime-card-battles-apex")` plan and Rune skills as `POST /api/ideas/build`, then binds real local art:

```
CARGO_TARGET_DIR=<scratch-target> CARGO_BUILD_JOBS=2 cargo run --offline --bin build-lesson-sample -- <sample-dir>
```

Concrete acceptance values in that generated directory:

- `src/client/LessonHud.client.luau`: exactly **two** `Instance.new("ScreenGui")` (`ApexHudSplit` static layer + `ApexCutInOverlaySplit` transient layer), **zero** `Instance.new("CanvasGroup")`, no `__mode` weak-key theme table, and a `guardAutomaticSizeX()` that floors `AutomaticSize.X` with an explicit minimum width before measuring text. The static-analysis detectors `E_PERSISTENT_CANVASGROUP` and `E_WEAK_KEY_INSTANCE_CACHE` must be clean on this script.
- Same script: `STAND_SLOTS = 3`, `FPS = 24` with `FRAME_MS = 1000 / FPS`, `FRAMES_PER_SEQUENCE = 12` (0.50 s per sequence), and FX modes `FULL` / `FAST` / `OFF` with an AFK downgrade to `FAST`; it requires the canonical `AnimeUiKit`, `SkillTreeKit`, `StandAttackPlayerKit`, `CinematicCutInKit`, `SanctumBackdropKit` from `ReplicatedStorage.Shared`. The cut-in's `CanvasGroup` is transient and destroyed when the 12-frame sequence ends.
- `src/shared/AssetIds.luau`: non-zero `rbxasset://openro-assets/` rows matching real PNG bytes under `assets/`; `asset-manifest.json` has `asset_count > 0` (never 0). `lesson-markers.json` records every value above plus `audit_error_count` and `audit_warning_count`, both of which must be 0.
- Fail-closed test: `CARGO_TARGET_DIR=<scratch-target> CARGO_BUILD_JOBS=2 cargo test --offline --test v241_game_craft_lessons`. Before the lesson skills were registered this generated sample had one ScreenGui, no kits and `asset_count: 0`; the test fails on those assertions. A pass on shipped kit templates alone is not evidence — assert the generated project.
