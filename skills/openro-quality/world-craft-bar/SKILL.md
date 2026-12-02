---
name: world-craft-bar
description: Zero-lollipop 3D environment, architecture, lighting, and non-overlapping world billboard standard for OpenRO. Read before any World, Builder, Art, or Verifier work on scenes, terrain, trees, landmarks, or Workspace props.
---

# World Craft Bar

Read this before generating, mutating, or approving any 3D world, lobby, arena, island, or Workspace prop.

## Non-negotiable bar

- **Zero Lollipop Trees or Flat-Disc Foliage:** NEVER construct a tree from a single `Ball`/`Sphere` or flat disc on a `Cylinder` trunk. Every tree or bush MUST either be a sculpted `.mesh` (`blender_build_map` `"anime-crusader-sanctum"` / `asset_forge_autoproduce`) OR a multi-part assembly with a tapered trunk + angled branches/roots + 5–9 overlapping varied canopy clusters with subtle hue/saturation variation.
- **Bright Sunlit Anime Arena (No Garish Neon Floor Stripes or Giant Neon Blocks):** Default to `"anime-crusader-sanctum"` (`blender_build_map {"preset":"anime-crusader-sanctum"}`) with warm limestone/ivory & pale-slate flagstones, subtle golden-turquoise inlays, stepped stone elevation, and bright sunlit/golden-hour anime atmosphere (`Lighting.ClockTime = 15.0..16.4`, volumetric `Clouds`, `Atmosphere`, `SunRaysEffect`, subtle `BloomEffect`) unless night/darkness is explicitly requested. NEVER emit garish laser-tag neon grid lines on floor slabs or oversized unstyled neon blocks.
- **Multi-Part Architectural Landmarks:** Gates, Torii, bridges, portals, and shops must have structural depth (two pillars with stone bases, upper `kasagi` cap, lower `nuki` crossbeam, lanterns/trim props — never a single vertical post forming a `T`).
- **Sculpted Anime Shrines, Landmarks & Hero 3D Models (No Boxy `Part` Stacks):** Hero weapons, NPCs/rivals, focal shrines/pagodas, and signature props MUST use sculpted 3D meshes (`blender_build_map` `"anime-crusader-sanctum"` / `asset_forge_autoproduce` Pixal3D / Hunyuan3D neural 3D — NOT boxy `Part`-stack buildings or blocky `Part`-stack NPCs/robots!).
- **Anime Cel-Outlines & Stylized VFX (`Anime Crusaders X` Bar):** Enhance focal 3D models, NPCs/rivals, weapons, and shrines with Roblox **`Highlight`** anime cel-outlines (`OutlineColor = Color3.fromRGB(10, 12, 22)`, `OutlineTransparency = 0.15`, `FillTransparency = 1`), stylized anime `Beam`/`Trail`/`ParticleEmitter` slash arcs & trait/charge auras, and bright golden-hour anime atmosphere (`ClockTime = 15.0..16.4`, `Clouds`, `Atmosphere`, `SunRaysEffect`, subtle `BloomEffect`).
- **Cohesive Lighting & Atmosphere:** Configure `Lighting.ClockTime`, `Atmosphere` (`Density`, `Offset`, `Color`, `Decay`, `Glare`), `Sky`/`Clouds`, `SunRaysEffect`, and subtle `BloomEffect` so the world reads cleanly at both `1920x1080` and `844x390` without dark-void haze.
- **Compact Non-Overlapping World Billboards:** Clamp `BillboardGui.MaxDistance <= 40` studs on pedestals, eggs, loot, and NPCs (`<= 65` studs on major zone landmarks), set `AlwaysOnTop = false`, and keep label density compact so distant bases never spam labels across the horizon.
- **Textured Hero & Prop Meshes:** Hero collectibles, weapons, eggs, crystals, and showcase props use forged/sculpted `.mesh` assets (`asset_forge_autoproduce` / `blender_build_map`) with contrasting finishes rather than bare primitives.

## Anti-goals

- No single sphere-on-cylinder lollipop trees.
- No blocky `Part`-stack anime buildings, pagodas, shrines, or NPCs where sculpted `.mesh` + `Highlight` cel-outlines belong.
- No flat untextured monochrome ground planes or giant neon spawn pads.
- No uncapped `BillboardGui` labels cluttering the horizon.
- No approving a scene without visually checking `1920x1080` and `844x390` live captures via `visual_critique`.
