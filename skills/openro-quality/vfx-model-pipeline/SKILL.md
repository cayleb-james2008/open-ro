---
name: vfx-model-pipeline
description: Make VFX and 3D models look like the best Roblox AI tools (ForgeGUI, Roblox Assistant). Image-generated effect textures, layered emitters, image-to-3D within triangle budgets, and a look-and-fix loop. Read before any VFX flipbook, glow, aura, impact or model task.
---

# VFX and model pipeline

What top tools do differently is workflow, not magic: generated textures from references, many stacked layers, and a screenshot-and-fix loop. Copy the method, never their assets.

## VFX

1. **Textures are image-generated, not drawn in code.** `vfx_flipbook_generate` without `source_image` (procedural) is only a placeholder. Pass `source_image` (project path of the generated sheet) to import it: it is resized to 1024, black becomes alpha, and an automatic review runs. For anything shipped, generate the sheet with `image_gen` (see `adapter_list`) using 1 to 3 reference images of effects from popular Roblox games plus the earlier accepted sheets of this game as style anchors. Ask for a 4x4 frame sheet on pure black with soft glow, hot white core, coloured falloff. Wording alone never holds a style.
2. **Stack 4 to 8 layers** (see `game-feel-juice`): core flash, shockwave ring (Beam or flat Part), sparks, soft smoke or glow flipbook, light (PointLight pulse), screen shake, sound. Use `ColorSequence` with 3+ keys, `NumberSequence` that grows then fades, `LightEmission` 0.6 to 1, `Rate` bursts via `Emit`, never constant spam.
3. **Automatic review.** Every flipbook returns `review.gaps` (blank, no hot core, static, clipped edges, no fade-out). An imported sheet with gaps is refused: regenerate with the gaps named and the earlier sheets attached.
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
fx("BloomEffect", "OpenRoBloom", {Intensity = 0.6, Size = 28, Threshold = 1.6})
fx("ColorCorrectionEffect", "OpenRoGrade", {Saturation = 0.12, Contrast = 0.08})
fx("SunRaysEffect", "OpenRoRays", {Intensity = 0.08, Spread = 0.6})
-- Hit moment: tween OpenRoBloom.Intensity to 1.4 for 0.08s, back over 0.4s.
```

Check: the effect must read as glowing in a screenshot at 0.1s, with bloom pulse and no washed-out screen.

## Asset contract
Generate or reuse, prepare, publish, install through the Studio MCP, verify the saved Edit-mode result, record the asset id. Use stable request ids and never auto-retry an unknown outcome. Paid asset tools (ForgeGUI, RoPilot) are only used with the user's yes.
