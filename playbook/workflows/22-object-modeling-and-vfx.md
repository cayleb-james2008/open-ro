---
type: workflow
status: active
updated: 2026-12-13
---

# Stylized 3D Object Modeling & High-Craft Roblox VFX

Skills: `object-modeling`, `roblox-voxel-forge`, `vfx-model-pipeline`, `game-feel-juice`, `world-craft-bar`, `roblox-craft-bar`.
Tools: `scripts/voxel_forge_blender.py`, `scripts/map_quality_audit.py`, `scripts/anim_filmstrip_check.py`.

owner(2026-12-13): *"if we can create models at the quality i was seeing in his video, im 100% sure we can get that quality with our games: https://youtu.be/wohB9WahBe0 ... https://github.com/arthur-pedro/blender-object-bundle ... Mind you getting better at vfx and such is gonna need research/i figured the discord server that was disected and added to the vault would have info on everything needed for high quality roblox game dev."*

---

## Part A: `object-modeling` Adapted for Stepped-Voxel & Low-Poly Roblox Landmarks

Open-Ro vendors Arthur Pedro's MIT-licensed `skills/openro-quality/object-modeling/` (`rings.py`, `measure.py`, `workshop.py`, `buried.py`, `architecture.py`, globally linked at `~/.agents/skills/object-modeling`). Pair it directly with `skills/openro-quality/roblox-voxel-forge/` (`scripts/voxel_forge_blender.py`) for standout hub buildings, shop kiosks, shrines, pens, bridges, and gateway arches:

1. **Measure First, Never Eyeball (`measure.py`):** Lock the reference (`M.import_reference` or 3-view turnaround sheet), measure exact heights and section widths (`M.bounds`, `M.floors`, `M.sections`, `M.compare`), and keep ALL dimensions at the top of one re-runnable Python generator script.
2. **Build Ring-by-Ring & Block-by-Block (`rings.py` + `workshop.py`):**
   - **Thicken thin trim 2–3×** (pillars, roof eaves, sign brackets, fence rails, window frames) so silhouettes read crisply from Roblox's third-person camera.
   - **Halve tiny repetitive counts** (fewer, bolder slats, ribs, and awning stripes — zero noisy toothpick grids).
   - **Single sharp chamfer on front edges** (8 vertices per rectangle; zero smooth subdivision or high-segment bevel modifiers).
   - **Inlaid recesses with straight 90° walls (`R.recess`)** for shop windows, shrine doors, and board bezels.
   - **Subtle organic lean & wall flare (~2% of height)** (`w.lean`, `R.bend`, two-floor `PROFILE` flaring gently from plinth to eave — no mid-wall waist cut) so kiosks, torii gates, and pavilions feel hand-crafted rather than rigid CAD boxes.
   - **Light curved roofs (`plate_roof` + `bend_roof`)** instead of heavy tile-by-tile meshes: one bent slab per slope + a few loose protruding stepped plates + 2–3 bold ridge caps, keeping common buildings `3,000–6,000` tris and hero landmarks `<= 10,000` tris.
3. **Cull Hidden Triangles Before Bake/Export (`buried.remove`):** Run `buried.remove(obj)` to delete faces completely buried inside solid blocks before Smart UV Project / Cycles brick-stud bake (`roblox-voxel-forge`), cutting triangle count and giving visible faces more atlas resolution.
4. **Roblox Hub Composition Standard:** Every landmark faces cleanly toward the player sightline (never backwards!), sits grounded on two-tone meadow turf or carved stone paths, carries a glowing step-on trigger pad + bold overhead sign + live animated shopkeeper NPC, and preserves 100% voxel/low-poly visual cohesion (`scripts/map_quality_audit.py`).

---

## Part B: SOTA Roblox VFX Stack (3-Tier Choreography)

Distilled from `skills/openro-quality/vfx-model-pipeline/SKILL.md`, `game-feel-juice/SKILL.md`, and `kels-vault` community audits (remember `kels-vault`: custom portal/biome VFX attract players into every station, reference videos beat text-only descriptions, and never ship epilepsy-risk rapid full-screen color strobes):

Every signature action — **Seal Throw & Impact**, **Card-Flip & `[1 in ___]` Capsule/Egg Escalation**, **Space Launch & Orbital Ring Breakthrough**, **Combat Slash/Beam & Ultimate**, and **Hub Portal/Weather Events** — MUST layer **3 temporal beats**:

