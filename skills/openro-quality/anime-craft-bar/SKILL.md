---
name: anime-craft-bar
description: Clean-room craft bar for anime-style game UI and hero units in OpenRO. Covers rarity-framed card grids, beveled icon rails, gold and black embossed panels, crisp badges, and expressive sculpted units and eggs. Read before any Director, Designer or Builder work on cards, rails, panels, badges, eggs or units.
---

# Anime Craft Bar

Read this before designing or building any card, rail, panel, badge, egg or hero unit. The Director, Designer and Builder roles each load it with `skills_read` and copy its bar into their brief.

This skill is clean-room. It describes a visual style in our own words. It copies no art, traces no screenshot and names no existing game.

## Non-negotiable bar

- **Cel-Arcade Obsidian-Glass & High-Contrast Typography Bar:** Use smooth dark obsidian translucent glass panels (`#07080D` -> `#0C0F1A`, zero dot-matrix noise) with **razor-thin `1.5–2.5px` luminous cyan-to-sapphire gradient outer rims** (`#67E8F9` / `#38BDF8` / `#2563EB`), sweeping overhanging **winged crest `title_ribbon`** headers, **glowing spirit-flame `[X]` `close_orb`s**, bright lime-emerald primary CTAs (`#4ADE80` -> `#16A34A`), mythic gold (`#FACC15`), amethyst (`#A855F7`), frameless floating bottom-center currency badges above **full-bleed colorful rarity sunburst backdrops behind unclipped bounding-box-framed 3D `ViewportFrame` rarity cards**, compact 2-column square glowing icon tiles under a wide `Store` pill, and a razor-thin emerald-cyan XP/HP bar. **EVERY button, tab, and toggle MUST use bold `#FFFFFF` or `#FFE066` text with `>= 2.5px` `#05070B` `UIStroke`** (NEVER black-on-green or dark-on-dark text!).
- **Icon-Backed Controls & Articulated Anime Faces (Zero Plain Text Rectangles or Hollow Bars):** Every HUD rail and bottom hotbar slot MUST include crisp jewel-like icon art (`ImageLabel` from `cartoon_icons_sheet` / `icons_sheet` with ZERO `#FF00FF`/`#00FF00` chroma-key leak pixels) or a live bounding-box-framed 3D `ViewportFrame` over a colorful rarity sunburst backdrop, a razor-thin glowing rarity/accent frame, compact keybind badge, bold `#FFFFFF`/`#FFE066` label with `>= 2.5px` `#05070B` `UIStroke`, and vertical `UIGradient` typography. NEVER ship plain text-only monochrome rectangle buttons, black-on-green labels, muddy lime-green wireframe borders, giant empty dark HUD boxes, thin hollow meter bars (`HP 0/100`), or wide bottom bars overlapping the mobile center viewport.
- Card grids are rarity-framed. Each rarity tier has its own frame (bevel, trim colour and weight) and colorful rarity sunburst backdrop behind an unclipped 3D `ViewportFrame`, so the tier reads before the label does.
- Icon rails are beveled and evenly spaced. Every icon shows a hover, a pressed and a selected state, and the selected one is clearly lit.
- Panels are obsidian-cyan or beveled indigo-gold with an inner highlight along the top edge and crisp comic ink trim. No flat single-colour panel.
- Level and price badges are crisp and high-contrast, sit fully inside the frame, and are never clipped by it.
- **Dressed R15 `HumanoidDescription` Avatars & Fixed Accessory Offsets:** Units, weapons, rivals, and NPCs use **authentic articulated Roblox R15 Humanoid rigs built via `Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)`** dressed in classic **`585x559` painted `Shirt` & `Pants` PNGs** generated via the built-in **`r15_clothing_generate`** tool (`{"name":"...","style":"shinobi|jujutsu|gi|haori|kimono|paladin","primary":"#...","secondary":"#...","accent":"#...","emblem":"spiral|star|crest|none"}` -> `art/ui/clothes/<name>_{shirt,pants}.png`, also staged from `art/clothes/` / `assets/clothes/`) and fitted with sculpted `.mesh` accessories (`asset_forge_autoproduce` `builder:"pixal3d_rocm"` or verified high-craft `.mesh` assets — NEVER scripted Blender UV-sphere/cone/cube primitives, raw neon `Part` landmark boxes, fake hand-stacked `Part` rigs (`UpperTorso`/`LowerTorso`/`LeftUpperArm`), or rigid plinth statues!). Mount bottom-anchored (`bounds.min.Y == 0`) head/hand/back accessories with **`SpecialMesh.Offset = Vector3.zero`** (NEVER `-part.Size.Y * 0.5`, which sinks hair & crowns inside the head!). The front view of characters/eggs has an expressive anime face (`anime_faces_sheet` decals: eyes with pupil and catchlight, a brow, and a mouth), enhanced with Roblox `Highlight` cel-outlines (`OutlineColor = Color3.fromRGB(10, 12, 22)`, `OutlineTransparency = 0.15`, `FillTransparency = 1`).
- **Bright Sunlit Environment Default & Zero Z-Fighting:** Showcase units and hubs under **bright sunlit daytime lighting** (`Lighting.ClockTime = 14.5`, azure `Atmosphere`, `Clouds`, `SunRaysEffect`, vivid bright grass/cobble `Texture`s — NEVER dark `ClockTime ~ 20.0` void or runtime Studio-only `MaterialVariant` map writes inside `pcall` unless horror/night is requested), enforce `>= 0.25` stud vertical separation between stacked horizontal pads/trims, and mount landmark/portal billboards clear above lintels (`StudsOffset.Y >= 5.0`).
- **Single Canonical `Shared/UiKit.luau` + Mandatory Staging & Interactive Signoff:** Use ONE canonical `Shared/UiKit.luau` and centralized token-guarded `ModalManager` (`modalVersion` counter, ZERO duplicate `Client/UiKit.luau`, ZERO `ModalOut` close/open tween races, ZERO silent `pcall(require)` swallows or `tryStartOptional` on UI controllers). Run **`studio_stage_content` + `sandbox_playtest`** (`spatial_audit: 0`, `interactive_audit: 100%`) verifying every HUD rail button, hotkey, and `ProximityPrompt` opens/closes its real modal cleanly before `@verifier` signoff.
- Every hero model has layered silhouette detail: an outer shell/cloak, an inner core and a trim ring, and contrasting finishes (matte, gloss, metal). (Showcase statues/collectibles may use stepped plinths; walking combat NPCs stand grounded cleanly on their feet.)
- Layout passes at 1920x1080 and at 844x390 with zero overlap, zero clipping and zero off-screen rects.
- Text contrast is at least 5.25:1 against its background (the repo floor).

