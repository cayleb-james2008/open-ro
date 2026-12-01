---
name: world-craft-bar
description: Zero-lollipop 3D environment, architecture, lighting, and non-overlapping world billboard standard for OpenRO. Read before any World, Builder, Art, or Verifier work on scenes, terrain, trees, landmarks, or Workspace props.
---

# World Craft Bar

Read this before generating, mutating, or approving any 3D world, lobby, arena, island, or Workspace prop.

## Non-negotiable bar

- **Zero Lollipop Trees or Foliage:** NEVER construct a tree from a single `Ball`/`Sphere` on a `Cylinder` trunk. Every tree or bush MUST either be a sculpted `.mesh` (`blender_build_map` / `asset_forge_autoproduce`) OR a multi-part assembly with a tapered trunk + angled branches/roots + 5–9 overlapping varied canopy clusters with subtle hue/saturation variation.
- **No Flat Void Baseplates or Unstyled Giant Neon Blocks:** Shape terrain/plazas with stepped elevation, trimmed stone/wood borders, textured paths (`Cobblestone`, `Slate`, `WoodPlanks`, `Basalt`), and finished plinths under pedestals (`anime_egg_pedestal` / crystal shrines) instead of oversized neon floor slabs.
- **Multi-Part Architectural Landmarks:** Gates, Torii, bridges, portals, and shops must have structural depth (two pillars with stone bases, upper `kasagi` cap, lower `nuki` crossbeam, lanterns/trim props — never a single vertical post forming a `T`).
- **Cohesive Lighting & Atmosphere:** Configure `Lighting.ClockTime`, `Atmosphere` (`Density`, `Offset`, `Color`, `Decay`, `Glare`), `Sky`/`Clouds`, `SunRaysEffect`, and subtle `BloomEffect` so the world reads cleanly at both `1920x1080` and `844x390` without dark-void haze.
- **Compact Non-Overlapping World Billboards:** Clamp `BillboardGui.MaxDistance <= 40` studs on pedestals, eggs, loot, and NPCs (`<= 65` studs on major zone landmarks), set `AlwaysOnTop = false`, and keep label density compact so distant bases never spam labels across the horizon.
- **Textured Hero & Prop Meshes:** Hero collectibles, weapons, eggs, crystals, and showcase props use forged/sculpted `.mesh` assets (`asset_forge_autoproduce` / `blender_build_map`) with contrasting finishes rather than bare primitives.

## Anti-goals

- No single sphere-on-cylinder lollipop trees.
- No flat untextured monochrome ground planes or giant neon spawn pads.
- No uncapped `BillboardGui` labels cluttering the horizon.
- No approving a scene without visually checking `1920x1080` and `844x390` live captures via `visual_critique`.
