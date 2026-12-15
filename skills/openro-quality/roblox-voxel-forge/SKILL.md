---
name: roblox-voxel-forge
description: Universal Blender stepped-voxel 3D workflow for Roblox at every scale — character accessories, props, buildings, kiosks, trees, mountains, and entire 100% voxel-only maps. Combines the 2-view reference -> Part Map -> single re-runnable Blender script -> multi-angle render-compare-fix loop -> single-atlas bake workflow (`scripts/voxel_forge_blender.py`). Use whenever building any 3D asset, landmark, prop, or world map for a voxel-style Roblox game.
---

# Roblox Voxel Forge (All Scales: Props to 100% Voxel Maps)

proposed(claude, 2026-12-14), following the owner quote in `roblox-cube`: environment and landscape work starts with Roblox Cube; keep this hand workflow for voxel accessories and hero pieces, and for any voxel terrain Cube does not get right.

owner(2026-12-12/2026-12-13): "Every 3d model in our games are supposed to be voxel by default" and "If you can make a single asset or character at that degree of quality, you can make an entire map and any scale of 3D models that you would want to, in the same style. So we really just need to nail the workflow, which should just be as simple as a skill. ... And then also make sure the entire map is built out with voxels only."

Read `../../../playbook/workflows/19-twinplayz-blender-model-method.md` alongside this skill. Backed by `scripts/voxel_forge_blender.py`.

## Stud-look props and map pieces: build them as parts (default)

owner(2026-12-14): "I think you can make the assets just procedurally generated in Blender using blocks or something, or even just built directly in Roblox". Tested that day on a stall, a tree and a cliff from his Snipe for Animals frames: blocks placed as Roblox parts matched best. A Blender build of the same blocks looks the same but needs a mesh upload and moderation per piece, and Cube came out rounded on two of three.

1. Get the shape from a reference. A real frame, or one image-tool sheet: "Reference sheet on a plain white background: <piece>, front, side and three-quarter views, built from stepped square blocks with a raised square stud on every face, flat bright colours, no rounded shapes."
2. Write the piece as a block list `[x, y, z, w, h, d, "#hex", "s"]` and build it with `StudBlocks.luau` (this folder, with `stud_face.png`). No upload except the one stud picture.
3. `python3 scripts/bar_check.py <reference crop> <your capture> -o report.png --grade`, fix the gaps, run it again.
4. What makes it read right: two clearly different shades in a checker on grass and dirt, grass hanging in uneven 1 to 3 block drips, stepped awnings and crowns, neon bulbs and a dashed neon ring, and a scene around the piece. A prop on an empty sky never matches.

The Blender mesh route below is for pieces that must be one MeshPart (many copies, or small curved detail).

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
3. **Stepped-Wedge Silhouette & 3-Tone Top-Edge Craft (from `fwjelaa-vault` voxel craft audits):**
   - **No Crate Bodies or Stacked Horizontal Slices:** Sculpt stepped wedges (deep chest narrowing to waist -> widening into haunches/bases, overlapping armor/roof plates, wrap-around shells with recessed openings, real joint/eave steps — never flat monotone boxes).
   - **Three Tones + Top-Edge Highlights Only:** Main body tone + darker depth shade + lighter highlights **strictly on top edges** (framing all 4 edges reads like a noisy circuit board), plus **one glow accent** over a darker surface so Neon eyes/cores/lanterns pop. Pale/white assets MUST add cool shadow tint (lilac/ice-blue) under overhangs so they never flatten into white blocks.
   - **Mix Silhouettes Across Tiers & Lock After 2–3 Targeted Rounds:** Keep every tier/zone silhouette distinct (rarest tier gets the boldest shape) and fix 2–5 specific issues per pass while explicitly keeping what already works.
4. **Mandatory Multi-Angle Render-Compare-Fix Loop (2–4 Passes):**
   - Call `render_contact_sheet(obj, out_png)` OR grade exported `.obj` batches / hub dioramas via headless Blender 5.3 using `scripts/blender_scene_grader.py`:
     ```bash
     python3 /home/cayleb/Work/projects/open-ro/scripts/blender_scene_grader.py grade \
         --inputs path/to/objs/ --out-dir verify/blender_sheets/ --diorama verify/diorama.png --json
     ```
     Produces labeled 4-angle studio sheets (`FRONT`, `3/4 HERO`, `SIDE`, `TOP`) with 3-point lighting + ground shadows and fails non-zero on non-watertight edges (`nm > 0` or `bd > 0`), over-budget triangles, or degenerate proportions.
   - Open every rendered contact sheet directly and fix top visual issues in strict order: **proportions -> silhouette/steps -> palette contrast** before exporting to the game.
