---
type: workflow
status: active
updated: 2026-12-16
---

# Stylized 3D Object Modeling & High-Craft Roblox VFX

Skills: `object-modeling`, `roblox-voxel-forge`, `vfx-model-pipeline`, `game-feel-juice`, `world-craft-bar`, `roblox-craft-bar`.
Tools: `scripts/voxel_forge_blender.py`, `scripts/game_ready.py`, `scripts/roblox_mesh_export.py`, `scripts/official_rig.py`, `scripts/blender_scene_grader.py`, `scripts/map_quality_audit.py`, `scripts/anim_filmstrip_check.py`.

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

## Part A2: Generated meshes and Blender to Roblox export

owner(2026-12-16): *"Also check this video out and see if the tool has anything we can takeaway and apply directly to our blender open to workflows"* (MifBlender, github.com/mifsopo1/mifblender; add-on MIT).

1. An image-to-3D mesh goes through `scripts/game_ready.py IN.glb OUT.glb TRIS` first: one clean shell, triangle budget, new UVs, colour re-baked. Blender's decimate on the raw mesh shreds it.
2. Export with `scripts/roblox_mesh_export.py`: 1 Blender unit is 1 stud, Blender front (-Y) is Roblox front, FBX_SCALE_UNITS with baked axes, textures embedded so one Open Cloud upload carries mesh and texture (MifBlender measured this in Studio; check the first upload of a new asset kind).
3. Colour brightness floor: `luminance()` under 0.08 mean linear reads near black in Roblox. Lighten the art, not the lighting.
4. Its MCP server is not installed: it adds cloud upload and credential modules, and our Blender tooling already covers the work.
5. Characters are rendered, fitted and exported on Roblox's own blocky base (`scripts/official_rig.py`), never a hand-built body (owner, 2026-12-16: *"im sure you can find the actual roblox character base model online instead of trying to hand craft it"*).

---

## Part B: SOTA Roblox VFX Stack (3-Tier Choreography & Blind-Review Rules)

Distilled from `skills/openro-quality/vfx-model-pipeline/SKILL.md`, `game-feel-juice/SKILL.md`, `~/Work/assets/kels-vault/reaudit-2026-12-12/REAUDIT.md`, and `~/Work/assets/fwjelaa-vault/` (CC BY 4.0, credit: fwjelaa vault — *VFX Readability and Value*, *Escalation and Grandeur Without Clutter*, *Replicating VFX*, *Collectible Pickup FX*):

Every signature action — **Seal Throw & Impact**, **Card-Flip & `[1 in ___]` Capsule/Egg Escalation**, **Space Launch & Orbital Ring Breakthrough**, **Combat Slash/Beam & Ultimate**, and **Hub Portal/Weather Events** — MUST layer **3 temporal beats**:

> **Beat 1: Anticipation (0.12–0.35s)** -> **Beat 2: Impact Burst (0.08–0.20s)** -> **Beat 3: Lingering Trail / Aftershock (0.40–1.20s)**

**Default textures (owner, 2026-12-14):** layered white 4x4 flipbooks drawn by `scripts/vfx_flipbook.py` and played by `skills/openro-quality/vfx-model-pipeline/FlipbookVfx.luau`. The method and its shape rules are rule 1 of `vfx-model-pipeline`.

### The 4 Core Roblox VFX Pillars

**An effect built from untextured solid parts (flat discs, boxes, ovals) is a placeholder, not VFX.** proposed(claude, 2026-12-14): Seal an Anime's trap wraps passed the filmstrip motion check this way, because that check measures movement, not look. Build from textured emitters, beams and trails, and judge the frames beside the reference.

