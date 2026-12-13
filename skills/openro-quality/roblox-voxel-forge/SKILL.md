---
name: roblox-voxel-forge
description: Universal Blender stepped-voxel 3D workflow for Roblox at every scale — character accessories, props, buildings, kiosks, trees, mountains, and entire 100% voxel-only maps. Combines the 2-view reference -> Part Map -> single re-runnable Blender script -> multi-angle render-compare-fix loop -> single-atlas bake workflow (`scripts/voxel_forge_blender.py`). Use whenever building any 3D asset, landmark, prop, or world map for a voxel-style Roblox game.
---

# Roblox Voxel Forge (All Scales: Props to 100% Voxel Maps)

owner(2026-12-12/2026-12-13): "Every 3d model in our games are supposed to be voxel by default" and "If you can make a single asset or character at that degree of quality, you can make an entire map and any scale of 3D models that you would want to, in the same style. So we really just need to nail the workflow, which should just be as simple as a skill. ... And then also make sure the entire map is built out with voxels only."

Read `../../../playbook/workflows/19-twinplayz-blender-model-method.md` alongside this skill. Backed by `scripts/voxel_forge_blender.py`.

## Scale Tiers (`scripts/voxel_forge_blender.py`)

| Tier | Default Voxel Pitch (`VOX`) | Triangle Budget | Texture Bake | Use For |
|---|---|---|---|---|
| `accessory` | `0.08` | `<= 1,600` | `256x256` | Hats, hair, capes, wings, backpacks, held seals |
| `prop` | `0.09` | `<= 2,000` | `512x512` | Weapons, weights, boosters, lanterns, chests, crates, NPC props |
| `building` | `0.35` | `<= 4,000` | `512x512` | Shop booths, shrines, arches, torii gates, altars, fountains, voxel trees |
| `map` | `1.00` | `<= 6,500` | `1024x1024` | Cliffs, mountains, temples, monuments, sky islands, canyon arenas |

## End-to-End Pipeline (Every Asset & World Zone)

1. **2-View Clean Reference (when starting a new silhouette):** Generate or inspect a front + 3/4 side turnaround on a flat pale backdrop (`#C5EBD0`), ignore text labels/badges, and write a Part Map (`Base`, `Body`, `Roof`, `Trim`, `Glow`) with explicit hex palette before writing geometry.
2. **Manifold Stepped-Voxel Script (Re-Runnable Single Script):**
   - Build voxel occupancy grids using `make_grid()` + `paint_grid()` (`fix_diagonal_contacts()` eliminates kissing corners so every exported mesh is 100% manifold: `non_manifold_edges == 0`, `boundary_edges == 0`).
   - Keep `Shade Flat`; use crisp `TileUV` + `AO` + directional top-bottom form shading baked into ONE single material PNG (`Closest` interpolation, `View Transform = "Standard"`).
   - Optional micro-bevel (`--bevel 0.015`) or inverted-hull `Solidify` anime outline (`--outline`: `Offset = +1.0`, `Flip Normals = ON`, `Rim = OFF`, `Backface Culling = ON`).
3. **Mandatory Multi-Angle Render-Compare-Fix Loop (2-4 Passes):**
   - Call `render_contact_sheet(obj, out_png)` to render **Front, 3/4 Side, and Back 3/4** in one `Standard` color-managed sheet (`~2s` headless Cycles).
   - Open the contact sheet image directly and fix the top visual issues in strict order: **proportions -> silhouette/steps -> palette contrast** before exporting to the game.
4. **Roblox Engine Export & `EditableMesh` Safety:**
   - Export `.fbx` (`1 stud = 0.28m`, `+Z` forward, `+Y` up) OR emit strict Luau `Mesh_<name>.luau` geometry via `emit_luau_mesh_module()`.
   - When hydrating procedural voxel meshes at runtime in Roblox (`LocalMeshBuilder` / `LocalAccessoryBuilder`), build in temporary `unfixed = AssetService:CreateEditableMesh()`, bake compact read-only `fixed = AssetService:CreateEditableMeshAsync(Content.fromObject(unfixed), { FixedSize = true })`, immediately `unfixed:Destroy()`, create `MeshPart` from `fixed`, and cache `fixed` per template (`0` memory-budget leaks, never destroy `fixed` while `MeshPart`s depend on it).

## 100% Voxel-Only Map Rule (Non-Negotiable)

When building a voxel-style Roblox world or arena, **the entire map is voxel-only** (`0` exceptions):
- **BANNED in voxel maps:** `WedgePart`, `CornerWedgePart`, `Enum.PartType.Ball`, `Enum.PartType.Cylinder`, smooth un-stepped slopes, and organic noisy terrain materials (`WoodPlanks`, `Cobblestone`, `Marble`, `Granite`, `Slate`, `Brick`, `Grass`, `Sand`, `Pebble`, `Ground`).
- **REQUIRED in voxel maps:**
  - Ground, cliffs, stairs, mountains, caves, beaches, sky islands, pens, signs, and plazas MUST be stepped orthogonal `Block` parts (`SmoothPlastic`, `TopSurface = Enum.SurfaceType.Studs` or subtle tonal checkerboard) or baked Blender stepped-voxel `MeshPart`s from this skill.
  - All hero booths, arches, shrines, trees, boulders, lamps, and monuments MUST be multi-tier stepped-voxel assemblies or Blender-baked stepped-voxel models — never 1-part colored slabs or wedge roofs.
- **Automated Gate:** Run:
  ```bash
  python3 /home/cayleb/Work/projects/open-ro/scripts/voxel_forge_blender.py --audit-luau game/src/Server/WorldBuilder.luau game/src/Shared/MapProps.luau
  ```
  Must exit `0` (`0 non-voxel violation(s)`) before submitting any world or map change.
