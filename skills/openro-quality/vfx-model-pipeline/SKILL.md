---
name: vfx-model-pipeline
description: Make VFX and 3D models look like the best Roblox AI tools (ForgeGUI, Roblox Assistant). Image-generated effect textures, layered emitters, image-to-3D within triangle budgets, and a look-and-fix loop. Read before any VFX flipbook, glow, aura, impact or model task.
---

# VFX and model pipeline

> Tool names here such as `studio_stage_content`, `asset_forge_*`, `terrain_sculpt`, `world_kit` or `/api/...` belong to the parked desktop app and are not available. Build with the current skills (`roblox-voxel-forge`, `object-modeling`, `roblox-cube`) and verify with `scripts/factory.py gate <game> --full`, `scripts/verify_captures.py check` and `scripts/player_panel.py run <game>`.

What top tools do differently is workflow, not magic: generated textures from references, many stacked layers, and a screenshot-and-fix loop. Copy the method, never their assets.

## VFX

0. **Character auras:** from one sentence with [`aura/AuraWords.luau` and `aura/AuraKit.luau`](aura/); method and judge step in [workflow 46](../../../playbook/workflows/46-character-auras.md).

1. **Baseline: draw each effect in code as layered white flipbooks.** owner(2026-12-14: "this is a super solid vfx method to take aswell, def should be the baseline default") https://youtu.be/7VQpF5ERE0M
   - `python3 scripts/vfx_flipbook.py build <game>/art/vfx` writes slash, burst, ring and puff, each as `glow`, `rim`, `body`, `core` 4x4 sheets. White on purpose: the game tints them, so one drawing serves every colour. Add new shapes as functions there. `preview <dir> color=#4FC3FF` stacks and tints them for a look.
   - Play them with `FlipbookVfx.luau` (this folder). The sheets are already uploaded (`sheets.json`, `FlipbookVfx.SHEETS`), so no game uploads them again.
     - A hit: `impact(position, color, {size=, life=, floor=, shake=})` is the burst, ground ring, dust, sparks, light and camera shake together. Use it for every hit, pull, level-up and win.
     - One shape: `play(FlipbookVfx.SHEETS.slash, cframe, color, {size=, life=, flat=})`.
     - Filmed in a play test on 14 Dec 2026: whole on the floor. To stay out of the floor, upright drawings sit toward the camera, so they also cover anything up to about their size nearer the camera; use a smaller size where a player must stay in front. New uploads show blank for a minute while Roblox processes them.
     - A new shape: draw it, content-check it, upload it once to ResonanceGames and add its ids.
   - Shape rules: thick head and long thin tail, no symmetry, ends taper to points, torn along the direction of travel, nothing within 4 px of a frame edge. Red is for glow, flame or smoke only, never drops.
   - An image generator alone gives one flat picture with one colour and no timing. Use it for reference art, not for the sheet.
   - Craft for the big ones (YorusDevs, https://youtu.be/8SPHFJUQk1s and his `stylized-niagara-vfx` skill): concept art for charge, attack and impact; check from behind the player; the floor reacts and the dust outlasts the streaks; lay the concept art at half opacity over the matching frame and fix what differs; flash, cloud and ground each get their own timing.
2. **Stack 4 to 8 layers** (see `game-feel-juice`): core flash, shockwave ring (Beam or flat Part), sparks, soft smoke or glow flipbook, light (PointLight pulse), screen shake, sound. Use `ColorSequence` with 3+ keys, `NumberSequence` that grows then fades, `LightEmission` 0.6 to 1, `Rate` bursts via `Emit`, never constant spam.
3. **Compare before calling done.** Capture the effect in Studio and run `python3 scripts/bar_check.py <reference clip or frames> <yours> -o report.png --grade`. It has no taste check of its own, so the gaps it and the fresh grader list are the next round of work.
4. **Look-and-fix loop.** Trigger the effect in play, take a screenshot at 0.1s, 0.3s and 0.8s, compare with the reference, list the gaps (too flat, too small, no glow, wrong colour), fix, repeat. Done means the gaps are small, not one pass.
5. **Budget.** Mobile: under 150 live particles per effect, flipbook 1024x1024, reuse emitters.
6. No blood, gore or substances in any texture (content-safety gate applies).

## Roblox particle beta: Detail, Warp, Alpha Erosion, ParticleEmitter2D (Dec 2026)

Sources: Roblox's DevForum post "[Studio Beta] ParticleEmitter Secondary Detail Texture, Warp, and Alpha Erosion Effects" (Dec 4 2026, property names and render-path note), Roblox's "2D particle emitters" docs page (UI Particles beta), and the YouTube video "Roblox made VFX way better" (Magic, Dec 9 2026).

What it is: three layers on `ParticleEmitter` and the new UI `ParticleEmitter2D` (parent: any GuiObject, flipbooks supported).
- **Detail** (`DetailEnabled`, `DetailContent`, `DetailSize`, `DetailScrollSpeedX/Y`, ...): a second texture scrolled over the base, so plain smoke or an aura looks alive without a flipbook.
- **Warp** (`WarpEnabled`, `WarpContent`, `BaseWarpStrength`, `DetailWarpStrength`, `WarpSize`, ...): UV distortion from a red/green flow texture (any tileable normal map works); turns a clump of fire into hand-drawn-looking flame, water or heat shimmer.
- **Alpha Erosion** (`AlphaErosion`, a NumberSequence): soft edges dissolve first, so smoke and splashes dry up instead of fading flat.

**Status: Studio only.** Roblox's post says live players get the plain particle, as if the new properties were never set. `ParticleEmitter2D` is listed as beta in Roblox's docs and is reported as not usable in live games yet; test a publish before relying on it. Roblox has given no date for either. So:
1. Nothing that ships may depend on it. The base texture, flipbook and curves must look finished with the beta off. Grade both ways in Studio (beta on and off); the beta-off capture is what players see.
2. `scripts/luau_slop_audit.py` flags every use (`beta_only_apis`). A flagged emitter is fine only if its beta-off look passed.
3. Keep Detail and Warp disabled on emitters that do not use them; Roblox's post says emitters without them stay on the cheaper legacy render path.

Where it goes once Roblox ships it live (prototype now, switch on then):
- **Pixel-art card games (ACL):** never on character sprites or pixel effects drawn frame by frame. Warp and erosion smear crisp pixels and binary alpha, which breaks the pixel rules. Use them only on non-pixel layers: arena atmosphere (fog, heat haze, water caustics), summon and portal backdrops, card-rarity auras, lobby fire. Show the result side by side with the pixel version before keeping it.
- **UI effects:** `ParticleEmitter2D` gives real burst particles on ScreenGui battles and menus (summon pops, level-ups, coin bursts) where we now fake them with flipbook ImageLabels. Same mobile budget as 3D particles.
- **3D games (voxel, Hunyuan3D models):** smoke with Detail, flames and magic with Warp, dissolves on defeat with Alpha Erosion. Fewer flipbook sheets to generate.

## Models

For the reference, mesh, labeled UV and texture repair workflow, load `reference-to-roblox-model`. For these two game projects, the project preset's Pinterest requirement applies to every generated visual.

1. Blocky props and pets: `forma-modeling`. Detailed characters and props: image-to-3D (`asset_forge_autoproduce` with Tripo), from a generated reference image, one reference per model.
2. **Budget:** hard cap 10,000 triangles per MeshPart; aim 2,000 to 4,000 for repeated props, under 2,000 for background. Decimate instead of hand-retopo.
3. **Materials:** export PBR maps (color, normal, roughness, metalness) into a `SurfaceAppearance`.
4. **Blender in the loop:** `blender_session_exec` / `blender_session_export` (Blender MCP) build, rig and export; then `mesh_generate` bakes the `.mesh`.
5. **Check by eye:** render the model in Studio from front, side and three-quarter views next to the reference, list gaps, fix, repeat.

## Lighting and post preset (realistic directional cast shadows + zero plastic glare)

Avoid washed-out ambient light, missing ground shadows, glossy plastic glare, and eye-straining neon bloom. Keep ONE script that owns `Lighting` + post-processing on `Technology = Enum.Technology.Future`, with directional afternoon shadows (`ClockTime = 16.35`, `GlobalShadows = true`, cool lavender shadow fill so shadows stay rich and readable), matte specular (`EnvironmentSpecularScale <= 0.16`), and high selective bloom threshold (`>= 1.85`):

```lua
local L = game:GetService("Lighting")
L.ClockTime = 16.35
L.GeographicLatitude = 42
L.Brightness = 3.2
L.GlobalShadows = true
L.ShadowSoftness = 0.14
L.EnvironmentDiffuseScale = 0.42
L.EnvironmentSpecularScale = 0.12
L.Ambient = Color3.fromRGB(36, 34, 52)
L.OutdoorAmbient = Color3.fromRGB(62, 60, 88)
L.ColorShift_Top = Color3.fromRGB(255, 240, 214)
L.ColorShift_Bottom = Color3.fromRGB(64, 58, 92)

local function fx(class, name, props)
	local e = L:FindFirstChild(name) or Instance.new(class)
	e.Name = name
	for k, v in props do e[k] = v end
	e.Parent = L
	return e
end
fx("Atmosphere", "OpenRoAtmo", {
	Density = 0.28, Offset = 0.22, Glare = 0.08, Haze = 0.85,
	Color = Color3.fromRGB(204, 212, 226), Decay = Color3.fromRGB(122, 118, 146),
})
fx("BloomEffect", "OpenRoBloom", {Intensity = 0.24, Size = 18, Threshold = 1.95})
fx("ColorCorrectionEffect", "OpenRoGrade", {
	Saturation = -0.06, Contrast = 0.12, Brightness = -0.02, TintColor = Color3.fromRGB(250, 249, 255),
})
fx("SunRaysEffect", "OpenRoRays", {Intensity = 0.06, Spread = 0.55})
fx("DepthOfFieldEffect", "OpenRoDof", {FarIntensity = 0.06, FocusDistance = 45, InFocusRadius = 65, NearIntensity = 0})
```

For headless Seat 1/Seat 2 shadow verification, ensure Studio `GlobalSettings_13.xml` sets `QualityLevel = 16` and `EditQualityLevel = 16` (lower values like `12` drop real-time shadow cascades in offscreen captures).

## 19-Mask ChatGPT Sakuga Library + 1-to-1 Effect Mapping (`CHo5NpGquAQ`)

Do NOT draw VFX sheets with crude procedural Pillow math, and NEVER copy-paste the same slash/flame across torches, mining, forging, enchants, and weather. Generate the full 19-mask 2D hand-painted anime sakuga library on `#000000` black via `chatgpt-imagegen` (10 prompts in `python3 scripts/vfx_flipbook_forge.py --print-prompts`: 7 uniform-scale `1024x1024` `4x4` sheets + 3 `2x2` single sets = 19 `vfx_*.png` textures), and eliminate every legacy `textures/particles/*.dds` emitter:
```bash
python3 scripts/vfx_flipbook_forge.py --raw-dir <raw_dir> --out-dir <game>/assets/meshes/vfx_tex --preview <raw_dir>/VFX_SAKUGA_SHEETS_PREVIEW.png
```
Map distinct silhouettes 1-to-1: torches (`vfx_torch_flame_4x4`), mining (`vfx_slash_4x4` + `vfx_rock_debris`), forging/anvil (`vfx_anvil_spark_burst` + `vfx_water_splash_4x4` quench), heavy boss slams (`vfx_ground_crack` + `vfx_ring_4x4`), enchants (`vfx_arcane_glint` + `vfx_crystal_shard` + `vfx_frost_flake`), void/fuse portals (`vfx_void_rift_4x4`), biomes (`vfx_leaf_petal`, `vfx_crystal_shard`, `vfx_frost_flake`, `vfx_lightning_4x4`, `vfx_solar_halo`). Preload all `vfx_*.png` assets with `ContentProvider:PreloadAsync` on startup, keep `USE_LOCAL_STUDIO_ASSETS` (`RunService:IsStudio() and game.PlaceId == 0`) in `AssetIds.resolve`, and stack layers so VFX pop cleanly in bright daylight:
1. **Ink Silhouette Backing:** `LightEmission = 0`, `LightInfluence = 0`, `Color = Color3.fromRGB(14, 10, 24)`, `ZOffset = -0.25`, `HOLD_FADE` transparency (`0 -> 0 @ 0.65 -> 1 @ 1`).
2. **Semi-Additive Saturated Body:** `LightEmission = 0.42..0.45`, `LightInfluence = 0`, `Brightness = 5.0..5.6`, `Color = Theme -> White`, `ZOffset = 0.25..0.35`, `HOLD_FADE` (pure `LightEmission = 1` alone washes out on daylight floors).
3. **Dual-Plane Rings & Eye-Level Slashes:** Pair a flat ground shockwave (`VelocityPerpendicular`, `Top`) with a `FacingCamera` shockwave (`CameraRingShock`) and `FacingCamera` slashes (`SlashFlipbook`, `WeaponSlashCore`) so combat reads from third-person camera angles.
4. **High-Drag Sparks + Smoke Outlast:** `VelocityParallel` `vfx_spark_streak` (`Speed = 22..52`, `Drag = 4.5`, `Spread = 80,80`) plus cel-shaded `vfx_smoke_puff` drifting `0.75..1.15s` past impact.
5. **Boss/Enchant Auras Above Floor:** Attach rising `vfx_flame_wisp_4x4` / `vfx_lightning_4x4` (`Loop`) + dark ink backing onto an elevated attachment (`BossAuraAtt` at `Y ~ 4.2`, never buried inside torso at `Y = 0`; avoid unprompted spinning ground summoning circles).
6. **Live Visual Proof Gate:** Verify shadows, terrain composition, AND distinct effects in Seat 1 (`QualityLevel = 16`) with both a daylight landscape PNG (`realistic_shader_landscape.png`) and a live looping `.gif` + 4-panel peak frame sheet showing distinct impact, enchant, roar, and rebirth silhouettes firing.

## Asset contract
Generate or reuse, prepare, publish, install through the Studio MCP, verify the saved Edit-mode result, record the asset id. Use stable request ids and never auto-retry an unknown outcome. Paid asset tools (ForgeGUI, RoPilot) are only used with the user's yes.