1. **Emissive Additive Particles (`ParticleEmitter`):**
   - Set `LightEmission = 1` and `LightInfluence = 0` on energy/spark/aura emitters so glows stay vivid under any lighting or weather preset.
   - Use **tapered `NumberSequence` curves** on BOTH `Size` (pop in fast -> peak -> taper smoothly to `0`) and `Transparency` (`0 -> 0.15 -> 1`, never hard pop-out).
   - Enable **velocity-stretched sparks (`Orientation = Enum.ParticleOrientation.VelocityParallel` + positive `Squash` `NumberSequence`)** with **short lives, high drag, and clear direction** so sparks stay in frame rather than drifting as stray noise.
   - Use **textured, rolling smoke puffs** (noise/cauliflower edges, lighter top, darker core, varied size/drift, fast fade) — never flat soft round blobs that read as stickers.
   - Use `FlipbookLayout` (`Grid4x4` / `Grid2x2`) on image-generated smoke/flame/slash sheets (`1024x1024` max), firing bursts via `:Emit(n)` rather than constant spam, and cap mobile live particles `<= 150` per effect (shared client budget `<= 900` PC / `<= 360` mobile).
   - *(Studio Beta note: keep `Detail`/`Warp`/`AlphaErosion` optional; base texture + curves MUST look complete with beta OFF).*

2. **Layered Animated `Beam`s & Weapon/Mount `Trail` Ribbons:**
   - Never rely on a single flat neon bar for energy beams or launch jets. Stack **2–3 concentric `Beam`s** between attachments:
     - **Outer Dark/Aura Beam:** wider (`Width0/Width1`), saturated accent or deep-ink edge, `LightEmission = 1`, scrolling noise/energy `Texture` via `TextureSpeed = 2.0..4.5`, soft tapered `Transparency`, lower `Brightness` so bloom does not fatten thin streaks into muddy bars.
     - **Inner Hot Core Beam:** `~40%` width, thin near-white hot core (`Color3.fromRGB(255, 252, 240)`), crisp rapid scroll (`TextureSpeed = 5.0..8.0`).
   - Attach dual-edge **`Trail` ribbons** (`LightEmission = 1`, `Lifetime = 0.25..0.55`, `WidthScale` tapering `1 -> 0`) onto flying mounts, thrown seals, weapon tips, and boss strikes — **suppress weapon `Trail` on wide sweeps `>120°` or forward stabs** where it draws an ugly wedge behind the back (the crescent/cone already shows the path).
   - **Light shafts** must use an additive texture tapered both along and across and arranged radially from the source; otherwise cut them (flat quads lose readability).

3. **Expanding & Twisting 3D Neon Shockwave Rings / Energy Domes:**
   - On every ground slam, launch ignition, orbital ring pass, seal capture impact, and `[1 in ___]` capsule/egg tier breakthrough, spawn a **3D Shockwave Ring** (stepped-voxel ring or thin neon torus/cylinder) + **Energy Dome** (`Material = Enum.Material.Neon` / `ForceField`) tweened via `TweenService` (`Quad`/`Exponential` `Out`): **always expand from small while fading** (`0.2x -> 2.8x`, `Transparency 0.1 -> 1.0`, never full-size pop-in stamps), rotating cleanly, paired with a transient `PointLight` pulse (`Brightness 1..2 -> 0`, `Shadows = false`).
   - Keep **slashes frontal** (`±100°` of `LookVector`, never lazy 360° rings unless an explicit spin move) and bias release/throw bursts **forward**, away from the caster's torso.

4. **Value Discipline, Silhouette Protection & Non-Cluttered Escalation (Measured Blind-Review Laws):**
   - **Three-Tone Value Stack (Every Frame):** (a) **Saturated dark ink** behind/around the shape (navy for ice/teal, oxblood for fire, blue-black for void, deep plum for violet — *never neutral grey*, which reads muddy), (b) **saturated element body**, (c) **thin white-hot core**, plus **at most one contrasting accent hue**. Give white shards/sparks on pale floors a thin dark outline or tint. For **dark/void orbs**, keep the body unlit near-black and put glow only on a silhouette rim shell (`scale ~1.02`, `Transparency ~0.45`).
   - **Screen & Silhouette Are the Real Cap (Not Particle Count):** Stacking vortex + rune circle + smoke + rings simultaneously regressed blind review scores (`8.1 -> 7.7`) even at ~150 particles because it buried the character. Rule: **every added layer must cut or shrink an older one**; keep at most **1 growing environmental element** (vortex OR sigil OR cracks); spawn large translucent layers **ahead** of the body (rims, not torso washes); place effect `PointLight`s **above/behind at low power** (1 per cast) so they never tint the character's shins.
   - **Escalating Multi-Beat Combos & Clean Flashes:** Never stamp identical rings per beat — make each repeat `+15–30%` wider, brighter, distinct in tilt/layer, and **shorter-lived** so earlier beats clear before the single bigger, brighter forward finisher. Keep hit flashes **small (`~0.6×` effect body), 1–2 rendered frames counted via `RunService.PreRender` (never `task.wait(1/30)`, which strobes 8 frames on 240 fps PCs), 1 frame AFTER contact** so the impact pose reads first.

