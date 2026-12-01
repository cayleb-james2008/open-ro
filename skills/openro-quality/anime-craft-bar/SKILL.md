---
name: anime-craft-bar
description: Clean-room craft bar for anime-style game UI and hero units in OpenRO. Covers rarity-framed card grids, beveled icon rails, gold and black embossed panels, crisp badges, and expressive sculpted units and eggs. Read before any Director, Designer or Builder work on cards, rails, panels, badges, eggs or units.
---

# Anime Craft Bar

Read this before designing or building any card, rail, panel, badge, egg or hero unit. The Director, Designer and Builder roles each load it with `skills_read` and copy its bar into their brief.

This skill is clean-room. It describes a visual style in our own words. It copies no art, traces no screenshot and names no existing game.

## Non-negotiable bar

- Card grids are rarity-framed. Each rarity tier has its own frame (bevel, trim colour and weight), so the tier reads before the label does.
- Icon rails are beveled and evenly spaced. Every icon shows a hover, a pressed and a selected state, and the selected one is clearly lit.
- Panels are gold and black and embossed: a near-black body, an inner highlight along the top edge, and a 1-2 px gold trim. No flat single-colour panel.
- Level and price badges are crisp and high-contrast, sit fully inside the frame, and are never clipped by it.
- Units and eggs are sculpted, never primitives. The front view has an expressive face: eyes with pupil and catchlight, a brow, and a mouth.
- Every unit has layered silhouette detail: an outer shell, an inner core and a trim ring. It stands on a plinth in a different material.
- Each piece uses at least three contrasting materials (for example matte, gloss and metal).
- Layout passes at 1920x1080 and at 844x390 with zero overlap, zero clipping and zero off-screen rects.
- Text contrast is at least 5.25:1 against its background (the repo floor).

## Anti-goals

- No copied, traced or screenshot-derived art from any existing game or franchise.
- No named characters, logos, mascots or memes.
- No primitive box-and-sticker hero units.
- No decorative slop: no sparkle overlays, no glow for its own sake, no stock gradients.
- No Light/Dark toggle outside Settings (#67).
- No user-facing "Rune" wording (#155).
