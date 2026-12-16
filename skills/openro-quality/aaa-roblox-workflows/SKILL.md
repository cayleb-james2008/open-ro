---
name: aaa-roblox-workflows
description: Seven AAA Roblox production workflows adapted from open-source game engines: Effekseer 4x4 VFX flipbooks, Material Maker 4-map PBR packs, meshoptimizer UV-safe decimation & LODs, FastNoise2/Terrain3D island sculpting, Recast spatial-grid CrowdNavService, ozz-animation procedural Motor6D rigs, and chunked Voxel Terrain mining grids.
---

# AAA Roblox Workflows (Clean-Room)

> Tool names here such as `studio_stage_content`, `asset_forge_*`, `terrain_sculpt`, `world_kit` or `/api/...` belong to the parked desktop app and are not available. Build with the current skills (`roblox-voxel-forge`, `object-modeling`, `roblox-cube`) and verify with `scripts/factory.py gate <game> --full`, `scripts/verify_captures.py check` and `scripts/player_panel.py run <game>`.

Read this alongside `world-craft-bar`, `hero-forge-quality`, and `trending-simulator-systems` when building VFX, PBR materials, large worlds, 50+ companion/enemy crowds, procedural animations, or diggable mining terrain.

## 3-Tier 3D Asset Decision Tree

1. **Stylized Characters, Pets, Eggs & Hero Props -> `asset_forge_autoproduce` (`builder:"tripo_studio"` or `"tripo_api"`; free: `"blender_mcp"`):**
   - Generates clean Roblox stylized ChatGPT 3:1 turnaround (chunky clean mid-poly silhouettes, bold beveled color blocks, smooth hand-painted shading, zero hyper-realistic grimdark grit) -> Tripo 3D reconstruction -> Blender polish -> Roblox `.mesh v2.00` + `1024px` albedo `.png` (`<= 10k` tris).
2. **Custom Multi-Part Architecture & World Landmarks -> `blender_session_exec` + `blender_session_export`:**
   - Persistent `.blend` session across turns (`front`, `three_quarter`, `side`, `top` visual inspection PNGs between edits), then bakes & exports native Roblox `.mesh v2.00` + `.png` + `AssetIds.luau` with zero blind one-shot geometry.
3. **Environmental Props & PBR Materials -> `polyhaven_search` / `polyhaven_import` + `pbr_material_generate`:**
   - Search & import CC0 environmental models (`export_polished_glb_to_project_meshes`) or 4-map PBR textures (`albedo`, `normal`, `roughness`, `metalness` -> `MaterialPacks.luau`).

## Non-negotiable bar

1. **Effekseer -> `vfx_flipbook_generate` (`Grid4x4` 16-Frame Flipbooks):**
   - Generate crisp `1024x1024` alpha-transparent `4x4` animated VFX sprite sheets (`slash_arc`, `aura_flames`, `magic_circle`, `lightning_burst`, `impact_starburst`, `egg_hatch_burst`) and invoke `src/shared/VfxFlipbookLib.luau` (`ParticleEmitter.FlipbookLayout = Enum.ParticleFlipbookLayout.Grid4x4`, `FlipbookMode = OneShot | Loop`, `FlipbookFramerate`, `LightEmission = 1`, `Debris` cleanup within `<= 40` active emitters).
2. **Material Maker -> `pbr_material_generate` (`SurfaceAppearance` / `MaterialVariant` 4-Map PBR):**
   - Generate seamless tileable `512x512` 4-map PBR sets (`albedo`, `normal`, `roughness`, `metalness`) for `celestial_star_tile`, `carved_gold_filigree`, `obsidian_temple_stone`, `sakura_bark`, `crystal_vein_rock` and bind via `src/shared/MaterialPacks.luau` (`SurfaceAppearance` on meshes, `MaterialVariant` on floors/terrain).
3. **meshoptimizer -> UV-Safe Decimation & LOD Streaming:**
   - Keep focal `.mesh` assets `<= 10,000` triangles (`asset_forge_polish.py` UV-preserving decimate + weighted normals) and configure `StreamingEnabled` (`ModelStreamingMode`, `MeshPart.RenderFidelity = Performance` on distant background cliffs).
4. **FastNoise2 + Terrain3D -> Multi-Octave Biome Island Terrain:**
   - Sculpt dramatic biome islands via `project_scene_mutate` (`set_terrain` hills/island/canyon + `paint_box` slope-based Grass/Slate/Sand material transitions) and clean stone spline paths between hub plaza and portals — never flat untextured monochrome slabs.
5. **Recast Navigation -> Spatial-Grid `CrowdNavService` (50+ 60fps Agents):**
   - Route 50+ companions, summons, and zone mobs via a spatial-hash grid + flow-field steering (`CrowdNavService.luau`) with `Massless = true`, `CanCollide = false`, and batched CFrame/AlignPosition updates instead of spawning 50 expensive `Humanoid:MoveTo` / `PathfindingService` threads per frame.
6. **ozz-animation -> Layered Procedural `Motor6D` Animation Rigs:**
   - Layer clean trigonometric `Motor6D.Transform` offsets (idle breathing, 3-hit slash combo swing arcs, floating pet bounce/orbit tilt, egg crack/wobble curves) in `RunService.RenderStepped` so NPCs, pets, and eggs feel alive at 60fps even before uploading custom `KeyframeSequence`s.
7. **Voxel Tools -> Chunked `Terrain:FillBlock` Diggable Mining Grid:**
   - For mining/digging simulators, partition dig zones into `4x4x4` stud chunked voxel cells (`Terrain:FillBlock`), tracking cell HP & depth tier server-side with client-predicted dig highlight + pooled ore drops.

## Anti-goals

- NEVER emit unlit opaque rectangle `ParticleEmitter` cards lacking flipbook alpha transparency or exceed 40 active emitters on mobile.
- NEVER apply flat solid plastic materials to focal plaza floors or landmarks when `pbr_material_generate` 4-map PBR fits cleanly.
- NEVER spawn 50+ per-frame `PathfindingService:CreatePathAsync` calls on `Heartbeat` or rigid motionless static rigs without procedural `Motor6D`/aura animation.