### Client-Predicted Replication & Pooled Collectible FX

- **One-Shot Ability VFX (Client Predicts, Server Validates):** Caster plays immediately on input (`important = true`) and sends only `(presetId, aim)` (never trusted colors/sizes/CFrames). Server validates shape, allowed `CastRules`, finite vectors, alive state, clamped range, per-preset cooldown + token bucket (e.g., 6 burst, 3/s), runs authoritative gameplay, and broadcasts one compact numeric payload `(caster, presetId, cf, elementIndex, seed, aux)` to players within `250 studs` **skipping the caster**. Clients build locally from append-only ID tables (`Random.new(seed)` for deterministic debris/bolts), halve decoration past `160 studs` or 75% live particle cap, and cull past `220 studs`. Every VFX part sets `Anchored = true`, `CanCollide/CanQuery/CanTouch = false`, `CastShadow = false`, runs on one shared client `Heartbeat`, and cleans up with `Debris` fallback.
- **Persistent States Use Attributes & Real VFX Auras (No Solid Mesh Backblings):** Auras, shields, and status effects replicate via **character Attributes** (`GetAttributeChangedSignal`), never one-shot remotes, so late joiners and streaming clients see active states immediately. Build character auras with real Roblox VFX (**`ParticleEmitter` + `Beam` + subtle `PointLight`**) — **NEVER attach solid mesh aura backblings** (e.g. `125333928414178`), which clip silhouettes and look like plastic stickers (`scripts/escaped_defect_audit.py` Check 8).
- **Collectible / Coin / Orb Pickup FX (Never Server `Touched`):** Server owns lightweight pickup records and validates batched collect calls (`0.1–0.25 s`, distance `<= magnetRadius + latencySlack`). Client pre-warms visual pools, animates idle bob/spin in **one shared `workspace:BulkMoveTo` loop** with ID-seeded phase offsets + sparse glint `:Emit(1)` every `1.5–3 s`, pulls pickups with **accelerating speed aimed at the torso** (never sticky constant-fraction lerp — send the collect request at *pull start*, not arrival), and pops with `1.3×` scale over `0.05 s`, 6–12 sparkles, **semitone-rising streak pitch** (reset after `0.5 s` pause), and aggregated `0.2 s` "+N" HUD popups.

---

## Part C: Stylized Lighting & Atmosphere Recipes (Mobile No-Shadow Safe)

Source: `~/Work/assets/fwjelaa-vault/` (*Stylized Lighting Recipes*, *fwjelaa-worldbuilding*, CC BY 4.0).

**Critical Roblox Constraint:** Shadows turn off completely below Graphics Quality 4 (where many phones run). Colour shifts and ambient tint MUST separate lit sides from shadow sides even with `GlobalShadows = false`. Use `Lighting.LightingStyle` (`Soft` for cartoon/low-poly hubs, `Realistic` for local-light/PBR interiors — `Technology` is deprecated), keep `Ambient <= OutdoorAmbient` per channel, remember `Atmosphere` overrides legacy `Fog*`, and keep `BloomEffect.Threshold >= 1.2` in daylight so white walls never glow while `LightEmission = 1` VFX pop.

