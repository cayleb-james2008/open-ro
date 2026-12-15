---
name: vfx-model-pipeline
description: Make VFX and 3D models look like the best Roblox AI tools (ForgeGUI, Roblox Assistant). Image-generated effect textures, layered emitters, image-to-3D within triangle budgets, and a look-and-fix loop. Read before any VFX flipbook, glow, aura, impact or model task.
---

# VFX and model pipeline

What top tools do differently is workflow, not magic: generated textures from references, many stacked layers, and a screenshot-and-fix loop. Copy the method, never their assets.

## VFX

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

## Lighting and post preset (do this first, cheapest win)

Glow in the best clips mostly comes from one shared post stack, not the particles. Keep ONE script that owns Lighting effects (no duplicate effects), on top of the sunlit defaults in `world-craft-bar`:

```lua
local L = game:GetService("Lighting")
local function fx(class, name, props)
	local e = L:FindFirstChild(name) or Instance.new(class)
	e.Name = name
	for k, v in props do e[k] = v end
	e.Parent = L
	return e
end
fx("BloomEffect", "OpenRoBloom", {Intensity = 0.72, Size = 26, Threshold = 0.90})
fx("ColorCorrectionEffect", "OpenRoGrade", {Saturation = 0.20, Contrast = 0.16, Brightness = 0.03})
fx("SunRaysEffect", "OpenRoRays", {Intensity = 0.20, Spread = 0.72})
-- Golden-hour sun angle & biome tween: ClockTime = 16.2, Ambient = (78,92,128), ColorShift_Top + Atmosphere Density/Color/Decay tweened per zone!
```

## TerKungTH Multi-Layer Flipbook + Aura Standard (`CHo5NpGquAQ`)

When static ambient sparkles read weak or combat hits feel flat, generate crisp white RGBA masks via `python3 scripts/vfx_flipbook_forge.py --out-dir <game>/assets/meshes/vfx_tex` (`vfx_slash_4x4`, `vfx_ring_4x4`, `vfx_flame_wisp_4x4`, `vfx_lightning_4x4`, `vfx_spark_streak`, `vfx_star_flare`, `vfx_rune_circle`, `vfx_dust_mote`) and stack:
1. **Black Contrast Backing:** `LightEmission = 0`, `LightInfluence = 0`, `Color = Black`, `ZOffset = -0.2`, `FlipbookLayout = Grid4x4` behind the glowing layer so bright hits pop against bright floors/sky.
2. **Hot Glowing Core:** `LightEmission = 1`, `LightInfluence = 0`, `Brightness = 10`, `Color = White -> Theme`, `ZOffset = 0.2`.
3. **Flat Ground Rings/Slashes:** `Orientation = Enum.ParticleOrientation.VelocityPerpendicular`, `EmissionDirection = Enum.NormalId.Top`, `Speed = 0.001`, `FlipbookMode = OneShot` (`RotSpeed` for slashes & spinning ground sigils).
4. **High-Drag Sparks:** `Orientation = Enum.ParticleOrientation.VelocityParallel`, `Speed = 20..52`, `Drag = 4.5`, `SpreadAngle = Vector2.new(80, 80)`.
5. **Continuous Hero/Boss/Stand Auras:** Always attach rising `vfx_flame_wisp_4x4` (`Loop`) + bright sparks + dark backing on bosses and high-rarity/enchanted items so worlds feel alive rather than bare plastic (avoid spinning ground summoning circles unless a fantasy spell explicitly calls for one).

Check: the effect must read as glowing in a screenshot at 0.1s, with bloom pulse and no washed-out screen.

## Asset contract
Generate or reuse, prepare, publish, install through the Studio MCP, verify the saved Edit-mode result, record the asset id. Use stable request ids and never auto-retry an unknown outcome. Paid asset tools (ForgeGUI, RoPilot) are only used with the user's yes.
