---
name: anime-craft-bar
description: Clean-room craft bar for anime-style game UI and hero units in OpenRO. Covers rarity-framed card grids, beveled icon rails, gold and black embossed panels, crisp badges, and expressive sculpted units and eggs. Read before any Director, Designer or Builder work on cards, rails, panels, badges, eggs or units.
---

# Anime Craft Bar

Read this before designing or building any card, rail, panel, badge, egg or hero unit. The Director, Designer and Builder roles each load it with `skills_read` and copy its bar into their brief.

This skill is clean-room. It describes a visual style in our own words. It copies no art, traces no screenshot and names no existing game.

## Non-negotiable bar

- **Cel-Arcade Obsidian-Glass Visual Bar:** Use smooth pitch-dark obsidian translucent glass panels (`#07080D` -> `#0C0F1A`, zero dot-matrix noise) with **razor-thin `1.5–2.5px` luminous cyan-to-sapphire gradient outer rims** (`#67E8F9` / `#38BDF8` / `#2563EB`), sweeping overhanging **winged crest `title_ribbon`** headers, **glowing spirit-flame `[X]` `close_orb`s**, crisp `#05070B` ink outlines, bright lime-emerald primary CTAs (`#4ADE80` -> `#16A34A`), mythic gold (`#FACC15`), amethyst (`#A855F7`), frameless floating bottom-center currency badges above **full-bleed 3D `ViewportFrame` rarity cards**, compact 2-column square glowing icon tiles under a wide `Store` pill, and a razor-thin emerald-cyan XP/HP bar with centered outlined numerals.
- **Icon-Backed Controls & Articulated Anime Faces (Zero Plain Text Rectangles or Hollow Bars):** Every HUD rail and bottom hotbar slot MUST include crisp jewel-like icon art (`ImageLabel` from `cartoon_icons_sheet` / `icons_sheet` with ZERO `#FF00FF`/`#00FF00` chroma-key leak pixels) or live 3D `ViewportFrame` preview, a razor-thin glowing rarity/accent frame, compact keybind badge, bold `UIStroke`, and vertical `UIGradient` typography. NEVER ship plain text-only monochrome rectangle buttons, muddy lime-green wireframe borders, giant empty dark HUD boxes, thin hollow meter bars (`HP 0/100`), or wide bottom bars overlapping the mobile center viewport.
- Card grids are rarity-framed. Each rarity tier has its own frame (bevel, trim colour and weight), so the tier reads before the label does.
- Icon rails are beveled and evenly spaced. Every icon shows a hover, a pressed and a selected state, and the selected one is clearly lit.
- Panels are obsidian-cyan or beveled indigo-gold with an inner highlight along the top edge and crisp comic ink trim. No flat single-colour panel.
- Level and price badges are crisp and high-contrast, sit fully inside the frame, and are never clipped by it.
- Units, weapons, rivals, and NPCs use **authentic articulated Roblox R15 Humanoid rigs built via `Players:CreateHumanoidModelFromDescription(desc, Enum.HumanoidRigType.R15)`** fitted with sculpted Blender/Pixal3D accessories (`anime_spiky_hair_hero`, `anime_samurai_kabuto`, `anime_haori_cape`, `anime_spirit_katana`) or sculpted 3D meshes (`asset_forge_autoproduce` `pixal3d_rocm`), NEVER fake hand-stacked `Part` rigs (`UpperTorso`/`LowerTorso`/`LeftUpperArm` raw boxes), rigid plinth statues, or primitive box-and-sticker models. The front view of characters/eggs has an expressive anime face (`anime_faces_sheet` decals: eyes with pupil and catchlight, a brow, and a mouth), enhanced with Roblox `Highlight` cel-outlines (`OutlineColor = Color3.fromRGB(10, 12, 22)`, `OutlineTransparency = 0.15`, `FillTransparency = 1`).
- **Single Canonical `Shared/UiKit.luau` + Interactive Verification:** Use ONE canonical `Shared/UiKit.luau` and centralized `ModalManager` with a monotonic `modalVersion` guard (ZERO duplicate `Client/UiKit.luau`, ZERO `ModalOut` close/open tween races, ZERO silent `pcall(require)` swallows or `tryStartOptional` on UI controllers). Verify every HUD rail button, hotkey, and `ProximityPrompt` opens/closes its real modal cleanly in `sandbox_playtest` (`interactive_audit.passed == true`) before signoff.
- Every hero model has layered silhouette detail: an outer shell/cloak, an inner core and a trim ring, and contrasting finishes (matte, gloss, metal). (Showcase statues/collectibles may use stepped plinths; walking combat NPCs stand grounded cleanly on their feet.)
- Layout passes at 1920x1080 and at 844x390 with zero overlap, zero clipping and zero off-screen rects.
- Text contrast is at least 5.25:1 against its background (the repo floor).

## Anti-goals

- No copied, traced or screenshot-derived art from any existing game or franchise.
- No muddy lime-green wireframe borders or plain text-only monochrome rectangle HUD buttons.
- No fake hand-stacked `Part` humanoids (`UpperTorso`/`LowerTorso` boxes), blocky `Part`-stack buildings, or primitive box-and-sticker hero units.
- No duplicate `Client/UiKit.luau` modules, silent `pcall(require)` swallows, or unwired `ProximityPrompt`s.
- No named characters, logos, mascots or memes.
- No decorative slop: no sparkle overlays, no glow for its own sake, no stock gradients.
- No Light/Dark toggle outside Settings (#67).
- No user-facing "Rune" wording (#155).
