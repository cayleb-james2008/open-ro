---
name: world-craft-bar
description: Zero-lollipop 3D environment, architecture, lighting, and non-overlapping world billboard standard for OpenRO. Read before any World, Builder, Art, or Verifier work on scenes, terrain, trees, landmarks, or Workspace props.
---

# World Craft Bar

Read this before generating, mutating, or approving any 3D world, lobby, arena, island, or Workspace prop.

## Non-negotiable bar

- **Zero Lollipop Trees or Flat-Disc Foliage:** NEVER construct a tree from a single `Ball`/`Sphere` or flat disc on a `Cylinder` trunk. Trees MUST have sculpted organic bark + angled branches + dense multi-cluster blossoms/canopies (`asset_forge_autoproduce` `builder:"pixal3d_rocm"` or layered multi-cluster sculpted `.mesh` trees with vibrant pink/emerald variation).
- **Mandatory Image-to-3D Neural Forge for Focal Assets (Roblox UGC Style Lock):** FORBID primitive `primitive_cube_add`/`primitive_cylinder_add`/`primitive_uv_sphere_add` Blender templates (`sim_*`, `anime_hero_samurai`, `mesh_generate` primitives) AND strictly FORBID hyper-realistic Diablo/Unreal grimdark statues for focal 3D models (eggs, incubators, pets, chests, portals, altars, kiosks, shrines, weapons, hair, armor, bosses). Produce ALL focal 3D assets with `asset_forge_autoproduce` (`builder:"pixal3d_rocm"`, ChatGPT 3:1 turnaround -> Pixal3D-1024 ROCm -> Blender polish -> Roblox `.mesh` v2.00 + 1024px albedo `.png` -> unmodified `asset_forge_parity.py`) showcasing chunky clean mid-poly Roblox UGC proportions, bold beveled color blocks, smooth hand-painted anime shading, carved bronze-gold filigree, stained sapphire glass, and gothic-anime spires; reserve Roblox Parts/Terrain/Lighting strictly for seamless plaza floor geometry, aurora skyboxes (`Lighting.ClockTime ~ 20.0`, `Lighting.Brightness <= 2.4`, `Atmosphere`, subtle `BloomEffect`), and `ParticleEmitter`/`Beam`/`Trail` VFX.
- **Articulated R15/R6 Anime Characters & Sculpted Shrines:** NPCs and combat Rivals MUST use animated Roblox R15/R6 Humanoid rigs equipped with Pixal3D neural `.mesh` hair/armor/weapon accessories, painted Shirt/Pants textures, expressive `anime_faces_sheet` face `Decal`s, and pulsing aura VFX — NOT rigid single-piece statues or walking NPCs with glued base plinths!
- **Anime Cel-Outlines & Stylized VFX (`Anime Crusaders X` Bar):** Enhance focal 3D models, NPCs/rivals, weapons, and shrines with Roblox **`Highlight`** anime cel-outlines (`OutlineColor = Color3.fromRGB(10, 12, 22)`, `OutlineTransparency = 0.15`, `FillTransparency = 1`), stylized anime `Beam`/`Trail`/`ParticleEmitter` slash arcs & trait/charge auras, and bright golden-hour anime atmosphere (`ClockTime = 15.0..16.4`, `Clouds`, `Atmosphere`, `SunRaysEffect`, subtle `BloomEffect`).
- **Cohesive Lighting & Atmosphere:** Configure `Lighting.ClockTime`, `Atmosphere` (`Density`, `Offset`, `Color`, `Decay`, `Glare`), `Sky`/`Clouds`, `SunRaysEffect`, and subtle `BloomEffect` so the world reads cleanly at both `1920x1080` and `844x390` without dark-void haze.
- **Compact Non-Overlapping World Billboards:** Clamp `BillboardGui.MaxDistance <= 40` studs on pedestals, eggs, loot, and NPCs (`<= 65` studs on major zone landmarks), set `AlwaysOnTop = false`, and keep label density compact so distant bases never spam labels across the horizon.
- **Textured Hero & Prop Meshes:** Hero collectibles, weapons, eggs, crystals, and showcase props use forged/sculpted `.mesh` assets (`asset_forge_autoproduce` / `blender_build_map`) with contrasting finishes rather than bare primitives.

## Anti-goals

- No single sphere-on-cylinder lollipop trees or washed-out white sakura blossoms (`Brightness > 2.4`).
- No walking NPCs/rivals carrying glued base plinth discs under their feet.
- No empty floating arena sky-voids lacking perimeter balustrades and distant `anime_vista_island` horizon vistas.
- No blocky `Part`-stack anime buildings, pagodas, shrines, or NPCs where sculpted `.mesh` + `Highlight` cel-outlines belong.
- No flat untextured monochrome ground planes or giant neon spawn pads.
- No uncapped `BillboardGui` labels cluttering the horizon.
- No approving a scene without visually checking `1920x1080` and `844x390` live captures via `visual_critique`.