5. **Roblox Engine Export, Material Pitfalls & `EditableMesh` Safety:**
   - Export `.fbx` / `.glb` / `.obj` (`1 stud = 0.28m` or `1 BU = 1 stud` matching pipeline, ground-center origin so `PivotTo` sits flush on the floor). Set `Part.Color = Color3.new(1, 1, 1)` under textured `MaterialVariant`s (default grey darkens baked maps ~36%), reuse shared `MeshId`s for GPU instancing (never Unions for repeated props), and use `SurfaceAppearance.AlphaMode = Transparency` for alpha-cutout textures.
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

## Blockbench / Hytale Textured-Rig Bosses & Guaranteed `Motor6D.C0` Rigging (`steal-and-smith` Bar)

Axis-aligned micro-voxel grids read like stiff Lego statues, and pure multi-block wings look clunky. Viral Roblox bosses (*Steal a Brainrot*, *Melt & Steal an Egg*, Hytale / Blockbench-style rigs) achieve crisp silhouette + rich surface detail using clean `22–44`-part cuboid skeletons paired with hand/ChatGPT pixel-art textures and double-sided alpha-cutout cards:

1. **Sleek Cuboid Skeletons (`22–44` Parts) + `.bbmodel` Export:** Build articulated cuboid hierarchies (`OriginRoot`, `HumanoidRootPart`, `BodyHighlightGroup`, torso/neck/head/jaw/limbs/tail/weapon bones rotated via `CFrame.new(pivot) * CFrame.new(cx, cy, cz) * CFrame.Angles(rx, ry, rz)`) and emit Blockbench `.bbmodel` files alongside the Luau/Blender rig script (`tools/build_boss_rigs.py`). Open-source MIT tools adopted/compatible for editing & rendering `.bbmodel`: `sosadly/blockbench-mcp` (MIT) and `gandous/blender_bbmodel` (MIT).
2. **Pixel-Art Surfaces + Double-Sided Alpha-Cutout Wing/Halo Cards:** Texture armor, faces, snouts, cuffs, fur, and scales using crisp `32x32` / `64x64 -> 256x256` nearest-neighbor PNGs (`assets/meshes/boss_tex/`, staged recursively with `rglob("*.png")` in `stage_studio_assets.py`). Render intricate feathered wings, dragon wing membranes, and glowing halos as razor-thin (`0.05`-stud) `Transparency = 1`, `CastShadow = false` `Part` cards carrying matching `Front` + `Back` `Decal`s.
3. **`BodyHighlightGroup` Outline Isolation (Zero Wing Rectangles):** Parent opaque body cuboids inside `BodyHighlightGroup`, and target client `Highlight` (`BossOutline`, `FillTransparency = 1`, `OutlineColor = (16, 16, 24)`, `DepthMode = Occluded`) on `BodyHighlightGroup` ONLY — NEVER on transparent `card` parts, otherwise Roblox draws ugly rectangular outlines around alpha-cutout wing planes. Check an all-black cutout silhouette render (`FRONT`, `3/4`, `SIDE`, `BLACK SILHOUETTE`) before wiring in Studio.
4. **Anchored-Root `Motor6D.C0` 60fps Animation + Live Looping `.gif` Proof:** On spawned bosses whose root (`OriginRoot`) is `Anchored = true` and moved via server `PivotTo`, attach `AnimationController` + `Animator`, cache `baseC0[motor] = motor.C0` once on rig bind, apply pose deltas directly via **`motor.C0 = baseC0[motor] * applied`** (`motor.Transform = CFrame.identity`), prove joint displacement (`>= 0.4` studs via `BOSS_RIG_AUDIT`) in live Studio captures, and convert every Studio animation proof MP4 to a crisp **two-pass looping `.gif`** (`ffmpeg` `palettegen=max_colors=256:stats_mode=diff` + `paletteuse=dither=bayer:bayer_scale=3`, `fps=16,scale=720:-1:flags=lanczos`) rather than showing static screenshots alone.