## Anti-goals

- No copied, traced or screenshot-derived art from any existing game or franchise.
- No black-on-green or dark-on-dark button/tab text, no missing `>= 2.5px` `#05070B` `UIStroke`, no muddy lime-green wireframe borders, and no plain text-only monochrome rectangle HUD buttons.
- No undressed R15 mannequins lacking `585x559` painted `Shirt`/`Pants` PNGs, no sunken head/crown accessories (`SpecialMesh.Offset = -part.Size.Y * 0.5`), no fake hand-stacked `Part` humanoids (`UpperTorso`/`LowerTorso` boxes), no scripted Blender UV-sphere/cone/cube primitive meshes, and no raw neon `Part` landmark boxes.
- No dark `ClockTime ~ 20.0` void on sunlit worlds, no runtime `MaterialVariant` map writes inside `pcall`, no coplanar Z-fighting (`< 0.25` stud gap), and no lintel-clipped billboards (`StudsOffset.Y < 5.0`).
- No duplicate `Client/UiKit.luau` modules, silent `pcall(require)` swallows, or unwired `ProximityPrompt`s.
- No named characters, logos, mascots or memes.
- No decorative slop: no sparkle overlays, no glow for its own sake, no stock gradients.
- No Light/Dark toggle outside Settings (#67).
- No user-facing "Rune" wording (#155).