| Mood Preset | `ClockTime` / `Brightness` | `Ambient` / `OutdoorAmbient` | `Atmosphere` (`Density` / `Offset` / `Haze`) | Post-Process (`ColorCorrection` / `Bloom`) | Notes |
|---|---|---|---|---|---|
| **Bright Cartoon Hub** | `13.5` / `2.5` (`Soft`) | `(110,110,125)` / `(150,150,160)` | `0.25` / `0.1` / `0.5` | `Contrast 0.08`, `Sat 0.15`; `Bloom 0.5`, `Thr 1.2–1.9` | `ColorShift_Top (255,240,215)`, `EnvironmentSpecularScale = 0` so SmoothPlastic stays crisp. |
| **Toon Combat Arena** | `16.0` / `2.0` (`Soft`) | `(70,70,85)` / `(100,100,115)` | `0.30` / `0.15` / `1.0` | `Contrast 0.12`, `Sat -0.05`; `Bloom 1.0`, `Thr 1.6` | Calmer world saturation lets high-energy VFX pop; always re-check effects in the darkest zone. |
| **Golden Hour** | `17.6` / `2.2` | `(90,70,70)` / `(130,100,90)` | `0.35` / `0.2` / `1.5` (`Glare 0.4`) | `Contrast 0.10`, `Sat 0.10`; `SunRays 0.06` | Orient main sightline *across* the sun, never straight into or away from it. |
| **Readable Night / Space** | `0.0` / `0.6` | `(60,70,110)` / `(80,95,140)` | `0.30` / `0.0` / `0.5` | `Contrast 0.10`, `Sat -0.10`, `Exp +0.2`; `Bloom 0.8`, `Thr 0.95` | Night reads via **blue hue + lit windows + Neon**, never pitch-black ambient. |

- **Vibrant Living Atmosphere & Ambient World Motion (2026-12-13):** Never leave hubs flat, plasticky, or stagnant. Pair warm directional sunlight with `ColorCorrectionEffect` (`Saturation ~+0.22`, `Contrast ~+0.10`, warm tint), `SunRaysEffect`, layered `Atmosphere` sky horizon haze & glare, subtle `DepthOfField`, AND continuous ambient world life (drifting stepped-voxel sky clouds, gently floating ambient light motes/sparkles, animated launch rings & water/energy shimmer).
- **Greyscale, No-Shadow, Snow Albedo & Architectural Outline Gate:** Toggle `ColorCorrection.Saturation = -1` and check a screenshot — characters, paths, and interactables must separate from the ground by `>10%` value (`>= 3:1` contrast) with shadows off. Keep local lights to focal points only (`8–12` total, `<= 2–3` shadowed on mobile; fake distant light pools with Neon/decals). Under **Snow / Winter weather**, cap snow turf & foliage RGB luminance at **`<= 195`** (e.g., winter blue-grey `(162, 178, 198)` / `(138, 156, 178)`, never `(240, 248, 255)`) and clamp `BloomEffect.Intensity <= 0.15` (with subtle negative `ExposureCompensation`) so snow never blows out white. Keep `Highlight` and `Enum.Material.Neon` edge outlines **strictly on characters and seals — ZERO neon outlines on stairs or hub architecture** (`scripts/escaped_defect_audit.py` Check 8).

---

## Part D: Camera Feel, Hit-Stop & Trauma Shake by the Numbers

Source: `~/Work/assets/fwjelaa-vault/` (*Hit-Stop and Screen Shake Tuning by Numbers*, CC BY 4.0).

1. **One `strength` Value Drives Every Feedback Layer:** Avoid tuning hit-stop, shake, and kick separately per move. Derive them from one `strength` (`0.30..1.30`):
   - **Light (`0.30`):** `0 ms` hit-stop, `0` trauma, `0` kick (glint + sound only — preserves weight for bigger moments).
   - **Medium (`0.45`):** `50 ms` stop (seasoning), `0.12` trauma, `0.25%` screen-height kick.
   - **Heavy (`0.80`):** **`66 ms` stop** (`>= 2` frames even on 30 fps phones!), `0.25` trauma, `0.5%` kick.
   - **Finisher (`1.00`, `reserve = true`):** `75 ms` stop, `0.35` trauma, `0.8%` kick.
   - **Ultimate (`1.30`):** `89 ms` stop, `0.60` trauma, `1.2%` kick.
