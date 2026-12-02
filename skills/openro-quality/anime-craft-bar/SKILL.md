---
name: anime-craft-bar
description: Clean-room craft bar for anime-style game UI and hero units in OpenRO. Covers rarity-framed card grids, beveled icon rails, gold and black embossed panels, crisp badges, and expressive sculpted units and eggs. Read before any Director, Designer or Builder work on cards, rails, panels, badges, eggs or units.
---

# Anime Craft Bar

Read this before designing or building any card, rail, panel, badge, egg or hero unit. The Director, Designer and Builder roles each load it with `skills_read` and copy its bar into their brief.

This skill is clean-room. It describes a visual style in our own words. It copies no art, traces no screenshot and names no existing game.

## Non-negotiable bar

- **Anime Crusaders X Cel-Arcade Visual Bar:** Use deep midnight royal-indigo and dark-violet beveled glass panels (`#0D1022` / `#141933`) with chamfered specular corner accents, vibrant royal blue (`#2563EB`), electric cyan (`#38BDF8`), amethyst (`#A855F7`), mythic gold (`#FACC15`), and secret crimson (`#F43F5E`), crisp `2.5-3px` `#05070B` comic ink outlines, glossy crimson `[X]` close buttons, frameless floating currency pills with overlapping icons, compact square glossy colored left-rail icon tiles, chunky square rarity-framed bottom ability cards with large centered icons, and filled glossy gradient HP/Charge bars with centered tabular numbers.
- **Icon-Backed Controls (Zero Plain Text Rectangles or Hollow Bars):** Every HUD rail and bottom hotbar slot MUST include crisp icon art (`ImageLabel` from `cartoon_icons_sheet` / `icons_sheet` with ZERO `#FF00FF`/`#00FF00` chroma-key leak pixels), a rarity/accent bevel frame, compact keybind pill, bold `UIStroke`, and vertical `UIGradient` typography. NEVER ship plain text-only monochrome rectangle buttons, muddy lime-green wireframe borders, giant empty dark HUD boxes, thin hollow meter bars (`HP 0/100`), or wide bottom bars overlapping the mobile center viewport.
- Card grids are rarity-framed. Each rarity tier has its own frame (bevel, trim colour and weight), so the tier reads before the label does.
- Icon rails are beveled and evenly spaced. Every icon shows a hover, a pressed and a selected state, and the selected one is clearly lit.
- Panels are beveled indigo-gold or obsidian-cyan with an inner highlight along the top edge and crisp comic ink trim. No flat single-colour panel.
- Level and price badges are crisp and high-contrast, sit fully inside the frame, and are never clipped by it.
- Units, weapons, rivals, and eggs are sculpted 3D meshes (`asset_forge_autoproduce` / Blender kits), never blocky `Part` stacks or primitive box-and-sticker models. The front view of characters/eggs has an expressive anime face: eyes with pupil and catchlight, a brow, and a mouth, enhanced with Roblox `Highlight` cel-outlines (`OutlineColor = Color3.fromRGB(10, 12, 22)`, `OutlineTransparency = 0.15`, `FillTransparency = 1`).
- Every hero model has layered silhouette detail: an outer shell/cloak, an inner core and a trim ring, contrasting finishes (matte, gloss, metal), and stands on a plinth in a different material.
- Layout passes at 1920x1080 and at 844x390 with zero overlap, zero clipping and zero off-screen rects.
- Text contrast is at least 5.25:1 against its background (the repo floor).

## Anti-goals

- No copied, traced or screenshot-derived art from any existing game or franchise.
- No muddy lime-green wireframe borders or plain text-only monochrome rectangle HUD buttons.
- No blocky `Part`-stack buildings, NPCs, or primitive box-and-sticker hero units.
- No named characters, logos, mascots or memes.
- No decorative slop: no sparkle overlays, no glow for its own sake, no stock gradients.
- No Light/Dark toggle outside Settings (#67).
- No user-facing "Rune" wording (#155).
