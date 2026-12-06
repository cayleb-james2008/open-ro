---
name: roblox-craft-bar
description: Clean-room craft bar for stylized Roblox UI, SmoothVoxel worlds, PBR assets, and hero units in OpenRO. Covers rarity-framed card grids, beveled icon rails, obsidian glass panels, dressed R15 avatars, and sunlit scale hierarchy. Read before Director, Architect, Sculptor, Artisan, Lookdev, or Critic work.
---

# Stylized Craft Bar

Read this before designing or building any world, card, rail, panel, badge, egg, or hero unit. Each studio department loads it with `skills_read` and applies its bar directly.

This skill is clean-room. It describes an original visual style in our own words. It copies no art, traces no screenshot, and names no existing commercial title.

## Non-negotiable bar

- **Cel-Arcade Obsidian-Glass & High-Contrast Typography Bar:** Use smooth dark obsidian translucent glass panels (`#07080D` -> `#0C0F1A`, zero dot-matrix noise) with **razor-thin `1.5–2.5px` luminous cyan-to-sapphire gradient outer rims** (`#67E8F9` / `#38BDF8` / `#2563EB`), sweeping overhanging **winged crest `title_ribbon`** headers, **glowing spirit-flame `[X]` `close_orb`s**, bright lime-emerald primary CTAs (`#4ADE80` -> `#16A34A`), mythic gold (`#FACC15`), amethyst (`#A855F7`), frameless floating bottom-center currency badges above **full-bleed colorful rarity sunburst backdrops behind unclipped bounding-box-framed 3D `ViewportFrame` rarity cards**, compact 2-column square glowing icon tiles under a wide `Store` pill, and a razor-thin emerald-cyan XP/HP bar. **EVERY button, tab, and toggle MUST use bold `#FFFFFF` or `#FFE066` text with `>= 2.5px` `#05070B` `UIStroke`** (NEVER black-on-green or dark-on-dark text!).
- **Icon-Backed Controls & Populated Card Grids (`UI.STALE_OR_EMPTY_STATE`):** Every HUD rail, modal card, and bottom hotbar slot MUST display crisp icon art (`ImageLabel` from `cartoon_icons_sheet` / `icons_sheet` with ZERO `#FF00FF`/`#00FF00` chroma-key leak pixels) or a live bounding-box-framed 3D `ViewportFrame` over a colorful rarity sunburst backdrop, razor-thin glowing accent rim, compact keybind badge, and bold `#FFFFFF`/`#FFE066` label with `>= 2.5px` `#05070B` `UIStroke`. NEVER ship empty modals, plain text-only rectangle buttons, muddy lime-green wireframe borders, thin hollow meter bars (`HP 0/100`), or wide bottom bars overlapping the mobile center viewport.
- **Monumental Vertical Scale Hierarchy & SmoothVoxel Terrain:** Ground every playable zone on sculpted SmoothVoxel `Terrain` (`terrain_sculpt` with rolling relief, rocky strata, water basins, flat paved spawn plaza, and `Terrain.Decoration = true` swaying grass — NEVER a flat monochrome `Plastic` slab!), framed by `>= 35`-stud clear spawn sightlines toward a `40–120+` stud hero focal landmark with pitched overhanging roofs, recessed windows, and PBR `SurfaceAppearance` (`_albedo`, `_normal`, `_roughness`) maps (`WORLD.LOW_PBR_FIDELITY`, `WORLD.FLAT_PLASTIC_SLAB`, `WORLD.SPAWN_OBSTRUCTED`).
- **Zero Lollipop Trees or Striped Cylinder Cliffs:** Foliage MUST use flared roots, tapered limbs, and multi-tier organic canopy clusters; cliffs MUST use stepped rocky strata slabs and sculpted asymmetric ridges.
- **Dressed R15 `HumanoidDescription` Avatars & Fixed Accessory Offsets (`WORLD.BALD_MANNEQUIN_NPC`):** Units, weapons, rivals, and NPCs use **authentic articulated Roblox R15 Humanoid rigs built via `Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)`** dressed in classic **`585x559` painted `Shirt` & `Pants` PNGs** generated via **`r15_clothing_generate`** (`art/ui/clothes/<name>_{shirt,pants}.png`), expressive face `Decal`s (`anime_faces_sheet` / `anime_face_generate`), and sculpted `.mesh` hair/crown/armor/weapon accessories (`asset_forge_autoproduce`, `world_kit`). Mount bottom-anchored (`bounds.min.Y == 0`) head/hand/back accessories with **`SpecialMesh.Offset = Vector3.zero`** (NEVER `-part.Size.Y * 0.5`, which sinks hair inside the head!).
- **Bright Sunlit Environment Default, `Future` Lighting & Live Feel (`VFX.NO_LIVE_FEEL`):** Use full `6/6` lighting (`Atmosphere`, `Clouds`, `SunRaysEffect`, `BloomEffect`, `ColorCorrectionEffect`, `GlobalShadows`), enforce `>= 0.25` stud vertical separation between stacked horizontal pads/trims, keep live `ParticleEmitter`/`Beam`/`Trail` + `Sound` juice active, and mount landmark billboards clear above lintels (`StudsOffset.Y >= 5.0`).
- **Single Canonical `Shared/UiKit.luau` + Mandatory `visual_compare` & `e2e-prove`:** Use ONE canonical `Shared/UiKit.luau` and token-guarded `ModalManager` (`modalVersion` counter, ZERO duplicate `Client/UiKit.luau`, ZERO `ModalOut` close/open races, ZERO silent `pcall(require)`). Pass `e2e_prove_game` (`visual_critic`, side-by-side `visual_compare`, 6 anti-primitive runtime gates, `1920x1080` and `844x390` zero overlap/truncation, `>= 5.25:1` contrast) before `@verifier` signoff.