2. **Flurry & Multi-Target Budgets:** Cap hit-stop to **`<= 140 ms` per rolling `0.6 s` window** (reserving `60 ms` for `reserve = true` finishers so light flurries never starve the payoff), max **1 hit-stop per swing ID**, and scale multi-target trauma logarithmically: `trauma * (1 + 0.35 * log2(targetCount))`. Keep visible shake (`trauma^2 > 0.05`) under `10%` of combat time.
3. **FOV Compensation & 30 fps Phone Aliasing Guard:**
   - Rotational shake screen travel scales with `Camera.FieldOfView`: scale rotational angles by `tan(FOV / 2) / tan(35°)` so zoomed views aren't violent and wide sprint/launch FOV kicks (`70 -> 76 -> 70`) feel balanced. Use rotation for impacts; reserve translational shake for ground slams/explosions.
   - **Nyquist Aliasing Fix:** Sampling 16 Hz shake noise at 30 fps causes ugly random teleport jitter. **Cap noise frequency at `0.4 × smoothed_fps`** (smoothed over `0.5 s`, e.g., `12 Hz` at 30 fps, `16 Hz` at 60 fps).
   - Fire **directional kick on the hit frame** (1-frame snap, `0.10–0.18 s` ease-out return) and **trauma noise after hit-stop releases** (shaking during freeze hides the freeze). Use smoothstep distance falloff (`30..150 studs`, `0.3×` onlooker cap). Under `GuiService.ReducedMotionEnabled`, disable oscillation/hit-stop and optionally keep a `0.25×` directional kick.
   - **Controlled Post-Process Flash:** Pulse the single shared `Lighting.BloomEffect.Intensity` (`0.6 -> 1.35 -> 0.6` over `0.08s` / `0.35s`) and subtle `ColorCorrectionEffect` tint on Rare+ / Mythic / Secret / Ult breakthroughs — max `<= 3` flashes/s, never harsh strobes.

---

## Part E: Hub Flow, Map Composition & Measured Draw-Call Budgets

Source: `~/Work/assets/fwjelaa-vault/` (*Lobby and Hub Design*, *make-map/qa.md*, *make-map/styles/simulator.md*, *fwjelaa-worldbuilding*, CC BY 4.0).

1. **Ranked Hub Time Budgets (at default `16 studs/s`):**
   - **Frame 0 from Spawn:** Spawn faces the hero landmark ("weenie", `>= 1.5×` taller than surrounding structures) and primary action axis. **Never place a gate, arch, or overhead beam within the first `60 studs` in front of spawn** — it hides the far landmark.
   - **Walk Budgets:** Spawn to first interactive station/exit `< 15 s` (`<= 240 studs`); returning player to play `< 20 s`; station-to-station `< 10 s`; POIs every `80–130 studs` of travel; core hub plaza radius `40–70 studs` sized to typical concurrent players (not max server cap).
   - **Separate the 3 Flows:** Keep **loiter nodes** (leaderboards, benches, social statues) *off* the spawn sightline so crowds never block new players; route the **return flow** right past the core spend station; never hide exits directly behind the hub centerpiece.
2. **Designed Clusters, Clean Prompts & Reliable Pads:**
   - **Clusters of 3–5, Never Uniform Sprinkle:** Place trees, bushes, rocks, and props in odd-numbered story groups (1 big + 2 mid + small accents, `>= 2` scales and tints) with clear negative space on paths (`6-stud` clear path margins, `>= 14–24 studs` main path width). Even spacing is the #1 "AI-made" tell. Break flat terrain bands with wide, low terrain mounds (`squash 0.22–0.30`).
   - **`ProximityPrompt` Hygiene:** Keep station prompts `>= 20 studs` apart (`2×` activation range) with clear `30° / 30-stud` approach cones; set decorative railings/glass/signs `CanQuery = false` (or mount prompt on a forward `Attachment`) so `RequiresLineOfSight` never silently breaks shops. Check standing positions on phone viewports so prompts never overlap the Jump button.
   - **Box-Polled Standing Pads:** Detect players on launch/queue/AFK pads via `workspace:GetPartBoundsInBox` (character ancestor filter) rather than `Touched`/`TouchEnded` (which misfire during idle animations). Size group pads at `~4 studs` diameter per player with a clear walk-off edge off the return flow.