> **Beat 1: Anticipation (0.12–0.35s)** -> **Beat 2: Impact Burst (0.08–0.20s)** -> **Beat 3: Lingering Trail / Aftershock (0.40–1.20s)**

### The 4 Core Roblox VFX Pillars

1. **Emissive Additive Particles (`ParticleEmitter`):**
   - Set `LightEmission = 1` and `LightInfluence = 0` on energy/spark/aura emitters so glows stay vivid under any lighting or weather preset.
   - Use **tapered `NumberSequence` curves** on BOTH `Size` (pop in fast -> peak -> taper smoothly to `0`) and `Transparency` (`0 -> 0.15 -> 1`, never hard pop-out).
   - Enable **velocity-stretched sparks (`Orientation = Enum.ParticleOrientation.VelocityParallel` + positive `Squash` `NumberSequence`)** for anime speed sparks, rain streaks, and shatter shards.
   - Use `FlipbookLayout` (`Grid4x4` / `Grid2x2`) on image-generated smoke/flame/slash sheets (`1024x1024` max), firing bursts via `:Emit(n)` rather than constant spam, and cap mobile live particles `<= 150` per effect.
   - *(Studio Beta note: keep `Detail`/`Warp`/`AlphaErosion` optional; base texture + curves MUST look complete with beta OFF).*

2. **Layered Animated `Beam`s & Weapon/Mount `Trail` Ribbons:**
   - Never rely on a single flat neon bar for energy beams or launch jets. Stack **2 concentric `Beam`s** between attachments:
     - **Outer Aura Beam:** wider (`Width0/Width1`), saturated accent color, `LightEmission = 1`, scrolling noise/energy `Texture` via `TextureSpeed = 2.0..4.5`, soft tapered `Transparency`.
     - **Inner Hot Core Beam:** `~40%` width, near-white hot core (`Color3.fromRGB(255, 252, 240)`), crisp rapid scroll (`TextureSpeed = 5.0..8.0`).
   - Attach dual-edge **`Trail` ribbons** (`LightEmission = 1`, `Lifetime = 0.25..0.55`, `WidthScale` tapering `1 -> 0`) onto flying mounts, thrown seals, weapon tips, and boss strikes so motion reads clearly in single screenshots and 6-frame filmstrips.

3. **Expanding & Twisting 3D Neon Shockwave Rings / Energy Domes:**
   - On every ground slam, launch ignition, orbital ring pass, seal capture impact, and `[1 in ___]` capsule/egg tier breakthrough, spawn a **3D Shockwave Ring** (stepped-voxel ring or thin neon torus/cylinder) + **Energy Dome** (`Material = Enum.Material.Neon` / `ForceField`) tweened via `TweenService` (`Quad`/`Exponential` `Out`): rapidly expand `Size` (`0.2x -> 2.8x`), rotate `CFrame.Angles(0, spin, 0)` while fading `Transparency` (`0.1 -> 1.0`), paired with a transient `PointLight` pulse (`Brightness` spike -> `0`).

4. **Damped Camera Trauma Shake + FOV Kick + Bloom Flash:**
   - **Damped Trauma Shake:** Accumulate scalar `trauma` (`0..1`) on impacts, dice/card flips, and capsule cracks; on `RunService.RenderStepped`, decay `trauma = math.max(0, trauma - dt * decayRate)` and apply smooth `shake = trauma * trauma` micro-offset/roll (`<= 0.45 studs`, `<= 1.8°`) so hits feel weighty without nausea.
   - **Subtle FOV Kick:** On launch ignition, Ultimate cast, or Legendary+ breakthrough, tween `CurrentCamera.FieldOfView` smoothly (`70 -> 76 -> 70`, `0.12s` out / `0.35s` back) to amplify speed and scale.
   - **Controlled Post-Process Flash:** Pulse the single shared `Lighting.BloomEffect.Intensity` (`0.6 -> 1.35 -> 0.6` over `0.08s` / `0.35s`) and subtle `ColorCorrectionEffect.Brightness`/`TintColor` on Rare+ / Mythic / Secret / Ult breakthroughs — never harsh rapid flashing strobes.

---

## Verification Checklist
- Visually verify every 3D landmark via 3-view Blender renders (`M.render` / `voxel_forge_blender.py`) AND live Studio captures (`scripts/map_quality_audit.py`).
- Visually verify every VFX sequence across 6-frame motion filmstrips (`scripts/anim_filmstrip_check.py check --min-motion-delta 0.35`) proving clear Anticipation -> Impact -> Aftershock progression at `0.1s`, `0.3s`, and `0.8s`.
