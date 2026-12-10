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