## Anti-goals

- No screenshot-derived art, traced asset dumps, or baked watermarks from any other game; character and world references are the owner's choice.
- No flat monochrome/plastic floor slabs (`WORLD.FLAT_PLASTIC_SLAB`), spawn-obstructed rays (`WORLD.SPAWN_OBSTRUCTED`), `< 35%` PBR mesh coverage (`WORLD.LOW_PBR_FIDELITY`), bald mannequin NPCs (`WORLD.BALD_MANNEQUIN_NPC`), empty modals (`UI.STALE_OR_EMPTY_STATE`), or sterile silent scenes (`VFX.NO_LIVE_FEEL`).
- No black-on-green or dark-on-dark button/tab text, no missing `>= 2.5px` `#05070B` `UIStroke`, and no muddy lime-green wireframe borders.
- No baked logos, trademark marks or watermarks. Character, world and name choices are the owner's.
- No Light/Dark toggle outside Settings (#67), and no user-facing "Rune" wording (#155).

## Concrete HUD/animation invariants (verify in generated Luau, not docs)

These are numeric rules with executable proof; a skill doc that merely names them is not compliance:

- **Dual `ScreenGui` split:** one static HUD (`ResetOnSpawn = false`, `DisplayOrder = 1`) and one separate overlay (`DisplayOrder = 10`) for transient cut-ins. Never hang a persistent `CanvasGroup` off a HUD root to group it — that breaks layout across state changes; `E_PERSISTENT_CANVASGROUP` fires. A cut-in `CanvasGroup` is allowed only when destroyed with the 12-frame sequence.
- **No weak-key theme cache:** theme targets are a plain table filled and emptied by the trove. `setmetatable({}, { __mode = "k" })` silently drops live `GuiObject` keys and re-theming stops; `E_WEAK_KEY_INSTANCE_CACHE` fires.
- **`AutomaticSize.X` guard:** any auto-width label needs an explicit minimum width floor because `AbsoluteSize.X` is 0 before layout and clips the title ribbon. Generated code must call a `guardAutomaticSizeX(frame, minWidth)` that writes `UDim2.new(0, math.max(minWidth, frame.AbsoluteSize.X), ...)`, with `>= 44px` touch targets and 844x390 safe area preserved.
- **3-slot 24 FPS stop-motion:** `STAND_SLOTS = 3` concurrent non-blocking slots, `FPS = 24`, `FRAME_MS = 1000 / FPS`, `FRAMES_PER_SEQUENCE = 12` (0.50 s), with FX `FULL` / `FAST` / `OFF` resolved by `StandAttackPlayerKit.resolveEffectiveFxMode`; AFK falls back to `FAST` so no player is slowed. Cinematic cut-ins use `CinematicCutInKit` on the overlay and never `--keep-tab`.
- **90%-opacity glass over a real 3D backdrop:** `glassTransparency = 0.10` in `AnimeUiKit`, `SanctumBackdropKit` blur + `CharacterAutoLoads = false`, one canonical `Shared/AnimeUiKit.luau`, zero duplicate `Client/UiKit.luau`.
- **Non-zero asset bindings:** every `rbxasset://openro-assets/...` row in `Shared/AssetIds.luau` must point at a real PNG under `assets/`, and `asset-manifest.json` must report `asset_count > 0`. `asset_count: 0` with a HUD that calls `findSlice()` means the UI silently falls back to plain fills.

Proof command in the OpenRO lane: `CARGO_TARGET_DIR=<scratch-target> CARGO_BUILD_JOBS=2 cargo test --offline --test v241_game_craft_lessons` generates a fresh project and asserts these exact values plus a clean Luau audit; generate the inspectable copy with `cargo run --offline --bin build-lesson-sample -- <sample-dir>`.