3. **Measured Performance Budgets & Studio Capture Gotcha:**
   - **Per-View Budgets (shadows excluded):** **PC `<= 800k` tris / `<= 600` draw calls**, **Phone `<= 500k` tris / `<= 500` draw calls** (1 draw call costs roughly as much as `20k` tris). Stay under `10k` instances per dressed zone; reuse `3–5` base meshes per prop type so Studio batches them; turn `CastShadow`, `CanCollide`, `CanQuery`, `CanTouch` OFF on small/distant decor.
   - **Terrain Water Trap:** Measured in Studio, `5,800` instanced parts cost `~11` draw calls while a `2,000-stud` Terrain sea cost `~350` draw calls/view and stalled joins. Restrict real Terrain water to `<= 700 studs` around swimmable play space and fake distant oceans with a flat tinted part (`#0D69AC`, `Transparency 0.3`).
   - **Studio Lighting Capture Rule:** Always park the real Studio camera (`CurrentCamera.CFrame`) BEFORE calling screenshot capture — passing a one-shot `camera_position` override captures before Roblox updates local lights at that coordinate, making lit interiors appear dark.

---

## Part F: Character Animation Craft & Cutscene Camera Choreography

Distilled from `~/Work/assets/fwjelaa-vault/unpacked/` (*Roblox-Animations-by-fwjelaa*, *cutscene_skill_by_fwjelaa*, CC BY 4.0 / method attribution: fwjelaa, FWJ STUDIOS — zero raw third-party prompts copied):

### 1. Numeric Character Animation Rules (60 fps; halve for 30 fps)
- **Never Use Legacy `PoseEasingStyle.Cubic`:** Measured in Roblox Studio, legacy `Cubic` has In/Out reversed between Animation Editor and runtime. Always use **`CubicV2`** (`Constant + Out` for deliberate holds; `Constant + In` for instant snaps).
- **Hard Stop on Contact, Ease Only Out:** Accelerate into impact so the largest pose jump lands on the frame before contact; freeze/hold on contact (`Hit` `KeyframeMarker` fired on the playing client, confirmed on server — server markers can lag on first play) and ease only during recovery.
- **Snappy vs Weighty Cadence & Chain Overlap:**
  - **Snappy (anime/battlegrounds):** Anticipation:recovery `~1:3–4` (M1 `3–5f` windup / `2f` strike / `3f` hold / `10–16f` recover; overshoot `8–15%` over `2–3f`, settle `4–8f`). **Weighty:** `~1:2` with held wind-up extreme (`3–6%` overshoot, settle `8–14f`).
  - **Offset the Chain:** Root leads -> torso `+1f` -> arm `+2f` -> hand/weapon `+3f` -> head `+2–4f` (double for weighty). Never leave a moving hold dead-still for `>6f` (snappy) / `>10f` (weighty).
  - **Separate Multi-Hits:** Contacts closer than `16 frames` (`@60 fps`) read as one continuous blur unless each hit fires distinct VFX + SFX.
  - **Rear-Camera Silhouette Clarity:** Players watch their own character from behind — twist torso `>= 25–30°` at contact so the striking arm breaks cleanly outside the torso silhouette (`>= 30°` delta between key poses, limbs `20–30°` clear of body).
