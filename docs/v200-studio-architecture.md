# Open-Ro v2.0.1 — Studio Pipeline Architecture

## Backend Pipeline & Spatial Gates

1. **SmoothVoxel Terrain Engine (`src/terrain.rs`)**
   - Tool: `terrain_sculpt` / `POST /api/projects/:id/terrain/sculpt`
   - Generates `--!strict` `src/server/TerrainSculpt.server.luau` with heightfield SmoothVoxel rolling valleys, basin water, stepped cliff horizons, and terraced plazas.
   - Canonical Studio biome presets (`sanctuary`, `harbor`, `metro`, `citadel`, `valley`, `skyisland`) paired with clean natural-English UI labels.

2. **Structured Scene Graph (`src/scene_graph.rs`)**
   - Tools: `scene_graph_plan`, `scene_graph_audit` / `POST /api/projects/:id/scene-graph/{plan,audit}`
   - Persists `scene/scene_graph.json` and enforces:
     - Valid canonical biome preset
     - Hero landmark provenance (`hunyuan3d`, `polyhaven`, or `blender_session`)
     - Unobstructed `>= 35`-stud sightline from `spawn_origin` to `hero_focal_landmark`
     - Zero pairwise AABB overlaps across scene nodes
     - `pbr_required: true` on architectural structures

3. **9-Department Phased Swarm (`src/swarm_default.rs`, `src/teamwork.rs`)**
   - Roles: `director` -> Phase 2 `architect` -> Phase 3 `sculptor` & `artisan` -> Phase 4 `lookdev`, `engineer`, `juice`, `economist` -> Phase 5 `critic`.
   - `OwnershipBrief.depends_on` is fail-closed in `BoardEvent::Claim` until every upstream brief reaches `BriefStatus::Verified`.

4. **Visual Craft E2E & Side-by-Side Visual Compare (`src/e2e_prove.rs`, `src/teamwork.rs`)**
   - `e2e-prove` (`openro.e2e_prove.v2`) evaluates `craft_score` (`0..=100`), `craft_grade` (`S|A|B|C|F`), targeted `critic_bounces`, and zero-tolerance fail codes (`WORLD.SPAWN_OBSTRUCTED`, `WORLD.FLAT_PLASTIC_SLAB`, `WORLD.LOW_PBR_FIDELITY`, `WORLD.BALD_MANNEQUIN_NPC`, `UI.STALE_OR_EMPTY_STATE`, `VFX.NO_LIVE_FEEL`).
   - `visual_compare_required: true` + `reference_paths` / `.openro/visual_refs/` drives side-by-side multimodal critique against AAA scale-hierarchy craft standards.
