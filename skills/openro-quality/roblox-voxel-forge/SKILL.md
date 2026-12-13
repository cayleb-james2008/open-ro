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
| `accessory` | `0.05–0.08` (`28–48` span) | `<= 2,800` | `256x256` | Hats, hair, capes, anime wings/mounts, backpacks, held seals |
| `prop` | `0.06–0.10` (`28–52` span) | `<= 3,500` | `512x512` | Weapons, weights, flying mounts, shrines, lanterns, seals |
| `building` | `0.22–0.35` (`32–56` span) | `<= 5,500` | `1024x1024` | Shop kiosks, shrines, arches, torii gates, altars, fountains, voxel trees |
| `map` | `0.65–1.00` (`40+` span) | `<= 8,000` | `1024x1024` | Cliffs, carved shinobi monuments, temples, sky islands, canyon arenas |

## Full Articulated Voxel Anime Characters, Outlines & Vibrant Atmosphere (`scripts/build_voxel_anime_characters.py`)

owner(2026-12-13): *"We're not going to be doing the Roblox characters, we're just going to take it to full 3D block Blender characters for the creatures or for the anime characters, same way as the people do in the creatures for their games."* + *"stylized border outline on the character models"* + *"character models are too low polly, will need improvement/depth added so they can be more recognizable as characters"*

- **Player vs Collectible Units:** Keep the player avatar standard **Roblox R15**; build **ALL collectible anime characters/units 100% in Blender (`scripts/build_voxel_anime_characters.py`)** as 6-part sculpted articulated rigs (`Torso`, `Head`, `LeftArm`, `RightArm`, `LeftLeg`, `RightLeg` joined by `Motor6D` pivots `RootJoint`, `Neck`, `LeftShoulder`, `RightShoulder`, `LeftHip`, `RightHip` anchored at `HumanoidRootPart`, feet flush on ground) + smooth procedural `VoxelCharAnimator.luau` (`idle`, `walk`, `fly`, `celebrate`).
- **Sculpting Bar (`VOX = 0.088`, ~1,300–3,500 tris, 0 non-manifold edges):** Chamfered jaw/torso/limbs (`chamfer_corners_xy`), protruding layered 3D jackets/haori/armor/capes, sweeping diagonal anime hair cones (`beam()`), unmistakable held weapons/back gear, smooth face skin & crisp catchlight eyes paired with classic square-stud bricks on clothing/hair/weapons baked into ONE `1024x1024` atlas + `512x512` 4px-outlined 3/4 portrait (`Char_<Key>_thumb.png`) used across `My Units` & `Anime Index` cards.
- **Stylized Outlines (`OutlineManager.luau`) & *Snipe for Animals* Lighting Bar:** Maintain a priority pool of `<= 26` Roblox `Highlight` instances (`FillTransparency = 1`, `OutlineColor = (10,12,18)`, `DepthMode = Occluded`) on Player Avatar, Held Tool, Totems, Shopkeepers, Target/Reveal, Pen & closest Canyon units. Pair with sunlit `ClockTime = 13.8`, `BloomEffect (Intensity=0.55)`, `SunRaysEffect (Intensity=0.08)`, vibrant `ColorCorrectionEffect (Saturation=0.30, Contrast=0.12)`, azure `Atmosphere`, `Clouds` + drifting voxel sky clouds, Neon fairy bulbs, glowing dashed interaction rings, and subtle `stud_tile.png` transparency (`0.56`).

## End-to-End Pipeline (Every Asset & World Zone)

1. **Multi-Item ChatGPT Voxel Reference Sheet (or 2-View Turnaround):** For progression ladders (`6–9` seals, weapons, anime sky mounts, or anime map landmarks), generate a batched 3x2 / 3x3 stepped-voxel 3D turnaround sheet in `chatgpt-image-gen` on flat pale `#C5EBD0` where every tier is cooler and more intricate than the last and stays unmistakably tied to real anime motifs (never generic jetpacks or simple `12x12` blobs). Write a Part Map (`Base`, `Body`, `Roof`, `Trim`, `Glow`) with explicit hex palette before writing geometry.
2. **Manifold Stepped-Voxel Script + Classic Roblox Square-Stud Brick Print:**
   - Build voxel occupancy grids using `make_grid()` + `paint_grid()` (`fix_diagonal_contacts()` eliminates kissing corners so every exported mesh is 100% manifold: `non_manifold_edges == 0`, `boundary_edges == 0`).
   - Keep `Shade Flat`; bake the **classic Roblox square-stud brick print** (`_tile_image()` via `TileUV`, blend `0.90`) + `AO` + directional top-bottom form shading into ONE single material PNG (`Closest` interpolation, `View Transform = "Standard"`), using `1024x1024` for buildings/landmarks so every voxel face shows crisp classic brick studs up close.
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
- **REQUIRED in voxel maps (*Snipe for Animals* Bar):**
  - Ground, cliffs, stairs, mountains, caves, beaches, sky islands, pens, signs, and plazas MUST be stepped orthogonal `Block` parts (`SmoothPlastic`, crisp square-stud `stud_tile.png` surface overlay on all 6 faces + subtle tonal checkerboard) or baked Blender stepped-voxel `MeshPart`s from this skill.
  - Frame plazas and canyons with **multi-tiered stepped checkerboard hills** (never thin flat-topped cliff walls) with **irregular hanging studded grass overhangs** (`1–3` studs deep) over brown studded cliff walls, densely planted with varied studded trees (green oaks, pink/purple blossom trees, pines), studded boulders, and bushes.
  - Hero booths/shops MUST feature colorful **Neon string/fairy lights** across awnings, an R6 NPC shopkeeper behind the counter, visible 3D voxel wares on shelves behind them, and a **dashed glowing Neon ground interaction zone**. Training totems and special shrines add glowing Neon eyes/cores/rings + black `Highlight` outlines.
- **Automated Gate:** Run:
  ```bash
  python3 /home/cayleb/Work/projects/open-ro/scripts/voxel_forge_blender.py --audit-luau game/src/Server/WorldBuilder.luau game/src/Shared/MapProps.luau
  ```
  Must exit `0` (`0 non-voxel violation(s)`) before submitting any world or map change.