- **Locomotion, Rigs & Physics Sync:**
  - Idle loop: `90–150f` breath bob (`0.06–0.12` studs, sub-cycle periods dividing loop length evenly for zero seam pop). Walk: `40–48f` (`±25–35°` legs). Run: `26–30f` (`-12..-20°` forward lean, head counter-pitches `+40–70%` so eyes stay level).
  - **Never animate `HumanoidRootPart` for travel:** Torso offsets snap back when tracks end — drive dashes/lunges via physics/CFrame triggered by markers, flattening `LookVector.Y` on dashes.
  - R15 characters use `AnimationConstraints` (driven identically by `KeyframeSequence`s); Tool `RightGrip` `Weld`s cannot animate — replace with a named `Motor6D`. During hit-stop, freeze both fighters and shake the victim side-to-side on ground / up-and-down in air.
  - **Zero Official Avatar Pack Slop — Shared 60fps IK `R15AnimBank` (`2026-12-13`):** NEVER use basic official Roblox avatar packs (`Ninja`/`Knight`/`Levitation`/`Superhero`/`Stylish`/`Bubbly`/`Astronaut`, enforced by `escaped_defect_audit.py` Check 8f) or raw naive `math.sin` robot limb wobbles. Bake 60fps IK-solved clips with `scripts/r15_anim_forge.py` into `ReplicatedStorage.Shared.Anims.{R15AnimBank, KeyframeRigPlayer}` (`Motor6D.Transform` + `CFrame:Lerp` crossfade on `RunService.Stepped`, with `HipHeight` scaling and anchored-NPC FK propagation; catalog reference of 14 public non-Roblox UGC bundles in `assets/r15_anims/ugc_bundles.json`). Match companion follower `WalkSpeed` to the player (`<= 4.5` stud tether), and during custom flight/riding ALWAYS call `suppressDefaultAnimator` + set `Humanoid.PlatformStand = true` (restored cleanly on handback) so Roblox `Freefall` NEVER leaks through.

### 2. Cutscene Camera Choreography & Playable Handback
- **Block Shared Space First, Cut Only for New Information:** Every shot must complete *"Look here, because..."*. Start from a relationship-readable shared view; add an insert/reverse ONLY when it delivers new information the baseline cannot. Preserve screen direction, eyelines, and recognizable landmarks across edits.
- **Separate Camera Distance from FOV:** Distance alters perspective while FOV alters angular width — record distance, FOV, aspect ratio, and delivery mask explicitly, and verify acting hands, accessory extrema, and captions on the smallest phone viewport (`844×390`).
- **Hide Local Avatar During Aiming & Cinematics + Verify Clean Playable Handback:** Fade/hide the local player avatar (`LocalTransparencyModifier = 1` on local character parts & accessories) during precision aiming views and close-up reveal cinematics so the player's own back/hair never obstructs the target, then restore `LocalTransparencyModifier = 0` cleanly on exit. End every reveal/cutscene oriented toward the playable destination/landmark, cleanly unbinding camera locks and restoring controls — test normal end, skip, mid-cutscene death, and respawn cleanup (a nice final screenshot never proves restored gameplay!). For 2D/pixel games, render **custom 60fps stepped-pixel per-pair cut-ins** rather than mismatched 7-FPS frame-gen strips.

---

## Verification Checklist
- **Offline Visual Proof (Required Before Studio / When Studio Is Offline):**
  - Visually inspect every 3D landmark, prop, and hub diorama via headless Blender 4-angle studio sheets (`scripts/blender_scene_grader.py grade --inputs ... --out-dir ... --diorama ... --json`, enforcing `nm=0`, `bd=0`, tri budget, aspect ratios, and `read_file` on EVERY rendered PNG to catch sunken/buried diorama meshes, clipped edges, backwards stalls, or flat silhouettes early).
  - Visually inspect exact-asset 2D UI composited renders at BOTH `1920x1080` and `844x390` via `read_file` to catch text truncation, overlapping pills/modals, left-rail chrome bleed, and glow-box seams early.
  - Verify engine craft rules in specs/audits: zero legacy `PoseEasingStyle.Cubic` (use `CubicV2`/`Quad`/`Quint`), `Part.Color = Color3.new(1, 1, 1)` under textured `MaterialVariant`s, declarative stackable **HUD Slot Lanes** + **5 UI Motion Verbs** (never `Back In` on `Exit`), and pure Lune-tested anti-spam / skip / death cutscene handback specs.
- **Live Studio Proof:**
  - Verify live Studio captures (`scripts/map_quality_audit.py`) across 5 standard shots: `spawn_view`, `hero` 3/4, eye-level per zone, `top_down`, and landmark from below, plus greyscale (`Saturation = -1`), no-shadow readability, and PC/phone draw-call/triangle budgets (`<= 500k` tris / `<= 500` draw calls on phone).
  - Visually verify every VFX and animation sequence across 6-frame motion filmstrips (`scripts/anim_filmstrip_check.py check --min-motion-delta 0.35`) proving clear Anticipation -> Impact -> Aftershock progression, clean untinted character silhouette, and zero stamped clutter.
