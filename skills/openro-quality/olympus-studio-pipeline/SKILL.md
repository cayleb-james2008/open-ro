---
name: olympus-studio-pipeline
description: Phased 9-department AAA Roblox production workflow (Director, Architect, Sculptor, Artisan, Lookdev, Engineer, Juice, Economist, Critic) enforcing scene-graph sightlines, SmoothVoxel terrain, PBR SurfaceAppearance, and Kalos anti-primitive bounces.
---

# Studio Production Pipeline (Phased Departments & Visual Critique)

Read this before launching or executing a full multi-department Roblox game build.

## Phased Department Execution (`depends_on` Enforced)

1. **Phase 1 — `director` (Creative & Contract Lock):**
   - Inspects market/style baselines cleanly, generates `.harness/contract.json` (default `FAIL`), and sets clean-room visual/gameplay milestones with natural English user-facing copy (`Private`, `forSale: false`).
2. **Phase 2 — `architect` (Macro Terrain & Scene Graph — `depends_on: director`):**
   - Runs `terrain_sculpt` (`olympus|aegean|helios|tartarus|arcadia|aether`) to generate SmoothVoxel `Terrain` heightfields, rock cliffs, water basins, paved spawn plaza, swaying grass (`Terrain.Decoration = true`), and biome `MaterialColors` (never flat plastic slabs).
   - Plans & validates `scene/scene_graph.json` via `scene_graph_plan` + `scene_graph_audit`, enforcing a clear `>= 35`-stud spawn sightline to `hero_focal_landmark`, zero AABB overlaps, and sculpted/PBR provenance for hero structures.
3. **Phase 3 — `sculptor` & `artisan` (3D Assets & UI Architecture — `depends_on: architect`):**
   - `sculptor`: Forges focal hero/pet/weapon/building models via `asset_forge_autoproduce` (local 64GB ROCm `Hunyuan3D-2mv`), `polyhaven_import`, `blender_session_exec` + `mesh_turntable`, and `olympus_world_kit` (paired `_albedo.png`, `_normal.png`, `_roughness.png` PBR maps).
   - `artisan`: Generates UI skins (`ui_kit_generate` with `athena` default or `apollo|iris|hephaestus|nyx`) + single canonical `Shared/UiKit.luau` + token-guarded `ModalManager` + dense 3D `ViewportFrame` master-detail modals (`1920x1080` and `844x390` verified).
4. **Phase 4 — `lookdev`, `engineer`, `juice`, `economist` (Assembly, Systems, Feel, Economy — `depends_on: sculptor, artisan`):**
   - `lookdev`: Binds `SurfaceAppearance` PBR textures, `Future` 6/6 sky/lighting/atmosphere, and dressed R15 `HumanoidDescription` NPCs (`r15_clothing_generate`, 3D hair, expressive faces — zero bald mannequins).
   - `engineer`: `--!strict` server/client gameplay loops, `DataStoreService:UpdateAsync` session locking, `BindToClose`, wired `ProximityPrompt`s, zero silent `pcall` swallows.
   - `juice`: `vfx_flipbook_generate` / `vfx_effect_generate` (`ParticleEmitter`, `Beam`, `Trail`) + `sfx_pack_install` / `audio_generate` + hit-stop / spring HUD polish.
   - `economist`: Server-authoritative `ProcessReceipt` (`MonetizationConfig.luau`), `economy_sim` balancing, strictly `Private` & `forSale: false`.
5. **Phase 5 — `critic` & Playtest Verification (`depends_on: lookdev, engineer, juice, economist`):**
   - Stages assets (`studio_stage_content` `force: true`), boots live Roblox Studio Play Solo, and runs `e2e_prove_game` with side-by-side `visual_compare` (`reference_paths`), the 6 hard anti-primitive checks (`WORLD.SPAWN_OBSTRUCTED`, `WORLD.FLAT_PLASTIC_SLAB`, `WORLD.LOW_PBR_FIDELITY`, `WORLD.BALD_MANNEQUIN_NPC`, `UI.STALE_OR_EMPTY_STATE`, `VFX.NO_LIVE_FEEL`), and `kalos_critic` targeted bounces back to the exact responsible department (`architect`, `sculptor`, `lookdev`, `artisan`, `engineer`, `juice`) until `kalos_score` and every functional gate PASS.
